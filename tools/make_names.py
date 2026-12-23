"""Bring assets/names.json up to date after a patch that adds items.

    python tools/make_names.py BASES_EN BASES_TH UNIQUES PRICES

PRICES is a price list the program saved (data/prices/LEAGUE.json).  The other three come from the public RePoE export of the game's data:
    https://repoe-fork.github.io/poe2/base_items.min.json
    https://repoe-fork.github.io/poe2/Thai/base_items.min.json
    https://repoe-fork.github.io/poe2/uniques.min.json

New names are added and Thai forms corrected; nothing is removed.  The export also holds much of the first game and things
that never drop, so a new name is only taken when it has a price or belongs to a kind of item that is known almost fully.
"""
import collections
import json
import pathlib
import re
import sys

OUT = pathlib.Path(__file__).parents[1] / 'mongpoe2assist' / 'assets' / 'names.json'
KNOWN = .95             # share of a kind of item that must be in the table already


def read(path):
    return json.loads(pathlib.Path(path).read_text(encoding='utf-8'))


def plain(text):
    """Without the size marks some Thai names carry: <size:37>{name}."""
    return re.sub(r'<[^<>]*>\{([^{}]*)\}', r'\1', text or '').strip()


def pairs(names, bases_en, bases_th, uniques, prices):
    """(English, Thai or '') of everything that belongs into the table."""
    priced = {row[0] for rows in prices['rows'].values() for row in rows}
    kinds = collections.defaultdict(set)
    for v in bases_en.values():
        kinds[v['item_class']].add(plain(v['name']))
    good = {k for k, all_of_it in kinds.items() if len(all_of_it & names.keys()) >= KNOWN * len(all_of_it)}
    for i, v in bases_en.items():
        name = plain(v['name'])
        if (name in names or name in priced or v['item_class'] in good and v['release_state'] == 'released') and name and name[0] != '[':
            thai = plain(bases_th.get(i, {}).get('name'))
            yield name, thai if thai != name else ''
    for v in uniques.values():
        yield plain(v['name']), ''


if __name__ == '__main__':
    names = read(OUT) if OUT.exists() else {}
    before = dict(names)
    for name, thai in pairs(before, *map(read, sys.argv[1:])):
        names[name] = thai or names.get(name, '')
    OUT.write_text(json.dumps(dict(sorted(names.items())), ensure_ascii=False, indent=0, separators=(',', ':')), encoding='utf-8', newline='\n')
    print(len(names), 'names,', sum(map(bool, names.values())), 'with a Thai form')
    for n in sorted(names):
        if n not in before:
            print('new:', n, names[n])
        elif before[n] != names[n]:
            print('changed:', n, before[n], '->', names[n])
