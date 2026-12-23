"""Name labels of items lying on the ground.

A label is a line of text in a rectangle that fits it: a straight edge right above and below the text and close to both of
its ends.  That tells labels from titles of tooltips, shows where two labels that touch each other part, and shows when only a piece
of a label was read ('Orb of Augmentation' of 'Perfect Orb of Augmentation').
"""
import re
from typing import NamedTuple

import cv2
import numpy as np

from ..core.names import COUNT, LEAD, holed, key, number, split_step
from ..core.ocr import cut, piece
from . import lootfilter

HEIGHT = .0095, .045        # of a line of text, in window heights: from the smallest font size of a loot filter to the largest
CLEAR = 6                   # step in brightness or colour that counts as an edge
STRONG = 12
CERTAIN = 60                # and one along a whole line of text that can only be the rim of its label
FAR = 9                     # line heights to look for the end of a label when the text seems to be cut off
MARGIN = 1.4                # line heights between the text and the end of its label, at most
UNEVEN = .2                 # label heights by which the margins left and right of the text of a whole label may differ
ALIKE = .12                 # and by which they do as a rule
BORDER = 'lI1|![]()'
UNREAD = .5                 # line heights without ink in front of the first letter: more, and there is something that was not read
CUTS = 5                    # more straight lines than this through one label are not borders but scenery


class Strip(NamedTuple):
    """Where one line of text and the rectangle around it are. All positions in px of the picture."""
    left: int
    right: int
    top: int
    bottom: int
    y: float                # the text itself
    h: float
    ends: tuple             # is there an edge at the left, at the right?
    rims: tuple             # and above, below?
    cuts: tuple             # x of straight lines through the whole height: a neighbour's border, or the light beam of a drop
    wide: tuple             # left and right end if faint ends are only scenery that shines through: the next strong line


class Drop(NamedTuple):
    """An item name read off the ground."""
    box: tuple              # x, y, w, h of the label
    top: float              # y of the letters: two lines of one label may both have the box of the whole label
    match: object           # names.Match
    whole: bool             # nothing of the name can be missing
    title: bool             # not a label but the title of a tooltip: text in the middle of a wide bar
    framed: bool            # both ends of the label were seen
    tight: bool             # and they are where this line ends: it is not a short line of a wide label
    lone: bool              # there is an edge right above and right below: the label has no other line
    more: bool              # another line was seen in it
    ink: tuple              # colour of the text, BGR
    paper: tuple            # colour behind it


class _Found(NamedTuple):
    strip: Strip
    left: int
    right: int
    text: tuple             # x of the first and the last letter, and how far apart letters are
    match: object
    whole: bool
    title: bool
    alone: bool             # nothing else stands in the strip
    beside: bool            # what else stands there is not known

    @property
    def loose(self):
        """In the middle of something wide, without an edge above and below: at most a short line in a label that has two."""
        return self.title and not all(self.strip.rims)


def _far(d):
    """How far apart colours are: the largest of the differences in blue, green and red."""
    d = np.abs(d)
    return np.maximum(np.maximum(d[..., 0], d[..., 1]), d[..., 2])


def _edges(d, axis):
    """The step that three quarters of the pixels along a line reach. d: differences between neighbours."""
    k = d.shape[axis] // 4
    part = np.partition(d, k, axis)
    return part[k] if axis == 0 else part[:, k]


def _nearest(v, least=CLEAR):
    """(index, strength) of the first clear edge, or of the best there is."""
    if not len(v):
        return 0, 0
    top = v.max()
    i = int(np.argmax(v >= max(least, top / 2))) if top >= least else int(np.argmax(v))
    return i, int(v[i])


