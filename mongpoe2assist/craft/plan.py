"""From a wanted item to a plan: what to do step by step, how likely each step is to work, when to begin again, and what all of it costs.

There are up to three plans: from a white base type; with the item that the player has, which is given up when a new base type
is the cheaper way; and with that item without ever giving it up.
"""
import copy
from typing import NamedTuple

import numpy as np

from .mods import SITES
from .odds import LOW, NO, OK, SIDES, Board
from .orbs import MAGIC, NORMAL, RARE, Orbs, bone_of, gives
from .solve import NOTHING, again, from_item, from_white

SIMPLE = 1.06                   # this much dearer may a plan be when it needs fewer different things
RARELY = .005                   # an orb that is used less often than this for one base type is no step of the plan
CHEAP, DEAR = 60., 1e5          # ex: at first only what costs less is looked at, and what costs more than this never is
RARER = 3, 30, 300, 3000        # so many times as much as a new base type counts an item with a modifier that no orb gives: the first number with which the item is FAIR
FAIR = .3                       # finished with it this often; else the last one
ORDINARY = 'normal', 'essence', 'perfect_essence', 'liquid'         # modifiers whose chances are known
SURE = 1e-6
BONES = 'Collarbone', 'Cranium', 'Rib', 'Jawbone'


class Cannot(Exception):
    """There is no plan. args: a word that says why, and what it is about."""


class Look(NamedTuple):
    """An item, as far as it matters."""
    stage: object               # 'normal', 'magic', 'rare', or the number of the wanted modifier that is locked
    have: tuple                 # numbers of the wanted modifiers that are on it
    low: tuple                  # and of those that a lesser tier keeps away
    others: tuple               # how many prefixes and suffixes nobody wants
    dark: object = None         # what is desecrated: the number of a wanted modifier, or 'prefix' or 'suffix' for one nobody wants


class Step(NamedTuple):
    """One orb and what it is for."""
    act: object                 # Act
    have: tuple                 # numbers of the wanted modifiers that the item always has when it is used
    lack: tuple                 # and of those it never has then
    hits: tuple                 # ((number of a wanted modifier, chance that this use brings it), ...)
    chances: tuple              # that one use brings the item further, by each of SITES
    leads: tuple                # ((chance, what to do then: an Act, None: begin again, True: done), ...), the most likely first
    times: float                # how often it is used on average until the item is done


class Case(NamedTuple):
    """What to do with an item in a certain condition."""
    look: Look
    act: object                 # an Act, or None: begin again
    share: float                # how often an item is in this condition, of all moments in which something has to be decided


class Hand(NamedTuple):
    """The item that the player has."""
    rarity: str                 # 'normal', 'magic' or 'rare'
    mods: tuple = ()            # ((Mod, level of its tier, '' or 'fractured' or 'desecrated'), ...)


class Plan(NamedTuple):
    base: str
    level: int
    wants: tuple                # (Want, ...) in the order of the numbers above
    aside: tuple                # (Want, ...) that no orb gives: what is known about them is only where they come from
    steps: tuple                # (Step, ...) in the order in which they usually come
    cases: tuple                # (Case, ...) every condition that comes up, the most frequent first
    cost: float                 # average, in Exalted Orbs, with the base types
    costs: tuple                # the same by each of SITES
    spread: float
    luck: float                 # the chance that the first item is enough
    bases: float                # how many base types are bought on average
    base_cost: float
    shopping: tuple             # ((name, how many on average, price of one), ...), the largest sum first
    unpriced: tuple             # names of things that might be of use, but nobody sells them
    clicks: float = 0.          # how often something is used on average
    start: Look = None          # the item the player has; None: a white base type
    keeps: bool = False         # the item is never given up
    now: object = None          # what to do first: an Act, None: give the item up, True: it is done
    hope: float = 0.            # the chance that this first use brings the item further
    only: tuple = ()            # numbers of the wanted modifiers that this item has and no orb could give back

    @property
    def risky(self):
        """May it end with an item that is not what was wanted, because a modifier is gone that no orb gives back?"""
        return bool(self.only) and self.luck < 1 - SURE

    def budget(self, share):
        """Enough for this share of all tries, about."""
        k = (self.cost / self.spread) ** 2 if self.spread > 1e-9 else 0
        if not k:
            return self.cost
        return float(np.quantile(np.random.default_rng(1).gamma(k, self.cost / k, 200_000), share))

    @property
    def guess(self):
        """Is there a step in it whose chance is only a guess?"""
        return any(s.act.kind == 'bone' for s in self.steps) or any(name.endswith(BONES) for name, *_ in self.shopping)


