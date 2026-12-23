import json
import queue
import random
import threading
import time
import unittest
from unittest import mock

from . import helper
from mongpoe2assist.core import icons, paths, prices, settings
from mongpoe2assist.overlay import rumours, supply

CORE = {'primary': 'divine', 'rates': {'exalted': 300, 'chaos': 30}}


def exchange(*lines):
    return {'core': CORE, 'items': [{'id': n, 'name': n.title(), 'image': 'https://assets.poe.ninja/x.webp'} for n, *_ in lines],
            'lines': [dict(zip(('id', 'primaryValue', 'volumePrimaryValue'), l)) for l in lines]}


def stash(*lines):
    return {'core': CORE, 'lines': [dict(zip(('name', 'baseType', 'primaryValue', 'corrupted', 'listingCount'), l)) for l in lines]}


def shop(path, etag):
    if path.endswith('/economy/leagues'):
        return [{'id': n, 'name': n} for n in ('Test', 'Standard', 'HC Test')]
    if etag == 'same':
        return 304, '', b''
    if '/stash/' in path:
        return 200, 'same', json.dumps(stash(('Headhunter', 'Heavy Belt', 300, False, 40))).encode()
    return 200, 'same', json.dumps(exchange(('divine orb', 1), ('exalted orb', 1 / 300))).encode()


class Text(unittest.TestCase):
    def test_short(self):
        for v, text in ((0, '0'), (.042, '0.04'), (.42, '0.42'), (7.7, '7.7'), (15.44, '15.4'), (302.4, '302'), (1965.4, '1,965'), (12_540, '12.5k'), (1_250_000, '1.25m')):
            self.assertEqual(prices.short(v), text)
        self.assertEqual(prices.short(15.44, 2), '15')
        self.assertEqual(prices.short(4.77, 2), '4.8')

    def test_money(self):
        b = helper.book()
        self.assertEqual(b.money(299), '299 ex')
        self.assertEqual(b.money(450), '1.5 div')
        self.assertEqual(b.money(450, 'ex'), '450 ex')
        self.assertEqual(b.money(450, 'chaos'), '45 c')


class Lists(unittest.TestCase):
    def test_worth_in_exalted_orbs(self):
        rows = prices.parse('Currency', exchange(('divine orb', 1), ('chaos orb', 1 / 30)))
        self.assertEqual([(r[0], round(r[1], 6)) for r in rows], [('Divine Orb', 300), ('Chaos Orb', 10)])
        self.assertEqual(prices.parse('Currency', exchange(('exalted orb', .00333328)))[0][1], 1)      # rounded by the site

    def test_plain_before_corrupted(self):
        rows = prices.parse('UniqueWeapons', stash(('A', 'Club', 9, True, 5), ('A', 'Club', 1, False, 7), ('B', 'Club', 2, True, 1)))
        self.assertEqual([(r[0], r[1], r[4]) for r in rows], [('A', 300, 7), ('B', 600, 1)])

    def test_the_most_common_of_several_versions(self):
        rows = prices.parse('UniqueWeapons', stash(('A', 'Club', 1, False, 5), ('A', 'Club', .05, False, 10_000), ('A', 'Club', .04, False, 10_000), ('A', 'Club', .5, False, 700)))
        self.assertEqual([(r[0], round(r[1]), r[4]) for r in rows], [('A', 12, 10_000)])

    def test_a_tablet_is_a_magic_one_perhaps(self):
        data = stash(('T', 'T', 1, False, 5), ('T', 'T', .05, False, 10_000), ('T', 'T', .04, False, 10_000))
        for l, variant in zip(data['lines'], ('Normal', 'Magic', 'Rare')):
            l['variant'] = variant
        (row,) = prices.parse('PrecursorTablets', data)
        i = prices.Item('T', row[1], 'PrecursorTablets', offers=row[4])
        self.assertEqual((round(i.ex), i.thin), (15, True))

    def test_hardly_traded(self):
        rows = {r[0]: prices.Item(r[0], r[1], 'Currency', offers=r[4]) for r in prices.parse('Currency', exchange(('few', 10, 5), ('many', 1, 50), ('unknown', 1)))}
        self.assertEqual([(n, i.offers, i.thin) for n, i in rows.items()], [('Few', 3, True), ('Many', 300, False), ('Unknown', -1, False)])

    def test_nonsense_is_left_out(self):
        rows = prices.parse('Currency', exchange(('good', 1), ('bad', None), ('worse', float('nan')), ('x' * 500, 1), ('negative', -1)))
        self.assertEqual([r[0] for r in rows], ['Good'])
        self.assertEqual(prices._icon('https://example.com/x.png'), '')

    def test_book(self):
        b = helper.book()
        self.assertEqual([i.name for i in b.by_base['Heavy Belt']], ['Headhunter', "Meginord's Girdle"])        # dearest first
        self.assertTrue(b.by_name['Headhunter'].rough)
        self.assertFalse(b.by_name['Divine Orb'].rough)


