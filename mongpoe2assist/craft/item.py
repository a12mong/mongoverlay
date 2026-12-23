"""Reading an item: from a picture of its tooltip, or from the text the game copies when Ctrl+C is pressed on it.

A tooltip is a column of lines around one middle: name, base type, what kind of thing it is, its numbers, what it asks for,
and then blocks of modifiers with a wider gap between two blocks.  The last block holds what was crafted; before it stand
the modifiers of the base type and those of runes.  With Alt held the game also shows the item level, 'Prefix' or 'Suffix'
left of the column and the tier right of it, and the numbers a modifier can have: '26(20-30)% increased Bolt Speed'.

What the lines of a copied text mean was learned from Affixsmith, MIT licence, see THIRD_PARTY.md.
"""
import functools
import itertools
import math
import re
from typing import NamedTuple

import cv2
import numpy as np
from rapidfuzz import fuzz, process
from rapidfuzz.distance import Levenshtein

from ..core.names import DIGIT, key
from ..core.ocr import cut
from ..overlay.scan import Scanner, Tag
from .mods import Mod, ranges

HIGH = 14                       # px: text is found best when its lines are about this high
WIDE = 2400                     # px: no picture is looked at larger than this
GLOW = 25                       # of 255: a fifth of what is behind a tooltip shines through it. With this much taken away names there are hardly seen, and its own text still is
LIKE, APART = .8, .04           # how much of a modifier's text must be right, and how much better than the next one it must fit
BLOCK = 1.28                    # a gap this many times the usual one is one between two blocks
END = 4.5                       # and one this large is the end of the tooltip
SPAN = 3                        # lines one modifier may take
PITCH = 20.                     # from line to line, for text that comes from the clipboard
VALUE = re.compile(r'(\d+(?:\.\d+)?)\s*[(\[{]\s*(-?\d+(?:\.\d+)?)\s*[-\u2013\u2014~]+\s*(-?\d+(?:\.\d+)?)\s*[)\]}]|(\d+(?:\.\d+)?)')
TOKEN = re.compile(r'\S*\d\S*')
ALONE = re.compile(r'(?<![^\s+(-])[OoQDIlL|SsB]{1,3}(?=%)|(?<=[+])[OoQDIlL|SsB]{1,3}(?=\s)')         # 'S% increased', '+l to'
PERCENT = re.compile(r'%\s?[\dOo](?=\W|[^\W\d]|$)')         # the lower ring of the sign, read once more
FIVE = str.maketrans('LSs', '155')
STRAY = re.compile(r'(?<=[\d(+.-])[\u0e01-\u0e2e]|[\u0e01-\u0e2e](?=[\d%)(])')         # a Thai letter inside of a number
THAI = re.compile('[\u0e01-\u0e2e]')
# some letters of these words may be read wrong, and the spaces between them lost
ITEM_LEVEL = re.compile(r'(?:\bit\w{1,3}\s*l[a-z]{3,4}|เลเวลไอเทม|ไอเทมเลเวล|ระดับไอเทม)\W{0,3}([0-9OoQDIlL|SsBZz]{1,3})(?!\w)', re.I)
ASKS = re.compile(r'^\W*(?:re\w{2,3}res?\b|ต้องการ)', re.I)
NUMBERS = re.compile(r'^[^\d+:]{3,40}:\s*\S')         # 'Evasion Rating: 120': what the item is, not what is on it
TIER = re.compile(r'^\W{0,2}T\s?([0-9OoIlL|]{1,2})\W{0,2}$', re.I)
SIDES = {'prefix': 'prefix', 'suffix': 'suffix', 'implicit': 'implicit', 'พรีฟิกซ์': 'prefix', 'ซัฟฟิกซ์': 'suffix'}
STATES = {'corrupted': ('corrupted', 'twice corrupted', 'มีมลทิน'), 'mirrored': ('mirrored', 'ถูกสะท้อน'), 'sanctified': ('sanctified',), 'unidentified': ('unidentified', 'ยังไม่ได้ตรวจสอบ')}      # nothing can be crafted on these
# In a text that the game copies the order of the lines tells what they are. Words only help: nobody has seen one of the Thai game yet, and the Thai words here are those of its descriptions of orbs and modifiers
RARITIES = {'normal': 'ธรรมดา', 'magic': 'เมจิก', 'rare': 'แรร์', 'unique': 'ยูนิค'}
WHERE = {'prefix': ('prefix', 'พรีฟิกซ์'), 'suffix': ('suffix', 'ซัฟฟิกซ์'), 'implicit': ('implicit', 'rune', 'enchant', 'enhancement', 'แฝง', 'อักขระ', 'เอนแชนท์')}
MARKS = {'fractured': ('fractured', 'แตกร้าว'), 'desecrated': ('desecrated', 'สามานย์'), 'crafted': ('crafted', 'คราฟท์')}
DASHES = re.compile('-{4,}')
STACK = re.compile(r':\s*(\d[\d.,]*)\s*/\s*\d[\d.,]*$')               # 'Stack Size: 7/20'
NUMBER = re.compile(r'[^:]+:\s*(\d{1,3})(?:\s*\(\D*\))?')               # 'Item Level: 82', 'Level: 20 (Max)'
ABOVE = re.compile(r'\{([^"\u2014]*)(?:"[^"]*")?\s*(?:\(([^():]+):\s*(\d+)\))?')          # '{ Fractured Prefix Modifier "Virile" (Tier: 1) \u2014 Life }' comes with Ctrl+Alt+C
BEHIND = re.compile(r'\s*(?:\u2014\s*[^\u2014\d]+|\(([^()\d]+)\))$')           # '(implicit)', '(fractured)', '\u2014 Unscalable Value'
WORD = 25                       # letters: more than this alone on a line are a sentence that explains something
NAME = 20                       # words: no name has as many, those of modifiers around it included


