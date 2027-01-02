"""The table: profiles, join codes, tokens, and who may write what.

WHAT THIS IS, AND WHAT IT IS NOT
--------------------------------
A join code stops somebody on the same wifi from wandering into your game by
accident. It is NOT authentication. Anyone determined who is already on your
network can watch traffic, and nothing here is encrypted. This is a tool for a
table in a room, on a network you trust - and the UI says so in those words
rather than implying a security property the design does not have.

What it DOES guarantee is that the rules below are enforced by the server. A
player's browser can ask for anything it likes; hiding a button proves nothing.
Every mutating request is checked here.

STATE
-----
data/table.json, gitignored, holding the code, the profiles, and one token per
joined browser. Deleting the file ends the table and revokes every token.
"""
from __future__ import annotations

import base64
import errno
import functools
import hashlib
import json
import math
import os
import re
import secrets
import threading
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote_to_bytes

ROOT = Path(__file__).resolve().parent.parent
TABLE = ROOT / "data" / "table.json"

_lock = threading.Lock()
_files = threading.Lock()    # taken last and held least: see patiently()


class FileBusy(PermissionError):
    """Another program or request held a file for too long to change it."""


def patiently(act, *args):
    """Read a record, or replace, rename or remove one, without a collision.

    Windows refuses the last three while the file is open. Inside this server
    the short lock keeps them apart: it is held for one read or one swap,
    never while a reply is sent. Asking again covers whatever else may hold
    the file, a virus scanner or a backup, for about half a second. Longer
    than that is a failure, and it says so.
    """
    for wait in (.01, .02, .04, .08, .15, .2, None):
        try:
            with _files:
                return act(*args)
        except PermissionError as err:
            if wait is None:
                raise FileBusy(f"{err.strerror or err}: the file is in use") from err
            time.sleep(wait)


class NotPlain(ValueError):
    """JSON that parses here and breaks a browser, or a disk."""


def _finite(raw):
    value = float(raw)
    if value in (float("inf"), float("-inf")):
        raise NotPlain(raw)
    return value


def _never(raw):
    raise NotPlain(raw)


_PLAIN = json.JSONDecoder(parse_constant=_never, parse_float=_finite)


def plain_json(text: str):
    """Parse JSON, refusing what no browser could read back.

    Python accepts NaN and 1e999 and writes them out again, and JSON.parse
    does not: one such number in one hero stopped the app for everybody. Half
    an emoji parses too, and then cannot be written as UTF-8.
    """
    out = _PLAIN.decode(text)
    if "\\ud" in text.lower():
        json.dumps(out, ensure_ascii=False).encode("utf-8")
    return out


class Damaged(ValueError):
    """A saved file that is there and cannot be used: cut short, zeros, not ours."""


def read_record(path: Path) -> dict:
    """The one way a saved record is read. Damaged for any bad content at all,
    so a reader has one thing to catch and one file harms only itself."""
    try:
        data = plain_json(patiently(path.read_text, "utf-8"))
    except (ValueError, RecursionError) as err:        # bad UTF-8 is a ValueError
        raise Damaged(path.name) from err
    if not isinstance(data, dict):
        raise Damaged(path.name)
    return data


