"""The rules this program keeps towards the game and its makers, looked up in its source: who breaks one of them by mistake hears of it here.

An account may be closed for breaking them, so a change of these tests needs a better reason than that they fail.
The idea is taken from test/rules.test.ts of Affixsmith, see THIRD_PARTY.md.
"""
import ast
import pathlib
import re
import unittest

from . import helper  # noqa: F401  (it sets the data folder)
import mongpoe2assist
from mongpoe2assist.core import prices
from mongpoe2assist.craft import sources
from mongpoe2assist.overlay import rumours
from mongpoe2assist.ui.window import READS_NOTE

PACKAGE = pathlib.Path(mongpoe2assist.__file__).parent
# sending keys, clicks and messages, listening in on the keyboard, touching the game's process, and the trade site's search and what it takes to use it as somebody
NEVER = ('SendInput', 'keybd_event', 'mouse_event', 'PostMessage', 'SendMessage', 'SetCursorPos', 'SetWindowsHookEx', 'SetWinEventHook', 'OpenProcess', 'ReadProcessMemory', 'WriteProcessMemory',
         'pyautogui', 'pynput', 'api/trade', 'Cookie', 'POESESSID', 'Authorization')
NETWORK = {'http', 'ssl', 'socket', 'urllib.request', 'ftplib', 'smtplib', 'requests', 'httpx', 'aiohttp', 'websockets'}
SERVER = r'(?<![\w.-])(?:[a-z0-9-]+\.)+(?:com|net|org|io|gg|tv|tw|ninja|dev|app|info|cloud|xyz|ai|co|me|ru|cn|th|site|online|us|uk|eu|de|be)(?::\d+)?(?![\w-])'         # what looks like the name of a server, wherever it stands
LOOKS = {'screen': {'see', 'grab'}, 'capture': {'picture', 'ready', 'Camera'}, 'clipboard': {'read', 'text'}}           # by module: what looks at the screen or the clipboard


def code(text):
    """A source without its comments and docstrings: they may speak of what is not done."""
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and ast.get_docstring(node, False) is not None:
            node.body = node.body[1:] or [ast.Pass()]
    return ast.unparse(tree)


CODE = {f.relative_to(PACKAGE).as_posix(): code(f.read_text(encoding='utf-8')) for f in sorted(PACKAGE.rglob('*.py'))}


def where(pattern, some=CODE):
    """{file: how often} for what stands in the code, whether in capitals or not."""
    return {f: n for f, text in some.items() if (n := len(re.findall(pattern, text, re.I)))}


