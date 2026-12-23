"""Which modifiers items can have, and how often each comes up, from poe2db.tw and Craft of Exile.

How often (the weight) is not in the files of the game: players have worked it out, and both sites publish what is known.
One page of poe2db.tw is asked for per kind of item, when it is needed, and the data of Craft of Exile once for all of them.
Both stay in the data folder and are asked for again after a week.  Nothing of them is shipped with the program: poe2db.tw
is CC BY-NC-SA 3.0, and Craft of Exile has not published any terms.
"""
import html
import json
import re
import threading
import time
from typing import NamedTuple

from ..core import paths
from ..core.prices import Site, SiteError

POE2DB, COE = 'poe2db.tw', 'www.craftofexile.com'
COE_DATA = '/json/poe2/main/poec_data.json'
ORBS = 'Stackable_Currency'         # the page with the rules of all orbs
WEEK = 7 * 86400
GAP = 1.                            # s between two pages: these sites are run by single persons
AFFIX = {'1': 'prefix', '2': 'suffix'}
KINDS = 'normal', 'essence', 'perfect_essence', 'desecrated', 'corrupted', 'bloodmark', 'liquid', 'chronomancy', 'marksman', 'decay', 'soul', 'destruction', 'berserking'
UNKNOWN = 1                         # both write this where they do not know a weight
VERSION = 2


class NoPage(SiteError):
    """poe2db.tw has no modifiers for this kind of item."""


class Row(NamedTuple):
    """One tier of a modifier on one kind of item, as poe2db.tw lists it."""
    kind: str           # one of KINDS
    affix: str          # 'prefix', 'suffix' or '' for what is neither
    groups: tuple       # an item has at most one modifier of each group
    level: int          # the item level it needs
    weight: int         # 0: not known
    text: str           # '+(41-45)% to Cold Resistance'; more than one line when it does more than one thing
    by: str = ''        # what gives it, when that is a certain essence, alloy or liquid emotion
    spawn: tuple = ()   # tags of items; an item that has one of those that begin with no_ cannot have it


def plain(markup):
    """The text of a piece of HTML."""
    text = html.unescape(re.sub(r'<[^>]+>', '', re.sub(r'<br\s*/?>', '\n', str(markup))))
    return '\n'.join(' '.join(line.split()) for line in text.replace('\u2014', '-').replace('\u2013', '-').split('\n')).strip()


def _weight(v):
    w = int(float(v or 0))
    return w if w > UNKNOWN else 0


def parse_page(text):
    """[Row] from the page of one kind of item."""
    start = re.search(r'new ModsView\(\s*(?=\{)', text)
    if not start:
        raise NoPage(f'{POE2DB}: no modifiers on this page')
    data, out = json.JSONDecoder().raw_decode(text, start.end())[0], []
    for kind in KINDS:
        for r in data.get(kind) or ():
            out.append(Row(kind, AFFIX.get(str(r.get('ModGenerationTypeID')), ''), tuple(map(str, r['ModFamilyList'])), int(r['Level']), _weight(r.get('DropChance')),
                           plain(r['str']), plain(r['Name']) if 'essence' in kind or kind == 'liquid' else '', tuple(map(str, r.get('spawn_no') or ()))))
    return out


def parse_orbs(text):
    """{name of an orb: the least level of the modifiers it adds}."""
    parts, out = re.split(r'</a>\s*<div>\s*<div class="property">Stack Size', text), {}
    for before, after in zip(parts, parts[1:]):
        least = re.match(r'[^\n]*?Minimum Modifier Level\s*:\s*(\d+)', plain(after))
        if least:
            out[plain(before.rsplit('>', 1)[-1])] = int(least[1])
    return out


