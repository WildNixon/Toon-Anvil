"""A battle for the world engine, and its account in plain sentences.
Calls no model. Whole numbers only; chance is worked out from the seed, the year, the place and the turn, so a battle can
be fought again exactly. Every number is in config/world_battles.json, PROVISIONAL. A battle is a proposal: it changes no
board, no map and no text, and no call is given any of it. Every army here is made up.

  python -m worldengine.battle [accounts] [SEED]    ten made-up battles, told in words
  python -m worldengine.battle trial [BATTLES]      the plan's checks, on made-up armies (1,000 each as given, some seconds)
"""
from __future__ import annotations

import re
import sys
from functools import lru_cache
from pathlib import Path

from . import magic
from .magic import powers as P
from .magic.field import UNIT, named, whole

ROOT = Path(__file__).resolve().parent
LAKH = 100_000  # deaths are counted in this many men, so that a few in a thousand is still a whole number
WINGS = ("left", "centre", "right")
HOURS = ((3, "at first light"), (9, "early in the morning"), (18, "in the morning"), (30, "before noon"), (36, "near noon"), (50, "in the afternoon"), (99, "toward dusk"))
TRIED = {"fire": "call fire down on {foe}", "bane": "loose a bane on {foe}", "sleep": "send sleep among {foe}", "healing": "mend the wounded of {us}",
         "earth": "raise the ground before {us}", "veil": "hide the men of {us}", "fortune": "turn the luck of the day for {us}", "ward": "hold the line of {us} fast"}
PARTS = ("name", "price", "rare", "nerve", "men", "strike", "guard", "speed", "volley", "skirmish", "mounted", "against", "ground")  # what a kind of soldier may have
BY_CODE = ("suited", "matched", "leader", "weary")  # the states a battle sets for itself as it goes
ONCE = ("shot", "slip", "through", "reserve", "rally", "flank", "charge_fails", "charge_broken", "charge_home")  # told once for each side: they happen all day
CALLED = {"fire": "called fire down on {foe}", "bane": "loosed a bane on {foe}", "sleep": "sent sleep and false shapes among {foe}",
          "healing": "mended the wounded of {us}", "earth": "raised the ground before {us}", "veil": "hid the men of {us} until they struck",
          "fortune": "turned the luck of the day for {us}", "ward": "held the line of {us} fast"}
SAY = {"shot": "As the enemy came in, the {kind} of {side} shot, and men fell before the lines met.",
       "slip": "Rushed {hour}, the {kind} of {side} did not stand to be caught. They fell back and shot as they went.",
       "leader": "{who}, who led {side}, fell {hour}, and the news went down the line.",
       "charge_fails": "The {kind} of {side} charged {hour}. The line stood, and they veered off.",
       "charge_broken": "The {kind} of {side} charged {hour}. The line stood, and broke them.",
       "charge_home": "The {kind} of {side} rode {hour} at men who were already wavering, and went through.",
       "through": "{side} broke right into the enemy {wing} {hour}.",
       "flank": "A gap opened on the {wing} of {side} {hour}, and the men beside it were struck from the side.",
       "wing": "The {wing} of {side} gave way {hour}.",
       "reserve": "{side} sent in the men behind on the {wing} {hour}.",
       "rally": "On the {wing} of {side}, men who had run stopped {hour} and came back behind the line.",
       "holds": "The {wing} of {side} was struck again and again, and held to the end.",
       "working": "{who} {did} {hour}, and paid for it in {toll}{twice}.",
       "turned": "{who} tried to {did} {hour}, and {by} turned it aside. The try was paid for in {toll}{twice}.",
       "maker": "The men who guarded {who} broke {hour}, and {who} was lost.",
       "picked": "Nobody was left to stand before {who}, and {hour} the {kind} of {foe} shot {who} down.",
       "relic": "The enemy saw the relic {hour}, and those nearest went mad and ran.",
       "rout": "{side} broke {hour}.",
       "chased": "The riders followed, and many were cut down as they ran.", "hunted": "They were followed on foot, and many were cut down as they ran.", "away": "Most of them got away.",
       "last": "The last of {side} were cut down {hour}. None of them had fled.", "last_mad": "The last of {side} who had not run mad were cut down {hour}.",
       "stood": "The fiends among them did not run, and were cut down where they stood.",
       "both": "Both sides were spent {hour}, and nobody held the field.",
       "none": "Neither side broke. They drew apart as the light went."}


def rules(root: Path = ROOT) -> dict:
    r = P.rules(root)
    check(r)
    return r


