"""A plan in words, for the player: pieces of Thai text, each with the way it is to be shown.

A piece is (text, style) or (text, 'link', address).  Styles: head, step, plain, dim, gold, warn, link.
"""
from ..brain import guides as brain
from .mods import NUMBER, SITE_NAMES

KINDS = {'transmute': 'ทำให้ฐานสีขาวเป็น Magic ที่มี 1 mod', 'augment': 'เติม mod ที่สองให้ไอเทม Magic', 'regal': 'ทำให้เป็น Rare พร้อม mod เพิ่ม 1 อย่าง', 'alchemy': 'ทำให้ฐานสีขาวหรือ Magic เป็น Rare ที่มี mod ใหม่ 4 อย่าง (mod เดิมหายไป)',
         'exalt': 'เติม mod สุ่มให้ไอเทม Rare 1 อย่าง', 'chaos': 'สุ่มลบ 1 mod แล้วเติม mod สุ่มใหม่ 1 อย่าง', 'annul': 'สุ่มลบ 1 mod', 'fracture': 'สุ่มล็อก 1 mod ให้ไม่ถูกลบอีก (ต้องมีอย่างน้อย 4 mod)',
         'whittle': 'ลบ mod ที่ level ต่ำที่สุด แล้วเติม mod สุ่มใหม่ 1 อย่าง', 'light': 'ลบเฉพาะ mod ที่ได้จาก Desecration', 'bone': 'เติม mod ที่ยังไม่เปิด 1 อย่าง (ถ้าช่องเต็ม สุ่มลบ 1 mod ก่อน) แล้วไปเลือก 1 จาก 3 ตัวเลือกที่ Well of Souls'}
SIDES = 'prefix', 'suffix'
LEFT_OUT = 'Forgemark, Bloodmark, Flux, Omen ของสามลอร์ด (Sovereign, Liege, Blackblooded), Omen of Putrefaction, Omen of Catalysing Exaltation และ mod จาก Genesis Tree'
CASES, AGAIN = 40, 6            # rows of the two tables, at most


def percent(v):
    v *= 100
    return '100%' if v > 99.95 else f'{v:.1f}%' if v >= 1 else f'{v:.2g}%' if v >= .01 else '<0.01%'


def often(n):
    return f'{n:,.0f}' if n >= 9.95 else f'{n:.1f}' if n >= .095 else f'{n:.2f}'


def least(want, thai=False):
    """'+31% to Fire Resistance (T3 ขึ้นไป)': a wanted modifier with the lowest numbers that will do."""
    tier = next(t for t in want.mod.tiers if t.level == want.level)
    n, text = want.mod.number(want.level), NUMBER.sub(lambda m: m[1] or m[3], thai and tier.thai or tier.text).replace('\n', ' / ')
    return text + ('' if len(want.mod.tiers) < 2 else f' ({n})' if n == 'T1' else f' ({n} ขึ้นไป)')


def cannot(e, thai=False):
    """Why there is no plan."""
    why, *about = e.args
    name = f'"{about[0].mod.name(thai)}"' if about and hasattr(about[0], 'mod') else ''
    return {'nothing': 'เลือก mod ที่ต้องการอย่างน้อย 1 อย่างก่อน',
            'level': f'{name} tier นี้ต้องใช้ item level {about and getattr(about[0], "level", 0)} ขึ้นไป เพิ่ม item level หรือเลือก tier ที่ต่ำลง',
            'group': f'{name} กับ "{about[1].mod.name(thai) if len(about) > 1 and hasattr(about[1], "mod") else ""}" อยู่กลุ่มเดียวกัน ออกพร้อมกันบนไอเทมชิ้นเดียวไม่ได้',
            'room': f'ฐานนี้มี {about and about[0]} ได้ไม่เกิน {about[1] if len(about) > 1 else ""} อย่าง เลือกไว้มากเกินไป',
            'either': f'{name} มาจาก {about[1] if len(about) > 1 else ""} ซึ่งสุ่มว่าจะให้เป็น prefix หรือ suffix จึงยังวางแผนให้ไม่ได้',
            'never': f'{name} ไม่มี orb หรือ essence ไหนให้ได้บนฐานนี้ที่ item level นี้',
            'aside': 'mod ที่เลือกไว้มาจากการ corrupt หรือกลไกพิเศษเท่านั้น ยังไม่มีข้อมูลโอกาสพอจะวางแผนให้ได้',
            'dark': f'{name} กับ "{about[1].mod.name(thai) if len(about) > 1 and hasattr(about[1], "mod") else ""}" มาจาก {"Bloodmark" if name and about[0].mod.kind == "bloodmark" else "Desecration"} ทั้งคู่ ไอเทมหนึ่งชิ้นมี mod แบบนี้ได้อย่างเดียว',
            'hopeless': 'หาทางที่คุ้มไม่ได้ด้วยของที่มีราคาในตลาดตอนนี้ ลองลด tier หรือเลือก mod น้อยลง' + (f' (ไม่มีราคา: {", ".join(about[0][:5])})' if why == 'hopeless' and about and about[0] else '')}.get(why, str(why))