class Plans(NamedTuple):
    """What can be done to get the item. None where there is no way."""
    white: Plan = None          # from a white base type
    hand: Plan = None           # with the item the player has; it may be given up for a new base type
    keep: Plan = None           # with that item, never given up
    why: Cannot = None          # why there is no plan from a white base type
    later: bool = False         # nobody has looked for the third one yet: see keep()

    def best(self):
        """'hand' as long as that plan goes on with the item: whether that is better than a new base type has been weighed there, with the trouble of it. A second look at the money alone would throw away what the plan itself goes on with."""
        w, h = self.white, self.hand
        return 'hand' if h and (not w or h.only or h.now is not None) else 'white' if w else 'keep'


def check(gear, level, wants):
    """Raises Cannot when this item cannot exist."""
    if not wants:
        raise Cannot('nothing')
    for n, w in enumerate(wants):
        if w.level > level:
            raise Cannot('level', w)
        twin = next((o for o in wants[:n] if set(o.mod.groups) & set(w.mod.groups) and o.mod.affix == w.mod.affix), None)
        if twin:
            raise Cannot('group', w, twin)
    for side, room in zip(SIDES, gear.base.room):
        if sum(w.mod.affix == side for w in wants) > room:
            raise Cannot('room', side, room)
    for kind in 'desecrated', 'bloodmark':
        some = [w for w in wants if w.mod.kind == kind]
        if len(some) > 1:
            raise Cannot('dark', *some[:2])


def compare(gear, level, wants, price, base_cost=1., floors=None, hand=None, exact=False, all_=True):
    """Plans for an item of this level with all the wanted modifiers. price(name): Exalted Orbs for one, None when nobody sells it.
    hand: the Hand to begin with; exact: nothing else may be on the item in the end. Raises Cannot when there is no way at all.
    all_: also the plan that never gives the item up, which takes the longest; when it is left out, keep() can work it out afterwards."""
    check(gear, level, wants)
    task = _Task(gear, level, wants, price, base_cost, floors, exact)
    why, white = None, None
    try:
        white = task.white()
    except Cannot as e:
        why = e
    if hand is None or why and why.args[0] not in ('never', 'either', 'hopeless'):
        if why:
            raise why
        return Plans(white)
    own = task.hand(hand)
    late = not all_ and own is not None and own.luck < 1 - SURE
    keep = own._replace(keeps=True) if own and own.luck >= 1 - SURE else None if late or white and own is None else task.hand(hand, True)          # with an item that no new base type could replace nothing can be done at all
    if not (white or own or keep):
        raise why or Cannot('hopeless')
    return Plans(white, own, keep, why, late)


def keep(gear, level, wants, price, base_cost=1., floors=None, hand=None, exact=False):
    """The Plan that never gives the item up; None when there is none."""
    check(gear, level, wants)
    return _Task(gear, level, wants, price, base_cost, floors, exact).hand(hand, True)


def make(gear, level, wants, price, base_cost=1., floors=None):
    """The Plan from a white base type. Raises Cannot."""
    return compare(gear, level, wants, price, base_cost, floors).white


