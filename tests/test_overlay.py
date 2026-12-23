"""What happens on a key press, and where the prices are drawn. The screen and the keyboard are pretended."""
import ctypes
import os
import pathlib
import struct
import sys
import tempfile
import threading
import time
import unittest
from ctypes import wintypes
from unittest import mock

import numpy as np

from . import helper
from mongpoe2assist.core import capture, game, screen, settings
from mongpoe2assist.overlay import engine, lootfilter, view
from mongpoe2assist.overlay.scan import Look, Tag

GAME = screen.Window(7, 0, 0, 640, 480)


class Reader:
    """Instead of scan.Scanner."""
    book = reader = None

    def __init__(self, threads):
        self.ocr = type('Ocr', (), {'thai': None})()

    def use(self, book, reader):
        self.book = book

    def look(self, img, kinds, unit):
        self.asked.append(kinds)
        time.sleep(self.takes)
        self.go.wait(20)
        return self.sees

    takes, go, sees, asked = 0., threading.Event(), Look('ground', [], []), []


class Wheel:
    """Instead of screen.Wheel."""
    on = turning = clicked = False

    def __init__(self):
        Wheel.on = True

    def turned(self):
        self.clicked, Wheel.clicked = Wheel.clicked, False
        return Wheel.turning

    def close(self):
        Wheel.on = False


class Pads:
    """Instead of screen.Pads."""
    pushed = False

    def used(self):
        return Pads.pushed


class Mouse(unittest.TestCase):
    def test_what_windows_tells_about_the_mouse(self):
        """Wheel and clicks are taken out of what Windows sends. Here the messages are made up: nobody's mouse is needed."""
        def told(*flags):
            left = list(flags)

            def peek(msg, *more):
                ctypes.cast(msg, ctypes.POINTER(wintypes.MSG)).contents.message = screen.Wheel.INPUT
                return bool(left)

            def data(handle, what, raw, size, head):
                raw[28:30] = left.pop(0).to_bytes(2, 'little')
                return 48
            with mock.patch.object(screen, 'user32', mock.Mock(PeekMessageW=peek, GetRawInputData=data)):
                return wheel.turned(), wheel.clicked
        wheel = screen.Wheel()
        self.addCleanup(wheel.close)
        for flags, want in ((), (False, False)), ((0x400,), (True, False)), ((1,), (False, True)), ((4,), (False, True)), ((2, 8, 0x10), (False, False)), ((0, 0x400, 1, 2), (True, True)), ((0,), (False, False)):         # up again, and the middle button
            self.assertEqual(told(*flags), want, flags)


