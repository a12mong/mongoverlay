"""What the two sites say about modifiers, and how it is put together. The pages are made up here in the form of the real ones."""
import json
import time
import unittest
from unittest import mock

from . import helper
from mongpoe2assist.core.prices import SiteError
from mongpoe2assist.craft import mods, sources
from mongpoe2assist.craft.mods import Base, Bases

RING = Base('Sapphire Ring', 'Rings', 12, (), (), (3, 3))


def row(level, text, weight, group='Cold', affix='2', **more):
    return {'Name': 'of Tests', 'Level': str(level), 'ModGenerationTypeID': affix, 'ModFamilyList': [group], 'DropChance': weight, 'str': text, 'spawn_no': ['ring', 'default'], **more}


def page(*normal, **other):
    return ('<html><script>$(function(){ new ModsView(' + json.dumps({'baseitem': {}, 'normal': normal, **other}) + '); });</script></html>').encode()


COLD = [row(60, '<span class="mod-value">+(31<span class="ndash">\u2014</span>35)</span>% to <span>Cold Resistance</span>', '1000'), row(82, '+(41\u201445)% to Cold Resistance', 1)]
LIGHT = row(30, '(18\u201422)% increased Mana Regeneration Rate<br>15% increased Light Radius', '500', 'Light')
ESSENCE = row(46, '+(100\u2014119) to maximum Life', 0, 'Life', '1', Name='<a href="x"><img alt="y"/>Greater Essence of the Body</a>')
COE = 'poecd=' + json.dumps({
    'bitems': {'seq': [{'name_bitem': 'Sapphire Ring', 'id_base': '1'}]},
    'modifiers': {'seq': [{'id_modifier': '7', 'modgroups': '["Cold"]', 'affix': 'suffix', 'id_mgroup': '1', 'name_modifier': '+#% to Cold Resistance'},
                          {'id_modifier': '8', 'modgroups': '["Light"]', 'affix': 'suffix', 'id_mgroup': '1', 'name_modifier': '#% increased Light Radius, #% increased Mana Regeneration Rate'},
                          {'id_modifier': '9', 'modgroups': '["Dark"]', 'affix': 'suffix', 'id_mgroup': '10', 'name_modifier': 'desecrated'}]},
    'basemods': {'1': ['7', '8', '9']},
    'tiers': {'7': {'1': [{'ilvl': '60', 'weighting': '1000'}, {'ilvl': '82', 'weighting': '250'}]}, '8': {'1': [{'ilvl': '30', 'weighting': '700'}]}, '9': {'1': []}}})
ORBS = ('<div><a href="Chaos_Orb">Chaos Orb</a><div><div class="property">Stack Size: 1 / 20</div><div>Removes</div></div></div>'
        '<div><a href="P"><img/>Perfect Chaos Orb</a><div><div class="property">Stack Size: 1 / 20</div><div class="property"><a>Minimum Modifier Level</a>: <span>50</span></div></div></div>').encode()


def library(answer):
    """A Library whose sites answer with answer(path); .asked: what was asked for."""
    asked = []

    def site(host):
        s = helper.Site(lambda path, etag: (asked.append((host, path, etag)), answer(path))[1], host)
        return s
    lib = sources.Library(site)
    lib.asked = asked
    return lib


def both(path):
    return ORBS if path.endswith(sources.ORBS) else COE.encode() if path == sources.COE_DATA else page(*COLD, LIGHT, essence=[ESSENCE])


class Pages(unittest.TestCase):
    def setUp(self):
        helper.empty()
        self.gap = mock.patch.object(sources, 'GAP', 0)
        self.gap.start()
        self.addCleanup(self.gap.stop)

    def test_a_page(self):
        rows = sources.parse_page(page(*COLD, LIGHT, essence=[ESSENCE]).decode())
        self.assertEqual(rows[0], sources.Row('normal', 'suffix', ('Cold',), 60, 1000, '+(31-35)% to Cold Resistance', '', ('ring', 'default')))
        self.assertEqual(rows[1].weight, 0)             # 1 means that nobody knows
        self.assertEqual(rows[2].text, '(18-22)% increased Mana Regeneration Rate\n15% increased Light Radius')
        self.assertEqual((rows[3].kind, rows[3].affix, rows[3].by), ('essence', 'prefix', 'Greater Essence of the Body'))
        with self.assertRaises(SiteError):
            sources.parse_page('<html>Just a moment...</html>')

    def test_the_least_level_of_what_an_orb_adds(self):
        self.assertEqual(library(both).orbs(), {'Perfect Chaos Orb': 50})

    def test_asked_once_a_week(self):
        lib = library(both)
        lib.page('Rings')
        self.assertEqual(lib.asked, [('poe2db.tw', '/us/Rings', '')])
        again = library(both)
        self.assertEqual(again.page('Rings'), lib.page('Rings'))
        self.assertEqual(again.asked, [])
        with mock.patch.object(time, 'time', lambda now=time.time(): now + 8 * 86400):
            again.page('Rings')
        self.assertEqual(len(again.asked), 1)
        again.page('Rings', fresh=True)
        self.assertEqual(len(again.asked), 2)

    def test_nothing_new(self):
        """The mark of a packed file is sent back without what the server adds to it."""
        lib = library(lambda path: (200, '"abc-gzip"', COE.encode()))
        first = lib.coe()
        lib.sites = lambda host: helper.Site(lambda path, etag: (lib.asked.append(etag), (304, '', b''))[1])
        self.assertEqual((lib.coe(True), lib.asked[-1]), (first, '"abc"'))

    def test_a_site_that_does_not_answer(self):
        for answer in (OSError('no way'), (503, '', b''), (200, '', b'<html>sorry</html>')):
            helper.empty()
            lib = library(lambda path: answer)
            with self.assertRaises(OSError):
                lib.page('Rings')
            lib = library(both)
            old = lib.page('Rings')
            lib.sites = lambda host: helper.Site(lambda path, etag: answer)
            self.assertEqual((lib.page('Rings', fresh=True), lib.stale), (old, {'Rings.en'}))           # last week's is better than nothing

    def test_a_kind_of_item_without_a_page(self):
        for answer, want in ((404, '', b''), True), ((200, '', b'<html>an article</html>'), True), ((503, '', b''), False):
            with self.assertRaises(SiteError) as e:
                library(lambda path: answer).page('Hats')
            self.assertEqual(isinstance(e.exception, sources.NoPage), want, answer)

    def test_a_damaged_file(self):
        helper.paths.save(helper.paths.data('craft', 'Rings.en.json'), b'{"version": 1, "da')
        self.assertEqual(len(library(both).page('Rings')), 4)

    def test_no_name_of_the_player_goes_out(self):
        self.assertNotIn('@', helper.prices.AGENT)


