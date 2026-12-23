"""The number at the upper left of an item: how many pieces there are.

In a small window its digits are 8 px high and their thin strokes are grey: the text reader loses most of them.  Here each digit is
laid over the picture, at every part of a px, and the one that is most alike is taken.  Few places have to be tried: where a number
begins is known from the picture of the item, which ritual.Matcher finds to the px, and how far its digits are apart from the typeface.

To measure how alike they are whatever the brightness, with the dark outline as a part of each digit, is an idea of Affixsmith
(`readAmount` in its src/core/stash/number.ts, MIT licence, see THIRD_PARTY.md).  Its shapes were cut out of the game.  These here are
drawings of our own, points on the strokes of a broad pen, measured against real numbers of the English and the Thai client.
"""
import functools
from typing import NamedTuple

import cv2
import numpy as np

from .ritual import CELL, HIGH

FINE = 10                   # the strokes are given in tenths of a px of a window 1080 px high
ROOM = 40, 40, 170, 190     # x and y of a digit's corner on the fine canvas, and the size of that
PARTS = 3                   # places tried within one px, across and down
OUTLINE = .6                # px of the screen: so much of the dark line around the digits counts. In the game it is twice as wide, whatever the size of the window
FLAT = 60                   # a spot with less contrast than this (variance) has no digit
AWAY, APART = 1.25, .75     # px that a number may begin elsewhere than expected, and a digit stand nearer or farther: of the screen, for the game may round to whole ones, or of 1080 in larger windows
ALIKE, LEAD = .65, .04      # what a digit needs: likeness, and how far the next best one has to be behind
FURTHER = .78               # likeness of a digit behind another one: a bright edge of the item looks a little like a 1, too. Real ones have .94 and more
MORE, NONE = .7, .55        # as good as the digits before it: one more digit, or surely none. What lies between is in doubt
CLEAR = .8                  # so much like a digit is one, however dark: it lies under the edge of a tooltip
LIGHT = .68, 1.4            # an item is about as bright against its icon as its number against white, else a tooltip hides a part
KNOWN = .84                 # likeness of the numbers in a window, on average: with less it is not this typeface. Real ones have .88 and more, others up to .82


class Face(NamedTuple):
    """The digits of one typeface."""
    x: float                # where a number begins: px of 1080 right of and below the corner of the item's picture
    y: float
    pen: tuple              # its width and height
    digits: tuple           # of 0 to 9: how far it is to the next one, and the strokes: points of a smooth line, or both ends of a straight one


ENGLISH = Face(5.9, 5.4, (17, 13), (
    (90, '36,6 13,24 10,55 18,84 37,92 59,84 71,50 61,15 36,6'),
    (50, '6,14 24,8; 24,6 24,89'),
    (71, '7,16 15,7 31,6 46,16 45,39 27,65 10,88; 7,88 53,88'),
    (68, '5,16 13,6 32,6 44,18 36,38 27,47; 34,48 44,59 47,75 32,98 7,104'),
    (78, '45,6 9,60; 6,72 62,72; 44,7 47,104'),
    (70, '51,7 18,8; 15,8 14,25; 14,38 36,45 48,61 46,85 32,99 14,104'),
    (85, '64,-4 39,-6 21,11 15,33 15,66 24,85 38,92 55,86 65,65 61,42 48,34 33,35'),
    (66, '8,9 50,9; 52,7 26,69 10,102'),
    (85, '30,-7 16,5 16,20 30,34 53,51 61,70 53,86 31,92 14,81 14,59 20,50 37,34 54,20 54,-2 30,-7'),
    (91, '56,64 27,63 16,53 14,25 26,9 42,6 56,15 64,36 63,66 47,99 23,103 15,102')))
