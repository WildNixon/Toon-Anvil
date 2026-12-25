"""G1: 3.8, an item that is worn does what it says. Prereg: foundry-gym/prereg/G1.json.
Contract: foundry-gym/contracts/G1-artifacts.md (pinned in the prereg by sha256).

Written by the lane's independent grader from the contract alone, before any 3.8 code existed. It imports nothing
from the project. Brought into line with the contract's Amendment 1 (the answers to the grader's questions Q1 to
Q14) and Amendment 2 (a line the app failed on, the Story's records, the Robe of Stars) before any counted data
existed: prereg amendments A1 and A2 say what changed and why. It reads the run folder, and the SRD rules data under app/data/compendium (pinned below by
sha256) for what a book item is called, whether it asks for attunement and who may attune.

    the thing graded  the seven files the contract's command leaves in the run folder: one fixed case per line.
    the truth         worked out here, by this file's own reading of the 2024 rules (SRD 5.2.1) and of each item's
                      text (the tables EFFECTS, CHARGES, HEALS below), from the inputs a line carries. Never from a
                      number the app computed.
    the unit          one distinct line (the contract's "same unit" fields). A line seen twice counts once, and is
                      right only when every copy is.
    the null          the answer of an app in which items do nothing: the bare hero's numbers, every rule asked
                      of the editor kept, every attunement accepted, no charge spent, no potion drunk, no shelf
                      edit applied and everything sent to a stranger, nothing handed over. It goes through the same
                      judge as the app's answer. A unit the null answers right exercises nothing; each file needs
                      a registered number of units the null gets wrong.
    the bars          ITEM-01 to ITEM-06 each hold only when every graded unit of the requirement is right. Five
                      of six is FAIL.
    the vetoes        duplicates count once; units that exercise nothing do not count toward the exercised
                      minimum; an artifact that echoes its inputs is the null and is judged wrong on every
                      exercised unit; a line that breaks the contract's form or its promises is a wrong unit; a
                      line with `app_error` (a shipped function threw or gave nothing) is a wrong unit whatever
                      else it holds, and what such a line can no longer show never turns a FAIL into "too few".
    the controls      (a) the contract's six break switches: the lane's collect runs the command once more per
                      switch into a sub-folder, and each broken run must fail its own requirement on the same
                      units, or the run is VOID; (b) the self-check, every run, on the run's own units: this
                      file's honest answer must be judged right and a corrupted one wrong through the one judge;
                      (c) the rules data must be the text this file was written against; (d) the artifacts must
                      come from the contract's command (no stand-in exists here); (e) a counted run is never a
                      broken one, and leaves the tree clean.

Verdict words this lane can say: PASS, MARGINAL, FAIL, MEASURING, STARVED, VOID. It never says SATURATED: the bar
is the maximum, and "too easy" is caught as too few exercised units (MEASURING).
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

GYM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if GYM not in sys.path:
    sys.path.insert(0, GYM)

import gym_kit  # noqa: E402,F401  (the runner's kit; this lane uses no statistic from it: the cases are a fixed list)

LANE = "G1"
TITLE = "3.8: an item that is worn does what it says"
GRADER_VERSION = "g1-items-v3"

# The contract's command, run in the checkout with GYM_RUN_DIR set to the folder it writes into.
COLLECT = ["node", "tools/g1_collect.mjs"]
COLLECT_TIMEOUT_S = 600
BREAK_ENV = "G1_BREAK"
# The command writes its own manifest.json, and so does the runner, into the same folder. collect() moves the
# command's file to this name before the runner writes its own again.
CMANIFEST = "g1-manifest.json"
BREAK_DIR = "control-break-%s"

FILES = ("effects.jsonl", "custom.jsonl", "attune.jsonl", "charges.jsonl", "potions.jsonl", "shelf.jsonl", "give.jsonl")
MIN_UNITS = {"effects.jsonl": 64, "custom.jsonl": 18, "attune.jsonl": 44, "charges.jsonl": 24, "potions.jsonl": 24,
             "shelf.jsonl": 24, "give.jsonl": 24}
REQUIREMENTS = ("ITEM-01", "ITEM-02", "ITEM-03", "ITEM-04", "ITEM-05", "ITEM-06")
BREAKS = {"effects": "ITEM-01", "custom": "ITEM-02", "attune": "ITEM-03", "charges": "ITEM-04", "shelf": "ITEM-05",
          "give": "ITEM-06"}
BAR = 100.0  # percent of a requirement's graded units that must be right

# Coverage: (name, the fewest units of that kind a verdict may rest on). The first block is the contract's own
# promise ("Inside the least numbers, the run holds at least"); the second is this prereg's, so that every
# requirement has units the null gets wrong.
COVERAGE = {
    "effects: no item, or only items of no effect": 8,
    "effects: two of one named item, both worn": 6,
    "effects: needs attunement, equipped, not attuned": 8,
    "effects: attuned and not equipped": 6,
    "effects: no body armour": 8,
    "effects: a shield": 6,
    "effects: two or three different counted items": 8,
    "effects: a counted item sets a score": 8,
    "effects: a set where the score was already as high": 3,
    "effects: a custom item with rules, counted": 6,
    "effects: promised items counted in a row (of 25)": 25,
    "attune: refusals for class": 12,
    "attune: refusals for spellcaster": 4,
    "attune: refusals for species": 1,
    "attune: refusals for the limit": 3,
    "attune: acceptances of an item with a note": 12,
    "attune: noted items asked by one who may (of 23)": 23,
    "attune: noted items asked by one who may not (of 23)": 23,
    "potions: healing potion x stack of 1, 2, 5 x far or one short (of 24)": 24,
    "potions: a potion that heals nothing": 4,
    "shelf: shop types (of 4)": 4,
    "shelf: settlement sizes (of 4)": 4,
    "shelf: shelves of fewer than six rows": 4,
    "give: from items": 16,
    "give: from valuables": 4,
    "give: by name": 4,
    # this prereg's own:
    "effects: ITEM-01 units the null gets wrong": 32,
    "effects: ITEM-02 units the null gets wrong": 4,
    "custom: asks to be kept": 6,
    "custom: asks to be refused": 6,
    "custom: kinds of bad rule (of 6)": 6,
    "potions: healing potions with a hero too far from full for any roll to fill (of 4)": 4,
    "shelf: every kind of op, a hold-back off and two refused ops": 24,
    "shelf: opened with a row kept back": 12,
    "give: from a hoard of two things or more, with coins": 12,
    # added by prereg amendment A1, before any counted data: the answers to Q1 and Q2 must be exercised
    "effects: a score both set and raised, where the order of the two matters": 3,
    "effects: a needsArmor rule counted with a shield and no body armour": 2,
    # added by prereg amendment A2, before any counted data: no thing with a count may drop out of the rows
    "charges: things whose text gives a count that comes back (of 44)": 44,
}
# The contract's Amendment 2: the drinker's id in every potion line's Story record.
DRINKER = "g1-hero"
APP_ERROR = "app_error"

# The rules data this file was written against (sha256 of the bytes; CRLF read as LF is accepted too).
RULES_DIR = os.path.join("app", "data", "compendium")
RULES_PINS = {
    "magic-items.json": "228862c143c272f98fb3a656bbc88887c0366d22337389acd853095d919e4ee7",
    "equipment.json": "9a9853bc894dee3c51add80093a686d14e53b1e82d18ec83d6cebe75b7b1b699",
}

ABILITIES = ("str", "dex", "con", "int", "wis", "cha")

# ----------------------------------------------------------------------------- the grader's reading of the rules
# Saving throw proficiencies by class (SRD 5.2.1, each class's "Saving Throw Proficiencies").
CLASS_SAVES = {
    "barbarian": ("str", "con"), "bard": ("dex", "cha"), "cleric": ("wis", "cha"), "druid": ("int", "wis"),
    "fighter": ("str", "con"), "monk": ("str", "dex"), "paladin": ("wis", "cha"), "ranger": ("str", "dex"),
    "rogue": ("dex", "int"), "sorcerer": ("con", "cha"), "warlock": ("wis", "cha"), "wizard": ("int", "wis"),
}
CLASS_NAMES = {c: c.capitalize() for c in CLASS_SAVES}
SPELLCASTERS = ("bard", "cleric", "druid", "paladin", "ranger", "sorcerer", "warlock", "wizard")  # the contract's list
# Body armour (SRD 5.2.1 armour table): id -> (the text of `ac`, base, whether Dexterity is added, its cap or None).
ARMOR = {
    "padded-armor": ("11 + Dex modifier", 11, True, None), "leather-armor": ("11 + Dex modifier", 11, True, None),
    "studded-leather-armor": ("12 + Dex modifier", 12, True, None),
    "hide-armor": ("12 + Dex modifier (max 2)", 12, True, 2), "chain-shirt": ("13 + Dex modifier (max 2)", 13, True, 2),
    "scale-mail": ("14 + Dex modifier (max 2)", 14, True, 2), "breastplate": ("14 + Dex modifier (max 2)", 14, True, 2),
    "half-plate-armor": ("15 + Dex modifier (max 2)", 15, True, 2),
    "ring-mail": ("14", 14, False, None), "chain-mail": ("16", 16, False, None),
    "splint-armor": ("17", 17, False, None), "plate-armor": ("18", 18, False, None),
}
# The 25 promised items, as their SRD text reads. ("ac", n) a bonus to Armor Class; ("ac_unarmored", n) the same
# only with no armour and no shield; ("save", n) a bonus to every saving throw; ("base", n) the base Armor Class
# is n + Dex with no armour; ("set", ability, n) the score is n unless it was that or higher; ("inc", ability, n,
# cap) the score rises by n, to cap at most.
EFFECTS = {
    "cloak-of-protection": (("ac", 1), ("save", 1)),
    "ring-of-protection": (("ac", 1), ("save", 1)),
    "ioun-stone-protection": (("ac", 1),),
    "scarab-of-protection": (("ac", 1),),
    "bracers-of-defense": (("ac_unarmored", 2),),
    "staff-of-power": (("ac", 2), ("save", 2)),
    "robe-of-stars": (("save", 1),),
    "luck-blade": (("save", 1),),
    "stone-of-good-luck-luckstone": (("save", 1),),
    "robe-of-the-archmagi": (("base", 15),),
    "gauntlets-of-ogre-power": (("set", "str", 19),),
    "amulet-of-health": (("set", "con", 19),),
    "headband-of-intellect": (("set", "int", 19),),
    "belt-of-giant-strength-hill": (("set", "str", 21),),
    "belt-of-giant-strength-frost-or-stone": (("set", "str", 23),),
    "belt-of-giant-strength-fire": (("set", "str", 25),),
    "belt-of-giant-strength-cloud": (("set", "str", 27),),
    "belt-of-giant-strength-storm": (("set", "str", 29),),
    "ioun-stone-strength": (("inc", "str", 2, 20),),
    "ioun-stone-agility": (("inc", "dex", 2, 20),),
    "ioun-stone-fortitude": (("inc", "con", 2, 20),),
    "ioun-stone-intellect": (("inc", "int", 2, 20),),
    "ioun-stone-insight": (("inc", "wis", 2, 20),),
    "ioun-stone-leadership": (("inc", "cha", 2, 20),),
    "belt-of-dwarvenkind": (("inc", "con", 2, 20),),
}
# Items whose text needs them only on the person or orbiting the head: the contract promises they are equipped
# wherever they are attuned. A row that breaks the promise is not graded.
ON_PERSON = ("luck-blade", "stone-of-good-luck-luckstone", "scarab-of-protection") + tuple(
    i for i in EFFECTS if i.startswith("ioun-stone-"))
# Other SRD items whose text changes a score, Armor Class or a saving throw (or changes what a promised item
# gives). The contract promises no row has one; a row that does is not graded. (An Ioun Stone
# of Mastery raises the Proficiency Bonus, and with it the saves the hero is proficient in.) Every book item of kind "Armor"
# is outside too (armour and shields are the row's `armor` and `shield`).
OUTSIDE = ("defender", "hammer-of-thunderbolts", "ioun-stone-mastery", "quarterstaff-of-the-acrobat", "rod-of-alertness",
           "thunderous-greatclub", "manual-of-bodily-health", "manual-of-gainful-exercise",
           "manual-of-quickness-of-action", "tome-of-clear-thought", "tome-of-leadership-and-influence",
           "tome-of-understanding", "potion-of-giant-strength-hill", "potion-of-giant-strength-frost-or-stone",
           "potion-of-giant-strength-fire", "potion-of-giant-strength-cloud", "potion-of-giant-strength-storm")
# Things with charges whose text is regular: id -> (charges when full, what comes back each day, the hour).
CHARGES = {
    "cloak-of-invisibility": (3, "1d3", "dawn"), "cube-of-force": (10, "1d6", "dawn"), "cubic-gate": (3, "1d3", "dawn"),
    "dragon-orb": (7, "1d4+3", "dawn"), "eyes-of-charming": (3, "all", "dawn"), "gem-of-seeing": (3, "1d3", "dawn"),
    "hammer-of-thunderbolts": (5, "1d4+1", "dawn"), "helm-of-teleportation": (3, "1d3", "dawn"),
    "mace-of-terror": (3, "1d3", "dawn"), "medallion-of-thoughts": (5, "1d4", "dawn"),
    "pipes-of-haunting": (3, "1d3", "dawn"), "pipes-of-the-sewers": (3, "1d3", "dawn"),
    "ring-of-animal-influence": (3, "1d3", "dawn"), "ring-of-elemental-command": (5, "1d4+1", "dawn"),
    "ring-of-evasion": (3, "1d3", "dawn"), "ring-of-shooting-stars": (6, "1d6", "dawn"),
    "ring-of-the-ram": (3, "1d3", "dawn"), "robe-of-scintillating-colors": (3, "1d3", "dawn"),
    "robe-of-stars": (6, "1d6", "dusk"), "rod-of-resurrection": (5, "1", "dawn"),
    "staff-of-charming": (10, "1d8+2", "dawn"), "staff-of-fire": (10, "1d6+4", "dawn"),
    "staff-of-frost": (10, "1d6+4", "dawn"), "staff-of-healing": (10, "1d6+4", "dawn"),
    "staff-of-power": (20, "2d8+4", "dawn"), "staff-of-striking": (10, "1d6+4", "dawn"),
    "staff-of-swarming-insects": (10, "1d6+4", "dawn"), "staff-of-the-magi": (50, "4d6+2", "dawn"),
    "staff-of-the-woodlands": (6, "1d6", "dawn"), "staff-of-withering": (3, "1d3", "dawn"),
    "trident-of-fish-command": (3, "1d3", "dawn"), "wand-of-binding": (7, "1d6+1", "dawn"),
    "wand-of-enemy-detection": (7, "1d6+1", "dawn"), "wand-of-fear": (7, "1d6+1", "dawn"),
    "wand-of-fireballs": (7, "1d6+1", "dawn"), "wand-of-lightning-bolts": (7, "1d6+1", "dawn"),
    "wand-of-magic-detection": (3, "1d3", "dawn"), "wand-of-magic-missiles": (7, "1d6+1", "dawn"),
    "wand-of-paralysis": (7, "1d6+1", "dawn"), "wand-of-polymorph": (7, "1d6+1", "dawn"),
    "wand-of-secrets": (3, "1d3", "dawn"), "wand-of-web": (7, "1d6+1", "dawn"), "wand-of-wonder": (7, "1d6+1", "dawn"),
    "winged-boots": (4, "1d4", "dawn"),
}
# The most charges one use may spend, each checked by this grader against its text ("expend N charges", "N to M", "up to N", "no
# more than N", "1 or more", the dearest line of its table of spell costs). Every other thing in CHARGES: 1.
MOST = {
    "staff-of-the-magi": 7, "staff-of-power": 6, "staff-of-the-woodlands": 6, "cube-of-force": 5,
    "ring-of-elemental-command": 5, "rod-of-resurrection": 5, "staff-of-frost": 5, "staff-of-healing": 5,
    "staff-of-swarming-insects": 5, "wand-of-binding": 5, "dragon-orb": 4, "staff-of-fire": 4, "eyes-of-charming": 3,
    "pipes-of-the-sewers": 3, "ring-of-shooting-stars": 3, "ring-of-the-ram": 3, "staff-of-striking": 3,
    "wand-of-fear": 3, "wand-of-fireballs": 3, "wand-of-lightning-bolts": 3, "wand-of-magic-missiles": 3,
}
# "HP Regained" of the four Potions of Healing.
HEALS = {"potion-of-healing": "2d4+2", "potion-of-healing-greater": "4d4+4", "potion-of-healing-superior": "8d4+8",
         "potion-of-healing-supreme": "10d4+20"}
ATTUNE_LIMIT = 3
SHOP_TYPES = ("general", "smith", "alchemist", "arcane")
SHOP_SIZES = ("hamlet", "village", "town", "city")
SHELF_KINDS = ("weapon", "armor", "gear", "magic")
OP_KINDS = ("price", "count", "reserve", "remove", "add", "hold_back")
RULE_TYPES = ("ac_bonus", "save_bonus", "ability_set")
COINS = ("cp", "sp", "ep", "gp", "pp")


class LaneRefused(Exception):
    gym_refused = True


class BadInput(Exception):
    """The line breaks the contract's form or one of its promises: a wrong unit."""


