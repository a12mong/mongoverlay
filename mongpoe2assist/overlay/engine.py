"""Looking at the game when the player asks for it.

One press of a key is one look at the screen, and one press of the game's own copy key, Ctrl+C on an item, is one look at
the clipboard: the makers of the game allow programs to read either "once per manual key press"
(https://www.pathofexile.com/developer/docs).  It never looks by itself.

Two threads: one watches the keys, one reads pictures.  What they have to tell goes into the queue `news` as (what, value),
for the thread that draws:
    early   a key was pressed before there are prices: the window of the game
    clear   nothing of ours may be on the screen now; answer with `cleared.set()`
    busy    a picture was taken and is being read
    seen    a Seen
    file    (picture, Look, seconds) of a picture file
    black   the picture was empty: true Fullscreen mode
    copied  the text the player has copied in the game; None: nothing was copied; '': another program has the clipboard
    ready   other prices are in use: PriceBook, or None when there are none
    click   a Click while there are prices that outlast it
    error   a text
"""
import math
import queue
import threading
import time
import traceback
from typing import NamedTuple

from ..core import capture, clipboard, game, screen
from ..craft import item
from . import lootfilter
from .scan import KINDS, Scanner

LABELS = .16            # s after the highlight key until the game has put up all labels
GONE = .05              # s until Windows has taken our own tags off the screen
GO, ROLL = 1.5, .6      # s the view may go on moving after a click on the ground and after a roll
FRONT = .3              # s the game may take to come to the front after a click on it
COPIED = .6             # s the game has to put something on the clipboard
TURN = 0x25, 0x26, 0x27, 0x28, *map(ord, 'CGIPU')       # the arrows may open the next stash tab, and these are the game's usual keys for the inventory and for what would lie over it: no price may stay behind
ANYWHERE = {*(f'f{n}' for n in range(1, 13)), 'insert', 'pause', 'scrolllock'}          # keys that may be pressed while another program is in front: Alt and letters mean something there


class Seen(NamedTuple):
    window: screen.Window
    look: object            # scan.Look
    when: float             # time.perf_counter() of the picture
    seconds: float          # it took to read
    still: bool             # False: the picture has moved since, so tags would be in the wrong place
    behind: bool = False    # another program was in front


class Click(NamedTuple):
    """A mouse button went down in the game's window, or its wheel was turned."""
    when: float             # time.perf_counter()
    x: int                  # px of the window
    y: int
    ctrl: bool
    wheel: bool


