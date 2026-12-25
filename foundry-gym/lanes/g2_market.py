"""G2: 3.9, a market that moves. Prereg: foundry-gym/prereg/G2.json.
Contract: foundry-gym/contracts/G2-artifacts.md (pinned in the prereg by sha256), with its Amendments 1 to 3.

Written by the lane's independent grader from the contract alone, before any 3.9 code existed. It imports nothing
from the project. It reads the run folder, and the SRD rules data under app/data/compendium (pinned below by sha256)
for what a thing costs.

    the thing graded  the eight files the contract's command leaves in the run folder: one fixed case per line.
    the truth         worked out here from the case a line carries, by the rules the contract states and the SRD
                      data. Never from a number the app gave, and a field named "expected" is never read.
    the unit          one distinct line (the contract's "same unit" fields). A line seen twice counts once, and is
                      right only when every copy is.
    the null          the app as it was: no cart ever comes, no shop is offered new prices, nothing gets dearer, no
                      custom raises a regard, every try at haggling is Persuasion and no way is shut, no change of
                      standing suggests another, a standing is a bare number. It goes through the same judge.
    the bars          MKT-01 to MKT-05 each hold only when every graded unit of the requirement is right. Four of
                      five is FAIL.
    the vetoes        duplicates count once; a line that breaks the contract's form or its promises is a wrong
                      unit; a line with `app_error` is a wrong unit whatever else it holds; each file needs a
                      registered number of units the null gets wrong.
    the controls      (a) the contract's five break switches: the lane's collect runs the command once more per
                      switch into a sub-folder. Every unit the contract says the switch must spoil, and that was
                      right in the run, must be wrong there; the files the switch does not touch must be the same
                      as the run's, line for line. Otherwise the run is VOID; (b) the self-check, every run, on the
                      run's own cases: this file's honest answer must be judged right, and the same answer with
                      any one field changed must be judged wrong; and the contract's worked numbers must come out;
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
import math
import os
import re
import subprocess
import sys
import unicodedata

GYM = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

LANE = "G2"
TITLE = "3.9: a market that moves"
GRADER_VERSION = "g2-market-v4"  # v4: the contract's Amendment 3 (prereg amendment A3); v3: its Amendment 2 (A2); v2: its Amendment 1 (A1)

COLLECT = ["node", "tools/g2_collect.mjs"]
COLLECT_TIMEOUT_S = 600
BREAK_ENV = "G2_BREAK"
CMANIFEST = "g2-manifest.json"
BREAK_DIR = "control-break-%s"
APP_ERROR = "app_error"
BAR = 100.0  # percent of a requirement's graded units that must be right

MIN_UNITS = {"shelf_days.jsonl": 40, "price_again.jsonl": 20, "demand.jsonl": 40, "round_trip.jsonl": 24,
             "regard.jsonl": 32, "haggle.jsonl": 60, "ripples.jsonl": 36, "steps.jsonl": 26}
FILES = tuple(MIN_UNITS)
REQ_OF = {"shelf_days.jsonl": "MKT-01", "price_again.jsonl": "MKT-01", "demand.jsonl": "MKT-02",
          "round_trip.jsonl": "MKT-02", "regard.jsonl": "MKT-02", "haggle.jsonl": "MKT-03",
          "ripples.jsonl": "MKT-04", "steps.jsonl": "MKT-05"}
REQUIREMENTS = ("MKT-01", "MKT-02", "MKT-03", "MKT-04", "MKT-05")
BREAKS = {"restock": "MKT-01", "demand": "MKT-02", "haggle": "MKT-03", "ripples": "MKT-04", "steps": "MKT-05"}

# What a run must hold for a verdict, counted from the case and this file's own truth, never from the app's answer.
# "(kinds)" counts distinct kinds; every other line counts units.
COVERAGE = {
    "shelf_days: size hamlet": 8, "shelf_days: size village": 8, "shelf_days: size town": 8, "shelf_days: size city": 8,
    "shelf_days: a count rises between two looks": 20,
    "shelf_days: a look back to an earlier day": 8,
    "shelf_days: a look back where a count falls": 6,
    "shelf_days: a look with no day": 6,
    "shelf_days: a sale of a day after a look": 6,
    "shelf_days: more sales of a row than its count": 6,
    "shelf_days: a sale with an odd day": 4,
    "shelf_days: odd days of a sale (kinds)": 4,
    "shelf_days: a sale left out that would have shown (kinds)": 3,
    "shelf_days: an old sale": 8,
    "shelf_days: a magic row left to chance, passed by a cart": 12,
    "shelf_days: a magic row left to chance, brought back": 6,
    "shelf_days: a sold row that never comes back": 4,
    "shelf_days: rows that never come back (kinds)": 3,
    "shelf_days: a look past day 5000": 2,
    "shelf_days: two rows sold from": 4,
    "price_again: offered": 14,
    "price_again: the one field lacking (kinds)": 3,
    "price_again: not offered": 6,
    "price_again: not offered because it was priced": 2,
    "price_again: shop types offered (kinds)": 4,
    "price_again: a row no book has": 4,
    "price_again: a thing found by name or by replaces": 4,
    "price_again: a potion or ammunition": 4,
    "price_again: one of the thirteen things that are used up": 3,
    "price_again: rarities of the thirteen (kinds)": 2,
    "price_again: the three that join the thirteen (kinds)": 3,
    "price_again: a thing of many uses that stays whole": 1,
    "price_again: a Spell Scroll": 2,
    "price_again: a thing sold by the bundle": 2,
    "demand: dearer by the rules": 24,
    "demand: dearer, and the price moves": 16,
    "demand: at the most": 4,
    "demand: a counted purchase one to nine days old": 6,
    "demand: a purchase ten days old or more": 4,
    "demand: a purchase in another region": 4,
    "demand: a purchase of another thing": 4,
    "demand: a counted purchase at another shop": 4,
    "demand: an old purchase": 4,
    "demand: a purchase of a later day": 4,
    "demand: a purchase whose day is no whole number": 2,
    "demand: a campaign with no region": 3,
    "demand: no campaign": 2,
    "demand: steps of regard (kinds)": 4,
    "demand: an attitude that is not 0": 8,
    "demand: a counted purchase spelled another way": 2,
    "demand: two things named in another script, and one of them counts": 1,
    "round_trip: sold at 2": 8,
    "round_trip: bought at 0.5, sold at 2": 4,
    "round_trip: five or more bought": 8,
    "round_trip: attitude 20 and Revered": 6,
    "round_trip: a price under 10 copper": 6,
    "regard: a raise by the rules": 14,
    "regard: steps raised from (kinds)": 3,
    "regard: sizes with a raise (kinds)": 4,
    "regard: one copper short of the mark": 3,
    "regard: on the mark exactly": 3,
    "regard: three times the mark spent": 4,
    "regard: a set after a raise": 5,
    "regard: custom off with the mark spent": 4,
    "regard: custom off, then on again": 2,
    "regard: following a faction with the mark spent": 4,
    "regard: following with the mark spent, then let go": 2,
    "regard: Hostile with the mark spent": 3,
    "regard: Revered with the mark spent": 2,
    "regard: old purchases that would have been enough": 4,
    "regard: made 3.8": 6,
    "regard: raised to Friendly at the end, a row in reserve": 6,
    "regard: two heroes reach the mark only together": 4,
    "haggle: accepted by persuasion": 12, "haggle: accepted by intimidation": 12, "haggle: accepted by deception": 12,
    "haggle: won by persuasion": 5, "haggle: won by intimidation": 5, "haggle: won by deception": 5,
    "haggle: lost by persuasion": 5, "haggle: lost by intimidation": 5, "haggle: lost by deception": 5,
    "haggle: refused off": 2, "haggle: refused regard": 2, "haggle: refused floor": 2, "haggle: refused caught": 2,
    "haggle: refused tries": 2, "haggle: refused, all three ways lost today": 2, "haggle: refused failed": 2, "haggle: refused way": 2,
    "haggle: accepted at a dc the DM set": 8,
    "haggle: accepted where 15 would go the other way": 4,
    "haggle: accepted with Advantage": 6,
    "haggle: the second die decides": 3,
    "haggle: accepted, the same way failed the day before": 4,
    "haggle: another hero's failure today": 3,
    "haggle: a past try with no way": 3,
    "haggle: no days are counted": 3,
    "haggle: lost at an attitude of -10 or lower": 3,
    "haggle: limits out of bounds": 3,
    "ripples: a suggestion by the rules": 20,
    "ripples: a suggestion below 0": 8,
    "ripples: a suggestion for a pull below 0": 6,
    "ripples: accepted": 10,
    "ripples: left": 6,
    "ripples: an accepted change that would have moved a third": 6,
    "ripples: small changes that only add up together": 4,
    "ripples: a change taken back": 4,
    "ripples: an answer that is not the one shown, or to nothing": 4,
    "ripples: held at 10 or -10": 4,
    "ripples: several set in one save": 3,
    "ripples: a cut or a removal": 3,
    "ripples: ties on both records": 4,
    "ripples: suggested by a tie on the other's record alone": 4,
    "ripples: a feeling past 2": 3,
    "ripples: a value past 10 or below -10": 2,
    "ripples: one faction set twice in one save": 1,
    "ripples: a change to a faction that is not there": 1,
    "steps: whole numbers from -10 to 10 (kinds)": 21,
    "steps: other values": 5,
    "steps: a text that reads as a number": 1,
    "shelf_days: units the null gets wrong": 20,
    "price_again: units the null gets wrong": 14,
    "demand: units the null gets wrong": 16,
    "round_trip: units the null gets wrong": 12,
    "regard: units the null gets wrong": 14,
    "haggle: units the null gets wrong": 24,
    "ripples: units the null gets wrong": 20,
    "steps: units the null gets wrong": 26,
}

RULES_DIR = os.path.join("app", "data", "compendium")
RULES_PINS = {
    "magic-items.json": "228862c143c272f98fb3a656bbc88887c0366d22337389acd853095d919e4ee7",
    "equipment.json": "9a9853bc894dee3c51add80093a686d14e53b1e82d18ec83d6cebe75b7b1b699",
}

SIZES = {"hamlet": (10, 1, 2500), "village": (7, 1, 10000), "town": (4, 2, 50000), "city": (2, 3, 200000)}  # every, brings, mark
STEP_TABLE = ((-10, "Hostile", 1.25), (-5, "Unfriendly", 1.1), (-1, "Neutral", 1.0), (2, "Friendly", 0.95), (6, "Revered", 0.9))
CHANCE = {"common": 1.0, "uncommon": 0.5, "rare": 0.15, "very rare": 0.05}
MARKUP = {"general": 1.0, "smith": 1.05, "alchemist": 1.2, "arcane": 1.15}
SCROLL_GP = (30, 50, 200, 300, 2000, 3000, 20000, 25000, 30000, 100000)
RARITY_GP = {"common": 100, "uncommon": 400, "rare": 4000, "very rare": 40000, "legendary": 200000}
WAYS = ("persuasion", "intimidation", "deception")
RAISED_TO = {"Unfriendly": -1, "Neutral": 2, "Friendly": 6}
KEPT_BACK = {"factionId", "custom"}  # fields of a shop's record that no player is sent (Amendment 1, Q4)
SHOP_FIELDS = {"id", "size", "standing", "stock"}  # fields of every shop's record: the case names them
# The contract's things that are used up and are no potion, ammunition or scroll: half price. Thirteen by Amendment 2, and
# three that join them by Amendment 3. They are kept apart, so that the least number of the thirteen stays what it was.
THIRTEEN = {"bead-of-force", "bead-of-nourishment", "dust-of-disappearance", "dust-of-dryness", "dust-of-sneezing-and-choking",
            "feather-token-anchor", "feather-token-bird", "feather-token-fan", "feather-token-swan-boat", "feather-token-tree",
            "feather-token-whip", "sovereign-glue", "universal-solvent"}
JOINED = {"elemental-gem", "manual-of-golems", "candle-of-invocation"}
USED_UP = THIRTEEN | JOINED
# Things that hold many uses: whole, by the app's own choice (Amendment 3).
STAYS_WHOLE = {"necklace-of-fireballs", "bag-of-beans", "deck-of-illusions"}
# Used up pot by pot, as sovereign glue is ounce by ounce, and neither list of the contract has it: such a line is not graded (S7).
USED_UP_UNLISTED = {"marvelous-pigments"}


class BadInput(Exception):
    """The line's case breaks a promise of the contract: a wrong unit."""


class Ungradable(Exception):
    """The contract does not let the lane work out the truth of this case."""


def need(cond, what):
    if not cond:
        raise BadInput(what)


def is_int(v):
    return (isinstance(v, int) and not isinstance(v, bool)) or (isinstance(v, float) and math.isfinite(v) and v == int(v))


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


# ---------------------------------------------------------------------------- the contract's shared rules

def rnd(x):
    return math.floor(x + 0.5)


def held(x, lo, hi):
    return min(hi, max(lo, x))


def tidy(x):
    n = max(0, rnd(x))
    if n < 100:
        return n
    s = 10 ** (len(str(n)) - 2) if n >= 1000 else 10
    return rnd(n / s) * s


def draw(text):
    """The contract's U(text)."""
    big = 0xFFFFFFFF
    h, raw = 2166136261, text.encode("utf-16-le", "surrogatepass")
    for i in range(0, len(raw), 2):
        h = ((h ^ (raw[i] | raw[i + 1] << 8)) * 16777619) & big
    a = (h + 0x6D2B79F5) & big
    t = ((a ^ (a >> 15)) * (a | 1)) & big
    t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & big)) & big
    return ((t ^ (t >> 14)) & big) / 4294967296


def read_loosely(x):
    """The number a careless reading would make of a day or a standing, or None. Never a truth: it only tells whether
    a case shows that the rule is kept."""
    if is_num(x):
        return x
    try:
        v = float(x) if isinstance(x, str) else None
    except ValueError:
        return None
    return v if v is not None and math.isfinite(v) else None


def whole(x):
    return held(rnd(held(x, -1000, 1000)), -10, 10) if is_num(x) else 0


def step_of(x):
    """(name, price factor) of a regard or a standing."""
    n = whole(x)
    return next((name, mod) for low, name, mod in reversed(STEP_TABLE) if n >= low)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def other_script(name):
    """Whether the name holds a letter outside a to z, big or small (Amendment 3). A letter is what Unicode calls one."""
    return any(ch.isalpha() and not ch.isascii() for ch in name)


def good_of(name):
    """The `good` of a name."""
    return name.strip().lower() if other_script(name) else slug(name)


def clear_name(name):
    """Refuses a name whose `good` hangs on what the contract does not say: what a letter is, and what a space is."""
    if name.isascii():
        return
    # a sign that is a letter by one count and not by another: a mark set on a letter, a letter number, a ringed letter
    # (an emoji's variation sign is none), a sign this Unicode does not know
    odd = any(not ch.isalpha() and (unicodedata.category(ch) in ("Mn", "Mc", "Nl", "Cn", "Co", "Cs") or ch.lower() != ch.upper())
              and not 0xFE00 <= ord(ch) <= 0xFE0F for ch in name)
    if odd and not other_script(name):
        raise Ungradable("N1: whether %r holds a letter outside a to z hangs on what a letter is" % name)
    if other_script(name) and not other_script(name.lower()):
        raise Ungradable("N1: %r holds a letter outside a to z only until its letters are made small" % name)
    if other_script(name) and re.search(r"^[\x1c-\x1f\x85\ufeff]|[\x1c-\x1f\x85\ufeff]$", name):
        raise Ungradable("N1: %r has a sign at one end that may or may not be a space" % name)


def signed(n):
    return "0" if n == 0 else "%+d" % n


def price_of(price, region_mod, attitude, standing, demand):
    p = float(price) * float(1 if region_mod is None else region_mod) * (1 - attitude / 100) * step_of(standing)[1] * demand
    return max(1, tidy(p))


