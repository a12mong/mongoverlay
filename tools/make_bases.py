"""Bring assets/bases.json up to date after a patch that adds base types. Run make_names.py first: only items that are listed there are taken.

    python tools/make_bases.py BASES MODS_EN MODS_TH

All three come from the public RePoE export of the game's data:
    https://repoe-fork.github.io/poe2/base_items.min.json
    https://repoe-fork.github.io/poe2/mods.min.json
    https://repoe-fork.github.io/poe2/Thai/mods.min.json

For each base type: the page of poe2db.tw with its modifiers, the level it drops from, the tags that keep modifiers off it, and what it always has.
"""
import json
import pathlib
import re
import sys

ASSETS = pathlib.Path(__file__).parents[1] / 'mongpoe2assist' / 'assets'
OUT = ASSETS / 'bases.json'
PAGES = {'Ring': 'Rings', 'Amulet': 'Amulets', 'Belt': 'Belts', 'Quiver': 'Quivers', 'TowerShield': 'Tower_Shields', 'Buckler': 'Bucklers', 'Targe': 'Targes', 'CrestShield': 'Crest_Shields',
         'Focus': 'Foci', 'Claw': 'Claws', 'Dagger': 'Daggers', 'Wand': 'Wands', 'One Hand Sword': 'One_Hand_Swords', 'One Hand Axe': 'One_Hand_Axes', 'One Hand Mace': 'One_Hand_Maces',
         'Sceptre': 'Sceptres', 'Spear': 'Spears', 'Flail': 'Flails', 'Bow': 'Bows', 'Staff': 'Staves', 'Two Hand Sword': 'Two_Hand_Swords', 'Two Hand Axe': 'Two_Hand_Axes',
         'Two Hand Mace': 'Two_Hand_Maces', 'Warstaff': 'Quarterstaves', 'Crossbow': 'Crossbows', 'Talisman': 'Talismans'}
ARMOUR = {'Gloves': 'Gloves', 'Boots': 'Boots', 'Helmet': 'Helmets', 'Body Armour': 'Body_Armours'}      # these have a page for each mix of attributes


def read(path):
    return json.loads(pathlib.Path(path).read_text(encoding='utf-8'))


def page(base):
    kind = base['item_class']
    if kind in ARMOUR:
        mix = [t[:-7] for t in base['tags'] if t.endswith('_armour') and t != 'body_armour']
        return f'{ARMOUR[kind]}_{mix[0]}' if len(mix) == 1 else ''
    return base['name'].replace(' ', '_') if kind == 'Jewel' else PAGES.get(kind, '')


def plain(text):
    """'+(5-8) to [Strength|Strength]' without the links."""
    return re.sub(r'\[(?:[^\[\]|]*\|)?([^\[\]|]*)\]', r'\1', text or '').replace('\r', '').strip()


def make(names, bases, english, thai):
    out, implicits = {}, {}
    for b in bases.values():
        name = b['name']
        if name not in names or name in out or b['release_state'] != 'released' or not page(b):
            continue
        own = [i for i in b['implicits'] if plain(english.get(i, {}).get('text'))]
        implicits.update((i, [plain(english[i]['text']), plain(thai.get(i, {}).get('text'))]) for i in own)
        out[name] = [page(b), b['drop_level'], [t for t in b['tags'] if t.startswith('no_') or t.endswith('_implicit_skill')], own]
    return {'bases': dict(sorted(out.items())), 'implicits': dict(sorted(implicits.items()))}


if __name__ == '__main__':
    before = read(OUT)['bases'] if OUT.exists() else {}
    made = make(read(ASSETS / 'names.json'), *map(read, sys.argv[1:]))
    lines = [json.dumps({k: v}, ensure_ascii=False, separators=(',', ':'))[1:-1] for part in made.values() for k, v in part.items()]
    n = len(made['bases'])
    OUT.write_text('{"bases":{\n' + ',\n'.join(lines[:n]) + '\n},"implicits":{\n' + ',\n'.join(lines[n:]) + '\n}}\n', encoding='utf-8', newline='\n')
    print(n, 'base types,', len(made['implicits']), 'implicit modifiers; new:', ', '.join(b for b in made['bases'] if b not in before)[:2000])
