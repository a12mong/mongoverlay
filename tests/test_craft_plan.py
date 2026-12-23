"""The arithmetic of a plan, against an item that is played modifier by modifier, and the words it is put into."""
import unittest
from unittest import mock

import numpy as np

from .crafting import BONES, PRICES, Player, find, gear, mod
from mongpoe2assist.brain.guides import Guide
from mongpoe2assist.brain.guides import Step as GuideStep
from mongpoe2assist.craft import plan, solve, words
from mongpoe2assist.craft.odds import LOW, NO, OK, Board, Want, _left, able
from mongpoe2assist.craft.orbs import MAGIC, NORMAL, RARE, WHITTLING, Act, Orbs, bone_of
from mongpoe2assist.craft.plan import Hand

LIFE, MANA, FIRE, COLD, ALL, EVERY, DARK = ('+# to maximum Life', '+# to maximum Mana', '+#% to Fire Resistance', '+#% to Cold Resistance', '+# to Level of all Skills', '#% increased Everything', '#% increased Darkness')
EVERYTHING = {**PRICES, **BONES, WHITTLING: 50, 'Omen of Sinistral Coronation': 5, 'Omen of Dextral Coronation': 5, 'Omen of Sinistral Alchemy': 4, 'Omen of Dextral Alchemy': 4, 'Omen of Sinistral Crystallisation': 9}


def money(ex):
    return f'{ex:.3g} ex'


