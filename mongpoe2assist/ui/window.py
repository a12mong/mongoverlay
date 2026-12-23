"""The control window. All texts for the player are in Thai."""
import re
import tkinter as tk
from tkinter import ttk

import cv2
import numpy as np

from .. import __version__
from ..core import paths, prices, screen
from ..overlay import lootfilter
from . import craft
from .brain import HELPERS
from .pics import fit
from .style import BACK, DOTS, FONT, GOLD, PANEL, Look, Name, Scroll, any_layout, dark, wrap

KEY_NAMES = {'': 'ไม่ใช้', 'alt': 'Alt', 'ctrl': 'Ctrl', 'shift': 'Shift', 'capslock': 'Caps Lock', 'tab': 'Tab', 'mouse4': 'เมาส์ปุ่ม 4', 'mouse5': 'เมาส์ปุ่ม 5',
             'insert': 'Insert', 'home': 'Home', 'end': 'End', 'pageup': 'Page Up', 'pagedown': 'Page Down', 'pause': 'Pause', 'scrolllock': 'Scroll Lock'}
KEYS = {'': KEY_NAMES[''], **{k: KEY_NAMES.get(k, k.upper()) for k in screen.KEYS}}
UNITS = {'auto': 'อัตโนมัติ (ต่ำกว่า 1 div แสดงเป็น ex)', 'ex': 'Exalted Orb (ex)', 'div': 'Divine Orb (div)', 'chaos': 'Chaos Orb (c)'}
LANGUAGES = {'auto': 'ดูจากจอเอง', 'en': 'อังกฤษ', 'th': 'ไทย'}
NOTICE = "This product isn't affiliated with or endorsed by Grinding Gear Games in any way."
# No line may be longer than style.RUN bytes, about 63 Thai letters: else the whole note is made narrower, see style.whole().
BRAIN_NOTE = ('โน้ตและลิงก์คลิปที่คุณเพิ่มจะถูกส่งให้โมเดลที่เลือก\n'
              'ผ่านโปรแกรม claude, agy หรือ gemini-api ที่คุณลงชื่อเข้าใช้ไว้เอง')
READS_NOTE = ('• ดูเฉพาะภาพในหน้าต่างเกม 1 ภาพ ต่อการกดปุ่ม 1 ครั้ง ไม่อ่านเอง\n'
              '• อ่านในเครื่องนี้แล้วทิ้งภาพทันที ไม่บันทึกและไม่ส่งออกไปไหน\n'
              '• อ่านข้อความในคลิปบอร์ด 1 ครั้ง เมื่อคุณกด Ctrl+C ในเกม 1 ครั้ง\n'
              '   และอ่านภาพหรือข้อความเมื่อคุณกดวางในหน้า Craft Guide\n'
              '• ดูว่าปุ่มอ่านจอ ปุ่มเดิน คลิก ลูกกลิ้งเมาส์ หรือจอยถูกใช้อยู่ไหม\n'
              '   ระหว่างที่มีราคาในคลัง ดูปุ่ม C G I P U ลูกศร และจุดที่คลิกด้วย\n'
              '   เพื่อรู้ว่าต้องอ่านและต้องเก็บป้ายเมื่อไร ไม่บันทึกว่ากดอะไร\n'
              '• ไม่อ่านหน่วยความจำเกม ไม่แก้ไฟล์เกม\n'
              '• ไม่กดปุ่มหรือคลิกแทนผู้เล่น\n'
              '• เปิดอ่านไฟล์ตั้งค่าและฟิลเตอร์ของเกม\n'
              '   เพื่อรู้สีป้าย ปุ่มเดิน และโหมดจอ\n'
              '• ต่ออินเทอร์เน็ตเพื่อดาวน์โหลดอย่างเดียว\n'
              '   poe.ninja: ราคาและรูปไอเทม\n'
              '   web.poecdn.com: รูปไอเทม\n'
              '   Google Sheets: คะแนนเกาะจากตาราง Expedition Cheatsheet ของชุมชน\n'
              '   poe2db.tw และ craftofexile.com: ข้อมูล mod เมื่อใช้ Craft Guide\n'
              '   หรือกด Ctrl+C ที่ไอเทมที่คราฟได้ในเกม\n'
              '   www.youtube.com: ชื่อคลิปและชื่อช่อง เมื่อคุณสั่งสรุปคลิป\n'
              '• ภาพไอเทมใน Craft Guide อ่านในเครื่องนี้ ส่วนโน้ตและลิงก์คลิป\n'
              '   ส่งออกเฉพาะเมื่อคุณสั่งให้สรุป\n'
              '• ปุ่มเว็บเทรดเปิดหน้าเว็บในเบราว์เซอร์ของคุณ\n'
              '   ที่อยู่ของหน้ามีชื่อลีก ชนิดไอเทม mod และค่าที่ค้นหา')


