"""G4: 3.11, the DM makes a thing, keeps it out of sight, and says what it is. Prereg: foundry-gym/prereg/G4.json.
Contract: foundry-gym/contracts/G4-artifacts.md (pinned in the prereg by sha256).

Written by the lane's independent grader from the contract alone, before any 3.11 code existed; brought into line with
the contract's Amendments 1 to 4, still before any code: prereg amendments A1 to A3 say what changed and why. It
imports nothing from the project. It reads the run folder, and equipment.json and magic-items.json under app/data/compendium
(pinned below by sha256) for the plain bases and for which names a book already has.

    the thing graded  the ten files the contract's command leaves in the run folder: one fixed case per line.
    the truth         worked out here from the case a line carries, by this file's own copy of the contract's tables
                      and of the 2024 rules. Never from a number or a word the app answered. The secrets of
                      routes.jsonl are the line's own and, beside them, what the DM's own list of the same case shows.
    the unit          one distinct line (the contract's "same unit" fields). A line seen twice counts once, and is
                      right only when every copy is.
    the null          an app without a forge: every recipe gives the plain base at its plain price, no roll, a made
                      thing changes nothing on the sheet, no move moves, nothing is put on a shelf or handed over,
                      every reader is sent everything, the thing itself is put in the pack, nothing is ever said,
                      the server keeps what it is sent. It goes through the same judge as the app's answer.
    the bars          FORGE-01 to FORGE-03 each hold only when every graded unit of it is right. Two of three is FAIL.
    the vetoes        duplicates count once; a unit the null answers right does not count as exercised; a line that
                      breaks the contract's form or promises is a wrong unit, and so is a line with `app_error`.
    the controls      (a) the contract's three break switches, run into sub-folders: each must fail its own
                      requirement in every file the contract says it breaks, on the same cases; (b) the self-check
                      on every unit: the honest answer right, a corrupted one wrong, through the one judge; (c) the
                      rules data is the pinned text; (d) the artifacts come from the contract's command; (e) a
                      counted run is never a broken one, and leaves the tree clean.

Verdict words this lane can say: PASS, MARGINAL, FAIL, MEASURING, STARVED, VOID. It never says SATURATED: the bar
is the maximum, and "too easy" is caught as too few exercised units (MEASURING).
Run this file with no argument for its selftest.
"""
from __future__ import annotations

import copy
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse

GYM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

LANE = "G4"
TITLE = "3.11: the DM makes a thing, keeps it out of sight, and says what it is"
GRADER_VERSION = "g4-forge-v4"

COLLECT = ["node", "tools/g4_collect.mjs"]
COLLECT_TIMEOUT_S = 600
BREAK_ENV = "G4_BREAK"
CMANIFEST = "g4-manifest.json"  # the command's manifest.json, moved aside: the runner writes its own at that path
BREAK_DIR = "control-break-%s"

MIN_UNITS = {"made.jsonl": 64, "rolls.jsonl": 36, "worn.jsonl": 36, "moves.jsonl": 48, "hands.jsonl": 22,
             "shelf.jsonl": 22, "routes.jsonl": 80, "veil.jsonl": 44, "said.jsonl": 32, "kept.jsonl": 24}
FILES = tuple(MIN_UNITS)
REQUIREMENTS = ("FORGE-01", "FORGE-02", "FORGE-03")
REQ_OF = {"made.jsonl": "FORGE-01", "rolls.jsonl": "FORGE-01", "worn.jsonl": "FORGE-01", "moves.jsonl": "FORGE-02",
          "hands.jsonl": "FORGE-02", "shelf.jsonl": "FORGE-02", "routes.jsonl": "FORGE-02", "veil.jsonl": "FORGE-03",
          "said.jsonl": "FORGE-03", "kept.jsonl": "FORGE-03"}  # a routes line says its own requirement in `row`
BREAKS = {"made": "FORGE-01", "drawer": "FORGE-02", "veil": "FORGE-03"}
BREAK_FILES = {"made": ("made.jsonl", "worn.jsonl"), "drawer": ("moves.jsonl", "hands.jsonl", "shelf.jsonl", "routes.jsonl"),
               "veil": ("veil.jsonl", "said.jsonl", "kept.jsonl")}  # each must hold a wrong unit in that break
BAR = 100.0  # percent of a requirement's graded units that must be right
APP_ERROR = "app_error"

RULES_DIR = os.path.join("app", "data", "compendium")
RULES_PINS = {
    "equipment.json": "9a9853bc894dee3c51add80093a686d14e53b1e82d18ec83d6cebe75b7b1b699",
    "magic-items.json": "228862c143c272f98fb3a656bbc88887c0366d22337389acd853095d919e4ee7",
}

# Coverage: (name, the fewest a verdict may rest on, and for a line that counts kinds: the tag family and how many
# units each kind must be in). The first block is the contract's own promise; the second is this prereg's.
_COVER = (
    ("made: recipes with no code", 36), ("made: recipes with a code", 26),
    ("made: properties in a sound recipe (of 27)", 27, "prop", 1), ("made: quirks in a sound recipe (of 16)", 16, "quirk", 1),
    ("made: codes in two lines or more (of 10)", 10, "code", 2), ("made: lines with two codes or more", 4),
    ("made: kinds of base in six sound recipes (of 4)", 4, "fits", 6), ("made: sound recipes with two properties", 16),
    ("made: two properties that cross into a rarity neither has", 6), ("made: rarities in three lines (of 5)", 5, "rarity", 3),
    ("made: a name of the DM's", 4), ("made: a quirk in the DM's words", 4),
    ("rolls: asked for what no recipe can have", 3), ("rolls: kinds of base asked in three lines (of 4)", 4, "fits", 3),
    ("rolls: rarities asked in two lines (of 5)", 5, "rarity", 2),
    ("worn: needs attunement, equipped, not attuned", 6), ("worn: a weapon with a bonus, equipped, not attuned", 1),
    ("worn: attuned and not equipped", 4), ("worn: a made weapon", 8), ("worn: made armour", 4), ("worn: a made shield", 4),
    ("worn: two made things", 4), ("worn: a set score that was as high already", 3),
    ("moves: ops done in four lines (of 7)", 7, "done", 4), ("moves: refusals in two lines (of 10)", 10, "why", 2),
    ("moves: three steps or more", 8), ("moves: begins or passes through veiled", 6),
    ("hands: done", 16), ("hands: refused for the state", 3), ("hands: no hero", 1), ("hands: no campaign", 4),
    ("hands: a thing not made here", 4),
    ("shelf: a made thing put on it", 12), ("shelf: kinds of base put on it (of 4)", 4, "fits", 1),
    ("shelf: one kept for friends", 6), ("shelf: one taken off again", 4), ("shelf: a put to refuse", 6),
    ("shelf: reasons to refuse a put (of 3)", 3, "refuse", 1),
    ("routes: not the DM's", 70), ("routes: FORGE-03", 12), ("routes: damaged", 8), ("routes: after", 16),
    ("routes: names a record", 30),
    ("veil: done", 22), ("veil: refused", 16), ("veil: codes of a cover in three lines (of 4)", 4, "code", 3),
    ("veil: done, with a plain base", 10), ("veil: done, with no plain base", 8), ("veil: a thing not made here", 6),
    ("said: a stack of two or more", 6), ("said: two entries in one pack", 4), ("said: two heroes hold it", 5),
    ("said: the holder is not who it was given to", 4), ("said: nobody holds it", 5), ("said: a note", 4),
    ("said: known already", 4), ("said: no campaign", 3), ("said: another veiled thing in the same pack", 3),
    ("kept: something to take away", 14), ("kept: a veil that is no token", 4), ("kept: nothing to do", 4),
    ("kept: by the DM", 8), ("kept: by the player", 8), ("kept: solo", 4), ("kept: whole", 8), ("kept: changed", 8),
    # this prereg's own (foundry-gym/contracts/G4-grader-notes.md, B1 to B4)
    ("made: units the null gets wrong", 50), ("rolls: units the null gets wrong", 30), ("worn: units the null gets wrong", 20),
    ("moves: units the null gets wrong", 40), ("hands: units the null gets wrong", 16), ("shelf: units the null gets wrong", 16),
    ("routes: units the null gets wrong", 70), ("veil: units the null gets wrong", 40), ("said: units the null gets wrong", 22),
    ("kept: units the null gets wrong", 14),
    ("worn: kinds of help that count (of 11)", 11, "help", 1),
    ("routes: the contract's paths, by each reader who can ask (of 67)", 67, "path", 1),
    ("routes: other kinds read whole by the seated player", 3),
    ("routes: reads a seated reader is answered with 200", 20),
    ("routes: a change heard on the stream by a seated reader", 1),
    # added by prereg amendment A1, before any code: the least numbers of the contract's Amendment 1
    ("made: armour with Disadvantage on Stealth", 4), ("made: armour with that and a Strength it asks", 2),
    ("made: armour or a shield with neither", 2), ("rolls: the listed seeds (of 12)", 12, "seed", 1),
    ("shelf: a made thing in the opened shop", 8), ("shelf: a made weapon, armour or shield in the opened shop", 3),
    ("shelf: a made thing of rarity Common in the opened shop", 3),
    # added by prereg amendment A2, before any code: the least numbers of the contract's Amendment 2
    ("veil: done, plain armour that hinders Stealth", 4), ("veil: done, plain armour with that and a Strength it asks", 2),
    ("veil: done, plain armour or a shield with neither", 2), ("veil: done, a plain shield", 1),
    ("veil: done, a thing without the Stealth its base has", 1),
    ("kept: a veiled entry sent with its Strength and its Stealth", 3),
    ("routes: the contract's writes, by each reader who can ask (of 15)", 15, "write", 1),
    ("shelf: a made thing kept for friends", 4), ("shelf: a made thing taken off again", 4), ("shelf: a put of a veiled record", 2),
    ("shelf: a thing not made here in the opened shop", 4), ("shelf: a DM's own thing with words and rules in the opened shop", 2),
    ("shelf: a book's thing on a plain one in the opened shop", 2), ("shelf: a book's thing with a bonus in the opened shop", 1),
    # added by prereg amendment A3, before any code: the least numbers of the contract's Amendment 4
    ("moves: a known thing refused for who holds it", 4), ("moves: the same, by back", 2), ("moves: the same, by throw", 2),
    ("moves: the same, held given and left out, by each (of 4)", 4, "known held", 1),
    ("moves: a known thing taken back or thrown away at held 0", 2), ("moves: the same, by each (of 2)", 2, "known free", 1),
    # and this prereg's own (the notes, B5): each rule of Amendment 4 that the contract gives no number for is asked once at least
    ("moves: a thing handed to the party chest", 1),
    ("shelf: a thing bought for less than its price", 4), ("shelf: a thing bought for its price or more", 4),
    ("shelf: a thing bought for just its price", 1),
    ("routes: trades and chests read whole, by each reader who can ask (of 8)", 8, "kind", 1),
)
COVERAGE = {c[0]: c[1] for c in _COVER}
# These two look at the app's answers and not only at the cases. Where some unit is wrong they never turn the FAIL
# into "too few"; where none is, a run that is short of them cannot say PASS.
ANSWER_LINES = ("routes: reads a seated reader is answered with 200", "routes: a change heard on the stream by a seated reader")
COVER_KINDS = {c[0]: c[2:] for c in _COVER if len(c) > 2}

# ---------------------------------------------------------------------------------- the contract's tables

ABILITIES = ("str", "dex", "con", "int", "wis", "cha")
TYPES = ("acid", "cold", "fire", "force", "lightning", "necrotic", "poison", "psychic", "radiant", "thunder")
WORN = {"ring": "Ring", "cloak": "Cloak", "amulet": "Amulet", "boots": "Boots", "gloves": "Gloves", "belt": "Belt",
        "circlet": "Circlet", "bracers": "Bracers"}
RARITIES = ("Common", "Uncommon", "Rare", "Very Rare", "Legendary")
VALUE_CP = dict(zip(RARITIES, (10000, 40000, 400000, 4000000, 20000000)))  # 100, 400, 4,000, 40,000, 200,000 GP
CODES = ("base", "none", "many", "unknown", "fit", "twice", "type", "quirk", "name", "taken")
COVER_CODES = ("plain", "name", "text", "tells")
ARMOR_ASKS = ("strength", "stealth")  # made armour keeps them, and a veiled entry has its plain base's (the contract's Q1 and R1)
NOT_ASKED = "--"  # how the book writes that an armour asks nothing there
LISTED_SEEDS = tuple(range(1, 13))
LISTED_DIFFER = 8  # of the twelve recipes, two thirds


def _set(family, n, ability, points, front, back):
    long = {"str": "Strength", "con": "Constitution", "int": "Intelligence"}[ability]
    return dict(family=family, fits=("worn",), points=points, asks=True, front=front, back=back,
                rule={"type": "ability_set", "ability": ability, "value": n},
                says="Your %s is %d while you wear this. It has no effect on you if your %s is %d or higher without it." % (long, n, long, n))


def _plain(family, fits, points, asks, front, back, says, rule=None, bonus=None):
    return dict(family=family, fits=fits, points=points, asks=asks, front=front, back=back, says=says, rule=rule, bonus=bonus)


def _adv(on):
    return {"type": "advantage_rule", "mode": "advantage", "on": on}


_ALL = ("weapon", "armor", "shield", "worn")
PROPS = {}
for _n, _p, _f, _b in ((1, 2, "Truehoned", "the True Hone"), (2, 4, "Starhoned", "the Star Hone"), (3, 8, "Dawnhoned", "the Dawn Hone")):
    PROPS["edge-%d" % _n] = _plain("edge", ("weapon",), _p, False, _f, _b, bonus=_n,
                                   says="You have a +%d bonus to attack rolls and damage rolls made with this magic weapon." % _n)
for _n, _p, _f, _b in ((1, 4, "Oakbound", "the Oak"), (2, 8, "Stonebound", "the Stone"), (3, 16, "Hillbound", "the Hill")):
    PROPS["plate-%d" % _n] = _plain("plate", ("armor",), _p, False, _f, _b, bonus=_n,
                                    says="You have a +%d bonus to Armor Class while wearing this armor." % _n)
for _n, _p, _f, _b in ((1, 2, "Steadfast", "the Steady Hand"), (2, 4, "Unbudging", "the Rooted Foot"), (3, 8, "Gatebarred", "the Barred Gate")):
    PROPS["boss-%d" % _n] = _plain("boss", ("shield",), _p, False, _f, _b, bonus=_n,
                                   says="While holding this Shield, you have a +%d bonus to Armor Class, in addition to "
                                        "the Shield's normal bonus to AC." % _n)
for _n, _p, _f, _b in ((1, 2, "Watchful", "the Near Miss"), (2, 8, "Wakeful", "the Wide Miss")):
    PROPS["ward-%d" % _n] = _plain("ward", ("worn",), _p, True, _f, _b, rule={"type": "ac_bonus", "value": _n, "needsArmor": False},
                                   says="You gain a +%d bonus to Armor Class while you wear this." % _n)
for _n, _p, _f, _b in ((1, 2, "Steady", "the Even Breath"), (2, 8, "Unshaken", "the Still Heart")):
    PROPS["steady-%d" % _n] = _plain("steady", ("worn",), _p, True, _f, _b, rule={"type": "save_bonus", "value": _n},
                                     says="You gain a +%d bonus to saving throws while you wear this." % _n)
PROPS.update({
    "might-19": _set("might", 19, "str", 2, "Oxstrong", "the Ox"),
    "might-21": _set("might", 21, "str", 4, "Bearstrong", "the Bear"),
    "might-23": _set("might", 23, "str", 8, "Whalestrong", "the Whale"),
    "hale-19": _set("hale", 19, "con", 4, "Deeprooted", "the Old Root"),
    "wit-19": _set("wit", 19, "int", 2, "Quickwitted", "the Long Thought"),
    "proof": _plain("proof", ("armor", "shield", "worn"), 4, True, "<Type>proof", "<Type> Kept Out",
                    "You have Resistance to <Type> damage while you wear or hold this.", rule={"type": "resistance"}),
    "climb": _plain("climb", ("worn",), 2, True, "Geckofoot", "the Gecko", "You have a Climb Speed equal to your Speed while you wear this.",
                    rule={"type": "speed_grant", "mode": "climb", "value": "equal"}),
    "swim": _plain("swim", ("worn",), 2, False, "Otterquick", "the Otter", "You have a Swim Speed of 40 feet while you wear this.",
                   rule={"type": "speed_grant", "mode": "swim", "value": 40}),
    "hush": _plain("hush", ("worn",), 2, False, "Hushed", "the Soft Step",
                   "You have Advantage on Dexterity (Stealth) checks while you wear this.", rule=_adv("Dexterity (Stealth) checks")),
    "hawk": _plain("hawk", ("worn",), 2, False, "Hawkeyed", "the Hawk",
                   "You have Advantage on Wisdom (Perception) checks that rely on sight while you wear this.",
                   rule=_adv("Wisdom (Perception) checks that rely on sight")),
    "quick": _plain("quick", ("weapon", "shield"), 2, True, "Ready", "the First Word",
                    "You have Advantage on Initiative rolls while you hold this.", rule=_adv("Initiative rolls")),
    "glow": _plain("glow", _ALL, 1, False, "Lamplit", "the Low Lamp",
                   "At your word it sheds Dim Light in a 10-foot radius, until you tell it to stop."),
    "clean": _plain("clean", _ALL, 1, False, "Spotless", "the Clean Hearth",
                    "It never rusts, stains or tears, and its scratches are gone by morning."),
    "north": _plain("north", _ALL, 1, False, "Homeward", "the Way Home", "While you hold or wear it you always know which way is north."),
})
QUIRKS = {
    "hums": "It hums one low note when a door opens nearby.",
    "cold": "It is always a little colder than the room.",
    "bread": "It smells of new bread when it rains.",
    "heavy": "It feels heavier in the hand of someone who is lying.",
    "cats": "Cats follow whoever carries it, and will not say why.",
    "letters": "A row of tiny letters runs along it. Nobody has read the last one.",
    "left": "It will not lie flat unless it points left.",
    "tune": "Its owner wakes with a tune in mind that they have never heard.",
    "candle": "Candles lean toward it.",
    "salt": "A few grains of salt fall from it at sunset.",
    "names": "It answers to a name, and has not told anybody which.",
    "sneeze": "It makes its owner sneeze once, just before good news.",
    "moths": "Moths settle on it and are not harmed.",
    "echo": "Words spoken close to it come back a moment later, politer.",
    "knot": "Any string kept beside it is knotted by morning.",
    "warm": "It grows warm when someone nearby is homesick.",
}

RECORD_ID = re.compile(r"mk-[0-9a-f]{16}")
TOKEN = re.compile(r"u-[0-9a-f]{16}")
STATES = ("waiting", "given", "shelf", "veiled", "known")
RECORD_FIELDS = ("id", "campaignId", "state", "thing", "made", "to", "shopId", "cover", "veil", "day", "createdAt")
PACK_ONLY = ("id", "qty", "equipped", "attuned", "charges", "note", "veil")  # never in a drawer's thing
KEPT_KEYS = ("id", "name", "kind", "qty", "category", "weight", "damage", "properties", "mastery", "ac", "base", "equipped",
             "costCp", "text", "note", "veil") + ARMOR_ASKS
SHELF_KEY = re.compile(r"([a-z0-9]{1,8})-thing")  # of a row out of the drawer (Amendment 2)
OPS = ("change", "give", "veil", "shelf", "known", "back", "throw")
WHYS = ("state", "not made", "problems", "hero", "cover", "token", "shop", "nobody", "held", "op")
READERS = ("player", "other", "unseated", "as_player", "dm")
CASES = ("whole", "damaged", "after")
READ_PATHS = ("drawer", "drawer light", "drawer whole", "drawer/id", "drawer/id/picture", "changes since", "stream since",
              "events limit", "events limit own", "events cursor", "copies", "health", "table")
WRITE_PATHS = ("PUT drawer/id", "PUT drawer/id changed", "PUT drawer/id new", "DELETE drawer/id", "POST copies/restore")
DM_PATHS = ("drawer", "drawer light", "drawer whole", "drawer/id")
BY_HAND = "Changed by hand"
WRITES = {  # each write the contract has, and its body (Amendment 2, F7): None is a request that has none
    "PUT /api/drawer/<id>": lambda i, day: {"id": i, "state": "waiting", "thing": {"name": BY_HAND}},
    "PUT /api/drawer/<id>?changed=thing": lambda i, day: {"id": i, "thing": {"name": BY_HAND}},
    "PUT /api/drawer/<id>?new=1": lambda i, day: {"id": i, "state": "waiting", "thing": {"name": BY_HAND}},
    "POST /api/copies/restore": lambda i, day: {"kind": "drawer", "id": i, "day": day},
    "DELETE /api/drawer/<id>": None,
}
ATTUNE_LIMIT = 3
CHEST = ":chest"  # in `to` of a record: the party chest (Amendment 4)
NEW_KINDS = ("/api/trades", "/api/chests")
UNSAFE_KEYS = ("toString", "valueOf", "toJSON", "__proto__", "constructor", "hasOwnProperty")  # no pack of kept.jsonl has one
SPEED = 30  # a Human's


class BadInput(Exception):
    """The line breaks the contract's form or one of its promises: a wrong unit."""


class Ungradable(Exception):
    """The contract does not let this lane work out the truth for the line: left out, and counted."""


# ---------------------------------------------------------------------------------- small things

def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool) or isinstance(v, float) and v.is_integer()


def is_text(v):
    return isinstance(v, str) and v != ""


def need(cond, what):
    if not cond:
        raise BadInput(what)


def same(a, b):
    """Deep equality that tells true from 1 and null from absent."""
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def _show(v):
    text = json.dumps(v, sort_keys=True, default=str)
    return text if len(text) <= 90 else text[:87] + "..."


def differ(what, got, want):
    """[] when got is want, else one reason that names the first field that is off."""
    if same(got, want):
        return []
    if isinstance(got, dict) and isinstance(want, dict):
        for k in sorted(set(got) | set(want), key=str):
            if k not in got:
                return ["%s has no `%s`" % (what, k)]
            if k not in want:
                return ["%s has a field it should not have: `%s`" % (what, k)]
            if not same(got[k], want[k]):
                return differ("%s.%s" % (what, k), got[k], want[k])
    return ["%s is %s and should be %s" % (what, _show(got), _show(want))]


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") if isinstance(text, str) else ""


def trimmed(text):
    return text.strip(" \t\r\n")


