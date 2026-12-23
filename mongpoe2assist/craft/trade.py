"""The official trade site with the filters filled in, as an address for the player's own browser.

Since version 1.0 the end of such an address is the whole search, so nothing is asked of the site to make one.  The site knows
every line a modifier can have by a number, and that is made of the names the game has for the stats in the line:
assets/stats.json has those of all our base types (tools/make_stats.py).

A search is a dictionary in the site's own words.  How the address is made, the names of the categories and most rules for a
search come from Affixsmith, the way to a number from Path of Building (both MIT, see THIRD_PARTY.md).
"""
import base64
import functools
import gzip
import json
import math
import re
from urllib.parse import quote

from ..core import paths
from .mods import ranges
from .plan import Cannot, check

PAGE = 'https://pathofexile2.com/trade/search/poe2/'
LONGEST = 2000                      # characters: Windows hands no more than 2,081 of an address to a browser
CATEGORIES = {'Rings': 'accessory.ring', 'Amulets': 'accessory.amulet', 'Belts': 'accessory.belt', 'Body_Armours': 'armour.chest', 'Boots': 'armour.boots', 'Gloves': 'armour.gloves',
              'Helmets': 'armour.helmet', 'Quivers': 'armour.quiver', 'Tower_Shields': 'armour.shield', 'Targes': 'armour.shield', 'Crest_Shields': 'armour.shield', 'Bucklers': 'armour.buckler',
              'Foci': 'armour.focus', 'Bows': 'weapon.bow', 'Crossbows': 'weapon.crossbow', 'Claws': 'weapon.claw', 'Daggers': 'weapon.dagger', 'Flails': 'weapon.flail', 'Spears': 'weapon.spear',
              'Quarterstaves': 'weapon.warstaff', 'Sceptres': 'weapon.sceptre', 'Staves': 'weapon.staff', 'Wands': 'weapon.wand', 'Talismans': 'weapon.talisman', 'One_Hand_Axes': 'weapon.oneaxe',
              'One_Hand_Maces': 'weapon.onemace', 'One_Hand_Swords': 'weapon.onesword', 'Two_Hand_Axes': 'weapon.twoaxe', 'Two_Hand_Maces': 'weapon.twomace', 'Two_Hand_Swords': 'weapon.twosword',
              **dict.fromkeys((old + stone for old in ('', 'Time-Lost_') for stone in ('Ruby', 'Emerald', 'Sapphire', 'Diamond')), 'jewel')}
KINDS = 'explicit', 'fractured', 'desecrated'
# What the site has a modifier as when neither an orb nor an essence gave it. The site refuses a whole search for a single filter it does not
# have, so nothing is asked for that is not sure: Liquids and Bloodmarks leave a modifier that is marked 'Crafted', and which of those it has is not known here.
MARKED = {'desecrated': 'desecrated', 'liquid': '', 'bloodmark': '', 'corrupted': ''}
CRAFTS = 'Essence of the Breach',           # the one essence that does the same
DEFENCES = '#% increased Armour, Evasion and Energy Shield'
PAIR = '# to #'
MARGIN = .1                         # so much less than on an item will do for one that is like it
NO_ITEM = 'ยังไม่ได้อ่านไอเทมของฐานนี้ วางภาพหรือข้อความของไอเทมก่อน'          # words.cannot() says it as it is

MIX, WORD = 0x5bd1e995, 0xffffffff
EACH, ALL = 0xc58f1a7b, 0x02312233          # what the game starts from for a single name, and for all names of a line


def _hash(data, seed):
    """MurmurHash2 of 32 bits."""
    h, whole = seed ^ len(data), len(data) & ~3
    for i in range(0, whole, 4):
        k = int.from_bytes(data[i:i + 4], 'little') * MIX & WORD
        h = (h * MIX ^ (k ^ k >> 24) * MIX) & WORD
    if data[whole:]:
        h = (h ^ int.from_bytes(data[whole:], 'little')) * MIX & WORD
    h = (h ^ h >> 13) * MIX & WORD
    return h ^ h >> 15


