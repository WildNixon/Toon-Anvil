"""The year's campaigns (blocks W5, T3, V12's tiredness, and the home Y4 gives a battle): for each war that relations
has open, where the soldiers go, how they are fed on the way, whom they meet and what a siege does.

A war is relations' own (relations.py): it alone says when one comes, between whom, how long it lasts and what
peace is made. Here, once a year for each open war, both realms split their soldiers over the borders they
share (fronts.py). At each border the stronger party marches: slower than a lone traveller, with some days of
food carried. Past that it eats what it finds in the province it stands in; where it finds nothing it goes hungry,
loses men and turns back. If the other side meets it, one battle is fought at a small number of bands
(battle.py, its rolls untouched), each with its own seed from the world's seed, the year, the place and both
parties. An army that wins, or that nobody met, sits down before the place: days of food outside against days of food
inside, lengthened by walls and by a fort. A siege may last from one year into the next. When the food inside is gone
the place is lost, and that is only OFFERED, as the event "taking": nothing here changes who holds anything, and
the year is fought by who held what when it began, so that keeping a taking undoes nothing of the siege that won it.
The dead are taken from the provinces the soldiers came from.

It writes `fallen`, `eaten` and `siege`, and for itself `siege_by` (who sits before a place, or -1) and `siege_fell`
(the first year of the war in which the place last fell: it is not fought over twice in one war). For the peace it
keeps `war_field`, what each side has won in a war that is on: the battles it had the better of and the places that
opened their gates to its army, and how many battles neither had. The war's last year counts, since the year's
campaigns come before its peace (relations.py).
It moves no people and no food: the granary takes both off. A list that is not there gets a plain default (land.py
`has`). A realm crosses water only with ships, rung 1 of the ladder or more. `world["commanders"]`, if given, is
{realm: {"name", "skill" 0 to 3}} (commander.py); a province's own `fort`, 0 to 4, may be given, and town walls that
stand (towns.py) count as one grade more.

What it does not do: no single days are told, no fleets fight, nobody is taken prisoner, allies do not come, nobody
hires soldiers, and an army remembers nothing but the war's years. A pinned battle is fought and told in the DM's
own line, but who wins it is still the battle's to say. How long real sieges lasted has no source here. The world it
is tried on is made up and proves nothing about the DM's map. Whole numbers only.

  python -m worldengine.campaign                  (a made-up world at war, on its own; free, nothing is saved)
  python -m worldengine.campaign --years 600 --seed 7"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import magic

from . import ROOT, battle, commander, events, fronts, land, relations, towns, turn
from .commander import COMMANDER_DEFAULTS, COMMANDER_LIMITS
from .fronts import FRONTS_DEFAULTS, FRONTS_LIMITS
from .state import State

FILE = "config/world_war.json"
SWITCH = "world_war"
DEFAULTS = {"campaign_share": 20, "campaign_pace": 1600, "campaign_carry": 10, "campaign_season": 180,
            "campaign_forage": 400, "campaign_turn_back": 12, "campaign_hunger": 10, "campaign_camp": 30,
            "campaign_slain": 600, "campaign_tired_day": 3, "campaign_tired_hungry": 15, "campaign_tired_year": 25,
            "campaign_tired_most": 400, "campaign_refuse": 400, "campaign_guard": 10, "campaign_bands": 12,
            "campaign_band": 100, "campaign_great": 70, "campaign_great_siege": 650,
            "campaign_foot": 5, "campaign_pikes": 2, "campaign_riders": 2, "campaign_archers": 3, "campaign_behind": 300,
            "campaign_refuge": 300, "campaign_wall_days": 30, "campaign_fort_days": 60, "campaign_siege_most": 900,
            "campaign_rain": 3,
            **FRONTS_DEFAULTS, **COMMANDER_DEFAULTS}
LIMITS = {"campaign_share": (0, 300), "campaign_pace": (100, 20000), "campaign_carry": (0, 365),
          "campaign_season": (1, 365), "campaign_forage": (0, 1000), "campaign_turn_back": (0, 365),
          "campaign_hunger": (0, 1000), "campaign_camp": (0, 500), "campaign_slain": (0, 1000),
          "campaign_tired_day": (0, 100), "campaign_tired_hungry": (0, 1000), "campaign_tired_year": (0, 1000),
          "campaign_tired_most": (0, 900), "campaign_refuse": (0, 1000), "campaign_guard": (0, 1000),
          "campaign_bands": (1, 40),
          "campaign_band": (1, 100000), "campaign_great": (0, 1000), "campaign_great_siege": (0, 1000),
          "campaign_foot": (0, 100),
          "campaign_pikes": (0, 100), "campaign_riders": (0, 100), "campaign_archers": (0, 100),
          "campaign_behind": (0, 1000), "campaign_refuge": (1, 1000), "campaign_wall_days": (0, 365),
          "campaign_fort_days": (0, 1000), "campaign_siege_most": (1, 3650), "campaign_rain": (0, 6),
          **FRONTS_LIMITS, **COMMANDER_LIMITS}
MIX = (("heavy_foot", "campaign_foot"), ("pikes", "campaign_pikes"), ("light_riders", "campaign_riders"),
       ("archers", "campaign_archers"))                  # the plain order: the first named stand in front
OWN = ("fallen", "eaten", "siege", "siege_by", "siege_fell")
FIELD = "war_field"                                      # a pair at SIX * (i * realms + j), the lower realm first: the
SIX = 6                                                  # war's first year, battles won by i, by j, places by i, by
                                                         # j, and battles that neither had
NOW, LAST = ("yield", "walls", "called", "sick", "wet", "ill"), ("pop", "store", "rung", "war_now", "built")
KINDS = ("battle", "siege", "retreat")
LANDING, YEAR = "ford", 365
LEAST_UNITS, MOST_UNITS = 40, 200                        # a small realm splits finely, a great one quickly
FOUGHT = ("{a} came against {d} at {p}, and had the field.", "{d} met {a} at {p}, and held the field.",
          "{a} and {d} met at {p}, and neither had the field.")
SIEGE = "{a} sat down before {p}, which {d} holds."
RETREAT = "The army of {a} found too little to eat in {p}, and turned back."
TAKING = "{p} opened its gates to {a} when its food was gone; only the DM's word can make it {a}'s."
PIN = "the DM's pin"


def on(root: Path = ROOT) -> bool:
    return turn.on(root, SWITCH)


def _sound(out: dict, name: str) -> dict:
    """The numbers, checked: each refusal is one plain line that names where they came from and the key."""
    turn.limited(out, LIMITS, name)
    if not any(out[key] for _, key in MIX):
        raise ValueError(f"{name}: campaign_foot, campaign_pikes, campaign_riders and campaign_archers are all 0: an "
                         "army needs soldiers of some kind")
    if out["campaign_carry"] > out["campaign_season"]:
        raise ValueError(f"{name}: campaign_carry is more than campaign_season: an army would carry food for longer "
                         "than it is out")
    if out["campaign_forage"] + out["campaign_behind"] > 1000:
        raise ValueError(f"{name}: campaign_forage and campaign_behind come to more than 1000: the same food would be "
                         "both outside the walls and behind them")
    return out


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The defaults, the file laid over them, then `over`; the fronts' and the commander's numbers are among them."""
    path = Path(root, FILE)
    return _sound(turn.laid(path, DEFAULTS, over), path.name)


