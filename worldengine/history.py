"""One history: every system of the world engine on one yearly turn, and the DM's keep or drop.

The year, in order: who holds what (the DM's keeps only), the weather, sickness, what each realm chooses, the
year's campaigns, the granary, people hex by hex, grievance, trade, towns, each realm's people added up, the climb to
the great ships and who can reach whom, houses and seats, marriages and blood, and what stands between the realms. The order is
written in PARTS. Each part has its switch in config/pipeline.json; world_turn is the master, and a part whose switch
is off is left out of the year and of the state, as if it had never been written.

  python -m worldengine.history                       the made-up world, 1,600 years, the parts that are switched on
  python -m worldengine.history --all                 every part, whatever the switches say
  python -m worldengine.history --years 900 --seed 7
  python -m worldengine.history waiting --from 860 --to 900        what waits for a keep or a drop, numbered
  python -m worldengine.history keep 3 --why "it suits the tale"   (also: drop 3) the third as `waiting` last showed it
  python -m worldengine.history lift 1 --why "I think again"       take back the first ruling, by its own number

What the DM keeps is held in out/world/rulings.jsonl, an added-to file and the saved game; waiting.json beside it
is the list last shown. Both belong to one seed, one set of numbers and parts, and one land: under others they are
refused. Free: no model is called. This world is made up."""
from __future__ import annotations

import argparse
import datetime
import json
import sys
from importlib import import_module
from pathlib import Path

from . import ROOT, age, events, hexes, land, relations, turn
from .rulings import Rulings
from .state import State

FOLDER = "out/world"
RULES = "world-history-2"                               # 2: a peace reads the war, and wars come more often
MOST = age.LIMITS["years"][1]                           # the most years one history may run
# The year's order. Each part: its module and its switch. land and the age are the ground the others stand on.
PARTS = (("weather", "world_weather"), ("sickness", "world_sickness"), ("choices", "world_choices"),
         ("campaign", "world_war"), ("granary", "world_granary"), ("sheet", "world_sheet"),
         ("grievance", "world_grievance"), ("trade", "world_trade"), ("towns", "world_towns"),
         ("houses", "world_houses"), ("kin", "world_kin"), ("relations", "world_relations"))
LEANS = {"campaign": ("relations", "granary"), "sheet": ("granary",), "grievance": ("granary",), "trade": ("granary",),
         "sickness": ("granary",), "choices": ("granary",), "towns": ("granary",), "kin": ("houses",)}
AFTER_AGE = ("houses", "kin", "relations")


def chosen(root: Path = ROOT) -> list[str]:
    """The parts that are switched on, in the year's order. None at all while world_turn or world_age is off."""
    if not turn.on(root) or not age.on(root):
        return []
    return [name for name, switch in PARTS if turn.on(root, switch)]


def able(parts) -> list[str]:
    """The parts asked for, in the year's order; a part whose ground is missing is refused by name."""
    known = [name for name, _switch in PARTS]
    for name in parts:
        if name not in known:
            raise ValueError(f"there is no part called {name}: the parts are {', '.join(known)}")
        for need in LEANS.get(name, ()):
            if need not in parts:
                raise ValueError(f"{name} needs {need}: turn on its switch, {dict(PARTS)[need]}, or turn {name} off")
    return [name for name in known if name in parts]


def made_up(parts, seed: int | None = None) -> dict:
    """The made-up world with what each part asks of a world. With a seed, who hates, claims and helps whom is drawn
    from it (relations.py `drawn`), so that another world has other enemies; with none it is as age.py wrote it."""
    world = land.made_up()
    world.update({k: v for k, v in sorted(age.peopled().items()) if k not in ("reads", "shared")})
    if seed is not None:
        of = [p["realm"] for p in world["provinces"]]
        pairs = lambda rows: sorted({(min(p), max(p)) for p in rows if p[0] != p[1]})
        touch = pairs((of[a], of[b]) for a, b, _sides, _how in world["borders"])
        rivers = [p for p in pairs(world["rivers"]) if p not in touch]
        world.update(relations.drawn(world["realms"], touch, rivers, seed, world["opening"], age.DEFAULTS["years"]))
    for name in parts:
        extra = getattr(import_module(f"{__package__}.{name}"), "extras", None)
        if extra is not None:                            # what this part needs of a world beyond the land
            world.update(extra(world))
    return world


