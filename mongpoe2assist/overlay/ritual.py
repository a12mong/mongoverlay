"""The Favours window of a Ritual: which items are on offer, recognised by their pictures.

How two pictures are compared (`Matcher` and the functions above it) comes from priceoverlay by drydream, MIT licence,
see THIRD_PARTY.md. Changed here: everything runs on a picture scaled to a window 1080 px high, big copies of the icons
are made only for the few that come close (a tenth of the memory), items that share a picture are kept together, and the
window is recognised by the lines of its grid.
"""
import functools
import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple

import cv2
import numpy as np

from ..core import icons

HIGH = 1080                                 # all sizes below are px in a window this high
GRID_X, GRID_Y, CELL = 306.4, 266.7, 52.6
COLS, ROWS = 12, 10

SHIFT = 3                                   # px searched around each item
MIN_SCORE, SURE, TIE = .70, .82, -.04       # below SURE an item must also beat the runner-up by more than TIE
POOR = .79                                  # below this it may be an item without a known picture that looks like this one
EVEN = .75, 1.4                             # an item is about as bright against its icon as its number against white, else a tooltip hides a part
BARE = 62                                   # how far the art may be off where the numeral of a grade would be, else something lies over it
GROW = 3                                    # px around the written number that are left out with it: its dark outline, at every shift
FAR, LONG = .97, .49                        # of a cell: where a number of four digits may end, and one of three ends at least
GAP = 5                                     # px between two digits, at most
WHOLE = .95                                 # so much like its icon that no long number can have led astray
CLOSE = .15                                 # candidates this near the best shape score are ranked again by colour
THAI = .087                                 # the Thai client writes the numbers this much of a cell lower than the English one, and wider
SAME = 4                                    # how much brighter or darker a spot of a cell may be and still be the same: two essences differ by only 15
EDGE = .5                                   # no part of an item is that much darker than another one, unless the edge of a tooltip runs through it: real ones have .57 and more, those .25
FEW, STRANGE = 40, .3                       # px of bare ground that tell something, and the part of them that may have another colour. Real items have up to .14, a socket on an armour that looked like a rune .49
GREY = .30                                  # how far colours must follow the icon: deferred items are drawn without colour
BLUE = np.array([29, 4, 4], np.float32)     # cell background (BGR) behind an item
TIERS = {0: '', 2: 'Greater ', 3: 'Perfect '}       # same picture, told apart by the numeral in the corner
PILES = {'Currency': 40, 'Essences': 10, 'Runes': 10, 'SoulCores': 10, 'Idols': 10, 'Ritual': 10, 'Abyss': 20,
         'Delirium': 10, 'Breach': 20, 'Expedition': 20, 'Verisium': 20, 'Forgemarks': 20}          # largest stack in an inventory, by the list an item comes from
LARGE = {'Verisium': 1000, 'Exceptional Verisium': 50, 'Breach Splinter': 300, 'Simulacrum Splinter': 300, 'Call of the Shadows': 5}
PILED = 'Breachstone', 'Cryptic Key'        # single ones, too, but a special stash tab has a slot where they pile up
POOL = ThreadPoolExecutor(2)                # cells are compared by two threads: a full stash tab is done in two thirds of the time. More are no faster, and take time from the game
SINGLE = re.compile('Gaze$|Thesis$|Ore$|Key$|Reliquary Key:|^Carved |^Emergent |^Breachstone$')         # the few in these lists that do not stack


def blank(a, cell):
    """Zero the parts that are not the item: frame, stack count, and the stamp on deferred items."""
    e = max(1, round(cell * .11))
    a[:e] = a[-e:] = 0
    a[:, :e] = a[:, -e:] = 0
    a[:int(cell * .36), :int(cell * .30)] = 0
    a[-round(cell * .42):, -round(cell * .42):] = 0
    return a


def plain(px):
    """Red (cannot equip) and green (under the mouse) backgrounds changed to the normal blue."""
    b, g, r = px[..., 0], px[..., 1], px[..., 2]
    tint = ((r > 25) & (r < 62) & (b < 16) & (g < 16)) | ((g > 25) & (g < 75) & (b < 22) & (r < 22))
    if tint.mean() > .12:
        px = px.copy()
        px[tint] = BLUE
    return px