class Refresh(unittest.TestCase):
    def setUp(self):
        helper.empty()

    def test_all_lists_then_only_changes(self):
        site = helper.Site(shop)
        b = prices.refresh('Test', site)
        self.assertEqual(len(site.asked), len(prices.EXCHANGE + prices.STASH))
        self.assertEqual((b.div, b.by_name['Headhunter'].ex, site.closed), (300, 90_000, 1))
        site = helper.Site(shop)
        b = prices.refresh('Test', site)
        self.assertTrue(all(e == 'same' for _, e in site.asked))
        self.assertEqual(b.by_name['Divine Orb'].ex, 300)
        self.assertEqual(prices.load('Test').by_name.keys(), b.by_name.keys())

    def test_busy_server_is_left_alone(self):
        n = []

        def busy(path, etag):
            n.append(path)
            return shop(path, etag) if len(n) < 4 else (429, '', b'')
        with self.assertRaises(OSError):
            prices.refresh('Test', helper.Site(busy))
        self.assertEqual(len(n), 4)
        self.assertEqual(len(prices.read_saved('Test')['rows']), 3)     # what came before is kept

    def test_wrong_league(self):
        with self.assertRaises(OSError):
            prices.refresh('Nowhere', helper.Site(lambda p, e: {'core': CORE, 'items': [], 'lines': []}))
        self.assertIsNone(prices.load('Nowhere'))

    def test_leagues(self):
        self.assertEqual(prices.leagues(helper.Site(shop)), ['Test', 'Standard', 'HC Test'])
        self.assertEqual(prices.saved_leagues(), ['Test', 'Standard', 'HC Test'])

    def test_damaged_file(self):
        prices.book_file('Test').write_text('{"version": 2, "league": "Test", "rows": 7}', encoding='utf-8')
        self.assertIsNone(prices.load('Test'))

    def older(self, seconds):
        """The saved prices, as if they had been fetched so long ago."""
        s = prices.read_saved('Test')
        s['when'] -= seconds
        s['at'] = {k: t - seconds for k, t in s['at'].items()}
        paths.save(prices.book_file('Test'), json.dumps(s).encode())
        return s['when']

    def test_old_prices_never_look_new(self):
        prices.refresh('Test', helper.Site(shop))
        when = self.older(90_000)
        for answer in ((404, '', b''), (403, '', b''), (503, '', b''), (200, '', b'<html>maintenance</html>'), {'core': {}, 'lines': []}):
            site = helper.Site(lambda p, e: answer)
            with self.assertRaises(OSError):
                prices.refresh('Test', site)
            self.assertEqual((prices.load('Test').when, len(site.asked)), (when, 1), answer)

    def test_one_list_is_missing(self):
        def without(path, etag):
            return (404, '', b'') if path.endswith('=Runes') else shop(path, etag)
        prices.refresh('Test', helper.Site(shop))
        self.older(7200)
        b = prices.refresh('Test', helper.Site(without))
        self.assertEqual((b.failed, {i.thin for i in b.items if i.kind == 'Runes'}), (['Runes'], {False}))
        self.older(90_000)
        b = prices.refresh('Test', helper.Site(without))
        self.assertEqual((b.failed, {i.thin for i in b.items if i.kind == 'Runes'}), (['Runes'], {True}))       # too old: a guess

    def test_a_first_download_that_breaks_off(self):
        def broken(path, etag):
            return (503, '', b'') if path.endswith(('=Runes', '=Ritual', '=Breach')) else shop(path, etag)
        with self.assertRaises(OSError):
            prices.refresh('Test', helper.Site(broken))
        self.assertIsNone(prices.load('Test'))
        site = helper.Site(shop)
        self.assertEqual(len({i.kind for i in prices.refresh('Test', site).items}), 24)
        self.assertGreater(sum(etag == 'same' for _, etag in site.asked), 5)
        self.assertIsNotNone(prices.load('Test'))

    def test_what_nobody_trades_any_more_stays_as_a_guess(self):
        now = [('divine orb', 1, 50), ('exalted orb', 1 / 300, 50), ('rare thing', 2, 50)]
        site = helper.Site(lambda p, e: exchange(*now) if '/exchange/' in p else stash())
        self.assertFalse(prices.refresh('Test', site).by_name['Rare Thing'].thin)
        del now[2]
        i = prices.refresh('Test', site).by_name['Rare Thing']
        self.assertEqual((i.ex, i.thin), (600, True))

    def test_what_only_another_league_sells(self):
        def young(path, etag):
            lists = exchange(('divine orb', 1), ('exalted orb', 1 / 300), *[('odd rune', 2)] * ('Old' in path))
            for n, i in enumerate(lists['items']):
                i['image'] = f'https://assets.poe.ninja/{n}.webp'
            return stash() if '/stash/' in path else lists
        for league in 'Old', 'New':
            b = prices.refresh(league, helper.Site(young))
        for b in b, prices.load('New'):
            self.assertEqual(('Odd Rune' in b.by_name, [i.name for i in b.strangers], len(b.links)), (False, ['Odd Rune'], 3))
        self.assertEqual(prices.load('Old').strangers, [])

    def test_a_full_disk(self):
        save, paths.save = paths.save, lambda f, content: (_ for _ in ()).throw(OSError(28, 'No space left on device'))
        try:
            self.assertEqual(prices.leagues(helper.Site(shop))[0], 'Test')
            self.assertEqual(prices.refresh('Test', helper.Site(shop)).by_name['Divine Orb'].ex, 300)
        finally:
            paths.save = save


