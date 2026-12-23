"""The page for crafting and the window of the central brain, without showing them, and what the program does between them and the threads."""
import base64
import gc
import gzip
import json
import pathlib
import queue
import struct
import tempfile
import time
import unittest
from unittest import mock

import numpy as np

from . import crafting, helper
from .test_brain import fake
from .test_craft_item import ALT, OWN
from mongpoe2assist import app as app_module
from mongpoe2assist.brain import jobs, models
from mongpoe2assist.core import clipboard, screen
from mongpoe2assist.craft import sources, worth
from mongpoe2assist.craft.bench import NO_PAGE, OFFLINE
from mongpoe2assist.craft.item import Found, Item
from mongpoe2assist.craft.reach import reach
from mongpoe2assist.overlay import view
from mongpoe2assist.ui import brain as brain_window
from mongpoe2assist.ui import craft as craft_page
from mongpoe2assist.ui import style
from mongpoe2assist.ui.style import DOTS

GEAR = crafting.gear()
LIFE, MANA, FIRE, COLD = ('+# to maximum Life', 60), ('+# to maximum Mana', 20), ('+#% to Fire Resistance', 60), ('+#% to Cold Resistance', 40)


def every(widget):
    """A widget and all that is in it."""
    yield widget
    for w in widget.winfo_children():
        yield from every(w)


def words(widget):
    """What can be read there, wherever it stands."""
    out = []
    for w in every(widget):
        if isinstance(w, style.Name):
            out.append(w.text)
        elif w.winfo_class() == 'Text':
            out.append(w.get('1.0', 'end-1c'))
        elif w.winfo_class() == 'Canvas':
            out.append(' '.join(w.itemcget(i, 'text') for i in w.find_all() if w.type(i) == 'text'))
        elif 'text' in w.keys():
            out.append(str(w.cget('text')))
    return out


class Whole(unittest.TestCase):
    """The program itself, with made-up modifiers and the stand-in for the models."""

    def setUp(self):
        helper.empty()
        self.mode, self.old = 'ok', (view.Overlay.over, screen.game)
        view.Overlay.over, screen.game = lambda o, w: None, lambda: None
        self.app = app_module.App()
        self.app.root.withdraw()
        self.app.book = helper.prices.PriceBook('Test', time.time(), 300., 10., [helper.prices.Item(n, ex, 'Currency') for n, ex in crafting.PRICES.items()])
        self.app.workshop.ask = fake(lambda: self.mode)
        gather = lambda library, base, thai=False, fresh=False: GEAR._replace(base=base)            # noqa: E731
        self.gather = mock.patch('mongpoe2assist.craft.bench.gather', gather)
        self.gather.start()
        self.orbs = mock.patch.object(sources.Library, 'orbs', lambda *a: {})
        self.orbs.start()
        self.paid = False
        self.asks = mock.patch.object(models, 'billed', lambda: self.paid)          # the real one starts a program
        self.asks.start()
        self.page = self.app.window.craft

    def tearDown(self):
        self.gather.stop()
        self.orbs.stop()
        self.asks.stop()
        self.app.workshop.stop()
        if self.app.brains:
            self.app.brains.top.destroy()
        self.app.root.destroy()
        view.Overlay.over, screen.game = self.old
        self.app = self.page = self.win = None
        gc.collect()            # here and now: the thread that works out plans must not be the one that throws the parts of a window away, for it would wait a second for each

    def until(self, true, most=30):
        """Hands the news of the threads to the window until something is the case."""
        end = time.monotonic() + most
        while not true():
            self.assertLess(time.monotonic(), end, self.page.line.cget('text'))
            try:
                what, value = self.app.news.get(timeout=.05)
            except queue.Empty:
                continue
            self.assertNotEqual(what, 'error', value)
            getattr(self.app, '_on_' + what)(value)
        self.app.root.update_idletasks()

    def put(self, img):
        self.app.bench.picture(img)
        self.until(lambda: self.page.item is not None)

    @property
    def said(self):
        return self.page.line.cget('text')

    @property
    def shown(self):
        """All words of the plan."""
        return '\n'.join(words(self.page.out))

    @property
    def links(self):
        return {a for w in every(self.page.out) if isinstance(w, style.Prose) for a in w.links.values()}


