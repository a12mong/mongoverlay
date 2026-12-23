"""Which modifiers buyers look for, and what kind of build a modifier is good for.

The game does not tell what sells.  The table below is an opinion of players, written down by hand: it is no sales data and no
price.  It helps to choose what to search for or what to craft; what an item costs only the market can tell.  The table and
the way an item is judged with it come from Affixsmith (MIT, see THIRD_PARTY.md).  Where a comment says 'ours' or 'theirs', it
is not as it was there.
"""
import itertools
import math
import re
from typing import NamedTuple

from .mods import MORE, weight
from .odds import SIDES, Want

# what a build lives on. 'hit' is only for modifiers, and ours: good for all who hit enemies themselves, and of no use to minions
THEMES = {'any': 'ทั่วไป', 'phys': 'กายภาพ', 'ele': 'ธาตุ', 'attack': 'โจมตี', 'spell': 'เวท', 'minion': 'มิเนียน', 'hit': 'โจมตีหรือเวท'}
# the class of an item in the game, by its page on poe2db.tw without the attributes it asks for: 'Gloves_str_dex' is a kind of 'Gloves'
CLASSES = {'Rings': 'Ring', 'Amulets': 'Amulet', 'Belts': 'Belt', 'Body_Armours': 'Body Armour', 'Helmets': 'Helmet', 'Gloves': 'Gloves', 'Boots': 'Boots', 'Tower_Shields': 'TowerShield',
           'Targes': 'Targe', 'Bucklers': 'Buckler', 'Crest_Shields': 'CrestShield', 'Foci': 'Focus', 'Quivers': 'Quiver', 'Wands': 'Wand', 'Staves': 'Staff', 'Sceptres': 'Sceptre', 'Claws': 'Claw',
           'Daggers': 'Dagger', 'One_Hand_Swords': 'One Hand Sword', 'One_Hand_Axes': 'One Hand Axe', 'One_Hand_Maces': 'One Hand Mace', 'Spears': 'Spear', 'Flails': 'Flail', 'Bows': 'Bow',
           'Two_Hand_Swords': 'Two Hand Sword', 'Two_Hand_Axes': 'Two Hand Axe', 'Two_Hand_Maces': 'Two Hand Mace', 'Quarterstaves': 'Warstaff', 'Crossbows': 'Crossbow', 'Traps': 'TrapTool',
           'Talismans': 'Talisman', **dict.fromkeys(('Ruby', 'Emerald', 'Sapphire', 'Diamond'), 'Jewel')}
MARTIAL = ('Claw', 'Dagger', 'One Hand Sword', 'One Hand Axe', 'One Hand Mace', 'Spear', 'Flail', 'Bow', 'Two Hand Sword', 'Two Hand Axe', 'Two Hand Mace', 'Warstaff', 'Crossbow', 'TrapTool',
           'Talisman')
CASTER = 'Wand', 'Staff'
SPELL = *CASTER, 'Focus'
SHIELD = 'TowerShield', 'Targe', 'Buckler', 'CrestShield'
WORN = 'Body Armour', 'Helmet', 'Gloves', 'Boots', *SHIELD, 'Focus'
JEWELLERY = 'Ring', 'Amulet', 'Belt'
ALL = ()
# what a kind of item can be good for, the most usual first; what is missing here is for any build. The stones are all of the class 'Jewel', but each has modifiers of its own
BUILDS = {**dict.fromkeys(MARTIAL, ('phys', 'ele')), **dict.fromkeys(CASTER, ('spell',)), 'Sceptre': ('minion',), 'Focus': ('spell', 'minion'), 'Quiver': ('attack',), 'Helmet': ('any', 'minion'),
          'Ring': ('attack', 'spell'), 'Gloves': ('attack', 'spell'), 'Amulet': ('attack', 'spell', 'minion'), 'Jewel': ('attack', 'spell', 'minion'), 'Ruby': ('attack', 'minion'),
          'Emerald': ('attack',), 'Sapphire': ('spell', 'minion', 'attack')}


class Worth(NamedTuple):
    stars: int              # 3: much in demand, 2: good, 1: fills a place, 0: a wasted place
    theme: str              # one of THEMES
    why: str


class Rule(NamedTuple):
    kinds: tuple            # classes of items; ALL: any
    text: re.Pattern        # what is to be found in Mod.name()
    worth: Worth
    narrow: bool            # only some builds of its theme can use it
    best: int = 99          # only so many of its tiers are what buyers look for


def _rules(*rows):
    """Rows of (kinds, pattern, stars, theme, why, best); a * behind the theme stands for `narrow`."""
    return tuple(Rule(kinds, re.compile(text), Worth(stars, theme.rstrip('*'), why), '*' in theme, *best) for kinds, text, stars, theme, why, *best in rows)