def strings():
    """All texts in the code."""
    return [n.value for text in CODE.values() for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def given(name, n=0, some=CODE):
    """{(file, what stands there as number n in the brackets)} for all calls of something with this name."""
    return {(f, ast.unparse(c.args[n])) for f, text in some.items() for c in ast.walk(ast.parse(text)) if isinstance(c, ast.Call) and ast.unparse(c.func).split('.')[-1] == name and len(c.args) > n}


def hidden(some=CODE):
    """[(file, import)] that would keep a look, or a connection, from being seen here: a function of LOOKS by its bare name, or one of these modules or Site by another name."""
    out = []
    for f, text in some.items():
        for n in ast.walk(ast.parse(text)):
            for a in n.names if isinstance(n, (ast.Import, ast.ImportFrom)) else ():
                source = n.module.split('.')[-1] if isinstance(n, ast.ImportFrom) and n.module else ''
                if a.name in {*LOOKS.get(source, ()), '*'} or a.asname and a.name.split('.')[-1] in {*LOOKS, 'Site'}:
                    out.append((f, ast.unparse(n)))
    return out


class Rules(unittest.TestCase):
    def test_this_test_sees_what_it_looks_for(self):
        some = {'a.py': code('"""SendInput"""\n# SendInput\ndef f():\n    "SendInput"\n    return g("sendinput", user32.SendInput)  # SendInput\n'), 'b.py': 'pass'}
        self.assertEqual(where('SendInput', some), {'a.py': 2})
        self.assertGreater(len(CODE), 30)
        self.assertEqual(where(r'\bdef _watch\('), {'overlay/engine.py': 1})
        for line, seen in (('from .core.screen import grab', 1), ('from ..core.clipboard import text as peek', 1), ('from ..core import screen as eyes', 1), ('from .capture import *', 1), ('import mongpoe2assist.core.screen as s', 1),
                           ('from ..core.prices import Site as Door', 1), ('from ..core import capture, clipboard, screen', 0), ('from ..core.screen import user32', 0), ('from ..core.prices import Site, SiteError', 0), ('import numpy as np', 0)):
            self.assertEqual(len(hidden({'a.py': line})), seen, line)
        self.assertEqual(given('Site', 0, {'a.py': "a.Site('evil.example.com:8443', 3)\nSite(HOST)\nSite()"}), {('a.py', "'evil.example.com:8443'"), ('a.py', 'HOST')})

    def test_nothing_is_hidden_from_it(self):
        """What looks at the screen or the clipboard is called with the name of its module, and so is what the tests below count."""
        self.assertEqual(hidden(), [])

    def test_the_game_is_never_touched(self):
        """No input, no hook, no look into its memory, and nothing that only the makers' own programs may ask for. None of these words is in use, not even for something harmless."""
        self.assertEqual({w: found for w in NEVER if (found := where(re.escape(w)))}, {})

    def test_nothing_is_written_into_its_folders(self):
        """Its settings and the loot filters are read, in two files."""
        self.assertEqual(where(r'\bgame\.folder\('), {'overlay/lootfilter.py': 2})
        for f in 'core/game.py', 'overlay/lootfilter.py':
            self.assertEqual(where(r'\bopen\(|write|unlink|rename|replace\(|mkdir|\bsave\(|touch\(', {f: CODE[f]}), {}, f)

    def test_one_door_to_the_internet(self):
        users = {f: used for f, text in CODE.items() if (used := {n for node in ast.walk(ast.parse(text)) for n in self.modules(node)} & NETWORK)}
        self.assertEqual(users, {'core/prices.py': {'http', 'ssl'}})
        self.assertEqual((where(r'HTTPS?Connection\('), where(r'HTTPSConnection\('), where('urlopen|urlretrieve')), ({'core/prices.py': 1}, {'core/prices.py': 1}, {}))

    @staticmethod
    def modules(node):
        """What an import brings in: the first part of its name and the whole."""
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module, *(f'{node.module}.{a.name}' for a in node.names)] if isinstance(node, ast.ImportFrom) and not node.level else []
        return {n.split('.')[0] for n in names if not n.startswith('urllib')} | set(names)

    def test_who_is_asked(self):
        """The program talks to these and to nobody else. README.md tells the player so, the note in the window (READS_NOTE) names those that send something for the game, and THIRD_PARTY.md says under what terms."""
        self.assertEqual((prices.HOST, prices.ICON_HOSTS, rumours.HOST, sources.POE2DB, sources.COE), ('poe.ninja', ('assets.poe.ninja', 'web.poecdn.com'), 'docs.google.com', 'poe2db.tw', 'www.craftofexile.com'))
        # every connection there is, and whom it is made to. YouTube is asked for the title of a clip that the player has added
        self.assertEqual(given('Site') | given('sites'), {('core/prices.py', 'HOST'), ('core/icons.py', 'host'), ('overlay/rumours.py', 'HOST'), ('craft/sources.py', 'host'), ('brain/jobs.py', "'www.youtube.com'")})
        self.assertEqual(given('_get', 1), {('craft/sources.py', 'POE2DB'), ('craft/sources.py', 'COE')})          # the `host` of craft/sources.py
        self.assertEqual(where(r'\bfor host in '), where(r'\bfor host in ICON_HOSTS:'))           # and that of core/icons.py

    def test_the_player_is_told_who_is_asked(self):
        for host in prices.HOST, *prices.ICON_HOSTS, sources.POE2DB, sources.COE, 'www.youtube.com':
            self.assertIn('.'.join(host.split('.')[-2:]), READS_NOTE)
        self.assertIn('Google Sheets', READS_NOTE)          # rumours.HOST

    def test_which_pages_it_names(self):
        """The first four are only opened in the player's own browser, when a link or a button is pressed, or named to the model that is to sum up a clip. The last one stands in the command with which the player installs gemini-api (ui/brain.py)."""
        pages = {'poe2db.tw', 'www.craftofexile.com', 'www.youtube.com', 'pathofexile2.com', 'raw.githubusercontent.com'}
        self.assertEqual({h for s in strings() for h in re.findall(r'https?://([\w.:-]+)', s)}, pages)
        # and no text names any other server, in whatever way it may be meant. The window says 'craftofexile.com'
        self.assertEqual({h for s in strings() for h in re.findall(SERVER, s)}, {*pages, prices.HOST, *prices.ICON_HOSTS, rumours.HOST, 'craftofexile.com'})
        self.assertEqual(where(r'pathofexile2\.com'), {'craft/trade.py': 1})          # an address for the browser is made there, and nothing else

    def test_one_look_at_the_screen_for_a_press(self):
        """There is one place where a press leads to a picture. The program never looks by itself."""
        self.assertEqual((where(r'\bscreen\.see\b'), where(r'\bscreen\.grab\b')), ({'overlay/engine.py': 1}, {}))
        self.assertEqual((where(r'\bcapture\.picture\b'), where(r'\bcapture\.ready\b'), where(r'\bBitBlt\(')), ({'core/screen.py': 1}, {'overlay/engine.py': 1}, {'core/screen.py': 1}))
        # within their own modules: only see() makes use of grab(), and only picture() of a Camera
        self.assertEqual((where(r'(?<!def )(?<![\w.])(?:see|grab)\('), where(r'(?<!def )\b(?:shoot|Camera)\('), where(r'(?<!def )(?<![\w.])picture\(', {'capture': CODE['core/capture.py']})), ({'core/screen.py': 1}, {'core/capture.py': 2}, {}))
        self.assertEqual(where(r'ImageGrab|PrintWindow|\bmss\b'), {})

    def test_one_look_at_the_clipboard_for_a_press(self):
        """When the player pastes, and when the player copies something in the game."""
        self.assertEqual((where(r'\bclipboard\.read\b'), where(r'\bclipboard\.text\b')), ({'app.py': 1}, {'overlay/engine.py': 1}))
        self.assertEqual((where(r'\bGetClipboardData\('), where('clipboard_get|selection_get')), ({'core/clipboard.py': 1}, {}))
        self.assertEqual((where(r'(?<!def )\b_raw\('), where(r'(?<!def )(?<![\w.])(?:read|text)\(', {'clipboard': CODE['core/clipboard.py']})), ({'core/clipboard.py': 4}, {}))          # text() asks for the text, read() for two kinds of pictures and the text

    def test_what_is_put_on_the_clipboard(self):
        """The commands that set up gemini-api, each when the player presses the button beside it (ui/brain.py), and a plan, when the player presses the button above it (ui/craft.py). It is emptied for that and then filled."""
        self.assertEqual((where(r'\bclipboard_append\('), where(r'\bclipboard_clear\('), where('SetClipboardData|EmptyClipboard|selection_own')), ({'ui/brain.py': 1, 'ui/craft.py': 1}, {'ui/brain.py': 1, 'ui/craft.py': 1}, {}))


if __name__ == '__main__':
    unittest.main()
