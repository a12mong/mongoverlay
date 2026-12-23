"""Searches for the official trade site and their addresses, for items that are made up here, and the tool that makes the table of the site's numbers. The site itself is never asked."""
import base64
import gzip
import importlib.util
import json
import pathlib
import re
import time
import unittest
from unittest import mock

from . import crafting
from mongpoe2assist.craft import trade, words
from mongpoe2assist.craft.item import Found, Item, from_text
from mongpoe2assist.craft.mods import Bases, Gear, pattern
from mongpoe2assist.craft.odds import Want
from mongpoe2assist.craft.plan import Cannot
from mongpoe2assist.core.names import Names

BASES = Bases()
TOOL = pathlib.Path(__file__).parents[1] / 'tools' / 'make_stats.py'


def made(affix, group, *texts, kind='normal', by='', thai=()):
    """A modifier with one tier for each text, the best one first. They need the item levels 75, 60, 45 and so on."""
    m = crafting.mod(kind, affix, group, texts[0], [(75 - 15 * n, 9, 9, t) for n, t in enumerate(texts)], by)
    return m._replace(thai=pattern(thai[0]), tiers=tuple(t._replace(thai=w) for t, w in zip(m.tiers, thai))) if thai else m


def number(*stats):
    return str(trade.number(stats))


def back(url):
    """(league, search) from an address, as the site has to read it."""
    *_, league, tail = url.split('/')
    return league, json.loads(gzip.decompress(base64.urlsafe_b64decode(tail + '=' * (-len(tail) % 4))))


def asked(query):
    """{what is asked for: its value} of the only group of a search, which is one where all have to be there."""
    (group,) = query['stats']
    assert group['type'] == 'and' and len({f['id'] for f in group['filters']}) == len(group['filters'])
    return {f['id']: f.get('value') for f in group['filters']}


LIFE = made('prefix', 'Life', '+(80-99) to maximum Life', '+(60-79) to maximum Life', '+(40-59) to maximum Life')
FLAMES = made('prefix', 'FireDamage', 'Adds (10-15) to (20-26) Fire damage to Attacks', 'Adds (5-8) to (12-14) Fire damage to Attacks')
FIRE = made('suffix', 'Fire', '+(41-45)% to Fire Resistance', '+(36-40)% to Fire Resistance')
RARE = [made(side, 'Rarity', '(15-18)% increased Rarity of Items found', '(11-14)% increased Rarity of Items found') for side in ('prefix', 'suffix')]
SPEED = made('suffix', 'Speed', '(17-19)% increased Attack Speed', '(14-16)% increased Attack Speed')
AIM = made('prefix', 'Accuracy', '+(300-400) to Accuracy Rating', '+(200-299) to Accuracy Rating')
SHIELD = made('prefix', 'DefencesPercent', '(80-91)% increased Energy Shield', '(68-79)% increased Energy Shield')
HYBRID = made('prefix', 'Both', '(33-38)% increased Energy Shield\n+(33-39) to maximum Life', '(27-32)% increased Energy Shield\n+(26-32) to maximum Life')
LIGHT = made('suffix', 'Asks', '(35-31)% reduced Attribute Requirements', '(30-26)% reduced Attribute Requirements')
ODD = made('suffix', 'Odd', '(5-8)% increased Everything')

IS_LIFE, IS_FIRE, IS_RARE, IS_SHIELD = (f'explicit.stat_{number(s)}' for s in ('base_maximum_life', 'base_fire_damage_resistance_%', 'base_item_found_rarity_+%', 'local_energy_shield_+%'))


class Numbers(unittest.TestCase):
    def test_from_the_names_the_game_has(self):
        """These are numbers the site is known to use. The names have lengths of all kinds: four letters are taken at a time."""
        for stats, want in ((['additional_dexterity'], 3261801346), (['base_maximum_life'], 3299347043), (['base_resist_all_elements_%'], 2901986750), (['additional_strength'], 4080418644),
                            (['local_physical_damage_+%', 'local_weapon_no_physical_damage'], 1509134228), (['attack_minimum_added_fire_damage', 'attack_maximum_added_fire_damage'], 1573130764)):
            self.assertEqual(trade.number(stats), want, stats)

    def test_the_same_words_on_another_kind_of_item(self):
        speed, aim, shield, attributes = '#% increased Attack Speed', '+# to Accuracy Rating', '+# to maximum Energy Shield', '+# to all Attributes'
        for page, text, stat in (('Gemini Bow', speed, 'local_attack_speed_+%'), ('Sapphire Ring', speed, 'attack_speed_+%'), ('Ruby', speed, 'attack_speed_+%'),
                                 ('Gemini Bow', aim, 'local_accuracy_rating'), ('Rawhide Boots', aim, 'accuracy_rating'), ('Vile Robe', shield, 'local_energy_shield'),
                                 ('Lapis Amulet', shield, 'base_maximum_energy_shield'), ('Sapphire Ring', shield, 'base_maximum_energy_shield'),
                                 ('Lapis Amulet', attributes, 'additional_all_attributes'), ('Gemini Bow', attributes, 'base_all_attributes')):
            m = made('prefix', 'X', text.replace('#', '(5-8)'))
            self.assertEqual(trade._lines(m, Gear(BASES.get(page), (m,))), [(text, number(stat))], page)

    def test_no_guess_between_two_numbers(self):
        table = {'lines': {'A': ['1', '-2'], 'B': ['3', '4', '5']}, 'where': {'4': 'weapon.bow', '5': 'armour'}}
        self.assertEqual([trade.pick(table, line, 'weapon.bow') for line in 'ABC'], ['', '4', ''])
        self.assertEqual([trade.pick(table, 'B', c) for c in ('armour.boots', 'accessory.ring', 'weapon.bow')], ['5', '3', '4'])

    def test_every_kind_of_item_has_one_number_for_a_line(self):
        table, pages = trade._table(), {BASES.get(n).page for n in BASES}
        several = {line: some for line, some in table['lines'].items() if len(some) > 1}
        self.assertGreater(len(table['lines']), 700)
        self.assertGreater(len(several), 10)
        self.assertLessEqual(table['where'].keys(), {n for some in several.values() for n in some})
        for line in several:
            for page in pages:
                c = trade.category(page)
                here = [n for n in several[line] if c.startswith(table['where'].get(n, '?'))]
                self.assertLessEqual(len(here), 1, (line, page))
                self.assertTrue(here or line == '#% more Spell Damage' or sum(n not in table['where'] for n in several[line]) == 1, (line, page))         # that one is on wands, staves and foci only

    def test_the_table_is_well_formed(self):
        table = trade._table()
        for text, some in (*table['lines'].items(), *table['mods'].items()):
            self.assertTrue(some and all(n == '' and '\n' in text or n.lstrip('-').split('|')[0].isdigit() for n in some), text)
            self.assertNotRegex(text, r'\d|\[|^\s|\s$')
        for text, some in table['mods'].items():
            self.assertIn(len(some), (1, text.count('\n') + 1))
        self.assertEqual(table['lacks'].keys(), {'fractured', 'desecrated'})


