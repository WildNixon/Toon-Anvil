"""The weather over the yearly turn: the squalls and their wet storms, the Waste's dry storms, lean years, the dark
year, and ships lost.

A zone is one stretch of country (land.py), and the zones lie in the order the squalls go round. Each year, in turn:
  the Waste  `dry` 0 to 5: the zone's own nearness to the Waste, a grade worse or better by the draw, and two grades
             more in a great dust surge. Small surges come every year and are part of the usual. A great one leaves
             warm air (`bloom`) over the next zone round, spent by the squalls that come to it.
  squalls    counted by zone, never one by one. Their number gains or loses at most one a year, less readily the
             nearer it is to its least or most, so they never die out and never sit still. Each squall stays or moves
             on: to the next zone round, or wherever the warm air was last year. Nothing people do touches them.
  wet storms `wet` 0 to 5: the squalls over a zone against what is usual there, so a great year (5) is news.
  harvests   `yield`, thousandths of a usual harvest: an ordinary sway, a lean year now and then (likelier with no rain,
             too much of it, or a lean year before), less for dust, less in a dark year.
  ships      `ships_lost`, thousandths of a realm's great ships: the Waste's dry storms harm every ship, the lesser
             craft twice as much; the wet storms take only the lesser craft.

The dark year falls every fifteenth year. It is a calendar fact: it lowers the harvest, is never offered and so cannot
be dropped (`dark`). Offered: "great gathering", "dust surge", "failed harvest" (by zone) and "ships lost" (by realm).
Dropped, a gathering stays a grade short of great, a surge does not come, a harvest does not fail, and no ship is lost.

  python -m worldengine.weather                     a made-up world for 1,600 years, with the climb to the great ships joined

What it does not do: no rain by season, no storm that travels, no river, no fire, and no change to anyone's people,
food or fleet (others read these lists). Every number is PROVISIONAL (config/world_weather.json)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import ROOT, age, chance, land, turn
from .state import State

FILE = "config/world_weather.json"
SWITCH = "world_weather"
KINDS = ("great gathering", "dust surge", "failed harvest", "ships lost")
BANDS = (500, 900, 1500)             # squalls against the usual, in thousandths: under each is grade 1, 2, 3; then 4
SAID = {"gathered": "The squalls gathered in a great storm across {z}, drawn there by warm air.",
        "met": "The squalls met on their road and stood in a great storm across {z}.",
        "surge": "A great surge of dust came off the Waste across {z} and shut the roads there.",
        "failed": "The harvest failed across {z} because {why}.",
        "again": "The harvest failed again across {z} because {why}.",
        "still": "The harvests went on failing across {z} because {why}.",
        "dry": "{a} lost ships to the dry storms off the Waste.",
        "wet": "{a} lost ships to the wet storms that follow the squalls."}
WHY = ("the rains kept away", "storms lay on the fields", "dust lay on the fields", "the season turned cold")
DEFAULTS = {"weather_squalls_least": 8, "weather_squalls_most": 13, "weather_born": 600, "weather_fade": 600,
            "weather_stay": 500, "weather_onward": 3, "weather_pull": 3, "weather_spend": 3, "weather_usual_years": 40,
            "weather_great": 2200, "weather_swing": 250, "weather_surge": 12, "weather_ordinary": 1045,
            "weather_sway": 120, "weather_own_sway": 80, "weather_lean": 40, "weather_lean_ill": 80,
            "weather_lean_again": 160, "weather_lean_loss": 350, "weather_dust": 30, "weather_dark_every": 15,
            "weather_dark_loss": 200, "weather_ship_dry": 20, "weather_lesser_times": 2000, "weather_ship_wet": 50,
            "weather_ship_news": 85}
LIMITS = {**{k: (0, 1000) for k in DEFAULTS}, "weather_squalls_least": (1, 500), "weather_squalls_most": (2, 1000),
          "weather_born": (1, 1000), "weather_fade": (1, 1000), "weather_onward": (1, 100),
          "weather_pull": (0, 100), "weather_spend": (1, 100), "weather_usual_years": (1, 1000),
          "weather_great": (1501, 10000), "weather_surge": (0, 200), "weather_ordinary": (500, 1500),
          "weather_dark_every": (0, 1000), "weather_ship_dry": (0, 100), "weather_lesser_times": (1000, 3000),
          "weather_ship_wet": (0, 100), "weather_ship_news": (1, 1000)}


def on(root: Path = ROOT) -> bool:
    return turn.on(root, SWITCH)


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The weather's numbers: the defaults, the file laid over them, then `over`. Each refusal is one plain line."""
    path = Path(root, FILE)
    return _sound(turn.laid(path, DEFAULTS, over), path.name)


