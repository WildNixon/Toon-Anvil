"""What stands between realms, year by year. It keeps no "relations number". It keeps the causes: standing ties with a start and an end year, which
the DM places, and dated causes that fade in a straight line to nothing. One side's opinion of another is summed
afresh from them whenever it is asked for and is never stored, so it cannot drift, stall or sit on a bound.

The odds say WHEN a war comes: the years are cut into spans of `war_out_of`, and each span has its war (`war_odds` of
them) in a year drawn for it, for the whole world. So wars neither bunch nor stay away for centuries, and no reader of
the years can tell when the next one falls. This file says between whom and why. Every pair
in contact, not under a truce and with no friend's tie between them is weighed by named terms; the heaviest pair goes
to war, the side that weighs more began it, and its heaviest term is the war's cause and its sentence. With no named
cause anywhere there is no war that year. A war's length is drawn when it starts. Its peace comes from a table: the
cause named at the start is the goal, and the goal fixes the terms. Every peace makes a truce (a veto, not a cost), a
memory for each side and a toll. Who prevailed goes by what each side won in the field, where the campaigns keep count
of it (campaign.py `war_field`: battles, and places that opened their gates), and beside that by size and luck: the
side with more in the field nearly always has the better peace, and the peace's causes say why. Of a war with no
battle in it, or with as much won on either side, only size and luck decide. A term that would change who holds
something is only ever OFFERED ("claim pressed"); it happens only when the DM pins "holding passes" for the claimant,
and the claim then stands settled. Until then the claim weighs as before, and the next war over it says that an
earlier peace gave nothing.

The world is a plain dict of words; the state holds whole numbers only:
  realms   names, no digit in any            ties   {"kind", "a", "b", "since", "until"}: kind one of TIES; a claim or
  facts    {"kind": "old wrong" or "old kindness", "a", "b", "year", "size", "fade"}: what a holds     an embargo is a's
           against b from before year 0 (year 0 or less; size -200 to 200; fade in years)              on b; until may
  opening  with no contact list, the first year any two realms can meet (0)                            be left out
  memory   {realm: years} for how long that people remembers a war (else the number fade_war)
  reads    which shared lists the state has, of "contact" (realms x realms, 1 when i reaches j), "people" and
           "war_field" (campaign.py: what each side won in the war that is on, read as it stands this year)
Its own lists, a pair at index i * R + j: tie_cause (for each side of each pair, SLOTS slots of kind, year made, size,
years to fade: a new cause takes the slot of its own kind, else an empty one, else the faintest today, the oldest
first), tie_truce (lower realm first: the truce's last year), tie_closed (1: a's claim on b is settled; 2: a's
embargo on b is ended), tie_won (1: a won a war over its claim on b, and nothing changed hands),
war_now (lower realm first: last year, first year, who began it, cause) and war_toll (by realm: hundredths lost in a
war that ended this year, for a later step to read; this file changes no people).

What it does not do: R4 (the report on a pinned war's cause; a pinned war is simply made, truce or not) and all of
tier B (crises, allies who answer a call, odds that relations move, ill fame and leagues, ties the run offers,
succession) are not built. It reads no map, and calls no model.

  python -m worldengine.relations                (a made-up world for ten centuries; free, nothing is saved)
  python -m worldengine.relations --war_out_of 20 --years 600"""
from __future__ import annotations

import argparse
from pathlib import Path

from . import ROOT, Asked, chance, events, turn
from .state import State

FILE = "config/world_relations.json"
SWITCH = "world_relations"
SLOTS, MOST_FADE, SCALE, MOST_REALMS = 3, 2000, 200, 200
LISTS = ("tie_cause", "tie_truce", "tie_closed", "tie_won", "war_now", "war_toll")
DEFAULTS = {"op_bloc": 25, "op_alliance": 20, "op_marriage": 20, "op_guarantee": 15, "op_trade": 10, "op_truce": 0,
            "op_embargo": -25, "op_rival": -100, "op_claim": -25, "op_war": -30, "fade_war": 30, "truce": 10,
            "war_odds": 1, "war_out_of": 120, "war_longest": 4, "war_most": 8, "w_claim": 60, "w_rival": 50,
            "w_embargo": 40, "w_wrong": 100, "w_even": 5, "peace_neither": 34, "peace_field": 70,
            "peace_field_most": 90, "toll_most": 3}
