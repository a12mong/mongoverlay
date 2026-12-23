"""From text read off the screen to an item: '20X EXALTED ORB', '2x โลหะเจืออักขระ', 'UNCUT SKILL GEM (LEVEL 19)'.

All names of the game are known, also those without a price: a badly read name then lands on what it really is instead of
on the nearest item that happens to be worth something.  When in doubt there is no answer, never a guess.
"""
import json
import re
import unicodedata
from typing import NamedTuple

from rapidfuzz import process
from rapidfuzz.distance import Levenshtein

from . import paths

# letters the reader mixes up in the game's small capitals and in Thai; both sides of a comparison go through this
LOOKALIKE = str.maketrans({'0': 'o', '1': 'l', 'i': 'l', '|': 'l', '!': 'l', '5': 's', '8': 'b', '2': 'z', 'g': 'c', 'w': 'พ', 'ซ': 'ช', 'ป': 'บ'})
DIGIT = str.maketrans({'o': '0', 'O': '0', 'D': '0', 'Q': '0', 'l': '1', 'I': '1', 'i': '1', '|': '1', '!': '1', 'B': '8'})        # no S and no Z: those are a 5 or an 8, a 2 or a 7
# in front of Thai letters the x is sometimes read as ช; no name begins with a digit
# what may stand in front of a number is the border of the label; any other sign ('$4x') may be a digit of it
COUNT = re.compile(r'^(?:[\s()\[\]{}\'"`´‘’“”.,:;·•~_-]|[|!](?=\s)){0,2}([0-9OoQDIlLi|!SsBZz]{1,5})\s?(?:[xX×]|(?<=[0-9])ช)\s*(?=\S{2})')
SMUDGED = re.compile(r'^\s*(?:\S{0,4}[0-9&$§]\S{0,3}|(?:[0-9Il|]|[^\w\s])\S{0,2}\s(?:\S{1,3}\s){0,3}?\S{0,3}?\s?)[xX×]\s*(?=\S{2})|^\s*\S{0,3}[xX×ช]\s+(?=\S{2})|'
                     r'^\s*\S{0,5}(?:[xX×](?=[\u0e01-\u0e4e]{2})|(?<=[\u0e01-\u0e4e])[xX×]\s*(?=\S{2}))')      # a count, but which? With Thai letters around it, a 3 may be read as one of them, too
BARE = re.compile(r'(?![0-9]+\))[0-9]{1,4}(?!\s)(?:\S?\s)?|\S{1,3}(?=เ)')      # and without its x; but '7 ' may be a small picture in front of the name, '15) ' the level of a neighbour
COUNT_AFTER = re.compile(r'\s[xX×]\s?([0-9]{1,5})$|\s?\(([0-9]{1,5})\)$')      # other languages write the number last
TAIL = re.compile(r'[(\[{]\s*([^\s\d()\[\]{}]{2,8})\W{0,2}\s?([0-9OoQDIlLi|!SsBZz]{1,2})\s*([)\]}]?)\W{0,4}$')
STEP = re.compile(r'(.+?) \((Level|Tier|เลเวล|ระดับ|เทียร์) (\d+)\)')
MARKS = re.compile(r'[^0-9a-z\u0e01-\u0e2e\u0e30-\u0e46|!]+')         # drops accents and Thai tone marks too
QUALITY = re.compile('^superlor|^exceptlonal|ดีเดน$')        # words for quality around a name, as key() leaves them
HOLE, LEAD = (.36, .7), (.05, .3)     # see holed(); measured on real labels, whose digits stand closer together than that
GOLD = re.compile(r'\W{0,2}([0-9OoSsIlBZz.,]{1,8})\s?(?:[gc]old|ทอง)\W{0,3}', re.I)


class Match(NamedTuple):
    name: str           # English name
    count: int          # 0: there is a number, but it cannot be read
    exact: bool         # read letter for letter (apart from look-alikes)
    step: bool          # sold per level or tier: one misread digit is a different price
    torn: bool = False  # letters are left over, or missing at an end: a part of the label may be hidden


