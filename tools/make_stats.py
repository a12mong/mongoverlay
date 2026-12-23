"""Bring assets/stats.json up to date after a patch that adds modifiers: by which numbers the official trade site knows their lines. Run make_bases.py first.

    python tools/make_stats.py MODS BASES SITE [DESCRIPTIONS]

SITE is the list of the numbers the site has, src/data/trade-kinds.ts of Affixsmith, which has it from Exiled Exchange 2 (both MIT):
    https://github.com/ThirstyFishX/affixsmith
The others come from the public RePoE export of the game's data:
    https://repoe-fork.github.io/poe2/mods.min.json
    https://repoe-fork.github.io/poe2/base_items.min.json
    https://repoe-fork.github.io/poe2/stat_translations/stat_descriptions.min.json

A number is made of the names of all stats that share a line.  Which ones do is written in DESCRIPTIONS.  Without that file it
is found by trying: the stats of a modifier are given to its lines in every possible way, and the right one is where the site has
all the numbers.  It has some 2,300 of four billion, so none is hit by chance.
"""
import collections
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

from mongpoe2assist.craft.mods import pattern               # noqa: E402
from mongpoe2assist.craft.trade import KINDS, category, number, pick        # noqa: E402

ASSETS = ROOT / 'mongpoe2assist' / 'assets'
OUT = ASSETS / 'stats.json'
DOMAINS = 'item', 'misc', 'desecrated', 'conquerors'        # gear, jewels, what comes by Desecration, and by Bloodmarks
OTHERS = 'HandWraps', 'Map', 'ConquerorsBeltMageblood'      # a second set for gloves that comes up on none, those of Waystones, and one where the site wants to know which Legacy it is
# stats that share their line with another one, which no modifier has
PARTNERS = {a: (a, b) for a, b in (('local_physical_damage_+%', 'local_weapon_no_physical_damage'), ('base_number_of_crossbow_bolts', 'quality_display_base_number_of_crossbow_bolts_is_gem'))}
# the export leaves out how the lines of Time-Lost jewels begin; a stat more says which of the two it is
RADIUS = [(f'{size} Passive Skills in Radius also grant ', (f'local_jewel_mod_stats_added_to_{size.lower()}_passives',)) for size in ('Small', 'Notable')]
CHOICE = 'local_jewel_display_radius_change'                # its line has a word to choose instead of a number, and the site wants to know which: '3891355829|2'
LESS, AS_IT_IS = re.compile(r'\b(reduced|less|fewer|slower)\b', re.I), re.compile('(Flask|Charm) Charges used|Curse Activation', re.I)        # '20% reduced' is -20% to the site, except for these
PRICES = 'You take +#% of damage from Blocked Hits while Blocking',          # lines that are the price of a modifier, though nothing in them says 'reduced'
# what poe2db.tw writes otherwise than the game
POE2DB = {'Attacks Chain an additional time': 'Attacks Chain # additional times', 'Inherent Rage loss starts # seconds later': 'Inherent Rage loss starts # second later',
          'Bears the Mark of the Abyssal Lord': 'Mark of the Abyssal Lord'}


def read(path):
    return json.loads(pathlib.Path(path).read_text(encoding='utf-8'))


def on_site(text):
    """{number: its KINDS} from trade-kinds.ts: numbers to the base of 36, each followed by a digit, the sum of 1 explicit, 2 fractured and 4 desecrated."""
    return {int(w[:-1], 36): {kind for n, kind in enumerate(KINDS) if int(w[-1]) >> n & 1} for w in re.search(r"new Map\('([^']+)'", text)[1].split()}


def plain(text):
    """'+(5-8) to [Strength|Strength]' without the links, in the form craft/sources.py gives the texts of poe2db.tw."""
    text = re.sub(r'\[(?:[^\[\]|]*\|)?([^\[\]|]*)\]', r'\1', text).replace('\u2014', '-').replace('\u2013', '-')
    return '\n'.join(' '.join(line.split()) for line in text.split('\n')).strip()


def cuts(stats, n):
    """Every way to give each of n lines one or more stats that follow each other. A stat may be left over: some have no line."""
    if not n:
        yield ()
        return
    for a in range(len(stats) - n + 1):
        for b in range(a + 1, len(stats) - n + 2):
            for rest in cuts(stats[b:], n - 1):
                yield stats[a:b], *rest


def share(stats, n, site, groups, more=()):
    """[the names of the stats in each of n lines], or of one when all lines are parts of it; [] when the site has no numbers for them, or for more than one way."""
    for lines in dict.fromkeys((n, 1)):
        ways = collections.defaultdict(list)
        for cut in cuts(stats, lines):
            names = [(*groups.get(part[0], part), *more) for part in cut]
            if all({*part} <= {*some} and number(some) in site for part, some in zip(cut, names)):
                ways[sum(map(len, cut))].append(names)
        most = max(ways, default=0)
        if most and (lines == n or most == len(stats)):
            return ways[most][0] if len(ways[most]) == 1 else []
    return []


