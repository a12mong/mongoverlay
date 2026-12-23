"""The game's own copy key, Ctrl+C: how it is noticed, what is read for it, and what the player sees then. The clipboard of this computer is left alone."""
import ctypes
import json
import math
import pathlib
import subprocess
import sys
import threading
import time
import unittest
from ctypes import wintypes
from unittest import mock

from . import helper, test_app, test_craft_window, test_overlay
from .test_craft_item import MODS, WORDS, copy
from mongpoe2assist.core import clipboard, screen, settings
from mongpoe2assist.overlay import engine
from mongpoe2assist.overlay.engine import Seen
from mongpoe2assist.overlay.scan import Look
from mongpoe2assist.ui import window

ORBS = copy('Divine Orb', 'Stack Size: 3/10', 'What it does', rarity='Currency')
RING = copy('Doom Grip\nSapphire Ring', 'Requires: Level 64', 'Item Level: 82', '+25% to Cold Resistance (implicit)', MODS[0][2])
RIDDLE = copy('Heavy Belt', 'Item Level: 80', 'Unidentified', rarity='Unique')


def only_its_own(kind):
    """The tests that a class has from another one are run there."""
    for name in [n for n in dir(kind) if n.startswith('test_') and n not in vars(kind)]:
        setattr(kind, name, None)
    return kind


