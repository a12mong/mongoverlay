"""Colours of all windows, and the parts they are made of: cards, buttons and fields with round corners, a name in the letters of the game, text with a scroll bar.

Tk knows no round corners, so they are drawn here as small pictures.  The colours follow Affixsmith (MIT, see THIRD_PARTY.md); all pictures are our own.
"""
import ctypes
import re
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import cv2
import numpy as np

from ..core import paths

BACK, PANEL, RAISED, WELL, FIELD = '#11100e', '#1a1815', '#26221b', '#0b0a09', '#2b261e'
LINE, EDGE, INK, DIM, VALUE = '#2d2922', '#4a4234', '#e4ddd0', '#a39a8a', '#fffaf0'
GOLD, BRASS, DARK = '#d8b674', '#8d7546', '#1c1403'           # DARK: letters on gold
MAGIC, PREFIX, SUFFIX, LOCKED, DESECRATED = '#a3a3ff', '#86b6ea', '#e3a76d', '#d6ba73', '#a4d06c'
GOOD, WARN, BAD, GREY = '#93cd8d', '#e2ad62', '#ee8170', '#6f675a'           # GREY: what cannot be used now
GROUNDS = {'': PANEL, 'Page.': BACK, 'On.': RAISED, 'Well.': WELL}           # what a part stands on, and how its style begins then
DOTS = {'ok': '#6fbf73', 'wait': '#e0b04c', 'bad': '#e2605a'}
FONT, SERIF = 'Leelawadee UI', 'Palatino Linotype'
RUN = 190                       # bytes: Tk draws 200 at a time
DARK_TITLE = 20                 # DWMWA_USE_IMMERSIVE_DARK_MODE
KEYS = {65: '<<SelectAll>>', 67: '<<Copy>>', 83: '<<Save>>', 86: '<<Paste>>', 88: '<<Cut>>', 89: '<<Redo>>', 90: '<<Undo>>'}


def press(e):
    """A key while Ctrl is held. Tk knows Ctrl+V by its letter, which is another one while the keyboard writes Thai; the number of the key stays."""
    if e.keycode in KEYS and not (len(e.keysym) == 1 and e.keysym.isascii()):
        e.widget.event_generate(KEYS[e.keycode])


def any_layout(root):
    """Ctrl+C, Ctrl+V and the like work whatever language the keyboard writes."""
    root.bind_all('<Control-KeyPress>', press, add='+')
    root.event_add('<<Save>>', '<Control-s>')


def dark(top):
    """The title bar goes with the rest of the window. Windows takes note of that only before it shows a window, so one with nothing in it is shown for a moment where nobody can see it.
    Afterwards the window is hidden: it still needs a place, and deiconify(). Windows before version 2004 has no dark title bar."""
    top.geometry('1x1+-32000+-32000')
    top.iconbitmap(str(paths.asset('icon.ico')))            # the one for all windows does not reach those after the first
    top.update_idletasks()
    on = ctypes.c_int(1)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.windll.user32.GetParent(top.winfo_id()), DARK_TITLE, ctypes.byref(on), 4)
    top.withdraw()


def over(top, parent, w, h):
    """Opens a window of this size in the middle of another one, but not beyond the screen."""
    x, y = parent.winfo_rootx() + (parent.winfo_width() - w) // 2, parent.winfo_rooty() + (parent.winfo_height() - h) // 2
    left, high = top.winfo_vrootx(), top.winfo_vrooty()
    x, y = max(left, min(x, left + top.winfo_vrootwidth() - w - 16)), max(high, min(y, high + top.winfo_vrootheight() - h - 60))
    top.geometry(f'{w}x{h}+{x}+{y}')
    top.deiconify()


# pictures

def rgb(colour):
    return np.array([int(colour[i:i + 2], 16) for i in (1, 3, 5)], float)


def photo(root, rgba, back=None):
    """A picture for Tk from [height, width, red green blue alpha], 0 to 255. back: the colour behind it; Tk is slow with large pictures one can see through."""
    if back:
        share = rgba[..., 3:] / 255
        rgba = rgba[..., :3] * share + rgb(back) * (1 - share)
    raw = cv2.imencode('.png', cv2.cvtColor(np.clip(rgba, 0, 255).astype(np.uint8), cv2.COLOR_RGB2BGR if back else cv2.COLOR_RGBA2BGRA))[1].tobytes()
    return tk.PhotoImage(master=root, data=raw)