def load_rules(root=None):
    """The SRD price data, as (rules, problems). problems is not empty when the data is not the pinned text."""
    root = root or os.path.dirname(GYM)
    problems, docs = [], {}
    for name, pin in RULES_PINS.items():
        shown = os.path.join(RULES_DIR, name).replace("\\", "/")
        try:
            with open(os.path.join(root, RULES_DIR, name), "rb") as fh:
                body = fh.read()
        except OSError:
            problems.append("rules data: %s cannot be read" % shown)
            continue
        if pin not in (hashlib.sha256(body).hexdigest(), hashlib.sha256(body.replace(b"\r\n", b"\n")).hexdigest()):
            problems.append("rules data: %s is not the text this grader was written against (sha256 %s): the grader "
                            "reads the change and pins it by a dated amendment" % (shown, pin[:12]))
        try:
            docs[name] = json.loads(body.decode("utf-8"))
        except ValueError:
            problems.append("rules data: %s is not JSON" % shown)
    if problems:
        return None, problems
    ids, replaces, names = {}, {}, {}
    entries = [("gear", e) for part in ("weapons", "armor", "gear") for e in docs["equipment.json"][part]]
    entries += [("magic", e) for e in docs["magic-items.json"]]
    for book, e in entries:
        entry = {"id": e["id"], "name": e["name"], "cost": book_price(book, e), "bundle": bool(e.get("bundle")),
                 "half": book == "magic" and potion_or_ammunition(e), "rarity": str(e.get("rarity")).strip().lower(),
                 "used_up": e["id"] in THIRTEEN, "stays_whole": e["id"] in STAYS_WHOLE,
                 "scroll": e["name"].startswith("Spell Scroll")}
        ids.setdefault(e["id"], entry)
        names.setdefault(e["name"].strip().lower(), entry)
        if e.get("replaces"):
            replaces.setdefault(e["replaces"], entry)
    return {"ids": ids, "replaces": replaces, "names": names}, []


def potion_or_ammunition(e):
    return str(e.get("kind")).startswith("Potion") or "Ammunition" in str(e.get("qualifier"))


def book_price(book, e):
    """What the books ask for one entry, in copper, or None."""
    if book == "gear":
        cost = (e.get("bundle") or e).get("costCp")
        return cost if is_num(cost) and cost > 0 else None
    if is_num(e.get("costCp")) and e["costCp"] > 0:
        return e["costCp"]
    m = re.fullmatch(r"Spell Scroll \((?:(Cantrip)|Level (\d))\)", e["name"])
    if m:
        return SCROLL_GP[0 if m.group(1) else int(m.group(2))] * 100
    gp = RARITY_GP.get(str(e.get("rarity")).strip().lower())
    if gp is None:
        return None
    return gp * 100 // (2 if potion_or_ammunition(e) or e["id"] in USED_UP else 1)


# ------------------------------------------------------- what an answer must look like, and the one comparison

class Is:
    """A value held to a test and not to one number. `ok` is a value that passes, `bad` one that does not."""
    def __init__(self, test, ok, bad, what):
        self.test, self.ok, self.bad, self.what = test, ok, bad, what


class Exact:
    """An object with these fields and no other."""
    def __init__(self, value):
        self.value = value


class Bag:
    """A list whose order is not promised; the entries are objects of plain values, compared by `fields`."""
    def __init__(self, rows, fields):
        self.rows, self.fields = rows, fields


ABSENT = object()  # the field is not there (or is null)
TEXT = Is(lambda v: isinstance(v, str) and v != "", "x", 7, "a text")
PRICE = Is(lambda v: is_int(v) and v >= 0, 5, "x", "a price")
NUMBER = Is(is_num, 5, "x", "a number")
FLAG = Is(lambda v: isinstance(v, bool), True, "x", "true or false")


def _canon(row, fields):
    return json.dumps([int(row[f]) if is_int(row[f]) else row[f] for f in fields], sort_keys=True)


def diff(want, got, at=""):
    """The reasons `got` is not what `want` asks for."""
    if want is ABSENT:
        return [] if got is None else ["%s is there and should not be" % at]
    if isinstance(want, Is):
        return [] if want.test(got) else ["%s is %r, not %s" % (at, got, want.what)]
    if isinstance(want, Bag):
        if not isinstance(got, list):
            return ["%s is no list" % at]
        a, b = sorted(_canon(r, want.fields) for r in want.rows), sorted(_canon(r, want.fields) for r in got)
        return [] if a == b else ["%s is %s, not %s" % (at, "; ".join(b) or "empty", "; ".join(a) or "empty")]
    if isinstance(want, Exact):
        if not isinstance(got, dict) or set(got) != set(want.value):
            return ["%s is %r, not %r" % (at, got, want.value)]
        want = want.value
    if isinstance(want, dict):
        if not isinstance(got, dict):
            return ["%s is no object" % (at or "the line")]
        out = []
        for k, w in want.items():
            if k not in got:
                if w is not ABSENT:
                    out.append("%s.%s is missing" % (at, k))
                continue
            out += diff(w, got[k], "%s.%s" % (at, k) if at else k)
        return out
    if isinstance(want, list):
        if not isinstance(got, list) or len(got) != len(want):
            return ["%s has %s entries, not %d" % (at, len(got) if isinstance(got, list) else "no", len(want))]
        return [r for i, w in enumerate(want) for r in diff(w, got[i], "%s[%d]" % (at, i))]
    if want is None or isinstance(want, (bool, str)):
        ok = got == want and type(got) is type(want)
    else:
        ok = is_num(got) and got == want
    return [] if ok else ["%s is %r, not %r" % (at, got, want)]


def fill(want):
    """An answer that is what `want` asks for."""
    if isinstance(want, Is):
        return want.ok
    if isinstance(want, Bag):
        return copy.deepcopy(want.rows)
    if isinstance(want, Exact):
        want = want.value
    if isinstance(want, dict):
        return {k: fill(w) for k, w in want.items() if w is not ABSENT}
    if isinstance(want, list):
        return [fill(w) for w in want]
    return want


def spoiled(want):
    """The same answer with one thing changed, once for each thing in it."""
    if want is ABSENT:
        yield "x"
    elif isinstance(want, Is):
        yield want.bad
    elif isinstance(want, Bag):
        yield want.rows[:-1] if want.rows else [dict.fromkeys(want.fields, 1)]
        for i, row in enumerate(want.rows):
            for f in want.fields:
                yield want.rows[:i] + [dict(row, **{f: next(spoiled(row[f]))})] + want.rows[i + 1:]
    elif isinstance(want, (Exact, dict)):
        inner, whole_ = (want.value, fill(want)) if isinstance(want, Exact) else (want, fill(want))
        if isinstance(want, Exact):
            yield dict(whole_, one_too_many=1)
        for k, w in inner.items():
            for v in spoiled(w):
                yield dict(whole_, **{k: v})
            if w is not ABSENT:
                yield {j: v for j, v in whole_.items() if j != k}
    elif isinstance(want, list):
        whole_ = fill(want)
        yield whole_[:-1] if whole_ else [None]
        for i, w in enumerate(want):
            for v in spoiled(w):
                yield whole_[:i] + [v] + whole_[i + 1:]
    elif want is None:
        yield 1
    elif isinstance(want, bool):
        yield not want
    elif isinstance(want, str):
        yield want + "?"
    else:
        yield want + 1


def lay(case, answer):
    """The answer laid over the case: a line as the contract writes it."""
    if isinstance(case, dict) and isinstance(answer, dict):
        out = dict(case)
        for k, v in answer.items():
            out[k] = lay(case[k], v) if k in case else v
        return out
    if isinstance(case, list) and isinstance(answer, list) and len(case) == len(answer):
        return [lay(c, a) for c, a in zip(case, answer)]
    return answer


def purchase(name, key, shop, price, day, region, old, hero=None):
    """What the record of one purchase must hold. day and region are ABSENT, a value, or None (the case does not say)."""
    if not old and isinstance(name, str):
        clear_name(name)
    good = ABSENT if old else (good_of(name) if isinstance(name, str) else TEXT)
    p = {"item": name, "priceCp": price, "shopId": shop, "stockKey": key, "good": good}
    if day is not None:
        p["day"] = day
    if old or region is not None:
        p["regionId"] = ABSENT if old else region
    # no line of this lane carries a campaign's id (Amendment 3), on the record or in its payload
    rec = {"type": "purchase", "payload": dict(p, campaignId=ABSENT), "campaignId": ABSENT}
    if hero is not None:
        rec["characterId"] = hero
    return rec


def haggle_record(shop, attitude, success=FLAG, way=TEXT, day=None, hero=None):
    p = {"shopId": shop, "roll": NUMBER, "dc": NUMBER, "success": success, "attitude": attitude, "way": way}
    if day is not None:
        p["day"] = day
    rec = {"type": "haggle", "payload": p}
    if hero is not None:
        rec["characterId"] = hero
    return rec


def earlier(day):
    return Is(lambda v: is_num(v) and v < day, day - 1, day, "a day before %s" % day)


def shop_ok(shop):
    need(isinstance(shop.get("id"), str) and shop["id"] != "", "the shop has no id")
    need(shop.get("size") in SIZES, "the shop's size is not one of the four")


def dup_free(values, what):
    need(len(set(values)) == len(values), "%s are not each its own" % what)


# ------------------------------------------------------------------------------- MKT-01: shelf_days.jsonl

def sale_day(day):
    """The day a sale counts on, or None: a sale whose day is no whole number is left out (Amendment 1, Q1)."""
    return max(0, int(day)) if is_int(day) else None


def cart_offset(shop):
    every = SIZES[shop["size"]][0]
    return math.floor(draw(shop["id"] + "|carts") * every)


def chance_of(row):
    return CHANCE.get(row["rarity"].strip().lower(), 0.0) if isinstance(row.get("rarity"), str) else 0.0


def left_on(shop, row, sales, today, seen=None):
    """The count of one row on the day `today`. `seen` collects what the carts did."""
    mine = [sale_day(s["day"]) for s in sales if s["key"] == row["key"]]
    qty = row["qty"]
    if today is None:  # no day is counted: every sale counts, whatever its day
        return qty - min(qty, len(mine))
    days = sorted(d for d in mine if d is not None)
    every, brings, _ = SIZES[shop["size"]]
    off = cart_offset(shop)
    nxt = every - off  # the first day d >= 1 with (d + off) mod every = 0 (off is 0 to every - 1)
    missing = 0

    def carts(upto):
        nonlocal nxt, missing
        while nxt <= upto:
            if missing:
                if row["kind"] != "magic":
                    missing -= min(missing, brings)
                else:
                    came = draw("%s|%s|%d" % (shop["id"], row["key"], nxt)) < chance_of(row)
                    missing -= came
                    if seen is not None:
                        seen.add("came" if came else "passed")
            nxt += every

    for s in days:
        carts(min(s, today))
        missing = min(qty, missing + 1)
    carts(today)
    return qty - missing


def next_cart(shop, today):
    if today is None:
        return None
    every, off = SIZES[shop["size"]][0], cart_offset(shop)
    return next(d for d in range(max(1, today + 1), max(1, today + 1) + every) if (d + off) % every == 0)


def _sale_log(case):
    names = {r["key"]: r["name"] for r in case["shop"]["stock"]}
    return [purchase(names.get(s["key"], TEXT), s["key"], case["shop"]["id"], PRICE, ABSENT if s["day"] is None else s["day"], None, s["old"])
            for s in case["sales"]]


def shelf_truth(case, R):
    shop = case["shop"]
    shop_ok(shop)
    need(shop["stock"], "the shelf is empty")
    dup_free([r["key"] for r in shop["stock"]], "the keys of the shelf")
    for r in shop["stock"]:
        need(is_int(r["qty"]) and r["qty"] >= 1 and r["kind"] in ("weapon", "armor", "gear", "magic"), "a row's count or kind")
        need(r["rarity"] is None or isinstance(r["rarity"], str), "a rarity that is no text")
        need(r.get("made") is not True, "a thing the DM made: no line of this lane has one (G4 grades it)")
    for s in case["sales"]:
        need(any(s["key"] == r["key"] for r in shop["stock"]), "a sale of a row that is not there")
        need(isinstance(s["old"], bool), "`old` is not true or false")
    need(case["looks"], "no look")
    for k in case["looks"]:
        need(k["day"] is None or (is_int(k["day"]) and k["day"] >= 1), "a look on a day under 1")
    looks = [{"left": Exact({r["key"]: left_on(shop, r, case["sales"], k["day"]) for r in shop["stock"]}),
              "next": next_cart(shop, k["day"])} for k in case["looks"]]
    return {"looks": looks, "record_same": True, "log": _sale_log(case)}


def shelf_null(case, want):
    left = {r["key"]: left_on(case["shop"], r, case["sales"], None) for r in case["shop"]["stock"]}
    return dict(want, looks=[{"left": left, "next": None} for _ in case["looks"]])


def _lefts(want):
    return [k["left"].value for k in want["looks"]]


def shelf_tags(case, want, R):
    shop, sales, tags = case["shop"], case["sales"], {"size %s" % case["shop"]["size"]}
    seen = [(k["day"], left) for k, left in zip(case["looks"], _lefts(want))]
    dated = [s for s in seen if s[0] is not None]
    for i, (d1, l1) in enumerate(dated):
        if any(d2 > d1 and l2[k] > l1[k] for d2, l2 in dated for k in l1):
            tags.add("a count rises between two looks")
        if i and d1 < dated[i - 1][0]:
            tags.add("a look back to an earlier day")
            if any(l1[k] < dated[i - 1][1][k] for k in l1):
                tags.add("a look back where a count falls")
    if len(dated) < len(seen):
        tags.add("a look with no day")
    if any(sale_day(s["day"]) > d for s in sales if is_int(s["day"]) for d, _ in dated):
        tags.add("a sale of a day after a look")
    if any(s["old"] for s in sales):
        tags.add("an old sale")
    for s in sales:
        d = s["day"]
        odd = "null" if d is None else "text" if isinstance(d, str) else None if not is_num(d) else "part" if not is_int(d) else "below 0" if d < 0 else None
        if odd:
            tags |= {"a sale with an odd day", ("odd days of a sale (kinds)", odd)}
        if odd and not is_int(d):  # does it show that the sale is left out? Not if counting it gives the same shelf
            counted = [dict(x, day=max(0, math.floor(d)) if is_num(d) else 0) if x is s else x for x in sales]
            if any(left_on(shop, r, counted, day) != left[r["key"]] for day, left in dated for r in shop["stock"]):
                tags.add(("a sale left out that would have shown (kinds)", odd))
    if any(d > 5000 for d, _ in dated):
        tags.add("a look past day 5000")
    sold = [r for r in shop["stock"] if any(s["key"] == r["key"] and is_int(s["day"]) for s in sales)]
    if len(sold) > 1:
        tags.add("two rows sold from")
    last = max((d for d, _ in dated), default=None)
    for r in sold:
        if sum(1 for s in sales if s["key"] == r["key"] and is_int(s["day"])) > r["qty"]:
            tags.add("more sales of a row than its count")
        if r["kind"] != "magic" or last is None:
            continue
        did = set()
        left_on(shop, r, sales, last, did)
        if not did:
            continue
        chance = chance_of(r)
        if chance == 0:
            rare = (r["rarity"] or "").strip().lower()
            tags |= {"a sold row that never comes back", ("rows that never come back (kinds)", rare if rare in ("legendary", "artifact") else "none")}
        elif chance < 1:
            tags.add("a magic row left to chance, passed by a cart")
            if "came" in did:
                tags.add("a magic row left to chance, brought back")
    return tags


def shelf_must(case, want):
    first = _lefts(want)[0]
    return any(left != first for left in _lefts(want))


# ------------------------------------------------------------------------------ MKT-01: price_again.jsonl

ROW_FIELDS = ("key", "name", "kind", "priceCp", "costCp", "qty", "reserve")


def find_entry(row, R):
    """(the entry in the books, how it was found), or (None, None)."""
    tail = row["key"].split("-", 1)[1]
    for table, text, how in ((R["ids"], tail, "id"), (R["replaces"], tail, "replaces"), (R["names"], row["name"].strip().lower(), "name")):
        if text in table:
            return table[text], how
    return None, None


def price_truth(case, R):
    shop = case["shop"]
    need(shop["type"] in MARKUP and shop["size"] in SIZES, "the shop's type or size")
    need(set(shop["has"]) <= {"factionId", "haggle", "standing", "priced"}, "`has` names another field")
    dup_free([r["key"] for r in shop["stock"]], "the keys of the shelf")
    after, changed, unknown = [], 0, 0
    for r in shop["stock"]:
        need(isinstance(r["key"], str) and re.match(r"(a?[0-9]+|[^-]{1,8})-.", r["key"]), "a key that is not a few characters, `-` and an id")
        need(r.get("made") is not True, "a thing the DM made: no line of this lane has one (G4 grades it)")
        new = {f: r[f] for f in ROW_FIELDS}
        entry, _ = find_entry(r, R)
        if entry is not None and entry["id"] in USED_UP_UNLISTED:
            raise Ungradable("%s is used up by its own text and the contract prices it whole (S7)" % entry["id"])
        if entry is None:
            unknown += 1
        else:
            need(entry["cost"] is not None, "a row of a book item with no price (%s)" % entry["id"])
            new["costCp"] = entry["cost"]
            new["priceCp"] = max(1, tidy(entry["cost"] * MARKUP[shop["type"]]))
            changed += new["priceCp"] != r["priceCp"]
        after.append(new)
    if {"factionId", "haggle", "standing"} <= set(shop["has"]) or "priced" in shop["has"]:
        return {"offered": False, "after": None, "changed": None, "unknown": None, "offered_after": None, "twice_same": None}
    return {"offered": True, "after": after, "changed": changed, "unknown": unknown, "offered_after": False, "twice_same": True}