def write_whole(path: Path, text: str, sync: bool = True) -> None:
    """The one way a saved record is written: beside it first, then swapped in.

    `sync` puts the words on the disk before the swap. Without it a power cut
    can keep the swap and lose the words, which leaves a file of zeros.
    """
    tmp = path.with_name(path.name + ".tmp")
    try:
        with tmp.open("w", encoding="utf-8") as fh:
            fh.write(text)
            if sync:
                fh.flush()
                try:
                    os.fsync(fh.fileno())
                except OSError as err:
                    if err.errno not in (errno.EINVAL, errno.ENOTSUP):
                        raise            # a full disk may only say so here
        if sync:
            patiently(tmp.replace, path)
        else:
            tmp.replace(path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def set_aside(path: Path, folder: Path) -> Path:
    """Move a damaged file out of the way. Never deleted: somebody may be able
    to read what we cannot."""
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    to = folder / f"{stamp}-{path.parent.name}-{path.name}"
    patiently(path.replace, to)
    return to


# Deliberately short and readable aloud: a DM says this across a table.
# No vowels that turn into words, no 0/O or 1/I confusion.
CODE_ALPHABET = "ACDEFHJKLMNPRTUVWXY34679"
CODE_WORD = "ANVIL"


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _blank() -> dict:
    return {"open": False, "code": None, "createdAt": None,
            "profiles": {}, "tokens": {}, "forgeOpen": False, "grants": {},
            # The lobby latch. False while everyone is still gathering,
            # True once the DM says go - which is what lets five phones
            # leave the queue together instead of one at a time.
            "started": False,
            # What the room is playing. Before this, "which campaign" was a
            # per-browser answer (an active flag plus localStorage), so the
            # session itself never knew - and the queue could not tell a
            # player what they were queueing for. Id and display name ONLY:
            # everything else about a campaign stays behind redact_campaign.
            "campaignId": None, "campaignName": None}


def read() -> dict:
    """The table as it stands. One that cannot be read is closed AND says
    `damaged`: serve.py lets only this computer in until the DM hosts again."""
    if not TABLE.exists():
        return _blank()
    try:
        data = {**_blank(), **read_record(TABLE)}
        if all(isinstance(data[k], dict) for k in ("profiles", "tokens", "grants")):
            return data
    except FileNotFoundError:
        return _blank()
    except (Damaged, OSError):
        pass
    return dict(_blank(), damaged=True)


def _write(data: dict) -> None:
    TABLE.parent.mkdir(parents=True, exist_ok=True)
    # Swapped in whole, so nobody reads half a table and thinks it is closed.
    write_whole(TABLE, json.dumps(data, ensure_ascii=False, indent=1))


def _replace_table(data: dict) -> None:
    """A new table, or none. A damaged one is kept to one side, not written over."""
    if read().get("damaged"):
        set_aside(TABLE, TABLE.parent / "copies" / "damaged")
    _write(data)


def new_code() -> str:
    return f"{CODE_WORD}-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))


def normalise_code(raw: str) -> str:
    """Accept 'anvil 4471', 'ANVIL-4471', '4471' - people retype these."""
    s = re.sub(r"[^A-Za-z0-9]", "", str(raw or "")).upper()
    if s.startswith(CODE_WORD):
        s = s[len(CODE_WORD):]
    return f"{CODE_WORD}-{s}"


# --------------------------------------------------------------------------
# lifecycle
# --------------------------------------------------------------------------

def _stays(data: dict) -> dict:
    """What the DM has set for the players once, for this evening and the next."""
    return {"trading": trading_way(data), **{k: False for k in ("giving", "words") if data.get(k) is False}}


def session_now(data: dict) -> str | None:
    """The session that an open table is in the middle of. None before the
    first thing of the evening is on the record, whatever was played last."""
    try:
        idle = time.time() - (TABLE.parent / "events.jsonl").stat().st_mtime
    except OSError:
        return None
    return data.get("sessionId") if idle <= SESSION_GAP and not data.get("sessionOver") else None


def _evening(data: dict, campaign=...) -> dict | None:
    """What a table that is closed or replaced hands to the next one: opened
    again the same evening, for the same campaign, it is the same session."""
    if data.get("open"):
        now = session_now(data)
        was = {"sessionId": now, "campaignId": data.get("campaignId"), "at": time.time()} if now else None
    else:
        was = data.get("evening")
    if not isinstance(was, dict) or not isinstance(was.get("sessionId"), str) or not isinstance(was.get("at"), (int, float)) \
            or time.time() - was["at"] > SESSION_GAP or campaign not in (..., was.get("campaignId")):
        return None
    return was


def open_table(dm_name: str = "DM", campaign_id: str | None = None,
               campaign_name: str | None = None) -> dict:
    """Start a table. Returns the code and the DM's own token.

    The campaign is optional on purpose: a pickup one-shot with forged
    pregens is a first-class way to play, not a degraded one.
    """
    with _lock:
        evening = _evening(read(), campaign_id or None)
        data = {**_blank(), **_stays(read())}
        if evening:
            data["sessionId"] = evening["sessionId"]
        data["open"] = True
        data["code"] = new_code()
        data["campaignId"] = campaign_id or None
        data["campaignName"] = (str(campaign_name).strip()[:80] or None) \
            if campaign_name else None
        # Session zero starts with the forge open: players make and rebuild
        # their characters freely until the DM closes it for the campaign.
        data["forgeOpen"] = True
        # UTC with its offset, like every event's ts. A bare local wall clock
        # was read by each phone in the PHONE's zone, so the dice rail scoped
        # tonight's rolls against the wrong hour (RAIL-1).
        # To the millisecond, as the time of a check is: a call belongs to the
        # table that was open then, and one made in the second before this one
        # opened is not this table's.
        data["createdAt"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        dm_id = "p-dm"
        data["profiles"][dm_id] = {
            "id": dm_id, "name": dm_name or "DM", "role": "dm",
            "colour": "#b84a16", "characterIds": [],
        }
        token = secrets.token_urlsafe(24)
        data["tokens"][token] = {"profileId": dm_id, "joinedAt": data["createdAt"]}
        _replace_table(data)
        return {"ok": True, "code": data["code"], "token": token,
                "profile": data["profiles"][dm_id]}


def close_table() -> dict:
    """End it. Every token stops working immediately."""
    with _lock:
        evening = _evening(read())
        _replace_table({**_blank(), **_stays(read()), **({"evening": evening} if evening else {})})
    return {"ok": True, "closed": True}


def held_path(campaign_id: str | None) -> Path:
    """Where the fight waits that was on when the table closed for the night. It is no record of any kind, so no seat can ask for it."""
    return TABLE.parent / "held-fights" / f"{campaign_id or 'no-campaign'}.json"


def held_fight(campaign_id: str | None) -> dict | None:
    """What the DM reads of that fight: its name, its round, how many foes stand."""
    try:
        fight = read_record(held_path(campaign_id))
    except (Damaged, OSError):
        return None
    if not isinstance(fight, dict):
        return None
    rows = [c for c in fight.get("combatants") or [] if isinstance(c, dict)]
    return {"id": fight.get("fightId"), "name": str(fight.get("name") or "")[:120], "round": fight.get("round") or 1,
            "foes": sum(1 for c in rows if c.get("side") == "enemy" and (c.get("hp") or 0) > 0)}


def forget_evening(campaign_id: str) -> None:
    """That campaign was deleted: the next table does not go on with its session."""
    with _lock:
        data = read()
        was = data.get("evening")
        if not data.get("open") and isinstance(was, dict) and was.get("campaignId") == campaign_id:
            _replace_table({k: v for k, v in data.items() if k != "evening"})


def dms_name(name) -> bool:
    """Does this name say "the DM"? In the Story and the trade log, and on the
    other phones, those words are the DM, so no player goes by them."""
    plain = unicodedata.normalize("NFKC", str(name or "")).casefold()
    return re.sub(r"[\W_]+", "", plain) in ("dm", "thedm", "dungeonmaster", "thedungeonmaster")


def join(code: str, name: str) -> dict:
    """Join with a code. Returns a token bound to a NEW player profile.

    This used to accept a profile_id and hand back a token bound to it if
    the id existed. That was a back door with the lid off: "p-dm" always
    exists (open_table creates it below), so one POST carrying the code
    everybody at the table can already see returned a token with
    role="dm" - the forge, the grants, close, monster hit points, secret
    clocks, faction agendas, prepared encounters, the shelf. Measured, not
    theorised. Naming a profile is not proof you are its owner; the token
    is, and a browser that still holds one never calls join at all.

    So the code buys a seat, and only ever a player's seat. The DM's seat
    comes from open_table(), which is loopback-only - physical access to
    the machine is the anchor, exactly as it was before. Nothing in app/
    ever sent profile_id (session.js defaults it to null), so no honest
    client notices this is gone.
    """
    with _lock:
        data = read()
        if not data.get("open"):
            return {"ok": False, "error": "no table is open. Ask the DM to start one."}
        if normalise_code(code) != data.get("code"):
            # Deliberately vague: confirming which half was wrong helps guessing.
            return {"ok": False, "error": "that code does not match."}

        clean = (name or "Player").strip()[:40] or "Player"
        if dms_name(clean):
            return {"ok": False, "error": "that is what the DM is called here. Join under your own name."}
        pid = f"p-{re.sub(r'[^a-z0-9]+', '-', clean.lower()).strip('-') or 'player'}"
        # Nor the seat of somebody who has left: an old hero may name it as its
        # owner, and the next Kim is not always the same Kim.
        # Nor one that means something else: EVERYBODY is what all may read.
        used, first, n = {*data["profiles"], *data.get("left", []), EVERYBODY["id"], "p-dm"}, pid, 1
        while pid in used:
            n += 1
            pid = f"{first}-{n}"
        prof = {"id": pid, "name": clean, "role": "player",
                "colour": None, "characterIds": []}
        data["profiles"][pid] = prof

        token = secrets.token_urlsafe(24)
        data["tokens"][token] = {"profileId": prof["id"],
                                 "joinedAt": _stamp()}
        _write(data)
        return {"ok": True, "token": token, "profile": prof}


def revoke(token: str) -> dict:
    """Leave the table. A player's seat goes with them, and so frees the hero.

    A token is the only way into a seat and joining always makes a new one, so
    a seat without its token was a ghost: "Kim is already playing that
    character" was said to Kim. The DM's seat stays, because it is the table's.
    """
    with _lock:
        data = read()
        gone = _leave(data, token)
        if gone:
            _write(data)
        return {"ok": True, "revoked": gone}


def _leave(data: dict, token: str | None) -> bool:
    entry = data["tokens"].pop(token, None)
    if entry is None:
        return False
    pid = entry.get("profileId")
    prof = data["profiles"].get(pid) or {}
    if prof.get("role") == "player" and not any(t.get("profileId") == pid for t in data["tokens"].values()):
        _unseat(data, pid)
    return True


def reseat(token: str | None) -> dict:
    """The DM's own seat once more, for a browser that lost it.

    The seat is a token in one browser. In another one, or after its storage was
    cleared, the DM was a player at their own table, and only closing it, which
    takes the seat of everybody, led back. serve.py asks for the same as
    open_table() does: the machine that runs the server. Nobody else's seat
    changes, and a DM's page that is still open goes on. A player's seat this
    browser had is given up, with its hero.
    """
    with _lock:
        data = read()
        if not data.get("open"):
            return {"ok": False, "error": "no table is open"}
        was = whoami(token)
        if was and was.get("role") == "dm":
            return {"ok": True, "token": token, "profile": was}
        _leave(data, token)
        prof = next((p for p in data["profiles"].values() if p.get("role") == "dm"), None)
        if prof is None:
            return {"ok": False, "error": "this table has no DM's seat. Close it and open it again."}
        new = secrets.token_urlsafe(24)
        data["tokens"][new] = {"profileId": prof["id"], "joinedAt": _stamp()}
        _write(data)
        return {"ok": True, "token": new, "profile": prof}


def _unseat(data: dict, pid: str) -> None:
    """A player's seat goes, with every token of it. Their hero is free, and kept."""
    data["tokens"] = {t: e for t, e in data["tokens"].items() if e.get("profileId") != pid}
    data["profiles"].pop(pid, None)
    data["left"] = [*data.get("left", []), pid][-200:]
    _mend_asks(data)


def _mend_asks(data: dict) -> None:
    """One that asks for nothing any more goes, or it would ask again the day the hero changes hands."""
    if data.get("asks"):
        data["asks"] = asks(data)


def free_seat(pid) -> dict:
    """The DM takes the seat of who has gone home, or whose phone is broken."""
    with _lock:
        data = read()
        prof = data["profiles"].get(pid) if isinstance(pid, str) else None
        if not prof or prof.get("role") != "player":
            return {"ok": False, "error": "that seat is not there any more."}
        _unseat(data, pid)
        _write(data)
        return {"ok": True, "freed": pid, "heroes": prof.get("characterIds") or []}


def _holder(data: dict, cid: str) -> dict | None:
    return next((p for p in data["profiles"].values() if cid in (p.get("characterIds") or [])), None)


def asks(data: dict) -> dict:
    """{seat: hero}: who asks the DM for a hero that another player holds. One
    that was settled in another way meanwhile asks for nothing."""
    out = {}
    for pid, cid in (data.get("asks") or {}).items():
        by = _holder(data, cid)
        if pid in data["profiles"] and by and by["id"] != pid:
            out[pid] = cid
    return out


def ask_for(pid: str, cid: str | None) -> dict:
    """"That is my hero", from a player who sits on another phone now. The DM says
    yes or no. None takes it back."""
    with _lock:
        data = read()
        now = asks(data)
        now.pop(pid, None)
        if cid is not None:
            by = _holder(data, cid)
            if not by or by["id"] == pid:
                return {"ok": False, "error": "nobody else holds that hero now."}
            if by.get("role") == "dm":
                return {"ok": False, "error": "the DM plays that hero."}
            now[pid] = cid
        data["asks"] = now
        _write(data)
        return {"ok": True, "asked": cid}


def asked(pid, cid) -> dict | None:
    """Who holds the hero that this seat asks for, or None when it does not ask for it."""
    data = read()
    return _holder(data, cid) if isinstance(pid, str) and isinstance(cid, str) and asks(data).get(pid) == cid else None


def settle_ask(pid: str, old: str | None) -> None:
    """Answered. The seat it was taken from goes too when it has the same name and
    no hero left: it is the seat of the phone that is not there any more."""
    with _lock:
        data = read()
        data["asks"] = {k: v for k, v in asks(data).items() if k != pid}
        was, now = data["profiles"].get(old or ""), data["profiles"].get(pid)
        if was and now and was.get("role") == "player" and not was.get("characterIds") \
                and was["name"].casefold() == now["name"].casefold():
            _unseat(data, was["id"])
        _write(data)


def whoami(token: str | None) -> dict | None:
    """The profile behind a token, or None."""
    if not token:
        return None
    data = read()
    if not data.get("open"):
        return None
    entry = data["tokens"].get(token)
    if not entry:
        return None
    return data["profiles"].get(entry["profileId"])


def seat_of(who) -> dict | None:
    """The seat somebody has, for the DM who looks at the game as they do.

    `who` is a player's seat, or a hero: then it is the seat that plays the
    hero. A hero nobody plays yet gets the seat its player would have, and so
    does every hero while no table is open. Never the DM's own seat.
    """
    if not isinstance(who, str):
        return None
    if who == EVERYBODY["id"]:
        return dict(EVERYBODY)
    data = read()
    seats = data["profiles"] if data.get("open") else {}
    players = [p for p in seats.values() if p.get("role") == "player"]
    for p in players:
        if p["id"] == who or who in (p.get("characterIds") or []):
            return p
    if who in seats:
        return None
    hero = _read_by_id("characters", who)
    if hero is None:
        return None
    return next((p for p in players if p["id"] == hero.get("ownerId")), None) or {
        "id": f"as-{who}", "name": str(hero.get("name") or "A player"), "role": "player",
        "colour": None, "characterIds": [who]}


def status(token: str | None = None, seat: dict | None = None) -> dict:
    """Safe to hand to a browser: never includes the code or any token.

    `seat` is one from seat_of(), in place of the token's. One that nobody has
    yet is at the table, and with no table open it sees one that is."""
    data = read()
    me = seat or whoami(token)
    if seat and seat["id"] not in data["profiles"]:
        data["profiles"] = {**data["profiles"], seat["id"]: seat}
        if not data.get("open"):
            data.update(open=True, started=True)
    grants = data.get("grants", {}) or {}
    if me and me.get("role") == "dm":
        visible_grants = dict(grants)
    elif me:
        mine = set(me.get("characterIds", []))
        visible_grants = {k: v for k, v in grants.items() if k in mine}
    else:
        visible_grants = {}
    return {
        "open": bool(data.get("open")),
        "createdAt": data.get("createdAt"),
        # This server takes the lines of a check (CHECKS). A screen asks the
        # phones only when it reads this, so an older server is never sent one.
        "checks": True,
        # The whole gate is visible state: a player's Build appears and
        # disappears off these two fields.
        "forgeOpen": bool(data.get("forgeOpen")),
        "giving": data.get("giving") is not False,
        "words": data.get("words") is not False,
        "trading": trading_way(data),
        # Public, like forgeOpen: every seat's lobby watches this to know
        # when to stop waiting. It is not a secret and it is not a permission.
        "started": bool(data.get("started")),
        "paused": bool(data.get("open") and data.get("started") and data.get("paused")),
        # For every seat: the queue tells them what the room is playing.
        # Nobody without one learns it, and the id is made of the name.
        # The rest of the campaign record never rides the table status.
        "campaignId": data.get("campaignId") if me else None,
        # As it is called now: it may have another name since the table opened.
        "campaignName": (_campaign_name(data.get("campaignId")) or data.get("campaignName")) if me else None,
        # Which rules this table plays by, for a phone to say which it has. None: as the app plays.
        # The screens play by the campaign that is marked, also when the table was opened with another.
        "rules": _shown(data.get("open") and campaign_marked() or data.get("campaignId"))[1],
        "grants": visible_grants,
        # For the DM, who is told when a recap opens (app/core/recap.js).
        **({"sessionId": session_now(data), "heldFight": held_fight(campaign_marked() or data.get("campaignId"))} if me and me.get("role") == "dm" else {}),
        # With no table open, the session that goes on if the same campaign is
        # opened again now. Whoever is not at this computer reads no such status.
        **({"sessionId": (_evening(data) or {}).get("sessionId")} if not data.get("open") else {}),
        # A player who asks for the hero another phone holds: the DM reads who, and each player their own.
        **({"asks": [{"seat": p, "hero": c} for p, c in asks(data).items()]} if me and me.get("role") == "dm"
           else {"asked": asks(data).get(me["id"])} if me else {}),
        "me": me,
        "profiles": [
            {"id": p["id"], "name": p["name"], "role": p["role"],
             "colour": p.get("colour"), "characterIds": p.get("characterIds", [])}
            for p in data.get("profiles", {}).values()
        ],
        "playerCount": sum(1 for p in data.get("profiles", {}).values()
                           if p["role"] == "player"),
    }


def set_owner(profile_id: str, character_id: str, force: bool = False) -> dict:
    """Bind a character to a profile. A claimed character is not up for grabs.

    Claiming used to be unconditional, which meant a seated player could
    POST somebody else's character id and be granted write access to their
    sheet - may_write() reports is_mine for BOTH profiles once both list
    the id. Proven: Alice claims her hero, Bob claims the same hero, Bob
    PUTs over it, and the file on disk comes back named after Bob.

    The same gap made the honest case racy - two phones tapping the same
    pregen in the claim strip both "succeeded", and the party quietly had
    one character with two owners.

    `force` is the DM's override, because handing a character to another
    player is a real thing a DM does mid-campaign. serve.py passes it only
    when the token's role is dm.
    """
    with _lock:
        data = read()
        profiles = data.get("profiles", {})
        prof = profiles.get(profile_id)
        if not prof:
            return {"ok": False, "error": "no such profile"}

        holder = next((p for p in profiles.values()
                       if p["id"] != profile_id
                       and character_id in (p.get("characterIds") or [])), None)
        if holder and not force:
            return {"ok": False,
                    "error": f"{holder['name']} is already playing that character."}
        if holder and force:
            # A handover, not a copy: one character has one player.
            holder["characterIds"] = [c for c in holder["characterIds"]
                                      if c != character_id]

        ids = set(prof.get("characterIds", []))
        ids.add(character_id)
        prof["characterIds"] = sorted(ids)
        _mend_asks(data)
        _write(data)
        return {"ok": True, "profile": prof}


def restyle_profile(profile_id: str, patch: dict) -> dict:
    """Carry a profile's COSMETIC fields into the table record.

    The kind file under data/profiles/ is the shelf copy; this record is
    what status() hands every seat. Only name and colour cross - role and
    character bindings are the server's own, whatever a payload claims.
    """
    with _lock:
        data = read()
        prof = data.get("profiles", {}).get(profile_id)
        if not prof:
            return {"ok": False, "error": "no such profile"}
        if isinstance(patch.get("name"), str) and patch["name"].strip() \
                and (prof.get("role") == "dm" or not dms_name(patch["name"].strip()[:40])):
            prof["name"] = patch["name"].strip()[:40]
        colour = patch.get("colour")
        if colour is None or (isinstance(colour, str)
                              and re.fullmatch(r"#[0-9a-fA-F]{6}", colour)):
            prof["colour"] = colour
        _write(data)
        return {"ok": True, "profile": prof}


# --------------------------------------------------------------------------
# the forge and the grants
# --------------------------------------------------------------------------

def total_level(record: dict | None) -> int:
    """A character's total level: the sum across classes. 0 for anything odd."""
    if not isinstance(record, dict):
        return 0
    total = 0
    for c in record.get("classes") or []:
        if isinstance(c, dict):
            try:
                total += int(c.get("level") or 0)
            except (TypeError, ValueError):
                pass
    return total


def odd_level(record: dict | None) -> bool:
    """A level that is not a whole number from 1 to 20.

    total_level() reads those as nothing, which let "20.5" through a grant for
    level 4, and a -16 beside a 20 count as 4.
    """
    classes = record.get("classes") if isinstance(record, dict) else None
    if not isinstance(classes, (list, type(None))):
        return True
    return any(not isinstance(c, dict) or isinstance(c.get("level"), bool)
               or not isinstance(c.get("level"), (int, float))
               or c["level"] != int(c["level"]) or not 1 <= c["level"] <= 20
               for c in classes or [])


def set_forge(open_: bool) -> dict:
    """Open or close the forge. While open, players create and rebuild."""
    with _lock:
        data = read()
        if not data.get("open"):
            return {"ok": False, "error": "no table is open"}
        data["forgeOpen"] = bool(open_)
        _write(data)
        return {"ok": True, "forgeOpen": data["forgeOpen"]}


def set_giving(open_: bool) -> dict:
    """May players lay effects on each other's heroes? The DM always may.
    The word stays for the next evening, as the one on trading does."""
    with _lock:
        data = read()
        if not data.get("open"):
            return {"ok": False, "error": "no table is open"}
        data["giving"] = bool(open_)
        _write(data)
        return {"ok": True, "giving": data["giving"]}


def set_words(open_: bool) -> dict:
    """May players send each other words that only the two of them read?
    A word to the DM, and one from the DM, always goes."""
    with _lock:
        data = read()
        if not data.get("open"):
            return {"ok": False, "error": "no table is open"}
        data["words"] = bool(open_)
        _write(data)
        return {"ok": True, "words": data["words"]}


def trading_way(data: dict) -> str:
    """How heroes trade at this table: "approve", "free" or "off"."""
    return data["trading"] if data.get("trading") in ("free", "off") else "approve"


def set_trading(how) -> dict:
    """The DM's word stays for the next evening, when the table is a new one."""
    with _lock:
        data = read()
        if not data.get("open"):
            return {"ok": False, "error": "no table is open"}
        if how not in ("approve", "free", "off"):
            return {"ok": False, "error": "that is not one of the three ways"}
        data["trading"] = how
        _write(data)
        return {"ok": True, "trading": how}


def set_started(started: bool) -> dict:
    """Begin the session, or send everyone back to the lobby.

    Separate from `open`: a table can be open for ten minutes while people
    pick characters and argue about names. Starting is the moment the DM
    says go, and it is what every seat is waiting on.
    """
    with _lock:
        data = read()
        if not data.get("open"):
            return {"ok": False, "error": "no table is open"}
        data["started"] = bool(started)
        data["paused"] = False
        _write(data)
        return {"ok": True, "started": data["started"]}


def set_paused(paused: bool) -> dict:
    """The DM says "one moment", and every seat reads it. Nothing else changes:
    the fight, whose turn it is and what runs out stay as they are."""
    with _lock:
        data = read()
        if not data.get("open") or not data.get("started"):
            return {"ok": False, "error": "no session is on"}
        data["paused"] = bool(paused)
        _write(data)
        return {"ok": True, "paused": data["paused"]}


def set_grant(character_id: str, max_total_level: int) -> dict:
    """Grant a character permission to reach a total level."""
    with _lock:
        data = read()
        if not data.get("open"):
            return {"ok": False, "error": "no table is open"}
        data.setdefault("grants", {})[character_id] = int(max_total_level)
        _write(data)
        return {"ok": True, "granted": {character_id: int(max_total_level)}}


def clear_grant(character_id: str) -> bool:
    with _lock:
        data = read()
        removed = data.get("grants", {}).pop(character_id, None) is not None
        if removed:
            _write(data)
        return removed


def consume_grant(character_id: str, record: dict | None) -> bool:
    """Clear a grant once the character has reached it.

    Called after a successful write, whoever made it - the DM levelling a
    player's sheet for them consumes the grant too. One locked read-check-pop
    so two concurrent saves cannot both consume.
    """
    with _lock:
        data = read()
        grants = data.get("grants", {})
        cap = grants.get(character_id)
        if cap is None:
            return False
        if total_level(record) < int(cap):
            return False
        grants.pop(character_id, None)
        _write(data)
        return True


# --------------------------------------------------------------------------
# permissions
# --------------------------------------------------------------------------

# Kinds a player may never write, whatever they own. These change the shared
# world rather than one character.
SHARED_KINDS = {"homebrew", "campaigns", "npcs", "pages", "preps", "shops", "encounters", "maps",
                "trades", "chests", "drawer", "scenes", "rules-dm", "rule-counts", "realms", "custom-monsters", "custom-items", "custom-spells"}

# Words that no hero has for an id. In a trade the chest and the DM go by
# ":chest" and ":dm" (trading.py), which cannot be an id at all; these are
# kept free as well, for whoever reads the bare word. A word to "party" is for all.
NO_HERO = {"chest", "dm", "party"}


# --------------------------------------------------------------------------
# what a player is allowed to SEE
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# links in a text
# --------------------------------------------------------------------------
#
# A link the DM wrote is "[Baron Vex](people/npc-baron-vex)" in the text itself;
# the form is explained at the top of app/ui/links.js, and LINK in
# app/core/store.js is the same pattern (tests/test_links.py compares them).
# No player is ever sent one. In its place they read the name the target has
# NOW, when they may read the target, and otherwise GAP: the name written in
# the link may be an old one, and the id is made out of a name too. GAP is the
# same for every kind, for a hidden one and for one that is gone. A monster is
# the exception: "three thugs" are the words of the text itself, and they stay.
LINK = re.compile(r"\[([^\[\]\n]*)\]\((people|pages|places|factions|maps|heroes|monsters)/([^()\[\] \n]+)\)")
GAP = "..."
# A player's text is read more widely than that. A DM can type a link inside the
# name of another, forget a bracket, put a line end in a name or a word after
# the id: none is a link on the DM's screen, and each holds an id. So whatever
# ends like a link goes, from the bracket it closes, or from the start of its
# line when it closes none, and is GAP unless it is one whole link.
_LINK_PART = re.compile(r"\[|\](\(\s*(?:people|pages|places|factions|maps|heroes|monsters)/"
                        r"(?:[^()\n]*\)|(?:(?!\]\()[^\s()])*))?", re.I)
# A name goes out once for every link to it, and a player names their own hero.
_LINK_NAME_LONG = 200
_LINK_FILES = {"people": "npcs", "pages": "pages", "maps": "maps", "heroes": "characters"}
_LINK_LISTS = {"places": "regions", "factions": "factions"}
_briefs: dict = {}


def what_decides(path: Path) -> dict | None:
    """What decides who may read a record, and its names, from memory while its
    file is as it was: a text with twenty links is not twenty files to read."""
    try:
        st = path.stat()
        sig = (st.st_mtime_ns, st.st_size, st.st_ino)
        had = _briefs.get(path)
        if had is None or had[0] != sig:
            rec = read_record(path)
            if not isinstance(rec, dict):
                return None
            brief = {k: rec[k] for k in ("id", "name", "shown", "kind", "pictureWho", "dmOnly", "sameAs",
                                       "state", "campaignId", "counts") if k in rec}      # for a talk, and for counts
            # Whether a handout is there for a reader is in who reads what is on it.
            parts = rec.get("parts")
            brief["parts"] = [{"id": "", "text": "x" if _says(x["text"]) else "", "who": x.get("who")}
                              for x in (parts if isinstance(parts, list) else [])
                              if isinstance(x, dict) and isinstance(x.get("text"), str)]
            if picture_of(rec, "picture"):
                brief["picture"] = {}
            if isinstance(rec.get("sides"), list):         # a trade is its two heroes'
                brief.update(sides=[{"hero": s.get("hero")} for s in rec["sides"] if isinstance(s, dict)],
                             ended=rec.get("ended"))
            for key in _LINK_LISTS.values():
                rows = rec.get(key)
                brief[key] = [{**{k: x.get(k) for k in ("id", "name", "public")},
                               "hidden": key == "regions" and region_hidden(x, rec)}
                              for x in (rows if isinstance(rows, list) else []) if isinstance(x, dict)]
            had = _briefs[path] = (sig, brief)
        return had[1]
    except (OSError, Damaged):
        _briefs.pop(path, None)
        return None


def _link_name(kind: str, rid: str, profile: dict) -> str:
    """The name this reader may read for the target of a link, or GAP."""
    name = None
    if kind in _LINK_FILES:
        store = _LINK_FILES[kind]
        if _LINK_ID.match(rid) and ".." not in rid:
            rec = what_decides(ROOT / "data" / store / f"{rid}.json")
            if rec is not None and not hidden_from(profile, store, rec):
                name = rec.get("name")
    else:
        found = [x for path in (ROOT / "data" / "campaigns").glob("*.json")
                 for x in (what_decides(path) or {}).get(_LINK_LISTS[kind]) or [] if x["id"] == rid]
        if found and (not any(x["hidden"] for x in found) if kind == "places" else all(x["public"] for x in found)):
            name = found[0]["name"]
    # A name is not looked through for links again, so one cannot name another.
    name = " ".join(re.sub(r"[\[\]]", " ", name).split()) if isinstance(name, str) else ""
    return name[:_LINK_NAME_LONG].strip() or GAP


def links_read(text: str, profile: dict, names: dict) -> list:
    """[(start, end, what is read there)] for each link in a text, in order.
    One pass: a player writes texts too, and every reader's answer waits."""
    if "](" not in text:
        return []
    out, opened, line, looked = [], [], 0, 0
    for m in _LINK_PART.finditer(text):
        if m[0] == "[":
            opened.append(m.start())
            continue
        start = opened.pop() if opened else None
        if m[1] is None:
            continue
        alone = start is not None
        if start is None:
            line, looked = max(line, text.rfind("\n", looked, m.start()) + 1), m.start()
            start = line
        while out and out[-1][1] > start:
            start, alone = min(start, out.pop()[0]), False         # one inside another: neither
        whole = LINK.fullmatch(text, start, m.end()) if alone else None
        if whole and whole[2] != "monsters" and (whole[2], whole[3]) not in names:
            names[whole[2], whole[3]] = _link_name(whole[2], whole[3], profile)
        out.append((start, m.end(), GAP if not whole else whole[1] or GAP if whole[2] == "monsters"
                    else names[whole[2], whole[3]]))
    return out


def without_links(value, profile: dict, names: dict):
    """`value` with each link in any of its texts as this reader reads it.
    Nothing is changed in place. `names` is one dict for each answer."""
    if isinstance(value, str):
        out, at = [], 0
        for start, end, name in links_read(value, profile, names):
            out += [value[at:start], name]
            at = end
        return "".join(out) + value[at:] if out else value
    if isinstance(value, dict):
        return {k: without_links(v, profile, names) for k, v in value.items()}
    if isinstance(value, list):
        return [without_links(v, profile, names) for v in value]
    return value


def reads_links(rule):
    """The rule of a kind the DM writes in, with its links as a player reads them.
    What a rule is given beside the two (rule_for) goes through to it."""
    @functools.wraps(rule)
    def seen(record, profile, *more):
        out = rule(record, profile, *more)
        if out is None or profile is None or profile.get("role") == "dm":
            return out
        return without_links(out, profile, {})
    return seen


def hp_band(hp: float, hp_max: float) -> str:
    """How hurt something looks from across the room.

    Four bands, because that is roughly what a player can tell by looking:
    unhurt, hurt, bloodied (the half-way mark 5e already uses), and down.
    """
    if hp <= 0:
        return "down"
    frac = (hp / hp_max) if hp_max else 1.0
    if frac <= 0.5:
        return "bloodied"
    if frac < 1.0:
        return "hurt"
    return "unhurt"


def _player_call(call: dict, heroes: set) -> dict:
    """A save the DM asked for, as a player may know it.

    Which heroes are asked, and what they answered: that is said at the table.
    What the foes rolled is not, nor how much it hurts. The DC is the DM's
    until they choose to say it, and until then neither is who made it: a
    total beside "made it" is the DC, give or take.
    """
    said = bool(call.get("showDc"))
    out = {k: call.get(k) for k in ("id", "ability", "label") if call.get(k) is not None}
    out["showDc"] = said
    if said:
        out["dc"] = call.get("dc")
    out["targets"] = [t for t in call.get("targets") or [] if t in heroes]
    keep = ("total", "nat", "by", "pass") if said else ("total", "nat", "by")
    answers = call.get("answers") if isinstance(call.get("answers"), dict) else {}
    out["answers"] = {cid: {k: a[k] for k in keep if k in a}
                      for cid, a in answers.items() if cid in heroes and isinstance(a, dict)}
    return out


# What a player has of a hero in a fight that is only lined up. A list of what
# goes out, so that a field somebody adds to a row is the DM's until it is here.
_LINED_UP = ("kind", "characterId", "side", "name", "level", "ac", "hp", "hpMax", "temp", "conditions", "exhaustion",
             "init", "initBy", "initMod", "initAdvantage", "initDisadvantage", "initDice",
             "concentrating", "concentrationId", "concentrationSaves", "concentrationLast", "x", "y", "mapId")
# Of those, what a hero's own record says. It is news of the hero and not of the fight.
_LINED_NUMBERS = ("level", "ac", "hp", "hpMax", "temp", "conditions", "exhaustion", "initMod", "initAdvantage", "initDisadvantage",
                  "initDice", "concentrating", "concentrationId", "concentrationSaves", "concentrationLast")


def unmet(fight) -> list:
    """Who is in this fight that no player may know of yet: everybody but the
    heroes, until the DM rolls initiative.

    A helper too. Whatever is typed in by hand starts out as an ally, and a
    monster that was turned keeps the number of its kind ("Goblin 3"), so the
    side of a row does not say that it may be told.
    """
    if not isinstance(fight, dict) or fight.get("started"):
        return []
    return [c for c in _dicts(fight.get("combatants")) if c.get("kind") != "pc" or c.get("side") == "enemy"]


def _lined_up(record: dict, profile: dict) -> dict | None:
    """A fight that has not begun, as a player has it: the heroes in it, or None.

    FAILS CLOSED, and a new object. Ids are counted over everybody, so a hero
    is named by their record here. Timers count the turns of others, and the
    words of a save may say whose doing it is: both wait for the start.
    """
    rows, ids = [], {}
    hidden = [id(c) for c in unmet(record)]
    for c in _dicts(record.get("combatants")):
        if id(c) in hidden:
            continue
        who = c.get("characterId")
        new = who if isinstance(who, str) and who not in ids.values() else f"hero-{len(rows) + 1}"
        ids[str(c.get("id"))] = new
        no_place = ("x", "y", "mapId") if hidden_map(c.get("mapId"), profile) else ()
        rows.append({"id": new, **{k: c[k] for k in _LINED_UP if k in c and k not in no_place}})
    if not rows:
        return None
    out = {"id": record.get("id"), "started": False, "round": 0, "turn": 0, "combatants": rows}
    call = record.get("call")
    if isinstance(call, dict):
        call = _player_call(call, set(ids))
        call.pop("label", None)
        call["targets"] = [ids[t] for t in call["targets"]]
        call["answers"] = {ids[t]: a for t, a in call["answers"].items()}
        if call["targets"]:
            out["call"] = call
    return out


def unsaid_fight(kind: str, was, now) -> bool:
    """Is this save one that no player may hear of? The line-up changed, and
    nothing of it that they are sent. How often it is saved says how many come."""
    if kind != "encounters" or any(isinstance(f, dict) and f.get("started") for f in (was, now)):
        return False

    def told(fight):
        seen = _lined_up(fight, EVERYBODY) if isinstance(fight, dict) else None
        return seen and {**seen, "combatants": [{k: v for k, v in c.items() if k not in _LINED_NUMBERS} for c in seen["combatants"]]}
    try:
        return told(was) == told(now)
    except (TypeError, ValueError, AttributeError):
        return True                    # nobody can say what is in an odd one, and no player can read it


# What a player has of anybody in a running fight who is no hero. A list of what
# goes out, as above: its Armor Class, what it adds to initiative and which stat
# block it is are all ways to its numbers, and so may be a field nobody thought of.
# `at` and `on` are where it stands on the stage and whom it trades blows with (app/core/arena.js): everybody at
# the table sees that. How far it walked this turn says its speed, and stays out.
_FOE_SEEN = ("id", "kind", "side", "name", "size", "init", "initBy", "ord", "hp", "hpMax", "temp", "conditions", "exhaustion",
             "concentrating", "tell", "x", "y", "mapId", "at", "on", "sq", "up")
_BOARD_CELLS = re.compile(r"[ .#To,~^fliws]{25,3600}\Z")
_BOARD_HIGH = re.compile(r"[a-z]{25,3600}\Z")


def _board(arena) -> dict | None:
    """The squares of the fight (app/core/grid.js), when what stands there is a board."""
    b = arena.get("board") if isinstance(arena, dict) and arena.get("on") is True else None
    if not isinstance(b, dict) or not _whole(b.get("w"), 5, 60) or not _whole(b.get("h"), 5, 60):
        return None
    n = b["w"] * b["h"]
    whole = isinstance(b.get("cells"), str) and _BOARD_CELLS.match(b["cells"]) and isinstance(b.get("high"), str) and _BOARD_HIGH.match(b["high"])
    return b if whole and len(b["cells"]) == len(b["high"]) == n else None


def _hid(board: dict, sq) -> bool:
    """Is that a square the players have not seen? What is no square is not theirs either."""
    hid = board.get("hid")
    if not (isinstance(sq, list) and len(sq) == 2 and _whole(sq[0], 0, board["w"] - 1) and _whole(sq[1], 0, board["h"] - 1)):
        return True
    return isinstance(hid, str) and hid[sq[1] * board["w"] + sq[0]:][:1] == "1"


def _arena_sent(arena, board: dict | None) -> dict:
    """The stage as a player has it, BUILT UP: the switch and its two numbers, and of the board what they have seen.
    A square that is hidden goes out empty and flat. The picture under it goes the way of every living map."""
    out = {k: arena[k] for k in ("on", "gap", "rough") if isinstance(arena, dict) and k in arena and isinstance(arena[k], (bool, int, float))}
    if not board:
        return out
    import castboard                                           # noqa: PLC0415
    hid = board["hid"] if isinstance(board.get("hid"), str) else ""
    unseen = [hid[i:i + 1] == "1" for i in range(len(board["cells"]))]
    out["board"] = {
        "w": board["w"], "h": board["h"],
        "cells": "".join(" " if no else c for c, no in zip(board["cells"], unseen)),
        "high": "".join("g" if no else c for c, no in zip(board["high"], unseen)),
        "air": [a for a in board.get("air") or [] if isinstance(a, str) and re.match(r"[a-z]{1,12}\Z", a)][:12] if isinstance(board.get("air"), list) else [],
        "lamps": [p for p in board["lamps"] if not _hid(board, p)][:60] if isinstance(board.get("lamps"), list) else [],
        **{k: board[k] for k in ("hill", "lights") if isinstance(board.get(k), bool)},
    }
    picture = castboard.picture_of(arena.get("map"))
    if picture:
        out["map"] = picture
    return out


# What asks a foe, as blowKey() and saveKey() in app/core/forecast.js write it. A
# save may have the id of a spell behind it: app/core/foeodds.js says when.
_ODDS_KEY = re.compile(r"(?:hit -?\d{1,3} \d{1,2} -?[01](?: [+-][0-9d+-]{1,20}){0,12}|save [a-z]{3} \d{1,3}(?: [A-Za-z0-9._-]{1,128})?)\Z")


def _odds_answer(a, show: str) -> dict | None:
    """One answer: {p, need} or {word}. With words only a word goes out."""
    if not isinstance(a, dict):
        return None
    if a.get("word") in ("Likely", "Even", "Unlikely"):
        return {"word": a["word"]}
    p, need = a.get("p"), a.get("need")
    if show != "numbers" or isinstance(p, bool) or not isinstance(p, (int, float)) or not 0 <= p <= 1:
        return None
    return {"p": p, **({"need": need} if _whole(need, 2, 20) else {})}


def _odds_sent(odds, foes: set, show: str) -> dict | None:
    """The chances the DM's page worked out, BUILT UP from what they may hold, or
    None. The second lock: that page writes none where the table shows none, and
    a fight written before the DM turned it down is read by the rule of now."""
    if show == "hidden" or not isinstance(odds, dict) or not isinstance(odds.get("rows"), dict) or not isinstance(odds.get("sheets"), list):
        return None
    sheets = []
    for sheet in odds["sheets"][:200]:
        clean = {}
        for key, a in (sheet.items() if isinstance(sheet, dict) else ()):
            if not _ODDS_KEY.match(key):
                continue
            said = _odds_answer(a, show)
            # A null says that this one spell is for the DM to judge.
            if said or a is None and key.startswith("save "):
                clean[key] = said
        sheets.append(clean)
    rows = {c: n for c, n in odds["rows"].items() if c in foes and _whole(n, 0, len(sheets) - 1) and sheets[n]}
    # One that nobody here is on is not told of either.
    return {"rows": rows, "sheets": [s if n in rows.values() else {} for n, s in enumerate(sheets)]} if rows else None


@reads_links
def redact_encounter(record: dict, profile: dict | None) -> dict | None:
    """Only the heroes until the DM rolls initiative (_lined_up). From then on:
    a foe is what _FOE_SEEN says and no more, its hit points and its Armor Class
    only when the DM chose to show them, and of `odds` as much as the table's
    rule lets out.

    Done HERE rather than in the renderer, for the same reason the permission
    table is enforced on the server: hiding a number in the UI leaves it in the
    payload, and a player with the network tab open would read exactly the
    number the DM decided not to show. A band goes over the wire instead, so
    there is nothing to uncover.

    Player characters keep their numbers. Everyone at a real table can see
    their own sheet and hears "I'm at 4 hit points" said out loud.
    """
    if not isinstance(record, dict):
        return record
    # No table, or the DM: nothing to hide from.
    if profile is None or profile.get("role") == "dm":
        return record
    if not record.get("started"):
        return _lined_up(record, profile)
    own = profile.get("characterIds") or []

    def armour(c):
        # A fight from before there was a switch has no word on it, and that is a
        # no. Which stat block it is says more than the number, and stays the DM's.
        foe = c.get("kind") != "pc" or c.get("side") == "enemy" and c.get("characterId") not in own
        return record.get("showMonsterAc") is True or not foe

    # What the fight is worth is how hard the DM made it - never a player's,
    # whatever is decided about hit points. Nor is what the DM was told at the
    # start of a turn: a recharge is rolled there.
    # Which casts the DM has asked a save for says that a foe was asked, and
    # `casts` says which of them failed it. `near` says who stands by whom.
    # `arenaDm` is what the stage keeps for the DM: every move with the feet a foe had for it.
    record = {k: v for k, v in record.items() if k not in ("gone", "notes", "asked", "casts", "heard", "struck", "blows", "early", "near", "givers", "arenaDm")}
    heroes = {c.get("id") for c in record.get("combatants") or []
              if isinstance(c, dict) and c.get("kind") == "pc"}
    if isinstance(record.get("call"), dict):
        record["call"] = _player_call(record["call"], heroes)
    elif "call" in record:
        record.pop("call")
    # An effect on a hero is said aloud. One on a foe may be the DM's secret;
    # its conditions are in its line already.
    if "timers" in record:
        # `again` is the save that ends it, with the DC, and that is the DM's.
        record["timers"] = [{k: v for k, v in t.items() if k != "again"} for t in record.get("timers") or []
                            if isinstance(t, dict) and t.get("on") in heroes]
    # What a foe can shrug off, what it adds to a save, what it has left to do
    # with (legendary actions, a breath that is back, its reaction) and the saves
    # it owes, whose DC is half of what it was hit for, are the DM's to know.
    # What a rule of the table counts on a row may be a secret rule's, and
    # `dmNote` is what the DM wrote down for themselves.
    board = _board(record.get("arena"))
    if "arena" in record:
        record["arena"] = _arena_sent(record["arena"], board)

    def seen(c):
        # Where a token stands on a map the players cannot see is not theirs.
        no = ("x", "y", "mapId") if hidden_map(c.get("mapId"), profile) else ()
        # Nor is a foe's square in a part of the arena they have not seen.
        if c.get("kind") != "pc" and "sq" in c and (not board or _hid(board, c["sq"])):
            no = (*no, "sq", "up", "on")
        if c.get("kind") == "pc":
            # The feet somebody walked this turn (the stage) are their own to know: for a foe they say its speed.
            feet = () if c.get("characterId") in own else ("walked",)
            return {k: v for k, v in c.items() if k not in ("xp", "ruleCounts", "dmNote", *no, *feet, *(() if armour(c) else ("ac",)))}
        return {k: c[k] for k in (*_FOE_SEEN, *(("ac",) if armour(c) else ())) if k in c and k not in no}

    if "odds" in record:
        foes = {c["id"] for c in _dicts(record.get("combatants")) if c.get("kind") != "pc" and isinstance(c.get("id"), str)}
        if (odds := _odds_sent(record.pop("odds"), foes, odds_shown())):
            record["odds"] = odds

    if record.get("effects"):
        import giving                                          # noqa: PLC0415
        record["effects"] = giving.for_players(record["effects"])
    record["combatants"] = [
        seen(c) if isinstance(c, dict) else c
        for c in record.get("combatants") or []]
    if record.get("showMonsterHp"):
        return record

    out = dict(record)
    out["combatants"] = []
    for c in record.get("combatants") or []:
        if not isinstance(c, dict) or c.get("kind") == "pc":
            out["combatants"].append(c)
            continue
        hidden = dict(c)
        hidden["band"] = hp_band(c.get("hp") or 0, c.get("hpMax") or 0)
        hidden["hpHidden"] = True
        for key in ("hp", "hpMax", "temp"):
            hidden.pop(key, None)
        out["combatants"].append(hidden)
    return out


# Fields a player may only change at the forge (or under a grant). Everything
# else - hit points, inventory, prepared spells, conditions - is PLAY, and
# play must never need the DM's permission.
FROZEN_FIELDS = ("name", "species", "background", "abilities", "abilityBonuses",
                 "abilityMethod", "classes", "skills", "expertise", "feats")
FIELD_WORDS = {"abilities": "ability scores", "abilityBonuses": "ability scores",
               "abilityMethod": "ability scores", "classes": "class and level"}


def _canon(v):
    """Order-insensitive, None == missing - so a field merely omitted from the
    payload does not read as a change."""
    return json.dumps(v, sort_keys=True, ensure_ascii=False) if v is not None else None


def _only_names_subclass(now, was) -> bool:
    """Is the one difference an empty subclass, filled in?

    A subclass that opens at the table is a blank like any other, but it is
    stored inside `classes`, which is frozen whole. Everything beside it (which
    classes, in what order, at what level) must be exactly as it was, and the
    level must be one that has a subclass to name.
    """
    if not isinstance(now, list) or not isinstance(was, list) or len(now) != len(was):
        return False
    for a, b in zip(now, was):
        if _canon(a) == _canon(b):
            continue
        if not isinstance(a, dict) or not isinstance(b, dict):
            return False
        name, level = a.get("subclass"), b.get("level")
        if b.get("subclass") or not isinstance(name, str) or not name.strip():
            return False
        if not isinstance(level, (int, float)) or level < 3:
            return False
        if _canon({**a, "subclass": None}) != _canon({**b, "subclass": None}):
            return False
    return True


def _one_class_only(hero_id: str) -> bool:
    """Has the DM turned a second class off, for everybody or for this hero? Whatever
    cannot be read is as the 2024 rules have it: a hero may take one."""
    laid = (_read_by_id("campaigns", campaign_marked()) or {}).get("tableRules")
    laid = laid.get("set") if isinstance(laid, dict) else None
    rule = laid.get("second-class") if isinstance(laid, dict) else None
    if not isinstance(rule, dict):
        return False
    only, but = rule.get("only"), rule.get("not")
    return rule.get("on") is False or (isinstance(only, list) and hero_id not in only) or (isinstance(but, list) and hero_id in but)


def _classes_in(record: dict | None) -> int:
    classes = record.get("classes") if isinstance(record, dict) else None
    return len(classes) if isinstance(classes, list) else 0


def without_effects(hero: dict) -> None:
    """Take off a hero what others laid on them, and the hit points with it."""
    import giving      # it needs this file first                # noqa: PLC0415
    effects, hero["effects"] = hero.get("effects"), []
    try:
        giving.keep_hp(hero, effects, [], [])
    except (AttributeError, TypeError, ValueError, OverflowError):
        pass                       # they were no effects at all


def may_write(profile: dict | None, kind: str, record_id: str,
              existing: dict | None = None, exists: bool = False,
              incoming: dict | None = None) -> tuple[bool, str]:
    """May this profile write this record? Returns (allowed, reason).

    `existing` is the record ALREADY ON DISK, never the incoming body, and
    `exists` says whether there is one at all.

    That distinction is the whole security of this function. An earlier version
    read ownerId out of the request, which the caller controls completely: a
    player could overwrite anybody's character simply by omitting the field,
    because a missing owner looked like an unclaimed record. Ownership is a
    fact about what is stored, so it is read from what is stored.

    `incoming` is the payload being written (None for a DELETE). It is used
    only to ask what CHANGED - the character-building gate: identity fields
    are set at the forge, and levelling up needs the DM's grant. Play-state
    fields are deliberately not checked, so damage, purchases and prepared
    spells never need permission.

    With NO TABLE OPEN this is never consulted - single-player must not grow a
    login, so serve.py only calls it once a table exists.
    """
    if profile is None:
        return False, ("a table is open, so this needs a join code. "
                       "Ask the DM for it.")

    if profile.get("role") == "dm":
        # Admin, deliberately: a DM applies a curse, fixes a typo'd score, or
        # hands out loot without asking the player to do it for them.
        return True, ""

    if kind in SHARED_KINDS:
        return False, f"only the DM can change {kind}."

    if kind == "characters":
        data = read()
        forge = bool(data.get("forgeOpen"))
        grants = data.get("grants", {}) or {}

        # One more than they have, the first one aside. Who has two keeps both.
        if incoming and _classes_in(incoming) > max(1, _classes_in(existing)) and _one_class_only(record_id):
            return False, "heroes at this table have one class each. Ask the DM."

        if not exists:
            # Creation is a forge act. With the forge open (session zero, or
            # the DM reopened it) anyone at the table may create; the claim is
            # recorded separately, so this cannot be used to take one over.
            if forge and (incoming or {}).get("effects"):
                # serve.py takes them off first. Nobody lays one by hand.
                return False, "what others laid on you is counted by the table."
            if forge:
                return True, ""
            return False, ("the forge is closed. Ask the DM to open it "
                           "before making a new character.")

        owned = set(profile.get("characterIds", []))
        stored_owner = (existing or {}).get("ownerId")
        is_mine = record_id in owned or stored_owner == profile["id"]
        if not is_mine:
            # The claim list is the other place an owner is written down.
            claimed = any(record_id in (p.get("characterIds") or [])
                          for p in (data.get("profiles") or {}).values())
            if stored_owner is None and not claimed:
                # Pre-existing and unowned - a character made before the table
                # was opened. First claim wins rather than free-for-all editing.
                return False, ("that character has no owner yet. Ask the DM to "
                               "assign it to you.")
            return False, "that is somebody else's hero."

        # ---- own existing character -----------------------------------
        if incoming is None:
            # DELETE. Retiring a character is a forge act too - and it stops
            # delete-and-recreate from being a way around the level gate.
            if forge:
                return True, ""
            return False, ("retiring a character is done at the forge. "
                           "Ask the DM to open it.")

        unlocked = forge or record_id in grants
        if not unlocked:
            for f in FROZEN_FIELDS:
                now, was = incoming.get(f), (existing or {}).get(f)
                if f == "classes" and _only_names_subclass(now, was):
                    continue
                if _canon(now) != _canon(was):
                    return False, (f"The {FIELD_WORDS.get(f, f)} can only change at the forge. Ask the DM to "
                                   "open it, or to grant a level-up.")

            # Filling a blank is not changing an answer: heroes made before
            # choices were recorded have to be able to say which dragon.
            made = (existing or {}).get("choices") or {}
            now = incoming.get("choices") or {}
            if not isinstance(now, dict) or any(now.get(k) != v for k, v in made.items()):
                return False, ("that choice was made at the forge. Ask the DM "
                               "to open it to change your mind.")

        if not forge and _canon(incoming.get("classes")) != _canon((existing or {}).get("classes")) \
                and odd_level(incoming):
            return False, "a level is a whole number from 1 to 20."
        import giving      # it needs this file first            # noqa: PLC0415
        if not giving.only_ended(incoming.get("effects"), (existing or {}).get("effects")):
            return False, "what others laid on you is counted by the table. Take it off, or ask the DM."
        new_total = total_level(incoming)
        old_total = total_level(existing)
        if new_total > old_total and not forge:
            cap = int(grants.get(record_id) or 0)
            if new_total > cap:
                return False, ("levelling up needs the DM's grant. "
                               "Ask for one, then come back to Build.")
        return True, ""

    if kind == "profiles":
        if record_id == profile["id"]:
            if dms_name((incoming or {}).get("name")):
                return False, "that is what the DM is called here. Pick another name."
            return True, ""
        return False, "you can only change your own profile."

    return False, f"players cannot change {kind}."


# The chart board. Which questions may ever reach a player: one drawn only
# from what that player can already read. The same list is `playerSafe` in
# app/core/chartdata.js, and tests/test_board.py fails when the two differ.
PLAYER_METRICS = {
    "d20", "damage", "crits", "coin", "party", "standings", "clocks",
    "prices", "nights", "night_length", "used",
}
# What `who` names when it is not heroes: things with secrets among them.
_BOARD_SUBJECT = {"clocks": "clocks", "standings": "factions", "prices": "regions"}
_BOARD_ID = re.compile(r"[\w:-]{1,64}\Z", re.ASCII)
_BOARD_FORM = re.compile(r"[A-Za-z]{1,20}\Z")
_BOARD_RANGE = re.compile(r"(tonight|last|last3|all|night:[1-9][0-9]{0,3})\Z")
_BOARD_MOST = 24


def region_hidden(region: dict, record: dict) -> bool:
    """A region out of a book: its name tells the story, so players hear of it
    when the party is there. `shown` is False only on those (core/adventure.js).
    With no place set, the first one is where the app counts the party to be;
    nobody said so to the players, so it stays hidden."""
    return isinstance(region, dict) and region.get("shown") is False and region.get("id") != record.get("currentRegionId")


def _board_secrets(record: dict) -> list:
    """Names and ids on the campaign that no player may read.

    The ids too: one is made out of the name ("clk-the-ritual-completes-x1").
    """
    out = []
    for kind, key in (("clocks", "label"), ("factions", "name")):
        for item in record.get(kind) or []:
            if isinstance(item, dict) and not item.get("public"):
                out += [str(item.get(k) or "").strip().casefold() for k in (key, "id")]
    for item in record.get("regions") or []:
        if region_hidden(item, record):
            out += [str(item.get(k) or "").strip().casefold() for k in ("name", "id")]
    return [x for x in out if x]


def player_board(record: dict) -> list:
    """The charts the DM has chosen to show, and nothing else about the board.

    Built up from known fields, never copied: what a field nobody has thought
    of would say is not for this function to guess. An entry that names
    something secret is ABSENT, by `who` or in its title - "The ritual
    completes" is the spoiler whether or not a chart comes with it.
    """
    board = record.get("board")
    hidden = _board_secrets(record)
    out = []
    for e in board if isinstance(board, list) else []:
        if not isinstance(e, dict) or e.get("shown") is not True:
            continue
        metric = e.get("metric")
        if not isinstance(metric, str) or metric not in PLAYER_METRICS:
            continue
        if not isinstance(e.get("id"), str) or not _BOARD_ID.match(e["id"]):
            continue
        title = e.get("title") if isinstance(e.get("title"), str) else ""
        who = e.get("who", "all")
        if who != "all":
            if not isinstance(who, list) or not who or len(who) > 40 or not all(
                    isinstance(x, str) and _BOARD_ID.match(x) for x in who):
                continue
            kind = _BOARD_SUBJECT.get(metric)
            if kind:
                # Fails closed: a clock that is not there any more is not public.
                readable = {x.get("id") for x in record.get(kind) or []
                            if isinstance(x, dict) and (not region_hidden(x, record) if kind == "regions" else x.get("public"))}
                if not set(who) <= readable:
                    continue
        # A title is free words; an id is a key, and "first-damage" is not the
        # clock called Damage.
        keys = {x.casefold() for x in (e["id"], *(who if who != "all" else []))}
        if any(name in title.casefold() or name in keys for name in hidden):
            continue
        clean = {"id": e["id"], "metric": metric, "title": title[:80], "who": who,
                 "range": "all", "shown": True}
        if isinstance(e.get("range"), str) and _BOARD_RANGE.match(e["range"]):
            clean["range"] = e["range"]
        if isinstance(e.get("form"), str) and _BOARD_FORM.match(e["form"]):
            clean["form"] = e["form"]
        out.append(clean)
    return out[:_BOARD_MOST]


# What a player is sent of a clock they may see. What it does when it strikes,
# what it did and the day it waits for are the DM's.
CLOCK_FIELDS = ("id", "label", "size", "filled", "public", "advanceOnDay")


def player_calendar(cal) -> dict | None:
    """The names of the days, as everybody in the world knows them, field by
    field. A festival is sent only when the DM shows it. The record is described
    at the top of app/core/calendar.js."""
    if not isinstance(cal, dict):
        return None

    def rows(key: str, fields: dict) -> list:
        found = cal.get(key)
        return [{k: r[k] for k, t in fields.items() if isinstance(r.get(k), t) and not isinstance(r[k], bool)}
                for r in (found if isinstance(found, list) else [])
                if isinstance(r, dict) and (key != "festivals" or r.get("shown") is True)]

    number = (int, float)
    start = cal.get("start") if isinstance(cal.get("start"), dict) else {}
    weekdays = cal.get("weekdays")
    out = {"months": rows("months", {"name": str, "days": number}),
           "weekdays": [w for w in (weekdays if isinstance(weekdays, list) else []) if isinstance(w, str)],
           "moons": rows("moons", {"name": str, "cycle": number, "full": number}),
           "festivals": [{**f, "shown": True} for f in rows("festivals", {"name": str, "month": int, "date": int})],
           "start": {k: start[k] for k in ("year", "month", "date") if isinstance(start.get(k), int)}}
    if isinstance(cal.get("weekday"), int):
        out["weekday"] = cal["weekday"]
    if isinstance(cal.get("era"), str):
        out["era"] = cal["era"]
    return out


_NEXT_FIELDS = {"id": str, "at": str, "zone": str, "hours": (int, float), "place": str}


def player_next(nxt) -> dict | None:
    """When the table plays again, field by field (app/core/nextsession.js)."""
    if not isinstance(nxt, dict):
        return None
    return {k: nxt[k] for k, t in _NEXT_FIELDS.items()
            if isinstance(nxt.get(k), t) and not isinstance(nxt[k], bool)}


def _ties_for(record: dict, profile: dict) -> dict:
    """{"ties": [...]}, who this person or faction knows as a player may read
    it, or {} when there is nothing: that there is more is not said.

    FAILS CLOSED. A tie is hidden unless its own `shown` is `true`, and is there
    only while the other end can be read as well, because its id is made out of
    a name. app/core/ties.js says what a tie is and why it is kept here.
    """
    ties = record.get("ties")
    out = []
    for t in ties if profile.get("role") == "player" and isinstance(ties, list) else []:
        to = t.get("to") if isinstance(t, dict) and t.get("shown") is True else None
        if not isinstance(to, dict) or to.get("kind") not in ("people", "factions", "heroes") \
                or not isinstance(to.get("id"), str) \
                or _link_name(to["kind"], to["id"], profile) == GAP:
            continue
        clean = {"id": t["id"] if isinstance(t.get("id"), str) else "", "shown": True,
                 "to": {"kind": to["kind"], "id": to["id"]}}
        if isinstance(t.get("words"), str):
            clean["words"] = t["words"]
        if t.get("way") in ("out", "in", "both"):
            clean["way"] = t["way"]
        if type(t.get("feeling")) in (int, float):
            clean["feeling"] = t["feeling"]
        out.append(clean)
    return {"ties": out} if out else {}


# --------------------------------------------------------------------------
# the rules a table plays by (docs/ACTION-PLAN-MECHANICS.md)
# --------------------------------------------------------------------------
#
# A campaign's `tableRules` holds what players are shown and nothing else:
# {v, seen, set: {id: {on, settings, only, not}}, own: [records]}. The DM's own
# is in a record of the kind `rules-dm` and the counts of shown trackers in one
# of the kind `rule-counts`, both with the campaign's id. A secret rule is never
# in the campaign, so a slip in what a campaign sends cannot tell of it.

# The rules the app comes with: {"rules": [records]}. Not under ROOT, which a test moves.
RULE_BOOK = Path(__file__).resolve().parent.parent / "app" / "data" / "table-rules.json"
RULE_LINES = {"rule_changed", "rule_step", "rule_roll"}
_OWN_RULE = re.compile(r"own-[a-z0-9]{4,24}\Z")            # never made out of the name
_RULE_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9:_-]{0,59}\Z")
RULE_KINDS = {"variant", "subsystem", "gate", "effect", "tracker", "words"}
RULE_SETTINGS = {"switch", "choice", "number", "dice"}
RULE_SOURCES = {"srd", "house", "book", "own"}
# No rule of a table reaches a score, a spell save DC or the most hit points:
# the server's check of a DC a player asks for (dc_range) would be off.
RULE_NEVER = {"ability_set", "ability_increase", "spell_dc", "hp_max", "hp_bonus"}
# Where one ability may stand for another. Only what is named here: the sheet reads
# hit points with no scope at all, so a word nobody thought of could reach them.
RULE_SCOPES = {"unarmored_defense", "attack", "spell_attack", "initiative", "save"}
# What a count is made of, for a phone to draw it: how it is used, whose it is, who moves it, when a pool comes back.
RULE_COUNT = {"shape": {"score", "points", "die"}, "on": {"hero", "table", "item"}, "whose": {"dm", "player"},
              "back": {"short", "long", "level", "never"}}
RULE_DICE = {"d4", "d6", "d8", "d10", "d12", "d20"}
RULE_COUNT_MOST = 100
RULE_REFUSED = ("not saved: a rule of the table cannot change an ability score, a spell save DC "
                "or the most hit points a hero has.")
_NO_KEYS = {"__proto__", "constructor", "prototype"}
# The fields of an effect that a phone is sent. A new one that a sheet reads is added here.
EFFECT_FIELDS = {
    "type", "v", "name", "text", "says", "value", "each", "base", "ability", "secondAbility", "allowShield", "requiresNoArmor",
    "requiresNoShield", "needsArmor", "die", "dice", "types", "magical", "monkWeapons", "with", "replace", "scope", "max", "min",
    "recharge", "action", "cost", "resource", "amount", "range", "save", "dc", "damageType", "oncePerTurn", "trigger", "on",
    "condition", "conditions", "forcedMove", "aoe", "expectedDamage", "mode", "kind", "values", "key", "options", "label",
    "default", "natRange", "rollTable", "response", "halve", "resist", "damageTypes", "requiresToggle", "minLevel", "less",
    "skills", "weapons", "abilities", "unless", "uses", "usesPool", "once", "when", "roll", "lay", "rules", "time", "minutes",
    "onFail", "concentration", "replaces", "gives", "count", "endsOnRest"}


def _said(text, most: int) -> str | None:
    return text[:most] if isinstance(text, str) else None


def _figure(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) <= 1e9


def _changes_a_score(effect: dict) -> bool:
    if isinstance(effect.get("type"), str) and effect["type"] in RULE_NEVER:
        return True
    # With no scope it is for every use of the score.
    scope = effect.get("scope")
    return effect.get("type") == "ability_substitution" and not (
        isinstance(scope, list) and scope and all(isinstance(s, str) and s in RULE_SCOPES for s in scope))


def _effect_seen(x, deep: int = 0):
    """An effect, or a value in one, from the fields that are known; None for anything else."""
    if isinstance(x, dict):
        if deep > 6 or _changes_a_score(x):
            return None
        out = {k: _effect_seen(v, deep + 1) for k, v in x.items() if k in EFFECT_FIELDS}
        return {k: v for k, v in out.items() if v is not None}
    if isinstance(x, list):
        return [y for y in (_effect_seen(v, deep + 1) for v in x[:40]) if y is not None] if deep <= 6 else None
    return x if isinstance(x, bool) or _figure(x) else _said(x, 400)


def _effects_seen(rules) -> list:
    return [e for e in (_effect_seen(r) for r in _dicts(rules)[:40]) if e and isinstance(e.get("type"), str)]


def _plain_value(v) -> bool:
    return isinstance(v, bool) or _figure(v) or isinstance(v, str) and bool(_RULE_WORD.match(v))


def _settings_seen(settings) -> list:
    """What a player may know of the settings a rule has. One marked `dm` is not there."""
    out = []
    for s in _dicts(settings)[:40]:
        if s.get("dm") not in (None, False) or not isinstance(s.get("key"), str) or not _RULE_WORD.match(s["key"]) \
                or not isinstance(s.get("kind"), str) or s["kind"] not in RULE_SETTINGS:
            continue
        clean = {"key": s["key"], "kind": s["kind"]}
        if isinstance(s.get("says"), str):
            clean["says"] = s["says"][:200]
        clean.update((k, s[k]) for k in ("least", "most") if _figure(s.get(k)))
        if isinstance(s.get("carried"), str) and _RULE_WORD.match(s["carried"]):
            clean["carried"] = s["carried"]
        if isinstance(s.get("options"), list):
            clean["options"] = [{"v": o["v"], **({"says": o["says"][:200]} if isinstance(o.get("says"), str) else {})}
                                for o in _dicts(s["options"])[:40] if _plain_value(o.get("v"))]
        out.append(clean)
    return out


def _values_seen(values, settings: list) -> dict:
    """The settings of a rule as they stand: those that `settings` (as a player
    knows them) names, each holding what such a setting can hold."""
    def fits(s, v):
        if s["kind"] == "switch":
            return isinstance(v, bool)
        if s["kind"] == "number":
            return _figure(v) and s.get("least", v) <= v <= s.get("most", v)
        return _plain_value(v) and any(type(o["v"]) is type(v) and o["v"] == v for o in s.get("options") or [])
    values = values if isinstance(values, dict) else {}
    return {s["key"]: values[s["key"]] for s in settings if s["key"] in values and fits(s, values[s["key"]])}


def _count_seen(r: dict) -> dict:
    """What a rule counts, from closed lists and whole numbers within bounds."""
    def small(n):
        return _whole(n, 0, RULE_COUNT_MOST)
    out = {k: r[k] for k, may in RULE_COUNT.items() if isinstance(r.get(k), str) and r[k] in may}
    if isinstance(r.get("range"), list) and len(r["range"]) == 2 and all(small(n) for n in r["range"]) and r["range"][0] <= r["range"][1]:
        out["range"] = list(r["range"])
    if small(r.get("starts")):
        out["starts"] = r["starts"]
    if isinstance(r.get("dice"), list) and (dice := [d for d in r["dice"][:6] if isinstance(d, str) and d in RULE_DICE]):
        out["dice"] = dice
    falls = [{"at": x["at"], "by": x["by"]} for x in _dicts(r.get("lowers"))[:4]
             if isinstance(x.get("at"), str) and x["at"] in ("long", "day") and small(x.get("by"))]
    if falls:
        out["lowers"] = falls
    return out


def _own_rule_seen(r: dict, reached) -> dict | None:
    """A rule the DM made, field by field, or None when it is none a player may have."""
    if not isinstance(r.get("id"), str) or not _OWN_RULE.match(r["id"]) or not isinstance(r.get("name"), str) \
            or not isinstance(r.get("kind"), str) or r["kind"] not in RULE_KINDS \
            or r.get("hidden") or r.get("secret") or r.get("seen") == "secret":
        return None
    out = {"id": r["id"], "name": r["name"][:80], "kind": r["kind"]}
    out.update((k, r[k]) for k in ("family", "scope") if isinstance(r.get(k), str) and _RULE_WORD.match(r[k]))
    # A rule that is nothing but words may be a page long: wordsMost() in app/core/tablerules.js.
    out.update((k, r[k][:3000 if k == "says" and r["kind"] == "words" else 600]) for k in ("says", "onSays", "offSays") if isinstance(r.get(k), str))
    if isinstance(r.get("source"), dict) and isinstance(r["source"].get("from"), str) and r["source"]["from"] in RULE_SOURCES:
        out["source"] = {"from": r["source"]["from"]}       # never the file's name or its page
    if isinstance(r.get("hooks"), list):
        out["hooks"] = [h for h in r["hooks"][:40] if isinstance(h, str) and _RULE_WORD.match(h)]
    out.update(_count_seen(r))
    for key, seen in (("settings", _settings_seen(r.get("settings"))), ("rules", _effects_seen(r.get("rules")))):
        if seen:
            out[key] = seen
    most = reached(r) if reached else None
    steps = [{"from": s["from"], "says": _said(s.get("says"), 400) or "", **({"rules": rules} if (rules := _effects_seen(s.get("rules"))) else {})}
             for s in _dicts(r.get("steps"))[:40] if most is not None and _figure(s.get("from")) and s["from"] <= most]
    if steps:
        out["steps"] = steps
    return out


_rule_files: dict = {}            # path: (what the file looked like, what was read of it)


def _file_kept(path: Path, take):
    """`take(record)` of a file, from memory while the file is as it was. None
    when it is not there; raises Damaged or OSError when nobody can read it."""
    try:
        st = path.stat()
    except FileNotFoundError:
        _rule_files.pop(path, None)
        return None
    sig, had = (st.st_mtime_ns, st.st_size, st.st_ino), _rule_files.get(path)
    if had is None or had[0] != sig:
        had = _rule_files[path] = (sig, take(read_record(path)))
    return had[1]


def rule_book() -> dict:
    """The rules the app comes with, by id."""
    try:
        return _file_kept(RULE_BOOK, lambda b: {r["id"]: r for r in _dicts(b.get("rules")) if isinstance(r.get("id"), str)}) or {}
    except (OSError, Damaged):
        return {}


def _hidden_ids(record: dict) -> frozenset | None:
    hidden = record.get("hidden", {})
    if not isinstance(hidden, dict) or not isinstance(hidden.get("set", {}), dict) or not isinstance(hidden.get("own", []), list):
        return None
    return frozenset([*hidden.get("set", {}), *(str(r.get("id")) for r in _dicts(hidden.get("own")))])


def _secret_rules(campaign_id) -> frozenset | None:
    """The ids of the rules the DM keeps to themselves, or None when nobody can say."""
    if not isinstance(campaign_id, str) or not _LINK_ID.match(campaign_id):
        return None
    try:
        kept = _file_kept(ROOT / "data" / "rules-dm" / f"{campaign_id}.json", lambda r: (_hidden_ids(r),))
    except (OSError, Damaged):
        return None
    return frozenset() if kept is None else kept[0]


def campaign_marked() -> str | None:
    """The id of the campaign marked as the one being played, the first of the
    list as pickActive() in app/core/campaign.js has it. The screens play by the
    rules of that one, whatever the table was opened with."""
    for path in sorted((ROOT / "data" / "campaigns").glob("*.json")):
        try:
            if (_file_kept(path, _camp_kept) or (False,))[0]:
                return path.stem
        except (OSError, Damaged):
            continue
    return None


# How much of the chance against a foe players are told (the rule `odds`), the least first.
ODDS = ("hidden", "words", "numbers")


def _campaign_name(cid) -> str | None:
    try:
        path = ROOT / "data" / "campaigns" / f"{cid}.json"
        return (_file_kept(path, _camp_kept) or (None,) * 3)[2] if isinstance(cid, str) and _LINK_ID.match(cid) else None
    except (OSError, Damaged):
        return None


def _camp_kept(c) -> tuple:
    """(is it the one being played, how much of the odds it lets out, its name). One that
    never chose, or holds what no such setting can, has the numbers, as on every screen."""
    if not isinstance(c, dict):
        return False, "numbers", None
    name = c.get("name")
    name = name.strip()[:80] or None if isinstance(name, str) else None
    at = c
    for key in ("tableRules", "set", "odds", "settings", "show"):
        at = at.get(key) if isinstance(at, dict) else None
    return bool(c.get("active")), at if isinstance(at, str) and at in ODDS else "numbers", name


def odds_shown() -> str:
    """What the campaign being played says of the odds. With none marked nobody
    here can say which it is, so the strictest holds, and "hidden" where one cannot be read."""
    least = "numbers"
    for path in sorted((ROOT / "data" / "campaigns").glob("*.json")):
        try:
            active, show, _ = _file_kept(path, _camp_kept) or (False, "numbers", None)
        except (OSError, Damaged):
            active, show = False, "hidden"
        if active:
            return show
        least = min(least, show, key=ODDS.index)
    return least


def _heroes_among(ids) -> list:
    """Those of the ids that are heroes. An id is made out of a name, so a
    hidden person's, slipped in among them, would tell of that person."""
    return [i for i in ids if isinstance(i, str) and _LINK_ID.match(i) and (ROOT / "data" / "characters" / f"{i}.json").is_file()]


def _counts_of(record, rule_id: str) -> dict:
    """{"table": n, "heroes": {id: n}}, each only when it is there and a number."""
    counts = record.get("counts") if isinstance(record, dict) else None
    c = counts.get(rule_id) if isinstance(counts, dict) else None
    if not isinstance(c, dict):
        return {}
    heroes = c.get("heroes") if isinstance(c.get("heroes"), dict) else {}
    heroes = {h: heroes[h] for h in _heroes_among(heroes) if _figure(heroes[h])}
    return {**({"table": c["table"]} if _figure(c.get("table")) else {}), **({"heroes": heroes} if heroes else {})}


def player_rules(record: dict, steps: bool = True) -> dict:
    """The rules of a campaign as a player may know them, BUILT UP from known
    fields, never copied. FAILS CLOSED: one that cannot be read is {}, a rule
    nobody knows is left out, and one the DM keeps to themselves is secret
    whatever the campaign says (a copy put back may name it still).
    `steps` False leaves out what depends on the counts."""
    rules, secret = record.get("tableRules"), _secret_rules(record.get("id"))
    if not isinstance(rules, dict) or secret is None or not isinstance(rules.get("set", {}), dict) \
            or not isinstance(rules.get("own", []), list):
        return {}
    counts = _read_by_id("rule-counts", record.get("id")) if steps else None

    def reached(r):
        c = _counts_of(counts, r["id"])
        return max([*c.get("heroes", {}).values(), *([c["table"]] if "table" in c else []),
                    r["starts"] if _figure(r.get("starts")) else 0])

    own = {}
    for r in _dicts(rules.get("own")):
        seen = _own_rule_seen(r, reached if steps else None)
        if seen and seen["id"] not in secret:
            own.setdefault(seen["id"], seen)
    book, laid = rule_book(), {}
    for rid, state in rules.get("set", {}).items():
        if rid in secret or not isinstance(state, dict) or rid not in own and rid not in book:
            continue
        settings = own[rid].get("settings") or [] if rid in own else _settings_seen(book[rid].get("settings"))
        clean = {"on": state["on"]} if isinstance(state.get("on"), bool) else {}
        if isinstance(state.get("settings"), dict):
            clean["settings"] = _values_seen(state["settings"], settings)
        for key in ("only", "not"):
            if key in state and (state[key] is None or isinstance(state[key], list)):
                clean[key] = state[key] and [h for h in state[key][:100] if isinstance(h, str) and _LINK_ID.match(h)]
        laid[rid] = clean
    return {**{k: rules[k] for k in ("v", "seen") if _whole(rules.get(k), 0, 10**9)}, "set": laid, "own": list(own.values())}


def _rules_sent(record: dict, profile: dict, names: dict, steps: bool = True) -> dict:
    """The rules of a campaign as this reader is really sent them. Its links are
    read before its texts are cut to length: half a link looks like none, and
    keeps its name."""
    out = player_rules({**record, "tableRules": without_links(record["tableRules"], profile, names)}, steps)
    for state in out.get("set", {}).values():
        state.update((k, _heroes_among(state[k])) for k in ("only", "not") if state.get(k))
    return out


# path of a campaign: (what the files looked like, names of its links, ids in only/not, the heroes among them, ids of the rules, stamp)
_rules_shown: dict = {}


def _shown(campaign_id) -> tuple[frozenset, str | None]:
    """(the ids of the rules a player is shown in this campaign, their stamp).

    The stamp is for a phone to say which rules it has. It is made of what a
    player is sent, as somebody who plays nobody reads it, and of nothing else:
    a hidden name in it could be guessed at until the stamp fits. It is not made
    of the counts, or every step would say that the rules had changed."""
    if not isinstance(campaign_id, str) or not _LINK_ID.match(campaign_id):
        return frozenset(), None
    path = ROOT / "data" / "campaigns" / f"{campaign_id}.json"

    def looks(p):
        try:
            st = p.stat()
            return st.st_mtime_ns, st.st_size, st.st_ino
        except OSError:
            return None
    sig = (looks(path), looks(ROOT / "data" / "rules-dm" / path.name), looks(RULE_BOOK))
    had = _rules_shown.get(path)
    # What it says of others goes by them: a person who is shown, a hero who is gone.
    if had is None or had[0] != sig or _heroes_among(had[2]) != had[3] \
            or any(_link_name(kind, rid, EVERYBODY) != name for (kind, rid), name in had[1].items()):
        record = _read_by_id("campaigns", campaign_id)
        if record is None or _secret_rules(campaign_id) is None:
            return frozenset(), None           # not kept: a file that is in use is read the next time
        names, rules = {}, record.get("tableRules")
        laid = rules.get("set") if isinstance(rules, dict) else None
        asked = [h for s in (laid.values() if isinstance(laid, dict) else ()) if isinstance(s, dict)
                 for k in ("only", "not") if isinstance(s.get(k), list) for h in s[k]]
        try:
            view = _rules_sent({**record, "id": campaign_id}, EVERYBODY, names, steps=False) if "tableRules" in record else None
        except RecursionError:                 # as deep as this nobody is sent the campaign either
            return frozenset(), None
        ids = frozenset([*view.get("set", {}), *(r["id"] for r in view.get("own", []))]) if view else frozenset()
        text = json.dumps(view, sort_keys=True, ensure_ascii=False)
        had = (sig, names, asked, _heroes_among(asked), ids, None if view is None else hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:12])
        _rules_shown[path] = had
    return had[4], had[5]


