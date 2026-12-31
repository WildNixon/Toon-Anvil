"""What a model said about the powers of the DM's homebrew, until the DM has looked it over.

    keep(key, said, by)    an answer came: it is written down before the next question goes.
    these(keys)            the answers to these questions, with what the DM made of each part.
    mark(key, part, how)   "kept", "no" or "right": the DM has decided about one part of it.
    forget(keys)           away with them.

A key is worked out on the page from the words of the power (askKey in
app/homebrew/ask-rules.js), so other words are another question and an old
answer never stands beside them. What is kept here is what a model said and no
more: the page checks it against the words each time it is shown, and nothing of
it is on a sheet, in a measure or in a homebrew record before the DM keeps it.

It lies in data/asked.json, so the page may be loaded again, the app started
again, or another device of the DM's taken up. serve.py lets only the DM ask for it.
"""
from __future__ import annotations

import json
import re
import threading
import time

import spend
from table import patiently, set_aside, write_whole

MOST = 4000                          # answers: ten of the longest lots. After that the oldest goes, first those with nothing to look over
MOST_MARKS = 2000                    # to one of them, of all subclasses that have the power. The oldest goes
KEY = re.compile(r"[a-z0-9-]{6,60}")
HOW = ("kept", "no", "right")

_lock = threading.RLock()
_here: dict = {"path": None, "answers": {}}


def is_key(key) -> bool:
    return isinstance(key, str) and KEY.fullmatch(key) is not None


def _file():
    return spend.LEDGER.with_name("asked.json")


def _answers() -> dict:
    """Those of this data folder, the oldest first. Call it with the lock."""
    path = _file()
    if _here["path"] != path:
        got = {}
        if path.exists():
            try:
                got = json.loads(patiently(path.read_text, "utf-8"))["answers"]
                got = {k: v for k, v in got.items() if is_key(k) and isinstance(v, dict) and isinstance(v.get("said"), dict) and isinstance(v.get("marks"), dict)}
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                set_aside(path, path.parent / "copies" / "damaged")
                got = {}
        _here.update(path=path, answers=got)
    return _here["answers"]


def _save() -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_whole(path, json.dumps({"answers": _here["answers"]}, ensure_ascii=False, separators=(",", ":")))


def keep(key: str, said: dict, by: dict) -> None:
    """What the DM decided about an older answer to the same question stays: a no is a no.
    Raises OSError where it cannot be written. It is in memory then, all the same."""
    with _lock:
        all_ = _answers()
        was = all_.pop(key, None) or {}
        all_[key] = {"said": said, "at": int(time.time()), "by": by, "marks": was.get("marks") or {}}
        while len(all_) > MOST:
            all_.pop(next((k for k, v in all_.items() if k != key and (v["marks"] or not (v["said"].get("rules") or v["said"].get("doubts")))), next(iter(all_))))
        _save()


def these(keys) -> dict:
    with _lock:
        all_ = _answers()
        return {k: all_[k] for k in keys if is_key(k) and k in all_} if isinstance(keys, list) else {}


def mark(key, part, how) -> bool:
    with _lock:
        one = _answers().get(key) if is_key(key) else None
        if one is None or not is_key(part) or (how is not None and how not in HOW):
            return False
        if how is None:
            one["marks"].pop(part, None)
        else:
            while len(one["marks"]) >= MOST_MARKS and part not in one["marks"]:
                one["marks"].pop(next(iter(one["marks"])))
            one["marks"][part] = how
        _save()
        return True


def forget(keys) -> None:
    with _lock:
        all_ = _answers()
        if isinstance(keys, list) and [all_.pop(k) for k in keys if is_key(k) and k in all_]:
            _save()
