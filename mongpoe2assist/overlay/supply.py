"""Keeps prices, and the pictures of the items, up to date in the background.

News for the thread that draws, as (what, value):
    leagues     names, the current one first
    pictures    (done, total, did the last try fail?) as long as pictures are missing without which the Ritual window cannot be read, then None
    offline     a text: why there are no new prices, the last known ones stay in use; '' when all is well again
    settled     None: all that can be had now is there
    log         a text: something that need not trouble the player
"""
import math
import threading
import time
import traceback

from ..core import icons, prices, screen
from . import ritual, rumours

EVERY = 1800                            # s between two downloads; the site itself renews its prices about once an hour
AGAIN = 60, 120, 300, 900, 1800         # s until the next try after a failure
HAND = 60                               # s between two downloads asked for by hand


class Supply:
    def __init__(self, settings, engine, news):
        self.settings, self.engine, self.news = settings, engine, news
        self.wake, self.over = threading.Event(), False
        self.asked, self.ready = False, False
        self.answered = set()       # pictures the server has answered for, also when it has none
        self.fetched, self.league, self.book = -math.inf, '', None
        self.chosen = None          # what the setting said when `league` was made of it

    def start(self):
        threading.Thread(target=self._run, daemon=True, name='supply').start()

    def stop(self):
        self.over = True
        self.wake.set()

    def renew(self):
        """The player wants fresh prices now."""
        self.asked = True
        self.wake.set()

    def turn(self):
        """The player has chosen another league. The prices of the old one are wrong prices, also as long as the new ones are on their way."""
        self.engine.use(None, None)
        self.chosen = None          # to be handed out again even if the player has turned back to the old one by the time this is noticed
        self.renew()

    def _run(self):
        failed, names = 0, prices.saved_leagues()
        if names:
            self.news.put(('leagues', names))
        while not self.over:
            try:
                self._turn_to(names)            # what is known from last time is there at once, also without a connection
                if not self.league or time.monotonic() - self.fetched > EVERY:
                    names = self._leagues() or names
                    self._turn_to(names)
                now = time.monotonic()
                if self.book is None or not 0 <= time.time() - self.book.when < EVERY or self.asked and now - self.fetched > HAND:
                    self.fetched = now
                    self.book = prices.refresh(self.league)
                    self._hand_out()
                    if self.book.failed:
                        self.news.put(('log', 'no new prices: ' + ', '.join(self.book.failed)))
                self.asked, failed = False, 0
                self.news.put(('offline', ''))
                self._rumours()
                pause = min(self._pictures(), max(1, self.book.when + EVERY - time.time()))
            except OSError as e:
                pause = AGAIN[min(failed, len(AGAIN) - 1)]
                failed, self.asked = max(1, failed + (not self.asked)), False       # tries by hand do not make the pauses longer
                self.news.put(('offline', str(e)))
            except Exception:
                pause = EVERY
                self.news.put(('error', traceback.format_exc()))
            self.news.put(('settled', None))
            self._sleep(pause, failed)

    def _leagues(self):
        try:
            names = prices.leagues()
        except OSError as e:
            if not self.league:
                raise
            self.news.put(('log', f'leagues: {e}'))         # the league that is known will do
            return None
        self.news.put(('leagues', names))
        return names

    def _turn_to(self, names):
        """Use the league the player has chosen, see prices.current()."""
        chosen, old = self.settings.league, self.book
        league = prices.current(chosen, names)
        if (chosen, league) != (self.chosen, self.league):
            if league != self.league:
                self.league, self.book = league, prices.load(league)
            self.chosen, self.ready = chosen, False
            if self.book:
                self._hand_out()
            elif old:
                self.engine.use(None, None)         # the prices of another league are wrong prices

    def _rumours(self):
        """What the rumours of islands mean. Nothing else waits for this, so a failure is no reason to stop."""
        if self.settings.rumours:
            try:
                if rumours.refresh():
                    self._hand_out()
            except OSError as e:
                self.news.put(('log', f'rumours: {e}'))

    def _pictures(self):
        """Fetch the pictures that are missing; returns the seconds until the next round."""
        while new := [u for u in icons.missing(self.book.links) if u not in self.answered]:
            have = len(self.book.links) - len(new)
            again = icons.fetch(new, lambda done, total: self.readable or self.news.put(('pictures', (have + done, have + total, False))), self.wake.is_set)
            stopped, lost = again and self.wake.is_set(), len(icons.missing(new))       # stopped: the player wants something that comes first
            self.answered.update(set(new) - set(again))
            self._hand_out(not stopped)     # damaged pictures turn up here, and are missing from then on
            if lost and not stopped:
                self.news.put(('log', f'pictures: {lost} of {len(new)} could not be had'))
            if again:
                return AGAIN[2]
            if not self.readable:           # most of them are not where the site says: perhaps they are later
                self.answered.clear()
                break
        return EVERY

    readable = False        # the Ritual window can be read

    def _hand_out(self, stuck=False):
        """Give new prices to the reader of the screen; the Ritual window can be read once most pictures are there."""
        if self.settings.league != self.chosen:         # the player has just chosen another league: the next round turns to it
            return
        if not self.ready:          # making the reader of the Ritual window takes a moment: the rest can start already
            self.engine.use(self.book, None)
            self.ready = True
        links = self.book.links
        lost = len(icons.missing(links))
        self.readable = lost < .05 * len(links)
        self.news.put(('pictures', None if self.readable or not links else (len(links) - lost, len(links), stuck)))
        reader = ritual.Reader(self.book) if self.readable else None
        if self.settings.league == self.chosen:
            self.engine.use(self.book, reader)

    def _sleep(self, pause, failed):
        """Until the time is up, and after that until the game is running: nobody needs fresh prices without it."""
        until = time.monotonic() + pause
        while not self.wake.wait(5 if time.monotonic() > until else min(30, max(.1, until - time.monotonic()))):       # a long wait stands still while the computer sleeps
            if time.monotonic() > until and (failed or screen.game()):
                break
        self.wake.clear()