class _Task:
    """One wanted item, and all that is worked out for it."""

    def __init__(self, gear, level, wants, price, base_cost, floors, exact):
        able = ORDINARY + (('desecrated',) if any(price(f'{kind} {bone_of(gear.base.page)}') is not None for kind in ('Gnawed', 'Preserved', 'Ancient')) else ())
        self.gear, self.level, self.price, self.base_cost, self.floors, self.exact = gear, level, price, base_cost, floors, exact
        self.aside = tuple(w for w in wants if w.mod.kind not in able)
        self.wants = [w for w in wants if w not in self.aside]
        self.room, self.spare = gear.base.room, tuple(sum(w.mod.affix == side for w in self.aside) for side in SIDES)
        self.worths = {}                # {the wanted modifier a liquid may give: what every rare item is worth}, from a white base type
        self.first = None               # (Way, Orbs) from a white base type, and what it costs with the weights of the other site
        if not self.wants:
            raise Cannot('aside', self.aside)

    def _orbs(self, limit, site=0, gear=None, **more):
        return Orbs(gear or self.gear, self.level, self.wants, self.price, self.floors, limit, site, exact=self.exact, spare=self.spare, **more)

    def _crafted(self):
        """Numbers of the wanted modifiers that a liquid emotion could give, None first."""
        wants = [w for side in SIDES for w in self.wants if w.mod.affix == side]
        return [None] + [i for i, w in enumerate(wants) if any(kind == 'liquid' for _, kind in gives(self.gear, w, self.level))]

    def _solve(self, crafted=None, only=None):
        """The best (Way, Orbs) from a white base type. What costs more than the whole way can never be a part of it, so little has to be looked at in the beginning."""
        limit, found = CHEAP, None
        while True:
            orbs = self._orbs(limit, plain=True, crafted=crafted, only=only)
            way = from_white(orbs, self.base_cost)
            if way and way.trouble <= limit or limit >= DEAR:
                break
            limit = min(DEAR, way.trouble if way else 30 * limit)
        full = self._orbs(way.trouble if way else DEAR, crafted=crafted, only=only)
        if len(full.locks) > 1 or len(full.darks) > 1:
            other = from_white(full, self.base_cost, (way, orbs.worth[0, 0]) if way else None)
            self.worths[crafted] = full.worth, min(w.trouble for w in (way, other) if w) if way or other else 0.
            if other and (not way or other.trouble < way.trouble):
                return other, full
        return way, orbs

    def white(self):
        """The Plan from a white base type."""
        board = Board(self.gear.mods, self.wants, self.room, self.level)
        for i, w in enumerate(board.wants):
            side, n = board.where(i)
            s = board.sides[side]
            if not gives(self.gear, w, self.level) and not any(s.adds(f)[s.empty, s.after(s.empty, n, OK)] for f in (0, 35, 50)) and not (w.mod.kind == 'desecrated' and s.offers(0, s.empty)[n]):
                either = next((m.by for m in self.gear.mods if m.by and m.kind != 'desecrated' and m.text == w.mod.text and sum(o.by == m.by and o.kind == m.kind for o in self.gear.mods) > 1), '')
                raise Cannot(*('either', w, either) if either else ('never', w))
        tries = [self._solve(i) for i in self._crafted()]
        way, orbs = min(tries, key=lambda t: t[0].trouble if t[0] else float('inf'))
        if way is None:
            raise Cannot('hopeless', tuple(sorted(set().union(*(o.lost for _, o in tries)), key=lambda n: (n.split()[0] in ('Greater', 'Perfect', 'Omen'), 'Transm' not in n, n))))         # the plain ones first
        few = self._few(way)
        for only in few:
            simple, less = self._solve(orbs.crafted, only)
            if simple and simple.trouble < SIMPLE * way.trouble:
                way, orbs = simple, less
                break
        self.first = way, orbs
        plan = self._tell(way, orbs, None)
        self.first = way, orbs, plan.costs[1]
        return plan

    @staticmethod
    def _few(way):
        """Sets of the most important things. A plan with a dozen different orbs is hard to follow, and with fewer of them it is often hardly more expensive."""
        worth = {}
        for act, times in way.uses.items():
            worth[act.uses] = worth.get(act.uses, 0) + times * (act.cost / way.cost + 1 / sum(way.uses.values()))
        many = len({a.uses for a, n in way.uses.items() if n > RARELY * way.bases}) > 6
        return [set(sorted(worth, key=worth.get)[-n:]) for n in (6, 9)] if many else []

    def hand(self, hand, keep=False):
        """The Plan with an item the player has, or None. keep: it is never given up."""
        there = [w for w in self.aside if any(_good(w, mod, level) for mod, level, _ in hand.mods)]
        if there:                       # no orb gives it, but this item has it already: here it is one more modifier, and nothing that might take it away is used, if there is another way
            task = copy.copy(self)
            task.wants, task.aside, task.worths = [*self.wants, *there], tuple(w for w in self.aside if w not in there), {}
            task.spare = tuple(sum(w.mod.affix == side for w in task.aside) for side in SIDES)
            plan = task.hand(hand, True)
            for rarer in RARER if self.first and not plan and not keep else ():         # a new base type is no match for it, and nobody knows how much worse it is
                way = self.first[0]
                task.first = way._replace(trouble=rarer * way.trouble + CHEAP), *self.first[1:]
                plan = task.hand(hand)
                if not plan or plan.luck >= FAIR:
                    break
            return plan and plan._replace(only=tuple(i for i, w in enumerate(plan.wants) if w in there))
        white = self.first and self.first[0]
        if not keep and not white:
            return None
        gear, item, lock, dark, room, lowest = self._place(hand)
        if item is None:
            return None
        best = None
        for crafted in [None] if any(mark == 'crafted' for *_, mark in hand.mods) else self._crafted():           # an item has only one crafted modifier
            limit = DEAR if keep else white.trouble
            way = None
            for only in (None, 'few'):
                if only and not way:
                    break
                for some in [None] if only is None else self._few(way):
                    orbs = self._orbs(limit, gear=gear, lock=lock, dark=dark, room=room, crafted=crafted, only=some, fractures=not keep)          # a Fracturing Orb may lock a wrong one, and then the item is lost
                    now = from_item(orbs, item, None if keep else white, lowest, self._near(crafted, white) if gear is self.gear and room is None and not keep else None)
                    if now and (way is None or now.trouble < SIMPLE * way.trouble):
                        way, orbs_ = now, orbs
                        break
            if way and (best is None or way.trouble < best[0].trouble):
                best = way, orbs_, (gear, lock, dark, room, crafted, lowest)
        return best and self._tell(*best[:2], item, keep, best[2])

    def _near(self, crafted, white):
        """What every rare item is worth, from the white base type. It was worked out for the cheapest way of all; the plan that is shown may be up to SIMPLE dearer, and then giving up costs so much more."""
        worth, trouble = self.worths.get(crafted, (None, 0.))
        return None if worth is None else worth + max(0., white.trouble - trouble)

    def _place(self, hand):
        """(Gear, item, locked, desecrated, room, what is left of it for Omen of Whittling) for the item in hand; item None: the wanted item cannot be made of it."""
        gear, room = self.gear, None
        wants = [w for side in SIDES for w in self.wants if w.mod.affix == side]
        for mod, level, mark in hand.mods:
            near = next((i for i, w in enumerate(wants) if w.mod.affix == mod.affix and set(w.mod.groups) & set(mod.groups)), None)
            if mark == 'fractured' and (near is None or not _good(wants[near], mod, level)):
                if near is not None or self.exact:
                    return None, None, None, None, None, None               # it can never go, and keeps a wanted one away, or nothing else was to be on the item
                room = tuple(r - (side == mod.affix) for side, r in zip(SIDES, self.room))
                gear = gear._replace(mods=tuple(m for m in gear.mods if not (m.affix == mod.affix and set(m.groups) & set(mod.groups))))
                if sum(w.mod.affix == mod.affix for w in (*wants, *self.aside)) > room[SIDES.index(mod.affix)]:
                    return None, None, None, None, None, None
        lock = dark = None

        def place(mods):
            nonlocal lock, dark
            board = Board(gear.mods, self.wants, room or self.room, self.level)
            have, others = [[NO] * len(s.wants) for s in board.sides], [0, 0]
            for mod, level, mark in mods:
                side = SIDES.index(mod.affix)
                i = next((i for i, w in enumerate(board.sides[side].wants) if set(w.mod.groups) & set(mod.groups)), None)
                number = None if i is None else i + side * len(board.sides[0].wants)
                good = i is not None and _good(board.sides[side].wants[i], mod, level)
                if mark == 'fractured':
                    if not good:
                        continue                # it is not counted: there is just less room
                    lock = number
                if mark == 'desecrated':
                    dark = number if good else mod.affix if i is None or have[side][i] != NO else (LOW, number)
                if i is None or have[side][i] != NO:
                    others[side] += 1
                else:
                    have[side][i] = OK if good else LOW
            at = [s.at.get((tuple(h), o)) for s, h, o in zip(board.sides, have, others)]
            return None if None in at else tuple(at)

        at = place(hand.mods)
        if at is None:
            return None, None, None, None, None, None
        stage = hand.rarity if hand.rarity in (NORMAL, MAGIC) else (lock, dark)
        free = sorted((m for m in hand.mods if m[2] != 'fractured'), key=lambda m: m[1])
        lowest = None
        if hand.rarity == RARE and free and free[0][1] and (len(free) < 2 or free[0][1] < free[1][1]):          # level 0: nobody knows it
            was = dark
            left = place([m for m in hand.mods if m is not free[0]])
            lowest = left and ((lock, None if free[0][2] == 'desecrated' else was), *left)
            dark = was
        return gear, (stage, *at), lock, dark, room, lowest

    def _tell(self, way, orbs, item, keeps=False, extra=None):
        """The Plan for a Way. item: the one it begins with, None for a white base type."""
        gear, lock, dark, room, crafted, lowest = extra or (None, None, None, None, orbs.crafted, None)
        others = self._orbs(orbs.limit, 1, gear, lock=lock, dark=dark, room=room, crafted=crafted, only=orbs.only, plain=len(orbs.locks) == 1 and len(orbs.darks) == 1, fractures=len(orbs.locks) > 1)
        if item is None:
            other = again(others, way, self.base_cost)
        else:
            other = again(others, way, 0., NOTHING if keeps else self.first[0]._replace(cost=min(self.first[2], 1e9)), lowest)
        stuck = (0, 0) if room is None else tuple(r - now for r, now in zip(self.room, room))          # a modifier nobody wants is locked on the item: the player sees it there, so it is counted

        def look(i):
            l = _look(orbs, i)
            return l._replace(others=tuple(o + k for o, k in zip(l.others, stuck)))
        n, looks = len(orbs.board.wants), [look(i) for i in way.items]
        second = {i: k for k, i in enumerate(other.items)} if other else {}

        # where the item usually is after so many orbs: only to put the steps into an order
        when, now = {}, {0: 1.}
        for turn in range(80):
            later = {}
            for i, chance in now.items():
                act = way.acts[i]
                if act not in (None, True) and chance > 1e-9:
                    c, sum_ = when.get(act, (0., 0.))
                    when[act] = c + chance, sum_ + turn * chance
                    for to, share in way.leads[i].items():
                        later[to] = later.get(to, 0.) + chance * share
            now = later

        steps = []
        own = {}                # {Act: how often with this item}, without what comes after it is given up
        for act, often in zip(way.acts, way.visits):
            if act not in (None, True):
                own[act] = own.get(act, 0.) + float(often)
        for act in sorted(own, key=lambda a: (a != way.acts[0], when[a][1] / when[a][0] if a in when else 99)):          # what to do first comes first, even when it is done again later
            seen, hits, better, leads, have, lack = 0., np.zeros(n), [0., 0.], {}, set(range(n)), set(range(n))
            for i, a in enumerate(way.acts):
                often, before = float(way.visits[i]), looks[i]
                if a != act or often <= 1e-9:
                    continue
                seen += often
                have &= set(before.have)
                lack -= set(before.have)
                for to, chance in way.leads[i].items():
                    better[0] += often * chance * _further(before, looks[to])
                    then = way.acts[to]
                    leads[then] = leads.get(then, 0.) + often * chance
                    hits[list(set(looks[to].have) - set(before.have))] += often * chance
                lost = 1 - sum(way.leads[i].values())
                if lost > 1e-9:
                    leads[None] = leads.get(None, 0.) + often * lost
                k = second.get(way.items[i])
                row = other.leads[k] if k is not None else None
                better[1] += often * (sum(chance * _further(before, look(other.items[to])) for to, chance in row.items()) if row is not None
                                      else sum(chance * _further(before, looks[to]) for to, chance in way.leads[i].items()))
            if seen > RARELY:
                steps.append(Step(act, tuple(sorted(have)), tuple(sorted(lack)), tuple((i, float(h / seen)) for i, h in enumerate(hits) if h > 1e-9), tuple(float(b / seen) for b in better),
                                  tuple(sorted(((float(c / seen), a) for a, c in leads.items()), key=lambda x: -x[0])), way.uses[act]))
        count = sum(float(v) for v, a in zip(way.visits, way.acts) if a is not True)
        cases = {}
        for look, act, often in zip(looks, way.acts, way.visits):
            if act is not True and often > 1e-9:
                cases[look, act] = cases.get((look, act), 0.) + float(often) / count
        shopping = {}
        for act, times in way.uses.items():
            for name in act.uses:
                shopping[name] = shopping.get(name, 0) + times
        return Plan(self.gear.base.name, self.level, tuple(orbs.board.wants), self.aside, tuple(steps), tuple(sorted((Case(*k, share) for k, share in cases.items()), key=lambda c: -c.share)), way.cost,
                    (way.cost, other.cost if other else float('inf')), way.spread, way.luck, way.bases, self.base_cost, tuple(sorted(((name, times, self.price(name)) for name, times in shopping.items()), key=lambda x: -x[1] * x[2])),
                    tuple(sorted(orbs.lost)), way.clicks, looks[0] if item else None, keeps, way.acts[0], sum(chance * _further(looks[0], looks[to]) for to, chance in way.leads[0].items()))


def _good(want, mod, level):
    """Is a modifier as good as the wanted one? The same one may be known by two ways, such as an orb and an essence."""
    same = mod == want.mod or mod.affix == want.mod.affix and mod.text == want.mod.text and set(mod.groups) & set(want.mod.groups)
    return bool(same) and level >= want.level


def _look(orbs, item):
    """The Look of an item."""
    stage, p, s = item
    sides = orbs.board.sides
    both = sides[0].states[p][0] + sides[1].states[s][0]
    lock, dark = stage if stage not in (NORMAL, MAGIC) else (None, None)
    if isinstance(dark, tuple):
        dark = SIDES[orbs.board.where(dark[1])[0]]
    return Look(stage if stage in (NORMAL, MAGIC) else RARE if lock is None else lock, tuple(i for i, h in enumerate(both) if h == OK), tuple(i for i, h in enumerate(both) if h == LOW),
                (sides[0].states[p][1], sides[1].states[s][1]), dark)


def _further(a, b):
    """Is item b nearer to the end than a?"""
    spare = [len(x.low) + sum(x.others) for x in (a, b)]
    return set(a.have) <= set(b.have) and (len(b.have) > len(a.have) or spare[1] < spare[0] or isinstance(b.stage, int) and a.stage == RARE)
