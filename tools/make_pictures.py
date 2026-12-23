"""Draws the pictures of the README: windows of the program, and scenes that are made up here.

    python tools/make_pictures.py [name ...]        (needs requirements-dev.txt, and prices that the program has loaded once)

No picture of the game is used.  The floor, the labels and the things on them are drawn below; the prices over them are what
the program really reads there.  Its windows open on a desktop of their own, so nothing of all this is seen while it works.
"""
import ctypes
import os
import pathlib
import queue
import shutil
import sys
import tempfile
import time
from ctypes import wintypes

ROOT = pathlib.Path(__file__).parents[1]
OUT = ROOT / 'docs' / 'images'
sys.path.insert(0, str(ROOT))
user32, gdi32 = ctypes.WinDLL('user32'), ctypes.WinDLL('gdi32')
user32.CreateDesktopW.restype = user32.GetDC.restype = ctypes.c_void_p
user32.CreateDesktopW.argtypes = wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p
user32.SetThreadDesktop.argtypes = ctypes.c_void_p,


def alone():
    """From now on all windows of this process open where nobody sees them. Before any window is made."""
    if not user32.SetThreadDesktop(user32.CreateDesktopW(f'pictures{os.getpid()}', None, None, 0, 0x10000000, None)):
        raise OSError('no desktop of its own')


def own_data():
    """A data folder with what the program has loaded, and none of the player's settings and notes."""
    from mongpoe2assist.core import paths
    there, here = paths.folder(), pathlib.Path(tempfile.mkdtemp(prefix='mongpoe2-pictures-'))
    for part in 'prices', 'craft':
        if (there / part).is_dir():
            shutil.copytree(there / part, here / part)
    if (there / 'leagues.json').exists():
        shutil.copy(there / 'leagues.json', here)
    return here


if __name__ == '__main__':
    alone()
    os.environ['MONGPOE2_DATA'] = str(own_data())
    for name in [m for m in sys.modules if m.startswith('mongpoe2assist')]:         # it looks for the data folder when it is loaded
        del sys.modules[name]

import tkinter as tk  # noqa: E402  (after the desktop and the data folder are set)

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

from mongpoe2assist import app  # noqa: E402
from mongpoe2assist.brain import jobs  # noqa: E402
from mongpoe2assist.core import icons, paths, prices, screen  # noqa: E402
from mongpoe2assist.craft import sources  # noqa: E402
from mongpoe2assist.overlay import digits, ritual, scan, view  # noqa: E402
from mongpoe2assist.ui import pics  # noqa: E402

W, H = 1600, 900
GOLD, INK = (216, 182, 116), (228, 221, 208)


# taking pictures of windows

def settle(top, seconds=.4):
    end = time.time() + seconds
    while time.time() < end:
        top.update()
        time.sleep(.01)


def shoot(top, bar=True):
    """[h, w, RGB] of a window, with its title bar or without."""
    settle(top)
    hwnd = user32.GetParent(top.winfo_id()) if bar else top.winfo_id()
    r = wintypes.RECT()
    if bar:             # without the unseen frame around it that is there to be dragged
        ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), 16)
        whole = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(whole))
        cut = r.left - whole.left, r.top - whole.top, r.right - whole.left, r.bottom - whole.top
        w, h = whole.right - whole.left, whole.bottom - whole.top
    else:
        w, h = top.winfo_width(), top.winfo_height()
        cut = 0, 0, w, h
    for f, args in ((user32.PrintWindow, 3), (gdi32.CreateCompatibleDC, 1), (gdi32.CreateCompatibleBitmap, 3), (gdi32.SelectObject, 2), (gdi32.GetDIBits, 7), (gdi32.DeleteObject, 1), (gdi32.DeleteDC, 1), (user32.ReleaseDC, 2)):
        f.argtypes, f.restype = [ctypes.c_void_p] * args, ctypes.c_void_p
    whole_screen = user32.GetDC(None)
    dc = gdi32.CreateCompatibleDC(whole_screen)
    bitmap = gdi32.CreateCompatibleBitmap(whole_screen, w, h)
    old = gdi32.SelectObject(dc, bitmap)
    user32.PrintWindow(hwnd, dc, 2)
    head, out = (ctypes.c_uint32 * 10)(40, w, ctypes.c_uint32(-h).value, 1 | 32 << 16), np.zeros((h, w, 4), np.uint8)
    gdi32.SelectObject(dc, old)
    gdi32.GetDIBits(dc, bitmap, 0, h, out.ctypes.data, head, 0)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(dc)
    user32.ReleaseDC(None, whole_screen)
    return out[cut[1]:cut[3], cut[0]:cut[2], 2::-1].copy()


