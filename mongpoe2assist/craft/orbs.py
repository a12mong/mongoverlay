"""Everything that can be done to an item with orbs, omens, essences and bones, and what comes of it.

A rare item is (lock, dark, prefixes, suffixes): which wanted modifier is locked by a Fracturing Orb, which modifier is
desecrated (the number of a wanted one, the side of one nobody wants, or (LOW, number) for a lesser tier of a wanted one,
which only an item in hand can have), and the states of both sides (see odds.py).  Each orb is written down twice: `back` tells for all items at once
what they are worth before it, from what they are worth after it, and `use` tells for one item what it can become.  The
first finds the best way quickly, the second works out exactly what that way costs; the tests see to it that both say the same.

Whittling, bones, the lock and giving up an item follow the route finder of Affixsmith by ThirstyFishX (MIT, see
THIRD_PARTY.md); the arrays, and that a lesser tier keeps a modifier away, are our own.
"""
from typing import NamedTuple

import numpy as np

from .mods import weight
from .odds import LOW, NO, OK, Board, able

NORMAL, MAGIC, RARE = 'normal', 'magic', 'rare'
GRADES = '', 'Greater ', 'Perfect '
FLOORS = {'Greater Orb of Transmutation': 44, 'Perfect Orb of Transmutation': 70, 'Greater Orb of Augmentation': 44, 'Perfect Orb of Augmentation': 70, 'Greater Regal Orb': 35, 'Perfect Regal Orb': 50,
          'Greater Exalted Orb': 35, 'Perfect Exalted Orb': 50, 'Greater Chaos Orb': 35, 'Perfect Chaos Orb': 50}       # of version 1.0, for when poe2db.tw does not tell
SIDED = {kind: (f'Omen of Sinistral {name}', f'Omen of Dextral {name}') for kind, name in (('regal', 'Coronation'), ('alchemy', 'Alchemy'), ('exalt', 'Exaltation'), ('chaos', 'Erasure'), ('annul', 'Annulment'),
                                                                                         ('perfect', 'Crystallisation'), ('bone', 'Necromancy'))}
TWICE, WHITTLING, LIGHT, ECHOES = 'Omen of Greater Exaltation', 'Omen of Whittling', 'Omen of Light', 'Omen of Abyssal Echoes'
LOCKABLE = 4                    # a Fracturing Orb needs this many modifiers on the item; a desecrated one does not count
USUAL = 35                      # what nobody wants on an item comes from orbs with about this least level: for guessing whether it is lower than a wanted one
ANCIENT, GNAWED = 40, 64        # least level of a modifier an Ancient bone brings, and the highest item level for a Gnawed one
LOCKING = 'Essence of the Breach', 'Potent Liquid Contempt', 'Ancient Potent Liquid Contempt'            # what they give is locked at once


class Act(NamedTuple):
    """Something the player can do."""
    kind: str                   # 'transmute', 'augment', 'regal', 'essence', 'alchemy', 'exalt', 'chaos', 'whittle', 'annul', 'light', 'perfect', 'fracture', 'bone'
    uses: tuple                 # names of the things that are used up
    cost: float                 # of them all, in Exalted Orbs
    floor: int = 0              # the least level of what it adds
    side: int = None            # 0: only prefixes, 1: only suffixes
    want: int = None            # the wanted modifier that it gives for certain
    twice: bool = False         # an exalt adds two; with a bone the choices are drawn a second time
    locks: bool = False         # what it gives is locked


def bone_of(page):
    """What the bones for a kind of item are called; '' when there are none."""
    kind = page.split('_')[0]
    return 'Collarbone' if page in ('Rings', 'Amulets', 'Belts') else 'Cranium' if page in ('Ruby', 'Emerald', 'Sapphire', 'Diamond') else 'Rib' if kind in ('Body', 'Helmets', 'Gloves', 'Boots', 'Foci', 'Bucklers', 'Targes') or page.endswith('_Shields') \
        else '' if page.startswith('Time-Lost') else 'Jawbone'