def pane(w, h, radius, fill, line=None, low=None, thick=1.):
    """[h, w, 4] a filled shape with round corners. fill None: nothing in the middle; low: the colour fades to this one downwards."""
    y, x = np.mgrid[:h, :w] + .5
    far = np.hypot(np.maximum(abs(x - w / 2) - (w / 2 - radius), 0), np.maximum(abs(y - h / 2) - (h / 2 - radius), 0)) - radius          # to the edge, outwards
    outer, inner = np.clip(.5 - far, 0, 1), np.clip(.5 - far - (thick if line else 0), 0, 1)
    out = np.zeros((h, w, 4))
    middle = np.zeros((h, w, 3))
    if fill:
        fade = np.linspace(0, 1, h)[:, None, None]
        middle[:] = rgb(fill) * (1 - fade) + rgb(low or fill) * fade
    edge = rgb(line) if line else 0
    solid = inner * bool(fill)
    out[..., 3] = (solid + (outer - inner) * bool(line) if line else solid) * 255
    share = np.where(out[..., 3] > 0, solid * 255 / np.maximum(out[..., 3], 1e-9), 0)[..., None]
    out[..., :3] = middle * share + edge * (1 - share)
    return out


def _tick(size, on, hover=False):
    """A box to tick."""
    im = pane(size, size, size * .22, GOLD if on else WELL, GOLD if on else BRASS if hover else EDGE)
    if on:
        big = np.zeros((size * 8, size * 8), np.uint8)
        cv2.polylines(big, [(np.array([[.24, .53], [.43, .72], [.77, .3]]) * size * 8).astype(np.int32)], False, 255, max(1, round(size * .115 * 8)), cv2.LINE_AA)
        mark = cv2.resize(big, (size, size), interpolation=cv2.INTER_AREA)[..., None] / 255
        im[..., :3] = im[..., :3] * (1 - mark) + rgb(DARK) * mark
    return im


def _arrow(w, h, colour, up=False):
    """A small angle that points down or up."""
    big = np.zeros((h * 8, w * 8), np.uint8)
    y = (.62, .38) if up else (.38, .62)
    s = min(w, h) * 8
    middle = w * 4
    cv2.polylines(big, [np.array([[middle - .32 * s, y[0] * h * 8], [middle, y[1] * h * 8 + (0 if up else .06 * s)], [middle + .32 * s, y[0] * h * 8]]).astype(np.int32)], False, 255, max(1, round(.11 * s)), cv2.LINE_AA)
    out = np.zeros((h, w, 4))
    out[..., :3], out[..., 3] = rgb(colour), cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA)
    return out