def rules_in_sight() -> list:
    """Which rules players are shown, in every campaign: the log a phone holds
    is another log once one of them is shown or hidden."""
    found = ((p.stem, sorted(_shown(p.stem)[0])) for p in sorted((ROOT / "data" / "campaigns").glob("*.json")))
    return [x for x in found if x[1]]


def _rules_named(ev: dict) -> list:
    """The rules a line of the Story says it is from: beside its payload or in it."""
    return [x["rule"] for x in (ev, ev.get("payload")) if isinstance(x, dict) and x.get("rule") is not None]


def of_a_rule(ev: dict) -> bool:
    return ev.get("type") in RULE_LINES or bool(_rules_named(ev))


def _rule_heard(ev: dict) -> dict:
    """What a rule did, as a player is told it: a NEW line from known fields.
    Its name is not one of them, the screen has it with the rule; nor is a
    sentence, which could say what a setting of the DM's was moved to."""
    said = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
    rid = _rules_named(ev)[0]
    out = {"rule": rid}
    if isinstance(said.get("on"), bool):
        out["on"] = said["on"]
    if _heroes_among([said.get("hero")]):
        out["hero"] = said["hero"]
    if isinstance(said.get("dice"), str) and re.fullmatch(r"[0-9d+ -]{1,20}", said["dice"]):
        out["dice"] = said["dice"]
    out.update((k, said[k]) for k in ("day", "from", "to", "total", "nat") if _figure(said.get(k)))
    if isinstance(said.get("settings"), dict):
        rec = rule_book().get(rid)
        if rec is None:
            rules = (_read_by_id("campaigns", ev.get("campaignId")) or {}).get("tableRules")
            rec = next((r for r in _dicts(rules.get("own") if isinstance(rules, dict) else None) if r.get("id") == rid), {})
        settings = _values_seen(said["settings"], _settings_seen(rec.get("settings")))
        if settings:
            out["settings"] = settings
    return {**{k: ev[k] for k in ("id", "ts", "type", "cat", "v", "characterId", "campaignId", "sessionId", "fightId")
               if k in ev and (k != "characterId" or _heroes_among([ev[k]]))},
            "payload": out}


