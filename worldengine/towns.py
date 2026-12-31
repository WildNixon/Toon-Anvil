"""Towns: what is built in a province and when it fell, and a town's plan that only grows.

T1  `atlas` keeps, from a map file's raw answer, the buildings, the fort, the trade good, the harbour and the seat of
    each province, in the shape of a side file; a field the file did not hand out reads "none". `table` sets each
    province's kinds of building against the room its size word gives.
T2  In the yearly turn each of eight kinds in each province is none, standing or a ruin, with the year it last changed.
    It rises when its cause has held for some years (people enough, a rung reached, the realm's choice), falls to a
    named thing (SIEGE to NEGLECT, below), and rises from ruin when its cause has held again. No level, wear or upkeep.
T4  `sheet` prints what is known of a town and asks the DM for what is not. It guesses nothing.
T5  `plan` works a town's quarters from the seed, the town's facts and a year. It is a pure working and is kept
    nowhere. A quarter is only ever added, never moved, resized or taken away.
T6  What befell a building in the turn (`works`) is what befell the quarter that holds it.
T7  `page` tells a town in a year in plain sentences, for the DM, with numbers; `draw` is a flat plan as an SVG.

Everything inside a town is invented by rule, for no map holds the ground in a town.
What it does NOT do: it counts and moves nobody, sets no wall's effect on a siege, draws no street or house, strikes no
quarter but one with a building, and lets quarters choose their ground only by the water and, for a great shipyard, by
standing apart. A made-up world proves nothing about the
DM's map. Whole numbers only, all PROVISIONAL (config/world_towns.json).

  python -m worldengine.towns                              a made-up world for sixteen centuries; free, nothing is saved
  python -m worldengine.towns --town "Dune seat" --year 900      its town's page, and its plan written under out/world-towns
  python -m worldengine.towns --side FILE [--sheet NAME]   the free table of a side file, or one province's town sheet"""
from __future__ import annotations

import argparse
import sys
from html import escape
from pathlib import Path

from . import ROOT, age, chance, choices, events, land, turn
from .state import State

FILE = "config/world_towns.json"
SWITCH = "world_towns"
FORMAT = "toonanvil-towns/1"
KINDS = ("walls", "harbour", "market", "granary", "temple", "academy", "workshop", "yard")
WALLS, HARBOUR, YARD = 0, 1, 7
NONE, STANDING, RUIN = 0, 1, 2
LISTS = ("built", "built_since", "built_idle")
NOW, LAST = ("holder", "walls", "chosen", "siege", "ill", "fare", "dry", "pop"), ("rung", "people")
MOST_IDLE = 100000
DEFAULTS = {"towns_raise": 20, "towns_haste": 7, "towns_spread": 10, "towns_mend": 40, "towns_neglect": 60,
            "towns_keep": 500, "towns_need_walls": 6000, "towns_need_harbour": 2500, "towns_need_market": 2000,
            "towns_need_granary": 3000, "towns_need_temple": 3500, "towns_need_academy": 8000,
            "towns_need_workshop": 5000, "towns_need_yard": 10000, "towns_rung_academy": 3, "towns_rung_workshop": 1,
            "towns_rung_yard": 5, "towns_siege": 60, "towns_siege_odds": 400, "towns_hunger": 250,
            "towns_hunger_odds": 100, "towns_sick": 100, "towns_sick_odds": 300, "towns_dry": 4, "towns_fire_odds": 4,
            "towns_store_odds": 3, "towns_share": 120, "towns_first": 300, "towns_past": 200, "towns_core": 8,
            "towns_crowd": 42, "towns_level": 60, "towns_pace": 70, "towns_winding": 1300}
LIMITS = {**{k: (0, 1000) for k in DEFAULTS if k.endswith("_odds")},
          **{k: (0, 10 ** 9) for k in DEFAULTS if k.startswith("towns_need_")},
          **{k: (0, 5) for k in DEFAULTS if k.startswith("towns_rung_")},
          **{k: (1, 1000) for k in ("towns_raise", "towns_haste", "towns_spread", "towns_mend", "towns_neglect",
                                    "towns_siege", "towns_sick", "towns_share", "towns_crowd", "towns_level",
                                    "towns_pace")},
          **{k: (0, 1000) for k in ("towns_keep", "towns_hunger", "towns_past")}, "towns_dry": (1, 5),
          "towns_first": (1, 100000), "towns_core": (1, 100), "towns_winding": (1000, 5000)}
