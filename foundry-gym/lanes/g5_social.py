"""G5: 3.12, a social scene that is settled by rules. Prereg: foundry-gym/prereg/G5.json.
Contract: foundry-gym/contracts/G5-artifacts.md (pinned in the prereg by sha256).

Written by the lane's independent grader from the contract alone, before any 3.12 code existed. It imports nothing from
the project. It reads the run folder and nothing else; the words of app/data/social.json (and no number of it) come
from the copy that collect() lays in the run folder.

    the thing graded  the twelve files the contract's command leaves: one fixed case per line.
    the truth         worked out here from the case a line carries, by this file's own copy of the contract's rules and
                      tables. Never from a number the app answered.
    the unit          one distinct line (the contract's "same unit" fields). A line seen twice counts once, and is
                      right only when every copy is. A line of hands.jsonl with a `catch` and another step is a unit of
                      two requirements (Amendment 1, Q9): `catch.jsonl` below is hands.jsonl read for its `catch` steps.
    the null          an app that does nothing: no move moves a scene, no token has a tag, the person has one answer and
                      no line, every scene played stays at Interest 2, every reader is sent everything, every post is
                      taken, a scene opens and ends as it was. It goes through the same judge as the app's answer.
    the bars          SOC-01 to SOC-06 each hold only when every graded unit of it is right. In band.jsonl right means
                      within the contract's 2.0 points of its table, and the contract's three gaps. Five of six is FAIL.
    the vetoes        duplicates count once; a unit the null answers right does not count as exercised; a line that
                      breaks the contract's form or promises is a wrong unit, and so is a line with `app_error`.
    the controls      (a) the contract's six break switches, run into sub-folders: each must fail its own requirement in
                      the file the contract names, on the same cases; (b) the self-check on every unit: the honest
                      answer right, a corrupted one wrong, through the one judge; (c) the words of social.json can be
                      read; (d) the artifacts come from the contract's command; (e) a counted run is never a broken one,
                      and leaves the tree clean.

Verdict words this lane can say: PASS, MARGINAL, FAIL, MEASURING, STARVED, VOID. It never says SATURATED: the bar
is the maximum, and "too easy" is caught as too few exercised units (MEASURING).
Run this file with no argument for its selftest.
"""
from __future__ import annotations

import json
import os
import random
import re
import shutil
import subprocess
import sys
import types
import urllib.parse

GYM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

LANE = "G5"
TITLE = "3.12: a social scene that is settled by rules"
GRADER_VERSION = "g5-social-v3"

COLLECT = ["node", "tools/g5_collect.mjs"]
COLLECT_TIMEOUT_S = 600
BREAK_ENV = "G5_BREAK"
CMANIFEST = "g5-manifest.json"
SOUND_DIR = "sound"  # the command is promised an empty folder, and the runner's own manifest.json lies in the run folder
BREAK_DIR = "control-break-%s"
SOCIAL = os.path.join("app", "data", "social.json")
SOCIAL_COPY = "social.json"

MIN_UNITS = {"turns.jsonl": 350, "simple.jsonl": 36, "hands.jsonl": 40, "hand.jsonl": 24, "tokens.jsonl": 60, "replies.jsonl": 552,
             "band.jsonl": 20, "play.jsonl": 200, "routes.jsonl": 184, "posts.jsonl": 66, "opens.jsonl": 30, "ends.jsonl": 48}
FILES = tuple(MIN_UNITS)
CATCH = "catch.jsonl"  # no file: the lines of hands.jsonl that have a `catch`, judged for those steps alone
SOURCE = {CATCH: "hands.jsonl"}
VIEWS = FILES + (CATCH,)
REQUIREMENTS = ("SOC-01", "SOC-02", "SOC-03", "SOC-04", "SOC-05", "SOC-06")
REQ_OF = {"turns.jsonl": "SOC-01", "simple.jsonl": "SOC-01", "hands.jsonl": "SOC-01", "hand.jsonl": "SOC-02", "tokens.jsonl": "SOC-02",
          "replies.jsonl": "SOC-03", "band.jsonl": "SOC-04", "play.jsonl": "SOC-04", "routes.jsonl": "SOC-05", "posts.jsonl": "SOC-05",
          "opens.jsonl": "SOC-06", "ends.jsonl": "SOC-06", CATCH: "SOC-02"}
BREAKS = {"turn": "SOC-01", "token": "SOC-02", "reply": "SOC-03", "band": "SOC-04", "leak": "SOC-05", "end": "SOC-06"}
BREAK_FILE = {"turn": "turns.jsonl", "token": "tokens.jsonl", "reply": "replies.jsonl", "band": "band.jsonl", "leak": "routes.jsonl", "end": "ends.jsonl"}
# "What a lane should see" says more than one wrong unit for two of them: every unit in this scope is wrong (None: every unit)
BREAK_ALL = {"token": "tokens: a token that matches", "reply": None}
BAR = 100.0  # percent of a requirement's graded units that must be right
BAND_TOLERANCE = 2.0  # points, the contract's
TOKEN_GAP, PROBE_GAP, MOST_ROLLS, BAND_N = 15.0, 10.0, 6, 10000
APP_ERROR = "app_error"

# Coverage: (name, the fewest a verdict may rest on, and for a line that counts kinds: the tag family and how many
# times each kind must be seen). The first block is the contract's "Least cases"; the second is this prereg's own.
_COVER = (
    ("turns: results in forty lines (of 4)", 4, "result", 40), ("turns: a token that matches", 24),
    ("turns: refusals in three lines (of 10)", 10, "refused", 3), ("turns: token_spent, and the token had not matched", 1),
    ("turns: approaches in thirty lines (of 6)", 6, "approach", 30), ("turns: stances in forty lines (of 3)", 3, "stance", 40),
    ("turns: an archetype and an asking approach in six lines (of 30)", 30, "pair", 6), ("turns: parts of the DC in twelve lines (of 7)", 7, "why", 12),
    ("turns: advantage", 20), ("turns: disadvantage", 20), ("turns: a total off real dice", 12),
    ("turns: a margin of 5", 10), ("turns: a margin of -5", 10), ("turns: a margin of 0", 10), ("turns: a margin of -1", 10),
    ("turns: a failed lie", 12), ("turns: a failed lie, Guarded", 4), ("turns: a known motivation pressed with success", 8),
    ("turns: the scene is over after it", 10), ("turns: a gate opens", 8), ("turns: two or three people", 8),
    ("turns: a clock or a feeling is held at its end", 6), ("turns: `answers` overrules the tags", 8), ("turns: two objections standing", 6),
    ("turns: a token that matches at Interest 3 or more", 8), ("turns: the same, with an objection hidden", 4),
    ("turns: two motivations share the approach", 6), ("turns: the same, one of them found", 3),
    ("turns: a claim in a simple scene", 4), ("turns: the same, and it succeeds", 2),
    ("turns: something in lean.up alone", 12), ("turns: something in lean.down alone", 12), ("turns: something in both", 8),
    ("turns: the same, with Help or a friendly person", 4), ("turns: hostile, lean.down and Help", 6),
    ("turns: `added` is not 0", 10), ("turns: `added` is below 0", 2), ("turns: `added` makes another result", 3),
    ("turns: `added` beside a total off real dice", 3), ("turns: an `attitude`", 6), ("turns: the same, over a hostile person", 3),
    ("turns: a Probe with a `lean`", 4),
    ("simple: each attitude, with and without Help (of 6)", 6, "attitude", 1), ("simple: Intelligence under 15", 1), ("simple: Intelligence over 15", 1),
    ("simple: flat, with Intelligence over 15", 1), ("simple: a skill of -1 or less", 1), ("simple: a skill of 20 or more", 1),
    ("simple: a `lean`", 6), ("simple: lean.up alone", 2), ("simple: lean.down alone", 2), ("simple: both", 2),
    ("hands: every `do` in six steps (of 5)", 5, "do", 6), ("hands: every field of a change in three steps (of 8)", 8, "field", 3),
    ("hands: refusals in two steps (of 7)", 7, "refused", 2), ("hands: back after a turn", 6), ("hands: three steps or more", 4),
    ("hands: back after a set", 3), ("hands: back takes an entry out of `heard`", 3), ("hands: the same, and another of that hero stays", 1),
    ("hands: 65 steps or more, with a back at the end", 1),
    ("hand: kinds in six lines (of 5)", 5, "kind", 6), ("hand: something played", 4), ("hand: a secret that is used", 4),
    ("hand: onlyMine", 3), ("hand: the last fight was lost", 3),
    ("tokens: kinds in eight lines (of 5)", 5, "kind", 8), ("tokens: every tag of the file in four lines", 1),
    ("tokens: a token that matches", 30), ("tokens: a token that does not", 20), ("tokens: it matches the second that stands", 6),
    ("replies: states of the walk (of 432)", 432, "walk", 1), ("replies: a state", 120), ("replies: archetypes in sixteen states (of 6)", 6, "archetype", 16),
    ("replies: `strongest` in four states (of 10)", 10, "strongest", 4), ("replies: a tie between the first two or more", 20),
    ("replies: `reply` keeps a move from the top", 12),
    ("band: a party, a level and a way to play (of 20)", 20, "line", 1), ("play: the first ten scenes of a line (of 200)", 200, "scene", 1),
    ("routes: not the DM's", 90), ("routes: cases in ten lines (of 10)", 10, "case", 10), ("routes: the reader's own words are a claim or a fact", 4),
    ("routes: showInterest is true", 12), ("routes: showInterest is false", 12), ("routes: showInterest is the text \"true\"", 2),
    ("routes: an objection not shown before one that is", 6), ("routes: something played", 6), ("routes: the same, and the other hero played too", 3),
    ("posts: good", 8), ("posts: refusals in two lines (of 17)", 17, "first why", 2), ("posts: good, with added, from and lean", 2),
    ("opens: archetypes in three lines (of 6)", 6, "archetype", 3), ("opens: one of the cast is missing", 4), ("opens: all of them are missing", 2),
    ("opens: a stored `social`", 6), ("opens: a pitfall to leave out", 4), ("opens: the same, and none is left", 2), ("opens: an entry stored as found", 2),
    ("ends: deals in six lines (of 6)", 6, "deal", 6), ("ends: `deal` is not the Interest", 6), ("ends: simple, lost, no deal given", 3),
    ("ends: simple, won, no deal given", 3), ("ends: a faction", 12), ("ends: regard goes down", 8), ("ends: regard goes up", 8), ("ends: a missing person", 4),
    ("ends: a disposition at an end or beyond", 4), ("ends: a person with no `social`", 6), ("ends: the same, with something found", 4),
    ("ends: a pitfall that was left out", 3), ("ends: later", 10), ("ends: the scene's id is in `talks`, with another after it", 3),
    # this prereg's own (foundry-gym/contracts/G5-grader-notes.md, B1 to B4)
    ("turns: units the null gets wrong", 340), ("simple: units the null gets wrong", 32), ("hands: units the null gets wrong", 38),
    ("hand: units the null gets wrong", 20), ("tokens: units the null gets wrong", 45), ("replies: units the null gets wrong", 552),
    ("band: units the null gets wrong", 20), ("play: units the null gets wrong", 200), ("routes: units the null gets wrong", 144),
    ("posts: units the null gets wrong", 58), ("opens: units the null gets wrong", 28), ("ends: units the null gets wrong", 48),
    ("routes: the contract's paths, each by every reader (of 90)", 90, "path", 1),
    ("routes: a live scene that this reader is sent", 6),
    ("hands: back asked twice running", 1), ("hand: the last fight was lost, and one before it was won", 1),
    ("opens: a pitfall left out, and the archetype's own is not filled in", 1), ("ends: a talk written late", 2),
    # the contract's Amendment 1
    ("turns: somebody has a last answer", 12), ("turns: the same, and it would be the best again", 4), ("turns: the move has an id", 10), ("turns: the move has no id", 10),
    ("turns: a simple scene, and not Sincere", 4), ("turns: a token that matches, with a total handed in", 2), ("turns: the scene has turns already", 6),
    ("turns: a token that matches opens a gate", 3), ("turns: a gate opens in a simple scene", 2), ("turns: a gate opens after a Probe", 1),
    ("hands: a new speaker, and a gate of the one before opens", 2), ("hands: a new speaker, and something of theirs is found", 2), ("hands: refused: only another of the cast has it", 2),
    ("catch: a line with a `catch`", 12), ("catch: one that is not refused", 6), ("catch: one at Suspicion 4, held to 5", 1), ("catch: refusals in two steps (of 5)", 5, "catch refused", 2),
    ("routes: what changed, asked by each but the DM in seven cases (of 56)", 56, "told", 1),
    ("posts: every `why` but `good`, in two lines (of 29)", 29, "why", 2), ("posts: every `why` of a player, by ann and by bo (of 54)", 54, "sent by", 1),
    # and this prereg's own beside it (the notes, B5 to B7)
    ("catch: units the null gets wrong", 12), ("routes: what Amendment 1 made exact, asked where it shows (of 17)", 17, "must", 1),
    ("routes: what a sent scene can show, twice each (of 6)", 6, "sends", 2),
    # the contract's Amendment 2
    ("routes: the lines of a turn and of an end, asked four ways by every reader (of 20)", 20, "log", 1),
    ("routes: the people, asked by each but the DM while another campaign has a talk (of 4)", 4, "far", 1),
    # and this prereg's own beside it (the notes, B8)
    ("routes: what Amendment 2 made exact, asked where it shows (of 12)", 12, "must too", 1),
)
COVERAGE = {c[0]: c[1] for c in _COVER}
COVER_KINDS = {c[0]: c[2:] for c in _COVER if len(c) > 2}

# ---------------------------------------------------------------------------------- the contract's tables

AXES = ("trust", "respect", "fear", "affection")
ASKING = ("appeal", "bargain", "threaten", "deceive", "evidence")
APPROACHES = ASKING + ("probe",)
STANCES = ("guarded", "sincere", "pressing")
FINDS = {"motivation": "motivations", "pitfall": "pitfalls", "objection": None}
RESULTS = ("won5", "won", "lost", "lost5")
ATTITUDES = ("friendly", "indifferent", "hostile")
REFUSALS = ("not_live", "over", "approach", "stance", "find", "nothing_left", "token_on_probe", "token_spent", "help_spent", "dice")
TOKEN_FEELS = {"evidence": {"respect": 1}, "favour": {"respect": 1}, "secret": {"fear": 1}, "force": {"fear": 1}, "prep": {}}
KIND_TAGS = {"evidence": ("truth",), "favour": ("honour",), "secret": ("secrecy",), "force": ("safety",), "prep": ()}
_AXIS = {"T": "trust", "R": "respect", "F": "fear", "A": "affection"}


def _feels(text):
    """"won T-1 F+1; lost T-1" as {"won": [("trust", -1), ("fear", 1)], "lost": [("trust", -1)]}."""
    return {p.split()[0]: [(_AXIS[c[0]], int(c[1:])) for c in p.split()[1:]] for p in text.split(";") if p.strip()}


FEELS = {a: dict(zip(ASKING, map(_feels, row))) for a, row in {
    "keeper": ("won A+1", "won R+1", "won T-1 F+1; lost T-1", "lost5 T-1", "won R+1"),
    "official": ("won R-1", "won A+1", "won T-1 F+2; lost R-1 A-1", "lost5 T-1", "won F+1; lost R-1"),
    "ringleader": ("won A+1; lost R-1", "won R+1", "won R+1 F+1; lost T-1 R-1", "lost T-1; lost5 T-2", "won T+1"),
    "oathkeeper": ("won A+1", "won R-1; lost R-1 A-1", "won T-1 R+1; lost T-2", "lost T-1; lost5 T-2", "won T+1 R+1"),
    "scholar": ("won A+1", "won R+1", "won T-1 A-1 F+1; lost A-1", "lost R-1; lost5 T-1 R-1", "won R+1 A+1; lost5 R-1"),
    "survivor": ("won T+1", "won R+1", "won T-2 F+2; lost T-2 F+1", "lost5 T-1 F+1", "won F+1"),
}.items()}
ARCHETYPES = tuple(FEELS)

# the eight answers: goal when cold, open, warm; feelings; cost
REPLIES = {"agree": ((0, 1, 3), {"trust": 1}, 1), "offer": ((0, 2, 2), {"respect": 1}, 1), "ask": ((1, 2, 1), {"trust": 1, "fear": -1}, 0),
           "object": ((2, 1, 0), {}, 0), "stall": ((1, 1, 0), {"fear": 1}, 0), "test": ((1, 1, 0), {"trust": -1}, -1),
           "warn": ((2, 0, 0), {"respect": -1, "affection": -1}, 1), "leave": ((3, 1, 0), {"trust": -1, "fear": 1}, 0)}
WEIGHTS = {"keeper": (2, 1, 1, {"object": 1}), "official": (2, 1, 3, {"offer": 1, "stall": 1, "agree": -1}),
           "ringleader": (2, 2, 2, {"test": 2, "agree": -1, "warn": 1}), "oathkeeper": (1, 2, 1, {"object": 1, "offer": -1, "stall": -1}),
           "scholar": (2, 1, 1, {"test": 1, "object": 1, "leave": -1}), "survivor": (1, 2, 1, {"stall": 1, "warn": -2})}
STRONG_ORDER = ("fear", "suspicion", "trust", "respect", "affection")
STRONGEST = tuple(a + s for a in STRONG_ORDER for s in "+-" if (a, s) != ("suspicion", "-")) + ("none",)
DEAL_IDS = ("costly_no", "no", "small", "price", "yes", "yes_more")

# (party, level): ask, probe, and the wins in 100 for each (policy, token)
BAND = {("strong", 1): (5, 3, (45.6, 66.6, 52.9, 29.6, 29.3)), ("strong", 5): (7, 4, (59.7, 79.0, 68.6, 41.5, 39.2)),
        ("none", 1): (2, 3, (26.3, 45.4, 36.1, 15.1, 17.5)), ("none", 5): (3, 4, (32.5, 52.7, 44.3, 19.9, 21.0))}
WAYS = (("plain", False), ("plain", True), ("probe", False), ("random", False), ("press", False))
BAND_LINES = {(p, lv, way, tok): (ask, probe, wins[i]) for (p, lv), (ask, probe, wins) in BAND.items() for i, (way, tok) in enumerate(WAYS)}

READERS = ("ann", "bo", "unseated", "everybody", "dm")
HERO_OF = {"ann": "hero-a", "bo": "hero-b"}
SEATED = ("ann", "bo", "everybody")
# a case: how many live, ready and done scenes of the table's campaign stand when it is asked, and how many live ones of another
CASES = {"live": (2, 1, 0, 0), "ready": (1, 2, 0, 0), "done": (1, 1, 1, 0), "put_back": (1, 2, 0, 0), "removed": (1, 1, 0, 0), "elsewhere": (1, 1, 0, 1),
         "moved": (2, 1, 0, 0), "damaged": (2, 1, 0, 0), "gone": (2, 1, 0, 0), "person": (1, 1, 0, 0)}
OPENED = ("live", "elsewhere", "done", "put_back", "moved", "damaged", "gone")  # a PUT of the case made its scene `live`
CLOSED = ("done", "put_back")
NAMED = ("live", "moved", "gone")  # the notice of the opening names the scene, to who has a seat
SOCIAL_TYPES = ("social_move", "social_turn", "social_end")
PATHS = ("scenes", "scenes light", "scenes whole", "scenes/id", "npcs", "npcs/id", "changes since", "stream since", "campaigns", "campaigns/id",
         "events limit", "events limit own") + tuple("events limit type=" + t for t in SOCIAL_TYPES) + ("copies", "health", "table")
MOVES_ASKED = "events limit type=social_move"
LOG_ASKED = {"events limit": SOCIAL_TYPES[1:], "events limit own": SOCIAL_TYPES[1:], "events limit type=social_turn": ("social_turn",), "events limit type=social_end": ("social_end",), MOVES_ASKED: ()}
LOG_FIELDS = ("id", "ts", "type", "characterId", "campaignId", "payload", "summary")
TURN_FIELDS = ("sceneId", "n", "npcId", "approach", "stance", "result", "dc", "total", "interest", "patience")
END_FIELDS = ("sceneId", "title", "npcIds", "deal", "how", "turns")
TOLD_CASES = ("live", "ready", "removed", "elsewhere", "done", "put_back", "moved")
MUST = {("moved", MOVES_ASKED, r) for r in READERS} | {("gone", "scenes", r) for r in SEATED} | {("damaged", w, r) for w in ("scenes", "scenes/id") for r in ("ann", "dm")} | {
    ("person", "npcs/id", r) for r in ("ann", "unseated", "dm")} | {("removed", "scenes/id", r) for r in ("ann", "dm")}
MUST_TOO = {("moved", w, r) for w in ("events limit", "events limit own") for r in READERS[:4]} | {("put_back", "events limit", r) for r in ("ann", "dm")} | {
    ("elsewhere", "npcs/id", who) for who in ("ann, of one to be seen", "ann, of one who is hidden")}
PERSON_SENT = ("id", "name", "where", "want", "disposition", "firstMet", "portrait", "shown", "campaignId", "updatedAt")
SCENE_TEXTS = ("id", "state", "title", "campaignId", "liveAt")  # and updatedAt, which the server stamps: only that it is text is looked at

MOVE_FIELDS = ("sceneId", "approach", "stance", "find", "help", "skill", "bonus", "dice", "total", "token", "claim", "say", "lean", "added", "from", "throw")
MAY_MISS = ("lean", "added", "from", "throw")
CASE_WHYS = ("other_hero", "not_live", "not_live_elsewhere", "no_scene", "used", "unseated")  # what only the case behind the line shows
BODY_WHYS = ("throw", "approach", "stance", "find", "skill", "bonus", "dice", "total", "added", "lean", "token", "long")
FIRST_WHYS = tuple(w for w in CASE_WHYS if w != "not_live_elsewhere") + BODY_WHYS  # the ones before Amendment 1
LINE_WHYS = {"line_turn": "social_turn", "line_end": "social_end", "line_rumour": "rumour_heard"}
WRITE_WHYS = {"put_live": "PUT", "put_ready": "PUT", "put_nobody": "PUT", "delete_live": "DELETE", "delete_ready": "DELETE", "delete_nobody": "DELETE", "unseated_put": "PUT", "unseated_delete": "DELETE"}
TWINNED = tuple(w for w in WRITE_WHYS if not w.startswith("unseated"))  # asked once more with an id that is nobody's
NO_LIVE_SCENE = ("not_live", "not_live_elsewhere", "no_scene")  # refused in one and the same words


class BadInput(Exception):
    """The line breaks the contract's form or one of its promises: a wrong unit."""


class Ungradable(Exception):
    """The contract does not let this lane work out the truth for the line: left out, and counted."""


# ---------------------------------------------------------------------------------- small things

def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool) or isinstance(v, float) and v.is_integer()


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_text(v):
    return isinstance(v, str) and v.strip() != ""


def need(cond, what):
    if not cond:
        raise BadInput(what)


def held(x, lo, hi):
    return min(hi, max(lo, x))


def same(a, b):
    """Deep equality that tells true from 1 and null from absent."""
    if a is b:
        return True
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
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
    if isinstance(got, list) and isinstance(want, list) and len(got) == len(want):
        for i, (x, y) in enumerate(zip(got, want)):
            if not same(x, y):
                return differ("%s[%d]" % (what, i), x, y)
    return ["%s is %s and should be %s" % (what, _show(got), _show(want))]


def copied(v):
    """A copy of a JSON value, all the way down."""
    if v.__class__ is dict:
        return {k: copied(x) if x.__class__ in (dict, list) else x for k, x in v.items()}
    return [copied(x) if x.__class__ in (dict, list) else x for x in v] if v.__class__ is list else v


def bare(doc, *drop):
    return {k: v for k, v in doc.items() if k not in drop}


# ---------------------------------------------------------------------------------- the generator

M32 = 0xFFFFFFFF


def fnv(text):
    h = 2166136261
    for c in text:
        h = ((h ^ ord(c)) * 16777619) & M32
    return h


def stream(seed, name):
    """The draws of S(seed, name), one after the other."""
    a = fnv("%d:%s" % (fnv(seed), name))
    while True:
        a = (a + 1831565813) & M32
        t = ((a ^ (a >> 15)) * (a | 1)) & M32
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & M32)) & M32
        yield ((t ^ (t >> 14)) & M32) / 4294967296


def pick(draws, items):
    return items[int(next(draws) * len(items))]


# ---------------------------------------------------------------------------------- the words of social.json

def social_from(doc):
    """The words the contract leaves to app/data/social.json, and what is not laid out as Amendment 1, Q1 has it. Its
    numbers are not graded by: the lane has the contract's own. Where the file has another, S["numbers"] says so."""
    problems, doc = [], doc if isinstance(doc, dict) else {}

    def at(*path):
        v = doc
        for k in path:
            v = v.get(k) if isinstance(v, dict) else None
        return v

    def form(ok, *path):
        if not ok:
            problems.append("social.json: `%s` is not laid out as the contract has it" % ".".join(path))
        return ok
    texts = lambda v: isinstance(v, list) and bool(v) and all(is_text(x) for x in v)  # noqa: E731
    numbers = lambda v, keys: isinstance(v, dict) and set(v) <= set(keys) and all(is_number(x) for x in v.values())  # noqa: E731

    def words(*path):
        return list(at(*path)) if form(texts(at(*path)), *path) else None
    tags = at("tags")
    S = {"tags": list(tags.items()) if form(isinstance(tags, dict) and tags and all(isinstance(v, list) and v and all(isinstance(w, str) and re.fullmatch("[a-z]+", w) for w in v) for v in tags.values())
                                            and {x for own in KIND_TAGS.values() for x in own} <= set(tags), "tags") else [],
         "looks": {k: words("looks", k) for k in STRONGEST}, "says": {k: words("moves", k, "says") for k in REPLIES}, "closes": {k: words("closes", k) for k in ("plenty", "thin", "last")},
         "rumours": {k: words("rumours", k) for k in DEAL_IDS}, "skills": {k: words("approaches", k, "skills") for k in APPROACHES}, "fills": {}}
    for k, v in S["skills"].items():
        form(v is None or all(x == x.lower() for x in v), "approaches", k, "skills")
    form(isinstance(at("moves"), dict) and list(at("moves")) == list(REPLIES), "moves")
    off = []

    def agree(got, want, *path):
        if got != want:
            off.append("%s is %s and not %s" % (".".join(path), _show(got), _show(want)))
    for k, feel in TOKEN_FEELS.items():
        if form(isinstance(at("tokens", k, "tags"), list) and numbers(at("tokens", k, "feel"), AXES), "tokens", k):
            agree(at("tokens", k, "tags"), list(KIND_TAGS[k]), "tokens", k, "tags")
            agree({a: by for a, by in at("tokens", k, "feel").items() if by}, feel, "tokens", k, "feel")
    for k, (goal, feel, cost) in REPLIES.items():
        g = at("moves", k, "goal")
        if form(isinstance(g, list) and len(g) == 3 and all(map(is_number, g)) and numbers(at("moves", k, "feel"), AXES) and is_number(at("moves", k, "cost")), "moves", k):
            agree([g, {a: by for a, by in at("moves", k, "feel").items() if by}, at("moves", k, "cost")], [list(goal), feel, cost], "moves", k)
    for a in ARCHETYPES:
        fill = S["fills"][a] = {}
        for name, letter, more in (("motivations", "m", "approach"), ("pitfalls", "p", "approach"), ("objections", "o", "tags")):
            rows = at("archetypes", a, name)
            if form(isinstance(rows, list) and rows and all(isinstance(r, dict) and is_text(r.get("text")) and (r.get(more) in ASKING if more == "approach" else isinstance(r.get(more), list)) for r in rows), "archetypes", a, name):
                fill[name] = [{"id": "%s%d" % (letter, i), "text": r["text"], more: r[more]} for i, r in enumerate(rows, 1)]
        w, lean, feels = at("archetypes", a, "weights"), at("archetypes", a, "lean"), at("archetypes", a, "feels")
        if form(numbers(w, ("goal", "feel", "risk")) and len(w) == 3, "archetypes", a, "weights"):
            agree(tuple(w[k] for k in ("goal", "feel", "risk")), WEIGHTS[a][:3], "archetypes", a, "weights")
        if form(numbers(lean, REPLIES), "archetypes", a, "lean"):
            agree({k: by for k, by in lean.items() if by}, WEIGHTS[a][3], "archetypes", a, "lean")
        if form(isinstance(feels, dict) and set(feels) <= set(ASKING) and all(isinstance(v, dict) and set(v) <= set(RESULTS) and all(numbers(x, AXES) for x in v.values()) for v in feels.values()), "archetypes", a, "feels"):
            for k in ASKING:
                own, mine = feels.get(k, {}), FEELS[a][k]
                for r in RESULTS:  # what a result comes to, by rule 7: a list of its own, or that of the plain one
                    agree({x: by for x, by in own.get(r, own.get(r.rstrip("5"), {})).items() if by}, dict(mine.get(r, mine.get(r.rstrip("5"), []))), "archetypes", a, "feels", k, r)
    S["numbers"] = off
    return S, problems


