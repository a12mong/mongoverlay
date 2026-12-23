"""The cheapest way to an item: what to do with it in each condition (see orbs.py), and what that costs on average.

Whatever goes wrong, a new base type can be bought and everything begins again.  So the average cost of the whole is known
once it is known how much is spent on one base type and how often it ends with a new start.  Howard's method: work out
what the present choices cost, choose again in each condition what is cheapest by that, until nothing changes.

The same is done for an item the player already has.  Giving it up then costs what the way from a white base costs.
"""
from typing import NamedTuple

import numpy as np

from .orbs import MAGIC, NORMAL, RARE

HOPELESS = 1e9                  # ex; what costs more than this on average is out of reach
ROUNDS = 60
FIRST, NEAR, MORE = 14, 5, 3    # steps to look ahead in the first round, there when much is known already, and in each later round
EVERY = 4                       # all orbs are looked at only in each fourth step, and in the last one; in the others only those that were of use before
ENOUGH = 3e-4                   # when a round makes it cheaper by less than this share, it is the last one
EFFORT, FETCH = .5, 1.5         # ex: the trouble of using an orb once, and of getting a new base type. It keeps plans from asking for hundreds of tries to save a little, and is part of no cost that is shown
DEAR = 1e5, 1e7, HOPELESS       # ex: what giving up an item costs when it is not to be given up; the later ones only when that was not enough
SETTLED, LONG = 1e-4, 150       # then the present choices are followed until no item changes its worth by more than this share, but for no more steps than that
MANY = 700                      # conditions from which on the equations are solved step by step instead of all at once
PATIENCE = 2                    # rounds without a better way before the search ends
DONE, GIVE_UP = -2, -1
TROUBLE, MONEY, GONE, CLICKS = range(4)


class Way(NamedTuple):
    """What was found out."""
    cost: float                 # Exalted Orbs on average until the item is done
    spread: float               # the standard deviation of that
    trouble: float              # the cost with the trouble it is: what two ways are compared by
    luck: float                 # the chance that the first item is not given up
    bases: float                # how many base types are bought on average
    clicks: float               # how many times something is used on average
    items: list                 # every condition that comes up, the first one is the beginning: (stage, prefixes, suffixes) as in orbs.py
    acts: list                  # what to do in each: an Act, None: give up, True: it is done
    leads: list                 # for each: {place in items: chance}; what is missing to 1 means that the item is lost
    visits: np.ndarray          # how often each comes up with one item
    uses: dict                  # {Act: how often it is used on average}
    picks: dict                 # {stage: numbers of the best choices} for every item there can be


def _better(orbs, rare, again, some=None):
    """One step more is looked ahead: (what every rare item is worth then, number of the best thing to do with it). some: numbers of the only things that are looked at."""
    best, pick = np.full(rare.shape, float(again)), np.full(rare.shape, GIVE_UP)
    for k in range(len(orbs.rare)) if some is None else some:
        act, where, back = orbs.rare[k]
        q = np.where(where, back(rare, again) + act.cost + EFFORT, np.inf)
        less = q < best * (1 - 1e-9)
        best, pick = np.where(less, q, best), np.where(less, k, pick)
    return np.where(orbs.done, 0., np.where(orbs.ok, best, again)), np.where(orbs.done, DONE, pick)


def _early(orbs, stage, after, again):
    """The same for normal or magic items. after: {stage: what its items are worth}."""
    shape = orbs.board.shape
    best, pick = np.full(shape, float(again)), np.full(shape, GIVE_UP)
    for k, (act, where, steps, to) in enumerate(orbs.early[stage]):
        q = np.where(where, orbs.before(act, steps, after[to]) + act.cost + EFFORT, np.inf)
        less = q < best * (1 - 1e-9)
        best, pick = np.where(less, q, best), np.where(less, k, pick)
    done = orbs.magic if stage == MAGIC else False
    return np.where(done, 0., best), np.where(done, DONE, pick)


