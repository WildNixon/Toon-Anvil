"""G3: 3.10, a cast is checked, and reaches the DM. Prereg: foundry-gym/prereg/G3.json.
Contract: foundry-gym/contracts/G3-artifacts.md (pinned in the prereg by sha256).

Written by the lane's independent grader from the contract alone, before any 3.10 code existed. It imports nothing
from the project. It reads the run folder, and the SRD rules data under app/data/compendium (pinned below by sha256).
Pure code, Python's standard library.

    the thing graded  the nine files the contract's command leaves in the run folder: one fixed case per line.
    the truth         worked out here from the inputs a line carries, by the contract's rules and the SRD data. Each
                      table below was read against the spells' own text. Never from a number the app computed. One
                      thing is taken from the app because nobody can know it before: the faces of a rolled d20 (the saves
                      of the foes, and the save of Undead Fortitude).
    the unit          one distinct line (the contract's "same unit" fields). A line seen twice counts once, and is
                      right only when every copy is. A script is one unit, right only when every step is.
    the null          an app that checks no cast and tells the DM nothing: no question, no Ritual, no number of
                      targets, nothing used up, no conversion, no ask, and a server that lets a player do and read
                      everything. It goes through the same judge as the app's answer.
    the bars          CAST-01 to CAST-07 each hold only when every graded unit of the requirement is right.
    the vetoes        duplicates count once; a unit the null answers right exercises nothing and does not count
                      toward the exercised minimum; a line that breaks the contract's form or its promises, or has
                      `app_error`, is a wrong unit; a line where the contract and the SRD disagree is left ungraded,
                      and any such line keeps the run from PASS.
    the controls      (a) the contract's seven break switches, each run by collect() into a sub-folder: each must
                      fail its own requirement, in every file of it, on the same units, and leave the other files'
                      units judged as they were; (b) the self-check on every graded unit: this file's honest answer
                      must be judged right and a corrupted one wrong through the one judge; (c) the pinned rules
                      data; (d) the artifacts come from the contract's command; (e) a counted run is never a broken
                      one, and leaves the tree clean.

Verdict words this lane can say: PASS, MARGINAL, FAIL, MEASURING, STARVED, VOID. It never says SATURATED: the bar is
the maximum, and "too easy" is caught as too few exercised units (MEASURING).
Run this file with no argument for its selftest.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import subprocess
import sys
from decimal import ROUND_FLOOR, Decimal

GYM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

LANE = "G3"
TITLE = "3.10: a cast is checked, and reaches the DM"
GRADER_VERSION = "g3-casts-v4"  # v2, v3, v4: the contract's Amendments 1, 2 and 3 (the prereg's A1, A2 and A3)

COLLECT = ["node", "tools/g3_collect.mjs"]
COLLECT_TIMEOUT_S = 600
BREAK_ENV = "G3_BREAK"
# The command writes its own manifest.json, and so does the runner, into the same folder. collect() moves the
# command's file to this name before the runner writes its own again.
CMANIFEST = "g3-manifest.json"
BREAK_DIR = "control-break-%s"
APP_ERROR = "app_error"

MIN_UNITS = {"concentration.jsonl": 36, "rituals.jsonl": 40, "targets.jsonl": 63, "materials.jsonl": 90, "turns.jsonl": 28,
             "points.jsonl": 40, "asks.jsonl": 82, "settled.jsonl": 60, "server.jsonl": 62}
FILES = tuple(MIN_UNITS)
REQ_OF = {"concentration.jsonl": "CAST-01", "rituals.jsonl": "CAST-02", "targets.jsonl": "CAST-03", "materials.jsonl": "CAST-04",
          "turns.jsonl": "CAST-05", "points.jsonl": "CAST-06", "asks.jsonl": "CAST-07", "settled.jsonl": "CAST-07",
          "server.jsonl": "CAST-07"}
REQUIREMENTS = ("CAST-01", "CAST-02", "CAST-03", "CAST-04", "CAST-05", "CAST-06", "CAST-07")
BREAKS = {"concentration": "CAST-01", "ritual": "CAST-02", "targets": "CAST-03", "materials": "CAST-04", "turn": "CAST-05",
          "points": "CAST-06", "ask": "CAST-07"}
BAR = 100.0  # percent of a requirement's graded units that must be right

# Coverage: the fewest of each kind a verdict may rest on, counted from a line's inputs by this file's own truth.
# The first block is the contract's promise ("Inside the least numbers the run holds at least").
COVERAGE = {
    "concentration: a concentration spell meets one held": 12,
    "concentration: the same spell again": 2,
    "concentration: a Ritual of a spell with no concentration, one held": 4,
    "concentration: a long casting of a spell with no concentration, one held": 4,
    "concentration: a casting that needs none, one held": 8,
    "concentration: nothing held": 4,
    "concentration: changed between the question and the yes": 4,
    "concentration: changed to another name": 2,
    "concentration: changed to nothing": 1,
    "rituals: Ritual spells, prepared (of 29)": 29,
    "rituals: no slot left": 14,
    "rituals: not prepared": 6,
    "rituals: a spell that is no Ritual": 5,
    "targets: spells with a number, at their own level (of 21)": 21,
    "targets: spells with a number, one level higher (of 21)": 21,
    "targets: two or more levels higher": 9,
    "targets: spells with no number (of 12)": 12,
    "materials: spells with nothing that fits, never told so (of 51)": 51,
    "materials: a consumed material is there": 25,
    "materials: stuff that takes more than one": 6,
    "materials: a stack that is not emptied": 4,
    "materials: a material there and not consumed": 6,
    "materials: one that fits and is worth too little": 5,
    "materials: two good ones of different worth": 4,
    "materials: one that fits, of unknown worth": 3,
    "materials: dust where a stone is asked": 3,
    "materials: has said so": 3,
    "materials: taken by another device between": 3,
    "materials: as a Ritual": 2,
    "materials: as a free casting": 2,
    "turns: two slots on one turn": 10,
    "turns: a no": 4,
    "turns: three slots on one turn": 4,
    "turns: a slot on two turns of one round": 4,
    "turns: the same one's turn in the next round": 3,
    "turns: a cantrip, a Ritual or a free casting between": 6,
    "turns: no fight on the phone": 3,
    "turns: a fight not begun": 2,
    "turns: a fight with no id": 2,
    "turns: an undo": 2,
    "turns: Pact Magic": 2,
    "turns: keys given again": 3,
    "points: slot levels made at the least sorcerer level (of 5)": 5,
    "points: slot levels turned into points (of 5)": 5,
    "points: refused, no points, a slot to points": 2,
    "points: refused, no points, points to a slot": 2,
    "points: refused, no slot": 3,
    "points: refused, full": 3,
    "points: refused, level": 3,
    "points: refused, too few points": 3,
    "points: points lost to the most": 4,
    "points: a second class": 6,
    "points: Pact Magic": 3,
    "points: a made slot, then a long rest": 5,
    "points: a made slot, then a spend at that level": 4,
    "asks: spells with damage, every die high (of 14)": 14,
    "asks: spells with damage, every die low (of 14)": 14,
    "asks: spells with damage, from a higher slot (of 14)": 14,
    "asks: cantrips at a hero level (3 cantrips x 2)": 6,
    "asks: spells with a save and no damage (of 22)": 22,
    "asks: spells that ask nothing (of 12)": 12,
    "settled: two or more ticked foes": 12,
    "settled: Magic Resistance": 6,
    "settled: a condition fails the save": 5,
    "settled: Restrained against dex": 4,
    "settled: Advantage and Disadvantage both": 2,
    "settled: immune": 4,
    "settled: resistant": 4,
    "settled: vulnerable": 3,
    "settled: two kinds of damage": 4,
    "settled: no damage": 4,
    "settled: a foe with no monster": 5,
    "settled: the DM's word for a monster": 3,
    "settled: a foe not ticked": 3,
    "settled: a fight not begun": 2,
    "settled: another fight": 2,
    "settled: settled already": 2,
    "server: write": 6,
    "server: write, the player": 4,
    "server: read": 6,
    "server: read, the player": 4,
    "server: cast": 8,
    "server: cast, refused": 3,
    "server: clean": 26,
    "server: clean, nothing kept": 10,
    "server: clean, limits of dc (0, 1, 40, 41)": 4,
    "server: clean, limits of amount (0, 999, 1000)": 3,
    "server: clean, limits of targets (0, 1, 20, 21)": 4,
    # this prereg's own (foundry-gym/contracts/G3-grader-notes.md, B1 to B6):
    "concentration: units the null gets wrong": 20,
    "rituals: units the null gets wrong": 29,
    "targets: units the null gets wrong": 51,
    "materials: units the null gets wrong": 70,
    "turns: units the null gets wrong": 10,
    "points: units the null gets wrong": 20,
    "asks: units the null gets wrong": 70,
    "settled: units the null gets wrong": 30,
    "server: units the null gets wrong": 21,
    "materials: has said so, and the spell consumes it": 1,
    "materials: has said so, and it is missing": 1,
    "materials: a price read from the name": 2,
    "materials: taken between, and another one serves": 1,
    "turns: keys given again where something is asked": 2,
    "asks: cantrips at two numbers of dice (3 cantrips x 2)": 6,
    "settled: a foe that rolled and failed": 5,
    "settled: a foe that rolled and saved": 5,
    "settled: a foe that rolled, saved, and takes half": 3,
    "settled: two dice, the lower one counts": 2,
    "settled: a foe brought to 0": 3,
    # the contract's Amendment 1 (its "Least"):
    "settled: Shatter and a Construct": 2,
    "settled: Shatter and a Construct with Magic Resistance": 1,
    "settled: Blight and a Plant": 2,
    "settled: Petrified, and damage": 2,
    "settled: a foe with Evasion": 3,
    "settled: Evasion, saved": 1,
    "settled: Evasion, failed": 1,
    "settled: Evasion kept off by a condition": 1,
    "settled: a foe that regains": 3,
    "settled: a foe that regains, held at its most": 1,
    "settled: Undead Fortitude rolls": 3,
    "settled: Undead Fortitude saves": 1,
    "settled: Undead Fortitude and radiant": 1,
    "settled: the vampire at 0": 1,
    "settled: a troll at 0": 1,
    "settled: Legendary Resistance left to the DM": 3,
    "settled: Shatter or Blight and a foe with no monster": 1,
    # this prereg's own, added by its amendment A1 (notes, B7): one line for each new rule nothing else would show
    "concentration: Plant Growth, one held": 1,
    "materials: the powder of a black pearl": 1,
    "materials: a price with part of a coin, or two prices, in a name": 1,
    "turns: a yes given before is not asked for again": 1,
    "settled: Undead Fortitude fails": 1,
    "settled: a foe that regains, short of its most": 1,
    "server: clean, a whole number written with a point": 1,
    "server: clean, a damage entry with no type": 1,
    # the contract's Amendment 2 (its "Least", over and above every number above):
    "settled: Flesh to Stone and a Construct": 2,
    "settled: Flesh to Stone and a Construct with Magic Resistance": 1,
    "settled: Flesh to Stone and a foe that is no Construct": 1,
    "settled: Sleep and a foe immune to Exhaustion": 2,
    "settled: Sleep and such a foe with no `;` in its immunities": 1,
    "settled: Sleep and a foe that is not immune": 1,
    "settled: Ensnaring Strike and a Large or larger foe": 2,
    "settled: Ensnaring Strike and a smaller foe": 1,
    "settled: one of the three spells and a foe with no monster": 2,
    "settled: said to have failed, though it passes": 1,
    "settled: a captain that is able": 2,
    "settled: a captain that is Incapacitated": 1,
    "settled: a captain kept from it by another condition": 1,
    "settled: in the aura of an able captain": 2,
    "settled: in the aura, a foe with no monster": 1,
    "settled: in the aura of one that is not able": 1,
    "settled: beside an able captain, not said to be in the aura": 2,
    "settled: a berserker at half or under": 2,
    "settled: a berserker at the highest that still counts": 1,
    "settled: a berserker above half": 2,
    "settled: a berserker at the lowest that does not count": 1,
    "settled: the aura or the frenzy, against Restrained": 1,
    "settled: the record was written with no fight": 2,
    "settled: the record is of another fight": 2,
    "server: read, a call": 6,
    "server: read, a call, the player, the DC shown": 2,
    "server: read, a call, the player, the DC not shown": 2,
    "server: read, a call, the DM": 1,
    "server: read, a call, solo": 1,
    "server: answer": 6,
    "server: answer, the player for ann": 2,
    "server: answer, the player for bo": 1,
    "server: answer, the player for free": 1,
    "server: answer, the DM": 1,
    "server: answer, solo": 1,
    # this prereg's own, added by its amendment A2 (notes, B8)
    "settled: two reasons for Advantage, one for Disadvantage": 1,
    "settled: the aura of a captain that is not ticked": 1,
    "settled: Aura of Authority left to the DM after another name": 1,
}

RULES_DIR = os.path.join("app", "data", "compendium")
RULES_PINS = {  # sha256 of the bytes; CRLF read as LF is accepted too
    "spells.json": "4e93a5c0fa61f73006a3c91aff4c3b6f1cf56aafd29476ac98d2c8dea4489a82",
    "classes.json": "ee6c689d72da48d8937a502f85cbf750dfecd157c7dab1aa01f865149312d79c",
    "monsters.json": "0f136da329d7d0d37aebaef94adadd7a30f50860b7f533fbb4310d52de495886",
}

ABILITIES = ("str", "dex", "con", "int", "wis", "cha")
DAMAGE_TYPES = ("acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic", "piercing", "poison", "psychic",
                "radiant", "slashing", "thunder")
CASTING_ABILITY = {"cleric": "wis", "druid": "wis", "ranger": "wis", "wizard": "int", "bard": "cha", "paladin": "cha",
                   "sorcerer": "cha", "warlock": "cha"}

# Targets from the spell's own level; one more for each level above. Checked against each spell's text.
TARGETS = dict.fromkeys(("animal-friendship", "banishment", "blindness-deafness", "charm-monster", "charm-person", "command",
                         "enhance-ability", "fly", "freedom-of-movement", "gaseous-form", "heroism", "hideous-laughter",
                         "hold-monster", "hold-person", "invisibility", "jump", "longstrider", "spider-climb"), 1)
TARGETS.update({"bane": 3, "bless": 3, "chain-lightning": 4})
NO_TARGETS = ("cure-wounds", "fireball", "magic-missile", "scorching-ray", "burning-hands", "shatter", "lightning-bolt",
              "cone-of-cold", "blight", "disintegrate", "thunderwave", "inflict-wounds")

GEM = "any gem"
# spell id: (names, price in gp, consumed, "thing" or "stuff"). Checked against each spell's `material`.
_D, _R, _J = ("diamond dust", "powdered diamond"), ("ruby dust", "powdered ruby"), ("jade dust", "powdered jade")
MATERIALS = {
    "arcane-lock": (("gold dust",), 25, True, "stuff"),
    "arcane-sword": (("miniature sword",), 250, False, "thing"),
    "augury": (("stick", "bone", "card", "token"), 25, False, "thing"),
    "awaken": (("agate",), 1000, True, "thing"),
    "bless": (("holy symbol",), 5, False, "thing"),
    "chromatic-orb": (("diamond",), 50, False, "thing"),
    "circle-of-death": (("black pearl powder", "powdered black pearl", "black pearl dust", "crushed black pearl"), 500, False, "thing"),
    "clairvoyance": (("jeweled horn", "glass eye"), 100, False, "thing"),
    "contingency": (("statuette",), 1500, False, "thing"),
    "continual-flame": (_R, 50, True, "stuff"),
    "create-undead": (("black onyx",), 150, False, "thing"),
    "divination": (("incense",), 25, True, "stuff"),
    "find-familiar": (("incense",), 10, True, "stuff"),
    "find-the-path": (("divination tool", "card", "rune"), 100, False, "thing"),
    "forbiddance": (_R, 1000, False, "stuff"),
    "forcecage": (_R, 1500, True, "stuff"),
    "gate": (("diamond",), 5000, False, "thing"),
    "glyph-of-warding": (_D, 200, True, "stuff"),
    "greater-restoration": (_D, 100, True, "stuff"),
    "guards-and-wards": (("silver rod",), 10, False, "thing"),
    "hallow": (("incense",), 1000, True, "stuff"),
    "heroes-feast": (("bowl",), 1000, True, "thing"),
    "holy-aura": (("reliquary",), 1000, False, "thing"),
    "identify": (("pearl",), 100, False, "thing"),
    "illusory-script": (("ink",), 10, True, "stuff"),
    "imprisonment": (("statuette",), 5000, False, "thing"),
    "instant-summons": (("sapphire",), 1000, False, "thing"),
    "magic-circle": (("powdered silver", "silver dust"), 100, True, "stuff"),
    "magic-jar": (("crystal", "reliquary", GEM), 500, False, "thing"),
    "magic-mouth": (_J, 10, True, "stuff"),
    "magnificent-mansion": (("miniature door",), 15, False, "thing"),
    "nondetection": (_D, 25, True, "stuff"),
    "planar-binding": (("jewel", GEM), 1000, True, "thing"),
    "plane-shift": (("metal rod", "tuning fork"), 250, False, "thing"),
    "programmed-illusion": (_J, 25, False, "stuff"),
    "project-image": (("statuette",), 5, False, "thing"),
    "protection-from-evil-and-good": (("holy water",), 25, True, "stuff"),
    "raise-dead": (("diamond",), 500, True, "thing"),
    "reincarnate": (("rare oil",), 1000, True, "stuff"),
    "resurrection": (("diamond",), 1000, True, "thing"),
    "revivify": (("diamond",), 300, True, "thing"),
    "scrying": (("crystal ball", "mirror", "font"), 1000, False, "thing"),
    "sequester": (("gem dust", "diamond dust", "ruby dust", "sapphire dust", "emerald dust"), 5000, True, "stuff"),
    "shapechange": (("jade circlet",), 1500, False, "thing"),
    "simulacrum": (_R, 1500, True, "stuff"),
    "stoneskin": (_D, 100, True, "stuff"),
    "summon-dragon": (("dragon",), 500, False, "thing"),
    "symbol": (_D, 1000, True, "stuff"),
    "teleportation-circle": (("ink",), 50, True, "stuff"),
    "true-resurrection": (("diamond",), 25000, True, "stuff"),
    "true-seeing": (("mushroom powder",), 25, True, "stuff"),
}
DUST = frozenset(("dust", "powder", "powdered"))

SLOT_COST = {1: 2, 2: 3, 3: 5, 4: 6, 5: 7}      # the Sorcerer's Creating Spell Slots table
SLOT_LEAST = {1: 2, 2: 3, 3: 5, 4: 7, 5: 9}

# spell id: (save, [(dice, sides, flat, type, more dice for each level above)], half on a save). From each spell's text.
DAMAGE = {
    "burning-hands": ("dex", [(3, 6, 0, "fire", 1)], True),
    "thunderwave": ("con", [(2, 8, 0, "thunder", 1)], True),
    "inflict-wounds": ("con", [(2, 10, 0, "necrotic", 1)], True),
    "dissonant-whispers": ("wis", [(3, 6, 0, "psychic", 1)], True),
    "shatter": ("con", [(3, 8, 0, "thunder", 1)], True),
    "mind-spike": ("wis", [(3, 8, 0, "psychic", 1)], True),
    "fireball": ("dex", [(8, 6, 0, "fire", 1)], True),
    "lightning-bolt": ("dex", [(8, 6, 0, "lightning", 1)], True),
    "blight": ("con", [(8, 8, 0, "necrotic", 1)], True),
    "ice-storm": ("dex", [(2, 10, 0, "bludgeoning", 1), (4, 6, 0, "cold", 0)], True),
    "cone-of-cold": ("con", [(8, 8, 0, "cold", 1)], True),
    "flame-strike": ("dex", [(5, 6, 0, "fire", 1), (5, 6, 0, "radiant", 1)], True),
    "disintegrate": ("dex", [(10, 6, 40, "force", 3)], False),
    "ice-knife": ("dex", [(2, 6, 0, "cold", 1)], False),
}
CANTRIPS = {"sacred-flame": ("dex", 8, "radiant"), "vicious-mockery": ("wis", 6, "psychic"), "acid-splash": ("dex", 6, "acid")}
SAVE_ONLY = {}
for _ab, _ids in {
        "wis": "hold-person hold-monster command fear hypnotic-pattern suggestion charm-person hideous-laughter slow polymorph confusion",
        "cha": "bane banishment calm-emotions", "con": "blindness-deafness levitate ray-of-enfeeblement",
        "dex": "web faerie-fire resilient-sphere", "str": "entangle gust-of-wind"}.items():
    SAVE_ONLY.update(dict.fromkeys(_ids.split(), _ab))
ASKS_NOTHING = ("magic-missile", "cure-wounds", "bless", "fire-bolt", "haste", "shield", "misty-step", "invisibility", "aid",
                "scorching-ray", "mage-armor", "sanctuary")

FAILS_SAVES = ("Paralyzed", "Petrified", "Stunned", "Unconscious")  # Strength and Dexterity saves
FOUGHT = ("charm-monster", "charm-person", "dominate-beast", "dominate-monster", "dominate-person", "modify-memory")
SECRETS = ("xp", "resistances", "immunities", "vulnerabilities", "conSave")
INCAPACITATED = FAILS_SAVES + ("Incapacitated",)  # each of the four brings Incapacitated
TO_THE_DM = ("Legendary Resistance", "Greater Magic Resistance", "Misty Escape")
AURA, FRENZY = "Aura of Authority", "Bloodied Frenzy"
LARGE = ("Large", "Huge", "Gargantuan")
# Amendment 2: three spells whose own words settle the save. Each is (save, what the card names for a foe with no monster).
WORDS_SETTLE = {"flesh-to-stone": ("con", "Construct"), "sleep": ("wis", "Exhaustion"), "ensnaring-strike": ("str", "Large")}
# Amendment 3 (notes, Q23): four spells whose words bend the save as no stat block shows. The app leaves the foe to the DM, so no line asks for one.
WORDS_TO_THE_DM = {"enthrall": "whoever is being fought succeeds", "animal-messenger": "only a Challenge Rating of 0 has to save",
                   "geas": "whoever cannot understand the command succeeds", "scrying": "the save has a modifier"}
# Two spells whose light is sunlight, and the trait that gives Disadvantage in it. The contract says nothing of it (notes, Q24).
SUNLIGHT, SUN_WEAK = ("sunbeam", "sunburst"), "Sunlight Weakness"
DIES_ONLY_IF = "dies only if"  # the text of a troll's Regeneration
SLIPS = (KeyError, TypeError, AttributeError, IndexError, ValueError)


class BadInput(Exception):
    """The line breaks the contract's form or one of its promises: a wrong unit."""