class Addresses(unittest.TestCase):
    QUERY = {'status': {'option': 'securable'}, 'type': 'Maelström', 'stats': [{'type': 'and', 'filters': []}]}

    def test_read_again(self):
        url = trade.address('HC Conquerors of Wraeclast', self.QUERY)
        self.assertRegex(url, r'^https://pathofexile2\.com/trade/search/poe2/HC%20Conquerors%20of%20Wraeclast/[\w-]+$')          # not even a = at the end
        self.assertEqual(back(url), ('HC%20Conquerors%20of%20Wraeclast', self.QUERY))
        self.assertIn('/A%2FB%3F%23/', trade.address('A/B?#', self.QUERY))          # a name can never lead anywhere else
        for n in range(6):          # of every length
            url = trade.address('Standard', {'type': 'x' * n})
            self.assertEqual((url.count('='), back(url)[1]), (0, {'type': 'x' * n}))

    def test_the_same_every_time(self):
        first = trade.address('Standard', self.QUERY)
        with mock.patch.object(time, 'time', lambda: 1e9):
            self.assertEqual(trade.address('Standard', self.QUERY), first)
        packed = base64.urlsafe_b64decode(first.rsplit('/', 1)[1] + '==')
        self.assertEqual((packed[:2], packed[4:8]), (b'\x1f\x8b', bytes(4)))           # gzip, and no time in it

    def test_never_too_long(self):
        noise = ''.join(str(trade.number([str(n)])) for n in range(400))
        lengths = set()
        for n in range(1000, 4000, 7):
            url = trade.address('Standard', {'type': noise[:n]})
            lengths.add(url and len(url))
        self.assertIn(None, lengths)
        self.assertTrue(1950 < max(lengths - {None}) <= trade.LONGEST == 2000)


class Kinds(unittest.TestCase):
    PAGES = {'accessory.ring': 'Rings', 'accessory.amulet': 'Amulets', 'accessory.belt': 'Belts', 'armour.chest': 'Body_Armours', 'armour.boots': 'Boots', 'armour.gloves': 'Gloves', 'armour.helmet': 'Helmets',
             'armour.quiver': 'Quivers', 'armour.shield': 'Tower_Shields Targes Crest_Shields', 'armour.buckler': 'Bucklers', 'armour.focus': 'Foci', 'weapon.bow': 'Bows', 'weapon.crossbow': 'Crossbows',
             'weapon.claw': 'Claws', 'weapon.dagger': 'Daggers', 'weapon.flail': 'Flails', 'weapon.spear': 'Spears', 'weapon.warstaff': 'Quarterstaves', 'weapon.sceptre': 'Sceptres', 'weapon.staff': 'Staves',
             'weapon.wand': 'Wands', 'weapon.talisman': 'Talismans', 'weapon.oneaxe': 'One_Hand_Axes', 'weapon.onemace': 'One_Hand_Maces', 'weapon.onesword': 'One_Hand_Swords', 'weapon.twoaxe': 'Two_Hand_Axes',
             'weapon.twomace': 'Two_Hand_Maces', 'weapon.twosword': 'Two_Hand_Swords', 'jewel': 'Ruby Emerald Sapphire Diamond Time-Lost_Ruby Time-Lost_Emerald Time-Lost_Sapphire Time-Lost_Diamond'}

    def test_every_page_of_base_types(self):
        """With a wrong one the site finds nothing or refuses the search, and nobody would know why. Armour has a page for each mix of attributes."""
        want = {page: c for c, pages in self.PAGES.items() for page in pages.split()}
        self.assertEqual(trade.CATEGORIES, want)
        for page in {BASES.get(n).page for n in BASES}:
            self.assertEqual(trade.category(page), want[re.split('_(?=str|dex|int)', page)[0]], page)