class Pictures(unittest.TestCase):
    def setUp(self):
        Refresh.setUp(self)
        self.before, self.links = icons.Site, [helper.ICON.format(n) for n in 'abcd']

    def tearDown(self):
        icons.Site = self.before

    def test_what_a_busy_server_did_not_give_is_asked_for_again(self):
        good = icons.cv2.imencode('.png', helper.np.zeros((94, 94, 4), 'uint8'))[1].tobytes()
        busy, asked = [True], []

        def answer(path, etag):
            asked.append(path)
            return (404, '', b'') if 'a.webp' in path else (429, '', b'') if busy[0] else (200, '', good)
        icons.Site = lambda host: helper.Site(answer)
        with mock.patch.object(icons, 'PER_HOST', 1), mock.patch.object(icons.random, 'shuffle'):
            self.assertEqual(icons.fetch(self.links), self.links[1:])       # the server does not have the first one: no use to ask again
            self.assertEqual(len(asked), 2)
            busy[0] = False
            self.assertEqual(icons.fetch(self.links), [])
        self.assertEqual(icons.missing(self.links), self.links[:1])
        self.assertEqual(icons.load(self.links[1]).shape, (94, 94, 4))

    def test_something_else_comes_first(self):
        asked = []
        icons.Site = lambda host: helper.Site(lambda path, etag: (asked.append(path), (404, '', b''))[1])
        self.assertEqual((sorted(icons.fetch(self.links, stop=lambda: True)), asked), (self.links, []))

    def test_a_picture_that_is_too_big_is_not_even_unpacked(self):
        im, decoded, real = helper.np.zeros((8, 5, 4), 'uint8'), [], icons.cv2.imdecode
        im[2:, 2:] = 200
        icons.cv2.imdecode = lambda raw, how: (decoded.append(len(raw)), real(raw, how))[1]
        try:
            for kind, how in ('.png', []), ('.webp', [icons.cv2.IMWRITE_WEBP_QUALITY, 80]), ('.webp', [icons.cv2.IMWRITE_WEBP_QUALITY, 101]):
                for big in False, True:
                    raw = icons.cv2.imencode(kind, helper.np.tile(im, (200, 210, 1)) if big else im, how)[1].tobytes()
                    self.assertEqual(icons._size(raw), (1050, 1600) if big else (5, 8), kind)
                    self.assertEqual(None if big else (8, 5, 4), (got := icons.decode(raw)) is not None and got.shape or None)
            self.assertEqual(len(decoded), 3)
            self.assertIsNone(icons.decode(b'<html>'))
        finally:
            icons.cv2.imdecode = real

    def test_a_damaged_picture_is_thrown_away(self):
        paths.save(icons.file(self.links[0]), b'\x89PNG half of it')
        self.assertIsNone(icons.load(self.links[0]))
        self.assertEqual(icons.missing(self.links[:1]), self.links[:1])


