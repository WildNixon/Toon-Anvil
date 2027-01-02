"""What is on the big screen and on the phones: one living map at a time.

The DM's page works the map out (app/core/living-map.js), plays it
(app/core/map-play.js) and sends two things here:

    state     how it stands, with everything hidden in it. For the DM's page,
              so that it goes on after a reload. Nobody else gets it.
    picture   what the players see of it. The page left the hidden things out.
              It is put together again here, field by field, so a word that does
              not belong in it has no way through.

`reader()` is the one place that says who gets which. A big screen is no seat:
it has a token of its own that opens the picture and nothing else. The rest of
the server does not know that token and treats its bearer as nobody.

One file, data/cast.json. It is over when the table closes.
"""

from __future__ import annotations

import hmac
import json
import re
import secrets
import threading
import time
from pathlib import Path

import table

FILE = "cast.json"
MOST_STATE = 200_000           # letters of it
MOST_PICTURE = 1_500_000
MOST_SCREENS = 8               # that came with the code
MOST_LINKS = 8                 # that the DM made
HERE_FOR = 6.0                 # seconds since a screen asked last, and it still counts as on

_lock = threading.RLock()
_seen: dict[str, float] = {}   # a screen's token -> when it asked last

KINDS = {"hero", "person", "foe", "prop", "item", "exit", "trap", "place", "party"}
FX = {"burst", "fire", "shake", "glow", "smoke", "dart", "water", "flash", "dust", "roar"}
_WORD = re.compile(r"[a-z]{1,20}\Z")
_ID = re.compile(r"m[a-z0-9]{1,40}\Z")
_HERO = re.compile(r"[A-Za-z0-9._-]{1,128}\Z")
_COLOUR = re.compile(r"#[0-9a-fA-F]{6}\Z")
_PIC = re.compile(r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/=]{1,40000}\Z")
_MAP = re.compile(r"(?:world|scene:[A-Za-z0-9._-]{1,128})\Z")


def _num(x, lo=-20000, hi=20000):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or x != x:
        return None
    return max(lo, min(hi, x))


def _said(x, most):
    return x[:most] if isinstance(x, str) else ""


def _row(raw, how):
    """One row of the picture, by `how` {field: (reader, must it be there)}."""
    if not isinstance(raw, dict):
        return None
    out = {}
    for key, (read, must) in how.items():
        value = read(raw.get(key)) if key in raw else None
        if value is None:
            if must:
                return None
            continue
        out[key] = value
    return out


def _rows(raw, how, most):
    return [r for r in (_row(x, how) for x in (raw if isinstance(raw, list) else [])[:most]) if r]


def _by(pattern):
    return lambda x: x if isinstance(x, str) and pattern.match(x) else None


_word, _id, _flag = _by(_WORD), _by(_ID), lambda x: x is True
_text = lambda most: (lambda x: _said(x, most))                          # noqa: E731
_BOX = {"x": (_num, True), "y": (_num, True), "w": (_num, True), "h": (_num, True)}
_ROOM = {"id": (_id, True), "label": (_text(60), False), **_BOX, "seed": (_num, True), "square": (_flag, False),
         "shape": (lambda x: x if x in ("square", "round") else None, False), "grid": (lambda x: x if x == 5 else None, False)}
_LAND = {"id": (_id, True), "label": (_text(60), False), **_BOX, "seed": (_num, True), "terrain": (_word, False),
         "sky": (_word, False), "here": (_flag, False), "colour": (_by(_COLOUR), False)}
_WAY = {"id": (_id, True), "x1": (_num, True), "y1": (_num, True), "x2": (_num, True), "y2": (_num, True), "door": (_flag, False)}
_ROAD = {"id": (_id, True), "a": (_id, True), "b": (_id, True)}
_DECOR = {"draw": (_word, True), "x": (_num, True), "y": (_num, True), "s": (_num, True)}
_THING = {"id": (_id, True), "kind": (lambda x: x if x in KINDS else None, True), "draw": (_word, True), "label": (_text(60), False),
          "x": (_num, True), "y": (_num, True), "big": (_num, False), "does": (_word, False), "lit": (_flag, False),
          "up": (lambda x: _num(x, 0, 500), False), "now": (_flag, False),
          "hero": (_by(_HERO), False), "cls": (_word, False), "fallen": (_flag, False), "pic": (_by(_PIC), False)}