def may_be_secret(record: dict) -> bool:
    """May the DM keep this rule to themselves? Only when it changes no number on
    a hero's sheet and no player can press it: a phone cannot work with a rule it
    was not sent. Worked out here and never believed from the record. A hook that
    begins with "dm:" is a moment on the DM's screen. mayBeSecret() in
    app/core/tablerules.js is its twin."""
    hooks = record.get("hooks") or []
    if record.get("rules") or record.get("spend") or record.get("whose") == "player" or record.get("lock"):
        return False
    if any(s.get("rules") for s in _dicts(record.get("steps"))):
        return False
    if not isinstance(hooks, list) or any(not isinstance(h, str) or not h.startswith("dm:") for h in hooks):
        return False
    return record.get("kind") in ("effect", "tracker", "words") or bool(hooks)


def _odd_in(value) -> str | None:
    """What may stand nowhere in the rules of a table, or None. Walked with a
    list of its own: how deep it goes is up to whoever sent it."""
    left = [value]
    while left:
        here = left.pop()
        if isinstance(here, dict):
            if _NO_KEYS & here.keys():
                return "not saved: a rule of the table has a name in it that cannot be."
            if _changes_a_score(here):
                return RULE_REFUSED
            left.extend(here.values())
        elif isinstance(here, list):
            left.extend(here)
    return None


def _odd_rules(rules) -> str | None:
    """What is wrong with {set, own}, or None."""
    if rules is None:
        return None
    if not isinstance(rules, dict):
        return "not saved: the rules of the table cannot be read."
    laid, own = rules.get("set", {}), rules.get("own", [])
    if not isinstance(laid, dict) or not all(isinstance(s, dict) for s in laid.values()) \
            or not isinstance(own, list) or not all(isinstance(r, dict) for r in own):
        return "not saved: the rules of the table cannot be read."
    ids = [r.get("id") for r in own]
    if not all(isinstance(i, str) and _OWN_RULE.match(i) and i not in rule_book() for i in ids) or len(set(ids)) != len(ids):
        return "not saved: a rule of your own has an id that cannot be."
    return _odd_in(rules)


def refuse_rules(kind: str, record: dict, keys=None) -> str | None:
    """Why a campaign or a `rules-dm` is not saved, or None. `keys`: only those are new."""
    why = None
    if kind == "campaigns" and (keys is None or "tableRules" in keys):
        rules = record.get("tableRules")
        if (why := _odd_rules(rules)) or not rules:
            return why
        if any(r.get("hidden") or r.get("secret") or r.get("seen") == "secret" for r in rules.get("own", [])):
            return "not saved: a secret rule is not kept with what players are sent."
    if kind == "rules-dm" and (keys is None or "hidden" in keys):
        hidden = record.get("hidden")
        if (why := _odd_rules(hidden)):
            return why
        if hidden:
            why = _odd_secret(hidden.get("set", {}), hidden.get("own", []), record.get("id"))
    if kind == "rules-dm":             # what will be laid into a campaign one day
        why = why or next((odd for k in ("sets", "wait") if (keys is None or k in keys) and (odd := _odd_in(record.get(k)))), None)
    return why


def _odd_secret(laid: dict, own: list, campaign_id) -> str | None:
    """Why these rules cannot be the DM's own secret, or None. One that is only
    named is looked up, also in what the campaign shows: one of the DM's own that
    nobody can look up is refused. A name the app does not know (any more) passes:
    no player is sent a rule of that name."""
    book, ids = rule_book(), {*laid, *(r["id"] for r in own)}
    if any(i not in book for i in ids if not _OWN_RULE.match(i)) and not book:
        return "not saved: the app's own rules cannot be read, so nobody can say which may be secret."
    if any(_OWN_RULE.match(i) and not any(r["id"] == i for r in own) for i in laid):
        return "not saved: a rule of your own is kept secret with all that it says, and this one is only named."
    shown = (_read_by_id("campaigns", campaign_id) or {}).get("tableRules")
    shown = _dicts(shown.get("own") if isinstance(shown, dict) else None)
    if not all(may_be_secret(r) for r in [*own, *(book[i] for i in ids if i in book), *(r for r in shown if any(r.get("id") == i for i in ids))]):
        return "not saved: a rule that moves a number on a hero's sheet, or that a player presses, cannot be secret."
    return None


def redact_rules_dm(record: dict, profile: dict | None) -> dict | None:
    """The DM's own part of the rules of a table: no player is sent any of it."""
    return record if profile is None or profile.get("role") == "dm" else None


def redact_rule_counts(record: dict, profile: dict | None) -> dict | None:
    """The counts of the rules this campaign shows now, or None: there is none.
    Whoever has no seat is sent none: the record goes by the campaign's id."""
    if profile is None or profile.get("role") == "dm":
        return record
    if profile.get("role") == "unseated" or not isinstance(record, dict) or not isinstance(record.get("counts"), dict):
        return None
    shown = _shown(record.get("id"))[0]
    counts = {rid: c for rid in record["counts"] if rid in shown and (c := _counts_of(record, rid))}
    return {"id": record["id"], "counts": counts} if counts else None


# All that somebody without a seat is sent of a campaign. A field that is not
# here is not told, and in it nothing that says which book it is out of.
STRANGER_SEES = ("active", "day", "seed", "tableRules", "currentRegionId", "regions", "factions", "clocks", "createdAt", "updatedAt")
OF_A_BOOK = ("book", "adventure", "source", "sourceName", "sourceSlug")


def _without_book(record: dict) -> dict:
    return {k: v for k, v in record.items() if k not in OF_A_BOOK}


def player_life(life) -> dict | None:
    """What players keep of a campaign that is over: the last word, and what became
    of those the DM ticked. Nothing before it is finished and the DM turned it on.
    When it ended, what was saved, and that anybody else was written about, stay the DM's."""
    if not isinstance(life, dict) or not isinstance(life.get("finishedAt"), str) or not life["finishedAt"] or life.get("kept") is not True:
        return None
    fates = [{"name": f["name"], "words": f["words"]} for f in _dicts(life.get("fates"))
             if f.get("shown") is True and isinstance(f.get("name"), str) and isinstance(f.get("words"), str) and f["words"].strip()]
    word = life.get("lastWord")
    return {"over": True, "lastWord": word if isinstance(word, str) else "", "fates": fates}


# What a player is sent of a campaign, of a region and of a faction, field by field.
# Anything that is not here stays with the DM: a field somebody adds is hidden until
# it is written down here, and not shown until somebody remembers to take it out.
#
# day, seed and a region's terrain are there on purpose. The day's weather is an
# in-world fact that every screen works out from exactly those, and the seed
# predicts nothing but the sky. What a region costs is what a shop says anyway.
# looseBuild opens the choices of a hero past the rules, so Build asks for it. The
# name of the adventure stands in the list of campaigns on a phone; its file does not.
CAMPAIGN_FIELDS = ("id", "name", "active", "day", "seed", "currentRegionId", "looseBuild", "sourceName", "createdAt", "updatedAt")
REGION_FIELDS = ("id", "name", "terrain", "priceMod", "updatedAt")
FACTION_FIELDS = ("id", "name", "standing", "public", "colour", "updatedAt")
# Those that go out in a form of their own, below.
CAMPAIGN_CUT = ("regions", "factions", "clocks", "nextSession", "calendar", "time", "life", "board", "tableRules", "mapId")
# And what is known to be the DM's, with the reason. Only the test reads it: a field the app
# writes has to be in one of the three, so that somebody has decided about it.
CAMPAIGN_KEPT = {
    "lore": "DM prep", "encounterTemplates": "the ambush drawer", "ownEffects": "conditions nobody has met yet",
    "fromWorlds": "every town and faction of a map maker's file", "timeBack": "names clocks nobody was told of",
    "heard": "how far the DM read the reminders: it says there are some", "moves": "what the factions do off the screen",
    "timbres": "which monster sounds like what", "screen": "the scene, the road ahead, the rules being tried",
    "voice": "passages out of the book", "filed": "which sections of a book were filed as what",
    "questsLeft": "a thread's key is its words", "metLeft": "whom the party met and the DM left out",
    "ripples": "ties between factions nobody has met", "talks": "whose friend somebody is",
    "sourceSlug": "the book", "oldPeopleSeen": "a notice the DM has read",
    "worldHistory": "its seed gives the whole history, kept lines, hidden bloodlines and all",
    "realm": "which published world it is set in, by the DM's own pack",
}


@reads_links
def redact_campaign(record: dict, profile: dict | None) -> dict:
    """What a player may read of a campaign: the fields above, and no other.

    Hiding it in the UI leaves it in the payload, and a player with the network
    tab open reads exactly what the DM decided not to show. Factions the DM has
    not marked public are absent, and so is a secret clock: its label alone
    ("the ritual completes") is the spoiler.
    """
    if not isinstance(record, dict):
        return record
    if profile is None or profile.get("role") == "dm":
        return record
    out = {k: record[k] for k in CAMPAIGN_FIELDS if k in record}
    out["factions"] = [
        {**{k: f[k] for k in FACTION_FIELDS if k in f}, **_ties_for(f, profile)}
        for f in (record.get("factions") or [])
        if isinstance(f, dict) and f.get("public")
    ]
    out["regions"] = [{k: r[k] for k in REGION_FIELDS if k in r}
                      for r in (record.get("regions") or []) if isinstance(r, dict) and not region_hidden(r, record)]
    # Clocks: the players see the pressure the DM has chosen to show them.
    out["clocks"] = [
        {k: c[k] for k in CLOCK_FIELDS if k in c} for c in (record.get("clocks") or [])
        if isinstance(c, dict) and c.get("public")
    ]
    if "nextSession" in record:
        out["nextSession"] = player_next(record["nextSession"])
    if "calendar" in record:
        out["calendar"] = player_calendar(record["calendar"])
    minute = record.get("time")
    if isinstance(minute, int) and not isinstance(minute, bool) and 0 <= minute < 1440:
        out["time"] = minute
    # Of the end of a campaign players have what the DM gave them to keep.
    if (kept := player_life(record.get("life"))):
        out["life"] = kept
    # The board is the DM's until an entry says it is shown.
    if "board" in record:
        out["board"] = player_board(record)
    if "tableRules" in record:
        out["tableRules"] = _rules_sent(record, profile, {})
    # Only a hidden map's id: one that is gone was never a secret.
    if "mapId" in record:
        out["mapId"] = None if hidden_map(record["mapId"], profile) else record["mapId"]
    if profile.get("role") == "unseated":      # the name is for the table, and the id is made of it
        out = {"id": "the-adventure", "name": "The adventure", **{k: out[k] for k in STRANGER_SEES if k in out}}
    return out


# The only fields of a person that a player is ever sent. An adventure writes
# the name of its book on the people it brings in, and that is the DM's.
NPC_FIELDS = ("id", "name", "campaignId", "disposition", "firstMet", "where", "want", "portrait", "shown", "updatedAt")


