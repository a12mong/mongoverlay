"""The central brain: ways to craft things, each in one file that people can read and change.

The files are Markdown with a few lines of 'name: value' at the top.  Whatever is changed by hand is kept: a file is only
written when the player saves it in the program, or when a new guide is made.  What cannot be understood is no error, it
is simply not used.
"""
import re
import time
from dataclasses import dataclass, field, replace

from rapidfuzz import fuzz, process

from ..core import paths
from ..core.names import key

VERSION = 1, 0                  # of the game, when this program was made: guides for an earlier one may be out of date
TRUST = {'new': 'ยังไม่ยืนยัน', 'proven': 'ยืนยันแล้ว', 'doubtful': 'น่าสงสัย'}
FIELDS = {'source': 'ที่มา', 'author': 'ผู้ทำ', 'patch': 'แพตช์', 'trust': 'ความเชื่อมั่น', 'bases': 'ฐาน', 'level': 'item level', 'mods': 'mod ที่ต้องการ', 'added': 'เพิ่มเมื่อ', 'by': 'สรุปโดย'}
STEPS, STOPS, NOTES = 'ขั้นตอน', 'จุดที่ควรหยุด', 'บันทึก'
USES, FAILS = 'ใช้', 'ถ้าไม่ได้'
TIME = re.compile(r'\[((?:\d{1,2}:)?\d{1,2}:\d{2})\]\s*')
CLIP = re.compile(r'(?:youtube\.com/(?:watch\?(?:[^#\s]*&)?v=|shorts/|live/|embed/)|youtu\.be/)([\w-]{11})')
# what players and models call things that have another name in the game
SLANG = {'transmute': 'Orb of Transmutation', 'transmutation orb': 'Orb of Transmutation', 'aug': 'Orb of Augmentation', 'augment': 'Orb of Augmentation', 'augmentation orb': 'Orb of Augmentation',
         'alch': 'Orb of Alchemy', 'alchemy orb': 'Orb of Alchemy', 'regal': 'Regal Orb', 'orb of regal': 'Regal Orb', 'exalt': 'Exalted Orb', 'exalted': 'Exalted Orb', 'ex': 'Exalted Orb', 'slam': 'Exalted Orb',
         'orb of exaltation': 'Exalted Orb', 'exaltation orb': 'Exalted Orb', 'chaos': 'Chaos Orb', 'orb of chaos': 'Chaos Orb', 'annul': 'Orb of Annulment', 'annulment orb': 'Orb of Annulment', 'div': 'Divine Orb',
         'divine': 'Divine Orb', 'vaal': 'Vaal Orb', 'fracture': 'Fracturing Orb', 'fracturing': 'Fracturing Orb', 'orb of fracturing': 'Fracturing Orb', 'lock': "Hinekora's Lock"}
KINDS = {'Rings': ('ring', 'แหวน'), 'Amulets': ('amulet', 'สร้อย'), 'Belts': ('belt', 'เข็มขัด'), 'Gloves': ('glove', 'ถุงมือ'), 'Boots': ('boot', 'รองเท้า'), 'Helmets': ('helmet', 'helm', 'หมวก'),
         'Body_Armours': ('body armour', 'body armor', 'chest', 'เกราะตัว'), 'Quivers': ('quiver', 'ซองธนู'), 'Foci': ('focus', 'foci'), 'Wands': ('wand', 'ไม้กายสิทธิ์'), 'Staves': ('staff', 'stave', 'ไม้เท้า'),
         'Sceptres': ('sceptre', 'scepter', 'คทา'), 'Bows': ('bow', 'ธนู'), 'Crossbows': ('crossbow', 'หน้าไม้'), 'Spears': ('spear', 'หอก'), 'Quarterstaves': ('quarterstaff', 'quarterstave'), 'Flails': ('flail',),
         'Talismans': ('talisman',), 'Daggers': ('dagger', 'มีด'), 'Tower_Shields': ('tower shield', 'shield', 'โล่'), 'Targes': ('targe', 'shield', 'โล่'), 'Bucklers': ('buckler', 'shield', 'โล่'),
         'Crest_Shields': ('crest shield', 'shield', 'โล่'), 'One_Hand_Maces': ('one hand mace', 'mace', 'กระบอง'), 'Two_Hand_Maces': ('two hand mace', 'mace', 'กระบอง'), 'One_Hand_Swords': ('one hand sword', 'sword', 'ดาบ'),
         'Two_Hand_Swords': ('two hand sword', 'sword', 'ดาบ'), 'One_Hand_Axes': ('one hand axe', 'axe', 'ขวาน'), 'Two_Hand_Axes': ('two hand axe', 'axe', 'ขวาน'), 'Ruby': ('jewel', 'จิวเวล'), 'Emerald': ('jewel', 'จิวเวล'),
         'Sapphire': ('jewel', 'จิวเวล'), 'Diamond': ('jewel', 'จิวเวล')}
ANY = 'any', 'all', 'ทุกชนิด', 'ทั่วไป'


@dataclass
class Step:
    do: str
    uses: list = field(default_factory=list)
    fails: str = ''
    at: str = ''                # the time in the clip