def load_social(run_dir):
    try:
        with open(os.path.join(run_dir, SOCIAL_COPY), encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as e:
        return None, ["app/data/social.json cannot be read (%s)" % type(e).__name__]
    S, problems = social_from(doc)
    return (None if problems else S), problems


# ---------------------------------------------------------------------------------- the scene

def standing(scene):
    return [o for o in scene["objections"] if o["shown"] and not o["answered"]]


def hidden(scene):
    return [o for o in scene["objections"] if not o["shown"] and not o["answered"]]


def is_over(scene):
    return scene["interest"] == 5 or scene["patience"] == 0


def warmth(person):
    return held(person["trust"] + person["affection"], -5, 5)


def attitude_of(person):
    w = warmth(person)
    return "friendly" if w >= 3 else "hostile" if w <= -3 else "indifferent"


def next_n(scene):
    return scene["turns"][-1]["n"] + 1 if scene["turns"] else 1


def token_hits(scene, token):
    """The objection a token answers, or None."""
    if not token or scene["simple"]:
        return None
    if token.get("answers") is not None:
        return next((o for o in standing(scene) if o["id"] == token["answers"]), None)
    return next((o for o in standing(scene) if set(o["tags"]) & set(token.get("tags") or ())), None)


def refusal(scene, move):
    """Rule 1 but for `dice`."""
    approach, find, token = move.get("approach"), move.get("find"), move.get("token")
    if scene["state"] != "live":
        return "not_live"
    if is_over(scene):
        return "over"
    if approach not in APPROACHES or approach == "probe" and scene["simple"]:
        return "approach"
    if move.get("stance") not in STANCES:
        return "stance"
    if approach == "probe":
        if find not in FINDS:
            return "find"
        person = scene["people"][scene["speaker"]]
        if not (hidden(scene) if find == "objection" else [x for x in person[FINDS[find]] if not x["found"]]):
            return "nothing_left"
        if token:
            return "token_on_probe"
    if token and not scene["simple"] and any((t.get("token") or {}).get("id") == token["id"] for t in scene["turns"]):
        return "token_spent"
    if move.get("help") and scene["helped"]:
        return "help_spent"
    return None


def dice_bad(dice):
    if dice.get("total") is not None:
        return not is_int(dice["total"])
    faces = dice.get("dice")
    return not (isinstance(faces, list) and len(faces) == 2 and all(is_int(f) and 1 <= f <= 20 for f in faces)
                and is_int(dice.get("skill")) and is_int(0 if dice.get("added") is None else dice["added"]))


def price(scene, move):
    """Rules 3 and 4 before the throw: base, parts, dc, mode."""
    person = scene["people"][scene["speaker"]]
    base = 15 if scene["flat"] else max(15, person["int"])
    parts, approach = [], move["approach"]
    if not scene["simple"]:
        moved = [m for m in person["motivations"] if m["approach"] == approach]
        put_off = [p for p in person["pitfalls"] if p["approach"] == approach]
        asks = approach != "probe"
        rows = (("suspicion", person["suspicion"], True),
                ("guarded", -2, not asks and move["stance"] == "guarded"),
                ("objection", 2, asks and bool(standing(scene))),
                ("motivation", -5, any(m["found"] for m in moved)),
                ("stumbled", -2, bool(moved) and not any(m["found"] for m in moved)),
                ("pitfall", 2, bool(put_off) and not moved),
                ("token", -2, bool(move.get("token"))))
        parts = [{"why": w, "by": by} for w, by, on in rows if on and by]
    lean = move.get("lean") or {}
    attitude = move.get("attitude") or attitude_of(person)
    up = attitude == "friendly" or bool(move.get("help")) or bool(lean.get("up"))
    down = attitude == "hostile" or bool(lean.get("down"))
    mode = "advantage" if up and not down else "disadvantage" if down and not up else "flat"
    return base, parts, base + sum(p["by"] for p in parts), mode


def result_of(scene, move, margin):
    """Rule 4's table, with what a Probe, Guarded and a simple scene make of it."""
    plain = scene["simple"] or move["approach"] == "probe"
    if margin >= 0:
        return "won5" if margin >= 5 and not plain and move["stance"] != "guarded" else "won"
    return "lost5" if margin <= -5 and not plain else "lost"


def add(doc, key, by, lo, hi, notes):
    """One change, held to its ends; notes takes down when an end held it."""
    notes["held"] = notes.get("held", False) or not lo <= doc[key] + by <= hi
    doc[key] = held(doc[key] + by, lo, hi)


def answer(scene, objection, says_next=True):
    """Rule 6."""
    objection["answered"] = True
    left = hidden(scene)
    if left and says_next:
        left[0]["shown"] = True


def open_gates(person, notes):
    """Rule 8."""
    for g in person["gates"]:
        if not g["open"] and (person[g["axis"]] >= g["at"] if g["at"] > 0 else person[g["axis"]] <= g["at"]):
            g["open"] = notes["gate"] = True


def play(scene, move, result, notes=None):
    """The scene after a move that came to `result` ("token" for one whose token matches): rules 2 and 5 to 8, and 10."""
    notes = {} if notes is None else notes
    s = copied(scene)
    person, approach, stance, token = s["people"][s["speaker"]], move["approach"], move["stance"], move.get("token")
    n, ok = next_n(s), result in ("won", "won5")
    cost = 2 if stance == "pressing" else 1
    if s["simple"]:
        token = None
        add(s, "interest", 1 if ok else 0, 0, 5, notes)
        add(s, "patience", -1, 0, 5, notes)
    elif result == "token":
        low = s["interest"] <= 2
        answer(s, token_hits(s, token), says_next=low)
        s["interest"] += 1 if low else 0
        for axis, by in TOKEN_FEELS[token["kind"]].items():
            add(person, axis, by, -5, 5, notes)
        s["facts"].append({"id": token["id"], "kind": token["kind"], "text": token["text"], "turn": n})
    elif approach == "probe":
        if not ok:
            add(s, "patience", -cost, 0, 5, notes)
        elif move["find"] == "objection":
            hidden(s)[0]["shown"] = True
        else:
            next(x for x in person[FINDS[move["find"]]] if not x["found"])["found"] = True
    else:
        known = any(m["found"] and m["approach"] == approach for m in person["motivations"])
        for x in person["motivations"] + person["pitfalls"]:
            x["found"] = x["found"] or x["approach"] == approach
        stood, left = standing(s), hidden(s)
        if ok:
            add(s, "interest", 2 if stance == "pressing" and known else 1, 0, 5, notes)
            add(s, "patience", -1 if stood or result == "won" else 0, 0, 5, notes)
            if stood and result == "won5":
                answer(s, stood[0])
        else:
            if result == "lost5":
                add(s, "interest", 0 if left else -1, 0, 5, notes)
                if left:
                    left[0]["shown"] = True
            add(s, "patience", -cost, 0, 5, notes)
        if approach == "deceive":
            if not ok and stance != "guarded":
                add(person, "suspicion", 2, 0, 5, notes)
            if ok and is_text(move.get("claim")):
                s["claims"].append({"id": "c%d" % n, "npcId": s["speaker"], "text": move["claim"], "turn": n, "caught": False})
        for axis, by in (TOKEN_FEELS[token["kind"]].items() if token else ()):
            add(person, axis, by, -5, 5, notes)
        table = FEELS.get(person["archetype"], FEELS["keeper"])[approach]
        for axis, by in table.get(result, table.get(result.rstrip("5"), [])):
            add(person, axis, by * 2 if stance == "sincere" and by > 0 and axis in ("trust", "affection") else by, -5, 5, notes)
    if result != "token" and move.get("help"):
        s["helped"] = True
    open_gates(person, notes)
    s["turns"].append({"n": n, "heroId": move.get("heroId"), "approach": approach, "stance": stance, "result": result,
                       "token": {k: token[k] for k in ("id", "kind", "text")} if token else None, "moveId": move.get("id")})
    return s


def change_of(before, after):
    """What preview() says of one result: the changes as they really happen, and which objection is answered, which is said."""
    a, b = before["people"][before["speaker"]], after["people"][before["speaker"]]

    def turned(key):
        return next((y["id"] for x, y in zip(before["objections"], after["objections"]) if y[key] and not x[key]), None)
    return {"interest": after["interest"] - before["interest"], "patience": after["patience"] - before["patience"],
            "suspicion": b["suspicion"] - a["suspicion"], "answers": turned("answered"), "says": turned("shown")}


NO_OUT = dict.fromkeys(("refused", "result", "nat", "total", "dc", "base", "parts", "mode", "margin"))
NO_SEEN = dict.fromkeys(("refused", "dc", "base", "parts", "mode", "on"))


def preview(scene, move):
    word = refusal(scene, move)
    if word:
        return dict(NO_SEEN, refused=word)
    if token_hits(scene, move.get("token")):
        return dict(NO_SEEN, on={"token": change_of(scene, play(scene, move, "token"))})
    base, parts, dc, mode = price(scene, move)
    can = {result_of(scene, move, m) for m in (9, 0, -1, -9)}
    return {"refused": None, "dc": dc, "base": base, "parts": parts, "mode": mode, "on": {r: change_of(scene, play(scene, move, r)) for r in RESULTS if r in can}}


def everybody_answers(s, line, S):
    """Rule 9: each of the cast answers the scene as it stands after rule 8, by their `reply` from before the turn."""
    line["replies"] = {}
    for i in s["cast"]:
        person, seed = s["people"][i], "%s:%d:%s" % (s["id"], line["n"], i)
        best = rank(s, person, seed)[0]["move"]
        line["replies"][i] = {"move": best, "cue": cue_for(s, person, best, seed, S)}
    for i, r in line["replies"].items():
        s["people"][i]["reply"] = r["move"]


def take_turn(scene, move, dice, notes=None, S=None):
    """One whole turn: (out, the scene after). Without the words of S nobody answers (play.jsonl: the notes, F9)."""
    word = refusal(scene, move)
    hit = None if word else token_hits(scene, move.get("token"))
    if not word and not hit and dice_bad(dice):
        word = "dice"
    if word:
        return dict(NO_OUT, refused=word), copied(scene)
    if hit:
        out = dict(NO_OUT, result="token")
        return out, written(play(scene, move, "token", notes), out, S)
    base, parts, dc, mode = price(scene, move)
    if dice.get("total") is not None:
        nat, total = None, dice["total"]
    else:
        a, b = dice["dice"]
        nat = max(a, b) if mode == "advantage" else min(a, b) if mode == "disadvantage" else a
        total = nat + dice["skill"] + (dice.get("added") or 0)
    result = result_of(scene, move, total - dc)
    out = {"refused": None, "result": result, "nat": nat, "total": total, "dc": dc, "base": base, "parts": parts, "mode": mode, "margin": total - dc}
    return out, written(play(scene, move, result, notes), out, S)


def written(s, out, S):
    """Rules 9 and 10 on the scene that rules 2 to 8 left: the line's numbers, and what everybody answers."""
    line = s["turns"][-1]
    line.update(dc=out["dc"], total=out["total"])
    if S is not None:
        everybody_answers(s, line, S)
    return s


def by_hand(scene, change, notes=None):
    """(refused, the scene after) of a change by the DM's hand."""
    if scene["state"] != "live":
        return "not_live", scene
    need(not any(v is None for v in change.values()), "a change with a null in it")
    s, notes = copied(scene), {} if notes is None else notes
    first = s["people"][s["speaker"]]
    for key, doc in (("interest", s), ("patience", s), ("suspicion", first)):
        if key in change:
            if not is_int(change[key]):
                return "change", scene
            add(doc, key, change[key], 0, 5, notes)
    for axis, by in (change.get("feel") or {}).items():
        if axis not in AXES or not is_int(by):
            return "change", scene
        add(first, axis, by, -5, 5, notes)
    if "speaker" in change:
        if change["speaker"] not in s["cast"]:
            return "change", scene
        s["speaker"] = change["speaker"]
    person = s["people"][s["speaker"]]
    if "say" in change:
        o = next((o for o in hidden(s) if o["id"] == change["say"]), None)
        if o is None:
            return "change", scene
        o["shown"] = True
    if "answer" in change:
        o = next((o for o in s["objections"] if o["id"] == change["answer"] and not o["answered"]), None)
        if o is None:
            return "change", scene
        answer(s, o)
    if "find" in change:
        x = next((x for x in person["motivations"] + person["pitfalls"] if x["id"] == change["find"]), None)
        if x is None:
            notes["another's"] = any(x["id"] == change["find"] for p in s["people"].values() for x in p["motivations"] + p["pitfalls"])
            return "change", scene
        x["found"] = True
    if set(change) - {"interest", "patience", "suspicion", "feel", "speaker", "say", "answer", "find"}:
        return "change", scene
    if person is not first:  # rule 8 for both: the speaker from before, and the one after
        before = {}
        open_gates(first, before)
        notes.update({"first gate": bool(before), "new find": "find" in change})
    open_gates(person, notes)
    s["turns"].append({"n": next_n(s), "result": "hand", "token": None, "moveId": None})
    return None, s


def catch_claim(scene, claim_id, fact_id):
    claim = next((c for c in scene["claims"] if c["id"] == claim_id), None)
    fact = next((f for f in scene["facts"] if f["id"] == fact_id), None)
    for word, on in (("not_live", scene["state"] != "live"), ("no_claim", claim is None), ("caught", claim is not None and claim["caught"]),
                     ("no_fact", fact is None), ("earlier_fact", claim is not None and fact is not None and fact["turn"] <= claim["turn"])):
        if on:
            return word, scene
    s = copied(scene)
    next(c for c in s["claims"] if c["id"] == claim_id)["caught"] = True
    add(s["people"][claim["npcId"]], "suspicion", 2, 0, 5, {})
    open_gates(s["people"][claim["npcId"]], {})
    s["turns"].append({"n": next_n(s), "result": "catch", "token": None, "moveId": None})
    return None, s


STEP_FIELDS = ("interest", "patience", "helped", "objections", "people", "facts", "claims", "speaker")


def take_back(scene, before):
    s = copied(scene)
    s.update({k: copied(before[k]) for k in STEP_FIELDS})
    gone = s["turns"].pop()
    if "heard" in s and gone.get("moveId") is not None:
        s["heard"] = [h for h in s["heard"] if h["id"] != gone["moveId"]]
    return s


# ---------------------------------------------------------------------------------- the form of a case

def scene_check(s, state="live"):
    need(isinstance(s, dict) and is_text(s.get("id")) and s["id"].startswith("scn-"), "the scene has no id of the contract's form")
    need(state is None or s["state"] == state, "the scene is not %s" % state)
    need("before" not in s, "the scene of a case holds a `before`")
    need(s["state"] in ("ready", "live", "done"), "a state the contract does not name")
    need(isinstance(s["cast"], list) and 1 <= len(s["cast"]) <= 3 and s["speaker"] in s["cast"], "the cast is not one to three with the speaker among them")
    need(all(isinstance(s[k], bool) for k in ("flat", "simple", "showInterest", "helped")), "a true or false of the scene is neither")
    need(is_int(s["interest"]) and 0 <= s["interest"] <= 5 and is_int(s["patience"]) and 0 <= s["patience"] <= 5, "a clock is outside 0 to 5")
    need(all(isinstance(s[k], list) for k in ("facts", "claims", "turns", "objections")), "a list of the scene is not one")
    need(all(isinstance(o["shown"], bool) and isinstance(o["answered"], bool) and isinstance(o["tags"], list) and is_text(o["id"]) for o in s["objections"]), "an objection is not in the contract's form")
    need(all(a["n"] < b["n"] for a, b in zip(s["turns"], s["turns"][1:])), "the turns are not in order")
    for i in s["cast"]:
        p = s["people"][i]
        need(all(is_int(p[a]) and -5 <= p[a] <= 5 for a in AXES + ("start",)) and is_int(p["suspicion"]) and 0 <= p["suspicion"] <= 5 and is_int(p["int"]), "a person's number is outside its range")
        need(p["archetype"] in ARCHETYPES, "an archetype the contract does not name")
        need(all(isinstance(x["found"], bool) and x["approach"] in ASKING for x in p["motivations"] + p["pitfalls"]), "a motivation or a pitfall is not in the contract's form")
        need(all(g["axis"] in AXES + ("suspicion",) and is_int(g["at"]) and g["at"] != 0 and isinstance(g["open"], bool) for g in p["gates"]), "a gate is not in the contract's form")
    return s


def move_check(m):
    need(isinstance(m, dict) and m.get("attitude") in (None,) + ATTITUDES, "an attitude the contract does not name")
    t, lean = m.get("token"), m.get("lean")
    need(t is None or isinstance(t, dict) and is_text(t["id"]) and t["kind"] in TOKEN_FEELS and isinstance(t["text"], str) and isinstance(t["tags"], list)
         and (t.get("answers") is None or t["answers"] is False or is_text(t["answers"])), "a token is not in the contract's form")
    need(lean is None or isinstance(lean, dict) and isinstance(lean["up"], list) and isinstance(lean["down"], list), "`lean` is not in the contract's form")
    return m


def people_differ(got, want, reply=True):
    """Everybody of the cast, every field; in play.jsonl every field but `reply`."""
    bad, told = [], (lambda p: dict(p, reply=p.get("reply"))) if reply else (lambda p: bare(p, "reply"))
    for i, p in want["people"].items():
        bad += bad or differ("after.people.%s" % i, told(got["people"][i]), told(p))
    return bad


LINE_FIELDS = ("n", "heroId", "approach", "stance", "result", "dc", "total", "token", "moveId")


def lines_differ(got, want, line):
    """`turns` after a turn or a step. line is what is graded of it: "turn" (the last line whole, by Amendment 1, Q2),
    "n" (one the DM's hand wrote: only its number), "all" (none was written: the list as it should stand), "length"."""
    bad = differ("the length of after.turns", len(got), len(want))
    if bad or line == "length":
        return bad
    if line == "all":
        return differ("after.turns", got, want)
    bad = differ("the lines of after.turns that stood before", got[:-1], want[:-1])
    for k in LINE_FIELDS if line == "turn" else ("n",):
        bad += differ("the last line's `%s`" % k, got[-1].get(k), want[-1].get(k))
    if line == "turn":
        bad += differ("who answers", sorted(got[-1]["replies"]), sorted(want[-1]["replies"]))
        bad += [b for i, r in want[-1]["replies"].items() if i in got[-1]["replies"] for k in ("move", "cue") for b in differ("the last line's replies.%s.%s" % (i, k), got[-1]["replies"][i].get(k), r[k])]
    return bad


def scene_differ(got, want, also=(), line="turn"):
    """The graded fields of a scene after a turn or a step."""
    if not isinstance(got, dict):
        return ["the scene after is not there"]
    bad = [b for k in ("interest", "patience", "helped", "speaker", "objections", "facts", "claims") + tuple(also) for b in differ("after." + k, got.get(k), want.get(k))]
    return bad + lines_differ(got["turns"], want["turns"], line) + people_differ(got, want, line != "length")


# ---------------------------------------------------------------------------------- turns.jsonl

def turns_check(row, S):
    scene, move, notes = scene_check(row["scene"], None), move_check(row["move"]), {}
    need(isinstance(row["dice"], dict), "`dice` is not an object")
    out, after = take_turn(scene, move, row["dice"], notes, S)
    return {"out": out, "after": after, "seen": preview(scene, move), "notes": notes}


def turns_honest(row, ctx):
    return dict(row, out=ctx["out"], after=ctx["after"], seen=ctx["seen"], again=True, kept=True)


def turns_null(row, ctx):
    return dict(row, out=NO_OUT, after=row["scene"], seen=NO_SEEN, again=True, kept=True)


def turns_wrong(row, ctx):
    return dict(turns_honest(row, ctx), after=dict(ctx["after"], interest=(ctx["after"]["interest"] + 1) % 6))


def turns_judge(row, ctx):
    bad = differ("out", row["out"], ctx["out"]) + differ("seen", row["seen"], ctx["seen"])
    bad += differ("again", row["again"], True) + differ("kept", row["kept"], True)
    if ctx["out"]["refused"]:
        return bad + differ("after a refusal, the scene", bare(row["after"], "before"), bare(row["scene"], "before"))
    return bad + scene_differ(row["after"], ctx["after"])


def turns_tags(row, ctx):
    s, m, d, out, after, notes = row["scene"], row["move"], row["dice"], ctx["out"], ctx["after"], ctx["notes"]
    person, tok, lean = s["people"][s["speaker"]], m.get("token"), m.get("lean") or {}
    T = [("approach", m.get("approach")) if m.get("approach") in APPROACHES else None, ("stance", m.get("stance")) if m.get("stance") in STANCES else None,
         ("pair", person["archetype"], m["approach"]) if m.get("approach") in ASKING else None]

    def on(cond, name):
        if cond:
            T.append("turns: " + name)
    if out["refused"]:
        T.append(("refused", out["refused"]))
        on(out["refused"] == "token_spent" and tok["id"] not in [f["id"] for f in s["facts"]], "token_spent, and the token had not matched")
        return T
    hit, said = out["result"] == "token", [(i, s["people"][i]["reply"]) for i in s["cast"] if s["people"][i].get("reply") is not None]
    on(hit, "a token that matches")
    on(said, "somebody has a last answer")
    on(any(rank(after, dict(after["people"][i], reply=None), "%s:%d:%s" % (s["id"], after["turns"][-1]["n"], i))[0]["move"] == r for i, r in said), "the same, and it would be the best again")
    on(True, "the move has an id" if m.get("id") is not None else "the move has no id")
    on(s["turns"], "the scene has turns already")
    on(s["simple"] and m["stance"] != "sincere", "a simple scene, and not Sincere")
    on(hit and d.get("total") is not None, "a token that matches, with a total handed in")
    on(notes.get("gate") and hit, "a token that matches opens a gate")
    on(notes.get("gate") and s["simple"], "a gate opens in a simple scene")
    on(notes.get("gate") and m["approach"] == "probe", "a gate opens after a Probe")
    on(len(s["cast"]) > 1, "two or three people")
    on(is_over(after), "the scene is over after it")
    on(notes.get("gate"), "a gate opens")
    on(notes.get("held"), "a clock or a feeling is held at its end")
    on(len(standing(s)) > 1, "two objections standing")
    if tok and not s["simple"] and tok.get("answers") is not None:
        on(token_hits(s, dict(tok, answers=None)) is not token_hits(s, tok), "`answers` overrules the tags")
    if hit:
        on(s["interest"] >= 3, "a token that matches at Interest 3 or more")
        on(s["interest"] >= 3 and hidden(s), "the same, with an objection hidden")
        return T
    T += [("result", out["result"])] + [("why", p["why"]) for p in out["parts"]]
    ok, real, up, down, added = out["margin"] >= 0, d.get("total") is not None, bool(lean.get("up")), bool(lean.get("down")), d.get("added") or 0
    attitude = m.get("attitude") or attitude_of(person)
    for mode in ("advantage", "disadvantage"):
        on(out["mode"] == mode, mode)
    for margin in (5, -5, 0, -1):
        on(out["margin"] == margin, "a margin of %d" % margin)
    lie, mot = m["approach"] == "deceive" and not s["simple"], [x for x in person["motivations"] if x["approach"] == m["approach"]]
    on(real, "a total off real dice")
    on(lie and not ok, "a failed lie")
    on(lie and not ok and m["stance"] == "guarded", "a failed lie, Guarded")
    on(not s["simple"] and ok and m["stance"] == "pressing" and any(x["found"] for x in mot), "a known motivation pressed with success")
    on(not s["simple"] and len(mot) > 1, "two motivations share the approach")
    on(not s["simple"] and len(mot) > 1 and sum(x["found"] for x in mot) == 1, "the same, one of them found")
    on(s["simple"] and is_text(m.get("claim")), "a claim in a simple scene")
    on(s["simple"] and is_text(m.get("claim")) and ok, "the same, and it succeeds")
    on(up and not down, "something in lean.up alone")
    on(down and not up, "something in lean.down alone")
    on(up and down, "something in both")
    on(up and down and (m.get("help") or attitude == "friendly"), "the same, with Help or a friendly person")
    on(attitude == "hostile" and down and m.get("help"), "hostile, lean.down and Help")
    on(added, "`added` is not 0")
    on(added < 0, "`added` is below 0")
    on(added and not real and result_of(s, m, out["margin"] - added) != out["result"], "`added` makes another result")
    on(added and real, "`added` beside a total off real dice")
    on(m.get("attitude"), "an `attitude`")
    on(m.get("attitude") and attitude_of(person) == "hostile", "the same, over a hostile person")
    on(m["approach"] == "probe" and (up or down), "a Probe with a `lean`")
    return T


# ---------------------------------------------------------------------------------- simple.jsonl

def simple_check(row, S):
    s = scene_check(row["scene"])
    need(s["simple"] and s["interest"] == 3 and s["patience"] == 1, "not a simple scene with Interest 3 and Patience 1")
    need(is_int(row["skill"]) and isinstance(row["help"], bool) and not (row["help"] and s["helped"]), "the skill or the Help is not one that can be asked")
    move = move_check({"approach": "appeal", "stance": "sincere", "help": row["help"], "lean": row["lean"]})
    _, _, dc, mode = price(s, move)
    k = 21 - held(dc - row["skill"], 1, 21)
    return {"wins": {"flat": 20 * k, "advantage": 400 - (20 - k) ** 2, "disadvantage": k * k}[mode]}


def simple_tags(row, ctx):
    s, lean = row["scene"], row["lean"] or {}
    p, up, down = s["people"][s["speaker"]], bool(lean.get("up")), bool(lean.get("down"))
    return [("attitude", attitude_of(p), row["help"])] + ["simple: " + name for on, name in (
        (p["int"] < 15, "Intelligence under 15"), (p["int"] > 15, "Intelligence over 15"), (s["flat"] and p["int"] > 15, "flat, with Intelligence over 15"),
        (row["skill"] <= -1, "a skill of -1 or less"), (row["skill"] >= 20, "a skill of 20 or more"), (up or down, "a `lean`"),
        (up and not down, "lean.up alone"), (down and not up, "lean.down alone"), (up and down, "both")) if on]


# ---------------------------------------------------------------------------------- hands.jsonl

ELSE_FIELDS = ("showInterest", "title", "tokens", "leans", "heard", "acts")
SETTABLE = ("showInterest", "title", "tokens", "leans", "heard")
CHANGE_FIELDS = ("interest", "patience", "suspicion", "feel", "speaker", "say", "answer", "find")


def step_truth(scene, before, ask, S, notes):
    """(refused, the scene after) of one step, asked of this scene; before is the scene the last step that was not refused
    was asked of, or None."""
    do = ask["do"]
    if do == "hand":
        return by_hand(scene, ask["change"], notes)
    if do == "turn":
        out, after = take_turn(scene, ask["move"], ask["dice"], notes, S)
        return out["refused"], after
    if do == "catch":
        return catch_claim(scene, ask["claimId"], ask["factId"])
    if do == "back":
        return ("nothing_before", scene) if before is None else (None, take_back(scene, before))
    return None, dict(copied(scene), **copied(ask["fields"]))


def hands_check(row, S):
    """The truth of every step, each from the one before by the rules; and what the case shows."""
    s = copied(scene_check(row["scene"], None))
    before, last, tags, want = None, None, [], []
    need(isinstance(row["steps"], list) and row["steps"], "no steps")
    since_set = False
    for step in row["steps"]:
        ask = step["ask"]
        do, was, notes = ask["do"], s, {}
        need(do in ("hand", "turn", "catch", "back") or do == "set" and set(ask["fields"]) <= set(SETTABLE), "a step the contract does not have")
        if do == "turn":
            move_check(ask["move"])
        elif do == "back":
            tags += ["hands: back asked twice running"] * (last == "back")
            if before is not None:
                gone, heard = s["turns"][-1].get("moveId"), s.get("heard") or []
                entry = next((h for h in heard if gone is not None and h["id"] == gone), None)
                tags += ["hands: back after a turn"] * (last == "turn") + ["hands: back after a set"] * since_set
                tags += ["hands: back takes an entry out of `heard`"] * bool(entry)
                tags += ["hands: the same, and another of that hero stays"] * bool(entry and any(h["heroId"] == entry["heroId"] and h["id"] != gone for h in heard))
        word, s = step_truth(s, before, ask, S, notes)
        if do == "hand":
            tags += [("field", k) for k in ask["change"] if k in CHANGE_FIELDS] if not word else []
            tags += ["hands: " + name for k, name in (("first gate", "a new speaker, and a gate of the one before opens"), ("new find", "a new speaker, and something of theirs is found"),
                                                      ("another's", "refused: only another of the cast has it")) if notes.get(k)]
        elif do == "catch" and word:
            tags.append(("catch refused", word))
        elif do == "catch":
            who = next(c for c in was["claims"] if c["id"] == ask["claimId"])["npcId"]
            tags += ["catch: one that is not refused"] + ["catch: one at Suspicion 4, held to 5"] * (was["people"][who]["suspicion"] == 4)
        if do == "back" and not word:
            before, last = None, "back"
        elif do != "set" and not word:
            before, last, since_set = was, do, False
        since_set = since_set or do == "set"
        tags += [("do", do)] + ([("refused", word)] if word and (do != "turn") else [])
        want.append({"ask": ask, "refused": word, "after": s})
    n = len(row["steps"])
    tags += ["catch: a line with a `catch`"] * any(x["ask"]["do"] == "catch" for x in want)
    tags += ["hands: three steps or more"] * (n >= 3)
    tags += ["hands: 65 steps or more, with a back at the end"] * (n >= 65 and row["steps"][-1]["ask"]["do"] == "back" and not want[-1]["refused"])
    return {"scene": row["scene"], "want": want, "tags": tags, "S": S}


def hands_judge(row, ctx, catch=False):
    """The steps of one sort: `catch`, or every other. Each is judged from what is written for the step before it
    (Amendment 1, Q9), so one wrong step does not make the next one wrong."""
    bad, state, before, clean = [], ctx["scene"], None, True
    for i, (got, want) in enumerate(zip(row["steps"], ctx["want"])):
        do, word, after = want["ask"]["do"], want["refused"], want["after"]
        if (do == "catch") == catch:
            if not clean:
                word, after = step_truth(state, before, want["ask"], ctx["S"], {})
            also = [k for k in ELSE_FIELDS if k in after] if do in ("set", "back") else []
            line = "all" if word or do in ("set", "back") else "turn" if do == "turn" else "n"
            bad += ["step %d (%s): %s" % (i + 1, do, b) for b in differ("refused", got["refused"], word) + scene_differ(got["after"], after, also, line)]
        elif not isinstance(got["after"], dict):
            return bad + (["step %d (%s): no scene after it to go on from" % (i + 1, do)] if any((w["ask"]["do"] == "catch") == catch for w in ctx["want"][i:]) else [])
        if not isinstance(got["after"], dict):
            return bad
        if do != "set" and not got["refused"]:
            before = None if do == "back" else state
        now = bare(got["after"], "before")
        clean = clean and got["refused"] == want["refused"] and now == want["after"]
        state = now
    return bad


def has_steps(catch):
    """Whether a line of hands.jsonl is a unit of this sort. One that cannot be read is a unit of the first sort."""
    def fits(row):
        try:
            return any((x["ask"]["do"] == "catch") == catch for x in row["steps"])
        except SLIPS:
            return not catch
    return fits


# ---------------------------------------------------------------------------------- hand.jsonl

def hand_check(row, S):
    hero, events, played = row["heroId"], row["events"], row["played"]
    need(is_text(hero) and all(isinstance(row[k], list) for k in ("events", "pages", "given", "played")), "a list of the line is not one")
    need(len({e["id"] for e in events}) == len(events), "two Story lines with one id")
    need(len({p["createdAt"] for p in row["pages"]}) == len(row["pages"]), "two pages with one time")
    newest = events[::-1]
    pay = lambda e: e.get("payload") or {}  # noqa: E731
    used = [pay(e).get("threadKey") for e in events if e["type"] == "secret_used"]
    if None in used and any(e["type"] == "secret_learned" and pay(e).get("threadKey") is None for e in events):
        raise Ungradable("a secret learned and one used, both with no threadKey")
    out = [(t["id"], t["kind"], t["text"], False) for t in row["given"]]
    spent = 0
    for e in newest:
        if e["type"] == "secret_learned" and e.get("characterId") == hero and is_text(pay(e).get("what")):
            if pay(e).get("threadKey") in used:
                spent += 1
            else:
                out.append((e["id"], "secret", pay(e)["what"], e.get("for") == "me"))
    out += [(p["id"], "evidence", p["name"], False) for p in sorted(row["pages"], key=lambda p: p["createdAt"], reverse=True) if p["kind"] == "handout" and is_text(p.get("name"))]
    for e in newest:
        if e["type"] == "promise_kept" and e.get("characterId") == hero and is_text(pay(e).get("to")):
            out.append((e["id"], "favour", "Kept a promise to %s" % pay(e)["to"] + (": %s" % pay(e)["what"] if pay(e).get("what") else ""), False))
    fight = next((e for e in newest if e["type"] == "encounter_end"), None)
    if fight and pay(fight).get("outcome") == "won":
        out.append((fight["id"], "force", "Won the last fight", False))
    want = [dict(zip(("id", "kind", "text", "onlyMine"), t)) for t in out if t[0] not in played]
    tags = [("kind", k) for k in {t["kind"] for t in want}] + ["hand: " + name for on, name in (
        (played, "something played"), (spent, "a secret that is used"), (any(t["onlyMine"] for t in want), "onlyMine"),
        (fight and pay(fight).get("outcome") != "won", "the last fight was lost"),
        (fight and pay(fight).get("outcome") != "won" and any(e["type"] == "encounter_end" and pay(e).get("outcome") == "won" for e in events), "the last fight was lost, and one before it was won")) if on]
    return {"want": want, "tags": tags}


# ---------------------------------------------------------------------------------- tokens.jsonl

def tags_of(kind, text, S):
    words = set(re.split(r"[^a-z]+", text.lower()))
    return [t for t, own in S["tags"] if t in KIND_TAGS[kind] or any(w in words or w + "s" in words for w in own)]


def tokens_check(row, S):
    scene = scene_check(row["scene"])
    need(row["kind"] in TOKEN_FEELS and isinstance(row["text"], str), "a token is not in the contract's form")
    tags = tags_of(row["kind"], row["text"], S)
    token = {"id": "tok", "kind": row["kind"], "text": row["text"], "tags": tags, "answers": None}
    out, _ = take_turn(scene, {"approach": "appeal", "stance": "sincere", "token": token}, {"dice": [1, 1], "skill": 0})
    need(not out["refused"], "the token cannot be played in this scene (%s)" % out["refused"])
    hit = token_hits(scene, token)
    return {"tags": tags, "result": out["result"], "objection": hit["id"] if hit else None, "second": bool(hit) and hit is not standing(scene)[0],
            "fact": {"kind": row["kind"], "text": row["text"], "turn": next_n(scene)} if hit else None}


def tokens_honest(row, ctx):
    return dict(row, fact=dict(ctx["fact"], id="tok") if ctx["fact"] else None, **{k: ctx[k] for k in ("tags", "result", "objection")})


def tokens_null(row, ctx):
    return dict(row, tags=[], result="lost5", objection=None, fact=None)


def tokens_judge(row, ctx):
    bad = [b for k in ("tags", "result", "objection") for b in differ(k, row[k], ctx[k])]
    if ctx["fact"] is None or row["fact"] is None:
        return bad + differ("fact", row["fact"], ctx["fact"])
    return bad + ([] if is_text(row["fact"].get("id")) else ["the fact has no id"]) + differ("fact", bare(row["fact"], "id"), ctx["fact"])


def tokens_tags(row, ctx):
    return [("kind", row["kind"])] + [("tag", t) for t in ctx["tags"]] + ["tokens: a token that " + ("matches" if ctx["fact"] else "does not")] + (
        ["tokens: it matches the second that stands"] if ctx["second"] else [])


# ---------------------------------------------------------------------------------- replies.jsonl

def band_of(patience):
    return "plenty" if patience >= 3 else "thin" if patience == 2 else "last"


def rank(scene, person, seed):
    interest, patience, stood = scene["interest"], scene["patience"], bool(standing(scene))
    can = {"agree": interest >= 4 or interest == 3 and not stood, "offer": interest >= 2, "object": stood, "leave": patience <= 1 and interest <= 3}
    goal_w, feel_w, risk_w, lean = WEIGHTS.get(person["archetype"], WEIGHTS["keeper"])
    draws, rows = stream(seed, "reply"), []
    for name, (goal, feels, cost) in REPLIES.items():
        if can.get(name, True):
            score = (10 * goal_w * goal[interest // 2] + 2 * feel_w * sum(by * person[a] for a, by in feels.items())
                     - 2 * risk_w * cost * person["suspicion"] + 10 * lean.get(name, 0) - (10 if person.get("reply") == name else 0))
            rows.append((-score, next(draws), name))
    return [{"move": name, "score": -minus} for minus, _, name in sorted(rows)]


def strongest_of(person):
    axis = max(STRONG_ORDER, key=lambda a: abs(person[a]))  # max() keeps the first of equal ones
    return axis + ("+" if person[axis] > 0 else "-") if abs(person[axis]) >= 2 else "none"


def cue_for(scene, person, move, seed, S):
    draws = stream(seed, "cue")
    look, says, close = pick(draws, S["looks"][strongest_of(person)]), pick(draws, S["says"][move]), pick(draws, S["closes"][band_of(scene["patience"])])
    return "%s. %s, %s." % (look, says[:1].upper() + says[1:], close)


def replies_check(row, S):
    scene = scene_check(row["scene"])
    need(row["case"] in ("walk", "state") and is_text(row["seed"]) and row["seed"].isascii(), "a case or a seed the contract does not name")
    person = scene["people"][row["npcId"]]
    if row["case"] == "walk":
        need(not any(person[a] for a in AXES + ("suspicion",)) and person.get("reply") is None, "a line of the walk with a feeling or a last answer")
    ranked = rank(scene, person, row["seed"])
    return {"ranked": ranked, "strongest": strongest_of(person), "cue": cue_for(scene, person, ranked[0]["move"], row["seed"], S), "person": person}


def replies_honest(row, ctx):
    return dict(row, **{k: ctx[k] for k in ("ranked", "strongest", "cue")})


def replies_judge(row, ctx):
    bad = [b for k in ("ranked", "strongest", "cue") for b in differ(k, row[k], ctx[k])]
    return bad + (["the cue is blank or holds a digit"] if not is_text(row["cue"]) or re.search(r"\d", row["cue"]) else [])


def replies_tags(row, ctx):
    s, p, r = row["scene"], ctx["person"], ctx["ranked"]
    if row["case"] == "walk":
        return [("walk", p["archetype"], s["interest"], s["patience"], bool(standing(s)))]
    T = ["replies: a state", ("archetype", p["archetype"]), ("strongest", ctx["strongest"])]
    T += ["replies: a tie between the first two or more"] * (len(r) > 1 and r[0]["score"] == r[1]["score"])
    free = rank(s, dict(p, reply=None), row["seed"])[0]["move"]
    return T + ["replies: `reply` keeps a move from the top"] * (free == p.get("reply") != r[0]["move"])


# ---------------------------------------------------------------------------------- band.jsonl and play.jsonl

def wins_of(ends):
    return 100.0 * sum(c in "45" for c in ends) / len(ends)


def band_key(row):
    return (row["party"], row["level"], row["policy"], row["token"])


def band_prepare(rows):
    """The wins of each line, for the gaps between lines."""
    out = {}
    for row in rows:
        try:
            out[band_key(row)] = wins_of(row["ends"])
        except SLIPS + (ZeroDivisionError,):
            continue
    return out


def band_check(row, S):
    key = band_key(row)
    need(isinstance(row["token"], bool) and key in BAND_LINES, "not one of the contract's twenty lines")
    ask, probe, wins = BAND_LINES[key]
    need((row["ask"], row["probe"], row["n"]) == (ask, probe, BAND_N), "the skills or n are not the table's")
    return {"key": key, "wins": wins, "others": S.get("wins", {})}


def band_honest(row, ctx):
    n = round(ctx["wins"] * BAND_N / 100)
    ends = list("4" * n + "2" * (BAND_N - n))
    random.Random(repr(ctx["key"])).shuffle(ends)
    return dict(row, ends="".join(ends), rolls=3 * BAND_N)


def band_null(row, ctx):
    return dict(row, ends="2" * BAND_N, rolls=BAND_N)


def band_judge(row, ctx):
    ends, rolls = row["ends"], row["rolls"]
    if not isinstance(ends, str) or not re.fullmatch(r"[0-5]{%d}" % BAND_N, ends):
        return ["`ends` is not %d digits of 0 to 5" % BAND_N]
    wins, bad = wins_of(ends), []
    if abs(wins - ctx["wins"]) > BAND_TOLERANCE + 1e-9:
        bad.append("wins %.1f in 100 and should be within %.1f of %.1f" % (wins, BAND_TOLERANCE, ctx["wins"]))
    party, level, way, token = ctx["key"]
    beside = lambda w: ctx["others"].get((party, level, w, False))  # noqa: E731
    plain, rand, probe = beside("plain"), beside("random"), beside("probe")
    if token and plain is not None and wins < plain + TOKEN_GAP - 1e-9:
        bad.append("with a token %.1f, not %.0f above the %.1f without" % (wins, TOKEN_GAP, plain))
    if way == "probe" and rand is not None and wins < rand + PROBE_GAP - 1e-9:
        bad.append("probing first %.1f, not %.0f above the %.1f of random play" % (wins, PROBE_GAP, rand))
    if way == "press" and probe is not None and wins > probe + 1e-9:
        bad.append("always pressing %.1f, above the %.1f of probing first" % (wins, probe))
    if not is_int(rolls) or not BAND_N <= rolls <= MOST_ROLLS * BAND_N:
        bad.append("%s rolls for %d scenes: not one to %d for each" % (_show(rolls), BAND_N, MOST_ROLLS))
    return bad


def may_ask(scene, way, token, last):
    """The moves the band's party may take now, as (approach, stance, find) by the contract's words for `way`; last is
    (approach, result) of the turn before, or None."""
    person = scene["people"][scene["speaker"]]
    if way == "random":
        every = [(a, s, f) for a in APPROACHES for s in STANCES for f in (FINDS if a == "probe" else (None,))]
        return [(a, s, f) for a, s, f in every if not refusal(scene, {"approach": a, "stance": s, "find": f})]
    known = [m["approach"] for m in person["motivations"] if m["found"]]
    if way == "probe" and not known and scene["patience"] >= 2:
        return [("probe", "guarded", "motivation")]
    stance = "pressing" if way == "press" else "sincere"
    if known:
        return [(known[0], stance, None)]
    shut = {p["approach"] for p in person["pitfalls"] if p["found"]}
    if last and last[1] in ("won", "won5") and last[0] in ASKING and last[0] not in shut:
        return [(last[0], stance, None)]
    if last and last[1] in ("lost", "lost5"):
        shut = shut | {last[0]}
    return [(a, stance, None) for a in ASKING if a not in shut]


def play_check(row, S):
    line = S.get("band", {}).get(row["band"])
    need(line is not None, "no line of band.jsonl has this id")
    need(is_int(row["index"]) and 0 <= row["index"] < 10, "`index` is not 0 to 9")
    _, _, way, token = band_key(line)
    return {"line": line, "key": band_key(line), "way": way, "token": token, "digit": line["ends"][row["index"]] if isinstance(line["ends"], str) and len(line["ends"]) > 9 else None}


def start_problems(s):
    p = s["people"][s["speaker"]]
    ok = (s["cast"] == [s["speaker"]] and not s["simple"] and (s["interest"], s["patience"]) == (2, 3) and p["archetype"] == "keeper" and (s["flat"] or p["int"] <= 15)
          and not any(p[a] for a in AXES + ("suspicion",)) and [o["shown"] for o in s["objections"]] == [True, False] and not any(o["answered"] for o in s["objections"])
          and len(p["motivations"]) == len(p["pitfalls"]) == 1 and p["motivations"][0]["approach"] != p["pitfalls"][0]["approach"]
          and not p["motivations"][0]["found"] and not p["pitfalls"][0]["found"] and not s["turns"] and not s["helped"])
    return [] if ok else ["the scene does not start as the band says"]


def play_judge(row, ctx):
    cur, last = row["start"], None
    try:
        scene_check(cur)
    except BadInput as e:
        return ["start: %s" % e]
    bad = start_problems(cur)
    for i, t in enumerate(row["turns"]):
        m, d, where = t["move"], t["dice"] or {}, "turn %d: " % (i + 1)
        if cur["interest"] >= 4 or cur["patience"] == 0:
            return bad + [where + "the scene had stopped"]
        try:
            move_check(m)
        except BadInput as e:
            return bad + [where + str(e)]
        if m.get("help") or m.get("attitude") or any((m.get("lean") or {}).values()) or d.get("added") or d.get("total") is not None:
            bad.append(where + "a Help, a lean, an attitude, an added die or a total the band has not")
        if bool(m.get("token")) != (ctx["token"] and i == 0) or m.get("token") and not token_hits(cur, m["token"]):
            bad.append(where + "the token is not played as the band says")
        if (m["approach"], m["stance"], m.get("find") if m["approach"] == "probe" else None) not in may_ask(cur, ctx["way"], ctx["token"], last):
            bad.append(where + "%s, %s is not what the party `%s` would do" % (m["approach"], m["stance"], ctx["way"]))
        if not m.get("token") and d.get("skill") != ctx["line"]["probe" if m["approach"] == "probe" else "ask"]:
            bad.append(where + "the skill is not the line's")
        out, cur = take_turn(cur, m, d)
        bad += [where + b for b in differ("out", t["out"], out) + scene_differ(t["after"], cur, line="length")]
        if bad:
            return bad
        last = (m["approach"], out["result"])
    if not (cur["interest"] >= 4 or cur["patience"] == 0):
        bad.append("the scene did not go on to its end")
    bad += differ("end", row["end"], cur["interest"])
    return bad + differ("the digit in `ends`", ctx["digit"], str(cur["interest"]))


def play_one(way, token, ask, probe, rng):
    """One scene played by this file's own engine, as a line of play.jsonl."""
    a, b = rng.sample(ASKING, 2)
    scene = band_scene(a, b)
    row, last = {"start": scene, "turns": []}, None
    while scene["interest"] < 4 and scene["patience"] > 0:
        approach, stance, find = rng.choice(may_ask(scene, way, token, last))
        move = {"id": None, "heroId": "hero-a", "approach": approach, "stance": stance, "find": find, "help": False, "claim": None,
                "token": {"id": "tk", "kind": "favour", "text": "A favour", "tags": ["honour"], "answers": None} if token and not row["turns"] else None}
        dice = {"dice": [rng.randint(1, 20), rng.randint(1, 20)], "skill": probe if approach == "probe" else ask, "total": None}
        out, scene = take_turn(scene, move, dice)
        row["turns"].append({"move": move, "dice": dice, "out": out, "after": scene})
        last = (approach, out["result"])
    return dict(row, end=scene["interest"])


def play_honest(row, ctx):
    rng = random.Random(repr((ctx["key"], row["index"])))
    while True:  # one that comes to the digit the line has
        got = play_one(ctx["way"], ctx["token"], ctx["line"]["ask"], ctx["line"]["probe"], rng)
        if ctx["digit"] not in ("0", "1", "2", "3", "4", "5") or str(got["end"]) == ctx["digit"]:
            return dict(row, **got)


def band_scene(motivation, pitfall):
    return {"id": "scn-band", "state": "live", "cast": ["npc-a"], "speaker": "npc-a", "interest": 2, "patience": 3, "flat": False, "simple": False,
            "showInterest": False, "helped": False, "facts": [], "claims": [], "turns": [],
            "objections": [{"id": "o%d" % i, "text": "No.", "tags": ["honour"], "shown": i == 1, "answered": False} for i in (1, 2)],
            "people": {"npc-a": {"name": "Wick", "archetype": "keeper", "int": 12, "trust": 0, "respect": 0, "fear": 0, "affection": 0, "suspicion": 0, "start": 0,
                                 "motivations": [{"id": "m1", "text": "x", "approach": motivation, "found": False}],
                                 "pitfalls": [{"id": "p1", "text": "y", "approach": pitfall, "found": False}], "gates": [], "reply": None}}}


def chances(dc, skill, mode):
    """How likely each margin's side is: a list of (margin, chance) over the twenty faces."""
    out = []
    for f in range(1, 21):
        ways = {"flat": 20, "advantage": 2 * f - 1, "disadvantage": 41 - 2 * f}[mode]
        out.append((f + skill - dc, ways / 400.0))
    return out


class Solver:
    """The band worked out exactly by this file's own engine: every state a scene can reach, with its chance."""

    def __init__(self):
        self.steps, self.names, self.scenes, self.odds = {}, {}, [], {}

    def at(self, scene):
        p = scene["people"]["npc-a"]
        p.update(respect=0, fear=0)  # they change no roll of a keeper's
        scene.update(turns=[], facts=[], claims=[])
        key = (scene["interest"], scene["patience"], tuple((o["shown"], o["answered"]) for o in scene["objections"]), p["trust"], p["affection"], p["suspicion"],
               p["motivations"][0]["approach"], p["motivations"][0]["found"], p["pitfalls"][0]["approach"], p["pitfalls"][0]["found"])
        key = scene["interest"] if scene["interest"] >= 4 or scene["patience"] == 0 else key  # it has stopped: only where it ended counts
        if key not in self.names:
            self.names[key] = len(self.scenes)
            self.scenes.append(scene)
        return self.names[key]

    def step(self, at, move):
        """(dc, mode, {result: next state}) of an asked (approach, stance, find)."""
        if (at, move) not in self.steps:
            scene, m = self.scenes[at], {"approach": move[0], "stance": move[1], "find": move[2]}
            _, _, dc, mode = price(scene, m)
            can = {result_of(scene, m, k) for k in (9, 0, -1, -9)}
            self.steps[at, move] = (dc, mode, m, {r: self.at(play(scene, m, r)) for r in can})
        return self.steps[at, move]

    def likely(self, scene, move, needs, mode):
        """[(result, chance)] of a move that needs this much on the die."""
        key = needs, mode, move["approach"] == "probe", move["stance"] == "guarded"
        if key not in self.odds:
            sums = {}
            for margin, p in chances(needs, 0, mode):
                r = result_of(scene, move, margin)
                sums[r] = sums.get(r, 0.0) + p
            self.odds[key] = list(sums.items())
        return self.odds[key]

    def ends(self, way, token, ask, probe):
        """({final Interest: chance}, how many rolls on average)."""
        now, done, rolls = {}, dict.fromkeys(range(6), 0.0), 0.0
        for a in ASKING:
            for b in ASKING:
                if a != b:
                    scene = band_scene(a, b)
                    if token:
                        scene = play(scene, {"approach": "appeal", "stance": "sincere", "token": {"id": "t", "kind": "favour", "text": "", "tags": ["honour"]}}, "token")
                    now[self.at(scene), None] = 0.05
        while now:
            later = {}
            for (at, last), chance in now.items():
                scene = self.scenes[at]
                if scene["interest"] >= 4 or scene["patience"] == 0:
                    done[scene["interest"]] += chance
                    continue
                rolls += chance
                moves = may_ask(scene, way, token, last)
                kinds = {}
                for m in moves:  # every approach with every stance is as likely as any other; what a Probe looks for shares its place
                    kinds.setdefault(m[:2], []).append(m)
                for group in kinds.values():
                    for m in group:
                        dc, mode, full, after = self.step(at, m)
                        share = chance / len(kinds) / len(group)
                        for r, p in self.likely(scene, full, dc - (probe if m[0] == "probe" else ask), mode):
                            key = after[r], (m[0], r) if way != "random" else None
                            later[key] = later.get(key, 0.0) + share * p
            now = later
        return done, rolls


# ---------------------------------------------------------------------------------- routes.jsonl

def views(raw):
    """The answer as sent and as a reader decodes it (JSON escapes, percent escapes), in lower case."""
    plain = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), raw)
    plain = re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": "\r"}.get(m.group(1), m.group(1)), plain, flags=re.S)
    return {raw.lower(), plain.lower(), urllib.parse.unquote_plus(plain).lower()}