THAI = Face(6.1, 9.6, (21, 18), (
    (106, '46,8 24,14 14,33 11,51 14,71 27,93 54,97 71,93 84,76 87,48 86,36 73,13 46,8'),
    (51, '10,8 28,9; 28,4 28,98'),
    (85, '13,10 40,7 57,14 62,31 56,49 14,90; 11,98 66,98'),
    (85, '13,9 48,9 61,20 60,37 47,49 25,50; 44,48 60,60 66,76 57,92 39,98 9,95'),
    (89, '57,8 8,69; 8,76 75,76; 64,7 62,99'),
    (85, '59,8 18,8; 13,8 11,47; 16,47 50,47 61,56 65,70 59,89 37,98 9,95'),
    (93, '66,9 40,8 20,17 12,35 11,53 17,89 46,98 66,91 75,71 66,46 40,42 14,49'),
    (76, '8,8 63,8; 63,13 25,99'),
    (98, '49,8 17,15 13,38 21,50 40,55 60,52 71,38 70,20 49,8; 41,55 20,56 8,77 20,96 50,98 69,93 76,75 64,57 41,55'),
    (93, '75,52 44,59 21,56 11,38 19,14 45,8 64,13 74,29 74,67 68,86 51,96 21,97')))


class Number(NamedTuple):
    value: int
    sure: bool              # every digit is clear, and so is where the number ends
    like: float             # of its digits on average, 1 = the same


class Shapes(NamedTuple):
    """All digits at the size they have in one window, each at every part of a px, as rows of flat pictures."""
    size: tuple             # h, w of a picture
    corner: tuple           # x, y of the digit's corner in it, without the part of a px
    weight: np.ndarray      # which px matter: strokes and outline
    ink: np.ndarray         # strokes times weight, the mean taken off
    mean: np.ndarray        # how much of what matters is stroke
    total: np.ndarray       # sum of the weights
    spread: np.ndarray      # contrast of the strokes against the outline


def _line(points):
    """The px of one stroke on the fine canvas: a smooth line through all points, a straight one when there are two."""
    p = np.array([q.split(',') for q in points.split()], np.float32)
    if len(p) > 2:
        before, after = (p[-2], p[1]) if (p[0] == p[-1]).all() else (2 * p[0] - p[1], 2 * p[-1] - p[-2])           # a line that ends where it began goes on
        a, b, c, d = (np.vstack([before, p, after])[i:len(p) + i - 1, None] for i in range(4))
        t = np.linspace(0, 1, 9, dtype=np.float32)[:, None]
        p = (.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3)).reshape(-1, 2)
    return np.rint(p + ROOM[:2]).astype(np.int32)


@functools.lru_cache(8)
def shapes(thai, high):
    """The Shapes for a window `high` px high."""
    face, step = THAI if thai else ENGLISH, FINE * HIGH / high          # step: one px of the screen on the fine canvas
    pen, rim = (cv2.getStructuringElement(cv2.MORPH_ELLIPSE, s) for s in (face.pen, (2 * round(OUTLINE * step) + 1,) * 2))
    corner = [int(v / step) for v in ROOM[:2]]
    ink, near = [], []
    for _, strokes in face.digits:
        im = np.zeros(ROOM[:1:-1], np.uint8)
        cv2.polylines(im, [_line(s) for s in strokes.split(';')], False, 1)
        im = cv2.dilate(im, pen)
        for out, a in (ink, im), (near, cv2.dilate(im, rim)):
            total = cv2.integral(a)
            for j in range(PARTS):
                for i in range(PARTS):          # the mean of all fine px within each px, the digit moved by parts of a px
                    xs, ys = (np.rint(v + (np.arange(int(n / step) + 2) - c - k / PARTS) * step).clip(0, n).astype(int) for v, n, c, k in zip(ROOM[:2], ROOM[2:], corner, (i, j)))
                    out.append(np.diff(np.diff(total[np.ix_(ys, xs)], axis=0), axis=1) / step ** 2)
    ink, near = np.stack(ink).astype(np.float32), np.minimum(np.stack(near), 1).astype(np.float32)
    ys, xs = (np.flatnonzero((near > .02).any(a)) for a in ((0, 2), (0, 1)))            # no larger than needed
    ink, near = (a[:, ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1] for a in (ink, near))
    size, n = ink.shape[1:], len(ink)
    ink, near = ink.reshape(n, -1), near.reshape(n, -1)
    total = near.sum(1, keepdims=True)
    mean = (near * ink).sum(1, keepdims=True) / total
    return Shapes(size, (corner[0] - xs[0], corner[1] - ys[0]), near, near * (ink - mean), mean, total, (near * (ink - mean) ** 2).sum(1, keepdims=True))