def written(pad, far=.75):
    """The pixels of a cell where the game may have written how many pieces there are, for all shifts. far: how far to the right the number may go."""
    return cv2.dilate(_white(pad, far), np.ones((2 * GROW + 1, 2 * GROW + 1), np.uint8))[SHIFT:-SHIFT, SHIFT:-SHIFT].ravel() > 0


def painted(pad, least):
    """A cell with the number painted over, None when there is none that goes at least this far to the right."""
    out = _white(pad, FAR)
    on = np.flatnonzero(out.any(0))         # columns with ink; the number goes on up to the first gap
    if not len(on) or on[np.append(np.diff(on) > GAP, True).argmax()] < SHIFT + least * (len(pad) - 2 * SHIFT):
        return None
    return cv2.inpaint(pad.astype(np.uint8), cv2.dilate(out, np.ones((5, 5), np.uint8)), 3, cv2.INPAINT_TELEA).astype(np.float32)


def _white(pad, far):
    """1 where the pixels at the upper left of a cell are as white as a number."""
    s = len(pad) - 2 * SHIFT
    part = slice(SHIFT + int(.07 * s), SHIFT + int(.46 * s)), slice(SHIFT + int(.07 * s), SHIFT + int(far * s))
    p = pad[part]
    low = p.min(2)
    top = white(low)
    out = np.zeros(pad.shape[:2], np.uint8)
    out[part] = (low > .7 * top) & (p.max(2) - low < .25 * top)
    return out


def occupied(core):
    """Empty cells are flat near-black; a cell of an item has art or a coloured background."""
    med = np.median(core.reshape(-1, 3), 0)
    return core.std() > 10 or med.max() - med.min() > 10


def prepare(icon, size, cells):
    """Icon over the cell background at `size` (w, h) px, plus weights, see blank()."""
    w, h = cells
    ih, iw = icon.shape[:2]
    if iw * h != ih * w:        # art smaller than the item: the game centres it at normal scale, 47 px a cell
        full = np.zeros((max(h * 47, ih), max(w * 47, iw), 4), np.uint8)
        y, x = (full.shape[0] - ih) // 2, (full.shape[1] - iw) // 2
        full[y:y + ih, x:x + iw] = icon
        icon = full
    im = cv2.resize(icon, size, interpolation=cv2.INTER_AREA if size[0] < icon.shape[1] else cv2.INTER_CUBIC).astype(np.float32)
    a = np.clip(im[..., 3:] / 255, 0, 1)
    wt = blank(.25 + a, size[0] / w)
    rgb = im[..., :3] * a + BLUE * (1 - a)
    wt = np.repeat(wt, 3, 2)
    wt /= wt.sum()
    t = rgb - (wt * rgb).sum()
    return t / np.sqrt((wt * t * t).sum()), wt, rgb


def colour(bgr):
    """Colour without brightness."""
    return cv2.cvtColor(np.clip(bgr, 0, 255).astype(np.float32) / 255, cv2.COLOR_BGR2Lab)[..., 1:]


def blur(lab, cells):
    return cv2.resize(lab, (16 * cells[0], 16 * cells[1]), interpolation=cv2.INTER_AREA)


def chroma(bgr, cells):
    """Omens of one shape differ only in the hue of their sparks."""
    lab = blur(colour(bgr), cells)
    return blank(lab - np.median(lab, (0, 1)), 16).ravel()


def cos(a, b):
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-6))


def most(item, special=False):
    """How many pieces of an item fit into one cell of an inventory, or into its slot in a special stash tab. On all that can be more than one the game writes how many there are, even on a single one."""
    if special and (item.kind in PILES or item.kind == 'Fragments') and (item.name in PILED or not SINGLE.search(item.name)):
        return 50_000
    return LARGE.get(item.name) or (1 if SINGLE.search(item.name) else PILES.get(item.kind, 1))