def _rims(p, m, h):
    """(top, bottom, how clear, how clear) of the label around a text h high whose middle is in row m."""
    row = _edges(_far(np.diff(p, axis=0)), 1)       # row[j]: step between rows j and j + 1
    top, bottom, st, sb = max(0, int(m - .7 * h)), min(p.shape[0], int(m + .7 * h)), 0, 0
    # where it should be, or nearer when the text was taken for higher than it is
    for near, far, least in (.4, 1, CLEAR), (.3, .4, CERTAIN):
        a, b = max(1, int(m - near * h)), int(m + near * h)
        (i, s), (j, t) = _nearest(row[max(0, int(m - far * h)):a][::-1], least), _nearest(row[b:int(m + far * h)], least)
        if s >= least:
            top, st = a - i, s
        if t >= least:
            bottom, sb = b + j + 1, t
    return top, bottom, st, sb


def strip(img, box):
    """The rectangle around a piece of text, or None when it is hardly a piece of text."""
    x, y, w, h = box
    high, wide = img.shape[:2]
    m = y + h / 2
    y0, y1 = max(0, int(m - 1.2 * h)), min(high, int(m + 1.2 * h) + 2)
    x0, x1 = max(0, int(x - FAR * h)), min(wide, int(x + w + FAR * h) + 2)
    p = img[y0:y1, x0:x1].astype(np.int16)
    a, b, m = max(0, x) - x0, min(wide, x + w) - x0, m - y0
    c0, c1 = max(0, int(a + .1 * h)), min(p.shape[1], int(b - .1 * h))
    if c1 - c0 < 6 or p.shape[0] < h:
        return None
    top, bottom, st, sb = _rims(p[:, c0:c1], m, h)
    # straight lines up and down across the whole label: letters never reach from its upper to its lower edge
    d = _far(np.diff(p[top:bottom], axis=1))
    plain, pad = _edges(d, 0), max(2, round(.15 * len(d)))
    col = np.minimum(plain, np.minimum(np.median(d[:pad], 0), np.median(d[-pad:], 0))) if st >= CLEAR and sb >= CLEAR else plain
    near, u, v = int(.9 * h), max(1, int(a + .15 * h)), int(b - .15 * h)
    ends, wide = [], []
    for full, rough in ((col[:u][::-1], plain[:u][::-1]), (col[v:], plain[v:])):
        i, s = _nearest(full[:near])
        if s < CLEAR:
            j, t = _nearest(full[near:], STRONG)
            i, s = (near + j, t) if t >= STRONG else _nearest(rough[:near])
        j, t = _nearest(full[i + 2:i + int(3 * h)], 2 * STRONG)
        ends.append((i, s))
        wide.append(i + 2 + j if CLEAR <= s < 2 * STRONG and t > max(2 * STRONG, 3 * s) else i)
    (l, sl), (r, sr) = ends
    left = u - l if sl >= CLEAR else max(0, int(a - .3 * h))
    right = v + r + 1 if sr >= CLEAR else min(p.shape[1], int(b + .3 * h))
    wide = u - wide[0] if wide[0] > l else left, v + wide[1] + 1 if wide[1] > r else right
    cuts = []
    for i in range(left + int(.6 * h), right - int(.6 * h)):
        if col[i] >= STRONG and col[i] == col[max(0, i - 4):i + 5].max() and (not cuts or i + 1 - cuts[-1] > 4):
            cuts.append(i + 1)
    if min(st, sb) >= CERTAIN and h > 1.1 * (bottom - top):       # scenery above or below the label was taken for a part of the text
        y, h = (top + bottom - .9 * (bottom - top)) / 2 + y0, .9 * (bottom - top)
    return Strip(left + x0, right + x0, top + y0, bottom + y0, y, h, (sl >= CLEAR, sr >= CLEAR), (st >= CLEAR, sb >= CLEAR), tuple(c + x0 for c in cuts),
                 (wide[0] + x0, wide[1] + x0))