LIFTS = 'ดัน mod ชนิดนั้นทุกบรรทัดของชิ้นนี้'          # for what makes other modifiers of the same item stronger
# the first rule that fits counts, so what is special stands before what is general. The prices named here are those of 22 December 2026
RULES = _rules(
    # a wasted place on anything
    (ALL, r'^#% reduced Attribute Requirements$', 0, 'any', 'ไม่มีใครจ่ายเพิ่มให้บรรทัดนี้'),
    (ALL, r'Light Radius', 0, 'any', 'รัศมีแสงไม่ทำให้ขายได้'),
    (ALL, r'^Gain # (?:Life|Mana) per enemy killed$', 0, 'any', 'ได้คืนน้อยมาก'),
    (ALL, r'^[^/]*Thorns', 0, 'any', 'แทบไม่มี build ไหนใช้ผิวหนาม'),
    (ALL, r'Mark of the Abyssal', 0, 'any', 'มีไว้ทำ Desecration ต่อเท่านั้น'),
    (ALL, r'missing Runic Ward$', 1, 'any', 'ทำงานเฉพาะตอนวอร์ดอักขระไม่เต็ม'),
    # weapons for attacks
    (MARTIAL, r'^#% increased Physical Damage$', 3, 'phys', 'หัวใจของดาเมจกายภาพ'),
    (MARTIAL, r'^Adds # to # Physical Damage$', 3, 'phys', 'ดาเมจกายภาพที่ถูกคูณด้วย mod %'),
    (MARTIAL, r'^#% increased Physical Damage / ', 2, 'phys', 'ดาเมจกายภาพเพิ่มอีกบรรทัด'),          # theirs: only with accuracy or attributes
    (MARTIAL, r'as Extra Physical Damage$', 3, 'phys', 'เพิ่มดาเมจรวมโดยตรง'),
    (MARTIAL, r'^Adds # to # (?:Fire|Cold|Lightning) Damage$', 3, 'ele', 'หัวใจของอาวุธธาตุ'),
    (MARTIAL, r'^Gain #% of Damage as Extra (?:Fire|Cold|Lightning) Damage$', 3, 'attack', 'เพิ่มดาเมจรวมโดยตรง'),         # theirs: ele; but it is a share of all damage, the physical one, too
    (MARTIAL, r'^#% increased Elemental Damage with Attacks$', 2, 'ele', 'ดันดาเมจของการโจมตีธาตุ'),
    (MARTIAL, r'^#% increased (?:Fire|Cold|Lightning) Damage / ', 2, 'ele*', 'ดันดาเมจ แต่แค่ธาตุเดียว'),        # ours
    (MARTIAL, r'Penetrate #% (?:Fire|Cold|Lightning) Resistance$', 2, 'ele', 'เจาะค่าต้านทานของศัตรู'),
    (MARTIAL, r'^#% increased Attack Speed$', 3, 'attack', 'ทุก build โจมตีอยากได้'),
    (MARTIAL, r'^#% increased Attack Speed', 2, 'attack', 'ความเร็วโจมตี แต่ส่วนหนึ่งขึ้นกับเงื่อนไขหรือ Companion'),
    (ALL, r'Level of all Trap Skills$', 2, 'attack*', 'เฉพาะ build กับดัก'),
    ((*MARTIAL, 'Quiver'), r'Level of all (?:Attack|Melee|Projectile) Skills$', 3, 'attack', 'เลเวลสกิล เป็น suffix ที่คนหามากที่สุด'),
    (MARTIAL, r'^#% increased Critical Hit Chance$|^\+#% to Critical Damage Bonus$', 3, 'attack', 'build สาย crit ขาดไม่ได้'),
    (MARTIAL, r'Accuracy Rating / #% increased Critical Hit Chance$', 2, 'attack', 'crit จากช่อง prefix'),
    (('Crossbow',), r'additional bolts?$', 3, 'attack', 'ยิงได้หลายนัดขึ้นก่อนต้องรีโหลด'),
    ((*MARTIAL, 'Quiver', 'Gloves'), r'additional Projectiles?(?: while moving)?$', 3, 'attack', 'ยิงเพิ่มหลายลูก ดาเมจทวีคูณ'),         # theirs: not on gloves
    (MARTIAL, r'Explicit Physical Modifier magnitudes$', 2, 'phys', LIFTS),         # ours, and the next three
    (MARTIAL, r'Explicit (?:Elemental Damage|Fire|Cold|Lightning) Modifier magnitudes$', 2, 'ele', LIFTS),
    (MARTIAL, r'Explicit (?:Speed|Critical) Modifier magnitudes$', 2, 'attack', LIFTS),
    (CASTER, r'Explicit (?:Speed|Critical) Modifier magnitudes$', 2, 'spell', LIFTS),
    (MARTIAL, r'Onslaught', 2, 'attack', 'ได้ทั้งความเร็วโจมตีและความเร็ววิ่ง'),
    (MARTIAL, r'^Leeches #% of Physical Damage as|^Grants # Life per Enemy Hit', 1, 'attack', 'สะดวกขึ้น แต่แทบไม่ดันราคา'),
    (ALL, r'(?:Aftershock|additional Fissure)$', 2, 'attack*', 'สกิลทุบหรือรอยแยกมีโอกาสเกิดซ้ำ'),          # ours
    (('Crossbow',), r'Grenade', 2, 'attack*', 'สำหรับ build ลูกระเบิด'),           # ours
    (('Bow', 'Jewel'), r'bonuses gained from Equipped Quiver$', 2, 'attack*', 'ดันทุก mod ของซองธนู'),          # ours
    ((*MARTIAL, 'Quiver', 'Gloves', 'Jewel'), r'Chain|when Forking$', 2, 'attack*', 'โพรเจกไทล์ไปโดนศัตรูได้อีก'),          # theirs: only on quivers
    ((*MARTIAL, 'Quiver'), r'^Projectiles deal #% increased', 2, 'attack*', 'เพิ่มดาเมจของโพรเจกไทล์'),        # theirs: only on quivers
    ((*MARTIAL, 'Quiver'), r'^Projectiles have #% increased Critical', 2, 'attack*', 'เพิ่ม crit ของโพรเจกไทล์'),        # theirs: only on quivers
    # weapons for spells
    (SPELL, r'^#% more Spell Damage$', 3, 'spell', 'หัวใจของดาเมจเวท'),
    (SPELL, r'^#% more Spell Damage / ', 2, 'spell', 'ดาเมจเวทเพิ่มอีกบรรทัด'),          # theirs: only with mana
    (SPELL, r'^#% more Spell Damage', 2, 'spell', 'ดาเมจเวท แต่มีเงื่อนไข'),          # ours
    (SPELL, r'Level of all Spell Skills', 3, 'spell', 'เลเวลสกิล เป็น mod ที่คนหามากที่สุด'),
    (SPELL, r'Level of all \w+ Spell Skills', 3, 'spell*', 'เลเวลสกิล คนหามากที่สุด แต่แค่ธาตุเดียว'),
    (SPELL, r'^#% increased Cast Speed$|/ #% increased Cast Speed$', 3, 'spell', 'ทุก build เวทอยากได้'),
    (CASTER, r'as Extra (?:Physical|Fire|Cold|Lightning|Chaos) Damage', 2, 'spell', 'เพิ่มดาเมจรวม'),          # theirs: not the physical one
    (SPELL, r'^#% increased Cast Speed', 2, 'spell', 'ความเร็วร่าย แต่มีเงื่อนไข'),
    (SPELL, r'^#% increased Critical (?:Hit Chance for Spells|Spell Damage Bonus)$', 3, 'spell', 'หัวใจของ build เวทสาย crit'),
    (SPELL, r'Spell Skills to fire # additional Projectiles', 3, 'spell', 'ยิงเพิ่มหลายลูก ดาเมจทวีคูณ'),
    (SPELL, r'Mana Regeneration Rate$|Mana Cost Efficiency$|^\+# to maximum Mana$', 1, 'spell', 'สะดวกขึ้น แต่แทบไม่ดันราคา'),
    # sceptres and minions
    (('Sceptre',), r'^#% increased Spirit$', 3, 'minion', 'ได้มิเนียนและออร่าเพิ่ม'),
    (('Sceptre',), r'^#% increased Spirit / ', 2, 'minion', 'Spirit เพิ่มอีกบรรทัด'),
    (('Sceptre', 'Focus', 'Helmet', 'Amulet'), r'Level of all Minion Skills$', 3, 'minion', 'mod ที่ build มิเนียนอยากได้ที่สุด'),
    (('Sceptre',), r'^Aura Skills have', 3, 'minion', 'ออร่าแรงขึ้น'),
    (('Amulet',), r'^Aura Skills have', 2, 'any*', 'สำหรับ build ออร่า'),         # ours
    (('Sceptre',), r'^Allies in your Presence (?:deal|have #% increased (?:(?:Attack|Cast) Speed|Critical))', 2, 'minion', 'มิเนียนทำดาเมจได้มากขึ้น'),
    (('Sceptre',), r'^Minions have #% increased maximum Life$|^Allies in your Presence', 1, 'minion', 'มิเนียนอึดขึ้น แต่แทบไม่ดันราคา'),
    (('Jewel',), r'^Minions (?:deal|have #% increased (?:Attack and Cast|Critical))', 3, 'minion', 'ดาเมจของมิเนียน'),
    (('Jewel',), r'^Minions have #% increased Area of Effect$', 2, 'minion', 'มิเนียนโจมตีกว้างขึ้น'),          # theirs: 3, but only 2 for the area of one's own skills
    (ALL, r'^[^/]*(?:Minion|Allies|Companion|Offering|Spectre)', 1, 'minion', 'ใช้แค่บาง build มิเนียน'),
    # good on more than one kind of item, for those who can use it
    (ALL, r'^#% increased (?:Magnitude of|(?:Ignite|Impale|Withered|Curse) Magnitudes?$|Exposure Effect$|Decay inflicted$)|^Damaging Ailments deal damage', 2, 'hit*',
     'สำหรับ build ที่ติดสถานะใส่ศัตรู'),          # theirs: only 'Magnitude of', on jewels
    (ALL, r'^\+# to Maximum Rage$|^Gain # Rage on Melee Hit$', 2, 'attack*', 'สำหรับ build ที่ใช้ Rage'),         # ours
    (ALL, r'^#% increased Skill Speed', 2, 'hit', 'เร็วขึ้นทั้งโจมตีและเวท'),         # theirs: only on rings
    (ALL, r'^#% increased Cooldown Recovery Rate$', 2, 'any', 'ใช้สกิลที่มีคูลดาวน์ได้ถี่ขึ้น'),         # theirs: only on jewels
    (ALL, r'^#% increased Area of Effect for Attacks$', 2, 'attack', 'สกิลโจมตีกว้างขึ้น'),           # ours
    (ALL, r'^Spell Skills have #% increased Area of Effect$', 2, 'spell', 'สกิลเวทกว้างขึ้น'),        # ours
    (ALL, r'^#% increased (?:Strength|Dexterity|Intelligence)', 2, 'any*', 'สำหรับ build ที่สะสม attribute'),        # ours
    # quivers, gloves and boots
    (('Quiver',), r'^#% increased (?:Damage with Bow Skills|Attack Speed|Critical (?:Hit Chance|Damage Bonus) for)', 3, 'attack', 'ทุก build ธนูอยากได้'),
    (('Quiver', 'Gloves'), r'^Adds # to # ', 2, 'attack', 'เพิ่มดาเมจของการโจมตี'),
    (('Gloves',), r'^#% increased Attack Speed$|Level of all (?:Melee|Projectile) Skills$', 3, 'attack', 'คนหามากที่สุดบนถุงมือสายโจมตี'),         # theirs: not the projectiles, which a rune brings
    (('Gloves',), r'^#% increased Projectile Damage$', 2, 'attack*', 'เพิ่มดาเมจของโพรเจกไทล์'),        # ours
    (('Gloves',), r'^#% increased Critical Damage Bonus$', 3, 'hit', 'crit แรงขึ้น หายากบนถุงมือ'),
    (('Gloves',), r'^#% increased Critical Hit Chance$', 2, 'hit', 'เพิ่มโอกาส crit'),
    (('Gloves',), r'^#% increased Cast Speed', 2, 'spell', 'สำหรับถุงมือสายเวท'),
    (('Gloves', 'Jewel'), r'^Damage Penetrates', 2, 'hit*', 'เจาะค่าต้านทานของศัตรู'),        # theirs: only on jewels, and only for spells
    (('Gloves', 'Boots'), r'effect of Socketed Augment Items$', 3, 'any', 'ดันผลของรูนหรือ soul core ที่ใส่ไว้'),        # ours: the Essence of Horror gives nothing else, and costs 175 ex
    (('Boots',), r'^#% increased Movement Speed(?: / |$)', 3, 'any', 'รองเท้าต้องมี คนหา 30% ขึ้นไป', 2),            # theirs: 25% will do, too
    # rings, amulets and belts
    (('Ring',), r'^Adds # to # .*Attacks$', 3, 'attack', 'หัวใจของแหวนสายโจมตี'),
    (('Ring',), r'with Spells$|^Spells Gain', 3, 'spell', 'ดาเมจเพิ่มสำหรับเวท'),
    (('Ring', 'Amulet'), r'^#% increased Cast Speed$', 3, 'spell', 'คนหามากบนแหวนและสร้อยสายเวท'),
    (('Ring',), r'^#% increased Attack Speed$', 2, 'attack', 'ความเร็วโจมตี หายากบนแหวน'),
    (('Ring', 'Jewel'), r'^#% increased (?:Fire|Cold|Lightning|Chaos) Damage$', 2, 'hit*', 'สำหรับ build ที่ใช้ธาตุเดียว'),       # theirs: only on rings, and only for spells
    (('Ring', 'Amulet'), r'maximum Mana$', 2, 'spell', 'มานาสำหรับ build เวท'),
    (('Amulet',), r'Level of all Skills$|Quality of all Skills$', 3, 'any', 'ใช้ได้กับทุก build'),
    (('Amulet',), r'Level of all Spell Skills$', 3, 'spell', 'คนหามากที่สุดบนสร้อยสายเวท'),
    (('Amulet',), r'Level of all (?:Melee|Projectile) Skills$', 3, 'attack', 'คนหามากที่สุดบนสร้อยสายโจมตี'),
    (('Amulet',), r'^#% increased Spell Damage$', 2, 'spell', 'ดาเมจเวท'),
    (('Amulet', 'Helmet'), r'^#% increased Critical (?:Hit Chance|Damage Bonus)$', 2, 'hit', 'สำหรับ build สาย crit'),
    (('Amulet',), r'^#% increased Global Armour', 2, 'any', 'เพิ่มพลังป้องกันเป็น %'),
    (JEWELLERY, r'^(?:\+# to|#% increased) (?:Armour|Evasion Rating|Deflection Rating|maximum (?:Energy Shield|Runic Ward))$|from Equipped Body Armour$', 2, 'any*',
     'พลังป้องกัน สำหรับ build ที่ใช้ค่านั้น'),        # theirs: only the Energy Shield in percent
    ((*JEWELLERY, *SHIELD), r'^\+#% to all Elemental Resistances$', 3, 'any', 'ต้านทานสามธาตุในบรรทัดเดียว'),         # theirs: not on shields
    (JEWELLERY, r'Explicit Resistance Modifier magnitudes$', 2, 'any', 'ดันค่าต้านทานทุกบรรทัดของชิ้นนี้'),       # ours
    (JEWELLERY, r'to Maximum Quality$', 2, 'any', 'ใส่ catalyst ได้มากกว่าปกติ'),         # ours: the Essence of the Breach gives nothing else, and costs 54 ex
    (('Belt',), r'^Flasks gain # charges per Second$', 2, 'any', 'ขวดยาเติมเองแม้ตอนสู้บอส'),         # ours
    # defences
    (ALL, r'^(?:\+# to|#% increased) Spirit$', 3, 'any', 'ทุก build อยากได้ Spirit และหายาก'),           # theirs: not in percent
    (('Body Armour', 'Helmet', 'Amulet', 'Sceptre'), r'Reservation Efficiency of Skills', 3, 'any', 'ใช้ออร่าและมิเนียนได้มากขึ้น'),
    (ALL, r'Reservation Efficiency of Skills', 2, 'any', 'ใช้ออร่าและมิเนียนได้มากขึ้น'),
    (('Body Armour',), r'Deflection|Damage from Deflected', 3, 'any', 'mod ที่ build Evasion อยากได้ที่สุด'),
    (WORN, r'Deflection', 2, 'any', 'สำหรับ build Evasion'),
    (('Body Armour',), r'of Armour also applies to', 3, 'any', 'mod ที่ build Armour อยากได้ที่สุด'),           # ours: it is for armour what Deflection is for evasion
    (WORN, r'of Armour also applies to', 2, 'any', 'สำหรับ build Armour'),         # ours
    (SHIELD, r'Block chance|all (?:maximum|Maximum Elemental) Resistances', 3, 'any', 'mod ที่คนหามากที่สุดบนโล่'),
    (('TowerShield',), r'^#% additional Physical Damage Reduction$', 2, 'any', 'กันดาเมจกายภาพเพิ่มโดยตรง'),         # ours
    (ALL, r'to Maximum (?:Fire|Cold|Lightning|Chaos) Resistance$', 3, 'any', 'ดันเพดานค่าต้านทาน'),
    (('Body Armour', 'Amulet'), r'^#% increased maximum Life$', 2, 'any', 'เพิ่มเลือดเป็น %'),         # theirs: 3 on armour; but the Perfect Essence for it is among the cheapest, 1.3 ex
    (ALL, r'to (?:Fire|Cold|Lightning) and Chaos Resistances$', 3, 'any', 'ต้านทานสองอย่างในบรรทัดเดียว'),
    (('Body Armour',), r'^#% increased (?:Armour|Evasion|Energy Shield)(?!.*(?:/|Recharge))', 3, 'any', 'เกราะตัวขายได้เพราะค่านี้'),          # theirs: 2, as on anything that is worn
    (WORN, r'Energy Shield', 2, 'any', 'พลังป้องกันของ build Energy Shield'),
    (WORN, r'^#% increased (?:Armour(?! Break)|Evasion)|to (?:Armour|Evasion Rating)(?: / |$)', 2, 'any', 'พลังป้องกันพื้นฐาน'),
    (ALL, r'^\+# to maximum Life', 2, 'any', 'ทุก build อยากได้'),
    (ALL, r'^#% increased Rarity of Items found$', 3, 'any', 'ใคร ๆ ก็หาไว้ฟาร์มของ'),          # theirs: 2; but the Greater Essence for it costs 43 ex, for anything else 8 at most
    # jewels
    (('Jewel',), r'^#% increased Critical (?:Damage Bonus|Hit Chance)', 3, 'hit', 'คนหามากที่สุดอย่างหนึ่งบน jewel'),
    (('Jewel',), r'^#% increased Attack Speed(?: with|$)', 3, 'attack', 'ความเร็วโจมตี คนหามากบน jewel'),
    (('Jewel',), r'^#% increased Cast Speed$', 3, 'spell', 'ความเร็วร่าย คนหามากบน jewel'),
    (('Jewel',), r'^#% increased (?:maximum Energy Shield|Movement Speed)$', 3, 'any', 'คนหามากบน jewel'),
    (('Jewel',), r'^#% faster start of Energy Shield Recharge$', 2, 'any*', 'สำหรับ build Energy Shield'),       # ours
    (('Jewel',), r'^#% increased Spell Damage$', 2, 'spell', 'เพิ่มดาเมจเวท'),
    (('Jewel',), r'^#% increased Attack Damage$', 2, 'attack', 'เพิ่มดาเมจโจมตี'),
    (('Jewel',), r'^#% increased (?:Projectile|Melee|Global Physical) Damage$|^#% increased Damage with (?!Hits)', 2, 'attack*', 'เพิ่มดาเมจ แต่แค่สกิล อาวุธ หรือดาเมจชนิดเดียว'),
    (('Jewel',), r'^#% increased (?:Totem|Trap|Hazard|Parry) Damage$|^(?:Herald Skills|Fragment Skills|Empowered Attacks|Triggered Spells) deal ', 2, 'hit*',
     'เพิ่มดาเมจ แต่แค่สกิลแบบเดียว'),        # ours
    (('Jewel',), r'^#% increased (?:Melee |Projectile )?Damage (?:if|while|against) ', 2, 'hit*', 'เพิ่มดาเมจ แต่มีเงื่อนไข'),           # ours
    (('Jewel',), r'^#% increased Elemental Damage$', 2, 'hit*', 'สำหรับ build ธาตุ'),           # theirs: only for spells
    (('Jewel',), r'^#% increased (?:Area of Effect$|Damage with Hits against Rare and Unique)', 2, 'hit', 'เข้ากับ build ส่วนใหญ่'),
    (('Jewel',), r'^#% increased Effect of (?:Prefixes|Suffixes)$', 2, 'any', 'ดันทุก mod ของอีกฝั่ง'),         # ours
    (('Jewel',), r'^\+# (?:Prefix|Suffix) Modifier allowed$', 2, 'any', 'แลกช่องนี้เป็นช่องของอีกฝั่งเพิ่ม 1 ช่อง'),        # ours
    (('Jewel',), r'^\+#% to .*Resistance', 1, 'any', 'บน jewel คนหาดาเมจมากกว่า'),
    # resistances, and what only fills a place
    (ALL, r'^\+#% to (?:Fire|Cold|Lightning|Chaos) Resistance$', 2, 'any', 'ทุก build ต้องเก็บค่าต้านทานให้เต็ม'),
    (ALL, r'^\+# to (?:Strength|Dexterity|Intelligence|all Attributes)', 1, 'any', 'ขายได้เฉพาะกับคนที่ขาดพอดี'),
    (ALL, r'Accuracy Rating$', 1, 'attack', 'แค่เติมช่องให้เต็ม'),
)
# without a rule it is only known whether a modifier is about attacks or spells
REST = _rules((ALL, r'Attack', 1, 'attack', 'ใช้แค่บาง build'), (ALL, r'Spell|Cast|Curse', 1, 'spell', 'ใช้แค่บาง build'), (ALL, r'', 1, 'any', 'ใช้แค่บาง build'))
# ours: a build has one of each of these, so two modifiers that only some builds can use, and that name different ones, are not wanted by the same build. What stands in one bracket goes together:
# poison lives on physical and on chaos damage
APART = ((re.compile(r'(Bows|Quiver)|(Crossbows)|(Daggers)|(Maces)|(Quarterstaves)|(Spears)|(Swords)'), 'ใช้กับอาวุธคนละชนิดกับ mod อื่นของชิ้นนี้'),
         (re.compile(r'(Fire|Ignite)|(Cold)|(Lightning)|(Physical|Chaos|Bleeding|Impale)'), 'เป็นดาเมจคนละชนิดกับ mod อื่นของชิ้นนี้'))