_FX = {"n": (_num, True), "kind": (lambda x: x if x in FX else None, True), "x": (_num, True), "y": (_num, True)}
_SAY = {"n": (lambda x: _num(x, 0, 10 ** 9), True), "text": (_text(1200), True), "name": (_text(60), False), "who": (_id, False)}
_LOOK = {"x": (_num, True), "y": (_num, True), "w": (_num, True)}


def _safe(how):
    """A set cannot be asked for a list or a dict: what is no text is no kind."""
    return {k: ((lambda x, read=read: read(x) if isinstance(x, (str, int, float, bool)) else None), must) for k, (read, must) in how.items()}


_ROOM, _LAND, _WAY, _ROAD, _DECOR, _THING, _FX, _SAY, _LOOK = map(_safe, (_ROOM, _LAND, _WAY, _ROAD, _DECOR, _THING, _FX, _SAY, _LOOK))


def _grid(raw):
    """The squares of a fight on the map (app/core/grid.js): letters, so many across and so many down."""
    if not isinstance(raw, dict):
        return None
    w, h, cells, high = (raw.get(k) for k in ("w", "h", "cells", "high"))
    if not all(isinstance(n, int) and not isinstance(n, bool) and 5 <= n <= 60 for n in (w, h)):
        return None
    if not (isinstance(cells, str) and re.match(r"[ .#To,~^fliws]+\Z", cells) and isinstance(high, str) and re.match(r"[a-z]+\Z", high)
            and len(cells) == len(high) == w * h):
        return None
    return {"w": w, "h": h, "cells": cells, "high": high}


def picture_of(raw) -> dict | None:
    """What may be shown, out of what came. None when it is no picture."""
    if not isinstance(raw, dict) or raw.get("kind") not in ("scene", "world"):
        return None
    box = raw.get("box")
    box = [_num(x) for x in box] if isinstance(box, list) and len(box) == 4 else []
    if len(box) != 4 or None in box or box[2] - box[0] < 50 or box[3] - box[1] < 50:
        return None
    grid = _grid(raw.get("grid"))
    return {
        **({"grid": grid} if grid else {}),
        "kind": raw["kind"], "title": _said(raw.get("title"), 80), "box": box, "playing": raw.get("playing") is True,
        **{k: _word(raw.get(k)) or "" for k in ("ground", "light", "sky")},
        "rooms": _rows(raw.get("rooms"), _ROOM, 60), "ways": _rows(raw.get("ways"), _WAY, 200),
        "lands": _rows(raw.get("lands"), _LAND, 40), "roads": _rows(raw.get("roads"), _ROAD, 80),
        "decor": _rows(raw.get("decor"), _DECOR, 300), "things": _rows(raw.get("things"), _THING, 300),
        "look": _row(raw.get("look"), _LOOK), "say": _row(raw.get("say"), _SAY), "fx": _rows(raw.get("fx"), _FX, 6),
    }


# ---------------------------------------------------------------------------
# the file
# ---------------------------------------------------------------------------

def _read(data: Path) -> dict:
    """What is kept. A file that is busy is asked for again, and is never taken for an empty one."""
    try:
        rec = json.loads(table.patiently((data / FILE).read_text, "utf-8"))
    except (FileNotFoundError, ValueError, RecursionError):
        return {}
    if not isinstance(rec, dict):
        return {}
    rev, tvs = rec.get("rev"), rec.get("tvs")
    return {**rec, "rev": rev if isinstance(rev, int) and not isinstance(rev, bool) else 0,
            "tvs": {k: v for k, v in tvs.items() if v in ("dm", "code")} if isinstance(tvs, dict) else {}}


def _write(data: Path, rec: dict) -> None:
    table.patiently(lambda: table.write_whole(data / FILE, json.dumps(rec, ensure_ascii=False), sync=False))


def _next(rec: dict) -> int:
    """The number of the next change. By the clock, so that a file begun anew does not count what a screen has seen."""
    return max(rec.get("rev", 0) + 1, int(time.time() * 1000))


def _older(rec: dict, sent: dict, by: str | None) -> bool:
    """Did another page of the DM's change it since this one read it? Then it may not lay its older state over that."""
    base = sent.get("base")
    return bool(rec.get("on") is True and by and rec.get("by") and rec["by"] != by and str(base) != str(rec.get("rev")))


NEWER = {"error": "Another of your devices changed the map meanwhile.", "newer": True}