class Look:
    """Dresses all ttk parts of the program once, and keeps the pictures: Tk forgets those that nobody holds.

    A part is a plain box with a line around it, and four small pictures lie on its corners.  Large pictures would look the same,
    but every piece of one costs a millisecond or two while a game keeps the graphics card busy, and a page has hundreds of them.
    The corners show what is behind the part, so each part has a style for every ground it stands on: 'TButton' on a card,
    'Page.TButton' on the page itself, 'On.TButton' on a raised card and 'Well.TButton' in a row.
    """

    def __init__(self, root):
        self.root, self.big, self.kept, self.corners, self.style = root, root.winfo_fpixels('72p') / 96, [], {}, ttk.Style(root)           # big: 1.5 on a screen set to 150 %
        for name in 'TkDefaultFont', 'TkTextFont':          # the usual ones draw Thai badly
            tkfont.nametofont(name, root).configure(family=FONT, size=10)
        s = self.style
        s.theme_use('clam')
        s.configure('.', background=PANEL, foreground=INK, font=(FONT, 10), bordercolor=EDGE, lightcolor=BACK, darkcolor=BACK, focuscolor=BRASS, troughcolor=BACK, insertcolor=INK, selectbackground=BRASS, selectforeground=VALUE)
        s.map('.', background=[], foreground=[('disabled', GREY)])         # the theme's own ones are light
        s.element_create('Thin.line', 'from', 'clam', 'Button.border')
        self._words()
        self._cards()
        self._buttons()
        self._fields()
        self._bars()

    def px(self, n):
        return max(1, round(n * self.big))

    def keep(self, rgba, back=None):
        self.kept.append(photo(self.root, rgba, back))
        return self.kept[-1]

    def box(self, style, radius, states, back, inside=(), **look):
        """A style whose parts have round corners. states: [(when, fill, line)], the usual one first; line None: none; back: the ground it stands on; inside: the layout of what is in it."""
        s, r = self.style, self.px(radius)
        parts = {}
        for when, fill, line in states:
            for name, picture in self._corners(r, fill, line, back).items():
                parts.setdefault(name, []).append((*when, picture))
        for name, ((first,), *rest) in parts.items():
            s.element_create(f'{style}.{name}', 'image', first, *rest, sticky=name)
        s.layout(style, [('Thin.line', {'sticky': 'nswe'}), *((f'{style}.{name}', {'sticky': name}) for name in parts), *inside])
        (_, fill, line), *rest = states
        s.configure(style, background=fill, lightcolor=fill, darkcolor=fill, bordercolor=line or fill, relief='raised', borderwidth=1, **look)
        if rest:
            fills = [(*when, fill) for when, fill, _ in rest]
            s.map(style, background=fills, lightcolor=fills, darkcolor=fills, bordercolor=[(*when, line or fill) for when, fill, line in rest])

    def _corners(self, r, *colours):
        """{which one: its picture}. Many parts have the same ones."""
        if (r, *colours) not in self.corners:
            fill, line, back = colours
            im = pane(4 * r, 4 * r, r, fill, line)
            self.corners[r, *colours] = {name: self.keep(im[y:y + r, x:x + r], back) for name, y, x in (('nw', 0, 0), ('ne', 0, 3 * r), ('sw', 3 * r, 0), ('se', 3 * r, 3 * r))}
        return self.corners[r, *colours]

    def _words(self):
        """Letters."""
        s = self.style
        looks = {'': {'foreground': INK}, 'Title.': {'foreground': VALUE, 'font': (FONT, 12, 'bold')}, 'Head.': {'foreground': GOLD, 'font': (FONT, 10, 'bold')}, 'Note.': {'foreground': DIM, 'font': (FONT, 9)}, 'Dim.': {'foreground': DIM, 'font': (FONT, 8)},
                 'Warn.': {'foreground': WARN, 'font': (FONT, 9)}, 'Good.': {'foreground': GOOD, 'font': (FONT, 9)}, 'Value.': {'foreground': VALUE, 'font': (FONT, 10, 'bold')}, 'Big.': {'foreground': GOLD, 'font': (FONT, 14, 'bold')},
                 'Stars.': {'foreground': GOLD, 'font': (FONT, 9)}, 'Mod.': {'foreground': MAGIC, 'font': (FONT, 10)}}
        for back, colour in GROUNDS.items():
            for name, look in looks.items():
                s.configure(f'{back}{name}TLabel', background=colour, **look)
            if back != 'Well.':
                s.configure(f'{back}TFrame', background=colour)

    def _cards(self):
        for style, fill, line, back in (('Card', PANEL, '#383126', BACK), ('On.Card', PANEL, '#383126', RAISED), ('Raised', RAISED, EDGE, BACK), ('Well', WELL, LINE, PANEL), ('Alarm', '#2a1f12', '#8a6334', BACK), ('Item', PANEL, BRASS, BACK), ('Inner', PANEL, '#3d3426', PANEL)):
            self.box(f'{style}.TFrame', 6 if style == 'Inner' else 8, [((), fill, line)], back)
        self.style.configure('Alarm.TLabel', background='#2a1f12', foreground='#ffd9a0', font=(FONT, 9))

    def _buttons(self):
        s, px = self.style, self.px
        over, down, off, on = ('active', '!disabled'), ('pressed', '!disabled'), ('disabled',), ('selected',)
        word = [('Button.padding', {'sticky': 'nswe', 'children': [('Button.label', {'sticky': 'nswe'})]})]
        plain = [((), '#1f1c17', EDGE), (off, PANEL, LINE), (down, '#15130f', BRASS), (over, '#2e281d', '#7a6843')]

        def button(name, grounds, states, ink, lit=VALUE, chosen=None, **look):
            """The same button for each ground it is used on."""
            for ground in grounds:
                style, back = ground + name, GROUNDS[ground]
                self.box(style, 6, [(when, fill or back, line) for when, fill, line in states], back, word, foreground=ink, **{'anchor': 'center', **look})
                s.map(style, foreground=[('disabled', GREY), *([('selected', chosen)] if chosen else ()), ('active', lit)])
        button('TButton', ('', 'Page.'), plain, INK, padding=(px(11), px(5)))
        button('Small.TButton', GROUNDS, plain, INK, padding=(px(8), px(2)), font=(FONT, 9), width=0)
        button('Bad.TButton', ('', 'Page.'), [((), '#2a1613', '#7c3a2f'), (down, '#1a0e0c', BAD), (over, '#44211b', '#b0564a')], BAD, padding=(px(8), px(2)), font=(FONT, 9))
        button('Fold.TButton', ('Page.',), [((), PANEL, LINE), (over, '#26221b', EDGE)], INK, GOLD, padding=(px(11), px(6)), anchor='w', font=(FONT, 10, 'bold'))         # opens and closes a part of the page
        button('Bare.TButton', ('', 'Well.'), [((), None, None), (down, '#15130f', BRASS), (over, '#322b1f', '#7a6843')], DIM, GOLD, padding=(px(6), px(1)), font=(FONT, 9), width=0)       # nothing but the word, until the pointer is over it
        button('Add.TButton', ('', 'On.'), [((), None, LINE), (down, WELL, BRASS), (over, '#241f17', BRASS)], DIM, GOLD, padding=(px(8), px(4)), font=(FONT, 9))
        button('Part.Toolbutton', ('', 'Page.'), [((), '#171512', LINE), (on, '#46391f', GOLD), (over, '#26211a', EDGE)], DIM, INK, VALUE, padding=(px(12), px(5)))         # one of several to choose from
        button('Chip.Toolbutton', ('Well.',), [((), WELL, LINE), (on, '#3a2f1a', BRASS), (over, '#1c1914', EDGE)], '#766e61', INK, GOLD, padding=(px(6), 0), font=(FONT, 8))          # a small sign that is lit or not
        # the one button of a page that starts the work, in metal; and the tabs on top of the window
        self.metal('Gold.button', 6, [((), '#e6ca8a', '#f0d9a4', '#c69f55'), (off, '#4b4130', '#5a4e39', '#40372a'), (down, '#c69f55', GOLD, '#b48e47'), (over, '#f3dca4', '#fbeac2', '#d6b069')], 28, PANEL)
        s.layout('Gold.TButton', [('Gold.button', {'sticky': 'nswe', 'children': word})])
        s.configure('Gold.TButton', padding=(px(18), px(6)), anchor='center', foreground=DARK, background=PANEL, font=(FONT, 10, 'bold'))
        s.map('Gold.TButton', foreground=[('disabled', '#8f8571')])
        self.metal('Page.tab', 6, [((), PANEL, None, None), (on, '#3a2f1a', BRASS, '#2f2614'), (('active',), '#26221b', None, None)], 26, PANEL)
        s.layout('TNotebook', [('Notebook.client', {'sticky': 'nswe'})])
        s.layout('TNotebook.Tab', [('Page.tab', {'sticky': 'nswe', 'children': [('Notebook.padding', {'side': 'top', 'sticky': 'nswe', 'children': [('Notebook.label', {'side': 'top', 'sticky': ''})]})]})])
        s.configure('TNotebook', background=PANEL, borderwidth=0, bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL)
        s.configure('TNotebook.Tab', padding=(px(13), px(6)), background=PANEL, foreground=DIM, borderwidth=0)
        s.map('TNotebook.Tab', foreground=[('selected', GOLD), ('active', VALUE)], padding=[('selected', (px(13), px(6)))], expand=[('selected', (0, 0, 0, 0))])
        size = px(17)
        gap = np.zeros((size, px(7), 4))
        for ground, back in GROUNDS.items():
            box = [self.keep(np.concatenate([_tick(size, *how), gap], 1), back) for how in ((False,), (True,), (False, True))]
            s.element_create(ground + 'Round.tick', 'image', box[0], ('selected', box[1]), ('active', box[2]))
            style = ground + 'TCheckbutton'
            s.layout(style, [('Checkbutton.padding', {'children': [(ground + 'Round.tick', {'side': 'left', 'sticky': ''}), ('Checkbutton.label', {'side': 'left'})]})])
            s.configure(style, background=back, foreground=INK, padding=(0, px(2)))
            s.map(style, background=[('active', back)], foreground=[('disabled', DIM), ('active', VALUE)])

    def metal(self, name, radius, states, high, back):
        """An element with a colour that fades downwards. states: [(when, fill, line, low)]. Its picture is as wide as the widest button is likely to be."""
        r, tall = self.px(radius), self.px(high)
        (_, first), *rest = [(when, self.keep(pane(2 * r + self.px(120), tall, r, fill, line, low), back)) for when, fill, line, low in states]
        self.style.element_create(name, 'image', first, *[(*when, picture) for when, picture in rest], border=(r + 1, tall // 2 - 1), padding=0, sticky='nsew', width=2 * r + 2, height=tall)

    def _fields(self):
        s, root, px = self.style, self.root, self.px
        states = [((), WELL, EDGE), (('disabled',), PANEL, LINE), (('focus',), WELL, GOLD), (('hover',), WELL, '#6b5d42')]
        arrows = {'Round.open': (20, 16, False), 'Round.up': (18, 10, True), 'Round.down': (18, 10, False)}
        for name, (w, h, up) in arrows.items():
            usual, over = (self.keep(_arrow(px(w), px(h), c, up), WELL) for c in (DIM, GOLD))
            s.element_create(name, 'image', usual, ('active', over), sticky='')
        insides = {'TEntry': [('Entry.padding', {'sticky': 'nswe', 'children': [('Entry.textarea', {'sticky': 'nswe'})]})],
                   'TCombobox': [('Combobox.padding', {'sticky': 'nswe', 'children': [('Round.open', {'side': 'right', 'sticky': 'ns'}), ('Combobox.textarea', {'sticky': 'nswe', 'expand': '1'})]})],
                   'TSpinbox': [('Spinbox.padding', {'sticky': 'nswe', 'children': [('null', {'side': 'right', 'sticky': '', 'children': [('Round.up', {'side': 'top', 'sticky': 'e'}), ('Round.down', {'side': 'bottom', 'sticky': 'e'})]}),
                                                                                     ('Spinbox.textarea', {'sticky': 'nswe', 'expand': '1'})]})]}
        for name, inside in insides.items():
            for ground, back in GROUNDS.items():
                self.box(ground + name, 6, states, back, inside, fieldbackground=WELL, foreground=INK, insertcolor=GOLD, padding=(px(8), px(4), px(8) if name == 'TEntry' else px(3), px(4)), selectbackground=BRASS, selectforeground=VALUE)
                if name != 'TEntry':
                    s.map(ground + name, fieldbackground=[('readonly', WELL)], foreground=[('disabled', DIM), ('readonly', INK)], selectbackground=[('readonly', WELL)], selectforeground=[('readonly', INK)])
        for name in 'TCombobox', 'TSpinbox':
            root.unbind_class(name, '<MouseWheel>')         # a slip of the wheel over the leagues would bring the prices of another one
        for k, v in ('background', '#171512'), ('foreground', INK), ('selectBackground', '#4a3c20'), ('selectForeground', VALUE), ('font', (FONT, 10)), ('borderWidth', 0), ('highlightThickness', 0):
            root.option_add('*TCombobox*Listbox.' + k, v)

    def _bars(self):
        s, px, r = self.style, self.px, self.px(4)
        looks = [self.keep(pane(2 * r + 1, 2 * r + px(300), r, colour), BACK) for colour in ('#3a352b', BACK, BRASS, '#57503f')]
        s.element_create('Slim.thumb', 'image', looks[0], ('disabled', looks[1]), ('pressed', looks[2]), ('active', looks[3]), border=(r, r + 1), sticky='nsew', width=2 * r + 1, height=2 * r + 2)
        wide = self.keep(np.zeros((px(1200), 2 * r + 1, 4)), BACK)
        s.element_create('Slim.trough', 'image', wide, sticky='nsew', width=2 * r + 1, height=2 * r + 1)
        s.layout('Vertical.TScrollbar', [('Slim.trough', {'sticky': 'ns', 'children': [('Slim.thumb', {'expand': '1', 'sticky': 'nswe'})]})])
        s.configure('TScrollbar', background=BACK, troughcolor=BACK)
        s.configure('Treeview', background='#151310', fieldbackground='#151310', foreground=INK, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE, rowheight=px(26))
        s.map('Treeview', background=[('selected', '#4a3c20')], foreground=[('selected', VALUE)])
        s.configure('Treeview.Heading', background=PANEL, foreground=GOLD, bordercolor=LINE, lightcolor=PANEL, darkcolor=PANEL, relief='flat', font=(FONT, 9, 'bold'))
        s.map('Treeview.Heading', background=[('active', RAISED)])


# parts of windows

class Pick(ttk.Combobox):
    """A list to choose from that is no setting of the program: the item on the bench, or a guide."""


class Tick(ttk.Checkbutton):
    """The same for something to tick."""


class Name(tk.Canvas):
    """A name in the letters of the game: large capitals and small ones. Thai has none, so a Thai name is written as it is."""

    def __init__(self, parent, text, colour=GOLD, size=12, back=PANEL, bold=False):
        super().__init__(parent, bg=back, highlightthickness=0, bd=0, height=1, width=1)
        weight = 'bold' if bold else 'normal'
        self.fonts = [tkfont.Font(self, family=SERIF, size=size, weight=weight), tkfont.Font(self, family=SERIF, size=max(7, round(size * .8)), weight=weight)]
        self.thai = tkfont.Font(self, family=FONT, size=size, weight=weight)
        self.put(text, colour)

    def put(self, text, colour):
        self.text = text
        self.delete('all')
        if any('\u0e00' <= c <= '\u0e7f' for c in text):
            self.create_text(0, 0, text=text, anchor='nw', font=self.thai, fill=colour)
            return self.configure(width=self.thai.measure(text) + 2, height=self.thai.metrics('linespace'))
        large, small = self.fonts
        x, low = 0, large.metrics('ascent') - small.metrics('ascent')
        run, kind = '', False
        for c in text + '\0':
            little = c.islower()
            if c == '\0' or little != kind:
                if run:
                    self.create_text(x, low if kind else 0, text=run.upper(), anchor='nw', font=small if kind else large, fill=colour)
                    x += (small if kind else large).measure(run.upper())
                run, kind = '', little
            run += c
        self.configure(width=x + 2, height=large.metrics('linespace'))


class Scroll(ttk.Frame):
    """A frame, `inside`, that may be higher than its place in the window. When all is in it, ready() shows it."""

    def __init__(self, parent):
        super().__init__(parent, style='Page.TFrame')
        self.canvas = tk.Canvas(self, bg=BACK, highlightthickness=0, bd=0)
        self.bar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.bar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.inside = ttk.Frame(self.canvas, style='Page.TFrame')
        self.bind_all('<MouseWheel>', self._wheel, add='+')

    def ready(self, wide):
        """wide: how much room this will have in the window."""
        wide -= self.bar.winfo_reqwidth()
        shape([self.inside], wide)
        self.canvas.configure(scrollregion=(0, 0, wide, self.inside.winfo_reqheight()))
        self.inside.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=(0, 0, e.width, e.height)))
        now = self.canvas.winfo_width()         # it may have got its place in the meantime
        place = self.canvas.create_window(0, 0, window=self.inside, anchor='nw', width=now if now > 1 else wide)
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(place, width=e.width), add='+')

    def _wheel(self, e):
        """The wheel moves the page the pointer is over, but not while a list is open or something in it scrolls by itself."""
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except KeyError:            # the list of a combobox is no widget tkinter knows
            return
        while w is not None and w is not self:
            if isinstance(w, (ttk.Treeview, Scroll)) or isinstance(w, tk.Text) and not getattr(w.master, 'fit', False):
                return
            w = w.master
        if w is self and self.inside.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-round(e.delta / 40), 'units')

    def top(self):
        self.canvas.yview_moveto(0)

    def _to(self, y, high):
        """Moves the page so that what is y px below its top is the first thing to be seen, as far as there is enough below that. high: of the page, as it will be."""
        if high > self.canvas.winfo_height():
            self.canvas.configure(scrollregion=(0, 0, self.inside.winfo_width(), high))
            self.canvas.yview_moveto(max(0, y - 6) / high)

    def add(self, new, after, **place):
        """`new` comes below `after`, and is the first thing to be seen. All of that in one go: whenever the page gets higher, everything on it is drawn again."""
        gap = self.winfo_pixels(place['pady'][0])
        y = after.winfo_rooty() - self.inside.winfo_rooty() + after.winfo_height() + gap
        if after.winfo_ismapped():
            shape([new], after.winfo_width())
        total = self.inside.winfo_reqheight() + new.winfo_reqheight() + gap
        new.pack(after=after, **place)
        self._to(y, total)

    def swap(self, old, new, show=False, **place):
        """`new` comes where `old` was packed.  show: it is the first thing to be seen then."""
        y, high = old.winfo_rooty() - self.inside.winfo_rooty(), old.winfo_height()
        if old.winfo_ismapped():
            shape([new], old.winfo_width())
        total = self.inside.winfo_reqheight() - high + new.winfo_reqheight()
        new.pack(before=old, **place)
        old.destroy()
        if show:
            self._to(y, total)


