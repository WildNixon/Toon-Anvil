"""Who may work magic, and how strongly, for the world engine: circles of academy mages, divine blood that hides and returns, dragon clans, a god's strength from worship, oaths to
the relic, academies through the years, and a people turned from within. The rulings are the DM's; every
number is in config/world_battles.json, PROVISIONAL. Whole numbers only, no model. Chance is worked out from what it is
asked about, so the same question has the same answer on every run. What it finds is
offered as events the DM keeps or drops."""
from __future__ import annotations

import hashlib
from math import isqrt
from pathlib import Path

from . import ROOT, sheet
from .field import UNIT, named, read, whole

FILE = "config/world_battles.json"
SAY = {"returned": "A child of the old blood is born to the house.", "lives": "One who broke the oath lives.",
       "academy_ends": "The last who taught here is gone, and what they knew with them."}


def chance(*of) -> int:
    """0 to 999, always the same for the same question."""
    return int.from_bytes(hashlib.blake2b("|".join(map(str, of)).encode("utf-8", "surrogatepass"), digest_size=4).digest(), "big") % UNIT


def rules(root: Path = ROOT) -> dict:
    return read(root, FILE, check)


def check(r: dict) -> None:
    """Refuse numbers that make no sense, naming every fault."""
    faults: list = []
    p = named(faults, r, "powers")
    for box in ("circle", "blood", "clan", "oath", "worship", "academy", "subvert"):
        named(faults, p, box)
    if faults:
        raise ValueError(FILE + ": " + "; ".join(faults))
    whole(faults, "circle", p.get("circle"), ("heat_most", "workings"), 0, 9)
    whole(faults, "blood", p.get("blood"), ("full", "plain"), 0, 20)
    whole(faults, "clan", p.get("clan"), ("children",), 0, 9)
    whole(faults, "clan", p.get("clan"), ("bears_at", "age_full"), 1)
    whole(faults, "oath", p.get("oath"), ("dies",), 0, UNIT)
    whole(faults, "worship", p.get("worship"), ("full",), 1)
    whole(faults, "worship", p.get("worship"), ("low", "high"), 0, 20)
    whole(faults, "worship", p.get("worship"), ("stir",))
    whole(faults, "worship", p.get("worship"), ("cool",), 0, UNIT)
    whole(faults, "academy", p.get("academy"), ("teach", "die", "learn", "forget"), 0, UNIT)
    whole(faults, "academy", p.get("academy"), ("keeps",))
    whole(faults, "subvert", p.get("subvert"), ("win", "catch"), 0, UNIT)
    for box, key, most in (("blood", "fade", 20), ("academy", "lore_steps", None)):
        v = (p.get(box) or {}).get(key)
        if not isinstance(v, list) or not v or any(type(x) is not int or x < 0 or (most is not None and x > most) for x in v):
            faults.append(f"{box}.{key} must be a list of whole numbers")
    if not faults and len(p["academy"]["lore_steps"]) > 4:
        faults.append("academy.lore_steps may have four steps at most: no school takes a human past Temper 4")
    bands = (p.get("clan") or {}).get("bands")
    if not isinstance(bands, list) or len(bands) != 3 or any(not isinstance(b, list) or len(b) != 2 or any(type(x) is not int for x in b) or not 0 <= b[0] <= b[1] <= 20 for b in bands):
        faults.append("clan.bands must be three pairs, low then high, from 0 to 20")
    if type((p.get("oath") or {}).get("from")) is not int:
        faults.append("oath.from must be a year")
    if not faults and (max(p["blood"]["fade"]) > p["blood"]["full"] or p["worship"]["low"] > p["worship"]["high"]):
        faults.append("nobody may outdo a founder (blood.fade over blood.full), and worship.low may not pass worship.high")
    if faults:
        raise ValueError(FILE + ": " + "; ".join(faults))


def event(kind: str, year: int, who: str) -> dict:
    """A proposal for the DM to keep or drop. The same id on every rerun."""
    return {"id": f"{kind}:{year}:{who}", "kind": kind, "year": year, "who": who, "say": SAY[kind], "fit": False}


# ---- circles ------------------------------------------------------------------------------------------------------------

