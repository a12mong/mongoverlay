"""Stash tabs, the inventory and the pouch, drawn here with invented pictures: what is read, how it is shown, and which prices a click takes away."""
import base64
import gc
import json
import tkinter as tk
import unittest
from tkinter import font as tkfont
from unittest import mock

import cv2
import numpy as np

from . import helper, test_windows
from .helper import label, scenery
from .test_digits import pen
from .test_windows import art, favours
from mongpoe2assist.overlay import ritual, scan, stash, view
from mongpoe2assist.overlay.scan import Look, Tag

CELL, BLUE, RED, GREEN = ritual.CELL, ritual.BLUE, (4, 4, 51), (5, 29, 4)
KEY = 'Reliquary Key: {}'
MORE = [('Great Blade', 40., 'UniqueWeapons', 50), ('Wide Belt', 700., 'UniqueAccessories', 50), ('Rare Essence', 80., 'Essences', -1),
        (KEY.format('One'), 5., 'Fragments', -1), (KEY.format('Two'), 900., 'Fragments', -1), (KEY.format('Three'), 60., 'Fragments', -1), ('Round Rune', 7., 'Runes', -1), ('Pale Essence', 3., 'Essences', -1), ('Flux (Level 5)', 9., 'Verisium', -1), ('Flux (Level 9)', 700., 'Verisium', -1)]


def thin(seed):
    """A picture of a few dark strokes: a long number covers most of it."""
    r, im = np.random.default_rng(seed), np.zeros((106, 106, 4), np.uint8)
    for _ in range(5):
        v = r.integers(40, 90)
        cv2.line(im, (int(r.integers(12, 94)), int(r.integers(20, 86))), (int(r.integers(12, 94)), int(r.integers(20, 86))), (int(v * .6), int(v * .8), int(v), 255), int(r.integers(4, 9)), cv2.LINE_AA)
    return im


def pictures(book):
    """{name: picture} for all items of the book. The keys differ only at the lower right, the last two by very little, and the two essences where the number is."""
    out = {i.name: art(n) for n, i in enumerate(book.items) if i.icon}
    out |= {'Great Blade': art(101, 1, 3), 'Wide Belt': art(102, 2, 1), 'Rare Essence': thin(5), 'Round Rune': np.zeros((106, 106, 4), np.uint8)}
    out['Pale Essence'] = cv2.rectangle(thin(5), (12, 14), (80, 44), (90, 90, 90, 255), -1)
    out['Flux (Level 5)'] = out['Flux (Level 9)'] = art(105)
    for n, ink in ('One', None), ('Two', (60, 90, 230, 255)), ('Three', (64, 96, 236, 255)):
        out[KEY.format(n)] = art(103)
        if ink:
            cv2.circle(out[KEY.format(n)], (80, 82), 13, ink, -1, cv2.LINE_AA)
    # this one leaves nothing of the ground free but the four corners
    cv2.circle(out['Round Rune'], (53, 53), 58, (90, 110, 130, 255), -1, cv2.LINE_AA)
    out['Round Rune'][30:80, 30:80] = art(104)[30:80, 30:80] | (0, 0, 0, 255)
    return out


def address(name):
    """Of its picture. How many cells a unique takes is written in there."""
    size = {'Great Blade': (1, 3), 'Wide Belt': (2, 1)}.get(name)
    if not size:
        return helper.ICON.format(name.split(' (')[0].replace(' ', ''))
    return f'https://web.poecdn.com/gen/image/{base64.urlsafe_b64encode(json.dumps([1, 1, dict(zip("wh", size))]).encode()).decode()}/{name[:4]}.png'


BOOK = helper.book()
BOOK = helper.prices.PriceBook('Test', BOOK.when, BOOK.div, BOOK.chaos, BOOK.items + [helper.prices.Item(n, ex, kind, address(n), 'Blade' if 'Unique' in kind else '', offers) for n, ex, kind, offers in MORE])
ART = pictures(BOOK)
STRANGE = art(900)          # nobody knows what this is


def game(high=1080, wide=1920, thai=False, top=126.8, on=None, **windows):
    """The game's window with some of these open: bag, pouch, tab (its first line at `top`), quad: {(column, row): (name, number, ground)}, slots of a special tab: {(x, y): the same}.
    All in px of a window 1080 high. Returns (picture, {(side, x, y): (name, number)}). on: a picture to draw them on."""
    img, u, want, numbers = scenery(wide, seed=41, high=40) if on is None else on.copy(), high / ritual.HIGH, {}, []
    grids = dict(bag=(wide - 649.2, 589.2, 12, 5), pouch=(wide - 889.6, 587.8, 4, 5), tab=(16.5, top, 12, 12), quad=(16.5, top, 24, 24), slots=(0, top - 126.8, 0, 0))
    for window, things in windows.items():
        (x0, y0, cols, rows), c = grids[window], CELL / (1 + (window == 'quad'))
        x1, y1 = x0 + cols * c, y0 + rows * c
        img[round(y0):round(y1), round(x0):round(x1)] = 10
        if window == 'slots':
            img[140:840, 20:650] = 14
        for (a, b), (name, number, *ground) in things.items():
            im = ART.get(name, STRANGE)
            x, y = (a, y0 + b) if window == 'slots' else (x0 + a * c, y0 + b * c)
            w, h = (round(n / 106 * c) for n in im.shape[1::-1])
            small = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32)
            i, j = round(x), round(y)
            img[j:j + h, i:i + w] = small[:, :, :3] * small[:, :, 3:] / 255 + np.float32(ground[0] if ground else BLUE) * (1 - small[:, :, 3:] / 255)
            for n in (0, 1) if window == 'slots' else ():           # the frame of a slot covers its rim
                cv2.rectangle(img, (i + n, j + n), (i + w - 1 - n, j + h - 1 - n), (40, 70, 95), 1)
            want['bag' if window in ('bag', 'pouch') else 'tab', round(x * u), round(y * u)] = name, number or 1
            if number and window != 'quad':
                numbers.append((x * u, y * u, number))
        for n in range(cols + 1) if cols else ():
            cv2.line(img, (round(x0 + n * c), round(y0)), (round(x0 + n * c), round(y1)), (28, 40, 48), 1)
        for n in range(rows + 1) if rows else ():
            cv2.line(img, (round(x0), round(y0 + n * c)), (round(x1), round(y0 + n * c)), (28, 40, 48), 1)
    img = img if u == 1 else cv2.resize(img, None, fx=u, fy=u, interpolation=cv2.INTER_AREA if u < 1 else cv2.INTER_CUBIC)
    for x, y, number in numbers:
        pen(img, x, y, number, thai)
    return img, want