def shape(widgets, wide):
    """Widgets with others in them take their shape where nobody sees it, before they get their places: so everything in them is drawn only once, and that is what takes long."""
    if widgets:
        dark = tk.Frame(widgets[0].master)          # has no place in the window
        for w in widgets:
            w.place(in_=dark, x=0, y=0, width=wide, height=1)
        dark.update_idletasks()
        for w in widgets:
            w.place(height=w.winfo_reqheight())
        dark.update_idletasks()
        for w in widgets:
            w.place_forget()
        dark.destroy()


class Rule(tk.Canvas):
    """A line that fades out on both sides, with a small sign in the middle."""

    def __init__(self, parent, back=PANEL, high=11):
        super().__init__(parent, bg=back, highlightthickness=0, bd=0, height=high, width=1)
        self.back = back
        self.bind('<Configure>', self._draw)

    def _draw(self, e):
        self.delete('all')
        w, y, parts = e.width, e.height // 2, 24
        for side in -1, 1:
            for n in range(parts):
                a, b = (w / 2 + side * (9 + (w / 2 - 9) * k / parts) for k in (n, n + 1))
                share = (1 - n / parts) ** 1.5
                self.create_line(a, y, b, y, fill='#%02x%02x%02x' % tuple(np.round(rgb(BRASS) * share + rgb(self.back) * (1 - share)).astype(int)))
        self.create_polygon(w / 2 - 5, y, w / 2, y - 5, w / 2 + 5, y, w / 2, y + 5, fill=self.back, outline=GOLD)
        self.create_rectangle(w / 2 - 1, y - 1, w / 2 + 1, y + 1, fill=GOLD, outline=GOLD)


