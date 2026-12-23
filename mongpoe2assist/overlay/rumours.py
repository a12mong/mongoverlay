"""The panel "Uncharted Waters" on the Atlas: up to three rumours, each of which stands for one kind of island.

What a rumour means and how good it is comes from a sheet that players keep, the "Expedition Cheatsheet".  It is downloaded,
not shipped, and it knows the rumours in English only.
"""
import csv
import io
import json
import re
import time
from typing import NamedTuple

import cv2
import numpy as np
from rapidfuzz.distance import Levenshtein

from ..core import paths
from ..core.ocr import cut
from ..core.prices import Site, SiteError

HOST = 'docs.google.com'
SHEET = '/spreadsheets/d/16YU8mSS7TdLPdmOunVjiPn_NrKVGfcnMkuMQDy8jgZA/gviz/tq?tqx=out:csv&gid=0'
EVERY = 86400                   # s between two downloads
GRADE = re.compile('[SABCDF][+-]?(?![a-z])')
HINT = 'usealogbooktochartthearea'      # the line above the rumours
LINE = .009, .036               # height of a line of text, in window heights
ROWS = 5                        # lines of dark text on the parchment, at most: the hint, perhaps the heading, three rumours
STRETCH = 1.5                   # the letters are narrow: the text reader does better with wider ones
EDGE = .64                      # from the middle of the panel to its right end, in widths of the hint
HAND = str.maketrans({'m': 'w', 'n': 'w', 'u': 'w', 'v': 'r', 'f': 't', 'l': 't', 'i': 't', 'h': 'k', 'g': 'y', 'a': 'o', 'e': 'c'})    # look alike in handwriting
SURE, APART = .6, .15           # how much of a rumour must fit, and how much better than the next best


class Island(NamedTuple):
    rumour: str
    place: str
    what: str
    grade: str                  # 'S+' down to 'F'


def _plain(text):
    return re.sub('[^a-z]', '', text.lower())


def parse(text):
    """[Island] from the sheet: one line each for rumour, kind of map, what is there, rating."""
    out = []
    for row in csv.reader(io.StringIO(text)):
        row = [' '.join(c.split())[:60] for c in row[:4]] + [''] * 4
        grade = GRADE.match(row[3])
        if grade and _plain(row[0]):
            out.append(Island(*row[:3], grade[0]))
    return out


def refresh(site=None):
    """Download the sheet when the copy on disk is a day old. True: there is something new."""
    f = paths.data('rumours.json')
    if f.exists() and 0 < time.time() - f.stat().st_mtime < EVERY:
        return False
    site = site or Site(HOST)
    try:
        status, _, body = site.get(SHEET, limit=1_000_000)
    finally:
        site.close()
    try:
        found = parse(body.decode('utf-8', 'replace')) if status == 200 else []
    except csv.Error:
        found = []
    if not found:
        raise SiteError(f'{site.host} answered {status} without any rumours')
    paths.save(f, json.dumps(found, ensure_ascii=False, indent=0).encode())
    return True


def load():
    try:
        return [Island(*map(str, row)) for row in json.loads(paths.data('rumours.json').read_text(encoding='utf-8'))]
    except (OSError, ValueError, TypeError):
        return []


def find(img, boxes, h=None):
    """Groups of lines that may be the panel: dark text on something bright, one below the other around the same middle."""
    h = h or img.shape[0]
    lines = []
    for b in sorted(boxes, key=lambda b: b[1]):
        if LINE[0] * h < b[3] < LINE[1] * h and b[2] > 2 * b[3]:
            x, y, w, bh = (max(0, round(v)) for v in b)
            g = cv2.cvtColor(img[y:y + bh, x:x + w], cv2.COLOR_BGR2GRAY)
            if g.size and np.median(g) > max(90, g.mean()):
                lines.append(b)
    out = []
    for n, a in enumerate(lines):
        group = [a]
        for b in lines[n + 1:]:
            if abs(b[0] + b[2] / 2 - a[0] - a[2] / 2) < .08 * a[2] and .3 * a[3] < b[1] - group[-1][1] < 5 * a[3] and b[2] < 1.1 * a[2]:
                group.append(b)
        if 1 < len(group):
            out.append(group[:ROWS])
    return out


def read(img, boxes, ocr, h=None):
    """[((x, y, w, h) up to the right end of the panel, text)] of the rumours, or None when the panel is not on the screen."""
    groups = find(img, boxes, h)
    heads = ocr.read([cut(img, g[0], 1) for g in groups])
    g = next((g for g, l in zip(groups, heads) if _like(l.text, HINT) > .7), None)
    if g is None:
        return None
    x, _, w, _ = g[0]
    lines = ocr.read([cv2.resize(cut(img, b, 2), None, fx=STRETCH, fy=1, interpolation=cv2.INTER_CUBIC) for b in g[1:]])
    return [((b[0], b[1], x + (.5 + EDGE) * w - b[0], b[3]), l.text) for b, l in zip(g[1:], lines) if len(_plain(l.text)) > 2 and _like(l.text, 'islandrumours') < .6]


def _like(text, other):
    return Levenshtein.normalized_similarity(_plain(text), other)


def match(text, islands):
    """The island a badly read, handwritten line stands for, or None."""
    t = _plain(text).translate(HAND)
    best = sorted(((_like(t, _plain(i.rumour).translate(HAND)), i) for i in islands), key=lambda x: -x[0])
    return best[0][1] if best and best[0][0] >= SURE and (len(best) < 2 or best[0][0] - best[1][0] >= APART) else None