class Odds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gear = gear()

    def orbs(self, *wants, prices=EVERYTHING, room=(3, 3), **more):
        return Orbs(gear(room), 80, [Want(find(self.gear, t), l) for t, l in wants], prices.get, **more)

    def test_the_least_level_of_an_orb(self):
        life = find(self.gear, LIFE)
        self.assertEqual([t.level for t in able(life, 80, 0)], [75, 60, 40, 20, 1])
        self.assertEqual([t.level for t in able(life, 80, 50)], [75, 60])
        self.assertEqual([t.level for t in able(life, 59, 50)], [40])            # it never keeps a modifier away altogether
        self.assertEqual([t.level for t in able(life, 59, 0)], [40, 20, 1])
        self.assertEqual(able(life._replace(tiers=life.tiers[:1]), 70, 0), [])

    def test_chances_add_up(self):
        o = self.orbs((LIFE, 60), (FIRE, 60), (COLD, 75))
        start = NORMAL, *o.board.empty
        after = o.use(next(a for a, *_ in o.early[NORMAL] if a.uses == ('Orb of Transmutation',)), start)
        self.assertAlmostEqual(sum(after.values()), 1)
        total = sum(t.weights[0] for m in self.gear.mods if m.kind == 'normal' for t in m.tiers)
        self.assertAlmostEqual(after[MAGIC, o.board.sides[0].at[(OK,), 0], o.board.empty[1]], (300 + 500) / total)
        self.assertAlmostEqual(after[MAGIC, o.board.sides[0].at[(LOW,), 0], o.board.empty[1]], 3000 / total)

    def test_one_by_one_and_all_at_once(self):
        """What an orb does is written down twice: for all items at once, and for one. Both have to say the same, for every orb and every item."""
        rng, seen = np.random.default_rng(1), set()
        for room, *wants in ((3, 3), (LIFE, 60), (FIRE, 60), (EVERY, 72)), ((3, 3), (LIFE, 40), (MANA, 60), (DARK, 65)), ((1, 5), (LIFE, 40), (COLD, 60), (DARK, 65)), ((5, 1), (LIFE, 40), (MANA, 60), (COLD, 60)):
            o = self.orbs(*wants, room=room)
            worth, lost = rng.random(o.ok.shape) * 100, 7.
            for act, where, back in o.rare:
                before, some = back(worth, lost), np.argwhere(where)
                self.assertFalse((where & ~o.ok).any())
                for l, d, p, s in some[rng.choice(len(some), min(len(some), 25), replace=False)]:
                    after = o.use(act, ((o.locks[l], o.darks[d]), int(p), int(s)))
                    self.assertTrue(all(o.ok[o.number(i)] for i in after), act)
                    self.assertAlmostEqual(sum(c * worth[o.number(i)] for i, c in after.items()) + (1 - sum(after.values())) * lost, before[l, d, p, s], 9, act)
                seen.add(act.kind)
            worth = rng.random(o.board.shape)
            for stage, acts in o.early.items():
                for act, where, steps, to in acts:
                    before = o.before(act, steps, worth)
                    for p, s in np.argwhere(where)[:40]:
                        after = o.use(act, (stage, int(p), int(s)))
                        self.assertAlmostEqual(sum(after.values()), 1, 9, act)
                        self.assertAlmostEqual(sum(c * worth[i[1:]] for i, c in after.items()), before[p, s], 9, act)
                    seen.add(act.kind)
        self.assertEqual(seen, {'transmute', 'augment', 'regal', 'essence', 'alchemy', 'exalt', 'chaos', 'whittle', 'annul', 'light', 'perfect', 'fracture', 'bone'})

    def test_a_group_is_there_only_once(self):
        """The other modifier of its group keeps a wanted one away."""
        b = Board(self.gear.mods, [Want(find(self.gear, ALL), 60)], (3, 3), 80)
        table = b.sides[1].adds(0)
        have = b.sides[1].at[(NO,), 0]
        self.assertEqual((table[have, b.sides[1].at[(1,), 0]], table[have, b.sides[1].at[(2,), 0]]), (150, 1250 + 1450))

    def test_what_the_well_offers(self):
        """Three kinds out of all that can come to that side, each as likely as the others; a kind whose group is on the item already is not offered."""
        b = Board(self.gear.mods, [Want(find(self.gear, FIRE), 60), Want(find(self.gear, DARK), 65)], (3, 3), 80)
        side = b.sides[1]
        kinds = sum(m.affix == 'suffix' and m.kind in ('normal', 'desecrated') for m in self.gear.mods)
        fire, dark = side.offers(0, side.empty)
        self.assertAlmostEqual(dark, 3 / kinds)
        self.assertAlmostEqual(fire, 3 / kinds * (250 + 500) / 3750)
        self.assertAlmostEqual(side.offers(40, side.empty)[0], 3 / kinds * 750 / 1750)
        self.assertAlmostEqual(side.offers(0, side.at[(OK, NO), 0])[1], 3 / (kinds - 1))
        self.assertAlmostEqual(side.offers(0, side.empty, True)[1], 1 - (1 - 3 / kinds) ** 2)

    def test_the_lowest_one_goes(self):
        """Omen of Whittling never takes a wanted modifier as long as something lower is there for certain."""
        o = self.orbs((LIFE, 1), (FIRE, 75))
        act = next(a for a, *_ in o.rare if a.kind == 'whittle')
        low = o.board.sides[0].at[(OK,), 0], o.board.sides[1].at[(OK,), 0]
        after = o.whittle(((None, None), *low))
        self.assertEqual(list(after), [((None, None), o.board.sides[0].at[(NO,), 0], low[1])])           # nothing else is there: the lower one of the two goes
        full = o.whittle(((None, None), o.board.sides[0].at[(OK,), 1], low[1]))
        self.assertEqual(list(full), [((None, None), o.board.sides[0].at[(NO,), 1], low[1])])            # nothing is lower than level 1
        self.assertEqual(sum(o.use(act, ((0, None), *low)).values()), 1)

    def test_the_lowest_one_is_only_guessed_when_it_is_alone(self):
        """Of several modifiers that nobody wants, those with a high level are left over each time. A plan that forgot this was five times too cheap."""
        o = self.orbs((LIFE, 60), (FIRE, 60), (COLD, 60))
        where = next(where for act, where, _ in o.rare if act.kind == 'whittle')
        self.assertTrue(where.any())
        self.assertEqual(set(np.broadcast_to(o.strange, where.shape)[where]), {1})

    def test_bones_for_every_kind(self):
        self.assertEqual([bone_of(p) for p in ('Rings', 'Belts', 'Body_Armours_int', 'Tower_Shields', 'Foci', 'Bucklers', 'Gloves_str', 'Quivers', 'Two_Hand_Swords', 'Wands', 'Ruby', 'Time-Lost_Ruby')],
                         ['Collarbone'] * 2 + ['Rib'] * 5 + ['Jawbone'] * 3 + ['Cranium', ''])


    def test_what_is_left_for_others(self):
        """A large group is likely to be on the item already, and then it cannot come again."""
        self.assertEqual(_left([10., 10., 10., 10.], 3), [40, 30, 20, 20 ** 2 / 30])
        self.assertEqual(_left([5.], 2), [5, 0, 0])
        rng, weights = np.random.default_rng(2), np.array([57., 8, 8, 1, .5])
        rest = [[], []]
        for _ in range(20000):
            v = weights.copy()
            for n in range(2):
                v[rng.choice(5, p=v / v.sum())] = 0
                rest[n].append(v.sum())
        for n in 0, 1:
            self.assertAlmostEqual(_left(list(weights), 2)[n + 1] / np.mean(rest[n]), 1, 1)


