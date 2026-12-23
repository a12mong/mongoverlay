"""The numbers on items, written by the tests in the two typefaces the program knows: with a pen, from the same points, but by another way than the program draws them."""
import unittest
from unittest import mock

import cv2
import numpy as np
from PIL import Image, ImageDraw

from . import helper
from .test_windows import art, favours
from mongpoe2assist.overlay import digits, ritual, scan

NUMBERS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 17, 18, 19, 20, 21, 23, 31, 41, 47, 51, 61, 71, 81, 91, 100, 101, 110, 111, 112, 113, 121, 131, 141, 171, 211, 311, 411, 1000, 1111]
WINDOWS = 1440, 1080, 1011, 900, 720


def pen(img, x, y, value, thai=False, light=1., fine=6, whole=False):
    """Write a number on an item whose picture has its corner at x, y: white, with a dark line of 1.2 px around it in a window of any size.
    The last digits can be dimmed: `light` may be one value for each. whole: every digit begins on a whole px."""
    face, u = digits.THAI if thai else digits.ENGLISH, len(img) / ritual.HIGH
    x, y, k = round(x + face.x * u), round(y + face.y * u), fine * u / digits.FINE
    h, w = min(round(20 * u), len(img) - y + 4), min(round((14 * len(str(value)) + 6) * u), img.shape[1] - x + 4)
    ink = np.zeros((h, w), np.float32)
    for n, d in enumerate(str(value)):
        im, far = Image.new('L', (w * fine, h * fine)), sum(face.digits[int(c)][0] for c in str(value)[:n]) * k
        far = round(far / fine) * fine if whole else far
        for stroke in face.digits[int(d)][1].split(';'):
            points = [tuple(4 * fine + k * float(v) for v in p.split(',')) for p in stroke.split()]
            points = [(px + far, py) for px, py in points]
            wide = k * sum(face.pen) / 2
            ImageDraw.Draw(im).line(points, 255, round(wide), 'curve')
            for px, py in points[0], points[-1]:
                ImageDraw.Draw(im).ellipse((px - wide / 2, py - wide / 2, px + wide / 2, py + wide / 2), 255)
        ink = np.maximum(ink, cv2.resize(np.asarray(im), (w, h), interpolation=cv2.INTER_AREA) / 255 * (light if isinstance(light, float) else light[n]))
    far = cv2.distanceTransform((cv2.resize(ink, None, fx=fine, fy=fine, interpolation=cv2.INTER_LINEAR) < .4 * np.min(light)).astype(np.uint8), cv2.DIST_L2, 5) / fine
    dark = cv2.resize(np.clip(1.7 - far, 0, 1), (w, h), interpolation=cv2.INTER_AREA)
    a, b = max(0, 4 - x), max(0, 4 - y)
    part = img[y - 4 + b:y - 4 + h, x - 4 + a:x - 4 + w]
    part[:] = part * (1 - dark[b:, a:, None]) * (1 - ink[b:, a:, None]) + 255 * ink[b:, a:, None]


def window(items, high=1080, thai=False):
    """The Favours window as the game draws it at this height; items: {(column, row): (picture, number)}."""
    img, k = favours({at: (im, None) for at, (im, _) in items.items()}), high / ritual.HIGH
    img = img if k == 1 else cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    for (c, r), (_, number) in items.items():
        if number:
            pen(img, (ritual.GRID_X + c * ritual.CELL) * k, (ritual.GRID_Y + r * ritual.CELL) * k, number, thai)
    return img


