"""What modifiers are worth: the table, with texts as they are in the game, and what is made of it for an item and for a base type. The items are made up here."""
import re
import unittest
from unittest import mock

from . import crafting
from .crafting import PRICES, find, line, mod
from mongpoe2assist.craft import plan, worth
from mongpoe2assist.craft.item import Found
from mongpoe2assist.craft.mods import Base, Bases, Gear
from mongpoe2assist.craft.odds import SIDES

# at least one for each rule: stars, theme, what the modifier says | and a part of the reason, where another rule would give the same stars
EXAMPLES = {
    'Rings': '''
        0 any     #% reduced Attribute Requirements
        0 any     #% increased Mana Regeneration Rate / #% increased Light Radius
        0 any     Gain # Life per enemy killed
        0 any     Mark of the Abyssal Lord
        3 attack  Adds # to # Physical Damage to Attacks
        3 attack  Adds # to # Lightning damage to Attacks
        3 spell   Gain #% of Damage as Extra Cold Damage with Spells
        3 spell   #% increased Cast Speed
        2 attack  #% increased Attack Speed
        2 hit     #% increased Skill Speed
        2 hit     #% increased Fire Damage | ธาตุเดียว
        2 spell   +# to maximum Mana
        2 any     +# to Evasion Rating | ค่านั้น
        2 any     +# to maximum Runic Ward | ค่านั้น
        3 any     +#% to all Elemental Resistances
        2 any     #% increased Explicit Resistance Modifier magnitudes
        2 any     +#% to Maximum Quality
        3 any     +#% to Fire and Chaos Resistances
        2 any     +# to maximum Life
        3 any     #% increased Rarity of Items found
        2 any     +#% to Chaos Resistance
        1 any     +# to all Attributes | ขาดพอดี
        1 attack  +# to Accuracy Rating | เติมช่อง
        1 attack  Leech #% of Physical Attack Damage as Life | บาง build
        1 minion  Minions deal #% increased Damage if you've Hit Recently
        1 any     Enemies in your Storms have #% to all Elemental Resistances
        1 any     # Life Regeneration per second''',
    'Amulets': '''
        2 attack  +# to Level of all Trap Skills
        3 minion  +# to Level of all Minion Skills
        2 any     Aura Skills have #% increased Magnitudes
        3 any     +# to Level of all Skills
        3 any     +#% to Quality of all Skills
        3 spell   +# to Level of all Spell Skills
        3 attack  +# to Level of all Projectile Skills
        2 spell   #% increased Spell Damage
        2 hit     #% increased Critical Damage Bonus
        2 any     #% increased maximum Life | เพิ่มเลือดเป็น %
        2 any     #% increased Global Armour, Evasion and Energy Shield | เพิ่มพลังป้องกันเป็น %
        2 any     #% increased maximum Energy Shield | ค่านั้น
        2 any     #% increased Energy Shield from Equipped Body Armour | ค่านั้น
        2 any     #% increased Strength, Dexterity or Intelligence
        2 any     #% increased Cooldown Recovery Rate
        3 spell   #% increased Cast Speed | สร้อย
        2 spell   #% increased maximum Mana | มานา
        3 any     #% increased Reservation Efficiency of Skills
        3 any     +# to Spirit''',
    'Belts': '''
        0 any     # to # Physical Thorns damage
        2 any     +# to Armour | ค่านั้น
        2 any     Flasks gain # charges per Second
        1 any     #% increased Flask Charges gained''',
    'Body_Armours_str_dex': '''
        3 any     #% increased Armour and Evasion | เกราะตัว
        2 any     #% increased Armour and Evasion / +# to maximum Life | พื้นฐาน
        2 any     +# to Armour / +# to Evasion Rating | พื้นฐาน
        3 any     +#% of Armour also applies to Elemental Damage | Armour
        3 any     Gain Deflection Rating equal to #% of Evasion Rating | Evasion
        3 any     #% increased Spirit Reservation Efficiency of Skills
        2 any     #% increased maximum Life | เพิ่มเลือดเป็น %
        1 any     #% of Damage taken Recouped as Life''',
    'Body_Armours_int': '''
        3 any     #% increased Energy Shield | เกราะตัว
        2 any     #% increased Energy Shield Recharge Rate | Energy Shield
        3 any     #% increased Spirit''',
    'Helmets_dex': '''
        2 hit     #% increased Critical Hit Chance
        2 any     Gain Deflection Rating equal to #% of Evasion Rating | Evasion
        2 any     +#% of Armour also applies to Chaos Damage | Armour
        3 any     #% increased Reservation Efficiency of Skills
        3 minion  +# to Level of all Minion Skills
        1 any     #% increased Armour Break Duration | บาง build
        2 spell   Spell Skills have #% increased Area of Effect''',
    'Gloves_str_int': '''
        1 any     #% increased Attack Speed while missing Runic Ward | วอร์ดอักขระไม่เต็ม
        3 attack  #% increased Attack Speed
        3 attack  +# to Level of all Melee Skills
        3 attack  +# to Level of all Projectile Skills
        3 attack  +#% Surpassing chance to fire an additional Projectile
        3 hit     #% increased Critical Damage Bonus
        2 hit     #% increased Critical Hit Chance
        2 spell   #% increased Cast Speed when on Full Life
        2 attack  Adds # to # Fire damage to Attacks
        2 attack  #% increased Projectile Damage
        2 attack  #% increased Area of Effect for Attacks
        2 attack  Projectiles have #% chance to Chain an additional time from terrain
        2 hit     Damage Penetrates #% Elemental Resistances
        2 hit     #% increased Curse Magnitudes
        1 any     Break #% increased Armour | บาง build
        3 any     #% increased effect of Socketed Augment Items''',
    'Boots_dex': '''
        3 any     #% increased Movement Speed
        3 any     #% increased Movement Speed / #% reduced Slowing Potency of Debuffs on You
        2 any     #% increased Reservation Efficiency of Skills
        3 any     #% increased effect of Socketed Augment Items
        1 any     #% increased Movement Speed while Sprinting''',
    'Tower_Shields': '''
        3 any     #% increased Block chance
        3 any     +#% to all Maximum Elemental Resistances
        3 any     +#% to all maximum Resistances
        3 any     +#% to Maximum Cold Resistance
        2 any     #% additional Physical Damage Reduction''',
    'Crest_Shields': '''
        3 any     +#% to all Elemental Resistances''',
    'Bows': '''
        3 phys    #% increased Physical Damage
        3 phys    Adds # to # Physical Damage
        2 phys    #% increased Physical Damage / +# to Accuracy Rating
        2 phys    #% increased Physical Damage / +# to all Attributes
        3 phys    Gain #% of Damage as Extra Physical Damage
        3 ele     Adds # to # Cold Damage
        3 attack  Gain #% of Damage as Extra Fire Damage
        2 phys    #% increased Explicit Physical Modifier magnitudes
        2 ele     #% increased Explicit Elemental Damage Modifier magnitudes
        2 ele     #% increased Explicit Lightning Modifier magnitudes
        2 attack  #% increased Explicit Speed Modifier magnitudes
        2 attack  #% increased Explicit Critical Modifier magnitudes
        2 ele     #% increased Elemental Damage with Attacks
        2 ele     Hits with this Weapon Penetrate #% Lightning Resistance
        3 attack  #% increased Attack Speed
        2 attack  #% increased Attack Speed / Companions have #% increased Attack Speed | Companion
        3 attack  +# to Level of all Projectile Skills
        3 attack  #% increased Critical Hit Chance
        3 attack  +#% to Critical Damage Bonus
        2 attack  +# to Accuracy Rating / #% increased Critical Hit Chance | prefix
        3 attack  Bow Attacks have +#% Surpassing chance to fire an additional Projectile | ยิงเพิ่ม
        3 attack  Projectile Attacks have a #% chance to fire two additional Projectiles while moving
        2 attack  #% chance to gain Onslaught on Killing Hits with this Weapon
        1 attack  Leeches #% of Physical Damage as Life
        2 attack  #% increased bonuses gained from Equipped Quiver
        2 attack  Projectiles deal #% increased Damage with Hits against Enemies further than #m | เพิ่มดาเมจ
        2 attack  Projectiles have #% increased Critical Hit Chance against Enemies further than #m | เพิ่ม crit
        2 hit     #% increased Magnitude of Damaging Ailments you inflict
        0 any     +# to Accuracy Rating / #% increased Light Radius''',
    'Quarterstaves': '''
        2 ele     #% increased Cold Damage / #% increased Freeze Buildup''',
    'Two_Hand_Maces': '''
        2 attack  #% Surpassing chance for Slam Skills you use yourself to cause an Aftershock
        2 attack  Skills which create Fissures have a #% chance to create an additional Fissure
        2 attack  +# to Maximum Rage''',
    'Crossbows': '''
        3 attack  Loads # additional bolts | รีโหลด
        3 attack  Loads an additional bolt | รีโหลด
        2 attack  Grenade Skills have +# Cooldown Uses
        2 attack  Attacks Chain # additional times''',
    'Wands': '''
        3 spell   #% more Spell Damage
        2 spell   #% more Spell Damage / +# to maximum Mana | อีกบรรทัด
        2 spell   #% more Spell Damage with Spells that cost Life | มีเงื่อนไข
        2 spell   #% increased Explicit Speed Modifier magnitudes
        2 spell   #% increased Explicit Critical Modifier magnitudes
        3 spell   +# to Level of all Spell Skills | mod
        3 spell   +# to Level of all Fire Spell Skills | ธาตุเดียว
        3 spell   +# to maximum Mana / +# to Level of all Spell Skills | mod
        3 spell   #% increased Cast Speed
        3 spell   Gain #% of Elemental Damage as Extra Cold Damage / #% increased Cast Speed
        2 spell   #% increased Cast Speed while on Full Mana
        2 spell   Gain #% of Damage as Extra Lightning Damage
        3 spell   #% increased Critical Hit Chance for Spells
        3 spell   #% increased Critical Spell Damage Bonus
        3 spell   #% chance for Spell Skills to fire # additional Projectiles
        1 spell   +# to maximum Mana | สะดวก
        1 spell   #% increased Mana Regeneration Rate | สะดวก
        2 hit     #% increased Exposure Effect''',
    'Foci': '''
        3 spell   #% more Spell Damage
        3 minion  +# to Level of all Minion Skills
        2 any     #% increased Energy Shield / +# to maximum Mana
        2 any     +# to maximum Energy Shield
        1 spell   #% of Spell Mana Cost Converted to Life Cost | บาง build''',
    'Sceptres': '''
        3 minion  #% increased Spirit
        2 minion  #% increased Spirit / +# to maximum Mana | อีกบรรทัด
        3 minion  +# to Level of all Minion Skills
        3 minion  Aura Skills have #% increased Magnitudes
        3 any     #% increased Reservation Efficiency of Skills
        2 minion  Allies in your Presence deal #% increased Damage
        2 minion  Allies in your Presence have #% increased Cast Speed
        1 minion  Allies in your Presence have +#% to all Elemental Resistances | แทบไม่ดันราคา
        1 minion  Minions have #% increased maximum Life | แทบไม่ดันราคา''',
    'Quivers': '''
        3 attack  +# to Level of all Projectile Skills
        3 attack  #% increased Damage with Bow Skills
        3 attack  #% increased Critical Damage Bonus for Attack Damage
        2 attack  Adds # to # Cold damage to Attacks
        3 attack  Bow Attacks have +#% Surpassing chance to fire an additional Projectile
        2 attack  Projectiles deal #% increased Damage with Hits against Enemies within #m | เพิ่มดาเมจ
        2 attack  Projectiles have #% increased Critical Damage Bonus against Enemies within #m | เพิ่ม crit
        2 attack  Projectile Attacks have #% chance to Chain''',
    'Emerald': '''
        3 hit     #% increased Critical Damage Bonus
        3 attack  #% increased Attack Speed
        3 any     #% increased Movement Speed
        2 attack  #% increased Attack Damage
        2 attack  #% increased Damage with Bows
        2 attack  #% increased Projectile Damage
        2 attack  #% increased bonuses gained from Equipped Quiver
        2 attack  Projectiles have #% chance to Chain an additional time from terrain
        2 hit     #% increased Lightning Damage | ธาตุเดียว
        2 hit     Damage Penetrates #% Lightning Resistance
        2 any     #% increased Effect of Suffixes
        2 any     +# Suffix Modifier allowed
        2 hit     #% increased Elemental Damage
        2 hit     #% increased Damage with Hits against Rare and Unique Enemies
        2 hit     #% increased Melee Damage if you've dealt a Projectile Attack Hit in the past eight seconds
        2 hit     Herald Skills deal #% increased Damage
        2 hit     Damaging Ailments deal damage #% faster
        1 any     +#% to Lightning Resistance | บน jewel
        1 any     #% increased Flask Charges gained''',
    'Sapphire': '''
        3 spell   #% increased Cast Speed
        3 any     #% increased maximum Energy Shield
        2 any     #% faster start of Energy Shield Recharge
        2 spell   #% increased Spell Damage
        3 minion  Minions deal #% increased Damage
        3 minion  Minions have #% increased Attack and Cast Speed
        2 minion  Minions have #% increased Area of Effect
        1 minion  Minions have #% increased maximum Life
        2 minion  #% increased Armour / Minions deal #% increased Damage
        2 any     #% increased maximum Energy Shield / #% increased Thorns damage
        1 any     #% increased Armour / #% increased Thorns damage''',
    'Time-Lost_Ruby': '''
        3 hit     Notable Passive Skills in Radius also grant #% increased Critical Damage Bonus
        2 attack  Small Passive Skills in Radius also grant #% increased Attack Damage''',
}


