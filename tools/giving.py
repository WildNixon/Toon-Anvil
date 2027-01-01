"""Effects one creature lays on another: what the server decides about them.

An effect is an entry in the hero's `effects`, or for somebody who has no
sheet in the fight's own `effects` {row id: [entry]}. It is built here from
app/data/effects.json. A page sends a name out of that list, never a rule.

    id, key, name, says, from {name, hero | row | dm}, at, level?, harm?, one?
    rules    what it does, in the effect types derive() knows
    time     as the rules say it: {rounds}, {minutes}, {turn, of}, {rest}, {}
    ends     in a fight: {fight, round, of, when, place}, a moment in the order
    left     rounds left over from a fight that is done
    hold     {by, id, spell}: it lasts while that one keeps that concentration
    over     {why, ...}: it does not count now, and may come back
    said     the DM chose its time
    longer   the time that had run out when its caster said it was extended
    unmet    a foe laid it before the DM rolled initiative: no player is told who
    calmed   {stance: how it stood}: what the turn of nothing after it ended

A rule with `next` counts for one roll: the page uses the effect up before the
dice fall. `wait` in a time is the minutes it has where no turn ends it, and
the bearer's page takes it off then (Help).

A hero who concentrates on a spell of the list has a `concentrationClock`
{id, name, key, level, time, ends, ...}: when that casting is over, for
everybody who has it or gets it later.

A casting that is paid for and not given yet is in the hero's `toGive`
{act, name, held, was, since, ...}: core/owed.js. `held` is the hold it began
and `was` the one before. That one only waits to end, and still counts, until
somebody has the new spell, or nobody gets it, or the turn `since` has passed:
then it is `late`, and waits again when the turn is taken back. With another
fight, a rest or a new day it is gone for good.

Whether an effect is over is never counted down. It is asked, each time the
fight or a giver's concentration changes: is that moment past, is it still
held? So a turn taken back gives back what ended in it, with nothing to undo.

app/core/given.js is the same for play without this server, and
tests/test_v37_given.py gives both the same cases.
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys
from pathlib import Path

import table
from together import Refused

MOST = 60                       # on one creature: more is a mistake or a prank
IDLE = ("Incapacitated", "Paralyzed", "Petrified", "Stunned", "Unconscious")
# Stances that are over once somebody can take no action: dropStances() in engine.js.
NEEDS_YOU_AWAKE = {"rage": "calm", "superior-defense": "off", "draconic-flight": "off"}
ROUND_MINUTES = 0.1
FOREVER = float("inf")


# --------------------------------------------------------------------------
# records as they are found
# --------------------------------------------------------------------------

def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def _count(n) -> bool:
    """A number that can be reckoned with."""
    return isinstance(n, (int, float)) and not isinstance(n, bool) and abs(n) < 1e9


def _line(x) -> bool:
    return isinstance(x, str)


_FITS = {
    **dict.fromkeys(("key", "name", "says", "at", "after", "group"), _line),
    **dict.fromkeys(("level", "amount", "left"), lambda n: _count(n) and n == int(n)),
    "day": _count,                # with the hour as a part of it: world_day()
    "from": lambda x: isinstance(x, dict) and all(k not in x or _line(x[k]) for k in ("name", "hero", "row")),
    "time": lambda t: isinstance(t, dict) and all(k not in t or _count(t[k]) for k in ("rounds", "minutes", "more"))
    and all(k not in t or _line(t[k]) for k in ("turn", "of", "rest")),
    **dict.fromkeys(("longer", "calmed"), lambda x: isinstance(x, dict)),
    "ends": lambda x: isinstance(x, dict) and _line(x.get("fight")) and _count(x.get("round")),
    "hold": lambda x: isinstance(x, dict) and _line(x.get("by")) and _line(x.get("id")),
    "over": lambda x: isinstance(x, dict) and _line(x.get("why")) and ("day" not in x or _count(x["day"])),
    "rules": lambda x: isinstance(x, list) and all(isinstance(r, dict) and _line(r.get("type")) for r in x),
}


def sound(effects) -> list:
    """The entries that can be read, and of one that is odd what can be. A hero
    may come from anywhere: a file, a restored copy, a request made by hand.
    One of them must not stop the clock for the whole table."""
    out = []
    for e in effects if isinstance(effects, list) else []:
        if not isinstance(e, dict) or not _line(e.get("id")):
            continue
        odd = [k for k, fits in _FITS.items() if k in e and not fits(e[k])]
        out.append({k: v for k, v in e.items() if k not in odd} if odd else e)
    return out


# --------------------------------------------------------------------------
# the fight's clock
# --------------------------------------------------------------------------

def running(fight) -> bool:
    return bool(isinstance(fight, dict) and fight.get("started") and fight.get("fightId")
                and isinstance(fight.get("combatants"), list) and fight["combatants"])


def _whole(n, least=0) -> int:
    return max(least, int(n)) if isinstance(n, (int, float)) and not isinstance(n, bool) \
        and n == n and abs(n) < 1e6 else least


def _now(fight) -> tuple:
    return _whole(fight.get("round"), 1), _whole(fight.get("turn"))


def _row_at(fight, who) -> int | None:
    """Where in the order: a row's id, or "hero:" and the hero's."""
    for i, c in enumerate(fight["combatants"]):
        if isinstance(c, dict) and who and (c.get("id") == who
                                            or c.get("characterId") and f"hero:{c['characterId']}" == who):
            return i
    return None


def _place(fight, ends) -> int:
    at = _row_at(fight, ends.get("of"))
    # Whoever it was timed by has left. Their place in the order stays.
    return at if at is not None else min(_whole(ends.get("place")), len(fight["combatants"]))


def past(fight, ends) -> bool:
    here = _now(fight)
    then = (ends["round"], _place(fight, ends))
    return here > then if ends.get("when") == "end" else here >= then


def rounds_left(fight, ends) -> int:
    r, t = _now(fight)
    i = _place(fight, ends)
    return max(0, ends["round"] - r + (1 if t < i or (t == i and ends.get("when") == "end") else 0))


def anchor(effect, fight, bearer) -> dict | None:
    """The moment in this fight at which it ends, or None: it is not timed so."""
    time = effect.get("time") or {}
    r, t = _now(fight)
    t = min(t, len(fight["combatants"]) - 1)

    def ends(at, when, more):
        return {"fight": fight["fightId"], "round": r + more, "when": when, "place": at,
                "of": fight["combatants"][at].get("id")}

    n = effect.get("left") or time.get("rounds")
    if n:
        # "1 minute" from now is this same moment, ten rounds on.
        return ends(t, "start", _whole(n, 1))
    if time.get("turn") in ("start", "end"):
        who = bearer if time.get("of") == "bearer" else giver_of(effect)
        at = t if time.get("of") == "this" else _row_at(fight, who)
        if at is None:
            at = t
        if time.get("of") == "this":
            return ends(at, time["turn"], 0)
        # The next one. Whose turn it is now waits a whole round for theirs.
        return ends(at, time["turn"], (0 if t < at else 1) + _whole(time.get("more")))
    return None


def giver_of(effect) -> str | None:
    by = effect.get("from") or {}
    return f"hero:{by['hero']}" if by.get("hero") else by.get("row")


# --------------------------------------------------------------------------
# who laid it, before the players know them
# --------------------------------------------------------------------------

NOBODY = {"name": "the DM", "dm": True}


def row_name(c) -> str:
    return str(c.get("name") or "somebody")[:60]


def _early(e) -> bool:
    return isinstance(e, dict) and bool(e.get("unmet"))


def _veil(e) -> dict:
    return {**{k: v for k, v in e.items() if k not in ("unmet", "hold")}, "from": NOBODY} if _early(e) else e


def veiled(hero):
    """A hero as a player is sent them. What a foe laid before the DM rolled
    initiative carries `unmet`: it is from the DM, until meet() takes the mark off.
    The record keeps who it was, for the clock and for the DM."""
    effects = hero.get("effects") if isinstance(hero, dict) else None
    if not isinstance(effects, list) or not any(map(_early, effects)):
        return hero
    return {**hero, "effects": [_veil(e) for e in effects]}


def unveiled(hero, stored) -> dict:
    """The hero a player saves, who was sent veiled(stored), with what is stored."""
    kept = [e for e in _effects_of(stored) if _early(e)]
    if not kept or not isinstance(hero.get("effects"), list):
        return hero
    return {**hero, "effects": [next((k for k in kept if _veil(k) == e), e) for e in hero["effects"]]}


def _effects_of(hero) -> list:
    effects = None if hero is UNREAD else _dict(hero).get("effects")
    return effects if isinstance(effects, list) else []


def meet(heroes, fight) -> dict:
    """{id: hero} of those on whom a giver is known now: the fight runs, and they
    are in it. By the name too, for the number of a row that was taken out is
    given again. Whoever is not in it was never met, and stays unnamed."""
    here = {c["id"]: row_name(c) for c in _rows(fight) if _line(c.get("id"))} if running(fight) else {}

    def met(e):
        by = _dict(e.get("from")) if _early(e) else {}
        return _line(by.get("row")) and by["row"] in here and here[by["row"]] == by.get("name")
    return {hid: {**hero, "effects": [{k: v for k, v in e.items() if k != "unmet"} if met(e) else e for e in _effects_of(hero)]}
            for hid, hero in heroes.items() if here and any(map(met, _effects_of(hero)))}


# --------------------------------------------------------------------------
# what counts
# --------------------------------------------------------------------------

def counting(effects) -> list:
    """Those that count now: the same one twice does not add up, and neither do
    two that give the same thing (`group`: Half Cover). The stronger counts,
    and of two alike the later."""
    best: dict = {}
    for e in sound(effects):
        if not e.get("over"):
            what = e.get("group") or e.get("key")
            had = best.get(what)
            if had is None or _power(e) >= _power(had):
                best[what] = e
    return list(best.values())


def _power(e) -> tuple:
    return _whole(e.get("level")), _whole(e.get("amount"))


def rules_now(effects) -> list:
    """What they do together. Under Freedom of Movement no other magic slows,
    paralyzes or restrains."""
    now = counting(effects)
    free = any(e.get("free") for e in now)
    return [r for e in now for r in e.get("rules") or [] if not (free and e.get("magic") and _binds(r))]


def _binds(r) -> bool:
    n = r.get("value")
    return r["type"] == "condition" and r.get("condition") in ("Paralyzed", "Restrained") \
        or r["type"] == "speed_times" and _count(n) and n < 1 \
        or r["type"] == "speed_bonus" and _count(n) and n < 0


def conditions_now(effects) -> list:
    """The conditions they bring, without those that one of them keeps off."""
    rules = rules_now(effects)
    off = {str(c).lower() for r in rules if r["type"] == "condition_immunity" and isinstance(r.get("conditions"), list)
           for c in r["conditions"]}
    return list(dict.fromkeys(r["condition"] for r in rules if r["type"] == "condition"
                              and _line(r.get("condition")) and r["condition"].lower() not in off))


def hp_given(effects) -> int:
    return sum(_whole(r.get("value")) for e in counting(effects) for r in e.get("rules") or []
               if r.get("type") == "hp_max")


def hp_less(effects) -> int:
    """How much lower the maximum is. A bite takes nothing away but this, so it heals nobody when it ends."""
    return sum(max(0, _whole(r.get("value"))) for e in counting(effects) for r in e.get("rules") or []
               if r.get("type") == "hp_less")


def up_again(saves) -> dict:
    """The death saves of who has hit points again: upAgain() in app/core/engine.js.
    A table can keep the failures until a rest, and then `keep` stands beside them."""
    saves = _dict(saves)
    if saves.get("keep") in ("short", "long") and 0 < _whole(saves.get("failures")) < 3:
        return {"successes": 0, "failures": _whole(saves["failures"]), "keep": saves["keep"]}
    return {"successes": 0, "failures": 0}


def keep_hp(hero, before, ended, back) -> None:
    """The maximum moved with the effects, `before` being those of a moment ago, and hit
    points with it. Nobody is healed by one that ends and comes back, and nobody dies of it.
    The maximum stays at 1 or more. `hp.under` is how much of a bite was not taken for that,
    so that no more comes back than went."""
    more = hp_given(hero.get("effects")) - hp_given(before)
    less = hp_less(hero.get("effects")) - hp_less(before)
    if not (more or less) or not isinstance(hero.get("hp"), dict):
        return
    hp = hero["hp"] = dict(hero["hp"])
    now = _whole(hp.get("current"))
    under = hp.pop("under", 0)
    under = max(0, _whole(under)) if hp.get("max") == 1 else 0
    if _count(hp.get("max")):
        top = hp["max"] - under + more - less
        hp["max"] = max(1, top)
        if top < 1 and hp_less(hero.get("effects")):
            hp["under"] = 1 - top
    if more > 0:
        hp["current"] = now + (sum(_whole(_dict(e.get("over")).get("lost")) for e in back) if back else more)
        if now <= 0 < hp["current"]:
            hero["deathSaves"] = up_again(hero.get("deathSaves"))
    if (less > 0 or under) and _count(hp.get("max")):
        hp["current"] = min(_whole(hp.get("current")), hp["max"])
    if more < 0:
        top = hp["max"] if _count(hp.get("max")) else now
        hp["current"] = min(now, top)
        for e in ended:
            if any(r.get("type") == "hp_max" for r in e.get("rules") or []):
                e["over"]["lost"] = now - hp["current"]
                break


# --------------------------------------------------------------------------
# is it over?
# --------------------------------------------------------------------------

def _head(rec):
    """The casting they hold, or the one they may yet say they still have."""
    if rec.get("concentration"):
        return rec.get("concentrationId") or rec["concentration"]
    last = _dict(rec.get("concentrationLast"))
    return last.get("held") or last.get("on")


def _before(one) -> dict:
    """What they held before a casting that is owed."""
    return _dict(one.get("was") or one.get("late"))


def behind(hero) -> list:
    """The holds before the one of now, as [(id, does it still count)]: a casting
    in their place is not given yet. One that does not count may come back."""
    owed = {x["held"]: x for x in _owed(hero) if _line(x.get("held")) and _before(x)}
    out, at, counts = [], _head(hero), bool(hero.get("concentration"))
    while _line(at) and at in owed:
        one = owed.pop(at)
        at, counts = _head(_before(one)), counts and bool(_dict(one.get("was")).get("concentration"))
        if _line(at):
            out.append((at, counts))
    return out


def waiting(hero) -> list:
    """Those of them that only wait to end."""
    return [ident for ident, counts in behind(hero) if counts]


def _owed(hero) -> list:
    owed = hero.get("toGive")
    return [x for x in owed if isinstance(x, dict)] if isinstance(owed, list) else []


def _now_over(hero, one) -> list:
    """The line for the spell that a casting ends, once that is certain."""
    spell = _dict(one.get("was")).get("concentration")
    return [{"type": "concentration_broken", "characterId": hero.get("id"),
             "payload": {"spell": spell, "why": "cast", "to": one.get("name")}}] if spell else []


def owes(hero, act) -> dict | None:
    """The casting of that act that is paid for and not given yet."""
    return next((x for x in _owed(hero) if x.get("act") == act), None)


def handed_over(hero, act) -> tuple:
    """Somebody has it, so it is not owed any more, and what it replaced is over. (hero, lines)"""
    one = owes(hero, act)
    if not one:
        return hero, []
    return {**hero, "toGive": [x for x in _owed(hero) if x is not one] or None}, _now_over(hero, one)


def _waited(hero, fight, day, timed, heroes) -> tuple:
    """What waited longer than the turn it was cast in is `late`, and back in
    that turn it waits again. For good it ends with the fight, a new day, or
    when the casting in its place is itself over. (hero, lines)"""
    there, out, lines = [ident for ident, _ in behind(hero)], [], []
    for x in _owed(hero):
        was, since = _before(x), x.get("since") if _FITS["ends"](x.get("since")) else None
        if was.get("concentration"):
            here = timed and running(fight) and (since["fight"] == fight["fightId"] if since
                                                 else _timed_by(hero, _head(was), fight, heroes) is not None)
            if _head(was) not in there or day is not None or timed and since and not here:
                now = None
            elif here:
                r, t = _now(fight)
                since = since or {"fight": fight["fightId"], "round": r,
                                  "of": fight["combatants"][min(t, len(fight["combatants"]) - 1)].get("id")}
                now = "late" if past(fight, {**since, "when": "end"}) else "was"
            else:
                now = "was" if x.get("was") else "late"
            if now != "was":
                lines += _now_over(hero, x)
            x = {k: v for k, v in x.items() if k not in ("was", "late", "since")}
            if now:
                x.update({now: was, **({"since": since} if since else {})})
        out.append(x)
    return ({**hero, "toGive": out} if isinstance(hero.get("toGive"), list) else hero), lines


UNREAD = object()                # a hero whose file is there and cannot be read


def _holds(hold, heroes, fight) -> bool | None:
    """Does the giver still keep it? None: they may yet say "I still have it"."""
    by = hold["by"]
    if by.startswith("hero:"):
        who = heroes(by[5:])
        if who is UNREAD:
            return True               # nobody knows, so nothing ends
        who = _dict(who)
    else:
        who = next(({**c, "concentration": c.get("concentrating")} for c in _rows(fight) if c.get("id") == by), {})
    spell = who.get("concentration")
    chain = dict(behind(who))
    if chain.get(hold["id"]):
        return True
    if hold["id"] in chain:
        return None
    if spell:
        # A page from before 3.7 casts the next spell and leaves the id of the last.
        return _head(who) == hold["id"] and hold.get("spell") in (None, spell)
    return None if _head(who) == hold["id"] else False


def _rows(fight) -> list:
    rows = _dict(fight).get("combatants")
    return [c for c in rows if isinstance(c, dict)] if isinstance(rows, list) else []


def _span_of(e) -> dict:
    return {k: e[k] for k in _LENGTH if k in e}


def _extended(e, heroes) -> dict:
    """The new time of one that was over, when its caster said that the spell
    was extended: `longer` is the time that had run out. Only for one that had it
    as long as the spell, and once: laid later or extended already, it says `longer` too."""
    hold = _dict(e.get("hold"))
    clock = _clock_of(_dict(heroes(hold["by"][5:]))) if str(hold.get("by")).startswith("hero:") else {}
    longer = clock.get("longer")
    if not longer or clock.get("id") != hold.get("id") or "time" not in clock or longer == e.get("longer") \
            or e["over"]["why"] != "concentration" and _later(sound([{**longer, "id": "x"}])[0], e):
        return {}
    # The day is the bearer's own, and it goes on from the one it ended on.
    day = e["over"].get("day", e.get("day"))
    return {**{k: clock[k] for k in ("time", "ends", "left") if k in clock}, "longer": longer,
            **({"day": day} if day is not None else {})}


MORNING = 480


def world_day(campaign):
    """How far a campaign has come, in days: its day, and the part of one that
    has gone by since its morning. A campaign that never counted hours stands at
    morning, so it is the day alone. None when it has no day. The twin of
    worldDay() in app/core/worldtime.js."""
    day, minute = _dict(campaign).get("day"), _dict(campaign).get("time")
    if not isinstance(day, int) or isinstance(day, bool):
        return None
    known = isinstance(minute, int) and not isinstance(minute, bool) and 0 <= minute < 1440
    return day + (minute - MORNING) / 1440 if known and minute != MORNING else day


def settle(effects, bearer, fight, heroes, was=None, day=None, timed=True) -> tuple:
    """(effects as they are now, ended, came back). `was` is the fight before
    this change, for what was timed in one that is done. `timed` is False when
    nobody here knows the fight: it is on one screen, with no table open.
    Copies are returned."""
    out, ended, back = [], [], []
    for one in sound(effects):
        e = copy.deepcopy(one)
        had = e.get("over")
        more = _extended(e, heroes) if had else {}
        if more:
            e = {**{k: v for k, v in e.items() if k not in _LENGTH}, **more}
        ends = e.get("ends")
        if timed and ends and not (running(fight) and fight["fightId"] == ends.get("fight")):
            # The fight it was timed in is done.
            if had and had.get("why") == "time":
                continue
            e.pop("ends")
            if (e.get("time") or {}).get("turn"):
                if not had:
                    e["over"] = {"why": "time"}
                    ended.append(e)
                continue
            if running(was) and was["fightId"] == ends.get("fight"):
                e["left"] = max(1, rounds_left(was, ends))
            ends = None
        if timed and not ends and running(fight) and _row_at(fight, bearer) is not None:
            ends = anchor(e, fight, bearer)
            if ends:
                e["ends"] = ends
                e.pop("left", None)
        why = "time" if ends and (past(fight, ends) if timed else (had or {}).get("why") == "time") else None
        if e.get("hold"):
            held = _holds(e["hold"], heroes, fight)
            if held is False and had and had.get("why") == "concentration":
                continue                       # nobody can take that back now
            if not held:
                why = why or "concentration"
        if not why and day is not None and e.get("day") is not None:
            gone = round((day - e["day"]) * 1440)
            if gone > 0 and gone >= _minutes(e):
                if had and had.get("why") == "day" and day > had.get("day", day):
                    continue
                why = "day"
        elif not why and had and had.get("why") == "day":
            why = "day"
        if why:
            if not had:
                e["over"] = {"why": why, **({"day": day} if why == "day" else {})}
                ended.append(e)
        elif had:
            back.append({**e, "over": had})
            e.pop("over")
        out.append(e)
    return out, ended, back


def _minutes(e) -> float:
    time = e.get("time") or {}
    if time.get("minutes"):
        return time["minutes"]
    if time.get("rounds") or time.get("turn"):
        return 1
    return FOREVER


def settle_hero(hero, fight, heroes, was=None, day=None, timed=True, playing=None, stop=True) -> tuple:
    """(hero as they are now or None when nothing moved, lines for the Story).
    `playing`: the fight on the one screen that plays with no table, as it last
    said, for when this is not the clock. Without `stop` nobody lets go yet by
    what is on them: it may be about to go, when the giver is settled."""
    if not any(hero.get(k) for k in ("effects", "concentration", "concentrationClock", "toGive")):
        return None, []
    ident = hero.get("id")
    bearer = f"hero:{ident}"
    now, told = _spell_time(dict(hero), fight, was, day, timed, heroes)
    now, over = _waited(now, fight, day, timed, heroes)
    told += over
    if isinstance(hero.get("effects"), list) and hero["effects"]:
        effects, ended, back = settle(hero["effects"], bearer, fight, lambda i: now if i == ident else heroes(i), was, day, timed)
        now["effects"] = _aftermath(effects, ended, back, playing if playing and not timed else fight, bearer)
        keep_hp(now, hero["effects"], ended, back)
        told = [line("effect_ended", hero, e, why=e["over"]["why"]) for e in ended] \
            + [line("effect_back", hero, e) for e in back] + told
    now, lost = stopped(now) if stop else (now, [])
    if now == hero:
        return None, []
    return now, told + lost


def _nothing_back(hero) -> dict:
    """At 0 hit points it would have ended all the same, so no turn taken back brings it."""
    if any(e.get("calmed") for e in sound(hero.get("effects"))):
        hero = {**hero, "effects": [{k: v for k, v in e.items() if k != "calmed"} for e in sound(hero["effects"])]}
    last = _dict(hero.get("concentrationLast"))
    if _line(last.get("by")) and last["by"].endswith("-after"):
        hero = {**hero, "concentrationLast": {k: v for k, v in last.items() if k != "by"}}
    return hero


def _given_back(hero) -> dict:
    """A turn of nothing had broken their concentration and their Rage, and it never came: Haste is on them again."""
    if _dict(hero.get("hp")).get("current") == 0:
        return _nothing_back(hero)
    on = {e["id"]: e for e in sound(hero.get("effects"))}
    for eid, e in on.items():
        if e.get("calmed") and not e.get("over") and f"{eid}-after" not in on:
            toggles = _dict(hero.get("toggles"))
            hero = {**hero, "toggles": {**toggles, **{k: v for k, v in e["calmed"].items() if toggles.get(k) == NEEDS_YOU_AWAKE.get(k)}},
                    "effects": [{k: v for k, v in x.items() if k != "calmed"} if x["id"] == eid else x for x in sound(hero["effects"])]}
    last = _dict(hero.get("concentrationLast"))
    by, spell, due = last.get("by"), last.get("on"), last.get("due")
    if hero.get("concentration") or not spell or not _line(by) or not by.endswith("-after") or _clock_of(hero).get("over"):
        return hero
    if by in on or on.get(by[:-6], {"over": 1}).get("over"):
        return hero
    return {**hero, "concentration": spell, "concentrationId": last.get("held"), "concentrationLast": None,
            "concentrationSaves": {"on": spell, "due": due} if due and isinstance(due, list) else None}


def stopped(hero) -> tuple:
    """Who can take no action by what is on them keeps no concentration and no
    Rage, whoever brought it: conditionEnds() in engine.js. (hero, lines)"""
    hero, lines = _given_back(hero), []
    for down in conditions_now(hero.get("effects")):
        if down not in IDLE:
            continue
        by = next(e["id"] for e in counting(hero["effects"]) for r in e.get("rules") or [] if r.get("condition") == down)
        toggles = _dict(hero.get("toggles"))
        still_mad = down != "Unconscious" and any(
            str(c.get("class")).lower() == "barbarian" and _whole(c.get("level")) >= 15 for c in _classes(hero))
        over = {k: v for k, v in NEEDS_YOU_AWAKE.items()
                if toggles.get(k) and toggles[k] != v and not (k == "rage" and still_mad)}
        if over:
            # What a turn of nothing ended is written on Haste: it comes back with it.
            hero = {**hero, "toggles": {**toggles, **over}, "effects": [
                {**e, "calmed": {k: toggles[k] for k in over}} if by == f"{e['id']}-after" else e for e in sound(hero["effects"])]}
        spell = hero.get("concentration")
        if spell:
            hero = _let_go(hero, "condition", condition=down, by=by)
            lines.append({"type": "concentration_broken", "characterId": hero.get("id"),
                          "payload": {"spell": spell, "why": "condition", "condition": down}})
    return hero, lines


def _classes(hero) -> list:
    all_ = hero.get("classes")
    return [c for c in all_ if isinstance(c, dict)] if isinstance(all_, list) else []


def _let_go(who, why, **more) -> dict:
    """endConcentration() in engine.js."""
    spell, held, owed = who.get("concentration"), who.get("concentrationId"), _dict(who.get("concentrationSaves"))
    due = owed.get("due") if owed.get("on") == spell else None
    return {**who, "concentration": None, "concentrationId": None, "concentrationSaves": None,
            "concentrationLast": {"id": f"{held or spell}-{why}", "on": spell, "why": why,
                                  "due": due if isinstance(due, list) else [], **({"held": held} if held else {}), **more}}


def _timed_by(hero, ident, fight, heroes):
    """The row by which this fight is the clock of what they hold: their own, or
    of somebody in it who has it from them. None: it is the fight of others."""
    me = f"hero:{hero.get('id')}"
    for c in _rows(fight) if running(fight) else []:
        hid, rid = c.get("characterId"), c.get("id")
        on = _dict(heroes(hid) if _line(hid) else None).get("effects") or _dict(fight.get("effects")).get(rid if _line(rid) else None)
        if f"hero:{hid}" == me or any(_dict(e.get("hold")).get("by") == me and e["hold"]["id"] == ident for e in sound(on)):
            return rid
    return None


def _clock_of(hero) -> dict:
    return (sound([hero.get("concentrationClock")]) or [{}])[0]


def _spell_time(hero, fight, was, day, timed, heroes) -> tuple:
    """A spell of a minute is over after a minute, also for its caster: then
    there is nothing left to give. The clock that ended it says so (`ended`), and
    stays when the note of it was read: a turn taken back gives it back. (hero, lines)"""
    spell, ident = hero.get("concentration"), hero.get("concentrationId")
    last = _dict(hero.get("concentrationLast"))
    clock = _clock_of(hero)
    if _line(spell) and _line(ident) and spell and ident and not (
            clock.get("id") == ident and clock.get("name") == spell and "time" in clock):
        same = clock if (clock.get("id"), clock.get("name")) == (ident, spell) else {}
        clock = new_clock(hero, same.get("level"), same.get("key"))
        if "time" in clock and "longer" in same:
            # Its time once more, also when that was the DM's.
            clock.update(time=dict(_dict(same["longer"].get("time")) or clock["time"]), longer=same["longer"])
    elif not clock.get("id") or clock["id"] != (
            ident if spell else last.get("held") if last else clock.get("ended") and clock["id"]):
        clock = {}
    untimed = {} if "time" in clock else clock
    now, _, back = settle([clock] if "time" in clock else [], _timed_by(hero, clock.get("id"), fight, heroes),
                          fight, lambda _: None, was, day, timed)
    clock = now[0] if now else untimed
    if clock:
        hero = {**hero, "concentrationClock": clock}
    elif "concentrationClock" in hero:
        hero = {k: v for k, v in hero.items() if k != "concentrationClock"}
    if spell and clock.get("over"):
        return _let_go({**hero, "concentrationClock": {**clock, "ended": True}}, "time"), [{"type": "concentration_broken", "characterId": hero.get("id"),
                                        "payload": {"spell": spell, "why": "time"}}]
    if back and not spell and clock.pop("ended", None) and last.get("why", "time") == "time":
        return {**hero, "concentration": clock["name"], "concentrationId": clock["id"], "concentrationLast": None}, []
    return hero, []


def new_clock(hero, level=None, kept=True) -> dict:
    """The time of the spell they concentrate on, from now. Empty when the list does not say it,
    and only its level when it needs no concentration from that slot on.

    A player writes the name they concentrate on, so a name is not proof of
    anything: a spell the DM keeps back is passed over, or its key and its time
    would answer whoever guessed it. `kept` is True where the gift was allowed
    already (build()), else the key of the clock the server wrote before."""
    spell = hero["concentration"]
    key, spec = next(((k, s) for k, s in catalogue().items() if s["name"] == spell and s.get("concentration")
                      and (kept is True or k == kept or not (s.get("dmOnly") or s.get("hidden")))), (None, None))
    if not spec:
        return {}
    if not is_held(spec, level):
        return {"id": hero["concentrationId"], "name": spell, "level": level}
    time = next((t for at, t in reversed(spec.get("longer") or []) if _whole(level) >= at), spec.get("time") or {})
    return {"id": hero["concentrationId"], "name": spell, "key": key, **({"level": level} if level else {}), "time": dict(time)}


HELD = ("concentration", "concentrationId", "concentrationSaves", "concentrationLast", "concentrationClock")


def owed_from_page(hero, was) -> None:
    """A player's page says what is paid for and not given yet. What they held
    before it, and since when it waits, is as this side knew it at that save.
    When the casting before it was taken back, that is what was before that one."""
    if not isinstance(hero.get("toGive"), list) or hero["toGive"] == _dict(was).get("toGive"):
        return
    was = _dict(was)
    mine = ("was", "late", "since")
    out = []
    for x in _owed(hero):
        new = {k: v for k, v in x.items() if k not in mine}
        old = owes(was, x["act"]) if _line(x.get("act")) else None
        if old:
            new.update({k: old[k] for k in mine if k in old})
            for back in _owed(was):
                if back.get("held") == _head(_before(old)) and not owes(hero, back.get("act")) and _undone(_before(x), back):
                    new["was" if "was" in old else "late"] = {k: _before(x).get(k) for k in HELD}
        elif isinstance(x.get("was"), dict) and all(x["was"].get(k) == was.get(k) for k in HELD[:2]) \
                and x.get("held") != was.get("concentrationId"):
            new["was"] = {k: was.get(k) for k in HELD}
        out.append(new)
    hero["toGive"] = out


def _undone(now, one) -> bool:
    """Is that how it stands when this casting is taken back? undone() in owed.js."""
    was = _before(one)
    return _head(now) == _head(was) and now.get("concentrationClock") == was.get("concentrationClock") \
        and now.get("concentration") in (None, _dict(one.get("was")).get("concentration"))


def clock_from_page(hero, was) -> None:
    """A player's page says what was cast and from which slot. How long that
    lasts, and since when, is the server's to say. `longer` is the time that was
    over when the spell was extended, and has to be that. A casting that is given
    back brings the clock of the spell before it, as it was kept here."""
    was = _dict(was)
    clock, old, ident = hero.get("concentrationClock"), _clock_of(was), _head(hero)
    if ident and ident == was.get("concentrationId") == old.get("id") and hero.get("concentration") == old.get("name"):
        hero["concentrationClock"] = was["concentrationClock"]
    elif clock and clock != was.get("concentrationClock") and not any(
            _before(x).get("concentrationClock") == clock and _head(_before(x)) == ident for x in _owed(was)):
        clock = _dict(clock)
        hero["concentrationClock"] = {k: v for k, v in clock.items() if k in ("id", "name", "level")}
        longer = {k: v for k, v in _dict(clock.get("longer")).items() if k != "n"}
        if old.get("over") and old.get("id") == clock.get("id") and longer == _span_of(old):
            hero["concentrationClock"]["longer"] = {**longer, "n": _whole(_dict(old.get("longer")).get("n")) + 1}


def casting(hero, spec) -> dict:
    """The clock of the casting they concentrate on, when it is of this spell."""
    clock = _clock_of(hero)
    return clock if spec.get("concentration") and hero.get("concentration") == spec["name"] == clock.get("name") \
        and clock.get("id") == hero.get("concentrationId") else {}


def started(clock, fight, level, day, who) -> dict:
    """The clock with what the first gift knows of it, timed by the fight when
    one of `who` is in it: the giver, or somebody who gets it."""
    clock = {**({"level": level} if level else {}), **day, **clock}
    return _timed(clock, fight, next((w for w in who if running(fight) and _row_at(fight, w) is not None), None))


def lasting(clock, entry, fight, bearers) -> dict:
    """The clock after the DM said how long these have it. It goes on as long as
    the longest: the giver does not lose the spell while somebody still has it."""
    for who in bearers:
        e, left = _timed(entry, fight, who), clock
        if clock.get("ends") and running(fight) and clock["ends"]["fight"] == fight["fightId"]:
            left = {**clock, "left": max(1, rounds_left(fight, clock["ends"]))}
        if _later(e, left):
            # A turn of the bearer's is a moment, and says nothing about another fight.
            new = ("ends", "left") if _dict(e.get("time")).get("turn") else _LENGTH
            clock = {**{k: v for k, v in clock.items() if k not in new}, **{k: e[k] for k in new if k in e},
                     **({} if _dict(e.get("time")).get("turn") else {"said": True})}
    return clock


def settle_rows(rows, fight, heroes, was=None) -> dict:
    out = {}
    here = {c.get("id") for c in _rows(fight) if _line(c.get("id"))}
    for rid, effects in _dict(rows).items():
        if rid in here:
            now, ended, back = settle(effects, rid, fight, heroes, was)
            now = _aftermath(now, ended, back, fight, rid)
            if now:
                out[rid] = now
    return out


def stop_rows(fight) -> dict:
    """stopped() for those without a sheet. The same fight when nobody lost anything."""
    lain = _dict(_dict(fight).get("effects"))
    rows = []
    for c in _rows(fight):
        if (c.get("concentrating") or c.get("concentrationLast")) and _line(c.get("id")) and lain.get(c["id"]):
            now, _ = stopped({**c, "effects": lain[c["id"]], "concentration": c.get("concentrating"), "toggles": None})
            if now["concentration"] != c.get("concentrating"):
                c = {**c, "concentrating": now["concentration"], **{k: now.get(k) for k in ("concentrationId", "concentrationSaves", "concentrationLast")}}
        rows.append(c)
    return {**fight, "combatants": rows} if lain and rows != _rows(fight) else fight


def settle_all(heroes, fight, was=None, day=None, timed=True, playing=None) -> tuple:
    """Everybody, until nothing moves: who is stunned lets go of a spell, and
    then it ends for others. ({id: hero} of those that changed, the fight,
    lines). `day` is (campaign, its day)."""
    now, changed, lines = dict(heroes), {}, []
    find, stop = now.get, False
    for _ in range(2 * len(now) + 6):
        moved = False
        for hid, hero in list(now.items()):
            if hero is UNREAD or day and hero.get("campaignId") not in (None, day[0]):
                continue
            try:
                new, told = settle_hero({**hero, "id": hid}, fight, find, was, day and day[1], timed, playing, stop)
            except Exception as err:   # noqa: BLE001  one odd record is no reason for the table to stand still
                sys.stderr.write(f"  effects of {hid} not settled: {err!r}\n")
                continue
            if new:
                now[hid] = changed[hid] = new
                lines += told
                moved = True
        if isinstance(fight, dict) and fight.get("effects"):
            rows = settle_rows(fight["effects"], fight, find, was)
            new = {**fight, "effects": rows}
            new = stop_rows(new) if stop else new
            if new != fight:
                fight, moved = new, True
        if stop and not moved:
            break
        stop = not moved
    return changed, fight, lines


def _aftermath(effects, ended, back, fight, bearer) -> list:
    """What the end of one brings: after Haste comes a turn of nothing. It is a
    turn of a fight that they are in: with none, the six seconds are over before
    anybody asks."""
    gone = {f"{e['id']}-after" for e in back}
    out = [e for e in effects if e.get("id") not in gone]
    here = running(fight) and _row_at(fight, bearer) is not None
    for e in ended:
        spec = catalogue().get(e.get("after") or "")
        if spec and here and not any(x.get("id") == f"{e['id']}-after" for x in out):
            new = {**_from_spec(e["after"], spec, {}), "id": f"{e['id']}-after",
                   "from": e.get("from") or {}, "at": e.get("at"), **({"unmet": True} if e.get("unmet") else {})}
            new["ends"] = anchor(new, fight, bearer)
            out.append(new)
    return out


def line(kind, hero, e, **more) -> dict:
    return {"type": kind, "characterId": hero.get("id"),
            "payload": {"name": e.get("name"), "from": _dict(e.get("from")).get("name"), **more},
            **({"unmet": [table.GIVER]} if e.get("unmet") else {})}


# --------------------------------------------------------------------------
# the list
# --------------------------------------------------------------------------

LIST = Path(__file__).resolve().parent.parent / "app" / "data" / "effects.json"
_list: dict = {}


def catalogue() -> dict:
    """The book's effects, and those of the spells the DM made."""
    if not _list:
        _list.update(json.loads(LIST.read_text(encoding="utf-8"))["effects"])
    made = made_effects()
    return {**_list, **made} if made else _list


