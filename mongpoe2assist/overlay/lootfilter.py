"""How the player's loot filter paints unique items. The filter is only read, never changed.

An unidentified unique shows nothing but its base type, so only the colours of its label tell it from a worthless item of
the same base.  Most filters keep the game's orange for uniques; the best ones may be painted in another way.
"""
import pathlib
import re
from typing import NamedTuple

from ..core import game

NEAR = 48                       # per colour channel: letters on the screen are blended with what is behind them
DARK = 110                      # a label without a colour of its own is black, and what is behind it shines through a little
UNIQUE = (175, 96, 37), None    # (text, background) as the game itself paints them (RGB)
OTHERS = frozenset((c, None) for c in ((200, 200, 200), (136, 136, 255), (255, 255, 119), (170, 158, 130)))         # normal, magic, rare, currency
ONLY = {(o, 'unique') for o in ('', '=', '==', '>=')} | {('>', 'rare')}         # conditions on the rarity that nothing but a unique meets
LOOSE = re.compile('Tablet|Relic|Jewel|Charm|Flask')        # classes of items that can be unique, though filters do not always ask for the rarity


def files():
    """The filters on this computer, the one changed last first. Those followed on the website lie in a folder of their own."""
    try:
        found = [*game.folder().glob('*.filter'), *(f for f in game.folder().glob('OnlineFilters/*') if f.is_file())]
        return sorted(found, key=lambda f: -f.stat().st_mtime)
    except (OSError, AttributeError):
        return []


def used():
    """The filter the game uses: a file, or None when it uses none. When that is not to be found out, the one changed last."""
    name = re.search('^item_filter=(.*)$', game.settings(), re.M)
    if name and not name[1].strip():
        return None
    some, name = files(), name and pathlib.PureWindowsPath(name[1].strip()).name
    return next((f for f in some if name in (f.name, f.stem)), some[0] if some else None)


class Styles(NamedTuple):
    """Colours a filter gives, as (text, background or None) in RGB."""
    uniques: frozenset = frozenset()        # with a third part: the base types it is meant for, or None for all
    others: frozenset = OTHERS              # of things that are no uniques


def _colour(text):
    w = (text or '').split()[:3]
    return tuple(map(int, w)) if len(w) == 3 and all(re.fullmatch('[0-9]{1,3}', v) and int(v) < 256 for v in w) else None


def _bases(text):
    """(is it the whole name?, names) of a condition such as `BaseType == "Heavy Belt" "Ring"`."""
    return text.startswith('=='), tuple(a or b for a, b in re.findall(r'"([^"]+)"|([^\s"=]+)', text))


def styles(text):
    uniques, others = set(), set(OTHERS)
    for block in re.split(r'^\s*(?:Show|Hide|Minimal)\b', re.sub('#.*', '', text), flags=re.M)[1:]:
        rule = dict(re.findall(r'^\s*(\w+)[ \t]*(.*?)\s*$', block, re.M))
        ink, paper, bases = _colour(rule.get('SetTextColor')), _colour(rule.get('SetBackgroundColor')), rule.get('BaseType')
        rarity = re.fullmatch(r'([<>=!]*)\s*"?(\w+)"?', rule.get('Rarity', '').lower())
        if ink and rarity and rarity.groups() in ONLY:
            uniques.add((ink, paper, bases and _bases(bases)))
        elif ink and ('Rarity' in rule or not bases and LOOSE.search(rule.get('Class', 'Tablet'))):         # the rest is currency, gems, keys: never mistaken for a unique
            others.add((ink, paper))
    return Styles(frozenset(uniques), frozenset(others))


def load(name='auto'):
    """Styles of a filter by file name; '' takes none, 'auto' the one the game uses, and so does the name of a file that is gone."""
    f = (next((f for f in files() if f.name == name), None) or used()) if name else None
    try:
        return styles(f.read_text(encoding='utf-8-sig', errors='replace')) if f else Styles()
    except OSError:
        return Styles()


def _apart(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def near(a, b):
    """May these be the same colour?"""
    return _apart(a, b) < NEAR


def _far(ink, paper, style):
    """How far the colours of a label are from a style: the largest difference in red, green or blue."""
    return max(_apart(ink, style[0]), _apart(paper, style[1]) if style[1] else 0 if max(paper) < DARK else 255)


def _meant(base, bases):
    return not bases or (base in bases[1] if bases[0] else any(b in base for b in bases[1]))


def orange(c):
    """The colour the game itself gives to uniques, bright or dim."""
    r, g, b = c
    return r > 120 and .38 * r < g < .68 * r and b < .5 * r and b < .75 * g


def unique(ink, paper, base='', painted=Styles()):
    """Is a label with these colours (BGR, as measured) and the name of this base type that of a unique?"""
    ink, paper = ink[::-1], paper[::-1]
    known = min((_far(ink, paper, s) for s in painted.uniques if _meant(base, s[2])), default=255)
    other = min(_far(ink, paper, s) for s in painted.others)
    if other < NEAR and other <= known and other < _far(ink, paper, UNIQUE):        # something else is painted just like this
        return False
    return known < NEAR or orange(ink) and max(paper) < DARK or orange(paper)
