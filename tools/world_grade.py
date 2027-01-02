#!/usr/bin/env python3
"""Grade the wars of the made-up history (worldengine/), for whoever changes the engine's rules or numbers.

    python tools/world_grade.py                        seeds 1 to 10, about a minute
    python tools/world_grade.py --from 11 --seeds 10   another ten, so that nothing is fitted to the first
    python tools/world_grade.py --json

It works the app's own world, every part of it, for 900 years, as tools/world_history.py does, and reads only what the
DM would be told. Each seed is worked twice: once as it is, for the count of the wars, and once more from year 501 with
far more wars (a number ruling on war_out_of), because a count of peaces needs many wars and a history has few.

THE FIELD is what was won in a war while it was on: one point for each battle a side had the better of, and one for each
place that opened its gates to it. The side with more points won in the field. A peace is AGAINST THE FIELD when the
side that prevailed is the other one. A war without such a side, or a peace with nothing won, says nothing.

Two realms FOUGHT when their war had a battle, a siege or a place that opened its gates. A war that was declared and ended
with none of these is counted as empty, and its pair does not count among those that fought.

Nothing is saved, nothing is asked of any service, and the server does not use this file.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from worldengine import campaign, history, land, relations      # noqa: E402
from worldengine.rulings import Rulings                         # noqa: E402

YEARS, WINDOW = 900, (601, 900)          # the panel works the early centuries and shows the last three
MANY = (501, 12)                         # from this year on every so many years have a war: nobody can meet sooner
WARS, FEWEST_SEEDS = (1, 4), 80          # wars in the window, and in how many seeds of a hundred
AGAINST, SAMPLE = 20, 60                 # peaces against the field, of a hundred, over at least so many
PAIRS = 8                                # different pairs that fought, over ten seeds (of fewer seeds, fewer)
EMPTY = 10                               # wars without a blow, of a hundred
NOTABLE = (10, 50)                       # battles told as notable, of a hundred: neither all of them nor none


def _victor(line: str, pair: tuple) -> str:
    """Who prevailed, by the sentence of a peace; "" when nothing was won."""
    for a, d in (pair, pair[::-1]):
        if line in [x.format(a=a, d=d) for x in relations.WON.values()]:
            return a
        if line == relations.PEACE[1].format(a=a, d=d):
            return d
    return ""


def wars(told: list, holder: dict) -> list[dict]:
    """Every war in what was told: who, when, what each won in the field, who prevailed. `holder` is province -> realm."""
    out, going = [], {}
    for e in told:
        pair = tuple(sorted((e["subject"], e["other"])))
        if e["kind"] == "war":
            going[pair] = {"year": e["year"], "pair": pair, "peace": None, "field": {x: 0 for x in pair}, "fights": 0,
                           "blows": 0, "victor": ""}
            out.append(going[pair])
        elif e["kind"] == "peace" and pair in going:
            going.pop(pair).update(peace=e["year"], victor=_victor(e["line"], pair))
        elif e["kind"] in ("battle", "siege", land.TAKING):
            sides = (e["other"], holder[e["subject"]])
            war = going.get(tuple(sorted(sides)))
            if war is None:
                continue
            war["fights"] += e["kind"] == "battle"
            war["blows"] += 1
            if e["kind"] == "siege":
                continue
            said = [x.format(a=sides[0], d=sides[1], p=e["subject"]) for x in campaign.FOUGHT]
            side = 0 if e["kind"] == land.TAKING else said.index(e["line"])         # a had it, d had it, nobody
            if side < 2:
                war["field"][sides[side]] += 1
    return out


def in_the_field(war: dict) -> str:
    """The side with more points in the field, or "" when neither has."""
    (a, one), (b, two) = war["field"].items()
    return a if one > two else b if two > one else ""


def work(job: tuple) -> dict:
    """One seed: the plain history, and the one with many wars."""
    seed, years, twice = job
    parts = [name for name, _switch in history.PARTS]
    started = time.process_time()
    world = history.made_up(parts, seed)
    holder = {p["name"]: world["realms"][p["realm"]] for p in world["provinces"]}
    run = history.begin(world, parts, seed)
    law = Rulings(run.seed, run.tied["rules"], run.tied["numbers"], run.tied["map"])
    run.to(years, law)
    spent = time.process_time() - started
    told, faults, chain = run.told(), len(run.faults), run.chain[years]
    shown = [e for e in told if WINDOW[0] <= e["year"] <= WINDOW[1] and e["rank"] <= 2]
    plain = wars(told, holder)
    out = {"seed": seed, "seconds": round(spent, 2), "chain": chain[:16], "faults": faults, "wars": plain,
           "window": sum(WINDOW[0] <= w["year"] <= WINDOW[1] for w in plain), "lines": len(shown),
           "again": len(shown) - len({e["line"] for e in shown}),
           "fights": {kind: [sum(e["kind"] == kind and e["rank"] == r for e in told) for r in (1, 2, 3)]
                      for kind in ("battle", "siege", land.TAKING)}}
    law.add("number", MANY[0], "a sample of many wars", "the grader", name="war_out_of", value=MANY[1])
    run.to(years, law)
    out["many"], out["faults"] = wars(run.told(), holder), faults + len(run.faults)
    if twice:
        again = history.begin(history.made_up(parts, seed), parts, seed)
        again.to(years)
        out["same"] = again.chain[years] == chain
    return out


def grade(rows: list[dict]) -> dict:
    """The measures of these seeds, and for each target whether it is met."""
    every = [w for r in rows for w in r["many"]]
    decided = [w for w in every if w["victor"] and in_the_field(w)]
    against = [w for w in decided if w["victor"] != in_the_field(w)]
    right = sum(WARS[0] <= r["window"] <= WARS[1] for r in rows)
    plain = [w for r in rows for w in r["wars"]]
    pairs, empty = {tuple(w["pair"]) for w in plain if w["blows"]}, sum(not w["blows"] for w in plain)
    notable, small = (sum(r["fights"]["battle"][k] for r in rows) for k in (1, 2))
    faults, most = sum(r["faults"] for r in rows), min(PAIRS, (PAIRS * len(rows) + 9) // 10)
    return {
        "seeds": [r["seed"] for r in rows], "pairs": sorted(" and ".join(p) for p in pairs),
        "plain": {"wars": len(plain), "empty": empty},
        "sample": {"wars": len(every), "no battle": sum(not w["fights"] for w in every),
                   "nothing won": sum(w["peace"] is not None and not w["victor"] for w in every),
                   "decided": len(decided), "against": len(against)},
        "targets": [
            {"what": f"peace against the field, {AGAINST} in a hundred or fewer", "got": f"{len(against)} of {len(decided)}",
             "pass": bool(decided) and len(against) * 100 <= AGAINST * len(decided)},
            {"what": "decided wars to count it on, " + str(SAMPLE * len(rows) // 10) + " or more", "got": str(len(decided)),
             "pass": len(decided) * 10 >= SAMPLE * len(rows)},
            {"what": f"{WARS[0]} to {WARS[1]} wars in years {WINDOW[0]} to {WINDOW[1]}, in {FEWEST_SEEDS} seeds of a hundred",
             "got": f"{right} of {len(rows)} seeds", "pass": right * 100 >= FEWEST_SEEDS * len(rows)},
            {"what": f"different pairs that fought, {most} or more", "got": str(len(pairs)), "pass": len(pairs) >= most},
            {"what": f"wars without a blow, {EMPTY} in a hundred or fewer", "got": f"{empty} of {len(plain)}",
             "pass": empty * 100 <= EMPTY * len(plain)},
            {"what": f"battles told as notable, {NOTABLE[0]} to {NOTABLE[1]} in a hundred",
             "got": f"{notable} of {notable + small}",
             "pass": NOTABLE[0] * (notable + small) <= notable * 100 <= NOTABLE[1] * (notable + small)},
            {"what": "faults, none", "got": str(faults), "pass": not faults},
            {"what": "the same seed twice is the same history", "got": "yes" if all(r.get("same", True) for r in rows) else "no",
             "pass": all(r.get("same", True) for r in rows)}]}


def measure(seeds, jobs: int = 0, years: int = YEARS) -> tuple:
    """(a row for each seed, the grade)."""
    seeds = list(seeds)
    asked = [(s, years, s == seeds[0]) for s in seeds]
    jobs = jobs or min(len(seeds), os.cpu_count() or 1)
    if jobs == 1:
        rows = [work(a) for a in asked]
    else:
        with ProcessPoolExecutor(jobs) as pool:
            rows = list(pool.map(work, asked))
    return rows, grade(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Grade the wars of the made-up history. Free, and nothing is saved.")
    ap.add_argument("--from", dest="first", type=int, default=1, help="the first seed (1)")
    ap.add_argument("--seeds", type=int, default=10, help="how many seeds, one after another (10)")
    ap.add_argument("--jobs", type=int, default=0, help="how many at once (one for each processor)")
    ap.add_argument("--json", action="store_true", help="every war and every measure, as JSON")
    a = ap.parse_args(argv)
    if a.first < 0 or a.seeds < 1 or a.jobs < 0:
        print("--from and --jobs must be 0 or more, and --seeds 1 or more", file=sys.stderr)
        return 2
    rows, got = measure(range(a.first, a.first + a.seeds), a.jobs)
    good = all(t["pass"] for t in got["targets"])
    if a.json:
        print(json.dumps({"rows": rows, "grade": got, "pass": good}, ensure_ascii=False, indent=1))
        return 0 if good else 1
    print(" seed  wars in the window  in all  empty  lines shown  said again  battles told/small  faults  seconds  check")
    for r in rows:
        _, notable, small = r["fights"]["battle"]
        print(f"{r['seed']:>5}  {r['window']:>18}  {len(r['wars']):>6}  {sum(not w['blows'] for w in r['wars']):>5}  "
              f"{r['lines']:>11}  {r['again']:>10}  "
              f"{notable:>12}/{small:<5}  {r['faults']:>6}  {r['seconds']:>7.2f}  {r['chain']}")
    s = got["sample"]
    print(f"\nWho fought: {', '.join(got['pairs']) or 'nobody'}.")
    print(f"With a war every {MANY[1]} years from year {MANY[0]}: {s['wars']} wars, {s['no battle']} without a battle, "
          f"{s['nothing won']} ended with nothing won.\n")
    for t in got["targets"]:
        print(f"  {'PASS' if t['pass'] else 'FAIL'}  {t['what']}: {t['got']}")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