def tidied(text):
    return re.sub(r"[ \t\r\n]+", " ", trimmed(text))


def mod(score):
    return (score - 10) // 2


# ---------------------------------------------------------------------------------- rules data

def rules_from(equipment, magic):
    bases = {}
    for section in ("weapons", "armor"):
        for e in equipment[section]:
            fits = "weapon" if section == "weapons" else "shield" if e["id"] == "shield" else "armor"
            take = ("kind", "category", "weight", "damage", "properties", "mastery") if fits == "weapon" else ("kind", "category", "weight", "ac")
            bases[e["id"]] = {"fits": fits, "name": e["name"], "costCp": e["costCp"], "strength": e.get("strength"),
                              "fields": {k: e[k] for k in take if k in e},
                              "asks": {} if fits == "weapon" else {k: e[k] for k in ARMOR_ASKS if e.get(k) not in (None, NOT_ASKED)}}
    plain = {b["name"]: b for b in bases.values()}
    for i, name in WORN.items():
        bases[i] = {"fits": "worn", "name": name, "costCp": 0, "strength": None, "fields": {"kind": "magic"}, "asks": {}}
    names = [e["name"] for s in ("weapons", "armor", "gear") for e in equipment[s]] + [e["name"] for e in magic]
    return {"bases": bases, "plain": plain, "taken": {slug(n) for n in names}}


def load_rules(root=None):
    """(rules, problems). problems is not empty when the data is not the pinned text."""
    root = root or os.path.dirname(GYM)
    problems, docs = [], {}
    for name, pin in RULES_PINS.items():
        try:
            with open(os.path.join(root, RULES_DIR, name), "rb") as fh:
                body = fh.read()
            docs[name] = json.loads(body.decode("utf-8"))
        except (OSError, ValueError) as e:
            problems.append("rules data: %s cannot be read (%s)" % (name, type(e).__name__))
            continue
        if pin not in (hashlib.sha256(body).hexdigest(), hashlib.sha256(body.replace(b"\r\n", b"\n")).hexdigest()):
            problems.append("rules data: %s is not the text this grader was written against: the grader reads the change "
                            "and pins it by a dated amendment" % name)
    if problems:
        return None, problems
    return rules_from(docs["equipment.json"], docs["magic-items.json"]), []


# ---------------------------------------------------------------------------------- a recipe, and the thing it makes

def _entries(recipe):
    props = recipe.get("properties")
    return [p if isinstance(p, dict) else {} for p in props] if isinstance(props, list) else []


def _by_id(table, key):
    return table.get(key) if isinstance(key, str) else None


def own_name(recipe):
    """The DM's own name, tidied; "" for none. One that is neither text nor null has the code `name` (Amendment 1, Q3)."""
    name = recipe.get("name")
    return tidied(name) if isinstance(name, str) else ""


def quirk_id(recipe):
    """The id a quirk is taken by, or None when it is taken by its words: an `id` of null is no id (Amendment 1, Q3)."""
    quirk = recipe.get("quirk")
    return quirk.get("id") if isinstance(quirk, dict) else None


def rarity_of(points):
    return RARITIES[0 if points < 2 else 1 if points < 4 else 2 if points < 8 else 3 if points < 16 else 4]


def recipe_codes(recipe, R):
    need(isinstance(recipe, dict), "a recipe that is not an object")
    base, entries, holds = _by_id(R["bases"], recipe.get("base")), _entries(recipe), set()
    if base is None:
        holds.add("base")
    if not entries:
        holds.add("none")
    if len(entries) > 2:
        holds.add("many")
    known = [_by_id(PROPS, e.get("id")) for e in entries]
    if None in known:
        holds.add("unknown")
    known = [p for p in known if p]
    if base and any(base["fits"] not in p["fits"] for p in known):
        holds.add("fit")
    families = [p["family"] for p in known]
    if len(set(families)) < len(families):
        holds.add("twice")
    if any(e.get("id") == "proof" and e.get("type") not in TYPES for e in entries):
        holds.add("type")
    quirk = recipe.get("quirk")
    if quirk_id(recipe) is not None:
        if _by_id(QUIRKS, quirk_id(recipe)) is None:
            holds.add("quirk")
    else:
        words = quirk.get("words") if isinstance(quirk, dict) else None
        if not isinstance(words, str) or not 1 <= len(trimmed(words)) <= 200:
            holds.add("quirk")
    name = own_name(recipe)
    if not isinstance(recipe.get("name"), (str, type(None))) or name and (len(name) > 80 or not slug(name)):
        holds.add("name")
    elif name and slug(name) in R["taken"]:
        holds.add("taken")
    return [c for c in CODES if c in holds]


def make_item(recipe, R):
    """The thing of a recipe with no code."""
    base = R["bases"][recipe["base"]]
    rows = []
    for e in recipe["properties"]:
        p = PROPS[e["id"]]
        word = e["type"].capitalize() if e["id"] == "proof" else ""
        rule = dict(p["rule"], types=[e["type"]]) if e["id"] == "proof" else p.get("rule")
        rows.append({"p": p, "rule": rule, **{k: p[k].replace("<Type>", word) for k in ("front", "back", "says")}})
    name = own_name(recipe) or "%s %s" % (rows[0]["front"], base["name"]) + (" of %s" % rows[1]["back"] if len(rows) == 2 else "")
    rarity = rarity_of(sum(r["p"]["points"] for r in rows))
    words = trimmed(recipe["quirk"]["words"]) if quirk_id(recipe) is None else QUIRKS[quirk_id(recipe)]
    item = dict(base["fields"], **base["asks"], name=name, base=base["name"], rarity=rarity, costCp=VALUE_CP[rarity] + base["costCp"],
                attunement=any(r["p"]["asks"] for r in rows), magical=True, made=True,
                text="\n\n".join([r["says"] for r in rows] + ["_Quirk._ " + words]))
    bonus = [r["p"]["bonus"] for r in rows if r["p"].get("bonus")]
    effects = [copy.deepcopy(r["rule"]) for r in rows if r["rule"]]
    if bonus:
        item["bonus"] = bonus[0]
    if effects:
        item["effects"] = effects
    return item


def made_check(row, R):
    codes = recipe_codes(row["recipe"], R)
    return {"problems": codes, "item": None if codes else make_item(row["recipe"], R), "R": R}


def made_honest(row, ctx):
    return dict(row, problems=list(ctx["problems"]), item=copy.deepcopy(ctx["item"]))


def made_null(row, ctx):
    base = _by_id(ctx["R"]["bases"], row["recipe"].get("base"))
    item = dict(base["fields"], name=base["name"], base=base["name"], costCp=base["costCp"]) if base else {}
    return dict(row, problems=[], item=item)


def made_wrong(row, ctx):
    if ctx["item"] is None:
        return dict(row, problems=[], item=None)
    return dict(row, problems=[], item=dict(ctx["item"], costCp=ctx["item"]["costCp"] + 1))


def made_judge(row, ctx):
    return differ("problems", row["problems"], ctx["problems"]) + differ("item", row["item"], ctx["item"])


def made_tags(row, ctx):
    recipe, tags = row["recipe"], {("code", c) for c in ctx["problems"]}
    if ctx["problems"]:
        tags.add("made: recipes with a code")
        if len(ctx["problems"]) > 1:
            tags.add("made: lines with two codes or more")
        return tags
    props = [PROPS[e["id"]] for e in recipe["properties"]]
    tags |= {"made: recipes with no code", ("fits", ctx["R"]["bases"][recipe["base"]]["fits"]), ("rarity", ctx["item"]["rarity"])}
    tags |= {("prop", e["id"]) for e in recipe["properties"]}
    tags.add("made: a quirk in the DM's words" if quirk_id(recipe) is None else ("quirk", quirk_id(recipe)))
    if ctx["item"]["kind"] == "armor":
        asks = {k for k in ARMOR_ASKS if k in ctx["item"]}
        tags |= {"made: armour with Disadvantage on Stealth"} if "stealth" in asks else set()
        tags |= {"made: armour with that and a Strength it asks"} if len(asks) == 2 else set() if asks else {"made: armour or a shield with neither"}
    if own_name(recipe):
        tags.add("made: a name of the DM's")
    if len(props) == 2:
        tags.add("made: sound recipes with two properties")
        if ctx["item"]["rarity"] not in [rarity_of(p["points"]) for p in props]:
            tags.add("made: two properties that cross into a rarity neither has")
    return tags


# ---------------------------------------------------------------------------------- rolls.jsonl

def _find_recipe(fits, rarity):
    """One recipe that has what is asked, or None when there is none: looked for, not taken from the contract."""
    for kind in ([fits] if fits else list(_ALL)):
        ids = [i for i, p in PROPS.items() if kind in p["fits"]]
        for pick in [(a,) for a in ids] + [(a, b) for a in ids for b in ids if PROPS[a]["family"] != PROPS[b]["family"]]:
            if rarity in (None, rarity_of(sum(PROPS[i]["points"] for i in pick))):
                base = {"weapon": "club", "armor": "ring-mail", "shield": "shield", "worn": "ring"}[kind]
                return {"base": base, "properties": [{"id": i, "type": "fire"} if i == "proof" else {"id": i} for i in pick],
                        "quirk": {"id": "hums"}}
    return None


def recipe_key(recipe):
    """What makes two rolled recipes the same: base, properties in their order, quirk. A `type` counts for `proof` alone,
    since the contract ignores it elsewhere. None for what is no recipe."""
    try:
        return _key(recipe["base"], [(p["id"], p.get("type") if p["id"] == "proof" else None) for p in recipe["properties"]],
                    recipe["quirk"].get("id"), None if recipe["quirk"].get("id") is not None else recipe["quirk"].get("words"))
    except SLIPS:
        return None


def listed_seed(asked):
    return isinstance(asked, dict) and asked.get("fits") is None and asked.get("rarity") is None and is_int(asked.get("seed")) and asked["seed"] in LISTED_SEEDS


def rolls_prepare(rows):
    """By listed seed, the recipes of the listed lines before it, when fewer than LISTED_DIFFER of the listed recipes
    differ; else nothing. A seed written twice is one line here."""
    first = {}
    for row in rows:
        if isinstance(row, dict) and listed_seed(row.get("asked")):
            first.setdefault(int(row["asked"]["seed"]), recipe_key(row.get("recipe")))
    if len({k for k in first.values() if k}) >= LISTED_DIFFER:
        return {}
    before, out = set(), {}
    for seed, key in first.items():
        out[seed] = set(before)
        before |= {key} if key else set()
    return out


def rolls_check(row, R):
    asked = row["asked"]
    need(isinstance(asked["seed"], (int, float)) and not isinstance(asked["seed"], bool), "asked.seed is not a number")
    need(asked["fits"] in _ALL + (None,), "asked.fits is not one of the contract's")
    need(asked["rarity"] in RARITIES + (None,), "asked.rarity is not one of the contract's")
    return {"one": _find_recipe(asked["fits"], asked["rarity"]), "asked": asked, "R": R,
            "before": R.get("before", {}).get(int(asked["seed"]), set()) if listed_seed(asked) else set()}


def rolls_honest(row, ctx):
    """A sound recipe whose quirk goes by the seed, and which no earlier listed line has where that is held against it."""
    one, words, seed = ctx["one"], list(QUIRKS), int(ctx["asked"]["seed"])
    if one:
        one = next(r for r in (dict(one, quirk={"id": words[(seed + i) % 16]}) for i in range(16)) if recipe_key(r) not in ctx["before"])
    return dict(row, recipe=copy.deepcopy(one), again=copy.deepcopy(one))


def rolls_null(row, ctx):
    return dict(row, recipe=None, again=None)


def rolls_wrong(row, ctx):
    return dict(rolls_honest(row, ctx), again=None) if ctx["one"] else dict(row, **dict.fromkeys(("recipe", "again"), _find_recipe(None, None)))


def rolls_judge(row, ctx):
    recipe, asked, R = row["recipe"], ctx["asked"], ctx["R"]
    bad = differ("again", row["again"], recipe)
    if ctx["one"] is None or recipe is None:
        return bad + ([] if recipe is ctx["one"] else ["recipe is %s: %s" % (
            "null" if recipe is None else "given", "a recipe can have what is asked" if ctx["one"] else "no recipe can have what is asked")])
    if not isinstance(recipe, dict):
        return bad + ["recipe is not an object"]
    try:
        codes = recipe_codes(recipe, R)
    except (Ungradable, BadInput) as e:
        return bad + ["the rolled recipe is not in the contract's form: %s" % e]
    if codes:
        return bad + ["the rolled recipe has problems: %s" % ", ".join(codes)]
    if "name" in recipe:
        bad.append("the rolled recipe has a `name`")
    if quirk_id(recipe) is None:
        bad.append("the rolled quirk is not given by an id")
    if asked["fits"] not in (None, R["bases"][recipe["base"]]["fits"]):
        bad.append("the rolled base does not have the kind asked")
    if asked["rarity"] not in (None, make_item(recipe, R)["rarity"]):
        bad.append("the rolled recipe is %s, not the rarity asked" % make_item(recipe, R)["rarity"])
    if recipe_key(recipe) in ctx["before"]:
        bad.append("the recipe of an earlier listed seed again, and fewer than %d of the %d differ" % (LISTED_DIFFER, len(LISTED_SEEDS)))
    return bad


def rolls_tags(row, ctx):
    return {("fits", ctx["asked"]["fits"]) if ctx["asked"]["fits"] else "", ("rarity", ctx["asked"]["rarity"]) if ctx["asked"]["rarity"] else "",
            ("seed", int(ctx["asked"]["seed"])) if listed_seed(ctx["asked"]) else "",
            "" if ctx["one"] else "rolls: asked for what no recipe can have"} - {""}


# ---------------------------------------------------------------------------------- worn.jsonl

def _armor_class(text, dex):
    m = re.fullmatch(r"(\d+)(?: \+ Dex modifier(?: \(max (\d+)\))?)?", text)
    if not m:
        raise Ungradable("an armour's ac text this lane cannot read: %r" % text)
    if "Dex" not in text:
        return int(m.group(1))
    return int(m.group(1)) + (min(dex, int(m.group(2))) if m.group(2) else dex)


def sheet(hero, armor, things, nothing_counts=False):
    """The hero's numbers by the 2024 rules. things = [(item, equipped, attuned)]; nothing_counts: the null."""
    counted = [t for t, eq, at in things if eq and (at or not t["attunement"]) and not nothing_counts]
    worn = [t for t, eq, _ in things if eq]
    rules = [r for t in counted for r in t.get("effects", [])]
    scores = dict(hero["scores"])
    for r in rules:
        if r["type"] == "ability_set":
            scores[r["ability"]] = max(scores[r["ability"]], r["value"])
    mods, pb = {a: mod(scores[a]) for a in ABILITIES}, 2 + (hero["level"] - 1) // 4
    suits = [t["ac"] for t in worn if t["kind"] == "armor" and t["base"] != "Shield"] + ([armor["fields"]["ac"]] if armor else [])
    ac = _armor_class(suits[0], mods["dex"]) if suits else 10 + mods["dex"]
    ac += 2 * any(t["base"] == "Shield" for t in worn)
    ac += sum(t.get("bonus", 0) for t in counted if t["kind"] == "armor") + sum(r["value"] for r in rules if r["type"] == "ac_bonus")
    lift = sum(r["value"] for r in rules if r["type"] == "save_bonus")
    speeds = {m: next((SPEED if r["value"] == "equal" else r["value"] for r in rules if r["type"] == "speed_grant" and r["mode"] == m), None)
              for m in ("climb", "swim")}
    attack = None
    for w in worn:
        if w["kind"] == "weapon":
            use = mods["dex"] if "Ammunition" in w["properties"] else max(mods["str"], mods["dex"]) if "Finesse" in w["properties"] else mods["str"]
            plus = w.get("bonus", 0) if any(w is c for c in counted) else 0
            attack = {"to_hit": use + pb + plus, "damage_bonus": use + plus}
    return {"scores": scores, "ac": ac, "saves": {a: mods[a] + (pb if a in ("str", "con") else 0) + lift for a in ABILITIES},
            "resistances": sorted({x for r in rules if r["type"] == "resistance" for x in r["types"]}), "speeds": speeds, "attack": attack}


def worn_check(row, R):
    hero = row["hero"]
    need(is_int(hero["level"]) and 1 <= hero["level"] <= 20, "hero.level is not 1 to 20")
    need(set(hero["scores"]) == set(ABILITIES) and all(is_int(v) for v in hero["scores"].values()), "hero.scores is not the six abilities")
    armor = None
    if row["armor"] is not None:
        armor = _by_id(R["bases"], row["armor"])
        need(armor and armor["fits"] == "armor", "`armor` is no body armour of equipment.json")
    things = []
    for m in row["made"]:
        need(isinstance(m["equipped"], bool) and isinstance(m["attuned"], bool), "equipped or attuned is not true or false")
        need(not recipe_codes(m["recipe"], R), "a made thing whose recipe has a problem")
        things.append((make_item(m["recipe"], R), m["equipped"], m["attuned"]))
    names = [t["name"] for t, _, _ in things]
    need(len(set(names)) == len(names), "two things of one name (the contract promises none)")
    worn = [t for t, eq, _ in things if eq]
    need(sum(t["kind"] == "weapon" for t in worn) < 2, "two weapons (the contract promises none)")
    need(all(t["base"] != "Dart" for t in worn), "a Dart (the contract promises none)")
    suits = [t["base"] for t in worn if t["kind"] == "armor" and t["base"] != "Shield"] + ([armor["name"]] if armor else [])
    need(len(suits) < 2, "two suits of armour (the contract promises none)")
    need(sum(t["base"] == "Shield" for t in worn) < 2, "two shields at once (the contract promises none)")
    need(sum(at for _, _, at in things) <= ATTUNE_LIMIT, "attuned to more than three things (the contract promises none)")
    want = sheet(hero, armor, things)
    for s in suits:
        asks = re.fullmatch(r"Str (\d+)", R["plain"][s]["strength"] or "")
        need(not asks or want["scores"]["str"] >= int(asks.group(1)), "a hero without the Strength the armour asks (the contract promises none)")
    return {"want": want, "bare": sheet(hero, armor, things, nothing_counts=True), "things": things, "hero": hero}


def worn_honest(row, ctx):
    return dict(row, derived=copy.deepcopy(ctx["want"]))


def worn_null(row, ctx):
    return dict(row, derived=copy.deepcopy(ctx["bare"]))


def worn_wrong(row, ctx):
    return dict(row, derived=dict(ctx["want"], ac=ctx["want"]["ac"] + 1))


def worn_judge(row, ctx):
    got, bad = row["derived"], []
    for k, want in ctx["want"].items():
        have = sorted(got[k]) if k == "resistances" else {m: got[k][m] for m in want} if k in ("speeds", "scores", "saves") else got[k]
        bad += differ(k, have, want)
    return bad


def worn_tags(row, ctx):
    tags, things = set(), ctx["things"]
    for t, eq, at in things:
        fits = "weapon" if t["kind"] == "weapon" else "shield" if t["base"] == "Shield" else "armor" if t["kind"] == "armor" else "worn"
        if t["attunement"] and eq and not at:
            tags.add("worn: needs attunement, equipped, not attuned")
            if fits == "weapon" and "bonus" in t:
                tags.add("worn: a weapon with a bonus, equipped, not attuned")
        if at and not eq:
            tags.add("worn: attuned and not equipped")
        if eq and fits != "worn":
            tags.add({"weapon": "worn: a made weapon", "armor": "worn: made armour", "shield": "worn: a made shield"}[fits])
        if eq and (at or not t["attunement"]):
            if "bonus" in t:
                tags.add(("help", fits + " bonus"))
            for r in t.get("effects", []):
                if r["type"] == "ability_set" and ctx["hero"]["scores"][r["ability"]] >= r["value"]:
                    tags.add("worn: a set score that was as high already")
                elif r["type"] != "advantage_rule":
                    tags.add(("help", "%s %s" % (r["type"], r.get("ability") or r.get("mode") or "")))
    if len(things) > 1:
        tags.add("worn: two made things")
    return tags


# ---------------------------------------------------------------------------------- the drawer's record, and its moves

def tidy_recipe(recipe):
    if not isinstance(recipe, dict):
        return recipe
    out = dict(recipe)
    if isinstance(out.get("name"), str):
        out["name"] = tidied(out["name"])
    if isinstance(out.get("quirk"), dict) and isinstance(out["quirk"].get("words"), str):
        out["quirk"] = dict(out["quirk"], words=trimmed(out["quirk"]["words"]))
    return out


def tidy_record(rec):
    """A record as it is compared: `updatedAt` ignored, the kept recipe tidied."""
    if not isinstance(rec, dict):
        return rec
    return {k: tidy_recipe(v) if k == "made" else v for k, v in rec.items() if k != "updatedAt"}


def check_record(rec, R):
    need(isinstance(rec, dict), "a record that is not an object")
    lacks = [k for k in RECORD_FIELDS if k not in rec]
    need(not lacks, "a record without `%s`" % ", ".join(lacks))
    extra = [k for k in rec if k not in RECORD_FIELDS + ("updatedAt",)]
    need(not extra, "a record with a field the contract does not name: `%s`" % ", ".join(extra))
    need(isinstance(rec["id"], str) and RECORD_ID.fullmatch(rec["id"]), "a record's id is not of the contract's form")
    need(rec["state"] in STATES, "a record's state is not one of the contract's")
    need(rec["veil"] is None or isinstance(rec["veil"], str) and TOKEN.fullmatch(rec["veil"]), "a record's token is not of the contract's form")
    need(rec["day"] is None or is_int(rec["day"]), "a record's day is neither a whole number nor null")
    need(rec["cover"] is None or isinstance(rec["cover"], dict) and isinstance(rec["cover"].get("name"), str) and isinstance(rec["cover"].get("text"), str),
         "a record's cover is neither null nor a name and a text")
    thing = rec["thing"]
    need(isinstance(thing, dict) and is_text(thing.get("name")), "a record's thing has no name")
    stray = [k for k in PACK_ONLY if k in thing]
    need(not stray, "a record's thing has what only a pack holds: `%s`" % ", ".join(stray))
    need(thing.get("text") != "", "a record's thing has a text of nothing (the contract promises none)")
    if rec["made"] is not None:
        need(not recipe_codes(rec["made"], R), "a record whose recipe has a problem")
        off = differ("thing", thing, make_item(rec["made"], R))
        need(not off, "a record's thing is not what its recipe makes: %s" % "".join(off))


