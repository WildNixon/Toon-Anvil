"""Sickness that travels between provinces. It is a
thing that happens and passes, not a rate: it starts by a draw, moves each year to the provinces near enough, takes a
share of the people from a table, and leaves those who had it spared for a stated time.

One draw a year for the whole world says whether a sickness starts. Every province adds its own odds to it, more where
people are crowded, hungry, under siege, or of a realm that lately met others; and the same odds say where. A sickness
is light, common or great, which is drawn at its start and goes with it. In the years after, a province where it stood
last year may give it to one that touches it, by land or sea, or that trades its food with it (at the odds sick_catch),
and to any other within sick_days by the days table (at sick_far). It crosses between two realms only when one reaches
the other. So a cut way stops it. When a realm meets others for the first time an old sickness, common among the
others, comes to it once, by its most peopled coast.

Its lists, by province: sick (years of it left, this one counted), ill (the dead of it this year: the granary takes
them off the people, this file takes nobody), sick_kind (0 none, 1 light, 2 common, 3 great, 4 old) and sick_safe (the
last year in which it is spared); by realm, sick_first (1 once first contact has brought its sickness).

Every arrival is an event of the kind "sickness" of the province it comes to, with where it came from as its cause.
When the DM drops one, that province is not struck; when the DM pins one, it is.

What it does not do: it names no real illness, it does not tell the old from the young, sickness makes nobody flee or
close a road, one sparing covers every kind, and a province has one sickness at a time. A made-up world proves nothing
about the DM's map. Whole numbers only.

  python -m worldengine.sickness                 (a made-up world; free, nothing is saved)"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import ROOT, age, chance, land, turn
from .state import State

FILE = "config/world_sickness.json"
SCALE = 100000                                           # the odds of a start are so many in this
DEFAULTS = {"sick_start": 40, "sick_crowded": 80, "sick_crowded_at": 900, "sick_hungry": 200, "sick_hungry_at": 300,
            "sick_siege": 2000, "sick_met": 60, "sick_met_years": 40, "sick_light": 40, "sick_great": 15,
            "sick_catch": 600, "sick_far": 150, "sick_days": 10, "sick_years": 2, "sick_spared": 40,
            "sick_loss_light": 8, "sick_loss_common": 30, "sick_loss_great": 120, "sick_loss_old": 60}
LIMITS = {**{key: (0, SCALE) for key in ("sick_start", "sick_crowded", "sick_hungry", "sick_siege", "sick_met")},
          "sick_crowded_at": (1, 100000), "sick_hungry_at": (0, 1000), "sick_met_years": (0, 1000),
          "sick_light": (0, 100), "sick_great": (0, 100), "sick_catch": (0, 1000), "sick_far": (0, 1000),
          "sick_days": (0, 1000), "sick_years": (1, 20), "sick_spared": (0, 1000),
          **{"sick_loss_" + key: (0, 500) for key in ("light", "common", "great", "old")}}
LISTS = ("sick", "ill", "sick_kind", "sick_safe", "sick_first")
READS = ("pop", "fare", "siege", "holder", "contact", "met", "lean_on")
KIND = "sickness"
LIGHT, COMMON, GREAT, OLD = 1, 2, 3, 4
SAID = ("", "A light sickness", "A sickness", "A great sickness", "An old sickness")
LOSS = ("", "sick_loss_light", "sick_loss_common", "sick_loss_great", "sick_loss_old")


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The numbers of sickness: the defaults, the file laid over them, then `over`. Each refusal is one plain line."""
    path = Path(root, FILE)
    return _sound(turn.laid(path, DEFAULTS, over), path.name)


def _sound(out: dict, name: str) -> dict:
    turn.limited(out, LIMITS, name)
    if out["sick_light"] + out["sick_great"] > 100:
        raise ValueError(f"{name}: sick_light and sick_great are parts of a hundred, and sum to more than a hundred")
    if not out["sick_loss_light"] <= out["sick_loss_common"] <= out["sick_loss_great"]:
        raise ValueError(f"{name}: sick_loss_light, sick_loss_common and sick_loss_great must come in that order")
    return out


def lists(world: dict) -> dict:
    size = len(land.check(world)["provinces"])
    return {"sick": [0] * size, "ill": [0] * size, "sick_kind": [0] * size, "sick_safe": [0] * size,
            "sick_first": [0] * len(world["realms"])}


def bounds(world: dict) -> dict:
    late = 2 ** 40
    return {"sick": (0, LIMITS["sick_years"][1]), "ill": (0, late), "sick_kind": (0, 4), "sick_safe": (0, late),
            "sick_first": (0, 1)}