class Together(unittest.TestCase):
    setUp = Pages.setUp

    def gear(self, answer=both, base=RING, **more):
        return mods.gather(library(answer), base, **more)

    def test_weights_side_by_side(self):
        g = self.gear()
        cold = next(m for m in g.mods if m.text == '+#% to Cold Resistance')
        self.assertEqual([(t.level, t.weights, t.ranges) for t in cold.tiers], [(82, (0, 250), ((41, 45),)), (60, (1000, 1000), ((31, 35),))])
        self.assertEqual((cold.number(82), cold.number(60)), ('T1', 'T2'))
        self.assertEqual([(m.text, t.weights) for m, t in g.disputed], [('#% increased Mana Regeneration Rate\n#% increased Light Radius', (500, 700))])
        self.assertEqual([(m.text, t.level) for m, t in g.lonely], [('+#% to Cold Resistance', 82)])
        self.assertEqual([mods.weight(cold, cold.tiers[0], site) for site in (0, 1)], [250, 250])           # what one does not know the other tells

    def test_only_one_site(self):
        def answer(path):
            return OSError('no way') if path == sources.COE_DATA else both(path)
        g = self.gear(answer)
        self.assertTrue(g.missing)
        cold = next(m for m in g.mods if m.text == '+#% to Cold Resistance')
        self.assertEqual(mods.weight(cold, cold.tiers[0], 0), 1000)         # nobody knows: like the other tiers of it
        helper.empty()
        with self.assertRaises(OSError):
            self.gear(lambda path: OSError('no way') if path != sources.COE_DATA else both(path))

    def test_what_cannot_be_on_a_base(self):
        fire = row(5, '+1 to Level of all Fire Spell Skills', 100, 'Gems', spawn_no=['no_fire_spell_mods', 'wand', 'default'])
        answer = lambda path: page(fire, *COLD) if '/us/' in path else both(path)          # noqa: E731
        self.assertEqual(len(self.gear(answer).mods), 2)
        self.assertEqual([m.text for m in self.gear(answer, RING._replace(tags=('no_fire_spell_mods',))).mods], ['+#% to Cold Resistance'])

    def test_thai(self):
        def answer(path):
            return page(row(60, 'ค่าต้านทาน น้ำแข็ง +(31\u201435)%', 1000), row(82, 'ค่าต้านทาน น้ำแข็ง +(41\u201445)%', 1), LIGHT, essence=[ESSENCE]) if '/th/' in path else both(path)
        self.assertEqual(self.gear(answer, thai=True).mods[0].thai, 'ค่าต้านทาน น้ำแข็ง +#%')
        self.assertEqual(self.gear(lambda path: page(*COLD) if '/th/' in path else both(path), thai=True, fresh=True).mods[0].thai, '')         # the pages do not match: go without
        helper.empty()
        self.assertEqual(self.gear(answer).mods[0].thai, 'ค่าต้านทาน น้ำแข็ง +#%')          # an English game: the words are there to be searched for

        def down(path):
            return OSError('no way') if '/th/' in path else both(path)
        for thai in False, True:                # and only a Thai game needs them
            helper.empty()
            if thai:
                self.assertRaises(OSError, self.gear, down, thai=True)
            else:
                self.assertEqual(self.gear(down).mods[0].thai, '')

    def test_numbers(self):
        self.assertEqual(mods.ranges('Adds (1-4) to (60-71) Lightning damage'), ((1, 4), (60, 71)))
        self.assertEqual(mods.ranges('(-25--15)% to all Resistances'), ((-25, -15),))
        self.assertEqual((mods.pattern('(13.1-18) Life Regeneration per second'), mods.ranges('10% faster (30-15)%')), ('# Life Regeneration per second', ((10, 10), (15, 30))))


class BaseTypes(unittest.TestCase):
    def test_all_of_them(self):
        bases = Bases()
        self.assertGreater(len(list(bases)), 1500)
        ring = bases.get('Sapphire Ring')
        self.assertEqual((ring.page, ring.room, ring.implicits[0][0]), ('Rings', (3, 3), '+(20-30)% to Cold Resistance'))
        self.assertEqual((bases.get('Ruby').room, bases.get('Dusk Ring').room), ((2, 2), (4, 2)))
        self.assertIn('no_fire_spell_mods', bases.get('Withered Wand').tags)
        self.assertEqual([n for n in bases if not bases.get(n).page or min(bases.get(n).room) < 1], [])


if __name__ == '__main__':
    unittest.main()