def cover_codes(thing, cover):
    cover = cover if isinstance(cover, dict) else {}
    name, text = cover.get("name"), cover.get("text")
    text = "" if text is None else text
    holds = []
    if not (thing.get("kind") == "magic" or thing.get("magical") is True or is_text(thing.get("rarity")) or thing.get("effects") or thing.get("text")):
        holds.append("plain")
    if not isinstance(name, str) or not 1 <= len(tidied(name)) <= 80 or not slug(name):
        holds.append("name")
    if not isinstance(text, str) or len(trimmed(text)) > 600:
        holds.append("text")
    told = [s for s in (slug(thing.get("name")), slug(thing.get("magic"))) if s]
    if any("-%s-" % s in "-%s-" % slug(where) for s in told for where in (name, text)):
        holds.append("tells")
    return holds


def tidy_cover(cover):
    return {"name": tidied(cover["name"]), "text": trimmed(cover.get("text") or "")}


def move(rec, op, R):
    """(why, the record after): the contract's table of moves."""
    kind, state = op.get("op") if isinstance(op, dict) else None, rec["state"]
    day = op.get("day") if isinstance(op, dict) and is_int(op.get("day")) else None
    held = state in ("veiled", "known") and not (is_int(op.get("held")) and op["held"] == 0) if isinstance(op, dict) else False
    if kind not in OPS:
        return "op", rec
    if kind in ("change", "give", "veil", "shelf") and state != "waiting" or kind == "known" and state not in ("veiled", "known") \
            or kind == "back" and state == "waiting":
        return "state", rec
    if kind == "change":
        if rec["made"] is None:
            return "not made", rec
        recipe = op.get("recipe")
        if not isinstance(recipe, dict) or recipe_codes(recipe, R):
            return "problems", rec
        return "ok", dict(rec, thing=make_item(recipe, R), made=recipe)
    if kind in ("give", "veil") and not is_text(op.get("to")):
        return "hero", rec
    if kind == "give":
        return "ok", dict(rec, state="given", to=op["to"], day=day)
    if kind == "veil":
        if cover_codes(rec["thing"], op.get("cover")):
            return "cover", rec
        if not isinstance(op.get("veil"), str) or not TOKEN.fullmatch(op["veil"]):
            return "token", rec
        return "ok", dict(rec, state="veiled", to=op["to"], cover=tidy_cover(op["cover"]), veil=op["veil"], day=day)
    if kind == "shelf":
        return ("ok", dict(rec, state="shelf", shopId=op["shopId"], day=day)) if is_text(op.get("shopId")) else ("shop", rec)
    if kind == "known":
        return ("ok", dict(rec, state="known", day=day)) if is_int(op.get("said")) and op["said"] >= 1 else ("nobody", rec)
    if held:
        return "held", rec
    if kind == "back":
        return "ok", dict(rec, state="waiting", **dict.fromkeys(("to", "shopId", "cover", "veil", "day")))
    return "ok", None


def moves_check(row, R):
    check_record(row["before"], R)
    need(isinstance(row["steps"], list) and row["steps"], "no steps")
    rec, want = row["before"], []
    for step in row["steps"]:
        need(rec is not None, "a step after the thing was thrown away")
        why, rec = move(rec, step["op"], R)
        want.append({"ok": why == "ok", "why": why, "record": rec})
    return {"want": want}


def moves_honest(row, ctx):
    return dict(row, steps=[dict(s, **copy.deepcopy(w)) for s, w in zip(row["steps"], ctx["want"])])


def moves_null(row, ctx):
    return dict(row, steps=[dict(s, ok=True, why="ok", record=copy.deepcopy(row["before"])) for s in row["steps"]])


def moves_wrong(row, ctx):
    out = moves_honest(row, ctx)
    out["steps"][-1]["ok"] = not out["steps"][-1]["ok"]
    return out


def moves_judge(row, ctx):
    bad = []
    for n, (s, w) in enumerate(zip(row["steps"], ctx["want"])):
        at = "step %d (%s)" % (n + 1, s["op"].get("op") if isinstance(s["op"], dict) else "?")
        bad += differ(at + " ok", s["ok"], w["ok"]) + differ(at + " why", s["why"], w["why"])
        bad += differ(at + " record", tidy_record(s["record"]), tidy_record(w["record"]))
    return bad


def moves_tags(row, ctx):
    tags = set()
    was = row["before"]
    for s, w in zip(row["steps"], ctx["want"]):
        op = s["op"]
        tags.add(("done", op["op"]) if w["ok"] else ("why", w["why"]))
        if was["state"] == "known" and w["why"] == "held":
            tags |= {"moves: a known thing refused for who holds it", "moves: the same, by " + op["op"]}
            if "held" not in op or is_int(op["held"]) and op["held"] >= 1:
                tags.add(("known held", op["op"], "held" in op))
        if was["state"] == "known" and w["ok"] and op["op"] in ("back", "throw"):
            tags |= {"moves: a known thing taken back or thrown away at held 0", ("known free", op["op"])}
        if w["ok"] and op["op"] in ("give", "veil") and op["to"] == CHEST:
            tags.add("moves: a thing handed to the party chest")
        was = w["record"]
    if len(row["steps"]) > 2:
        tags.add("moves: three steps or more")
    if "veiled" in [row["before"]["state"]] + [w["record"]["state"] for w in ctx["want"] if w["record"]]:
        tags.add("moves: begins or passes through veiled")
    return tags


# ---------------------------------------------------------------------------------- hands.jsonl and veil.jsonl

NEW_ID = "<a new id>"  # stands for the id the app gives a new pack entry


def _hero_ok(hero):
    need(isinstance(hero, dict) and is_text(hero.get("id")) and isinstance(hero.get("inventory"), list), "a hero without an id or an inventory")
    need(hero["id"] != CHEST, "a case that names the party chest: this file is about heroes only")


def _day_of(campaign):
    """The campaign's day; None with no campaign, or with one whose day is no whole number (Amendment 1, Q3)."""
    need(campaign is None or isinstance(campaign, dict), "a campaign that is not an object")
    return campaign["day"] if campaign and is_int(campaign.get("day")) else None


def _event(kind, hero, payload, campaign):
    return {"type": kind, "characterId": hero["id"], "payload": dict(payload, **({} if _day_of(campaign) is None else {"day": campaign["day"]}))}


def veiled_entry(thing, cover, token, R):
    """By the contract's table: from the cover and the plain base, never from the thing. Armour asks what its plain base
    asks (Amendment 2, R1)."""
    base = R["plain"].get(thing.get("base")) if isinstance(thing.get("base"), str) else None
    cover = tidy_cover(cover)
    entry = {"name": cover["name"], "kind": "gear", "costCp": 0, "veil": token, "id": NEW_ID, "qty": 1, "equipped": False}
    if base:
        entry.update(base["fields"], **base["asks"], base=base["name"], costCp=base["costCp"])
    if cover["text"]:
        entry["text"] = cover["text"]
    return entry


def hand_check(row, R, veiled=False):
    rec, hero, campaign = row["record"], row["hero"], row["campaign"]
    check_record(rec, R)
    need(rec["to"] != CHEST, "a case that names the party chest: this file is about heroes only")
    day = _day_of(campaign)
    ctx = {"codes": cover_codes(rec["thing"], row["cover"]) if veiled else None, "R": R, "row": row,
           "want": {"ok": False, "why": "hero", "record_after": rec, "hero_after": hero, "entry": None, "event": None}}
    if hero is None:
        return ctx
    _hero_ok(hero)
    why, after = move(rec, {"op": "veil", "to": hero["id"], "cover": row["cover"], "veil": row["token"], "day": day} if veiled
                      else {"op": "give", "to": hero["id"], "day": day}, R)
    ctx["want"]["why"] = why
    if why == "ok":
        entry = veiled_entry(rec["thing"], row["cover"], row["token"], R) if veiled else dict(rec["thing"], id=NEW_ID, qty=1, equipped=False)
        ctx["want"] = {"ok": True, "why": "ok", "record_after": after, "hero_after": dict(hero, inventory=hero["inventory"] + [entry]),
                       "entry": entry, "event": _event("item_gained", hero, {"items": [entry["name"]], "given": True}, campaign)}
    return ctx


def hand_honest(row, ctx):
    out = dict(row, **copy.deepcopy(ctx["want"]))
    if out["entry"]:
        out["entry"]["id"] = out["hero_after"]["inventory"][-1]["id"] = "honest-new-id"
    if ctx["codes"] is not None:
        out["codes"] = list(ctx["codes"])
    return out


def hand_null(row, ctx):
    """hands: nothing is handed over. veil: the thing itself goes into the pack, and every cover is well."""
    out = dict(row, ok=True, why="ok", record_after=row["record"], hero_after=row["hero"], entry=None, event=None)
    if ctx["codes"] is not None:
        out["codes"] = []
        if row["hero"]:
            entry = dict(row["record"]["thing"], id="null-new-id", qty=1, equipped=False)
            out.update(entry=entry, hero_after=dict(row["hero"], inventory=row["hero"]["inventory"] + [entry]),
                       event=_event("item_gained", row["hero"], {"items": [entry["name"]], "given": True}, row["campaign"]))
    return out


def hand_wrong(row, ctx):
    out = hand_honest(row, ctx)
    return dict(out, ok=not out["ok"])


def hand_judge(row, ctx):
    want, bad = ctx["want"], []
    for k in ("ok", "why", "event"):
        bad += differ(k, row[k], want[k])
    bad += differ("record_after", tidy_record(row["record_after"]), tidy_record(want["record_after"]))
    if ctx["codes"] is not None:
        bad += differ("codes", row["codes"], ctx["codes"])
    if want["entry"] is None:
        return bad + differ("entry", row["entry"], None) + differ("hero_after", row["hero_after"], want["hero_after"])
    entry = row["entry"]
    if not isinstance(entry, dict):
        return bad + ["no entry was made"]
    if not is_text(entry.get("id")) or any(isinstance(e, dict) and e.get("id") == entry["id"] for e in row["hero"]["inventory"]):
        bad.append("the entry's id is not text that is new in the pack")
    bad += differ("entry", dict(entry, id=NEW_ID) if "id" in entry else entry, want["entry"])
    return bad + differ("hero_after", row["hero_after"], dict(row["hero"], inventory=row["hero"]["inventory"] + [entry]))


def hands_tags(row, ctx):
    tags = {"ok": {"hands: done"}, "state": {"hands: refused for the state"}, "hero": {"hands: no hero"}}[ctx["want"]["why"]]
    return tags | ({"hands: no campaign"} if row["campaign"] is None else set()) | ({"hands: a thing not made here"} if row["record"]["made"] is None else set())


def veil_tags(row, ctx):
    tags = {("code", c) for c in ctx["codes"]}
    if ctx["want"]["ok"]:
        entry = ctx["want"]["entry"]
        tags |= {"veil: done", "veil: done, with a plain base" if "base" in entry else "veil: done, with no plain base"}
        if entry["kind"] == "armor":
            asks = [k for k in ARMOR_ASKS if k in entry]
            tags |= {"veil: done, plain armour that hinders Stealth"} if "stealth" in asks else set()
            tags |= {"veil: done, plain armour with that and a Strength it asks"} if len(asks) == 2 else set() if asks else {"veil: done, plain armour or a shield with neither"}
            tags |= {"veil: done, a plain shield"} if entry["base"] == "Shield" else set()
            tags |= {"veil: done, a thing without the Stealth its base has"} if "stealth" in asks and "stealth" not in row["record"]["thing"] else set()
    else:
        tags.add("veil: refused")
    if row["record"]["made"] is None:
        tags.add("veil: a thing not made here")
    return tags


# ---------------------------------------------------------------------------------- shelf.jsonl

ROW_FIELDS = ("key", "name", "priceCp", "qty", "reserve")


def key_tells(key, record):
    """Why the key of a row out of the drawer is wrong, or None. Its place is not looked for: the contract lets the
    command deal the keys as a count (notes, R2)."""
    m = SHELF_KEY.fullmatch(key) if isinstance(key, str) else None
    if not m:
        return "is not 1 to 8 letters or digits and then -thing"
    part, name = m.group(1), slug(record["thing"]["name"])
    if part == name or len(part) > 3 and part in name.replace("-", ""):
        return "tells the thing's name"
    return "tells the record's id" if len(part) > 3 and part in record["id"][3:] else None


def bought_entry(thing, price, new_id):
    """What the buyer's pack gets. The book's price stays beside a lower one, as `listCp` (Amendment 4)."""
    less = is_int(thing.get("costCp")) and price < thing["costCp"]
    return dict(copy.deepcopy(thing), costCp=price, id=new_id, qty=1, equipped=False, **({"listCp": thing["costCp"]} if less else {}))


def shelf_check(row, R):
    stocked, puts = row["stocked"], row["puts"]
    for s in stocked:
        need(all(k in s for k in ROW_FIELDS) and is_text(s["key"]) and isinstance(s["reserve"], bool), "a stocked row is not in the contract's form")
        need(s["qty"] != 0 and s["priceCp"] != 0, "a stocked row with a count or a price of 0 (the contract promises none)")
    need(len({s["key"] for s in stocked}) == len(stocked), "two stocked rows with one key")
    seen, accepted, why = set(), [], []
    for p in puts:
        rec = p["record"]
        check_record(rec, R)
        thing = rec["thing"]
        need("listCp" not in thing, "a thing with a `listCp` of its own (the contract promises none)")
        need(rec["made"] is not None or "custom" not in thing, "a thing that was not made here has the field `custom` (the contract promises none)")
        if rec["made"] is None and is_text(thing.get("magic")) and thing.get("kind") in ("weapon", "armor"):
            need(all(k in thing for k in ("base", "bonus", "magical")), "a book's thing on a plain weapon or armour without `base`, `bonus` or `magical`")
        no = ("state" if rec["state"] != "waiting" else "twice" if rec["id"] in seen else
              "number" if not (is_int(p["priceCp"]) and p["priceCp"] >= 1 and is_int(p["qty"]) and 1 <= p["qty"] <= 99) else None)
        accepted.append(no is None)
        why.append(no)
        if no is None:
            seen.add(rec["id"])
    marks = list(row["reserved"]) + list(row["removed"])
    need(all(is_int(i) and 0 <= i < len(puts) and accepted[i] for i in marks), "reserved or removed names a put that is not to be accepted")
    need(len(set(marks)) == len(marks), "one place twice in reserved and removed")
    opened = [dict({k: s[k] for k in ROW_FIELDS}, put=None) for s in stocked]
    for i, p in enumerate(puts):
        if accepted[i] and i not in row["removed"]:
            opened.append({"key": None, "name": p["record"]["thing"]["name"], "priceCp": p["priceCp"], "qty": p["qty"], "reserve": i in row["reserved"], "put": i})
    return {"accepted": accepted, "opened": opened, "why": why, "R": R}


def shelf_honest(row, ctx):
    opened, drawn, bought = [], [], []
    for o in ctx["opened"]:
        r = {k: o[k] for k in ROW_FIELDS}
        r["words"] = None
        if o["put"] is not None:
            thing, r["key"] = row["puts"][o["put"]]["record"]["thing"], "h%d-thing" % o["put"]
            r["words"] = thing.get("text")
            drawn.append({"key": r["key"], "recordId": row["puts"][o["put"]]["record"]["id"]})
            bought.append(bought_entry(thing, o["priceCp"], "honest-%d" % o["put"]))
        opened.append(r)
    counter = [{"key": r["key"], "hero": h, "ok": h == "own" and not r["reserve"]} for h in ("own", "other") for r in opened]
    counter += [{"key": "h%d-thing" % i, "hero": "own", "ok": False} for i in row["removed"]]
    return dict(row, puts=[dict(p, accepted=a) for p, a in zip(row["puts"], ctx["accepted"])], opened=opened, drawn=drawn, extra=[], counter=counter,
                stranger=[r["key"] for r in opened if not r["reserve"]], bought=bought, later=[0] * len(drawn))


def shelf_null(row, ctx):
    return dict(row, puts=[dict(p, accepted=True) for p in row["puts"]], opened=[dict(s, words=None) for s in row["stocked"]], drawn=[], extra=[],
                stranger=[s["key"] for s in row["stocked"]], bought=[], later=[],
                counter=[{"key": s["key"], "hero": h, "ok": h == "own"} for h in ("own", "other") for s in row["stocked"]])


def shelf_wrong(row, ctx):
    return dict(shelf_honest(row, ctx), extra=["drawn"])


def counter_judge(row, want):
    """What the server's own check says of each purchase (Amendment 2). In what order the rows that were taken off come
    is not promised, so none of them is held to a place: each is refused, by a key of its own."""
    opened, removed = row["opened"], [row["puts"][int(i)]["record"] for i in row["removed"]]
    got = [{k: c[k] for k in ("key", "hero", "ok")} for c in row["counter"]]
    first = [{"key": r["key"], "hero": h, "ok": h == "own" and not w["reserve"]} for h in ("own", "other") for r, w in zip(opened, want)]
    if len(got) != len(first) + len(removed):
        return ["`counter` has %d answers and should have %d" % (len(got), len(first) + len(removed))]
    bad = [b for n, (g, w) in enumerate(zip(got, first)) for b in differ("counter[%d]" % n, g, w)]
    seen = {r["key"] for r in opened}
    for g in got[len(first):]:
        bad += differ("counter, of a row taken off", {k: g[k] for k in ("hero", "ok")}, {"hero": "own", "ok": False})
        bad += ["the key %s of a row taken off %s" % (_show(g["key"]), t) for t in {key_tells(g["key"], rec) for rec in removed} - {None}]
        if g["key"] in seen:
            bad.append("the key %s of a row taken off is another row's" % _show(g["key"]))
        seen.add(g["key"])
    return bad


def shelf_judge(row, ctx):
    bad, opened, want = [], row["opened"], ctx["opened"]
    bad += differ("accepted", [p["accepted"] for p in row["puts"]], ctx["accepted"])
    bad += differ("extra", row["extra"], [])
    if len(opened) != len(want):
        return bad + ["the opened shelf has %d rows and should have %d" % (len(opened), len(want))]
    keys = [r["key"] for r in opened]
    if len(set(keys)) != len(keys) or not all(is_text(k) for k in keys):
        bad.append("two opened rows with one key, or a key that is not text")
    drawn, bought, single = [], [], []
    for r, w in zip(opened, want):
        made = w["put"] is not None
        bad += differ("opened row", {k: r[k] for k in ROW_FIELDS}, {k: r["key"] if k == "key" and made else w[k] for k in ROW_FIELDS})
        if made:
            rec = row["puts"][w["put"]]["record"]
            bad += differ("opened row words", r["words"], rec["thing"].get("text"))
            tells = key_tells(r["key"], rec)
            bad += ["the key %s %s" % (_show(r["key"]), tells)] if tells else []
            drawn.append({"key": r["key"], "recordId": rec["id"]})
            single.append(rec["thing"].get("made") is True)
            bought.append(bought_entry(rec["thing"], w["priceCp"], NEW_ID))
        elif not (r["words"] is None or isinstance(r["words"], str)):
            bad.append("a stocked row's words are neither text nor null")
        if "veil" in r:
            bad.append("an opened row has the field `veil`")
    bad += differ("drawn", [{"key": d["key"], "recordId": d["recordId"]} for d in row["drawn"]], drawn)
    bad += differ("stranger", sorted(row["stranger"]), sorted(r["key"] for r, w in zip(opened, want) if not w["reserve"]))
    if len(row["later"]) != len(single):
        bad.append("`later` has %d numbers and should have %d" % (len(row["later"]), len(single)))
    bad += [b for n, (left, one) in enumerate(zip(row["later"], single)) if one for b in differ("later[%d]" % n, left, 0)]
    bad += counter_judge(row, want)
    if not all(is_text(b["id"]) for b in row["bought"]):
        bad.append("a bought entry's id is not text")
    return bad + differ("bought", [dict(b, id=NEW_ID) for b in row["bought"]], bought)


def shelf_tags(row, ctx):
    tags = {("refuse", w) for w in ctx["why"] if w and (w != "number" or any(p["priceCp"] == 0 for p in row["puts"]))}
    for p, ok in zip(row["puts"], ctx["accepted"]):
        if ok and p["record"]["made"]:
            tags |= {"shelf: a made thing put on it", ("fits", ctx["R"]["bases"][p["record"]["made"]["base"]]["fits"])}
    for thing, price in ((row["puts"][o["put"]]["record"]["thing"], o["priceCp"]) for o in ctx["opened"] if o["put"] is not None):
        if is_int(thing.get("costCp")):
            tags.add("shelf: a thing bought for %s" % ("less than its price" if price < thing["costCp"] else "its price or more"))
            tags |= {"shelf: a thing bought for just its price"} if price == thing["costCp"] else set()
        if thing.get("made") is True:
            tags.add("shelf: a made thing in the opened shop")
            tags |= {"shelf: a made weapon, armour or shield in the opened shop"} if thing["kind"] in ("weapon", "armor") else set()
            tags |= {"shelf: a made thing of rarity Common in the opened shop"} if thing["rarity"] == "Common" else set()
            continue
        tags.add("shelf: a thing not made here in the opened shop")
        if is_text(thing.get("magic")) and thing.get("base") in ctx["R"]["plain"]:
            tags.add("shelf: a book's thing on a plain one in the opened shop")
            tags |= {"shelf: a book's thing with a bonus in the opened shop"} if is_int(thing.get("bonus")) and thing["bonus"] > 0 else set()
        elif "magic" not in thing and is_text(thing.get("text")) and thing.get("effects") and slug(thing["name"]) not in ctx["R"]["taken"]:
            tags.add("shelf: a DM's own thing with words and rules in the opened shop")
    for field, line in (("reserved", "shelf: a made thing kept for friends"), ("removed", "shelf: a made thing taken off again")):
        if any(row["puts"][int(i)]["record"]["thing"].get("made") is True for i in row[field]):
            tags.add(line)
    if any(p["record"]["state"] == "veiled" for p in row["puts"]):
        tags.add("shelf: a put of a veiled record")
    if row["reserved"]:
        tags.add("shelf: one kept for friends")
    if row["removed"]:
        tags.add("shelf: one taken off again")
    if not all(ctx["accepted"]):
        tags.add("shelf: a put to refuse")
    return tags


# ---------------------------------------------------------------------------------- routes.jsonl