class Step:
    """A modifier comes or goes: tables of weights for both sides, which decide together which one it is."""

    def __init__(self, tables):
        self.tables, self.rows = tables, [_rows(t) for t in tables]
        self.total = np.add.outer(*(t.sum(1) for t in tables))
        self.can = self.total > 0
        self.share = 1 / np.where(self.can, self.total, 1)
        self.last = (None, None), (None, None)

    def back(self, v):
        """What items are worth before it. Several orbs ask for the same, so the last two answers are kept."""
        for of, out in self.last:
            if of is v:
                return out
        out = (self.tables[0] @ v + v @ self.tables[1].T) * self.share
        self.last = (v, out), self.last[0]
        return out

    def use(self, items):
        out = {}
        for (stage, p, s), chance in items.items():
            chance *= self.share[p, s]
            for to, w in self.rows[0][p]:
                _put(out, (stage, to, s), chance * w)
            for to, w in self.rows[1][s]:
                _put(out, (stage, p, to), chance * w)
        return out


class Give:
    """A wanted modifier comes for certain."""

    def __init__(self, board, i):
        self.side, own = board.where(i)
        self.to = board.sides[self.side].given(own)
        self.table = np.zeros((len(self.to),) * 2)
        self.table[np.flatnonzero(self.to >= 0), self.to[self.to >= 0]] = 1
        self.can = np.broadcast_to(_along(self.to >= 0, self.side), board.shape)

    def back(self, v):
        return self.table @ v if self.side == 0 else v @ self.table.T

    def use(self, items):
        return {(stage, *((int(self.to[p]), s) if self.side == 0 else (p, int(self.to[s])))): chance for (stage, p, s), chance in items.items()}


def _rows(table):
    """[[(to, weight), ...] for each state]"""
    return [[(int(n), float(row[n])) for n in np.flatnonzero(row)] for row in table]


def _put(items, item, chance):
    items[item] = items.get(item, 0.) + chance


def _along(row, side):
    """One number for each state of a side, for the states of both."""
    return row[:, None] if side == 0 else row[None, :]