def leaders(world: dict) -> dict:
    """{realm's place: (the commander's name, his skill)}, checked."""
    out, given = {}, world.get("commanders", {})
    if not isinstance(given, dict):
        raise ValueError("commanders must be one { ... } of realms, each with a name and a skill")
    for realm in sorted(given, key=str):
        c = given[realm]
        if realm not in world["realms"]:
            raise ValueError(f"commanders names {realm}, which is not a realm of this world")
        if (not isinstance(c, dict) or not isinstance(c.get("name"), str) or not c["name"].strip()
                or any(ch.isnumeric() for ch in c["name"]) or not turn.whole(c.get("skill"))
                or not 0 <= c["skill"] <= commander.MOST_SKILL):
            raise ValueError(f"the commander of {realm} needs a name in words and a skill from 0 to "
                             f"{commander.MOST_SKILL}")
        out[world["realms"].index(realm)] = (c["name"], c["skill"])
    return out


def forts(world: dict) -> list[int]:
    """Each province's fort, `fort` 0 (none, or not said) to 4 (a citadel), by its grade."""
    out = [p.get("fort", 0) for p in world["provinces"]]
    for p, level in zip(world["provinces"], out):
        if not turn.whole(level) or not 0 <= level < len(towns.FORTS):
            raise ValueError(f"{p['name']}: fort must be a whole number from 0 to {len(towns.FORTS) - 1}")
    return out