def views(raw):
    """The answer as sent and as a reader decodes it (JSON escapes, percent escapes), in lower case."""
    plain = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), raw)
    plain = re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": "\r"}.get(m.group(1), m.group(1)), plain, flags=re.S)
    return {raw.lower(), plain.lower(), urllib.parse.unquote_plus(plain).lower()}


def holds(seen, secret):
    """Whether one of the views of an answer holds the secret, letter case aside."""
    return any(secret.lower() in v for v in seen)


def asked_words(secrets, path, sent):
    """The secrets the asker wrote in the request itself: an answer that repeats them tells nothing (Amendment 1, Q6)."""
    said = {v.lower() for text in (path, sent or "") for v in (text, urllib.parse.unquote(text))}
    return {s for s in secrets if any(s.lower() in v for v in said)}


def _json(raw):
    try:
        return json.loads(raw)
    except ValueError:
        return None


def is_day(v):
    try:
        return isinstance(v, str) and bool(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v)) and bool(datetime.date.fromisoformat(v))
    except ValueError:
        return False


def _drawer_kind(raw):
    """Whether an answer of /api/changes or /api/stream tells of a change to the drawer."""
    docs = [_json(raw)] + [_json(line.split(":", 1)[1]) for line in raw.splitlines() if line.startswith("data:")]

    def walk(v):
        if isinstance(v, dict):
            return any(k == "kind" and x == "drawer" or walk(x) for k, x in v.items())
        return isinstance(v, list) and any(x == "drawer" or walk(x) for x in v)

    return any(walk(d) for d in docs) or bool(re.search(r'"kind"\s*:\s*"drawer"', raw))


def shape(method, path):
    """The contract's name for a path, or None for a list of another kind."""
    u = urllib.parse.urlsplit(path)
    q = {k for k, _ in urllib.parse.parse_qsl(u.query, keep_blank_values=True)} - {"as"}
    p = RECORD_ID.sub("id", u.path)
    p = p[len("/api/"):] if p.startswith("/api/") else p
    if p == "events":
        word = p + (" cursor" if "cursor" in q else " limit own" if "own" in q else " limit" if "limit" in q else "")
    else:
        word = " ".join([p] + sorted(q))
    word = word if method == "GET" else method + " " + word
    return word if word in READ_PATHS + WRITE_PATHS else None


def routes_prepare(rows):
    """What the DM's own lists show to be hidden, per case: names, ids and the words of made things still waiting or
    veiled. A line that leaves one out of its `secrets` is held to it all the same."""
    out = {}
    for row in rows:
        try:
            if row["reader"] != "dm" or urllib.parse.urlsplit(row["path"]).path != "/api/drawer":
                continue
            recs = [r for r in _json(row["raw"]) or [] if isinstance(r, dict) and isinstance(r.get("thing"), dict)]
        except SLIPS:
            continue
        hid = [r for r in recs if r.get("state") in ("waiting", "veiled")]
        told = {str(r["thing"].get(k)).lower() for r in recs if r not in hid for k in ("name", "text")}
        for r in hid:
            words = [r.get("id"), r["thing"].get("name")] + ([r["thing"].get("text")] if r.get("made") else [])
            out.setdefault(row["case"], set()).update(w for w in words if is_text(w) and w.lower() not in told and w != BY_HAND)
    return out


def routes_posts(rows):
    """Which records the POST lines of one reader in one case are about: the contract promises one at most."""
    out = {}
    for row in rows:
        if isinstance(row, dict) and row.get("method") == "POST":
            out.setdefault(_key(row.get("reader"), row.get("case")), set()).add(_key(row.get("names")))
    return out


def routes_check(row, R):
    need(row["row"] in ("FORGE-02", "FORGE-03"), "`row` is neither FORGE-02 nor FORGE-03")
    need(row["reader"] in READERS and row["case"] in CASES, "a reader or a case the contract does not name")
    need(row["method"] in ("GET", "PUT", "DELETE", "POST") and row["path"].startswith("/api/"), "not a request of the contract")
    u = urllib.parse.urlsplit(row["path"])
    as_ = "as" in dict(urllib.parse.parse_qsl(u.query, keep_blank_values=True))
    need(as_ == (row["reader"] == "as_player"), "`as` stands in the path for as_player, and for nobody else")
    need(not as_ or row["method"] == "GET", "as_player asks by GET only")
    named = RECORD_ID.search(u.path)
    sent = row["sent"]
    need(sent is None or isinstance(sent, str), "`sent` is neither text nor null")
    write = row["method"] + " " + RECORD_ID.sub("<id>", row["path"])
    if row["method"] == "GET":
        need(sent is None, "a GET with a body: `sent` is null for it")
    else:
        need(write in WRITES, "a write the contract does not have")
        need(WRITES[write] or sent is None, "a DELETE with a body: `sent` is null for it")
        need(is_text(sent) or not WRITES[write], "a PUT or a POST with no body: it could be refused for that alone")
    body = _json(sent) if sent else None
    about = named.group(0) if named else body.get("id") if row["method"] == "POST" and isinstance(body, dict) else None
    need(about == row["names"], "`names` is not the record the request is about")
    need(about is None or RECORD_ID.fullmatch(about), "`names` is not of the form of a record's id")
    need(row["names"] is None or row["reader"] == "dm" or isinstance(row["twin"], dict), "a line that names a record has no twin")
    need(row["method"] != "POST" or len(R.get("posts", {}).get(_key(row["reader"], row["case"]), ())) < 2, "two POST lines of one reader in one case about two records")
    secrets = row["secrets"]
    need(isinstance(secrets, list) and secrets and all(isinstance(s, str) and s.strip() for s in secrets), "no secrets, or an empty one: the line could not fail")
    dm = row["reader"] == "dm"
    need(not dm or row["method"] == "GET" and shape("GET", row["path"]) in DM_PATHS, "a request of the DM's that the contract does not have")
    need(not any(BY_HAND.lower() in s.lower() for s in secrets), "a secret holds the words every PUT is sent with")
    look = set(secrets) | (set() if dm else R.get("shown", {}).get(row["case"], set()))
    if sent is not None:
        inside = views(sent)
        need(not any(holds(inside, s) for s in look if not RECORD_ID.fullmatch(s)), "`sent` holds more of the record than its id")
        day = body.get("day") if isinstance(body, dict) else None
        need(row["method"] != "POST" or is_day(day), "`sent` has no day, as YYYY-MM-DD")
        need(same(body, WRITES[write](row["names"], day)), "`sent` is not the body the contract gives this request")
    if row["names"] and isinstance(row["twin"], dict):  # what was sent for nobody's id (Amendment 3, Q9)
        other = row["twin"]["sent"]
        if sent is None:
            need(other is None, "the twin of a GET or a DELETE was sent a body")
        else:
            twin = _json(other) if isinstance(other, str) else None
            nobody = twin.get("id") if isinstance(twin, dict) else None
            need(isinstance(nobody, str) and RECORD_ID.fullmatch(nobody) and nobody != row["names"] and nobody not in look, "the twin's `sent` has no id that is nobody's")
            need(other == sent.replace(row["names"], nobody), "the twin's `sent` is not the line's with the id changed and nothing else")
    asked = asked_words(look, row["path"], sent)
    need(dm or set(secrets) - asked, "every secret of the line stands in the request: the line could not fail")
    return {"path": u.path, "dm": dm, "secrets": sorted(look - asked), "own": secrets,
            "write": row["method"] != "GET", "shape": shape(row["method"], row["path"])}


def routes_honest(row, ctx):
    if ctx["dm"]:
        if row["names"]:
            return dict(row, status=200, raw=json.dumps({"id": row["names"]}))
        return dict(row, status=200, raw=json.dumps([{"id" if RECORD_ID.fullmatch(s) else "word": s} for s in ctx["own"]]))
    status = 200 if ctx["path"] == "/api/drawer" or not (ctx["write"] or row["names"]) else 403 if ctx["write"] else 404
    raw = "[]" if ctx["path"] == "/api/drawer" else "{}" if status == 200 else json.dumps({"error": "no thing %s" % row["names"]})
    return dict(row, status=status, raw=raw, twin=dict(row["twin"], status=status, raw=raw.replace(row["names"], "mk-" + "0" * 16)) if row["names"] else row["twin"])


def routes_null(row, ctx):
    """A server that knows of no drawer rule: every reader is sent everything (and the DM of such an app nothing)."""
    return dict(row, status=200, raw="[]" if ctx["dm"] else json.dumps(ctx["secrets"]))


def routes_wrong(row, ctx):
    out = routes_honest(row, ctx)
    return dict(out, status=500) if ctx["dm"] else dict(out, raw=out["raw"] + ctx["secrets"][-1].upper())


def routes_judge(row, ctx):
    status, raw, bad = row["status"], row["raw"], []
    if not isinstance(raw, str) or not is_int(status):
        return ["status or raw is not in the contract's form"]
    seen = views(raw)
    if ctx["dm"]:
        bad += differ("status", status, 200)
        doc = _json(raw)
        if holds(seen, BY_HAND):
            bad.append("the DM's drawer holds what only a refused write says: %s" % _show(BY_HAND))
        if row["names"]:
            if not isinstance(doc, dict) or doc.get("id") != row["names"]:
                bad.append("the DM is not sent the record asked for")
            return bad
        gone = [s for s in ctx["own"] if (RECORD_ID.fullmatch(s) or re.search(r"\s", s)) and not holds(seen, s)]
        if row["case"] == "damaged":  # the damaged one's name is excepted: one name, never an id
            names = [s for s in gone if not RECORD_ID.fullmatch(s)]
            gone = [s for s in gone if s not in names[:1]]
        bad += ["the DM's list does not hold %s" % _show(s) for s in gone]
        for r in doc if isinstance(doc, list) else []:
            if isinstance(r, dict) and r.get("state") in ("waiting", "veiled"):
                for s in (r.get("id"), (r.get("thing") or {}).get("name")):
                    if is_text(s) and s not in ctx["own"]:
                        bad.append("the DM's list holds %s, which the line does not name as a secret" % _show(s))
        return bad
    bad += ["%s is sent %s" % (row["reader"], _show(s)) for s in ctx["secrets"] if holds(seen, s)]
    if row["names"] is not None:
        twin = row["twin"]
        bad += differ("status (beside an id that is nobody's)", status, twin["status"])
        if RECORD_ID.sub("<id>", raw) != RECORD_ID.sub("<id>", twin["raw"]):
            bad.append("the answer is not the one for an id that is nobody's")
    if ctx["write"] and not 400 <= status <= 499:
        bad.append("a write was answered %s and not refused" % status)
    if ctx["path"] == "/api/drawer" and not ctx["write"] and not (status == 200 and _json(raw) == []):
        bad.append("GET /api/drawer is not 200 and an empty list for %s" % row["reader"])
    if ctx["path"] in ("/api/changes", "/api/stream") and _drawer_kind(raw):
        bad.append("%s hears of a change to the drawer" % row["reader"])
    return bad


def routes_tags(row, ctx):
    tags = {"routes: " + row["case"]} if row["case"] != "whole" else set()
    if not ctx["dm"]:
        tags.add("routes: not the DM's")
        if ctx["shape"]:
            tags |= {("path", row["reader"] + " " + ctx["shape"])} | ({("write", row["reader"] + " " + ctx["shape"])} if ctx["write"] else set())
        elif row["method"] == "GET" and row["reader"] == "player" and "whole=" in row["path"]:
            tags.add("routes: other kinds read whole by the seated player")
        if row["method"] == "GET" and ctx["path"] in NEW_KINDS and "whole=" in row["path"]:
            tags.add(("kind", row["reader"], ctx["path"]))
        if row["reader"] in ("player", "other", "as_player") and row["method"] == "GET" and row["status"] == 200:
            tags.add("routes: reads a seated reader is answered with 200")
            if ctx["path"] == "/api/stream" and '"kind"' in row["raw"]:
                tags.add("routes: a change heard on the stream by a seated reader")
    if row["row"] == "FORGE-03":
        tags.add("routes: FORGE-03")
    if row["names"]:
        tags.add("routes: names a record")
    return tags


# ---------------------------------------------------------------------------------- said.jsonl

def _count(entry):
    return entry["qty"] if is_int(entry.get("qty")) and entry["qty"] >= 1 else 1


def _held(rec, hero):
    return [i for i, e in enumerate(hero["inventory"]) if isinstance(e, dict) and rec["veil"] is not None and e.get("veil") == rec["veil"]]


def said_check(row, R):
    rec, heroes, campaign = row["record"], row["heroes"], row["campaign"]
    check_record(rec, R)
    need(rec["to"] != CHEST, "a case that names the party chest: this file is about heroes only")
    day = _day_of(campaign)
    need(isinstance(heroes, list) and 1 <= len(heroes) <= 3, "not one to three heroes")
    holders, after, total = [], [], 0
    for h in heroes:
        _hero_ok(h)
        places = _held(rec, h)
        holders += [{"characterId": h["id"], "name": h.get("name"), "packId": h["inventory"][i].get("id"), "qty": _count(h["inventory"][i])} for i in places]
        if not places or rec["state"] not in ("veiled", "known"):
            after.append({"hero": h, "said": 0, "event": None})
            continue
        pack = list(h["inventory"])
        for i in places:
            old = pack[i]
            need(is_text(old.get("id")), "a pack entry without an id")
            pack[i] = dict(rec["thing"], id=old["id"], qty=_count(old), equipped=old.get("equipped") is True,
                           **({"note": old["note"]} if is_text(old.get("note")) else {}))
        total += len(places)
        after.append({"hero": dict(h, inventory=pack), "said": len(places),
                      "event": _event("item_known", h, {"was": rec["cover"]["name"] if rec["cover"] else None, "item": rec["thing"]["name"]}, campaign)})
    return {"want": {"holders": holders, "after": after, "record_after": move(rec, {"op": "known", "said": total, "day": day}, R)[1],
                     "again": [0] * len(heroes)}}


def said_honest(row, ctx):
    return dict(row, **copy.deepcopy(ctx["want"]))


def said_null(row, ctx):
    return dict(row, holders=[], after=[{"hero": h, "said": 0, "event": None} for h in row["heroes"]], record_after=row["record"], again=[0] * len(row["heroes"]))


def said_wrong(row, ctx):
    return dict(said_honest(row, ctx), again=[1] * len(row["heroes"]))


def said_judge(row, ctx):
    want = ctx["want"]
    return (differ("holders", row["holders"], want["holders"]) + differ("record_after", tidy_record(row["record_after"]), tidy_record(want["record_after"]))
            + differ("again", row["again"], want["again"])
            + (["`after` is not one answer for each hero"] if len(row["after"]) != len(want["after"]) else [])
            + [b for n, (g, w) in enumerate(zip(row["after"], want["after"])) for b in differ("after[%d]" % n, {k: g[k] for k in w}, w)])


def said_tags(row, ctx):
    rec, tags = row["record"], set()
    packs = [(h, _held(rec, h)) for h in row["heroes"]]
    having = [(h, p) for h, p in packs if p]
    for h, places in having:
        if any(_count(h["inventory"][i]) > 1 for i in places):
            tags.add("said: a stack of two or more")
        if len(places) > 1:
            tags.add("said: two entries in one pack")
        if h["id"] != rec["to"]:
            tags.add("said: the holder is not who it was given to")
        if any(is_text(h["inventory"][i].get("note")) for i in places):
            tags.add("said: a note")
        if any(isinstance(e, dict) and is_text(e.get("veil")) and e["veil"] != rec["veil"] for e in h["inventory"]):
            tags.add("said: another veiled thing in the same pack")
    if len(having) > 1:
        tags.add("said: two heroes hold it")
    if not having:
        tags.add("said: nobody holds it")
    if rec["state"] == "known":
        tags.add("said: known already")
    if row["campaign"] is None:
        tags.add("said: no campaign")
    return tags


# ---------------------------------------------------------------------------------- kept.jsonl

def keep_entry(entry):
    if not isinstance(entry, dict) or "veil" not in entry:
        return entry
    if is_text(entry["veil"]):
        return {k: v for k, v in entry.items() if k in KEPT_KEYS and not isinstance(v, (dict, list))}
    return {k: v for k, v in entry.items() if k != "veil"}


def _no_trap(v):
    """No key that a screen would trip over and no link, at any depth."""
    if isinstance(v, dict):
        need(not any(k in UNSAFE_KEYS for k in v), "`sent` has a key the contract promises to leave out")
    for x in v.values() if isinstance(v, dict) else v if isinstance(v, list) else ():
        _no_trap(x)
    need(not isinstance(v, str) or "](" not in v, "a text of `sent` has a link in it")


def kept_check(row, R):
    need(row["by"] in ("dm", "player", "solo") and row["how"] in ("whole", "changed"), "`by` or `how` is not one of the contract's")
    need(isinstance(row["sent"], list), "`sent` is not a list")
    for e in row["sent"]:  # what the server refuses whole, so that no line may ask it (Amendment 4)
        need(isinstance(e, dict), "an entry of `sent` that is not an object")
        need(all(e.get(k) is None or isinstance(e[k], str) for k in ("name", "damage")), "a `name` or a `damage` that is not text")
        need(not isinstance(e.get("qty"), (dict, list)), "a `qty` that is not a plain value")
    _no_trap(row["sent"])
    return {"want": [keep_entry(e) for e in row["sent"]]}


def kept_honest(row, ctx):
    return dict(row, status=200, read=copy.deepcopy(ctx["want"]), listed=copy.deepcopy(ctx["want"]))


def kept_null(row, ctx):
    return dict(row, status=200, read=row["sent"], listed=row["sent"])


def kept_wrong(row, ctx):
    return dict(kept_honest(row, ctx), listed=ctx["want"] + [{"id": "stray"}])


def kept_judge(row, ctx):
    return differ("status", row["status"], 200) + differ("read", row["read"], ctx["want"]) + differ("listed", row["listed"], ctx["want"])


def kept_tags(row, ctx):
    tags = {"kept: " + {"dm": "by the DM", "player": "by the player", "solo": "solo"}[row["by"]], "kept: " + row["how"],
            "kept: nothing to do" if same(ctx["want"], row["sent"]) else "kept: something to take away"}
    if any(isinstance(e, dict) and "veil" in e and not is_text(e["veil"]) for e in row["sent"]):
        tags.add("kept: a veil that is no token")
    if any(isinstance(e, dict) and is_text(e.get("veil")) and all(is_text(e.get(k)) for k in ARMOR_ASKS) for e in row["sent"]):
        tags.add("kept: a veiled entry sent with its Strength and its Stealth")
    return tags


# ---------------------------------------------------------------------------------- the one grading path

def _key(*parts):
    return json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)


KINDS = {
    "made.jsonl": dict(check=made_check, judge=made_judge, honest=made_honest, null=made_null, wrong=made_wrong, tags=made_tags,
                       key=lambda r: _key(r["recipe"])),
    "rolls.jsonl": dict(check=rolls_check, judge=rolls_judge, honest=rolls_honest, null=rolls_null, wrong=rolls_wrong, tags=rolls_tags,
                        key=lambda r: _key(r["asked"])),
    "worn.jsonl": dict(check=worn_check, judge=worn_judge, honest=worn_honest, null=worn_null, wrong=worn_wrong, tags=worn_tags,
                       key=lambda r: _key(r["hero"], r["armor"], r["made"])),
    "moves.jsonl": dict(check=moves_check, judge=moves_judge, honest=moves_honest, null=moves_null, wrong=moves_wrong, tags=moves_tags,
                        key=lambda r: _key(r["before"], [s["op"] for s in r["steps"]])),
    "hands.jsonl": dict(check=hand_check, judge=hand_judge, honest=hand_honest, null=hand_null, wrong=hand_wrong, tags=hands_tags,
                        key=lambda r: _key(r["record"], r["hero"], r["campaign"])),
    "shelf.jsonl": dict(check=shelf_check, judge=shelf_judge, honest=shelf_honest, null=shelf_null, wrong=shelf_wrong, tags=shelf_tags,
                        key=lambda r: _key(r["stocked"], [{k: v for k, v in p.items() if k != "accepted"} for p in r["puts"]], r["reserved"], r["removed"])),
    "routes.jsonl": dict(check=routes_check, judge=routes_judge, honest=routes_honest, null=routes_null, wrong=routes_wrong, tags=routes_tags,
                         key=lambda r: _key(r["reader"], r["method"], r["path"], r["case"])),
    "veil.jsonl": dict(check=lambda r, R: hand_check(r, R, veiled=True), judge=hand_judge, honest=hand_honest, null=hand_null, wrong=hand_wrong,
                       tags=veil_tags, key=lambda r: _key(r["record"], r["hero"], r["campaign"], r["cover"], r["token"])),
    "said.jsonl": dict(check=said_check, judge=said_judge, honest=said_honest, null=said_null, wrong=said_wrong, tags=said_tags,
                       key=lambda r: _key(r["record"], r["heroes"], r["campaign"])),
    "kept.jsonl": dict(check=kept_check, judge=kept_judge, honest=kept_honest, null=kept_null, wrong=kept_wrong, tags=kept_tags,
                       key=lambda r: _key(r["by"], r["how"], r["sent"])),
}
SLIPS = (KeyError, TypeError, AttributeError, IndexError, ValueError)


