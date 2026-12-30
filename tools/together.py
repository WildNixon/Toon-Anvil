"""One act that changes several records: all of them change, or none does.

Ann blesses two heroes, two heroes swap a rope for a lamp. Each is one thing
that happened, and it is written in several files. So what is to be written is
written down first, whole, in data/acts/<id>.json. That file is the promise:

  * it is there with its `files`: the act is under way. A server that stops
    half way finishes it when it starts again (finish_all).
  * it is there without them: the act is done, and `answer` is what was said.
    A phone that lost the reply asks again with the same id and gets that
    answer, and nothing happens twice.

A promise must never be kept a second time, over what was saved since. So
whatever is left to do for one, putting back what was half written or only
saying that it is done, is in _left, and mend() does it before anybody writes
any record: every route that writes one calls it first.

Taking a whole campaign away is the other way round (sweep). Nothing can be put
back that is gone, so it is never taken back: all that will stand there instead
is written first, in a folder of its own, and the last thing written there is
the word to go on. Before that word nothing else was touched and the folder is
thrown away. After it the rest is only done, however often it takes.

The caller holds the write lock throughout, from reading the records to the
end of run(). Nothing here knows what an effect or a trade is.
"""
from __future__ import annotations

import errno
import json
import os
import re
import shutil
import time
from pathlib import Path

from table import Damaged, patiently, read_record, write_whole

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{7,63}\Z", re.ASCII)
KEEP_SECONDS = 2 * 24 * 3600      # a phone that was away longer asks for something new
KEEP_MOST = 2000

# What is left to do for an act that the disk did not let end: its file, and
# the step that ends it. That step raises OSError while it still cannot.
_left: dict = {}
_answers: dict = {}               # done, and its file could not say so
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
    path = folder(data) / f"{ident}.json"
    try:
        act = _answers.get(path) or read_record(path)
    except (FileNotFoundError, Damaged):
        return None
    if act.get("who") != who:
        raise Refused("That was already asked by somebody else.")
    if "files" in act:            # mend() was here before us, so this cannot be
        raise OSError("an earlier change is not finished")
    return act.get("answer") or {}


def run(data: Path, ident: str, who: str, files: dict, lines: list, answer: dict, append) -> dict:
    """Write `files` {"characters/ann": record} and the Story's `lines`.
    Returns the texts that were written, by the same names.

    Every record is new text by now: what may go wrong here is only the disk.
    Then all is as it was, and the error goes on to the caller. Once the last
    of it is written it is done, and nothing after that is an error.
    """
    path = folder(data) / f"{ident}.json"
    texts = {name: json.dumps(rec, ensure_ascii=False, indent=1) for name, rec in files.items()}
    was = {name: _text(data / f"{name}.json") for name in texts}
    act = {"id": ident, "who": who, "at": time.time(), "answer": answer}
    write_whole(path, json.dumps({**act, "files": texts, "was": was, "lines": lines}, ensure_ascii=False))
    try:
        for name, text in texts.items():
            _put(data / f"{name}.json", text)
        if lines:
            append(lines)
    except OSError:
        _end(path, lambda: _take_back(data, path, was))
        raise
    _end(path, lambda: _say_done(path, act))
    _tidy(data)
    return texts


SWEEP, GO = "sweep-", "go.json"


def sweep(data: Path, ident: str, new: dict, gone: list, answer=None) -> None:
    """Put every file of `new` {"events.jsonl": write(path)} in its place and
    remove the files of `gone`, all of it or nothing. Names are under `data`.

    Raises OSError when it did not happen. Once it is decided this returns, and
    what the disk does not let happen now is done by mend() before the next save.
    """
    place = folder(data) / f"{SWEEP}{ident}"
    place.mkdir()
    try:
        names = {}
        for i, (name, write) in enumerate(new.items()):
            part = place / f"{i}.new"
            write(part)
            _flush(part)
            names[f"{i}.new"] = name
        write_whole(place / GO, json.dumps({"new": names, "gone": list(gone), "answer": answer}, ensure_ascii=False))
    except OSError:
        shutil.rmtree(place, ignore_errors=True)
        raise
    _end(place, lambda: _go_on(data, place))


def _flush(path: Path) -> None:
    with path.open("rb+") as fh:
        try:
            os.fsync(fh.fileno())
        except OSError as err:
            if err.errno not in (errno.EINVAL, errno.ENOTSUP):
                raise


