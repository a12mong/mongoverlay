"""The program: control window, overlay, and the threads behind them."""
import argparse
import ctypes
import math
import os
import pathlib
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
import webbrowser
from tkinter import filedialog, messagebox

import cv2
import numpy as np

from .brain import guides, jobs
from .core import clipboard, game, paths, screen, settings, sound
from .core.names import Names
from .craft import item, plan, trade, words
from .craft.bench import Bench
from .overlay import stash, view
from .overlay.engine import GO, Engine
from .overlay.supply import Supply
from .ui.brain import Brain
from .ui.style import dark, over
from .ui.window import KEYS, Window

KINDS = {'ground': 'ของบนพื้น', 'ritual': 'Ritual', 'runeshape': 'Expedition', 'rumours': 'ข่าวลือเกาะ', 'stash': 'คลังและกระเป๋า'}
LICENCES = 'THIRD_PARTY.md'
PICTURES = [('รูปภาพ', '*.png *.jpg *.jpeg *.bmp *.webp')]
STEP = 90.      # s after an item was copied in the game in which the next step of its plan is told there: large plans take 20 s, and longer while the game is running
TRADE_GAP = 1.                  # s in which a second press of the button for the trade site is the same press
TRADE_LIMITS = (4, 10), (14, 60), (29, 300)        # so many pages of it in so many seconds: every one is a search, and one more in any of these times is the last that the site allows
STAY = 45       # s that prices stay in an open window; a step, Esc or a controller takes them away at once, a click those that it may have made wrong
HIDE = .2       # s between two looks for other windows that lie over them
MB = 1 << 20
HOME = re.compile(r'[\\/]+'.join(map(re.escape, str(pathlib.Path.home()).split(os.sep))), re.I)          # the player's own folder, however it is written