_made: dict = {"seen": None, "effects": {}}


def made_effects() -> dict:
    """What the spells in data/custom-spells lay on somebody, by "spell:" and
    their id. Only the DM can write those records. Read again when one of the
    files is another than it was."""
    try:
        with os.scandir(table.TABLE.with_name("custom-spells")) as there:
            files = sorted((e.path, (s := e.stat()).st_mtime_ns, s.st_size, s.st_ino) for e in there if e.name.endswith(".json"))
    except OSError:
        return {}
    if files != _made["seen"]:
        out = {}
        for path, *_ in files:
            try:
                spec = spell_effect(table.read_record(Path(path)))
            except (OSError, table.Damaged):
                continue
            if spec:
                out[f"spell:{Path(path).stem}"] = spec
        _made.update(seen=files, effects=out)
    return _made["effects"]


def spell_effect(record) -> dict | None:
    """The effect of a made spell as an entry of the list, or None: it lays none,
    or one out of bounds. effectOf() in app/core/spellwork.js is the same, and
    tests/test_spell_craft.py gives both the same cases."""
    how = _dict(record.get("how"))
    lays = how.get("lays")
    if how.get("words") or not isinstance(lays, dict) or lays.get("who") not in ("self", "friend", "foe"):
        return None
    level, name = record.get("level"), re.sub(r"\s+", " ", record["name"]).strip() if _line(record.get("name")) else ""
    more, says = _dict(how.get("up")).get("targets", 0), lays.get("says") or ""
    if not lays.get("rules") or not _number(0, 9)(level) or not _number(1, 60)(how.get("targets", 1)) or not _number(0, 10)(more):
        return None
    try:
        made, time = own_effect({"name": name, "says": says, "rules": lays["rules"]}), plain_time(lays.get("time"))
    except Refused:
        return None
    return {"name": name, "spell": record.get("id"), **({"level": level} if level else {}), "targets": how.get("targets", 1),
            **({"perSlot": more} if more else {}), **({"concentration": True} if record.get("concentration") is True else {}), "time": time,
            **({"harm": True} if lays["who"] == "foe" else {"self": True} if lays["who"] == "self" else {}),
            "says": says, "rules": made["rules"], **({"dmOnly": True} if record.get("dmOnly") else {})}