class Line(NamedTuple):
    text: str
    box: tuple = ()         # x, y, w, h in the picture; () for text from the clipboard
    side: str = ''          # 'prefix', 'suffix' or 'implicit' when the tooltip says so
    tier: int = 0           # the number of the tier when the tooltip shows it
    mark: str = ''          # one of MARKS


class Found(NamedTuple):
    """A modifier on the item."""
    mod: Mod
    level: int              # of its tier
    values: tuple
    sure: bool              # False: the player should have a look at it
    text: str               # what was read
    mark: str = ''          # one of MARKS, when a copied text says so


class Item(NamedTuple):
    base: str               # base type; '' when there is no item in the picture
    level: int = 0          # item level; 0: not shown
    mods: tuple = ()
    rest: tuple = ()        # lines of the last block that are no known modifiers
    state: str = ''         # one of STATES
    thai: bool = False
    sure: bool = True       # False: the base type was not read letter for letter
    rarity: str = ''        # one of RARITIES; '': not known. This and what follows is only in a copied text
    name: str = ''          # its own name, that of a magic item with its base type in the middle
    count: int = 0          # pieces in the stack, 0: it is none


# from a picture to lines

class Sight:
    """A picture, and the lines of text in it."""

    def __init__(self, img, ocr):
        self.img, self.ocr = img, ocr
        h, w = img.shape[:2]
        scale = min(1., WIDE / max(h, w))
        boxes = ocr.find(img, scale)
        high = float(np.median([b[3] for b in boxes])) * scale if boxes else 0
        if high and not .6 * HIGH < high < 1.6 * HIGH:          # a crop of a large screen, or a small one: once more in the size that suits the reader
            boxes = ocr.find(img, min(3., scale * HIGH / high, 1.5 * WIDE / max(h, w)))
        self.lines = sorted((l for l in self.read(boxes) if l.text), key=lambda l: l.box[1])
        self.thai = ocr.seen if ocr.thai is None else ocr.thai

    def read(self, boxes):
        """[Line] for the boxes; '' where nothing can be read."""
        crops = [cut(self.img, b, 1) for b in boxes]
        lines = self.ocr.read(crops)
        odd = [n for n, l in enumerate(lines) if STRAY.search(l.text)]
        for n, plain in zip(odd, self.ocr.read([crops[n] for n in odd], thai=False)):
            lines[n] = lines[n]._replace(text=_mend(lines[n], plain, len(crops[n])))
        return [Line(l.text if len(l.text.strip()) > 1 and l.sure > .4 else '', tuple(b)) for b, l in zip(boxes, lines)]