def number(s):
    s = s.translate(DIGIT).replace('L', '1')
    return int(s) if s.isdigit() else None


def holed(text, at, high, first=None):
    """Is there room for one more letter in the number in front of a name? The thin 1 is lost most easily: '21x' and '12x' become '2x'.

    `at`: where each letter stands, in px of a line that is `high` px high; `first`: where the first piece of ink of the line ends, when that is known.
    How far apart digits may be depends on the height of the line and on how far the letters of the name are apart."""
    c = COUNT.match(text)
    if not c:
        return False
    spots = [at[i] for i in range(c.start(1), c.end()) if not text[i].isspace()]
    step = (at[-1] - at[c.end()]) / (len(at) - 1 - c.end())
    return (any(b - a > HOLE[0] * high + HOLE[1] * step for a, b in zip(spots, spots[1:]))
            or first is not None and spots[0] - first > LEAD[0] * high + LEAD[1] * step)


def key(text):
    """Only what matters when comparing two names."""
    t = unicodedata.normalize('NFD', text).replace('\u0e4d\u0e32', '\u0e33').lower()
    return MARKS.sub('', t).translate(LOOKALIKE)


def split_step(name):
    """('Uncut Skill Gem', 'Level', 19) for 'Uncut Skill Gem (Level 19)', else (name, '', 0)."""
    m = STEP.fullmatch(name)
    return (m[1], m[2], int(m[3])) if m else (name, '', 0)