ASKS = 'str', 'dex', 'int', 'str_dex', 'str_int', 'dex_int', 'str_dex_int'
WEAPONS = {'Bows': 'Bow', 'Claws': 'Claw', 'Crossbows': 'Crossbow', 'Daggers': 'Dagger', 'Flails': 'Flail', 'One_Hand_Axes': 'One Hand Axe', 'One_Hand_Maces': 'One Hand Mace', 'One_Hand_Swords': 'One Hand Sword',
           'Quarterstaves': 'Warstaff', 'Spears': 'Spear', 'Talismans': 'Talisman', 'Traps': 'TrapTool', 'Two_Hand_Axes': 'Two Hand Axe', 'Two_Hand_Maces': 'Two Hand Mace', 'Two_Hand_Swords': 'Two Hand Sword'}
SHIELDS = {'Bucklers': 'Buckler', 'Crest_Shields': 'CrestShield', 'Targes': 'Targe', 'Tower_Shields': 'TowerShield'}
# {page: (its class in the game, what its items can be for)}
PAGES = {**{f'{page}_{a}': of for a in ASKS for page, of in (('Body_Armours', ('Body Armour', 'any')), ('Boots', ('Boots', 'any')), ('Gloves', ('Gloves', 'attack spell')), ('Helmets', ('Helmet', 'any minion')))},
         **{page: (k, 'phys ele') for page, k in WEAPONS.items()}, **{page: (k, 'any') for page, k in SHIELDS.items()}, 'Amulets': ('Amulet', 'attack spell minion'), 'Belts': ('Belt', 'any'), 'Rings': ('Ring', 'attack spell'),
         'Foci': ('Focus', 'spell minion'), 'Quivers': ('Quiver', 'attack'), 'Sceptres': ('Sceptre', 'minion'), 'Staves': ('Staff', 'spell'), 'Wands': ('Wand', 'spell'),
         **{time + stone: ('Jewel', of) for time in ('', 'Time-Lost_') for stone, of in (('Diamond', 'attack spell minion'), ('Emerald', 'attack'), ('Ruby', 'attack minion'), ('Sapphire', 'spell minion attack'))}}


