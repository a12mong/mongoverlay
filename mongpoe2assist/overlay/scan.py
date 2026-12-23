"""One look at a picture of the game: what is there that has a price?"""
import itertools
import re
import time
from typing import NamedTuple

import cv2

from ..core.names import COUNT, Names, holed, number
from ..core.ocr import Ocr, cut
from ..core.prices import DAY
from . import ground, lootfilter, ritual, rumours, runeshape

DETECT = 704            # text is looked for in a copy of the picture this high
KINDS = 'ritual', 'runeshape', 'rumours', 'ground'
GRADES = {'S': 2, 'A': 2, 'B': 1}       # how much an island stands out by its rating
SMALL = str.maketrans('OolIS', '00115')


class Tag(NamedTuple):
    """A price and where it belongs."""
    box: tuple          # x, y, w, h in the picture; a tag for a cell goes into it, all others to its right
    place: str          # 'cell', 'row', 'label' or 'title' (of a tooltip)
    text: str           # '1.2 div', '≤ 422 div', '–' when nobody sells it
    worth: float        # in Exalted Orbs, 0 without a price
    name: str
    count: int = 1
    level: int = None   # how much it stands out, 0 to 3; None: by its worth


class Look(NamedTuple):
    kind: str           # one of KINDS
    tags: list
    text: list          # boxes of all text that was seen; in the Ritual window of all cells with an item in them