class Rounds(unittest.TestCase):
    """The watcher of the keys, one round after the other. The keys, the clock and the clipboard are pretended."""

    def setUp(self):
        self.news, self.now, self.down, self.count, self.reads, self.asked, self.whose = [], 100., set(), 7, 0, set(), []
        self.front, self.mine, self.text = True, True, lambda: f'text {self.count}'
        self.settings = settings.Settings()
        for where, name, f in ((screen, 'down', lambda vk: (self.asked.add(vk), vk in self.down)[1]), (screen, 'game', lambda: test_overlay.GAME), (screen, 'in_front', lambda w: self.front),
                               (screen, 'Pads', test_overlay.Pads), (screen, 'Wheel', test_overlay.Wheel), (clipboard, 'counter', lambda: self.count), (clipboard, 'put_by', lambda hwnd: (self.whose.append(hwnd), self.mine)[1]),
                               (clipboard, 'text', self.read), (engine.time, 'perf_counter', lambda: self.now)):
            p = mock.patch.object(where, name, f)
            p.start()
            self.addCleanup(p.stop)

    def put(self, item):
        self.news.append(item)

    def read(self):
        self.reads += 1
        return self.text()

    def play(self, *rounds):
        """What was copied, and how often the clipboard was read. Each round: the keys that are down, and how many changes of the clipboard there were since the last one."""
        self.news, self.reads, self.engine, script = [], 0, engine.Engine(self.settings, self), iter(rounds)

        def wait(seconds):
            keys, more = next(script, (None, 0))
            self.now, self.down, self.count = self.now + seconds, {screen.KEYS[k] for k in (keys or '').split('+') if k}, self.count + more
            return keys is None
        self.engine.over = mock.Mock(wait=wait)
        self.engine._watch()
        return [v for what, v in self.news if what == 'copied'], self.reads

    def test_one_press_is_one_look_at_the_clipboard(self):
        press = [('', 0), ('ctrl', 0), ('ctrl+c', 0), ('ctrl+c', 0), ('ctrl+c', 5), *[('ctrl+c', 0)] * 99, ('ctrl', 0)]
        self.assertEqual(self.play(*press), (['text 12'], 1))           # held down: still one press
        self.assertEqual(self.whose, [test_overlay.GAME.hwnd])          # it is the game that has to have put it there
        self.assertEqual(self.play(*press, *press[1:]), (['text 17', 'text 22'], 2))
        self.text = lambda: ORBS
        self.assertEqual(self.play(*press, *press[1:]), ([ORBS] * 2, 2))            # the same thing once more is as good as the first time

    def test_the_game_is_faster_than_we_are(self):
        """The key is noticed a little late: by then the game may have copied already."""
        self.assertEqual(self.play(('ctrl', 0), ('ctrl+c', 5), *[('', 0)] * 60), (['text 12'], 1))

    def test_key_and_copy_in_the_middle_of_a_round(self):
        """The clipboard is asked about first and then the key: what comes between these two is seen in the same round, or it would count as something from before the press."""
        def asked(answer):
            if self.now > 100.02 and not come:
                come.append(True)
                self.down.add(screen.KEYS['c'])
                self.count += 5
            return answer
        come = []
        with mock.patch.object(clipboard, 'counter', lambda: asked(self.count)), mock.patch.object(screen, 'down', lambda vk: asked(vk in self.down) if vk == screen.KEYS['c'] else vk in self.down):
            self.assertEqual(self.play(('ctrl', 0), ('ctrl', 0), *[('ctrl+c', 0)] * 60), (['text 12'], 1))

    def test_nothing_is_read_before_the_game_is_done(self):
        self.assertEqual(self.play(('ctrl', 0), ('ctrl+c', 1), ('ctrl+c', 1), ('ctrl+c', 0), ('ctrl+c', 3), *[('', 0)] * 60), (['text 12'], 1))
        self.assertEqual(self.play(('ctrl', 0), ('ctrl+c', 0), ('ctrl+c', 5), ('ctrl+c', 0)), ([], 0))
        self.assertEqual(self.play(('ctrl', 0), *[('ctrl+c', 1)] * 70)[1], 1)            # but nobody waits for ever

    def test_nothing_was_copied(self):
        self.assertEqual(self.play(('ctrl', 0), *[('ctrl+c', 0)] * 48), ([], 0))
        late = [('', 0)] * 5 + [('', 5)] + [('', 0)] * 60           # what comes later belongs to nobody's press
        self.assertEqual(self.play(('ctrl', 0), *[('ctrl+c', 0)] * 52, *late), ([None], 0))

    def test_what_is_not_the_copy_key(self):
        end = [('', 5)] + [('', 0)] * 60
        for keys in ('c',), ('ctrl', 'ctrl+shift+c'), ('c', 'ctrl+c'), ('ctrl',), ('ctrl+v',):          # with a C that is held already nothing is pressed
            self.assertEqual(self.play(('', 0), *[(k, 0) for k in keys], *end), ([], 0), keys)
        self.front = False
        self.assertEqual(self.play(('ctrl', 0), ('ctrl+c', 0), *end), ([], 0))
        self.front, self.settings.copy = True, False
        self.asked.clear()
        self.assertEqual(self.play(('ctrl', 0), ('ctrl+c', 0), *end), ([], 0))
        self.assertNotIn(screen.KEYS['c'], self.asked)

    def test_the_player_is_elsewhere_by_then(self):
        there = iter([True])            # when the key is pressed, and then no more
        with mock.patch.object(screen, 'in_front', lambda w: next(there, False)), mock.patch.object(clipboard, 'put_by') as asked:
            self.assertEqual((self.play(('ctrl', 0), ('ctrl+c', 5), *[('', 0)] * 60), asked.called), (([], 0), False))

    def test_who_has_put_it_there(self):
        """What another program copies at the same moment is not read. Windows does not always know who it was: then it has to look like an item."""
        press = ('ctrl', 0), ('ctrl+c', 5), ('', 0), ('', 0), ('', 0)
        for self.mine, text, want in ((False, ORBS, ([''], 0)), (None, ORBS, ([ORBS], 1)), (None, 'a password', ([], 1)), (True, 'from the chat', (['from the chat'], 1)),
                                      (True, None, ([''], 1)), (True, '', ([None], 1))):
            self.text = lambda: text
            self.assertEqual(self.play(*press), want, (self.mine, text))

    def test_with_alt_it_is_no_look_at_the_screen(self):
        """Alt is the key for a look, unless Ctrl is held: Ctrl+Alt+C copies, too, with more in it."""
        rest = ('', 0), ('', 0), ('', 0)
        for rounds, looks in (((('ctrl', 0), ('ctrl+alt', 0), ('ctrl+alt+c', 5), ('ctrl+alt', 0), ('alt', 0)), 0), ((('ctrl+alt', 0), ('ctrl+alt+c', 5)), 0),
                              ((('alt', 0),), 1), ((('ctrl', 0), ('', 0), ('alt', 0)), 1)):
            self.assertEqual(self.play(('', 0), *rounds, *rest)[0], [f'text {self.count}'] * (not looks), rounds)
            self.assertEqual([self.engine.jobs.get_nowait()[0] for _ in range(self.engine.jobs.qsize())], ['look'] * looks, rounds)
        for keys, alone in ('alt', True), ('f6', False), ('alt+f6', False):         # only a look for Alt alone is given up when Ctrl follows
            self.play(('', 0), (keys, 0))
            self.assertEqual(self.engine.jobs.get_nowait()[1][2] < math.inf, alone, keys)
        self.settings.key = 'c'
        for keys, looks in ('ctrl+c', 0), ('c', 1):
            self.play(('', 0), (keys, 0))
            self.assertEqual(self.engine.jobs.qsize(), looks, keys)