@reads_links
def redact_npc(record: dict, profile: dict | None) -> dict:
    """Players meet the person, not the DM's page about them.

    An NPC filed out of a book carries the start of that page in `notes`, and
    one out of an adventure the book's name: only NPC_FIELDS go out.
    One the DM has not shown yet is None: absent, name, id and all. A person
    without `shown` was saved by 3.0.0, where everybody was visible.
    """
    if not isinstance(record, dict):
        return record
    if profile is None or profile.get("role") == "dm":
        return record
    if record.get("shown", True) is not True:
        return None
    return {**{k: record[k] for k in NPC_FIELDS if k in record}, **_ties_for(record, profile)}


# A page of the World book: lore, a place, a quest or a handout. The record and
# what each field means are at the top of app/core/pages.js. These are the only
# fields a player is ever sent, each only when it is of its type. `source` is
# the DM's: it names the book.
PAGE_KINDS = ("lore", "place", "quest", "handout", "event", "recap")
PAGE_FIELDS = {"id": str, "campaignId": str, "kind": str, "name": str,
               "regionId": str, "createdAt": str}
# When an event of the timeline is (app/core/timeline.js). An event's alone.
EVENT_FIELDS = {"day": int, "year": int, "when": str}
# The fields only a quest has. What is written in `told` the players are sent;
# a step says it for itself.
QUEST_STATES = {"rumour": "a rumour", "open": "open", "done": "done", "failed": "failed"}



def _says(text: str) -> bool:
    """Is there something to read in it? As trim() in the browser sees it."""
    return bool(text.replace("\ufeff", "").strip())


# GET /api/pages?light=1. `updatedAt` is there for the DM alone.
PAGE_LIGHT = ("id", "kind", "name", "shown", "campaignId", "updatedAt", "given")


@reads_links
def redact_page(record: dict, profile: dict | None) -> dict | None:
    """The page as this player's heroes may read it, or None: there is none.

    FAILS CLOSED, unlike redact_npc: only `shown: true` on a kind known here
    shows a page, and only to a seat. `shown` may also be a list of heroes: for
    anybody else there is no such page, so that what was told to one hero is
    not a new name on every phone. It comes back as true, and not as the list.
    A part is for the party, or for the heroes it names; one that is not for
    the reader is absent and nothing says so. The hero decides and not the
    seat, as in may_read_line. `who` comes back as "party" or the reader's own
    heroes, never who else can read it.

    THE PICTURE has readers of its own, `pictureWho`, in the same words as a
    part's `who`. It does not follow the parts: with one for the party and one
    for Ann, nobody could say whose the picture is. Missing or odd, it is the
    DM's. It is sent as its address, and serve.py gives the picture itself only
    to whoever is given the address here.

    A HANDOUT that holds nothing for this reader is None, name and all: a
    letter to Ann is not announced to Bo. A part with no words in it is nothing. `given`, the last time the DM put it
    on the phones, is for the heroes it was given to; `ago` is how many seconds
    that is, by this computer's clock and only while it runs.
    """
    if profile is None or profile.get("role") == "dm":
        return record
    if not isinstance(record, dict) or profile.get("role") != "player" \
            or record.get("kind") not in PAGE_KINDS:
        return None
    mine = [h for h in profile.get("characterIds") or [] if isinstance(h, str)]
    shown = record.get("shown")
    if shown is not True and not (isinstance(shown, list) and any(h in shown for h in mine)):
        return None
    out = {k: record[k] for k, t in PAGE_FIELDS.items()
           if isinstance(record.get(k), t) and not isinstance(record[k], bool)}

    def readers(who):
        """"party", those of this reader's heroes it names, or nothing."""
        if who == "party":
            return who
        return [h for h in mine if h in who] if isinstance(who, list) else []

    if isinstance(record.get("picture"), dict) and readers(record.get("pictureWho")):
        out["picture"] = record["picture"]
    parts = record.get("parts")
    out.update(shown=True, parts=[])
    for part in parts if isinstance(parts, list) else []:
        if not isinstance(part, dict) or not isinstance(part.get("text"), str):
            continue
        who = readers(part.get("who"))
        if who:
            out["parts"].append({"id": str(part.get("id") or ""), "text": part["text"], "who": who})
    if record["kind"] == "handout" and "picture" not in out and not any(_says(p["text"]) for p in out["parts"]):
        return None
    given = record.get("given")
    if isinstance(given, dict) and isinstance(given.get("id"), str) and readers(given.get("who")):
        out["given"] = {"id": given["id"], "at": str(given.get("at") or "")}
        if given["id"] in _given:
            out["given"]["ago"] = int(time.monotonic() - _given[given["id"]])
    if record["kind"] == "quest":
        _add_quest(out, record, profile, mine)
    if record["kind"] == "event":
        out.update((k, record[k]) for k, t in EVENT_FIELDS.items()
                   if isinstance(record.get(k), t) and not isinstance(record[k], bool))
    if record["kind"] == "recap":
        # It opens by itself once another session than the one it tells of is on.
        if type(record.get("night")) is int:
            out["night"] = record["night"]
        # Shown while one was played, it waits for the next, like that one's own.
        data = read()
        now = session_now(data)
        out["opens"] = bool(data.get("open")) and (now is None or now not in (record.get("sessionId"), record.get("shownIn")))
    return out


_given: dict = {}


def just_given(record: dict) -> None:
    """The DM put this page on the phones now."""
    given = record.get("given")
    if isinstance(given, dict) and isinstance(given.get("id"), str):
        _given[given["id"]] = time.monotonic()


def _add_quest(out: dict, record: dict, profile: dict, mine: list) -> None:
    """What this player may know of a quest beside its name and its parts.

    FAILS CLOSED: a field is sent only when `told` names it, and the giver and
    the place only while the player may read those too, because their ids are
    made out of names. Nothing says that there is more.

    `threads` is what lets a phone see that its own open thread is this quest.
    The key of a thread is its words, so a secret's goes only to the hero who
    wrote it; a promise, a quest and a rumour are lines the whole party reads.
    """
    out.pop("regionId", None)
    told = record.get("told")
    told = [t for t in told if isinstance(t, str)] if isinstance(told, list) else []

    def text(key: str) -> str:
        return record[key] if key in record and isinstance(record[key], str) else ""

    if "reward" in told and text("reward").strip():
        out["reward"] = text("reward")
    if "giver" in told and text("giverId") \
            and not hidden_from(profile, "npcs", _read_by_id("npcs", text("giverId"))):
        out["giverId"] = text("giverId")
    if "where" in told:
        if text("regionId"):
            out["regionId"] = text("regionId")
        place = _read_by_id("pages", text("placeId"))
        # Only a place: two quests that name each other would never end.
        if isinstance(place, dict) and place.get("kind") == "place" \
                and not hidden_from(profile, "pages", place):
            out["placeId"] = text("placeId")
    steps = record.get("steps")
    out["steps"] = [{"id": str(s.get("id") or ""), "text": s["text"], "done": s.get("done") is True}
                    for s in (steps if isinstance(steps, list) else [])
                    if isinstance(s, dict) and s.get("shown") is True
                    and isinstance(s.get("text"), str) and s["text"].strip()]
    if "state" not in told or text("state") not in QUEST_STATES:
        return
    out["state"] = text("state")
    seen = {s["id"] for s in out["steps"]}
    threads = record.get("threads")
    threads = [t for t in (threads if isinstance(threads, list) else [])
               if isinstance(t, dict) and isinstance(t.get("key"), str)
               and (t.get("kind") in ("quest", "promise", "rumour")
                    or (t.get("kind") == "secret" and t.get("characterId") in mine))]
    # One that is a step they may not see is theirs again only when the whole
    # quest is over, and then without a word of the step.
    over = text("state") in ("done", "failed")
    threads = [{k: t[k] for k in ("key", "kind", "stepId") if k in t and (k != "stepId" or t[k] in seen)}
               for t in threads if over or "stepId" not in t or t["stepId"] in seen]
    if threads:
        out["threads"] = threads


def _quest_line(ev: dict, profile: dict, cache: dict) -> dict | None:
    """The line that a quest changed state, as this player may read it.

    The line is written with the id alone. Whoever may see the quest and its
    state gets the name with it, and for anybody else there is no line.
    """
    payload = ev.get("payload")
    rid = payload.get("questId") if isinstance(payload, dict) else None
    state = payload.get("state") if isinstance(payload, dict) else None
    if not isinstance(rid, str) or not isinstance(state, str) or state not in QUEST_STATES:
        return None
    if rid not in cache:
        page = _read_by_id("pages", rid)
        cache[rid] = redact_page(page, profile) if page else None
    quest = cache[rid]
    if not quest or quest.get("kind") != "quest" or "state" not in quest:
        return None
    return dict(ev, payload={"questId": rid, "state": state},
                summary=f"{quest.get('name') or 'A quest'}: {QUEST_STATES[state]}")


def _read_by_id(kind: str, rid) -> dict | None:
    """The person, page or map of that id, or None when nobody can read it."""
    if not isinstance(rid, str) or not _LINK_ID.match(rid) or ".." in rid:
        return None
    try:
        return {"maps": read_map, "pages": read_page}.get(kind, read_record)(
            ROOT / "data" / kind / f"{rid}.json")
    except (OSError, Damaged):
        return None


_LINKED = {"npc": "npcs", "page": "pages", "map": "maps"}


def _opens_for_players(pin: dict, profile: dict, cache: dict) -> bool:
    """May this player read the person, page, map, region or faction it opens?

    FAILS CLOSED, like _campaign_subject_is_public: an id carries a name
    ("npc-baron-vex"), so a link nobody can judge is one nobody is sent.
    `cache` is one dict for each map answered.
    """
    kind, rid = pin.get("linkKind"), pin.get("linkId")
    if not isinstance(rid, str):
        return False
    if isinstance(kind, str) and kind in _LINKED:
        key = (kind, rid)
        if key not in cache:
            # By the rule of that kind and no other. Only a map's own pins are
            # left out of it: two maps may open each other.
            rec = _read_by_id(_LINKED[kind], rid)
            cache[key] = not hidden_from(
                profile, _LINKED[kind], {**rec, "pins": []} if kind == "map" and rec else rec)
        return cache[key]
    if kind not in ("region", "faction"):
        return False
    if "campaigns" not in cache:
        cache["campaigns"] = []
        for path in (ROOT / "data" / "campaigns").glob("*.json"):
            try:
                cache["campaigns"].append(read_record(path))
            except (OSError, Damaged):
                continue
    found = [(x, c) for c in cache["campaigns"] if isinstance(c, dict)
             for x in c.get(f"{kind}s") or [] if isinstance(x, dict) and x.get("id") == rid]
    return bool(found) and all(not region_hidden(x, c) if kind == "region" else x.get("public") for x, c in found)


# --------------------------------------------------------------------------
# a record and its picture: a map's, and a page's
# --------------------------------------------------------------------------
#
# A page's is `picture`, on disk and in a backup, and no list or single answer
# holds it: GET /api/pages?whole=1 does, for the DM's backup.
#
# On disk, in a backup and in GET /api/maps a map is whole: `image` is the
# picture as a data: address, the shape 3.0.0 wrote. GET /api/maps/<id> leaves
# that out and says where it is, because the record is read again each time a
# pin moves and the picture is a thousand times the size of the rest.
#
# What a browser may be told a picture is. Anything else, an SVG above all, can
# hold a script, and opened from this address it would run as the app. Those go
# out as nameless bytes, and the app shows them only inside an <img>.
PICTURE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp", "image/avif",
                 "image/bmp"}
_DATA_URL = re.compile(r"data:([a-z]+/[a-z0-9.+-]+)((?:;[a-z0-9-]+=[^;,]*)*)(;base64)?,",
                       re.IGNORECASE)


# Where each kind that has a picture keeps it.
PICTURE_FIELD = {"maps": "image", "pages": "picture"}


def picture_of(rec, field: str = "image") -> tuple[str, bytes] | None:
    """(type, bytes) of the picture a record holds, or None when it holds none
    this can read: a map may also name a picture on the web."""
    image = rec.get(field) if isinstance(rec, dict) else None
    head = _DATA_URL.match(image) if isinstance(image, str) else None
    if not head:
        return None
    try:
        body = unquote_to_bytes(image[head.end():])
        return head[1].lower(), base64.b64decode(body, validate=True) if head[3] else body
    except ValueError:
        return None


def light_record(kind: str, rec, rid: str):
    """The record with the address of its picture in place of the picture. A
    kind that has none comes back as it is."""
    field = PICTURE_FIELD.get(kind)
    if field is None or not isinstance(rec, dict):
        return rec
    held = picture_of(rec, field)
    if held is None:
        # Only this function says where a picture is. An address off the disk is not one.
        return {k: x for k, x in rec.items() if k != "picture"} \
            if isinstance(rec.get("picture"), dict) else rec
    v = hashlib.sha256(rec[field].encode("utf-8", "surrogatepass")).hexdigest()[:24]
    return {**{k: x for k, x in rec.items() if k != field},
            "picture": {"v": v, "type": held[0],
                        "url": f"/api/{kind}/{quote(rid)}/picture?v={v}"}}


_light_read: dict = {}


def _read_light(kind: str, path: Path) -> dict:
    """The record as light_record leaves it, from memory while its file is as
    it was. Every map is looked at to say which of them a player may know of,
    and each file is as big as its picture; one hidden page saved makes every
    phone ask for the list, and there may be 2,000. Whoever is given one must
    not change it."""
    try:
        st = path.stat()
        sig = (st.st_mtime_ns, st.st_size, st.st_ino)
        had = _light_read.get(path)
        if had is None or had[0] != sig:
            had = _light_read[path] = (sig, light_record(kind, read_record(path), path.stem))
        return had[1]
    except (OSError, Damaged):
        _light_read.pop(path, None)
        raise


def read_map(path: Path) -> dict:
    return _read_light("maps", path)


def read_page(path: Path) -> dict:
    return _read_light("pages", path)


# GET /api/maps?light=1: every map by name, without its picture or its pins.
# `opens` is the maps its pins lead to, `party` whether the flag is on it. Made
# from what the reader may see, so a player gets neither for a hidden pin.
MAP_LIGHT = ("id", "name", "shown", "campaignId", "order", "createdAt", "updatedAt")


def list_map(rec: dict) -> dict:
    pins = rec.get("pins")
    pins = [p for p in pins if isinstance(p, dict)] if isinstance(pins, list) else []
    return {**{k: rec[k] for k in MAP_LIGHT if k in rec},
            "opens": sorted({p["linkId"] for p in pins if p.get("linkKind") == "map"
                             and isinstance(p.get("linkId"), str)}),
            "party": any(p.get("kind") == "party" for p in pins)}


def map_place(path: Path) -> tuple:
    """Where a map comes in the list, as mapsOf in app/core/campaign.js has it.
    A player gets the list in this order, and never the number."""
    try:
        rec = read_map(path)
        n = rec.get("order")
    except (OSError, Damaged, AttributeError):
        return float("-inf"), "", path.stem
    return (n if type(n) in (int, float) else -1, str(rec.get("createdAt") or ""), str(rec.get("id") or ""))


_LINK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")


@reads_links
def redact_map(record: dict, profile: dict | None) -> dict | None:
    """Players see only revealed pins, and never a pin's DM note.

    WHICH MAPS: `shown` on the map alone decides, as for a person. Missing is
    visible, because 3.0.0 had one map and everybody saw it. A map added beside
    another is saved with `shown: false`, and for a player it is None: no name,
    no id, no picture. Putting it on the table saves `shown: true` first
    (putOnTable in app/core/campaign.js), and it stays so when another map
    takes its place, since they have seen it, until the DM hides it again.

    The map image itself is shared - a table looks at the same map. What the
    DM has not revealed simply is not in the payload, so there is nothing
    for a curious network tab to find. `tell` is what the DM wrote for them
    to read. What a pin opens is named only when they can read that too.

    Serve.py asks this one who may have the picture as well: whoever is given
    no `image` here is refused it there. Whoever has no seat is given no picture.
    """
    if not isinstance(record, dict):
        return record
    if profile is None or profile.get("role") == "dm":
        return record
    if record.get("shown", True) is not True:
        return None
    unseated = profile.get("role") == "unseated"
    if unseated and str(record.get("id")).startswith("map-camp-"):
        return None                            # an older campaign's first map: its id is made of the adventure's name
    # Its place in the DM's list: a gap in the numbers is a map nobody told them of.
    out = {k: v for k, v in record.items() if k != "order"}
    if unseated:
        out.pop("image", None)                 # a table's map is for the table
        out.pop("picture", None)
    cache: dict = {}
    out["pins"] = [
        {k: v for k, v in p.items() if k != "note"
         and (k not in ("linkId", "linkKind") or _opens_for_players(p, profile, cache))}
        for p in (record.get("pins") or [])
        if isinstance(p, dict) and p.get("revealed")
    ]
    return out


# What a player sees of every kind of record there is: a function that takes
# (record, profile) and answers what is left of it, or None when the record is
# not for them at all; or OPEN, said out loud. A kind that is not in here is
# refused by serve.py and fails tests/test_private.py, so a new one cannot be
# readable because nobody thought about it.
OPEN = "open"


def redact_prep(record: dict, profile: dict | None) -> dict | None:
    """A prep sheet (app/core/prep.js) is the DM's. FAILS CLOSED: there is
    nothing in it for anybody else, whatever it says."""
    return record if profile is None or profile.get("role") == "dm" else None


def redact_realm(record: dict, profile: dict | None) -> dict | None:
    """What the DM gathered of a published world (app/core/realm.js), lines of
    their books among it, is the DM's. FAILS CLOSED, as above."""
    return record if profile is None or profile.get("role") == "dm" else None


def redact_drawer(record: dict, profile: dict | None) -> dict | None:
    """What lies in the DM's drawer (app/modes/dm/drawer.js) is the DM's, and
    the only place that says what a veiled thing is. FAILS CLOSED, as above."""
    return record if profile is None or profile.get("role") == "dm" else None


# The kinds with things in them that every player may read.
PACKS = {"characters", "chests"}
# All that may be known of a thing until the DM says what it is. VEIL_KEYS in
# app/core/veil.js is the same list, and says what the token `veil` is.
VEIL_KEYS = ("id", "name", "kind", "qty", "category", "weight", "damage", "properties", "mastery", "ac",
             "strength", "stealth", "base", "equipped", "costCp", "text", "note", "veil")


def plain_veils(record: dict) -> dict:
    """The hero or the chest as it may be written: a veiled thing keeps what it
    looks like and its token, and nothing else, whoever sent it.

    The second lock and not the first: the desk builds such a thing out of its
    look and never sends more. What makes no sense here is left as it is.
    """
    pack = record.get("inventory") if isinstance(record, dict) else None
    if not isinstance(pack, list):
        return record

    def plain(it):
        if not isinstance(it, dict) or "veil" not in it:
            return it
        if not isinstance(it["veil"], str) or not it["veil"]:
            return {k: v for k, v in it.items() if k != "veil"}
        return {k: v for k, v in it.items()
                if k in VEIL_KEYS and (v is None or isinstance(v, (str, int, float)))}

    return {**record, "inventory": [plain(it) for it in pack]}


# From this regard up a shop shows friends what it keeps under the counter.
# The same number as `friendly` in REPUTE, app/modes/shop/pricing.js;
# tests/test_market.py holds the two together.
SHOP_FRIENDLY_FROM = 2
# Below this the keeper will not hear an offer; pricing.js has the same steps.
SHOP_HAGGLES_FROM = -1
# As haggled() and haggleRules() in pricing.js have them: a loss never leaves
# a hero more than fifteen dearer, and no DM allows more than thirty off.
HAGGLE_LOWEST, HAGGLE_USUAL, HAGGLE_MOST = -15, 20, 30
# `ways` of haggling, as WAYS in app/modes/shop/market.js has them, and the
# bounds a DM's DC is held to.
HAGGLE_WAYS = ("persuasion", "intimidation", "deception")
HAGGLE_DC = (5, 30)
# What the party spends in a shop, in copper, before good custom raises its
# regard: `custom` of TRADE in app/modes/shop/market.js. A size nobody knows is
# a town. tests/test_counter.py holds the two together.
SHOP_MARK = {"hamlet": 2500, "village": 10000, "town": 50000, "city": 200000}
# The most a counter could ask is under this many times the price on the shelf:
# the dearest region (2), an unfriendly keeper (1.1), haggling lost (1.15) and
# everybody buying it (1.5).
SHOP_DEAREST = 4


def shop_standing(record: dict) -> int:
    """The regard the DM set, -10 to 10, as the app reads it.

    A number and nothing else: no "3", no true, no infinity out of a file
    somebody mended by hand. Those are neutral.
    """
    said = record.get("standing")
    if type(said) is int:
        return max(-10, min(10, said))
    if type(said) is float and math.isfinite(said):
        return math.floor(max(-10.0, min(10.0, said)) + 0.5)       # as Math.round does
    return 0


def _is_number(said) -> bool:
    """A number as the app has them: not "3", not true, and not one too long for it."""
    try:
        return type(said) in (int, float) and math.isfinite(said)
    except OverflowError:
        return False


def _copper(said) -> float:
    """A sum of money out of a line or a record: a number, or 0."""
    return said if _is_number(said) else 0


def shop_regard(record: dict, spent: float) -> int:
    """The regard in effect, for prices and for haggling: good custom raises
    the one the DM set by a step, and by no more. regardNow() in
    app/modes/shop/market.js does the same sum for the DM's desk.

    `spent` is all the copper that ever went over this counter. What is kept
    for friends does not go by this but by shop_standing: a line in the Story
    may be made up, so none of them may open a secret.
    """
    now = shop_standing(record)
    custom = record.get("custom")
    custom = custom if isinstance(custom, dict) else {}
    if custom.get("on") is False or record.get("factionId"):
        return now
    size = record.get("size")
    mark = SHOP_MARK.get(size if isinstance(size, str) else "", SHOP_MARK["town"])
    if spent - _copper(custom.get("from")) < mark:
        return now
    # Hostile sells nothing, and above revered there is nothing.
    for upto, raised in ((-6, now), (-2, -1), (1, SHOP_FRIENDLY_FROM), (5, 6)):
        if now <= upto:
            return raised
    return now


def shop_spent(shop_id) -> float:
    """The copper spent in a shop since good custom is counted. Nothing until
    somebody who has read the Story says otherwise: serve.py puts its own here."""
    return 0


def spent_by(ev: dict) -> tuple | None:
    """(shop, copper) when this line counts as good custom, or None. A purchase
    from before 3.9 has no `good`, and counts for none."""
    said = ev.get("payload")
    if ev.get("type") != "purchase" or not isinstance(said, dict) \
            or not isinstance(said.get("good"), str) or not isinstance(said.get("shopId"), str):
        return None
    return said["shopId"], _copper(said.get("priceCp"))


def haggle_limits(record: dict) -> tuple[bool, int]:
    """Whether a shop haggles at all, and the most it takes off.

    Where the DM's number is one the app would have to guess at, this is the
    widest a shop can be: the app holds the price to its own reading anyway,
    and nothing a player's own screen writes is refused by mistake.
    """
    rules = record.get("haggle")
    rules = rules if isinstance(rules, dict) else {}
    most = rules.get("most")
    if most is None or most == "":
        most = HAGGLE_USUAL
    elif type(most) is int:
        most = max(0, min(HAGGLE_MOST, most))
    elif type(most) is float and math.isfinite(most):
        most = math.floor(max(0.0, min(float(HAGGLE_MOST), most)) + 0.5)
    else:
        most = HAGGLE_MOST
    return rules.get("on") is not False, most


@reads_links
def redact_shop(record: dict, profile: dict | None) -> dict:
    """A shop as a player may read it: the shelf, the prices, the DM's limits
    on haggling and how the keeper regards the party.

    Not the goods kept back for friends while the party is not one: a name on
    a list that is not drawn is still a name somebody can read. And never the
    faction the shop follows. An id is made out of a name, and the faction may
    be one the players have not heard of; the regard is on the shop itself,
    which is all a price needs. Nor `custom`: it holds what the party had spent
    when the DM last spoke, and whether the DM lets that count. `regard`, the
    one in effect, is sent in its place, for every shop.
    """
    if not isinstance(record, dict) or profile is None or profile.get("role") == "dm":
        return record
    out = {k: v for k, v in record.items() if k not in ("factionId", "custom")}
    out["regard"] = shop_regard(record, shop_spent(record.get("id")))
    if shop_standing(record) < SHOP_FRIENDLY_FROM and isinstance(record.get("stock"), list):
        out["stock"] = [i for i in record["stock"] if not (isinstance(i, dict) and i.get("reserve"))]
    return out


