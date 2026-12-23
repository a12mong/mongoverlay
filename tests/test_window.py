"""The control window, without showing it: every setting has a control, and every control changes its setting."""
import gc
import pathlib
import tempfile
import tkinter as tk
import unittest
from tkinter import font, ttk

from . import helper
from mongpoe2assist.core import game, settings
from mongpoe2assist.ui import style, window
from mongpoe2assist.ui.window import DOTS, Window


class Controls(unittest.TestCase):
    def setUp(self):
        self.folder, d = game.folder, pathlib.Path(tempfile.mkdtemp(dir=helper.DATA))
        game.folder = lambda: d
        (d / 'some.filter').write_text('Show')
        self.root, self.told, self.settings = tk.Tk(), [], settings.Settings()
        self.root.withdraw()
        self.answer = True
        self.window = Window(self.root, self.settings, self)
        for n in 1, 2:
            self.window.fill(n)

    def tearDown(self):
        self.root.destroy()
        game.folder = self.folder
        self.root = self.window = None
        gc.collect()            # here and now, see tests/test_craft_window.py

    def changed(self, name):
        self.told.append(name)

    def renew(self):
        self.told.append('renew')

    picture = folder = licences = renew
    picture_of = thai_name = lambda self, name: ''

    def all(self, kind, inside=None):
        for w in (inside or self.root).winfo_children():
            if type(w) is kind:
                yield w
            yield from self.all(kind, w)

    def test_the_wheel_of_the_mouse_chooses_nothing(self):
        self.window.leagues(['Now', 'Standard'])
        boxes = [*self.all(ttk.Combobox), *self.all(ttk.Spinbox)]
        before = [b.get() for b in boxes]
        for b in boxes:
            b.event_generate('<MouseWheel>', delta=-120)
        self.assertEqual(([b.get() for b in boxes], self.told), (before, []))

    def test_every_setting(self):
        self.window.leagues(['Now', 'Standard'])
        before = {n: v for n, v in vars(settings.Settings()).items() if n != 'place'}            # that one is set by moving the window
        for c in self.all(ttk.Combobox):
            c.current(len(c['values']) - 1)
            c.event_generate('<<ComboboxSelected>>')
        for c in self.all(ttk.Checkbutton):
            c.invoke()
        for n, c in enumerate(self.all(ttk.Spinbox)):
            c.set(f'{n + 7}')
            c.event_generate('<FocusOut>')
        self.assertEqual([n for n in before if getattr(self.settings, n) == before[n]], [])
        self.assertEqual(set(self.told), set(before))
        self.assertEqual((self.settings.league, self.settings.filter), ('Standard', 'some.filter'))
        self.assertEqual((self.settings.least, self.settings.shine, self.settings.stay), (7, 8, 9))

    def test_numbers(self):
        box = next(self.all(ttk.Spinbox))
        for text, value, shown in ('1,250', 1250, '1250'), ('abc', 1250, '1250'), ('-3', 1250, '1250'), ('', 1250, '1250'), ('.5', .5, '0.5'), ('nan', .5, '0.5'):
            box.set(text)
            box.event_generate('<FocusOut>')
            self.assertEqual((self.settings.least, box.get()), (value, shown), text)

    def test_the_current_league_is_no_name(self):
        """Then the program moves on by itself when a new league starts."""
        self.window.leagues(['Now', 'Standard'])
        self.window.league.current(1)
        self.window.league.event_generate('<<ComboboxSelected>>')
        self.window.league.current(0)
        self.window.league.event_generate('<<ComboboxSelected>>')
        self.assertEqual(self.settings.league, '')

    def test_the_box_shows_the_league_in_use(self):
        for self.settings.league, want in ('', 0), ('Standard', 1), ('HC Last', 2), ('Last', 0):
            self.window.leagues(['Now', 'Standard', 'HC Now'])
            self.assertEqual(self.window.league.current(), want, self.settings.league)

    def test_no_line_is_so_long_that_letters_are_torn_apart(self):
        for name, text in vars(window).items():
            if name.endswith('_NOTE'):
                for line in text.split('\n'):
                    self.assertLessEqual(len(line.encode()), 200, line)

    def test_where_it_opens(self):
        """Where it was closed, unless that screen is gone."""
        wide, high = self.root.winfo_vrootwidth(), self.root.winfo_vrootheight()
        for place, there in ('700x800+40+30', True), ('700x800+-100+30', True), ('', False), ('700x800', False), (f'700x800+{wide + 900}+30', False), (f'700x800+40+{high + 9}', False), ('700x800+40+-500', False), ('9x9+1+1', False), ('rm -rf', False):
            self.assertEqual(self.window._seen(place), place if there else '', place)
        self.assertEqual(self.window.place, '')         # it is not to be seen now

    def test_long_lines_end_in_time(self):
        """Where Tk would tear Thai letters apart, a line is broken before, and a run of text begins anew."""
        text = 'ไม่งั้นแผนจะคิดว่าช่องนั้นว่าง และ prefix อื่นด้วย ' * 9
        self.assertEqual(''.join(style.runs(text)), text)
        self.assertLessEqual(max(len(r.encode()) for r in style.runs(text)), 200)
        self.assertEqual(style.runs('one two'), ['one two'])
        label = style.wrap(ttk.Label(self.root, text=text, font=(style.FONT, 10)), 3000)
        most, measure, line = int(str(label.cget('wraplength'))), font.Font(self.root, font=(style.FONT, 10)).measure, ''
        self.assertGreater(most, 200)
        for word in text.split(' '):
            if measure(line + word) > most:
                self.assertLessEqual(len(line.encode()), 200, line)
                line = ''
            line += word + ' '
        self.assertEqual(style.whole(self.root, 'short', (style.FONT, 10), 500), 500)

    def test_status(self):
        self.window.say('game', 'ok', 'bad')
        dot, line = self.window.lines['game']
        self.assertEqual((line.cget('text'), dot.cget('fg')), ('ok', DOTS['bad']))


class Notes(unittest.TestCase):
    def test_no_line_makes_the_note_narrower(self):
        for text in window.READS_NOTE, window.BRAIN_NOTE:
            self.assertLessEqual(max(len(l.encode()) for l in text.split('\n')), style.RUN)


if __name__ == '__main__':
    unittest.main()