def _maps(g, s):
    """For every digit, with its corner at every PARTS-th of a px of the grey picture g from s.corner on: how alike it is, and how bright its strokes are. Two arrays [digit, y, x]."""
    v = np.lib.stride_tricks.sliding_window_view(g, s.size)
    ny, nx = v.shape[:2]
    v = v.reshape(ny * nx, -1)
    m, c = s.weight @ v.T, s.ink @ v.T          # shapes on the left: the other way round is 100 times slower in OpenBLAS
    var = s.weight @ (v * v).T - m * m / s.total
    like = np.where(var > FLAT * s.total, c / np.sqrt(np.maximum(var, 1) * s.spread), 0)
    bright = np.minimum(m / s.total + c / s.spread * (1 - s.mean), 255)
    return (a.reshape(10, PARTS, PARTS, ny, nx).transpose(0, 3, 1, 4, 2).reshape(10, ny * PARTS, nx * PARTS) for a in (like, bright))


def number(img, x, y, light=1., thai=False):
    """The Number on an item whose picture has its corner at x, y (px of img), None when there is none to be seen. `light`: how bright the item is, see ritual.Hit."""
    face, u = THAI if thai else ENGLISH, len(img) / HIGH
    s = shapes(thai, len(img))
    (h, w), (cx, cy) = s.size, s.corner
    x, y, away = x + face.x * u, y + face.y * u, AWAY * max(1, u)
    a, b = int(x - away) - cx - 1, int(y - away) - cy - 1
    g = np.zeros((int(2 * away) + h + 3, int((CELL - face.x) * u) + cx + w), np.float32)
    p = img[max(0, b):max(0, b + g.shape[0]), max(0, a):max(0, a + g.shape[1])].min(2)
    g[max(0, -b):max(0, -b) + p.shape[0], max(0, -a):max(0, -a) + p.shape[1]] = p
    like, bright = _maps(g, s)
    x, y, away = (x - a - cx) * PARTS, (y - b - cy) * PARTS, away * PARTS
    rows = range(max(0, round(y - away)), min(like.shape[1], round(y + away) + 1))
    good, white, found = max((_run(like[:, r], bright[:, r], x, away, face, u) for r in rows), key=lambda f: f[0])
    return found if good and LIGHT[0] < light * 255 / white < LIGHT[1] else None


def _run(like, bright, x, away, face, u):
    """(how good, how bright, Number) of the digits side by side in one row of the maps, the first near x. How good: 0 when there is none."""
    text, top, white, likes, sure = '', 0., 0., 0., True            # x, away: in parts of a px
    while len(text) < 6:
        lo, hi = max(0, round(x - away)), min(like.shape[1], round(x + away) + 1)
        if lo >= hi:            # beyond the cell
            break
        here = like[:, lo:hi].max(1)
        d, second = np.argsort(-here)[:2]
        i, l = lo + int(like[d, lo:hi].argmax()), float(here[d])
        b = float(bright[d, i])
        if text:
            kin = l / max(top, l) * min(1, b / max(white, b))
            sure = sure and (kin >= MORE or kin < NONE and l < CLEAR)
        if kin < MORE if text else l < ALIKE:
            break
        text, top, white, likes = text + str(d), max(top, l), max(white, b), likes + l
        sure = sure and l >= (FURTHER if text[1:] else ALIKE) and l - float(here[second]) >= LEAD
        x, away = i + face.digits[d][0] / FINE * u * PARTS, APART * max(1, u) * PARTS
    if not text or text[0] == '0':          # no number begins with a 0
        return 0., 0., None
    return likes - .5 * len(text), white, Number(int(text), sure, likes / len(text))


def read(img, spots, lights, thai=False):
    """([Number or None] for the items whose pictures have their corners at `spots`, is it the typeface of the Thai game?), or None when it is neither of the two. `thai`: which one to try first."""
    for face in thai, not thai:
        out = [number(img, x, y, l, face) for (x, y), l in zip(spots, lights)]
        likes = [n.like for n in out if n]
        if likes and 2 * len(likes) >= len(out) and sum(likes) >= KNOWN * len(likes):
            return out, face
    return None