@dataclass
class Guide:
    title: str
    source: str = ''            # address of a clip or path of a note
    author: str = ''
    patch: str = ''
    trust: str = 'new'          # one of TRUST
    bases: list = field(default_factory=list)
    level: int = 0
    mods: list = field(default_factory=list)
    added: str = ''             # day and league
    by: str = ''
    steps: list = field(default_factory=list)
    stops: list = field(default_factory=list)
    notes: str = ''
    file: str = ''              # its name in the folder; '' when it is not saved yet

    @property
    def clip(self):
        m = CLIP.search(self.source)
        return m[1] if m else ''

    def link(self, at=''):
        """Address of the moment in the clip, or the source itself."""
        if not self.clip:
            return self.source
        parts = [int(p) for p in at.split(':')] if at else [0]
        s = sum(p * 60 ** n for n, p in enumerate(reversed(parts)))
        return f'https://www.youtube.com/watch?v={self.clip}' + (f'&t={s}s' if s else '')


def parse(text, file=''):
    """Guide from the text of a file. Anything is a guide, if only one with a title and notes."""
    g, part, lines, notes = Guide('', file=file), '', text.replace('\r', '').lstrip('\ufeff').split('\n'), []
    names = {v.lower(): k for k, v in FIELDS.items()}
    for line in lines:
        s = line.strip()
        head = re.match(r'(#+)\s*(.*)', s)
        if head and len(head[1]) == 1 and not g.title:
            g.title = head[2].strip()
            continue
        if head:
            part = head[2].strip()
            if part not in (STEPS, STOPS, NOTES):
                notes.append(line)
            continue
        if not part:
            name, _, value = s.lstrip('-* ').partition(':')
            k, value = names.get(name.strip().lower()), value.strip()
            if k in ('bases', 'mods'):
                setattr(g, k, [v.strip() for v in re.split(r'\s*;\s*' if k == 'mods' or ';' in value else r'\s*,\s*', value) if v.strip()])
            elif k == 'level':
                g.level = int(m[0]) if (m := re.search(r'\d+', value)) else 0
            elif k == 'trust':
                g.trust = next((t for t, word in TRUST.items() if word == value or t == value), 'new')
            elif k:
                setattr(g, k, value)
            elif s:
                notes.append(line)
        elif part == STEPS and s:
            own = re.match(r'(?:[-*]\s*)?(' + USES + '|' + FAILS + r')\s*:\s*(.*)', s)
            if own and g.steps:
                if own[1] == USES:
                    g.steps[-1].uses = [v.strip() for v in re.split(r'\s*[,+]\s*', own[2]) if v.strip()]
                else:
                    g.steps[-1].fails = own[2]
            elif re.match(r'\d+[.)]|[-*]\s', s) or not g.steps:
                do = re.sub(r'^(?:\d+[.)]|[-*])\s*', '', s)
                at = TIME.search(do)
                g.steps.append(Step(TIME.sub('', do).strip(), at=at[1] if at else ''))
            else:
                g.steps[-1].do += ' ' + s
        elif part == STOPS and s:
            g.stops.append(re.sub(r'^(?:\d+[.)]|[-*])\s*', '', s))
        elif part not in (STEPS, STOPS):
            notes.append(line)
    g.notes = '\n'.join(notes).strip()
    g.title = g.title or file.rsplit('.', 1)[0] or 'ไม่มีชื่อ'
    return g


def write(g):
    """The text of a guide's file; parse() gives the same guide back."""
    out = [f'# {g.title}', '']
    for k, name in FIELDS.items():
        v = getattr(g, k)
        v = TRUST[v] if k == 'trust' else '; '.join(v) if k == 'mods' else ', '.join(v) if k == 'bases' else str(v or '')
        out.append(f'{name}: {v}'.rstrip())
    out += ['', f'## {STEPS}', '']
    for n, s in enumerate(g.steps, 1):
        out.append(f'{n}. ' + (f'[{s.at}] ' if s.at else '') + s.do)
        out += [f'   {USES}: {", ".join(s.uses)}'] * bool(s.uses) + [f'   {FAILS}: {s.fails}'] * bool(s.fails)
    out += ['', f'## {STOPS}', ''] + [f'- {s}' for s in g.stops] + ['', f'## {NOTES}', '', g.notes]
    return '\n'.join(out).rstrip() + '\n'