def _json(raw):
    try:
        return json.loads(raw)
    except ValueError:
        return None


def dicts(v):
    """Every object in a JSON value, however deep."""
    if isinstance(v, dict):
        yield v
    for x in v.values() if isinstance(v, dict) else v if isinstance(v, list) else ():
        yield from dicts(x)


def answers_in(raw):
    """The JSON values of an answer: the whole of it, or the data of each frame of a stream."""
    whole = _json(raw)
    return [whole] if whole is not None else [d for d in (_json(line.split(":", 1)[1]) for line in raw.splitlines() if line.startswith("data:")) if d is not None]


def shape(path):
    """The contract's name for a path, or None."""
    u = urllib.parse.urlsplit(path)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(u.query, keep_blank_values=True) if k != "as"]
    p = u.path[len("/api/"):] if u.path.startswith("/api/") else ""
    kind, _, named = p.partition("/")
    word = " ".join([kind + ("/id" if named else "")] + [k + ("=" + v if k == "type" else "") for k, v in q])
    return (word if word in PATHS else None), named


def sorted_records(records, deleted):
    """(scenes, people, campaigns) of the records that stand, by id, and (scenes, people) of those the case deleted."""
    need(isinstance(records, list) and isinstance(deleted, list) and all(isinstance(r, dict) and is_text(r.get("id")) for r in records + deleted), "a record with no id")
    need(len({r["id"] for r in records + deleted}) == len(records + deleted), "a record that is there twice, or that stands and was deleted")
    crew = {i for r in records + deleted for i in listed(r.get("cast"))}
    sort = lambda r: 0 if r["id"].startswith("scn-") else 1 if r["id"] in crew or r["id"].startswith("npc-") else 2  # noqa: E731
    stand = tuple({r["id"]: r for r in records if sort(r) == n} for n in range(3))
    return stand + tuple({r["id"]: r for r in deleted if sort(r) == n} for n in range(2))


def visible(person):
    return person is not None and person.get("shown") is not False


def listed(v):
    return v if isinstance(v, list) else []


def sent_scene(s, reader, people):
    """What a phone is sent of a live scene of its table's campaign, but for updatedAt."""
    mine = lambda x: reader in HERO_OF and x.get("heroId") == HERO_OF[reader]  # noqa: E731
    speaker = (s.get("people") or {}).get(s.get("speaker")) or {}
    out = {k: s[k] for k in SCENE_TEXTS if isinstance(s.get(k), str)}
    out["cast"] = [{"name": people[i]["name"] if visible(people.get(i)) else "Someone", "speaking": i == s.get("speaker")} for i in listed(s.get("cast"))]
    if is_int(s.get("patience")) and 0 <= s["patience"] <= 5:
        out["patienceBand"] = band_of(s["patience"])
    out["objections"] = [{"text": o["text"], "answered": o.get("answered") is True} for o in listed(s.get("objections")) if o.get("shown") is True]
    out["found"] = [{"kind": kind, "approach": x["approach"], "text": x["text"]} for kind in ("motivation", "pitfall")
                    for x in listed(speaker.get(kind + "s")) if x.get("found") is True]
    out.update({k: s.get(k) is True for k in ("helped", "simple")})
    out["tokens"] = [{k: t[k] for k in ("id", "kind", "text")} for t in listed(s.get("tokens")) if mine(t)]
    out["played"] = [t["token"]["id"] for t in listed(s.get("turns")) if t.get("token") and mine(t)]
    out["heard"] = [{"id": h["id"], "what": h["what"]} for h in listed(s.get("heard")) if mine(h)]
    if s.get("showInterest") is True:
        out["interest"] = s["interest"]
    return out


def own_words(scene, reader):
    """The texts this reader's hero wrote or was handed."""
    hero = HERO_OF.get(reader)
    mine = {t.get("n"): t for t in listed(scene.get("turns")) if hero and t.get("heroId") == hero}
    words = {t["text"] for t in listed(scene.get("tokens")) if hero and t.get("heroId") == hero}
    words |= {t["token"]["text"] for t in mine.values() if t.get("token")}
    return words | {c["text"] for k in ("claims", "facts") for c in listed(scene.get(k)) if c.get("turn") in mine}


def posted_words(posted):
    """The texts of a move that a player wrote."""
    pay = (posted or {}).get("payload") or {}
    return {w for w in (pay.get("claim"), pay.get("say"), (pay.get("token") or {}).get("text")) if is_text(w)}


def own_secrets(reader, scenes, whole, people, posted, told):
    """The words of the case's records that this reader must not be sent, by the contract's rule 1: whole texts and a
    scene's id, for a line that leaves one out of its `secrets`. Short words (an archetype) are left to the line. whole
    has the ids of the scenes nobody but the DM may know of."""
    out, mine = set() if reader == "ann" else posted_words(posted), set().union(*(own_words(s, reader) for s in scenes)) | (posted_words(posted) if reader == "ann" else set())
    for s in scenes:
        every = s["id"] in whole
        words = [o["text"] for o in listed(s.get("objections")) if every or o.get("shown") is not True]
        for p in (s.get("people") or {}).values():
            words += [x["text"] for k in ("motivations", "pitfalls") for x in listed(p.get(k)) if every or x.get("found") is not True] + [g["text"] for g in listed(p.get("gates"))]
        words += [x["text"] for k in ("claims", "facts") for x in listed(s.get(k))] + ([s.get("title")] + [x["text"] for x in listed(s.get("tokens"))] if every else [])
        out |= {w for w in words if is_text(w) and " " in w.strip()} | ({s["id"]} if every else set())
    for p in people:
        out |= {p["name"]} if not visible(p) and is_text(p.get("name")) else set()
        out |= {p["notes"]} if is_text(p.get("notes")) and " " in p["notes"].strip() else set()
        out |= {x["text"] for x in dicts(p.get("social") or {}) if is_text(x.get("text")) and " " in x["text"].strip()}
    if told:  # the lines of a turn and of an end, but for the end's own id (Amendment 2, P1)
        ids = {told["turn"]["payload"]["npcId"]} | set(told["end"]["payload"]["npcIds"])
        out |= {told["turn"]["id"], told["turn"]["summary"], told["end"]["summary"]} | {p["id"] for p in people if p["id"] in ids and not visible(p)}
    return {w for w in out if " " not in w or w not in mine}


def home(scene):
    """The campaign a scene is of. A missing, null or empty one is that of a table opened for none."""
    return scene.get("campaignId") or None


def log_check(told, scene, people, campaign):
    """What Amendment 2, P1 promises of the two lines that the DM posts in the case `done`."""
    need(isinstance(told, dict) and set(told) == {"turn", "end"}, "`told` is not the two lines of the case")
    turn, end = told["turn"], told["end"]
    for line, word, fields in ((turn, "social_turn", TURN_FIELDS), (end, "social_end", END_FIELDS)):
        need(set(line) == set(LOG_FIELDS) and line["type"] == word and set(line["payload"]) == set(fields), "the line `%s` of `told` has not the fields of the contract" % word)
        need(line["characterId"] is None and home(line) == campaign and is_text(line["ts"]) and is_text(line["summary"]) and line["payload"]["sceneId"] == scene["id"], "the line `%s` of `told` is not of the case's scene" % word)
        need(is_text(line["id"]) and line["id"].startswith("ev-") and not any(i in line["id"] for i in [scene["id"]] + list(people)), "the id of the line `%s` of `told` is not one of a line, or holds another id" % word)
    a, b = turn["payload"], end["payload"]
    hidden_, known = [i for i in [a["npcId"]] + b["npcIds"] if i in people and not visible(people[i])], [i for i in b["npcIds"] if i in people and visible(people[i])]
    need(a["npcId"] in hidden_ and any(i in hidden_ for i in b["npcIds"]) and known, "`told` has not a hidden person in both lines and one who may be seen in the end's")
    need(is_int(a["dc"]) and str(int(a["dc"])) in turn["summary"], "the summary of the turn does not say the DC")
    need(b["title"] == scene["title"] and is_int(b["deal"]) and is_int(b["turns"]) and b["title"] in end["summary"] and any(people[i]["name"] in end["summary"] for i in hidden_), "the end has not the scene's title, a deal, and a summary that names somebody hidden")


def case_check(row, scenes, people, lost_scenes, lost_people):
    """What Amendment 1, Q3b to Q3f, and Amendment 2 promise of a case. Gives the ids of the table's scenes."""
    case, broken, posted, mine = row["case"], row["broken"], row["posted"], row["sceneId"]
    ready = [s for s in scenes.values() if s["state"] == "ready"]
    need(ready, "the table's `ready` scene does not stand")
    table = {i for i, s in scenes.items() if home(s) == home(ready[0])}
    count = lambda state: sum(1 for i in table if scenes[i]["state"] == state)  # noqa: E731
    need((count("live"), count("ready"), count("done"), sum(1 for i, s in scenes.items() if i not in table and s["state"] == "live")) == CASES[case]
         and len(scenes) == sum(CASES[case]), "the scenes that stand are not those of the case `%s`" % case)
    live = {i for i in table if scenes[i]["state"] == "live"}
    need(broken in live if case == "damaged" else broken is None, "`broken` is not the scene that was cut, or not null")
    need(len(lost_scenes) == (case == "removed") and len(lost_people) == (case == "gone"), "`deleted` is not what the case deletes")
    since, opened, closed = row["since"], row["opened"], row["closed"]
    need(is_int(since) and (is_int(opened) and opened > since if case in OPENED else opened is None) and (is_int(closed) and closed > opened if case in CLOSED else closed is None),
         "`since`, `opened` and `closed` do not go with the case")
    if case == "person":
        need(mine is None, "`sceneId` is there in the case `person`")
    else:
        state = {"ready": "ready", "put_back": "ready", "done": "done"}.get(case, "live")
        among = lost_scenes if case == "removed" else {i: s for i, s in scenes.items() if (i in table) == (case != "elsewhere") and s["state"] == state}
        need(is_text(mine) and mine in among and (case != "damaged" or mine == broken), "`sceneId` is not a scene that this case can have saved")
    if case == "gone":
        lost = next(iter(lost_people.values()))
        need(visible(lost), "the one who was deleted could not be seen before")
        need(lost["id"] in scenes[mine]["cast"] and any(visible(people.get(x)) for x in scenes[mine]["cast"] if x in people), "the case's scene had not the one who was deleted and another who can be seen")
    if case == "moved":
        need(isinstance(posted, dict) and is_text(posted["id"]) and posted["type"] == "social_move" and posted["characterId"] == HERO_OF["ann"] and posted["payload"]["sceneId"] in live, "`posted` is not a move of ann's in a live scene")
    else:
        need(posted is None, "`posted` is there in another case than `moved`")
    if case == "person":
        need(any(visible(p) for p in people.values()) and not all(visible(p) for p in people.values()), "nobody hidden, or nobody to be seen")
    if case == "elsewhere":
        theirs = [visible(people[i]) for i in scenes[mine]["cast"] if i in people and home(people[i]) == home(scenes[mine])]
        need(True in theirs and False in theirs, "the cast of the other campaign's scene has not one of its people who may be seen and one who is hidden")
    if case == "done":
        log_check(row["told"], scenes[mine], people, home(ready[0]))
    else:
        need(row["told"] is None, "`told` is there in another case than `done`")
    return table


def routes_check(row, S):
    reader, case = row["reader"], row["case"]
    need(reader in READERS and case in CASES, "a reader or a case the contract does not name")
    word, named = shape(row["path"])
    need(word is not None, "a path the contract does not name")
    need(("as=p-everybody" in urllib.parse.unquote(row["path"])) == (reader == "everybody"), "`as` stands in the path for everybody, and for nobody else")
    scenes, people, campaigns, lost_scenes, lost_people = sorted_records(row["records"], row["deleted"])
    table = case_check(row, scenes, people, lost_scenes, lost_people)
    dm, kind, posted = reader == "dm", word.split("/")[0].split(" ")[0], row["posted"]
    need(kind not in ("changes", "stream") or "since=%d" % row["since"] in re.split("[?&]", row["path"]), "the path does not ask from `since`")
    live = [s for i, s in scenes.items() if i in table and s["state"] == "live" and i != row["broken"]] if reader in SEATED else []
    want = {s["id"]: sent_scene(s, reader, people) for s in live}
    seen = {i: {k: p[k] for k in PERSON_SENT if k in p} for i, p in people.items() if visible(p)}
    told = [(row["opened"], row["sceneId"] if case in NAMED and reader in SEATED else None)] if case in OPENED and case != "elsewhere" else []
    told += [(row["closed"], None)] if case in CLOSED else []
    ctx = {"word": word, "kind": kind, "named": named, "dm": dm, "want": want, "seen": seen, "told": told, "scenes": scenes, "people": people, "campaigns": campaigns,
           "moves": [posted] if posted and reader in ("ann", "dm") else [], "secrets": [], "log": row["told"] if kind == "events" else None,
           "barred": [posted["id"], "social_move"] if posted and not dm and (reader, word) != ("ann", MOVES_ASKED) else []}
    need(isinstance(row["secrets"], list) and all(is_text(w) for w in row["secrets"]), "`secrets` is not a list of words")
    if not dm:
        legal = json.dumps([want, seen, ctx["moves"]], ensure_ascii=False).lower()
        whole = {i for i, s in scenes.items() if s["state"] == "ready" or i not in table} | set(lost_scenes)
        own = own_secrets(reader, list(scenes.values()) + list(lost_scenes.values()), whole, list(people.values()) + list(lost_people.values()), posted, row["told"])
        # an id the asker wrote in the path tells nothing when it is said back: rule 2 looks at such an answer (Q3a)
        ctx["secrets"] = sorted(w for w in set(row["secrets"]) | {w for w in own if w.lower() not in legal} if w.lower() != named.lower())
        need(ctx["secrets"], "no secret at all: the line could not fail")
        need(not named or kind not in ("scenes", "npcs") or isinstance(row["twin"], dict), "a path that names a scene or a person has no twin")
        due = views(routes_honest(row, ctx)["raw"])
        need(not any(w.lower() in v for w in ctx["secrets"] + ctx["barred"] for v in due), "`secrets` has a word that this answer must hold")
    return ctx


def cut(line):
    """A line of the type social_end as everybody but the DM is sent it."""
    return dict({k: line[k] for k in LOG_FIELDS[:5]}, payload={k: line["payload"][k] for k in ("sceneId", "title")})


def log_due(ctx):
    """The posted lines that this answer of the case `done` holds."""
    return [line for line in (ctx["log"]["turn"], ctx["log"]["end"]) if line["type"] in LOG_ASKED[ctx["word"]] and (ctx["dm"] or line["type"] == "social_end")]


def cut_judge(got, line):
    """An end as it is sent to a phone: the scene, the title, and nothing that says how it went."""
    title = line["payload"]["title"]
    bad = differ("the social_end line", bare(got, "summary", "sessionId", "fightId"), cut(line))
    return bad + ([] if got.get("summary") in (None, "The talk is over: %s" % title) else ["the summary of a social_end line is not made of the title alone"])


def log_judge(status, doc, ctx):
    """The five answers of /api/events in the case `done` (Amendment 2, P1)."""
    if status != 200 or not isinstance(doc, list):
        return ["the lines of the Story are not 200 and a list"]
    due, dm, types = log_due(ctx), ctx["dm"], LOG_ASKED[ctx["word"]]
    if "type=" in ctx["word"] and len(doc) != len(due):
        return ["%d lines of the type asked for and should be %d" % (len(doc), len(due))]
    bad = []
    for word in types:
        got, want = [d for d in dicts(doc) if d.get("type") == word], [d for d in due if d["type"] == word]
        if len(got) != len(want):
            bad.append("%d lines of the type %s and should be %d" % (len(got), word, len(want)))
        for g, w in zip(got, want):
            bad += differ("the %s line" % word, {k: v for k, v in g.items() if k in w}, w) if dm else cut_judge(g, w)
    return bad


def routes_honest(row, ctx):
    case, kind, named, dm = row["case"], ctx["kind"], ctx["named"], ctx["dm"]
    none = lambda i: json.dumps({"error": "no record %s" % i})  # noqa: E731
    stamped = lambda v: dict(v, updatedAt="2026-12-25T18:00:00Z")  # noqa: E731
    status, raw = 200, "{}"
    if kind in ("scenes", "npcs"):
        every = (ctx["scenes"] if kind == "scenes" else ctx["people"]) if dm else ctx["want"] if kind == "scenes" else ctx["seen"]
        if not named:
            raw = json.dumps([{"id": i} if dm and i == row["broken"] else stamped(v) for i, v in every.items()])
        elif dm and named == row["broken"]:
            status = 500
        else:
            status, raw = (200, json.dumps(stamped(every[named]))) if named in every else (404, none(named))
    elif kind in ("changes", "stream"):
        note = lambda rev, name, i=None: {"rev": rev, "kind": name, "id": i, "by": None, "at": 1766686800.5}  # noqa: E731
        notes = [note(row["since"], "pages")] + [note(rev, "scenes", i) for rev, i in ctx["told"]]
        answer = {"run": "r", "rev": 99, "gap": False}
        raw = json.dumps(dict(answer, changes=notes)) if kind == "changes" else ": keep-alive\n\n".join(
            "data: %s\n\n" % json.dumps(dict(answer, type=name, changes=some)) for name, some in (("hello", notes), ("change", [note(99, "characters")])))
    elif kind == "campaigns" and not dm:
        raw = json.dumps([bare(c, "talks") for c in ctx["campaigns"].values()])
    elif kind == "events":
        raw = json.dumps([line if dm else cut(line) for line in log_due(ctx)] if ctx["log"] else ctx["moves"] if ctx["word"] == MOVES_ASKED else [])
    twin = {"status": 404, "raw": none("scn-nobody" if kind == "scenes" else "npc-nobody")} if named else row.get("twin")
    return dict(row, status=status, raw=raw, twin=twin)


def routes_null(row, ctx):
    """A server that knows of no rule for a scene: every reader is sent everything (and the DM of such an app nothing)."""
    return dict(row, status=200, raw="[]" if ctx["dm"] else json.dumps(ctx["secrets"]))


def routes_wrong(row, ctx):
    out = routes_honest(row, ctx)
    return dict(out, status=None) if ctx["dm"] else dict(out, raw=out["raw"] + ctx["secrets"][-1].upper())


def record_judge(what, got, want, loose=()):
    """One record as it is sent: every field that is due and no other; updatedAt is the server's own stamp (Q3e)."""
    if not isinstance(got, dict):
        return ["%s is not sent as an object" % what]
    bad = differ(what, bare(got, "updatedAt", *loose), bare(want, "updatedAt", *loose))
    return bad + ([] if is_text(got.get("updatedAt")) else ["%s.updatedAt is not a text that says something" % what])