class Crafting(Whole):
    def have(self, *mods, level=82, base='Sapphire Ring', rest=(), state=''):
        """An item as if it had been read. mods: (text, level of the tier)."""
        found = [(m := crafting.find(GEAR, t), next(x for x in m.tiers if x.level == l)) for t, l in mods]
        item = Item(base, level, tuple(Found(m, tier.level, tuple(low for low, _ in tier.ranges), True, tier.text) for m, tier in found), rest, state)
        self.page.show_item(item, GEAR._replace(base=self.app.bench.bases.get(base)))

    def line(self, text):
        return next(l for l in self.page.lines if text in l.mod.text)

    def planned(self):
        self.page._go()
        self.until(lambda: self.page.dot.cget('fg') == DOTS['ok'] and self.said.startswith('แผน'))

    def test_from_a_picture_to_a_plan(self):
        self.put(crafting.tooltip('Doom Grip', 'Sapphire Ring', ALT, 82, OWN))
        self.assertEqual((self.page.base.get(), self.page.level.get(), len(self.page.wants())), ('Sapphire Ring', '82', 4))
        self.assertEqual([(w.mod.text, w.level) for w in self.page.wants()][:2], [('+# to maximum Life', 60), ('+# to maximum Mana', 20)])
        self.page.lines[2].tick.invoke()                # too dear
        self.assertEqual((len(self.page.wants()), self.page.hand()), (3, None))
        guide = self.app.shelf.save('# ของฉัน\nฐาน: Rings\n\n## ขั้นตอน\n1. ก\n   ใช้: Greater Orb of Transmutation, Orb of Transmutation, Perfect Orb of Transmutation, Orb of Alchemy\n')
        self.planned()
        for part in 'ขั้นตอน', 'จุดที่ควรหยุด', 'ต้นทุนเฉลี่ย', 'ของฉัน ขั้น 1', '+40 to maximum Life (T2 ขึ้นไป)', 'Orb of Transmutation':
            self.assertIn(part, self.shown)
        self.assertNotIn('Fire Resistance (', self.shown)
        self.assertIn('guide:' + guide, self.links)
        self.assertEqual(list(self.page.tellers), ['white'])            # it is no item of the player's
        for w in every(self.page.out):                  # what is folded opens
            if w.winfo_class() == 'TButton' and '▸' in w.cget('text'):
                w.invoke()
        self.assertIn('poe2db', self.shown)

    def test_what_was_read_can_be_put_right(self):
        self.put(crafting.tooltip('Doom Grip', 'Sapphire Ring', [('prefix', 1, '+77 to maximum Life'), ALT[2]], 82))
        life, fire = self.page.lines
        self.assertEqual((life.sure, fire.sure), (False, True))
        self.assertIn('ไม่แน่ใจ', self.said)
        self.assertIn('อ่านไม่แน่ใจ', ' '.join(words(self.page.rows)))
        life.box.current(1)
        life.box.event_generate('<<ComboboxSelected>>')
        self.assertEqual((self.page.wants()[0].level, life.sure), (60, True))
        self.page._choose('prefix', life)
        self.page.find.insert(0, 'mana')
        self.page._found(new=True)
        mana, = self.page.listed
        self.page._tiers(mana)
        self.assertIn('T5   10–19', ' '.join(words(self.page.found)))
        self.page._take(mana.mod, 75)
        self.assertEqual([(w.mod.text, w.level) for w in self.page.wants()], [('+# to maximum Mana', 75), ('+#% to Fire Resistance', 75)])
        self.page._drop(self.page.lines[0])
        self.assertEqual([w.mod.text for w in self.page.wants()], ['+#% to Fire Resistance'])
        self.assertNotIn('maximum', ' '.join(words(self.page.rows)))
        self.page.mine.set(True)                        # the item has it all the same, and the plan has to know that
        self.page._draw()
        self.assertEqual([m.text for m, *_ in self.page.hand().mods], ['+# to maximum Life', '+#% to Fire Resistance'])
        self.assertIn('maximum Life', ' '.join(words(self.page.rows)))

    def test_choosing_a_modifier(self):
        """The list knows what can come to this side, how likely it is, and what cannot be together."""
        self.have(LIFE, MANA, level=65)
        self.page._choose('suffix')
        self.assertEqual({r.mod.affix for r in self.page.reach}, {'suffix'})
        fire = next(r for r in self.page.reach if r.mod.text == '+#% to Fire Resistance')
        self.assertAlmostEqual(sum(r.chance for r in self.page.reach if r.mod.kind == 'normal'), 1 - sum(r.chance for r in reach(GEAR, 65, [l.mod for l in self.page.lines]) if r.mod.affix == 'prefix' and r.mod.kind == 'normal'))
        self.assertEqual((fire.tiers[0][2], fire.gifts), (0, ('Greater Essence of Testing',)))          # the best tier needs a better item
        self.page._take(next(r.mod for r in self.page.reach if r.mod.text == '+# to Level of all Skills'), 60)
        self.assertIsNone(self.page.open)
        self.page._choose('suffix')
        twin = next(r for r in self.page.reach if r.mod.text == '+# to Level of all Minion Skills')
        self.assertFalse(twin.free)
        self.page.find.insert(0, 'minion')
        self.page._found(new=True)
        self.assertIn('มีกลุ่มเดียวกันอยู่แล้ว', ' '.join(words(self.page.found)))
        for typed, some in ('เรียก', 0), ('minion level', 1), ('nothing like it', 0), ('FIRE', 1):
            self.assertEqual(len(self.page.matching(typed)), some, typed)
        self.page._close()
        self.page.lines[0].mark = ''
        self.page.mine.set(True)
        self.page._mark(self.page.lines[0], 'fractured')
        self.page._mark(self.page.lines[1], 'fractured')                # there is only one of them
        self.assertEqual([l.mark for l in self.page.lines[:2]], ['', 'fractured'])

    def test_only_what_is_there_can_be_clicked(self):
        """The list is one drawing. What was drawn before, at the same place, must not answer any more."""
        self.have(LIFE)
        self.page._put('30')
        self.page._choose('suffix')
        first, second = [r for r in self.page.listed if len(r.tiers) == 5][:2]
        for r in first, second:
            self.page._tiers(r)
            self.assertEqual(sorted(t for t in self.page.hot if t[0] == 't'), ['t4', 't5'])          # of level 20 and 1
        self.page.hot['t4'][0]()
        self.assertEqual([(l.mod, l.level) for l in self.page.lines][1:], [(second.mod, 20)])
        self.page._choose('suffix')
        self.page.hot['more'][0]()
        taken = [n for n, r in enumerate(self.page.listed) if not r.free]
        self.assertTrue(taken)
        self.assertEqual([f'r{n}' in self.page.hot for n in taken], [False] * len(taken))
        self.page.find.insert(0, 'no such thing')
        self.page._found(new=True)
        self.assertEqual(self.page.hot, {})

    def test_prices_as_players_write_them(self):
        box = self.page.cost
        for text, want in ('5', 5), ('1,250.5', 1250.5), ('.5', .5), ('', 0), (' 3 ex', 3), ('2 div', 600), ('2d', 600), ('1.5 Divine', 450), ('two', None), ('5 5', None), ('-3', None):
            self.page._put('82', '', text)
            self.assertEqual(self.page._price(box), want, text)
        self.have(LIFE)
        self.page._put('82', 'cheap', '1')
        self.page._go()
        self.assertIn('อ่านราคา "cheap" ไม่ออก', self.said)

    def test_too_many_on_one_side(self):
        self.have(LIFE, MANA)
        self.page.mine.set(True)
        for text in 'ABC', 'DDD':
            self.page.riddles.append(craft_page.Riddle(text))
            self.page.riddles[-1].side = 'prefix'
        self.page._go()
        self.assertEqual(self.said, 'ชิ้นนี้มี prefix 4 อย่าง แต่ฐานนี้มีได้ 3 ตรวจการ์ดอีกครั้ง')

    def test_an_item_of_my_own(self):
        """What is changed on the card is what the plan has to do, and after a step the same item comes again."""
        self.have(LIFE, MANA, FIRE, COLD)
        self.page.mine.set(True)
        self.page._draw()
        self.assertEqual(' '.join(words(self.page.rows)).count('มีอยู่แล้ว'), 4)
        self.page._drop(self.line('Mana'))              # it is on the item, so it cannot be forgotten
        self.assertEqual((len(self.page.lines), self.line('Mana').need), (4, False))
        self.page._choose('suffix', self.line('Fire'))
        self.page._take(crafting.find(GEAR, '+# to Level of all Skills'), 60)
        self.assertIn('จะเปลี่ยนจาก +#% to Fire Resistance', ' '.join(words(self.page.rows)))
        hand = self.page.hand()
        self.assertEqual((hand.rarity, sorted(m.text for m, *_ in hand.mods)), ('rare', sorted(['+# to maximum Life', '+# to maximum Mana', '+#% to Fire Resistance', self.page.lines[3].was[0].text])))
        self.planned()
        self.assertEqual({'white', 'hand'}, set(self.page.tellers))
        self.assertIn('ทำต่อบนชิ้นนี้', self.shown)
        self.assertIn('กดเพื่อคิดแผนนี้', self.shown)
        self.page.way.set('keep')               # it takes longer, so it is worked out only now
        self.page._show()
        self.assertNotEqual(self.page.way.get(), 'keep')
        self.until(lambda: 'keep' in self.page.tellers)
        self.assertEqual(self.page.way.get(), 'keep')
        self.assertIn('ไม่ทิ้งชิ้นนี้เลย', self.said)
        self.assertNotIn('กดเพื่อคิดแผนนี้', self.shown)
        self.page.way.set('white')
        self.page._show()
        self.assertIn('เตรียม Sapphire Ring สีขาว', self.shown)
        goal = [w.mod.text for w in self.page.wants()]
        self.page.plans = None
        self.have(LIFE, FIRE)           # as it is after an Orb of Annulment or two
        self.until(lambda: self.page.plans is not None)
        self.assertEqual([w.mod.text for w in self.page.wants()], goal)
        self.assertEqual({l.mod.text: bool(l.was) for l in self.page.lines if l.need}['+# to Level of all Skills'], False)
        self.assertEqual(len(self.page.hand().mods), 2)
        self.page.clear()
        self.assertEqual((self.page.lines, self.page.gear_, self.page.going), ([], None, False))
        self.have(LIFE, FIRE)
        self.assertEqual(len(self.page.wants()), 2)     # a new one

    def test_the_next_step_in_the_game(self):
        """The item is copied in the game after each step, and what to do next stands over the game."""
        told, window = [], screen.Window(1, 0, 0, 1600, 900)
        self.have(LIFE, MANA, FIRE, COLD)
        self.page.mine.set(True)
        self.page._drop(self.line('Mana'))
        self.planned()
        copy = 'Item Class: Rings\nRarity: Rare\nDoom Grip\nSapphire Ring\n--------\nItem Level: 82\n--------\n+45 to maximum Life\n+44% to Fire Resistance\n+33% to Cold Resistance\n--------\n'
        with mock.patch.object(screen, 'game', lambda: window), mock.patch.object(screen, 'in_front', lambda w: True), mock.patch.object(self.app.overlay, 'note', lambda text, size: told.append(text)):
            self.page.plans = None
            self.app._on_copied(copy)
            self.assertEqual(told, ['กำลังหาขั้นต่อไป…'])
            self.until(lambda: self.page.plans is not None)
            self.assertEqual(told[1:], ['ครบตามที่ต้องการแล้ว'])
            self.page.plans = None
            self.app._on_copied(copy.replace('+33% to Cold Resistance\n', ''))
            self.until(lambda: self.page.plans is not None)
            self.assertRegex(told[-1], 'ขั้นต่อไป: .*(Orb|Essence).* · โอกาส .* · |ทิ้งชิ้นนี้')
            self.page.clear()
            self.app._on_copied(copy)
            self.assertIn('อยู่ในหน้า Craft Guide แล้ว', told[-1])
            self.until(lambda: self.page.gear_ is not None)
            told.clear()
            self.planned()                          # asked for in our own window: nothing over the game
            self.assertEqual(told, [])
            self.page.clear()
            self.have(LIFE, MANA)                   # the price of another one is asked for while the plan is worked out
            self.page.mine.set(True)
            self.page._drop(self.line('Mana'))
            self.page._go()
            self.app._on_copied(copy.replace('Sapphire', 'Ruby'))
            self.until(lambda: self.page.gear_.base.name == 'Ruby Ring')
            self.assertEqual([c.going for c in self.page.cards if c.gear.base.name == 'Sapphire Ring'][-1:], [True])
            self.app._on_copied(copy)
            self.assertEqual(told[-1], 'กำลังหาขั้นต่อไป…')
            self.until(lambda: told[-1] != 'กำลังหาขั้นต่อไป…')
            self.assertEqual((told[-1], [w.mod.text for w in self.page.wants()]), ('ครบตามที่ต้องการแล้ว', ['+# to maximum Life']))

    def test_a_plan_from_a_white_base_goes_on_with_the_item(self):
        """The player has made a plan for an item like one that was seen. The next one of this base type is the one that is being made."""
        self.have(LIFE, FIRE)
        self.planned()
        self.assertEqual((self.page.mine.get(), self.page.going, set(self.page.tellers)), (False, True, {'white'}))
        self.assertIn('ขั้นต่อไปจะขึ้นบนเกม', self.shown)
        self.have(MANA, level=80)
        self.assertEqual(self.page.mine.get(), True)
        self.until(lambda: 'hand' in self.page.tellers)
        self.assertIn('ถ้าเป็นชิ้นอื่น กด "เริ่มใหม่"', self.said)
        self.assertEqual([(l.mod.text, l.need, bool(l.was)) for l in self.page.lines], [('+# to maximum Life', True, False), ('+#% to Fire Resistance', True, False), ('+# to maximum Mana', False, True)])
        self.page.back()                        # it was another one after all
        self.assertEqual((self.page.mine.get(), len(self.page.lines), self.page.level.get(), set(self.page.tellers)), (False, 2, '82', {'white'}))
        self.assertIn('ขั้นต่อไปจะขึ้นบนเกม', self.shown)

    def test_the_price_of_another_one_in_between(self):
        """Every item that is copied comes to this page. What was being worked on is not lost."""
        window = self.app.window
        self.assertFalse(window.crafts('Sapphire Ring'))
        self.have(LIFE, FIRE)
        self.page.mine.set(True)
        self.page._drop(self.line('Life'))
        self.page._put('82', '500', '7')
        self.page.exact.set(True)
        self.planned()
        self.have(MANA, base='Ruby Ring', level=70)
        self.assertEqual((self.page.gear_.base.name, self.page.plans, self.page.going), ('Ruby Ring', None, False))
        self.assertEqual((self.page.level.get(), self.page.buy.get(), self.page.cost.get()), ('70', '', '1'))       # these prices were for the other one
        self.page.exact.set(False)
        self.have(COLD, base='Topaz Ring', rest=('something',))
        self.assertFalse(window.crafts('Ruby Ring'))
        self.assertTrue(window.crafts('Sapphire Ring'))
        self.assertEqual((self.page.gear_.base.name, self.page.base.get(), self.line('Life').need, self.page.exact.get()), ('Sapphire Ring', 'Sapphire Ring', False, True))
        self.assertEqual((self.page.level.get(), self.page.buy.get(), self.page.cost.get()), ('82', '500', '7'))
        self.assertTrue(self.page.plans)
        self.have(FIRE)
        self.until(lambda: self.said.startswith('แผน'))
        self.assertEqual([w.mod.text for w in self.page.wants()], ['+#% to Fire Resistance'])
        self.assertNotIn('จุดที่ควรหยุด', self.shown)          # it is as it was wanted
        names = []
        for _ in range(3):
            self.page.back()
            names.append((self.page.gear_.base.name, len(self.page.riddles), self.page.level.get()))
        self.assertEqual(names, [('Ruby Ring', 0, '70'), ('Topaz Ring', 1, '82'), ('Sapphire Ring', 0, '82')])
        for _ in range(craft_page.CARDS + 3):         # what is being worked on is not among those that are forgotten
            self.have(MANA, base='Ruby Ring', level=70)
        self.assertEqual((len(self.page.cards), window.crafts('Sapphire Ring')), (craft_page.CARDS, True))
        self.page.clear()
        self.page.back()
        self.assertEqual(self.page.gear_.base.name, 'Sapphire Ring')

    def test_a_plan_that_comes_too_late(self):
        self.have(LIFE, FIRE)
        self.page._go()
        self.page.clear()
        self.app.bench._put(lambda: self.app.bench._say('busy', 'after it'))
        self.until(lambda: self.said == 'after it')
        self.assertEqual((self.page.plans, self.page.going, self.page.gear_), (None, False, None))

    def test_a_card_that_was_changed_after_the_plan(self):
        """The plan stays to be read, but it is for something else now: that is said until the two agree again."""
        self.have(LIFE, FIRE)
        self.planned()
        line = self.line('Life')
        for change, back in ((lambda: setattr(line, 'need', False), lambda: setattr(line, 'need', True)), (lambda: self.page._put('60'), lambda: self.page._put('82')),
                             (lambda: self.page.mine.set(True), lambda: self.page.mine.set(False)), (lambda: self.page.exact.set(True), lambda: self.page.exact.set(False))):
            change()
            self.page._draw()
            self.assertEqual(self.said, craft_page.OLD_NOTE)
            self.assertTrue(self.page.plans)
            back()
            self.page._draw()
            self.assertNotEqual(self.said, craft_page.OLD_NOTE)
        self.page._go()
        line.need = False
        self.page._draw()
        self.until(lambda: self.said == craft_page.OLD_NOTE)         # while it was worked out
        self.have(MANA, base='Ruby Ring')
        self.assertNotIn(craft_page.OLD_NOTE, self.said)
        self.page.back()
        self.assertEqual(self.said, craft_page.OLD_NOTE)
        self.planned()

    def test_a_late_plan_says_nothing_against_the_one_that_is_shown(self):
        self.have(LIFE, FIRE)
        self.planned()
        cost = self.said
        self.have(MANA, COLD, base='Ruby Ring')
        self.page._go()
        self.page.back()                        # that plan is still being worked out
        self.assertNotEqual(self.said, cost)
        self.until(lambda: self.said == cost)
        self.assertEqual(self.page.dot.cget('fg'), DOTS['ok'])

    def test_the_list_is_opened_after_the_plan(self):
        """What was typed there has nothing to do with what the plan was asked for with."""
        self.have(LIFE, MANA, FIRE)
        self.page.mine.set(True)
        self.page._drop(self.line('Mana'))
        self.page._choose('suffix')
        self.page._take(crafting.find(GEAR, COLD[0]), COLD[1])
        self.planned()
        for typed in '', 'cold':
            self.page._choose('suffix')
            self.page.find.insert(0, typed)
            self.page._found(new=True)
            self.page._close()
            self.page._draw()
        self.page.way.set('keep')
        self.page._show()
        self.until(lambda: 'keep' in self.page.tellers)
        self.page._choose('suffix', self.line('Cold'))
        self.page.find.insert(0, 'fire')
        self.page._found(new=True)
        self.page._take(crafting.find(GEAR, FIRE[0]), 75)
        self.assertEqual(self.said, craft_page.OLD_NOTE)

    def test_known_from_the_moment_the_plan_is_asked_for(self):
        """Two items are being made: the first plan of one of them comes when the other one is on the card."""
        self.have(LIFE)
        self.planned()
        self.have(MANA, FIRE, base='Ruby Ring')
        self.page.mine.set(True)
        self.page._drop(self.line('Mana'))
        self.page._go()
        self.assertTrue(self.app.window.crafts('Sapphire Ring'))
        self.app.bench._put(lambda: self.app.bench._say('busy', 'after it'))
        self.until(lambda: self.said == 'after it')
        self.assertTrue(self.app.window.crafts('Ruby Ring'))
        self.assertIsNone(self.page.plans)
        self.have(MANA, COLD, base='Ruby Ring')
        self.assertEqual([w.mod.text for w in self.page.wants()], [FIRE[0]])
        self.until(lambda: self.page.plans is not None)

    def test_what_to_aim_for(self):
        """Players' opinion: stars, a word about the item, and sets of modifiers. A set goes onto the card, and what my own item has stays there."""
        self.have(LIFE, MANA)
        self.assertIn('ชิ้นนี้', self.shown)
        self.assertIn('ใช้ชุดนี้', self.shown)
        self.assertIn('★★', ' '.join(words(self.page.rows)))
        wants = worth.suggest(self.page.gear_, 'spell', 82)['good']
        self.assertGreater(len(wants), 2)
        self.page._aim(wants)
        self.assertEqual(sorted(self.page.wants()), sorted(wants))
        self.assertIn('วางแผน', self.said)
        self.have(LIFE, MANA)
        self.page.mine.set(True)
        self.page._aim(wants[1:])
        self.assertEqual(sorted(self.page.wants()), sorted(wants[1:]))
        self.assertEqual({m.text for m, *_ in self.page.hand().mods}, {LIFE[0], MANA[0]})
        self.page.mine.set(False)
        self.have(LIFE, MANA)
        self.page._aim(wants[1:])                       # the other way round: first the set, and then the player says that he has this item
        self.assertEqual(len([w for w in every(self.page.rows) if isinstance(w, style.Tick)]), len(wants[1:]))
        self.page.mine.set(True)
        self.page._draw()
        self.assertEqual({m.text for m, *_ in self.page.hand().mods}, {LIFE[0], MANA[0]})
        self.page._choose('prefix')
        self.assertIn('★★', ' '.join(words(self.page.found)))
        self.page.build.set('attack')
        self.page._advise('attack')
        self.assertEqual(self.page.build.get(), 'attack')

    def test_a_line_nobody_can_read(self):
        """It takes a place on the item all the same: no plan before the player has said where."""
        self.have(LIFE, rest=('+3 to Something New',))
        self.assertNotIn('Something New', ' '.join(words(self.page.rows)))
        self.page.mine.set(True)
        self.page._draw()
        self.assertIn('Something New', ' '.join(words(self.page.rows)))
        self.page._go()
        self.assertIn('อ่านไม่ออก', self.said)
        self.page.riddles[0].side = 'suffix'
        self.assertEqual([(m.affix, level) for m, level, _ in self.page.hand().mods], [('prefix', 60), ('suffix', 0)])
        self.planned()
        self.have(LIFE, state='corrupted')
        self.assertFalse(self.page.mine.get())          # nothing can be done with it any more

    def test_a_locked_one_in_the_way(self):
        """Then there is only the way from a white base type, and it is said why."""
        self.have(LIFE, MANA)
        self.page.mine.set(True)
        life = self.line('Life')
        self.page._mark(life, 'fractured')
        life.level = 75
        self.page._draw()
        self.planned()
        self.assertEqual(list(self.page.tellers), ['white'])
        self.assertIn('ล็อกอยู่ขวาง', self.shown)
        self.assertIn('ล็อกอยู่ขวาง', self.page.advice())
        self.page.clear()
        self.have(LIFE, MANA)
        self.planned()                                  # from a white base type: nobody has asked about this item yet
        self.page.mine.set(True)
        self.page._show()
        self.assertNotIn('ล็อกอยู่ขวาง', self.shown + self.page.advice())

    def test_the_trade_site(self):
        """A press opens one page in the browser, with everything in its address; the program asks that site for nothing."""
        with mock.patch.object(app_module.webbrowser, 'open') as page:
            self.page._trade('finished')
            self.assertIn('ยังไม่มีไอเทม', self.said)
            self.have(LIFE, FIRE)
            self.page._trade('finished')
            self.assertIn('เปิดเว็บเทรด', self.said)
            self.page._trade('finished')                # a second press in the same moment
            self.assertEqual(page.call_count, 1)
            address = page.call_args.args[0]
            self.assertTrue(address.startswith('https://pathofexile2.com/trade/search/poe2/Test/'), address)
            asked = json.loads(gzip.decompress(base64.urlsafe_b64decode(address.rsplit('/', 1)[1] + '==')))
            self.assertEqual(len(asked['stats'][0]['filters']), 2)
            self.app.traded.clear()
            self.page._trade('base')
            self.assertEqual(page.call_count, 2)
            self.page.level.delete(0, 'end')
            self.page._trade('base')
            self.assertIn('item level', self.said)
            for many, ago, wait in (4, 7, 3), (14, 40, 20), (29, 100, 200):          # so many in so short a time are too many for the site
                self.app.traded = [time.monotonic() - ago] * many
                self.page._trade('finished')
                self.assertRegex(self.said, rf'รออีก {wait} วินาที')
            self.assertEqual(page.call_count, 2)
            self.app.traded.clear()
            next(w for w in every(self.page.out) if w.winfo_class() == 'TButton' and 'ขายกันเท่าไร' in w.cget('text')).invoke()            # what the item that was read is worth
            asked = json.loads(gzip.decompress(base64.urlsafe_b64decode(page.call_args.args[0].rsplit('/', 1)[1] + '==')))
            self.assertEqual((page.call_count, len(asked['stats'][0]['filters'])), (3, 2))
            self.app.traded.clear()
            self.page.lines.append(self.page.lines[0])              # the same one twice: no item has that
            self.page._trade('finished')
            self.assertIn('อยู่กลุ่มเดียวกัน', self.said)
            for l in self.page.lines:
                l.need = False
            self.page._trade('finished')
            self.assertEqual(page.call_count, 3)
            self.assertIn('เลือก mod', self.said)

    def test_another_base_type(self):
        self.have(LIFE, MANA)
        self.page.base.set('ruby ri')
        self.page._bases()
        self.assertEqual(self.page.base.cget('values')[0], 'Ruby Ring')
        self.page.base.set('ruby ring')
        self.page._chosen()
        self.until(lambda: self.page.gear_.base.name == 'Ruby Ring')
        self.assertEqual([w.mod.text for w in self.page.wants()], ['+# to maximum Life', '+# to maximum Mana'])         # what was chosen stays
        self.page.base.set('no such thing')
        self.page._chosen()
        self.assertEqual(self.page.base.get(), 'Ruby Ring')

    def test_what_is_missing_is_said(self):
        self.page._go()
        self.assertIn('ยังไม่มีไอเทม', self.said)
        self.put(crafting.tooltip('Doom Grip', 'Sapphire Ring', crafting_plain(), own=['+25% to Cold Resistance']))
        self.assertIn('item level', self.said)
        self.page._go()
        self.assertIn('ใส่ item level ก่อน', self.said)
        self.page.level.insert(0, '70')
        self.page._go()                                 # the best tier of the resistance needs more than that
        self.until(lambda: 'item level 75' in self.said)
        self.app.book = None
        self.page._go()
        self.assertIn('ราคา', self.said)

    def test_no_item_in_the_picture(self):
        self.app.bench.picture(helper.scenery(600, 400))
        self.until(lambda: 'ไม่พบไอเทม' in self.said)
        self.page.base.set('Ruby Ring')                 # then the player begins without a picture
        self.page._chosen()
        self.until(lambda: self.page.gear_ is not None)
        self.assertEqual((self.page.gear_.base.name, self.page.wants()), ('Ruby Ring', []))

    def test_a_name_that_cannot_be_read(self):
        """When the player says what it is, the rest of the picture is read."""
        self.app.bench.picture(crafting.tooltip('Doom Grip', '%$#@ &*!?', ALT, 82, OWN))
        self.until(lambda: 'ไม่พบไอเทม' in self.said)
        self.page.base.set('Sapphire Ring')
        self.page._chosen()
        self.until(lambda: self.page.gear_ is not None)
        self.assertEqual((self.page.level.get(), len(self.page.wants())), ('82', 4))

    def test_the_sites_do_not_answer(self):
        for error, want in (OSError('no way'), OFFLINE), (sources.NoPage('404'), NO_PAGE):
            with mock.patch('mongpoe2assist.craft.bench.gather', side_effect=error):
                self.app.craft_base('Ruby Ring', False)
                self.until(lambda: self.said == want)

    def test_pasting(self):
        for got, want in ((None, 'คลิปบอร์ด'), (('text', 'hello'), 'ไม่พบไอเทม'), (('picture', helper.scenery(500, 300)), 'ไม่พบไอเทม')):
            self.page.say('')
            with mock.patch.object(clipboard, 'read', lambda: got):
                self.app.craft_paste()
            self.until(lambda: want in self.said)

    def test_ctrl_v_while_the_keyboard_writes_thai(self):
        widget = mock.Mock()
        for sym, want in ('Thai_oang', [mock.call('<<Paste>>')]), ('v', []):          # for the letter v Tk does it by itself
            widget.reset_mock()
            style.press(mock.Mock(keycode=86, keysym=sym, widget=widget))
            self.assertEqual(widget.event_generate.mock_calls, want)

    def test_links(self):
        """What a guide links to was written by strangers: a program is never started."""
        bad, note = pathlib.Path(helper.DATA, 'a.exe'), pathlib.Path(helper.DATA, 'a.txt')
        bad.write_bytes(b'x'), note.write_bytes(b'x')
        with mock.patch.object(app_module.webbrowser, 'open') as page, mock.patch.object(app_module.os, 'startfile') as file:
            for address in str(bad), 'file:///c:/x', 'javascript:alert(1)', 'C:\\not there.txt', '':
                self.app.link(address)
            with mock.patch.object(pathlib.Path, 'is_file', return_value=True) as asked:           # not even asked for: that alone shows the login of Windows to a stranger's computer
                for address in '\\\\203.0.113.5\\share\\a.txt', '//203.0.113.5/share/a.txt', '\\\\host@80\\share\\a.txt', '\\\\?\\UNC\\203.0.113.5\\share\\a.txt':
                    self.app.link(address)
            self.assertEqual((page.call_count, file.call_count, asked.call_count), (0, 0, 0))
            self.app.link('https://www.youtube.com/watch?v=abcdefghijk')
            self.app.link(str(note))
            self.app.link(jobs.nameless(str(note)))
            self.assertEqual((page.call_count, file.call_count), (1, 2))