class Keys(unittest.TestCase):
    """The rule of the game's makers: one press of a key, one look at the screen."""

    def setUp(self):
        self.pressed, self.front, self.grabs, self.news = set(), True, [], []
        self.old = {n: getattr(screen, n) for n in ('down', 'game', 'in_front', 'grab', 'pointer', 'Wheel', 'Pads')}, engine.Scanner, engine.LABELS
        screen.Wheel, screen.Pads, Reader.takes, Wheel.turning, Pads.pushed, Reader.sees = Wheel, Pads, 0., False, False, Look('ground', [], [])
        Reader.asked.clear()
        Reader.go.set()
        screen.down = lambda vk: vk in self.pressed
        screen.game = lambda: GAME
        screen.in_front = lambda w: self.front
        screen.grab = lambda w: (self.grabs.append(time.perf_counter()), np.random.randint(0, 255, (480, 640, 3), np.uint8))[1]
        engine.Scanner, engine.LABELS = Reader, .01
        self.steps, self.asked, game.steps = game.steps, ((), None), lambda: self.asked
        self.settings = settings.Settings()
        self.engine = engine.Engine(self.settings, self)
        self.engine.start()
        self.engine.use(helper.book(), None)
        time.sleep(.1)

    def end(self):
        """Stops the engine, and waits: a thread that is still at it would take its next picture in the next test."""
        self.engine.stop()
        Reader.go.set()
        for t in threading.enumerate():
            if t.name in ('_watch', '_read'):
                t.join(5)

    def tearDown(self):
        self.end()
        (old, engine.Scanner, engine.LABELS), game.steps = self.old, self.steps
        for n, f in old.items():
            setattr(screen, n, f)

    def put(self, item):
        self.news.append(item)
        if item[0] == 'clear':
            self.engine.cleared.set()

    def hold(self, key, seconds=.25):
        self.pressed.add(screen.KEYS[key])
        time.sleep(seconds)
        self.pressed.clear()
        time.sleep(.1)

    def test_one_press_is_one_look(self):
        time.sleep(.3)
        self.assertEqual(len(self.grabs), 0)            # nothing without a key
        self.hold('alt', .6)                            # held down: still one press
        self.assertEqual(len(self.grabs), 1)
        self.hold('f6')
        self.assertEqual(len(self.grabs), 2)
        self.hold('f7')                                 # not one of ours
        self.assertEqual(len(self.grabs), 2)
        self.assertEqual([n for n, _ in self.news].count('seen'), 2)
        self.assertNotIn('error', [n for n, _ in self.news])

    def test_not_while_another_window_is_in_front(self):
        self.front = False
        self.hold('alt')
        self.assertEqual(len(self.grabs), 0)

    def test_a_key_of_its_own_works_from_another_window(self):
        """F6 means the game wherever it is pressed, Alt and letters mean something in the other program."""
        self.front, self.settings.key = False, 'r'
        self.hold('r')
        self.assertEqual(len(self.grabs), 0)
        for key in 'w', 'c':            # typed into the other program: nothing moves in the game
            self.hold(key, .05)
        self.pressed.add(screen.CLICK)
        time.sleep(.05)
        self.hold('f6')
        self.assertEqual([(v.behind, v.still) for n, v in self.news if n == 'seen'], [(True, True)])
        self.front = True
        self.hold('f6')
        self.assertEqual([v.behind for n, v in self.news if n == 'seen'], [True, False])
        self.front = self.settings.behind = False
        self.hold('f6')
        self.assertEqual(len(self.grabs), 2)

    def test_a_press_while_reading_is_none(self):
        """Otherwise the next picture takes the prices away before anybody has seen them."""
        Reader.go.clear()           # it takes as long as this test wants, however busy the computer is
        for _ in range(3):
            self.hold('alt')
        self.assertEqual((len(self.grabs), [n for n, _ in self.news].count('seen')), (1, 0))
        Reader.go.set()
        time.sleep(.5)
        self.assertEqual([n for n, _ in self.news].count('seen'), 1)
        self.hold('alt')
        self.assertEqual(len(self.grabs), 2)

    def test_a_press_at_the_next_place_counts(self):
        """The first picture is still being read, but the player has walked on."""
        Reader.takes = .4
        for key in 'alt', 'w', 'alt':
            self.hold(key, .05)
        time.sleep(.9)
        self.assertEqual((len(self.grabs), [v.still for n, v in self.news if n == 'seen']), (2, [False, True]))

    def test_after_a_click_the_player_is_on_the_way(self):
        def still(*before):
            for keys in before:
                self.pressed.update(keys)
                time.sleep(.05)
                self.pressed.clear()
                time.sleep(.05)
            self.hold('alt')
            return [v for n, v in self.news if n == 'seen'][-1].still
        self.assertTrue(still())
        self.assertFalse(still([screen.CLICK]))
        self.assertFalse(still([screen.ROLL]))
        time.sleep(engine.GO)
        self.assertFalse(still(screen.WALK[:1], [screen.CLICK]))    # W may be a skill
        time.sleep(engine.GO)
        self.assertTrue(still(screen.WALK, [screen.CLICK]))         # who walks with the keys only attacks with a click
        for self.engine.steps, shown, want in (((), False), False, False), (((), True), False, True), (((), True), True, False):       # what the game's settings say goes before that
            time.sleep(engine.GO)
            self.engine.shown = shown               # a click while prices are there: on the way to pick something up
            self.assertEqual(still([screen.CLICK]), want, (self.engine.steps, shown))

    def test_steps_with_other_keys(self):
        self.assertEqual(self.engine.steps, ((), None))
        self.asked = (0x26, 0x28), True
        self.engine.styles = '', 0., lootfilter.Styles()        # a minute later
        self.hold('alt')
        self.assertEqual(self.engine.steps, self.asked)
        before = self.engine.moved
        self.pressed.add(0x28)
        time.sleep(.05)
        self.pressed.clear()
        self.assertGreater(self.engine.moved, before)

    def test_no_picture_with_our_own_tags_on_it(self):
        self.put = self.news.append         # the thread that draws does not answer
        self.engine.news = self
        self.hold('alt', 1.2)
        self.assertEqual(self.grabs, [])

    def test_a_copy_without_keys_never_looks_at_the_screen(self):
        self.end()
        self.engine = engine.Engine(self.settings, self)
        self.engine.start(keys=False)
        self.engine.use(helper.book(), None)
        self.engine.picture(np.zeros((480, 640, 3), np.uint8))
        self.hold('alt')
        self.assertEqual(([n for n, _ in self.news][-2:], self.grabs), (['ready', 'file'], []))

    def test_after_a_failed_picture_the_next_press_works(self):
        works, once = screen.grab, []

        def grab(window):
            if not once:
                once.append(1)
                raise OSError('locked')
            return works(window)
        screen.grab = grab
        self.hold('alt')
        self.assertEqual([n for n, _ in self.news][-1], 'error')
        time.sleep(1)
        self.hold('alt')
        self.assertEqual([n for n, _ in self.news].count('seen'), 1)

    def test_what_moves_the_view_while_a_picture_is_read(self):
        Reader.takes = .3
        for cause in 'nothing', 'W', 'wheel', 'controller':
            self.hold('alt', .1)
            self.assertTrue(Wheel.on)               # the wheel is watched from the picture on
            if cause == 'W':
                self.hold('w', .05)
            Wheel.turning, Pads.pushed = cause == 'wheel', cause == 'controller'
            time.sleep(.3)
            Wheel.turning = Pads.pushed = False
            seen = [v for n, v in self.news if n == 'seen'][-1]
            self.assertEqual((seen.still, self.engine.moved < seen.when), (cause == 'nothing',) * 2, cause)
        time.sleep(1.1)
        self.assertFalse(Wheel.on)                  # and no longer than needed

    def test_before_there_are_prices(self):
        self.end()
        self.engine = engine.Engine(self.settings, self)
        self.engine.start()
        time.sleep(.05)
        self.hold('alt')
        self.assertEqual((self.news, self.grabs), ([('ready', self.news[0][1]), ('early', GAME)], []))
        self.engine.use(helper.book(), None)
        self.engine.use(None, None)                 # another league, its prices are still to come
        self.hold('alt')
        self.assertEqual((self.news[-2:], self.grabs), ([('ready', None), ('early', GAME)], []))

    def test_ready_before_the_first_press(self):
        """What the picture of a covered window needs takes half a second to make. That is no look at the screen."""
        asked = []

        def ready(window):
            asked.append(window)
            if len(asked) == 1:         # Windows does not know a new window at first
                raise OSError('a new window')
        with mock.patch.object(capture, 'ready', ready):
            for n, want in (1, None), (2, GAME.hwnd):
                self.engine.meet(GAME)
                for _ in range(300):            # on a busy computer it takes longer
                    if len(asked) == n and self.engine.met == want:
                        break
                    time.sleep(.01)
                time.sleep(.05)
                self.assertEqual((asked, self.engine.met), ([GAME] * n, want))
        self.assertEqual((self.grabs, [n for n, _ in self.news]), ([], ['ready']))
        self.hold('alt')
        self.assertEqual([n for n, _ in self.news].count('seen'), 1)

    def clicks(self):
        """What was told about the mouse since the last time."""
        got = [v[1:] for n, v in self.news if n == 'click']
        self.news.clear()
        return got

    def test_a_click_while_prices_outlast_it(self):
        """Then it matters where it was. It does not count as a step."""
        screen.game, screen.pointer = lambda: GAME._replace(x=50, y=20), lambda: (150, 220)
        self.engine.keeps, self.engine.shown = 'stash', True
        time.sleep(.05)
        left, ctrl = screen.CLICK, screen.KEYS['ctrl']
        before = self.engine.moved
        for keys, click, want in ((left,), True, [(100, 200, False, False)]), ((left, ctrl), True, [(100, 200, True, False)]), ((), True, [(100, 200, False, False)]), ((ctrl,), False, []), ((left,), False, []):
            self.pressed.update(keys)
            Wheel.clicked = click
            time.sleep(.1)              # held down: still one click
            self.pressed.clear()
            time.sleep(.05)
            self.assertEqual(self.clicks(), want)
        Wheel.turning = True
        time.sleep(.05)
        Wheel.turning = False
        time.sleep(.05)
        self.assertEqual(set(self.clicks()), {(100, 200, False, True)})
        Wheel.turning = Wheel.clicked = True
        time.sleep(.05)
        Wheel.turning = False
        time.sleep(.05)
        self.assertEqual(sorted(self.clicks())[:2], [(100, 200, False, False), (100, 200, False, True)])           # both at once
        self.assertEqual(self.engine.moved, before)
        for key in 'w', 'i', 'p', 'c':
            self.hold(key, .05)
            self.assertGreater(self.engine.moved, before, key)
            before = self.engine.moved
        self.pressed.update((ctrl, screen.KEYS['c']))           # this copies an item, and opens nothing
        time.sleep(.05)
        self.pressed.discard(ctrl)
        time.sleep(.05)
        self.pressed.clear()
        time.sleep(.05)
        self.assertEqual(self.engine.moved, before)
        for key in 0x1B, 0x20, 0x27:          # Esc, Space, and an arrow that opens the next tab
            self.pressed.add(key)
            time.sleep(.05)
            self.pressed.clear()
            self.assertGreater(self.engine.moved, before, key)
            before = self.engine.moved
        self.engine.keeps = ''
        for key in left, 0x27:
            self.pressed.add(key)
            time.sleep(.05)
            self.pressed.clear()
            time.sleep(.05)
            self.assertEqual((self.clicks(), self.engine.moved > before), ([], key == left))
            before = self.engine.moved

    def test_alt_and_tab(self):
        """Alt is the key for a look, and the first half of Alt+Tab: what stands there stays when another program comes to the front before the labels are up."""
        engine.LABELS, self.engine.shown = .25, True
        for goes, want in (True, ([], 0)), (False, (['clear', 'busy', 'seen'], 1)):
            self.front = True
            time.sleep(.05)
            self.news.clear()
            self.grabs.clear()
            self.pressed.add(screen.KEYS['alt'])
            time.sleep(.06)
            self.front = not goes
            time.sleep(.6)
            self.pressed.clear()
            time.sleep(.05)
            self.assertEqual(([n for n, _ in self.news], len(self.grabs)), want)

    def test_the_mouse_while_another_program_is_in_front(self):
        """A click may bring the game to the front: then it counts there. The wheel is for what lies under the pointer."""
        at, others = (5, 6), []
        self.engine.keeps, self.engine.shown, self.front = 'stash', True, False
        with mock.patch.object(screen, 'over', lambda w: others), mock.patch.object(screen, 'pointer', lambda: at):
            time.sleep(.05)
            Wheel.clicked = True
            time.sleep(.08)
            self.assertEqual(self.clicks(), [])         # as long as it is meant for the other program
            self.front = True
            time.sleep(.08)
            self.assertEqual(self.clicks(), [(5, 6, False, False)])
            self.front = False
            time.sleep(.05)
            Wheel.clicked = True
            time.sleep(.5)
            self.front = True                           # by something else, later
            time.sleep(.08)
            self.assertEqual(self.clicks(), [])
            self.front = False
            for self.front in False, True:          # also when the game is in front: the pointer may be over a program beside it
                for at, others, there in ((5, 6), [], True), ((5, 6), [(0, 0, 100, 100)], False), ((-5, 6), [], False), ((5, GAME.h + 9), [], False):
                    Wheel.turning = True
                    time.sleep(.05)
                    Wheel.turning = False
                    time.sleep(.03)
                    self.assertEqual(set(self.clicks()), {(5, 6, False, True)} if there else set(), (self.front, at, others))
                    Wheel.clicked = True
                    time.sleep(.06)
                    self.assertEqual(self.clicks(), [(5, 6, False, False)] if there and self.front else [], (self.front, at, others))
                    self.engine.clicked = -1e9

    def test_the_stash_is_read_as_long_as_the_player_wants_it(self):
        self.hold('alt')
        self.assertIn('stash', Reader.asked[-1])
        self.settings.stash = False
        self.hold('alt')
        self.assertNotIn('stash', Reader.asked[-1])

    def test_after_a_click_only_labels_are_in_the_wrong_place(self):
        cell, name = Tag((0, 0, 50, 50), 'cell', '5 ex', 5., 'a', side='bag'), Tag((0, 0, 50, 50), 'label', '5 ex', 5., 'b')
        for kind, tags, want in ('stash', [cell], True), ('stash', [cell, name], False), ('ground', [name], False), ('ritual', [cell], True), ('stash', [name._replace(place='title')], False):
            Reader.sees = Look(kind, tags, [])
            self.pressed.add(screen.CLICK)
            time.sleep(.05)
            self.pressed.clear()
            time.sleep(.05)
            self.hold('alt')
            self.assertEqual([v.still for n, v in self.news if n == 'seen'][-1], want, (kind, tags))

    def test_black_picture(self):
        screen.grab = lambda w: np.zeros((480, 640, 3), np.uint8)
        self.hold('alt')
        self.assertIn(('black', None), self.news)