def check(r: dict) -> None:
    """Refuse a file of numbers that would break a battle, naming every fault."""
    faults: list = []
    b, m, kinds, lands, states = (named(faults, r, part) for part in ("battle", "magic", "kinds", "lands", "states"))
    workings = named(faults, m, "workings")
    for part, box in (("kind", kinds), ("land", lands), ("state", states), ("working", workings)):
        faults += [f"{part} {name} must hold its parts by name, in curly brackets" for name, x in box.items() if not isinstance(x, dict)]
    if faults:
        raise ValueError(P.FILE + ": " + "; ".join(faults))
    words = lambda v: isinstance(v, (list, tuple)) and all(isinstance(x, str) for x in v)  # noqa: E731
    whole(faults, "battle", b, ("turns", "front", "worth", "chase_each", "whole", "shot_against", "quick"), 1)
    whole(faults, "battle", b, ("breaks", "tired", "strain_dead", "rush", "through", "stands", "turned", "impaled", "army_breaks", "rally", "rally_heart", "luck", "chase", "chase_most", "leader_falls", "shot_long", "shot_best", "shot_close", "shot_leaves", "slip"), 0, UNIT)
    whole(faults, "battle", b, ("strain", "scar", "won", "won_dead", "lost", "lost_dead", "through_heart", "through_dead", "open_flank", "open_dead", "rest", "grief",
                                "fright", "dread", "leader_shock", "shot", "shot_dead", "shot_deep", "slips"))
    whole(faults, "magic", m, ("least", "maker_shock"))
    whole(faults, "magic", m, ("pace", "loose_share", "turn_often"), 0, UNIT)
    if b and type(b.get("turns")) is int and b["turns"] > HOURS[-1][0]:
        faults.append(f"battle.turns may be {HOURS[-1][0]} at most: the account has no hour after that")
    if not faults and b["rally_heart"] < b["breaks"]:
        faults.append("battle.rally_heart may not be under battle.breaks: a band that came back would run again at once")
    if {*BY_CODE, "loose"} - set(states) or set(CALLED) - set(workings):
        faults.append("states and magic.workings must hold every one a battle uses: " + ", ".join([*BY_CODE, "loose", *CALLED]))
    fixed = set(states) - set(BY_CODE)
    if not isinstance(r.get("together"), list) or any(not isinstance(t, dict) or not words(t.get("all")) or not words([t.get("gives")]) or t["gives"] not in fixed or set(t.get("all", ())) - fixed - set(lands) for t in r["together"]):
        faults.append("together must name states and lands of this file, and none of " + ", ".join(BY_CODE) + ", which come and go in a battle")
    for name, k in kinds.items():
        if not (isinstance(k.get("name"), str) and words(k.get("against")) and words(k.get("ground"))):
            faults.append(f"kind {name}: name, against and ground are needed")
            continue
        whole(faults, f"kind {name}", k, ("men", "price"), 1)
        if "rare" in k:
            whole(faults, f"kind {name}", k, ("rare",), 0, UNIT)
        if "nerve" in k:
            whole(faults, f"kind {name}", k, ("nerve",), b["breaks"] if type((b or {}).get("breaks")) is int else 0, UNIT)
        if "volley" in k:
            whole(faults, f"kind {name}", k, ("volley",), 1)
        if "skirmish" in k and (k["skirmish"] is not True or "volley" not in k):
            faults.append(f"kind {name}: skirmish may only be true, and only for a kind that shoots, which has a volley")
        whole(faults, f"kind {name}", k, ("speed",), 1)
        if set(k) - set(PARTS) or k.get("mounted", True) is not True:
            faults.append(f"kind {name}: mounted may only be true, and no part may have a name but " + ", ".join(PARTS))
        for part in ("strike", "guard"):
            if not isinstance(k.get(part), list) or len(k[part]) != 3 or any(type(x) is not int or x < 0 for x in k[part]) or not sum(k[part]):
                faults.append(f"kind {name}: {part} must be three whole numbers, 0 or more and not all 0")
        if set(k.get("against", ())) - set(kinds) or set(k.get("ground", ())) - set(lands):
            faults.append(f"kind {name}: against and ground must name kinds and lands of this file")
    for name, land in lands.items():
        whole(faults, f"land {name}", land, ("front",), 1, UNIT)
        whole(faults, f"land {name}", land, ("edge",))
    for name, s in states.items():
        if any(type(s.get(k, 0)) is not int for k in ("flat", "add", "mult", "post")) or s.get("mult", 1) < 0 or not words(s.get("only", ())) or set(s.get("only", ())) - set(kinds) or set(s) - {"flat", "add", "mult", "post", "only"}:
            faults.append(f"state {name}: whole numbers, mult 0 or more, only kinds of this file, and no part may have a name but flat, add, mult, post, only")
    for name, w in workings.items():
        if w.get("on") not in ("us", "them") or set(w) - {"on", "heart", "dead", "mend", "opens"}:
            faults.append(f"working {name}: on must be us or them, and no part may have a name but on, heart, dead, mend, opens")
        whole(faults, f"working {name}", w, ("heart", "dead") if w.get("on") == "them" else ("heart", "mend"))
    if faults:
        raise ValueError(P.FILE + ": " + "; ".join(faults))


# ---- what acts on a band --------------------------------------------------------------------------------------------------

