"""Grievance by province (the strategy plan's Y10): what a people holds against how it is ruled and how it lives. It is
REPORTED ONLY: no list but its own two is written, no event is offered, and nothing rises, falls or moves by it. What
is done about a grievance is the DM's.

The rule. Each cause is read each year from 0 to 1000 and has a weight of its own:
  fall      how far people fare below what they are used to       want    how far under plain subsistence they live
  stranger  the province's holder is not its first realm          arms    how many of the holder's people are called up
  siege     how long a siege there has lasted
The weights together may not pass 1000, so with the causes as they stand the grievance has one resting value inside the
scale: the sum of each weight by its reading. Each year it goes a stated share of the way there, and at least one point:
it rises under a cause, it leaks back when the cause is gone, and it can never stick at its top or drift. What people
are `used` to follows how they fare in the same way, more slowly, so a fall hurts and then becomes the way things are;
living in want never does. Soldiers called do not lower the grievance.

Its lists: `grief` and `used`, each from 0 to 1000, starting at the stated values of the numbers file. It reads this
year's fare, holder, called, siege and pop where the world has them; a cause whose list is missing is read as nothing.
A made-up world proves nothing about the DM's map. Every number is PROVISIONAL (config/world_grievance.json).

  python -m worldengine.grievance            (a made-up land with the granary, six centuries; free, nothing is saved)"""
from __future__ import annotations

from pathlib import Path

from . import ROOT, granary, land, turn
from .state import State

FILE = "config/world_grievance.json"
SWITCH = "world_grievance"
TOP = 1000
CAUSES = ("fall", "want", "stranger", "arms", "siege")
WORDS = {"fall": "they live worse than they were used to", "want": "they live in want",
         "stranger": "a realm not their own holds them", "arms": "many are called to arms",
         "siege": "they are besieged"}
GIVEN = ("fare", "holder", "called", "siege", "pop")
DEFAULTS = {"grievance_leak": 100, "grievance_fall": 300, "grievance_want": 350, "grievance_stranger": 100,
            "grievance_arms": 100, "grievance_siege": 150, "grievance_arms_full": 50, "grievance_siege_full": 180,
            "grievance_drift": 50, "grievance_start": 0, "grievance_used_start": 500}
LIMITS = {**{"grievance_" + cause: (0, TOP) for cause in CAUSES}, "grievance_leak": (1, TOP),
          "grievance_drift": (1, TOP), "grievance_arms_full": (1, TOP), "grievance_siege_full": (1, 1000),
          "grievance_start": (0, TOP), "grievance_used_start": (0, TOP)}


