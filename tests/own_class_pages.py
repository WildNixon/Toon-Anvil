"""Three invented classes as a page writes them, for test_own_class.py. Every name and number is made up."""
from __future__ import annotations


def _row(cells) -> str:
    return "| " + " | ".join(str(c) for c in cells) + " |"


def _at(steps, level):
    return next((value for start, value in reversed(steps) if level >= start), "-")


def level_table(features: dict[int, str], columns: list[tuple[str, list]]) -> str:
    head = ["Level", "Proficiency Bonus", "Features", *[name for name, _ in columns]]
    rows = [[level, f"+{2 + (level - 1) // 4}", features.get(level, "-"), *[_at(steps, level) for _, steps in columns]] for level in range(1, 21)]
    return "\n".join([_row(head), _row(["---"] * len(head)), *map(_row, rows)])


# Pays for its spells with a pool that a short rest fills, with a limit and a list to choose from.
TINKER = """# Tinker

You make small engines that whirr.

## Core Tinker Traits

| Trait | Value |
| --- | --- |
| Primary Ability | Intelligence |
| Hit Point Die | D6 per Tinker level |
| Saving Throw Proficiencies | Constitution and Intelligence |
| Skill Proficiencies | Choose 2: Arcana, History, Investigation, or Sleight of Hand |
| Weapon Proficiencies | Simple weapons |
| Armor Training | Light armor |
| Starting Equipment | Choose A or B: (A) Dagger, Leather Armor, and 10 GP; or (B) 50 GP |

## Tinker Features

""" + level_table({1: "Coils, Bright Work", 2: "Knacks", 3: "Tinker Subclass", 4: "Ability Score Improvement", 6: "Subclass feature", 7: "Warm Hands",
                   8: "Ability Score Improvement", 12: "Ability Score Improvement", 16: "Ability Score Improvement", 19: "Epic Boon", 20: "Great Engine"},
                  [("Coils", [(level, level) for level in range(1, 21)]), ("Coil Limit", [(1, 1), (3, 2), (5, 3), (9, 5)]),
                   ("Coil Die", [(1, "d4"), (5, "d6"), (11, "d8")]), ("Knacks Known", [(2, 2), (5, 3), (9, 4)])]) + """

### Level 1: Coils

You have a number of Coils equal to your Tinker level. You can spend no more at once than your Coil Limit. You regain all expended Coils when you finish a Short or Long Rest.

### Level 1: Bright Work

You can cast a spell you know by spending Coils equal to its level. Intelligence is your spellcasting ability. You always have the Shield spell prepared.

### Level 2: Knacks

You learn two knacks from the list below. Whenever you gain a Tinker level, you can replace one knack with another.

### Level 7: Warm Hands

You have resistance to cold damage.

### Level 20: Great Engine

Your engine never stops.

## Knacks

### Oiled Gears

Your speed increases by 10 feet.

### Hiss (2 coils)

*Prerequisite: Level 5*

A gust of steam pushes one creature back 10 feet.

### Second Glance

You can take this knack more than once. You look twice.

### Soft Landing

You take no damage from the first 20 feet of a fall.
"""

# A die that grows, and no magic.
STOKER = """# Stoker

You feed the fire under everybody.

## Class Features

**Hit Dice:** 1d12 per stoker level

**Primary Ability:** Strength

**Saving Throws:** Strength, Constitution

**Skills:** Choose two from Athletics, Intimidation, and Survival

**Armor:** Light armor, medium armor, shields

**Weapons:** Simple weapons, martial weapons

**Tools:** Smith's Tools

""" + level_table({1: "Embers", 3: "Stoker Subclass", 4: "Ability Score Improvement", 5: "Hot Breath", 8: "Ability Score Improvement", 12: "Ability Score Improvement",
                   16: "Ability Score Improvement", 19: "Epic Boon"},
                  [("Embers", [(1, 2), (6, 3), (14, 4)]), ("Ember Die", [(1, "d6"), (5, "d8"), (11, "d10"), (17, "d12")])]) + """

### Level 1: Embers

You have two Embers, and more at higher levels as the table shows. When you hit, you can expend one Ember and add its die to the damage. You regain all Embers when you finish a Long Rest.

### Level 5: Hot Breath

You have resistance to fire damage.
"""

# Slots up to level 5, and Intelligence instead of the ability of the class it casts as.
LAMPLIGHTER = """# Lamplighter

You keep the dark back.

## Class Features

**Hit Dice:** 1d8 per lamplighter level

**Primary Ability:** Intelligence

**Saving Throws:** Dexterity, Intelligence

**Skills:** Choose two from Arcana, Perception, and Stealth

**Armor:** Light armor

**Weapons:** Simple weapons

**Tools:** None

""" + level_table({1: "Lamp Oil", 2: "Spellcasting", 3: "Lamplighter Subclass", 4: "Ability Score Improvement", 8: "Ability Score Improvement", 12: "Ability Score Improvement",
                   16: "Ability Score Improvement", 19: "Epic Boon"},
                  [("1st", [(2, 2), (3, 3), (5, 4)]), ("2nd", [(5, 2), (7, 3)]), ("3rd", [(9, 2), (11, 3)]), ("4th", [(13, 1), (15, 2), (17, 3)]), ("5th", [(17, 1), (19, 2)])]) + """

### Level 1: Lamp Oil

You always carry a flask that is never empty.

### Level 2: Spellcasting

Intelligence is your spellcasting ability for your lamplighter spells. Your spell save DC equals 8 plus your proficiency bonus plus your Intelligence modifier.
"""

# Two words in its name, a caster by Wisdom, "Bonus" alone over the proficiency column, one use back on a short rest.
KELP = """# Kelp Wright

You build with what the tide leaves.

## Class Features

**Hit Dice:** 1d12 per kelp wright level

**Primary Ability:** Wisdom

**Saving Throws:** Wisdom, Charisma

**Skills:** Choose two from Nature, Survival, and Medicine

**Armor:** Light armor

**Weapons:** Simple weapons

**Tools:** Smith's Tools

""" + level_table({1: "Brine, Extra Attack", 2: "Fighting Style", 3: "Kelp Wright Subclass", 4: "Ability Score Improvement", 5: "Deep Rites", 8: "Ability Score Improvement",
                   12: "Ability Score Improvement", 16: "Ability Score Improvement", 19: "Epic Boon"},
                  [("Brine Points", [(1, 3), (5, 11), (9, 15)]), ("Brine Limit", [(1, 1), (5, 3)]), ("Foam Die", [(5, "d8"), (11, "d10")])]).replace("Proficiency Bonus", "Bonus") + """

### Level 1: Brine

You have a number of Brine Points as the table shows. You can spend them on spells of this class. Wisdom is your spellcasting ability for these spells. You regain one expended Brine Point when you finish a Short Rest, and you regain all expended Brine Points when you finish a Long Rest.

### Level 1: Extra Attack

You can attack twice, instead of once, whenever you take the Attack action on your turn.

### Level 2: Fighting Style

You choose a way to fight.

### Level 5: Deep Rites

The deep answers you.
"""