RADIUS = re.compile(r'(^| / )(?:Small|Notable) Passive Skills in Radius also grant ')         # a Time-Lost jewel gives to others what a common one gives to itself


def _plain(page):
    """'Body_Armours_str_dex' -> 'Body_Armours', 'Time-Lost_Ruby' -> 'Ruby'."""
    return re.sub(r'^Time-Lost_|(?:_(?:str|dex|int))+$', '', page)


def class_of(page):
    """The game's class of an item: 'Body Armour' for the page 'Body_Armours_str_dex'. A class stays what it is."""
    return CLASSES.get(_plain(page), page)


def builds(page):
    """What kinds of build an item of this page or class can be for: some of THEMES."""
    return BUILDS.get(_plain(page)) or BUILDS.get(class_of(page), ('any',))


def _find(rules, k, text):
    return next((r for r in rules if (not r.kinds or k in r.kinds) and r.text.search(text)), None)


def _rule(page, mod):
    """The Rule for a modifier, or for one line of it."""
    k, text = class_of(page), RADIUS.sub(r'\1', mod if isinstance(mod, str) else mod.name())
    found = _find(RULES, k, text)
    if not found:           # with more than one line it is worth what its best line is worth, but never the most: each line is weaker than it is alone
        best = max((_find(RULES + REST, k, line) for line in text.split(' / ')), key=lambda r: r.worth.stars)
        found = best._replace(worth=best.worth._replace(stars=min(2, best.worth.stars)))
    return found


