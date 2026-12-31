"""What a realm does with a good year (blocks N0, N1, Y15 and H4 of the world engine's plans: priorities, a year's
choice, its reasons, and the bent of the house that rules).

Once a year each realm weighs THINGS: grow fields, settle, build roads, raise walls, raise soldiers, found an academy,
raise a yard, keep a store. Each is read on the same few READS (food in store, people against what the land feeds,
danger on the borders, how far apart the realm lies, what is left to do of the thing, food in hand against its cost).
A reading runs 0 to 1000 and goes through a curve of five points (rising, falling or a hump; WAYS says which). The
score is the product of the readings, each raised to a whole weight, times the realm's own leaning: so one reading at
nothing makes the score nothing. That is the veto. Every thing's weights sum alike, or the scores could not be set
side by side. A part of what is in store over need is spent down the order, a lot at a time, until it is gone; "keep a
store" takes all that is left, so what stands below it is not done. With no surplus nothing at all is done.

Leanings: world["leanings"] is {realm: {thing: 0 to 5}}, 1 where nothing is said; 0 is never. Bents: world["bents"]
is {house: thing}, empty as shipped; when the house holding a realm's first seat has one, that thing's score gains a
tenth and no more, and a score of nothing stays nothing. Both are the DM's to give: this file makes none up.

Reasons are data (`reasons`): what passed, what was done, the best not done, and the readings that decided it, found
by giving the thing chosen the other's reading, one at a time, and seeing whether the order turns. They are told in
words with no number. A realm stays with last year's thing until another clearly beats it (`choice_habit`), and an
event is offered only when it turns; drop it, and the realm keeps to the old one. A pinned "choice" (the realm the
subject, the thing the other party) is done though it could not be afforded; one that names no thing of the list is
left to the year's notes.

What comes of it: `chosen` (the thing first in the order, or -1), `walls`, `tilled` (room added by new fields; settling
adds it where people are fewest), `called` (soldiers: what they eat is taken from the year's plenty, and those it
cannot feed go home) and `choice_works` (three a realm: how far along its roads, its academy and its yard are). What
does NOT come of it: nothing reads choice_works yet, so no road carries more and no yard launches a ship; the store is
the granary's and is never touched here; no choice starts a war or makes a peace, moves anybody, or takes ground. No model is called. Whole numbers only. A made-up world proves nothing
about the DM's map.

  python -m worldengine.choices                    what each of eight made-up realms would choose, and why
  python -m worldengine.choices --years 300        the same after so many years of choosing"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import ROOT, land, turn
from .state import State

FILE = "config/world_choices.json"
THINGS = ("fields", "settle", "roads", "walls", "soldiers", "academy", "yard", "store")
READS = ("food", "crowd", "threat", "far", "undone", "hands")
CURVES = ("rise", "fall", "hump")
FALLS = ("fields", "settle", "roads", "academy", "yard")  # danger on the borders tells against these
WAYS = {**{(t, "threat"): "fall" for t in FALLS}, ("academy", "crowd"): "hump", ("store", "food"): "fall",
        ("store", "threat"): "hump"}                     # every other reading rises
WEIGHTS = {"fields": (0, 2, 1, 0, 2, 1), "settle": (0, 1, 1, 1, 2, 1), "roads": (1, 0, 1, 2, 1, 1),
           "walls": (0, 0, 3, 0, 2, 1), "soldiers": (1, 0, 3, 0, 1, 1), "academy": (2, 1, 1, 0, 1, 1),
           "yard": (2, 0, 1, 1, 1, 1), "store": (3, 1, 1, 0, 0, 1)}
COSTS = {"fields": 20, "settle": 20, "roads": 25, "walls": 30, "soldiers": 10, "academy": 40, "yard": 50}
POINTS = {"rise": (0, 300, 550, 800, 1000), "fall": (1000, 850, 650, 400, 150), "hump": (200, 700, 1000, 700, 200)}
DEFAULTS = {**{f"choice_{c}_{k}": v for c in CURVES for k, v in enumerate(POINTS[c])},
            **{f"choice_w_{t}_{r}": w for t in THINGS for r, w in zip(READS, WEIGHTS[t])},
            **{f"choice_cost_{t}": COSTS[t] for t in THINGS[:-1]},
            "choice_keep": 250, "choice_share": 200, "choice_till": 20, "choice_fallow": 10, "choice_crumble": 40,
            "choice_raise": 4, "choice_most": 20, "choice_home": 100, "choice_eats": 1000,
            "choice_build": 60, "choice_habit": 2000}
LIMITS = {**{key: (0, 1000) for key in DEFAULTS}, **{key: (0, 6) for key in DEFAULTS if key.startswith("choice_w_")},
          **{key: (1, 1000) for key in DEFAULTS if key.startswith("choice_cost_")}, "choice_till": (0, 500),
          "choice_crumble": (1, 5000), "choice_most": (0, 200), "choice_eats": (0, 10000), "choice_keep": (0, 5000),
          "choice_habit": (0, 5000)}
WORKS = ("roads", "academy", "yard")
MOST_TILLED, MOST_WALLS, MOST_LEAN, YARD_RUNG = 500, 5, 5, 4
DONE = {"fields": "broke new fields", "settle": "sent settlers to its emptiest land", "roads": "turned to its roads",
        "walls": "turned to its walls", "soldiers": "called up soldiers", "academy": "gave its plenty to learning",
        "yard": "turned its hands to a yard for great ships", "store": "chose to keep its store"}
WHY = {"food": "the state of its granaries", "crowd": "how many the land must feed",
       "threat": "how things stood on its borders", "far": "how far apart its lands lie",
       "undone": "how much was still to be done", "hands": "what it could afford",
       "leaning": "its people's own leaning"}
BENT, ALL = "the bent of the house that ruled", "it was the better on every count"
TOGETHER = "several things told together"
SPARE, ONLY = "there was enough for all it weighed", "nothing else could be done"
PIN = "the DM's pin"
KIND = "choice"
OWN = ("chosen", "walls", "tilled", "called", "choice_works")


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The numbers: the defaults, the file laid over them, then `over`. Each refusal is one plain line."""
    path = Path(root, FILE)
    return _sound(turn.laid(path, DEFAULTS, over), path.name)


