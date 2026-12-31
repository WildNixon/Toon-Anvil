"""What a saved hero has to look like, so that every screen can open them.

A joined player saves their own hero, and the DM's app reads every hero at the
table. One `inventory: [null]`, sent by hand, stopped the DM's app before it
drew anything. So a hero whose parts are of the wrong kind is refused here, at
the door, and soundHero() in app/core/db.js leaves such parts out of one that
was saved before this was asked. The two lists are the same list, but for what
others laid on a hero (`effects`): the server writes that itself, and takes it
out of a hero a player brings.

What is missing or null is always fine. Whether a level or a score is allowed by
the rules is for others to say, but for the numbers that no hero at all can have:
impossible_in_hero().

A talk (`scenes`) and what a person of the DM's feels (`social` of an `npcs`)
are judged the same way: SCENE and SOCIAL. Their twin is soundScene() in
app/core/scenes.js, for one that was saved before this was asked.
"""
from __future__ import annotations

import math

WORD, PLAIN, ANY = "word", "plain", "any"        # text; text, a number or a yes/no; anything but null
PLAINS = {"": PLAIN}                             # an object that holds plain values only
TABLE, STEPS = "table", "steps"                  # [[level, value], ...] with a row in it; a plain value or that

# One rule of a thing or a feature: only the fields that are read as a list,
# an object or a table, since anything else of a rule is read as it comes.
RULE = {
    "value": STEPS, "max": STEPS, "count": TABLE, "byLevel": {"": [WORD]}, "options": [{}],
    "skills": [WORD], "values": [WORD], "types": [WORD], "conditions": [WORD], "abilities": [WORD], "scope": [WORD],
}

HERO = {
    "name": WORD, "story": WORD, "speed": PLAIN, "acBonus": PLAIN, "initiativeBonus": PLAIN, "exhaustion": PLAIN,
    "spellcastingAbility": PLAIN,
    "classes": [{"class": WORD, "subclass": WORD, "level": PLAIN}],
    "skills": [WORD], "expertise": [WORD], "savingThrows": [WORD], "conditions": [WORD], "feats": [ANY],
    # The commands this player keeps on the first screen of a phone, "" for a place that fills itself (app/core/commands.js).
    "pins": [WORD],
    "inventory": [{"name": WORD, "damage": WORD, "qty": PLAIN, "effects": [RULE]}],
    "customFeatures": [{"name": WORD, "text": WORD, "effects": [RULE]}],
    "hp": PLAINS, "currency": PLAINS, "abilities": PLAINS, "abilityBonuses": PLAINS, "deathSaves": PLAINS,
    "spells": {"prepared": [ANY], "known": [ANY]},
    "slotState": {}, "resourceState": {}, "toggles": {}, "choices": {},
    # What the hero is making with a tool (app/core/crafting.js), or nothing.
    "making": {"id": WORD, "tool": WORD, "name": WORD, "campaignId": WORD, "days": PLAIN, "workers": PLAIN, "done": PLAIN,
               "since": PLAIN, "paidCp": PLAIN, "item": {"name": WORD, "qty": PLAIN}},
}

# What moves a person in a talk, or puts them off, and what gives when a feeling is strong.
_MOVES = [{"id": WORD, "text": WORD, "approach": WORD, "found": PLAIN}]
_GATES = [{"id": WORD, "axis": WORD, "at": PLAIN, "text": WORD, "open": PLAIN}]
_FEELS = {k: PLAIN for k in ("int", "trust", "respect", "fear", "affection", "suspicion")}
# `social` of a person.
SOCIAL = {
    "archetype": WORD, **_FEELS, "motivations": _MOVES, "pitfalls": _MOVES, "gates": _GATES,
    "talks": [{"id": WORD, "at": WORD}],
}
# What a step of a talk can change, and so what stands in `before` too.
_STEP = {
    "interest": PLAIN, "patience": PLAIN, "helped": PLAIN, "speaker": WORD,
    "objections": [{"id": WORD, "text": WORD, "tags": [WORD], "shown": PLAIN, "answered": PLAIN}],
    "people": {"": {"name": WORD, "archetype": WORD, **_FEELS, "start": PLAIN, "motivations": _MOVES, "pitfalls": _MOVES,
                    "gates": _GATES, "reply": WORD}},
    "facts": [{"id": WORD, "kind": WORD, "text": WORD, "turn": PLAIN}],
    "claims": [{"id": WORD, "npcId": WORD, "text": WORD, "turn": PLAIN, "caught": PLAIN}],
}
# A talk (app/core/scenes.js).
SCENE = {
    "id": WORD, "campaignId": WORD, "title": WORD, "state": WORD, "after": WORD, "liveAt": WORD, "sessionId": WORD,
    "cast": [WORD], **_STEP, "flat": PLAIN, "simple": PLAIN, "showInterest": PLAIN, "rev": PLAIN,
    "tokens": [{"id": WORD, "heroId": WORD, "kind": WORD, "text": WORD, "tags": [WORD], "sessionId": WORD}],
    "heard": [{"id": WORD, "heroId": WORD, "what": WORD, "throw": WORD}],
    "turns": [{"n": PLAIN, "heroId": WORD, "token": {"id": WORD, "kind": WORD, "text": WORD}, "moveId": WORD,
               "replies": {}, "hand": {}}],
    "acts": [WORD],
    "leans": {"": {"up": [WORD], "down": [WORD], "off": [WORD], "attitude": WORD}},
    "before": _STEP, "end": {"how": WORD, "deal": PLAIN, "id": WORD},
    "due": {"people": [{"id": WORD, "by": PLAIN}], "faction": {"id": WORD, "by": PLAIN}, "rumour": WORD, "end": PLAIN,
            "secrets": [{}]},
}
# Names a browser asks every value for: one of these stops it anywhere.
NOT_NAMES = {"toString", "valueOf", "toJSON", "__proto__", "constructor", "hasOwnProperty"}
MOST = 1e9


