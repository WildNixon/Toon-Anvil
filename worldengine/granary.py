"""Food and people by province, year by year (the strategy plan's Y9, the societies plan's S4a): what is harvested,
eaten, kept and spoiled, how people fare, who is born and dies, and who leaves for where.

The rule. People work fields enough for their need and a stated spare, never more than the land has. The court takes a
share of the harvest, but never what the people need to eat (the floor at plain subsistence). What is left after the
year's eating is stored, less what spoils, up to a most. `fare` is the one reading of how people live: 500 is just
enough, under it they are in want, 1000 is as well as they can. Births and deaths draw a province toward its resting point, the people
its land feeds less a stated margin: slower the nearer it is, so it settles and does not overshoot. The part of a person
left over is carried (`odd`), so eighty people grow too. In want nobody is added, and a share of the unfed die.

Leavers are a share of those who are there, fewer the smaller the gain, dealt among the neighbours that fare better and
have room, all from the figures at the start of the year; a pair moves one way only, and nobody is sent a crowd past its
resting point. Empty land is settled by a party from a crowded neighbour, and a handful who cannot go on leave the land
empty: both are offered, and a drop leaves them as they were. `ledger` proves every year that nobody was made or lost.

Its lists: pop, store, fare, left, arrived, born, died (see the hand-off), `lean` (years in want running) and `odd`. It
takes `ill` and `fallen` off the people and `eaten` off the store, and adds what trade `landed`. When the world reads
"sheet", sheet.py writes pop, left and arrived; this file then works births and deaths only and moves nobody.
`realms` is the step that sums people and room by holder, in place of age.py's own step "people".

What it does not do: no prices, no wealth, no ages, no word on which peoples they are; a journey's length does not count
(only neighbours are reached); food given by a drop of a hunger comes from nowhere, since food, unlike people, has no
ledger. A made-up world proves nothing about the DM's map. Every number is PROVISIONAL (config/world_granary.json).

  python -m worldengine.granary              (a made-up world for six centuries; free, nothing is saved)
  python -m worldengine.granary --granary_grow 6 --years 900"""
from __future__ import annotations

import argparse
from pathlib import Path

from . import ROOT, age, chance, events, land, turn
from .state import State

FILE = "config/world_granary.json"
SWITCH = "world_granary"
ENOUGH, BEST = 500, 1000                                 # the reading of plain subsistence, and the most
HUNGER, LEAVING, SETTLED, EMPTIED = "hunger", "leaving", "settled", "emptied"
OWN = ("store", "fare", "born", "died", "lean", "odd")
MOVED = ("pop", "left", "arrived")                       # the sheet's when it is joined
GIVEN = ("holder", "yield", "ill", "fallen", "eaten", "tilled", "called")
DEFAULTS = {"granary_spare": 250, "granary_burden": 50, "granary_spoil": 100, "granary_most": 1000,
            "granary_ease": 1000, "granary_start": 500, "granary_margin": 100, "granary_births": 35, "granary_grow": 12,
            "granary_famine": 250, "granary_run": 3, "granary_short": 600, "granary_gap": 50, "granary_move": 10,
            "granary_flee": 100, "granary_told": 30, "granary_settlers": 200, "granary_settle_odds": 50,
            "granary_crowded": 500, "granary_least": 20}
LIMITS = {"granary_spare": (0, 5000), "granary_burden": (0, 1000), "granary_spoil": (0, 1000),
          "granary_most": (0, 5000), "granary_ease": (1, 5000), "granary_start": (0, 5000), "granary_margin": (0, 900),
          "granary_births": (1, 100), "granary_grow": (0, 100), "granary_famine": (0, 1000), "granary_run": (1, 100),
          "granary_short": (0, 999), "granary_gap": (0, 1000), "granary_move": (0, 500), "granary_flee": (0, 500),
          "granary_told": (1, 1000), "granary_settlers": (1, 1000000), "granary_settle_odds": (0, 1000),
          "granary_crowded": (0, 1000), "granary_least": (0, 1000000)}