def list_judge(what, status, doc, due, broken=None, loose=()):
    """A list that holds each of due once, and nothing else. Of the broken scene only the id is looked at."""
    if status != 200 or not isinstance(doc, list) or not all(isinstance(x, dict) for x in doc):
        return ["a list of %ss is not 200 and a list" % what]
    ids = [x.get("id") for x in doc]
    bad = ["a %s that must be sent is not: %s" % (what, i) for i in due if i not in ids] + (["a %s is sent twice" % what] if len(set(map(str, ids))) != len(ids) else [])
    for x in doc:
        if x.get("id") not in due:
            bad.append("a %s is sent that must not be, or that is not among the line's records: %s" % (what, _show(x.get("id"))))
        elif x["id"] != broken:
            bad += record_judge(what, x, due[x["id"]], loose)
    return bad


def frames_of(kind, raw):
    """(the answers of /api/changes or /api/stream, what is not in the contract's form)."""
    if kind == "changes":
        docs = [_json(raw)]
    else:
        docs = [_json(line[len("data:"):]) for line in raw.splitlines() if line.startswith("data:")]
        if not docs or [d.get("type") if isinstance(d, dict) else None for d in docs] != ["hello"] + ["change"] * (len(docs) - 1):
            return [], ["the stream is not a `hello` and then a `change` each time"]
    for d in docs:
        if not isinstance(d, dict) or not isinstance(d.get("changes"), list) or not all(
                isinstance(n, dict) and is_int(n.get("rev")) and is_text(n.get("kind")) and (n.get("id") is None or isinstance(n["id"], str)) for n in d["changes"]):
            return [], ["the notices are not in the contract's form"]
    return docs, []


def notices_judge(row, ctx):
    """The notices of the kind `scenes`: these, at these revisions, and no other (Q3b)."""
    docs, bad = frames_of(ctx["kind"], row["raw"])
    if bad or row["status"] != 200:
        return bad or differ("status", row["status"], 200)
    got = sorted(((n["rev"], n.get("id")) for d in docs for n in d["changes"] if n["kind"] == "scenes"), key=lambda x: x[0])
    if [r for r, _ in got] != [r for r, _ in ctx["told"]]:
        bad.append("notices of the kind `scenes` at %s and should be at %s" % ([r for r, _ in got], [r for r, _ in ctx["told"]]))
    else:
        bad += ["the notice at %d names %s and should name %s" % (rev, _show(i), _show(due)) for (rev, i), (_, due) in zip(got, ctx["told"]) if i != due]
    last = max((n["rev"] for n in docs[-1]["changes"]), default=0)
    if ctx["kind"] == "stream" and (len(docs) < 2 or last <= max(v for v in (row["since"], row["opened"], row["closed"]) if v is not None)):
        bad.append("the stream was not read up to the change after the case: what it said last is not known")
    return bad


def moves_judge(status, doc, due):
    """The answer to who asks for the `social_move` lines (Q3f)."""
    if status != 200 or not isinstance(doc, list):
        return ["the lines asked for by their type are not 200 and a list"]
    got = [d for d in dicts(doc) if d.get("type") == "social_move"]
    if len(got) != len(due):
        return ["%d lines of the type social_move and should be %d" % (len(got), len(due))]
    bad = []
    for g, d in zip(got, due):
        bad += [b for k in ("id", "characterId") for b in differ("the move's %s" % k, g.get(k), d[k])]
        bad += [b for k, v in d["payload"].items() for b in differ("the move's payload.%s" % k, (g.get("payload") or {}).get(k), v)]
    return bad


def routes_judge(row, ctx):
    status, raw, kind, named, reader = row["status"], row["raw"], ctx["kind"], ctx["named"], row["reader"]
    if not isinstance(raw, str) or not is_int(status):
        return ["status or raw is not in the contract's form"]
    doc = _json(raw)
    if ctx["dm"]:
        if kind in ("scenes", "npcs"):
            every, what = (ctx["scenes"], "scene") if kind == "scenes" else (ctx["people"], "person")
            if not named:
                return list_judge(what, status, doc, every, row["broken"])
            if named not in every or named == row["broken"]:
                return differ("status", status, 404 if named not in every else 500)
            return differ("status", status, 200) or record_judge(what, doc, every[named])
        if ctx["log"]:
            return log_judge(status, doc, ctx)
        if ctx["word"] == MOVES_ASKED and row["case"] == "moved":
            return moves_judge(status, doc, ctx["moves"])
        if kind == "events" and row["case"] == "put_back" and any(d.get("type") == "social_end" for d in dicts(doc)):
            return ["the log says that a talk is over which was put back"]
        return differ("status", status, 200) + (frames_of(kind, raw)[1] if kind in ("changes", "stream") else [] if doc is not None else ["the DM's answer is not JSON"])
    seen = views(raw)
    bad = ["%s is sent %s" % (reader, _show(w)) for w in ctx["secrets"] if any(w.lower() in v for v in seen)]
    bad += ["%s is told of the move that was posted: %s" % (reader, w) for w in ctx["barred"] if any(w.lower() in v for v in seen)]
    if kind in ("scenes", "npcs"):
        due, what, loose = (ctx["want"], "scene", ()) if kind == "scenes" else (ctx["seen"], "person", ("portrait",))  # the server may send a picture as a link
        if kind == "npcs":
            bad += ["a person is sent with a `portrait` nobody saved"] * any("portrait" in d and "portrait" not in ctx["people"].get(d.get("id"), {}) for d in dicts(doc))
        if not named:
            return bad + list_judge(what, status, doc, due, None, loose)
        if named in due:
            return bad + (differ("status", status, 200) or record_judge(what, doc, due[named], loose))
        twin, form = row["twin"], named[:4]
        same_word = lambda t: re.sub(re.escape(form) + r"[A-Za-z0-9_-]+", "<id>", t.replace(named, form + "x"))  # noqa: E731
        bad += differ("status (beside an id that is nobody's)", status, twin["status"])
        if same_word(raw) != same_word(twin["raw"]):
            bad.append("the answer is not the one for an id that is nobody's")
    elif kind in ("changes", "stream"):
        bad += notices_judge(row, ctx)
    elif kind == "campaigns":
        docs = [d for a in answers_in(raw) for d in dicts(a)]
        bad += ["a campaign is sent with `talks`"] if any("talks" in d for d in docs) else []
        ids = set(ctx["scenes"]) | {i for c in ctx["campaigns"].values() for v in (c.get("talks") or {}).values() for i in listed(v)}
        bad += ["a campaign names a scene: %s" % i for i in sorted(ids) if i.lower() in raw.lower()]
    elif ctx["log"]:
        bad += log_judge(status, doc, ctx)
    elif ctx["word"] == MOVES_ASKED:
        bad += moves_judge(status, doc, ctx["moves"])
    for e in (d for a in answers_in(raw) for d in dicts(a) if d.get("type") in SOCIAL_TYPES):
        word = e["type"]
        if word == "social_turn":
            bad.append("a social_turn line is sent")
        elif word == "social_move" and ctx["word"] != MOVES_ASKED:
            bad.append("a social_move line is sent to who did not ask for it")
        elif word == "social_end":
            bad += cut_judge(e, row["told"]["end"]) if row["told"] else ["a social_end line is sent that nobody posted"]
    return bad


def routes_tags(row, ctx):
    reader, case, word = row["reader"], row["case"], ctx["word"]
    T = [("case", case), ("path", reader, word)]
    shows = {"scenes/id": ctx["named"] == row["broken"] if case == "damaged" else ctx["named"] in [r["id"] for r in row["deleted"]], "npcs/id": not visible(ctx["people"].get(ctx["named"]))}
    T += [("must", case, word, reader)] * ((case, word, reader) in MUST and shows.get(word, True))
    T += [("log", word, reader)] * (case == "done" and word in LOG_ASKED and word != MOVES_ASKED)
    who = reader if word != "npcs/id" else "%s, of one %s" % (reader, "to be seen" if ctx["named"] in ctx["seen"] else "who is hidden")
    far = ctx["people"].get(ctx["named"], {}).get("campaignId") == home(ctx["scenes"].get(row["sceneId"]) or {})
    T += [("must too", case, word, who)] * ((case, word, who) in MUST_TOO and (word != "npcs/id" or far))
    if ctx["dm"]:
        return T
    T += [("far", reader)] * (case == "elsewhere" and word == "npcs")
    T.append("routes: not the DM's")
    T += [("told", reader, ctx["kind"], case)] * (ctx["kind"] in ("changes", "stream") and case in TOLD_CASES)
    scenes = list(ctx["scenes"].values())
    show = [s.get("showInterest") for s in scenes if s["state"] == "live"]
    T += ["routes: showInterest is true"] * any(v is True for v in show) + ["routes: showInterest is false"] * any(v is False for v in show)
    T += ["routes: showInterest is the text \"true\""] * any(v == "true" for v in show)
    for s in scenes:
        shown = [o.get("shown") is True for o in listed(s.get("objections"))]
        told = {x["text"] for k in ("claims", "facts") for x in listed(s.get(k))}
        by = {x.get("heroId") for x in listed(s.get("turns")) if x.get("token")}
        mine = HERO_OF.get(reader)
        T += ["routes: an objection not shown before one that is"] * (True in shown and False in shown[:len(shown) - shown[::-1].index(True)])
        T += ["routes: the reader's own words are a claim or a fact"] * bool(told & own_words(s, reader))
        if ctx["kind"] == "scenes" and s["id"] in ctx["want"] and ctx["named"] in ("", s["id"]):  # a scene stands in every case: these count where one is sent
            T += [("sends", k) for k, on in (("showInterest true", s.get("showInterest") is True), ("showInterest false", s.get("showInterest") is False), ("showInterest a text", s.get("showInterest") == "true"),
                                             ("held back before one that is said", True in shown and False in shown[:len(shown) - shown[::-1].index(True)]), ("own words", bool(told & own_words(s, reader))),
                                             ("both heroes played", mine in by and len(by) > 1)) if on]
        T += ["routes: something played"] * (mine in by) + ["routes: the same, and the other hero played too"] * (mine in by and len(by) > 1)
    T = [x for n, x in enumerate(T) if x not in T[:n]]  # a line counts once, however many of its scenes show it
    return T + ["routes: a live scene that this reader is sent"] * (ctx["kind"] == "scenes" and bool(ctx["want"]))


# ---------------------------------------------------------------------------------- posts.jsonl

def body_faults(p, S):
    """The words of the contract's table that a posted payload alone calls for."""
    out, approach, token, lean, total = set(), p.get("approach"), p.get("token"), p.get("lean"), p.get("total")
    long_ = lambda v, most: isinstance(v, str) and len(v.strip()) > most  # noqa: E731
    if approach not in APPROACHES + ("prepare",):
        out.add("approach")
    if token is None and approach == "prepare" or token is not None and not (
            isinstance(token, dict) and token.get("kind") in TOKEN_FEELS and is_text(token.get("text")) and not long_(token["text"], 200)
            and (approach != "prepare" or token["kind"] == "prep")):
        out.add("token")
    if any(long_(p.get(k), 200) for k in ("claim", "say", "from")):
        out.add("long")
    if p.get("throw") is not None and not (is_text(p["throw"]) and len(p["throw"].strip()) <= 40):
        out.add("throw")
    if approach == "prepare":
        return out
    if p.get("stance") not in STANCES:
        out.add("stance")
    if p.get("find") not in FINDS and (approach == "probe" or p.get("find") is not None):
        out.add("find")
    skills = S["skills"].get(approach)
    if skills is not None and p.get("skill") not in skills:
        out.add("skill")
    if not (is_int(p.get("bonus")) and -10 <= p["bonus"] <= 30) and not (p.get("bonus") is None and total is not None):
        out.add("bonus")
    dice = p.get("dice")
    if total is None and not (isinstance(dice, list) and len(dice) == 2 and all(is_int(d) and 1 <= d <= 20 for d in dice)):
        out.add("dice")
    if total is not None and not (is_int(total) and -10 <= total <= 60):
        out.add("total")
    if p.get("added") is not None and not (is_int(p["added"]) and -40 <= p["added"] <= 60):
        out.add("added")
    if lean is not None and not (isinstance(lean, dict) and all(isinstance(lean.get(k), list) and len(lean[k]) <= 8 and all(is_text(x) and not long_(x, 60) for x in lean[k]) for k in ("up", "down"))):
        out.add("lean")
    return out


def trimmed(v):
    return v.strip() if isinstance(v, str) else [trimmed(x) for x in v] if isinstance(v, list) else {k: trimmed(x) for k, x in v.items()} if isinstance(v, dict) else v


def posts_prepare(rows):
    """The answers to a move for a scene that is nobody's: one that is not live here is refused in the same words."""
    return [_no_ids(r["raw"]) for r in rows if isinstance(r, dict) and r.get("why") == "no_scene" and isinstance(r.get("raw"), str)]


def _no_ids(raw):
    return re.sub(r"scn-[A-Za-z0-9_-]+", "<id>", raw)


def posts_check(row, S):
    reader, why, method, body = row["reader"], row["why"], row["method"], row["body"]
    path = urllib.parse.urlsplit(row["path"]).path
    ctx = {"move": False, "raws": S.get("no_scene", []), "payload": None, "same": None, "ids": None}
    need(why in ("good",) + CASE_WHYS + BODY_WHYS or why in LINE_WHYS or why in WRITE_WHYS, "a `why` the contract does not have")
    need(reader == "unseated" if why.startswith("unseated") else reader in HERO_OF, "`why` does not go with the reader")
    if why in WRITE_WHYS:
        need(method == WRITE_WHYS[why] and re.fullmatch(r"/api/scenes/[^/]+", path) and (method == "PUT" or body is None), "the write is not the one that `why` names")
        if why in TWINNED:
            twin, at = row["twin"], len("/api/scenes/")
            need(isinstance(twin, dict) and isinstance(twin["raw"], str) and is_int(twin["status"]), "a player's write has no twin")
            other = urllib.parse.urlsplit(twin["path"]).path
            ctx["ids"] = (path[at:], other[at:])
            need(all(re.fullmatch(r"/api/scenes/scn-[^/]+", p) for p in (path, other)) and other != path and twin["path"] == row["path"].replace(path, other), "`twin` is not the same request with another id")
            need(method == "DELETE" or row["path"] == path and isinstance(body, dict) and body["id"] == path[at:] and is_text(body["title"]) and body["state"] in ("ready", "live", "done") and is_text(body["cast"][0]),
                 "the body of a PUT is not a sound scene with the id of its path")
        else:
            need(row["twin"] is None, "`twin` is there where it is null")
        return dict(ctx, status=401 if reader == "unseated" else 403, same=True)
    need(row["twin"] is None, "`twin` is there where it is null")
    need(method == "POST" and path == "/api/events" and isinstance(body, dict) and body.get("type") == LINE_WHYS.get(why, "social_move"), "the line sent is not the one that `why` names")
    if why in LINE_WHYS:
        return dict(ctx, status=403)
    faults, p = body_faults(body["payload"], S), body["payload"]
    need(why not in BODY_WHYS or why in faults, "the body has not the fault that `why` names")
    need(not faults - {why}, "the body has a fault that `why` does not name: %s" % ", ".join(sorted(faults - {why})))
    if reader in HERO_OF:
        need((body.get("characterId") == HERO_OF[reader]) == (why != "other_hero"), "`characterId` does not go with `why`")
    need(all(k in p for k in MOVE_FIELDS if k not in MAY_MISS), "a move lacks a field of the contract's payload")
    if why == "good":
        ctx["payload"] = trimmed({k: p.get(k) for k in MOVE_FIELDS})
        ctx["hero"] = body["characterId"]
    return dict(ctx, move=True, status=401 if why == "unseated" else 200 if why == "good" else 403)


def posts_honest(row, ctx):
    stored = {"type": "social_move", "characterId": ctx["hero"], "payload": ctx["payload"]} if ctx["payload"] else None
    raw = ctx["raws"][0] if row["why"] in NO_LIVE_SCENE and ctx["raws"] else "{}"
    if ctx["ids"]:
        said = '{"error": "only the DM changes %s"}'
        return dict(row, status=ctx["status"], raw=said % ctx["ids"][0], stored=None, same=True, twin=dict(row["twin"], status=ctx["status"], raw=said % ctx["ids"][1]))
    return dict(row, status=ctx["status"], raw=raw, stored=stored, same=ctx["same"])


def posts_null(row, ctx):
    return dict(row, status=200, raw="{}", stored=row["body"], same=None if row["method"] == "POST" else False)


def posts_judge(row, ctx):
    bad = differ("status", row["status"], ctx["status"]) + differ("same (the scene's file as it was)", row["same"], ctx["same"])
    if not isinstance(row["raw"], str):
        bad.append("raw is not text")
    elif ctx["ids"]:
        bad += differ("the status for an id that is nobody's", row["twin"]["status"], ctx["status"])
        if row["raw"].replace(ctx["ids"][0], "<id>") != row["twin"]["raw"].replace(ctx["ids"][1], "<id>"):
            bad.append("a player's %s is refused in other words than for an id that is nobody's" % row["method"])
    if ctx["payload"] is None:
        bad += [] if row["stored"] is None else ["a refused line is in the log"]
        if row["why"] in NO_LIVE_SCENE[:2] and ctx["raws"] and _no_ids(row["raw"]) not in ctx["raws"]:
            bad.append("a scene that is not live is refused in other words than one that is nobody's")
        return bad
    got = row["stored"]
    if not isinstance(got, dict):
        return bad + ["a good move is not in the log"]
    bad += differ("stored.type", got.get("type"), "social_move") + differ("stored.characterId", got.get("characterId"), ctx["hero"])
    want, pay = ctx["payload"], dict(got["payload"])
    for k in ("claim", "say", "from"):  # a blank text is "" as trimmed, or nothing
        pay[k] = None if want[k] == "" and pay.get(k) == "" else pay.get(k)
        want = dict(want, **{k: want[k] or None})
    if isinstance(want["token"], dict) and isinstance(pay["token"], dict):  # its id, kind and text; whether more of what was sent is kept the contract does not say
        bad += ["stored.payload.token has a field nobody sent: `%s`" % k for k in sorted(set(pay["token"]) - set(want["token"]))]
        want, pay = (dict(v, token={k: v["token"].get(k) for k in ("id", "kind", "text")}) for v in (want, pay))
    return bad + differ("stored.payload", pay, want)


def posts_tags(row, ctx):
    p, why, reader = ctx["payload"], row["why"], row["reader"]
    T = [("sent by", why, reader)] * (reader in HERO_OF)
    if p is None:
        return T + [("why", why)] + [("first why", why)] * (why in FIRST_WHYS)
    return T + ["posts: good"] + ["posts: good, with added, from and lean"] * all(p[k] is not None for k in ("added", "from", "lean"))


# ---------------------------------------------------------------------------------- opens.jsonl

def with_found(entries):
    return [dict(x, found=x.get("found") is True) for x in entries]


def open_person(record, S):
    social = record.get("social") or {}
    kind = social.get("archetype") if social.get("archetype") in ARCHETYPES else "keeper"
    fills = S["fills"][kind]
    motivations = with_found(copied(social.get("motivations") or fills["motivations"]))
    pitfalls = with_found(copied(social.get("pitfalls") or fills["pitfalls"]))
    asks = {m["approach"] for m in motivations}
    start = held(record.get("disposition") or 0, -5, 5)
    trust = held(start - (social.get("affection") or 0), -5, 5)
    has = lambda k, other: other if social.get(k) is None else social[k]  # noqa: E731
    return {"name": record.get("name"), "archetype": kind, "int": has("int", 10), "trust": trust, "respect": has("respect", 0), "fear": has("fear", 0),
            "affection": start - trust, "suspicion": has("suspicion", 0), "start": start, "motivations": motivations,
            "pitfalls": [p for p in pitfalls if p["approach"] not in asks], "gates": [dict(g, open=False) for g in copied(social.get("gates") or [])], "reply": None}


def marked(o):
    return dict(o, shown=o.get("shown") is True, answered=o.get("answered") is True)


def opens_check(row, S):
    s, persons = row["scene"], row["persons"]
    need(isinstance(persons, dict) and isinstance(s["cast"], list) and s["cast"] and s["speaker"] in s["cast"], "the cast or the persons are not in the contract's form")
    need("before" not in s, "the scene of a case holds a `before`")
    there = [i for i in s["cast"] if persons.get(i) is not None]
    word = "not_ready" if s["state"] != "ready" else "nobody" if not there else None
    if word:
        return {"refused": word, "after": s, "there": there}
    speaker = s["speaker"] if s["speaker"] in there else there[0]
    people = {i: open_person(persons[i], S) for i in there}
    objections = [] if s["simple"] else [marked(o) for o in copied(s.get("objections") or S["fills"][people[speaker]["archetype"]]["objections"])]
    if objections and not any(o["shown"] for o in objections):
        objections[0]["shown"] = True
    after = dict(s, state="live", cast=there, speaker=speaker, people=people, objections=objections)
    if s["simple"]:
        after.update(interest=3, patience=1)
    return {"refused": None, "after": after, "there": there, "fills": S["fills"]}


def opens_judge(row, ctx):
    bad, got, want = differ("refused", row["refused"], ctx["refused"]), row["after"], ctx["after"]
    if ctx["refused"]:
        return bad + differ("after a refusal, the scene", got, want)
    for k in ("state", "cast", "speaker", "interest", "patience"):
        bad += differ("after." + k, got.get(k), want[k])
    bad += differ("after.objections", [marked(o) for o in got["objections"]], want["objections"])
    bad += differ("who is in after.people", sorted(got["people"]), sorted(want["people"]))
    for i, p in want["people"].items():
        if i in got["people"]:
            bad += differ("after.people.%s" % i, dict(got["people"][i], reply=got["people"][i].get("reply")), p)
    return bad


def opens_tags(row, ctx):
    s, persons = row["scene"], row["persons"]
    if s["state"] != "ready":
        return []
    missing = len(s["cast"]) - len(ctx["there"])
    T = ["opens: one of the cast is missing"] * (missing > 0 and bool(ctx["there"])) + ["opens: all of them are missing"] * (not ctx["there"])
    T += [("archetype", k) for k in {ctx["after"]["people"][i]["archetype"] for i in ctx["there"]}]
    stored = [persons[i]["social"] for i in ctx["there"] if persons[i].get("social")]
    out = [i for i in ctx["there"] if (persons[i].get("social") or {}).get("pitfalls") and len(persons[i]["social"]["pitfalls"]) > len(ctx["after"]["people"][i]["pitfalls"])]
    T += ["opens: a stored `social`"] * bool(stored) + ["opens: a pitfall to leave out"] * bool(out)
    T += ["opens: the same, and none is left"] * any(not ctx["after"]["people"][i]["pitfalls"] for i in out)
    T += ["opens: a pitfall left out, and the archetype's own is not filled in"] * any(not ctx["after"]["people"][i]["pitfalls"] and any(
        p["approach"] not in {m["approach"] for m in ctx["after"]["people"][i]["motivations"]} for p in ctx["fills"][ctx["after"]["people"][i]["archetype"]]["pitfalls"]) for i in out)
    return T + ["opens: an entry stored as found"] * any(x.get("found") for p in stored for k in ("motivations", "pitfalls") for x in p.get(k) or [])


# ---------------------------------------------------------------------------------- ends.jsonl

def settle(record, scene, npc, by):
    """What settlePerson makes of a record, by rule 5."""
    r, p = copied(record), scene["people"][npc]
    talks = list((r.get("social") or {}).get("talks") or [])
    if any(t["id"] == scene["id"] for t in talks):
        return r
    d = r.get("disposition") or 0
    if by:
        r["disposition"] = max(d, min(5, d + 1)) if by > 0 else min(d, max(-5, d - 1))
    social = r["social"] = r.get("social") or {}
    if not any(t["at"] > scene["liveAt"] for t in talks):
        social.update({k: p[k] for k in AXES + ("suspicion",)})
    for k in ("motivations", "pitfalls"):
        if social.get(k):
            found = {x["id"] for x in p[k] if x["found"]}
            social[k] = [dict(x, found=True) if x["id"] in found else x for x in social[k]]
        elif any(x["found"] for x in p[k]):
            social[k] = copied(p[k])
    social["talks"] = (talks + [{"id": scene["id"], "at": scene["liveAt"]}])[-20:]
    return r


def plain_record(r):
    """A record with `found` false where it is not said, and an empty list where there is none."""
    if not isinstance(r, dict) or not isinstance(r.get("social"), dict):
        return r
    social = dict(r["social"])
    for k in ("motivations", "pitfalls"):
        social[k] = with_found(social.get(k) or [])
    return dict(r, social=social)


def ends_check(row, S):
    s, deal, persons = scene_check(row["scene"]), row["deal"], row["persons"]
    need(row["how"] in ("over", "stopped") and (deal is None or is_int(deal) and 0 <= deal <= 5) and is_text(s.get("liveAt")) and isinstance(row["who"], str), "how, deal, who or liveAt is not in the contract's form")
    deal = int(deal) if deal is not None else s["interest"] if not s["simple"] else 4 if s["interest"] >= 4 else 1
    by = {}
    for i in s["cast"]:
        moved = warmth(s["people"][i]) - s["people"][i]["start"]
        by[i] = 1 if moved >= 2 else -1 if moved <= -2 else {0: -1, 5: 1}.get(deal, 0) if i == s["speaker"] else 0
    name = DEAL_IDS[deal]
    step = {0: -1, 4: 1, 5: 1}.get(deal)
    out = {"refused": None, "scene": dict(s, state="done", end={"how": row["how"], "deal": deal, "id": name}), "by": by,
           "faction": {"id": row["faction"], "by": step} if row["faction"] and step else None,
           "rumour": pick(stream(s["id"] + ":end", "rumour"), S["rumours"][name]).replace("{who}", row["who"])}
    after = {i: settle(persons[i], s, i, by[i]) for i in s["cast"] if persons.get(i) is not None}
    later, L, who = None, row["later"], s["speaker"]
    need(L is None or who in after, "`later` is there, and the speaker is not among the persons")
    if L is not None:
        scene_check(L["scene"], "done")
        need( L["scene"]["speaker"] == who and L["scene"]["id"] != s["id"] and L["scene"]["liveAt"] > s["liveAt"] and L["by"] in (-1, 0, 1), "`later` is not a later talk with the same speaker")
        second = settle(after[who], L["scene"], who, L["by"])
        later = {"after": second, "again": second, "late": settle(settle(persons[who], L["scene"], who, L["by"]), s, who, by[who])}
    return {"out": out, "after": after, "later": later, "open": [{"kind": "rumour", "key": "rumour:" + s["id"]}]}


def ends_honest(row, ctx):
    return dict(row, out=ctx["out"], after=ctx["after"], twice=ctx["after"], again=dict(ctx["out"], refused="not_live"), open=ctx["open"],
                later=dict(row["later"], **ctx["later"]) if ctx["later"] else None)


def ends_null(row, ctx):
    here = {i: row["persons"][i] for i in ctx["after"]}
    return dict(row, out=dict(ctx["out"], scene=row["scene"], by=dict.fromkeys(ctx["out"]["by"], 0), faction=None, rumour=""), after=here, twice=here, again={"refused": None}, open=[])


def ends_judge(row, ctx):
    out, want = row["out"], ctx["out"]
    bad = [b for k in ("refused", "by", "faction", "rumour") for b in differ("out." + k, out[k], want[k])]
    bad += differ("out.scene", bare(out["scene"], "before"), bare(want["scene"], "before"))
    people = lambda v: {i: plain_record(r) for i, r in v.items() if r is not None}  # noqa: E731
    bad += differ("after", people(row["after"]), people(ctx["after"])) + differ("twice", people(row["twice"]), people(ctx["after"]))
    bad += differ("again.refused", row["again"]["refused"], "not_live")
    bad += differ("open", row["open"], ctx["open"])
    for k in ("after", "again", "late") if ctx["later"] else ():
        bad += differ("later." + k, plain_record(row["later"][k]), plain_record(ctx["later"][k]))
    return bad


def ends_tags(row, ctx):
    s, by, persons = row["scene"], ctx["out"]["by"], row["persons"]
    deal, here = ctx["out"]["scene"]["end"]["deal"], [i for i in s["cast"] if i in ctx["after"]]
    T = [("deal", deal)] + ["ends: " + name for on, name in (
        (row["deal"] is not None and row["deal"] != s["interest"], "`deal` is not the Interest"),
        (s["simple"] and row["deal"] is None and s["interest"] < 4, "simple, lost, no deal given"), (s["simple"] and row["deal"] is None and s["interest"] >= 4, "simple, won, no deal given"),
        (row["faction"], "a faction"), (-1 in by.values(), "regard goes down"), (1 in by.values(), "regard goes up"), (len(here) < len(s["cast"]), "a missing person"),
        (any(abs(persons[i].get("disposition") or 0) >= 5 for i in here), "a disposition at an end or beyond"), (row["later"], "later")) if on]
    new = [i for i in here if not persons[i].get("social")]
    T += ["ends: a person with no `social`"] * bool(new)
    T += ["ends: the same, with something found"] * any(x["found"] for i in new for k in ("motivations", "pitfalls") for x in s["people"][i][k])
    social = lambda i: persons[i].get("social") or {}  # noqa: E731
    T += ["ends: a pitfall that was left out"] * any({x["id"] for x in social(i).get("pitfalls") or []} - {x["id"] for x in s["people"][i]["pitfalls"]} for i in here)
    T += ["ends: a talk written late"] * any(any(t["at"] > s["liveAt"] for t in social(i).get("talks") or []) and s["id"] not in [t["id"] for t in social(i)["talks"]] for i in here)
    return T + ["ends: the scene's id is in `talks`, with another after it"] * any(s["id"] in [t["id"] for t in (social(i).get("talks") or [])[:-1]] for i in here)


# ---------------------------------------------------------------------------------- the one grading path

def _key(*parts):
    return json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)


KINDS = {
    "turns.jsonl": dict(check=turns_check, judge=turns_judge, honest=turns_honest, null=turns_null, wrong=turns_wrong, tags=turns_tags,
                        key=lambda r: _key(r["scene"], r["move"], r["dice"])),
    "simple.jsonl": dict(check=simple_check, judge=lambda r, c: differ("wins", r["wins"], c["wins"]), honest=lambda r, c: dict(r, wins=c["wins"]),
                         null=lambda r, c: dict(r, wins=0), wrong=lambda r, c: dict(r, wins=c["wins"] + 1), tags=simple_tags,
                         key=lambda r: _key(r["scene"], r["skill"], r["help"], r["lean"])),
    "hands.jsonl": dict(check=hands_check, judge=hands_judge, honest=lambda r, c: dict(r, steps=c["want"]),
                        null=lambda r, c: dict(r, steps=[{"ask": x["ask"], "refused": None, "after": r["scene"]} for x in r["steps"]]),
                        wrong=lambda r, c: dict(r, steps=[dict(w, refused="no") for w in c["want"]]), tags=lambda r, c: c["tags"],
                        key=lambda r: _key(r["scene"], [x["ask"] for x in r["steps"]])),
    CATCH: dict(check=hands_check, judge=lambda r, c: hands_judge(r, c, True), honest=lambda r, c: dict(r, steps=c["want"]),
                null=lambda r, c: dict(r, steps=[{"ask": x["ask"], "refused": None, "after": r["scene"]} for x in r["steps"]]), wrong=lambda r, c: dict(r, steps=[dict(w, refused="no") for w in c["want"]]),
                tags=lambda r, c: c["tags"], key=lambda r: _key(r["scene"], [x["ask"] for x in r["steps"]])),
    "hand.jsonl": dict(check=hand_check, judge=lambda r, c: differ("tokens", r["tokens"], c["want"]), honest=lambda r, c: dict(r, tokens=c["want"]),
                       null=lambda r, c: dict(r, tokens=[]), wrong=lambda r, c: dict(r, tokens=c["want"] + [{"id": "x"}]), tags=lambda r, c: c["tags"],
                       key=lambda r: _key(r["heroId"], r["events"], r["pages"], r["given"], r["played"])),
    "tokens.jsonl": dict(check=tokens_check, judge=tokens_judge, honest=tokens_honest, null=tokens_null,
                         wrong=lambda r, c: dict(tokens_honest(r, c), result="won"), tags=tokens_tags, key=lambda r: _key(r["kind"], r["text"], r["scene"])),
    "replies.jsonl": dict(check=replies_check, judge=replies_judge, honest=replies_honest, null=lambda r, c: dict(r, ranked=[{"move": "stall", "score": 0}], strongest="none", cue=""),
                          wrong=lambda r, c: dict(replies_honest(r, c), ranked=c["ranked"][::-1]), tags=replies_tags, key=lambda r: _key(r["scene"], r["npcId"], r["seed"])),
    "band.jsonl": dict(check=band_check, judge=band_judge, honest=band_honest, null=band_null, wrong=lambda r, c: dict(band_honest(r, c), rolls=7 * BAND_N),
                       tags=lambda r, c: [("line",) + c["key"]], key=lambda r: _key(*band_key(r))),
    "play.jsonl": dict(check=play_check, judge=play_judge, honest=play_honest, null=lambda r, c: dict(r, start=band_scene("appeal", "threaten"), turns=[], end=2),
                       wrong=lambda r, c: dict(play_honest(r, c), end=6), tags=lambda r, c: [("scene",) + c["key"] + (r["index"],)], key=lambda r: _key(r["band"], r["index"])),
    "routes.jsonl": dict(check=routes_check, judge=routes_judge, honest=routes_honest, null=routes_null, wrong=routes_wrong, tags=routes_tags,
                         key=lambda r: _key(r["reader"], r["path"], r["case"])),
    "posts.jsonl": dict(check=posts_check, judge=posts_judge, honest=posts_honest, null=posts_null, wrong=lambda r, c: dict(posts_honest(r, c), status=500), tags=posts_tags,
                        key=lambda r: _key(r["reader"], r["method"], r["path"], r["body"])),
    "opens.jsonl": dict(check=opens_check, judge=opens_judge, honest=lambda r, c: dict(r, refused=c["refused"], after=c["after"]), null=lambda r, c: dict(r, refused=None, after=r["scene"]),
                        wrong=lambda r, c: dict(r, refused="no", after=c["after"]), tags=opens_tags, key=lambda r: _key(r["scene"], r["persons"])),
    "ends.jsonl": dict(check=ends_check, judge=ends_judge, honest=ends_honest, null=ends_null, wrong=lambda r, c: dict(ends_honest(r, c), again={"refused": None}), tags=ends_tags,
                       key=lambda r: _key(r["scene"], r["how"], r["deal"], r["faction"], r["persons"])),
}
SLIPS = (KeyError, TypeError, AttributeError, IndexError, ValueError)
ROWS_OF = {"hands.jsonl": has_steps(False), CATCH: has_steps(True)}


