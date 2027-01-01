"""What the server does around "Add all to the library" (app/homebrew/addall.js).

The page keeps the things of a book one by one, through the doors every save goes
through. Around that, one press has three things only the server can do:

  one at a time   a second press, in another tab or on another computer, is told
                  why it has to wait
  a copy first    the homebrew, spells, monsters and items as they are, in a folder
                  of data/copies that is named for the day and the book
  the report      what came of it, kept with the book as _added.json, so that it is
                  still there when the page was left

A daily copy is made of a record when it changes. This one is of everything, before.
"""
from __future__ import annotations

import json
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

from table import patiently, write_whole

KINDS = ("homebrew", "custom-spells", "custom-monsters", "custom-items")    # what one press may add to
REPORT = "_added.json"
GONE = 90.0             # seconds without a word, and the page is taken to be closed. A tab at the back speaks once a minute.
KEPT = 12               # copies that stay, the newest
OURS = re.compile(r"before (\d{4}-\d\d-\d\d) (\d{6}) .+")
MOST_LEFT = 3000

_lock = threading.Lock()
_now: dict = {}         # the one that runs: {key, document, seen}
_began: dict = {}       # the last one that began: {key, document}. Only its report is kept: an older tab has an older story.


def _clock() -> float:
    return time.monotonic()


def running() -> dict | None:
    """The one that runs now. Called under _lock."""
    return _now if _now and _clock() - _now["seen"] < GONE else None


def begin(data: Path, document: str, mine: str = "") -> tuple[dict, int]:
    """Take the turn and make the copy. Without a copy it does not start. `mine` is the key of a turn
    that this page could not give back, because the line was gone: it may go on from there."""
    with _lock:
        other = running()
        if other and not (mine and other["key"] == mine):
            return {"error": f"\"{other['document']}\" is being added now, in another tab or on another computer. Two at once would only slow each "
                             "other down, and saves could be lost. Wait until that one is done. If it was closed halfway, this is free again after a minute and a half.",
                    "busy": True}, 409
        key = secrets.token_hex(8)
        _now.clear()
        _now.update(key=key, document=document, seen=_clock())
        _began.update(key=key, document=document)
    try:
        place, n = copy_of(data, document)
    except OSError as err:
        _free(key)
        return {"error": f"The copy of your homebrew could not be made, so nothing was added. {err.strerror or 'The disk did not answer'}."}, 500
    if not _still(key):
        return {"error": "The copy of your homebrew took too long, and another tab has begun meanwhile. Nothing was added from here.", "busy": True}, 409
    return {"key": key, "copy": place, "copied": n}, 200


def going(key: str) -> bool:
    """The page is still at it. False: its turn is over, and another has it."""
    return _still(key)


def _still(key: str) -> bool:
    with _lock:
        if _now.get("key") != key:
            return False
        _now["seen"] = _clock()
        return True


def _free(key: str) -> None:
    with _lock:
        if _now.get("key") == key:
            _now.clear()


def end(folder: Path, key: str, report) -> tuple[dict, int]:
    """Give the turn back, and keep what came of it with the book. Without a report only the turn is given back."""
    _free(key)
    kept = tidy(report)
    if not kept:
        return {"ok": True, "kept": False}, 200
    with _lock:
        late = bool(_began) and _began != {"key": key, "document": folder.name}
    if late or not folder.is_dir():
        return {"ok": True, "kept": False}, 200          # another has begun since, or the book was taken out of the library meanwhile
    try:
        write_whole(folder / REPORT, json.dumps(kept, ensure_ascii=False, indent=1))
    except OSError:
        return {"error": "What came of it could not be kept with the book."}, 500
    return {"ok": True, "kept": True}, 200


def tidy(report) -> dict | None:
    """Only what a report has, and no more of it than one book could need."""
    if not isinstance(report, dict) or not _words(report.get("say"), 2000):
        return None
    left = report.get("left") if isinstance(report.get("left"), list) else []
    rows = [{k: _words(x.get(k), 400) for k in ("name", "kind", "why")} for x in left[:MOST_LEFT] if isinstance(x, dict)]
    kept = report.get("kept") if isinstance(report.get("kept"), list) else []
    return {"at": int(time.time() * 1000), "say": _words(report["say"], 2000), "left": rows, "kept": [_words(x, 400) for x in kept[:MOST_LEFT]],
            "unmeasured": report.get("unmeasured") is True, "copy": _words(report.get("copy"), 400)}


def _words(v, most: int) -> str:
    return v.strip()[:most] if isinstance(v, str) else ""


def last(folder: Path) -> dict | None:
    """What came of the last press, or None."""
    try:
        kept = json.loads((folder / REPORT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return kept if isinstance(kept, dict) and isinstance(kept.get("say"), str) and isinstance(kept.get("left"), list) else None


def copy_of(data: Path, document: str) -> tuple[str, int]:
    """Copy all of KINDS. → (where, from the app's folder; how many files)."""
    root = data / "copies"
    root.mkdir(parents=True, exist_ok=True)
    short = re.sub(r"[^\w '()-]", "", document)[:60].strip() or "book"
    name = time.strftime("before %Y-%m-%d %H%M%S ") + short
    place, n = root / name, 1
    while place.exists():
        n += 1
        place = root / f"{name} {n}"
    for old in root.glob(".new-*"):                        # of a copy that was cut off. Only who has the turn is here.
        shutil.rmtree(old, ignore_errors=True)
    half = root / f".new-{secrets.token_hex(6)}"            # whole, or not there at all
    count = 0
    try:
        half.mkdir()
        for kind in KINDS:
            for path in sorted((data / kind).glob("*.json")):
                (half / kind).mkdir(exist_ok=True)
                try:
                    patiently(shutil.copy2, path, half / kind / path.name)
                    count += 1
                except FileNotFoundError:
                    continue                                 # removed while this ran
        patiently(half.rename, place)
    except OSError:
        shutil.rmtree(half, ignore_errors=True)
        raise
    for old in sorted((p for p in root.iterdir() if p != place and p.is_dir() and OURS.fullmatch(p.name)), key=lambda p: p.name, reverse=True)[KEPT - 1:]:
        shutil.rmtree(old, ignore_errors=True)
    return f"data/copies/{place.name}", count