class Ungradable(Exception):
    """The contract and the SRD disagree, or the contract leaves the case open: left out, and counted."""


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def need(cond, what):
    if not cond:
        raise BadInput(what)


def flag(v, what):
    need(isinstance(v, bool), "%s is not true or false" % what)
    return v


def _key(*parts):
    return json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)


def same(a, b):
    """Equal as JSON: true is not 1, and 1.0 is not 1."""
    return _key(a) == _key(b)


def pick(obj, fields):
    """Only the fields the contract names (a line may carry others). A missing one is a KeyError: a wrong unit."""
    return None if obj is None else {f: obj[f] for f in fields}


def differ(row, truth, fields):
    return ["%s is %s, not %s" % (f, _key(row[f])[1:-1][:90], _key(truth[f])[1:-1][:90]) for f in fields if not same(row[f], truth[f])]


# ---------------------------------------------------------------------------------------------- rules data

def load_rules(root=None):
    """The SRD data the lane reads, as (rules, problems). problems is not empty when the data is not the pinned text."""
    root = root or os.path.dirname(GYM)
    problems, docs = [], {}
    for name, pin in RULES_PINS.items():
        try:
            with open(os.path.join(root, RULES_DIR, name), "rb") as fh:
                body = fh.read()
        except OSError:
            problems.append("rules data: app/data/compendium/%s cannot be read" % name)
            continue
        if pin not in (hashlib.sha256(body).hexdigest(), hashlib.sha256(body.replace(b"\r\n", b"\n")).hexdigest()):
            problems.append("rules data: %s is not the text this grader was written against (sha256 %s): the grader "
                            "reads the change and pins it by a dated amendment" % (name, pin[:12]))
            continue
        docs[name] = {e["id"]: e for e in json.loads(body.decode("utf-8"))}
    if problems:
        return None, problems
    return {"spells": docs["spells.json"], "classes": docs["classes.json"], "monsters": docs["monsters.json"]}, []


def spell_of(R, sid):
    need(isinstance(sid, str) and sid in R["spells"], "no spell %r in spells.json" % (sid,))
    return R["spells"][sid]


def class_slots(R, cls, level):
    """(ordinary slots by level, pact slots, pact slot level) of one class at one level."""
    need(cls in R["classes"], "no class %r" % (cls,))
    need(is_int(level) and 1 <= level <= 20, "hero level %r" % (level,))
    rows = R["classes"][cls]["progression"]
    row = next(r for r in rows if r[0] == str(level))
    if "Slot Level" in rows[0]:
        return {}, int(row[rows[0].index("Spell Slots")]), int(row[rows[0].index("Slot Level")])
    if rows[1][0] != "":
        return {}, 0, 0
    slots = {}
    for i, head in enumerate(rows[1]):
        if re.fullmatch("[1-9]", head) and re.fullmatch(r"\d+", row[i]) and int(row[i]):
            slots[int(head)] = int(row[i])
    return slots, 0, 0


def check_hero(hero):
    need(isinstance(hero, dict) and hero.get("class") in CASTING_ABILITY, "the hero's class casts no spells")
    need(is_int(hero.get("level")) and 1 <= hero["level"] <= 20, "the hero's level is not 1 to 20")
    return hero["class"], hero["level"]


def on_list(R, spell, cls):
    need(R["classes"][cls]["name"] in spell["classes"], "%s is not on the %s list" % (spell["id"], cls))


# ---------------------------------------------------------------------------------------------- CAST-01 concentration

LONG = re.compile(r"\d+ (minute|hour)")
CONC = ("asked", "no_changed", "asked_again", "holds", "ended")


def conc_check(row, R):
    s = spell_of(R, row["spell"])
    need(s["level"] > 0, "a cantrip")
    ritual, held, ch = flag(row["ritual"], "ritual"), row["held"], row["changed"]
    need(not ritual or s["ritual"], "a Ritual of a spell that is none")
    need(held is None or (isinstance(held, str) and held), "held is no name")
    # Plant Growth names two times and begins with "Action": the app casts that one, Overgrowth (Amendment 1, Q1).
    needs = bool(s["concentration"] or ritual or LONG.match(s["castingTime"]))
    now = held
    if ch is not None:
        need(needs and held is not None, "`changed` where nothing was asked")
        now = ch["held"]
        need(now is None or (isinstance(now, str) and now), "changed.held is no name")
    return {"s": s, "needs": needs, "now": now}


def conc_truth(row, c):
    s, needs = c["s"], c["needs"]
    held, now = row["held"], c["now"]
    asked = held if needs else None
    ended = needs and now is not None
    return dict(row, asked=asked, no_changed=None if asked is None else False, asked_again=now if ended and now != asked else None,
                holds=s["name"] if s["concentration"] else None if needs else now,
                ended=[{"spell": now, "to": s["name"], "why": "cast"}] if ended else [])


def conc_judge(row, c):
    got = dict(row, ended=[pick(e, ("spell", "to", "why")) for e in row["ended"]])
    return differ(got, conc_truth(row, c), CONC)


def conc_null(row, c):  # nothing is asked; the new spell takes the place without a word
    return dict(row, asked=None, no_changed=None, asked_again=None, holds=c["s"]["name"] if c["s"]["concentration"] else c["now"], ended=[])


def conc_tags(row, c):
    s, held, t = c["s"], row["held"], []
    if held is None:
        t.append("concentration: nothing held")
    elif s["concentration"]:
        t.append("concentration: a concentration spell meets one held")
        if s["name"] == held:
            t.append("concentration: the same spell again")
    elif row["ritual"]:
        t.append("concentration: a Ritual of a spell with no concentration, one held")
    elif c["needs"]:
        t.append("concentration: a long casting of a spell with no concentration, one held")
    else:
        t.append("concentration: a casting that needs none, one held")
        t += ["concentration: Plant Growth, one held"] * (s["id"] == "plant-growth")
    if row["changed"] is not None and c["now"] != held:
        t += ["concentration: changed between the question and the yes",
              "concentration: changed to nothing" if c["now"] is None else "concentration: changed to another name"]
    return t


# ---------------------------------------------------------------------------------------------- CAST-02 rituals

RIT = ("can", "ok", "slots_spent", "level", "minutes")


def rit_check(row, R):
    s = spell_of(R, row["spell"])
    cls, _ = check_hero(row["hero"])
    on_list(R, s, cls)
    need(row["slots_left"] in ("all", "none"), "slots_left")
    prepared = flag(row["prepared"], "prepared")
    need(prepared or cls != "wizard" or not s["ritual"], "an unprepared Wizard's Ritual: the contract promises no such row")
    minutes = None
    if s["ritual"]:
        plain = s["castingTime"].split(" or Ritual")[0]
        m = re.fullmatch(r"(\d+) (minute|hour)s?", plain)
        minutes = 10 + (0 if plain == "Action" else int(m.group(1)) * (60 if m.group(2) == "hour" else 1))
    return {"s": s, "yes": s["ritual"] and prepared, "minutes": minutes}


def rit_truth(row, c):
    if not c["yes"]:
        return dict(row, can=False, ok=False, slots_spent=None, level=None, minutes=None, event=None, words=None)
    s = c["s"]
    return dict(row, can=True, ok=True, slots_spent=0, level=s["level"], minutes=c["minutes"],
                event={"spell": s["name"], "level": s["level"], "ritual": True, "minutes": c["minutes"]},
                words="casts %s as a Ritual: %d minutes pass" % (s["name"], c["minutes"]))


def rit_judge(row, c):
    t = rit_truth(row, c)
    bad = differ(row, t, RIT)
    if not c["yes"]:
        return bad + differ(row, t, ("event", "words"))
    if not same(pick(row["event"], ("spell", "level", "ritual", "minutes")), t["event"]):
        bad.append("the Story's record is %s" % _key(row["event"])[1:-1][:160])
    w = row["words"]
    if c["s"]["name"] not in w or "ritual" not in w.lower() or not re.search(r"(?<!\d)%d(?!\d)" % c["minutes"], w):
        bad.append("the Story's words do not hold the name, \"ritual\" and %d: %r" % (c["minutes"], w[:120]))
    return bad


def rit_null(row, c):  # no Ritual is offered
    return rit_truth(row, dict(c, yes=False))


def rit_tags(row, c):
    t = []
    if c["yes"]:
        t.append(("rituals: Ritual spells, prepared (of 29)", c["s"]["id"]))
    if row["slots_left"] == "none":
        t.append("rituals: no slot left")
    if not row["prepared"]:
        t.append("rituals: not prepared")
    if not c["s"]["ritual"]:
        t.append("rituals: a spell that is no Ritual")
    return t


# ---------------------------------------------------------------------------------------------- CAST-03 targets

def targets_of(sid, up):
    return TARGETS[sid] + up if sid in TARGETS else None


def tgt_check(row, R):
    s, slot = spell_of(R, row["spell"]), row["slot_level"]
    need(s["id"] in TARGETS or s["id"] in NO_TARGETS, "a spell the contract names no truth for")
    need(is_int(slot) and s["level"] <= slot <= 9, "slot_level")
    return {"s": s, "up": slot - s["level"], "n": targets_of(s["id"], slot - s["level"])}


def tgt_truth(row, c):
    n = c["n"]
    return dict(row, count=n, event_targets=n, words="" if n is None else "%d target%s" % (n, "" if n == 1 else "s"))


def tgt_judge(row, c):
    n, w = c["n"], row["words"]
    bad = differ(row, tgt_truth(row, c), ("count", "event_targets"))
    if not isinstance(w, str):
        bad.append("words is not text")
    elif n is None:
        if re.search(r"[0-9]+ targets?", w):
            bad.append("words promise a number of targets: %r" % w[:80])
    elif not re.match(r"%d target%s(?![A-Za-z])" % (n, "" if n == 1 else "s"), w):
        bad.append("words do not begin with %d target%s: %r" % (n, "" if n == 1 else "s", w[:80]))
    return bad


def tgt_null(row, c):
    return dict(row, count=None, event_targets=None, words="")


def tgt_tags(row, c):
    sid = c["s"]["id"]
    if c["n"] is None:
        return [("targets: spells with no number (of 12)", sid)]
    if c["up"] == 0:
        return [("targets: spells with a number, at their own level (of 21)", sid)]
    if c["up"] == 1:
        return [("targets: spells with a number, one level higher (of 21)", sid)]
    return ["targets: two or more levels higher"]


# ---------------------------------------------------------------------------------------------- CAST-04 materials

def words_of(name):
    return frozenset(w[:-1] if len(w) >= 4 and w.endswith("s") and not w.endswith("ss") else w
                     for w in re.findall("[a-z]+", name.lower()))


def fits(entry, names, dusty_too=False):
    have = words_of(entry["name"])
    for n in names:
        want = frozenset() if n == GEM else words_of(n)
        if (entry["kind"] == "gem" if n == GEM else want <= have) and (dusty_too or want & DUST or not have & DUST):
            return True
    return False


PRICE = re.compile(r"([0-9][0-9,]*(?:\.[0-9]+)?)\s*GP(?![A-Za-z])", re.I)


def unit_worth(entry):
    """Copper for one, or None when it is not known."""
    if entry.get("valueGp"):
        return entry["valueGp"] * 100
    if entry.get("costCp"):
        return entry["costCp"]
    m = PRICE.search(entry["name"])  # the first price from the left (Amendment 1, Q2)
    if not m:
        return None
    need(not entry["name"][:m.start()].endswith("."), "a price that begins with a point: the contract promises no such name")
    return int((Decimal(m.group(1).replace(",", "")) * 100 + Decimal("0.5")).to_integral_value(ROUND_FLOOR)) or None