class Brains(Whole):
    def setUp(self):
        super().setUp()
        self.app.workshop.start()
        self.app.brain()
        self.win = self.app.brains
        self.win.top.withdraw()
        self.dir = pathlib.Path(tempfile.mkdtemp(dir=helper.DATA))

    def note(self):
        f = self.dir / 'โน้ต.txt'
        f.write_text('ใช้ perfect transmute ให้ได้ life แล้ว exalt ' * 3, encoding='utf-8')
        return f

    def way(self):
        return self.win.way.get('1.0', 'end')

    def add(self, text):
        self.win.source.insert(0, text)
        self.win._add()
        return self.app.workshop.jobs[0]

    def test_how_far_a_job_is_and_what_came_of_it(self):
        self.mode = 'slow'
        job = self.add(str(self.note()))
        self.until(lambda: job.letters > 0)
        self.win.refresh()
        self.assertIn('โมเดลสรุป', self.win.queue.set(job.id, 'stage'))
        self.assertIn('✓ อ่านต้นทาง   ● โมเดลสรุป   ○ ตรวจชื่อของ', self.way())
        self.win._do(self.app.workshop.cancel)
        self.until(lambda: job.stage == 'stopped' and 'คุณสั่งหยุด' in self.way())
        self.mode = 'ok'
        self.win._do(self.app.workshop.again)
        self.until(lambda: job.stage == 'done')
        self.win.refresh()
        self.assertEqual(self.win.queue.set(job.id, 'stage'), 'เสร็จ 1 แนวทาง')
        self.win._job()
        self.win._book()
        self.assertEqual(self.win.file, job.files[0][0])
        self.assertIn('ใช้: Perfect Orb of Transmutation', self.win.paper.content)
        self.until(lambda: self.page.brain.cget('text') == 'สมองกลาง (1)…')

    def test_change_save_and_take_up_again(self):
        file = self.app.shelf.save('# หนึ่ง\nความเชื่อมั่น: ยังไม่ยืนยัน\nฐาน: Rings\n\n## ขั้นตอน\n1. ก\n')
        other = self.app.shelf.save('# สอง\n')
        self.win.refresh()
        self.win.open(file)
        self.win.paper.text.insert('end', '2. ข\n   ใช้: Raspberry\n')
        self.assertTrue(self.win.unsaved)
        self.win.keep()
        self.assertFalse(self.win.unsaved)
        self.assertEqual([s.do for g in self.app.shelf.all() if g.file == file for s in g.steps], ['ก', 'ข'])
        self.assertIn('Raspberry', self.win.doubts.cget('text'))
        self.win.trust.current(1)
        self.win._trust()
        self.assertEqual({g.file: g.trust for g in self.app.shelf.all()}[file], 'proven')
        self.win.paper.text.insert('end', 'ยังไม่บันทึก')
        with mock.patch.object(brain_window.messagebox, 'askyesnocancel', lambda *a, **k: None):
            self.assertFalse(self.win.open(other))          # the player wants to stay
            self.assertEqual(self.win.file, file)
        with mock.patch.object(brain_window.messagebox, 'askyesnocancel', lambda *a, **k: True):
            self.win.open(other)
        self.assertEqual((self.win.file, 'ยังไม่บันทึก' in self.app.shelf.text(file)), (other, True))

    def test_the_places_in_a_clip(self):
        """Six buttons at most, in a row of their own; a guide without a clip has no such row."""
        head = '# หนึ่ง\nที่มา: https://www.youtube.com/watch?v=abcdefghijk\n\n## ขั้นตอน\n'
        clip, note = self.app.shelf.save(head + ''.join(f'{n}. [{n}:33] ก\n' for n in range(1, 9))), self.app.shelf.save('# สอง\n\n## ขั้นตอน\n1. ก\n')
        self.win.open(clip)
        self.assertEqual([w.cget('text') for w in self.win.times.winfo_children()], [f'{n}:33' for n in range(1, 7)])
        self.assertEqual(self.win.times.winfo_manager(), 'pack')
        self.win.open(note)
        self.assertEqual((self.win.times.winfo_children(), self.win.times.winfo_manager()), ([], ''))

    def test_one_of_my_own(self):
        self.win.open('')
        self.win.paper.text.delete('1.0', 'end')
        self.win.paper.text.insert('1.0', '# ของฉันเอง\n\n## ขั้นตอน\n1. ก\n')
        self.win.keep()
        self.assertEqual([g.title for g in self.app.shelf.all()], ['ของฉันเอง'])
        with mock.patch.object(brain_window.messagebox, 'askyesno', lambda *a, **k: True):
            self.win._remove()
        self.assertEqual((self.app.shelf.all(), self.win.file, len(list(self.app.shelf.folder().glob('ลบแล้ว/*.md')))), ([], None, 1))

    def test_a_clip(self):
        """A link goes to the one that can watch it; when that fails, the window says what else can be done."""
        self.mode = 'none'
        job = self.add('https://youtu.be/abcdefghijk?t=3')
        self.assertEqual((job.kind, job.source, job.tool), ('clip', 'https://www.youtube.com/watch?v=abcdefghijk', 'gemini'))
        self.until(lambda: job.stage == 'failed')
        self.win.refresh()
        self.assertIn('แสดงข้อความถอดเสียง', self.way())
        for text, want in ('https://example.com/a', 'YouTube'), ('C:\\not there', 'ไม่พบ'):
            self.win.source.delete(0, 'end')
            self.add(text)
            self.assertIn(want, self.win.hint.cget('text'))
        self.assertEqual(len(self.app.workshop.jobs), 1)
        self.win.source.delete(0, 'end')
        self.add(str(self.note()))
        self.assertNotIn('ไม่พบไฟล์', self.win.hint.cget('text'))             # the complaint goes when the next thing is right

    def test_answers_that_cost_money(self):
        """The player hears of it before the first note is sent."""
        with mock.patch.object(models, 'find', lambda tool: ['x'] if tool == 'claude' else None):
            self.app.workshop.look()
            self.until(lambda: self.app.workshop.billed is False)
            self.win.refresh()
            self.assertNotIn('คิดเงิน', self.win.hint.cget('text'))
            self.paid = True
            self.app.workshop.look()
            self.until(lambda: 'คิดเงิน' in self.win.hint.cget('text'))

    def test_a_pasted_transcript(self):
        self.win._pasting()
        w, link, text, take = self.win.pasting
        take()                  # nothing there yet
        self.assertEqual(self.app.workshop.jobs, [])
        link.insert(0, 'https://youtu.be/abcdefghijk')
        text.text.insert('1.0', '0:33 use a perfect orb of transmutation ' * 5)
        take()
        job = self.app.workshop.jobs[0]
        self.until(lambda: job.stage == 'done')
        g, = self.app.shelf.all()
        self.assertEqual(g.link(g.steps[0].at), 'https://www.youtube.com/watch?v=abcdefghijk&t=33s')

    def test_not_signed_in(self):
        self.mode = 'login'
        self.win.helper.current(2)
        job = self.add(str(self.note()))
        self.until(lambda: job.stage == 'failed')
        self.win.refresh()
        self.assertIn('claude auth login', self.way())

    def test_the_choice_of_a_model_is_kept(self):
        self.win.helper.current(1)
        self.win.helper.event_generate('<<ComboboxSelected>>')
        self.assertEqual(self.app.settings.helper, 'agy')
        self.assertEqual(app_module.settings.load().helper, 'agy')

    def test_closing(self):
        self.win.close()
        self.assertIsNone(self.app.brains)
        self.app._on_brain(None)
        self.app.brain()
        self.app.brains.top.withdraw()