class OnlyTheGame(unittest.TestCase):
    """No picture ever shows what belongs to another program."""

    def see(self, others, picture, window=GAME):
        white = np.full((480, 640, 3), 255, np.uint8)
        with mock.patch.object(screen, 'over', lambda w: others), mock.patch.object(screen, 'grab', lambda w: white.copy()), mock.patch.object(capture, 'picture', picture):
            return screen.see(window)

    def test_nothing_over_it(self):
        self.assertEqual(self.see([], None).min(), 255)

    def test_under_another_window(self):
        alone = np.zeros((480, 640, 3), np.uint8)
        self.assertIs(self.see([(10, 20, 30, 40)], lambda w: alone), alone)
        self.assertIs(self.see([], lambda w: alone, GAME._replace(x=-50)), alone)           # partly beyond the edge of the desktop

    def test_one_camera_for_a_window(self):
        """It is made when the window is met, or else for the first picture."""
        log = []

        class Camera:
            def __init__(self, hwnd):
                self.hwnd = hwnd
                log.append(('made', hwnd))

            def shoot(self, wait):
                log.append(('shot', self.hwnd))
                return np.zeros((480, 640, 3), np.uint8)

            def close(self):
                log.append(('closed', self.hwnd))

        windows = None, None, mock.Mock()
        with mock.patch.object(capture, 'Camera', Camera), mock.patch.object(capture, '_camera', None), mock.patch.object(capture, '_windows', lambda: windows):
            for look, hwnd in (capture.ready, 7), (capture.ready, 7), (capture.picture, 7), (capture.picture, 8), (capture.ready, 8):
                look(GAME._replace(hwnd=hwnd))
        self.assertEqual(log, [('made', 7), ('shot', 7), ('closed', 7), ('made', 8), ('shot', 8)])

    def test_where_windows_cannot_do_that(self):
        img = self.see([(10, 20, 30, 40)], mock.Mock(side_effect=OSError('too old')))
        self.assertEqual((img[20:60, 10:40].max(), int((img == 0).sum())), (0, 30 * 40 * 3))

    @unittest.skipIf(sys.getwindowsversion().build < 18362, 'Windows has this since version 1903')
    def test_the_real_thing(self):
        """A window of this test. Most of it cannot be seen on the desktop, and still its picture is whole."""
        want = np.random.default_rng(3).integers(0, 255, (300, 400, 3), np.uint8)
        hwnd, x, y = helper.unseen(want)
        window, end, there = screen.Window(hwnd, x, y, 400, 300), time.perf_counter() + 10, False
        try:
            while not there:
                try:
                    there = capture.picture(window) is not None
                except OSError as e:
                    if (e.winerror or 0) & 0xffffffff != 0x80070057:            # that one is said of a window that is new. The game's has been there for long
                        raise
                    if time.perf_counter() > end:
                        self.skipTest('Windows does not know the new window yet, which takes long when many come and go')
                    time.sleep(.05)
            got = screen.see(window)
        finally:
            screen.user32.DestroyWindow(hwnd)
        self.assertLess(np.abs(got.astype(int) - want).max(), 3)