def _value(v, level, amount):
    """A number of the list: 2, "amount", or [[level, value], ...] by the slot."""
    if v == "amount":
        return amount
    if isinstance(v, list):
        return next((n for at, n in reversed(v) if at <= level), v[0][1])
    return v


def _from_spec(key, spec, ask) -> dict:
    """An entry out of the list, as strong as what was asked for allows."""
    least = _whole(spec.get("level"))
    level = ask.get("level", least)
    if not isinstance(level, int) or isinstance(level, bool) or not least <= level <= (9 if least else 0):
        raise Refused("No slot like that casts it.", 400)
    amount = ask.get("amount")
    span = spec.get("amount")
    if span:
        amount = span[0] if amount is None else amount
        if not isinstance(amount, int) or isinstance(amount, bool) or not span[0] <= amount <= span[1]:
            raise Refused(f"That is from {span[0]} to {span[1]}.", 400)
        if spec.get("dice") and amount not in spec["dice"]:
            raise Refused("There is no die like that.", 400)
    rules, name, says = list(spec.get("rules") or []), spec["name"], spec.get("says") or ""
    if spec.get("choices"):
        pick = next((c for c in spec["choices"] if c["key"] == ask.get("choice")), None)
        if not pick:
            raise Refused(f"Say which for {name}.", 400)
        rules += pick.get("rules") or []
        name, says = f"{name}: {pick['label']}", pick.get("says") or says
        spec = {**spec, **{k: pick[k] for k in ("time", "group") if k in pick}}
    out = {"key": key, "name": name, "time": dict(spec.get("time") or {}),
           "rules": [{k: _value(v, level, amount) if k in ("value", "base") else
                      str(v).replace("amount", str(amount)) if k == "dice" else v
                      for k, v in r.items()} for r in rules],
           "says": says.replace("{amount}", str(amount))}
    for up in spec.get("longer") or []:        # Bestow Curse from a level 5 slot
        if level >= up[0]:
            out["time"] = dict(up[1])
    if least:
        out["level"] = level
    if span:
        out["amount"] = amount
    for k in ("harm", "one", "after", "group", "free"):
        if spec.get(k):
            out[k] = spec[k]
    if spec.get("spell") or spec.get("magic"):
        out["magic"] = True
    return out


