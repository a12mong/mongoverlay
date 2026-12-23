"""Drawing prices over the game.

A see-through window that covers the game, lets every click through and never takes the focus.  It is hidden whenever
there is nothing to show, because even an empty window on top costs the game frames.
"""
import ctypes
import tkinter as tk
from ctypes import wintypes
from tkinter import font as tkfont

from ..core.screen import user32

CLEAR = '#010203'                   # this colour is see-through
FACE, THAI = 'Segoe UI Semibold', 'Leelawadee UI'       # Windows draws Thai letters badly when the first one is asked for them
ROUND = .995                        # what is shown as '1 ex' passes a limit of 1 ex
# (plate, letters, edge) from worthless to a find
PLATES = ('#1b1a18', '#8f8a80', '#3a3732'), ('#16120b', '#f3e6c4', '#7d6838'), ('#ffcf3f', '#1a1200', '#fff3c4'), ('#e4201b', '#ffffff', '#ffe1df')
TEXT = .0145                        # height of letters in window heights
LIST = 8                            # rows of the list of finds
TOUCH = .05                         # part of a price that may lie on other text: no reason yet to put it elsewhere
EX_STYLE, NO_ACTIVATE, LAYERED, TRANSPARENT, TOOL = -20, 0x08000000, 0x80000, 0x20, 0x80

user32.GetParent.restype, user32.GetParent.argtypes = wintypes.HWND, (wintypes.HWND,)
user32.GetWindowLongPtrW.restype, user32.GetWindowLongPtrW.argtypes = ctypes.c_ssize_t, (wintypes.HWND, ctypes.c_int)
user32.SetWindowLongPtrW.restype, user32.SetWindowLongPtrW.argtypes = ctypes.c_ssize_t, (wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)
user32.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT)
user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)


def level(worth, shine, div):
    """0 no price, 1 ordinary, 2 worth picking up, 3 worth a Divine Orb or more."""
    return 0 if worth <= 0 else 1 if worth < ROUND * shine else 2 if worth < ROUND * max(div, shine) else 3


def _cover(a, b):
    """Area two boxes share."""
    w, h = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]), min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0


def arrange(tags, text, size, measure, px):
    """[(tag, (x, y, w, h), px)]: where each price goes, off other labels as far as there is room. `measure`: width of a text in px."""
    out, busy = [], [t.box for t in tags] + list(text)
    pad, high = round(.35 * px), round(1.35 * px)
    for t in sorted(tags, key=lambda t: -t.worth):      # the dearest choose first
        x, y, w, h = t.box
        wide, mid, small = measure(t.text) + 2 * pad, y + (h - high) / 2, px
        beside = x + w + 3, mid, wide, high
        if t.place == 'cell':
            if wide > w - 2:        # stay inside the cell: the price next door must stay readable
                small = max(8, int(px * (w - 2) / wide))
                wide = min(wide, w - 2)
            spots = [(x + (w - wide) / 2, y + h - 1.35 * small - 2, wide, 1.35 * small)]
        elif t.place != 'label':
            spots = [beside]
        else:
            spots = [beside, (x - 3 - wide, mid, wide, high), (x + w - wide - 1, mid, wide, high)]
        if len(spots) > 1:
            def cost(s):
                shut = sum(_cover(s, b) for b in busy)
                shut = shut * (shut > TOUCH * wide * high) + 9 * sum(_cover(s, b) for _, b, _ in out)
                return shut + 9 * (wide * high - _cover(s, (0, 0, *size)))
            # the last spot hides the end of the label's own name and nothing else: only when both sides are worse than that
            costs = [cost(s) for s in spots[:2]] + [.35 * wide * high + cost(spots[2]) - _cover(spots[2], t.box) - sum(_cover(spots[2], b) for b in text)]
            spots = [spots[costs.index(min(costs))]]
        out.append((t, tuple(round(v) for v in spots[0]), small))
    return out


def free(wide, high, size, busy):
    """Top of the list of finds at the left edge: where it hides the least, near the middle when there is a choice."""
    x, h = round(.012 * size[1]), size[1]
    return min(range(round(.12 * h), max(round(.72 * h - high), round(.12 * h) + 1), max(4, round(.01 * h))),
               key=lambda y: (sum(_cover((x, y, wide, high), b) for b in busy), abs(y - .3 * h)))


def under(box, others):
    """Does the middle of a box lie under one of the others?"""
    x, y = box[0] + box[2] / 2, box[1] + box[3] / 2
    return any(a <= x < a + w and b <= y < b + h for a, b, w, h in others)


def finds(tags, least, hidden=(), lowest=0.):
    """Rows for the list, dearest first: [(text, name, worth)]. The same thing several times becomes one row. hidden: those of the tags that get no place on the screen, listed from `lowest` up."""
    rows = {}
    for t in tags:
        if t.worth > 0 and t.worth >= ROUND * min(least, lowest) if t in hidden else t.place == 'label' and t.worth >= ROUND * least:
            rows.setdefault((t.name, t.text), []).append(t)
    top = sorted(rows.values(), key=lambda r: -r[0].worth)[:LIST]
    return [(r[0].text, (f'{r[0].count}x ' if r[0].count > 1 else '') + r[0].name + (f'  ({len(r)} กอง)' if len(r) > 1 else ''), r[0].worth) for r in top]