def save(name, img):
    """As small as it gets without being seen: 256 colours are not enough for the scenes, but for the windows they are."""
    OUT.mkdir(parents=True, exist_ok=True)
    f, im = OUT / f'{name}.png', Image.fromarray(img)
    im.save(f, optimize=True)
    few = OUT / f'{name}.few.png'
    im.quantize(256, dither=Image.Dither.NONE).save(few, optimize=True)
    off = np.abs(np.asarray(Image.open(few).convert('RGB')).astype(int) - img).max(2)
    if (off > 24).mean() < .001 and few.stat().st_size < f.stat().st_size:
        few.replace(f)
    few.unlink(missing_ok=True)
    print(f'{f.relative_to(ROOT)}  {img.shape[1]}x{img.shape[0]}  {f.stat().st_size / 1000:.0f} kB')


# scenes

def stones(w, h, seed=7, size=92):
    """[h, w] A floor of rough stones: cells around scattered points, darker towards their joints and lit from above."""
    r = np.random.default_rng(seed)
    w2, h2, s = w // 2, h // 2, size / 2
    gx, gy = np.meshgrid(np.arange(-1, w2 / s + 2), np.arange(-1, h2 / (.7 * s) + 2))
    px, py = (gx + r.uniform(-.36, .36, gx.shape) + .5 * (gy % 2)) * s, (gy + r.uniform(-.33, .33, gy.shape)) * .7 * s
    y, x = np.mgrid[:h2, :w2].astype(np.float32)
    bend = cv2.resize(r.normal(0, 1, (h2 // 14, w2 // 14, 2)).astype(np.float32), (w2, h2), interpolation=cv2.INTER_CUBIC) * 4
    x, y = x + bend[..., 0], y + bend[..., 1]
    first, second, who = np.full((h2, w2), 1e9, np.float32), np.full((h2, w2), 1e9, np.float32), np.zeros((h2, w2), int)
    for n, (a, b) in enumerate(zip(px.ravel(), py.ravel())):
        x0, x1, y0, y1 = (int(np.clip(v, 0, m)) for v, m in ((a - 2 * s, w2), (a + 2 * s, w2), (b - 2 * s, h2), (b + 2 * s, h2)))
        if x0 < x1 and y0 < y1:
            here = slice(y0, y1), slice(x0, x1)
            d = np.hypot(x[here] - a, (y[here] - b) * 1.35)
            near = d < first[here]
            second[here] = np.where(near, first[here], np.minimum(second[here], d))
            who[here][near], first[here][near] = n, d[near]
    edge = np.clip((second - first) / (.17 * s), 0, 1)

    def noise(soft):
        return cv2.GaussianBlur(r.normal(0, 1, (h2, w2)).astype(np.float32), (0, 0), soft)
    high = edge ** .7 * 6 + noise(1.3) * 1.2 + noise(6) * 4 + r.uniform(-.8, .8, px.size)[who]
    down, across = np.gradient(cv2.GaussianBlur(high.astype(np.float32), (0, 0), .8))
    light = np.clip(1 - .5 * (across + 1.2 * down), .25, 2.2)
    return cv2.resize((np.clip(.18 + .82 * edge, 0, 1) * r.uniform(.66, 1.1, px.size)[who] * light).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)


LAMPS = (.52, .5, .62, (1., .74, .44), 1.), (.14, .2, .34, (.36, .52, .95), .55), (.92, .84, .3, (.95, .36, .22), .45)


def night(w=W, h=H, lamps=LAMPS, seed=7):
    """[h, w, RGB] The floor by night. lamps: (x, y, how far it shines, its colour, how bright)"""
    y, x = np.mgrid[:h, :w].astype(np.float32)
    shine = np.zeros((h, w, 3), np.float32) + np.array([.055, .06, .075])
    for cx, cy, far, colour, bright in lamps:
        d = np.hypot(x / w - cx, (y / h - cy) * h / w * 1.25) / far
        shine += (np.exp(-3.2 * d ** 2) * bright)[..., None] * np.array(colour)
    return np.clip(stones(w, h, seed)[..., None] * shine * np.array([.86, .8, .72]) * 118, 0, 255).astype(np.uint8)


# (letters, plate, edge, beam of light) of the labels, as a loot filter might have them
LOOKS = {'coin': ((236, 220, 180), (20, 16, 10, 215), (150, 128, 82), None), 'dear': ((30, 14, 4), (232, 196, 120, 240), (255, 240, 200), (240, 200, 110)), 'top': ((190, 20, 20), (250, 246, 240, 245), (200, 30, 30), (255, 70, 60)),
         'unique': ((214, 120, 56), (34, 18, 8, 225), (190, 104, 48), (230, 130, 60)), 'gem': ((60, 212, 196), (8, 26, 26, 215), (30, 130, 124), None), 'plain': ((170, 164, 154), (12, 12, 12, 190), None, None)}


def labels(img, some, face='pala.ttf', px=21):
    """Things on the floor. some: (x, y of the middle, text, one of LOOKS)"""
    im = Image.fromarray(img).convert('RGBA')
    beams, plates, f = Image.new('RGBA', im.size), Image.new('RGBA', im.size), ImageFont.truetype(face, px)
    b, d = ImageDraw.Draw(beams), ImageDraw.Draw(plates)
    for x, y, text, look in some:
        ink, paper, edge, beam = LOOKS[look]
        if beam:
            b.polygon([(x - 13, 0), (x + 13, 0), (x + 5, y), (x - 5, y)], fill=(*beam, 74))
            b.ellipse((x - 60, y - 6, x + 60, y + 40), fill=(*beam, 60))
        w, h = f.getlength(text) + 22, round(px * 1.62)
        d.rectangle((x - w / 2, y - h / 2, x + w / 2, y + h / 2), fill=paper, outline=edge and (*edge, 255), width=1)
        d.text((x, y), text, font=f, fill=(*ink, 255), anchor='mm')
    im.alpha_composite(beams.filter(ImageFilter.GaussianBlur(9)))
    im.alpha_composite(plates)
    return np.asarray(im.convert('RGB')).copy()


def priced(img, scanner, more=None, least=1., shine=25.):
    """The scene as the player sees it: with the prices that the program reads there. more(painter, size) draws something else over it."""
    h, w = img.shape[:2]
    look = scanner.look(img[:, :, ::-1].copy()) if scanner else scan.Look('ground', [], [])
    print('  read:', look.kind, ', '.join(f'{t.name} {t.text}' for t in look.tags))
    top = tk.Tk()
    top.overrideredirect(True)
    top.geometry(f'{w}x{h}+0+0')
    c = tk.Canvas(top, width=w, height=h, highlightthickness=0, bd=0)
    c.pack()
    top.photo = tk.PhotoImage(master=c, data=cv2.imencode('.ppm', img[:, :, ::-1])[1].tobytes())
    c.create_image(0, 0, image=top.photo, anchor='nw')
    p = view.Painter(c)
    if look.tags:
        p.tags(look, (w, h), least, shine, scanner.book.div)
        rows = view.finds(look.tags, shine)
        if rows:
            p.list(rows, (w, h), shine, scanner.book.div)
        p.total(look.tags, (w, h), scanner.book.money)
    if more:
        more(p, (w, h))
    out = shoot(top, False)
    top.destroy()
    return out


def pointed_at(img, x, y, name, lines, keys):
    """What an item says when the pointer is on it, in a box of our own, and below it the keys that are pressed."""
    im = Image.fromarray(img).convert('RGBA')
    d = ImageDraw.Draw(im, 'RGBA')
    head, text, key = ImageFont.truetype('pala.ttf', 25), ImageFont.truetype('pala.ttf', 19), ImageFont.truetype('segoeuib.ttf', 20)
    w, h = 420, 74 + 28 * len(lines)
    x0, y0 = x - w // 2, y - h // 2
    d.rectangle((x0, y0, x0 + w, y0 + h), fill=(10, 9, 8, 232), outline=(150, 92, 44, 255), width=1)
    d.rectangle((x0 + 3, y0 + 3, x0 + w - 3, y0 + 44), fill=(52, 26, 10, 235))
    d.text((x, y0 + 24), name, font=head, fill=(222, 134, 66, 255), anchor='mm')
    for n, (line, ink) in enumerate(lines):
        d.text((x, y0 + 68 + 28 * n), line, font=text, fill=(*ink, 255), anchor='mm')
    at = x - 78
    for k in keys:
        wide = max(46, int(key.getlength(k)) + 26)
        d.rounded_rectangle((at, y0 + h + 22, at + wide, y0 + h + 66), 7, fill=(44, 40, 34, 250), outline=(*GOLD, 255), width=2)
        d.text((at + wide / 2, y0 + h + 43), k, font=key, fill=(250, 244, 230, 255), anchor='mm')
        at += wide + 34
        if k != keys[-1]:
            d.text((at - 17, y0 + h + 43), '+', font=key, fill=(*INK, 255), anchor='mm')
    return np.asarray(im.convert('RGB')).copy()


# {(column, row): (what lies there, how many)} of the open stash tab and of the inventory; gear, which has no price: (what it is, its size in cells)
TAB = {(0, 0): ('Divine Orb', 10), (1, 0): ('Divine Orb', 7), (2, 0): ('Fracturing Orb', 1), (3, 0): ('Orb of Annulment', 12), (4, 0): ('Orb of Chance', 38), (5, 0): ('Vaal Orb', 24), 
       (0, 1): ('Exalted Orb', 40), (1, 1): ('Exalted Orb', 40), (2, 1): ('Exalted Orb', 26), (3, 1): ('Chaos Orb', 40), (4, 1): ('Chaos Orb', 31), (5, 1): ('Regal Orb', 40), (0, 2): ('Orb of Alchemy', 33), (1, 2): ("Artificer's Orb", 21),
       (2, 2): ("Gemcutter's Prism", 9), (3, 2): ('Regal Orb', 18), (9, 0): ('Omen of Whittling', 2), (10, 0): ('Omen of Sinistral Erasure', 1), (11, 0): ('Omen of Greater Exaltation', 6), (9, 1): ('Omen of Dextral Annulment', 1),
       (10, 1): ('Omen of Light', 1), (11, 1): ('Omen of Chance', 1), (0, 4): ('Essence of Horror', 1), (1, 4): ('Essence of the Breach', 3), (2, 4): ('Essence of Opulence', 10), (3, 4): ('Essence of Abrasion', 4), (4, 4): ('Essence of Insanity', 2),
       (0, 5): ('Essence of Delirium', 5), (1, 5): ('Essence of Hysteria', 2), (7, 4): ('Liquid Despair', 3), (8, 4): ('Liquid Paranoia', 8), (9, 4): ('Celestial Alloy', 2), (10, 4): ('Runic Alloy', 5), (11, 4): ('Sovereign Alloy', 3),
       (7, 5): ('Reaver Catalyst', 11), (8, 5): ('Refined Necrotic Catalyst', 2), (9, 5): ('Preserved Collarbone', 4), (10, 5): ('Ancient Rib', 1), (11, 5): ('Ancient Jawbone', 1), (0, 7): ('sword', (1, 3)), (1, 7): ('shield', (2, 2)), (3, 7): ('ring', (1, 1)),
       (4, 7): ('ring', (1, 1)), (1, 9): ('belt', (2, 1)), (4, 9): ('sword', (1, 3)), (7, 7): ('helmet', (2, 2)), (5, 9): ('Greater Rune of Alacrity', 1), (6, 9): ('Perfect Charging Rune', 2), (9, 7): ('coat', (2, 3)), (0, 11): ('Exalted Orb', 12), (1, 11): ('Chaos Orb', 9), (11, 11): ('Divine Orb', 2)}
BAG = {(0, 0): ('Divine Orb', 3), (1, 0): ('Exalted Orb', 17), (0, 1): ('Chaos Orb', 22), (1, 1): ('Vaal Orb', 6), (3, 0): ('Omen of Greater Exaltation', 2), (3, 1): ('Essence of Opulence', 4), (0, 2): ('Regal Orb', 11), (1, 2): ("Gemcutter's Prism", 5),
       (5, 0): ('sword', (1, 3)), (6, 0): ('coat', (2, 3)), (8, 0): ('ring', (1, 1)), (9, 1): ('helmet', (2, 2)), (8, 3): ('belt', (2, 1)), (11, 4): ('Orb of Annulment', 2)}


def count(img, x, y, n):
    """How many there are, written on an item whose picture has its corner at x, y (px of img): white with a dark edge, in the strokes the program knows digits by."""
    face, u, fine = digits.ENGLISH, len(img) / ritual.HIGH, digits.FINE
    x, y, k = x + face.x * u, y + face.y * u, fine / u                 # k: px of the fine canvas in one of the picture
    a, b = int(x - 4 * u), int(y - 4 * u)
    w, h = round((14 * len(str(n)) + 10) * u), round(22 * u)
    ink = np.zeros((round(h * k), round(w * k)), np.uint8)
    at = np.array([(x - a) * k, (y - b) * k]) - digits.ROOM[:2]
    for d in str(n):
        far, strokes = face.digits[int(d)]
        cv2.polylines(ink, [np.rint(digits._line(s) + at).astype(np.int32) for s in strokes.split(';')], False, 255)
        at = at + (far, 0)
    ink = cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, face.pen))
    rim = cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (27, 27)))
    ink, rim = (cv2.resize(v, (w, h), interpolation=cv2.INTER_AREA)[..., None] / 255 for v in (ink, rim))
    part = img[b:b + h, a:a + w]
    part[:] = part * (1 - rim) * (1 - ink) + 255 * ink


