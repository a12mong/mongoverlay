"""The window of the central brain: what is being worked on and how far it is, what came of it, and a place to change it."""
import time
import tkinter as tk
from tkinter import messagebox, ttk

from ..brain import guides, jobs, models
from .style import BACK, DIM, DOTS, FONT, GOLD, PANEL, WARN, Pick, Prose, dark, over, wrap

STAGES = {'queued': 'รอคิว', 'reading': 'กำลังอ่านต้นทาง', 'asking': 'โมเดลสรุป', 'checking': 'กำลังตรวจชื่อของ', 'done': 'เสร็จ', 'failed': 'ไม่สำเร็จ', 'stopped': 'หยุดแล้ว'}
WAY = ('reading', 'อ่านต้นทาง'), ('asking', 'โมเดลสรุป'), ('checking', 'ตรวจชื่อของ'), ('done', 'บันทึกเป็นแนวทาง')
HELPERS = {'auto': 'เลือกให้เอง', **models.TOOLS}
LOGIN = {'agy': 'agy login', 'claude': 'claude auth login', 'gemini': 'gemini-api auth login'}
WHY = {'missing': 'ไม่พบโปรแกรม {tool} ในเครื่อง ติดตั้งก่อนแล้วกด "ทำใหม่"', 'login': '{tool} ยังไม่ได้ลงชื่อเข้าใช้ เปิด Terminal แล้วพิมพ์ {login} จากนั้นกด "ทำใหม่"', 'limit': 'โควตาของ {tool} หมดชั่วคราว รอสักพักหรือเปลี่ยนโมเดล แล้วกด "ทำใหม่"', 'busy': '{tool} มีคนใช้เต็ม ลองหลายรอบแล้วยังไม่ว่าง รอสักพักแล้วกด "ทำใหม่"',
       'time': '{tool} ใช้เวลานานเกินไป ลองใหม่ หรือแบ่งโน้ตให้สั้นลง', 'stopped': 'คุณสั่งหยุด', 'failed': '{tool} ทำงานไม่สำเร็จ', 'read': 'เปิดไฟล์ไม่ได้ ไฟล์อาจถูกย้ายหรือลบ', 'gone': 'ไม่พบคลิปนี้ใน YouTube ลิงก์อาจผิดหรือคลิปถูกลบ', 'empty': 'ในไฟล์แทบไม่มีข้อความ',
       'answer': 'คำตอบของโมเดลไม่ใช่รูปแบบที่ใช้ได้ ลองกด "ทำใหม่"', 'none': 'ไม่พบวิธีคราฟในต้นทางนี้'}
PAID = 'claude ในเครื่องนี้ใช้ API key จึงคิดเงินทุกครั้งที่สรุป ถ้ามี subscription ให้เปิด Terminal พิมพ์ claude auth logout แล้ว claude auth login จากนั้นเปิดหน้าต่างนี้ใหม่'
SMALL = '\nรุ่นเล็กเป็นคนสรุป เพราะตอนนั้นรุ่นใหญ่มีคนใช้เต็ม\nกด "ทำใหม่" ทีหลังอาจได้ละเอียดกว่า'
BUSY = 'โมเดลฟรีมีคนใช้เต็มทุกตัว โปรแกรมจะลองใหม่เองนานถึงหนึ่งชั่วโมง\nทำอย่างอื่นต่อได้ แต่อย่าปิดโปรแกรม'
CLIP_NEEDS = 'คลิป YouTube ต้องใช้ gemini-api ของ Google ซึ่งใช้ฟรีได้\nกด "ตั้งค่าดูคลิป…" ทำตามสองขั้น แล้วกด "ทำใหม่"'
SETUP = (('โปรแกรมส่งลิงก์คลิปให้ Google ดูผ่าน gemini-api ไม่ต้องโหลดลงเครื่อง\nใช้ฟรีได้วันละไม่เกิน 8 ชั่วโมงของคลิป และดูได้เฉพาะคลิปสาธารณะ', ''),
         ('1. เปิด PowerShell แล้ววางคำสั่งนี้เพื่อติดตั้ง\nคำสั่งนี้ดาวน์โหลดสคริปต์ติดตั้งของ Google จาก GitHub แล้วรันทันที', 'iwr -useb https://raw.githubusercontent.com/google-gemini/gemini-api-cli/main/scripts/install.ps1 | iex'),
         ('2. วางคำสั่งนี้ต่อ หน้า Google AI Studio จะเปิดขึ้น ให้สร้าง API key แล้วนำมาวางใน PowerShell', LOGIN['gemini']),
         ('gemini-api เก็บ key ไว้ใน Windows โปรแกรมนี้ไม่เห็นและไม่เก็บ key ของคุณ\nเสร็จแล้วกลับมากด "เพิ่ม" หรือ "ทำใหม่" ได้เลย', ''))