PIN, CHOSE = age.PIN, "the realm chose it"
WHY = ("there were people enough to guard", "there was a coast and people enough to use it",
       "there were people enough to trade", "there were mouths to store for", "there were people enough to keep it",
       "there were true charts and people enough to teach", "there were people enough to live by a craft",
       "the realm had learned to raise great ships")
SIEGE, FIRE, SICK, HUNGER, STORES, NEGLECT = ("a long siege", "a fire in a dry storm", "a sickness that emptied the town",
                                          "hunger", "a fire in its stores", "long neglect")
PEOPLED = (2, 5, 6)                                      # market, academy, workshop: they shut when their people go
WORDS = ("walls", "a harbour", "a market", "a granary", "a temple", "an academy", "a workshop", "a great shipyard")


def on(root: Path = ROOT) -> bool:
    return turn.on(root, SWITCH)


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The numbers: the defaults, the file laid over them, then `over`. Each refusal is one plain line."""
    path = Path(root, FILE)
    return _sound(turn.laid(path, DEFAULTS, over), path.name)


def _sound(out: dict, name: str) -> dict:
    turn.limited(out, LIMITS, name)
    if out["towns_mend"] < out["towns_raise"]:
        raise ValueError(f"{name}: towns_mend is less than towns_raise: a ruin would rise sooner than a new building")
    return out


# ---- T1: what a map file says
SIZES = ("wild land", "hamlet", "village", "market town", "town", "walled town", "city", "great city", "metropolis")
FORTS = ("none", "watchtower", "keep", "fortress", "citadel")
READS = (("market", "market"), ("exchange", "market"), ("temple", "temple"), ("school", "academy"), ("fort", "walls"),
         ("harbour", "harbour"), ("docks", "harbour"), ("works", "workshop"), ("guildhalls", "workshop"))


def atlas(raw: dict) -> dict:
    """A side file's shape from a map file's dict: for each province what it holds. A field
    the page did not hand out reads "none"; a field of the wrong shape is refused by name."""
    if not isinstance(raw, dict) or not isinstance(raw.get("provinces"), list):
        raise ValueError("the map file's answer must be one { ... } with a list of provinces")
    out = []
    for p in raw["provinces"]:
        if not isinstance(p, dict) or not isinstance(p.get("id"), (str, int)) or not isinstance(p.get("name"), str):
            raise ValueError("a province of the map file needs an id and a name")

        def field(key: str, most: int | None = None):
            """A word, or with `most` a whole number up to it."""
            value = p.get(key)
            if value is None or value == "":
                return "none"
            if not (isinstance(value, str) if most is None else turn.whole(value) and 0 <= value <= most):
                raise ValueError(f"{p['name']}: {key} must be "
                                 + ("a word" if most is None else f"a whole number from 0 to {most}"))
            return value
        held = p.get("buildings")
        if held is not None and (not isinstance(held, list) or any(
                not isinstance(b, (list, tuple)) or len(b) != 2 or not isinstance(b[0], str) or not turn.whole(b[1])
                for b in held)):
            raise ValueError(f"{p['name']}: buildings must be a list of names, each with a whole level")
        fort, size = field("fort", 4), field("settlement")
        out.append({"id": str(p["id"]), "name": p["name"], "fort": fort if fort == "none" else FORTS[fort],
                    "good": field("good"), "good_level": field("goodLvl", 5), "harbour": field("harbour", 100),
                    "seat": field("rank"), "size": size,
                    "room": 1 + (SIZES.index(size.lower()) + 1) // 2 if size.lower() in SIZES else "none",
                    "buildings": "none" if held is None else [
                        {"name": b[0], "level": b[1],
                         "kind": next((kind for word, kind in READS if word in b[0].lower()), "other")} for b in held]})
    return {"format": FORMAT, "provinces": out}


def table(side: dict) -> str:
    """The free table: each province's kinds of building against the room its size word gives."""
    lines, over, known = [], 0, 0
    for p in side["provinces"]:
        lacks = [w for w, key in (("buildings", "buildings"), ("size", "room")) if p[key] == "none"]
        if lacks:
            lines.append(f"{p['name']}: the map file's answer gives no {' and no '.join(lacks)}")
            continue
        have, more = len(p["buildings"]), len(p["buildings"]) - p["room"]
        known, over = known + 1, over + (more > 0)
        lines.append(f"{p['name']}: {have} kind{'s' * (have != 1)} of building, room for {p['room']}"
                     + (f", {more} over" if more > 0 else ""))
    return "\n".join(lines + [f"{over} of the {known} provinces with both figures hold more kinds than their room."])


