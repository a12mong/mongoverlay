"""Finding and reading lines of text in a picture, Thai and English, on the CPU.

The two small models are the detector and the reader of OpenThai 2.2 OCR Text (Apache-2.0, see assets/ocr/NOTICE).
One thread is enough: about 130 ms to find all text on a screen, 5 ms to read a line.
"""
import re
import unicodedata
from typing import NamedTuple

import cv2
import numpy as np
import onnxruntime as ort

from . import paths

MEAN = np.array([.485, .456, .406], np.float32) * 255
STD = np.array([.229, .224, .225], np.float32) * 255
HEIGHT = 48         # the reader takes lines this high
TWIN = {c: digit for digit, *more in ('0OoQD', '1Iil|!', '2Zz', '5Ss', '8B') for c in (digit, *more)}         # digits and the letters that look like them
ZED = re.compile(r'^(\W{0,2}[0-9]{0,3})[Zz](?=[0-9]{0,3}\s?[xX×])')     # a Z in the number in front of a name


class Line(NamedTuple):
    text: str
    sure: float         # 0 to 1
    at: tuple           # where each letter is, in px from the left of the picture that was read


NOTHING = Line('', 0., ())


def _session(name, threads):
    o = ort.SessionOptions()
    o.intra_op_num_threads, o.inter_op_num_threads = threads, 1
    o.add_session_config_entry('session.intra_op.allow_spinning', '0')      # waiting threads must not burn the game's CPU time
    o.enable_mem_pattern = False            # it keeps a plan for every size of picture it has met, 100 MB in an evening, and saves no time
    return ort.InferenceSession(paths.asset('ocr', name).read_bytes(), o, providers=['CPUExecutionProvider'])