CLIP_HELP = '\nทางอื่น: เปิดคลิปใน YouTube กด "แสดงข้อความถอดเสียง"\nแล้วคัดลอกมาวางด้วยปุ่ม "วางข้อความ…"'
NEW = '''# ชื่อแนวทาง

ที่มา:
แพตช์: 1.0
ความเชื่อมั่น: ยังไม่ยืนยัน
ฐาน:
item level:
mod ที่ต้องการ:

## ขั้นตอน

1.
   ใช้:
   ถ้าไม่ได้:

## จุดที่ควรหยุด

-

## บันทึก
'''


def span(s):
    return f'{int(s) // 60}:{int(s) % 60:02d}'


def short(text, most=190):
    """The text in lines of at most that many bytes, as far as it has spaces: Tk tears the vowels off the letters in longer ones."""
    out = ['']
    for word in text.split(' '):
        whole = f'{out[-1]} {word}'.strip()
        if len(whole.encode()) > most:
            out.append(word)
        else:
            out[-1] = whole
    return '\n'.join(out)


def told(job, now, changed=False):
    """How far a job is, in a few words."""
    text = STAGES[job.stage]
    if job.stage == 'done':
        return f'เสร็จ {len(job.files)} แนวทาง' + (' · โน้ตเปลี่ยนแล้ว' if changed else '')
    if job.stage == 'queued' and job.tries:
        return f'มีคนใช้เต็ม ลองใหม่ใน {span(max(0, job.retry - now))}'
    if job.stage in ('reading', 'asking', 'checking'):
        text = ('กำลังดูคลิป' if job.kind == 'clip' and job.stage == 'asking' and not job.letters else text) + f' {span(now - job.began)}' + (f' · {job.letters:,} ตัวอักษร' if job.stage == 'asking' and job.letters else '')
    return text


