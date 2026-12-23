"""What lies in the open stash tab, in the inventory and in the pouch beside it.

Their cells are as large as those of the Favours window, and every item lies on the same dark blue ground, so ritual.Reader does the
recognising.  Here is only told where the cells are:
    inventory, pouch    always in the same place, counted from the right edge of the window. Their lines tell whether they are open
    plain tab           12 x 12 cells at the left edge, further down in a folder and at the merchant; 24 x 24 of half the size in a quad tab
    special tab         such as the one for currency: its slots stand on no common grid. But every piece of bare ground touches an edge of
                        its cell, so it gives at most four places where that can be, and the pictures of the items tell which one is right

To find cells by the colour of their ground is an idea of Affixsmith (`findItems` in its src/core/stash/cells.ts, MIT licence, see THIRD_PARTY.md).
"""
from typing import NamedTuple

import cv2
import numpy as np

from .ritual import CELL, COLS, HIGH, POOL, SHIFT, SURE, comb, corner, lines, occupied, sure

# first lines of the grids, in px of a window 1080 px high; x from the right edge of the window
BAG, POUCH = (649.2, 589.2, COLS, 5), (889.6, 587.8, 4, 5)
TAB_X, TAB_Y = 16.5, (90, 190)      # of a plain tab: from the left edge; from where to where its top may be
OPEN, WEAKEST = 2.5, 1.5            # how much the lines of an open grid stand out on average, and the weakest but two of a plain tab. Real ones have 3.6 and more
QUAD = .8                           # a quad tab has a line in the middle of every cell of a plain one, too, about as strong as the others
SPECIAL = 0, 135, 660, 834          # where the slots of a special tab are: x, y, x, y. In a folder they may be 34 px further down
SIDE = .91                          # of a cell is ground, the rest its frame
RIM = .5                            # of the rim of a cell is bare ground when the item in it leaves its corners free, as most do. In the world there are dark blue spots, but no such squares
MOST = 1000                         # places that are looked at in a special tab. The one for currency takes 230 with 38 full slots
GROUP = 32                          # so many of them at a time: where one has a thing in it, no others need to be looked at
DIM = .5                            # darker items are under a tooltip, or not among those the player has asked the game to highlight
APART = 6.                          # look-alikes are told apart by their lower right corner when the best one fits it that much better


class Found(NamedTuple):
    tab: list           # ritual.Offers in the open stash tab
    bag: list           # and in the inventory and the pouch
    special: bool       # is it a special tab? There a pile may be larger than elsewhere
    cells: list         # boxes of all cells with something in them, as far as they are known


def _grid(g, x, y, cols, rows, cell=CELL, near=2.5):
    """(x, y) of the first lines of a grid near a place in a grey picture 1080 px high, or None when there is none. y: (from, to) when its top may be anywhere between."""
    top, below = y if isinstance(y, tuple) else (y - near, y + near)
    v = lines(g[round(below):round(top + rows * cell)])
    x, _, mean = max(((x, *comb(v, x, cols, cell)) for x in np.arange(x - near, x + near + .1, .5)), key=lambda f: f[2])
    if mean < OPEN:
        return None
    h = lines(g[:, round(x) + 4:round(x + cols * cell) - 4].T)
    y, least, mean = max(((y, *comb(h, y, rows, cell)) for y in np.arange(top, below + .1, .5)), key=lambda f: f[2])
    return (x, y) if mean > OPEN and (rows < COLS or least > WEAKEST) else None


def _plain(g):
    """(x, y, cells across, px of one) of an open plain tab, or None."""
    at = _grid(g, TAB_X, TAB_Y, COLS, COLS)
    if not at:
        return None
    (x, y), half = at, CELL / 2
    v = lines(g[round(y):round(y + COLS * CELL)])
    between, on = (np.mean([v[round(x + n * half) - 1:round(x + n * half) + 2].max() for n in range(first, 2 * COLS, 2)]) for first in (1, 2))
    if between < QUAD * on:
        return x, y, COLS, CELL
    h = lines(g[:, round(x) + 4:round(x + COLS * CELL) - 4].T)          # every second line fits as well: only all of them tell which is the first
    return x, max((y + n * half for n in range(-3, 4)), key=lambda y: comb(h, y, 2 * COLS, half)[1]), 2 * COLS, half