def is_held(spec, level) -> bool:
    """Does it last only while the caster concentrates? Bestow Curse from a level 5 slot does not."""
    return bool(spec.get("concentration")) and not (spec.get("freeFrom") and _whole(level) >= spec["freeFrom"])


def most_targets(spec, level) -> int:
    n = _value(spec.get("targets") or 1, _whole(level), None)
    return n + _whole(spec.get("perSlot")) * max(0, _whole(level) - _whole(spec.get("level")))


# What the DM may make up, each kind with what its fields may hold.
CONDITIONS = ("Blinded", "Charmed", "Deafened", "Frightened", "Grappled", "Incapacitated", "Invisible",
              "Paralyzed", "Petrified", "Poisoned", "Prone", "Restrained", "Stunned", "Unconscious")
DAMAGE = ("acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic", "piercing", "poison",
          "psychic", "radiant", "slashing", "thunder")


ABILITIES = ("str", "dex", "con", "int", "wis", "cha")


def _number(low, high):
    return lambda v: isinstance(v, int) and not isinstance(v, bool) and low <= v <= high


def _words(v) -> bool:
    return isinstance(v, str) and 0 < len(v) <= 80


OWN = {
    "ac_bonus": {"value": _number(-10, 10)}, "attack_bonus": {"value": _number(-10, 10)},
    "damage_bonus": {"value": _number(-20, 20)}, "save_bonus": {
        "value": _number(-10, 10), "abilities": lambda v: isinstance(v, list) and 0 < len(v) <= 6 and all(a in ABILITIES for a in v)},
    "check_bonus": {"value": _number(-10, 10)},
    "speed_bonus": {"value": _number(-120, 120)}, "speed_times": {"value": lambda v: v in (0, 0.5, 2)},
    "hp_max": {"value": _number(1, 200)}, "hp_less": {"value": _number(1, 999)}, "temp_hp": {"value": _number(1, 500)},
    "roll_die": {"dice": lambda v: isinstance(v, str) and bool(re.fullmatch(r"[1-4]d(4|6|8|10|12)", v)),
                 "on": _words, "less": lambda v: isinstance(v, bool)},
    "advantage_rule": {"mode": lambda v: v in ("advantage", "disadvantage"), "on": _words},
    "resistance": {"types": lambda v: isinstance(v, list) and 0 < len(v) <= 13 and all(x in DAMAGE for x in v)},
    "condition": {"condition": lambda v: v in CONDITIONS},
}
OPTIONAL = {("roll_die", "less"), ("save_bonus", "abilities")}