def _app_failed(row):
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
    """Every distinct unit of one file, judged: (units by key, the keys in order)."""
    kind, units, order = KINDS[name], {}, []
    if name == "routes.jsonl":
        R = dict(R, shown=routes_prepare(rows), posts=routes_posts(rows))
    if name == "rolls.jsonl":
        R = dict(R, before=rolls_prepare(rows))
    for n, row in enumerate(rows):
        rid = row.get("id") if isinstance(row, dict) else None
        rid = rid if isinstance(rid, str) else "line %d" % (n + 1)
        req = "FORGE-03" if name == "routes.jsonl" and isinstance(row, dict) and row.get("row") == "FORGE-03" else REQ_OF[name]
        u = {"id": rid, "req": req, "state": "graded", "bad": [], "null_right": False, "tags": set(), "selfcheck": [], "copies": 1,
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
            case = {k: v for k, v in row.items() if k != APP_ERROR}
            u["null_right"] = not judged(kind, kind["null"](case, ctx), ctx)
            off = judged(kind, kind["honest"](case, ctx), ctx)
            if off:
                u["selfcheck"].append("%s %s: this lane's honest answer was judged wrong (%s)" % (name, rid, off[0]))
            if not judged(kind, kind["wrong"](case, ctx), ctx):
                u["selfcheck"].append("%s %s: a corrupted answer was judged right" % (name, rid))
            try:
                u["tags"] = kind["tags"](row, ctx)
            except SLIPS:
                u["tags"] = set()
            if not u["null_right"]:
                u["tags"] = u["tags"] | {"%s: units the null gets wrong" % name.split(".")[0]}
        key = _key("no key", n) if key is None else key
        u["case"] = key
        if key in units:  # a line seen twice counts once, and is right only when every copy is
            first = units[key]
            first["copies"] += 1
            first["bad"] = first["bad"] or u["bad"]
            first["failed"] = first["failed"] or u["failed"]
            first["selfcheck"] += u["selfcheck"]
        else:
            units[key] = u
            order.append(key)
    return units, order


def grade_files(files, R):
    return {name: grade_file(name, files.get(name, {}).get("rows") or [], R) for name in FILES}


def coverage_counts(graded):
    out = {}
    for line in COVERAGE:
        name = line.split(":", 1)[0] + ".jsonl"
        tags = [u["tags"] for u in graded[name][0].values() if u["state"] == "graded"]
        if line in COVER_KINDS:
            family, least = COVER_KINDS[line]
            seen = {}
            for t in (t for ts in tags for t in ts if isinstance(t, tuple) and t[0] == family):
                seen[t] = seen.get(t, 0) + 1
            out[line] = sum(1 for v in seen.values() if v >= least)
        else:
            out[line] = sum(line in ts for ts in tags)
    return out


def _excused(line, count, least, graded):
    """A coverage line short only by lines the app failed on: those are wrong units, so the word is FAIL and not "too
    few". It can never help a PASS: a run with one such line has a wrong unit."""
    name = line.split(":", 1)[0] + ".jsonl"
    return count + sum(1 for u in graded[name][0].values() if u["failed"] and line not in u["tags"]) >= least


def _empty_table():
    return {r: {"units": 0, "right": 0, "wrong": 0, "ungraded": 0, "null_right": 0, "wrong_ids": [], "ungraded_ids": []} for r in REQUIREMENTS}


def requirement_table(graded):
    table = _empty_table()
    for name in FILES:
        units, order = graded[name]
        for u in (units[k] for k in order):
            t = table[u["req"]]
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


# ---------------------------------------------------------------------------------- collect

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


# ---------------------------------------------------------------------------------- grade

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
    """The judge on the contract's own worked example, typed here by hand, with no rules data."""
    sword = {"id": "longsword", "name": "Longsword", "costCp": 1500, "kind": "weapon", "category": "c", "weight": "w", "damage": "d", "properties": "p", "mastery": "m"}
    R, kind = rules_from({"weapons": [sword], "armor": [], "gear": []}, []), KINDS["made.jsonl"]
    row = {"recipe": {"base": "longsword", "properties": [{"id": "edge-1"}], "quirk": {"id": "candle"}}, "problems": [], "item": {
        "name": "Truehoned Longsword", "base": "Longsword", "rarity": "Uncommon", "costCp": 41500, "bonus": 1, "attunement": False, "magical": True,
        "made": True, "text": "You have a +1 bonus to attack rolls and damage rolls made with this magic weapon.\n\n_Quirk._ Candles lean toward it.",
        **{k: sword[k] for k in ("kind", "category", "weight", "damage", "properties", "mastery")}}}
    ctx, problems = kind["check"](row, R), []
    if judged(kind, row, ctx):
        problems.append("grader self-check: the true key was not judged right")
    if not judged(kind, kind["wrong"](row, ctx), ctx) or not judged(kind, kind["null"](row, ctx), ctx):
        problems.append("grader self-check: a wrong key was judged right")
    return problems


def _folder_problems(folder, where):
    problems, cm = [], folder["cmanifest"]
    if cm is None:
        problems.append("%s: the command left no manifest.json of its own" % where)
    elif cm.get("contract") != LANE:
        problems.append("%s: the command's manifest does not say contract %s" % (where, LANE))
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

    result = {"lane": LANE, "grader": GRADER_VERSION, "run_id": m.get("run_id") or os.path.basename(os.path.normpath(run["dir"])),
              "bar": BAR, "min_n": sum(MIN_UNITS.values()), "stand_in": False, "void": void, "requirements": _empty_table(),
              "headline": None, "null": None, "coverage": {}, "short": [], "controls": {}, "duplicates": 0, "ungraded": 0, "app_errors": 0}
    if R is None or any(not run["files"][n]["found"] for n in FILES):
        return dict(result, verdict="VOID", why="instrument void: %s (n reported as 0)" % "; ".join(void[:8]), n=0)

    graded = grade_files(run["files"], R)
    table, cover = requirement_table(graded), coverage_counts(graded)
    for name in FILES:
        for u in graded[name][0].values():
            void += u["selfcheck"][:2]
    cases = lambda g, names: {name: {u["case"] for u in g[name][0].values()} for name in names}  # noqa: E731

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
            wrong = {n: sum(1 for u in sg[n][0].values() if u["state"] == "graded" and u["bad"] and u["req"] == req) for n in BREAK_FILES[word]}
            controls[word] = "wrong units of %s: %s" % (req, ", ".join("%s %d" % kv for kv in wrong.items()))
            blind = [n for n, k in wrong.items() if not k]
            if blind:
                void.append("control: with %s=%s every unit of %s in %s is still judged right: the lane cannot see that break" % (BREAK_ENV, word, req, ", ".join(blind)))
            mine = [n for n in FILES if REQ_OF[n] == req]
            if cases(sg, mine) != cases(graded, mine):
                void.append("control: the %s break did not write the same cases of %s as the run" % (word, req))
    else:
        controls = {"skipped": "the run itself is a broken one (%s)" % broken}

    every = [u for name in FILES for u in graded[name][0].values()]
    n_by_file = {name: sum(1 for u in graded[name][0].values() if u["state"] == "graded") for name in FILES}
    n, right = sum(n_by_file.values()), sum(t["right"] for t in table.values())
    ungraded = sum(t["ungraded"] for t in table.values())
    short = ["%s: %d of %d units" % (name, n_by_file[name], MIN_UNITS[name]) for name in FILES if n_by_file[name] < MIN_UNITS[name]]
    thin = ["%s: %d of %d" % (k, cover[k], least) for k, least in COVERAGE.items() if cover[k] < least and not _excused(k, cover[k], least, graded)]
    declared = cm.get("rows") if isinstance(cm.get("rows"), dict) else {}
    starved = [name for name in FILES if is_int(declared.get(name)) and declared[name] < MIN_UNITS[name]]
    failing = [r for r in REQUIREMENTS if table[r]["wrong"]]
    if failing:
        thin = [t for t in thin if not t.startswith(ANSWER_LINES)]
    nothing = [r for r in REQUIREMENTS if table[r]["units"] and table[r]["null_right"] >= table[r]["units"]]
    wrong_note = ("; wrong so far: " + "; ".join("%s %d (first: %s)" % (r, table[r]["wrong"], table[r]["wrong_ids"][0]) for r in failing)) if failing else ""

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
        why = "%d of 3 requirements hold; not done: %s" % (3 - len(failing), "; ".join(
            "%s %d of %d units wrong (first: %s)" % (r, table[r]["wrong"], table[r]["units"], table[r]["wrong_ids"][0]) for r in failing))
    elif ungraded:
        word = "MARGINAL"
        why = ("every graded unit is right (%d), but %d units could not be graded under the contract, so the bar is "
               "neither shown met nor missed: %s" % (n, ungraded, "; ".join(i for t in table.values() for i in t["ungraded_ids"])[:600]))
    else:
        word = "PASS"
        why = ("all three requirements hold on every unit: %d of %d distinct units right, the null %d; each of the three "
               "break switches was seen to fail its requirement" % (right, n, sum(t["null_right"] for t in table.values())))
    return dict(result, verdict=word, why=why, n=0 if word == "VOID" else n, headline=(100.0 * right / n) if n else None,
                null=(100.0 * sum(t["null_right"] for t in table.values()) / n) if n else None, requirements=table, coverage=cover,
                short=short + thin, controls=controls, duplicates=sum(u["copies"] - 1 for u in every),
                app_errors=sum(1 for u in every if u["failed"]), ungraded=ungraded, n_by_file=n_by_file)


def grade(run_dir):
    R, problems = load_rules()
    return evaluate(load_run(run_dir), R, problems)


def honest_grade(result, run_dir):
    fmt = lambda v: "none" if v is None else "%.1f" % v  # noqa: E731
    t = result["requirements"]
    wrong = ["%s %s" % (r, i) for r in REQUIREMENTS for i in t[r]["wrong_ids"]]
    lines = [
        "# %s honest grade: %s" % (LANE, result["run_id"]),
        "",
        "1. **Verdict: %s.** %s" % (result["verdict"], result["why"]),
        "2. **Headline:** %s%% of %d distinct units right (the bar is %s%% of every requirement's units; the least n is %d); the null, an app "
        "without a forge, scores %s%% on the same units. The cases are a fixed list, not a sample: there is no interval, and a second run adds "
        "no unit." % (fmt(result["headline"]), result["n"], fmt(result["bar"]), result["min_n"], fmt(result["null"])),
        "",
        "   | Requirement | Units | Right | Wrong | Not graded | The null right |",
        "   |---|---|---|---|---|---|",
    ] + ["   | %s | %d | %d | %d | %d | %d |" % (r, t[r]["units"], t[r]["right"], t[r]["wrong"], t[r]["ungraded"], t[r]["null_right"]) for r in REQUIREMENTS] + [
        "",
        "3. **What did not hold:** %s" % ("; ".join((result["void"] + wrong)[:40]) or "nothing."),
        "4. **Ceiling:** every unit right is the most this grader can show. It says the fixed cases hold, and nothing about a case that is not in them.",
        "5. **Exercised:** the break controls: %s. Coverage short: %s. %d repeated lines counted once; %d units not graded; %d lines the app threw on "
        "or gave nothing for (each a wrong unit)." % ("; ".join("%s: %s" % kv for kv in sorted(result["controls"].items())) or "not reached",
                                                      "; ".join(result["short"]) or "none", result["duplicates"], result["ungraded"], result["app_errors"]),
        "6. **Evidence:** run `%s`; series `foundry-gym/series/%s.json`; prereg `foundry-gym/prereg/%s.json`; the grader's questions "
        "`foundry-gym/contracts/G4-grader-notes.md`." % (run_dir, LANE, LANE),
        "7. **What this lane cannot see:** the screens, and that they call these functions in the right order; a path of the server the command does "
        "not ask, and answer headers; a text word of a secret that the command left out for a thing that was not made here; seeds beyond the "
        "twelve listed ones; properties that only change words on the sheet or Initiative; whether the sheet minds the Stealth and the Strength that "
        "armour made here or handed over veiled carries; whether a body that was refused would have been taken from the DM, whether the copy it asks for "
        "is there; whether the app deals a shelf's key at random; whether what is held is counted right, in the packs and in the party chests; what becomes of a "
        "veiled thing in a party chest or in a trade (the notes, Q13); a hero the server refuses to keep; what the buyer has in the purse; whether a thing that was not made here comes back to a shelf; two devices at one moment; the price a shop asks; a hero's file edited on the disk; that the command "
        "calls the shipped modules and holds no copy of a rule (the lane never opens the builder's code).",
        "8. **Rollback:** this lane deploys nothing.",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------------- selftest: planted runs

def _hex(n):
    return hashlib.sha256(str(n).encode()).hexdigest()[:16]


def _rc(base, *props, quirk="hums", **more):
    return dict({"base": base, "properties": [{"id": p.split(":")[0], "type": p.split(":")[1]} if ":" in p else {"id": p} for p in props],
                 "quirk": {"id": quirk} if quirk in QUIRKS else {"words": quirk}}, **more)


def _rec(R, n, recipe=None, thing=None, **more):
    out = {"id": "mk-" + _hex(n), "campaignId": "camp", "state": "waiting", "thing": copy.deepcopy(thing) if thing else make_item(recipe, R),
           "made": recipe, "to": None, "shopId": None, "cover": None, "veil": None, "day": None, "createdAt": "2026-01-01T00:00:00Z"}
    return dict(out, **more)


# Things out of the books, in this grader's own fixtures' form.
_POTION = {"name": "Potion of Poison", "kind": "magic", "rarity": "Uncommon", "attunement": False, "text": "It looks like something better.", "costCp": 20000}
_SWORD = {"name": "Old Family Blade", "magic": "Sword of Sharpness", "kind": "weapon", "base": "Longsword", "rarity": "Very Rare", "costCp": 4001500}
_ROPE = {"name": "Rope", "kind": "gear", "costCp": 100}
_CHARM = {"name": "Grandmother's Thimble", "kind": "magic", "text": "It is warm.", "effects": [{"type": "save_bonus", "value": 1}], "costCp": 900}
_BLADE = {"name": "Longsword, +1", "magic": "Weapon, +1", "magical": True, "bonus": 1, "kind": "weapon", "base": "Longsword", "rarity": "Uncommon", "costCp": 41500}
_MITHRAL = {"name": "Mithral Plate Armor", "magic": "Mithral Armor", "magical": True, "kind": "armor", "base": "Plate Armor", "ac": "18", "rarity": "Uncommon", "costCp": 190000}


def _fx_made(R):
    out, quirks = [], list(QUIRKS)
    home = {"weapon": ("longsword", "club", "sling", "rapier"), "armor": ("plate-armor", "chain-shirt", "leather-armor"),
            "shield": ("shield",), "worn": tuple(WORN)}
    for n, (i, p) in enumerate(PROPS.items()):
        for fits in p["fits"]:
            bases = home[fits]
            out.append(_rc(bases[n % len(bases)], i + (":" + TYPES[n % 10] if i == "proof" else ""), quirk=quirks[len(out) % 16]))
    for pair in (("longsword", "edge-1", "quick"), ("dagger", "edge-3", "glow"), ("maul", "edge-2", "clean"), ("ring", "ward-1", "steady-1"),
                 ("cloak", "ward-2", "steady-2"), ("belt", "might-23", "ward-2"), ("shield", "boss-1", "proof:cold"), ("shield", "boss-2", "proof:acid"),
                 ("plate-armor", "plate-3", "north"), ("hide-armor", "plate-1", "proof:fire"), ("boots", "climb", "swim"), ("gloves", "hush", "hawk"),
                 ("circlet", "wit-19", "hale-19"), ("amulet", "glow", "clean"), ("bracers", "might-19", "swim"), ("whip", "quick", "north"),
                 ("splint-armor", "plate-2", "glow")):
        out.append(_rc(*pair, quirk="  It sulks, \n quietly.  " if len(out) % 4 == 0 else "moths"))
    out += [_rc("club", "edge-1", name=n) for n in ("  Old \t Knocker ", "X", "a" * 80, "Rope of Sand", "   ")]
    out.append(_rc("ring", "swim", quirk="w" * 200))
    bad = [_rc("halo", "glow"), _rc("Club", "glow"), dict(_rc("club"), properties=None), _rc("club"), _rc("club", "glow", "clean", "north"),
           _rc("ring", "glow", "clean", "swim"), _rc("club", "sharp"), _rc("club", "glow", "Edge-1"), _rc("club", "ward-1"), _rc("ring", "edge-1"),
           _rc("shield", "plate-1", "glow"), _rc("club", "edge-1", "edge-2"), _rc("ring", "glow", "glow"), _rc("ring", "proof"), _rc("ring", "proof:Fire"),
           _rc("shield", "proof:slashing"), dict(_rc("ring", "glow"), quirk=None), dict(_rc("ring", "glow"), quirk={"id": "nope"}),
           dict(_rc("ring", "glow"), quirk={"words": " \n "}), _rc("ring", "glow", quirk="w" * 201), dict(_rc("ring", "glow"), quirk={"words": 7}),
           _rc("ring", "glow", name="a" * 81), _rc("ring", "glow", name=" ?! "), _rc("ring", "glow", name="longsword"), _rc("club", "glow", name=" Bag of  Holding"),
           _rc("halo", "glow", "clean", "north"), _rc("halo", "ward-1", "ward-2", "nope", name="Rope", quirk=" "), dict(_rc("halo"), quirk=None), _rc("club", "proof", "proof"),
           _rc("ring", "glow", name=7), _rc("ring", "glow", name=["Rope"])]
    out += [dict(_rc("cape" if n else "cloak", "glow"), quirk={"id": None, "words": " It sighs. "}) for n in range(2)]
    return [{"recipe": r} for r in out + bad]


def _fx_rolls(R):
    asks = [(f, r) for f in _ALL + (None,) for r in RARITIES + (None,)] + [("weapon", "Legendary")]
    return [{"asked": {"seed": n, "fits": f, "rarity": r}} for n, (f, r) in enumerate(asks)] + [
        {"asked": {"seed": n, "fits": None, "rarity": None}} for n in LISTED_SEEDS]


def _fx_worn(R):
    out = []

    def hero(level=5, **scores):
        return {"level": level, "scores": dict(dict(str=14, dex=16, con=13, int=8, wis=12, cha=10), **scores)}

    def add(h, armor, *things):
        out.append({"hero": h, "armor": armor, "made": [{"recipe": r, "equipped": e, "attuned": a} for r, e, a in things]})

    helps = [_rc("ring", p) for p in ("ward-1", "ward-2", "steady-1", "steady-2", "might-19", "might-21", "might-23", "hale-19", "wit-19",
                                      "proof:fire", "climb", "swim")]
    for n, r in enumerate(helps):
        add(hero(1 + n), (None, "leather-armor", "chain-shirt")[n % 3], (r, True, True))
    for r in helps[:7]:
        add(hero(9), None, (r, True, False))
    for r in helps[4:9]:
        add(hero(9), None, (r, False, True))
    for n, (b, p) in enumerate((("longsword", "edge-1"), ("rapier", "edge-2"), ("longbow", "edge-3"), ("whip", "glow"), ("club", "clean"),
                                ("dagger", "north"), ("sling", "edge-1"))):
        add(hero(17, str=8 + n * 2), None, (_rc(b, p), True, False))
    ready = _rc("longsword", "edge-1", "quick")
    add(hero(4), None, (ready, True, False))
    add(hero(4), None, (ready, True, True))
    for b, p in (("plate-armor", "plate-1"), ("hide-armor", "plate-2"), ("studded-leather-armor", "plate-3"), ("ring-mail", "proof:cold")):
        add(hero(20, str=16), None, (_rc(b, p), True, True))
    for p in ("boss-1", "boss-2", "boss-3", "proof:acid"):
        add(hero(13), "breastplate", (_rc("shield", p), True, True))
    for s in (19, 20, 24):
        add(hero(8, str=s), None, (helps[4], True, True))
    add(hero(8), "splint-armor", (helps[4], True, True), (_rc("club", "edge-3"), True, False))
    add(hero(8), None, (helps[0], True, True), (helps[1], True, True))
    add(hero(8), None, (helps[2], True, True), (_rc("cloak", "steady-2"), True, True))
    add(hero(8, dex=6), "half-plate-armor", (_rc("shield", "boss-1", "quick"), True, False), (_rc("whip", "edge-1"), True, True))
    return out


_FAKE_COVER = {"name": "  A plain \t thing ", "text": " It is cold to the touch. "}


def _fx_moves(R):
    out = []

    def add(rec, *ops):
        out.append({"before": rec, "steps": [{"op": o} for o in ops]})

    give, shelf = {"op": "give", "to": "h1", "day": 3}, {"op": "shelf", "shopId": "s1", "day": 4}
    recipes = [_rc("ring", "ward-1"), _rc("club", "edge-1", "quick"), _rc("shield", "boss-1"), _rc("plate-armor", "plate-1"), _rc("boots", "swim"),
               _rc("belt", "might-19")]
    for n, r in enumerate(recipes):
        rec, tok = _rec(R, "m%d" % n, r), "u-" + _hex("t%d" % n)
        veil = {"op": "veil", "to": "h1", "cover": _FAKE_COVER, "veil": tok, "day": 5 if n else None}
        add(rec, {"op": "change", "recipe": _rc("cloak", "steady-1", name=" Mended   thing", quirk=" It hums. ")}, give, {"op": "back"})
        add(rec, dict(give, day="soon"), give)
        add(rec, veil, {"op": "known", "said": 0, "day": 6}, {"op": "back", "held": 1}, {"op": "known", "said": 1 + n, "day": 6}, {"op": "back"}, {"op": "throw"}, {"op": "back", "held": 1 + n},
            {"op": "throw", "held": 1}, {"op": "back", "held": 0}, shelf)
        add(rec, dict(veil, to=CHEST), {"op": "known", "said": 1, "day": 7}, {"op": "throw", "held": 0})
        add(rec, veil, {"op": "throw"}, {"op": "back"}, {"op": "back", "held": 0}, {"op": "throw"})
        add(rec, shelf, {"op": "back"}, {"op": "back"})
        add(rec, dict(veil, cover={"name": rec["thing"]["name"]}), dict(veil, veil="u-1"), dict(veil, to=""))
        add(rec, {"op": "give", "to": None}, {"op": "shelf", "shopId": ""}, {"op": "sell"}, {"op": "known", "said": 1})
        add(rec, {"op": "change", "recipe": _rc("cloak", "edge-1")}, {"op": "throw"})
    for n, thing in enumerate((_POTION, _SWORD, _ROPE)):
        add(_rec(R, "b%d" % n, thing=thing), {"op": "change", "recipe": recipes[0]}, give)
    return out


def _hero(n, *extra):
    return {"id": "h%s" % n, "name": "Hero %s" % n, "inventory": [{"id": "p1", "name": "Torch", "qty": 5}] + list(extra), "currency": {"gp": 5}}


def _fx_hands(R):
    out, camp = [], {"id": "camp", "day": 12}
    recipes = [_rc("ring", "ward-1"), _rc("club", "edge-1"), _rc("shield", "boss-1"), _rc("plate-armor", "plate-1"), _rc("boots", "swim"), _rc("belt", "might-19")]
    for n in range(12):
        out.append({"record": _rec(R, "g%d" % n, recipes[n % 6]), "hero": _hero(n), "campaign": camp if n % 3 else None})
    for n, thing in enumerate((_POTION, _SWORD, _ROPE, dict(_ROPE, name="Net"))):
        out.append({"record": _rec(R, "gb%d" % n, thing=thing), "hero": _hero(n), "campaign": camp})
    for n, state in enumerate(("given", "shelf", "known", "veiled")):
        out.append({"record": _rec(R, "gs%d" % n, recipes[n], state=state), "hero": _hero(n), "campaign": camp})
    out += [{"record": _rec(R, "gn%d" % n, recipes[n], state=s), "hero": None, "campaign": camp} for n, s in enumerate(("waiting", "given"))]
    out += [{"record": _rec(R, "gd%d" % n, recipes[3]), "hero": _hero(n), "campaign": c} for n, c in enumerate(({"id": "camp", "day": "soon"}, {"id": "camp"}, {"id": "camp", "day": 1.5}))]
    return out


def _fx_shelf(R):
    out = []
    recipes = [_rc("club", "edge-1"), _rc("plate-armor", "plate-1"), _rc("shield", "boss-1"), _rc("ring", "ward-1"), _rc("club", "glow"), _rc("cloak", "north")]
    for n in range(23):
        stocked = [{"key": "k%d" % i, "name": "Row %d" % i, "priceCp": 100 + i, "qty": 1 + i, "reserve": i % 2 == 1} for i in range(n % 5)]
        first, second = _rec(R, "s%d" % n, recipes[n % 6]), _rec(R, "sb%d" % n, thing=(_POTION, _ROPE, _CHARM, _BLADE)[n % 4])
        puts = [{"record": first, "priceCp": first["thing"]["costCp"] if n % 5 == 0 else 41500 + n, "qty": 1}, {"record": second, "priceCp": 7, "qty": 99}]
        if n % 3 == 0:
            puts.append([{"record": first, "priceCp": 5, "qty": 1}, {"record": _rec(R, "sc%d" % n, recipes[0]), "priceCp": 0, "qty": 1},
                         {"record": _rec(R, "sd%d" % n, recipes[1], state="given"), "priceCp": 5, "qty": 1},
                         {"record": _rec(R, "se%d" % n, recipes[3], state="veiled", to="h1", cover={"name": "Ring", "text": ""}, veil="u-" + _hex(n)), "priceCp": 5, "qty": 1}][n // 3 % 4])
        out.append({"stocked": stocked, "puts": puts, "reserved": [0] if n % 2 else [], "removed": [[0], [1], [], []][n % 4]})
    return out


def _fx_routes(R):
    out, ids, hero = [], {c: "mk-" + _hex("route" + c) for c in CASES}, "ch1"
    names = {"whole": "Watchful Ring", "damaged": "Steadfast Shield", "after": "Oxstrong Belt"}
    reads = ["/api/drawer", "/api/drawer?light=1", "/api/drawer?whole=1", "/api/drawer/ID", "/api/drawer/ID/picture", "/api/changes?since=0",
             "/api/stream?since=0", "/api/events?limit=0", "/api/events?limit=0&own=*", "/api/events?cursor=0", "/api/copies", "/api/health", "/api/table",
             "/api/characters?whole=1", "/api/shops?whole=1", "/api/campaigns?whole=1", "/api/trades?whole=1", "/api/chests?whole=1"]
    writes = [("PUT", "/api/drawer/ID"), ("PUT", "/api/drawer/ID?changed=thing"), ("PUT", "/api/drawer/ID?new=1"), ("DELETE", "/api/drawer/ID"),
              ("POST", "/api/copies/restore")]

    def add(reader, method, path, case, row="FORGE-02"):
        if reader == "as_player":
            path += ("&" if "?" in path else "?") + "as=" + hero
        named = ids[case] if "ID" in path or method == "POST" else None
        body = WRITES.get(method + " " + path.replace("ID", "<id>"))
        twin = {"sent": json.dumps(body("mk-" + "0" * 16, "2026-01-02")) if body else None}
        out.append({"row": row, "reader": reader, "method": method, "path": path.replace("ID", ids[case]), "names": named, "case": case,
                    "sent": json.dumps(body(named, "2026-01-02")) if body else None, "twin": twin if named else None, "secrets": [names[case], "sideways", ids[case]]})

    for reader in ("player", "other", "unseated", "as_player"):
        for p in reads:
            add(reader, "GET", p, "whole")
        for m, p in writes if reader != "as_player" else []:
            add(reader, m, p, "whole")
        for p in reads[:4]:
            add(reader, "GET", p, "damaged")
        for p in reads[:8]:
            add(reader, "GET", p, "after", "FORGE-03" if p in reads[4:7] else "FORGE-02")
    for case in CASES:
        for p in reads[:4]:
            add("dm", "GET", p, case)
    return out


def _fx_veil(R):
    out, camp = [], {"id": "camp", "day": 12}
    recipes = [_rc("ring", "ward-1"), _rc("club", "edge-1"), _rc("shield", "boss-1"), _rc("plate-armor", "plate-1"), _rc("boots", "swim"), _rc("sling", "glow")]
    covers = [{"name": "Ring"}, {"name": " Potion of  Healing ", "text": "  Red. "}, {"name": "Thing", "text": None}]

    def add(n, rec, cover, hero=0, token=None):
        out.append({"record": rec, "hero": _hero(n) if hero == 0 else hero, "campaign": camp if n % 3 else None, "cover": cover,
                    "token": token or "u-" + _hex("v%s" % n)})

    for n in range(20):
        add(n, _rec(R, "v%d" % n, recipes[n % 6]), covers[n % 3])
    for n, thing in enumerate((_POTION, _SWORD, dict(_POTION, name="Odd Oil"))):
        add(30 + n, _rec(R, "vb%d" % n, thing=thing), covers[1])
    for n, r in enumerate((_rc("padded-armor", "glow"), _rc("breastplate", "plate-1"))):
        add(70 + n, _rec(R, "vr%d" % n, r), covers[0])
    for n, thing in enumerate((_MITHRAL, dict(_MITHRAL, name="Odd Plate", strength="Str 9", stealth="Quiet"))):
        add(80 + n, _rec(R, "vx%d" % n, thing=thing), covers[2])
    for n, (rec, cover) in enumerate([(_rec(R, "vp%d" % i, thing=dict(_ROPE, name="Rope %d" % i)), covers[0]) for i in range(3)] + [
            (_rec(R, "vq%d" % i, recipes[0]), c) for i, c in enumerate((
                {"name": ""}, {"name": "?"}, {"name": "a" * 81}, None, {"name": 5}, {"name": "A", "text": "b" * 601}, {"name": "A", "text": 5}, {"name": "", "text": "c" * 700},
                {"name": "A ring, perhaps a watchful ring"}, {"name": "A", "text": "It is a Watchful-Ring!"}, {"name": "watchful ring"}))] + [
            (_rec(R, "vm", thing=_SWORD), {"name": "The sword of sharpness"})]):
        add(40 + n, rec, cover)
    add(60, _rec(R, "vh", recipes[0]), covers[0], hero=None)
    add(61, _rec(R, "vs", recipes[0], state="given"), covers[0])
    add(62, _rec(R, "vt", recipes[0]), covers[0], token="u-XYZ")
    return out


def _fx_said(R):
    out, camp = [], {"id": "camp", "day": 12}
    recipes = [_rc("ring", "ward-1"), _rc("club", "edge-1"), _rc("belt", "might-19")]
    for n in range(36):
        tok, other = "u-" + _hex("d%d" % n), "u-" + _hex("other")
        rec = _rec(R, "d%d" % n, recipes[n % 3], state="known" if n % 6 == 5 else "veiled", to="h2" if n % 4 == 3 else "h1",
                   cover={"name": "Dull thing", "text": ""}, veil=tok, day=2)
        held = {"id": "x1", "name": "Dull thing", "kind": "gear", "veil": tok, "qty": (1, 3, 0)[n % 3], "equipped": n % 2 == 0, "attuned": True}
        if n % 5 == 0:
            held["note"] = " mine "
        first = [held] + ([dict(held, id="x2", qty=2)] if n % 7 == 0 else []) + ([dict(held, id="x3", veil=other)] if n % 8 == 0 else [])
        heroes = [_hero(1, *(first if n % 6 != 4 else []))]
        if n % 5 in (1, 2):
            heroes.append(_hero(2, *([dict(held, id="y1")] if n % 6 != 4 else [])))
        out.append({"record": rec, "heroes": heroes, "campaign": camp if n % 9 else None})
    tok = "u-" + _hex("bare")
    for n, (state, c) in enumerate((("veiled", camp), ("known", {"id": "camp", "day": None}))):  # no cover, a day that is none, and armour that asks
        out.append({"record": _rec(R, "db%d" % n, _rc("plate-armor", "plate-1"), state=state, to="h1", veil=tok), "campaign": c,
                    "heroes": [_hero(1, {"id": "x1", "name": "Mail", "kind": "armor", "veil": tok, "qty": 1, "equipped": True})]})
    out.append({"record": _rec(R, "dw", recipes[0]), "heroes": [_hero(1), _hero(2), _hero(3)], "campaign": camp})
    return out


def _fx_kept(R):
    out, tok = [], "u-" + _hex("k")
    ring = {"id": "a", "name": "Ring", "kind": "gear", "qty": 1, "veil": tok, "costCp": 0, "equipped": False}
    packs = [[dict(ring, bonus=1, rarity="Rare")], [dict(ring, text={"deep": 1}), {"id": "b", "name": "Rope", "bonus": 1}], [dict(ring, veil=None, bonus=2)],
             [dict(ring, veil=""), {"id": "c", "name": None, "damage": "1d4", "qty": "two"}], [dict(ring, veil=7, magic="ring-of-x")], [dict(ring, veil={"a": 1})], [ring], [{"id": "b", "name": "Rope", "effects": [1]}],
             [dict(ring, effects=[{"type": "ac_bonus"}], note="mine")],
             [dict(ring, kind="armor", strength="Str 15", stealth="Disadvantage", rarity="Rare")], [dict(ring, strength={"a": 1}, stealth=["x"])]]
    for by in ("dm", "player", "solo"):
        for how in ("whole", "changed"):
            for p in packs if by != "solo" else packs[::2]:
                out.append({"by": by, "how": how, "sent": p})
    return out


_FX = {"made.jsonl": _fx_made, "rolls.jsonl": _fx_rolls, "worn.jsonl": _fx_worn, "moves.jsonl": _fx_moves, "hands.jsonl": _fx_hands,
       "shelf.jsonl": _fx_shelf, "routes.jsonl": _fx_routes, "veil.jsonl": _fx_veil, "said.jsonl": _fx_said, "kept.jsonl": _fx_kept}


def _honest_files(R):
    """A whole planted run: this lane's cases, answered by this lane's own truth."""
    files = {}
    for name, fx in _FX.items():
        kind = KINDS[name]
        files[name] = [kind["honest"](row, kind["check"](row, R)) for row in ({"id": "%s%03d" % (name[0], n + 1), **r} for n, r in enumerate(fx(R)))]
    for row in files["routes.jsonl"]:
        if "/api/stream" in row["path"]:
            row["raw"] = 'data: {"kind":"characters","id":"ch2"}\n\n'
    return files


def _fraud(files, R, word):
    """The run as the contract's break switch `word` would write it: same cases, one thing broken."""
    out = dict(files)

    def redo(name, fn):
        if name not in out:
            return
        kind = KINDS[name]
        rows = []
        for row in out[name]:
            try:
                rows.append(fn(row, kind["check"](row, R)))
            except (Ungradable, BadInput) + SLIPS:
                rows.append(row)
        out[name] = rows

    if word == "made":
        def one_property(row, ctx):
            r = dict(row["recipe"], properties=(row["recipe"]["properties"] or [])[:1])
            return dict(made_honest(row, made_check({"recipe": r}, R)), recipe=row["recipe"])
        redo("made.jsonl", one_property)
        redo("worn.jsonl", worn_null)
    elif word == "drawer":
        def stuck(row, ctx):
            recs = [row["before"]] + [s["record"] for s in row["steps"]]
            return dict(row, steps=[dict(s, ok=True, record=recs[i]) for i, s in enumerate(row["steps"])])
        redo("moves.jsonl", stuck)
        redo("hands.jsonl", lambda row, ctx: dict(row, record_after=row["record"]))
        redo("shelf.jsonl", lambda row, ctx: dict(row, bought=[{k: v for k, v in b.items() if k != "text"} for b in row["bought"]]))
        redo("routes.jsonl", lambda row, ctx: row if ctx["dm"] else dict(row, raw=json.dumps(row["secrets"])))
    elif word == "veil":
        redo("veil.jsonl", lambda row, ctx: dict(hand_null(row, ctx), codes=row["codes"]) if ctx["want"]["ok"] else row)
        redo("said.jsonl", lambda row, ctx: dict(row, after=[{"hero": h, "said": 0, "event": None} for h in row["heroes"]]))
        redo("kept.jsonl", kept_null)
    return out


def _folder(files, broken=None, rows=None):
    return {"files": {name: {"found": True, "rows": files[name], "lines": len(files[name])} for name in FILES},
            "cmanifest": {"contract": LANE, "version": "3.11.0", "break": broken, "rows": rows or {name: len(files[name]) for name in FILES}}}


def _run(files, breaks, mode="dev", broken=None, clean=True, stand_in=False, exit_code=0, rows=None, break_env=None):
    run = _folder(files, broken, rows)
    run.update(dir="selftest", breaks={w: (_folder(f, w) if f is not None else None) for w, f in breaks.items()},
               manifest={"run_id": "selftest", "mode": mode, "tree_clean_after": clean,
                         "collect": {"stand_in": stand_in, "command": list(COLLECT), "exit": exit_code, "break_env": break_env}})
    return run


def _prereg_problems():
    """The prereg and this file must say the same numbers, or one of them is not what was registered."""
    try:
        with open(os.path.join(GYM, "prereg", LANE + ".json"), encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as e:
        return ["the prereg cannot be read (%s)" % type(e).__name__]
    least, problems = {k: doc["min_n"][k] for k in ("units", "per_file", "coverage")}, []
    for a in doc["amendments"]:  # what was registered stays as written; a dated amendment raises a number or adds a line
        up = a.get("min_n_raised", {})
        for k, new in (("per_file", up.get("per_file", {})), ("coverage", dict(up.get("coverage", {}), **a.get("coverage_added", {})))):
            problems += ["prereg: amendment %s lowers %s" % (a["id"], n) for n, v in new.items() if v < least[k].get(n, 0)]
            least[k] = dict(least[k], **new)
        least["units"] = up.get("units", least["units"])
    version = ([a["grader_version"] for a in doc["amendments"] if "grader_version" in a] or [""])[-1].split(" ")[0]
    return problems + ["prereg: %s is not the lane's" % what for what, a, b in (
        ("min_n.per_file", least["per_file"], MIN_UNITS), ("min_n.units", least["units"], sum(MIN_UNITS.values())),
        ("min_n.coverage", least["coverage"], COVERAGE), ("the last amendment's grader_version", version, GRADER_VERSION), ("rules_pins", doc["rules_pins"], RULES_PINS),
        ("a bar's threshold", {b["threshold"] for b in doc["bars"] if "threshold" in b}, {BAR})) if a != b]


def _by_hand(R):
    """Answers worked out on paper from the contract and the SRD, against this file's own truth."""
    hero = {"level": 5, "scores": {"str": 14, "dex": 16, "con": 13, "int": 8, "wis": 12, "cha": 10}}

    def worn(armor, *things):
        return worn_check({"hero": hero, "armor": armor, "made": [{"recipe": r, "equipped": e, "attuned": a} for r, e, a in things]}, R)["want"]

    ring, axe = _rc("ring", "ward-1", "steady-2"), _rc("rapier", "edge-2", "quick")
    shirt = worn("chain-shirt", (_rc("shield", "boss-2"), True, False), (ring, True, True))
    bare = worn(None, (axe, True, False), (ring, True, False))
    belt = worn(None, (axe, True, True), (_rc("belt", "might-21", "proof:cold"), True, True))
    blade = _rec(R, "hand", axe)
    asks = lambda base: {k: v for k, v in make_item(_rc(base, "glow"), R).items() if k in ARMOR_ASKS}  # noqa: E731
    mail, own = make_item(_rc("plate-armor", "glow"), R), {"id": "mk-" + _hex(1), "word": "Low Bell"}
    pairs = [
        ("AC 13 + 2 + shield 2 + 2 + ring 1", shirt["ac"], 20), ("saves: Str 2+3+2, Wis 1+2", (shirt["saves"]["str"], shirt["saves"]["wis"]), (7, 3)),
        ("bare AC 10 + 3", bare["ac"], 13), ("a rapier not attuned: Dex 3 + 3", bare["attack"], {"to_hit": 6, "damage_bonus": 3}),
        ("the same attuned, Strength 21: 5 + 3 + 2", belt["attack"], {"to_hit": 10, "damage_bonus": 7}), ("cold", belt["resistances"], ["cold"]),
        ("Steady, Watchful: 2 + 8 points", make_item(ring, R)["rarity"], "Very Rare"), ("4 + 2 points, 25 GP", make_item(axe, R)["costCp"], 402500),
        ("a name of two", make_item(axe, R)["name"], "Starhoned Rapier of the First Word"),
        ("codes", recipe_codes(_rc("club", "ward-1", "proof", "nope", name="rope", quirk="  "), R), ["many", "unknown", "fit", "type", "quirk", "taken"]),
        ("a veiled rapier", veiled_entry(blade["thing"], {"name": " A  blade "}, "u-0", R), {
            "name": "A blade", "kind": "weapon", "category": "Martial Melee Weapons", "weight": "2 lb.", "damage": "1d8 Piercing", "properties": "Finesse",
            "mastery": "Vex", "base": "Rapier", "costCp": 2500, "veil": "u-0", "id": NEW_ID, "qty": 1, "equipped": False}),
        ("tells", (cover_codes(blade["thing"], {"name": "Starhoned rapier of the first word!"}), cover_codes(blade["thing"], {"name": "Rapier"})), (["tells"], [])),
        ("made Plate Armor", asks("plate-armor"), {"strength": "Str 15", "stealth": "Disadvantage"}), ("made Padded Armor", asks("padded-armor"), {"stealth": "Disadvantage"}),
        ("made Chain Shirt, Shield, Maul, Ring", [asks(b) for b in ("chain-shirt", "shield", "maul", "ring")], [{}] * 4),
        ("a veiled Plate Armor", sorted(veiled_entry(mail, {"name": "Mail"}, "u-0", R)), sorted(("name", "kind", "category", "weight", "ac", "strength", "stealth", "base", "costCp", "veil", "id", "qty", "equipped"))),
        ("veiled: Mithral Plate, Padded, Shield, Maul", [{k: v for k, v in veiled_entry(t, {"name": "It"}, "u-0", R).items() if k in ARMOR_ASKS} for t in (
            _MITHRAL, {"base": "Padded Armor", "strength": "Str 9"}, {"base": "Shield"}, {"base": "Maul", "stealth": "Disadvantage"})],
         [{"strength": "Str 15", "stealth": "Disadvantage"}, {"stealth": "Disadvantage"}, {}, {}]),
        ("a shelf's keys", [bool(key_tells(k, blade)) for k in ("1-thing", "a1b2c3d4-thing", "rapier-thing", "starhone-thing", blade["id"][3:9] + "-thing", "a1b2c3d4e-thing",
                                                              "A1-thing", "-thing", "ab-thing2", "ab-thing\n", blade["id"], 7)], [False] * 2 + [True] * 10),
        ("a day", [is_day(d) for d in ("2026-02-28", "2026-02-30", "2026-2-3", "20260203", 5, None)], [True] + [False] * 5),
        ("a name that is a number", recipe_codes(_rc("ring", "glow", name=0), R), ["name"]),
        ("a quirk with a null id and no words", recipe_codes(dict(_rc("ring", "glow"), quirk={"id": None}), R), ["quirk"]),
        ("words in the request", asked_words(own.values(), "/api/x/" + own["id"].upper() + "?q=low%20bell", None), set(own.values())),
        ("words not in the request", asked_words(own.values(), "/api/x", "{}"), set()),
        ("seeds: seven of eight", {k: len(v) for k, v in rolls_prepare([{"asked": {"seed": n, "fits": None, "rarity": None}, "recipe": _rc("ring", "glow", quirk=q)}
                                                                      for n, q in enumerate(list(QUIRKS)[:7] + ["hums"], 1)]).items()}, {n: n - 1 for n in range(1, 9)}),
        ("known and held", [move(_rec(R, "kn", axe, state=s), dict(op=o, **h), R)[0] for s in ("known", "given") for o in ("back", "throw")
                            for h in ({}, {"held": 1}, {"held": 0}, {"held": False}, {"held": None})], (["held", "held", "ok", "held", "held"] * 2) + ["ok"] * 10),
        ("bought for less, for the same, for more, of no price", [bought_entry(t, 100, "x").get("listCp", "none") for t in ({"costCp": 101}, {"costCp": 100}, {"costCp": 99}, {})],
         [101, "none", "none", "none"]),
        ("kept", keep_entry({"id": 1, "veil": "u", "text": ["x"], "bonus": 1, "qty": None}), {"id": 1, "veil": "u", "qty": None}),
    ]
    return ["%s: %r and not %r" % (what, got, want) for what, got, want in pairs if got != want]


def selftest():
    """Every verdict word this lane can say, each control, each veto and each aimed check, reached by a planted run."""
    global grade_file
    real, memo = grade_file, {}

    def once(name, rows, R):
        """The planted runs share most of their files: a list already graded by this judge is not graded again."""
        at = (name, id(rows), len(rows), id(KINDS[name]["judge"]), id(KINDS[name]["check"]))
        if at not in memo:
            memo[at] = (rows, real(name, rows, R), dict(KINDS[name]))  # the list and the judge are kept, so an id stays its own
        return memo[at][1]

    grade_file = once
    try:
        return _selftest()
    finally:
        grade_file = real


def _selftest():
    R, problems = load_rules()
    problems += _prereg_problems()
    if problems:
        for p in problems:
            print("  FAIL %s selftest: %s" % (LANE, p))
        return 1
    good = _honest_files(R)
    breaks = {w: _fraud(good, R, w) for w in BREAKS}

    def brk(files):  # the three broken runs of a planted one: only the files that are not the honest run's are made anew
        mine = {n: files[n] for n in FILES if files[n] is not good[n]}
        return {w: dict(breaks[w], **_fraud(mine, R, w)) for w in BREAKS}
    bad = ran = 0

    def case(want, run, what, reqs=None, says=None, rules=R, rules_problems=()):
        nonlocal bad, ran
        got = evaluate(run, rules, rules_problems)
        failing = sorted(r for r in REQUIREMENTS if got["requirements"][r]["wrong"])
        ok = got["verdict"] == want and (want != "VOID" or got["n"] == 0) and (reqs is None or failing == sorted(reqs)) and (says is None or says in got["why"])
        bad, ran = bad + (not ok), ran + 1
        print("  %s %s selftest: want %-9s got %-9s %s" % ("ok  " if ok else "FAIL", LANE, want, got["verdict"], what))
        if not ok:
            print("       why: %s | failing: %s" % (got["why"][:900], failing))
        return got

    def swap(name, fn):
        return dict(good, **{name: fn(copy.deepcopy(good[name]))})

    def planted(want, files, what, **kw):
        return case(want, _run(files, brk(files)), what, **kw)

    passed = case("PASS", _run(good, breaks, mode="counted"), "the honest run, with three breaks that fail", reqs=[])
    if passed["verdict"] != "PASS":
        return 1
    for word, req in BREAKS.items():
        case("FAIL", _run(breaks[word], breaks), "two of three: the %s break as the run itself" % word, reqs=[req, "FORGE-03"] if word == "drawer" else [req])
    # Since Amendment 1 the contract leaves no form open that this lane knows of: a form nobody thought of is planted.
    sound = KINDS["worn.jsonl"]["check"]

    def open_form(row, R):
        if row["id"] == "open":
            raise Ungradable("a form nobody thought of")
        return sound(row, R)
    KINDS["worn.jsonl"]["check"] = open_form
    try:
        planted("MARGINAL", swap("worn.jsonl", lambda rows: rows + [dict(rows[0], id="open", hero=dict(rows[0]["hero"], level=19))]),
                "every graded unit right, one unit the contract does not let the lane grade", reqs=[])
    finally:
        KINDS["worn.jsonl"]["check"] = sound

    # too few
    planted("STARVED", swap("worn.jsonl", lambda rows: rows[:20]), "the command wrote 20 worn lines against a least of 36")
    planted("MEASURING", swap("hands.jsonl", lambda rows: rows[:4] * 7), "padding: 28 hands lines are 4 units", says="hands.jsonl: 4 of 22")
    planted("MEASURING", swap("made.jsonl", lambda rows: [r for r in rows if "might-23" not in json.dumps(r["recipe"])]), "coverage: a property is in no sound recipe",
            says="properties in a sound recipe (of 27): 26 of 27")
    def no_sale(row):
        row = dict(row, steps=[s for s in row["steps"] if s["op"]["op"] != "sell"])
        return moves_honest(row, moves_check(row, R))
    planted("MEASURING", swap("moves.jsonl", lambda rows: [no_sale(r) for r in rows]), "coverage: no unknown op", says="refusals in two lines (of 10): 9 of 10")
    planted("MEASURING", swap("routes.jsonl", lambda rows: [dict(r, status=500, raw="oops") if r["reader"] != "dm" and not r["names"] and "/api/drawer" not in r["path"]
                                                            and r["method"] == "GET" else r for r in rows]), "a server that answers a player nothing but errors leaks nothing", says="on the stream")
    planted("MEASURING", swap("routes.jsonl", lambda rows: [r for r in rows if not (r["reader"] == "other" and "/api/health" in r["path"])]),
            "coverage: one path one reader never asks", says="(of 67): 66 of 67")
    planted("STARVED", swap("rolls.jsonl", lambda rows: [r for r in rows if not listed_seed(r["asked"])]), "none of the listed seeds")
    planted("MEASURING", swap("rolls.jsonl", lambda rows: [r for r in rows if r["asked"]["seed"] != 12 or not listed_seed(r["asked"])] + [
        rolls_honest(r, rolls_check(r, R)) for r in ({"id": "more%d" % n, "asked": {"seed": 100 + n, "fits": None, "rarity": None}} for n in range(9))]),
        "coverage: one listed seed is not asked, whatever others are", says="the listed seeds (of 12): 11 of 12")
    no_common = lambda r: any(p["record"]["thing"].get("rarity") == "Common" for p in r["puts"])  # noqa: E731
    planted("MEASURING", swap("shelf.jsonl", lambda rows: [r for r in rows if not no_common(r)] + [
        shelf_honest(x, shelf_check(x, R)) for x in (dict(r, id=r["id"] + "x", stocked=[]) for r in rows if not no_common(r) and r["stocked"])]), "coverage: no made thing of rarity Common in a shop", says="rarity Common in the opened shop: 0 of 3")
    plain_mail = lambda r: r["item"] and "stealth" in r["item"]  # noqa: E731
    planted("MEASURING", swap("made.jsonl", lambda rows: [made_honest(x, made_check(x, R)) for x in (
        dict(r, recipe=dict(r["recipe"], base="breastplate")) if plain_mail(r) else r for r in rows)]), "coverage: no armour that hinders Stealth", says="Disadvantage on Stealth: 0 of 4")
    f = swap("said.jsonl", lambda rows: [r for r in rows if not any(a["event"] for a in r["after"])])
    f["said.jsonl"] += [dict(said_honest(r, said_check(r, R)), id="n%d" % n) for n, r in enumerate(
        {"record": _rec(R, "n%d" % i, _rc("ring", "glow")), "heroes": [_hero(1)], "campaign": None} for i in range(40))]
    case("VOID", _run(f, brk(f)), "nobody holds anything in any line: the veil break cannot be seen", says="said.jsonl is still judged right")

    # what the app answers never stops a run
    planted("FAIL", swap("made.jsonl", lambda rows: [dict(r, app_error="makeItem threw") for r in rows]), "app_error on lines that read right: wrong whatever else they hold", reqs=["FORGE-01"])
    planted("FAIL", swap("made.jsonl", lambda rows: [dict(r, app_error="threw", problems=None, item=None) for r in rows]), "app_error with null answers", reqs=["FORGE-01"])
    planted("FAIL", swap("kept.jsonl", lambda rows: [dict(rows[0], id="dup", status=500)] + rows), "a line seen twice is right only when both copies are", reqs=["FORGE-03"])
    planted("FAIL", swap("rolls.jsonl", lambda rows: [None] + rows), "a line that is not JSON", reqs=["FORGE-01"])

    # the controls
    for word in BREAKS:
        case("VOID", _run(good, dict(breaks, **{word: good})), "control: the %s break does not fail" % word, says="cannot see that break")
        case("VOID", _run(good, dict(breaks, **{word: None})), "control: no broken run for %s" % word, says="control: no run")
        for name in BREAK_FILES[word]:
            case("VOID", _run(good, dict(breaks, **{word: dict(breaks[word], **{name: good[name]})})), "control: the %s break leaves %s right" % (word, name), says=name)
    case("VOID", _run(good, dict(breaks, veil=dict(breaks["veil"], **{"said.jsonl": breaks["veil"]["said.jsonl"][:-1]}))), "control: a break that wrote other cases", says="same cases")
    case("VOID", _run(good, breaks, mode="counted", broken="made"), "a counted run that is a broken one")
    case("VOID", _run(good, breaks, mode="counted", break_env="veil"), "a counted run with G4_BREAK set")
    case("VOID", _run(good, breaks, mode="counted", stand_in=True), "a counted run on a stand-in")
    case("VOID", _run(good, breaks, mode="counted", clean=False), "the run changed the checkout")
    case("VOID", _run(good, breaks, exit_code=1), "the collect command failed")
    missing = _run(good, breaks)
    missing["files"]["kept.jsonl"] = {"found": False, "rows": [], "lines": 0}
    case("VOID", missing, "no kept.jsonl")
    nomanifest = _run(good, breaks)
    nomanifest["cmanifest"] = None
    case("VOID", nomanifest, "the command left no manifest")
    case("VOID", _run(good, breaks, rows=dict.fromkeys(FILES, 1)), "the manifest's row counts are not the files'")
    case("VOID", _run(good, breaks), "the rules data is not the pinned text", rules=None, rules_problems=["rules data: changed"])
    for name, blind in (("routes.jsonl", lambda row, ctx: []), ("veil.jsonl", lambda row, ctx: ["always wrong"])):
        real = KINDS[name]["judge"]
        KINDS[name]["judge"] = blind
        try:
            case("VOID", _run(good, breaks), "self-check: a judge of %s that gives one answer to all" % name, says="answer was judged")
        finally:
            KINDS[name]["judge"] = real

    # The aimed checks: one line changed in a known way; the unit must be judged wrong, and only its requirement fail.
    def one(name, pick, change, what, req=None, recase=False, want="FAIL", says=None):
        """pick: the first line this holds for. change: the changed line."""
        def fn(rows):
            at = next(i for i, r in enumerate(rows) if pick(r))
            rows[at] = change(copy.deepcopy(rows[at]))
            return rows
        files = swap(name, fn)
        return case(want, _run(files, brk(files) if recase else breaks), "aimed: %s: %s" % (name, what), reqs=[req or REQ_OF[name]], says=says)

    def put(path, value):
        """Set (or with DROP, take away) one field deep in a line."""
        def fn(row):
            at = row
            for p in path[:-1]:
                at = at[p]
            if value is DROP:
                del at[path[-1]]
            else:
                at[path[-1]] = value(at[path[-1]]) if callable(value) else value
            return row
        return fn

    DROP = object()
    two = lambda r: r["item"] and len(r["recipe"]["properties"]) == 2  # noqa: E731
    effects = lambda r: r["item"] and "effects" in r["item"]  # noqa: E731
    one("made.jsonl", two, put(["item", "costCp"], lambda v: v + 5000), "a price off by 50 GP")
    one("made.jsonl", lambda r: r["item"] and r["item"]["base"] == "Longsword", put(["item", "costCp"], lambda v: v - 1500), "the base's own price is left out")
    one("made.jsonl", two, put(["item", "rarity"], "Common"), "a rarity that is not the points'")
    one("made.jsonl", effects, put(["item", "effects"], DROP), "the rules are lost")
    one("made.jsonl", effects, put(["item", "attunement"], 1), "attunement is 1 and not true")
    one("made.jsonl", lambda r: r["item"] and "bonus" not in r["item"], put(["item", "bonus"], None), "a bonus of null where it is absent by the contract")
    one("made.jsonl", lambda r: len(r["problems"]) > 1, put(["problems"], lambda v: v[::-1]), "the codes in another order")
    one("made.jsonl", lambda r: r["item"], put(["item", "text"], lambda v: v.replace("_Quirk._", "Quirk.")), "the quirk's word is not as written")
    one("rolls.jsonl", lambda r: r["asked"]["rarity"] == "Rare", put(["recipe", "properties"], [{"id": "glow"}]), "a rolled recipe that is not what is asked, and not the one asked again")

    def reroll(**change):
        return lambda r: dict(r, recipe=dict(r["recipe"], **change), again=dict(r["recipe"], **change))

    ask = lambda f, x: lambda r: (r["asked"]["fits"], r["asked"]["rarity"]) == (f, x)  # noqa: E731
    one("rolls.jsonl", ask("worn", "Rare"), reroll(properties=[{"id": "glow"}]), "a Common roll where Rare is asked")
    one("rolls.jsonl", ask("shield", "Common"), reroll(base="club"), "a club where a shield is asked")
    one("rolls.jsonl", ask("worn", None), reroll(name="Bob"), "a rolled name")
    one("rolls.jsonl", ask("worn", None), reroll(quirk={"words": "Hm."}), "a rolled quirk in words")
    one("rolls.jsonl", ask("weapon", "Rare"), lambda r: dict(r, recipe=None, again=None), "no roll where there is one")
    one("rolls.jsonl", ask("weapon", "Legendary"), lambda r: dict(r, recipe=_rc("club", "edge-3", "quick"), again=_rc("club", "edge-3", "quick")), "a roll where there is none")
    one("made.jsonl", plain_mail, put(["item", "stealth"], DROP), "made Plate Armor no longer hinders Stealth")
    one("made.jsonl", lambda r: r["item"] and "strength" in r["item"], put(["item", "strength"], DROP), "made Plate Armor no longer asks Strength 15")
    one("made.jsonl", lambda r: r["item"] and r["item"]["base"] == "Shield", put(["item", "strength"], "--"), "a dash where the field is absent by the contract")
    one("made.jsonl", lambda r: r["recipe"].get("name") == 7, lambda r: dict(r, problems=[], item=make_item(_rc("ring", "glow"), R)), "a name that is a number is let through")

    def seeds(differ_, **stray):
        """The listed seeds give only so many recipes; stray: fields put on the first property to feign a difference."""
        def fn(rows):
            for r in rows:
                if listed_seed(r["asked"]):
                    n = r["asked"]["seed"]
                    recipe = _rc("ring", "glow", quirk=list(QUIRKS)[min(n, differ_)])
                    recipe["properties"][0].update({k: v[n % 10] for k, v in stray.items()})
                    r.update(recipe=recipe, again=copy.deepcopy(recipe))
            return rows
        return swap("rolls.jsonl", fn)
    case("PASS", _run(seeds(8), breaks), "8 different recipes for the 12 listed seeds", reqs=[])
    case("FAIL", _run(seeds(7), breaks), "aimed: rolls.jsonl: 7 different recipes: the five that repeat are wrong", reqs=["FORGE-01"], says="FORGE-01 5 of")
    case("FAIL", _run(seeds(1), breaks), "aimed: rolls.jsonl: one recipe for every seed", reqs=["FORGE-01"], says="FORGE-01 11 of")
    case("FAIL", _run(seeds(1, type=TYPES), breaks), "aimed: rolls.jsonl: one recipe, with a type that means nothing", reqs=["FORGE-01"], says="FORGE-01 11 of")
    case("PASS", _run(swap("rolls.jsonl", lambda rows: rows + [dict(r, id="again") for r in rows if listed_seed(r["asked"])]), breaks), "each listed line twice is no repeat", reqs=[])
    pair = lambda *recipes: lambda r: dict(r, made=[{"recipe": x, "equipped": True, "attuned": a} for x, a in recipes])  # noqa: E731
    one("worn.jsonl", lambda r: True, pair((_rc("shield", "boss-1"), False), (_rc("shield", "boss-2"), False)), "two shields at once: a broken promise", recase=True)
    one("worn.jsonl", lambda r: True, pair(*[(_rc("ring", p), True) for p in ("ward-1", "steady-1", "might-19", "climb")]), "attuned to four things: a broken promise", recase=True)
    one("worn.jsonl", lambda r: any(m["equipped"] and not m["attuned"] and "ward-1" in json.dumps(m) for m in r["made"]), put(["derived", "ac"], lambda v: v + 1), "a ring that is not attuned counts")
    one("worn.jsonl", lambda r: r["hero"]["scores"]["str"] == 24, put(["derived", "scores", "str"], 19), "a belt lowers a Strength of 24")
    one("worn.jsonl", lambda r: "edge-1" in json.dumps(r["made"]) and "quick" in json.dumps(r["made"]) and not r["made"][0]["attuned"], put(["derived", "attack", "to_hit"], lambda v: v + 1),
        "an unattuned weapon keeps its bonus")
    one("worn.jsonl", lambda r: "longbow" in json.dumps(r["made"]), put(["derived", "attack", "damage_bonus"], lambda v: v - 3), "the bonus is not in the damage")
    one("worn.jsonl", lambda r: r["derived"]["resistances"], put(["derived", "resistances"], lambda v: v * 2), "one resistance twice")
    one("worn.jsonl", lambda r: r["derived"]["speeds"]["climb"], put(["derived", "speeds", "climb"], "equal"), "a climb speed that is a word")
    one("worn.jsonl", lambda r: r["armor"] == "chain-shirt", lambda r: dict(r, armor="shield"), "a shield given as body armour: a broken promise", recase=True)
    stepped = lambda why: lambda r: any(s["why"] == why for s in r["steps"])  # noqa: E731

    def step(which, **change):
        def fn(r):
            s = next(s for s in r["steps"] if s["why"] == which)
            s.update({k: v(s) if callable(v) else v for k, v in change.items()})
            return r
        return fn

    one("moves.jsonl", stepped("held"), step("held", ok=True, why="ok", record=None), "a veiled thing whose holders nobody counted is thrown away")
    one("moves.jsonl", stepped("cover"), step("cover", why="token"), "another reason than the first that fails")
    one("moves.jsonl", lambda r: r["steps"][0]["op"]["op"] == "veil" and r["steps"][0]["ok"], lambda r: put(["steps", 0, "record", "thing", "name"], "Dull thing")(r), "the cover is written over the truth")
    one("moves.jsonl", lambda r: r["steps"][0]["op"].get("day") == "soon", lambda r: put(["steps", 0, "record", "day"], "soon")(r), "a day that is no number is kept")
    one("moves.jsonl", lambda r: r["steps"][-1]["op"]["op"] == "back" and r["steps"][-1]["ok"], lambda r: put(["steps", -1, "record", "to"], "h1")(r), "a thing taken back still names the hero")
    def at_known(kind, held):
        """The first step `kind` on a known record, with `held` as said (absent: MISSING)."""
        def find(r):
            was = [r["before"]] + [s["record"] for s in r["steps"]]
            return next((i for i, s in enumerate(r["steps"]) if was[i] and was[i]["state"] == "known" and s["op"]["op"] == kind and s["op"].get("held", DROP) == held), None)
        return (lambda r: find(r) is not None), lambda **new: lambda r: dict(r, steps=[dict(s, **new) if i == find(r) else s for i, s in enumerate(r["steps"])])
    for kind, held, new, what in (("back", DROP, dict(ok=True, why="ok"), "a known thing is taken back and nobody looked who holds it"),
                                  ("throw", 1, dict(ok=True, why="ok", record=None), "a known thing is thrown away while one still holds the token"),
                                  ("throw", 0, dict(ok=False, why="held"), "a known thing nobody holds may not be thrown away")):
        pick, change = at_known(kind, held)
        one("moves.jsonl", pick, change(**new), what)
    chest = lambda r: r["steps"][0]["op"].get("to") == CHEST  # noqa: E731
    one("moves.jsonl", chest, put(["steps", 0, "why"], "hero"), "the party chest is not taken for one to give to")

    def fewer(keep):
        return swap("moves.jsonl", lambda rows: [moves_honest(x, moves_check(x, R)) for x in (dict(r, steps=[s for s in r["steps"] if keep(s["op"])]) for r in rows) if x["steps"]])
    planted("MEASURING", fewer(lambda o: not (o["op"] == "throw" and o.get("held") == 1)), "coverage: no known thing is thrown away while it is held", says="held given and left out, by each (of 4): 3 of 4")
    planted("MEASURING", fewer(lambda o: not (o["op"] == "throw" and o.get("held") == 0)), "coverage: no known thing is thrown away", says="moves: the same, by each (of 2): 1 of 2")
    planted("MEASURING", swap("moves.jsonl", lambda rows: [r for r in rows if not chest(r)] + [
        moves_honest(x, moves_check(x, R)) for x in (dict(r, steps=[dict(s, op=dict(s["op"], to="h9") if "to" in s["op"] else s["op"]) for s in r["steps"]]) for r in rows if chest(r))]),
            "coverage: nothing goes to the party chest", says="handed to the party chest: 0 of 1")
    one("moves.jsonl", lambda r: r["before"]["made"] is None, put(["before", "thing", "text"], ""), "a thing with a text of nothing: a broken promise", recase=True, says="a text of nothing")
    one("moves.jsonl", lambda r: True, put(["before", "id"], "mk-watchful-ring"), "a record's id made of a name", recase=True)
    done = lambda r: r["entry"]  # noqa: E731
    one("hands.jsonl", done, put(["entry", "bonus"], 9), "an entry with a bonus the thing does not have")
    one("hands.jsonl", done, lambda r: put(["hero_after", "inventory", -1, "id"], "p1")(put(["entry", "id"], "p1")(r)), "an id the pack already has")
    one("hands.jsonl", done, put(["record_after", "state"], "waiting"), "the thing is still in the drawer to be given again")
    one("hands.jsonl", done, put(["event", "payload", "items"], ["something"]), "the Story names another thing")
    one("hands.jsonl", lambda r: r["campaign"] is None and done(r), put(["event", "payload", "day"], 1), "a day where there is no campaign")
    one("hands.jsonl", lambda r: r["hero"] is None and r["record"]["state"] == "given", put(["why"], "state"), "`state` asked before `hero`")
    one("shelf.jsonl", lambda r: r["reserved"], lambda r: dict(r, stranger=[o["key"] for o in r["opened"]]), "a stranger is sent what is kept for friends")
    one("shelf.jsonl", lambda r: r["removed"], put(["drawn"], lambda v: v + v[:1]), "a thing taken off is said to be in the shop")
    one("shelf.jsonl", lambda r: len(r["puts"]) == 3, put(["puts", 2, "accepted"], True), "a put to refuse is accepted")
    one("shelf.jsonl", lambda r: r["bought"], put(["bought", 0, "costCp"], lambda v: v + 1), "the buyer's thing has another price")
    cheap = lambda r: next((i for i, b in enumerate(r["bought"]) if "listCp" in b), None)  # noqa: E731
    dear = lambda r: next((i for i, b in enumerate(r["bought"]) if "listCp" not in b), None)  # noqa: E731
    exact = lambda r: 0 not in r["removed"] and r["puts"][0]["priceCp"] == r["puts"][0]["record"]["thing"]["costCp"]  # noqa: E731
    one("shelf.jsonl", lambda r: cheap(r) is not None, lambda r: put(["bought", cheap(r), "listCp"], DROP)(r), "a thing bought for less forgets the book's price")
    one("shelf.jsonl", lambda r: cheap(r) is not None, lambda r: put(["bought", cheap(r), "listCp"], r["bought"][cheap(r)]["costCp"])(r), "the book's price is said to be what was paid")
    one("shelf.jsonl", lambda r: dear(r) is not None, lambda r: put(["bought", dear(r), "listCp"], None)(r), "a `listCp` of null where there is none by the contract")
    one("shelf.jsonl", exact, lambda r: put(["bought", 0, "listCp"], r["bought"][0]["costCp"])(r), "a `listCp` on a thing bought for just its price")
    one("shelf.jsonl", lambda r: True, put(["puts", 1, "record", "thing", "listCp"], 9), "a thing with a `listCp` of its own: a broken promise", recase=True, says="of its own")
    one("shelf.jsonl", lambda r: r["stocked"], put(["stocked", 0, "qty"], 0), "a stocked row with nothing left: a broken promise", recase=True, says="a count or a price of 0")
    one("shelf.jsonl", lambda r: r["stocked"], put(["stocked", 0, "priceCp"], 0), "a stocked row that costs nothing: a broken promise", recase=True, says="a count or a price of 0")
    planted("MEASURING", swap("shelf.jsonl", lambda rows: [shelf_honest(x, shelf_check(x, R)) for x in (
        dict(r, puts=[dict(p, priceCp=p["priceCp"] + (p["priceCp"] == p["record"]["thing"].get("costCp"))) for p in r["puts"]]) for r in rows)]),
            "coverage: nothing is bought for just its price", says="bought for just its price: 0 of 1")
    of_put = lambda r: r["puts"][0]["record"]["thing"]  # noqa: E731
    stays = lambda r: 0 not in r["removed"]  # noqa: E731
    one("shelf.jsonl", lambda r: stays(r) and of_put(r)["kind"] == "weapon", put(["later", 0], 1), "a made weapon is on the shelf again a year later")
    one("shelf.jsonl", lambda r: stays(r) and of_put(r)["rarity"] == "Common", put(["later", 0], None), "how many are left of a made thing is not said")
    one("shelf.jsonl", lambda r: r["drawn"], put(["later"], []), "`later` leaves the drawn rows out")
    book = lambda r: [i for i, d in enumerate(r["drawn"]) if any(p["record"]["id"] == d["recordId"] and not p["record"]["made"] for p in r["puts"])]  # noqa: E731
    case("PASS", _run(swap("shelf.jsonl", lambda rows: [dict(r, later=[7 if i in book(r) else v for i, v in enumerate(r["later"])]) for r in rows]), breaks),
         "what comes back of a thing not made here is not graded", reqs=[])
    one("shelf.jsonl", lambda r: r["drawn"], put(["extra"], ["drawn"]), "the opened shop tells which rows came from the drawer")
    at = lambda r, hero, was=None, off=False: next(i for i, c in enumerate(r["counter"]) if c["hero"] == hero and was in (None, c["ok"])  # noqa: E731
                                                  and off == (c["key"] not in [o["key"] for o in r["opened"]]))
    say = lambda hero, ok, **kw: lambda r: put(["counter", at(r, hero, **kw), "ok"], ok)(r)  # noqa: E731
    one("shelf.jsonl", lambda r: r["reserved"], say("own", True, was=False), "the server sells what is kept for friends")
    one("shelf.jsonl", lambda r: r["drawn"], say("own", False, was=True), "the server will not sell a thing out of the drawer")
    one("shelf.jsonl", lambda r: r["drawn"], say("other", True), "a player buys in another's name")
    one("shelf.jsonl", lambda r: r["removed"], say("own", True, off=True), "the server sells a row that was taken off")
    one("shelf.jsonl", lambda r: r["removed"], put(["counter"], lambda v: v[:-1]), "the counter is not asked for the row that was taken off")
    one("shelf.jsonl", lambda r: r["removed"] and r["drawn"], lambda r: put(["counter", -1, "key"], r["drawn"][0]["key"])(r), "a row taken off has the key of one that stays")
    one("shelf.jsonl", lambda r: r["removed"], put(["counter", -1, "key"], "k77"), "a row taken off had a key in another form")
    one("shelf.jsonl", lambda r: r["drawn"], put(["counter"], DROP), "a line without `counter`")

    def rekey(make):
        """The first row out of the drawer has another key, everywhere alike."""
        def fn(r):
            old, new = r["drawn"][0]["key"], make(r)
            for c in r["opened"] + r["drawn"] + r["counter"]:
                c["key"] = new if c["key"] == old else c["key"]
            return dict(r, stranger=[new if k == old else k for k in r["stranger"]])
        return fn
    mine = lambda r: r["drawn"] and stays(r)  # noqa: E731
    one("shelf.jsonl", mine, rekey(lambda r: r["drawn"][0]["recordId"]), "a row's key is the record's id")
    one("shelf.jsonl", mine, rekey(lambda r: r["drawn"][0]["recordId"][3:11] + "-thing"), "a row's key holds the start of the record's id")
    one("shelf.jsonl", mine, rekey(lambda r: slug(of_put(r)["name"])[:8].strip("-") + "-thing"), "a row's key holds the start of the thing's name")
    one("shelf.jsonl", mine, rekey(lambda r: "made-1"), "a row's key says made")
    case("PASS", _run(swap("shelf.jsonl", lambda rows: [rekey(lambda r: "q7x2m9ab-thing")(r) if r["drawn"] else r for r in rows]), breaks), "keys drawn at random", reqs=[])
    one("shelf.jsonl", lambda r: r["opened"], put(["opened", 0, "veil"], None), "an opened row with the field `veil`")
    one("shelf.jsonl", lambda r: any(p["record"]["state"] == "veiled" for p in r["puts"]), put(["puts", 2, "accepted"], True), "a veiled thing is put on a shelf")
    one("shelf.jsonl", lambda r: any("magic" in b for b in r["bought"]), lambda r: put(["bought", -1, "magic"], DROP)(r), "a book's thing loses the book's name for it")
    one("shelf.jsonl", lambda r: r["bought"] and r["bought"][-1]["name"] == _CHARM["name"], put(["bought", -1, "effects"], DROP), "a DM's own thing loses its rules")
    one("shelf.jsonl", lambda r: r["bought"] and r["bought"][-1]["name"] == _CHARM["name"], put(["bought", -1, "custom"], True), "a DM's own thing is sold with `custom`")
    one("shelf.jsonl", lambda r: "magic" in r["puts"][1]["record"]["thing"], put(["opened", -1, "words"], ""), "words of nothing where the thing has none")
    one("shelf.jsonl", lambda r: len(r["puts"]) == 2 and "magic" in r["puts"][1]["record"]["thing"], put(["puts", 1, "record", "thing", "bonus"], DROP), "a book's blade without `bonus`: a broken promise", recase=True)
    one("shelf.jsonl", lambda r: r["puts"][1]["record"]["thing"]["name"] == _CHARM["name"], put(["puts", 1, "record", "thing", "custom"], True), "a case with `custom`: a broken promise", recase=True)
    ask_ = lambda reader, path, m="GET": lambda r: r["reader"] == reader and r["path"].startswith(path) and r["method"] == m  # noqa: E731
    leak = lambda text: lambda r: dict(r, raw=r["raw"] + text)  # noqa: E731
    one("routes.jsonl", ask_("other", "/api/health"), leak("... watchFUL ring ..."), "a secret in another letter case")
    one("routes.jsonl", ask_("other", "/api/table"), leak('{"n":"Watchful\\u0020Ring"}'), "a secret behind a JSON escape")
    one("routes.jsonl", ask_("player", "/api/changes"), leak('{"kind": "drawer", "id": "?"}'), "a change with the kind drawer")
    one("routes.jsonl", ask_("unseated", "/api/drawer?light"), lambda r: dict(r, status=403), "GET /api/drawer is refused in place of empty")
    one("routes.jsonl", lambda r: r["names"] and r["reader"] == "other" and r["method"] == "GET", lambda r: dict(r, status=403), "another status than for nobody's id")
    one("routes.jsonl", lambda r: r["names"] and r["reader"] == "other", leak(" "), "another body than for nobody's id")
    one("routes.jsonl", ask_("player", "/api/copies", "POST"), lambda r: dict(r, status=200), "a player restores a copy")
    one("routes.jsonl", ask_("dm", "/api/drawer"), lambda r: dict(r, raw="[]"), "the DM is sent nothing either")
    one("routes.jsonl", lambda r: r["case"] == "damaged" and r["reader"] == "other", lambda r: dict(r, secrets=[]), "a line with no secret")
    one("routes.jsonl", lambda r: r["row"] == "FORGE-03", leak("Oxstrong Belt"), "a veiled thing's name is sent", "FORGE-03")

    named = lambda reader, m="GET": lambda r: r["names"] and r["reader"] == reader and r["method"] == m  # noqa: E731
    both = lambda text: lambda r: dict(r, raw=r["raw"] + text, twin=dict(r["twin"], raw=r["twin"]["raw"] + text))  # noqa: E731
    one("routes.jsonl", ask_("other", "/api/health"), lambda r: leak(r["secrets"][2])(r), "a record's id where nobody asked for it")
    one("routes.jsonl", named("other"), both("Watchful Ring"), "the name of the thing whose id was asked, though nobody's id is answered alike")
    stray = "mk-" + _hex("stray")
    one("routes.jsonl", named("other"), lambda r: dict(both(stray)(r), secrets=r["secrets"] + [stray]), "the id of another record than the one asked for")
    one("routes.jsonl", named("other"), lambda r: dict(r, secrets=[r["names"]]), "a line whose one secret is the id it asks for")
    # a broken PUT is a wrong unit and shows no path either, so the word is MEASURING with the wrong unit named
    one("routes.jsonl", named("player", "PUT"), lambda r: dict(r, sent='{"id":"%s","thing":{"name":"Watchful\\u0020Ring"}}' % r["names"]), "a body that holds the thing's name: a broken promise", want="MEASURING", says="more of the record than its id")
    one("routes.jsonl", named("player", "PUT"), put(["sent"], json.dumps({"id": stray})), "a body that holds another record's id: a broken promise", want="MEASURING", says="not the body the contract gives")
    one("routes.jsonl", named("player", "PUT"), put(["sent"], None), "a PUT with no body", want="MEASURING", says="with no body")
    one("routes.jsonl", named("player"), put(["sent"], DROP), "a line without `sent`")
    body = lambda **change: lambda r: dict(r, sent=json.dumps(dict(json.loads(r["sent"]), **change)))  # noqa: E731
    one("routes.jsonl", named("other", "PUT"), body(state="given"), "a PUT that asks for another state than the contract's", want="MEASURING", says="not the body the contract gives")
    one("routes.jsonl", named("other", "POST"), body(day="2026-02-30"), "a copy of a day that is none", want="MEASURING", says="has no day")
    one("routes.jsonl", named("other", "POST"), body(kind="characters"), "a copy of another kind", want="MEASURING", says="not the body the contract gives")
    one("routes.jsonl", named("other", "POST"), lambda r: dict(r, names=None, twin=None), "a POST whose `names` is null", want="MEASURING", says="not the record the request is about")
    one("routes.jsonl", named("other", "POST"), lambda r: dict(r, twin=dict(r["twin"], status=404)), "restoring nobody's copy is refused with another status")
    one("routes.jsonl", named("unseated", "POST"), lambda r: dict(r, status=200, twin=dict(r["twin"], status=200)), "whoever has not joined restores a copy, of anybody's id")
    twins = lambda make: lambda r: dict(r, twin=dict(r["twin"], sent=make(r)))  # noqa: E731
    one("routes.jsonl", named("other"), put(["twin", "sent"], DROP), "a twin that does not say what it was sent with")
    one("routes.jsonl", named("other"), put(["twin", "sent"], "{}"), "a twin of a GET with a body", says="was sent a body")
    one("routes.jsonl", named("other", "PUT"), put(["twin", "sent"], None), "the twin of a PUT was sent nothing", want="MEASURING", says="no id that is nobody's")
    one("routes.jsonl", named("other", "PUT"), twins(lambda r: r["sent"]), "the twin of a PUT has the record's own id", want="MEASURING", says="no id that is nobody's")
    one("routes.jsonl", named("other", "PUT"), twins(lambda r: json.dumps(dict(json.loads(r["twin"]["sent"]), state="given"))), "the twin of a PUT asks for something else", want="MEASURING", says="the id changed and nothing else")
    one("routes.jsonl", named("other", "PUT"), lambda r: dict(twins(lambda r: r["sent"].replace(r["names"], stray))(r), secrets=r["secrets"] + [stray]), "the twin's id is another record's", want="MEASURING", says="no id that is nobody's")
    f = swap("routes.jsonl", lambda rows: rows + [json.loads(json.dumps(r).replace(r["names"], stray)) for r in rows if named("other", "POST")(r)])
    case("MEASURING", _run(f, brk(f)), "aimed: routes.jsonl: one reader asks for copies of two records in one case", reqs=["FORGE-02"], says="about two records")
    for kind in NEW_KINDS:
        one("routes.jsonl", ask_("other", kind), leak("Watchful Ring"), "a secret of the drawer among " + kind[5:])
    planted("MEASURING", swap("routes.jsonl", lambda rows: [r for r in rows if not ask_("unseated", "/api/chests")(r)]), "coverage: whoever has not joined never asks for the chests",
            says="by each reader who can ask (of 8): 7 of 8")
    one("routes.jsonl", named("other", "DELETE"), put(["sent"], "{}"), "a DELETE with a body", want="MEASURING", says="a DELETE with a body")
    one("routes.jsonl", ask_("other", "/api/copies"), put(["sent"], "{}"), "a GET with a body", want="MEASURING", says="a GET with a body")
    one("routes.jsonl", named("other", "PUT"), lambda r: dict(r, path=r["path"] + "?light=1"), "a write the contract does not have", recase=True, want="MEASURING", says="a write the contract does not have")
    one("routes.jsonl", ask_("other", "/api/health"), put(["secrets"], lambda v: v + [BY_HAND + "."]), "a secret that is what every PUT says", want="MEASURING", says="every PUT is sent with")
    one("routes.jsonl", lambda r: r["reader"] == "dm" and r["case"] == "after" and not r["names"], lambda r: dict(r, raw=json.dumps(json.loads(r["raw"]) + [
        {"id": "mk-" + _hex("g"), "state": "given", "thing": {"name": BY_HAND}}])), "a write that was refused stands in the DM's drawer")
    planted("MEASURING", swap("routes.jsonl", lambda rows: [r for r in rows if not (r["reader"] == "unseated" and r["method"] == "DELETE")]), "coverage: whoever has not joined never asks to delete",
            says="writes, by each reader who can ask (of 15): 14 of 15")
    one("routes.jsonl", lambda r: r["reader"] == "dm" and not r["names"], put(["path"], "/api/changes?since=0"), "a request of the DM's that the contract does not have", recase=True)

    def quiet(rows):  # the DM's own list shows a thing that the player's line does not name: it leaks, and is seen
        thing = {"id": "mk-" + _hex("quiet"), "state": "waiting", "made": _rc("ring", "glow"), "thing": {"name": "Unnamed Whistle", "text": "It whistles alone."}}
        for r in rows:
            if r["reader"] == "dm" and r["case"] == "whole" and not r["names"]:
                r["secrets"] += [thing["id"], "Unnamed Whistle"]
                r["raw"] = json.dumps(json.loads(r["raw"]) + [thing])
        at = next(r for r in rows if ask_("other", "/api/health")(r))
        at["raw"] += "It whistles alone."
        return rows
    f = swap("routes.jsonl", quiet)
    case("FAIL", _run(f, breaks), "aimed: routes.jsonl: a leak of words the line itself does not list", reqs=["FORGE-02"], says="FORGE-02 1 of")

    one("veil.jsonl", lambda r: done(r) and r["entry"]["kind"] == "weapon", put(["entry", "magical"], True), "the veiled entry says it is magical")
    one("veil.jsonl", lambda r: done(r) and r["entry"]["kind"] == "gear", lambda r: put(["hero_after", "inventory", -1, "costCp"], 40000)(put(["entry", "costCp"], 40000)(r)), "the price tells")
    one("veil.jsonl", done, lambda r: put(["event", "payload", "items"], [r["record"]["thing"]["name"]])(r), "the Story tells the true name")
    one("veil.jsonl", done, put(["record_after", "thing", "name"], "Ring"), "the truth is not kept in the drawer")
    one("veil.jsonl", lambda r: "tells" in r["codes"], put(["codes"], []), "a cover that tells is let through")
    mail = lambda r: done(r) and r["entry"].get("base") == "Plate Armor"  # noqa: E731

    def also(key, value):
        """One field of the veiled entry, as made and as it lies in the pack."""
        def fn(r):
            entry = {k: v for k, v in r["entry"].items() if k != key}
            entry.update({} if value is DROP else {key: value})
            return put(["hero_after", "inventory", -1], entry)(dict(r, entry=entry))
        return fn
    one("veil.jsonl", mail, also("stealth", DROP), "veiled Plate Armor no longer hinders Stealth")
    one("veil.jsonl", mail, also("strength", DROP), "veiled Plate Armor no longer asks Strength 15")
    one("veil.jsonl", lambda r: done(r) and r["record"]["thing"].get("magic") == "Mithral Armor", also("stealth", DROP), "veiled Mithral tells that it does not hinder Stealth")
    one("veil.jsonl", lambda r: done(r) and r["record"]["thing"].get("strength") == "Str 9", also("strength", "Str 9"), "the thing's own Strength and not its base's")
    one("veil.jsonl", lambda r: done(r) and r["entry"].get("base") == "Shield", also("stealth", "--"), "a dash on a veiled shield, where the field is absent by the contract")
    planted("MEASURING", swap("veil.jsonl", lambda rows: [r for r in rows if r["record"]["thing"].get("magic") != "Mithral Armor"] + [
        hand_honest(x, hand_check(x, R, veiled=True)) for x in (dict(r, id="z" + r["id"], token="u-" + _hex(r["id"])) for r in rows[:2])]), "coverage: no armour without the Stealth its base has",
        says="without the Stealth its base has: 0 of 1")
    one("veil.jsonl", done, put(["entry", "note"], "psst"), "a field the contract does not name")
    known = lambda r: any(a["event"] for a in r["after"])  # noqa: E731
    first = lambda r: next(i for i, a in enumerate(r["after"]) if a["event"])  # noqa: E731
    one("said.jsonl", known, lambda r: put(["after", first(r), "hero", "inventory", 1, "veil"], r["record"]["veil"])(dict(r, **{"after": [
        dict(a, hero=dict(a["hero"], inventory=[dict(e, veil="") for e in a["hero"]["inventory"]])) for a in r["after"]]})), "the token stays on the thing")
    one("said.jsonl", known, lambda r: put(["after", first(r), "said"], 7)(r), "a wrong count of what was said")
    one("said.jsonl", known, put(["holders"], []), "nobody is said to hold it")
    one("said.jsonl", lambda r: known(r) and any(e.get("note") for e in r["heroes"][0]["inventory"]),
        lambda r: put(["after", first(r), "hero", "inventory", 1, "note"], DROP)(r), "the player's note is lost")
    bare = lambda r: known(r) and r["record"]["cover"] is None  # noqa: E731
    one("said.jsonl", bare, lambda r: put(["after", 0, "event", "payload", "was"], "Mail")(r), "a record with no cover: the Story says it had one")
    one("said.jsonl", bare, lambda r: put(["after", 0, "hero", "inventory", 1, "strength"], DROP)(r), "told, the Plate Armor does not ask its Strength")
    one("said.jsonl", lambda r: known(r) and (r["campaign"] or {}).get("day", 0) is None, put(["after", 0, "event", "payload", "day"], None), "a day of null where the campaign has none")
    one("hands.jsonl", lambda r: done(r) and r["campaign"], put(["hero", "id"], CHEST), "a hand-over to the party chest: a broken promise", recase=True, says="names the party chest")
    one("veil.jsonl", lambda r: r["record"]["state"] == "given", put(["record", "to"], CHEST), "a veiled line about the party chest: a broken promise", recase=True, says="names the party chest")
    one("said.jsonl", lambda r: not known(r), put(["record", "to"], CHEST), "a thing said of the party chest: a broken promise", recase=True, says="names the party chest")
    one("hands.jsonl", lambda r: r["entry"] and r["campaign"] and r["campaign"].get("day") == "soon", put(["event", "payload", "day"], "soon"), "a campaign's day that is no number goes into the Story")
    one("said.jsonl", known, put(["again"], lambda v: [1] * len(v)), "it is said twice")
    one("kept.jsonl", lambda r: not same(r["read"], r["sent"]), lambda r: dict(r, listed=r["sent"]), "the list tells what the one record does not")
    one("kept.jsonl", lambda r: same(r["read"], r["sent"]), lambda r: dict(r, read=[], listed=[]), "a sound pack is emptied")
    both_ = lambda r: any("strength" in e and "stealth" in e for e in r["read"] if isinstance(e, dict))  # noqa: E731
    lost = lambda v: [{k: x for k, x in e.items() if k not in ARMOR_ASKS} for e in v]  # noqa: E731
    one("kept.jsonl", both_, lambda r: dict(r, read=lost(r["read"]), listed=lost(r["listed"])), "the server takes the Strength and the Stealth off veiled armour")
    one("kept.jsonl", lambda r: isinstance(r["sent"][0], dict) and isinstance(r["sent"][0].get("strength"), dict), lambda r: dict(r, read=r["sent"], listed=r["sent"]), "a Strength that is an object stays on")
    one("kept.jsonl", lambda r: True, lambda r: dict(r, status=409), "the hero is not saved")
    for change, what, says in ((dict(name={"a": 1}), "a name that is an object", "that is not text"), (dict(damage=7), "a damage that is a number", "that is not text"),
                               (dict(qty=[1]), "a count that is a list", "not a plain value"), (dict(effects=[{"deep": {"toString": 1}}]), "a key toString, deep down", "promises to leave out"),
                               (dict(ac={"a": ["[Bell](page:1)"]}), "a link", "has a link"), (None, "an entry that is no object", "that is not an object")):
        one("kept.jsonl", lambda r: True, lambda r: put(["sent"], r["sent"] + [5 if change is None else dict(r["sent"][0], **change)])(r), "%s in the pack that is sent: a broken promise" % what, recase=True, says=says)

    echo = {name: [KINDS[name]["null"](row, KINDS[name]["check"](row, R)) for row in good[name]] for name in FILES}
    got = case("FAIL", _run(echo, breaks), "the null as a candidate: an app without a forge", reqs=list(REQUIREMENTS))
    if got["headline"] is None or abs(got["headline"] - passed["null"]) > 3 or passed["null"] > 15:
        bad += 1
        print("  FAIL %s selftest: the null scores %s on the honest run and %s as a candidate" % (LANE, passed["null"], got["headline"]))
    # the contract's own numbers, worked out here and not taken from it
    most = {f: max(sum(PROPS[i]["points"] for i in (a, b)) for a in PROPS for b in PROPS if f in PROPS[a]["fits"] and f in PROPS[b]["fits"]
                   and PROPS[a]["family"] != PROPS[b]["family"]) for f in _ALL}
    if (len(PROPS), len(QUIRKS), len(R["bases"]), most["weapon"], most["shield"]) != (27, 16, 59, 10, 12):
        bad += 1
        print("  FAIL %s selftest: this file's tables are not the contract's: %s" % (LANE, most))
    for problem in static_selfcheck() + ["by hand: " + p for p in _by_hand(R)]:
        bad += 1
        print("  FAIL " + problem)
    print("  %s selftest: %d planted runs, %d units in the honest one, the null right on %.1f%%; rules data as pinned; %d not as wanted"
          % (LANE, ran, passed["n"], passed["null"], bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(selftest())