def steps(world: dict) -> list:
    places, near, days, count = land.check(world)["provinces"], land.near(world), world["days"], len(world["realms"])
    size, names, reads = len(places), [p["name"] for p in places], tuple(n for n in READS if land.has(world, n))
    sea = {pair for a, b, _sides, how in world["borders"] if how == "sea" for pair in ((a, b), (b, a))}
    sea -= {pair for a, b, _sides, how in world["borders"] if how == "land" for pair in ((a, b), (b, a))}
    ways = [sorted(((0 if p in near[q] else 1), days[p * size + q], p) for p in range(size)
                   if p != q and (p in near[q] or days[p * size + q] != land.FAR)) for q in range(size)]
    plain = {"pop": [p["people"] for p in places], "fare": [500] * size, "siege": [0] * size,
             "holder": [p["realm"] for p in places], "contact": [1] * (count * count), "met": [-1] * count,
             "lean_on": [-1] * size}

    def sickness(hand):
        n = _sound({key: hand.number(key) for key in DEFAULTS}, "a ruling on the numbers of sickness")
        year, was, given = hand.year, hand.last("sick"), hand.last("sick_kind")
        pop, fare, siege, holder, contact, met, lean = (hand.last(r) if r in reads else plain[r] for r in READS)
        sick, ill, kind, safe, first = (hand.write(name) for name in LISTS)
        (pins, say), struck = age._saying(hand, (KIND,)), set()
        for p in range(size):
            sick[p] = max(0, was[p] - 1)
            if not sick[p]:
                kind[p] = 0

        def strike(p: int, what: int, line: str, causes: tuple, rank: int, other: str = "") -> bool:
            if not say(KIND, names[p], line, causes=causes, rank=rank, other=other):
                return False                             # dropped by the DM: this province is left as it was
            sick[p], kind[p] = n["sick_years"], what
            struck.add(p)
            safe[p] = year + n["sick_years"] - 1 + n["sick_spared"]
            return True

        def free(p: int) -> bool:
            return not sick[p] and safe[p] < year and pop[p] > 0

        for q in range(size) if any(was) else ():
            if not free(q):
                continue
            best = (0, 0, "")
            for far, gone, p in ways[q]:
                if not was[p]:
                    continue
                a, b, trade = holder[p], holder[q], lean[p] == q or lean[q] == p
                if a != b and not (contact[a * count + b] or contact[b * count + a]):
                    continue
                odds = n["sick_catch"] if trade or not far else n["sick_far"] if gone <= n["sick_days"] else 0
                if odds > best[0]:                       # the likeliest giver, the nearest first
                    best = (odds, p, "by sea" if (p, q) in sea else "along the road" if not far else
                            "with the traders" if trade else "with travellers")
            odds, p, how = best
            if odds and hand.under("catch", names[q], odds=odds, out_of=1000):
                strike(q, given[p], f"The sickness in {names[p]} came to {names[q]} {how}.",
                       (f"the sickness in {names[p]}",), 3, names[p])
        for r in range(count):
            if met[r] >= 0 and not first[r]:
                open_ = [p for p in range(size) if holder[p] == r and free(p)]
                if open_:
                    p = max(open_, key=lambda p: (places[p]["coast"], pop[p], -p))
                    first[r] = int(strike(p, OLD, f"Strangers brought an old sickness to {names[p]}, where nobody had "
                                          "had it before.", ("first contact",), 2))
        begin, where = hand.draws("start", count=2)
        push = [[(n["sick_siege"] * (siege[p] > 0), "the siege", "which lay under siege"),
                 (n["sick_hungry"] * (fare[p] < n["sick_hungry_at"]), "hunger", "where the people went hungry"),
                 (n["sick_crowded"] * (pop[p] * 1000 > places[p]["room"] * n["sick_crowded_at"]), "crowding",
                  "where too many lived too close"),
                 (n["sick_met"] * (0 <= met[holder[p]] and year <= met[holder[p]] + n["sick_met_years"]),
                  "newly met peoples", "which strangers had begun to visit")] if free(p) else [] for p in range(size)]
        odds = [n["sick_start"] + sum(t[0] for t in push[p]) if push[p] else 0 for p in range(size)]
        total = sum(odds)
        if total and begin * SCALE < min(total, SCALE) * chance.TOP:
            at, p = where * total // chance.TOP, 0
            while at >= odds[p]:
                at, p = at - odds[p], p + 1
            why = sorted((t for t in push[p] if t[0]), key=lambda t: -t[0])
            luck = hand.draws("kind", names[p])[0] * 100 // chance.TOP
            what = LIGHT if luck < n["sick_light"] else GREAT if luck >= 100 - n["sick_great"] else COMMON
            strike(p, what, f"{SAID[what]} broke out in {names[p]}, " + (why[0][2] if why else
                   "and nobody could say from where") + ".", tuple(t[1] for t in why),
                   {LIGHT: 3, GREAT: 1}.get(what, 2))
        for p in range(size):                            # last, so that a kept one comes just as the run offered it
            if (KIND, names[p]) in pins and p not in struck and pop[p]:
                strike(p, given[p] or COMMON, "", (), 1)
            ill[p] = pop[p] * n[LOSS[kind[p]]] // 1000 if sick[p] else 0

    return [turn.Step("sickness", sickness, last=(*reads, "sick", "sick_kind"), writes=LISTS)]


def made_up() -> dict:
    """The land's made-up world as it stands: its people do not change here, and nobody is hungry or besieged."""
    return land.made_up()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m worldengine.sickness", description="Sickness by itself, made up.")
    parser.add_argument("--years", type=int, default=400, help="how many years to work (400)")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)
    dead, struck = [0], [0]
    try:
        if args.years < 1:
            raise ValueError("--years must be 1 or more")
        world = made_up()
        edges = bounds(world)

        def check(before, after, out, rules):
            dead[0] += sum(after.lists["ill"])
            struck[0] += any(after.lists["sick"])
            return turn.judge(before, after, out, rules, bounds=edges)
        run = turn.Run(State(0, lists(world)), steps(world), args.seed, numbers(), check=check)
        run.to(args.years)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    print(f"Sickness by itself on a made-up world, {args.years:,} years. Free: nothing is saved. Every number is "
          "PROVISIONAL.\n")
    print("\n".join(f"  Year {e['year']}: {e['line']}" for e in run.told()) or "  No sickness came.")
    print(f"\nIt stood somewhere in {struck[0]:,} of the years, and would have taken {dead[0]:,} people in all from a "
          f"world of {sum(p['people'] for p in world['provinces']):,} (nobody is taken off here).")
    print(f"Faults the yearly checker found: {len(run.faults)}. Chain value: {run.chain[args.years][:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
