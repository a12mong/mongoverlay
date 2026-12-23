"""What an orb does to an item, in numbers.

An item is looked at only as far as it matters for what is wanted.  For the prefixes, and in the same way for the suffixes,
a state says for each wanted modifier whether it is there (OK), missing (NO), or kept away by a lesser tier or another
modifier of its group (LOW), and how many others there are.  With at most three of each that makes at most 54 states a side.

What adds a modifier goes from state to state with the weights of the modifiers; what removes one takes each with the same
chance.  Both are small tables for each side.  What the orbs do with them is written in orbs.py.
"""
import itertools
import math
from typing import NamedTuple

import numpy as np

from .mods import Mod, weight

NO, OK, LOW = 0, 1, 2
SIDES = 'prefix', 'suffix'
CHOICES = 3                     # the Well of Souls offers this many modifiers


class Want(NamedTuple):
    mod: Mod
    level: int          # the least tier that will do, as the item level it needs


def able(mod, level, floor):
    """The tiers an orb can give on an item of this level. Its least modifier level holds for a modifier only as long as that leaves any tier of it."""
    tiers = [t for t in mod.tiers if t.level <= level]
    return [t for t in tiers if t.level >= floor] or tiers[:1]          # tiers begin with the best one


def _left(weights, most):
    """How much of these weights is left on average when none, one, two... of them are on the item already: each keeps its whole group away, and those with a large weight are there more often."""
    v = np.array([w for w in weights if w > 0], float)
    all_ = v.sum()
    out = [float(all_)]
    if most > 0:
        out.append(float((v * (all_ - v)).sum() / all_) if len(v) > 1 else 0.)
    if most > 1:
        rest = all_ - v
        first = v / np.where(rest > 0, rest, 1) / (all_ or 1)           # the chance of one, by what is left after it
        after = rest[:, None] - v
        np.fill_diagonal(after, 0)
        out.append(float((first[:, None] * v * after).sum()) if len(v) > 2 else 0.)
    while len(out) <= most:             # with more than three places: it goes on as it began
        out.append(max(0., out[-1] ** 2 / out[-2]) if out[-2] > 0 else 0.)
    return out