def price_null(case, want):
    return dict(dict.fromkeys(want), offered=False)


def price_tags(case, want, R):
    has, tags = set(case["shop"]["has"]), set()
    lacks = {"factionId", "haggle", "standing"} - has
    if not want["offered"]:
        return {"not offered"} | ({"not offered because it was priced"} if lacks else set())
    tags |= {"offered", ("shop types offered (kinds)", case["shop"]["type"])}
    if len(lacks) == 1:
        tags.add(("the one field lacking (kinds)", min(lacks)))
    for r in case["shop"]["stock"]:
        entry, how = find_entry(r, R)
        if entry is None:
            tags.add("a row no book has")
            continue
        if how != "id":
            tags.add("a thing found by name or by replaces")
        for field, tag in (("half", "a potion or ammunition"), ("scroll", "a Spell Scroll"),
                           ("used_up", "one of the thirteen things that are used up"),
                           ("stays_whole", "a thing of many uses that stays whole"), ("bundle", "a thing sold by the bundle")):
            if entry[field]:
                tags.add(tag)
        if entry["used_up"]:
            tags.add(("rarities of the thirteen (kinds)", entry["rarity"]))
        if entry["id"] in JOINED:
            tags.add(("the three that join the thirteen (kinds)", entry["id"]))
    return tags


def price_must(case, want):
    return bool(want["changed"])


# ----------------------------------------------------------------- MKT-02: demand.jsonl, round_trip.jsonl

def region_ok(place):
    need(place["region"] is None or isinstance(place["region"], str), "a region that is no id")
    need(place["regionMod"] is None or (is_num(place["regionMod"]) and 0.5 <= place["regionMod"] <= 2), "a regionMod outside 0.5 to 2")


def seller_ok(case):
    shop_ok(case["shop"])
    need(is_int(case["shop"]["standing"]) and -5 <= case["shop"]["standing"] <= 10, "a standing outside -5 to 10")
    need(is_int(case["attitude"]) and -15 <= case["attitude"] <= 20, "an attitude outside -15 to 20")
    need(is_int(case["row"]["priceCp"]) and case["row"]["priceCp"] >= 1, "a price that is not whole copper")


def same_good(case, b, good=good_of):
    return good(b["name"]) == good(case["row"]["name"])


def steps_bought(case, good=good_of):
    c = case["campaign"]
    if c is None or c["region"] is None:
        return 0
    return sum(max(0, 10 - (c["day"] - b["day"])) for b in case["bought"]
               if is_int(b["day"]) and not b["old"] and same_good(case, b, good) and b["region"] == c["region"] and c["day"] - b["day"] >= 0)


def demand_truth(case, R):
    c = case["campaign"]
    seller_ok(case)
    if c is not None:
        region_ok(c)
        need(is_int(c["day"]), "a campaign with no day")
    clear_name(case["row"]["name"])
    log = []
    for b in case["bought"]:
        need("campaignId" not in b, "a purchase with a campaign's id: no line of this lane has one")
        need(isinstance(b["old"], bool), "`old` is not true or false")
        day = ABSENT if b["day"] is None else b["day"] if c is not None else None
        log.append(purchase(b["name"], TEXT, b["shop"], PRICE, day, ABSENT if b["region"] is None else b["region"], b["old"]))
    if case["attitude"]:
        log.append(haggle_record(case["shop"]["id"], case["attitude"], day=earlier(c["day"]) if c else None))
    steps = steps_bought(case)
    demand = (200 + min(100, steps)) / 200
    return {"answer": {"priceCp": price_of(case["row"]["priceCp"], c and c["regionMod"], case["attitude"], case["shop"]["standing"], demand),
                       "demand": demand, "attitude": case["attitude"], "standing": case["shop"]["standing"]}, "log": log}


def plain_price(case):
    return price_of(case["row"]["priceCp"], case["campaign"] and case["campaign"]["regionMod"], case["attitude"], case["shop"]["standing"], 1.0)


def demand_null(case, want):
    return dict(want, answer=dict(want["answer"], demand=1, priceCp=plain_price(case)))


def demand_tags(case, want, R):
    c, tags = case["campaign"], {("steps of regard (kinds)", step_of(case["shop"]["standing"])[0])}
    if case["attitude"]:
        tags.add("an attitude that is not 0")
    if want["answer"]["demand"] > 1:
        tags.add("dearer by the rules")
    if want["answer"]["priceCp"] != plain_price(case):
        tags.add("dearer, and the price moves")
    if c is None:
        return tags | {"no campaign"}
    if c["region"] is None:
        return tags | {"a campaign with no region"}
    if steps_bought(case) > 100:
        tags.add("at the most")
    near = [b for b in case["bought"] if other_script(b["name"]) and not b["old"] and b["region"] == c["region"] and is_int(b["day"]) and 0 <= c["day"] - b["day"] < 10]
    # it shows the rule only when the rule from before takes the two for one thing, and so asks for another factor
    if (other_script(case["row"]["name"]) and {True, False} <= {same_good(case, b) for b in near if same_good(case, b, slug)}
            and min(100, steps_bought(case)) != min(100, steps_bought(case, slug))):
        tags.add("two things named in another script, and one of them counts")
    for b in case["bought"]:
        day = b["day"] if is_int(b["day"]) else read_loosely(b["day"])
        age = 0 if day is None else c["day"] - math.floor(day)
        # what is wrong with it: a purchase shows a rule only when that rule alone decides whether it counts
        why = [w for w, off in (("a purchase of another thing", not same_good(case, b)), ("a purchase in another region", b["region"] != c["region"]),
                                ("an old purchase", b["old"]), ("a purchase of a later day", age < 0), ("a purchase ten days old or more", age >= 10),
                                ("a purchase whose day is no whole number", not is_int(b["day"]))) if off]
        if len(why) == 1:
            tags.add(why[0])
        elif not why:
            tags |= {t for t, on in (("a counted purchase one to nine days old", age >= 1), ("a counted purchase at another shop", b["shop"] != case["shop"]["id"]),
                                     ("a counted purchase spelled another way", b["name"] != case["row"]["name"])) if on}
    return tags


def demand_must(case, want):
    return want["answer"]["priceCp"] != plain_price(case)


def trip_answer(case, demand_moves=True):
    buy, sell = case["buy_at"], case["sell_at"]
    paid = [price_of(case["row"]["priceCp"], buy["regionMod"], case["attitude"], case["shop"]["standing"],
                     (200 + min(100, 10 * i)) / 200 if demand_moves and buy["region"] is not None else 1.0) for i in range(int(case["n"]))]
    sold_at = float(1 if sell["regionMod"] is None else sell["regionMod"])
    log = [haggle_record(case["shop"]["id"], case["attitude"], day=earlier(buy["day"]))] if case["attitude"] else []
    log += [purchase(case["row"]["name"], case["row"]["key"], case["shop"]["id"], p, buy["day"], ABSENT if buy["region"] is None else buy["region"], False)
            for p in paid]
    return {"paid": paid, "cost": list(paid), "offers": [math.floor((p / 2) * sold_at) for p in paid], "log": log}


def trip_truth(case, R):
    seller_ok(case)
    region_ok(case["buy_at"])
    region_ok(case["sell_at"])
    need(is_int(case["n"]) and 1 <= case["n"] <= 12, "n is not 1 to 12")
    need(is_int(case["buy_at"]["day"]) and is_int(case["sell_at"]["day"]) and case["sell_at"]["day"] >= case["buy_at"]["day"], "the days of the trip")
    stock = case["shop"]["stock"]
    need(len(stock) == 1 and stock[0]["key"] == case["row"]["key"] and stock[0]["qty"] == 12, "the shop's shelf is not the one row, 12 of it")
    return trip_answer(case)


def trip_null(case, want):
    return trip_answer(case, demand_moves=False)


def trip_extra(row, case, want):
    """The requirement itself, held to the app's own numbers: no coin is ever made."""
    paid, offers = row["paid"], row["offers"]
    out = ["a thing sells for %r and cost %r" % (o, p) for p, o in zip(paid, offers) if o > p]
    if sum(offers) > sum(paid):
        out.append("the trip makes coin: %r paid, %r got" % (sum(paid), sum(offers)))
    return out


def trip_tags(case, want, R):
    buy, sell, tags = case["buy_at"], case["sell_at"], set()
    if sell["regionMod"] == 2:
        tags.add("sold at 2")
        if buy["regionMod"] == 0.5:
            tags.add("bought at 0.5, sold at 2")
    if case["n"] >= 5:
        tags.add("five or more bought")
    if case["attitude"] == 20 and step_of(case["shop"]["standing"])[0] == "Revered":
        tags.add("attitude 20 and Revered")
    if case["row"]["priceCp"] < 10:
        tags.add("a price under 10 copper")
    return tags


def trip_must(case, want):
    return True


# ----------------------------------------------------------------------------------- MKT-02: regard.jsonl

def regard_play(case, custom_counts=True, tags=None):
    """Every step's answer, and (S, follows, on) at the end."""
    shop = case["shop"]
    mark = SIZES[shop["size"]][2]
    s, on, follows = shop["standing"], True, False
    since, old, by_hero = 0, 0, {}  # coin spent, coin on old lines, and coin by hero, since the DM last said something
    tags = set() if tags is None else tags
    out, raised, was_raised, off_once, followed_rich = [], False, False, False, False
    for x in case["steps"]:
        do = x["do"]
        if do == "buy":
            need(is_int(x["paid"]) and x["paid"] >= 0 and isinstance(x["old"], bool) and isinstance(x["hero"], str), "a purchase's fields")
            if x["old"]:
                old += x["paid"]
            else:
                since += x["paid"]
                by_hero[x["hero"]] = by_hero.get(x["hero"], 0) + x["paid"]
        elif do == "elsewhere":
            need(is_int(x["paid"]) and x["paid"] >= 0, "a purchase's fields")
        elif do in ("set", "custom", "follow"):
            if do == "set":
                need(not follows, "a `set` while the shop follows a faction")
                need(is_int(x["value"]) and -10 <= x["value"] <= 10, "a regard outside -10 to 10")
                s = x["value"]
                if was_raised:
                    tags.add("a set after a raise")
            elif do == "custom":
                need(isinstance(x["on"], bool), "`on` is not true or false")
                if x["on"] and off_once:
                    tags.add("custom off, then on again")
                on, off_once = x["on"], off_once or not x["on"]
            elif x["faction"] is None:
                follows = False
                if followed_rich:
                    tags.add("following with the mark spent, then let go")
            else:
                need(isinstance(x["faction"], dict), "a faction that is no object")
                follows, s = True, whole(x["faction"].get("standing"))  # text, true and false are no standing: 0 (Q3)
            if do != "follow" or x["faction"] is None:
                since, old, by_hero = 0, 0, {}
        elif do != "look":
            raise BadInput("a step the contract does not name (%r)" % do)
        step = step_of(s)[0]
        rich = since >= mark
        raised = custom_counts and on and not follows and rich and step in RAISED_TO
        now = RAISED_TO[step] if raised else s
        out.append({"set": s, "now": now, "step": step_of(now)[0], "raised": raised})
        was_raised = was_raised or raised
        followed_rich = followed_rich or (follows and rich)
        free = on and not follows and step in RAISED_TO
        for tag, hit in (("a raise by the rules", raised), (("steps raised from (kinds)", step), raised),
                         (("sizes with a raise (kinds)", shop["size"]), raised), ("on the mark exactly", raised and since == mark),
                         ("one copper short of the mark", free and since == mark - 1), ("three times the mark spent", raised and since >= 3 * mark),
                         ("custom off with the mark spent", not on and not follows and rich and step in RAISED_TO),
                         ("following a faction with the mark spent", follows and rich),
                         ("Hostile with the mark spent", on and rich and not follows and step == "Hostile"),
                         ("Revered with the mark spent", on and rich and not follows and step == "Revered"),
                         ("old purchases that would have been enough", free and not rich and since + old >= mark),
                         ("two heroes reach the mark only together", raised and len(by_hero) > 1 and max(by_hero.values()) < mark)):
            if hit:
                tags.add(tag)
    return out, s, follows, on


def field_list(ok, never):
    """A list of a shop's field names, each once, with the fields every shop has and with those `ok` adds to them."""
    names = sorted(SHOP_FIELDS | ok)
    return Is(lambda v: isinstance(v, list) and all(isinstance(f, str) and f for f in v) and len(set(v)) == len(v) and set(names) <= set(v) and not never & set(v),
              names, 7, "the names of a shop's fields (with %s, without %s)" % (", ".join(names), ", ".join(sorted(never))))


def regard_answer(case, custom_counts=True):
    shop = case["shop"]
    steps, s, follows, on = regard_play(case, custom_counts)
    # The server says the regard in effect, and keeps back whom the shop follows and what custom has come to (Q4).
    player = {"standing": steps[-1]["now"], "step": steps[-1]["step"], "regard": steps[-1]["now"], "custom": ABSENT,
              "keys": [r["key"] for r in shop["stock"] if s >= 2 or not r["reserve"]], "fields": field_list({"regard"}, KEPT_BACK)}
    # The record must hold what the DM did last: whom the shop follows, or that custom is switched off.
    record = field_list({"factionId"} if follows else set() if on else {"custom"}, {"regard"})
    log = []
    for x in case["steps"]:
        if x["do"] == "buy":
            log.append(purchase(TEXT, TEXT, shop["id"], x["paid"], None, None, x["old"], x["hero"]))
        elif x["do"] == "elsewhere":
            other = Is(lambda v: isinstance(v, str) and v != shop["id"], shop["id"] + "-other", shop["id"], "another shop")
            log.append(purchase(TEXT, TEXT, other, x["paid"], None, None, False))
    return {"steps": steps, "player": player, "record_fields": record, "log": log}


def regard_truth(case, R):
    shop = case["shop"]
    shop_ok(shop)
    need(is_int(shop["standing"]) and -10 <= shop["standing"] <= 10, "a standing outside -10 to 10")
    need(shop["made"] in ("3.9", "3.8") and case["steps"], "`made`, or no step")
    dup_free([r["key"] for r in shop["stock"]], "the keys of the shelf")
    need(all(isinstance(r["reserve"], bool) for r in shop["stock"]), "`reserve` is not true or false")
    return regard_answer(case)


def regard_null(case, want):
    return regard_answer(case, custom_counts=False)


def regard_extra(row, case, want):
    """A record's `good` is its own item's name, and a player is sent the DM's fields less those kept back, and `regard`."""
    out, sent, due = [], set(row["player"]["fields"]), (set(row["record_fields"]) - KEPT_BACK) | {"regard"}
    if sent != due:
        out.append("player.fields: %s" % "; ".join("%s: %s" % (what, ", ".join(sorted(f))) for what, f in (("sent and should not be", sent - due), ("not sent", due - sent)) if f))
    for i, rec in enumerate(row["log"]):
        p = rec["payload"]
        if p.get("good") is not None and p["good"] != good_of(p["item"]):
            out.append("log[%d]: good %r is not %r's" % (i, p["good"], p["item"]))
    return out


def regard_tags(case, want, R):
    tags = set()
    regard_play(case, tags=tags)
    if case["shop"]["made"] == "3.8":
        tags.add("made 3.8")
    last = want["steps"][-1]
    if last["raised"] and last["now"] == 2 and any(r["reserve"] for r in case["shop"]["stock"]):
        tags.add("raised to Friendly at the end, a row in reserve")
    return tags


def regard_must(case, want):
    return any(s["raised"] for s in want["steps"])


# ----------------------------------------------------------------------------------- MKT-03: haggle.jsonl

def limits(h):
    h = h or {}
    pick = lambda k, lo, hi, plain: plain if h.get(k) is None else held(rnd(h[k]), lo, hi)  # noqa: E731
    return {"on": h.get("on") is not False, "tries": pick("tries", 1, 10, 3), "most": pick("most", 0, 30, 20), "dc": pick("dc", 5, 30, 15)}


