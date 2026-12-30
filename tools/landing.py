"""A save that is applied: the fight, every sheet it hurts and the Story, as one act.

The DM's screen used to save the fight, then one hero after the other, then
each line. A page loaded again in between had closed the save and left a hero
unhurt. Now it asks once, and serve.py asks here while it holds the write lock:
is everything still as that screen believed, and what is to be written?
together.py then writes all of it or none.

Who takes what is the screen's sum, as ever (core/fight.js): the DM may write
any hero and the fight by hand too. What is held here is the shape, that no
hero is made or written over unseen, and which lines this door may write.
"""
from __future__ import annotations

import re

import giving
import shape
import table
from together import ID as ACT
from together import Refused

HEROES_MOST, LINES_MOST = 40, 200
LINE_ID = re.compile(r"e-[0-9]{16}\Z", re.ASCII)            # uid() in app/core/events.js
# What applyCall() in app/modes/dm/runner.js writes, and no more.
LINES = {"damage_dealt", "damage_taken", "downed", "kill", "concentration_broken", "condition_gained", "journal"}
LINE_KEYS = ("id", "ts", "type", "cat", "v", "characterId", "campaignId", "sessionId", "fightId", "actor", "summary", "tags", "unmet", "payload")
LAY_KEYS = {"act", "key", "by", "level", "to", "held", "fight"}
MOVED = "somebody changed that a moment ago"


def _part(part) -> bool:
    """{record, changed, was}: what is saved, which fields of it are new, and what they were."""
    return isinstance(part, dict) and isinstance(part.get("record"), dict) and isinstance(part.get("was"), dict) \
        and isinstance(part.get("changed"), list) and all(isinstance(k, str) for k in part["changed"])


def _line(ln) -> bool:
    return isinstance(ln, dict) and isinstance(ln.get("type"), str) and ln["type"] in LINES and "for" not in ln and isinstance(ln.get("payload"), dict) \
        and isinstance(ln.get("id"), str) and bool(LINE_ID.match(ln["id"])) and isinstance(ln.get("ts"), str)


def _laid(stored: dict, part: dict) -> dict | None:
    """The record with what is new in it, or None when somebody else was first."""
    if any(stored.get(k) != part["was"].get(k) for k in part["changed"]):
        return None
    out = {k: v for k, v in stored.items() if k not in part["changed"]}
    return {**out, **{k: part["record"][k] for k in part["changed"] if k in part["record"]}}


def spell_of(ask: dict, ident: str) -> dict | None:
    """The spell that comes with the blow on whoever failed, or None: what
    /api/give is asked, with `held`, the name its caster must still concentrate on.
    Its `act` was written by a phone. One that is no name is a spell that is not laid, and no reason to stop the blow."""
    lay = ask.get("lay")
    if lay is None:
        return None
    act = lay.get("act") if isinstance(lay, dict) else None
    if not isinstance(act, str) or not ACT.match(act) or act.lower().startswith("settle-") or act.lower() == ident.lower() or set(lay) - LAY_KEYS \
            or not isinstance(lay.get("to"), list) or not isinstance(lay.get("held"), (str, type(None))) or not isinstance(lay.get("by"), str):
        raise Refused("That is not a spell to lay.", 400)
    return lay


def land(ask: dict, fight: dict | None, hero_of, seated: bool) -> tuple:
    """(records, lines, answer) of one press of Apply, or Refused. `hero_of(id)`
    is the hero as saved, None, or giving.UNREAD."""
    heroes, lines, row = ask.get("heroes"), ask.get("lines"), ask.get("fight")
    if not isinstance(heroes, list) or len(heroes) > HEROES_MOST or not isinstance(lines, list) or len(lines) > LINES_MOST \
            or not all(_part(h) and isinstance(h.get("id"), str) for h in heroes) or len({h["id"] for h in heroes}) < len(heroes) \
            or not all(map(_line, lines)) or (row is not None) != seated or seated and not _part(row):
        raise Refused("That is not a save to apply.", 400)
    kept = {h["id"]: None if h["id"].lower() in table.NO_HERO else hero_of(h["id"]) for h in heroes}
    # The screen asks again without these. They stay in the save.
    if lost := [hid for hid, hero in kept.items() if hero is None or hero is giving.UNREAD]:
        raise Refused("Not every sheet could be read. Nothing was applied.", lost=lost)
    now, records, moved = {}, {}, {}
    if seated:
        now["fight"] = _laid(fight, row) if fight else None
        if now["fight"] is None:
            moved["fight"] = fight
        elif wrong := shape.wrong_in_fight(now["fight"]):
            raise Refused(f"not saved: the fight's {wrong} cannot be read", 400)
        else:
            # What lies on the rows is the server's to write: see do_PUT.
            laid = {k: v for k, v in now["fight"].items() if k not in ("effects", "givers")}
            if rows := giving.settle_rows(fight.get("effects"), laid, hero_of, fight):
                laid = giving.stop_rows({**laid, "effects": rows})
            records[("encounters", "current")] = laid
    for h in heroes:
        hid, was = h["id"], kept[h["id"]]
        after = _laid(was, h)
        if after is None:
            moved.setdefault("heroes", {})[hid] = was
            continue
        if wrong := shape.wrong_in_hero(after, h["changed"]):
            raise Refused(f"not saved: the hero's {wrong} cannot be read", 400)
        if wrong := shape.impossible_in_hero(after, h["changed"], was):
            raise Refused(f"not saved: the hero's {wrong}", 400)
        records[("characters", hid)] = after
    if moved:
        raise Refused(MOVED, moved=moved)
    return records, [{k: ln[k] for k in LINE_KEYS if k in ln} for ln in lines], {"ok": True, "heroes": list(kept)}
