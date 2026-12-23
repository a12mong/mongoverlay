"""Market prices from poe.ninja.

Every reply is kept on disk, so the program still shows the last known prices when the site does not answer.
One price is always stored as its worth in Exalted Orbs; `money` turns that into text for the player.
"""
import gzip
import http.client
import io
import json
import math
import re
import ssl
import time
import zlib
from dataclasses import dataclass
from urllib.parse import quote, urlsplit

from . import paths

HOST = 'poe.ninja'
AGENT = 'poe2-price-viewer/1.0'
LEAGUES = '/poe2/api/economy/leagues'         # all addresses: https://poe.ninja/docs/api
EXCHANGE_URL = '/poe2/api/economy/exchange/current/overview?league={}&type={}'
STASH_URL = '/poe2/api/economy/stash/current/item/overview?league={}&type={}'
EXCHANGE = ('Currency', 'Fragments', 'Abyss', 'UncutGems', 'LineageSupportGems', 'Essences', 'SoulCores', 'Idols', 'Runes',
            'Ritual', 'Expedition', 'Delirium', 'Breach', 'Verisium', 'Forgemarks')
STASH = ('UniqueWeapons', 'UniqueArmours', 'UniqueAccessories', 'UniqueFlasks', 'UniqueJewels', 'UniqueCharms', 'UniqueTablets',
         'UniqueSanctumRelics', 'PrecursorTablets')
ICON_HOSTS = ('assets.poe.ninja', 'web.poecdn.com')
MAX_BYTES = 30_000_000
THIN = 10       # fewer offers than this and the price is a guess
DAY = 86400


class SiteError(OSError):
    """The site answered, but not with what was asked for."""


class Site:
    """One HTTPS connection to one server, kept open between requests: 21 lists take one connection, not 21."""

    def __init__(self, host, timeout=12):
        self.host, self.timeout, self.con = host, timeout, None

    def get(self, path, etag='', limit=MAX_BYTES):
        """(status, etag, body). Redirects are not followed: the known addresses answer directly."""
        head = {'User-Agent': AGENT, 'Accept-Encoding': 'gzip', 'Accept': '*/*'}
        if etag:
            head['If-None-Match'] = etag
        for last in (False, True):
            fresh = self.con is None
            try:
                if fresh:
                    self.con = http.client.HTTPSConnection(self.host, timeout=self.timeout, context=ssl.create_default_context())
                self.con.request('GET', path, headers=head)
                r = self.con.getresponse()
                body = r.read(limit + 1)
                break
            except (OSError, http.client.HTTPException) as e:
                self.close()
                if fresh or last:       # a kept-open connection may simply have been closed by the server: try once more
                    raise e if isinstance(e, OSError) else SiteError(f'{self.host}: {e!r}')
        if len(body) > limit:
            self.close()
            raise SiteError(f'{self.host}: reply too large')
        if r.getheader('Content-Encoding') == 'gzip':
            try:
                with gzip.GzipFile(fileobj=io.BytesIO(body)) as z:
                    body = z.read(limit + 1)
            except (EOFError, zlib.error) as e:
                raise SiteError(f'{self.host}: {e!r}') from e
            if len(body) > limit:
                raise SiteError(f'{self.host}: reply too large')
        return r.status, r.getheader('ETag') or '', body

    def close(self):
        if self.con:
            self.con.close()
        self.con = None


@dataclass(slots=True, frozen=True)
class Item:
    name: str
    ex: float                   # worth of one, in Exalted Orbs
    kind: str                   # list it came from, such as 'Currency' or 'UniqueArmours'
    icon: str = ''              # address of its picture
    base: str = ''              # base type, uniques only
    offers: int = -1            # how many are for sale; of what is sold in stacks: how many were sold in six hours; -1: not known

    @property
    def unique(self):
        return self.kind.startswith('Unique')

    @property
    def picture(self):
        """Name of its picture: the same for all bases that a unique is made on, unless they look different."""
        return self.icon.rsplit('/', 1)[-1]

    @property
    def rough(self):
        """Every piece is different: the price is what most of them cost."""
        return self.kind in STASH

    @property
    def thin(self):
        return 0 <= self.offers < THIN


