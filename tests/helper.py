"""Shared by the tests: a small price list, and pictures that are drawn here. No picture of the game is part of this project."""
import atexit
import ctypes
import json
import os
import pathlib
import shutil
import tempfile
import time
import tkinter as tk
from unittest import mock

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

DATA = os.environ['MONGPOE2_DATA'] = tempfile.mkdtemp(prefix='mongpoe2-test-')
atexit.register(shutil.rmtree, DATA, True)

from mongpoe2assist.brain import jobs  # noqa: E402  (they look for the data folder)
from mongpoe2assist.core import game, icons, paths, prices  # noqa: E402

folder, game.folder = game.folder, lambda: pathlib.Path(DATA, 'game')        # there is none: the player's own settings and filters are left alone
youtube, jobs.youtube = jobs.youtube, lambda link: ('', '')         # no test asks YouTube


def _hidden(kind):
    """Somebody may be playing while the tests run: no window of theirs comes up, not even for a moment."""
    class Hidden(kind):
        def __init__(self, *args, **more):
            super().__init__(*args, **more)
            self.withdraw()

        def deiconify(self):
            pass
    return Hidden


tk.Tk, tk.Toplevel = _hidden(tk.Tk), _hidden(tk.Toplevel)

ICON = 'https://assets.poe.ninja/test/{}.webp'
DIV, CHAOS = 300., 10.
PRICES = {
    'Currency': {'Exalted Orb': 1, 'Divine Orb': DIV, 'Chaos Orb': CHAOS, 'Mirror of Kalandra': 600_000, 'Orb of Augmentation': .05, 'Perfect Orb of Augmentation': 12,
                 'Regal Orb': .4, "Artificer's Orb": 2},
    'UncutGems': {'Uncut Skill Gem (Level 19)': 40, 'Uncut Skill Gem (Level 20)': 900},
    'Runes': {'Warding Rune of Courage': 3, 'Greater Iron Rune': 1.5},
    'Ritual': {'Omen of Whittling': 500, 'Omen of Refreshment': 2},
}
UNIQUES = {'UniqueArmours': {'Temporalis': (900, 'Silk Robe', 40)},
           'UniqueAccessories': {'Headhunter': (90_000, 'Heavy Belt', 40), 'Mageblood': (120_000, 'Utility Belt', 60), 'Meginord\'s Girdle': (3, 'Heavy Belt', 50)}}


def empty():
    """Nothing in the data folder when the next test begins. A virus scanner may still have a file open that was just written."""
    for f in [f for f in paths.folder().rglob('*') if f.is_file()]:
        for wait in .1, .5, 2, 0:
            try:
                f.unlink()
                break
            except PermissionError:
                if not wait:
                    raise
                time.sleep(wait)


def book(league='Test', age=0):
    items = [prices.Item(n, ex, kind, ICON.format(n.replace(' ', ''))) for kind, some in PRICES.items() for n, ex in some.items()]
    items += [prices.Item(n, ex, kind, '', base, offers) for kind, some in UNIQUES.items() for n, (ex, base, offers) in some.items()]
    items += [prices.Item('Grand Spectrum', ex, 'UniqueJewels', '', base, offers) for base, ex, offers in (('Ruby', 6000, 60), ('Emerald', 600, 80))]
    return prices.PriceBook(league, time.time() - age, DIV, CHAOS, items)


def font(px, name='georgia.ttf'):
    return ImageFont.truetype(name, px)