def log(text):
    """Errors go into data/log.txt, which never grows large. Players send it when they report something: their name in Windows is left out."""
    try:
        f = paths.data('log.txt')
        old = f.read_bytes()[-MB // 4:] if f.exists() and f.stat().st_size > MB else None
        with open(f, 'ab' if old is None else 'wb') as out:
            out.write((old or b'') + f'{time.strftime("%Y-%m-%d %H:%M:%S")}  {HOME.sub("~", text.rstrip())}\n'.encode())
    except OSError:         # disk full, file in use: no reason to end the program
        pass


class App:
    def __init__(self, picture=None):
        self.settings = settings.load()
        game.allowed = self.settings.files
        self.news = queue.SimpleQueue()
        self.engine = Engine(self.settings, self.news)
        self.supply = Supply(self.settings, self.engine, self.news)
        self.bench, self.shelf = Bench(self.news), guides.Shelf()
        self.workshop = jobs.Workshop(self.shelf, self.bench.names, self.news, lambda: self.book.league if self.book else '')
        self.traded = []            # when pages of the trade site were opened
        self.stepped = 0.           # when an item was copied in the game that the craft page is to plan with
        self.step = None            # and the Gear of that item, as soon as it has been read: a plan for the one before it is not told in the game
        self.sent = 0.              # when any other one was sent to that page: the game says that it is there, so it has to say when it is not
        self.brains, self.asked = None, ()          # the window of the central brain while it is open; what the last plan was asked for
        self.root = tk.Tk()
        self.root.report_callback_exception = lambda *e: self._on_error(''.join(traceback.format_exception(*e)))
        threading.excepthook = lambda a: self.news.put(('error', ''.join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback))))
        self.window = Window(self.root, self.settings, self)
        self.overlay = view.Overlay(self.root)
        self.book, self.offline, self.black, self.waiting = None, False, False, picture
        self.drawn = self.tags_until = self.list_until = 0.
        self.behind = False                         # what is shown was asked for while another program was in front
        self.checked = self.meeting = 0.
        self.kept, self.loose_until, self.looked = None, 0., 0.         # the Look whose prices outlast a click; until when those stay in it that lie on the ground
        self.answer = 0., ()                        # when the last answer to the game's copy key came, and what was drawn for it

    def run(self, keys=True):
        self.engine.start(keys)
        self.supply.start()
        if keys:            # of two copies only one works off the notes
            self.workshop.start()
        self._on_brain(None)
        self.root.protocol('WM_DELETE_WINDOW', self.quit)
        self.root.after(1, self._tick)
        self.root.mainloop()

    def quit(self):
        if self.window.place:
            self.settings.place = self.window.place
            self.changed('place')
        if self.brains and not self.brains._settle():
            return
        self.engine.stop()
        self.supply.stop()
        self.workshop.stop()
        self.root.destroy()

    # what the player does in the control window

    def changed(self, name):
        if name == 'files':
            game.allowed = self.settings.files
            self.engine.forget()
        if name == 'league':
            self.supply.turn()
        if name == 'rumours':
            self.supply.wake.set()
        try:
            settings.save(self.settings)
        except OSError as e:            # read only or in use: what was chosen holds until the program ends
            log(f'settings: {e}')

    def renew(self):
        self.supply.renew()

    def picture(self):
        f = filedialog.askopenfilename(title='เลือกภาพหน้าจอเกม', filetypes=PICTURES)
        if f:
            self._open(f)

    def folder(self):
        os.startfile(paths.folder())

    def licences(self):
        subprocess.Popen(['notepad', paths.HOME / LICENCES])        # few computers have a program for .md

    # the craft guide

    def craft_picture(self):
        f = filedialog.askopenfilename(title='เลือกภาพไอเทม', filetypes=PICTURES)
        img = self._load(f) if f else None
        if img is not None:
            self.bench.picture(img, self.settings.language)
        elif f:
            self.window.craft.failed('เปิดภาพนี้ไม่ได้')

    def craft_paste(self):
        got = clipboard.read()
        if got is None:
            self.window.craft.failed('ในคลิปบอร์ดไม่มีภาพหรือข้อความ กด Alt+PrtSc หรือ Ctrl+C ที่ไอเทมในเกมก่อน')
        elif got[0] == 'picture':
            self.bench.picture(got[1], self.settings.language)
        else:
            self.bench.text(got[1])

    def craft_bases(self):
        return self.bench.bases

    def picture_of(self, name):
        """The address of the picture of a thing, '' when it is not known."""
        item = self.book and self.book.by_name.get(name)
        return item.icon if item else ''

    def thai_name(self, name):
        return self.bench.names.thai.get(name, '')

    def craft_thai(self):
        """Is the item in Thai? The setting says so, or the last picture did."""
        item = self.window.craft.item
        return self.settings.language == 'th' or self.settings.language == 'auto' and bool(item and item.thai)

    def craft_div(self):
        """Exalted Orbs for a Divine Orb, 0 when nobody knows."""
        return self.book.div if self.book else 0.

    def craft_base(self, name, again):
        self.bench.base(name, self.craft_thai(), again)

    def craft_fresh(self, name):
        self.bench.fresh(name, self.craft_thai())

    def craft_trade(self, what, gear, about):
        """Opens a search on the trade site in the player's browser; the program itself asks that site for nothing. what: 'finished' with [Want], 'similar' with the Item that was read, or 'base' with an item level."""
        page, now = self.window.craft, time.monotonic()
        if self.book is None:
            return page.failed('ยังไม่มีราคาตลาด รอสักครู่ หรือดูแท็บ Overlay')
        if self.traded and now - self.traded[-1] < TRADE_GAP:           # a button pressed twice
            return
        wait = max([0, *(self.traded[-most] + seconds - now for most, seconds in TRADE_LIMITS if len(self.traded) >= most)])
        if wait:
            return page.say(f'เปิดเว็บเทรดถี่เกินไป เว็บจำกัดจำนวนครั้ง รออีก {math.ceil(wait)} วินาทีแล้วกดใหม่')
        try:
            query, left = (trade.base(gear, about), []) if what == 'base' else getattr(trade, what)(gear, about)
        except plan.Cannot as e:
            return page.failed(words.cannot(e, self.craft_thai()))
        address = trade.address(self.book.league, query)
        if not address:
            return page.failed('เว็บเทรดไม่มีตัวกรองสำหรับ mod เหล่านี้')
        self.traded.append(now)
        webbrowser.open(address)
        page.say('เปิดเว็บเทรดในเบราว์เซอร์แล้ว' + (f' แต่ใส่ตัวกรองนี้ให้ไม่ได้: {", ".join(m.name(self.craft_thai()) for m in left)}' if left else ''), 'wait' if left else 'ok')

    def craft_plan(self, gear, level, wants, base_cost, buy, hand=None, exact=False):
        if self.book is None:
            return self.window.craft.failed('ยังไม่มีราคาตลาด รอสักครู่ หรือดูแท็บ Overlay')
        book = self.book
        self.asked = self.window.craft.asked = buy, book, self.craft_thai(), (gear, level, wants, lambda name: (i := book.by_name.get(name)) and i.ex, base_cost, self.craft_thai(), hand, exact)
        self.bench.plan(*self.asked[3])
        return True

    def craft_keep(self):
        """The plan that never gives the item up, for what was asked last."""
        page = self.window.craft
        self.asked, page.waits = page.asked, page.plans         # it may be a card from before
        self.bench.keep(*self.asked[3])

    def craft_stop(self):
        self.bench.stop()

    def _unstepped(self, why):
        """What was copied in the game has not led to a next step: the player hears there why."""
        if time.monotonic() - self.stepped < STEP:
            self._beside(lambda size: self.overlay.note(why, size), 3 * self.settings.stay)
        self.stepped = 0.

    def _on_craft(self, news):
        (what, value), page = news, self.window.craft
        if what == 'busy':
            page.busy(value)
        elif what == 'item':
            self.sent = 0.
            if page.show_item(*value):
                self.step = value[1]
            else:
                self._unstepped(page.line.cget('text'))
        elif what == 'gear':
            page.show_gear(value, self.craft_thai())
        elif what == 'cannot':
            page.failed(words.cannot(*value))
            page.asked = page.made
            if self.step:           # else this is about the one before it
                self._unstepped(words.cannot(*value))
        elif what == 'failed':
            page.failed(value)
            self.stepped, self.sent = self.stepped or self.sent, 0.
            self._unstepped(value)
        elif what in ('plan', 'keep'):
            found, gear = value
            if gear is not page.gear_:          # something else is on the card by now
                return page.late()
            buy, book, thai, _ = self.asked

            def tell(plan):
                return words.Teller(plan, gear, lambda ex: book.money(ex, self.settings.unit), self.shelf.all(), thai, buy)
            if what == 'keep':
                page.show_keep(found, tell)
            else:
                page.show_plans(found, tell)
                if page.holds and found.later:          # the player does not want to give it up: the plan for that is still to be worked out
                    return self.craft_keep()
            if gear is self.step and time.monotonic() - self.stepped < STEP:          # it was copied in the game, so the answer is wanted there
                self._beside(lambda size: self.overlay.note(page.advice(), size), 3 * self.settings.stay)
                self.stepped = 0.

    # the central brain

    def brain(self, file=None):
        if self.brains is None:
            self.brains = Brain(self.root, self.workshop, self.shelf, self._doubts, self, self.settings.helper)
            self.workshop.look()
        self.brains.top.deiconify()
        self.brains.top.lift()
        if file:
            self.brains._mark(self.brains.library, file)

    def _doubts(self, guide):
        gear = self.window.craft.gear_
        return guides.doubts(guide, self.bench.names, self.bench.bases, gear if gear and guides.fits(guide, gear.base) == 2 else None)

    def brain_closed(self):
        self.brains = None

    def brain_saved(self):
        self._on_brain(None)

    def helper(self, name):
        self.settings.helper = name
        self.changed('helper')

    def brain_files(self):
        for f in filedialog.askopenfilenames(title='เลือกไฟล์โน้ต', parent=self.brains.top, filetypes=[('โน้ต', ' '.join('*' + s for s in jobs.NOTES))]):
            self.workshop.add('note', str(pathlib.Path(f)), tool=self.brains.tool)

    def brain_folder(self):
        f = filedialog.askdirectory(title='เลือกโฟลเดอร์โน้ต', parent=self.brains.top)
        if f and not self.workshop.add_folder(f, self.brains.tool):
            messagebox.showinfo('สมองกลาง', 'ไม่มีโน้ตใหม่หรือโน้ตที่เปลี่ยนในโฟลเดอร์นี้\nอ่านได้: ' + ' '.join(jobs.NOTES), parent=self.brains.top)

    def brain_path(self, text, tool):
        """A job for a path the player has typed, or None when there is nothing."""
        p = pathlib.Path(text)
        try:
            if p.is_dir():
                return next(iter(self.workshop.add_folder(p, tool)), True)
            return self.workshop.add('note', str(p), tool=tool) if p.is_file() and p.suffix.lower() in jobs.NOTES else None
        except OSError:
            return None

    def link(self, address):
        """A link in a plan or a guide. What a guide names was written by strangers: only pages are opened, and notes."""
        if address.startswith('guide:'):
            self.brain(address[6:])
        elif address.startswith(('https://', 'http://')):
            webbrowser.open(address)
        else:
            f = pathlib.Path(os.path.expanduser(address))
            if f.suffix.lower() in jobs.NOTES and len(f.drive) == 2 and f.is_file():            # nothing on the network: Windows would show its login to whoever has written the guide
                os.startfile(f)

    def _on_brain(self, _):
        self.window.guides(len(self.shelf.all()), self.workshop.active is not None)
        if self.brains:
            self.brains.refresh()

    @staticmethod
    def _load(f):
        try:
            return cv2.imdecode(np.fromfile(f, np.uint8), cv2.IMREAD_COLOR)
        except (OSError, cv2.error):
            return None

    def _open(self, f):
        img = self._load(f)
        if img is None or min(img.shape[:2]) < 200:
            messagebox.showerror('mongpoe2assist', 'เปิดภาพนี้ไม่ได้')
        elif self.book is None:
            self.waiting = f
            self.window.say('last', 'รอราคาก่อน แล้วจะอ่านภาพนี้ให้', 'wait')
        else:
            self.engine.picture(img)

    # news from the threads

    def _tick(self):
        self.root.after(15, self._tick)         # first of all: whatever goes wrong below, the next round comes
        for _ in range(100):
            try:
                what, value = self.news.get_nowait()
            except queue.Empty:
                break
            getattr(self, '_on_' + what)(value)
        self._fade()
        if time.perf_counter() - self.checked > 1:
            self.checked = time.perf_counter()
            self._status()
            if self.brains:
                self.brains.tick()

    def _on_early(self, window):
        if window:
            self._clear()
            self.overlay.note('ยังไม่มีราคา รอสักครู่', (window.w, window.h))
            self.overlay.over(window)
            self.behind = not screen.in_front(window)
            self.list_until = time.perf_counter() + 1.5

    def _clear(self):
        self.kept = None
        self.overlay.clear()

    def _on_clear(self, _):
        self._clear()
        self.root.update_idletasks()
        self.engine.cleared.set()

    def _on_busy(self, window):
        if self.answer[0] > self.engine.began:          # what the player has copied since has its answer there
            return
        self.overlay.note('กำลังอ่าน…', (window.w, window.h))
        self.overlay.over(window)
        self.behind = not screen.in_front(window)
        self.list_until = time.perf_counter() + 10

    def _on_click(self, click):
        """Something was moved, or another tab opened: the prices that may be wrong now go, the others stay."""
        o = self.overlay
        if not self.kept or not o.shown or click.when < self.drawn:
            return
        size = o.shown.w, o.shown.h
        left = stash.after(self.kept, click.x, click.y, size, click.ctrl, click.wheel)
        if not left and not click.wheel:            # the player is on the way to somewhere else
            self.engine.rolls = max(self.engine.rolls, click.when + GO)
        self._keep(left, size)

    def _keep(self, left, size):
        """Only these tags are left of what is kept."""
        o = self.overlay
        o.drop([t for t in self.kept.tags if t not in left])
        self.kept = self.kept._replace(tags=left) if left else None
        o.wipe('total' if left else 'tag')
        o.total(left, size, self._money)

    def _money(self, ex):
        return self.book.money(ex, self.settings.unit)

    def _on_seen(self, seen):
        s, now, o, size, tags = self.settings, time.perf_counter(), self.overlay, (seen.window.w, seen.window.h), seen.look.tags
        stands = now < self.list_until and self.answer[1] and self.answer[1] == o.canvas.find_withtag('list')            # the answer to Ctrl+C has not been taken away or replaced
        stays = stands and seen.when < self.answer[0]           # and stays for its time when this look is older
        o.wipe('tag' if stays else 'all')
        self.kept = None
        self.black = False
        self.window.say('last', f'{KINDS[seen.look.kind]} {len(tags)} รายการ ใช้เวลา {seen.seconds:.1f} วินาที')
        keep = seen.look.kind in stash.KEPT and bool(tags)
        here = screen.game() == seen.window and (seen.behind or keep or screen.in_front(seen.window))
        still = here and seen.still and self.engine.moved < seen.when
        self.behind = here and seen.behind and not screen.in_front(seen.window)
        if not here:
            return
        # a price in the middle of another program's window belongs to nothing there: it goes into the list
        others = screen.over(seen.window) if self.behind or keep else []
        hidden = [t for t in tags if view.under(t.box, others)] if self.behind else []
        if still:
            o.tags(seen.look._replace(tags=[t for t in tags if keep or t not in hidden]), size, s.least, s.shine, self.book.div, s.names)
            o.total(tags, size, self._money)
            if keep:
                self.kept = seen.look
                o.cover(others)
        # when the view has moved on there is no place for tags: then the list names everything that would have got one
        rows = view.finds(tags, s.shine if still else min(s.least, s.shine), hidden, s.least)
        self.drawn = seen.when
        self.tags_until, self.list_until = now + (STAY if keep else s.stay), self.list_until if stays else now + 2 * s.stay
        self.loose_until = now + s.stay
        if rows and not stays:
            o.list(rows, size, s.shine, self.book.div)
        elif o.empty:
            o.note(self._nothing(tags) if still or all(t.place == 'label' for t in tags) else 'จอขยับระหว่างอ่าน กดอีกครั้ง', size)
            self.list_until = now + 1.5
        o.over(seen.window)
        if s.sound and any(not t.side and view.level(t.worth, s.shine, self.book.div) > 1 for t in tags):
            sound.chime()

    def _nothing(self, tags):
        """Why no price is shown."""
        if tags:
            return f'ไม่มีของราคาตั้งแต่ {self.book.money(self.settings.least, self.settings.unit)} ขึ้นไป'
        if self.pictures:
            return 'ยังอ่าน Ritual และคลังไม่ได้ ' + ('โหลดรูปไอเทมไม่ครบ' if self.pictures[2] or self.offline else 'กำลังโหลดรูปไอเทม')
        return 'ไม่พบของที่มีราคา'

    def _on_copied(self, text):
        """What the player has copied in the game: its price stands over the game as after a look, and what can be crafted goes to the craft page. No window of ours comes to the front."""
        s, o, rows = self.settings, self.overlay, []
        it = item.copied(text, self.bench.names, self.bench.bases) if text and item.is_item(text) else None
        if text and not it:             # no item: it comes from the chat
            return
        if it:
            # one by one: of all together finds() would name only the first eight
            unique, rows = it.rarity == 'unique', [r for t in item.what_is(it, self.book, s.unit) for r in view.finds([t], 0)] if self.book else []
            craft = it.base in self.bench.bases and not unique and (it.riddle or not rows)         # also when it only may be a unique
            if craft:
                self.stepped = time.monotonic() if self.window.crafts(it.base) else 0.
                self.step, self.sent = None, 0. if self.stepped else time.monotonic()
                self.bench.text(text)
                note = 'กำลังหาขั้นต่อไป…' if self.stepped else f'{it.name or it.base} อยู่ในหน้า Craft Guide แล้ว'
            elif it.base:
                note = f'ไม่มีราคาของ {unique and it.name or it.base}' if self.book else 'ยังไม่มีราคา รอสักครู่'
            else:
                note = f'ไม่รู้จัก {it.name or "ไอเทมนี้"}'
            self.window.say('last', '{1} {0}'.format(*rows[0]) if rows else note)
            if rows and it.riddle:
                rows += [('?', 'หรือ Unique อื่นที่ตอนนี้ไม่มีใครขาย', 0.)] + [('?', 'ถ้าไม่ใช่ Unique ไอเทมอยู่ในหน้า Craft Guide แล้ว', 0.)] * craft
        else:
            note = 'ไม่ได้คัดลอกอะไรมา ชี้ที่ไอเทมแล้วกดใหม่' if text is None else 'โปรแกรมอื่นใช้คลิปบอร์ดอยู่ กดใหม่อีกครั้ง'
        if self._beside(lambda size: o.list(rows, size, s.shine, self.book.div) if rows else o.note(note, size), 2 * s.stay if rows else 3) and not it:
            self.answer = 0., ()

    def _beside(self, draw, stay):
        """Something stands at the left edge of the game for so many seconds; not when the player has gone on to another program. draw(size) puts it there."""
        window = screen.game()
        if not screen.in_front(window):
            return False
        self.overlay.wipe('list')
        draw((window.w, window.h))
        self.overlay.over(window)
        now, self.behind = time.perf_counter(), False
        self.answer = now, self.overlay.canvas.find_withtag('list')
        self.list_until = now + stay
        return True

    def _on_file(self, value):
        img, look, seconds = value
        s = self.settings
        k = min(1, .9 * self.root.winfo_screenwidth() / img.shape[1], .85 * self.root.winfo_screenheight() / img.shape[0])
        small = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else img
        size = small.shape[1::-1]
        top = tk.Toplevel(self.root)
        top.title(f'{KINDS[look.kind]} {len(look.tags)} รายการ ใช้เวลา {seconds:.1f} วินาที' if look.tags else self._nothing(()))
        top.resizable(False, False)
        dark(top)
        canvas = tk.Canvas(top, width=size[0], height=size[1], highlightthickness=0, bd=0)
        canvas.pack()
        top.photo = tk.PhotoImage(master=canvas, data=cv2.imencode('.ppm', small)[1].tobytes())
        canvas.create_image(0, 0, image=top.photo, anchor='nw')
        look = look._replace(tags=[t._replace(box=tuple(v * k for v in t.box)) for t in look.tags], text=[tuple(v * k for v in b) for b in look.text], cells=[tuple(v * k for v in b) for b in look.cells])
        p = view.Painter(canvas)
        p.tags(look, size, s.least, s.shine, self.book.div, s.names)
        p.total(look.tags, size, self._money)
        p.list(view.finds(look.tags, s.shine), size, s.shine, self.book.div)
        over(top, self.root, *size)

    def _on_black(self, _):
        self.black = True
        self._status()

    def _on_ready(self, book):
        if self.book and not book:
            self._clear()               # another league: what is on the screen is not true there
        self.book = book
        if book and not {i.name for i in book.items} <= self.bench.names.listed:          # things that are newer than the table of names
            self.bench.names = self.workshop.names = Names(i.name for i in book.items)
        self._status()

    def _on_settled(self, _):
        if self.waiting:
            f, self.waiting = self.waiting, None
            self._open(f)

    def _on_leagues(self, names):
        self.window.leagues(names)

    def _on_pictures(self, value):
        self.pictures = value
        self._status()

    def _on_offline(self, text):
        self.offline = bool(text)
        if text:
            log('offline: ' + text)
        self._status()

    def _on_log(self, text):
        log(text)

    def _on_error(self, text):
        log(text)
        self.overlay.wipe('list')           # it may say that a picture is being read
        self.window.say('last', 'เกิดข้อผิดพลาด ดู log.txt จากปุ่ม "เปิดโฟลเดอร์ข้อมูล" ในแท็บ "อื่น ๆ"', 'bad')

    # the screen

    def _fade(self):
        """Take away what is no longer true."""
        o, now = self.overlay, time.perf_counter()
        self.engine.shown, self.engine.keeps = bool(o.shown), self.kept.kind if o.shown and self.kept else ''
        if not o.shown:
            return
        front = screen.in_front(o.shown)
        self.behind = self.behind and not front
        away = screen.game() != o.shown or not (front or self.behind or self.kept)          # also when it was moved or has another size now
        if away or self.engine.moved > self.drawn or now > self.tags_until:
            self.kept, self.engine.keeps = None, ''
            o.wipe('tag')
        if away:
            return o.clear()
        if self.kept:
            if now > self.loose_until and any(t.place in ('label', 'title') for t in self.kept.tags):           # the view may have moved a little without anybody's doing
                self._keep([t for t in self.kept.tags if t.place not in ('label', 'title')], (o.shown.w, o.shown.h))
            if now - self.looked > HIDE:
                self.looked = now
                o.cover(screen.over(o.shown))
        if now > self.list_until or not (front or self.behind):
            o.wipe('list')
        if o.cells:
            x, y = screen.pointer()
            o.aside(*(x - o.shown.x, y - o.shown.y) if front else (-1, -1))         # over another program it points at nothing in the game
        if o.empty:
            o.hide()

    pictures = None

    def _status(self):
        say, s = self.window.say, self.settings
        w = screen.game()
        full = w is None and game.exclusive()       # no proof while the game is running: when it is made a window, it does not write that down at once
        if w is None and screen.minimised():
            say('game', 'เกมถูกย่ออยู่ จึงไม่มีภาพให้อ่าน เปิดหน้าต่างเกมขึ้นมาก่อน' + (' ถ้าเกมย่อเองเมื่อสลับโปรแกรม ให้ตั้งเป็น Windowed' if full else ''), 'wait')
        elif full:
            say('game', 'เกมตั้งเป็น Fullscreen อยู่ ให้เปลี่ยนเป็น Windowed หรือ Windowed Fullscreen', 'bad')
        elif w is None:
            say('game', 'ยังไม่พบหน้าต่าง Path of Exile 2', 'wait')
        elif self.black or screen.exclusive():
            say('game', 'อ่านภาพจากเกมไม่ได้ ให้ตั้งเกมเป็น Windowed หรือ Windowed Fullscreen', 'bad')
        else:
            say('game', f'พบแล้ว {w.w}×{w.h}')
        if w and self.engine.keys and self.engine.met != w.hwnd and time.perf_counter() > self.meeting and (s.behind or screen.in_front(w)) and screen.over(w):
            self.meeting = time.perf_counter() + 10         # Windows may not know a new window yet: then it is asked again
            self.engine.meet(w)
        if self.book is None:
            say('prices', 'ยังไม่มีราคา โหลดจาก poe.ninja ไม่ได้ จะลองใหม่เอง หรือกด "อัปเดตราคา"' if self.offline else 'กำลังโหลดราคา…', 'bad' if self.offline else 'wait')
            say('reader', 'รอราคา', 'wait')
            return
        age = (time.time() - self.book.when) / 60
        old = 'เมื่อครู่' if age < 1 else f'{age:.0f} นาทีที่แล้ว' if age < 90 else f'{age / 60:.0f} ชั่วโมงที่แล้ว' if age < 2880 else f'{age / 1440:.0f} วันที่แล้ว'
        lost = ' · โหลดราคาใหม่ไม่ได้ ใช้ราคาชุดเดิม' if self.offline else f' · โหลดไม่ได้ {len(self.book.failed)} หมวด' if self.book.failed else ''
        say('prices', f'{self.book.league} · {old} · 1 div = {self.book.money(self.book.div, "ex")}{lost}', 'wait' if lost or age > 180 else 'ok')
        if self.pictures:
            done, total, stuck = self.pictures
            stuck = stuck or self.offline           # without a connection nothing is being loaded
            say('reader', ('โหลดรูปสำหรับ Ritual และคลังไม่ครบ ได้ {:,} จาก {:,} จะลองใหม่เอง อย่างอื่นใช้ได้' if stuck else
                           'กำลังโหลดรูปไอเทมสำหรับ Ritual และคลัง {:,} จาก {:,} อย่างอื่นใช้ได้แล้ว').format(done, total), 'bad' if stuck else 'wait')
        elif not self.engine.keys:
            say('reader', 'หน้าต่างนี้อ่านเฉพาะภาพจากไฟล์', 'wait')
        else:
            keys = ' หรือ '.join(KEYS[k] for k in dict.fromkeys((s.key, s.key2)) if k)
            say('reader', f'พร้อม กด {keys} ในเกม' if keys else 'ยังไม่ได้เลือกปุ่มอ่านจอ', 'ok' if keys else 'bad')


def main():
    args = argparse.ArgumentParser(prog='mongpoe2assist', description='ราคาตลาดบนจอเกม Path of Exile 2')
    args.add_argument('--picture', metavar='FILE', help='อ่านภาพหน้าจอเกมจากไฟล์แทนจอจริง')
    args = args.parse_args()
    screen.real_pixels()
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('mongpoe2assist')     # its own place and icon in the taskbar
    alone = not screen.running('mongpoe2assist')
    if not alone and not args.picture:
        ctypes.windll.user32.MessageBoxW(None, 'โปรแกรมเปิดอยู่แล้ว', 'mongpoe2assist', 0x40)
        return 1
    screen.step_back()
    App(args.picture).run(keys=alone)       # two copies would look twice when a key is pressed once
    os._exit(0)         # at once: downloads that are under way would keep the program alive without a window


if __name__ == '__main__':
    sys.exit(main())