def _told(m, img, hit):
    """Look-alikes are compared without the corner where a deferred item is stamped and grades have their numeral. In a stash nothing is stamped: there it can decide, as with the Reliquary Keys."""
    (x, y), s, n = hit.corner, m.size[0], range(-SHIFT, SHIFT + 1)
    core = img[y:y + s, x:x + s].astype(np.float32)
    fits = sorted((min(float(np.abs(corner(core, j, i) / hit.light - m.big(k).corner).max(2).mean()) for j in n for i in n), k) for k in (hit.k, *hit.others))
    return hit._replace(k=fits[0][1], others=()) if fits[0][0] + APART < fits[1][0] else hit


def _offer(reader, box, part, x, y, size, hit, left, top, k):
    """The Offer for a Hit, or None when it is dimmed or has no price."""
    items = reader.items[size][hit.k]
    if hit.light < DIM or not items:
        return None
    if size == (1, 1) and hit.others and items[0].kind != 'Currency':
        hit = _told(reader.matchers[size], part, hit)
    return reader.offer(box, part, x, y, size, hit, left, top, k) if reader.items[size][hit.k] else None


def _cells(reader, img, x, y, cols, rows, cell=CELL):
    """(Offers, boxes of the cells with something in them) of a grid with its first lines at x, y (px of 1080)."""
    u = img.shape[0] / HIGH             # px of the picture in one of 1080
    left, top = max(0, int((x - 12) * u)), max(0, int((y - 12) * u))
    k = CELL / cell / u
    part = img[top:round((y + rows * cell + 12) * u), left:round((x + cols * cell + 12) * u)]
    if k != 1:
        part = cv2.resize(part, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    s, x0, y0 = round(CELL), (x * u - left) * k, (y * u - top) * k
    at = {(c, r): (x0 + c * CELL, y0 + r * CELL) for r in range(rows) for c in range(cols)}
    full = {p for p, (px, py) in at.items() if occupied(part[round(py) + 6:round(py) + s - 6, round(px) + 6:round(px) + s - 6].astype(np.float32))}

    def box(c, r, w=1, h=1):
        return (x + c * cell) * u, (y + r * cell) * u, w * cell * u, h * cell * u
    offers = [_offer(reader, box(*p, *size), part, *at[p], size, hit, left, top, k) for p, size, hit in reader.search(part, at, full, {}, quick=True) if size != (1, 1) or reader.matchers[size].alone(part, hit)]
    return [o for o in offers if o], [box(*p) for p in sorted(full)]


def _ground(img):
    """Which px are bare ground behind an item?"""
    b, m = img[..., 0].astype(np.int16), np.maximum(img[..., 1], img[..., 2])
    return ((b >= 18) & (b <= 60) & (m <= 14) & (b - m >= 14)).astype(np.uint8)


def _slots(reader, img, others):
    """The same for a special tab. others: boxes of cells that do not belong to it, for in a narrow window the pouch comes near."""
    u = img.shape[0] / HIGH
    big = img if u == 1 else cv2.resize(img[:round(890 * u), :round(720 * u)], None, fx=1 / u, fy=1 / u, interpolation=cv2.INTER_AREA if u > 1 else cv2.INTER_CUBIC)
    m, (left, top, right, bottom), side = reader.matchers[1, 1], SPECIAL, SIDE * CELL
    bare = _ground(img[round(top * u):round(bottom * u), left:round(right * u)])
    for x, y, w, h in others:
        bare[max(0, round(y - top * u)):max(0, round(y + h - top * u)), round(x):round(x + w)] = 0
    _, _, pieces, _ = cv2.connectedComponentsWithStats(bare, connectivity=4)
    whole, parts = [], []
    for (a, b, c, d, _), (x, y, w, h, n) in zip(pieces[1:], pieces[1:] / (u, u, u, u, u * u)):
        if n >= .006 * side ** 2 and max(w, h) < 1.15 * side:
            xs, ys = ({v + size / 2} if size > .85 * side else {v + side / 2, v + size - side / 2} for v, size in ((x, w), (y, h)))
            p = bare[b:b + d, a:a + c]
            rim = len(xs) == len(ys) == 1 and np.mean([p[1].mean(), p[-2].mean(), p[:, 1].mean(), p[:, -2].mean()]) > RIM
            (whole if rim else parts).extend((n, cx, cy + round(top * u) / u) for cx in xs for cy in ys)
    hits, tried, known = [], [], []
    for places in whole, sorted(parts, reverse=True):
        places = iter(places)
        while len(tried) < MOST:
            new = []
            for _, x, y in places:
                if not any(abs(x - a) < 3 and abs(y - b) < 3 for a, b in (*tried, *new)) and not any(hit.score >= SURE and abs(x - a) < CELL / 2 and abs(y - b) < CELL / 2 for a, b, hit in hits):
                    new.append((x, y))
                    if len(new) == min(GROUP, MOST - len(tried)):
                        break
            if not new:
                break
            tried += new
            hits += [(x, y, hit) for (x, y), hit in zip(new, POOL.map(lambda p: m.match(big, p[0] - CELL / 2, p[1] - CELL / 2), new)) if sure(hit)]
        if not hits:            # there is no such tab
            break
    for x, y, hit in sorted(hits, key=lambda f: -f[2].score):
        if all(abs(x - a) > .75 * CELL or abs(y - b) > .75 * CELL for a, b, _ in known):
            known.append((x, y, hit))
    strange = [(x, y) for _, x, y in whole if known and all(abs(x - a) > CELL / 2 or abs(y - b) > CELL / 2 for a, b, _ in known)]          # something without a known picture
    boxes = [((x - CELL / 2) * u, (y - CELL / 2) * u, CELL * u, CELL * u) for x, y in [(x, y) for x, y, _ in known] + strange]
    offers = [_offer(reader, box, big, x - CELL / 2, y - CELL / 2, (1, 1), hit, 0, 0, 1 / u) for box, (x, y, hit) in zip(boxes, known)]
    return [o for o in offers if o], boxes


KEPT = 'stash', 'ritual', 'runeshape'       # windows whose prices outlast a click


def after(look, x, y, size, ctrl=False, wheel=False):
    """The tags of a Look that are still right after a click at x, y in the game's window, or a turn of its wheel there. When in doubt they go.
    ctrl: that sends an item to the other side, perhaps onto a stack that has a price.
    What a click means to prices on a stash comes from Affixsmith (src/core/stash/taken.ts, MIT licence, see THIRD_PARTY.md)."""
    (w, h), sides = size, {t.side for t in look.tags}
    things = *look.cells, *(t.box for t in look.tags if t.place in ('cell', 'row')), *(look.text if look.kind == 'ritual' else ())          # not those on the ground: to pick one up the player walks

    def on(box):
        return box[0] <= x < box[0] + box[2] and box[1] <= y < box[1] + box[3]
    pouch = any(w - .84 * h < b[0] < w - .66 * h and b[1] > .5 * h for b in look.cells)
    if x >= w - (.84 if pouch else .62) * h and .5 * h < y < .83 * h and sides & {'tab', 'bag'}:         # the inventory is open whenever a stash is
        side = 'bag'
    else:
        side = 'tab' if x < .62 * h and y > .08 * h and 'tab' in sides else ''         # higher up is the button that closes it
    if wheel:               # it turns the pages of a stash, with Ctrl from anywhere, and scrolls a list. What else there is does not move with it
        gone = {'tab'} if ctrl or side == 'tab' else set()
        gone.add('')
    elif any(map(on, things)):          # this one was picked up
        gone = sides - {side} if ctrl else set()
    else:
        gone = {side} if side else sides
    return [t for t in look.tags if t.side not in gone and (wheel or not on(t.box))]


def read(reader, img, tab=True):
    """What is Found in a picture of the game. reader: a ritual.Reader; tab: False when another window is open where the stash would be."""
    u = img.shape[0] / HIGH
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = (g if u == 1 else cv2.resize(g, None, fx=1 / u, fy=1 / u, interpolation=cv2.INTER_AREA if u > 1 else cv2.INTER_LINEAR)).astype(np.float32)
    bag, cells = [], []
    for x, y, cols, rows in BAG, POUCH:
        at = _grid(g, g.shape[1] - x, y, cols, rows)
        if not at:
            break               # no pouch without an inventory
        some, full = _cells(reader, img, *at, cols, rows)
        bag, cells = bag + some, cells + full
    if not tab:
        return Found([], bag, False, cells)
    plain = _plain(g)
    if plain:
        x, y, n, cell = plain
        tab, full = _cells(reader, img, x, y, n, n, cell)
        if n > COLS:
            # the numbers in a quad tab are too small to be read, and so is whether it is II or III that stands on a Greater or Perfect one
            tab = [o._replace(whole=None, doubt=o.doubt or o.items[0].kind == 'Currency' and o.items[0].name.startswith('Greater ')) for o in tab]
    else:
        tab, full = _slots(reader, img, cells)
    return Found(tab, bag, not plain, cells + full)