def _mend(line, plain, high):
    """In Thai a 5 is easily taken for one letter and an 8 for another: inside of numbers what counts is what is read when there can be no Thai letters."""
    text = list(line.text)
    for m in STRAY.finditer(line.text):
        n = min(range(len(plain.at)), key=lambda n: abs(plain.at[n] - line.at[m.start()]), default=None)
        if n is not None and abs(plain.at[n] - line.at[m.start()]) < .3 * high and (digit := plain.text[n].translate(DIGIT).translate(FIVE)).isdigit():
            text[m.start()] = digit
    return ''.join(text)


def column(lines, head, read=None):
    """The lines of the tooltip below its name `head`, each with what stands left and right of it. `read`: reads boxes once more."""
    mid, high = head.box[0] + head.box[2] / 2, head.box[3]
    inside, beside, last = [], [], head.box[1]
    for l in lines:
        x, y, w, h = l.box
        if y <= head.box[1] + .5 * high:
            continue
        if y - last > END * high:
            break
        off = x + w / 2 - mid
        if abs(off) >= .7 * high and x + high < mid < x + w - high and read:        # 'Prefix' or the tier is so near that it was taken for a part of the line
            half = min(mid - x, x + w - mid)
            l, other = read([(mid - half, y, 2 * half, h), (x if off < 0 else mid + half, y, w - 2 * half, h)])
            beside.append(other)
            off = 0
        if abs(off) < .7 * high:
            inside.append(l)
            last = y
        else:
            beside.append(l)
    out = []
    for l in inside:
        near = [b for b in beside if abs(b.box[1] + b.box[3] / 2 - l.box[1] - l.box[3] / 2) < .6 * l.box[3]]
        words = [w[0] for b in near if b.box[0] < l.box[0] and (w := process.extractOne(b.text.strip().lower(), list(SIDES), scorer=fuzz.ratio, score_cutoff=75))]
        tiers = [m[1] for b in near if b.box[0] > l.box[0] and (m := TIER.match(b.text))]
        out.append(l._replace(side=SIDES[words[0]] if words else '', tier=int(tiers[0].translate(DIGIT).replace('L', '1')) if tiers else 0))
    return out


def blocks(lines):
    """The lines of a tooltip in groups, as the gaps between them set them apart. 'Prefix' stands only beside the first of them, and is true for the next ones, too."""
    mids = [l.box[1] + l.box[3] / 2 for l in lines]
    steps = [b - a for a, b in zip(mids, mids[1:])]
    # in a copied text, whose lines have no width, the usual step is known: where there are few modifiers nearly every step is one between two blocks
    usual, out = PITCH if lines and not lines[0].box[2] else float(np.percentile(steps, 20, method='lower')) if steps else 0, []
    for l, step in zip(lines, [math.inf, *steps]):
        if step > BLOCK * usual or l.side == 'implicit' != out[-1][-1].side or ASKS.match(out[-1][-1].text):
            out.append([])
        out[-1].append(l if l.side or not out[-1] else l._replace(side=out[-1][-1].side))
    return out


# from lines to modifiers

def digits(text):
    """Letters that stand for digits inside a number: '+4O%' -> '+40%'."""
    text = ALONE.sub(lambda m: m[0].translate(DIGIT).translate(FIVE), PERCENT.sub('%', text))
    return TOKEN.sub(lambda m: re.sub(r'(?<=[\d(+.-])[OoQDIlL|SsB]|[OoQDIlL|SsB](?=[\d%)])', lambda c: c[0].translate(DIGIT).translate(FIVE), m[0]), text)