@only_its_own
class Together(test_overlay.Keys):
    """The same with both threads at work."""

    def setUp(self):
        self.count = 7
        for name, f in ('counter', lambda: self.count), ('put_by', lambda hwnd: True), ('text', lambda: ORBS):
            p = mock.patch.object(clipboard, name, f)
            p.start()
            self.addCleanup(p.stop)
        super().setUp()

    def test_alt_before_ctrl(self):
        """Two keys are never pressed at the same moment. The picture for Alt waits for the labels, and by then it is clear what the player wants."""
        engine.LABELS = .5
        for held, want in (('alt', 'ctrl', 'c'), (0, [ORBS])), (('alt',), (1, [])):
            self.grabs.clear(), self.news.clear()
            for key in held:
                self.pressed.add(screen.KEYS[key])
                time.sleep(.08)
            self.count += len(held) > 2
            time.sleep(.1)
            self.pressed.clear()
            time.sleep(.8)
            self.assertEqual((len(self.grabs), [v for n, v in self.news if n == 'copied']), want)
            self.assertEqual('clear' in [n for n, _ in self.news], bool(want[0]))           # what stands on the screen goes only for a picture

    def test_ctrl_at_the_last_moment(self):
        """Everything of ours is off the screen already, but no picture is taken yet."""
        def put(item):
            self.news.append(item)
            if item[0] == 'clear':
                self.pressed.add(screen.KEYS['ctrl'])
                self.until(lambda: self.engine.both)
                self.engine.cleared.set()
        self.put = put
        self.hold('alt', .5)
        self.assertEqual((self.grabs, [n for n, _ in self.news][1:]), ([], ['clear']))

    def until(self, true):
        """On a busy computer it takes longer."""
        for _ in range(500):
            if true():
                return
            time.sleep(.01)
        self.fail('this never came')

    def test_alt_before_ctrl_while_another_picture_is_read(self):
        """The look for Alt has to wait then, and when its turn comes no key is down any more. But the answer stands on the screen."""
        for held, want in (('alt', 'ctrl', 'c'), ['copied', 'seen']), (('alt',), ['seen', 'clear', 'busy', 'seen']):
            test_overlay.Reader.go.clear()
            self.hold('f6', .1)
            self.hold('w', .05)             # the player has walked on: a press counts again
            self.until(lambda: self.engine.busy and self.engine.moved > self.engine.began)
            self.grabs.clear(), self.news.clear()
            for key in held:
                self.pressed.add(screen.KEYS[key])
                self.until(lambda: not self.engine.jobs.empty())            # Alt is down alone for a moment
                time.sleep(.05)
            self.count += len(held) > 2
            self.until(lambda: len(held) < 3 or self.news)
            self.pressed.clear()
            time.sleep(.1)
            test_overlay.Reader.go.set()
            self.until(lambda: [n for n, _ in self.news].count('seen') == want.count('seen'))
            time.sleep(.3)
            self.assertEqual(([n for n, _ in self.news], len(self.grabs)), (want, want.count('busy')), held)

    def test_a_key_for_a_look_while_ctrl_and_alt_are_held(self):
        """Only Alt means something else then."""
        for key in 'ctrl', 'alt':
            self.pressed.add(screen.KEYS[key])
            time.sleep(.1)
        self.assertEqual(self.news[1:], [])
        self.pressed.add(screen.KEYS['f6'])
        self.until(lambda: 'seen' in [n for n, _ in self.news])
        self.pressed.clear()
        self.assertEqual(len(self.grabs), 1)