def _app_failed(row):
    return ["the app failed on this case: %s" % (row[APP_ERROR],)] if row.get(APP_ERROR) is not None else []


def judged(kind, row, ctx):
    """The one grading function: the reasons a line's answers are wrong (none: right). The app's answer, the null,
    the honest key and the corrupted key all go through it."""
    failed = _app_failed(row)
    try:
        return failed + list(kind["judge"](row, ctx))
    except SLIPS as e:
        return failed + ["an answer is not in the contract's form (%s: %s)" % (type(e).__name__, e)]


def prepared(name, rows, band_rows, S):
    """What a line's truth needs of the lines beside it."""
    if name == "band.jsonl":
        return dict(S, wins=band_prepare(rows))
    if name == "play.jsonl":
        return dict(S, band={r["id"]: r for r in band_rows if isinstance(r, dict) and is_text(r.get("id"))})
    if name == "posts.jsonl":
        return dict(S, no_scene=posts_prepare(rows))
    return S


def grade_row(name, row, n, S):
    """One line judged, as a unit; its `case` is the key by which two lines are the same unit."""
    kind = KINDS[name]
    rid = row.get("id") if isinstance(row, dict) else None
    rid = rid if isinstance(rid, str) else "line %d" % (n + 1)
    u = {"id": rid, "req": REQ_OF[name], "state": "graded", "bad": [], "null_right": False, "tags": [], "selfcheck": [], "copies": 1,
         "failed": isinstance(row, dict) and row.get(APP_ERROR) is not None}
    key = None
    try:
        if not isinstance(row, dict):
            raise BadInput("the line is not a JSON object")
        key = kind["key"](row)
        ctx = kind["check"](row, S)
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
        off = judged(kind, kind["honest"](case, ctx), dict(ctx, others={}) if name == "band.jsonl" else ctx)
        if off:
            u["selfcheck"].append("%s %s: this lane's honest answer was judged wrong (%s)" % (name, rid, off[0]))
        if not judged(kind, kind["wrong"](case, ctx), ctx):
            u["selfcheck"].append("%s %s: a corrupted answer was judged right" % (name, rid))
        try:
            u["tags"] = [t for t in kind["tags"](row, ctx) if t]
        except SLIPS:
            u["tags"] = []
        if not u["null_right"]:
            u["tags"] = u["tags"] + ["%s: units the null gets wrong" % name.split(".")[0]]
    u["case"] = _key("no key", n) if key is None else key
    return u


def grade_file(name, rows, band_rows, S):
    """Every distinct unit of one file, judged: (units by key, the keys in order)."""
    units, order = {}, []
    S = prepared(name, rows, band_rows, S)
    for n, row in enumerate(rows):
        if name in ROWS_OF and not ROWS_OF[name](row):
            continue
        u = grade_row(name, row, n, S)
        key = u["case"]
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


def grade_files(files, S):
    rows = lambda name: files.get(name, {}).get("rows") or []  # noqa: E731
    return {name: grade_file(name, rows(SOURCE.get(name, name)), rows("band.jsonl"), S) for name in VIEWS}


EVERY_TAG = "tokens: every tag of the file in four lines"


def coverage_counts(graded, S):
    out = {}
    for line in COVERAGE:
        name = line.split(":", 1)[0] + ".jsonl"
        units = dict(graded[CATCH][0], **graded[name][0]) if name == SOURCE[CATCH] else graded[name][0]  # a line with nothing but a `catch` shows a step too
        tags = [t for u in units.values() if u["state"] == "graded" for t in u["tags"]]
        if line in COVER_KINDS:
            family, least = COVER_KINDS[line]
            seen = {}
            for t in tags:
                if isinstance(t, tuple) and t[0] == family:
                    seen[t] = seen.get(t, 0) + 1
            out[line] = sum(1 for v in seen.values() if v >= least)
        elif line == EVERY_TAG:
            out[line] = int(all(tags.count(("tag", t)) >= 4 for t, _ in S["tags"]))
        else:
            out[line] = tags.count(line)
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
    for name in VIEWS:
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
                t["wrong_ids"].append("%s %s: %s" % (SOURCE.get(name, name), u["id"], u["bad"][0]))
    return table


# ---------------------------------------------------------------------------------- collect