class Side:
    """The prefixes or the suffixes of an item: all states they can be in, and what leads from one to another."""

    def __init__(self, mods, wants, room, level, site, dark=()):
        """mods: what can come up on this side; wants: [Want] of this side; room: how many modifiers fit; dark: what only bones bring."""
        self.wants, self.room = wants, room
        self.states = [(have, other) for have in itertools.product((NO, OK, LOW), repeat=len(wants)) for other in range(room + 1) if sum(map(bool, have)) + other <= room]
        self.at = {s: n for n, s in enumerate(self.states)}
        self.count = np.array([sum(map(bool, have)) + other for have, other in self.states])
        self.good = np.array([all(h == OK for h in have) for have, _ in self.states])
        self.empty = self.at[(NO,) * len(wants), 0]
        self.mods, self.level, self.site, self.dark, self.tables, self.offered = mods, level, site, dark, {}, {}
        self.taken = self._taken()

    def __len__(self):
        return len(self.states)

    def after(self, n, i, what):
        """The state when the wanted modifier `i` (None: any other one) becomes `what`; None when that cannot be."""
        have, other = self.states[n]
        if i is None:
            return self.at.get((have, other + what))
        return self.at.get((have[:i] + (what,) + have[i + 1:], other))

    def adds(self, floor, room=None):
        """[from, to] weights of what an orb with this least modifier level can add."""
        room = self.room if room is None else min(room, self.room)
        if (floor, room) not in self.tables:
            fine, lesser, others = [], [], {}
            for want in self.wants:
                all_of_it = sum(weight(m, t, self.site) for m in self.mods if set(m.groups) & set(want.mod.groups) for t in able(m, self.level, floor))
                own = sum(weight(m, t, self.site) for m in self.mods if m == want.mod for t in able(m, self.level, floor) if t.level >= want.level)
                fine.append(own)
                lesser.append(all_of_it - own)
            groups = {g for w in self.wants for g in w.mod.groups}
            for m in self.mods:
                if not groups & set(m.groups):
                    others[m.groups] = others.get(m.groups, 0) + sum(weight(m, t, self.site) for t in able(m, self.level, floor))
            left = _left(list(others.values()), self.room - 1)
            table = np.zeros((len(self), len(self)))
            for n, (have, other) in enumerate(self.states):
                if self.count[n] < room:
                    for i, h in enumerate(have):
                        if h == NO:
                            table[n, self.after(n, i, OK)] += fine[i]
                            table[n, self.after(n, i, LOW)] += lesser[i]
                    table[n, self.after(n, None, 1)] += left[other]
            self.tables[floor, room] = table
        return self.tables[floor, room]

    def _taken(self):
        """{which wanted modifier is locked, or None: [from, to] how many modifiers there are to take away}."""
        out = {}
        for lock in (None, *range(len(self.wants))):
            table = out[lock] = np.zeros((len(self), len(self)))
            for n, (have, other) in enumerate(self.states):
                for i, h in enumerate(have):
                    if h != NO and i != lock:
                        table[n, self.after(n, i, NO)] += 1
                if other:
                    table[n, self.after(n, None, -1)] += other
        return out

    def given(self, i):
        """[from] the state after a modifier is added for certain, -1 where it cannot be."""
        return np.array([self.after(n, i, OK) if self.count[n] < self.room and have[i] == NO else -1 for n, (have, _) in enumerate(self.states)])

    def drop(self, i):
        """[from, to] when the wanted modifier `i` is taken away."""
        table = np.zeros((len(self), len(self)))
        for n, (have, _) in enumerate(self.states):
            if have[i] == OK:
                table[n, self.after(n, i, NO)] = 1
        return table

    def offers(self, floor, n, twice=False):
        """The chance of each wanted modifier to be among those that the Well of Souls offers for an item in state n.

        The game does not say how often each is offered: every kind counts the same here, and its tier by the usual weights. twice: the player may have all of them drawn once more."""
        there = {g for h, w in zip(self.states[n][0], self.wants) if h != NO for g in w.mod.groups}
        other = self.states[n][1]           # each of them keeps its own kind away, too
        key = floor, frozenset(there), other
        if key not in self.offered:
            kinds = [(m, [(t, weight(m, t, self.site)) for t in m.tiers if floor <= t.level <= self.level]) for m in (*self.mods, *self.dark) if not there & set(m.groups)]
            kinds = [(m, tiers) for m, tiers in kinds if tiers]
            wanted = {g for w in self.wants for g in w.mod.groups}
            usual = {m: sum(weight(m, t, self.site) for t in m.tiers if t.level <= self.level) for m in self.mods if not wanted & set(m.groups)}
            share = sum(usual.get(m, 0) for m, _ in kinds) / (sum(usual.values()) or 1)           # one that nobody wants, and that is on the item, is with this chance one that would have been offered
            chance = sum(math.comb(other, k) * share ** k * (1 - share) ** (other - k) * min(1., CHOICES / max(1, len(kinds) - k)) for k in range(other + 1))
            self.offered[key] = [sum(chance * sum(w for t, w in tiers if t.level >= want.level) / sum(w for _, w in tiers) for m, tiers in kinds if m == want.mod) for want in self.wants]
        return [1 - (1 - c) ** 2 if twice else c for c in self.offered[key]]


class Board:
    """All states of an item: [prefixes, suffixes]."""

    def __init__(self, mods, wants, room, level, site=0):
        normal = [m for m in mods if m.kind == 'normal' and any(t.level <= level for t in m.tiers)]
        self.wants = [w for side in SIDES for w in wants if w.mod.affix == side]
        self.sides = tuple(Side([m for m in normal if m.affix == side], [w for w in self.wants if w.mod.affix == side], r, level, site, [m for m in mods if m.kind == 'desecrated' and m.affix == side])
                           for side, r in zip(SIDES, room))
        self.shape = tuple(map(len, self.sides))
        self.count = np.add.outer(self.sides[0].count, self.sides[1].count)
        self.good = np.logical_and.outer(self.sides[0].good, self.sides[1].good)
        self.empty = self.sides[0].empty, self.sides[1].empty
        self.magic = np.logical_and.outer(self.sides[0].count < 2, self.sides[1].count < 2)

    def where(self, i):
        """(side, number on that side) of a wanted modifier."""
        first = len(self.sides[0].wants)
        return (0, i) if i < first else (1, i - first)