def values(text):
    """[(value, low, high)] of the numbers in a line; low and high are None where the tooltip does not show them."""
    return [(float(m[1]), *sorted((float(m[2]), float(m[3])))) if m[1] else (float(m[4]), None, None) for m in VALUE.finditer(digits(text))]


def letters(text):
    """What is left of a modifier without its numbers, for comparing."""
    return key(re.sub(r'[\d.()\[\]{}#%+-]+', ' ', VALUE.sub(' ', digits(text))))


numbers = functools.lru_cache(None)(ranges)            # of a tier in the Thai words of the game: the same few hundred lines again and again


class Matcher:
    """Finds the modifiers of one base type in lines of text."""

    def __init__(self, gear, thai=False):
        self.gear, self.thai, self.mods = gear, thai, [m for m in gear.mods if m.affix]
        self.keys = [letters(thai and m.thai or m.text) for m in self.mods]
        self.implicits = [letters(own[1] if thai and own[1] else own[0]) for own in gear.base.implicits]

    def implicit(self, text):
        k = letters(text)
        return any(Levenshtein.normalized_similarity(k, i) > LIKE for i in self.implicits)

    def one(self, text, side='', tier=0):
        """[(points, Found, could it be on the other side just as well?)] for a text that is one modifier: the best prefix and the best suffix it can be, where there are such."""
        k = letters(text)
        near = process.extract(k, self.keys, scorer=Levenshtein.normalized_similarity, limit=12, score_cutoff=LIKE) if len(k) > 3 else ()
        if not near:
            return []
        best, got = near[0][1], values(text)
        inside = all(low is None or low <= v <= high for v, low, high in got)          # '413(11-15)%': the tier is right all the same
        # several modifiers may have the same text: a prefix and a suffix, or one that only an essence gives
        same = [self.mods[n] for _, like, n in near if like > best - APART and (not side or self.mods[n].affix == side)] or [self.mods[near[0][2]]]
        fits = sorted(((*self._tier(m, got, tier, self.thai), m.kind != 'normal', n) for n, m in enumerate(same)), key=lambda f: (f[0], f[3], f[4]))
        out = []
        for affix in dict.fromkeys(same[f[4]].affix for f in fits):
            off, level, only, odd, n = next(f for f in fits if same[f[4]].affix == affix)
            alike = [same[f[4]].affix == affix for f in fits if (f[0], f[3]) == (off, odd)]
            sure = off == 0 and only and inside and best > .85 and sum(alike) == 1
            points = len(k) * best * (1 if not off else .9 if off < 1 else .8) - .1 * odd - .01 * len(out)
            out.append((points, Found(same[n], level, tuple(v for v, *_ in got), sure, text), not all(alike)))
        return out

    @staticmethod
    def _tier(mod, got, shown, thai=False):
        """(how far off, item level, does no other one fit as well?) of the tier that fits the numbers best; 0: all is as it should be. thai: some lines have their numbers in another order then, or more of them."""
        def off(n, t):
            wants = numbers(t.thai) if thai and t.thai else t.ranges
            if len(got) != len(wants):
                return 1.5
            if any(low is not None for _, low, _ in got):           # the tooltip shows what the tier can have
                wrong = sum(low is not None and (low, high) != want or low is None and not want[0] <= v <= want[1] for (v, low, high), want in zip(got, wants))
                return wrong / len(got) + (.25 if shown and shown != n else 0)
            far = max((max(low - v, v - high, 0) / max(1., abs(high)) for (v, *_), (low, high) in zip(got, wants)), default=0)
            return min(1., .1 + far) + (.5 if shown and shown != n else 0) if far else .25 if shown and shown != n else 0
        fits = sorted((off(n, t), t.level) for n, t in enumerate(mod.tiers, 1))
        return *fits[0], len(fits) < 2 or fits[1][0] > fits[0][0]

    def all(self, lines):
        """([Found], [Line that is none]) for a block of lines, some of which may be parts of one modifier. There is never more in it than an item can have."""
        room = self.gear.base.room
        best = [{(0, 0): (0., [], [])}]         # by how many prefixes and suffixes there are up to a line
        for end in range(1, len(lines) + 1):
            now = {has: (points, found, rest + [lines[end - 1]]) for has, (points, found, rest) in best[-1].items()}
            for start in range(max(0, end - SPAN), end):
                part = lines[start:end]
                for more, f, both in self.one(' '.join(l.text for l in part), part[0].side, part[0].tier):
                    side, f = int(f.mod.affix == 'suffix'), f._replace(mark=next((l.mark for l in part if l.mark), ''))
                    for has, (points, found, rest) in best[start].items():
                        then = has[0] + 1 - side, has[1] + side
                        if then[side] <= room[side] and points + more - .5 > now.get(then, (-1.,))[0] and not any(o.mod.affix == f.mod.affix and set(o.mod.groups) & set(f.mod.groups) for o, _ in found):
                            now[then] = points + more - .5, found + [(f, both)], rest
            best.append(now)
        has, (_, found, rest) = max(best[-1].items(), key=lambda b: b[1][0])
        riddles = {f.mod.affix for f, both in found if both}

        def told(f, both):
            """What could be a prefix as well as a suffix is no riddle when the other side is full already."""
            other = int(f.mod.affix == 'prefix')
            return not both or len(riddles) < 2 and has[other] == room[other]
        return [f._replace(sure=f.sure and told(f, both)) for f, both in found], rest