def modifiers(mods, site, groups):
    """(id, tags with their weights, text, [(names of the stats, number) of each line]); an empty list when the site has no numbers for it."""
    known = {kind: {n for n, kinds in site.items() if kind in kinds} for kind in KINDS}
    for i, m in mods.items():
        if m['domain'] not in DOMAINS or m['generation_type'] not in ('prefix', 'suffix', 'corrupted') or not m.get('text') or i.startswith(OTHERS):
            continue
        text, stats = plain(m['text']), {s['id']: s for s in m['stats'] if s['min'] or s['max']}          # a stat that is always 0 has no line
        lines = text.split('\n')
        what = (*stats,), len(lines), known['desecrated' if m['domain'] == 'desecrated' else 'explicit'], groups          # a number the site has only in another kind is not the right one
        time_lost = any(w['weight'] and w['tag'].endswith('radius_jewel') for w in m['spawn_weights'])
        ways = [(begin, names) for begin, more in RADIUS * time_lost if (names := share(*what, more))] or [('', share(*what))]
        begin, names = ways[0] if len(ways) == 1 else ('', ())          # it could be small ones as well as notable ones: no guess
        out = []
        for line, some in zip(lines, names):
            less = LESS.search(line) and not AS_IT_IS.search(line) and any(stats[s][end] < 0 for s in some if s in stats for end in ('min', 'max'))
            out.append((some, '-' * bool(less) + str(number(some)) + (f'|{stats[CHOICE]["max"]}' if CHOICE in some else '')))
        yield i, m['spawn_weights'], pattern('\n'.join(begin + line for line in lines)), out


def categories(bases):
    """{what the site calls a kind of item: {the tags of each of our base types of it}}."""
    pages, out = {name: b[0] for name, b in read(ASSETS / 'bases.json')['bases'].items()}, collections.defaultdict(set)
    for b in bases.values():
        if b['name'] in pages and b['release_state'] == 'released':
            out[category(pages[b['name']])].add(tuple(b['tags']))
    return out


def places(numbers, local):
    """{number: where it holds} for a line with more than one. numbers: {number: the categories it comes up in}; local: those whose stats work on the item itself.
    It is the part of the names of its categories that no other one has: 'weapon', 'armour.focus'. The one that is not local gets none: it holds everywhere else."""
    out = {}
    for n, own in numbers.items():
        begin, others = os.path.commonprefix([c.split('.') for c in own]), set().union(*(some for o, some in numbers.items() if o != n))
        if begin and not any(c.split('.')[:len(begin)] == begin for c in others):
            out[n] = '.'.join(begin)
    everywhere = numbers.keys() - local
    return {n: c for n, c in out.items() if everywhere != {n}}


def make(mods, bases, site, groups):
    """(the table as craft/trade.py wants it, {a line of our base types without a number: a modifier that has it})."""
    tags, lines, whole, missing, local = categories(bases), collections.defaultdict(lambda: collections.defaultdict(set)), collections.defaultdict(set), {}, set()
    for i, weights, text, found in modifiers(mods, site, groups):
        # a modifier comes up with the weight of the first of its tags that the item has
        on = {c for c, some in tags.items() if any(next((w['weight'] for w in weights if w['tag'] in own), 0) for own in some)}
        if not found and on:
            missing[text] = i
        if '\n' in text and found:
            whole[text].add(tuple(n for _, n in found))
        for line, (names, n) in zip(text.split('\n'), found if len(found) > text.count('\n') else ()):
            local |= {n.strip('-')} if any(s.startswith('local_') for s in names) else set()
            for said in {line, POE2DB.get(line, line)}:
                lines[said][n] |= on
    where = {n: c for some in lines.values() if len(some) > 1 for n, c in places({n.strip('-'): on for n, on in some.items()}, local).items()}
    table = {'lines': {k: sorted(v) for k, v in sorted(lines.items())}, 'where': dict(sorted(where.items()))}

    def right(text, found, c):
        """Do the lines alone lead to the numbers of this modifier on this kind of item?"""
        return all(pick(table, line, c) == n for line, n in zip(text.split('\n'), found))
    signed, special = {n for some in lines.values() for n in some}, {}
    for text, some in whole.items():
        # '... reduced Attack Speed' beside something good is the price for it when other modifiers give the same as something good: not to be asked for
        asked = {tuple('' if line in PRICES or n[0] == '-' and n[1:] in signed else n for line, n in zip(text.split('\n'), found)) for found in some}
        if len(asked) == 1 and (asked != some or not any(right(text, *some, c) for c in tags)):
            special[text] = [*asked.pop()]
    numbers = sorted({n.strip('-') for part in (lines, special) for some in part.values() for n in some if n}, key=lambda n: int(n.split('|')[0]))
    lacks = {kind: [n for n in numbers if kind not in site[int(n.split('|')[0])]] for kind in KINDS[1:]}
    return {**table, 'mods': dict(sorted(special.items())), 'lacks': lacks}, missing


if __name__ == '__main__':
    before = read(OUT)['lines'] if OUT.exists() else {}
    mods, bases, site, *more = sys.argv[1:]
    groups = {i: tuple(e['ids']) for e in read(more[0]) for i in e['ids']} if more else PARTNERS
    made, missing = make(read(mods), read(bases), on_site(pathlib.Path(site).read_text(encoding='utf-8')), groups)
    parts = [f'"{name}":{{\n' + ',\n'.join(json.dumps({k: v}, ensure_ascii=False, separators=(',', ':'))[1:-1] for k, v in part.items()) + '\n}' for name, part in made.items()]
    OUT.write_text('{' + ','.join(parts) + '}\n', encoding='utf-8', newline='\n')
    print(len(made['lines']), 'lines,', sum(len(v) > 1 for v in made['lines'].values()), 'with more than one number; new:', '; '.join(k for k in made['lines'] if k not in before)[:2000])
    print('no number for', '; '.join(f'{k} ({i})' for k, i in missing.items()) or 'none')
