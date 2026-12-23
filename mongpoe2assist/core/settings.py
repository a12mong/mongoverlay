"""What the player has chosen, kept in data/settings.json. Anything there that makes no sense falls back to the default."""
import json
from dataclasses import asdict, dataclass, fields

from . import paths, screen

CHOICES = {'unit': ('auto', 'ex', 'div', 'chaos'), 'language': ('auto', 'en', 'th'), 'helper': ('auto', 'agy', 'claude', 'gemini'), 'key': ('', *screen.KEYS), 'key2': ('', *screen.KEYS)}
RANGES = {'least': (0, 1e5), 'shine': (0, 1e6), 'stay': (1, 60)}


@dataclass
class Settings:
    league: str = ''            # '' is the current one
    unit: str = 'auto'          # of prices: Exalted Orbs, from one Divine Orb on Divine Orbs
    language: str = 'auto'      # of the game
    key: str = 'alt'            # each press of one of these is one look at the screen; '' is no key
    key2: str = 'f6'
    behind: bool = True         # keys that no other program has much use for also work while another one is in front
    copy: bool = True           # the game's own copy key, Ctrl+C on an item, brings its price at once
    ground: bool = True         # what to look for
    ritual: bool = True
    stash: bool = True          # prices in the open stash tab and the inventory
    runeshape: bool = True
    rumours: bool = True
    least: float = 1.           # ex; cheaper things on the ground, in the stash and in the inventory get no tag
    shine: float = 25.          # ex; from here on a thing stands out, is listed and heard
    stay: float = 5.            # s that tags stay on the ground
    names: bool = False         # the name that was read stands beside each price of the Expedition
    sound: bool = True
    files: bool = True          # the game's own settings file and the loot filters are opened, to know colours and keys; they are never changed
    filter: str = 'auto'        # loot filter whose colours tell uniques: 'auto' the one the game uses, '' none, or a file name
    helper: str = 'auto'        # which model turns notes into guides
    place: str = ''             # size and place of the window when it was last closed


def _fits(name, v, default):
    if isinstance(default, bool):
        return isinstance(v, bool)
    if isinstance(default, float):
        low, high = RANGES[name]
        return isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high
    return isinstance(v, str) and len(v) < 200 and v in CHOICES.get(name, (v,))


def load():
    s = Settings()
    try:
        saved = json.loads(paths.data('settings.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return s
    if isinstance(saved, dict):
        for f in fields(s):
            if f.name in saved and _fits(f.name, saved[f.name], f.default):
                setattr(s, f.name, type(f.default)(saved[f.name]))
    return s


def save(s):
    paths.save(paths.data('settings.json'), json.dumps(asdict(s), ensure_ascii=False, indent=1).encode())