LIMITS = {**{key: (0, SCALE) for key in ("op_bloc", "op_alliance", "op_marriage", "op_guarantee", "op_trade")},
          **{key: (-SCALE, 0) for key in ("op_embargo", "op_rival", "op_claim", "op_war")}, "op_truce": (-SCALE, SCALE),
          "fade_war": (1, MOST_FADE), "truce": (1, 1000), "war_odds": (0, 1000000), "war_out_of": (1, 1000000),
          "war_longest": (1, 100), "war_most": (1, 100), "peace_neither": (0, 100),
          "peace_field": (0, 100), "peace_field_most": (0, 100), "toll_most": (1, 100),
          **{key: (0, 1000) for key in ("w_claim", "w_rival", "w_embargo", "w_wrong", "w_even")}}
READS = ("contact", "people", "war_field")               # the shared lists this file knows
TIES = ("bloc", "alliance", "marriage", "guarantee", "trade", "truce", "rival", "claim", "embargo")
FRIENDS = ("bloc", "alliance", "guarantee", "truce")     # with one of these in force a pair is not weighed for war
WORDS = {"bloc": ("op_bloc", "of one bloc"), "alliance": ("op_alliance", "allied"), "truce": ("op_truce", "a truce"),
         "marriage": ("op_marriage", "a marriage tie"), "guarantee": ("op_guarantee", "a guarantee"),
         "trade": ("op_trade", "a trade agreement"), "rival": ("op_rival", "our rival"),
         "claim": ("op_claim", "they hold what we claim"), "claimed": ("op_claim", "they claim what we hold"),
         "embargo": ("op_embargo", "an embargo stands"), "embargoed": ("op_embargo", "an embargo stands")}
CAUSES = ("", "the last war is not forgotten", "a lost war", "an old wrong", "an old kindness")
FACTS = {"old wrong": 3, "old kindness": 4}
WRONGS = (2, 3)                                          # the dated causes that count as a wrong not yet answered
BANDS = ((-100, "hostile"), (-50, "cold"), (-10, "poor"), (9, "neutral"), (49, "cordial"), (99, "amicable"))
KEYS = ("claim", "rival", "embargo", "wrong", "even")    # the terms of the weighing, and the order on a tie
TERMS = (("what the other holds and it claims", "{a} went to war with {d} over what {d} holds and {a} claims."),
         ("an old rivalry", "{a} went to war with {d}, its rival, to humble it."),
         ("an embargo that stands", "{a} went to war with {d} to break the embargo."),
         ("a wrong not yet answered", "{a} went to war with {d} over a wrong not yet answered."),
         ("near-equal strength", "{a} went to war with {d}, its equal in strength."))
AGAIN = "{a} went to war with {d} again over what {d} holds and {a} claims: an earlier peace had given it nothing."
PIN = "the DM's pin"
TRUCE = " A truce stands between them."
PEACE = ("{a} and {d} made peace with nothing won." + TRUCE,
         "{d} held off {a}, and peace was made with nothing conceded." + TRUCE)
WON = {"": "{a} prevailed over {d}, and peace was made." + TRUCE,
       "claim": "{a} prevailed over {d}, and peace was made; what {a} claims is the DM's to rule on." + TRUCE,
       "rival": "{a} humbled its rival {d}, and peace was made." + TRUCE,
       "embargo": "{a} prevailed over {d}, and the embargo was ended." + TRUCE,
       "wrong": "{a} prevailed over {d}, and the old wrong is answered." + TRUCE}
OFFER = "{a} won its war and could now take what it claims from {d}; nothing changes hands unless the DM rules so."


