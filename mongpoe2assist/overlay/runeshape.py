"""The Runeshape Combinations page of an Expedition remnant: strips of parchment, rune pictures left, the reward's name right.

The page sits at a fixed place and scales with the height of the game window, so nobody has to draw a frame around it.
It is recognised by its strips, not by its title or brightness: a row is dark text that ends where rows end, on a strip
that is parchment at both of its ends.
"""
from typing import NamedTuple

import cv2
import numpy as np

from ..core.names import COUNT

# all in window heights; x from the left edge of the window
LEFT, RIGHT = .048, .503        # ends of the strips
TEXT = .4985                    # where the text box of every row ends
TOP, BOTTOM = .141, .638        # what the page shows; rows are cut off there while scrolling
EDGE = .552                     # just outside the book: room for price tags
LINE = .012, .034               # height of a text box


class Page(NamedTuple):
    shift: float        # px the page sits right of its usual place (0, or more with a controller)
    rows: list          # text boxes, top to bottom


def _median(img, x0, x1, y0, y1):
    p = img[max(0, round(y0)):max(0, round(y1)) + 1, max(0, round(x0)):max(0, round(x1)) + 1]
    return np.median(p.reshape(-1, 3), 0) if p.size else None


def _parchment(c):
    """Lighter than the book around it, yellowish at most, never bluish: from dim brown up to pure white, as the screen is set."""
    if c is None:
        return False
    b, g, r = c
    return min(b, g, r) > 45 and r + 6 >= g >= b - 6 and r - b < 100


def _on_strip(img, box, shift, h):
    m = box[1] + box[3] / 2
    ends = [_median(img, shift + a * h, shift + b * h, m - .008 * h, m + .008 * h)
            for a, b in ((LEFT + .001, LEFT + .004), (RIGHT - .004, RIGHT - .001))]
    return all(map(_parchment, ends)) and np.abs(ends[0] - ends[1]).max() < 80


def _dark_text(img, box):
    """Dark letters, and hardly anything lighter than their paper: the white ones of the list of quests have dark outlines."""
    x, y, w, bh = (round(v) for v in box)
    p = img[max(0, y):y + bh, max(0, x):x + w]
    if not p.size:
        return False
    dark, paper, light = np.percentile(cv2.cvtColor(p, cv2.COLOR_BGR2GRAY), (3, 50, 97))
    return light - paper < .42 * (paper - dark)     # rows of the page: up to .37 on dark screens, .2 on others; quests: from .47 on


def unread(crop, text, at):
    """Is there more ink in front of the name of a row than the digits and the x that were read? The thin 1 is lost most easily: '11x' becomes '1x'.

    `at`: where each letter stands in the picture `crop`."""
    c = COUNT.match(text)
    if not c:
        return False
    spots = [at[i] for i in range(c.start(1), c.end()) if not text[i].isspace()]
    _, spot, stats, _ = cv2.connectedComponentsWithStats(_ink(crop.min(2)).astype(np.uint8))
    _, top, long, high, _ = stats.T
    edge = ((top == 0) | (top + high == len(crop))) & (long > high)
    letter = (high > .2 * len(crop)) & ~edge            # neither the dark edge of the strip nor a speck
    letter[0] = False           # that is the paper
    ends = np.flatnonzero(np.diff(np.r_[False, letter[spot].any(0), False].astype(np.int8)))
    wide = [b - a for a, b in zip(ends[::2], ends[1::2]) if a < spots[-1]]
    step = (at[-1] - at[c.end()]) / (len(at) - 1 - c.end())
    return len(wide) > len(spots) or len(wide) == len(spots) and wide[-1] > 1.3 * step         # one piece too many, or a digit that touches the x


def _ink(g, x=0):
    """Where is ink in the picture of a row? `x`: from here on it is sure to be paper and letters."""
    return g < (np.median(g[:, x:]) + np.percentile(g[:, x:], 3)) / 2


def whole(img, box):
    """The box with all words of its row, and some room left of them: sometimes only the last words were found, and 'Greater Iron Rune' would be an 'Iron Rune'."""
    x, y, w, h = (max(0, round(v)) for v in box)
    ink = _ink(img[y:y + h, :x + w].min(2), x).any(0)
    gap = max(3, round(.8 * h))         # px: more than there is between two words
    while x and ink[max(0, x - gap):x].any():
        x = max(0, x - gap) + int(np.argmax(ink[max(0, x - gap):x]))
    return x - .3 * h, box[1], box[0] + box[2] - x + .3 * h, box[3]


def find(img, boxes, h=None):
    """The page if it is open, else None. `boxes`: text found in the picture; `h`: height of the game window."""
    h = h or img.shape[0]
    lines = [b for b in boxes if LINE[0] * h < b[3] < LINE[1] * h and b[2] > 1.5 * b[3] and _dark_text(img, b)]
    ends = np.array([b[0] + b[2] for b in lines]) - TEXT * h

    def page(shift, least):
        near = np.abs(ends - shift) < .009 * h
        rows = [b for b, n in zip(lines, near) if n]
        if len(rows) >= least and shift:
            shift = float(np.median(ends[near]))
        good = [b for b in rows if _on_strip(img, b, shift, h)]
        return Page(shift, good) if len(good) >= max(least, len(rows) / 2) else None

    best = page(0., 1)
    if best is None:        # with a controller the page stands further right: then several rows must agree
        best = max((p for p in (page(s, 3) for s in ends if s > .009 * h) if p), key=lambda p: len(p.rows), default=None)
    if best is None:
        return None
    rows = sorted(best.rows, key=lambda b: b[1])
    if not best.shift:
        rows = [b for b in rows if b[1] > (TOP - .004) * h and b[1] + b[3] < (BOTTOM + .008) * h]
    return Page(best.shift, rows) if rows else None
