"""What a base type can have on it: the modifiers of poe2db.tw with the weights of both sites side by side."""
import json
import re
from typing import NamedTuple

from rapidfuzz import fuzz

from ..core import paths
from .sources import COE, POE2DB

SITES = POE2DB, COE                 # weights are always given in this order
SITE_NAMES = 'poe2db', 'Craft of Exile'
NUMBER = re.compile(r'\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)|(?<![\d.])(\d+(?:\.\d+)?)')
MORE = re.compile(r'([+-]\d+) (Prefix|Suffix) Modifiers? allowed')
OTHER_WAYS = {'desecrated': 'Desecration', 'corrupted': 'Vaal Orb', 'bloodmark': 'Bloodmark'}      # modifiers that no orb adds
LORDS = {'ulaman_mod': 'Ulaman', 'amanamu_mod': 'Amanamu', 'kurgal_mod': 'Kurgal'}          # whose modifier a desecrated one is
KIN = {**dict.fromkeys(('One_Hand_Swords', 'One_Hand_Axes', 'Flails'), ('One_Hand_Maces', 'Spears', 'Daggers')), **dict.fromkeys(('Two_Hand_Swords', 'Two_Hand_Axes'), ('Two_Hand_Maces', 'Quarterstaves', 'Daggers')),
       'Body_Armours_str_dex_int': ('Body_Armours_str_dex', 'Body_Armours_str_int', 'Body_Armours_dex_int')}        # neither site knows weights for these; the same modifiers have nearly the same ones on what is most like them


class Base(NamedTuple):
    name: str
    page: str           # its kind of item, as poe2db.tw calls the page
    drop: int           # the area level it drops from
    tags: tuple         # modifiers with one of these cannot be on it
    implicits: tuple    # ((English, Thai), ...) of what it always has
    room: tuple         # how many prefixes and suffixes a rare one can have


class Tier(NamedTuple):
    level: int          # the item level it needs
    weights: tuple      # of both SITES; 0: not known there
    ranges: tuple       # ((low, high), ...) of the numbers in its text
    text: str
    thai: str = ''


class Mod(NamedTuple):
    kind: str           # 'normal', or one of sources.KINDS
    affix: str          # 'prefix', 'suffix' or ''
    groups: tuple       # an item has at most one modifier of each group
    text: str           # '+#% to Cold Resistance'
    thai: str
    tiers: tuple        # the best one first: T1
    by: str = ''        # the essence, alloy or liquid emotion that gives it, when nothing else does; the lord whose modifier a desecrated one is

    def name(self, thai=False):
        return (thai and self.thai or self.text).replace('\n', ' / ')

    def number(self, level):
        """'T3' for the tier that needs this item level."""
        return f'T{next(n for n, t in enumerate(self.tiers, 1) if t.level == level)}'


def pattern(text):
    """'+(41-45)% to Cold Resistance' -> '+#% to Cold Resistance'."""
    return NUMBER.sub('#', text)


def ranges(text):
    return tuple(tuple(sorted((float(m[1]), float(m[2])))) if m[1] else (float(m[3]),) * 2 for m in NUMBER.finditer(text))


class Bases:
    """All base types that can be crafted."""

    def __init__(self):
        table = json.loads(paths.asset('bases.json').read_text(encoding='utf-8'))
        self.table, self.implicits = table['bases'], table['implicits']

    def __contains__(self, name):
        return name in self.table

    def __iter__(self):
        return iter(self.table)

    def get(self, name):
        page, drop, tags, own = self.table[name]
        own = tuple(tuple(self.implicits[i]) for i in own)
        room = dict.fromkeys(('Prefix', 'Suffix'), 2 if page in ('Ruby', 'Emerald', 'Sapphire', 'Diamond') or page.startswith('Time-Lost') else 3)
        for n, affix in MORE.findall('\n'.join(english for english, _ in own)):
            room[affix] += int(n)
        return Base(name, page, drop, tuple(tags), own, tuple(room.values()))


class Gear(NamedTuple):
    """One base type and all that can be on it."""
    base: Base
    mods: tuple
    missing: str = ''       # why the weights of Craft of Exile are not there
    old: bool = False       # a site did not answer, and what is kept of it is more than a week old
    kin: tuple = ()         # kinds of items whose weights were taken because nobody knows its own

    @property
    def disputed(self):
        """[(Mod, Tier)] where the sites give different weights."""
        return [(m, t) for m in self.mods for t in m.tiers if all(t.weights) and t.weights[0] != t.weights[1]]

    @property
    def lonely(self):
        """[(Mod, Tier)] with a weight from one site only."""
        return [(m, t) for m in self.mods if m.kind == 'normal' for t in m.tiers if any(t.weights) and not all(t.weights)]

    @property
    def guessed(self):
        """[(Mod, Tier)] whose weight nobody knows."""
        return [(m, t) for m in self.mods if m.kind == 'normal' for t in m.tiers if not any(t.weights)]