class Scanner:
    """Reads pictures. Not to be used by two threads at once."""

    def __init__(self, threads=4, thai=None):
        self.ocr = Ocr(threads, thai)
        self.book = self.names = self.reader = None
        self.styles, self.islands = lootfilter.Styles(), []

    def use(self, book, reader=None):
        """New prices, or None. `reader`: ritual.Reader made from them, or None while the pictures of the items are missing."""
        if book and (self.names is None or not {i.name for i in book.items} <= self.names.listed):
            self.names = Names(i.name for i in book.items)
        self.book, self.reader, self.islands = book, reader, rumours.load()

    def look(self, img, kinds=KINDS, unit='auto'):
        """What there is to see: an open window first, or else what lies on the ground."""
        self.unit = unit
        if 'ritual' in kinds and self.reader and self.reader.find(img, everywhere=True):
            return Look('ritual', self._offers(img), self.reader.filled(img))
        if not {'runeshape', 'rumours', 'ground'} & set(kinds):
            return Look('ground', [], [])
        h = img.shape[0]
        boxes = self.ocr.find(img, DETECT / h)
        page = runeshape.find(img, boxes, h) if 'runeshape' in kinds else None
        if page:
            return Look('runeshape', self._rows(img, page, h), boxes)
        heard = rumours.read(img, boxes, self.ocr, h) if 'rumours' in kinds and self.islands else None
        if heard:
            return Look('rumours', [self._island(*r) for r in heard], boxes)
        return Look('ground', self._drops(img, boxes, h) if 'ground' in kinds else [], boxes)

    def _price(self, item, count=1, doubt=False, most=False, digits=3):
        text = self.book.money(item.ex * max(1, count), self.unit, digits)
        if most or item.rough:
            text = ('≤ ' if most else '~') + text
        return text + ' ×?' * (count == 0) + ' ?' * bool(doubt or item.thin or time.time() - self.book.when > DAY)

    def _offers(self, img):
        offers = self.reader.read(img)
        out, counts = [], iter(self._counts(img, *zip(*((o.box, o.light) for o in offers if not o.items[0].rough))))
        for o in offers:
            best = o.items[0]
            count = 1 if best.rough else next(counts)
            if count is None:           # the number is hidden, unless this is an item without one
                count = 0 if ritual.stacks(best) else 1
            out.append(Tag(o.box, 'cell', self._price(best, count, o.doubt, len(o.items) > 1, 2), best.ex * max(1, count), best.name, count))
        return out

    def _counts(self, img, boxes=(), lights=()):
        """How many pieces lie in each cell; 0 when the number cannot be read, None when there is none."""
        piles, down = [ritual.stack(img, b, l) for b, l in itertools.zip_longest(boxes, lights)], 0.
        if None in piles:           # the numbers stand where most of them are found
            thai = [ritual.stack(img, b, l, ritual.THAI) for b, l in itertools.zip_longest(boxes, lights)]
            if thai.count(None) < piles.count(None):
                piles, down = thai, ritual.THAI
        out = [None if p is None else 0 for p in piles]
        for turn in range(2):
            todo = []
            for n, p in enumerate(piles):
                if out[n] == 0 and len(p.readings) > turn:
                    shape, picture = p.readings[turn]
                    if picture is None:
                        out[n] = int(shape)
                    else:
                        todo.append((n, shape, picture))
            for (n, shape, _), line in zip(todo, self.ocr.read([p for *_, p in todo], thai=False)):
                got = number(line.text) or 0
                if line.sure > .5 and len(line.text) == len(str(got)) == len(shape) and all(a == '*' or (a == '1') == (b == '1') for a, b in zip(shape, str(got))):
                    out[n] = got
        # small digits lose their thin strokes, and then a 4 looks like a 1: there, and where another digit may follow, a second reading must agree
        todo = [n for n, p in enumerate(piles) if out[n] and (p.unsure or img.shape[0] < ritual.HIGH)]
        for n, line in zip(todo, self.ocr.read([ritual.again(img, boxes[n], piles[n], down) for n in todo], thai=False)):
            m = re.match(r'\D?(\d{1,4})', line.text.translate(SMALL))
            if out[n] != (int(m[1]) if m else 1):
                out[n] = 0
        return out

    def _rows(self, img, page, h):
        unsure, lost = set(), set()         # rows with an unsure name, and those with more digits than were read

        def read(rows, stretch=1.):
            crops = [cut(img, r, 1) for r in rows]
            for i, (c, l) in enumerate(zip(crops, self.ocr.read([cv2.resize(c, None, fx=stretch, fy=1) for c in crops]))):
                m, at = self.names.find(l.text), [x / stretch for x in l.at]
                if m and (holed(l.text, at, len(c)) or runeshape.unread(c, l.text, at)):
                    lost.add(i)
                # every reward has a number in front, also a single one
                yield l.text, m._replace(count=0) if m and m.count == 1 and not COUNT.match(l.text) else m

        texts, found = map(list, zip(*read(page.rows)))
        # a wrong number is a wrong price: two readings must agree, and the second is of the whole row, unless there is more on the left of it than a digit or two
        wide = [runeshape.whole(img, r) for r in page.rows]
        for i, (_, m) in enumerate(read([r if f and f.count and r[0] - w[0] > 1.5 * r[3] else w for r, w, f in zip(page.rows, wide, found)], 1.2)):
            first = found[i]
            if m and first and m.step and m.name != first.name:     # one of them has lost the 1 of 'Level 18'
                first = found[i] = max(first, m, key=lambda m: len(m.name))
                unsure.add(i)
            # without a number the first reading may not have been of the whole row: then the longer name is the right one
            if not first or m and not first.count and (m.count or len(m.name) > len(first.name)):
                found[i] = m
            elif m and m.count not in (0, first.count):
                found[i] = first._replace(count=0)
        for i in lost:
            found[i] = found[i] and found[i]._replace(count=0)
        out = []
        for i, ((x, y, w, bh), text, m) in enumerate(zip(page.rows, texts, found)):
            sold = m and self.book.by_name.get(m.name)
            box = x, y, runeshape.EDGE * h + page.shift - x, bh
            if sold:
                out.append(Tag(box, 'row', self._price(sold, m.count, i in unsure), sold.ex * max(1, m.count), sold.name, m.count))
            elif len(text) > 2:
                out.append(Tag(box, 'row', '–' if m else '?', 0., m.name if m else text))
        return out

    def _island(self, box, text):
        i = rumours.match(text, self.islands)
        return Tag(box, 'row', ' · '.join(filter(None, (i.grade, i.place, i.what))) if i else '?', 0., i.rumour if i else text, 1, GRADES.get(i.grade[0], 0) if i else 0)

    def _drops(self, img, boxes, h):
        drops = ground.read(img, boxes, self.ocr, self.names, h, self.book.by_name)
        out = []
        for d in drops:
            name, place = d.match.name, 'title' if d.title and d.lone else 'label'
            if d.title and not d.lone and not (self._called(d) and any(_with(d, b) and (self._both(d, b) or b.match.name not in self.book.by_name and _alike(d, b)) for b in drops)):
                continue        # that is no label, unless it is the short name of a unique above its base type
            same = [o for o in drops if o.framed and not o.title and o.match.name == name] if place == 'title' or not d.framed and d.match.count < 2 else ()
            if same and (place == 'title' or not any(_twins(d, o) for o in same)):       # the tooltip of something on the ground: that has its tag already
                continue
            if any(_with(o, d) and self._both(o, d) for o in drops):        # the second line in the label of a unique: that has its tag already
                continue
            uniques = self.book.by_base.get(name)
            if uniques and lootfilter.unique(d.ink, d.paper, name, self.styles):
                if not any(_with(o, d) and _alike(o, d) and self._called(o) for o in drops):        # then all that is known is which uniques it can be
                    best, doubt = uniques[0], not d.whole and self.names.longer(name) or d.more         # a name nobody knows may stand above
                    out.append(Tag(d.box, place, self._price(best, 1, doubt, len(uniques) > 1), best.ex, f'{best.name}? ({name})'))
                continue
            item, doubt = self.book.by_name.get(name), not d.whole
            if item:
                if item.rough:          # there is no number: what is hidden matters only when there is a longer name
                    doubt = doubt and self.names.longer(name)
                if item.unique:
                    this = next((i for b in drops if _with(d, b) and (i := self._both(d, b))), None)
                    item, doubt = this or item, doubt or not this           # nobody sells it on its base, or that was not read
                count = 1 if item.rough else d.match.count
                out.append(Tag(d.box, place, self._price(item, count, doubt), item.ex * max(1, count), name, count))
        return out

    def _called(self, d):
        """May this be the name of a unique, if only of one that nobody sells?"""
        name = d.match.name
        return name not in self.book.by_base and ((i := self.book.by_name.get(name)) is None or i.unique)

    def _both(self, o, d):
        """The unique with the name of drop `o` made on the base type of drop `d`. Some are made on several bases, each with a price of its own."""
        return next((i for i in self.book.by_base.get(d.match.name, ()) if i.name == o.match.name), None)


def _twins(a, b):
    """Are these the labels of two equal things? On black ground the frame of a label is not seen, but the letters have the same size."""
    wide = [d.box[2] / (len(d.match.name) + (len(f'{d.match.count}x ') if d.match.count != 1 else 0)) for d in (a, b)]
    return lootfilter.near(a.ink, b.ink) and max(wide) < 1.2 * min(wide)


def _with(name, base):
    """Do these two drops stand like the name of a unique and its base type: one below the other or, as in lists, side by side?"""
    x, y, h = base.box[0] - name.box[0], base.top - name.top, base.box[3]
    return 0 < y < 1.5 * h and abs(x + (base.box[2] - name.box[2]) / 2) < h or abs(y) < .5 * h and abs(x - name.box[2]) < h


def _alike(a, b):
    """May these be two lines of one label? They have the same colours then, and when each fills a frame of its own, these have the same ends."""
    own = all(d.framed and d.tight and not d.title for d in (a, b))
    apart = max(abs(a.box[0] - b.box[0]), abs(a.box[0] + a.box[2] - b.box[0] - b.box[2])) > .2 * b.box[3]
    return lootfilter.near(a.ink, b.ink) and lootfilter.near(a.paper, b.paper) and not (own and apart)