# corners of gear in a square, or in what it is wide and high
GEAR = {'sword': ((.5, .03), (.6, .1), (.6, .64), (.86, .67), (.86, .72), (.58, .73), (.58, .92), (.66, .95), (.5, .98), (.34, .95), (.42, .92), (.42, .73), (.14, .72), (.14, .67), (.4, .64), (.4, .1)),
        'shield': ((.5, .06), (.86, .18), (.84, .54), (.5, .92), (.16, .54), (.14, .18)), 'belt': ((.03, .34), (.4, .36), (.4, .24), (.6, .24), (.6, .36), (.97, .34), (.97, .66), (.6, .64), (.6, .76), (.4, .76), (.4, .64), (.03, .66)),
        'helmet': ((.5, .06), (.74, .14), (.87, .38), (.87, .84), (.7, .92), (.67, .58), (.55, .5), (.55, .8), (.45, .8), (.45, .5), (.33, .58), (.3, .92), (.13, .84), (.13, .38), (.26, .14)),
        'coat': ((.36, .05), (.5, .12), (.64, .05), (.92, .16), (.99, .42), (.82, .47), (.79, .36), (.82, .95), (.18, .95), (.21, .36), (.18, .47), (.01, .42), (.08, .16))}


def gear(what, w, h, ink=(150, 140, 122)):
    """[h, w, red green blue alpha] Something to wear, w px wide and h px high."""
    im, big = np.zeros((h, w, 4)), 4
    if what == 'ring':
        s = min(w, h)
        for ink, r, x in ((58, 50, 38), .36, .56), ((176, 160, 128), .33, .56), ((92, 80, 60), .235, .56):
            pics._lay(im, ink, pics._disc(s, .5, x, r))
        im[pics._disc(s, .5, .56, .205) > .5] = 0
        pics._lay(im, (40, 34, 60), pics._shape(s, [(.5, .04), (.68, .17), (.5, .36), (.32, .17)]))
        pics._lay(im, (168, 120, 214), pics._shape(s, [(.5, .08), (.63, .17), (.5, .31), (.37, .17)]))
        return im
    points, middle = np.array(GEAR[what]), np.array([.5, .5])
    for inner, c in (1, .38), (.86, 1.), (.86, 1.35):
        mask = np.zeros((h * big, w * big), np.uint8)
        cv2.fillPoly(mask, [((middle + (points - middle) * inner) * (w * big, h * big)).astype(np.int32)], 255)
        if c > 1:
            mask[:, w * big // 2:] = 0          # lit from the left
        pics._lay(im, np.minimum(255, np.array(ink) * c), cv2.resize(mask, (w, h), interpolation=cv2.INTER_AREA) / 255, .8 if c > 1 else 1.)
    return im


def signed(name, n):
    """One of the program's own drawings with a sign on it: in the game no two are alike, either."""
    im, c = pics.drawing(name, 106), np.array(pics.colour(name), float)
    a, points, r, deep = np.arange(2 * (3 + n % 5)), 3 + n % 5, .17 + .035 * (n % 3), (.38, .62, .86)[n // 5 % 3]
    far, turn = np.where(a % 2, deep, 1) * r, a * np.pi / points + n
    pics._lay(im, c * .16 if n % 2 else np.minimum(255, c * .3 + 180), pics._shape(106, np.stack([.5 + np.cos(turn) * far, .48 + np.sin(turn) * far], 1)), .95)
    return im


def window(d, box, title, f):
    """An empty window of a game, drawn by us."""
    x, y, x1, y1 = box
    d.rectangle(box, fill=(20, 17, 14), outline=(116, 94, 56), width=2)
    d.rectangle((x + 5, y + 5, x1 - 5, y1 - 5), outline=(56, 47, 32), width=1)
    d.rectangle((x + 6, y + 6, x1 - 6, y + 52), fill=(36, 30, 22))
    d.line((x + 6, y + 52, x1 - 6, y + 52), fill=(116, 94, 56), width=1)
    d.text(((x + x1) / 2, y + 30), title, font=f, fill=GOLD, anchor='mm')


def vault(book):
    """An open stash tab and the inventory, with things we have drawn ourselves: the program knows them by these pictures, as it knows those of the game by theirs."""
    names = sorted({name for name, n in (*TAB.values(), *BAG.values()) if isinstance(n, int)})
    some = prices.PriceBook(book.league, book.when, book.div, book.chaos, [i for i in book.items if i.name in names])
    art = {name: signed(name, {"Artificer's Orb": 7, 'Essence of the Breach': 3, 'Perfect Charging Rune': 9}.get(name, n)) for n, name in enumerate(names)}
    for i in some.items:
        paths.save(icons.file(i.icon), cv2.imencode('.png', art[i.name][:, :, [2, 1, 0, 3]].astype(np.uint8))[1].tobytes())
    im = Image.fromarray(night(1920, 1080, ((.5, .42, .42, (1., .74, .44), 1.), (.42, .05, .3, (.36, .52, .95), .5)), 9))
    d, head, less, c = ImageDraw.Draw(im), ImageFont.truetype('pala.ttf', 25), ImageFont.truetype('pala.ttf', 18), ritual.CELL
    window(d, (4, 6, 664, 868), 'Stash', head)
    for n, text in enumerate(('Currency', 'Maps', 'Gear', 'Sale', 'Later')):
        x = 18 + 104 * n
        d.rectangle((x, 72, x + 98, 104), fill=(70, 54, 28) if not n else (32, 28, 23), outline=(150, 120, 66) if not n else (70, 60, 44))
        d.text((x + 49, 88), text, font=less, fill=GOLD if not n else (158, 148, 130), anchor='mm')
    window(d, (1920 - 660, 6, 1916, 868), 'Inventory', head)
    img = np.asarray(im).copy()

    def lay(a, x, y, ground=(4, 4, 29)):
        h, w = a.shape[:2]
        img[y:y + h, x:x + w] = a[:, :, :3] * a[:, :, 3:] / 255 + np.array(ground) * (1 - a[:, :, 3:] / 255)
    for what, x, y, w, h in (('sword', 40, 80, 116, 230), ('shield', 504, 110, 116, 170), ('helmet', 272, 72, 116, 116), ('coat', 272, 204, 116, 176), ('belt', 212, 392, 236, 62), ('ring', 196, 232, 60, 60), ('ring', 404, 232, 60, 60)):
        img[y:y + h, 1260 + x:1260 + x + w] = 8, 8, 26
        wide = 66 if what == 'sword' else w - 12
        lay(gear(what, wide, h - 12), 1260 + x + (w - wide) // 2, y + 6, (8, 8, 26))
        cv2.rectangle(img, (1260 + x, y), (1260 + x + w, y + h), (84, 70, 44), 2)
    counts = []
    for things, (x0, y0), rows in (TAB, (16.5, 126.8), 12), (BAG, (1920 - 649.2, 589.2), 5):
        x1, y1 = x0 + 12 * c, y0 + rows * c
        img[round(y0):round(y1), round(x0):round(x1)] = 10
        for n in range(13):
            cv2.line(img, (round(x0 + n * c), round(y0)), (round(x0 + n * c), round(y1)), (56, 47, 33), 1)
        for n in range(rows + 1):
            cv2.line(img, (round(x0), round(y0 + n * c)), (round(x1), round(y0 + n * c)), (56, 47, 33), 1)
        for (a, b), (name, n) in things.items():
            x, y = x0 + a * c, y0 + b * c
            if name in art:
                lay(cv2.resize(art[name].astype(np.float32), (round(c), round(c)), interpolation=cv2.INTER_AREA).clip(0, 255), round(x), round(y))
                counts.append((x, y, n))
            else:
                lay(gear(name, *(round(v * c) - 1 for v in n)), round(x) + 1, round(y) + 1)
            w, h = (1, 1) if name in art else n
            cv2.rectangle(img, (round(x), round(y)), (round(x + w * c), round(y + h * c)), (56, 47, 33), 1)
    img = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)
    for x, y, n in counts:
        count(img, x * W / 1920, y * W / 1920, n)
    im = Image.fromarray(img)
    d, key, thai = ImageDraw.Draw(im), ImageFont.truetype('segoeuib.ttf', 26), ImageFont.truetype('LeelawUI.ttf', 21)
    d.rounded_rectangle((768, 772, 832, 826), 8, fill=(44, 40, 34), outline=GOLD, width=2)
    d.text((800, 798), 'F6', font=key, fill=(250, 244, 230), anchor='mm')
    d.text((800, 850), 'กดหนึ่งครั้ง อ่านหนึ่งครั้ง', font=thai, fill=(226, 218, 202), anchor='mm')
    scanner = scan.Scanner(4)
    scanner.use(some, ritual.Reader(some))
    return priced(np.asarray(im).copy(), scanner)


ENGLISH = [(812, 300, 'Divine Orb', 'top'), (560, 392, '20x Exalted Orb', 'dear'), (1130, 372, 'Greater Chaos Orb', 'dear'), (930, 470, 'Silk Robe', 'unique'), (420, 540, 'Omen of Whittling', 'top'),
           (1250, 560, 'Uncut Skill Gem (Level 19)', 'gem'), (760, 610, '3x Regal Orb', 'coin'), (1010, 700, 'Scroll of Wisdom', 'plain'), (520, 720, 'Orb of Alchemy', 'coin'), (300, 330, 'Heavy Bow', 'plain'), (1330, 270, "Perfect Jeweller's Orb", 'dear')]


# windows of the program

class Offline:
    def __init__(self, *args):
        raise OSError('offline')


class Desk:
    """The program itself with the prices it has, and without a connection."""

    def __init__(self, book):
        prices.Site.__init__, sources.WEEK = Offline.__init__, 1e12
        self.app = app.App()
        self.app.book = book
        self.app.window.leagues([book.league, 'Standard'])
        self.app.window.say('game', 'พบแล้ว 1904×1011')
        self.app.window.say('prices', f'{book.league} · 12 นาทีที่แล้ว · 1 div = {book.money(book.div, "ex")}')
        self.app.window.say('reader', 'พร้อม กด Alt หรือ F6 ในเกม')
        self.app.window.say('last', 'ของบนพื้น 10 รายการ ใช้เวลา 0.4 วินาที')
        self.root, self.page = self.app.root, self.app.window.craft

    def tab(self, n):
        next(w for w in self.root.winfo_children() if w.winfo_class() == 'TNotebook').select(n)

    def size(self, w, h):
        self.root.geometry(f'{w}x{h}+20+20')
        settle(self.root)

    def until(self, true, most=60):
        end = time.time() + most
        while not true():
            if time.time() > end:
                raise TimeoutError(self.page.line.cget('text'))
            try:
                what, value = self.app.news.get(timeout=.02)
            except queue.Empty:
                self.root.update()
                continue
            if what in ('error', 'log'):
                print(' ', str(value)[-600:])
            else:
                getattr(self.app, '_on_' + what)(value)

    def item(self, text):
        self.page.item = None
        self.app.bench.text(text)
        self.until(lambda: self.page.item is not None)
        settle(self.root)

    def close(self):
        self.root.destroy()


RING = '''Item Class: Rings
Rarity: Rare
Storm Spiral
Amethyst Ring
--------
Requires: Level 60
--------
Item Level: 80
--------
{ Implicit Modifier }
+10(7-13)% to Chaos Resistance (implicit)
--------
{ Prefix Modifier "Virile" (Tier: 2) }
+107(100-119) to maximum Life
{ Prefix Modifier "Cobalt" (Tier: 5) }
+95(90-104) to maximum Mana
{ Suffix Modifier "of the Volcano" (Tier: 2) }
+38(36-40)% to Fire Resistance
{ Suffix Modifier "of the Fox" (Tier: 7) }
+14(11-15)% to Lightning Resistance
'''
ROBE = '''Item Class: Body Armours
Rarity: Magic
Incandescent Vile Robe of the Volcano
--------
Energy Shield: 312
--------
Requires: Level 65
--------
Item Level: 82
--------
{ Prefix Modifier "Incandescent" (Tier: 3) }
85(80-91)% increased Energy Shield
{ Suffix Modifier "of the Volcano" (Tier: 3) }
+33(31-35)% to Fire Resistance
'''
GUIDE = '''# แหวน life กับต้านทานด้วย Greater Essence
ที่มา: https://www.youtube.com/watch?v=abcdefghijk
แพตช์: 1.0
ความเชื่อมั่น: ยืนยันแล้ว
ฐาน: Rings
item level: 75
mod ที่ต้องการ: +# to maximum Life; +#% to Fire Resistance

## ขั้นตอน

1. [0:33] ทำให้เป็น Magic ที่มี life
   ใช้: Greater Orb of Transmutation
   ถ้าไม่ได้: เติมด้วย Greater Orb of Augmentation แล้วค่อยเริ่มใหม่
2. [2:10] ใส่ต้านทานที่ขาดด้วย essence
   ใช้: Greater Essence of Insulation
3. [4:45] เติมช่องที่เหลือ
   ใช้: Exalted Orb

## จุดที่ควรหยุด

- ได้ 4 mod ดีแล้วให้ขาย อย่าฝืนต่อ

## บันทึก

ผู้ทำคลิปลอง 20 วง สำเร็จ 7 วง
'''


def windows(want, book):
    """The pictures of the program's own windows that are wanted."""
    d = Desk(book)
    page = d.page
    if 'overlay' in want:
        d.size(600, 790)
        save('overlay', shoot(d.root))
    d.tab(1)
    d.size(1240, 830)
    d.item(RING)
    if 'craft-advise' in want:
        d.size(600, 900)
        save('craft-advise', shoot(d.root))
        d.size(1240, 830)
    if 'craft-choose' in want:
        d.size(600, 900)
        page.mine.set(True)
        page._drop(next(l for l in page.lines if 'Mana' in l.mod.text))
        page._choose('suffix', next(l for l in page.lines if 'Lightning' in l.mod.text))
        page.find.insert(0, 're')
        page._found(new=True)
        page._tiers(next(r for r in page.listed if 'Cold Resistance' in r.mod.text))
        save('craft-choose', shoot(d.root))
        d.size(1240, 830)
    if {'craft-plan', 'next', 'hero'} & set(want):
        page.clear()
        d.item(ROBE)
        page.mine.set(True)
        for l in page.lines:
            l.level = l.mod.tiers[3].level
        for side, text, n in ('prefix', '+# to maximum Life', 6), ('suffix', '+#% to Cold Resistance', 4):
            mod = next(m for m in page.gear_.mods if m.kind == 'normal' and m.text == text)
            page._choose(side)
            page._take(mod, mod.tiers[n - 1].level)
        page._go()
        d.until(lambda: page.plans is not None)
        if page.plans.later:                # the third plan as well, so that all of them can be compared
            said = page.line.cget('text')
            page.on.craft_keep()
            d.until(lambda: not page.plans.later)
            page.way.set(page.plans.best())
            page._show()
            page.say(said, 'ok')
        page.sheet.top()
        plan = shoot(d.root)
        if 'craft-plan' in want:
            save('craft-plan', plan)
        if 'hero' in want:
            hero(plan, book)
        if 'next' in want:
            said = page.tellers['hand'].next()
            save('next', priced(labels(night(1600, 420, seed=3), []), None, lambda p, size: p.note(said, (1600, 900)))[:420])
    if 'brain' in want:
        d.app.shelf.save(GUIDE)
        d.app.shelf.save('# ธนูฟิสิคัลงบน้อย\nแพตช์: 1.0\nฐาน: Bows\n\n## ขั้นตอน\n1. เริ่มจาก Greater Orb of Transmutation\n   ใช้: Greater Orb of Transmutation\n')
        d.app.workshop.start = lambda: None
        d.app.brain()
        w = d.app.brains
        w.open(next(g.file for g in d.app.shelf.all() if 'แหวน' in g.title))
        now, link = time.time(), 'https://www.youtube.com/watch?v=abcdefghij'
        d.app.workshop.jobs[:] = [
            jobs.Job('clip', link + 'a', 'gemini', 'คราฟถุงมือ attack speed ให้คุ้ม', stage='asking', added=now, began=now - 41, letters=1842, id='a'),
            jobs.Job('clip', link + 'k', 'gemini', 'แหวน life กับต้านทานด้วย Greater Essence', stage='done', added=now - 400, began=now - 390, ended=now - 318, id='b', files=[[f, ''] for f in w.books if 'แหวน' in f]),
            jobs.Job('note', 'ธนู.txt', 'claude', 'ธนู.txt', stage='done', added=now - 900, began=now - 890, ended=now - 848, id='c', files=[[f, ''] for f in w.books if 'ธนู' in f])]
        w.refresh()
        w.queue.selection_set('a')
        settle(w.top)
        w.hint.configure(text='พบ claude และ gemini-api\nโน้ตและลิงก์ที่เพิ่มจะถูกส่งให้โมเดลสรุปทันที')
        save('brain', shoot(w.top))
    d.close()


def hero(plan, book):
    """The picture on top of the README: name, what it is, and both halves of the program."""
    scanner = scan.Scanner(4)
    scanner.use(book)
    w, h = 1600, 760
    floor = labels(night(w, h, ((.2, .62, .5, (1., .72, .42), 1.), (.8, .3, .5, (.42, .5, .9), .5)), 11), [(420, 470, 'Divine Orb', 'top'), (250, 560, '20x Exalted Orb', 'dear'), (520, 640, 'Silk Robe', 'unique'), (300, 690, '3x Regal Orb', 'coin')], px=20)          # larger ones the program takes for something else in a picture this low
    im = Image.fromarray(priced(floor, scanner, shine=1e9)).convert('RGBA')
    small = Image.fromarray(plan).resize((round(plan.shape[1] * .72), round(plan.shape[0] * .72)), Image.LANCZOS).convert('RGBA')
    x, y = w - small.width - 36, (h - small.height) // 2 + 34
    shade = Image.new('RGBA', im.size)
    ImageDraw.Draw(shade).rounded_rectangle((x - 6, y - 2, x + small.width + 6, y + small.height + 14), 14, fill=(0, 0, 0, 210))
    im.alpha_composite(shade.filter(ImageFilter.GaussianBlur(18)))
    round_ = Image.new('L', small.size)
    ImageDraw.Draw(round_).rounded_rectangle((0, 0, small.width - 1, small.height - 1), 8, fill=255)
    im.paste(small, (x, y), round_)
    d = ImageDraw.Draw(im)
    logo = Image.open(ROOT / 'mongpoe2assist' / 'assets' / 'icon.png').convert('RGBA').resize((92, 92), Image.LANCZOS)
    im.alpha_composite(logo, (52, 44))
    large, less, thai = ImageFont.truetype('pala.ttf', 60), ImageFont.truetype('pala.ttf', 47), ImageFont.truetype('LeelawUI.ttf', 27)
    at = 166
    for c in 'Mongpoe2assist':
        f = less if c.islower() else large
        d.text((at + 2, 112 + 2), c.upper(), font=f, fill=(0, 0, 0, 200), anchor='ls')
        d.text((at, 112), c.upper(), font=f, fill=(*GOLD, 255), anchor='ls')
        at += f.getlength(c.upper())
    d.line((56, 158, at, 158), fill=(*GOLD, 120), width=1)
    for n, text in enumerate(('ราคาบนจอเกม', 'แผนคราฟทีละขั้น', 'สมองกลางเก็บแนวทาง')):
        d.text((58, 204 + 44 * n), text, font=thai, fill=(*INK, 255), anchor='lm')
    d.text((58, 204 + 44 * 3 + 6), 'สำหรับ Path of Exile 2 ภาษาไทยและอังกฤษ', font=ImageFont.truetype('LeelawUI.ttf', 19), fill=(206, 198, 184, 255), anchor='lm')
    save('hero', np.asarray(im.convert('RGB')))


BELT = '''Item Class: Belts
Rarity: Unique
Heavy Belt
--------
Item Level: 81
--------
Unidentified
'''


def copied(book):
    """The price of the thing under the pointer, when the game's own copy key is pressed: all that an unidentified one can be."""
    from mongpoe2assist.core.names import Names
    from mongpoe2assist.craft import item
    from mongpoe2assist.craft.mods import Bases
    rows = [r for t in item.what_is(item.copied(BELT, Names(), Bases()), book) for r in view.finds([t], 0)] + [('?', 'หรือ Unique อื่นที่ตอนนี้ไม่มีใครขาย', 0.)]          # as in app.py
    scene = pointed_at(night(1600, 470, ((.6, .5, .5, (1., .74, .44), .9), (.1, .3, .4, (.36, .52, .95), .5)), 5), 960, 190, 'Heavy Belt', [('Item Level: 81', (164, 156, 142)), ('Unidentified', (214, 60, 48))], ('Ctrl', 'C'))
    return priced(scene, None, lambda p, size: p.list(rows, (1600, 900), 25., book.div))


ALL = 'hero', 'ground', 'copy', 'stash', 'craft-plan', 'craft-choose', 'craft-advise', 'brain', 'overlay', 'next'


def main(want):
    book = prices.load(prices.saved_leagues()[0])
    book.when = time.time()             # old prices would get a question mark
    if 'ground' in want:
        scanner = scan.Scanner(4)
        scanner.use(book)
        save('ground', priced(labels(night(), ENGLISH), scanner))
    if 'copy' in want:
        save('copy', copied(book))
    if 'stash' in want:
        save('stash', vault(book))
    if set(want) - {'ground', 'copy', 'stash'}:
        windows(want, book)


if __name__ == '__main__':
    screen.real_pixels()
    main(sys.argv[1:] or ALL)