def on(root: Path = ROOT) -> bool:
    return turn.on(root, SWITCH)


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The numbers: the defaults, the file laid over them, then `over`, all checked the same way; each refusal is one
    plain line naming the file and the key. Numbers that could never settle are refused from the numbers alone."""
    path = Path(root, FILE)
    return _sound(turn.laid(path, DEFAULTS, over), path.name)


def _sound(out: dict, name: str) -> dict:
    """The numbers, checked: each refusal is one plain line that names where they came from and the key."""
    for key in sorted(out, key=str):
        if key not in LIMITS:
            raise ValueError(f"{name}: {key} is not a number this file has")
    for key, (low, high) in LIMITS.items():
        if not turn.whole(out[key]) or not low <= out[key] <= high:
            raise ValueError(f"{name}: {key} must be a whole number from {low} to {high}"
                             + (": a cause that never fades could never clear" if key == "fade_war" else ""))
    if out["war_odds"] > out["war_out_of"]:
        raise ValueError(f"{name}: war_odds is more than war_out_of: a war cannot come more often than every year")
    if out["war_longest"] > out["war_most"]:
        raise ValueError(f"{name}: war_longest is more than war_most: a war would be drawn longer than the longest "
                         "war allowed")
    warm = sum(out[key] for key in ("op_bloc", "op_alliance", "op_marriage", "op_guarantee", "op_trade"))
    cold = sum(out[key] for key in ("op_embargo", "op_rival", "op_claim", "op_war"))
    if warm > SCALE or cold < -SCALE:
        raise ValueError(f"{name}: the op_ numbers can sum to {warm} and to {cold}, past the scale of -{SCALE} to "
                         f"{SCALE}: an opinion would sit on its bound. Lower one of them")
    return out


def _world(world) -> dict:
    """The world given, checked and turned to numbers: each refusal is one plain line."""
    def no(why: str) -> ValueError:
        return ValueError("the world given: " + why)
    if not isinstance(world, dict) or not isinstance(world.get("realms"), (list, tuple)) or not world["realms"]:
        raise no("it must be one { ... } with a list of realms")
    realms = list(world["realms"])
    if len(realms) > MOST_REALMS:
        raise no(f"it may have at most {MOST_REALMS} realms")
    for name in realms:
        if not isinstance(name, str) or not name.strip() or name != name.strip():
            raise no("every realm must have a name, with no space at either end")
        if any(ch.isnumeric() for ch in name):           # so that an event's sentence can never hold a number
            raise no(f"the realm name {name} holds a digit; write the number as a word")
        if realms.count(name) > 1:
            raise no(f"two realms are both named {name}")
    reads, opening, memory = tuple(world.get("reads", ())), world.get("opening", 0), world.get("memory", {})
    if any(n not in READS for n in reads):
        raise no(f"reads may name only the shared lists {', '.join(READS[:-1])} and {READS[-1]}")
    if not turn.whole(opening) or opening < 0:
        raise no("opening must be a whole year, 0 or more")
    if not isinstance(memory, dict) or any(k not in realms or not turn.whole(memory[k])
                                           or not 1 <= memory[k] <= MOST_FADE for k in sorted(memory, key=str)):
        raise no(f"memory must give realms of this world a whole number of years from 1 to {MOST_FADE}")

    def pair(row: dict, what: str) -> tuple:
        a, b = row.get("a"), row.get("b")
        if a not in realms or b not in realms or a == b:
            raise no(f"{what} must name two different realms of this world as a and b, not {a!r} and {b!r}")
        return realms.index(a), realms.index(b)
    ties, facts, seen = {}, [], []
    for place, t in enumerate(world.get("ties", ())):
        if not isinstance(t, dict) or t.get("kind") not in TIES:
            raise no(f"tie {place}: its kind must be one of {', '.join(TIES)}")
        a, b = pair(t, f"tie {place}")
        since, until = t.get("since", 0), t.get("until")
        if not turn.whole(since) or not (until is None or (turn.whole(until) and until >= since)):
            raise no(f"tie {place}: since must be a whole year, and until a year no earlier, or left out")
        ties.setdefault((min(a, b), max(a, b)), []).append((t["kind"], since, until, a))
    for place, f in enumerate(world.get("facts", ())):
        if not isinstance(f, dict) or f.get("kind") not in FACTS:
            raise no(f"fact {place}: its kind must be one of {', '.join(sorted(FACTS))}")
        a, b = pair(f, f"fact {place}")
        year, size, fade = f.get("year"), f.get("size"), f.get("fade")
        if not (turn.whole(year) and turn.whole(size) and turn.whole(fade)) or year > 0 or not 0 < abs(size) <= SCALE \
                or (size > 0) != (f["kind"] == "old kindness"):
            raise no(f"fact {place}: year must be 0 or earlier, and size a whole number to {SCALE} either way and not "
                     "0: under 0 for an old wrong, over 0 for an old kindness")
        if not 1 <= fade <= MOST_FADE:
            raise no(f"fact {place}: fade must be from 1 to {MOST_FADE} years: a cause that never fades could never "
                     "clear")
        if year + fade <= opening:
            raise no(f"fact {place}: it would be spent by year {year + fade}, no later than year {opening}, the first "
                     "in which any two realms can meet; give it a longer fade")
        if (a, b, f["kind"]) in seen:
            raise no(f"fact {place}: {realms[a]} already holds one {f['kind']} against {realms[b]}; one of a kind")
        seen.append((a, b, f["kind"]))
        facts.append((a, b, FACTS[f["kind"]], year, size, fade))
    count = len(realms)
    return {"realms": realms, "count": count, "reads": reads, "opening": opening, "ties": ties, "facts": facts,
            "memory": {realms.index(k): memory[k] for k in sorted(memory)},
            "pairs": [(i, j) for i in range(count) for j in range(i + 1, count)]}


def _worth(size: int, made: int, fade: int, year: int) -> int:
    """What a dated cause is worth in a year: its size, less an even part for each year gone; nothing once its years
    are up, and never past nothing."""
    left = fade - (year - made)
    if fade <= 0 or left <= 0:
        return 0
    return abs(size) * left // fade * (1 if size > 0 else -1)


def _slots(count: int, i: int, j: int) -> range:
    return range((i * count + j) * SLOTS * 4, (i * count + j + 1) * SLOTS * 4, 4)


def _live(causes: list, count: int, year: int, i: int, j: int) -> list:
    """The causes i holds against j that are worth something this year, as (kind, worth)."""
    got = [(causes[s], _worth(causes[s + 2], causes[s + 1], causes[s + 3], year)) for s in _slots(count, i, j)]
    return [(kind, worth) for kind, worth in got if kind and worth]


def _hold(causes: list, count: int, year: int, i: int, j: int, kind: int, made: int, size: int, fade: int) -> None:
    """Give i a cause against j. It takes the slot of its own kind, else an empty one, else the faintest today."""
    def faint(s: int) -> tuple:
        worth = abs(_worth(causes[s + 2], causes[s + 1], causes[s + 3], year)) if causes[s] else 0
        return (causes[s] != kind, worth, causes[s + 1], s)
    s = min(_slots(count, i, j), key=faint)
    causes[s:s + 4] = [kind, made, size, fade]


def _standing(w: dict, year: int, i: int, j: int, closed: list) -> list:
    """The standing ties in force between i and j this year, as i sees them: a claim or an embargo of j's on i reads
    "claimed" or "embargoed". A claim settled or an embargo ended by the run no longer stands."""
    out = []
    for kind, since, until, a in w["ties"].get((min(i, j), max(i, j)), ()):
        if since <= year and (until is None or year <= until):
            if kind in ("claim", "embargo"):
                if closed[a * w["count"] + i + j - a] & (1 if kind == "claim" else 2):
                    continue
                kind = kind if a == i else kind + "ed"
            out += [kind] * (kind not in out)            # a tie written twice counts once
    return out


def opinion(world: dict, lists: dict, year: int, n: dict, a: str, b: str) -> tuple:
    """What a thinks of b in a year, summed afresh: (the sum, held inside the scale; its named terms, heaviest
    first). `lists` is a state's lists and `n` the numbers. Nothing is stored."""
    w = _world(world)
    i, j = w["realms"].index(a), w["realms"].index(b)
    terms = [(WORDS[k][1], n[WORDS[k][0]]) for k in _standing(w, year, i, j, lists["tie_closed"])]
    terms += [(CAUSES[kind], worth) for kind, worth in _live(lists["tie_cause"], w["count"], year, i, j)]
    terms = sorted((t for t in terms if t[1]), key=lambda t: (-abs(t[1]), t[0]))
    return max(-SCALE, min(SCALE, sum(v for _, v in terms))), terms