def door(case, past, ways_count=True):
    lim, hero = limits(case["shop"]["haggle"]), case["ask"]["hero"]
    mine = [p for p in past if p["hero"] == hero]
    today = [p for p in mine if case["day"] is None or p["day"] == case["day"]]
    lost = {p["way"] or "persuasion" for p in today if not p["success"]} if ways_count else set()
    attitude = min(mine[-1]["attitude"], lim["most"]) if mine and lim["on"] else 0
    left = max(0, lim["tries"] - len(today))
    step = step_of(case["shop"]["standing"])[0]
    why = next((w for w, hit in (("off", not lim["on"]), ("regard", step in ("Hostile", "Unfriendly")), ("floor", attitude >= lim["most"]),
                                 ("caught", "deception" in lost), ("tries", left == 0)) if hit), None)  # `ways` is struck (Q0)
    return {"open": why is None, "why": why, "attitude": attitude, "tried": len(today), "triesLeft": left, "dc": lim["dc"],
            "advantage": step in ("Friendly", "Revered"), "shut": [w for w in WAYS if w in lost]}


AFTER = ("open", "why", "attitude", "tried", "triesLeft", "shut")


def haggle_answer(case, past=None, way=None, ways_count=True):
    ask, past = case["ask"], case["past"] if past is None else past
    way = ask["way"] if way is None else way
    d = door(case, past, ways_count)
    why = "way" if way not in WAYS else d["why"] or ("failed" if way in d["shut"] else None)
    log = [haggle_record(case["shop"]["id"], p["attitude"], p["success"], ABSENT if p["way"] is None else p["way"],
                         ABSENT if p["day"] is None else p["day"], p["hero"]) for p in case["past"]]
    if why:
        return {"door": d, "result": {"ok": False, "why": why, "nat": None, "roll": None, "success": None, "attitude": d["attitude"]},
                "event": None, "after": {k: d[k] for k in AFTER}, "log": log}
    nat = max(ask["faces"]) if d["advantage"] else ask["faces"][0]
    roll = nat + ask["mod"]
    won = roll >= d["dc"]
    moved = 5 + nat // 5 if won else -10 if way == "intimidation" else -5
    attitude = min(limits(case["shop"]["haggle"])["most"], max(-15, d["attitude"] + moved))
    a = door(case, past + [{"hero": ask["hero"], "way": way, "success": won, "attitude": attitude, "day": case["day"]}], ways_count)
    event = {"type": "haggle", "characterId": ask["hero"],
             "payload": {"shopId": case["shop"]["id"], "roll": roll, "dc": d["dc"], "success": won, "attitude": attitude, "way": way,
                         "day": ABSENT if case["day"] is None else case["day"]}}
    return {"door": d, "result": {"ok": True, "why": None, "nat": nat, "roll": roll, "success": won, "attitude": attitude},
            "event": event, "after": {k: a[k] for k in AFTER}, "log": log}


def haggle_truth(case, R):
    shop, ask = case["shop"], case["ask"]
    need(isinstance(shop["id"], str) and is_int(shop["standing"]) and -10 <= shop["standing"] <= 10, "the shop's id or standing")
    h = shop["haggle"] or {}
    need(all(h.get(k) is None or is_num(h[k]) for k in ("tries", "most", "dc")), "a limit that is no number")
    need(case["day"] is None or is_int(case["day"]), "a day that is not whole")
    need(len(ask["faces"]) == 2 and all(is_int(f) and 1 <= f <= 20 for f in ask["faces"]), "faces that no die shows")
    need(is_int(ask["mod"]) and isinstance(ask["way"], str) and isinstance(ask["hero"], str), "the ask's fields")
    for p in case["past"]:
        need(p["way"] is None or p["way"] in WAYS, "a past try by a way there is not")
        need(isinstance(p["success"], bool) and is_int(p["attitude"]) and (p["day"] is None or is_int(p["day"])), "a past try's fields")
    return haggle_answer(case)


def haggle_null(case, want):
    return haggle_answer(case, way="persuasion", ways_count=False)


def haggle_tags(case, want, R):
    ask, r, h, tags = case["ask"], want["result"], case["shop"]["haggle"] or {}, set()
    way, hero, day = ask["way"], ask["hero"], case["day"]
    if any(h.get(k) is not None and held(rnd(h[k]), lo, hi) != h[k] for k, lo, hi in (("tries", 1, 10), ("most", 0, 30), ("dc", 5, 30))):
        tags.add("limits out of bounds")
    if day is None:
        tags.add("no days are counted")
    if any(p["hero"] != hero and not p["success"] and p["day"] == day for p in case["past"]):
        tags.add("another hero's failure today")
    if any(p["way"] is None for p in case["past"]):
        tags.add("a past try with no way")
    if not r["ok"]:
        if r["why"] == "caught" and len(want["door"]["shut"]) == 3:  # where all three show in `shut`, and the lie is the reason (Q0)
            tags.add("refused, all three ways lost today")
        return tags | {"refused %s" % r["why"]}
    tags |= {"accepted by %s" % way, "%s by %s" % ("won" if r["success"] else "lost", way)}
    if h.get("dc") is not None:
        tags.add("accepted at a dc the DM set")
        if (r["roll"] >= 15) != r["success"]:
            tags.add("accepted where 15 would go the other way")
    if want["door"]["advantage"]:
        tags.add("accepted with Advantage")
        if (ask["faces"][0] + ask["mod"] >= want["door"]["dc"]) != r["success"]:
            tags.add("the second die decides")
    if day is not None and any(p["hero"] == hero and not p["success"] and p["day"] == day - 1 and (p["way"] or "persuasion") == way for p in case["past"]):
        tags.add("accepted, the same way failed the day before")
    if not r["success"] and want["door"]["attitude"] <= -10:
        tags.add("lost at an attitude of -10 or lower")
    return tags


def haggle_must(case, want):
    r = want["result"]
    return r["why"] in ("tries", "caught", "failed") or (r["ok"] and case["ask"]["way"] != "persuasion")


# ---------------------------------------------------------------------------------- MKT-04: ripples.jsonl

SUGGESTED = ("from", "to", "moved", "by", "value")


