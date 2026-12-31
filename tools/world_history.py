#!/usr/bin/env python3
"""A made-up history for a campaign, from the world engine (worldengine/).

    python tools/world_history.py                          300 years, seed 1
    python tools/world_history.py --years 900 --seed 7
    python tools/world_history.py --realms "Vale, Marrow, Skerry"
    python tools/world_history.py --all                    the small things too

Eight realms, their harvests, sicknesses, towns, houses, wars and battles, worked year by year. The same seed, years
and names give the same history on any machine. It is free: no service is asked and nothing is saved. What it gives
is an offer. The DM keeps the lines that suit the campaign, and they go to the timeline, hidden from players.

The world is the engine's made-up one: only the names of its realms are yours. Its numbers are first guesses.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MOST_YEARS = 1600            # about eight seconds of work; more would hold a request too long
MOST_SEED = 2 ** 31 - 1
NAME_LENGTH = 40
# What a line is about, for the screen's filter. A kind that is not here is "realm".
ABOUT = {
    "war": "war", "peace": "war", "battle": "war", "siege": "war", "retreat": "war", "claim pressed": "war",
    "taking": "war",
    "failed harvest": "land", "hunger": "land", "sickness": "land", "dust surge": "land", "great gathering": "land",
    "food from abroad": "land", "ships lost": "land",
    "marriage": "house", "head falls": "house", "head ends": "house", "house in trust": "house",
    "house thins": "house", "house ends": "house", "house rises": "house", "seat passes": "house",
    "old blood returns": "house", "why a head fell": "house",
}
_one_at_a_time = threading.Lock()     # a history is all CPU: two at once would only be two slow ones
_last: dict = {}                      # the last history made, so a second look at it costs nothing


class Refused(ValueError):
    """What was asked cannot be made. The message is one plain sentence for the DM."""


def clean_names(names) -> list[str]:
    """The DM's names for the realms: up to eight, each in words. The engine tells an event in a sentence with no
    number in it, so a name with a digit is refused here, by name, before any year is worked."""
    if names is None:
        return []
    if isinstance(names, str):
        names = re.split(r"[,\n]", names)
    if not isinstance(names, (list, tuple)):
        raise Refused("The names of the realms must be a list of names.")
    out = []
    for raw in names:
        if not isinstance(raw, str):
            raise Refused("Each realm's name must be written in words.")
        name = " ".join(raw.split())
        if not name:
            continue
        if len(name) > NAME_LENGTH:
            raise Refused(f"A realm's name can be {NAME_LENGTH} letters at most: \"{name[:NAME_LENGTH]}...\" is longer.")
        if any(ch.isdigit() for ch in name):
            raise Refused(f"A realm's name cannot hold a number: \"{name}\". Write it in words.")
        if ":" in name or any(ord(ch) < 32 for ch in name):
            raise Refused(f"A realm's name cannot hold a colon: \"{name}\".")
        if name.lower() in (n.lower() for n in out):
            raise Refused(f"Two realms cannot share a name: \"{name}\".")
        out.append(name)
    if len(out) > 8:
        raise Refused(f"The world has eight realms: {len(out)} names are too many.")
    return out


def _renamed(world: dict, names: list[str]) -> dict:
    """The made-up world with the DM's names on its first realms. A realm's name is also the start of its provinces'
    names and, in small letters, part of what names its houses and seats."""
    old = list(world["realms"])
    taken = {n.lower() for n in names}
    for i, name in enumerate(old):                       # a name of the DM's may be one the engine uses elsewhere
        if i >= len(names) and name.lower() in taken:
            raise Refused(f"\"{name}\" is already the name of another realm of this world. Give that realm a name too, "
                          "or choose another.")
    swap = dict(zip(old, names))
    low = {a.lower(): b.lower() for a, b in swap.items()}

    def word(s: str) -> str:
        if s in swap:
            return swap[s]
        head, sep, rest = s.partition(" ")
        if sep and head in swap:
            return swap[head] + " " + rest
        parts = s.split(":")
        if len(parts) >= 3 and parts[0] in ("house", "head", "seat") and parts[1] in low:
            parts[1] = low[parts[1]]
            return ":".join(parts)
        return s

    def walk(x):
        if isinstance(x, str):
            return word(x)
        if isinstance(x, dict):
            return {word(k) if isinstance(k, str) else k: walk(v) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v) for v in x]
        if isinstance(x, tuple):
            return tuple(walk(v) for v in x)
        return x
    return walk(world)


def make(seed=1, years=300, realms=None, small=False) -> dict:
    """A history: {"seed", "years", "realms", "events", "left_out", "faults", "check"}.

    An event is {"year", "rank", "kind", "about", "line", "causes"}. Rank 1 is the rare and the great, 2 what a
    chronicler would write down, 3 the small things of a year, which are left out unless `small`. `left_out` is how
    many those were. `faults` is how many times the engine's own yearly checker found the world unsound: it should be
    0, and the screen says so when it is not."""
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= MOST_SEED:
        raise Refused(f"The seed is a whole number from 0 to {MOST_SEED:,}.")
    if isinstance(years, bool) or not isinstance(years, int) or not 1 <= years <= MOST_YEARS:
        raise Refused(f"A history runs from 1 to {MOST_YEARS:,} years.")
    names = clean_names(realms)
    key = (seed, years, tuple(names))
    with _one_at_a_time:
        if _last.get("key") != key:
            _last.clear()
            _last.update(key=key, **_work(seed, years, names))
        told, faults, check, world_realms = (_last[k] for k in ("told", "faults", "check", "realms"))
    events = [e for e in told if small or e["rank"] <= 2]
    return {"seed": seed, "years": years, "realms": world_realms, "events": events,
            "left_out": len(told) - len(events), "faults": faults, "check": check}


def _work(seed: int, years: int, names: list[str]) -> dict:
    from worldengine import history
    from worldengine.rulings import Rulings
    parts = [name for name, _switch in history.PARTS]
    world = history.made_up(parts)
    if names:
        world = _renamed(world, names)
    try:
        run = history.begin(world, parts, seed)
        run.to(years, Rulings(run.seed, run.tied["rules"], run.tied["numbers"], run.tied["map"]))
    except ValueError as e:                              # the engine's own refusal, already one plain sentence
        raise Refused(str(e)) from None
    told = [{"year": e["year"], "rank": e["rank"], "kind": e["kind"], "about": ABOUT.get(e["kind"], "realm"),
             "line": e["line"], "causes": list(e["causes"])} for e in run.told()]
    return {"told": told, "faults": len(run.faults), "check": run.chain[run.state.year][:16],
            "realms": list(world["realms"])}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="A made-up history for a campaign. Free: nothing is asked of any service.")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--years", type=int, default=300)
    ap.add_argument("--realms", default="", help="your names for the realms, with commas between (eight at most)")
    ap.add_argument("--all", action="store_true", help="the small things of each year too")
    ap.add_argument("--json", action="store_true", help="print it as JSON")
    a = ap.parse_args(argv)
    try:
        got = make(a.seed, a.years, a.realms, a.all)
    except Refused as e:
        print(e, file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(got, ensure_ascii=False, indent=1))
        return 0
    print(f"{a.years:,} years of {', '.join(got['realms'])}. Seed {a.seed}.\n")
    for e in got["events"]:
        print(f"  Year {e['year']}: {e['line']}")
    print(f"\n{len(got['events']):,} lines; {got['left_out']:,} small ones left out. "
          f"Faults the yearly checker found: {got['faults']}. Check code {got['check']}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