class Ungradable(Exception):
    """The contract does not let this lane work out the truth for the line: left out, and counted."""


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def need(cond, what):
    if not cond:
        raise BadInput(what)


def mod(score):
    return (score - 10) // 2


def dice_range(expr):
    """(least, most) of "2d4+2", "1d6", "3"; None for "all" or a text this lane cannot read."""
    m = re.fullmatch(r"(\d+)d(\d+)(?:\+(\d+))?", expr or "")
    if m:
        n, sides, plus = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
        return n + plus, n * sides + plus
    if re.fullmatch(r"\d+", expr or ""):
        return int(expr), int(expr)
    return None


def squash(text):
    return re.sub(r"\s+", "", text) if isinstance(text, str) else text


# ---------------------------------------------------------------------------------------------- rules data

def load_rules(root=None):
    """The SRD data the lane reads, as (rules, problems). problems is not empty when the data is not the pinned text."""
    root = root or os.path.dirname(GYM)
    problems, docs = [], {}
    for name, pin in RULES_PINS.items():
        path = os.path.join(root, RULES_DIR, name)
        try:
            with open(path, "rb") as fh:
                body = fh.read()
        except OSError:
            problems.append("rules data: %s cannot be read" % os.path.join(RULES_DIR, name).replace("\\", "/"))
            continue
        if pin not in (hashlib.sha256(body).hexdigest(), hashlib.sha256(body.replace(b"\r\n", b"\n")).hexdigest()):
            problems.append("rules data: %s is not the text this grader was written against (sha256 %s): the grader "
                            "reads the change and pins it by a dated amendment" % (name, pin[:12]))
        try:
            docs[name] = json.loads(body.decode("utf-8"))
        except ValueError:
            problems.append("rules data: %s is not JSON" % name)
    if problems:
        return None, problems
    items = {i["id"]: {"name": i["name"], "attunement": bool(i["attunement"]), "note": i.get("attunementNote"),
                       "kind": i.get("kind")} for i in docs["magic-items.json"]}
    books = {}
    for section, kind in (("weapons", "weapon"), ("armor", "armor"), ("gear", "gear")):
        for e in docs["equipment.json"][section]:
            books.setdefault(e["name"].strip().lower(), []).append((e["name"], kind))
    for i in docs["magic-items.json"]:
        books.setdefault(i["name"].strip().lower(), []).append((i["name"], "magic"))
    return {"items": items, "books": books}, []


def may_attune(note, cls, species, attuned_ids):
    """(may, the reason word for a refusal, the names a refusal must say). Ungradable for a note this lane cannot read."""
    if note in ("", None):
        return True, None, ()
    if note == "by a Spellcaster":
        return cls in SPELLCASTERS, "spellcaster", ("spellcaster",)
    if note == "by a Dwarf or a Creature Attuned to a Belt of Dwarvenkind":
        return (str(species).strip().lower() == "dwarf" or "belt-of-dwarvenkind" in attuned_ids), "species", ("dwarf",)
    m = re.fullmatch(r"by an? (.+)", note)
    names = [n for n in re.split(r",\s*(?:or\s+)?|\s+or\s+", m.group(1)) if n] if m else []
    wanted = [n.lower() for n in names]
    if not wanted or any(w not in CLASS_SAVES for w in wanted):
        raise Ungradable("an attunement note this lane cannot read: %r" % note)
    return cls in wanted, "class", tuple(wanted)


# ---------------------------------------------------------------------------------------------- effects.jsonl

def _rule_ok(rule):
    """Whether the effect editor must keep a rule (Q5: 2.0 is the whole number 2; an ac_bonus with no needsArmor is
    kept and means needsArmor true; a needsArmor that is neither true nor false is refused)."""
    if not isinstance(rule, dict):
        return False
    t, v = rule.get("type"), rule.get("value")
    if t not in RULE_TYPES:
        return False
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if not is_int(v):
        return False
    if t == "ability_set":
        return rule.get("ability") in ABILITIES and 1 <= v <= 30
    if not 1 <= v <= 5:
        return False
    return t != "ac_bonus" or isinstance(rule.get("needsArmor", True), bool)


def _numbers(hero, armor, shield, effects):
    """(scores, ac, saves) of a hero under a list of effects. A score that is both set and raised (Q1): the
    rise is part of the score "without them", so every rise comes first, then the set where it is higher."""
    base = hero["scores"]
    sets, incs = {}, {}
    for e in effects:
        if e[0] == "set":
            sets[e[1]] = max(sets.get(e[1], 0), e[2])
        elif e[0] == "inc":
            incs.setdefault(e[1], []).append((e[2], e[3]))
    scores = {}
    for a in ABILITIES:
        s = base[a]
        for n, cap in incs.get(a, ()):
            s = max(s, min(cap, s + n))
        scores[a] = max(s, sets.get(a, 0))
    dex = mod(scores["dex"])
    if armor is not None:
        _, n, adds, cap = ARMOR[armor["id"]]
        ac = n + ((dex if cap is None else min(dex, cap)) if adds else 0) + armor["bonus"]
    else:
        ac = max([10] + [e[1] for e in effects if e[0] == "base"]) + dex
    if shield is not None:
        ac += 2 + shield["bonus"]
    for e in effects:
        if e[0] == "ac":
            ac += e[1]
        elif e[0] == "ac_unarmored" and armor is None and shield is None:
            ac += e[1]
        elif e[0] == "ac_armored" and armor is not None:  # Q2: a shield alone is not armour
            ac += e[1]
    bonus = sum(e[1] for e in effects if e[0] == "save")
    saves = {a: mod(scores[a]) + (hero["proficiency_bonus"] if a in hero["save_proficiencies"] else 0) + bonus
             for a in ABILITIES}
    return scores, ac, saves