def ripples_play(case, blind=False, tags=None):
    """Every step's answer. `blind` is the app as it was: nothing is ever suggested."""
    tags = set() if tags is None else tags
    F = {f["id"]: {"standing": f["standing"], "public": f["public"], "ties": [(t["to"], t["feeling"]) for t in f["ties"]]} for f in case["factions"]}
    moved, parts, out = {}, {}, []

    def pull(a, b):
        return held(sum(held(rnd(feel), -2, 2) for x, y in ((a, b), (b, a)) for to, feel in F[x]["ties"] if to == y), -2, 2)

    def share(amount, p):
        return int(math.copysign(abs(amount * p) // 4, amount * p)) if amount * p else 0

    def suggested():
        rows = []
        for (a, b), m in moved.items():
            x = share(m, pull(a, b))
            by = held(F[b]["standing"] + x, -10, 10) - F[b]["standing"]
            if x != by:
                tags.add("held at 10 or -10")
            if by:
                rows.append({"from": a, "to": b, "moved": m, "by": by, "value": F[b]["standing"] + by})
        return [] if blind else rows

    def known(faction):
        if faction not in F:
            raise Ungradable("a cut or a removal of a faction that is not there (Q8)")

    if any(sum(1 for t in F[a]["ties"] if t[0] == b) and sum(1 for t in F[b]["ties"] if t[0] == a) for a in F for b in F if a < b):
        tags.add("ties on both records")
    if any(abs(rnd(feel)) > 2 for f in F.values() for to, feel in f["ties"] if to in F):
        tags.add("a feeling past 2")
    for x in case["steps"]:
        do, done, event = x["do"], None, None
        if do in ("stand", "both"):
            sets = [x] if do == "stand" else x["sets"]
            need(all(is_num(s["value"]) and isinstance(s["faction"], str) for s in sets), "a change whose value is no number, or that names no faction")
            last = {}  # what each faction there is comes to: made whole and held first, and the last one counts (Q2)
            for s in sets:
                a, value = s["faction"], whole(s["value"])
                if a not in F:
                    tags.add("a change to a faction that is not there")
                    continue
                if abs(rnd(held(s["value"], -1000, 1000))) > 10:
                    tags.add("a value past 10 or below -10")
                last.setdefault(a, []).append(value)
            if len(last) > 1:
                tags.add("several set in one save")
            for a, values in last.items():
                old = F[a]["standing"]
                tied = [b for b in F if b != a and pull(a, b)]
                if tied and any(v not in (values[-1], old) for v in values[:-1]):
                    tags.add("one faction set twice in one save")
                delta = values[-1] - old
                for b in tied if delta else ():
                    moved[a, b] = moved.get((a, b), 0) + delta
                    parts.setdefault((a, b), []).append(delta)
                    if moved[a, b] == 0:
                        del moved[a, b], parts[a, b]
                        tags.add("a change taken back")
            for a, values in last.items():
                F[a]["standing"] = values[-1]
        elif do == "answer":
            need(isinstance(x["yes"], bool), "`yes` is not true or false")
            shown = next((r for r in suggested() if (r["from"], r["to"]) == (x["from"], x["to"])), None)
            done = shown is not None and (not x["yes"] or x["by"] == shown["by"])
            if done:
                del moved[x["from"], x["to"]], parts[x["from"], x["to"]]
                tags.add("accepted" if x["yes"] else "left")
                if x["yes"]:
                    b = x["to"]
                    F[b]["standing"] = shown["value"]
                    event = {"type": "faction_standing", "characterId": ABSENT, "payload": {"factionId": b, "value": shown["value"], "public": F[b]["public"], "day": case["day"]}}
                    for c in F:
                        if c not in (b, x["from"]):
                            v = F[c]["standing"]
                            if held(v + share(shown["by"], pull(b, c)), -10, 10) != v:
                                tags.add("an accepted change that would have moved a third")
            else:
                tags.add("an answer that is not the one shown, or to nothing")
        elif do == "cut":
            known(x["faction"])
            F[x["faction"]]["ties"] = [t for t in F[x["faction"]]["ties"] if t[0] != x["to"]]
            tags.add("a cut or a removal")
        elif do == "remove":
            known(x["faction"])
            del F[x["faction"]]
            for e in [e for e in moved if x["faction"] in e]:
                del moved[e], parts[e]
            tags.add("a cut or a removal")
        else:
            raise BadInput("a step the contract does not name (%r)" % do)
        rows = suggested()
        for r in rows:
            a, b = r["from"], r["to"]
            p = pull(a, b)
            tags.add("a suggestion by the rules")
            for tag, hit in (("a suggestion below 0", r["by"] < 0), ("a suggestion for a pull below 0", p < 0),
                             ("small changes that only add up together", len(parts[a, b]) > 1 and all(share(d, p) == 0 for d in parts[a, b])),
                             ("suggested by a tie on the other's record alone", all(t[0] != b for t in F[a]["ties"]))):
                if hit:
                    tags.add(tag)
        out.append({"standings": Exact({k: f["standing"] for k, f in F.items()}), "suggested": Bag(rows, SUGGESTED), "done": done, "event": event})
    return out


def ripples_truth(case, R):
    dup_free([f["id"] for f in case["factions"]], "the factions' ids")
    need(is_num(case["day"]) and case["steps"], "no day, or no step")
    for f in case["factions"]:
        need(is_int(f["standing"]) and abs(f["standing"]) <= 10 and isinstance(f["public"], bool), "a faction's standing or `public`")
        need(all(is_num(t["feeling"]) for t in f["ties"]), "a tie whose feeling is no number")
    return {"steps": ripples_play(case), "player_told": False}


def ripples_null(case, want):
    return dict(want, steps=ripples_play(case, blind=True))


def ripples_extra(row, case, want):
    """No field of a record holds a faction's name (factionId is the id it must be)."""
    names, out = [f["name"] for f in case["factions"] if isinstance(f.get("name"), str) and f["name"].strip()], []

    def texts(v, at):
        if isinstance(v, str):
            yield at, v
        elif isinstance(v, dict):
            for k, w in v.items():
                if at + "." + k != "event.payload.factionId":
                    yield from texts(w, at + "." + k)
        elif isinstance(v, list):
            for w in v:
                yield from texts(w, at)

    for i, s in enumerate(row["steps"]):
        for at, text in texts(s["event"], "event"):
            if at != "event.type" and any(re.search(r"(?<!\w)%s(?!\w)" % re.escape(n), text, re.I) for n in names):
                out.append("steps[%d].%s holds a faction's name" % (i, at))
    return out


def ripples_tags(case, want, R):
    tags = set()
    ripples_play(case, tags=tags)
    return tags


def ripples_must(case, want):
    return any(s["suggested"].rows for s in want["steps"])


# ------------------------------------------------------------------------------------ MKT-05: steps.jsonl

def steps_truth(case, R):
    v = case["value"]
    n, step = whole(v), step_of(v)[0]
    words = "%s (%s)" % (step, signed(n))
    want = {"words": words, "story": "A faction: " + words, "chart_dm": step, "chart_player": step}
    if is_int(v) and -10 <= v <= 10:
        want["tie"] = None if v == 0 else "stands at %s with" % words
    return want


def steps_null(case, want):
    s = signed(whole(case["value"]))
    return dict(want, words=s, story="A faction: " + s, chart_dm=s, chart_player=s, **({"tie": "stands at %s with" % s if s != "0" else None} if "tie" in want else {}))


def steps_tags(case, want, R):
    v = case["value"]
    if is_int(v) and -10 <= v <= 10:
        return {("whole numbers from -10 to 10 (kinds)", int(v))}
    return {"other values"} | ({"a text that reads as a number"} if isinstance(v, str) and whole(read_loosely(v)) else set())


def steps_must(case, want):
    return whole(case["value"]) != 0


# ----------------------------------------------------------------------------------------------- judging

def _pick(row, fields):
    return {f: row[f] for f in fields}


def _strip(rows, answers):
    return [{k: v for k, v in r.items() if k not in answers} for r in rows]


def _key(part):
    def plain(v):  # 3 and 3.0 are one number
        if isinstance(v, dict):
            return {k: plain(w) for k, w in v.items()}
        if isinstance(v, list):
            return [plain(w) for w in v]
        return int(v) if isinstance(v, float) and is_int(v) else v
    return json.dumps(plain(part), sort_keys=True, separators=(",", ":"))


def _no_extra(row, case, want):
    return []


KINDS = {
    "shelf_days.jsonl": dict(truth=shelf_truth, null=shelf_null, tags=shelf_tags, must=shelf_must, extra=_no_extra,
                             case=lambda r: dict(_pick(r, ("shop", "sales")), looks=[{"day": k["day"]} for k in r["looks"]])),
    "price_again.jsonl": dict(truth=price_truth, null=price_null, tags=price_tags, must=price_must, extra=_no_extra,
                              case=lambda r: _pick(r, ("shop",))),
    "demand.jsonl": dict(truth=demand_truth, null=demand_null, tags=demand_tags, must=demand_must, extra=_no_extra,
                         case=lambda r: _pick(r, ("campaign", "shop", "row", "bought", "attitude"))),
    "round_trip.jsonl": dict(truth=trip_truth, null=trip_null, tags=trip_tags, must=trip_must, extra=trip_extra,
                             case=lambda r: _pick(r, ("shop", "attitude", "row", "buy_at", "n", "sell_at"))),
    "regard.jsonl": dict(truth=regard_truth, null=regard_null, tags=regard_tags, must=regard_must, extra=regard_extra,
                         case=lambda r: dict(shop=r["shop"], steps=_strip(r["steps"], ("set", "now", "step", "raised")))),
    "haggle.jsonl": dict(truth=haggle_truth, null=haggle_null, tags=haggle_tags, must=haggle_must, extra=_no_extra,
                         case=lambda r: _pick(r, ("shop", "day", "past", "ask"))),
    "ripples.jsonl": dict(truth=ripples_truth, null=ripples_null, tags=ripples_tags, must=ripples_must, extra=ripples_extra,
                          case=lambda r: dict(factions=r["factions"], day=r["day"], steps=_strip(r["steps"], ("standings", "suggested", "done", "event"))),
                          unit=lambda c: _pick(c, ("factions", "steps"))),
    "steps.jsonl": dict(truth=steps_truth, null=steps_null, tags=steps_tags, must=steps_must, extra=_no_extra,
                        case=lambda r: _pick(r, ("value",))),
}
SLIPS = (KeyError, TypeError, AttributeError, IndexError, ValueError, OverflowError)


def judged(name, row, case, want):
    """The one grading function: the reasons a line's answers are wrong (none: right). The app's answer, the null,
    the honest answer and every spoiled one go through it."""
    failed = ["the app failed on this case: %s" % (row[APP_ERROR],)] if APP_ERROR in row else []
    try:
        reasons = diff(want, row)
        return failed + reasons + (KINDS[name]["extra"](row, case, want) if not reasons else [])
    except SLIPS as e:
        return failed + ["an answer is not in the contract's form (%s: %s)" % (type(e).__name__, e)]


def line_of(name, case, want):
    """The case with an answer that is what `want` asks for."""
    row = lay(copy.deepcopy(case), fill(want))
    if name == "regard.jsonl":  # a planted record's `good` goes with its planted item
        for rec in row["log"]:
            if "good" in rec["payload"]:
                rec["payload"]["good"] = good_of(rec["payload"]["item"])
    return row


_worked = {}  # what the lane works out for a case, kept: it hangs on nothing but the case and the pinned rules data


def work_out(name, case, R):
    """The truth, the tags, whether the null is right, whether the break must spoil it, and the self-check."""
    kind, memo = KINDS[name], (name, _key(case), judged)
    if memo in _worked:
        return _worked[memo]
    want = kind["truth"](case, R)
    w = {"want": want, "tags": kind["tags"](case, want, R), "must": kind["must"](case, want), "selfcheck": []}
    w["null_right"] = not judged(name, line_of(name, case, kind["null"](case, want)), case, want)
    honest = line_of(name, case, want)
    if judged(name, honest, case, want):
        w["selfcheck"].append("this lane's honest answer was judged wrong")
    blind = 0
    for answer in spoiled(want):
        if not judged(name, lay_flat(honest, answer), case, want):
            blind += 1
    if blind:
        w["selfcheck"].append("%d answers with one thing changed were judged right" % blind)
    _worked[memo] = w
    return w


def lay_flat(honest, answer):
    """A spoiled answer in place of the honest one. Its top fields replace the line's; one left out is taken away."""
    out = {k: v for k, v in honest.items() if k in ("id",)}
    out.update(answer)
    return out


def grade_file(name, rows, R):
    """Every distinct unit of one file, judged: the units by key, and their order."""
    kind, units, order = KINDS[name], {}, []
    for n, row in enumerate(rows):
        rid = row.get("id") if isinstance(row, dict) else None
        rid = rid if isinstance(rid, str) else "line %d" % (n + 1)
        failed = isinstance(row, dict) and APP_ERROR in row
        u = {"id": rid, "state": "graded", "bad": [], "null_right": False, "tags": set(), "must": False, "selfcheck": [], "copies": 1, "failed": failed}
        app_says = ["the app failed on this case: %s" % (row[APP_ERROR],)] if failed else []
        key = "no key, line %d" % n
        try:
            if not isinstance(row, dict):
                raise BadInput("the line is not a JSON object")
            case = kind["case"](row)
            key = _key(kind["unit"](case) if "unit" in kind else case)
            w = work_out(name, case, R)
        except Ungradable as e:
            u["state"], u["bad"] = ("graded", app_says) if failed else ("ungraded", [str(e)])
        except BadInput as e:
            u["bad"] = app_says + ["the line breaks the contract: %s" % e]
        except SLIPS as e:
            u["bad"] = app_says + ["the line breaks the contract's form (%s: %s)" % (type(e).__name__, e)]
        else:
            u.update(bad=judged(name, row, case, w["want"]), null_right=w["null_right"], tags=w["tags"], must=w["must"],
                     selfcheck=["%s %s: %s" % (name, rid, p) for p in w["selfcheck"]])
        if key in units:  # a line seen twice counts once, and is right only when every copy is
            first = units[key]
            first["copies"] += 1
            first["bad"] = first["bad"] or u["bad"]
            if u["state"] == "graded":
                first["state"] = "graded"
        else:
            units[key] = u
            order.append(key)
    return units, order


def grade_files(files, R):
    return {name: grade_file(name, files[name]["rows"], R) for name in FILES}


def coverage_counts(graded):
    seen, kinds = {}, {}
    for name in FILES:
        stem = name.split(".")[0]
        for u in graded[name][0].values():
            if u["state"] != "graded":
                continue
            tags = set(u["tags"])
            if u["tags"] and not u["null_right"]:
                tags.add("units the null gets wrong")
            for t in tags:
                if isinstance(t, tuple):
                    kinds.setdefault("%s: %s" % (stem, t[0]), set()).add(t[1])
                else:
                    seen["%s: %s" % (stem, t)] = seen.get("%s: %s" % (stem, t), 0) + 1
    seen.update({k: len(v) for k, v in kinds.items()})
    return {k: seen.get(k, 0) for k in COVERAGE}


def empty_table():
    return {r: {"units": 0, "right": 0, "wrong": 0, "ungraded": 0, "null_right": 0, "wrong_ids": [], "ungraded_ids": []} for r in REQUIREMENTS}


def requirement_table(graded):
    table = empty_table()
    for name in FILES:
        units, order = graded[name]
        for k in order:
            u, t = units[k], table[REQ_OF[name]]
            label = "%s %s" % (name.split(".")[0], u["id"])
            if u["state"] == "ungraded":
                t["ungraded"] += 1
                t["ungraded_ids"].append("%s: %s" % (label, u["bad"][0]))
                continue
            t["units"] += 1
            t["null_right"] += u["null_right"]
            t["wrong" if u["bad"] else "right"] += 1
            if u["bad"]:
                t["wrong_ids"].append("%s: %s" % (label, u["bad"][0]))
    return table


# ---------------------------------------------------------------------------------------------- collect

def _run_command(run_dir, root, extra_env):
    env = dict(os.environ, GYM_RUN_DIR=run_dir, **extra_env)
    try:
        r = subprocess.run(list(COLLECT), cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=COLLECT_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as e:
        return {"error": "%s: %s" % (type(e).__name__, e)}
    with open(os.path.join(run_dir, "collect.log"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(r.stdout + r.stderr)
    return {"exit": r.returncode}


def collect(run_dir, root, mode):
    """Run the contract's command into run_dir, then once per break switch into a sub-folder (the controls that
    must fail). Returns the facts the runner keeps in its manifest. Writes nothing outside run_dir."""
    run_dir = os.path.abspath(run_dir)
    facts = {"stand_in": False, "command": list(COLLECT), "break_env": os.environ.get(BREAK_ENV) or None}
    facts.update(_run_command(run_dir, root, {}))
    facts["breaks"] = {}
    for word in BREAKS:
        sub = os.path.join(run_dir, BREAK_DIR % word)
        os.makedirs(sub, exist_ok=True)
        facts["breaks"][word] = _run_command(sub, root, {BREAK_ENV: word})
    return facts


# ------------------------------------------------------------------------------------------------ grade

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
            with open(os.path.join(folder, name), encoding="utf-8", newline="\n") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        rows.append(None)  # a line that is not JSON: a wrong unit
        except (OSError, UnicodeDecodeError):
            found = False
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
    """The contract's worked numbers, by this lane's own rules, with no run and no rules data."""
    rope = {"key": "0-rope", "name": "Rope", "kind": "gear", "rarity": None, "qty": 5, "priceCp": 100}
    cloak = dict(rope, key="0-cloak", kind="magic", rarity="Uncommon", qty=1)
    shop = {"id": "shop-a1", "size": "town"}
    sold = [{"key": "0-rope", "day": d} for d in (1, 1, 1, 1, 1, 1, 3)]
    trade = lambda price, mod, att, st, d: price_of(price, mod, att, st, d)  # noqa: E731
    pulled = lambda feel, by: ripples_play({"day": 1, "steps": [{"do": "stand", "faction": "a", "value": by}], "factions": [  # noqa: E731
        {"id": "a", "standing": 0, "public": True, "ties": [{"to": "b", "feeling": feel}]}, {"id": "b", "standing": 0, "public": True, "ties": []}]})[0]["suggested"].rows
    checks = {
        "U": [draw(t) for t in ("abc", "shop-a1|carts", "shop-a1|0-cloak|2", "shop-a1|0-cloak|6")]
             == [0.5166419988963753, 0.60611666389741, 0.025127826258540154, 0.46767580742016435],
        "tidy": [tidy(x) for x in (105, 1823, 99.4, 99.5, 994, 995, 0, 12500)] == [110, 1800, 99, 100, 990, 1000, 0, 13000],
        "carts": cart_offset(shop) == 2 and [next_cart(shop, d) for d in (1, 2, 6, 10)] == [2, 6, 10, 14],
        "rope": [left_on(shop, rope, sold, d) for d in (1, 2, 3, 6, 10)] == [0, 1, 1, 3, 5],
        "cloak": [left_on(shop, cloak, [{"key": "0-cloak", "day": 1}], d) for d in (1, 2, 3)] == [0, 1, 1],
        "demand": trade(100, 1, 0, 0, 1.05) == 110 and trade(1500, 1.2, 10, 2, 1.185) == 1800,
        "steps": [step_of(n)[0] for n in (-10, -6, -5, -2, -1, 0, 1, 2, 5, 6, 10, None, "x", 14)]
                 == ["Hostile"] * 2 + ["Unfriendly"] * 2 + ["Neutral"] * 3 + ["Friendly"] * 2 + ["Revered"] * 2 + ["Neutral"] * 2 + ["Revered"],
        "ripples": [[r["by"] for r in pulled(*a)] for a in ((2, 4), (2, 3), (2, 1), (1, 4), (-1, -4), (1, -3))] == [[2], [1], [], [1], [1], []],
    }
    return ["grader self-check: the contract's worked numbers for %s do not come out" % k for k, ok in checks.items() if not ok]


def _folder_problems(folder, where):
    """Why a folder of artifacts cannot be graded at all."""
    problems, cm = [], folder["cmanifest"]
    if cm is None:
        problems.append("%s: the command left no %s" % (where, CMANIFEST))
    elif cm.get("contract") != LANE:
        problems.append("%s: the command's manifest does not say contract %s" % (where, LANE))
    for name in FILES:
        f = folder["files"][name]
        if not f["found"]:
            problems.append("%s: no %s" % (where, name))
        elif cm is not None and (not isinstance(cm.get("rows"), dict) or cm["rows"].get(name) != len(f["rows"])):
            problems.append("%s: the manifest's row count for %s is not the %d lines in the file" % (where, name, len(f["rows"])))
    return problems


def _control(word, sub, run, graded, R):
    """(what the broken run showed, why the run is void for it)."""
    req = BREAKS[word]
    if sub is None:
        return "no broken run", ["no run with %s=%s (the break that %s must fail on)" % (BREAK_ENV, word, req)]
    void = _folder_problems(sub, "the %s break" % word)
    if (sub["cmanifest"] or {}).get("break") != word:
        void.append("the %s break: its manifest does not say break %s" % (word, word))
    if void:
        return "not gradable", void[:3]
    spoiled_, unseen, could = 0, [], 0
    for name in FILES:
        if REQ_OF[name] != req:
            if sub["files"][name]["rows"] != run["files"][name]["rows"]:
                void.append("the %s break: %s is not the run's, line for line: the command does not answer one case one way" % (word, name))
            continue
        units, got = graded[name][0], grade_file(name, sub["files"][name]["rows"], R)[0]
        if set(got) != set(units):
            void.append("the %s break did not write the same cases as the run in %s" % (word, name))
            continue
        for k, u in units.items():
            if u["must"] and not u["bad"]:  # right in the run, and the contract says this break spoils it
                could += 1
                if got[k]["bad"]:
                    spoiled_ += 1
                else:
                    unseen.append("%s %s" % (name.split(".")[0], u["id"]))
    if unseen:
        void.append("with %s=%s, %d units of %s it must spoil are still judged right (first: %s): the lane cannot see that break"
                    % (BREAK_ENV, word, len(unseen), req, unseen[0]))
    return "%d of the %d units of %s it must spoil are wrong" % (spoiled_, could, req), void


def evaluate(run, R, rules_problems=()):
    """The verdict on a run, as a pure function of what the run folder held and of the pinned rules data."""
    m = run["manifest"]
    facts = m.get("collect") if isinstance(m.get("collect"), dict) else {}
    counted = m.get("mode") == "counted"
    cm = run["cmanifest"] or {}
    void = list(static_selfcheck()) + list(rules_problems)
    if facts.get("error") or facts.get("exit") not in (None, 0):
        void.append("the collect command failed (%s)" % (facts.get("error") or "exit %s" % facts.get("exit")))
    if counted and (facts.get("stand_in") or facts.get("command") != list(COLLECT) or facts.get("exit") != 0):
        void.append("the artifacts do not come from the contract's command (a stand-in, or another command)")
    if counted and m.get("tree_clean_after") is False:
        void.append("blast radius: the run changed the checkout (is the run folder git-ignored?)")
    void += _folder_problems(run, "the run")
    broken = cm.get("break")
    if counted and (broken is not None or facts.get("break_env")):
        void.append("a counted run was broken on purpose (%s=%s): a broken run is never counted" % (BREAK_ENV, broken or facts.get("break_env")))
    if broken is not None and broken not in BREAKS:
        void.append("the manifest names a break the contract does not have (%r)" % (broken,))

    result = {"lane": LANE, "grader": GRADER_VERSION, "run_id": m.get("run_id") or os.path.basename(os.path.normpath(run["dir"])),
              "bar": BAR, "min_n": sum(MIN_UNITS.values()), "stand_in": False, "void": void, "requirements": empty_table(),
              "headline": None, "null": None, "coverage": {}, "short": [], "controls": {}, "duplicates": 0, "ungraded": 0, "app_errors": 0}
    if R is None or any(not run["files"][n]["found"] for n in FILES):
        return dict(result, verdict="VOID", why="instrument void: %s (n reported as 0)" % "; ".join(void), n=0)

    graded = grade_files(run["files"], R)
    table, cover = requirement_table(graded), coverage_counts(graded)
    every = [u for name in FILES for u in graded[name][0].values()]
    for u in every:
        void += u["selfcheck"]
    controls = {}
    if broken is None:
        for word in BREAKS:
            controls[word], problems = _control(word, run["breaks"].get(word), run, graded, R)
            void += ["control: " + p for p in problems]
    else:
        controls = {"skipped": "the run itself is a broken one (%s)" % broken}

    n_by_file = {name: sum(1 for u in graded[name][0].values() if u["state"] == "graded") for name in FILES}
    n = sum(n_by_file.values())
    right = sum(t["right"] for t in table.values())
    null_right = sum(t["null_right"] for t in table.values())
    ungraded = sum(t["ungraded"] for t in table.values())
    short = ["%s: %d of %d units" % (name, n_by_file[name], MIN_UNITS[name]) for name in FILES if n_by_file[name] < MIN_UNITS[name]]
    thin = ["%s: %d of %d" % (k, cover[k], least) for k, least in COVERAGE.items() if cover[k] < least]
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
        why = "%d of %d requirements hold; not done: %s" % (len(REQUIREMENTS) - len(failing), len(REQUIREMENTS), "; ".join(
            "%s %d of %d units wrong (first: %s)" % (r, table[r]["wrong"], table[r]["units"], table[r]["wrong_ids"][0]) for r in failing))
    elif ungraded:
        word = "MARGINAL"
        why = ("every graded unit is right (%d), but %d units could not be graded under the contract, so the bar is "
               "neither shown met nor missed: %s" % (n, ungraded, "; ".join(i for t in table.values() for i in t["ungraded_ids"])[:600]))
    else:
        word = "PASS"
        why = ("all five requirements hold on every unit: %d of %d distinct units right, the null %d; each of the five break "
               "switches was seen to spoil every unit it must" % (right, n, null_right) if broken is None else
               "every unit is right though the run is a broken one")
    return dict(result, verdict=word, why=why, n=0 if word == "VOID" else n, headline=(100.0 * right / n) if n else None,
                null=(100.0 * null_right / n) if n else None, requirements=table, coverage=cover, short=short + thin, controls=controls,
                duplicates=sum(u["copies"] - 1 for u in every), app_errors=sum(1 for u in every if u["failed"]), ungraded=ungraded, n_by_file=n_by_file)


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
        "2. **Headline:** %s%% of %d distinct units right (the bar is %s%% of every requirement's units; the least n is %d); "
        "the null, the app as it was before 3.9, scores %s%% on the same units. The cases are a fixed list, not a sample: "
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
        "4. **Ceiling:** every unit right is the most this grader can show. It says the fixed cases hold, and nothing "
        "about a case that is not in them.",
        "5. **Exercised:** the break controls: %s. Short: %s. %d repeated lines counted once; %d units not graded; "
        "%d units the app threw on or gave nothing for (each a wrong unit)."
        % ("; ".join("%s: %s" % kv for kv in sorted(result["controls"].items())) or "not reached",
           "; ".join(result["short"]) or "none", result["duplicates"], result["ungraded"], result["app_errors"]),
        "6. **Evidence:** run `%s`; series `foundry-gym/series/%s.json`; prereg `foundry-gym/prereg/%s.json`; the "
        "grader's questions `foundry-gym/contracts/%s-grader-notes.md`." % (run_dir, LANE, LANE, LANE),
        "7. **What this lane cannot see:** the screens (no browser is opened), and so whether every place that shows a "
        "standing uses the words: only the Story, two charts and the web of ties are sampled; that a screen saves what "
        "these functions answer; what a player is sent inside a field (only the fields' names, the regard and the shelf's keys are seen); which goods "
        "a new shop has; whether a purchase in the Story really happened; two devices at once; that another campaign's sales make nothing dearer; whether the prices, the "
        "cart days and the marks make a good game; that the command calls the shipped modules and holds no copy of a "
        "rule (the lane never opens the builder's code).",
        "8. **Rollback:** this lane deploys nothing.",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------- selftest
# This lane's own cases: inputs only, wide enough for every coverage line. The answers are this lane's truth.

def _fx_shelf():
    out = []

    def row(n, name, kind="gear", rarity=None, qty=3):
        return {"key": "%d-%s" % (n, slug(name)), "name": name, "kind": kind, "rarity": rarity, "qty": qty, "priceCp": 100 + n}

    def add(size, stock, sales, looks):
        n = len(out)
        out.append({"id": "S%d" % n, "shop": {"id": "shop-%d" % n, "size": size, "campaignId": "c1", "stock": stock},
                    "sales": [{"key": stock[i]["key"], "day": d, "old": o} for i, d, o in sales], "looks": [{"day": d} for d in looks]})

    odd = [None, 2.5, -3, "soon"]
    for i, size in enumerate(list(SIZES) * 8):
        rows = [row(0, "Hemp Rope", qty=4), row(1, "Iron Pot", qty=2)]
        looks = [1, 3, 12, 40, 5] if i % 2 else [2, 9, 30]
        sales = [(0, 1, i % 4 == 0), (0, 1, False), (0, 1, False), (0, 20, False), (1, 2, False)]
        if i % 3 == 0:
            looks = looks + [None]
        if i % 5 == 0:
            sales += [(1, 1, False)] * 3
        if i < 4:
            sales = [(0, 1, True), (1, 2, False), (1, odd[i], False)]
        add(size, rows, sales, looks)
    for i, rarity in enumerate(("Uncommon", " rare ", "Very Rare") * 7):
        add(("city", "town")[i % 2], [row(0, "Odd Lamp", "magic", rarity, 1 + i % 2)], [(0, 1, False)] * (1 + i % 2), [1, 60 + i, 200])
    for rarity in ("Legendary", "Artifact", None, "Legendary"):
        add("city", [row(0, "Old Crown", "magic", rarity, 1), row(1, "Tin Cup", "magic", "Common", 2)], [(0, 1, False), (1, 1, False)], [1, 5001, 6000])
    return out


def _fx_price():
    out = []
    lines = [("Dagger", "dagger", "weapon"), ("Arrow", "arrow", "gear"), ("Potion of Climbing", "potion-of-climbing", "magic"),
             ("Spell Scroll (Level 3)", "spell-scroll-level-3", "magic"), ("Ammunition", "ammunition-1-2-or-3", "magic"),
             ("  ROPE ", "coil", "gear"), ("Moon Jam", "moon-jam", "gear"), ("Chain Mail", "chain-mail", "armor")]
    has_all = ["factionId", "haggle", "standing"]
    hass = [has_all[:2], has_all[1:], [has_all[0], has_all[2]], []] * 5 + [has_all] * 4 + [has_all + ["priced"], ["priced"], ["haggle", "priced"]]
    used = [("Dust of Dryness", "k3f9x2qz-dust-of-dryness"), ("Bead of Force", "8-bead-of-force"), (" sovereign glue ", "8-old-jar"),
            ("Feather Token", "8-feather-token-anchor")]
    for i, has in enumerate(hass):
        stock = [{"key": "%s%d-%s" % ("a" if j == 7 else "", j, tail), "name": name, "kind": kind, "priceCp": 7 + i + j, "costCp": 5, "qty": 1 + j,
                  "reserve": j == 2} for j, (name, tail, kind) in enumerate(lines)]
        if i < 20 and i % 4 == 1:
            stock.append({"key": used[i // 4 % 4][1], "name": used[i // 4 % 4][0], "kind": "magic", "priceCp": 9, "costCp": 5, "qty": 1, "reserve": False})
        if i < 15 and i % 4 == 2:
            tail = ("elemental-gem", "manual-of-golems", "candle-of-invocation", ("bag-of-beans", "deck-of-illusions", "necklace-of-fireballs"))[i // 4]
            stock += [{"key": "9-" + t, "name": "Thing", "kind": "magic", "priceCp": 9, "costCp": 5, "qty": 1, "reserve": False} for t in ([tail] if isinstance(tail, str) else tail)]
        out.append({"id": "P%d" % i, "shop": {"type": list(MARKUP)[(i // 4 + i) % 4], "size": "town", "has": list(has), "stock": stock}})
    return out


def _fx_demand():
    out = []

    def add(bought, price=1230, day=30, region="r1", mod=1.0, standing=0, attitude=0, campaign=True):
        n = len(out)
        out.append({"id": "D%d" % n, "campaign": {"day": day, "region": region, "regionMod": mod} if campaign else None,
                    "shop": {"id": "shop-%d" % n, "size": "town", "standing": standing}, "row": {"key": "0-iron-pot", "name": "Iron Pot", "priceCp": price},
                    "bought": [dict({"name": "Iron Pot", "shop": "shop-%d" % n, "region": region, "day": day, "old": False}, **b) for b in bought], "attitude": attitude})

    for i in range(24):
        add([{"day": 30 - (i + j) % 9} for j in range(1 + i % 12)] + [{}], price=900 + 137 * i, mod=(1.2, 0.5, 2, 1)[i % 4], standing=(-5, 0, 3, 8)[i % 4], attitude=(0, 10, -15, 20)[(i // 2) % 4])
    for i in range(4):
        add([{}] * (11 + i), price=5000 + i)
        for b in ({"day": 20 - i}, {"region": "r2"}, {"name": "Iron Pan"}, {"old": True}, {"day": 31 + i}):
            add([b] * (1 + i))
        add([{"shop": "shop-else", "name": "IRON  pot"}] * (1 + i))
    for i in range(3):
        add([{}] * i, region=None, mod=None)
    for day in (29.5, "29", "soon", None, True):  # no whole number: adds nothing (Q1)
        add([{"day": day}])
        add([{"day": day}, {"day": 27}])
    add([{"day": -5}, {"day": -8}], day=2)
    add([{"day": 2.5, "region": None}, {"day": 7, "region": None}, {"day": "soon"}], campaign=False)
    add([], campaign=False)
    add([{"day": None, "region": None}], campaign=False, attitude=5)
    add([{"name": "炎の剣"}, {"name": "氷の剣"}])  # two things in another script (Amendment 3): one good by the rule from before
    out[-1]["row"]["name"] = "炎の剣"
    add([{"name": " ÉPÉE du Roi "}, {"name": "Épée du roi", "day": 28}])
    out[-1]["row"]["name"] = "épée du roi"
    return out


def _fx_trip():
    out = []
    for i in range(28):
        row = {"key": "0-iron-pot", "name": "Iron Pot", "priceCp": (3, 7, 250, 1499)[i % 4] + i}
        out.append({"id": "T%d" % i, "shop": {"id": "shop-%d" % i, "size": "city", "standing": (8, 0, -3)[i % 3], "stock": [dict(row, qty=12)]},
                    "attitude": (20, 0)[(i // 3) % 2] if i % 3 == 0 else (0, 11)[i % 2], "row": row, "n": 1 + (i * 5) % 12,
                    "buy_at": {"day": 4, "region": "r1", "regionMod": (0.5, 1, 1.3)[(i // 2) % 3]},
                    "sell_at": {"day": 4 + i % 3, "region": "r2", "regionMod": (2, 0.75)[i % 2]}})
    for i in range(3):
        row = {"key": "0-iron-pot", "name": "Iron Pot", "priceCp": 5 + i}
        out.append({"id": "TR%d" % i, "shop": {"id": "shop-r%d" % i, "size": "city", "standing": 8, "stock": [dict(row, qty=12)]}, "attitude": 20,
                    "row": row, "n": 7, "buy_at": {"day": 4, "region": "r1", "regionMod": 0.5}, "sell_at": {"day": 9, "region": "r2", "regionMod": 2}})
    return out


def _fx_regard():
    out = []
    buy = lambda paid, hero="h1", old=False: {"do": "buy", "paid": paid, "old": old, "hero": hero}  # noqa: E731

    def add(size, standing, *steps, made="3.9"):
        n = len(out)
        out.append({"id": "R%d" % n, "shop": {"id": "shop-%d" % n, "size": size, "made": made, "standing": standing,
                                              "stock": [{"key": "0-rope", "reserve": False}, {"key": "1-crown", "reserve": True}]}, "steps": list(steps)})

    for i, size in enumerate(SIZES):
        mark = SIZES[size][2]
        add(size, 0, {"do": "look"}, buy(mark - 1), buy(1), {"do": "elsewhere", "paid": mark}, made="3.8")
        add(size, -4, buy(mark // 2, "h1"), buy(mark - mark // 2, "h2"))
        add(size, 3, buy(3 * mark), {"do": "set", "value": 1}, buy(5))
        add(size, 1, buy(mark), {"do": "custom", "on": False}, buy(mark), {"do": "custom", "on": True}, buy(mark, "h3"), made="3.8")
        add(size, 0, buy(mark), {"do": "follow", "faction": {"standing": 14.2}}, {"do": "look"}, *([{"do": "follow", "faction": None}, buy(mark)] if i % 2 else []))
        add(size, -7 - i % 3, buy(mark))
        add(size, 6 + i, buy(4 * mark))
        add(size, 0, buy(mark, old=True), buy(mark - 1))
        add(size, -1, buy(3 * mark + 9), {"do": "set", "value": -5}, {"do": "look"})
        add(size, 2, buy(mark), {"do": "custom", "on": False}, {"do": "look"})
    add("town", 4, {"do": "follow", "faction": {"standing": "7"}})
    return out


def _fx_haggle():
    out = []

    def add(way="persuasion", faces=(12, 3), mod=3, day=5, past=(), standing=0, haggle=None):
        n = len(out)
        out.append({"id": "H%d" % n, "shop": {"id": "shop-%d" % n, "standing": standing, "haggle": haggle}, "day": day,
                    "past": [dict({"hero": "h1", "way": "persuasion", "success": True, "attitude": 5, "day": day}, **p) for p in past],
                    "ask": {"hero": "h1", "way": way, "mod": mod, "faces": list(faces)}})

    lost = lambda way, **kw: dict({"way": way, "success": False, "attitude": -5}, **kw)  # noqa: E731
    for way in WAYS:
        for i in range(6):
            add(way, faces=(12 + i, 2))
            add(way, faces=(1 + i, 20), past=[lost("persuasion", hero="h2")])
        add(way, faces=(9, 1), haggle={"dc": 12})
        add(way, faces=(16, 1), haggle={"dc": 20, "on": True})
        add(way, faces=(16, 1), haggle={"dc": 44, "tries": 0, "most": 70})
        add(way, faces=(10, 1), haggle={"dc": 1})
        for faces in ((2, 17), (17, 2)):
            add(way, faces=faces, standing=(3, 8)[faces[0] > 5])
        add(way, past=[lost(way, day=4)])
        add(way, past=[lost(way, day=4, attitude=-15)], faces=(3, 3))
        add(way, day=None, past=[{"day": None, "way": None}])
        wrong = next(w for w in WAYS if w != way)
        add(wrong, past=[lost(wrong)])
        add(wrong, past=[lost("persuasion"), lost("intimidation"), {"way": "persuasion"}])
        add(way, haggle={"tries": 9}, past=[lost(w) for w in WAYS])
        add(way, haggle={"on": False}, past=[{}])
        add(way, standing=(-2, -6, -5)[WAYS.index(way)])
        add(way, past=[{"attitude": 25}])
        add(way, past=[lost("deception")])
        add(("Persuasion", "charm", "")[WAYS.index(way)])
    for way in WAYS[:2]:
        add(way, haggle={"tries": 5, "most": 30}, past=[lost(None), lost("intimidation")])
    return out


def _fx_ripples():
    out = []

    def add(ties, *steps, standings=(0, 0, 0)):
        ids = ("ash", "birch", "cedar")
        out.append({"id": "W%d" % len(out), "day": 12, "factions": [
            {"id": f, "name": "The %s Hand" % f.capitalize(), "standing": standings[i], "public": i != 2,
             "ties": [{"to": to, "words": "knows", "way": "out", "feeling": feel} for a, to, feel in ties if a == f]} for i, f in enumerate(ids)], "steps": list(steps)})

    stand = lambda f, v: {"do": "stand", "faction": f, "value": v}  # noqa: E731
    ans = lambda a, b, by, yes=True: {"do": "answer", "from": a, "to": b, "by": by, "yes": yes}  # noqa: E731
    for i in range(6):
        add([("ash", "birch", 2), ("birch", "cedar", 2)], stand("ash", 4 + i), ans("ash", "birch", (4 + i) // 2), stand("birch", -5))
        add([("birch", "ash", -2)], stand("ash", 5 + i % 5), ans("ash", "birch", -((5 + i % 5) // 2)), standings=(0, i, 0))
        add([("ash", "birch", 1), ("birch", "ash", 1 + i)], stand("ash", -6), ans("ash", "birch", 0, False), standings=(i - 2, 0, 0))
        add([("ash", "cedar", 1 + i % 2)], stand("ash", 1), stand("ash", 2 - i % 2), stand("ash", 3 - i % 2), stand("ash", 4), standings=(0, 0, i))
        add([("ash", "birch", 2)], stand("ash", 6), stand("ash", 0), ans("ash", "birch", 3), standings=(0, 9 - i % 2, i))
        add([("ash", "birch", 4), ("cedar", "birch", -1)], {"do": "both", "sets": [{"faction": "ash", "value": 8}, {"faction": "cedar", "value": -8}]},
            ans("ash", "birch", 1 + 90 * (i % 2)), {"do": "cut", "faction": "ash", "to": "birch"} if i % 2 else {"do": "remove", "faction": "cedar"},
            standings=(0, 9, i % 3))
    add([("ash", "birch", 2)], stand("ash", 8), ans("ash", "birch", 1), stand("birch", 0), standings=(0, 10, 0))
    add([("ash", "birch", 1)], stand("ash", 14), stand("ash", -30.5), stand("ash", 2.5))
    add([("ash", "birch", -1)], stand("ash", -11), stand("dove", 9), ans("dove", "birch", 2))
    add([("ash", "birch", 2)], {"do": "both", "sets": [{"faction": "ash", "value": 9}, {"faction": "dove", "value": 5}, {"faction": "ash", "value": 4}]})
    return out


def _fx_steps():
    return [{"id": "V%d" % i, "value": v} for i, v in enumerate(list(range(-10, 11)) + [14, -30, 2.5, -1.5, None, "warm", 0.4, "3", True])]


def _cases():
    return {"shelf_days.jsonl": _fx_shelf(), "price_again.jsonl": _fx_price(), "demand.jsonl": _fx_demand(), "round_trip.jsonl": _fx_trip(),
            "regard.jsonl": _fx_regard(), "haggle.jsonl": _fx_haggle(), "ripples.jsonl": _fx_ripples(), "steps.jsonl": _fx_steps()}


def _answered(name, row, R, how=None):
    """A case answered: by the truth, or by how(case, want)."""
    kind = KINDS[name]
    case = kind["case"](row)
    want = kind["truth"](case, R)
    return dict(line_of(name, case, how(case, want) if how else want), id=row["id"])


def _broken_answer(name):
    """The answers the contract says a break switch leaves in this file."""
    def shelf(case, want):
        return dict(want, looks=[want["looks"][0]] * len(want["looks"]))

    def price(case, want):
        return dict(want, after=[_pick(r, ROW_FIELDS) for r in case["shop"]["stock"]]) if want["offered"] else want

    def demand(case, want):
        plain = price_of(case["row"]["priceCp"], case["campaign"] and case["campaign"]["regionMod"], 0, case["shop"]["standing"], 1.0)
        return dict(want, answer=dict(want["answer"], demand=1, attitude=0, priceCp=plain))

    def trip(case, want):
        flat = trip_answer(case, demand_moves=False)
        return dict(flat, cost=[2 * p for p in flat["paid"]])

    def haggle(case, want):
        return dict(haggle_answer(case, past=[], way="persuasion"), log=want["log"])

    def steps(case, want):
        v = case["value"]
        turned = steps_truth({"value": -v if is_num(v) else v}, None)
        return dict(turned, **({"tie": None} if "tie" in want and "tie" not in turned else {}))

    return {"shelf_days.jsonl": shelf, "price_again.jsonl": price, "demand.jsonl": demand, "round_trip.jsonl": trip, "regard.jsonl": regard_null,
            "haggle.jsonl": haggle, "ripples.jsonl": ripples_null, "steps.jsonl": steps}[name]


def _breaks(files, R):
    """The five broken runs of a run: the files of the requirement spoiled, the others as they are."""
    out = {}
    for word, req in BREAKS.items():
        out[word] = dict(files)
        for name in FILES:
            if REQ_OF[name] == req:
                rows = []
                for row in files[name]:
                    try:
                        rows.append(_answered(name, row, R, _broken_answer(name)))
                    except (Ungradable, BadInput, *SLIPS):
                        rows.append(row)
                out[word][name] = rows
    return out


def _folder(files, broken=None, rows=None):
    return {"files": {name: {"found": True, "rows": files[name]} for name in FILES},
            "cmanifest": {"contract": LANE, "version": "3.9.0", "break": broken, "rows": rows or {name: len(files[name]) for name in FILES}}}


def _run(files, breaks, mode="dev", broken=None, clean=True, stand_in=False, exit_code=0, rows=None, break_env=None):
    run = _folder(files, broken, rows)
    run.update(dir="selftest", breaks={w: (_folder(f, w) if f is not None else None) for w, f in breaks.items()},
               manifest={"run_id": "selftest", "mode": mode, "tree_clean_after": clean,
                         "collect": {"stand_in": stand_in, "command": list(COLLECT), "exit": exit_code, "break_env": break_env}})
    return run


def _by_hand(R):
    """The answers of Amendments 1 to 3 on small cases worked out by hand from its text, not by this file's rules: (what, what the
    rules give, what the text gives)."""
    shop = {"id": "shop-a1", "size": "town"}  # carts on days 2, 6, 10
    rope = {"key": "0-rope", "kind": "gear", "rarity": None, "qty": 6}
    sold = [{"key": "0-rope", "day": d} for d in (1, None, 2.5, "3", True, -3)]
    pot = {"name": "Iron Pot", "shop": "s", "region": "r", "old": False}
    asked = lambda day, *days: steps_bought({"campaign": {"day": day, "region": "r"}, "row": pot, "bought": [dict(pot, day=d) for d in days]})  # noqa: E731
    pair = [{"id": "a", "standing": 1, "public": True, "ties": [{"to": "b", "feeling": 2}]}, {"id": "b", "standing": 0, "public": True, "ties": []}]

    def told(*sets, do="both"):
        step = {"do": do, "sets": [{"faction": f, "value": v} for f, v in sets]} if do == "both" else {"do": do, "faction": sets[0][0], "value": sets[0][1]}
        got = ripples_play({"day": 1, "factions": pair, "steps": [step]})[0]
        return got["standings"].value, [(r["moved"], r["by"]) for r in got["suggested"].rows]

    def custom(*steps, size="town", standing=0):
        case = {"shop": {"id": "s", "size": size, "standing": standing, "stock": [{"key": "0-a", "reserve": False}, {"key": "1-b", "reserve": True}]}, "steps": list(steps)}
        want = regard_answer(case)
        return [want["player"][k] for k in ("standing", "step", "regard", "keys")] + [want["player"]["custom"] is ABSENT, want["record_fields"].ok]

    buy = {"do": "buy", "paid": 50000, "old": False, "hero": "h"}
    lost = [{"hero": "h", "way": w, "success": False, "attitude": -5, "day": 1} for w in WAYS]
    refused = lambda past, **h: door({"shop": {"standing": 0, "haggle": h}, "ask": {"hero": "h"}, "day": 1}, past)["why"]  # noqa: E731

    def priced(*ids, type="general"):
        """What the tap asks for each, in gold. The names say nothing, so the ids alone find them."""
        rows = [{"key": "x%d-%s" % (n, i), "name": "?", "kind": "magic", "priceCp": 1, "costCp": 1, "qty": 1, "reserve": False} for n, i in enumerate(ids)]
        try:
            return [r["priceCp"] / 100 for r in price_truth({"shop": {"type": type, "size": "town", "has": [], "stock": rows}}, R)["after"]]
        except Ungradable:
            return "not graded"

    def named(*names, by=good_of):
        """Bought today, one of each; the first is asked for."""
        return steps_bought({"campaign": {"day": 3, "region": "r"}, "row": {"name": names[0]}, "bought": [dict(pot, name=n, day=3) for n in names]}, by)

    def clear(name):
        try:
            clear_name(name)
        except Ungradable:
            return False
        return True
    return [
        ("Q0: all three ways lost is `caught`, with tries left and with none", [refused(lost), refused(lost, tries=9)], ["caught"] * 2),
        ("Q1: five sales, of days 1, null, 2.5, text, true and -3: two count on a dated look, all with no day", [left_on(shop, rope, sold, d) for d in (1, 2, None)], [4, 6, 0]),
        ("Q1: purchases of the day, half a day, text, null, true and 8 days before day 3", asked(3, 3, 2.5, "3", None, True, -5), 12),
        ("Q2: 14 is 10, -30 is -10, 2.5 is 3", [told(("a", v), do="stand") for v in (14, -30, 2.5)],
         [({"a": 10, "b": 0}, [(9, 4)]), ({"a": -10, "b": 0}, [(-11, -5)]), ({"a": 3, "b": 0}, [(2, 1)])]),
        ("Q2: 9 and then 5 in one save is 5, once; a faction that is not there is nothing", told(("a", 9), ("z", 4), ("a", 5)), ({"a": 5, "b": 0}, [(4, 2)])),
        ("Q2: a stand of a faction that is not there", told(("z", 9), do="stand"), ({"a": 1, "b": 0}, [])),
        ("Q3: text and true or false are no standing", [steps_truth({"value": v}, R)["words"] for v in ("3", "-7", True, False)], ["Neutral (0)"] * 4),
        ("Q3: a faction whose standing is text", custom({"do": "follow", "faction": {"standing": "7"}}, standing=4)[:3], [0, "Neutral", 0]),
        ("Q4: a raise, as a player is sent it", custom(buy), [2, "Friendly", 2, ["0-a"], True, ["id", "size", "standing", "stock"]]),
        ("Q4: switched off, as a player is sent it", custom(buy, {"do": "custom", "on": False}), [0, "Neutral", 0, ["0-a"], True, ["custom", "id", "size", "standing", "stock"]]),
        ("Q4: following, as a player is sent it", custom({"do": "follow", "faction": {"standing": 7}}), [7, "Revered", 7, ["0-a", "1-b"], True, ["factionId", "id", "size", "standing", "stock"]]),
        ("S4: the uncommon of the thirteen are 200 GP", priced("dust-of-disappearance", "dust-of-dryness", "dust-of-sneezing-and-choking",
                                                               "feather-token-anchor", "feather-token-fan", "feather-token-tree"), [200] * 6),
        ("S4: the rare 2,000, the legendary 100,000, the common 50", priced("bead-of-force", "feather-token-bird", "feather-token-swan-boat", "feather-token-whip",
                                                                            "sovereign-glue", "universal-solvent", "bead-of-nourishment"), [2000] * 4 + [100000] * 2 + [50]),
        ("S4: a bead of force at a dealer in magic is 2,300 GP", priced("bead-of-force", type="arcane"), [2300]),
        ("S4: scrolls are not halved; a potion and ammunition are, as before", priced("spell-scroll-level-3", "spell-scroll-cantrip", "potion-of-climbing", "ammunition-2"), [300, 30, 50, 2000]),
        ("S4: a thing that is not used up is whole", priced("bag-of-holding", "gem-of-brightness", "ring-of-three-wishes"), [400, 400, 200000]),
        ("S6: the three that join are half: a gem 200, the manual and the candle 20,000", priced("elemental-gem", "manual-of-golems", "candle-of-invocation"), [200, 20000, 20000]),
        ("S6: the three of many uses are whole", priced("necklace-of-fireballs", "bag-of-beans", "deck-of-illusions"), [4000, 4000, 400]),
        ("S7: the pigments, on neither list, are not graded", priced("marvelous-pigments"), "not graded"),
        ("R188: a name with a letter of another script is kept, cut and made small", [good_of(n) for n in ("  Épée du Roi +1 ", "炎の剣", "МЕЧ-2", "Ænd's  Bow")],
         ["épée du roi +1", "炎の剣", "меч-2", "ænd's  bow"]),
        ("R188: every other name keeps the rule it had", [good_of(n) for n in ("  Iron  POT ", "Smith\u2019s Tools", "+1 Dagger \u2605", "\u2694\ufe0f", "10\u20442 Rope")],
         ["iron-pot", "smith-s-tools", "1-dagger", "", "10-2-rope"]),
        ("R188: two swords in another script are two things, and were one", [named("炎の剣", "氷の剣", "炎の剣 "), named("炎の剣", "氷の剣", "炎の剣 ", by=slug)], [20, 30]),
        ("N1: a name whose letters are in doubt is not graded", [clear(n) for n in ("e\u0301pe\u0301e", "Ring \u2163", "\u24b6 Bow", "\u212anife", "\ufeffÉpée", "Épée", "\u2694\ufe0f Bow", "Bow \u2605")],
         [False] * 5 + [True] * 3),
    ]


def selftest():
    """Every verdict word this lane can say, each control, each veto and each aimed check, reached by a planted run."""
    R, problems = load_rules()
    if problems:
        for p in problems:
            print("  FAIL %s selftest: %s" % (LANE, p))
        return 1
    good = {name: [_answered(name, row, R) for row in rows] for name, rows in _cases().items()}
    breaks = _breaks(good, R)
    bad, count = 0, 0

    def case(want, run, what, reqs=None, rules=R, rules_problems=(), says=None):
        nonlocal bad, count
        got = evaluate(run, rules, rules_problems)
        failing = [r for r in REQUIREMENTS if got["requirements"][r]["wrong"]]
        ok = (got["verdict"] == want and (want != "VOID" or got["n"] == 0) and (reqs is None or failing == sorted(reqs))
              and (says is None or says in got["why"]))
        bad += not ok
        count += 1
        print("  %s %s selftest: want %-9s got %-9s %s" % ("ok  " if ok else "FAIL", LANE, want, got["verdict"], what))
        if not ok:
            print("       why: %s | failing: %s" % (got["why"][:900], failing))
        return got

    def swap(name, fn):
        return dict(good, **{name: fn(copy.deepcopy(good[name]))})

    def planted(want, files, what, reqs=None, says=None, **kw):
        return case(want, _run(files, _breaks(files, R), **kw), what, reqs, says=says)

    passed = case("PASS", _run(good, breaks, mode="counted"), "the honest run, with five breaks that spoil every unit they must", reqs=[])
    for word, req in BREAKS.items():
        case("FAIL", _run(breaks[word], {}, broken=word), "four of five: the %s break as the run itself" % word, reqs=[req])
    null = {name: [_answered(name, row, R, KINDS[name]["null"]) for row in good[name]] for name in FILES}
    got = case("FAIL", _run(null, _breaks(null, R)), "the null as a candidate: the app as it was", reqs=list(REQUIREMENTS))
    if passed["headline"] != 100.0 or got["headline"] != passed["null"] or passed["null"] >= 50.0:
        bad += 1
        print("  FAIL %s selftest: the null scores %s on the honest run and %s as a candidate" % (LANE, passed["null"], got["headline"]))

    gone_twice = copy.deepcopy(good["ripples.jsonl"][0])
    gone_twice["steps"].append({"do": "remove", "faction": "dove", "standings": {}, "suggested": [], "done": None, "event": None})
    planted("MARGINAL", swap("ripples.jsonl", lambda rows: rows + [gone_twice]), "every graded unit right, and one the contract does not let the lane grade", reqs=[], says="Q8")
    gem = copy.deepcopy(good["price_again.jsonl"][0])
    gem["shop"]["stock"].append(dict(gem["shop"]["stock"][0], key="9-marvelous-pigments", name="Marvelous Pigments", kind="magic"))
    planted("MARGINAL", swap("price_again.jsonl", lambda rows: rows + [gem]), "a thing that is used up and is on neither list of the contract", reqs=[], says="S7")
    mark = copy.deepcopy(good["demand.jsonl"][0])
    mark["row"]["name"] = "E\u0301pe\u0301e"
    planted("MARGINAL", swap("demand.jsonl", lambda rows: rows + [mark]), "a name whose letters are in doubt", reqs=[], says="N1")
    theirs = copy.deepcopy(good["demand.jsonl"][0])
    theirs["bought"][0]["campaignId"] = "c2"
    planted("FAIL", swap("demand.jsonl", lambda rows: rows + [theirs]), "a case with another campaign's sale, which no line has", reqs=["MKT-02"])
    badkey = copy.deepcopy(good["price_again.jsonl"][0])
    badkey["shop"]["stock"][0]["key"] = badkey["after"][0]["key"] = "ninechars-dagger"
    planted("FAIL", swap("price_again.jsonl", lambda rows: rows + [badkey]), "a key of nine characters before the dash", reqs=["MKT-01"])
    planted("FAIL", swap("ripples.jsonl", lambda rows: rows + [dict(gone_twice, app_error="planted")]), "app_error on a line the lane could not grade otherwise", reqs=["MKT-04"])
    planted("FAIL", swap("haggle.jsonl", lambda rows: [dict(r, app_error="planted") if i == 0 else r for i, r in enumerate(rows)]),
            "app_error on a line whose answers read right", reqs=["MKT-03"])
    for name in FILES:
        gone = [dict(KINDS[name]["case"](r), id=r["id"], app_error="planted: threw") for r in good[name]]
        planted("FAIL", dict(good, **{name: gone}), "the app throws on every line of %s: wrong units, not too few" % name, reqs=[REQ_OF[name]])
    planted("FAIL", swap("steps.jsonl", lambda rows: rows + [dict(r, expected=r["words"], words="so-so") for r in rows[:1]]),
            "a second copy of a line is wrong, with an `expected` beside it", reqs=["MKT-05"])

    planted("STARVED", swap("haggle.jsonl", lambda rows: rows[:40]), "the command wrote 40 haggle lines against a least of 60")
    padded = planted("MEASURING", swap("round_trip.jsonl", lambda rows: rows[:5] * 6), "padding: 30 round trips are 5 units")
    if padded["n_by_file"]["round_trip.jsonl"] != 5 or padded["duplicates"] != 25:
        bad += 1
        print("  FAIL %s selftest: padding was counted" % LANE)
    planted("MEASURING", swap("regard.jsonl", lambda rows: [r for r in rows if r["shop"]["standing"] > -6]), "coverage: no Hostile shop",
            says="Hostile with the mark spent: 0 of 3")
    planted("MEASURING", swap("steps.jsonl", lambda rows: [r for r in rows if r["value"] != 7]), "coverage: one whole number has no line")
    thirteen = lambda r, *but: any(k["key"].endswith(tuple(THIRTEEN | {"old-jar"})) and not k["key"].endswith(but) for k in r["shop"]["stock"])  # noqa: E731
    for name, line, drop in (("price_again.jsonl", "price_again: one of the thirteen things that are used up: 0 of 3", thirteen),
                             ("price_again.jsonl", "price_again: rarities of the thirteen (kinds): 1 of 2", lambda r: thirteen(r, "dryness", "anchor")),
                             ("price_again.jsonl", "price_again: the three that join the thirteen (kinds): 2 of 3", lambda r: "manual-of-golems" in json.dumps(r["shop"])),
                             ("price_again.jsonl", "price_again: a thing of many uses that stays whole: 0 of 1", lambda r: "bag-of-beans" in json.dumps(r["shop"])),
                             ("demand.jsonl", "demand: two things named in another script, and one of them counts: 0 of 1", lambda r: r["row"]["name"] == "炎の剣"),
                             ("steps.jsonl", "steps: a text that reads as a number: 0 of 1", lambda r: r["value"] == "3"),
                             ("demand.jsonl", "demand: a purchase whose day is no whole number: 0 of 2", lambda r: r["campaign"] and any(not is_int(b["day"]) for b in r["bought"])),
                             ("ripples.jsonl", "ripples: a value past 10 or below -10: 0 of 2", lambda r: any(abs(s.get("value", 0)) > 10 for s in r["steps"])),
                             ("ripples.jsonl", "ripples: one faction set twice in one save: 0 of 1", lambda r: any(len(s.get("sets", [])) > 2 for s in r["steps"])),
                             ("ripples.jsonl", "ripples: a change to a faction that is not there: 0 of 1", lambda r: "dove" in json.dumps(r["steps"])),
                             ("shelf_days.jsonl", "shelf_days: a sale left out that would have shown (kinds): 2 of 3", lambda r: any(s["day"] == 2.5 for s in r["sales"]))):
        planted("MEASURING", swap(name, lambda rows: [r for r in rows if not drop(r)]), "coverage: " + line, says=line)
    planted("MEASURING", swap("ripples.jsonl", lambda rows: [r for r in rows if r["steps"][0]["do"] != "both"] + [
        dict(r, id=r["id"] + "x", day=r["day"]) for r in rows if r["steps"][0]["do"] != "both"][:6]), "coverage: nothing set together, and copies that add no unit")

    case("VOID", _run(good, dict(breaks, restock=good)), "control: a break that spoils nothing", says="cannot see that break")
    half = dict(breaks["demand"], **{"regard.jsonl": good["regard.jsonl"]})
    case("VOID", _run(good, dict(breaks, demand=half)), "control: the demand break is not seen in regard.jsonl", says="cannot see that break")
    case("VOID", _run(good, dict(breaks, ripples=None)), "control: no broken run for ripples")
    fewer = dict(breaks["steps"], **{"steps.jsonl": breaks["steps"]["steps.jsonl"][:-1]})
    case("VOID", _run(good, dict(breaks, steps=fewer)), "control: a break that wrote other cases than the run", says="same cases")
    drift = dict(breaks["steps"], **{"haggle.jsonl": breaks["haggle"]["haggle.jsonl"]})
    case("VOID", _run(good, dict(breaks, steps=drift)), "control: a file the break does not touch is not the run's", says="line for line")
    case("VOID", _run(good, breaks, mode="counted", broken="demand"), "a counted run that is a broken one")
    case("VOID", _run(good, breaks, mode="counted", break_env="steps"), "a counted run with G2_BREAK set")
    case("VOID", _run(good, breaks, mode="counted", stand_in=True), "a counted run on a stand-in")
    case("VOID", _run(good, breaks, mode="counted", clean=False), "the run changed the checkout")
    case("VOID", _run(good, breaks, exit_code=1), "the collect command failed")
    missing = _run(good, breaks)
    missing["files"]["demand.jsonl"] = {"found": False, "rows": []}
    case("VOID", missing, "no demand.jsonl")
    nomanifest = _run(good, breaks)
    nomanifest["cmanifest"] = None
    case("VOID", nomanifest, "the command left no g2-manifest.json")
    case("VOID", _run(good, breaks, rows=dict.fromkeys(FILES, 1)), "the manifest's row counts are not the files'")
    case("VOID", _run(good, breaks), "the rules data is not the pinned text", rules=None, rules_problems=["rules data: changed"])
    g, real = globals(), judged
    g["judged"] = lambda *a: []
    try:
        case("VOID", _run(good, breaks), "self-check: a judge that cannot say wrong", says="judged right")
    finally:
        g["judged"] = real
    g["judged"] = lambda *a: ["no"]
    try:
        case("VOID", _run(good, breaks), "self-check: a judge that cannot say right", says="honest answer was judged wrong")
    finally:
        g["judged"] = real

    # The aimed checks: the app with one known fault, on one line or on all; only its requirement may fail.
    def one(name, pred, change, what):
        at = next((i for i, r in enumerate(good[name]) if pred(r)), None)
        if at is None:
            nonlocal bad
            bad += 1
            print("  FAIL %s selftest: no planted line for: %s" % (LANE, what))
            return

        def fn(rows):
            rows[at] = change(rows[at]) or rows[at]
            return rows
        case("FAIL", _run(swap(name, fn), {}, broken=next(w for w, r in BREAKS.items() if r == REQ_OF[name])), "aimed: " + what, reqs=[REQ_OF[name]])

    def ruled(name, how, what):
        rows = [_answered(name, r, R, how) for r in good[name]]
        case("FAIL", _run(dict(good, **{name: rows}), {}, broken=next(w for w, r in BREAKS.items() if r == REQ_OF[name])), "aimed: " + what, reqs=[REQ_OF[name]])

    def put(*path):
        value = path[-1]

        def fn(r):
            at = r
            for p in path[:-2]:
                at = at[p]
            at[path[-2]] = value(at[path[-2]]) if callable(value) else value
        return fn

    yes = lambda r: True  # noqa: E731
    one("shelf_days.jsonl", yes, put("record_same", False), "the shop's record is written to fill the shelf")
    one("shelf_days.jsonl", lambda r: r["looks"][-1]["day"] is None, put("looks", -1, "next", 3), "a cart is named where no day is counted")
    one("shelf_days.jsonl", lambda r: any(s["old"] for s in r["sales"]), put("log", 0, "payload", "good", "hemp-rope"), "a line said to be from 3.8 has a 3.9 field")
    one("shelf_days.jsonl", yes, put("log", 0, "payload", "stockKey", "9-other"), "the record names another row than the case")

    def no_chance(case_, want):
        shop = dict(case_["shop"], stock=[dict(r, rarity="common") for r in case_["shop"]["stock"]])
        return dict(want, looks=shelf_truth(dict(case_, shop=shop), R)["looks"])
    ruled("shelf_days.jsonl", no_chance, "a rare thing comes back with the first cart")

    def forgets_future(case_, want):
        return dict(want, looks=[shelf_truth(dict(case_, sales=[s for s in case_["sales"] if k["day"] is None or not is_int(s["day"]) or sale_day(s["day"]) <= k["day"]], looks=[k]), R)["looks"][0]
                                 for k in case_["looks"]])
    ruled("shelf_days.jsonl", forgets_future, "a sale of a day after today is not counted")

    def counts_odd(case_, want):
        old = [dict(s, day=s["day"] if is_int(s["day"]) else 0) for s in case_["sales"]]
        return dict(want, looks=shelf_truth(dict(case_, sales=old), R)["looks"])
    ruled("shelf_days.jsonl", counts_odd, "a sale whose day is no whole number is counted on day 0 (Q1)")

    def drops_odd(case_, want):
        kept = [s for s in case_["sales"] if is_int(s["day"])]
        return dict(want, looks=shelf_truth(dict(case_, sales=kept), R)["looks"])
    ruled("shelf_days.jsonl", drops_odd, "a sale with no day is left out where no day is counted (Q1)")
    offered = lambda r: r["offered"]  # noqa: E731
    one("price_again.jsonl", offered, put("offered_after", True), "the tap is offered again after the tap")
    one("price_again.jsonl", offered, put("after", 1, "priceCp", 5), "an arrow is priced by the one, not by the bundle")
    one("price_again.jsonl", offered, put("after", 6, "priceCp", 1), "a thing no book has gets a price")
    one("price_again.jsonl", offered, put("after", 2, "reserve", False), "the tap brings out what is kept back")
    one("price_again.jsonl", lambda r: "priced" in r["shop"]["has"], put("offered", True), "a shop priced already is offered again")

    def priced_as(ids, times):
        """The app asks `times` the right price for these things."""
        def how(case_, want):
            if not want["offered"]:
                return want
            after = copy.deepcopy(want["after"])
            for row in after:
                entry, _ = find_entry(row, R)
                if entry and entry["id"] in ids:
                    row["costCp"] = entry["cost"] * times
                    row["priceCp"] = tidy(row["costCp"] * MARKUP[case_["shop"]["type"]])
            return dict(want, after=after)
        return how
    ruled("price_again.jsonl", priced_as(USED_UP, 2), "a thing that is used up is priced whole (S4)")
    ruled("price_again.jsonl", priced_as({"sovereign-glue"}, 2), "one of the thirteen alone is priced whole (S4)")
    for thing in sorted(JOINED):
        ruled("price_again.jsonl", priced_as({thing}, 2), "%s is priced whole (S6)" % thing)
    for thing in sorted(STAYS_WHOLE):
        ruled("price_again.jsonl", priced_as({thing}, 0.5), "%s is priced at half (S6)" % thing)
    ruled("price_again.jsonl", priced_as({"spell-scroll-level-3"}, 0.5), "a Spell Scroll is halved with what is used up (S4)")
    dear = lambda r: r["answer"]["demand"] > 1  # noqa: E731
    one("demand.jsonl", dear, put("answer", "priceCp", lambda v: v + 1), "a price one copper out")
    one("demand.jsonl", dear, put("answer", "demand", 1), "the price is right and the factor is not told")

    def all_regions(case_, want):
        c = case_["campaign"]
        return dict(want, answer=demand_truth(dict(case_, bought=[dict(b, region=c["region"]) for b in case_["bought"]]), R)["answer"]) if c else want
    ruled("demand.jsonl", all_regions, "what is bought in one region is dearer in every region")

    def floors(case_, want):
        def day(b):
            return math.floor(read_loosely(b["day"]) or 0)
        return dict(want, answer=demand_truth(dict(case_, bought=[dict(b, day=day(b)) for b in case_["bought"]]), R)["answer"])
    ruled("demand.jsonl", floors, "a purchase of half a day, or of a day that is text, makes a thing dearer (Q1)")

    def named_by(good, log=False):
        """The app makes `good` of a name by another rule: in the price alone, or in the record alone."""
        def how(case_, want):
            steps = min(100, steps_bought(case_, good))
            if log:
                return dict(want, log=[dict(e, payload=dict(e["payload"], good=good(b["name"]))) if not b["old"] else e for e, b in zip(want["log"], case_["bought"])]
                            + want["log"][len(case_["bought"]):])
            c = case_["campaign"]
            return dict(want, answer=dict(want["answer"], demand=(200 + steps) / 200,
                                          priceCp=price_of(case_["row"]["priceCp"], c and c["regionMod"], case_["attitude"], case_["shop"]["standing"], (200 + steps) / 200)))
        return how
    ruled("demand.jsonl", named_by(slug), "two things in another script are taken for one (R188)")
    ruled("demand.jsonl", named_by(lambda n: n.strip() if other_script(n) else slug(n)), "a name in another script is not made small (R188)")
    ruled("demand.jsonl", named_by(lambda n: n.lower() if other_script(n) else slug(n)), "the spaces round a name in another script are not cut (R188)")
    ruled("demand.jsonl", named_by(lambda n: n.strip().lower()), "every name is kept as it is written, an English one too (R188)")
    ruled("demand.jsonl", named_by(slug, log=True), "the record holds the good of the rule from before (R188)")
    one("demand.jsonl", lambda r: r["log"], put("log", 0, "campaignId", "c1"), "a record carries a campaign's id, which no line has (R189)")
    one("round_trip.jsonl", yes, put("log", -1, "payload", "campaignId", "c1"), "a record's payload carries a campaign's id (R189)")
    one("round_trip.jsonl", lambda r: r["n"] > 1, put("offers", 1, lambda v: v * 5), "a thing sells for more than it cost")
    one("round_trip.jsonl", yes, put("log", -1, "payload", "priceCp", lambda v: v + 1), "the purse pays another price than the record")
    raised = lambda r: r["steps"][-1]["raised"]  # noqa: E731
    one("regard.jsonl", raised, put("steps", -1, "now", 10), "custom raises by more than one step")
    one("regard.jsonl", lambda r: raised(r) and r["player"]["standing"] == 2, put("player", "keys", ["0-rope", "1-crown"]), "a raise by custom brings out what is kept for friends")
    one("regard.jsonl", yes, put("player", "custom", {"on": True, "from": 5000}), "a player is sent the coin spent (Q4)")
    one("regard.jsonl", lambda r: "factionId" in r["record_fields"], put("player", "custom", {"on": False}), "a player is sent `custom` of a shop that follows a faction (Q4)")
    one("regard.jsonl", yes, put("player", "fields", lambda v: v + ["custom"]), "`custom` is among the fields sent (Q4)")
    one("regard.jsonl", lambda r: "factionId" in r["record_fields"], put("player", "fields", lambda v: v + ["factionId"]), "a player is sent whom the shop follows (Q4)")
    one("regard.jsonl", yes, put("player", "fields", lambda v: v + ["raised"]), "a player is sent a field the DM's record does not have (Q4)")
    one("regard.jsonl", yes, put("record_fields", lambda v: v + ["name"]), "a field of the record is not sent and nothing says why (Q4)")
    one("regard.jsonl", yes, put("player", "fields", lambda v: [f for f in v if f != "regard"]), "`regard` is not among the fields sent (Q4)")
    one("regard.jsonl", yes, put("record_fields", lambda v: v + ["regard"]), "the DM's record holds a `regard` (Q4)")
    one("regard.jsonl", lambda r: "custom" in r["record_fields"], put("record_fields", lambda v: [f for f in v if f != "custom"]), "custom is off and the record does not say it (Q4)")
    one("regard.jsonl", raised, put("player", "regard", 0), "the server says the DM's number, not the regard in effect (Q4)")
    one("regard.jsonl", raised, put("player", "regard", None), "the server says no regard (Q4)")
    one("regard.jsonl", lambda r: any(s["do"] == "custom" for s in r["steps"]), put("steps", 1, "raised", True), "switched off, and still raised")
    one("regard.jsonl", lambda r: r["log"][0].get("characterId"), put("log", 0, "characterId", "h9"), "the record names another hero")
    one("haggle.jsonl", lambda r: r["result"]["why"] == "caught", put("result", "why", "failed"), "a lie found out is refused for another reason")
    one("haggle.jsonl", lambda r: len(r["door"]["shut"]) == 3, put("door", "why", "ways"), "all three ways lost: the lie comes first (Q0)")
    one("haggle.jsonl", lambda r: r["event"] and r["ask"]["way"] == "deception", put("event", "payload", "way", "persuasion"), "the record says another way")
    one("haggle.jsonl", lambda r: r["event"] and r["day"] is None, put("event", "payload", "day", 1), "a day is made up where none is counted")

    def soft(case_, want):
        return haggle_answer(dict(case_, shop=dict(case_["shop"], haggle=dict(case_["shop"]["haggle"] or {}, dc=None))))
    ruled("haggle.jsonl", soft, "the number the DM set is not used")

    def forever(case_, want):
        return haggle_answer(dict(case_, past=[dict(p, day=case_["day"]) for p in case_["past"]]))
    ruled("haggle.jsonl", lambda c, w: dict(forever(c, w), log=w["log"]), "a failure shuts a way for good, not for the day")
    acc = lambda r: any(s["event"] for s in r["steps"])  # noqa: E731
    one("ripples.jsonl", yes, put("player_told", True), "a player is told what is suggested")
    one("ripples.jsonl", acc, put("steps", 1, "event", "payload", "note", "The Birch Hand is glad"), "the record holds a faction's name")
    one("ripples.jsonl", acc, put("steps", 1, "suggested", lambda v: v + [{"from": "birch", "to": "cedar", "moved": 2, "by": 1, "value": 1}]), "an accepted change ripples on")
    one("ripples.jsonl", yes, put("steps", 0, "standings", lambda v: dict(v, birch=2)), "a suggestion is applied before the DM answers")
    one("ripples.jsonl", acc, put("steps", 1, "event", "characterId", "h1"), "the record of a faction names a hero (Q7)")
    twice = lambda r: any(len(s.get("sets", [])) > 2 for s in r["steps"])  # noqa: E731
    one("ripples.jsonl", twice, put("steps", 0, "suggested", 0, "moved", 13), "one faction set twice in one save moves twice (Q2)")
    one("ripples.jsonl", twice, put("steps", 0, "standings", lambda v: dict(v, dove=5)), "a faction that is not there gets a standing (Q2)")
    one("ripples.jsonl", lambda r: r["steps"][0].get("value") == 14, put("steps", 0, "suggested", 0, "moved", 14), "the change is counted before the standing is held (Q2)")
    one("steps.jsonl", lambda r: r["value"] == "3", put("words", "Friendly (+3)"), "text that reads as a number is taken for one (Q3)")
    one("steps.jsonl", lambda r: r["value"] == 2, put("chart_player", "Neutral"), "a player's chart shows another step")
    one("steps.jsonl", lambda r: r["value"] == 0, put("tie", "stands at Neutral (0) with"), "a tie is drawn at 0")
    for what, got, text in _by_hand(R):
        count += 1
        bad += got != text
        print("  %s %s selftest: by hand   %s%s" % ("ok  " if got == text else "FAIL", LANE, what, "" if got == text else ": %r, not %r" % (got, text)))
    for problem in static_selfcheck():
        bad += 1
        print("  FAIL " + problem)
    print("  %s selftest: %d planted runs and cases worked by hand, %d wrong; %d units in the honest one, the null %.1f%%; rules data as pinned"
          % (LANE, count, bad, passed["n"], passed["null"] or 0))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(selftest())
