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
SIDES = {'tab': 'คลัง', 'bag': 'กระเป๋า'}
TINY = .035                         # cells narrower than this part of the window's height have no room for a price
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
        if t.place == 'cell' and w < TINY * size[1]:
            spots = [(max(2, x + (w - wide) / 2), y + h + 1, wide, high)]
        elif t.place == 'cell':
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


def certain(tag):
    """Was it read without a doubt what this is and how many there are?"""
    return not {'≤', '?'} & set(tag.text)


def total(tags, money):
    """One line with the worth of the open stash tab and of the inventory, '' when nothing lies there. `money`: text for a worth.
    What varies from piece to piece has a sum of its own, and what is in doubt is left out."""
    out = []
    for side, name in SIDES.items():
        exact, rough = ([t.worth for t in tags if t.side == side and certain(t) and (t.text[0] == '~') == some] for some in (False, True))
        parts = [money(sum(exact))] * bool(exact) + [f'Unique/Tablet ~{money(sum(rough))}'] * bool(rough)
        if parts:
            out.append(f'{name} {" + ".join(parts)}')
    lost = sum(bool(t.side) and not certain(t) for t in tags)
    return ' · '.join(out + [f'ไม่รวม {lost} กองที่อ่านไม่ชัด'] * bool(lost))


class Painter:
    """Draws on a canvas that shows the game's window, `size` px big."""

    def __init__(self, canvas):
        self.canvas = canvas
        self.fonts, self.busy = {}, []
        self.cells, self.here = [], None        # (box, name of its tag) of each cell with an item, and the one under the pointer
        self.placed, self.shut, self.tiny = {}, set(), set()        # name: (what it is for, where it stands) of all tags; the names of those that lie under other windows; those only seen under the pointer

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
        # many cheap things of a kind may be worth something: when nobody knows how many there are, that has to be seen
        shown = [t for t in look.tags if t.place != 'label' and not t.side or t.worth >= ROUND * least or t.side and not t.count]
        if names and look.kind == 'runeshape':
            shown = [t if t.side else t._replace(text=f'{t.text}  {t.name}') for t in shown]
        rows = [t for t in shown if not t.side] if look.kind == 'runeshape' else []
        # a row whose number could not be read may be the dearest one: then none is marked
        best = max(t.worth for t in rows) if sum(t.worth > 0 for t in rows) > 1 and all(t.count for t in rows) else 0
        top = {side: max((t.worth for t in shown if t.side == side and certain(t)), default=0) for side in SIDES}          # the dearest of each side
        small = max(10, round(.85 * px))
        self.busy, self.cells, self.here, self.placed, self.shut, self.tiny = list(look.text), [], None, {}, set(), set()
        groups = ([t for t in shown if t.place == 'cell'], small), ([t for t in shown if t.place != 'cell'], px)
        placed = [p for some, high in groups for p in arrange(some, look.text, size, lambda text: self.width(text, high), high)]
        for n, (t, box, high) in enumerate(placed):
            self.busy += [t.box, box]
            group = 'tag', f'tag{n}'
            self.placed[group[1]] = t, box
            if t.place == 'cell':
                self.cells.append((t.box, group[1]))
            style = level(t.worth, shine, div) if t.level is None else t.level
            first = t.side and certain(t) and t.worth == top[t.side]
            if best and t.worth == best and not t.side or first:
                style = max(style, 2)       # one row can be chosen: the dearest stands out even when it is cheap
            tiny = t.place == 'cell' and t.box[2] < TINY * size[1]
            if first or style > 1 and t.place in ('label', 'cell') and (tiny or not t.side):
                x, y, w, h = t.box
                around = ('tag', group[1] + 'f') if tiny else group
                self.placed[around[1]] = t, t.box if tiny else box
                self.canvas.create_rectangle(x - 2, y - 2, x + w + 2, y + h + 2, outline=PLATES[style][0], width=2 if tiny else 3, tags=around)
            self.plate(box, t.text, style, high, group)
            if tiny:
                self.tiny.add(group[1])
                self.canvas.itemconfigure(group[1], state='hidden')
        self.cells += [(b, 'none') for b in (*(look.text if look.kind == 'ritual' else ()), *look.cells)]          # items without a price have a tooltip, too

    def aside(self, x, y):
        """The pointer is at x, y. On an item in a cell the game shows a tooltip over the other cells: then only the price of that item stays, and what does not stand in a cell."""
        here = next((name for (cx, cy, w, h), name in self.cells if cx <= x < cx + w and cy <= y < cy + h), None)
        if here != self.here:
            self.here = here
            self._show()

    def cover(self, others):
        """Other windows lie over the game in these boxes: no price of ours may stand there."""
        shut = {name for name, (_, box) in self.placed.items() if under(box, others)}
        if shut != self.shut:
            self.shut = shut
            self._show()

    def _show(self):
        for name, (t, _) in self.placed.items():
            there = self.here == name or name not in self.tiny and (self.here is None or not t or t.place != 'cell')
            self.canvas.itemconfigure(name, state='normal' if there and name not in self.shut else 'hidden')

    def drop(self, tags):
        """Take away what is written at these."""
        boxes = {t.box for t in tags}
        for name in [name for name, (t, _) in self.placed.items() if t and t.box in boxes]:
            self.canvas.delete(name)
            del self.placed[name]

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

    def total(self, tags, size, money):
        """The line of total(): under the stash tab, or under the inventory when that alone is open."""
        text, px = total(tags, money), max(11, round(TEXT * size[1]))
        if text:
            x = .045 * size[1] if any(t.side == 'tab' for t in tags) else size[0] - .47 * size[1]
            y = .745 if any(t.side == 'tab' for t in tags) else .795
            wide = self.width(text, px) + round(.8 * px)
            box = round(min(x, size[0] - wide - 2)), round(y * size[1]), wide, round(1.6 * px)
            self.placed['total'] = None, box
            self.plate(box, text, 1, px, 'total', 'w')

    def note(self, text, size):
        """One line of feedback where the list would be."""
        px = max(11, round(TEXT * size[1]))
        self.plate((round(.012 * size[1]), round(.30 * size[1]), self.width(text, px) + round(.8 * px), round(1.6 * px)), text, 1, px, 'list', 'w')

    def wipe(self, group='all'):
        self.canvas.delete(group)
        if group == 'total':
            self.placed.pop(group, None)
            self.shut.discard(group)
        elif group != 'list':
            self.canvas.delete('total')
            self.cells, self.placed, self.shut = [], {}, set()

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
        self.away = False           # hidden although there are prices, because other windows lie over all of them

    def over(self, window):
        """Show what was drawn over the game's window, on top of everything, without taking the focus from the game."""
        if self.empty:
            return self.hide()
        self.top.update_idletasks()
        user32.SetWindowPos(self.hwnd, wintypes.HWND(-1), *window[1:], 0x10 | 0x40)         # topmost; no activation, show
        self.shown, self.away = window, False

    def cover(self, others):
        """The window itself goes, too, when no price is left to be seen: even an empty one costs frames."""
        super().cover(others)
        away = bool(self.placed) and self.shut >= set(self.placed) and not self.canvas.find_withtag('list')
        if self.shown and away != self.away:
            user32.ShowWindow(self.hwnd, 0 if away else 8)          # 8: shown without activation
            self.away = away

    def hide(self):
        if self.shown:
            user32.ShowWindow(self.hwnd, 0)
        self.shown = None

    def clear(self):
        """Nothing of ours may be on the screen when it is read."""
        self.wipe()
        self.hide()
