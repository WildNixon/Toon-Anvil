"""A book that has every trap on purpose. All of it is invented for these tests.

Each thing in it went wrong with a real book once: classes in the plural, a spell
for one subclass, one for nobody, a class with its own slot table and no main
ability, a use that comes back "once a long rest", a name the rules have too, and a
title with "5th" in it. The rows are as the reader of PDFs writes them.
"""
from __future__ import annotations

NAME = "Kettle Almanac"


def spell(name, classes, text, page, level=1, **more):
    record = {"id": name.lower().replace(" ", "-"), "name": name, "level": level, "school": "Evocation", "classes": classes, "castingTime": "1 action", "range": "60 feet",
              "components": "V, S", "duration": "Instantaneous", "concentration": False, "ritual": False, "text": text, **more}
    return {"title": name, "page": page, "chars": len(text), "text": f"{name}\n{text}", "record": record, "missing": [] if classes else ["classes"]}


BURN = "One creature you can see makes a Dexterity saving throw. It takes 3d6 Fire damage on a failed save, or half as much damage on a successful one."

SPELLS = [
    spell("Steam Lash", ["Wizards", "Druids"], BURN, 11),                                                      # the plural
    spell("Lid Rattle", ["the Sorcerers", "Copper Circle"], BURN, 12),                                         # one that is a class, one that is not
    spell("Kettle Song", ["Copper Circle"], BURN, 13),                                                         # for one subclass
    spell("Warm Hands", [], "Your hands stay warm until you sleep.", 14),                                      # for nobody, and nothing to roll
    spell("Spout Riddle", ["Bard"], "Roll 2d4 and ask the spout that many riddles. It answers each one once.", 15),     # dice that are no damage
]
CLASSES = [{"title": "Kettler", "page": 20, "chars": 300, "text":
            "Kettler\nHit Die: d8 per Kettler level\nSaving Throws: Constitution and Wisdom\n"
            "Kettler Spell Slots\nLevel 1st 2nd\n1 2 -\n2 3 -\n3 3 1\nLevel 1: First Boil\nYou can pour a cup that restores 1d6 Hit Points. Once you do, you can't do so again until you finish a Long Rest."}]
FEATS = [{"title": "Alert", "page": 30, "chars": 30, "text": "You are never asleep."},                                                                    # the rules have it
         {"title": "Steeped at 5th", "page": 31, "chars": 80, "text": "Once a long rest, you can drink your tea and gain a +1 bonus to initiative rolls."}]
OTHER = {"class": CLASSES, "feat": FEATS, "spell": SPELLS}