class Names:
    def __init__(self, extra=()):
        """extra: more English names, such as those of a price list newer than the bundled table."""
        table = json.loads(paths.asset('names.json').read_text(encoding='utf-8'))
        for n in extra:
            table.setdefault(n, '')
        self.listed, self.thai = set(table), {n: thai for n, thai in table.items() if thai}
        self.known = {}         # key -> English name; 'Uncut Skill Gem (Level 19)' is stored without the bracket
        self.steps = {}         # such a name without its bracket -> (word, numbers that exist)
        for name, thai in table.items():
            base, word, step = split_step(name)
            if word:
                self.steps.setdefault(base, (word, set()))[1].add(step)
            for form in (name, thai):
                k = key(split_step(form)[0]) if form else ''
                if len(k) >= 3:
                    self.known.setdefault(k, base)
        self.keys = list(self.known)
        self.memory, self.short = {}, {}

    def find(self, text):
        """The item a line of text names, or None."""
        if text not in self.memory:
            if len(self.memory) > 5000:
                self.memory.clear()
            self.memory[text] = self._find(text, True)
        return self.memory[text]

    def _find(self, text, roughly):
        text = text.strip()
        gold = GOLD.fullmatch(text)
        if gold:
            return Match('Gold', number(re.sub('[.,]', '', gold[1])) or 0, True, False)
        tail = TAIL.search(text)
        body = text[:tail.start()] if tail else text
        found = []          # ((name, wrong letters, torn), count)

        def look(part, count):
            hit = self.nearest(part) if roughly else self.exactly(part)
            if hit:
                found.append((hit, count))

        c, smudge = COUNT.match(body), SMUDGED.match(body)
        if c and number(c[1]):
            look(body[c.end():], number(c[1]))
        elif smudge or c:
            look(body[(smudge or c).end():], 0)
        after = None if tail else COUNT_AFTER.search(body)
        if after:
            look(body[:after.start()], int(after[1] or after[2]))
        look(body, 1)
        bare = BARE.match(body)
        if bare and all(wrong for (_, wrong, _), _ in found):
            for i in range(1, bare.end() + 1):
                look(body[i:], 0)
        if not found:
            return None
        (name, wrong, torn), count = min(found, key=lambda f: f[0][1])
        if name not in self.steps:
            return Match(name, count, wrong == 0, False, torn)
        # levels 19 and 20 are far apart in price: without a whole, readable bracket there is no answer
        word, steps = self.steps[name]
        step = number(tail[2]) if tail and tail[3] else None
        return Match(f'{name} ({word} {step})', count, wrong == 0, True, torn) if step in steps else None

    def exactly(self, text):
        name = self.known.get(key(text))
        return (name, 0, False) if name else None

    def nearest(self, text):
        """(name, letters that differ, torn), or None when nothing fits or two different names fit about as well."""
        k = key(text)
        if len(k) < 3:
            return None
        if k in self.known:
            return self.known[k], 0, False
        return self._close(k) or self._close(plain) if (plain := QUALITY.sub('', k)) != k else self._close(k)

    def _close(self, k):
        if k in self.known:
            return self.known[k], 0, False
        allowed = (len(k) + 1) // 6 if len(k) > 5 else 0        # one wrong letter from 6 on, two from 11, three from 17
        if not allowed:
            return None
        near = process.extract(k, self.keys, scorer=Levenshtein.distance, limit=5, score_cutoff=allowed + 2)
        if not near or near[0][1] > allowed:
            return None
        best, wrong = near[0][:2]
        name = self.known[best]
        if any(self.known[other] != name and d <= wrong + 1 for other, d, _ in near[1:]):
            return None
        # 'Perfect Essence of the' is not a badly read 'Perfect Essence of Ice' but the start of another name, and 'ct Orb of
        # Augmentation' is no badly read 'Orb of Augmentation' but the end of one
        if len(k) > 7 and any(o.startswith(k) and not (best.startswith(k) and o.startswith(best)) or
                              o.endswith(k) and not (best.endswith(k) and o.endswith(best)) for o in self.keys):
            return None
        return name, wrong, len(k) > len(best) or best.startswith(k) or best.endswith(k)

    def longer(self, name):
        """Is there an item whose name starts or ends with this whole name? Then a cut-off label may be that one."""
        if name not in self.short:
            k = key(split_step(name)[0])
            self.short[name] = any(o != k and (o.startswith(k) or o.endswith(k)) for o in self.keys)
        return self.short[name]

    def edge(self, text, start, part=False):
        """(letters, Match) for the longest name read letter for letter at the start (or end) of a text, set off by a space. `part`: also one that may be a part of a longer name."""
        spots = [i for i, c in enumerate(text) if c == ' ']
        for i in reversed(spots) if start else spots:
            m = self._find(text[:i] if start else text[i + 1:], False)
            if m and len(key(m.name)) > 7 - part and (part or not self.longer(m.name)):
                return (i if start else len(text) - i - 1), m
        return None

    def among(self, text):
        """[(first letter, last letter, Match)] of the names at both ends of a text that is none as a whole: next to them stands the label of something unknown."""
        out, a, b = [], 0, len(text)
        while hit := self.edge(text[a:b], False, True):
            n, m = hit
            b -= n + 1
            out.append((b + 1, b + n, m._replace(count=0) if m.count == 1 and re.search(r'[0-9](?:[xX×]\S{0,3}|[^\s)]{0,2})$', text[a:b]) else m))
        while hit := self.edge(text[a:b], True, True):
            out.append((a, a + hit[0] - 1, hit[1]))
            a += hit[0] + 1
        return out

    def split(self, text):
        """[(first letter, last letter, Match)] when the text is the names of two or three labels side by side, else []."""
        spots = [i for i in range(3, len(text) - 2) if unicodedata.category(text[i])[0] != 'M']
        lefts = [(i, m) for i in spots if (m := self._find(text[:i], False))]
        rights = [(i, m) for i in spots if (m := self._find(text[i:], False))]
        end = len(text) - 1
        for i, left in lefts:
            for j, right in rights:
                if i == j or i < j and not text[i:j].strip():
                    return [(0, i - 1, left), (j, end, right)]
        for i, left in lefts:
            other = self.find(text[i:])
            if other:
                return [(0, i - 1, left), (i, end, other)]
        for j, right in rights:
            other = self.find(text[:j])
            if other:
                return [(0, j - 1, other), (j, end, right)]
        for i, left in lefts:
            for j, right in rights:
                mid = self.find(text[i:j]) if j - i > 3 else None
                if mid:
                    return [(0, i - 1, left), (i, j - 1, mid), (j, end, right)]
        return []