class Plans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gear = gear()

    def make(self, *wants, level=80, prices=PRICES, **more):
        return plan.make(self.gear, level, [Want(find(self.gear, t), l) for t, l in wants], prices.get, **more)

    def three(self, *wants, has=(), rarity='rare', prices=PRICES, **more):
        hand = Hand(rarity, tuple((find(self.gear, t), l, *(mark or ('',))) for t, l, *mark in has))
        return hand, plan.compare(self.gear, 80, [Want(find(self.gear, t), l) for t, l in wants], prices.get, hand=hand, **more)

    def played(self, p, times, site=0, **more):
        """The plan followed by one that knows only the rules: the average cost, and how sure that is."""
        player = Player(self.gear, p, site=site, **more)
        costs = np.array([player.play() for _ in range(times)])
        return costs.mean(), costs.std() / times ** .5

    def test_one_modifier_by_hand(self):
        """With one orb and one modifier the cost is known: base and orb over the chance."""
        few = {'Orb of Transmutation': .5}
        p = self.make((LIFE, 75), prices=few, base_cost=2.)
        total = sum(t.weights[0] for m in self.gear.mods if m.kind == 'normal' for t in m.tiers)
        self.assertAlmostEqual(p.cost, 2.5 / (300 / total), 4)
        self.assertAlmostEqual(p.luck, 300 / total, 6)
        self.assertEqual([(s.act.kind, len(s.hits)) for s in p.steps], [('transmute', 1)])
        self.assertAlmostEqual(p.budget(.9) / p.cost, 2.3, 1)           # as with any thing that is tried until it works

    def test_the_cost_is_what_it_costs(self):
        for wants, times in (((LIFE, 60), (COLD, 60)), 100), (((LIFE, 60), (EVERY, 72), (FIRE, 60)), 250), (((ALL, 40), (MANA, 40)), 100):
            p = self.make(*wants)
            cost, error = self.played(p, times)
            self.assertLess(abs(cost - p.cost), 4 * error + .04 * p.cost, wants)

    def test_every_condition_has_an_answer(self):
        """The player never comes into a condition that the plan does not know: that would be a KeyError."""
        self.played(self.make((LIFE, 60), (MANA, 60), (FIRE, 60)), 40)

    def test_an_essence_is_used_when_it_is_cheap(self):
        kinds = [s.act.kind for s in self.make((LIFE, 60), (FIRE, 60), (COLD, 60)).steps]
        self.assertIn('essence', kinds)
        dear = {**PRICES, 'Greater Essence of Testing': 5000}
        self.assertNotIn('essence', [s.act.kind for s in self.make((LIFE, 60), (FIRE, 60), (COLD, 60), prices=dear).steps])
        self.assertIn('Greater Essence of Testing', self.make((LIFE, 60), (FIRE, 60), prices={k: v for k, v in PRICES.items() if 'Essence' not in k}).unpriced)
        self.assertNotIn('essence', [s.act.kind for s in self.make((LIFE, 60), (FIRE, 75), (COLD, 60)).steps])           # it does not give the best tier

    def test_dearer_orbs_never_make_it_cheaper(self):
        cheap = self.make((LIFE, 60), (COLD, 60)).cost
        self.assertGreater(self.make((LIFE, 60), (COLD, 60), prices={k: 2 * v for k, v in PRICES.items()}).cost, cheap)
        self.assertGreater(self.make((LIFE, 75), (COLD, 60)).cost, cheap)

    def test_both_sites(self):
        g = self.gear
        other = g._replace(mods=tuple(m._replace(tiers=tuple(t._replace(weights=(t.weights[0], t.weights[1] // 4 if m.text == LIFE else t.weights[1])) for t in m.tiers)) for m in g.mods))
        p = plan.make(other, 80, [Want(find(other, LIFE), 60)], PRICES.get)
        self.assertGreater(p.costs[1], 2 * p.costs[0])
        self.assertGreater(p.steps[0].chances[0], 2 * p.steps[0].chances[1])
        self.assertIn('ต่างกัน', ''.join(t for t, *_ in words.Teller(p, other, money).steps()))

    def test_what_cannot_be(self):
        for wants, level, why in (((), 80, 'nothing'), (((LIFE, 75),), 70, 'level'), (((ALL, 60), ('+# to Level of all Minion Skills', 60)), 80, 'group'), (((DARK, 65),), 80, 'aside')):
            with self.assertRaises(plan.Cannot) as e:
                self.make(*wants, level=level)
            self.assertEqual(e.exception.args[0], why)
            self.assertRegex(words.cannot(e.exception), '[\u0e01-\u0e4e]{4}')             # there are words for it
        small = gear((1, 1))
        with self.assertRaises(plan.Cannot) as e:
            plan.make(small, 80, [Want(find(small, LIFE), 60), Want(find(small, MANA), 60)], PRICES.get)
        self.assertEqual(e.exception.args[0], 'room')
        with self.assertRaises(plan.Cannot) as e:
            self.make((LIFE, 60), prices={})
        self.assertEqual(e.exception.args[0], 'hopeless')

    def test_a_modifier_no_orb_gives(self):
        """When all else is done there is really room for it, the item is a rare one, and it is said that nobody knows its chance."""
        p = self.make((LIFE, 60), (FIRE, 40), (DARK, 65))
        self.assertEqual([w.mod.text for w in p.aside], [DARK])
        self.assertGreater(p.cost, self.make((LIFE, 60), (FIRE, 40)).cost)
        self.assertTrue(any(len(c.look.have) == 2 for c in p.cases))            # everything is there, but the item is magic, or has no room
        cost, error = self.played(p, 400)
        self.assertLess(abs(cost - p.cost), 4 * error + .04 * p.cost)
        self.assertIn('Desecration', ''.join(t for t, *_ in words.Teller(p, self.gear, money).steps()))
        with self.assertRaises(plan.Cannot) as e:                               # three suffixes and one more
            self.make((FIRE, 60), (COLD, 60), (ALL, 60), (DARK, 65))
        self.assertEqual(e.exception.args[0], 'room')

    def test_an_orb_for_better_items(self):
        """An orb with a least modifier level above that of the item is no part of the plan."""
        wants = (LIFE, 20), (FIRE, 20)
        for level, some in (34, False), (44, True):
            uses = {u for c in self.make(*wants, level=level, prices={**PRICES, 'Greater Exalted Orb': .1, 'Greater Orb of Transmutation': .01}).cases if c.act for u in c.act.uses}
            self.assertEqual(any(u.startswith('Greater') and 'Essence' not in u for u in uses), some, uses)

    def test_bones(self):
        """With them a desecrated modifier is a part of the plan. What the player really gets at the Well of Souls comes to the same cost."""
        prices = {**PRICES, **BONES}
        p = self.make((LIFE, 60), (DARK, 65), prices=prices)
        self.assertEqual((p.aside, p.guess), ((), True))
        self.assertIn('bone', [s.act.kind for s in p.steps])
        cost, error = self.played(p, 200)
        self.assertLess(abs(cost - p.cost), 4 * error + .04 * p.cost)
        self.assertFalse(self.make((LIFE, 60), (COLD, 60), prices={**prices, 'Preserved Jawbone': 900, 'Ancient Jawbone': 900}).guess)

    def test_with_the_item_in_hand(self):
        for has, wants, rarity in ((((LIFE, 60), (COLD, 20)), ((LIFE, 60), (FIRE, 60)), 'rare'), (((LIFE, 60, 'fractured'), (COLD, 20), (MANA, 40)), ((LIFE, 60), (FIRE, 60), (COLD, 60)), 'rare'), (((LIFE, 75),), ((LIFE, 60), (FIRE, 60)), 'magic')):
            hand, p = self.three(*wants, has=has, rarity=rarity)
            self.assertLessEqual(p.hand.cost, p.white.cost)
            self.assertLessEqual(p.hand.cost, p.keep.cost + 1e-6)
            self.assertEqual(p.keep.bases, 0)
            for one, times in (p.hand, 150), (p.keep, 100):
                cost, error = self.played(one, times, white=p.white, hand=hand)
                self.assertLess(abs(cost - one.cost), 4 * error + .04 * one.cost, (has, one.keeps))

    def test_the_plan_that_never_gives_up(self):
        """It is the cheapest of its kind. Looking ahead from far too large numbers once got stuck at up to four times of that, so here it is held against the slow way that cannot: one step more until nothing changes."""
        prices = {**PRICES, **BONES}
        for wants, has in (((LIFE, 60), (FIRE, 60), (COLD, 60)), ((LIFE, 60), (FIRE, 60))), (((LIFE, 75), (MANA, 60), (FIRE, 40)), ((LIFE, 75), (COLD, 20))):
            hand, some = self.three(*wants, has=has, rarity='magic', prices=prices)
            late = plan.compare(self.gear, 80, some.white.wants, prices.get, hand=hand, all_=False)
            self.assertEqual((late.keep, late.later, late.hand.cost), (None, True, some.hand.cost))
            self.assertAlmostEqual(plan.keep(self.gear, 80, some.white.wants, prices.get, hand=hand).cost, some.keep.cost)
            task = plan._Task(self.gear, 80, some.white.wants, prices.get, 1., None, False)
            _, item, *_ = task._place(hand)
            orbs = task._orbs(plan.DEAR)
            rare = np.where(orbs.done, 0., 1e5)
            for _ in range(3000):
                new = solve._better(orbs, rare, 1e5)[0]
                rare, change = new, np.max(np.abs(new - rare))
                if change < .01:
                    break
            after = {RARE: rare[0, 0], MAGIC: np.where(orbs.magic, 0., 1e5)}
            for _ in range(12):
                after[MAGIC] = solve._early(orbs, MAGIC, after, 1e5)[0]
            self.assertLess(solve.from_item(orbs, item).trouble, 1.002 * after[MAGIC][item[1:]] + .1)

    def test_step_by_step_and_all_at_once(self):
        """Large plans have thousands of conditions. Their equations are solved without the whole table, and have to say the same."""
        rng = np.random.default_rng(4)
        leads = [{int(j): float(x) for j, x in zip(rng.choice(900, 8, replace=False), rng.dirichlet(np.ones(9))[:8])} for _ in range(900)]
        right = rng.random((900, 3))
        for back in False, True:
            quick = solve._solved(leads, right, back)
            with mock.patch.object(solve, 'MANY', 1e9):
                slow = solve._solved(leads, right, back)
            self.assertLess(np.abs(quick / slow - 1).max(), 1e-8)
        with mock.patch.object(solve, 'MANY', 5):
            few, all_ = self.make((LIFE, 60), (FIRE, 60)), None
        all_ = self.make((LIFE, 60), (FIRE, 60))
        self.assertAlmostEqual(few.cost, all_.cost, 6)
        self.assertAlmostEqual(few.spread, all_.spread, 5)

    def test_a_circle_without_an_end(self):
        """Early choices may lead from one item to another and back. That is no error, only very dear."""
        act = Act('annul', ('Orb of Annulment',), 2.)
        x = solve.judge([act, act, True], [{1: 1.}, {0: 1.}, {}])
        self.assertGreater(x[0, solve.TROUBLE], 1e8)
        with mock.patch.object(solve, 'MANY', 1):
            self.assertGreater(solve.judge([act, act, True], [{1: 1.}, {0: 1.}, {}])[0, solve.TROUBLE], 1e8)
        self.assertAlmostEqual(solve.judge([act, act, True], [{1: 1.}, {0: .5, 2: .5}, {}])[0, solve.MONEY], 8)

    def test_an_item_that_is_done(self):
        _, p = self.three((LIFE, 60), has=((LIFE, 75), (COLD, 20)))
        self.assertEqual((p.hand.cost, p.hand.steps, p.hand.luck), (0, (), 1))
        _, p = self.three((LIFE, 60), has=((LIFE, 75), (COLD, 20)), exact=True)            # but the other one has to go
        self.assertGreater(p.hand.cost, 0)

    def test_an_item_that_never_can(self):
        """What is locked and in the way stays for good; what is locked and only takes a place leaves less room."""
        _, p = self.three((LIFE, 60), (FIRE, 60), has=((FIRE, 20, 'fractured'), (LIFE, 60)))
        self.assertIsNone(p.hand)
        self.assertIsNone(p.keep)
        self.assertEqual(p.best(), 'white')
        hand, p = self.three((LIFE, 60), (FIRE, 60), has=((COLD, 20, 'fractured'), (LIFE, 60)))
        cost, error = self.played(p.hand, 150, white=p.white, hand=hand)            # who counts what stands on the item finds its way through the tables
        self.assertLess(abs(cost - p.hand.cost), 4 * error + .04 * p.hand.cost)
        self.assertTrue(all(c.look.others[1] + sum(i in c.look.have + c.look.low for i, w in enumerate(p.keep.wants) if w.mod.affix == 'suffix') <= 3 for c in p.keep.cases))
        self.assertEqual(p.keep.start.others, (0, 1))          # it is counted: the player sees it on the item
        self.assertNotIn('fracture', [s.act.kind for s in p.keep.steps])
        _, p = self.three((LIFE, 60), (FIRE, 60), has=((COLD, 20, 'fractured'), (LIFE, 60)), exact=True)            # nothing else was to be on it
        self.assertEqual((p.hand, p.keep, p.best()), (None, None, 'white'))

    def test_the_lowest_one_is_known(self):
        """Of the item in hand every level is known: Omen of Whittling takes the low one for certain, and never what is wanted."""
        prices = {'Greater Chaos Orb': 1, WHITTLING: 5, 'Orb of Annulment': 15}
        hand, p = self.three((LIFE, 60), (COLD, 40), has=((LIFE, 60), (MANA, 1)), prices=prices)
        self.assertEqual((p.white, p.hand, p.keep.steps[0].act.kind, p.keep.now.kind), (None, None, 'whittle', 'whittle'))
        self.assertIn('level ต่ำที่สุด', ''.join(t for t, *_ in words.Teller(p.keep, self.gear, money).steps()))
        several, q = self.three((LIFE, 60), (COLD, 40), has=((LIFE, 60), (MANA, 1), (ALL, 40), (FIRE, 40)), prices=prices)
        self.assertEqual(q.keep.now.kind, 'whittle')            # also when there are several
        self.assertEqual(p.best(), 'keep')
        cost, error = self.played(p.keep, 300, hand=hand)
        self.assertLess(abs(cost - p.keep.cost), 4 * error)
        _, other = self.three((LIFE, 60), (COLD, 40), has=((LIFE, 60), (MANA, 75)), prices=prices)
        self.assertGreater(other.keep.cost, p.keep.cost)
        self.assertNotEqual(other.keep.steps[0].act.kind, 'whittle')            # here it would take the life

    def test_what_no_orb_gives_is_kept_when_it_is_there(self):
        """Without bones for sale nothing gives the dark modifier. An item that has it already is worth more than the cheaper one without it, and no step may take it away unnoticed."""
        wants = (LIFE, 60), (FIRE, 60), (DARK, 65)
        hand, p = self.three(*wants, has=((LIFE, 75), (DARK, 65, 'desecrated')))
        self.assertEqual(([w.mod.text for w in p.white.aside], p.hand.aside, len(p.hand.wants)), ([DARK], (), 3))
        self.assertEqual((p.best(), [w.mod.text for i, w in enumerate(p.hand.wants) if i in p.hand.start.have]), ('hand', [LIFE, DARK]))
        self.assertEqual((p.hand.start.others, p.hand.only), ((0, 0), (2,)))
        self.assertTrue(p.hand.now and 0 < p.hand.luck < 1)
        _, junk = self.three(*wants, has=((LIFE, 75), (DARK, 65, 'desecrated'), (COLD, 20), (ALL, 40)), prices={**PRICES, 'Greater Exalted Orb': 400, 'Exalted Orb': 200, 'Omen of Dextral Erasure': 900, 'Chaos Orb': 200, 'Orb of Annulment': 500})
        self.assertIsNotNone(junk.hand.now)             # dear as it is: a cheap base type without it is no answer
        self.assertNotIn('ถูกกว่า', words.Teller(junk.hand, self.gear, money).next())
        self.assertIn('มีโอกาสเสียมันไป', ''.join(t for t, *_ in words.Teller(p.hand, self.gear, money).summary()))
        _, p = self.three((LIFE, 60), (MANA, 40), (DARK, 65), has=((LIFE, 75), (DARK, 65, 'desecrated')))          # here the other side can be worked on without any danger for it
        self.assertEqual((p.best(), p.hand.luck), ('hand', 1))
        self.assertIn('ไม่ใช้ของที่อาจลบมัน', ''.join(t for t, *_ in words.Teller(p.hand, self.gear, money).summary()))
        _, other = self.three(*wants, has=((LIFE, 75), (COLD, 20)))
        self.assertEqual([w.mod.text for w in other.hand.aside], [DARK])

    def test_what_the_plan_goes_on_with_is_not_thrown_away(self):
        """A plan weighs the trouble of new base types, too. What it goes on with is shown first, also when the way from a white base type costs a little less money."""
        _, p = self.three((LIFE, 60), (FIRE, 60), (COLD, 60), has=(('#% increased Odd prefix Thing AAA', 40),), rarity='magic')
        self.assertTrue(p.hand.cost > p.white.cost and p.hand.now)
        self.assertEqual(p.best(), 'hand')
        self.assertIn('ขั้นต่อไป', words.Teller(getattr(p, p.best()), self.gear, money).next())

    def test_the_chance_that_is_told_is_for_this_item(self):
        """A step tells the average of all items it is used on. Over the game stands the chance for the one in hand."""
        _, p = self.three((LIFE, 75), (FIRE, 60), has=((LIFE, 75), ('#% increased Odd prefix Thing AAA', 40)))
        step = next(s for s in p.hand.steps if s.act == p.hand.now)
        self.assertGreater(step.chances[0], 1.3 * p.hand.hope)
        self.assertIn(words.percent(p.hand.hope), words.Teller(p.hand, self.gear, money).next())

    def test_a_desecrated_one_that_is_not_good_enough(self):
        """It is a lesser tier of a wanted modifier: that one cannot come before it is gone, and no other can be desecrated. The item is worth something all the same."""
        for others in (), ((ALL, 40),):
            hand, p = self.three((LIFE, 75), (MANA, 75), (FIRE, 60), has=((LIFE, 75), (MANA, 75), (FIRE, 20, 'desecrated'), *others), prices={**PRICES, **BONES})
            self.assertEqual(p.hand.now.kind, 'chaos')
            self.assertLess(p.hand.cost, .7 * p.white.cost)
            self.assertEqual((p.hand.start.low, p.hand.start.dark, p.hand.start.others), ((2,), 'suffix', (0, len(others))))
            cost, error = self.played(p.hand, 250, white=p.white, hand=hand)
            self.assertLess(abs(cost - p.hand.cost), 4 * error)

    def test_what_comes_on_either_side(self):
        """Such an essence gives one of two modifiers, and nobody can choose."""
        both = [mod('perfect_essence', side, f'Mark {side}', 'Bears the Mark', [(60, 0, 0, 'Bears the Mark')], 'Essence of Chance') for side in ('prefix', 'suffix')]
        g = self.gear._replace(mods=(*self.gear.mods, *both))
        with self.assertRaises(plan.Cannot) as e:
            plan.make(g, 80, [Want(both[0], 60)], {**PRICES, 'Essence of Chance': 1}.get)
        self.assertEqual((e.exception.args[0], e.exception.args[2]), ('either', 'Essence of Chance'))
        self.assertIn('สุ่มว่าจะให้เป็น prefix หรือ suffix', words.cannot(e.exception))
        p = plan.make(g, 80, [Want(find(g, LIFE), 60)], PRICES.get)
        self.assertNotIn('[prefix]', ''.join(t for t, *_ in words.Teller(p, g, money).steps()))
        self.assertEqual(words.Teller(p._replace(wants=(Want(both[1], 60),)), g, money).want(0), 'Bears the Mark [suffix]')

    def test_one_desecrated_modifier(self):
        g = self.gear._replace(mods=(*self.gear.mods, mod('desecrated', 'prefix', 'Gloom', '(5-8)% increased Gloom', [(65, 0, 0, '(5-8)% increased Gloom')])))
        with self.assertRaises(plan.Cannot) as e:
            plan.make(g, 80, [Want(find(g, DARK), 65), Want(find(g, '#% increased Gloom'), 65)], {**PRICES, **BONES}.get)
        self.assertEqual(e.exception.args[0], 'dark')
        self.assertRegex(words.cannot(e.exception), '[\u0e01-\u0e4e]{4}')
        with self.assertRaises(plan.Cannot) as e:
            self.make((LIFE, 75), prices={})
        self.assertIn('Orb of Transmutation', words.cannot(e.exception))            # what would help, if somebody sold it

    def test_liquid_emotions(self):
        """They give a modifier for certain, but only one on each item, and no omen helps."""
        two = [mod('liquid', side, group, text, [(1, 0, 0, text)], by) for side, group, text, by in (('prefix', 'Life', '+(50-59) to maximum Life', 'Liquid Testing'), ('suffix', 'Cold', '+(50-59)% to Cold Resistance', 'Other Liquid Testing'))]
        g = self.gear._replace(mods=(*self.gear.mods, *two))
        prices = {**PRICES, 'Liquid Testing': 1, 'Other Liquid Testing': 1}
        p = plan.make(g, 80, [Want(find(g, LIFE), 75), Want(find(g, COLD), 75)], prices.get)
        used = {u for s in p.steps for u in s.act.uses if 'Liquid' in u}
        self.assertEqual(len(used), 1)
        self.assertLess(p.cost, self.make((LIFE, 75), (COLD, 75)).cost)
        self.assertFalse(any(s.act.kind == 'perfect' and len(s.act.uses) > 1 for s in p.steps))

    def test_what_comes_locked(self):
        """The Essence of the Breach gives a modifier that can never go again."""
        g = self.gear._replace(mods=(*self.gear.mods, mod('perfect_essence', 'suffix', 'Breach', '+(1-2)% to Everything', [(1, 0, 0, '+(1-2)% to Everything')], 'Essence of the Breach')))
        p = plan.make(g, 80, [Want(find(g, '+#% to Everything'), 1), Want(find(g, LIFE), 60)], {**PRICES, 'Essence of the Breach': 2}.get)
        self.assertTrue(next(s for s in p.steps if s.act.kind == 'perfect').act.locks)
        self.assertTrue(all(c.look.stage == 'rare' for c in p.cases if c.act and c.act.locks))
        player = Player(g, p)
        costs = np.array([player.play() for _ in range(200)])
        self.assertLess(abs(costs.mean() - p.cost), 4 * costs.std() / 200 ** .5 + .04 * p.cost)

    def test_few_orbs(self):
        p = self.make((LIFE, 60), (MANA, 60), (FIRE, 60), (COLD, 60))
        self.assertLessEqual(len(p.steps), 9)


class Words(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gear = gear()
        cls.plan = plan.make(cls.gear, 80, [Want(find(cls.gear, t), 60) for t in (LIFE, FIRE, COLD)], PRICES.get)

    def tell(self, **more):
        return words.Teller(self.plan, self.gear, money, **more)

    def test_all_that_was_asked_for(self):
        text = ''.join(t for t, *_ in self.tell().all())
        for part in ('ขั้นตอน', 'โอกาสสำเร็จต่อครั้ง', 'จุดที่ควรหยุด', 'ของที่ต้องเตรียม', 'ที่มา', 'poe2db', 'Craft of Exile', 'poe.ninja', 'ต้นทุนเฉลี่ย', '+40 to maximum Life (T2 ขึ้นไป)'):
            self.assertIn(part, text)
        for s in self.plan.steps:
            self.assertIn(s.act.uses[0], text)

    def test_what_is_in_neither_table(self):
        """Only the most frequent conditions are listed. What is not among them may be thrown away only when all that is worth going on with is there."""
        lost, go = ([c for c in self.plan.cases if (c.act is None) == gone] for gone in (True, False))
        self.assertTrue(len(lost) > words.AGAIN and go)
        for count, bin_ in (words.CASES, True), (words.CASES + 1, False):
            look = plan.Look('rare', (0,), (), (1, 1))
            t = words.Teller(self.plan._replace(cases=(*lost, *(plan.Case(look._replace(others=(1, n)), go[0].act, .001) for n in range(count)))), self.gear, money)
            text = ''.join(p[0] for p in t.stops())
            self.assertEqual(('ให้ทิ้งเช่นกัน' in text, 'กด Ctrl+C ที่ไอเทมในเกม โปรแกรมจะบอกว่าควรทำต่อหรือทิ้ง' in text), (bin_, not bin_))

    def test_a_step_that_only_fills_places(self):
        """A Fracturing Orb needs four modifiers. Nobody hopes for anything from the orbs that bring the last ones."""
        t = self.tell()
        step = t.plan.steps[0]._replace(act=Act('exalt', ('Exalted Orb',), 1.), hits=((0, 1e-5),), chances=(1e-5, 1e-5), leads=((1., t.plan.steps[1].act),))
        text = ''.join(p[0] for p in t.step(step))
        self.assertIn('ขั้นนี้แค่เติม mod ให้พอสำหรับขั้นถัดไป', text)
        self.assertNotIn('โอกาสสำเร็จต่อครั้ง', text)
        self.assertEqual((t.chance(step), t.chance(step._replace(chances=(.2, .2)))), ('เติมช่อง', '20.0%'))
        sure = step._replace(act=Act('perfect', ('Perfect Essence of Testing',), 4., want=0))
        self.assertEqual([t.chance(sure._replace(chances=(c, c))) for c in (1., .75)], ['แน่นอน', '75.0%'])           # it takes one away at random, which may be a wanted one

    def test_buying_it_instead(self):
        self.assertIn('ซื้อเลยดีกว่า', ''.join(t for t, *_ in self.tell(buy=1.).summary()))
        self.assertIn('ถูกกว่าซื้อของที่เสร็จแล้ว', ''.join(t for t, *_ in self.tell(buy=1e6).summary()))

    def test_guides_are_named(self):
        first = self.plan.steps[0].act.uses[0]
        clip = Guide('วิธีหนึ่ง', 'https://youtu.be/abcdefghijk', bases=['Rings'], steps=[GuideStep('ก', []), GuideStep('ข', [first], at='1:05')], file='a.md', patch='0.3')
        g = self.gear._replace(base=self.gear.base._replace(page='Rings'))
        out = words.Teller(self.plan, g, money, [clip, Guide('อื่น', bases=['Gloves'])]).all()
        self.assertIn(('วิธีหนึ่ง ขั้น 2 [1:05]', 'link', 'https://www.youtube.com/watch?v=abcdefghijk&t=65s'), out)
        self.assertIn(('วิธีหนึ่ง', 'link', 'guide:a.md'), out)
        text = ''.join(t for t, *_ in out)
        self.assertIn('แพตช์เก่า', text)
        self.assertNotIn('อื่น ยังไม่ยืนยัน', text)

    def test_every_orb_has_words(self):
        t = self.tell()
        for kind in 'transmute', 'augment', 'regal', 'alchemy', 'exalt', 'chaos', 'whittle', 'annul', 'light', 'fracture', 'essence', 'perfect', 'bone':
            for side in None, 0, 1:
                self.assertTrue(t.what(Act(kind, ('X',), 1., side=side, want=0, twice=kind == 'exalt')))

    def test_small_chances(self):
        self.assertEqual([words.percent(v) for v in (1, .5, .0123, .00456, .000001)], ['100%', '50.0%', '1.2%', '0.46%', '<0.01%'])

    def test_no_line_is_torn_apart(self):
        """See window.py: pieces of more than 200 bytes are drawn in parts by Tk, but only labels are; the plan stands in a text field that breaks lines."""
        self.assertTrue(all(len(line.encode()) <= 200 for line in crafting_note()))


def crafting_note():
    from mongpoe2assist.ui import craft
    return craft.FIRST_NOTE.split('\n')


if __name__ == '__main__':
    unittest.main()
