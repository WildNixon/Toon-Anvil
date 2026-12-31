"""The living map: people counted hex by hex on a sheet laid out as the real map's is, who move by rule toward less
crowded ground with nobody made or lost. Each hex has a holder, read from who lives there; where another realm has
clearly outnumbered the holder for some steps the step offers a front, and nothing changes hands unless the DM
rules so. Whole numbers only, no chance and no clock, so the same inputs give the same bytes in any process.

This command shows it on a small made-up land: three realms, a wall with one pass, a rich valley and a coast. It is
free: no model is called and nothing is saved.

  python -m worldengine.living
  python -m worldengine.living --press 1000      (realms press on each other, so borders hold)

The picture: ~ water or closed ground, . empty land, + people but no holder, * held land where a rival leads, and
otherwise the holder's letter (a Amber, b Birch, c Cedar), a capital where the hex holds all it can feed.

What it does not do: there are no births, no deaths and no war in it, and no real map is read."""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path

from . import ROOT, hexes

FILE = "config/world_living.json"
SWITCH = "world_living"
FORMAT = 1
MOST = 10 ** 9                                           # a realm's people: keeps the step's widest product under 2^63
REALMS = 1000                                            # the most realms: keeps press x foes under 2^63 as well
FULL = 6 * 10 ** 9                                       # six neighbours each pulling its most, at rate 1000: all go
DEFAULTS = {"rate": 300, "top": 2000, "press": 0, "margin": 200, "stand": 3, "calm": 1000}
LIMITS = {"rate": (0, 1000), "top": (1000, 4000), "press": (0, 4000), "margin": (0, 4000), "stand": (1, 1000),
          "calm": (0, 1000000)}
KINDS = ("keep", "shut", "set", "holder", "never")       # the DM's pins: two masks, one hand, two on who holds
# The two sentences of an event. A realm's name holds no digit (new refuses one), so neither sentence ever does.
FRONT = ("People of {a} now outnumber those of {b} on land that {b} holds, and have for some time. {a} could claim "
         "it; nothing changes hands unless the DM rules so.")
SETTLED = "People of {a} have settled land that nobody held, and now hold it."


def _whole(n) -> bool:
    return isinstance(n, int) and not isinstance(n, bool)


def on(root: Path = ROOT, switch: str = SWITCH) -> bool:
    """True only when config/pipeline.json can be read and holds a true true. A missing or broken file, a missing key
    or any other value is off."""
    try:
        return json.loads(Path(root, "config", "pipeline.json").read_text(encoding="utf-8"))[switch] is True
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return False


def _once(pairs: list) -> dict:
    """One { ... } of a file as it is read. A key written twice is refused: the later would win without a word."""
    out = {}
    for key, value in pairs:
        if key in out:
            raise KeyError(key)
        out[key] = value
    return out


def laid(path: Path, defaults: dict, over: dict | None = None) -> dict:
    """A module's numbers, not yet checked: the defaults, its file laid over them, then `over`."""
    name = path.name
    try:
        got = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_once) if path.exists() else {}
    except KeyError as e:
        raise ValueError(f"{name}: {e.args[0]} is written twice; write it once") from None
    except (OSError, ValueError, RecursionError):
        raise ValueError(f"{name}: the file cannot be read; it must be one {{ ... }} holding the numbers") from None
    if not isinstance(got, dict):
        raise ValueError(f"{name}: the file must be one {{ ... }} holding the numbers")
    out = {**defaults, **got, **(over or {})}
    out.pop("note", None)                                # the note is words for the DM, not a number
    return out