class Controllers(unittest.TestCase):
    def test_what_counts_as_moving(self):
        pads, there, asked = screen.Pads(), {1: (1, 0, 0, 0, 0, 0, 0, 0)}, []

        def ask(n, raw):
            asked.append(n)
            if n not in there:
                return 1167
            raw[:] = struct.pack('<IH2B4h', *there[n])
            return 0
        pads.ask = ask
        self.assertFalse(pads.used())
        for state, want in ((0x1000, 0, 0, 0, 0, 0, 0), True), ((0, 0, 200, 0, 0, 0, 0), True), ((0, 0, 0, 0, -32768, 0, 0), True), ((0, 9, 0, 3000, -3000, 30000, 0), False):
            there[1] = 2, *state
            self.assertEqual(pads.used(), want, state)
        self.assertEqual(asked, [0, 1, 2, 3, 1, 1, 1, 1])       # empty places are left alone for a while
        there.clear()
        self.assertFalse(pads.used())
        there[0] = 3, 0x1000, 0, 0, 0, 0, 0, 0
        self.assertFalse(pads.used())
        pads.again = 0.
        self.assertTrue(pads.used())

    def test_the_real_ones(self):
        self.assertIn(screen.Pads().used(), (True, False))


class Places(unittest.TestCase):
    def place(self, tags, text=(), size=(1920, 1080)):
        return {t.name: box for t, box, _ in view.arrange(tags, text, size, lambda s: 9 * len(s), 16)}

    def test_beside_the_label(self):
        got = self.place([Tag((500, 300, 200, 30), 'label', '1 div', 300, 'a')])
        self.assertEqual(got['a'][0], 703)
        got = self.place([Tag((1750, 300, 168, 30), 'label', '1 div', 300, 'a')])       # no room at the right edge
        self.assertLess(got['a'][0] + got['a'][2], 1750)

    def test_off_the_names_next_door(self):
        """A neighbour without a price has a name to be read, too: the end of the own label hides less."""
        labels = [(297, 300, 200, 30), (500, 300, 200, 30), (703, 300, 200, 30)]
        text = [(x + 10, y + 4, w - 20, h - 8) for x, y, w, h in labels]
        for n, box in enumerate(labels):
            x, _, w, _ = self.place([Tag(box, 'label', '1 div', 300, 'a')], text)['a']
            self.assertEqual((x + w <= 297, box[0] < x and x + w <= box[0] + 200, x >= 903), (n == 0, n == 1, n == 2))
        x, _, w, _ = self.place([Tag(labels[1], 'label', '1 div', 300, 'a')], [text[1]])['a']         # nobody there
        self.assertEqual(x, 703)

    def test_a_mere_touch_moves_nothing(self):
        """The reader also finds small specks that are no text. What lies on them stays right of its label, like all others."""
        tag = Tag((500, 300, 200, 30), 'label', '1 div', 300, 'a')
        x, y, w, h = self.place([tag])['a']
        for deep, there in (3, True), (12, False):
            self.assertEqual(self.place([tag], [(x + w - deep, y + h - deep, 60, 30)])['a'][0] == x, there, deep)

    def test_prices_never_cover_each_other(self):
        tags = [Tag((400 + 210 * (n % 4), 300 + 30 * (n // 4), 205, 30), 'label', '12.5 ex', 12 + n, str(n)) for n in range(16)]
        got = list(self.place(tags).values())
        for n, a in enumerate(got):
            for b in got[n + 1:]:
                self.assertEqual(view._cover(a, b), 0, (a, b))

    def test_inside_the_cell(self):
        for t, box, px in view.arrange([Tag((100, 100, 52, 52), 'cell', '~12.5k ex ×? ?', 1, 'a')], [], (1920, 1080), lambda s: 9 * len(s), 16):
            self.assertGreaterEqual(box[0], 100)
            self.assertLessEqual(box[0] + box[2], 153)
            self.assertLess(px, 16)

    def test_list_of_finds(self):
        t = Tag((0, 0, 1, 1), 'label', '1 div', 300, 'Divine Orb')
        rows = view.finds([t, t, t._replace(worth=5, text='5 ex', name='Cheap'), t._replace(worth=900, text='3 div', count=3), t._replace(place='title', worth=1e6)], 25)
        self.assertEqual(rows, [('3 div', '3x Divine Orb', 900), ('1 div', 'Divine Orb  (2 กอง)', 300)])
        self.assertEqual(len(view.finds([t._replace(worth=.997), t._replace(worth=.99, name='b')], 1)), 1)        # the first is shown as 1 ex

    def test_level(self):
        self.assertEqual([view.level(w, 25, 300) for w in (0, 1, 24, 24.9, 290, 299.9, 1e6)], [0, 1, 1, 2, 2, 3, 3])      # 24.9 is shown as 25


class Filter(unittest.TestCase):
    TEXT = '''
Show # uniques
    Rarity Unique
    SetTextColor 255 0 255 255
    SetBackgroundColor 10 200 30
Show
    Rarity == Unique
    BaseType == "Vase Relic" "Ring"
    SetTextColor 255 215 0
Show
    Rarity > Rare
    BaseType "Tablet"
    SetTextColor 255 255 255
    SetBackgroundColor 0 0 200
Show
    Rarity Magic Rare
    BaseType "Ring"
    SetTextColor 255 255 0
    SetBackgroundColor 75 75 0
Hide
    Rarity Unique
    SetTextColor nonsense
Show
    Rarity Normal Unique
    SetTextColor 9 9 9
Show
    Class "Vault Keys"
    SetTextColor 255 0 255 255
    SetBackgroundColor 10 200 30
Show
    Rarity Unique
    SetTextColor 0 255 255
    SetBackgroundColor 255 0 255
Show # whatever is left
    SetTextColor 0 255 255
    SetBackgroundColor 255 0 255
'''

    def test_colours_of_uniques(self):
        styles = lootfilter.styles(self.TEXT)
        self.assertEqual((len(styles.uniques), styles.others - lootfilter.OTHERS), (4, {((255, 255, 0), (75, 75, 0)), ((9, 9, 9), None), ((0, 255, 255), (255, 0, 255))}))
        for ink, paper, base, want in (
                ((255, 5, 250), (12, 198, 32), 'Heavy Belt', True),
                ((175, 96, 37), (0, 0, 0), 'Heavy Belt', True),                 # the game's own orange
                ((231, 115, 108), (0, 0, 0), 'Heavy Belt', False),              # salmon is not it
                ((255, 255, 119), (0, 0, 0), 'Heavy Belt', False),              # a rare
                ((250, 212, 6), (8, 8, 8), 'Vase Relic', True),
                ((250, 212, 6), (8, 8, 8), 'Sapphire Ring', False),             # these colours are for two bases only
                ((250, 212, 6), (8, 8, 8), 'Ring', True),
                ((255, 250, 6), (74, 72, 3), 'Ring', False),                    # nearer to what this filter does with rares
                ((250, 250, 250), (5, 5, 198), 'Breach Tablet', True),
                ((250, 250, 250), (5, 5, 198), 'Heavy Belt', False),
                ((0, 255, 255), (255, 0, 255), 'Heavy Belt', False)):           # the filter does not know what it is
            self.assertEqual(lootfilter.unique(ink[::-1], paper[::-1], base, styles), want, (ink, paper, base))
        self.assertFalse(lootfilter.unique((250, 5, 250), (32, 198, 12), 'Heavy Belt'))

    def test_the_filter_the_game_uses(self):
        folder, d = game.folder, pathlib.Path(tempfile.mkdtemp(dir=helper.DATA))
        game.folder = lambda: d
        try:
            self.assertEqual((lootfilter.files(), lootfilter.used(), lootfilter.load().uniques), ([], None, set()))
            for n, name in enumerate(('ของเก่า.filter', 'new.filter', 'OnlineFilters/AbC123')):
                (d / name).parent.mkdir(exist_ok=True)
                (d / name).write_text(f'Show\nRarity Unique\nSetTextColor {n} 0 255\nSetBackgroundColor 9 9 9', encoding='utf-8')
                os.utime(d / name, (1e9 + n, 1e9 + n))
            for line, want in (('', 2), ('item_filter=ของเก่า.filter', 0), ('item_filter=new', 1), ('item_filter=AbC123', 2), ('item_filter=OnlineFilters\\AbC123', 2),
                               ('item_filter=gone.filter', 2), ('item_filter=', None)):
                (d / game.FILE).write_text(f'[UI]\nitem_filter_loaded_successfully=None\n{line}\nlanguage=th\n', encoding='utf-8')
                self.assertEqual(lootfilter.load().uniques, set() if want is None else {((want, 0, 255), (9, 9, 9), None)}, line)
            self.assertEqual(lootfilter.load('new.filter').uniques, {((1, 0, 255), (9, 9, 9), None)})
            self.assertEqual(lootfilter.load(''), lootfilter.Styles())
            (d / game.FILE).write_text('item_filter=new.filter', encoding='utf-8')
            self.assertEqual(lootfilter.load('gone.filter'), lootfilter.load('new.filter'))         # what the window shows then
        finally:
            game.folder = folder


class GameSettings(unittest.TestCase):
    def test_how_the_player_walks(self):
        folder, d = game.folder, pathlib.Path(tempfile.mkdtemp(dir=helper.DATA))
        try:
            for game.folder in lambda: None, lambda: d:
                self.assertEqual(game.steps(), ((), None))          # no file
            keys = '[WASD_ACTION_KEYS]\nmove_left=65\nmove_down=40 2\nuse_bound_skill9=81 2\nmove_right=0\nremove_up=9\nmove_up=87\n'
            for mode, want in (('user_input_mode=wasd\n', True), ('user_input_mode=gamepad\nlast_selected_KBM_input_mode=wasd\n', True),
                               ('user_input_mode=gamepad\nlast_selected_KBM_input_mode=mouse\n', False), ('', None)):
                (d / game.FILE).write_text('[GENERAL]\n' + mode + keys, encoding='utf-8-sig')
                self.assertEqual(game.steps(), ((65, 40, 87), want), mode)
        finally:
            game.folder = folder

    def test_true_fullscreen(self):
        for text, want in (('fullscreen=true\nborderless_windowed_fullscreen=false\n', True), ('fullscreen=true\nborderless_windowed_fullscreen=true\n', False),
                           ('fullscreen=false\nborderless_windowed_fullscreen=false\n', False), ('', False)):
            with mock.patch.object(game, 'settings', lambda: '[DISPLAY]\n' + text):
                self.assertEqual(game.exclusive(), want, text)

    def test_only_one_copy(self):
        name = f'mongpoe2-test-{os.getpid()}'
        first = screen.kernel32.CreateMutexW(None, False, name)
        self.assertTrue(screen.running(name))           # a second one, for example to read a picture
        screen.kernel32.CloseHandle(first)
        self.assertEqual([screen.running(name) for _ in range(2)], [False, True])          # the first one has ended: the next one is alone


class Settings(unittest.TestCase):
    def test_kept_on_disk(self):
        s = settings.Settings(league='Test', least=3.5, key='f8', sound=False)
        settings.save(s)
        self.assertEqual(settings.load(), s)

    def test_nonsense_falls_back(self):
        f = settings.paths.data('settings.json')
        f.write_text('{"least": -4, "shine": "x", "stay": 7, "unit": "gold", "key": 5, "key2": "f99", "more": 1, "language": "th"}', encoding='utf-8')
        s = settings.load()
        self.assertEqual((s.least, s.shine, s.stay, s.unit, s.key, s.key2, s.language), (1., 25., 7., 'auto', 'alt', 'f6', 'th'))
        for text in ('[]', '{', '', '{"least": 1' + '0' * 400 + ', "stay": NaN, "shine": Infinity}'):
            f.write_text(text, encoding='utf-8')
            self.assertEqual(settings.load(), settings.Settings())


if __name__ == '__main__':
    unittest.main()