def colours(img, box):
    """(text, background) of a label."""
    x, y, w, h = box
    p = img[max(0, y + 2):y + h - 2, max(0, x + 2):x + w - 2].reshape(-1, 3).astype(np.float32)
    if len(p) < 20:
        return (0, 0, 0), (0, 0, 0)
    paper = np.median(p, 0)
    d = np.abs(p - paper).max(1)
    ink = np.median(p[d >= np.partition(d, -max(8, len(p) // 25))[-max(8, len(p) // 25)]], 0)
    return tuple(int(v) for v in ink), tuple(int(v) for v in paper)


def read(img, boxes, ocr, names, h=None, priced=None):
    """[Drop] for every label that names a known item. `boxes`: text found in the picture; `h`: height of the game window;
    `priced`: names worth a second look, all when left out."""
    h = h or img.shape[0]
    texts = [b for b in boxes if HEIGHT[0] * h < b[3] < HEIGHT[1] * h]
    boxes = sorted((_counted(b, texts) for b in texts if b[2] > b[3]), key=lambda b: -b[2])
    strips, own = [], []
    for b in boxes:
        s = strip(img, b)
        if s and not any(_same(s, o) for o in strips):          # one label may have been found in several pieces
            strips.append(s)
            own.append(b)
    found, lined, broken = [], [], []
    for s, b, got in zip(strips, own, _look(img, strips, ocr, names)):
        found += got
        if s.wide != (s.left, s.right) and all(f.match.count == 1 for f in got):
            lined.append(s._replace(left=s.wide[0], right=s.wide[1]))
        if len(got) == 1 and got[0].alone and got[0].match.exact and got[0].whole and not got[0].loose and not names.longer(got[0].match.name):
            continue
        broken.append(b)
        # no name, or perhaps not all of them: read what lies between the lines through the label, too
        if 0 < len(s.cuts) <= CUTS:
            lined += [s._replace(left=a, right=c, ends=(True, True)) for n, a in enumerate((s.left, *s.cuts)) for c in (*s.cuts, s.right)[n:]
                      if (a, c) != (s.left, s.right) and c - a > 1.5 * s.h]
    lined += [s for s in (strip(img, b) for b in _chains(broken)) if s]         # only some words were found: read across the gaps
    for got in _look(img, lined, ocr, names):
        found += got
    out = []
    # the longest name explains most; and a name that has its strip to itself has no border of a neighbour in its number
    for f in sorted(found, key=lambda f: (f.loose, f.beside, -len(key(f.match.name)) - (f.match.count != 1), not f.match.exact, not f.alone)):
        if not any(_overlap(f, o) for o in out):
            out.append(f)
    return [Drop(box, f.strip.y, f.match, f.whole, f.title, all(f.strip.ends), max(f.left - f.strip.left, f.strip.right - f.right) < .5 * f.strip.h, all(f.strip.rims), _more(img, f, box, texts), *colours(img, box))
            for f in _sold(img, _checked(img, out, ocr, names, priced), texts, ocr) for box in [(f.left, f.strip.top, f.right - f.left, f.strip.bottom - f.strip.top)]]


def _more(img, f, box, texts):
    """Is there another line in the same label: text of the same colour right above or below, and no edge between the two?"""
    s, ink = f.strip, colours(img, box)[0]
    return any(.5 * s.h < abs(off) < 2 * s.h and not s.rims[int(off > 0)] and s.left < b[0] + b[2] / 2 < s.right and lootfilter.near(colours(img, [int(v) for v in b])[0], ink)
               for b in texts for off in [b[1] + b[3] / 2 - s.y - s.h / 2])


def _own(img, f):
    """(left, right, margin left, margin right, first, inks) of the paper a name stands on, of the paper its letters leave free, where the first letter ends,
    and the middle of each piece of ink.

    Between two labels that stand side by side there may be a gap, or a border: that would be read as one more digit."""
    y, h, x0 = f.strip.y, f.strip.h, max(0, f.left)
    p = img[max(0, int(y - .7 * h)):int(y + 1.7 * h) + 2, x0:f.right].astype(np.int16)
    m, n = y + h / 2 - max(0, int(y - .7 * h)), p.shape[1]
    a, b = (min(max(int(x - x0), 0), n - 1) for x in f.text[:2])
    ends, free, first, inks, mid = [], [], None, (), (a + b) // 2
    if b - a < 12:
        return f.left, f.right, 0, 0, None, ()
    for turned in (False, True):            # each end is judged by the other half of the text: that half is surely on the label
        q, here = (p[:, ::-1], (n - 1 - mid, n - a)) if turned else (p, (mid, b + 1))
        top, bottom, *_ = _rims(q[:, slice(*here)], m, h)
        pad = max(2, round(.12 * (bottom - top)))
        if bottom - top < 5 + 2 * pad:
            return f.left, f.right, 0, 0, None, ()
        rims = np.concatenate((q[top + 2:top + 2 + pad], q[bottom - 2 - pad:bottom - 2]))       # above and below the letters
        paper = np.median(rims[:, slice(*here)].reshape(-1, 3), 0)
        far = np.median(_far(rims - paper), 0)
        step = np.cumsum(np.where(far > max(20, 3 * np.median(far[slice(*here)])), 1., -1.5)[:here[0]])        # high where all before is mostly not this paper
        line = _edges(_far(np.diff(q[top:bottom, :here[0] + 1], axis=1)), 0) >= STRONG
        end = int(np.argmax(np.where(line, step, 0))) + 1 if (step[line] > 0).any() else 0
        d = _far(q[top + 2 + pad:bottom - 2 - pad, end:here[1]] - paper)
        ink = (d > max(25, .5 * np.percentile(d, 98))).mean(0)
        start, stop = piece(ink > .12)
        ends.append(end)
        free.append(start / (bottom - top))
        if not turned and free[0] >= .04:           # without a margin that may have been the border
            at = np.flatnonzero(np.diff(np.r_[False, ink > 0, False].astype(np.int8)))
            first, inks = stop, tuple((i + j) / 2 for i, j in zip(at[::2], at[1::2]) if ink[i:j].max() > .2)
    return ends[0] + x0, f.right - ends[1], *free, first, inks


def _covered(img, left, right, top, bottom, free):
    """[left, right]: does the edge of the screen or of a window hide more of this label? The frame of a window goes on above and below, and is smooth."""
    n, high = bottom - top, img.shape[0]
    lines, frames = [False, False], [False, False]
    for i, (x, q) in enumerate(((left, img), (img.shape[1] - right, img[:, ::-1]))):       # both ends are looked at as if they were the left one
        y = max(0, top - n)
        p = q[y:bottom + n, max(0, x - 6):x + 6].astype(np.int16)
        if x > .3 * n and top > n / 2 and high - bottom > n / 2:
            d, rough = _far(np.diff(p, axis=1)), np.percentile(_far(np.diff(p, axis=0)), 80, 0)
            step = np.minimum(_edges(d[:top - y], 0), _edges(d[bottom - y:], 0))            # step[c]: between columns c and c + 1
            at = [c for c in range(3, len(step) - 2) if step[c] > 7]
            lines[i], frames[i] = bool(at), any(rough[max(0, c - 2):c + 1].max() < 7 for c in at)
    if all(lines) and abs(free[0] - free[1]) < ALIKE:       # labels of one width above each other
        frames = [False, False]
    return frames[0] or left <= .3 * n, frames[1] or img.shape[1] - right <= .3 * n


def _checked(img, found, ocr, names, priced):
    """A wrong number is a wrong price, and so are a wrong level and a name without its first word: look again at what may be one of them."""
    minded = [priced is None or f.match.step or f.match.name in priced for f in found]
    own = [_own(img, f) if m else (f.left, f.right, 1., 1., None, ()) for f, m in zip(found, minded)]
    for i, (f, m) in enumerate(zip(found, minded)):
        if m and f.match.count == 1:            # something in front of the name that was not read may have been its number
            label = f._replace(left=f.strip.left) if f.left > f.strip.left and f.right == f.strip.right and all(f.strip.ends) else f
            o = own[i] if label is f else _own(img, label)
            if _ahead(f.text[0] - o[0], o[4], f.strip.h):
                found[i], own[i] = label._replace(match=f.match._replace(count=0)), o

    def again(todo, stretch):
        crops = [cut(img, (own[i][0] + 1, found[i].strip.y + .04 * found[i].strip.h, own[i][1] - own[i][0] - 2, .92 * found[i].strip.h)) for i in todo]
        for i, line in zip(todo, ocr.read([cv2.resize(c, None, fx=stretch, fy=1) if c.size else c for c in crops])):
            m = _lone(line.text, [1 + x / stretch for x in line.at], found[i].strip.h, names.find(line.text), *own[i][4:])
            votes[i].append(m if m and split_step(m.name)[0] == split_step(found[i].match.name)[0] else None)

    def fair(f, o):
        """Did the first reading begin on the label itself, and with the first piece of ink there? That may be one more digit."""
        x, first = f.text[0] - o[0], o[4]
        return x > 0 and (f.match.count < 2 or first is None or x - first <= LEAD[0] * f.strip.h + LEAD[1] * f.text[2])

    votes = {i: [f.match if fair(f, o) else None] for i, (f, o, m) in enumerate(zip(found, own, minded)) if m and (f.match.count != 1 or f.match.torn or f.match.step)}
    again(list(votes), 1)
    for i, (a, b) in votes.items():
        if not a and b and b.count == 1 < found[i].match.count:         # with the number gone, that was no end of the label but a line that shines through
            own[i], votes[i] = (found[i].left, found[i].right, 1., 1., None, ()), [found[i].match, None]
    again([i for i, (a, b) in votes.items() if not a or not b or (a.name, a.count) != (b.name, b.count)], 1.2)
    out = []
    for i, (f, (left, right, *free, _, _)) in enumerate(zip(found, own)):
        doubt = False
        if i in votes:
            seen = [m for m in votes[i] if m]
            # letters left over may have been the number: that is no vote for a single piece, and a number that was seen but not read is one against it
            counts = [m.count for m in seen if m.count != 1 or not m.torn]
            count = next((c for c in counts if c and counts.count(c) > 1), int(f.match.count == 1 and all(c == 1 for c in counts)))
            if any(str(count) in _less(m.count) for m in seen):         # two of the three may have lost the same 1
                count = 0
            f = f._replace(match=f.match._replace(count=count, torn=all(m.torn for m in seen)))
            if f.match.step:            # when the readings differ, one has lost the 1 of 'Level 18'
                levels = [m.name for m in seen]
                f, doubt = f._replace(match=f.match._replace(name=max(levels, key=len, default=f.match.name))), len(set(levels)) > 1 or len(levels) < 2
        even, hidden = min(free) >= .04 and abs(free[0] - free[1]) <= UNEVEN, (False, False)
        if not f.title:
            hidden = _covered(img, left, right, f.strip.top, f.strip.bottom, free)
            if hidden[0]:           # there may be more of the number
                f = f._replace(match=f.match._replace(count=0))
        out.append(f._replace(left=left, right=right, whole=f.whole and (even or f.title) and not f.match.torn and not any(hidden) and not doubt))
    return out


def _less(count):
    """What a number becomes when one of its 1s is lost."""
    s = str(count)
    return {s[:i] + s[i + 1:] for i, c in enumerate(s) if c == '1'}


def _sold(img, found, texts, ocr):
    """In lists of sales a small picture stands between the number and the name: '65x', picture, 'Divine Orb'."""
    near = [(i, b) for i, f in enumerate(found) if f.match.count == 1 for b in texts
            if b[2] < 5 * b[3] and 0 < f.left - b[0] - b[2] < 3 * f.strip.h and abs(b[1] + b[3] / 2 - f.strip.y - f.strip.h / 2) < .3 * f.strip.h]
    crops = [cut(img, b) for _, b in near]
    readings = [ocr.read([cv2.resize(c, None, fx=stretch, fy=1) for c in crops]) for stretch in (1, 1.2, 1.4)]
    for (i, _), *lines in zip(near, *readings):         # a round 0 is easily read as two: two of the three must agree
        counts = [number(re.sub('[.,]', '', m[1])) for m in (re.fullmatch(r'([\w.,]{1,7})\s?[xX×]', line.text.strip()) for line in lines) if m]
        if counts:
            found[i] = found[i]._replace(match=found[i].match._replace(count=next((c for c in counts if c and counts.count(c) > 1), 0)))
    return found


def _look(img, strips, ocr, names):
    """The names in each strip."""
    lines = ocr.read([cut(img, (s.left + 1, s.y + .08 * s.h, s.right - s.left - 2, .84 * s.h)) for s in strips])
    out = [_named(s, line, names) for s, line in zip(strips, lines)]
    # what makes no sense is read once more, stretched a little: a letter that is lost once is seldom lost twice
    again = [i for i, (s, line) in enumerate(zip(strips, lines)) if not out[i] and line.sure < .95 and len(line.text) > (3 if sum(s.ends + s.rims) > 1 else 6)]
    # letters with nothing around them were found in a tighter box than those on a label
    wide = [cv2.resize(cut(img, (s.left + 1, *((s.y - 1, s.right - s.left - 2, s.h + 1) if any(s.rims) else (s.y - .4 * s.h, s.right - s.left - 2, 1.8 * s.h)))), None, fx=1.2, fy=1)
            for s in (strips[i] for i in again)]
    for i, line in zip(again, ocr.read(wide)):
        out[i] = _named(strips[i], line._replace(at=tuple(x / 1.2 for x in line.at)), names)
    return [o or _named(s, line, names, True) if all(s.ends + s.rims) else o for s, line, o in zip(strips, lines, out)]


def _same(a, b):
    return (min(a.right, b.right) - max(a.left, b.left) > .7 * max(a.right - a.left, b.right - b.left)
            and abs(a.y + a.h / 2 - b.y - b.h / 2) < .4 * min(a.h, b.h))


def _overlap(a, b):
    return (min(a.right, b.right) - max(a.left, b.left) > .3 * min(a.right - a.left, b.right - b.left)
            and abs(a.strip.y + a.strip.h / 2 - b.strip.y - b.strip.h / 2) < .5 * min(a.strip.h, b.strip.h))


def _named(s, line, names, beside=False):
    """[_Found] for the names in the text of a strip. `beside`: right next to the label of something unknown."""
    out, at, h = [], [s.left + x for x in line.at], s.h
    words = _words(line, h)
    for i, j in words:
        text = line.text[i:j + 1]
        m = names.find(text)
        parts = [(i, j, m)] if m else [(i + a, i + b, m) for a, b, m in names.split(text)] or _unframed(text, i, j, names)
        if not parts and not all(s.ends) and all(s.rims):       # the end of the label was not seen: what follows the name may be scenery
            hit = names.edge(text, not s.ends[1])
            parts = [((i, i + hit[0] - 1) if not s.ends[1] else (j + 1 - hit[0], j)) + hit[1:]] if hit else []
        if beside:
            parts = [(i + a, i + b, m) for a, b, m in names.among(text)]
        for a, b, m in parts:
            # room between the name and whatever comes next on both sides: the end of the label, or other letters
            left, right = (at[a - 1] + at[a]) / 2 if a else s.left, (at[b] + at[b + 1]) / 2 if b + 1 < len(at) else s.right
            loose = at[a] - left > MARGIN * h, right - at[b] > MARGIN * h
            # the ornaments at both ends of a title are read as a letter or two; more letters belong to something else
            bar = left if a > 2 else s.left, right if len(at) - b > 3 else s.right
            title = all(loose) and abs(at[a] - bar[0] - bar[1] + at[b]) < 1.2 * h or not any(s.ends) and all(s.rims)
            if not title and not m.exact and (any(loose) or not any(s.ends)) and not all(s.rims):
                continue        # without a proper frame a name is believed only when it was read letter for letter
            whole = all((e or l or c) for e, l, c in zip(s.ends, loose, (a > 0, b + 1 < len(at))))
            out.append(_Found(s._replace(left=int(bar[0]), right=int(bar[1])), int(at[a] - .6 * h) if loose[0] else int(left), int(at[b] + .8 * h) if loose[1] else int(right), (at[a], at[b], (at[b] - at[a]) / max(1, b - a)),
                              _lone(line.text[a:b + 1], at[a:b + 1], h, m), whole and not beside or not names.longer(m.name), title, a == 0 and b + 1 == len(at), beside))
    return out


def _ahead(x, first, h):
    """Is there ink well before the first letter that was read, at x? `first`: where the first piece of ink ends, if that is known."""
    return first is not None and x - first > UNREAD * h


def _lone(text, at, h, m, first=None, inks=()):
    """A single thing has no number on its label: '1x' is what the reader has left of '11x' or '21x'. And a hole in the number is where a 1 was,
    or there is more ink in front of the name than was read."""
    c = COUNT.match(text)
    if m and (m.count == 1 and (number(c[1]) == 1 if c else _ahead(at[0], first, h)) or m.count > 1 and (holed(text, at, h, first) or c and _crowded(at, h, c, inks))):
        return m._replace(count=0)
    return m


def _crowded(at, h, c, inks):
    """Are there more pieces of ink in the number than digits and signs that were read? Two 1s stand so close together that they are easily read as one.
    Between the number and the name there may be a picture of the item."""
    read = c[0].rstrip()
    x = at[len(read) - 1]
    return sum(i < min((x + at[c.end()]) / 2, x + .4 * h) for i in inks) > sum(not s.isspace() for s in read)


def _unframed(text, i, j, names):
    """The border of a label is sometimes read as a letter of its own: 'lDIVINE ORB', 'DIVINE ORB|'."""
    for a, b in ((1, 0), (0, 1), (1, 1)):
        if (not a or text[0] in BORDER and not text[1:].lstrip()[:1].isdigit()) and (not b or text[-1] in BORDER):
            m = names.find(text[a:len(text) - b])
            if m:
                return [(i + a, j - b, m)]
    return []


def _counted(b, boxes):
    """The number in front of a name is sometimes found as a text of its own: '2x', then 'Chaos Orb'."""
    for c in boxes:
        if c[2] < 2.5 * c[3] and -.3 * b[3] < b[0] - c[0] - c[2] < b[3] and abs(c[1] + c[3] / 2 - b[1] - b[3] / 2) < .3 * b[3] and .6 < c[3] / b[3] < 1.6:
            return c[0], min(b[1], c[1]), b[0] + b[2] - c[0], max(b[1] + b[3], c[1] + c[3]) - min(b[1], c[1])
    return b


def _words(line, h):
    """[(first letter, last letter)] of groups of letters with a wide gap between them, without stains."""
    out, start = [], 0
    for i in range(1, len(line.at) + 1):
        if i == len(line.at) or line.at[i] - line.at[i - 1] > 1.7 * h:
            if sum(c.isalnum() for c in line.text[start:i]) > 2:
                out.append((start, i - 1))
            start = i
    return out


def _chains(boxes):
    """Pieces of text that stand in one row with little space between them: the boxes around them."""
    out = []
    for b in boxes:
        chain, end = b, b[0] + b[2]
        for _ in range(3):
            beside = [c for c in boxes if -.3 * b[3] < c[0] - end < 2 * b[3] and abs(c[1] + c[3] / 2 - b[1] - b[3] / 2) < .3 * b[3] and c is not b]
            if not beside:
                break
            c = min(beside, key=lambda c: c[0])
            y0, y1 = min(chain[1], c[1]), max(chain[1] + chain[3], c[1] + c[3])
            chain, end = (b[0], y0, c[0] + c[2] - b[0], y1 - y0), c[0] + c[2]
            out.append(chain)
    return out
