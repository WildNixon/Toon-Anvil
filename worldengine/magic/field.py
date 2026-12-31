"""The world's magic as a field on the map, for the world engine's yearly turn.
Four parts: the ground's magic and its blight, a people's fit to it, the pull between handcraft and spellcraft, and the sway
of one realm's magic over another's land. Whole numbers only (1,000 is "one"), no chance, no model: the same start gives the
same years, here and in any later Rust copy. What a year finds is returned as events,
which are proposals for the DM to keep or drop.

The spectrum is the setting's own: one strand for each discipline in config/magic.json, and a strand does not exist
before the year the setting gives it. The numbers are in config/world_magic.json, PROVISIONAL, the DM's to change."""
from __future__ import annotations

import json
from math import isqrt
from pathlib import Path

from . import ROOT

FILE = "config/world_magic.json"
UNIT = 1000
JOINS = ("either", "blend", "both", "least")
SAY = {"dry": "{strand} runs thin here.", "wild": "The magic here has turned wild.", "calm": "The wild magic here has settled.",
       "backlash": "A movement against foreign magic rises here."}


def read(root: Path, file: str, check) -> dict:
    """The file of numbers, checked. ValueError, in words, where it is missing, cannot be read or has a fault."""
    try:
        r = json.loads((root / file).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"{file} is missing") from None
    except ValueError as e:
        raise ValueError(f"{file} cannot be read: {e}") from None
    if not isinstance(r, dict):
        raise ValueError(f"{file} must hold its parts by name, in curly brackets")
    check(r)
    return r


def rules(root: Path = ROOT) -> dict:
    return read(root, FILE, check)


def named(faults: list, r: dict, part: str) -> dict:
    """A part of the file whose entries go by name; a fault, and no entries, where it is anything else."""
    box = r.get(part) or {}
    if isinstance(box, dict):
        return box
    faults.append(f"{part} must hold its entries by name, in curly brackets")
    return {}


def whole(faults: list, name: str, box, keys, low: int = 0, high: int | None = None) -> None:
    """Add a fault, by name, for each key that is missing from a part of the file, is not a whole number or is out of bounds."""
    for k in keys:
        v = box.get(k) if isinstance(box, dict) else None
        if type(v) is not int or v < low or (high is not None and v > high):
            faults.append(f"{name}.{k} must be a whole number" + (f" from {low} to {high}" if high is not None else f", {low} or more"))


def strands_of(faults: list, name: str, box) -> None:
    """Add a fault unless this is {strand: a whole number from 0 to 1000}."""
    if not isinstance(box, dict) or any(type(v) is not int or not 0 <= v <= UNIT for v in box.values()):
        faults.append(f"{name} must give each strand a whole number from 0 to {UNIT}")


def check(r: dict) -> None:
    """Refuse a file of numbers that could lose or make magic by accident, naming every fault."""
    faults = []
    whole(faults, "field", r.get("field"), ("spread", "drift", "recharge"), 0, UNIT)
    whole(faults, "field", r.get("field"), ("draw_per_heat",), 1)
    whole(faults, "blight", r.get("blight"), ("waste", "fade", "spread"), 0, UNIT)
    whole(faults, "blight", r.get("blight"), ("rise", "spike", "wild_at"))
    whole(faults, "people", r.get("people"), ("least",), 1)
    whole(faults, "people", r.get("people"), ("bless", "sicken"))
    whole(faults, "join", r.get("join"), ("craft_weight",), 0, UNIT)
    whole(faults, "join", r.get("join"), ("step",), 1)
    whole(faults, "sway", r.get("sway"), ("screen", "rounds"), 1)
    whole(faults, "sway", r.get("sway"), ("strain_at", "low"))
    whole(faults, "sway", r.get("sway"), ("ward_step",), 0, UNIT)
    if not faults and r["field"]["spread"] + r["field"]["drift"] > UNIT:
        faults.append("field.spread and field.drift together pass 1000: a place would send out more than it has")
    if named(faults, r, "join").get("kind") not in JOINS:
        faults.append(f"join.kind must be one of {', '.join(JOINS)}")
    for name, p in named(faults, r, "peoples").items():
        whole(faults, f"people {name}", p, ("width",), 1)
        for part in ("affinity", "home"):
            strands_of(faults, f"people {name}: {part}", p.get(part) if isinstance(p, dict) else None)
    if faults:
        raise ValueError(FILE + ": " + "; ".join(faults))