class PriceBook:
    """All prices of one league at one moment."""

    def __init__(self, league, when, div, chaos, items, failed=()):
        self.league, self.when, self.div, self.chaos = league, when, div, chaos     # div, chaos: worth in Exalted Orbs
        self.items, self.failed = items, failed         # failed: lists that could not be renewed
        self.strangers = []     # Items that nobody sells here, but in other leagues: no prices, only not to take them for something else
        self.by_name, self.by_base = {}, {}
        self.usual = {}         # (name, picture) -> Item
        for i in items:
            if i.unique:
                self.by_base.setdefault(i.base, []).append(i)
            # a unique sold on several bases (plain, Runeforged, ...): the one with the most offers is the usual one
            for known, k in (self.by_name, i.name), (self.usual, (i.name, i.picture)):
                if k not in known or i.unique and known[k].unique and i.offers > known[k].offers:
                    known[k] = i
        for v in self.by_base.values():
            v.sort(key=lambda i: -i.ex)

    @property
    def links(self):
        """Addresses of all the pictures that are needed to recognise things."""
        return {i.icon for i in (*self.items, *self.strangers) if i.icon}

    def money(self, ex, unit='auto', digits=3):
        """'1.2 div', '35 ex': `unit` is auto, ex, div or chaos."""
        if unit == 'auto':
            unit = 'div' if ex >= self.div else 'ex'
        worth = {'div': self.div, 'chaos': self.chaos}.get(unit, 1)
        return f'{short(ex / worth, digits)} {"c" if unit == "chaos" else unit}'


def short(v, digits=3):
    """At most three digits that matter: 0.42, 7.7, 15.4, 302, 12.5k. With digits=2: 15 instead of 15.4."""
    if v >= 9995:
        return f'{v / 1000:.3g}k' if v < 999_500 else f'{v / 1e6:.3g}m'
    if v >= 99.95 or digits == 2 and v >= 9.95:
        return f'{v:,.0f}'
    if v >= 0.095:
        return f'{v:.{digits}g}' if v >= 1 else f'{v:.2g}'
    return f'{v:.1g}' if v >= 0.001 else '0'


