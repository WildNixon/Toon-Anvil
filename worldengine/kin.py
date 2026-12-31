"""Marriage, blood and why a head fell: one
step of the year after houses.py, which it reads and never changes.

Marriage: a house with no standing tie may be joined to a house of its own realm or of one it can reach, not to its own
elder or younger line, nor across a war. The match is weighed: the strength of the house, the old blood where it shows,
and luck; the heaviest is the cause. A tie stands `kin_span` years, one to a house.
Blood: a house has two halves of a gift for its present head and a mean, 0 to 1000, for each trait the world names. As a
new head takes the house, magic/powers.py breeds the gift (a half from each parent) and magic/blood.py the means. The
other parent is of the house it is tied to; else of its own line, each half the god's as often as the mean of the old
trait says; else a stranger with nothing. A child with both halves whose parents had not is "old blood returns".
Why a head fell: when houses.py has cut a head short, the best cause the realm holds that year is offered beside that
event, never in its place: a siege, a war, a sickness, a lean harvest, a dark year, in that order. With none it stays by
chance, as that event has said, and is only counted (kin_why, chance first).

The world is that of houses.py and, if wanted, "kin": {"traits": {name: {"inherit": thousandths handed down,
"ties": {another trait: thousandths}}}, "old": the trait that hides and returns, "lines": {house key: {"halves": two of
0 or 1, "means": {trait: 0 to 1000}}}}. With no contact list, realms reach each other where their land touches. Its
lists: kin_tie (the house joined, or -1), kin_since and kin_until by house, kin_half (two a house), kin_mean (house by
house, the traits in the order of their names), kin_why (heads cut short, by cause).

What it does not do: nearness of kin has no cost, for no tree of heads is kept; blood changes no strength, seat, heir or
battle; a storm or a feud is not a cause; nothing is offered or bred for a held house unless pinned. A marriage changes
nothing between realms: `ties` gives it in the form relations.py reads, for its opinion. No name is invented, each
event is marked unfit, and a made-up world proves nothing about the DM's. Whole numbers only.

  python -m worldengine.kin                      (a made-up world for eight centuries; free, nothing is saved)"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .magic import blood
from .magic import powers                                 # tests/test_world_battles.py lists who may

from . import ROOT, age, chance, events, houses, land, turn, weather
from .state import State

FILE = "config/world_kin.json"
SWITCH = "world_kin"
DEFAULTS = {"kin_wed": 8, "kin_span": 60, "kin_own": 800, "kin_blood": 300, "kin_luck": 400, "kin_lean": 700}
LIMITS = {"kin_wed": (0, 1000), "kin_span": (1, 1000), "kin_own": (0, 1000), "kin_blood": (0, 1000),
          "kin_luck": (0, 1000), "kin_lean": (0, 2000)}
WED, BACK, WHY = "marriage", "old blood returns", "why a head fell"
CAUSES = (("a siege in the realm", "while a siege lay on the realm"),
          ("a war of the realm", "while the realm was at war"),
          ("a sickness in the realm", "while a sickness was in the realm"),
          ("a lean harvest", "in a year of lean harvest"), ("a dark year", "in a dark year"))
HOUSE_READS = ("house_stage", "house_band")


def on(root: Path = ROOT) -> bool:
    return turn.on(root, SWITCH)


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The numbers: the defaults, the file laid over them, then `over`. Each refusal is one plain line."""
    path = Path(root, FILE)
    return turn.limited(turn.laid(path, DEFAULTS, over), LIMITS, path.name)


def _blood(world: dict, rows: list) -> tuple:
    """The world's traits and lines, checked: (traits, their names in order, the old one or None, the lines)."""
    def bad(why: str):
        raise ValueError("the blood of the world: " + why)
    kin = world.get("kin", {"traits": {}, "lines": {}})
    if not isinstance(kin, dict) or not all(isinstance(kin.get(k), dict) for k in ("traits", "lines")):
        bad("kin must be one { ... } holding traits and lines")
    traits, lines, grade = kin["traits"], kin["lines"], lambda n, low=0: turn.whole(n) and low <= n <= 1000
    for name in sorted(traits, key=str):
        t = traits[name]
        ties = t.get("ties", {}) if isinstance(t, dict) else None
        if not houses._named(name) or not isinstance(ties, dict) or not grade(t.get("inherit")) or any(
                o not in traits or o == name or not grade(ties[o], -1000) for o in sorted(ties, key=str)):
            bad(f"the trait {name!r} needs a name in words, inherit from 0 to 1000, and ties to other traits here, "
                "each from -1000 to 1000")
    if traits and kin.get("old") not in traits:
        bad("old must name one of its traits")
    keys = [house["key"] for house in rows]
    for key in sorted(lines, key=str):
        line = lines[key] if isinstance(lines[key], dict) else {}
        halves, means = line.get("halves"), line.get("means", {})
        if key not in keys:
            bad(f"{key} is not a house of this world")
        if (not isinstance(halves, (list, tuple)) or len(halves) != 2 or any(not turn.whole(n) or n not in (0, 1)
                for n in halves) or not isinstance(means, dict)
                or any(k not in traits or not grade(means[k]) for k in sorted(means, key=str))):
            bad(f"{key} needs halves (two numbers, each 0 or 1) and means from 0 to 1000 for traits of this world")
    return traits, sorted(traits), kin.get("old") if traits else None, lines