def rate(page, mod):
    """Worth of a modifier, or of one line of its text, on items of this page or class."""
    return _rule(page, mod).worth


# an item that was read

class Judged(NamedTuple):
    """One modifier of an item."""
    found: object           # Found, see item.py
    worth: Worth
    tier: int               # its number, 1 for the best; one more than there are: it is weaker than all of them
    of: int                 # how many tiers there are
    says: str               # 'good': wanted, and one of the high tiers; 'low': wanted, but the tier is low; 'plain': anything else, or of no use to those who want the rest of the item
    why: str
    narrow: bool            # only some builds of its theme can use it


class Verdict(NamedTuple):
    theme: str              # the kind of build the item fits best; 'any' when nothing on it tells
    mods: tuple             # (Judged, ...) in the order of the item
    free: tuple             # how many prefixes and suffixes can still be added
    text: str               # all of it in one line; '' when there is nothing to say, because the item is not identified


def _fits(theme, want):
    """Is a modifier with this theme of use to that kind of build?"""
    return theme in ('any', want) or theme == 'hit' and want != 'minion' or theme == 'attack' and want in ('phys', 'ele')


def _high(tier, of, best=99):
    """Is it one of the tiers buyers look for: the first three or the better 45 percent, but (ours) never the last one of several?"""
    return tier <= best and (tier == 1 or tier < of and (tier <= 3 or tier <= .45 * of))


