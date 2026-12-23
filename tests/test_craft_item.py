"""Reading an item from a picture of its tooltip, drawn here, and from the text the game copies."""
import re
import unittest
from unittest import mock

import cv2
import numpy as np

from . import crafting, helper
from .crafting import tooltip
from mongpoe2assist.core import prices
from mongpoe2assist.core.names import Names
from mongpoe2assist.core.ocr import Ocr
from mongpoe2assist.craft import item
from mongpoe2assist.craft.mods import Bases, Mod, Tier, pattern, ranges
from mongpoe2assist.overlay import scan

MODS = [('prefix', 2, '+45 to maximum Life'), ('prefix', 4, '+23 to maximum Mana'), ('suffix', 1, '+57% to Fire Resistance'), ('suffix', 3, '+35% to Cold Resistance')]
ALT = [('prefix', 2, '+45(40-49) to maximum Life'), ('prefix', 4, '+23(20-29) to maximum Mana'), ('suffix', 1, '+57(50-59)% to Fire Resistance'), ('suffix', 3, '+35(30-39)% to Cold Resistance')]
OWN = ['+25(20-30)% to Cold Resistance']
WANT = [('+# to maximum Life', 60), ('+# to maximum Mana', 20), ('+#% to Fire Resistance', 75), ('+#% to Cold Resistance', 40)]
ENGLISH = 'Item Class: Rings\nRarity: {}'
# (class and rarity, what it asks for, item level, not identified, words for the rarities) as the Thai game may write them, or may not: then there is only the order of the lines
WORDS = {'thai': ('ประเภทไอเทม: แหวน\nระดับความหายาก: {}', 'ต้องการ: เลเวล 64', 'เลเวลไอเทม: 82', 'ยังไม่ได้ตรวจสอบ', {'normal': 'ธรรมดา', 'magic': 'เมจิก', 'rare': 'แรร์', 'unique': 'ยูนิค'}),
         'unheard-of': ('กขค: งจฉ\nชซฌ: {}', 'ดตถ: ทธ 64', 'นบป: 82', 'ผฝพฟภ', dict.fromkeys(('normal', 'magic', 'rare', 'unique'), 'มยร'))}
THAI = {'+# to maximum Life': 'พลังชีวิตสูงสุด +#', '+# to maximum Mana': 'มานาสูงสุด +#', '+#% to Fire Resistance': 'ค่าต้านทาน ไฟ +#%', '+#% to Cold Resistance': 'ค่าต้านทาน น้ำแข็ง +#%'}


def copy(names, *blocks, rarity='Rare', said=ENGLISH):
    """A text as the game copies it, block by block."""
    return '\n--------\n'.join((said.format(rarity) + '\n' + names, *blocks)).replace('\n', '\r\n') + '\r\n'