def crafting_plain():
    from .test_craft_item import MODS
    return MODS


class Clipboard(unittest.TestCase):
    """The clipboard of this computer is left alone: only what would come from it is taken apart."""

    def test_bitmaps(self):
        img = np.random.default_rng(1).integers(0, 255, (5, 7, 3), np.uint8)
        four = np.dstack([img, np.zeros((5, 7), np.uint8)])
        three = np.zeros((5, 24), np.uint8)
        three[:, :21] = img.reshape(5, 21)
        for bits, rows, h, packing in ((32, four[::-1], 5, 0), (32, four, -5, 0), (24, three[::-1], 5, 0), (32, four[::-1], 5, 3)):
            head = struct.pack('<IiiHHIIiiII', 40, 7, h, 1, bits, packing, 0, 0, 0, 0, 0) + b'\0' * (12 if packing == 3 else 0)
            np.testing.assert_array_equal(clipboard.picture(head + rows.tobytes()), img)
        for bad in b'', b'\0' * 40, struct.pack('<IiiHHIIiiII', 40, 7, 5, 1, 32, 0, 0, 0, 0, 0, 0), struct.pack('<IiiHHIIiiII', 40, 7, 5, 1, 8, 0, 0, 0, 0, 0, 0) + b'\0' * 999:
            self.assertIsNone(clipboard.picture(bad))


if __name__ == '__main__':
    unittest.main()