@only_its_own
class Answers(test_app.Drawing):
    """What the player sees after a press of the copy key."""

    def setUp(self):
        super().setUp()
        self.app._on_ready(helper.book())
        self.sent = []
        self.app.bench.text = self.sent.append          # the craft page has tests of its own

    def copied(self, text):
        self.app._on_copied(text)
        return self.there()[1]

    def test_a_price(self):
        for _ in range(2):              # the same thing twice in a row
            self.app.list_until = 0
            self.assertEqual((self.copied(ORBS), self.sent, self.app.overlay.shown), (['3 div', '3x Divine Orb'], [], test_app.GAME))
            self.assertGreater(self.app.list_until, time.perf_counter() + 5)
            self.assertEqual(self.app.window.lines['last'][1].cget('text'), '3x Divine Orb 3 div')
        self.app.settings.unit = 'ex'
        self.assertEqual(self.copied(ORBS), ['900 ex', '3x Divine Orb'])
        self.assertEqual(self.copied(copy('Orb of Augmentation', 'Stack Size: 1/30', rarity='Currency')), ['0.05 ex', 'Orb of Augmentation'])           # who asks for one thing wants to know, however little it is worth
        self.app.list_until = 0                 # it goes away by itself
        self.app._fade()
        self.assertEqual((self.there(), self.app.overlay.shown), (([], []), None))

    def test_what_a_unique_may_be(self):
        """The list of prices knows only what is for sale, and the player is told so."""
        self.assertEqual(self.copied(RIDDLE), ['~300 div', 'Headhunter? (Heavy Belt)', '~3 ex', "Meginord's Girdle? (Heavy Belt)", '?', 'หรือ Unique อื่นที่ตอนนี้ไม่มีใครขาย'])
        self.assertEqual(self.copied(RIDDLE.replace('Heavy Belt', 'Headhunter\r\nHeavy Belt').replace('Unidentified', 'x')), ['~300 div', 'Headhunter'])
        many = [helper.prices.Item(f'Gem {n}', 1000. - n, 'UniqueJewels', '', 'Diamond', 40) for n in range(12)]            # more than the list of finds has room for
        self.app._on_ready(helper.prices.PriceBook('Test', time.time(), helper.DIV, helper.CHAOS, many))
        self.assertEqual(self.copied(RIDDLE.replace('Heavy Belt', 'Diamond'))[1::2], [f'Gem {n}? (Diamond)' for n in range(12)] + ['หรือ Unique อื่นที่ตอนนี้ไม่มีใครขาย'])
        self.assertEqual(self.sent, [])

    def test_when_nobody_knows_whether_it_is_a_unique(self):
        """The words are not those we know. Then the item goes to the craft page as well, and the player is told."""
        said, _, level, closed, rarities = WORDS['unheard-of']
        text = copy('Heavy Belt', level, closed, rarity=rarities['unique'], said=said)
        self.assertEqual(self.copied(text), ['~300 div ?', 'Headhunter? (Heavy Belt)', '~3 ex ?', "Meginord's Girdle? (Heavy Belt)", '?', 'หรือ Unique อื่นที่ตอนนี้ไม่มีใครขาย', '?', 'ถ้าไม่ใช่ Unique ไอเทมอยู่ในหน้า Craft Guide แล้ว'])
        self.assertEqual(self.sent, [text])

    def test_gear_goes_to_the_craft_page(self):
        """Without a window that comes to the front: the player is in the middle of a game."""
        with mock.patch.multiple(self.app.root, lift=mock.DEFAULT, focus_force=mock.DEFAULT, focus_set=mock.DEFAULT, deiconify=mock.DEFAULT, attributes=mock.DEFAULT) as calls:
            self.assertEqual(self.copied(RING), ['Doom Grip อยู่ในหน้า Craft Guide แล้ว'])
            for name, rarity, said in ('Superior Sapphire Ring', 'Normal', 'Sapphire Ring'), ('Emerald Sadistic', 'Magic', 'Emerald Sadistic'):
                text = copy(name, 'Item Level: 82', rarity=rarity)
                self.assertEqual((self.copied(text), self.sent[-1]), ([f'{said} อยู่ในหน้า Craft Guide แล้ว'], text))
        self.assertEqual([n for n, c in calls.items() if c.called], [])
        self.assertEqual((self.sent[0], len(self.sent)), (RING, 3))
        self.assertLess(self.app.list_until, time.perf_counter() + 5)
        self.front = False          # the player is quick and looks at the craft page already
        self.app.overlay.clear()
        self.assertEqual((self.copied(RING), self.sent[3:], self.app.overlay.shown), ([], [RING], None))

    def test_why_there_is_no_price(self):
        for text, want in ((None, 'ไม่ได้คัดลอกอะไรมา ชี้ที่ไอเทมแล้วกดใหม่'), ('', 'โปรแกรมอื่นใช้คลิปบอร์ดอยู่ กดใหม่อีกครั้ง'), (copy('Fireball', 'Level: 14', rarity='Gem'), 'ไม่มีราคาของ Fireball'),
                           (copy('Raspberry', 'Stack Size: 1/10'), 'ไม่รู้จัก Raspberry'), (copy('Raspberry\nHeavy Belt', 'Item Level: 80', 'x', rarity='Unique'), 'ไม่มีราคาของ Raspberry'),
                           (copy('Hex Route\nWaystone (Tier 15)', 'Item Level: 80', 'x'), 'ไม่มีราคาของ Waystone (Tier 15)'), (copy('Golden Charm', 'Item Level: 80', 'Unidentified', rarity='Unique'), 'ไม่มีราคาของ Golden Charm')):
            self.assertEqual(self.copied(text), [want])
        self.app.book = None
        self.assertEqual((self.copied(ORBS), self.copied(RING)), (['ยังไม่มีราคา รอสักครู่'], ['Doom Grip อยู่ในหน้า Craft Guide แล้ว']))
        self.assertEqual(self.sent, [RING])

    def test_a_text_from_the_chat(self):
        """It is no item: nothing is said, and what stands there stays."""
        chat = 'wtb Heavy Belt: 5 ex', 'my guild rules\r\n--------\r\nbe nice', 'WTS list:\r\n----\r\nHeadhunter 5 div'
        self.assertEqual([self.copied(t) for t in chat], [[]] * 3)
        self.assertIsNone(self.app.overlay.shown)
        self.copied(ORBS)
        self.assertEqual([self.copied(t) for t in chat], [['3 div', '3x Divine Orb']] * 3)

    def test_a_look_that_began_before_leaves_the_answer(self):
        """Who holds Alt to see more of an item and then copies it has asked twice, and the second question is the one that counts."""
        def seen(when):
            self.app._on_seen(Seen(test_app.GAME, Look('ground', [test_app.DIVINE], []), when, .1, True))
            return self.there()
        answer, find = ['3 div', '3x Divine Orb'], ['1 div', 'Divine Orb']
        before = self.app.engine.began = time.perf_counter()
        self.copied(ORBS)
        until = self.app.list_until
        self.app._on_busy(test_app.GAME)                # taking the picture may last a little longer than copying
        self.assertEqual((seen(before), self.app.list_until), ((['1 div'], answer), until))
        self.assertEqual(seen(time.perf_counter()), (['1 div'], find))
        for text in ORBS, RING:         # when its time is over it holds nothing back, neither a price nor a note
            self.copied(text)
            self.app.list_until = time.perf_counter()
            self.assertEqual(seen(before), (['1 div'], find))
        self.app.overlay.wipe('list')
        self.app.engine.began = time.perf_counter()             # the answer to an earlier press
        self.app._on_busy(test_app.GAME)
        self.assertEqual(self.there()[1], ['กำลังอ่าน…'])
        self.copied(None)           # that is no answer
        self.assertEqual(seen(before), (['1 div'], find))

    def test_an_answer_that_is_gone_holds_nothing_back(self):
        """Whatever has taken it away: a look by key, another window, an error. The look that began before it brings its own list then."""
        def look(tag, when=0.):
            self.app._on_seen(Seen(test_app.GAME, Look('ground', [tag], []), when or time.perf_counter(), .1, True))

        def leave():
            self.front = False
            self.app._fade()
            self.front = True
        for what, away in enumerate((lambda: look(test_app.CHEAP._replace(worth=30.)), lambda: self.app._on_clear(None), leave, lambda: self.app._on_error('it broke'))):
            before = time.perf_counter()
            self.copied(ORBS)
            away()
            look(test_app.DIVINE, before)
            self.assertEqual(self.there(), (['1 div'], ['1 div', 'Divine Orb']), what)

    def test_prices_of_a_look_stay_beside_it(self):
        self.seen(test_app.CELL, kind='ritual')
        self.copied(ORBS)
        self.assertEqual(self.there(), (['1 div'], ['3 div', '3x Divine Orb']))


