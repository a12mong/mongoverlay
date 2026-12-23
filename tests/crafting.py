"""Shared by the tests of the craft guide: a kind of item that is made up here, and an item that goes through a plan orb by orb.

The item is played with the plain rules, modifier by modifier, and knows nothing of the shortcuts of craft/odds.py: when both
come to the same cost, the arithmetic is right.
"""
import numpy as np

from mongpoe2assist.craft.mods import Base, Gear, Mod, Tier, pattern, ranges, weight
from mongpoe2assist.craft.odds import CHOICES, SIDES, able
from mongpoe2assist.craft.orbs import LOCKABLE
from mongpoe2assist.craft.plan import Look

PRICES = {'Orb of Transmutation': .2, 'Greater Orb of Transmutation': .6, 'Perfect Orb of Transmutation': 20, 'Orb of Augmentation': .2, 'Greater Orb of Augmentation': .5, 'Perfect Orb of Augmentation': 60,
          'Orb of Alchemy': 1.2, 'Regal Orb': .8, 'Greater Regal Orb': 2, 'Perfect Regal Orb': 22, 'Exalted Orb': 1, 'Greater Exalted Orb': 8, 'Perfect Exalted Orb': 200, 'Chaos Orb': 5, 'Greater Chaos Orb': 12,
          'Perfect Chaos Orb': 150, 'Orb of Annulment': 15, 'Fracturing Orb': 60, 'Omen of Sinistral Exaltation': 6, 'Omen of Dextral Exaltation': 7, 'Omen of Greater Exaltation': 5, 'Omen of Sinistral Erasure': 30,
          'Omen of Dextral Erasure': 35, 'Omen of Sinistral Annulment': 40, 'Omen of Dextral Annulment': 45, 'Omen of Dextral Crystallisation': 9, 'Greater Essence of Testing': 3, 'Perfect Essence of Testing': 4}
BONES = {'Preserved Jawbone': 3, 'Ancient Jawbone': 30, 'Omen of Dextral Necromancy': 4, 'Omen of Sinistral Necromancy': 6, 'Omen of Abyssal Echoes': 20, 'Omen of Light': 60}


def mod(kind, affix, group, text, tiers, by=''):
    """tiers: [(level, weight there, weight here, 'text')], the best one first."""
    return Mod(kind, affix, (group,), pattern(text), '', tuple(Tier(level, (a, b), ranges(t), t) for level, a, b, t in tiers), by)


def line(affix, group, text, weights, levels=(75, 60, 40, 20, 1)):
    """An ordinary modifier with five tiers: +(50-59), +(40-49) and so on."""
    return mod('normal', affix, group, text.format('(50-59)'), [(l, w, w, text.format(f'({50 - 10 * n}-{59 - 10 * n})')) for n, (l, w) in enumerate(zip(levels, weights))])


