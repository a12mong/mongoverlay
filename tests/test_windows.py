"""The windows of the game that are read, drawn here with invented pictures: Ritual, Expedition, island rumours."""
import unittest
from unittest import mock

import cv2
import numpy as np

from . import helper
from .helper import font, scenery, write
from mongpoe2assist.overlay import ritual, rumours, runeshape, scan
from mongpoe2assist.overlay.rumours import Island

ISLANDS = [Island('Cold as ice', 'Frigid Bluffs', 'Old Expedition', 'A+'), Island('Something Fishy', 'Bleached Shoals', 'Gold', 'B'), Island("It's Dry At Least", 'Sloughed Gully', 'Monsters', 'D')]


def art(seed, w=1, h=1):
    """An invented picture of an item: a few coloured shapes on nothing."""
    r = np.random.default_rng(seed)
    im = np.zeros((106 * h, 106 * w, 4), np.uint8)
    for _ in range(9):
        c = *(int(v) for v in r.integers(40, 255, 3)), 255
        x, y = int(r.integers(20, 106 * w - 20)), int(r.integers(30, 106 * h - 20))
        if r.random() < .5:
            cv2.circle(im, (x, y), int(r.integers(8, 24)), c, -1, cv2.LINE_AA)
        else:
            cv2.line(im, (x, y), (int(r.integers(10, 106 * w - 10)), int(r.integers(30, 106 * h - 10))), c, int(r.integers(5, 14)), cv2.LINE_AA)
    return im


def favours(items, dy=0., thai=False):
    """A window with a grid of 12 x 10 cells; items: {(column, row): (picture, number)}. The Thai game writes the numbers lower and wider."""
    c, x0, y0 = ritual.CELL, ritual.GRID_X, ritual.GRID_Y + dy
    img = scenery(seed=11, high=40)
    x1, y1 = round(x0 + 12 * c), round(y0 + 10 * c)
    img[round(y0) - 60:y1 + 12, round(x0) - 12:x1 + 12] = 10
    for n in range(13):
        cv2.line(img, (round(x0 + n * c), round(y0)), (round(x0 + n * c), y1), (28, 40, 48), 1)
        if n < 11:
            cv2.line(img, (round(x0), round(y0 + n * c)), (x1, round(y0 + n * c)), (28, 40, 48), 1)
    jobs = []
    for (col, row), (im, number) in items.items():
        s = round(c) - 2
        small = cv2.resize(im, (s, s), interpolation=cv2.INTER_AREA).astype(np.float32)
        a = small[:, :, 3:] / 255
        x, y = round(x0 + col * c) + 1, round(y0 + row * c) + 1
        img[y:y + s, x:x + s] = small[:, :, :3] * a + ritual.BLUE * (1 - a)
        if number:
            f = font(17, 'segoeuib.ttf') if thai else font(15, 'arialbd.ttf')
            jobs.append((x + (6 if thai else 4) + f.getlength(str(number)) / 2, y + (15 if thai else 11), str(number), f, (255, 255, 255), 1, (0, 0, 0)))
    return write(img, jobs)


