"""Small pictures for the windows: those of the things in the game when they have been downloaded, and else our own drawings.

Each drawing is a plain sign for a kind of thing, in a colour of its own, so that a step can be found again at a glance.
Greater and Perfect ones have one and two marks below.  Nothing here is taken from the game.
"""
import colorsys
import zlib

import cv2
import numpy as np

from ..core import icons

SOFT = 4                # drawn this many times larger, then made smaller: that gives soft edges
COLOURS = {'Transmutation': (92, 132, 210), 'Augmentation': (110, 170, 226), 'Alchemy': (214, 170, 78), 'Regal': (154, 104, 200), 'Exalted': (198, 176, 128), 'Chaos': (150, 166, 84), 'Annulment': (196, 206, 224),
           'Fracturing': (206, 120, 74), 'Divine': (238, 206, 132), 'Vaal': (190, 58, 48)}
KINDS = (('Omen ', 'omen'), ('Essence', 'essence'), ('Liquid', 'vial'), ('Alloy', 'bar'), ('Jawbone', 'bone'), ('Rib', 'bone'), ('Collarbone', 'bone'), ('Cranium', 'bone'), ('Catalyst', 'vial'), (' Orb', 'orb'), ('Orb ', 'orb'), ('Rune', 'rune'))


def kind(name):
    """What a thing is drawn as."""
    return next((k for part, k in KINDS if part in name), 'gem')


def colour(name):
    """RGB. The same name always has the same one."""
    known = next((c for part, c in COLOURS.items() if part in name), None)
    if known:
        return known
    h = zlib.crc32(name.replace('Greater ', '').replace('Perfect ', '').replace('Lesser ', '').encode()) % 360 / 360
    return tuple(round(255 * c) for c in colorsys.hsv_to_rgb(h, .48, .86))


def _shape(size, points):
    """[size, size] 0 to 1, soft at the edge. points: corners as shares of the size."""
    big = np.zeros((size * SOFT,) * 2, np.uint8)
    cv2.fillPoly(big, [(np.array(points) * size * SOFT).astype(np.int32)], 255, cv2.LINE_AA)
    return cv2.resize(big, (size, size), interpolation=cv2.INTER_AREA) / 255


def _disc(size, x, y, r):
    v, u = (np.mgrid[:size, :size] + .5) / size
    return np.clip((r - np.hypot(u - x, v - y)) * size + .5, 0, 1)


def _lay(im, ink, mask, strength=1.):
    """Paint a colour onto the picture."""
    a = (mask * strength)[..., None]
    old = im[..., 3:] / 255
    new = a + old * (1 - a)
    im[..., :3] = np.where(new > 0, (np.array(ink, float) * a + im[..., :3] * old * (1 - a)) / np.maximum(new, 1e-9), 0)
    im[..., 3:] = new * 255


def _tone(c, by):
    return tuple(np.clip(np.array(c, float) * by, 0, 255))