def circle(system: dict, r: dict, mages: int, temper: int) -> dict:
    """What a circle can do: each doubling of it adds 1 to its Force and one Heat to what it can work, up to heat_most
    (a caster who can do more alone loses nothing by it)."""
    s, more = sheet(system, {"name": "circle", "temper": temper}), max(1, mages).bit_length() - 1
    c = r["powers"]["circle"]
    return {"force": s["force"] + more, "heat": max(s["reach"], min(c["heat_most"], s["reach"] + more)), "workings": c["workings"]}


# ---- divine blood -------------------------------------------------------------------------------------------------------
# A gift is two halves, one from each parent, 1 where it is the god's: (1, 1) full, (1, 0) or (0, 1) carried, (0, 0) none.

def child(one, two, *key) -> tuple[int, int]:
    """The gift of a child: from each parent one of their two halves."""
    return one[chance(*key, "one") % 2], two[chance(*key, "two") % 2]


def temper(gift, since: int, r: dict) -> int:
    """How strong a caster of divine blood is. since: generations from the god (their child is 1). With both halves, as
    strong as the founder and never more; with one, fading by the generation until it cannot be seen."""
    b = r["powers"]["blood"]
    if sum(gift) == 2:
        return b["full"]
    return b["fade"][since - 1] if sum(gift) and 1 <= since <= len(b["fade"]) else b["plain"]


def born(tree: dict, gifts: dict, name: str, year: int, r: dict, seed: int, held=()) -> list[dict]:
    """Give `name`, whose parents are in the tree {person: (father, mother)}, a gift, and return the event if the old blood
    has come back: both halves in a child neither of whose parents had them both. held: those the DM has written, and
    Set. A birth to one of them, or to anyone the tree shows to come down from one, is refused: it is the DM's alone."""
    father, mother = tree[name]
    line, todo = set(), [name]
    while todo:
        who = todo.pop()
        if who not in line:
            line.add(who)
            todo += [x for x in tree.get(who, ()) if x is not None]
    if line & set(held):
        raise ValueError(f"{name} is of a line the DM has written: whether the gift returns there is theirs to say")
    gifts[name] = child(gifts.get(father, (0, 0)), gifts.get(mother, (0, 0)), seed, year, name)
    back = sum(gifts[name]) == 2 and all(sum(gifts.get(p, (0, 0))) < 2 for p in (father, mother))
    return [event("returned", year, name)] if back else []


# ---- dragon clans -------------------------------------------------------------------------------------------------------