def white(low):
    """How bright the number at the top left of a cell is; `low`: that part, darkest colour of each pixel. A tooltip over the cell dims it to a third."""
    return float(np.partition(low.ravel(), -4)[-4])


def numeral(core):
    """How many strokes there are of the II / III drawn at the bottom right of Greater / Perfect currency; other numbers than these and 0: not clear."""
    s = core.shape[0]
    band = core[int(s * .70):int(s * .80), int(s * .55):int(s * .97)].min(2).mean(0)
    on = band > .6 * white(core[2:int(s * .36), 2:int(s * .6)].min(2))
    return int((on[1:] & ~on[:-1]).sum() + on[0])


def corner(core, j=0, i=0):
    """The part of a cell where the numeral is drawn, j px lower and i px more to the right."""
    s = len(core)
    return core[int(s * .66) + j:int(s * .86) + j, int(s * .52) + i:int(s * .95) + i]


def bare(core, hit, big):
    """Is there nothing but the art of the item where the numeral would be? The game stamps deferred items there."""
    n = range(-SHIFT, SHIFT + 1)
    return min(float(np.abs(corner(core, j, i) / hit.light - big.corner).max(2).mean()) for j in n for i in n) < BARE


class Big(NamedTuple):
    """One icon at the size it has in the window."""
    weight: np.ndarray
    template: np.ndarray
    hue: np.ndarray
    where: np.ndarray           # which of 16x16 spots a cell are art
    tint: np.ndarray            # their colours around the mean
    strength: float             # its contrast
    corner: np.ndarray          # the part where the numeral of a grade is drawn
    level: np.ndarray           # brightest colour of each px, on the ground of a cell
    empty: np.ndarray           # where there is nothing of the picture, apart from the places for number and numeral


class Hit(NamedTuple):
    """The picture most like what is in a cell."""
    k: int                      # its number
    score: float                # 1 = the same
    gap: float                  # of the runner-up to it, below 0
    others: tuple               # the numbers of those that fit about as well
    light: float                # contrast against that of the icon: about 1, a third of it under a tooltip
    corner: tuple = (0, 0)      # x, y where the picture was found