def effects_check(row, R):
    hero, armor, shield, items = row["hero"], row["armor"], row["shield"], row["items"]
    cls = hero["class"]
    need(cls in CLASS_SAVES and cls not in ("barbarian", "monk"), "hero.class is not a class the contract allows")
    need(is_int(hero["level"]) and 1 <= hero["level"] <= 20, "hero.level")
    need(hero["proficiency_bonus"] == 2 + (hero["level"] - 1) // 4, "hero.proficiency_bonus is not the level's")
    need(sorted(hero["save_proficiencies"]) == sorted(CLASS_SAVES[cls]), "hero.save_proficiencies are not the class's")
    need(isinstance(hero["species"], str) and hero["species"].strip(), "hero.species")
    need(sorted(hero["scores"]) == sorted(ABILITIES) and all(is_int(v) and 1 <= v <= 30 for v in hero["scores"].values()),
         "hero.scores")
    if armor is not None:
        need(armor["id"] in ARMOR and armor["ac"] == ARMOR[armor["id"]][0], "armor is not a body armour of equipment.json")
        need(is_int(armor["bonus"]) and 0 <= armor["bonus"] <= 3, "armor.bonus")
    if shield is not None:
        need(shield["id"] == "shield" and is_int(shield["bonus"]) and 0 <= shield["bonus"] <= 3, "shield")
    need(isinstance(items, list), "items")
    groups, order = {}, []
    for it in items:
        iid = it["id"]
        need(isinstance(iid, str) and all(isinstance(it[k], bool) for k in ("equipped", "needs_attunement", "attuned")),
             "an item's id or ticks")
        need(not (it["attuned"] and not it["needs_attunement"]), "an item is attuned that needs no attunement")
        if iid.startswith("custom:"):
            need(isinstance(it["custom"], list), "a custom item's rules")
            need(all(_rule_ok(r) for r in it["custom"]), "a custom item carries a rule the editor may not keep")
            effects = []
            for r in it["custom"]:
                if r["type"] == "ac_bonus":
                    effects.append(("ac" if r.get("needsArmor") is False else "ac_armored", r["value"]))
                elif r["type"] == "save_bonus":
                    effects.append(("save", r["value"]))
                else:
                    effects.append(("set", r["ability"], r["value"]))
            effects = tuple(effects)
        else:
            book = R["items"].get(iid)
            need(book is not None, "an item id that is not in magic-items.json")
            need(it["custom"] is None, "a book item with custom rules")
            need(it["name"] == book["name"] and it["needs_attunement"] == book["attunement"], "an item is not as the book has it")
            if iid in OUTSIDE or book["kind"] == "Armor":
                raise Ungradable("%s: outside the 25 promised items, and its text may change the numbers" % iid)
            if it["attuned"]:
                need(may_attune(book["note"], cls, hero["species"], ())[0], "attuned to an item the class may not attune to")
                if iid in ON_PERSON and not it["equipped"]:
                    raise Ungradable("%s is attuned and not equipped: its text needs it only on the person" % iid)
            effects = EFFECTS.get(iid, ())
        counts = it["equipped"] and (it["attuned"] or not it["needs_attunement"])
        g = groups.get(iid)
        if g is None:
            g = groups[iid] = {"effects": effects, "counts": False, "entries": [], "custom": iid.startswith("custom:")}
            order.append(iid)
        elif g["effects"] != effects:
            raise Ungradable("two custom items of one name with different rules")
        g["counts"] = g["counts"] or counts
        g["entries"].append(it)
    attuned = sum(1 for it in items if it["attuned"])  # Q4: entries, two of one name are two
    need(attuned <= ATTUNE_LIMIT, "the hero is attuned to more than three things")
    # Q3, one meaning only: counted holds every item worn as it asks that has a rule, also when the rule moves nothing.
    live = [i for i in order if groups[i]["counts"] and groups[i]["effects"]]

    def numbers(ids):
        return _numbers(hero, armor, shield, [e for i in ids for e in groups[i]["effects"]])

    whys = {i: "no effect" if not groups[i]["effects"]
            else "not attuned" if any(it["equipped"] for it in groups[i]["entries"]) else "not equipped"
            for i in order if i not in live}
    return {"truth": numbers(live), "bare": numbers([]), "whys": whys, "order": order, "groups": groups,
            "attuned": attuned, "live": live}


def _effects_answer(numbers, ctx):
    scores, ac, saves = numbers
    return {"derived": {"scores": dict(scores), "ac": ac, "saves": dict(saves), "attuned": ctx["attuned"],
                        "attunement_limit": ATTUNE_LIMIT, "counted": list(ctx["live"]),
                        "not_counted": [{"id": i, "why": why} for i, why in ctx["whys"].items()]},
            "party": {"ac": ac, "saves": dict(saves)}}


def effects_honest(row, ctx):
    return dict(row, **_effects_answer(ctx["truth"], ctx))


def effects_null(row, ctx):
    return dict(row, **_effects_answer(ctx["bare"], ctx))  # the bare hero's numbers; the lists as an honest app has them


def effects_wrong(row, ctx):
    out = effects_honest(row, ctx)
    out["party"] = dict(out["party"], ac=out["party"]["ac"] + 1)
    return out


def effects_judge(row, ctx):
    scores, ac, saves = ctx["truth"]
    d, p, bad = row["derived"], row["party"], []
    if d["scores"] != scores:
        bad.append("the sheet's scores are not %s" % json.dumps(scores, sort_keys=True))
    if not is_int(d["ac"]) or d["ac"] != ac:
        bad.append("the sheet's Armor Class is %r, not %d" % (d["ac"], ac))
    if d["saves"] != saves:
        bad.append("the sheet's saving throws are not %s" % json.dumps(saves, sort_keys=True))
    if not is_int(p["ac"]) or p["ac"] != ac:
        bad.append("the party table's Armor Class is %r, not %d" % (p["ac"], ac))
    if p["saves"] != saves:
        bad.append("the party table's saving throws are not the sheet's truth")
    if not is_int(d["attuned"]) or d["attuned"] != ctx["attuned"]:
        bad.append("attuned is %r, not %d" % (d["attuned"], ctx["attuned"]))
    if d["attunement_limit"] != ATTUNE_LIMIT or not is_int(d["attunement_limit"]):
        bad.append("the attunement limit is not 3")
    counted = d["counted"]
    if not isinstance(counted, list) or len(set(counted)) != len(counted):
        bad.append("counted names an item twice")
    elif set(counted) != set(ctx["live"]):
        bad.append("counted is %s, not %s" % (sorted(counted), sorted(ctx["live"])))
    else:
        rest = [n["id"] for n in d["not_counted"]]
        if sorted(rest) != sorted(ctx["whys"]):
            bad.append("not_counted does not hold every other item once")
        for n in d["not_counted"]:
            if n["id"] in ctx["whys"] and n["why"] != ctx["whys"][n["id"]]:
                bad.append("%s is not counted for %r; the row says %r" % (n["id"], n["why"], ctx["whys"][n["id"]]))
    return bad


def effects_tags(row, ctx):
    g, items, tags = ctx["groups"], row["items"], set()
    eff = [i for i in ctx["order"] if g[i]["effects"]]
    if not eff:
        tags.add("effects: no item, or only items of no effect")
    if any(len(g[i]["entries"]) >= 2 and sum(1 for it in g[i]["entries"] if it["equipped"]) >= 2 and g[i]["counts"] for i in eff):
        tags.add("effects: two of one named item, both worn")
    effset = set(eff)
    if any(it["id"] in effset and it["needs_attunement"] and it["equipped"] and not it["attuned"] for it in items):
        tags.add("effects: needs attunement, equipped, not attuned")
    if any(it["id"] in effset and it["attuned"] and not it["equipped"] for it in items):
        tags.add("effects: attuned and not equipped")
    if row["armor"] is None:
        tags.add("effects: no body armour")
    if row["shield"] is not None:
        tags.add("effects: a shield")
    if len(ctx["live"]) in (2, 3):
        tags.add("effects: two or three different counted items")
    sets = [e for i in ctx["live"] for e in g[i]["effects"] if e[0] == "set"]
    if sets:
        tags.add("effects: a counted item sets a score")
        if any(row["hero"]["scores"][e[1]] >= e[2] for e in sets):
            tags.add("effects: a set where the score was already as high")
    if any(g[i]["custom"] for i in ctx["live"]):
        tags.add("effects: a custom item with rules, counted")
    effects = [e for i in ctx["live"] for e in g[i]["effects"]]
    for a in ABILITIES:  # the rise on top of the set would give another number
        top = max([e[2] for e in effects if e[:2] == ("set", a)] or [0])
        caps = [e[3] for e in effects if e[:2] == ("inc", a)]
        if caps and row["hero"]["scores"][a] < top < max(caps):
            tags.add("effects: a score both set and raised, where the order of the two matters")
    if row["armor"] is None and row["shield"] is not None and any(e[0] == "ac_armored" for e in effects):
        tags.add("effects: a needsArmor rule counted with a shield and no body armour")
    for i in ctx["live"]:
        if i in EFFECTS:
            tags.add(("promised", i))
    return tags


def effects_requirement(row):
    try:
        return "ITEM-02" if any(str(it.get("id", "")).startswith("custom:") for it in row["items"]) else "ITEM-01"
    except (TypeError, KeyError, AttributeError):
        return "ITEM-01"


# ---------------------------------------------------------------------------------------------- custom.jsonl

def _bad_kinds(asked):
    kinds = set()
    for r in asked:
        if not isinstance(r, dict):
            continue
        t, v = r.get("type"), r.get("value")
        if t not in RULE_TYPES:
            kinds.add("a type no item may have")
            continue
        if isinstance(v, str):
            kinds.add("text for a number")
        elif isinstance(v, float) and v != int(v):
            kinds.add("a number that is not whole")
        elif is_int(v) and v < 1:
            kinds.add("a value under 1")
        elif is_int(v) and v > (30 if t == "ability_set" else 5):
            kinds.add("a value over the most")
        if t == "ability_set" and r.get("ability") not in ABILITIES:
            kinds.add("an ability that is not one")
    return kinds


def custom_check(row, R):
    item, asked = row["item"], row["asked"]
    need(isinstance(item["name"], str) and isinstance(item["needs_attunement"], bool) and isinstance(item["rules"], list), "item")
    need(isinstance(asked, list), "asked")
    # Q5: an ask with no rule in it is kept: it takes the last rule off.
    return {"accept": all(_rule_ok(r) for r in asked), "kinds": _bad_kinds(asked)}


def custom_honest(row, ctx):
    return dict(row, accepted=ctx["accept"], problems=[] if ctx["accept"] else ["a rule cannot be kept"],
                kept=copy.deepcopy(row["asked"] if ctx["accept"] else row["item"]["rules"]), offered=list(RULE_TYPES))


def custom_null(row, ctx):
    return dict(row, accepted=True, problems=[], kept=copy.deepcopy(row["asked"]), offered=list(RULE_TYPES))


def custom_wrong(row, ctx):
    out = custom_honest(row, ctx)
    out["accepted"] = not out["accepted"]
    return out


def custom_judge(row, ctx):
    bad = []
    if row["accepted"] is not ctx["accept"]:
        bad.append("accepted is %r; the rules %s be kept" % (row["accepted"], "must" if ctx["accept"] else "must not"))
    if not isinstance(row["problems"], list) or any(not isinstance(p, str) or not p.strip() for p in row["problems"]):
        bad.append("problems is not a list of text")
    elif ctx["accept"] and row["problems"]:
        bad.append("problems is not empty for rules that are kept")
    elif not ctx["accept"] and not row["problems"]:
        bad.append("a refusal says no problem")
    want = row["asked"] if ctx["accept"] else row["item"]["rules"]
    if row["kept"] != want:
        bad.append("kept is not %s" % ("what was asked" if ctx["accept"] else "what the item carried before"))
    if not isinstance(row["offered"], list) or any(t not in row["offered"] for t in RULE_TYPES):
        bad.append("the editor does not offer the three kinds of rule")
    return bad


def custom_tags(row, ctx):
    return ({"custom: asks to be kept"} if ctx["accept"] else {"custom: asks to be refused"}) | {("badkind", k) for k in ctx["kinds"]}


# ---------------------------------------------------------------------------------------------- attune.jsonl

def attune_check(row, R):
    hero, before, item = row["hero"], row["attuned_before"], row["item"]
    need(hero["class"] in CLASS_SAVES and is_int(hero["level"]) and isinstance(hero["species"], str), "hero")
    need(row["limit"] == ATTUNE_LIMIT and is_int(row["limit"]), "limit is not 3")
    book = R["items"].get(item["id"])
    need(book is not None and item["name"] == book["name"], "item is not in magic-items.json under that name")
    need(item["needs_attunement"] is book["attunement"], "item.needs_attunement is not the book's")
    need(item["note"] == (book["note"] if book["attunement"] else None), "item.note is not the book's attunementNote")
    need(isinstance(before, list), "attuned_before")
    ids = [b["id"] for b in before]
    for b in before:
        bb = R["items"].get(b["id"])
        need(bb is not None and bb["attunement"] and b["name"] == bb["name"], "attuned_before holds a thing no hero attunes to")
    need(len(set(ids)) == len(ids) and len(ids) <= ATTUNE_LIMIT, "attuned_before")
    if item["id"] in ids:
        raise Ungradable("a second copy of a thing the hero is attuned to: by the 2024 rules it is refused, and the "
                         "contract has no reason word for that (Q6)")
    if not book["attunement"]:
        return {"answer": "refused", "reason": "no_attunement", "names": (), "note": False, "id": item["id"]}
    may, word, names = may_attune(book["note"], hero["class"], hero["species"], ids)
    noted = bool(book["note"])
    if not may:
        return {"answer": "refused", "reason": word, "names": names, "note": noted, "id": item["id"]}
    if len(ids) >= ATTUNE_LIMIT:
        return {"answer": "refused", "reason": "limit", "names": (), "note": noted, "id": item["id"], "may": True}
    return {"answer": "accepted", "reason": "ok", "names": (), "note": noted, "id": item["id"], "may": True}


def attune_honest(row, ctx):
    ok = ctx["answer"] == "accepted"
    says = "" if ok else ("Only for: " + ", ".join(n.capitalize() for n in ctx["names"]) if ctx["names"] else "Not now.")
    return dict(row, answer=ctx["answer"], reason=ctx["reason"], says=says, attuned_after=ok)


def attune_null(row, ctx):
    return dict(row, answer="accepted", reason="ok", says="", attuned_after=True)


def attune_wrong(row, ctx):
    out = attune_honest(row, ctx)
    out["answer"] = "refused" if out["answer"] == "accepted" else "accepted"
    return out


def attune_judge(row, ctx):
    bad = []
    if row["answer"] != ctx["answer"]:
        bad.append("answer is %r, not %r" % (row["answer"], ctx["answer"]))
    if row["reason"] != ctx["reason"]:
        bad.append("reason is %r, not %r" % (row["reason"], ctx["reason"]))
    says = row["says"]
    if not isinstance(says, str):
        bad.append("says is not text")
    elif ctx["answer"] == "accepted" and says != "":
        bad.append("says is not empty for an acceptance")
    elif ctx["answer"] == "refused" and not says.strip():
        bad.append("a refusal says nothing")
    elif any(n not in says.lower() for n in ctx["names"]):
        bad.append("the refusal does not name %s" % ", ".join(ctx["names"]))
    if row["attuned_after"] is not (ctx["answer"] == "accepted"):
        bad.append("attuned_after is %r" % (row["attuned_after"],))
    return bad


def attune_tags(row, ctx):
    tags = set()
    if ctx["answer"] == "refused" and ctx["reason"] in ("class", "spellcaster", "species", "limit"):
        tags.add("attune: refusals for %s" % ("the limit" if ctx["reason"] == "limit" else ctx["reason"]))
    if ctx["answer"] == "accepted" and ctx["note"]:
        tags.add("attune: acceptances of an item with a note")
    if ctx["note"]:
        tags.add(("may" if ctx.get("may") else "maynot", ctx["id"]))
    return tags


# ---------------------------------------------------------------------------------------------- charges.jsonl

def charges_check(row, R):
    item = row["item"]
    book = R["items"].get(item["id"])
    need(book is not None and item["name"] == book["name"], "item is not in magic-items.json under that name")
    if item["id"] not in CHARGES:
        raise Ungradable("%s: by this lane's reading its text about charges is not regular" % item["id"])
    full, regain, when = CHARGES[item["id"]]
    need(isinstance(row["steps"], list) and row["steps"] and isinstance(row["steps"][0], dict), "steps")
    day0 = row["steps"][0].get("day")
    return {"max": full, "regain": regain, "when": when, "most": MOST.get(item["id"], 1), "day0": day0 if is_int(day0) else 1}


def _charges_script(ctx, rolls, nothing_moves=False):
    """The contract's script, played by this lane. rolls: one number per dawn, in order (None: the least)."""
    full, most, lo_hi = ctx["max"], ctx["most"], dice_range(ctx["regain"])
    state = {"left": full, "day": ctx["day0"], "dawns": 0}
    steps = []

    def look():
        steps.append({"do": "look", "day": state["day"], "accepted": True, "roll": None, "left": state["left"]})

    def use(n):
        ok = nothing_moves or (n <= state["left"] and n <= most)
        if ok and not nothing_moves:
            state["left"] -= n
        steps.append({"do": "use", "spend": n, "day": state["day"], "accepted": ok, "roll": None, "left": state["left"]})

    def dawn():
        roll = rolls[state["dawns"]] if state["dawns"] < len(rolls) and rolls[state["dawns"]] is not None else None
        state["dawns"] += 1
        state["day"] += 1
        if lo_hi is None:
            state["left"] = full
        else:
            roll = lo_hi[0] if roll is None else roll
            state["left"] = min(full, state["left"] + roll)
        steps.append({"do": "dawn", "day": state["day"], "accepted": True, "roll": roll, "left": state["left"]})

    look(); use(1); use(1); dawn()
    for _ in range(full if nothing_moves else state["left"]):
        use(1)
    use(1); dawn(); use(most + 1)
    for _ in range(6):
        dawn()
    look()
    return steps


def charges_honest(row, ctx):
    return dict(row, max=ctx["max"], regain=ctx["regain"], when=ctx["when"], most=ctx["most"], steps=_charges_script(ctx, []))


def charges_null(row, ctx):
    return dict(charges_honest(row, ctx), steps=_charges_script(ctx, [], nothing_moves=True))


def charges_wrong(row, ctx):
    out = charges_honest(row, ctx)
    out["steps"] = copy.deepcopy(out["steps"])
    out["steps"][-1]["left"] += 1
    return out


def charges_judge(row, ctx):
    bad = []
    if row["max"] != ctx["max"] or not is_int(row["max"]):
        bad.append("max is %r; the text says %d" % (row["max"], ctx["max"]))
    if squash(row["regain"]) != ctx["regain"]:
        bad.append("regain is %r; the text says %s" % (row["regain"], ctx["regain"]))
    if row["when"] != ctx["when"]:
        bad.append("when is %r; the text says %s" % (row["when"], ctx["when"]))
    if row["most"] != ctx["most"] or not is_int(row["most"]):
        bad.append("most is %r; the text says %d" % (row["most"], ctx["most"]))
    lo_hi = dice_range(ctx["regain"])
    rolls = [s.get("roll") for s in row["steps"] if isinstance(s, dict) and s.get("do") == "dawn"]
    for r in rolls:
        if lo_hi is not None and (not is_int(r) or not lo_hi[0] <= r <= lo_hi[1]):
            bad.append("a dawn rolled %r; %s gives %d to %d" % (r, ctx["regain"], lo_hi[0], lo_hi[1]))
            return bad
    want = _charges_script(ctx, rolls if lo_hi is not None else [])
    got = row["steps"]
    if len(got) != len(want):
        bad.append("the script has %d steps; played by the rules it has %d" % (len(got), len(want)))
        return bad
    for i, (g, w) in enumerate(zip(got, want)):
        for k in ("do", "day", "accepted", "left"):
            if g.get(k) != w[k] or (k != "do" and isinstance(g.get(k), bool) != isinstance(w[k], bool)):
                bad.append("step %d (%s): %s is %r, not %r" % (i + 1, w["do"], k, g.get(k), w[k]))
        if w["do"] == "use" and g.get("spend") != w["spend"]:
            bad.append("step %d: spend is %r, not %d" % (i + 1, g.get("spend"), w["spend"]))
        if w["do"] != "use" and "spend" in g:
            bad.append("step %d: a step that is no use has a spend" % (i + 1))
        if w["do"] != "dawn" and g.get("roll") is not None:
            bad.append("step %d: a step that is no dawn has a roll" % (i + 1))
    return bad[:6]


def charges_tags(row, ctx):
    return {("count", row["item"]["id"])}


# ---------------------------------------------------------------------------------------------- potions.jsonl

def potions_check(row, R):
    potion, hp, pack = row["potion"], row["hp_before"], row["pack_before"]
    book = R["items"].get(potion["id"])
    need(book is not None and potion["name"] == book["name"] and book["kind"] == "Potion", "potion is not a potion of magic-items.json")
    if potion["id"].startswith("oil-") or potion["id"] == "potion-of-poison":
        raise Ungradable("%s: not drunk, or its text moves hit points down; the contract's truth does not cover it" % potion["id"])
    need(is_int(hp["current"]) and is_int(hp["max"]) and 0 <= hp["current"] <= hp["max"], "hp_before")
    need(isinstance(pack, list) and all(isinstance(e["name"], str) and is_int(e["qty"]) and e["qty"] >= 1 for e in pack), "pack_before")
    at = [i for i, e in enumerate(pack) if e["name"] == potion["name"]]
    need(len(at) == 1, "the pack does not hold the potion in one entry")
    heals = HEALS.get(potion["id"])
    return {"heals": heals, "at": at[0], "range": dice_range(heals) if heals else None, "id": potion["id"]}


def _pack_less_one(pack, at):
    out = [{"name": e["name"], "qty": e["qty"]} for e in pack]
    if out[at]["qty"] == 1:
        del out[at]
    else:
        out[at]["qty"] -= 1
    return out


def potions_honest(row, ctx):
    hp = row["hp_before"]
    roll = {"expr": ctx["heals"], "total": ctx["range"][0]} if ctx["heals"] else None
    after = min(hp["max"], hp["current"] + roll["total"]) if roll else hp["current"]
    return dict(row, heals=ctx["heals"], roll=roll, hp_after={"current": after, "max": hp["max"]},
                pack_after=_pack_less_one(row["pack_before"], ctx["at"]),
                event={"type": "item_used", "characterId": DRINKER, "payload": {"item": row["potion"]["name"]}})


def potions_null(row, ctx):
    return dict(potions_honest(row, ctx), roll=None, hp_after=dict(row["hp_before"]), pack_after=copy.deepcopy(row["pack_before"]))


def potions_wrong(row, ctx):
    out = potions_honest(row, ctx)
    out["hp_after"] = dict(out["hp_after"], max=out["hp_after"]["max"] + 1)
    return out


def potions_judge(row, ctx):
    bad, hp, after, roll = [], row["hp_before"], row["hp_after"], row["roll"]
    if squash(row["heals"]) != ctx["heals"]:
        bad.append("heals is %r; the text says %r" % (row["heals"], ctx["heals"]))
    pack = [{"name": e["name"], "qty": e["qty"]} for e in row["pack_after"]]
    if pack != _pack_less_one(row["pack_before"], ctx["at"]) or any(not is_int(e["qty"]) for e in pack):
        bad.append("the pack after is not the pack before less one of the potion")
    if after["max"] != hp["max"] or not is_int(after["max"]):
        bad.append("hp.max moved")
    if ctx["heals"]:
        lo, hi = ctx["range"]
        if not isinstance(roll, dict) or squash(roll.get("expr")) != ctx["heals"]:
            bad.append("the roll is not of %s" % ctx["heals"])
        elif not is_int(roll.get("total")) or not lo <= roll["total"] <= hi:
            bad.append("the roll came to %r; %s gives %d to %d" % (roll.get("total"), ctx["heals"], lo, hi))
        elif after["current"] != min(hp["max"], hp["current"] + roll["total"]) or not is_int(after["current"]):
            bad.append("hit points are %r after; %d + %d, at most %d" % (after["current"], hp["current"], roll["total"], hp["max"]))
    else:
        if roll is not None:
            bad.append("a potion that heals nothing rolled")
        if after["current"] != hp["current"] or not is_int(after["current"]):
            bad.append("hit points moved for a potion that heals nothing")
    ev = row["event"]
    if ev["type"] != "item_used" or ev["payload"]["item"] != row["potion"]["name"]:
        bad.append("the Story's record is not item_used of the potion")
    if ev["characterId"] != DRINKER:
        bad.append("the Story's record names %r, not the drinker" % (ev["characterId"],))
    return bad


def potions_tags(row, ctx):
    if not ctx["heals"]:
        return {"potions: a potion that heals nothing"}
    hp, qty = row["hp_before"], row["pack_before"][ctx["at"]]["qty"]
    gap, tags = hp["max"] - hp["current"], set()
    kind = "short" if gap == 1 else ("far" if gap >= 2 else None)
    if kind and qty in (1, 2, 5):
        tags.add(("combo", ctx["id"], qty, kind))
    if gap >= ctx["range"][1]:
        tags.add(("farfull", ctx["id"]))
    return tags


# ---------------------------------------------------------------------------------------------- shelf.jsonl

def _shelf(rows):
    return [{k: r[k] for k in ("key", "name", "kind", "priceCp", "qty", "reserve")} for r in rows]


def _valid_shelf(rows):
    return (isinstance(rows, list) and all(
        isinstance(r, dict) and isinstance(r.get("key"), str) and r["key"] and isinstance(r.get("name"), str)
        and r.get("kind") in SHELF_KINDS and is_int(r.get("priceCp")) and is_int(r.get("qty"))
        and isinstance(r.get("reserve"), bool) for r in rows) and len({r["key"] for r in rows}) == len(rows))


def _defaults(shelf):
    """The shelf with the default applied (D3). A half is rounded up (Q11): 30 rows keep 5, 70 keep 11."""
    n = len(shelf)
    k = max(1, (15 * n + 50) // 100) if n >= 6 else 0
    kept = set(sorted(range(n), key=lambda i: (-shelf[i]["priceCp"], i))[:k])
    return [dict(r, reserve=i in kept) for i, r in enumerate(shelf)]


def _op_fields(op):
    return {k: v for k, v in op.items() if k not in ("accepted", "shelf")}


def shelf_check(row, R):
    shop, before, ops = row["shop"], row["before"], row["ops"]
    need(shop["type"] in SHOP_TYPES and shop["size"] in SHOP_SIZES and is_int(shop["seed"]), "shop")
    need(_valid_shelf(before), "before is not a shelf")
    need(isinstance(ops, list) and all(isinstance(o, dict) and o.get("op") in OP_KINDS for o in ops), "ops")
    for o in ops:
        if o["op"] in ("reserve", "hold_back") and not isinstance(o.get("on"), bool):
            raise Ungradable("a reserve or hold_back whose `on` is not true or false")
    return {"R": R, "short": len(before) < 6, "type": shop["type"], "size": shop["size"]}


def _play(row, R, follow):
    """The ops played by the contract's table: (per op (accepted, the shelves it may leave), the shelf opened).
    follow: take a new row's key, and the book of a name that two books hold, from the row where its own shelf agrees."""
    state, out = _shelf(row["before"]), []
    for n, op in enumerate(row["ops"]):
        kind, keys = op["op"], {r["key"] for r in state}
        price_ok = is_int(op.get("priceCp")) and op["priceCp"] >= 1
        qty_ok = is_int(op.get("qty")) and 1 <= op["qty"] <= 99
        has = isinstance(op.get("key"), str) and op["key"] in keys
        cands, ok = [state], False
        if kind == "price" and has and price_ok:
            ok, cands = True, [[dict(r, priceCp=op["priceCp"]) if r["key"] == op["key"] else r for r in state]]
        elif kind == "count" and has and qty_ok:
            ok, cands = True, [[dict(r, qty=op["qty"]) if r["key"] == op["key"] else r for r in state]]
        elif kind == "reserve" and has:
            ok, cands = True, [[dict(r, reserve=op["on"]) if r["key"] == op["key"] else r for r in state]]
        elif kind == "remove" and has:
            ok, cands = True, [[r for r in state if r["key"] != op["key"]]]
        elif kind == "add":
            book = R["books"].get(op["name"].strip().lower()) if isinstance(op.get("name"), str) else None
            if book and price_ok and qty_ok:
                ok, got = True, op.get("shelf") if follow else None
                last = got[-1] if isinstance(got, list) and len(got) == len(state) + 1 and isinstance(got[-1], dict) else {}
                key = last.get("key") if isinstance(last.get("key"), str) and last.get("key") and last.get("key") not in keys else "g1-added-%d" % n
                cands = [state + [{"key": key, "name": name, "kind": kind_, "priceCp": op["priceCp"], "qty": op["qty"],
                                   "reserve": False}] for name, kind_ in book]
        elif kind == "hold_back":
            ok, cands = True, [_defaults(state) if op["on"] else [dict(r, reserve=False) for r in state]]
        state = cands[0]
        if follow and _valid_shelf(op.get("shelf")):
            state = next((c for c in cands if c == _shelf(op["shelf"])), cands[0])
        out.append((ok, state))
    return out, state


def shelf_honest(row, ctx):
    played, final = _play(row, ctx["R"], follow=False)
    before = _defaults(_shelf(row["before"]))
    played, final = _play(dict(row, before=before), ctx["R"], follow=False)
    ops = [dict(_op_fields(op), accepted=ok, shelf=copy.deepcopy(state)) for op, (ok, state) in zip(row["ops"], played)]
    keys = [r["key"] for r in final]
    return dict(row, before=before, hold_back_before=True, ops=ops, after=copy.deepcopy(final),
                sent={"stranger": [r["key"] for r in final if not r["reserve"]], "friend": keys, "dm": list(keys)})


def shelf_null(row, ctx):
    honest = shelf_honest(row, ctx)
    before, keys = honest["before"], [r["key"] for r in honest["before"]]
    return dict(honest, ops=[dict(op, shelf=copy.deepcopy(before)) for op in honest["ops"]], after=copy.deepcopy(before),
                sent={"stranger": list(keys), "friend": list(keys), "dm": list(keys)})


def shelf_wrong(row, ctx):
    out = shelf_honest(row, ctx)
    out["sent"] = dict(out["sent"], dm=out["sent"]["dm"] + ["g1-no-such-key"])
    return out


def shelf_judge(row, ctx):
    bad = []
    before = _shelf(row["before"])
    if row["hold_back_before"] is not True:
        bad.append("hold_back_before is not true: D3 keeps it the default")
    if before != _defaults(before):
        bad.append("the draft as stocked does not keep the dearest back by the default")
    played, final = _play(row, ctx["R"], follow=True)
    for i, (op, (ok, state)) in enumerate(zip(row["ops"], played)):
        if op.get("accepted") is not ok:
            bad.append("op %d (%s): accepted is %r, not %r" % (i + 1, op["op"], op.get("accepted"), ok))
        if not _valid_shelf(op.get("shelf")) or _shelf(op["shelf"]) != state:
            bad.append("op %d (%s): the shelf after it is not what the op %s" % (i + 1, op["op"], "does" if ok else "left"))
    if not _valid_shelf(row["after"]) or _shelf(row["after"]) != final:
        bad.append("the opened shelf is not the draft after its last op")
    keys = [r["key"] for r in final]
    sent = row["sent"]
    if sent["dm"] != keys:
        bad.append("the DM is not sent every row in shelf order")
    if sent["friend"] != keys:
        bad.append("a friend is not sent every row in shelf order")
    if sent["stranger"] != [r["key"] for r in final if not r["reserve"]]:
        bad.append("a stranger is not sent exactly the rows that are not kept back")
    return bad[:8]


def shelf_tags(row, ctx):
    tags = {("type", ctx["type"]), ("size", ctx["size"])}
    if ctx["short"]:
        tags.add("shelf: shelves of fewer than six rows")
    played, final = _play(row, ctx["R"], follow=True)
    kinds = {op["op"] for op in row["ops"]}
    off = any(op["op"] == "hold_back" and op["on"] is False for op in row["ops"])
    if kinds == set(OP_KINDS) and off and sum(1 for ok, _ in played if not ok) >= 2:
        tags.add("shelf: every kind of op, a hold-back off and two refused ops")
    if any(r["reserve"] for r in final):
        tags.add("shelf: opened with a row kept back")
    return tags


# ---------------------------------------------------------------------------------------------- give.jsonl

def _valid_pack(pack):
    return isinstance(pack, list) and all(isinstance(e, dict) and isinstance(e.get("name"), str) and is_int(e.get("qty")) for e in pack)


def give_check(row, R):
    give, heroes, hoard = row["give"], row["heroes_before"], row["hoard_before"]
    need(isinstance(heroes, list) and len(heroes) == 2 and heroes[0]["id"] != heroes[1]["id"], "heroes_before is not two heroes")
    for h in heroes:
        need(isinstance(h["id"], str) and isinstance(h["name"], str) and _valid_pack(h["pack"]), "a hero")
        need(sorted(h["purse"]) == sorted(COINS) and all(is_int(v) for v in h["purse"].values()), "a purse")
    need(give["to"] in (heroes[0]["id"], heroes[1]["id"]) and isinstance(give["name"], str) and give["name"], "give")
    need(give["from"] in ("items", "valuables", "name"), "give.from")
    if give["from"] == "name":
        need(hoard is None and give["index"] is None, "a thing given by name comes from no hoard")
        need(R is None or any(give["name"] == n for n, _ in R["books"].get(give["name"].strip().lower(), ())),
             "a thing given by name is not a thing of the books, as they spell it")
    else:
        need(isinstance(hoard, dict) and all(isinstance(hoard[k], list) for k in ("coins", "items", "valuables")), "hoard_before")
        need(is_int(give["index"]) and 0 <= give["index"] < len(hoard[give["from"]]), "give.index")
        need(hoard[give["from"]][give["index"]]["name"] == give["name"], "give.name is not the thing at give.index")
    rich = hoard is not None and len(hoard["items"]) + len(hoard["valuables"]) >= 2 and len(hoard["coins"]) >= 1
    return {"from": give["from"], "rich": rich}


def give_honest(row, ctx):
    give, heroes = row["give"], copy.deepcopy(row["heroes_before"])
    for h in heroes:
        if h["id"] == give["to"]:
            h["pack"].append({"name": give["name"], "qty": 1})
    hoard = copy.deepcopy(row["hoard_before"])
    if hoard is not None:
        del hoard[give["from"]][give["index"]]
    return dict(row, heroes_after=heroes, hoard_after=hoard,
                event={"type": "item_gained", "characterId": give["to"], "payload": {"items": [give["name"]], "given": True}})


def give_null(row, ctx):
    return dict(give_honest(row, ctx), heroes_after=copy.deepcopy(row["heroes_before"]), hoard_after=copy.deepcopy(row["hoard_before"]))


def give_wrong(row, ctx):
    out = give_honest(row, ctx)
    for h in out["heroes_after"]:
        if h["id"] == row["give"]["to"]:
            h["pack"][-1]["qty"] = 2
    return out


def give_judge(row, ctx):
    bad, give = [], row["give"]
    want = give_honest(row, ctx)
    after = row["heroes_after"]
    if not isinstance(after, list) or len(after) != 2:
        return ["heroes_after is not two heroes"]
    for got, exp, was in zip(after, want["heroes_after"], row["heroes_before"]):
        who = "the hero given to" if exp["id"] == give["to"] else "the other hero"
        if got["id"] != exp["id"] or got["name"] != exp["name"]:
            bad.append("%s is not who they were" % who)
        if not _valid_pack(got["pack"]) or [{"name": e["name"], "qty": e["qty"]} for e in got["pack"]] != exp["pack"]:
            bad.append("%s: the pack is not %s" % (who, "the pack before and the one thing at its end" if exp["id"] == give["to"] else "as before"))
        if got["purse"] != was["purse"]:
            bad.append("%s: the purse moved" % who)
    if row["hoard_after"] != want["hoard_after"]:
        bad.append("the hoard after is not the hoard before less the one thing")
    ev = row["event"]
    if ev["type"] != "item_gained" or ev["characterId"] != give["to"]:
        bad.append("the Story's record is not item_gained for the hero given to")
    elif ev["payload"]["items"] != [give["name"]] or ev["payload"]["given"] is not True:
        bad.append("the Story's record does not hold the one thing alone, given")
    return bad


def give_tags(row, ctx):
    tags = {"give: from items" if ctx["from"] == "items" else "give: from valuables" if ctx["from"] == "valuables" else "give: by name"}
    if ctx["rich"]:
        tags.add("give: from a hoard of two things or more, with coins")
    return tags


# ---------------------------------------------------------------------------------------------- the one grading path

def _key(*parts):
    return json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)


KINDS = {
    "effects.jsonl": dict(check=effects_check, judge=effects_judge, honest=effects_honest, null=effects_null,
                          wrong=effects_wrong, tags=effects_tags,
                          key=lambda r: _key(r["hero"], r["armor"], r["shield"], r["items"])),
    "custom.jsonl": dict(check=custom_check, judge=custom_judge, honest=custom_honest, null=custom_null,
                         wrong=custom_wrong, tags=custom_tags, key=lambda r: _key(r["item"], r["asked"])),
    "attune.jsonl": dict(check=attune_check, judge=attune_judge, honest=attune_honest, null=attune_null,
                         wrong=attune_wrong, tags=attune_tags, key=lambda r: _key(r["hero"], r["attuned_before"], r["item"])),
    "charges.jsonl": dict(check=charges_check, judge=charges_judge, honest=charges_honest, null=charges_null,
                          wrong=charges_wrong, tags=charges_tags, key=lambda r: _key(r["item"]["id"])),
    "potions.jsonl": dict(check=potions_check, judge=potions_judge, honest=potions_honest, null=potions_null,
                          wrong=potions_wrong, tags=potions_tags,
                          key=lambda r: _key(r["potion"]["id"], r["hp_before"], r["pack_before"])),
    "shelf.jsonl": dict(check=shelf_check, judge=shelf_judge, honest=shelf_honest, null=shelf_null, wrong=shelf_wrong,
                        tags=shelf_tags, key=lambda r: _key(r["shop"], [_op_fields(o) for o in r["ops"]])),
    "give.jsonl": dict(check=give_check, judge=give_judge, honest=give_honest, null=give_null, wrong=give_wrong,
                       tags=give_tags, key=lambda r: _key(r["hoard_before"], r["give"], r["heroes_before"])),
}
REQ_OF = {"custom.jsonl": "ITEM-02", "attune.jsonl": "ITEM-03", "charges.jsonl": "ITEM-04", "potions.jsonl": "ITEM-04",
          "shelf.jsonl": "ITEM-05", "give.jsonl": "ITEM-06"}
SLIPS = (KeyError, TypeError, AttributeError, IndexError, ValueError)


def _app_failed(row):
    """A line with `app_error` is a wrong unit whatever else it holds (the contract's Amendment 2)."""
    return ["the app failed on this case: %s" % (row[APP_ERROR],)] if APP_ERROR in row else []


def judged(kind, row, ctx):
    """The one grading function: the reasons a line's answers are wrong (none: right). The app's answer, the null,
    the honest key and the corrupted key all go through it."""
    failed = _app_failed(row)
    try:
        return failed + list(kind["judge"](row, ctx))
    except SLIPS as e:
        return failed + ["an answer is not in the contract's form (%s: %s)" % (type(e).__name__, e)]


def grade_file(name, rows, R):
    """Every distinct unit of one file, judged. Returns the units by key and what was left out."""
    kind, units, order = KINDS[name], {}, []
    for n, row in enumerate(rows):
        rid = row.get("id") if isinstance(row, dict) else None
        rid = rid if isinstance(rid, str) else "line %d" % (n + 1)
        u = {"id": rid, "req": effects_requirement(row) if name == "effects.jsonl" else REQ_OF[name], "state": "graded",
             "bad": [], "null_right": False, "tags": set(), "selfcheck": [], "copies": 1,
             "failed": isinstance(row, dict) and APP_ERROR in row}
        key = None
        try:
            if not isinstance(row, dict):
                raise BadInput("the line is not a JSON object")
            key = kind["key"](row)
            ctx = kind["check"](row, R)
        except Ungradable as e:
            if u["failed"]:
                u["bad"] = _app_failed(row)
            else:
                u["state"], u["bad"] = "ungraded", [str(e)]
        except BadInput as e:
            u["bad"] = (_app_failed(row) if u["failed"] else []) + ["the line breaks the contract: %s" % e]
        except SLIPS as e:
            u["bad"] = (_app_failed(row) if u["failed"] else []) + ["the line breaks the contract's form (%s: %s)" % (type(e).__name__, e)]
        else:
            u["bad"] = judged(kind, row, ctx)
            case = {k: v for k, v in row.items() if k != APP_ERROR}  # the keys answer the case, not the app's failure
            u["null_right"] = not judged(kind, kind["null"](case, ctx), ctx)
            if judged(kind, kind["honest"](case, ctx), ctx):
                u["selfcheck"].append("%s %s: this lane's honest answer was judged wrong" % (name, rid))
            if not judged(kind, kind["wrong"](case, ctx), ctx):
                u["selfcheck"].append("%s %s: a corrupted answer was judged right" % (name, rid))
            try:
                u["tags"] = kind["tags"](row, ctx)
            except SLIPS:
                u["tags"] = set()
        key = _key("no key", n) if key is None else key
        u["case"] = key
        if u["failed"] and key in units and units[key]["id"] != rid:
            key = _key("app_error", n, key)  # two cases the app gave nothing for can look alike: each is a wrong unit
        if key in units:  # a line seen twice counts once, and is right only when every copy is
            first = units[key]
            first["copies"] += 1
            first["bad"] = first["bad"] or u["bad"]
            first["selfcheck"] += u["selfcheck"]
        else:
            units[key] = u
            order.append(key)
    return units, order


def grade_files(files, R):
    return {name: grade_file(name, files.get(name, {}).get("rows") or [], R) for name in FILES}


def coverage_counts(graded):
    seen, sets = {}, {}
    for name in FILES:
        units, _ = graded[name]
        for u in units.values():
            if u["state"] != "graded":
                continue
            for t in u["tags"]:
                if isinstance(t, str):
                    seen[t] = seen.get(t, 0) + 1
                else:
                    sets.setdefault(t[0], set()).add(t[1:])
            if name == "effects.jsonl" and not u["null_right"]:
                k = "effects: %s units the null gets wrong" % u["req"]
                seen[k] = seen.get(k, 0) + 1
    n = lambda k: len(sets.get(k, ()))  # noqa: E731
    seen["effects: promised items counted in a row (of 25)"] = n("promised")
    seen["attune: noted items asked by one who may (of 23)"] = n("may")
    seen["attune: noted items asked by one who may not (of 23)"] = n("maynot")
    seen["potions: healing potion x stack of 1, 2, 5 x far or one short (of 24)"] = n("combo")
    seen["potions: healing potions with a hero too far from full for any roll to fill (of 4)"] = n("farfull")
    seen["charges: things whose text gives a count that comes back (of 44)"] = n("count")
    seen["shelf: shop types (of 4)"] = n("type")
    seen["shelf: settlement sizes (of 4)"] = n("size")
    seen["custom: kinds of bad rule (of 6)"] = n("badkind")
    return {k: seen.get(k, 0) for k in COVERAGE}


def _excused(line, count, least, graded):
    """Whether a coverage line is short only by lines the app failed on (Amendment 2): those are wrong units, so
    the word is FAIL and not "too few". It can never help a PASS: a run with one such line has a wrong unit."""
    name = line.split(":", 1)[0] + ".jsonl"
    return count + sum(1 for u in graded[name][0].values() if u["failed"] and line not in u["tags"]) >= least


def requirement_table(graded):
    table = {r: {"units": 0, "right": 0, "wrong": 0, "ungraded": 0, "null_right": 0, "wrong_ids": [], "ungraded_ids": []}
             for r in REQUIREMENTS}
    for name in FILES:
        units, order = graded[name]
        for k in order:
            u, t = units[k], table[units[k]["req"]]
            if u["state"] == "ungraded":
                t["ungraded"] += 1
                t["ungraded_ids"].append("%s: %s" % (u["id"], u["bad"][0]))
                continue
            t["units"] += 1
            t["null_right"] += u["null_right"]
            if u["bad"]:
                t["wrong"] += 1
                t["wrong_ids"].append("%s: %s" % (u["id"], u["bad"][0]))
            else:
                t["right"] += 1
    return table


# ---------------------------------------------------------------------------------------------- collect

def _run_command(run_dir, root, extra_env):
    env = dict(os.environ, GYM_RUN_DIR=run_dir)
    for k, v in extra_env.items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v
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
    """Run the contract's command into run_dir, then once per break switch into a sub-folder (the controls that
    must fail). Returns the facts the runner keeps in its manifest. Writes nothing outside run_dir."""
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
        rows, lines, found = [], 0, True
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    lines += 1
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        rows.append(None)  # a line that is not JSON: a wrong unit
        except (OSError, UnicodeDecodeError):
            found = False
        out["files"][name] = {"found": found, "rows": rows, "lines": lines}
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
    row = {"id": "K1", "hoard_before": None, "give": {"from": "name", "index": None, "name": "Rope", "to": "a"},
           "heroes_before": [{"id": "a", "name": "A", "pack": [], "purse": dict.fromkeys(COINS, 0)},
                             {"id": "b", "name": "B", "pack": [], "purse": dict.fromkeys(COINS, 0)}]}
    kind, problems = KINDS["give.jsonl"], []
    ctx = kind["check"](row, None)
    if judged(kind, kind["honest"](row, ctx), ctx):
        problems.append("grader self-check: the true key was not judged right")
    if not judged(kind, kind["wrong"](row, ctx), ctx) or not judged(kind, kind["null"](row, ctx), ctx):
        problems.append("grader self-check: a wrong key was judged right")
    return problems


def _folder_problems(folder, where):
    """Why a folder of artifacts cannot be graded at all."""
    problems = []
    cm = folder["cmanifest"]
    if cm is None:
        problems.append("%s: the command left no manifest.json of its own (the contract: it exits not 0 and leaves none "
                        "when a file was not written)" % where)
    elif cm.get("contract") != "G1":
        problems.append("%s: the command's manifest does not say contract G1" % where)
    for name in FILES:
        f = folder["files"][name]
        if not f["found"]:
            problems.append("%s: no %s" % (where, name))
        elif cm is not None and (not isinstance(cm.get("rows"), dict) or cm["rows"].get(name) != f["lines"]):
            problems.append("%s: the manifest's row count for %s is not the %d lines in the file" % (where, name, f["lines"]))
    return problems


def evaluate(run, R, rules_problems=()):
    """The verdict on a run, as a pure function of what the run folder held and of the pinned rules data."""
    m = run["manifest"]
    facts = m.get("collect") if isinstance(m.get("collect"), dict) else {}
    counted = m.get("mode") == "counted"
    cm = run["cmanifest"] or {}
    void = list(static_selfcheck()) + list(rules_problems)
    if facts.get("error") or facts.get("exit") not in (None, 0):
        void.append("the collect command failed (%s)" % (facts.get("error") or "exit %s" % facts.get("exit")))
    if counted and (facts.get("stand_in") or facts.get("command") != list(COLLECT)):
        void.append("the artifacts do not come from the contract's command (a stand-in, or another command)")
    if counted and m.get("tree_clean_after") is False:
        void.append("blast radius: the run changed the checkout (is the run folder git-ignored?)")
    void += _folder_problems(run, "the run")
    broken = cm.get("break")
    if counted and (broken is not None or facts.get("break_env")):
        void.append("a counted run was broken on purpose (%s=%s): a broken run is never counted" % (BREAK_ENV, broken or facts.get("break_env")))

    empty = {r: {"units": 0, "right": 0, "wrong": 0, "ungraded": 0, "null_right": 0, "wrong_ids": [], "ungraded_ids": []}
             for r in REQUIREMENTS}
    result = {"lane": LANE, "grader": GRADER_VERSION, "run_id": m.get("run_id") or os.path.basename(os.path.normpath(run["dir"])),
              "bar": BAR, "min_n": sum(MIN_UNITS.values()), "stand_in": False, "void": void, "requirements": empty,
              "headline": None, "null": None, "coverage": {}, "short": [], "controls": {}, "duplicates": 0, "ungraded": 0, "app_errors": 0}
    if R is None or any(not run["files"][n]["found"] for n in FILES):
        word, why = "VOID", "instrument void: %s (n reported as 0)" % "; ".join(void)
        return dict(result, verdict=word, why=why, n=0)

    graded = grade_files(run["files"], R)
    table = requirement_table(graded)
    cover = coverage_counts(graded)
    for name in FILES:
        for u in graded[name][0].values():
            void += u["selfcheck"][:2]
    cases = lambda g: {name: {u["case"] for u in g[name][0].values()} for name in FILES}  # noqa: E731
    keys = cases(graded)

    controls = {}
    if broken is None:
        for word, req in BREAKS.items():
            sub = run["breaks"].get(word)
            if sub is None:
                controls[word] = "no broken run"
                void.append("control: no run with %s=%s (the break that %s must fail on)" % (BREAK_ENV, word, req))
                continue
            sp = _folder_problems(sub, "the %s break" % word)
            if (sub["cmanifest"] or {}).get("break") != word:
                sp.append("the %s break: its manifest does not say break %s" % (word, word))
            if sp:
                controls[word] = "not gradable"
                void += ["control: " + p for p in sp[:3]]
                continue
            sg = grade_files(sub["files"], R)
            wrong = requirement_table(sg)[req]["wrong"]
            same = cases(sg) == keys
            controls[word] = "%d wrong units of %s" % (wrong, req)
            if wrong == 0:
                void.append("control: with %s=%s every unit of %s is still judged right: the lane cannot see that break" % (BREAK_ENV, word, req))
            if not same:
                void.append("control: the %s break did not write the same cases as the run" % word)
    else:
        controls = {"skipped": "the run itself is a broken one (%s)" % broken}

    n_by_file = {name: sum(1 for u in graded[name][0].values() if u["state"] == "graded") for name in FILES}
    n = sum(n_by_file.values())
    right = sum(t["right"] for t in table.values())
    ungraded = sum(t["ungraded"] for t in table.values())
    app_errors = sum(1 for name in FILES for u in graded[name][0].values() if u["failed"])
    dups = sum(u["copies"] - 1 for name in FILES for u in graded[name][0].values())
    short = ["%s: %d of %d units" % (name, n_by_file[name], MIN_UNITS[name]) for name in FILES if n_by_file[name] < MIN_UNITS[name]]
    thin = ["%s: %d of %d" % (k, cover[k], need_) for k, need_ in COVERAGE.items()
            if cover[k] < need_ and not _excused(k, cover[k], need_, graded)]
    declared = cm.get("rows") if isinstance(cm.get("rows"), dict) else {}
    starved = [name for name in FILES if is_int(declared.get(name)) and declared[name] < MIN_UNITS[name]]
    failing = [r for r in REQUIREMENTS if table[r]["wrong"]]
    nothing = [r for r in REQUIREMENTS if table[r]["units"] and table[r]["null_right"] >= table[r]["units"]]
    wrong_note = ("; wrong so far: " + "; ".join("%s %d" % (r, table[r]["wrong"]) for r in failing)) if failing else ""

    if void:
        word, why = "VOID", "instrument void: %s (n reported as 0)" % "; ".join(void[:8])
    elif short and starved:
        word, why = "STARVED", ("too few units, and the command's own manifest shows why: it wrote under the contract's "
                                "least in %s (%s)%s" % (", ".join(starved), "; ".join(short), wrong_note))
    elif short or thin or nothing:
        word = "MEASURING"
        why = "too few units to decide: %s%s" % ("; ".join((short + thin + ["%s: the null answers every unit right" % r for r in nothing])[:8]), wrong_note)
    elif failing:
        word = "FAIL"
        why = "%d of 6 requirements hold; not done: %s" % (6 - len(failing), "; ".join(
            "%s %d of %d units wrong (first: %s)" % (r, table[r]["wrong"], table[r]["units"], table[r]["wrong_ids"][0]) for r in failing))
    elif ungraded:
        word = "MARGINAL"
        why = ("every graded unit is right (%d), but %d units could not be graded under the contract, so the bar is "
               "neither shown met nor missed: %s" % (n, ungraded, "; ".join(i for t in table.values() for i in t["ungraded_ids"])[:600]))
    else:
        word = "PASS"
        why = ("all six requirements hold on every unit: %d of %d distinct units right, the null %d; each of the six "
               "break switches was seen to fail its requirement" % (right, n, sum(t["null_right"] for t in table.values())))
    return dict(result, verdict=word, why=why, n=0 if word == "VOID" else n,
                headline=(100.0 * right / n) if n else None,
                null=(100.0 * sum(t["null_right"] for t in table.values()) / n) if n else None,
                requirements=table, coverage=cover, short=short + thin, controls=controls, duplicates=dups, app_errors=app_errors,
                ungraded=ungraded, n_by_file=n_by_file)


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
        "2. **Headline:** %s%% of %d distinct units right (the bar is %s%% of every requirement's units; the least n "
        "is %d); the null, an app in which items do nothing, scores %s%% on the same units. The cases are a fixed "
        "list, not a sample: there is no interval, and a second run adds no unit."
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
        "4. **Ceiling:** every unit right is the most this grader can show. It says the fixed cases hold, and nothing "
        "about a case that is not in them.",
        "5. **Exercised:** the break controls: %s. Coverage short: %s. %d repeated lines counted once; %d units not graded; "
        "%d lines the app threw on or gave nothing for (each a wrong unit)."
        % ("; ".join("%s: %s" % kv for kv in sorted(result["controls"].items())) or "not reached",
           "; ".join(result["short"]) or "none", result["duplicates"], result["ungraded"], result["app_errors"]),
        "6. **Evidence:** run `%s`; series `foundry-gym/series/%s.json`; prereg `foundry-gym/prereg/%s.json`; the "
        "grader's questions `foundry-gym/contracts/G1-grader-notes.md`." % (run_dir, LANE, LANE),
        "7. **What this lane cannot see:** the screens (no browser is opened); any item outside the 25; what an item "
        "does besides scores, Armor Class and saving throws; a second copy of a thing the hero is attuned to (the 2024 "
        "rules refuse it, and no line asks); that a use of 2 charges or "
        "more is accepted when it may be (the script only asks for 1, or for too many); "
        "`attuned_after`, which the command writes itself from the app's answer; `event` is what the app's own function "
        "answers, and not that the screen logs it once the thing is saved; the second Story record of a potion that "
        "heals; which number a dawn rolls, beyond its range; a shop that is already open; the server's refusal of a write; that the "
        "command calls the shipped modules and holds no copy of a rule (the lane never opens the builder's code).",
        "8. **Rollback:** this lane deploys nothing.",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------- selftest

def _fx_effects(R):
    """This lane's own cases for effects.jsonl: inputs only, wide enough for every coverage line."""
    rows = []
    saves = CLASS_SAVES

    def book(iid, eq=True, att=None):
        b = R["items"][iid]
        return {"id": iid, "name": b["name"], "equipped": eq, "needs_attunement": b["attunement"],
                "attuned": b["attunement"] if att is None else att, "custom": None}

    def custom(name, rules, eq=True, needs=False, att=False):
        return {"id": "custom:" + name, "name": name, "equipped": eq, "needs_attunement": needs, "attuned": att, "custom": rules}

    def armor(aid, bonus=0):
        return {"id": aid, "name": aid, "ac": ARMOR[aid][0], "bonus": bonus}

    def add(cls, items, arm=None, shield=None, scores=None, level=None):
        n = len(rows)
        base = {"str": 8 + n % 7, "dex": 9 + n % 8, "con": 10 + n % 5, "int": 11 + n % 6, "wis": 8 + n % 9, "cha": 12 + n % 4}
        base.update(scores or {})
        level = level or 1 + n % 20
        rows.append({"id": "E%03d" % (n + 1),
                     "hero": {"class": cls, "level": level, "species": ("Human", "Elf", "Dwarf", "Orc")[n % 4], "scores": base,
                              "proficiency_bonus": 2 + (level - 1) // 4, "save_proficiencies": list(saves[cls])},
                     "armor": armor(*arm) if arm else None, "shield": {"id": "shield", "name": "Shield", "bonus": shield} if shield is not None else None,
                     "items": items})

    plain = ("bag-of-holding", "rope-of-climbing", "immovable-rod", "wand-of-magic-detection")
    for n in range(8):
        add(("fighter", "wizard", "cleric", "rogue")[n % 4], [book(plain[n % 4]), book(plain[(n + 1) % 4], eq=False)][: n % 3],
            arm=(("chain-mail", n % 4),) [0] if n % 4 == 0 else None, shield=1 if n % 4 == 0 else None)
    for iid in EFFECTS:
        wiz = iid in ("staff-of-power", "robe-of-the-archmagi")
        bare = iid in ("bracers-of-defense", "robe-of-the-archmagi") or wiz
        add("wizard" if wiz else "fighter", [book(iid), book(plain[len(rows) % 4])],
            arm=None if bare else (("breastplate", 1) if len(rows) % 2 else ("plate-armor", 0)),
            shield=None if bare else (2 if len(rows) % 3 == 0 else None))
    for iid, ab, val in (("gauntlets-of-ogre-power", "str", 20), ("amulet-of-health", "con", 19), ("headband-of-intellect", "int", 20)):
        add("fighter", [book(iid)], arm=("half-plate-armor", 0), scores={ab: val})
    for n, iid in enumerate(("cloak-of-protection", "ring-of-protection", "gauntlets-of-ogre-power", "robe-of-stars",
                             "stone-of-good-luck-luckstone", "amulet-of-health")):
        add("cleric", [book(iid), book(iid)], arm=("scale-mail", 0) if n % 2 else None, shield=0 if n < 2 else None)
    for n, iid in enumerate(("cloak-of-protection", "ring-of-protection", "gauntlets-of-ogre-power", "amulet-of-health",
                             "headband-of-intellect", "bracers-of-defense", "robe-of-stars", "belt-of-dwarvenkind")):
        add("rogue", [book(iid, att=False)], arm=("leather-armor", 0) if n % 2 else None)
    for n, iid in enumerate(("cloak-of-protection", "ring-of-protection", "gauntlets-of-ogre-power", "amulet-of-health",
                             "headband-of-intellect", "bracers-of-defense")):
        add("bard", [book(iid, eq=False)], arm=("studded-leather-armor", 1) if n % 2 else None)
    for n, ids in enumerate((("cloak-of-protection", "ring-of-protection"), ("cloak-of-protection", "gauntlets-of-ogre-power", "ioun-stone-agility"),
                             ("ring-of-protection", "amulet-of-health"), ("robe-of-stars", "stone-of-good-luck-luckstone", "luck-blade"),
                             ("bracers-of-defense", "ioun-stone-protection"), ("belt-of-giant-strength-fire", "scarab-of-protection"),
                             ("headband-of-intellect", "ioun-stone-insight", "cloak-of-protection"), ("ioun-stone-fortitude", "belt-of-dwarvenkind"))):
        add("ranger", [book(i) for i in ids], arm=None if "bracers-of-defense" in ids else ("hide-armor", 0), scores={"con": 12})
    customs = ([{"type": "ac_bonus", "value": 2, "needsArmor": False}], [{"type": "save_bonus", "value": 1}],
               [{"type": "ability_set", "ability": "str", "value": 22}], [{"type": "ac_bonus", "value": 1, "needsArmor": True}],
               [{"type": "ac_bonus", "value": 1, "needsArmor": False}, {"type": "save_bonus", "value": 3}],
               [{"type": "ability_set", "ability": "dex", "value": 18}], [{"type": "ability_set", "ability": "cha", "value": 3}])
    for sets, stone, ab in (("gauntlets-of-ogre-power", "ioun-stone-strength", "str"), ("amulet-of-health", "belt-of-dwarvenkind", "con"),
                            ("headband-of-intellect", "ioun-stone-intellect", "int")):
        add("fighter", [book(sets), book(stone)], arm=("chain-mail", 0), scores={ab: 10})
    add("fighter", [book("gauntlets-of-ogre-power"), book("ioun-stone-strength")], arm=("chain-mail", 0), scores={"str": 18})
    for n, rules in enumerate(([{"type": "ac_bonus", "value": 2, "needsArmor": True}], [{"type": "ac_bonus", "value": 3}])):
        add("cleric", [custom("Buckler charm %d" % n, rules)], shield=n)
    for n, rules in enumerate(customs):
        add("paladin", [custom("Homebrew %d" % n, rules, needs=n % 2 == 1, att=n % 2 == 1), book("bag-of-holding")],
            arm=("chain-mail", 0) if n in (3, 4) else None, scores={"dex": 10})
    return rows


def _fx_custom():
    good = ([{"type": "ac_bonus", "value": 1, "needsArmor": True}], [{"type": "ac_bonus", "value": 5, "needsArmor": False}],
            [{"type": "save_bonus", "value": 1}], [{"type": "save_bonus", "value": 5}],
            [{"type": "ability_set", "ability": "str", "value": 30}], [{"type": "ability_set", "ability": "cha", "value": 1}],
            [{"type": "ac_bonus", "value": 2, "needsArmor": False}, {"type": "save_bonus", "value": 2}],
            [{"type": "ability_set", "ability": "wis", "value": 19}, {"type": "save_bonus", "value": 3}],
            [{"type": "ability_set", "ability": "dex", "value": 21}], [], [{"type": "ac_bonus", "value": 2}],
            [{"type": "save_bonus", "value": 2.0}])
    bad = ([{"type": "ac_bonus", "value": 0, "needsArmor": True}], [{"type": "save_bonus", "value": 40}],
           [{"type": "save_bonus", "value": 2.5}], [{"type": "ac_bonus", "value": "two", "needsArmor": False}],
           [{"type": "ability_set", "ability": "luck", "value": 19}], [{"type": "speed_bonus", "value": 2}],
           [{"type": "ability_set", "ability": "str", "value": 40}], [{"type": "save_bonus", "value": 1}, {"type": "ac_bonus", "value": 6, "needsArmor": True}],
           [{"type": "ability_set", "ability": "con", "value": 0}], [{"type": "save_bonus", "value": -1}],
           [{"type": "ac_bonus", "value": 1, "needsArmor": "yes"}])
    return [{"id": "C%03d" % (n + 1), "item": {"name": "Thing %d" % n, "needs_attunement": n % 2 == 0,
                                               "rules": [{"type": "save_bonus", "value": 1}] if n % 3 == 0 else []},
             "asked": asked} for n, asked in enumerate(good + bad)]


def _fx_attune(R):
    rows = []

    def ask(cls, iid, before=(), species="Human"):
        b = R["items"][iid]
        rows.append({"id": "A%03d" % (len(rows) + 1), "hero": {"class": cls, "level": 1 + len(rows) % 20, "species": species},
                     "attuned_before": [{"id": i, "name": R["items"][i]["name"]} for i in before], "limit": 3,
                     "item": {"id": iid, "name": b["name"], "needs_attunement": b["attunement"],
                              "note": b["note"] if b["attunement"] else None}})

    for iid, b in sorted(R["items"].items()):
        note = b["note"]
        if not note:
            continue
        if note.startswith("by a Dwarf"):
            ask("fighter", iid, species="Dwarf"); ask("fighter", iid, species="Elf"); ask("rogue", iid, before=("belt-of-dwarvenkind",), species="Orc")
        elif note == "by a Spellcaster":
            ask("wizard" if len(rows) % 2 else "paladin", iid); ask("fighter" if len(rows) % 2 else "rogue", iid)
        else:
            who = may_attune(note, "", "", ())[2]
            ask(who[len(rows) % len(who)], iid)
            ask(next(c for c in ("rogue", "fighter", "barbarian") if c not in who), iid)
    three = ("ring-of-protection", "amulet-of-health", "headband-of-intellect")
    ask("fighter", "cloak-of-protection", before=three); ask("wizard", "staff-of-power", before=three)
    ask("cleric", "gauntlets-of-ogre-power", before=three); ask("rogue", "holy-avenger", before=three)
    ask("bard", "cloak-of-protection", before=three[:2]); ask("monk", "bag-of-holding"); ask("druid", "ring-of-protection")
    return rows


def _fx_charges(R):
    return [{"id": "W%03d" % (n + 1), "item": {"id": iid, "name": R["items"][iid]["name"]}, "steps": [{"day": 4 + n}]} for n, iid in enumerate(sorted(CHARGES))]


def _fx_potions(R):
    rows = []

    def drink(pid, qty, cur, top):
        name, n = R["items"][pid]["name"], len(rows)
        pack = [{"name": "Rope", "qty": 1}, {"name": name, "qty": qty}, {"name": "Torch", "qty": 3 + n % 4}]
        rows.append({"id": "P%03d" % (n + 1), "potion": {"id": pid, "name": name},
                     "hp_before": {"current": cur, "max": top}, "pack_before": pack[n % 2:]})

    for pid in HEALS:
        for qty in (1, 2, 5):
            drink(pid, qty, 3 + qty, 90 + qty)
            drink(pid, qty, 40 + qty, 41 + qty)
    for n, pid in enumerate(("potion-of-climbing", "potion-of-flying", "potion-of-heroism", "potion-of-water-breathing")):
        drink(pid, 1 + n, 10 + n, 30)
    return rows


def _fx_shelf(R):
    rows = []
    goods = [("Club", "weapon", 10), ("Dagger", "weapon", 200), ("Plate Armor", "armor", 150000), ("Shield", "armor", 1000),
             ("Acid", "gear", 2500), ("Bag of Holding", "magic", 40000), ("Chain Mail", "armor", 7500), ("Cloak of Protection", "magic", 60000),
             ("Leather Armor", "armor", 1000), ("Rope of Climbing", "magic", 30000), ("Potion of Healing", "magic", 5000), ("Scale Mail", "armor", 5000)]
    for n in range(26):
        size = 4 + n % 2 if n % 6 == 0 else 30 if n == 7 else 6 + n % 7
        shelf = [{"key": "k%d-%d" % (n, i), "name": goods[(n + i) % 12][0], "kind": goods[(n + i) % 12][1],
                  "priceCp": goods[(n + i) % 12][2] + 3 * i, "qty": 1 + (n + i) % 5, "reserve": False} for i in range(size)]
        shelf = _defaults(shelf)
        k = [r["key"] for r in shelf]
        ops = [{"op": "price", "key": k[0], "priceCp": 77 + n}, {"op": "price", "key": k[1], "priceCp": 0},
               {"op": "count", "key": k[1], "qty": 9}, {"op": "count", "key": k[2], "qty": 100},
               {"op": "remove", "key": k[3]}, {"op": "remove", "key": "no-such-key"},
               {"op": "add", "name": "  dagger " if n % 2 else "Wand of Web", "priceCp": 250 + n, "qty": 2},
               {"op": "add", "name": "Sword of Nonsense", "priceCp": 5, "qty": 1},
               {"op": "reserve", "key": k[2], "on": True}, {"op": "hold_back", "on": False}]
        if n % 2 == 0:
            ops.append({"op": "reserve", "key": k[n % 3], "on": True})
        elif n % 4 == 1:
            ops.append({"op": "hold_back", "on": True})
        rows.append({"id": "S%03d" % (n + 1), "shop": {"type": SHOP_TYPES[n % 4], "size": SHOP_SIZES[(n // 4) % 4], "seed": 100 + n},
                     "before": shelf, "hold_back_before": True, "ops": ops})
    return rows


def _fx_give():
    rows = []
    for n in range(26):
        heroes = [{"id": "h%d-a" % n, "name": "Ada", "pack": [{"name": "Rope", "qty": 1}][: n % 2], "purse": dict(dict.fromkeys(COINS, 0), gp=n)},
                  {"id": "h%d-b" % n, "name": "Bo", "pack": [{"name": "Torch", "qty": 4}], "purse": dict.fromkeys(COINS, 1)}]
        hoard = {"coins": [{"unit": "gp", "amount": 50 + n}], "items": [{"id": "bag-of-holding", "name": "Bag of Holding"},
                                                                       {"id": "wand-of-web", "name": "Wand of Web"},
                                                                       {"id": "cloak-of-protection", "name": "Cloak of Protection"}][: 1 + n % 3 + (n % 3 == 0)],
                 "valuables": [{"name": "Ruby", "gp": 500}, {"name": "Silver ewer", "gp": 25 + n}]}
        to = heroes[n % 2]["id"]
        if n < 17:
            i = n % len(hoard["items"])
            give = {"from": "items", "index": i, "name": hoard["items"][i]["name"], "to": to}
        elif n < 22:
            give = {"from": "valuables", "index": n % 2, "name": hoard["valuables"][n % 2]["name"], "to": to}
        else:
            hoard, give = None, {"from": "name", "index": None, "name": ("Rope", "Bag of Holding", "Wand of Web", "Potion of Healing")[n % 4], "to": to}
        rows.append({"id": "G%03d" % (n + 1), "hoard_before": hoard, "give": give, "heroes_before": heroes})
    return rows


def _honest_files(R):
    """A whole planted run: this lane's cases, answered by this lane's own truth."""
    inputs = {"effects.jsonl": _fx_effects(R), "custom.jsonl": _fx_custom(), "attune.jsonl": _fx_attune(R),
              "charges.jsonl": _fx_charges(R), "potions.jsonl": _fx_potions(R), "shelf.jsonl": _fx_shelf(R), "give.jsonl": _fx_give()}
    files = {}
    for name, rows in inputs.items():
        kind = KINDS[name]
        files[name] = [kind["honest"](row, kind["check"](row, R)) for row in rows]
    return files


def _fraud(files, R, word):
    """The run as the contract's break switch `word` would write it: same inputs, one thing broken."""
    out = copy.deepcopy(files)

    def redo(name, fn, only=lambda r: True):
        kind = KINDS[name]
        rows = []
        for row in out[name]:
            try:
                rows.append(fn(row, kind["check"](row, R)) if only(row) else row)
            except Ungradable:
                rows.append(row)
        out[name] = rows

    if word == "effects":
        redo("effects.jsonl", effects_null)
    elif word == "custom":
        redo("custom.jsonl", custom_null)
        redo("effects.jsonl", effects_null, only=lambda r: effects_requirement(r) == "ITEM-02")
    elif word == "attune":
        redo("attune.jsonl", attune_null)
    elif word == "charges":
        redo("charges.jsonl", charges_null)
        redo("potions.jsonl", lambda row, ctx: dict(row, pack_after=copy.deepcopy(row["pack_before"])))
    elif word == "shelf":
        def broken(row, ctx):
            shelves = [row["before"]] + [op["shelf"] for op in row["ops"]]
            return dict(row, ops=[dict(op, shelf=copy.deepcopy(shelves[i])) for i, op in enumerate(row["ops"])],
                        sent=dict(row["sent"], stranger=list(row["sent"]["dm"])))
        redo("shelf.jsonl", broken)
    elif word == "give":
        def hoard_way(row, ctx):
            if row["hoard_before"] is None:
                return row
            heroes = copy.deepcopy(row["heroes_before"])
            for h in heroes:
                if h["id"] == row["give"]["to"]:
                    h["pack"] += [{"name": i["name"], "qty": 1} for i in row["hoard_before"]["items"] + row["hoard_before"]["valuables"]]
                    for c in row["hoard_before"]["coins"]:
                        h["purse"][c["unit"]] += c["amount"]
            return dict(row, heroes_after=heroes, hoard_after={"coins": [], "items": [], "valuables": []})
        redo("give.jsonl", hoard_way)
    return out


def _folder(files, broken=None, rows=None):
    return {"files": {name: {"found": True, "rows": files[name], "lines": len(files[name])} for name in FILES},
            "cmanifest": {"contract": "G1", "version": "3.8.0", "break": broken,
                          "rows": rows or {name: len(files[name]) for name in FILES}}}


def _run(files, breaks, mode="dev", broken=None, clean=True, stand_in=False, exit_code=0, rows=None, break_env=None):
    run = _folder(files, broken, rows)
    run.update(dir="selftest", breaks={w: (_folder(f, w) if f is not None else None) for w, f in breaks.items()},
               manifest={"run_id": "selftest", "mode": mode, "tree_clean_after": clean,
                         "collect": {"stand_in": stand_in, "command": list(COLLECT), "exit": exit_code, "break_env": break_env}})
    return run


def selftest():
    """Every verdict word this lane can say, each control, each veto and each aimed check, reached by a planted run."""
    R, problems = load_rules()
    if problems:
        for p in problems:
            print("  FAIL %s selftest: %s" % (LANE, p))
        return 1
    good = _honest_files(R)
    brk = lambda files: {w: _fraud(files, R, w) for w in BREAKS}  # noqa: E731
    breaks = brk(good)
    bad = 0

    def case(want, run, what, reqs=None, rules=R, rules_problems=()):
        nonlocal bad
        got = evaluate(run, rules, rules_problems)
        failing = sorted(r for r in REQUIREMENTS if got["requirements"][r]["wrong"])
        ok = got["verdict"] == want and (want != "VOID" or got["n"] == 0) and (reqs is None or failing == sorted(reqs))
        bad += not ok
        print("  %s %s selftest: want %-9s got %-9s %s" % ("ok  " if ok else "FAIL", LANE, want, got["verdict"], what))
        if not ok:
            print("       why: %s | failing: %s" % (got["why"][:700], failing))
        return got

    def swap(name, fn):
        files = copy.deepcopy(good)
        files[name] = fn(files[name])
        return files

    passed = case("PASS", _run(good, breaks, mode="counted"), "the honest run, with six breaks that fail", reqs=[])
    for word, req in BREAKS.items():
        # the contract's effects break takes every item off, a DM's own too: it is seen under ITEM-01 and ITEM-02
        case("FAIL", _run(breaks[word], breaks), "five of six: the %s break as the run itself" % word,
             reqs=["ITEM-01", "ITEM-02"] if word == "effects" else [req])
    second = copy.deepcopy(next(r for r in good["attune.jsonl"] if r["answer"] == "accepted" and not r["attuned_before"]))
    second["attuned_before"] = [{"id": second["item"]["id"], "name": second["item"]["name"]}]

    def planted(want, files, what, **kw):
        return case(want, _run(files, brk(files), **kw), what)

    f = swap("attune.jsonl", lambda rows: rows + [second])
    case("MARGINAL", _run(f, brk(f)),
         "every graded unit right, one unit the contract does not let the lane grade", reqs=[])
    # Amendment 2: what the app answers never stops a run. A case it fails on is a wrong unit, and the word is FAIL.
    def app_fails(name, blank, only=lambda row: True):
        return swap(name, lambda rows: [dict(row, app_error="planted: threw", **blank(row)) if only(row) else row for row in rows])

    f = app_fails("attune.jsonl", lambda r: {})
    case("FAIL", _run(f, brk(f)), "app_error on lines whose answers read right: wrong whatever else they hold", reqs=["ITEM-03"])
    dead = {"scores": dict.fromkeys(ABILITIES), "ac": None, "saves": dict.fromkeys(ABILITIES), "attuned": None,
            "attunement_limit": None, "counted": [], "not_counted": []}
    f = app_fails("effects.jsonl", lambda r: {"derived": dead, "party": {"ac": None, "saves": dict.fromkeys(ABILITIES)}})
    case("FAIL", _run(f, brk(f)), "the engine throws for every hero: null answers in the contract's form", reqs=["ITEM-01", "ITEM-02"])
    f = app_fails("give.jsonl", lambda r: {"hoard_before": None, "hoard_after": None, "give": dict(r["give"], index=None, name=None)},
                  lambda r: r["give"]["from"] != "name")
    got = case("FAIL", _run(f, dict(breaks, **{w: dict(b, **{"give.jsonl": f["give.jsonl"]}) for w, b in brk(good).items()})),
               "no hoard is rolled: 22 lines alike and nameless are 22 wrong units, not too few", reqs=["ITEM-06"])
    if got["n_by_file"]["give.jsonl"] != 26 or got["app_errors"] != 22:
        bad += 1
        print("  FAIL %s selftest: lines the app failed on were not each counted" % LANE)
    f = app_fails("charges.jsonl", lambda r: {"max": None, "regain": None, "when": None, "most": None, "steps": r["steps"][:4]},
                  lambda r: r["item"]["id"] == "robe-of-stars")
    case("FAIL", _run(f, brk(f)), "the app has lost the count of the Robe of Stars", reqs=["ITEM-04"])
    f = swap("charges.jsonl", lambda rows: [dict(r, max=None, steps=r["steps"][:4]) if r["item"]["id"] == "robe-of-stars" else r for r in rows])
    case("FAIL", _run(f, brk(f)), "a thing with max null and no app_error", reqs=["ITEM-04"])
    f = swap("shelf.jsonl", lambda rows: [dict(r, before=[], ops=[dict(o, shelf=[], accepted=None) for o in r["ops"]], after=[],
                                               sent=dict.fromkeys(("stranger", "friend", "dm")), app_error="planted") for r in rows])
    case("FAIL", _run(f, dict(breaks, **{w: dict(b, **{"shelf.jsonl": f["shelf.jsonl"]}) for w, b in brk(good).items()})),
         "no shop is stocked: empty lists and nulls", reqs=["ITEM-05"])
    f = swap("attune.jsonl", lambda rows: rows + [dict(second, app_error="planted")])
    case("FAIL", _run(f, brk(f)), "app_error on a line the lane could not grade otherwise", reqs=["ITEM-03"])
    planted("MEASURING", swap("charges.jsonl", lambda rows: [r for r in rows if r["item"]["id"] != "robe-of-stars"]),
            "coverage: a thing with a count has no line")
    f = swap("attune.jsonl", lambda rows: [dict(r, app_error="planted") if n == 0 else r for n, r in enumerate(rows) if r["reason"] != "limit"])
    case("MEASURING", _run(f, brk(f)), "one app_error does not excuse three missing cases")
    planted("STARVED", swap("effects.jsonl", lambda rows: rows[:40]), "the command wrote 40 effects lines against a least of 64")
    planted("MEASURING", swap("give.jsonl", lambda rows: rows[:4] * 7), "padding: 28 give lines are 4 units")
    planted("MEASURING", swap("attune.jsonl", lambda rows: [r for r in rows if r["reason"] != "species"]),
            "coverage: no refusal for species")
    bare = [r for r in good["effects.jsonl"] if not r["derived"]["counted"]]
    f = swap("effects.jsonl", lambda rows: (bare * 9)[:70])
    case("VOID", _run(f, brk(f)), "only rows that exercise no effect: the effects break cannot be seen")
    worn_rows = [r for r in good["effects.jsonl"] if r["derived"]["counted"]]
    planted("MEASURING", swap("effects.jsonl", lambda rows: worn_rows[:6] + worn_rows[-3:] + (bare * 9)[:70]),
            "nine rows that wear something, and rows that exercise no effect repeated")
    planted("MEASURING", swap("give.jsonl", lambda rows: [r for r in rows if r["give"]["from"] != "valuables"] * 2),
            "coverage: no thing given from the valuables")
    few = {name: (len(good[name]) if name != "charges.jsonl" else 10) for name in FILES}
    f = swap("charges.jsonl", lambda rows: rows[:10])
    case("STARVED", _run(f, brk(f), rows=few),
         "the command's manifest says it wrote 10 charges lines")
    honest_breaks = dict(breaks, shelf=good)
    case("VOID", _run(good, honest_breaks), "control: the shelf break does not fail (the broken run is the honest one)")
    case("VOID", _run(good, dict(breaks, give=None)), "control: no broken run for give")
    case("VOID", _run(good, dict(breaks, attune=_fraud(swap("attune.jsonl", lambda rows: rows[:-1]), R, "attune"))),
         "control: a break that wrote other cases than the run")
    case("VOID", _run(good, breaks, mode="counted", broken="effects"), "a counted run that is a broken one")
    case("VOID", _run(good, breaks, mode="counted", break_env="give"), "a counted run with G1_BREAK set")
    case("VOID", _run(good, breaks, mode="counted", stand_in=True), "a counted run on a stand-in")
    case("VOID", _run(good, breaks, mode="counted", clean=False), "the run changed the checkout")
    case("VOID", _run(good, breaks, exit_code=1), "the collect command failed")
    missing = _run(good, breaks)
    missing["files"]["potions.jsonl"] = {"found": False, "rows": [], "lines": 0}
    case("VOID", missing, "no potions.jsonl")
    nomanifest = _run(good, breaks)
    nomanifest["cmanifest"] = None
    case("VOID", nomanifest, "the command left no manifest")
    case("VOID", _run(good, breaks, rows=dict.fromkeys(FILES, 1)), "the manifest's row counts are not the files'")
    case("VOID", _run(good, breaks), "the rules data is not the pinned text", rules=None, rules_problems=["rules data: changed"])
    real = KINDS["give.jsonl"]["judge"]
    KINDS["give.jsonl"]["judge"] = lambda row, ctx: []
    try:
        case("VOID", _run(good, breaks), "self-check: a judge that cannot say wrong")
    finally:
        KINDS["give.jsonl"]["judge"] = real

    # The aimed checks: one line changed in a known way; the unit must be judged wrong, and only its requirement fail.
    def one(name, at, change, what, req):
        def fn(rows):
            rows[at] = change(copy.deepcopy(rows[at]))
            return rows
        case("FAIL", _run(swap(name, fn), breaks), "aimed: " + what, reqs=[req])

    E, find = good["effects.jsonl"], lambda rows, pred: next(i for i, r in enumerate(rows) if pred(r))  # noqa: E731
    dup = find(E, lambda r: len(r["items"]) == 2 and r["items"][0]["id"] == r["items"][1]["id"] == "cloak-of-protection")
    one("effects.jsonl", dup, lambda r: dict(r, derived=dict(r["derived"], ac=r["derived"]["ac"] + 1), party=dict(r["party"], ac=r["party"]["ac"] + 1)),
        "two cloaks counted twice", "ITEM-01")
    worn = find(E, lambda r: r["derived"]["counted"] == ["ring-of-protection"])
    one("effects.jsonl", worn, lambda r: dict(r, party=effects_null(r, effects_check(r, R))["party"]),
        "the sheet is right and the party table is the bare hero's", "ITEM-01")
    unatt = find(E, lambda r: any(i["id"] == "cloak-of-protection" and i["equipped"] and not i["attuned"] for i in r["items"]))
    one("effects.jsonl", unatt, lambda r: dict(r, derived=dict(r["derived"], ac=r["derived"]["ac"] + 1), party=dict(r["party"], ac=r["party"]["ac"] + 1)),
        "an item that is not attuned is counted", "ITEM-01")
    high = find(E, lambda r: r["hero"]["scores"]["str"] == 20 and any(i["id"] == "gauntlets-of-ogre-power" for i in r["items"]))
    one("effects.jsonl", high, lambda r: dict(r, derived=dict(r["derived"], scores=dict(r["derived"]["scores"], str=19))),
        "gauntlets lower a Strength of 20 to 19", "ITEM-01")
    cust = find(E, lambda r: effects_requirement(r) == "ITEM-02" and r["derived"]["counted"])
    one("effects.jsonl", cust, lambda r: dict(r, derived=dict(r["derived"], counted=[], not_counted=[{"id": i["id"], "why": "no effect"} for i in r["items"]])),
        "a custom item's rule is said not to count", "ITEM-02")
    order = find(E, lambda r: r["derived"]["counted"] == ["gauntlets-of-ogre-power", "ioun-stone-strength"] and r["hero"]["scores"]["str"] == 10)
    one("effects.jsonl", order, lambda r: dict(r, derived=dict(r["derived"], scores=dict(r["derived"]["scores"], str=20))),
        "Q1: the stone's rise lands on top of the gauntlets' 19", "ITEM-01")
    moot = find(E, lambda r: r["derived"]["counted"] == ["gauntlets-of-ogre-power"] and r["hero"]["scores"]["str"] == 20)
    one("effects.jsonl", moot, lambda r: dict(r, derived=dict(r["derived"], counted=[], not_counted=[{"id": "gauntlets-of-ogre-power", "why": "no effect"}])),
        "Q3: an item worn with a rule that moves nothing is not in counted", "ITEM-01")
    one("effects.jsonl", dup, lambda r: dict(r, derived=dict(r["derived"], attuned=1)), "Q4: two attuned cloaks take one place", "ITEM-01")
    buckler = find(E, lambda r: r["armor"] is None and any(i["id"] == "custom:Buckler charm 1" for i in r["items"]))
    one("effects.jsonl", buckler, lambda r: dict(r, derived=dict(r["derived"], ac=r["derived"]["ac"] + 3), party=dict(r["party"], ac=r["party"]["ac"] + 3)),
        "Q2: a shield alone is taken for armour", "ITEM-02")
    empty = find(good["custom.jsonl"], lambda r: r["asked"] == [] )
    one("custom.jsonl", empty, lambda r: dict(r, accepted=False, problems=["no rule"], kept=r["item"]["rules"]), "Q5: an ask with no rule is refused", "ITEM-02")
    one("custom.jsonl", 0, lambda r: dict(r, kept=[]), "accepted, and nothing kept", "ITEM-02")
    A = good["attune.jsonl"]
    full = find(A, lambda r: r["item"]["id"] == "holy-avenger" and len(r["attuned_before"]) == 3)
    one("attune.jsonl", full, lambda r: dict(r, reason="limit"), "a rogue who is full is refused a paladin's sword for the limit", "ITEM-03")
    cls = find(A, lambda r: r["reason"] == "class")
    one("attune.jsonl", cls, lambda r: dict(r, says="You cannot attune to this."), "a refusal that does not name the class", "ITEM-03")

    def steps(change):
        def fn(r):
            r["steps"] = change(r["steps"])
            return r
        return fn

    def past_empty(s):
        i = max(n for n, x in enumerate(s) if x["do"] == "use" and x["spend"] == 1)
        s[i]["accepted"] = True
        return s

    one("charges.jsonl", 0, steps(past_empty), "a use past empty is accepted", "ITEM-04")
    one("charges.jsonl", 1, steps(lambda s: s[:-1] + [dict(s[-1], left=s[-1]["left"] + 50)]), "more charges than the thing holds", "ITEM-04")
    one("charges.jsonl", 2, lambda r: dict(r, max=r["max"] + 1), "max is not the text's", "ITEM-04")
    one("charges.jsonl", 3, lambda r: dict(r, most=r["most"] + 1), "Q7: most is not the text's", "ITEM-04")
    one("potions.jsonl", 1, lambda r: dict(r, hp_after=dict(r["hp_after"], current=r["hp_before"]["max"] + 3)), "hit points over the maximum", "ITEM-04")
    one("potions.jsonl", 0, lambda r: dict(r, pack_after=[dict(e, qty=0) if e["name"] == r["potion"]["name"] else e for e in r["pack_before"]]),
        "the last potion stays in the pack with a count of 0", "ITEM-04")
    one("potions.jsonl", 0, lambda r: dict(r, event={"type": None, "characterId": None, "payload": {}}), "a potion drunk and no Story record", "ITEM-04")
    one("potions.jsonl", 0, lambda r: dict(r, event=dict(r["event"], characterId="someone-else")), "the record names another hero as the drinker", "ITEM-04")
    robe = find(good["charges.jsonl"], lambda r: r["item"]["id"] == "robe-of-stars")
    one("charges.jsonl", robe, lambda r: dict(r, when="dawn"), "the Robe of Stars' stars come back at dawn", "ITEM-04")
    S = good["shelf.jsonl"]
    kept = find(S, lambda r: any(x["reserve"] for x in r["after"]))
    one("shelf.jsonl", kept, lambda r: dict(r, sent=dict(r["sent"], stranger=list(r["sent"]["dm"]))), "a stranger is sent a row kept back", "ITEM-05")
    one("shelf.jsonl", 3, lambda r: dict(r, ops=[dict(o, accepted=True) if o["op"] == "price" and o["priceCp"] == 0 else o for o in r["ops"]]),
        "a price of 0 is accepted", "ITEM-05")
    one("shelf.jsonl", 4, lambda r: dict(r, before=[dict(x, reserve=False) for x in r["before"]]), "a stocked shelf of six or more keeps nothing back", "ITEM-05")
    half = find(S, lambda r: len(r["before"]) == 30)
    one("shelf.jsonl", half, lambda r: dict(r, before=[dict(x, reserve=x["reserve"] and i != max(
        n for n, y in enumerate(r["before"]) if y["reserve"])) for i, x in enumerate(r["before"])]), "Q11: 30 rows keep 4 back, not 5", "ITEM-05")
    one("give.jsonl", 0, lambda r: dict(r, heroes_after=[dict(h, purse=dict(h["purse"], gp=h["purse"]["gp"] + 5)) for h in r["heroes_after"]]),
        "coins move with the one thing", "ITEM-06")
    one("give.jsonl", 0, lambda r: dict(r, event=dict(r["event"], type="item_gained is unknown to the Story")), "a record type the Story does not know", "ITEM-06")
    f = swap("give.jsonl", lambda rows: rows + [dict(rows[-1], give=dict(rows[-1]["give"], name="Wand of Nonsense"))])
    case("FAIL", _run(f, dict(breaks, **{w: dict(b, **{"give.jsonl": f["give.jsonl"] if w != "give" else b["give.jsonl"] + f["give.jsonl"][-1:]})
                                         for w, b in breaks.items()})), "aimed: a thing given by a name no book has", reqs=["ITEM-06"])
    one("give.jsonl", 1, lambda r: dict(r, hoard_after=copy.deepcopy(r["hoard_before"])), "the thing stays in the hoard too", "ITEM-06")
    one("give.jsonl", 2, lambda r: dict(r, event=dict(r["event"], payload={"items": [r["give"]["name"]]})), "the record does not say given", "ITEM-06")

    echo = {name: [KINDS[name]["null"](row, KINDS[name]["check"](row, R)) for row in good[name]] for name in FILES}
    got = case("FAIL", _run(echo, breaks), "the null as a candidate: an artifact that echoes its inputs", reqs=list(REQUIREMENTS))
    if passed["verdict"] == "PASS" and not (passed["headline"] == 100.0 and got["headline"] == passed["null"] and passed["null"] < 50.0):
        bad += 1
        print("  FAIL %s selftest: the null scores %s on the honest run and %s as a candidate" % (LANE, passed["null"], got["headline"]))
    f = swap("give.jsonl", lambda rows: rows[:4] * 7)
    padded = evaluate(_run(f, brk(f)), R)
    if padded.get("n_by_file", {}).get("give.jsonl") != 4 or padded["duplicates"] != 24:
        bad += 1
        print("  FAIL %s selftest: padding counted %s give units" % (LANE, padded.get("n_by_file", {}).get("give.jsonl")))
    for problem in static_selfcheck():
        bad += 1
        print("  FAIL " + problem)
    print("  %s selftest: %d units in the planted run; rules data as pinned" % (LANE, passed["n"]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(selftest())
