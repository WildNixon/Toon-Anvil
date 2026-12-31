"""The age on the yearly turn: the years after the founding, and the peoples' climb to the great ships.

The made-up setting it works: a river ship keeps to its river and a great ship sails anywhere; a great ship is built
from what is delved at the Waste and then refined; refining is a craft, and the great shipyard a craft on top of the
colonial era; whoever holds the Waste routes holds the great ships; a beaten people keeps its ships at sea for a
generation; a lesser craft that needs no Waste can be found, rarer and more dangerous.

What is here. Each realm climbs a ladder: alone, river ships, delvers, colonial, refining, yard. A rung needs years
on the rung below (fewer for a leader, fewer again when a realm it can reach already holds the rung), people enough,
and for delving and refining a Waste route held by the realm itself. A realm with no route can rise to colonial, then
buy ships from a yard it can reach, or find the lesser craft. A realm that loses its last route sails on for a
generation and is then laid up. Who can reach whom is worked each year: by a shared river once both sail, and
anywhere once either has great ships. Every rung, route and fleet is an offered event, which the DM keeps or drops.

  python -m worldengine.age                 a made-up world of eight realms, 1,600 years, with houses and relations joined
  python -m worldengine.age --alone         the ladder by itself
  python -m worldengine.age --years 900

It prints the year each step of the climb fell beside the year proposed for it, and how things stand in the window.
What it does not do: it reads no map; its world is made up; the dangers of the lesser craft, storms and the cost of
far sailing are not built. Every number is PROVISIONAL (config/world_age.json)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import ROOT, chance, events, houses, relations, turn
from .state import State

FILE = "config/world_age.json"
SWITCH = "world_age"
RUNGS = ("alone", "river ships", "delvers", "colonial", "refining", "yard")
KINDS = (None, "ships", "delvers", "colonial", "refining", "yard")
PIN = "the DM's pin"
SAID = (None, "{a} learned to sail the rivers.", "Crews of {a} began to delve the Waste.",
        "{a} came into its colonial age, with shared ventures and true charts.",
        "{a} learned to refine what the Waste gives.", "{a} raised its first great shipyard.")
DEFAULTS = {"years": 1600, "opening": 500, "spread": 30, "window_from": 860, "window_to": 900,
            "want_delvers": 600, "want_colonial": 750, "want_refining": 800, "want_yard": 850, "want_crossing": 900,
            "wait_delvers": 165, "wait_colonial": 250, "wait_refining": 84, "wait_yard": 84, "lead": 600, "learn": 500,
            "need_delvers": 20000, "need_colonial": 60000, "need_refining": 80000, "need_yard": 100000,
            "partners": 2, "grow": 12, "plague_years": 80, "plague_odds": 22, "plague_loss": 150,
            "buy_wait": 50, "crossing_share": 750, "generation": 25, "lesser_odds": 4}
LIMITS = {**{k: (0, 5000) for k in DEFAULTS if k.startswith(("want_", "wait_", "window_"))},
          **{k: (0, 10 ** 9) for k in DEFAULTS if k.startswith("need_")},
          "years": (1, 5000), "opening": (0, 5000), "spread": (1, 500), "lead": (1, 1000), "learn": (1, 1000),
          "partners": (0, 100), "grow": (0, 200), "plague_years": (0, 5000), "plague_odds": (0, 1000),
          "plague_loss": (0, 900), "buy_wait": (0, 1000), "crossing_share": (1, 1000), "generation": (0, 1000),
          "lesser_odds": (0, 1000)}
WANTS = ("want_delvers", "want_colonial", "want_refining", "want_yard", "want_crossing")


def on(root: Path = ROOT) -> bool:
    return turn.on(root, SWITCH)


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The age's numbers: the defaults, the file laid over them, then `over`. Each refusal is one plain line."""
    path = Path(root, FILE)
    return _sound(turn.laid(path, DEFAULTS, over), path.name)


