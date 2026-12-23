"""The page for crafting: the item on a card, as it was read and as the player changes it, and below it the plans for it.

The card can be two things.  Either the player wants an item like this one, then everything begins with a white base type.
Or it is the player's own: then what is taken off, changed or added on the card is what the plan has to do.  After each step
the item can be copied from the game again: what is wanted stays, and the plan goes on from what the item is now.
"""
import re
import tkinter as tk
from collections import namedtuple
from tkinter import ttk

from ..core.names import key
from ..craft import worth
from ..craft.mods import OTHER_WAYS, Mod, Tier
from ..craft.odds import SIDES, Want
from ..craft.orbs import bone_of
from ..craft.plan import Hand
from ..craft.reach import reach
from ..craft.words import percent
from .pics import Album
from .style import BACK, BRASS, DESECRATED, DIM, DOTS, EDGE, FONT, GOLD, GOOD, GREY, INK, LINE, LOCKED, MAGIC, PANEL, PREFIX, RAISED, SUFFIX, VALUE, WARN, WELL, Name, Pick, Prose, Rule, Scroll, Tick, shape, whole, wrap

SHORT = {'prefix': 'P', 'suffix': 'S'}
INKS = {'prefix': PREFIX, 'suffix': SUFFIX}
RARITIES = {'normal': 'Normal', 'magic': 'Magic', 'rare': 'Rare'}
MARKS = {'fractured': 'ล็อกอยู่ (Fractured)', 'desecrated': 'Desecrated'}
ROOM = {'normal': 0, 'magic': 1}
MANY = 14                       # modifiers that are listed at once
TWO, LEFT = 1040, 570           # px: a page this wide has two columns, and the first one is this wide
WAYS = (('hand', 'ทำต่อบนชิ้นนี้'), ('white', 'เริ่มจากฐานขาว'), ('keep', 'ไม่ทิ้งชิ้นนี้เลย'))
FIRST_NOTE = ('1. ในเกม ชี้ที่ไอเทมแล้วกด Ctrl+C ไอเทมจะมาอยู่ที่นี่เอง\n'
              '2. เลือกว่าอยากได้ชิ้นแบบนี้ หรือมีชิ้นนี้อยู่แล้วอยากทำต่อ\n'
              '3. แก้ mod บนการ์ดให้เป็นแบบที่ต้องการ แล้วกด "วางแผน"\n'
              '4. ทำตามแผน แล้วกด Ctrl+C ที่ชิ้นนั้นในเกม ขั้นต่อไปจะขึ้นบนเกม\n\n'
              'ใช้ภาพก็ได้ ชี้ที่ไอเทม กด Alt ค้างแล้วกด PrtSc\n'
              'หรือแคปเฉพาะกรอบไอเทมด้วย Win+Shift+S แล้วกด Ctrl+V ที่นี่\n'
              'กด Alt ค้างจะเห็น item level และ tier ทำให้อ่านแม่นขึ้น')
NEXT_NOTE = 'ทำแต่ละขั้นแล้วกด Ctrl+C ที่ชิ้นนั้นในเกม ขั้นต่อไปจะขึ้นบนเกม'
OLD_NOTE = 'การ์ดเปลี่ยนไปแล้ว แผนข้างล่างเป็นของเดิม กด "วางแผน" อีกครั้ง'
CARDS = 20                      # so many cards can be had back
Card = namedtuple('Card', 'gear going item lines riddles plans tellers asked holds mine rarity exact fields')


def _way(mod):
    """Where a modifier comes from, when that is not an ordinary orb."""
    if mod.kind == 'normal':
        return ''
    if mod.kind == 'desecrated':
        return 'Desecration' + (f' ({mod.by})' if mod.by else '')
    return mod.by or OTHER_WAYS.get(mod.kind, f'ต้องใส่รูนที่ปลดล็อก {mod.kind.title()} modifiers')


def _numbers(tier):
    return ' / '.join(f'{low:g}' if low == high else f'{low:g}–{high:g}' for low, high in tier.ranges)


class Line:
    """A modifier on the card."""

    def __init__(self, mod, level, need=True, sure=True, own=False, mark=''):
        self.mod, self.level, self.need, self.sure = mod, level, need, sure
        self.was = (mod, level) if own else None            # what the item has there; None: it is still to come
        self.mark = mark                                    # one of MARKS, or ''
        self.off = False                                    # taken off the card while only an item like it was wanted: the player's own has it all the same

    @property
    def tier(self):
        return next((n for n, t in enumerate(self.mod.tiers) if t.level == self.level), 0)

    @property
    def there(self):
        """Is it on the item as it is wanted?"""
        return self.was is not None and self.was[0] == self.mod and self.was[1] >= self.level


class Riddle:
    """A line of the player's item that is no known modifier. It takes a place all the same, so the player has to say where."""

    def __init__(self, text, side=None):
        self.text, self.side = text, side           # 'prefix', 'suffix', '' when it is no modifier, None: not said yet