@reads_links
def redact_trade(record: dict, profile: dict | None) -> dict | None:
    """A trade is its two players' and the DM's, and the log in it the DM's."""
    if profile is None or profile.get("role") == "dm":
        return record
    import trading                                             # noqa: PLC0415
    try:
        age = time.time() - datetime.fromisoformat(str(record.get("ended")).replace("Z", "+00:00")).timestamp()
    except (ValueError, OverflowError):
        age = float("inf")
    return trading.for_player(record, profile.get("characterIds") or [], age)


@reads_links
def redact_chest(record: dict, profile: dict | None) -> dict | None:
    """What the party owns together is for everybody with a seat, at the table
    of its campaign. The chest of another one is not there."""
    if profile is None or profile.get("role") == "dm":
        return record
    data = read()
    if profile.get("role") == "unseated" or not isinstance(record, dict) \
            or data.get("open") and record.get("id") != (data.get("campaignId") or "party"):
        return None
    import trading                                             # noqa: PLC0415
    return trading.chest_for_player(record)


@reads_links
def redact_custom(record: dict, profile: dict | None) -> dict | None:
    """The DM's own monsters, items and spells are everybody's to look up, but for
    those kept back (`dmOnly`), as what an adventure brought in is: their names
    alone tell the story. One without a seat is not told which book it is out of."""
    if profile is None or profile.get("role") == "dm":
        return record
    if not isinstance(record, dict) or record.get("dmOnly"):
        return None
    return record if profile.get("role") != "unseated" else _without_book(record)


def redact_monster(record: dict, profile: dict | None) -> dict | None:
    """As above. What it takes to hit one is told in the fight, when the DM turns
    that on (redact_encounter), and not on this road. For every monster: one
    without it would say that it waits in the next fight."""
    out = redact_custom(record, profile)
    if out is None or profile is None or profile.get("role") == "dm":
        return out
    return {k: v for k, v in out.items() if k not in ("ac", "acNote")}


SPELL_BOOK = Path(__file__).resolve().parent.parent / "app" / "data" / "compendium" / "spells.json"


def _spell_key(name) -> str:
    """slug() in app/core/rules2024.js, by which every screen finds a spell. A
    name with no such letter in it goes by itself."""
    said = " ".join(unicodedata.normalize("NFC", str(name)).lower().split())      # an accent may be a letter of its own
    return re.sub(r"[^a-z0-9]+", "-", said).strip("-") or said


_book_spells: list = []


def _spells_of_the_book() -> frozenset:
    if not _book_spells:
        try:
            _book_spells.append(frozenset(_spell_key(r["name"]) for r in json.loads(SPELL_BOOK.read_text(encoding="utf-8"))))
        except (OSError, ValueError, KeyError, TypeError):
            return frozenset()
    return _book_spells[0]


class _AllBut(frozenset):
    """Every key there is, but for these."""

    def __contains__(self, key) -> bool:
        return bool(key) and not super().__contains__(key)

    def __bool__(self) -> bool:
        return True


def _spells_held_back():
    """What the spells that the DM keeps back are called, as keys: by their own
    name and by every other (`sameAs`). A name that the book or a shown spell
    has too tells nothing, and stays. While a file cannot be read nobody can say
    what it is called, so then every name is held but those that are known to be shown."""
    held, shown, called, unread = set(), set(_spells_of_the_book()), [], False
    for path in list((ROOT / "data" / "custom-spells").glob("*.json")):
        rec = what_decides(path)
        if rec is None:
            unread = unread or path.exists()   # one that is gone by now is no secret
            continue
        key, other = _spell_key(rec.get("name") or ""), _spell_key(rec.get("sameAs") or "")
        if other:
            called.append((key, other, rec.get("dmOnly")))
        if rec.get("dmOnly"):
            held |= {key, other}
        elif not other:
            shown.add(key)
    held -= shown
    for _ in called:                           # another name of another name is one of it too
        more = {a for a, b, _ in called if b in held} - shown - held
        if not more:
            break
        held |= more
    if unread:
        return _AllBut(shown | {a for a, b, back in called if not back and a not in held and b in shown})
    return held - {""}


# How fine the time of a folder is taken to be: one that was written to just now may be again, with the same time.
_FOLDER_TICK = 50_000_000


def _held_now(seen: dict):
    """_spells_held_back() for one answer, whose dict `seen` is. It is worked
    out again when a spell is saved meanwhile: a class that was saved after its
    secret spell may be in the same answer."""
    try:
        at = (ROOT / "data" / "custom-spells").stat().st_mtime_ns
    except OSError:
        at = None
    if "held" not in seen or seen.get("held at") != at or seen.get("held new"):
        seen.update({"held at": at, "held new": at is not None and abs(time.time_ns() - at) < _FOLDER_TICK, "held": _spells_held_back()})
    return seen["held"]


def _names_spells(value) -> bool:
    if isinstance(value, dict):
        return bool(value.get("spellList") or value.get("byLevel")) or any(_names_spells(v) for v in value.values())
    return isinstance(value, list) and any(_names_spells(v) for v in value)


def _without_spells(value, held):
    """`value` with no spell of `held` in a class's list or in a table of the
    spells that come by level, wherever in it they are. A level may hold one
    text for a list of one: the screens read that too."""
    def kept(rows):
        many = rows if isinstance(rows, list) else [rows]
        left = [r for r in many if _spell_key((r.get("name") if isinstance(r, dict) else r) or "") not in held]
        return rows if len(left) == len(many) else left
    if isinstance(value, list):
        return [_without_spells(v, held) for v in value]
    if not isinstance(value, dict):
        return value
    out = {k: _without_spells(v, held) for k, v in value.items()}
    if out.get("spellList"):
        out["spellList"] = kept(out["spellList"])
    if isinstance(out.get("byLevel"), dict):   # a level that is left with nothing would say that there is something
        out["byLevel"] = {at: rows for at, names in out["byLevel"].items() if (rows := kept(names)) or not names}
    return out


@reads_links
def redact_homebrew(record: dict, profile: dict | None, seen: dict | None = None) -> dict | None:
    """The rules everybody plays by, open to all, but for the names of spells
    that the DM keeps back: a class or a feature may list one. What the DM wrote
    in a text of it is as they wrote it. `seen` is one dict for each answer."""
    if profile is None or profile.get("role") == "dm" or not _names_spells(record):
        return record
    return _without_spells(record, held) if (held := _held_now({} if seen is None else seen)) else record


@reads_links
def redact_item(record: dict, profile: dict | None, seen: dict | None = None) -> dict | None:
    """The DM's own item: kept back whole, or shown with the same spells left out as in a class."""
    record = redact_custom.__wrapped__(record, profile)
    return record if record is None else redact_homebrew.__wrapped__(record, profile, seen)


# --------------------------------------------------------------------------
# a talk
# --------------------------------------------------------------------------
#
# A talk (`scenes`, app/core/scenes.js) is the DM's: what the person feels, the
# DC, what they object to and have not said, what would move them. A phone is
# sent the few things below while the talk is on, and hears nothing of one that
# is only prepared. The list is the contract's, foundry-gym/contracts/G5-artifacts.md.
#
# What a player's move may hold. The words are those of app/data/social.json,
# and tests/test_social.py holds the two together.
APPROACH_SKILLS = {
    "appeal": ("persuasion", "performance", "animal handling"), "bargain": ("persuasion",), "threaten": ("intimidation",),
    "deceive": ("deception",), "evidence": ("persuasion", "investigation"), "probe": ("insight",)}
STANCES = ("guarded", "sincere", "pressing")
FINDS = ("motivation", "pitfall", "objection")
TOKEN_KINDS = ("evidence", "favour", "secret", "force", "prep")
PREPARE = "prepare"                # "I prepared for this": words for the DM, and no roll
SOCIAL_MOVE = "social_move"
MOVE_LONG = 200                    # a claim, what is said, a token, and what the added dice were
THROW_LONG = 40
LEAN_MOST, LEAN_LONG = 8, 60
MOVES_WAITING = 10                 # of one hero's in one talk, before the DM has seen any
TALK_OVER = "This talk is over."
MOVE_USED = "The DM used that already."
MOVES_ENOUGH = "The DM has enough moves of yours to look at for now. Send this one later."


def _dicts(value) -> list:
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def live_here(record, data: dict | None = None) -> bool:
    """Is this a talk the open table is having? One left open by another
    campaign's table is not, and with no table open there is none."""
    if not isinstance(record, dict) or record.get("state") != "live":
        return False
    data = read() if data is None else data
    return bool(data.get("open")) and (record.get("campaignId") or None) == (data.get("campaignId") or None)


@reads_links
def redact_scene(record: dict, profile: dict | None) -> dict | None:
    """A talk as this player may know it, or None: there is none.

    FAILS CLOSED, and a new object out of a list: a field somebody adds to a
    talk is the DM's until it is written here. An objection has no id and no
    number, or a gap would say that one is held back. Somebody of the cast whom
    this reader may not see is "Someone".
    """
    if profile is None or profile.get("role") == "dm":
        return record
    if profile.get("role") != "player" or not live_here(record):
        return None
    mine = [h for h in profile.get("characterIds") or [] if isinstance(h, str)]

    def ours(key: str) -> list:
        return [x for x in _dicts(record.get(key)) if isinstance(x.get("heroId"), str) and x["heroId"] in mine]

    def texts(x: dict, *keys: str) -> dict:
        return {k: x[k] for k in keys if isinstance(x.get(k), str)}

    out = texts(record, "id", "state", "title", "campaignId", "updatedAt", "liveAt")
    if not out.get("updatedAt", "").strip():
        out["updatedAt"] = "0"
    speaker, people, cast = record.get("speaker"), record.get("people"), record.get("cast")
    names = [(npc, _link_name("people", npc, profile) if isinstance(npc, str) else GAP)
             for npc in (cast if isinstance(cast, list) else [])]
    out["cast"] = [{"name": "Someone" if name == GAP else name, "speaking": npc == speaker} for npc, name in names]
    if _whole(record.get("patience"), 0, 5):
        out["patienceBand"] = "plenty" if record["patience"] >= 3 else "thin" if record["patience"] == 2 else "last"
    out["objections"] = [{**texts(o, "text"), "answered": o.get("answered") is True}
                         for o in _dicts(record.get("objections")) if o.get("shown") is True]
    person = people.get(speaker) if isinstance(people, dict) and isinstance(speaker, str) else None
    person = person if isinstance(person, dict) else {}
    out["found"] = [{"kind": kind, **texts(x, "approach", "text")}
                    for kind, key in (("motivation", "motivations"), ("pitfall", "pitfalls"))
                    for x in _dicts(person.get(key)) if x.get("found") is True]
    out["helped"], out["simple"] = record.get("helped") is True, record.get("simple") is True
    out["tokens"] = [texts(t, "id", "kind", "text") for t in ours("tokens")]
    out["played"] = [t["token"]["id"] for t in ours("turns")
                     if isinstance(t.get("token"), dict) and isinstance(t["token"].get("id"), str)]
    out["heard"] = [texts(h, "id", "what") for h in ours("heard")]
    if record.get("showInterest") is True and _whole(record.get("interest"), 0, 5):
        out["interest"] = record["interest"]
    return out


def _refuse_social_move(ev: dict, profile: dict | None) -> str | None:
    """Why a player may not send the DM this move, or None. What hangs on the
    talk itself is asked by refuse_talk(), later and under the lock."""
    said, hero = ev.get("payload"), ev.get("characterId")
    if profile is None or profile.get("role") != "player":
        return "a move in a talk is from a player at the table"
    if not isinstance(hero, str) or hero not in (profile.get("characterIds") or []):
        return "only the player of that hero can speak for them"
    if not isinstance(said, dict) or not all(isinstance(x, str) and _LINK_ID.match(x) for x in (hero, ev.get("id"))) \
            or not isinstance(ev.get("ts"), str) or len(ev["ts"]) > 40:
        return "that is no move of a talk"

    def text(value, most: int = MOVE_LONG) -> bool:
        return isinstance(value, str) and bool(value.strip()) and len(value) <= most

    way, token, throw, lean = (said.get(k) for k in ("approach", "token", "throw", "lean"))
    if token is not None and not (
            isinstance(token, dict) and isinstance(token.get("kind"), str) and token["kind"] in TOKEN_KINDS
            and text(token.get("text"))
            and (token.get("id") is None or isinstance(token["id"], str) and len(token["id"]) <= 128)):
        return "that cannot be played in a talk"
    if any(not isinstance(said.get(k), (str, type(None))) or len(said.get(k) or "") > MOVE_LONG for k in ("claim", "say", "from")):
        return f"that is too long: {MOVE_LONG} letters is the most"
    if way == PREPARE:
        if token is None or token["kind"] != "prep":
            return "write what you prepared"
        if any(said.get(k) is not None for k in
               ("stance", "find", "skill", "bonus", "dice", "total", "lean", "added", "from", "throw")):
            return "something prepared is not rolled for"
        return None
    if not isinstance(way, str) or way not in APPROACH_SKILLS:
        return "that is no way to go about a talk"
    if said.get("stance") not in STANCES:
        return "that is no manner to say it in"
    if said.get("find") not in FINDS and (way == "probe" or said.get("find") is not None):
        return "that does not say what the Probe is after"
    if said.get("skill") not in APPROACH_SKILLS[way]:
        return "that is not a skill for it"
    total = said.get("total")
    if not _whole(said.get("bonus"), -10, 30) or total is not None and not _whole(total, -10, 60) \
            or said.get("added") is not None and not _whole(said["added"], -40, 60) \
            or total is None and not _two_dice(said.get("dice")):
        return "that is not a roll"
    if throw is not None and not text(throw, THROW_LONG):
        return "that does not say which throw it was"
    if lean is not None and not (isinstance(lean, dict) and all(
            isinstance(lean.get(k), list) and len(lean[k]) <= LEAN_MOST and all(text(x, LEAN_LONG) for x in lean[k])
            for k in ("up", "down"))):
        return "that does not say what helps or hinders the roll"
    return None


def _two_dice(dice) -> bool:
    return isinstance(dice, list) and len(dice) == 2 and all(_whole(d, 1, 20) for d in dice)


def plain_move(ev: dict) -> dict:
    """The line with what is known here and nothing else a browser put in it.
    What was not said is null. How the person stands to the hero is the DM's to
    say, so `attitude` is no field of it."""
    if ev.get("type") != SOCIAL_MOVE:
        return ev
    said = ev["payload"]

    def trimmed(key: str):
        return said[key].strip() if isinstance(said.get(key), str) else None

    out = {k: trimmed(k) for k in ("sceneId", "approach", "stance", "find", "skill", "claim", "say", "from", "throw")}
    out.update({k: said.get(k) for k in ("bonus", "total", "added")})
    out["help"] = None if said.get("help") is None else said["help"] is True
    out["dice"] = list(said["dice"]) if _two_dice(said.get("dice")) else None
    token, lean = said.get("token"), said.get("lean")
    out["token"] = {k: token[k].strip() for k in ("id", "kind", "text") if isinstance(token.get(k), str)} if token else None
    out["lean"] = {k: [x.strip() for x in lean[k]] for k in ("up", "down")} if lean else None
    line = {k: ev[k] for k in ("id", "ts", "type", "characterId")}
    if isinstance(ev.get("campaignId"), str):
        line["campaignId"] = ev["campaignId"][:128]
    return {**line, "cat": "social", "v": 2, "payload": out}


def refuse_talk(ev: dict) -> str | None:
    """Why the talk this move is for does not take it, or None. One that is not
    there, one that is not on and one of another table are the same answer."""
    said = ev["payload"]
    record = _read_by_id("scenes", said["sceneId"])
    if not live_here(record):
        return TALK_OVER
    done = [h for h in _dicts(record.get("heard")) if h.get("heroId") == ev["characterId"] and h.get("what") == "done"]
    return MOVE_USED if said["throw"] and any(h.get("throw") == said["throw"] for h in done) else None


def moves_waiting(ev: dict, sent: dict) -> int:
    """How many moves of this hero the DM has not looked at yet in the talk this
    one is for. `sent` is what serve.py found in the log, by hero and id."""
    record = _read_by_id("scenes", ev["payload"]["sceneId"]) or {}
    heard = {h.get("id") for h in _dicts(record.get("heard")) if isinstance(h.get("id"), str)}
    return sum(1 for (hero, line), said in sent.items() if hero == ev["characterId"] and line not in heard
               and said.get("sceneId") == ev["payload"]["sceneId"])


# Somebody at the table who plays nobody: what they may read, every player may.
# A recap is drafted from that (GET /api/events?as=p-everybody), and seat_of knows it.
EVERYBODY = {"id": "p-everybody", "name": "Everybody", "role": "player", "colour": None, "characterIds": []}


PLAYER_SEES = {
    "characters": OPEN,          # a hero is on the table for all to read, but for giving.veiled()
    "campaigns": redact_campaign,
    "npcs": redact_npc,
    "pages": redact_page,
    "preps": redact_prep,
    "realms": redact_realm,
    "drawer": redact_drawer,
    "trades": redact_trade,
    "chests": redact_chest,
    "maps": redact_map,
    "encounters": redact_encounter,
    "scenes": redact_scene,      # a talk that is on, and little of it
    "rules-dm": redact_rules_dm,
    "rule-counts": redact_rule_counts,
    "shops": redact_shop,        # the shelf and its prices, less what is kept for friends
    "homebrew": redact_homebrew,  # the rules everybody plays by, less the spells kept back
    "custom-monsters": redact_monster,    # a shared bestiary, like the bundled one
    "custom-items": redact_item,
    "custom-spells": redact_custom,
    "profiles": OPEN,            # who is at the table: a name and a colour
}


def rule_for(kind: str):
    """The rule of a kind for ONE answer: what it has to look up for a list is
    looked up once for the list, and not for each record in it."""
    rule = PLAYER_SEES.get(kind)
    if rule not in (redact_homebrew, redact_item):
        return rule
    seen: dict = {}
    return lambda record, profile: rule(record, profile, seen)


# Kinds whose rule can answer None. Even the id of such a record is a secret,
# because ids are made out of names ("npc-baron-vex").
HIDES_WHOLE = {"npcs", "pages", "preps", "maps", "trades", "chests", "drawer", "scenes", "rules-dm", "rule-counts", "realms",
               "custom-monsters", "custom-items", "custom-spells"}
# Kinds no player hears of at all, not even that one was saved.
DMS_OWN = {"preps", "drawer", "rules-dm", "realms"}


def hidden_from(profile: dict | None, kind: str, record: dict | None) -> bool:
    """Must this reader not even learn that the record is there?

    `record` is None when it is gone or cannot be read, and then nobody can
    say, so it is hidden.
    """
    if kind not in HIDES_WHOLE or profile is None or profile.get("role") == "dm":
        return False
    return record is None or getattr(
        PLAYER_SEES[kind], "__wrapped__", PLAYER_SEES[kind])(record, profile) is None


def unnamed(value):
    """`value` without the id of its campaign or of a map, at any depth, for
    whoever has no seat: they are made of the campaign's name. The first map of
    an older campaign is `map-<its id>`, and is named where it is gone, too."""
    if isinstance(value, dict):
        return {k: unnamed(v) for k, v in value.items() if k not in ("campaignId", "mapId")}
    return [unnamed(v) for v in value] if isinstance(value, list) else value


def hidden_map(rid, profile: dict | None) -> bool:
    """Is there a map of this id that the reader must not learn of?"""
    rec = _read_by_id("maps", rid)
    return rec is not None and hidden_from(profile, "maps", {**rec, "pins": []})


# Events the DM authors about the WORLD, which is where the prep lives. The
# rest of the log is the players' own play - their rolls, their purchases,
# their promises - and redacting that would take the Chronicle away from the
# people whose story it is.
# Why a standing moved is the DM's to tell: the clock may be a secret one.
# What a talk's turn came to, with its DC, is the DM's too.
# When the game ran, and a deed the DM did not give, are the DM's own notes.
_WORLD_ONLY = {"section_filed", "clock_effect", "social_turn", "play_marked", "deed_passed"}
_WORLD_GATED = {"clock_advanced": "clocks", "faction_standing": "factions", "price_changed": "regions"}

# What the DM alone may author. Named HERE rather than read from the event's
# own `cat` field, because that field arrives in the request body and is
# therefore worth nothing - trusting it would be the profileId mistake with
# a different spelling.
WORLD_TYPES = {
    "day_advanced", "clock_advanced", "faction_standing", "region_moved",
    "campaign_founded", "section_filed", "price_changed", "quest_state",
    "clock_effect", "note_shown", "traded", "item_known",
    "social_turn", "social_end", "rumour_heard", *RULE_LINES,
    "play_marked", "deed_passed", "deed_awarded",
}


def not_theirs(ev: dict, profile: dict) -> bool:
    """What happened with an effect is the server's to write. Only that one
    ended is also a player's to say, of their own hero: their rest did it. And
    whose night it was is theirs to say of nobody else: a count may fall by it."""
    if ev.get("type") in ("effect_given", "effect_gained", "effect_back"):
        return True
    return ev.get("type") in ("effect_ended", "rest_long") and ev.get("characterId") not in (profile.get("characterIds") or [])


def own_aims(events: list, profile: dict) -> None:
    """On the stage an attack says which foe it is for, and the DM's page walks its
    hero there (app/modes/dm/lanes.js). A player says that of their own hero only:
    from a line about anybody else the aim is taken off, and the line is kept."""
    own = profile.get("characterIds") or []
    for ev in events:
        payload = ev.get("payload")
        if isinstance(payload, dict) and "aim" in payload and (ev.get("characterId") not in own or not isinstance(payload["aim"], str) or len(payload["aim"]) > 64):
            ev["payload"] = {k: v for k, v in payload.items() if k != "aim"}


def _campaign_subject_is_public(campaign_id, kind, payload, cache) -> bool:
    """Is the clock/faction this event is about one the players may see?

    FAILS CLOSED. An event we cannot resolve - no campaignId, a deleted
    campaign, a label that matches nothing - is treated as secret. The cost
    of a false negative is a missing line in a log; the cost of a false
    positive is the DM's ambush on the players' screens.

    `cache` is one dict per request. Without it a party arguing in a busy
    session re-reads the same campaign file once per event.
    """
    if not campaign_id or not isinstance(payload, dict):
        return False
    if campaign_id in cache:
        record = cache[campaign_id]
    else:
        path = ROOT / "data" / "campaigns" / f"{campaign_id}.json"
        try:
            record = read_record(path)
        except (OSError, Damaged):
            record = None
        cache[campaign_id] = record
    if not isinstance(record, dict):
        return False

    # Prefer the id. Older events carry only the LABEL, which is exactly the
    # thing that must not travel - matching on it here is how those events
    # get judged at all, and it never puts the label back on the wire.
    want_id = payload.get("clockId") if kind == "clocks" else payload.get("factionId")
    want_name = payload.get("clock") if kind == "clocks" else payload.get("name")
    if kind == "regions":
        # Prices of a region were everybody's to hear of before any was hidden.
        return not any(region_hidden(r, record) for r in record.get("regions") or []
                       if isinstance(r, dict) and r.get("id") == payload.get("regionId"))
    for item in (record.get(kind) or []):
        if not isinstance(item, dict):
            continue
        if want_id and item.get("id") == want_id:
            return bool(item.get("public"))
        if not want_id and want_name and item.get("label", item.get("name")) == want_name:
            return bool(item.get("public"))
    return False


# Quiet for this long and the next thing logged is another night. Tables get
# left open for weeks: "one session per opened table" would be one session.
SESSION_GAP = 6 * 3600