def _choose(orbs, rare, again, sweeps):
    """(what rare items are worth, what magic ones are worth, {stage: numbers of the best choices})"""
    for n in range(sweeps):
        whole = n == sweeps - 1 or orbs.useful is None or n and n % EVERY == 0
        rare, best = _better(orbs, rare, again, None if whole else orbs.useful)
        if whole:
            orbs.useful = [int(k) for k in np.unique(best) if k >= 0]
    after = {RARE: rare[0, 0], MAGIC: np.where(orbs.magic, 0., again)}
    for _ in range(4):                      # an item stays magic for a few steps at most
        after[MAGIC], magic = _early(orbs, MAGIC, after, again)
    return rare, after[MAGIC], {RARE: best, MAGIC: magic, NORMAL: _early(orbs, NORMAL, after, again)[1]}


def follow(orbs, picks, start, first=None):
    """(items, acts, leads) as in Way for these choices. first: (Act, {item: chance}) for the item that the player has, when more is known about it than its condition."""
    index, items, acts, leads = {}, [start], [], []
    if first is None:
        index[start] = 0
    known = orbs.__dict__.setdefault('known', {})           # what an orb does to an item never changes
    n = 0
    while n < len(items):
        item = items[n]
        if n == 0 and first is not None:
            act, after = first
        else:
            stage = item[0]
            early = stage in orbs.early
            k = int(picks[stage][item[1:]] if early else picks[RARE][orbs.number(item)])
            act = True if k == DONE else None if k == GIVE_UP else (orbs.early[stage] if early else orbs.rare)[k][0]
            after = {}
            if k >= 0:
                after = known.get((early, k, item))
                if after is None:
                    after = known[early, k, item] = orbs.use(act, item)
        row = {}
        for to, chance in after.items():
            if chance > 1e-13:
                if to not in index:
                    index[to] = len(items)
                    items.append(to)
                row[index[to]] = row.get(index[to], 0.) + chance
        acts.append(act)
        leads.append(row)
        n += 1
    return items, acts, leads


def _solved(leads, right, back=False):
    """x = right + P x, where P holds the chances of `leads`; back: with P turned round.

    Choices that go round in a circle for ever, as they may before the values are right, have no answer: then it is as if each step ended it once in a billion times, which is dear enough never to be chosen in the end."""
    if len(leads) > MANY and any(leads):
        at, to, share = (np.array(c) for c in zip(*((i, j, chance) for i, row in enumerate(leads) for j, chance in row.items())))
        at, to = (to, at) if back else (at, to)
        out = [_steps(lambda x: x - np.bincount(at, share * x[to], len(leads)), b) for b in (right.T if right.ndim > 1 else right[None])]
        if all(x is not None for x in out):
            return np.array(out).T if right.ndim > 1 else out[0]
    left = np.eye(len(leads))
    for i, row in enumerate(leads):
        for j, chance in row.items():
            left[(j, i) if back else (i, j)] -= chance
    try:
        return np.linalg.solve(left, right)
    except np.linalg.LinAlgError:
        return np.linalg.solve(left + 1e-9 * np.eye(len(left)), right)


def _steps(times, right, most=300, rounds=20):
    """x with times(x) = right, found step by step (GMRES), or None. From each condition an item can only come to a few others: the whole table would be hundreds of MB large and nearly empty."""
    x, size = np.zeros(len(right)), np.linalg.norm(right)
    for _ in range(rounds):
        rest = right - times(x)
        far = np.linalg.norm(rest)
        if far <= 1e-11 * size:
            return x
        ways, table, turns, goal = np.zeros((most + 1, len(right))), np.zeros((most + 1, most)), np.zeros((most, 2)), np.zeros(most + 1)
        ways[0], goal[0] = rest / far, far
        for k in range(most):
            w = times(ways[k])
            for _ in 'ab':
                h = ways[:k + 1] @ w
                w = w - h @ ways[:k + 1]
                table[:k + 1, k] += h
            table[k + 1, k] = long = np.linalg.norm(w)
            if long > 1e-14:
                ways[k + 1] = w / long
            for i, (c, s) in enumerate(turns[:k]):
                table[i, k], table[i + 1, k] = c * table[i, k] + s * table[i + 1, k], c * table[i + 1, k] - s * table[i, k]
            both = np.hypot(table[k, k], table[k + 1, k])
            if not both:
                return None
            c, s = turns[k] = table[k, k] / both, table[k + 1, k] / both
            table[k, k], table[k + 1, k], goal[k], goal[k + 1] = both, 0., c * goal[k], -s * goal[k]
            if abs(goal[k + 1]) <= 1e-12 * size:
                break
        x = x + np.linalg.solve(table[:k + 1, :k + 1], goal[:k + 1]) @ ways[:k + 1]
    return None