def numbers(root: Path = ROOT, over: dict | None = None) -> dict:
    """The six numbers: the defaults, the file laid over them, then `over` (the command's flags), all checked the
    same way. Each refusal is one plain line. Thousandths throughout: 1000 stands for one."""
    path = Path(root, FILE)                              # joined so, not with /: this file holds no / at all
    name = path.name
    out = laid(path, DEFAULTS, over)
    for key in sorted(out, key=str):
        if key not in LIMITS:
            raise ValueError(f"{name}: {key} is not a number this file has")
    for key, (low, high) in LIMITS.items():
        if not _whole(out[key]) or not low <= out[key] <= high:
            raise ValueError(f"{name}: {key} must be a whole number from {low} to {high}")
    # Every hex sends on the figures as the step began, so past this a ripple grows in place of shrinking (9: the hex
    # sheet's steepest ripple). Stricter than need be on purpose: press is counted in full.
    if out["rate"] * out["top"] * (1000 + out["press"]) * 9 > 12 * 10 ** 9:
        raise ValueError(f"{name}: rate, top and press are too high together: people would slosh back and forth and "
                         "never settle. Lower one of them until rate times top times (1000 plus press) is no more "
                         "than 1,333,333,333")
    return out


def ground(wide: int, tall: int, room, ease=None) -> dict:
    """The land, checked: for each hex how many people it feeds (0: water or closed ground, never entered) and how
    easy it is to enter, 0 to 1000 (1000 everywhere when left out). It is input, not state."""
    if not (_whole(wide) and _whole(tall) and wide > 0 and tall > 0):
        raise ValueError("the sheet must be a whole number of hexes wide and tall, at least 1 each")
    count = wide * tall
    room, ease = list(room), [1000] * count if ease is None else list(ease)
    for what, values, high in (("room", room, MOST), ("ease", ease, 1000)):
        if len(values) != count:
            raise ValueError(f"{what} must have one number for each of the {count} hexes, not {len(values)}")
        for h, n in enumerate(values):
            if not _whole(n) or not 0 <= n <= high:
                raise ValueError(f"{what} on hex {h} must be a whole number from 0 to {high:,}, not {n!r}")
    return {"wide": wide, "tall": tall, "near": hexes.near(wide, tall), "room": room, "ease": ease}


def new(ground: dict, realms, people) -> dict:
    """A state at step 0 from each realm's people, one count a hex. It copies what it is given. A hex's first holder
    is the one realm with strictly the most people there; nobody there, or a tie for most, is nobody (-1)."""
    realms, room = list(realms), ground["room"]
    if len(realms) > REALMS:
        raise ValueError(f"a map may have at most 1,000 realms, not {len(realms):,}")
    for name in realms:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("every realm must have a name")
        # One spelling for one name, in any Python: no stray space, no half-made letter, accents written the one way.
        if name != name.strip() or not name.isprintable() or unicodedata.normalize("NFC", name) != name:
            raise ValueError(f"the realm name {name!a} must have no space at either end and no odd character, and "
                             "an accented letter must be written as one letter")
        if any(ch.isnumeric() for ch in name):           # so that an event's sentence can never hold a number
            raise ValueError(f"the realm name {name} holds a digit; write the number as a word")
        if realms.count(name) > 1:
            raise ValueError(f"two realms are both named {name}")
    people = [list(row) for row in people]
    if len(people) != len(realms):
        raise ValueError(f"people must have one list for each of the {len(realms)} realms, not {len(people)}")
    for name, row in zip(realms, people):
        if len(row) != len(room):
            raise ValueError(f"the people of {name} must have one count for each of the {len(room)} hexes, "
                             f"not {len(row)}")
        for h, n in enumerate(row):
            if not _whole(n) or n < 0:
                raise ValueError(f"the people of {name} on hex {h} must be a whole number of 0 or more, not {n!r}")
            if n and not room[h]:
                raise ValueError(f"{name} has people on hex {h}, which is water or closed ground: nobody can stand "
                                 "there")
        if sum(row) > MOST:
            raise ValueError(f"{name} has more than 1,000,000,000 people in all, the most a realm may have")
    holder = []
    for h in range(len(room)):
        there = [row[h] for row in people]
        most = max(there, default=0)
        holder.append(there.index(most) if most > 0 and there.count(most) == 1 else -1)
    nought = [0] * len(room)
    return {"format": FORMAT, "step": 0, "realms": realms, "people": people, "carry": [list(nought) for _ in realms],
            "holder": holder, "rival": [-1] * len(room), "lead": list(nought), "offered": list(nought)}