def stamp_events(events: list, profile: dict | None, idle: float, ours: bool = False) -> list:
    """Say which campaign, session and fight each new event belongs to.

    The server says it because the server is the one that knows. No screen
    ever set a session, most never set a campaign, and a total cannot be told
    apart afterwards from fields nobody wrote (NIGHT-2). `idle` is how many
    seconds the log has been quiet.

    A player's own word for any of the three is replaced. The DM's campaign
    and fight are kept when given: they may be preparing another world, and
    their fight starts a moment before the shared record says so.

    `unmet` comes as the rows of the DM's page that no player may know of, and
    is kept as a mark on a line that tells of one: event_is_there(). With no
    table too, for the log is read on phones once there is one. GIVER among
    them: only who laid the effect is to be left out. A player's page has no
    say in it, but what the server writes about a player's act (`ours`) has.
    """
    try:
        fight = read_record(ROOT / "data" / "encounters" / "current.json")
    except (OSError, ValueError):
        fight = None
    lined = unmet(fight)
    if profile is None:
        return [_marked(ev, lined) for ev in events]
    with _lock:
        data = read()
        if not data.get("open"):
            return [_marked(ev, lined) for ev in events]
        # Closing up the morning after ends last night; it is not a new one.
        closing = all(e.get("type") == "session_end" for e in events)
        if not data.get("sessionId") or ((idle > SESSION_GAP or data.get("sessionOver")) and not closing):
            data["sessionId"] = "s-" + secrets.token_hex(6)
            data.pop("sessionOver", None)
            _write(data)
        elif idle > SESSION_GAP:
            data["sessionOver"] = True      # that was last night's end, a moment ago
            _write(data)
    fight_id = fight.get("fightId") if isinstance(fight, dict) and fight.get("started") else None
    dm = profile.get("role") == "dm"
    campaign = data.get("campaignId")
    out = []
    for ev in events:
        ev = dict(ev, sessionId=data["sessionId"])
        if campaign and not (dm and ev.get("campaignId")):
            ev["campaignId"] = campaign
        ev["fightId"] = (dm and ev.get("fightId")) or fight_id
        out.append(_marked(ev, lined) if dm else _marked(ev, []) if ours else {k: v for k, v in ev.items() if k != "unmet"})
    return out


GIVER = "giver"


def _marked(ev: dict, lined: list) -> dict:
    """Before the start a line may name somebody no player has met. It stays the DM's."""
    ev = dict(ev)
    page = ev.pop("unmet", None)
    veil = isinstance(page, list) and GIVER in page
    if not ev.get("fightId") and _tells_of(_no_giver(ev) if veil else ev, [*lined, *_dicts(page)]):
        ev["unmet"] = True
    elif veil:
        ev["unmet"] = GIVER
    return ev


def _no_giver(ev: dict) -> dict:
    """The line of an effect as a player reads it, who has not met whoever laid it."""
    import giving                                              # noqa: PLC0415
    said = ev.get("payload")
    return {**{k: v for k, v in ev.items() if k not in ("unmet", "summary")},
            "payload": {**(said if isinstance(said, dict) else {}), "from": giving.NOBODY["name"]}}


# What a fight writes about whoever has no sheet. Without a hero and before the
# start it is about somebody of the line-up, also where it does not say whom.
_FIGHT_LINES = {"damage_dealt", "damage_taken", "healed", "kill", "downed", "condition_gained", "condition_cleared",
                "concentration_broken", "concentration_back", "effect_given", "effect_gained", "effect_ended", "effect_back"}


def _tells_of(ev: dict, rows: list) -> bool:
    """Does this line of the DM's tell of one of these rows? What the DM tells
    of the world or of a person is theirs to tell, whoever is called the same."""
    kind = ev.get("type")
    if not rows or kind in OWN_WORDS or kind in WORLD_TYPES and kind not in RULE_LINES:
        return False
    if kind in _FIGHT_LINES and not ev.get("characterId"):
        return True
    # A hero on the foes' side is known to their own player, whose line this is.
    # A line has at most 60 letters of a name.
    names = {n for c in rows if isinstance(c.get("name"), str) for n in (c["name"], c["name"][:60])
             if not (c.get("kind") == "pc" and c.get("characterId") and c["characterId"] == ev.get("characterId"))}
    said = ev.get("payload")
    said = [x for v in said.values() for x in (v if isinstance(v, list) else [v])] if isinstance(said, dict) else []
    return any(isinstance(x, str) and x in names for x in said)


# What a player may know about a fight as a whole. How hard it was, and what
# it was worth, are the DM's.
_FIGHT_PUBLIC = ("combatants", "round", "rounds", "outcome", "standing", "day")


# --------------------------------------------------------------------------
# lines with readers of their own
# --------------------------------------------------------------------------
#
# What a player writes in their own words carries `for`: "me", "dm" (them and
# the DM) or "party". None at all is a line from before there was a choice, or
# one the app wrote by itself, and those are the party's.
#
# The log is never rewritten, so changing it later is another event of the
# type below, naming the line by its hero, id and time (an id alone starts
# again at e1 with every page). Those events are never handed to a reader.
READERS = ("me", "dm", "party")
HAS_READERS = ("secret_learned", "secret_used", "journal")   # not a set: a type off the disk may be a list
READERS_CHANGED = "readers_changed"
# Whether a hero comes to the next session.
SESSION_ANSWER = "session_answer"
ANSWERS = ("yes", "maybe", "no")
ANSWER_LONG = 200
# What a player suggests to the DM, and what became of it: "kept" or "read".
# Always the writer's and the DM's, whatever the line says and whatever a later
# line says about it. They are in no answer that did not ask for them by type,
# or as a backup, so they are in nobody's story and no total.
SUGGESTED = ("suggestion", "suggestion_answered")
SUGGESTION_LONG = 600
SUGGESTIONS_WAITING = 10          # of one seat's, before the DM has seen any
# A check the DM asks the phones for: the call, a hero's total, and its end. One
# line for each hero asked, read by the DM and that hero's own player. A DC that
# the DM keeps is in none of them, because _refuse_check does not take it.
CHECK_CALLED, CHECK_ANSWERED, CHECK_CLOSED = "check_called", "check_answered", "check_closed"
CHECKS = (CHECK_CALLED, CHECK_ANSWERED, CHECK_CLOSED)
# The keys of SKILLS in app/core/rules2024.js; tests/test_check_call.py compares them.
CHECK_SKILLS = (
    "acrobatics", "animal handling", "arcana", "athletics", "deception", "history", "insight", "intimidation",
    "investigation", "medicine", "nature", "perception", "performance", "persuasion", "religion", "sleight of hand",
    "stealth", "survival")
CHECK_TRIES = 12                  # second tries of one throw: Tactical Mind, Heroic Inspiration, a lent die
# All that is said to the DM like that, beside the Story.
ASIDES = (*SUGGESTED, SESSION_ANSWER, SOCIAL_MOVE, *CHECKS)
# What a hero says and does in the Story. A player writes these for their own
# hero only. Dice, blows and coin are left alone: they are arithmetic, and the
# fight writes some of them about somebody else.
OWN_WORDS = HAS_READERS + (
    "npc_met", "npc_relationship", "dialogue_beat", "choice_made", "promise_made", "promise_kept",
    "promise_broken", "quest_step", "quest_complete", "location_visited",
    "inspiration_gained", "inspiration_spent",
    # That a hero began to make a thing. That it is finished is not here: the DM
    # writes that for a player's hero when the day turns.
    "making_begun")


def line_key(ev: dict, line: dict) -> tuple:
    """Whose line, and which. `line` holds its id and time."""
    return str(ev.get("characterId")), str(line.get("id")), str(line.get("ts"))


def readers_of(ev: dict, changed: dict) -> str:
    """Who reads this line now. A word nobody knows is the narrowest one."""
    if ev.get("type") in ASIDES:
        return "dm"
    if ev.get("type") not in HAS_READERS:
        return "party"
    said = changed.get(line_key(ev, ev), ev.get("for"))
    return "party" if said is None else said if said in READERS else "me"


def may_read_line(ev: dict, profile: dict | None, changed: dict, own: str = "") -> bool:
    """Is this line for this reader?

    The hero decides whose it is, not the seat: a player gets a new seat each
    time they join, and then claims the same hero.

    With no table there is nobody to tell apart, so `own` is the hero in hand
    asking for their own. "*" is everything, for a backup. It counts for the
    DM and for this computer with no table open; serve.py sees to that.
    """
    if own == "*":
        return True
    if ev.get("type") == READERS_CHANGED:
        return False
    who = readers_of(ev, changed)
    if who == "party":
        return True
    hero = ev.get("characterId")
    if profile is None or profile.get("role") == "dm":
        return who == "dm" or bool(own and hero == own)
    return isinstance(hero, str) and hero in (profile.get("characterIds") or [])


# What a player says into the fight: the total of a save the DM asked for, and
# "I react". The DM's screen acts on both, so each is for the hero of the
# player who sends it and for nobody else's, and is small.
FIGHT_WORDS = ("save_rolled", "reaction_called", "stepped")
FIGHT_WORD_LONG = 60


def _refuse_fight_word(ev: dict, profile: dict) -> str | None:
    """Why a player may not write this line into the fight, or None."""
    if ev.get("characterId") not in (profile.get("characterIds") or []):
        return "only the player of that hero answers for them"
    said = ev.get("payload")
    if not isinstance(said, dict):
        return "that does not say what was rolled"
    if ev["type"] == "save_rolled":
        total, nat = said.get("total"), said.get("nat")
        if not isinstance(said.get("call"), str) or isinstance(total, bool) \
                or not isinstance(total, int) or not -20 <= total <= 99:
            return "a save is a whole number, for the save that was asked"
        if nat is not None and (isinstance(nat, bool) or not isinstance(nat, int) or not 1 <= nat <= 20):
            return "a d20 shows 1 to 20"
        if said.get("by") not in ("player", "hand"):
            return "a save is rolled here or typed from real dice"
    if ev["type"] == "stepped":
        # Where a hero walks on the squares. The DM's page moves them, and says by how much it was too far.
        to = said.get("to")
        if not isinstance(to, list) or len(to) != 2 or not all(_whole(n, 0, 59) for n in to) or not isinstance(ev.get("fightId"), str):
            return "a step goes to a square of the fight"
    for key in ("who", "what"):
        word = said.get(key)
        if word is not None and (not isinstance(word, str) or len(word) > FIGHT_WORD_LONG):
            return "that is too long to call across a table"
    return None


# What a cast says to the DM: `ask` on a "spell_cast" line. The DM's fight makes
# a save of it, so it is small, whole, and from the player of that hero.
ABILITIES = ("str", "dex", "con", "int", "wis", "cha")
DAMAGE_TYPES = ("acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic", "piercing",
                "poison", "psychic", "radiant", "slashing", "thunder")
ASK_PARTS = 3
_SPELL_ID = re.compile(r"[a-z0-9-]{1,60}\Z")


def _whole(said, low: int, high: int) -> bool:
    """A whole number as it was written: 15.0, "15" and true are none."""
    return isinstance(said, int) and not isinstance(said, bool) and low <= said <= high


def _asked(ev: dict) -> dict | None:
    """The `ask` of a cast with what is known and nothing else, or None."""
    line = ev.get("payload")
    ask = line.get("ask") if isinstance(line, dict) else None
    if not isinstance(ask, dict) or not isinstance(ask.get("save"), str) or ask["save"] not in ABILITIES \
            or not _whole(ask.get("dc"), 1, 40):
        return None
    sent = ask.get("damage")
    damage = [{"amount": p["amount"], "type": p.get("type")} for p in (sent if isinstance(sent, list) else [])[:ASK_PARTS]
              if isinstance(p, dict) and _whole(p.get("amount"), 0, 999)
              and (p.get("type") is None or (isinstance(p["type"], str) and p["type"] in DAMAGE_TYPES))]
    out = {"save": ask["save"], "dc": ask["dc"], "half": ask.get("half") is True, "damage": damage}
    if _whole(ask.get("targets"), 1, 20):
        out["targets"] = ask["targets"]
    if isinstance(ask.get("spellId"), str) and _SPELL_ID.match(ask["spellId"]):
        out["spellId"] = ask["spellId"]
    return out


def plain_ask(ev: dict) -> dict:
    """A cast with its `ask` made plain. One that is not sound is taken off,
    and the line stays: the cast did happen."""
    line = ev.get("payload")
    if ev.get("type") != "spell_cast" or not isinstance(line, dict) or "ask" not in line:
        return ev
    ask = _asked(ev)
    return dict(ev, payload={**{k: v for k, v in line.items() if k != "ask"}, **({"ask": ask} if ask else {})})


_DC_RULES = re.compile(r'"type"\s*:\s*"(?:spell_dc|ability_set|ability_increase)"')


def _own_rules_reach_a_dc() -> bool:
    """Does any homebrew here change a save DC or a score? Then nobody here
    can say what a DC is at most."""
    for path in (ROOT / "data" / "homebrew").glob("*.json"):
        try:
            if _DC_RULES.search(path.read_text(encoding="utf-8")):
                return True
        except (OSError, UnicodeDecodeError):
            return True
    return False


def dc_range(hero) -> tuple[int, int] | None:
    """The lowest and the highest spell save DC this hero could have, or None
    when that cannot be told.

    The sheet's own number is worked out in the browser (derive.js), from more
    than is known here: feats, the background, what is worn. So this is a range,
    and an honest cast is always in it. The DM's screen has the sheet and says
    when the two differ.
    """
    if not isinstance(hero, dict) or odd_level(hero):
        return None
    scores = []
    for part in ("abilities", "abilityBonuses"):
        if not isinstance(hero.get(part) or {}, dict):
            return None
    for ab in ABILITIES:
        base, more = (hero.get("abilities") or {}).get(ab, 10), (hero.get("abilityBonuses") or {}).get(ab, 0)
        if not _is_number(base) or not _is_number(more):
            return None
        scores.append(base + more)
    level = max(1, min(20, total_level(hero)))
    ten = 8 + 2 + (level - 1) // 4
    # What the background and every Ability Score Improvement up to here could
    # add to one score, 20 at most; an epic boon and a capstone go over that.
    grown = 1 + level // 4 + (level >= 6) + 2 * (level >= 10)
    best = max(max(scores), min(20, max(scores) + 2 * grown)) + (5 if level >= 19 else 0)
    rows = hero.get("inventory")
    rows = [i for i in rows if isinstance(i, dict)] if isinstance(rows, list) else []
    more = 1 if any(str(c.get("class")).lower() == "sorcerer" for c in hero.get("classes") or []) else 0
    if any(i.get("attuned") or i.get("effects") or i.get("attunement") is False for i in rows):
        best, more = max(best, 30), more + 2            # a score that an item sets, and the Robe of the Archmagi
    return ten + math.floor((min(scores) - 10) / 2), ten + math.floor((best - 10) / 2) + more


def _refuse_ask(ev: dict, others: set) -> str | None:
    """Why a player may not ask the DM for this save, or None."""
    hero = ev.get("characterId")
    if not isinstance(hero, str) or not hero:
        return "choose your hero first, so that the cast has a caster"
    if hero in others:
        return "only the player of that hero asks the DM for a save"
    ask = _asked(ev)
    span = dc_range(_read_by_id("characters", hero)) if ask else None
    if span and not span[0] <= ask["dc"] <= span[1] and not _own_rules_reach_a_dc():
        return "that is not a save DC this hero could have"
    return None


def refuse_readers(events: list, profile: dict | None) -> str | None:
    """Why these new events may not be written like this, or None.

    A `for` on somebody else's hero would hide a line from the person it is
    about, and one on a roll would hide the roll from the table. Without a
    `for`, a line in another player's name is still not this player's to write.
    A hero nobody holds is free: one made at the forge says so before it is
    claimed.
    """
    others: set = set()
    if profile is not None and profile.get("role") != "dm":
        others = {cid for p in (read().get("profiles") or {}).values() if p["id"] != profile["id"]
                  for cid in p.get("characterIds") or []}
    for ev in events:
        if ev.get("type") == NOTE_SHOWN:
            who = ev.get("for")
            if who != "party" and not (isinstance(who, list) and who and all(isinstance(h, str) for h in who)):
                return "that does not say who was told"
            continue
        if ev.get("type") == WORD:
            why = _refuse_word(ev, profile)
            if why:
                return why
            continue
        kind = ev.get("type")
        if isinstance(kind, str) and kind.strip().lower() == WORD:
            return "that is no word the table knows"        # "Word" would go to everybody
        if isinstance(kind, str) and kind not in CHECKS and kind.strip().lower() in CHECKS:
            # "Check_Answered", "check_answered ": no screen reads it as a check, and
            # no rule of a check was asked about it. It is not a line of any kind.
            return NO_CHECK
        if kind == "roll" and str(ev.get("characterId")) in others:
            # The DM's desk counts a roll of the log as that hero's total for a check.
            return "that hero has another player, and only they roll for them"
        if ev.get("type") in ASIDES:
            why = {SESSION_ANSWER: _refuse_answer, SOCIAL_MOVE: _refuse_social_move,
                   **dict.fromkeys(CHECKS, _refuse_check)}.get(ev["type"], _refuse_suggestion)(ev, profile)
            if why:
                return why
            continue
        if ev.get("type") in OWN_WORDS and str(ev.get("characterId")) in others:
            return "that hero has another player, and only they write their lines"
        if ev.get("type") in ("inspiration_gained", "inspiration_spent") and isinstance(ev.get("payload"), dict) \
                and ev["payload"].get("by") is not None and profile is not None and profile.get("role") != "dm":
            return "only the DM says what the DM gave"
        if ev.get("type") == "npc_relationship" and str(ev.get("id")).startswith("scn-") \
                and profile is not None and profile.get("role") != "dm":
            # The end of a talk writes its lines under ids made of the talk's, and
            # leaves out what is there already: this would stand in place of the DM's.
            return "how a talk ended is the DM's to write"
        if ev.get("type") in FIGHT_WORDS and profile is not None and profile.get("role") != "dm":
            why = _refuse_fight_word(ev, profile)
            if why:
                return why
        # The DM's screen says a Ritual aloud, fight or no fight, so it is held to its caster.
        if ev.get("type") == "spell_cast" and isinstance(ev.get("payload"), dict) and ev["payload"].get("ritual") \
                and str(ev.get("characterId")) in others:
            return "only the player of that hero says that they cast a Ritual"
        if ev.get("type") == "spell_cast" and isinstance(ev.get("payload"), dict) and ev["payload"].get("ask") \
                and profile is not None and profile.get("role") != "dm":
            why = _refuse_ask(ev, others)
            if why:
                return why
        # Said by the DM's screen, which has the Armor Class. A phone is told the word and never the number.
        if ev.get("type") == "hit_told" and profile is not None and profile.get("role") != "dm":
            return "only the DM says if it hits"
        # The DM's fight puts a hit on whoever it was for, in that hero's name.
        if ev.get("type") in ("attack", "attack_damage", "spell_cast") and isinstance(ev.get("payload"), dict) \
                and (ev["payload"].get("parts") or ev["payload"].get("hits") or ev["payload"].get("missed")) and str(ev.get("characterId")) in others:
            return "only the player of that hero rolls their hits"
        if ev.get("type") == READERS_CHANGED:
            line = ev.get("payload")
            if not isinstance(line, dict) or line.get("for") not in READERS \
                    or not isinstance(line.get("id"), str) or not isinstance(line.get("ts"), str):
                return "that does not say which line, or who may read it"
        elif ev.get("for") is None:
            continue
        elif ev.get("type") not in HAS_READERS:
            return "only a secret or a journal line can be private"
        elif ev["for"] not in READERS:
            return "a line is for me, for the DM or for the party"
        if ev.get("type") == "secret_used" and ev["for"] in ("dm", "party") and profile is not None \
                and profile.get("role") == "dm" and isinstance(ev.get("characterId"), str) and ev["characterId"]:
            # A secret that was played in a talk: the DM's screen ends the talk
            # and says so for the hero, to those who read the secret itself.
            continue
        if profile is not None and not ev.get("characterId"):
            return "choose your hero first, so that the line has a writer"
        if profile is not None and ev.get("characterId") not in (profile.get("characterIds") or []):
            return "only the player of that hero decides who reads the line"
    return None


COUNTER = ("purchase", "haggle")


def _is_whole(said) -> bool:
    return _is_number(said) and said == math.floor(said)


def _refuse_purchase(said: dict, shelf) -> str | None:
    """Why this is no purchase off that shelf, or None.

    The coin counts: it raises the shop's regard. So a price is one that a
    counter could have asked. The very price is not held to, because the DM may
    have moved it while the coin was on the table. An old line may say none.
    """
    rows = [i for i in shelf if isinstance(i, dict)] if isinstance(shelf, list) else []
    row = next((i for i in rows if isinstance(said.get("stockKey"), str) and i.get("key") == said["stockKey"]), None)
    if row is None:
        return "that is not on the shelf of this shop"
    if "priceCp" in said:
        paid = said["priceCp"]
        # Nothing is sold for less than a copper, whatever the shelf says.
        if not _is_whole(paid) or not 0 <= paid <= max(1, SHOP_DEAREST * _copper(row.get("priceCp"))):
            return "that is not a price this shop could ask"
    return None


def _refuse_haggle(said: dict, record: dict, regard: int) -> str | None:
    """Why this is no haggling with that keeper, or None.

    A line without a `way` is from a phone that still runs an older app, and
    was Persuasion. What it does say has to agree with itself: a way that
    failed is shut for the day, so a loss is not called a win.
    """
    on, most = haggle_limits(record)
    if not on or regard < SHOP_HAGGLES_FROM:
        return "the keeper of this shop does not haggle"
    won = said.get("attitude")
    if not _is_number(won) or not HAGGLE_LOWEST <= won <= most:
        return "that is further than the keeper of this shop goes"
    if "way" not in said:
        return None
    if said["way"] not in HAGGLE_WAYS:
        return "nobody haggles in that way"
    dc, roll, success = said.get("dc"), said.get("roll"), said.get("success")
    if not _is_whole(dc) or not HAGGLE_DC[0] <= dc <= HAGGLE_DC[1] or not _is_whole(roll) \
            or success is not (roll >= dc):
        return "that does not say how the haggling went"
    return None


def refuse_counter(events: list, profile: dict | None) -> str | None:
    """Why a player may not write these purchases or this haggling, or None.

    A shelf and a price are worked out from these lines (standing() in
    stock.js), so one that is made up is a thing sold that nobody bought, or a
    price nobody won. A hero buys and haggles for themselves only; what is
    bought is on the shelf this player is shown, at a price it could have; and
    haggling ends where the DM and the regard in effect say. The die itself was
    rolled on the player's own screen, and nobody here saw it.

    A shop that is not kept is one player's own stall and no business of
    anybody else's. With NO TABLE OPEN there is no profile and nothing is
    asked; the DM writes what they like.
    """
    if profile is None or profile.get("role") == "dm":
        return None
    mine = profile.get("characterIds") or []
    shops: dict = {}
    spent: dict = {}                    # with what these very lines spend, in their order
    for ev in events:
        if ev.get("type") not in COUNTER:
            continue
        if not isinstance(ev.get("characterId"), str) or ev["characterId"] not in mine:
            return "only the player of that hero buys and haggles for them"
        said = ev.get("payload")
        sid = said.get("shopId") if isinstance(said, dict) else None
        if not isinstance(sid, str):
            continue                    # no shop's shelf or price is worked out from it
        if sid not in shops:
            shops[sid] = _read_by_id("shops", sid)
            spent[sid] = shop_spent(sid)
        shop = shops[sid]
        if not isinstance(shop, dict):
            continue
        if ev["type"] == "purchase":
            why = _refuse_purchase(said, redact_shop(shop, profile).get("stock"))
            spent[sid] += (spent_by(ev) or (sid, 0))[1]
        else:
            why = _refuse_haggle(said, shop, shop_regard(shop, spent[sid]))
        if why:
            return why
    return None


def _refuse_answer(ev: dict, profile: dict | None) -> str | None:
    """As _refuse_suggestion, for whether a hero comes to the next session."""
    said = ev.get("payload")
    if profile is None or profile.get("role") != "player":
        return "only a player at the table says whether their hero comes"
    if not isinstance(ev.get("characterId"), str) or ev["characterId"] not in (profile.get("characterIds") or []):
        return "only the player of that hero can answer for them"
    if not isinstance(said, dict) or said.get("answer") not in ANSWERS \
            or not isinstance(said.get("nextId"), str) or not _LINK_ID.match(said["nextId"]):
        return "that does not say which session, or whether they come"
    if not isinstance(said.get("word", ""), str) or len(said.get("word", "")) > ANSWER_LONG:
        return f"that is too long: {ANSWER_LONG} letters is the most"
    return None


