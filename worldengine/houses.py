"""Houses and seats for the yearly turn. A house is a row the DM has placed; a seat is an office of a realm; a head
is one unnamed generation of a house. The engine invents no name, founds no house and fills no seat by itself: it
offers, and the DM keeps or drops.

  H0  the register: the world is checked and listed (listing), with each later house as a candidate pin.
  H1  the clock: a head's years come from the seed and the head's key alone (gen, ends, grown, heirs, holds), so no
      ruling can renumber or move them. A head's key is head:<house key>:<band>, the band being the head's place on
      the house's own calendar, counted from its founding.
  H2  houses in the year (step "houses"): a later house rises; a head ends at the natural end or is cut short; a
      house with no heir passes to a cousin and thins; a thinning house with no heir again and no younger line alive
      is offered its end. A dropped event leaves the house as it was, and it is offered again the next year.
  H3  seats (step "seats"): a seat passes by blood (it stays in the house, then goes to its eldest living younger
      line), by choice (once a term the living houses of the realm are weighed: strength, earlier terms, one draw),
      or is standing (nothing passes unless the DM pins it). A seat going to another house is always offered.

The world is a plain dict of made-up or lore names, never read from a file here:
  realms  a list of names
  houses  a list of {"name", "realm" (place in realms), "founded" (year), "span" (years its people live)} and, if
          wanted, "parent" (an earlier house of the realm it branched from), "founder" (the year the first head
          ends, the DM's to state) and "held" (true: the clock is worked and nothing is ever offered for it)
  seats   a list of {"name", "realm", "way" (blood, choice or standing), "holder" (a house of the realm founded in
          year 0, or "" for an empty seat)}; a held house is never offered a seat, nor the loss of one
  shared  if wanted, the names of other modules' lists the state holds. With "contact" there (realms by realms, 1
          when realm i can reach realm j), a seat whose realm has no living house may go to a house of a realm that
          reaches it; without it no seat crosses a realm's edge. "people" is not read yet.

Events: house rises, head ends, head falls, house in trust, house thins, house ends, seat passes. Each is told in a
sentence with no number and is marked unfit, since it concerns a line of people.

What it does not do: bents in a people's choice (H4), marriage and blood (H5), causes taken from the world (H6: an
early end is "by chance"), fuller persons (H7) and ties in a war's memory (H8) are not built; heirs are not yet moved
by how a realm fared; no map is read. Whole numbers only, no clock and
no chance but chance.py.

  python -m worldengine.houses                   (a small made-up world for six centuries; free, nothing is saved)
  python -m worldengine.houses --years 300 --seed 11 --fall 60"""
from __future__ import annotations

import argparse
from pathlib import Path

from . import ROOT, chance, turn
from .state import State

FILE = "config/world_houses.json"
SWITCH = "world_houses"
DEFAULTS = {"gen_share": 35, "gen_least": 18, "gen_most": 150, "jitter": 25, "young": 20, "fall": 20,
            "heirs_none": 80, "heirs_one": 300, "heirs_two": 350, "strength_step": 25, "heir_worth": 200,
            "seat_worth": 300, "term": 30, "sway": 40, "sway_most": 300, "luck": 400, "trust_cost": 200}
LIMITS = {"gen_share": (1, 100), "gen_least": (1, 1000), "gen_most": (1, 1000), "jitter": (0, 49), "young": (0, 100),
          "fall": (0, 10000), "heirs_none": (0, 1000), "heirs_one": (0, 1000), "heirs_two": (0, 1000),
          "strength_step": (1, 1000), "heir_worth": (0, 1000), "seat_worth": (0, 1000), "term": (1, 1000),
          "sway": (0, 1000), "sway_most": (0, 1000), "luck": (0, 1000), "trust_cost": (0, 1000)}