def on(root: Path = ROOT) -> bool:
    return turn.on(root, SWITCH)


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The defaults, the file laid over them, then `over`, all checked: each refusal is one plain line."""
    path = Path(root, FILE)
    return _sound(turn.laid(path, DEFAULTS, over), path.name)


def _sound(out: dict, name: str) -> dict:
    turn.limited(out, LIMITS, name)
    for less, more, why in (
            ("granary_grow", "granary_births", "a people cannot grow by more than are born"),
            ("granary_start", "granary_most", "the first store would be more than a store may hold"),
            ("granary_move", "granary_flee", "want would drive out fewer than a better living draws"),
            ("granary_least", "granary_settlers", "a land would be left empty again as soon as it was settled")):
        if out[less] > out[more]:
            raise ValueError(f"{name}: {less} is more than {more}: {why}")
    return out


def reading(food: int, need: int, ease: int) -> int:
    """How people fare: 500 when the food on hand is just what they eat, less in want, and up to 1000 as what is over
    comes to `ease` thousandths of a year's food. Land with nobody on it reads 500."""
    if need <= 0:
        return ENOUGH
    return ENOUGH * food // need if food < need else min(BEST, ENOUGH + ENOUGH * (food - need) * 1000 // (need * ease))


def feeds(world: dict, tilled: list) -> list[int]:
    """How many each province feeds in a usual year, its new fields counted."""
    return [p["room"] * (1000 + new) // 1000 for p, new in zip(world["provinces"], tilled)]


def doubling(n: dict) -> int | None:
    """Years for a people to double on land with room to spare, at the rate of the numbers; None when it never does."""
    if not n["granary_grow"]:
        return None
    people, years = 10 ** 9, 0
    while people < 2 * 10 ** 9:
        people, years = people + people * n["granary_grow"] // 1000, years + 1
    return years


def lists(world: dict) -> dict:
    """Year 0: the people the land is given, the store of granary_start, and how people fare on it."""
    n, people = numbers(), [p["people"] for p in land.check(world)["provinces"]]
    none, store = [0] * len(people), [p * n["granary_start"] // 1000 for p in people]
    out = {"store": store, "born": none, "died": none, "lean": none, "odd": none,
           "fare": [reading(p + s, p, n["granary_ease"]) for p, s in zip(people, store)]}
    if not land.has(world, "sheet"):
        out.update(pop=people, left=none, arrived=none)
    return {name: list(out[name]) for name in sorted(out)}


def _most(world: dict) -> int:
    return sum(max(p["people"], p["room"] * 3 // 2) for p in world["provinces"])     # new fields add at most a half


def bounds(world: dict) -> dict:
    most, late = _most(world), 2 ** 40
    out = {"store": (0, most * 5), "fare": (0, BEST), "born": (0, most), "died": (0, most), "lean": (0, late),
           "odd": (0, 999)}
    return out if land.has(world, "sheet") else {**out, **{name: (0, most) for name in MOVED}}


def ledger(world: dict, before: State, after: State) -> list[str]:
    """One plain line for each province whose people do not add up: last year's, and born, less died, ill, fallen and
    left, and arrived; and one when more or fewer arrived in all than left. None when every head is accounted for."""
    was, now = before.lists, after.lists
    none = [0] * len(world["provinces"])
    ill, fallen = (now[name] if land.has(world, name) else none for name in ("ill", "fallen"))
    found = []
    for i, p in enumerate(world["provinces"]):
        due = (was["pop"][i] + now["born"][i] - now["died"][i] - ill[i] - fallen[i] - now["left"][i]
               + now["arrived"][i])
        if due != now["pop"][i]:
            found.append(f"Year {after.year}: {p['name']} should hold {due:,} people and holds {now['pop'][i]:,}.")
    if sum(now["left"]) != sum(now["arrived"]):
        found.append(f"Year {after.year}: {sum(now['left']):,} left and {sum(now['arrived']):,} arrived.")
    return found


def _hungry(here: int, stock: int, crop: int, usual: int, fed: int) -> tuple:
    """Why a province is in want, the weightiest reason: (the end of its sentence, the cause)."""
    if stock >= here:                                    # there was enough until an army ate of it
        return "for an army had eaten the land bare", "an army fed from the land"
    if usual - crop > here - usual:
        return "for the harvests had failed", "poor harvests"
    if fed >= here:
        return "for too few were left to work its fields", "too many called to arms"
    return "for it held more people than it could feed", "more people than the land feeds"


def steps(world: dict) -> list:
    land.check(world)
    names, near = [p["name"] for p in world["provinces"]], land.near(world)
    size, everyone = len(names), range(len(names))
    given = tuple(name for name in GIVEN if land.has(world, name))
    lands, alone = land.has(world, "landed"), not land.has(world, "sheet")
    plain = {"holder": [p["realm"] for p in world["provinces"]], "yield": [1000] * size,
             "called": [0] * len(world["realms"])}

    def year(hand):
        n = _sound({key: hand.number(key) for key in DEFAULTS}, "a ruling on the numbers of the granary")
        got = {name: hand.now(name) if name in given else plain.get(name, [0] * size) for name in GIVEN}
        landed = hand.last("landed") if lands else [0] * size
        was, had, lean_was = hand.last("pop"), hand.last("fare"), hand.last("lean")
        store, fare, born, died, lean, odd = (hand.write(name) for name in OWN)
        pins, say = age._saying(hand, (HUNGER, LEAVING, SETTLED, EMPTIED) if alone else (HUNGER,))
        fed = feeds(world, got["tilled"])
        rest = [f * (1000 - n["granary_margin"]) // 1000 for f in fed]
        held = [0] * len(world["realms"])
        for i in everyone:
            held[got["holder"][i]] += was[i]
        stay, told = [0] * size, set()                   # the realms a hunger has been told of this year
        for i, name in enumerate(names):
            here, realm = max(0, was[i] - got["ill"][i] - got["fallen"][i]), got["holder"][i]
            hands = here - (here * min(got["called"][realm], held[realm]) // held[realm] if held[realm] else 0)
            usual = min(fed[i], hands * (1000 + n["granary_spare"]) // 1000)
            crop = usual * got["yield"][i] // 1000
            court = min(crop * n["granary_burden"] // 1000, max(0, crop - here))
            stock = store[i] + crop - court + landed[i]
            food = max(0, stock - got["eaten"][i])
            lean[i] = lean[i] + 1 if food < here else 0
            due = food < here and lean[i] == n["granary_run"]
            if (HUNGER, name) in pins and here and not due:      # the DM's own hunger: the food fails all the same
                food, due = min(food, here * n["granary_short"] // 1000), True
            if due:
                why, cause = _hungry(here, stock, crop, usual, fed[i])
                if say(HUNGER, name, f"{name} went hungry year upon year, {why}.", causes=(cause,),
                       rank=3 if realm in told else 2):
                    lean[i] = max(lean[i], n["granary_run"])
                    told.add(realm)
                else:
                    food, lean[i] = max(food, here), 0   # the DM dropped it: they are fed, just enough
            fare[i] = reading(food, here, n["granary_ease"])
            grown, want = 0, max(0, here - food) * n["granary_famine"] // 1000
            if rest[i]:                                  # the nearer the resting point the slower; past it, fewer
                pull = n["granary_grow"] * here * max(rest[i] - here, -rest[i])
                grown, odd[i] = divmod(pull // rest[i] + odd[i], 1000)
            if food < here:
                grown = min(grown, 0)
            born[i] = max(here * n["granary_births"] // 1000, grown)
            died[i] = min(here, born[i] - grown + want)
            stay[i] = here + born[i] - died[i]
            store[i] = min(max(0, food - here) * (1000 - n["granary_spoil"]) // 1000, here * n["granary_most"] // 1000)
        if alone:
            _move(hand, n, got, was, had, lean_was, rest, stay, pins, say)

    def _move(hand, n, got, was, had, lean_was, rest, stay, pins, say):
        """Who leaves and where they go. `stay` is who is there after the year's births and deaths; it is taken down as
        they go, and those who arrive are added only at the end, so nobody moves twice."""
        pop, left, arrived = (hand.write(name) for name in MOVED)
        left[:], arrived[:] = [0] * size, [0] * size
        room = [max(0, rest[j] - was[j]) for j in everyone]

        def ways(kind: str, i: int) -> list:
            """The neighbours a pin lets people go to or come from: all, or the one it names."""
            other = pins.get((kind, names[i]), {}).get("other", "")
            return [j for j in near[i] if other in ("", names[j])]

        def send(i: int, to: list, many: list) -> None:
            for j, m in zip(to, many):
                stay[i], left[i], arrived[j] = stay[i] - m, left[i] + m, arrived[j] + m

        for i, name in enumerate(names):                 # to better living, or away from want
            to = [j for j in near[i] if was[j] and room[j] and had[j] - had[i] > n["granary_gap"]]
            rate = n["granary_flee" if had[i] < ENOUGH else "granary_move"]
            going = stay[i] * rate * max((had[j] - had[i] for j in to), default=0) // 1000000
            many = [min(m, room[j] // (len(near[j]) + 1)) for j, m in
                    zip(to, land.share(going, [(had[j] - had[i]) * room[j] for j in to]))]
            great, pin = sum(many) and sum(many) * 1000 >= n["granary_told"] * was[i], pins.get((LEAVING, name))
            if pin and not (great and pin.get("other", "") in ("", names[to[many.index(max(many))]])):
                to = ways(LEAVING, i)                    # the DM's own leaving, not one the run would offer
                many = land.share(stay[i] * n["granary_flee"] // 1000, [room[j] + 1 for j in to])
            if not sum(many):
                continue
            if pin or great:
                most, want = names[to[many.index(max(many))]], had[i] < ENOUGH
                if not say(LEAVING, name, f"People left {name} in great numbers for {most}, "
                           + ("driven out by hunger." if want else "where the living was better."), other=most,
                           causes=("hunger" if want else "a better living elsewhere",),
                           rank=2 if lean_was[i] == n["granary_run"] else 3):
                    continue                             # the DM dropped it: they stay
            send(i, to, many)
        for i, name in enumerate(names):                 # empty land taken up
            party = n["granary_settlers"]
            if was[i]:
                continue
            if (SETTLED, name) in pins:
                can = [j for j in ways(SETTLED, i) if stay[j] > 1]
            elif rest[i] < party or not hand.under(SETTLED, name, odds=n["granary_settle_odds"], out_of=1000):
                continue
            else:
                can = [j for j in near[i] if was[j] * 1000 >= rest[j] * n["granary_crowded"]
                       and min(was[j], stay[j]) >= 10 * party]
            if can:
                j = max(can, key=lambda j: (stay[j], -j))
                if say(SETTLED, name, f"People from {names[j]}, where land was short, settled {name}, which lay empty.",
                       other=names[j], causes=("a crowded land beside an empty one",), rank=2):
                    send(j, [i], [min(party, stay[j] // 2)])
        for i, name in enumerate(names):                 # a land given up
            pinned = (EMPTIED, name) in pins and was[i] > 0
            if not pinned and (not was[i] or arrived[i] or stay[i] >= n["granary_least"]):
                continue
            to = [j for j in ways(EMPTIED, i) if was[j]] if stay[i] else []
            if stay[i] and not to or (pinned and arrived[i]):
                continue                                 # nowhere to go, or others came this very year
            cause = next((word for word, much in (("the war", got["fallen"][i]), ("the sickness", got["ill"][i]),
                                                  ("hunger", had[i] < ENOUGH)) if much), "too few hands to go on")
            if say(EMPTIED, name, f"The last people of {name} were gone, and it lay empty: the cause was {cause}.",
                   causes=(cause,), rank=1) and stay[i]:
                send(i, to, land.share(stay[i], [was[j] for j in to]))
        for i in everyone:
            pop[i] = stay[i] + arrived[i]

    return [turn.Step("granary", year, last=("pop", "fare", "lean", *(["landed"] if lands else [])), now=given,
                      writes=OWN + (MOVED if alone else ()))]


def realms(world: dict) -> turn.Step:
    """The step that writes people and room by realm: the people of the provinces each holds this year, and how many
    those feed in a usual year. It stands in for age.py's own step "people" and has its name."""
    given = tuple(name for name in ("holder", "tilled") if land.has(world, name))

    def people(hand):
        heads, room = hand.write("people"), hand.write("room")
        holder = hand.now("holder") if "holder" in given else [p["realm"] for p in world["provinces"]]
        tilled = hand.now("tilled") if "tilled" in given else [0] * len(holder)
        heads[:], room[:] = [0] * len(heads), [0] * len(room)
        for realm, many, most in zip(holder, hand.now("pop"), feeds(world, tilled)):
            heads[realm] += many
            room[realm] += most
    return turn.Step("people", people, now=("pop", *given), writes=("people", "room"))


def realm_bounds(world: dict) -> dict:
    """The bounds of people and room when `realms` writes them: in place of age.py's."""
    return {"people": (0, _most(world)), "room": (0, _most(world))}


def seasons(world: dict) -> turn.Step:
    """A stand-in for weather.py, for this file's command and tests only: a zone has poor spells of four years,
    about one spell in eight, and is a little over or under the usual harvest in the others."""
    def work(hand):
        out = hand.write("yield")
        for i, p in enumerate(world["provinces"]):
            spell = chance.pick(hand.seed, "seasons", p["zone"], hand.year // 4, of=8)
            out[i] = (550 if spell == 0 else 950) + hand.draws(p["zone"])[0] % 101
    return turn.Step("seasons", work, writes=("yield",))


def made_up() -> dict:
    """The made-up land of land.py with the stand-in seasons, and one of its provinces lying empty."""
    world = land.made_up()
    world["people"][2] -= world["provinces"][8]["people"]
    world["provinces"][8]["people"] = 0
    return {**world, "reads": ("holder", "yield")}


def joined(world: dict) -> tuple:
    """The lists, steps and bounds of the granary on `made_up`: the land, the seasons, the year and the realms' sums."""
    count = len(world["provinces"])
    return ({**land.lists(world), "yield": [1000] * count, **lists(world), "people": list(world["people"]),
             "room": list(world["room"])}, [*land.steps(world), seasons(world), *steps(world), realms(world)],
            {**land.bounds(world), "yield": (0, 2000), **bounds(world), **realm_bounds(world)})


def command(argv, name: str, doc: str, keys: tuple, play) -> int:
    """The free command of this file and of grievance.py: its flags read, `play` called with them, and any
    refusal said in one plain sentence, never a traceback."""
    ap = argparse.ArgumentParser(prog="python -m worldengine." + name, description=doc, exit_on_error=False,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--years", type=int, default=600, help="how many years to run (600)")
    ap.add_argument("--seed", type=int, default=9, help="the world's seed (9)")
    for key in keys:
        ap.add_argument("--" + key, type=int, help=f"in place of {key} in {FILE}")
    try:
        a = ap.parse_args(argv)
        if a.years < 1:
            raise ValueError("--years must be 1 or more")
        play(a, numbers(over={key: getattr(a, key) for key in keys if getattr(a, key) is not None}))
    except (argparse.ArgumentError, ValueError) as e:
        return turn.refused(e)
    return 0


def _play(a, n: dict) -> None:
    world = made_up()
    start, order, edges = joined(world)
    run = turn.Run(State(0, start), order, a.seed, n, check=lambda before, after, out, law: turn.judge(
        before, after, out, law, bounds=edges) + ledger(world, before, after))
    rows = [(0, start)]
    while run.state.year < a.years:
        run.to(min(run.state.year + 100, a.years))
        rows.append((run.state.year, run.state.lists))
    print("Food and people in a made-up land. Free: no model is called and nothing is saved. The switch "
          f"{SWITCH} is {'on' if on() else 'off'}.")
    years = doubling(n)
    print(f"Years to double on land with room to spare: {years or 'never'}. A full land rests at "
          f"{1000 - n['granary_margin']} in the thousand of the people it feeds.\n")
    print("  year       people   of the rest   worst fare   in want   empty")
    for year, had in rows:
        rest, many = sum(had["room"]) * (1000 - n["granary_margin"]) // 1000, sum(had["pop"])
        worst = min((f for f, p in zip(had["fare"], had["pop"]) if p), default=0)
        print(f"  {year:>4} {many:>12,} {many * 100 // max(1, rest):>11}% {worst:>12} "
              f"{sum(f < ENOUGH for f in had['fare']):>9} {had['pop'].count(0):>7}")
    told = run.told()
    print("\nWhat was offered, the small things left out:")
    book = events.chronicle(told, below=2)
    print("\n".join("  " + line for century in sorted(book) for line in book[century]) or "  nothing")
    print(f"\n{len(told):,} events in {a.years:,} years; the yearly checker and the ledger of people found "
          f"{len(run.faults)} fault{'s' * (len(run.faults) != 1)}.")
    print("Chain " + run.chain[a.years])


def main(argv=None) -> int:
    return command(argv, "granary", __doc__, ("granary_grow", "granary_margin", "granary_famine", "granary_move"),
                   _play)


if __name__ == "__main__":
    raise SystemExit(main())