def runs(text):
    """The text in parts that Tk draws in one go. It takes 200 bytes at a time, about 66 Thai letters, and tears vowels off their letters where it begins anew: so each part is shorter, and ends at a space."""
    out = ['']
    for word in re.split(r'(?<=\s)', text):
        if out[-1] and len((out[-1] + word).encode()) > RUN:
            out.append('')
        out[-1] += word
    return out


def whole(widget, text, font, wide):
    """How wide the lines of this text may be, so that none has more than Tk draws in one go; at most `wide`."""
    for line in text.split('\n'):
        if len(line.encode()) > RUN:
            root = widget._root()
            fonts = root.__dict__.setdefault('fonts', {})
            measure = (fonts.get(str(font)) or fonts.setdefault(str(font), tkfont.Font(root, font=font))).measure
            words = re.split(r'(?<=\s)', line)
            for n in range(len(words)):         # wherever a line begins, it has to end before the word with which it would be too long
                run = runs(''.join(words[n:]))
                if len(run) > 1 and run[0]:
                    wide = min(wide, measure(run[0] + run[1].split()[0]) - 1)
    return max(60, wide)


def wrap(label, wide=0):
    """The text of a label breaks at the width it has got. wide: how much that will be, when it is known: then nothing has to move afterwards."""
    def to(wide):
        wide = whole(label, str(label.cget('text')), str(label.cget('font')) or 'TkDefaultFont', wide)
        if str(label.cget('wraplength')) != str(wide):
            label.configure(wraplength=wide)
    if wide:
        to(wide)
    label.bind('<Configure>', lambda e: to(e.width), add='+')
    return label


