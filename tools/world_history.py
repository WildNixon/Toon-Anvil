#!/usr/bin/env python3
"""A made-up history for a campaign, from the world engine (worldengine/).

    python tools/world_history.py                          300 years, seed 1
    python tools/world_history.py --years 900 --seed 7
    python tools/world_history.py --realms "Vale, Marrow, Skerry"
    python tools/world_history.py --all                    the small things too
    python tools/world_history.py --land my-land.json      about your own regions (the file: tools/world_bridge.py)

Eight realms, their harvests, sicknesses, towns, houses, wars and battles, worked year by year. The same seed, years
and names give the same history on any machine. It is free: no service is asked and nothing is saved here. What it
gives is an offer. The DM keeps the lines that suit the campaign, and they go to the timeline, hidden from players.

It is an old world: at least 900 years are worked, and you get the last of them. So 300 years are the years 601 to 900
of the engine, and asking for 400 adds a century before them and changes none of them. Every asking under 900 years
takes as long as 900.

Without a land the world is the engine's made-up one: only the names of its realms are yours. With one it is your own
regions and factions (world_bridge.py). Its numbers are first guesses.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MOST_YEARS = 1600            # about eight seconds of work; more would hold a request too long
MOST_SEED = 2 ** 31 - 1
NAME_LENGTH = 40
LEAST_WORKED = 900           # a young world has no roads between its realms, no old wrongs and no war
LONGEST = 180.0              # seconds a process of its own may take; 1,600 years are about eight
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
# What the DM alone should know of: it is kept with a mark, and showing it asks first. Nothing else is secret: the
# engine's own `fit` says which lines name a family, and that is no secret.
SECRET = ("old blood returns",)
ANSWER = {"told", "faults", "check", "realms", "rules"}      # what _work() gives; of the DM's land "stands" too
_one_at_a_time = threading.Lock()     # a history is all CPU: two at once would only be two slow ones
_last: dict = {}                      # the last history made, so a second look at it costs nothing


class Refused(ValueError):
    """What was asked cannot be made. The message is one plain sentence for the DM."""


class NotMade(RuntimeError):
    """It was asked rightly and did not come. The message is one plain sentence for the DM."""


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
        if len(out) == 8:                                # at once: this runs in the server, and a list can be long
            raise Refused("The world has eight realms: give eight names at most.")
        out.append(name)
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


def make(seed=1, years=300, realms=None, small=False, apart=False, land=None, rulings=None) -> dict:
    """A history: {"seed", "years", "names", "realms", "rules", "events", "left_out", "faults", "check"}.

    An event is {"year", "at", "rank", "kind", "about", "subject", "other", "secret", "line", "causes"}. `year` is
    counted within the years asked for, from 1, and `at` is the engine's own year: with the kind, the subject and the
    other side it says which event this is, whatever is asked for next. Rank 1 is the rare and the great, 2 what a
    chronicler would write down, 3 the small things of a year, which are left out unless `small`. `left_out` is how
    many those were. `names` are the DM's own and `rules` is the name of the engine's rules. `faults` is how many
    times the engine's own yearly checker found the world unsound: it should be 0, and the screen says so when it is
    not. With `apart` the work is done in a process of its own, so that a server goes on answering.

    `land` is the DM's own regions and factions (world_bridge.py), in place of the made-up realms and of `realms`. The
    answer then has "mine": True, "land": a mark of what was sent without its names, and no "names"; the subject and
    the other side of an event are ids of the DM's places and powers, where they are one. Each event has two more: "who",
    the ids of everybody its line names, and "says", a mark of what it says whatever they are called; a war that is on
    in the last year has "today": True. "stands" is how things are in that year, in six lines at most: {"kind", "line",
    "who", "at", "year"}, the last two since when, or None. A battle has "told", a few sentences about it. "towns" is the
    chief town of each region as it is in that year (world_bridge.py, _towns).

    `rulings` is what the DM struck and stated of such a history (world_bridge.py, checked_rulings). The years after
    follow from it, and "ruled" says of each if it fits this land: {"id", "fits", "why"}. A war that was stated has
    "stated": True. "quiet" names the events that were left out, [at, kind, subject, other, says], so that a line kept
    of one of them is not taken for one that is gone."""
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= MOST_SEED:
        raise Refused(f"The seed is a whole number from 0 to {MOST_SEED:,}.")
    if isinstance(years, bool) or not isinstance(years, int) or not 1 <= years <= MOST_YEARS:
        raise Refused(f"A history runs from 1 to {MOST_YEARS:,} years.")
    if land is not None:
        import world_bridge
        try:
            land, rulings = world_bridge.checked(land), world_bridge.checked_rulings(rulings)
        except ValueError as e:                          # one plain sentence for the DM
            raise Refused(str(e)) from None
    names = clean_names(realms) if land is None else []
    worked = max(LEAST_WORKED, years)
    before = worked - years
    ruled = [] if land is None else rulings
    key = (seed, worked, tuple(names), json.dumps(land), json.dumps(ruled))
    asked = (seed, worked, names, *([] if land is None else [land]), *([ruled] if ruled else []))
    with _one_at_a_time:
        if _last.get("key") != key:
            _last.clear()
            _last.update((_work_apart if apart else _work)(*asked), key=key)
        last = dict(_last)
    told = [{"year": e["at"] - before, **e} for e in last["told"] if e["at"] > before]
    events = [e for e in told if small or e["rank"] <= 2]
    mine = {} if land is None else {"mine": True, "land": world_bridge.mark_of(land),
                                    "stands": [{**s, "year": None if s["at"] is None else s["at"] - before} for s in last["stands"]],
                                    "ruled": last["ruled"], "towns": last["towns"],
                                    "quiet": [] if small else [[e[k] for k in ("at", "kind", "subject", "other", "says")] for e in told if e["rank"] > 2]}
    return {"seed": seed, "years": years, "names": names, "realms": last["realms"], "rules": last["rules"],
            "events": events, "left_out": len(told) - len(events), "faults": last["faults"], "check": last["check"],
            **mine}


def _work(seed: int, years: int, names: list[str], land: dict | None = None, ruled: list | None = None) -> dict:
    if land is not None:
        import world_bridge
        try:
            made = world_bridge.work(seed, years, land, ruled)
        except ValueError as e:                          # the land was checked: this is ours, and names the DM cannot know
            raise NotMade("The history of these regions could not be finished. The window of the server says why.") from e
        return {**made, "told": _told(made["told"])}
    from worldengine import history
    from worldengine.rulings import Rulings
    parts = [name for name, _switch in history.PARTS]
    world = history.made_up(parts, seed)
    if names:
        world = _renamed(world, names)
    try:
        run = history.begin(world, parts, seed)
        run.to(years, Rulings(run.seed, run.tied["rules"], run.tied["numbers"], run.tied["map"]))
    except ValueError as e:                              # the engine's own refusal, already one plain sentence
        raise Refused(str(e)) from None
    return {"told": _told(run.told()), "faults": len(run.faults), "check": run.chain[run.state.year][:16],
            "realms": list(world["realms"]), "rules": history.RULES}


def _told(events: list[dict]) -> list[dict]:
    return [{"at": e["year"], "rank": e["rank"], "kind": e["kind"], "about": ABOUT.get(e["kind"], "realm"),
             "subject": e["subject"], "other": e["other"], "secret": e["kind"] in SECRET,
             "line": e["line"], "causes": list(e["causes"]), **{k: e[k] for k in ("who", "says", "today", "stated", "told") if k in e}} for e in events]


# --------------------------------------------------------------------------
# in a process of its own
# --------------------------------------------------------------------------


def _start() -> subprocess.Popen:
    """Another Python like this one, behind everything else the computer does. As in pdf_guard.py: in a private copy
    on Windows, python.exe only starts the real one, and it is the real one that has to be stopped."""
    exe, env = sys.executable, None
    if not exe:
        raise OSError("this Python does not know where it is")
    base = getattr(sys, "_base_executable", exe)
    if sys.platform == "win32" and base and base != exe:
        exe, env = base, {**os.environ, "__PYVENV_LAUNCHER__": exe}
    flags = [f for f, on in (("-S", sys.flags.no_site), ("-E", sys.flags.ignore_environment)) if on]
    return subprocess.Popen([exe, *flags, str(Path(__file__).resolve()), "--work"], env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE,             # its errors go to the server's own window
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                            | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))


def _work_apart(*asked) -> dict:
    """_work() in a second process. In the server's own, a long history makes every phone wait. Its stdin stays open
    while this server lives: when that ends, however it ends, the other side hears it and ends too."""
    try:
        proc = _start()
    except OSError:                                      # no second process here: slower for the phones, but it comes
        return _work(*asked)
    late = threading.Event()

    def stop():
        late.set()
        proc.kill()
    clock = threading.Timer(LONGEST, stop)
    clock.daemon = True
    clock.start()
    try:
        # Only ASCII goes over, so no computer's own alphabet can spoil a name.
        proc.stdin.write(json.dumps(asked).encode("ascii") + b"\n")
        proc.stdin.flush()
        said = json.loads(proc.stdout.read())
        if not isinstance(said, dict) or not ("refused" in said or ANSWER <= set(said) and isinstance(said["told"], list)):
            raise ValueError("not an answer")
    except (OSError, ValueError) as e:
        if late.is_set():
            raise NotMade("The history took too long on this computer and was stopped. Ask for fewer years.") from None
        try:
            code = proc.wait(2)
        except subprocess.TimeoutExpired:
            code = "none yet"
        print(f"  a world's history was not made: {type(e).__name__}: {e}. Exit code of its process: {code}", file=sys.stderr)
        raise NotMade("The history could not be finished: its work ended too early. Try again. If it happens each time, "
                      "the window of the server says why.") from None
    finally:
        clock.cancel()
        proc.kill()                                      # it has answered, or it never will
        for end in (proc.stdin, proc.stdout):
            try:
                end.close()
            except OSError:
                pass
        proc.wait()
    if "refused" in said:
        raise Refused(said["refused"])
    return said


def _other_side() -> None:
    """What _start() starts: one question on stdin, one answer on stdout."""
    try:
        os.nice(10)                                      # Windows has no such thing, and was told at the start
    except (AttributeError, OSError):
        pass
    asked = b""
    while not asked.endswith(b"\n"):
        more = os.read(0, 65536)
        if not more:
            os._exit(3)
        asked += more

    def leave_with_the_server():
        while os.read(0, 1):
            pass
        os._exit(3)
    threading.Thread(target=leave_with_the_server, daemon=True).start()
    try:
        said = _work(*json.loads(asked))
    except Refused as e:
        said = {"refused": str(e)}
    sys.stdout.buffer.write(json.dumps(said).encode("ascii"))
    sys.stdout.buffer.flush()
    os._exit(0)


def main(argv=None) -> int:
    if (sys.argv[1:] if argv is None else argv) == ["--work"]:
        _other_side()
    ap = argparse.ArgumentParser(description="A made-up history for a campaign. Free: nothing is asked of any service.")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--years", type=int, default=300)
    ap.add_argument("--realms", default="", help="your names for the realms, with commas between (eight at most)")
    ap.add_argument("--land", default="", help="a JSON file with your own regions and factions, in place of the made-up realms")
    ap.add_argument("--all", action="store_true", help="the small things of each year too")
    ap.add_argument("--json", action="store_true", help="print it as JSON")
    a = ap.parse_args(argv)
    try:
        land = json.loads(Path(a.land).read_text(encoding="utf-8-sig")) if a.land else None
        got = make(a.seed, a.years, a.realms, a.all, land=land)
    except (OSError, ValueError) as e:
        if isinstance(e, Refused):
            print(e, file=sys.stderr)
        else:
            print(f"The file {a.land} cannot be read as a land: {e}", file=sys.stderr)
        return 2
    if hasattr(sys.stdout, "reconfigure"):               # a name may hold a letter that a Windows window cannot write
        sys.stdout.reconfigure(errors="replace")
    if a.json:
        print(json.dumps(got, indent=1))
        return 0
    print(f"{a.years:,} years of {', '.join(got['realms'])}. Seed {a.seed}.\n")
    for e in got["events"]:
        print(f"  Year {e['year']}: {e['line']}")
    print(f"\n{len(got['events']):,} lines; {got['left_out']:,} small ones left out. "
          f"Faults the yearly checker found: {got['faults']}. Check code {got['check']}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