# ---- the ground's magic -------------------------------------------------------------------------------------------------

def grid(w: int, h: int) -> list[list[int]]:
    """Who is beside whom on a made-up square sheet."""
    return [[j * w + i for i, j in ((x, y - 1), (x - 1, y), (x + 1, y), (x, y + 1)) if 0 <= i < w and 0 <= j < h]
            for y in range(h) for x in range(w)]


def new(system: dict, near: list[list[int]], top, year: int, ley=()) -> dict:
    """A field at rest. top: what a place holds when full, one number for all or {strand: [a number for each place]}.
    ley: (from, to) pairs of places along which magic drifts. A strand the setting dates later starts empty; a field made
    in or after a strand's year holds it full, so a run that is to show a strand arriving starts before its year."""
    n = len(near)
    lacking = [d["id"] for d in system["disciplines"] if isinstance(top, dict) and len(top.get(d["id"], ())) != n]
    astray = [x for pair in ley for x in pair if not 0 <= x < n] + [j for beside in near for j in beside if not 0 <= j < n]
    if lacking or astray:
        raise ValueError(f"a field of {n} places: " + "; ".join(([f"top needs {n} numbers for " + ", ".join(lacking)] if lacking else [])
                                                                 + ([f"no such place: {sorted(set(astray))}"] if astray else [])))
    tops = {d["id"]: list(top[d["id"]]) if isinstance(top, dict) else [top] * n for d in system["disciplines"]}
    since = {d["id"]: d.get("from") for d in system["disciplines"]}
    return {"year": year, "near": near, "ley": [list(pair) for pair in ley], "from": since, "top": tops, "blight": [0] * n, "ward": [0] * n,
            "mana": {a: list(t) if since[a] is None or year >= since[a] else [0] * n for a, t in tops.items()}}


def strands(state: dict) -> list[str]:
    return [a for a, since in state["from"].items() if since is None or state["year"] >= since]


def spectrum(state: dict, cell: int) -> dict:
    return {a: state["mana"][a][cell] for a in strands(state)}


def cost(state: dict, r: dict, cell: int) -> int:
    """What a working costs here against a clean place, in thousandths: blight makes it dearer, wild magic much dearer."""
    b, x = r["blight"], state["blight"][cell]
    return UNIT + x * b["rise"] // UNIT + (b["spike"] if x >= b["wild_at"] else 0)


def draw(heat: int, r: dict, out: int | None = None) -> int:
    """The magic one working of this Heat takes from the ground. out: the caster's people's output here (see output)."""
    base = r["field"]["draw_per_heat"] * heat
    return base if out is None else base * UNIT // max(out, r["people"]["least"])


def _flow(vals: list[int], near, share: int, ley=(), drift: int = 0) -> list[int]:
    """Every place gives a share to those beside it and along its ley lines, all at once. What leaves one arrives in another.
    A place at the map's edge gives each neighbour what an inland place would, so a level field stays level."""
    out, lines, most = list(vals), {}, max(map(len, near), default=0)
    for a, b in ley:
        lines.setdefault(a, []).append(b)
    for i, v in enumerate(vals):
        for to, part, among in ((near[i], share, most), (lines.get(i, ()), drift, len(lines.get(i, ())))):
            each = v * part // (UNIT * among) if to else 0
            if each:
                out[i] -= each * len(to)
                for j in to:
                    out[j] += each
    return out


def event(kind: str, state: dict, cell: int, strand: str = "") -> dict:
    """A proposal. The id is the same on every rerun, so the DM does not read one twice.."""
    return {"id": ":".join(str(x) for x in (kind, state["year"], cell, strand) if x != ""), "kind": kind, "year": state["year"],
            "cell": cell, "strand": strand, "fit": False}


def say(e: dict, system: dict) -> str:
    name = next((d["name"] for d in system["disciplines"] if d["id"] == e["strand"]), "")
    return SAY[e["kind"]].format(strand=name)