# ---- T2 and T6: standing or a ruin, in the yearly turn
def lists(world: dict) -> dict:
    """Nothing stands at year 0. `built_idle` counts, for what stands, the years its cause has failed, and for what
    does not, the years its cause has held."""
    size = len(land.check(world)["provinces"]) * len(KINDS)
    return {name: [0] * size for name in LISTS}


def bounds(world: dict) -> dict:
    return {"built": (NONE, RUIN), "built_since": (0, 2 ** 40), "built_idle": (0, MOST_IDLE)}


def folk(world: dict, get) -> list[int]:
    """The people of each province: the granary's count when the world has one; else each province's first people,
    grown or shrunk as its first realm has; else as they were. `get` hands over a list by name."""
    if land.has(world, "pop"):
        return get("pop")
    if land.has(world, "people"):
        now, was = get("people"), world["people"]
        return [p["people"] * now[p["realm"]] // max(1, was[p["realm"]]) for p in world["provinces"]]
    return [p["people"] for p in world["provinces"]]


def told(kind: int, what: str, place: str, cause: str) -> str:
    """The one sentence for a change, with its cause in it."""
    if what == "raised":
        return f"{place} raised {WORDS[kind]}: {cause}."
    if what == "mended":
        return f"{place} raised its {KINDS[kind]} again out of the ruin: {cause}."
    return f"The {KINDS[kind]} of {place} {'were' if kind == WALLS else 'was'} brought to ruin by {cause}."


def steps(world: dict) -> list:
    places, count = land.check(world)["provinces"], len(KINDS)
    names, realms = [p["name"] for p in places], len(world["realms"])
    now, last = (tuple(name for name in wanted if land.has(world, name)) for wanted in (NOW, LAST))

    def year(hand):
        n = _sound({key: hand.number(key) for key in DEFAULTS}, "a ruling on the numbers of towns")
        built, since, idle = (hand.write(name) for name in LISTS)
        get = lambda name, plain=None: hand.now(name) if name in now else hand.last(name) if name in last else plain
        heads, rung = folk(world, get), get("rung", [0] * realms)
        holder, walls = get("holder", [p["realm"] for p in places]), get("walls")
        chosen, siege, ill, fare, dry = (get(name) for name in ("chosen", "siege", "ill", "fare", "dry"))
        need = [n["towns_need_" + kind] for kind in KINDS]
        keep, rungs = [v * n["towns_keep"] // 1000 for v in need], [n.get("towns_rung_" + kind, 0) for kind in KINDS]
        seat = [-1] * realms                             # a realm's seat: its most peopled province, or the earlier
        for p, r in enumerate(holder):
            if seat[r] < 0 or heads[p] > heads[seat[r]]:
                seat[r] = p

        def change(p: int, k: int, what: str, cause: str, pin: dict | None = None) -> None:
            rank = 1 if pin else 3 if what == "mended" or KINDS[k] not in ("walls", "academy", "yard") else 2
            if hand.offer(f"{KINDS[k]} {what}", names[p], pin["line"] if pin else told(k, what, names[p], cause),
                          other=pin.get("other", "") if pin else "", causes=(cause,), rank=rank):
                i = p * count + k
                built[i], since[i], idle[i] = RUIN if what == "ruined" else STANDING, hand.year, 0
        pinned = set()
        for k, kind in enumerate(KINDS):                 # the DM's pins first: that slot is then left alone
            for what, from_ in (("raised", (NONE, RUIN)), ("ruined", (STANDING,)), ("mended", (RUIN,))):
                for pin in hand.pinned(f"{kind} {what}"):
                    p = names.index(pin["subject"]) if pin["subject"] in names else -1
                    if p < 0 or built[p * count + k] not in from_ or k == HARBOUR and not places[p]["coast"]:
                        continue                         # it cannot happen here: the pin goes unanswered, with a note
                    pinned.add(p * count + k)
                    change(p, k, what, PIN, pin)
        for p, place in enumerate(places):
            r, heavy = holder[p], []                     # what strikes this province this year: cause, whom, odds
            if siege and siege[p] >= n["towns_siege"]:
                heavy.append((SIEGE, range(count), n["towns_siege_odds"]))
            if ill and ill[p] > 0 and ill[p] * 1000 >= n["towns_sick"] * (heads[p] + ill[p]):
                heavy.append((SICK, PEOPLED, n["towns_sick_odds"]))
            if fare and fare[p] <= n["towns_hunger"]:
                heavy.append((HUNGER, PEOPLED, n["towns_hunger_odds"]))
            busy = bool(heavy)                           # nobody builds in such a year
            if dry and dry[place["zone"]] >= n["towns_dry"]:
                heavy.append((FIRE, range(1, count), n["towns_fire_odds"]))
            wish = choices.THINGS[chosen[r]] if chosen and seat[r] == p and chosen[r] >= 0 else ""
            for k in range(count):
                i = p * count + k
                if i in pinned:
                    continue
                stands, able = built[i] == STANDING, rung[r] >= rungs[k] and (k != HARBOUR or place["coast"])
                holds = able and heads[p] >= (keep if stands else need)[k] and (k != YARD or stands or seat[r] == p)
                wished = able and wish == ("store" if KINDS[k] == "granary" else KINDS[k])
                if k == WALLS and walls is not None:     # the choices' own walls: they stand while there are any
                    holds = wished = walls[p] > 0
                if stands:
                    strikes = heavy + [(STORES, (YARD,), n["towns_store_odds"])] if k == YARD else heavy
                    cause = next((why for why, whom, odds in strikes if k in whom and (
                        (k == WALLS and why == SIEGE) or hand.under("struck", names[p], KINDS[k], why, odds=odds,
                                                                    out_of=1000))), None)
                    idle[i] = 0 if holds else min(MOST_IDLE, idle[i] + 1)
                    if cause or idle[i] >= n["towns_neglect"]:
                        change(p, k, "ruined", cause or NEGLECT)
                    continue
                idle[i] = max(0, min(MOST_IDLE, idle[i] + (n["towns_haste"] if wished else 1 if holds else -1)))
                ruin = built[i] == RUIN
                if (holds or wished) and not busy and idle[i] >= n["towns_mend" if ruin else "towns_raise"] and \
                        hand.under("raised", names[p], KINDS[k], odds=1, out_of=n["towns_spread"]):
                    change(p, k, "mended" if ruin else "raised", CHOSE if wished else WHY[k])

    return [turn.Step("towns", year, last=last, now=now, writes=LISTS)]


SAYS = {f"{kind} {what}": (kind, what) for kind in KINDS for what in ("raised", "ruined", "mended")}


def works(offered: list, place: str) -> list:
    """What befell a province's buildings, from a run's events: [year, kind, what, cause], in the order of the years."""
    return [[e["year"], *SAYS[e["kind"]], e["causes"][0]] for e in offered
            if e["subject"] == place and e["kind"] in SAYS]


# ---- T4: what is known of a town, and what only the DM can say
BEARINGS = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")
ASKED = (("people", "About how many people live there, and in what year?"),
         ("founded", "In what year was it founded? A year before the count begins is a number under nothing."),
         ("lives_by", "What does it live by?"),
         ("walls", "In what year were its walls raised, or has it none?"),
         ("water", "On which side does water lie (north, north-east and so on), or is there none?"))
KNOWN = (("province", "its province"), ("size", "its size"), ("seat", "its rank"), ("fort", "its fort"),
         ("good", "its trade good"), ("harbour", "its harbour, of a hundred"), ("buildings", "its buildings"))


def sheet(facts: dict) -> str:
    """What is known of a town, printed plainly, then a question for each fact it lacks. Nothing is guessed."""
    if not isinstance(facts.get("name"), str) or not facts["name"].strip():
        raise ValueError("a town sheet needs the town's name")
    lines = [f"{facts['name']}: what is known."]
    for key, word in KNOWN + tuple((key, key.replace("_", " ")) for key, _ask in ASKED):
        value = facts.get(key)
        if value is None or value == "none" and (key, word) in KNOWN:
            continue
        if key == "buildings":
            value = ", ".join(f"{b['name']} (level {b['level']})" for b in value) or "none"
        elif key == "people":
            value = "; ".join(f"{many:,} in {_when(year)}" for year, many in value)
        lines.append(f"  {word}: {value}")
    asked = ["  " + ask for key, ask in ASKED if facts.get(key) is None]
    return "\n".join(lines + (["Not known, and only the DM can say (nothing is guessed):"] + asked if asked
                              else ["Nothing more needs asking."]))


# ---- T5: a town's plan, a list that only grows
QUARTERS = {"old middle": "the old middle", "harbour": "the harbour quarter", "market": "the market quarter",
            "granary": "the storehouse quarter", "temple": "the temple quarter", "academy": "the scholars' quarter",
            "workshop": "the craft quarter", "yard": "the great shipyard"}
GROWS = ("market", "dwellings", "temple", "harbour", "workshop", "dwellings", "granary", "dwellings", "academy")


def root(n: int) -> int:
    """The whole square root, rounded down."""
    if n < 2:
        return max(0, n)
    guess = 1 << (n.bit_length() + 1) // 2
    while (better := (guess + n // guess) // 2) < guess:
        guess = better
    return guess


def _facts(facts: dict) -> tuple:
    """A town's facts, checked: (name, founded, head counts by year, water, walls, works or None). A fact the plan
    needs and does not have is asked for, never guessed."""
    name = facts.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("a town's plan needs the town's name")
    for key, ask in ASKED:
        if key in ("people", "founded", "water") and facts.get(key) is None:
            raise ValueError(f"{name}: its plan cannot be worked without {key}. {ask}")
    counts, founded, water, walls = facts["people"], facts["founded"], facts["water"], facts.get("walls")
    if not isinstance(counts, (list, tuple)) or not counts or any(
            not isinstance(c, (list, tuple)) or len(c) != 2 or not turn.whole(c[0]) or not turn.whole(c[1])
            or not 0 <= c[1] <= 10 ** 7 for c in counts) or [c[0] for c in counts] != sorted({c[0] for c in counts}):
        raise ValueError(f"{name}: people is a list of [year, how many], the years in order, at most ten million")
    if not turn.whole(founded) or not -5000 <= founded <= counts[0][0]:
        raise ValueError(f"{name}: founded must be a whole year, no later than its first count of people")
    if water != "none" and water not in BEARINGS:
        raise ValueError(f"{name}: water is none, or one of {', '.join(BEARINGS)}")
    if walls not in (None, "none") and (not turn.whole(walls) or walls < founded):
        raise ValueError(f"{name}: walls is none, or a whole year no earlier than its founding")
    return name, founded, counts, water, walls, facts.get("works")


def living(founded: int, counts: list, first: int, year: int) -> int:
    """How many live there in a year: an even line from one count to the next, and level after the last."""
    was, had = founded, min(first, counts[0][1])
    for at, many in counts:
        if year < at:
            return had + (many - had) * (year - was) // (at - was)
        was, had = at, many
    return had


def plan(seed: int, facts: dict, year: int, n: dict | None = None) -> list[dict]:
    """The town's quarters at the end of a year, the eldest first. A quarter is added when the people need more ground
    or when the turn raised the building it holds. Its kind, year, hectares, ring and bearing then never change, so the
    plan of a year is contained in the plan of every later one; only its level and its condition move. With the turn's
    own works given, a kind has a quarter only when its building rose; with none given, the kinds come in a set order.
    All of it is invented by rule."""
    n = n or numbers()
    name, founded, counts, water, _walls, done = _facts(facts)
    out, have, taken, side = [], [], set(), BEARINGS.index(water) if water != "none" else -1

    def add(kind: str, at: int) -> None:
        ring, b = max((q["ring"] for q in out), default=-1) + 2 if kind == "yard" else 1, side
        if not out:
            ring, b = 0, -1
        elif kind != "harbour" or side < 0:              # the water's side is the harbour's alone, close in
            while not (free := [b for b in range(8) if b != side and (ring, b) not in taken]):
                ring += 1
            b = free[chance.pick(seed, "town", name, "bearing", len(out), of=len(free))]
        taken.add((ring, b))
        where = "the middle" if b < 0 else BEARINGS[b]
        have.append(kind)
        out.append({"name": QUARTERS.get(kind, f"the {where} dwellings in ring {ring}"), "kind": kind, "founded": at,
                    "hectares": n["towns_core"] if b < 0 else max(1, n["towns_core"] * (2 * ring + 1) * (
                        750 + chance.pick(seed, "town", name, "size", len(out), of=501)) // 8000),
                    "ring": ring, "bearing": where})
    order = [k for k in GROWS if k != "harbour" or side >= 0] if done is None else []
    for at in range(founded, year + 1):
        if not out:
            add("old middle", at)
        for when, kind, what, _cause in done or ():
            if when == at and what == "raised" and kind != "walls" and kind not in have:
                add(kind, at)
        # ground grows as the people to the three quarters, in whole square roots
        want = root(root(living(founded, counts, n["towns_first"], at) ** 3)) * n["towns_crowd"] // 594
        while sum(q["hectares"] for q in out) < want:
            add(order[len(out) - 1] if len(out) <= len(order) else "dwellings", at)
    for q in out:
        q["condition"], q["since"], q["cause"] = befell(done, q["kind"], q["founded"], year)
        until = q["since"] if q["condition"] == "in ruin" else year
        begun = q["since"] if q["condition"] == "raised again" else q["founded"]
        q["level"] = min(5, 1 + (until - begun) // n["towns_level"])
    return out


def befell(done, kind: str, since: int, year: int) -> tuple:
    """How a kind of building stands in a year, from the works: (whole, in ruin or raised again; since when; why)."""
    got = ("whole", since, "")
    for when, which, what, cause in done or ():
        if which == kind and since < when <= year:
            got = ({"raised": "whole", "ruined": "in ruin", "mended": "raised again"}[what], when, cause)
    return got


def circuit(seed: int, facts: dict, year: int, n: dict | None = None) -> tuple | None:
    """The town's walls in a year: (the year they were raised, the ring they go round, their condition, since, why).
    They go round what stood when they were raised and are not moved. None when it has none, or none is known."""
    walls, done = _facts(facts)[4:]
    rose = [w[0] for w in done if w[1] == "walls" and w[2] != "ruined"] if done is not None else \
        [walls] if turn.whole(walls) else []
    if not rose or rose[0] > year:
        return None
    ring = max(q["ring"] for q in plan(seed, facts, rose[0], n) if q["kind"] != "yard")
    return (rose[0], ring, *befell(done, "walls", rose[0], year))


# ---- T7: the page and the flat plan
INVENTED = "Everything inside the town is invented by rule. It is a proposal, not a fact of the map."
AT = ((0, -1000), (383, -924), (707, -707), (924, -383), (1000, 0), (924, 383), (707, 707), (383, 924), (0, 1000),
      (-383, 924), (-707, 707), (-924, 383), (-1000, 0), (-924, -383), (-707, -707), (-383, -924))


def beside(a: dict, b: dict) -> bool:
    """Do two quarters touch? One ring and neighbouring bearings, or one bearing and neighbouring rings; the first
    ring all touches the middle."""
    if 0 in (a["ring"], b["ring"]):
        return a["ring"] + b["ring"] == 1
    apart = abs(BEARINGS.index(a["bearing"]) - BEARINGS.index(b["bearing"]))
    rings = abs(a["ring"] - b["ring"])
    return rings == 0 and apart in (1, 7) or rings == 1 and apart == 0


def minutes(a: dict, b: dict, n: dict) -> int:
    """Whole minutes on foot from the middle of one quarter to the middle of another, streets winding as they do."""
    wide = root(n["towns_core"] * 10000 * 7 // 22)       # metres: the old middle's reach, and each ring's depth
    spot = lambda q: [0, 0] if q["ring"] == 0 else [
        v * (q["ring"] * wide + wide // 2) // 1000 for v in AT[2 * BEARINGS.index(q["bearing"])]]
    (ax, ay), (bx, by) = spot(a), spot(b)
    return max(1, root((ax - bx) ** 2 + (ay - by) ** 2) * n["towns_winding"] // 1000 // n["towns_pace"])


def _when(year: int) -> str:
    return f"year {year}" if year >= 0 else f"the year {-year} before the count begins"


def _state(condition: str, since: int, cause: str) -> str:
    return "whole" if condition == "whole" else f"{condition} since {_when(since)} ({cause})"


def _and(words: list) -> str:
    return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def page(seed: int, facts: dict, year: int, n: dict | None = None) -> str:
    """A town in a year in plain sentences, for the DM; it may hold numbers."""
    n = n or numbers()
    name, founded, counts, water, walls, done = _facts(facts)
    if year < founded:
        return f"{name}, {_when(year)}. It is not yet founded."
    got, ring = plan(seed, facts, year, n), circuit(seed, facts, year, n)
    lines = [f"{name}, {_when(year)}. {INVENTED}",
             f"About {living(founded, counts, n['towns_first'], year):,} people live on "
             f"{sum(q['hectares'] for q in got):,} hectares, in {len(got)} quarter{'s' * (len(got) != 1)}."
             + (f" Water lies to the {water}." if water != "none" else " No water lies beside it.")
             + (f" It lives by {facts['lives_by']}." if facts.get("lives_by") else "")]
    if ring:
        out = [q["name"] for q in got if q["ring"] > ring[1]]
        lines.append(f"Its walls were raised in {_when(ring[0])} and are {_state(*ring[2:])}. "
                     + (f"Outside them lie {_and(out)}." if out else "Every quarter lies inside them."))
    else:
        lines.append("Nothing is known of its walls." if done is None and walls is None else "It has no walls.")
    for q in got:
        near = [o["name"] for o in got if beside(q, o)]
        lines.append(f"{q['name'][0].upper()}{q['name'][1:]} was founded in {_when(q['founded'])}, covers "
                     f"{q['hectares']} hectare{'s' * (q['hectares'] != 1)} and is "
                     f"{_state(q['condition'], q['since'], q['cause'])}; built up {q['level']} of five. "
                     + (f"It lies beside {_and(near)}." if near else "It stands apart."))
    held = [q for q in got if q["kind"] != "dwellings"]
    lines += [f"From {a['name']} to {b['name']} is about {(m := minutes(a, b, n))} minute{'s' * (m != 1)} on foot."
              for i, a in enumerate(held) for b in held[i + 1:]]
    said = {"raised": "raised", "ruined": "brought to ruin", "mended": "raised again"}
    lines += [f"In {_when(when)} its {kind} {'were' if kind == 'walls' else 'was'} {said[what]}: {cause}."
              for when, kind, what, cause in done or () if when <= year]
    return "\n".join(lines)


STYLE = ("text{font:14px sans-serif;fill:#1a1a1a}.q{stroke:#1a1a1a;stroke-width:1}.ruin{stroke-width:3;"
         "stroke-dasharray:6 4}.wall{fill:none;stroke:#1a1a1a;stroke-width:5}.old{fill:#f3e3b3}.dwellings{fill:#efeae0}"
         ".market{fill:#ffd08a}.harbour{fill:#b9dcf2}.granary{fill:#e5d38a}.temple{fill:#e3cdf0}.academy{fill:#cfe0c0}"
         ".workshop{fill:#f0c0a8}.yard{fill:#c9d3e0}.paper{fill:#ffffff}")


def draw(seed: int, facts: dict, year: int, n: dict | None = None) -> str:
    """The flat plan as an SVG. Every quarter is a shape with its own name read aloud and a number that the key beside
    it spells out, with its condition in words; a ruin has a broken edge too, so colour is never the only sign."""
    got, ring = plan(seed, facts, year, n), circuit(seed, facts, year, n)
    if not got:
        raise ValueError(f"{facts['name']}: it is not yet founded in {_when(year)}, so there is nothing to draw")
    deep, tall = 640 // (2 * max(q["ring"] for q in got) + 2), max(730, 90 + 22 * (len(got) + 2))
    at = lambda half, far: (350 + AT[half % 16][0] * far // 1000, 370 + AT[half % 16][1] * far // 1000)
    title, key = f"{facts['name']}, {_when(year)}", []
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 {tall}" role="group" '
           f'aria-label="{escape(f"Plan of {title}. {INVENTED}")}">', f"<style>{STYLE}</style>",
           f'<rect class="paper" width="1500" height="{tall}"/>',
           f'<text x="20" y="24">{escape(title)}. {INVENTED} North is at the top.</text>']

    def shape(says: str, style: str, points: list, more: str = "") -> None:
        out.append(f'<g role="img" aria-label="{escape(says)}"><title>{escape(says)}</title><polygon class="{style}" '
                   f'points="{" ".join(f"{x},{y}" for x, y in points)}"/>{more}</g>')
    for i, q in enumerate(got, 1):
        points, (x, y) = [at(h, deep) for h in range(16)], (350, 370)
        if q["ring"]:
            b, near, far = 2 * BEARINGS.index(q["bearing"]), q["ring"] * deep, (q["ring"] + 1) * deep
            points = [at(b + d, far) for d in (-1, 0, 1)] + [at(b + d, near) for d in (1, 0, -1)]
            x, y = at(b, (near + far) // 2)
        key.append(f"{q['name']}, {_state(q['condition'], q['since'], q['cause'])}")
        shape(key[-1], f"q {q['kind'].split()[0]}" + " ruin" * (q["condition"] == "in ruin"), points,
              f'<text x="{x}" y="{y + 5}" text-anchor="middle">{i}</text>')
        key[-1] = f"{i}. {key[-1]}"
    if ring:
        says = f"the walls, {_state(*ring[2:])}"
        shape(says, "wall" + " ruin" * (ring[2] == "in ruin"), [at(h, (ring[1] + 1) * deep) for h in range(16)])
        key.append(f"The thick line: {says}")
    if facts["water"] != "none":
        key.append(f"Water lies to the {facts['water']}")
    out += [f'<text x="720" y="{70 + 22 * i}">{escape(line)}</text>' for i, line in enumerate(key)]
    return "\n".join(out + ["</svg>"]) + "\n"


def of_run(world: dict, run, place: str, n: dict) -> dict:
    """The facts of the chief town of a province of a run. Its head count is a set share of the province's people each
    saved year, its past is a set number of years, and its water lies on a side drawn from the seed: all invented."""
    names = [p["name"] for p in world["provinces"]]
    if place not in names:
        raise ValueError(f"there is no province named {place}; there are {', '.join(names)}")
    p = names.index(place)
    many = lambda year: folk(world, State.unpack(run.saved[year]).lists.__getitem__)[p] * n["towns_share"] // 1000
    return {"name": f"The town of {place}", "founded": -n["towns_past"], "works": works(run.told(), place),
            "people": [[year, many(year)] for year in sorted(run.saved)],
            "water": BEARINGS[chance.pick(run.seed, "town", place, "water", of=8)]
            if world["provinces"][p]["coast"] else "none"}


def made_up() -> dict:
    """The made-up land, with the age's ladder joined, so that rungs are climbed and people grow."""
    return {**land.made_up(), "reads": ("holder", "people", "rung")}


def worked(world: dict, years: int, seed: int, n: dict) -> turn.Run:
    """A run of the towns with only the land and the age's ladder beside them, under the yearly checker."""
    edges = {**land.bounds(world), **bounds(world), **age.bounds(world)}
    run = turn.Run(State(0, {**land.lists(world), **lists(world), **age.lists(world)}),
                   land.steps(world) + steps(world) + age.steps(world), seed, {**age.numbers(), **n},
                   check=lambda before, after, out, law: turn.judge(before, after, out, law, bounds=edges))
    run.to(years)
    return run


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m worldengine.towns", description=__doc__, exit_on_error=False,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--years", type=int, default=1600, help="how many years to run (1600)")
    ap.add_argument("--seed", type=int, default=7, help="the world's seed (7)")
    ap.add_argument("--town", help="a made-up province: print its town's page and write its plan")
    ap.add_argument("--year", type=int, help="the year of the page (the last)")
    ap.add_argument("--side", help="a side file, or a map file's raw answer: print the free table")
    ap.add_argument("--sheet", help="with --side: one province's town sheet instead of the table")
    try:
        a = ap.parse_args(argv)
        a.year = a.years if a.year is None else a.year
        if not 0 <= a.year <= a.years <= 5000:
            raise ValueError("--years runs from 0 to 5000, and --year from 0 to that")
        if a.side:
            got = turn.laid(Path(a.side), {})
            got = got if got.get("format") == FORMAT else atlas(got)
            one = [p for p in got["provinces"] if p["name"] == a.sheet]
            if a.sheet and not one:
                raise ValueError(f"the file has no province named {a.sheet}")
            print(sheet(one[0]) if one else table(got))
            return 0
        n, world = numbers(), made_up()
        run = worked(world, a.years, a.seed, n)
        if a.town:
            facts = of_run(world, run, a.town, n)
            path = Path(ROOT, "out", "world-towns", f"{a.town.lower().replace(' ', '-')}-{a.year}.svg")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(draw(a.seed, facts, a.year, n), encoding="utf-8")
            print(page(a.seed, facts, a.year, n) + f"\nIts flat plan is written to {path}")
            return 0
    except argparse.ArgumentError as e:
        print(f"{e.argument_name} must be given one value of its kind" if e.argument_name
              else str(e).replace("unrecognized arguments:", "the command has no such flag:"), file=sys.stderr)
        return 1
    except ValueError as e:                              # one plain sentence, never a traceback
        print(str(e), file=sys.stderr)
        return 1
    print(f"Buildings of {len(world['provinces'])} made-up provinces. Free: no model is called and nothing is saved. "
          f"The switch world_towns is {'on' if on() else 'off'}.")
    mine = [e for e in run.told() if e["kind"] in SAYS]
    book, built = events.chronicle(mine, below=2), run.state.lists["built"]
    print("\n".join("  " + line for century in sorted(book) for line in book[century]))
    print("\n".join(f"{kind}: {built[k::len(KINDS)].count(STANDING)} standing, "
                    f"{built[k::len(KINDS)].count(RUIN)} in ruin" for k, kind in enumerate(KINDS)))
    print(f"{len(mine)} changes in {a.years:,} years; the yearly checker found {len(run.faults)} fault"
          f"{'s' * (len(run.faults) != 1)}.\nChain {run.chain[a.years]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