BAG = {(0, 0): ('Chaos Orb', 40), (3, 0): ('Great Blade', None), (4, 1): ('Divine Orb', 3), (6, 2): ('Wide Belt', None, RED), (9, 4): ('Omen of Whittling', 1),
       (11, 4): ('Uncut Skill Gem (Level 20)', None), (11, 0): ('Warding Rune of Courage', 9, GREEN)}
POUCH = {(0, 0): ('Regal Orb', 17), (3, 4): ('Exalted Orb', 20)}
SLOTS = {(38, 189): ('Regal Orb', 72), (98, 189): ('Rare Essence', 4862), (160, 257): ('Divine Orb', 218), (307, 257): ('Chaos Orb', 5000), (443, 345): ('Round Rune', 141),
         (510, 345): ('Exalted Orb', 1), (206, 588): ('Greater Iron Rune', 35), (125, 662): ('Omen of Refreshment', 16), (186, 722): ("Artificer's Orb", 124), (247, 722): ('Divine Orb', 3), (308, 722): ('Chaos Orb', 12), (370, 722): ('Regal Orb', 6)}


class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for i in BOOK.items:
            if i.icon:
                helper.paths.save(helper.icons.file(i.icon), cv2.imencode('.png', ART[i.name])[1].tobytes())
        BOOK.when = helper.book().when
        cls.scanner = scan.Scanner(2)
        cls.scanner.use(BOOK, ritual.Reader(BOOK))

    def look(self, img, kinds=('ritual', 'stash')):
        return self.scanner.look(img, kinds)

    def found(self, look, want, near=1.6):
        """{(side, x, y): (name, count)} of what was read, with the places as in `want` when they are as `near` as this."""
        def place(t):
            return next((k for k in want if k[0] == t.side and abs(k[1] - t.box[0]) < near and abs(k[2] - t.box[1]) < near), (t.side, *map(round, t.box[:2])))
        return {place(t): (t.name, t.count) for t in look.tags}