def on(root: Path = ROOT) -> bool:
    return turn.on(root, SWITCH)


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The defaults, the file laid over them, then `over`, all checked: each refusal is one plain line."""
    path = Path(root, FILE)
    return _sound(turn.laid(path, DEFAULTS, over), path.name)


def _sound(out: dict, name: str) -> dict:
    turn.limited(out, LIMITS, name)
    whole = sum(out["grievance_" + cause] for cause in CAUSES)
    if whole > TOP:
        raise ValueError(f"{name}: the weights grievance_{', grievance_'.join(CAUSES)} come to {whole}, past {TOP}: "
                         "a grievance would sit at its top. Lower one of them")
    return out


def toward(now: int, goal: int, share: int) -> int:
    """`share` thousandths of the way from now to goal, at least one point, and never past it."""
    step = max(1, abs(goal - now) * share // 1000) if goal != now else 0
    return now + step if goal > now else now - step


def pushes(n: dict, fare: int, used: int, stranger: bool, called: int, people: int, siege: int) -> list[tuple]:
    """What each cause adds to the resting value, as (cause, worth), in the order of CAUSES."""
    want = max(0, granary.ENOUGH - fare) * TOP // granary.ENOUGH
    arms = min(TOP, called * TOP * TOP // (people * n["grievance_arms_full"])) if people else 0
    read = (max(0, used - fare), want, TOP * stranger, arms, min(TOP, siege * TOP // n["grievance_siege_full"]))
    return [(cause, n["grievance_" + cause] * much // TOP) for cause, much in zip(CAUSES, read)]


def lists(world: dict) -> dict:
    n, size = numbers(), len(land.check(world)["provinces"])
    return {"grief": [n["grievance_start"]] * size, "used": [n["grievance_used_start"]] * size}


def bounds(world: dict) -> dict:
    return {"grief": (0, TOP), "used": (0, TOP)}


def _all(world: dict, n: dict, used: list, get) -> list[list]:
    """The causes at work in every province. `get` gives a list by name; one the world does not have is read plain."""
    places, count = world["provinces"], len(world["realms"])
    plain = {"fare": [granary.ENOUGH] * len(places), "holder": [p["realm"] for p in places], "called": [0] * count,
             "siege": [0] * len(places), "pop": [p["people"] for p in places]}
    fare, holder, called, siege, pop = (get(name) if land.has(world, name) else plain[name] for name in GIVEN)
    held = [0] * count
    for realm, many in zip(holder, pop):
        held[realm] += many
    return [pushes(n, fare[i], used[i], holder[i] != p["realm"], called[holder[i]], held[holder[i]], siege[i])
            if pop[i] else []                            # where nobody lives nobody has a grievance
            for i, p in enumerate(places)]


def steps(world: dict) -> list:
    land.check(world)

    def year(hand):
        n = _sound({key: hand.number(key) for key in DEFAULTS}, "a ruling on the numbers of grievance")
        grief, used = hand.write("grief"), hand.write("used")
        fare = hand.now("fare") if land.has(world, "fare") else [granary.ENOUGH] * len(used)
        for i, felt in enumerate(_all(world, n, used, hand.now)):
            grief[i] = toward(grief[i], sum(worth for _, worth in felt), n["grievance_leak"])
            used[i] = toward(used[i], fare[i], n["grievance_drift"])
    return [turn.Step("grievance", year, now=tuple(name for name in GIVEN if land.has(world, name)),
                      writes=("grief", "used"))]


def report(world: dict, had: dict, n: dict, most: int = 5) -> list[str]:
    """The provinces with the most to hold against their lot at the end of a year, and why, the weightiest first.
    `had` is a state's lists. A grievance whose cause is gone says so."""
    felt, out = _all(world, n, had["used"], had.__getitem__), []
    for i in sorted(range(len(felt)), key=lambda i: (-had["grief"][i], i))[:most]:
        if had["grief"][i]:
            why = [WORDS[cause] for cause, worth in sorted(felt[i], key=lambda c: (-c[1], CAUSES.index(c[0]))) if worth]
            out.append(f"{world['provinces'][i]['name']}: {had['grief'][i]} in {TOP}, for "
                       + (", and ".join(why) or "what is past and fading"))
    return out


def made_up() -> dict:
    """The granary's made-up land; `reads` names what this file finds beside its own lists there."""
    return {**granary.made_up(), "reads": ("holder", "yield", "fare", "pop")}


def _play(a, food: dict) -> None:
    n, world = numbers(), made_up()
    start, order, edges = granary.joined(world)
    edges.update(bounds(world))
    run = turn.Run(State(0, {**start, **lists(world)}), order + steps(world), a.seed, {**food, **n},
                   check=lambda before, after, out, law: turn.judge(before, after, out, law, bounds=edges))
    worst = (0, 0)
    while run.state.year < a.years:
        run.to(run.state.year + 1)
        worst = max(worst, (max(run.state.lists["grief"]), -run.state.year))
    then = run.to(max(1, -worst[1])).copy()
    run.to(a.years)
    print("Grievance in a made-up land. Free: no model is called and nothing is saved. It is reported only and moves "
          f"nothing. The switch {SWITCH} is {'on' if on() else 'off'}.")
    for title, state in (("The worst year", then), ("The last year", run.state)):
        print(f"\n{title}, year {state.year}:")
        print("\n".join("  " + line for line in report(world, state.lists, n)) or "  no grievance anywhere")
    print(f"\nThe yearly checker found {len(run.faults)} fault{'s' * (len(run.faults) != 1)} in {a.years:,} years.")
    print("Chain " + run.chain[a.years])


def main(argv=None) -> int:
    return granary.command(argv, "grievance", __doc__, (), _play)


if __name__ == "__main__":
    raise SystemExit(main())
