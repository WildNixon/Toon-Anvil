"""One act that changes several records: all of them change, or none does.

Ann blesses two heroes, two heroes swap a rope for a lamp. Each is one thing
that happened, and it is written in several files. So what is to be written is
written down first, whole, in data/acts/<id>.json. That file is the promise:

  * it is there with its `files`: the act is under way. A server that stops
    half way finishes it when it starts again (finish_all).
  * it is there without them: the act is done, and `answer` is what was said.
    A phone that lost the reply asks again with the same id and gets that
    answer, and nothing happens twice.

The caller holds the write lock throughout, from reading the records to the
end of run(). Nothing here knows what an effect or a trade is.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from table import Damaged, patiently, read_record, write_whole

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{7,63}\Z", re.ASCII)
KEEP_SECONDS = 2 * 24 * 3600      # a phone that was away longer asks for something new
KEEP_MOST = 2000

# Acts that could neither be finished nor taken back: the disk is full, or a
# file is held by another program. Nothing else is written until they are.
_stuck: set = set()
_answers: dict = {}               # done, and the file could not say so
_tidied = 0.0


class Refused(Exception):
    """This act cannot be done. The words are for the person who asked."""

    def __init__(self, words: str, status: int = 409, **more):
        super().__init__(words)
        self.words, self.status, self.more = words, status, more


def folder(data: Path) -> Path:
    path = data / "acts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def said_before(data: Path, ident: str, who: str) -> dict | None:
    """What was answered to this act, or None when it is a new one."""
    try:
        act = _answers.get((str(data), ident)) or read_record(folder(data) / f"{ident}.json")
    except (FileNotFoundError, Damaged):
        return None
    if act.get("who") != who:
        raise Refused("That was already asked by somebody else.")
    if "files" in act:            # stuck: mend() was here before us and could not
        raise OSError("an earlier change is not finished")
    return act.get("answer") or {}


def run(data: Path, ident: str, who: str, files: dict, lines: list, answer: dict, append) -> None:
    """Write `files` {"characters/ann": record} and the Story's `lines`.

    Every record is new text by now: what may go wrong here is only the disk.
    Then all is as it was, and the error goes on to the caller.
    """
    path = folder(data) / f"{ident}.json"
    texts = {name: json.dumps(rec, ensure_ascii=False, indent=1) for name, rec in files.items()}
    was = {}
    for name in texts:
        try:
            was[name] = patiently((data / f"{name}.json").read_text, "utf-8")
        except FileNotFoundError:
            was[name] = None
    act = {"id": ident, "who": who, "at": time.time(), "answer": answer}
    write_whole(path, json.dumps({**act, "files": texts, "was": was, "lines": lines}, ensure_ascii=False))
    try:
        for name, text in texts.items():
            _put(data / f"{name}.json", text)
        if lines:
            append(lines)
    except OSError:
        _stuck.add((str(data), ident))
        _take_back(data, path, was)
        _stuck.discard((str(data), ident))
        raise
    _done(path, act)
    _tidy(data)


def _put(path: Path, text: str | None) -> None:
    if text is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    write_whole(path, text)


def _take_back(data: Path, path: Path, was: dict) -> None:
    for name, text in was.items():
        _put(data / f"{name}.json", text)
    patiently(path.unlink)


def _done(path: Path, act: dict) -> None:
    """Everything is written: keep the answer alone."""
    text = json.dumps(act, ensure_ascii=False)
    try:
        write_whole(path, text)
    except OSError:
        # The promise must not be kept a second time over later saves, so the
        # file goes. Whoever asks again is answered from memory.
        _answers[(str(path.parent.parent), act["id"])] = act
        path.unlink(missing_ok=True)


def mend(data: Path) -> None:
    """Called before anything is written: an act that is stuck is taken back
    first. Raises OSError while it cannot be."""
    for where, ident in [x for x in _stuck if x[0] == str(data)]:
        path = folder(data) / f"{ident}.json"
        try:
            act = read_record(path)
        except FileNotFoundError:
            act = {}
        if act:
            _take_back(data, path, act.get("was") or {})
        _stuck.discard((where, ident))


def finish_all(data: Path, append, there) -> int:
    """At the start of the server: finish what was under way when it stopped.

    `there(id)` says whether the Story holds that line already. Returns how
    many were finished.
    """
    n = 0
    for path in sorted(folder(data).glob("*.json")):
        try:
            act = read_record(path)
        except (Damaged, OSError):
            continue              # written half: then nothing else was begun
        if "files" not in act:
            continue
        for name, text in act["files"].items():
            _put(data / f"{name}.json", text)
        left = [ln for ln in act.get("lines") or [] if not there(ln.get("id"))]
        if left:
            append(left)
        _done(path, {k: act.get(k) for k in ("id", "who", "at", "answer")})
        n += 1
    return n


def _tidy(data: Path) -> None:
    """Old answers go, now and then. One that is under way never does."""
    global _tidied                                             # noqa: PLW0603
    now = time.time()
    if now - _tidied < 3600:
        return
    _tidied = now
    kept = sorted(folder(data).glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for i, path in enumerate(kept):
        try:
            if (i >= KEEP_MOST or now - path.stat().st_mtime > KEEP_SECONDS) \
                    and "files" not in read_record(path):
                path.unlink()
        except (Damaged, OSError):
            continue