def _go_on(data: Path, place: Path) -> None:
    """Do what is left of a sweep. Done twice it is the same: what was put in its place is not in the folder any more."""
    try:
        plan = read_record(place / GO)
    except (FileNotFoundError, Damaged):
        shutil.rmtree(place, ignore_errors=True)      # it was never decided
        return
    for part, name in plan["new"].items():
        try:
            patiently((place / part).replace, data / name)
        except FileNotFoundError:
            pass
    for name in plan["gone"]:
        _remove(data / name)
    _remove(place / GO)
    shutil.rmtree(place, ignore_errors=True)


def _text(path: Path) -> str | None:
    try:
        return patiently(path.read_text, "utf-8")
    except FileNotFoundError:
        return None


def _put(path: Path, text: str | None) -> None:
    if text is None:
        _remove(path)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    write_whole(path, text)


def _remove(path: Path) -> None:
    try:
        patiently(path.unlink)
    except FileNotFoundError:
        pass


def _end(path: Path, step) -> None:
    """Do the last step for an act, or leave it for mend()."""
    try:
        step()
    except OSError:
        _left[path] = step


def _take_back(data: Path, path: Path, was: dict) -> None:
    for name, text in was.items():
        # Only what was written: a full disk has no room for the rest either.
        if _text(data / f"{name}.json") != text:
            _put(data / f"{name}.json", text)
    _remove(path)


def _say_done(path: Path, act: dict) -> None:
    """Everything is written: keep the answer alone."""
    _answers[path] = act
    try:
        write_whole(path, json.dumps(act, ensure_ascii=False))
        del _answers[path]
    except OSError:
        # Then the file goes, and whoever asks again is answered from memory.
        _remove(path)


def mend(data: Path) -> None:
    """Called before anything is written: what is left of an act is ended
    first. Raises OSError while it cannot be."""
    for path, step in list(_left.items()):
        if path.parent == data / "acts":
            step()
            del _left[path]


def finish_all(data: Path, append, there) -> int:
    """At the start of the server: finish what was under way when it stopped.

    `there(id)` says whether the Story holds that line already. Returns how
    many are left for mend(), because the disk does not let them end now.
    """
    for path in sorted(folder(data).glob("*.json")):
        _end(path, lambda path=path: _finish(data, path, append, there))
    for place in sorted(folder(data).glob(f"{SWEEP}*")):
        _end(place, lambda place=place: _go_on(data, place))
    return sum(path.parent == data / "acts" for path in _left)


def _finish(data: Path, path: Path, append, there) -> None:
    try:
        act = read_record(path)
    except (Damaged, FileNotFoundError):
        return                    # written half: then nothing else was begun
    if "files" not in act:
        return
    texts, was = act["files"], act.get("was") or {}
    now = {}
    for name in texts:
        try:
            now[name] = _text(data / f"{name}.json")
        except ValueError:
            now[name] = ...       # cannot be read, so it is not what we wrote
    old = [name for name in texts if now[name] != texts[name] and now[name] == was.get(name)]
    begun = any(now[name] == texts[name] for name in texts)
    if not begun and len(old) < len(texts):
        # None of it is there, and one of them has been changed since, by a
        # hand in the folder. The rest alone would be half an act: it is off.
        _remove(path)
        return
    # What is neither as it was nor as we wrote it was saved later: it stays.
    for name in old:
        _put(data / f"{name}.json", texts[name])
    left = [ln for ln in act.get("lines") or [] if not there(ln.get("id"))]
    if left:
        append(left)
    _say_done(path, {k: act.get(k) for k in ("id", "who", "at", "answer")})


def _tidy(data: Path) -> None:
    """Old answers go, now and then. One that is under way never does. What
    called this is done already, so nothing here may fail."""
    global _tidied                                             # noqa: PLW0603
    now = time.time()
    if now - _tidied < 3600:
        return
    _tidied = now
    kept = []
    for path in folder(data).glob("*.json"):
        try:
            kept.append((path.stat().st_mtime, path))
        except OSError:
            continue
    for i, (when, path) in enumerate(sorted(kept, reverse=True)):
        try:
            if (i >= KEEP_MOST or now - when > KEEP_SECONDS) and "files" not in read_record(path):
                path.unlink()
        except (Damaged, OSError):
            continue