def number(stats):
    """The site's number for a line, from the names of the stats in it: ['additional_strength'] -> 4080418644."""
    return _hash(b''.join(_hash(s.encode(), EACH).to_bytes(4, 'little') for s in stats), ALL)


def category(page):
    """What the site calls a kind of item: 'Gloves_str_dex' -> 'armour.gloves'."""
    return CATEGORIES[re.sub('(_(str|dex|int))+$', '', page)]


def address(league, query):
    """The page of the site with a search, the same one every time. None when that would be too long, or when nothing is asked for: then the site would show every item of that kind."""
    if 'type' not in query and not any(group['filters'] for group in query['stats']):
        return None
    packed = gzip.compress(json.dumps(query, ensure_ascii=False, separators=(',', ':')).encode(), mtime=0)
    url = f'{PAGE}{quote(league, safe="")}/{base64.urlsafe_b64encode(packed).decode().rstrip("=")}'
    return url if len(url) <= LONGEST else None


# from modifiers to filters

@functools.cache
def _table():
    """What tools/make_stats.py made.
    lines   {a line: [its numbers]}; one with '-' counts the other way round on the site: 20% reduced is -20 there
    where   {number: the kind of item it is for} for lines that have more than one
    mods    {a modifier of several lines: [the number of each, or one for all]} where the lines alone would lead to others; '' is not to be asked for
    lacks   {one of KINDS: [the numbers the site does not have in it]}"""
    return json.loads(paths.asset('stats.json').read_text(encoding='utf-8'))


def pick(table, line, kind):
    """The number of a line on a kind of item, by its category: the one that is for this kind, else the one that is for no kind in particular. '' when there is none, or no telling which."""
    some = table['lines'].get(line, ())
    here = [n for n in some if kind.startswith(table['where'].get(n.strip('-'), '?'))] or [n for n in some if n.strip('-') not in table['where']]
    return here[0] if len(here) == 1 else ''


def _lines(mod, gear):
    """[(line of a modifier, its number or '')]."""
    table, text = _table(), mod.text
    if text == DEFENCES:            # poe2db.tw writes this for what an essence gives any piece of armour; on the item stands what the ordinary modifier of its group says
        text = next((m.text for m in gear.mods if m.kind == 'normal' and (m.affix, m.groups) == (mod.affix, mod.groups)), text)
    whole = table['mods'].get(text)
    if whole:
        return [*zip(text.split('\n') if len(whole) > 1 else [text], whole)]
    return [(line, pick(table, line, category(gear.base.page))) for line in text.split('\n')]


def _compared(line, numbers):
    """The number the site compares: the middle of '# to #', else the first one, as others are words of the line ('... per 10 Strength'). None when there is none: then it only has to be there."""
    if PAIR in line:
        at = line[:line.index(PAIR)].count('#')
        return sum(numbers[at:at + 2]) / 2
    return numbers[0] if numbers else None


def _least(v, margin):
    """A number less this share of it. A whole one stays whole and is rounded up, 3 is still 3, so what has the number itself always fits."""
    v = round(v, 2)
    low = round(v - abs(v) * margin, 2)
    return math.ceil(low) if v == int(v) else low


