"""Pictures of items, needed to recognise what the Ritual window offers. Each one is downloaded once and kept."""
import base64
import hashlib
import json
import random
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import cv2
import numpy as np

from . import paths
from .prices import ICON_HOSTS, Site, SiteError

PER_HOST = 3            # connections to one server
MAX_BYTES, MAX_SIDE = 2_000_000, 1000


def cells(url):
    """(w, h) of the item in inventory cells: written in the address of a unique's picture, everything else is one cell."""
    try:
        code = url.split('/image/')[1].split('/')[0]
        info = json.loads(base64.urlsafe_b64decode(code + '=' * (-len(code) % 4)))[2]
        w, h = int(info.get('w', 1)), int(info.get('h', 1))
    except (IndexError, ValueError, TypeError, AttributeError, KeyError):
        return 1, 1
    return (w, h) if 1 <= w <= 3 and 1 <= h <= 5 else (1, 1)


def file(url):
    return paths.data('icons', hashlib.md5(url.encode()).hexdigest())


def missing(urls):
    return [u for u in sorted(set(urls)) if u and not file(u).exists()]


def fetch(urls, progress=lambda done, total: None, stop=lambda: False):
    """Download pictures that are not on disk yet; returns those to ask for again later. Stops at a server that is busy or out of reach, or when `stop()` says so."""
    todo = missing(urls)
    random.shuffle(todo)        # neighbours are of one kind: a kind that the server refuses must not look like a server that refuses all, time and again
    lock, done, again = threading.Lock(), [0], []

    def work(host, mine):
        site, refused = Site(host), []
        try:
            for n, u in enumerate(mine):
                try:
                    if stop():
                        raise SiteError('something else comes first')
                    p = urlsplit(u)
                    status, _, body = site.get(p.path + ('?' + p.query if p.query else ''), limit=MAX_BYTES)
                    refused = [*refused, u] if status == 403 else []
                    if status == 429 or status >= 500 or len(refused) > 2:      # busy, out of order, or not willing
                        raise SiteError(f'{host} answered {status}')
                    if status == 200 and decode(body) is not None:
                        paths.save(file(u), body)
                except OSError:
                    with lock:
                        again.extend(dict.fromkeys(refused + mine[n:]))
                    return
                with lock:
                    done[0] += 1
                    progress(done[0], len(todo))
        finally:
            site.close()

    jobs = []
    for host in ICON_HOSTS:
        mine = [u for u in todo if urlsplit(u).netloc == host]
        jobs += [(host, mine[i::PER_HOST]) for i in range(PER_HOST) if mine[i::PER_HOST]]
    if jobs:
        with ThreadPoolExecutor(len(jobs)) as pool:
            for j in [pool.submit(work, *j) for j in jobs]:
                j.result()
    return again


def _size(raw):
    """(w, h) from the head of a PNG or WebP file, before anything is unpacked: a small file can hold a huge picture. (0, 0) for other files."""
    def n(a, b, order='little'):
        return int.from_bytes(raw[a:b], order)
    if raw.startswith(b'\x89PNG'):
        return n(16, 20, 'big'), n(20, 24, 'big')
    kind = raw[12:16] if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP' else b''
    if kind == b'VP8X':
        return n(24, 27) + 1, n(27, 30) + 1
    if kind == b'VP8L':
        return (n(21, 25) & 0x3fff) + 1, (n(21, 25) >> 14 & 0x3fff) + 1
    return (n(26, 28) & 0x3fff, n(28, 30) & 0x3fff) if kind == b'VP8 ' else (0, 0)


def decode(raw):
    """BGRA picture, or None when these bytes are not one."""
    if not all(0 < n <= MAX_SIDE for n in _size(raw)):
        return None
    im = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
    if im is None or im.ndim != 3 or im.dtype != np.uint8 or max(im.shape[:2]) > MAX_SIDE:
        return None
    return im if im.shape[2] == 4 else cv2.cvtColor(im, cv2.COLOR_BGR2BGRA)


def load(url):
    """A picture from disk, or None. A damaged one is thrown away, so that it is fetched again."""
    if not url:
        return None
    try:
        im = decode(file(url).read_bytes())
        if im is None:
            file(url).unlink()
        return im
    except OSError:
        return None