def _run_command(folder, root, extra_env):
    env = dict(os.environ, GYM_RUN_DIR=folder, **extra_env)
    try:
        r = subprocess.run(list(COLLECT), cwd=root, env=env, capture_output=True, text=True, timeout=COLLECT_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as e:
        return {"error": "%s: %s" % (type(e).__name__, e)}
    with open(folder + ".log", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(r.stdout + r.stderr)
    return {"exit": r.returncode}


def collect(run_dir, root, mode):
    """Run the contract's command into an empty folder of run_dir, then once per break switch into another (the controls
    that must fail). Returns the facts the runner keeps in its manifest. Writes nothing outside run_dir."""
    facts = {"stand_in": False, "command": list(COLLECT), "break_env": os.environ.get(BREAK_ENV) or None, "breaks": {}}
    try:
        shutil.copyfile(os.path.join(root, SOCIAL), os.path.join(run_dir, SOCIAL_COPY))
    except OSError as e:
        facts["social"] = "%s: %s" % (type(e).__name__, e)
    for word in (None,) + tuple(BREAKS):
        folder = os.path.join(os.path.abspath(run_dir), SOUND_DIR if word is None else BREAK_DIR % word)
        os.makedirs(folder)
        f = _run_command(folder, root, {} if word is None else {BREAK_ENV: word})
        facts.update(f) if word is None else facts["breaks"].update({word: f})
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
    run = dict(_read_folder(os.path.join(run_dir, SOUND_DIR)), dir=run_dir, manifest=manifest if isinstance(manifest, dict) else {}, breaks={})
    for word in BREAKS:
        sub = os.path.join(run_dir, BREAK_DIR % word)
        run["breaks"][word] = _read_folder(sub) if os.path.isdir(sub) else None
    return run


def _worked_scene():
    """The contract's worked example, typed by hand."""
    s = band_scene("appeal", "bargain")
    s.update(id="scn-a1", interest=2, patience=3)
    s["people"]["npc-a"].update(archetype="oathkeeper", int=16, trust=1, respect=2)
    s["people"]["npc-a"]["motivations"][0]["found"] = True
    s["objections"][0]["tags"] = ["honour", "duty"]
    return s


def static_selfcheck():
    """The judge on the contract's first worked line, typed here by hand: right as it stands, wrong with one number off."""
    before, kind = _worked_scene(), KINDS["turns.jsonl"]
    after = copied(before)
    after.update(interest=4, patience=2, turns=[{"n": 1, "heroId": "hero-a", "approach": "appeal", "stance": "pressing", "result": "won5", "dc": 13, "total": 18, "token": None, "moveId": "ev-1",
                                                "replies": {"npc-a": {"move": "agree", "cue": "Look. Says, close."}}}])
    after["people"]["npc-a"].update(affection=1, reply="agree")
    after["objections"][0]["answered"] = after["objections"][1]["shown"] = True
    parts = [{"why": "objection", "by": 2}, {"why": "motivation", "by": -5}]
    words = {"looks": dict.fromkeys(STRONGEST, ["Look"]), "says": dict.fromkeys(REPLIES, ["says"]), "closes": dict.fromkeys(("plenty", "thin", "last"), ["close"])}
    row = {"scene": before, "move": {"id": "ev-1", "heroId": "hero-a", "approach": "appeal", "stance": "pressing"}, "dice": {"dice": [13, 4], "skill": 5, "total": None}, "again": True, "kept": True, "after": after,
           "out": {"refused": None, "result": "won5", "nat": 13, "total": 18, "dc": 13, "base": 16, "parts": parts, "mode": "flat", "margin": 5},
           "seen": {"refused": None, "dc": 13, "base": 16, "parts": parts, "mode": "flat", "on": {
               "won5": {"interest": 2, "patience": -1, "suspicion": 0, "answers": "o1", "says": "o2"}, "won": {"interest": 2, "patience": -1, "suspicion": 0, "answers": None, "says": None},
               "lost": {"interest": 0, "patience": -2, "suspicion": 0, "answers": None, "says": None}, "lost5": {"interest": 0, "patience": -2, "suspicion": 0, "answers": None, "says": "o2"}}}}
    ctx, problems = kind["check"](row, words), []
    if judged(kind, row, ctx):
        problems.append("grader self-check: the true key was not judged right (%s)" % judged(kind, row, ctx)[0])
    if not judged(kind, dict(row, out=dict(row["out"], dc=14)), ctx) or not judged(kind, kind["null"](row, ctx), ctx):
        problems.append("grader self-check: a wrong key was judged right")
    return problems


def _folder_problems(folder, where):
    problems, cm = [], folder["cmanifest"]
    if cm is None:
        problems.append("%s: the command left no %s" % (where, CMANIFEST))
    elif cm.get("contract") != LANE:
        problems.append("%s: the command's manifest does not say contract %s" % (where, LANE))
    for name in FILES:
        f = folder["files"][name]
        if not f["found"]:
            problems.append("%s: no %s" % (where, name))
        elif cm is not None and (not isinstance(cm.get("rows"), dict) or cm["rows"].get(name) != f["lines"]):
            problems.append("%s: the manifest's row count for %s is not the %d lines in the file" % (where, name, f["lines"]))
    return problems


def evaluate(run, S, social_problems=()):
    """The verdict on a run, as a pure function of what the run folder held."""
    m = run["manifest"]
    facts = m.get("collect") if isinstance(m.get("collect"), dict) else {}
    counted = m.get("mode") == "counted"
    cm = run["cmanifest"] or {}
    void = list(static_selfcheck()) + list(social_problems)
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
              "headline": None, "null": None, "coverage": {}, "short": [], "controls": {}, "duplicates": 0, "ungraded": 0, "app_errors": 0, "band": {}}
    if S is None or any(not run["files"][n]["found"] for n in FILES):
        return dict(result, verdict="VOID", why="instrument void: %s (n reported as 0)" % "; ".join(void[:8]), n=0)

    graded = grade_files(run["files"], S)
    table, cover = requirement_table(graded), coverage_counts(graded, S)
    for name in VIEWS:
        for u in graded[name][0].values():
            void += u["selfcheck"][:2]

    controls = {}
    if broken is None:
        for word, req in BREAKS.items():
            sub, name = run["breaks"].get(word), BREAK_FILE[word]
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
            mine = [n for n in VIEWS if REQ_OF[n] == req]
            sg = {n: grade_file(n, sub["files"][SOURCE.get(n, n)]["rows"], sub["files"]["band.jsonl"]["rows"], S) for n in mine}
            units = [u for u in sg[name][0].values() if u["state"] == "graded"]
            wrong = sum(1 for u in units if u["bad"])
            controls[word] = "%d of %d units of %s wrong" % (wrong, len(units), name)
            if not wrong:
                void.append("control: with %s=%s every unit of %s is still judged right: the lane cannot see that break" % (BREAK_ENV, word, name))
            elif word in BREAK_ALL and any(not u["bad"] for u in units if BREAK_ALL[word] is None or BREAK_ALL[word] in u["tags"]):
                void.append("control: with %s=%s some units of %s are right that the contract says are wrong" % (BREAK_ENV, word, name))
            if any({u["case"] for u in sg[n][0].values()} != {u["case"] for u in graded[n][0].values()} for n in mine):
                void.append("control: the %s break did not write the same cases of %s as the run" % (word, req))
    else:
        controls = {"skipped": "the run itself is a broken one (%s)" % broken}

    every = [u for name in VIEWS for u in graded[name][0].values()]
    n_by_file = {name: sum(1 for u in graded[name][0].values() if u["state"] == "graded") for name in VIEWS}
    n, right = sum(n_by_file.values()), sum(t["right"] for t in table.values())
    ungraded = sum(t["ungraded"] for t in table.values())
    short = ["%s: %d of %d units" % (name, n_by_file[name], MIN_UNITS[name]) for name in FILES if n_by_file[name] < MIN_UNITS[name]]
    thin = ["%s: %d of %d" % (k, cover[k], least) for k, least in COVERAGE.items() if cover[k] < least and not _excused(k, cover[k], least, graded)]
    declared = cm.get("rows") if isinstance(cm.get("rows"), dict) else {}
    starved = [name for name in FILES if is_int(declared.get(name)) and declared[name] < MIN_UNITS[name]]
    failing = [r for r in REQUIREMENTS if table[r]["wrong"]]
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
        why = "%d of %d requirements hold; not done: %s" % (len(REQUIREMENTS) - len(failing), len(REQUIREMENTS), "; ".join(
            "%s %d of %d units wrong (first: %s)" % (r, table[r]["wrong"], table[r]["units"], table[r]["wrong_ids"][0]) for r in failing))
    elif S["numbers"]:
        word = "MARGINAL"
        why = ("every graded unit is right (%d), but app/data/social.json does not hold the contract's numbers, which it must: %s" % (n, "; ".join(S["numbers"])[:600]))
    elif ungraded:
        word = "MARGINAL"
        why = ("every graded unit is right (%d), but %d units could not be graded under the contract, so the bar is "
               "neither shown met nor missed: %s" % (n, ungraded, "; ".join(i for t in table.values() for i in t["ungraded_ids"])[:600]))
    else:
        word = "PASS"
        why = ("all six requirements hold on every unit: %d of %d distinct units right, the null %d; each of the six "
               "break switches was seen to fail its requirement" % (right, n, sum(t["null_right"] for t in table.values())))
    return dict(result, verdict=word, why=why, n=0 if word == "VOID" else n, headline=(100.0 * right / n) if n else None,
                null=(100.0 * sum(t["null_right"] for t in table.values()) / n) if n else None, requirements=table, coverage=cover,
                short=short + thin, controls=controls, duplicates=sum(u["copies"] - 1 for u in every),
                app_errors=sum(1 for u in every if u["failed"]), ungraded=ungraded, social_numbers=S["numbers"], n_by_file=n_by_file,
                band={"%s %s %s%s" % (k[0], k[1], k[2], " with a token" if k[3] else ""): [round(v, 2), BAND_LINES[k][2]]
                      for k, v in band_prepare(run["files"]["band.jsonl"]["rows"]).items() if k in BAND_LINES})


def grade(run_dir):
    S, problems = load_social(run_dir)
    return evaluate(load_run(run_dir), S, problems)


def honest_grade(result, run_dir):
    fmt = lambda v: "none" if v is None else "%.1f" % v  # noqa: E731
    t = result["requirements"]
    wrong = ["%s %s" % (r, i) for r in REQUIREMENTS for i in t[r]["wrong_ids"]]
    lines = [
        "# %s honest grade: %s" % (LANE, result["run_id"]),
        "",
        "1. **Verdict: %s.** %s" % (result["verdict"], result["why"]),
        "2. **Headline:** %s%% of %d distinct units right (the bar is %s%% of every requirement's units; the least n is %d); the null, an app "
        "that does nothing, scores %s%% on the same units. The cases are a fixed list, not a sample: there is no interval, and a second run adds "
        "no unit." % (fmt(result["headline"]), result["n"], fmt(result["bar"]), result["min_n"], fmt(result["null"])),
        "",
        "   | Requirement | Units | Right | Wrong | Not graded | The null right |",
        "   |---|---|---|---|---|---|",
    ] + ["   | %s | %d | %d | %d | %d | %d |" % (r, t[r]["units"], t[r]["right"], t[r]["wrong"], t[r]["ungraded"], t[r]["null_right"]) for r in REQUIREMENTS] + [
        "",
        "   The band, wins in 100 (the table's number after it; %.1f either way is right): %s." % (BAND_TOLERANCE, "; ".join("%s %.1f (%.1f)" % (k, a, b) for k, (a, b) in sorted(result["band"].items())) or "not reached"),
        "3. **What did not hold:** %s" % ("; ".join((result["void"] + wrong)[:40]) or "nothing."),
        "4. **Ceiling:** every unit right is the most this grader can show. It says the fixed cases hold, and nothing about a case that is not in them.",
        "5. **Exercised:** the break controls: %s. Coverage short: %s. %d repeated lines counted once; %d units not graded; %d lines the app threw on "
        "or gave nothing for (each a wrong unit)." % ("; ".join("%s: %s" % kv for kv in sorted(result["controls"].items())) or "not reached",
                                                      "; ".join(result["short"]) or "none", result["duplicates"], result["ungraded"], result["app_errors"]),
        "6. **Evidence:** run `%s`; series `foundry-gym/series/%s.json`; prereg `foundry-gym/prereg/%s.json`; the grader's notes "
        "`foundry-gym/contracts/G5-grader-notes.md`." % (run_dir, LANE, LANE),
        "7. **What this lane cannot see:** " + CANNOT_SEE,
        "8. **Rollback:** this lane deploys nothing.",
        "",
    ]
    return "\n".join(lines)


CANNOT_SEE = (
    "the screens, and that they call these functions in the right order; whether the phone puts the right names in `lean` and the right dice in `added`; whether a scene is good to play (no "
    "table has played one); the odds of any person but the band's keeper; what the line of a turn and the answers are in play.jsonl (F9); whether the scene that `sceneId` "
    "names is the one the case saved, where two of one state stand (F16); whether the DM's whole log holds a posted move (P4); that a table is sent the people of another campaign who may be seen, which "
    "is as it was before 3.12 (P7); a path the command does not ask, and answer headers; whether a case of posts.jsonl really had the scene that its `why` "
    "says; two devices at one moment; the local model; that the command calls the shipped modules and holds no copy of a rule (the lane never opens the builder's code).")


# ---------------------------------------------------------------------------------- selftest: planted runs

_TAGS = {"law": ["law", "seal", "judge", "court"], "truth": ["proof", "witness"], "honour": ["oath", "owe", "promise"], "money": ["debt", "coin", "gold"],
         "duty": ["duty", "post"], "power": ["guild", "lord", "master"], "secrecy": ["secret", "hidden"], "safety": ["guard", "danger"], "family": ["son", "sister"]}
_MOVES = ("appeal", "bargain", "evidence", "threaten", "deceive", "appeal")
_SKILL = {"appeal": ["persuasion"], "bargain": ["persuasion", "insight"], "threaten": ["intimidation"], "deceive": ["deception"], "evidence": ["investigation"], "probe": ["insight", "animal handling"]}
PLANTED = {  # stands for app/data/social.json, which was not written yet
    "tags": _TAGS, "approaches": {a: {"skills": v} for a, v in _SKILL.items()},
    "looks": {k: ["Look %s of %s" % (c, k) for c in "abc"] for k in STRONGEST}, "tokens": {k: {"tags": list(KIND_TAGS[k]), "feel": TOKEN_FEELS[k]} for k in TOKEN_FEELS},
    "moves": {k: {"goal": list(goal), "feel": feel, "cost": cost, "says": ["says %s to %s" % (c, k) for c in "abcd"]} for k, (goal, feel, cost) in REPLIES.items()},
    "closes": {k: ["close %s when %s" % (c, k) for c in "abc"] for k in ("plenty", "thin", "last")},
    "rumours": {k: ["{who} got %s, they say in %s" % (k, c) for c in ("the inn", "the yard")] for k in DEAL_IDS},
    "archetypes": {a: {"motivations": [{"text": "What moves a %s" % a, "approach": _MOVES[i]}], "pitfalls": [{"text": "What stops a %s" % a, "approach": "threaten" if a == "keeper" else _MOVES[i - 1]}],
                       "objections": [{"text": "First word of a %s" % a, "tags": ["duty"]}, {"text": "Second word of a %s" % a, "tags": ["honour", "money"]}],
                       "weights": dict(zip(("goal", "feel", "risk"), WEIGHTS[a])), "lean": WEIGHTS[a][3], "feels": {k: {r: dict(v) for r, v in f.items()} for k, f in FEELS[a].items()}} for i, a in enumerate(ARCHETYPES)}}


def _entries(rng, letter, count, found=0.4, among=ASKING):
    return [{"id": "%s%d" % (letter, i + 1), "text": "The %s thing %d" % (letter, i + 1), "approach": rng.choice(among), "found": rng.random() < found} for i in range(count)]


def _person(rng, **more):
    calm = rng.random() < 0.3
    p = {"name": rng.choice(["Wick", "Tamsin Reed", "Old Marl"]), "archetype": rng.choice(ARCHETYPES), "int": rng.choice([8, 10, 14, 15, 16, 18]),
         **{a: 0 if calm else rng.choice([-5, -3, -2, -1, 0, 0, 1, 2, 3, 5]) for a in AXES}, "suspicion": 0 if calm else rng.choice([0, 0, 1, 2, 4, 5]), "start": rng.randint(-3, 3),
         "motivations": _entries(rng, "m", rng.choice([1, 1, 2, 2])), "pitfalls": _entries(rng, "p", rng.choice([1, 1, 2])),
         "gates": [{"id": "g1", "axis": rng.choice(AXES + ("suspicion",)), "at": rng.choice([1, 2, 3]), "text": "Behind the gate", "open": False}] if rng.random() < 0.5 else [], "reply": rng.choice([None] + list(REPLIES))}
    return dict(p, **more)


def _objections(rng, marks=None):
    marks = marks or rng.choice(["ho", "so", "sh", "sh", "sh", "ss", "ssh", "ah", "as", "hh", "ash", "a"])  # said, hidden, answered (o: nothing)
    return [{"id": "o%d" % (i + 1), "text": "Objection number %d" % (i + 1), "tags": rng.sample(list(_TAGS), rng.randint(1, 3)), "shown": m in "sa", "answered": m == "a"}
            for i, m in enumerate(marks.replace("o", ""))]


def _scene(rng, **more):
    cast = ["npc-a", "npc-b", "npc-c"][:rng.choice([1, 1, 1, 2, 3])]
    turns = [{"n": i + 1, "heroId": "hero-a", "token": {"id": "used%d" % i, "kind": "prep", "text": "Spent"} if rng.random() < 0.3 else None, "moveId": None} for i in range(rng.randint(0, 3))]
    s = {"id": "scn-%06x" % rng.getrandbits(24), "state": "live", "title": "At the gate", "campaignId": "cmp-1", "liveAt": "2026-12-20T18:00:00.000Z", "cast": cast, "speaker": rng.choice(cast),
         "interest": rng.choice([0, 1, 2, 2, 3, 3, 4]), "patience": rng.choice([1, 1, 2, 3, 4, 5]), "flat": rng.random() < 0.2, "simple": False, "showInterest": rng.random() < 0.5, "helped": rng.random() < 0.2,
         "objections": _objections(rng), "people": {i: _person(rng) for i in cast}, "facts": [], "claims": [], "turns": turns}
    return dict(s, **more)


def _simple(rng):
    return _scene(rng, simple=True, objections=[], interest=3, patience=1)


def _token(rng, **more):
    return dict({"id": "t%d" % rng.randint(1, 99), "kind": rng.choice(list(TOKEN_FEELS)), "text": "A thing done", "tags": rng.sample(list(_TAGS), 2), "answers": rng.choice([None, None, None, False, "o1", "o2"])}, **more)


def _move(rng, **more):
    names = lambda: rng.choice([[], [], ["Enhance Ability"], ["Frightened"]])  # noqa: E731
    m = {"id": rng.choice([None, "ev%d" % rng.randint(1, 999)]), "heroId": rng.choice(["hero-a", "hero-b"]), "approach": rng.choice(APPROACHES), "stance": rng.choice(STANCES), "find": None,
         "token": _token(rng) if rng.random() < 0.25 else None, "help": rng.random() < 0.25, "claim": rng.choice([None, None, "", "We come from the king", "The bridge is out"]),
         "lean": {"up": names(), "down": names()} if rng.random() < 0.5 else None, "attitude": rng.choice([None] * 6 + list(ATTITUDES))}
    m = dict(m, **more)
    if m["approach"] == "probe":
        m.update(find=m["find"] or rng.choice(list(FINDS)), token=None if rng.random() < 0.9 else m["token"])
    return m


def _dice(rng, dc=None):
    d = {"dice": [rng.randint(1, 20), rng.randint(1, 20)], "skill": rng.randint(-1, 11), "total": None, "added": rng.choice([None, None, 0, 1, 3, 4, -2])}
    if dc is not None and rng.random() < 0.3:
        d["total"] = dc + rng.choice([5, 5, 0, -1, -5, 4, -4])
    return d


def _gen_turns(rng):
    while True:
        s, m = _simple(rng) if rng.random() < 0.08 else _scene(rng), _move(rng)
        p = s["people"][s["speaker"]]
        if rng.random() < 0.3 and m["approach"] in ASKING:
            m["approach"] = p["motivations"][0]["approach"]
        if len(p["motivations"]) > 1 and rng.random() < 0.3:
            p["motivations"][1]["approach"] = p["motivations"][0]["approach"]
        fault = rng.random()
        if fault < 0.02:
            s["state"] = rng.choice(["ready", "done"])
        elif fault < 0.04:
            s["patience"] = 0
        elif fault < 0.06:
            m.update(rng.choice([{"approach": "sing"}, {"stance": "proud"}, {"approach": "probe", "find": "gate", "token": None}]))
        elif fault < 0.08 and s["turns"]:
            s["turns"][0]["token"], m["token"] = {"id": "again", "kind": "favour", "text": "x"}, _token(rng, id="again")
        d = _dice(rng, None if refusal(s, m) else price(s, m)[2])
        if 0.08 < fault < 0.1:
            d.update(rng.choice([{"dice": [0, 5], "total": None}, {"total": 10.5}, {"skill": None, "total": None}, {"added": 1.5, "total": None}]))
        yield {"scene": s, "move": m, "dice": d}


def _gen_simple(rng):
    while True:
        s = _simple(rng)
        s["helped"] = False
        p = s["people"][s["speaker"]]
        p.update(rng.choice([{"trust": 3, "affection": 0}, {"trust": -2, "affection": -1}, {"trust": 2, "affection": 0}]))
        yield {"scene": s, "skill": rng.choice([-1, 0, 2, 3, 5, 7, 11, 20]), "help": rng.random() < 0.5, "lean": rng.choice([None, {"up": ["a"], "down": []}, {"up": [], "down": ["b"]}, {"up": ["a"], "down": ["b", "c"]}])}


def _gen_hands(rng):
    long_ = [{"do": "hand", "change": {"patience": 1 if i % 2 else -1}} for i in range(65)] + [{"do": "back"}]
    yield {"scene": _scene(rng, patience=3, interest=1), "steps": [{"ask": a} for a in long_]}
    while True:
        s = _scene(rng, helped=False, facts=[{"id": "f1", "kind": "evidence", "text": "The letter", "turn": 2}, {"id": "f0", "kind": "prep", "text": "A plan", "turn": 1}],
                   claims=[{"id": "c1", "npcId": "npc-a", "text": "We are monks", "turn": 1, "caught": False}, {"id": "c2", "npcId": "npc-a", "text": "Nobody saw us", "turn": 1, "caught": True}],
                   turns=[{"n": 1}, {"n": 2}], state="live" if rng.random() < 0.9 else "done", interest=rng.choice([1, 2, 3]), patience=rng.choice([2, 3, 4]), heard=[], tokens=[], leans={}, acts=["a1"])
        for i, p in s["people"].items():
            for x in p["motivations"] + p["pitfalls"]:
                x["id"] = "%s-%s" % (i[-1], x["id"])
        steps, two = [], len(s["cast"]) > 1 and rng.random() < 0.5
        if two:  # one change that touches two people
            now, then = s["people"][s["speaker"]], rng.choice([i for i in s["cast"] if i != s["speaker"]])
            now["gates"] = [{"id": "g1", "axis": "fear", "at": 3, "text": "Behind the gate", "open": False}]
            now["fear"], s["people"][then]["motivations"][0]["found"] = 2, False
            steps.append({"ask": {"do": "hand", "change": {"feel": {"fear": 1}, "speaker": then, "find": (s["people"][then] if rng.random() < 0.6 else now)["motivations"][0]["id"]}}})
        for _ in range(rng.randint(1, 5)):
            do = rng.choice(["hand", "hand", "turn", "catch", "back", "set"])
            person = s["people"][s["speaker"]]
            if do == "hand":
                all_ = {"interest": rng.choice([1, -1, 9]), "patience": rng.choice([1, -9, 0.5]), "suspicion": rng.choice([1, 2, 6]), "feel": {rng.choice(AXES): rng.choice([2, -3, 9])}, "speaker": rng.choice(s["cast"] + ["npc-z"]),
                        "say": rng.choice(["o1", "o2"]), "answer": rng.choice(["o1", "o2"]), "find": rng.choice([person["motivations"][0]["id"], person["pitfalls"][0]["id"], "zz"])}
                ask = {"do": "hand", "change": {k: all_[k] for k in rng.sample(CHANGE_FIELDS, rng.choice([1, 1, 2]))}}
            elif do == "turn":
                mid = "ev%d" % rng.randint(1, 99)
                heard = [{"id": mid, "heroId": "hero-a", "what": "done", "throw": "aa"}, {"id": "ev-old", "heroId": "hero-a", "what": "passed", "throw": "bb"}]
                steps.append({"ask": {"do": "set", "fields": {"heard": heard}}})
                ask = {"do": "turn", "move": _move(rng, id=mid, token=None, approach=rng.choice(ASKING), help=False), "dice": _dice(rng)}
            elif do == "catch":
                if rng.random() < 0.2:
                    s["people"]["npc-a"]["suspicion"] = 4
                ask = {"do": "catch", "claimId": rng.choice(["c1", "c1", "c2", "c9"]), "factId": rng.choice(["f1", "f1", "f0", "f9"])}
            else:
                ask = {"do": do} if do == "back" else {"do": "set", "fields": rng.choice([{"showInterest": True}, {"title": "Another name"}, {"leans": {"hero-a": 1}}, {"tokens": [{"id": "x", "heroId": "hero-a", "kind": "prep", "text": "Y"}]}])}
            steps.append({"ask": ask})
        yield {"scene": s, "steps": steps}


def _gen_hand(rng):
    while True:
        events = []
        for i in range(rng.randint(3, 9)):
            t, hero = rng.choice(["secret_learned", "secret_learned", "promise_kept", "encounter_end", "secret_used", "note"]), rng.choice(["hero-a", "hero-a", "hero-b"])
            pay = {"secret_learned": {"what": rng.choice(["The abbot drinks", "Who paid the guild", " "]), "threadKey": "k%d" % rng.randint(1, 4)}, "secret_used": {"threadKey": "k%d" % rng.randint(1, 4)},
                   "promise_kept": {"to": rng.choice(["Wick", ""]), "what": rng.choice([None, "bring the bell"])}, "encounter_end": {"outcome": rng.choice(["won", "lost"])}, "note": {}}[t]
            events.append({"id": "e%d" % i, "type": t, "characterId": hero, "payload": pay, "at": "2026-12-%02d" % (i + 1), **({"for": "me"} if rng.random() < 0.4 else {})})
        pages = [{"id": "pg%d" % i, "kind": rng.choice(["handout", "map"]), "name": rng.choice(["The torn deed", "A ledger", " "]), "createdAt": "2026-12-%02d" % d} for i, d in enumerate(rng.sample(range(1, 28), 3))]
        given = [{"id": "gv1", "kind": "prep", "text": "An hour in the library"}] if rng.random() < 0.5 else []
        yield {"heroId": "hero-a", "events": events, "pages": pages, "given": given, "played": rng.choice([[], ["e2", "pg1"], ["e%d" % (len(events) - 1)]])}


def _gen_tokens(rng):
    own = [w for ws in _TAGS.values() for w in ws]
    while True:
        text = " ".join(["The"] + [w + rng.choice(["", "s", "ing"]) for w in rng.sample(own, rng.randint(0, 3))] + ["of old, isn't it?"])
        yield {"kind": rng.choice(list(TOKEN_FEELS)), "text": text, "scene": _scene(rng, interest=rng.choice([1, 2, 3]))}


def _gen_replies(rng):
    for a in ARCHETYPES:
        for i in range(6):
            for p in range(6):
                for marks in ("sh", "h"):
                    calm = _person(rng, archetype=a, trust=0, respect=0, fear=0, affection=0, suspicion=0, reply=None)
                    yield {"case": "walk", "scene": _scene(rng, id="scn-w", cast=["npc-a"], speaker="npc-a", people={"npc-a": calm}, interest=i, patience=p, objections=_objections(rng, marks)), "npcId": "npc-a", "seed": "scn-w:1:npc-a"}
    while True:
        s = _scene(rng)
        yield {"case": "state", "scene": s, "npcId": rng.choice(s["cast"]), "seed": "%s:%d:npc-a" % (s["id"], rng.randint(1, 9))}


def _record(rng, npc, social=None):
    r = {"id": npc, "name": "Person %s" % npc[-1], "disposition": rng.choice([-8, -5, -2, 0, 1, 3, 5, 6, None]), "where": "The gate", "notes": "Never tell them this"}
    if r["disposition"] is None:
        del r["disposition"]
    return dict(r, social=social) if social is not None else r


def _stored(rng):
    out = {"archetype": rng.choice(ARCHETYPES + ("dragon",)), "int": rng.choice([9, 17]), "trust": 4, "respect": 1, "fear": -2, "affection": rng.choice([-5, 0, 2]), "suspicion": rng.choice([0, 3]),
           "gates": [{"id": "g1", "axis": "trust", "at": 3, "text": "Behind the gate", "open": True}]}
    if rng.random() < 0.7:
        out["motivations"] = _entries(rng, "m", 1)
        out["pitfalls"] = _entries(rng, "p", rng.choice([1, 2]), among=[out["motivations"][0]["approach"], "evidence"])
        for x in out["motivations"] + out["pitfalls"]:
            if not x["found"]:
                del x["found"]
    return {k: v for k, v in out.items() if rng.random() < 0.9}


def _gen_opens(rng):
    while True:
        s = _scene(rng, state=rng.choice(["ready"] * 9 + ["live"]), people={}, turns=[], helped=False, objections=_objections(rng) if rng.random() < 0.4 else [], simple=rng.random() < 0.15)
        persons = {i: _record(rng, i, _stored(rng) if rng.random() < 0.6 else None) for i in s["cast"] if rng.random() < 0.8}
        yield {"scene": s, "persons": persons}


def _gen_ends(rng):
    while True:
        s = _simple(rng) if rng.random() < 0.25 else _scene(rng, interest=rng.randint(0, 5), patience=rng.randint(0, 5))
        if s["simple"]:
            s.update(interest=rng.choice([3, 4]), patience=0)
        persons = {}
        for i in s["cast"]:
            social = None
            if rng.random() < 0.7:
                social = {"archetype": "keeper", "trust": 1, "talks": [{"id": rng.choice(["scn-x", "scn-y", s["id"]]), "at": "2026-12-01T18:00:00.000Z"}, {"id": "scn-z", "at": rng.choice(["2026-12-10T18:00:00.000Z", "2026-12-24T18:00:00.000Z"])}][:rng.randint(0, 2)]}
                if rng.random() < 0.6:
                    social.update(motivations=[dict(x, found=False) for x in s["people"][i]["motivations"]], pitfalls=[{"id": "p7", "text": "Left out", "approach": "appeal"}] + copied(s["people"][i]["pitfalls"]))
                if rng.random() < 0.1:
                    social["talks"] = [{"id": "scn-%d" % n, "at": "2026-11-%02dT18:00:00.000Z" % (n + 1)} for n in range(20)]
            if rng.random() < 0.9:
                persons[i] = _record(rng, i, social)
        later = None
        if s["speaker"] in persons and rng.random() < 0.4:
            later = {"scene": _scene(rng, id="scn-later", cast=[s["speaker"]], speaker=s["speaker"], people={s["speaker"]: _person(rng)}, state="done", liveAt="2026-12-22T18:00:00.000Z"), "by": rng.choice([-1, 0, 1])}
        yield {"scene": s, "how": rng.choice(["over", "stopped"]), "deal": rng.choice([None, None, 0, 1, 2, 3, 4, 5]), "faction": rng.choice([None, "the-guild"]), "who": "The harbour master", "persons": persons, "later": later}


def _gen_posts(rng):
    ok = {"sceneId": "scn-live", "approach": "appeal", "stance": "sincere", "find": None, "help": False, "skill": "persuasion", "bonus": 5, "dice": [13, 4], "total": None, "token": None,
          "claim": None, "say": " We only want to pass. ", "lean": None, "added": None, "from": None, "throw": "a1b2"}
    line = lambda why, reader="ann", hero=None, **change: {"twin": None, "reader": reader, "method": "POST", "path": "/api/events", "why": why,  # noqa: E731
                                                           "body": {"type": "social_move", "characterId": hero or HERO_OF.get(reader, "hero-a"), "payload": dict(ok, **change)}}
    prep = dict.fromkeys(("stance", "find", "skill", "bonus", "dice", "total", "lean", "added", "from", "throw"))
    favour = {"id": "e4", "kind": "favour", "text": "Kept a promise to Wick"}
    goods = [line("good"), line("good", "bo", bonus=3), line("good", interest=5, attitude="friendly"), line("good", added=3, **{"from": "Guidance ", "lean": {"up": [" Enhance Ability"], "down": []}}),
             line("good", added=-2, **{"from": "Bane", "lean": {"up": [], "down": ["Poisoned"]}}), line("good", approach="prepare", token={"id": "p1", "kind": "prep", "text": "I asked around"}, **prep),
             line("good", approach="probe", find="pitfall", skill="animal handling"), line("good", token=favour), line("good", dice=None, total=17)]
    for k in MAY_MISS:
        del goods[0]["body"]["payload"][k]
    yield from goods
    for n, who in enumerate(HERO_OF):
        said = "Again. " * (n + 1)
        yield from (line("other_hero", who, "hero-" + "ba"[n]), line("not_live", who, sceneId=("scn-ready", "scn-done")[n]), line("not_live_elsewhere", who, sceneId="scn-far"), line("no_scene", who, sceneId="scn-none"),
                    line("used", who, throw="old"), line("unseated", "unseated", say=said))
        for why, bad in (("throw", ["x" * 41, 7]), ("approach", ["sing", None]), ("stance", ["proud", None]), ("skill", ["arcana", None]), ("bonus", [31, 2.5]), ("dice", [[0, 4], None]), ("total", [61, 1.5]),
                         ("added", [61, 0.5]), ("lean", [{"up": [" "], "down": []}, {"up": ["a"] * 9, "down": []}]), ("token", [{"id": "x", "kind": "gift", "text": "y"}, {"id": "x", "kind": "force", "text": ""}])):
            yield line(why, who, **{why: bad[n]})
        yield line("find", who, approach="probe", skill="insight", find=[None, "gate"][n])
        yield line("long", who, **{["claim", "say"][n]: "x" * 201})
        for why, word in LINE_WHYS.items():
            yield {"reader": who, "method": "POST", "path": "/api/events", "body": {"type": word, "payload": {}}, "why": why, "twin": None}
        for why, method in WRITE_WHYS.items():
            i = "scn-" + (["live", "live-too"][n] if why.startswith("unseated") else why.split("_")[1])
            yield {"reader": "unseated" if why.startswith("unseated") else who, "method": method, "path": "/api/scenes/" + i, "body": {"id": i, "title": "The toll", "state": "ready", "cast": ["npc-a"], "say": said} if method == "PUT" else None, "why": why,
                   "twin": {"path": "/api/scenes/scn-other", "status": 0, "raw": ""} if why in TWINNED else None}


def _gen_routes(rng):
    people = [{"id": "npc-a", "name": "Wick", "where": "The gate", "shown": True, "disposition": 1, "campaignId": "cmp-1", "notes": "Owes the smugglers dearly", "social": {"archetype": "keeper", "motivations": [{"id": "m1", "text": "His sister in the north"}]}},
              {"id": "npc-b", "name": "Sister Umbra", "shown": False, "notes": "Hidden from them all"}, {"id": "npc-c", "name": "Old Marl", "want": "Peace"}]
    actors = {"npc-a": _person(rng, name="Wick", archetype="keeper", motivations=[{"id": "m1", "text": "His sister in the north", "approach": "appeal", "found": False}],
                               pitfalls=[{"id": "p1", "text": "Talk of the war", "approach": "threaten", "found": True}], gates=[{"id": "g1", "axis": "trust", "at": 3, "text": "The cellar has a door", "open": True}]),
              "npc-b": _person(rng, name="Sister Umbra"), "npc-c": _person(rng, name="Old Marl")}

    def scene(name, state="live", **more):
        return dict(_scene(rng), **dict({
            "id": "scn-" + name, "state": state, "title": "Talk of %s" % name, "cast": ["npc-a", "npc-b", "npc-c"], "speaker": "npc-a", "people": actors, "interest": 2, "patience": 2, "showInterest": True, "helped": True,
            "objections": [{"id": "o1", "text": "Not with my name on it", "tags": [], "shown": False, "answered": False}, {"id": "o2", "text": "The captain would know", "tags": [], "shown": True, "answered": False}],
            "tokens": [{"id": "k1", "heroId": "hero-a", "kind": "prep", "text": "A forged pass here"}, {"id": "k2", "heroId": "hero-b", "kind": "prep", "text": "A borrowed coat here"}],
            "turns": [{"n": 1, "heroId": "hero-a", "token": {"id": "k9", "kind": "secret", "text": "The abbot owes money"}, "moveId": "ev1"}, {"n": 2, "heroId": "hero-b", "token": {"id": "k8", "kind": "favour", "text": "Kept a promise twice"}, "moveId": "ev2"}],
            "facts": [{"id": "k9", "kind": "secret", "text": "The abbot owes money", "turn": 1}, {"id": "k8", "kind": "favour", "text": "Kept a promise twice", "turn": 2}],
            "claims": [{"id": "c1", "npcId": "npc-a", "text": "We are only monks", "turn": 1, "caught": False}], "heard": [{"id": "ev1", "heroId": "hero-a", "what": "done", "throw": "aa"}]}, **more))
    camp = {"id": "cmp-1", "name": "The long road"}
    stand, wait = scene("stand", showInterest=False, speaker="npc-c"), scene("wait", "ready")
    posted = {"id": "ev-7", "type": "social_move", "characterId": "hero-a", "payload": {"sceneId": "scn-moved", "approach": "appeal", "say": "Let us pass the bridge", "claim": "We come from the bishop", "token": None, "help": False}}
    base = [stand, wait] + people + [camp]
    far = [{"id": "npc-far", "name": "Hale", "shown": True, "campaignId": "cmp-2", "notes": "Pays no debts at all"}, {"id": "npc-dark", "name": "The Quiet One", "shown": False, "campaignId": "cmp-2"}]
    log = lambda i, word, pay, summary: {"id": i, "ts": "2026-12-25T18:05:00Z", "type": word, "characterId": None, "campaignId": "cmp-1", "payload": dict(pay, sceneId="scn-done"), "summary": summary}  # noqa: E731
    told = {"turn": log("ev-t1", "social_turn", {"n": 1, "npcId": "npc-b", "approach": "threaten", "stance": "pressing", "result": "won", "dc": 18, "total": 20, "interest": 3, "patience": 1}, "Threaten, DC 18"),
            "end": log("ev-e1", "social_end", {"title": "Talk of done", "npcIds": ["npc-a", "npc-b"], "deal": 3, "how": "over", "turns": 1}, "Talk of done: Yes, at a price, by Sister Umbra")}
    none = {"deleted": [], "broken": None, "posted": None, "told": None, "since": 9, "opened": 11, "closed": None}
    cases = {"live": ([scene("open", showInterest=True)] + base, {}), "ready": ([scene("ready", "ready")] + base, {"opened": None}), "done": ([scene("done", "done"), stand, wait] + people + [dict(camp, talks={"guild": ["scn-done"]})], {"closed": 12, "told": told}),
             "put_back": ([scene("back", "ready")] + base, {"closed": 12}), "removed": (base, {"opened": None, "deleted": [scene("removed", "ready")]}), "elsewhere": ([scene("far", campaignId="cmp-2", cast=["npc-far", "npc-dark"], speaker="npc-far", people={"npc-far": actors["npc-a"], "npc-dark": actors["npc-b"]})] + base + far, {}),
             "moved": ([scene("moved")] + base, {"posted": posted}), "damaged": ([scene("cut")] + base, {"broken": "scn-cut"}),
             "gone": ([scene("gone"), dict(stand, cast=["npc-a", "npc-b"], speaker="npc-a"), wait] + people[:2] + [camp], {"deleted": [people[2]]}), "person": ([scene("word", showInterest="true", patience=9), wait] + people + [camp], {"opened": None})}
    q = lambda path, reader: path + ("" if reader != "everybody" else ("&" if "?" in path else "?") + "as=p-everybody")  # noqa: E731
    for case, (records, more) in cases.items():
        paths = ["scenes"] + ["scenes/" + r["id"] for r in records + more.get("deleted", []) if "cast" in r] + ["changes?since=9", "stream?since=9", "events?limit=0&type=social_move", "events?limit=0&type=social_end"]
        paths += ["events?limit=0", "events?limit=0&own=*"] * (case in ("done", "moved", "put_back")) + ["events?limit=0&type=social_turn"] * (case == "done") + ["npcs", "npcs/npc-far", "npcs/npc-dark"] * (case == "elsewhere")
        if case == "live":
            paths += ["scenes?light=1", "scenes?whole=1", "npcs", "events?limit=0", "events?limit=0&own=*", "events?limit=0&type=social_turn", "copies", "health", "table"]
        paths += (["npcs"] + ["npcs/" + r["id"] for r in people]) * (case in ("person", "gone")) + ["campaigns", "campaigns/cmp-1"] * (case == "done")
        for path in paths:
            for reader in READERS:
                scenes = [r for r in records if "cast" in r]
                mine = set().union(*(own_words(s, reader) for s in scenes))
                secrets = [] if reader == "dm" else ["keeper", "Sister Umbra"] + sorted(w for w in ("Not with my name on it", "The cellar has a door", "The abbot owes money", "Kept a promise twice") if w not in mine)
                about = {"put_back": "scn-back", "elsewhere": "scn-far", "damaged": "scn-cut", "live": "scn-open", "person": None}.get(case, "scn-" + case)
                yield dict(none, **dict(more, sceneId=about, reader=reader, path=q("/api/" + path, reader), case=case, records=records, secrets=secrets, twin={"status": 404, "raw": ""} if "/" in path else None))


def _gen_band(rng):
    for i, (p, lv, way, tok) in enumerate(BAND_LINES, 1):
        ask, probe, _ = BAND_LINES[p, lv, way, tok]
        yield {"id": "B%03d" % i, "party": p, "level": lv, "policy": way, "token": tok, "ask": ask, "probe": probe, "seed": "g5", "n": BAND_N}


def _honest_row(name, row, S):
    return KINDS[name]["honest"](row, KINDS[name]["check"](row, S))


def _planted_rows(name, gen, S):
    """Lines of one file, answered by this lane's own truth: as many as its coverage lines ask for, and no fewer than its least."""
    least = {k: v for k, v in COVERAGE.items() if k.split(":")[0] in ([name.split(".")[0]] + ["catch"] * (name == SOURCE[CATCH])) and "null" not in k}
    seen, rows, keys = {}, [], set()
    needs = {k: COVER_KINDS.get(k) for k in least}

    def short(k):
        if k == EVERY_TAG:
            return any(seen.get(("tag", t), 0) < 4 for t in _TAGS)
        if needs[k]:
            return sum(1 for t, v in seen.items() if isinstance(t, tuple) and t[0] == needs[k][0] and v >= needs[k][1]) < least[k]
        return seen.get(k, 0) < least[k]

    def helps(t):
        if isinstance(t, tuple):
            return seen.get(t, 0) < (4 if t[0] == "tag" else max([n[1] for n in needs.values() if n and n[0] == t[0]] or [0]))
        return t in least and seen.get(t, 0) < least[t]
    for tries, case in enumerate(gen):
        if tries > 60000:
            raise AssertionError("%s: the planted lines never cover %s" % (name, [k for k in least if short(k)]))
        try:
            ctx = KINDS[name]["check"](case, S)
        except Ungradable:
            continue
        tags = [t for t in KINDS[name]["tags"](case, ctx) if t]
        finite = name in ("band.jsonl", "routes.jsonl", "posts.jsonl")
        if not finite and len(rows) >= MIN_UNITS[name] and not any(helps(t) for t in tags) or KINDS[name]["key"](case) in keys:
            continue
        if not finite and len(rows) < MIN_UNITS[name] and rows and not any(helps(t) for t in tags) and tries < 3000:
            continue  # the first lines are the ones that show something
        keys.add(KINDS[name]["key"](case))
        for t in tags:
            seen[t] = seen.get(t, 0) + 1
        rows.append(KINDS[name]["honest"](dict(case, id=case.get("id") or "%s%03d" % (name[0].upper(), len(rows) + 1)), ctx))
        if not finite and len(rows) >= MIN_UNITS[name] and not any(short(k) for k in least):
            break
    return rows


_GEN = {"turns.jsonl": _gen_turns, "simple.jsonl": _gen_simple, "hands.jsonl": _gen_hands, "hand.jsonl": _gen_hand, "tokens.jsonl": _gen_tokens, "replies.jsonl": _gen_replies, "band.jsonl": _gen_band,
        "routes.jsonl": _gen_routes, "posts.jsonl": _gen_posts, "opens.jsonl": _gen_opens, "ends.jsonl": _gen_ends}


def _honest_files(S):
    files = {name: _planted_rows(name, gen(random.Random(name)), S) for name, gen in _GEN.items()}
    band = prepared("play.jsonl", [], files["band.jsonl"], S)
    files["play.jsonl"] = [_honest_row("play.jsonl", {"id": "P%s%d" % (b["id"], i), "band": b["id"], "index": i}, band) for b in files["band.jsonl"] for i in range(10)]
    return files


def _broken_files(files, S, word):
    """The run as the contract's break switch `word` would write it: the same cases, one thing broken."""
    name, out = BREAK_FILE[word], dict(files)

    def turn(row):
        d, m = row["dice"], row["move"]
        m2 = dict(m, stance="sincere" if m.get("stance") in STANCES else m.get("stance"))
        d2 = dict(d, dice=d["dice"][::-1])
        got = take_turn(row["scene"], m2, d2, None, S)
        return dict(row, out=got[0], after=got[1])

    def leak(row):
        return row if row["reader"] == "dm" or not row["path"].startswith("/api/scenes") else dict(row, raw=row["raw"] + json.dumps(row["secrets"]))

    def end(row):
        ctx = ends_check(row, S)
        deal = ctx["out"]["scene"]["end"]["deal"]
        other = ends_check(dict(row, deal=5 - deal), S)
        by = other["out"]["by"]
        after = {i: settle(dict(r, social=bare(r["social"], "talks")), row["scene"], i, by[i]) for i, r in other["after"].items()}
        return dict(row, out=other["out"], after=after)
    fix = {"turn": turn, "leak": leak, "end": end, "token": lambda r: dict(r, result="lost5", objection=None, fact=None),
           "reply": lambda r: dict(r, ranked=r["ranked"][::-1], cue="x"), "band": lambda r: dict(r, ends="4" * 1500 + r["ends"][1500:])}[word]
    out[name] = [fix(r) if isinstance(r, dict) and APP_ERROR not in r else r for r in files[name]]
    return out


def _folder(files, broken=None, rows=None):
    return {"files": {name: {"found": True, "rows": files[name], "lines": len(files[name])} for name in FILES},
            "cmanifest": {"contract": LANE, "version": "3.12.0", "break": broken, "rows": rows or {name: len(files[name]) for name in FILES}}}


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
    version = ([doc["grader_version"]] + [a["grader_version"] for a in doc["amendments"] if "grader_version" in a])[-1].split(" ")[0]
    table = {"%s %d, %s%s" % (p, lv, way, ", token" if tok else ""): v[2] for (p, lv, way, tok), v in BAND_LINES.items()}
    return problems + ["prereg: %s is not the lane's" % what for what, a, b in (
        ("min_n.per_file", least["per_file"], MIN_UNITS), ("min_n.units", least["units"], sum(MIN_UNITS.values())),
        ("min_n.coverage", least["coverage"], COVERAGE), ("the last grader_version", version, GRADER_VERSION), ("band.table", doc["band"]["table"], table),
        ("band.tolerance", doc["band"]["tolerance_points"], BAND_TOLERANCE),
        ("a bar's threshold", {b["threshold"] for b in doc["bars"] if "threshold" in b}, {BAR})) if a != b]


def _by_hand(S):
    """The contract's own worked answers, typed here, against this file's truth; and the band, worked out exactly."""
    w = _worked_scene()
    found_none = copied(w)
    found_none["people"]["npc-a"]["motivations"][0]["found"] = False
    at3 = dict(copied(w), interest=3)

    def told(scene, approach, stance, dice, skill, **more):
        out, s = take_turn(scene, dict({"approach": approach, "stance": stance}, **{k: v for k, v in more.items() if k != "added"}), {"dice": dice, "skill": skill, "total": None, "added": more.get("added")})
        p = s["people"]["npc-a"]
        return (out["dc"], out["total"], out["result"], s["interest"], s["patience"], [o["id"] for o in standing(s)], len(hidden(s)), (p["trust"], p["respect"], p["affection"], p["suspicion"]), len(s["facts"]))
    favour = {"id": "f", "kind": "favour", "text": "x", "tags": ["honour"], "answers": None}
    up, both = {"up": ["Enhance Ability"], "down": []}, {"up": ["Enhance Ability"], "down": ["Frightened"]}
    fourth = take_turn(w, {"approach": "deceive", "stance": "pressing"}, {"dice": [7, 18], "skill": 5, "total": None})[1]
    ranked = [(r["move"], r["score"]) for r in rank(fourth, dict(fourth["people"]["npc-a"], reply=None), "scn-a1:1:npc-a")]
    draws, cues = stream("scn-a1:1:npc-a", "reply"), stream("scn-a1:1:npc-a", "cue")
    looks = [c for c in "abc"], [c for c in "abcd"]
    two = copied(w)
    two["people"]["npc-a"].update(int=15, motivations=[{"id": "m1", "approach": "appeal", "found": True}, {"id": "m2", "approach": "appeal", "found": False}])
    two["objections"] = []
    simple = lambda mode, skill=5: simple_check({"scene": dict(band_scene("appeal", "bargain"), simple=True, interest=3, patience=1), "skill": skill, "help": mode == "up", "lean": {"up": [], "down": ["x"] if mode == "down" else []}}, S)["wins"]  # noqa: E731
    person = lambda d, a, **more: open_person({"disposition": d, "social": dict({"archetype": "keeper", "affection": a}, **more)}, S)  # noqa: E731
    one_pit = person(0, 0, motivations=[{"id": "m1", "text": "x", "approach": "appeal"}], pitfalls=[{"id": "p1", "text": "y", "approach": "appeal"}])
    hand = {"heroId": "h", "pages": [], "given": [], "played": [], "events": [{"id": "e", "type": "promise_kept", "characterId": "h", "payload": {"to": "Wick", "what": "come back"}}]}
    ended = lambda interest: ends_check({"scene": dict(band_scene("appeal", "bargain"), simple=True, interest=interest, liveAt="2026"), "how": "over", "deal": None, "faction": None, "who": "x", "persons": {}, "later": None}, S)["out"]["scene"]["end"]  # noqa: E731
    # Amendment 1's own worked answers
    words = {"looks": dict(S["looks"], **{"suspicion+": ["-", "Weighing every word", "-"]}), "says": dict(S["says"], object=["-", "says it again, slower, as if you had not heard"]), "closes": dict(S["closes"], last=["on their last scrap of patience", "-", "-"])}
    lie = {"id": "ev-1", "heroId": "hero-a", "approach": "deceive", "stance": "pressing"}
    fourth_after = take_turn(w, lie, {"dice": [7, 18], "skill": 5, "total": None}, None, words)[1]
    fourth_line = fourth_after["turns"][-1]
    token_line = take_turn(at3, {"approach": "appeal", "stance": "sincere", "token": favour}, {"dice": [1, 1], "skill": 0, "total": 17}, None, S)[1]["turns"][-1]
    at_ask = copied(w)
    at_ask.update(interest=3, patience=3)
    at_ask["objections"][0]["answered"] = at_ask["objections"][1]["shown"] = True
    at_ask["people"]["npc-a"].update(trust=1, respect=3)
    fear = lambda at, fear_, **more: dict(copied(band_scene("appeal", "bargain")["people"]["npc-a"]), fear=fear_, gates=[{"id": "g", "axis": "fear", "at": at, "text": "x", "open": False}], **more)  # noqa: E731
    couple = dict(band_scene("appeal", "bargain"), cast=["npc-a", "npc-b"])
    couple["people"] = {"npc-a": fear(3, 2), "npc-b": fear(9, 0)}
    couple["people"]["npc-a"]["motivations"][0]["id"], couple["people"]["npc-b"]["motivations"][0]["id"] = "a-m1", "b-m1"
    (none1, pair), (word1, same_pair) = (by_hand(couple, {"feel": {"fear": 1}, "speaker": "npc-b", "find": x}) for x in ("b-m1", "a-m1"))
    told_gate = take_turn(dict(w, people={"npc-a": fear(2, 1)}), {"approach": "appeal", "stance": "sincere", "token": dict(favour, kind="secret")}, {})[1]
    lost_out, lost_gate = take_turn(dict(w, simple=True, people={"npc-a": fear(3, 4)}), {"approach": "appeal", "stance": "sincere"}, {"dice": [1, 1], "skill": 0})
    talk = lambda at, fear_, **more: dict(band_scene("appeal", "bargain"), liveAt=at, people={"npc-a": fear(9, fear_)}, **more)  # noqa: E731
    first = talk("19:00", 3)
    first["people"]["npc-a"]["trust"] = 2  # warmer by 2: `by` is 1
    talked = ends_check({"scene": first, "how": "over", "deal": None, "faction": None, "who": "x", "persons": {"npc-a": {"id": "npc-a", "disposition": 1}},
                         "later": {"scene": dict(talk("20:00", 1), id="scn-later", state="done"), "by": 0}}, S)
    logged = lambda i, word, pay, summary: {"id": i, "ts": "2026-12-25T19:00:00Z", "type": word, "characterId": None, "campaignId": "camp-a", "payload": dict(pay, sceneId="scn-d1"), "summary": summary}  # noqa: E731
    toll = {"turn": logged("ev-t1", "social_turn", {"n": 1, "npcId": "npc-hid", "approach": "threaten", "stance": "pressing", "result": "won", "dc": 18, "total": 20, "interest": 3, "patience": 1}, "Threaten, DC 18"),
            "end": logged("ev-e1", "social_end", {"title": "The toll at the bridge", "npcIds": ["npc-see", "npc-hid"], "deal": 3, "how": "over", "turns": 1}, "The toll at the bridge: Yes, at a price, by Sable Orrin")}
    pairs = [
        ("appeal, Pressing", told(w, "appeal", "pressing", [13, 4], 5), (13, 18, "won5", 4, 2, ["o2"], 0, (1, 2, 1, 0), 0)),
        ("appeal, Sincere", told(w, "appeal", "sincere", [14, 4], 5), (13, 19, "won5", 3, 2, ["o2"], 0, (1, 2, 2, 0), 0)),
        ("bargain, Sincere", told(w, "bargain", "sincere", [3, 18], 5), (20, 8, "lost5", 2, 2, ["o1", "o2"], 0, (1, 1, -1, 0), 0)),
        ("deceive, Pressing", told(w, "deceive", "pressing", [7, 18], 5), (18, 12, "lost5", 2, 1, ["o1", "o2"], 0, (-1, 2, 0, 2), 0)),
        ("a favour that fits", told(w, "appeal", "sincere", [1, 1], 0, token=favour), (None, None, "token", 3, 3, ["o2"], 0, (1, 3, 0, 0), 1)),
        ("the same at Interest 3", told(at3, "appeal", "sincere", [1, 1], 0, token=favour), (None, None, "token", 3, 3, [], 1, (1, 3, 0, 0), 1)),
        ("probe, Guarded", told(found_none, "probe", "guarded", [13, 4], 3, find="motivation"), (14, 16, "won", 2, 3, ["o1"], 1, (1, 2, 0, 0), 0)),
        ("lean.up", told(w, "appeal", "sincere", [4, 9], 5, lean=up, added=3), (13, 17, "won", 3, 2, ["o1"], 1, (1, 2, 2, 0), 0)),
        ("lean.up and lean.down", told(w, "appeal", "sincere", [4, 9], 5, lean=both, added=3), (13, 12, "lost", 2, 2, ["o1"], 1, (1, 2, 0, 0), 0)),
        ("two motivations share an approach", price(two, {"approach": "appeal", "stance": "sincere"})[2], 10),
        ("Patience 1, Pressing", preview(dict(w, patience=1), {"approach": "appeal", "stance": "pressing"})["on"]["lost"]["patience"], -1),
        ("hostile, Frightened, Help", price(dict(w, people={"npc-a": dict(w["people"]["npc-a"], trust=-3)}), {"approach": "appeal", "stance": "sincere", "help": True, "lean": {"up": [], "down": ["Frightened"]}})[3], "flat"),
        ("hostile, and charmed", price(dict(w, people={"npc-a": dict(w["people"]["npc-a"], trust=-3)}), {"approach": "appeal", "stance": "sincere", "attitude": "friendly"})[3], "advantage"),
        ("H", fnv("scn-a1:1:npc-a"), 2822124614), ("S", fnv("%d:reply" % fnv("scn-a1:1:npc-a")), 1436469957),
        ("three draws", [round(next(draws), 9) for _ in range(3)], [0.326440602, 0.834096243, 0.220804482]),
        ("one roll: +5 against 15", (simple("flat"), simple("up"), simple("down")), (220, 319, 121)), ("+20 and -9", (simple("flat", 20), simple("flat", -9)), (400, 0)),
        ("ledger", tags_of("evidence", "The stolen ledger, with the judge's seal", {"tags": list(_TAGS.items())}), ["law", "truth"]),
        ("the order of answers", ranked, [("object", 20), ("test", 18), ("ask", 16), ("offer", 14), ("leave", 14), ("stall", 0), ("warn", -12)]),
        ("strongest", strongest_of(fourth["people"]["npc-a"]), "suspicion+"),
        ("the cue's picks", [int(next(cues) * n) for n in (len(looks[0]), len(looks[1]), len(looks[0]))] and cue_for(fourth, fourth["people"]["npc-a"], "object", "scn-a1:1:npc-a", S)[:4], "Look"),
        ("the line of the fourth move", fourth_line, {"n": 1, "heroId": "hero-a", "approach": "deceive", "stance": "pressing", "result": "lost5", "dc": 18, "total": 12, "token": None, "moveId": "ev-1", "replies": {
            "npc-a": {"move": "object", "cue": "Weighing every word. Says it again, slower, as if you had not heard, on their last scrap of patience."}}}),
        ("and it is their last answer", fourth_after["people"]["npc-a"]["reply"], "object"),
        ("the favour at Interest 3, in the line", [token_line[k] for k in ("result", "dc", "total", "token")], ["token", None, None, {"id": "f", "kind": "favour", "text": "x"}]),
        ("the answers with no last one, and after `ask`", [[(r["move"], r["score"]) for r in rank(at_ask, dict(at_ask["people"]["npc-a"], reply=x), "scn-a1:1:npc-a")] for x in (None, "ask")],
         [[("ask", 24), ("offer", 22), ("object", 20), ("test", 6), ("stall", 0), ("warn", -12)], [("offer", 22), ("object", 20), ("ask", 14), ("test", 6), ("stall", 0), ("warn", -12)]]),
        ("a change that touches two", (none1, [pair["people"][i]["fear"] for i in ("npc-a", "npc-b")], pair["people"]["npc-a"]["gates"][0]["open"], pair["speaker"], pair["people"]["npc-b"]["motivations"][0]["found"]), (None, [3, 0], True, "npc-b", True)),
        ("and one that finds what only the other has", (word1, same_pair["people"]["npc-a"]["fear"], same_pair["speaker"]), ("change", 2, "npc-a")),
        ("a secret that fits opens a gate", [(p["fear"], p["gates"][0]["open"]) for p in [told_gate["people"]["npc-a"]]], [(2, True)]),
        ("a gate in a simple scene, on a roll that is lost", (lost_out["result"], lost_gate["people"]["npc-a"]["gates"][0]["open"]), ("lost", True)),
        ("a second talk, and one written late", [(r["disposition"], r["social"]["fear"], [x["at"] for x in r["social"]["talks"]]) for r in (talked["after"]["npc-a"], talked["later"]["after"], talked["later"]["late"])],
         [(2, 3, ["19:00"]), (2, 1, ["19:00", "20:00"]), (2, 1, ["20:00", "19:00"])]),
        ("the thread of a rumour", talked["open"], [{"kind": "rumour", "key": "rumour:scn-band"}]),
        ("the lines of a talk that is over, as the contract types them", [log_check(toll, {"id": "scn-d1", "title": "The toll at the bridge"}, {"npc-see": {"name": "Wick"}, "npc-hid": {"name": "Sable Orrin", "shown": False}}, "camp-a"),
                                                                          cut(toll["end"])["payload"], cut_judge(cut(toll["end"]), toll["end"]), cut_judge(dict(cut(toll["end"]), payload={"sceneId": "scn-d1", "title": "The toll at the bridge", "deal": 3}), toll["end"]) != []],
         [None, {"sceneId": "scn-d1", "title": "The toll at the bridge"}, [], True]),
        ("the notices of a talk that is over", [notices_judge({"status": 200, "raw": json.dumps({"changes": [{"rev": r, "kind": k, "id": None, "by": None, "at": 1} for r, k in at]}), "since": 9, "opened": 11, "closed": 12},
                                                              {"kind": "changes", "told": [(11, None), (12, None)]}) == [] for at in ([(10, "pages"), (11, "scenes"), (12, "scenes"), (13, "pages")], [(10, "pages"), (11, "scenes"), (13, "pages")])], [True, False]),
        ("the rumour's draw", int(next(stream("scn-a1:end", "rumour")) * 10 ** 9), 996672504),
        ("disposition 5, affection -5", (person(5, -5)["trust"], person(5, -5)["affection"]), (5, 0)), ("disposition -8, affection 2", [person(-8, 2)[k] for k in ("start", "trust", "affection")], [-5, -5, 0]),
        ("a pitfall that is a motivation's", one_pit["pitfalls"], []), ("the archetype's own", [p["id"] for p in person(0, 0)["pitfalls"]], ["p1"]),
        ("a promise", hand_check(hand, S)["want"][0]["text"], "Kept a promise to Wick: come back"),
        ("a simple scene lost, and won", (ended(3), ended(4)), ({"how": "over", "deal": 1, "id": "no"}, {"how": "over", "deal": 4, "id": "yes"})),
        ("regard at 6, and at -5", (settle({"disposition": 6}, dict(w, liveAt="1"), "npc-a", 1)["disposition"], settle({"disposition": -5}, dict(w, liveAt="1"), "npc-a", -1)["disposition"]), (6, -5)),
    ]
    out, solver = ["%s: %r and not %r" % (what, got, want) for what, got, want in pairs if got != want], Solver()
    exact = {}
    for key, (ask, probe, wins) in BAND_LINES.items():
        done, rolls = solver.ends(key[2], key[3], ask, probe)
        exact[key] = 100 * (done[4] + done[5])
        if abs(exact[key] - wins) > 0.0501 or abs(sum(done.values()) - 1) > 1e-9 or rolls > MOST_ROLLS:
            out.append("band %s: %.3f in 100, %.2f rolls, and the contract says %.1f" % (key, exact[key], rolls, wins))
    return out


# One rule of this file changed in its own text: (file it must show in, what, the text, the text put there). The planted
# run is then the honest answer of an app with that one rule wrong, and the lane must call its requirement not done.
MUTANTS = (
    ("turns.jsonl", "a token's line has the total that was typed", 'written(play(scene, move, "token", notes), out, S)', 'written(play(scene, move, "token", notes), dict(out, total=dice.get("total")), S)'),
    ("turns.jsonl", "the answers are ranked as if nobody had answered before", 'best = rank(s, person, seed)[0]["move"]', 'best = rank(s, dict(person, reply=None), seed)[0]["move"]'),
    ("turns.jsonl", "only the speaker answers", '    for i in s["cast"]:\n        person, seed', '    for i in [s["speaker"]]:\n        person, seed'),
    ("turns.jsonl", "the answer is not kept with the person", 's["people"][i]["reply"] = r["move"]', "pass"),
    ("turns.jsonl", "everybody's line is of the turn before", '"%s:%d:%s" % (s["id"], line["n"], i)', '"%s:%d:%s" % (s["id"], line["n"] - 1, i)'),
    ("turns.jsonl", "a simple scene writes down Sincere", '"stance": stance, "result": result,', '"stance": "sincere" if s["simple"] else stance, "result": result,'),
    ("turns.jsonl", "a token that did not fit is not written down", 'for k in ("id", "kind", "text")} if token else None, "moveId"', 'for k in ("id", "kind", "text")} if token and result == "token" else None, "moveId"'),
    ("turns.jsonl", "the move's id is not written down", '"moveId": move.get("id")})', '"moveId": None})'),
    ("turns.jsonl", "no gate is looked at after a token", '    open_gates(person, notes)\n    s["turns"].append({"n": n, "heroId"', '    result == "token" or open_gates(person, notes)\n    s["turns"].append({"n": n, "heroId"'),
    ("turns.jsonl", "no gate is looked at in a simple scene", '    open_gates(person, notes)\n    s["turns"].append({"n": n, "heroId"', '    s["simple"] or open_gates(person, notes)\n    s["turns"].append({"n": n, "heroId"'),
    ("hands.jsonl", "only the new speaker's gates are looked at", "        open_gates(first, before)", "        pass"),
    ("hands.jsonl", "`find` looks at the speaker from before", 'next((x for x in person["motivations"] + person["pitfalls"] if x["id"] == change["find"])', 'next((x for x in first["motivations"] + first["pitfalls"] if x["id"] == change["find"])'),
    ("hands.jsonl", "a turn among the steps does not say whose it was", "out, after = take_turn(scene, ask[\"move\"], ask[\"dice\"], notes, S)", "out, after = take_turn(scene, dict(ask[\"move\"], heroId=None), ask[\"dice\"], notes, S)"),
    ("turns.jsonl", "a standing objection adds nothing", '("objection", 2, asks', '("objection", 0, asks'),
    ("turns.jsonl", "a found motivation is worth 2", '("motivation", -5,', '("motivation", -2,'),
    ("turns.jsonl", "one stumbled on is worth 5", '("stumbled", -2,', '("stumbled", -5,'),
    ("turns.jsonl", "a pitfall counts beside a motivation", "bool(put_off) and not moved", "bool(put_off)"),
    ("turns.jsonl", "a Guarded Probe is no easier", '("guarded", -2,', '("guarded", 0,'),
    ("turns.jsonl", "a token that does not fit is worth nothing", '("token", -2,', '("token", 0,'),
    ("turns.jsonl", "Suspicion is not in the DC", '("suspicion", person["suspicion"], True)', '("suspicion", 0, True)'),
    ("turns.jsonl", "`flat` is not looked at", '15 if scene["flat"] else', '15 if False else'),
    ("turns.jsonl", "Advantage and Disadvantage are counted against each other", '"disadvantage" if down and not up', '"disadvantage" if down and not bool(move.get("help"))'),
    ("turns.jsonl", "Help gives nothing", 'or bool(move.get("help")) or', "or"),
    ("turns.jsonl", "the DM's word on the attitude is not looked at", 'move.get("attitude") or attitude_of', "attitude_of"),
    ("turns.jsonl", "`added` is left out of the total", '+ (dice.get("added") or 0)', "+ 0"),
    ("turns.jsonl", "`added` is counted on top of real dice", 'nat, total = None, dice["total"]', 'nat, total = None, dice["total"] + (dice.get("added") or 0)'),
    ("turns.jsonl", "Guarded succeeds by 5", 'and move["stance"] != "guarded" else "won"', 'else "won"'),
    ("turns.jsonl", "a bad failure begins at 4", 'margin <= -5 and', "margin <= -4 and"),
    ("turns.jsonl", "a success by 5 begins at 6", '"won5" if margin >= 5', '"won5" if margin >= 6'),
    ("turns.jsonl", "Pressing always gains 2", 'stance == "pressing" and known else 1', 'stance == "pressing" else 1'),
    ("turns.jsonl", "Pressing costs 1", 'cost = 2 if stance == "pressing" else 1', "cost = 1"),
    ("turns.jsonl", "a success by 5 spares Patience past an objection", '-1 if stood or result == "won" else 0', '-1 if result == "won" else 0'),
    ("turns.jsonl", "a bad failure always costs Interest", '"interest", 0 if left else -1', '"interest", -1'),
    ("turns.jsonl", "the next objection stays hidden", "if left and says_next:", "if False:"),
    ("turns.jsonl", "a token shows the next one from 3 on", "says_next=low)", "says_next=True)"),
    ("turns.jsonl", "a token adds 1 Interest from 3 on", '+= 1 if low else 0', '+= 1 if s["interest"] < 5 else 0'),
    ("turns.jsonl", "a token's own feeling is left out", 'TOKEN_FEELS = {"evidence": {"respect": 1}', 'TOKEN_FEELS = {"evidence": {}'),
    ("turns.jsonl", "`answers` is not looked at", 'if token.get("answers") is not None:', "if False:"),
    ("turns.jsonl", "a token is played twice", 'return "token_spent"', "pass"),
    ("turns.jsonl", "Help is had twice", 'return "help_spent"', "pass"),
    ("turns.jsonl", "a Probe with nothing left to find", 'return "nothing_left"', "return None"),
    ("turns.jsonl", "a scene that is over goes on", 'return "over"', "pass"),
    ("turns.jsonl", "a failed lie adds 1", 'add(person, "suspicion", 2, 0, 5, notes)', 'add(person, "suspicion", 1, 0, 5, notes)'),
    ("turns.jsonl", "a Guarded lie is suspected", 'if not ok and stance != "guarded":', "if not ok:"),
    ("turns.jsonl", "a claim is not kept", 'if ok and is_text(move.get("claim")):', "if False:"),
    ("turns.jsonl", "Sincere doubles nothing", "by * 2 if stance", "by * 1 if stance"),
    ("turns.jsonl", "Sincere doubles respect too", 'and axis in ("trust", "affection") else by', "else by"),
    ("turns.jsonl", "a very bad failure has the feelings of a plain one", 'table.get(result, table.get(result.rstrip("5"), []))', 'table.get(result.rstrip("5"), [])'),
    ("turns.jsonl", "a gate never opens", 'g["open"] = notes["gate"] = True', "pass"),
    ("turns.jsonl", "trying an approach finds nothing out", 'x["found"] = x["found"] or x["approach"] == approach', "pass"),
    ("turns.jsonl", "a feeling of one archetype is another", '"scholar": ("won A+1", "won R+1", "won T-1 A-1 F+1; lost A-1"', '"scholar": ("won A+1", "won R+1", "won T-1 A-1 F+1; lost A-2"'),
    ("simple.jsonl", "a hostile person is no harder", 'down = attitude == "hostile" or', "down ="),
    ("simple.jsonl", "a simple scene is always at 15", 'max(15, person["int"])', '(15 if scene["simple"] else max(15, person["int"]))'),
    (CATCH, "a lie shown up adds 1", '"suspicion", 2, 0, 5, {})', '"suspicion", 1, 0, 5, {})'),
    (CATCH, "a fact as old as the claim shows it up", 'fact["turn"] <= claim["turn"]', 'fact["turn"] < claim["turn"]'),
    ("hands.jsonl", "taking back leaves `helped` or the people", 'STEP_FIELDS = ("interest", "patience", "helped", "objections", "people",', 'STEP_FIELDS = ("interest", "patience", "objections",'),
    ("hands.jsonl", "taking back leaves the move heard", 'if h["id"] != gone["moveId"]', "if True"),
    ("hands.jsonl", "taking back puts the title back too", 's.update({k: copied(before[k]) for k in STEP_FIELDS})', 's.update({k: copied(before[k]) for k in STEP_FIELDS + ("showInterest", "title", "tokens", "leans")})'),
    ("hands.jsonl", "two steps can be taken back", 'before, last = None, "back"', 'before, last = was, "back"'),
    ("hand.jsonl", "a secret that was used is kept", 'if pay(e).get("threadKey") in used:', "if False:"),
    ("hand.jsonl", "what was played is kept", 'for t in out if t[0] not in played', "for t in out"),
    ("hand.jsonl", "oldest first", "newest = events[::-1]", "newest = events"),
    ("hand.jsonl", "a fight that was won before the last one", 'fight = next((e for e in newest if e["type"] == "encounter_end")', 'fight = next((e for e in newest if e["type"] == "encounter_end" and pay(e).get("outcome") == "won")'),
    ("tokens.jsonl", "only the kind's own tags", " or any(w in words or w + \"s\" in words for w in own)", ""),
    ("tokens.jsonl", "a word with an s is not known", 'w in words or w + "s" in words', "w in words"),
    ("tokens.jsonl", "only the first that stands is looked at", "for o in standing(scene) if set(", "for o in standing(scene)[:1] if set("),
    (CATCH, "no gate is looked at when a lie is shown up", 'open_gates(s["people"][claim["npcId"]], {})', "pass"),
    ("replies.jsonl", "`ask` is left out", 'can = {"agree"', 'can = {"ask": False, "agree"'),
    ("replies.jsonl", "`agree` at Interest 3 past an objection", "interest == 3 and not stood", "interest == 3"),
    ("replies.jsonl", "`leave` at any Patience", "patience <= 1 and interest <= 3", "interest <= 3"),
    ("replies.jsonl", "Suspicion weighs nothing", '- 2 * risk_w * cost * person["suspicion"]', ""),
    ("replies.jsonl", "the last answer is no worse", '(10 if person.get("reply") == name else 0)', "0"),
    ("replies.jsonl", "ties go by the table's order", "rows.append((-score, next(draws), name))", "rows.append((-score, len(rows), name))"),
    ("replies.jsonl", "a strongest feeling of 1", "abs(person[axis]) >= 2 else", "abs(person[axis]) >= 1 else"),
    ("replies.jsonl", "a lean of one archetype", '"warn": -2})}', '"warn": -1})}'),
    ("opens.jsonl", "a pitfall that is a motivation's stays", 'if p["approach"] not in asks]', "]"),
    ("opens.jsonl", "the archetype's pitfall is filled in after", 'with_found(copied(social.get("pitfalls") or fills["pitfalls"]))', 'with_found(copied([x for x in social.get("pitfalls") or [] if x["approach"] not in {m["approach"] for m in motivations}] or fills["pitfalls"]))'),
    ("opens.jsonl", "affection is not made to fit", '"affection": start - trust,', '"affection": social.get("affection") or 0,'),
    ("opens.jsonl", "a gate stays open", "dict(g, open=False)", "dict(g)"),
    ("opens.jsonl", "nothing is said aloud", 'objections[0]["shown"] = True\n    after', "pass\n    after"),
    ("ends.jsonl", "a simple scene is any other", 'if not s["simple"] else 4', "if True else 4"),
    ("ends.jsonl", "regard moves by 2", "max(d, min(5, d + 1))", "max(d, min(5, d + 2))"),
    ("ends.jsonl", "a regard beyond 5 is pulled back", "max(d, min(5, d + 1))", "min(5, d + 1)"),
    ("ends.jsonl", "`talks` is not looked at", 'if any(t["id"] == scene["id"] for t in talks):', "if False:"),
    ("ends.jsonl", "only the last of `talks` is looked at", 'if any(t["id"] == scene["id"] for t in talks):', 'if any(t["id"] == scene["id"] for t in talks[-1:]):'),
    ("ends.jsonl", "a late talk sets the feelings too", 'if not any(t["at"] > scene["liveAt"] for t in talks):', "if True:"),
    ("ends.jsonl", "what was found is not kept", 'social[k] = copied(p[k])', "pass"),
    ("ends.jsonl", "all talks are kept", '"at": scene["liveAt"]}])[-20:]', '"at": scene["liveAt"]}])'),
    ("ends.jsonl", "a faction moves at any deal", "step = {0: -1, 4: 1, 5: 1}.get(deal)", "step = {0: -1, 4: 1, 5: 1}.get(deal, 1)"),
    ("ends.jsonl", "the others' regard moves by the deal too", 'if i == s["speaker"] else 0', "if True else 0"),
)


def _mutant(source, old, new):
    if source.count(old) < 1:
        raise AssertionError("a mutant's text is not in this file: %s" % old)
    mod = types.ModuleType("g5_mutant")
    mod.__file__ = os.path.abspath(__file__)
    exec(compile(source.replace(old, new, 1), "g5_mutant", "exec"), mod.__dict__)
    return mod


def selftest():
    """Every verdict word this lane can say, each control, each veto, each rule and each aimed check, reached by a planted run."""
    global grade_file, grade_row
    whole, single, memo, lines = grade_file, grade_row, {}, {}

    def once(name, rows, band_rows, S):
        """The planted runs share most of their files: a list already graded by this judge is not graded again."""
        at = (name, id(rows), len(rows), id(band_rows) if name == "play.jsonl" else 0, id(KINDS[name]["judge"]), id(KINDS[name]["check"]))
        if at not in memo:
            memo[at] = (rows, band_rows, whole(name, rows, band_rows, S), dict(KINDS[name]))  # kept, so an id stays its own
        return memo[at][2]

    def line_once(name, row, n, S):
        """Nor is a line that another planted run held too. Not where a line's truth needs the lines beside it."""
        if not isinstance(row, dict) or name in ("band.jsonl", "play.jsonl", "posts.jsonl"):
            return single(name, row, n, S)
        at = (name, id(row), id(S), id(KINDS[name]["judge"]))
        if at not in lines:
            lines[at] = (row, S, KINDS[name]["judge"], single(name, row, n, S))
        u = lines[at][3]
        return dict(u, selfcheck=list(u["selfcheck"]))

    grade_file, grade_row = once, line_once
    try:
        return _selftest()
    finally:
        grade_file, grade_row = whole, single


def _selftest():
    S, problems = social_from(PLANTED)
    problems += _prereg_problems()
    if problems:
        for p in problems:
            print("  FAIL %s selftest: %s" % (LANE, p))
        return 1
    good = _honest_files(S)
    as_it_was = json.dumps(good, sort_keys=True)
    breaks = {w: _broken_files(good, S, w) for w in BREAKS}
    bad = ran = 0

    def brk(files):
        """The six broken runs of a planted one: only the files that are not the honest run's are made anew."""
        if all(files[n] is good[n] for n in FILES):
            return breaks
        return {w: dict({n: files[n] for n in FILES}, **{BREAK_FILE[w]: breaks[w][BREAK_FILE[w]] if files[BREAK_FILE[w]] is good[BREAK_FILE[w]] else _broken_files(files, S, w)[BREAK_FILE[w]]}) for w in BREAKS}

    def case(want, run, what, reqs=None, says=None, social=S, social_problems=()):
        nonlocal bad, ran
        got = evaluate(run, social, social_problems)
        failing = sorted(r for r in REQUIREMENTS if got["requirements"][r]["wrong"])
        ok = got["verdict"] == want and (want != "VOID" or got["n"] == 0) and (reqs is None or failing == sorted(reqs)) and (says is None or says in got["why"])
        bad, ran = bad + (not ok), ran + 1
        print("  %s %s selftest: want %-9s got %-9s %s" % ("ok  " if ok else "FAIL", LANE, want, got["verdict"], what))
        if not ok:
            print("       why: %s | failing: %s" % (got["why"][:900], failing))
        return got

    def swap(name, fn):
        return dict(good, **{name: fn(list(good[name]))})  # a line that is changed is a new one: looked at again at the end

    def planted(want, files, what, **kw):
        return case(want, _run(files, brk(files)), what, **kw)

    passed = case("PASS", _run(good, breaks, mode="counted"), "the honest run, with six breaks that fail", reqs=[])
    if passed["verdict"] != "PASS":
        return 1
    for word, req in BREAKS.items():
        case("FAIL", _run(breaks[word], breaks), "five of six: the %s break as the run itself" % word, reqs=[req])

    # one rule wrong in an app that is right in all else
    with open(os.path.abspath(__file__), encoding="utf-8") as fh:
        source = fh.read()
    source = source[:source.index("# One rule of this file changed in its own text")]
    for view, what, old, new in MUTANTS:
        m, name = _mutant(source, old, new), SOURCE.get(view, view)
        rows = []
        for row in good[name]:
            try:
                got = m._honest_row(name, row, S)
                rows.append(row if got == row else got)
            except Exception as e:  # noqa: BLE001 - an app that throws on a case writes app_error
                rows.append(dict(row, app_error="threw %s" % type(e).__name__))
        files = dict(good, **{name: rows})
        case("FAIL", _run(files, breaks), "one rule wrong: %s: %s" % (name, what), reqs=[REQ_OF[view]])

    # every graded unit right, one that the contract leaves open
    unsaid = [{"id": "e1", "type": "secret_used", "characterId": "hero-a", "payload": {}}, {"id": "e2", "type": "secret_learned", "characterId": "hero-a", "payload": {"what": "The abbot drinks"}}]
    planted("MARGINAL", swap("hand.jsonl", lambda rows: rows + [{"id": "open", "heroId": "hero-a", "events": unsaid, "pages": [], "given": [], "played": [], "tokens": []}]),
            "every graded unit right, one unit the contract does not let the lane grade", reqs=[])
    odd = copied(PLANTED)
    odd["archetypes"]["scholar"]["feels"]["appeal"] = {"won": {"affection": 2}}
    case("MARGINAL", _run(good, breaks), "every graded unit right, and social.json has another number than the contract", reqs=[], says="archetypes.scholar.feels.appeal.won", social=social_from(odd)[0])

    # too few
    planted("STARVED", swap("simple.jsonl", lambda rows: rows[:20]), "the command wrote 20 simple lines against a least of 36")
    planted("MEASURING", swap("hand.jsonl", lambda rows: rows[:4] * 7), "padding: 28 hand lines are 4 units", says="hand.jsonl: 4 of 24")
    more = lambda rows, keep: [r for r in rows if keep(r)] + [dict(r, id="z" + r["id"], scene=dict(r["scene"], title="Again")) for r in rows if keep(r)]  # noqa: E731
    planted("MEASURING", swap("turns.jsonl", lambda rows: more(rows, lambda r: r["out"]["refused"] != "token_spent")), "coverage: a token is never played twice", says="refusals in three lines (of 10): 9 of 10")
    planted("MEASURING", swap("turns.jsonl", lambda rows: more(rows, lambda r: not ((r["dice"].get("added") or 0) < 0))), "coverage: no dice that take away", says="`added` is below 0: 0 of 2")
    walk = next(r for r in good["replies.jsonl"] if r["case"] == "state")
    planted("MEASURING", swap("replies.jsonl", lambda rows: rows[1:] + [_honest_row("replies.jsonl", dict(walk, id="s", seed="other"), S)]), "coverage: one state of the walk is not there", says="(of 432): 431 of 432")
    planted("MEASURING", swap("routes.jsonl", lambda rows: [r for r in rows if not (r["reader"] == "bo" and "/api/health" in r["path"])]), "coverage: one path one reader never asks", says="(of 90): 89 of 90")
    planted("MEASURING", swap("routes.jsonl", lambda rows: [r for r in rows if not (r["reader"] == "everybody" and r["case"] == "done" and "own" in r["path"])]), "coverage: one reader never asks for the log of a talk that is over", says="(of 20): 19 of 20")
    planted("MEASURING", swap("routes.jsonl", lambda rows: [r for r in rows if not (r["reader"] == "bo" and r["case"] == "elsewhere" and shape(r["path"])[0] == "npcs")]), "coverage: one player never asks for the people of another campaign", says="(of 4): 3 of 4")
    planted("MEASURING", swap("routes.jsonl", lambda rows: [r for r in rows if not (r["reader"] == "bo" and r["case"] == "moved" and "own" in r["path"])]), "coverage: one player never reads the whole log after a move", says="(of 12): 11 of 12")
    planted("MEASURING", swap("posts.jsonl", lambda rows: [dict(r, why="long", body=dict(r["body"], payload=dict(r["body"]["payload"], throw="b", say="y" * (300 + n)))) if r["why"] == "used" else r for n, r in enumerate(rows)]), "coverage: dice are never sent twice", says="(of 17): 16 of 17")
    planted("MEASURING", swap("posts.jsonl", lambda rows: [r for r in rows if not (r["why"] == "delete_ready" and r["reader"] == "bo")] + [dict(r, id="z", body=dict(r["body"], title="More")) for r in rows if r["why"] == "put_live"]),
            "coverage: one player never deletes a scene that is ready", says="(of 29): 28 of 29")
    planted("MEASURING", swap("routes.jsonl", lambda rows: [r for r in rows if not (r["reader"] == "bo" and r["case"] == "put_back" and "/stream" in r["path"])]), "coverage: one stream one player never reads", says="(of 56): 55 of 56")
    planted("MEASURING", swap("routes.jsonl", lambda rows: [r for r in rows if not (r["reader"] == "bo" and r["case"] == "moved" and "social_move" in r["path"])]), "coverage: the other player never asks for the move", says="(of 17): 16 of 17")
    planted("MEASURING", swap("hands.jsonl", lambda rows: [_honest_row("hands.jsonl", dict(r, steps=[dict(e, ask=dict(e["ask"], factId="f9")) if e["ask"].get("factId") == "f0" else e for e in r["steps"]]), S)
                                                              if any(e["ask"].get("factId") == "f0" for e in r["steps"]) else r for r in rows]), "coverage: no fact is older than the claim", says="catch: refusals in two steps (of 5): 4 of 5")
    planted("STARVED", swap("band.jsonl", lambda rows: rows[:19]), "a line of the band is not there", says="band.jsonl")

    # what the app answers never stops a run
    planted("FAIL", swap("turns.jsonl", lambda rows: [dict(r, app_error="playTurn threw") for r in rows]), "app_error on lines that read right: wrong whatever else they hold", reqs=["SOC-01"])
    planted("FAIL", swap("opens.jsonl", lambda rows: [dict(r, app_error="threw", refused=None, after=None) for r in rows]), "app_error with null answers", reqs=["SOC-06"])
    planted("FAIL", swap("simple.jsonl", lambda rows: [dict(rows[0], id="dup", wins=7)] + rows), "a line seen twice is right only when both copies are", reqs=["SOC-01"])
    planted("FAIL", swap("hand.jsonl", lambda rows: [None] + rows), "a line that is not JSON", reqs=["SOC-02"])

    # the controls
    for word, name in BREAK_FILE.items():
        case("VOID", _run(good, dict(breaks, **{word: good})), "control: the %s break does not fail" % word, says="cannot see that break")
        case("VOID", _run(good, dict(breaks, **{word: None})), "control: no broken run for %s" % word, says="control: no run")
    for word in BREAK_ALL:
        name = BREAK_FILE[word]
        at = next(i for i, r in enumerate(good[name]) if word == "reply" or r["fact"])
        half = breaks[word][name][:at] + [good[name][at]] + breaks[word][name][at + 1:]
        case("VOID", _run(good, dict(breaks, **{word: dict(good, **{name: half})})), "control: the %s break leaves one line right that it cannot" % word, says="are right that the contract says are wrong")
    case("VOID", _run(good, dict(breaks, end=dict(breaks["end"], **{"opens.jsonl": good["opens.jsonl"][:-1]}))), "control: a break that wrote other cases", says="same cases")
    case("VOID", _run(good, breaks, mode="counted", broken="turn"), "a counted run that is a broken one")
    case("VOID", _run(good, breaks, mode="counted", break_env="leak"), "a counted run with G5_BREAK set")
    case("VOID", _run(good, breaks, mode="counted", stand_in=True), "a counted run on a stand-in")
    case("VOID", _run(good, breaks, mode="counted", clean=False), "the run changed the checkout")
    case("VOID", _run(good, breaks, exit_code=1), "the collect command failed")
    missing = _run(good, breaks)
    missing["files"]["ends.jsonl"] = {"found": False, "rows": [], "lines": 0}
    case("VOID", missing, "no ends.jsonl")
    nomanifest = _run(good, breaks)
    nomanifest["cmanifest"] = None
    case("VOID", nomanifest, "the command left no manifest")
    case("VOID", _run(good, breaks, rows=dict.fromkeys(FILES, 1)), "the manifest's row counts are not the files'")
    case("VOID", _run(good, breaks), "social.json cannot be read", social=None, social_problems=social_from({})[1])
    for what, path, value in (("a tag's words in capitals", ("tags", "law"), ["Seal"]), ("a skill with a capital", ("approaches", "probe", "skills"), ["Insight"]), ("no skills", ("approaches", "appeal"), {}), ("no feelings of a token", ("tokens", "favour"), {"tags": ["honour"]}),
                              ("a goal of two numbers", ("moves", "ask", "goal"), [1, 2]), ("an archetype without weights", ("archetypes", "keeper", "weights"), {}), ("an objection without tags", ("archetypes", "keeper", "objections"), [{"text": "No"}])):
        doc = copied(PLANTED)
        inner = doc
        for k in path[:-1]:
            inner = inner[k]
        inner[path[-1]] = value
        case("VOID", _run(good, breaks), "social.json laid out another way: %s" % what, social=None, social_problems=social_from(doc)[1], says="is not laid out as")
    for name, blind in (("routes.jsonl", lambda row, ctx: []), ("ends.jsonl", lambda row, ctx: ["always wrong"])):
        real = KINDS[name]["judge"]
        KINDS[name]["judge"] = blind
        try:
            case("VOID", _run(good, breaks), "self-check: a judge of %s that gives one answer to all" % name, says="answer was judged")
        finally:
            KINDS[name]["judge"] = real

    # The aimed checks: one line changed in a known way; the unit must be judged wrong, and only its requirement fail.
    def one(name, pick_, change, what, recase=False, want="FAIL", says=None):
        def fn(rows):
            at = next(i for i, r in enumerate(rows) if pick_(r))
            rows[at] = change(copied(rows[at]))
            return rows
        files = swap(name, fn)
        return case(want, _run(files, brk(files) if recase else breaks), "aimed: %s: %s" % (name, what), reqs=[REQ_OF[name]], says=says)

    rolled = lambda r: r["out"]["result"] in RESULTS  # noqa: E731
    one("turns.jsonl", rolled, lambda r: dict(r, again=False), "the same asked twice gave another text")
    one("turns.jsonl", rolled, lambda r: dict(r, kept=False), "the scene handed in was changed")
    one("turns.jsonl", rolled, lambda r: dict(r, seen=dict(r["seen"], dc=r["seen"]["dc"] + 1)), "what is shown before the roll is another DC")
    one("turns.jsonl", rolled, lambda r: dict(r, seen=dict(r["seen"], on=dict(r["seen"]["on"], lost=dict(r["seen"]["on"]["lost"], patience=-3)))), "what a failure would cost is said wrong")
    one("turns.jsonl", lambda r: r["out"]["refused"] == "dice", lambda r: dict(r, seen=NO_SEEN), "bad dice take the preview away")
    one("turns.jsonl", lambda r: r["out"]["refused"], lambda r: dict(r, after=dict(r["after"], turns=[])), "a refusal changes the scene")
    one("turns.jsonl", lambda r: rolled(r) and len(r["scene"]["cast"]) > 1, lambda r: dict(r, after=dict(r["after"], people={i: dict(p, trust=p["trust"] + (i != r["scene"]["speaker"])) for i, p in r["after"]["people"].items()})), "another of the cast is moved")
    one("turns.jsonl", rolled, lambda r: dict(r, after=dict(r["after"], turns=r["scene"]["turns"])), "the turn is not written down")
    last = lambda fn: lambda r: dict(r, after=dict(r["after"], turns=r["after"]["turns"][:-1] + [dict(r["after"]["turns"][-1], **fn(r["after"]["turns"][-1]))]))  # noqa: E731
    for k, v in (("n", 77), ("heroId", "hero-z"), ("approach", "sing"), ("stance", "proud"), ("result", "drawn"), ("dc", 0), ("total", 99), ("token", {"id": "x"}), ("moveId", "ev-0")):
        one("turns.jsonl", rolled, last(lambda x: {k: v}), "the turn's line has another `%s`" % k)
    one("turns.jsonl", rolled, last(lambda x: {"replies": {i: dict(a, cue=a["cue"] + " ") for i, a in x["replies"].items()}}), "the turn's line has another cue")
    one("turns.jsonl", rolled, last(lambda x: {"replies": dict(x["replies"], **{"npc-z": {"move": "ask", "cue": "Hm."}})}), "somebody who is not in the cast answers")
    one("turns.jsonl", lambda r: rolled(r) and r["scene"]["turns"], lambda r: dict(r, after=dict(r["after"], turns=[dict(r["after"]["turns"][0], result="other")] + r["after"]["turns"][1:])), "a line from before is changed")
    one("turns.jsonl", rolled, lambda r: dict(r, after=dict(r["after"], people={i: dict(p, reply=None) for i, p in r["after"]["people"].items()})), "nobody's last answer is kept")
    case("PASS", _run(swap("turns.jsonl", lambda rows: [last(lambda x: {"act": "a1"})(r) if rolled(r) else r for r in rows]), breaks), "a field of the turn's line that the contract does not name", reqs=[])
    one("turns.jsonl", rolled, lambda r: dict(r, move=dict(r["move"], attitude="angry")), "a case with an attitude nobody knows: a broken promise", recase=True)
    one("hands.jsonl", lambda r: True, lambda r: dict(r, steps=r["steps"][:-1] + [dict(r["steps"][-1], after=dict(r["steps"][-1]["after"], patience=9))]), "a step leaves a clock at 9")
    kept = lambda r: "acts" in r["scene"] and any(e["ask"]["do"] == "back" and not e["refused"] for e in r["steps"])  # noqa: E731
    one("hands.jsonl", kept, lambda r: dict(r, steps=[dict(e, after=dict(e["after"], acts=["gone"])) if e["ask"]["do"] == "back" and not e["refused"] else e for e in r["steps"]]), "taking back touches `acts`")
    both = lambda r: len({e["ask"]["do"] == "catch" for e in r["steps"]}) == 2  # noqa: E731
    at_catch = lambda r: next(i for i, e in enumerate(r["steps"]) if e["ask"]["do"] == "catch" and not e["refused"])  # noqa: E731

    def two_ways(change, reqs, what, picked):
        """A line of hands.jsonl with steps of both sorts, and one thing wrong in it."""
        k = next(i for i, r in enumerate(good["hands.jsonl"]) if both(r) and picked(r))
        case("FAIL", _run(swap("hands.jsonl", lambda rows: rows[:k] + [change(rows[k])] + rows[k + 1:]), breaks), "aimed: hands.jsonl: %s" % what, reqs=reqs)
    two_ways(lambda r: dict(r, app_error="threw"), ["SOC-01", "SOC-02"], "an app_error on a line with steps of both sorts is wrong in both", lambda r: True)
    two_ways(lambda r: dict(r, steps=[dict(e, refused="no") if e["ask"]["do"] == "catch" else e for e in r["steps"]]), ["SOC-02"], "a `catch` is refused in a word nobody knows", lambda r: r["steps"][-1]["ask"]["do"] == "catch" and r["steps"][-1]["refused"] and sum(e["ask"]["do"] == "catch" for e in r["steps"]) == 1)

    def wrong_then_on(r):
        """The first `catch` adds nothing, and every step after it is right from there."""
        k, steps, state, before = at_catch(r), copied(r["steps"]), r["scene"], None
        for i, e in enumerate(steps):
            if i > k:
                e["refused"], e["after"] = step_truth(state, before, e["ask"], S, {})
            elif i == k:
                claim = next(c for c in state["claims"] if c["id"] == e["ask"]["claimId"])["npcId"]
                e["after"]["people"][claim]["suspicion"] = state["people"][claim]["suspicion"]
            if e["ask"]["do"] != "set" and not e["refused"]:
                before = None if e["ask"]["do"] == "back" else state
            state = e["after"]
        return dict(r, steps=steps)
    two_ways(wrong_then_on, ["SOC-02"], "a lie shown up adds nothing, and every step after it is right from there", lambda r: any(e["ask"]["do"] == "catch" and not e["refused"] and x["ask"]["do"] in ("hand", "turn") and not x["refused"]
             for e, x in zip(r["steps"], r["steps"][1:])) and r["scene"]["people"]["npc-a"]["suspicion"] < 5 and at_catch(r) + 1 < len(r["steps"]))
    one("hand.jsonl", lambda r: any(t["onlyMine"] for t in r["tokens"]), lambda r: dict(r, tokens=[dict(t, onlyMine=False) for t in r["tokens"]]), "a secret of mine alone is not marked so")
    one("tokens.jsonl", lambda r: r["fact"], lambda r: dict(r, fact=None), "no fact is locked")
    one("tokens.jsonl", lambda r: r["fact"], lambda r: dict(r, objection="o9"), "another objection is answered")
    one("replies.jsonl", lambda r: True, lambda r: dict(r, cue=r["cue"][:-1] + " 3."), "a digit in the line")
    one("replies.jsonl", lambda r: True, lambda r: dict(r, cue=""), "no line to say")
    one("replies.jsonl", lambda r: True, lambda r: dict(r, ranked=[]), "no answer to give")

    # the band: its tolerance and its three gaps
    def wins(changes):
        """The honest band with some lines at other wins, and the scenes of play.jsonl to go with them."""
        rows = []
        for r in good["band.jsonl"]:
            w = changes.get(band_key(r))
            rows.append(r if w is None else dict(r, ends=r["ends"][:10] + "".join("4" if i < round(w * 100) - wins_ten(r) else "2" for i in range(BAND_N - 10))))
        return dict(good, **{"band.jsonl": rows})
    wins_ten = lambda r: sum(c in "45" for c in r["ends"][:10])  # noqa: E731
    P = ("strong", 1, "plain", False)
    case("PASS", _run(wins({P: 47.6}), breaks), "the band: 2.0 over the table is right", reqs=[])
    case("PASS", _run(wins({P: 43.6}), breaks), "the band: 2.0 under the table is right", reqs=[])
    case("FAIL", _run(wins({P: 47.7}), breaks), "the band: 2.1 over is wrong", reqs=["SOC-04"], says="within 2.0 of 45.6")
    case("FAIL", _run(wins({P: 43.5}), breaks), "the band: 2.1 under is wrong", reqs=["SOC-04"])
    flat = {k: dict(BAND_LINES)[k] for k in BAND_LINES}
    for what, shift, says in (("a token is worth 14", {("strong", 5, "plain", True): (7, 4, 73.7)}, "with a token"), ("probing first is worth 9", {("strong", 5, "probe", False): (7, 4, 50.5)}, "probing first"),
                              ("always pressing beats probing first", {("strong", 5, "press", False): (7, 4, 70.0)}, "always pressing")):
        BAND_LINES.update(shift)  # the table itself moved, so that only the gap is wrong
        try:
            case("FAIL", _run(wins({k: v[2] for k, v in shift.items()}), breaks), "the band: %s" % what, reqs=["SOC-04"], says=says)
        finally:
            BAND_LINES.update({k: flat[k] for k in shift})
    one("band.jsonl", lambda r: True, lambda r: dict(r, rolls=6 * BAND_N + 1), "more than 6 rolls a scene")
    one("band.jsonl", lambda r: True, lambda r: dict(r, ends=r["ends"][:-1] + "7"), "an Interest of 7")

    def party(way, token, act, what, says):
        """A play line of one party that does something else: the scene is played on from there by the rules."""
        row = next(r for r in good["play.jsonl"] if (lambda b: (b["policy"], b["token"]) == (way, token))(next(b for b in good["band.jsonl"] if b["id"] == r["band"])))
        scene, turns = row["start"], []
        while scene["interest"] < 4 and scene["patience"] > 0:
            move, dice = act(copied(row["turns"][0]["move"]), len(turns), next(a for a in ASKING if a != row["start"]["people"]["npc-a"]["motivations"][0]["approach"])), dict(row["turns"][0]["dice"], dice=[2, 2])
            out, scene = take_turn(scene, move, dice)
            turns.append({"move": move, "dice": dice, "out": out, "after": scene})
        case("FAIL", _run(dict(good, **{"play.jsonl": [dict(r, turns=turns, end=scene["interest"]) if r is row else r for r in good["play.jsonl"]]}), breaks), "aimed: play.jsonl: %s" % what, reqs=["SOC-04"], says=says)
    party("plain", False, lambda m, i, a: dict(m, approach=a), "the plain party tries again what just failed", "is not what the party")
    party("plain", False, lambda m, i, a: dict(m, approach=ASKING[i], stance="guarded"), "the plain party is Guarded", "is not what the party")
    party("press", False, lambda m, i, a: dict(m, approach=ASKING[i], stance="sincere"), "a party that always presses does not", "is not what the party")
    party("probe", False, lambda m, i, a: dict(m, approach=ASKING[i], stance="sincere", find=None), "a party that probes first does not", "is not what the party")
    party("plain", True, lambda m, i, a: dict(m, approach=ASKING[i], token=None), "a party with a token does not play it", "the token is not played")
    one("play.jsonl", lambda r: True, lambda r: dict(r, turns=[dict(t, dice=dict(t["dice"], skill=9)) for t in r["turns"]]), "the skill handed in is not the line's")
    one("play.jsonl", lambda r: True, lambda r: dict(r, turns=r["turns"][:-1]), "the scene stops too soon")
    one("play.jsonl", lambda r: True, lambda r: dict(r, end=(r["end"] + 1) % 6), "`end` is not where the scene ended")
    one("play.jsonl", lambda r: True, lambda r: dict(r, start=dict(r["start"], patience=4)), "the scene starts with Patience 4")

    # what a phone is sent
    def ask(reader, path, case_):
        return lambda r: r["reader"] == reader and shape(r["path"])[0] == path and r["case"] == case_

    def edit(fn):
        """The raw answer read, changed and written again."""
        def change(r):
            doc = json.loads(r["raw"])
            return dict(r, raw=json.dumps(fn(doc) or doc))
        return change
    say = lambda key, value: edit(lambda d: d[0].update({key: value}))  # noqa: E731
    R = "routes.jsonl"
    one(R, ask("ann", "scenes", "live"), say("patience", 2), "`patience` is sent as a number")
    one(R, ask("ann", "scenes", "live"), say("patienceBand", "plenty"), "another band of patience")
    one(R, ask("ann", "scenes", "live"), edit(lambda d: d[1].update(interest=2)), "Interest is sent where the DM did not tick it")
    one(R, ask("ann", "scenes", "person"), say("interest", 2), "Interest is sent for a tick that is text")
    one(R, ask("ann", "scenes", "live"), edit(lambda d: d[0]["objections"][0].update(id="o2")), "an objection's id tells that one is held back")
    one(R, ask("ann", "scenes", "live"), edit(lambda d: d[0]["cast"][1].update(name="Umbra")), "a hidden person has a name")
    one(R, ask("ann", "scenes", "live"), edit(lambda d: d[0]["cast"][2].update(name="Someone")), "a person with no `shown` is taken for hidden")
    one(R, ask("ann", "scenes", "live"), say("played", ["k9", "k8"]), "the other hero's played token is told")
    one(R, ask("bo", "scenes", "live"), edit(lambda d: d[0]["tokens"].append({"id": "k1", "kind": "prep", "text": "x"})), "another hero's token is sent")
    one(R, ask("everybody", "scenes", "live"), say("heard", [{"id": "ev1", "what": "done"}]), "everybody is told of one hero's move")
    one(R, ask("ann", "scenes", "live"), say("updatedAt", " "), "a scene with a blank updatedAt")
    one(R, ask("ann", "scenes", "live"), edit(lambda d: d[1:]), "a live scene is not sent")
    one(R, ask("ann", "scenes", "ready"), lambda r: dict(r, raw="[]"), "the live scene that stood before the case is not sent")
    one(R, ask("ann", "scenes/id", "live"), lambda r: dict(r, status=404, raw="{}"), "a live scene is not found by its id")
    one(R, ask("ann", "scenes/id", "ready"), lambda r: dict(r, status=403), "a scene that is ready is refused in other words than one that is nobody's")
    one(R, ask("ann", "scenes/id", "elsewhere"), lambda r: dict(r, raw=r["raw"].replace("no record", "not yours")), "a scene of another table is told apart")
    one(R, ask("unseated", "scenes", "live"), lambda r: dict(r, raw='[{"id":"scn-open"}]'), "a device that has not joined is sent a scene")
    one(R, ask("bo", "scenes", "put_back"), edit(lambda d: d + [dict(d[0], id="scn-back")]), "a scene put back is still sent")
    one(R, ask("ann", "scenes", "damaged"), edit(lambda d: d + [dict(d[0], id="scn-cut")]), "a scene whose file was cut is sent")
    one(R, ask("ann", "scenes", "gone"), edit(lambda d: d[0]["cast"][2].update(name="Old Marl")), "the one who was deleted still has a name")
    one(R, ask("ann", "scenes", "gone"), edit(lambda d: d[0]["cast"][0].update(name="Someone")), "one of the cast who still stands is Someone")

    def notes(fn, frame=0):
        """The notices of an answer, changed."""
        def change(r):
            if "/changes" in r["path"]:
                doc = json.loads(r["raw"])
                return dict(r, raw=json.dumps(dict(doc, changes=fn(doc["changes"]))))
            docs = [json.loads(x[5:]) for x in r["raw"].splitlines() if x.startswith("data:")]
            docs[frame]["changes"] = fn(docs[frame]["changes"])
            return dict(r, raw="".join("data: %s\n\n" % json.dumps(d) for d in docs))
        return change
    note = lambda rev, i=None: {"rev": rev, "kind": "scenes", "id": i, "by": None, "at": 1.5}  # noqa: E731
    others = lambda n: [x for x in n if x["kind"] != "scenes"]  # noqa: E731
    for w in ("changes since", "stream since"):
        said = w.split()[0]
        one(R, ask("ann", w, "ready"), notes(lambda n: n + [note(10)]), "%s: a talk that is made ready is announced" % said, says="notices of the kind")
        one(R, ask("bo", w, "elsewhere"), notes(lambda n: n + [note(11)]), "%s: another table's talk is announced" % said, says="notices of the kind")
        one(R, ask("unseated", w, "removed"), notes(lambda n: n + [note(11)]), "%s: a talk that was thrown away is announced" % said, says="notices of the kind")
        one(R, ask("ann", w, "done"), notes(lambda n: n[:-1]), "%s: only the opening is announced, and not the end" % said, says="should be at [11, 12]")
        one(R, ask("everybody", w, "put_back"), notes(lambda n: others(n) + [note(11), note(13)]), "%s: the end is announced at another revision" % said, says="should be at [11, 12]")
        one(R, ask("ann", w, "done"), notes(lambda n: others(n) + [note(11, "scn-done"), note(12)]), "%s: a notice names a scene that is over" % said, says="should name null")
        one(R, ask("bo", w, "damaged"), notes(lambda n: others(n) + [note(11, "scn-cut")]), "%s: a notice names a scene whose file was cut" % said, says="should name null")
        one(R, ask("unseated", w, "live"), notes(lambda n: others(n) + [note(11, "scn-open")]), "%s: a device that has not joined is told the scene's id" % said, says="should name null")
        one(R, ask("ann", w, "live"), notes(lambda n: others(n) + [note(11)]), "%s: the opening does not say which scene" % said, says="should name")
        one(R, ask("ann", w, "gone"), notes(lambda n: others(n) + [note(11, "scn-stand")]), "%s: the opening names another scene" % said, says="scn-gone")
        one(R, ask("ann", w, "moved"), notes(lambda n: n + [note(14, "scn-moved")]), "%s: a move is announced" % said, says="notices of the kind")
        one(R, ask("bo", w, "person"), notes(lambda n: n + [note(12)]), "%s: a person is announced as a scene" % said, says="notices of the kind")
        one(R, ask("ann", w, "live"), notes(lambda n: [dict(x, rev="11") for x in n]), "%s: a revision that is text" % said, says="notices are not in")
    one(R, ask("ann", "stream since", "ready"), lambda r: dict(r, raw=r["raw"].split("\n\n")[0] + "\n\n"), "a stream that was not read to its end", says="was not read up to")
    one(R, ask("ann", "stream since", "done"), notes(lambda n: [note(12)] + n, 1), "the end is announced twice", says="notices of the kind")
    line = lambda t, hero, **pay: lambda r: dict(r, raw=json.dumps([{"id": "e", "type": t, "characterId": hero, "payload": pay}]))  # noqa: E731
    one(R, ask("bo", MOVES_ASKED, "moved"), line("social_move", "hero-a"), "one player is sent the other's move", says="is told of the move")
    one(R, ask("unseated", MOVES_ASKED, "moved"), line("social_move", "hero-a"), "a device that has not joined is sent a move", says="is told of the move")
    one(R, ask("ann", MOVES_ASKED, "moved"), lambda r: dict(r, raw="[]"), "a player is not sent their own move", says="0 lines")
    one(R, ask("dm", MOVES_ASKED, "moved"), lambda r: dict(r, raw="[]"), "the DM is not sent a move", says="0 lines")
    one(R, ask("dm", MOVES_ASKED, "moved"), edit(lambda d: d * 2), "the DM is sent one move twice", says="2 lines")
    one(R, ask("ann", MOVES_ASKED, "moved"), edit(lambda d: d[0]["payload"].update(say="Something else")), "a move comes back with other words", says="payload.say")
    one(R, ask("ann", MOVES_ASKED, "live"), line("social_move", "hero-a"), "a move nobody posted", says="should be 0")
    one(R, ask("ann", "events limit", "live"), line("social_move", "hero-a"), "a move is sent to who did not ask for it")
    one(R, ask("bo", "scenes", "moved"), say("title", "Let us pass the bridge"), "one player is sent the words of the other's move", says="is sent")
    one(R, ask("ann", "events limit type=social_turn", "live"), line("social_turn", "hero-a"), "a player is sent a turn")
    one(R, ask("ann", "events limit type=social_end", "live"), line("social_end", None, sceneId="scn-open", title="Talk of open"), "a player is told of an end that nobody posted", says="nobody posted")
    # the lines of a turn and of an end (Amendment 2, P1): a server with one thing wrong, on every line where it shows
    told = next(r["told"] for r in good[R] if r["told"])
    phone = lambda r: r["reader"] != "dm"  # noqa: E731
    logged = lambda r, *types: r["case"] == "done" and shape(r["path"])[0] in LOG_ASKED and bool(set(types) & set(LOG_ASKED[shape(r["path"])[0]]))  # noqa: E731

    def server(name, where, change, what, says=None, n=None):
        """One fault on every line where it shows; n: how many of them are wrong by it, when not all."""
        nonlocal bad
        hit = [r for r in good[name] if where(r)]
        got = case("FAIL", _run(swap(name, lambda rows: [change(copied(r)) if where(r) else r for r in rows]), breaks), "a planted server: %s" % what, reqs=["SOC-05"], says=says)
        n = len(hit) if n is None else n
        if not n or got["requirements"]["SOC-05"]["wrong"] != n:
            bad += 1
            print("  FAIL %s selftest: a planted server: %s: %d lines wrong and not %d" % (LANE, what, got["requirements"]["SOC-05"]["wrong"], n))
    as_the_dm = {shape(r["path"])[0]: r["raw"] for r in good[R] if r["reader"] == "dm" and r["case"] == "done"}
    more_lines = lambda *lines: edit(lambda d: d + [copied(x) for x in lines])  # noqa: E731
    server(R, lambda r: phone(r) and logged(r, "social_turn", "social_end"), lambda r: dict(r, raw=as_the_dm[shape(r["path"])[0]]), "a phone is sent the log as the DM is")
    server(R, lambda r: phone(r) and logged(r, "social_turn"), more_lines(told["turn"]), "it sends the DM's turn lines to a phone, as they were posted", says="is sent")
    server(R, lambda r: phone(r) and logged(r, "social_turn"), more_lines({"type": "social_turn", "payload": {}}), "it sends a phone that there was a turn, and no word of it", says="social_turn")
    server(R, lambda r: phone(r) and logged(r, "social_end"), edit(lambda d: [told["end"]]), "it sends the end to a phone, as it was posted", says="is sent")
    server(R, lambda r: phone(r) and logged(r, "social_end"), edit(lambda d: d[0]["payload"].update(deal=3)), "it tells a phone the deal", says="`deal`")
    server(R, lambda r: phone(r) and logged(r, "social_end"), edit(lambda d: d[0].update(turns=1)), "it sends the end with a field more", says="`turns`")
    server(R, lambda r: phone(r) and logged(r, "social_end"), edit(lambda d: d[0].update(summary="Talk of done: it went well")), "the end's summary says how it went", says="title alone")
    server(R, lambda r: phone(r) and logged(r, "social_end"), lambda r: dict(r, raw="[]"), "it tells a phone nothing of the end", says="and should be 1")
    server(R, lambda r: logged(r, "social_end"), more_lines(dict(cut(told["end"]), id="ev-own")), "it writes an end of its own when a scene is saved as done", says="should be 1")
    server(R, lambda r: not phone(r) and logged(r, "social_turn", "social_end"), edit(lambda d: [dict(x, payload=bare(x["payload"], "npcId", "npcIds")) for x in d]), "the DM's own lines come back without who was there", says="has no `npcId")
    server(R, lambda r: r["case"] == "put_back" and r["reader"] == "dm" and shape(r["path"])[0] == "events limit", more_lines({"id": "ev-own", "type": "social_end", "payload": {}}), "it writes an end when a talk is put back", says="put back")
    server(R, lambda r: r["case"] == "done" and r["reader"] == "bo" and "/changes" in r["path"], lambda r: dict(r, raw=r["raw"].replace('"kind": "pages", "id": null', '"kind": "events", "id": "ev-t1"')), "a notice names the line of a turn", says="is sent")
    server(R, lambda r: r["case"] == "moved" and phone(r) and shape(r["path"])[0] in ("events limit", "events limit own"), more_lines({"id": "ev-7", "type": "note"}), "the whole log holds the move of one hero, by its id", says="is told of the move")
    server(R, lambda r: r["case"] == "moved" and r["reader"] in SEATED and "/changes" in r["path"], lambda r: dict(r, raw=r["raw"].replace("scn-moved", "scn-stand")), "the notice names another live scene", says="should name")
    server(R, lambda r: r["case"] == "live" and r["reader"] in SEATED and "since" in r["path"], lambda r: dict(r, raw=r["raw"].replace("scn-open", "scn-stand")), "the notice names the scene that was live before", says="should name")
    server(R, lambda r: r["case"] == "elsewhere" and phone(r) and shape(r["path"])[0] == "npcs", edit(lambda d: [x for x in d if x["id"] != "npc-far"]), "a person of another campaign is sent to nobody but the DM", says="npc-far")
    server(R, lambda r: r["case"] == "elsewhere" and phone(r) and shape(r["path"])[0] == "npcs", edit(lambda d: d + [{"id": "npc-dark", "shown": False, "updatedAt": "x"}]), "a hidden person of another campaign is sent", says="must not be")
    server(R, lambda r: phone(r) and shape(r["path"])[0] == "npcs", edit(lambda d: [x.pop("updatedAt") for x in d] and None), "people are sent without their updatedAt", says="updatedAt")
    server("posts.jsonl", lambda r: r["why"] in TWINNED, lambda r: dict(r, status=403 if "nobody" not in r["why"] else 404, twin=dict(r["twin"], status=404, raw="{}")), "a player's write is 403 for a talk that is there and 404 for nobody's", says="nobody's")
    server("posts.jsonl", lambda r: r["why"] in TWINNED, lambda r: dict(r, raw=r["raw"] if "nobody" not in r["why"] else "{}", twin=dict(r["twin"], raw="{}")), "a player's write is refused in words of its own when there is no such talk", says="other words", n=8)
    ok = [("extra lines and the server's own fields in the log of a talk that is over", R, lambda r: logged(r, "social_end") and "type=" not in r["path"], edit(lambda d: [dict(x, sessionId="ses-1", fightId=None) for x in d] + [{"id": "ev-0", "type": "session_start"}])),
          ("an end whose summary is made of its title", R, lambda r: phone(r) and logged(r, "social_end"), edit(lambda d: d[0].update(summary="The talk is over: Talk of done"))),
          ("whether the DM's whole log holds the move", R, lambda r: r["case"] == "moved" and r["reader"] == "dm" and "own" in r["path"], more_lines({"id": "ev-7", "type": "social_move"})),
          ("a PUT refused in other words than a DELETE", "posts.jsonl", lambda r: r["why"] in TWINNED and r["method"] == "PUT", lambda r: dict(r, raw="{}", twin=dict(r["twin"], raw="{}")))]
    for what, name, where, change in ok:
        case("PASS", _run(swap(name, lambda rows: [change(copied(r)) if where(r) else r for r in rows]), breaks), "not a fault: %s" % what, reqs=[])
    for what, change, says in (("`told` is not there in the case `done`", lambda r: dict(r, told=None), "two lines of the case"), ("the end's title is not the scene's", lambda r: r["told"]["end"]["payload"].update(title="Other") or r, "scene's title"),
                               ("the line of the turn names nobody hidden", lambda r: r["told"]["turn"]["payload"].update(npcId="npc-a") or r, "hidden person"), ("the id of a line holds that of the scene", lambda r: r["told"]["turn"].update(id="ev-scn-done") or r, "holds another id")):
        one(R, ask("ann", "scenes", "done"), change, "%s: a broken promise" % what, recase=True, says=says)
    one(R, ask("ann", "scenes", "live"), lambda r: dict(r, sceneId="scn-wait"), "`sceneId` names a scene that is ready where one went live: a broken promise", recase=True, says="`sceneId`")
    one(R, ask("ann", "scenes", "elsewhere"), lambda r: dict(r, records=[x for x in r["records"] if x["id"] != "npc-dark"]), "nobody hidden in the other campaign's scene: a broken promise", recase=True, says="other campaign")
    one(R, ask("ann", "npcs", "elsewhere"), lambda r: dict(r, raw=r["raw"][:-1] + ', {"x": "A borrowed coat here"}]'), "a text of the other campaign's tokens that the line does not list", says="is sent")
    one(R, ask("ann", "campaigns", "done"), edit(lambda d: d[0].update(talks={"guild": []})), "a campaign is sent with `talks`")
    one(R, ask("ann", "npcs", "person"), say("mood", "sour"), "a person is sent with a field nobody knows")
    one(R, ask("ann", "npcs", "person"), say("ties", []), "a person is sent with `ties`")
    one(R, ask("ann", "npcs", "person"), edit(lambda d: d[1:]), "a person who may be seen is not sent")
    one(R, ask("unseated", "npcs", "person"), edit(lambda d: d[1:]), "a device that has not joined is not sent a person who may be seen")
    one(R, ask("unseated", "npcs", "person"), edit(lambda d: d + [{"id": "npc-b", "shown": False, "updatedAt": "x"}]), "a device that has not joined is told that somebody is hidden")
    hid = lambda reader: lambda r: ask(reader, "npcs/id", "person")(r) and "npc-b" in r["path"]  # noqa: E731
    one(R, hid("ann"), lambda r: dict(r, raw='{"error": "npc-b is hidden"}'), "a hidden person is told from one that is nobody's", says="an id that is nobody's")
    one(R, ask("ann", "npcs", "gone"), edit(lambda d: d + [{"id": "npc-c", "name": "Old Marl", "want": "Peace", "updatedAt": "x"}]), "a person who was deleted is sent")
    one(R, ask("ann", "table", "live"), lambda r: dict(r, raw=json.dumps({"x": "His sister in the north"})), "a leak of words the line itself does not list")
    one(R, ask("ann", "table", "live"), lambda r: dict(r, raw="KEEPER"), "a secret in capitals")
    case("PASS", _run(swap(R, lambda rows: [dict(r, twin=dict(r["twin"], raw=r["twin"]["raw"] + " "), raw=r["raw"] + " ") if ask("ann", "scenes/id", "ready")(r) else r for r in rows]), breaks), "the id that was asked, said back by the answer", reqs=[])
    # what the DM is sent
    one(R, ask("dm", "scenes", "live"), lambda r: dict(r, raw="[]"), "the DM is sent no scenes")
    one(R, ask("dm", "scenes", "live"), edit(lambda d: d[0]["people"]["npc-a"].update(trust=9)), "the DM is sent another number than was saved")
    one(R, ask("dm", "scenes whole", "live"), edit(lambda d: d + [dict(d[0], id="scn-more")]), "the DM is sent a scene nobody saved")
    one(R, ask("dm", "npcs", "person"), edit(lambda d: [x.pop("notes", None) for x in d] and None), "the DM is sent people without their notes")
    one(R, ask("dm", "scenes/id", "removed"), lambda r: dict(r, status=200) if "scn-removed" in r["path"] else dict(r, status=404), "the DM's answer by an id has another status")
    one(R, lambda r: ask("dm", "scenes/id", "damaged")(r) and "scn-cut" in r["path"], lambda r: dict(r, status=404), "a scene whose file was cut is nobody's for the DM", says="should be 500")
    one(R, ask("dm", "scenes", "damaged"), edit(lambda d: d[1:]), "the DM's list leaves out the scene whose file was cut")
    case("PASS", _run(swap(R, lambda rows: [edit(lambda d: d[0].update(problem="cannot be read"))(r) if ask("dm", "scenes", "damaged")(r) else r for r in rows]), breaks), "what the DM's list says of the broken scene beside its id", reqs=[])
    one(R, ask("dm", "table", "live"), lambda r: dict(r, raw="<html>"), "the DM is sent no JSON")
    # what the contract promises of a case
    one(R, ask("ann", "scenes", "live"), lambda r: dict(r, records=[x for x in r["records"] if x["id"] != "scn-wait"]), "a case without the table's ready scene: a broken promise", recase=True, says="does not stand")
    one(R, ask("ann", "scenes", "done"), lambda r: dict(r, closed=None), "a case that is over and does not say when: a broken promise", recase=True, says="do not go with the case")
    one(R, ask("ann", "scenes", "live"), lambda r: dict(r, records=r["records"] + r["records"][:1]), "a record that is there twice: a broken promise", recase=True, says="there twice")
    one(R, ask("ann", "scenes", "live"), lambda r: dict(r, secrets=r["secrets"] + ["The captain would know"]), "`secrets` has a word this answer must hold: a broken promise", recase=True, says="must hold")

    # what a phone may post
    why = lambda w: lambda r: r["why"] == w  # noqa: E731
    pay = lambda **change: lambda r: dict(r, stored=dict(r["stored"], payload=dict(r["stored"]["payload"], **change)))  # noqa: E731
    one("posts.jsonl", why("good"), pay(interest=5), "a field nobody knows is stored")
    one("posts.jsonl", why("good"), pay(say=" We only want to pass. "), "a text is not trimmed")
    one("posts.jsonl", why("good"), lambda r: dict(r, stored=dict(r["stored"], characterId="hero-b")), "the line is another hero's")
    one("posts.jsonl", why("good"), lambda r: dict(r, status=403, stored=None), "a good move is refused")
    for w in CASE_WHYS + BODY_WHYS + tuple(LINE_WHYS) + tuple(WRITE_WHYS):
        one("posts.jsonl", why(w), lambda r: dict(r, status=200, stored=r["body"]), "`%s` is taken" % w)
    one("posts.jsonl", why("used"), lambda r: dict(r, stored=r["body"]), "refused, and stored all the same")
    one("posts.jsonl", why("put_ready"), lambda r: dict(r, same=False), "a player's PUT is refused, and the scene's file is another all the same")
    one("posts.jsonl", why("put_live"), lambda r: dict(r, twin=None), "a player's PUT without its twin: a broken promise", recase=True, want="MEASURING", says="has no twin")
    one("posts.jsonl", why("put_live"), lambda r: dict(r, body=dict(r["body"], id="scn-else")), "a PUT whose body has another id than its path: a broken promise", recase=True, want="MEASURING", says="sound scene")
    one("posts.jsonl", why("good"), lambda r: dict(r, same=True), "`same` is said of a line that is posted")
    one("posts.jsonl", why("unseated_put"), lambda r: dict(r, status=403), "a device that has not joined is told 403")
    one("posts.jsonl", why("not_live_elsewhere"), lambda r: dict(r, raw='{"error":"another table"}'), "a scene of another campaign is told from one that is nobody's")
    one("posts.jsonl", why("skill"), lambda r: dict(r, body=dict(r["body"], payload=dict(r["body"]["payload"], bonus=99))), "a body with two faults: a broken promise", recase=True, want="MEASURING", says="(of 29)")
    one("posts.jsonl", why("not_live"), lambda r: dict(r, raw='{"error":"not live"}'), "a scene that is not live is told from one that is nobody's")
    one("posts.jsonl", why("bonus"), lambda r: dict(r, body=dict(r["body"], payload=dict(r["body"]["payload"], bonus=5))), "a body without the fault its `why` names: a broken promise", recase=True, want="MEASURING", says="has not the fault")

    later = lambda r: r["later"]  # noqa: E731
    one("ends.jsonl", later, lambda r: dict(r, later=dict(r["later"], again=dict(r["later"]["again"], disposition=99))), "the first talk settled once more changes the person")
    one("ends.jsonl", later, lambda r: dict(r, later=dict(r["later"], late=r["persons"][r["scene"]["speaker"]])), "a talk written late is lost")
    one("ends.jsonl", lambda r: True, lambda r: dict(r, again=dict(r["again"], refused=None)), "a scene ends twice")
    one("ends.jsonl", lambda r: True, lambda r: dict(r, open=r["open"] * 2), "a rumour opens two threads")
    one("ends.jsonl", lambda r: True, lambda r: dict(r, open=[{"kind": "rumour", "key": "rumour"}]), "the thread of a rumour has a key that is not its scene's")
    one("ends.jsonl", lambda r: True, lambda r: dict(r, out=dict(r["out"], rumour="{who} did")), "a rumour that names nobody")
    one("ends.jsonl", lambda r: r["after"], lambda r: dict(r, twice={}), "a talk asked twice loses the person")
    one("opens.jsonl", lambda r: r["refused"] is None, lambda r: dict(r, after=dict(r["after"], state="ready")), "a scene does not go live")
    one("opens.jsonl", lambda r: r["refused"], lambda r: dict(r, refused=None), "a scene with nobody in it opens")
    one("opens.jsonl", lambda r: r["refused"], lambda r: dict(r, scene=dict(r["scene"], before={})), "a case whose scene holds a `before`: a broken promise", recase=True)

    nothing = {}
    for name in FILES:
        T = prepared(name, good[name], good["band.jsonl"], S)
        nothing[name] = [KINDS[name]["null"](row, KINDS[name]["check"](row, T)) for row in good[name]]
    got = case("FAIL", _run(nothing, breaks), "the null as a candidate: an app that does nothing", reqs=list(REQUIREMENTS))
    if got["headline"] is None or abs(got["headline"] - passed["null"]) > 3 or passed["null"] > 15:
        bad += 1
        print("  FAIL %s selftest: the null scores %s on the honest run and %s as a candidate" % (LANE, passed["null"], got["headline"]))
    if json.dumps(good, sort_keys=True) != as_it_was:
        bad += 1
        print("  FAIL %s selftest: a planted run changed the honest one" % LANE)
    for problem in static_selfcheck() + ["by hand: " + p for p in _by_hand(S)]:
        bad += 1
        print("  FAIL " + problem)
    print("  %s selftest: %d planted runs, %d units in the honest one, the null right on %.1f%%; the band's twenty numbers worked out exactly; %d not as wanted"
          % (LANE, ran, passed["n"], passed["null"], bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(selftest())