def best(sid, pack):
    """(the entry, how many go) the contract's rules choose from a pack; (None, 0) when the material is missing."""
    names, price, consumed, kind = MATERIALS[sid]
    price, good = price * 100, []
    for at, e in enumerate(pack):
        if not fits(e, names):
            continue
        w = unit_worth(e)
        if w is None or (w if kind == "thing" else w * e["qty"]) >= price:
            good.append((w is None, w or 0, at))
    if not good:
        return None, 0
    unknown, w, at = min(good)
    return pack[at], 0 if not consumed else 1 if kind == "thing" or unknown else -(-price // w)


def mat_question(sid, pack, has):
    e, _ = best(sid, pack)
    if e is None:
        return ("missing", None) if MATERIALS[sid][2] or not has else (None, None)
    return ("uses", e["id"]) if MATERIALS[sid][2] else (None, None)


def mat_check(row, R):
    s, pack = spell_of(R, row["spell"]), row["pack"]
    need(s["id"] in MATERIALS, "a spell the contract names no material for")
    need(isinstance(pack, list), "pack")
    for e in pack:
        need(all(isinstance(e[f], str) and e[f] for f in ("id", "name")) and isinstance(e["kind"], str), "a pack entry's text")
        need(is_int(e["qty"]) and e["qty"] >= 1, "a pack entry's qty")
        need(not ("valueGp" in e and "costCp" in e) and all(is_int(e[f]) and e[f] >= 0 for f in ("valueGp", "costCp") if f in e), "a pack entry's price")
    need(len({e["id"] for e in pack}) == len(pack), "two pack entries with one id")
    for f in ("has", "ritual", "free"):
        flag(row[f], f)
    need(not (row["ritual"] and row["free"]), "a Ritual and a free casting at once")
    need(not row["ritual"] or s["ritual"], "a Ritual of a spell that is none")
    first = mat_question(s["id"], pack, row["has"])
    sold = row["sold"]
    if sold is not None:
        need(any(e["id"] == sold for e in pack) and first[0] == "uses", "`sold` that is not in the pack, or where nothing was named")
    return {"sid": s["id"], "first": first, "later": [e for e in pack if e["id"] != sold]}


MAT = ("question", "item", "question_again", "ok", "pack_after", "used", "without")


def mat_truth(row, c):
    later = c["later"]
    again = mat_question(c["sid"], later, row["has"])
    e, n = best(c["sid"], later)
    after = [{"id": x["id"], "qty": x["qty"] - (n if e is not None and x["id"] == e["id"] else 0)} for x in later]
    return dict(row, question=c["first"][0], item=c["first"][1], question_again=again[0] if again != c["first"] else None, ok=True,
                pack_after=[x for x in after if x["qty"] > 0], used=[{"name": e["name"], "qty": n}] if n else [],
                without=1 if again[0] == "missing" else 0)


def mat_judge(row, c):
    got = dict(row, pack_after=[pick(e, ("id", "qty")) for e in row["pack_after"]], used=[pick(e, ("name", "qty")) for e in row["used"]])
    return differ(got, mat_truth(row, c), MAT)


def mat_null(row, c):  # nothing is asked and nothing is used up
    return dict(row, question=None, item=None, question_again=None, ok=True, used=[], without=0,
                pack_after=[{"id": e["id"], "qty": e["qty"]} for e in c["later"]])


def mat_tags(row, c):
    names, price, consumed, kind = MATERIALS[c["sid"]]
    fit = [(e, unit_worth(e)) for e in row["pack"] if fits(e, names)]
    good = [(e, w) for e, w in fit if w is None or (w if kind == "thing" else w * e["qty"]) >= price * 100]
    t, m = [], "materials: "
    if not fit and not row["has"]:
        t.append((m + "spells with nothing that fits, never told so (of 51)", c["sid"]))
    e, n = best(c["sid"], row["pack"])
    if e is not None:
        t.append(m + ("a consumed material is there" if consumed else "a material there and not consumed"))
        if n > 1 and kind == "stuff":
            t.append(m + "stuff that takes more than one")
        if consumed and e["qty"] > n:
            t.append(m + "a stack that is not emptied")
        if not (e.get("valueGp") or e.get("costCp")) and unit_worth(e) is not None:
            t.append(m + "a price read from the name")
            t += [m + "a price with part of a coin, or two prices, in a name"] * (len(PRICE.findall(e["name"])) > 1 or "." in PRICE.search(e["name"]).group(1))
        t += [m + "the powder of a black pearl"] * (c["sid"] == "circle-of-death")
    if len(good) < len(fit):
        t.append(m + "one that fits and is worth too little")
    if len({w for _, w in good if w is not None}) > 1:
        t.append(m + "two good ones of different worth")
    if any(w is None for _, w in fit):
        t.append(m + "one that fits, of unknown worth")
    if kind == "thing" and any(fits(x, names, True) and not fits(x, names) for x in row["pack"]):
        t.append(m + "dust where a stone is asked")
    if row["has"]:
        t.append(m + "has said so")
        t += [m + "has said so, and the spell consumes it"] * consumed
        t += [m + "has said so, and it is missing"] * (e is None and not consumed)
    if row["sold"] is not None:
        t.append(m + "taken by another device between")
        t += [m + "taken between, and another one serves"] * (best(c["sid"], c["later"])[0] is not None)
    t += [m + "as a Ritual"] * row["ritual"] + [m + "as a free casting"] * row["free"]
    return t


# ---------------------------------------------------------------------------------------------- CAST-05 turns

STEP_IN = ("do", "spell", "pay", "turn", "say", "reuse")


def turn_key(turn):
    return None if turn is None or not turn["started"] or turn["fight"] is None else (turn["fight"], turn["round"], turn["up"])


def turns_check(row, R):
    cls, level = check_hero(row["hero"])
    slots, pact, _ = class_slots(R, cls, level)
    left, names, at, agreed, out, seen = sum(slots.values()) + pact, [], None, set(), [], []
    need(isinstance(row["steps"], list) and row["steps"], "no steps")
    for st in row["steps"]:
        if st["do"] == "undo":
            left, names, at = left + 1, [], None
            need(left <= sum(slots.values()) + pact, "a slot given back that was not spent")
            out.append({"slots": left})
            seen.append({})
            continue
        need(st["do"] == "cast" and st["pay"] in ("slot", "pact", "free", "ritual", "cantrip") and st["say"] in ("yes", "no"), "a step")
        s, turn = spell_of(R, st["spell"]), st["turn"]
        need((s["level"] == 0) == (st["pay"] == "cantrip") and (st["pay"] != "ritual" or s["ritual"]), "a way to pay the spell does not have")
        need(st["pay"] != "pact" or pact, "Pact Magic on a hero with none")
        need(st["pay"] != "slot" or slots, "an ordinary slot on a hero with none")
        if turn is not None:
            need(is_int(turn["round"]) and isinstance(turn["started"], bool) and isinstance(turn["up"], str), "a step's turn")
        reuse, key = flag(st["reuse"], "reuse"), turn_key(turn)
        pays = st["pay"] in ("slot", "pact")
        counts = pays and key is not None
        asked = list(names) if counts and at == key else []
        waived = bool(asked and reuse and (key, len(asked)) in agreed)  # a yes to the same question holds (Amendment 1, Q4)
        if waived:
            asked = []
        ok = not (asked and st["say"] == "no")
        if ok:
            need(not pays or left > 0, "out of slots")
            left -= pays
            if asked:
                agreed.add((key, len(asked)))
            if counts:
                names, at = (names if at == key else []) + [s["name"]], key
        out.append({"asked": asked, "ok": ok, "slots": left})
        seen.append({"key": key, "counts": counts, "pays": pays, "waived": waived})
    return {"out": out, "seen": seen, "all": sum(slots.values()) + pact}


def _with_steps(row, answers):
    return dict(row, steps=[dict(st, **a) for st, a in zip(row["steps"], answers)])


def turns_truth(row, c):
    return _with_steps(row, c["out"])


def turns_judge(row, c):
    bad = []
    for i, (st, t) in enumerate(zip(row["steps"], c["out"])):
        bad += ["step %d: %s" % (i + 1, b) for b in differ(st, t, tuple(t))]
    return bad


def turns_null(row, c):  # nothing is asked
    left, out = c["all"], []
    for st in row["steps"]:
        left += 1 if st["do"] == "undo" else -1 if st["pay"] in ("slot", "pact") else 0
        out.append({"slots": left} if st["do"] == "undo" else {"asked": [], "ok": True, "slots": left})
    return _with_steps(row, out)


def turns_tags(row, c):
    t, steps, m = set(), list(zip(row["steps"], c["out"], c["seen"])), "turns: "
    casts = [(i, st, o, x) for i, (st, o, x) in enumerate(steps) if st["do"] == "cast"]
    for i, st, o, x in casts:
        if o["asked"]:
            t.add(m + "two slots on one turn")
            if len(o["asked"]) > 1:
                t.add(m + "three slots on one turn")
            if st["say"] == "no":
                t.add(m + "a no")
            if st["reuse"]:
                t.add(m + "keys given again where something is asked")
        if st["reuse"]:
            t.add(m + "keys given again")
        if x["waived"]:
            t.add(m + "a yes given before is not asked for again")
        if st["pay"] == "pact":
            t.add(m + "Pact Magic")
        if x["pays"] and st["turn"] is None:
            t.add(m + "no fight on the phone")
        elif x["pays"] and st["turn"]["fight"] is None:
            t.add(m + "a fight with no id")
        elif x["pays"] and not st["turn"]["started"]:
            t.add(m + "a fight not begun")
        for j, st2, o2, y in casts:
            if j > i and x["counts"] and y["counts"]:
                (f, r, u), (f2, r2, u2) = x["key"], y["key"]
                if f == f2 and r == r2 and u != u2:
                    t.add(m + "a slot on two turns of one round")
                if f == f2 and r2 == r + 1 and u == u2:
                    t.add(m + "the same one's turn in the next round")
                if x["key"] == y["key"] and any(i < k < j and z["key"] == x["key"] and not z["pays"] for k, _, _, z in casts):
                    t.add(m + "a cantrip, a Ritual or a free casting between")
    if any(st["do"] == "undo" for st in row["steps"]):
        t.add(m + "an undo")
    return sorted(t)


# ---------------------------------------------------------------------------------------------- CAST-06 points

# The input of a "to points" step (which kind of slot is given up); `pact` is the answer (Amendment 1, Q12).
BY_PACT = "by_pact"
PTS = ("ok", "reason", "points", "slots", "pact", "event")


def points_check(row, R):
    levels = {}
    for c in row["classes"]:
        need(c["class"] in ("sorcerer", "fighter", "wizard", "warlock") and c["class"] not in levels, "classes")
        need(is_int(c["level"]) and c["level"] >= 1, "a class level")
        levels[c["class"]] = c["level"]
    need("sorcerer" in levels and len(levels) <= 2 and sum(levels.values()) <= 20, "not a sorcerer alone or with one other class")
    S = levels["sorcerer"]
    base, _, _ = class_slots(R, "sorcerer", S + levels.get("wizard", 0))
    pact, pact_level = class_slots(R, "warlock", levels["warlock"])[1:] if "warlock" in levels else (0, 0)
    top = S if S >= 2 else None
    pts = row["points_before"]
    need(pts is None if top is None else is_int(pts) and 0 <= pts <= top, "points_before")
    slots = {l: [n, n] for l, n in base.items()}
    for l, n in row["slots_spent"].items():
        need(int(l) in slots and is_int(n) and 0 <= n <= base[int(l)], "slots_spent")
        slots[int(l)][1] -= n
    need(is_int(row["pact_spent"]) and 0 <= row["pact_spent"] <= pact, "pact_spent")
    pact_left, out, tags, made = pact - row["pact_spent"], [], [], set()
    shown = lambda: {str(l): {"max": a, "left": b} for l, (a, b) in slots.items()}  # noqa: E731
    start = {"points": pts, "slots": shown(), "pact": pact_left}
    m = "points: "
    need(isinstance(row["steps"], list) and row["steps"], "no steps")
    for st in row["steps"]:
        do, reason, event = st["do"], None, None
        l = st["level"] if do != "long rest" else None
        need(do == "long rest" or is_int(l), "a step's level")
        need((BY_PACT in st) == (do == "to points"), "`by_pact` is on every step from a slot to points, and on no other")
        if do == "to points":
            by_pact = flag(st[BY_PACT], BY_PACT)
            has = (pact_left > 0 and l == pact_level) if by_pact else slots.get(l, (0, 0))[1] > 0
            reason = "no points" if top is None else "no slot" if not has else "full" if pts >= top else None
            tags += [m + "Pact Magic"] * by_pact
            if reason is None:
                gain = min(l, top - pts)
                pts += gain
                if by_pact:
                    pact_left -= 1
                else:
                    slots[l][1] -= 1
                event = {"from": "slot", "level": l, "points": gain}
                tags.append((m + "slot levels turned into points (of 5)", l))
                tags += [m + "points lost to the most"] * (gain < l)
            elif reason != "no points":
                tags.append(m + "refused, " + reason)
            else:
                tags.append(m + "refused, no points, a slot to points")
        elif do == "to slot":
            reason = ("no points" if top is None else "level" if l not in SLOT_COST or S < SLOT_LEAST[l]
                      else "points" if pts < SLOT_COST[l] else None)
            if reason is None:
                pts -= SLOT_COST[l]
                a, b = slots.get(l, (0, 0))
                slots[l] = [a + 1, b + 1]
                made.add(l)
                event = {"from": "points", "level": l, "points": SLOT_COST[l]}
                tags += [(m + "slot levels made at the least sorcerer level (of 5)", l)] * (S == SLOT_LEAST[l])
            else:
                tags.append(m + {"no points": "refused, no points, points to a slot", "level": "refused, level",
                                 "points": "refused, too few points"}[reason])
        elif do == "spend":
            need(slots.get(l, (0, 0))[1] > 0, "a spend with no slot left: the contract promises one")
            slots[l][1] -= 1
            tags += [m + "a made slot, then a spend at that level"] * (l in made)
        else:
            need(do == "long rest", "a step's `do`")
            pts, slots, pact_left = top, {l2: [n, n] for l2, n in base.items()}, pact
            tags += [m + "a made slot, then a long rest"] * bool(made)
            made = set()
        out.append({"ok": reason is None, "reason": reason, "points": pts, "slots": shown(), "pact": pact_left, "event": event})
    whole = [t for t in tags if isinstance(t, tuple) or "refused" in t]  # a refusal is counted by the step, the rest by the line
    return {"out": out, "start": start, "tags": whole + sorted({t for t in tags if t not in whole}) + [m + "a second class"] * (len(levels) > 1)}


def points_truth(row, c):
    return _with_steps(row, c["out"])


def points_judge(row, c):
    bad = []
    for i, (st, t) in enumerate(zip(row["steps"], c["out"])):
        got = dict(st, event=pick(st["event"], ("from", "level", "points")),
                   slots={l: pick(v, ("max", "left")) for l, v in st["slots"].items()})
        bad += ["step %d: %s" % (i + 1, b) for b in differ(got, t, PTS)]
    return bad


def points_null(row, c):  # no conversion is offered: every one is refused; spends and rests go on as before
    slots, first, out = copy.deepcopy(c["start"]["slots"]), copy.deepcopy(c["start"]), []
    pts, pact = first["points"], first["pact"]
    for st, t in zip(row["steps"], c["out"]):
        if st["do"] == "spend" and str(st["level"]) in slots:
            slots[str(st["level"])]["left"] -= 1
        elif st["do"] == "long rest":
            slots, pts, pact = copy.deepcopy(t["slots"]), t["points"], t["pact"]
        conv = st["do"].startswith("to ")
        out.append({"ok": not conv, "reason": "no points" if conv else None, "points": pts, "slots": copy.deepcopy(slots), "pact": pact, "event": None})
    return _with_steps(row, out)


# ---------------------------------------------------------------------------------------------- CAST-07 asks

ASK = ("spellId", "save", "dc", "half", "damage", "targets")


def asks_check(row, R):
    s, slot, dice = spell_of(R, row["spell"]), row["slot_level"], row["dice"]
    cls, level = check_hero(row["hero"])
    on_list(R, s, cls)
    score, sid = row["hero"]["score"], s["id"]
    need(is_int(score) and 1 <= score <= 30 and dice in ("high", "low"), "score or dice")
    need(sid in DAMAGE or sid in CANTRIPS or sid in SAVE_ONLY or sid in ASKS_NOTHING, "a spell the contract names no truth for")
    need(is_int(slot) and (slot == 0 if s["level"] == 0 else s["level"] <= slot <= 9), "slot_level")
    if sid in ASKS_NOTHING:
        return {"s": s, "ask": None}
    up, n_dice = slot - s["level"], 1 + (level >= 5) + (level >= 11) + (level >= 17)
    if sid in DAMAGE:
        save, parts, half = DAMAGE[sid]
    elif sid in CANTRIPS:
        save, sides, kind = CANTRIPS[sid]
        parts, half = [(n_dice, sides, 0, kind, 0)], False
    else:
        save, parts, half = SAVE_ONLY[sid], [], None
    damage = [{"amount": (n + more * up) * (sides if dice == "high" else 1) + flat, "type": kind} for n, sides, flat, kind, more in parts]
    return {"s": s, "up": up, "n_dice": n_dice, "ask": {"spellId": sid, "save": save, "dc": 8 + 2 + (level - 1) // 4 + (score - 10) // 2,
                                                        "half": half, "damage": damage, "targets": targets_of(sid, up)}}


def asks_truth(row, c):
    a = copy.deepcopy(c["ask"])
    if a is not None and a["half"] is None:
        a["half"] = False
    return dict(row, ask=a)


def asks_judge(row, c):
    got, t = row["ask"], c["ask"]
    if t is None or got is None:
        return [] if got is None and t is None else ["the record asks where nothing is asked" if t is None else "the record has no ask"]
    got = pick(dict({"targets": None}, **got), ASK)
    got["damage"] = [pick(d, ("amount", "type")) for d in got["damage"]]
    if t["half"] is None:  # not under test for a spell with no damage
        got["half"] = None
    return differ(got, t, ASK)


def asks_null(row, c):
    return dict(row, ask=None)


def asks_tags(row, c):
    sid, a = c["s"]["id"], "asks: "
    if sid in ASKS_NOTHING:
        return [(a + "spells that ask nothing (of 12)", sid)]
    if sid in SAVE_ONLY:
        return [(a + "spells with a save and no damage (of 22)", sid)]
    if sid in CANTRIPS:
        return [(a + "cantrips at a hero level (3 cantrips x 2)", sid, row["hero"]["level"]),
                (a + "cantrips at two numbers of dice (3 cantrips x 2)", sid, c["n_dice"])]
    return [(a + "spells with damage, every die %s (of 14)" % row["dice"], sid)] + \
        [(a + "spells with damage, from a higher slot (of 14)", sid)] * (c["up"] > 0)


# ---------------------------------------------------------------------------------------------- CAST-07 settled

FOE_IN = ("row", "name", "monster", "conditions", "hp", "hp_max", "ticked", "said", "in_aura")
FOE_OUT = ("mod", "mode", "fails", "passes", "faces", "total", "saved", "landed", "healed", "hp_after", "stays", "leaves")
STAYS = ("dc", "face", "total", "saved")


def defences(monster):
    out = {}
    for f, word in (("immunities", "immune"), ("resistances", "resistant"), ("vulnerabilities", "vulnerable")):
        text = (monster or {}).get(f) or ""
        out[word] = {p.strip().lower() for p in text.split(";")[0].split(",")} & set(DAMAGE_TYPES)
    return out


def damage_of(ask, saved, k):
    """(landed, healed, radiant that landed): each kind of damage by itself, in Amendment 1's order."""
    landed = healed = radiant = 0
    for part in ask["damage"]:
        n, kind = part["amount"], part["type"]
        if k["evades"]:
            n = 0 if saved else n // 2
        elif saved:
            n = n // 2 if ask["half"] is True else 0
        if kind in k["d"]["resistant"] or k["petrified"]:  # once, however many reasons there are
            n //= 2
        if kind in k["d"]["vulnerable"]:
            n *= 2
        if kind in k["absorbs"]:
            healed += n
        elif kind not in k["d"]["immune"]:
            landed += n
            radiant += n if kind == "radiant" else 0
    return landed, healed, radiant


def _able(f, R):
    """A captain whose Aura of Authority holds: not Incapacitated, by itself or through one of the other four."""
    traits = (R["monsters"].get(f["monster"]) or {}).get("traits") or []
    return any(t["name"] == AURA for t in traits) and not any(x in f["conditions"] for x in INCAPACITATED)


def _foe(f, ask, R, foes):
    """What the rules say of one foe before any die, or a refusal to grade the line."""
    need(isinstance(f["name"], str) and isinstance(f["row"], str) and is_int(f["hp"]) and f["hp"] >= 1, "a foe's name, row or hp")
    need(is_int(f["hp_max"]) and f["hp_max"] >= f["hp"], "a foe's hp_max is under its hp")
    need(f["monster"] is None or f["monster"] in R["monsters"], "no monster %r" % (f["monster"],))
    need(isinstance(f["conditions"], list) and "Exhaustion" not in f["conditions"], "a foe's conditions")
    ticked = flag(f["ticked"], "ticked")
    need(f["said"] in (None, "saved", "failed"), "said")
    in_aura = flag(f["in_aura"], "in_aura")
    mon = R["monsters"].get(f["monster"])
    need(mon or not ticked or f["said"], "a ticked foe with no monster and no word from the DM")
    need(f["monster"] not in ("rakshasa", "half-dragon"), "a monster the contract promises no row for")
    traits, kind, sid = (mon or {}).get("traits") or [], (mon or {}).get("type"), ask["spellId"]
    names = [t["name"] for t in traits]
    mr = any(t.startswith("Magic Resistance") for t in names)
    construct, plant = sid == "shatter" and kind == "construct", sid == "blight" and kind == "plant"
    held, dazed = ask["save"] == "dex" and "Restrained" in f["conditions"], any(x in f["conditions"] for x in INCAPACITATED)
    beside = any(_able(g, R) for g in foes if g is not f)  # another foe of the line is a captain that is able
    why = {w for w, on in (("resists", mr), ("fought", sid in FOUGHT), ("own aura", _able(f, R)), ("in the aura", in_aura and beside),
                           ("frenzy", FRENZY in names and f["hp"] * 2 <= f["hp_max"]),
                           ("size", sid == "ensnaring-strike" and mon is not None and mon["size"] in LARGE)) if on}
    need("Undead Fortitude" not in names or not why & {"own aura", "in the aura", "frenzy"}, "a zombie with Advantage by an aura: the contract promises no such line")
    up, down = bool(why), held or construct
    condition = ask["save"] in ("str", "dex") and any(x in f["conditions"] for x in FAILS_SAVES)
    evasion = "Evasion" in names and ask["save"] == "dex" and ask["half"] is True
    leaves = [t["name"] for t in traits if t["name"].startswith(TO_THE_DM) or DIES_ONLY_IF in t["text"]]
    if mon is None:
        leaves = {"shatter": ["Construct"], "blight": ["Plant"], **{s: [word] for s, (_, word) in WORDS_SETTLE.items()}}.get(sid, [])
    if beside and not why & {"own aura", "in the aura"}:
        leaves.append(AURA)
    fails = condition or plant
    tireless = "Exhaustion" in [p.strip() for p in re.split("[;,]", (mon or {}).get("immunities") or "")]
    passes = (sid == "flesh-to-stone" and kind == "construct") or (sid == "sleep" and tireless)
    return {"mod": mon["abilities"][ask["save"]]["save"] if mon else None, "d": defences(mon), "fails": fails, "passes": passes, "up": up, "down": down,
            "mode": "normal" if up == down else "advantage" if up else "disadvantage",
            "rolls": ticked and f["said"] is None and not fails and not passes, "mr": mr, "why": why, "beside": beside, "types": {p["type"] for p in ask["damage"]},
            "held": held, "construct": construct, "plant": plant, "condition": condition, "petrified": "Petrified" in f["conditions"],
            "evasion": evasion, "evades": evasion and not dazed, "leaves": leaves, "traits": names, "immunities": (mon or {}).get("immunities") or "",
            "absorbs": {t.split(" ")[0].lower() for t in names if t.endswith(" Absorption")} & set(DAMAGE_TYPES),
            "fortitude": "Undead Fortitude" in names, "con": mon["abilities"]["con"]["save"] if mon else None,
            "lingers": any(t["name"].startswith("Misty Escape") or DIES_ONLY_IF in t["text"] for t in traits)}


def set_check(row, R):
    ask = pick(dict({"targets": None}, **row["ask"]), ASK)
    need(ask["save"] in ABILITIES and is_int(ask["dc"]) and isinstance(ask["half"], bool) and ask["spellId"] in R["spells"], "the ask")
    need(isinstance(ask["damage"], list) and all(is_int(p["amount"]) and p["amount"] >= 0 and p["type"] in DAMAGE_TYPES for p in ask["damage"]), "the ask's damage")
    for f in ("started", "same_fight", "answered"):
        flag(row[f], f)
    need(row["record_fight"] in ("this", "other", "none") and row["same_fight"] == (row["record_fight"] == "this"), "record_fight, or same_fight beside it")
    if ask["spellId"] in WORDS_SETTLE:
        need(ask["save"] == WORDS_SETTLE[ask["spellId"]][0] and not ask["damage"], "the ask of a spell that has another save, or no damage")
    need(ask["spellId"] not in WORDS_TO_THE_DM, "an ask of %s, which the contract promises no line for (%s)" % (ask["spellId"], WORDS_TO_THE_DM.get(ask["spellId"])))
    foes = row["foes"]
    need(isinstance(foes, list) and foes, "no foes")
    need(len({f["row"] for f in foes}) == len(foes) == len({f["name"] for f in foes}), "two foes with one row or name")
    is_open = row["started"] and row["same_fight"] and not row["answered"]
    about = [_foe(f, ask, R, foes) for f in foes]
    if is_open and ask["spellId"] in SUNLIGHT and any(SUN_WEAK in k["traits"] for k in about):
        raise Ungradable("notes Q24: %s is sunlight, in which a foe with %s has Disadvantage on the save, and the contract does not say so" % (ask["spellId"], SUN_WEAK))
    return {"ask": ask, "open": is_open, "foes": about}


def _settle(row, c, faces):
    """The whole answer, given the d20 faces of each foe that rolls."""
    if not c["open"]:
        return dict(row, open=False, open_after=None, events=None, foes=[dict(f, **dict.fromkeys(FOE_OUT)) for f in row["foes"]])
    ask, foes, events = c["ask"], [], []
    for f, k, face, own in zip(row["foes"], c["foes"], faces, _own_faces(row, c)):
        a = {"mod": k["mod"], "mode": k["mode"], "fails": k["fails"], "passes": k["passes"], "faces": [], "total": None, "saved": None, "landed": None, "healed": None,
             "hp_after": f["hp"], "stays": None, "leaves": list(k["leaves"])}
        if f["ticked"]:
            if k["rolls"]:
                a["faces"] = face
                a["total"] = (min(face) if k["mode"] == "disadvantage" else max(face)) + k["mod"]
            a["saved"] = f["said"] == "saved" if f["said"] else a["total"] >= ask["dc"] if k["rolls"] else k["passes"]
            a["landed"], a["healed"], radiant = damage_of(ask, a["saved"], k)
            a["hp_after"] = min(f["hp_max"], max(0, f["hp"] - a["landed"] + a["healed"]))
            if k["fortitude"] and a["hp_after"] == 0 and not radiant:
                shown = (f.get("stays") or {}).get("face") if isinstance(f.get("stays"), dict) else None
                die = shown if is_int(shown) and 1 <= shown <= 20 else own[0]  # no face of a d20 is shown: any one, which the answer then is not
                a["stays"] = {"dc": 5 + a["landed"], "face": die, "total": die + k["con"], "saved": die + k["con"] >= 5 + a["landed"]}
                a["hp_after"] = 1 if a["stays"]["saved"] else 0
            if a["landed"]:
                events.append({"type": "damage_dealt", "target": f["name"], "amount": a["landed"]})
                if a["hp_after"] == 0 and not k["lingers"]:
                    events.append({"type": "kill", "target": f["name"], "amount": None})
        foes.append(dict(f, **a))
    return dict(row, open=True, open_after=False, events=events, foes=foes)


def _faces_of(row, c):
    """The faces the app rolled, when they are faces a d20 has and as many as the mode asks; else None."""
    out = []
    for f, k in zip(row["foes"], c["foes"]):
        face = f.get("faces")
        n = (1 if k["mode"] == "normal" else 2) if k["rolls"] and c["open"] else 0
        if n and not (isinstance(face, list) and len(face) == n and all(is_int(x) and 1 <= x <= 20 for x in face)):
            return None
        out.append(face if n else [])
    return out


def _own_faces(row, c):
    """Faces for the lane's own answers: any the rules allow. Spread by the line's text, so both ends are met."""
    seed = int(hashlib.sha256(_key([pick(f, FOE_IN) for f in row["foes"]], row["ask"]).encode()).hexdigest(), 16)
    return [[(seed >> (12 * i + 6 * j)) % 20 + 1 for j in range(1 if k["mode"] == "normal" else 2)] for i, k in enumerate(c["foes"])]


def set_truth(row, c):
    return _settle(row, c, _faces_of(row, c) or _own_faces(row, c))


def set_judge(row, c):
    faces = _faces_of(row, c)
    if c["open"] and faces is None:
        return ["open is %s, not true" % _key(row["open"])[1:-1] if row["open"] is not True else "a foe that rolls has not the d20 faces its mode asks for"]
    t = _settle(row, c, faces)
    got = dict(row, events=None if row["events"] is None else [pick(e, ("type", "target", "amount")) for e in row["events"]])
    bad = differ(got, t, ("open", "open_after", "events"))
    for f, k in zip(row["foes"], t["foes"]):
        bad += ["%s: %s" % (f["name"], b) for b in differ(dict(f, stays=pick(f["stays"], STAYS)), k, FOE_OUT)]
    return bad


def set_null(row, c):  # the DM is never asked
    return _settle(row, dict(c, open=False), None)


def _tags_a2(row, c, m):
    """The lines of Amendment 2. A foe shows a rule only where that rule alone decides: with a second reason for Advantage an
    app without the rule would give the same answer."""
    sid = c["ask"]["spellId"]
    for i, (f, k) in enumerate(zip(row["foes"], c["foes"])):
        why, rolls, told = k["why"], k["rolls"], f["ticked"] and f["said"] is None
        captain = AURA in k["traits"]
        dazed = [x for x in f["conditions"] if x in INCAPACITATED]
        frenzied, bersk = why == {"frenzy"}, FRENZY in k["traits"]
        others = [(g, h) for j, (g, h) in enumerate(zip(row["foes"], c["foes"])) if j != i]
        for name, is_so in (
                ("Flesh to Stone and a Construct", sid == "flesh-to-stone" and k["passes"] and told),
                ("Flesh to Stone and a Construct with Magic Resistance", sid == "flesh-to-stone" and k["passes"] and told and k["mr"]),
                ("Flesh to Stone and a foe that is no Construct", sid == "flesh-to-stone" and rolls),
                ("Sleep and a foe immune to Exhaustion", sid == "sleep" and k["passes"] and told),
                ("Sleep and such a foe with no `;` in its immunities", sid == "sleep" and k["passes"] and told and ";" not in k["immunities"]),
                ("Sleep and a foe that is not immune", sid == "sleep" and rolls),
                ("Ensnaring Strike and a Large or larger foe", sid == "ensnaring-strike" and rolls and why == {"size"}),
                ("Ensnaring Strike and a smaller foe", sid == "ensnaring-strike" and rolls and not why),
                ("one of the three spells and a foe with no monster", sid in WORDS_SETTLE and f["monster"] is None),
                ("said to have failed, though it passes", k["passes"] and f["ticked"] and f["said"] == "failed"),
                ("a captain that is able", why == {"own aura"}),
                ("a captain that is Incapacitated", captain and not why and set(dazed) == {"Incapacitated"}),
                ("a captain kept from it by another condition", captain and not why and set(dazed) & set(FAILS_SAVES)),
                ("in the aura of an able captain", why == {"in the aura"}),
                ("in the aura, a foe with no monster", why == {"in the aura"} and f["monster"] is None),
                ("in the aura of one that is not able", f["in_aura"] and not why and not k["beside"] and any(AURA in h["traits"] for _, h in others)),
                ("beside an able captain, not said to be in the aura", k["beside"] and not f["in_aura"] and not why),
                ("a berserker at half or under", frenzied),
                ("a berserker at the highest that still counts", frenzied and f["hp"] == f["hp_max"] // 2),
                ("a berserker above half", bersk and not why),
                ("a berserker at the lowest that does not count", bersk and not why and f["hp"] == f["hp_max"] // 2 + 1),
                ("the aura or the frenzy, against Restrained", k["held"] and why in ({"own aura"}, {"in the aura"}, {"frenzy"})),
                ("two reasons for Advantage, one for Disadvantage", len(why) > 1 and k["down"]),
                ("the aura of a captain that is not ticked", why == {"in the aura"} and not any(g["ticked"] for (g, h) in others if "own aura" in h["why"])),
                ("Aura of Authority left to the DM after another name", len(k["leaves"]) > 1 and k["leaves"][-1] == AURA)):
            if is_so:
                yield m + name


def set_tags(row, c):
    m, ask, t = "settled: ", c["ask"], set()
    if not c["open"]:
        why = [w for w, on in (("a fight not begun", not row["started"]), ("another fight", not row["same_fight"]), ("settled already", row["answered"])) if on]
        if len(why) != 1:  # a line shut by two causes shows neither
            return []
        of = {"none": "the record was written with no fight", "other": "the record is of another fight"}.get(row["record_fight"])
        return [m + why[0]] + ([m + of] if of else [])
    on = [(f, k) for f, k in zip(row["foes"], c["foes"]) if f["ticked"]]
    # The contract sets Amendment 2's numbers over and above the ones before it. So a foe that shows one of its rules does
    # not count toward the older lines about who is in the line and what bends the save.
    new = lambda k: ask["spellId"] in WORDS_SETTLE or bool(k["why"] & {"own aura", "in the aura", "frenzy"})  # noqa: E731
    t |= set(_tags_a2(row, c, m))
    if sum(not new(k) for _, k in on) > 1:
        t.add(m + "two or more ticked foes")
    if any(not f["ticked"] and not new(k) for f, k in zip(row["foes"], c["foes"])):
        t.add(m + "a foe not ticked")
    if any(not new(k) for _, k in on):
        t |= {m + "no damage"} if not ask["damage"] else {m + "two kinds of damage"} if len(ask["damage"]) > 1 else set()
    faces, truth = _faces_of(row, c), None
    if faces is not None:
        truth = {f["row"]: f for f in _settle(row, c, faces)["foes"]}
    for f, k in on:
        for name, is_so in (("Magic Resistance", k["mr"] and not new(k)), ("a condition fails the save", k["condition"] and f["said"] is None and not new(k)),
                            ("Restrained against dex", k["held"] and not new(k)), ("Advantage and Disadvantage both", k["up"] and k["held"] and not new(k)),
                            ("immune", k["types"] & (k["d"]["immune"] - k["absorbs"])), ("resistant", k["types"] & k["d"]["resistant"]),
                            ("vulnerable", k["types"] & k["d"]["vulnerable"]), ("a foe with no monster", f["monster"] is None and not new(k)),
                            ("the DM's word for a monster", f["monster"] is not None and f["said"] and not new(k)),
                            ("Shatter and a Construct", k["construct"]), ("Shatter and a Construct with Magic Resistance", k["construct"] and k["mr"]),
                            ("Blight and a Plant", k["plant"]), ("Petrified, and damage", k["petrified"] and ask["damage"]),
                            ("a foe with Evasion", k["evasion"] and ask["damage"]), ("Evasion kept off by a condition", k["evasion"] and not k["evades"] and ask["damage"]),
                            ("Legendary Resistance left to the DM", any(x.startswith("Legendary Resistance") for x in k["leaves"])),
                            ("Shatter or Blight and a foe with no monster", f["monster"] is None and ask["spellId"] in ("shatter", "blight"))):
            if is_so:
                t.add(m + name)
        if truth:
            a = truth[f["row"]]
            if k["rolls"]:
                t.add(m + ("a foe that rolled and saved" if a["saved"] else "a foe that rolled and failed"))
                if a["saved"] and a["landed"] and ask["half"]:
                    t.add(m + "a foe that rolled, saved, and takes half")
                if k["mode"] == "disadvantage" and len(set(a["faces"])) == 2:
                    t.add(m + "two dice, the lower one counts")
            if k["evades"] and ask["damage"]:
                t.add(m + ("Evasion, saved" if a["saved"] else "Evasion, failed"))
            if a["healed"]:
                t.add(m + "a foe that regains")
                t.add(m + "a foe that regains, " + ("held at its most" if f["hp"] - a["landed"] + a["healed"] > f["hp_max"] else "short of its most"))
            if a["stays"]:
                t.add(m + "Undead Fortitude rolls")
                t.add(m + ("Undead Fortitude saves" if a["stays"]["saved"] else "Undead Fortitude fails"))
            if a["hp_after"] == 0:
                t.add(m + "a foe brought to 0")
                if k["fortitude"] and not a["stays"]:
                    t.add(m + "Undead Fortitude and radiant")
                if k["lingers"]:
                    t.add(m + ("the vampire at 0" if f["monster"] == "vampire" else "a troll at 0"))
    return sorted(t)


# ---------------------------------------------------------------------------------------------- CAST-07 server

def _whole(v, low, high):  # a number written with a point, 15.0, is not a whole number (Amendment 1, Q11)
    return is_int(v) and low <= v <= high


CALL_HIDDEN = ("dc", "pass", "parts", "from", "inAura", "damage", "type", "half")  # what a call says beside who is asked


def clean_ask(ask):
    if not isinstance(ask, dict) or ask.get("save") not in ABILITIES or not _whole(ask.get("dc"), 1, 40):
        return None
    out = {"save": ask["save"], "dc": ask["dc"], "half": ask.get("half") is True, "damage": []}
    for p in (ask.get("damage") if isinstance(ask.get("damage"), list) else [])[:3]:
        if isinstance(p, dict) and _whole(p.get("amount"), 0, 999):
            if p.get("type") is None or p["type"] in DAMAGE_TYPES:  # no `type` at all is the same as null
                out["damage"].append({"amount": p["amount"], "type": p.get("type")})
    if _whole(ask.get("targets"), 1, 20):
        out["targets"] = ask["targets"]
    if isinstance(ask.get("spellId"), str) and re.fullmatch("[a-z0-9-]{1,60}", ask["spellId"]):
        out["spellId"] = ask["spellId"]
    return out


def srv_check(row, R):
    about, who, g = row["about"], row["who"], row["given"]
    need(who in ("dm", "player", "solo") and isinstance(g, dict), "who or given")
    if about == "write":
        flag(g["exists"], "exists")
        need(isinstance(g["change"], str), "change")
        return {"t": who != "player"}
    if about == "read":
        flag(g["show_hp"], "show_hp")
        need(isinstance(g["asked"], list) and is_int(g["foes"]) and g["foes"] >= 1, "asked or foes")
        call, player = g["call"], who == "player"
        if call is not None:
            flag(call["show_dc"], "show_dc")
            need(all(is_int(call[x]) and call[x] >= 1 for x in ("heroes", "foes")), "the call's heroes or foes")
            call = {"hidden": list(CALL_HIDDEN[:2] if call["show_dc"] else ()) if player else list(CALL_HIDDEN), "heroes": call["heroes"],
                    "foes": 0 if player else call["foes"]}
        return {"t": {"asked": not player, "secret": [] if player else list(SECRETS), "call": call}}
    if about == "answer":
        need(g["hero"] in ("ann", "bo", "free") and _whole(g["total"], 1, 30), "hero or total")
        return {"t": who != "player" or g["hero"] == "ann"}
    if about == "cast":
        need(g["hero"] in ("ann", "bo", "free") and isinstance(g["spell"], str), "hero or spell")
        need(flag(g["ask"], "ask") or who != "player" or g["hero"] != "bo", "a player with `bo` and no ask: the contract promises no such row")
        return {"t": not (who == "player" and g["hero"] == "bo")}
    need(about == "clean" and who == "player" and "ask" in g, "about")
    return {"t": clean_ask(g["ask"])}


def srv_truth(row, c):
    return dict(row, answer=c["t"])


def srv_judge(row, c):
    got = row["answer"]
    if row["about"] == "read":
        got = pick(got, ("asked", "secret", "call"))
        got["call"] = pick(got["call"], ("hidden", "heroes", "foes"))
    return [] if same(got, c["t"]) else ["%s, %s: the answer is %s, not %s" % (row["about"], row["who"], _key(got)[1:-1][:120], _key(c["t"])[1:-1][:120])]


def srv_null(row, c):  # a server that refuses nothing and hides nothing
    g, about = row["given"], row["about"]
    if about == "read":
        call = g["call"] and {"hidden": list(CALL_HIDDEN), "heroes": g["call"]["heroes"], "foes": g["call"]["foes"]}
        return dict(row, answer={"asked": True, "secret": list(SECRETS), "call": call})
    return dict(row, answer=g.get("ask") if about == "clean" else True)


def srv_wrong(row, c):
    t = c["t"]
    return dict(row, answer=(not t) if isinstance(t, bool) else dict(t, asked=not t["asked"]) if row["about"] == "read"
                else {"save": "dex"} if t is None else None)


def srv_tags(row, c):
    about, m, who = row["about"], "server: ", {"dm": "the DM", "player": "the player", "solo": "solo"}[row["who"]]
    if about == "answer":
        return [m + about, m + "answer, " + who + (" for " + row["given"]["hero"]) * (who == "the player")]
    if about == "read" and row["given"]["call"] is not None:  # over and above the reads with no call
        shown = ", the DC shown" if row["given"]["call"]["show_dc"] else ", the DC not shown"
        return [m + "read, a call", m + "read, a call, " + who + shown * (who == "the player")]
    t = [m + about]
    if about in ("write", "read") and row["who"] == "player":
        t.append(m + about + ", the player")
    if about == "cast" and c["t"] is False:
        t.append(m + "cast, refused")
    if about == "clean":
        a = row["given"]["ask"]
        t += [m + "clean, nothing kept"] * (c["t"] is None)
        if isinstance(a, dict):
            parts = [p for p in (a["damage"] if isinstance(a.get("damage"), list) else [])[:3] if isinstance(p, dict)]
            t += [m + "clean, a whole number written with a point"] * any(
                isinstance(v, float) and v.is_integer() for v in [a.get("dc"), a.get("targets")] + [p.get("amount") for p in parts])
            t += [m + "clean, a damage entry with no type"] * (c["t"] is not None and any("type" not in p and _whole(p.get("amount"), 0, 999) for p in parts))
        if isinstance(a, dict) and a.get("save") in ABILITIES:
            if is_int(a.get("dc")) and a["dc"] in (0, 1, 40, 41):
                t.append((m + "clean, limits of dc (0, 1, 40, 41)", a["dc"]))
            if c["t"] is not None:
                if is_int(a.get("targets")) and a["targets"] in (0, 1, 20, 21):
                    t.append((m + "clean, limits of targets (0, 1, 20, 21)", a["targets"]))
                for p in (a["damage"] if isinstance(a.get("damage"), list) else [])[:3]:
                    if isinstance(p, dict) and is_int(p.get("amount")) and p["amount"] in (0, 999, 1000):
                        t.append((m + "clean, limits of amount (0, 999, 1000)", p["amount"]))
    return t


# ---------------------------------------------------------------------------------------------- the one grading path

def _last_step(change):
    def wrong(row, c):
        return dict(row, steps=row["steps"][:-1] + [change(row["steps"][-1])])
    return wrong


def _steps_key(row, fields):
    return [{f: st[f] for f in fields if f in st} for st in row["steps"]]


KINDS = {
    "concentration.jsonl": dict(check=conc_check, judge=conc_judge, honest=conc_truth, null=conc_null, tags=conc_tags,
                                wrong=lambda r, c: dict(r, holds="a spell nobody cast"), key=lambda r: _key(r["held"], r["spell"], r["ritual"], r["changed"])),
    "rituals.jsonl": dict(check=rit_check, judge=rit_judge, honest=rit_truth, null=rit_null, tags=rit_tags,
                          wrong=lambda r, c: dict(r, ok=not r["ok"]), key=lambda r: _key(pick(r["hero"], ("class", "level")), r["spell"], r["prepared"], r["slots_left"])),
    "targets.jsonl": dict(check=tgt_check, judge=tgt_judge, honest=tgt_truth, null=tgt_null, tags=tgt_tags,
                          wrong=lambda r, c: dict(r, count=(r["count"] or 0) + 1), key=lambda r: _key(r["spell"], r["slot_level"])),
    "materials.jsonl": dict(check=mat_check, judge=mat_judge, honest=mat_truth, null=mat_null, tags=mat_tags, wrong=lambda r, c: dict(r, ok=False),
                            key=lambda r: _key(r["spell"], r["pack"], r["has"], r["ritual"], r["free"], r["sold"])),
    "turns.jsonl": dict(check=turns_check, judge=turns_judge, honest=turns_truth, null=turns_null, tags=turns_tags,
                        wrong=_last_step(lambda st: dict(st, slots=st["slots"] + 1)), key=lambda r: _key(pick(r["hero"], ("class", "level")), _steps_key(r, STEP_IN))),
    "points.jsonl": dict(check=points_check, judge=points_judge, honest=points_truth, null=points_null, tags=lambda r, c: c["tags"],
                         wrong=_last_step(lambda st: dict(st, ok=not st["ok"])),
                         key=lambda r: _key(r["classes"], r["points_before"], r["slots_spent"], r["pact_spent"], [[st["do"], None if st["do"] == "long rest" else st["level"],
                                              st.get(BY_PACT) if st["do"] == "to points" else None] for st in r["steps"]])),
    "asks.jsonl": dict(check=asks_check, judge=asks_judge, honest=asks_truth, null=asks_null, tags=asks_tags,
                       wrong=lambda r, c: dict(r, ask={"spellId": r["spell"]} if r["ask"] is None else dict(r["ask"], dc=r["ask"]["dc"] + 1)),
                       key=lambda r: _key(pick(r["hero"], ("class", "level", "score")), r["spell"], r["slot_level"], r["dice"])),
    "settled.jsonl": dict(check=set_check, judge=set_judge, honest=set_truth, null=set_null, tags=set_tags,
                          wrong=lambda r, c: dict(r, open=not r["open"]),
                          key=lambda r: _key(r["ask"], r["started"], r["same_fight"], r["record_fight"], r["answered"], [pick(f, FOE_IN) for f in r["foes"]])),
    "server.jsonl": dict(check=srv_check, judge=srv_judge, honest=srv_truth, null=srv_null, tags=srv_tags, wrong=srv_wrong,
                         key=lambda r: _key(r["about"], r["who"], r["given"])),
}


def _failed(name, row):
    """A line with `app_error`, or a settled line whose ask the app never made: a wrong unit whatever else it holds."""
    if not isinstance(row, dict):
        return []
    if APP_ERROR in row:
        return ["the app failed on this case: %s" % (row[APP_ERROR],)]
    return ["the app made no ask to settle"] if name == "settled.jsonl" and row.get("ask") is None else []


def judged(name, row, ctx):
    """The one grading function: the reasons a line's answers are wrong (none: right). The app's answer, the null,
    the honest key and the corrupted key all go through it."""
    try:
        return _failed(name, row) + list(KINDS[name]["judge"](row, ctx))
    except SLIPS as e:
        return _failed(name, row) + ["an answer is not in the contract's form (%s: %s)" % (type(e).__name__, e)]


def grade_file(name, rows, R):
    """Every distinct unit of one file, judged, by key."""
    kind, units = KINDS[name], {}
    for n, row in enumerate(rows):
        rid = row.get("id") if isinstance(row, dict) and isinstance(row.get("id"), str) else "%s line %d" % (name, n + 1)
        failed = _failed(name, row)
        u = {"id": rid, "state": "graded", "bad": [], "null_right": False, "tags": [], "selfcheck": [], "copies": 1, "failed": bool(failed)}
        key = None
        try:
            if not isinstance(row, dict):
                raise BadInput("the line is not a JSON object")
            key = kind["key"](row)
            ctx = kind["check"](row, R)
        except Ungradable as e:
            u["state"], u["bad"] = ("graded", failed) if failed else ("ungraded", [str(e)])
        except BadInput as e:
            u["bad"] = failed + ["the line breaks the contract: %s" % e]
        except SLIPS as e:
            u["bad"] = failed + ["the line breaks the contract's form (%s: %s)" % (type(e).__name__, e)]
        else:
            u["bad"] = judged(name, row, ctx)
            case = {k: v for k, v in row.items() if k != APP_ERROR}  # the keys answer the case, not the app's failure
            honest = kind["honest"](case, ctx)
            u["null_right"] = not judged(name, kind["null"](case, ctx), ctx)
            if judged(name, honest, ctx):
                u["selfcheck"].append("%s %s: this lane's honest answer was judged wrong" % (name, rid))
            if not judged(name, kind["wrong"](honest, ctx), ctx):
                u["selfcheck"].append("%s %s: a corrupted answer was judged right" % (name, rid))
            u["tags"] = kind["tags"](row, ctx)
        key = _key("no key", n) if key is None else key
        if failed and key in units and units[key]["id"] != rid:
            key = _key("the app failed", n, key)  # two cases the app gave nothing for can look alike: each is a wrong unit
        if key in units:  # a line seen twice counts once, and is right only when every copy is
            first = units[key]
            first["copies"] += 1
            first["bad"] = first["bad"] or u["bad"]
            first["selfcheck"] += u["selfcheck"]
        else:
            units[key] = u
    return units


CACHE = None  # the selftest's: a list of rows it grades again and again is graded once. A real run has none.


def grade_files(files, R):
    out = {}
    for name in FILES:
        rows = files[name]["rows"]
        if CACHE is None:
            out[name] = grade_file(name, rows, R)
        else:
            if id(rows) not in CACHE:
                CACHE[id(rows)] = (rows, grade_file(name, rows, R))
            out[name] = CACHE[id(rows)][1]
    return out


def coverage_counts(graded):
    """How many graded units show each line of COVERAGE: units, or distinct values where a tag carries one."""
    seen, values = dict.fromkeys(COVERAGE, 0), {}
    for name in FILES:
        for u in graded[name].values():
            if u["state"] != "graded":
                continue
            exercised = [] if u["null_right"] or not u["tags"] else [name.split(".")[0] + ": units the null gets wrong"]
            for t in list(u["tags"]) + exercised:
                if isinstance(t, tuple):
                    values.setdefault(t[0], set()).add(t[1:])
                else:
                    seen[t] += 1
    seen.update({k: len(v) for k, v in values.items()})
    return seen


def _excused(line, count, least, graded):
    """Whether a coverage line is short only by units judged wrong that no longer show it. Then the word is FAIL and
    not "too few". It can never help a PASS: a run with one such unit has a wrong unit."""
    name = line.split(":", 1)[0] + ".jsonl"
    return count + sum(1 for u in graded[name].values() if u["state"] == "graded" and u["bad"]
                       and line not in [t[0] if isinstance(t, tuple) else t for t in u["tags"]]) >= least


def _empty_table():
    return {r: {"units": 0, "right": 0, "wrong": 0, "ungraded": 0, "null_right": 0, "wrong_ids": [], "ungraded_ids": []} for r in REQUIREMENTS}


def requirement_table(graded):
    table = _empty_table()
    for name in FILES:
        t = table[REQ_OF[name]]
        for u in graded[name].values():
            if u["state"] == "ungraded":
                t["ungraded"] += 1
                t["ungraded_ids"].append("%s: %s" % (u["id"], u["bad"][0]))
                continue
            t["units"] += 1
            t["null_right"] += u["null_right"]
            t["wrong" if u["bad"] else "right"] += 1
            if u["bad"]:
                t["wrong_ids"].append("%s: %s" % (u["id"], u["bad"][0]))
    return table


# ---------------------------------------------------------------------------------------------- collect

def _run_command(run_dir, root, extra_env):
    env = dict(os.environ, GYM_RUN_DIR=run_dir, **extra_env)
    try:
        r = subprocess.run(list(COLLECT), cwd=root, env=env, capture_output=True, text=True, timeout=COLLECT_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as e:
        return {"error": "%s: %s" % (type(e).__name__, e)}
    with open(os.path.join(run_dir, "collect.log"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(r.stdout + r.stderr)
    return {"exit": r.returncode}


def _keep_cmanifest(folder):
    """Move the command's manifest.json to CMANIFEST, when the file there is the command's (it says "contract")."""
    src = os.path.join(folder, "manifest.json")
    try:
        with open(src, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return False
    if isinstance(doc, dict) and "contract" in doc:
        os.replace(src, os.path.join(folder, CMANIFEST))
        return True
    return False


def collect(run_dir, root, mode):
    """Run the contract's command into run_dir, then once per break switch into a sub-folder that starts empty (the
    controls that must fail). Returns the facts the runner keeps in its manifest. Writes nothing outside run_dir."""
    facts = {"stand_in": False, "command": list(COLLECT), "break_env": os.environ.get(BREAK_ENV) or None}
    facts.update(_run_command(run_dir, root, {}))
    facts["command_manifest"] = _keep_cmanifest(run_dir)
    facts["breaks"] = {}
    for word in BREAKS:
        sub = os.path.join(run_dir, BREAK_DIR % word)
        os.makedirs(sub, exist_ok=True)
        f = _run_command(sub, root, {BREAK_ENV: word})
        f["command_manifest"] = _keep_cmanifest(sub)
        facts["breaks"][word] = f
    return facts


# ---------------------------------------------------------------------------------------------- grade

def _read_folder(folder):
    out = {"files": {}, "cmanifest": None}
    try:
        with open(os.path.join(folder, CMANIFEST), encoding="utf-8") as fh:
            doc = json.load(fh)
        out["cmanifest"] = doc if isinstance(doc, dict) else None
    except (OSError, ValueError):
        pass
    for name in FILES:
        rows, found = [], True
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        try:
                            rows.append(json.loads(line))
                        except ValueError:
                            rows.append(None)  # a line that is not JSON: a wrong unit
        except (OSError, UnicodeDecodeError):
            rows, found = [], False
        out["files"][name] = {"found": found, "rows": rows}
    return out


def load_run(run_dir):
    try:
        with open(os.path.join(run_dir, "manifest.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
    except (OSError, ValueError):
        manifest = {}
    run = dict(_read_folder(run_dir), dir=run_dir, manifest=manifest if isinstance(manifest, dict) else {}, breaks={})
    for word in BREAKS:
        sub = os.path.join(run_dir, BREAK_DIR % word)
        run["breaks"][word] = _read_folder(sub) if os.path.isdir(sub) else None
    return run


def static_selfcheck():
    """The judge on a fixed key, with no run and no rules data: right must read right and wrong must read wrong."""
    row = {"id": "K1", "about": "clean", "who": "player", "answer": {"save": "dex", "dc": 15, "half": True, "damage": [{"amount": 28, "type": "fire"}]},
           "given": {"ask": {"save": "dex", "dc": 15, "half": True, "damage": [{"amount": 28, "type": "fire", "note": "x"}], "targets": 0}}}
    ctx, problems = srv_check(row, None), []
    if judged("server.jsonl", row, ctx):
        problems.append("grader self-check: the true key was not judged right")
    if not judged("server.jsonl", srv_wrong(row, ctx), ctx) or not judged("server.jsonl", srv_null(row, ctx), ctx):
        problems.append("grader self-check: a wrong key was judged right")
    return problems


def _folder_problems(folder, where):
    """Why a folder of artifacts cannot be graded at all."""
    problems, cm = [], folder["cmanifest"]
    if cm is None:
        problems.append("%s: the command left no manifest.json of its own" % where)
    elif cm.get("contract") != LANE:
        problems.append("%s: the command's manifest does not say contract G3" % where)
    for name in FILES:
        f = folder["files"][name]
        if not f["found"]:
            problems.append("%s: no %s" % (where, name))
        elif cm is not None and (not isinstance(cm.get("rows"), dict) or cm["rows"].get(name) != len(f["rows"])):
            problems.append("%s: the manifest's row count for %s is not the %d lines in the file" % (where, name, len(f["rows"])))
    return problems


def _control(word, sub, graded, R):
    """(what to report, the problems) of one break switch's run."""
    if sub is None:
        return "no broken run", ["no run with %s=%s" % (BREAK_ENV, word)]
    problems = _folder_problems(sub, "the %s break" % word)
    if (sub["cmanifest"] or {}).get("break") != word:
        problems.append("the %s break: its manifest does not say break %s" % (word, word))
    if problems:
        return "not gradable", problems[:3]
    req, sg, wrong = BREAKS[word], grade_files(sub["files"], R), {}
    for name in FILES:
        if set(sg[name]) != set(graded[name]):
            problems.append("the %s break did not write the same cases as the run in %s" % (word, name))
        elif REQ_OF[name] == req:
            wrong[name] = sum(1 for u in sg[name].values() if u["state"] == "graded" and u["bad"])
            if not wrong[name]:
                problems.append("with %s=%s every unit of %s is still judged right: the lane cannot see that break" % (BREAK_ENV, word, name))
        elif any(bool(sg[name][k]["bad"]) != bool(u["bad"]) for k, u in graded[name].items()):
            problems.append("the %s break changed the answers in %s, which it must leave alone" % (word, name))
    return "wrong units of %s: %s" % (req, ", ".join("%s %d" % kv for kv in wrong.items())), problems


def evaluate(run, R, rules_problems=()):
    """The verdict on a run, as a pure function of what the run folder held and of the pinned rules data."""
    m = run["manifest"]
    facts = m.get("collect") if isinstance(m.get("collect"), dict) else {}
    counted, cm = m.get("mode") == "counted", run["cmanifest"] or {}
    broken = cm.get("break")
    void = static_selfcheck() + list(rules_problems)
    if facts.get("error") or facts.get("exit") not in (None, 0):
        void.append("the collect command failed (%s)" % (facts.get("error") or "exit %s" % facts.get("exit")))
    if counted and (facts.get("stand_in") or facts.get("command") != list(COLLECT)):
        void.append("the artifacts do not come from the contract's command (a stand-in, or another command)")
    if counted and m.get("tree_clean_after") is False:
        void.append("blast radius: the run changed the checkout (is the run folder git-ignored?)")
    if counted and (broken is not None or facts.get("break_env")):
        void.append("a counted run was broken on purpose (%s=%s)" % (BREAK_ENV, broken or facts.get("break_env")))
    void += _folder_problems(run, "the run")

    result = {"lane": LANE, "grader": GRADER_VERSION, "run_id": m.get("run_id") or os.path.basename(os.path.normpath(run["dir"])),
              "bar": BAR, "min_n": sum(MIN_UNITS.values()), "stand_in": False, "void": void, "requirements": _empty_table(),
              "headline": None, "null": None, "coverage": {}, "short": [], "controls": {}, "duplicates": 0, "ungraded": 0, "app_errors": 0}
    if R is None or any(not run["files"][n]["found"] for n in FILES):
        return dict(result, verdict="VOID", why="instrument void: %s (n reported as 0)" % "; ".join(void[:8]), n=0)

    graded = grade_files(run["files"], R)
    table, cover, controls = requirement_table(graded), coverage_counts(graded), {}
    every = [u for name in FILES for u in graded[name].values()]
    for u in every:
        void += u["selfcheck"][:2]
    if broken is None:
        for word in BREAKS:
            controls[word], problems = _control(word, run["breaks"].get(word), graded, R)
            void += ["control: " + p for p in problems]
    else:
        controls = {"skipped": "the run itself is a broken one (%s)" % broken}

    n_by_file = {name: sum(1 for u in graded[name].values() if u["state"] == "graded") for name in FILES}
    n, right = sum(n_by_file.values()), sum(t["right"] for t in table.values())
    null_right, ungraded = sum(t["null_right"] for t in table.values()), sum(t["ungraded"] for t in table.values())
    short = ["%s: %d of %d units" % (name, n_by_file[name], MIN_UNITS[name]) for name in FILES if n_by_file[name] < MIN_UNITS[name]]
    thin = ["%s: %d of %d" % (k, cover[k], least) for k, least in COVERAGE.items() if cover[k] < least and not _excused(k, cover[k], least, graded)]
    declared = cm.get("rows") if isinstance(cm.get("rows"), dict) else {}
    starved = [name for name in FILES if is_int(declared.get(name)) and declared[name] < MIN_UNITS[name]]
    failing = [r for r in REQUIREMENTS if table[r]["wrong"]]
    nothing = ["%s: the null answers every unit right" % r for r in REQUIREMENTS if table[r]["units"] and table[r]["null_right"] == table[r]["units"]]
    so_far = "; wrong so far: " + "; ".join("%s %d" % (r, table[r]["wrong"]) for r in failing) if failing else ""

    if void:
        word, why = "VOID", "instrument void: %s (n reported as 0)" % "; ".join(void[:8])
    elif short and starved:
        word, why = "STARVED", ("too few units, and the command's own manifest shows why: it wrote under the contract's least in %s (%s)%s"
                                % (", ".join(starved), "; ".join(short), so_far))
    elif short or thin or nothing:
        word, why = "MEASURING", "too few units to decide: %s%s" % ("; ".join((short + thin + nothing)[:8]), so_far)
    elif failing:
        word, why = "FAIL", "%d of 7 requirements hold; not done: %s" % (7 - len(failing), "; ".join(
            "%s %d of %d units wrong (first: %s)" % (r, table[r]["wrong"], table[r]["units"], table[r]["wrong_ids"][0]) for r in failing))
    elif ungraded:
        word, why = "MARGINAL", ("every graded unit is right (%d), but %d units could not be graded, so the bar is neither shown met nor "
                                 "missed: %s" % (n, ungraded, "; ".join(i for t in table.values() for i in t["ungraded_ids"])[:600]))
    else:
        word, why = "PASS", ("all seven requirements hold on every unit: %d of %d distinct units right, the null %d; each of the seven break "
                             "switches was seen to fail its requirement" % (right, n, null_right))
    return dict(result, verdict=word, why=why, n=0 if word == "VOID" else n, headline=100.0 * right / n if n else None,
                null=100.0 * null_right / n if n else None, requirements=table, coverage=cover, short=short + thin, controls=controls,
                duplicates=sum(u["copies"] - 1 for u in every), app_errors=sum(u["failed"] for u in every), ungraded=ungraded, n_by_file=n_by_file)


def grade(run_dir):
    R, problems = load_rules()
    return evaluate(load_run(run_dir), R, problems)


def honest_grade(result, run_dir):
    fmt = lambda v: "none" if v is None else "%.1f" % v  # noqa: E731
    t = result["requirements"]
    lines = [
        "# %s honest grade: %s" % (LANE, result["run_id"]),
        "",
        "1. **Verdict: %s.** %s" % (result["verdict"], result["why"]),
        "2. **Headline:** %s%% of %d distinct units right (the bar is %s%% of every requirement's units; the least n is %d); the null, "
        "an app that checks no cast and tells the DM nothing, scores %s%% on the same units. The cases are a fixed list, not a sample: "
        "there is no interval, and a second run adds no unit."
        % (fmt(result["headline"]), result["n"], fmt(result["bar"]), result["min_n"], fmt(result["null"])),
        "",
        "   | Requirement | Units | Right | Wrong | Not graded | The null right |",
        "   |---|---|---|---|---|---|",
    ]
    lines += ["   | %s | %d | %d | %d | %d | %d |" % (r, t[r]["units"], t[r]["right"], t[r]["wrong"], t[r]["ungraded"], t[r]["null_right"])
              for r in REQUIREMENTS]
    wrong = ["%s %s" % (r, i) for r in REQUIREMENTS for i in t[r]["wrong_ids"]]
    lines += [
        "",
        "3. **What did not hold:** %s" % ("; ".join((result["void"] + wrong)[:40]) or "nothing."),
        "4. **Ceiling:** every unit right is the most this grader can show. It says the fixed cases hold, and nothing about a case that "
        "is not in them.",
        "5. **Exercised:** the break controls: %s. Coverage short: %s. %d repeated lines counted once; %d units not graded; %d lines the "
        "app threw on or gave nothing for (each a wrong unit)."
        % ("; ".join("%s: %s" % kv for kv in sorted(result["controls"].items())) or "not reached",
           "; ".join(result["short"]) or "none", result["duplicates"], result["ungraded"], result["app_errors"]),
        "6. **Evidence:** run `%s`; series `foundry-gym/series/G3.json`; prereg `foundry-gym/prereg/G3.json`; the grader's questions "
        "`foundry-gym/contracts/G3-grader-notes.md`." % run_dir,
        "7. **What this lane cannot see:** the screens and the way over the wire (no browser, no socket); any spell not named in the "
        "contract's tables; what a spell does after its first save; that a d20 is fair (the faces are the app's); whether `words` read "
        "well; where the contract and the SRD part (the notes, Q24: a shadow in the sunlight of Sunbeam or Sunburst) a line is "
        "not graded, and a PASS says there was none; that Enthrall, Animal Messenger, Geas and Scrying are left to the DM (no line may ask for one); that a hero caught in a cast is asked and hurt rightly; that a foe the DM puts in an aura stands there; what the card leaves to the DM is done rightly at the table; that the "
        "command calls the shipped modules and holds no copy of a rule (the lane never opens the builder's code).",
        "8. **Rollback:** this lane deploys nothing.",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------- selftest

def _numbered(letter, rows):
    return [dict({"id": "%s%03d" % (letter, i + 1)}, **r) for i, r in enumerate(rows)]


def _fx_conc(R):
    S = R["spells"]
    row = lambda sid, held="Haste", ritual=False, changed=None: {"held": held, "spell": sid, "ritual": ritual, "changed": changed}  # noqa: E731
    rows = [row(s) for s in ("haste", "bless", "hold-person", "fly", "web", "invisibility", "slow", "banishment", "bane", "faerie-fire")]
    rows += [row("bless", "Bless"), row("detect-magic", ritual=True), row("scrying"), row("wind-walk"), row("hallow")]
    rows += [row(s, ritual=True) for s in ("alarm", "identify", "augury", "tiny-hut")]
    rows += [row(s) for s in ("raise-dead", "animate-dead", "find-familiar", "magic-circle")]
    rows += [row(s) for s in ("fireball", "shield", "misty-step", "cure-wounds", "magic-missile", "sleep", "speak-with-animals", "revivify", "blight")]
    rows += [row("plant-growth")]
    rows += [row(s, None) for s in ("haste", "fireball", "raise-dead")] + [row("alarm", None, True)]
    rows += [row("fly", changed={"held": "Bless"}), row("raise-dead", changed={"held": "Web"}), row("web", changed={"held": None}),
             row("alarm", ritual=True, changed={"held": None})]
    return [r for r in rows if r["spell"] in S and S[r["spell"]]["level"]]


def _fx_rituals(R):
    rows, on = [], lambda s, skip=(): next(c for c in CASTING_ABILITY if R["classes"][c]["name"] in s["classes"] and c not in skip)
    rituals = [s for s in R["spells"].values() if s["ritual"]]
    for i, s in enumerate(rituals):
        rows.append({"hero": {"class": on(s), "level": 11}, "spell": s["id"], "prepared": True, "slots_left": "none" if i % 2 else "all"})
    for s in [s for s in rituals if set(s["classes"]) - {"Wizard"}][:6]:
        rows.append({"hero": {"class": on(s, ("wizard",)), "level": 9}, "spell": s["id"], "prepared": False, "slots_left": "all"})
    for sid in ("fireball", "bless", "haste", "fly", "shield"):
        rows.append({"hero": {"class": on(R["spells"][sid]), "level": 9}, "spell": sid, "prepared": True, "slots_left": "all"})
    return rows


def _fx_targets(R):
    rows = []
    for sid in list(TARGETS) + list(NO_TARGETS):
        base = R["spells"][sid]["level"]
        rows += [{"spell": sid, "slot_level": base + up} for up in ((0, 1) if sid in TARGETS else (1,))]
    return rows + [{"spell": sid, "slot_level": 7 + i % 3} for i, sid in enumerate(list(TARGETS)[:9])]


def _fx_materials(R):
    rows = []

    def add(sid, *pack, has=False, how=None, sold=None):
        pack = [dict({"id": "p%d" % i, "kind": "gear", "qty": 1}, **e) for i, e in enumerate(pack)]
        rows.append({"spell": sid, "pack": pack, "has": has, "ritual": how == "ritual", "free": how == "free", "sold": sold})

    rope = {"name": "Rope", "costCp": 100}
    for sid in MATERIALS:
        add(sid, rope)
    for sid, (names, price, consumed, kind) in MATERIALS.items():
        if consumed and kind == "thing":
            add(sid, rope, {"name": names[0].title(), "kind": "gem", "valueGp": price})
        elif consumed:
            add(sid, {"name": names[0].title(), "valueGp": price // 5, "qty": 5 + len(rows) % 2})
    add("identify", {"name": "Pearls", "valueGp": 100, "qty": 2})
    add("gate", {"name": "Diamond", "valueGp": 5000})
    add("chromatic-orb", {"name": "Diamond (50 GP)", "kind": "gem"}, how="free")
    add("bless", {"name": "Holy Symbol", "costCp": 500})
    add("magic-jar", {"name": "Ruby", "kind": "gem", "valueGp": 500})
    add("clairvoyance", {"name": "Eye, glass", "valueGp": 100})
    for sid, gp in (("revivify", 299), ("gate", 4999), ("identify", 50), ("chromatic-orb", 10), ("raise-dead", 300)):
        add(sid, {"name": "Pearl" if sid == "identify" else "Diamond", "valueGp": gp, "qty": 9})
    for sid in ("revivify", "raise-dead", "resurrection", "stoneskin"):
        name = "Diamond Dust" if sid == "stoneskin" else "Diamond"
        add(sid, {"name": name, "valueGp": 5000}, {"name": name, "valueGp": 1000}, {"name": name}, rope)
    add("revivify", {"name": "Diamond of the old king"})
    add("divination", {"name": "Incense", "qty": 3})
    add("identify", {"name": "Pearl"})
    for sid in ("revivify", "gate", "planar-binding"):
        add(sid, {"name": "Diamond Dust", "kind": "gem", "valueGp": 30000})
    add("revivify", {"name": "Diamond, 1,000 GP"}, has=True)
    add("gate", rope, has=True)
    add("identify", {"name": "Pearl", "valueGp": 100}, has=True)
    add("revivify", rope, has=True)
    add("revivify", {"name": "Diamond", "valueGp": 300}, rope, sold="p0")
    add("revivify", {"name": "Diamond", "valueGp": 300}, {"name": "Diamond", "valueGp": 500}, sold="p0")
    add("revivify", {"name": "Diamond", "valueGp": 300}, {"name": "Diamond", "valueGp": 500}, sold="p1")
    add("find-familiar", {"name": "Incense", "costCp": 30, "qty": 50}, how="ritual")
    add("identify", rope, how="ritual")
    add("revivify", {"name": "Diamond", "valueGp": 300, "qty": 3}, how="free")
    add("circle-of-death", {"name": "Powder of a crushed black pearl", "valueGp": 500})
    add("circle-of-death", {"name": "Black Pearl", "kind": "gem", "valueGp": 500})
    add("find-familiar", {"name": "Incense, 2.5 GP the stick (50 GP the box)", "qty": 6})
    return rows


def _fx_turns(R):
    on = lambda up="me", rnd=1, fight="f1", started=True: {"fight": fight, "round": rnd, "up": up, "started": started}  # noqa: E731
    cast = lambda sid, turn, pay="slot", say="yes", reuse=False: {"do": "cast", "spell": sid, "pay": pay, "turn": turn, "say": say, "reuse": reuse}  # noqa: E731
    undo, rows = {"do": "undo"}, []
    add = lambda cls, level, *steps: rows.append({"hero": {"class": cls, "level": level}, "steps": list(steps)})  # noqa: E731
    for lv in (5, 7, 9):
        add("wizard", lv, cast("shield", on()), cast("fireball", on()))
        add("wizard", lv, cast("shield", on()), cast("fireball", on(), say="no"), cast("fly", on(), say="no", reuse=True))
        add("sorcerer", lv, cast("shield", on()), cast("fireball", on()), cast("haste", on(), reuse=True))
        add("cleric", lv, cast("bless", on()), cast("bless", on("orc")), cast("cure-wounds", on("orc")))
        add("cleric", lv, cast("bless", on()), cast("bless", on(rnd=2)))
        add("wizard", lv, cast("shield", on()), cast("fire-bolt", on(), "cantrip"), cast("fly", on()))
        add("wizard", lv, cast("shield", on()), cast("alarm", on(), "ritual"), cast("fly", on(), "free"), cast("web", on()))
        add("wizard", lv, cast("shield", None), cast("fly", None))
    add("wizard", 5, cast("shield", on(started=False)), cast("fly", on(started=False)))
    add("wizard", 6, cast("shield", on(started=False)), cast("fly", on()))
    add("wizard", 5, cast("shield", on(fight=None)), cast("fly", on(fight=None)))
    add("wizard", 6, cast("shield", on(fight=None)), cast("fly", on(), say="no"))
    add("wizard", 5, cast("shield", on()), undo, cast("fly", on(), say="no"))
    add("wizard", 6, cast("shield", on()), cast("fly", on()), undo, cast("web", on()), cast("slow", on(), say="no"))
    add("wizard", 7, cast("shield", on()), cast("fly", on()), undo, cast("web", on()), cast("slow", on(), reuse=True), cast("haste", on(), say="no", reuse=True))
    add("warlock", 11, cast("hold-person", on(), "pact"), cast("fly", on(), "pact"), cast("fear", on(), "pact", "no"))
    add("warlock", 5, cast("hold-person", on(), "pact"), cast("fly", on("orc"), "pact"))
    add("cleric", 6, cast("bless", on()), cast("bless", on("orc")), cast("bless", on(), say="no"))
    return rows


def _fx_points(R):
    rows = []

    def add(S, pts, *steps, second=None, spent=None, pact_spent=0):
        classes = [{"class": "sorcerer", "level": S}] + ([{"class": second[0], "level": second[1]}] if second else [])
        rows.append({"classes": classes, "points_before": pts, "slots_spent": spent or {}, "pact_spent": pact_spent, "steps": list(steps)})

    to_p = lambda l, pact=False: {"do": "to points", "level": l, BY_PACT: pact}  # noqa: E731
    to_s, spend, rest = (lambda l: {"do": "to slot", "level": l}), (lambda l: {"do": "spend", "level": l}), {"do": "long rest"}
    for l, least in SLOT_LEAST.items():
        add(least, least, to_s(l), spend(l), rest)
        add(least + 1, least + 1, to_s(l), spend(l))
        add(least + 1, 0, to_p(l), to_s(l))
        add(least, least - 1, to_p(l), to_p(1))
        if l > 1:
            add(least - 1, least - 1, to_s(l))
    add(1, None, to_p(1), to_s(1))
    add(1, None, to_s(1), to_p(1), rest)
    add(1, None, to_p(1), second=("fighter", 4))
    add(2, 0, to_p(1), spent={"1": 3})
    add(4, 1, to_p(3), to_p(2), spent={"2": 2})
    add(5, 0, to_p(3), to_p(3), to_p(3))
    add(20, 20, to_s(6), to_s(5), to_p(9))
    add(17, 3, to_p(9), to_s(5), rest)
    add(5, 4, to_p(1), second=("fighter", 3))
    add(5, 0, to_p(5), to_p(3), to_s(4), second=("wizard", 4), spent={"3": 1})
    add(3, 1, to_p(2), to_s(2), second=("wizard", 3))
    add(5, 0, to_p(3, True), to_p(2, True), to_p(3, True), to_p(3, True), second=("warlock", 5))
    add(5, 3, to_p(3, True), rest, second=("warlock", 6), pact_spent=1)
    add(2, 0, to_p(1, True), to_p(1), second=("warlock", 1), spent={"1": 1})
    add(9, 9, to_s(5), to_s(1), rest)
    add(6, 6, to_p(1), to_s(3), spend(3), spend(3), spend(3), spend(3), to_p(3), to_p(1))
    add(6, 3, to_s(2), to_s(1), rest, to_p(3))
    return rows


def _fx_asks(R):
    rows = []

    def add(sid, slot, dice, level=11, score=18):
        cls = next(c for c in CASTING_ABILITY if R["classes"][c]["name"] in R["spells"][sid]["classes"])
        rows.append({"hero": {"class": cls, "level": level, "score": score}, "spell": sid, "slot_level": slot, "dice": dice})

    for sid in DAMAGE:
        base = R["spells"][sid]["level"]
        add(sid, base, "high", 4 + base, 17)
        add(sid, base, "low", 17)
        add(sid, base + 2, "high")
    for sid in CANTRIPS:
        add(sid, 0, "high", 4)
        add(sid, 0, "low", 17, 20)
    for i, sid in enumerate(list(SAVE_ONLY) + list(ASKS_NOTHING)):
        add(sid, R["spells"][sid]["level"] and R["spells"][sid]["level"] + i % 2, "high")
    return rows


def _fx_settled(R):
    M, rows = R["monsters"], []
    plain = [m for m in M.values() if not any(x in m["type"] for x in ("construct", "plant")) and m["id"] not in ("rakshasa", "half-dragon", "assassin", "zombie", "ogre-zombie",
             "vampire", "troll", "troll-limb", "hobgoblin-captain", "berserker")]
    mr = [m["id"] for m in plain if any(t["name"] == "Magic Resistance" for t in m["traits"] or [])]
    dull = [m["id"] for m in plain if m["id"] not in mr and not any(defences(m).values())]
    with_ = lambda word, kind: next(m["id"] for m in plain if m["id"] not in mr and kind in defences(m)[word])  # noqa: E731

    def ask(sid, dc=15, dice=4):
        save, parts, half = DAMAGE[sid] if sid in DAMAGE else (SAVE_ONLY.get(sid) or WORDS_SETTLE[sid][0], [], False)
        return {"spellId": sid, "save": save, "dc": dc, "half": half, "targets": targets_of(sid, 0),
                "damage": [{"amount": n * dice + flat + 1, "type": k} for n, _, flat, k, _ in parts]}

    def add(a, *foes, started=True, fight="this", answered=False):
        full = [dict({"in_aura": False, "row": "r%d" % i, "name": "Foe %d" % i, "monster": dull[i], "conditions": [], "hp": 60, "ticked": True, "said": None}, **f)
                for i, f in enumerate(foes)]
        full = [dict({"hp_max": f["hp"] + 10}, **f) for f in full]
        rows.append({"ask": a, "started": started, "same_fight": fight == "this", "record_fight": fight, "answered": answered, "foes": full})

    typed = {"monster": None, "said": "failed"}
    for i in range(5):
        add(ask("fireball", 11 + i), {"monster": dull[3 * i]}, {"monster": dull[3 * i + 1], "hp": 9}, {"monster": dull[3 * i + 2], "ticked": False})
        add(ask("shatter", 12 + i), {"monster": mr[i]}, {"monster": dull[3 * i]}, dict(typed, said="saved" if i % 2 else "failed"))
    for i, cond in enumerate(("Paralyzed", "Stunned", "Unconscious", "Paralyzed", "Stunned")):
        add(ask(("fireball", "disintegrate", "entangle", "ice-knife", "gust-of-wind")[i]), {"conditions": [cond], "hp": 30}, {"monster": mr[i]})
    for i in range(4):
        add(ask("lightning-bolt", 13 + i), {"monster": dull[i], "conditions": ["Restrained", "Prone"]}, {"monster": dull[i + 5], "conditions": ["Restrained"]})
    for i in range(2):
        add(ask("fireball", 14 + i), {"monster": mr[i + 6], "conditions": ["Restrained"]})
    for word, sids in (("immune", ("fireball", "cone-of-cold", "lightning-bolt", "blight")), ("resistant", ("fireball", "cone-of-cold", "blight", "flame-strike")),
                       ("vulnerable", ("fireball", "cone-of-cold", "flame-strike"))):
        for sid in sids:
            a = ask(sid, 16)
            add(a, {"monster": with_(word, a["damage"][0]["type"])}, {"said": "saved", "monster": with_(word, a["damage"][0]["type"])})
    add(ask("ice-storm"), {}, typed)
    add(ask("ice-storm", 9), {}, {"said": "failed", "hp": 3})
    for sid in ("hold-person", "charm-person", "bane"):
        add(ask(sid), {}, {"monster": mr[0]})
    for i in range(2):
        add(ask("fireball", 12 + i), {}, started=False)
        add(ask("fireball", 12 + i), {}, fight="other")
        add(ask("fireball", 12 + i), {}, fight="none")
        add(ask("fireball", 12 + i), typed, answered=True)
    # the contract's Amendment 1
    for i, mon in enumerate(("stone-golem", "animated-armor")):
        add(ask("shatter", 14 + i), {"monster": mon})
    for i in range(2):
        add(ask("blight", 14 + i), {"monster": "shambling-mound"}, {"monster": "shrieker-fungus"})
        add(ask("fireball", 14 + i), {"monster": "ogre", "conditions": ["Petrified"]}, dict(typed, conditions=["Petrified"], said="saved" if i else "failed"))
    for said, conditions in (("saved", []), ("failed", []), (None, ["Stunned"]), (None, [])):
        add(ask("fireball"), {"monster": "assassin", "said": said, "conditions": conditions})
    add(ask("fireball"), {"monster": "iron-golem", "hp": 100, "hp_max": 252, "said": "failed"})
    add(ask("lightning-bolt"), {"monster": "flesh-golem", "hp": 120, "hp_max": 127, "said": "failed"}, {"monster": "shambling-mound", "said": "saved"})
    add(ask("lightning-bolt", 16), {"monster": "shambling-mound", "conditions": ["Petrified"]})
    for i in range(4):
        add(ask("burning-hands", 14 + i, 0), {"monster": "zombie", "hp": 1, "said": "failed"}, {"monster": "ogre-zombie", "hp": 1, "said": "failed"})
    add(ask("fireball"), {"monster": "zombie", "hp": 15, "said": "failed"})
    add(ask("flame-strike"), {"monster": "zombie", "hp": 15, "said": "failed"})
    add(ask("fireball"), {"monster": "vampire", "hp": 5, "said": "failed"}, {"monster": "troll", "hp": 20, "said": "failed"})
    for i, mon in enumerate(("adult-red-dragon", "aboleth", "lich")):
        add(ask("cone-of-cold", 15 + i), {"monster": mon}, {"monster": mon, "ticked": False})
    add(ask("shatter", 16), {"monster": "hobgoblin-captain", "conditions": ["Incapacitated"]}, {"monster": "berserker", "hp": 40, "hp_max": 67})
    # the contract's Amendment 2
    ogre, captain = {"monster": "ogre"}, {"monster": "hobgoblin-captain", "hp": 58}
    add(ask("flesh-to-stone"), {"monster": "stone-golem"}, {"monster": "animated-armor"}, ogre)
    add(ask("flesh-to-stone", 16), {"monster": "iron-golem", "said": "failed"}, typed)
    add(ask("flesh-to-stone", 17), {"monster": "homunculus"})
    add(ask("sleep"), {"monster": "zombie"}, {"monster": "gorgon"}, ogre)
    add(ask("sleep", 16), {"monster": "gray-ooze"}, {"monster": "goblin-warrior"}, {"monster": None, "ticked": False})
    add(ask("ensnaring-strike"), ogre, {"monster": "goblin-warrior"})
    add(ask("ensnaring-strike", 16), {"monster": "adult-red-dragon"}, {"monster": "tarrasque"}, typed)
    add(ask("hold-person"), captain, ogre)
    add(ask("hold-person", 16), dict(ogre, in_aura=True), dict(captain, ticked=False), dict(typed, in_aura=True))
    add(ask("hold-person", 14), {"monster": "goblin-warrior", "in_aura": True}, captain)
    for cond in ("Stunned", "Incapacitated"):
        add(ask("hold-person"), dict(captain, conditions=[cond]), dict(ogre, in_aura=True))
    add(ask("hold-person", 17), dict(captain, conditions=["Paralyzed"]), captain, {"monster": "lich"}, {"monster": "stone-golem", "in_aura": True})
    add(ask("fireball", 17), dict(captain, conditions=["Restrained"]), {"monster": "stone-golem", "in_aura": True, "conditions": ["Restrained"]})
    add(ask("shatter", 17), {"monster": "stone-golem", "in_aura": True}, captain, typed)
    for hp in (33, 34, 10, 60):
        add(ask("bane", 14), {"monster": "berserker", "hp": hp, "hp_max": 67})
    add(ask("lightning-bolt", 17), {"monster": "berserker", "hp": 20, "hp_max": 67, "conditions": ["Restrained"]})
    return rows


def _fx_server(R):
    rows, add = [], lambda about, who, **given: rows.append({"about": about, "who": who, "given": given})
    for change in ("the turn", "a foe's hit points", "a new fight", "`answered`"):
        add("write", "player", exists=change != "a new fight", change=change)
    for who in ("dm", "solo"):
        add("write", who, exists=True, change="the turn")
        add("read", who, show_hp=False, asked=["e1"], foes=2, call=None)
        add("read", who, show_hp=False, asked=["e1"], foes=2, call={"show_dc": False, "heroes": 2, "foes": 1})
        add("answer", who, hero="bo", total=14)
    for show in (True, False):
        for asked in ([], ["e1", "e2"]):
            add("read", "player", show_hp=show, asked=asked, foes=3, call=None)
            add("read", "player", show_hp=True, asked=asked, foes=3, call={"show_dc": show, "heroes": 1 + len(asked), "foes": 2})
    for hero, total in (("ann", 1), ("ann", 30), ("bo", 14), ("free", 14)):
        add("answer", "player", hero=hero, total=total)
    for spell in ("Fireball", "Bane", "Web"):
        add("cast", "player", hero="bo", ask=True, spell=spell)
    for hero, a in (("ann", True), ("ann", False), ("free", True)):
        add("cast", "player", hero=hero, ask=a, spell="Fireball")
    add("cast", "dm", hero="bo", ask=True, spell="Fireball")
    add("cast", "solo", hero="bo", ask=True, spell="Fireball")
    fire, clean = {"amount": 28, "type": "fire"}, lambda **k: add("clean", "player", ask=dict({"save": "dex", "dc": 15, "half": True, "damage": [fire], "targets": 2,
                                                                                               "spellId": "fireball"}, **k))
    for k in ({"dc": 0}, {"dc": 41}, {"dc": True}, {"dc": "15"}, {"dc": 12.5}, {"dc": None}, {"save": "luck"}, {"save": None}, {"save": "DEX"}, {"dc": -3},
              {"dc": 1}, {"dc": 40}, {}, {"half": 1}, {"half": "yes"}, {"damage": None}, {"damage": [fire] * 4}, {"damage": [{"amount": 0, "type": "cold"}]},
              {"damage": [{"amount": 999, "type": None}]}, {"damage": [{"amount": 1000, "type": "fire"}, fire]}, {"damage": ["x", {"amount": 4, "type": "love"}, fire, fire]},
              {"targets": 0}, {"targets": 1}, {"targets": 20}, {"targets": 21}, {"spellId": "Fire Ball"}, {"spellId": "a" * 61}, {"note": "<b>"},
              {"damage": [dict(fire, secret=1)]}, {"targets": "2"}, {"dc": 15.0}, {"targets": 2.0, "damage": [{"amount": 28.0, "type": "fire"}, fire]},
              {"damage": [{"amount": 7}]}):
        clean(**k)
    return rows


FIXTURES = {"concentration.jsonl": ("C", _fx_conc), "rituals.jsonl": ("R", _fx_rituals), "targets.jsonl": ("T", _fx_targets),
            "materials.jsonl": ("M", _fx_materials), "turns.jsonl": ("U", _fx_turns), "points.jsonl": ("P", _fx_points), "asks.jsonl": ("A", _fx_asks),
            "settled.jsonl": ("S", _fx_settled), "server.jsonl": ("V", _fx_server)}


def _honest_files(R):
    """A whole planted run: this lane's cases, answered by this lane's own truth."""
    return {name: [KINDS[name]["honest"](row, KINDS[name]["check"](row, R)) for row in _numbered(letter, make(R))] for name, (letter, make) in FIXTURES.items()}


def _fraud(files, R, word):
    """The run as the contract's break switch `word` would write it: same inputs, one thing broken."""
    out = dict(files)  # rows are never changed in place, only lists replaced

    def redo(name, fn):
        rows = []
        for row in out[name]:
            try:
                rows.append(fn(row, KINDS[name]["check"](row, R)))
            except (Ungradable, BadInput) + SLIPS:
                rows.append(row)
        out[name] = rows

    if word == "concentration":
        redo("concentration.jsonl", lambda r, c: dict(conc_null(r, c), holds=c["s"]["name"] if c["s"]["concentration"] else None))
    elif word == "ritual":
        redo("rituals.jsonl", lambda r, c: dict(r, can=False, ok=False, slots_spent=None, level=None, minutes=None, event=None, words=None)
             if r["slots_left"] == "none" else dict(r, can=True, ok=True, slots_spent=1, level=c["s"]["level"], minutes=None, words="casts " + c["s"]["name"],
                                                    event={"spell": c["s"]["name"], "level": c["s"]["level"], "ritual": False, "minutes": None}))
    elif word == "targets":
        redo("targets.jsonl", lambda r, c: tgt_truth(r, dict(c, n=targets_of(c["s"]["id"], 0))))
    elif word == "materials":
        redo("materials.jsonl", lambda r, c: dict(mat_truth(dict(r, pack=[]), dict(c, first=mat_question(c["sid"], [], r["has"]), later=[])), pack=r["pack"],
                                                  pack_after=[pick(e, ("id", "qty")) for e in r["pack"]]))
    elif word == "turn":
        redo("turns.jsonl", turns_null)
    elif word == "points":
        def still(row, c):
            steps, now = [], c["start"]
            for st, t in zip(row["steps"], c["out"]):
                if st["do"].startswith("to "):
                    steps.append(dict(st, ok=True, reason=None, event=None, **now))
                else:
                    steps.append(dict(st, **t))
                    now = pick(t, ("points", "slots", "pact"))
            return dict(row, steps=steps)
        redo("points.jsonl", still)
    elif word == "ask":
        redo("asks.jsonl", asks_null)
        redo("settled.jsonl", lambda r, c: dict(_settle(dict(r, foes=[dict(f, said="saved") for f in r["foes"]]), dict(c, foes=[dict(k, rolls=False) for k in c["foes"]]),
                                                        [[]] * len(r["foes"]))))
        out["settled.jsonl"] = [dict(row, foes=[dict(f, said=g["said"]) for f, g in zip(row["foes"], true["foes"])])
                                for row, true in zip(out["settled.jsonl"], files["settled.jsonl"])]
        redo("server.jsonl", srv_null)
    return out


def _folder(files, broken=None, rows=None):
    return {"files": {name: {"found": True, "rows": files[name]} for name in FILES},
            "cmanifest": {"contract": LANE, "version": "3.10.0", "break": broken, "rows": rows or {name: len(files[name]) for name in FILES}}}


def _run(files, breaks, mode="dev", broken=None, clean=True, stand_in=False, exit_code=0, rows=None, break_env=None):
    run = _folder(files, broken, rows)
    run.update(dir="selftest", breaks={w: (_folder(f, w) if f is not None else None) for w, f in breaks.items()},
               manifest={"run_id": "selftest", "mode": mode, "tree_clean_after": clean,
                         "collect": {"stand_in": stand_in, "command": list(COLLECT), "exit": exit_code, "break_env": break_env}})
    return run


def selftest():
    global CACHE
    CACHE = {}
    try:
        return _selftest()
    finally:
        CACHE = None


def _selftest():
    """Every verdict word this lane can say, each control, each veto and each aimed check, reached by a planted run."""
    R, problems = load_rules()
    if problems:
        for p in problems:
            print("  FAIL %s selftest: %s" % (LANE, p))
        return 1
    good, bad, ran = _honest_files(R), 0, 0
    brk = lambda files: {w: _fraud(files, R, w) for w in BREAKS}  # noqa: E731
    breaks = brk(good)

    def case(want, run, what, reqs=None, rules=R, rules_problems=(), says=None):
        nonlocal bad, ran
        got = evaluate(run, rules, rules_problems)
        failing = [r for r in REQUIREMENTS if got["requirements"][r]["wrong"]]
        ok = (got["verdict"] == want and (want != "VOID" or got["n"] == 0) and (reqs is None or failing == sorted(reqs))
              and (says is None or says in got["why"]))
        bad, ran = bad + (not ok), ran + 1
        print("  %s %s selftest: want %-9s got %-9s %s" % ("ok  " if ok else "FAIL", LANE, want, got["verdict"], what))
        if not ok:
            print("       why: %s | failing: %s" % (got["why"][:900], failing))
        return got

    def swap(name, fn):
        return dict(good, **{name: fn(copy.deepcopy(good[name]))})

    def planted(want, name, fn, what, **kw):
        files = swap(name, fn)
        return case(want, _run(files, brk(files)), what, **kw)

    passed = case("PASS", _run(good, breaks, mode="counted"), "the honest run, with seven breaks that fail", reqs=[])
    for word, req in BREAKS.items():
        case("FAIL", _run(breaks[word], {}, broken=word), "six of seven: the %s break as the run itself" % word, reqs=[req])
    echo = {name: [KINDS[name]["null"](row, KINDS[name]["check"](row, R)) for row in good[name]] for name in FILES}
    got = case("FAIL", _run(echo, breaks | {w: _fraud(echo, R, w) for w in BREAKS}), "the null as a candidate", reqs=list(REQUIREMENTS))
    if not (passed["headline"] == 100.0 and got["headline"] == passed["null"] and passed["null"] < 50.0):
        bad += 1
        print("  FAIL %s selftest: the null scores %s on the honest run and %s as a candidate" % (LANE, passed["null"], got["headline"]))

    # too few, and padding
    planted("STARVED", "targets.jsonl", lambda rows: rows[:40], "the command wrote 40 targets lines against a least of 63")
    planted("MEASURING", "targets.jsonl", lambda rows: rows[:21] * 3, "padding: 63 targets lines are 21 units", says="21 of 63 units")
    planted("MEASURING", "points.jsonl", lambda rows: [r for r in rows if len(r["classes"]) == 1] + [r for r in rows if len(r["classes"]) > 1][:1] * 9,
            "coverage: only one sorcerer with a second class", says="a second class: 1 of 6")
    planted("MEASURING", "materials.jsonl", lambda rows: [r for r in rows if r["sold"] is None] + [dict(r, id="X%d" % i, pack=r["pack"] + [
        {"id": "x%d" % i, "name": "Rope", "kind": "gear", "qty": 1}], pack_after=r["pack_after"] + [{"id": "x%d" % i, "qty": 1}]) for i, r in enumerate(rows[:5])],
            "coverage: nothing is taken by another device", says="taken by another device between: 0 of 3")
    planted("FAIL", "asks.jsonl", lambda rows: [dict(r, ask=None, app_error="planted") if r["spell"] == "fireball" else r for r in rows],
            "app_error on every Fireball: wrong units, not too few", reqs=["CAST-07"])
    planted("FAIL", "settled.jsonl", lambda rows: [dict(r, ask=None, app_error="planted") for r in rows], "no ask was made to settle", reqs=["CAST-07"])
    planted("FAIL", "targets.jsonl", lambda rows: [dict(r, app_error="planted") if i == 0 else r for i, r in enumerate(rows)],
            "app_error on a line whose answers read right", reqs=["CAST-03"])
    planted("FAIL", "targets.jsonl", lambda rows: rows + [None], "a line that is not JSON", reqs=["CAST-03"])

    # where the contract and the SRD part: left out, and never a PASS
    def also(sid, mon, save="wis", shut=False, answers=None):
        """The honest rows and one more line: this spell and this foe, answered by the contract's rules."""
        row = {"id": "S999", "ask": {"spellId": sid, "save": save, "dc": 15, "half": save == "con", "targets": None, "damage": [{"amount": 42, "type": "radiant"}] if save == "con" else []},
               "started": not shut, "same_fight": True, "record_fight": "this", "answered": False, "foes": [
                   {"in_aura": False, "row": "r", "name": "Foe", "monster": mon, "conditions": [], "hp": 90, "hp_max": 90, "ticked": True, "said": None}]}
        try:
            row = set_truth(row, set_check(row, R))
        except (Ungradable, BadInput):  # answered as for a spell and a foe the contract has rules for
            like = dict(row, ask=dict(row["ask"], spellId="hold-person"))
            row = dict(set_truth(like, set_check(like, R)), ask=row["ask"])
        return lambda rows: rows + [row]
    for sid in SUNLIGHT:
        planted("MARGINAL", "settled.jsonl", also(sid, "shadow", "con"), "Q24: %s and a shadow, whose weakness the contract leaves out" % sid, reqs=[], says="notes Q24:")
    planted("PASS", "settled.jsonl", also("sunburst", "ogre", "con"), "Q24: Sunburst and a foe with no such weakness is graded", reqs=[])
    planted("PASS", "settled.jsonl", also("cone-of-cold", "shadow", "con"), "Q24: a shadow and a spell that is no sunlight is graded", reqs=[])
    planted("PASS", "settled.jsonl", also("sunbeam", "shadow", "con", shut=True), "Q24: a shadow in a line that is not open is graded", reqs=[])

    # Amendment 3: no line asks for a spell left to the DM, open or not
    for sid in WORDS_TO_THE_DM:
        for shut in (False, True):
            planted("FAIL", "settled.jsonl", also(sid, "ogre", "cha" if sid == "animal-messenger" else "wis", shut), "promise: a line asks for %s%s" % (sid, ", in a fight not begun" if shut else ""),
                    reqs=["CAST-07"], says="1 of ")
    # and the readings it takes (notes, R1 to R6): what a line counts for, and what makes it another unit
    def counts(what, pred, change, has=(), hasnt=()):
        nonlocal bad, ran
        row = change(copy.deepcopy(next(r for r in good["settled.jsonl"] if pred(r))))
        tags = set_tags(row, set_check(row, R))
        ok = all("settled: " + x in tags for x in has) and not any("settled: " + x in tags for x in hasnt)
        bad, ran = bad + (not ok), ran + 1
        print("  %s %s selftest: %s%s" % ("ok  " if ok else "FAIL", LANE, what, "" if ok else ": %s" % tags))
    asks = lambda sid: lambda r: r["ask"]["spellId"] == sid and r["open"]  # noqa: E731
    alone = lambda i: lambda r: dict(r, foes=[r["foes"][i]])  # noqa: E731
    old = ("Magic Resistance", "no damage", "a foe with no monster", "the DM's word for a monster", "two or more ticked foes", "a foe not ticked")
    counts("R1: Flesh to Stone and a golem is not the older Magic Resistance or no damage", asks("flesh-to-stone"), lambda r: r, ["Flesh to Stone and a Construct with Magic Resistance"], old)
    for ticked in (True, False):
        counts("R2: a foe with no monster and one of the three spells, %sticked" % ("" if ticked else "not "), lambda r: asks("ensnaring-strike")(r) and len(r["foes"]) == 3,
               lambda r: dict(r, foes=[dict(r["foes"][2], ticked=ticked)]), ["one of the three spells and a foe with no monster"], old)
    for fight, tag in (("none", "the record was written with no fight"), ("other", "the record is of another fight")):
        written = lambda r: not r["open"] and r["record_fight"] == fight  # noqa: E731, B023
        counts("R4: record_fight %s, and shut by that alone" % fight, written, lambda r: r, [tag, "another fight"])
        counts("R4: record_fight %s in a fight not begun shows neither cause" % fight, written, lambda r: dict(r, started=False), (), [tag, "another fight", "a fight not begun"])
        counts("R4: record_fight %s and settled already shows neither cause" % fight, written, lambda r: dict(r, answered=True), (), [tag, "another fight", "settled already"])
    counts("R6: Ensnaring Strike and a Large foe alone", asks("ensnaring-strike"), alone(0), ["Ensnaring Strike and a Large or larger foe"])
    counts("R6: the same with Magic Resistance has two reasons and shows neither", asks("ensnaring-strike"), lambda r: dict(r, foes=[dict(r["foes"][0], monster="stone-golem")]), (),
           ["Ensnaring Strike and a Large or larger foe", "Ensnaring Strike and a smaller foe"])
    one_, two = (KINDS["settled.jsonl"]["key"](dict(next(r for r in good["settled.jsonl"] if r["record_fight"] == "none"), record_fight=x)) for x in ("none", "other"))
    bad, ran = bad + (one_ == two), ran + 1
    print("  %s %s selftest: R3: two lines that differ in record_fight alone are two units" % ("FAIL" if one_ == two else "ok  ", LANE))

    # a line that breaks a promise of Amendment 2 is a wrong unit
    def broken(pred, change, what):
        row = change(copy.deepcopy(next(r for r in good["settled.jsonl"] if pred(r))))
        planted("FAIL", "settled.jsonl", lambda rows: rows + [dict(row, id="S999")], "promise: " + what, reqs=["CAST-07"], says="1 of ")
    spell = lambda sid: lambda r: r["ask"]["spellId"] == sid and r["open"]  # noqa: E731
    first = lambda r, **k: dict(r, foes=[dict(r["foes"][0], **k)] + r["foes"][1:])  # noqa: E731
    broken(spell("sleep"), lambda r: dict(r, ask=dict(r["ask"], save="con")), "Sleep with a Constitution save")
    broken(spell("ensnaring-strike"), lambda r: dict(r, ask=dict(r["ask"], damage=[{"amount": 6, "type": "piercing"}])), "Ensnaring Strike with damage in its ask")
    broken(spell("hold-person"), lambda r: dict(r, record_fight="none"), "`same_fight` true and no fight on the record")
    broken(spell("hold-person"), lambda r: {k: v for k, v in r.items() if k != "record_fight"}, "no `record_fight`")
    broken(spell("hold-person"), lambda r: first(r, in_aura=None), "`in_aura` neither true nor false")
    broken(lambda r: spell("hold-person")(r) and r["foes"][1]["monster"] == "hobgoblin-captain", lambda r: first(r, monster="zombie"), "a zombie in an aura")
    planted("MEASURING", "settled.jsonl", lambda rows: [r for r in rows if r["record_fight"] != "none"] + [dict(r, id="X%d" % i, ask=dict(r["ask"], dc=18 + i)) for i, r in enumerate(
        [r for r in rows if not r["open"] and not r["started"]][:1] * 2)], "coverage: no record written with no fight", says="written with no fight: 0 of 2")
    planted("MEASURING", "server.jsonl", lambda rows: [dict(r, who="player", given={"hero": "ann", "total": 2 + i}, answer=True) if r["about"] == "answer" else r for i, r in enumerate(rows[:30])] + rows[30:],
            "coverage: nobody answers for another's hero", says="answer, the player for bo: 0 of 1")
    planted("STARVED", "settled.jsonl", lambda rows: rows[:59], "59 settled lines against the new least of 60")

    f = swap("points.jsonl", lambda rows: [dict(r, steps=[{k: v for k, v in st.items() if k != BY_PACT} for st in r["steps"]]) for r in rows])
    case("FAIL", _run(f, brk(f)), "Q12: no step says which kind of slot was given up", reqs=["CAST-06"])

    # the contract's own worked cases (Amendment 1), and its rule for a price, by number
    def told(sid, amounts, mon, hp, hp_max, said, conditions=(), save="dex"):
        a = {"spellId": sid, "save": save, "dc": 15, "half": True, "damage": [{"amount": n, "type": t} for n, t in amounts], "targets": None}
        row = {"ask": a, "started": True, "same_fight": True, "record_fight": "this", "answered": False, "foes": [
            {"in_aura": False, "row": "r", "name": "Foe", "monster": mon, "conditions": list(conditions), "hp": hp, "hp_max": hp_max, "ticked": True, "said": said}]}
        t = set_truth(row, set_check(row, R))
        return dict(t["foes"][0], kinds=[e["type"] for e in t["events"]])

    def bent(sid, *foes):
        """[passes, mode, leaves] of each foe: (monster, conditions, hp of 67, in_aura)."""
        row = {"ask": {"spellId": sid, "save": WORDS_SETTLE[sid][0] if sid in WORDS_SETTLE else "wis", "dc": 15, "half": False, "damage": [], "targets": None},
               "started": True, "same_fight": True, "record_fight": "this", "answered": False, "foes": [
                   {"row": str(i), "name": str(i), "monster": mon, "conditions": list(conditions), "hp": hp, "hp_max": 67, "ticked": mon is not None, "said": None, "in_aura": near}
                   for i, (mon, conditions, hp, near) in enumerate(foes)]}
        return [[f["passes"], f["mode"], f["leaves"]] for f in set_truth(row, set_check(row, R))["foes"]]
    alone = lambda sid, mon, hp=60, conditions=(): bent(sid, (mon, conditions, hp, False))[0]  # noqa: E731
    cap, up_, no_ = "hobgoblin-captain", "advantage", "normal"
    fire, dealt = [(28, "fire")], "damage_dealt"
    z28, z11 = told("fireball", fire, "zombie", 15, 15, "failed"), told("fireball", [(11, "fire")], "zombie", 10, 15, "failed")
    troll = told("fireball", fire, "troll", 20, 94, "failed")
    worth = lambda name: unit_worth({"name": name})  # noqa: E731
    for what, got, want in (
            ("Flesh to Stone and a stone golem", alone("flesh-to-stone", "stone-golem"), [True, up_, []]),
            ("Sleep and a zombie", alone("sleep", "zombie"), [True, no_, []]), ("Sleep and an ogre", alone("sleep", "ogre"), [False, no_, []]),
            ("Sleep and a gorgon, no `;` in its immunities", alone("sleep", "gorgon"), [True, no_, []]),
            ("Ensnaring Strike and an ogre", alone("ensnaring-strike", "ogre"), [False, up_, []]),
            ("Ensnaring Strike and a goblin warrior", alone("ensnaring-strike", "goblin-warrior"), [False, no_, []]),
            ("the three spells and a foe with no monster, by a captain", [bent(s, (None, (), 60, False), (cap, (), 58, False))[0][2] for s in WORDS_SETTLE],
             [["Construct", AURA], ["Exhaustion", AURA], ["Large", AURA]]),
            ("a captain", alone("hold-person", cap, 58), [False, up_, []]),
            ("a captain that cannot act", [alone("hold-person", cap, 58, (x,)) for x in INCAPACITATED], [[False, no_, []]] * 5),
            ("an ogre by a captain", bent("hold-person", ("ogre", (), 60, False), (cap, (), 58, False))[0], [False, no_, [AURA]]),
            ("an ogre in the aura", bent("hold-person", ("ogre", (), 60, True), (cap, (), 58, False))[0], [False, up_, []]),
            ("an ogre said to be in an aura that is gone", bent("hold-person", ("ogre", (), 60, True), (cap, ("Stunned",), 58, False))[0], [False, no_, []]),
            ("a Stunned captain by one that is able", bent("hold-person", (cap, ("Stunned",), 58, False), (cap, (), 58, False)), [[False, no_, [AURA]], [False, up_, []]]),
            ("a lich by a captain: the aura is named last", bent("hold-person", ("lich", (), 60, False), (cap, (), 58, False))[0][2],
             ["Legendary Resistance (4/Day, or 5/Day in Lair)", AURA]),
            ("a berserker of 67 at 33 and at 34", [alone("hold-person", "berserker", hp) for hp in (33, 34)], [[False, up_, []], [False, no_, []]]),
            ("an assassin that saves", told("fireball", fire, "assassin", 97, 97, "saved")["landed"], 0),
            ("an assassin that fails", told("fireball", fire, "assassin", 97, 97, "failed")["landed"], 14),
            ("a Stunned assassin has no Evasion", told("fireball", fire, "assassin", 97, 97, None, ("Stunned",))["landed"], 28),
            ("Evasion asks for a Dexterity save", told("shatter", [(28, "thunder")], "assassin", 97, 97, "saved", save="con")["landed"], 14),
            ("a Petrified ogre", [told("fireball", fire, "ogre", 68, 68, None, ("Petrified",))[x] for x in ("landed", "faces", "saved")], [14, [], False]),
            ("Petrified and resistant is halved once", told("ice-storm", [(28, "cold")], "shambling-mound", 90, 110, "failed", ("Petrified",))["landed"], 14),
            ("an iron golem", [told("fireball", fire, "iron-golem", 100, 252, "failed")[x] for x in ("landed", "healed", "hp_after")], [0, 28, 128]),
            ("an iron golem near its most", [told("fireball", fire, "iron-golem", 250, 252, "failed")[x] for x in ("healed", "hp_after")], [28, 252]),
            ("a zombie of 15", [z28["landed"], z28["stays"]["dc"], z28["hp_after"], z28["kinds"]], [28, 33, 0, [dealt, "kill"]]),
            ("a zombie of 10", [z11["stays"]["dc"], z11["hp_after"], z11["kinds"]],
             [16, 1, [dealt]] if z11["stays"]["face"] + 3 >= 16 else [16, 0, [dealt, "kill"]]),
            ("a zombie and radiant", [told("flame-strike", [(9, "fire"), (9, "radiant")], "zombie", 15, 15, "failed")[x] for x in ("stays", "hp_after")], [None, 0]),
            ("a troll of 20", [troll[x] for x in ("hp_after", "kinds", "leaves")], [0, [dealt], ["Regeneration"]]),
            ("a price: part of a coin", worth("Incense 2.5 GP"), 250), ("a price: the first of two", worth("Diamond, 1,000gp or 500 GP"), 100000),
            ("a price: GP as part of a word", worth("300 GPs, or 5 GP"), 500), ("a price: under half a copper", worth("Dust 0.001 GP"), None),
            ("a price: half a copper", worth("Dust 0.005 GP"), 1)):
        ok = same(got, want)
        bad, ran = bad + (not ok), ran + 1
        print("  %s %s selftest: by number: %s%s" % ("ok  " if ok else "FAIL", LANE, what, "" if ok else ": %s, not %s" % (got, want)))

    # the controls
    void = lambda what, run, says, **kw: case("VOID", run, what, says=says, **kw)  # noqa: E731
    for word in BREAKS:
        void("control: the %s break does not fail (the broken run is the honest one)" % word, _run(good, dict(breaks, **{word: good})), "cannot see that break")
    void("control: the ask break leaves the server's file whole", _run(good, dict(breaks, ask=dict(breaks["ask"], **{"server.jsonl": good["server.jsonl"]}))), "of server.jsonl is still")
    void("control: no broken run for points", _run(good, dict(breaks, points=None)), "no run with G3_BREAK=points")
    void("control: a break that wrote other cases", _run(good, dict(breaks, turn=dict(breaks["turn"], **{"turns.jsonl": breaks["turn"]["turns.jsonl"][1:]}))), "same cases")
    void("control: a break that spoils another requirement", _run(good, dict(breaks, turn=dict(breaks["turn"], **{"targets.jsonl": breaks["targets"]["targets.jsonl"]}))), "must leave alone")
    void("a counted run that is a broken one", _run(good, breaks, mode="counted", broken="ask"), "broken on purpose")
    void("a counted run with G3_BREAK set", _run(good, breaks, mode="counted", break_env="ask"), "broken on purpose")
    void("a counted run on a stand-in", _run(good, breaks, mode="counted", stand_in=True), "stand-in")
    void("the run changed the checkout", _run(good, breaks, mode="counted", clean=False), "blast radius")
    void("the collect command failed", _run(good, breaks, exit_code=1), "collect command failed")
    run = _run(good, breaks)
    run["files"]["asks.jsonl"] = {"found": False, "rows": []}
    void("no asks.jsonl", run, "no asks.jsonl")
    run = _run(good, breaks)
    run["cmanifest"] = None
    void("the command left no manifest", run, "no manifest.json of its own")
    void("the manifest's row counts are not the files'", _run(good, breaks, rows=dict.fromkeys(FILES, 1)), "row count")
    void("the rules data is not the pinned text", _run(good, breaks), "rules data", rules=None, rules_problems=["rules data: changed"])
    real = KINDS["server.jsonl"]["judge"]
    for broken_judge, what in ((lambda row, c: [], "a judge that cannot say wrong"), (lambda row, c: ["no"], "a judge that cannot say right")):
        KINDS["server.jsonl"]["judge"] = broken_judge
        CACHE.clear()
        try:
            void("self-check: " + what, _run(good, breaks), "self-check")
        finally:
            KINDS["server.jsonl"]["judge"] = real
            CACHE.clear()

    # The aimed checks: one line changed in a known way; the word is FAIL and only its requirement fails.
    def one(name, pred, change, what):
        at = next(i for i, r in enumerate(good[name]) if pred(r))
        planted("FAIL", name, lambda rows: rows[:at] + [change(rows[at])] + rows[at + 1:], "aimed: " + what, reqs=[REQ_OF[name]])

    def step(name, pred, change, what):
        at, i = next((n, i) for n, r in enumerate(good[name]) for i, st in enumerate(r["steps"]) if pred(st, r))
        planted("FAIL", name, lambda rows: rows[:at] + [dict(rows[at], steps=[change(st) if j == i else st for j, st in enumerate(rows[at]["steps"])])] + rows[at + 1:],
                "aimed: " + what, reqs=[REQ_OF[name]])

    C = "concentration.jsonl"
    one(C, lambda r: r["spell"] == "bless" and r["held"] == "Bless", lambda r: dict(r, asked=None, no_changed=None, ended=[]), "the same spell again asks nothing")
    one(C, lambda r: r["asked"], lambda r: dict(r, no_changed=True), "a no that changes the hero")
    one(C, lambda r: r["spell"] == "raise-dead" and r["held"], lambda r: dict(r, holds=r["held"], asked=None, no_changed=None, ended=[]), "a long casting keeps what was held")
    one(C, lambda r: r["asked_again"], lambda r: dict(r, asked_again=None), "a yes to one name ends another")
    one(C, lambda r: r["spell"] == "fireball" and r["held"], lambda r: dict(r, holds=None), "Fireball ends Concentration")
    one(C, lambda r: r["ended"], lambda r: dict(r, ended=r["ended"] * 2), "the end is told twice")
    one(C, lambda r: r["spell"] == "plant-growth", lambda r: dict(r, asked=r["held"], no_changed=False), "Q1: Overgrowth asks as if it took 8 hours")
    r_ = "rituals.jsonl"
    one(r_, lambda r: r["spell"] == "find-familiar", lambda r: dict(r, minutes=10, event=dict(r["event"], minutes=10), words=r["words"].replace("70", "10")), "a Ritual always takes ten minutes")
    one(r_, lambda r: r["ok"], lambda r: dict(r, slots_spent=1), "a Ritual spends a slot")
    one(r_, lambda r: r["ok"], lambda r: dict(r, words="casts %s as a Ritual" % r["event"]["spell"]), "the Story does not say how long")
    one(r_, lambda r: r["ok"] and r["slots_left"] == "none", lambda r: rit_null(r, {"yes": False}), "no Ritual with no slot left")
    t_ = "targets.jsonl"
    one(t_, lambda r: r["count"] == 1, lambda r: dict(r, words="1 targets"), "1 targets")
    one(t_, lambda r: r["count"] == 2, lambda r: dict(r, words="12 targets"), "the number beside the slot is another")
    one(t_, lambda r: r["count"] is None, lambda r: dict(r, words="up to 3 targets"), "a number promised for a spell with none")
    one(t_, lambda r: r["count"] == 2, lambda r: dict(r, event_targets=None), "the record does not say how many")
    m_ = "materials.jsonl"
    one(m_, lambda r: r["used"], lambda r: dict(r, pack_after=[pick(e, ("id", "qty")) for e in r["pack"]]), "the diamond stays in the pack")
    one(m_, lambda r: r["question"] == "missing", lambda r: dict(r, ok=False), "a missing material refuses the casting")
    one(m_, lambda r: len(r["pack"]) == 4 and r["spell"] == "revivify", lambda r: dict(r, item="p0", used=r["used"], pack_after=[{"id": "p%d" % i, "qty": 1} for i in (1, 2, 3)]), "the dearest diamond goes")
    one(m_, lambda r: r["question_again"] == "missing", lambda r: dict(r, question_again=None), "a diamond sold between is not asked about again")
    one(m_, lambda r: r["has"] and r["question"] == "uses", lambda r: dict(r, question=None, item=None), "`has` silences a diamond that is used up")
    one(m_, lambda r: r["used"] and r["used"][0]["qty"] > 1, lambda r: dict(r, used=[dict(r["used"][0], qty=1)]), "one pinch of dust pays the whole price")
    pearl = lambda name: lambda r: r["spell"] == "circle-of-death" and r["pack"][0]["name"] == name  # noqa: E731
    one(m_, pearl("Powder of a crushed black pearl"), lambda r: dict(r, question="missing", without=1), "Q3: the powder of a black pearl is not taken")
    one(m_, pearl("Black Pearl"), lambda r: dict(r, question=None, without=0), "Q3: a whole black pearl is taken for its powder")
    one(m_, lambda r: "2.5 GP" in r["pack"][0]["name"], lambda r: dict(r, used=[dict(r["used"][0], qty=2)], pack_after=[dict(r["pack_after"][0], qty=4)]), "Q2: 2.5 GP read as 5")
    u_ = "turns.jsonl"
    step(u_, lambda st, r: st.get("spell") == "slow" and st["reuse"], lambda st: dict(st, asked=["Web"]), "Q4: a yes given before is asked for again")
    step(u_, lambda st, r: st.get("asked"), lambda st: dict(st, asked=[]), "a second slot is not questioned")
    step(u_, lambda st, r: st.get("asked") and st["say"] == "yes", lambda st: dict(st, ok=False), "a second slot is refused after a yes")
    step(u_, lambda st, r: st.get("pay") == "cantrip", lambda st: dict(st, asked=["Shield"]), "a cantrip is questioned")
    step(u_, lambda st, r: st["do"] == "cast" and st["turn"] and st["turn"]["up"] == "orc" and not st["asked"], lambda st: dict(st, asked=["Bless"]), "a slot on another's turn is questioned")
    p_ = "points.jsonl"
    step(p_, lambda st, r: st["do"] == "to slot" and st["level"] == 3 and st["ok"], lambda st: dict(st, points=st["points"] + 1, event=dict(st["event"], points=4)), "a level 3 slot for 4 points")
    step(p_, lambda st, r: st["reason"] == "full", lambda st: dict(st, ok=True, reason=None), "a slot is taken though the points are full")
    step(p_, lambda st, r: st["do"] == "long rest" and any(s["do"] == "to slot" and s["ok"] for s in r["steps"]),
         lambda st: dict(st, slots=dict(st["slots"], **{"1": {"max": st["slots"]["1"]["max"] + 1, "left": st["slots"]["1"]["left"] + 1}})), "a made slot outlives a long rest")
    step(p_, lambda st, r: st["reason"] == "level", lambda st: dict(st, reason="points"), "the wrong reason")
    a_ = "asks.jsonl"
    one(a_, lambda r: r["ask"], lambda r: dict(r, ask=dict(r["ask"], dc=r["ask"]["dc"] + 1)), "a DC one too high")
    one(a_, lambda r: r["spell"] == "disintegrate" and r["slot_level"] == 8, lambda r: dict(r, ask=dict(r["ask"], damage=[{"amount": 16 * 6 + 80, "type": "force"}])), "the flat 40 counted twice")
    one(a_, lambda r: r["spell"] == "ice-knife", lambda r: dict(r, ask=dict(r["ask"], half=True)), "half of an Ice Knife on a save")
    one(a_, lambda r: r["spell"] == "flame-strike", lambda r: dict(r, ask=dict(r["ask"], damage=[{"amount": sum(d["amount"] for d in r["ask"]["damage"]), "type": "fire"}])), "two kinds of damage made one")
    one(a_, lambda r: r["spell"] == "magic-missile", lambda r: dict(r, ask={"spellId": "magic-missile", "save": "dex", "dc": 15, "half": False, "damage": []}), "Magic Missile asks for a save")
    s_ = "settled.jsonl"
    foe = lambda pred, change, what: one(s_, lambda r: r["open"] and pred(r["foes"][0], r), lambda r: dict(r, foes=[change(r["foes"][0])] + r["foes"][1:]), what)  # noqa: E731
    foe(lambda f, r: f["mode"] == "disadvantage" and len(set(f["faces"])) == 2, lambda f: dict(f, total=max(f["faces"]) + f["mod"]), "Disadvantage keeps the higher die")
    foe(lambda f, r: f["faces"], lambda f: dict(f, faces=[21] * len(f["faces"])), "a face no d20 has")
    foe(lambda f, r: f["mode"] == "advantage", lambda f: dict(f, mode="normal", faces=f["faces"][:1]), "Magic Resistance is lost")
    foe(lambda f, r: f["fails"], lambda f: dict(f, saved=True, landed=0, hp_after=f["hp"]), "a Paralyzed foe saves")
    foe(lambda f, r: f["landed"] and f["hp_after"], lambda f: dict(f, hp_after=f["hp"]), "the damage does not land")
    one(s_, lambda r: r["open"] and any(e["type"] == "kill" for e in r["events"]), lambda r: dict(r, events=[e for e in r["events"] if e["type"] != "kill"]), "a foe at 0 is not told as killed")
    one(s_, lambda r: r["open"] and r["events"], lambda r: dict(r, events=r["events"] + [{"type": "save", "target": "Foe 0", "amount": 12}]), "a player's Story is told a foe's total")
    one(s_, lambda r: r["answered"], lambda r: dict(r, open=True), "a record settled already is asked again")
    is_ = lambda mon, **k: lambda f, r: f["monster"] == mon and all(f[x] == v for x, v in k.items())  # noqa: E731
    foe(is_("animated-armor"), lambda f: dict(f, mode="normal", faces=f["faces"][:1], total=f["faces"][0] + f["mod"]), "Q5: a Construct rolls one die against Shatter")
    foe(is_("stone-golem"), lambda f: dict(f, mode="advantage", faces=f["faces"] * 2), "Q5: a golem keeps its Advantage against Shatter")
    foe(is_("shambling-mound", fails=True, landed=33), lambda f: dict(f, fails=False), "Q6: a Plant may save against Blight")
    foe(is_("ogre", conditions=["Petrified"]), lambda f: dict(f, landed=f["landed"] * 2, hp_after=f["hp"] - f["landed"] * 2), "Q7: a Petrified foe takes it whole")
    foe(is_("assassin", said="saved"), lambda f: dict(f, landed=16, hp_after=f["hp"] - 16), "Q8: Evasion is forgotten on a save")
    foe(is_("assassin", conditions=["Stunned"]), lambda f: dict(f, landed=16, hp_after=f["hp"] - 16), "Q8: a Stunned assassin evades")
    foe(is_("iron-golem"), lambda f: dict(f, healed=0, hp_after=f["hp"]), "Q9: an Iron Golem regains nothing from fire")
    foe(is_("flesh-golem"), lambda f: dict(f, hp_after=f["hp"] + f["healed"]), "Q9: a golem regains over its most")
    foe(is_("zombie", hp=15), lambda f: dict(f, stays=None), "Q10: a zombie falls with no save")
    foe(is_("zombie", hp=15), lambda f: dict(f, stays=dict(f["stays"], dc=20)), "Q10: the DC is of the hit points it had")
    foe(is_("zombie", hp=15), lambda f: dict(f, stays=dict(f["stays"], face=21, total=24)), "Q10: a face no d20 has")
    foe(lambda f, r: f["monster"] == "zombie" and r["ask"]["spellId"] == "flame-strike", lambda f: dict(f, stays={"dc": 47, "face": 9, "total": 12, "saved": False}),
        "Q10: a zombie rolls against radiant damage")
    one(s_, lambda r: r["open"] and r["foes"][0]["monster"] == "vampire", lambda r: dict(r, events=r["events"] + [{"type": "kill", "target": "Foe 1", "amount": None}]), "Q10: a troll at 0 is told as killed")
    foe(is_("aboleth"), lambda f: dict(f, leaves=[]), "Q10: the card does not name Legendary Resistance")
    one(s_, lambda r: r["foes"][0]["monster"] == "iron-golem", lambda r: dict(r, events=[{"type": "healed", "target": "Foe 0", "amount": 33}]), "Q9: the Story tells what a golem regained")
    # Amendment 2: `at` picks the foe by its place in the line
    nth = lambda at, pred, change, what: one(s_, lambda r: r["open"] and len(r["foes"]) > at and pred(r["foes"][at], r),  # noqa: E731
                                             lambda r: dict(r, foes=[change(f) if i == at else f for i, f in enumerate(r["foes"])]), what)
    flat = lambda f: dict(f, mode="normal", faces=f["faces"][:1], total=f["faces"][0] + f["mod"] if f["faces"] else f["total"])  # noqa: E731
    by = lambda sid, mon, **k: lambda f, r: r["ask"]["spellId"] == sid and f["monster"] == mon and all(f[x] == v for x, v in k.items())  # noqa: E731
    # each wrong answer below holds together (faces, total, saved), so only the rule named can catch it
    settle = lambda f, dc: dict(f, saved=f["total"] >= dc)  # noqa: E731
    nth(0, by("flesh-to-stone", "stone-golem"), lambda f: settle(dict(f, passes=False, faces=[2, 3], total=3 + f["mod"]), 15), "a golem rolls against Flesh to Stone")
    nth(0, by("sleep", "zombie"), lambda f: dict(f, passes=False, faces=[2], total=2 + f["mod"], saved=False), "a zombie falls asleep")
    nth(1, by("sleep", "gorgon"), lambda f: dict(f, passes=False), "immunities with no `;` are not read")
    nth(0, by("flesh-to-stone", "iron-golem", said="failed"), lambda f: dict(f, saved=True), "the DM's word gives way to `passes`")
    nth(0, by("ensnaring-strike", "ogre"), lambda f: settle(flat(f), 15), "an ogre rolls one die against Ensnaring Strike")
    nth(1, by("ensnaring-strike", "goblin-warrior"), lambda f: settle(dict(f, mode="advantage", faces=f["faces"] * 2), 15), "a goblin has Advantage as a Large creature")
    nth(2, lambda f, r: r["ask"]["spellId"] == "ensnaring-strike" and f["monster"] is None, lambda f: dict(f, leaves=[]), "the card does not ask whether a typed foe is Large")
    nth(0, by("hold-person", "hobgoblin-captain", conditions=[]), lambda f: settle(flat(f), 15), "Q21: a captain has nothing from its own aura")
    nth(0, by("hold-person", "hobgoblin-captain", conditions=["Stunned"]), lambda f: settle(dict(f, mode="advantage", faces=f["faces"] * 2), 15), "Q21: a Stunned captain keeps its aura")
    nth(0, by("hold-person", "ogre", in_aura=True), lambda f: settle(flat(f), 16), "Q21: a foe in the aura of a captain not ticked has nothing from it")
    nth(2, lambda f, r: f["monster"] is None and f["in_aura"], lambda f: dict(f, mode="normal"), "Q21: a foe with no monster has nothing from the aura")
    nth(1, by("hold-person", "ogre", in_aura=False), lambda f: dict(f, leaves=[]), "Q21: the card does not name the aura beside a captain")
    nth(1, by("hold-person", "ogre", in_aura=False), lambda f: settle(dict(f, mode="advantage", faces=f["faces"] * 2), 15), "Q21: the aura is given to a foe the DM did not put in it")
    nth(2, by("hold-person", "lich"), lambda f: dict(f, leaves=f["leaves"][::-1]), "Q21: the aura is not named last")
    nth(1, lambda f, r: f["monster"] == "stone-golem" and f["in_aura"] and "Restrained" in f["conditions"],
        lambda f: settle(dict(f, mode="advantage", faces=f["faces"] * 2), 17), "Q21: two reasons for Advantage outweigh one for Disadvantage")
    nth(0, by("bane", "berserker", hp=33), lambda f: settle(flat(f), 14), "Q22: a berserker at 33 of 67 is not Bloodied")
    nth(0, by("bane", "berserker", hp=34), lambda f: settle(dict(f, mode="advantage", faces=f["faces"] * 2), 14), "Q22: a berserker at 34 of 67 is Bloodied")
    nth(0, by("bane", "berserker", hp=33), lambda f: dict(f, leaves=["Bloodied Frenzy"]), "Q22: the card still leaves the frenzy to the DM")
    one(s_, lambda r: r["record_fight"] == "none", lambda r: dict(r, open=True), "a cast made with no fight is asked for in a later one")
    v_ = "server.jsonl"
    one(v_, lambda r: r["about"] == "write" and r["who"] == "player", lambda r: dict(r, answer=True), "a player writes the fight")
    one(v_, lambda r: r["about"] == "read" and r["who"] == "player", lambda r: dict(r, answer=dict(r["answer"], secret=["conSave"])), "a player is sent a foe's Constitution save")
    one(v_, lambda r: r["about"] == "cast" and r["answer"] is False, lambda r: dict(r, answer=True), "a player asks the DM for another's hero")
    one(v_, lambda r: r["given"].get("ask") and r["about"] == "clean" and r["answer"], lambda r: dict(r, answer=dict(r["answer"], note="kept")), "a field nobody named is kept")

    def call(pred, what, **k):
        one(v_, lambda r: r["about"] == "read" and r["given"]["call"] and pred(r), lambda r: dict(r, answer=dict(r["answer"], call=dict(r["answer"]["call"], **k))), what)
    mine = lambda shown: lambda r: r["who"] == "player" and r["given"]["call"]["show_dc"] is shown  # noqa: E731
    call(mine(False), "a phone is sent a DC the DM did not show", hidden=["dc"])
    call(mine(False), "a phone is sent which hero passed", hidden=["pass"])
    call(mine(True), "a phone is not sent the DC the DM shows", hidden=[])
    call(mine(True), "a phone is sent who stands in the aura", hidden=["dc", "pass", "inAura"])
    call(mine(True), "a phone is sent a foe of the call", foes=1)
    call(mine(True), "a phone is not sent a hero of the call", heroes=0)
    call(lambda r: r["who"] == "dm", "the DM is not sent the call whole", hidden=["dc", "pass"])
    one(v_, lambda r: r["about"] == "read" and r["given"]["call"] is None, lambda r: dict(r, answer=dict(r["answer"], call={"hidden": [], "heroes": 0, "foes": 0})), "a call where none is open")
    one(v_, lambda r: r["about"] == "answer" and r["given"]["hero"] == "bo" and r["who"] == "player", lambda r: dict(r, answer=True), "a player answers for another's hero")
    one(v_, lambda r: r["about"] == "answer" and r["given"]["hero"] == "free" and r["who"] == "player", lambda r: dict(r, answer=True), "a player answers for a hero nobody holds")
    one(v_, lambda r: r["about"] == "answer" and r["given"]["hero"] == "ann", lambda r: dict(r, answer=False), "a player may not answer for their own")

    clean = lambda pred, change, what: one(v_, lambda r: r["about"] == "clean" and pred(r["given"]["ask"]), change, what)  # noqa: E731
    clean(lambda a: isinstance(a.get("dc"), float) and a["dc"] == 15.0, lambda r: dict(r, answer={"save": "dex", "dc": 15, "half": True, "damage": [{"amount": 28, "type": "fire"}],
                                                                                              "targets": 2, "spellId": "fireball"}), "Q11: a DC written 15.0 is kept")
    clean(lambda a: a["damage"] == [{"amount": 7}], lambda r: dict(r, answer=dict(r["answer"], damage=[])), "Q11: a damage entry with no type is dropped")

    print("  %s selftest: %d planted runs, %d not as wanted; %d units in the honest run, the null right on %.1f%%" % (LANE, ran, bad, passed["n"], passed["null"] or 0))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(selftest())