# the whole item

def shapes(lines):
    """[0, 1 or 2] for each line: is below it, in the same column, what a tooltip has there: what the item asks for, and its level?"""
    marks = [l for l in lines if ASKS.match(l.text)], [l for l in lines if ITEM_LEVEL.search(l.text)]
    return [sum(any(0 < m.box[1] - l.box[1] < 14 * l.box[3] and abs(m.box[0] + m.box[2] / 2 - l.box[0] - l.box[2] / 2) < l.box[3] for m in some) for some in marks) for l in lines]


def heads(lines, names, bases):
    """[(base type, how well it was read, line, its shape)]: lines that may be the name of an item, the best ones first."""
    keys, out = {k: n for k, n in names.known.items() if n in bases}, []
    for l, shape in zip(lines, shapes(lines)):
        k = key(l.text)
        inside = k if k in keys else max((o for o in keys if len(o) > 5 and o in k), key=len, default='')       # a magic item: "Viscountess' Lapis Amulet of the Despot"
        if inside:
            out.append((keys[inside], 1. if inside == k else .9, l, shape))
        elif len(k) > 3 and shape:
            out += [(keys[o], .8 * like, l, shape) for o, like, _ in process.extract(k, list(keys), scorer=Levenshtein.normalized_similarity, limit=4, score_cutoff=.7)]
    return sorted(out, key=lambda h: (-h[3], -h[1]))


def _says(state, texts):
    """Does one of these lines say that the item is in one of the STATES? 'Unidentified (Tier 2)' does, too."""
    return any(fuzz.ratio(t.split('(')[0].strip().lower(), w) > 85 for t in texts for w in STATES[state])