def parse_coe(text):
    """The part of the data of Craft of Exile that is of use here: {'items': {base type: kind}, 'weights': {kind: [[affix, groups, level, weight, text]]}}."""
    d = json.loads(text[text.index('{'):].rstrip().rstrip(';'))
    known, weights = {m['id_modifier']: m for m in d['modifiers']['seq']}, {}
    for kind, mods in d['basemods'].items():
        rows = weights[kind] = []
        for i in mods:
            m = known[i]
            if m['affix'] in AFFIX.values() and m['id_mgroup'] == '1':
                rows += [[m['affix'], sorted(json.loads(m['modgroups'] or '[]')), int(t['ilvl']), _weight(t['weighting']), m['name_modifier']] for t in d['tiers'][i].get(kind, ())]
    return {'items': {i['name_bitem']: i['id_base'] for i in d['bitems']['seq']}, 'weights': weights}


class Library:
    """Both sites and what is kept of them. Every method may go online and take a while, and raises OSError when something is not to be had at all."""

    def __init__(self, sites=Site):
        self.sites, self.lock, self.last, self.open = sites, threading.Lock(), 0., {}
        self.stale = set()          # names of files that are older than they should be, because the site does not answer

    def page(self, name, thai=False, fresh=False):
        """[Row] of one kind of item, such as 'Rings' or 'Gloves_str_dex'."""
        rows = self._get(f'{name}.{"th" if thai else "en"}', POE2DB, f'/{"th" if thai else "us"}/{name}', lambda t: [list(r) for r in parse_page(t)], fresh)
        return [Row(*(tuple(v) if isinstance(v, list) else v for v in r)) for r in rows]

    def orbs(self, fresh=False):
        """{name of an orb: the least level of the modifiers it adds}."""
        return self._get('orbs', POE2DB, '/us/' + ORBS, parse_orbs, fresh)

    def coe(self, fresh=False):
        return self._get('craftofexile', COE, COE_DATA, parse_coe, fresh)

    def when(self, name):
        """When a file was last found to be up to date; 0: never."""
        return (self._load(name) or {'when': 0})['when']

    def _get(self, name, host, path, parse, fresh):
        with self.lock:
            saved = self._load(name)
            if saved and not fresh and 0 <= time.time() - saved['when'] < WEEK:
                return saved['data']
            try:
                time.sleep(max(0., self.last + GAP - time.monotonic()) if host == POE2DB else 0)
                site = self.sites(host)
                try:
                    status, etag, body = site.get(path, saved['etag'] if saved else '')
                finally:
                    site.close()
                    self.last = time.monotonic()
                if status == 304 and saved:
                    data = saved['data']
                elif status == 200:
                    try:
                        data = parse(body.decode('utf-8', 'replace'))
                    except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
                        raise SiteError(f'{host}{path} not understood: {e!r}') from e
                    if not data:
                        raise SiteError(f'{host}{path} is empty')
                else:
                    raise (NoPage if status == 404 else SiteError)(f'{host}{path} answered {status}')
            except OSError:
                if not saved:
                    raise
                self.stale.add(name)            # better last week's than none
                return saved['data']
            self.stale.discard(name)
            # the server writes -gzip into the mark of a packed file, and then does not know it any more
            saved = self.open[name] = {'version': VERSION, 'when': time.time(), 'etag': etag.replace('-gzip"', '"') or (saved or {}).get('etag', ''), 'data': data}
            try:
                paths.save(self._file(name), json.dumps(saved, ensure_ascii=False, separators=(',', ':')).encode())
            except OSError:
                pass
            return data

    @staticmethod
    def _file(name):
        return paths.data('craft', name + '.json')

    def _load(self, name):
        if name not in self.open:
            try:
                saved = json.loads(self._file(name).read_text(encoding='utf-8'))
                if saved['version'] != VERSION or not saved['data'] or not isinstance(saved['when'], (int, float)) or not isinstance(saved['etag'], str):
                    return None
            except (OSError, ValueError, KeyError, TypeError):
                return None
            self.open[name] = saved
        return self.open[name]