def examples():
    """[(page, stars, theme, text, part of the reason)]."""
    for page, block in EXAMPLES.items():
        for row in block.strip().split('\n'):
            said, _, why = row.partition(' | ')
            stars, theme, text = said.split(None, 2)
            yield page, int(stars), theme, text.strip(), why.strip()


class Table(unittest.TestCase):
    def test_what_each_modifier_is_worth(self):
        for page, stars, theme, text, why in examples():
            w = worth.rate(page, text)
            self.assertEqual((w.stars, w.theme, why in w.why), (stars, theme, True), (page, text, w.why))

    def test_no_rule_is_there_for_nothing(self):
        """Without any of them something else would be said about an example."""
        now = [worth.rate(page, text) for page, *_, text, _ in examples()]
        for n, r in enumerate(worth.RULES):
            with mock.patch.object(worth, 'RULES', worth.RULES[:n] + worth.RULES[n + 1:]):
                self.assertNotEqual([worth.rate(page, text) for page, *_, text, _ in examples()], now, r.text.pattern)

    def test_what_holds_for_one_holds_for_its_kind(self):
        """A class that is missing in a rule is found here. What is said of a bow holds for every weapon, but for what is about bows only, and so on."""
        def examples_of(some, pages, but='(?!)'):
            return pages, [text for page, *_, text, _ in examples() if page in some and not re.search(but, text)]
        jewellery, worn = ('Rings', 'Amulets', 'Belts'), ('Boots_str', 'Gloves_str', 'Helmets_str', 'Foci', *SHIELDS)
        for pages, texts in (examples_of(WEAPONS, WEAPONS, 'Equipped Quiver|Grenade|bolts?$'), examples_of(['Wands'], ('Wands', 'Staves')),
                             examples_of(['Wands'], ('Wands', 'Foci'), 'as Extra .+ Damage$|Explicit'), examples_of(SHIELDS, SHIELDS, 'Physical Damage Reduction'),
                             ((*jewellery, *SHIELDS), ['+#% to all Elemental Resistances']), (jewellery, ['+# to Armour', '#% increased Explicit Resistance Modifier magnitudes', '+#% to Maximum Quality']),
                             (worn, ['Gain Deflection Rating equal to #% of Evasion Rating', '+#% of Armour also applies to Elemental Damage']),
                             ((*worn, 'Body_Armours_str'), ['+# to Armour', '+# to maximum Energy Shield'])):
            self.assertTrue(texts)
            for text in texts:
                said = {page: worth.rate(page, text) for page in pages}
                self.assertEqual(len(set(said.values())), 1, (text, said))

    def test_the_class_and_the_builds_of_every_page(self):
        bases = Bases()
        pages = {bases.get(n).page for n in bases}
        self.assertEqual({page: (worth.class_of(page), ' '.join(worth.builds(page))) for page in pages | {'Claws', 'Traps'}}, PAGES)          # no base type of these two is known yet
        for k, of in ('Body Armour', ('any',)), ('Bow', ('phys', 'ele')), ('Jewel', ('attack', 'spell', 'minion')):         # a class will do, too
            self.assertEqual((worth.class_of(k), worth.builds(k)), (k, of))
        self.assertEqual({k for r in worth.RULES for k in r.kinds} - set(worth.CLASSES.values()), set())            # no rule waits for a class that is written in another way

    def test_a_modifier_or_its_text(self):
        both = mod('normal', 'prefix', 'Both', '(5-9)% increased Physical Damage\n+(10-19) to Accuracy Rating', [(9, 1, 1, '')])
        self.assertEqual((worth.rate('Bows', both), worth.rate('Bows', both).stars), (worth.rate('Bow', '#% increased Physical Damage / +# to Accuracy Rating'), 2))
        self.assertEqual([worth.rate('Bows', text).stars for text in both.text.split('\n')], [3, 1])          # its lines alone

    def test_reasons_are_short_and_thai(self):
        for why in *(r.worth.why for r in worth.RULES + worth.REST), *(why for _, why in worth.APART):
            self.assertRegex(why, '[\u0e01-\u0e4e]{3}')
            self.assertLess(len(why), 60)


LIFE, MANA, FIRE, COLD, ALL, CAST, SPEED, REGEN = ('+# to maximum Life', '+# to maximum Mana', '+#% to Fire Resistance', '+#% to Cold Resistance', '+#% to all Elemental Resistances', '#% increased Cast Speed',
                                                   '#% increased Movement Speed', '# Life Regeneration per second')
FLAT, HOT, MINION, CRIT, RARITY = ('Adds # to # Physical Damage to Attacks', 'Adds # to # Fire damage to Attacks', '+# to Level of all Minion Skills', '#% increased Critical Hit Chance',
                                   '#% increased Rarity of Items found')


def gear(page, *mods, room=(3, 3), more=()):
    """A base type of this page. mods: 'P' or 'S', the text, and if it is not to be five tiers with a weight of 1000: how many, and which weight."""
    made = []
    for side, text, *own in mods:
        many, w = (*own, *(5, 1000)[len(own):])
        made.append(line({'P': 'prefix', 'S': 'suffix'}[side], text, text.replace('#', '{0}'), (w,) * many, range(80, 80 - 8 * many, -8) if many > 5 else (75, 60, 40, 20, 1)))
    return Gear(Base('Test', page, 1, (), (), room), (*made, *more))