LOOKS = {'head': {'foreground': GOLD, 'font': (FONT, 11, 'bold')}, 'step': {'foreground': INK, 'font': (FONT, 10, 'bold'), 'spacing1': 6}, 'dim': {'foreground': DIM, 'font': (FONT, 9)},
         'gold': {'foreground': GOLD, 'font': (FONT, 10, 'bold')}, 'warn': {'foreground': WARN}, 'good': {'foreground': GOOD}, 'link': {'foreground': '#8db4e2', 'underline': True}}


def _text(parent, fit, edit=False, **more):
    out = tk.Text(parent, bg=PANEL if fit else WELL, fg=INK, insertbackground=GOLD, selectbackground=BRASS, selectforeground=VALUE, relief='flat', bd=0, padx=0 if fit else 8, pady=0 if fit else 6, wrap='word',
                  highlightthickness=0, undo=edit, font=(FONT, 10), spacing1=1, spacing3=1, **({'width': 10, 'height': 1} if fit else {}), **more)
    for name, look in LOOKS.items():
        out.tag_configure(name, **look)
    return out


class Ruler:
    """Tells how high a text is at some width, without a window that can be seen: a page that is made in the right size at once does not have to be drawn again and again."""

    def __init__(self, root):
        self.top, self.texts = tk.Toplevel(root), {}
        self.top.withdraw()

    @classmethod
    def of(cls, widget):
        root = widget._root()
        if not hasattr(root, 'ruler'):
            root.ruler = cls(root)
        return root.ruler

    def high(self, pieces, wide):
        if wide not in self.texts:
            self.texts[wide] = _text(self.top, True)
            self.texts[wide].place(x=0, y=0, width=wide, height=200)
            self.top.update_idletasks()
        t = self.texts[wide]
        t.delete('1.0', 'end')
        for text, style, *_ in pieces:
            for n, run in enumerate(runs(text)):
                t.insert('end', run, (style,) + ('odd',) * (n % 2))
        if t.get('end-2c') == '\n':
            t.delete('end-2c')
        return self.of_text(t)

    @staticmethod
    def of_text(t):
        pixels = t.count('1.0', 'end', 'update', 'ypixels')
        return (pixels[0] if isinstance(pixels, tuple) else pixels or 1) + 2


