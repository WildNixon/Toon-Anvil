"""Trade as reach and dependence: who has food or a
named material to spare, who is short of it, what the roads between them carry, and who comes to depend on whom.
There are no prices, no money and no merchants in it.

Each year, for food first and then for each material in the order given: every source's spare is shared among those
short within reach, by how much each lacks over the days to it; a buyer never takes more than it lacks; what goes over
one crossing is cut down, every load alike, to what the crossing carries. What is left is shared again, a few times
over. So nothing is shipped that was not spare, and what cannot be placed is counted as unsold. A part of the food is
lost on the road for each day of it, and counted: the food landed everywhere sums to nothing but that loss.

Spare food is what a province's store holds above what it keeps by; it is short when the store is under what it wants
by it. With no granary in the world the year's harvest less a year's eating stands for the store. `landed` is put into
the stores by the granary the year after. A realm trades with those it can reach and is neither at war with nor under
embargo with, and its goods do not pass through the land of such an enemy of either side. Goods go by the shortest way
of borders and seek no other when it is shut: a closed pass starves the far side or leaves the near side unsold.

The world may give `goods`: [{"name", "from": [provinces, by place in the list], "makes": loads each of them makes a
year, "wants": loads each thousand people wish for a year}]. A load takes as much room on a crossing as a person's food
for a year. Its lists: landed, lean_on (by province: the one that sends it the most food, or the most material when it
is sent no food, or -1); trade_leans (the province of another realm it lives on this year, or -1) and trade_told (the
year that was last told); trade_carried (by crossing: all it has carried since the start); trade_lost (food lost on the
road this year); trade_unsold and trade_lack (food, then each material: spare not placed, need not met, this year).

What it does not do: a material feeds and arms nobody yet, no realm chooses whom to sell to, ships and roads do not
improve with the years, and places with days between them but no chain of borders do not trade. A made-up world proves
nothing about the DM's map. Whole numbers only.

  python -m worldengine.trade                    (a made-up world; free, nothing is saved)"""
from __future__ import annotations

import argparse
import heapq
import sys
from pathlib import Path

from . import ROOT, age, land, turn
from .state import State

FILE = "config/world_trade.json"
DEFAULTS = {"trade_reach": 25, "trade_keep": 500, "trade_want": 250, "trade_land": 2000, "trade_sea": 8000,
            "trade_lost_day": 4, "trade_rounds": 3, "trade_heavy": 100, "trade_quiet": 200}
LIMITS = {"trade_reach": (0, 1000), "trade_keep": (0, 100000), "trade_want": (0, 100000), "trade_land": (0, 10 ** 9),
          "trade_sea": (0, 10 ** 9), "trade_lost_day": (0, 1000), "trade_rounds": (1, 10), "trade_heavy": (1, 100000),
          "trade_quiet": (1, 100000)}
LISTS = ("landed", "lean_on", "trade_leans", "trade_told", "trade_carried", "trade_lost", "trade_unsold", "trade_lack")
FED, CUT = "food from abroad", "trade cut"
FINE = 10 ** 6                                           # so that a small need far away still weighs something
WHY = (None, ("no way between {a} and {b}", "{a} and {b} no longer reach each other"),
       ("war between {a} and {b}", "{a} and {b} are at war"),
       ("an embargo between {a} and {b}", "an embargo stands between {a} and {b}"))


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The numbers of trade: the defaults, the file laid over them, then `over`. Each refusal is one plain line."""
    path = Path(root, FILE)
    return _sound(turn.laid(path, DEFAULTS, over), path.name)


def _sound(out: dict, name: str) -> dict:
    turn.limited(out, LIMITS, name)
    if out["trade_want"] > out["trade_keep"]:
        raise ValueError(f"{name}: trade_want is more than trade_keep: a province would sell food it is short of")
    return out


def check(world: dict) -> list:
    """The world's materials, checked with its land: each refusal is one plain line."""
    size, goods, names = len(land.check(world)["provinces"]), world.get("goods", []), []
    if not isinstance(goods, list):
        raise ValueError("goods must be a list of materials")
    for g in goods:
        name = g.get("name") if isinstance(g, dict) else None
        if not isinstance(name, str) or not name.strip() or any(ch.isdigit() for ch in name) or name in names:
            raise ValueError("a material needs a name of its own, in words, with no number in it")
        names.append(name)
        source = g.get("from")
        if (not isinstance(source, list) or not source or any(not turn.whole(p) or not 0 <= p < size for p in source)
                or len(set(source)) != len(source)):
            raise ValueError(f"{name}: from must be a list of different provinces, each by its place in the list")
        for key in ("makes", "wants"):
            if not turn.whole(g.get(key)) or not 0 <= g[key] <= 10 ** 9:
                raise ValueError(f"{name}: {key} must be a whole number from 0 to {10 ** 9:,}")
    return goods