def weight(mod, tier, site):
    """How often a tier comes up, by one of the SITES, or by the other when this one does not know it. Nobody knows: like the other tiers of the modifier."""
    known = tier.weights[site] or tier.weights[1 - site]
    if known:
        return known
    others = [w for t in mod.tiers for w in t.weights if w]
    return sorted(others)[len(others) // 2] if others else 500


def _index(coe):
    """{(prefix or suffix, *groups, level): [(weight, text)]} of the rows of Craft of Exile."""
    out = {}
    if len(coe) > 20 and len({w for *_, w, _ in coe}) == 1:         # the same number for all of them only says that it does not know
        return out
    for affix, groups, level, w, text in coe:
        out.setdefault((affix, *groups, level), []).append((w, text))
    return out


def _both(row, there):
    """The weights of both SITES for a row of poe2db.tw."""
    other = there.get((row.affix, *row.groups, row.level), ()) if row.kind == 'normal' else ()
    return row.weight, max(other, key=lambda o: fuzz.token_sort_ratio(o[1], pattern(row.text)), default=(0, ''))[0]


def _twins(rows):
    """{number of a row: number of the ordinary modifier it means, or None when a row before it means the same}.
    An essence for several kinds of items names all it can be, as in '#% increased Armour, Evasion and Energy Shield', once for each kind."""
    normal, found = [(n, r) for n, r in enumerate(rows) if r.kind == 'normal'], {}
    known = {(r.affix, pattern(r.text)) for _, r in normal}
    for n, r in enumerate(rows):
        if r.kind == 'essence' and (r.affix, pattern(r.text)) not in known:
            for m, o in normal:
                if o.affix == r.affix and o.level == r.level and set(o.groups) & set(r.groups) and ranges(o.text) == ranges(r.text):
                    found.setdefault(r.by, {})[n] = m
                    break
    out = {}
    for some in found.values():
        if len(set(some.values())) == 1:            # when it can be one of several on this item, it gives none of them for certain
            out.update(dict.fromkeys(some))
            out[min(some)] = some[min(some)]
    return out


def join(base, rows, thai=(), coe=(), kin=()):
    """The modifiers of a base type from the rows of poe2db.tw, English and Thai, and those of Craft of Exile: (affix, groups, level, weight, text).
    kin: [(rows, those of Craft of Exile)] of other kinds of items, whose weights are taken where nobody knows any."""
    there, found = _index(coe), {}
    if [(r.kind, r.groups, r.level) for r in thai] != [(r.kind, r.groups, r.level) for r in rows]:
        thai = [None] * len(rows)       # the two pages are of different days: go without the Thai one
    others = []
    for some, theirs in kin:
        index = _index(theirs)
        others.append({(r.affix, r.groups, r.level): _both(r, index) for r in some if r.kind == 'normal'})
    twins = _twins(rows)
    for n, r in enumerate(rows):
        same = twins.get(n, n)
        if set(r.spawn) & set(base.tags) or not r.text or same is None:
            continue
        weights = _both(r, there)
        if r.kind == 'normal' and not any(weights):
            weights = next((o[key] for o in others if any(o.get(key := (r.affix, r.groups, r.level), ()))), weights)
        text, t = rows[same].text, thai[same]
        tier = Tier(r.level, weights, ranges(text), text, t.text if t else '')
        by = r.by or next((LORDS[s] for s in r.spawn if s in LORDS), '') if r.kind == 'desecrated' else r.by
        # what gives one of several, as in '+# to Strength, Dexterity or Intelligence', is listed once for each of them, but it is one thing
        tiers, groups = found.setdefault((r.kind, r.affix, *(((), pattern(text)) if r.by else (r.groups or (pattern(text),), pattern(text))), by), ([], []))
        groups += [g for g in r.groups or (pattern(text),) if g not in groups]
        if r.kind == 'normal' or tier not in tiers:         # what an essence gives to several kinds of items is listed for each of them
            tiers.append(tier)
    return tuple(Mod(kind, affix, tuple(groups), text, pattern(tiers[0].thai), tuple(sorted(tiers, key=lambda t: -t.level)), by)
                 for (kind, affix, _, text, by), (tiers, groups) in found.items())


def gather(library, base, thai=False, fresh=False):
    """Gear for a base type. Goes online when something is missing; raises OSError when poe2db.tw cannot be had. thai: it has to know the Thai texts; else they are only there to be searched for."""
    rows, missing, coe, data, kin = library.page(base.page, fresh=fresh), '', (), None, []
    try:
        other = library.page(base.page, True, fresh)
    except OSError:
        if thai:
            raise
        other = ()
    try:
        data = library.coe(fresh)
        coe = data['weights'].get(data['items'].get(base.name), ())
        if not coe:
            missing = 'no such base type'
    except OSError as e:
        missing = str(e)
    if base.page in KIN and not any(r.weight for r in rows if r.kind == 'normal') and not any(w for *_, w, _ in coe):
        one = {page: name for name, (page, *_) in Bases().table.items()}
        for page in KIN[base.page]:
            try:
                kin.append((page, library.page(page, fresh=fresh), data['weights'].get(data['items'].get(one.get(page)), ()) if data else ()))
            except OSError:             # then it goes without
                pass
    return Gear(base, join(base, rows, other, coe, [k[1:] for k in kin]), missing, bool(library.stale), tuple(page for page, *_ in kin))