def _sound(out: dict, name: str) -> dict:
    """The numbers, checked: each refusal is one plain line that names where they came from and the key."""
    turn.limited(out, LIMITS, name)
    if not out["opening"] < out["years"]:
        raise ValueError(f"{name}: opening must be a year before the last year of the age (years)")
    if not out["opening"] <= out["window_from"] <= out["window_to"] <= out["years"]:
        raise ValueError(f"{name}: the window must run from window_from to window_to, after the opening and "
                         "within the age")
    wants = [out[k] for k in WANTS]
    if wants != sorted(wants) or wants[0] < out["opening"] or wants[-1] > out["years"]:
        raise ValueError(f"{name}: the proposed years (want_delvers, want_colonial, want_refining, want_yard, "
                         "want_crossing) must come in that order, after the opening and within the age")
    return out


def check(world: dict) -> dict:
    """A made-up world, checked: `realms` (names with no number in them), `people` and `room` (one figure a realm),
    `rivers` (pairs of realms one river joins), `routes` (each a name and the realms whose rivers reach it),
    `leaders` (the realms that climb first)."""
    realms = world.get("realms")
    if not isinstance(realms, list) or not realms or len(set(realms)) != len(realms) or any(
            not isinstance(r, str) or not r.strip() or any(ch.isdigit() for ch in r) for r in realms):
        raise ValueError("a world needs realms: different names, in words, with no number in them")
    count = len(realms)
    for key in ("people", "room"):
        values = world.get(key)
        if not isinstance(values, list) or len(values) != count or any(not turn.whole(v) or v < 0 for v in values):
            raise ValueError(f"{key} must be one whole number, 0 or more, for each of the {count} realms")
    if any(p > r for p, r in zip(world["people"], world["room"])):
        raise ValueError("no realm may start with more people than it has room for")
    inside = lambda i: turn.whole(i) and 0 <= i < count
    for pair in world.get("rivers", []):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or not all(inside(i) for i in pair) or pair[0] == pair[1]:
            raise ValueError("a river joins two different realms, each given by its place in the list")
    names = []
    for route in world.get("routes", []):
        if (not isinstance(route, dict) or not isinstance(route.get("name"), str) or not route["name"].strip()
                or any(ch.isdigit() for ch in route["name"]) or not isinstance(route.get("reach"), list)
                or not all(inside(i) for i in route["reach"])):
            raise ValueError("a Waste route needs a name in words and the realms whose rivers reach it")
        names.append(route["name"])
    if len(set(names)) != len(names):
        raise ValueError("two Waste routes share a name")
    if not all(inside(i) for i in world.get("leaders", [])):
        raise ValueError("a leader is a realm, given by its place in the list")
    return world


def lists(world: dict) -> dict:
    """The age's own lists at the founding. `contact` is realms by realms, row after row: 1 where the row's realm
    can reach the column's. `route` holds each Waste route's holder, or -1. `afloat` is the last year a realm that has
    lost its routes still has its great ships. `joined_up` is 1 once great ships join the peoples."""
    count = len(check(world)["realms"])
    return {"people": list(world["people"]), "room": list(world["room"]), "rung": [0] * count, "since": [0] * count,
            "met": [-1] * count, "contact": [0] * (count * count), "seagoing": [0] * count, "lesser": [0] * count,
            "route": [-1] * len(world.get("routes", [])), "afloat": [-1] * count, "joined_up": [0]}


def bounds(world: dict) -> dict:
    """The least and most each number may be, for the yearly checker (turn.judge)."""
    routes, late = len(world.get("routes", [])), 2 ** 40
    return {"people": (0, max(world["room"])), "rung": (0, 5), "since": (0, late), "met": (-1, late), "contact": (0, 1),
            "seagoing": (0, 2), "lesser": (0, 1), "route": (-1, len(world["realms"]) - 1 if routes else -1),
            "afloat": (-1, late), "joined_up": (0, 1)}


def _saying(hand, kinds: tuple) -> tuple:
    """The DM's pins of these kinds this year by kind and subject, and an offer that tells a pinned event in the
    DM's own words, with the pin as its cause."""
    pins = {(kind, p["subject"]): p for kind in kinds for p in hand.pinned(kind)}

    def say(kind: str, subject: str, line: str, **more) -> bool:
        pin = pins.get((kind, subject))
        if pin is not None:
            line, more = pin["line"], {"other": pin.get("other") or more.get("other", ""), "causes": (PIN,), "rank": 1}
        return hand.offer(kind, subject, line, **more)
    return pins, say