def special(kind, affix, group, text, by='', level=60):
    """A modifier that no orb gives, with a single tier."""
    return mod(kind, affix, group, text, [(level, 0, 0, text)], by)


def found(g, *some, sure=True):
    """[Found]: (LIFE, 2) is the second tier of it."""
    return [Found(find(g, text), find(g, text).tiers[n - 1].level, (), sure, '') for text, n in some]


RING = gear('Rings', ('P', FLAT), ('P', HOT), ('P', LIFE), ('P', MANA), ('S', FIRE), ('S', COLD), ('S', ALL), ('S', CAST), ('S', REGEN), ('S', '+# to Strength'), ('S', 'Gain # Life per enemy killed'))


class Items(unittest.TestCase):
    def says(self, g, *some):
        """(the theme, [what is said of each modifier])."""
        v = worth.judge(g, found(g, *some))
        return v.theme, [j.says for j in v.mods]

    def tiers(self, g, *mods):
        return [(j.tier, j.of, j.says) for j in worth.judge(g, [Found(m, m.tiers[0].level, (), True, '') for m in mods]).mods]

    def test_all_in_one_line(self):
        g = RING._replace(base=RING.base._replace(room=(3, 2)))
        for g, some, want in ((g, ((LIFE, 1), (FLAT, 2), (FIRE, 1), (COLD, 5)), 'ดี 3 อย่าง tier ต่ำ 1 อย่าง ยังว่าง 1 prefix'),
                              (RING, ((LIFE, 1), (REGEN, 1)), 'ดี 1 อย่าง ธรรมดา 1 อย่าง ยังว่าง 2 prefix และ 2 suffix'), (RING, (), 'ยังไม่มี mod ยังว่าง 3 prefix และ 3 suffix'),
                              (small := g._replace(base=g.base._replace(room=(1, 1))), ((LIFE, 1), (FIRE, 5)), 'ดี 1 อย่าง tier ต่ำ 1 อย่าง ไม่มีที่ว่าง'),
                              (small, ((LIFE, 1), (FLAT, 1)), 'ดี 2 อย่าง ยังว่าง 1 suffix')):
            self.assertEqual(worth.judge(g, found(g, *some)).text, want)
        self.assertEqual(worth.judge(RING, found(RING, (LIFE, 1), (FIRE, 1), (COLD, 1))).free, (2, 1))

    def test_nothing_is_said_that_is_not_known(self):
        """A line that was not understood may take a place, and what is not sure may be a prefix as well as a suffix."""
        some = found(RING, (LIFE, 1))
        self.assertEqual(worth.judge(RING, some, ('?',)).text, 'ดี 1 อย่าง อ่านไม่ออก 1 บรรทัด')
        self.assertEqual(worth.judge(RING, (), ('?', '?')).text, 'อ่านไม่ออก 2 บรรทัด')
        self.assertEqual(worth.judge(RING, some + found(RING, (FIRE, 1), sure=False)).text, 'ดี 2 อย่าง ยังว่าง 4 ช่อง')

    def test_places_of_a_jewel(self):
        """A modifier may allow one more on the other side."""
        attack, speed, crit, more = '#% increased Attack Damage', '#% increased Attack Speed', '#% increased Critical Damage Bonus', '+# {} Modifier allowed'
        g = gear('Diamond', ('P', attack, 1), ('S', speed, 1), ('S', crit, 1), room=(2, 2),
                 more=(special('liquid', 'prefix', 'More', '+1 Suffix Modifier allowed', 'Contempt'), special('liquid', 'suffix', 'More', '+1 Prefix Modifier allowed', 'Contempt')))
        for some, free, text in (((more.format('Suffix'), attack, speed, crit), (0, 1), 'ดี 4 อย่าง ยังว่าง 1 suffix'), ((attack, speed, crit), (1, 0), 'ดี 3 อย่าง ยังว่าง 1 prefix'),
                                 ((more.format('Prefix'), attack), (2, 1), 'ดี 2 อย่าง ยังว่าง 2 prefix และ 1 suffix')):
            self.assertEqual(worth.judge(g, found(g, *((t, 1) for t in some)))[2:], (free, text))

    def test_an_item_that_stays_as_it_is(self):
        """Nothing can be added to it, or its modifiers are hidden: then nothing is said of them."""
        some = found(RING, (LIFE, 1), (REGEN, 1))
        for state in 'corrupted', 'mirrored':
            self.assertEqual([worth.judge(RING, f, (), state)[2:] for f in (some, ())], [((0, 0), 'ดี 1 อย่าง ธรรมดา 1 อย่าง'), ((0, 0), 'ไม่มี mod')])
        self.assertEqual(worth.judge(RING, (), (), 'unidentified'), ('any', (), (0, 0), ''))
        self.assertEqual(worth.judge(RING, some, ('?',), 'corrupted').text, 'ดี 1 อย่าง ธรรมดา 1 อย่าง อ่านไม่ออก 1 บรรทัด')

    def test_which_tiers_are_high(self):
        for tier, of, best, want in ((1, 1, 99, True), (1, 2, 99, True), (2, 2, 99, False), (2, 3, 99, True), (3, 3, 99, False), (3, 5, 99, True), (3, 8, 99, True), (4, 8, 99, False), (4, 9, 99, True),
                                     (5, 10, 99, False), (5, 13, 99, True), (6, 13, 99, False), (2, 6, 2, True), (3, 6, 2, False), (2, 1, 99, False), (6, 5, 99, False)):          # the last two are weaker than any
            self.assertEqual(worth._high(tier, of, best), want, (tier, of, best))
        self.assertEqual(self.says(RING, *((LIFE, n) for n in range(1, 6)))[1], ['good', 'good', 'good', 'low', 'low'])

    def test_boots_have_to_be_fast(self):
        """Of movement speed only the two best tiers count, and the player is told what buyers want."""
        g = gear('Boots_dex', ('P', SPEED))
        judged = worth.judge(g, found(g, (SPEED, 2), (SPEED, 3))).mods
        self.assertEqual([(j.says, j.tier, j.of) for j in judged], [('good', 2, 5), ('low', 3, 5)])
        self.assertRegex(judged[1].why, r'30%.*T3 จาก 5')

    def test_what_kind_of_build_it_is_for(self):
        sword = gear('One_Hand_Swords', ('P', 'Adds # to # Physical Damage'), ('P', 'Adds # to # Fire Damage'), ('S', '#% increased Attack Speed'), ('S', '+# to Strength'))
        phys, fire, fast, strength = (m.text for m in sword.mods)
        helmet, amulet = gear('Helmets_int', ('P', LIFE), ('S', MINION), ('S', CRIT)), gear('Amulets', ('P', LIFE), ('S', CRIT))
        for g, some, want in ((sword, ((phys, 1), (fast, 1), (fire, 4)), ('phys', ['good', 'good', 'plain'])), (sword, ((fire, 1), (fast, 1)), ('ele', ['good', 'good'])),
                              (sword, ((fast, 1), (strength, 1)), ('any', ['good', 'plain'])), (sword, ((strength, 1),), ('any', ['plain'])), (sword, (), ('any', [])),
                              (helmet, ((MINION, 1), (CRIT, 1), (LIFE, 1)), ('minion', ['good', 'plain', 'good'])), (helmet, ((CRIT, 1), (LIFE, 1)), ('any', ['good', 'good'])),
                              (RING, ((LIFE, 1), (FIRE, 1)), ('any', ['good', 'good'])), (RING, ((CAST, 1), (FLAT, 4)), ('spell', ['good', 'plain'])),
                              (RING, ((MANA, 1), (FLAT, 1)), ('attack', ['plain', 'good'])), (RING, ((MANA, 1), (FLAT, 5)), ('spell', ['good', 'plain'])),         # three stars count more than two, and a low tier less
                              (RING, ((CAST, 5), (LIFE, 1)), ('spell', ['low', 'good'])), (amulet, ((CRIT, 1), (LIFE, 1)), ('any', ['good', 'good']))):           # but more than nothing
            self.assertEqual(self.says(g, *some), want, some)
        speed, *spells = '#% increased Attack Speed', CAST, MANA, '#% increased maximum Mana', 'Gain #% of Damage as Extra Cold Damage with Spells'
        ring = gear('Rings', ('S', speed), *(('P', t) for t in spells))
        self.assertEqual([self.says(ring, (speed, 1), *((t, 5) for t in spells[:n]))[0] for n in (3, 4)], ['attack', 'spell'])          # it takes four low tiers to make up for a high one
        wand = gear('Wands', ('P', MANA), ('S', CAST))
        self.assertEqual([self.says(wand, (t, 1))[0] for t in (MANA, CAST)], ['any', 'spell'])           # it is for spells anyway, but only one of these tells it
        self.assertIn('โจมตีหรือเวท', worth.judge(helmet, found(helmet, (MINION, 1), (CRIT, 1))).mods[1].why)

    def test_what_nobody_can_use_together(self):
        """Bows and spears, fire and cold: what is worth more to one of them counts, and the rest is for others. What is for all goes with both."""
        bows, spears, fire, cold, ignite, chaos, phys, elemental, speed = ('#% increased ' + what for what in (
            'Damage with Bows', 'Damage with Spears', 'Fire Damage', 'Cold Damage', 'Ignite Magnitude', 'Chaos Damage', 'Global Physical Damage', 'Elemental Damage', 'Attack Speed'))
        quiver, pierce = '#% increased bonuses gained from Equipped Quiver', 'Damage Penetrates #% Cold Resistance'
        g = gear('Diamond', *(('P', t) for t in (bows, spears, quiver, fire, cold, pierce, ignite, chaos, phys, elemental)), ('S', speed), room=(3, 3))
        yes, no, low = 'good', 'plain', 'low'
        for some, want in ((((bows, 1), (spears, 1), (speed, 1)), [yes, no, yes]), (((bows, 2), (spears, 1)), [no, yes]), (((bows, 4), (spears, 3)), [no, yes]),
                           (((spears, 1), (bows, 4), (quiver, 1)), [no, low, yes]), (((fire, 1), (cold, 1)), [yes, no]), (((fire, 1), (cold, 2), (pierce, 3)), [no, yes, yes]),
                           (((fire, 1), (ignite, 1)), [yes, yes]), (((cold, 1), (ignite, 2)), [yes, no]), (((chaos, 1), (phys, 1)), [yes, yes]), (((chaos, 1), (fire, 2)), [yes, no]),
                           (((bows, 1), (elemental, 1), (cold, 1)), [yes, yes, yes]), (((bows, 1), (spears, 2), (fire, 2), (cold, 1)), [yes, no, no, yes])):
            self.assertEqual(self.says(g, *some)[1], want, some)
        judged = worth.judge(g, found(g, (bows, 1), (spears, 1), (fire, 1), (cold, 1), (speed, 1))).mods
        self.assertEqual([j.narrow for j in judged], [True] * 4 + [False])          # some builds only: the player should know it
        self.assertRegex(judged[1].why, 'อาวุธคนละชนิด')
        self.assertRegex(judged[3].why, 'ดาเมจคนละชนิด')
        self.assertEqual([f.mod.text for f in worth.pick(g, found(g, (bows, 1), (spears, 1), (speed, 1)))], [speed, bows])          # nor are both searched for
        self.assertEqual(self.says(RING, (HOT, 1), (FLAT, 1))[1], [yes, yes])         # added damage is good for whoever attacks
        weapons = [f'#% increased Damage with {w}' for w in ('Bows', 'Crossbows', 'Daggers', 'Maces', 'Quarterstaves', 'Spears', 'Swords')]
        damage = fire, cold, '#% increased Lightning Damage', phys
        for some in weapons, damage, (cold, '#% increased Magnitude of Bleeding you inflict'), (cold, '#% increased Impale Magnitude'), (fire, '#% increased Chaos Damage / #% increased Withered Magnitude'):
            for one in some:            # each of them once as the best one
                g = gear('Diamond', *(('P', t) for t in some), room=(9, 9))
                self.assertEqual(self.says(g, *((t, 1 if t == one else 2) for t in some))[1], [yes if t == one else no for t in some], one)

    def test_extra_damage_of_an_element_is_for_all_who_attack(self):
        phys, extra, fire = '#% increased Physical Damage', 'Gain #% of Damage as Extra Fire Damage', 'Adds # to # Fire Damage'
        bow = gear('Bows', ('P', phys), ('P', fire), more=(special('perfect_essence', 'prefix', 'Extra', 'Gain (20-25)% of Damage as Extra Fire Damage', 'Perfect Essence of Flames'),))
        for own, theme in (phys, 'phys'), (fire, 'ele'):
            self.assertEqual(self.says(bow, (own, 1), (extra, 1)), (theme, ['good', 'good']))

    def test_what_is_for_a_build_that_the_item_is_seldom_for(self):
        """A helmet is for anybody or for minions; but one with nothing else than a modifier for spells is a good one for spells."""
        area, rage, spell = 'Spell Skills have #% increased Area of Effect', '+# to Maximum Rage', '#% increased Spell Damage'
        g = gear('Helmets_int', ('P', LIFE), ('P', rage), ('S', MINION), ('S', area), ('S', '+# to Strength'))
        jewel = gear('Emerald', ('P', spell), ('S', '#% increased Attack Speed'), room=(2, 2))
        for g, some, want in ((g, ((area, 1),), ('spell', ['good'])), (g, ((rage, 1), (LIFE, 1)), ('attack', ['good', 'good'])), (g, ((MINION, 1), (area, 1)), ('minion', ['good', 'plain'])),
                              (g, ((LIFE, 1), ('+# to Strength', 1)), ('any', ['good', 'plain'])), (jewel, ((spell, 1),), ('spell', ['good'])),
                              (jewel, ((spell, 1), ('#% increased Attack Speed', 1)), ('attack', ['plain', 'good']))):
            self.assertEqual(self.says(g, *some), want, some)
        self.assertIn('build เวทอยากได้', worth.judge(jewel, found(jewel, (spell, 1), ('#% increased Attack Speed', 1))).mods[0].why)

    def test_what_nobody_wants_has_its_own_reason(self):
        g = gear('Helmets_int', ('S', REGEN), ('S', '#% increased Attack Speed while on Full Mana'), ('S', MINION))
        for text in REGEN, '#% increased Attack Speed while on Full Mana':          # not that some other build would want it
            self.assertEqual([(j.says, j.why) for j in worth.judge(g, found(g, (text, 1), (MINION, 1))).mods[:1]], [('plain', 'ใช้แค่บาง build')])

    def test_what_an_essence_gave(self):
        """It has a tier like any other modifier: that of the ordinary one with such numbers."""
        given = [special('essence', 'suffix', FIRE, f'+({low}-{low + 9})% to Fire Resistance', 'Essence') for low in (40, 33, 3)]
        alone = special('perfect_essence', 'suffix', 'Haste', '(7-9)% increased Attack Speed', 'Alloy')
        self.assertEqual(self.tiers(RING, *given, alone), [(2, 5, 'good'), (3, 5, 'good'), (6, 5, 'low'), (1, 1, 'good')])
        self.assertRegex(worth.judge(RING, [Found(given[2], 60, (), True, '')]).mods[0].why, 'ค่าต่ำเกินไป')         # there is no such tier
        two = mod('normal', 'prefix', 'Cold', 'Adds (9-12) to (20-22) Cold damage to Attacks', [(9 - n, 1, 1, f'Adds ({9 - n}-12) to ({20 - 5 * n}-22) Cold damage to Attacks') for n in range(4)])
        given = special('essence', 'prefix', 'Cold', 'Adds (9-12) to (12-22) Cold damage to Attacks', 'Essence')
        self.assertEqual(self.tiers(RING._replace(mods=(*RING.mods, two)), given), [(3, 4, 'good')])          # both of its numbers count

    def test_what_is_weaker_than_any_ordinary_one(self):
        """A single tier is not always the best one."""
        text = 'Skills which create Fissures have a {}% chance to create an additional Fissure'
        dark = [special('desecrated', 'suffix', 'Fissure', text.format(roll)) for roll in ('(15-25)', '(45-50)')]
        g = Gear(Base('Test', 'Two_Hand_Maces', 1, (), (), (3, 3)), (*dark, mod('normal', 'suffix', 'Fissure', text.format('(40-60)'), [(60, 9, 9, text.format('(40-60)'))])))
        self.assertEqual(self.tiers(g, *dark), [(2, 1, 'low'), (1, 1, 'good')])
        life = [special('essence', 'prefix', 'Life', '+(30-39) to maximum Life', by) for by in ('Lesser Essence of the Body', 'Essence of the Body')]
        self.assertEqual(self.tiers(gear('Foci', ('P', MANA), more=life), *life), [(2, 1, 'low'), (1, 1, 'good')])           # no orb gives it here, and nothing tells how good it is but the name

    def test_an_essence_in_the_place_of_another_modifier(self):
        """It says more than the ordinary one, but it is no better: what counts are the numbers."""
        shield, text = '#% increased Energy Shield', '({}-{})% increased Armour, Evasion and Energy Shield'
        g = gear('Body_Armours_int', ('P', shield), ('P', LIFE), ('S', FIRE))
        given = [special('essence', 'prefix', shield, text.format(low, low + 5), 'Lesser Essence of Enhancement') for low in (50, 32, 12)]
        self.assertEqual(self.tiers(g, *given), [(1, 5, 'good'), (3, 5, 'good'), (5, 5, 'low')])
        others = (special('perfect_essence', 'prefix', shield, text.format(12, 17), 'Alloy'), special('essence', 'suffix', shield, text.format(12, 17), 'Essence'),
                  special('essence', 'prefix', shield, '(12-17)% increased Armour / +(1-5) to maximum Life', 'Essence'))
        self.assertEqual(self.tiers(g, *others), [(1, 1, 'good')] * 3)          # these are something else