def crossings(world: dict) -> list[tuple]:
    """Each two provinces that touch, in order: (the lower, the higher, sides by land, sides by sea)."""
    got = {}
    for a, b, sides, how in world["borders"]:
        at = got.setdefault((a, b), [0, 0])
        at[how == "sea"] += sides
    return [(*pair, *got[pair]) for pair in sorted(got)]


def ways(world: dict) -> dict:
    """The shortest way from each province to each other one over the borders: (days by the table, the crossings it
    uses, the provinces it passes through). A pair the table or the borders do not join is left out."""
    size, days, beside, out = len(world["provinces"]), world["days"], [[] for _ in world["provinces"]], {}
    for c, (a, b, _land, _sea) in enumerate(crossings(world)):
        if days[a * size + b] != land.FAR:
            beside[a].append((b, c))
            beside[b].append((a, c))
    for s in range(size):
        done, line = {}, [(0, 0, s, (), ())]
        while line:
            gone, steps_, p, over, through = heapq.heappop(line)
            if p in done:
                continue
            done[p] = (days[s * size + p], over, through)
            for q, c in beside[p]:
                if q not in done:
                    heapq.heappush(line, (gone + days[p * size + q], steps_ + 1, q, (*over, c),
                                          (*through, p) if p != s else ()))
        out.update({(s, d): done[d] for d in sorted(done) if d != s and done[d][0] != land.FAR})
    return out


