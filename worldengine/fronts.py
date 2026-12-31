"""A war's fronts: how many soldiers go to which border.

`split` is a pure working: soldiers in units, the fronts, a table of chances and the numbers in; the units each front
gets and a reason for each out. A front is {"worth", "foe", "feeds", "kind"}: what the ground is worth, how many units
the enemy is THOUGHT to have there (see `guess`), how many units can be fed there, and the kind of ground. A table is
filled front by front, so the split has the highest total of worth times chance there is: no stepping uphill, so no
poor answer by bad luck. Units that would add nothing are not sent, so the units sent may be fewer than there are. A
front left with nothing is given up and says why; `front_screen` leaves a least on each instead.

WINS is the chance in a thousand of beating an enemy who holds the ground, by our force in thousandths of his. It is
data, made by the battle itself (battle.py: heavy foot on both sides, twenty bands to the enemy,
one hundred and sixty battles a figure, the numbers of config/world_battles.json as they then stood):
  python -m worldengine.fronts --table      fights it again and prints it (free, some seconds)
  python -m worldengine.fronts              a made-up war, split and explained
A battle nobody won counts as not won, and a chance is never written lower than that of a smaller force, which irons
out the odd toss. Mountains are the battle's pass, and desert its open ground.

What it does not do: it starts no war, moves nobody, takes no ground, and does not look for the enemy's
own best split in answer. A made-up war proves nothing about the DM's map. Its numbers live beside the campaign's
in config/world_war.json. Whole numbers only."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import ROOT, turn

FILE = "config/world_war.json"
FRONTS_DEFAULTS = {"front_unit": 300, "front_screen": 0, "front_poor": 250, "front_blur": 15, "front_blur_most": 500}
FRONTS_LIMITS = {"front_unit": (1, 100000), "front_screen": (0, 1000), "front_poor": (0, 1000),
                 "front_blur": (0, 1000), "front_blur_most": (0, 900)}
MOST_UNITS = 1000                                        # past this the table would take too long to fill
SHARES = (0, 250, 500, 650, 800, 900, 1000, 1100, 1250, 1500, 2000, 3000)
GROUND = {"open": "open", "hills": "hills", "forest": "forest", "marsh": "marsh", "mountains": "pass",
          "desert": "open", "walls": "walls"}
WINS = {"open": (0, 6, 68, 106, 206, 318, 425, 487, 631, 775, 893, 950),
        "hills": (0, 6, 31, 93, 150, 275, 337, 406, 512, 600, 743, 856),
        "forest": (0, 6, 37, 106, 175, 293, 375, 456, 556, 631, 756, 862),
        "marsh": (0, 6, 37, 106, 175, 293, 375, 456, 556, 631, 756, 862),
        "mountains": (0, 0, 37, 150, 225, 243, 300, 300, 362, 431, 481, 512),
        "desert": (0, 6, 68, 106, 206, 318, 425, 487, 631, 775, 893, 950),
        "walls": (0, 0, 56, 118, 168, 225, 287, 312, 406, 487, 575, 675)}
UNFED, STRONG, OTHER = ("given up: no army could be fed there", "given up: the enemy there was thought too strong",
                        "given up: other ground was worth more")
SENT, SCREEN, FED = ("sent in strength enough to win it", "a screen left to watch it",
                     "sent as many as the land could feed")
SOME = "sent what could be spared"


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The fronts' own numbers out of the campaign's file; that file's other keys are the campaign's to check."""
    path = Path(root, FILE)
    got = turn.laid(path, FRONTS_DEFAULTS, over)
    return turn.limited({key: got[key] for key in FRONTS_DEFAULTS}, FRONTS_LIMITS, path.name)


def chance_of(ours: int, foe: int, row) -> int:
    """The chance in a thousand that so many beat so many, read off a row of the table by straight lines."""
    if ours <= 0 or foe <= 0:
        return 1000 if ours > 0 else 0
    at = ours * 1000 // foe
    if at >= SHARES[-1]:
        return row[-1]
    k = next(k for k in range(1, len(SHARES)) if at < SHARES[k])
    low, high = SHARES[k - 1], SHARES[k]
    return row[k - 1] + (row[k] - row[k - 1]) * (at - low) // (high - low)