class Picking(unittest.TestCase):
    def pick(self, g, *some, **more):
        return [f.mod.text for f in worth.pick(g, found(g, *some), **more)]

    def test_the_best_first(self):
        self.assertEqual(self.pick(RING, (FIRE, 2), (MANA, 1), (CAST, 3), (ALL, 1)), [ALL, CAST, MANA, FIRE])

    def test_no_more_than_asked_for(self):
        some = (LIFE, 1), (MANA, 1), (FIRE, 1), (COLD, 1), (CAST, 1)
        self.assertEqual((len(self.pick(RING, *some)), self.pick(RING, *some, most=2)), (4, [CAST, LIFE]))

    def test_weaker_ones_fill_it_up_to_three(self):
        self.assertEqual(self.pick(RING, (LIFE, 4), (FIRE, 5), (COLD, 4), (CAST, 1)), [CAST, LIFE, COLD])
        self.assertEqual(self.pick(RING, (LIFE, 4), (FIRE, 1), (COLD, 1), (CAST, 1)), [CAST, FIRE, COLD])

    def test_what_nobody_wants_is_left_out(self):
        self.assertEqual(self.pick(RING, (REGEN, 1), (LIFE, 5), (FLAT, 5), (CAST, 1)), [CAST, LIFE])          # nor what does not go with the rest
        self.assertEqual((self.pick(RING, ('Gain # Life per enemy killed', 1), (REGEN, 1)), self.pick(RING)), ([REGEN], []))            # a single one, and not the worst of them

    def test_defences_sell_an_armour_but_no_boots(self):
        recharge = '#% increased Energy Shield Recharge Rate'
        for own in '+# to maximum Energy Shield', '#% increased Energy Shield', '+# to Armour', '#% increased Evasion Rating':
            mods = ('P', own), ('P', LIFE), ('S', FIRE), ('S', COLD), ('S', recharge)
            for pages, want in (('Foci', 'Body_Armours_int', *SHIELDS), [own, LIFE, FIRE]), (('Helmets_int', 'Gloves_int', 'Boots_int'), [LIFE, FIRE, COLD]):
                for page in pages:
                    self.assertEqual(self.pick(gear(page, *mods), (own, 2), (LIFE, 2), (FIRE, 2), (COLD, 2), most=3), want, (page, own))
        self.assertEqual(self.pick(gear('Boots_int', *mods), (recharge, 2), (LIFE, 2), most=1), [recharge])            # how fast it comes back is no such total