def joined(world: dict, parts) -> tuple:
    """The lists, the steps in the year's order, the numbers, the bounds, for the parts asked for."""
    parts = able(parts)
    mods = {name: import_module(f"{__package__}.{name}") for name in parts}
    ages = age.steps(world)[1:]                          # the ladder and contact; people are counted by province below
    if "granary" not in parts:
        ages = age.steps(world)
    lists = {**age.lists(world), **land.lists(world)}
    named = sorted({*lists, *parts})
    for _ in range(2):                                   # the second time every part knows what the others hold
        world = {**world, "reads": tuple(named), "shared": ["contact"]}
        lists = {**age.lists(world), **land.lists(world)}
        for name in parts:
            for key, values in sorted(mods[name].lists(_for(name, world)).items()):
                if key in lists:
                    raise ValueError(f"{name} and another part both start the list {key}")
                lists[key] = values
        named = sorted({*lists, *parts})
    base, edges = {}, {**age.bounds(world), **land.bounds(world)}
    if "granary" in parts:                               # a realm's people is now a sum over provinces it may gain
        edges.update(mods["granary"].realm_bounds(world))
    for name in parts:
        for key, value in sorted(mods[name].numbers().items()):
            if key in base:
                raise ValueError(f"{name} and another part both have a number called {key}")
            base[key] = value
        edges.update(mods[name].bounds(_for(name, world)))
    ours = age.numbers()
    clash = sorted(set(base) & set(ours))
    if clash:
        raise ValueError(f"the age and another part both have a number called {clash[0]}")
    base.update(ours)

    def sound(hand):
        age._sound({key: hand.number(key) for key in age.DEFAULTS}, "a ruling on the numbers of the age")
    steps = [turn.Step("the age's numbers", sound)] + land.steps(world)
    for name in parts:
        if name not in AFTER_AGE:
            steps += mods[name].steps(_for(name, world))
    if "granary" in parts:
        steps.append(mods["granary"].realms(world))
    steps += ages
    for name in parts:
        if name in AFTER_AGE:
            steps += mods[name].steps(_for(name, world))
    turn.order(steps, lists)
    return lists, steps, base, edges


def _for(name: str, world: dict) -> dict:
    """The world as one part is to see it: relations refuses any shared list but those it knows."""
    return {**world, "reads": tuple(n for n in relations.READS if land.has(world, n))} if name == "relations" else world


def begin(world: dict, parts, seed: int = 1600) -> turn.Run:
    """A run ready to work, tied to what it is made of, with the yearly checker on it."""
    lists, steps, base, edges = joined(world, parts)
    whole = {**world, "reads": tuple(sorted({*lists, *parts}))}
    books = []                                           # people accounted for to the last one, by province and by hex
    if "granary" in parts:
        books.append(lambda before, after: import_module(__package__ + ".granary").ledger(whole, before, after))
    if "sheet" in parts:
        sheet = import_module(__package__ + ".sheet")
        of = sheet.ground(whole)["of"]
        books.append(lambda before, after: sheet.ledger(whole, before, after, of))

    def check(before, after, out, rules):
        found = turn.judge(before, after, out, rules, bounds=edges)
        return found + [line for book in books for line in book(before, after)]
    plain = json.dumps(world, sort_keys=True, ensure_ascii=False, default=sorted)
    tied = {"rules": RULES + " " + " ".join(able(parts)), "map": hexes.mark("land", plain),
            "numbers": hexes.mark("numbers", *[x for key in sorted(base) for x in (key, base[key])])}
    return turn.Run(State(0, lists), steps, seed, base, check=check, tied=tied)


def saved(run: turn.Run, path: Path) -> Rulings:
    """The DM's rulings for this run: read from their file, or a new empty list."""
    return Rulings.read(path) if path.exists() else Rulings(run.seed, run.tied["rules"], run.tied["numbers"],
                                                            run.tied["map"])


def waiting(run: turn.Run, rulings: Rulings, since: int, until: int) -> list[dict]:
    """The events of rank 1 and 2 in these years that no keep or pin speaks to, in the order of the years."""
    pins = rulings.rules().pins
    return [e for e in run.told() if since <= e["year"] <= until and e["rank"] <= 2
            and not any(events.meets(p, e) for p in pins.get(e["year"], ()))]


