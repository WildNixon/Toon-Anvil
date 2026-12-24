"""Effects one creature lays on another: what the server decides about them.

An effect is an entry in the hero's `effects`, or for somebody who has no
sheet in the fight's own `effects` {row id: [entry]}. It is built here from
app/data/effects.json. A page sends a name out of that list, never a rule.

    id, key, name, says, from {name, hero | row | dm}, at, level?, harm?, one?
    rules    what it does, in the effect types derive() knows
    time     as the rules say it: {rounds}, {minutes}, {turn, of}, {rest}, {}
    ends     in a fight: {fight, round, of, when, place}, a moment in the order
    left     rounds left over from a fight that is done
    hold     {by, id}: it lasts while that one keeps that concentration
    over     {why, ...}: it does not count now, and may come back

Whether an effect is over is never counted down. It is asked, each time the
fight or a giver's concentration changes: is that moment past, is it still
held? So a turn taken back gives back what ended in it, with nothing to undo.

app/core/given.js is the same for play without this server, and
tests/test_v37_given.py gives both the same cases.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from together import Refused

MOST = 60                       # on one creature: more is a mistake or a prank
IDLE = {"Incapacitated", "Paralyzed", "Petrified", "Stunned", "Unconscious"}
ROUND_MINUTES = 0.1
FOREVER = float("inf")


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
# what counts
# --------------------------------------------------------------------------

def counting(effects) -> list:
    """Those that count now: the same one twice does not add up. The stronger
    counts, and of two alike the later."""
    best: dict = {}
    for e in effects or []:
        if isinstance(e, dict) and not e.get("over"):
            had = best.get(e.get("key"))
            if had is None or _power(e) >= _power(had):
                best[e.get("key")] = e
    return list(best.values())


def _power(e) -> tuple:
    return _whole(e.get("level")), _whole(e.get("amount"))


def hp_given(effects) -> int:
    return sum(_whole(r.get("value")) for e in counting(effects) for r in e.get("rules") or []
               if r.get("type") == "hp_max")


def keep_hp(hero, before, ended, back) -> None:
    """The maximum moved with the effects, and hit points with it. Nobody is
    healed by one that ends and comes back, and nobody dies of it."""
    more = hp_given(hero.get("effects")) - before
    if not more or not isinstance(hero.get("hp"), dict):
        return
    hp = hero["hp"] = dict(hero["hp"])
    now = _whole(hp.get("current"))
    if isinstance(hp.get("max"), (int, float)):
        hp["max"] = max(1, hp["max"] + more)
    if more > 0:
        hp["current"] = now + (sum(_whole((e.get("over") or {}).get("lost")) for e in back) if back else more)
        if now <= 0 < hp["current"]:
            hero["deathSaves"] = {"successes": 0, "failures": 0}
    else:
        top = hp["max"] if isinstance(hp.get("max"), (int, float)) else now
        hp["current"] = min(now, top)
        for e in ended:
            if any(r.get("type") == "hp_max" for r in e.get("rules") or []):
                e["over"]["lost"] = now - hp["current"]
                break


# --------------------------------------------------------------------------
# is it over?
# --------------------------------------------------------------------------

def _holds(hold, heroes, fight) -> bool | None:
    """Does the giver still keep it? None: they may yet say "I still have it"."""
    by = str(hold.get("by") or "")
    if by.startswith("hero:"):
        who = heroes(by[5:])
        spell = (who or {}).get("concentration")
    else:
        who = next((c for c in (fight or {}).get("combatants") or [] if isinstance(c, dict) and c.get("id") == by), None)
        spell = (who or {}).get("concentrating")
    if not who:
        return False
    if spell and (who.get("concentrationId") or spell) == hold.get("id"):
        return True
    last = who.get("concentrationLast") or {}
    return None if not spell and (last.get("held") or last.get("on")) == hold.get("id") else False


def settle(effects, bearer, fight, heroes, was=None, day=None, timed=True) -> tuple:
    """(effects as they are now, ended, came back). `was` is the fight before
    this change, for what was timed in one that is done. `timed` is False when
    nobody here knows the fight: it is on one screen, with no table open.
    Copies are returned."""
    out, ended, back = [], [], []
    for one in effects or []:
        if not isinstance(one, dict):
            continue
        e = copy.deepcopy(one)
        had = e.get("over")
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
        why = None
        if e.get("hold"):
            held = _holds(e["hold"], heroes, fight)
            if held is False and had and had.get("why") == "concentration":
                continue                       # nobody can take that back now
            if not held:
                why = "concentration"
        if not why and ends and (past(fight, ends) if timed else (had or {}).get("why") == "time"):
            why = "time"
        if not why and day is not None and isinstance(e.get("day"), int):
            gone = (day - e["day"]) * 1440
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


def settle_hero(hero, fight, heroes, was=None, day=None, timed=True) -> tuple:
    """(hero as they are now or None when nothing moved, lines for the Story)."""
    if not hero.get("effects"):
        return None, []
    now = dict(hero)
    bearer = f"hero:{hero.get('id')}"
    now["effects"], ended, back = settle(hero["effects"], bearer, fight, heroes, was, day, timed)
    now["effects"] = _aftermath(now["effects"], ended, back, fight, bearer)
    if now["effects"] == hero["effects"] and not ended:
        return None, []
    keep_hp(now, hp_given(hero["effects"]), ended, back)
    return now, [line("effect_ended", hero, e, why=e["over"]["why"]) for e in ended] \
        + [line("effect_back", hero, e) for e in back]


def settle_rows(rows, fight, heroes, was=None) -> dict:
    out = {}
    if not running(fight) and not (fight or {}).get("combatants"):
        return out
    here = {c.get("id") for c in fight["combatants"] if isinstance(c, dict)}
    for rid, effects in (rows or {}).items():
        if rid in here:
            now, ended, back = settle(effects, rid, fight, heroes, was)
            now = _aftermath(now, ended, back, fight, rid)
            if now:
                out[rid] = now
    return out


def _aftermath(effects, ended, back, fight, bearer) -> list:
    """What the end of one brings: after Haste comes a turn of nothing."""
    gone = {f"{e['id']}-after" for e in back}
    out = [e for e in effects if e.get("id") not in gone]
    for e in ended:
        spec = catalogue().get(e.get("after") or "")
        if spec and not any(x.get("id") == f"{e['id']}-after" for x in out):
            new = {**_from_spec(e["after"], spec, {}), "id": f"{e['id']}-after",
                   "from": e.get("from") or {}, "at": e.get("at")}
            if running(fight) and _row_at(fight, bearer) is not None:
                new["ends"] = anchor(new, fight, bearer)
            out.append(new)
    return out


def line(kind, hero, e, **more) -> dict:
    return {"type": kind, "characterId": hero.get("id"),
            "payload": {"name": e.get("name"), "from": (e.get("from") or {}).get("name"), **more}}


# --------------------------------------------------------------------------
# the list
# --------------------------------------------------------------------------

LIST = Path(__file__).resolve().parent.parent / "app" / "data" / "effects.json"
_list: dict = {}


def catalogue() -> dict:
    if not _list:
        _list.update(json.loads(LIST.read_text(encoding="utf-8"))["effects"])
    return _list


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
        if "time" in pick:
            spec = {**spec, "time": pick["time"]}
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
    for k in ("harm", "one", "after"):
        if spec.get(k):
            out[k] = spec[k]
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


def _number(low, high):
    return lambda v: isinstance(v, int) and not isinstance(v, bool) and low <= v <= high


def _words(v) -> bool:
    return isinstance(v, str) and 0 < len(v) <= 80


OWN = {
    "ac_bonus": {"value": _number(-10, 10)}, "attack_bonus": {"value": _number(-10, 10)},
    "damage_bonus": {"value": _number(-20, 20)}, "save_bonus": {"value": _number(-10, 10)},
    "check_bonus": {"value": _number(-10, 10)},
    "speed_bonus": {"value": _number(-120, 120)}, "speed_times": {"value": lambda v: v in (0, 0.5, 2)},
    "hp_max": {"value": _number(1, 200)}, "temp_hp": {"value": _number(1, 500)},
    "roll_die": {"dice": lambda v: isinstance(v, str) and bool(re.fullmatch(r"[1-4]d(4|6|8|10|12)", v)),
                 "on": _words, "less": lambda v: isinstance(v, bool)},
    "advantage_rule": {"mode": lambda v: v in ("advantage", "disadvantage"), "on": _words},
    "resistance": {"types": lambda v: isinstance(v, list) and 0 < len(v) <= 13 and all(x in DAMAGE for x in v)},
    "condition": {"condition": lambda v: v in CONDITIONS},
}
OPTIONAL = {("roll_die", "less")}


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
    if ask.get("harm") is True:
        out["harm"] = True
    if ask.get("one") is True:
        out["one"] = True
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
    if not grows:
        return None
    for c in (giver or {}).get("classes") or []:
        if isinstance(c, dict) and c.get("class") == grows["class"] and _whole(c.get("level")) >= 1:
            return _value(grows["steps"], _whole(c["level"]), None)
    return None


def build(ask, dm, giver=None) -> tuple:
    """(entry, spec) for what was asked. Only the DM may make one up, or time it."""
    if not isinstance(ask, dict):
        raise Refused("That could not be read.", 400)
    if ask.get("own") is not None:
        if not dm or not isinstance(ask["own"], dict):
            raise Refused("Only the DM makes up an effect of their own.", 403)
        entry, spec = own_effect(ask["own"]), {"targets": MOST}
    else:
        key = ask.get("key")
        spec = catalogue().get(key) if isinstance(key, str) else None
        if not spec or spec.get("hidden"):
            raise Refused("No effect has that name.", 404)
        grown = by_level(spec, giver)
        entry = _from_spec(key, spec, ask if grown is None else {**ask, "amount": grown})
    if "time" in ask or ask.get("own") is not None:
        if not dm:
            raise Refused("Only the DM says how long it lasts.", 403)
        entry["time"] = plain_time(ask.get("time"))
    return entry, spec


def lay(effects, entry) -> list:
    """Put it on. One from the same giver by the same name takes its place."""
    out = [e for e in effects or [] if not (isinstance(e, dict) and e.get("key") == entry["key"]
                                            and giver_of(e) == giver_of(entry)
                                            and (e.get("from") or {}).get("name") == entry["from"].get("name"))]
    if len(out) >= MOST:
        raise Refused("There is too much on them already. Take something off first.")
    return [*out, entry]


def lay_on_hero(hero, entry, fight) -> dict:
    now = dict(hero)
    before = hp_given(hero.get("effects"))
    entry = copy.deepcopy(entry)
    bearer = f"hero:{hero.get('id')}"
    if running(fight) and _row_at(fight, bearer) is not None:
        ends = anchor(entry, fight, bearer)
        if ends:
            entry["ends"] = ends
    now["effects"] = lay(hero.get("effects"), entry)
    keep_hp(now, before, [], [])
    for r in entry["rules"]:
        if r["type"] == "temp_hp":
            hp = now["hp"] = dict(now.get("hp") or {})
            hp["temp"] = max(_whole(hp.get("temp")), _whole(r.get("value")))
    return now


def loses_hold(hero, entry, ident) -> dict | None:
    """Held or stunned by it, they lose what they concentrate on themselves."""
    down = next((r["condition"] for r in entry["rules"]
                 if r["type"] == "condition" and r["condition"] in IDLE), None)
    if not down or not hero.get("concentration"):
        return None
    owed = hero.get("concentrationSaves") or {}
    return {**hero, "concentration": None, "concentrationId": None, "concentrationSaves": None,
            "concentrationLast": {"id": f"{ident}-c", "on": hero["concentration"], "why": "condition",
                                  "condition": down, "held": hero.get("concentrationId"),
                                  "due": owed.get("due") or [] if owed.get("on") == hero["concentration"] else []}}


def take_off(holder, eid) -> tuple:
    """(effects without it, the entry) or a refusal when it is gone already."""
    one = next((e for e in holder or [] if isinstance(e, dict) and e.get("id") == eid and not e.get("over")), None)
    if not one:
        raise Refused("That has ended already.")
    return [e for e in holder if e is not one], one


def only_ended(now, was) -> bool:
    """May a player's own page save these effects over those? Only to end some:
    what an effect does is the server's to say."""
    had = {e["id"]: e for e in was or [] if isinstance(e, dict) and e.get("id")}
    return now is None or isinstance(now, list) and len(now) <= len(was or []) and all(
        isinstance(e, dict) and had.get(e.get("id")) == e for e in now)


def for_players(rows) -> dict:
    """What the players see on somebody who is no hero: what a hero laid on
    them. What the DM did is the DM's to tell."""
    keep = ("id", "key", "name", "from", "time", "ends", "over", "harm")
    out = {}
    for rid, effects in (rows or {}).items():
        mine = [{k: e[k] for k in keep if k in e} for e in effects or []
                if isinstance(e, dict) and (e.get("from") or {}).get("hero")]
        if mine:
            out[rid] = mine
    return out
