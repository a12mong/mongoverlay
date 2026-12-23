"""The thread that does the slow work of the craft guide: reading pictures, fetching modifiers, working out plans.

News for the thread that draws, as ('craft', (what, value)):
    busy    a text: what is being done
    item    (Item, Gear or None): what was read
    gear    Gear of the base type the player has chosen
    plan    (Plans, Gear); the plan that never gives the item up is only there when it took no time
    keep    (that Plan or None, Gear), when it was asked for
    cannot  (Cannot, thai)
    failed  a text: why it did not work
"""
import queue
import threading
import traceback

from ..core.names import Names
from ..core.ocr import Ocr
from . import item, plan
from .mods import Bases, gather
from .sources import Library, NoPage

READING, FETCHING, PLANNING = 'กำลังอ่านไอเทม…', 'กำลังดึงข้อมูล mod…', 'กำลังคำนวณแผน…'
OFFLINE = 'ดึงข้อมูล mod จาก poe2db ไม่ได้ ตรวจอินเทอร์เน็ตแล้วลองใหม่'
NO_PAGE = 'poe2db ไม่มีรายการ mod ของฐานนี้ จึงวางแผนให้ไม่ได้'


class Bench:
    def __init__(self, news, threads=4, library=None):
        self.news, self.threads, self.library = news, threads, library or Library()
        self.jobs, self.ocr, self.sight = queue.SimpleQueue(), None, None
        self.bases, self.names = Bases(), Names()
        self.running, self.newest = False, 0
        self.turn = self.now = 0        # what was asked for before stop() is not wanted any more

    def start(self):
        """Only when the player uses it for the first time: until then it takes no memory."""
        if not self.running:
            self.running = True
            threading.Thread(target=self._run, daemon=True, name='bench').start()

    def _put(self, *job):
        self.start()
        self.jobs.put((self.turn, *job))

    def stop(self):
        """Nobody waits for what is under way."""
        self.turn += 1

    def picture(self, img, language='auto'):
        """Read an item from a picture. language: of the game, as in the settings."""
        self.newest += 1
        self._put(self._read, img, language)

    def text(self, text):
        """Read an item from the text the game copies."""
        self.newest += 1            # plans for what was there before are of no use any more
        self._put(self._parse, text)

    def base(self, name, thai=False, again=False):
        """The player says what the base type is. again: read the last picture once more with that."""
        self._put(self._base, name, thai, again)

    def plan(self, gear, level, wants, price, base_cost, thai=False, hand=None, exact=False):
        """hand: the item to begin with, as a plan.Hand; exact: nothing else may be on it in the end."""
        self.newest += 1
        self._put(self._plan, self.newest, gear, level, wants, price, base_cost, thai, hand, exact)

    def keep(self, gear, level, wants, price, base_cost, thai=False, hand=None, exact=False):
        """The same for the plan that never gives the item up: it takes longer than the others together."""
        self._put(self._keep, self.newest, gear, level, wants, price, base_cost, thai, hand, exact)

    def fresh(self, name, thai=False):
        """Ask both sites again now."""
        self._put(self._fresh, name, thai)

    # the thread

    def _say(self, what, value):
        if self.now == self.turn:
            self.news.put(('craft', (what, value)))

    def _run(self):
        while True:
            self.now, work, *args = self.jobs.get()
            try:
                work(*args)
            except OSError as e:
                self._say('failed', NO_PAGE if isinstance(e, NoPage) else OFFLINE)
                self.news.put(('log', f'craft: {e}'))
            except Exception:           # one bad picture must not end the thread
                self._say('failed', 'เกิดข้อผิดพลาด ดู log.txt ในโฟลเดอร์ข้อมูล')
                self.news.put(('log', 'craft: ' + traceback.format_exc()))

    def _gear(self, name, thai=False, fresh=False):
        self._say('busy', FETCHING)
        return gather(self.library, self.bases.get(name), thai, fresh)

    def _found(self, it):
        self._say('item', (it, self._gear(it.base, it.thai) if it.base else None))

    def _read(self, img, language):
        self._say('busy', READING)
        self.ocr = self.ocr or Ocr(self.threads)
        self.ocr.thai = {'en': False, 'th': True}.get(language)
        it, self.sight = item.look(img, self.ocr, self.names, self.bases, self._gear)
        self._found(it)

    def _parse(self, text):
        self._say('busy', READING)
        self.sight = None
        self._found(item.from_text(text, self.names, self.bases, self._gear))

    def _base(self, name, thai, again):
        if again and (s := self.sight) and s.lines:
            it = item.read(s.lines, self.names, self.bases, self._gear, s.thai, s.read, name)
            if it.mods:
                return self._found(it)
        self._say('gear', self._gear(name, thai))

    def _fresh(self, name, thai):
        gear = self._gear(name, thai, True)
        self.library.orbs(True)
        self._say('gear', gear)

    def _plan(self, number, gear, level, wants, price, base_cost, thai, hand, exact):
        if number < self.newest:            # nobody waits for this one any more
            return
        self._say('busy', PLANNING)
        try:
            what, value = 'plan', (plan.compare(gear, level, wants, price, base_cost, self._floors(), hand, exact, False), gear)
        except plan.Cannot as e:
            what, value = 'cannot', (e, thai)
        if number == self.newest:
            self._say(what, value)

    def _keep(self, number, gear, level, wants, price, base_cost, thai, hand, exact):
        if number == self.newest:
            self._say('busy', PLANNING)
            found = plan.keep(gear, level, wants, price, base_cost, self._floors(), hand, exact)
            if number == self.newest:           # nothing else has been asked for in the meantime
                self._say('keep', (found, gear))

    def _floors(self):
        try:
            return self.library.orbs()
        except OSError:
            return None             # the numbers of version 1.0 will do