def lists(world: dict) -> dict:
    size = len(land.check(world)["provinces"])
    return {**{name: [-1 if name == "siege_by" else 0] * size for name in OWN},
            FIELD: [0] * (SIX * len(world["realms"]) ** 2)}


def bounds(world: dict) -> dict:
    return {"fallen": (0, 10 ** 9), "eaten": (0, 10 ** 12), "siege": (0, LIMITS["campaign_siege_most"][1]),
            "siege_by": (-1, len(world["realms"]) - 1), "siege_fell": (0, 2 ** 40),
            FIELD: (0, 2 ** 40)}


def fed(men: int, days: int, carried: int, larder: int) -> tuple:
    """An army that must eat for so many days: (days gone hungry, days of carried food left, food taken). `larder` and
    what is taken are in person-years. It eats what it carries first."""
    own = min(days, carried)
    want = men * (days - own)
    took = min(want, larder * YEAR)
    return -(-(want - took) // men), carried - own, -(-took // YEAR)


def holds(people: int, store: int, walls: int, forts: int, n: dict) -> int:
    """How many days a place can be shut up before its food is gone: what is behind the walls, for those who fled
    there, and longer with each grade of its walls and of its fort (T3)."""
    days = store * n["campaign_behind"] * YEAR // max(1, people * n["campaign_refuge"])
    return min(n["campaign_siege_most"], days + walls * n["campaign_wall_days"] + forts * n["campaign_fort_days"])


def bands(men: int, greater: int, n: dict) -> list:
    """An army as the battle counts it: the greater of the two is never more than `campaign_bands` bands."""
    per = max(n["campaign_band"], -(-greater // n["campaign_bands"]))
    dealt = land.share(max(1, (men + per // 2) // per), [n[key] for _, key in MIX])
    return [[kind, k] for (kind, _), k in zip(MIX, dealt) if k]


def _borders(world: dict, holder: list, war: list, ships: list, fell: list) -> list[dict]:
    """Every border at war this year: the two sides, the lower realm first, and whether it is crossed by land or sea.
    A border no road reaches, a sea neither has ships for, and a place that already fell in this war are left out."""
    count, size, out = len(ships), len(holder), []
    for i in range(count):
        for j in range(i + 1, count):
            ends, since, first, code = war[4 * (i * count + j):4 * (i * count + j) + 4]
            if not ends:
                continue
            seen = []
            for x, y, _sides, how in sorted(world["borders"], key=lambda b: (b[3], b)):     # land before sea
                one, two = (x, y) if holder[x] == i else (y, x)
                if ((holder[one], holder[two]) == (i, j) and (one, two) not in seen
                        and world["days"][one * size + two] >= 0 and since not in (fell[one], fell[two])
                        and (how == "land" or ships[i] or ships[j])):
                    seen.append((one, two))
                    out.append({"sides": (i, j), "at": (one, two), "how": how, "since": since, "sent": [0, 0],
                                "why": relations.TERMS[code - 1][0] if code else "the war between them",
                                "first": i if first == 1 else j})
    return out


def steps(world: dict) -> list:
    places, realms = land.check(world)["provinces"], world["realms"]
    size, count, names = len(places), len(realms), [p["name"] for p in places]
    days, lead = world["days"], leaders(world)
    now, last = [k for k in NOW if land.has(world, k)], [k for k in LAST if land.has(world, k)]
    strong = forts(world)
    r, system = battle.rules(), magic.load()
    book = world.get("battle_book")                      # where each battle's account goes, for whoever asks for it

    def campaigns(hand):
        n = _sound({key: hand.number(key) for key in DEFAULTS}, "a ruling on the numbers of war")
        before, before_by, holder = hand.last("siege"), hand.last("siege_by"), hand.last("holder")
        fallen, eaten, siege, by, fell = (hand.write(k) for k in OWN)
        fallen[:], eaten[:], siege[:], by[:] = [0] * size, [0] * size, [0] * size, [-1] * size
        pins = {(kind, p["subject"], p.get("other", "")): p["line"] for kind in KINDS for p in hand.pinned(kind)
                if p["subject"] in names}
        kept = {p["subject"]: p["other"] for p in hand.pinned(land.TAKING) if p.get("other") in realms}
        shut = {(a, p) for p, a in enumerate(before_by) if a >= 0}                   # who sat before what
        war = hand.last("war_now") if "war_now" in last else [0] * (4 * count * count)
        field = hand.write(FIELD)
        for at in [at for at in range(0, len(field), SIX) if field[at]]:             # a war that is over leaves it
            if field[at] != war[at // SIX * 4 + 1]:
                field[at:at + SIX] = [0] * SIX
        if not any(war) and not pins:
            return

        def count_in(x: int, y: int, what: int) -> None:
            """A battle (1) or a place (3) that x won from y, or a battle that neither had (5): kept only while the two
            are at war."""
            at = min(x, y) * count + max(x, y)
            if war[4 * at]:
                field[SIX * at] = war[4 * at + 1]
                field[SIX * at + what + (x > y and what < 5)] += 1

        def given(name: str, plain):
            """A list another part writes, or the plain default where that part is not there."""
            return hand.now(name) if name in now else hand.last(name) if name in last else plain
        pop = given("pop", [p["people"] for p in places])
        store, harvest = given("store", [m // 2 for m in pop]), given("yield", [1000] * size)
        walls, sick, wet, built = (given(k, [0] * size) for k in ("walls", "sick", "wet", "built"))
        homes = [[pop[p] if holder[p] == x else 0 for p in range(size)] for x in range(count)]
        under = given("called", [sum(h) * n["campaign_share"] // 1000 for h in homes])
        ships = [v >= 1 for v in given("rung", [0] * count)]
        seat = [max(range(size), key=lambda p: (h[p], -p)) for h in homes]
        lost, answered, went, ill = [0] * count, [], [], given("ill", [0] * size)

        def pinned(kind: str, p: int, a: int):
            return pins.get((kind, names[p], realms[a])) or pins.get((kind, names[p], ""))

        def say(kind: str, p: int, a: int, line: str, causes: tuple, rank: int) -> bool:
            own = pinned(kind, p, a)
            if own:
                answered.append((kind, p))
            return hand.offer(kind, names[p], own or line.format(a=realms[a], d=realms[holder[p]], p=names[p]),
                              other=realms[a], causes=(PIN,) if own else causes, rank=1 if own else rank)

        def way(x: int, y: int) -> int:
            """Days from province to province for an army, slower than a lone traveller."""
            return -(-max(0, days[x * size + y]) * n["campaign_pace"] // 1000)

        def guard(p: int) -> int:
            """The townspeople who would man a place's walls: fewer soldiers than that cannot shut it up."""
            return pop[p] * n["campaign_guard"] // 1000

        def larder(p: int) -> int:
            """What an army can still find to eat in a province this year, outside its walls."""
            found = store[p] * n["campaign_forage"] // 1000 * min(1000, harvest[p]) // 1000
            return max(0, found - eaten[p])

        def meet(a: int, p: int, start: int, men: int, foe: int, how: str, tired: int, wear: int) -> tuple:
            """The one battle of a meeting: (who had the field, the dead of each side, the commanders' reasons)."""
            d, great = holder[p], max(men, foe)
            field = {"land": LANDING if how == "sea" else fronts.GROUND[places[p]["kind"]], "year": hand.year,
                     "sky": ("rain",) if "wet" in now and wet[places[p]["zone"]] >= n["campaign_rain"] else ()}
            plain = [{"name": realms[x], "bands": bands(m, great, n), "skill": 1000 - t}
                     for x, m, t in ((a, men, tired), (d, foe, wear))]
            plain[1]["defends"] = True
            pair, said = list(plain), ()
            for s, x in enumerate((a, d)):
                name, skill = lead.get(x, ("", 0))
                if skill:
                    army, why = commander.plan(plain[s], plain[1 - s], skill, hand.seed, hand.year, start, p, a, d, r=r,
                                               system=system, n=n, side=s, **field)
                    pair[s], said = {**army, "leader": name}, (*said, f"{name} {why}")
            draw = hand.draws("battle", names[start], names[p], realms[a], realms[d])[0]
            got = battle.fight(*pair, r, system, commander.real(draw), **field)
            if book is not None:
                book[hand.year, names[p], realms[a]] = {"winner": got["winner"], "told": battle.account(got)}
            dead = [m * got["dead"][s] // got["start"][s] * n["campaign_slain"] // 1000
                    for s, m in enumerate((men, foe))]
            return got["winner"], dead, said

        def great(men: int, share: str, a: int, d: int) -> int:
            """The rank of a battle, by its dead, or of a siege, by the besiegers: notable when they are so large a part
            of all the soldiers of both realms. It goes by their own armies and not by heads, so a small world has
            its great battles too; and not by who was there, for two realms at war send nearly all they have."""
            return 2 if men * 1000 >= n[share] * (under[a] + under[d]) else 3

        def march(a: int, start: int, p: int, men: int, foe: int, how: str, since: int, why: str) -> None:
            """One army of a's goes from `start` into p; `foe` soldiers were sent to meet it. An event the DM
            dropped leaves the year as if this army had not gone, and a siege as it stood."""
            d, sat = holder[p], before[p] if before_by[p] == a else 0
            there = 0 if sat else way(start, p)
            hungry, carried, ate = fed(men, there, n["campaign_carry"], larder(p))
            wear = min(n["campaign_tired_most"], max(0, hand.year - since - 1) * n["campaign_tired_year"])
            tired = min(n["campaign_tired_most"], wear + hungry * n["campaign_tired_hungry"]
                        + (0 if sat else way(seat[a], start) + there) * n["campaign_tired_day"])
            camp = n["campaign_camp"] * (2 if sick[p] else 1)
            gone = min(men, men * camp // 1000 + men * hungry * n["campaign_hunger"] // 1000)
            cost, left, stands, causes = [gone, foe * camp // 1000], men - gone, foe - foe * camp // 1000, (why,)
            must, met = pinned("siege", p, a) or pinned("retreat", p, a), False

            def close(days_sat: int = 0) -> None:
                lost[a], lost[d], eaten[p] = lost[a] + cost[0], lost[d] + cost[1], eaten[p] + ate
                if days_sat:
                    siege[p], by[p] = min(days_sat, n["campaign_siege_most"]), a

            def as_it_was() -> None:
                if sat:
                    siege[p], by[p] = sat, a
            if left < 1 or hungry > n["campaign_turn_back"] or why == PIN and pinned("retreat", p, a):
                told = say("retreat", p, a, RETREAT, (why, "no food on the march"), 3)
                return close() if told else as_it_was()
            if stands and (sat or stands * 1000 >= left * n["campaign_refuse"] or pinned("battle", p, a)):
                won, dead, said = meet(a, p, start, left, stands, how, tired, wear)
                causes = (why, *said)
                if not say("battle", p, a, FOUGHT[2 if won is None else won], causes,
                           great(sum(dead), "campaign_great", a, d)):
                    return as_it_was()
                count_in(*((d, a) if won == 1 else (a, d)), 5 if won is None else 1)
                met, cost, left = True, [cost[0] + dead[0], cost[1] + dead[1]], left - dead[0]
                if (won != 0 or left < 1) and not must:
                    return close()
            if by[p] not in (-1, a) or left < 1 or not must and left < guard(p):
                return close()                           # another army sits there already, or this one is too small
            stay = max(1, n["campaign_season"] - there)
            hungry, _, more = fed(left, stay, carried, max(0, larder(p) - ate))
            if (hungry > n["campaign_turn_back"] or pinned("retreat", p, a)) and not pinned("siege", p, a):
                if say("retreat", p, a, RETREAT, (*causes, "no food before the walls"), 3):
                    ate, cost[0] = ate + more, cost[0] + min(left, left * hungry * n["campaign_hunger"] // 1000)
                    return close()
                return close(sat) if met else as_it_was()
            if (not sat or pinned("siege", p, a)) and not say(
                    "siege", p, a, SIEGE, causes, great(left, "campaign_great_siege", a, d)):
                return close(sat) if met else as_it_was()
            ate, long = ate + more, sat + max(1, stay - hungry)
            stout = strong[p] + ("built" in last and built[p * len(towns.KINDS) + towns.WALLS] == towns.STANDING)
            if long >= holds(pop[p], store[p], walls[p], stout, n) or names[p] in kept:
                if names[p] in kept or hand.offer(
                        land.TAKING, names[p], TAKING.format(a=realms[a], d=realms[d], p=names[p]), other=realms[a],
                        causes=(*causes, "the food inside was gone"), rank=1):
                    if kept.get(names[p], realms[a]) == realms[a]:                   # not when the DM gave it to another
                        count_in(a, d, 3)
                        shut.discard((a, p))
                    fell[p] = since
                    return close()
                long = max(1, sat)                       # the DM dropped it: the place holds out, still shut up
            close(long)

        lines = _borders(world, holder, war, ships, fell) if any(war) else []
        for x in range(count):                           # each realm splits all it has over all its borders at war
            mine = [f for f in lines if x in f["sides"]]
            if not mine or under[x] < 1:
                continue
            rows, unit = [], max(1, min(n["front_unit"], under[x] // LEAST_UNITS), -(-under[x] // MOST_UNITS))
            for f in mine:
                s = f["sides"].index(x)
                foe, own, far = f["sides"][1 - s], f["at"][s], f["at"][1 - s]
                seen = under[foe] // sum(foe in g["sides"] for g in lines)
                thought = fronts.guess(seen, days[own * size + far], hand.draws("guess", x, own, far)[0], n)
                feeds = (larder(far) + larder(own)) * YEAR // n["campaign_season"]
                rows.append({"worth": pop[far] + pop[own], "foe": max(thought, guard(far)) // unit,
                             "feeds": feeds // unit, "kind": "mountains" if f["how"] == "sea" else places[far]["kind"]})
            sent, reasons = fronts.split(under[x] // unit, rows, None, n)
            for f, some, reason in zip(mine, sent, reasons):
                f["sent"][f["sides"].index(x)] = some * unit
                if not some:
                    f["why"] += f"; {realms[x]} sent nobody ({reason})"
        for f in lines:                                  # an army that sits before a place marches, else the stronger
            able = [s for s in (0, 1) if f["sent"][s] and (f["how"] == "land" or ships[f["sides"][s]])]
            go = max(able, key=lambda s: (before_by[f["at"][1 - s]] == f["sides"][s], f["sent"][s],
                                          f["sides"][s] == f["first"]), default=None)
            if go is not None and (f["sides"][go], f["at"][1 - go]) not in went:     # one army a year to a place
                went.append((f["sides"][go], f["at"][1 - go]))
                march(f["sides"][go], f["at"][go], f["at"][1 - go], f["sent"][go], f["sent"][1 - go], f["how"],
                      f["since"], f["why"])
        for kind, place, other in sorted(pins):          # what the DM pinned and no war of this year brought about
            p, a = names.index(place), realms.index(other) if other in realms else -1
            foe = under[holder[p]] if kind == "battle" else 0
            if (kind, p) not in answered and a not in (-1, holder[p]) and under[a] > 0 and (foe or kind != "battle"):
                march(a, seat[a], p, under[a], foe, "land", hand.year, PIN)
        for name, realm in sorted(kept.items()):         # kept by the DM though no army took it this year: it counts only
            p, a = names.index(name) if name in names else -1, realms.index(realm)   # if one sat there, for a province
            if (a, p) in shut and a != holder[p]:                                    # may also go over in peace (sheet.py)
                count_in(a, holder[p], 3)
        for x in range(count):
            for p, dead in enumerate(land.share(lost[x], homes[x])):
                fallen[p] += min(dead, max(0, pop[p] - ill[p]))
    return [turn.Step("campaign", campaigns, last=("holder", *last, "siege", "siege_by"), now=now, writes=(*OWN, FIELD))]


def made_up() -> dict:
    """The made-up land some centuries on, each province a quarter full, with old rivalries and one commander."""
    world = land.made_up()
    for p in world["provinces"]:
        p["people"] = p["room"] // 4
    pairs = (("Amber", "Birch"), ("Cedar", "Dune"), ("Elm", "Flint"), ("Gorse", "Heath"), ("Birch", "Elm"))
    world["ties"] = [{"kind": "rival", "a": a, "b": b, "since": 0} for a, b in pairs]
    world["commanders"] = {"Amber": {"name": "Captain Orrel", "skill": 1}}
    return world


def alone(world: dict, years: int, seed: int = 7, over: dict | None = None, rulings=None, extra=None) -> turn.Run:
    """The campaigns with only the land, the wars and the lists `extra` gives (which never change): worked to a year
    under the yearly checker."""
    over, extra = over or {}, extra or {}
    world = {**world, "reads": tuple(sorted({*extra, "holder", "war_now"}))}
    between = {**world, "reads": (FIELD,)}               # of these lists relations knows this one only
    edges = {**land.bounds(world), **bounds(world), **relations.bounds(between)}
    run = turn.Run(State(0, {**extra, **land.lists(world), **lists(world), **relations.lists(between)}),
                   [turn.Step("given", lambda hand: None, writes=sorted(extra)), *land.steps(world), *steps(world),
                    *relations.steps(between)], seed,
                   {**numbers(over={k: over[k] for k in sorted(over) if k not in relations.DEFAULTS}),
                    **relations.numbers(over={k: over[k] for k in sorted(over) if k in relations.DEFAULTS})},
                   check=lambda before, after, out, law: turn.judge(before, after, out, law, bounds=edges))
    run.to(years, rulings)
    return run


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m worldengine.campaign", description="A made-up world at war.")
    ap.add_argument("--years", type=int, default=300, help="how many years to run (300)")
    ap.add_argument("--seed", type=int, default=7, help="the world's seed (7)")
    ap.add_argument("--out_of", type=int, default=20, help="a war in every so many years (20: far more than is set)")
    a = ap.parse_args(argv)
    try:
        if a.years < 0:
            raise ValueError("--years must be 0 or more")
        run = alone(made_up(), a.years, a.seed, {"war_out_of": a.out_of})
    except ValueError as e:                              # one plain sentence, never a traceback
        print(e, file=sys.stderr)
        return 2
    print("Campaigns in a made-up world of eight realms. Free: no model is called and nothing is saved. Every number "
          f"is PROVISIONAL. The switch world_war is {'on' if on() else 'off'}.")
    told = events.chronicle(run.told())
    print("\n".join("  " + line for century in sorted(told) for line in told[century]))
    kinds = ("war", *KINDS, land.TAKING)
    print("\n" + ", ".join(f"{kind} {sum(e['kind'] == kind for e in run.told())}" for kind in kinds)
          + f"; the yearly checker found {len(run.faults)} faults. Chain {run.chain[a.years][:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