def band(total: int) -> str:
    """A word for an opinion, for a sentence. It is read off the sum and has no rule of its own."""
    return next((word for top, word in BANDS if total <= top), "friendly")


def _weigh(w: dict, num, year: int, i: int, j: int, got: tuple) -> tuple:
    """What pushes i toward war with j: (the sum, the named terms heaviest first). Near-equal strength is added only
    to a pair that has a cause already: by itself it is no cause."""
    causes, closed, people = got[0], got[2], got[5]
    ties = _standing(w, year, i, j, closed)
    wrong = sum(-v for k, v in _live(causes, w["count"], year, i, j) if k in WRONGS and v < 0)
    terms = [("claim", num("w_claim") * ("claim" in ties)), ("rival", num("w_rival") * ("rival" in ties)),
             ("embargo", num("w_embargo") * ("embargoed" in ties)), ("wrong", num("w_wrong") * wrong // 100)]
    terms = [t for t in terms if t[1] > 0]
    low, high = sorted((people[i], people[j]))
    if terms and low * 4 >= high * 3 and num("w_even") > 0:
        terms.append(("even", num("w_even")))
    terms.sort(key=lambda t: (-t[1], KEYS.index(t[0])))
    return sum(v for _, v in terms), terms


def _begin(hand, w: dict, got: tuple, i: int, j: int, pin: dict | None = None) -> bool:
    """Offer the war between i and j (i the lower). The side that weighs more began it and its heaviest term is the
    cause. With no named cause there is no war, unless the DM pinned it. True when the war stands."""
    realms, year = w["realms"], hand.year
    mine, theirs = (_weigh(w, hand.number, year, x, y, got) for x, y in ((i, j), (j, i)))
    a, terms = (i, mine[1]) if mine[0] >= theirs[0] else (j, theirs[1])
    if not terms:
        if pin is None:
            return False
        a = realms.index(pin["subject"])
    code = KEYS.index(terms[0][0]) + 1 if terms else 0
    ends = year + 1 + hand.draws("length", i, j)[0] % hand.number("war_longest")
    again = code == 1 and got[7][a * w["count"] + i + j - a]
    line = pin["line"] if pin else (AGAIN if again else TERMS[code - 1][1]).format(a=realms[a], d=realms[i + j - a])
    said = (pin["subject"], pin["other"]) if pin else (realms[i], realms[j])     # the pair, so a drop holds the pair
    if not hand.offer("war", said[0], line, other=said[1], ends=ends, rank=1,
                      causes=[TERMS[KEYS.index(k)][0] for k, _ in terms] or (PIN,)):
        return False
    at = 4 * (i * w["count"] + j)
    got[3][at:at + 4] = [ends, year, 1 if a == i else 2, code]
    return True


def _won(field, war: list, count: int, a: int, d: int) -> tuple:
    """What a won in the field beyond what d won there, this war, and whether anything was fought:
    (battles, places, True or False). A battle that neither had is a battle all the same."""
    at = min(a, d) * count + max(a, d)
    if not field or not war[4 * at] or field[6 * at] != war[4 * at + 1]:
        return 0, 0, False
    one, two, three, four, nobody = field[6 * at + 1:6 * at + 6]
    sign = 1 if a < d else -1
    return sign * (one - two), sign * (three - four), any((one, two, three, four, nobody))


def _why(names: list, people: list, lead: tuple, a: int, d: int, won: int) -> tuple:
    """Why the peace went as it did, in words that are true of this war. `won` is as in _peace. A realm is the greater
    one only past what a war calls near-equal strength (_weigh), so that a war and its peace never disagree."""
    battles, places, fought = lead
    if not fought:
        return ()
    if battles + places == 0:
        return (("the field was even", "neither could go on") if won == 0 else ("the field was even",))
    x, y, s = (a, d, 1) if battles + places > 0 else (d, a, -1)
    did = (f"{names[x]} won the field",) * (s * battles > 0) + (f"{names[y]} opened gates to {names[x]}",) * (s * places > 0)
    if won == 0:
        return (*did, "neither could go on")
    if (won == 1) == (x == a):
        return did
    return (*did, f"{names[y]} was the greater realm" if people[x] * 4 < people[y] * 3 else
            f"{names[y]} was lucky in the peace")


def _peace(hand, w: dict, got: tuple, i: int, j: int) -> None:
    """End the war between i and j: who prevailed goes by the field, size and luck, the goal named at the start fixes
    the terms, and every peace makes a truce, a memory for each side and a toll. A change of holder is only offered."""
    causes, truce, closed, war, toll, people, field, pressed = got
    count, year, num, realms = w["count"], hand.year, hand.number, w["realms"]
    at = 4 * (i * count + j)
    a, d = (i, j) if war[at + 2] == 1 else (j, i)
    key = KEYS[war[at + 3] - 1] if war[at + 3] else ""
    luck = hand.draws("peace", i, j, count=3)
    lead = _won(field, war, count, a, d)
    more = lead[0] + lead[1]                             # a point for a battle, a point for a place
    sure = min(num("peace_field_most"), abs(more) * num("peace_field"))              # the field's part, in the hundred
    both = people[a] + people[d]
    won = 0 if luck[0] % 100 * 100 < num("peace_neither") * (100 - sure) else \
        1 if luck[1] * both * 100 < (people[a] * (100 - sure) + (both * sure if more > 0 else 0)) * chance.TOP else 2
    line = (PEACE[0] if won == 0 else PEACE[1] if won == 2 else WON.get(key, WON[""])).format(a=realms[a], d=realms[d])
    if not hand.offer("peace", realms[i], line, other=realms[j], rank=1,
                      causes=(*_why(realms, people, lead, a, d, won), TERMS[KEYS.index(key)][0] if key else PIN)):
        if year - war[at + 1] < num("war_most"):
            war[at] = year + 1                           # the DM dropped this peace: the war goes on a year
            return
        won = 0                                          # the longest war allowed: it ends unsaid, with nothing won
    war[at:at + 4] = [0, 0, 0, 0]
    truce[i * count + j] = year + num("truce")
    most = num("toll_most")
    toll[a], toll[d] = 1 + luck[2] % most, 1 + luck[2] // 16 % most
    if won == 1 and key == "embargo":
        closed[d * count + a] |= 2
    for s in _slots(count, a, d):
        if won == 1 and key == "wrong" and causes[s] in WRONGS:
            causes[s:s + 4] = [0, 0, 0, 0]               # the wrong is answered
    for x, y in ((a, d), (d, a)):
        lost = (won == 1 and x == d) or (won == 2 and x == a)
        _hold(causes, count, year, x, y, 2 if lost else 1, year, num("op_war"), w["memory"].get(x, num("fade_war")))
    if won == 1 and key == "claim":
        pressed[a * count + d] = 1
        hand.offer("claim pressed", realms[a], OFFER.format(a=realms[a], d=realms[d]), other=realms[d], rank=2,
                   causes=("a war won over the claim",))


def _due(hand) -> bool:
    """Does a war come this year? Each span of `war_out_of` years has `war_odds` of them, evenly apart, and where in
    the span they fall is drawn for it. Where the first span begins is drawn from the seed too."""
    long, many = hand.number("war_out_of"), hand.number("war_odds")
    draw = lambda *keys: chance.pick(hand.seed, "relations", "span", *keys, of=long)
    span, place = divmod(hand.year + draw(), long)
    return (place * many + draw(span)) % long < many


def _year(hand, w: dict) -> None:
    """The year between realms: spent causes go, wars that are over end, the DM's pins are made, and when a war is
    due (_due), the pair with the heaviest named cause goes to war."""
    _sound({key: hand.number(key) for key in DEFAULTS}, "a ruling on the numbers of relations")
    count, year, num, realms = w["count"], hand.year, hand.number, w["realms"]
    causes, truce, closed, pressed, war, toll = (hand.write(n) for n in LISTS)
    people = hand.last("people") if "people" in w["reads"] else [1] * count
    met = hand.last("contact") if "contact" in w["reads"] else None
    field = hand.now("war_field") if "war_field" in w["reads"] else None
    got = (causes, truce, closed, war, toll, people, field, pressed)
    if any(toll):
        toll[:] = [0] * count
    for s in range(0, len(causes), 4):                   # a spent cause leaves the state
        if causes[s] and not _worth(causes[s + 2], causes[s + 1], causes[s + 3], year):
            causes[s:s + 4] = [0, 0, 0, 0]
    for i, j in w["pairs"]:
        if 0 < war[4 * (i * count + j)] <= year:
            _peace(hand, w, got, i, j)
    for pin in hand.pinned("holding passes"):            # the DM's ruling: the one way a holding moves
        a, d = (realms.index(x) if x in realms else -1 for x in (pin["subject"], pin.get("other", "")))
        if min(a, d) >= 0 and "claim" in _standing(w, year, a, d, closed) and hand.offer(
                "holding passes", pin["subject"], pin["line"], other=pin["other"], rank=1, causes=(PIN,)):
            closed[a * count + d] |= 1
            pressed[a * count + d] = 0
    began = False
    for pin in hand.pinned("war"):
        i, j = sorted(realms.index(x) if x in realms else -1 for x in (pin["subject"], pin.get("other", "")))
        if 0 <= i < j and not war[4 * (i * count + j)]:
            began = _begin(hand, w, got, i, j, pin) or began
    if began or not _due(hand):
        return                                           # a pinned war is the year's war
    free = [(i, j) for i, j in w["pairs"]
            if (year >= w["opening"] if met is None else met[i * count + j] or met[j * count + i])
            and not war[4 * (i * count + j)] and truce[i * count + j] < year
            and not any(k in FRIENDS for k in _standing(w, year, i, j, closed))]
    if free:
        def weight(p: tuple) -> tuple:
            return (max(_weigh(w, num, year, x, y, got)[0] for x, y in (p, p[::-1])), -p[0], -p[1])
        _begin(hand, w, got, *max(free, key=weight))


def lists(world: dict) -> dict:
    """This file's lists at year 0: all empty but for the facts the world starts with."""
    w = _world(world)
    count = w["count"]
    out = {"tie_cause": [0] * (count * count * SLOTS * 4), "tie_truce": [0] * (count * count),
           "tie_closed": [0] * (count * count), "tie_won": [0] * (count * count), "war_now": [0] * (count * count * 4),
           "war_toll": [0] * count}
    for a, b, code, year, size, fade in w["facts"]:
        _hold(out["tie_cause"], count, 0, a, b, code, year, size, fade)
    return out


def bounds(world: dict) -> dict:
    """The least and most each number may be, for the yearly checker (turn.judge)."""
    late = 2 ** 40
    return {"tie_cause": (min([-SCALE, *(f[3] for f in _world(world)["facts"])]), late), "tie_truce": (0, late),
            "tie_closed": (0, 3), "tie_won": (0, 1), "war_now": (0, late), "war_toll": (0, LIMITS["toll_most"][1])}


def steps(world: dict) -> list:
    """The year's one step for relations. Give the Run `numbers()` as its base."""
    w = _world(world)
    return [turn.Step("relations", lambda hand: _year(hand, w), last=[n for n in w["reads"] if n != "war_field"],
                      now=[n for n in w["reads"] if n == "war_field"], writes=LISTS)]


def drawn(realms: list, touch: list, seed: int, opening: int, last: int) -> dict:
    """The `ties` and `facts` of a world, drawn from its seed: {"ties", "facts"}. `touch` is the pairs of realms (by
    place, the lower first) that share a border by land or sea, so that an army can go from one to the other:
    realms that only a river joins do meet, but a war between them would pass without a blow, so nothing is drawn for
    them. `opening` is the first year any two can meet, and `last` the last year worth drawing for.

    Two in three of the pairs that touch may fall out, the others are friends. One rivalry is as old as the world and
    never ends, so no year is without a cause for war; one old wrong is carried over the founding and fades; and about
    every 150 years from the opening on another pair falls out, for a century or two. Which pair then goes to war is
    for the weighing."""
    pick = lambda of, *keys: chance.pick(seed, "ties", *keys, of=of)
    mixed = lambda pairs: sorted(pairs, key=lambda p: (chance.draws(seed, "ties", "order", *p)[0], p))
    order = mixed(touch)
    foes, friends = order[:len(order) - len(order) // 3], order[len(order) - len(order) // 3:]
    ties, facts = [], []

    def sides(p: tuple, *keys) -> dict:
        """Who claims, shuts out or was wronged, and by whom."""
        a, b = p if pick(2, "side", *keys) else p[::-1]
        return {"a": realms[a], "b": realms[b]}
    if foes:
        ties.append({"kind": "rival", **sides(foes[0], "old"), "since": 0, "until": None})
        facts.append({"kind": "old wrong", **sides(foes[1 % len(foes)], "wrong"), "year": -pick(40, "wrong year"),
                      "size": -100 - 10 * pick(7, "wrong size"), "fade": opening + 500 + 100 * pick(6, "wrong fade")})
    for k, year in enumerate(range(opening, last, 150) if foes else ()):
        since = year + pick(100, "since", k)
        ties.append({"kind": ("claim", "rival", "embargo")[pick(3, "kind", k)], **sides(foes[(k + 2) % len(foes)], k),
                     "since": since, "until": since + 100 + pick(100, "until", k)})
    for k, p in enumerate(friends):
        since = opening + pick(200, "friends", k)
        ties.append({"kind": ("alliance", "bloc", "guarantee", "trade")[pick(4, "friend", k)], **sides(p, "friend", k),
                     "since": since, "until": since + 200 + pick(300, "friends until", k)})
    if friends:
        facts.append({"kind": "old kindness", **sides(friends[0], "kindness"), "year": -pick(40, "kindness year"),
                      "size": 50 + 10 * pick(6, "kindness size"), "fade": opening + 100 * (1 + pick(5, "kindness fade"))})
    return {"ties": ties, "facts": facts}


def made_up() -> dict:
    """A small world with no map behind it: five realms who cannot meet before year three hundred."""
    tie = lambda kind, a, b, since=0, until=None: {"kind": kind, "a": a, "b": b, "since": since, "until": until}
    return {"realms": ["Amber", "Birch", "Cedar", "Dune", "Elm"], "opening": 300, "memory": {"Elm": 150},
            "ties": [tie("rival", "Amber", "Cedar"), tie("claim", "Birch", "Dune"), tie("bloc", "Amber", "Birch"),
                     tie("embargo", "Cedar", "Elm", 350), tie("alliance", "Dune", "Elm", 400, 700)],
            "facts": [{"kind": "old wrong", "a": "Dune", "b": "Amber", "year": -40, "size": -60, "fade": 900}]}


def main(argv=None) -> int:
    ap = Asked(prog="python -m worldengine.relations", description=__doc__, exit_on_error=False,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--years", type=int, default=1000, help="how many years to run (1000)")
    ap.add_argument("--seed", type=int, default=7, help="the world's seed (7)")
    for key in ("war_out_of", "truce", "fade_war"):
        ap.add_argument("--" + key, type=int, help=f"in place of {key} in {FILE}")
    try:
        a = ap.parse_args(argv)
        if a.years < 0:
            raise ValueError("--years must be 0 or more")
        n = numbers(over={key: getattr(a, key) for key in ("war_out_of", "truce", "fade_war")
                          if getattr(a, key) is not None})
        world = made_up()
        edges = bounds(world)
        run = turn.Run(State(0, lists(world)), steps(world), a.seed, n,
                       check=lambda before, after, out, law: turn.judge(before, after, out, law, bounds=edges))
        run.to(a.years)
    except (argparse.ArgumentError, ValueError) as e:
        return turn.refused(e)
    print("Relations between five made-up realms. Free: no model is called and nothing is saved. The switch "
          f"world_relations is {'on' if on() else 'off'}.")
    told = events.chronicle(run.told())
    for century in range((a.years + 99) // 100):
        print(f"\nYears {century * 100} to {century * 100 + 99}")
        print("\n".join("  " + line for line in told.get(century, ["Nothing passed between the realms."])))
    print(f"\nHow they stand in year {a.years}:")
    for x, y in (("Amber", "Cedar"), ("Cedar", "Amber"), ("Birch", "Dune"), ("Dune", "Amber"), ("Elm", "Cedar")):
        total, terms = opinion(world, run.state.lists, a.years, n, x, y)
        print(f"  {x} of {y}: {total} ({band(total)}): " + (", ".join(f"{word} {worth}" for word, worth in terms)
                                                             or "nothing stands between them"))
    wars = sum(e["kind"] == "war" for e in run.told())
    print(f"\n{wars} war{'s' * (wars != 1)} in {a.years:,} years; the yearly checker found {len(run.faults)} "
          f"fault{'s' * (len(run.faults) != 1)}.")
    print("Chain " + run.chain[a.years])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