class OnTheBench(test_craft_window.Whole):
    def test_from_the_game_to_the_craft_page(self):
        for _ in range(2):              # also when it is the same item again
            self.page.item = None
            self.app._on_copied(RING)
            self.until(lambda: self.page.item is not None)
            self.assertEqual((self.page.base.get(), self.page.level.get(), [(w.mod.text, w.level) for w in self.page.wants()]), ('Sapphire Ring', '82', [('+# to maximum Life', 60)]))
            self.page.lines[0].need = False

    def test_a_magic_item_without_modifiers(self):
        """They may have been taken away. It is said not to be identified only when the game says so."""
        for more, want in ((), False), (('Unidentified',), True):
            self.page.item = None
            self.app._on_copied(copy('Sapphire Ring', 'Item Level: 82', '+25% to Cold Resistance (implicit)', *more, rarity='Magic'))
            self.until(lambda: self.page.item is not None)
            self.assertEqual((self.page.item.base, len(self.page.item.mods), 'identify' in self.said), ('Sapphire Ring', 0, want))


class Clipboard(unittest.TestCase):
    def test_a_text_and_nothing_else(self):
        """The first 20,000 letters, and no picture is even asked for."""
        asked, letters = [], ('ไอเทม' * 9000 + '\0rest').encode('utf-16-le')

        def raw(kind, most=clipboard.LARGEST):
            asked.append(kind)
            return letters[:most]
        with mock.patch.object(clipboard, '_raw', raw), mock.patch.object(clipboard, 'user32') as user:
            self.assertEqual((clipboard.text(), asked), (('ไอเทม' * 9000)[:20_000], [clipboard.TEXT]))
            self.assertEqual((user.OpenClipboard.call_count, user.CloseClipboard.call_count), (1, 1))

    def test_when_another_program_has_it_open(self):
        for busy, want in (3, 'text'), (99, None):
            with mock.patch.object(clipboard, '_raw', lambda kind, most=0: 'text'.encode('utf-16-le')), mock.patch.object(clipboard, 'user32') as user, mock.patch.object(clipboard.time, 'sleep') as sleep:
                user.OpenClipboard.side_effect = [False] * busy + [True]
                self.assertEqual(clipboard.text(), want)
                self.assertEqual((user.OpenClipboard.call_count, sum(c.args[0] for c in sleep.mock_calls) <= .1, user.CloseClipboard.call_count), (min(busy + 1, 10), True, int(want is not None)))

    def test_the_real_calls(self):
        """On another clipboard: a process that goes to a window station of its own has one, and nobody can see what it does there."""
        run = subprocess.run([sys.executable, '-X', 'utf8', '-c', 'from tests import test_copy; test_copy.elsewhere()'], cwd=pathlib.Path(__file__).parents[1], stdin=subprocess.DEVNULL, capture_output=True,
                             text=True, encoding='utf-8', timeout=60, creationflags=0x08000000)
        self.assertEqual(run.returncode, 0, run.stderr)
        got = json.loads(run.stdout)
        if got is None:
            self.skipTest('this Windows gives us no window station')
        self.assertEqual(got, {'item': [RING, True, False], 'changes': [True, True], 'long': 20_000, 'cleared': '', 'nobody': [ORBS, None], 'open for a moment': [ORBS, True], 'open for long': [None, True]})