def drawing(name, size, what=''):
    """[size, size, red green blue alpha] for a thing. what: draw it as this kind."""
    what, c = what or kind(name), colour(name)
    im, dark, light = np.zeros((size, size, 4)), _tone(c, .38), tuple(np.minimum(255, np.array(c) * .55 + 130))
    v, u = (np.mgrid[:size, :size] + .5) / size
    glow = np.clip(1.15 - 1.7 * np.hypot(u - .38, v - .32), 0, 1)
    if what == 'orb':
        _lay(im, dark, _disc(size, .5, .47, .40))
        _lay(im, c, _disc(size, .5, .47, .345))
        _lay(im, light, _disc(size, .5, .47, .345), glow * .75)
        _lay(im, dark, np.maximum(_disc(size, .5, .47, .235) - _disc(size, .5, .47, .185), 0), .8)
        _lay(im, light, _disc(size, .5, .47, .095))
    elif what == 'omen':
        _lay(im, dark, _shape(size, [(.5, .04), (.9, .47), (.5, .9), (.1, .47)]))
        _lay(im, c, _shape(size, [(.5, .12), (.82, .47), (.5, .82), (.18, .47)]))
        _lay(im, light, _shape(size, [(.5, .12), (.82, .47), (.5, .47), (.18, .47)]), .35)
        _lay(im, dark, _shape(size, [(.27, .47), (.38, .38), (.5, .35), (.62, .38), (.73, .47), (.62, .56), (.5, .59), (.38, .56)]))
        _lay(im, light, _disc(size, .5, .47, .075))
    elif what in ('essence', 'vial'):
        a = np.linspace(-.25 * np.pi, 1.25 * np.pi, 40)
        drop = [(.5, .05), *zip(.5 + .33 * np.cos(a), .57 + .33 * np.sin(a))] if what == 'essence' else [(.4, .06), (.6, .06), (.6, .3), (.82, .62), (.76, .86), (.24, .86), (.18, .62), (.4, .3)]
        _lay(im, dark, _shape(size, drop))
        small = [(.5 + (x - .5) * .78, .52 + (y - .52) * .8) for x, y in drop]
        _lay(im, c, _shape(size, small))
        _lay(im, light, _shape(size, small), glow * .8)
        if what == 'vial':
            _lay(im, light, _shape(size, [(.36, .03), (.64, .03), (.64, .12), (.36, .12)]))
    elif what == 'bar':
        _lay(im, dark, _shape(size, [(.26, .24), (.96, .24), (.76, .76), (.04, .76)]))
        _lay(im, c, _shape(size, [(.31, .31), (.86, .31), (.7, .69), (.14, .69)]))
        _lay(im, light, _shape(size, [(.31, .31), (.86, .31), (.82, .41), (.27, .41)]), .7)
    elif what == 'bone':
        c, dark, light = (214, 203, 176), (84, 74, 54), (246, 240, 222)
        for ink, r, w in (dark, .165, .105), (c, .125, .062):
            for x, y in (.2, .66), (.33, .8), (.67, .2), (.8, .33):
                _lay(im, ink, _disc(size, x, y, r))
            _lay(im, ink, _shape(size, [(.28 - w * .7, .72 - w * .7), (.72 - w * .7, .28 - w * .7), (.72 + w * .7, .28 + w * .7), (.28 + w * .7, .72 + w * .7)]))
        _lay(im, light, _disc(size, .66, .19, .05))
    elif what == 'rune':
        _lay(im, dark, _shape(size, [(.24, .08), (.76, .08), (.88, .4), (.76, .9), (.24, .9), (.12, .4)]))
        _lay(im, _tone(c, .7), _shape(size, [(.29, .15), (.71, .15), (.81, .41), (.7, .83), (.3, .83), (.19, .41)]))
        for line in [(.46, .26), (.54, .26), (.54, .74), (.46, .74)], [(.5, .3), (.7, .44), (.66, .5), (.5, .39)], [(.5, .5), (.7, .64), (.66, .7), (.5, .59)]:
            _lay(im, light, _shape(size, line))
    elif what == 'base':
        c, dark, light = (150, 142, 126), (58, 52, 42), (224, 216, 198)
        shield = [(.5, .06), (.86, .18), (.84, .54), (.5, .92), (.16, .54), (.14, .18)]
        _lay(im, dark, _shape(size, shield))
        _lay(im, c, _shape(size, [(.5 + (x - .5) * .8, .48 + (y - .48) * .82) for x, y in shield]))
        _lay(im, light, _shape(size, [(.5, .13), (.21, .24), (.23, .52), (.5, .82)]), .45)
    else:
        _lay(im, dark, _shape(size, [(.3, .14), (.7, .14), (.92, .42), (.5, .9), (.08, .42)]))
        _lay(im, c, _shape(size, [(.33, .2), (.67, .2), (.84, .42), (.5, .81), (.16, .42)]))
        _lay(im, light, _shape(size, [(.33, .2), (.67, .2), (.6, .42), (.4, .42)]), .7)
        _lay(im, light, _shape(size, [(.4, .42), (.6, .42), (.5, .81)]), .3)
    marks = 2 if name.startswith('Perfect ') or name.startswith('Ancient ') else 1 if name.startswith('Greater ') else 0
    for n in range(marks):
        x = .5 + (n - (marks - 1) / 2) * .24
        _lay(im, (20, 16, 8), _disc(size, x, .9, .105))
        _lay(im, (240, 204, 120), _disc(size, x, .9, .07))
    return im


def fit(bgra, size):
    """A downloaded picture, as large as fits, in the middle of [size, size, red green blue alpha]."""
    h, w = bgra.shape[:2]
    k = size / max(h, w)
    small = cv2.resize(bgra, (max(1, round(w * k)), max(1, round(h * k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    out = np.zeros((size, size, 4))
    y, x = (size - small.shape[0]) // 2, (size - small.shape[1]) // 2
    out[y:y + small.shape[0], x:x + small.shape[1]] = small[..., (2, 1, 0, 3)]
    return out


class Album:
    """Pictures by name for Tk. address(name): where the picture of a thing comes from, '' when nobody knows."""

    def __init__(self, look, address=lambda name: ''):
        self.look, self.address, self.known = look, address, {}

    def get(self, name, size=30, what=''):
        px = self.look.px(size)
        url = '' if what else self.address(name)
        there = bool(url) and icons.file(url).exists()
        key = name, px, what, there
        if key not in self.known:
            raw = icons.load(url) if there else None
            self.known[key] = self.look.keep(fit(raw, px) if raw is not None else drawing(name, px, what))
        return self.known[key]

    def number(self, n, size=24, done=False):
        """A number in a ring, for the steps of a plan."""
        from .style import BACK, BRASS, GOLD, pane
        px = self.look.px(size)
        key = 'ring', px, done
        if key not in self.known:
            self.known[key] = self.look.keep(pane(px, px, px / 2, GOLD if done else BACK, GOLD if done else BRASS, None, max(1.3, 1.4 * self.look.big)))
        return self.known[key]