class Reading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.names, cls.bases, cls.ocr = Names(), Bases(), Ocr(4)
        mods = tuple(m._replace(thai=THAI.get(m.text, '')) for m in crafting.gear().mods)
        cls.gears = {n: crafting.gear()._replace(base=cls.bases.get(n), mods=mods) for n in ('Sapphire Ring', 'Lapis Amulet', 'Vile Robe', 'Heavy Belt')}

    def gear_of(self, name, thai=False):
        return self.gears.get(name) or self.gears['Sapphire Ring']._replace(base=self.bases.get(name), mods=())

    def see(self, img, **more):
        self.ocr.thai, self.ocr.seen = more.get('thai'), False
        return item.look(img, self.ocr, self.names, self.bases, self.gear_of)[0]

    def check(self, it, want=WANT, base='Sapphire Ring', level=0, sure=True):
        self.assertEqual((it.base, it.level), (base, level))
        self.assertEqual([(f.mod.text, f.level) for f in it.mods], want)
        if sure:
            self.assertEqual([f.text for f in it.mods if not f.sure], [])

    def test_with_alt_held(self):
        """Then the game shows the item level, the sides, the tiers and what each number can be."""
        for px in 15, 19, 26, 38:
            self.check(self.see(tooltip('Doom Grip', 'Sapphire Ring', ALT, 82, OWN, px=px, wide=33 * px)), level=82)

    def test_without_alt(self):
        for px in 15, 19, 26, 38:
            self.check(self.see(tooltip('Doom Grip', 'Sapphire Ring', MODS, own=['+25% to Cold Resistance'], px=px, wide=33 * px)))

    def test_nothing_is_wrong_without_a_mark(self):
        """Letters that are hard to read: what is not sure is said to be not sure."""
        seen = 0
        for face in 'georgia.ttf', 'constan.ttf', 'times.ttf', 'GARA.TTF':
            for px in 14, 20:
                try:
                    it = self.see(tooltip('Doom Grip', 'Sapphire Ring', ALT, 82, OWN, px=px, wide=33 * px, face=face))
                except OSError:         # not every computer has all of them
                    continue
                self.assertIn(it.level, (0, 82))
                for f in it.mods:
                    seen += f.sure
                    self.assertTrue(not f.sure or (f.mod.text, f.level) in WANT, (face, px, f.text))
        self.assertGreater(seen, 12)

    def test_a_picture_of_the_whole_screen(self):
        self.check(self.see(tooltip('Doom Grip', 'Sapphire Ring', ALT, 82, OWN, behind=helper.scenery())), level=82)

    def test_names_behind_the_tooltip(self):
        """The game shines through, and what is written there tears the lines apart. The second look sees less of it."""
        torn = 0
        for dx, dy in (250, 36), (330, 81), (250, 45), (330, 27):
            ground = helper.scenery()
            x, y = ground.shape[1] - 680 + dx, 240 + dy
            helper.label(ground, x, y, 'Sebastian Carroway')
            helper.label(ground, x + 40, y + 47, 'Waypoint')
            img = tooltip('Doom Grip', 'Sapphire Ring', ALT, 82, OWN, behind=ground)
            it = self.see(img)
            self.check(it, level=82)
            self.assertEqual([f.values for f in it.mods], [(45.,), (23.,), (57.,), (35.,)])
            s = item.Sight(img, self.ocr)
            first = item.read(s.lines, self.names, self.bases, self.gear_of, s.thai, s.read)
            torn += len(first.mods) < 4 or not all(f.sure for f in first.mods)
        self.assertGreater(torn, 1)

    def test_names_of_base_types_all_over_the_ground(self):
        """With Alt held the game shows the labels of the ground, too: they must neither win nor be looked up on the web."""
        ground, asked = helper.scenery(), []
        some = 'Ruby Ring', 'Topaz Ring', 'Iron Ring', 'Gold Ring', 'Lapis Amulet', 'Heavy Belt', 'Rawhide Belt', 'Vile Robe', 'Golden Mail', 'Spiked Bracers', 'Pearl Ring', 'Amber Amulet'
        for n, name in enumerate(some):
            helper.label(ground, 150 + n % 4 * 270, 30 + n // 4 * 36, name)
        helper.label(ground, 1550, 60, 'Ruby Ring')            # right above the tooltip
        real, self.gear_of = self.gear_of, lambda name, thai=False: (asked.append(name), real(name, thai))[1]
        self.check(self.see(tooltip('Doom Grip', 'Sapphire Ring', ALT, 82, OWN, behind=ground)), level=82)
        self.assertLessEqual(set(asked), {'Sapphire Ring', 'Ruby Ring'})

    def test_what_the_base_type_always_has_is_no_craft(self):
        self.check(self.see(tooltip('', 'Sapphire Ring', [], 60, OWN)), [], level=60)
        self.check(self.see(tooltip('', 'Sapphire Ring', MODS[:1], own=['+25% to Cold Resistance'])), WANT[:1])

    def test_a_magic_item(self):
        """Its base type stands in the middle of its name."""
        self.check(self.see(tooltip('', "Viscount's Lapis Amulet of the Test", MODS[1:3], kind='Amulet', own=['+12 to Intelligence'])), WANT[1:3], 'Lapis Amulet')

    def test_a_modifier_of_two_lines(self):
        both = Mod('normal', 'prefix', ('Both',), '+# to maximum Life\n#% increased Mana Regeneration Rate', '', tuple(
            t._replace(ranges=((n, n + 9), (15, 15))) for n, t in zip((50, 40, 30, 20, 10), self.gears['Sapphire Ring'].mods[0].tiers)))
        gear = self.gears['Heavy Belt'] = self.gears['Sapphire Ring']._replace(base=self.bases.get('Heavy Belt'), mods=(*self.gears['Sapphire Ring'].mods, both))
        it = self.see(tooltip('Doom Clasp', 'Heavy Belt', [('prefix', 3, '+31(30-39) to maximum Life\n15% increased Mana Regeneration Rate'), MODS[2]], 80, kind='Belt'))
        self.check(it, [(both.text, gear.mods[0].tiers[2].level), WANT[2]], 'Heavy Belt', 80)

    def test_a_number_that_fits_no_tier(self):
        it = self.see(tooltip('Doom Grip', 'Sapphire Ring', [('prefix', 1, '+77 to maximum Life')]))
        self.assertEqual([(f.mod.text, f.level, f.sure) for f in it.mods], [('+# to maximum Life', 75, False)])

    def test_lines_that_are_no_known_modifier(self):
        it = self.see(tooltip('Doom Grip', 'Sapphire Ring', [*MODS[:2], ('suffix', 1, 'Everything tastes of raspberries')]))
        self.check(it, WANT[:2])
        self.assertEqual([t.lower() for t in it.rest], ['everything tastes of raspberries'])

    def test_corrupted(self):
        self.assertEqual(self.see(tooltip('Doom Grip', 'Sapphire Ring', MODS, state='Corrupted')).state, 'corrupted')

    def test_no_item(self):
        self.assertEqual(self.see(helper.scenery(900, 500)).base, '')
        self.assertEqual(self.see(helper.write(helper.scenery(900, 500), [(450, 250, 'Nothing of interest', helper.font(20), (255, 255, 255))])).base, '')

    def test_the_player_names_the_base_type(self):
        s = item.Sight(tooltip('Doom Grip', 'Sapphxxx Rxng', MODS, own=['+25% to Cold Resistance']), self.ocr)
        it = item.read(s.lines, self.names, self.bases, self.gear_of, again=s.read, base='Sapphire Ring')
        self.check(it)
        self.assertTrue(it.sure)

    def test_thai(self):
        lines = [(a, t, THAI[pattern(plain)].replace('#', text.strip('+').split(' ')[0].rstrip('%'))) for (a, t, text), (*_, plain) in zip(ALT, MODS)]
        img = tooltip('Doom Grip', 'Sapphire Ring', lines, 82, ['ค่าต้านทาน น้ำแข็ง +25(20-30)%'], thai=True, px=20, wide=700)
        it = self.see(img)
        self.assertTrue(it.thai)
        self.check(it, level=82)
        self.check(self.see(cv2.resize(img, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)), level=82)

    def test_an_english_item_with_thai_elsewhere(self):
        """A player's name in the chat makes the picture a Thai one, but not the item."""
        ground = helper.write(helper.scenery(), [(500, y, 'ขายของถูกครับ ทักมาได้เลย', helper.font(24, 'LeelawUI.ttf'), (255, 255, 255)) for y in (300, 340, 380)])
        it = self.see(tooltip('Doom Grip', 'Sapphire Ring', ALT, 82, OWN, behind=ground))
        self.assertEqual((self.ocr.seen, it.thai), (True, False))
        self.check(it, level=82)

    def test_an_item_level_below_its_modifiers_was_misread(self):
        self.check(self.see(tooltip('Doom Grip', 'Sapphire Ring', ALT, 7, OWN)), level=0)


class Puzzles(unittest.TestCase):
    """Lines that can be read in more than one way."""

    def all(self, room, *texts, more=()):
        g = crafting.gear(room)
        found, rest = item.Matcher(g._replace(mods=g.mods + tuple(more))).all([item.Line(t) for t in texts])
        return [(f.mod.affix, f.mod.text, f.sure) for f in found], [l.text for l in rest]

    def test_never_more_than_an_item_can_have(self):
        life, mana = '+45 to maximum Life', '+23 to maximum Mana'
        self.assertEqual(self.all((3, 3), life, mana), ([('prefix', '+# to maximum Life', True), ('prefix', '+# to maximum Mana', True)], []))
        self.assertEqual(len(self.all((1, 3), life, mana)[1]), 1)
        both = crafting.mod('normal', 'prefix', 'Both', text := '+(30-39) to maximum Life\n+(30-39) to maximum Mana', [(50, 9, 9, text)])           # its numbers do not fit, but there is no other way
        self.assertEqual(self.all((1, 3), life, mana, more=[both]), ([('prefix', both.text, False)], []))
        self.assertEqual(len(self.all((3, 3), life, mana, more=[both])[0]), 2)

    def test_a_prefix_or_a_suffix(self):
        rare = '#% increased Rarity of Items found'
        twins = [crafting.mod('normal', side, 'Rarity ' + side, text, [(20, 9, 9, text)]) for side in ('prefix', 'suffix') for text in ('(10-19)% increased Rarity of Items found',)]
        for others, want in ((), None), (('+45 to maximum Life',), 'suffix'), (('+57% to Fire Resistance',), 'prefix'):         # where there is no room it cannot be
            found, _ = self.all((1, 1), *others, '15% increased Rarity of Items found', more=twins)
            affix, text, sure = found[-1]
            self.assertEqual((text, sure, affix if want else None), (rare, bool(want), want), others)
        found, _ = self.all((1, 1), '15% increased Rarity of Items found', '12% increased Rarity of Items found', more=twins)
        self.assertEqual(({a for a, *_ in found}, [sure for *_, sure in found]), ({'prefix', 'suffix'}, [False, False]))

    def test_a_number_outside_of_what_the_tooltip_says(self):
        for text, sure in ('+35(30-39)% to Cold Resistance', True), ('+335(30-39)% to Cold Resistance', False), ('+5(30-39)% to Cold Resistance', False):
            self.assertEqual(self.all((3, 3), text), ([('suffix', '+#% to Cold Resistance', sure)], []))

    def test_when_a_second_look_is_taken(self):
        mod = crafting.gear().mods[0]
        clear, open_ = (item.Item('Ruby Ring', 82, (item.Found(mod, 1, (1.,), sure, ''),)) for sure in (True, False))
        more = open_._replace(mods=(*open_.mods, item.Found(crafting.gear().mods[1], 1, (1.,), False, '')))
        for looks, want in (([clear], 0), ([open_, clear], 1), ([open_, open_], 0), ([open_, more], 1), ([open_, clear._replace(base='Iron Ring')], 0), ([clear._replace(rest=('?',)), clear], 0),
                            ([item.Item('')], 0)):
            with mock.patch.object(item, 'Sight') as sight, mock.patch.object(item, 'read', side_effect=looks) as read:
                it, _ = item.look(np.zeros((9, 9, 3), np.uint8), None, None, None, None)
            self.assertIs(it, looks[want])
            self.assertEqual((sight.call_count, read.call_count), (len(looks),) * 2)

    def test_something_behind_the_tooltip(self):
        """'T1' beside a line means nothing when the tooltip shows no tiers."""
        names, bases = Names(), Bases()
        lines = [item.Line(t, (400 - 5 * len(t), 20 * n, 10 * len(t), 18)) for n, t in enumerate(('Doom Grip', 'Sapphire Ring', 'Ring', '', 'Requires: Level 60', '', '+45 to maximum Life', '+57% to Fire Resistance')) if t]
        it = item.read([*lines, item.Line('T5', (640, 120, 16, 14))], names, bases, lambda name, thai: crafting.gear()._replace(base=bases.get(name)))
        self.assertEqual([(f.level, f.sure) for f in it.mods], [(60, True), (75, True)])


class Text(Reading):
    """What Ctrl+C copies. The tests of the pictures are not run again."""
    HEAD = 'Item Class: Rings\r\nRarity: Rare\r\nDoom Grip\r\nSapphire Ring\r\n--------\r\nRequires: Level 64\r\n--------\r\nItem Level: 82\r\n--------\r\n+25% to Cold Resistance (implicit)\r\n--------\r\n'

    def parse(self, text):
        return item.from_text(text, self.names, self.bases, self.gear_of)

    def test_plain(self):
        self.check(self.parse(self.HEAD + '\r\n'.join(t for *_, t in MODS) + '\r\n'), level=82)

    def test_with_alt(self):
        lines = '\r\n'.join(f'{{ {a.capitalize()} Modifier "Some" (Tier: {n}) \u2014 Tags }}\r\n{t}' for a, n, t in ALT)
        self.check(self.parse(self.HEAD + lines + '\r\n--------\r\nCorrupted\r\n'), level=82)

    def test_something_else(self):
        for text in 'hello', '', 'Sapphire Ring', 'a\n--------\nb\n--------\nc':
            self.assertEqual(self.parse(text).base, '', text)

    def test_few_modifiers_below_what_is_none(self):
        """Then nearly every step from line to line is one between two blocks."""
        implicit, rune = '+25% to Cold Resistance (implicit)', '12% increased Odd prefix Thing AAA (rune)'
        for own in (), (implicit,), (rune,), (rune, implicit):
            for n in range(5):
                for end in (), ('Corrupted',):
                    it = self.parse(copy('Doom Grip\nSapphire Ring', 'Requires: Level 64', 'Sockets: S S', 'Item Level: 82', *own, *['\n'.join(t for *_, t in MODS[:n])] * bool(n), *end))
                    self.check(it, WANT[:n], level=82)
                    self.assertEqual((it.rest, it.state), ((), 'corrupted' * bool(end)))

    def test_numbers_in_another_order(self):
        """Some Thai lines have more numbers than the English ones, or have them in another order: the tier is the same all the same."""
        tiers = tuple(Tier(level, (100, 100), ranges(text := f'+({low}-{low + 24})% Surpassing chance to fire an additional Projectile'), text, f'มีโอกาสยิงโพรเจกไทล์ เพิ่มเติม 1 ลูก +({low}-{low + 24})% โดยไม่จำกัดโอกาสสูงสุด')
                      for level, low in ((82, 175), (60, 100), (20, 50), (1, 25)))
        shot = Mod('normal', 'suffix', ('Shot',), pattern(tiers[0].text), pattern(tiers[0].thai), tiers)
        gear = self.gears['Sapphire Ring']._replace(mods=(*self.gears['Sapphire Ring'].mods, shot))
        for text, says in (tiers[0].text, 'Requires: Level 64'), (tiers[0].thai, 'ต้องการ: เลเวล 64'), (tiers[2].thai, 'ต้องการ: เลเวล 64'):
            line = re.sub(r'\((\d+)-\d+\)', r'\1', text)
            it = item.from_text(copy('Doom Grip\nSapphire Ring', says, 'Item Level: 82', line), self.names, self.bases, lambda name, thai=False: gear)
            self.assertEqual([(f.mod.text, f.level, f.sure) for f in it.mods], [(shot.text, 20 if text == tiers[2].thai else 82, True)], line)

    def test_what_stands_behind_a_modifier(self):
        life, mana, fire, cold = (t for *_, t in MODS)
        it = self.parse(copy('Doom Grip\nSapphire Ring', 'Item Level: 82', '12% increased Odd prefix Thing AAA (added rune)',
                             f'{life} (fractured)\n{mana} \u2014 Unscalable Value\n{fire} (desecrated) \u2014 Unscalable Value\n{cold} (crafted) (fractured)'))
        self.check(it, level=82)
        self.assertEqual([f.mark for f in it.mods], ['fractured', '', 'desecrated', 'fractured'])
        self.assertEqual(self.parse(self.HEAD + life).mods[0].mark, '')

    def test_what_stands_above_a_modifier(self):
        text = '15% increased Rarity of Items found'
        twins = tuple(crafting.mod('normal', side, 'Rarity ' + side, text.replace('15', '(10-19)'), [(20, 9, 9, text.replace('15', '(10-19)'))]) for side in ('prefix', 'suffix'))
        self.gears['Lapis Amulet'] = self.gears['Lapis Amulet']._replace(mods=self.gears['Sapphire Ring'].mods + twins)
        heads = ('{ Fractured Suffix Modifier "of Some" (Tier: 1) \u2014 Drop }', '{ Desecrated Prefix Modifier "Some" (Tier: 2) }', '{ Crafted Suffix Modifier "of More" (Rank: 4) \u2014 Fire }',
                 '{ Unique Modifier \u2014 Life }')
        lines = text, ALT[0][2] + '\n(Life is explained here)', ALT[2][2], 'Everything tastes of raspberries'
        it = self.parse(copy('Doom Charm\nLapis Amulet', 'Item Level: 82', '\n'.join(f'{h}\n{l}' for h, l in zip(heads, lines)), '{ Corruption Enhancement }\n+23(20-29) to maximum Mana'))
        self.assertEqual([(f.mod.affix, f.mod.text, f.level, f.sure, f.mark) for f in it.mods],
                         [('suffix', '#% increased Rarity of Items found', 20, True, 'fractured'), ('prefix', *WANT[0], True, 'desecrated'), ('suffix', *WANT[2], True, 'crafted')])
        self.assertEqual(it.rest, ('Everything tastes of raspberries',))
        said, _, level, *_ = WORDS['unheard-of']            # the words of the Thai game for a side, where not even the item level is known by its words
        it = self.parse(copy('Doom Charm\nLapis Amulet', level, '{ ม็อดซัฟฟิกซ์แตกร้าว "of Some" (ระดับ: 1) }\n' + text, said=said))
        self.assertEqual([(f.mod.affix, f.level, f.sure, f.mark) for f in it.mods], [('suffix', 20, True, 'fractured')])

    def test_how_rare_and_how_it_is_called(self):
        """Also in words that are not known: then the order of the lines tells it."""
        life = {'': MODS[0][2]}
        life['thai'] = life['unheard-of'] = 'พลังชีวิตสูงสุด +45'
        for words in '', 'thai', 'unheard-of':
            said, asks, level, closed, rarities = WORDS.get(words) or (ENGLISH, 'Requires: Level 64', 'Item Level: 82', 'Unidentified', {r: r.capitalize() for r in item.RARITIES})
            for rarity, names, last, want in (
                    ('rare', 'Doom Grip\nSapphire Ring', life[words], ('rare', 'Doom Grip', '', 1)), ('magic', 'Fine Sapphire Ring of the Test', life[words], ('magic', 'Fine Sapphire Ring of the Test', '', 1)),
                    ('unique', 'Briarpatch\nSapphire Ring', life[words], ('unique', 'Briarpatch', '', 1)), ('normal', 'Superior Sapphire Ring', '', ('normal', '', '', 0)),
                    ('normal', 'Sapphire Ring', 'Corrupted' if not words else 'มีมลทิน', ('normal', '', 'corrupted', 0)), ('rare', 'Sapphire Ring', closed, ('rare' * (words != 'unheard-of'), '', 'unidentified', 0)),
                    ('unique', 'Sapphire Ring', closed, ('unique' * (words != 'unheard-of'), '', 'unidentified', 0))):
                it = self.parse(copy(names, asks, level, *[last] * bool(last), rarity=rarities[rarity], said=said))
                self.assertEqual((it.base, it.level, it.count, it.sure), ('Sapphire Ring', 82, 0, True), (words, names, last))
                self.assertEqual((it.rarity, it.name, it.state, len(it.mods)), want, (words, names, last))
                self.assertEqual([(f.mod.text, f.level, f.sure) for f in it.mods], [(*WANT[0], True)] * want[3])

    def test_the_item_level_is_what_the_text_says(self):
        """In a picture a level below that of the modifiers was read wrong; a text is not read wrong."""
        self.assertEqual(self.parse(self.HEAD.replace('82', '7') + MODS[0][2]).level, 7)
        self.assertEqual(self.parse(copy('Doom Grip\nSapphire Ring', 'Armour: 45', 'Item Level: 82', MODS[0][2], 'Note: 5')).level, 82)
        self.assertEqual(self.parse(copy('Doom Grip\nSapphire Ring', 'ฟภ: 45', WORDS['unheard-of'][2], MODS[0][2], 'ฟภ: 450', said=WORDS['unheard-of'][0])).level, 82)
        self.assertEqual(item.copied(copy('Fine Sapphire Ring', 'แหวน\nเลเวลไอเทม 82', 'x', rarity='Magic'), self.names, self.bases)[:5], ('Sapphire Ring', 'Fine Sapphire Ring', 'magic', 0, 82))

    def test_an_item_that_is_not_identified(self):
        """One of these is enough: a word for it that is known, a rare one without a name of its own, or a word alone at the end, where the words may be others."""
        thai, strange, explained = WORDS['thai'][0], WORDS['unheard-of'][0], 'ใช้ได้เมื่อใส่ลงในช่องที่ว่างอยู่เท่านั้น'
        for said, rarity, last, want in ((ENGLISH, 'Magic', ('Unidentified (Tier 2)',), 'magic'), (thai, 'x', ('ยังไม่ได้ตรวจสอบ', 'มีมลทิน'), ''), (thai, 'แรร์', ('x 5',), 'rare'), (thai, 'เมจิก', ('ผฝพฟภ',), 'magic'),
                                         (strange, 'x', ('ผฝพฟภ',), ''), (strange, 'x', ('+25% to Cold Resistance (implicit)', 'ผฝพฟภ', explained, 'Corrupted'), ''), (ENGLISH, 'x', ('ผฝพฟภ',), ''), (thai, 'x', ('ผฝพฟภ', 'Note: ~b/o 5 exalted'), '')):
            text = copy('Sapphire Ring', 'Item Level: 82', *last, rarity=rarity, said=said)
            it = self.parse(text)
            self.assertEqual((it.state, it.rarity, it.mods), ('corrupted' if {'มีมลทิน', 'Corrupted'} & set(last) else 'unidentified', want, ()), last)
            self.assertTrue(item.copied(text, self.names, self.bases).closed, last)

    def test_an_item_without_modifiers_is_identified_all_the_same(self):
        """Those of a magic one may have been taken away. A sentence at its end explains the item, and in English the word that is not there is known."""
        thai, own = WORDS['thai'][0], '+25% to Cold Resistance (implicit)'
        for said, rarity, last, want in ((ENGLISH, 'Magic', (own,), 'magic'), (ENGLISH, 'Magic', ('A word',), 'magic'), (thai, 'เมจิก', (own,), 'magic'), (thai, 'เมจิก', (own, 'สวมใส่ได้เฉพาะเมื่อถือคันธนู'), 'magic'),
                                         (thai, 'ปกติ', (own,), 'normal'), (thai, 'ปกติ', ('สวมใส่ได้เฉพาะเมื่อถือคันธนู',), 'normal'), (thai, 'ปกติ', ('Sanctified',), 'normal'), (thai, 'ปกติ', ('มีมลทิน',), 'normal'), (thai, 'ธรรมดา', ('ผฝพฟภ',), 'normal'),
                                         (thai, 'ปกติ', ('Note: my best',), 'normal'), (thai, 'ปกติ', ('Never Frozen (implicit)',), 'normal'), (thai, 'ปกติ', ('5 more Rings',), 'normal')):
            it = item.copied(copy('Sapphire Ring', 'Ring' if said == ENGLISH else 'แหวน', 'Item Level: 82', *last, rarity=rarity, said=said), self.names, self.bases)
            self.assertEqual((it.base, it.closed, it.rarity), ('Sapphire Ring', False, want), (rarity, last))
        self.assertFalse(item.copied(copy('Fine Sapphire Ring', 'Item Level: 82', 'Never Frozen', rarity='เมจิก', said=thai), self.names, self.bases).closed)           # that is what it has got

    def test_every_word_that_helps(self):
        """One by one: in a text of the game several of them may say the same."""
        life, twin = MODS[0][2], '15% increased Rarity of Items found'
        twins = tuple(crafting.mod('normal', side, 'Rarity ' + side, twin.replace('15', '(10-19)'), [(20, 9, 9, twin.replace('15', '(10-19)'))]) for side in ('prefix', 'suffix'))
        self.gears['Lapis Amulet'] = self.gears['Lapis Amulet']._replace(mods=self.gears['Sapphire Ring'].mods + twins)

        def read(*blocks):
            return self.parse(copy('Doom Charm\nLapis Amulet', 'Item Level: 82', *blocks))
        for state, words in ('corrupted', ('Corrupted', 'Twice Corrupted', 'มีมลทิน')), ('mirrored', ('Mirrored', 'ถูกสะท้อน')), ('sanctified', ('Sanctified',)), ('unidentified', ('Unidentified', 'ยังไม่ได้ตรวจสอบ')):
            self.assertEqual([read(life, w).state for w in words], [state] * len(words))
        for side, words in ('prefix', ('Prefix', 'พรีฟิกซ์')), ('suffix', ('Suffix', 'ซัฟฟิกซ์')), ('', ('Implicit', 'Rune', 'Enchant', 'Enhancement', 'แฝง', 'อักขระ', 'เอนแชนท์')):
            self.assertEqual([[(f.mod.affix, f.sure) for f in read(f'{{ {w} }}\n{twin}').mods] for w in words], [[(side, True)] * bool(side)] * len(words))
        for mark, words in ('fractured', ('fractured', 'แตกร้าว')), ('desecrated', ('desecrated', 'สามานย์')), ('crafted', ('crafted', 'คราฟท์')):
            self.assertEqual([[(f.text, f.mark) for f in read(f'{life} ({w})').mods] for w in words], [[(life, mark)]] * len(words))
        self.assertEqual([f.text for f in read(f'{life} (Unscalable Value)').mods], [life])
        for rarity, word in ('normal', 'ธรรมดา'), ('magic', 'เมจิก'), ('rare', 'แรร์'), ('unique', 'ยูนิค'):
            self.assertEqual(item.copied(copy('Lapis Amulet', 'Item Level: 82', 'ผฝพฟภ', rarity=word, said=WORDS['unheard-of'][0]), self.names, self.bases).rarity, rarity)

    def test_things_that_are_no_gear(self):
        it = self.parse(copy("Artificer's Orb", 'Stack Size: 7 / 20', 'Use it on a Sapphire Ring', rarity='Currency'))
        self.assertEqual((it.base, it.name, it.count, it.rarity, it.mods), ('', "Artificer's Orb", 7, '', ()))

    def test_a_base_type_that_is_not_known(self):
        it = self.parse(copy('Doom Grip\nRaspberry Sapphire Ring', 'Item Level: 82', MODS[0][2]))
        self.assertEqual((it.base, it.name, it.sure), ('Sapphire Ring', 'Doom Grip', False))
        text = 'a: b\nx\n--------\nItem Level: 82\nHeavy Belt'            # its last line is no name that stands in a block of its own
        self.assertEqual(item.copied(text, self.names, self.bases)[:5], ('', 'x', '', 0, 82))
        self.assertEqual(self.parse(text).base, 'Heavy Belt')           # but whoever pastes this wants to have it read


for name in [n for n in dir(Reading) if n.startswith('test_')]:         # only once, for the pictures
    if name not in vars(Text):
        setattr(Text, name, None)


class Worth(unittest.TestCase):
    """What the price list says of a copied text."""

    @classmethod
    def setUpClass(cls):
        cls.book, cls.bases = helper.book(), Bases()
        cls.book = prices.PriceBook('Test', cls.book.when, helper.DIV, helper.CHAOS, [*cls.book.items, prices.Item('Breach Tablet', 4., 'PrecursorTablets', '', 'Breach Tablet', 0)])
        cls.names = Names(i.name for i in cls.book.items)

    def worth(self, *text, **more):
        it = item.copied(copy(*text, **more), self.names, self.bases)
        return [(t.text, t.name, t.count) for t in item.what_is(it, self.book)]

    def test_stacks(self):
        for said in ENGLISH, WORDS['thai'][0], WORDS['unheard-of'][0]:
            for name, block, want in (('Divine Orb', 'Stack Size: 3/10', ('3 div', 'Divine Orb', 3)), ('Divine Orb', 'ขนาดกอง: 3 / 10', ('3 div', 'Divine Orb', 3)),
                                      ('Chaos Orb', 'Stack Size: 1,250/20', ('41.7 div', 'Chaos Orb', 1250)), ('Chaos Orb', 'Does something', ('10 ex', 'Chaos Orb', 1)), ('ลางบอกเหตุคัดกรอง', 'ขนาดกอง: 2/10', ('3.33 div', 'Omen of Whittling', 2)),
                                      ('Uncut Skill Gem (Level 19)', 'Stack Size: 2/10', ('80 ex', 'Uncut Skill Gem (Level 19)', 2)), ('Uncut Skill Gem', 'Level: 19', ('40 ex', 'Uncut Skill Gem (Level 19)', 1)),
                                      ('หินสกิลหยาบ', 'เลเวล: 20', ('3 div', 'Uncut Skill Gem (Level 20)', 1))):
                self.assertEqual(self.worth(name, block, 'What it does', rarity='Currency', said=said), [want], (said, name, block))

    def test_what_has_no_price(self):
        """There is no guess: something new may be called nearly like something known."""
        for text in (('Flawless Exalted Orb', 'Stack Size: 3/20'), ('Exalted Orbs', 'x'), ("Zarokh's Reliquary Key: Temporalis", 'x'), ('Uncut Skill Gem', 'Level: 3'), ('Raspberry', 'x')):
            self.assertEqual(self.worth(*text, 'What it does', rarity='Currency'), [], text)
        it = item.copied(copy('Flawless Exalted Orb', 'Stack Size: 3/20', rarity='Currency'), self.names, self.bases)
        self.assertEqual((it.base, it.name, it.count), ('', 'Flawless Exalted Orb', 3))
        self.assertEqual(item.copied(copy("Zarokh's Reliquary Key: Temporalis", 'x'), self.names, self.bases).base, "Zarokh's Reliquary Key: Temporalis")           # this one has a colon in its name

    def test_uniques(self):
        level = 'Item Level: 80'
        for said, word in (ENGLISH, 'Unique'), (WORDS['thai'][0], 'ยูนิค'), (WORDS['unheard-of'][0], 'มยร'):
            tablet = [('~4 ex ?', 'Breach Tablet', 1)] * (said == WORDS['unheard-of'][0])           # a unique one must not get the price of an ordinary one, but without words nobody can tell
            for names, want in (('Headhunter\nHeavy Belt', [('~300 div', 'Headhunter', 1)]), ('Headhunter\nWide Belt', [('~300 div ?', 'Headhunter', 1)]),
                                ('Grand Spectrum\nEmerald', [('~2 div', 'Grand Spectrum', 1)]), ('Raspberry\nHeavy Belt', []), ('Raspberry\nBreach Tablet', tablet)):
                self.assertEqual(self.worth(names, level, 'What it does', rarity=word, said=said), want, (word, names))
        self.assertEqual(self.worth('Head Hunter\nHeavy Belt', level, 'x', rarity='Rare'), [])
        self.assertEqual(item.copied(copy('Head Hunter\nHeavy Belt', level, 'x 5', rarity='x'), self.names, self.bases).rarity, 'rare')         # its letters are those of a unique

    def test_a_unique_that_is_not_identified(self):
        """All it can be, the dearest first. When nothing but the order of the lines tells that it may be a unique, the prices are in doubt."""
        for words, sign in ('', ''), ('thai', ''), ('unheard-of', ' ?'):
            said, _, level, closed, rarities = WORDS.get(words) or (ENGLISH, '', 'Item Level: 82', 'Unidentified', {'unique': 'Unique', 'normal': 'Normal', 'rare': 'Rare'})
            for name in ('Heavy Belt', 'Superior Heavy Belt')[:2 - (words != '')]:
                self.assertEqual(self.worth(name, level, closed, rarity=rarities['unique'], said=said), [('~300 div' + sign, 'Headhunter? (Heavy Belt)', 1), ('~3 ex' + sign, "Meginord's Girdle? (Heavy Belt)", 1)])
            self.assertEqual(self.worth('Sapphire Ring', level, closed, rarity=rarities['unique'], said=said), [])
            self.assertEqual(self.worth('Ruby', level, closed, 'Place into an allocated Jewel Socket', rarity=rarities['unique'], said=said), [('~20 div' + sign, 'Grand Spectrum? (Ruby)', 1)])
        self.assertEqual(self.worth('Heavy Belt', 'Item Level: 80', 'Unidentified', rarity='Rare'), [])
        self.assertEqual(self.worth('Heavy Belt', 'Item Level: 80', rarity='Normal'), [])

    def test_things_with_modifiers(self):
        for names, rarity in ('Breach Tablet', 'Normal'), ('Breach Tablet', 'Magic'), ("Collector's Breach Tablet of the Test", 'Magic'), ('Doom Path\nBreach Tablet', 'Rare'), ('แผ่นหินบรีช', 'x'):
            self.assertEqual(self.worth(names, 'Item Level: 80', 'Adds something to a Map', rarity=rarity), [('~4 ex ?', 'Breach Tablet', 1)], names)
        # what is always the same has no modifiers: the last one is no Chaos Orb
        for names, rarity in ('Doom Grip\nSapphire Ring', 'Rare'), ('Fine Sapphire Ring', 'Magic'), ('Hex Route\nWaystone (Tier 15)', 'Rare'), ('Fine Chaos Orb of the Test', 'Magic'):
            self.assertEqual(self.worth(names, 'Item Level: 80', 'x 5', rarity=rarity), [], names)

    def test_a_line_without_end(self):
        """Whatever it is, the window must not stand still for it: so many names are not even looked for."""
        text = copy('Emerald ' + 'word of ' * 40, 'Item Level: 80', 'x 5', rarity='Magic')
        with mock.patch.object(self.names, 'find', wraps=self.names.find) as find, mock.patch.object(self.names, 'exactly', wraps=self.names.exactly) as exactly:
            self.assertEqual(item.copied(text, self.names, self.bases).base, 'Emerald')
        self.assertLess(find.call_count + exactly.call_count, 500)

    def test_an_item_the_character_cannot_use(self):
        """Then the game says so first, and a row of dashes stands before the names."""
        never = 'You cannot use this item. Its stats will be ignored'
        self.assertEqual(self.worth(never, 'Headhunter\nHeavy Belt', 'Item Level: 80', 'x', rarity='Unique'), [('~300 div', 'Headhunter', 1)])
        for names, want in ('Doom Grip\nSapphire Ring', ('Sapphire Ring', 'Doom Grip', 'rare')), ('Fine Sapphire Ring', ('Sapphire Ring', 'Fine Sapphire Ring', 'magic')):
            it = item.copied(copy(never, names, 'Item Level: 80', 'x 5', said='a: b\nc: d'), self.names, self.bases)
            self.assertEqual((it.base, it.name, it.rarity, it.level), (*want, 80))
        it = item.copied(copy(never, 'Raspberry\nGolden Charm', 'Lasts 1 Second', 'Item Level: 80', 'x 5', rarity='Unique'), self.names, self.bases)            # nor is that always something to craft
        self.assertEqual((it.base, it.name, it.rarity), ('Golden Charm', 'Raspberry', 'unique'))
        it = item.copied(copy('Raspberry', 'Good for a Sapphire Ring', 'x'), self.names, self.bases)            # that is not its name
        self.assertEqual((it.base, it.name), ('', 'Raspberry'))

    def test_a_magic_name(self):
        for line, base in (("Viscount's Lapis Amulet of the Despot", 'Lapis Amulet'), ('Blazing Ruby', 'Ruby'), ('Ruby Ring of the Sapphire Ring', 'Ruby Ring'),
                           ('Fine Fists of Stone of the Test', 'Fists of Stone'), ('Fists of Stone of the Test', 'Fists of Stone')):
            it = item.copied(copy(line, 'Item Level: 80', 'x 5', rarity='Magic'), self.names, self.bases)
            self.assertEqual((it.base, it.name, it.sure), (base, line, True))

    def test_a_magic_name_of_another_make(self):
        """Not every name of a suffix begins with 'of', and nobody knows how the Thai game puts them together. The base type is there all the same, but the player should have a look at it."""
        for line, base in ('Emerald Sadistic', 'Emerald'), ('Fine Time-Lost Ruby Deepening', 'Time-Lost Ruby'), ('Sapphire Ring แข็งแรง แห่งหมี', 'Sapphire Ring'), ('แข็งแรง Sapphire Ring แห่งหมี', 'Sapphire Ring'), ('Ruby Charm แข็งแรง', 'Ruby Charm'), ('Fireball Emerald Sadistic', 'Emerald'):
            for rarity in 'Magic', 'x':
                it = item.copied(copy(line, 'Item Level: 80', 'x 5', rarity=rarity), self.names, self.bases)
                self.assertEqual((it.base, it.name, it.rarity, it.sure, it.closed), (base, line, 'magic', False, False))
        self.assertEqual(self.worth('Breach Tablet แข็งแรง', 'Item Level: 80', 'x 5', rarity='Magic'), [('~4 ex ?', 'Breach Tablet', 1)])
        for names, rarity, block in (('Emerald Raspberry', 'Normal', 'Item Level: 80'), ('Emerald Raspberry', 'Rare', 'Item Level: 80'), ('Emerald Raspberry', 'Magic', 'x'), ('Ruby Grip\nRaspberry Ringlet', 'x', 'Item Level: 80')):
            self.assertEqual(item.copied(copy(names, block, 'x 5', rarity=rarity), self.names, self.bases).base, '', (names, rarity))           # there are no names of modifiers around these: it is something new

    def test_the_same_as_on_the_ground(self):
        img, scanner = helper.scenery(), scan.Scanner(2)
        scanner.use(self.book)
        some = ('3x Divine Orb', 'Divine Orb', 'Stack Size: 3/10'), ('Uncut Skill Gem (Level 19)',) * 2 + ('x',), ('Breach Tablet', 'Breach Tablet', 'Item Level: 80'), ('Heavy Belt', 'Heavy Belt', 'Item Level: 80\n--------\nUnidentified')
        for n, (label, *_) in enumerate(some):
            helper.label(img, 900, 200 + 150 * n, label, *[(175, 96, 37)] * (label == 'Heavy Belt'))
        there = {t.name: (t.text.replace('≤ ', '~'), t.count) for t in scanner.look(img, ('ground',)).tags}           # there only the dearest unique is named, as a limit
        here = [self.worth(name, block, 'x', rarity='Unique' if name == 'Heavy Belt' else 'Normal')[0] for _, name, block in some]
        self.assertEqual({name: (text, count) for text, name, count in here}, there)

    def test_what_looks_like_an_item(self):
        for text, want in ((copy('Divine Orb', 'Stack Size: 3/10'), True), ('wtb Heavy Belt: 5 ex', False), ('', False), ('--------', False), ('Dear all\n--------\nbye: me', False), ('WTS list:\n----\nHeadhunter 5 div', False),
                           (copy('Heavy Belt', 'x', said=WORDS['thai'][0]), True)):
            self.assertEqual(item.is_item(text), want, text)
        for text in 'wtb Heavy Belt: 5 ex', '', '--------':
            self.assertIsNone(item.copied(text, self.names, self.bases), text)


class Numbers(unittest.TestCase):
    def test_item_level(self):
        for text, want in (('Belt: Item Level 80', '80'), ('BELT:ITEMLEVEL80', '80'), ('RING: ITEN LEVEI 82', '82'), ('แหวน: เลเวลไอเทม 75', '75'), ('Requires: Level 60', None), ('+2 to Level of all Skills', None), ('Item Rarity 15', None)):
            m = item.ITEM_LEVEL.search(text)
            self.assertEqual(m and m[1], want, text)
        self.assertTrue(all(map(item.ASKS.match, ('REQUIRES: LEVEL 5', 'REOUIRES:LEVEL 60', 'ต้องการ: เลเวล 60'))))

    def test_letters_that_are_digits(self):
        for text, want in (('+4O% to', '+40% to'), ('S% increased', '5% increased'), ('5(S-7)% x', '5(5-7)% x'), ('13(11-14)%6 INCREASED', '13(11-14)% INCREASED'), ('+l to Level', '+1 to Level'), ('SOLID SHIELD', 'SOLID SHIELD')):
            self.assertEqual(item.digits(text), want)

    def test_values(self):
        self.assertEqual(item.values('Adds 3(2-3) to 4(4-6) Cold Damage'), [(3, 2, 3), (4, 4, 6)])
        self.assertEqual(item.values('13.4(13.1-18) Life'), [(13.4, 13.1, 18)])
        self.assertEqual(item.values('+2 to Level of all 15% things'), [(2, None, None), (15, None, None)])
        self.assertEqual(item.values('10(10-8)% reduced'), [(10, 8, 10)])


if __name__ == '__main__':
    unittest.main()