def lists(world: dict) -> dict:
    _, rows, _ = houses.cast(world)
    _, names, _, lines = _blood(world, rows)
    of = [lines.get(house["key"], {"halves": (0, 0)}) for house in rows]
    return {"kin_tie": [-1] * len(rows), "kin_since": [0] * len(rows), "kin_until": [0] * len(rows),
            "kin_half": [n for line in of for n in line["halves"]],
            "kin_mean": [line.get("means", {}).get(name, 0) for line in of for name in names],
            "kin_why": [0] * (len(CAUSES) + 1)}


def bounds(world: dict) -> dict:
    late = 2 ** 40
    return {"kin_tie": (-1, len(world["houses"]) - 1), "kin_since": (0, late), "kin_until": (0, late),
            "kin_half": (0, 1), "kin_mean": (0, 1000), "kin_why": (0, late)}


def steps(world: dict) -> list:
    realms, rows, _ = houses.cast(world)
    traits, names, old, lines = _blood(world, rows)
    count, many, index = len(realms), len(names), {house["key"]: h for h, house in enumerate(rows)}
    placed, sky = "provinces" in world, land.has(world, "weather")
    last = tuple(n for n in ("contact", "war_now") if land.has(world, n))
    now = ("holder",) * placed + tuple(n for n in ("siege", "sick", "ill", "yield") if placed and land.has(world, n))
    apart = lambda a, b: (min(a, b), max(a, b))

    def reach(hand) -> set:
        """The pairs of realms, the lower first, that can reach each other: only ever asked "is this in it"."""
        if "contact" in last:
            met = hand.last("contact")
            return {apart(i, j) for i in range(count) for j in range(count) if met[i * count + j]}
        holder = hand.now("holder") if placed else ()
        return {apart(holder[a], holder[b]) for a, b, _, _ in (world["borders"] if placed else ())}

    def wars(hand) -> list:
        war = hand.last("war_now") if "war_now" in last else ()
        return [(i, j) for i in range(count) for j in range(i + 1, count) if war and war[4 * (i * count + j)]]

    def cause(hand, r: int, n: dict) -> int:
        """The weightiest cause of an early end that the realm holds this year, by its place from 1; 0 for none."""
        own = [p for p, h in enumerate(hand.now("holder")) if h == r] if placed else []
        got = lambda name: [hand.now(name)[p] for p in own] if name in now else []
        crop = got("yield")
        found = (any(got("siege")), any(r in pair for pair in wars(hand)), any(got("sick")) or any(got("ill")),
                 bool(crop) and sum(crop) < n["kin_lean"] * len(crop),
                 sky and weather.dark(hand.year, hand.number("weather_dark_every")))
        return found.index(True) + 1 if True in found else 0

    def bred(hand, h: int, head: str, before: str, n: dict, half: list, mean: list, pinned: bool) -> None:
        """The blood of a house's new head, from last year's figures, so the order of the houses changes nothing."""
        halves, means, k = hand.last("kin_half"), hand.last("kin_mean"), hand.last("kin_tie")[h]
        at = lambda i: {name: means[i * many + t] for t, name in enumerate(names)}
        chosen, other = at(h), (0, 0)
        if k >= 0:
            theirs, other = at(k), tuple(halves[2 * k:2 * k + 2])
            chosen = {name: (chosen[name] + theirs[name]) // 2 for name in names}
        elif hand.under("own line", head, odds=n["kin_own"], out_of=1000):
            other = tuple(int(hand.under("half", head, k, odds=chosen[old], out_of=1000)) for k in ("one", "two"))
        gifts = {before: tuple(halves[2 * h:2 * h + 2]), "the other parent": other}
        back = powers.born({head: (before, "the other parent")}, gifts, head, hand.year, {}, hand.seed)
        if back and not pinned and not hand.offer(
                BACK, head, f"A child of the old blood was born to House {rows[h]['name']} of {rows[h]['of']}.",
                causes=("both parents carried it",), rank=2, fit=False):
            gifts[head] = (1, 0)                         # the DM dropped it: the gift stays hidden
        half[2 * h:2 * h + 2] = gifts[head]
        got = blood.breed(at(h), chosen, {"traits": traits})
        mean[h * many:(h + 1) * many] = [got[name] for name in names]

    def marry(hand, n: dict, stage: list, tie: list, since: list, until: list) -> None:
        pins = hand.pinned(WED)
        seek = [h for h, house in enumerate(rows) if stage[h] in houses.LIVE and not house["held"] and tie[h] < 0
                and hand.under("wed", house["key"], odds=n["kin_wed"], out_of=1000)]
        if not pins and not seek:
            return
        strength, met, war, half = hand.now("house_strength"), reach(hand), set(wars(hand)), hand.last("kin_half")

        def field(h: int) -> list:
            return [k for k, other in enumerate(rows) if k != h and stage[k] in houses.LIVE and not other["held"]
                    and tie[k] < 0 and other["parent"] != h and rows[h]["parent"] != k
                    and (other["realm"] == rows[h]["realm"] or apart(other["realm"], rows[h]["realm"]) in met - war)]

        def terms(h: int, k: int) -> list:
            luck = hand.draws("match", *(rows[i]["key"] for i in apart(h, k)))[0] * (n["kin_luck"] + 1) // chance.TOP
            shows = n["kin_blood"] * (sum(half[2 * k:2 * k + 2]) == 2)
            return [(strength[k], "the strength of the house"), (shows, "the old blood it shows"),
                    (luck, events.BY_CHANCE)]

        def best(h: int) -> int:
            return min(field(h), key=lambda k: (-sum(t[0] for t in terms(h, k)), rows[k]["key"]), default=-1)

        def join(h: int, k: int) -> None:
            for i, other in ((h, k), (k, h)):
                if tie[i] >= 0:
                    tie[tie[i]] = -1
                tie[i], since[i], until[i] = other, hand.year, hand.year + n["kin_span"]

        for pin in pins:                                 # the DM's word goes past war, distance and an older tie
            h = index.get(pin["subject"], -1)
            if h >= 0 and stage[h] in houses.LIVE:
                k = index.get(pin["other"], -1) if pin.get("other") else best(h)
                if k >= 0 and k != h and stage[k] in houses.LIVE and hand.offer(
                        WED, pin["subject"], pin["line"], other=rows[k]["key"], causes=(houses.PIN,), rank=1,
                        fit=False):
                    join(h, k)
        for h in seek:
            k = best(h) if tie[h] < 0 else -1
            if k < 0:
                continue
            one, two = (rows[i] for i in apart(h, k))    # the pair in one order, so a drop holds the pair
            far = one["realm"] != two["realm"]
            line = f"House {one['name']} of {one['of']} and House {two['name']} of {two['of']} were joined in marriage."
            if hand.offer(WED, one["key"], line, other=two["key"], causes=(max(terms(h, k), key=lambda t: t[0])[1],),
                          rank=2 if far else 3, fit=False):
                join(h, k)

    def year(hand):
        n = turn.limited({key: hand.number(key) for key in DEFAULTS}, LIMITS, "a ruling on the numbers of kin")
        stage, band, was, old_band = *(hand.now(k) for k in HOUSE_READS), *(hand.last(k) for k in HOUSE_READS)
        tie, since, until, half, mean, why = (hand.write(k) for k in ("kin_tie", "kin_since", "kin_until", "kin_half",
                                                                     "kin_mean", "kin_why"))
        said = {(kind, p["subject"]): p for kind in (BACK, WHY, houses.END, houses.FALL, houses.OVER)
                for p in hand.pinned(kind)}
        for h, house in enumerate(rows):
            head, before = (f"head:{house['key']}:{b[h]}" for b in (band, old_band))
            gone = was[h] in houses.LIVE and (band[h] != old_band[h] or stage[h] == houses.ENDED)
            if gone and (houses.OVER, house["key"]) in said:     # with its house, unless cut short by houses.py's draw
                gone = (houses.FALL, before) in said or not house["held"] and chance.under(
                    hand.seed, "houses", hand.year, "fall", before, odds=hand.number("fall"), out_of=10000)
            if gone and (houses.END, before) not in said and houses.ends(
                    hand.seed, house, old_band[h], {key: hand.number(key) for key in houses.DEFAULTS}) > hand.year:
                c, pin = cause(hand, house["realm"], n), said.get((WHY, before))    # cut short, not a natural end
                if not (c or pin) or hand.offer(
                        WHY, before, pin["line"] if pin else f"The head of House {house['name']} of {house['of']} "
                        f"died before their time {CAUSES[c - 1][1]}.", fit=False, rank=1 if pin else 3,
                        causes=((houses.PIN,) if pin else ()) + ((CAUSES[c - 1][0],) if c else ())):
                    why[c] += 1
            if stage[h] not in houses.LIVE:
                continue
            pin, k = said.get((BACK, head)) if old else None, house["parent"]
            if was[h] == houses.UNBORN and k >= 0 and house["key"] not in lines:
                half[2 * h:2 * h + 2] = hand.last("kin_half")[2 * k:2 * k + 2]
                mean[h * many:(h + 1) * many] = hand.last("kin_mean")[k * many:(k + 1) * many]
            elif old and was[h] != houses.UNBORN and band[h] != old_band[h] and not house["held"]:
                bred(hand, h, head, before, n, half, mean, pin is not None)
            if pin and hand.offer(BACK, head, pin["line"], causes=(houses.PIN,), rank=1, fit=False):
                half[2 * h:2 * h + 2] = (1, 1)
        for h in range(len(rows)):                       # a tie ends with its years, or with either house
            if tie[h] >= 0 and (until[h] < hand.year or stage[h] == houses.ENDED or stage[tie[h]] == houses.ENDED):
                tie[tie[h]] = tie[h] = -1
        marry(hand, n, stage, tie, since, until)

    return [turn.Step("kin", year, last=(*last, *HOUSE_READS, "kin_half", "kin_mean", "kin_tie"),
                      now=(*HOUSE_READS, "house_strength", *now),
                      writes=("kin_tie", "kin_since", "kin_until", "kin_half", "kin_mean", "kin_why"))]


def ties(world: dict, lists: dict) -> list[dict]:
    """The marriages that stand between two realms, as rows of a world's `ties` in relations.py: laid beside the
    world's own they are read by its `opinion`. That file's yearly step reads only the ties a world starts with."""
    realms, rows, _ = houses.cast(world)
    return [{"kind": "marriage", "a": realms[rows[h]["realm"]], "b": realms[rows[k]["realm"]],
             "since": lists["kin_since"][h], "until": lists["kin_until"][h]}
            for h, k in enumerate(lists["kin_tie"]) if h < k and rows[h]["realm"] != rows[k]["realm"]]


def extras(world: dict) -> dict:
    """What the made-up houses of age.py need for this file: three of them begin with the old blood in the line,
    one hidden, and one trait is bred against another."""
    line = lambda both, old, sight: {"halves": [both, both], "means": {"old blood": old, "far sight": sight}}
    return {"kin": {
        "traits": {"old blood": {"inherit": 800, "ties": {"far sight": -300}}, "far sight": {"inherit": 600}},
        "old": "old blood", "lines": {"house:amber:alder": line(1, 800, 200), "house:dune:garr": line(1, 700, 100),
                                      "house:gorse:marr": line(0, 500, 600)}}}


def made_up() -> dict:
    """land.py's made-up world with the two houses and one seat a realm of age.py."""
    more = age.peopled()
    return {**land.made_up(), "houses": more["houses"], "seats": more["seats"], **extras(more)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m worldengine.kin", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--years", type=int, default=800, help="how many years to run (800)")
    ap.add_argument("--seed", type=int, default=7, help="the world's seed (7)")
    a = ap.parse_args(argv)
    try:
        if not 1 <= a.years <= 5000 or not -2 ** 62 <= a.seed <= 2 ** 62:
            raise ValueError("--years must be from 1 to 5000, and --seed of no more than 18 digits")
        world, parts = made_up(), (land, houses, sys.modules[__name__])
        start, edges = {}, {}
        for part in parts:
            start.update(part.lists(world))
            edges.update(part.bounds(world))
        run = turn.Run(State(0, start), [s for part in parts for s in part.steps(world)], a.seed,
                       {**houses.numbers(), **numbers()}, check=lambda *year: turn.judge(*year, bounds=edges))
        run.to(a.years)
    except ValueError as e:                              # one plain sentence, never a traceback
        print(e, file=sys.stderr)
        return 1
    print("Marriage and blood on a made-up world. Free: no model is called and nothing is saved. The switch world_kin "
          f"is {'on' if on() else 'off'}.\n")
    told, got = [e for e in run.told() if e["kind"] in (WED, BACK, WHY)], run.state.lists
    print("\n".join(f"  Year {e['year']}: {e['line']} ({', '.join(e['causes'])})" for e in told if e["rank"] < 3))
    print(f"\n{sum(e['rank'] == 3 for e in told)} marriages within a realm are not shown. {sum(got['kin_why'])} heads "
          "were cut short, all by chance: this world has no war, sickness or weather in it.")
    print(f"The yearly checker found {len(run.faults)} faults.\nChain {run.chain[a.years]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