class Ritual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = helper.book()
        cls.art = {i.name: art(n) for n, i in enumerate(cls.book.items) if i.icon}
        for name, im in cls.art.items():
            helper.save_icon(name, im)
        cls.scanner = scan.Scanner(2)
        cls.scanner.use(cls.book, ritual.Reader(cls.book))

    def test_offers(self):
        self.enterContext(mock.patch.dict(ritual.PILES, Currency=5000))          # more than ever lie there
        want = {(0, 0): ('Omen of Whittling', 1), (0, 1): ('Divine Orb', 3), (1, 0): ('Chaos Orb', 20), (5, 4): ('Omen of Refreshment', 1), (11, 9): ("Artificer's Orb", 115)}
        img = favours({k: (self.art[n], c) for k, (n, c) in want.items()})
        for size in 1080, 1440:
            big = img if size == 1080 else cv2.resize(img, None, fx=size / 1080, fy=size / 1080, interpolation=cv2.INTER_CUBIC)
            got = self.scanner.look(big)
            self.assertEqual(got.kind, 'ritual')
            self.assertEqual(sorted(tuple(map(round, b)) for b in got.text), sorted(tuple(map(round, t.box)) for t in got.tags))
            k = size / 1080 * ritual.CELL
            cells = {(round((t.box[0] - ritual.GRID_X * size / 1080) / k), round((t.box[1] - ritual.GRID_Y * size / 1080) / k)): (t.name, t.count) for t in got.tags}
            self.assertEqual(cells, want)
        texts = {t.name: t.text for t in got.tags}
        self.assertEqual((texts['Divine Orb'], texts['Chaos Orb'], texts['Omen of Whittling']), ('3 div', '200 ex', '1.7 div'))

    def test_every_number_is_read_right_or_not_at_all(self):
        """A 1 is thin: it is easily lost beside other digits, and then 41 pieces would be 4."""
        self.enterContext(mock.patch.dict(ritual.PILES, Currency=5000))
        numbers = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 17, 18, 19, 20, 21, 23, 31, 41, 47, 51, 61, 71, 81, 91, 100, 101, 110, 111, 112, 113, 121, 131, 141, 171, 211, 311, 411, 1000, 1111]
        cells = [(c, r) for r in range(0, 10, 2) for c in range(12)][:len(numbers)]
        for thai in False, True:
            img = favours({at: (self.art[('Divine Orb', "Artificer's Orb", 'Regal Orb')[i % 3]], n) for i, (at, n) in enumerate(zip(cells, numbers))}, thai=thai)
            for size in 1080, 1440:
                big, k = img if size == 1080 else cv2.resize(img, None, fx=size / 1080, fy=size / 1080, interpolation=cv2.INTER_CUBIC), size / 1080
                self.scanner.reader.forget()
                got = {(round((t.box[0] / k - ritual.GRID_X) / ritual.CELL), round((t.box[1] / k - ritual.GRID_Y) / ritual.CELL)): t.count for t in self.scanner.look(big).tags}
                self.assertEqual({n: got[at] for at, n in zip(cells, numbers) if got.get(at, 0) not in (0, n)}, {}, (thai, size))
                self.assertGreater(sum(got.get(at) == n for at, n in zip(cells, numbers)), .8 * len(numbers), (thai, size))

    def test_a_number_that_does_not_fit_its_signs(self):
        """What the text reader says must have as many digits as there are signs, and a 1 where there is a thin one."""
        self.enterContext(mock.patch.dict(ritual.PILES, Currency=5000))
        read = self.scanner.ocr.read
        for thai, change, want in ((False, lambda t: t, [41, 23, 14]), (False, lambda t: t[:-1], [0, 0, 0]), (False, lambda t: t.replace('3', '1'), [41, 0, 14]),
                                   (True, lambda t: t.replace('1', '7'), [0, 23, 0])):
            img = favours({(n, 0): (self.art['Divine Orb'], c) for n, c in enumerate((41, 23, 14))}, thai=thai)
            with mock.patch.object(self.scanner.ocr, 'read', lambda crops, **more: [l._replace(text=change(l.text)) for l in read(crops, **more)]):
                self.assertEqual([t.count for t in self.scanner.look(img).tags], want)

    def test_what_is_not_known_gets_no_price(self):
        img = favours({(2, 2): (art(900), 1), (3, 3): (self.art['Divine Orb'], 1)})
        look, c = self.scanner.look(img), ritual.CELL
        self.assertEqual([t.name for t in look.tags], ['Divine Orb'])
        self.assertEqual({(round((x - ritual.GRID_X) / c), round((y - ritual.GRID_Y) / c)) for x, y, _, _ in look.text}, {(2, 2), (3, 3)})      # but it has a tooltip

    def test_greater_and_perfect_share_a_picture(self):
        icon, c = self.book.by_name['Chaos Orb'].icon, ritual.CELL
        book = helper.prices.PriceBook('Test', 0, 300., 10., [helper.prices.Item(n, ex, 'Currency', icon) for n, ex in (('Chaos Orb', 10.), ('Greater Chaos Orb', 40.), ('Perfect Chaos Orb', 900.))])
        reader = ritual.Reader(book)
        for strokes, name in (0, 'Chaos Orb'), (2, 'Greater Chaos Orb'), (3, 'Perfect Chaos Orb'):
            img = favours({(2, 2): (self.art['Chaos Orb'], 1)})
            x, y = ritual.GRID_X + 2 * c, ritual.GRID_Y + 2 * c
            for n in range(strokes):            # the numeral II or III in the corner
                cv2.line(img, (round(x + .64 * c + 5 * n), round(y + .66 * c)), (round(x + .64 * c + 5 * n), round(y + .86 * c)), (240, 240, 240), 2)
            self.assertTrue(reader.find(img))
            self.assertEqual([[i.name for i in o.items] for o in reader.read(img)], [[name]])
        # the stamp of a deferred item lies over the numeral: then it can be any of them
        cv2.circle(img, (round(x + .78 * c), round(y + .76 * c)), 10, (60, 200, 235), -1)
        self.assertTrue(reader.find(img))
        self.assertEqual([(len(o.items), o.doubt) for o in reader.read(img)], [(3, True)])
        # a grade that nobody sells must not get the price of another one
        reader = ritual.Reader(helper.prices.PriceBook('Test', 0, 300., 10., [helper.prices.Item('Chaos Orb', 10., 'Currency', icon)]))
        for strokes in 0, 3:
            img = favours({(2, 2): (self.art['Chaos Orb'], 1)})
            for n in range(strokes):
                cv2.line(img, (round(x + .64 * c + 5 * n), round(y + .66 * c)), (round(x + .64 * c + 5 * n), round(y + .86 * c)), (240, 240, 240), 2)
            self.assertTrue(reader.find(img))
            self.assertEqual([o.doubt for o in reader.read(img)], [strokes > 0])

    def test_under_a_tooltip(self):
        """A tooltip dims what lies under it to a third. Its edge may run through a number."""
        img = favours({(2, 2): (self.art['Chaos Orb'], 20), (3, 2): (self.art['Divine Orb'], 3), (7, 2): (self.art['Chaos Orb'], 20), (7, 3): (self.art["Artificer's Orb"], 1)})
        x, y, c = ritual.GRID_X, round(ritual.GRID_Y + 1.5 * ritual.CELL), ritual.CELL
        img[y:y + 250, round(x + c):round(x + 7 * c) + 12] = img[y:y + 250, round(x + c):round(x + 7 * c) + 12] * .3
        got = {round((t.box[0] - x) / c) + 100 * round((t.box[1] - ritual.GRID_Y) / c): (t.name, t.count, t.text) for t in self.scanner.look(img).tags}
        self.assertEqual({k: v for k, v in got.items() if k != 207}, {202: ('Chaos Orb', 20, '200 ex'), 203: ('Divine Orb', 3, '3 div'), 307: ("Artificer's Orb", 0, got[307][2])})
        self.assertIn(' ×?', got[307][2])
        self.assertIn(got.get(207, (0, 0))[1], (0, 20))

    def test_the_offers_change(self):
        """Cells are read again when they changed, be it ever so little, and all of them in a window of a new size."""
        one = art(77)
        two = one.copy()
        two[56:68, 56:68, 1] = np.clip(two[56:68, 56:68, 1].astype(int) + 14, 0, 255)
        art_of = {'One Essence': one, 'Another Essence': two}
        y, x, c = (round(v) for v in (ritual.GRID_Y + ritual.CELL, ritual.GRID_X + 4 * ritual.CELL, ritual.CELL))
        a, b = (cv2.resize(favours({(4, 1): (im, 1)})[y:y + c, x:x + c], (12, 12), interpolation=cv2.INTER_AREA).astype(int) for im in (one, two))
        self.assertLess(np.abs(a - b).max(), 15)            # like the closest two pictures in the game
        for name, im in art_of.items():
            helper.save_icon(name, im)
        reader = ritual.Reader(helper.prices.PriceBook('Test', 0, 300., 10., [helper.prices.Item(n, 1., 'Essences', helper.ICON.format(n.replace(' ', ''))) for n in art_of]))
        for name, size in ('One Essence', 1080), ('Another Essence', 1080), ('One Essence', 1080), ('One Essence', 1440), ('One Essence', 1080):
            img = favours({(4, 1): (art_of[name], 1)})
            img = img if size == 1080 else cv2.resize(img, None, fx=size / 1080, fy=size / 1080, interpolation=cv2.INTER_CUBIC)
            self.assertTrue(reader.find(img))
            (offer,) = reader.read(img)
            self.assertEqual((offer.items[0].name, round(offer.box[0] / size, 2)), (name, round((ritual.GRID_X + 4 * ritual.CELL) / 1080, 2)))

    def test_doubt(self):
        """An item whose picture is not known is sometimes taken for one that looks like it: then the picture fits badly."""
        reader, core = self.scanner.reader, np.zeros((53, 53, 3), np.float32)
        at = {i[0].name: k for k, i in enumerate(reader.items[1, 1])}
        cheap, dear, same = at['Exalted Orb'], at['Divine Orb'], at["Artificer's Orb"]
        for hit, doubt in ((dear, .9, -1., ()), False), ((dear, .75, -1., ()), True), ((dear, .9, -.01, (cheap,)), True), ((cheap, .9, -.01, (same,)), False), ((cheap, .9, -.01, (same, dear)), True):
            self.assertEqual(reader.name((1, 1), ritual.Hit(*hit, 1.), core)[1], doubt, hit)

    def test_while_a_picture_is_missing_all_of_its_kind_are_in_doubt(self):
        f = helper.icons.file(self.book.by_name['Omen of Refreshment'].icon)
        kept = f.read_bytes()
        f.unlink()
        try:
            self.scanner.use(self.book, ritual.Reader(self.book))
            got = self.scanner.look(favours({(0, 0): (self.art['Omen of Whittling'], 1), (3, 3): (self.art['Divine Orb'], 1)}))
            self.assertEqual({t.name: t.text for t in got.tags}, {'Omen of Whittling': '1.7 div ?', 'Divine Orb': '1 div'})
        finally:
            f.write_bytes(kept)
            self.scanner.use(self.book, ritual.Reader(self.book))

    def test_what_nobody_sells_in_this_league(self):
        """Its picture is known from another league: without that it would be taken for something that looks like it."""
        like = self.art['Omen of Whittling'].copy()
        cv2.circle(like, (60, 60), 9, (60, 200, 90, 255), -1)
        helper.save_icon('Omen of Nothing', like)
        book, img = helper.book(), favours({(0, 0): (like, 1), (3, 3): (self.art['Omen of Whittling'], 1)})
        for known, want in (False, [(0, 0), (3, 3)]), (True, [(3, 3)]):
            book.strangers = [helper.prices.Item('Omen of Nothing', 1., 'Ritual', helper.ICON.format('OmenofNothing'))] if known else []
            reader = ritual.Reader(book)
            self.assertTrue(reader.find(img))
            cells = [tuple(round((v - v0) / ritual.CELL) for v, v0 in zip(o.box, (ritual.GRID_X, ritual.GRID_Y))) for o in reader.read(img)]
            self.assertEqual(cells, want)

    def test_other_windows_with_cells(self):
        self.assertNotEqual(self.scanner.look(favours({(0, 0): (self.art['Divine Orb'], 1)}, dy=30)).kind, 'ritual')
        self.assertNotEqual(self.scanner.look(scenery(seed=12)).kind, 'ritual')