def _ask(gear, rows, margin, any_kind):
    """(the group of filters, [Mod] the site cannot be asked for) from [(Mod, its numbers or None)]. A line that two modifiers share is one on the site, with the sum of both."""
    least, left, lacks = {}, [], _table()['lacks']
    for mod, numbers in rows:
        kind, asked, at = '' if mod.by in CRAFTS else MARKED.get(mod.kind, KINDS[0]), False, 0
        for line, n in _lines(mod, gear) if kind and numbers is not None else ():
            v, at = _compared(line, numbers[at:at + line.count('#')]), at + line.count('#')
            if n and n.strip('-') not in lacks.get(kind, ()):
                asked, before = True, least.get((kind, n))
                least[kind, n] = v if v is None or before is None else before + v
        if not asked:
            left.append(mod)
    filters = []
    for (kind, n), v in least.items():
        kinds = [kind, *(k for k in KINDS if k != kind and n.strip('-') not in lacks.get(k, ()))] if any_kind else [kind]
        value = {} if v is None else {'value': {'max': -_least(v, margin)} if n[0] == '-' else {'min': _least(v, margin)}}
        filters += [{'id': f'{k}.stat_{n.strip("-")}', **value} for k in kinds]
    return {'type': 'count', 'value': {'min': len(least)}, 'filters': filters} if any_kind else {'type': 'and', 'filters': filters}, left


# searches

def _search(stats, kinds, **misc):
    """Only what can be bought at once: other sellers often do not answer."""
    misc = {k: {'option': 'true' if v else 'false'} for k, v in misc.items()}
    return {'status': {'option': 'securable'}, 'stats': [stats], 'filters': {'type_filters': {'filters': kinds}, 'misc_filters': {'filters': misc}}}


def _items(gear, rows, margin, any_kind, **misc):
    stats, left = _ask(gear, rows, margin, any_kind)
    return _search(stats, {'category': {'option': category(gear.base.page)}, 'rarity': {'option': 'nonunique'}}, **misc), left


def finished(gear, wants, any_kind=False):
    """(search, [Mod]): items of this kind that have all wanted modifiers, each at least with the lowest numbers of the least tier that will do.
    The modifiers are those that are not in the search, because the site cannot be asked for them: the player should know.
    Raises Cannot when no item can have all that is wanted.

    To the site a modifier that is fractured or came by Desecration is another one than the same by an orb.  Each is asked for as what was
    chosen, one by Desecration as desecrated and any other as by an orb or an essence.  An item that has it in another way is not found.
    any_kind: each of them will do, only that two modifiers with the same line have to be of one kind, as the site adds up no others.
    That makes a larger search, which the site may refuse to somebody who is not logged in there."""
    check(gear, 100, wants)
    rows = [(w.mod, [low for low, _ in next(t for t in w.mod.tiers if t.level == w.level).ranges]) for w in wants]
    return _items(gear, rows, 0, any_kind, corrupted=False, mirrored=False)


def base(gear, level):
    """The search for this base type, white, of at least this item level."""
    return {'type': gear.base.name, **_search({'type': 'and', 'filters': []}, {'rarity': {'option': 'normal'}, 'ilvl': {'min': level}}, corrupted=False)}


def _numbers(found, thai):
    """The numbers of a modifier that was read, in the order of its English text. None when they cannot be told, or when its tier cannot have them: then they were read wrong, or quality has raised them.
    The Thai text may have more of them ('เพิ่มเติม 1 ลูก') or another order: what each of them can be shows which is which."""
    tier = next(t for t in found.mod.tiers if t.level == found.level)
    there, values, out = list(ranges(thai and tier.thai or tier.text)), list(found.values), []
    if len(there) != len(values):
        return None
    for want in tier.ranges:
        if want not in there:
            return None
        out.append(values.pop(there.index(want)))
        there.remove(want)
    return out if all(low <= v <= high for v, (low, high) in zip(out, tier.ranges)) else None


def similar(gear, item, any_kind=False):
    """(search, [Mod]) like finished(), for items like one that was read: all its modifiers, with at least nine tenths of their numbers. What the player has changed on the page since then is not in it.
    Raises Cannot when there is no item, or gear is another base type than its own, because the player has chosen that later."""
    if not item or item.base != gear.base.name:
        raise Cannot(NO_ITEM)
    misc = {'corrupted': item.state == 'corrupted', **({} if item.state == 'mirrored' else {'mirrored': False})}
    return _items(gear, [(f.mod, _numbers(f, item.thai)) for f in item.mods], MARGIN, any_kind, **misc)