def crafted(text, group, by, level=60, affix='suffix'):
    return special('perfect_essence', affix, group, text, by, level)


class Goals(unittest.TestCase):
    """What is suggested for a base type."""

    def texts(self, g, theme='any', level=80):
        return {goal: [w.mod.text for w in wants] for goal, wants in worth.suggest(g, theme, level).items()}

    def test_what_always_holds(self):
        """On items of every size, for every build and item level: such an item can exist, and judge() has nothing against it."""
        page_of_mods = [('P', FLAT), ('P', HOT), ('P', LIFE), ('P', MANA), ('P', RARITY, 3), ('P', '#% increased Fire Damage'), ('P', '#% increased Cold Damage'), ('P', '+# to Spirit', 4),
                        ('P', '# to # Physical Thorns damage'), ('S', FIRE), ('S', COLD), ('S', ALL), ('S', CAST), ('S', MINION, 3), ('S', CRIT), ('S', REGEN), ('S', '#% increased Exposure Effect', 2),
                        ('S', '#% increased Attack Speed')]
        twins = [line('suffix', 'Level', '+{} to Level of all ' + kind, (9, 90, 900)) for kind in ('Melee Skills', 'Projectile Skills')]
        more = [*twins, line('suffix', RARITY + ' 2', '{}% increased Rarity of Items found', (100, 500)), crafted('(5-9)% increased Dexterity', 'Dex', 'Swift Alloy', 10),
                crafted('60% increased effect of Socketed Augment Items', 'Socket', 'Essence of Horror', 10)]
        for page in 'Rings', 'Amulets', 'Boots_str', 'Helmets_str', 'Gloves_dex', 'Belts', 'Diamond':
            for room in ((2, 2),) if page == 'Diamond' else ((3, 3), (4, 2), (2, 3)):
                g = gear(page, *page_of_mods, room=room, more=more)
                for theme in worth.builds(page):
                    for level in 0, 1, 30, 62, 80:
                        for goal, wants in worth.suggest(g, theme, level).items():
                            about = page, room, theme, level, goal
                            plan.check(g, level or 100, wants)          # it raises when there is no room, or two are of one group
                            rules = [worth._rule(page, w.mod) for w in wants]
                            self.assertEqual(len({w.mod.text for w in wants}), len(wants), about)
                            self.assertLessEqual(sum(r.narrow for r in rules), 1, about)
                            sure = [w.mod.by for w in wants if w.mod.kind == 'perfect_essence']
                            self.assertTrue(len(sure) < 2 and (goal == 'top' or 'Essence of Horror' not in sure), about)
                            self.assertTrue(all(r.worth.stars > 1 for r in rules), about)
                            if level in (0, 80):           # on others there may be no high tier at all
                                self.assertEqual({j.says for j in worth.judge(g, [Found(w.mod, w.level, (), True, '') for w in wants]).mods}, {'good'}, about)

    def test_how_many(self):
        mods = [('P', t, 5, 5000) for t in (LIFE, MANA, FLAT, HOT, RARITY, '+# to Spirit')] + [('S', t) for t in (FIRE, COLD, ALL, CAST)]
        for page, room, want in ('Rings', (3, 3), (3, 4, 6)), ('Rings', (4, 2), (3, 4, 6)), ('Rings', (3, 1), (2, 3, 4)), ('Rings', (3, 2), (2, 3, 5)), ('Diamond', (2, 2), (2, 3, 4)):
            for theme in 'attack', 'spell':
                if page == 'Diamond':
                    mods = [('P', '#% increased Attack Damage'), ('P', '#% increased Spell Damage'), ('P', '#% increased maximum Energy Shield'), ('S', '#% increased Attack Speed'), ('S', CAST), ('S', CRIT)]
                wants = worth.suggest(gear(page, *mods, room=room), theme, 80)
                self.assertEqual([len(w) for w in wants.values()], list(want), (page, room, theme))
                self.assertLessEqual(max(sum(w.mod.affix == side for w in wants[goal]) for side in SIDES for goal in ('starter', 'good')), 2)          # never all of them on one side
        g = gear('Rings', *[('P', t) for t in (LIFE, FLAT, HOT, RARITY, '+# to Spirit')], ('S', FIRE), room=(5, 1))          # except where there is no other way
        self.assertEqual([len(w) for w in worth.suggest(g, 'attack', 80).values()], [3, 4, 6])

    def test_how_good(self):
        """Half of the tiers will do for the first goal, but none after the fourth, and so on; none is lower than what judge() calls good."""
        for many, want in (5, [3, 2, 2]), (8, [3, 3, 2]), (10, [4, 3, 2]), (13, [4, 3, 2]), (3, [2, 2, 1]), (1, [1, 1, 1]):
            g = gear('Belts', ('P', LIFE, many), ('P', 'Flasks gain # charges per Second', many), *(('S', f'+#% to {kind} Resistance', many) for kind in ('Fire', 'Cold', 'Chaos')))
            self.assertEqual([{w.mod.number(w.level) for w in wants} for wants in worth.suggest(g, 'any', 82).values()], [{f'T{n}'} for n in want], many)

    def test_what_comes_easily(self):
        g = gear('Belts', ('P', LIFE), ('S', FIRE, 1, 2000), ('S', COLD, 5, 3000), ('S', '+#% to Lightning Resistance', 5, 1000), ('S', '+#% to Chaos Resistance', 5, 10))
        self.assertEqual(self.texts(g)['starter'], [LIFE, COLD, '+#% to Lightning Resistance'])           # of the last three tiers will do: that makes 3000 against 2000
        g = gear('Belts', ('P', LIFE), ('S', FIRE, 1, 4000), ('S', COLD, 5, 3000), ('S', '+#% to Lightning Resistance', 5, 1000))
        self.assertEqual(self.texts(g)['starter'], [LIFE, COLD, FIRE])          # and not all five of them, which would be 5000 against 4000
        g = gear('Diamond', ('S', 'Minions have #% increased Attack and Cast Speed', 1), ('P', 'Minions have #% increased Area of Effect', 1), ('P', 'Minions deal #% increased Damage', 1), room=(2, 2))
        self.assertEqual(self.texts(g, 'minion')['starter'][0], 'Minions deal #% increased Damage')           # when they come just as easily, the better one

    def test_what_the_build_lives_on(self):
        """It belongs to every goal, however rare it is; only the first one does without it when something else that is much in demand comes far more easily. For the other build it is not even looked at."""
        for w, want in (201, True), (199, False), (3, False):
            g = gear('Helmets_dex', ('P', LIFE, 5, 9000), ('P', '+# to Evasion Rating'), ('P', RARITY), ('S', FIRE), ('S', COLD), ('S', MINION, 5, w), ('S', CRIT),
                     ('S', '#% increased Reservation Efficiency of Skills', 5, 999))
            texts = self.texts(g, 'minion')
            self.assertEqual({goal: MINION in some for goal, some in texts.items()}, {'starter': want, 'good': True, 'top': True}, w)
            self.assertIn(MINION if want else RARITY, texts['starter'])
            self.assertFalse(any(MINION in some for some in self.texts(g, 'any').values()))
            self.assertFalse(any(CRIT in some for some in texts.values()))

    def test_boots_without_speed_are_no_goal(self):
        g = gear('Boots_dex', ('P', LIFE), ('P', SPEED, 5, 3), ('S', RARITY, 5, 3000), ('S', FIRE), ('S', COLD))
        for level in 80, 62, 45, 1:
            self.assertTrue(all(SPEED in texts for texts in self.texts(g, level=level).values()), level)
        self.assertEqual([next(w.level for w in wants if w.mod.text == SPEED) for wants in worth.suggest(g, 'any', 80).values()], [60, 60, 60])            # and a third tier will not do

    def test_much_in_demand(self):
        """The second goal has two modifiers with three stars where there are so many, the last one all that fit; what is made for the build goes first there."""
        g = gear('Amulets', ('P', LIFE), ('P', MANA), ('P', '+# to Spirit', 5, 100), ('S', FIRE), ('S', COLD), ('S', CAST, 5, 90), ('S', ALL, 5, 80), ('S', RARITY, 5, 80),
                 ('S', '+# to Level of all Spell Skills', 3, 5))
        texts = self.texts(g, 'spell')
        self.assertEqual([sum(worth.rate('Amulets', t).stars == 3 for t in some) for some in texts.values()], [1, 2, 4])
        self.assertEqual(texts['good'], ['+# to Spirit', MANA, CAST, FIRE])
        self.assertEqual(texts['top'], ['+# to Spirit', MANA, LIFE, CAST, '+# to Level of all Spell Skills', ALL])

    def test_a_perfect_essence_or_an_alloy(self):
        """Only one: an item has room for one crafted modifier. A cheap one may be in every goal, a dear one only in the last. What it gives in place of an ordinary one is no goal of its own."""
        socket, fire = crafted('60% increased effect of Socketed Augment Items', 'Socket', 'Essence of Horror'), crafted('+(80-99)% to Fire Resistance', FIRE, 'Perfect Essence of Fire')
        cool, burn = (crafted(f'(24-30)% increased {what}', what, by) for what, by in (('Cooldown Recovery Rate', 'Mystic Alloy'), ('Exposure Effect', 'Perfect Essence of Burning')))
        g = gear('Boots_dex', ('P', SPEED), ('P', LIFE), ('S', FIRE), ('S', COLD), ('S', '+#% to Chaos Resistance'))

        def sure(*more, level=80):
            return [[w.mod.by for w in wants if w.mod.by] for wants in worth.suggest(g._replace(mods=g.mods + more), 'any', level).values()]
        self.assertEqual(sure(socket, cool, fire, cool._replace(affix='')), [['Mystic Alloy'], ['Mystic Alloy'], ['Essence of Horror']])
        self.assertEqual(sure(cool), [['Mystic Alloy']] * 3)           # what is certain is taken before what comes easily
        self.assertEqual((sure(socket), sure(fire)), ([[], [], ['Essence of Horror']], [[]] * 3))
        self.assertEqual((sure(cool, level=59), sure(cool._replace(by='Sovereign Alloy'))), ([[]] * 3, [[], [], ['Sovereign Alloy']]))           # it needs an item level, too
        self.assertEqual(sure(burn), [['Perfect Essence of Burning']] * 3)
        for by in 'Cyclonic', 'Expansive', 'Swift', 'Prismatic', 'Adaptive', 'Protective', 'Runic', 'Transcendent', 'Celestial', "The Runefather's":
            dear = by in ('Runic', 'Transcendent', 'Celestial', "The Runefather's")
            self.assertEqual(sure(cool._replace(by=f'{by} Alloy')), [[] if dear else [f'{by} Alloy']] * 2 + [[f'{by} Alloy']])

    def test_a_weapon_begins_with_a_perfect_essence(self):
        """It gives for 3 ex what else takes a hundred bases."""
        flat, extra, crit, speed = 'Adds # to # Physical Damage', 'Gain #% of Damage as Extra Physical Damage', '#% increased Critical Hit Chance', '#% increased Attack Speed'
        g = gear('Daggers', ('P', flat), ('P', '#% increased Physical Damage'), ('S', crit), ('S', speed),
                 more=(crafted('Gain (20-25)% of Damage as Extra Physical Damage', 'Extra', 'Perfect Essence of Abrasion', 60, 'prefix'),))
        texts = self.texts(g, 'phys')
        self.assertTrue(all(extra in some for some in texts.values()))
        self.assertEqual(texts['starter'][0], extra)
        fire = 'Adds # to # Fire Damage'
        g = gear('Daggers', ('P', fire, 5, 300), ('S', crit), ('S', speed), more=(crafted('Gain (20-25)% of Damage as Extra Fire Damage', 'Extra', 'Perfect Essence of Flames', 60, 'prefix'),))
        self.assertEqual(self.texts(g, 'ele')['starter'][:2], [fire, 'Gain #% of Damage as Extra Fire Damage'])          # but what is certain does not take the place of what the build lives on

    def test_only_one_that_few_can_use(self):
        """Fire and cold in one ring are for nobody, and what everybody can use is taken before them."""
        g = gear('Rings', ('P', '#% increased Fire Damage'), ('P', '#% increased Cold Damage'), ('P', LIFE, 5, 400), ('S', CAST))
        texts = list(self.texts(g, 'spell').values())
        self.assertEqual((texts[0], len(texts[-1])), ([LIFE, '#% increased Fire Damage', CAST], 3))

    def test_the_item_level(self):
        g = gear('Rings', ('P', LIFE), ('P', FLAT), ('S', FIRE), ('S', ALL))
        self.assertEqual({w.level for wants in worth.suggest(g, 'attack', 45).values() for w in wants}, {40})            # the third of five tiers, and no lower one
        self.assertEqual(worth.suggest(g, 'attack', 0), worth.suggest(g, 'attack', 100))
        self.assertEqual([[w.level for w in wants] for wants in worth.suggest(gear('Rings', ('P', LIFE)), 'attack', 80).values()], [[40], [60]])

    def test_what_is_not_possible(self):
        sword = gear('One_Hand_Swords', ('P', 'Adds # to # Physical Damage'), ('P', 'Adds # to # Fire Damage'))
        self.assertTrue(worth.suggest(sword, 'any', 80))
        self.assertEqual(worth.suggest(sword, 'any', 80), worth.suggest(sword, 'phys', 80))           # there is no sword for any build: then it is the most usual one
        self.assertEqual((worth.suggest(gear('Boots_dex', ('S', REGEN)), 'any', 80), worth.suggest(gear('Boots_dex'), 'any', 80)), ({}, {}))
        self.assertEqual(list(worth.suggest(gear('Ruby', ('P', '#% increased Attack Damage', 1), room=(2, 2)), 'attack', 80)), ['starter'])           # the others would be the same

    def test_a_plan_can_be_made_for_them(self):
        g = crafting.gear()
        g = g._replace(base=g.base._replace(page='Rings'))
        wants = worth.suggest(g, 'spell', 80)['starter']
        self.assertEqual([w.mod.text for w in wants], [MANA, LIFE, FIRE])
        self.assertEqual(set(plan.make(g, 80, wants, PRICES.get).wants), set(wants))


if __name__ == '__main__':
    unittest.main()