class Page:
    """`on` is told what the player does: craft_picture(), craft_paste(), craft_base(name, again), craft_plan(gear, level, wants, base_cost, buy, hand, exact), craft_keep(), craft_trade(what, gear, about), craft_fresh(name), brain(), link(address).
    It is asked for craft_bases(), craft_thai(), craft_div(): the price of a Divine Orb, thai_name(name) and picture_of(name): the address of a picture."""

    def __init__(self, page, on, look):
        self.page, self.on, self.look = page, on, look
        self.album = Album(look, on.picture_of)
        self.item = self.gear_ = None           # what was read last, and what can be on that base type
        self.lines, self.riddles = [], []       # [Line], [Riddle]
        self.plans, self.tellers, self.reach = None, {}, []
        self.asked = None                       # what the plans on this card were asked for with, see App.craft_plan()
        self.made = None                        # the same for those that are there: what was asked last may still be worked out, be refused or come too late
        self.waits = None                       # the Plans for which the one that never gives the item up is being worked out
        self.holds = False                      # has the player chosen the plan that never gives the item up? Then he gets that one after each step, too
        self.again = False                      # did the last item come as the one that is being made?
        self.going = False                      # is there a plan? Then the next item of this base type is the one it is made for, after a step
        self.open = None                        # (side, Line or None) while a modifier is being chosen
        px = look.px
        top = ttk.Frame(page, style='Page.TFrame')
        top.pack(fill='x')
        ttk.Button(top, text='วางภาพหรือข้อความ', style='Page.TButton', command=lambda: self.on.craft_paste()).pack(side='left')
        ttk.Button(top, text='เลือกไฟล์ภาพ…', style='Page.TButton', command=lambda: self.on.craft_picture()).pack(side='left', padx=px(6))
        ttk.Button(top, text='เริ่มใหม่', style='Page.TButton', command=self.clear).pack(side='left')
        self.brain = ttk.Button(top, text='สมองกลาง…', style='Page.TButton', command=lambda: self.on.brain())
        self.brain.pack(side='right')
        state = ttk.Frame(page, style='Page.TFrame')
        state.pack(fill='x', pady=(px(7), px(5)))
        self.dot = tk.Label(state, text='●', bg=BACK, fg=DOTS['wait'], font=(FONT, 9))
        self.dot.pack(side='left', anchor='n')
        self.cards = []                         # the cards that were here before this one, see _all()
        self.last = ttk.Button(state, text='‹ ชิ้นก่อนหน้า', style='Page.Small.TButton', command=self.back)
        self.line = wrap(ttk.Label(state, text='วางภาพหรือข้อความของไอเทม หรือเลือกฐานเอง', style='Page.TLabel', justify='left'))
        self.line.pack(side='left', fill='x', expand=True, padx=(px(5), 0))
        self.sheet = Scroll(page)
        self.sheet.pack(fill='both', expand=True)
        self.left, self.right = (ttk.Frame(self.sheet.inside, style='Page.TFrame') for _ in 'ab')
        self.beside = None                      # does the plan stand beside the card, and not below it?
        self._place(False)
        self.sheet.canvas.bind('<Configure>', lambda e: self._place(e.width >= px(TWO)), add='+')
        self._card(self.left)
        self.picker = ttk.Frame(self.left, style='Raised.TFrame', padding=px(10))
        self._order(self.left)
        self.out = ttk.Frame(self.right, style='Page.TFrame')
        self.out.pack(fill='x', pady=(0, px(4)))
        self._words([(FIRST_NOTE, 'plain')])
        page.bind_all('<<Paste>>', self._paste, add='+')

    def _place(self, beside):
        """The plan comes below the card, or beside it where there is room."""
        if beside == self.beside:
            return
        self.beside, px, inside = beside, self.look.px, self.sheet.inside
        self.left.grid(row=0, column=0, sticky='new')
        self.right.grid(row=0 if beside else 1, column=1 if beside else 0, sticky='new', padx=(px(8) if beside else 0, 0), pady=(0 if beside else px(8), 0))
        inside.columnconfigure(0, weight=0 if beside else 1, minsize=px(LEFT) if beside else 0)
        inside.columnconfigure(1, weight=1 if beside else 0)

    # the card

    def _card(self, inside):
        px = self.look.px
        frame = ttk.Frame(inside, style='Item.TFrame', padding=px(3))
        frame.pack(fill='x', padx=(0, px(4)))
        self.card = card = ttk.Frame(frame, style='Inner.TFrame', padding=(px(11), px(6), px(11), px(10)))
        card.pack(fill='x')
        self.name = Name(card, 'ยังไม่มีไอเทม', GOLD, 16)
        self.name.pack()
        self.thai = ttk.Label(card, text='', style='Note.TLabel')
        self.thai.pack()
        Rule(card, high=px(11)).pack(fill='x', padx=px(20), pady=(px(1), 0))
        f = ttk.Frame(card)
        f.pack(pady=(px(6), px(7)))
        ttk.Label(f, text='ฐาน', style='Note.TLabel').pack(side='left')
        self.base = Pick(f, width=25)
        self.base.configure(postcommand=self._bases)
        self.base.pack(side='left', padx=(px(6), px(12)))
        for event in '<<ComboboxSelected>>', '<Return>', '<FocusOut>':
            self.base.bind(event, self._chosen)
        ttk.Label(f, text='item level', style='Note.TLabel').pack(side='left')
        self.level = ttk.Entry(f, width=4, justify='center')
        self.level.pack(side='left', padx=(px(6), px(10)))
        for event in '<Return>', '<FocusOut>':
            self.level.bind(event, lambda e: self._draw())
        self.rarity = tk.StringVar(card, 'rare')
        self.kind = Pick(f, state='readonly', width=7, values=list(RARITIES.values()))
        self.kind.bind('<<ComboboxSelected>>', lambda e: (self.rarity.set(list(RARITIES)[self.kind.current()]), self.kind.selection_clear(), self._draw()))
        # whose item is it?
        self.mine = tk.BooleanVar(card, False)
        f = ttk.Frame(card)
        f.pack(fill='x', pady=(0, px(6)))
        for n, (text, value) in enumerate((('อยากได้ชิ้นแบบนี้', False), ('มีชิ้นนี้อยู่ อยากทำต่อ', True))):
            ttk.Radiobutton(f, text=text, value=value, variable=self.mine, style='Part.Toolbutton', command=self._draw).grid(row=0, column=n, sticky='ew', padx=(px(4) * n, 0))
            f.columnconfigure(n, weight=1, uniform='two')
        self.rows, self.shown = ttk.Frame(card), {}         # {what a part of the card shows: its frame}
        self.rows.pack(fill='x')

    def _draw(self):
        """The card as it has to be now. What has not changed stays as it is: drawing takes long while a game is running."""
        thai, mine = self.is_thai, self.mine.get()
        if mine:
            self.kind.current(list(RARITIES).index(self.rarity.get()))
            self.kind.pack(side='left')
        else:
            self.kind.pack_forget()
        parts = []              # (what it shows, how it is made)
        for side, room in zip(SIDES, self.gear_.base.room if self.gear_ else ()):
            some = [l for l in self.lines if l.mod.affix == side and (mine or l.need or not l.off)]
            needed = sum(l.need for l in some)
            parts.append((('head', side, needed, room), lambda side=side, needed=needed, room=room: self._head(side, needed, room)))
            parts += [((id(l), l.mod, l.level, l.need, l.sure, l.mark, l.was, thai, mine), lambda l=l: self._line(l, thai, mine)) for l in some]
            if needed < room and self.gear_:
                parts.append((('add', side, room - needed), lambda side=side, left=room - needed: ttk.Button(self.rows, text=f'+ เพิ่ม {side}  (ใส่ได้อีก {left})', style='Add.TButton', command=lambda: self._choose(side))))
        if mine:
            parts += [(('riddle', id(r), r.side), lambda r=r: self._riddle(r)) for r in self.riddles]
        now = {what: self.shown.pop(what, None) or make() for what, make in parts}
        if self.rows.winfo_ismapped() and self.rows.winfo_width() > 1:
            shape([f for f in now.values() if not f.winfo_manager()], self.rows.winfo_width())
        for f in self.shown.values():
            f.destroy()
        self.shown, last = now, None
        for what, f in now.items():
            if not f.winfo_manager():
                there = self.rows.pack_slaves()
                f.pack(fill='x', pady=(self.look.px(5 if what[0] == 'head' else 2), 0), **({'after': last} if last else {'before': there[0]} if there else {}))
            last = f
        self.rows.update_idletasks()            # all of it finds its place before it is drawn: else the whole page is drawn again for each part that moves
        if self._old():
            self.say(OLD_NOTE)
        elif self.line.cget('text') == OLD_NOTE:
            self.say('แผนข้างล่างตรงกับการ์ดแล้ว', 'ok')

    def _old(self):
        """Is the plan below for something else than what the card says now?"""
        if not (self.plans and self.made):
            return False
        _, level, wants, *_, hand, exact = self.made[3]
        return (int(self._number(self.level)), self.wants(), self.hand(), self.exact.get()) != (level, wants, hand, exact)

    def _head(self, side, needed, room):
        px = self.look.px
        head = ttk.Frame(self.rows)
        tk.Label(head, text=side, bg=PANEL, fg=INKS[side], font=(FONT, 9, 'bold')).pack(side='left')
        tk.Label(head, text='●' * min(needed, room) + '○' * max(0, room - needed), bg=PANEL, fg=INKS[side], font=(FONT, 9)).pack(side='left', padx=(px(6), 0))
        if needed > room:
            ttk.Label(head, text=f'เกิน {room} อย่าง', style='Warn.TLabel').pack(side='left', padx=(px(8), 0))
        return head

    def _line(self, l, thai, mine):
        """One modifier: what it is, how good it has to be, and what the plan will do with it."""
        px, own = self.look.px, mine and l.was and l.was[0] == l.mod
        f = ttk.Frame(self.rows, style='Well.TFrame', padding=(px(7), px(3), px(4), px(3)))
        need = tk.BooleanVar(f, l.need)
        l.tick = Tick(f, variable=need, text='', style='Well.TCheckbutton', command=lambda: (setattr(l, 'need', need.get()), self._draw()))
        l.tick.variable = need
        l.tick.grid(row=0, column=0, rowspan=2, padx=(0, px(3)))
        tk.Label(f, text=f'{SHORT[l.mod.affix]}{l.tier + 1}', bg=WELL, fg=INKS[l.mod.affix] if l.need else DIM, font=(FONT, 10, 'bold'), width=3).grid(row=0, column=1, rowspan=2)
        ink = DIM if not l.need else LOCKED if l.mark == 'fractured' else DESECRATED if l.mark == 'desecrated' or l.mod.kind == 'desecrated' else MAGIC
        text = wrap(tk.Label(f, text=l.mod.name(thai), bg=WELL, fg=ink, font=(FONT, 10), justify='left', anchor='w'))
        text.grid(row=0, column=2, sticky='ew', padx=(px(3), 0))
        f.columnconfigure(2, weight=1)
        tiers = [f'T{n} ขึ้นไป  {_numbers(t)}' for n, t in enumerate(l.mod.tiers, 1)]
        l.box = Pick(f, state='readonly', width=min(26, max(15, max(map(len, tiers)) - 3)), style='Well.TCombobox', values=tiers)
        l.box.current(l.tier)
        l.box.bind('<<ComboboxSelected>>', lambda e: (setattr(l, 'level', l.mod.tiers[l.box.current()].level), setattr(l, 'sure', True), self._draw()))
        l.box.grid(row=0, column=3, padx=(px(6), px(2)))
        ttk.Button(f, text='เปลี่ยน', style='Well.Bare.TButton', command=lambda: self._choose(l.mod.affix, l)).grid(row=0, column=4)
        ttk.Button(f, text='✕', style='Well.Bare.TButton', command=lambda: self._drop(l)).grid(row=0, column=5)
        note, colour = (('อ่านไม่แน่ใจ ตรวจก่อนวางแผน', WARN) if not l.sure else ('ไม่จำเป็น ' + ('หายไประหว่างทำก็ได้' if mine and l.was else 'แผนจะไม่คิดถึง mod นี้'), DIM) if not l.need else
                        ('', DIM) if not mine else ('มีอยู่แล้ว', GOOD) if l.there else ('ยังไม่มี จะเติมให้', GOLD) if not l.was else
                        (f'ตอนนี้เป็น {l.was[0].number(l.was[1])} จะทำให้ดีขึ้น' if l.was[0] == l.mod else f'จะเปลี่ยนจาก {l.was[0].name(thai)} {l.was[0].number(l.was[1])}', GOLD))
        opinion = worth.rate(self.gear_.base.page, l.mod)
        note = ' · '.join(filter(None, (_way(l.mod), note))) or opinion.why
        low = tk.Frame(f, bg=WELL)
        low.grid(row=1, column=2, columnspan=4, sticky='ew', padx=(px(3), px(4)))
        if opinion.stars:
            tk.Label(low, text='★' * opinion.stars, bg=WELL, fg=GOLD if l.need else DIM, font=(FONT, 8), anchor='w').pack(side='left', padx=(0, px(5)))
        tk.Label(low, text=note, bg=WELL, fg=colour, font=(FONT, 8), anchor='w').pack(side='left')
        for mark in reversed(MARKS) if own else ():
            lit = tk.BooleanVar(low, l.mark == mark)
            chip = ttk.Checkbutton(low, text=MARKS[mark], variable=lit, style='Well.Chip.Toolbutton', command=lambda mark=mark, lit=lit: (self._mark(l, mark if lit.get() else ''), self._draw()))
            chip.variable = lit
            chip.pack(side='right', padx=(px(4), 0))
        return f

    def _riddle(self, r):
        px = self.look.px
        f = ttk.Frame(self.rows, style='Well.TFrame', padding=(px(7), px(3), px(4), px(3)))
        wrap(tk.Label(f, text=r.text, bg=WELL, fg=DIM, font=(FONT, 10), justify='left', anchor='w')).pack(fill='x')
        low = tk.Frame(f, bg=WELL)
        low.pack(fill='x')
        tk.Label(low, text='อ่านบรรทัดนี้ไม่ออก มันคือ' if r.side is None else 'แผนจะนับว่าเป็น mod ที่ไม่ต้องการ' if r.side else 'ไม่นับเป็น mod', bg=WELL, fg=WARN if r.side is None else DIM, font=(FONT, 8), anchor='w').pack(side='left')
        for side, text in ('', 'ไม่ใช่ mod'), ('suffix', 'suffix'), ('prefix', 'prefix'):
            lit = tk.BooleanVar(low, r.side == side)
            chip = ttk.Checkbutton(low, text=text, variable=lit, style='Well.Chip.Toolbutton', command=lambda side=side, lit=lit: (setattr(r, 'side', side), lit.set(True), self._draw()))
            chip.variable = lit
            chip.pack(side='right', padx=(px(4), 0))
        return f

    def _mark(self, l, mark):
        """An item has at most one locked modifier and one desecrated one."""
        for o in self.lines:
            if mark and o.mark == mark:
                o.mark = ''
        l.mark = mark

    def _drop(self, l):
        """Off the card. What is on the item in hand is only not needed any more: the plan has to know that it is there."""
        if l.was:
            l.mod, l.level = l.was
            l.need, l.off = False, not self.mine.get()
        else:
            self.lines.remove(l)
        self._draw()

    # choosing a modifier

    def _choose(self, side, line=None):
        """Opens the list of modifiers below the card. line: the one that is to be changed."""
        px = self.look.px
        self.open, self.wider, self.chosen = (side, line), False, None
        old, self.picker = self.picker, ttk.Frame(self.left, style='Raised.TFrame', padding=px(10))
        head = ttk.Frame(self.picker, style='On.TFrame')
        head.pack(fill='x')
        ttk.Label(head, text=f'เลือก {side}' + (' แทนของเดิม' if line else ''), style='On.Head.TLabel').pack(side='left')
        ttk.Button(head, text='ปิด', style='On.Small.TButton', command=self._close).pack(side='right')
        ttk.Label(self.picker, text='พิมพ์คำไหนก็ได้ ไทยหรืออังกฤษ เช่น  life  ไฟ  attack speed', style='On.Note.TLabel').pack(anchor='w', pady=(px(3), px(3)))
        self.find = ttk.Entry(self.picker, style='On.TEntry')
        self.find.pack(fill='x', pady=(0, px(6)))
        self.find.bind('<KeyRelease>', lambda e: self._found(new=True))
        self.find.bind('<Escape>', lambda e: self._close())
        self.find.bind('<Return>', lambda e: 'r0' in self.hot and self._tiers(self.listed[0]))
        self.found = tk.Canvas(self.picker, bg=RAISED, highlightthickness=0, bd=0, height=1, width=1)
        self.found.pack(fill='x')
        self.hot, self.at = {}, ''              # {tag: (what a click on it does, its frame, that one's colours)} of what is drawn now; the one at the pointer
        self.found.bind('<Button-1>', lambda e: (hit := self.hot.get(self._under())) and hit[0]())
        self.found.bind('<Motion>', lambda e: self._light(self._under()))
        self.found.bind('<Leave>', lambda e: self._light(''))
        others = [l.mod for l in self.lines if l is not line and l.need]
        self.reach = [r for r in reach(self.gear_, int(self._number(self.level)) or 100, others) if r.mod.affix == side]
        normal = {(r.mod.affix, r.mod.text) for r in self.reach if r.mod.kind == 'normal'}
        self.reach = sorted((r for r in self.reach if r.mod.kind == 'normal' or (r.mod.affix, r.mod.text) not in normal), key=lambda r: (not r.free, r.mod.kind != 'normal', -self._stars(r.mod), -r.chance, r.mod.text))
        self.typed, self.deep = None, 0
        self._found(max(self.card.master.winfo_width(), px(300)) - 2 * px(10))
        self.found.bind('<Configure>', lambda e: e.width != self.broad and self._found(e.width))
        old.destroy()
        self.sheet.add(self.picker, self.card.master, fill='x', padx=(0, px(4)), pady=(px(6), 0))
        self.find.focus_set()

    def _stars(self, mod):
        """How much players want it, 0 to 3."""
        return worth.rate(self.gear_.base.page, mod).stars

    def _close(self):
        self.open = None
        if str(self.page.tk.call('focus', '-lastfor', self.page)).startswith(str(self.picker)):         # else Ctrl+V goes into a field that nobody sees
            self.page.focus_set()
        self.picker.pack_forget()

    def matching(self, text):
        """[Reach] whose words hold all that was typed, in any order, in either language."""
        words = [key(w) for w in text.split() if key(w)]
        return [r for r in self.reach if all(any(w in key(t) for t in (r.mod.text, r.mod.thai, _way(r.mod))) for w in words)]

    def _found(self, wide=0, new=False):
        """The list as one picture: much faster than hundreds of labels. wide: how much room there is; new: something else was typed."""
        text = self.find.get()
        if new and text == self.typed:
            return
        if new:
            self.wider, self.chosen = False, None
        self.typed, self.broad = text, wide or self.broad
        px, thai, c, w = self.look.px, self.is_thai, self.found, self.broad
        c.delete('all')
        self.hot, self.at = {}, ''
        some, y = self.matching(text), 0
        self.listed = some if self.wider else some[:MANY]
        for n, r in enumerate(self.listed):
            tag, usable = f'r{n}', r.free and any(p or r.gifts or r.mod.kind not in ('normal', 'desecrated') for *_, p in r.tiers)
            card = c.create_rectangle(0, y, w - 1, y, fill=PANEL, outline='#383126', tags=tag)
            right, top = w - px(10), y + px(5)
            if r.chance:
                right = c.bbox(c.create_text(right, top, text=('ราว ' if r.mod.kind == 'desecrated' else '') + percent(min(1., r.chance)), anchor='ne', fill=VALUE, font=(FONT, 9), tags=tag))[0] - px(8)
            if stars := self._stars(r.mod):
                right = c.bbox(c.create_text(right, top, text='★' * stars, anchor='ne', fill=GOLD, font=(FONT, 9), tags=tag))[0] - px(8)
            ink = DIM if not usable else DESECRATED if r.mod.kind == 'desecrated' else MAGIC
            y = c.bbox(c.create_text(px(10), top, text=r.mod.name(thai), anchor='nw', width=whole(c, r.mod.name(thai), (FONT, 10), right - px(10)), fill=ink, font=(FONT, 10), tags=tag))[3]
            say = 'มีกลุ่มเดียวกันอยู่แล้ว' if not r.free else ' · '.join(filter(None, (_way(r.mod), f'{r.gifts[0]} ให้ได้แน่นอน' if r.gifts and not r.mod.by else '')))
            if say:
                y = c.bbox(c.create_text(px(10), y, text=say, anchor='nw', width=w - px(20), fill=DIM, font=(FONT, 8), tags=tag))[3]
            y += px(4)
            if r is self.chosen:
                y = self._tiles(r, y + px(2), w)
            c.coords(card, 0, card and top - px(5), w - 1, y)
            if usable:
                self.hot[tag] = lambda r=r: self._tiers(r), card, PANEL, '#383126'
            y += px(4)
        left = len(some) - len(self.listed)
        if left:
            card = c.create_rectangle(0, y, w - 1, y + px(26), fill=RAISED, outline=LINE, tags='more')
            c.create_text(w / 2, y + px(13), text=f'แสดงอีก {left} อย่าง', fill=DIM, font=(FONT, 9), tags='more')
            self.hot['more'] = lambda: (setattr(self, 'wider', True), self._found()), card, RAISED, LINE
            y += px(28)
        if not some:
            y = c.bbox(c.create_text(0, y, text='ไม่มี mod ที่ตรงกับคำนี้บนฐานนี้', anchor='nw', fill=DIM, font=(FONT, 9)))[3]
        if y > self.deep:               # it only grows, with some room for the tiers: when its height changes the whole page is drawn again
            self.deep = y + (0 if self.chosen else px(116))
            c.configure(height=self.deep)

    def _under(self):
        """The tag of what can be clicked at the pointer, or ''."""
        return next((t for t in self.found.gettags('current') if t in self.hot), '')

    def _light(self, tag):
        """What can be clicked shows it while the pointer is there."""
        if tag != self.at:
            for t, lit in (self.at, False), (tag, True):
                if t in self.hot:
                    _, card, fill, line = self.hot[t]
                    self.found.itemconfigure(card, fill='#241f17' if lit else fill, outline=BRASS if lit else line)
            self.at = tag
            self.found.configure(cursor='hand2' if tag else '')

    def _tiers(self, r):
        """The tiers of the modifier that was clicked, or no more."""
        self.chosen = None if r is self.chosen else r
        self._found()

    def _tiles(self, r, y, w):
        """Draws the tiers to choose from, and tells where they end."""
        c, px, level = self.found, self.look.px, int(self._number(self.level)) or 100
        y = c.bbox(c.create_text(px(10), y, text='เลือก tier ต่ำสุดที่รับได้ ดีกว่านั้นก็ใช้ได้', anchor='nw', fill=DIM, font=(FONT, 9)))[3] + px(4)
        wide, high = (w - px(20) - px(8)) / 3, px(24)
        for i, (n, t, chance) in enumerate(r.tiers):
            x, top, tag, there = px(10) + i % 3 * (wide + px(4)), y + i // 3 * (high + px(4)), f't{n}', t.level <= level
            tile = c.create_rectangle(x, top, x + wide, top + high, fill='#1f1c17' if there else PANEL, outline=EDGE if there else LINE, tags=tag)
            c.create_text(x + wide / 2, top + high / 2, text=f'T{n}   {_numbers(t)}' + (f'   {percent(chance)}' if chance and there else '' if there else f'   ilvl {t.level}'), fill=INK if there else GREY, font=(FONT, 9), tags=tag)
            if there:
                self.hot[tag] = lambda t=t: self._take(r.mod, t.level), tile, '#1f1c17', EDGE
        return y + (len(r.tiers) + 2) // 3 * (high + px(4)) + px(2)

    def _take(self, mod, level):
        side, line = self.open
        if line not in self.lines:          # a new one, or the line has been taken off in the meantime
            self.lines.append(Line(mod, level))
        else:
            line.mod, line.level, line.need, line.sure = mod, level, True, True
        self._close()
        self._draw()
        self.sheet.top()

    # what else has to be known, and the button

    def _order(self, inside):
        px = self.look.px
        f = ttk.Frame(inside, style='Card.TFrame', padding=(px(12), px(9)))
        f.pack(fill='x', padx=(0, px(4)), pady=(px(6), 0))
        g = ttk.Frame(f)
        g.pack(fill='x')
        self.cost = self._field(g, 0, 'ราคาฐานขาว', '1', 'base')
        self.buy = self._field(g, 1, 'ราคาของเสร็จแล้ว', '', 'finished')
        for n in range(2):
            g.columnconfigure(n, weight=1, uniform='two')
        self.exact = tk.BooleanVar(f, False)
        low = ttk.Frame(f)
        low.pack(fill='x', pady=(px(7), 0))
        self.go = ttk.Button(low, text='วางแผน', style='Gold.TButton', command=self._go)
        self.go.pack(side='left')
        Tick(low, text='ไม่เอา mod อื่นปน', variable=self.exact, command=self._draw).pack(side='left', padx=(px(12), 0))
        ttk.Button(low, text='ดึงข้อมูล mod ใหม่', style='Small.TButton', command=lambda: self.gear_ and self.on.craft_fresh(self.gear_.base.name)).pack(side='right')

    def _field(self, parent, column, text, value, what):
        """A price that the player can look up on the trade site. what: is searched for there."""
        px = self.look.px
        f = ttk.Frame(parent)
        f.grid(row=0, column=column, sticky='w')
        ttk.Label(f, text=text, style='Note.TLabel').pack(side='left')
        box = ttk.Entry(f, width=7, justify='right')
        box.insert(0, value)
        box.pack(side='left', padx=(px(6), px(4)))
        ttk.Label(f, text='ex', style='Note.TLabel').pack(side='left')
        ttk.Button(f, text='เว็บเทรด ↗', style='Small.TButton', command=lambda: self._trade(what)).pack(side='left', padx=(px(6), 0))
        return box

    def _trade(self, what):
        """Opens the trade site with the filters for a white base type, or for an item as it is wanted."""
        level = int(self._number(self.level))
        if not self.gear_:
            return self.say('ยังไม่มีไอเทม วางภาพหรือเลือกฐานก่อน', 'bad')
        if what == 'finished' and not self.wants():
            return self.say('เลือก mod ที่ต้องการอย่างน้อย 1 อย่างก่อน', 'bad')
        if what == 'base' and not 1 <= level <= 100:
            return self.say('ใส่ item level ก่อน จะได้หาฐานที่ใช้ได้', 'bad')
        self.on.craft_trade(what, self.gear_, self.wants() if what == 'finished' else level)

    def _price(self, box):
        """What stands in a field for a price, in Exalted Orbs: '5', '1,250' or '2 div'. None when nobody can tell what is meant."""
        said = re.fullmatch(r'\s*([\d,]*\.?\d+)\s*(?:(ex|div|d)(?:alted|ine)?(?:\s+orbs?)?)?\s*', box.get() or '0', re.I)
        if not said or said[2] and said[2].lower() != 'ex' and not self.on.craft_div():
            return None
        return min(1e9, float(said[1].replace(',', '')) * (self.on.craft_div() if said[2] and said[2].lower() != 'ex' else 1))

    @staticmethod
    def _number(box):
        try:
            v = float(box.get().replace(',', ''))
        except ValueError:
            return 0.
        return v if 0 <= v < 1e9 else 0.

    @property
    def is_thai(self):
        """Are modifiers shown in Thai? As on the item that was read, or else in the game."""
        return bool(self.item and self.item.thai) or self.on.craft_thai()

    # what the player does

    def _paste(self, e):
        """Ctrl+V anywhere on this page, but not in a field that can be written in: there it means what it always means."""
        if isinstance(e.widget, str):           # the open list of a combobox
            return
        if self.page.winfo_ismapped() and e.widget.winfo_toplevel() == self.page.winfo_toplevel() and not (e.widget.winfo_class() in ('TEntry', 'TCombobox', 'TSpinbox') and str(e.widget.cget('state')) not in ('readonly', 'disabled')) and not (e.widget.winfo_class() == 'Text' and str(e.widget.cget('state')) == 'normal'):
            self.on.craft_paste()

    def _bases(self):
        said = self.base.get().lower().strip()
        some = [n for n in self.on.craft_bases() if said in n.lower()]
        self.base.configure(values=sorted(some, key=lambda n: (not n.lower().startswith(said), n))[:300])

    def _chosen(self, e=None):
        name = next((n for n in self.on.craft_bases() if n.lower() == self.base.get().lower().strip()), '') if self.base.get().strip() else ''
        now = self.gear_.base.name if self.gear_ else ''
        self.base.selection_clear()
        again = self.item is not None and not self.item.base and not (e and e.type == tk.EventType.FocusOut)            # the same one is chosen once more: the last picture could not be read without it
        if name and (name != now or again):
            self.on.craft_base(name, self.item is not None and not (self.item.base and self.item.sure))         # then the picture says more once this is known
        elif not name and now:
            self.base.set(now)

    def wants(self):
        return [Want(l.mod, l.level) for l in self.lines if l.need]

    def hand(self):
        """The player's own item, as it is now; None when only one like it is wanted."""
        if not self.mine.get():
            return None
        there = tuple((*l.was, l.mark) for l in self.lines if l.was) + tuple((Mod('unknown', r.side, (r.text,), r.text, '', (Tier(0, (0, 0), (), r.text),)), 0, '') for r in self.riddles if r.side)
        most = max(sum(m.affix == side for m, *_ in there) for side in SIDES)
        return Hand('rare' if most > 1 else 'magic' if most and self.rarity.get() == 'normal' else self.rarity.get(), there)

    def _go(self):
        level = int(self._number(self.level))
        if not self.gear_:
            return self.say('ยังไม่มีไอเทม วางภาพหรือเลือกฐานก่อน', 'bad')
        if not 1 <= level <= 100:
            self.level.focus_set()
            return self.say('ใส่ item level ก่อน ในเกมกด Alt ค้างที่ไอเทมจะเห็นเลขนี้', 'bad')
        hand = self.hand()
        if hand and self.item and self.item.state:
            return self.say('ไอเทมนี้คราฟต่อไม่ได้แล้ว เลือก "อยากได้ชิ้นแบบนี้" แทน', 'bad')
        if hand and any(r.side is None for r in self.riddles):
            return self.say('มีบรรทัดที่อ่านไม่ออก เลือกก่อนว่าเป็น prefix หรือ suffix ไม่งั้นแผนจะคิดว่าช่องนั้นว่าง', 'bad')
        for side, room in zip(SIDES, self.gear_.base.room):
            if hand and (n := sum(m.affix == side for m, *_ in hand.mods)) > room:
                return self.say(f'ชิ้นนี้มี {side} {n} อย่าง แต่ฐานนี้มีได้ {room} ตรวจการ์ดอีกครั้ง', 'bad')
        prices = [self._price(box) for box in (self.cost, self.buy)]
        if None in prices:
            box = (self.cost, self.buy)[prices.index(None)]
            box.focus_set()
            return self.say(f'อ่านราคา "{box.get()}" ไม่ออก ใส่เป็นตัวเลข เช่น 5 หรือ 2 div', 'bad')
        asked = self.on.craft_plan(self.gear_, level, self.wants(), *prices, hand, self.exact.get())
        self.going = self.going or bool(asked)          # from now on it is the one that is being made: when its plan is ready something else may be on the card
        return asked

    # told by the program

    def say(self, text, state='wait'):
        self.line.configure(text=text)
        self.dot.configure(fg=DOTS[state])

    def busy(self, text):
        self.say(text)

    def _all(self):
        """Everything there is on the page."""
        return Card(self.gear_, self.going, self.item, self.lines, self.riddles, self.plans, self.tellers, self.made, self.holds, self.mine.get(), self.rarity.get(), self.exact.get(), [box.get() for box in (self.level, self.buy, self.cost)])

    def _put(self, *texts):
        """New texts for the first fields: item level, price of a finished item, price of a white base."""
        for box, text in zip((self.level, self.buy, self.cost), texts):
            box.delete(0, 'end')
            box.insert(0, text)

    def _keep(self):
        """Something else is about to take the place of this card. It may be an item of which somebody only wanted to know the price: so the card can be had back."""
        if self.lines:
            self.cards = [*self.cards, self._all()]
            if len(self.cards) > CARDS:         # what is being worked on stays longest
                self.cards.pop(next((n for n, c in enumerate(self.cards) if not c.going), 0))
            self.last.pack(side='right', anchor='n', before=self.line, padx=(self.look.px(6), 0))

    def back(self, n=-1):
        """The card from before is here again. Pressed again and again, all of them come by."""
        now, self.waits = self.cards.pop(n), None
        if self.lines:
            self.cards.insert(0, self._all())
        if not self.cards:
            self.last.pack_forget()
        self.gear_, _, self.item, self.lines, self.riddles, self.plans, self.tellers, self.asked, self.holds, *_ = now
        self.going, self.made = now.going or bool(self.plans), self.asked
        self._close()
        self.mine.set(now.mine)
        self.rarity.set(now.rarity)
        self.exact.set(now.exact)
        self._put(*now.fields)
        self._title()
        self._draw()
        if self.plans:
            self.way = tk.StringVar(self.page, 'keep' if self.holds and 'keep' in self.tellers else self.plans.best())
            self._show()
        else:
            self._advise()
        self.sheet.top()
        self.say(*(OLD_NOTE,) if self._old() else (f'กลับมาที่ {self.gear_.base.name}', 'ok'))

    def crafts(self, base):
        """Is an item of this base type being worked on? Then the next one that comes is that one after a step. The price of others may have been asked for in between."""
        if not (self.going and self.gear_.base.name == base):
            n = next((n for n, c in reversed(list(enumerate(self.cards))) if c.going and c.gear.base.name == base), None)
            if n is None:
                return False
            self.back(n)
        return True

    def _title(self):
        """The name of the base type on the card and in its field."""
        name = self.gear_.base.name if self.gear_ else ''
        self.base.set(name)
        self.name.put(name or 'ยังไม่มีไอเทม', GOLD)
        self.thai.configure(text=self.on.thai_name(name) if name else '')

    def clear(self):
        """Nothing is on the card any more, and the next item is a new one."""
        self.on.craft_stop()
        self._keep()
        self.cards = [c._replace(going=False) for c in self.cards]
        self.item = self.gear_ = self.plans = None
        self.lines, self.riddles, self.going, self.again, self.holds = [], [], False, False, False
        self._close()
        self._put('', '', '1')
        self._title()
        self._draw()
        self._words([(FIRST_NOTE, 'plain')])
        self.sheet.top()
        self.say('วางภาพหรือข้อความของไอเทม หรือเลือกฐานเอง')

    def _based(self, gear):
        """This is the base type now. What was chosen stays where it still can be."""
        kept, before, self.gear_ = self.lines, self.gear_, gear
        if not before or before.base.name != gear.base.name:
            self.going = False
            self._put(self.level.get(), '', '1')
        self._close()
        self.lines = []
        for l in kept:
            mod = next((m for m in gear.mods if (m.affix, m.text, m.by) == (l.mod.affix, l.mod.text, l.mod.by)), None)
            if mod and any(t.level == l.level for t in mod.tiers):
                new = Line(mod, l.level, l.need, l.sure, mark=l.mark)
                new.was, new.off = l.was, l.off
                self.lines.append(new)
        self._title()
        self._draw()

    def show_gear(self, gear, thai=False):
        """The player has chosen this base type."""
        self._based(gear)
        self._advise()
        self.say(f'{gear.base.name} มี mod ให้เลือก {len({(m.affix, m.text) for m in gear.mods if m.affix})} อย่าง' + (' · ติดต่อเว็บไม่ได้ จึงใช้ข้อมูลเดิม' if gear.old else ''), 'wait' if gear.old else 'ok')

    def show_item(self, item, gear):
        """What was read: the player looks it over before anything is worked out."""
        self.waits = None
        if not item.base:
            self.item = item
            return self.say('ไม่พบไอเทมในภาพนี้ แคปให้เห็นกรอบไอเทมทั้งกรอบ หรือเลือกฐานเอง', 'bad')
        lines = []
        for f in item.mods:
            mod = f.mod if f.mod.kind in ('normal', 'desecrated') else next((m for m in gear.mods if m.kind == 'normal' and (m.affix, m.text) == (f.mod.affix, f.mod.text) and any(t.level == f.level for t in m.tiers)), f.mod)        # the same one by way of an essence
            mark = getattr(f, 'mark', '')
            lines.append(Line(mod, f.level, True, f.sure, True, mark if mark in (*MARKS, 'crafted') else 'desecrated' if mod.kind == 'desecrated' else ''))
        goal = [l for l in self.lines if l.need] if self.going and self.gear_.base.name == item.base and not item.state else []
        if not (goal and self.mine.get()):
            self._keep()
        known = {r.text: r.side for r in self.riddles} if goal else {}          # what the player has said about a line holds after the next step, too
        self.item, self.riddles = item, [Riddle(text, known.get(text)) for text in item.rest]
        count = [sum(l.mod.affix == side for l in lines) for side in SIDES]
        self.rarity.set(getattr(item, 'rarity', '') if getattr(item, 'rarity', '') in RARITIES else 'rare' if max(count) > 1 else 'magic' if any(count) else 'normal')
        self.again = bool(goal)
        if goal or item.state:
            self.mine.set(bool(goal))
        self.lines, self.going = self._goes_on(goal, lines) if goal else lines, bool(goal)
        self.holds = self.holds and self.going
        self._based(gear)
        if goal:
            self._put(str(item.level or self.level.get()))
        else:
            self._put(str(item.level or ''), '')
        unsure, told = sum(not f.sure for f in item.mods), []
        if item.state:
            told.append({'corrupted': 'ไอเทมนี้ corrupted แล้ว คราฟต่อไม่ได้ แผนจะเริ่มจากฐานใหม่', 'mirrored': 'ไอเทมนี้เป็น mirrored คราฟต่อไม่ได้ แผนจะเริ่มจากฐานใหม่',
                         'sanctified': 'ไอเทมนี้ sanctified แล้ว คราฟต่อไม่ได้ แผนจะเริ่มจากฐานใหม่',
                         'unidentified': 'ไอเทมยังไม่ identify จึงไม่เห็น mod'}.get(item.state, item.state))
        if not item.sure:
            told.append('อ่านชื่อฐานได้ไม่ชัด ตรวจช่องฐานด้วย')
        if unsure:
            told.append(f'{unsure} อย่างไม่แน่ใจ ตรวจก่อนวางแผน')
        unread = [r.text for r in self.riddles if r.side is None]
        if unread:
            told.append(f'อ่านไม่ออก {len(unread)} บรรทัด: {unread[0][:40]}')
        if not item.level and not goal:
            told.append('ไม่เห็น item level ใส่เองก่อนวางแผน')
        if goal and not told:           # after a step of the plan: on with the next one
            self.say('อ่านชิ้นที่กำลังทำแล้ว กำลังหาขั้นต่อไป')
            return self._go()           # what it says when it refuses stays to be read
        self._advise()
        self.sheet.top()
        self.say(f'อ่าน {item.base} ได้ {len(item.mods)} mod' + (' · ' + ' · '.join(told) if told else ' ครบ'), 'wait' if told else 'ok')

    @staticmethod
    def _goes_on(goal, lines):
        """The card after a step: what was wanted is still wanted, and what the item has now is what it has."""
        out, left = [], list(lines)
        for g in goal:
            new = Line(g.mod, g.level)
            now = next((l for l in left if l.mod.affix == g.mod.affix and set(l.mod.groups) & set(g.mod.groups)), None)
            if now:
                left.remove(now)
                new.was, new.mark, new.sure = now.was, now.mark, now.sure
            out.append(new)
        for l in left:
            l.need = False
        return out + left

    @property
    def wide(self):
        """px a card of the plan has in width."""
        now = self.right.winfo_width()
        return (now if now > 50 else self.look.px(LEFT)) - self.look.px(4)

    def _fill(self, make, show=False):
        """What stands below the button anew."""
        old, self.out = self.out, ttk.Frame(self.right, style='Page.TFrame')
        make()
        self.sheet.swap(old, self.out, show, fill='x', pady=(0, self.look.px(4)))

    def _words(self, pieces):
        """Plain text where the plan stands otherwise."""
        def make():
            self.prose = self._part(pieces)
        self._fill(make)

    def _advise(self, theme=''):
        """What the item is worth in the eyes of players, and what could be aimed for, as long as there is no plan. theme: the kind of build, one of worth.THEMES."""
        self.plans, self.tellers = None, {}
        gear, px, thai = self.gear_, self.look.px, self.is_thai
        level, kinds, item = int(self._number(self.level)), worth.builds(gear.base.page), self.item

        def make():
            verdict = worth.judge(gear, item.mods, item.rest, item.state) if item and item.mods and item.base == gear.base.name else None
            if verdict:
                price = ttk.Frame(self.out, style='Page.TFrame')
                price.pack(fill='x', padx=(0, px(4)), pady=(0, px(4)))
                ttk.Label(price, text='ชิ้นที่อ่านมา', style='Page.Head.TLabel').pack(side='left')
                ttk.Button(price, text='ชิ้นแบบนี้ขายกันเท่าไร ↗', style='Page.Small.TButton', command=lambda: self.on.craft_trade('similar', gear, item._replace(mods=tuple(worth.pick(gear, item.mods))))).pack(side='right')
                self._part([('ชิ้นนี้ ', 'gold'), (verdict.text + (f' · เหมาะกับสาย{worth.THEMES[verdict.theme]}' if verdict.theme != 'any' else '') + '\n', 'plain'),
                            ('แก้การ์ดให้เป็นแบบที่ต้องการ แล้วกด "วางแผน" เอาเครื่องหมายถูกออกจาก mod ที่ไม่จำเป็น แผนจะถูกลงมาก', 'dim')])
            else:
                self._part([('เพิ่ม mod ที่ต้องการบนการ์ด แล้วกด "วางแผน"\n', 'plain')])
            chosen = theme or (verdict.theme if verdict and verdict.theme in kinds else kinds[0])
            sets = worth.suggest(gear, chosen, level)
            if not sets:
                return
            head = ttk.Frame(self.out, style='Page.TFrame')
            head.pack(fill='x', padx=(0, px(4)), pady=(px(6), px(4)))
            ttk.Label(head, text='ยังไม่รู้จะทำอะไร ลองชุดเหล่านี้', style='Page.Head.TLabel').pack(side='left')
            self.build = tk.StringVar(self.page, chosen)
            for kind in reversed(kinds) if len(kinds) > 1 else ():
                ttk.Radiobutton(head, text=worth.THEMES[kind], value=kind, variable=self.build, style='Page.Part.Toolbutton', command=lambda: self._advise(self.build.get())).pack(side='right', padx=(px(4), 0))
            for name, wants in sets.items():
                f = ttk.Frame(self.out, style='Card.TFrame', padding=(px(12), px(8)))
                f.pack(fill='x', padx=(0, px(4)), pady=(0, px(4)))
                ttk.Button(f, text='ใช้ชุดนี้', style='Small.TButton', command=lambda wants=wants: self._aim(wants)).pack(side='right', anchor='n')
                text = Prose(f, fit=True)
                text.show([(worth.GOALS[name].name, 'gold'), (f'  {worth.GOALS[name].about}\n', 'dim')] + [(('  ·  ' if n else '') + f'{w.mod.name(thai)} {w.mod.number(w.level)}', 'plain') for n, w in enumerate(wants)], self.wide - 2 * px(12) - px(74))
                text.pack(side='left', fill='x', expand=True)
            self._part([('ดาวและชุดเหล่านี้เป็นความเห็นของผู้เล่น ไม่ใช่ราคาขาย', 'dim')])
        self._fill(make)

    def _aim(self, wants):
        """These modifiers are wanted now. What the player's own item has stays on the card."""
        goal, there = [Line(w.mod, w.level) for w in wants], []
        for l in self.lines:
            if l.was:
                own = Line(*l.was, mark=l.mark)
                own.was = l.was
                there.append(own)
        self.lines = self._goes_on(goal, there)
        for l in self.lines:
            l.off = not (l.need or self.mine.get())
        self._draw()
        self.sheet.top()
        self.say('ใส่ชุดนี้บนการ์ดแล้ว ปรับได้ตามใจ แล้วกด "วางแผน"', 'ok')

    def show_plans(self, plans, tell):
        """plans: plan.Plans; tell(plan) gives the Teller for one of them."""
        self.plans, self.made, self.going, self.waits = plans, self.asked, True, None
        self.tellers = {way: tell(getattr(plans, way)) for way, _ in WAYS if getattr(plans, way)}
        self.way = tk.StringVar(self.page, 'keep' if self.holds and plans.keep else plans.best())
        self.say(self._cost() + (' · ทำต่อจากชิ้นเดิม ถ้าเป็นชิ้นอื่น กด "เริ่มใหม่" แล้ววางอีกครั้ง' if self.again else ''), 'ok')
        self.again = False
        self._show()
        if self._old():             # it was changed while the plan was worked out
            self.say(OLD_NOTE)

    def show_keep(self, plan, tell):
        """The plan that never gives the item up; None when there is none."""
        self.plans, self.waits = self.plans._replace(keep=plan, later=False), None
        if plan:
            self.tellers['keep'] = tell(plan)
            self.way.set('keep')
        self._show()
        self.say(f'แผนที่ไม่ทิ้งชิ้นนี้เลย ต้นทุนเฉลี่ย {self.tellers["keep"].money(plan.cost)}' if plan else 'ทำชิ้นนี้ให้เป็นแบบนั้นโดยไม่ทิ้งเลยไม่ได้ หรือแพงจนไม่มีใครทำ', 'ok' if plan else 'wait')
        if self._old():
            self.say(OLD_NOTE)

    def _show(self):
        """The plan that was chosen. The one that never gives the item up is worked out only when somebody wants to see it."""
        if self.way.get() not in self.tellers:
            self.way.set(self.seen)
            waits, self.waits = self.waits, self.plans
            return waits is self.plans or self.on.craft_keep()          # asked for once is enough
        self.seen = self.way.get()
        self.holds = self.seen == 'keep' or self.holds and self.plans.later
        self._fill(lambda: self._plan(self.tellers[self.seen]), True)

    def _plan(self, teller):
        """The plan that is chosen, card by card."""
        px, plan = self.look.px, teller.plan
        ways = [(w, t) for w, t in WAYS if w in self.tellers or w == 'keep' and self.plans.later]
        if len(ways) > 1:
            f = ttk.Frame(self.out, style='Page.TFrame')
            f.pack(fill='x', padx=(0, px(4)), pady=(0, px(6)))
            cheap = min(self.tellers, key=lambda w: (getattr(self.plans, w).cost, w != self.plans.best())) if len({len(t.plan.aside) for t in self.tellers.values()}) == 1 else None         # what leaves a modifier out is not the same item for less
            for n, (name, title) in enumerate(ways):
                text = f'{title}\n' + (f'≈ {teller.money(getattr(self.plans, name).cost)}' + ('  ถูกสุด' if name == cheap else '') if name in self.tellers else 'กดเพื่อคิดแผนนี้')
                ttk.Radiobutton(f, text=text, value=name, variable=self.way, style='Page.Part.Toolbutton', command=self._show).grid(row=0, column=n, sticky='nsew', padx=(px(4) * bool(n), 0))
                f.columnconfigure(n, weight=1, uniform='ways')
        elif self.barred:
            f = ttk.Frame(self.out, style='Alarm.TFrame', padding=px(9))
            f.pack(fill='x', padx=(0, px(4)), pady=(0, px(6)))
            wrap(ttk.Label(f, text='ชิ้นนี้ทำให้เป็นแบบนั้นไม่ได้ เพราะมี mod ที่ล็อกอยู่ขวางไว้ แผนข้างล่างจึงเริ่มจากฐานขาว', style='Alarm.TLabel', justify='left'), self.wide - 2 * px(9)).pack(fill='x')
        self._part(teller.summary()[1:])
        if plan.steps or plan.aside:
            head = ttk.Frame(self.out, style='Page.TFrame')
            head.pack(fill='x', pady=(px(8), px(2)))
            ttk.Label(head, text='ขั้นตอน', style='Page.Head.TLabel').pack(side='left')
            ttk.Button(head, text='คัดลอกแผน', style='Page.Small.TButton', command=lambda: self._copy(teller)).pack(side='right', padx=(0, px(4)))
            self._part([('เริ่ม: ', 'gold'), (teller.begin() + '\n', 'plain'), (NEXT_NOTE + '\n', 'dim')], 6)
            for n, step in enumerate(plan.steps, 1):
                self._step(n, step, teller)
            for name, text in teller.last():
                self._part([(f'สุดท้าย: {name}\n', 'step'), (text + '\n', 'warn')])
        else:
            return
        for title, pieces, open_ in (('จุดที่ควรหยุด', teller.stops(), True), ('ถ้าไอเทมเป็นแบบนี้ ให้ทำสิ่งนี้', teller.cases(), False), ('ของที่ต้องเตรียม (เฉลี่ย)', teller.shopping(), False),
                                     ('แนวทางในสมองกลางที่เกี่ยวข้อง', teller.brain(), bool(teller.guides)), ('ที่มาและข้อจำกัด', teller.sources(), False)):
            if len(pieces) > 1:
                self._fold(title, pieces[1:], open_)

    def _copy(self, teller):
        self.page.clipboard_clear()
        self.page.clipboard_append(''.join(t for t, *_ in teller.all()))
        self.say('คัดลอกแผนแล้ว', 'ok')

    def _part(self, pieces, gap=0):
        px = self.look.px
        f = ttk.Frame(self.out, style='Card.TFrame', padding=(px(12), px(8)))
        f.pack(fill='x', padx=(0, px(4)), pady=(px(gap), px(4)))
        prose = Prose(f, lambda address: self.on.link(address), fit=True)
        prose.show(pieces, self.wide - 2 * px(12))
        prose.pack(fill='x')
        return prose

    def _step(self, n, step, teller):
        px = self.look.px
        card = ttk.Frame(self.out, style='Card.TFrame', padding=(px(9), px(8), px(12), px(8)))
        card.pack(fill='x', padx=(0, px(4)), pady=(0, px(4)))
        ring = tk.Label(card, image=self.album.number(n), text=str(n), compound='center', bg=PANEL, fg=GOLD, font=(FONT, 9, 'bold'), bd=0, padx=0)
        ring.grid(row=0, column=0, sticky='n', pady=(px(3), 0))
        signs = ttk.Frame(card)
        signs.grid(row=0, column=1, sticky='n', padx=(px(7), px(9)))
        for name in step.act.uses:
            tk.Label(signs, image=self.album.get(name), bg=PANEL).pack(side='left')
        names = ttk.Frame(card)
        names.grid(row=0, column=2, sticky='ew')
        for name in step.act.uses:
            Name(names, name, GOLD, 12).pack(anchor='w')
            thai = self.on.thai_name(name)
            if thai:
                ttk.Label(names, text=thai, style='Dim.TLabel').pack(anchor='w')
        sure = teller.chance(step)
        tk.Label(card, text=sure, bg=PANEL, fg=GOOD if sure == 'แน่นอน' else VALUE, font=(FONT, 10, 'bold')).grid(row=0, column=3, sticky='ne')
        card.columnconfigure(2, weight=1)
        prose = Prose(card, lambda address: self.on.link(address), fit=True)
        prose.show(teller.step(step), self.wide - px(9) - px(12) - ring.winfo_reqwidth() - px(7))
        prose.grid(row=1, column=1, columnspan=3, sticky='ew', padx=(px(7), 0), pady=(px(5), 0))

    def _fold(self, title, pieces, open_):
        """A part that can be opened and closed."""
        px = self.look.px
        box = ttk.Frame(self.out, style='Page.TFrame')
        box.pack(fill='x', padx=(0, px(4)), pady=(px(3), 0))
        button = ttk.Button(box, style='Page.Fold.TButton')
        button.pack(fill='x')
        inside = ttk.Frame(box, style='Card.TFrame', padding=(px(12), px(8)))
        shown = []

        def turn():
            if inside.winfo_manager():
                inside.pack_forget()
            else:
                if not shown:
                    shown.append(Prose(inside, lambda address: self.on.link(address), fit=True))
                    shown[0].show(pieces, self.wide - 2 * px(12))
                    shown[0].pack(fill='x')
                inside.pack(fill='x', pady=(px(2), 0))
            button.configure(text=('▾  ' if inside.winfo_manager() else '▸  ') + title)
        button.configure(text='▸  ' + title, command=turn)
        if open_:
            turn()

    def failed(self, text):
        self.waits = None
        if self.gear_:          # what could not be had is not on the card
            self.base.set(self.gear_.base.name)
        self.say(text, 'bad')

    def late(self):
        """A plan has come, but something else is on the card by now."""
        self.waits = None
        if self.plans:              # which has a plan of its own
            return self.say(*(OLD_NOTE,) if self._old() else (self._cost(), 'ok'))
        self.say('การ์ดเปลี่ยนไปแล้ว กด "วางแผน" อีกครั้ง' if self.gear_ else 'วางภาพหรือข้อความของไอเทม หรือเลือกฐานเอง')

    @property
    def barred(self):
        """Was a plan asked for with the player's own item, and there is none, because a locked modifier is in the way?"""
        return bool(self.made and self.made[3][6] and self.plans.white and not self.plans.hand)

    def advice(self):
        """What is told over the game after a step."""
        return 'ชิ้นนี้ทำให้เป็นแบบนั้นไม่ได้ มี mod ที่ล็อกอยู่ขวางไว้ ต้องเริ่มจากฐานขาว' if self.barred else self.tellers[self.way.get()].next()

    def _cost(self):
        """What the plan that is shown costs, as a line."""
        teller = self.tellers[self.way.get()]
        return f'แผนของ {teller.plan.base} ต้นทุนเฉลี่ย {teller.money(teller.plan.cost)}'

    def guides(self, count, working):
        self.brain.configure(text=f'สมองกลาง ({count})' + (' · กำลังสรุป' if working else '') + '…')
