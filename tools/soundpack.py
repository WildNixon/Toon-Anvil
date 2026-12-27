"""The DM's own sounds: data/sounds/<name>.mp3 and one list beside them, sounds.json.

They stay on this computer, because their maker does not let them be passed on
as single files (docs/SFX-HANDOFF.md), and go to the phones at the table. Only
the names the app plays can be saved, and only as MP3. What is replaced or taken
out goes to data/sounds/old: it cost money.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import threading
import time
from pathlib import Path

LIST = Path(__file__).resolve().parent.parent / "app" / "data" / "sound-prompts.json"
MOST = 3 * 1024 * 1024                      # half a minute, at the best quality they make
_lock = threading.Lock()


def names() -> set[str]:
    return set(json.loads(LIST.read_text(encoding="utf-8"))["sounds"])


def _told(folder: Path) -> dict:
    """What the list says. A list nobody can read is no reason for silence."""
    try:
        said = json.loads((folder / "sounds.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return {}
    return {k: v for k, v in said.items() if isinstance(v, dict)} if isinstance(said, dict) else {}


def _number(value, low: float, high: float):
    good = isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high
    return value if good else None


def _ours(folder: Path, name: str) -> bool:
    """A file that lies here, and not a link to one that lies elsewhere."""
    path = folder / f"{name}.mp3"
    return path.is_file() and not path.is_symlink() and path.resolve().parent == folder.resolve()


def listing(folder: Path, *, whole: bool = False) -> dict:
    """{name: {v, volume, start, length}}. `whole` adds how each was made: for the DM."""
    told, out = _told(folder), {}
    for name in sorted(names()):
        try:
            if not _ours(folder, name):
                continue
            at = (folder / f"{name}.mp3").stat()
        except OSError:
            continue
        row = told.get(name, {})
        out[name] = {"v": f"{at.st_mtime_ns:x}-{at.st_size:x}", "volume": _number(row.get("volume"), 0, 4) or 1,
                     "start": _number(row.get("start"), 0, 30) or 0, "length": _number(row.get("length"), 0.05, 30)}
        if whole:
            out[name].update({k: row[k] for k in ("prompt", "made", "with", "model", "asked_seconds", "prompt_influence") if k in row})
    return out


def find(folder: Path, name: str) -> Path | None:
    return folder / f"{name}.mp3" if name in names() and _ours(folder, name) else None


def _save(folder: Path, told: dict, name: str = "", body: bytes = b"") -> None:
    """The list, and a sound with it. All of it is on the disk before anything
    that is there moves: a full disk takes nothing away."""
    new = {"sounds.json": json.dumps(told, indent=1, ensure_ascii=False).encode("utf-8")}
    if name:
        new = {f"{name}.mp3": body, **new}
    parts = {file: folder / f".{file}.{os.getpid()}.part" for file in new}
    try:
        for file, part in parts.items():
            part.write_bytes(new[file])
        for file, part in parts.items():
            if file != "sounds.json" or not _readable(folder):
                _put_away(folder, file)
            os.replace(part, folder / file)
    finally:
        for part in parts.values():
            part.unlink(missing_ok=True)


def _readable(folder: Path) -> bool:
    """Is the list one that _told could read? If not, it is set aside and not written over."""
    try:
        return isinstance(json.loads((folder / "sounds.json").read_text(encoding="utf-8-sig")), dict)
    except FileNotFoundError:
        return True
    except (OSError, ValueError, RecursionError):
        return False


def _put_away(folder: Path, file: str) -> None:
    here = folder / file
    if here.is_file():
        (folder / "old").mkdir(parents=True, exist_ok=True)
        os.replace(here, folder / "old" / f"{here.stem}-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 10**6:06d}{here.suffix}")


def is_mp3(body: bytes) -> bool:
    return body[:3] == b"ID3" or len(body) > 2 and body[0] == 0xFF and body[1] & 0xE6 == 0xE2


def keep(folder: Path, name, audio, about) -> str | None:
    """Save one. Answers what is wrong with it, or None."""
    if not isinstance(name, str) or name not in names():
        return "The app has no sound of that name."
    head = "data:audio/mpeg;base64,"
    if not isinstance(audio, str) or not audio.startswith(head) or len(audio) > MOST * 4 // 3 + 100:
        return "That is not an MP3 the app can keep."
    try:
        body = base64.b64decode(audio[len(head):], validate=True)
    except (ValueError, binascii.Error):
        body = b""
    if not is_mp3(body):
        return "That is not an MP3 the app can keep."
    about = about if isinstance(about, dict) else {}
    row = {"file": f"{name}.mp3", "made": time.strftime("%Y-%m-%d"), "with": "ElevenLabs"}
    row.update({k: about[k][:n] for k, n in (("prompt", 1000), ("model", 80)) if isinstance(about.get(k), str)})
    for key, low, high in (("volume", 0, 4), ("start", 0, 30), ("length", 0.05, 30), ("asked_seconds", 0.5, 30), ("prompt_influence", 0, 1)):
        if (number := _number(about.get(key), low, high)) is not None:
            row[key] = number
    with _lock:
        folder.mkdir(parents=True, exist_ok=True)
        _save(folder, {**_told(folder), name: row}, name, body)
    return None


def drop(folder: Path, name) -> str | None:
    """Back to the free one."""
    if not isinstance(name, str) or name not in names():
        return "The app has no sound of that name."
    with _lock:
        told = _told(folder)
        if told.pop(name, None) is not None:
            _save(folder, told)
        _put_away(folder, f"{name}.mp3")
    return None
