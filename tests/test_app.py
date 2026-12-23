"""What is drawn after a look, and when it goes away again. The overlay is never shown on this computer's screen."""
import gc
import os
import pathlib
import threading
import time
import unittest
from unittest import mock

from . import helper
from mongpoe2assist import app as app_module
from mongpoe2assist.core import game, screen, sound
from mongpoe2assist.overlay import lootfilter, view
from mongpoe2assist.overlay.engine import Click, Seen
from mongpoe2assist.overlay.scan import Look, Tag
from mongpoe2assist.ui.window import DOTS

GAME = screen.Window(7, 0, 0, 1920, 1080)
DIVINE, CHEAP = Tag((500, 300, 200, 30), 'label', '1 div', 300., 'Divine Orb'), Tag((500, 500, 200, 30), 'label', '2 ex', 2., "Artificer's Orb")
CELL = Tag((400, 300, 52, 52), 'cell', '1 div', 300., 'Divine Orb')


class Drawing(unittest.TestCase):
    def setUp(self):
        self.old = screen.in_front, screen.game, sound.chime, view.Overlay.over, screen.pointer, threading.excepthook
        self.front, self.chimes = True, 0
        screen.in_front, screen.game = lambda w: self.front and w is not None, lambda: GAME
        sound.chime = self.chime
        view.Overlay.over = lambda o, window: setattr(o, 'shown', None if o.empty else window)
        self.app = app_module.App()
        self.app.root.withdraw()
        self.app.book = helper.book()

    def tearDown(self):
        self.app.root.destroy()
        screen.in_front, screen.game, sound.chime, view.Overlay.over, screen.pointer, threading.excepthook = self.old
        del self.app
        gc.collect()            # here and now: what belongs to a window must not be thrown away by another thread

    def chime(self):
        self.chimes += 1

    def seen(self, *tags, kind='ground', still=True, text=(), cells=(), behind=False):
        self.app._on_seen(Seen(GAME, Look(kind, list(tags), list(text), cells), time.perf_counter(), .1, still, behind))
        return self.there()

    def there(self, *groups):
        c = self.app.overlay.canvas
        return tuple([c.itemcget(i, 'text') for i in c.find_withtag(group) if c.type(i) == 'text' and c.itemcget(i, 'state') != 'hidden'] for group in groups or ('tag', 'list'))

    def test_tags_and_the_list_of_finds(self):
        self.assertEqual(self.seen(DIVINE, CHEAP), (['1 div', '2 ex'], ['1 div', 'Divine Orb']))
        self.assertEqual(self.chimes, 1)
        self.app.engine.moved = time.perf_counter()
        self.app._fade()
        self.assertEqual(self.there(), ([], ['1 div', 'Divine Orb']))          # tags would now be in the wrong place
        self.app.list_until = 0
        self.app._fade()
        self.assertEqual((self.there(), self.app.overlay.shown), (([], []), None))

    def test_tags_make_room_for_the_tooltip_of_a_cell(self):
        at = [0, 0]
        screen.pointer = lambda: at
        both = ['1 div', '2 ex'], []
        cells = [(400, 300, 52, 52), (400, 353, 52, 52), (600, 300, 52, 52)]         # in the last one lies an item without a price
        self.assertEqual(self.seen(CELL, CELL._replace(box=cells[1], text='2 ex', worth=2.), kind='ritual', text=cells), both)
        for at[:], want in ((420, 360), (['2 ex'], [])), ((420, 310), (['1 div'], [])), ((460, 310), both), ((620, 310), ([], [])), ((660, 310), both):
            self.app._fade()
            self.assertEqual(self.there(), want, at)

    def test_the_view_moved_while_reading(self):
        self.assertEqual(self.seen(DIVINE, CHEAP, still=False), ([], ['1 div', 'Divine Orb', '2 ex', "Artificer's Orb"]))
        self.assertEqual(self.seen(CELL, kind='ritual', still=False), ([], ['จอขยับระหว่างอ่าน กดอีกครั้ง']))

    def test_nothing_to_show(self):
        self.assertEqual(self.seen(), ([], ['ไม่พบของที่มีราคา']))
        for still in True, False:
            self.assertEqual(self.seen(CHEAP._replace(worth=.2), still=still), ([], ['ไม่มีของราคาตั้งแต่ 1 ex ขึ้นไป']))
        self.assertEqual(self.chimes, 0)
        self.app._on_pictures((100, 900, False))
        self.assertEqual(self.seen(), ([], ['ยังอ่าน Ritual และคลังไม่ได้ กำลังโหลดรูปไอเทม']))
        self.app._on_pictures((100, 900, True))
        self.assertEqual(self.seen(), ([], ['ยังอ่าน Ritual และคลังไม่ได้ โหลดรูปไอเทมไม่ครบ']))
        self.app._on_pictures(None)
        self.assertEqual(self.seen(), ([], ['ไม่พบของที่มีราคา']))

    def test_names_beside_the_prices_of_an_expedition(self):
        rows = [CHEAP._replace(place='row', text='2 ex'), DIVINE._replace(place='row')]
        self.assertEqual(self.seen(*rows, kind='runeshape')[0], ['1 div', '2 ex'])
        self.app.settings.names = True
        self.assertEqual(self.seen(*rows, kind='runeshape')[0], ['1 div  Divine Orb', "2 ex  Artificer's Orb"])
        self.assertEqual(self.seen(DIVINE)[0], ['1 div'])

    def test_the_dearest_row_stands_out(self):
        for count, marked in (3, 1), (0, 0):        # a row whose number could not be read may be the dearest one
            self.seen(CHEAP._replace(place='row', text='12 ex', worth=12.), CHEAP._replace(place='row', text='10 ex', worth=10., count=count), kind='runeshape')
            c = self.app.overlay.canvas
            self.assertEqual([c.itemcget(i, 'fill') for i in c.find_withtag('tag') if c.type(i) == 'rectangle'].count(view.PLATES[2][0]), marked)

    def test_a_picture_waits_for_prices(self):
        img, asked, app = helper.scenery(), [], self.app
        f = app_module.paths.data('ภาพ.png')
        f.write_bytes(app_module.cv2.imencode('.png', img)[1].tobytes())
        app.engine.picture, app.book = asked.append, None
        app._open(str(f))
        app._on_settled(None)           # no prices could be had: keep waiting
        self.assertEqual((asked, app.waiting), ([], str(f)))
        app._on_ready(helper.book())
        app._on_settled(None)
        app._on_settled(None)
        self.assertEqual(([i.shape for i in asked], app.waiting), ([img.shape], None))

    def test_prices_of_another_league_go_at_once(self):
        self.seen(DIVINE)
        self.app._on_ready(None)
        self.assertEqual((self.there(), self.app.book), (([], []), None))

    def line(self, name):
        dot, line = self.app.window.lines[name]
        return line.cget('text'), dot.cget('fg')

    def test_what_the_window_says_about_prices(self):
        app, ok, wait, bad = self.app, *(DOTS[k] for k in ('ok', 'wait', 'bad'))
        app._on_ready(helper.prices.PriceBook('Test', time.time(), 300., 10., app.book.items))
        self.assertEqual(self.line('prices'), ('Test · เมื่อครู่ · 1 div = 300 ex', ok))
        app._on_offline('no way')
        self.assertEqual(self.line('prices'), ('Test · เมื่อครู่ · 1 div = 300 ex · โหลดราคาใหม่ไม่ได้ ใช้ราคาชุดเดิม', wait))
        app._on_offline('')
        app._on_ready(helper.prices.PriceBook('Test', time.time() - 4 * 3600, 300., 10., app.book.items, ['Runes']))
        self.assertEqual(self.line('prices'), ('Test · 4 ชั่วโมงที่แล้ว · 1 div = 300 ex · โหลดไม่ได้ 1 หมวด', wait))
        app._on_ready(None)
        app._on_offline('no way')
        self.assertEqual(self.line('prices'), ('ยังไม่มีราคา โหลดจาก poe.ninja ไม่ได้ จะลองใหม่เอง หรือกด "อัปเดตราคา"', bad))

    def test_what_the_window_says_about_the_game(self):
        self.app.black = True           # what a picture of a game in true Fullscreen looks like
        for screen.game, text, want in ((lambda: None, 'fullscreen=true', ('เกมตั้งเป็น Fullscreen อยู่ ให้เปลี่ยนเป็น Windowed หรือ Windowed Fullscreen', DOTS['bad'])),
                                        (lambda: None, '', ('ยังไม่พบหน้าต่าง Path of Exile 2', DOTS['wait'])),
                                        (lambda: GAME, 'fullscreen=true', ('อ่านภาพจากเกมไม่ได้ ให้ตั้งเกมเป็น Windowed หรือ Windowed Fullscreen', DOTS['bad']))):
            with mock.patch.object(app_module.game, 'settings', lambda: text), mock.patch.object(screen, 'minimised', lambda: False):
                self.app._status()
            self.assertEqual(self.line('game'), want)
        screen.game = lambda: None
        for text in '', 'fullscreen=true':          # the game may be a window by now all the same, minimised by the player
            with mock.patch.object(app_module.game, 'settings', lambda: text), mock.patch.object(screen, 'minimised', lambda: True):
                self.app._status()
            said, dot = self.line('game')
            self.assertEqual((said.startswith('เกมถูกย่ออยู่'), 'ถ้าเกมย่อเอง' in said, dot), (True, bool(text), DOTS['wait']))

    def test_ready_for_a_game_under_other_windows(self):
        """Once, and again after a while when Windows has refused."""
        app, asked = self.app, []
        app.engine.meet = asked.append

        def status(keys=True, behind=True, front=False, others=((0, 0, 900, 900),), met=None, later=True):
            app.engine.keys, app.settings.behind, self.front, app.engine.met = keys, behind, front, met
            app.meeting = 0. if later else app.meeting
            with mock.patch.object(screen, 'over', lambda w: list(others)):
                app._status()
            return len(asked)
        self.assertEqual([status(others=()), status(behind=False), status(keys=False)], [0] * 3)        # nothing over it; not to be read then; the second copy of the program
        self.assertEqual([status(), status(later=False), status(), status(behind=False, front=True), status(met=GAME.hwnd)], [1, 1, 2, 3, 3])
        screen.game = lambda: None
        self.assertEqual((status(), asked), (3, [GAME] * 3))

    def test_what_the_window_says_about_reading(self):
        app, ok, wait, bad = self.app, *(DOTS[k] for k in ('ok', 'wait', 'bad'))
        for app.engine.keys, pictures, want in (
                (True, None, ('พร้อม กด Alt หรือ F6 ในเกม', ok)), (False, None, ('หน้าต่างนี้อ่านเฉพาะภาพจากไฟล์', wait)),           # the second copy of the program
                (True, (1000, 1144, False), ('กำลังโหลดรูปไอเทมสำหรับ Ritual และคลัง 1,000 จาก 1,144 อย่างอื่นใช้ได้แล้ว', wait)),
                (True, (1000, 1144, True), ('โหลดรูปสำหรับ Ritual และคลังไม่ครบ ได้ 1,000 จาก 1,144 จะลองใหม่เอง อย่างอื่นใช้ได้', bad))):
            app._on_pictures(pictures)
            self.assertEqual(self.line('reader'), want)
        app._on_pictures((1000, 1144, False))
        app._on_offline('no way')           # the prices could not be loaded, so nobody asks for pictures
        self.assertEqual((self.line('reader'), app._nothing(())), (want, 'ยังอ่าน Ritual และคลังไม่ได้ โหลดรูปไอเทมไม่ครบ'))

    def test_what_a_choice_sets_going(self):
        self.app.changed('rumours')
        self.assertEqual((self.app.supply.wake.is_set(), self.app.supply.asked, self.app.engine.jobs.empty()), (True, False, True))
        self.app.changed('league')
        self.assertEqual((self.app.supply.asked, self.app.engine.jobs.get_nowait()), (True, ('use', (None, None))))         # at once, whatever the supply is doing

    def test_nothing_is_being_read_after_an_error(self):
        self.app._on_busy(GAME)
        self.assertEqual(self.there(), ([], ['กำลังอ่าน…']))
        self.app._on_error('it broke')
        self.assertEqual(self.there(), ([], []))

    def test_a_full_disk_is_no_error(self):
        real = app_module.paths.data
        app_module.paths.data = lambda *a: (_ for _ in ()).throw(OSError(28, 'No space left on device'))
        try:
            app_module.log('anything')
        finally:
            app_module.paths.data = real

    def test_a_key_before_there_are_prices(self):
        self.app._on_early(GAME)
        self.assertEqual((self.there(), self.app.overlay.shown), (([], ['ยังไม่มีราคา รอสักครู่']), GAME))
        self.app._on_early(None)

    def test_gone_with_the_game(self):
        self.seen(DIVINE)
        self.front = False
        self.app._fade()
        self.assertEqual((self.there(), self.app.overlay.shown), (([], []), None))
        self.assertEqual(self.seen(DIVINE), ([], []))           # read while the player went to another window

    def test_asked_for_while_another_program_is_in_front(self):
        """What the other program covers goes into the list, the rest stays where it is in the game, and only for a short time."""
        self.front = False
        with mock.patch.object(screen, 'over', lambda w: [(0, 450, 1920, 200)]):
            self.app._on_busy(GAME)
            self.app._fade()
            self.assertEqual(self.there()[1], ['กำลังอ่าน…'])
            seen = Seen(GAME, Look('ground', [DIVINE, CHEAP], []), time.perf_counter(), .1, True, True)
            self.app.overlay.wipe()
            self.app._on_seen(seen)
        self.assertEqual(self.there(), (['1 div'], ['1 div', 'Divine Orb', '2 ex', "Artificer's Orb"]))
        self.app._fade()
        self.assertEqual(self.there()[0], ['1 div'])            # not gone because the game is not in front
        self.assertLess(self.app.tags_until - time.perf_counter(), app_module.STAY / 2)
        self.front = True                       # the player comes back, and walks on
        self.app._fade()
        self.assertEqual(self.there()[0], ['1 div'])
        self.app.engine.moved = time.perf_counter()
        self.app._fade()
        self.assertEqual(self.there()[0], [])
        self.front = False                      # and is off again
        self.app._fade()
        self.assertEqual((self.there(), self.app.overlay.shown), (([], []), None))

    def click(self, x, y, ctrl=False, wheel=False, late=0.):
        self.app._on_click(Click(time.perf_counter() - late, x, y, ctrl, wheel))
        self.app._fade()
        return [sorted(texts) for texts in self.there('tag', 'total')]

    TAB = CELL._replace(box=(100, 300, 52, 52), side='tab'), CELL._replace(box=(200, 300, 52, 52), text='40 ex', worth=40., side='tab')
    BAG = CELL._replace(box=(1300, 600, 52, 52), text='9 ex', worth=9., side='bag'), CELL._replace(box=(1400, 600, 52, 52), text='7 ex', worth=7., side='bag')

    def test_prices_on_a_stash(self):
        self.assertEqual(self.seen(*self.TAB, *self.BAG, kind='stash'), (['1 div', '40 ex', '9 ex', '7 ex'], []))
        self.assertEqual((self.there('total'), self.chimes), ((['คลัง 1.13 div · กระเป๋า 16 ex'],), 0))
        self.assertTrue(self.line('last')[0].startswith('คลังและกระเป๋า 4 รายการ'))
        self.app._fade()
        self.assertEqual((self.app.engine.shown, self.app.engine.keeps), (True, 'stash'))
        self.assertGreater(self.app.tags_until - time.perf_counter(), app_module.STAY - 1)
        self.app.engine.moved = time.perf_counter()
        self.app._fade()
        self.assertEqual((self.there('tag', 'total'), self.app.overlay.shown, self.app.engine.keeps), (([], []), None, ''))

    def test_a_click_takes_away_what_it_may_have_made_wrong(self):
        self.seen(*self.TAB, *self.BAG, kind='stash')
        every = [['1 div', '40 ex', '7 ex', '9 ex'], ['คลัง 1.13 div · กระเป๋า 16 ex']]
        self.assertEqual(self.click(110, 310, late=5.), every)          # it was before the picture
        self.assertEqual(self.click(110, 310), [['40 ex', '7 ex', '9 ex'], ['คลัง 40 ex · กระเป๋า 16 ex']])
        self.assertEqual(self.click(1310, 610), [['40 ex', '7 ex'], ['คลัง 40 ex · กระเป๋า 7 ex']])
        self.assertEqual(self.click(400, 400), [['7 ex'], ['กระเป๋า 7 ex']])
        self.assertEqual((self.app.engine.keeps, self.app.engine.rolls), ('stash', 0.))
        self.assertEqual(self.click(1000, 300), [[], []])
        self.assertEqual((self.app.overlay.shown, self.app.engine.keeps, self.app.engine.rolls > time.perf_counter()), (None, '', True))         # that was a step
        self.seen(*self.TAB, *self.BAG, kind='stash')
        self.assertEqual(self.click(1310, 610, ctrl=True), [['7 ex'], ['กระเป๋า 7 ex']])
        self.seen(*self.TAB, *self.BAG, kind='stash')
        self.assertEqual(self.click(110, 310, wheel=True), [['7 ex', '9 ex'], ['กระเป๋า 16 ex']])
        self.seen(DIVINE)
        self.assertEqual(self.click(1000, 300), [['1 div'], []])        # for things on the ground the engine tells when the player moves
        self.app.engine.rolls = 0.
        self.seen(*self.TAB, kind='stash')
        self.assertEqual((self.click(110, 310, wheel=True), self.app.engine.rolls), ([[], []], 0.))         # and that was no step

    def test_prices_stay_when_another_program_is_in_front(self):
        """Except where it covers them, and as long as the game's window stays where it is."""
        others, at = [], [-1, -1]
        screen.pointer = lambda: at
        with mock.patch.object(screen, 'over', lambda w: others):
            for kind, tags, first in (('stash', self.TAB, (0, 0, 180, 1080)), ('ritual', [CELL, CELL._replace(box=(600, 300, 52, 52), text='40 ex', worth=40.)], (0, 0, 500, 1080)),
                                      ('runeshape', [DIVINE._replace(place='row'), CHEAP._replace(place='row')], (0, 250, 1920, 150))):
                self.front, others[:], at[:] = True, [], (-1, -1)
                every, _ = self.seen(*tags, kind=kind)
                for self.front, others[:], want in ((True, [], every), (False, [], every), (False, [first], every[1:]), (False, [(0, 0, 1920, 1080)], []), (False, [], every),
                                                    (True, [first], every[1:]), (True, [], every)):
                    self.app.looked = 0.
                    self.app._fade()
                    self.assertEqual((self.there('tag'), self.app.engine.keeps), ((want,), kind), (self.front, others))
                self.front, at[:] = False, (tags[1].box[0] + 5, tags[1].box[1] + 5)             # there is no tooltip where the other program has the pointer
                self.app._fade()
                self.assertEqual(self.there('tag'), (every,))
                screen.game = lambda: GAME._replace(x=9)
                self.app._fade()
                self.assertEqual((self.there(), self.app.overlay.shown), (([], []), None))
                screen.game = lambda: GAME
            self.front = True
            self.assertEqual(self.seen(DIVINE), (['1 div'], ['1 div', 'Divine Orb']))
            self.front = False
            self.app._fade()
            self.assertEqual(self.there(), ([], []))                # but things on the ground go as before
            self.front = True
            self.assertEqual(self.seen(DIVINE, *self.BAG, kind='stash')[1], ['1 div', 'Divine Orb'])
            self.front = False
            self.app._fade()
            self.assertEqual((len(self.there()[0]), self.there()[1]), (3, []))              # and so does the list of finds

    def test_a_window_that_moves_over_the_prices(self):
        """It is looked for every now and then. When it covers all of them our own window goes, too: even an empty one on top costs the game frames."""
        others, calls = [], []
        self.enterContext(mock.patch.object(screen, 'over', lambda w: others))
        self.enterContext(mock.patch.object(view.user32, 'ShowWindow', lambda hwnd, how: calls.append(how)))
        self.assertLess(app_module.HIDE, .5)
        self.seen(*self.TAB, kind='stash')
        self.app.list_until = 0.
        for others, want, how in ([(0, 0, 180, 1080)], ['40 ex'], []), ([(0, 0, 1920, 1080)], [], [0]), ([(0, 0, 1920, 1080)], [], []), ([], ['1 div', '40 ex'], [8]), ([], ['1 div', '40 ex'], []):
            self.app.looked = time.perf_counter()
            self.app._fade()                # not yet
            self.app.looked -= app_module.HIDE + .01
            self.app._fade()
            self.assertEqual((self.there('tag')[0], calls), (want, how), others)
            calls.clear()

    def test_read_while_another_program_is_in_front(self):
        """What it covers is listed, and comes up when the other window goes away."""
        self.front = False
        with mock.patch.object(screen, 'over', lambda w: others):
            others = [(0, 0, 180, 1080)]
            self.assertEqual(self.seen(*self.TAB, *self.BAG, kind='stash', behind=True), (['40 ex', '9 ex', '7 ex'], ['1 div', 'Divine Orb']))
            others, self.app.looked = [], 0.
            self.app._fade()
            self.assertEqual(self.there('tag'), (['1 div', '40 ex', '9 ex', '7 ex'],))
            self.front = True
            self.seen(*self.TAB, kind='stash')              # read while the player went to another program
            self.front = False
            self.assertEqual(self.seen(*self.TAB, kind='stash')[0], ['1 div', '40 ex'])

    def test_labels_beside_the_inventory_go_first(self):
        """The view moves a little even when nobody walks."""
        self.seen(DIVINE, *self.BAG, kind='stash')
        self.app._fade()
        self.assertEqual(sorted(self.there('tag')[0]), ['1 div', '7 ex', '9 ex'])
        self.app.loose_until = 0.
        self.app._fade()
        self.assertEqual((self.there('tag', 'total'), self.app.engine.keeps), ((['9 ex', '7 ex'], ['กระเป๋า 16 ex']), 'stash'))
        self.seen(DIVINE, *self.BAG, kind='stash')
        self.assertLess(self.app.loose_until - time.perf_counter(), self.app.settings.stay)

    def test_nothing_is_kept_of_what_was_cleared(self):
        for clear in (lambda: self.app._on_clear(None), lambda: self.app._on_ready(None), lambda: self.app._on_early(GAME), lambda: self.seen(DIVINE),
                      lambda: self.seen(*self.TAB, kind='stash', still=False), lambda: self.seen(kind='stash')):
            self.app.book = helper.book()
            self.seen(*self.TAB, kind='stash')
            self.app._fade()
            self.assertEqual(self.app.engine.keeps, 'stash')
            clear()
            self.app._fade()
            self.assertEqual((self.app.engine.keeps, self.app.kept), ('', None))

    def test_a_picture_file_with_a_stash(self):
        """The cells are as much smaller there as the picture."""
        img = helper.scenery()
        with mock.patch.object(view.Painter, 'tags', autospec=True) as tags, mock.patch.object(view.Painter, 'total', autospec=True) as total, mock.patch.object(self.app.root, 'winfo_screenwidth', lambda: 1000):
            self.app._on_file((img, Look('stash', list(self.TAB), [], [(100, 300, 52, 52)]), .1))
        look, size = tags.call_args[0][1:3]
        self.assertEqual(total.call_args[0][1:3], (look.tags, size))
        k = size[0] / 1920
        self.assertLess(k, 1)
        self.assertEqual((look.tags[0].box, look.cells[0]), (tuple(v * k for v in (100, 300, 52, 52)),) * 2)

    def test_gone_when_the_window_moves(self):
        for other in GAME._replace(x=300), GAME._replace(w=1600, h=900), None:
            screen.game = lambda: GAME
            self.seen(DIVINE)
            screen.game = lambda: other
            self.app._fade()
            self.assertEqual((self.there(), self.app.overlay.shown), (([], []), None))
            self.assertEqual(self.seen(DIVINE), ([], []))       # moved while the picture was read

    def test_no_file_of_the_game_is_opened(self):
        """When the player does not want that, nobody even asks where they are."""
        self.app.engine.styles = 'auto', time.monotonic(), lootfilter.Styles(frozenset({((1, 2, 3), None, None)}))
        self.app.settings.files = False
        self.app.changed('files')
        self.addCleanup(setattr, game, 'allowed', True)
        with mock.patch.object(game, 'folder', helper.folder):
            self.assertEqual((game.folder(), game.settings(), game.exclusive(), game.steps(), lootfilter.files()), (None, '', False, ((), None), []))
            self.assertEqual(self.app.engine._styles('auto'), lootfilter.Styles())
        self.app.settings.files = True
        self.app.changed('files')
        self.assertTrue(game.allowed)

    def test_settings_that_cannot_be_saved(self):
        save = app_module.settings.save
        app_module.settings.save = lambda s: (_ for _ in ()).throw(PermissionError(13, 'Access is denied'))
        try:
            app_module.App().root.destroy()
            self.app.changed('stay')            # what was chosen holds until the program ends
        finally:
            app_module.settings.save = save

    def test_nothing_of_ours_in_the_picture(self):
        self.seen(DIVINE)
        self.app.engine.cleared.clear()
        self.app._on_clear(None)
        self.assertEqual((self.there(), self.app.overlay.shown, self.app.engine.cleared.is_set()), (([], []), None, True))

    def test_an_error_does_not_stop_the_window(self):
        self.app._on_test = lambda v: 1 / 0
        self.app.news.put(('test', None))
        self.app.news.put(('ready', helper.book('Later')))
        self.app.root.after(1, self.app._tick)
        end = time.monotonic() + 2
        while self.app.book.league != 'Later' and time.monotonic() < end:
            self.app.root.update()
        self.assertEqual(self.app.book.league, 'Later')
        self.assertIn('ZeroDivisionError', app_module.paths.data('log.txt').read_text(encoding='utf-8'))


class Log(unittest.TestCase):
    def test_it_does_not_name_the_player(self):
        """Players send log.txt along when they report something, and everybody can read it there."""
        home, end = str(pathlib.Path.home()), len(app_module.paths.data('log.txt').read_text(encoding='utf-8')) if app_module.paths.data('log.txt').exists() else 0
        app_module.log(f'File "{home}{os.sep}Games{os.sep}a.py"\n{home.replace(os.sep, "/").upper()}/b.py\n{home.replace(os.sep, os.sep * 2)}{os.sep * 2}c.py')
        text = app_module.paths.data('log.txt').read_text(encoding='utf-8')[end:]
        self.assertEqual((text.count('~'), pathlib.Path.home().name.lower() in text.lower()), (3, False), text)


if __name__ == '__main__':
    unittest.main()