def judge(acts, leads):
    """[TROUBLE, MONEY, GONE, CLICKS] on average from each item on, until it is done or given up"""
    right = np.zeros((len(acts), 4))
    for i, (act, row) in enumerate(zip(acts, leads)):
        if act is None:
            right[i, GONE] = 1
        elif act is not True:
            lost = 1 - sum(row.values())
            right[i] = act.cost + EFFORT, act.cost, lost if lost > 1e-9 else 0, 1
    return _solved(leads, right)


def _way(picks, acts, leads, items, x, base_cost, white=None):
    """The Way for these choices. white: the Way from a white base that follows when the item is given up; None: this is that way itself."""
    gone = min(1., float(x[0, GONE]))
    money, first = np.array([a.cost if a not in (None, True) else 0. for a in acts]), np.zeros(len(acts))
    first[0] = 1
    visits = _solved(leads, first, True)
    if white is None:
        cost, trouble, bases, clicks = ((base_cost + x[0, MONEY]) / (1 - gone), (base_cost + FETCH + x[0, TROUBLE]) / (1 - gone), 1 / (1 - gone), x[0, CLICKS] / (1 - gone))
        mean, share = cost, 1 / (1 - gone)
    else:
        cost, trouble, bases, clicks = (x[0, k] + gone * v for k, v in ((MONEY, white.cost), (TROUBLE, white.trouble), (GONE, white.bases - 1), (CLICKS, white.clicks)))
        mean, share = white.cost, 1.
    # the average of the squared cost, by the same equations
    lost = np.array([1. if a is None else 0. if a is True else max(0., 1 - sum(row.values())) for a, row in zip(acts, leads)])
    whole = _solved(leads, money + lost * mean)
    square = float(visits @ (money * (2 * whole - money)))
    if white is None:
        square = (base_cost ** 2 + 2 * base_cost * (cost - base_cost) + square) / (1 - gone)
    else:
        square += gone * (white.spread ** 2 + white.cost ** 2)
    uses = {} if white is None else {a: v * gone for a, v in white.uses.items() if gone > 1e-9}
    for act, often in zip(acts, visits):
        if act not in (None, True):
            uses[act] = uses.get(act, 0.) + float(often) * share
    return Way(float(cost), max(0., square - float(cost) ** 2) ** .5, float(trouble), 1 - gone, float(bases), float(clicks), items, acts, leads, visits, {a: v for a, v in uses.items() if v > 1e-9}, picks)


def _exact(orbs, rare, items, x, again):
    """What was worked out exactly goes back among the estimates."""
    rare = np.minimum(rare, again)
    for item, row in zip(items, x):
        if item[0] not in orbs.early:
            at = orbs.number(item)
            rare[at] = min(rare[at], row[TROUBLE] + row[GONE] * again)
    return rare


def from_white(orbs, base_cost, guess=None):
    """The cheapest Way from a white base type, or None. guess: what (a Way, rare items) are worth when fewer things can be done with them; that saves most of the time.
    Afterwards orbs.worth says what every rare item is worth."""
    start = NORMAL, *orbs.board.empty
    again, best = guess[0].trouble if guess else HOPELESS, None
    rare = np.where(orbs.done, 0., np.minimum(guess[1], again) if guess else again)
    for turn in range(ROUNDS):
        rare, _, picks = _choose(orbs, rare, again, MORE if turn else NEAR if guess else FIRST)
        items, acts, leads = follow(orbs, picks, start)
        x = judge(acts, leads)
        luck = 1 - x[0, GONE]
        if luck < 1e-12:                    # it takes more steps than were looked ahead, or cannot be
            if turn > 3:
                break
            continue
        now = (base_cost + FETCH + x[0, TROUBLE]) / luck
        if best is None or now < best[0]:
            best = now, picks, acts, leads, items, x
        if now > again * (1 - ENOUGH):
            break
        again = min(again, now)
        rare = _exact(orbs, rare, items, x, again)
    orbs.worth = rare
    return None if best is None or best[0] >= HOPELESS / 10 else _way(*best[1:], base_cost)