WAYS = ("blood", "choice", "standing")
UNBORN, STANDS, THIN, ENDED = 0, 1, 2, 3                 # a house's stage: not yet risen, standing, thinning, ended
LIVE = (STANDS, THIN)
RISE, END, FALL, TRUST, THINS, OVER, PASS = ("house rises", "head ends", "head falls", "house in trust",
                                             "house thins", "house ends", "seat passes")
PIN = "the DM's pin"
HOUSE_LISTS = ("house_stage", "house_band", "house_trust", "house_strength")
HOUSE_KEYS = ("name", "realm", "founded", "span", "parent", "founder", "held")
SEAT_KEYS = ("name", "realm", "way", "holder")
SPAN = 100000                                            # the longest life, and the latest founding year, read


def on(root: Path = ROOT) -> bool:
    return turn.on(root, SWITCH)


def _sound(out: dict, name: str) -> dict:
    """The numbers, checked: each refusal is one plain line that names where they came from and the key."""
    turn.limited(out, LIMITS, name)
    if out["gen_least"] > out["gen_most"]:
        raise ValueError(f"{name}: gen_least is above gen_most, so no generation could be both; lower gen_least")
    if out["heirs_none"] + out["heirs_one"] + out["heirs_two"] > 1000:
        raise ValueError(f"{name}: heirs_none, heirs_one and heirs_two are shares of a thousand generations and "
                         "must add up to no more than 1000")
    return out


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The numbers: the defaults, the file laid over them, then `over` (the command's flags), all checked the same
    way. Each refusal is one plain line naming the file and the key."""
    path = Path(root, FILE)                              # joined so, not with a slash: this file divides nowhere
    return _sound(turn.laid(path, DEFAULTS, over), path.name)


def _named(value) -> bool:
    """A name the keys and the sentences can carry: words, no digit, no colon, no space at either end."""
    return (isinstance(value, str) and bool(value) and value == value.strip() and ":" not in value
            and not any(ch.isdigit() for ch in value))


def cast(world: dict) -> tuple[list, list, list]:
    """The world, checked: the realms' names, and a row for each house and each seat with its key, its realm's name
    and every optional part filled in. Each refusal is one plain line naming the house or seat and the part."""
    def bad(why: str):
        raise ValueError(f"the world of houses: {why}")
    if not isinstance(world, dict) or any(not isinstance(world.get(k), list) for k in ("realms", "houses", "seats")):
        bad("it must be one { ... } holding three lists: realms, houses and seats")
    realms = world["realms"]
    if not realms or any(not _named(r) for r in realms) or len({r.lower() for r in realms}) != len(realms):
        bad("realms must be one or more different names, each with no digit and no colon")
    houses, seats, keys = [], [], {}
    for what, rows, allowed in (("house", world["houses"], HOUSE_KEYS), ("seat", world["seats"], SEAT_KEYS)):
        for i, row in enumerate(rows):
            label = f"{what} {i + 1}"
            if not isinstance(row, dict):
                bad(f"{label} must be one {{ ... }}")
            for key in sorted(row, key=str):
                if key not in allowed:
                    bad(f"{label}: {key} is not a thing a {what} has")
            if not _named(row.get("name")):
                bad(f"{label}: name must be a name with no digit and no colon")
            if not turn.whole(row.get("realm")) or not 0 <= row["realm"] < len(realms):
                bad(f"{label}: realm must be the place of one of the realms, from 0 to {len(realms) - 1}")
            of = realms[row["realm"]]
            key = f"{what}:{of.lower()}:{row['name'].lower()}"
            if key in keys:
                bad(f"{label}: {key} is there twice")
            if what == "house":
                for part, low in (("founded", 0), ("span", 1)):
                    if not turn.whole(row.get(part)) or not low <= row[part] <= SPAN:
                        bad(f"{label}: {part} must be a whole number from {low} to {SPAN}")
                parent, founder = row.get("parent"), row.get("founder", 0)
                if parent is not None:
                    at = keys.get(f"house:{of.lower()}:{parent.lower()}" if isinstance(parent, str) else "")
                    if at is None or houses[at]["founded"] > row["founded"]:
                        bad(f"{label}: parent must name an earlier house of the same realm, written above it")
                if not turn.whole(founder) or (founder and founder <= row["founded"]) or founder > 2 * SPAN:
                    bad(f"{label}: founder must be the year the first head ends, after the founding year")
                if not isinstance(row.get("held", False), bool):
                    bad(f"{label}: held must be true or false")
                keys[key] = len(houses)
                houses.append({"name": row["name"], "realm": row["realm"], "of": of, "key": key, "founder": founder,
                               "founded": row["founded"], "span": row["span"], "held": row.get("held", False),
                               "parent": -1 if parent is None else at})
            else:
                if row.get("way") not in WAYS:
                    bad(f"{label}: way must be one of {', '.join(WAYS)}")
                holder = row.get("holder", "")
                at = keys.get(f"house:{of.lower()}:{holder.lower()}" if isinstance(holder, str) else "", -1)
                if holder != "" and (at < 0 or houses[at]["founded"] != 0):
                    bad(f"{label}: holder must name a house of the same realm founded in year 0, or be left empty")
                keys[key] = len(seats)
                seats.append({"name": row["name"], "realm": row["realm"], "of": of, "key": key, "way": row["way"],
                              "holder": at})
    return list(realms), houses, seats


def lists(world: dict) -> dict:
    """This module's lists at year 0. For each house: its stage, the band of its head, the year a head held in trust
    comes of age (0 when not in trust) and its strength, 0 to 1000. For each seat: the house that holds it (its
    place in houses, or -1 for none). seat_terms counts terms held, seat by seat and house by house."""
    _, houses, seats = cast(world)
    terms = [0] * (len(seats) * len(houses))
    for s, seat in enumerate(seats):
        if seat["holder"] >= 0:
            terms[s * len(houses) + seat["holder"]] = 1
    return {"house_stage": [UNBORN if h["founded"] else STANDS for h in houses], "house_band": [0] * len(houses),
            "house_trust": [0] * len(houses), "house_strength": [0] * len(houses),
            "seat_holder": [seat["holder"] for seat in seats], "seat_terms": terms}


def bounds(world: dict) -> dict:
    """The least and most each number may be, for the yearly checker (turn.judge)."""
    _, houses, seats = cast(world)
    return {"house_stage": (UNBORN, ENDED), "house_band": (0, 2 ** 40), "house_trust": (0, 2 ** 40),
            "house_strength": (0, 1000), "seat_holder": (-1, len(houses) - 1), "seat_terms": (0, 2 ** 40)}


def gen(span: int, n: dict) -> int:
    """A generation of a people who live `span` years."""
    return max(n["gen_least"], min(n["gen_most"], span * n["gen_share"] // 100))


def _end(seed: int, house: dict, band: int, n: dict) -> int:
    early = gen(house["span"], n) * n["jitter"] // 100
    return (house["founded"] + (band + 1) * gen(house["span"], n) - early
            + chance.pick(seed, "head", house["key"], band, "end", of=2 * early + 1))


def ends(seed: int, house: dict, band: int, n: dict) -> int:
    """The year a head's natural life ends: its place on the house's calendar, a little early or late by a draw on
    the head's key. Nothing of the world is read. The first head's is the DM's, where the world states it."""
    return house["founder"] if band == 0 and house["founder"] else _end(seed, house, band, n)


def grown(seed: int, house: dict, band: int, n: dict) -> int:
    """The year a head comes of age: born up to a generation before the head before them ends, then the young
    share of a life. A head who takes the house sooner holds it in trust. The first head is grown at the founding."""
    if band == 0:
        return house["founded"]
    born = _end(seed, house, band - 1, n) - chance.pick(seed, "head", house["key"], band, "age",
                                                        of=gen(house["span"], n) + 1)
    return born + house["span"] * n["young"] // 100


def heirs(seed: int, house: dict, band: int, n: dict) -> int:
    """How many heirs a head has, 0 to 3, by one draw on the head's key."""
    draw = chance.pick(seed, "head", house["key"], band, "heirs", of=1000)
    return sum(draw >= edge for edge in (n["heirs_none"], n["heirs_none"] + n["heirs_one"],
                                         n["heirs_none"] + n["heirs_one"] + n["heirs_two"]))


def holds(seed: int, house: dict, year: int, n: dict, above: int = -1) -> int:
    """The band of the head who holds the house in a year: the lowest band above `above` (the head who has just
    gone, if any) whose natural end is after the year."""
    if above < 0 and ends(seed, house, 0, n) > year:
        return 0
    band = max(above + 1, 1, (year - house["founded"]) // gen(house["span"], n) - 2)
    while _end(seed, house, band, n) <= year:
        band += 1
    return band


def listing(world: dict, n: dict | None = None) -> list[str]:
    """The register in plain lines, the same every time: each realm, its houses and its seats, with their keys. A
    house that starts after year 0 is shown as a candidate pin for the DM to confirm."""
    realms, houses, seats = cast(world)
    n, out = n or DEFAULTS, []
    for r, realm in enumerate(realms):
        out.append(realm)
        for h in (h for h in houses if h["realm"] == r):
            out.append(f"  {h['key']}: House {h['name']}, from year {h['founded']}, a generation of "
                       f"{gen(h['span'], n)} years"
                       + (f", a younger line of House {houses[h['parent']]['name']}" if h["parent"] >= 0 else "")
                       + (", held: nothing is offered for it" if h["held"] else "")
                       + (f" (candidate pin: house rises, year {h['founded']})" if h["founded"] else ""))
        for s in (s for s in seats if s["realm"] == r):
            out.append(f"  {s['key']}: {s['name']}, " + ("never passes unless pinned, " if s["way"] == "standing"
                                                        else f"passes by {s['way']}, ")
                       + (f"held by House {houses[s['holder']]['name']}" if s["holder"] >= 0 else "empty"))
    return out


def _rules(hand) -> dict:
    """The numbers as they stand this year, the DM's rulings on them counted and checked."""
    return _sound({key: hand.number(key) for key in DEFAULTS}, "a ruling on the numbers of houses")


def _houses(houses: list):
    def work(hand):
        n, year, seed = _rules(hand), hand.year, hand.seed
        stage, band, trust, strength = (hand.write(name) for name in HOUSE_LISTS)
        holder = hand.last("seat_holder")
        pins = {(kind, p["subject"]): p for kind in (RISE, END, FALL, OVER) for p in hand.pinned(kind)}

        def say(house, kind, subject, line, **more) -> bool:
            pin = pins.get((kind, subject))
            if pin is not None:
                line, more = pin["line"], {**more, "causes": (PIN,), "rank": 1}
            elif house["held"]:
                return True                              # a held line is worked by the clock alone: nothing is offered
            return hand.offer(kind, subject, line, fit=False, **more)

        for h, house in enumerate(houses):
            key, who = house["key"], f"House {house['name']} of {house['of']}"
            if stage[h] == ENDED:
                continue
            if stage[h] == UNBORN:
                if (year >= house["founded"] or (RISE, key) in pins) and say(
                        house, RISE, key, f"House {house['name']} rose in {house['of']}.", rank=2):
                    stage[h], band[h] = STANDS, holds(seed, house, year, n)
                continue
            if 0 < trust[h] <= year:
                trust[h] = 0                             # the head has come of age
            head, gone = f"head:{key}:{band[h]}", False
            if ends(seed, house, band[h], n) <= year or (END, head) in pins:
                gone = say(house, END, head, f"The head of {who} came to the end of a long life.")
            elif (FALL, head) in pins or (not house["held"]
                                          and hand.under("fall", head, odds=n["fall"], out_of=10000)):
                gone = say(house, FALL, head, f"The head of {who} died before their time.", rank=2)
            last = heirs(seed, house, band[h], n) == 0
            kin = any(k["parent"] == h and stage[i] in LIVE for i, k in enumerate(houses))
            if (OVER, key) in pins or (gone and last and stage[h] == THIN and not kin and not house["held"]):
                if say(house, OVER, key, f"{who} ended with no heir.", causes=("no heir of the house",), rank=1):
                    stage[h], trust[h], strength[h] = ENDED, 0, 0
                    continue                             # dropped, the house goes on through a cousin, below
            if gone:
                if not last:
                    stage[h] = STANDS
                elif say(house, THINS, key, f"{who} had no heir and passed to a cousin.",
                         causes=("no heir of the body",)):
                    stage[h] = THIN
                band[h] = holds(seed, house, year, n, above=band[h])
                age = grown(seed, house, band[h], n)
                trust[h] = age if age > year and say(
                    house, TRUST, key, f"The new head of {who} was not yet of age, and the house was held in "
                    "trust.") else 0
            want = min(1000, heirs(seed, house, band[h], n) * n["heir_worth"] + holder.count(h) * n["seat_worth"])
            strength[h] += max(-n["strength_step"], min(n["strength_step"], want - strength[h]))
    return work


def _seats(realms: list, houses: list, seats: list, reach: bool):
    count = len(houses)
    index = {house["key"]: h for h, house in enumerate(houses)}

    def work(hand):
        n, year = _rules(hand), hand.year
        stage, trust, strength = (hand.now(name) for name in ("house_stage", "house_trust", "house_strength"))
        holder, terms = hand.write("seat_holder"), hand.write("seat_terms")
        contact = hand.last("contact") if reach else ()
        asked = {p["subject"]: p for p in hand.pinned(PASS) if p.get("other") in index}
        free = [h for h, k in enumerate(houses) if stage[h] in LIVE and not k["held"]]   # a held house is never offered
        for s, seat in enumerate(seats):
            key, was, home, way = seat["key"], holder[s], seat["realm"], seat["way"]
            alive = was >= 0 and stage[was] in LIVE

            def standing(h: int, s=s, key=key) -> int:
                luck = hand.draws("choice", key, houses[h]["key"])[0] * (n["luck"] + 1) // chance.TOP
                return (strength[h] + min(n["sway_most"], terms[s * count + h] * n["sway"]) + luck
                        - (n["trust_cost"] if trust[h] else 0))
            pin, to, cause = asked.get(key), -1, "the choice of the houses"
            if pin is not None:
                to, cause = index[pin["other"]], PIN
            elif way == "standing" or (alive and (way == "blood" or houses[was]["held"] or year % n["term"])):
                continue
            else:
                kin = [h for h in free if way == "blood" and 0 <= was == houses[h]["parent"]]
                field = ([h for h in free if houses[h]["realm"] == home]
                         or [h for h in free if contact and contact[houses[h]["realm"] * len(realms) + home] == 1])
                if kin:
                    to, cause = min(kin, key=lambda h: (houses[h]["founded"], h)), "the elder line ended"
                elif field:
                    to = min(field, key=lambda h: (-standing(h), houses[h]["key"]))
            if to < 0:
                continue
            if to == was and pin is None:
                terms[s * count + was] += 1              # the same house again: a term more, and nothing to offer
            elif hand.offer(PASS, key, pin["line"] if pin else f"House {houses[to]['name']} took {seat['name']} of "
                            f"{seat['of']}.", other=houses[to]["key"], causes=(cause,), rank=1 if pin else 2,
                            fit=False):
                holder[s] = to
                terms[s * count + to] += 1
            elif alive:
                terms[s * count + was] += 1              # dropped: the seat stays where it was for another term
    return work


def steps(world: dict, shared=None) -> list:
    """The two steps of the year, houses first and then seats. `shared` names the other modules' lists the state
    holds (world["shared"] when not given); "contact" is read, as it stood last year, only when it is named."""
    realms, houses, seats = cast(world)
    reach = "contact" in (world.get("shared", ()) if shared is None else shared)
    return [turn.Step("houses", _houses(houses), last=("seat_holder",), writes=HOUSE_LISTS),
            turn.Step("seats", _seats(realms, houses, seats, reach), last=("contact",) if reach else (),
                      now=("house_stage", "house_trust", "house_strength"), writes=("seat_holder", "seat_terms"))]


def made_up() -> dict:
    """A small world with no lore in it: three realms, nine houses and three seats, one for each way of passing."""
    house = lambda name, realm, founded, span, **more: dict(name=name, realm=realm, founded=founded, span=span, **more)
    return {"realms": ["Amber", "Birch", "Cedar"],
            "houses": [house("Alder", 0, 0, 70), house("Bryn", 0, 120, 70, parent="Alder"), house("Corr", 0, 0, 70),
                       house("Dace", 1, 0, 110), house("Elm", 1, 0, 110), house("Fenn", 1, 200, 110),
                       house("Garr", 2, 0, 400, held=True), house("Hale", 2, 0, 60), house("Ives", 2, 90, 60)],
            "seats": [{"name": "the crown", "realm": 0, "way": "blood", "holder": "Alder"},
                      {"name": "the speaker's chair", "realm": 1, "way": "choice", "holder": "Dace"},
                      {"name": "the old throne", "realm": 2, "way": "standing", "holder": "Garr"}]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m worldengine.houses", description=__doc__, exit_on_error=False,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--years", type=int, default=600, help="how many years to run (600)")
    ap.add_argument("--seed", type=int, default=7, help="the world's seed (7)")
    for key, (low, high) in LIMITS.items():
        ap.add_argument("--" + key, type=int, help=f"in place of {key} in {FILE}, {low} to {high}")
    try:
        a = ap.parse_args(argv)
        if not 0 <= a.years <= 10000 or not -2 ** 62 <= a.seed <= 2 ** 62:
            raise ValueError("--years must be from 0 to 10000, and --seed a whole number of no more than 18 digits")
        rules = numbers(over={key: getattr(a, key) for key in LIMITS if getattr(a, key) is not None})
    except (argparse.ArgumentError, ValueError) as e:
        return turn.refused(e)
    world = made_up()
    _, houses, seats = cast(world)
    print("Houses and seats on a made-up world. Free: no model is called and nothing is saved. The switch "
          f"world_houses is {'on' if on() else 'off'}.\n")
    print("\n".join(listing(world, rules)))
    run = turn.Run(State(0, lists(world)), steps(world), a.seed, rules,
                   check=lambda before, after, out, law: turn.judge(before, after, out, law, bounds=bounds(world)))
    run.to(a.years)
    for century in range((a.years + 99) // 100):
        told = [e for e in run.told() if e["year"] // 100 == century]
        print(f"\nYears {century * 100} to {century * 100 + 99}: {sum(e['rank'] == 3 for e in told)} quiet "
              "changes within houses (a head's natural end, a trust, a cousin)")
        for e in told:
            if e["rank"] < 3:
                print(f"  Year {e['year']}: {e['line']}")
    print(f"\nAfter {a.years} years:")
    got = run.state.lists
    for h, house in enumerate(houses):
        print(f"  House {house['name']} of {house['of']}: "
              f"{('not yet risen', 'standing', 'thinning', 'ended')[got['house_stage'][h]]}, head "
              f"{got['house_band'][h] + 1} of its line, strength {got['house_strength'][h]}")
    for seat, at in zip(seats, got["seat_holder"]):
        print(f"  {seat['name']} of {seat['of']}: " + (f"House {houses[at]['name']}" if at >= 0 else "empty"))
    print("The yearly checker found no fault." if not run.faults else f"THE CHECKER FOUND {len(run.faults)} FAULTS.")
    print("Chain " + run.chain[a.years])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