def _sound(out: dict, name: str) -> dict:
    turn.limited(out, LIMITS, name)
    for curve, way in (("rise", 1), ("fall", -1)):
        row = [way * out[f"choice_{curve}_{k}"] for k in range(5)]
        if row != sorted(row):
            raise ValueError(f"{name}: choice_{curve}_0 to choice_{curve}_4 must only {curve}")
    if out["choice_rise_0"]:
        raise ValueError(f"{name}: choice_rise_0 must be 0: a reading at nothing is the veto")
    sums = [sum(out[f"choice_w_{t}_{r}"] for r in READS) for t in THINGS]
    for thing, total in zip(THINGS, sums):
        if total != sums[0] or not total:
            raise ValueError(f"{name}: the weights of {thing} sum to {total} and those of fields to {sums[0]}: they "
                             "must all sum alike, and to more than nothing, or the scores cannot be set side by side")
    return out


def _given(world: dict) -> tuple:
    """The leanings, a row a realm, and the bents by house, checked: each refusal is one plain line."""
    realms, leans, bents = world["realms"], world.get("leanings", {}), world.get("bents", {})
    larder = world.get("larder", [0] * len(realms))
    if not isinstance(larder, list) or len(larder) != len(realms) or any(not turn.whole(v) or v < 0 for v in larder):
        raise ValueError("a larder is one whole number a realm, 0 or more: thousandths of a year's food in store")
    names = [h["name"] for h in world.get("houses", ())]
    if not isinstance(leans, dict) or any(r not in realms or not isinstance(leans[r], dict) for r in leans):
        raise ValueError("leanings are given by realm, each a { ... } of things and how it leans to them")
    for r in sorted(leans):
        for thing in sorted(leans[r], key=str):
            if thing not in THINGS or not turn.whole(leans[r][thing]) or not 0 <= leans[r][thing] <= MOST_LEAN:
                raise ValueError(f"the leaning of {r} to {thing}: a leaning is a whole number from 0 to {MOST_LEAN}, "
                                 f"to one of {', '.join(THINGS)}")
    if not isinstance(bents, dict) or any(h not in names or bents[h] not in THINGS for h in bents):
        raise ValueError(f"a bent is given by house, a house of this world, to one of {', '.join(THINGS)}")
    return [[leans.get(r, {}).get(t, 1) for t in THINGS] for r in realms], [bents.get(h, "") for h in names]


