"""People hex by hex as a step of the year. With it on, the count on the hexes is the truth and a province's people are the sum of
its hexes: this file is then the only writer of `pop`, `left` and `arrived`, and the granary moves nobody.

A world of land.py gains "sheet": {"wide", "tall", "province": one for each hex, -1 for sea, "room": one for each
hex, how many it feeds in a usual year; 0 is closed ground}. Only hexes with a province and room are kept, in the
sheet's own order, so the sea takes no place in a saved year. The step, in order:
  1  the year's born less its dead (`died`, and beside them `ill` and `fallen`, which `died` must not count again) are
     dealt to each province's people, hex by hex and realm by realm, in proportion, nothing lost;
  2  each hex's room is its usual room with the new fields (`tilled`) and the harvest (`yield`);
  3  once in `sheet_every` years people move by the living map's own rule, called as it stands; those who cross a
     province line are counted; then who holds each hex is read by the living map's own rule;
  4  where most of a province's people have been of one other realm for `sheet_years` years a change of holder is
     OFFERED (kind "taking"), once until the cause clears. Only land.py applies it, on the DM's word.
A list the world does not have counts as nobody born or lost, no new fields and a usual harvest.

Its lists, for H land hexes and R realms: hex_people and hex_carry (hex h, realm of origin r, at h * R + r); hex_holder,
hex_rival, hex_led, hex_offered (as living.py has them); pop, left, arrived by province; and by province
sheet_who (the other realm most people are of, or -1), sheet_led (for how many years), sheet_asked (1 once offered).

What it does not do: no hex is harder to enter than another; the living map's fronts, hex by hex, are kept and not told;
a muster takes nobody off a hex; `real` lays a real map's people out and works no year of it. A made-up world proves
nothing about the DM's map. Whole numbers only, no chance.

  python -m worldengine.sheet                    (the made-up world for three centuries; free, nothing is saved)"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import ROOT, hexes, land, living, turn
from .state import State

FILE = "config/world_sheet.json"
SWITCH = "world_sheet"
DEFAULTS = {"sheet_rate": 300, "sheet_top": 2000, "sheet_press": 0, "sheet_margin": 200, "sheet_stand": 3,
            "sheet_every": 5, "sheet_most": 500, "sheet_years": 60}
LIMITS = {**{"sheet_" + key: living.LIMITS[key] for key in ("rate", "top", "press", "margin", "stand")},
          "sheet_every": (1, 100), "sheet_most": (500, 999), "sheet_years": (1, 5000)}
GAINS, LOSSES = ("born",), ("died", "ill", "fallen")
HELD = ("hex_holder", "hex_rival", "hex_led", "hex_offered")
CAUSE = "most of its people are of another realm"
OFFER = "Most of the people of {p} had long been of {a}, though {d} held it."


def on(root: Path = ROOT) -> bool:
    return turn.on(root, SWITCH)


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The numbers: the defaults, the file laid over them, then `over`. Each refusal is one plain line."""
    path = Path(root, FILE)
    return _sound(turn.laid(path, DEFAULTS, over), path.name)


def _sound(out: dict, name: str) -> dict:
    turn.limited(out, LIMITS, name)
    if out["sheet_rate"] * out["sheet_top"] * (1000 + out["sheet_press"]) * 9 > 12 * 10 ** 9:   # living.numbers' bar
        raise ValueError(f"{name}: sheet_rate, sheet_top and sheet_press are too high together: people would slosh "
                         "back and forth and never settle. Lower one of them")
    return out