class Painter:
    """Draws on a canvas that shows the game's window, `size` px big."""

    def __init__(self, canvas):
        self.canvas = canvas
        self.fonts, self.busy = {}, []
        self.cells, self.here = [], None        # (box, name of its tag) of each cell with an item, and the one under the pointer

    def font(self, px, text=''):
        thai = any('\u0e00' <= c <= '\u0e7f' for c in text)
        if (px, thai) not in self.fonts:
            self.fonts[px, thai] = tkfont.Font(root=self.canvas, family=THAI if thai else FACE, size=-px, weight='bold' if thai else 'normal')
        return self.fonts[px, thai]

    def width(self, text, px):
        return self.font(px, text).measure(text)

    def plate(self, box, text, style, px, group, anchor='center'):
        x, y, w, h = box
        plate, ink, edge = PLATES[style]
        self.canvas.create_rectangle(x, y, x + w, y + h, fill=plate, outline=edge, tags=group)
        self.canvas.create_text(x + w / 2 if anchor == 'center' else x + .4 * px, y + h / 2, text=text, fill=ink, font=self.font(px, text), anchor=anchor, tags=group)

    def tags(self, look, size, least, shine, div, names=False):
        """Prices at the things they belong to. `names`: with the name that was read, where there is room for it: beside the rows of the Expedition."""
        px = max(11, round(TEXT * size[1]))
        shown = [t for t in look.tags if t.place != 'label' or t.worth >= ROUND * least]
        if names and look.kind == 'runeshape':
            shown = [t._replace(text=f'{t.text}  {t.name}') for t in shown]
        # a row whose number could not be read may be the dearest one: then none is marked
        best = max(t.worth for t in shown) if look.kind == 'runeshape' and sum(t.worth > 0 for t in shown) > 1 and all(t.count for t in shown) else 0
        small = max(10, round(.85 * px)) if look.kind == 'ritual' else px
        self.busy, self.cells, self.here = list(look.text), [], None
        for n, (t, box, high) in enumerate(arrange(shown, look.text, size, lambda text: self.width(text, small), small)):
            self.busy += [t.box, box]
            group = 'tag', f'tag{n}'
            if t.place == 'cell':
                self.cells.append((t.box, group[1]))
            style = level(t.worth, shine, div) if t.level is None else t.level
            if best and t.worth == best:
                style = max(style, 2)       # one row can be chosen: the dearest stands out even when it is cheap
            if style > 1 and t.place in ('label', 'cell'):
                x, y, w, h = t.box
                self.canvas.create_rectangle(x - 2, y - 2, x + w + 2, y + h + 2, outline=PLATES[style][0], width=3, tags=group)
            self.plate(box, t.text, style, high, group)
        if look.kind == 'ritual':
            self.cells += [(b, 'none') for b in look.text]          # items without a price have a tooltip, too

    def aside(self, x, y):
        """The pointer is at x, y. On an item in a cell the game shows a tooltip over the other cells: then only the price of that item stays."""
        here = next((name for (cx, cy, w, h), name in self.cells if cx <= x < cx + w and cy <= y < cy + h), None)
        if here != self.here:
            self.here = here
            self.canvas.itemconfigure('tag', state='hidden' if here else 'normal')
            if here:
                self.canvas.itemconfigure(here, state='normal')

    def list(self, rows, size, shine, div):
        """The finds of the last look at the left edge: still there when the labels have moved on."""
        px = max(11, round(TEXT * size[1]))
        x, high = round(.012 * size[1]), round(1.6 * px)
        left = max((self.width(t, px) for t, _, _ in rows), default=0) + round(.8 * px)
        y = free(left + max((self.width(n, px) for _, n, _ in rows), default=0) + px, len(rows) * (high + 2), size, self.busy)
        for text, name, worth in rows:
            self.plate((x, y, left, high), text, level(worth, shine, div), px, 'list')
            self.plate((x + left, y, self.width(name, px) + round(.8 * px), high), name, 1, px, 'list', 'w')
            y += high + 2

    def note(self, text, size):
        """One line of feedback where the list would be."""
        px = max(11, round(TEXT * size[1]))
        self.plate((round(.012 * size[1]), round(.30 * size[1]), self.width(text, px) + round(.8 * px), round(1.6 * px)), text, 1, px, 'list', 'w')

    def wipe(self, group='all'):
        self.canvas.delete(group)
        if group != 'list':
            self.cells = []

    @property
    def empty(self):
        return not self.canvas.find_all()


class Overlay(Painter):
    """The see-through window over the game."""

    def __init__(self, root):
        self.top = tk.Toplevel(root, bg=CLEAR)
        self.top.withdraw()
        self.top.overrideredirect(True)
        self.top.attributes('-topmost', True, '-transparentcolor', CLEAR)
        super().__init__(tk.Canvas(self.top, bg=CLEAR, highlightthickness=0, bd=0))
        self.canvas.pack(fill='both', expand=True)
        self.top.geometry('10x10-3000-3000')
        self.top.update_idletasks()
        self.hwnd = user32.GetParent(self.top.winfo_id()) or self.top.winfo_id()
        style = user32.GetWindowLongPtrW(self.hwnd, EX_STYLE)
        user32.SetWindowLongPtrW(self.hwnd, EX_STYLE, style | NO_ACTIVATE | LAYERED | TRANSPARENT | TOOL)
        self.shown = None

    def over(self, window):
        """Show what was drawn over the game's window, on top of everything, without taking the focus from the game."""
        if self.empty:
            return self.hide()
        self.top.update_idletasks()
        user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), *window[1:], 0x10 | 0x40)         # topmost; no activation, show
        self.shown = window

    def hide(self):
        if self.shown:
            user32.ShowWindow(self.hwnd, 0)
        self.shown = None

    def clear(self):
        """Nothing of ours may be on the screen when it is read."""
        self.wipe()
        self.hide()