def read(lines, names, bases, gear_of, thai=False, again=None, base='', tops=()):
    """Item from lines of text. gear_of(base type, thai) gives the Gear of it, and may take a while. thai: there may be Thai in it. `base`: the player says that this is its base type.
    `tops`: what heads() would have to look for, when it is known."""
    best, most, known = Item('', thai=thai), -9., tops or heads(lines, names, bases)
    if base:            # then its name is the line that is most like it, or at least one above the rest of a tooltip
        ways = [k for k, n in names.known.items() if n == base]
        known = [(base, 1., max(zip(lines, shapes(lines)), key=lambda l: 40 * l[1] + max(fuzz.partial_ratio(key(l[0].text), w) if len(key(l[0].text)) > 2 else 0 for w in ways))[0], 0)] if lines else []
    top = 0
    for name, part, head, shape in known[:8]:
        if best.mods and shape < top:           # an item was found; the others are names of things on the ground
            break
        top = max(top, shape)
        below = column(lines, head, again) if head.box[2] else lines[lines.index(head) + 1:]         # text from the clipboard has no width
        if not below:
            if part - 1 > most:
                best, most = Item(name, thai=thai, sure=bool(base) or part == 1), part - 1
            continue
        level = next((int(n) for l in below if not ASKS.match(l.text) and (m := ITEM_LEVEL.search(l.text)) and (n := m[1].translate(DIGIT)).isdigit()), 0)
        if not level and head.box[2] and sum(bool(l.side or l.tier) for l in below) < 3:            # Alt was not held: what looks like 'T1' is something behind the tooltip
            below = [l._replace(side='', tier=0) for l in below]
        state = next((s for s in STATES if _says(s, [l.text for l in below])), '')
        asks = next((l for l in below if ASKS.match(l.text)), None)             # everything above this line is about the base type
        here = thai and any(len(set(THAI.findall(l.text))) > 2 for l in below)          # not only somewhere else in the picture
        matcher, found, rest = Matcher(gear_of(name, here), here), [], []
        parts = [(b, *matcher.all([l for l in b if not NUMBERS.match(l.text)])) for b in blocks(below) if not asks or b[0].box[1] > asks.box[1]]
        parts = [p for p in parts if p[1]]
        for block, f, r in reversed(parts):
            f = [m for m in f if not any(l.side == 'implicit' and l.text in m.text for l in block)]
            if f and not (len(parts) == 1 and all(matcher.implicit(m.text) for m in f)):       # what the base type always has is no craft
                found, rest = f, r
                break
        if not max((m.level for m in found), default=0) <= level <= 100:           # then the level was not read right
            level = 0
        points = part + 3 * bool(level) + 2 * bool(asks) + 4 * len(found)
        if points > most:
            best, most = Item(name, level, tuple(found), tuple(l.text for l in rest), state, here, bool(base) or part == 1), points
    return best


def look(img, ocr, names, bases, gear_of):
    """(Item, the Sight it comes from). What stands behind the tooltip can tear its lines apart: when something was left open, the picture is read once more without the faintest things."""
    def once(img):
        s = Sight(img, ocr)
        return read(s.lines, names, bases, gear_of, s.thai, s.read), s

    def clear(it):
        return sum(m.sure for m in it.mods), len(it.mods), -sum(Matcher._tier(m.mod, values(m.text), 0, it.thai)[0] for m in it.mods)

    it, sight = once(img)
    if it.rest or not all(m.sure for m in it.mods):
        other, second = once(cv2.convertScaleAbs(cv2.subtract(img, (GLOW,) * 4), alpha=255 / (255 - GLOW)))
        if other.base == it.base and clear(other) > clear(it):
            return other, second
    return it, sight


# the text the game copies

class Copied(NamedTuple):
    """What a copied text says besides its modifiers."""
    base: str               # what kind of thing it is, in English: a base type, a currency, a gem; '' when nobody knows it
    name: str               # this, rarity and count as in Item
    rarity: str
    count: int
    level: int              # item level. 0: it has none, and so it can have no modifiers
    closed: bool            # nobody has identified it yet
    sure: bool              # False: there is something in the name of its base type that is not known
    below: list             # the blocks of lines below its name

    @property
    def riddle(self):
        """It is a unique that nobody has identified yet, or may be one: all that is known is its base type."""
        return self.closed and self.rarity in ('unique', '')


def _blocks(text):
    """[[line]]: the lines of a copied text as the rows of dashes set them apart."""
    out = [[]]
    for l in map(str.strip, text.split('\n')):
        if DASHES.fullmatch(l):
            out.append([])
        elif l:
            out[-1].append(l)
    return [b for b in out if b]


def is_item(text):
    """Does a text look like an item the game has copied? It begins with 'Item Class: Rings' or the like, and has rows of dashes between its blocks."""
    blocks = _blocks(text)
    return len(blocks) > 1 and bool(re.match(r'[^:]+:\s*\S', blocks[0][0]))