def gear(room=(3, 3)):
    rng = np.random.default_rng(5)
    mods = [line('prefix', 'Life', '+{} to maximum Life', (300, 500, 1000, 1000, 1000)), line('prefix', 'Mana', '+{} to maximum Mana', (400, 800, 1000, 1000, 1000)),
            line('suffix', 'Fire', '+{}% to Fire Resistance', (250, 500, 1000, 1000, 1000)), line('suffix', 'Cold', '+{}% to Cold Resistance', (250, 500, 1000, 1000, 1000)),
            line('suffix', 'Level', '+{} to Level of all Skills', (50, 100, 250, 500, 500)), line('suffix', 'Level', '+{} to Level of all Minion Skills', (100, 100, 250, 500, 500))]
    for side in SIDES:
        for n in range(12):
            w = int(rng.choice((250, 500, 1000)))
            mods.append(line(side, f'{side} {n}', '{}% increased ' + ' '.join(('Odd', side, 'Thing', 'ABCDEFGHIJKL'[n] * 3)), (w // 2, w, w, w, w)))
    mods += [mod('essence', 'suffix', 'Fire', '+(40-49)% to Fire Resistance', [(60, 0, 0, '+(40-49)% to Fire Resistance')], 'Greater Essence of Testing'),
             mod('perfect_essence', 'suffix', 'Rare', '(5-8)% increased Everything', [(72, 0, 0, '(5-8)% increased Everything')], 'Perfect Essence of Testing'),
             mod('desecrated', 'suffix', 'Dark', '(5-8)% increased Darkness', [(65, 0, 0, '(5-8)% increased Darkness')])]
    return Gear(Base('Test Ring', 'Tests', 1, (), (), room), tuple(mods))


def find(g, text):
    return next(m for m in g.mods if m.text == text)


class Player:
    """Follows a plan with one base type after the other until the item is done. With a plan for an item in hand: `white` is the one to go on with when it is given up."""

    def __init__(self, g, plan, seed=1, site=0, white=None, hand=()):
        self.gear, self.plan, self.site, self.rng, self.hand = g, plan, site, np.random.default_rng(seed), hand
        self.ways = [{c.look: c.act for c in p.cases} for p in (plan, white or plan)]
        self.uses, self.pools = {}, {}

    def look(self):
        have, low, others, dark = [], [], [0, 0], None
        for one in self.mods:
            mod_, tier = one
            i = next((i for i, w in enumerate(self.plan.wants) if set(w.mod.groups) & set(mod_.groups)), None)
            good = i is not None and mod_ == self.plan.wants[i].mod and tier.level >= self.plan.wants[i].level
            if i is None:
                others[SIDES.index(mod_.affix)] += 1
            else:
                (have if good else low).append(i)
            if one is self.dark:
                dark = i if good else mod_.affix
        lock = next((i for i in have if self.lock is not None and self.plan.wants[i].mod == self.lock[0]), None)
        return Look(self.stage if lock is None else lock, tuple(sorted(have)), tuple(sorted(low)), tuple(others), dark)

    def spare(self, look):
        """Is there room for what no orb gives?  All of that needs a rare item."""
        aside = [sum(w.mod.affix == s for w in self.plan.aside) for s in SIDES]
        there = [sum(m.affix == s for m, _ in self.mods) for s in SIDES]
        return not any(aside) or look.stage != 'magic' and all(n + a <= room for n, a, room in zip(there, aside, self.gear.base.room))

    def free(self, side):
        return sum(m.affix == SIDES[side] for m, _ in self.mods) < self.gear.base.room[side]

    def add(self, floor=0, side=None, room=None):
        free = [s for n, s in enumerate(SIDES) if side in (None, n) and sum(m.affix == s for m, _ in self.mods) < min(room or 9, self.gear.base.room[n])]
        there = {g for m, _ in self.mods for g in m.groups}
        if floor not in self.pools:
            self.pools[floor] = [(m, t, weight(m, t, self.site)) for m in self.gear.mods if m.kind == 'normal' for t in able(m, self.plan.level, floor)]
        some = [x for x in self.pools[floor] if x[0].affix in free and not there & set(x[0].groups)]
        w = np.array([x[2] for x in some], float)
        self.mods.append(some[self.rng.choice(len(some), p=w / w.sum())][:2])

    def gone(self, one):
        self.mods = [m for m in self.mods if m is not one]
        if one is self.dark:
            self.dark = None

    def take(self, side=None):
        some = [m for m in self.mods if m is not self.lock and side in (None, SIDES.index(m[0].affix))]
        one = some[int(self.rng.integers(len(some)))]
        self.gone(one)
        return SIDES.index(one[0].affix)

    def give(self, name):
        m = next(m for m in self.gear.mods if m.by == name)
        want = next((w.mod for w in self.plan.wants if w.mod.text == m.text), m)
        self.mods.append((want, m.tiers[0]))

    def well(self, act):
        """Three kinds are offered; the player takes a wanted one, if there is any, or has them drawn once more, and else one that is not in the way."""
        sides = [s for s in (0, 1) if act.side in (None, s) and self.free(s)]
        side = sides[int(self.rng.integers(len(sides)))] if sides else self.take(act.side)
        there = {g for m, _ in self.mods for g in m.groups}
        kinds = [(m, [t for t in m.tiers if act.floor <= t.level <= self.plan.level]) for m in self.gear.mods if m.kind in ('normal', 'desecrated') and m.affix == SIDES[side] and not there & set(m.groups)]
        kinds = [k for k in kinds if k[1]]
        for _ in range(1 + act.twice):
            offers = []
            for n in self.rng.choice(len(kinds), CHOICES, replace=False):
                m, tiers = kinds[n]
                w = np.array([weight(m, t, self.site) for t in tiers], float)
                offers.append((m, tiers[self.rng.choice(len(tiers), p=w / w.sum())]))
            good = [o for o in offers if any(o[0] == w.mod and o[1].level >= w.level for w in self.plan.wants)]
            if good:
                break
        self.dark = (good or [o for o in offers if not any(set(o[0].groups) & set(w.mod.groups) for w in self.plan.wants)] or offers)[0]
        self.mods.append(self.dark)

    def use(self, act):
        k = act.kind
        if k == 'transmute':
            self.stage = 'magic'
            self.add(act.floor, room=1)
        elif k == 'augment':
            self.add(act.floor, room=1)
        elif k == 'regal':
            self.stage = 'rare'
            self.add(act.floor, act.side)
        elif k == 'alchemy':
            self.stage, self.mods = 'rare', []
            for _ in range(4):
                self.add(side=act.side if act.side is not None and self.free(act.side) else None)
        elif k == 'exalt':
            for _ in range(1 + act.twice):
                self.add(act.floor, act.side)
        elif k == 'chaos':
            self.take(act.side)
            self.add(act.floor)
        elif k == 'whittle':
            self.gone(min((m for m in self.mods if m is not self.lock), key=lambda m: m[1].level))
            self.add(act.floor)
        elif k == 'annul':
            self.take(act.side)
        elif k == 'light':
            self.gone(self.dark)
        elif k == 'essence':
            self.stage = 'rare'
            self.give(act.uses[0])
        elif k == 'perfect':
            own = SIDES.index(self.plan.wants[act.want].mod.affix)
            self.take(act.side if self.free(own) else own)
            self.give(act.uses[0])
            if act.locks:
                self.lock = self.mods[-1]
        elif k == 'bone':
            assert self.dark is None
            self.well(act)
        elif k == 'fracture':
            some = [m for m in self.mods if m is not self.dark]
            assert len(some) >= LOCKABLE and self.lock is None
            m, t = one = some[int(self.rng.integers(len(some)))]
            if not any(w.mod == m and t.level >= w.level for w in self.plan.wants):
                return False
            self.lock = one
        else:
            raise AssertionError(k)
        return True

    def play(self, most=10 ** 6):
        """What it costs until the item is done."""
        spent = 0.
        for turn in range(most):
            self.stage, self.mods, self.lock, self.dark = 'normal', [], None, None
            if self.hand and not turn:
                self.stage = self.hand[0]
                for m, level, mark in self.hand[1]:
                    one = m, next(t for t in m.tiers if t.level == level)
                    self.mods.append(one)
                    self.lock, self.dark = one if mark == 'fractured' else self.lock, one if mark == 'desecrated' else self.dark
            else:
                spent += self.plan.base_cost
            while True:
                look = self.look()
                if len(look.have) == len(self.plan.wants) and self.spare(look):
                    return spent
                act = self.ways[turn > 0][look]
                if act is None:
                    break
                spent += act.cost
                self.uses[act] = self.uses.get(act, 0) + 1
                if not self.use(act):
                    break
        raise AssertionError('this never ends')


# pictures of tooltips, drawn here

ALT = {'prefix': 'Prefix', 'suffix': 'Suffix', 'implicit': 'Implicit'}


def tooltip(name, base, lines, level=0, own=(), kind='Ring', thai=False, px=19, wide=620, state='', behind=None, face=''):
    """A picture like the tooltip of an item. lines: [(affix, tier, text)] of its modifiers, own: texts of what the base type always has.
    level: the item level, shown together with the sides and tiers as with Alt held; 0: without them."""
    from . import helper
    face = face or ('LeelawUI.ttf' if thai else 'segoeui.ttf')
    big, small = helper.font(px, face), helper.font(round(px * .72), 'segoeui.ttf')
    grey, white, blue, gold = (127, 127, 127), (230, 230, 230), (136, 136, 255), (255, 255, 119)
    pitch, y, jobs = round(1.3 * px), round(1.2 * px), []

    def put(text, ink, side='', tier=''):
        nonlocal y
        for n, part in enumerate(text.split('\n')):
            jobs.append((wide // 2, y, part if thai else part.upper(), big, ink))
            if side and not n:
                jobs.append((round(1.9 * px), y, side.upper(), small, grey))
            if tier and not n:
                jobs.append((wide - round(1.2 * px), y, tier, small, grey))
            y += pitch

    for text in filter(None, (name, base)):
        put(text, gold)
    y += pitch // 2
    put(f'{kind}: {"เลเวลไอเทม" if thai else "Item Level"} {level}' if level else kind, grey)
    put('ต้องการ: เลเวล 60' if thai else 'Requires: Level 60', white)
    y += pitch // 2
    for n, text in enumerate(own):
        put(text, blue, ALT['implicit'] if level and not n else '')
    y += pitch // 2 if own else 0
    last = ''
    for affix, tier, text in lines:
        put(text, blue, ALT[affix] if level and affix != last else '', f'T{tier}' if level else '')
        last = affix
    if state:
        y += pitch // 2
        put(state, (210, 40, 40))
    img = np.zeros((y + px, wide, 3), np.uint8) if behind is None else behind
    x0, y0 = (0, 0) if behind is None else (behind.shape[1] - wide - 60, 90)
    if behind is not None:
        img[y0:y0 + y + px, x0:x0 + wide] = img[y0:y0 + y + px, x0:x0 + wide] // 4          # in the game it is a fifth to a quarter
    return helper.write(img, [(x + x0, y_ + y0, *more) for x, y_, *more in jobs])