class Ocr:
    def __init__(self, threads=1, thai=None):
        """thai: is the game in Thai? None: judge by what is on the screen."""
        self.det, self.rec = _session('det.onnx', threads), _session('rec.onnx', threads)
        letters = paths.asset('ocr', 'rec_dict.txt').read_text(encoding='utf-8').split('\n')
        self.letters = [''] + [c for c in letters if c] + [' ']
        self.thai, self.seen = thai, False
        plain = [unicodedata.normalize('NFD', c)[:1] for c in self.letters]
        self.accents = [(i, self.letters.index(c)) for i, c in enumerate(plain) if not self.letters[i].isascii() and c.isascii() and c in self.letters]
        # consonants and leading vowels: a stain is read as a stray mark or two, never as several of these
        self.solid = np.array(['\u0e01' <= c <= '\u0e30' or '\u0e40' <= c <= '\u0e44' for c in self.letters])
        self.latin = np.array([c.isascii() for c in self.letters])

    def find(self, img, scale=1.0):
        """Boxes (x, y, w, h) of text lines. `scale`: shrink the picture this much first, text should end up 7 to 20 px high."""
        h, w = img.shape[:2]
        size = max(32, round(w * scale / 32) * 32), max(32, round(h * scale / 32) * 32)
        x = cv2.resize(img, size, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR).astype(np.float32)
        x -= MEAN
        x /= STD
        p = self.det.run(None, {'x': x.transpose(2, 0, 1)[None]})[0][0, 0]
        n, lab, stats, _ = cv2.connectedComponentsWithStats((p > .2).astype(np.uint8), connectivity=8)
        fx, fy = w / size[0], h / size[1]
        out = []
        for i in range(1, n):
            x, y, bw, bh, area = stats[i]
            if bw < 3 or bh < 3:
                continue
            here = lab[y:y + bh, x:x + bw] == i
            if p[y:y + bh, x:x + bw][here].mean() < .4:
                continue
            d = area * 1.4 / (2 * (bw + bh))        # the model marks the core of a line: grow it back to the full letters
            out.append(((x - d) * fx, (y - d) * fy, (bw + 2 * d) * fx, (bh + 2 * d) * fy))
        return out

    def read(self, crops, batch=6, thai=None):
        """A Line for each picture of one line of text. thai=False: there can be no Thai letters in it."""
        xs = [_line(c) if c.size and min(c.shape[:2]) > 3 else None for c in crops]
        order = sorted((i for i, x in enumerate(xs) if x is not None), key=lambda i: xs[i].shape[1])
        raw = {}
        for a in range(0, len(order), batch):
            ids = order[a:a + batch]
            x = np.ones((len(ids), 1, HEIGHT, max(xs[i].shape[1] for i in ids)), np.float32)
            for row, i in zip(x, ids):
                row[0, :, :xs[i].shape[1]] = xs[i]
            p = self.rec.run(None, {'x': np.repeat(x, 3, 1)})[0]
            for accent, letter in self.accents:
                np.maximum(p[:, :, letter], p[:, :, accent], out=p[:, :, letter])
            every = p.argmax(2), p.max(2)
            p[:, :, ~self.latin] = 0
            for i, *found in zip(ids, *every, p.argmax(2), p.max(2)):
                raw[i] = *found, x.shape[3] / p.shape[1] * crops[i].shape[0] / HEIGHT       # last: one step of the reader in px of the crop
        thai = self.thai if thai is None else thai
        if thai is None:
            self.seen = thai = self._is_thai(raw.values())
        lines = [self._text(*raw[i][:2] if thai else raw[i][2:4], raw[i][4]) if i in raw else NOTHING for i in range(len(xs))]
        # in the letters of the Thai game only a 2 is taken for a Z, in those of the English one a 7 is, too
        return [l._replace(text=ZED.sub(r'\g<1>2', l.text)) for l in lines] if thai else lines

    def _is_thai(self, raw):
        """An English game shows no line with three different clear Thai letters. With nothing to go by it is what it was before."""
        clear = [len(set(b[self.solid[b] & (s > .8)].tolist())) for b, s, *_ in raw]
        return any(n > 2 for n in clear) or (self.seen and len(clear) < 12)

    def _text(self, best, sure, px):
        keep, letters = [], []
        for k in np.flatnonzero((best != 0) & (np.r_[0, best[:-1]] != best)):
            c = self.letters[best[k]]
            last = letters[-1] if letters and best[k - 1] else ''
            if c in TWIN and TWIN[c] == TWIN.get(last) and TWIN[c] in (c, last):
                letters[-1] = TWIN[c]       # one digit that is a '0' in one step and an 'O' in the next: between two digits there is always a gap
                continue
            keep.append(k)
            letters.append(c)
        while letters and letters[-1] == ' ':
            letters.pop()
        lead = next((n for n, c in enumerate(letters) if c != ' '), 0)
        keep = keep[lead:len(letters)]
        if not len(keep):
            return NOTHING
        return Line(''.join(letters[lead:]), float(sure[keep].mean()), tuple(float(k + .5) * px for k in keep))


def _line(crop):
    """The crop as dark letters on a light ground, HEIGHT px high, values -1 to 1."""
    g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    if np.median(g) < g.mean():     # most of a line is background: letters are brighter than it here
        g = 255 - g
    w = max(16, round(HEIGHT * g.shape[1] / g.shape[0]))
    g = cv2.resize(g, (w, HEIGHT), interpolation=cv2.INTER_AREA if g.shape[0] > HEIGHT else cv2.INTER_CUBIC)
    return g.astype(np.float32) / 127.5 - 1


def cut(img, box, pad=0):
    """The part of the picture inside a box, clipped to the picture."""
    x, y, w, h = box[:4]
    return img[max(0, int(y) - pad):max(0, int(y + h) + pad + 1), max(0, int(x) - pad):max(0, int(x + w) + pad + 1)]


def piece(ink):
    """(start, end) of the first piece of ink along a line. `ink`: is there any in this column?"""
    start = int(np.argmax(ink))
    return start, start + int(np.argmin(np.append(ink[start:], False)))