def _known(line, names):
    """The English name of what a line names letter for letter, in either language; '' when that is nothing known."""
    m = names.find(line)
    return m.name if m and m.exact else ''


def _kind(line, names, level=''):
    """(English name of the thing a line names or '', is there more in the line?): a magic item has the names of its modifiers around that of its base type, "Viscount's Lapis Amulet of the Despot"."""
    whole = _known(line, names) or level and _known(f'{line} (Level {level})', names)
    if whole:
        return whole, False
    words = line.split()[:NAME]
    ends = [n for n, w in enumerate(words) if w == 'of'] + [len(words)]         # the base type ends before an 'of' or with the line, and the longest name that does so is the right one
    return next(((k, True) for b in ends for a in range(b) if (k := _known(' '.join(words[a:b]), names))), ('', False))


def _inside(line, names, bases):
    """The name that stands somewhere in a line, that of a base type before others, or ''. What is a part of a longer name does not count: a Ruby Charm is no Ruby."""
    words = line.split()[:NAME]
    found = {(a, b): hit[0] for a, b in itertools.combinations(range(len(words) + 1), 2) if (hit := names.exactly(' '.join(words[a:b])))}
    return max((n for (a, b), n in found.items() if not any(c <= a and b <= d and (c, d) != (a, b) for c, d in found)), key=lambda n: n in bases, default='')


def _alone(blocks):
    """Does a word stand alone somewhere below the item level, one that is not known? So the game says of an item that nobody has identified it yet."""
    end = itertools.takewhile(lambda b: not any(ITEM_LEVEL.search(l) or NUMBER.fullmatch(l) for l in b), reversed(blocks))
    return any(len(b) == 1 and len(b[0]) <= WORD and not re.search(r'[\d:(]', b[0]) and not any(_says(s, b) for s in STATES) and b[0].lower() != 'sanctified' for b in end)


def _level(blocks):
    """The item level. When its words are not known: it has a block of its own, the last one that is no more than a word and a number."""
    said = [m[1] for b in blocks for l in b if (m := ITEM_LEVEL.search(l))] + [m[1] for b in reversed(blocks) if len(b) == 1 and (m := NUMBER.fullmatch(b[0]))]
    return next((int(n) for n in said if n.isdigit() and 0 < int(n) <= 100), 0)


def copied(text, names, bases):
    """Copied, or None when the text is no item. Its first block says what class of thing it is and how rare, each behind a colon, and then gives one or two names: two are its own and that of its base type."""
    first, *below = _blocks(text) or [()]
    if not below:
        return None
    said = [l for l in first if ':' in l and not _known(l, names)]          # "Zarokh's Reliquary Key: Temporalis" is a name
    lines, level = [l for l in first if l not in said], _level(below)
    base, more = _kind(lines[-1], names, next((m[1] for l in below[0] if (m := NUMBER.fullmatch(l))), '')) if lines else ('', False)
    if not base and level and len(below) > 1 and len(below[0]) < 3 and _kind(below[0][-1], names)[0]:          # 'You cannot use this item. Its stats will be ignored' comes before the names
        lines, below = below[0], below[1:]
        base, more = _kind(lines[-1], names)
    rarity = next((r for r, thai in RARITIES.items() if any(l.split(':')[-1].strip().lower().endswith((r, thai)) for l in said)), '')
    # 'Emerald Sadistic': a few magic names have no 'of', and nobody knows how the Thai game makes them
    guess = _inside(lines[0], names, bases) if not base and len(lines) == 1 and rarity in ('magic', '') else ''
    if guess:
        base, more = guess, True
    if more and not level:          # this has no modifiers: it is something new with a part of a known name
        base, more = '', False
    own = lines[-2] if len(lines) > 1 else ''
    unique = _known(own, names) if own and rarity in ('unique', '') else ''
    if not rarity and (own or more):            # the names of all uniques are known; that of a rare one may only sound like one of them
        rarity = 'magic' if not own else 'unique' if unique and (unique.lower() == own.lower() or THAI.search(own)) else 'rare'
    closed = _says('unidentified', [l for b in below for l in b])
    english = not THAI.search(text) and any(l.lower().startswith('rarity:') for l in said)
    # the Thai game may have another word for it. A rare one and a unique have a name of their own when they are identified; a magic one can have lost its modifiers
    if not closed and not english and base and not own:
        closed = rarity in ('rare', 'unique') or rarity != 'normal' and not more and base in bases and _alone(below)
    if base in bases and not rarity:            # nothing but the base type: a white one, or one that nobody has identified
        rarity = '' if closed else 'normal'
    name = (rarity == 'unique' and unique or own) if own else lines[-1] if lines and (not base or more and not closed) else ''
    count = next((int(re.sub(r'\D', '', m[1])) for l in below[0] if (m := STACK.search(l))), 0)
    return Copied(base, name, rarity, count, level, closed, not guess and (not more or rarity == 'magic'), below)