def scenery(w=1920, h=1080, seed=1, low=15, high=70):
    """Something like dark ground: soft blotches with a little noise."""
    r = np.random.default_rng(seed)
    big = cv2.resize(r.uniform(low, high, (h // 60, w // 60, 3)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    return np.clip(big + r.normal(0, 3, (h, w, 1)), 0, 255).astype(np.uint8)


def write(img, jobs):
    """Text onto a BGR picture: jobs of (x, y of the middle, text, font, RGB, outline px, outline RGB)."""
    im = Image.fromarray(img[:, :, ::-1])
    d = ImageDraw.Draw(im)
    for x, y, text, f, ink, *edge in jobs:
        d.text((x, y), text, font=f, fill=ink, anchor='mm', stroke_width=edge[0] if edge else 0, stroke_fill=edge[1] if edge else None)
    return np.asarray(im)[:, :, ::-1].copy()


def label(img, x, y, text, ink=(255, 255, 255), paper=(0, 0, 0), edge=None, px=19, high=30, face='georgia.ttf'):
    """A label like those of items on the ground, with its middle at x, y. Returns its box."""
    f = font(px, face)
    w = int(f.getlength(text.upper())) + 16
    box = x - w // 2, y - high // 2, w, high
    cv2.rectangle(img, box[:2], (box[0] + w - 1, box[1] + high - 1), paper[::-1], -1)
    if edge:
        cv2.rectangle(img, box[:2], (box[0] + w - 1, box[1] + high - 1), edge[::-1], 1)
    img[:] = write(img, [(x, y - 1, text.upper(), f, ink)])
    return box


def misread(ocr, old, *news):
    """While this is in force the text reader makes a mistake: where it reads `old` it gives the first of `news` the first time, and so on,
    the last one from then on. A letter that is lost leaves its place empty."""
    real, turns = ocr.read, []

    def one(line):
        i, n = line.text.upper().find(old), len(old)
        if i < 0:
            return line
        new = news[min(len(turns), len(news) - 1)]
        turns.append(new)
        at, j = [], 0
        for c, x in zip(old, line.at[i:i + n]):
            if len(new) == n or j < len(new) and new[j] == c:
                at.append(x)
                j += 1
        return line._replace(text=line.text[:i] + new + line.text[i + n:], at=(*line.at[:i], *at, *line.at[i + n:]))
    return mock.patch.object(ocr, 'read', lambda crops, **more: [one(line) for line in real(crops, **more)])


def save_icon(name, bgra):
    paths.save(icons.file(ICON.format(name.replace(' ', ''))), cv2.imencode('.png', bgra)[1].tobytes())


def unseen(img):
    """(handle, x, y) of a real window with this picture in it. All but its lowest line is above the edge of the desktop, for Windows takes no picture of one that is nowhere. DestroyWindow() takes it away."""
    user, gdi = ctypes.WinDLL('user32'), ctypes.WinDLL('gdi32')
    user.CreateWindowExW.restype = user.GetDC.restype = gdi.CreateCompatibleDC.restype = gdi.CreateDIBSection.restype = ctypes.c_void_p
    user.CreateWindowExW.argtypes = (ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, *[ctypes.c_int] * 4, *[ctypes.c_void_p] * 4)
    h, w = img.shape[:2]
    hwnd = user.CreateWindowExW(0x80000, 'STATIC', 'mongpoe2assist test', 0x80000000, 0, 1 - h, w, h, None, None, None, None)         # layered: it brings its picture along, so nobody has to see it
    size, zero, bits = (ctypes.c_int * 2)(w, h), (ctypes.c_int * 2)(), ctypes.c_void_p()
    head = (ctypes.c_uint32 * 10)(40, w, ctypes.c_uint32(-h).value, 1 | 32 << 16)
    dc = gdi.CreateCompatibleDC(None)
    gdi.CreateDIBSection.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint)
    gdi.SelectObject.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
    bitmap = gdi.CreateDIBSection(dc, head, 0, ctypes.byref(bits), None, 0)
    gdi.SelectObject(dc, bitmap)
    full = np.dstack([img, np.full((h, w), 255, np.uint8)])
    ctypes.memmove(bits, full.ctypes.data, full.nbytes)
    user.UpdateLayeredWindow.argtypes = ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint
    user.UpdateLayeredWindow(hwnd, None, None, size, dc, zero, 0, None, 4)
    user.ShowWindow.argtypes = ctypes.c_void_p, ctypes.c_int
    user.ShowWindow(hwnd, 4)            # without making it active
    gdi.DeleteDC.argtypes = gdi.DeleteObject.argtypes = (ctypes.c_void_p,)
    gdi.DeleteDC(dc)
    gdi.DeleteObject(bitmap)
    return hwnd, 0, 1 - h


class Site:
    """Stands in for a web server: `answer(path, etag)` gives (status, etag, body)."""

    def __init__(self, answer, host='test'):
        self.answer, self.host, self.asked, self.closed = answer, host, [], 0

    def get(self, path, etag='', limit=0):
        self.asked.append((path, etag))
        out = self.answer(path, etag)
        if isinstance(out, Exception):
            raise out
        return out if isinstance(out, tuple) else (200, '', out if isinstance(out, bytes) else json.dumps(out).encode())

    def close(self):
        self.closed += 1