def mark(state: dict, numbers: dict) -> str:
    """The fingerprint of a state under its numbers: everything stored, the carried remainders too. The ground and
    the pins are inputs, not state, and are not in it."""
    rules = [part for key in sorted(numbers) for part in (key, numbers[key])]
    return hexes.mark("toonanvil-living", state["format"], state["step"], len(state["realms"]), *state["realms"],
                      *rules, *state["people"], *state["carry"], state["holder"], state["rival"], state["lead"],
                      state["offered"])


def _pins(pins, realms: list, room: list) -> tuple[dict, set, list, dict, set]:
    """The DM's pins, checked before anything moves and sorted by what they do: the most to keep for each
    (realm, hex); the (realm, hex) that are shut; the set pins in order as (place, realm, hex, count); the pinned
    holder of each hex; the (realm, hex) barred from holding. A pin that cannot be used is refused in words, named
    by its place in the list. The two sets are only ever asked "is this in it", never walked."""
    keep, shut, sets, holder, never = {}, set(), [], {}, set()
    for place, pin in enumerate(pins):
        def no(why: str) -> ValueError:
            return ValueError(f"pin {place}: {why}")
        if not isinstance(pin, dict):
            raise no("a pin must be one { ... } naming its kind, its realm and its hexes")
        kind, name, where, count = pin.get("kind"), pin.get("realm"), pin.get("hexes"), pin.get("count")
        if kind not in KINDS:
            raise no(("the pin names no kind; it must be" if kind is None else f"the kind {kind!r} is not")
                     + f" one of {', '.join(KINDS)}")
        if name is None and kind != "shut":
            raise no(f"a {kind} pin must name its realm; only a shut pin may leave it out, to shut every realm out")
        if name is not None and name not in realms:
            raise no(f"the realm {name!r} is not on this map")
        if kind in ("keep", "set") and (not _whole(count) or count < 0):
            raise no("count must be a whole number of 0 or more"
                     + (f", and a {kind} pin must give one" if count is None else f", not {count!r}"))
        if kind == "set" and count > MOST:               # each one, not only the total: the ledger is stored
            raise no(f"count must be no more than 1,000,000,000, not {count:,}")
        if not isinstance(where, (list, tuple)):
            raise no("hexes must be a list of hex numbers")
        who = range(len(realms)) if name is None else (realms.index(name),)
        for h in where:
            if not _whole(h) or not 0 <= h < len(room):
                raise no(f"{h!r} is not a hex of this sheet, whose hexes are 0 to {len(room) - 1}")
            if kind != "shut" and not room[h] and (kind, count) != ("set", 0):     # a set of 0 clears closed ground
                raise no(f"hex {h} is water or closed ground: nobody can stand there or hold it")
            for r in who:
                if kind == "keep":
                    keep[r, h] = max(count, keep.get((r, h), 0))     # two keeps on one hex: the larger
                elif kind == "shut":
                    shut.add((r, h))
                elif kind == "set":
                    sets.append((place, r, h, count))
                elif kind == "holder" and holder.get(h, r) != r:
                    raise no(f"two pins cannot both hold: hex {h} must be held by {realms[holder[h]]} and by {name}")
                elif ((r, h) in never) if kind == "holder" else (holder.get(h) == r):
                    raise no(f"two pins cannot both hold: hex {h} must be held by {name} and must never be")
                elif kind == "holder":
                    holder[h] = r
                else:
                    never.add((r, h))
    return keep, shut, sets, holder, never