class Shelf:
    """The folder with all guides."""

    def __init__(self):
        self.known = {}             # name of a file -> (time of its last change, size, Guide)

    @staticmethod
    def folder():
        return paths.data('brain', 'x').parent

    def all(self):
        """[Guide], read anew where a file has changed."""
        seen = {}
        for f in sorted(self.folder().glob('*.md')):
            try:
                about = f.stat()
                old = self.known.get(f.name)
                seen[f.name] = old if old and old[:2] == (about.st_mtime_ns, about.st_size) else (about.st_mtime_ns, about.st_size, parse(f.read_text(encoding='utf-8', errors='replace'), f.name))
            except OSError:         # just being written by another program, or gone
                continue
        self.known = seen
        return [g for *_, g in seen.values()]

    def text(self, file):
        return (self.folder() / file).read_text(encoding='utf-8', errors='replace')

    def save(self, text, file=''):
        """Write the text of a guide; returns the name of its file. A new one is named after its title."""
        if not file:
            stem = ' '.join(re.sub(r'[<>:"/\\|?*\x00-\x1f]+', ' ', parse(text).title).split()).strip(' .')[:80] or 'guide'
            if re.fullmatch(r'(?i)con|prn|aux|nul|com\d|lpt\d', stem):
                stem += '_'
            file, n = f'{stem}.md', 2
            while (self.folder() / file).exists():
                file, n = f'{stem} ({n}).md', n + 1
        paths.save(self.folder() / file, text.encode('utf-8'))
        return file

    def remove(self, file):
        """Not deleted, only put aside."""
        to = paths.data('brain', 'ลบแล้ว', f'{time.strftime("%Y-%m-%d %H%M%S")} {file}')
        (self.folder() / file).replace(to)
        return to


# what a guide says, compared with what is known

def proper(text, names):
    """The name in the game of something a guide calls 'Orb of Regal (Greater)' or 'perfect exalt', or None."""
    plain = ' '.join(re.sub(r'[^\w\s\']', ' ', text).split())
    m = names.find(plain)
    if m and m.exact:
        return m.name
    grade = next((g for g in ('Lesser', 'Greater', 'Perfect') if re.search(rf'(?i)\b{g}\b', plain)), '')
    bare = ' '.join(re.sub(r'(?i)\b(?:lesser|greater|perfect)\b', ' ', plain).split())
    known = SLANG.get(bare.lower()) or SLANG.get(re.sub(r'(?i)\s*orbs?$', '', bare).lower())
    if known:
        whole = f'{grade} {known}'.strip()
        return whole if whole in names.listed else known
    best = process.extractOne(plain, names.listed, scorer=fuzz.token_sort_ratio, processor=str.lower, score_cutoff=87)
    return best[0] if best else m.name if m else None


def tidy(g, names):
    """The guide with the names of the game in place of what the things were called."""
    return replace(g, bases=[proper(b, names) or b for b in g.bases], steps=[replace(s, uses=[proper(u, names) or u for u in s.uses]) for s in g.steps])


def fits(g, base):
    """How well a guide goes with a base type: 2 for its name, 1 for its kind of item or for all of them, 0 for not at all."""
    if any(key(b) == key(base.name) for b in g.bases):
        return 2
    kind = next((k for k in KINDS if base.page == k or base.page.startswith(k + '_')), '')
    said = [b.lower().strip() for b in g.bases]
    if any(w in ANY for w in said):
        return 1
    return int(any(word == s or word + 's' == s or s == kind.lower().replace('_', ' ') or s.startswith(word) and '(' in s for s in said for word in KINDS.get(kind, ())))


def same_mod(said, mod):
    """Does this line of a guide mean that modifier?"""
    def words(t):
        return ' '.join(re.sub(r'[^a-z\u0e01-\u0e4e]+', ' ', t.lower()).split())
    return any(fuzz.token_set_ratio(words(said), words(t)) >= 90 and len(words(said)) > 2 for t in (mod.text, mod.thai) if t)


def related(guides, base, mods):
    """[(points, Guide)]: those that may help with this item, the best ones first."""
    out = []
    for g in guides:
        fit = fits(g, base)
        if fit:
            hits = sum(any(same_mod(said, m) for said in g.mods) for m in mods)
            out.append((4 * fit + 2 * hits + {'proven': 2, 'new': 0, 'doubtful': -3}[g.trust] - 2 * old(g), g))
    return sorted(out, key=lambda x: -x[0])


def old(g):
    """Is it for an earlier version of the game?"""
    m = re.search(r'(\d+)\.(\d+)', g.patch)
    return bool(m) and (int(m[1]), int(m[2])) < VERSION


def cite(guides, uses):
    """[(Guide, number of its step, Step)] of the steps that use the same things as one step of a plan."""
    return [(g, n, s) for g in guides for n, s in enumerate(g.steps, 1) if set(uses) & set(s.uses)]


def doubts(g, names, bases, gear=None):
    """[text]: what in a guide does not go with what is known about the game."""
    out = [f'ไม่รู้จักของชื่อ "{u}"' for s in g.steps for u in s.uses if not proper(u, names)]
    out += [f'ไม่รู้จักฐานหรือชนิดไอเทม "{b}"' for b in g.bases if b not in bases and b.lower() not in ANY and not any(b.lower().startswith(w) or b.lower() == k.lower().replace('_', ' ') for k, words in KINDS.items() for w in words)]
    if gear:
        out += [f'mod "{m}" ไม่อยู่ในรายการของ {gear.base.name}' for m in g.mods if not any(same_mod(m, own) for own in gear.mods)]
    if old(g):
        out.append(f'ทำไว้สำหรับแพตช์ {g.patch} ซึ่งเก่ากว่าตัวเกมตอนนี้')
    if not g.steps:
        out.append('ยังไม่มีขั้นตอน')
    return list(dict.fromkeys(out))