def clan(elder: dict, r: dict) -> list[dict]:
    """Who in a dragon clan can cast, and how strongly: the elder, its children and theirs, and nobody further. elder:
    {"name", "age", "hoard" (0 to 1000, against the greatest hoard there is), "children": [{"name", "age", "children"}]}. A
    dead elder ("dead": true) casts nothing, and the clan's strength stays at the age it reached. Refuses more children than
    a dragon has, and a child born before its parent could bear."""
    c, out = r["powers"]["clan"], []
    share = (min(UNIT, elder["age"] * UNIT // c["age_full"]) + max(0, min(UNIT, elder["hoard"]))) // 2

    def walk(d: dict, depth: int) -> None:
        young = d.get("children", [])
        if len(young) > c["children"]:
            raise ValueError(f"{d['name']} has {len(young)} children: a dragon has {c['children']} at most")
        early = [y["name"] for y in young if d["age"] - y["age"] < c["bears_at"] and not d.get("dead")]
        if early:
            raise ValueError(f"{d['name']} was under {c['bears_at']} years old when {early[0]} was born")
        low, high = c["bands"][depth]
        if not d.get("dead"):
            out.append({"name": d["name"], "temper": low + (high - low) * share // UNIT, "kin": depth})
        if depth < 2:
            for y in young:
                walk(y, depth + 1)
    walk(elder, 0)
    return out


# ---- worship ------------------------------------------------------------------------------------------------------------

def strength(followers: int, fervour: int, r: dict) -> int:
    """A god's strength, 0 to 1000, from how many worship (in thousands) and how fervently (0 to 1000). Each further
    worshipper adds a little less, and it is never more than the living give."""
    return min(UNIT, isqrt(max(0, followers) * max(0, fervour) * UNIT ** 2 // r["powers"]["worship"]["full"]))


def god_temper(power: int, r: dict) -> int:
    """Where worship puts a god inside the setting's Divine band. A forgotten god is weak, but still a god."""
    w = r["powers"]["worship"]
    return w["low"] + (w["high"] - w["low"]) * max(0, min(UNIT, power)) // UNIT


def faith(state: dict, r: dict, killed: int = 0, left: int = 0) -> int:
    """One year of a faith, in place; returns the god's strength. state: {"followers", "fervour", "rest"}, rest being the
    fervour it settles at. killed and left: thousandths of the followers who died for it, or drifted off. Deaths stir those
    who see them, most when about a quarter are killed and not at all once half are, so killing most of a faith always
    weakens its god. Fervour then goes back toward rest; drifting off stirs nobody."""
    w, n = r["powers"]["worship"], state["followers"]
    dead = -(-n * max(0, min(UNIT, killed)) // UNIT)
    gone = min(n - dead, -(-n * max(0, left) // UNIT))
    state["followers"] = n - dead - gone
    v, share = state["fervour"], dead * UNIT // n if n else 0
    v += min(UNIT, w["stir"] * share * max(0, UNIT - 2 * share) // UNIT ** 2) * (UNIT - v) // UNIT
    back = -(-abs(v - state["rest"]) * w["cool"] // UNIT)
    state["fervour"] = v - back if v > state["rest"] else v + back
    return strength(state["followers"], state["fervour"], r)


# ---- oaths to the relic ------------------------------------------------------------------------------------------------

def sworn(year: int, r: dict, relic: bool = True) -> bool:
    """Whether an oath to the relic gives power in this year: not before the relic is, nor when it is lost."""
    return relic and year >= r["powers"]["oath"]["from"]


def break_oath(who: str, year: int, r: dict, seed: int, held=()) -> dict:
    """What breaking the oath does (the DM: "yes lose power but kills 99% of them that do"). The power is gone either
    way. One who lives is an event, for the DM to keep or drop. One the DM has written breaks no oath here."""
    if who in held:
        raise ValueError(f"{who} is the DM's: only they say whether {who} breaks the oath")
    dies = chance(seed, year, who, "oath") < r["powers"]["oath"]["dies"]
    return {"power": False, "dies": dies, "events": [] if dies else [event("lives", year, who)]}


# ---- academies ----------------------------------------------------------------------------------------------------------

def schooled(lore: int, r: dict) -> int:
    """The Temper an academy can school a mage to, 1 to 4 as shipped: never past what a human can hold."""
    return sum(lore >= x for x in r["powers"]["academy"]["lore_steps"])


def term(school: dict, r: dict, seats: int, year: int = 0, burned: int = 0) -> list[dict]:
    """One year of an academy, in place. school: {"name", "mages", "lore" (0 to 1000)}. seats: how many its city can pay for.
    burned: thousandths of its people and books lost at once. It teaches whom it likes, so it does not thin by marriage;
    but with too few left to teach, what it knew is forgotten faster than it was learned."""
    a, had = r["powers"]["academy"], school["mages"]
    kept = UNIT - max(0, min(UNIT, burned))
    m, lore = had * kept // UNIT, school["lore"] * kept // UNIT
    m = max(0, min(seats, m + (-(-m * a["teach"] // UNIT) if m else 0) - m * a["die"] // UNIT))
    lore = min(UNIT, lore + a["learn"]) if m >= a["keeps"] else max(0, lore - a["forget"])
    school["mages"], school["lore"] = m, lore if m else 0
    return [event("academy_ends", year, school["name"])] if had and not m else []


# ---- a people turned from within ----------------------------------------------------------------------------------------

def turned(share: int, spies: int, watch: int, r: dict) -> int:
    """The share of a people (0 to 1000) turned against its rulers a year on. The turned win over others, as the spies do;
    the watch (1000 is an ordinary one) can win back only so many a year. So there is a point past which it spreads by
    itself. It is a pressure on a province's bond and flips nothing."""
    s = r["powers"]["subvert"]
    won = s["win"] * (share + spies) * (UNIT - share) // UNIT ** 2
    return max(0, min(UNIT, share + won - s["catch"] * watch // UNIT))