def curve(reading: int, points) -> int:
    """A reading of 0 to 1000 through five points, 250 apart, joined by straight lines."""
    k = min(reading // 250, 3)
    return points[k] + (points[k + 1] - points[k]) * (reading - 250 * k) // 250


def factors(thing: str, readings: dict, lean: int, n: dict) -> list[tuple]:
    """What a thing's score is the product of: (its name, the reading through its curve and raised to its weight)."""
    out = []
    for name in READS:
        weight, way = n[f"choice_w_{thing}_{name}"], WAYS.get((thing, name), "rise")
        points = [n[f"choice_{way}_{k}"] for k in range(5)] if weight else ()
        value, height = 1, curve(readings[name], points) if weight else 1
        for _ in range(weight):
            value *= height
        out.append((name, value))
    return out + [("leaning", lean)]


def score(parts: list, bent: bool = False) -> int:
    """The product of the factors, in tenths, so that a bent can add one tenth and never lift a nothing."""
    out = 11 if bent else 10
    for _name, value in parts:
        out *= value
    return out


def ranked(table: dict, bent: str = "") -> list[str]:
    """The things that passed the veto, the highest score first, ties in the order of THINGS. `table` holds each
    allowed thing's factors."""
    got = [(-score(table[t], t == bent), k, t) for k, t in enumerate(THINGS) if t in table]
    return [t for minus, _k, t in sorted(got) if minus]


def reasons(table: dict, order: list, done: list, bent: str = "") -> dict:
    """Why the first of the order was chosen, as data: {passed, done, over (the best not done, or ""), causes}."""
    top, over = order[0], next((t for t in order if t not in done), "")
    out = {"passed": list(order), "done": list(done), "over": over}
    if not over:
        return {**out, "causes": [SPARE if len(order) > 1 else ONLY]}
    mine, theirs, high = table[top], table[over], score(table[over], over == bent)
    causes = []
    for k, (name, _value) in enumerate(mine):            # give it the other's reading: does the order turn?
        if score(mine[:k] + [theirs[k]] + mine[k + 1:], top == bent) < high:
            causes.append((mine[k][1] * 1000 // max(1, theirs[k][1]), -k, WHY[name]))
    causes = [why for _size, _k, why in sorted(causes, reverse=True)]
    if bent and ranked(table)[0] != top:                 # take the bent away: is it still first?
        causes.insert(0, BENT)
    better = all(a[1] >= b[1] for a, b in zip(mine, theirs))
    return {**out, "causes": causes or [ALL if better else TOGETHER]}


def weigh(place: dict, lean: list, n: dict) -> dict:
    """The factors of every thing a realm may do this year. `place` holds its readings: food, crowd, threat, far; the
    `undone` of each thing that has an end; `budget` and `need` in person-years; `yard`, if its craft allows one."""
    out = {}
    for thing, leaning in zip(THINGS, lean):
        cost = price(thing, place["need"], n)
        if place["budget"] <= 0 or place["budget"] < cost or (thing == "yard" and not place["yard"]):
            continue                                     # with nothing in hand nothing is done, whatever the weights
        hands = min(1000, place["budget"] * 500 // cost) if cost else 500
        out[thing] = factors(thing, {**place, "undone": place["undone"].get(thing, 1000), "hands": hands}, leaning, n)
    return out


def price(thing: str, need: int, n: dict) -> int:
    """What one lot of a thing costs, in person-years of food: a part of a year's need, and at least one."""
    return 0 if thing == "store" else max(1, need * n["choice_cost_" + thing] // 1000)


def told(realm: str, thing: str, causes: list) -> str:
    """The choice as a sentence, with no number in it."""
    noun = causes[0] == BENT or causes[0] in WHY.values()
    return f"{realm} {DONE[thing]}: {'what decided it was ' if noun else ''}{causes[0]}."


def lists(world: dict) -> dict:
    """This file's lists at year 0. `chosen` and `called` are one a realm, `walls` and `tilled` one a province."""
    _given(world)
    realms, places = len(world["realms"]), len(world["provinces"])
    return {"chosen": [-1] * realms, "walls": [0] * places, "tilled": [0] * places, "called": [0] * realms,
            "choice_works": [0] * (realms * len(WORKS))}


def bounds(world: dict) -> dict:
    return {"chosen": (-1, len(THINGS) - 1), "walls": (0, MOST_WALLS), "tilled": (0, MOST_TILLED),
            "called": (0, 2 ** 40), "choice_works": (0, 1000)}


def steps(world: dict) -> list:
    """The year's one step. It reads who holds what, people, food, wars and their dead, crafts and seats as they
    stood last year; whichever is not in the state is taken from the world as it was given."""
    land.check(world)
    leans, bents = _given(world)
    realms, places, days = world["realms"], world["provinces"], world["days"]
    count, size = len(realms), len(places)
    houses, seat = [h["name"] for h in world.get("houses", ())], {}
    for s, row in enumerate(world.get("seats", ())):
        seat.setdefault(row["realm"], s)                 # each realm's first seat
    last = tuple(name for name in ("holder", "pop", "store", "fallen", "war_now", "rung", "seat_holder")
                 if land.has(world, name))
    larder = world.get("larder", [500] * count)          # thousandths of a year's food in store, where none is counted
    sound = []                                           # the numbers last found sound, so they are checked once

    def bent_of(hand, r: int) -> str:
        """What the house holding the realm's first seat leans to, or nothing."""
        if r not in seat or not any(bents):
            return ""
        name = world["seats"][seat[r]]["holder"]
        at = houses.index(name) if name in houses else -1
        at = hand.last("seat_holder")[seat[r]] if "seat_holder" in last else at
        return bents[at] if at >= 0 else ""

    def choose(hand):
        n = {key: hand.number(key) for key in DEFAULTS}
        if n not in sound:
            sound[:] = [_sound(n, "a ruling on the numbers of a year's choice")]
        holder = hand.last("holder") if "holder" in last else [p["realm"] for p in places]
        pop = hand.last("pop") if "pop" in last else [p["people"] for p in places]
        dead = hand.last("fallen") if "fallen" in last else [0] * size
        store = hand.last("store") if "store" in last else [m * larder[r] // 1000 for m, r in zip(pop, holder)]
        chosen, walls, tilled, called, works = (hand.write(name) for name in OWN)
        for book in (tilled, works):                     # what nobody keeps up goes back
            book[:] = [v - (v * n["choice_fallow"] + 999) // 1000 for v in book]
        for p in range(size):
            if walls[p] and (hand.year + 7 * p) % n["choice_crumble"] == 0:
                walls[p] -= 1
        held = [[] for _ in range(count)]
        for p, r in enumerate(holder):
            held[r].append(p)
        heads, war = [sum(pop[p] for p in mine) for mine in held], [False] * count
        for at, until in enumerate(hand.last("war_now")[::4] if "war_now" in last else ()):
            if until:
                war[at // count] = war[at % count] = True
        foe, edge = [0] * count, [0] * size              # the largest neighbour by land; who meets one
        for one, two, a, b, _sides in land.fronts(world, holder):
            foe[one], foe[two] = max(foe[one], heads[two]), max(foe[two], heads[one])
            edge[a] = edge[b] = 1
        feeds = [p["room"] * (1000 + t) // 1000 for p, t in zip(places, tilled)]
        full = [min(1000, m * 1000 // max(1, most)) for m, most in zip(pop, feeds)]
        empty = lambda p: (1000 - full[p]) * (MOST_TILLED - tilled[p]) // MOST_TILLED
        pins = {pin["subject"]: pin for pin in hand.pinned(KIND) if pin.get("other", "") in ("", *THINGS)}

        def work(thing: str, r: int, most: int) -> None:
            """One lot of a thing, where it is wanted most. A store leaves no mark here."""
            if thing in ("fields", "settle"):
                p = min(held[r], key=lambda p: (-empty(p) if thing == "settle" else
                                                (tilled[p] == MOST_TILLED, -full[p]), tilled[p], p))
                tilled[p] = min(MOST_TILLED, tilled[p] + n["choice_till"])
            elif thing == "walls":
                p = min(held[r], key=lambda p: (walls[p] == MOST_WALLS, -edge[p], walls[p], p))
                walls[p] = min(MOST_WALLS, walls[p] + 1)
            elif thing == "soldiers":
                called[r] = max(called[r], min(most, called[r] + max(1, heads[r] * n["choice_raise"] // 1000)))
            elif thing in WORKS:
                at = r * len(WORKS) + WORKS.index(thing)
                works[at] = min(1000, works[at] + n["choice_build"])

        for r in range(count):
            mine, need, most, pin = held[r], heads[r], heads[r] * n["choice_most"] // 1000, pins.get(realms[r])
            spare = sum(max(0, store[p] - pop[p] * n["choice_keep"] // 1000) for p in mine)
            budget = spare * n["choice_share"] // 1000
            called[r] = max(0, called[r] - sum(dead[p] for p in mine))      # last year's dead do not serve
            stay = min(called[r] - (called[r] * n["choice_home"] + 999) // 1000, most)
            called[r] = min(stay, budget * 1000 // n["choice_eats"]) if n["choice_eats"] else stay
            budget -= called[r] * n["choice_eats"] // 1000                  # those it cannot feed have gone home
            if not mine or not need or (budget <= 0 and pin is None):
                chosen[r] = -1
                continue
            ways = days[mine[0] * size:]
            left = {"fields": 1000 - sum(tilled[p] for p in mine) * 1000 // (MOST_TILLED * len(mine)),
                    "settle": max(empty(p) for p in mine),
                    "walls": 1000 - sum(walls[p] for p in mine) * 1000 // (MOST_WALLS * len(mine)),
                    "soldiers": 1000 - min(1000, called[r] * 1000 // most) if most else 0,
                    **{thing: 1000 - works[r * len(WORKS) + k] for k, thing in enumerate(WORKS)}}
            table = weigh({"food": min(1000, sum(store[p] for p in mine) * 1000 // need),
                           "crowd": min(1000, need * 1000 // max(1, sum(feeds[p] for p in mine))),
                           "threat": 1000 if war[r] else min(500, foe[r] * 250 // need),
                           "far": min(1000, 40 * max(ways[p] if ways[p] != land.FAR else 25 for p in mine)),
                           "undone": left, "budget": budget, "need": need,
                           "yard": "rung" in last and hand.last("rung")[r] >= YARD_RUNG}, leans[r], n)
            bent, was = bent_of(hand, r), THINGS[chosen[r]] if chosen[r] >= 0 else ""
            order, done = ranked(table, bent), []
            if was in order and score(table[order[0]], order[0] == bent) * 1000 <= score(
                    table[was], was == bent) * (1000 + n["choice_habit"]):
                order.insert(0, order.pop(order.index(was)))
            for thing in order:                          # down the order, a lot of each, until it is gone
                cost = price(thing, need, n)
                if cost <= budget:
                    done.append(thing)
                    budget = 0 if thing == "store" else budget - cost
                if not budget:
                    break
            first, stands = order[0] if order else "", True
            if pin is not None:                          # the DM's own word: done, though it cost too much
                first = pin.get("other") or first or was or "store"
                stands = hand.offer(KIND, realms[r], pin["line"], other=first, causes=(PIN,), rank=1)
                done = [first] + [t for t in done if t != first]
            elif first and first != was:
                causes = reasons(table, order, done, bent)["causes"]
                stands = hand.offer(KIND, realms[r], told(realms[r], first, causes), other=first, causes=causes)
            if not stands:                               # dropped: the realm keeps to what it was doing
                first = was if was in order else ""
                done = [first] if first else []
            chosen[r] = THINGS.index(first) if first else -1
            for thing in done:
                work(thing, r, most)

    return [turn.Step("choices", choose, last=last, writes=OWN)]


def made_up() -> dict:
    """The made-up land with its people grown, some lands near full and some near empty, and a store that differs."""
    world = land.made_up()
    full, larder = (900, 300, 600, 150, 750, 950, 450, 500), [700, 900, 500, 1000, 250, 600, 400, 800]
    world["people"] = [room * part // 1000 for room, part in zip(world["room"], full)]
    for p in world["provinces"]:
        p["people"] = p["room"] * full[p["realm"]] // 1000
    return {**world, "larder": larder, "reads": ("holder",)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m worldengine.choices", description="What made-up realms choose, and why.")
    parser.add_argument("--years", type=int, default=1, help="how many years of choosing to work (1)")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)
    try:
        if args.years < 1:
            raise ValueError("--years must be 1 or more")
        world = made_up()
        edges = {**land.bounds(world), **bounds(world)}
        run = turn.Run(State(0, {**land.lists(world), **lists(world)}), land.steps(world) + steps(world), args.seed,
                       numbers(), check=lambda *year: turn.judge(*year, bounds=edges))
        got = run.to(args.years).lists
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    chronicle = run.told()
    print(f"Eight made-up realms after {args.years:,} years of choosing. Free: no model is called and nothing is "
          "saved. Every number is PROVISIONAL.")
    for r, realm in enumerate(world["realms"]):
        mine = [p for p, row in enumerate(world["provinces"]) if row["realm"] == r]
        line = next((e["line"] for e in reversed(chronicle) if e["subject"] == realm), f"{realm} had nothing to spare.")
        print(f"  {line}\n    walls {[got['walls'][p] for p in mine]}, new fields {[got['tilled'][p] for p in mine]} "
              f"thousandths, {got['called'][r]:,} soldiers")
    print(f"Turns to another thing: {len(chronicle):,}. Faults the yearly checker found: {len(run.faults)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