def _tier(gear, mod, level):
    """(number of a tier, how many there are). What no orb gives counts as the tier of the ordinary modifier that has the same numbers: of the one with the same text, or of that whose place an essence takes.
    What is weaker than all of them comes after the last."""
    own, normal = next(t for t in mod.tiers if t.level == level), [m for m in gear.mods if m.kind == 'normal' and m.affix == mod.affix]
    twins = [m.tiers for m in normal if m.text == mod.text] or [m.tiers for m in normal if mod.kind == 'essence' and m.groups == mod.groups and len(m.tiers[0].ranges) == len(own.ranges)]
    if not twins and mod.by.startswith('Lesser '):          # nothing here to compare it with, but on other items it is one of the lowest
        return 2, 1
    tiers = twins[0] if twins else mod.tiers
    return next((n for n, t in enumerate(tiers, 1) if all(low >= least for (low, _), (least, _) in zip(own.ranges, t.ranges))), len(tiers) + 1), len(tiers)


def _names(rule, mod):
    """Which of each APART a modifier is for: the number of a bracket, or 0 where it goes with all of them."""
    return tuple(m.lastindex if rule.narrow and (m := one.search(mod.name())) else 0 for one, _ in APART)


def judge(gear, found, rest=(), state=''):
    """Verdict on the modifiers of an item: (Found, ...). rest: the lines of it that nobody understood; state: 'corrupted' and the like. See Item in item.py."""
    page = gear.base.page
    rated = [(_rule(page, f.mod), *_tier(gear, f.mod, f.level)) for f in found]
    names, themes = [_names(r, f.mod) for f, (r, *_) in zip(found, rated)], builds(page)
    themes += tuple(dict.fromkeys(r.worth.theme for r, *_ in rated if not any(_fits(r.worth.theme, t) for t in themes)))           # ours: it may be for a build this kind of item is seldom for

    def clash(own, way):
        """Why a modifier does not go with this kind of build, when it is for another weapon or another kind of damage."""
        return next((why for (_, why), n, w in zip(APART, own, way[1:]) if n and n != w), '')

    def points(way):
        return sum({'good': 1.25 if r.worth.stars == 3 else 1, 'low': .3}[s] + .01 / n for s, (r, n, _) in zip(ways[way], rated) if s != 'plain')
    # every kind of build it could be for: a theme, and of each APART one that is named on it
    ways = {way: ['plain' if r.worth.stars < 2 or not _fits(r.worth.theme, way[0]) or clash(own, way) else 'good' if _high(n, of, r.best) else 'low' for (r, n, of), own in zip(rated, names)]
            for way in itertools.product(themes, *([*dict.fromkeys(filter(None, some))] or [0] for some in zip(*names)))}
    way = max(ways, key=points)
    says, theme = ways[way], way[0]
    whys = [_why(r.worth, n, of, s, clash(own, way)) for s, (r, n, of), own in zip(says, rated, names)]
    if len(themes) > 1 and all(ways[t, *way[1:]] == says for t in themes) or all(s == 'plain' or r.worth.theme in ('any', 'hit') for s, (r, *_) in zip(says, rated)):
        theme = 'any'
    more = MORE.findall('\n'.join(t.text for f in found for t in f.mod.tiers if t.level == f.level))           # on jewels a modifier may allow one more on the other side
    free = (0, 0) if state else tuple(max(0, room + sum(int(n) for n, s in more if s.lower() == side) - sum(f.mod.affix == side for f in found)) for side, room in zip(SIDES, gear.base.room))
    return Verdict(theme, tuple(Judged(f, r.worth, n, of, s, why, r.narrow) for f, s, (r, n, of), why in zip(found, says, rated, whys)), free, _text(says, found, free, rest, state))