def _sound(out: dict, name: str) -> dict:
    turn.limited(out, LIMITS, name)
    if out["weather_squalls_least"] >= out["weather_squalls_most"]:
        raise ValueError(f"{name}: weather_squalls_least must be under weather_squalls_most, or their number could never change")
    if out["weather_lean"] + out["weather_lean_ill"] + out["weather_lean_again"] > 1000:
        raise ValueError(f"{name}: weather_lean, weather_lean_ill and weather_lean_again come to more than 1000: a "
                         "harvest cannot fail more often than every year")
    return out


def near_waste(world: dict) -> list[int]:
    """How near the Waste each zone lies, 0 (far) to 5 (at its edge): the world's `waste_near`, or a made-up spread."""
    size, got = len(world["zones"]), world.get("waste_near")
    if got is None:
        return [z * 4 // (size - 1) for z in range(size)] if size > 1 else [2]
    if not isinstance(got, list) or len(got) != size or any(not turn.whole(n) or not 0 <= n <= 5 for n in got):
        raise ValueError(f"waste_near must be one whole number from 0 to 5 for each of the {size} zones")
    return got


def dark(year: int, every: int) -> bool:
    """Is this a dark year? A calendar fact: no chance, no event, nothing to drop."""
    return every > 0 and year > 0 and year % every == 0


def wet_grade(squalls: int, usual: int, great: int) -> int:
    """A zone's wet grade from the squalls over it and the thousandths of a squall usual there. No squall, no rain; one squall is
    never more than grade 2, two never more than 3, and a great year needs four."""
    if not squalls:
        return 0
    much = squalls * 1000000 // max(usual, 1)
    return min(squalls + 1, 5 if much >= great else 1 + sum(much >= b for b in BANDS))


def ship_loss(seagoing: int, dry: int, wet: int, n: dict) -> tuple[int, int]:
    """Thousandths of a realm's ships an even year costs, to (dry storms, wet storms). Dry harms every ship from grade
    3 up, the lesser craft (seagoing 1) the more; wet takes only the lesser craft, from grade 4 up."""
    if not seagoing:
        return 0, 0
    lost = n["weather_ship_dry"] * max(0, dry - 2)
    if seagoing == 2:
        return lost, 0
    return lost * n["weather_lesser_times"] // 1000, n["weather_ship_wet"] * max(0, wet - 3)


def lists(world: dict) -> dict:
    """Year 0: a middling number of squalls dealt out evenly, and a usual harvest everywhere. A number outside the band the DM
    sets comes back into it by a squall a year."""
    land.check(world)
    size, tally = len(world["zones"]), (DEFAULTS["weather_squalls_least"] + DEFAULTS["weather_squalls_most"]) // 2
    return {"squalls": land.share(tally, [1] * size), "squalls_usual": [tally * 1000 // size] * size, "bloom": [0] * size,
            "wet": [2] * size, "dry": list(near_waste(world)), "lean_run": [0] * size,
            "yield": [1000] * len(world["provinces"]), "ships_lost": [0] * len(world["realms"])}


def bounds(world: dict) -> dict:
    most = LIMITS["weather_squalls_most"][1]
    return {"squalls": (0, most), "squalls_usual": (0, most * 1000), "bloom": (0, 5), "wet": (0, 5), "dry": (0, 5),
            "lean_run": (0, 2 ** 40), "yield": (0, 2000), "ships_lost": (0, 1000)}


def steps(world: dict) -> list:
    land.check(world)
    zones, realms, places = world["zones"], world["realms"], world["provinces"]
    size, ring = len(zones), near_waste(world)
    holds, far, route = (land.has(world, n) for n in ("holder", "seagoing", "route"))

    def sway(hand, most: int, *keys) -> int:
        """From -most to most, the middle likelier than the ends."""
        return sum(hand.draws(*keys, count=2)) * most // chance.TOP - most

    def wander(hand, n: dict) -> list[int]:
        """The squalls' year: at most one squall born and one dead, then each stays, goes on, or goes where the warm air was."""
        was, warmth = hand.last("squalls"), hand.last("bloom")
        tally, least, most = sum(was), n["weather_squalls_least"], n["weather_squalls_most"]
        room = min(max(tally - least, 0), most - least)
        born = tally < least or hand.under("born", odds=n["weather_born"] * (most - least - room) // (most - least),
                                          out_of=1000)
        died = tally > most or hand.under("died", odds=n["weather_fade"] * room // (most - least), out_of=1000)
        out = [0] * size
        for z in range(size):
            weights = [n["weather_pull"] * warmth[t] + (n["weather_onward"] if t == (z + 1) % size else 1)
                       for t in range(size)]
            for k in range(was[z]):
                stays, goes = hand.draws("squall", z, k, count=2)
                at, goes = 0, goes * sum(weights) // chance.TOP
                while goes >= weights[at]:
                    goes, at = goes - weights[at], at + 1
                out[z if stays * 1000 < n["weather_stay"] * chance.TOP else at] += 1
        if died:
            out[out.index(max(out))] -= 1
        if born:
            out[0] += 1                                  # the nursery is over the first zone
        return out

    def above(hand, n: dict, say, pins: dict) -> tuple:
        year, lean = hand.year, hand.write("lean_run")
        squalls, usual, bloom, wet, dry = (hand.write(k) for k in ("squalls", "squalls_usual", "bloom", "wet", "dry"))
        warmth, before, surged = hand.last("bloom"), hand.last("wet"), []
        squalls[:] = wander(hand, n)
        for z in range(size):
            bloom[z] = max(0, bloom[z] - 1 - squalls[z] // n["weather_spend"])
        for z, name in enumerate(zones):                 # the Waste
            luck = hand.draws("dry", name, count=3)
            draw = luck[0] * 1000 // chance.TOP
            dry[z] = ring[z] + (draw < n["weather_swing"]) - (draw >= 1000 - n["weather_swing"])
            if ("dust surge", name) in pins or luck[1] * 1000 < n["weather_surge"] * ring[z] * chance.TOP:
                if say("dust surge", name, SAID["surge"].format(z=name), causes=("the Waste's own unrest",),
                       rank=2 if ring[z] < 2 else 3):    # nearer the Waste a surge is no rare news
                    surged.append(z)                     # kept: beside the Waste the grade has no room to show it
                    dry[z] += 2
                    bloom[(z + 1) % size] = 3 + luck[2] % 3
            dry[z] = min(5, max(0, dry[z]))
        asked = [("great gathering", name) in pins for name in zones]
        for z in range(size):                            # the squalls: the DM's gathering draws in what it needs
            others = [t for t in range(size) if not asked[t]]
            while asked[z] and wet_grade(squalls[z], usual[z], n["weather_great"]) < 5 and any(squalls[t] for t in others):
                squalls[max(others, key=lambda t: (squalls[t], -t))] -= 1
                squalls[z] += 1
        for z, name in enumerate(zones):
            wet[z] = 5 if asked[z] else wet_grade(squalls[z], usual[z], n["weather_great"])
            how, why, rank = ("gathered", "warm air after the dust", 2) if warmth[z] else ("met", "the squalls' own road", 3)
            if wet[z] == 5 and (before[z] < 5 or asked[z]) and not say(
                    "great gathering", name, SAID[how].format(z=name), causes=(why,), rank=rank):
                wet[z] = 4
            usual[z] += (squalls[z] * 1000 - usual[z]) // n["weather_usual_years"]
        for z, name in enumerate(zones):                 # the harvest
            odds = (n["weather_lean"] + n["weather_lean_ill"] * (wet[z] in (0, 5) or z in surged)
                    + n["weather_lean_again"] * (lean[z] > 0))
            fails = hand.under("lean", name, odds=odds, out_of=1000) or ("failed harvest", name) in pins
            why = WHY[1 if wet[z] == 5 else 2 if wet[z] and z in surged else 0 if wet[z] < 2 else 3]
            line = SAID[("failed", "again", "still")[min(2, lean[z])]].format(z=name, why=why)
            fails = fails and say("failed harvest", name, line, causes=(why,), rank=max(1, 3 - lean[z]))
            lean[z] = lean[z] + 1 if fails else 0
        return wet, dry, lean

    def weather(hand):
        n = _sound({key: hand.number(key) for key in DEFAULTS}, "a ruling on the numbers of the weather")
        pins, say = age._saying(hand, KINDS)
        wet, dry, lean = above(hand, n, say, pins)
        whole = []
        for z, name in enumerate(zones):
            crop = n["weather_ordinary"] + sway(hand, n["weather_sway"], "crop", name)
            crop -= n["weather_dust"] * max(0, dry[z] - ring[z])
            if lean[z]:
                crop -= n["weather_lean_loss"] + sway(hand, n["weather_lean_loss"] // 3, "loss", name)
            whole.append(crop)
        out = hand.write("yield")
        for p, place in enumerate(places):
            crop = max(0, whole[place["zone"]] + sway(hand, n["weather_own_sway"], "own", place["name"]))
            if dark(hand.year, n["weather_dark_every"]):
                crop = crop * (1000 - n["weather_dark_loss"]) // 1000
            out[p] = min(2000, crop)
        lost, before = hand.write("ships_lost"), hand.last("ships_lost")
        if not far:
            return
        holder = hand.now("holder") if holds else [p["realm"] for p in places]
        seagoing, works = hand.last("seagoing"), hand.last("route") if route else ()
        for r, name in enumerate(realms):
            over = sorted({places[p]["zone"] for p in range(len(places)) if holder[p] == r})
            by_dry, by_wet = ship_loss(seagoing[r], max(dry) if r in works else max((dry[z] for z in over), default=0),
                                       max((wet[z] for z in over), default=0), n)
            lost[r] = min(1000, (by_dry + by_wet) * (500 + hand.draws("ships", name)[0] * 1001 // chance.TOP) // 1000)
            asked = ("ships lost", name) in pins and seagoing[r] > 0        # with no ships to lose the pin goes unanswered
            if asked:
                lost[r] = max(lost[r], n["weather_ship_news"])
            if lost[r] >= n["weather_ship_news"] and (asked or before[r] < n["weather_ship_news"]):
                by = "wet" if by_wet > by_dry else "dry"
                if not say("ships lost", name, SAID[by].format(a=name), causes=(f"a year of {by} storms",),
                           rank=2 if lost[r] >= n["weather_ship_news"] * 2 else 3):
                    lost[r] = 0

    return [turn.Step("weather", weather, now=("holder",) if holds else (), writes=tuple(lists(world)),
                      last=("squalls", "bloom", "wet", "ships_lost", *(k for k, yes in (("seagoing", far), ("route", route))
                                                                    if yes)))]


def made_up(alone: bool = False) -> dict:
    """The made-up land with the Waste nearest its last zone; joined to the climb to the great ships unless `alone`."""
    return {**land.made_up(), "waste_near": [0, 1, 2, 4], "reads": () if alone else ("holder", "seagoing", "route")}


def _spread(rows: list) -> str:
    rows, size = sorted(rows), len(rows)
    return f"{rows[0]} to {rows[-1]}, the middle {rows[size >> 1]}, the top tenth from {rows[size * 9 // 10]}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m worldengine.weather", description=__doc__, exit_on_error=False,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--years", type=int, default=1600, help="how many years to run (1600)")
    ap.add_argument("--seed", type=int, default=7, help="the world's seed (7)")
    try:
        a = ap.parse_args(argv)
        if a.years < 1:
            raise ValueError("--years must be 1 or more")
        world = made_up()
        edges = {**land.bounds(world), **age.bounds(world), **bounds(world)}
        run = turn.Run(State(0, {**land.lists(world), **age.lists(world), **lists(world)}),
                       [*land.steps(world), *steps(world), *age.steps(world)], a.seed, {**age.numbers(), **numbers()},
                       check=lambda before, after, out, law: turn.judge(before, after, out, law, bounds=edges))
        seen = {"squalls": [], "wet": [0] * 6, "crops": 0, "over": []}

        def each(_year):
            now = run.state.lists
            seen["squalls"].append(sum(now["squalls"]))
            seen["over"] += now["squalls"]
            seen["crops"] += sum(now["yield"])
            for g in now["wet"]:
                seen["wet"][g] += 1
        run.to(a.years, each=each)
    except argparse.ArgumentError as e:
        print(str(e).replace("unrecognized arguments:", "the command has no such flag:"), file=sys.stderr)
        return 1
    except ValueError as e:                              # one plain sentence, never a traceback
        print(str(e), file=sys.stderr)
        return 1
    print("Weather over a made-up world of four quarters. Free: no model is called and nothing is saved.")
    told = [e for e in run.told() if e["kind"] in KINDS]
    for e in [e for e in told if e["rank"] < 3][-12:]:
        print(f"  Year {e['year']}: {e['line']}")
    print("\n" + ", ".join(f"{kind}: {sum(e['kind'] == kind for e in told)}" for kind in KINDS)
          + f" in {a.years:,} years ({sum(e['rank'] < 3 for e in told)} worth more than a glance).")
    print("The squalls: " + _spread(seen["squalls"]) + ".")
    print("Years at each wet grade, calm to great: " + ", ".join(f"{n:,}" for n in seen["wet"]) + ".")
    print(f"A harvest came to {seen['crops'] // (a.years * len(world['provinces']))} on the mean, 1000 being usual.")
    print(f"The yearly checker found {len(run.faults)} fault{'s' * (len(run.faults) != 1)}. Chain {run.chain[a.years]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
