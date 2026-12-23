"""What can come to an item: how likely each tier of a modifier is with one Exalted Orb, and what gives it for certain."""
from typing import NamedTuple

from .mods import weight
from .odds import CHOICES, SIDES, Want
from .orbs import gives


class Reach(NamedTuple):
    mod: object
    tiers: tuple                # ((number, Tier, chance of this tier with one Exalted Orb), ...) the best one first; 0: no orb brings it
    gifts: tuple                # names of what gives it, the strongest first
    free: bool                  # False: another modifier of its group is on the item

    @property
    def chance(self):
        return sum(c for *_, c in self.tiers)


def reach(gear, level, have=(), site=0):
    """[Reach] for every modifier of a base type. have: the modifiers that are on the item; where a side is full, it is counted as if one place were free."""
    there = {(m.affix, g) for m in have for g in m.groups}
    room = [r - sum(m.affix == side for m in have) for side, r in zip(SIDES, gear.base.room)]
    open_ = [side for side, r in zip(SIDES, room) if r > 0] or list(SIDES)

    def free(m):
        return not any((m.affix, g) in there for g in m.groups)
    pool = {m: [(t, weight(m, t, site)) for t in m.tiers if t.level <= level] for m in gear.mods if m.kind == 'normal' and free(m)}
    totals = {side: sum(w for m, tiers in pool.items() for _, w in tiers if m.affix in {side, *open_}) or 1 for side in SIDES}
    kinds = {side: max(1, sum(m.affix == side and m.kind in ('normal', 'desecrated') and free(m) and any(t.level <= level for t in m.tiers) for m in gear.mods)) for side in SIDES}
    out = []
    for m in gear.mods:
        if not m.affix:
            continue
        chances = {t: w / totals[m.affix] for t, w in pool.get(m, ())}
        if m.kind == 'desecrated' and free(m):          # one of three at the Well of Souls
            chances = {t: min(1., CHOICES / kinds[m.affix]) for t in m.tiers if t.level <= level}
        gifts = []
        for t in m.tiers:
            if t.level <= level and m.kind not in ('desecrated', 'corrupted', 'bloodmark'):
                gifts += [name for name, _ in gives(gear, Want(m, t.level), level) if name not in gifts]
        out.append(Reach(m, tuple((n, t, chances.get(t, 0.)) for n, t in enumerate(m.tiers, 1)), tuple(gifts), free(m)))
    return out