class Supply(unittest.TestCase):
    """The thread that keeps prices fresh, with a pretend server."""

    def setUp(self):
        Refresh.setUp(self)
        self.before = prices.Site, icons.Site, rumours.Site, icons.missing
        icons.missing = lambda urls: []         # pictures are another matter

    def tearDown(self):
        prices.Site, icons.Site, rumours.Site, icons.missing = self.before

    def end(self):
        """Files must not be written any more when the next test begins."""
        self.supply.stop()
        for t in threading.enumerate():
            if t.name == 'supply':
                t.join(5)

    def run_with(self, answer, chosen='', until='settled', most=5, stop=True):
        site = helper.Site(answer)
        prices.Site = icons.Site = rumours.Site = lambda host, timeout=1: site
        used, news = [], []
        self.used = used

        class Engine:
            def use(self, book, reader):
                used.append(book)

        class News:
            def put(self, item):
                news.append(item)
        s = self.supply = supply.Supply(settings.Settings(league=chosen), Engine(), News())
        s.start()
        end = time.monotonic() + most
        while time.monotonic() < end and not any(n[0] == until for n in news):
            time.sleep(.01)
        if stop:
            self.end()
        return used, news

    def test_first_start(self):
        used, news = self.run_with(shop)            # the sheet of the islands is missing in this shop
        self.assertEqual({b.league for b in used}, {'Test'})
        self.assertEqual(news[0], ('leagues', ['Test', 'Standard', 'HC Test']))
        self.assertEqual([n for n in news if n[0] == 'offline'], [('offline', '')])
        self.assertIn('rumours', dict(news)['log'])

    def test_without_a_connection_old_prices_stay(self):
        prices.leagues(helper.Site(shop))
        prices.refresh('Test', helper.Site(shop))
        Refresh.older(self, 7200)
        used, news = self.run_with(lambda p, e: OSError('no way'))
        self.assertEqual({b.league for b in used}, {'Test'})
        self.assertEqual([n for n in news if n[0] == 'offline'], [('offline', 'no way')])

    def test_the_league_list_is_out_of_order(self):
        prices.leagues(helper.Site(shop))
        used, news = self.run_with(lambda p, e: (500, '', b'') if p.endswith('/leagues') else shop(p, e))
        self.assertEqual(({b.league for b in used}, dict(news)['offline']), ({'Test'}, ''))

    def test_league_that_is_over(self):
        prices.leagues(helper.Site(shop))
        used, _ = self.run_with(shop, chosen='Last Year')
        self.assertEqual({b.league for b in used}, {'Test'})
        used, _ = self.run_with(shop, chosen='Standard')
        self.assertEqual({b.league for b in used}, {'Standard'})

    def test_the_league_that_comes_next(self):
        names = ['Next', 'HC Next', 'Standard', 'Hardcore', 'HC Early Access']
        for chosen, want in ('', ''), ('Standard', 'Standard'), ('Hardcore', 'Hardcore'), ('HC Next', 'HC Next'), ('Last', 'Next'), ('HC Last', 'HC Next'):
            self.assertEqual(prices.current(chosen, names) or 'Next', want or 'Next', chosen)
        self.assertEqual(prices.current('HC Last', ['Next', 'Standard', 'HC Early Access']), 'Next')          # its twin is not in the list yet
        self.assertEqual([prices.current(chosen, []) for chosen in ('', 'HC Last')], ['', 'HC Last'])
        used, _ = self.run_with(shop, chosen='HC Last')
        self.assertEqual({b.league for b in used}, {'HC Test'})

    def test_a_damaged_picture_is_fetched_at_once(self):
        icons.missing, good = self.before[3], icons.cv2.imencode('.png', helper.np.zeros((94, 94, 4), 'uint8'))[1].tobytes()
        links = [f'https://assets.poe.ninja/{n}.webp' for n in range(2)]

        def answer(path, etag):
            if path.endswith('.webp'):
                return 200, '', good
            lists = exchange(('divine orb', 1), ('exalted orb', 1 / 300))
            for i, link in zip(lists['items'], links):
                i['image'] = link
            return stash() if '/stash/' in path else shop(path, etag) if path.endswith('/leagues') else lists
        for before in b'', b'\x89PNG half of it':              # no picture at all, a damaged one
            for link in links:
                icons.file(link).unlink(missing_ok=True)
            paths.save(icons.file(links[0]), before) if before else None
            self.run_with(answer)
            self.assertEqual([icons.load(link) is not None for link in links], [True, True], before)

    PICTURE = icons.cv2.imencode('.png', helper.np.zeros((94, 94, 4), 'uint8'))[1].tobytes()

    def gallery(self, pictures, count=60):
        """A shop with many pictures; `pictures(path)` answers for them."""
        icons.missing = self.before[3]
        lists = exchange(*[(f'thing {n}', 1, 50) for n in range(count)], ('exalted orb', 1 / 300, 50))
        for n, i in enumerate(lists['items']):
            i['image'] = f'https://assets.poe.ninja/{n}.webp'
        return lambda path, etag: pictures(path) if path.endswith('.webp') else shop(path, etag) if path.endswith('/leagues') else stash() if '/stash/' in path else lists

    def test_another_league_does_not_wait_for_the_pictures(self):
        got, at = [], []

        def picture(path):
            got.append(path)
            if len(got) > 4 and not at:         # now the player chooses
                at.append(len(self.used))
                self.supply.settings.league = 'Standard'
                self.supply.turn()
            time.sleep(.01)
            return 200, '', self.PICTURE
        used, news = self.run_with(self.gallery(picture), until='settled')
        self.assertLess(len(got), 15)
        self.assertEqual(({b.league for b in used[:at[0]]}, {b and b.league for b in used[at[0]:]}), ({'Test'}, {None, 'Standard'}))
        self.assertNotIn('log', [n for n, _ in news if 'pictures' in str(_)])        # nothing went wrong

    def test_no_pictures_to_be_had(self):
        for status, most in (503, 8), (403, 24), (404, 61):         # out of order, not willing, not there
            asked = []
            used, news = self.run_with(self.gallery(lambda path: (asked.append(path), (status, '', b''))[1]))
            self.assertEqual([v for n, v in news if n == 'pictures'][-1], (0, 61, True), status)
            self.assertIn('pictures: 61 of 61 could not be had', [v for n, v in news if n == 'log'])
            self.assertLessEqual(len(asked), most, status)
            self.assertEqual(self.supply.answered, set(), status)       # there will be another try

    def test_a_kind_of_pictures_is_refused(self):
        """Some servers say 403 for what they do not have: all other pictures come all the same."""
        random.seed(1)
        used, news = self.run_with(self.gallery(lambda path: (403, '', b'') if '/10' in path else (200, '', self.PICTURE), 300))
        self.assertIsNone([v for n, v in news if n == 'pictures'][-1])          # 11 of 301 are missing: the Ritual window can be read

    def test_a_wish_at_the_last_picture(self):
        asked = []

        def picture(path):
            asked.append(path)
            if len(asked) == 61:
                self.supply.wake.set()          # for example rumours have been switched on
            return 404, '', b''
        used, news = self.run_with(self.gallery(picture))
        self.assertIn((0, 61, True), [v for n, v in news if n == 'pictures'])           # this try has failed, it was not stopped

    def test_some_pictures_nobody_has(self):
        used, news = self.run_with(self.gallery(lambda path: (404, '', b'') if '/7.webp' in path else (200, '', self.PICTURE)))
        self.assertEqual(([v for n, v in news if n == 'pictures'][-1], len(self.supply.answered)), (None, 61))

    def test_tries_by_hand_do_not_make_the_pauses_longer(self):
        prices.Site, pauses = lambda host, timeout=1: helper.Site(lambda p, e: OSError('no way')), []
        s = supply.Supply(settings.Settings(), None, queue.SimpleQueue())

        def sleep(pause, failed):
            pauses.append(pause)
            s.asked, s.over = 3 <= len(pauses) < 6, len(pauses) == 8
        s._sleep = sleep
        s._run()
        self.assertEqual(pauses, [60, 120, 300, 900, 900, 900, 900, 1800])

    def test_there_and_back_again(self):
        """Another league and the old one again before the supply has seen the first: the setting says what it said before."""
        used, news = self.run_with(shop, stop=False)
        self.supply.turn()
        end, least = time.monotonic() + 5, len(used) + 2
        while time.monotonic() < end and len(used) < least:
            time.sleep(.01)
        self.end()
        self.assertEqual(({b and b.league for b in used}, used[-1] and used[-1].league), ({None, 'Test'}, 'Test'))

    def test_no_prices_of_another_league(self):
        def young(path, etag):          # a league that has just begun is in the list, but has no prices yet
            return {'core': {'rates': {}, 'primary': 'chaos'}, 'lines': [], 'items': []} if 'Standard' in path else shop(path, etag)
        used, news = self.run_with(young, stop=False)
        self.assertEqual({b.league for b in used}, {'Test'})
        self.supply.settings.league = 'Standard'
        self.supply.turn()
        end = time.monotonic() + 5
        while time.monotonic() < end and not news[-1][1] is None or news[-2][:1] != ('offline',):
            time.sleep(.01)
        self.end()
        self.assertIsNone(used[-1])
        self.assertIn('Standard', news[-2][1])


if __name__ == '__main__':
    unittest.main()