def _why(worth, tier, of, says, clash):
    if says == 'low':
        return f'{worth.why} แต่ tier ต่ำไป (T{tier} จาก {of})' if tier <= of else f'{worth.why} แต่ค่าต่ำเกินไป'
    return (clash or f'build {THEMES[worth.theme]}อยากได้ แต่ไม่เข้ากับ mod อื่นของชิ้นนี้') if says == 'plain' and worth.stars > 1 else worth.why


def _text(says, found, free, rest, state):
    """'ดี 3 อย่าง tier ต่ำ 1 อย่าง ยังว่าง 1 prefix'."""
    parts = [f'{word} {says.count(s)} อย่าง' for s, word in (('good', 'ดี'), ('low', 'tier ต่ำ'), ('plain', 'ธรรมดา')) if s in says]
    if rest:                # any of these lines may be a modifier, too: how much room there is nobody knows
        return ' '.join([*parts, f'อ่านไม่ออก {len(rest)} บรรทัด'])
    if state:               # nothing can be added to it, or what is on it is hidden
        return ' '.join(parts) or ('' if state == 'unidentified' else 'ไม่มี mod')
    room = ' และ '.join(f'{n} {side}' for n, side in zip(free, SIDES) if n) if all(f.sure for f in found) else f'{sum(free)} ช่อง'         # what is not sure may be on the other side
    return ' '.join([*(parts or ['ยังไม่มี mod']), f'ยังว่าง {room}' if any(free) else 'ไม่มีที่ว่าง'])