def guess(seen: int, days: int, draw: int, n: dict) -> int:
    """What a realm believes the enemy has at a front: what was seen last year, wrong either way by up to `front_blur`
    thousandths for each day between, `front_blur_most` at the most. `draw` is a draw of chance.py."""
    wide = min(n["front_blur"] * max(0, days), n["front_blur_most"])
    return max(0, seen * (1000 - wide + draw % (2 * wide + 1)) // 1000)


def split(units: int, fronts: list, table: dict | None = None, numbers: dict | None = None) -> tuple:
    """(units for each front, a reason for each), in the order given. `table` is WINS and `numbers` the defaults when
    left out. Of two splits worth the same, the one that sends fewer."""
    table, n = table or WINS, {**FRONTS_DEFAULTS, **(numbers or {})}
    if not turn.whole(units) or not 0 <= units <= MOST_UNITS:
        raise ValueError(f"a split is of 0 to {MOST_UNITS:,} units of soldiers")
    for f in fronts:
        if any(not turn.whole(f.get(k)) or f[k] < 0 for k in ("worth", "foe", "feeds")) or f.get("kind") not in table:
            raise ValueError("a front needs worth, foe and feeds as whole numbers, 0 or more, and a kind of ground "
                             "the table has")
    poor = n["front_poor"]

    def odds(f: dict, sent: int) -> int:
        got = chance_of(sent, f["foe"], table[f["kind"]])
        return got if got >= poor else 0                 # a hope this thin is no reason to send anybody
    least, left = [0] * len(fronts), units
    for i in sorted(range(len(fronts)), key=lambda i: (-fronts[i]["worth"], i)):
        least[i] = min(n["front_screen"], fronts[i]["feeds"], left)
        left -= least[i]
    best, picks = [0] * (left + 1), []                   # best[u]: the most that u units can win on the fronts so far
    for i in range(len(fronts) - 1, -1, -1):
        f, ways = fronts[i], [(0, 0)]                    # (units beyond the screen, worth won), each more than the last
        floor = f["worth"] * odds(f, least[i])
        for more in range(1, min(left, f["feeds"] - least[i]) + 1):
            gain = f["worth"] * odds(f, least[i] + more) - floor
            if gain > ways[-1][1]:
                ways.append((more, gain))
            if least[i] + more > f["foe"] * SHARES[-1] // 1000:
                break                                    # past the end of the table more men add nothing
        row, pick = [], []
        for u in range(left + 1):
            top, took = best[u], 0
            for more, gain in ways:
                if more > u:
                    break
                if best[u - more] + gain > top:
                    top, took = best[u - more] + gain, more
            row.append(top)
            pick.append(took)
        best = row
        picks.append(pick)
    if poor and not best[left]:                          # nothing but thin hopes: then the best of those
        return split(units, fronts, table, {**n, "front_poor": 0})
    spare = next(u for u in range(left + 1) if best[u] == best[left])
    sent, why = [], []
    for i, f in enumerate(fronts):
        more = picks[len(fronts) - 1 - i][spare]
        spare -= more
        sent.append(least[i] + more)
        hope = odds(f, sent[i])
        if sent[i]:
            why.append(SCREEN if not more else SENT if hope >= 500 else FED if sent[i] == f["feeds"] else SOME)
        else:
            why.append(UNFED if not f["feeds"] else STRONG if odds(f, min(units, f["feeds"])) < 500 else OTHER)
    return sent, why


def fought(battles: int = 160) -> dict:
    """WINS, made again: so many battles at each share and on each ground, the enemy holding it."""
    from . import magic

    from . import battle
    r, system = battle.rules(), magic.load()
    out = {}
    for land in sorted(set(GROUND[kind] for kind in sorted(GROUND))):
        row = [0]
        for share in SHARES[1:]:
            one = battle.army("the first army", [["heavy_foot", 20 * share // 1000]])
            two = battle.army("the second army", defends=True)
            won = sum(battle.fight(one, two, r, system, 5000 + i, land=land)["winner"] == 0 for i in range(battles))
            row.append(max(row[-1], won * 1000 // battles))
        out[land] = tuple(row)
    return {kind: out[GROUND[kind]] for kind in sorted(GROUND)}


def made_up() -> list:
    """Five made-up fronts of one war, in words and figures."""
    rows = (("the river towns", 900, 14, 40, "open"), ("the high pass", 500, 12, 20, "mountains"),
            ("the old forest", 300, 6, 15, "forest"), ("the salt marsh", 80, 9, 30, "marsh"),
            ("the dry road", 600, 5, 0, "desert"))
    return [{"name": a, "worth": b, "foe": c, "feeds": d, "kind": e} for a, b, c, d, e in rows]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m worldengine.fronts", description="A made-up war, split over its fronts.")
    parser.add_argument("--units", type=int, default=30, help="how many units of soldiers there are (30)")
    parser.add_argument("--table", action="store_true", help="fight the table of chances again and print it")
    args = parser.parse_args(argv)
    if args.table:
        for kind, row in sorted(fought().items()):
            print(f'"{kind}": {row},')
        return 0
    try:
        n, fronts = numbers(), made_up()
        sent, why = split(args.units, fronts, WINS, n)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    print(f"A made-up war: {args.units} units of {n['front_unit']} soldiers over {len(fronts)} fronts. Free: no model "
          "is called and nothing is saved. Every number is PROVISIONAL.")
    for f, some, reason in zip(fronts, sent, why):
        hope = chance_of(some, f["foe"], WINS[f["kind"]])
        print(f"  {f['name']:<16} {some:>3} sent, {f['foe']:>3} thought to be there, wins {hope:>4} in 1,000: {reason}")
    print(f"  at home          {args.units - sum(sent):>3}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