def plain_answer(ev: dict) -> dict:
    """The line with what is known here and nothing else a browser put in it."""
    if ev.get("type") != SESSION_ANSWER:
        return ev
    said = ev["payload"]
    out = {k: ev[k][:128] for k in ("id", "ts", "type", "characterId", "campaignId") if isinstance(ev.get(k), str)}
    return {**out, "cat": "session", "v": 2, "payload": {
        "nextId": said["nextId"], "answer": said["answer"], "word": str(said.get("word") or "").strip()}}


# --------------------------------------------------------------------------
# what the DM told somebody
# --------------------------------------------------------------------------
#
# "note_shown" is the line that says so. `for` is "party" or the heroes told,
# and the payload names the page and `what` on it: the ids of parts, "picture",
# or "page" for the page itself, as a quest is shown. It is worth what the page
# says now: while they can read any of that, the line stands. Taken back, hidden
# again or removed, there is no such line, on the DM's screens either. A player
# is sent the page and its name. What of it was told says how much there was.
NOTE_SHOWN = "note_shown"


def note_for(ev: dict, profile: dict | None):
    """Whom the line tells, as this reader may know it: "party", their own
    heroes and nobody else's, or None when it is not for them."""
    who = ev.get("for")
    if who == "party":
        return who
    if not isinstance(who, list):
        return None
    if profile is None or profile.get("role") == "dm":
        return who or None
    return [h for h in profile.get("characterIds") or [] if h in who] or None


def notes_standing(lines: list, profile: dict | None, page_of) -> tuple[set, list]:
    """(the lines this reader has, the ones addressed to them that they have
    not), as line_key says them. Told twice, a thing has its newest line.
    `page_of(id)` is the page as it is saved now, or None."""
    all_of_it = profile is None or profile.get("role") == "dm"
    stands, fallen, said = set(), [], set()
    for ev in reversed(lines):
        who, p = note_for(ev, profile), ev.get("payload")
        if who is None or not isinstance(p, dict):
            continue
        # The DM has the line while anybody it told can still read the part.
        reader = {"role": "player", "characterIds": who if isinstance(who, list) else []} \
            if all_of_it else profile
        page = redact_page(page_of(p.get("pageId")), reader)
        key = line_key(ev, ev)
        there = set() if page is None else {
            "page", *(["picture"] if "picture" in page else []), *(x["id"] for x in page.get("parts") or [])}
        what = p.get("what")
        still = {(p.get("pageId"), x, json.dumps(who) if all_of_it else "")
                 for x in (what if isinstance(what, list) else []) if isinstance(x, str) and x in there}
        if still - said:
            stands.add(key)
            said |= still
        else:
            fallen.append(key)
    return stands, fallen


def _refuse_suggestion(ev: dict, profile: dict | None) -> str | None:
    line, hero = ev.get("payload"), ev.get("characterId")
    if not isinstance(line, dict) or not all(
            isinstance(x, str) and _LINK_ID.match(x) for x in (hero, ev.get("id"))) \
            or not isinstance(ev.get("ts"), str) or len(ev["ts"]) > 40:
        return "choose your hero first, so that the suggestion has a writer"
    if ev["type"] == "suggestion_answered":
        if profile is not None and profile.get("role") != "dm":
            return "only the DM says what became of a suggestion"
        return None if line.get("as") in ("kept", "read") and isinstance(line.get("id"), str) \
            and isinstance(line.get("ts"), str) else "that does not say which suggestion, or what became of it"
    if profile is None or profile.get("role") != "player":
        return "a suggestion is from a player at the table"
    if hero not in (profile.get("characterIds") or []):
        return "only the player of that hero can suggest something in their name"
    if not isinstance(line.get("text"), str) or not line["text"].strip():
        return "write something first"
    if len(line["text"]) > SUGGESTION_LONG:
        return f"that is too long: {SUGGESTION_LONG} letters is the most"
    return None


def plain_suggestion(ev: dict) -> dict:
    """The line with what is known here and nothing else a browser put in it."""
    if ev.get("type") not in SUGGESTED:
        return ev
    line = ev["payload"]
    if ev["type"] == "suggestion":
        said = {"text": line["text"].strip()}
        if isinstance(line.get("pageId"), str) and _LINK_ID.match(line["pageId"]):
            said["pageId"] = line["pageId"]
    else:
        said = {k: line[k] for k in ("id", "ts", "as")}
    out = {k: ev[k] for k in ("id", "ts", "type", "characterId")}
    if isinstance(ev.get("campaignId"), str):
        out["campaignId"] = ev["campaignId"][:128]
    return {**out, "cat": "journal", "v": 2, "payload": said}


# --------------------------------------------------------------------------
# a word to one person
# --------------------------------------------------------------------------
#
# "word" goes from a hero (characterId), or from the DM when it has none, to
# `to`: a hero, "dm", or "party" when the DM says it. The two of them read it.
# The DM is told that one player wrote to another, and to whom, and never what:
# also not in a backup, and not while looking as that player. A third player is
# told nothing, and neither is the feed: for_some and event_is_there below.
WORD = "word"
WORD_LONG = 300


def _seat_keys(data: dict, seat) -> list[str]:
    """What only this seat has: its token, unreadable. Its name comes round again,
    on the next evening or once enough others have left; a token never does."""
    return [hashlib.sha256(f"word|{token}".encode()).hexdigest()[:32]
            for token, t in (data.get("tokens") or {}).items() if t.get("profileId") == seat]


def word_for(ev: dict, profile: dict | None, seen: dict | None = None) -> bool:
    """The seats that wrote it and got it read it, as the server wrote them down
    then. Never whoever has the hero by now: a hero goes to another player, and a
    word was to a person. One without seats is from before they were kept."""
    if profile is None or profile.get("role") == "dm":
        return True
    seen = {} if seen is None else seen
    if "seat" not in seen:
        seen["seat"] = set(_seat_keys(read(), profile.get("id")))
    seats = ev.get("seats")
    return isinstance(seats, list) and any(isinstance(s, str) and s in seen["seat"] for s in seats)


def _no_seats(ev: dict) -> dict:
    return {k: v for k, v in ev.items() if k not in ("seats", "wrote")}


def closed_word(ev: dict) -> dict:
    """A word between two players, for whoever is neither of them. Whose seats
    they were goes to nobody."""
    line = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
    if ev.get("type") == WORD:
        ev = _no_seats(ev)
    if ev.get("type") != WORD or not ev.get("characterId") or line.get("to") == "dm":
        return ev
    return {**ev, "summary": "A word between two players, for them alone", "payload": {"to": line.get("to"), "closed": True}}


def _refuse_word(ev: dict, profile: dict | None) -> str | None:
    line, hero = ev.get("payload"), ev.get("characterId")
    if profile is None:
        return "a word goes to somebody at the table, and no table is open"
    if not isinstance(line, dict) or not isinstance(line.get("text"), str) or not line["text"].strip():
        return "write something first"
    if len(line["text"]) > WORD_LONG:
        return f"that is too long: {WORD_LONG} letters is the most"
    data, to = read(), line.get("to")
    # Of players only: a word to a hero in the DM's hand would be closed to the DM.
    held = {h for p in (data.get("profiles") or {}).values() if p.get("role") != "dm" for h in p.get("characterIds") or []}
    if profile.get("role") == "dm":
        return None if not hero and isinstance(to, str) and (to == "party" or to in held) else "that hero has no player at the table"
    if not isinstance(hero, str) or hero not in (profile.get("characterIds") or []):
        return "only the player of that hero can speak for them"
    if to == "dm":
        return None
    if not isinstance(to, str) or to not in held or to == hero:
        return "that hero has no player at the table"
    return "the DM has turned words between players off" if data.get("words") is False else None


def plain_word(ev: dict, profile: dict | None = None) -> dict:
    """The line with what is known here and nothing else a browser put in it,
    and with the seats that may read it (word_for)."""
    if ev.get("type") != WORD:
        return ev
    data, to = read(), ev["payload"]["to"]
    by = _seat_keys(data, profile["id"]) if profile and profile.get("role") != "dm" else []
    seats = by + [key for p in (data.get("profiles") or {}).values()
                  if p.get("role") != "dm" and p["id"] != (profile or {}).get("id")
                  and (to == "party" or to in (p.get("characterIds") or []))
                  for key in _seat_keys(data, p["id"])]
    out = {k: ev[k] for k in ("id", "ts", "type", "characterId", "v") if isinstance(ev.get(k), (str, int))}
    said = ev["payload"]["text"].strip()
    return {**out, "cat": "journal", "summary": said, "payload": {"to": to, "text": said}, "seats": seats, "wrote": by}


# --------------------------------------------------------------------------
# a check the DM asks for
# --------------------------------------------------------------------------
#
# check_called    id "<call>.<hero>"       {call, skill, tool, ability, save, said, dc, group}
# check_answered  id "ans-<random>"        {call, throw, n, total, nat, by, with}
# check_closed    id "<call>.<hero>.end"   {call}
#
# `characterId` is the hero, always. A DC is in a call only when the DM says it
# aloud (`said` is true). One that is kept stays in the DM's own tab: a kept
# call that holds one is refused, so no answer of this server can give it away.
# Whether a total passed is worked out on the DM's screen and is in no line.
# What the log itself says to an answer (the first throw stands) is asked later,
# under the lock: Handler._checks in serve.py.

_CALL_ID = re.compile(r"chk-[a-z0-9]{12}\Z")
_THROW = re.compile(r"[A-Za-z0-9-]{1,40}\Z")
NO_CHECK = "That is no check anybody can roll."
NO_TOTAL = "A check is a whole number, for the check that was asked."


def _an_ask(said: dict) -> bool:
    """Is this what is rolled, as one of the two it can be? A save alone, or a
    skill, a tool or both, with an ability only where it is not the usual one."""
    skill, tool, ability, save = (said.get(k) for k in ("skill", "tool", "ability", "save"))
    if save is not None:
        return isinstance(save, str) and save in ABILITIES and skill is None and tool is None and ability == ""
    if skill is None and tool is None:
        return False
    if skill is not None and not (isinstance(skill, str) and skill in CHECK_SKILLS):
        return False
    if tool is not None and not (isinstance(tool, str) and tool.strip() and len(tool) <= 60 and tool.isprintable()):
        return False
    return isinstance(ability, str) and (ability == "" or ability in ABILITIES)


def _refuse_check(ev: dict, profile: dict | None) -> str | None:
    """Why this line of a check is not taken, or None. Who sends it and what it
    looks like; the log is not read. FAILS CLOSED: what is not exactly a line of
    a check is refused, so nothing that was not asked for is ever kept."""
    if profile is None:
        return "Open the table first."
    kind, said, hero, line = ev.get("type"), ev.get("payload"), ev.get("characterId"), ev.get("id")
    dm = profile.get("role") == "dm"
    named = isinstance(said, dict) and all(isinstance(x, str) and _LINK_ID.match(x) for x in (hero, line)) \
        and isinstance(said.get("call"), str) and bool(_CALL_ID.match(said["call"]))
    if kind != CHECK_ANSWERED:
        if not dm:
            return "Only the DM asks for a check."
        if kind == CHECK_CALLED and isinstance(said, dict) and said.get("said") is not True and said.get("dc") is not None:
            return "A DC that is kept is not sent."
        if not named or line != f"{said['call']}.{hero}" + ("" if kind == CHECK_CALLED else ".end"):
            return NO_CHECK
        if kind == CHECK_CLOSED:
            return None
        if not isinstance(said.get("said"), bool) or not isinstance(said.get("group"), bool) or not _an_ask(said) \
                or (said["said"] and not _whole(said.get("dc"), 1, 99)):
            return NO_CHECK
        return None
    if not dm and (profile.get("role") != "player" or not isinstance(hero, str)
                   or hero not in (profile.get("characterIds") or [])):
        return "Only the player of that hero answers for them."
    if not named or not line.startswith("ans-"):
        return NO_TOTAL
    by, throw, n, word = (said.get(k) for k in ("by", "throw", "n", "with"))
    if not isinstance(by, str) or (by != "dm") == dm or by not in ("dm", "player", "hand"):
        return NO_TOTAL
    if not _whole(n, 0, 0 if dm else CHECK_TRIES) or not _whole(said.get("total"), -20, 99) \
            or (said.get("nat") is not None and not _whole(said["nat"], 1, 20)):
        return NO_TOTAL
    if (throw is not None) if dm else not (isinstance(throw, str) and _THROW.match(throw)):
        return NO_TOTAL
    if word is not None and not (isinstance(word, str) and len(word) <= 60 and word.isprintable()):
        return NO_TOTAL
    if n > 0 and not (word and word.strip()):
        return NO_TOTAL                 # a second try says what it was: Tactical Mind, Heroic Inspiration
    return None


def plain_check(ev: dict) -> dict:
    """A NEW line from the fields of a check and nothing else a browser put in
    it: no summary, no word about how it went. The time is this server's, since
    every phone has its own clock and a call belongs to the table open then."""
    if ev.get("type") not in CHECKS:
        return ev
    said = ev["payload"]
    if ev["type"] == CHECK_CALLED:
        out = {"call": said["call"], "skill": said.get("skill"), "tool": said.get("tool"), "ability": said["ability"],
               "save": said.get("save"), "said": said["said"], "dc": said["dc"] if said["said"] else None,
               "group": said["group"]}
    elif ev["type"] == CHECK_ANSWERED:
        out = {"call": said["call"], "throw": said.get("throw"), "n": said["n"], "total": said["total"],
               "nat": said.get("nat"), "by": said["by"], "with": (said.get("with") or "").strip() or None}
    else:
        out = {"call": said["call"]}
    line = {"id": ev["id"], "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "type": ev["type"], "characterId": ev["characterId"]}
    # The name of a campaign as every record's name is, and no sentence: a phone
    # reads this line, and nothing a screen could write a DC into is kept in it.
    if isinstance(ev.get("campaignId"), str) and _LINK_ID.match(ev["campaignId"]):
        line["campaignId"] = ev["campaignId"]
    return {**line, "cat": "social", "v": 2, "payload": out}


def _word(low: int, high: int):
    return lambda x: isinstance(x, str) and low <= len(x) <= high and x.isprintable()


# What each field of a check may hold, as _refuse_check takes it; anything else is
# read out as nothing (None, or "" for the ability).
_CHECK_SAYS = {
    CHECK_CALLED: {"call": lambda x: isinstance(x, str) and bool(_CALL_ID.match(x)),
                   "skill": lambda x: isinstance(x, str) and x in CHECK_SKILLS, "tool": _word(1, 60),
                   "ability": lambda x: isinstance(x, str) and x in ABILITIES,
                   "save": lambda x: isinstance(x, str) and x in ABILITIES,
                   "said": lambda x: x is True, "dc": lambda x: _whole(x, 1, 99), "group": lambda x: x is True},
    CHECK_ANSWERED: {"call": lambda x: isinstance(x, str) and bool(_CALL_ID.match(x)),
                     "throw": lambda x: isinstance(x, str) and bool(_THROW.match(x)),
                     "n": lambda x: _whole(x, 0, CHECK_TRIES), "total": lambda x: _whole(x, -20, 99),
                     "nat": lambda x: _whole(x, 1, 20), "by": lambda x: isinstance(x, str) and x in ("dm", "player", "hand"),
                     "with": _word(1, 60)},
    CHECK_CLOSED: {"call": lambda x: isinstance(x, str) and bool(_CALL_ID.match(x))},
}
_CHECK_EMPTY = {"ability": "", "said": False, "group": False, "n": 0}
# What stands beside the payload, as plain_check and stamp_events write it.
_A_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d{1,6})?)?(Z|[+-]\d\d:\d\d)?\Z")
_CHECK_BESIDE = {"id": lambda x: isinstance(x, str) and bool(_LINK_ID.match(x)),
                 "ts": lambda x: isinstance(x, str) and bool(_A_TIME.match(x)),
                 "type": lambda x: x in CHECKS, "cat": lambda x: x == "social", "v": lambda x: _whole(x, 1, 99),
                 "characterId": lambda x: isinstance(x, str) and bool(_LINK_ID.match(x)),
                 "campaignId": lambda x: isinstance(x, str) and bool(_LINK_ID.match(x)),
                 "sessionId": lambda x: isinstance(x, str) and bool(_LINK_ID.match(x)),
                 "fightId": lambda x: isinstance(x, str) and bool(_LINK_ID.match(x))}


def _check_heard(ev: dict) -> dict:
    """A line of a check as a player is given it: a NEW line from the fields a
    check has, each only when it holds what such a field may hold, and a DC only
    where the call says that it was said. A second lock: no such line is taken
    with more in it, but a backup is put back with nobody asking. So a line that
    was put back gives a phone nothing that one this server took could not."""
    said = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
    out = {k: said[k] if ok(said[k]) else _CHECK_EMPTY.get(k) for k, ok in _CHECK_SAYS[ev["type"]].items() if k in said}
    if "dc" in out and out.get("said") is not True:
        out["dc"] = None
    return {**{k: ev[k] for k, ok in _CHECK_BESIDE.items() if k in ev and ok(ev[k])}, "payload": out}


def for_some(ev: dict) -> bool:
    """Is this a line that some readers have and others do not hear of?"""
    return ev.get("type") == WORD or ev.get("type") in _WORLD_ONLY or ev.get("type") in _WORLD_GATED or ev.get("type") in ("quest_state", "traded") \
        or of_a_rule(ev) or bool(ev.get("unmet"))


def event_is_there(ev: dict, profile: dict | None, seen: dict) -> bool:
    """Does this reader get this line at all? The one answer for the log, for
    what is counted out of it (`limit`) and for the notice that it was written.
    `seen` is one dict for each answer, so a campaign is read once."""
    if profile is None or profile.get("role") == "dm":
        return True
    if ev.get("unmet") and ev["unmet"] != GIVER:               # said of a foe before the fight began
        return False
    kind = ev.get("type")
    if of_a_rule(ev):                 # by what is shown NOW: a rule hidden later takes its old lines with it
        rules, camp = seen.setdefault("rules", {}), ev.get("campaignId")
        if not isinstance(camp, str):
            return False
        if camp not in rules:
            rules[camp] = _shown(camp)[0]
        named, shown = _rules_named(ev), rules[camp]
        if not named or not all(isinstance(r, str) and r in shown for r in named):
            return False
    if kind in _WORLD_ONLY:
        return False
    if kind == "campaign_founded" and profile.get("role") == "unseated":      # it is the name, and the book's
        return False
    if kind == WORD:
        return word_for(ev, profile, seen)
    if kind == "traded":              # what two heroes gave each other is theirs to tell
        return ev.get("characterId") in (profile.get("characterIds") or [])
    if kind == "quest_state":
        return _quest_line(ev, profile, seen.setdefault("quests", {})) is not None
    if kind in _WORLD_GATED:
        return _campaign_subject_is_public(ev.get("campaignId"), _WORLD_GATED[kind], ev.get("payload"),
                                           seen.setdefault("campaigns", {}))
    if kind in CHECKS:                # a check is the asked hero's player's, and nobody else hears of it
        return ev.get("characterId") in (profile.get("characterIds") or [])
    return True


_SAVE_DC = re.compile(r"(\bsave) DC \d+")


def _cast_heard(ev: dict) -> dict:
    """A cast, or the dice of one, as the other players hear of it: what it is
    and what was rolled, and not the save the DM is asked for. Whether the DC is
    said is the DM's."""
    line = ev.get("payload")
    if isinstance(line, dict):
        line = {k: _SAVE_DC.sub(r"\1", v) if isinstance(v, str) else v for k, v in line.items() if k != "ask"}
    said = ev.get("summary")
    return dict(ev, payload=line, **({"summary": _SAVE_DC.sub(r"\1", said)} if isinstance(said, str) else {}))


def redact_events(events: list, profile: dict | None) -> list:
    """Strip the DM's prep out of the shared event log.

    The kind routes have been redacted since the beginning; this one never
    was, and it sits above them in the dispatch so it was never going to be.
    A secret clock's LABEL ("the ritual completes") is the whole spoiler, and
    deck.js wrote it into a log every seat can read - while the toggle beside
    it promised "the server strips it from what players receive". The same
    hole carried non-public faction names, lore titles, and the names of
    prepared encounters that redact_campaign pops precisely to hide.

    A secret clock STRIKING is itself the tell, so those events are absent
    rather than blanked - the same rule redact_campaign already applies to
    the clock it belongs to.

    `summary` is scrubbed alongside the payload, always. It is rendered from
    payload fields by describe(), so a fix that only cleans the payload
    leaves "The Veiled Hand: standing -3" sitting in the next field along.

    A line that cannot be read out, nested too deep or put back from an odd
    backup, is left out by itself. The DM has every line as it is.
    """
    if not isinstance(events, list):
        return events
    if profile is None or profile.get("role") == "dm":
        return [closed_word(ev) if isinstance(ev, dict) else ev for ev in events]

    out: list = []
    seen: dict = {}
    names: dict = {}
    for ev in events:
        try:
            out += [without_links(x, profile, names) for x in _heard([ev], profile, seen)]
        except Exception:                                  # noqa: BLE001
            continue
    return out


def _heard(events: list, profile: dict, seen: dict) -> list:
    """These lines as a player has them, before the links in them are read."""
    out = []
    for ev in events:
        if not isinstance(ev, dict):
            out.append(ev)
            continue
        kind = ev.get("type")

        if not event_is_there(ev, profile, seen):
            continue
        if ev.get("unmet") == GIVER:
            ev = _no_giver(ev)
        if kind in RULE_LINES:
            out.append(_rule_heard(ev))
            continue
        if kind == WORD:                # whose seats they were goes to nobody
            by = ev.get("wrote")
            mine = isinstance(by, list) and any(isinstance(k, str) and k in seen["seat"] for k in by)
            out.append({**_no_seats(ev), "wrote": mine})
            continue
        if kind == "quest_state":
            out.append(_quest_line(ev, profile, seen["quests"]))
            continue
        if kind == NOTE_SHOWN:
            # serve.py has asked notes_standing. What is left to hide is who
            # else was told.
            who = note_for(ev, profile)
            if who:
                keep = {k: v for k, v in (ev.get("payload") or {}).items() if k in ("pageId", "name")}
                out.append(dict(ev, payload=keep, **{"for": who}))
            continue
        # The solo tracker names the encounter and every monster in it. The
        # shared runner already logs a bare count, which is the shape both
        # should have had.
        if kind in ("encounter_start", "encounter_end"):
            payload = ev.get("payload")
            if isinstance(payload, dict):
                named = isinstance(payload.get("combatants"), list) \
                    or "name" in payload or "survivors" in payload
                clean = {k: v for k, v in payload.items() if k in _FIGHT_PUBLIC}
                if isinstance(payload.get("combatants"), list):
                    clean["combatants"] = len(payload["combatants"])
                ev = dict(ev, payload=clean)
                if named:
                    ev.pop("summary", None)
            out.append(ev)
            continue
        if kind == "social_end":
            # That a talk is over, and which. How it ended and who was in it is
            # the DM's: they say it aloud. A new object, as redact_scene makes one.
            said = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
            out.append({**{k: ev[k] for k in ("id", "ts", "type", "cat", "v", "characterId", "campaignId", "sessionId", "fightId")
                           if k in ev},
                        "payload": {k: said[k] for k in ("sceneId", "title") if isinstance(said.get(k), str)}})
            continue
        if kind in ("spell_cast", "roll") and ev.get("characterId") not in (profile.get("characterIds") or []):
            ev = _cast_heard(ev)
        if kind in CHECKS:
            ev = _check_heard(ev)
        if kind == "attack" and isinstance(ev.get("payload"), dict):
            # Whether it hit is said aloud. What it had to reach is the DM's.
            ev = dict(ev, payload={k: v for k, v in ev["payload"].items() if k != "ac"})

        out.append(ev)
    return out