DEFENCE = re.compile(r'^(?:\+# to (?:maximum )?|#% increased )(?:Armour|Evasion|Energy Shield)(?!.*Recharge)')


def pick(gear, found, most=4):
    """[Found]: the modifiers that matter when an item like this one is searched for or made, the best ones first: the good ones, and with weaker ones up to three.
    When nothing on it is wanted it is a single one: something with all of them would hardly be found."""
    armour = class_of(gear.base.page) in ('Body Armour', 'Focus', *SHIELD)          # these are bought for their defences; on anything else all other modifiers come first

    def points(j):
        return 0 if j.says == 'plain' else (2 if j.says == 'good' else 1) + .5 * (j.worth.stars == 3) + .3 / j.tier - .2 * (not armour and bool(DEFENCE.search(j.found.mod.name())))
    some = sorted(((points(j), j) for j in judge(gear, found).mods), key=lambda x: (-x[0], -x[1].worth.stars))
    many = min(most, max(3, sum(p >= 2 for p, _ in some)))
    return [j.found for p, j in some if p][:many] or [j.found for _, j in some[:1]]


# what to aim for

class Goal(NamedTuple):
    name: str
    about: str
    size: int               # how many modifiers, if there is room; one less where fewer than six fit, as on a jewel
    wanted: int             # so many of them are much in demand, if there are so many
    share: float            # this share of the tiers will do,
    last: int               # but none after this one
    far: float              # what the build lives on is no part of it when it is so many times rarer than the easiest one that is much in demand
    dear: bool              # never mind the cost: what is made for the build goes before what comes easily, and what is certain need not be cheap