class Orbs:
    """All that can be done to one kind of item. price(name): Exalted Orbs, None when nobody sells it; limit: what costs more is left out; only: names of what is used, for a plan with few different things.

    ok: [lock, dark, prefixes, suffixes] can there be such an item?  done: is it what is wanted?
    rare: [(Act, where it is possible, back)].  early: {stage: [(Act, where, [Step or Give, ...], the stage it leads to)]} for normal and magic items."""

    def __init__(self, gear, level, wants, price, floors=None, limit=float('inf'), site=0, only=None, exact=False, lock=None, dark=None, room=None, plain=False, crafted=None, spare=(0, 0), fractures=True):
        """exact: nothing that nobody wants may be on it in the end. spare: so many prefixes and suffixes must still have room then, for what no orb gives. lock, dark: what the item that the player has brings along. room: when a modifier nobody wants is locked on it, it leaves less room, and no other can be locked.
        plain: without bones and locks, which make it many times as large; fractures: may a Fracturing Orb be used? crafted: the wanted modifier that a liquid emotion may give; an item has only one crafted modifier."""
        self.board = b = Board(gear.mods, wants, room or gear.base.room, level, site)
        self.gear, self.level, self.price, self.floors, self.limit, self.only = gear, level, price, floors or {}, limit, only
        self.lost, self.adds, self.wells, self.crafted, self.useful, n = set(), {}, {}, crafted, None, len(b.wants)          # useful: see solve.py
        self.bones = [] if plain else self._bones(gear.base.page, level)
        lockable = room is None and not plain and fractures and self._act('fracture', 'Fracturing Orb')
        locking = room is None and not plain and any(name in LOCKING for w in b.wants for name, _ in gives(gear, w, level))
        self.locks = (None, *range(n)) if lockable or locking or lock is not None else (None,)
        self.darks = (None, 'prefix', 'suffix', *range(n), *([dark] if isinstance(dark, tuple) else ())) if self.bones or dark is not None else (None,)
        self.have = [np.broadcast_to(_along(np.array([have[i] == OK for have, _ in b.sides[s].states]), s), b.shape) for s, i in map(b.where, range(n))]
        others = [np.array([o for _, o in s.states]) for s in b.sides]
        everywhere, strange = np.ones(b.shape, bool), [np.broadcast_to(_along(o > 0, s), b.shape) for s, o in enumerate(others)]
        locks = [everywhere if i is None else self.have[i] for i in self.locks]
        lesser = [np.broadcast_to(_along(np.array([have[i] == LOW for have, _ in b.sides[s].states]), s), b.shape) for s, i in map(b.where, range(n))]
        darks = [everywhere if d is None else strange[d == 'suffix'] if isinstance(d, str) else lesser[d[1]] if isinstance(d, tuple) else self.have[d] for d in self.darks]
        self.ok = np.array([[a & c & (i is None or i != d) for d, c in zip(self.darks, darks)] for i, a in zip(self.locks, locks)])
        self.fine = b.good & np.logical_and.outer(*(o == 0 for o in others)) if exact else b.good
        self.fine = self.fine & np.logical_and.outer(*(s.count <= s.room - n for s, n in zip(b.sides, spare)))
        self.done, self.magic = self.ok & self.fine, self.fine & b.magic & (sum(spare) == 0)        # what no orb gives needs a rare item
        self.free = [np.broadcast_to(_along(s.count < s.room, n), b.shape) for n, s in enumerate(b.sides)]
        self._removals()
        self.rare, self.early, self.gifts = [], {NORMAL: [], MAGIC: []}, [Give(b, i) for i in range(n)]
        self._early()
        self._late(lockable)

    # names, prices

    def _act(self, kind, *uses, **more):
        """The Act, or None when it cannot be had, is too dear, or adds nothing that this item could have: its least level is above that of the item."""
        costs = [self.price(u) for u in uses]
        self.lost.update(u for u, c in zip(uses, costs) if c is None)
        if None in costs or sum(costs) > self.limit or self.only is not None and uses not in self.only or more.get('floor', 0) > self.level:
            return None
        return Act(kind, uses, sum(costs), **more)

    def _floor(self, name):
        return self.floors.get(name, FLOORS.get(name, 0))

    def _add(self, floor=0, side=None, room=None):
        key = floor, side, room
        if key not in self.adds:
            self.adds[key] = Step([s.adds(floor, room) if side in (None, n) else np.zeros((len(s),) * 2) for n, s in enumerate(self.board.sides)])
        return self.adds[key]

    def _bones(self, page, level):
        """[(name, least level)] of the bones that can be used, for whom a desecrated modifier may be worth it."""
        kind = bone_of(page)
        kinds = [] if not kind else [('Preserved', 0)] if kind == 'Cranium' else [('Gnawed', 0)] * (level <= GNAWED) + [('Preserved', 0)] + [('Ancient', ANCIENT)] * (level >= ANCIENT)
        self.lost.update(f'{k} {kind}' for k, _ in kinds if self.price(f'{k} {kind}') is None)
        return [(f'{k} {kind}', floor) for k, floor in kinds if (self.price(f'{k} {kind}') or float('inf')) <= self.limit and (self.only is None or any(f'{k} {kind}' in u for u in self.only))]

    def number(self, item):
        """Place of a rare item in the arrays."""
        (lock, dark), p, s = item
        return self.locks.index(lock), self.darks.index(dark), p, s

    def finished(self, item):
        """Is this one what is wanted?"""
        return bool(item[0] == MAGIC and self.magic[item[1:]] if item[0] in self.early else self.done[self.number(item)])

    # one modifier is taken away at random

    def _removals(self):
        """stay: [side][lock][dark] tables when it is not the desecrated one that goes; gone: [side][dark] when it is."""
        b = self.board
        self.stay, self.gone = [], []
        for s, side in enumerate(b.sides):
            gone = np.zeros((len(self.darks), len(side), len(side)))
            for n, dark in enumerate(self.darks):
                own = None if dark is None or isinstance(dark, str) else b.where(dark[1] if isinstance(dark, tuple) else dark)
                if own and own[0] == s or dark == ('prefix', 'suffix')[s]:
                    for a in range(len(side)):
                        to = side.after(a, own[1], NO) if own and side.states[a][0][own[1]] == (LOW if isinstance(dark, tuple) else OK) else side.after(a, None, -1) if not own and side.states[a][1] else None
                        if to is not None:
                            gone[n, a, to] = 1
            locked = [None if i is None or b.where(i)[0] != s else b.where(i)[1] for i in self.locks]
            self.stay.append(np.maximum(np.array([[side.taken[i]] * len(self.darks) for i in locked]) - gone[None], 0))
            self.gone.append(gone)
        self.count = [self.stay[s].sum(-1) + self.gone[s].sum(-1)[None] for s in (0, 1)]           # [side][lock][dark][state] how many there are to take
        self.stays, self.goes = [[[_rows(t) for t in d] for d in l] for l in self.stay], [[_rows(t) for t in d] for d in self.gone]

    def _there(self, side=None):
        """[lock, dark, prefixes, suffixes] how many modifiers can be taken away."""
        return sum(self.count[s][..., :, None] if s == 0 else self.count[s][..., None, :] for s in (0, 1) if side in (None, s))

    def _taken(self, v, side=None):
        """What items are worth before one of their modifiers is taken away, when v is what they are worth after it."""
        out = 0.
        if side in (None, 0):
            out = out + self.stay[0] @ v + self.gone[0][None] @ v[:, :1]
        if side in (None, 1):
            out = out + v @ np.swapaxes(self.stay[1], -1, -2) + v[:, :1] @ np.swapaxes(self.gone[1], -1, -2)[None]
        return out / np.maximum(self._there(side), 1)

    def take(self, items, side=None):
        """The same for items one by one: {item: chance} after it."""
        out = {}
        for ((lock, dark), p, s), chance in items.items():
            l, d = self.locks.index(lock), self.darks.index(dark)
            total = sum(self.count[k][l, d, n] for k, n in ((0, p), (1, s)) if side in (None, k))
            if total <= 0:
                continue
            for k, n in (0, p), (1, s):
                if side in (None, k):
                    for rows, left in (self.stays[k][l][d], dark), (self.goes[k][d], None):
                        for to, w in rows[n]:
                            _put(out, ((lock, left), *((to, s) if k == 0 else (p, to))), chance * w / total)
        return out

    # what can be done

    def _early(self):
        """With normal and magic items."""
        b = self.board
        begin, all_ = np.zeros(b.shape, bool), np.ones(b.shape, bool)
        begin[b.empty] = True

        def put(stage, act, where, steps, to):
            if act and where.any():
                self.early[stage].append((act, where, steps, to))

        for grade in GRADES:
            orb = f'{grade}Orb of Transmutation'
            put(NORMAL, self._act('transmute', orb, floor=self._floor(orb)), begin, [self._add(self._floor(orb), None, 1)], MAGIC)
            orb = f'{grade}Orb of Augmentation'
            one = self._add(self._floor(orb), None, 1)
            put(MAGIC, self._act('augment', orb, floor=self._floor(orb)), (b.count < 2) & one.can, [one], MAGIC)
            orb = f'{grade}Regal Orb'
            for side in None, 0, 1:
                more = self._add(self._floor(orb), side)
                put(MAGIC, self._act('regal', orb, *_omen('regal', side), floor=self._floor(orb), side=side), (b.count > 0) & more.can, [more], RARE)
        for side in None, 0, 1:
            less = Step([s.taken[None] if side in (None, n) else np.zeros((len(s),) * 2) for n, s in enumerate(b.sides)])
            put(MAGIC, self._act('annul', 'Orb of Annulment', *_omen('annul', side), side=side), less.can, [less], MAGIC)
        for i, want in enumerate(b.wants):
            for name, kind in gives(self.gear, want, self.level):
                if kind == 'essence':
                    put(MAGIC, self._act('essence', name, want=i), self.gifts[i].can, [self.gifts[i]], RARE)
        if min(s.room for s in b.sides) > 1:
            for side in None, 0, 1:
                most = 0 if side is None else min(3, b.sides[side].room)
                steps = [self._add(0, side)] * most + [self._add(0, 1 - side)] * (4 - most) if most else [self._add()] * 4
                act = self._act('alchemy', 'Orb of Alchemy', *_omen('alchemy', side), side=side)
                for stage, where in (NORMAL, begin), (MAGIC, all_):         # what is on a magic item does not stay
                    put(stage, act, where, steps, RARE)

    def before(self, act, steps, v):
        """What normal or magic items are worth before it, when v is what items are worth after it."""
        for step in reversed(steps):
            v = step.back(v)
        return np.full(v.shape, v[self.board.empty]) if act.kind == 'alchemy' else v

    def _late(self, lockable):
        """With rare items."""
        b = self.board
        plain = np.ones(self.ok.shape, bool)
        dark = np.array([d is not None for d in self.darks])[None, :, None, None]

        def put(act, where, back):
            if act:
                where = where & self.ok
                if where.any():
                    self.rare.append((act, where, back))

        for grade in GRADES:
            orb = f'{grade}Exalted Orb'
            for side in None, 0, 1:
                more = self._add(self._floor(orb), side)
                two = b.count <= sum(s.room for s in b.sides) - 2 if side is None else np.broadcast_to(_along(b.sides[side].count <= b.sides[side].room - 2, side), b.shape)
                put(self._act('exalt', orb, *_omen('exalt', side), floor=self._floor(orb), side=side), plain & more.can, lambda v, again, a=more: a.back(v))
                put(self._act('exalt', orb, TWICE, *_omen('exalt', side), floor=self._floor(orb), side=side, twice=True), plain & more.can & two, lambda v, again, a=more: a.back(a.back(v)))
            orb = f'{grade}Chaos Orb'
            new = self._add(self._floor(orb))
            for side in None, 0, 1:
                put(self._act('chaos', orb, *_omen('chaos', side), floor=self._floor(orb), side=side), self._there(side) > 0, lambda v, again, a=new, k=side: self._taken(a.back(v), k))
            act = self._act('whittle', orb, WHITTLING, floor=self._floor(orb))
            if act:
                self._whittling()
                # only when there is one that nobody wants: of several the higher ones are left each time, and what goes next is no longer what an average says
                put(act, np.broadcast_to(self.strange == 1, self.ok.shape), lambda v, again, a=new: self._whittled(a.back(v)))
        for side in None, 0, 1:
            put(self._act('annul', 'Orb of Annulment', *_omen('annul', side), side=side), self._there(side) > 0, lambda v, again, k=side: self._taken(v, k))
        if len(self.darks) > 1:
            put(self._act('light', 'Orb of Annulment', LIGHT), dark & plain, lambda v, again: self.gone[0][None] @ v[:, :1] + v[:, :1] @ np.swapaxes(self.gone[1], -1, -2)[None])
        self._certain(put)
        for name, floor in self.bones:
            for side in None, 0, 1:
                for echoes in False, True:
                    act = self._act('bone', name, *_omen('bone', side), *([ECHOES] if echoes else ()), floor=floor, side=side, twice=echoes)
                    if act:
                        self.wells[act] = well = self._well(act)
                        put(act, ~dark & ((self.free[0] | self.free[1] if side is None else self.free[side]) | (self._there(side) > 0)), lambda v, again, w=well: self._revealed(v, *w))
        if lockable:
            count = b.count[None] - np.array([d is not None for d in self.darks])[:, None, None]
            where = np.zeros(self.ok.shape, bool)
            where[0] = count >= LOCKABLE
            share = np.array([[h * (i != d) / np.maximum(1, c) for d, c in zip(self.darks, count)] for i, h in enumerate(self.have)])

            def back(v, again):
                out = np.zeros(v.shape)
                out[0] = (share * v[1:]).sum(0) + (1 - share.sum(0)) * again          # one that nobody wants is locked: the item is lost
                return out
            put(lockable, where, back)

    def _certain(self, put):
        """Perfect essences and all else that takes one away and gives a wanted one. It makes room for itself when there is none."""
        for i, (want, gift) in enumerate(zip(self.board.wants, self.gifts)):
            own, stuck = gift.side, 1 - gift.back(np.ones(self.ok.shape))          # it cannot come where a lesser tier or another one of its group is in the way
            for name, kind in gives(self.gear, want, self.level):
                locks = name in LOCKING
                if kind == 'essence' or kind == 'liquid' and i != self.crafted or locks and i not in self.locks:
                    continue
                for side in (None, 0, 1) if kind == 'perfect' and 'Essence' in name else (None,):         # the omens speak of essences: nothing says that they do anything for alloys and liquid emotions
                    act = self._act('perfect', name, *_omen('perfect', side), want=i, side=side, locks=locks)
                    if act:
                        free, full = (~self.have[i] & (self._there(k) > 0) & (self._taken(stuck, k) < 1e-12) for k in (side, own))
                        where = np.where(self.free[own], free, full & (side in (None, own)))
                        if locks:
                            where[1:] = False

                        def back(v, again, g=gift, k=side, l=self.locks.index(i) if locks else None):
                            after = g.back(v if l is None else np.broadcast_to(v[l][None], v.shape))
                            return np.where(self.free[g.side], self._taken(after, k), self._taken(after, g.side))
                        put(act, where, back)

    # Omen of Whittling: the modifier with the lowest level goes

    def _whittling(self):
        """Of the wanted ones the level is known, at least that it is not lower than asked for. Of the others only how they usually are."""
        if hasattr(self, 'strange'):
            return
        b, n = self.board, len(self.board.wants)
        pool = [(t.level, weight(m, t, b.sides[0].site)) for s in b.sides for m in s.mods for t in able(m, self.level, USUAL)]
        total = sum(w for _, w in pool) or 1
        self.lower = [sum(w for l, w in pool if l < want.level) / total for want in b.wants]
        self.low, count = [], []
        for side in b.sides:            # tables that take away one nobody wants, or a lesser tier of a wanted one
            table = np.zeros((len(side),) * 2)
            for a, (have, other) in enumerate(side.states):
                for i, h in enumerate(have):
                    if h == LOW:
                        table[a, side.after(a, i, NO)] += 1
                if other:
                    table[a, side.after(a, None, -1)] += other
            self.low.append(table)
            count.append(table.sum(1))
        self.lows = [_rows(t) for t in self.low]
        self.strange = np.add.outer(*count)
        order = sorted(range(n), key=lambda i: -b.wants[i].level)
        self.lowest, self.odd = np.full((len(self.locks), 1, *b.shape), -1), np.zeros((len(self.locks), 1, *b.shape))
        for l, lock in enumerate(self.locks):
            for i in order:
                if i != lock:
                    self.lowest[l, 0][self.have[i]] = i
            low = self.lowest[l, 0]
            self.odd[l, 0] = np.where(self.strange == 0, 0, np.where(low < 0, 1, 1 - (1 - np.array([*self.lower, 0])[low]) ** self.strange))         # the chance that it is not a wanted one
        self.drops = [b.sides[b.where(i)[0]].drop(b.where(i)[1]) for i in range(n)]

    def _whittled(self, v):
        b, out = self.board, np.zeros(v.shape)
        many, bare = np.maximum(self.strange, 1), v[:, :1]
        for s, table in enumerate(self.low):
            stay = table[None] - self.gone[s] * np.array([isinstance(d, (str, tuple)) for d in self.darks])[:, None, None]
            gone = table[None] - stay
            out += (np.maximum(stay, 0)[None] @ v + gone[None] @ bare if s == 0 else v @ np.swapaxes(np.maximum(stay, 0), -1, -2)[None] + bare @ np.swapaxes(gone, -1, -2)[None]) / many * self.odd
        for i, table in enumerate(self.drops):
            s, _ = b.where(i)
            after = v.copy()
            if i in self.darks:
                d = self.darks.index(i)
                after[:, d] = v[:, 0]
            out += np.where(self.lowest == i, (1 - self.odd) * (table @ after if s == 0 else after @ table.T), 0)
        return out

    def whittle(self, item):
        """{item: chance} after the lowest one is gone, before the new one comes."""
        (lock, dark), p, s = item
        l, out = self.locks.index(lock), {}
        odd, many, i = float(self.odd[l, 0, p, s]), float(self.strange[p, s]), int(self.lowest[l, 0, p, s])
        if odd:
            for k, n in (0, p), (1, s):
                d = self.darks.index(dark)
                for to, w in self.lows[k][n]:
                    part = float(self.gone[k][d, n, to]) if isinstance(dark, (str, tuple)) else 0.          # the desecrated one is one of those
                    for left, x in (dark, w - part), (None, part):
                        if x:
                            _put(out, ((lock, left), *((to, s) if k == 0 else (p, to))), odd * x / many)
        if odd < 1 and i >= 0:
            k, own = self.board.where(i)
            to = self.board.sides[k].after((p, s)[k], own, NO)
            _put(out, ((lock, None if dark == i else dark), *((to, s) if k == 0 else (p, to))), 1 - odd)
        return out

    # bones: a hidden modifier comes, and at the Well of Souls the player takes one of three

    def _well(self, act):
        """([(side, what is dark then, table, its rows, share of items with room that it comes to)], share of each modifier that may go when there is no room)."""
        b, wants = self.board, self.board.wants
        sides = [s for s in (0, 1) if act.side in (None, s)]
        room = [self.free[s] if s in sides else np.zeros(b.shape, bool) for s in (0, 1)]
        open_ = room[0].astype(int) + room[1]
        full = np.where(open_ == 0, 1 / np.maximum(self._there(act.side)[:, 0], 1), 0)
        parts = []
        for s in sides:
            side = b.sides[s]
            tables = {k: np.zeros((len(side),) * 2) for k in (None, *range(len(side.wants)))}
            for a, (have, other) in enumerate(side.states):
                if side.count[a] < side.room:
                    offered = [0. if h != NO else c for h, c in zip(have, side.offers(act.floor, a, act.twice))]
                    some = 1 - float(np.prod([1 - c for c in offered]))
                    for k, c in enumerate(offered):
                        if c:           # when two wanted ones are offered, one of them has to do
                            tables[k][a, side.after(a, k, OK)] = some * c / sum(offered)
                    tables[None][a, side.after(a, None, 1)] = 1 - some
            for k, table in tables.items():
                if table.any():
                    dark = ('prefix', 'suffix')[s] if k is None else next(i for i in range(len(wants)) if b.where(i) == (s, k))
                    parts.append((s, dark, table, _rows(table), np.where(room[s], 1 / np.maximum(open_, 1), 0)))
        return parts, full

    def _revealed(self, v, parts, full):
        out = np.zeros(v.shape)
        for s, dark, table, _, share in parts:
            after = v[:, self.darks.index(dark)]
            now = table @ after if s == 0 else after @ table.T
            out[:, 0] += share * now + full * (self.stay[0][:, 0] @ now if s == 0 else now @ np.swapaxes(self.stay[1][:, 0], -1, -2))
        return out

    def after(self, act, item):
        """The same as `use` for Omen of Whittling when it is known what is left of the item: only the new modifier is to come."""
        return self._add(act.floor).use({item: 1.})

    def desecrate(self, act, item):
        (lock, _), p, s = item
        out, l = {}, self.locks.index(lock)
        parts, full = self.wells[act]
        for k, dark, _, rows, share in parts:
            n = (p, s)[k]
            ways = [(n, float(share[p, s]))] if share[p, s] else [(to, float(full[l, p, s]) * w) for to, w in self.stays[k][l][0][n]] if full[l, p, s] else []
            for middle, chance in ways:
                for to, w in rows[middle]:
                    _put(out, ((lock, dark), *((to, s) if k == 0 else (p, to))), chance * w)
        return out

    # one item

    def use(self, act, item):
        """{item: chance} after one use of it; what is missing to 1 is lost. item: (stage, prefixes, suffixes), the stage is 'normal', 'magic' or (lock, dark)."""
        stage, p, s = item
        kind, b = act.kind, self.board
        if stage in self.early:
            _, _, steps, to = next(o for o in self.early[stage] if o[0] == act)
            items = {((None, None) if to == RARE else to, *(b.empty if kind == 'alchemy' else (p, s))): 1.}
            for step in steps:
                items = step.use(items)
            return items
        now = {item: 1.}
        if kind == 'exalt':
            for _ in range(1 + act.twice):
                now = self._add(act.floor, act.side).use(now)
            return now
        if kind in ('chaos', 'whittle'):
            return self._add(act.floor).use(self.take(now, act.side) if kind == 'chaos' else self.whittle(item))
        if kind == 'annul':
            return self.take(now, act.side)
        if kind == 'light':
            (lock, dark), d = stage, self.darks.index(stage[1])
            return {((lock, None), *((to, s) if k == 0 else (p, to))): w for k, n in ((0, p), (1, s)) for to, w in self.goes[k][d][n]}
        if kind == 'perfect':
            gift = self.gifts[act.want]
            now = gift.use(self.take(now, act.side if self.free[gift.side][p, s] else gift.side))
            return {((act.want, dark), a, c): chance for ((_, dark), a, c), chance in now.items()} if act.locks else now
        if kind == 'bone':
            return self.desecrate(act, item)
        lock, dark = stage              # a Fracturing Orb
        count = b.count[p, s] - (dark is not None)
        return {((i, dark), p, s): 1. / count for i, h in enumerate(self.have) if h[p, s] and i != dark}


def _omen(kind, side):
    return () if side is None else (SIDED[kind][side],)


def gives(gear, want, level):
    """[(name, 'essence', 'perfect' or 'liquid')] of what gives a wanted modifier for certain, at least as good as wanted."""
    least = next(t for t in want.mod.tiers if t.level == want.level).ranges
    kinds, out = {'essence': 'essence', 'perfect_essence': 'perfect', 'liquid': 'liquid'}, []
    for m in gear.mods:
        t = m.tiers[0]
        if m.kind in kinds and m.by and t.level <= level and (m == want.mod or m.affix == want.mod.affix and m.text == want.mod.text and set(m.groups) & set(want.mod.groups)
                                                              and all(low >= least_low for (low, _), (least_low, _) in zip(t.ranges, least))):
            if m.kind == 'essence' or sum(o.by == m.by and o.kind == m.kind for o in gear.mods) == 1:         # some come as a prefix or as a suffix, where there is room
                out.append((m.by, kinds[m.kind]))
    return out