def shared(spare: list, short: list, roads: list, room: list, rounds: int) -> list[int]:
    """What goes by each road, a road being (source, buyer, days, crossings). `spare`, `short` and `room` (what each
    crossing still carries) are taken down in place by what goes; none can pass nothing."""
    sent, by_source, by_buyer = [0] * len(roads), {}, {}
    for i, (s, d, _days, _over) in enumerate(roads):
        by_source.setdefault(s, []).append(i)
        by_buyer.setdefault(d, []).append(i)
    for _ in range(rounds):
        goes, load = [0] * len(roads), {}
        for s in sorted(by_source):
            mine = by_source[s]
            for i, n in zip(mine, land.share(spare[s], [short[roads[i][1]] * FINE // (roads[i][2] + 1) for i in mine])):
                goes[i] = n
        for d in sorted(by_buyer):
            mine = by_buyer[d]
            if sum(goes[i] for i in mine) > short[d]:
                for i, n in zip(mine, land.share(short[d], [goes[i] for i in mine])):
                    goes[i] = n
        for i, n in enumerate(goes):
            for c in roads[i][3] if n else ():
                load[c] = load.get(c, 0) + n
        goes = [min([n, *(n * room[c] // load[c] for c in roads[i][3] if load[c] > room[c])]) if n else 0
                for i, n in enumerate(goes)]             # from the loads as asked, so the order of crossings is nothing
        if not any(goes):
            break
        for i, n in enumerate(goes):
            if n:
                s, d, _days, over = roads[i]
                sent[i] += n
                spare[s] -= n
                short[d] -= n
                for c in over:
                    room[c] -= n
    return sent


def lists(world: dict) -> dict:
    size, kinds = len(land.check(world)["provinces"]), 1 + len(check(world))
    return {"landed": [0] * size, "lean_on": [-1] * size, "trade_leans": [-1] * size, "trade_told": [0] * size,
            "trade_carried": [0] * len(crossings(world)), "trade_lost": [0], "trade_unsold": [0] * kinds,
            "trade_lack": [0] * kinds}


def bounds(world: dict) -> dict:
    size, late = len(world["provinces"]), 2 ** 50
    return {"landed": (-late, late), "lean_on": (-1, size - 1), "trade_leans": (-1, size - 1), "trade_told": (0, late),
            "trade_carried": (0, late), "trade_lost": (0, late), "trade_unsold": (0, late), "trade_lack": (0, late)}


def steps(world: dict) -> list:
    goods, places, realms = check(world), world["provinces"], world["realms"]
    size, count, names = len(places), len(realms), [p["name"] for p in places]
    cross, road = crossings(world), ways(world)
    last = tuple(n for n in ("contact", "war_now", "tie_closed") if land.has(world, n))
    now = tuple(n for n in ("holder", "pop", "store", "yield", "tilled") if land.has(world, n))
    bans = [(realms.index(t["a"]), realms.index(t["b"]), t.get("since", 0), t.get("until"))
            for t in world.get("ties", ()) if t["kind"] == "embargo"]

    def barred(hand) -> list:
        """Realm by realm, why two may not trade: 0 they may, 1 no contact, 2 war, 3 an embargo."""
        out = [0] * (count * count)
        meet = hand.last("contact") if "contact" in last else None
        war = hand.last("war_now") if "war_now" in last else None
        over = hand.last("tie_closed") if "tie_closed" in last else None
        for i in range(count):
            for j in range(i + 1, count):
                if war and war[4 * (i * count + j)]:
                    out[i * count + j] = out[j * count + i] = 2
                elif meet and not (meet[i * count + j] or meet[j * count + i]):
                    out[i * count + j] = out[j * count + i] = 1
        for a, b, since, until in bans:
            if (since <= hand.year and (until is None or hand.year <= until) and out[a * count + b] < 2
                    and not (over and over[a * count + b] & 2)):
                out[a * count + b] = out[b * count + a] = 3
        return out

    def trade(hand):
        n = _sound({key: hand.number(key) for key in DEFAULTS}, "a ruling on the numbers of trade")
        holder = hand.now("holder") if "holder" in now else [p["realm"] for p in places]
        pop = hand.now("pop") if "pop" in now else [p["people"] for p in places]
        if "store" in now:
            store = hand.now("store")
        else:
            grown = hand.now("yield") if "yield" in now else [1000] * size
            store = [p["room"] * grown[i] // 1000 - pop[i] for i, p in enumerate(places)]
        bars, year = barred(hand), hand.year
        foes = any(b > 1 for b in bars)
        pins, say = age._saying(hand, (FED, CUT))
        landed, lean_on, leans, told, carried, lost, unsold, lack = (hand.write(name) for name in LISTS)

        def stopped(s: int, d: int) -> tuple | None:
            """What keeps goods of s from d: (why, one realm, the other), or None when the way is open."""
            a, b = holder[s], holder[d]
            if a != b and bars[a * count + b]:
                return bars[a * count + b], a, b
            for m in road[s, d][2] if foes else ():
                for x in (a, b):
                    if bars[holder[m] * count + x] > 1:
                        return bars[holder[m] * count + x], holder[m], x
            return None

        shut, kept = [False] * size, []                  # shut to other realms this year; ways held open by a drop
        for d in range(size):
            pin, s = (CUT, names[d]) in pins, leans[d]
            why = stopped(s, d) if s >= 0 else None
            if pin or why:
                code, a, b = why or (1, holder[d], holder[d])
                cause, line = (text.format(a=realms[a], b=realms[b]) for text in WHY[code])
                stands = say(CUT, names[d], f"Food from {names[s]} no longer comes to {names[d]}: {line}.",
                             other=names[s] if s >= 0 else "", causes=(cause,), rank=2)
                shut[d] = stands and not why             # a cut that came by itself stops that one way and no more
                if why and not stands:
                    kept.append((s, d))

        def work() -> tuple:
            """The year's trade, from the start-of-year figures: nothing is written until it stands."""
            room = [by_land * n["trade_land"] + by_sea * n["trade_sea"] for _a, _b, by_land, by_sea in cross]
            full, got, gone, left, need, from_ = list(room), [0] * size, 0, [], [], []
            for g in (None, *goods):
                if g is None:
                    spare = [max(0, store[i] - pop[i] * n["trade_keep"] // 1000) for i in range(size)]
                    short = [max(0, pop[i] * n["trade_want"] // 1000 - store[i]) for i in range(size)]
                else:
                    have = [g["makes"] * (i in g["from"]) - pop[i] * g["wants"] // 1000 for i in range(size)]
                    spare, short = [max(0, v) for v in have], [max(0, -v) for v in have]
                buyers = [d for d in range(size) if short[d]]
                roads = [(s, d, *road[s, d][:2]) for s in range(size) if spare[s] for d in buyers
                         if (s, d) in road and road[s, d][0] <= n["trade_reach"]
                         and not (shut[d] and holder[s] != holder[d]) and (not stopped(s, d) or (s, d) in kept)]
                sent = shared(spare, short, roads, room, n["trade_rounds"])
                came = [[] for _ in places]              # to each: (how much, from whom), the most and earliest first
                for (s, d, days, _over), much in zip(roads, sent):
                    if much:
                        waste = much * min(1000, days * n["trade_lost_day"]) // 1000 if g is None else 0
                        came[d].append((waste - much, s))
                        if g is None:
                            got[s] -= much
                            got[d] += much - waste
                            gone += waste
                left.append(sum(spare))
                need.append(sum(short))
                from_.append([sorted(c) for c in came])
            return [f - r for f, r in zip(full, room)], got, gone, left, need, from_

        def lives_on(food: list, d: int) -> int:
            """The province of another realm d lives on: its largest source there, when what comes from other realms
            is a heavy enough part of what d eats."""
            far = [(much, s) for much, s in food[d] if holder[s] != holder[d]]
            heavy = far and -sum(much for much, _ in far) * 1000 >= pop[d] * n["trade_heavy"]
            return far[0][1] if heavy else -1

        done, again = work(), False
        for d in range(size):
            s = lives_on(done[5][0], d)
            if s >= 0 and leans[d] < 0 and (not told[d] or year >= told[d] + n["trade_quiet"]):
                full = pop[d] * 1000 > places[d]["room"] * (1000 + (hand.now("tilled")[d] if "tilled" in now else 0))
                if say(FED, names[d], f"{names[d]} can no longer feed itself, and lives on food from {names[s]}.",
                       other=names[s], causes=(
                           "more mouths than its own fields can feed" if full else "too little food in its store",),
                       rank=3 if told[d] else 2):
                    told[d] = year
                else:                                    # the DM's drop: no food comes to it from abroad this year
                    shut[d] = again = True
        over, got, gone, left, need, from_ = work() if again else done
        landed[:], lost[:], unsold[:], lack[:] = got, [gone], left, need
        carried[:] = [c + o for c, o in zip(carried, over)]
        for d in range(size):
            goods_in = {}
            for came in from_[1:]:
                for much, s in came[d]:
                    goods_in[s] = goods_in.get(s, 0) + much
            best = from_[0][d] or sorted((goods_in[s], s) for s in sorted(goods_in))
            lean_on[d], leans[d] = best[0][1] if best else -1, lives_on(from_[0], d)

    return [turn.Step("trade", trade, last=last, now=now, writes=LISTS)]


def report(world: dict, state: dict, most: int = 5) -> list[str]:
    """The most-carried crossings since the start, the most first, and who lives on another realm's food now."""
    names, cross, carried = [p["name"] for p in world["provinces"]], crossings(world), state["trade_carried"]
    out = [f"  {names[cross[c][0]]} and {names[cross[c][1]]}, by {'land' if cross[c][2] else 'sea'}: {carried[c]:,} "
           "carried" for c in sorted(range(len(cross)), key=lambda c: (-carried[c], c))[:most] if carried[c]]
    out += [f"  {names[d]} lives on food from {names[s]}" for d, s in enumerate(state["trade_leans"]) if s >= 0]
    return out or ["  nothing is carried"]


def extras(world: dict) -> dict:
    """What a made-up world needs beyond the land: two materials."""
    return {"goods": [{"name": "blue salt", "from": [2, 14], "makes": 9000, "wants": 40},
                      {"name": "soft tin", "from": [7], "makes": 6000, "wants": 25}]}


def made_up() -> dict:
    """The land's made-up world, its people already near what the land feeds: seats with too many mouths, and
    fields with food to spare; two materials; and an embargo of some years between two realms."""
    world = land.made_up()
    for i, p in enumerate(world["provinces"]):
        p["room"] //= 10                                 # a young world, so that a crossing can feed a province
        p["people"] = p["room"] * (1100, 500, 700)[i % 3] // 1000
    world.update(extras(world))
    world["ties"] = [{"kind": "embargo", "a": "Birch", "b": "Amber", "since": 120, "until": 160}]
    return world


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m worldengine.trade", description="Trade by itself on a made-up world.")
    parser.add_argument("--years", type=int, default=200, help="how many years to work (200)")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)
    try:
        if args.years < 1:
            raise ValueError("--years must be 1 or more")
        world = made_up()
        edges = bounds(world)
        run = turn.Run(State(0, lists(world)), steps(world), args.seed, numbers(), check=lambda a, b, out, rules:
                       turn.judge(a, b, out, rules, bounds=edges))
        got = run.to(args.years).lists
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    print(f"Trade by itself on a made-up world, {args.years:,} years. Free: nothing is saved. Every number is "
          "PROVISIONAL.\n\nThe most-carried crossings, and who lives on another realm's food:")
    print("\n".join(report(world, got)))
    print(f"\nIn the last year, food lost on the road: {got['trade_lost'][0]:,}.")
    for name, left, need in zip(("food", *(g["name"] for g in world["goods"])), got["trade_unsold"], got["trade_lack"]):
        print(f"  {name}: {left:,} unsold, {need:,} still lacked")
    print("\nWhat was told:")
    print("\n".join(f"  Year {e['year']}: {e['line']}" for e in run.told()) or "  nothing")
    print(f"\nFaults the yearly checker found: {len(run.faults)}. Chain value: {run.chain[args.years][:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
