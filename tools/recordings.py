"""What no backup has: the recordings, and the fights that wait. Out as one zip, and in again.

    data/sounds/        the DM's own sounds           data/studio/<campaign>/  a campaign's recordings
    data/lines/         the app's lines, recorded     data/held-fights/        fights stopped for the night

The backup of the page is text, and these are not records, so a new computer had
none of them and nothing said so. A recording cost money, and its maker does not
let it be passed on, so this file is for the person whose they are.

Bringing them in adds what is missing and replaces nothing. Every name in the
zip is checked against the few shapes there are: a zip names its own paths.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
import zipfile
import zlib
from pathlib import Path

import soundpack
import studio

NAME = r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,119}"
SHAPES = re.compile(rf"(?:(?:sounds|lines|studio/(?P<camp>{NAME}))/(?:old/)?{NAME}\.(?:mp3|json)|held-fights/{NAME}\.json)")
NO_FILE = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)", re.IGNORECASE)     # Windows
FOLDERS = ("sounds", "lines", "studio", "held-fights")
MOST_ONE = 8 * 1024 * 1024
MOST_ALL = 2 * 1024 * 1024 * 1024
MOST_FILES = 20000
_lock = threading.Lock()


class Refused(Exception):
    """Said to the person, as it is."""


def fits(name: str) -> bool:
    return bool(SHAPES.fullmatch(name)) and ".." not in name and not any(NO_FILE.match(p) for p in name.split("/"))


def files(data: Path) -> list[tuple[str, Path, int]]:
    """(name in the zip, where it is, bytes). A link leads somewhere else, so none is followed."""
    out = []
    for top in FOLDERS:
        root = data / top
        if root.is_symlink() or not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            name = path.relative_to(data).as_posix()
            try:
                if fits(name) and path.is_file() and path.resolve() == data.resolve() / name:
                    out.append((name, path, path.stat().st_size))
            except OSError:
                continue
    return out


def told(data: Path) -> dict:
    rows = files(data)
    now = [(n, size) for n, _, size in rows if "/old/" not in n]
    return {"recordings": sum(n.endswith(".mp3") for n, _ in now), "fights": sum(n.startswith("held-fights/") for n, _ in now),
            "bytes": sum(size for *_, size in rows)}


def pack(data: Path, out) -> tuple[int, list]:
    """Write the zip to the open file `out`. How many files are in it, and the
    names of those that are damaged here: they are left out, and the person hears of it."""
    n, bad = 0, []
    with zipfile.ZipFile(out, "w", allowZip64=True) as z:
        for name, path, _ in files(data):
            try:
                body = path.read_bytes()
            except FileNotFoundError:
                continue                       # taken out a moment ago
            if len(body) > MOST_ONE or _good(name, body) is None:
                bad.append(name)
                continue
            # An mp3 is packed already. The date is not told: it is nobody's.
            z.writestr(zipfile.ZipInfo(name), body, zipfile.ZIP_STORED if name.endswith(".mp3") else zipfile.ZIP_DEFLATED)
            n += 1
    return n, bad


def _body(z: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes:
    with z.open(info) as fh:
        body = fh.read(MOST_ONE + 1)           # what it says of its own size may be wrong
    if len(body) > MOST_ONE:
        raise Refused(f"{info.filename} is too big for a recording.")
    return body


def _good(name: str, body: bytes):
    """The object of a .json, True for a sound, None for what is damaged."""
    if name.endswith(".mp3"):
        if body[:3] == b"ID3" or (len(body) > 1 and body[0] == 0xFF and body[1] & 0xE0 == 0xE0):
            return True
    else:
        try:
            said = json.loads(body.decode("utf-8-sig"))
            if isinstance(said, dict):
                return said
        except (ValueError, RecursionError):
            pass
    return None


def _put(path: Path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, part = tempfile.mkstemp(prefix=".", suffix=".part", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(body)
        os.replace(part, path)
    finally:
        Path(part).unlink(missing_ok=True)


def _index(path: Path, theirs: dict, added: set, same: set) -> dict | None:
    """The list beside recordings that were here already. A row of theirs is taken
    when its recording is, or was the last time, when that stopped halfway: the
    length and the trim of one say nothing of another."""
    try:
        mine = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return None                            # the app sets a list aside that it cannot read, and not this
    if not isinstance(mine, dict):
        return None
    new = {k: v for k, v in theirs.items() if f"{k}.mp3" in added
           or (k not in mine and (f"{k}.mp3" in same or not (path.parent / f"{k}.mp3").exists()))}
    return {**mine, **new} if new else None


def unpack(data: Path, source: Path) -> dict:
    """Add what is missing here. Every name is looked at before the first is written. One
    that is damaged is left out and counted: the good ones beside it may be all there is."""
    try:
        with zipfile.ZipFile(source) as z, _lock:
            rows = [i for i in z.infolist() if not i.is_dir()]
            if not rows or not any(fits(i.filename) for i in rows):
                raise Refused("That is no file of recordings from Toon Anvil.")
            odd = next((i.filename for i in rows if not fits(i.filename)), None)
            if odd is not None or len({i.filename.casefold() for i in rows}) != len(rows):
                raise Refused("That file holds something that is no recording. Nothing was added.")
            if len(rows) > MOST_FILES or sum(i.file_size for i in rows) > MOST_ALL:
                raise Refused("That file is too big. Nothing was added.")
            if shutil.disk_usage(data).free < 2 * sum(i.file_size for i in rows) + (200 << 20):
                raise Refused("There is not enough room on the disk. Nothing was added.")
            for top in FOLDERS:
                if (data / top).is_symlink():
                    raise Refused(f"data/{top} is a link to another place, so nothing was added.")
            added, kept, bad, here, same, lost = 0, 0, 0, {}, {}, set()
            # The recordings first: what the lists beside them take depends on which came.
            for info in sorted(rows, key=lambda i: i.filename.endswith(".json")):
                path = data / info.filename
                if not path.parent.resolve().is_relative_to(data.resolve() / info.filename.split("/")[0]):
                    raise Refused("A folder here is a link to another place, so that was as far as it went.")
                try:
                    body = _body(z, info)
                except (zipfile.BadZipFile, zlib.error, EOFError, Refused):
                    body = b""
                said = _good(info.filename, body)
                if said is None:
                    bad += 1
                    lost.add(path)
                    continue
                if path.name in ("sounds.json", "lines.json"):
                    # A recording that came damaged has no row either, or the app would look for it.
                    less = {k: v for k, v in said.items() if path.parent / f"{k}.mp3" not in lost or (path.parent / f"{k}.mp3").exists()}
                    if less != said:
                        said, body = less, json.dumps(less, indent=1, ensure_ascii=False).encode("utf-8")
                if not path.exists():
                    _put(path, body)
                    added += path.suffix == ".mp3" or info.filename.startswith("held-fights/")
                    here.setdefault(path.parent, set()).add(path.name)
                    continue
                if path.name in ("sounds.json", "lines.json"):
                    with soundpack._lock, studio._lock:      # one may be recorded at this moment
                        both = _index(path, said, here.get(path.parent, set()), same.get(path.parent, set()))
                        if both is not None:
                            _put(path, json.dumps(both, indent=1, ensure_ascii=False).encode("utf-8"))
                elif path.read_bytes() != body:
                    kept += 1
                else:
                    same.setdefault(path.parent, set()).add(path.name)
            if bad == len(rows):
                raise Refused("Everything in that file is damaged. Nothing was added.")
            return {"added": added, "kept": kept, "bad": bad}
    except (zipfile.BadZipFile, NotImplementedError, EOFError, RuntimeError, zlib.error) as why:
        raise Refused("That file is damaged, or it is no file of recordings.") from why