class Searches(unittest.TestCase):
    def gear(self, base, *mods):
        return Gear(BASES.get(base), mods)

    def finished(self, gear, *wants, **more):
        query, left = trade.finished(gear, [Want(m, level) for m, level in wants], **more)
        self.assertEqual(back(trade.address('Standard', query))[1], query)
        return query, left

    def similar(self, gear, *found, **more):
        """found: (Mod, item level of its tier, numbers ...); more: what else there is to say of the Item."""
        query, left = trade.similar(gear, Item(gear.base.name, 82, tuple(Found(m, level, tuple(values), True, '') for m, level, *values in found), **more))
        self.assertEqual(back(trade.address('Standard', query))[1], query)
        return query, left

    def why(self, search, *args):
        """What the player is told when there is no search."""
        with self.assertRaises(Cannot) as c:
            search(*args)
        return words.cannot(c.exception, True)

    def test_a_finished_ring(self):
        """Each modifier with the lowest numbers of its tier; where there are two on a line the site compares their middle."""
        ring = self.gear('Sapphire Ring', LIFE, FLAMES, FIRE, ODD)
        query, left = self.finished(ring, (LIFE, 60), (FLAMES, 60), (FIRE, 75), (ODD, 75))
        filters = [{'id': IS_LIFE, 'value': {'min': 60}}, {'id': 'explicit.stat_1573130764', 'value': {'min': 8.5}}, {'id': IS_FIRE, 'value': {'min': 41}}]
        self.assertEqual(query, {'status': {'option': 'securable'}, 'stats': [{'type': 'and', 'filters': filters}],
                                 'filters': {'type_filters': {'filters': {'category': {'option': 'accessory.ring'}, 'rarity': {'option': 'nonunique'}}},
                                             'misc_filters': {'filters': {'corrupted': {'option': 'false'}, 'mirrored': {'option': 'false'}}}}})
        self.assertEqual(left, [ODD])           # the site has no number for it, and the player has to be told
        self.assertEqual(asked(self.finished(ring, (LIFE, 45))[0]), {IS_LIFE: {'min': 40}})

    def test_what_no_item_can_have(self):
        """The site would find nothing, and the player would think that nobody sells it. Of each group there is one modifier on an item, so two of them are not added up either."""
        ring, prefixes = self.gear('Sapphire Ring', LIFE, FIRE), [made('prefix', f'Life {n}', '+(80-99) to maximum Life') for n in range(4)]
        for wants, told in (((), 'เลือก mod ที่ต้องการ'), (((LIFE, 60), (LIFE, 60)), 'อยู่กลุ่มเดียวกัน'), (((LIFE, 60), (FIRE, 75), (LIFE, 75)), 'อยู่กลุ่มเดียวกัน'), ([(m, 75) for m in prefixes], 'prefix ได้ไม่เกิน 3')):
            self.assertIn(told, self.why(trade.finished, ring, [Want(*w) for w in wants]))
        self.assertEqual(asked(self.finished(ring, *((m, 75) for m in prefixes[:3]))[0]), {IS_LIFE: {'min': 240}})          # these can be on one item

    def test_nothing_to_ask_for(self):
        """Without a filter the site would show every ring: there is no address for that."""
        ring, spilled = self.gear('Sapphire Ring', LIFE, ODD), made('prefix', 'Life', '+(80-99) to maximum Life', kind='liquid')
        for any_kind in False, True:
            query, left = trade.finished(ring, [Want(ODD, 75), Want(spilled, 75)], any_kind)
            self.assertEqual((trade.address('Standard', query), left), (None, [ODD, spilled]))
            for found in (), (Found(ODD, 75, (6.,), True, ''),), (Found(LIFE, 75, (413.,), False, ''),):
                query, left = trade.similar(ring, Item('Sapphire Ring', 82, found), any_kind)
                self.assertEqual((trade.address('Standard', query), left), (None, [f.mod for f in found]))
        self.assertEqual(back(trade.address('Standard', trade.base(ring, 82)))[1]['type'], 'Sapphire Ring')         # this asks for a name

    def test_a_finished_robe(self):
        """The site has one line for what two modifiers give, and counts 'reduced' below zero."""
        query, left = self.finished(self.gear('Vile Robe', SHIELD, HYBRID, LIGHT), (SHIELD, 60), (HYBRID, 75), (LIGHT, 60))
        self.assertEqual(asked(query), {IS_SHIELD: {'min': 68 + 33}, IS_LIFE: {'min': 33}, f'explicit.stat_{number("local_attribute_requirements_+%")}': {'max': -26}})
        self.assertEqual((left, query['filters']['type_filters']['filters']['category']), ([], {'option': 'armour.chest'}))

    def test_a_finished_weapon(self):
        """What works on a weapon itself is another line to the site than the same words on a ring. An alloy gives accuracy that works on the player, even on a weapon."""
        alloy = made('prefix', 'Alloy', '+(327-427) to Accuracy Rating\n(5-8)% increased Attack Speed', kind='perfect_essence', by='Mystic Alloy')
        bow = self.gear('Gemini Bow', SPEED, AIM, alloy)
        speed, aim, other = (f'explicit.stat_{number(s)}' for s in ('local_attack_speed_+%', 'local_accuracy_rating', 'accuracy_rating'))
        self.assertEqual(asked(self.finished(bow, (SPEED, 75), (AIM, 60))[0]), {speed: {'min': 17}, aim: {'min': 200}})
        self.assertEqual(asked(self.finished(bow, (alloy, 75))[0]), {other: {'min': 327}, speed: {'min': 5}})
        self.assertEqual(asked(self.finished(self.gear('Sapphire Ring', SPEED, AIM), (SPEED, 75), (AIM, 60))[0]), {f'explicit.stat_{number("attack_speed_+%")}': {'min': 17}, other: {'min': 200}})

    def test_a_modifier_with_a_price(self):
        """'... reduced Attack Speed' comes with it, but nobody wants it: an item that has less of it is no worse."""
        heavy = made('prefix', 'Heavy', '(170-189)% increased Physical Damage\n(8-6)% reduced Attack Speed', kind='desecrated')
        query, left = self.finished(self.gear('Gemini Bow', heavy), (heavy, 75))
        self.assertEqual((asked(query), left), ({'desecrated.stat_1509134228': {'min': 170}}, []))
        block = made('suffix', 'Block', '(30-40)% of Physical damage taken as Lightning damage while Blocking\nYou take +(8-15)% of damage from Blocked Hits while Blocking', kind='desecrated')
        shield = self.gear('Blazon Crest Shield', block)
        for query, left in self.finished(shield, (block, 75)), self.similar(shield, (block, 75, 35, 15)):           # one that takes less more is better
            self.assertEqual((asked(query).keys(), left), ({'desecrated.stat_321970274'}, []))

    def test_which_number_of_a_line(self):
        many = made('suffix', 'Many', '(10-15)% chance for Spell Skills to fire 2 additional Projectiles')
        fires = made('suffix', 'Fires', '2 to 6 Fire Thorns damage per 100 maximum Life', kind='desecrated')
        bolt = made('suffix', 'Bolt', 'Loads an additional bolt')
        bolts = made('suffix', 'Bolts', 'Loads 2 additional bolts')
        table = trade._table()['lines']
        self.assertEqual(asked(self.finished(self.gear('Gemini Bow', many), (many, 75))[0]), {f'explicit.stat_{table[many.text][0]}': {'min': 10}})
        self.assertEqual(asked(self.finished(self.gear('Vile Robe', fires), (fires, 75))[0]), {f'desecrated.stat_{table[fires.text][0]}': {'min': 4}})
        gun = self.gear('Alloy Crossbow', bolt, bolts)
        self.assertEqual(asked(self.finished(gun, (bolt, 75))[0]), {'explicit.stat_1967051901': None})          # no number: it only has to be there
        for two in ((bolts, 75), (bolt, 75)), ((bolt, 75), (bolts, 75)):
            self.assertEqual(len(asked(self.finished(gun, *two)[0])), 1)
        self.assertEqual(trade._compared('#% chance to deal # to # Fire Damage', [20, 5, 9]), 7)            # no line of the table is like this yet

    def test_what_the_site_calls_desecrated(self):
        """A modifier that only Desecration gives has that mark on every item. What is marked 'Crafted' cannot be asked for, and neither can what a Vaal Orb does."""
        dark = made('prefix', 'Dark', '(35-50)% increased Armour from Equipped Body Armour', kind='desecrated')
        others = [made('prefix', 'X', '+(80-99) to maximum Life', kind=kind, by=by) for kind, by in (('liquid', ''), ('bloodmark', ''), ('corrupted', ''), ('perfect_essence', 'Essence of the Breach'))]
        essence = made('prefix', 'Life', '+(100-119) to maximum Life', kind='essence', by='Greater Essence of the Body')
        for other in others:
            query, left = self.finished(self.gear('Lapis Amulet', dark, *others, essence), (dark, 75), (other, 75), (essence, 75))
            self.assertEqual((asked(query), left), ({f'desecrated.stat_{trade._table()["lines"][dark.text][0]}': {'min': 35}, IS_LIFE: {'min': 100}}, [other]))

    def test_the_same_line_in_two_ways(self):
        """Only the way that was chosen is asked for."""
        dodge = [made(side, side, f'+({low}-1) metres to Dodge Roll distance', kind=kind) for side, low, kind in (('suffix', .1, 'desecrated'), ('prefix', .3, 'soul'))]
        for m, want in zip(dodge, ({'desecrated.stat_258119672': {'min': .1}}, {'explicit.stat_258119672': {'min': .3}})):
            self.assertEqual(asked(self.finished(self.gear('Rawhide Boots', *dodge), (m, 75))[0]), want)

    def test_nothing_the_site_does_not_have(self):
        """It would refuse the whole search."""
        both = [made('suffix', kind, '+(7-10) to all Attributes', kind=kind) for kind in ('normal', 'desecrated')]
        query, left = self.finished(self.gear('Gemini Bow', *both), *((m, 75) for m in both))
        self.assertEqual((asked(query), left), ({f'explicit.stat_{number("base_all_attributes")}': {'min': 7}}, both[1:]))

    def test_what_an_essence_gives_a_piece_of_armour(self):
        """poe2db.tw names all three defences for each of them."""
        essence = made('prefix', 'DefencesPercent', '(56-67)% increased Armour, Evasion and Energy Shield', kind='essence', by='Essence of Enhancement')
        for mods in (HYBRID, SHIELD, essence), (essence, HYBRID, SHIELD):
            self.assertEqual(asked(self.finished(self.gear('Vile Robe', *mods), (essence, 75))[0]), {IS_SHIELD: {'min': 56}})
        evade = made('prefix', 'DefencesPercent', '(80-91)% increased Evasion Rating')
        self.assertEqual(asked(self.finished(self.gear('Rawhide Boots', evade, essence), (essence, 75))[0]), {f'explicit.stat_{number("local_evasion_rating_+%")}': {'min': 56}})

    def test_the_mark_of_the_essence_of_the_abyss(self):
        """The game says that an item bears it, poe2db.tw only names it."""
        mark = made('prefix', 'EssenceAbyss', 'Mark of the Abyssal Lord', kind='perfect_essence', by='Essence of the Abyss')
        self.assertEqual(asked(self.finished(self.gear('Sapphire Ring', mark), (mark, 75))[0]), {'explicit.stat_335885735': None})

    def test_a_line_without_a_number_beside_one_that_has_one(self):
        half = made('prefix', 'Half', 'minion area of effect +% [3,6]\nMinions have (4-8)% increased maximum Life', kind='desecrated')
        query, left = self.finished(self.gear('Ruby', half), (half, 75))
        self.assertEqual((asked(query), left), ({f'desecrated.stat_{number("minion_maximum_life_+%")}': {'min': 4}}, []))

    def test_text_over_two_lines(self):
        both = made('suffix', 'Focus', '(25-35)% chance when collecting an Elemental Infusion to gain an\nadditional Elemental Infusion of the same type', kind='desecrated')
        self.assertEqual(asked(self.finished(self.gear('Vile Robe', both), (both, 75))[0]), {f'desecrated.stat_{number("additional_infusion_gain_chance_%")}': {'min': 25}})
        later = made('suffix', 'Later', 'Something happens\nafter (3-4) seconds')
        with mock.patch.object(trade, '_table', lambda: {'lines': {}, 'where': {}, 'mods': {later.text: ['5']}, 'lacks': {}}):
            self.assertEqual(asked(self.finished(self.gear('Vile Robe', later), (later, 75))[0]), {'explicit.stat_5': {'min': 3}})

    def test_a_choice_instead_of_a_number(self):
        large = made('prefix', 'Radius', 'Upgrades Radius to Large\n25% reduced Effect of Small Passive Skills in Radius')
        small = made('suffix', 'Small', 'Small Passive Skills in Radius also grant (2-3)% increased Fire Damage')
        self.assertEqual(asked(self.finished(self.gear('Time-Lost Ruby', large, small), (large, 75), (small, 75))[0]),
                         {'explicit.stat_3891355829|2': None, f'explicit.stat_{number("fire_damage_+%", "local_jewel_mod_stats_added_to_small_passives")}': {'min': 2}})

    def test_small_or_notable(self):
        """For two modifiers of Time-Lost jewels the site knows both beginnings, and only one of them can come by Desecration."""
        for what, n in ('Life', 160888068), ('Mana', 2589572664):
            notable, small = (made('prefix', 'X', f'{size} Passive Skills in Radius also grant 1% increased maximum {what}', kind='desecrated') for size in ('Notable', 'Small'))
            jewel = self.gear('Time-Lost Ruby', notable, small)
            query, left = self.finished(jewel, (notable, 75))
            self.assertEqual((asked(query), left), ({f'desecrated.stat_{n}': {'min': 1}}, []))
            self.assertEqual(trade.finished(jewel, [Want(small, 75)])[1], [small])

    def test_whatever_kind_it_is(self):
        """One group, as more of them are refused to somebody who is not logged in: as many of its filters have to fit as there are modifiers. Only what the site has is in it."""
        everywhere = made('suffix', 'All', '+(7-10) to all Attributes')
        ring = self.gear('Gemini Bow', LIFE, everywhere, ODD)
        query, left = self.finished(ring, (LIFE, 60), (everywhere, 75), (ODD, 75), any_kind=True)
        life, all_ = number('base_maximum_life'), number('base_all_attributes')
        filters = [{'id': f'{kind}.stat_{n}', 'value': {'min': low}} for n, low, kinds in ((life, 60, ('explicit', 'fractured', 'desecrated')), (all_, 7, ('explicit', 'fractured'))) for kind in kinds]
        self.assertEqual(query['stats'], [{'type': 'count', 'value': {'min': 2}, 'filters': filters}])
        self.assertEqual(left, [ODD])
        dark = made('prefix', 'Dark', '(35-50)% increased Armour from Equipped Body Armour', kind='desecrated')
        kinds = [f['id'].split('.')[0] for f in self.finished(self.gear('Lapis Amulet', dark), (dark, 75), any_kind=True)[0]['stats'][0]['filters']]
        self.assertEqual(kinds, ['desecrated', 'explicit'])
        group, = self.finished(self.gear('Sapphire Ring', *RARE), (RARE[0], 60), (RARE[1], 75), any_kind=True)[0]['stats']           # two with one line: the site adds up those of one kind
        self.assertEqual((group['value'], [f['value'] for f in group['filters']]), ({'min': 1}, [{'min': 26}] * len(group['filters'])))

    def test_a_white_base(self):
        query = trade.base(self.gear('Vile Robe'), 82)
        self.assertEqual(query, {'type': 'Vile Robe', 'status': {'option': 'securable'}, 'stats': [{'type': 'and', 'filters': []}],
                                 'filters': {'type_filters': {'filters': {'rarity': {'option': 'normal'}, 'ilvl': {'min': 82}}}, 'misc_filters': {'filters': {'corrupted': {'option': 'false'}}}}})

    # items that were read

    def test_like_this_one(self):
        """Nine tenths of each number, and whole numbers stay whole, so that the item itself is always among those that are found."""
        ring = self.gear('Sapphire Ring', LIFE, FLAMES, FIRE, *RARE, LIGHT, ODD)
        regen = made('suffix', 'Regen', '(3.1-6) Life Regeneration per second')
        skills = made('suffix', 'Skills', '+(2-3) to Level of all Skills')
        query, left = self.similar(ring, (LIFE, 75, 91), (FLAMES, 60, 5, 12), (FIRE, 60, 37), (LIGHT, 60, 27), (regen, 75, 3.4), (skills, 75, 3), (ODD, 75, 6))
        lines = trade._table()['lines']
        self.assertEqual(asked(query), {IS_LIFE: {'min': 82}, 'explicit.stat_1573130764': {'min': 7.65}, IS_FIRE: {'min': 34}, f'explicit.stat_{lines[LIGHT.text][0][1:]}': {'max': -25},
                                        f'explicit.stat_{lines[regen.text][0]}': {'min': 3.06}, f'explicit.stat_{number("all_skill_gem_level_+")}': {'min': 3}})
        self.assertEqual(left, [ODD])
        self.assertEqual(query['filters']['type_filters']['filters'], {'category': {'option': 'accessory.ring'}, 'rarity': {'option': 'nonunique'}})

    def test_an_item_of_another_base_type(self):
        """The player has read a ring and then chosen a bow: nobody has asked for a bow with the modifiers of a ring, and on a bow the same words have other numbers."""
        read = Item('Sapphire Ring', 82, (Found(AIM, 60, (250.,), True, ''),))
        self.assertEqual(asked(trade.similar(self.gear('Sapphire Ring', AIM), read)[0]), {f'explicit.stat_{number("accuracy_rating")}': {'min': 225}})
        for base, item in ('Gemini Bow', read), ('Ruby Ring', read), ('Gemini Bow', Item('')), ('Gemini Bow', None):
            self.assertEqual(self.why(trade.similar, self.gear(base, AIM), item), trade.NO_ITEM)

    def test_the_item_itself_always_fits(self):
        for v in (*range(-30, 200), *(n / 10 for n in range(1, 300, 7)), .05, 8.25):
            low = trade._least(v, trade.MARGIN)
            self.assertTrue(v - abs(v) * .1 - .0051 <= low <= v and (low == int(low) or v != int(v)), (v, low))

    def test_two_modifiers_with_the_same_line(self):
        query, _ = self.similar(self.gear('Sapphire Ring', *RARE), (RARE[0], 60, 14), (RARE[1], 75, 17))
        self.assertEqual(asked(query), {IS_RARE: {'min': 28}})            # nine tenths of 31

    def test_what_happened_to_the_item(self):
        ring = self.gear('Sapphire Ring', LIFE)
        for state, want in (('', {'corrupted': 'false', 'mirrored': 'false'}), ('corrupted', {'corrupted': 'true', 'mirrored': 'false'}), ('mirrored', {'corrupted': 'false'})):
            query, _ = self.similar(ring, (LIFE, 75, 91), state=state)
            self.assertEqual({k: v['option'] for k, v in query['filters']['misc_filters']['filters'].items()}, want, state)

    def test_thai_lines_have_other_numbers(self):
        """'เพิ่มเติม 1 ลูก' is 'an additional Projectile' in English; numbers and lines can also stand in another order."""
        one = made('suffix', 'One', 'Bow Attacks have +(25-50)% Surpassing chance to fire an additional Projectile', thai=['การโจมตีด้วยธนู มีโอกาสยิงโพรเจกไทล์ เพิ่มเติม 1 ลูก +(25-50)% โดยไม่จำกัดโอกาสสูงสุด'])
        many = made('suffix', 'Many', '(10-15)% chance for Spell Skills to fire 2 additional Projectiles', '(5-9)% chance for Spell Skills to fire 2 additional Projectiles',
                    thai=['สกิลเวท มีโอกาสยิงโพรเจกไทล์ เพิ่มเติม 2 ลูก (10-15)%', 'สกิลเวท มีโอกาสยิงโพรเจกไทล์ เพิ่มเติม 2 ลูก (5-9)%'])
        turned = made('prefix', 'Turned', '(40-49)% increased Energy Shield\n+(30-39) to maximum Life', thai=['พลังชีวิตสูงสุด +(30-39)\nเพิ่มโล่พลังงาน (40-49)%'])
        table = trade._table()['lines']
        gear = self.gear('Vile Robe', one, many, turned)
        query, left = self.similar(gear, (one, 75, 1, 40), (many, 60, 2, 8), (turned, 75, 31, 48), thai=True)
        self.assertEqual((asked(query), left), ({f'explicit.stat_{table[one.text][0]}': {'min': 36}, f'explicit.stat_{table[many.text][0]}': {'min': 8}, IS_SHIELD: {'min': 44}, IS_LIFE: {'min': 28}}, []))
        query, left = self.similar(gear, (one, 75, 40), (many, 60, 8, 2), (turned, 75, 48, 31))           # the same in English
        self.assertEqual((asked(query)[IS_LIFE], asked(query)[f'explicit.stat_{table[many.text][0]}'], left), ({'min': 28}, {'min': 8}, []))
        twice = made('suffix', 'Twice', '2% chance to do it 2 times', '1% chance to do it 2 times', thai=['ทำ 2 ครั้ง 2%', 'ทำ 2 ครั้ง 1%'])
        self.assertEqual(trade._numbers(Found(twice, 60, (2., 1.), True, ''), True), [1, 2])            # of its own tier: in the better one both are the same

    def test_numbers_that_cannot_be_told(self):
        """Badly read, or another number in Thai than in English: better left out than guessed."""
        strange = LIFE._replace(tiers=tuple(t._replace(thai='พลังชีวิตสูงสุด +1') for t in LIFE.tiers))
        query, left = self.similar(self.gear('Sapphire Ring', LIFE, FLAMES, FIRE), (LIFE, 75, 90, 1), (FLAMES, 60, 5), (strange, 75, 1), (FIRE, 60, 37), thai=True)            # one number too many, one too few
        self.assertEqual((asked(query), left), ({IS_FIRE: {'min': 34}}, [LIFE, FLAMES, strange]))

    def test_a_number_that_its_tier_cannot_have(self):
        """A life of 413 is one of 41 or 113 that was read wrong, and nobody sells a ring with 372 or more: it is left out, and the player is told."""
        ring, flames = self.gear('Sapphire Ring', LIFE, FLAMES, FIRE), 'explicit.stat_1573130764'
        for life, low, high, there, left in (80, 5, 14, {IS_LIFE, flames}, []), (99, 8, 12, {IS_LIFE, flames}, []), (413, 5, 12, {flames}, [LIFE]), (79, 5, 15, set(), [LIFE, FLAMES]), (100, 4, 12, set(), [LIFE, FLAMES]):
            query, out = self.similar(ring, (LIFE, 75, life), (FLAMES, 60, low, high), (FIRE, 60, 37))
            self.assertEqual((asked(query).keys(), out), (there | {IS_FIRE}, left), (life, low, high))
        shots = made('suffix', 'One', 'Bow Attacks have +(25-50)% Surpassing chance to fire an additional Projectile', thai=['การโจมตีด้วยธนู มีโอกาสยิงโพรเจกไทล์ เพิ่มเติม 1 ลูก +(25-50)% โดยไม่จำกัดโอกาสสูงสุด'])
        for chance, left in (40, []), (200, [shots]):           # in Thai it is the second number that counts
            self.assertEqual(self.similar(self.gear('Gemini Bow', shots, SPEED), (shots, 75, 1, chance), (SPEED, 75, 18), thai=True)[1], left)

    def test_from_what_the_game_copies(self):
        """The same ring in both languages is the same search."""
        thai = {LIFE.text: 'พลังชีวิตสูงสุด +(80-99)', FIRE.text: 'ค่าต้านทาน ไฟ +(41-45)%'}
        mods = tuple(m._replace(thai=pattern(thai[m.text]), tiers=(m.tiers[0]._replace(thai=thai[m.text]),)) for m in (LIFE, FIRE))
        gear, names = self.gear('Sapphire Ring', *mods), Names()
        head = 'Item Class: Rings\nRarity: Rare\nDoom Grip\nSapphire Ring\n--------\n{}: Level 64\n--------\nItem Level: 82\n--------\n'
        urls = []
        for asks, lines in ('Requires', '+91 to maximum Life\n+44% to Fire Resistance'), ('ต้องการ', 'พลังชีวิตสูงสุด +91\nค่าต้านทาน ไฟ +44%'):
            it = from_text(head.format(asks) + lines, names, BASES, lambda name, thai=False: gear)
            query, left = trade.similar(gear, it)
            self.assertEqual((asked(query), left), ({IS_LIFE: {'min': 82}, IS_FIRE: {'min': 40}}, []))
            urls.append(trade.address('Standard', query))
        self.assertEqual(*urls)