def _score(own: list, everyone: list, ground: dict, numbers: dict) -> list:
    """How good each hex with room is for one realm. With `press` at 0 it is the same for every realm, and `own` is
    not read: the step then works it once and hands it to all of them."""
    near, room, top, press = ground["near"], ground["room"], numbers["top"], numbers["press"]
    score = [0] * len(room)
    for h, feeds in enumerate(room):
        if not feeds:
            continue                                     # no room: no score, and never entered
        score[h] = top - min(top, everyone[h] * 1000 // feeds)      # past `top` a fuller hex counts as no worse
        if press:                                        # other realms' people here and round here put this one off
            round_here = [j for j in (h, *near[h]) if room[j]]
            foes = sum(everyone[j] - own[j] for j in round_here) * 1000 // sum(room[j] for j in round_here)
            score[h] -= press * foes // 1000             # may go under 0, which is fine
    return score


def _move(r: int, own: list, carry: list, everyone: list, ground: dict, numbers: dict, keep: dict,
          shut: set, score: list | None = None, plan: list | None = None) -> tuple[list, list, int, int]:
    """One realm's people for one step: its new counts, its new remainders, how many changed hex and how many would
    have entered a shut hex and stayed home. Everything is read from the figures as the step began (own, carry,
    everyone) and written to fresh lists, so neither the order of the hexes nor that of the realms can change the
    result. The pins here are masks: they change who may move and where, never a count. `score` and `plan`, when
    given, are the scores and the pulls already worked this step, shared by every realm (only right when `press`
    is 0): the answer is the same, and each hex's pulls are worked once and not once a realm."""
    near, room, ease, rate = ground["near"], ground["room"], ground["ease"], numbers["rate"]
    score = _score(own, everyone, ground, numbers) if score is None else score
    plan = [None] * len(room) if plan is None else plan
    after, left, moved, pressed = list(own), list(carry), 0, 0
    for i, lives in enumerate(own):
        free = lives - keep.get((r, i), 0)               # a keep pin holds its count from below
        if free <= 0 or not room[i]:
            continue                                     # nobody free to go: the carry is kept as it is
        # Each pull is scaled by the smaller of the two rooms, so that a big hex cannot flood a small neighbour.
        pulls = plan[i]
        if pulls is None:
            pulls = plan[i] = [min(score[j] - score[i], 1000) * ease[j] * min(room[j], room[i]) // room[i]
                               if room[j] and score[j] > score[i] else 0 for j in near[i]]
        whole = sum(pulls)
        if not whole:
            left[i] = 0                                  # nowhere better: nobody leaves, and nothing is owed
            continue
        # The remainder is carried to the next step: without it a thin people would never move at all.
        leave, left[i] = divmod(free * rate * whole + carry[i], FULL)
        for j, n in zip(near[i], hexes.share(min(leave, free), pulls)):
            if (r, j) in shut:
                pressed += n                             # shut out: this share stays home, and is counted
                continue
            after[i] -= n
            after[j] += n
            moved += n
    return after, left, moved, pressed


def _hold(state: dict, people: list, room: list, numbers: dict, held: dict, barred: set) -> tuple:
    """Who holds each hex after the move, read from who lives there: (holder, rival, lead, offered, events). Held land
    never changes holder here: where a rival has clearly led for `stand` steps the step offers a front, once (it is
    marked offered until the lead breaks), and the DM rules by a pin. Land nobody holds passes to its first
    clear settlers, since nobody loses it; land a never pin has just taken from its holder is nobody's from this
    step, and a rival must stand again on it."""
    realms, margin, stand = state["realms"], numbers["margin"], numbers["stand"]
    holder, rival, lead, offered = list(state["holder"]), [-1] * len(room), [0] * len(room), [0] * len(room)
    claims, settled = {}, {}                             # (leader, holder) and leader: their hexes, lowest first
    for h, feeds in enumerate(room):
        if not feeds or h in held:
            holder[h] = held[h] if feeds else -1         # a holder pin rules; ground with no room is never held
            continue
        unseated = (holder[h], h) in barred
        if unseated:
            holder[h] = -1                               # a never pin unseats the holder and touches nobody
        there = [row[h] for row in people]
        most, own = max(there, default=0), holder[h]
        if most <= 0 or there.count(most) > 1:
            continue                                     # nobody there, or a tie for most: nobody leads
        leader = there.index(most)
        if leader == own or (leader, h) in barred or (own >= 0 and most * 1000 < there[own] * (1000 + margin)):
            continue                                     # no rival: the lead is broken and must stand again
        same = state["rival"][h] == leader and not unseated      # the count starts again on land just unseated
        rival[h], lead[h] = leader, state["lead"][h] + 1 if same else 1
        if own < 0 and lead[h] >= stand and not unseated:
            holder[h], rival[h], lead[h] = leader, -1, 0
            settled.setdefault(leader, []).append(h)
        elif own >= 0 and (lead[h] >= stand or same):
            offered[h] = state["offered"][h] if same else 0          # stored, so a changed `stand` loses no offer
            if lead[h] >= stand and not offered[h]:
                offered[h] = 1                           # the lead counts on, and is not offered twice
                claims.setdefault((leader, own), []).append(h)
    n = state["step"] + 1
    events = [{"kind": "front", "subject": realms[a], "other": realms[b], "place": place, "step": n,
               "causes": ["outnumbered" if any(people[b][h] for h in place) else "holder_absent"],
               "text": FRONT.format(a=realms[a], b=realms[b])} for (a, b), place in sorted(claims.items())]
    events += [{"kind": "settled", "subject": realms[a], "other": "", "place": place, "step": n,
                "causes": ["first_settlers"], "text": SETTLED.format(a=realms[a])}
               for a, place in sorted(settled.items())]
    return holder, rival, lead, offered, events


def _sound(state: dict, ground: dict, numbers: dict) -> None:
    """Refuse, in one plain sentence, a state, a ground or numbers that `new`, `ground` and `numbers` would not have
    made. The step is what a caller holding a stored state calls, so it does not take the state on trust."""
    try:
        if state["format"] != FORMAT:
            raise ValueError(f"the state is of format {state['format']!r}; this step reads format {FORMAT} only")
        if not _whole(state["step"]) or state["step"] < 0:
            raise ValueError(f"the state's step must be a whole number of 0 or more, not {state['step']!r}")
        count, realms = len(ground["room"]), len(state["realms"])
        if not len(ground["near"]) == len(ground["ease"]) == count:
            raise ValueError(f"near and ease of the ground must have one entry for each of the {count} hexes")
        rows = [(key, row, 0, MOST) for key in ("people", "carry") for row in state[key]]
        rows += [(key, state[key], low, high) for key, low, high in (
            ("holder", -1, realms - 1), ("rival", -1, realms - 1), ("lead", 0, MOST), ("offered", 0, 1))]
        if not len(state["people"]) == len(state["carry"]) == realms <= REALMS:
            raise ValueError(f"people and carry must each have one list for each of the {realms} realms, and a map "
                             "may have at most 1,000 realms")
        for key, row, low, high in rows:
            if len(row) != count or not all(_whole(n) and n >= low for n in row):
                raise ValueError(f"every list of {key} must hold one whole number of {low} or more for each of the "
                                 f"{count} hexes")
            if key != "carry" and (sum(row) if key == "people" else max(row)) > high:    # a carry is not a count
                raise ValueError(f"a number of {key} is too large: the most is {high:,}")
        for key, (low, high) in LIMITS.items():
            if not _whole(numbers[key]) or not low <= numbers[key] <= high:
                raise ValueError(f"{key} must be a whole number from {low} to {high}")
    except (KeyError, TypeError) as e:
        what = e.args[0] if isinstance(e, KeyError) else "something the step reads"
        raise ValueError("the state, the ground or the numbers given are not whole: "
                         f"{what} is missing or is not a list") from None


def step(state: dict, ground: dict, numbers: dict, pins=()) -> tuple[dict, dict]:
    """One step of the living map: (the new state, a report). Each realm's people move toward less crowded ground,
    all at once from the figures as the step began; what leaves one hex arrives in another, so nobody is made or
    lost by moving. The one thing that changes a count is a set pin, the DM's hand, applied before anything
    moves, and each count it changes is a row of the report's ledger: for every realm, people after are people
    before, plus added, less removed. Then who holds each hex is worked on the moved figures, and what that offers
    or reports is the report's events. Nothing given is changed and nothing is written anywhere."""
    _sound(state, ground, numbers)
    realms, room = state["realms"], ground["room"]
    keep, shut, sets, held, barred = _pins(pins, realms, room)
    people, nought = [list(row) for row in state["people"]], [0] * len(realms)
    ledger, added, removed, last = [], list(nought), list(nought), {}
    for place, r, h, count in sets:
        was = people[r][h]
        if was != count:                                 # a set that changes nothing writes no row
            people[r][h] = count
            ledger.append({"pin": place, "realm": realms[r], "hex": h, "was": was, "now": count})
            added[r] += max(count - was, 0)
            removed[r] += max(was - count, 0)
            last[r] = place
    for r, row in enumerate(people):
        if added[r] and sum(row) > MOST:
            raise ValueError(f"pin {last[r]}: {realms[r]} would have more than 1,000,000,000 people in all, the most "
                             "a realm may have")
        for h, n in enumerate(row):                      # the ground is given anew each step, and may have closed
            if n and not room[h]:
                raise ValueError(f"{realms[r]} has people on hex {h}, which is now water or closed ground, and nobody "
                                 "could ever leave it: a set pin with count 0 there takes them off first")
    everyone = [sum(row[h] for row in people) for h in range(len(room))]
    same = (None, None) if numbers["press"] else (_score([], everyone, ground, numbers), [None] * len(room))
    if len(people) != len(state["carry"]):               # zip(strict=) came with Python 3.10
        raise ValueError("the state has not one carry for each realm")
    done = [_move(r, own, carry, everyone, ground, numbers, keep, shut, *same)
            for r, (own, carry) in enumerate(zip(people, state["carry"]))]
    moved, total, after = [m for _, _, m, _ in done], sum(everyone), [row for row, _, _, _ in done]
    holder, rival, lead, offered, events = _hold(state, after, room, numbers, held, barred)
    report = {"step": state["step"] + 1, "moved": moved, "pressed": [p for _, _, _, p in done], "ledger": ledger,
              "added": added, "removed": removed, "moving": sum(moved) * 1000000 // total if total else 0,
              "events": events}
    return {"format": state["format"], "step": state["step"] + 1, "realms": list(realms),
            "people": after, "carry": [left for _, left, _, _ in done], "holder": holder, "rival": rival,
            "lead": lead, "offered": offered}, report


def show(state: dict, ground: dict) -> str:
    """A text picture, one character a hex: ~ no room; . nobody lives there and nobody holds it; + people but no
    holder; * held, and a rival leads; otherwise the holder's letter, a capital where the hex holds all it feeds.
    The letters run a to z; a realm past the twenty-sixth is shown as ?."""
    glyphs = []
    for h, feeds in enumerate(ground["room"]):
        there, own = sum(row[h] for row in state["people"]), state["holder"][h]
        letter = "abcdefghijklmnopqrstuvwxyz"[own] if 0 <= own < 26 else "?"
        glyphs.append("~" if not feeds else ("+" if there else ".") if own < 0 else "*" if state["lead"][h] > 0
                      else letter.upper() if there >= feeds else letter)
    return hexes.picture(ground["wide"], ground["tall"], glyphs)


def made_up(wide: int = 24, tall: int = 12) -> tuple[dict, dict]:
    """A small land with no chance in it, and three realms on it: sea down the last two columns, closed ground down
    the middle column but for one pass, a rich valley along the middle row, and uneven ground elsewhere."""
    if not (_whole(wide) and _whole(tall)) or wide < 14 or tall < 8:
        raise ValueError("the made-up land must be at least 14 hexes wide and 8 tall")
    mid, wall, room, ease = tall // 2, wide // 2, [], []
    for r in range(tall):
        for c in range(wide):
            dead = c >= wide - 2 or (c == wall and r != mid)
            room.append(0 if dead else 2000 if c == wall else 9000 if r == mid else 3000 + 500 * ((2 * c + 3 * r) % 5))
            ease.append(300 if c == wall else 1000 if r == mid else 600)
    land, people = ground(wide, tall, room, ease), []
    for r, c in ((2, 3), (mid, wide - 6), (tall - 3, 3)):
        seat = r * wide + c                              # a seat on a narrow sheet can touch the wall: nobody goes there
        beside = (seat, *land["near"][seat])
        people.append([20000 if feeds and h in beside else 0 for h, feeds in enumerate(room)])
    return land, new(land, ["Amber", "Birch", "Cedar"], people)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m worldengine.living", description=__doc__, exit_on_error=False,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    for flag, start, what in (("steps", 300, "how many steps to run"), ("every", 100, "draw the picture every so many"),
                              ("wide", 24, "hexes across, 14 or more"), ("tall", 12, "hexes down, 8 or more")):
        ap.add_argument("--" + flag, type=int, default=start, help=f"{what} ({start})")
    for key, (low, high) in LIMITS.items():
        ap.add_argument("--" + key, type=int, help=f"in place of {key} in {FILE}, {low} to {high}")
    over = {}
    try:
        a = ap.parse_args(argv)
        if a.steps < 0 or a.every < 1:
            raise ValueError("--steps must be 0 or more and --every 1 or more")
        over = {key: getattr(a, key) for key in LIMITS if getattr(a, key) is not None}
        rules = numbers(over=over)
        land, state = made_up(a.wide, a.tall)
    except argparse.ArgumentError as e:                  # a flag given a decimal or a word, or no number at all
        print(f"{e.argument_name} must be given one whole number" if e.argument_name
              else str(e).replace("unrecognized arguments:", "the command has no such flag:"), file=sys.stderr)
        return 1
    except ValueError as e:                              # one plain sentence, never a traceback
        said = str(e)                                    # a number refused as a flag is not blamed on the file alone
        print(said.replace(Path(FILE).name + ":", f"the numbers asked for (the flags laid over {FILE}):", 1)
              if over else said, file=sys.stderr)
        return 1
    print("The living map on a made-up land. Free: no model is called and nothing is saved. The switch world_living "
          f"is {'on' if on() else 'off'}.")
    began, moving = sum(map(sum, state["people"])), 0
    for n in range(a.steps + 1):
        if n:
            state, report = step(state, land, rules)
            moving = report["moving"]
            for e in report["events"]:
                if e["kind"] == "front":                 # settled land is not printed: there is too much of it
                    print(f"  step {n}: {e['text']}")
        if n % a.every == 0 or n == a.steps:
            print(f"\nStep {n}\n{show(state, land)}")
            for r, name in enumerate(state["realms"]):
                held = state["holder"].count(r)
                print(f"  {name}: {sum(state['people'][r]):,} people; holds {held} hex{'es' * (held != 1)}")
    ended = sum(map(sum, state["people"]))
    print(f"\nPeople at the start {began:,}, at the end {ended:,}: "
          + ("nobody was made or lost." if ended == began else "THE COUNT CHANGED."))
    print("No step was run." if not a.steps else
          f"{'Settled' if moving <= rules['calm'] else 'Not settled'}: {moving:,} in a million moved in the last step.")
    print("Fingerprint " + mark(state, rules))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