GOALS = {'starter': Goal('เริ่มต้น', 'mod น้อยที่สุดที่ยังมีคนอยากได้ เลือกจากที่ออกง่ายก่อน', 3, 1, .5, 4, 5, False),
         'good': Goal('ดี', 'mod มากกว่าหรือ tier สูงกว่าแบบเริ่มต้น', 4, 2, .4, 3, math.inf, False),
         'top': Goal('สุดยอด', 'ทุก mod มีประโยชน์ แต่แพงมาก', 99, 99, .25, 2, math.inf, True)}
# what gives a modifier for certain and is cheap: these cost 1 to 10 ex, only three of the essences more. The others that give something wanted, such as the Essence of Horror and the Sovereign Alloy,
# cost 29 to 234 ex
CHEAP = 'Perfect Essence', 'Cyclonic Alloy', 'Expansive Alloy', 'Swift Alloy', 'Mystic Alloy', 'Prismatic Alloy', 'Adaptive Alloy', 'Protective Alloy'


class Way(NamedTuple):
    """A modifier that may be part of a goal."""
    want: Want
    rule: Rule
    common: bool            # it is not made for this very kind of build
    rare: float             # one over its weight, and four times that when only some of these builds can use it; 0: it comes for certain


def _ways(gear, theme, level, goal):
    """[Way], the easiest first: each modifier this kind of build wants, with the lowest tier that will do."""
    normal, out = [m for m in gear.mods if m.kind == 'normal'], []
    usual = {(m.affix, m.groups) for m in normal}
    given = [m for m in gear.mods if m.kind == 'perfect_essence' and (m.affix, m.groups) not in usual and (goal.dear or m.by.startswith(CHEAP))]
    for m in (*normal, *given):
        rule, tiers = _rule(gear.base.page, m), [t for t in m.tiers if t.level <= level]
        if m.affix and tiers and rule.worth.stars > 1 and _fits(rule.worth.theme, theme):
            n = min(goal.last, math.ceil(goal.share * len(tiers)))
            while n > 1 and not _high(len(m.tiers) - len(tiers) + n, len(m.tiers), rule.best):
                n -= 1
            often = sum(weight(m, t, 0) for t in tiers[:n]) if m.kind == 'normal' else math.inf
            out.append(Way(Want(m, tiers[n - 1].level), rule, rule.worth.theme != theme, (4 if rule.narrow else 1) / often))
    return sorted(out, key=lambda w: (w.rare, w.common, -w.rule.worth.stars))


def _goes(way, others):
    """Can it be on an item with these, and is there a build that wants all of them?
    What a Perfect Essence or an alloy gives is 'crafted', and an item is taken to have room for one of that: there is a rune for 'one additional'."""
    m = way.want.mod
    return not any(o.want.mod.text == m.text or set(o.want.mod.groups) & set(m.groups) or o.rule.narrow and way.rule.narrow or o.want.mod.kind == m.kind == 'perfect_essence' for o in others)


def suggest(gear, theme, level):
    """{name of a goal, see GOALS: (Want, ...)}: modifiers worth aiming for on this base type. theme: one of its builds(); level: the item level, 0 when it is not known.
    How easily a modifier comes is told by the weights, and by CHEAP: nothing here asks for a price. A goal that would be the same as an easier one is left out."""
    page, room, out = gear.base.page, dict(zip(SIDES, gear.base.room)), {}
    theme, whole = theme if theme in builds(page) else builds(page)[0], sum(room.values())
    for name, goal in GOALS.items():
        ways, taken = _ways(gear, theme, level or 100, goal), []
        size, wanted = goal.size - (whole < 6), [w for w in ways if w.rule.worth.stars == 3]
        own = sorted(wanted, key=lambda w: (w.common, theme == 'any' and not w.rule.kinds))         # what the build lives on, or what this kind of item is bought for
        easy = min((w.rare for w in wanted if w.rare), default=0)
        own = [w for w in own if theme == 'any' or w.rare / goal.far <= easy]         # nobody buys boots without speed, however rare it is
        for many, order in (1, own), (goal.wanted, own if goal.dear else wanted), (size, ways):         # one of these, then what else is much in demand, then what comes easily
            for w in order:
                side = w.want.mod.affix
                most = min(room[side], max((size + 1) // 2, size - whole + room[side]))         # half of them on a side come more easily than all, but some rings have room for one suffix only
                if len(taken) < many and sum(o.want.mod.affix == side for o in taken) < most and _goes(w, taken):
                    taken.append(w)
        wants = tuple(sorted((w.want for w in taken), key=lambda w: SIDES.index(w.mod.affix)))
        if wants and wants not in out.values():
            out[name] = wants
    return out
