"""The land under the yearly turn: provinces, who touches whom, how many days lie between, and who holds what.

Every system that counts by province (food, grievance, trade, sickness, choices, war, towns) reads the same few things
of a world, checked here once. A world is the age's (age.py: `realms`, `rivers`, `routes`, `leaders`) with
these added:

  provinces   one each: `name` in words, `realm` (its holder at the start, by place in the list), `people`, `room` (how
              many it feeds in a usual year), `kind` (one of KINDS), `coast` (true or false), `zone` (by place in zones)
  zones       the names of the stretches of country that share their weather
  borders     (a, b, sides, how): two provinces, the lower first, the hex sides they share, and "land" or "sea"
  days        provinces by provinces, row after row: whole days from seat to seat, or FAR where there is no way

The step `holding` is the only writer of `holder`. A province changes hands only by the DM's keep or pin (kind
"taking", the province the subject, the realm that takes it the other party): the run may offer one, never apply it. `made_up` is a world of eight realms and twenty-four provinces, no place of the DM's in it. Whole numbers
only."""
from __future__ import annotations

from . import age, chance, hexes, turn

KINDS = ("open", "hills", "forest", "marsh", "mountains", "desert")
HOW = ("land", "sea")
FAR = -1
TAKING = "taking"


def has(world: dict, name: str) -> bool:
    """Is this list in the state beside the caller's own? `reads` names what the joined world offers; a module that
    finds a list missing works with its own plain default."""
    return name in world.get("reads", ())


def check(world: dict) -> dict:
    """The world's land, checked: each refusal is one plain line."""
    age.check(world)
    count, places, zones = len(world["realms"]), world.get("provinces"), world.get("zones")
    words = lambda v: isinstance(v, str) and v.strip() == v != "" and not any(ch.isdigit() for ch in v)
    if not isinstance(zones, list) or not zones or not all(words(z) for z in zones) or len(set(zones)) != len(zones):
        raise ValueError("a land needs zones: different names, in words, with no number in them")
    if not isinstance(places, list) or not places:
        raise ValueError("a land needs provinces")
    for p in places:
        if not isinstance(p, dict) or not words(p.get("name")):
            raise ValueError("a province needs a name in words, with no number in it")
        for key, most in (("realm", count - 1), ("zone", len(zones) - 1), ("people", 10 ** 9), ("room", 10 ** 9)):
            if not turn.whole(p.get(key)) or not 0 <= p[key] <= most:
                raise ValueError(f"{p['name']}: {key} must be a whole number from 0 to {most:,}")
        if p.get("kind") not in KINDS or p.get("coast") not in (True, False):
            raise ValueError(f"{p['name']}: kind is one of {', '.join(KINDS)}, and coast is true or false")
    names = [p["name"] for p in places]
    if len(set(names)) != len(names):
        raise ValueError("two provinces share a name")
    size, seen = len(places), set()
    if not isinstance(world.get("borders"), (list, tuple)):
        raise ValueError("a land needs its borders: a list, empty when no two provinces touch")
    for row in world["borders"]:
        if (not isinstance(row, (list, tuple)) or len(row) != 4 or not all(turn.whole(n) for n in row[:3])
                or not 0 <= row[0] < row[1] < size or row[2] < 1 or row[3] not in HOW):
            raise ValueError("a border is two provinces, the lower first, the sides they share, and land or sea")
        if (row[0], row[1], row[3]) in seen:
            raise ValueError(f"the border of {names[row[0]]} and {names[row[1]]} by {row[3]} is written twice")
        seen.add((row[0], row[1], row[3]))
    days = world.get("days")
    if not isinstance(days, list) or len(days) != size * size or any(not turn.whole(d) or d < FAR for d in days):
        raise ValueError("days must be one whole number for each pair of provinces, or -1 where there is no way")
    for a in range(size):
        if days[a * size + a] != 0 or any(days[a * size + b] != days[b * size + a] for b in range(a)):
            raise ValueError(f"days from {names[a]} must be nothing to itself and the same both ways")
    return world


def near(world: dict) -> list[list[int]]:
    """Each province's neighbours by any border, in order."""
    out = [set() for _ in world["provinces"]]
    for a, b, _sides, _how in world["borders"]:
        out[a].add(b)
        out[b].add(a)
    return [sorted(s) for s in out]


def fronts(world: dict, holder: list) -> list[tuple]:
    """The land borders between two holders this year: (lower realm, higher realm, its province, the other's, sides)."""
    out = []
    for a, b, sides, how in world["borders"]:
        one, two = holder[a], holder[b]
        if how == "land" and one != two:
            out.append((one, two, a, b, sides) if one < two else (two, one, b, a, sides))
    return sorted(out)


def share(total: int, weights: list) -> list[int]:
    """`total` dealt out in proportion to whole weights, nothing lost: the odd ones go to the largest remainders, the
    earlier first. All to nobody when every weight is nothing."""
    return hexes.share(max(0, total), weights)


def lists(world: dict) -> dict:
    return {"holder": [p["realm"] for p in check(world)["provinces"]]}


def bounds(world: dict) -> dict:
    return {"holder": (0, len(world["realms"]) - 1)}


def steps(world: dict) -> list:
    names, realms = [p["name"] for p in check(world)["provinces"]], world["realms"]

    def holding(hand):
        holder = hand.write("holder")
        for pin in hand.pinned(TAKING):
            if pin["subject"] not in names or pin.get("other") not in realms:
                continue
            p, to = names.index(pin["subject"]), realms.index(pin["other"])
            if holder[p] != to and hand.offer(TAKING, names[p], pin["line"], other=realms[to], causes=(age.PIN,),
                                              rank=1):
                holder[p] = to

    return [turn.Step("holding", holding, writes=("holder",))]


def made_up() -> dict:
    """The eight made-up realms of age.py with three provinces each, in a circle: a realm's seat, its fields and
    its edge. Neighbouring realms touch by land, except across two straits; four zones of weather."""
    world = age.made_up()
    ends, kinds = ("seat", "fields", "edge"), ("open", "hills", "forest", "marsh", "mountains", "open", "hills", "desert")
    places = []
    for r, realm in enumerate(world["realms"]):
        for k, (end, part) in enumerate(zip(ends, (300, 500, 200))):
            places.append({"name": f"{realm} {end}", "realm": r, "people": world["people"][r] * part // 1000,
                           "room": world["room"][r] * part // 1000, "kind": kinds[(r + k) % 8] if k else "open",
                           "coast": k == 2 or r % 2 == 0, "zone": r // 2})
    rows = []
    for r in range(8):
        seat, after = 3 * r, 3 * ((r + 1) % 8)
        rows += [(seat, seat + 1, 6, "land"), (seat + 1, seat + 2, 5, "land")]
        rows.append((min(seat + 2, after), max(seat + 2, after), 4, "sea" if r in (3, 7) else "land"))
    size = len(places)
    days = [FAR] * (size * size)
    for i in range(size):
        days[i * size + i] = 0
    for a, b, _sides, how in rows:
        days[a * size + b] = days[b * size + a] = (6 if how == "sea" else 4) + chance.pick(24, "days", a, b, of=5)
    for m in range(size):                                # the shortest way through each province in turn
        for a in range(size):
            for b in range(size):
                one, two, now = days[a * size + m], days[m * size + b], days[a * size + b]
                if one != FAR and two != FAR and (now == FAR or one + two < now):
                    days[a * size + b] = one + two
    world.update(provinces=places, zones=["the north", "the east", "the south", "the west"],
                 borders=sorted(rows), days=days)
    return world