def from_item(orbs, item, white=None, lowest=None, near=None):
    """The cheapest Way with an item the player has, or None. white: the Way to take when it is given up; None: it is never given up.
    lowest: what is left of the item when its modifier with the lowest level is gone, for Omen of Whittling. near: what every rare item is worth, from a white base type with the same orbs."""
    if orbs.finished(item):
        return _way({}, [True], [{}], [item], np.zeros((1, 4)), 0., white or NOTHING)
    if white:
        near = np.minimum(near, white.trouble) if near is not None and near.shape == orbs.ok.shape else None
        return _way(*_with_item(orbs, item, white.trouble, lowest, near)[1:], 0., white)
    # Giving up is made so dear that it is never worth it, but not dearer than need be: what it costs hides what everything else costs
    for dear in DEAR:
        found = _with_item(orbs, item, dear, lowest, settle=True)
        if found[5][0, GONE] <= 1e-9:
            return _way(*found[1:], 0., NOTHING)
    return None


def _settle(orbs, rare, again):
    """What rare items are worth when only the orbs of the present choices are used, until that hardly changes any more. So items off the usual way are known as well as those on it: else a better way through them is never seen."""
    for _ in range(LONG):
        new = np.minimum(_better(orbs, rare, again, orbs.useful)[0], rare)
        change = float(np.max((rare - new) / np.maximum(new, 1)))
        rare = new
        if change < SETTLED:
            break
    return rare


def _with_item(orbs, item, again, lowest, near=None, settle=False):
    """(what it is worth, picks, acts, leads, items, what judge() says) of the best way with an item. again: what it costs to give it up. settle: take the time to know all items well."""
    rare, best, idle = np.where(orbs.done, 0., again if near is None else near), None, 0
    for turn in range(ROUNDS):
        rare, magic, picks = _choose(orbs, rare, again, MORE if turn else FIRST if near is None else NEAR)
        if settle:
            rare, magic, picks = _choose(orbs, _settle(orbs, rare, again), again, 1)
        # the first step is chosen by itself: about this one item more is known
        ways = [(again * (1 + ENOUGH), None, {})]          # a plan from a white base type is only this exact: what it goes on with is not given up here for less
        early = item[0] in orbs.early
        for act, where, *_ in orbs.early[item[0]] if early else orbs.rare:
            known = act.kind == 'whittle' and lowest
            if known or where[item[1:] if early else orbs.number(item)]:
                after = orbs.after(act, lowest) if known else orbs.use(act, item)
                worth = sum(chance * float(magic[to[1:]] if to[0] == MAGIC else rare[orbs.number(to)]) for to, chance in after.items())
                ways.append((worth + act.cost + EFFORT + (1 - sum(after.values())) * again, act, after))
        _, act, after = min(ways, key=lambda w: w[0])
        items, acts, leads = follow(orbs, picks, item, (act, after))
        x = judge(acts, leads)
        now = float(x[0, TROUBLE] + x[0, GONE] * again)
        idle = 0 if best is None or now < best[0] * (1 - ENOUGH) else idle + 1
        if best is None or now < best[0]:
            best = now, picks, acts, leads, items, x
        if idle >= PATIENCE:
            break
        rare = _exact(orbs, rare, items[1:], x[1:], again)
    return best


NOTHING = Way(0., 0., 0., 0., 1., 0., [], [], [], None, {}, {})


def again(orbs, way, base_cost=0., white=None, lowest=None):
    """The same Way with other weights: orbs are those of the other site. None when it never leads to the end with them. white, lowest: as in from_item, for an item the player has."""
    first, act = None, way.acts[0]
    if white is not None:
        if act is True:
            return way
        first = act, {} if act is None else orbs.after(act, lowest) if act.kind == 'whittle' and lowest else orbs.use(act, way.items[0])
    items, acts, leads = follow(orbs, way.picks, way.items[0], first)
    x = judge(acts, leads)
    return _way(way.picks, acts, leads, items, x, base_cost, white) if white is not None or x[0, GONE] < 1 - 1e-12 else None