def ground(world: dict) -> dict:
    """The world's sheet, checked, and its land hexes: `hexes` (each one's place on the whole sheet), `of` (its
    province), `room`, `near` (its land neighbours, in the sheet's order) and `inside` (each province's land hexes)."""
    sheet, places = world.get("sheet"), land.check(world)["provinces"]
    if not isinstance(sheet, dict) or not all(turn.whole(sheet.get(k)) and sheet[k] > 0 for k in ("wide", "tall")):
        raise ValueError("a sheet needs wide and tall, each a whole number of hexes, 1 or more")
    size = sheet["wide"] * sheet["tall"]
    for key, low, high in (("province", -1, len(places) - 1), ("room", 0, living.MOST)):
        row = sheet.get(key)
        if not isinstance(row, list) or len(row) != size or any(not turn.whole(n) or not low <= n <= high for n in row):
            raise ValueError(f"the sheet's {key} must be one whole number from {low} to {high:,} for each of its "
                             f"{size:,} hexes")
    kept = [h for h in range(size) if sheet["province"][h] >= 0 and sheet["room"][h]]
    at, inside = {h: i for i, h in enumerate(kept)}, [[] for _ in places]
    for i, h in enumerate(kept):
        inside[sheet["province"][h]].append(i)
    for place, own in zip(places, inside):
        if not own:
            raise ValueError(f"{place['name']} has no hex of the sheet that feeds anybody")
    beside = hexes.near(sheet["wide"], sheet["tall"])
    return {"hexes": kept, "of": [sheet["province"][h] for h in kept], "room": [sheet["room"][h] for h in kept],
            "near": [tuple(at[j] for j in beside[h] if j in at) for h in kept], "inside": inside}


def lists(world: dict) -> dict:
    """This module's lists at year 0: each province's people dealt to its hexes by room, all of its holder's realm."""
    g, places, count = ground(world), world["provinces"], len(world["realms"])
    size, people, holder = len(g["hexes"]), [0] * (len(g["hexes"]) * count), [-1] * len(g["hexes"])
    for place, own in zip(places, g["inside"]):
        for h, n in zip(own, land.share(place["people"], [g["room"][h] for h in own])):
            people[h * count + place["realm"]] = n
            holder[h] = place["realm"] if n else -1
    none = [0] * len(places)
    return {"hex_people": people, "hex_carry": [0] * len(people), "hex_holder": holder, "hex_rival": [-1] * size,
            "hex_led": [0] * size, "hex_offered": [0] * size, "pop": [p["people"] for p in places],
            "left": list(none), "arrived": list(none), "sheet_who": [-1] * len(places), "sheet_led": list(none),
            "sheet_asked": list(none)}


def bounds(world: dict) -> dict:
    most, realm, late = 2 ** 50, (-1, len(world["realms"]) - 1), 2 ** 40
    return {**{k: (0, most) for k in ("hex_people", "pop", "left", "arrived")}, "hex_carry": (0, living.FULL - 1),
            **{k: realm for k in ("hex_holder", "hex_rival", "sheet_who")}, "hex_led": (0, late), "hex_offered": (0, 1),
            "sheet_led": (0, late), "sheet_asked": (0, 1)}


def _lines(g: dict) -> tuple:
    """The same ground with every step over a province line sent to a stand-in for the hex it enters, one for each
    (hex entered, province left): (near, stand-ins). The living map's rule then counts the crossings by itself, and
    putting each stand-in's people on its hex gives what the rule gives on the plain ground, to the last person."""
    seen, stand, near = {}, [], []
    for i, beside in enumerate(g["near"]):
        row = []
        for j in beside:
            if g["of"][j] != g["of"][i]:
                if (j, g["of"][i]) not in seen:
                    seen[j, g["of"][i]] = len(g["near"]) + len(stand)
                    stand.append((j, g["of"][i]))
                j = seen[j, g["of"][i]]
            row.append(j)
        near.append(row)
    return near, stand