class Matcher:
    """Pictures of items of one size in cells."""

    def __init__(self, pictures, cells):
        """pictures: BGRA arrays."""
        w, h = self.cells = cells
        self.pictures = pictures
        self.size = round(CELL * w), round(CELL * h)
        n = 24 if w * h == 1 else 12        # px a cell in the shortlist copies
        self.small = n * w, n * h
        flat = [prepare(p, self.small, cells) for p in pictures]
        self.weights = np.stack([f[1].ravel() for f in flat])
        self.templates = self.weights * np.stack([f[0].ravel() for f in flat])
        self.big = functools.lru_cache(400 if w * h == 1 else 200)(self._big)          # a full stash tab asks for 400 of them

    def _big(self, k):
        w, h = self.cells
        t, wt, rgb = prepare(self.pictures[k], self.size, self.cells)
        a = cv2.resize(wt[..., 0], (16 * w, 16 * h), interpolation=cv2.INTER_AREA)
        where = a > .9 * a.max()
        c = blur(colour(rgb), self.cells)[where]
        return Big(wt.ravel(), t.ravel(), chroma(rgb, self.cells), where, c - c.mean(0), float(np.sqrt((wt * (rgb - (wt * rgb).sum()) ** 2).sum())), corner(rgb), rgb.max(2),
                   (np.abs(rgb - BLUE).max(2) < 1.5) & (blank(np.ones(rgb.shape[:2], np.float32), self.size[0] / w) > 0))

    def match(self, img, x, y, keep=16):
        """The best Hit for an item whose top-left is at x, y in img, or None."""
        sx, sy = self.size
        x, y = round(x), round(y)
        if x < SHIFT or y < SHIFT:
            return None
        pad = img[y - SHIFT:y + sy + SHIFT, x - SHIFT:x + sx + SHIFT].astype(np.float32)
        if pad.shape[:2] != (sy + 2 * SHIFT, sx + 2 * SHIFT) or not occupied(pad[8:-8, 8:-8]):
            return None
        pad = plain(pad)
        # crop at every shift, so all candidates are one matrix product
        n = 2 * SHIFT + 1
        crops = np.stack([pad[j:j + sy, i:i + sx].ravel() for j in range(n) for i in range(n)])
        hit = self._best(pad, pad, crops, x, y, keep)
        if self.cells == (1, 1) and (not hit or hit.score < WHOLE) and (clean := painted(pad, LONG * sure(hit))) is not None:
            first, again = hit, self._best(pad, clean, crops, x, y, keep, FAR)         # a long number hides so much that the right one may not have made the shortlist
            hit, other = sorted((first, again), key=lambda h: -h.score if h else 0)
            if hit and other and hit.score - other.score < -TIE:           # about as good: what either look holds for possible stays so
                hit = hit._replace(others=(*hit.others, *(k for k in (other.k, *other.others) if k != hit.k and k not in hit.others)), gap=max(hit.gap, other.gap if other.k == hit.k else -.01))
        return hit

    def _best(self, pad, clean, crops, x, y, keep, far=.75):
        """The Hit for what is in `pad`, a cell with SHIFT px around it. clean: the same for the shortlist; crops: the cell at every shift."""
        (sx, sy), n = self.size, 2 * SHIFT + 1
        # shortlist: small copies at 9 shifts, or an off-centre item loses to a wrong one here
        d = (0, SHIFT, 2 * SHIFT)
        c = np.stack([cv2.resize(clean[j:j + sy, i:i + sx], self.small, interpolation=cv2.INTER_AREA).ravel() for j in d for i in d])
        # icons on the left: `c @ weights.T` is 100 times slower in OpenBLAS
        m = self.weights @ c.T
        sd = np.sqrt(np.maximum(self.weights @ (c * c).T - m * m, 1e-6))
        rough = (self.templates @ c.T / sd).max(1)
        top = np.argsort(-rough)[:keep]
        top = top[rough[top] > .55]     # right answers: from .65 up, and first in this list
        if not len(top):
            return None
        big = [self.big(int(k)) for k in top]
        fw, t, strength = np.stack([b.weight for b in big]), np.stack([b.template for b in big]), np.array([b.strength for b in big])
        free = 1.
        if self.cells == (1, 1):        # what is written on an item is no part of it, and its white none of its colours
            bare_ = ~written(pad, far)
            free = np.repeat(cv2.resize(bare_.reshape(sy, sx).astype(np.float32), (16, 16), interpolation=cv2.INTER_AREA).ravel() > .5, 2)
            fw *= np.repeat(bare_, 3)
            fw /= fw.sum(1, keepdims=True)
            t -= (fw * t).sum(1, keepdims=True)
            left = np.sqrt((fw * t * t).sum(1, keepdims=True))
            t /= left
            strength = strength * left[:, 0]
        m = fw @ crops.T
        sd = np.sqrt(np.maximum(fw @ (crops * crops).T - m * m, 1e-6))
        score = (fw * t) @ crops.T / sd
        at = score.argmax(1)
        best = score.max()
        near = [(float(score[i, b]) + .5 * cos(chroma(crops[b].reshape(sy, sx, 3), self.cells) * free, big[i].hue * free), int(k), float(score[i, b]), float(score[i, b] * sd[i, b] / strength[i]), int(b))
                for i, (k, b) in enumerate(zip(top, at)) if score[i, b] > best - CLOSE]
        near.sort(reverse=True)
        rank, k, score, light, b = near[0]
        return Hit(k, score, near[1][0] - rank if len(near) > 1 else -1., tuple(o[1] for o in near[1:] if o[0] - rank > TIE), light, (x - SHIFT + b % n, y - SHIFT + b // n))

    def even(self, img, hit):
        """Is an item of one cell equally bright all over, measured against its icon? If not, the edge of a tooltip runs through it, and perhaps through its number."""
        (x, y), s = hit.corner, self.size[0]
        pad = img[y - SHIFT:y + s + SHIFT, x - SHIFT:x + s + SHIFT].astype(np.float32)
        use = blank(np.ones((s, s), np.float32), s) * ~written(pad).reshape(s, s)
        want = self.big(hit.k).level
        there = np.minimum(plain(pad)[SHIFT:-SHIFT, SHIFT:-SHIFT].max(2), 1.25 * want)          # a bright frame over its rim does not count
        for along in 0, 1:
            p, q, n = (cv2.blur((v * use).sum(along)[None], (5, 1))[0] for v in (there, want, np.ones_like(want)))
            light = p[n > 8] / q[n > 8]             # of every column, then of every row
            if light.min() < EDGE * light.max():
                return False
        return True

    def alone(self, img, hit):
        """Is there bare ground wherever the picture of an item of one cell is empty? If not, this is a piece of some larger thing, such as a socket with a rune, that looks like it."""
        (x, y), s = hit.corner, self.size[0]
        pad = plain(img[y - SHIFT:y + s + SHIFT, x - SHIFT:x + s + SHIFT].astype(np.float32))
        ground = pad[SHIFT:-SHIFT, SHIFT:-SHIFT][self.big(hit.k).empty & ~written(pad, FAR).reshape(s, s)]
        return len(ground) < FEW or float(((ground[:, 1:].max(1) > 26) | (ground[:, 0] > 60)).mean()) < STRANGE          # darker is right, too: a tooltip may lie over it

    def grey(self, img, x, y, k):
        """The item at x, y was just deferred or bought: the game draws it without colour, so look-alikes cannot be told apart."""
        x, y, (w, h) = round(x), round(y), self.size
        want, where = self.big(k).tint, self.big(k).where
        lab = colour(plain(img[y - SHIFT:y + h + SHIFT, x - SHIFT:x + w + SHIFT].astype(np.float32)))
        # best of every shift: small coloured details miss each other when a pixel or two off
        n = range(2 * SHIFT + 1)
        return max(float((blur(lab[j:j + h, i:i + w], self.cells)[where] * want).sum()) for j in n for i in n) / (want * want).sum() < GREY


def sure(hit):
    """A hit worth a label: text or a tooltip over a cell can score well by chance, but then look-alikes tie."""
    return bool(hit) and hit.score >= MIN_SCORE and (hit.score >= SURE or hit.gap < TIE)


class Pile(NamedTuple):
    """The number at the top left of a cell, cut out of the art around it for the text reader."""
    readings: list      # [(digits, picture)], first with everything that may be a digit, then without the last one if that may still be art.
                        # digits: '1' = as thin as a 1, '?' = anything else, '*' = cannot be told; no picture when all are 1
    unsure: bool        # what follows may be one more digit that runs into the art
    right: float        # where the number ends, in cells


def stack(img, box, light=None, down=0.):
    """The Pile of a cell, None when there is no number to be seen. `light`: how bright the item is, see Hit. `down`: 0 or THAI."""
    x, y, w, h = box
    s = h / round(h / (CELL * img.shape[0] / HIGH))        # px of one cell in this picture
    p = img[round(y + (.02 + down) * s):round(y + (.36 + down) * s), round(x + .02 * s):round(x + .97 * s)].astype(np.float32)
    top = white(p.min(2)[:, :round(.78 * s)]) if min(p.shape[:2]) >= 8 else 0
    if top < 60 or light and not EVEN[0] < light * 255 / top < EVEN[1]:
        return None
    p *= 250 / top
    low = p.min(2)
    g = np.clip(3 * (low - 150), 0, 255)
    g[p.max(2) - low > 60] = 0
    n, lab, stats, _ = cv2.connectedComponentsWithStats((g > 90).astype(np.uint8), connectivity=8)
    digits, end, bright, unsure = [], 0, 0, False
    for i in sorted(range(1, n), key=lambda i: stats[i][0]):
        a, b, bw, bh, _ = stats[i]
        if bh < .16 * s or b > .16 * s:
            continue
        level = np.percentile(low[lab == i], 75)
        if bh > .26 * s or bw > (.21 if down else .16) * s or a > end + .16 * s or level < bright - 12:    # no digit any more: these are all of one white
            unsure = a < end + .08 * s
            break
        bright, end = bright or level, a + bw
        digits.append((i, end))
    if not digits:
        return None
    ids = [i for i, _ in digits]
    shape = ''.join(_shape(low, stats, ids, n) for n in range(len(ids)))
    # digits are of different heights, but they begin and end within 2 px of 1080 from each other: what does so is no art
    first, last = ((b, b + bh) for _, b, _, bh, _ in stats[[ids[0], ids[-1]]])
    like = max(abs(p - q) for p, q in zip(first, last)) < .048 * s
    out, k, edge = [], 2 * CELL / s, round(.06 * s)
    if digits[-1][1] > p.shape[1] - 2:          # it goes on beyond the cell
        return Pile([], True, 1.)
    for n in range(len(ids), max(0, len(ids) - (1 if like else 2)), -1):
        if set(shape[:n]) == {'1'}:
            out.append((shape[:n], None))
            break
        mask = cv2.dilate(np.isin(lab, ids[:n]).astype(np.uint8), np.ones((3, 3), np.uint8))
        one = 255 - (g * mask)[:, :digits[n - 1][1] + edge].astype(np.uint8)
        # the text reader misreads very narrow pictures: more room on the right
        out.append((shape[:n], cv2.resize(cv2.copyMakeBorder(one, edge, edge, edge, edge + round(.3 * s), cv2.BORDER_CONSTANT, value=255), None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)))
    return Pile(out, unsure, digits[-1][1] / s + .02)


def _shape(low, stats, ids, n):
    """'1' when the n-th digit is a 1, '?' when it is none, '*' when that cannot be told. Fainter strokes count: it may be the upright of a small 4."""
    a, b, w, h, _ = stats[ids[n]]
    near, l, r = low[b:b + h].max(0) > 120, a, a + w
    first = sum(stats[ids[n - 1]][[0, 2]]) if n else 0
    last = stats[ids[n + 1]][0] if n + 1 < len(ids) else len(near)
    while l > first and near[l - 1]:
        l -= 1
    while r < last and near[r]:
        r += 1
    return '1' if w < .45 * h and r - l < .66 * h else '*' if r - l < .56 * h else '?'


def again(img, box, pile, down=0.):
    """The top left of a cell with everything that is there, for a second reading of its Pile."""
    x, y, w, h = box
    s = h / round(h / (CELL * img.shape[0] / HIGH))
    p = img[round(y + (.02 + down) * s):round(y + (.34 + down) * s), round(x + .03 * s):round(x + max(.75, pile.right + .06) * s)].min(2)
    return 255 - cv2.resize(p, None, fx=72 / len(p), fy=72 / len(p), interpolation=cv2.INTER_CUBIC)


def lines(g):
    """How much every column of a grey picture stands out as a thin line against what is 3 px beside it."""
    v = np.minimum(g[:, 3:-3] - g[:, :-6], g[:, 3:-3] - g[:, 6:])
    return np.pad(np.clip(v, -4, 12).mean(0), 3)


def comb(v, start, n, cell=CELL):
    """(weakest but two, mean) of n + 1 lines one cell apart, the first at `start`."""
    i = np.round(start + np.arange(n + 1) * cell).astype(int)
    if i[0] < 1 or i[-1] + 1 >= len(v):
        return -9., -9.
    at = np.maximum(np.maximum(v[i - 1], v[i]), v[i + 1])
    return float(np.partition(at, 2)[2]), float(at.mean())


def _grid(g, xs):
    """Left edge of a grid of COLS x ROWS cells with its top line at GRID_Y, for the first line at one of `xs`, or None."""
    v = lines(g[round(GRID_Y):round(GRID_Y + ROWS * CELL)])
    fits = [(x, *comb(v, x, COLS)) for x in xs]
    if not fits:
        return None
    x, least, mean = max(fits, key=lambda f: f[2])
    if least < 1 or mean < 4:
        return None
    # shops and stash tabs have the same cells, but their lines lie elsewhere or go on below the tenth row
    h = lines(g[:, round(x) + 4:round(x + COLS * CELL) - 4].T)
    y, low, high = max(((y, *comb(h, y, ROWS)) for y in np.arange(GRID_Y - 12, GRID_Y + 12.5, .5)), key=lambda f: f[2])
    if low < 1.5 or high < 4 or abs(y - GRID_Y) > 3:
        return None
    below = round(GRID_Y + (ROWS + 1) * CELL)
    if h[below - 3:below + 4].max() > .5 * high:
        return None
    same = [f[0] for f in fits if f[2] > .97 * mean and abs(f[0] - x) < 4]
    return same[len(same) // 2]


class Offer(NamedTuple):
    box: tuple          # x, y, w, h in the picture given to read()
    items: list         # what it can be, dearest first: more than one when they share a picture
    doubt: bool         # it may be something else, of a very different price
    light: float        # see Hit
    corner: tuple       # x, y of the item's own picture in the same picture
    whole: bool = True  # False: a tooltip covers a part of it; None: its number is too small to be read


class Reader:
    """Reads the window again and again, but looks only at cells whose pixels changed."""

    def __init__(self, book):
        groups = {}         # (cells, picture) -> items
        self.lost = set()   # kinds of items some of whose pictures are missing: those would be taken for others of their kind
        for i in (*book.items, *book.strangers):
            im = icons.load(i.icon)
            if im is None:
                self.lost.add(i.kind)
                continue
            size = icons.cells(i.icon)
            if size == (1, 1) and im.shape[0] > 150:        # currency of several cells: 106 px a cell
                size = max(1, round(im.shape[1] / 106)), round(im.shape[0] / 106)
            groups.setdefault((size, hashlib.md5(im.tobytes()).digest()), (im, []))[1].append(book.usual.get((i.name, i.picture)))
        self.matchers, self.items = {}, {}
        for size in sorted({k[0] for k in groups}):
            mine = [v for k, v in groups.items() if k[0] == size]
            self.matchers[size] = Matcher([im for im, _ in mine], size)
            self.items[size] = [sorted({i.name: i for i in its if i}.values(), key=lambda i: -i.ex) for _, its in mine]     # none: a stranger
        self.size = None
        self.forget()

    def forget(self):
        self.x, self.cells, self.hits, self.dim, self.shown = None, {}, {}, {}, []

    def find(self, img, everywhere=False):
        """Is the window open? Remembers where its grid is. `everywhere`: also look beside the usual place."""
        if self.size != img.shape:      # what is remembered belongs to a window of another size
            self.size = img.shape
            self.forget()
        k = HIGH / img.shape[0]
        y1 = round((GRID_Y + (ROWS + 1) * CELL + 12) / k)
        g = cv2.cvtColor(img[:y1], cv2.COLOR_BGR2GRAY)
        g = g if k == 1 else cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
        g = g.astype(np.float32)
        x = None if _grid(g, np.arange(GRID_X - 3, GRID_X + 3.5, .5)) is None else GRID_X
        if x is None and everywhere:
            x = _grid(g, np.arange(200., g.shape[1] - COLS * CELL - 5))
        if x is None:
            self.forget()
        elif self.x is None or abs(x - self.x) > 1:
            self.forget()
            self.x = x
        return x is not None

    def read(self, img):
        """Offers in the open window, after find()."""
        k = HIGH / img.shape[0]
        x0, y0 = self.x - 12, GRID_Y - 12
        a, b = max(0, round(x0 / k)), round(y0 / k)
        part = img[b:round((GRID_Y + ROWS * CELL + 12) / k), a:round((self.x + COLS * CELL + 12) / k)]
        if k != 1:
            part = cv2.resize(part, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
        s = round(CELL)
        at = {(c, r): (12 + c * CELL, 12 + r * CELL) for r in range(ROWS) for c in range(COLS)}
        changed = set()
        for cell, (x, y) in at.items():
            core = part[round(y):round(y) + s, round(x):round(x) + s]
            now = cv2.resize(core, (12, 12), interpolation=cv2.INTER_AREA).astype(np.int16)
            if cell not in self.cells or np.abs(now - self.cells[cell][0]).max() > SAME:
                self.cells[cell] = now, occupied(core[6:-6, 6:-6].astype(np.float32))
                changed.add(cell)
        if not changed:
            return self.shown
        for known in self.hits, self.dim:
            for place in [p for p in known if not changed.isdisjoint(cover(*p))]:
                del known[place]
        out = []
        for cell, size, hit in self.search(part, at, {c for c, (_, full) in self.cells.items() if full}, self.hits):
            x, y = at[cell]
            if (cell, size) not in self.dim:
                self.dim[cell, size] = self.matchers[size].grey(part, x, y, hit.k)
            if not self.dim[cell, size] and self.items[size][hit.k]:
                out.append(self.offer(((x + x0) / k, (y + y0) / k, size[0] * CELL / k, size[1] * CELL / k), part, x, y, size, hit, a, b, k))
        self.shown = sorted(out, key=lambda o: (o.box[1], o.box[0]))
        return self.shown

    def search(self, part, at, full, hits, quick=False):
        """[(cell, size, Hit)] of the items in a grid, the best first and none over another. at: {(column, row): (x, y) in the picture `part`}; full: cells with something in them;
        hits: what is known already, added to; quick: where an item of one cell is sure, no larger one is looked for."""
        done = set()
        for size, m in self.matchers.items():           # one cell first
            new = [cell for cell in at if (cell, size) not in hits]
            whole = [cell for cell in new if (area := cover(cell, size)) <= full and area.isdisjoint(done)]
            hits.update({(cell, size): None for cell in new})
            hits.update(zip([(cell, size) for cell in whole], POOL.map(lambda cell: m.match(part, *at[cell]), whole)))
            if quick and size == (1, 1):
                done = {cell for cell in at if (h := hits[cell, size]) and h.score >= SURE}
        taken, out = set(), []
        for (cell, size), hit in sorted(((p, h) for p, h in hits.items() if sure(h)), key=lambda p: -p[1].score):
            area = cover(cell, size)
            if taken.isdisjoint(area):
                taken |= area
                out.append((cell, size, hit))
        return out

    def offer(self, box, part, x, y, size, hit, left, top, k):
        """The Offer in this box of the picture, found at x, y of `part`: a piece of it that begins at left, top and is k times as large."""
        s = round(CELL)
        core = part[round(y):round(y) + s, round(x):round(x) + s].astype(np.float32)
        return Offer(box, *self.name(size, hit, core), hit.light, (left + hit.corner[0] / k, top + hit.corner[1] / k), size != (1, 1) or self.matchers[size].even(part, hit))

    def filled(self, img):
        """Boxes of all cells with something in them, after read()."""
        k = img.shape[0] / HIGH
        return [((self.x + c * CELL) * k, (GRID_Y + r * CELL) * k, CELL * k, CELL * k) for (c, r), (_, full) in self.cells.items() if full]

    def name(self, size, hit, core):
        """(items, doubt) of a hit."""
        items, odd = self.items[size][hit.k], False
        if items[0].kind == 'Currency':
            base = min((i.name for i in items), key=len).removeprefix(TIERS[2]).removeprefix(TIERS[3])
            grade = TIERS.get(numeral(core))
            if grade == '' and len(items) > 1 and not bare(core, hit, self.matchers[size].big(hit.k)):
                grade = None
            one = [i for i in items if grade is not None and i.name == grade + base]
            odd = not one and bool(grade or len(items) > 1)         # a grade that has no price, or cannot be made out
            items = one or items
        # look-alikes are worth a mark when nobody sells one of them, or when their prices are far apart
        far = any(not some or not .5 < (some[0].ex + .1) / (items[0].ex + .1) < 2 for some in (self.items[size][k] for k in hit.others))
        return items, odd or far or hit.score < POOR or items[0].kind in self.lost


def cover(cell, size):
    return {(cell[0] + i, cell[1] + j) for i in range(size[0]) for j in range(size[1])}