def steps(world: dict) -> list:
    check(world)
    realms, routes = world["realms"], world.get("routes", [])
    count, leaders = len(realms), set(world.get("leaders", []))
    joined = {(min(a, b), max(a, b)) for a, b in world.get("rivers", [])}
    sails = sorted({i for pair in sorted(joined) for i in pair})

    def people(hand):
        """Slow growth toward what the land can feed; in the years after a realm's first contact, sickness."""
        _sound({key: hand.number(key) for key in DEFAULTS}, "a ruling on the numbers of the age")    # for every step
        now, room, met = hand.write("people"), hand.last("room"), hand.last("met")
        pins, say = _saying(hand, ("sickness",))
        for i, was in enumerate(hand.last("people")):
            now[i] = was + (was * (room[i] - was) // room[i] * hand.number("grow") // 1000 if room[i] else 0)
            if ("sickness", realms[i]) in pins or (
                    0 <= met[i] and hand.year <= met[i] + hand.number("plague_years") and hand.under(
                        "sickness", realms[i], odds=hand.number("plague_odds"), out_of=1000)):
                if say("sickness", realms[i], f"A sickness the ships brought went through {realms[i]}.",
                       causes=("first contact",), rank=3):
                    now[i] -= now[i] * hand.number("plague_loss") // 1000

    def ladder(hand):
        year = hand.year
        rung, since, seagoing, lesser = hand.write("rung"), hand.write("since"), hand.write("seagoing"), hand.write("lesser")
        route, afloat, joined_up = hand.write("route"), hand.write("afloat"), hand.write("joined_up")
        was, heads, reach = hand.last("rung"), hand.last("people"), hand.last("contact")
        knows = lambda i, j: reach[i * count + j] == 1
        holds = lambda i: any(h == i for h in route)
        fell = set()                                     # laid up this year by the engine: no buying before the next
        pins, say = _saying(hand, (*KINDS[1:], "laid up", "fleet", "lesser craft", "crossing"))

        def rise(i: int, to: int, why: tuple) -> None:
            if say(KINDS[to], realms[i], SAID[to].format(a=realms[i]), causes=why, rank=1 if to == 5 else 2):
                rung[i], since[i] = to, year

        def take(i: int) -> bool:
            """A Waste route of the realm's own: the first in reach that nobody holds."""
            k = next((k for k, r in enumerate(routes) if route[k] < 0 and i in r["reach"]), None)
            if k is None or not hand.offer("route", routes[k]["name"], f"{realms[i]} took up the {routes[k]['name']}.",
                                           other=realms[i], causes=("nobody held it",), rank=2):
                return False
            route[k] = i
            return True

        def loses(i: int) -> None:
            if not holds(i):
                afloat[i] = year + hand.number("generation")

        for kind in ("route lost", "route"):             # the DM's pins on the routes first
            for pin in hand.pinned(kind):
                k = next((k for k, r in enumerate(routes) if r["name"] == pin["subject"]), None)
                other = pin.get("other", "")
                if k is None or other not in (realms if kind == "route" else () if route[k] < 0
                                              else ("", realms[route[k]])):
                    continue                             # it cannot be made to happen: the year's notes say so
                to = -1 if kind == "route lost" else realms.index(other)
                if hand.offer(kind, pin["subject"], pin["line"], other=realms[route[k] if to < 0 else to],
                              causes=(PIN,), rank=1):
                    loser, route[k] = route[k], to
                    if loser >= 0:
                        loses(loser)
        for i in range(count):
            asked = [to for to in range(rung[i] + 1, 6) if (KINDS[to], realms[i]) in pins]
            for to in asked:                             # a pinned rung stands, and takes a route as any other does
                if to in (2, 4, 5) and not holds(i) and (to < 5 or year > afloat[i]) and not take(i) and afloat[i] < year:
                    afloat[i] = -1                        # none to be had: no route was lost, so nothing grounds it
                rise(i, to, (PIN,))
            if asked:
                continue
            to = rung[i] + 1
            if (("laid up", realms[i]) in pins and (rung[i] >= 4 or seagoing[i] == 2)) or (
                    rung[i] >= 4 and not holds(i) and 0 <= afloat[i] < year):    # the routes gone, the generation spent
                if say("laid up", realms[i], f"{realms[i]} could keep its great ships at sea no longer.",
                       causes=("the Waste routes lost",), rank=1):
                    if rung[i] >= 4:
                        rung[i], since[i] = 3, year
                    seagoing[i] = lesser[i]
                    fell.add(i)
                continue
            if to == 1:
                if i in sails and year >= hand.number("opening") + chance.pick(
                        hand.seed, "opening", realms[i], of=hand.number("spread")):
                    rise(i, 1, ("the opening of the rivers",))
                continue
            if to > 5:
                continue
            free = any(route[k] < 0 and i in r["reach"] for k, r in enumerate(routes))
            skip = to == 2 and not holds(i) and not free     # no route to be had: straight on toward colonial
            to = 3 if skip else to
            ahead = [realms[j] for j in range(count) if j != i and knows(i, j) and was[j] >= to]
            wait = hand.number(("wait_delvers", "wait_colonial", "wait_refining", "wait_yard")[to - 2])
            wait += hand.number("wait_delvers") if skip else 0
            wait = wait * (hand.number("lead") if i in leaders else 1000) // 1000
            wait = wait * (hand.number("learn") if ahead else 1000) // 1000
            need = hand.number(("need_delvers", "need_colonial", "need_refining", "need_yard")[to - 2])
            if year - since[i] < wait or heads[i] < need:
                continue
            why = ("learned from " + ahead[0],) if ahead else ("its own craft",)
            if to == 3 and sum(knows(i, j) for j in range(count)) < hand.number("partners"):
                continue
            if to in (2, 4) and not holds(i) and (to == 4 or not take(i)):
                continue                                 # delving and refining need a Waste route of the realm's own
            rise(i, to, why)
        for i in range(count):
            name = realms[i]
            seller = [realms[j] for j in range(count) if knows(i, j) and was[j] == 5
                      and year - hand.last("since")[j] >= hand.number("buy_wait")] if seagoing[i] == 0 else []
            # Whether it could come by great ships without a pin. Any grounding holds for its year against buying
            #; one the engine offers leaves the lesser craft open, which is found (PROVISIONAL).
            may = seagoing[i] == 0 and 1 <= rung[i] < 5 and ("laid up", name) not in pins
            if rung[i] == 5:
                seagoing[i] = 2
            elif (seagoing[i] < 2 and ("fleet", name) in pins) or (may and seller and i not in fell):
                if say("fleet", name, f"{name} bought its first great ships.", other=(seller or [""])[0],
                       causes=("ships bought from " + (seller or [""])[0],), rank=2):
                    seagoing[i] = 2
            if (not lesser[i] and ("lesser craft", name) in pins) or (
                    may and not seller and rung[i] >= 3 and not holds(i) and seagoing[i] == 0
                    and hand.under("lesser", name, odds=hand.number("lesser_odds"), out_of=1000)):
                if say("lesser craft", name, f"{name} found a lesser craft that needs no Waste.",
                       causes=("no reach to the Waste",), rank=1):
                    seagoing[i], lesser[i] = max(seagoing[i], 1), 1
        if not joined_up[0] and (("crossing", "the peoples") in pins or sum(1 for f in seagoing if f) * 1000
                             >= hand.number("crossing_share") * count):
            if say("crossing", "the peoples", "Great ships now join the peoples to each other.",
                   causes=("yards and bought fleets",), rank=1):
                joined_up[0] = 1

    def contact(hand):
        """Who can reach whom this year: by a shared river once both sail it, and anywhere once either has great ships."""
        reach, met, rung, seagoing = hand.write("contact"), hand.write("met"), hand.now("rung"), hand.now("seagoing")
        for i in range(count):
            for j in range(count):
                reach[i * count + j] = int(i != j and bool(
                    seagoing[i] or seagoing[j] or ((min(i, j), max(i, j)) in joined and rung[i] >= 1 and rung[j] >= 1)))
            if met[i] < 0 and any(reach[i * count:(i + 1) * count]):
                met[i] = hand.year

    return [turn.Step("people", people, last=("people", "room", "met"), writes=("people",)),
            turn.Step("ladder", ladder, last=("rung", "people", "contact", "since"),
                      writes=("rung", "since", "seagoing", "lesser", "route", "afloat", "joined_up")),
            turn.Step("contact", contact, now=("rung", "seagoing"), writes=("contact", "met"))]


def firsts(told) -> dict:
    """The first year of each link of the chain, from a run's events; a link not yet reached is left out."""
    out = {}
    for e in told:
        if e["kind"] in ("delvers", "colonial", "refining", "yard", "crossing"):
            out.setdefault(e["kind"], (e["year"], e["subject"]))
    return out


def report(told, nums: dict) -> list[str]:
    """The climb to the great ships, each link's year beside the year proposed for it."""
    got, out = firsts(told), []
    for kind in ("delvers", "colonial", "refining", "yard", "crossing"):
        want = nums["want_" + kind]
        if kind not in got:
            out.append(f"  {kind:<9} not reached in this run (proposed: about year {want})")
            continue
        year, who = got[kind]
        gap = "on the year" if year == want else f"{abs(year - want)} years {'early' if year < want else 'late'}"
        out.append(f"  {kind:<9} year {year:>5}, {who} (proposed: about year {want}; {gap})")
    return out


def standing(state: State, world: dict) -> list[str]:
    """How things stand at the end of a year: each realm's rung and people, what ships it has, and who holds each route."""
    count, routes = len(world["realms"]), world.get("routes", [])
    out = []
    for i, name in enumerate(world["realms"]):
        air = ("no great ships", "sails on the lesser craft", "sails on the true craft")[state.lists["seagoing"][i]]
        can = sum(state.lists["contact"][i * count:(i + 1) * count])
        out.append(f"  {name:<8} {RUNGS[state.lists['rung'][i]]:<13} {state.lists['people'][i]:>10,} people, {air}, "
                   f"reaches {can} of {count - 1}")
    for k, r in enumerate(routes):
        h = state.lists["route"][k]
        out.append(f"  {r['name']}: " + (f"held by {world['realms'][h]}" if h >= 0 else "held by nobody"))
    return out


def made_up() -> dict:
    """Eight made-up realms round a circle of rivers. Amber, Birch and Cedar lead; three Waste routes, each within reach of a few."""
    return {"realms": ["Amber", "Birch", "Cedar", "Dune", "Elm", "Flint", "Gorse", "Heath"],
            "people": [14000, 12000, 9000, 16000, 11000, 8000, 13000, 7000],
            "room": [900000, 700000, 500000, 1200000, 800000, 400000, 600000, 300000],
            "rivers": [(i, (i + 1) % 8) for i in range(8)] + [(0, 4), (2, 6)],
            "routes": [{"name": "Ember Passage", "reach": [0, 7]}, {"name": "Glass Run", "reach": [1, 3]},
                       {"name": "Pale Reach", "reach": [2, 6]}, {"name": "Salt Gate", "reach": [4, 5]}],
            "leaders": [0, 1, 2]}


def peopled() -> dict:
    """What the made-up world needs for houses and relations: two houses and a seat a realm, a few standing ties
    and two old wrongs carried over the founding. `shared` and `reads` tell those modules the age's lists are
    in the state."""
    realms, ways = made_up()["realms"], ("blood", "choice", "standing")
    names = ("Alder", "Bryn", "Corr", "Dace", "Esk", "Fenn", "Garr", "Hale", "Ives", "Jarl", "Kell", "Lorn", "Marr",
             "Nole", "Orr", "Pell")
    houses = [{"name": names[2 * r + k], "realm": r, "founded": 0, "span": 60 + 10 * (r % 3)}
              for r in range(len(realms)) for k in range(2)]
    seats = [{"name": "the high seat", "realm": r, "way": ways[r % 3], "holder": names[2 * r]}
             for r in range(len(realms))]
    ties = [{"kind": "rival", "a": "Amber", "b": "Birch", "since": 0}, {"kind": "claim", "a": "Cedar", "b": "Dune",
            "since": 700}, {"kind": "trade", "a": "Amber", "b": "Elm", "since": 650},
            {"kind": "bloc", "a": "Flint", "b": "Gorse", "since": 600}, {"kind": "embargo", "a": "Heath", "b": "Amber",
            "since": 820}]
    facts = [{"kind": "old wrong", "a": "Dune", "b": "Elm", "year": 0, "size": -120, "fade": 1200},
             {"kind": "old kindness", "a": "Gorse", "b": "Heath", "year": 0, "size": 80, "fade": 900}]
    return {"houses": houses, "seats": seats, "shared": ["contact"], "ties": ties, "facts": facts,
            "reads": ("contact", "people"), "opening": DEFAULTS["opening"]}


def parts(world: dict, alone: bool = False) -> list:
    """The modules joined to the age: houses and seats, and what stands between realms, each when the world gives it
    something to work on."""
    return [part for part, keys in ((houses, ("houses", "seats")), (relations, ("ties", "facts")))
            if not alone and any(key in world for key in keys)]


def joined(world: dict, alone: bool = False) -> tuple:
    """The age's lists, steps and numbers, with houses and relations joined when the world gives them something to
    work on; a mistake in what it gives them is refused in their own plain words. Their numbers are laid under the
    age's, so one base serves every step."""
    all_lists, all_steps, base = lists(world), steps(world), {}
    for part in parts(world, alone):
        all_lists.update(part.lists(world))
        all_steps += part.steps(world)
        base.update(part.numbers())
    base.update(numbers())
    return all_lists, all_steps, base


def checker(world: dict, alone: bool = False):
    """The yearly checker for an age and what is joined to it, with the bounds each gives for its own lists."""
    edges = bounds(world)
    for part in parts(world, alone):
        edges.update(part.bounds(world))
    return lambda before, after, out, rules: turn.judge(before, after, out, rules, bounds=edges)


def offered(run, base: dict) -> list[str]:
    """What the DM is told of a run: the events of the window and the sixty years before it, those kept
    as unfit too, how many small ones are left out, and every note of the run."""
    told = run.told()
    near = [{**e, "fit": True} for e in told if base["window_from"] - 60 <= e["year"] <= base["window_to"]]
    book, small = events.chronicle(near, below=2), sum(e["rank"] > 2 for e in near)
    return ([f"What was offered in the sixty years before the window and in it ({len(told):,} events in the whole "
             f"run; {small:,} small ones in these years are not shown):"]
            + (["  " + line for century in sorted(book) for line in book[century]] or ["  nothing"])
            + ["Note: " + note for year in sorted(run.notes) for note in run.notes[year]])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m worldengine.age", description="The age on a made-up world.")
    parser.add_argument("--years", type=int, default=None, help="how many years to work (the file's, if left out)")
    parser.add_argument("--seed", type=int, default=1600)
    parser.add_argument("--alone", action="store_true", help="the ladder to the great ships by itself")
    args = parser.parse_args(argv)
    try:
        world = made_up()
        if not args.alone:
            world.update(peopled())
        all_lists, all_steps, base = joined(world, args.alone)
        years = base["years"] if args.years is None else args.years
        if years < 1:
            raise ValueError("--years must be 1 or more")
        run = turn.Run(State(0, all_lists), all_steps, args.seed, base, check=checker(world, args.alone))
        at = min(base["window_to"], years)
        window = run.to(at).copy()
        run.to(years)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    told = run.told()
    print(f"A made-up world, {years:,} years from the founding. Every number is PROVISIONAL.\n")
    print("The climb to the great ships:")
    print("\n".join(report(told, base)))
    print(f"\nHow things stood at the end of year {at} (the window is {base['window_from']} to "
          f"{base['window_to']}):")
    print("\n".join(standing(window, world)))
    print("\n" + "\n".join(offered(run, base)))
    print(f"\nFaults the yearly checker found: {len(run.faults)}. Chain value at year {years}: {run.chain[years][:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