def elsewhere():
    """Runs in a process of its own, see above. Writes what the functions said as JSON."""
    user, kernel, handle, dword, text, place, whole = ctypes.WinDLL('user32'), ctypes.WinDLL('kernel32'), wintypes.HANDLE, wintypes.DWORD, wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_int
    for f, back, args in ((user.CreateWindowStationW, handle, (text, dword, dword, place)), (user.SetProcessWindowStation, whole, (handle,)), (user.CreateDesktopW, handle, (text, place, place, dword, dword, place)),
                          (user.GetUserObjectInformationW, whole, (handle, whole, place, dword, place)), (user.SetThreadDesktop, whole, (handle,)), (user.CreateWindowExW, handle, (dword, text, text, dword, *[whole] * 4, *[handle] * 3, place)), (user.OpenClipboard, whole, (handle,)),
                          (user.SetClipboardData, handle, (dword, handle)), (kernel.CreateMutexW, handle, (place, whole, text)), (kernel.WaitForSingleObject, dword, (handle, dword)),
                          (kernel.GlobalAlloc, handle, (dword, ctypes.c_size_t)), (kernel.GlobalLock, place, (handle,)), (kernel.GlobalUnlock, whole, (handle,))):
        f.restype, f.argtypes = back, args
    kernel.WaitForSingleObject(kernel.CreateMutexW(None, False, 'mongpoe2-test-clipboard'), 30_000)          # all such processes of one person share it: one after the other
    station, name = user.CreateWindowStationW(None, 0, 0x37f, None), ctypes.create_unicode_buffer(100)
    if not station or not user.GetUserObjectInformationW(station, 2, name, 200, None) or name.value in ('', 'WinSta0') or not user.SetProcessWindowStation(station):          # that one is the player's own
        return print('null')
    desk = user.CreateDesktopW('test', None, None, 0, 0x10000000, None)
    if not desk or not user.SetThreadDesktop(desk):
        return print('null')

    def window():
        return user.CreateWindowExW(0, 'STATIC', None, 0, 0, 0, 0, 0, None, None, None, None)

    def put(text, hwnd):
        """As the game does it."""
        user.OpenClipboard(hwnd)
        user.EmptyClipboard()
        if text:
            raw = text.encode('utf-16-le') + b'\0\0'
            memory = kernel.GlobalAlloc(2, len(raw))
            ctypes.memmove(kernel.GlobalLock(memory), raw, len(raw))
            kernel.GlobalUnlock(memory)
            user.SetClipboardData(clipboard.TEXT, memory)
        user.CloseClipboard()

    def hold(seconds, ready):
        user.SetThreadDesktop(desk)
        user.OpenClipboard(window())
        ready.set()
        time.sleep(seconds)
        user.CloseClipboard()

    out, own, counts = {}, window(), [clipboard.counter()]
    for _ in range(2):
        put(RING, own)
        counts.append(clipboard.counter())
    out['item'], out['changes'] = [clipboard.text(), clipboard.put_by(own), clipboard.put_by(None)], [a != b for a, b in zip(counts, counts[1:])]
    put('x' * 50_000, own)
    out['long'] = len(clipboard.text())
    put(None, own)
    out['cleared'] = clipboard.text()
    put(ORBS, None)
    out['nobody'] = [clipboard.text(), clipboard.put_by(own)]
    for name, seconds, most in ('open for a moment', .03, 1.), ('open for long', 1.5, 1.):
        ready = threading.Event()
        t = threading.Thread(target=hold, args=(seconds, ready))
        t.start()
        ready.wait()
        began = time.perf_counter()
        out[name] = [clipboard.text(), time.perf_counter() - began < most]
        t.join()
    print(json.dumps(out))


class Said(unittest.TestCase):
    """What the player can read about it before it is used."""

    def test_the_note(self):
        line = next(l for l in window.READS_NOTE.split('\n') if 'คลิปบอร์ด' in l)
        self.assertIn('Ctrl+C', line)
        self.assertIn('1 ครั้ง', line)

    def test_it_is_on_until_the_player_says_no(self):
        self.assertTrue(settings.Settings().copy)
        settings.save(settings.Settings(copy=False))
        self.assertFalse(settings.load().copy)
        settings.paths.data('settings.json').unlink()


if __name__ == '__main__':
    unittest.main()
