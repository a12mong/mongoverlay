import unittest

from . import helper  # noqa: F401
from mongpoe2assist.core.names import Names, holed, key


class Find(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.names = Names()

    def check(self, text, name, count=1, **more):
        m = self.names.find(text)
        self.assertEqual(m and (m.name, m.count), name and (name, count), text)
        for k, v in more.items():
            self.assertEqual(getattr(m, k), v, text)

    def test_as_written(self):
        self.check('Divine Orb', 'Divine Orb', exact=True)
        self.check("PERFECT JEWELLER'S ORB", "Perfect Jeweller's Orb", exact=True)

    def test_numbers(self):
        self.check('20x Exalted Orb', 'Exalted Orb', 20)
        self.check('2OX EXALTED ORB', 'Exalted Orb', 20)
        self.check('5x Orb of Chance', 'Orb of Chance', 5)
        self.check('&x Exalted Orb', 'Exalted Orb', 0)          # there is a number, but which?
        self.check('Exalted Orb (3)', 'Exalted Orb', 3)
        self.check('1,234 Gold', 'Gold', 1234)
        self.check('72 ทอง', 'Gold', 72)
        self.check('278x เวรีเซียม', 'Verisium', 278)
        self.check('30x  Divine Orb', 'Divine Orb', 30)
        self.check('81ช ลางบอกเหตุคัดกรอง', 'Omen of Whittling', 81)       # a badly read x
        self.check('7ชเวรีเซียม', 'Verisium', 7)
        for text in 'ช', 'ร', '5', '1ผ':                        # there is a number, but which?
            self.check(text + 'เวรีเซียม', 'Verisium', 0)
        for text in 'ช ', '3N ', '4. ', '&x ', 'รx ', 'วิx', 'Ax':
            self.check(text + 'ลางบอกเหตุคัดกรอง', 'Omen of Whittling', 0)
        for text in '3N ', '718 ', '12', '11 1x ', '1 18x ', '1 1 7 X ', '2 1 ไX ', 'วิx', '$4x ', '/23x ', '? 5x ', '/ DX ', 'Z5x ', '0x ', 'Ox':
            self.check(text + 'Exalted Orb', 'Exalted Orb', 0)
        for text in '(16x ', "'16x ", '! 16X ', '!6x ':        # the border of the label, and a 1 that looks like one
            self.check(text + 'Exalted Orb', 'Exalted Orb', 16)
        self.check('7 Divine Orb', 'Divine Orb', 1)             # a picture
        self.check('5tone Rune', 'Stone Rune', exact=True)      # a badly read letter of the name
        self.check('3xalted Orb', 'Exalted Orb', exact=False)
        self.check('4ลหะพายุหมุน', 'Cyclonic Alloy', exact=False)     # 'Cyclone' is a part of its Thai name
        self.check('4raced Tower Shield', None)                 # 'Aged Tower Shield' without its first letter?

    def test_badly_read(self):
        self.check('DIVlNE 0RB', 'Divine Orb', exact=True)      # look-alikes are no mistakes
        self.check('EXALTFD ORB', 'Exalted Orb', exact=False)
        self.check('PERFECT ESSENCE OF THE', None)              # the start of several names
        self.check('ORB', None)
        self.check('CHECKPOINT', None)
        self.check('STASH', None)

    def test_never_a_neighbour(self):
        """Names that differ in one word are never taken for each other."""
        for n in 'Lesser', 'Greater', 'Perfect':
            m = self.names.find(f'{n} ORB OF AUGMENTATION'.upper())
            self.assertTrue(m is None or m.name.startswith(n), (n, m))
        self.check('IRON RUNF', None)                           # one letter from the Rune, but an Iron Ring is only two away

    def test_levels_need_their_number(self):
        self.check('UNCUT SKILL GEM (LEVEL 19)', 'Uncut Skill Gem (Level 19)', step=True)
        self.check('UNCUT SKILL GEM (LEVEL 2O)', 'Uncut Skill Gem (Level 20)')
        self.check('UNCUT SKILL GEM (LEVEL 19', None)           # the bracket is cut off: perhaps the number is, too
        self.check('UNCUT SKILL GEM', None)
        self.check('UNCUT SKILL GEM (LEVEL 99)', None)

    def test_quality(self):
        self.check('SUPERIOR HEAVY BELT', 'Heavy Belt')
        self.check('Exceptional Heavy Belt', 'Heavy Belt')
        self.check('EXCEPTIONAL VERISIUM', 'Exceptional Verisium')

    def test_thai(self):
        self.check('หินสกิลหยาบ (เลเวล 19)', 'Uncut Skill Gem (Level 19)')
        self.check('แผ่นหินผู้คุม (ระดับ 3)', 'Overseer Tablet')          # the vowels of this word are no letters to Python
        for text, name in ('อักขระWายุ', 'Storm Rune'), ('เวรีเชียม', 'Verisium'), ('ตัวเร่งบฏิกิริยา Esh', "Esh's Catalyst"), ('แผ่นหินบรีซ', 'Breach Tablet'):
            self.check('2x ' + text, name, 2, exact=True)       # look-alikes
        self.assertEqual(key('ชั้นสูง'), key('ชันสูง'))           # tone marks are easily lost

    def test_a_hole_in_a_number(self):
        for text, at, want in (('20X CHAOS ORB', (5, 17, 29), False), ('2X CHAOS ORB', (5, 29), True), ('2 X CHAOS ORB', (5, 17, 29), True), ('CHAOS ORB', (), False)):
            at = *at, *range(45, 45 + 11 * (len(text) - len(at)), 11)
            self.assertEqual(holed(text, at, 30), want, text)
            self.assertEqual([holed(text, at, 30, first) for first in (9, -4)], [want, not text.startswith('C')], text)          # a 1 before the first digit
        for step, want in (7, True), (11, False):           # the closer the letters of a name, the closer its digits
            self.assertEqual(holed('11X CHAOS ORB', (10, 16, 26, *range(40, 40 + 10 * step, step)), 30, 5.8), want)

    def test_two_labels_in_one_text(self):
        got = self.names.split('DIVINE ORB20X EXALTED ORB')
        self.assertEqual([(m.name, m.count) for _, _, m in got], [('Divine Orb', 1), ('Exalted Orb', 20)])
        self.assertEqual(self.names.split('DIVINE ORB'), [])

    def test_a_neighbour_that_is_not_known(self):
        def among(text):
            return [(text[a:b + 1], m.name, m.count) for a, b, m in self.names.among(text)]
        self.assertEqual(among('Unheard-of Thing Armourers Scrap 3x Exalted Orb'), [('3x Exalted Orb', 'Exalted Orb', 3), ('Armourers Scrap', "Armourer's Scrap", 1)])
        self.assertEqual(among('Vaal Orb Unheard-of Thing (Level 15) Exalted Orb'), [('Exalted Orb', 'Exalted Orb', 1), ('Vaal Orb', 'Vaal Orb', 1)])
        for front in 'FOR:15X', 'FOR:15XA$', 'Unheard-of Thing15x', 'Unheard-of Thing 15':
            self.assertEqual([hit[1:] for hit in among(front + ' Exalted Orb')], [('Exalted Orb', 0)], front)      # there is a number, but which?
        for text in 'Unheard-of Thing', 'Unheard-of ThingExalted Orb', 'Unheard-of Thing Ruby':         # the last one is too short to be sure
            self.assertEqual(among(text), [], text)

    def test_a_cut_name_may_be_another(self):
        self.check('CT ORB OF AUGMENTATION', None)
        self.assertTrue(self.names.longer('Orb of Augmentation'))
        self.assertFalse(self.names.longer('Mirror of Kalandra'))


if __name__ == '__main__':
    unittest.main()