def own_effect(ask) -> dict:
    """An effect the DM wrote. Bounded all the same: a slip of the finger must
    not leave a hero with 1000 AC, and other phones draw what is in here."""
    name = ask.get("name")
    says = ask.get("says") or ""
    if not isinstance(name, str) or not name.strip() or len(name) > 60:
        raise Refused("Give it a name, up to 60 letters.", 400)
    if not isinstance(says, str) or len(says) > 400:
        raise Refused("That line is too long.", 400)
    rules = ask.get("rules") or []
    if not isinstance(rules, list) or len(rules) > 12:
        raise Refused("That is too much for one effect.", 400)
    kept = []
    for r in rules:
        shape = OWN.get(r.get("type")) if isinstance(r, dict) and isinstance(r.get("type"), str) else None
        if not shape or any(not ok(r.get(k)) for k, ok in shape.items()
                            if k in r or (r["type"], k) not in OPTIONAL):
            raise Refused("One of its numbers cannot be that.", 400)
        kept.append({"type": r["type"], **{k: r[k] for k in shape if k in r}})
    out = {"key": f"own:{name.strip().lower()}", "name": name.strip(), "says": says.strip(), "rules": kept}
    if ask.get("amount") is not None:
        # One number of its own: the total a hidden hero is found against.
        if not _number(1, 99)(ask["amount"]):
            raise Refused("One of its numbers cannot be that.", 400)
        out["amount"] = ask["amount"]
    if ask.get("harm") is True:
        out["harm"] = True
    if ask.get("one") is True:
        out["one"] = True
    if ask.get("group") == "half-cover":        # cover, as that of a spell: the better of the two counts
        out["group"] = "half-cover"
    return out


def plain_time(raw) -> dict:
    """The time the DM said, or nothing for "until I take it off"."""
    if raw is None or raw == {}:
        return {}
    if isinstance(raw, dict) and len(raw) <= 2:
        if _number(1, 100)(raw.get("rounds")) and len(raw) == 1:
            return {"rounds": raw["rounds"]}
        if _number(1, 527040)(raw.get("minutes")) and len(raw) == 1:
            return {"minutes": raw["minutes"]}
        if raw.get("rest") in ("short", "long") and len(raw) == 1:
            return {"rest": raw["rest"]}
        if raw.get("turn") in ("start", "end") and raw.get("of") in ("giver", "bearer", "this"):
            return {"turn": raw["turn"], "of": raw["of"]}
    raise Refused("How long it lasts is not clear.", 400)


# --------------------------------------------------------------------------
# giving
# --------------------------------------------------------------------------

def by_level(spec, giver):
    """The die or number the giver's class level gives. None: not theirs to say."""
    grows = spec.get("byLevel")
    n = class_level(giver, grows["class"]) if grows else 0
    return _value(grows["steps"], n, None) if n else None


def class_level(giver, name) -> int:
    return max([_whole(c.get("level")) for c in _classes(_dict(giver)) if str(c.get("class")).lower() == name] or [0])


# What a class adds to the caster level, as CASTER_PROGRESSION in rules2024.js,
# and the subclass the rules have for each class. Any other is homebrew.
CASTS = {"bard": 1, "cleric": 1, "druid": 1, "sorcerer": 1, "wizard": 1, "paladin": 0.5, "ranger": 0.5}
SUBCLASSES = {"barbarian": "path-of-the-berserker", "bard": "college-of-lore", "cleric": "life-domain",
              "druid": "circle-of-the-land", "fighter": "champion", "monk": "warrior-of-the-open-hand",
              "paladin": "oath-of-devotion", "ranger": "hunter", "rogue": "thief", "sorcerer": "draconic-sorcery",
              "warlock": "fiend-patron", "wizard": "evoker"}


def _brewed(giver) -> bool:
    """Is there something on this sheet that the rules here do not know?"""
    return bool(giver.get("customFeatures")) or any(
        str(c.get("class")).lower() not in SUBCLASSES
        or c.get("subclass") not in (None, "", SUBCLASSES[str(c["class"]).lower()]) for c in _classes(giver))


def _own_slots(giver, brew) -> int:
    """The highest slot that the slot table of a class of the table's own gives them, or 0."""
    top = 0
    for c in _classes(giver) if brew else []:
        rec = _dict(brew(str(c["class"]).lower())) if _line(c.get("class")) and c["class"] else {}
        table = _dict(rec.get("casting")).get("slots") if rec.get("kind") == "class" else None
        row = table[min(20, max(1, _whole(c.get("level")))) - 1:][:1] if isinstance(table, list) else []
        cells = row[0][:9] if row and isinstance(row[0], list) else []
        top = max([top, *(i for i, n in enumerate(cells, 1) if _whole(n) > 0)])
    return top