class _Till:
    """Says a price as the overlay does."""
    say = Scanner._price

    def __init__(self, book, unit):
        self.book, self.unit = book, unit


def what_is(it, book, unit='auto'):
    """[Tag]: what a thing that was Copied is worth, said as the overlay says it of a label on the ground; [] when it has no price. For a riddle: every unique it can be, the dearest first."""
    say, uniques = _Till(book, unit).say, book.by_base.get(it.base, ())
    if it.riddle:
        return [Tag((), 'label', say(u, 1, not it.rarity or not it.sure), u.ex, f'{u.name}? ({it.base})') for u in uniques]
    usual = book.by_name.get(it.name if it.rarity == 'unique' else it.base)
    if not usual or it.name and not usual.rough:            # what has a name of its own has modifiers, and then only the price of a thing that differs from piece to piece is meant for it
        return []
    this = next((u for u in uniques if u.name == usual.name), None) if usual.unique else usual            # None: nobody sells it on its base
    item, count = this or usual, 1 if usual.rough else max(1, it.count)
    return [Tag((), 'label', say(item, count, not this or not it.sure), item.ex * count, item.name, count)]


def _said(text):
    """(side, mark) as the words of the game tell them about a modifier, '' where they do not."""
    return [next((k for k, words in some.items() if any(w in text.lower() for w in words)), '') for some in (WHERE, MARKS)]


def _bare(line):
    """(a line without what the game writes behind it, that). But '(Enfeeble)' is a part of the line."""
    behind = ''
    while (m := BEHIND.search(line)) and (not m[1] or any(_said(m[1])) or 'unscalable' in m[1].lower()):
        line, behind = line[:m.start()], m[0] + behind
    return line, behind


def from_text(text, names, bases, gear_of):
    """What Ctrl+C on an item puts on the clipboard: blocks of lines with rows of dashes between them. Ctrl+Alt+C also writes a line in braces above each modifier."""
    thai, top = bool(THAI.search(text)), copied(text, names, bases)
    if not top or top.base and top.base not in bases:           # a currency, a gem ...
        return Item('', thai=thai) if not top else Item('', thai=thai, rarity=top.rarity, name=top.name or top.base, count=top.count)
    lines, y = [], 0.
    for part in [[top.base], *top.below] if top.base else _blocks(text):
        above, tier = '', 0
        for l in part:
            if m := ABOVE.match(l):
                above, tier = m[1], int(m[3]) if m[3] and m[2].lower() != 'rank' else 0
            elif l[0] + l[-1] != '()':          # those explain the line above them
                y += PITCH
                l, behind = _bare(l)
                side, mark = _said(above + behind)
                lines.append(Line(l, (0., y, 0., PITCH), side, tier, mark))
        y += PITCH
    it = read(lines, names, bases, gear_of, thai, tops=[(top.base, 1. if top.sure else .9, lines[0], 2)] if top.base else ())
    if top.closed or top.rarity == 'normal':
        it = it._replace(mods=(), rest=(), state=it.state or 'unidentified' * top.closed)
    return it._replace(level=top.level or it.level, rarity=top.rarity, name=top.name, count=top.count)