def export(text, *stats, tags=(('ring', 1), ('default', 0)), domain='item', generation='prefix'):
    """A modifier in the form of the game's data. stats: (name, min, max)."""
    return {'domain': domain, 'generation_type': generation, 'text': text, 'stats': [{'id': i, 'min': a, 'max': b} for i, a, b in stats], 'spawn_weights': [{'tag': t, 'weight': w} for t, w in tags]}


class Tool(unittest.TestCase):
    """tools/make_stats.py with an export and a list of the site's numbers that are made up here."""
    ITEMS = {str(n): {'name': name, 'release_state': 'released', 'tags': tags} for n, (name, tags) in enumerate({
        'Sapphire Ring': ['ring', 'default'], 'Gemini Bow': ['bow', 'weapon', 'default'], 'Withered Wand': ['wand', 'weapon', 'default'], 'Vile Robe': ['int_armour', 'armour', 'default'],
        'Rawhide Boots': ['dex_armour', 'armour', 'default'], 'Time-Lost Ruby': ['str_radius_jewel', 'radius_jewel', 'default']}.items())}
    ITEMS['old'] = {'name': 'Gemini Bow', 'release_state': 'unreleased', 'tags': ['ring', 'default']}

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('make_stats', TOOL)
        cls.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool)

    def make(self, known, groups=None, **mods):
        """known: [names of the stats of a line the site has]. The table and the lines without a number."""
        site = {trade.number(names.split()): {'explicit'} for names in known}
        return self.tool.make(mods, self.ITEMS, site, self.tool.PARTNERS if groups is None else groups)

    def lines(self, known, **mods):
        table, missing = self.make(known, **mods)
        self.assertEqual(missing, {})
        return table['lines']

    def test_the_list_of_the_site(self):
        self.assertEqual(self.tool.on_site("x = new Map('4jdb7 6fh85 zz1'.split(' '))"),
                         {int('4jdb', 36): {'explicit', 'fractured', 'desecrated'}, int('6fh8', 36): {'explicit', 'desecrated'}, 35 * 37: {'explicit'}})

    def test_one_line_or_more(self):
        two = export('Adds (1-2) to (3\u20144) Cold\n5% increased  B', ('low', 1, 2), ('high', 3, 4), ('b', 5, 5))
        got = self.lines(['a', 'b', 'low high', 'low'], One=export('+(5-8) to [Strength|Strength]', ('a', 5, 8)), Two=two)
        self.assertEqual(got, {'+# to Strength': [number('a')], 'Adds # to # Cold': [number('low', 'high')], '#% increased B': [number('b')]})

    def test_a_partner_that_no_modifier_has(self):
        """Without the game's descriptions only those that are known are found; with them every one."""
        heavy = export('(40-49)% increased Physical Damage', ('local_physical_damage_+%', 40, 49))
        self.assertEqual(self.lines(['local_physical_damage_+% local_weapon_no_physical_damage'], Heavy=heavy), {'#% increased Physical Damage': ['1509134228']})
        bolt = export('Loads an additional bolt', ('base_number_of_crossbow_bolts', 1, 1))
        self.assertEqual(self.lines(['base_number_of_crossbow_bolts quality_display_base_number_of_crossbow_bolts_is_gem'], Bolt=bolt), {'Loads an additional bolt': ['1967051901']})
        new = {'New': export('(1-2)% New', ('new', 1, 2))}
        self.assertEqual(self.make(['new none'], **new)[1], {'#% New': 'New'})
        table, missing = self.make(['new none'], {'new': ('new', 'none'), 'none': ('new', 'none')}, **new)
        self.assertEqual((table['lines'], missing), ({'#% New': [number('new', 'none')]}, {}))
        three = export('1% A\n2% B', ('a', 1, 1), ('b', 2, 2), ('c', 3, 3))
        self.assertEqual(self.make(['a none', 'b', 'c'], {'a': ('a', 'none')}, X=three)[1], {'#% A\n#% B': 'X'})          # b does not belong to a, so the second line may be b as well as c

    def test_a_stat_without_a_line(self):
        self.assertEqual(self.lines(['life'], X=export('(4-8)% more Life', ('area', 3, 6), ('life', 4, 8))), {'#% more Life': [number('life')]})
        self.assertEqual(self.lines(['a', 'never'], X=export('(4-8)% A', ('a', 4, 8), ('never', 0, 0)))['#% A'], [number('a')])
        self.assertEqual(self.make(['a', 'b'], X=export('(4-8)% A or B', ('a', 4, 8), ('b', 1, 2)))[1], {'#% A or B': 'X'})          # either could be meant: no guess

    def test_one_text_over_two_lines(self):
        table, _ = self.make(['a'], X=export('(4-8)% chance to\n do both', ('a', 4, 8)))
        self.assertEqual((table['lines'], table['mods']), ({}, {'#% chance to\ndo both': [number('a')]}))
        self.assertEqual(self.make(['b'], X=export('1% A\n2% B', ('a', 1, 1), ('b', 2, 2)))[1], {'#% A\n#% B': 'X'})          # the number of the second line is not one for both

    def test_less_is_below_zero(self):
        got = self.lines(['a', 'b', 'c', 'd'], A=export('(20-15)% reduced A', ('a', -20, -15)), B=export('10% reduced B', ('b', 10, 10)),
                         C=export('(20-15)% reduced Flask Charges used', ('c', -20, -15)), D=export('5% faster D', ('d', -5, -5)))
        self.assertEqual(got, {'#% reduced A': ['-' + number('a')], '#% reduced B': [number('b')], '#% reduced Flask Charges used': [number('c')], '#% faster D': [number('d')]})

    def test_the_price_of_a_modifier(self):
        """What others give as something good is not asked for where it is the price; a hybrid of two good things stays as it is."""
        more, both = export('(5-8)% increased Speed', ('speed', 5, 8)), export('5% A\n(20-15)% reduced Need', ('a', 5, 5), ('need', -20, -15))
        heavy = export('9% A\n(8-6)% reduced Speed', ('a', 9, 9), ('speed', -8, -6))
        self.assertEqual(self.make(['a', 'speed', 'need'], More=more, Heavy=heavy, Both=both)[0]['mods'], {'#% A\n#% reduced Speed': [number('a'), '']})
        self.assertEqual(self.make(['a', 'speed'], Heavy=heavy)[0]['mods'], {})
        block = export('5% A\nYou take +(8-15)% of damage from Blocked Hits while Blocking', ('a', 5, 5), ('more', 8, 15))            # no word in this one says so
        self.assertEqual(self.make(['a', 'more'], Block=block)[0]['mods'], {'#% A\nYou take +#% of damage from Blocked Hits while Blocking': [number('a'), '']})

    def test_the_same_words_for_two_things(self):
        """What works on the item itself belongs to the kinds of item it comes on, the other one to all the rest."""
        weapon, armour, ring, wand, robe = ((('bow', 1), ('default', 0)), (('armour', 1), ('default', 0)), (('ring', 1), ('default', 0)), (('wand', 1), ('default', 0)), (('int_armour', 1), ('default', 0)))
        mods = {'Local': export('5% Speed', ('local_speed', 5, 5), tags=weapon), 'Global': export('4% Speed', ('speed', 4, 4), tags=ring),
                'Robe': export('5% Shield', ('local_shield', 5, 5), tags=armour), 'Ring': export('4% Shield', ('shield', 4, 4), tags=ring),
                'Wand': export('5% Spells', ('wand_spells', 5, 5), tags=wand), 'Cloth': export('4% Spells', ('robe_spells', 4, 4), tags=robe)}
        table, _ = self.make(['local_speed', 'speed', 'local_shield', 'shield', 'wand_spells', 'robe_spells'], **mods)
        self.assertEqual(table['lines']['#% Speed'], sorted([number('local_speed'), number('speed')]))
        self.assertEqual(table['where'], {number('local_speed'): 'weapon.bow', number('local_shield'): 'armour', number('wand_spells'): 'weapon.wand', number('robe_spells'): 'armour.chest'})
        both = {'All': export('5% Speed', ('local_speed', 5, 5), tags=(('weapon', 1),)), 'Wands': export('4% Speed', ('wand_speed', 4, 4), tags=wand)}
        self.assertEqual(self.make(['local_speed', 'wand_speed'], **both)[0]['where'], {})           # on a wand it could be either

    def test_a_modifier_that_goes_against_the_rule(self):
        """An alloy that gives a weapon what elsewhere works on the player: then the whole modifier has numbers of its own."""
        bow, ring = ((('bow', 1), ('default', 0)), (('ring', 1), ('default', 0)))
        mods = {'Aim': export('5 Aim', ('local_aim', 5, 5), tags=bow), 'Ring': export('5 Aim', ('aim', 5, 5), tags=ring), 'Speed': export('5% Speed', ('local_speed', 5, 5), tags=bow),
                'Fast': export('5% Speed', ('speed', 5, 5), tags=ring), 'Fine': export('6 Aim\n6% Speed', ('local_aim', 6, 6), ('local_speed', 6, 6), tags=bow)}
        known = ['local_aim', 'aim', 'local_speed', 'speed']
        self.assertEqual(self.make(known, **mods)[0]['mods'], {})
        mods['Fine'] = export('6 Aim\n6% Speed', ('aim', 6, 6), ('local_speed', 6, 6), tags=())
        self.assertEqual(self.make(known, **mods)[0]['mods'], {'# Aim\n#% Speed': [number('aim'), number('local_speed')]})
        mods['Same'] = export('7 Aim\n7% Speed', ('local_aim', 7, 7), ('local_speed', 7, 7), tags=bow)
        self.assertEqual(self.make(known, **mods)[0]['mods'], {})           # and when an ordinary one says the same, that one is meant

    def test_time_lost_jewels(self):
        """How their lines begin is not in the export."""
        jewel = (('str_radius_jewel', 1), ('default', 0))
        small, notable = ('local_jewel_mod_stats_added_to_small_passives', 'local_jewel_mod_stats_added_to_notable_passives')
        got = self.lines([f'a {small}', 'a', f'b {notable}', 'c', 'local_jewel_display_radius_change'], A=export('(2-3)% A', ('a', 2, 3), tags=jewel), Plain=export('(5-9)% A', ('a', 5, 9)),
                         B=export('1% B', ('b', 1, 1), tags=jewel), C=export('1% C', ('c', 1, 1), tags=jewel),
                         Size=export('Upgrades Radius to Large', ('radius', 300, 300), ('local_jewel_display_radius_change', 2, 2), tags=jewel))
        self.assertEqual(got, {'Small Passive Skills in Radius also grant #% A': [number('a', small)], '#% A': [number('a')], '#% C': [number('c')],
                               'Notable Passive Skills in Radius also grant #% B': [number('b', notable)], 'Upgrades Radius to Large': ['3891355829|2']})

    def test_small_or_notable(self):
        """When the site has a number for both, the right one is there in the kind of the modifier. When both are, there is no guess."""
        jewel, both = (('str_radius_jewel', 1), ('default', 0)), [trade.number(['a', f'local_jewel_mod_stats_added_to_{size}_passives']) for size in ('small', 'notable')]
        once, twice = {'explicit'}, {'explicit', 'desecrated'}
        for domain, kinds, want in ('desecrated', (once, twice), both[1]), ('desecrated', (twice, once), both[0]), ('misc', (once, {'fractured'}), both[0]), ('desecrated', (twice, twice), None), ('misc', (once, once), None):
            table, missing = self.tool.make({'A': export('(2-3)% A', ('a', 2, 3), tags=jewel, domain=domain)}, self.ITEMS, dict(zip(both, kinds)), {})
            self.assertEqual((list(table['lines'].values()), missing), ([[str(want)]], {}) if want else ([], {'#% A': 'A'}), (domain, kinds))

    def test_a_number_the_site_has_in_another_kind(self):
        site = {trade.number(['a']): {'explicit'}, trade.number(['b']): {'explicit', 'desecrated'}}
        table, missing = self.tool.make({k: export(f'1% {k}', (k.lower(), 1, 1), domain='desecrated') for k in 'AB'}, self.ITEMS, site, {})
        self.assertEqual((table['lines'], missing), ({'#% B': [number('b')]}, {'#% A': 'A'}))

    def test_what_is_not_for_our_base_types(self):
        one = '1% A', ('a', 1, 1)
        table, missing = self.make(['a'], HandWrapsX=export(*one), MapX=export(*one), Unique=export(*one, generation='unique'), Monster=export(*one, domain='monster'), Silent=export(None, ('a', 1, 1)),
                                   Foreign=export('1% B', ('b', 1, 1), tags=(('map', 1), ('default', 0))), Never=export('1% D', ('d', 1, 1), tags=(('default', 0), ('ring', 1))), Ours=export('1% C', ('c', 1, 1)))
        self.assertEqual((table['lines'], missing), ({}, {'#% C': 'Ours'}))

    def test_words_that_poe2db_writes_otherwise(self):
        got = self.lines(['chain'], Chain=export('Attacks Chain an additional time', ('chain', 1, 1)))
        self.assertEqual(got, {'Attacks Chain an additional time': [number('chain')], 'Attacks Chain # additional times': [number('chain')]})
        got = self.lines(['mark'], Mark=export('Bears the [MarkofAbyssalLord|Mark of the Abyssal Lord]', ('mark', 1, 1)))
        self.assertEqual(got, {'Bears the Mark of the Abyssal Lord': [number('mark')], 'Mark of the Abyssal Lord': [number('mark')]})

    def test_kinds_the_site_does_not_have(self):
        site = {trade.number(['a']): {'explicit', 'fractured', 'desecrated'}, trade.number(['b']): {'explicit', 'desecrated'}, trade.number(['c']): {'explicit'}}
        table, _ = self.tool.make({k: export(f'1% {k}', (k.lower(), 1, 1)) for k in 'ABC'}, self.ITEMS, site, {})
        self.assertEqual(table['lacks'], {'fractured': sorted([number('b'), number('c')], key=int), 'desecrated': [number('c')]})


if __name__ == '__main__':
    unittest.main()