def add_up(base: int, states: list[dict], least: int = 1, most: int = 10 ** 6) -> int:
    """Everything that acts on a band, in one pass and in any order: base and flat, times one plus the added shares, times
    each multiplier, plus what comes after. It divides once, at the end: dividing at each step would make the order matter."""
    flat, share, top, bottom, post = base, UNIT, 1, 1, 0
    for s in states:
        flat, share, post = flat + s.get("flat", 0), share + s.get("add", 0), post + s.get("post", 0)
        top, bottom = top * s.get("mult", UNIT), bottom * UNIT
    return max(least, min(most, max(0, flat) * max(0, share) * top // (UNIT * bottom) + post))


def bits(names, r: dict) -> int:
    """The states of a band as one number, a bit for each, with what they make together."""
    held = set(names)
    held |= {t["gives"] for t in r["together"] if set(t["all"]) <= held}
    return sum(1 << i for i, name in enumerate(r["states"]) if name in held)


def worth_of(r: dict):
    """The worth of a band in a rush, or when it shoots, by its kind, its enemy's and its states: each is worked out once and looked
    up after. What a kind that shoots is strong against, and the weather that names it, are felt when it shoots and not up close."""
    named = list(r["states"].items())

    @lru_cache(maxsize=None)
    def worth(kind: str, foe: str, land: str, mask: int, edge: int, shot: bool = False) -> int:
        k = r["kinds"][kind]
        near = "volley" in k and not shot  # one that shoots, now hand to hand
        on = [s for i, (_, s) in enumerate(named) if mask >> i & 1 and ("only" not in s or kind in s["only"] and not near)]
        on += [r["states"]["suited"]] * (land in k["ground"]) + [r["states"]["matched"]] * (foe in k["against"] and not near) + [{"add": 50 * edge}]
        return add_up(k["men"] * (k["volley"] if shot else sum(k["strike"] + k["guard"])) * UNIT // r["battle"]["worth"], on)
    return worth


def price(army: dict, r: dict) -> int:
    """What an army costs, where a band of heavy foot is 100. Refuses one with more of a rare kind than anybody can raise."""
    count, total = {}, sum(n for _, n in army["bands"])
    for kind, n in army["bands"]:
        count[kind] = count.get(kind, 0) + n
    for kind, n in count.items():
        most = max(1, total * r["kinds"][kind].get("rare", UNIT) // UNIT)
        if n > most:
            raise ValueError(f"{army['name']}: {r['kinds'][kind]['name']} are rare: {most} of these {total} bands at most, not {n}")
    return sum(n * r["kinds"][kind]["price"] for kind, n in count.items())


# ---- those who work magic ---------------------------------------------------------------------------------------------------

def sound(a: dict, r: dict) -> None:
    """Refuse, in words, an army that cannot be fought with."""
    name, count, bands = a.get("name", "an army"), lambda v: type(v) is int and v >= 0, a.get("bands")  # noqa: E731
    if not isinstance(bands, list) or any(len(x) != 2 or x[0] not in r["kinds"] or not count(x[1]) for x in bands):
        raise ValueError(f"{name}: bands must be pairs of a kind of soldier this file has and how many, 0 or more")
    if not count(a.get("sworn", 0)) or not (a.get("fiends") in (None, True, False) or count(a["fiends"])) or not count(a.get("skill", UNIT)):
        raise ValueError(f"{name}: sworn, fiends and skill must be whole numbers, 0 or more (fiends may be true, for all of them)")
    if a.get("order", "close") not in ("close", "loose"):
        raise ValueError(f"{name}: order must be close or loose")
    for c in a.get("casters", ()):
        if type(c.get("temper")) is not int or not 0 <= c["temper"] <= 20 or not isinstance(c.get("strands"), (list, tuple)) or not c.get("name") or not count(c.get("mages", 1)):
            raise ValueError(f"{name}: a caster needs a name, a Temper from 0 to 20 and strands, and a circle its mages")


def makers(army: dict, r: dict, system: dict, year: int, seed: int, side: int, front: int) -> list[dict]:
    """An army's casters and circles, each with its workings for the day: what its Temper gives at the greatest Heat it can
    reach, and one more past it if it will overreach. A caster: {"name", "temper", "strands"}, "overreach": true if so. A circle has
    "mages" too, and the Temper is each mage's."""
    out, live = [], {d["id"] for d in system["disciplines"] if d.get("from") is None or year >= d["from"]}
    for i, c in enumerate(army.get("casters", ())):
        s = magic.sheet(system, {"name": c["name"], "temper": c["temper"]})
        one = {"name": c["name"], "force": s["force"], "heat": s["reach"], "left": s["embers"].get(s["reach"], 0), "circle": "mages" in c,
               "strands": sorted(set(c["strands"]) & live), "at": P.chance(seed, side, i, "stands") * front // UNIT, "over": bool(c.get("overreach"))}
        if one["circle"]:
            ring = P.circle(system, r, c["mages"], c["temper"])
            one.update(force=ring["force"], heat=ring["heat"], left=ring["workings"], over=False)
        elif not one["strands"]:  # none of theirs is in the world yet: they work nothing, turn nothing, and frighten nobody by their loss
            one.update(left=0, over=False)
        out.append(one)
    return out


def ready(m: dict, least: int) -> int:
    """The Heat of the next working this maker can do that would tell on a field; 0 for none. Overreach comes last, once, and
    never past Heat 9, the highest there is."""
    if m["left"] and m["heat"] >= least:
        return m["heat"]
    past = min(9, m["heat"] + 3)
    return past if m["over"] and past > m["heat"] and past >= least else 0


def wing_of(side: int, place: int, front: int) -> str:
    """The wing a place in the line belongs to, seen from its own side: one side's left faces the other's right."""
    return WINGS[(2 * (place if side == 0 else front - 1 - place) + 1) * 3 // (2 * front)]


# ---- the battle -------------------------------------------------------------------------------------------------------------

def fight(one: dict, two: dict, r: dict, system: dict, seed: int, year: int = -900, land: str = "open", sky=()) -> dict:
    """One battle. An army: {"name", "bands": [[kind, how many], ...] the first to stand in front, "order": "close" or "loose",
    "leader", "skill" (1000 as given), "casters", "sworn": bands of oath-sworn among them, "relic", "defends": true,
    "fiends": bands of fiends among them, or true for all, "unholy": true for others whom the relic drives mad}.
    sky: rain, snow, fog, gale. Returns who won (0, 1 or None), the turn it ended, the dead, and the turning points."""
    b, m, armies, turns = r["battle"], r["magic"], (one, two), []
    roll = lambda *k: P.chance(seed, year, *k)  # noqa: E731
    worth = worth_of(r)
    for a in armies:
        sound(a, r)
    if land not in r["lands"]:
        raise ValueError(f"no such land in this file: {land}")
    counts = [sum(n for _, n in a["bands"]) for a in armies]
    if min(counts) < 1:
        raise ValueError("each army needs a band at least")
    if set(sky) - set(r["states"]) or set(sky) & {*BY_CODE, "loose"}:
        raise ValueError("no such weather in this file: " + ", ".join(sorted(set(sky))))
    cost = [price(a, r) for a in armies]
    front = max(1, min(max(b["front"], min(counts) // 2), min(counts)) * r["lands"][land]["front"] // UNIT)
    field, start, dead, need, all_fiends = [[[] for _ in range(front)] for _ in armies], [0, 0], [0, 0], [], []
    room = b["slips"] * r["lands"][land]["front"] // UNIT  # there is less of it to give in a pass or on a wall
    for s, a in enumerate(armies):
        oaths = a.get("sworn", 0) if P.sworn(year, r, a.get("relic", False)) else 0
        fiends = counts[s] if a.get("fiends") is True else min(counts[s], a.get("fiends") or 0)
        all_fiends.append(fiends == counts[s])
        need.append(fiends + max(not fiends, -(-(counts[s] - fiends) * b["army_breaks"] // UNIT)))  # fiends fight to the last
        for i, kind in enumerate(k for k, n in a["bands"] for _ in range(n)):
            men, bare = r["kinds"][kind]["men"], i >= oaths and i < counts[s] - fiends
            heart = r["kinds"][kind].get("nerve", UNIT) if bare else UNIT  # what men of that kind begin the day with; an oath or a fiend has all of it
            field[s][i % front].append([men, heart, kind, i < oaths, men, heart, False, i >= counts[s] - fiends, room])
            # men, heart, kind, sworn, men at the start, the most heart rest gives, came back once (or went mad), a fiend, how often it can still give ground
            start[s] += men
    loose = [a.get("order") == "loose" for a in armies]
    masks = [bits([*sky, land] + ["loose"] * loose[s], r) for s in (0, 1)]
    lead, weary = bits(["leader"], r), bits(["weary"], r)
    edge = [r["lands"][land]["edge"] if a.get("defends") else 0 for a in armies]
    skill = [a.get("skill", UNIT) * (UNIT + b["luck"] * (2 * roll("day", s) - UNIT) // UNIT) // UNIT for s, a in enumerate(armies)]
    leader = [front // 2 if a.get("leader") else None for a in armies]
    who = [makers(a, r, system, year, seed, s, front) for s, a in enumerate(armies)]
    quick = lambda kind: r["kinds"][kind]["speed"] >= b["quick"]  # noqa: E731
    bold = lambda band: band[3] or band[7]  # noqa: E731  the sworn and the fiends take no fright
    size = max(b["whole"], min(counts))  # what frightens a whole army is shared out over a battle greater than `whole` bands a side
    part = lambda cost, n: cost * b["whole"] * n // size - cost * b["whole"] * (n - 1) // size  # noqa: E731  the nth such fright; nothing is lost to rounding
    runs, lost, broke, opened, struck, told, fled = [0, 0], [0, 0], [0, 0], [set(), set()], [[0] * front, [0] * front], set(), [[], []]

    def tell(kind: str, s: int, c: int | None = None, once=True, **more) -> None:
        mark = (kind, s, wing_of(s, c, front) if c is not None else "", more.get("who", ""))
        if not (once and mark in told):
            told.add(mark)
            turns.append({"turn": turn, "kind": kind, "side": s, "wing": mark[2], **more})

    def fall(band: list, lakh: int, s: int, *key) -> int:  # so many in 100,000 of a band, the odd man by chance
        n, odd = divmod(band[0] * lakh, LAKH)
        n = min(band[0], n + (roll(turn, s, *key, "man") * LAKH < odd * UNIT))
        band[0] -= n
        dead[s] += n
        return n

    def strike(band: list, heart: int, lakh: int, s: int, *key) -> int:  # a blow: the dead, and the heart it costs those who live
        n = fall(band, lakh, s, *key)
        band[1] -= heart if band[7] else heart + n * 100 // band[4] * b["grief"]  # a fiend does not grieve: only the blow tells on it
        return n

    def told_on(s: int, band: list, foe: str, share: int) -> int:  # what one band's shot does, for its range; foe is "" for a caster alone: no guard, no order, on foot
        power = worth(band[2], foe, land, masks[s], edge[s] - edge[1 - s], True) * skill[s] // UNIT * band[0] // band[4] * share // UNIT
        guard = sum(r["kinds"][foe]["guard"]) if foe else 0
        power = power * (m["loose_share"] if foe and loose[1 - s] else UNIT) * 2 * b["shot_against"] // (UNIT * (b["shot_against"] + guard))  # a bare man is hurt twice as much as one of that guard, at most
        return power // 2 if foe and quick(foe) else power  # the quick cross the ground in half the time

    def aim(s: int, c: int, band: list, share: int) -> tuple:  # one band's shot at the enemy before it
        foe = field[1 - s][c][0]
        return s, c, foe, band[2], told_on(s, band, foe[2], share)

    def shoot(shots: list, how: str) -> None:  # all worked out first, so that both sides shoot at the same time
        for i, (s, c, foe, kind, power) in enumerate(shots):
            least = min(foe[1], b["shot_leaves"]) if how != "close" else 0  # men who have not met the enemy are shaken by arrows, not broken
            if strike(foe, b["shot"] * power // UNIT, min(LAKH, b["shot_dead"] * power // UNIT), 1 - s, c, i, how) and how == "best":
                tell("shot", s, c, mount=r["kinds"][kind]["name"])
            foe[1] = max(foe[1], least)

    def slips(s: int, c: int) -> bool:  # a skirmisher gives ground before a rush, if it can: with heart and room left, and nobody quick after it
        band, foe = field[s][c][0], field[1 - s][c][0]
        return (r["kinds"][band[2]].get("skirmish", False) and band[8] > 0 and band[1] >= b["tired"] and not quick(foe[2])
                and roll(turn, s, c, "slip") < b["slip"])

    def lose(s: int, x: dict, how: str, **more) -> None:  # a caster or a circle is lost for the day
        great = ready(x, m["least"])  # the loss of one who could do nothing great frightens nobody
        x["left"], x["over"] = 0, False
        if great:
            tell(how, s, who=x["name"], **more)
            lost[s] += 1
            shock = part(m["maker_shock"], lost[s])
            for band in (y for line in field[s] for y in line if not bold(y)):
                band[1] -= shock

    def pick_off(s: int, i: int) -> None:  # one with no line in front, nor any enemy, may be shot by those who stand beside the gap
        x = who[s][i]
        c = x["at"]
        for d in (c - 1, c + 1) if not field[s][c] and not field[1 - s][c] else ():
            band = field[1 - s][d][0] if 0 <= d < front and field[1 - s][d] else None
            if ready(x, m["least"]) and band and "volley" in r["kinds"][band[2]] and roll(turn, s, i, d, "pick") < told_on(1 - s, band, "", b["shot_close"]):
                lose(s, x, "picked", mount=r["kinds"][band[2]]["name"])

    def work(s: int, i: int) -> None:  # one maker's great working this turn, if it makes one
        x = who[s][i]
        heat = ready(x, m["least"]) if x["strands"] else 0
        if not heat or roll(turn, s, i, "work") >= m["pace"]:
            return
        strand = x["strands"][roll(turn, s, i, "strand") * len(x["strands"]) // UNIT]
        w, hurt = m["workings"][strand], [(line[0][4] - line[0][0], -c) for c, line in enumerate(field[s]) if line]
        if w.get("mend") and not (hurt and max(hurt)[0]):
            return  # a healer waits until somebody is hurt
        over = heat > x["heat"]  # past their Reach: once, and the toll is doubled and lasts
        if over:
            x["over"] = False
        else:
            x["left"] -= 1
        foes = sorted((y for y in who[1 - s] if y["left"] and y["force"] >= x["force"]), key=lambda y: (not y["circle"], y["force"]))
        toll = magic.toll_for(system, heat)["id"]
        if foes and (foes[0]["circle"] or roll(turn, s, i, "turn") < m["turn_often"]):
            foes[0]["left"] -= 1
            return tell("turned", s, once=False, who=x["name"], by=foes[0]["name"], strand=strand, toll=toll, over=over)
        t = 1 - s if w["on"] == "them" else s
        spots = [c for c in range(front) if field[t][c]]
        if not spots:
            return
        c = spots[roll(turn, s, i, "where") * len(spots) // UNIT] if t != s else -max(hurt)[1] if w.get("mend") else min(spots, key=lambda k: field[t][k][0][1])
        band = field[t][c][0]
        if t != s:
            share = m["loose_share"] if loose[t] else UNIT
            n = fall(band, w["dead"] * heat * share // (5 * UNIT), t, i, "work")
            band[1] -= 0 if band[3] else w["heart"] * heat * share // (5 * UNIT) + (0 if band[7] else n * UNIT // band[4] * b["grief"] // 10)
        else:
            back = min(band[4] - band[0], (band[4] - band[0]) * w["mend"] * heat // (5 * UNIT))  # only the wounded, never more men than came
            band[0], band[1], dead[s] = band[0] + back, min(UNIT, band[1] + w["heart"] * heat // 5), dead[s] - back
            if w.get("opens"):
                opened[s].add(c)
        tell("working", s, c, once=False, who=x["name"], strand=strand, toll=toll, over=over, at=t)

    turn, ended = 0, None
    while ended is None and turn < b["turns"]:
        turn += 1
        for how in ("long", "best") if turn == 1 else ():  # the enemy comes in: first at long range, then at the best one
            shoot([aim(s, c, x, b["shot_" + how]) for s in (0, 1) for c in range(front) for x in field[s][c][:b["shot_deep"]] if "volley" in r["kinds"][x[2]]], how)
        for s in (0, 1):
            for i in range(len(who[s])):
                work(s, i)
            if turn == 1 and armies[1 - s].get("relic") and (armies[s].get("unholy") or armies[s].get("fiends")) and P.sworn(year, r):
                for c in range(max(0, front // 2 - 1), min(front, front // 2 + 2)):
                    if field[s][c] and (armies[s].get("unholy") or field[s][c][0][7]):
                        field[s][c][0][1], field[s][c][0][6] = 0, True
                        tell("relic", s)
        drawn = []
        hits = []  # (side, place, heart lost, dead in 100,000): all struck at once
        for c in range(front):
            A, B = field[0][c], field[1][c]
            if not A or not B:
                s = 0 if A else 1
                if A or B:
                    for d in (c - 1, c + 1):
                        if 0 <= d < front and field[1 - s][d]:
                            hits.append((1 - s, d, b["open_flank"], b["open_dead"]))
                            tell("flank", 1 - s, c)
                continue
            hits += [(s, c, 0 if x[0][7] else b["strain"], b["strain_dead"]) for s, x in enumerate((A, B))]  # standing off does not tire a fiend
            if roll(turn, c, "rush") >= b["rush"]:
                continue
            back = [s for s in (0, 1) if c not in opened[0] ^ opened[1] and slips(s, c)]
            if back:  # the rush meets nobody: they shoot at close range as they go, and pass behind their own
                shoot([aim(s, c, field[s][c][0], b["shot_close"]) for s in back], "close")
                for s in back:
                    field[s][c][0][8] -= 1
                    tell("slip", s, c, mount=r["kinds"][field[s][c][0][2]]["name"])
                    drawn.append((s, c))
                continue
            f = (A[0], B[0])
            power = [worth(f[s][2], f[1 - s][2], land, masks[s] | (lead if leader[s] is not None and abs(leader[s] - c) < 2 else 0)
                           | (weary if f[s][1] < b["tired"] and not f[s][7] else 0), edge[s]) * skill[s] // UNIT * max(1, f[s][1]) * max(1, f[s][0]) // f[s][4] for s in (0, 1)]
            ride = [bool(r["kinds"][f[s][2]].get("mounted")) for s in (0, 1)]
            rider = ride.index(True) if ride[0] != ride[1] else None
            power = power if any(power) else [1, 1]  # two sides worth nothing are even
            win = 0 if roll(turn, c, "who") * sum(power) < power[0] * UNIT else 1
            through = roll(turn, c, "through") < b["through"]
            stood = rider is not None and (f[1 - rider][7] or f[1 - rider][1] >= b["stands"] and "volley" not in r["kinds"][f[1 - rider][2]])
            caught, sure = False, rider is not None and f[rider][2] in r["kinds"][f[1 - rider][2]]["against"]  # strong against these riders, as pikes are
            if c in opened[0] ^ opened[1]:  # a hidden band, or luck, strikes: this rush goes right through
                win = 0 if c in opened[0] else 1
                opened[win].discard(c)
                through = True
            elif stood:  # the line's heart is tried first: if it stands, the riders veer off and lose heart, and now and then are caught and broken
                win, through = 1 - rider, roll(turn, c, "caught") < b["impaled" if sure else "turned"]
                caught = through
                tell("charge_broken" if caught else "charge_fails", rider, c, mount=r["kinds"][f[rider][2]]["name"])
            elif rider is not None:
                through = win == rider and roll(turn, c, "home") < 2 * b["through"]
            struck[1 - win][c] += 1
            hits += [(win, c, b["won"], b["won_dead"]), (1 - win, c, b["lost"], b["lost_dead"])]
            if through:
                hits.append((1 - win, c, b["through_heart"], b["through_dead"]))
                if not caught:  # that is told already
                    tell("charge_home" if rider == win and not stood else "through", win, front - 1 - c, mount=r["kinds"][f[win][2]]["name"])
        for i, (s, c, heart, lakh) in enumerate(hits):
            strike(field[s][c][0], heart, lakh, s, i)
        for s, c in drawn:
            field[s][c].append(field[s][c].pop(0))
        gone = []
        for s in (0, 1):  # a band that ran may come back once, if men of its own still stand where it ran from; a leader near doubles the chance
            for i, (c, band) in enumerate(fled[s][:]):
                near = leader[s] is not None and abs(leader[s] - c) < 2
                if field[s][c] and roll(turn, s, i, "rally") < b["rally"] * (2 if near else 1):
                    fled[s].remove((c, band))
                    band[1], band[6] = b["rally_heart"], True
                    band[5] = max(b["rally_heart"], band[5] - (UNIT - b["rally_heart"]) * b["scar"] // UNIT)  # never whole again that day
                    field[s][c].append(band)
                    broke[s] -= 1
                    tell("rally", s, c)
        for s in (0, 1):
            for c, line in enumerate(field[s]):
                if line and (line[0][1] < b["breaks"] or not line[0][0]):
                    ran = line.pop(0)
                    broke[s] += 1
                    if ran[7] and not ran[6]:  # it does not flee: it is cut apart where it stands
                        dead[s] += ran[0]
                    elif ran[0] and not ran[6]:
                        fled[s].append((c, ran))
                    gone.append((s, c))
                    if line:
                        tell("reserve", s, c)
                elif len(line) > 1 and line[0][1] < b["tired"] and not line[0][7]:
                    line.append(line.pop(0))
                for band in line[1:]:
                    band[1] = max(band[1], min(band[5], band[1] + b["rest"]))
        for s, c in gone:
            runs[s] += 1
            dread = part(b["dread"], runs[s])
            for d, line in enumerate(field[s]):
                for band in line:
                    if not bold(band):  # and those beside the sworn, or a leader, half as much
                        calm = 2 if any(x[3] for near in field[s][max(0, d - 1):d + 2] for x in near) or (leader[s] is not None and abs(leader[s] - d) < 2) else 1
                        loss = dread + (b["fright"] // calm if abs(d - c) < 2 else 0)
                        band[1], band[5] = band[1] - loss, band[5] - loss * b["scar"] // UNIT
            if leader[s] == c and roll(turn, s, "leader") < b["leader_falls"]:
                leader[s] = None
                tell("leader", s, who=armies[s]["leader"])
                for band in (x for line in field[s] for x in line if not bold(x)):
                    band[1] -= b["leader_shock"]
            if not field[s][c] and field[1 - s][c]:
                for x in who[s]:
                    if x["at"] == c:
                        lose(s, x, "maker")
            if not any(field[s][d] for d in range(front) if wing_of(s, d, front) == wing_of(s, c, front)):
                tell("wing", s, c)
        for s in (0, 1):
            for i in range(len(who[s])):
                pick_off(s, i)
        out = [broke[s] >= need[s] or not any(field[s]) for s in (0, 1)]
        if all(out):
            tell("both", 0)
            break
        ended = out.index(True) if any(out) else None
    winner = None if ended is None else 1 - ended
    if winner is not None:
        standing = [[x for line in field[s] for x in line] for s in (0, 1)]
        came = [[(r["kinds"][k]["men"] * n, 0, k) for k, n in a["bands"] if n] for a in armies]
        pace = lambda s: b["chase_each"] * sum(x[0] * r["kinds"][x[2]]["speed"] for x in standing[s] or came[s]) // max(1, sum(x[0] for x in standing[s] or came[s]))  # noqa: E731  if none still stands, all of them are running
        share = max(b["chase"] // 2, min(b["chase_most"], b["chase"] + pace(winner) - pace(ended)))  # the faster run down the slower, and riders among the beaten hold them off
        held = sum(x[0] for x in standing[ended] if x[7])  # the men have run; the fiends among them fight on, and none is left
        dead[ended] += held
        dead[ended] += (start[ended] - dead[ended]) * share // UNIT
        c = max(range(front), key=lambda k: (struck[winner][k], -k))
        if struck[winner][c] >= 3 and field[winner][c]:
            tell("holds", winner, c)
        rode = any(r["kinds"][x[2]].get("mounted") or x[2] == "fliers" for x in standing[winner])
        mad = any(t["kind"] == "relic" and t["side"] == ended for t in turns)
        tell(("last_mad" if mad else "last") if all_fiends[ended] else "rout", ended, cut=share, rode=rode, stood=bool(held))
    return {"id": f"battle:{year}:{seed}", "year": year, "land": land, "winner": winner, "turn": turn, "start": start, "dead": dead, "price": cost, "turning_points": turns,
            "sides": [a["name"] for a in armies], "fit": False}


def account(result: dict) -> list[str]:
    """The battle as sentences, with no number in them. An army's name reads as "the men of the ford"."""
    names, out, seen = result["sides"], [], set()
    for t in result["turning_points"]:
        us, foe = names[t["side"]], names[1 - t["side"]]
        if t["kind"] in ONCE and (t["kind"], us) in seen:
            continue
        seen.add((t["kind"], us))
        bag = {"side": us, "foe": foe, "wing": t["wing"], "hour": next(w for n, w in HOURS if t["turn"] <= n), "who": t.get("who", ""),
               "kind": t.get("mount", ""), "toll": {"self": "a part of themselves"}.get(t.get("toll"), t.get("toll", "")), "by": t.get("by", ""), "twice": ", twice over" if t.get("over") else ""}
        if t["kind"] == "working":
            side = names[t["at"]]
            bag["did"] = CALLED[t["strand"]].format(us=side, foe=side)
        if t["kind"] == "turned":
            bag["did"] = TRIED[t["strand"]].format(us=us, foe=foe)
        line = SAY[t["kind"]].format(**bag)
        if t["kind"] == "rout":
            line += " " + SAY["away" if t["cut"] < 300 else "chased" if t["rode"] else "hunted"] + (" " + SAY["stood"] if t["stood"] else "")
        if line not in seen:
            seen.add(line)
            out.append(line[0].upper() + line[1:])
    return out if result["turning_points"] and result["turning_points"][-1]["kind"] in ("rout", "last", "last_mad", "both") else out + [SAY["none"]]


def one_roll(strong: int, weak: int, martial=(10, 10), edge: int = 0, *key) -> int:
    """A plain battle, for comparison: one roll of strength against strength, each commander's martial and a die of ten,
    and the defender's edge. Returns 0 or 1, the winner."""
    lead = martial[0] + P.chance(*key, "a") * 10 // UNIT - martial[1] - P.chance(*key, "d") * 10 // UNIT - edge
    luck = 700 + P.chance(*key, "r") * 600 // UNIT
    return 0 if strong * (100 + 5 * max(0, lead)) * luck > weak * (100 + 5 * max(0, -lead)) * UNIT else 1


# ---- made-up armies: the checks and the ten accounts --------------------------------------------------------------------------

FOOT = [["heavy_foot", 20]]
GIFTED = {"name": "Oda of the hill house", "temper": 11, "strands": ["fire"]}
RING = {"name": "the circle", "mages": 8, "temper": 4, "strands": ["fire"]}


def army(name: str, bands=None, **more) -> dict:
    return {"name": name, "bands": bands or FOOT, **more}


def trials() -> list[tuple[str, dict]]:
    """(what is tried, the arguments of fight). The first side is the one counted."""
    A, B = "the first army", "the second army"
    two = lambda n: [dict(GIFTED, name=f"caster {i}") for i in range(n)]  # noqa: E731
    rings = lambda n: [dict(RING, name=f"circle {i}") for i in range(n)]  # noqa: E731
    out = [("even sides, heavy foot", {}), ("half as many men again", {"one": army(A, [["heavy_foot", 30]])}),
           ("the same, the smaller holding a hill", {"one": army(A, [["heavy_foot", 30]]), "two": army(B, defends=True), "land": "hills"}),
           ("even, riders on both sides", {"one": army(A, [["heavy_foot", 14], ["light_riders", 6]]), "two": army(B, [["heavy_foot", 14], ["light_riders", 6]])}),
           ("pikes against heavy riders", {"one": army(A, [["pikes", 20]]), "two": army(B, [["heavy_riders", 20]])}),
           ("levies against heavy foot", {"one": army(A, [["levies", 20]])})]
    out += [(f"loose order against close, {n} casters each", {"one": army(A, order="loose", casters=two(n)), "two": army(B, casters=two(n))}) for n in (0, 2, 4, 8, 16)]
    out += [("four casters against none", {"one": army(A, casters=two(4))}), ("four casters against two circles", {"one": army(A, casters=two(4)), "two": army(B, casters=rings(2))}),
            ("two casters against four circles", {"one": army(A, casters=two(2)), "two": army(B, casters=rings(4))}),
            ("four oath-sworn bands against none, after the relic", {"one": army(A, sworn=4, relic=True), "year": 60})]
    return [(name, {"one": army(A), "two": army(B), **k}) for name, k in out]


def tried(job: tuple) -> str:
    name, args, n, base, r = job
    r = r or rules()
    got = [fight(r=r, system=SYSTEM or magic.load(), seed=base + i, **args) for i in range(n)]
    won = [g for g in got if g["winner"] is not None]
    lost = lambda who: sum(g["dead"][who(g)] * 1000 // g["start"][who(g)] for g in won) // max(1, len(won)) / 10  # noqa: E731
    return (f"{name:52} first wins {sum(g['winner'] == 0 for g in won) * 100 / max(1, len(won)):5.1f}%, undecided {(n - len(won)) * 100 / n:4.1f}%, "
            f"winner lost {lost(lambda g: g['winner']):4.1f}%, loser {lost(lambda g: 1 - g['winner']):4.1f}%, {sorted(g['turn'] for g in won or got)[len(won or got) // 2] * 10} minutes")


SYSTEM: dict = {}


def trial(n: int, base: int = 1_000_000) -> None:
    from multiprocessing import Pool
    quiet = rules()
    quiet["battle"].update(fright=0, dread=0)
    jobs = [(name, args, n, base, None) for name, args in trials()]
    jobs.insert(1, ("even sides, with no fright or dread", jobs[0][1], n, base, quiet))
    with Pool(4) as pool:
        for line in pool.imap(tried, jobs):
            print(line, flush=True)


def ten(seed: int) -> None:
    r, system = rules(), magic.load()
    north, south = "the northmen", "the men of the coast"
    mixed = [["heavy_foot", 10], ["pikes", 4], ["archers", 4], ["heavy_riders", 4]]
    for i in range(10):
        land, sky = ("open", "ford", "hills", "forest", "pass")[i % 5], [[], ["rain"], ["fog"], [], ["snow"]][i % 5]
        one = army(north, mixed, leader="Hald", casters=[GIFTED] if i % 2 else [])
        two = army(south, [["heavy_foot", 9], ["archers", 5], ["light_riders", 6]], leader="Captain Reve", defends=True, casters=[RING] if i % 3 == 0 else [])
        g = fight(one, two, r, system, seed + i, land=land, sky=sky)
        print(f"\n{i + 1}. {north.capitalize()} came against {south}: {land}{', ' + sky[0] if sky else ''}.")
        print("   " + "\n   ".join(account(g)))
    print("\nMade-up armies. PROVISIONAL numbers. A battle is a proposal.")


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    number = re.compile("-?[0-9]+").fullmatch
    what = a.pop(0) if a and not number(a[0]) else "accounts"
    if what not in ("accounts", "trial") or len(a) > 1 or any(not number(x) for x in a):
        print(__doc__)
        return 2
    try:
        rules()
    except ValueError as e:
        sys.exit(f"Nothing was fought: {e}")
    trial(max(1, int(a[0])) if a else 1000) if what == "trial" else ten(int(a[0]) if a else 1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