def put(data: Path, sent: dict, by: str | None = None) -> tuple[dict, int]:
    """The DM's page says what is shown now. `by`: which page. (answer, status)."""
    by = by if isinstance(by, str) and _HERO.match(by) else None
    if sent.get("on") is not True:
        with _lock:
            rec = _read(data)
            if _older(rec, sent, by):
                return NEWER, 412
            rec = {"rev": _next(rec), "tvs": rec.get("tvs") or {}}
            _write(data, rec)
        return {"ok": True, "on": False, "rev": rec["rev"]}, 200
    where = sent.get("map")
    if not isinstance(where, str) or not _MAP.match(where):
        return {"error": "That is not a map."}, 400
    picture = picture_of(sent.get("picture"))
    if picture is None:
        return {"error": "That is not a picture of a map."}, 400
    state = sent.get("state") if isinstance(sent.get("state"), dict) else {}
    if len(json.dumps(state)) > MOST_STATE or len(json.dumps(picture)) > MOST_PICTURE:
        return {"error": "That map is too large to show."}, 413
    campaign = sent.get("campaignId")
    with _lock:
        was = _read(data)
        if _older(was, sent, by):
            return NEWER, 412
        rec = {"rev": _next(was), "tvs": was.get("tvs") or {}, "on": True, "map": where,
               "campaignId": campaign if isinstance(campaign, str) and _HERO.match(campaign) else None,
               "tv": sent.get("tv") is True, "phones": sent.get("phones") is True, "playing": sent.get("playing") is True,
               "state": state, "picture": picture, "by": by,
               "clock": sent["clock"] if isinstance(sent.get("clock"), str) and _HERO.match(sent["clock"]) else None}
        _write(data, rec)
    return {"ok": True, "on": True, "rev": rec["rev"]}, 200


def over(data: Path) -> bool:
    """The table closed: nothing is shown any more, and no screen has a token. Was there anything?"""
    with _lock:
        _seen.clear()
        try:
            table.patiently((data / FILE).unlink)
        except FileNotFoundError:
            return False
    return True


def new_screen(data: Path, by_dm: bool = False) -> str | None:
    """A token for one more big screen, or None when there is no place. The DM's links and
    the screens that came with the code have places of their own: every player has the
    code, and must not push the DM's out, nor the DM's unused links a television. One that
    is on goes only for the DM."""
    token = f"tv-{secrets.token_urlsafe(24)}"
    kind, most = ("dm", MOST_LINKS) if by_dm else ("code", MOST_SCREENS)
    with _lock:
        rec = _read(data)
        tvs = dict(rec.get("tvs") or {})
        mine = [t for t in tvs if tvs[t] == kind]
        if len(mine) >= most:
            now = time.monotonic()
            idle = [t for t in mine if now - _seen.get(t, -HERE_FOR - 1) > HERE_FOR]
            out = next(iter(idle), mine[0] if by_dm else None)
            if out is None:
                return None
            tvs.pop(out)
        tvs[token] = kind
        _write(data, {**rec, "rev": rec.get("rev", 0), "tvs": tvs})
    return token


def is_screen(data: Path, token) -> bool:
    if not isinstance(token, str) or not token.startswith("tv-"):
        return False
    return any(hmac.compare_digest(token.encode(), t.encode()) for t in (_read(data).get("tvs") or {}))


def reader(data: Path, who: str, since: str | None = None, screen: str | None = None) -> dict:
    """What this reader gets. `who`: "dm", "player", "tv" or anything else, which gets nothing."""
    rec = _read(data)
    rev = str(rec.get("rev") or 0)
    if who == "tv" and screen:
        with _lock:
            _seen[screen] = time.monotonic()
    if who not in ("dm", "player", "tv"):
        return {"on": False, "rev": rev}
    if since is not None and since == rev and who != "dm":
        return {"same": True, "rev": rev}
    if who == "dm":
        now = time.monotonic()
        with _lock:
            for t in [t for t, at in _seen.items() if now - at > HERE_FOR]:
                _seen.pop(t, None)
        return {"on": rec.get("on") is True, **{k: rec.get(k) for k in ("map", "campaignId", "tv", "phones", "playing", "state", "picture", "by", "clock")}, "screens": len(_seen), "rev": rev}
    shown = rec.get("on") is True and rec.get("tv" if who == "tv" else "phones") is True
    return {"on": True, "picture": rec.get("picture"), "rev": rev} if shown else {"on": False, "rev": rev}