class Engine:
    def __init__(self, settings, news, threads=4):
        self.settings, self.news, self.threads = settings, news, threads
        self.jobs, self.cleared, self.over = queue.SimpleQueue(), threading.Event(), threading.Event()
        self.scanner = None
        self.moved = 0.             # time.perf_counter() when a key that moves the player was last down, a controller used, or the mouse wheel turned
        self.rolls = 0.             # until then the view may go on moving by itself
        self.busy = False           # a picture is being taken or read
        self.began = 0.             # time.perf_counter() when that started
        self.shown = False          # set to True while there are tags on the screen
        self.keeps = ''             # and to the kind of window they belong to while a click takes away only some of them, see stash.after()
        self.clicked = -math.inf    # time.perf_counter() of the last click that has not been told yet
        self.styles = '', 0., lootfilter.Styles()
        self.steps = (), None       # what game.steps() says
        self.keys = False
        self.met = None             # handle of the window for whose picture everything is at hand
        self.both = 0.              # time.perf_counter() when Ctrl was last down together with Alt
        self.count, self.c = 0, True        # how often the clipboard had changed, and was C down, when the keys were last asked about
        self.copying = None         # while the game copies something: (that number before, when to give up, how often it has stayed the same)

    def start(self, keys=True):
        """Without `keys` nothing but pictures from files is read."""
        self.keys = keys
        for work in (self._watch, self._read) if keys else (self._read,):
            threading.Thread(target=self._guard, args=(work,), daemon=True, name=work.__name__).start()

    def stop(self):
        self.over.set()
        self.jobs.put(('stop', None))

    def use(self, book, reader):
        """New prices, or None when there are none, and the reader of the Ritual window made from them or None."""
        self.jobs.put(('use', (book, reader)))

    def picture(self, img):
        """Read a picture from a file instead of the screen."""
        self.jobs.put(('file', img))

    def meet(self, window):
        """The game lies under other windows: get ready for its picture now, or the first press takes longer. This looks at nothing."""
        self.jobs.put(('meet', window))

    def press(self, delay=0., behind=False, alt=False):
        """The player wants a look, `delay` seconds from now at the earliest. behind: also when the game is not in front. alt: it was Alt alone, and no look was meant when Ctrl follows."""
        now = time.perf_counter()
        self.jobs.put(('look', (now + delay, behind, now if alt else math.inf)))

    def _guard(self, work):
        while not self.over.is_set():
            try:
                return work()
            except Exception:       # keep going: one bad picture must not end the program
                self.news.put(('error', traceback.format_exc()))
                self.over.wait(1)

    def _watch(self):
        """Keys are asked about, not hooked: nothing the player presses is held up, and no other keys are looked at."""
        held, wheel, pads, needed, walked, copies = None, None, screen.Pads(), 0., -math.inf, False
        while not self.over.wait(.012):
            now, down = time.perf_counter(), {k for k in {self.settings.key, self.settings.key2} if k in screen.KEYS and screen.down(screen.KEYS[k])}
            ctrl = screen.down(screen.KEYS['ctrl'])         # with it Alt and C are the game's copy keys, Ctrl+C and Ctrl+Alt+C, and no look at the screen
            fresh = down - held - ({'alt', 'c'} if ctrl else set()) if held is not None else ()
            held = down
            if ctrl and 'alt' in down:
                self.both = now
            self._copy_key(now, ctrl)
            # one picture at a time, or its prices would go before they are seen; but who has walked on in the meantime wants another one
            if fresh and (not self.busy or self.moved > self.began):
                front = screen.in_front(screen.game())
                mine = fresh if front else fresh & ANYWHERE if self.settings.behind else ()
                if mine:
                    self.press(min(LABELS if k == 'alt' else 0. for k in mine), not front, mine == {'alt'})
            # the wheel scrolls lists and moves the camera: it is watched as long as that would put tags in the wrong place, and so are controllers
            if self.busy or self.shown:
                needed, wheel = now, wheel or screen.Wheel()
            elif wheel and now - needed > 1:
                wheel = wheel.close()
            steps, walks = self.steps
            turned, pushed = wheel and wheel.turned(), wheel and pads.used()
            used = any(map(screen.down, (*screen.MOVE[bool(self.keeps):], *steps))) or pushed
            if self.keeps:          # then neither click nor wheel is a step
                c = screen.down(screen.KEYS['c'])
                ctrl = ctrl or screen.down(screen.KEYS['ctrl'])         # after click and C: it goes down before them, but perhaps not before this round
                self._mouse(now, wheel, turned, ctrl)
                copies = c and (copies or ctrl)         # until it is up again: Ctrl may be let go first
                used = used or any(screen.down(k) for k in TURN if not (copies and k == screen.KEYS['c']))
            else:
                copies, self.clicked, used = False, -math.inf, used or turned
            if not used or not screen.in_front(screen.game()):          # what is typed into another program moves nothing in the game
                continue
            self.moved = now
            # only when the game's settings do not tell how the player walks. Not W: who walks with the mouse has a skill there
            if walks is None and any(map(screen.down, screen.WALK[1:])):
                walked = now
            if screen.down(screen.ROLL):
                self.rolls = max(self.rolls, now + ROLL)
            # a click is a way to go, but an attack for those who walk with the keys, unless they have just seen prices and go to pick something up
            if screen.down(screen.CLICK) and (self.shown or not (now - walked < 30 if walks is None else walks)):
                self.rolls = max(self.rolls, now + GO)

    def _mouse(self, now, wheel, turned, ctrl):
        """While there are prices that outlast a click it is told where the mouse was used. What that means for them is known to stash.after()."""
        self.clicked = now if wheel and wheel.clicked else self.clicked
        window, pressed = screen.game(), now - self.clicked < FRONT
        if not window or not (turned or pressed):
            return
        x, y = (a - b for a, b in zip(screen.pointer(), window[1:3]))
        # Windows hands click and wheel to what lies under the pointer, whichever program is in front
        if not (0 <= x < window.w and 0 <= y < window.h) or any(a <= x < a + w and b <= y < b + h for a, b, w, h in screen.over(window)):
            self.clicked = -math.inf
            return
        if turned:
            self.news.put(('click', Click(now, x, y, ctrl, True)))
        if pressed and screen.in_front(window):         # else it brings the game to the front, and counts there
            self.clicked = -math.inf
            self.news.put(('click', Click(now, x, y, ctrl, False)))

    def _copy_key(self, now, ctrl):
        """One press of the game's copy key is one look at the clipboard. The key reaches the game untouched; until the game is done only the number of changes is asked for, which Windows counts."""
        if not self.settings.copy:
            self.c, self.copying = True, None
            return
        was, held, self.count, self.c = self.count, self.c, clipboard.counter(), screen.down(screen.KEYS['c'])
        if self.c and not held and ctrl and not screen.down(screen.KEYS['shift']) and screen.in_front(screen.game()):
            self.copying = was, now + COPIED, 0         # the number from before the press: by now the game may have copied already
        if not self.copying:
            return
        before, end, same = self.copying
        same = same + 1 if self.count == was else 0
        if now < end and (self.count == before or same < 2):           # the game writes in several steps
            self.copying = before, end, same
            return
        self.copying, window = None, screen.game()
        if not screen.in_front(window):         # the player has gone on to another program
            return
        if self.count == before:
            return self.news.put(('copied', None))
        mine = clipboard.put_by(window.hwnd)
        if mine is False or (text := clipboard.text()) is None:         # what another program has put there is not read
            self.news.put(('copied', ''))
        elif mine or item.is_item(text):            # when Windows does not know who it was, it has to look like something the game writes
            self.news.put(('copied', text or None))

    def _read(self):
        scanner = self.scanner = self.scanner or Scanner(self.threads)      # the same one after an error: it holds the prices
        if scanner.reader:
            scanner.reader.forget()
        while True:
            jobs = [self.jobs.get()]
            while not self.jobs.empty():
                jobs.append(self.jobs.get())
            jobs = dict(jobs)           # of several presses only the last one counts
            if 'stop' in jobs:
                return
            if 'use' in jobs:
                scanner.use(*jobs['use'])
                self.news.put(('ready', scanner.book))
            if 'meet' in jobs:
                try:
                    capture.ready(jobs['meet'])
                    self.met = jobs['meet'].hwnd
                except OSError:         # a new window or an older Windows: `see` knows what to do then
                    pass
            if scanner.book is None:
                if 'look' in jobs:
                    self.news.put(('early', screen.game()))
                continue
            s = self.settings
            scanner.ocr.thai = {'en': False, 'th': True}.get(s.language)
            scanner.styles = self._styles(s.filter)
            if 'file' in jobs:
                t = time.perf_counter()
                self.news.put(('file', (jobs['file'], scanner.look(jobs['file'], KINDS, s.unit), time.perf_counter() - t)))
            if 'look' in jobs:
                self.began, self.busy = time.perf_counter(), True
                try:
                    self._look(scanner, *jobs['look'])
                finally:
                    self.busy = False

    def forget(self):
        """The files of the game are to be asked again at once, or may not be any more."""
        self.styles, self.steps = (self.styles[0], 0., self.styles[2] if game.allowed else lootfilter.Styles()), ((), None)

    def _styles(self, name):
        """What the player has set in the game may change at any time, so it is asked for again after a minute."""
        was, when, styles = self.styles
        if was != name or time.monotonic() - when > 60 or not when:
            self.styles, self.steps = (name, time.monotonic(), lootfilter.load(name)), game.steps()
        return self.styles[2]

    def _look(self, scanner, due, behind, alt):
        """Take one picture and read it. alt: when Alt alone was pressed for it."""
        def there(window):
            return bool(window) if behind else screen.in_front(window)

        if not there(screen.game()):
            return
        time.sleep(max(0., due - GONE - time.perf_counter()))
        # Ctrl has followed Alt: this is going to be Ctrl+Alt+C. What stands on the screen stays: when this look had to wait for another one, that may be the answer already.
        # And it stays when it was Alt+Tab, and another program is in front by now
        if self.both >= alt or not there(screen.game()):
            return
        self.cleared.clear()
        self.news.put(('clear', None))
        if not self.cleared.wait(1):
            return                      # our own tags may still be there, and would be read
        time.sleep(max(GONE, due - time.perf_counter()))
        window = screen.game()          # it may be gone or behind another window by now
        if not there(window) or self.both >= alt:
            return
        when = time.perf_counter()
        img = screen.see(window)
        if screen.black(img):
            self.news.put(('black', None))
            return
        self.news.put(('busy', window))
        s = self.settings
        look = scanner.look(img, [k for k in KINDS if getattr(s, k)], s.unit)
        took = time.perf_counter() - when
        still = self.moved < when and (self.rolls < when or not (look.kind == 'ground' or any(t.place in ('label', 'title') for t in look.tags)))
        self.news.put(('seen', Seen(window, look, when, took, still, behind)))