class Numbers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = helper.book()
        cls.art = {i.name: art(n) for n, i in enumerate(cls.book.items) if i.icon}
        for name, im in cls.art.items():
            helper.save_icon(name, im)
        cls.scanner = scan.Scanner(2)
        cls.scanner.use(cls.book, ritual.Reader(cls.book))

    def counts(self, img):
        """{(column, row): number} of what the scanner reads."""
        k, c = len(img) / ritual.HIGH, ritual.CELL
        self.scanner.reader.forget()
        return {(round((t.box[0] / k - ritual.GRID_X) / c), round((t.box[1] / k - ritual.GRID_Y) / c)): t.count for t in self.scanner.look(img).tags}

    def test_every_number_in_every_window(self):
        """In both typefaces, also where the digits are 7 px high. The text reader gets a third of them there."""
        self.enterContext(mock.patch.dict(ritual.PILES, Currency=5000))          # more than ever lie there
        cells = [(c, r) for r in range(0, 10, 2) for c in range(12)][:len(NUMBERS)]
        items = {at: (self.art[('Divine Orb', "Artificer's Orb", 'Regal Orb')[i % 3]], n) for i, (at, n) in enumerate(zip(cells, NUMBERS))}
        for thai in False, True:
            for high in WINDOWS:
                got = self.counts(window(items, high, thai))
                self.assertEqual({n: got.get(at) for at, n in zip(cells, NUMBERS) if got.get(at) not in (0, n)}, {}, (thai, high))
                self.assertGreater(sum(got[at] == n for at, n in zip(cells, NUMBERS)), .95 * len(NUMBERS), (thai, high))

    def test_what_stands_beside_a_number(self):
        """The bright frame of a deferred item is no 1, nor is a stripe in the picture of the item a further digit, nor one that stands too far away. And a glowing frame is no edge of a tooltip."""
        for thai in False, True:
            for high in 1080, 1011, 900:
                k, wide = high / ritual.HIGH, 19 if thai else 16
                img = window({(n, 1): (self.art['Divine Orb'], 23) for n in range(5)}, high, thai)
                top, left = (ritual.GRID_Y + ritual.CELL) * k, [(ritual.GRID_X + n * ritual.CELL) * k for n in range(5)]
                for n, dx, w in (0, 2., 2), (1, 0., 1), (2, 6 + wide, 1), (3, 42., 9):
                    x = round(left[n] + dx * k)
                    img[round(top) + 1:round(top + 50 * k), x:x + w] = (120, 220, 250) if n != 2 else (150, 150, 150)
                pen(img, left[4] + (wide + 1) * k, top, 1, thai)         # 3 px further than the next digit would stand
                got = self.counts(img)
                self.assertEqual([got.get((n, 1)) for n in range(5)], [23] * 5, (thai, high))

    def test_a_tooltip_over_a_part_of_it(self):
        """Its edge dims what lies under it: then there may be more digits than can be read."""
        for thai in False, True:
            img = window({(2, 2): (self.art['Chaos Orb'], None), (5, 2): (self.art['Chaos Orb'], 20), (7, 2): (self.art['Divine Orb'], 4)}, 1011, thai)
            k = 1011 / ritual.HIGH
            pen(img, (ritual.GRID_X + 2 * ritual.CELL) * k, (ritual.GRID_Y + 2 * ritual.CELL) * k, 20, thai, (1., .35))
            self.assertEqual(self.counts(img), {(2, 2): 0, (5, 2): 20, (7, 2): 4}, thai)

    def test_the_edge_of_a_tooltip_through_the_digits(self):
        """What is left of an 8 when its left half is dimmed looks like a 3: such a number is not read at all."""
        items = {(c, r): (self.art['Chaos Orb'], 80 + c + r) for r in (1, 3) for c in range(9)}
        for thai in False, True:
            img = window(items, 1011, thai).astype(np.float32)
            k = 1011 / ritual.HIGH
            for c, r in items:
                x0, y0, x1, y1 = (round((v0 + n * ritual.CELL) * k) for v0, n in ((ritual.GRID_X, c), (ritual.GRID_Y, r), (ritual.GRID_X, c + 1), (ritual.GRID_Y, r + 1)))
                edge = x0 + round((7 + 1.5 * c) * k)
                img[y0:y1, slice(edge, x1) if r == 1 else slice(x0, edge)] *= .28
            got = self.counts(img.astype(np.uint8))
            self.assertEqual({at: got[at] for at, (_, n) in items.items() if got.get(at, 0) not in (0, n)}, {}, thai)
            self.assertGreater(len(got), 9)

    def test_an_item_and_its_number_are_equally_bright(self):
        """When only one of them is dimmed, something lies over it, and the number may be another one."""
        img = np.full((1011, 300, 3), 10, np.uint8)
        pen(img, 100, 100, 47)
        self.assertEqual([(n and n.value) for n in (digits.number(img, 100, 100, light) for light in (1., .8, .3, 1.5))], [47, 47, None, None])
        dim = (img * .3).astype(np.uint8)
        self.assertEqual([(n and n.value) for n in (digits.number(dim, 100, 100, light) for light in (.3, 1.))], [47, None])

    def test_at_the_edge_of_the_picture(self):
        for thai in False, True:
            img = np.full((900, 60, 3), 10, np.uint8)
            pen(img, -2, -3, 7, thai)
            self.assertEqual(digits.number(img, -2, -3, 1., thai).value, 7)
            self.assertIsNone(digits.number(img, 40, 880, 1., thai))

    def test_numbers_on_whole_px(self):
        """In a small window a number may stand a whole one beside the place that its size tells: a 6 that is looked for too far left ends as a 1."""
        for thai in False, True:
            face, u = digits.THAI if thai else digits.ENGLISH, 720 / ritual.HIGH
            for value in 6, 47, 120:
                for x in range(3):
                    for y in range(3):
                        img = np.full((720, 90, 3), 10, np.uint8)
                        pen(img, 20 + x, 20 + y, value, thai)           # its first px is a rounded one
                        there = [20 + v + round(20 + w * u) - 20 - w * u for v, w in ((x, face.x), (y, face.y))]
                        got = digits.number(img, there[0] + 1, there[1] - 1, 1., thai)
                        self.assertEqual(got and got[:2], (value, True), (thai, value, x, y))
            for value in 8295, 2446, 781, 1006, 47:             # and so may each of its digits
                for at in 20, 20.4, 20.8:
                    img = np.full((720, 90, 3), 10, np.uint8)
                    pen(img, at, at, value, thai, whole=True)
                    self.assertEqual(digits.number(img, at, at, 1., thai)[:2], (value, True), (thai, value, at))

    def test_a_number_on_something_bright(self):
        """The dark line around the digits tells them from what is behind them, and there is more of it than is needed."""
        for thai in False, True:
            for high in WINDOWS[1:]:
                for value in 3, 8, 20, 47, 16, 120:
                    img = np.full((high, 90, 3), 230, np.uint8)
                    pen(img, 20, 20, value, thai)
                    self.assertEqual(digits.number(img, 20, 20, 1., thai)[:2], (value, True), (thai, high, value))

    def test_a_shade_is_no_digit(self):
        """Something that can hardly be seen beside a number, whatever its shape."""
        for thai in False, True:
            for high in WINDOWS:
                img = np.full((high, 120, 3), 10, np.uint8)
                pen(img, 20, 20, 31, thai, (1., .05))
                self.assertEqual(digits.number(img, 20, 20, 1., thai)[:2], (3, True), (thai, high))

    def test_nothing_is_brighter_than_white(self):
        """A 1 that is wider than expected only seems so, and the digits behind it would be too dark beside it."""
        g = np.full((40, 40), 10, np.float32)
        g[15:23, 15:17] = 255
        like, bright = digits._maps(g, digits.shapes(False, 720))
        self.assertGreater(like[1].max(), .7)
        self.assertEqual(bright.max(), 255)

    def run_(self, *spots):
        """What becomes of these likenesses side by side: ({digit: likeness}, brightness) at every place where a digit can stand."""
        like, bright, x = np.zeros((10, 300)), np.full((10, 300), 100.), 5
        for some, light in spots:
            for d, v in some.items():
                like[d, x] = v
            bright[:, x] = light
            x += digits.ENGLISH.digits[max(some, key=some.get)][0]
        return digits._run(like, bright, 5, 1, digits.ENGLISH, digits.FINE / digits.PARTS)[2]

    def test_what_makes_a_number_sure(self):
        one = {1: .95, 4: .6}, 250.
        for spots, want in (([one], (1, True)), ([one, ({2: .9, 7: .7}, 240.)], (12, True)),
                            ([one, ({2: .8, 7: .77}, 240.)], (12, False)),          # a 2 or a 7?
                            ([({2: .64}, 250.)], None),                                 # hardly like any digit
                            ([one, ({0: .7}, 200.)], (1, False)),                       # is that one more?
                            ([one, ({0: .75}, 240.)], (10, False)), ([({0: .7, 1: .75}, 240.), one], (11, True)),            # an edge of the item may look a little like a further digit, but not like the first
                            ([one, ({0: .9}, 160.)], (1, False)), ([one, ({0: .5}, 200.)], (1, True)), ([one, ({0: .7}, 60.)], (1, True)),
                            ([one, ({0: .9}, 60.)], (1, False)),                        # as dark as under a tooltip, but clear
                            ([({0: .95}, 250.), one], None)):                           # no number begins with a 0
            got = self.run_(*spots)
            self.assertEqual(got and got[:2], want, spots)

    def test_the_text_reader_has_a_say_where_a_digit_is_in_doubt(self):
        numbers = [digits.Number(12, True, .9), digits.Number(12, False, .9), digits.Number(12, False, .9), None]
        offers = [ritual.Offer((0, 0, 50, 50), [], False, 1., (0, 0))] * 4
        with mock.patch.object(digits, 'read', lambda *a: (numbers, True)), mock.patch.object(self.scanner, '_read', lambda img, boxes, lights: [12, 72][:len(boxes)]):
            self.assertEqual(self.scanner._counts(None, offers), [12, 12, 0, None])
        self.assertTrue(self.scanner.thai)          # tried first the next time
        with mock.patch.object(digits, 'number', lambda *a: tried.append(a[4]) or digits.Number(3, True, .9)):
            tried = []
            self.scanner._counts(np.zeros((1080, 90, 3), np.uint8), offers)
        self.assertEqual(tried, [True] * 4)

    def test_another_typeface(self):
        """Other digits may look much like these, but not all of them. They are left to the text reader."""
        few, many = [digits.Number(4, True, .9), None, None], [digits.Number(4, True, .83), digits.Number(7, True, .8)]
        for numbers in few, many:
            turns = iter(numbers * 2)
            with mock.patch.object(digits, 'number', lambda *a: next(turns)):
                self.assertIsNone(digits.read(None, [(0, 0)] * len(numbers), [1.] * len(numbers)))

    def test_how_many_fit_into_a_cell(self):
        item = helper.prices.Item
        for name, kind, want in (('Chaos Orb', 'Currency', 40), ('Cryptic Key', 'Currency', 1), ('Omen of Light', 'Ritual', 10), ('Verisium', 'Verisium', 1000), ('Warding Starlit Ore', 'Verisium', 1), ('Breachstone', 'Breach', 1),
                                 ('Breach Splinter', 'Breach', 300), ('Simulacrum Splinter', 'Fragments', 300), ('Deadly Fate', 'Fragments', 1), ('Uncut Skill Gem (Level 19)', 'UncutGems', 1), ('Headhunter', 'UniqueAccessories', 1)):
            self.assertEqual(ritual.most(item(name, 1., kind)), want, name)


if __name__ == '__main__':
    unittest.main()