WIDE = 600                      # px: the window when it opens
PLACE = re.compile(r'(\d{3,5})x(\d{3,5})\+(-?\d{1,5})\+(-?\d{1,5})')
READS = (('ground', 'ของบนพื้น'), ('ritual', 'Ritual (Favours)'), ('runeshape', 'Expedition (Runeshape)'), ('rumours', 'ข่าวลือเกาะ'), ('stash', 'คลังและกระเป๋า'))


class Window:
    """`on` is told what the player does: changed(name), renew(), picture(), folder(), licences()."""

    def __init__(self, root, settings, on):
        self.root, self.settings, self.on = root, settings, on
        self.lines, self.boxes = {}, {}
        root.title('mongpoe2assist')
        root.iconbitmap(default=str(paths.asset('icon.ico')))
        dark(root)                  # it stays hidden until everything has its place: else it would be drawn again with every part that comes
        root.configure(bg=BACK)
        self.look = look = Look(root)
        any_layout(root)
        px = look.px
        # the name of the program stands left of the tabs, on the same strip
        sign = tk.Frame(root, bg=PANEL)
        self.logo = look.keep(fit(cv2.imdecode(np.frombuffer(paths.asset('icon.png').read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED), px(26)))
        tk.Label(sign, image=self.logo, bg=PANEL).pack(side='left', padx=(px(12), px(7)))
        Name(sign, 'Mongpoe2assist', GOLD, 13).pack(side='left', padx=(0, px(14)))
        sign.update_idletasks()
        ttk.Style(root).configure('TNotebook', tabmargins=(sign.winfo_reqwidth(), px(9), px(8), px(9)))
        tabs = ttk.Notebook(root)
        tabs.pack(fill='both', expand=True)
        sign.place(x=0, y=px(9), height=px(33))
        sign.lift()
        self.empty, self.known = {}, None           # {place of a tab: (its page, how it is made)} of those nobody has looked at yet; how many guides there are
        for n, (title, make) in enumerate((('Overlay', self._overlay), ('Craft Guide', self._craft), ('อื่น ๆ', self._others))):
            page = ttk.Frame(tabs, padding=(px(12), px(10), px(8), px(4)), style='Page.TFrame')         # fill() counts with its sides
            tabs.add(page, text=title)
            self.empty[n] = page, make
        self.fill(0)
        tabs.bind('<<NotebookTabChanged>>', lambda e: self.fill(tabs.index('current')))
        foot = tk.Frame(root, bg=PANEL)
        foot.pack(side='bottom', fill='x', before=tabs)
        ttk.Label(foot, text=NOTICE, style='Dim.TLabel').pack(side='left', padx=px(12), pady=px(5))
        ttk.Label(foot, text=__version__, style='Dim.TLabel').pack(side='right', padx=px(12))
        root.update_idletasks()
        root.minsize(px(560), px(420))
        w, h = px(WIDE), min(px(790), root.winfo_screenheight() - px(90))
        root.geometry(self._seen(settings.place) or f'{w}x{h}+{(root.winfo_screenwidth() - w) // 2}+{(root.winfo_screenheight() - px(60) - h) // 2}')
        root.deiconify()

    def _seen(self, place):
        """Where the window was, if its title bar would still be on one of the screens; '' if not."""
        m, r = PLACE.fullmatch(place), self.root
        if not m:
            return ''
        w, _, x, y = map(int, m.groups())
        left, top = r.winfo_vrootx(), r.winfo_vrooty()
        return place if left - 20 <= x + w / 2 <= left + r.winfo_vrootwidth() and top - 20 <= y <= top + r.winfo_vrootheight() - 60 else ''

    @property
    def place(self):
        """Its size and place now, to be kept for the next time; '' while it is minimised or fills the screen."""
        return self.root.geometry() if self.root.state() == 'normal' and PLACE.fullmatch(self.root.geometry()) else ''

    # pages

    def fill(self, n):
        """A page is made when it is needed for the first time: the window opens faster."""
        if n in self.empty:
            page, make = self.empty.pop(n)
            px, wide = self.look.px, page.winfo_width()
            make(page).ready((wide if wide > 1 else px(WIDE)) - px(12) - px(8))

    @property
    def craft(self):
        self.fill(1)
        return self.crafting

    def crafts(self, base):
        """Is an item of this base type being worked on? Then the next one that comes is that one after a step."""
        return 1 not in self.empty and self.crafting.crafts(base)

    def _overlay(self, page):
        sheet, page = self._sheet(page)
        f = self._part(page, '')
        for name, text in ('game', 'เกม'), ('prices', 'ราคา'), ('reader', 'ตัวอ่าน'), ('last', 'อ่านล่าสุด'):
            row = ttk.Frame(f)
            row.pack(fill='x', pady=1)
            dot = tk.Label(row, text='●', bg=PANEL, fg=DOTS['wait'], font=(FONT, 9))
            dot.pack(side='left', anchor='n')
            ttk.Label(row, text=text, width=9, style='Note.TLabel').pack(side='left', anchor='n', padx=(4, 0))
            line = wrap(ttk.Label(row, text='…', justify='left'))
            line.pack(side='left', fill='x', expand=True)
            self.lines[name] = dot, line
        f = self._part(page, 'ปุ่มอ่านจอ')
        g = ttk.Frame(f)
        g.pack(fill='x')
        self._choice(g, 'key', KEYS, 13).pack(side='left')
        ttk.Label(g, text='หรือ').pack(side='left', padx=8)
        self._choice(g, 'key2', KEYS, 13).pack(side='left')
        ttk.Label(g, text='กด 1 ครั้ง = อ่านจอ 1 ครั้ง', style='Note.TLabel').pack(side='left', padx=(12, 0))
        self._check(f, 'behind', 'ปุ่ม F1–F12 อ่านเกมได้แม้ใช้โปรแกรมอื่นอยู่ หรือมีหน้าต่างอื่นบังเกม').pack(anchor='w', pady=(4, 0))
        self._check(f, 'copy', 'กด Ctrl+C ที่ไอเทมในเกม แล้วขึ้นราคาทันที').pack(anchor='w', pady=(4, 0))
        f = self._part(page, 'อ่านอะไรบ้าง')
        for n, (name, text) in enumerate(READS):
            self._check(f, name, text).grid(row=n // 3, column=n % 3, sticky='w', padx=(0, 16))
        f = self._part(page, 'ราคา')
        g = ttk.Frame(f)
        g.pack(fill='x')
        self.league = ttk.Combobox(g, state='readonly', width=30)
        self.league.bind('<<ComboboxSelected>>', self._league)
        self.button = ttk.Button(g, text='อัปเดตราคา', command=self.on.renew)
        rows = (('ลีก', self.league, self.button), ('หน่วย', self._choice(g, 'unit', UNITS, 36), None),
                ('ขึ้นป้ายบนพื้น/คลังตั้งแต่', self._number(g, 'least', 0, 1e5, 1, 'ex'), None),
                ('เน้นว่าเป็นของแพงตั้งแต่', self._number(g, 'shine', 0, 1e6, 5, 'ex'), self._check(g, 'sound', 'มีเสียงเตือน')),
                ('ป้ายบนพื้นอยู่นาน', self._number(g, 'stay', 1, 60, 1, 'วินาที'), None))
        self._rows(g, rows)
        self._check(f, 'names', 'ขึ้นชื่อใน Expedition ด้วย').pack(anchor='w', pady=(4, 0))
        f = self._part(page, 'ในเกม')
        g = ttk.Frame(f)
        g.pack(fill='x')
        self._rows(g, (('ภาษาของเกม', self._choice(g, 'language', LANGUAGES, 24), None), ('ดูสี Unique จากฟิลเตอร์', self._choice(g, 'filter', self._filters, 36), None)))
        self._check(f, 'files', 'เปิดดูไฟล์ตั้งค่าและฟิลเตอร์ของเกม เพื่อรู้สีป้ายและปุ่มเดิน (อ่านอย่างเดียว)').pack(anchor='w', pady=(4, 0))
        return sheet

    def _filters(self):
        return {'auto': 'ตัวที่เกมใช้อยู่', '': 'ไม่ใช้', **{f.name: f.name for f in lootfilter.files()}}

    def _craft(self, page):
        self.crafting = craft.Page(page, self.on, self.look)
        if self.known:
            self.crafting.guides(*self.known)
        return self.crafting.sheet

    def _others(self, page):
        sheet, page = self._sheet(page)
        f = self._part(page, 'ลองกับภาพ')
        ttk.Label(f, text='เลือกภาพหน้าจอเกม (.png .jpg) แล้วดูว่าโปรแกรมอ่านอะไรได้บ้าง', style='Note.TLabel').pack(anchor='w', pady=(0, 4))
        ttk.Button(f, text='เลือกภาพ…', command=self.on.picture).pack(anchor='w')
        f = self._part(page, 'สมองกลาง')
        g = ttk.Frame(f)
        g.pack(fill='x')
        self._rows(g, (('สรุปโน้ตด้วย', self._choice(g, 'helper', HELPERS, 24), None),))
        wrap(ttk.Label(f, text=BRAIN_NOTE, style='Note.TLabel', justify='left')).pack(fill='x', pady=(2, 0))
        f = self._part(page, 'โปรแกรมอ่านและส่งอะไรบ้าง')
        wrap(ttk.Label(f, text=READS_NOTE, justify='left')).pack(fill='x')
        f = self._part(page, 'ไฟล์ของโปรแกรม')
        ttk.Button(f, text='เปิดโฟลเดอร์ข้อมูล', command=self.on.folder).pack(side='left')
        ttk.Button(f, text='ที่มาและสัญญาอนุญาต', command=self.on.licences).pack(side='left', padx=8)
        return sheet

    # building blocks

    def _sheet(self, page):
        """A page that may be longer than the window: (Scroll, the frame for what is on it)."""
        s = Scroll(page)
        s.pack(fill='both', expand=True)
        return s, s.inside

    def _part(self, page, title):
        """A card with a title."""
        px = self.look.px
        card = ttk.Frame(page, style='Card.TFrame', padding=(px(13), px(9), px(13), px(11)))
        card.pack(fill='x', padx=(0, px(4)), pady=(0, px(7)))
        if title:
            ttk.Label(card, text=title, style='Head.TLabel').pack(anchor='w', pady=(0, px(5)))
        f = ttk.Frame(card)
        f.pack(fill='x')
        return f

    def _rows(self, g, rows):
        for n, (text, field, more) in enumerate(rows):
            ttk.Label(g, text=text).grid(row=n, column=0, sticky='w', pady=2, padx=(0, 12))
            field.grid(row=n, column=1, sticky='w', columnspan=1 if more else 2)
            if more:
                more.grid(row=n, column=2, sticky='w', padx=(10, 0))

    def _set(self, name, value):
        if getattr(self.settings, name) != value:
            setattr(self.settings, name, value)
            self.on.changed(name)

    def _check(self, parent, name, text):
        var = self.boxes[name] = tk.BooleanVar(self.root, getattr(self.settings, name))
        return ttk.Checkbutton(parent, text=text, variable=var, command=lambda: self._set(name, var.get()))

    def _choice(self, parent, name, options, width):
        """`options`: {value: text}, or a function that gives them anew each time the list is opened."""
        values, box = [], ttk.Combobox(parent, state='readonly', width=width)

        def fill():
            some = options() if callable(options) else options
            values[:] = some
            box.configure(values=list(some.values()))

        fill()
        box.configure(postcommand=fill)
        now = getattr(self.settings, name)
        box.current(values.index(now) if now in values else 0)
        box.bind('<<ComboboxSelected>>', lambda e: (self._set(name, values[box.current()]), box.selection_clear()))
        return box

    def _number(self, parent, name, low, high, step, unit):
        f = ttk.Frame(parent)
        box = ttk.Spinbox(f, from_=low, to=high, increment=step, width=8)
        box.set(f'{getattr(self.settings, name):.10g}')

        def take(e=None):
            try:
                v = float(box.get().replace(',', ''))
            except ValueError:
                v = None
            if v is not None and low <= v <= high:
                self._set(name, v)
            box.set(f'{getattr(self.settings, name):.10g}')

        box.configure(command=take)
        box.bind('<Return>', take)
        box.bind('<FocusOut>', take)
        box.pack(side='left')
        ttk.Label(f, text=unit).pack(side='left', padx=6)
        return f

    # told by the program

    def say(self, name, text, state='ok'):
        """One of the status lines: game, prices, reader, last."""
        dot, line = self.lines[name]
        if line.cget('text') != text:
            line.configure(text=text)
        if dot.cget('fg') != DOTS[state]:
            dot.configure(fg=DOTS[state])

    def guides(self, count, working):
        """How many guides the central brain has, and whether it is working on one."""
        self.known = count, working
        if 1 not in self.empty:
            self.crafting.guides(count, working)

    def leagues(self, names):
        """The first one is the current league: choosing it means to move on with every new league."""
        self.names = names
        self.league.configure(values=[f'{names[0]} (ปัจจุบัน)', *names[1:]])
        self.league.current(names.index(prices.current(self.settings.league, names)))

    def _league(self, e):
        n = self.league.current()
        self.league.selection_clear()
        self._set('league', self.names[n] if n else '')