def turn(state: dict, r: dict, casts=()) -> list[dict]:
    """One year, in place. casts: (place, strand, how much to take; see draw). Returns the year's events. A working of a
    strand that does not exist yet in the year takes nothing and makes no event.
    Order: the year's workings take from the ground and leave blight; magic spreads and drifts; each place moves toward
    what it holds when full; blight spreads and fades. A working the ground cannot feed takes what is there."""
    f, b, near, casts = r["field"], r["blight"], state["near"], list(casts)
    for cell, strand, want in casts:  # refused before anything is changed, so the year can be run again
        if not 0 <= cell < len(near) or strand not in state["mana"] or want < 0:
            raise ValueError(f"a working of {want} of {strand} at place {cell}: no such place or strand, or less than nothing")
    state["year"] += 1
    events, seen, waste, before = [], set(), [0] * len(near), list(state["blight"])
    live = set(strands(state))
    for cell, strand, want in casts:
        if strand not in live:
            continue  # the setting: this strand does not exist yet. Nothing is taken and nothing is said
        have = state["mana"][strand]
        want = want * cost(state, r, cell) // UNIT
        got = min(want, have[cell])
        have[cell] -= got
        waste[cell] += got * b["waste"] // UNIT
        if got < want and (cell, strand) not in seen:
            seen.add((cell, strand))
            events.append(event("dry", state, cell, strand))
    for a in strands(state):
        m = _flow(state["mana"][a], near, f["spread"], state["ley"], f["drift"])
        for i, v in enumerate(m):
            gap = state["top"][a][i] * (UNIT - state["ward"][i]) // UNIT - v
            m[i] = v + (gap * f["recharge"] // UNIT or (1 if gap > 0 and f["recharge"] else 0))
        state["mana"][a] = m
    bl = _flow([x + w for x, w in zip(before, waste)], near, b["spread"])
    state["blight"] = [x - (x * b["fade"] // UNIT or (1 if x and b["fade"] else 0)) for x in bl]
    for i, (was, now) in enumerate(zip(before, state["blight"])):
        if (was >= b["wild_at"]) != (now >= b["wild_at"]):
            events.append(event("wild" if now >= b["wild_at"] else "calm", state, i))
    return events


def total(state: dict) -> int:
    return sum(sum(v) for v in state["mana"].values())


# ---- a people's fit -----------------------------------------------------------------------------------------------------
# A people: {"affinity": {strand: 0 to 1000}, "home": {strand: the magic it is at home in}, "width": how far from home it bears}

def fit(people: dict, spec: dict) -> tuple[int, int]:
    """(how well this magic suits the people, 0 to 1000; how far it is from their home magic, squared). The curve is
    (1 - d2 / (9 width2)) to the fourth power: 1000 at home, nothing past three widths, and only + - x / to work it out."""
    d2 = sum((spec.get(a, 0) - people["home"].get(a, 0)) ** 2 for a in sorted(set(spec) | set(people["home"])))
    return max(0, UNIT - UNIT * d2 // (9 * people["width"] ** 2)) ** 4 // UNIT ** 3, d2


def output(people: dict, spec: dict) -> int:
    """What a people makes of the magic of a place: its affinity for each strand times what is there, times its fit."""
    return sum(n * spec.get(a, 0) for a, n in people["affinity"].items()) // UNIT * fit(people, spec)[0] // UNIT


def growth(people: dict, spec: dict, r: dict, ward: int = 0) -> int:
    """What the magic of a place adds to a people's yearly growth, in thousandths of it, or takes away. Magic that suits
    them blesses. Past one width from home, magic they have no affinity for sickens, less behind a ward."""
    life, (suits, d2) = r["people"], fit(people, spec)
    bless = life["bless"] * output(people, spec) // UNIT
    if d2 <= people["width"] ** 2:
        return bless
    foreign = sum(v * (UNIT - people["affinity"].get(a, 0)) for a, v in spec.items()) // UNIT
    return bless - life["sicken"] * foreign // UNIT * (UNIT - suits) // UNIT * (UNIT - ward) // UNIT


def mix(one: dict, two: dict, share: int, vigour: int = 0) -> dict:
    """The affinity of two peoples living as one, `share` thousandths of them the first. vigour: what a half-and-half
    people gains over the plain mean, in thousandths of that mean (so a gift neither has stays at nothing); 0 unless
    the DM says such a people is stronger for it."""
    lift, out = vigour * 4 * share * (UNIT - share) // UNIT ** 2, {}
    for a in sorted(set(one) | set(two)):
        mean = (share * one.get(a, 0) + (UNIT - share) * two.get(a, 0)) // UNIT
        out[a] = max(0, min(UNIT, mean + mean * lift // UNIT))
    return out


# ---- handcraft and spellcraft -------------------------------------------------------------------------------------------

def works(craft: int, spell: int, r: dict) -> int:
    """What a realm gets done in a year from its handcraft and its spellcraft, by how the two join (join.kind):
    either: one stands in for the other. blend: they stand in for each other poorly. both: each needs the other.
    least: the lesser one decides."""
    w, kind = r["join"]["craft_weight"], r["join"]["kind"]
    if kind == "either":
        return (w * craft + (UNIT - w) * spell) // UNIT
    if kind == "blend":
        return ((w * isqrt(craft * UNIT ** 2) + (UNIT - w) * isqrt(spell * UNIT ** 2)) ** 2 + UNIT ** 4 // 2) // UNIT ** 4  # to the nearest
    if kind == "both":
        return craft * spell * UNIT // (w * spell + (UNIT - w) * craft) if craft and spell else 0
    return min(craft, spell)


def lean(skill: int, stock: int, lore: int, mana: int, r: dict) -> int:
    """Of a realm's learning this year, the thousandths that go to handcraft; the rest goes to spellcraft. Each gets its
    share of what one more step of it would add. skill x stock is handcraft, and stock grows with people and materials;
    lore x mana is spellcraft, and mana is no more than the ground gives."""
    step, now = r["join"]["step"], works(skill * stock, lore * mana, r)
    by_craft = works((skill + step) * stock, lore * mana, r) - now
    by_spell = works(skill * stock, (lore + step) * mana, r) - now
    return UNIT * by_craft // (by_craft + by_spell) if by_craft + by_spell else UNIT // 2


# ---- sway ---------------------------------------------------------------------------------------------------------------

def influence(near, source: list[int], ward: list[int], r: dict) -> list[int]:
    """How far one realm's magic is felt from its sources (its spires and wonders), place by place: each place settles at
    its own source plus what stands beside it, over the count of its neighbours plus the screen and its ward. Rises from
    nothing and stops when no place changes, or after sway.rounds."""
    s, cur = r["sway"], [0] * len(near)
    for _ in range(s["rounds"]):
        nxt = [(source[i] + sum(cur[j] for j in near[i])) * UNIT // (UNIT * len(near[i]) + s["screen"] + ward[i]) for i in range(len(near))]
        if nxt == cur:
            break
        cur = nxt
    return cur


def backlash(state: dict, r: dict, sways: dict, holder: list, folk: list, forbid=()) -> list[dict]:
    """Where a realm that does not hold a place out-sways the one that does, by sway.strain_at or more, and the people
    living there make little of the place's magic (under sway.low): a movement against that magic, as an event. Unless
    the DM dropped it (its id in forbid), the place's ward rises, which lowers sway there and what its ground holds.
    A place is proposed once, in the year this first holds there, and not again while it goes on holding (the places
    are remembered in the state), so a dropped movement does not come back each year under a new id."""
    s, events, was = r["sway"], [], set(state.get("strained", ()))
    now = set()
    for i, (own, people) in enumerate(zip(holder, folk)):
        if own is None or people is None or not sways:
            continue
        felt, lead = max((v[i], name) for name, v in sorted(sways.items()))
        if lead != own and felt - sways.get(own, [0] * len(holder))[i] >= s["strain_at"] and output(people, spectrum(state, i)) < s["low"]:
            now.add(i)
            if i not in was:
                events.append(event("backlash", state, i))
                if events[-1]["id"] not in forbid:
                    state["ward"][i] = min(UNIT, state["ward"][i] + s["ward_step"])
    state["strained"] = sorted(now)
    return events