def steps(world: dict) -> list:
    g, realms, names = ground(world), world["realms"], [p["name"] for p in world["provinces"]]
    count, size, (over, stand) = len(realms), len(g["hexes"]), _lines(g)
    cells = [[h * count + r for h in own for r in range(count)] for own in g["inside"]]
    wide = {"near": over, "ease": [1000] * (size + len(stand))}
    reads = tuple(n for n in (*GAINS, *LOSSES, "tilled", "yield") if land.has(world, n))

    def deal(hand, people: list, holder: list) -> None:
        """The year's born and dead, province by province. No more can die than live there."""
        rows = [(1 if n in GAINS else -1, hand.now(n)) for n in reads if n in GAINS + LOSSES]
        for p, own in enumerate(cells):
            net = sum(sign * row[p] for sign, row in rows)
            if not net:
                continue
            weights = [people[c] for c in own]
            if net > 0 and not any(weights):             # born where nobody is left: the holder's, by room
                weights = [g["room"][c // count] * (c % count == holder[p]) for c in own]
            sign = 1 if net > 0 else -1
            for c, n in zip(own, land.share(net if net > 0 else min(-net, sum(weights)), weights)):
                people[c] += sign * n

    def move(hand, n: dict, people: list, left: list, arrived: list) -> None:
        tilled, crop = ((hand.now(k) if k in reads else [plain] * len(names)) for k, plain in (("tilled", 0),
                                                                                             ("yield", 1000)))
        room = [max(1, feeds * (1000 + tilled[p]) // 1000 * crop[p] // 1000) for feeds, p in zip(g["room"], g["of"])]
        rules = {key: n["sheet_" + key] for key in ("rate", "top", "press", "margin", "stand")}
        carry, rows = hand.write("hex_carry"), [people[r::count] for r in range(count)]
        everyone, plain = [sum(there) for there in zip(*rows)], {"near": g["near"], "room": room}
        wide["room"], more = room + [room[j] for j, _ in stand], [0] * len(stand)
        score, plan = None, None
        for r, own in enumerate(rows):
            if score is None or rules["press"]:          # with no press a hex is as good for one realm as another
                score = living._score(own, everyone, plain, rules)
                score, plan = score + [score[j] for j, _ in stand], [None] * (size + len(stand))
            after, owed, _, _ = living._move(r, own + more, carry[r::count] + more, everyone, wide, rules, {}, (),
                                             score, plan)
            for (j, p), came in zip(stand, after[size:]):
                if came:
                    after[j] += came
                    left[p] += came
                    arrived[g["of"][j]] += came
            rows[r] = after[:size]
            people[r::count], carry[r::count] = rows[r], owed[:size]
        held = [hand.write(k) for k in HELD]
        was = {"realms": realms, "step": hand.year, "holder": held[0], "rival": held[1], "lead": held[2],
               "offered": held[3]}
        for row, now in zip(held, living._hold(was, rows, room, rules, {}, ())):
            row[:] = now

    def year(hand):
        n = _sound({key: hand.number(key) for key in DEFAULTS}, "a ruling on the numbers of the sheet")
        people, holder = hand.write("hex_people"), hand.now("holder")
        pop, left, arrived = (hand.write(k) for k in ("pop", "left", "arrived"))
        who, led, asked = (hand.write(k) for k in ("sheet_who", "sheet_led", "sheet_asked"))
        left[:], arrived[:] = [0] * len(names), [0] * len(names)
        deal(hand, people, holder)
        if hand.year % n["sheet_every"] == 0:
            move(hand, n, people, left, arrived)
        for p, own in enumerate(cells):
            there = [people[c] for c in own]
            by = [sum(there[r::count]) for r in range(count)]
            pop[p], most = sum(by), max(by)
            a = by.index(most)
            if a == holder[p] or most * 1000 <= pop[p] * n["sheet_most"]:
                who[p], led[p], asked[p] = -1, 0, 0      # the cause has cleared
                continue
            who[p], led[p], asked[p] = (a, led[p] + 1, asked[p]) if who[p] == a else (a, 1, 0)
            if led[p] >= n["sheet_years"] and not asked[p] and hand.offer(
                    land.TAKING, names[p], OFFER.format(p=names[p], a=realms[a], d=realms[holder[p]]),
                    other=realms[a], causes=(CAUSE,), rank=2):
                asked[p] = 1

    return [turn.Step("sheet", year, now=("holder", *reads),
                      writes=("hex_people", "hex_carry", *HELD, "pop", "left", "arrived", "sheet_who", "sheet_led",
                              "sheet_asked"))]


def ledger(world: dict, before: State, after: State, of: list | None = None) -> list[str]:
    """The year's account, for the yearly checker: plain lines on every province whose people are not last year's, the
    born and those who came added and the dead and those who went taken off; or are not the sum of its hexes. `of`
    spares working out the ground again."""
    was, now, size, count = before.lists, after.lists, len(world["provinces"]), len(world["realms"])
    got = lambda name: now[name] if land.has(world, name) else [0] * size
    rows, there, out = [got(n) for n in ("born", *LOSSES)], [0] * size, []
    for i, p in enumerate(of or ground(world)["of"]):
        there[p] += sum(now["hex_people"][i * count:(i + 1) * count])
    for p, place in enumerate(world["provinces"]):
        born, *lost = (row[p] for row in rows)
        want = was["pop"][p] + born - sum(lost) + now["arrived"][p] - now["left"][p]
        if not want == now["pop"][p] == there[p]:
            out.append(f"Year {after.year}: {place['name']} should have {want:,} people, is said to have "
                       f"{now['pop'][p]:,}, and its hexes hold {there[p]:,}.")
    if sum(now["left"]) != sum(now["arrived"]):
        out.append(f"Year {after.year}: {sum(now['left']):,} left a province and {sum(now['arrived']):,} arrived.")
    return out


def real(ground, people: list, feeds: list) -> dict:
    """A real map laid out. `ground` is a map's ground; `people` and `feeds` give, for each province
    of its map, the map file's people and how many the land feeds. A province's room is dealt evenly to its land hexes (at
    least one each) and its people by that room, nothing lost. Returns the `sheet`, the `people` of each land hex in
    the sheet's order, and in `none` each province too small to have the middle of any hex, whose people are in no hex:
    the caller must say so or join it to a neighbour. It works no year and reads no file."""
    size = len(ground.map["provinces"])
    for what, row in (("people", people), ("feeds", feeds)):
        if len(row) != size or any(not turn.whole(n) or n < 0 for n in row):
            raise ValueError(f"{what} must be one whole number, 0 or more, for each of the map's {size:,} provinces")
    inside, room, dealt = [[] for _ in range(size)], [0] * len(ground.province), {}
    for h, p in enumerate(ground.province):
        if p >= 0:
            inside[p].append(h)
    for p, own in enumerate(inside):
        for h, n in zip(own, land.share(max(feeds[p], len(own)), [1] * len(own))):
            room[h] = n
        dealt.update(zip(own, land.share(people[p], [room[h] for h in own])))
    return {"sheet": {"wide": ground.wide, "tall": ground.tall, "province": list(ground.province), "room": room},
            "people": [dealt[h] for h in sorted(dealt)], "none": [p for p, own in enumerate(inside) if not own]}


def extras(world: dict) -> dict:
    """The sheet of land.py's made-up world, 24 by 8: four realms on a strip of land in the north, four on one in
    the south, sea between and round them, and four hexes to a province, two across and two down."""
    province, room = [-1] * 192, [0] * 192
    for p, place in enumerate(world["provinces"]):
        row, left = (1, 2 * p) if p < 12 else (5, 2 * (23 - p))          # the ring: west to east, then back again
        own = [r * 24 + c for r in (row, row + 1) for c in (left, left + 1)]
        for h, n in zip(own, land.share(place["room"], (4, 3, 2, 1))):
            province[h], room[h] = p, n
    return {"sheet": {"wide": 24, "tall": 8, "province": province, "room": room}}


def made_up() -> dict:
    world = land.made_up()
    return {**world, **extras(world)}


def checker(world: dict):
    edges, of = {**land.bounds(world), **bounds(world)}, ground(world)["of"]
    return lambda before, after, out, rules: (turn.judge(before, after, out, rules, bounds=edges)
                                              + ledger(world, before, after, of))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m worldengine.sheet", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--years", type=int, default=300, help="how many years to run (300)")
    a = ap.parse_args(argv)
    try:
        if not 1 <= a.years <= 5000:
            raise ValueError("--years must be from 1 to 5000")
        world = made_up()
        run = turn.Run(State(0, {**land.lists(world), **lists(world)}), land.steps(world) + steps(world), 7, numbers(),
                       check=checker(world))
        began, crossed = sum(run.state.lists["pop"]), []
        run.to(a.years, each=lambda y: crossed.append(sum(run.state.lists["left"])))
    except ValueError as e:                              # one plain sentence, never a traceback
        print(e, file=sys.stderr)
        return 1
    got = run.state.lists
    print("People hex by hex on a made-up world, with no births or deaths. Free: no model is called and nothing is "
          f"saved. The switch world_sheet is {'on' if on() else 'off'}.\n")
    glyphs = ["~"] * 192                                 # sea, . nobody's, or the first letter of the holder
    for h, r in zip(ground(world)["hexes"], got["hex_holder"]):
        glyphs[h] = world["realms"][r][0] if r >= 0 else "."
    print(hexes.picture(24, 8, glyphs))
    print(f"\n{sum(crossed):,} times somebody crossed a province line. People at the start {began:,}, at the end "
          f"{sum(got['pop']):,}.")
    for e in run.told():
        print(f"  Year {e['year']}: {e['line']}")
    print(f"The yearly checker found {len(run.faults)} faults.\nChain {run.chain[a.years]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