class Brain:
    """workshop: jobs.Workshop; shelf: guides.Shelf; check(Guide) gives what is doubtful in it; `on`: helper(name), link(address), closed()."""

    def __init__(self, root, workshop, shelf, check, on, helper='auto'):
        self.workshop, self.shelf, self.check, self.on = workshop, shelf, check, on
        self.file, self.saved, self.rows, self.books = None, '', {}, {}
        self.wrong = ''             # why what was typed in last cannot be used
        top = self.top = tk.Toplevel(root, bg=BACK)
        top.title('สมองกลาง')
        dark(top)
        self.big = root.winfo_fpixels('72p') / 96          # 1.5 on a screen set to 150 %
        w, h = (min(round(v * self.big), int(.9 * most)) for v, most in ((1060, root.winfo_screenwidth()), (720, root.winfo_screenheight())))
        top.minsize(round(.8 * w), round(.75 * h))
        top.protocol('WM_DELETE_WINDOW', self.close)
        left, right = ttk.Frame(top, padding=(12, 10, 0, 4), style='Page.TFrame'), ttk.Frame(top, padding=(8, 10, 12, 4), style='Page.TFrame')
        left.pack(side='left', fill='both')
        right.pack(side='left', fill='both', expand=True)
        self._left(left, helper)
        self._right(self._card(right, True))
        self.refresh()
        self.open(None)
        over(top, root, w, h)

    @staticmethod
    def _card(page, grow=False, row=0):
        """One below the other; those that grow share what room there is."""
        f = ttk.Frame(page, style='Card.TFrame', padding=(12, 8, 12, 10))
        f.grid(row=row, column=0, sticky='nsew', pady=(0, 6))
        page.columnconfigure(0, weight=1)
        page.rowconfigure(row, weight=int(grow))
        return f

    def _left(self, whole, helper):
        page = self._card(whole)
        ttk.Label(page, text='เพิ่มแนวทางจากคลิปหรือโน้ต', style='Head.TLabel').pack(anchor='w')
        f = ttk.Frame(page)
        f.pack(fill='x', pady=4)
        self.source = ttk.Entry(f)
        self.source.pack(side='left', fill='x', expand=True)
        self.source.bind('<Return>', lambda e: self._add())
        ttk.Button(f, text='เพิ่ม', command=self._add).pack(side='left', padx=(6, 0))
        f = ttk.Frame(page)
        f.pack(fill='x')
        ttk.Button(f, text='ไฟล์โน้ต…', command=lambda: self.on.brain_files()).pack(side='left')
        ttk.Button(f, text='โฟลเดอร์โน้ต…', command=lambda: self.on.brain_folder()).pack(side='left', padx=6)
        ttk.Button(f, text='วางข้อความ…', command=self._pasting).pack(side='left')
        f = ttk.Frame(page)
        f.pack(fill='x', pady=(6, 0))
        ttk.Label(f, text='สรุปด้วย').pack(side='left')
        self.helper = Pick(f, state='readonly', values=list(HELPERS.values()), width=16)
        self.helper.current(list(HELPERS).index(helper))
        self.helper.bind('<<ComboboxSelected>>', lambda e: (self.on.helper(self.tool or 'auto'), self.helper.selection_clear()))
        self.helper.pack(side='left', padx=6)
        ttk.Button(f, text='ตั้งค่าดูคลิป…', command=self._setup).pack(side='right')
        self.hint = wrap(ttk.Label(page, text='', style='Note.TLabel', justify='left'), round(400 * self.big))
        self.hint.pack(fill='x', pady=(4, 0))
        page = self._card(whole, True, 1)
        ttk.Label(page, text='งานที่ประมวลผล', style='Head.TLabel').pack(anchor='w', pady=(0, 3))
        low = ttk.Frame(page)                   # what stands below the list keeps its room when the window is small
        low.pack(side='bottom', fill='x')
        self.queue = self._list(page, 2, stage=('สถานะ', 200), title=('ต้นทาง', 220))
        self.queue.bind('<<TreeviewSelect>>', lambda e: self._job())
        self.way = tk.Text(low, height=5, width=10, bg=PANEL, fg=DIM, relief='flat', bd=0, wrap='word', font=(FONT, 9), highlightthickness=0, state='disabled', cursor='')
        for name, colour in ('now', GOLD), ('ok', DOTS['ok']), ('bad', WARN):
            self.way.tag_configure(name, foreground=colour)
        self.way.pack(fill='x', pady=(4, 2))
        f = ttk.Frame(low)
        f.pack(fill='x')
        self.halt = ttk.Button(f, text='หยุด', command=lambda: self._do(self.workshop.cancel))
        self.redo = ttk.Button(f, text='ทำใหม่', command=lambda: self._do(lambda j: self.workshop.again(j, self.tool)))
        self.drop = ttk.Button(f, text='เอาออกจากรายการ', command=lambda: self._do(self.workshop.forget))
        for b in self.halt, self.redo, self.drop:
            b.pack(side='left', padx=(0, 6))
        page = self._card(whole, True, 2)
        ttk.Label(page, text='แนวทางที่มี', style='Head.TLabel').pack(anchor='w', pady=(0, 3))
        self.library = self._list(page, 2, title=('ชื่อ', 230), trust=('ความเชื่อมั่น', 90), patch=('แพตช์', 80))
        self.library.bind('<<TreeviewSelect>>', lambda e: self._book())

    def _right(self, page):
        f = ttk.Frame(page)
        f.pack(fill='x')
        ttk.Button(f, text='แนวทางใหม่', command=lambda: self.open('')).pack(side='right')          # before the name: a long one gives way
        self.name = ttk.Label(f, text='', style='Head.TLabel')
        self.name.pack(side='left', fill='x', expand=True)
        self.facts = f = ttk.Frame(page)
        f.pack(fill='x', pady=4)
        ttk.Label(f, text='ความเชื่อมั่น').pack(side='left')
        self.trust = Pick(f, state='readonly', values=list(guides.TRUST.values()), width=14)
        self.trust.bind('<<ComboboxSelected>>', lambda e: (self._trust(), self.trust.selection_clear()))
        self.trust.pack(side='left', padx=6)
        self.origin = ttk.Button(f, text='เปิดที่มา', command=self._origin)
        self.origin.pack(side='left')
        self.times = ttk.Frame(page)            # buttons for places in the clip, as long as there are any
        low = ttk.Frame(page)
        low.pack(side='bottom', fill='x', pady=(6, 0))
        self.save = ttk.Button(low, text='บันทึก', style='Gold.TButton', command=self.keep)
        self.save.pack(side='left')
        self.undo = ttk.Button(low, text='คืนค่าเดิม', command=lambda: self.open(self.file, sure=True))
        self.undo.pack(side='left', padx=6)
        self.gone = ttk.Button(low, text='ลบแนวทางนี้', style='Bad.TButton', command=self._remove)
        self.gone.pack(side='right')
        self.state = ttk.Label(page, text='', style='Note.TLabel')
        self.state.pack(side='bottom', fill='x', pady=(4, 0))            # a row of its own: beside the buttons there is no room for it in a small window
        self.doubts = wrap(ttk.Label(page, text='', style='Warn.TLabel', justify='left'), round(560 * self.big))
        self.doubts.pack(side='bottom', fill='x', pady=(4, 0))
        self.paper = Prose(page, edit=True, width=40, height=10)
        self.paper.pack(fill='both', expand=True)
        self.paper.text.bind('<<Modified>>', self._touched)
        self.paper.text.bind('<<Save>>', lambda e: (self.keep(), 'break')[1])

    def _list(self, page, height, **columns):
        """height: of the smallest one, in rows. It takes all the room there is."""
        f = ttk.Frame(page)
        f.pack(fill='both', expand=True)
        tree = ttk.Treeview(f, columns=list(columns), show='headings', height=height, selectmode='browse')
        for c, (text, width) in columns.items():
            tree.heading(c, text=text, anchor='w')
            tree.column(c, width=round(width * self.big), minwidth=60, stretch=c == 'title')
        bar = ttk.Scrollbar(f, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y')
        tree.pack(side='left', fill='both', expand=True)
        return tree

    # adding

    @property
    def tool(self):
        """The model the player has chosen; '' when the program may choose."""
        k = list(HELPERS)[self.helper.current()]
        return '' if k == 'auto' else k

    def _add(self):
        said = self.source.get().strip().strip('"')
        if not said:
            return
        link, job, self.wrong = jobs.clip(said), None, ''
        if link:
            job = self.workshop.add('clip', link, tool=models.WATCHES)
        elif said.lower().startswith(('http://', 'https://')):
            self.wrong = 'ใช้ได้เฉพาะลิงก์ YouTube ถ้าเป็นเว็บอื่นให้คัดลอกข้อความมาวางด้วยปุ่ม "วางข้อความ…"'
        else:
            job = self.on.brain_path(said, self.tool)
            self.wrong = '' if job else 'ไม่พบไฟล์หรือโฟลเดอร์นี้ ใส่ที่อยู่เต็ม เช่น C:\\โน้ต\\craft.txt'
        if self.wrong:
            return self._hint()
        self.source.delete(0, 'end')
        self._mark(self.queue, getattr(job, 'id', ''))

    def _setup(self):
        """What clips need: two lines for PowerShell, to be copied."""
        w = self.setup = tk.Toplevel(self.top, bg=PANEL)
        w.title('ตั้งค่าดูคลิป YouTube')
        w.transient(self.top)
        dark(w)
        f = ttk.Frame(w, padding=14)
        f.pack(fill='both', expand=True)
        for text, line in SETUP:
            ttk.Label(f, text=text, justify='left').pack(anchor='w', pady=(6, 2))
            if line:
                row = ttk.Frame(f)
                row.pack(fill='x')
                shown = ttk.Entry(row, width=len(SETUP[1][1]) + 2)
                shown.insert(0, line)
                shown.configure(state='readonly')
                shown.pack(side='left', fill='x', expand=True)
                ttk.Button(row, text='คัดลอก', command=lambda line=line: (w.clipboard_clear(), w.clipboard_append(line))).pack(side='left', padx=(6, 0))
        ttk.Button(f, text='ปิด', command=w.destroy).pack(anchor='e', pady=(10, 0))
        w.update_idletasks()
        over(w, self.top, w.winfo_reqwidth(), w.winfo_reqheight())

    def _pasting(self):
        """A window for the transcript of a clip or any other text."""
        w = tk.Toplevel(self.top, bg=PANEL)
        w.title('วางข้อความ')
        w.transient(self.top)
        dark(w)
        f = ttk.Frame(w, padding=12)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text='ลิงก์คลิป (ถ้ามี จะใช้กดกลับไปดูช่วงเวลาในคลิป)').pack(anchor='w')
        link = ttk.Entry(f)
        link.pack(fill='x', pady=(2, 8))
        link.insert(0, jobs.clip(self.source.get()))
        ttk.Label(f, text='บทถอดเสียงหรือโน้ต ใน YouTube: ใต้คลิปกด "เพิ่มเติม" → "แสดงข้อความถอดเสียง" แล้วคัดลอกมาทั้งหมด', wraplength='430p', justify='left').pack(anchor='w')
        low = ttk.Frame(f)
        low.pack(side='bottom', fill='x', pady=(8, 0))
        text = Prose(f, edit=True, width=20, height=5)
        text.pack(fill='both', expand=True, pady=(4, 0))

        def take():
            if len(text.content.strip()) >= jobs.SHORTEST:
                job = self.workshop.add('text', jobs.clip(link.get()) or link.get().strip(), text.content, self.tool)
                w.destroy()
                self._mark(self.queue, job.id)

        ttk.Button(low, text='สรุปข้อความนี้', style='Gold.TButton', command=take).pack(side='left')
        ttk.Button(low, text='ยกเลิก', command=w.destroy).pack(side='left', padx=6)
        self.pasting = w, link, text, take
        over(w, self.top, round(620 * self.big), round(460 * self.big))
        text.text.focus_set()

    # the lists

    def refresh(self):
        """Both lists as they are now; what was chosen stays chosen."""
        now, seen = time.time(), {}
        for n, j in enumerate(self.workshop.jobs):
            values = told(j, now, self.workshop.changed(j)), j.title
            if j.id not in self.rows:
                self.queue.insert('', n, j.id, values=values)
            elif self.rows[j.id] != values:
                self.queue.item(j.id, values=values)
            if self.queue.index(j.id) != n:
                self.queue.move(j.id, '', n)
            seen[j.id] = values
        for gone in self.rows.keys() - seen.keys():
            self.queue.delete(gone)
        self.rows, books = seen, {}
        for n, g in enumerate(sorted(self.shelf.all(), key=lambda g: g.title)):
            values = g.title, guides.TRUST[g.trust], g.patch or '–'
            if g.file not in self.books:
                self.library.insert('', n, g.file, values=values)
            elif self.books[g.file] != values:
                self.library.item(g.file, values=values)
            if self.library.index(g.file) != n:
                self.library.move(g.file, '', n)
            books[g.file] = values
        for gone in self.books.keys() - books.keys():
            self.library.delete(gone)
        self.books = books
        self._hint()
        self._way()

    def _hint(self):
        """What stands in the way of the next job, or which models there are."""
        have = models.there()
        paid = 'claude' in have and self.workshop.billed
        *some, last = [models.TOOLS[t] for t in have] or ['']
        found = 'พบ ' + ' และ '.join(filter(None, (', '.join(some), last))) + '\nโน้ตและลิงก์ที่เพิ่มจะถูกส่งให้โมเดลสรุปทันที' + ('\nคลิป YouTube ต้องมี gemini-api ด้วย กด "ตั้งค่าดูคลิป…"' if models.WATCHES not in have else '') + ('\n' + PAID if paid else '')
        none = 'ไม่พบ claude, agy หรือ gemini-api ในเครื่อง ติดตั้งอย่างใดอย่างหนึ่งก่อน จึงจะสรุปโน้ตได้ ส่วนคลิปต้องใช้ gemini-api กด "ตั้งค่าดูคลิป…"'
        self.hint.configure(text=self.wrong or (found if have else none), style='Warn.TLabel' if self.wrong or paid or not have else 'Note.TLabel')

    def tick(self):
        """Once a second: the clocks of the job that is being worked on and of those that wait for a model."""
        going = [j for j in list(self.workshop.jobs) if j.id in self.rows and (j is self.workshop.active or j.stage == 'queued' and j.tries)]
        for j in going:
            self.queue.set(j.id, 'stage', told(j, time.time()))
        if going:
            self._way()

    def _mark(self, tree, item):
        self.refresh()
        if item and tree.exists(item):
            tree.selection_set(item)
            tree.see(item)

    @property
    def job(self):
        chosen = self.queue.selection()
        return next((j for j in self.workshop.jobs if chosen and j.id == chosen[0]), None)

    def _do(self, work):
        if self.job:
            work(self.job)
            self.refresh()

    def _way(self):
        """The steps of the chosen job: which are done, which one is under way, and what went wrong."""
        j, t = self.job, self.way
        t.configure(state='normal')
        t.delete('1.0', 'end')
        for b, on in (self.halt, j and j.stage not in jobs.OVER), (self.redo, j and j.stage in jobs.OVER), (self.drop, j and j is not self.workshop.active):
            b.state(['!disabled' if on else 'disabled'])
        if j:
            names = [k for k, _ in WAY]
            at = names.index(j.stage) if j.stage in names else -1
            for n, (_, text) in enumerate(WAY):
                done = j.stage == 'done' or n < at
                t.insert('end', ('✓ ' if done else '● ' if n == at else '○ ') + text + '   ', 'ok' if done else 'now' if n == at else '')
            t.insert('end', '\n')
            if j.stage in ('failed', 'stopped'):
                tool = models.WATCHES if j.kind == 'clip' else j.tool or 'โมเดล'
                why = WHY.get(j.problem, WHY['failed']).format(tool=models.TOOLS.get(tool, tool), login=LOGIN.get(tool, LOGIN['claude'])) if j.problem else 'โปรแกรมปิดไประหว่างทาง กด "ทำใหม่" ได้'
                why = CLIP_NEEDS if j.kind == 'clip' and j.problem in ('missing', 'login') else why
                t.insert('end', short(why + (f': {j.detail[:150]}' if j.detail and j.problem in ('failed', 'none', 'answer', 'read') else '')) + (CLIP_HELP if j.kind == 'clip' and j.problem in ('failed', 'none', 'answer', 'time') else ''), 'bad')
            elif j.stage == 'done':
                t.insert('end', 'ได้: ' + ', '.join(f.removesuffix('.md') for f, _ in j.files) + f' (ใช้ {span(j.ended - j.began)})' + SMALL * (j.model == models.GEMINI_MODELS[-1]))
            else:
                t.insert('end', BUSY if j.stage == 'queued' and j.tries else j.source)
        t.configure(state='disabled')

    def _job(self):
        self._way()
        j = self.job
        if j and j.stage == 'done' and j.files and j.files[0][0] in self.books:
            self.library.selection_set(j.files[0][0])
            self.library.see(j.files[0][0])

    def _book(self):
        chosen = self.library.selection()
        if chosen and chosen[0] != self.file and not self.open(chosen[0]):
            self.library.selection_set(self.file if self.file and self.library.exists(self.file) else ())

    # the paper

    @property
    def unsaved(self):
        return self.file is not None and self.paper.content.rstrip() != self.saved.rstrip()

    def _settle(self):
        """May what is on the paper go? Asks when it is not saved."""
        if not self.unsaved:
            return True
        answer = messagebox.askyesnocancel('สมองกลาง', 'บันทึกสิ่งที่แก้ไว้ก่อนหรือไม่', parent=self.top)
        if answer:
            self.keep()
        return answer is not None

    def open(self, file, sure=False):
        """Put a guide on the paper: the name of its file, '' for a new one, None for nothing. False: the player wants to stay with the old one."""
        if not sure and not self._settle():
            return False
        text = NEW if file == '' else ''
        if file:
            try:
                text = self.shelf.text(file)
            except OSError:
                file, text = None, ''
        self.file, self.saved = file, '' if file == '' else text
        t = self.paper.text
        t.configure(state='normal')
        t.delete('1.0', 'end')
        t.insert('1.0', text)
        t.edit_reset()
        t.edit_modified(False)
        t.configure(state='disabled' if file is None else 'normal')
        self._about()
        return True

    def _about(self):
        """What stands around the paper."""
        there = self.file is not None
        for w in self.trust, self.save, self.undo, self.gone:
            w.state(['!disabled' if there else 'disabled'])
        self.gone.state(['!disabled' if self.file else 'disabled'])
        for w in self.times.winfo_children():
            w.destroy()
        self.times.pack_forget()
        if not there:
            self.name.configure(text='เลือกแนวทางจากรายการ หรือกด "แนวทางใหม่"')
            self.trust.set('')
            self.origin.state(['disabled'])
            self.doubts.configure(text='')
            self.state.configure(text='')
            return
        g = guides.parse(self.paper.content, self.file)
        self.name.configure(text=(g.title if self.file else 'แนวทางใหม่')[:60])
        self.trust.set(guides.TRUST[g.trust])
        self.origin.state(['!disabled' if g.source else 'disabled'])
        times = list(dict.fromkeys(s.at for s in g.steps if s.at and g.clip))[:6]
        for at in times:
            ttk.Button(self.times, text=at, width=len(at), style='Small.TButton', command=lambda at=at: self.on.link(g.link(at))).pack(side='left', padx=(0, 2))
        if times:
            self.times.pack(fill='x', pady=(0, 4), after=self.facts)
        wrong = self.check(g) if self.file or g.steps and g.steps[0].do else []
        self.doubts.configure(text='\n'.join('• ' + d for d in wrong[:5]) + (f'\n…และอีก {len(wrong) - 5} อย่าง' if len(wrong) > 5 else ''))
        self.state.configure(text='ยังไม่ได้บันทึก' if self.unsaved else f'{len(g.steps)} ขั้นตอน')

    def _touched(self, e):
        if self.paper.text.edit_modified():
            self.paper.text.edit_modified(False)
            if self.file is not None:
                self.state.configure(text='ยังไม่ได้บันทึก' if self.unsaved else '')

    def _trust(self):
        """The word is changed in the text itself, so the file says what the list says."""
        if self.file is None:
            return
        name, value = guides.FIELDS['trust'], self.trust.get()
        lines = self.paper.content.split('\n')
        n = next((n for n, l in enumerate(lines) if l.lstrip('-* ').startswith(name)), None)
        t = self.paper.text
        if n is None:
            t.insert('2.0', f'{name}: {value}\n')
        else:
            t.delete(f'{n + 1}.0', f'{n + 1}.end')
            t.insert(f'{n + 1}.0', f'{name}: {value}')
        if self.file:
            self.keep()

    def keep(self):
        """Save what is on the paper."""
        if self.file is None:
            return
        text = self.paper.content.rstrip() + '\n'
        try:
            self.file = self.shelf.save(text, self.file)
        except OSError as e:
            return self.state.configure(text=f'บันทึกไม่ได้: {e.strerror or e}')
        self.saved = text
        self.refresh()
        self._about()
        self.state.configure(text='บันทึกแล้ว')
        if self.library.selection() != (self.file,) and self.library.exists(self.file):
            self.library.selection_set(self.file)
        self.on.brain_saved()

    def _remove(self):
        if self.file and messagebox.askyesno('สมองกลาง', f'ลบ "{guides.parse(self.saved, self.file).title}" หรือไม่\nไฟล์จะถูกย้ายไปโฟลเดอร์ "ลบแล้ว" ยังกู้คืนได้', parent=self.top):
            self.shelf.remove(self.file)
            self.open(None, sure=True)
            self.refresh()
            self.on.brain_saved()

    def _origin(self):
        g = guides.parse(self.paper.content, self.file or '')
        if g.source:
            self.on.link(g.link())

    def close(self):
        if self._settle():
            self.top.destroy()
            self.on.brain_closed()