class Teller:
    """Puts one plan into words. money(ex): a price as text; shelf: [Guide] of the central brain."""

    def __init__(self, plan, gear, money, shelf=(), thai=False, buy=0.):
        self.plan, self.gear, self.money, self.thai, self.buy = plan, gear, money, thai, buy
        self.guides = [g for _, g in brain.related(shelf, gear.base, [w.mod for w in (*plan.wants, *plan.aside)])]
        self.number = {s.act: n for n, s in enumerate(plan.steps, 1)}
        sides = {}
        for m in gear.mods:
            sides.setdefault(m.text, set()).add(m.affix)
        self.twins = {t for t, some in sides.items() if {'prefix', 'suffix'} <= some}           # such as the rarity of items: the same words on both sides

    def want(self, i):
        w = self.plan.wants[i]
        return least(w, self.thai) + (f' [{w.mod.affix}]' if w.mod.text in self.twins else '')

    def wants(self, some):
        return ', '.join(self.want(i) for i in some)

    def what(self, act):
        """What is done with an orb, in a few words."""
        if act.kind == 'essence':
            return f'ทำให้เป็น Rare และได้ {self.want(act.want)} แน่นอน'
        if act.kind == 'perfect':
            return f'ลบ mod สุ่ม 1 อย่าง{f" (เฉพาะ {SIDES[act.side]})" if act.side is not None else ""} แล้วได้ {self.want(act.want)} แน่นอน' + (' และ mod นี้ถูกล็อกไว้เลย' if act.locks else '')
        text = KINDS[act.kind]
        if act.twice:
            text = text + ' ถ้าไม่มีอย่างที่ต้องการ สุ่มตัวเลือกใหม่ได้ 1 ครั้ง' if act.kind == 'bone' else 'เติม mod สุ่มให้ไอเทม Rare 2 อย่างพร้อมกัน'
        if act.side is not None:
            text += f' เฉพาะ {SIDES[act.side]}' if act.kind not in ('chaos', 'alchemy') else f' (ลบเฉพาะ {SIDES[act.side]})' if act.kind == 'chaos' else f' (เน้น {SIDES[act.side]})'
        return text

    def look(self, l):
        """An item in a few words."""
        parts = [{'normal': 'ฐานสีขาว', 'magic': 'Magic', 'rare': 'Rare'}.get(l.stage) or f'Rare ที่ล็อก {self.want(l.stage)} ไว้']
        if l.stage != 'normal':
            parts.append('มี ' + self.wants(l.have) if l.have else 'ยังไม่มี mod ที่ต้องการ')
            if l.low:
                parts.append('tier ต่ำไปหรือกลุ่มชนกัน: ' + ', '.join(self.plan.wants[i].mod.name(self.thai) + f' [{self.plan.wants[i].mod.affix}]' * (self.plan.wants[i].mod.text in self.twins) for i in l.low))
            other = [f'{side} {n}' for side, n in zip(SIDES, l.others) if n]
            if other:
                parts.append('mod อื่น ' + ' '.join(other))
            if l.dark is not None:
                parts.append(f'mod จาก Desecration เป็น{f" {l.dark} ที่ไม่ต้องการ" if isinstance(l.dark, str) else "อย่างที่ต้องการแล้ว"}')
        return ' · '.join(parts)

    def then(self, act, here=None):
        if act is True:
            return 'ครบแล้ว'
        if act is None:
            return 'ทิ้งชิ้นนี้ แล้วเริ่มจากฐานขาว' if self.plan.start else 'ทิ้ง แล้วเริ่มใหม่ด้วยฐานใหม่'
        n = self.number.get(act)
        return ('ทำขั้นนี้ซ้ำ' if act == here else f'กลับไปขั้น {n}' if here and n < self.number.get(here, 0) else f'ไปขั้น {n}') if n else 'ใช้ ' + ' + '.join(act.uses)

    def all(self):
        return [*self.summary(), *self.steps(), *self.stops(), *self.cases(), *self.shopping(), *self.brain(), *self.sources()]

    def summary(self):
        p, m = self.plan, self.money
        title = 'แผนคราฟ' if not p.start else 'แผนที่ไม่ทิ้งชิ้นนี้เลย' if p.keeps else 'แผนต่อจากชิ้นที่มี'
        out = [(f'{title} {p.base} item level {p.level}\n', 'head'), ('ต้นทุนเฉลี่ย ', 'plain'), (m(p.cost), 'gold')]
        if not p.start:
            out.append((f' ใช้ฐานเฉลี่ย {often(p.bases)} ชิ้น กดใช้ของราว {often(p.clicks)} ครั้ง ฐานชิ้นเดียวจบมีโอกาส {percent(p.luck)}\n', 'plain'))
        elif not p.steps:
            out.append((' ชิ้นนี้ครบตามที่ต้องการแล้ว\n' if p.luck > .999 else ' ทิ้งชิ้นนี้แล้วเริ่มจากฐานขาวถูกกว่า\n', 'plain'))
        else:
            out.append((f' กดใช้ของราว {often(p.clicks)} ครั้ง' + ('' if p.keeps else f' โอกาสที่ชิ้นนี้ไปถึงปลายทาง {percent(p.luck)} ถ้าไม่ถึง ต้นทุนนี้รวมการเริ่มใหม่จากฐานขาวแล้ว') + '\n', 'plain'))
        if abs(p.costs[1] - p.costs[0]) > .02 * p.costs[0]:
            out.append((f'ถ้าคิดด้วยน้ำหนักของ {SITE_NAMES[1]} จะเป็น {m(p.costs[1])} (ตัวเลขข้างบนใช้ {SITE_NAMES[0]})\n', 'warn'))
        if p.spread > .05 * p.cost and not p.risky:         # what ends without that modifier is no success
            out.append((f'มีงบ {m(p.budget(.5))} สำเร็จราวครึ่งหนึ่ง มีงบ {m(p.budget(.9))} สำเร็จราว 9 ใน 10\n', 'plain'))
        if self.buy and (self.buy < p.cost or not p.aside and not p.risky):         # with a step left out nobody knows whether it is cheaper than buying
            out.append((f'ซื้อของที่เสร็จแล้วราคา {m(self.buy)} ถูกกว่าคราฟเองโดยเฉลี่ย ซื้อเลยดีกว่า\n', 'warn') if self.buy < p.cost else
                       (f'ถูกกว่าซื้อของที่เสร็จแล้วราคา {m(self.buy)} อยู่ {m(self.buy - p.cost)} โดยเฉลี่ย\n', 'gold'))
        if p.aside:
            out.append(('ยังไม่รวมขั้นสุดท้ายของ mod ที่มาจากกลไกพิเศษ ต้นทุนจริงจะแพงกว่านี้\n', 'warn'))
        if p.only:
            out.append((f'{self.wants(p.only)} มาจากกลไกพิเศษ ไม่มี orb ไหนเติมกลับให้ได้ ' + ('แผนนี้จึงไม่ใช้ของที่อาจลบมัน\n' if p.luck > .999 else 'แผนนี้มีโอกาสเสียมันไป แล้วจะเริ่มจากฐานขาวที่ไม่มีมัน\n'), 'warn'))
        if p.guess:
            out.append(('แผนนี้ใช้ Desecration ซึ่งเกมไม่บอกโอกาส จึงคิดว่าทุกตัวเลือกออกเท่า ๆ กัน ต้นทุนจริงอาจต่างจากนี้มาก\n', 'warn'))
        if self.gear.kin:
            out.append((f'ไม่มีเว็บไหนรู้น้ำหนัก mod ของไอเทมชนิดนี้ จึงยืมจากชนิดที่ใกล้กัน: {", ".join(k.replace("_", " ") for k in self.gear.kin)}\n', 'warn'))
        elif self.gear.guessed:
            out.append(('ไอเทมชนิดนี้ไม่มีเว็บไหนรู้น้ำหนักของ mod บางส่วน โอกาสในแผนจึงเป็นการเดาว่าออกเท่า ๆ กัน\n', 'warn'))
        return out

    def begin(self):
        """What has to be there before the first step."""
        p = self.plan
        return self.look(p.start) if p.start else f'เตรียม {p.base} สีขาว item level {p.level} ขึ้นไป ชิ้นละราว {self.money(p.base_cost)}'

    def next(self):
        """What to do now with the item in hand, in one line for the overlay."""
        p = self.plan
        if p.start is None or p.now is None:
            return f'ยังไม่พบทางทำต่อที่ไม่เสี่ยงเสีย {self.wants(p.only)}' if p.only else 'ทิ้งชิ้นนี้ เริ่มจากฐานขาวถูกกว่า'
        if p.now is True:
            return 'ครบตามที่ต้องการแล้ว'
        step = next((s._replace(chances=(p.hope,) * 2) for s in p.steps if s.act == p.now), None)          # the step itself tells the average of all items it is used on
        first, *omens = p.now.uses          # an omen has to be there before the orb is used
        return f'ขั้นต่อไป: {" + ".join(omens) + " ก่อน แล้วใช้ " if omens else ""}{first}' + (' · เติมช่องไว้ก่อน' if step and self.fills(step) else f' · โอกาส {self.chance(step)}' if step else '') + f' · {self.money(p.now.cost)}' + (f' · แผนนี้เสี่ยงเสีย {self.wants(p.only)}' if p.risky else '')

    @staticmethod
    def fills(s):
        """Does a step only fill places, because what comes after it needs them full?"""
        return s.act.kind in ('transmute', 'augment', 'regal', 'exalt', 'bone') and s.chances[0] < .005

    def chance(self, s):
        """How likely a step is to work, in a word."""
        if s.act.kind in ('essence', 'perfect') and s.chances[0] > .995:           # else it may take a wanted one away for it
            return 'แน่นอน'
        if self.fills(s):
            return 'เติมช่อง'
        return ('ราว ' if s.act.kind == 'bone' else '') + percent(s.chances[0])

    def step(self, s):
        """All about one step but its name."""
        a, m = s.act, self.money
        out = [(f'{self.what(a)}{f" ใช้ {a.uses[1]} ก่อน แล้วค่อยใช้ {a.uses[0]}" if len(a.uses) == 2 else " เปิด Omen ทั้งหมดก่อนใช้ orb" if len(a.uses) > 2 else ""}\n', 'plain')]
        when = [f'มี {self.wants(s.have)} แล้ว'] * bool(s.have) + [f'ยังไม่มี {self.wants(s.lack)}'] * bool(s.lack and a.kind not in ('transmute', 'alchemy'))
        if when:
            out.append((f'ใช้เมื่อ {" และ ".join(when)}\n', 'plain'))
        if a.kind == 'bone':
            out.append(('ถ้าไม่มีอย่างที่ต้องการ เลือกอันที่ไม่เกี่ยวกับ mod ที่ต้องการ อย่าเลือก tier ต่ำของมัน เพราะจะขวางอันที่ดีกว่า\n', 'plain'))
        if a.kind == 'whittle':
            out.append(('ก่อนใช้ กด Ctrl+C ที่ไอเทมในเกม โปรแกรมจะดูว่า mod ไหน level ต่ำที่สุด ถ้าเป็นอย่างที่ต้องการ จะบอกขั้นอื่นแทน\n', 'warn'))
        if a.kind == 'fracture':
            out.append((f'โอกาสล็อกโดน mod ที่ต้องการ {self.both(s.chances)}\n', 'plain'))
        elif a.kind in ('annul', 'light'):
            out.append((f'โอกาสลบโดน mod ที่ไม่ต้องการ {self.both(s.chances)}\n', 'plain'))
        elif self.fills(s):
            out.append(('ขั้นนี้แค่เติม mod ให้พอสำหรับขั้นถัดไป ไม่ได้หวังว่าจะได้อย่างที่ต้องการ\n', 'plain'))
        elif s.hits and not (a.kind in ('essence', 'perfect') and min(s.chances) > .995):          # what is certain has been said already
            hits = sorted(s.hits, key=lambda h: -h[1])
            out.append((f'โอกาสสำเร็จต่อครั้ง {"ราว " * (a.kind == "bone")}{self.both(s.chances)}' + (': ' + ', '.join(f'{self.want(i)} {percent(c)}' for i, c in hits) if a.kind not in ('essence', 'perfect') else '') + '\n', 'plain'))
        leads = [x for x in s.leads if x[0] > .005][:4]
        out.append(('จากนั้น ' + ' · '.join(f'{percent(c)} {self.then(b, a)}' for c, b in leads) + '\n', 'plain'))
        out.append((f'ครั้งละ {m(a.cost)} ใช้เฉลี่ย {often(s.times)} ครั้ง รวม {m(a.cost * s.times)}\n', 'dim'))
        return out + self.because(s)

    def last(self):
        """[(name, words)] of the modifiers no orb gives: they come at the end, and nobody knows how."""
        return [(w.mod.name(self.thai), f'mod นี้มาจาก {"Desecration ที่ Well of Souls" + (f" ({w.mod.by})" if w.mod.by else "") if w.mod.kind == "desecrated" else w.mod.by or ("Vaal Orb" if w.mod.kind == "corrupted" else "กลไกพิเศษของลีก")} เท่านั้น แผนเผื่อช่องไว้ให้แล้ว แต่ยังไม่มีข้อมูลโอกาส จึงไม่รวมในต้นทุน')
                for w in self.plan.aside]

    def steps(self):
        out = [('\nขั้นตอน\n', 'head'), (f'เริ่ม: {self.begin()}\n', 'plain')]
        for n, s in enumerate(self.plan.steps, 1):
            out += [(f'{n}. {" + ".join(s.act.uses)}\n', 'step'), *self.step(s)]
        for name, text in self.last():
            out += [(f'สุดท้าย: {name}\n', 'step'), (text + '\n', 'warn')]
        return out

    def both(self, chances):
        a, b = chances
        return percent(a) if abs(a - b) <= .02 * max(a, b) else f'{percent(a)} ({SITE_NAMES[0]}) หรือ {percent(b)} ({SITE_NAMES[1]})'

    def because(self, s):
        """Where a step comes from."""
        a, b = s.chances
        parts = [] if s.act.kind in ('annul', 'fracture') else [f'น้ำหนักจาก {" กับ ".join(SITE_NAMES)}{" ตรงกัน" if abs(a - b) <= .02 * max(a, b) else " ต่างกัน"}' if not self.gear.missing else f'น้ำหนักจาก {SITE_NAMES[0]}']
        if s.act.kind in ('essence', 'perfect'):
            parts = [f'ผลของ {s.act.uses[0]} จาก {SITE_NAMES[0]}']
        if s.act.kind == 'bone':
            parts = ['เกมไม่บอกโอกาสของแต่ละตัวเลือก จึงคิดว่าเท่ากันทุกอย่าง']
        elif s.act.kind == 'light':
            parts = []
        if s.act.floor:
            parts.append(f'{s.act.uses[0]} ให้ mod level {s.act.floor} ขึ้นไป')
        out = [('ที่มา: ' + ' · '.join(parts or ['กติกาของ orb ในเกม']) + ' · ราคาจาก poe.ninja\n', 'dim')]
        for g, n, step in brain.cite(self.guides, s.act.uses)[:3]:
            out += [('แนวทาง: ', 'dim'), (f'{g.title} ขั้น {n}{f" [{step.at}]" if step.at else ""}', 'link', g.link(step.at) if g.clip else 'guide:' + g.file), (f' {brain.TRUST[g.trust]}\n', 'dim')]
        return out

    def stops(self):
        p = self.plan
        lost = [c for c in p.cases if c.act is None]
        out = [('\nจุดที่ควรหยุด\n', 'head')]
        if lost:
            total = sum(c.share for c in lost)
            out.append(('ทิ้งไอเทมแล้วเริ่มใหม่ทันทีเมื่อเป็นแบบนี้ เติมต่อแพงกว่าซื้อฐานใหม่\n', 'plain'))
            out += [(f'• {self.look(c.look)} ({percent(c.share / total)} ของครั้งที่ทิ้ง)\n', 'plain') for c in lost[:AGAIN]]
            if len(lost) > AGAIN:           # what is in neither table is only worth nothing when the other one is complete
                out.append((f'และอีก {len(lost) - AGAIN} แบบ ' + ('กด Ctrl+C ที่ไอเทมในเกม โปรแกรมจะบอกว่าควรทำต่อหรือทิ้ง' if len(self._listed()) > CASES else
                                                               f'แบบไหนไม่มีในตาราง "ถ้าไอเทมเป็นแบบนี้ ให้ทำสิ่งนี้"{" และไม่ใช่แบบตอนเริ่ม" * bool(p.start)} ให้ทิ้งเช่นกัน') + '\n', 'plain'))
        else:
            out.append(('แผนนี้ไม่ต้องทิ้งไอเทมระหว่างทาง\n', 'plain'))
        if not p.keeps:
            out += [('ชิ้น Rare ที่ทิ้ง เก็บไว้ก่อน ฐานเดียวกันครบ 3 ชิ้นนำไปหลอมที่ Forgemaster\'s Bench ได้ชิ้นใหม่ 1 ชิ้น\n', 'plain')] * bool(lost)
        if self.buy and self.buy >= p.cost:
            out.append((f'ถ้าเห็นของที่เสร็จแล้วในตลาดถูกกว่า {self.money(p.cost)} เมื่อไร ให้หยุดคราฟแล้วซื้อ\n', 'plain'))
        elif not self.buy:
            out.append((f'ก่อนเริ่ม ลองดูราคาของที่เสร็จแล้วในตลาด ถ้าถูกกว่า {self.money(p.cost)} ซื้อเลยดีกว่า\n', 'plain'))
        if p.spread > .05 * p.cost:
            out.append((f'ตั้งงบไว้ก่อนเริ่ม ถ้าใช้ถึง {self.money(p.budget(.9))} แล้วยังไม่ได้ แปลว่าดวงไม่ดี ครั้งต่อไปโอกาสก็ยังเท่าเดิม\n', 'plain'))
        return out

    def _listed(self):
        """The conditions in which something is to be done, but not the one it begins with."""
        return [c for c in self.plan.cases if c.act is not None and c.look.stage != 'normal' and c.look != self.plan.start]

    def cases(self):
        all_ = self._listed()
        rows = all_[:CASES]
        return [('\nถ้าไอเทมเป็นแบบนี้ ให้ทำสิ่งนี้\n', 'head')] * bool(rows) + [(f'• {self.look(c.look)} → {" + ".join(c.act.uses)}\n', 'plain') for c in rows] + \
            [(f'ยังมีอีก {len(all_) - len(rows)} แบบที่เจอไม่บ่อย ถ้าเจอแบบที่ไม่มีในนี้ กด Ctrl+C ที่ไอเทมในเกม จะได้แผนต่อจากชิ้นนั้น\n', 'dim')] * (len(all_) > len(rows))

    def shopping(self):
        p = self.plan
        out = [('\nของที่ต้องเตรียม (เฉลี่ย)\n', 'head')] + [(f'• {p.base} × {often(p.bases)} = {self.money(p.bases * p.base_cost)}\n', 'plain')] * (p.bases >= .005)
        return out + [(f'• {name} × {often(n)} = {self.money(n * ex)}\n', 'plain') for name, n, ex in self.plan.shopping if n >= .005]

    def brain(self):
        out = [('\nแนวทางในสมองกลางที่เกี่ยวกับไอเทมนี้\n', 'head')]
        if not self.guides:
            return out + [('ยังไม่มี เพิ่มได้จากโน้ตหรือคลิปในหน้าต่างสมองกลาง\n', 'dim')]
        used = {u for s in self.plan.steps for u in s.act.uses}
        for g in self.guides[:6]:
            extra = sorted({u for s in g.steps for u in s.uses} - used)
            out += [('• ', 'plain'), (g.title, 'link', 'guide:' + g.file), (f' {brain.TRUST[g.trust]}{f" · แพตช์ {g.patch}" if g.patch else ""}\n', 'dim')]
            if brain.old(g):
                out.append(('  ทำไว้สำหรับแพตช์เก่า กติกาอาจเปลี่ยนแล้ว\n', 'warn'))
            if g.level > self.plan.level:
                out.append((f'  แนะนำ item level {g.level} ขึ้นไป แต่ไอเทมนี้ {self.plan.level}\n', 'warn'))
            if extra:
                out.append((f'  ใช้ของที่แผนนี้ไม่ได้ใช้: {", ".join(extra[:6])}\n', 'plain'))
        return out

    def sources(self):
        g, mine = self.gear, {id(w.mod) for w in self.plan.wants}
        out = [('\nที่มาและข้อจำกัด\n', 'head'), ('น้ำหนักของ mod ไม่อยู่ในไฟล์เกม ทั้งสองเว็บได้มาจากการนับของผู้เล่น โอกาสและต้นทุนจึงเป็นค่าประมาณ\n', 'plain'),
               ('ข้อมูล mod: ', 'dim'), ('poe2db.tw', 'link', f'https://poe2db.tw/us/{g.base.page}#ModifiersCalc'), (' (CC BY-NC-SA 3.0) กับ ', 'dim'), ('Craft of Exile', 'link', 'https://www.craftofexile.com/?game=poe2'), ('\n', 'dim')]
        for mod, tier in [x for x in g.disputed if id(x[0]) in mine][:4]:
            out.append((f'สองเว็บให้น้ำหนักไม่ตรงกัน: {mod.name(self.thai)} {mod.number(tier.level)} {SITE_NAMES[0]} {tier.weights[0]} / {SITE_NAMES[1]} {tier.weights[1]}\n', 'warn'))
        if g.missing:
            out.append((f'ใช้น้ำหนักจาก {SITE_NAMES[0]} อย่างเดียว เพราะไม่มีข้อมูลของ {SITE_NAMES[1]} สำหรับฐานนี้\n', 'warn'))
        elif g.lonely:
            out.append((f'{len(g.lonely)} จาก {sum(len(m.tiers) for m in g.mods if m.kind == "normal")} tier มีน้ำหนักจากเว็บเดียว ใช้ค่านั้นกับทั้งสองฝั่ง\n', 'dim'))
        if g.old:
            out.append(('ข้อมูล mod เก่ากว่า 1 สัปดาห์ เพราะติดต่อเว็บไม่ได้\n', 'warn'))
        out.append((f'แผนยังไม่คิดวิธีเหล่านี้: {LEFT_OUT}\n', 'dim'))
        if self.plan.unpriced:
            out.append((f'ไม่มีใครขายตอนนี้ จึงไม่อยู่ในแผน: {", ".join(self.plan.unpriced)}\n', 'dim'))
        return out