def picked(run: turn.Run, rulings: Rulings, path: Path, which) -> dict:
    """The event `waiting` last gave this number, worked again under the rulings as they are now. The numbers stay as
    the DM saw them, whatever was kept or dropped since; an event no longer there is refused."""
    try:
        seen = json.loads(path.read_text(encoding="utf-8"))
        rows = seen["rows"] if seen["tied"] == run.tied else []
    except (OSError, ValueError, KeyError, TypeError):
        rows = []
    if which is None or not 1 <= which <= len(rows):
        raise ValueError(f"name one by its number: {len(rows)} are on the list last shown for this seed and these "
                         "parts (python -m worldengine.history waiting shows it)")
    want = tuple(rows[which - 1])
    run.to(want[3], rulings)
    for e in waiting(run, rulings, want[3], want[3]):
        if events.name(e) == want:
            return e
    raise ValueError(f"number {which} on that list, in year {want[3]}, is ruled on already, or an earlier ruling has "
                     "changed the years before it: show the list again (python -m worldengine.history waiting)")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m worldengine.history", description="One history, every system joined.")
    parser.add_argument("do", nargs="?", default="run", choices=("run", "waiting", "keep", "drop", "lift"))
    parser.add_argument("which", nargs="?", type=int, help="the number `waiting` gave it, or a ruling's number to lift")
    parser.add_argument("--years", type=int, default=None)
    parser.add_argument("--seed", type=int, default=1600)
    parser.add_argument("--all", action="store_true", help="every part, whatever the switches say")
    parser.add_argument("--from", dest="since", type=int, default=None)
    parser.add_argument("--to", dest="until", type=int, default=None)
    parser.add_argument("--why", default="", help="the DM's reason, kept with the ruling")
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        parts = [name for name, _switch in PARTS] if args.all else chosen(args.root)
        if not parts:
            raise ValueError("No part of the world's history is switched on (world_turn, world_age and the others in "
                             "config/pipeline.json). Add --all to work every part all the same: it is free.")
        run = begin(made_up(parts), parts, args.seed)
        path, base = Path(args.root, FOLDER, "rulings.jsonl"), run.base
        years = base["years"] if args.years is None else args.years
        since = base["window_from"] if args.since is None else args.since
        until = max(since, base["window_to"]) if args.until is None else args.until
        if not 1 <= years <= MOST or not 0 <= since <= until <= MOST:
            raise ValueError(f"--years must be from 1 to {MOST}, and --from no later than --to, {MOST} at most")
        rulings, listed, ruled = saved(run, path), path.with_name("waiting.json"), None
        if args.do == "lift":
            ruled = rulings.add("lift", 0, args.why, datetime.date.today().isoformat(), ruling=args.which)
        elif args.do in ("keep", "drop"):
            e = picked(run, rulings, listed, args.which)
            more = {"event": e["kind"], "subject": e["subject"], "other": e["other"]}
            if args.do == "keep":
                more["line"] = e["line"]
            ruled = rulings.add(args.do, e["year"], args.why, datetime.date.today().isoformat(), **more)
        run.to(until if args.do == "waiting" else max(years, ruled["year"]) if ruled else years, rulings)
        if ruled:
            path.parent.mkdir(parents=True, exist_ok=True)
            rulings.store(path)                          # only once the years have been worked under it
            print(f"Saved in {FOLDER}/{path.name}. Git does not keep that folder: copy the file somewhere safe.\n")
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    told = run.told()
    if args.do == "waiting":
        rows = waiting(run, rulings, since, until)
        listed.parent.mkdir(parents=True, exist_ok=True)
        listed.write_text(json.dumps({"tied": run.tied, "rows": [events.name(e) for e in rows]}), encoding="utf-8")
        for n, e in enumerate(rows, 1):
            print(f"{n:>4}. Year {e['year']}: {e['line']}  (because: {', '.join(e['causes'])})")
        flags = " --all" * args.all + f" --seed {args.seed}" * (args.seed != 1600)
        print(f"Keep or drop one by its number: python -m worldengine.history keep 1 --why \"your reason\"{flags}")
        return 0
    print(f"A made-up world, {run.state.year:,} years from the founding, {len(parts)} parts joined. Every number is "
          "PROVISIONAL, and nothing here is about the DM's own map.\n")
    print("The climb to the great ships:\n" + "\n".join(age.report(told, base)))
    print(f"\nThe rare and the great, years {since} to {until}:")
    near = [{**e, "fit": True} for e in told if since <= e["year"] <= until]
    print("\n".join("  " + line for lines in events.chronicle(near, below=1).values() for line in lines)
          or "  nothing, in the years worked")
    print(f"\n{len(told):,} events in all; faults the yearly checker found: "
          f"{len(run.faults)}. Chain value: {run.chain[run.state.year][:16]} (a check code; you can ignore it)")
    for l in rulings.live():                             # each with the number `lift` takes
        print(f"  Ruling {l['n']}: {l['kind']}, year {l['year']}, "
              + (f"{l['event']} of {l['subject']}" if "event" in l else l["name"]))
    print("".join(f"  NOTE {note}\n" for y in sorted(run.notes) for note in run.notes[y]), end="")
    for _year, line in run.faults[:5]:
        print("  FAULT " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