def cast_as_high_as(giver, brew=None) -> tuple:
    """(the highest slot of theirs, the highest level of any spell of theirs).
    Nobody has a spell of more than half their level, whether it is from a
    class, a feat, a species or a warlock's Arcanum; and nobody casts it from
    a higher slot than they have. Homebrew may have given slots, and a class of
    the table's own may have a slot table that goes higher."""
    levels = [(str(c.get("class")).lower(), min(20, _whole(c.get("level")))) for c in _classes(giver)]
    most = min(9, (max(1, sum(n for _, n in levels)) + 1) // 2)
    if _brewed(giver):
        most = max(most, _own_slots(giver, brew))
        return most, most
    # Half the levels of a paladin or a ranger, rounded up, as spellSlotsFor().
    caster = sum(-int(-n * CASTS.get(c, 0) // 1) for c, n in levels)
    slots = [min(9, (caster + 1) // 2)] + [min(5, (n + 1) // 2) for c, n in levels if c == "warlock"]
    return max(slots), most


_items: dict = {}


def item_rules() -> dict:
    """What the book's items do while they are worn, and which ask for attunement."""
    if not _items:
        _items.update(json.loads(LIST.with_name("item-effects.json").read_text(encoding="utf-8")))
    return _items


def worn_rules(hero) -> list:
    """The rules of what they wear, each named thing once: wornEffects() in items.js."""
    book, by_key = item_rules(), {}
    for it in hero.get("inventory") if isinstance(hero.get("inventory"), list) else []:
        name = next((x for x in (_dict(it).get("magic"), _dict(it).get("name")) if x and _line(x)), "")
        key = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        asks = _dict(it).get("attunement")
        if key and it.get("equipped") and (it.get("attuned") or not (key in book["attunement"] if asks is None else asks)):
            by_key.setdefault(key, []).append(it.get("effects"))
    out = []
    for key, own in by_key.items():
        out += next((e for e in own if isinstance(e, list) and e), book["items"].get(key, []))
    return [r for r in out if isinstance(r, dict)]


def _records_of(giver, brew, only=None) -> list:
    """The homebrew records behind this hero: species, background, subclasses,
    and the feats, also one taken in a slot, which is kept among the choices as
    `feat:fighter:4`. `only` is the kinds that are asked for. A feat counts once
    however often it is named, unless it says it repeats."""
    if not brew:
        return []
    feats = giver.get("feats") if isinstance(giver.get("feats"), list) else []
    named = [giver.get("background"), giver.get("species"), *feats, *(c.get("subclass") for c in _classes(giver))]
    out, seen = [], set()
    for i, picked in [(x, False) for x in named] + [(x, True) for x in _dict(giver.get("choices")).values()]:
        if not _line(i) or not i:
            continue
        rec = _dict(brew(i))
        kind = rec.get("kind")
        if not rec or (picked and kind != "feat") or (only and kind not in only) or (i in seen and rec.get("repeatable") is not True):
            continue
        seen.add(i)
        out.append(rec)
    return out


def _own_classes(giver, brew) -> list:
    """Each class of the table's own that this hero has: (record, rules, first).
    The rules are those of its features up to the hero's level in it, and of
    what was picked from its lists. The record's other words are not read as
    given: it also names the skills that it only offers."""
    out = []
    picked = {str(v) for k, v in _dict(giver.get("choices")).items() if str(k).startswith("own:")}
    for i, c in enumerate(_classes(giver)):
        rec = _dict(brew(str(c["class"]).lower())) if brew and _line(c.get("class")) and c["class"] else {}
        if rec.get("kind") != "class":
            continue
        have = [f for f in (rec.get("features") if isinstance(rec.get("features"), list) else []) if (_whole(_dict(f).get("level")) or 1) <= _whole(c.get("level"))]
        have += [o for some in _dict(rec.get("options")).values() if isinstance(some, list) for o in some if str(_dict(o).get("id")) in picked]
        rules = [r for f in have for r in (_dict(f).get("effects") if isinstance(_dict(f).get("effects"), list) else []) if isinstance(r, dict)]
        out.append((rec, rules, i == 0))
    return out


def _own_class_gives(giver, brew, kind) -> list:
    """The names of the skills or tools the rules of their own class make them proficient with."""
    return [v for _, rules, _ in _own_classes(giver, brew) for r in rules if r.get("type") == "proficiency" and r.get("kind") == kind
            for v in (r.get("values") if isinstance(r.get("values"), list) else [])]


def _own_increases(giver, brew) -> list:
    """The rules that raise a score on the traits of their own species, on their own feats and in their own class."""
    rules = [r for _, some, _ in _own_classes(giver, brew) for r in some]
    for rec in _records_of(giver, brew, ("species", "feat")):
        for part in [rec.get("rule"), *(rec.get("traits") if isinstance(rec.get("traits"), list) else [])]:
            rules += _dict(part).get("effects") if isinstance(_dict(part).get("effects"), list) else []
    return [r for r in rules if _dict(r).get("type") == "ability_increase"]


def ability_mod(giver, ability, brew=None) -> int:
    """The most their sheet can make of it: the scores, what was chosen or
    written by hand on top, and what they wear. The page counts it exactly;
    this is the bound."""
    def add(x):
        return _whole(_dict(x).get(ability))
    score = was = add(giver.get("abilities")) or 10
    score += add(giver.get("abilityBonuses"))
    for v in _dict(giver.get("choices")).values():
        score += sum(int(n) for n in re.findall(rf"\b{ability}\+(\d)\b", v)) if _line(v) else 0
    for f in giver.get("customFeatures") if isinstance(giver.get("customFeatures"), list) else []:
        for e in _dict(f).get("effects") if isinstance(_dict(f).get("effects"), list) else []:
            score += add(_dict(e).get("add")) if _dict(e).get("type") == "ability_increase" else 0
    # "Up to a maximum of 20", and only a boon of level 19 goes on to 30.
    most = 30 if sum(_whole(c.get("level")) for c in _classes(giver)) >= 19 else 20
    worn = worn_rules(giver)
    more = [(_whole(r.get("max")) or 20, add(r.get("add")))
            for r in [*worn, *_own_increases(giver, brew)] if r.get("type") == "ability_increase"]
    score = max(was, min(most, score + sum(n for top, n in more if top <= 20)))
    for top, n in more:
        score = max(score, min(top, 30, score + n)) if top > 20 else score
    # "Your score is 19 while you wear it": after every increase, and never lower.
    score = max([score, *(min(30, _whole(r.get("value"))) for r in worn
                          if r.get("type") == "ability_set" and r.get("ability") == ability)])
    return (score - 10) // 2


def has_feature(giver, spec, brew=None) -> bool:
    """Is it on their sheet? By their level in its class, or by homebrew that
    has a feature of that name. `brew(id)` reads a homebrew subclass."""
    if class_level(giver, spec["class"]) >= spec["since"]:
        return True
    def named(features, level):
        return isinstance(features, list) and any(
            _dict(f).get("name") == spec["feature"] and _whole(_dict(f).get("level")) <= level for f in features)
    return named(giver.get("customFeatures"), 20) or any(
        _line(c.get("subclass")) and brew and named(_dict(brew(c["subclass"])).get("features"), _whole(c.get("level")))
        for c in _classes(giver))


_backgrounds: list = []


def may_know(giver, skill, brew=None) -> bool:
    """Is that skill on their sheet? Ticked, picked, worn, or from the background.
    The page counts it exactly; this is the bound, and homebrew is believed
    when it names the skill."""
    if not _backgrounds:
        _backgrounds.extend(json.loads((LIST.parent / "compendium" / "backgrounds.json").read_text(encoding="utf-8")))
    def said(x):
        return x.lower().replace("-", " ").strip() if _line(x) else ""
    picks = [x for k in ("choices", "toggles") for x in _dict(giver.get(k)).values()]
    ticks = [x for k in ("skills", "expertise") if isinstance(giver.get(k), list) for x in giver[k]]
    if said(skill) in map(said, [*ticks, *picks]):
        return True
    told = [b.get("skillProficiencies") for b in _backgrounds if b.get("id") == giver.get("background")] \
        + [r.get("values") for r in worn_rules(giver) if r.get("type") == "proficiency" and r.get("kind") == "skill"] \
        + [giver.get("customFeatures")] + _records_of(giver, brew) + _own_class_gives(giver, brew, "skill")
    return said(skill) in said(json.dumps(told))


def _slug(name) -> str:
    """slug() in app/core/rules2024.js: "Thieves' Tools" is thieves-tools."""
    return re.sub(r"[^a-z0-9]+", "-", str(name or "").lower()).strip("-")


_classes_book: list = []
_books: dict = {}
# TOOL_KINDS in app/core/feats.js: what a book lets a hero choose a tool among.
_TOOL_KINDS = ("artisan's tools", "musical instrument", "gaming set")
_OR_TOOL = re.compile(r"\bskills? or (?:one )?tools?\b", re.I)


def _book(name: str):
    """A list of the compendium, or the rules of the feats, read once."""
    if name not in _books:
        path = LIST.parent / ("feat-effects.json" if name == "feat-effects" else f"compendium/{name}.json")
        _books[name] = json.loads(path.read_text(encoding="utf-8"))
    return _books[name]


def _tools_of(kind: str) -> set:
    """The tools of one kind, as slugs: toolNames(equipment, [kind]) in feats.js."""
    gear = [g for g in _book("equipment").get("gear") or [] if g.get("category") == "Tools" and _line(g.get("name"))]
    if kind == _TOOL_KINDS[0]:
        return {_slug(g["name"]) for g in gear if re.search(r"(supplies|tools|utensils)$", g["name"], re.I)
                and not re.match(r"(navigator|thieves)", g["name"], re.I)}
    entry = next((g for g in gear if kind in g["name"].lower()), None)
    said = re.search(r"\*\*Variants:\*\*(.+)", str((entry or {}).get("text") or ""))
    return {_slug(x) for x in re.sub(r"\s*\([^)]*\)", "", said.group(1) if said else "").split(",")} - {""}


def _tools_said(text, want: str, key: str, picked) -> bool:
    """A book's line of tools: toolEffect() in feats.js. "Thieves' Tools" names
    it. "Choose 3 Musical Instruments" names none: there the tool is one that
    was picked under `key`, in one of that many places, and of that kind."""
    if not _line(text):
        return False
    said = re.sub(r"_|\s*\([^)]*\)", "", text).strip()
    kinds = [k for k in _TOOL_KINDS if k in said.lower()]
    if not re.search(r"\bchoose\b", said, re.I) or not kinds:
        return want in [_slug(x) for x in re.split(r",\s*(?:and\s+)?|\s+and\s+", said)]
    n = int(m.group()) if (m := re.search(r"\d", said)) else 1
    return any(want in _tools_of(k) for k in kinds) and any(
        _slug(picked(k)) == want for k in ([key] if n == 1 else [f"{key}-{i}" for i in range(1, n + 1)]))


def _feat_levels(cls: dict) -> list:
    """The levels at which a class gives a feat: featLevels() in feats.js."""
    head, *rows = cls.get("progression") or [[]]
    col = head.index("Class Features") if "Class Features" in head else None
    return [int(r[0]) for r in rows if col is not None and col < len(r) and str(r[0]).isdigit()
            and re.search(r"Ability Score Improvement|Epic Boon", str(r[col] or ""))]


def _picked_with_a_feat(giver, want: str, picked, told: list) -> bool:
    """Skilled: "three skills or tools". Each is a pick of a feat that asks for
    them (`picks` in feat-effects.json), in a place this hero really has one:
    takeFeat() and featSlots() in feats.js."""
    rules = _dict(_book("feat-effects").get("feats"))
    picks = {fid: min(_whole(r["picks"]), 18) for fid, r in rules.items() if isinstance(r, dict) and _count(r.get("picks"))}
    if want not in [_slug(t) for t in _book("feat-effects").get("tools") or []]:
        return False
    slots: dict = {}                                    # the key of a place for a feat -> the feat in it
    listed = [f for f in (giver.get("feats") if isinstance(giver.get("feats"), list) else []) if _line(f)]
    for i, fid in enumerate([f for f in listed if any(x.get("id") == f for x in _book("feats"))], 1):
        slots[f"feat:listed-{i}"] = fid
    for bg in [b for b in _book("backgrounds") if b.get("id") == giver.get("background")]:
        slots["feat:background"] = _slug(re.sub(r"\([^)]*\)", "", str(bg.get("feat") or "")))
    for sp in [x for x in _book("species") if x.get("id") == giver.get("species")]:
        if any("Origin feat of your choice" in str(_dict(t).get("text") or "") for t in sp.get("traits") or []):
            slots["feat:species"] = picked("feat:species")
    for c in _classes(giver):
        cid = str(c.get("class")).lower()
        for cls in [x for x in _classes_book if x.get("id") == cid]:
            for level in [n for n in _feat_levels(cls) if n <= _whole(c.get("level"))]:
                slots.setdefault(f"feat:{cid}:{level}", picked(f"feat:{cid}:{level}"))
    # One that a feature of their homebrew hands them: the feature is named feat:<id>.
    for fid in picks:
        if f'"feat:{fid}"' in json.dumps(told):
            slots[f"feat:held:{fid}"] = fid
    return any(_slug(picked(f"{slot}:pick-{i}")) == want
               for slot, fid in slots.items() if _line(fid) and fid in picks for i in range(1, picks[fid] + 1))


def _rules_in(x, name=""):
    """Every rule in a feature written by hand or in a homebrew record, with the
    name of the feature it stands in."""
    if isinstance(x, list):
        for y in x:
            yield from _rules_in(y, name)
    elif isinstance(x, dict):
        name = x["name"] if _line(x.get("name")) and "type" not in x else name
        if _line(x.get("type")):
            yield name, x
        for y in x.values():
            yield from _rules_in(y, name)


def may_use(giver, tool, brew=None) -> bool:
    """Is this hero proficient with that tool? `tool` is its name as slug() makes it.

    What the sheet counts, and no more (derive() in app/core/derive.js, by
    toolGrants() and toolsHeld() in feats.js): the tool of the background, and
    of the class the hero began in, and the fewer that a later one brings
    (`asSecond` in classes.json: a rogue the Thieves' Tools, a bard one
    instrument); one picked where such a book says "choose", in the
    places it gives and of the kind it names; a pick of a feat that asks for
    skills or tools; what a thing they wear gives; and a RULE of a feature
    written by hand or of their homebrew. A player may write `choices`,
    `toggles` and `customFeatures` on their own hero at the table: a value under
    a key that no feature asks for, and a tool that is only named in words,
    count for nothing here because they count for nothing on the sheet.
    tests/test_v37_given.py holds this to derive() hero by hero."""
    if not _backgrounds:
        _backgrounds.extend(json.loads((LIST.parent / "compendium" / "backgrounds.json").read_text(encoding="utf-8")))
    if not _classes_book:
        _classes_book.extend(json.loads((LIST.parent / "compendium" / "classes.json").read_text(encoding="utf-8")))
    want = _slug(tool)
    if not want:
        return False

    def picked(key):
        """What stands under this key: a toggle of that name before the choice, as resolveChoices() reads it."""
        for field in ("toggles", "choices"):
            value = _dict(giver.get(field)).get(key)
            if value is not None:
                return value if _line(value) else ""
        return ""

    first = str(next((c.get("class") for c in _classes(giver)), "")).lower()
    later = {str(c.get("class")).lower() for c in _classes(giver)} - {first}
    feats = giver.get("feats") if isinstance(giver.get("feats"), list) else []
    own = [giver.get("background"), giver.get("species"), *feats, *(c.get("subclass") for c in _classes(giver))]
    brewed = [b for b in (brew(i) for i in own if brew and _line(i) and i) if isinstance(b, dict)]
    lines = [(f"tool-background-{b.get('id')}", b.get("toolProficiency")) for b in _backgrounds if b.get("id") == giver.get("background")] \
        + [(f"tool-{first}", c.get("toolProficiencies")) for c in _classes_book if c.get("id") == first] \
        + [(f"tool-{c.get('id')}", _dict(c.get("asSecond")).get("toolProficiencies")) for c in _classes_book if c.get("id") in later] \
        + [(f"tool-background-{b.get('id')}", b.get("toolProficiency")) for b in brewed if b.get("id") == giver.get("background")]
    if any(_tools_said(text, want, key, picked) for key, text in lines):
        return True
    worn = [v for r in worn_rules(giver) if r.get("type") == "proficiency" and r.get("kind") == "tool"
            for v in (r.get("values") if isinstance(r.get("values"), list) else [])]
    if want in [_slug(v) for v in worn if _line(v)]:
        return True
    # A class of their own: the tools its rules give, and the line of tools of the first class, read as
    # the sheet reads it (tests/test_own_class_holds.py holds the line to derive()).
    apostrophe = chr(0x2019)
    if want in [_slug(v.replace(apostrophe, chr(39))) for v in _own_class_gives(giver, brew, "tool") if _line(v)]:
        return True
    for rec, _, first_class in _own_classes(giver, brew):
        line = rec.get("toolProficiencies")
        if first_class and _line(line) and _tools_said(line.replace(apostrophe, chr(39)), want, f"tool-{first}", picked):
            return True
    # Their own species, background, subclasses and feats, also a feat taken in a slot.
    told = [giver.get("customFeatures"), *_records_of(giver, brew)]
    if _picked_with_a_feat(giver, want, picked, told):
        return True
    for name, rule in _rules_in(told):
        if rule.get("type") != "proficiency":
            continue
        values = [v for v in (rule.get("values") if isinstance(rule.get("values"), list) else []) if _line(v)]
        if rule.get("kind") == "tool" and want in [_slug(v.replace(chr(0x2019), chr(39))) for v in values]:
            return True
        # "Two tools", and not which: asked under the feature's name (toolGrants).
        if rule.get("kind") == "tool" and _count(rule.get("choose")) and not values and name:
            n = min(_whole(rule["choose"]), 18)
            key = f"tool-{_slug(name)}"
            if any(_slug(picked(k)) == want for k in ([key] if n == 1 else [f"{key}-{i}" for i in range(1, n + 1)])):
                return True
    # "One skill or tool of your choice", in the words of a feature of their own or of their species.
    words = json.dumps([told, [s for s in _book("species") if s.get("id") == giver.get("species")]], ensure_ascii=False)
    if _OR_TOOL.search(words):
        for field in ("toggles", "choices"):
            for key, value in _dict(giver.get(field)).items():
                if _line(key) and re.match(r"(brew|species):", key) and _line(value) and _slug(value) == want:
                    return True
    return False


def within(ask, spec, giver, brew=None) -> dict:
    """What a player asked for, no stronger than the giver's sheet allows."""
    name = str(giver.get("name") or "Your hero")[:60]
    if spec.get("feature") and not has_feature(giver, spec, brew):
        raise Refused(f"{name} does not have {spec['feature']}.", 400)
    if spec.get("bySkill") and _line(ask.get("choice")):
        # Help: "Choose one of your skill or tool proficiencies." A choice with a tool is asked as one.
        pick = next((c for c in spec.get("choices") or [] if c.get("key") == ask["choice"]), None)
        if pick and pick.get("tool"):
            if not may_use(giver, pick["tool"], brew):
                raise Refused(f"{name} is not proficient with that tool.", 400)
        elif not may_know(giver, ask["choice"], brew):
            raise Refused(f"{name} is not proficient in that skill.", 400)
    level = ask.get("level", spec.get("level") or 0)
    if spec.get("level") and _count(level):
        slot, most = cast_as_high_as(giver, brew)
        if spec["level"] > most:
            raise Refused(f"{name} is not of a level to have {spec['name']}. The DM can give it.", 400)
        if level > max(slot, spec["level"]):
            raise Refused(f"{name} has no slot of level {level}.", 400)
    if spec.get("byAbility"):
        most = max(1, ability_mod(giver, spec["byAbility"], brew))
        amount = ask.get("amount", most)
        if _count(amount) and amount > most:
            raise Refused(f"{name} gives {most} at most.", 400)
        return {**ask, "amount": min(amount, spec["amount"][1]) if _count(amount) else amount}
    if spec.get("byLevel") and by_level(spec, giver) is None:
        # Homebrew gave it to somebody of another class: the die of their level.
        most = _value(spec["byLevel"]["steps"], sum(_whole(c.get("level")) for c in _classes(giver)), None)
        if _count(ask.get("amount")) and ask["amount"] > most:
            raise Refused(f"{name} gives a d{most} at most.", 400)
    return ask


def build(ask, dm, giver=None, brew=None) -> tuple:
    """(entry, spec) for what was asked. Only the DM may make one up, or time it,
    or give more than the giver's sheet has."""
    if not isinstance(ask, dict):
        raise Refused("That could not be read.", 400)
    if ask.get("own") is not None:
        if not dm or not isinstance(ask["own"], dict):
            raise Refused("Only the DM makes up an effect of their own.", 403)
        entry, spec = own_effect(ask["own"]), {"targets": MOST}
    else:
        key = ask.get("key")
        spec = catalogue().get(key) if isinstance(key, str) else None
        # One the DM keeps back is not there, for a player who tries its name.
        if not spec or spec.get("hidden") or (spec.get("dmOnly") and not dm):
            raise Refused("No effect has that name.", 404)
        if not dm and giver:
            ask = within(ask, spec, giver, brew)
        grown = by_level(spec, giver)
        entry = _from_spec(key, spec, ask if grown is None else {**ask, "amount": grown})
    if "time" in ask or ask.get("own") is not None:
        if not dm:
            raise Refused("Only the DM says how long it lasts.", 403)
        entry["time"] = plain_time(ask.get("time"))
        entry["said"] = True
    return entry, spec


MOST_HEALED = 300               # by one act: Heal from the highest slot is 110


def healed(hero, amount, top=None) -> tuple:
    """(the hero with that many hit points more, how many it was). `top` is
    their maximum as the page that asks worked it out: only the browser has the
    rules for that, and it reads a hero over their maximum as being at it. Who
    gets up from 0 is not dying any more."""
    hp = _dict(hero.get("hp"))
    if not _count(hp.get("current")):
        return hero, 0                  # never hurt yet
    was = _whole(hp["current"])
    now = was + amount
    if _count(top) and top >= 1:
        now = max(was, min(now, _whole(top)))
    out = {**hero, "hp": {**hp, "current": now}}
    if now > 0 and hero.get("deathSaves"):
        out["deathSaves"] = up_again(hero["deathSaves"])
    return out, now - was


def lay(effects, entry) -> list:
    """Put it on. One from the same giver by the same name takes its place, and
    so does any other of which they can have only one (a bard's die). What lowers
    the maximum adds up, whoever bit."""
    bites = _lowers(entry)
    def twin(e):
        return e.get("key") == entry["key"] and (bool(entry.get("one")) or bool(bites and _lowers(e)) or giver_of(e) == giver_of(entry)
                                                 and _dict(e.get("from")).get("name") == entry["from"].get("name"))
    out = []
    for e in sound(effects):
        if twin(e):
            entry = _added(e, entry) if bites and _lowers(e) and not e.get("over") else _the_better(e, entry)
        else:
            out.append(e)
    if len(out) >= MOST:
        raise Refused("There is too much on them already. Take something off first.")
    return [*out, entry]


def _lowers(e) -> int:
    return sum(max(0, _whole(r.get("value"))) for r in e.get("rules") or [] if r.get("type") == "hp_less")


def _added(old, new) -> dict:
    """The new bite with the old one in it, and with the later end of the two. It
    is from the last who bit, but one whom the players know stands before one they
    have not met: the sum has one giver, and theirs is the name that may be read."""
    n = min(999, _lowers(old) + _lowers(new))
    rules = [r for r in new["rules"] if r.get("type") != "hp_less"] + [{"type": "hp_less", "value": n}]
    keep = (_LENGTH if _later(old, new) else ()) + (_GIVER if _early(new) and not _early(old) else ())
    return {**{k: v for k, v in new.items() if k not in keep}, **{k: old[k] for k in keep if k in old}, "rules": rules}


_STRENGTH = ("name", "says", "rules", "level", "amount", "from", "unmet")
_LENGTH = ("time", "ends", "left", "day")
_GIVER = ("from", "unmet", "hold", "longer")       # whose it is, and whose hold it hangs on


def _the_better(old, new) -> dict:
    """The same spell again: the stronger of the two, and the later end, but for
    a time the DM said (`said`), which counts as long as it is that casting. What
    the DM made up, or another choice of the same spell, is simply the new one."""
    if old.get("over") or old.get("name") != new.get("name") or str(new.get("key")).startswith("own:") \
            or _dict(old.get("hold")).get("id") != _dict(new.get("hold")).get("id"):
        return new
    longer = not new.get("said") and (old.get("said") and old.get("hold") or _later(old, new))
    keep = (_STRENGTH if _power(old) > _power(new) else ()) + ((*_LENGTH, "said") if longer else ())
    return {**{k: v for k, v in new.items() if k not in keep}, **{k: old[k] for k in keep if k in old}}


def _later(old, new) -> bool:
    a, b = _dict(old.get("ends")), _dict(new.get("ends"))
    if a and b and a["fight"] == b["fight"]:
        return (a["round"], _whole(a.get("place")), a.get("when") == "end") > (b["round"], _whole(b.get("place")), b.get("when") == "end")
    gone = (new["day"] - old["day"]) * 1440 if "day" in old and "day" in new else 0
    return _span(old) - gone > _span(new)


def _span(e) -> float:
    """About how many minutes it has."""
    time = e.get("time") or {}
    if e.get("left") or time.get("rounds"):
        return (e.get("left") or time["rounds"]) * ROUND_MINUTES
    return {"short": 60, "long": 480}.get(time.get("rest")) or (ROUND_MINUTES if time.get("turn") else time.get("minutes") or FOREVER)


def _timed(entry, fight, bearer) -> dict:
    """It ends at a moment of this fight, if the bearer is in one. An entry
    that comes with its end (from the casting it belongs to) keeps that."""
    entry = copy.deepcopy(entry)
    if entry.get("ends") and not (running(fight) and fight["fightId"] == entry["ends"].get("fight")):
        entry.pop("ends")          # settle() has made `left` of it, or will of the first one's
    if running(fight) and not entry.get("ends") and _row_at(fight, bearer) is not None:
        ends = anchor(entry, fight, bearer)
        if ends:
            entry["ends"] = ends
            entry.pop("left", None)
    return entry


def hp_from_old_page(hero, was) -> None:
    """A page from before 3.7 does not know what lies on a hero, and saves hit
    points without Aid's. What it took off or healed counts; the maximum stays."""
    more, hp, had = hp_given(was.get("effects")) - hp_less(was.get("effects")), _dict(hero.get("hp")), _dict(was.get("hp"))
    if not more or hero.get("effects") != was.get("effects") or not all(
            _count(x.get(k)) for x in (hp, had) for k in ("max", "current")) or hp["max"] != had["max"] - more:
        return
    seen = min(had["current"], hp["max"])
    hero["hp"] = {**hp, "max": had["max"], "current": max(0, min(had["max"], had["current"] + hp["current"] - seen))}


def lay_on_hero(hero, entry, fight) -> dict:
    now = dict(hero)
    entry = _timed(entry, fight, f"hero:{hero.get('id')}")
    now["effects"] = lay(hero.get("effects"), entry)
    keep_hp(now, hero.get("effects"), [], [])
    for r in entry["rules"]:
        if r["type"] == "temp_hp":
            hp = now["hp"] = dict(_dict(now.get("hp")))
            hp["temp"] = max(_whole(hp.get("temp")), _whole(r.get("value")))
    return now


def lay_on_row(effects, entry, fight, rid) -> list:
    return lay(effects, _timed(entry, fight, rid))


def row_without(effects, eid, fight, rid) -> list:
    all_ = sound(effects)
    return _aftermath([e for e in all_ if e["id"] != eid], [e for e in all_ if e["id"] == eid and not e.get("over")], [], fight, rid)


def ends_others(entry, spec, targets):
    """Which effects on others a new casting ends: "The spell ends early if you
    cast it again", or for Warding Bond "if the spell is cast again on either
    of the connected creatures". (bearer, e) -> bool, or None for no such."""
    how, giver = spec.get("single"), giver_of(entry)
    if not how or not giver:
        return None
    def over(bearer, e):
        if e.get("key") != entry["key"] or bearer in targets and giver_of(e) == giver:
            return False
        return giver_of(e) == giver if how != "pair" else bearer in targets or giver_of(e) in targets
    return over


def without(hero, gone, fight=None) -> tuple:
    """(hero without the effects for which gone(e), those that counted). In a
    fight what follows them comes: a turn of nothing after Haste."""
    all_ = sound(hero.get("effects"))
    off = [{**e, "over": {"why": "hand"}} for e in all_ if gone(e) and not e.get("over")]
    now = {**hero, "effects": _aftermath([e for e in all_ if not gone(e)], off, [], fight, f"hero:{hero.get('id')}")}
    keep_hp(now, all_, off, [])
    return now, off


def take_off(holder, eid) -> tuple:
    """(effects without it, the entry) or a refusal when it is gone already."""
    one = next((e for e in sound(holder) if e["id"] == eid and not e.get("over")), None)
    if not one:
        raise Refused("That has ended already.")
    return [e for e in sound(holder) if e is not one], one


def only_ended(now, was) -> bool:
    """May a player's own page save these effects over those? Only to end some:
    what an effect does is the server's to say."""
    if now is None or now == was:
        return True
    was = was if isinstance(was, list) else []
    return isinstance(now, list) and len(now) <= len(was) and all(isinstance(e, dict) and e in was for e in now)


def for_players(rows) -> dict:
    """What the players see on somebody who is no hero: what a hero laid on
    them. What the DM did is the DM's to tell."""
    keep = ("id", "key", "name", "from", "time", "ends", "over", "harm", "hold")
    out = {}
    for rid, effects in _dict(rows).items():
        mine = [{k: e[k] for k in keep if k in e} for e in sound(effects) if _dict(e.get("from")).get("hero")]
        if mine:
            out[rid] = mine
    return out