class Runeshape(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scanner = scan.Scanner(2)
        cls.scanner.use(helper.book())

    def page(self, rows, paper=(150, 175, 190), h=1080, face='pala.ttf', px=.0195):
        img = scenery(h * 16 // 9, h, seed=21, high=50)
        cv2.rectangle(img, (round(.03 * h), round(.08 * h)), (round(.53 * h), round(.72 * h)), (25, 30, 38), -1)
        f, jobs = font(round(px * h), face), []         # the 1 of Palatino is no small I, unlike that of Georgia
        for n, text in enumerate(rows):
            y = round((.16 + .045 * n) * h)
            cv2.rectangle(img, (round(.048 * h), y), (round(.503 * h), y + round(.04 * h)), paper, -1)
            jobs.append((.4985 * h - f.getlength(text.upper()) / 2 - .002 * h, y + .02 * h, text.upper(), f, (40, 30, 20)))
        return write(img, jobs)

    def test_rows(self):
        for h, paper in (1080, (150, 175, 190)), (1080, (235, 245, 250)), (1440, (90, 110, 120)):
            got = self.scanner.look(self.page(['1x Warding Rune of Courage', '2x Greater Iron Rune', '1x Topaz Ring', '3x Chaos Orb', 'Chaos Orb'], paper, h))
            self.assertEqual(got.kind, 'runeshape')
            self.assertEqual([(t.name, t.count, t.text) for t in got.tags],
                             [('Warding Rune of Courage', 1, '3 ex'), ('Greater Iron Rune', 2, '3 ex'), ('Topaz Ring', 1, '–'), ('Chaos Orb', 3, '30 ex'),
                              ('Chaos Orb', 0, '10 ex ×?')])         # the game writes a number in front of every reward: here it was not seen

    def test_only_the_last_words_of_a_row_were_found(self):
        img, find = self.page(['2x Greater Iron Rune', '1x Chaos Orb']), runeshape.find

        def half(*args):
            page = find(*args)
            return page._replace(rows=[(x + .52 * w, y, .48 * w, h) for x, y, w, h in page.rows])

        with mock.patch.object(runeshape, 'find', half):
            self.assertEqual([(t.name, t.count) for t in self.scanner.look(img).tags], [('Greater Iron Rune', 2), ('Chaos Orb', 1)])
            with helper.misread(self.scanner.ocr, '2X', '&X'):          # the longer name is right, also when its number cannot be read
                self.assertEqual([(t.name, t.count) for t in self.scanner.look(img).tags], [('Greater Iron Rune', 0), ('Chaos Orb', 1)])

    def test_a_lost_1(self):
        def look():
            return [t.text for t in self.scanner.look(img).tags]

        for text, price, left in ('12x', '120 ex', '2X'), ('11x', '110 ex', '1X'), ('21x', '210 ex', '2X'):
            img = self.page([f'{text} Chaos Orb', '1x Uncut Skill Gem (Level 19)', '1x Exalted Orb'], face='verdana.ttf', px=.0225)          # as wide as in the game
            self.assertEqual(look(), [price, '40 ex', '1 ex'])
            with helper.misread(self.scanner.ocr, text.upper(), left):
                self.assertEqual(look(), ['10 ex ×?', '40 ex', '1 ex'])
                for reading in 0, 1:            # it is enough when it is seen in one of the two readings
                    seen = iter([n == 3 * reading for n in range(6)])
                    with mock.patch.object(scan, 'holed', lambda *_: False), mock.patch.object(runeshape, 'unread', lambda *_: next(seen)):
                        self.assertEqual(look(), ['10 ex ×?', '40 ex', '1 ex'])
                with mock.patch.object(runeshape, 'unread', lambda *_: False):          # when its ink is too thin there is still a hole, but not in front of the first digit
                    self.assertEqual(look()[0], '20 ex' if text == '12x' else '10 ex ×?')
        with helper.misread(self.scanner.ocr, '(LEVEL 19)', '(LEVEL 9)', '(LEVEL 19)'):
            self.assertEqual(look(), ['210 ex', '40 ex ?', '1 ex'])

    def test_ink_in_front_of_a_name(self):
        """Every digit is one piece of ink. The dark edge of the strip is none, and a speck neither."""
        name, dirt = [(60 + 11 * n, 67 + 11 * n) for n in range(8)], ({}, {'edge': 1}, {'edge': 7}, {'speck': 12}, {'edge': 2, 'speck': 5})

        def unread(text, at, *ink, edge=0, speck=None, box=slice(None)):
            row = np.full((30, 160, 3), 180, np.uint8)
            for a, b in (*ink, *name):
                row[8:22, a:b] = 20
            row[30 - edge:] = 20
            if speck:
                row[14:18, speck:speck + 4] = 20
            return runeshape.unread(row[box], f'{text} CHAOSORB', [*at, 52, *((a + b) / 2 for a, b in name)])

        one, two, x = (24, 28), (31, 35), (38, 47)
        for more in dirt:
            self.assertFalse(unread('1X', (33, 42), two, x, **more), more)
            self.assertFalse(unread('11X', (26, 33, 42), one, two, x, **more), more)
            self.assertTrue(unread('1X', (33, 42), one, two, x, **more), more)           # the first 1 was not read
            self.assertTrue(unread('1X', (26, 42), one, (31, 47), **more), more)         # nor the second, which touches the x
            self.assertFalse(unread('1X', (33, 42), (31, 47), **more), more)         # here the only 1 touches it
        tight = slice(8, 22)            # letters that fill the whole box are no edge
        self.assertEqual([unread('1X', (33, 42), two, x, box=tight), unread('1X', (33, 42), one, two, x, box=tight)], [False, True])

    def test_the_first_digit_was_not_found(self):
        """The box around the text begins behind it."""
        img, find = self.page(['12x Chaos Orb', '3x Exalted Orb'], face='verdana.ttf', px=.0225), runeshape.find

        def cut_off(*args):
            page = find(*args)
            (x, y, w, h), *others = page.rows
            return page._replace(rows=[(x + 15, y, w - 15, h), *others])

        with mock.patch.object(runeshape, 'find', cut_off):
            self.assertEqual([t.text for t in self.scanner.look(img).tags], ['10 ex ×?', '3 ex'])

    def test_the_list_of_quests_is_no_page(self):
        """With a controller the page may stand anywhere. White lines on light ground at the right end of the window are none."""
        img, f = np.clip(scenery(low=-8, high=8) + np.array([115, 130, 145]), 0, 255).astype(np.uint8), font(18, 'pala.ttf')
        for n, text in enumerate(('The Search for the Crown', 'Travel to the Harbour', 'Find the lost Expedition', 'Talk to the Hooded One', 'Defeat the Warden of the Gate')):
            img = write(img, [(1876 - f.getlength(text) / 2, 300 + 40 * n, text, f, (255, 255, 255), 2, (30, 28, 25))])
        helper.label(img, 900, 500, 'Chaos Orb')
        got = self.scanner.look(img)
        self.assertEqual((got.kind, [t.name for t in got.tags]), ('ground', ['Chaos Orb']))

    def test_switched_off(self):
        self.assertNotEqual(self.scanner.look(self.page(['Warding Rune of Courage']), ('ground', 'rumours')).kind, 'runeshape')


class Rumours(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scanner = scan.Scanner(2)
        cls.scanner.use(helper.book())
        cls.scanner.islands = ISLANDS

    def panel(self, *texts):
        img = scenery(seed=31, high=60)
        cv2.rectangle(img, (780, 240), (1140, 620), (22, 28, 34), -1)
        cv2.rectangle(img, (800, 290), (1120, 520), (205, 222, 232), -1)
        jobs = [(960, 265, 'UNCHARTED WATERS', font(26), (225, 205, 160)), (960, 312, 'USE A LOGBOOK TO CHART THE AREA', font(15), (110, 80, 50)),
                (960, 560, 'CONSUMES:', font(20), (190, 170, 130)), (960, 595, 'Expedition Logbook', font(19), (240, 240, 240))]
        jobs += [(960, 385 + 45 * n, t, font(23, 'segoepr.ttf'), (30, 25, 25)) for n, t in enumerate(texts)]
        return write(img, jobs)

    def test_islands(self):
        got = self.scanner.look(self.panel('Cold as ice...', "It's dry at least...", 'Nobody knows this one...'))
        self.assertEqual(got.kind, 'rumours')
        self.assertEqual([(t.text, t.level) for t in got.tags], [('A+ · Frigid Bluffs · Old Expedition', 2), ('D · Sloughed Gully · Monsters', 0), ('?', 0)])

    def test_without_the_sheet(self):
        self.scanner.islands = []
        self.assertEqual(self.scanner.look(self.panel('Cold as ice...')).kind, 'ground')
        self.scanner.islands = ISLANDS

    def test_match(self):
        self.assertEqual(rumours.match('Sowetking (ishy..', ISLANDS).place, 'Bleached Shoals')
        self.assertIsNone(rumours.match('Warm but risky...', ISLANDS))
        self.assertIsNone(rumours.match('', ISLANDS))
        self.assertIsNone(rumours.match('anything', []))

    def test_sheet(self):
        text = '"Rumor","Map Type","Mods","Rating"\n"Cold as ice","Frigid Bluffs","Old Expedition","A+"\n"Bosses","","",""\n"Aldurs","","Buffs","S+(is a gamble)"\n"x","","",""\n"No grade","a","b","Best"\n'
        self.assertEqual(rumours.parse(text), [ISLANDS[0], Island('Aldurs', '', 'Buffs', 'S+')])
        self.assertEqual(rumours.parse('<html>'), [])


if __name__ == '__main__':
    unittest.main()
