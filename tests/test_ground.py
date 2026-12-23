"""Labels on the ground, drawn here, through the real text reader."""
import json
import unittest
from unittest import mock

import cv2
import numpy as np

from . import helper
from .helper import font, label, misread, scenery, write
from mongpoe2assist.core import paths, prices
from mongpoe2assist.core.ocr import Line
from mongpoe2assist.overlay import ground, scan

ORANGE, YELLOW, BLUE = (175, 96, 37), (255, 255, 119), (136, 136, 255)


def label_only(text, **look):
    img = scenery()
    label(img, 800, 400, text, **look)
    return img


class Ground(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scanner = scan.Scanner(2)
        cls.scanner.use(helper.book())

    def look(self, img, kinds=('ground',)):
        got = self.scanner.look(img, kinds)
        self.assertEqual(got.kind, 'ground')
        return {(t.name, t.count): t for t in got.tags}

    def test_prices_at_their_labels(self):
        img = scenery()
        want = {('Divine Orb', 1): label(img, 500, 300, 'Divine Orb'), ('Exalted Orb', 20): label(img, 900, 420, '20x Exalted Orb', (0, 0, 0), (240, 180, 90)),
                ('Chaos Orb', 1): label(img, 1300, 640, 'Chaos Orb', (170, 158, 130)), ('Omen of Whittling', 1): label(img, 700, 800, 'Omen of Whittling', (255, 0, 0), (255, 255, 255), (255, 0, 0)),
                ('Uncut Skill Gem (Level 19)', 1): label(img, 1200, 200, 'Uncut Skill Gem (Level 19)', (20, 160, 160))}
        label(img, 300, 900, '217 Gold')
        label(img, 1500, 900, 'Heavy Belt', YELLOW)
        label(img, 1500, 500, 'Checkpoint')
        got = self.look(img)
        self.assertEqual(got.keys(), want.keys())
        for k, box in want.items():
            self.assertLess(max(abs(a - b) for a, b in zip(got[k].box, box)), 6, k)
        self.assertEqual(got['Exalted Orb', 20].text, '20 ex')
        self.assertEqual(got['Omen of Whittling', 1].text, '1.67 div')

    def test_prices_of_yesterday_are_a_guess(self):
        img, fresh = label_only('Divine Orb'), self.scanner.book
        try:
            for age, text in (3600, '1 div'), (2 * 86400, '1 div ?'):          # the site cannot be reached, or the program was not in use for a while
                self.scanner.use(helper.book(age=age))
                self.assertEqual(self.look(img)['Divine Orb', 1].text, text)
        finally:
            self.scanner.use(fresh)

    def test_labels_that_touch(self):
        img = scenery(seed=2)
        names = 'Divine Orb', '7x Chaos Orb', 'Exalted Orb', 'Greater Iron Rune', '3x Regal Orb'
        for n, name in enumerate(names):
            label(img, 960, 400 + 30 * n, name, (0, 0, 0), (230 - 20 * n, 190, 60 + 30 * n), (90, 60, 20))
        self.assertEqual(self.look(img).keys(), {('Divine Orb', 1), ('Chaos Orb', 7), ('Exalted Orb', 1), ('Greater Iron Rune', 1), ('Regal Orb', 3)})

    def test_a_neighbour_is_no_digit(self):
        """Between two labels side by side there is a gap or a border: that is no '1' in front of the number."""
        for seed, gap in enumerate((0, 3, 7, 12, 17, 22)):
            img = scenery(seed=20 + seed)
            x, y, w, h = label(img, 600, 400, '9 Gold')
            left = label(img.copy(), 900, 400, '20x Exalted Orb', (0, 0, 0), (240, 180, 90))[0]
            label(img, 900 - left + x + w + gap, 400, '20x Exalted Orb', (0, 0, 0), (240, 180, 90))
            label(img, 1300, 600, '6x Divine Orb', (255, 0, 0), (255, 255, 255), (255, 0, 0))
            self.assertEqual(self.look(img).keys(), {('Exalted Orb', 20), ('Divine Orb', 6)}, gap)

    def test_a_neighbour_is_no_number(self):
        """The name of the label in front, right next to this one and of the same look, is not a number that was not read."""
        for gap in 0, 2, 5:
            img = scenery(seed=40 + gap)
            for n, names in enumerate((('Orb of Alchemy', 'Divine Orb'), ('Vaal Orb', 'Orb of Augmentation', 'Regal Orb'), ('5x Chaos Orb', 'Exalted Orb'))):
                x = 500
                for name in names:
                    left, _, w, _ = label(img.copy(), 900, 400, name)
                    label(img, 900 - left + x, 300 + 150 * n, name)
                    x += w + gap
            self.assertEqual(self.look(img).keys(), {('Divine Orb', 1), ('Orb of Augmentation', 1), ('Regal Orb', 1), ('Chaos Orb', 5), ('Exalted Orb', 1)}, gap)

    def test_a_neighbour_that_is_not_known(self):
        """It takes nothing away from the label right next to it; but one word more may belong to the name."""
        img = scenery(seed=70)
        for n, names in enumerate((('Unheard-of Thing', 'Exalted Orb'), ('3x Omen of Whittling', 'Unheard-of Thing'), ('Unheard-of Thing', '7x Chaos Orb', 'Divine Orb'))):
            x = 500
            for name in names:
                left, _, w, _ = label(img.copy(), 900, 400, name)
                label(img, 900 - left + x, 300 + 150 * n, name)
                x += w
        got = self.look(img)
        self.assertEqual(got.keys(), {('Exalted Orb', 1), ('Omen of Whittling', 3), ('Chaos Orb', 7), ('Divine Orb', 1)})
        self.assertEqual(got['Exalted Orb', 1].text, '1 ex ?')
        # and what is found that way gives way to a proper reading of the same label
        real = ground._look
        def look(*args):
            return [[f._replace(beside=True, whole=False) for f in got] + got for got in real(*args)]
        with mock.patch.object(ground, '_look', look):
            self.assertEqual([t.text for t in self.scanner.look(label_only('5x Exalted Orb')).tags], ['5 ex'])

    def test_a_text_is_never_higher_than_its_label(self):
        """Scenery above a label is sometimes taken for a part of the text. Then the thin digits would be too small to read."""
        for seed in 52, 53:
            img = scenery(seed=seed)
            x, y, w, h = label(img, 900, 500, '12x Exalted Orb', (0, 0, 0), (240, 130, 80), (30, 0, 0), face='verdana.ttf')
            for up, down in (0, 0), (3, 0), (5, 1), (6, 2), (1, 6):
                s = ground.strip(img, (x - 2, y - up, w + 4, h + up + down))
                self.assertEqual((s.top, s.bottom), (y + 1, y + h - 1), (up, down))
                self.assertTrue(y <= s.y and s.y + s.h <= y + h, (up, down, s))

    def test_a_lost_1(self):
        """The thinnest digit is lost most easily, and '2x' for '21x' is a wrong price. It leaves a hole."""
        numbers = ('21x', '2X'), ('12x', '2X'), ('115x', '15X'), ('11x', '1X')
        for px in 17, 19, 22, 25:
            img = scenery(seed=50)
            for n, (text, _) in enumerate(numbers):
                label(img, 900, 300 + 100 * n, f'{text} Exalted Orb', (0, 0, 0), (240, 180, 90), px=px, high=round(1.6 * px), face='verdana.ttf')         # as wide as in the game
            self.assertEqual(sorted(t.count for t in self.scanner.look(img).tags), [11, 12, 21, 115], px)
            for text, left in numbers:
                with misread(self.scanner.ocr, text.upper(), left):
                    self.assertEqual([t.text for t in self.scanner.look(img).tags if t.count not in (11, 12, 21, 115)], ['1 ex ×?'], (px, text))

    def test_more_ink_than_letters(self):
        """Two 1s may stand so close together that there is no hole where one of them was lost."""
        for px in 17, 22:
            img = scenery(seed=52)
            label(img, 900, 300, '111x Exalted Orb', (0, 0, 0), (240, 180, 90), px=px, high=round(1.6 * px), face='verdana.ttf')
            with mock.patch.object(ground, 'holed', return_value=False):
                self.assertEqual(list(self.look(img)), [('Exalted Orb', 111)], px)
                with misread(self.scanner.ocr, '111X', '11X'):
                    self.assertEqual(list(self.look(img)), [('Exalted Orb', 0)], px)
        for text, inks, more in (('20x Orb', (0, 1, 2, 4, 5), False), ('20x Orb', (0, .5, 1, 2, 4, 5), True), ("' 20x Orb", (0, 2, 3, 4, 6), False), ('20 x Orb', (0, 1, 3, 5), False), ('20 x Orb', (0, .5, 1, 3, 5), True),
                                 ('20x    Orb', (0, 1, 2, 4, 7, 8), False), ('20x    Orb', (0, .5, 1, 2, 4, 7, 8), True)):          # with a picture between number and name
            self.assertEqual(ground._crowded(range(len(text)), 2, ground.COUNT.match(text), inks), more, (text, inks))

    def test_where_the_ink_is(self):
        """The middle of each letter, without specks; and nothing at all where the border of the label may still be in the picture."""
        f = ground._Found(ground.Strip(10, 330, 15, 45, 20., 20., (True, True), (True, True), (), (10, 330)), 10, 330, (20, 300, 12), None, True, False, True, False)
        middles = tuple(x + 4.5 for x in range(10, 290, 20))
        for spoilt, want in ((), (19, middles)), ((29, 31, 33, 35), (19, middles)), ((25, 35, 33, 35), (19, (14.5, 24., *middles[1:]))), ((30, 45, 10, 11), (None, ())):
            img = np.full((60, 340, 3), 90, np.uint8)
            img[15:45, 10:330] = 20
            for x in range(20, 300, 20):
                img[20:40, x:x + 9] = 255
            if spoilt:
                img[spoilt[0]:spoilt[1], spoilt[2]:spoilt[3]] = 255
            self.assertEqual(ground._own(img, f)[4:], want, spoilt)
        self.assertEqual(ground._own(img, f._replace(left=100, right=100)), (100, 100, 0, 0, None, ()))         # hardly a text at all

    def test_a_number_that_was_not_read_at_all(self):
        img = scenery(seed=51)
        for n, text in enumerate(('3x Chaos Orb', '11x Exalted Orb', 'Divine Orb', 'Totemic Greatclub')):
            label(img, 900, 300 + 100 * n, text, face='verdana.ttf')
        for number, text in ('3X ', '10 ex ×?'), ('11X ', '1 ex ×?'):
            with misread(self.scanner.ocr, number, ''):
                self.assertIn(text, [t.text for t in self.look(img).values()])
            with misread(self.scanner.ocr, number, '', number):           # lost once only
                self.assertNotIn(text, [t.text for t in self.look(img).values()])
        self.assertEqual({t.count for t in self.look(img).values()}, {3, 11, 1})

    def test_a_spoilt_x(self):
        """'3N Exalted Orb' is no vote for a single one."""
        img = label_only('3x Exalted Orb', face='verdana.ttf')
        for readings, text in (('3N', '3X', '3N'), '1 ex ×?'), (('3X', '3N', '3X'), '3 ex'), (('3N', '3X', '3X'), '3 ex'), (('3X', '3N', '3N'), '1 ex ×?'), (('3N',), '1 ex ×?'):
            with misread(self.scanner.ocr, '3X', *readings):
                self.assertEqual([t.text for t in self.look(img).values()], [text], readings)

    def test_a_digit_read_twice(self):
        """A wide 0 is sometimes a '0' in one step of the reader and an 'O' in the next: '120x' must not become '1200x'."""
        ocr = self.scanner.ocr
        for steps, text in ('1.20O.x', '120x'), ('1.20.O.x', '120Ox'), ('B8.x', '8x'), ('S5S.0.x', '50x'), ('.1I.1.x', '11x'), ('B.O.O.T', 'BOOT'), ('I.l.l', 'Ill'), ('Il.l', 'Ill'):
            best = np.array([0 if c == '.' else ocr.letters.index(c) for c in steps])
            line = ocr._text(best, np.full(len(best), .9), 8.)
            self.assertEqual((line.text, len(line.at)), (text, len(text)), steps)

    def test_a_z_in_a_number(self):
        """The Thai game's 2 is sometimes read as a Z. In the English game that may be a 7, too: then the number is not known."""
        for read, thai, english in ('ZX DIVINE ORB', '2X DIVINE ORB', 0), ('zx Divine Orb', '2x Divine Orb', 0), ('1Z5x Divine Orb', '125x Divine Orb', 0), ('ZERPHI', 'ZERPHI', None), ('Divine Orb Zx', 'Divine Orb Zx', None):
            with mock.patch.object(self.scanner.ocr, '_text', return_value=Line(read, .9, tuple(range(len(read))))):
                texts = [self.scanner.ocr.read([np.zeros((30, 200, 3), np.uint8)], thai=t)[0].text for t in (True, False)]
            self.assertEqual(texts, [thai, read])
            if english is not None:
                self.assertEqual(self.scanner.names.find(read).count, english)

    def test_a_first_digit_that_was_lost(self):
        """Ink well before the first letter: such a reading does not count."""
        s = ground.Strip(100, 400, 90, 120, 95., 20., (True, True), (True, True), (), (100, 400))
        for begins, count in (109, 11), (120, 0):
            f = ground._Found(s, 100, 400, (begins, 390, 12), self.scanner.names.find('11x Divine Orb'), True, False, True, False)
            lines = [[Line('11x Divine Orb', .99, (x, x + 8, x + 16, *range(x + 30, x + 162, 12)))] for x in (14, 12)]        # one more reading that lost it, one that hides that
            with mock.patch.object(ground, '_own', return_value=(100, 400, .4, .4, 8, ())):
                self.assertEqual(ground._checked(scenery(), [f], mock.Mock(read=mock.Mock(side_effect=lines)), self.scanner.names, None)[0].match.count, count)

    def test_a_1_that_two_readings_lost(self):
        """A 1 is easily lost and hardly ever made up: when one of three readings has one more than the others, the number is not sure."""
        s = ground.Strip(100, 400, 90, 120, 95., 20., (True, True), (True, True), (), (100, 400))
        for first, others, count in ('1111x', '111x', 0), ('121x', '12x', 0), ('12x', '112x', 112), ('42x', '2x', 2):
            f = ground._Found(s, 100, 400, (109, 390, 12), self.scanner.names.find(f'{first} Divine Orb'), True, False, True, False)
            name = 18 + 8 * len(others)
            line = Line(f'{others} Divine Orb', .99, (*range(10, name - 7, 8), *range(name, name + 109, 12)))
            with mock.patch.object(ground, '_own', return_value=(100, 400, .4, .4, 8, ())):
                self.assertEqual(ground._checked(scenery(), [f], mock.Mock(read=lambda crops: [line] * len(crops)), self.scanner.names, None)[0].match.count, count, first)

    def test_a_line_that_shines_through(self):
        """The edge of something behind the label, between the number and the name, is no end of the label."""
        real, cut = ground._own, 8 + round(font(19).getlength('2X '))
        for text, want in ('2x Divine Orb', '2 div'), ('Divine Orb', '1 div'):
            def own(img, f):
                left, right, *more = real(img, f)
                return (left + cut * (text[0] == '2'), right, *more)
            with mock.patch.object(ground, '_own', own):
                self.assertEqual([t.text for t in self.scanner.look(label_only(text)).tags], [want])

    def test_a_wrong_level(self):
        img = label_only('Uncut Skill Gem (Level 19)')
        self.assertEqual([t.text for t in self.look(img).values()], ['40 ex'])
        for readings in ('(LEVEL 9)', '(LEVEL 19)'), ('(LEVEL 19)', '(LEVEL 9)', '(LEVEL 19)'):
            with misread(self.scanner.ocr, '(LEVEL 19)', *readings):
                self.assertEqual([(t.name, t.text) for t in self.look(img).values()], [('Uncut Skill Gem (Level 19)', '40 ex ?')], readings)

    def test_a_hidden_number_leaves_a_doubt(self):
        for hidden in 8, 16, 24:
            img = scenery(seed=30)
            x, y, w, h = label(img, 900, 500, '20x Exalted Orb', (0, 0, 0), (240, 180, 90))
            img[y - 20:y + h + 20, x - 200:x + hidden] = (24, 20, 18)      # a panel in front of it
            for t in self.look(img).values():
                self.assertTrue(t.count == 20 or t.text.endswith('?'), (hidden, t))

    def test_half_a_label_is_never_taken_for_the_cheap_thing(self):
        """'Perfect Orb of Augmentation' with something over a part of its first word. (Up to the space nobody could tell.)"""
        for hidden in 25, 45, 65:
            img = scenery(seed=3)
            x, y, w, h = label(img, 900, 500, 'Perfect Orb of Augmentation')
            img[y - 20:y + h + 20, x - 30:x + hidden] = scenery(200, h + 40, seed=4)[:, :30 + hidden]
            for t in self.look(img).values():
                self.assertTrue(t.name.startswith('Perfect') or t.text.endswith('?'), (hidden, t))

    def covered(self, text, hidden, side, seed, **look):
        """A label of which `hidden` px lie beyond the edge of the screen, or under a window with a frame."""
        img, screen = scenery(seed=seed), side.startswith('screen')
        w = label(img.copy(), 960, 500, text, **look)[2]
        left = side.endswith('left')
        x = (w // 2 - hidden if left else 1920 - w // 2 + hidden) if screen else 700
        a, y, w, h = label(img, x, 500, text, **look)
        if not screen:
            edge = a + hidden if left else a + w - hidden
            img[60:1000, edge - 400 if left else edge:edge if left else edge + 400] = (16, 18, 22)
            img[60:1000, edge - 3 if left else edge + 1:edge - 1 if left else edge + 3] = (40, 60, 75)
        return list(self.look(img).values())

    def test_a_label_under_the_edge_of_a_window(self):
        """Also when it ends just between two words: '20x' hidden leaves a clean 'Exalted Orb'."""
        f, big = font(19), {'ink': (0, 0, 0), 'paper': (240, 180, 90)}
        for side in 'window left', 'screen left':
            gap = round(f.getlength('20X ')) + 5
            for hidden in 10, 19, gap - 2, gap, gap + 2:
                for t in self.covered('20x Exalted Orb', hidden, side, 31, **big):
                    self.assertTrue(t.text.endswith('?'), (side, hidden, t))
            gap = round(f.getlength('PERFECT ')) + 5
            for hidden in gap - 2, gap, gap + 2:
                for t in self.covered('Perfect Orb of Augmentation', hidden, side, 32):
                    self.assertTrue(t.text.endswith(' ?'), (side, hidden, t))       # not only the number: it may be another thing
        name, look = json.loads(paths.asset('names.json').read_text(encoding='utf-8'))['Perfect Orb of Augmentation'], {'px': 20, 'high': 34, 'face': 'LeelawUI.ttf'}
        self.assertTrue(name.startswith('Orb of Augmentation '))        # the grade comes last in the Thai game
        gap = round(font(20, look['face']).getlength(name[len('Orb of Augmentation'):])) + 5
        for side in 'window right', 'screen right':
            for hidden in gap - 2, gap, gap + 2:
                for t in self.covered(name, hidden, side, 33, **look):
                    self.assertTrue(t.text.endswith('?'), (side, hidden, t))

    def test_a_label_on_black_ground(self):
        """Its frame is not seen there, and its text is found in a tighter box."""
        for name in 'Exalted Orb', 'Omen of Whittling':
            img = scenery(seed=71)
            img[550:850, 200:1250] = 0
            label(img, 800, 700, name, (170, 158, 130), px=22, high=34)
            self.assertEqual(self.look(img).keys(), {(name, 1)})
        # it looks like another label of this name. A tooltip does not: that is about the thing that has its tag already
        for ink, px, found in ((170, 158, 130), 22, [300, 700]), ((255, 255, 255), 22, [300]), ((170, 158, 130), 30, [300]):
            img = scenery(seed=71)
            img[550:850, 200:1250] = 0
            label(img, 800, 300, 'Exalted Orb', (170, 158, 130), px=22, high=34)
            label(img, 800, 700, 'Exalted Orb', ink, px=px, high=34)
            self.assertEqual(sorted(round(t.box[1] + t.box[3] // 2, -1) for t in self.scanner.look(img, ('ground',)).tags), found, (ink, px))

    def test_the_same_thing_many_times(self):
        """Labels of one width above each other have ends that go on, too, and hide nothing."""
        for high in 30, 32:
            img = scenery(seed=34)
            for n in range(4):
                label(img, 960, 400 + high * n, '5x Exalted Orb', (0, 0, 0), (240, 180, 90), (90, 60, 20))
            self.assertEqual([t.text for t in self.scanner.look(img, ('ground',)).tags], ['5 ex'] * 4)

    def test_uniques_by_their_colour(self):
        img = scenery(seed=5)
        label(img, 500, 300, 'Heavy Belt', ORANGE)
        label(img, 900, 500, 'Utility Belt', BLUE)
        got = self.look(img)
        self.assertEqual([(t.name, t.text) for t in got.values()], [('Headhunter? (Heavy Belt)', '≤ 300 div')])
        img = scenery(seed=6)
        label(img, 960, 500, 'Headhunter', ORANGE)
        label(img, 960, 530, 'Heavy Belt', ORANGE)      # identified: two lines, one item
        self.assertEqual([t.text for t in self.look(img).values()], ['~300 div'])

    def test_a_unique_in_a_pile(self):
        """Without a loot filter all labels are black and there is no edge between them, but a line of another colour belongs to something else."""
        for seed, (above, below) in enumerate((('Divine Orb', 'Heavy Belt'), ('The Boots of a Man', 'Chaos Orb'), ('Exalted Orb', 'A Man with a Long Name'))):
            img = scenery(seed=40 + seed)
            for y, name, ink in (470, above, (170, 158, 130)), (500, 'Utility Belt', ORANGE), (530, below, BLUE):
                label(img, 960, y, name, ink)
            got = {t.name: t.text for t in self.look(img).values()}
            self.assertEqual(got.get('Mageblood? (Utility Belt)'), '~400 div', (above, below, got))

    def identified(self, name, base, aside=0, ink=ORANGE):
        """Both lines in one label. `aside`: so far is the lower one from the middle."""
        img, f = scenery(seed=60), font(19)
        w = round(max(f.getlength(t.upper()) for t in (name, base)) / 2) + 9
        cv2.rectangle(img, (960 - w, 484), (960 + w, 546), (0, 0, 0), -1)
        return write(img, [(960, 500, name.upper(), f, ink), (960 + aside, 529, base.upper(), f, ink)])

    def test_a_unique_with_lines_of_different_length(self):
        """The shorter line stands in the middle of something wide, and between the lines there is no edge."""
        book = helper.book()
        items = [i for i in book.items if i.name != 'Temporalis'] + [prices.Item('Irradiated Tablet', 30, 'Tablets')] + [
            prices.Item(name, ex, 'UniqueArmours', '', base, 40) for name, base, ex in (('Temporalis', 'Runemastered Silk Robe', 1500), ('Temporalis', 'Silk Robe', 900), ('Mastered Domain', 'Irradiated Tablet', 3))]
        self.scanner.use(prices.PriceBook(book.league, book.when, book.div, book.chaos, items))
        try:
            for name, base, price in (('Temporalis', 'Runemastered Silk Robe', '~5 div'), ('Temporalis', 'Silk Robe', '~3 div'), ('Mageblood', 'Runemastered Silk Robe', '~400 div ?')):
                self.assertEqual([(t.name, t.text, t.place) for t in self.look(self.identified(name, base)).values()], [(name, price, 'label')], base)
            self.assertEqual([t.text for t in self.look(self.identified('Hrimnor\'s Hymn', 'Runemastered Silk Robe')).values()], [])      # nobody sells it
            self.assertEqual([t.text for t in self.look(self.identified('A Man', 'Runemastered Silk Robe')).values()], ['~5 div ?'])      # nobody knows it
            for ink in ORANGE, (236, 118, 116):         # the lower line has a price of its own
                self.assertEqual([t.text for t in self.look(self.identified('Mastered Domain', 'Irradiated Tablet', ink=ink)).values()], ['~3 ex'], ink)
            # both lines may have been given the box of the whole label
            lines = [ground.Drop((800, 484, 200, 62), y, self.scanner.names.find(t), True, False, True, True, False, True, ORANGE[::-1], (0, 0, 0)) for y, t in ((490., 'Temporalis'), (519., 'Silk Robe'))]
            with mock.patch.object(ground, 'read', return_value=lines):
                self.assertEqual([t.text for t in self.scanner.look(scenery(), ('ground',)).tags], ['~3 div'])
        finally:
            self.scanner.use(book)
        # the same line in the middle of something that is no label of a unique
        for name, below in ('Divine Orb', 'the storage of the whole guild'), ('Mageblood', 'the storage of the whole guild'), ('Divine Orb', 'Runemastered Silk Robe'):
            self.assertNotIn((name, 1), self.look(self.identified(name, below)), below)

    def test_a_label_inside_something_wide(self):
        """A name in the middle of it is looked for between the lines through it, too, and a real label wins."""
        s = ground.Strip(100, 500, 90, 120, 95., 20., (True, True), (False, False), (200, 400), (100, 500))
        wide = ground._Found(s, 218, 386, (230, 370), self.scanner.names.find('Divine Orb'), True, True, True, False)
        label_ = wide._replace(strip=s._replace(left=200, right=400, rims=(True, True)), left=200, right=400, title=False)
        with mock.patch.object(ground, 'strip', return_value=s), mock.patch.object(ground, '_look', side_effect=[[[wide]], [[label_]]]) as look:
            drops = ground.read(scenery(), [(230, 95, 140, 20)], self.scanner.ocr, self.scanner.names, priced=())
        self.assertEqual([(d.box[:1], d.title) for d in drops], [((200,), False)])
        self.assertIn((200, 400), [(s.left, s.right) for s in look.call_args_list[1][0][1]])

    def test_an_identified_unique_without_a_price(self):
        """It is not worth what another one on this base is."""
        identified = self.identified
        for aside in 0, 4, 8, 12:           # further on the side the label ends well beyond the text
            img = identified('Forbidden Gaze', 'Heavy Belt', aside)
            self.assertEqual(self.look(img), {}, aside)
        with mock.patch.object(scan, '_alike', lambda a, b: False):
            self.assertEqual([t.name for t in self.look(img).values()], ['Headhunter? (Heavy Belt)'])
        # one that is sold, but not on this base
        for base, price in ('Utility Belt', '~400 div'), ('Heavy Belt', '~400 div ?'), ('A Man', '~400 div ?'):
            self.assertEqual([(t.name, t.text) for t in self.look(identified('Mageblood', base)).values()], [('Mageblood', price)])
        # but these are things of their own beside it, painted the same way
        for other in 'Regal Orb', 'Heavy Belt', 'Checkpoint':
            img = scenery(seed=61)
            x, y, w, h = label(img, 960, 530, 'Ruby', (0, 0, 0), ORANGE, (20, 20, 20))
            label(img, 960, 499, other, (0, 0, 0), ORANGE if other != 'Checkpoint' else (240, 180, 90), (20, 20, 20))
            self.assertIn(('Grand Spectrum? (Ruby)', 1), self.look(img), other)
        for other, aside in ('Iron Ring', 0), ('Waystone (Tier 15)', 0), ('Topaz Ring', 12), ('Iron Ring', 24):         # a name that nobody sells, right above it
            img = scenery(seed=62)
            label(img, 960, 530, 'Heavy Belt', (0, 0, 0), ORANGE, (20, 20, 20))
            label(img, 960 + aside, 499, other, (0, 0, 0), ORANGE, (20, 20, 20))
            self.assertEqual({t.name: t.text for t in self.look(img).values()}.get('Headhunter? (Heavy Belt)'), '≤ 300 div', other)
        img = scenery(seed=63)
        x, y, w, h = label(img, 960, 530, 'Heavy Belt', (0, 0, 0), ORANGE, (20, 20, 20))
        label(img, x - 60, 530, 'Iron Ring', (0, 0, 0), ORANGE, (20, 20, 20))         # and right beside it
        self.assertIn(('Headhunter? (Heavy Belt)', 1), self.look(img))

    def test_a_unique_with_a_part_hidden(self):
        """'Runemastered Silk Robe' is another thing than a Silk Robe."""
        gap = round(font(19).getlength('RUNEMASTERED ')) + 5
        for side in 'window left', 'screen left':
            for hidden in gap - 2, gap, gap + 2:
                for t in self.covered('Runemastered Silk Robe', hidden, side, 35, ink=ORANGE):
                    self.assertTrue(t.text.endswith('?'), (side, hidden, t))
        img = scenery(seed=36)
        label(img, 960, 500, 'Silk Robe', ORANGE)
        self.assertEqual([t.text for t in self.look(img).values()], ['~3 div'])

    def test_a_unique_made_on_several_bases(self):
        for n, (base, price) in enumerate((('Ruby', '~20 div'), ('Emerald', '~2 div'), ('', '~2 div ?'))):
            img = scenery(seed=40 + n)
            label(img, 960, 500, 'Grand Spectrum', ORANGE)
            if base:
                label(img, 960, 530, base, ORANGE)
            self.assertEqual([t.text for t in self.look(img).values()], [price], base)

    def test_lists_of_sales(self):
        """Between number and name stands a small picture there."""
        img = scenery(seed=41)
        cv2.rectangle(img, (400, 300), (1100, 620), (18, 16, 14), -1)
        for n, (count, name) in enumerate((('65x', 'Divine Orb'), ('1,250x', 'Chaos Orb'))):
            y = 350 + 60 * n
            cv2.rectangle(img, (400, y + 29), (1100, y + 30), (40, 60, 70), -1)
            cv2.circle(img, (560, y), 16, (60, 140, 200), -1, cv2.LINE_AA)
            f = font(19)
            img[:] = write(img, [(530 - f.getlength(count) / 2, y, count, f, (220, 210, 180)), (590 + f.getlength(name.upper()) / 2, y, name.upper(), f, (220, 210, 180))])
        self.assertEqual(self.look(img).keys(), {('Divine Orb', 65), ('Chaos Orb', 1250)})
        # the number counts when two of three readings agree
        s = ground.Strip(100, 300, 90, 120, 95., 20., (True, True), (True, True), (), (100, 300))
        f = ground._Found(s, 100, 300, (105, 295, 12), self.scanner.names.find('Divine Orb'), True, False, True, False)
        for texts, count in (('300x', '30x', '30x'), 30), (('65x', '65x', ''), 65), (('65x', '66x', '68x'), 0), (('', '65x', ''), 0), (('', 'ขาย:', 'FOR:'), 1):
            read = mock.Mock(side_effect=[[mock.Mock(text=t)] for t in texts])
            self.assertEqual(ground._sold(img, [f], [(50, 97, 30, 16)], mock.Mock(read=read))[0].match.count, count, texts)
        # 'W' is the picture: the 1 in front of the 5 is no border
        for text in '15X W CHAOS ORB', '1 5X W CHAOS ORB':
            self.assertEqual(ground._unframed(text, 0, len(text) - 1, self.scanner.names), [], text)
        self.assertEqual(ground._unframed('1CHAOS ORB', 0, 9, self.scanner.names)[0][:2], (1, 9))
        # the same thing in several rows, one of them without a frame: that is no tooltip
        rows = [ground.Drop((100, 100 + 50 * n, wide, 30), 105. + 50 * n, self.scanner.names.find(text), True, False, framed, True, True, False, (200,) * 3, (20,) * 3)
                for n, (text, framed, wide) in enumerate((('550x Divine Orb', True, 210), ('10x Divine Orb', False, 280), ('Divine Orb', False, 200)))]
        with mock.patch.object(ground, 'read', return_value=rows):
            self.assertEqual([t.count for t in self.scanner.look(img, ('ground',)).tags], [550, 10])

    def test_a_game_in_thai(self):
        table = json.loads(paths.asset('names.json').read_text(encoding='utf-8'))
        img, want = scenery(seed=43), {('Divine Orb', 1), ('Uncut Skill Gem (Level 19)', 1), ('Greater Iron Rune', 1), ('Omen of Whittling', 1)}
        for n, (name, _) in enumerate(sorted(want)):            # some names stay English there
            label(img, 600 + 200 * n, 300 + 120 * n, table[name] or name, (0, 0, 0), (240, 180, 90), px=20, high=34, face='LeelawUI.ttf')
        self.assertEqual(self.look(img).keys(), want)

    def test_very_small_labels(self):
        for high in 8, 9, 10, 12:
            img = scenery(853, 480, seed=42)
            label(img, 400, 200, 'Divine Orb', px=high - 2, high=high)
            self.look(img)          # whatever is read: no error

    def test_other_sizes(self):
        for k in 2 / 3, 4 / 3, 2:
            img = scenery(seed=7)
            label(img, 800, 400, '5x Divine Orb')
            label(img, 1100, 700, 'Omen of Refreshment', (0, 0, 0), (255, 150, 90))
            big = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
            self.assertEqual(self.look(big).keys(), {('Divine Orb', 5), ('Omen of Refreshment', 1)}, k)

    def test_nothing_there(self):
        self.assertEqual(self.look(scenery(seed=8), scan.KINDS), {})
        img = write(scenery(seed=9), [(400 + 300 * n, 300 + 90 * n, t, font(22), (230, 220, 190)) for n, t in enumerate(('Quest log', 'The Grand Expedition', 'Options', 'Party'))])
        self.assertEqual(self.look(img, scan.KINDS), {})


if __name__ == '__main__':
    unittest.main()