def _number(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0 else None


def _text(v):
    return v.strip() if isinstance(v, str) and 0 < len(v.strip()) <= 120 else ''


def _icon(v):
    u = urlsplit(v) if isinstance(v, str) else None
    return v if u and u.scheme == 'https' and u.netloc in ICON_HOSTS else ''


def rates(core):
    """(Exalted Orbs in one Divine, in one Chaos, in one unit of the list's own currency)."""
    main = core['primary']
    r = {**{k: _number(v) for k, v in core['rates'].items()}, main: 1.0}
    ex = r['exalted']
    if not ex or not r.get('divine') or not r.get('chaos'):
        raise SiteError('price list without exchange rates')
    return ex / r['divine'], ex / r['chaos'], ex


def parse(kind, data):
    """Rows of one list: [name, ex, icon, base, offers]."""
    one = rates(data['core'])[2]
    out = []
    if kind in EXCHANGE:
        items = {i.get('id'): i for i in data['items']}
        for l in data['lines']:
            i, v, traded = items.get(l.get('id'), {}), _number(l.get('primaryValue')), _number(l.get('volumePrimaryValue'))
            if _text(i.get('name')) and v is not None:
                # the price is an average of six hours, and what is traded is given as its worth per hour
                sold = -1 if traded is None or not v else round(6 * traded / v)
                # the site rounds: an Exalted Orb would come out at 0.99998 ex and miss a limit of 1 ex
                out.append([_text(i['name']), 1. if i['name'] == 'Exalted Orb' else v * one, _icon(i.get('image')), '', sold])
        return out
    best = {}
    for l in data['lines']:
        name, base, v, offers = _text(l.get('name')), _text(l.get('baseType')), _number(l.get('primaryValue')), _number(l.get('listingCount'))
        if not name or not base or v is None:
            continue
        offers = -1 if offers is None else int(offers)
        if kind == 'PrecursorTablets':
            # listed as normal, magic and rare. They drop as one of the first two, and nothing tells which: the magic one, as a guess
            if l.get('variant') in ('Normal', 'Rare'):
                continue
            offers = 0
        # some are listed both plain and corrupted: the plain one counts, then the most common one, then the cheapest
        rank, k = (bool(l.get('corrupted')), -offers, v), (name, base)
        if k not in best or rank < best[k][0]:
            best[k] = rank, [name, v * one, _icon(l.get('icon')), base, offers]
    return [r for _, r in best.values()]


def _keep(f, what):
    """On disk for the next start. A full disk or a file in use is no reason to go without prices now."""
    try:
        paths.save(f, json.dumps(what, ensure_ascii=False, separators=(',', ':')).encode())
    except OSError:
        pass


def _slug(league):
    return re.sub(r'[^a-z0-9]+', '-', league.lower()).strip('-') or 'league'


def book_file(league):
    return paths.data('prices', _slug(league) + '.json')


def build(saved):
    items = [Item(n, ex, kind, icon, base, offers) for kind in EXCHANGE + STASH for n, ex, icon, base, offers in saved['rows'].get(kind, [])]
    return PriceBook(saved['league'], saved['when'], saved['div'], saved['chaos'], items, saved['failed'])


def _read(f):
    try:
        saved = json.loads(f.read_text(encoding='utf-8'))
        if saved['version'] == 2 and saved['league'] and saved['rows'] and isinstance(saved['etag'], dict) and isinstance(saved['at'], dict):
            build(saved)            # a damaged file is as good as none
            return saved
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def read_saved(league):
    saved = _read(book_file(league))
    return saved if saved and saved['league'] == league else None


def load(league):
    """Prices from disk, or None. A first download that broke off is kept only to have less to ask for the next time."""
    saved = read_saved(league)
    return _beside_others(build(saved)) if saved and saved['when'] else None


def _beside_others(book):
    """Adds what only the other leagues on this computer have a price for. In a new or a small league that is a lot."""
    found = {}
    for f in book_file(book.league).parent.glob('*.json'):
        other = _read(f)
        if other and other['league'] != book.league:
            found.update((i.icon, i) for i in build(other).items if i.icon and i.name not in book.by_name)
    book.strangers = list(found.values())
    return book


def refresh(league, site=None):
    """Download every list that changed, save, and return the new PriceBook. Raises OSError when the site has nothing new to say."""
    site = site or Site(HOST)
    saved = read_saved(league) or {'version': 2, 'league': league, 'rows': {}, 'etag': {}, 'at': {}, 'div': 0, 'chaos': 0, 'when': 0, 'failed': []}
    known, now, failed, broken, stopped = saved['rows'], time.time(), [], 0, ''
    try:
        for kind in EXCHANGE + STASH:
            url = (EXCHANGE_URL if kind in EXCHANGE else STASH_URL).format(quote(league), kind)
            status, etag, body = site.get(url, saved['etag'].get(kind, '') if known.get(kind) else '')
            rows = None
            if status == 200:
                try:
                    data = json.loads(body)
                    rows = parse(kind, data)
                    if kind == 'Currency' and rows:
                        saved['div'], saved['chaos'], _ = rates(data['core'])
                except (SiteError, ValueError, KeyError, TypeError, AttributeError):
                    rows = None
            if rows or status == 304 or rows == [] and kind != 'Currency' and not known.get(kind):      # an empty list never replaces known prices
                saved['at'][kind] = now
                if rows is not None:
                    # what nobody traded lately is not in the list any more: its last price stays, as a guess
                    listed = {(r[0], r[3]) for r in rows}
                    known[kind], saved['etag'][kind] = rows + [[*r[:4], 0] for r in known.get(kind, ()) if (r[0], r[3]) not in listed], etag
                continue
            failed.append(kind)
            broken += status >= 500
            if kind == 'Currency' or status in (403, 429) or broken > 2:        # no such league, not welcome, or out of order: do not keep asking
                stopped = f'{site.host} has no {kind} prices for {league} (status {status})'
                break
    finally:
        site.close()
    if not stopped:
        saved['when'], saved['failed'] = now, failed
        for kind in failed:
            if now - saved['at'].get(kind, 0) > DAY and known.get(kind):        # an old price is no more than a guess
                known[kind] = [[*r[:4], 0] for r in known[kind]]
    if known.get('Currency') and saved['div']:
        _keep(book_file(league), saved)
    if stopped:             # what came before is kept, so the next try has less to ask for
        raise SiteError(stopped)
    if not known.get('Currency') or not saved['div']:
        raise SiteError('no currency prices for ' + league)
    return _beside_others(build(saved))


def current(chosen, names):
    """The league to use: the one the player has chosen as long as it exists, else the current one, and for a hardcore player its twin: there prices are others."""
    if not names or chosen in names:
        return chosen
    twin = 'HC ' + names[0]
    return twin if chosen.startswith('HC ') and twin in names else names[0]


def leagues(site=None):
    """Names of the leagues that have prices, the current one first: the site keeps them in that order."""
    site = site or Site(HOST)
    try:
        status, _, body = site.get(LEAGUES)
        if status != 200:
            raise SiteError(f'{site.host} answered {status}')
        names = [n for l in json.loads(body) if (n := _text(l.get('id')))]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise SiteError(f'league list not understood: {e!r}') from e
    finally:
        site.close()
    if not names:
        raise SiteError('empty league list')
    _keep(paths.data('leagues.json'), names)
    return names


def saved_leagues():
    try:
        names = json.loads(paths.data('leagues.json').read_text(encoding='utf-8'))
        return [n for n in names if _text(n)]
    except (OSError, ValueError, TypeError):
        return []