class Prose(ttk.Frame):
    """Text. It shows pieces (text, style) or (text, 'link', address), or, with edit=True, is for writing.
    It has a scroll bar; with fit=True it is as high as its text instead, and stands on a card."""

    def __init__(self, parent, on_link=lambda address: None, edit=False, fit=False, **more):
        super().__init__(parent, **({'style': 'TFrame', 'height': 1} if fit else {'style': 'Well.TFrame', 'padding': 3}))
        self.on_link, self.links, self.fit, self.wide = on_link, {}, fit, 0
        self.text = _text(self, fit, edit, state='normal' if edit else 'disabled', **more)
        if fit:
            self.pack_propagate(False)
            self.text.bind('<Configure>', self._high, add='+')
        else:
            bar = ttk.Scrollbar(self, orient='vertical', command=self.text.yview)
            self.text.configure(yscrollcommand=bar.set)
            bar.pack(side='right', fill='y')
        self.text.pack(side='left', fill='both', expand=True)

    def _high(self, e):
        """The width has changed: another one than the text was measured for?"""
        if e.width != self.wide and e.width > 1:
            self.wide = e.width
            self.configure(height=Ruler.of_text(self.text))

    def show(self, pieces, wide=0):
        """wide: how wide the text will be, when that is known already."""
        t = self.text
        t.configure(state='normal')
        t.delete('1.0', 'end')
        for tag in self.links:
            t.tag_delete(tag)
        self.links = {}
        for text, style, *address in pieces:
            tags = (style,)
            if address:
                name = f'to{len(self.links)}'
                self.links[name] = address[0]
                t.tag_bind(name, '<Button-1>', lambda e, a=address[0]: self.on_link(a))
                t.tag_bind(name, '<Enter>', lambda e: t.configure(cursor='hand2'))
                t.tag_bind(name, '<Leave>', lambda e: t.configure(cursor=''))
                tags = style, name
            for n, run in enumerate(runs(text)):
                t.insert('end', run, tags + ('odd',) * (n % 2))         # where the tags change Tk begins anew by itself
        if self.fit and t.get('end-2c') == '\n':
            t.delete('end-2c')              # no empty line below the text
        t.configure(state='disabled')
        if self.fit and (wide or self.wide):
            self.wide = wide or self.wide
            self.configure(width=self.wide, height=Ruler.of(self).high(pieces, self.wide))
        t.yview_moveto(0)

    @property
    def content(self):
        return self.text.get('1.0', 'end-1c')