class Reading(Test):
    def test_windows_of_all_sizes(self):
        """Inventory and pouch are counted from the right edge, the stash from the left one. A tab in a folder and the merchant's begin further down."""
        tab = {(0, 0): ('Divine Orb', 12), (5, 3): ('Great Blade', None), (11, 11): ('Chaos Orb', 7), (8, 6): ('Omen of Refreshment', 10)}
        for high, wide, top, thai in (1080, 1920, 126.8, False), (1011, 2034, 160.5, True), (900, 1600, 169.6, False), (720, 1920, 126.8, True), (1440, 2560, 160.5, False):
            for windows in dict(bag=BAG), dict(bag=BAG, pouch=POUCH, tab=tab), dict(slots=SLOTS), dict(bag=BAG, slots=SLOTS):
                img, want = game(high, wide, thai, top, **windows)
                look = self.look(img)
                self.assertEqual((look.kind, self.found(look, want, max(1.6, 1.6 * high / 1080))), ('stash', want), (high, *windows))

    def test_nothing_is_open(self):
        for high in 1080, 720:
            look = self.look(game(high)[0])
            self.assertEqual((look.kind, look.tags, list(look.cells)), ('ground', [], []))
        self.assertEqual(self.look(game(pouch=POUCH)[0]).tags, [])          # there is none without the inventory

    def test_lines_elsewhere_are_no_inventory(self):
        img, want = game(bag=BAG)
        self.assertEqual(self.look(img[:, :1900]).tags, [])             # 20 px beside its place
        self.assertEqual({t.side for t in self.look(img[:, 1280:]).tags}, {'tab'})           # there is no room for one. No window of the game is that narrow

    def test_columns_are_no_tab(self):
        """A plain tab has all of its lines."""
        g = np.full((1080, 1920), 20, np.float32)
        for n in range(13):
            g[127:758, round(16.5 + n * CELL)] = 60
        for rows, there in ((0, 3, 7, 12), False), (range(13), True):
            for n in rows:
                g[round(126.8 + n * CELL), 17:648] = 60
            self.assertEqual(stash._plain(g) is not None, there)

    def test_what_is_doubtful_twice_gets_no_price(self):
        """The game writes a number on all that stacks. What has none and may be something else is a part of a large thing that nobody knows; but in a quad tab no number can be read, and the Ritual window is watched with other eyes."""
        img, orb = np.zeros((1080, 1920, 3), np.uint8), BOOK.by_name['Chaos Orb']
        self.scanner.unit = 'auto'
        for side, doubt, whole, want in ('bag', True, True, []), ('tab', True, False, []), ('tab', True, None, ['10 ex ×? ?']), ('bag', False, True, ['10 ex ×?']), ('tab', False, False, ['10 ex ×?']), ('', True, True, ['10 ex ×? ?']):
            offer = ritual.Offer((900, 700, 52.6, 52.6), [orb], doubt, 1., (900, 700), whole)
            self.assertEqual([t.text for t in self.scanner._tags(img, [offer], side)], want, (side, doubt, whole))
        self.assertEqual([t.text for t in self.scanner._tags(img, [offer._replace(doubt=True, whole=True)], 'tab', True)], ['10 ex ×? ?'])          # a slot of a special tab holds nothing large

    def test_a_quad_tab(self):
        """The names are read, the numbers never: they are too small."""
        things = {(0, 0): ('Divine Orb', 12), (9, 3): ('Chaos Orb', 7), (23, 23): ('Uncut Skill Gem (Level 20)', None), (12, 6): ('Great Blade', None), (4, 17): ('Omen of Whittling', 3)}
        for high in 1080, 1011, 900:
            img, want = game(high, bag=BAG, quad=things)
            look = self.look(img)
            self.assertEqual(self.found(look, want), {k: (n, c if k[0] == 'bag' or n in ('Great Blade', 'Uncut Skill Gem (Level 20)') else 0) for k, (n, c) in want.items()}, high)
            small = next(t for t in look.tags if t.name == 'Divine Orb' and t.side == 'tab')
            self.assertEqual((round(small.box[2] / high * 1080, 1), small.text), (CELL / 2, '1 div ×?'))

    def test_more_than_can_lie_there(self):
        """40 is the most in an inventory: with 77 there a digit was misread. In a special tab it may well be."""
        two = {(0, 0): ('Chaos Orb', 77), (1, 0): ('Chaos Orb', 40)}
        for windows, want in (dict(bag=two), [0, 40]), (dict(tab=two), [0, 40]), (dict(slots={(38, 189): ('Chaos Orb', 77)}), [77]):
            self.assertEqual(sorted(t.count for t in self.look(game(**windows)[0]).tags), want, windows)

    def test_what_is_in_the_dark(self):
        """Under a tooltip, or not among what the player has asked the game to highlight. It is there, but has no price."""
        img, want = game(bag=BAG, slots=SLOTS)
        for x, y in (307, 257), (1920 - 649.2 + 4 * CELL, 589.2 + CELL):
            p = img[round(y) + 1:round(y + CELL) - 1, round(x) + 1:round(x + CELL) - 1]
            p[:] = BLUE + (p - BLUE) * .28         # the game leaves the ground as it is
        look = self.look(img)
        self.assertEqual(sorted(want[k] for k in want.keys() - self.found(look, want).keys()), [('Chaos Orb', 5000), ('Divine Orb', 3)])
        self.assertEqual(sum(abs(x - 307) < 2 and abs(y - 257) < 2 for x, y, _, _ in look.cells), 1)

    def test_things_without_a_known_picture(self):
        """They have a tooltip, too, and a click on one of them is a click on a thing."""
        img, want = game(bag={(2, 2): ('?', None), (4, 2): ('Divine Orb', 1)}, slots={(38, 189): ('?', None), (98, 189): ('Chaos Orb', 5)})
        look = self.look(img)
        self.assertEqual({k: v for k, v in want.items() if v[0] != '?'}, self.found(look, want))
        self.assertEqual({k for k in want if any(abs(k[1] - x) <= 2 and abs(k[2] - y) <= 2 for x, y, _, _ in look.cells)}, set(want))
        self.assertEqual(len(look.cells), len(want))

    def test_look_alikes(self):
        """The Ritual window stamps deferred items at the lower right. In a stash the picture tells there what it is, unless the pictures are as good as the same."""
        for name, same in (KEY.format('One'), False), (KEY.format('Two'), True), ('Omen of Whittling', False):
            for windows in dict(bag={(2, 2): (name, None)}), dict(slots={(38, 189): (name, None)}):
                (tag,) = self.look(game(**windows)[0]).tags
                self.assertEqual((tag.name in (name, KEY.format('Three')) if same else tag.name == name, tag.text.endswith(' ?')), (True, same), (name, *windows))
        (tag,) = self.look(favours({(2, 2): (ART[KEY.format('One')], None)})).tags
        self.assertTrue(tag.text.endswith(' ?'))

    def test_a_long_number_over_a_thin_picture(self):
        """It hides so much that the right picture does not even come into question at first."""
        for thai in False, True:
            for value in 4862, 1235, 8080:
                img, want = game(thai=thai, slots={(38, 189): ('Rare Essence', value), (98, 189): ('Chaos Orb', 5)})
                self.assertEqual(self.found(self.look(img), want), want)
        m, k = self.scanner.reader.matchers[1, 1], [i[0].name for i in self.scanner.reader.items[1, 1]].index('Rare Essence')
        with mock.patch.object(ritual, 'painted', lambda *a: None):
            self.assertNotEqual(getattr(m.match(img, 38, 189), 'k', None), k)
        # a second look takes as long as the first. When that was clear there is none, and hardly ever under a short number
        for score, least in (.96, None), (.9, ritual.LONG), (.6, 0.), (None, 0.):
            with mock.patch.object(m, '_best', return_value=score and ritual.Hit(0, score, -1., (), 1.)), mock.patch.object(ritual, 'painted', return_value=None) as paint:
                m.match(img, 38, 189)
            self.assertEqual([c.args[1] for c in paint.call_args_list], [least] * (least is not None), score)

    def test_how_long_a_number_is(self):
        """Something white further to the right is no part of it."""
        def far(*columns):
            pad = np.full((59, 59, 3), 5, np.float32)
            for a, b in columns:
                pad[12:20, a:b] = 240
            return ritual.painted(pad, ritual.LONG) is not None
        self.assertEqual([far((9, 14), (17, 22)), far((9, 14), (17, 22), (36, 44)), far((9, 14), (17, 22), (25, 30), (33, 38))], [False, False, True])

    def test_look_alikes_under_a_long_number(self):
        """The first look takes one for the other, for the right one did not come into question, and it is even sure of it."""
        for value in 4862, 1235:
            img, want = game(thai=True, slots={(38, 189): ('Rare Essence', value), (98, 189): ('Pale Essence', value)})
            look = self.look(img)
            self.assertEqual((self.found(look, want), any('?' in t.text for t in look.tags)), (want, False), value)

    def test_things_that_share_a_picture(self):
        """Only the dearest of them would be worth so much: that does not stand out where everything has a price."""
        img, want = game(bag={(2, 2): ('Flux (Level 5)', 2)})
        (tag,) = self.look(img).tags
        self.assertEqual((tag.name, tag.text, tag.level), ('Flux (Level 9)', '≤ 4.7 div', 1))

    def test_water_and_night(self):
        """Things lie on a dark blue ground. In the world there is that colour, too, but not in squares: nothing is compared there."""
        img = np.full((1080, 1920, 3), 8, np.uint8)
        for n in range(40):
            cv2.circle(img, (60 + 75 * (n % 8), 200 + 90 * (n // 8)), 23, (29, 4, 4), -1)
        with mock.patch.object(ritual.Matcher, 'match', side_effect=AssertionError):
            self.assertEqual(self.look(img).tags, [])

    def test_as_many_places_as_may_be_tried(self):
        img, want = game(slots={(38, 189): ('Chaos Orb', 5)})
        for n in range(400):            # specks, each of them at a corner of a cell perhaps
            img[250 + 26 * (n // 24):256 + 26 * (n // 24), 30 + 25 * (n % 24):36 + 25 * (n % 24)] = 29, 4, 4
        tried, match = [], ritual.Matcher.match
        with mock.patch.object(ritual.Matcher, 'match', lambda m, *a: tried.append(1) or match(m, *a)):
            self.assertEqual(self.found(self.look(img), want), want)
        self.assertEqual(len(tried), stash.MOST)

    def test_where_a_thing_was_found_nothing_else_is_tried(self):
        """Its bare ground falls into many pieces, each of them at some corner of the cell. More places would only take time."""
        img, want = game(slots={(38 + 60 * c, 189 + 60 * r): (('Chaos Orb', 'Divine Orb', 'Regal Orb')[(c + r) % 3], 5) for c in range(9) for r in range(9)})
        bare = (img == BLUE).all(2)
        for n in range(9):
            for m in range(9):
                if n or m:              # only the first one is in one piece
                    x, y = 38 + 60 * n, 189 + 60 * m
                    for line in (slice(y + 26, y + 28), slice(x, x + 53)), (slice(y, y + 53), slice(x + 26, x + 28)):
                        img[line][bare[line]] = 0
        tried, match = [], ritual.Matcher.match
        with mock.patch.object(ritual.Matcher, 'match', lambda m, *a: tried.append(1) or match(m, *a)):
            self.assertEqual(self.found(self.look(img), want), want)
        self.assertLess(len(tried), 5 * len(want))

    def test_a_thing_beside_the_corner_of_its_cell(self):
        """The number stands on the thing, not on the cell: it is looked for where the picture was found."""
        for off in (0, 0), (3, 2), (-2, 3):
            img, want = game()
            x, y, im = round(1920 - 649.2 + 2 * CELL), round(589.2 + 2 * CELL), ART['Divine Orb']
            for windows in dict(bag={}),:
                img, _ = game(**windows)
            small = cv2.resize(im, (53, 53), interpolation=cv2.INTER_AREA).astype(np.float32)
            img[y + 1:y + 52, x + 1:x + 52] = BLUE
            part = img[y + off[1]:y + off[1] + 53, x + off[0]:x + off[0] + 53]
            part[:] = small[:, :, :3] * small[:, :, 3:] / 255 + np.float32(BLUE) * (1 - small[:, :, 3:] / 255)
            pen(img, x + off[0], y + off[1], 7)
            self.assertEqual([(t.name, t.count) for t in self.look(img).tags], [('Divine Orb', 7)], off)

    def test_a_number_on_what_is_said_not_to_stack(self):
        """Then the game has changed: the price of one piece would be wrong, and nobody would know."""
        for number, want in (None, ('5 ex', 1)), (4, ('5 ex ×?', 0)):
            img, _ = game(bag={(2, 2): (KEY.format('One'), number), (5, 2): ('Chaos Orb', 5)})          # the orb tells which typeface it is
            tag = next(t for t in self.look(img).tags if t.name != 'Chaos Orb')
            self.assertEqual((tag.text, tag.count), want)

    def test_more_than_can_lie_in_the_ritual_window(self):
        for number, want in (40, 40), (81, 0):
            (tag,) = self.look(favours({(2, 2): (ART['Chaos Orb'], number)})).tags
            self.assertEqual(tag.count, want)

    def test_greater_ones_in_a_quad_tab(self):
        """II and III are 3 px wide there: a Perfect one was taken for a Greater one."""
        orbs = [ritual.Offer((n, 0, 26, 26), [helper.prices.Item(name, 9., kind)], False, 1., (n, 0)) for n, (name, kind) in enumerate((('Greater Exalted Orb', 'Currency'), ('Exalted Orb', 'Currency'), ('Greater Iron Rune', 'Runes')))]
        img = np.zeros((1080, 1920, 3), np.uint8)
        for across, want in (24, [True, False, False]), (12, [False] * 3):
            with mock.patch.object(stash, '_plain', lambda g: (16.5, 126.8, across, 12 * CELL / across)), mock.patch.object(stash, '_cells', lambda *a: (orbs, [])):
                self.assertEqual([o.doubt for o in stash.read(self.scanner.reader, img).tab], want)

    def test_two_looks_at_one_thing(self):
        """A long number hides much of it. What either look holds for possible stays so when both are about as good; else the better one counts."""
        m, one = self.scanner.reader.matchers[1, 1], ritual.Hit(1, .90, -.2, (), 1.)
        img, _ = game(bag={(2, 2): ('Chaos Orb', 40)})
        for first, second, want in ((one, one._replace(others=(2, 3), gap=-.01), (1, (2, 3), -.01)), (one, one._replace(k=4, score=.899, others=(1, 5)), (1, (4, 5), -.01)), (one, one._replace(k=4, score=.95), (4, (), -.2)),
                                    (one, one._replace(k=4, score=.80), (1, (), -.2)), (one, None, (1, (), -.2)), (None, one, (1, (), -.2))):
            with mock.patch.object(m, '_best', side_effect=[first, second]), mock.patch.object(ritual, 'painted', return_value=1):
                hit = m.match(img, 1920 - 649.2 + 2 * CELL, 589.2 + 2 * CELL)
            self.assertEqual((hit.k, hit.others, hit.gap), want)

    def test_grades_are_not_told_by_the_corner(self):
        """There stands the numeral of Greater and Perfect currency: it is no part of the picture."""
        reader, hit = mock.MagicMock(), ritual.Hit(0, .9, -.01, (1,), 1.)
        for kind, asked in ('Currency', False), ('Fragments', True):
            reader.items = {(1, 1): [[helper.prices.Item('One', 9., kind)], [helper.prices.Item('Two', 5., kind)]]}
            with mock.patch.object(stash, '_told', return_value=hit) as told:
                stash._offer(reader, None, None, 0, 0, (1, 1), hit, 0, 0, 1)
            self.assertEqual(told.called, asked)

    def test_a_number_has_no_part_in_the_colours(self):
        """Two things have one shape and pale colours that differ. White digits on one of them must not bring it nearer to the other."""
        r, shapes = np.random.default_rng(27), []
        for _ in range(12):
            r.integers(30, 80, 2)
            shapes.append((np.array([53, 60]) + r.integers(-38, 38, (3, 2)), r.integers(70, 200)))
        pictures = [np.zeros((106, 106, 4), np.uint8) for _ in range(2)]
        for im, tint in zip(pictures, ((1., .85, .8), (.85, 1., .8))):
            for points, v in shapes:
                cv2.fillPoly(im, [points.astype(np.int32)], (*(int(v * t) for t in tint), 255), cv2.LINE_AA)
        m = ritual.Matcher(pictures, (1, 1))
        for k in 0, 1:
            for number in 36, 48, 3, 1204:
                img = np.full((1080, 200, 3), BLUE, np.uint8)
                img[20:73, 20:73] = ritual.prepare(pictures[k], m.size, (1, 1))[2].clip(0, 255)
                pen(img, 20, 20, number, True)
                self.assertEqual(m.match(img, 20, 20).k, k, number)

    def test_a_piece_of_a_large_thing(self):
        """A rune in the socket of an armour looks like the rune itself. But around that there is bare ground, or the shade of a tooltip, and here the armour."""
        img, want = game(bag={(2, 2): ('Divine Orb', 4), (8, 1): ('Divine Orb', 3)})
        x, y = round(1920 - 649.2 + 2 * CELL), round(589.2 + 2 * CELL)
        place = slice(y + 1, y + 53), slice(x + 1, x + 53)
        cell = img[place].copy()
        bare = (cell == BLUE).all(2)
        for paint, there in ((29, 4, 4), True), ((8, 1, 1), True), ((4, 4, 51), True), ((60, 80, 90), False), ((90, 60, 50), False):
            cell[bare] = paint
            img[place] = cell
            self.assertEqual(sum(abs(t.box[0] - x) < 2 for t in self.look(img).tags), there, paint)

    def test_equally_bright_all_over(self):
        """The edge of a tooltip may run through a thing from top to bottom or from left to right. This one is a plain square: seen from the side nothing else tells of it."""
        square = np.zeros((106, 106, 4), np.uint8)
        square[12:94, 12:94] = 120, 150, 180, 255
        m, img = ritual.Matcher([square], (1, 1)), np.full((90, 90, 3), BLUE, np.uint8)
        img[20:73, 20:73] = ritual.prepare(square, m.size, (1, 1))[2]
        for part, want in ((slice(0), slice(0)), True), ((slice(46, 90), slice(0, 90)), False), ((slice(0, 90), slice(46, 90)), False):
            some = img.copy()
            some[part] = some[part] * .25
            self.assertEqual(m.even(some, ritual.Hit(0, 1., -1., (), 1., (20, 20))), want, part)

    def test_the_pouch_is_no_stash(self):
        """In a narrow window it stands where the slots of a special tab may be."""
        img, want = game(wide=1500, bag=BAG, pouch={(c, r): ('Exalted Orb', 20) for c in range(4) for r in range(5)})
        self.assertEqual(self.found(self.look(img), want), want)

    def test_where_one_cell_is_clear_no_larger_thing_is_looked_for(self):
        """Or a full tab takes much longer."""
        img, want = game(tab={(c, r): ('Divine Orb', 1) for c in range(12) for r in range(12)})
        asked = []
        for size, m in self.scanner.reader.matchers.items():
            if size != (1, 1):
                self.enterContext(mock.patch.object(m, 'match', lambda *a, size=size: asked.append(size)))
        self.assertEqual(self.found(self.look(img), want), want)
        self.assertEqual(asked, [])


class Together(Test):
    """One press reads whatever is open."""

    def test_the_ground_beside_the_inventory(self):
        img, want = game(bag={(4, 1): ('Divine Orb', 3)})
        label(img, 700, 400, 'Chaos Orb')
        look = self.look(img, scan.KINDS)
        self.assertEqual((look.kind, [(t.name, t.place, t.side, t.count) for t in look.tags]), ('stash', [('Chaos Orb', 'label', '', 1), ('Divine Orb', 'cell', 'bag', 3)]))
        self.assertTrue(look.text and look.cells)
        look = self.look(img, [k for k in scan.KINDS if k != 'stash'])
        self.assertEqual((look.kind, [t.name for t in look.tags], look.cells), ('ground', ['Chaos Orb'], ()))
        img, _ = game(slots={(38, 189): ('Exalted Orb', 1)}, on=img)
        self.assertEqual([(t.name, t.side) for t in self.look(img, scan.KINDS).tags], [('Exalted Orb', 'tab'), ('Divine Orb', 'bag')])

    def test_the_ritual_window_beside_the_inventory(self):
        """Its cells look like those of a stash."""
        img, want = game(bag={(4, 1): ('Divine Orb', 3)}, on=favours({(0, 0): (ART['Omen of Whittling'], None), (3, 3): (ART['Chaos Orb'], None)}))
        self.assertEqual([(t.name, t.side) for t in self.look(img).tags], [('Omen of Whittling', ''), ('Chaos Orb', ''), ('Divine Orb', 'bag')])
        self.assertEqual((self.look(img).kind, len(self.look(img).text), len(self.look(img).cells)), ('ritual', 2, 1))
        self.assertEqual([(t.name, t.side) for t in self.look(img, ('ritual',)).tags], [('Omen of Whittling', ''), ('Chaos Orb', '')])
        self.assertEqual([(t.name, t.side) for t in self.look(img, ('stash',)).tags], [('Divine Orb', 'bag')])

    def test_the_expedition_beside_the_inventory(self):
        img, _ = game(bag={(4, 1): ('Divine Orb', 3)}, on=test_windows.Runeshape.page(self, ['1x Warding Rune of Courage', '2x Greater Iron Rune', '3x Chaos Orb']))
        look = self.look(img, scan.KINDS)
        self.assertEqual((look.kind, [(t.name, t.side) for t in look.tags]), ('runeshape', [('Warding Rune of Courage', ''), ('Greater Iron Rune', ''), ('Chaos Orb', ''), ('Divine Orb', 'bag')]))


def tag(x, y, side, text='5 ex', worth=5., count=1, place='cell', size=50, name=''):
    return Tag((x, y, size, size), place, text, worth, name or text, count, None, side)


class Clicks(unittest.TestCase):
    """The window is 1920 x 1080. An item is where a price is, or where something without a price was seen."""
    A, B, C, D = tag(100, 200, 'tab', 'a'), tag(200, 200, 'tab', 'b'), tag(1300, 600, 'bag', 'c'), tag(1400, 600, 'bag', 'd')
    LOOK = Look('stash', [A, B, C, D], [], [(100, 200, 50, 50), (300, 200, 50, 50), (300, 700, 50, 50), (1300, 600, 50, 50), (1500, 600, 50, 50)])

    def left(self, x, y, look=LOOK, **how):
        return ''.join(t.text for t in stash.after(look, x, y, (1920, 1080), **how))

    def test_a_click(self):
        for where, x, y, plain, ctrl in (('a price in the tab', 110, 210, 'bcd', 'b'), ('its last px', 149, 249, 'bcd', 'b'), ('beside it', 150, 249, 'cd', 'cd'),
                                         ('something without a price', 310, 210, 'abcd', 'ab'), ('an empty cell of the tab', 400, 400, 'cd', 'cd'), ('the names of the tabs', 300, 100, 'cd', 'cd'),
                                         ('a price in the inventory', 1310, 610, 'abd', 'd'), ('an empty cell there', 1700, 800, 'ab', 'ab'), ('something there without a price', 1510, 610, 'abcd', 'cd'),
                                         ('the button that closes the stash', 640, 50, '', ''), ('that of the inventory', 1890, 50, '', ''), ('the world', 1000, 300, '', '')):
            self.assertEqual((self.left(x, y), self.left(x, y, ctrl=True)), (plain, ctrl), where)

    def test_an_inventory_without_prices(self):
        """Something is put down there."""
        look = self.LOOK._replace(tags=[self.A, self.B])
        self.assertEqual([self.left(1700, 800, look), self.left(1310, 610, look, ctrl=True), self.left(1890, 50, look)], ['ab', '', ''])
        self.assertEqual(self.left(1700, 800, Look('ritual', [tag(400, 300, '', 'o')], [], [])), '')            # nobody knows whether that is open

    def test_the_wheel(self):
        for where, x, y, plain, ctrl in ('the tab', 110, 210, 'cd', 'cd'), ('the inventory', 1310, 610, 'abcd', 'cd'), ('the world', 1000, 300, 'abcd', 'cd'):
            self.assertEqual((self.left(x, y, wheel=True), self.left(x, y, wheel=True, ctrl=True)), (plain, ctrl), where)

    def test_the_pouch(self):
        """Its place belongs to the inventory only while it is open."""
        pouch = tag(1100, 700, 'bag', 'p')
        look = self.LOOK._replace(tags=[*self.LOOK.tags, pouch], cells=[*self.LOOK.cells, pouch.box])
        self.assertEqual((self.left(1200, 700, look), self.left(1110, 710, look), self.left(1200, 700)), ('ab', 'abcd', ''))

    def test_labels_on_the_ground(self):
        """The player walks to what was clicked, and picks it up."""
        look = Look('stash', [tag(500, 300, '', 'l', place='label'), tag(700, 300, '', 'm', place='label'), self.C], [], self.LOOK.cells)
        self.assertEqual([self.left(510, 310, look), self.left(1310, 610, look), self.left(1000, 400, look), self.left(1000, 400, look, wheel=True)], ['', 'lm', '', 'c'])

    def test_ritual_and_expedition(self):
        offers, rows = [tag(400, 300, '', 'o'), tag(500, 300, '', 'q'), self.C], [tag(100, 200, '', 'r', place='row'), tag(100, 260, '', 's', place='row'), self.C]
        cells = self.LOOK.cells[3:]
        ritual_, page = Look('ritual', offers, [(400, 300, 50, 50), (500, 300, 50, 50), (600, 300, 50, 50)], cells), Look('runeshape', rows, [(300, 200, 90, 20)], cells)
        for look, x, y, plain, ctrl, wheel in ((ritual_, 410, 310, 'qc', 'q', 'c'), (ritual_, 610, 310, 'oqc', 'oq', 'c'), (ritual_, 600, 900, '', '', 'c'),
                                               (page, 110, 210, 'sc', 's', 'c'), (page, 310, 210, '', '', 'c'), (ritual_, 1310, 610, 'oq', '', 'c')):
            self.assertEqual((self.left(x, y, look), self.left(x, y, look, ctrl=True), self.left(x, y, look, wheel=True)), (plain, ctrl, wheel), (look.kind, x, y))


class Drawing(unittest.TestCase):
    SIZE = 1920, 1080

    def setUp(self):
        self.root = tk.Tk()
        self.painter = view.Painter(tk.Canvas(self.root))

    def tearDown(self):
        self.root.destroy()
        del self.root, self.painter
        gc.collect()

    def draw(self, *tags, kind='stash', cells=(), text=(), least=1., names=False):
        self.painter.wipe()
        self.painter.tags(Look(kind, list(tags), list(text), cells), self.SIZE, least, 25., 300., names)
        return self.there()

    def there(self, what='text'):
        """What can be seen: the texts, or how many frames there are around things."""
        c = self.painter.canvas
        some = [i for i in c.find_all() if c.type(i) == ('text' if what == 'text' else 'rectangle') and c.itemcget(i, 'state') != 'hidden']
        return [c.itemcget(i, 'text') for i in some] if what == 'text' else [tuple(map(round, c.coords(i))) for i in some if not c.itemcget(i, 'fill')]

    def test_only_what_is_worth_it(self):
        """Many cheap things may be worth something: when nobody knows how many there are, that is said."""
        self.assertEqual(self.draw(tag(0, 0, 'tab'), tag(60, 0, 'tab', '0.4 ex', .4), tag(120, 0, 'bag', '0.4 ex', .4), tag(180, 0, 'bag', '0.4 ex ×?', .4, 0)), ['5 ex', '0.4 ex ×?'])
        self.assertEqual(self.draw(tag(0, 0, 'tab'), tag(60, 0, 'tab', '9 ex', 9.), least=7.), ['9 ex'])
        self.assertEqual(self.draw(tag(0, 0, '', '0.4 ex', .4), kind='ritual'), ['0.4 ex'])

    def test_the_number_of_a_thing_stays_free(self):
        for high in 1440, 1080, 1011, 900, 720:
            u = high / 1080
            for t, (x, y, w, h), _ in view.arrange([tag(100, 100, 'bag', '~12.5k ex ×? ?', size=CELL * u)], [], (1920, high), lambda s: 9 * len(s), max(10, round(.85 * max(11, round(view.TEXT * high))))):
                self.assertGreaterEqual(y - 100, 27 * u, high)          # the number of the Thai game ends 25 px below the edge
                self.assertLessEqual(y + h, 100 + CELL * u)

    def test_the_dearest_of_each_side_stands_out(self):
        """If it is certain. In the Ritual window everything that is dear does."""
        tags = (tag(0, 0, 'tab', '40 ex', 40.), tag(60, 0, 'tab', '1 div', 300.), tag(120, 0, 'tab', '≤ 9 div', 2700.), tag(180, 0, 'tab', '8 div ?', 2400.),
                tag(240, 0, 'tab', '3 div ×?', 900., 0), tag(300, 0, 'bag', '3 ex', 3.), tag(360, 0, 'bag', '2 ex', 2.))
        self.draw(*tags)
        self.assertEqual(self.there('frames'), [(58, -2, 112, 52), (298, -2, 352, 52)])
        self.draw(*(t._replace(side='') for t in tags), kind='ritual')
        self.assertEqual(len(self.there('frames')), 5)

    def test_beside_an_expedition(self):
        """What lies in the inventory is not among the rows one of which can be chosen, and gets no name."""
        rows = tag(0, 0, '', '3 ex', 3., place='row', name='One'), tag(0, 60, '', '9 ex', 9., place='row', name='Two')
        c = self.painter.canvas
        for more in (), (tag(900, 0, 'bag', '2 div', 600., name='Three'),), (tag(900, 0, 'bag', '2 div ×?', 600., 0, name='Three'),), (tag(900, 0, 'bag', '9 ex', 9.), tag(960, 0, 'bag', '2 div', 600.)):
            self.draw(*rows, *more, kind='runeshape')
            self.assertEqual([c.coords(i)[1] >= 60 for i in c.find_all() if c.itemcget(i, 'fill') == view.PLATES[2][0]], [True], more)
        self.assertEqual(sorted(self.draw(*rows, tag(900, 0, 'bag', '2 div', 600.), kind='runeshape', names=True)), ['2 div', '3 ex  One', '9 ex  Two'])
        self.assertEqual([tkfont.nametofont(c.itemcget(i, 'font'), self.root).cget('size') for i in c.find_all() if c.type(i) == 'text'], [-14, -16, -16])        # px: smaller inside a cell

    def test_sums(self):
        """Uniques and what is in doubt are not added to the rest."""
        def money(ex):
            return f'{ex:g} ex'
        tab = tag(0, 0, 'tab'), tag(0, 0, 'tab', '0.4 ex', .4), tag(0, 0, 'tab', '~9 ex', 9.), tag(0, 0, 'tab', '7 ex ×?', 7., 0)
        bag = tag(0, 0, 'bag', '2 ex', 2.), tag(0, 0, 'bag', '≤ 8 ex', 8.), tag(0, 0, 'bag', '8 ex ?', 8.)
        other = tag(0, 0, '', '100 ex', 100., place='label'), tag(0, 0, '', '100 ex ?', 100., place='label')
        for tags, want in ((tab, 'คลัง 5.4 ex + Unique/Tablet ~9 ex · ไม่รวม 1 กองที่อ่านไม่ชัด'), (bag[:1], 'กระเป๋า 2 ex'),
                           (tab[2:3] + bag[:1] + other, 'คลัง Unique/Tablet ~9 ex · กระเป๋า 2 ex'), (bag, 'กระเป๋า 2 ex · ไม่รวม 2 กองที่อ่านไม่ชัด'),
                           (bag[1:], 'ไม่รวม 2 กองที่อ่านไม่ชัด'), (other, ''), ((), '')):
            self.assertEqual(view.total(tags, money), want)
        for tags, left in (tab, True), (tab + bag, True), (bag, False):          # below the tab, or below the inventory
            self.painter.wipe()
            self.painter.total(tags, self.SIZE, money)
            ((x, y, right, low),) = [self.painter.canvas.coords(i) for i in self.painter.canvas.find_all() if self.painter.canvas.type(i) == 'rectangle']
            self.assertEqual((x < 100, y > 758, right < 1920, low < 1080), (left, True, True, True))
        self.painter.wipe()
        self.painter.total(other, self.SIZE, money)
        self.assertTrue(self.painter.empty)

    def test_a_quad_tab(self):
        """Its cells have no room for a price: what is dear has a frame, and the price of the thing under the pointer is shown."""
        dear, cheap, unknown = tag(100, 200, 'tab', '2 div ×?', 600., 0, size=26), tag(130, 200, 'tab', '3 ex', 3., size=26), tag(160, 200, 'tab', '30 ex', 30., size=26)
        self.assertEqual(self.draw(dear, cheap, unknown), [])
        self.assertEqual(self.there('frames'), [(98, 198, 128, 228), (158, 198, 188, 228)])
        for x, want in (110, ['2 div ×?']), (140, ['3 ex']), (300, []):
            self.painter.aside(x, 210)
            self.assertEqual(self.there(), want)
        c, (x, y, w, h) = self.painter.canvas, view.arrange([cheap], [], self.SIZE, lambda s: 9 * len(s), 14)[0][1]
        self.assertTrue(y >= 226 and x < 143 < x + w)          # below the thing, not on it

    def test_a_price_goes_and_the_others_stay(self):
        tags = tag(0, 0, 'tab'), tag(60, 0, 'tab', '9 ex', 9.), tag(200, 0, 'tab', '2 div', 600., size=26), tag(300, 0, 'bag', '7 ex', 7.)
        self.draw(*tags)
        self.painter.drop([tags[1], tags[2]])
        self.assertEqual((sorted(self.there()), len(self.there('frames'))), (['5 ex', '7 ex'], 1))
        self.painter.aside(205, 5)
        self.painter.aside(900, 900)
        self.assertEqual(sorted(self.there()), ['5 ex', '7 ex'])

    def test_under_other_windows(self):
        tags = tag(0, 0, 'tab'), tag(300, 0, 'bag', '7 ex', 7.)
        self.draw(*tags, cells=[(600, 0, 50, 50)])
        self.painter.total(tags, self.SIZE, str)
        line = 'คลัง 5.0 · กระเป๋า 7.0'
        one, every = [(290, 0, 100, 100)], ['5 ex', '7 ex', line]
        for others, x, want in (one, -1, ['5 ex', line]), (one, 10, ['5 ex', line]), (one, 310, [line]), ([(0, 0, 1920, 1080)], -1, []), ([], -1, every), ([], 610, [line]), ([], -1, every):
            self.painter.cover(others)
            self.painter.aside(x, 10)
            self.assertEqual(sorted(self.there()), sorted(want), (others, x))
        self.painter.cover([(0, 700, 1920, 300)])
        self.painter.wipe('total')
        self.painter.total(tags[:1], self.SIZE, str)          # a new line under the same window
        self.painter.cover([(0, 700, 1920, 300)])
        self.assertEqual(sorted(self.there()), ['5 ex', '7 ex'])

    def test_a_thing_on_the_ground_and_its_tooltip(self):
        """The tooltip of something in a cell hides the cells around it, not the labels far away."""
        self.assertEqual(sorted(self.draw(tag(0, 0, '', '8 ex', 8., place='label'), tag(300, 0, 'bag', '7 ex', 7.), tag(360, 0, 'bag', '6 ex', 6.))), ['6 ex', '7 ex', '8 ex'])
        self.painter.aside(310, 10)
        self.assertEqual(sorted(self.there()), ['7 ex', '8 ex'])


if __name__ == '__main__':
    unittest.main()