def _is(value, kind) -> bool:
    if value is None:
        return True
    if isinstance(kind, str):
        if kind == ANY:
            return True
        if kind in (TABLE, STEPS) and isinstance(value, list):
            return bool(value) and all(isinstance(row, list) and _is(row, [PLAIN]) for row in value)
        if kind == TABLE:
            return False
        if isinstance(value, str):
            return True
        return kind in (PLAIN, STEPS) and isinstance(value, (bool, int, float)) and abs(value) <= MOST
    if isinstance(kind, list):
        return isinstance(value, list) and all(v is not None and _is(v, kind[0]) for v in value)
    if not isinstance(value, dict):
        return False
    if "" in kind:
        return all(_is(v, kind[""]) for v in value.values())
    return all(_is(value.get(k), k_kind) for k, k_kind in kind.items())


def wrong_in(record: dict, kinds: dict, keys=None) -> str | None:
    """The first field that cannot be, or None. `keys`: only those are new."""
    for key in (kinds if keys is None else [k for k in keys if k in kinds]):
        if not _is(record.get(key), kinds[key]):
            return key
    # Walked with a list of its own: how deep it goes is up to whoever sent it.
    left = [record.get(k) for k in keys] if keys is not None else [record]
    while left:
        here = left.pop()
        if isinstance(here, dict):
            for name in here:
                if name in NOT_NAMES:
                    return name
            left.extend(here.values())
        elif isinstance(here, list):
            left.extend(here)
    return None


def _hit_points(n) -> bool:
    if isinstance(n, str):
        try:
            return not n.strip() or math.isfinite(float(n))
        except ValueError:
            return False
    return n is None or isinstance(n, (int, float))


def wrong_in_fight(fight: dict) -> str | None:
    """What of a fight could not be read again, or None. A player's phone is sent
    it row by row, and with one that is no row it is sent nothing at all."""
    rows, timers = fight.get("combatants"), fight.get("timers")
    if rows is not None and not (isinstance(rows, list) and all(
            isinstance(c, dict) and not isinstance(c.get("id"), (list, dict))
            and _hit_points(c.get("hp")) and _hit_points(c.get("hpMax")) for c in rows)):
        return "combatants"
    return None if timers is None or isinstance(timers, list) else "timers"


def wrong_in_hero(hero: dict, keys=None) -> str | None:
    return wrong_in(hero, HERO, keys)


ABILITIES = ("str", "dex", "con", "int", "wis", "cha")


def _level(row: dict) -> float | None:
    """A class's level as the app reads it, which takes "5" for 5."""
    try:
        return float(row.get("level"))
    except (TypeError, ValueError, OverflowError):
        return None


def impossible_in_hero(hero: dict, keys=None, was: dict | None = None) -> str | None:
    """What no hero can have, in words, or None. A backup with such a hero could
    not be read back (heroProblems() in app/core/transfer.js, and the bounds are
    the same). Asked of a hero whose kinds are right. `keys`: only those are new.

    `was` is the hero as saved: one from before this was asked still takes a hit,
    and is put right one number at a time."""
    new = hero if keys is None else {k: hero.get(k) for k in keys}
    was = was if isinstance(was, dict) else {}

    def rows(of) -> list:
        return [c for c in of.get("classes") or [] if isinstance(c, dict)] if isinstance(of.get("classes"), list) else []

    def total(of) -> float:
        return sum(n for n in (_level(c) for c in rows(of)) if n is not None)

    had = [c.get("level") for c in rows(was)]
    for c in rows(new):
        n = _level(c)
        if c.get("level") is not None and c["level"] not in had and (n is None or not 1 <= n <= 20 or n != int(n)):
            return f"{c.get('class') or 'class'} level is {str(c['level'])[:20]}, not 1 to 20"
    if total(new) > max(20, total(was)):
        return f"levels add up to {int(total(new))}, and 20 is the most"
    for field in ("abilities", "hp", "currency"):
        old = was.get(field) if isinstance(was.get(field), dict) else {}
        for k, v in (new.get(field) or {}).items():
            if v is None or isinstance(v, bool) or v == old.get(k):
                continue
            if field != "abilities" and isinstance(v, str):
                return f"{field} ({k[:20]}) is not a number"
            if field == "abilities" and k in ABILITIES and (isinstance(v, str) or not 1 <= v <= 30):
                return f"{k.upper()} is {str(v)[:20]}, not 1 to 30"
    return None


def wrong_in_social(person: dict, keys=None) -> str | None:
    """The first field of a person's `social` that cannot be, or None."""
    social = person.get("social")
    if social is None or keys is not None and "social" not in keys:
        return None
    return wrong_in(social, SOCIAL) if isinstance(social, dict) else "kind"
