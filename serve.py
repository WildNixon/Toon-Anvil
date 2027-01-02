"""Toon Anvil static server + JSON API.

    python serve.py [--port 7801] [--host 127.0.0.1]

Serves app/ as a PWA (correct MIME types, no-cache on source so edits show up
on reload) and exposes a small JSON API, so that every browser and phone at the
table reads and writes ONE dataset.

Records are stored as readable JSON on disk under data/, so characters are
diffable, backup-able and directly handable to a DM. The event log is JSON
Lines, appended never rewritten, rotated at 100 MB.

Stdlib only. No dependencies, no build step.
"""
from __future__ import annotations

import argparse
import bisect
import copy
import difflib
import errno
import functools
import hashlib
import hmac
import gzip
import io
import ipaddress
import itertools
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import sys
import tempfile
import threading
import time
import zlib
from collections import Counter, deque
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
DATA = ROOT / "data"
# The release number, from the one file that is the truth for it. A copy
# of the repo without it still boots - it just says so in /api/health
# rather than inventing a number.
try:
    VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip() or "0.0.0+unknown"
except OSError:
    VERSION = "0.0.0+unknown"

KINDS = {"characters", "campaigns", "homebrew", "npcs", "pages", "preps", "shops", "encounters", "maps", "trades", "chests",
         # What the DM made or keeps out of sight: app/modes/dm/drawer.js.
         "drawer",
         # Talks with the DM's people: app/core/scenes.js.
         "scenes",
         # The rules a table plays by: the DM's own part, and what is counted. player_rules() in tools/table.py.
         "rules-dm", "rule-counts",
         # What is so in a published world, out of the DM's own books: app/core/realm.js.
         "realms",
         # Content ingested from a dropped PDF or written by hand. Kept apart
         # from app/data/compendium so the bundled SRD can be rebuilt without
         # taking somebody's homebrew with it.
         "custom-monsters", "custom-items", "custom-spells",
         # Who is at the table. Written by tools/table.py on join; stored
         # here too so a DM can rename or recolour a player.
         "profiles"}
EVENT_LOG = DATA / "events.jsonl"
MAX_LOG_BYTES = 100 * 1024 * 1024
# The biggest PDF that is taken. The page asks for this number and says it
# before it sends anything.
MAX_BOOK_BYTES = 1024 * 1024 * 1024
KEEP_FREE = 50 * 1024 * 1024      # room a book must leave for what the table saves
BOOK_SILENCE = 60.0               # seconds without a byte, and a sending is given up

# The inbox is the ONLY place a human puts files, and nothing else writes to
# it. Previously extraction dumped 118 generated files here, which buried the
# thing it is for.
INBOX = ROOT / "inbox"
LIBRARY = ROOT / "library"
EXTRACTED = LIBRARY / "extracted"
CORPUS = LIBRARY / "corpus"
MANIFEST = LIBRARY / "_manifest.json"
# Where the user's source PDFs LIVE, one category folder each - the inbox is
# only a doorway. tools/shelf.py owns the layout; the routes here just call it.
SHELF = LIBRARY / "shelf"
_ONE_PICTURE = threading.Lock()        # pages are drawn one after another
EXAMPLES = ROOT / "examples"

DROP_SUFFIXES = {".html", ".htm", ".json", ".md", ".markdown", ".pdf", ".txt"}

# tools/ is not a package, so the dozen routes that reach into it import
# lazily and each one used to push the path itself. Unguarded, that grew
# without bound: _table() runs on nearly every API call, so an evening of
# play left thousands of identical entries for every subsequent import to
# walk. Once is enough, and once is what this does.
TOOLS = ROOT / "tools"

# run.py is the documented front door. It runs its checks, then hands these
# lines down so the addresses print ONCE, last, after the socket is actually
# bound - what a DM reads off the screen is then a URL that already works.
# Two address blocks under two different labels is two answers to the only
# question anyone asks at setup: what do the players type?
BANNER_NOTES: list[str] = []

# --solo-lan: with no table open, let other devices do what this one may.
SOLO_LAN = False


def tools_on_path() -> None:
    """Make `import table` and friends work, exactly once per process."""
    p = str(TOOLS)
    if p not in sys.path:
        sys.path.insert(0, p)


tools_on_path()
import table  # noqa: E402
from shelf import file_hash, now_iso  # noqa: E402
from table import (PICTURE_FIELD, PICTURE_TYPES, Damaged, FileBusy,  # noqa: E402
                   light_record, list_map, patiently, picture_of, plain_json, read_map, read_page,
                   read_record, set_aside, write_whole)
import adding  # noqa: E402
import buying  # noqa: E402
import castboard  # noqa: E402
import ending  # noqa: E402
import landing  # noqa: E402
import recordings  # noqa: E402
import giving  # noqa: E402
import handin  # noqa: E402
import shape  # noqa: E402
import together  # noqa: E402
import trading  # noqa: E402


def saves(route):
    """A save that could not land answers with an error, never with silence."""
    @functools.wraps(route)
    def answer(self):
        try:
            return route(self)
        except FileBusy as err:
            return self._send_json({"error": f"not saved - {err.args[0]}"}, 500)
        except ConnectionError:
            raise                      # the caller went away: nobody to tell
        except RecursionError:         # what was sent, or what is saved there from before MOST_DEEP
            return self._send_json({"error": "not saved: it is nested too deep"}, 400)
        except OSError as err:
            sys.stderr.write(f"  not saved: {err}\n")
            why = "the disk is full" if err.errno in DISK_FULL \
                else (err.strerror or type(err).__name__)
            return self._send_json({"error": f"not saved: {why}"}, 500)
    return answer


# No room, over a quota, and a file past the size the system allows.
DISK_FULL = {getattr(errno, n, None) for n in ("ENOSPC", "EDQUOT", "EFBIG")} - {None}


def split_host(host: str) -> tuple[str, str]:
    """("name", "port") from a Host header or the end of an Origin."""
    m = re.fullmatch(r"(\[[0-9a-f:.]+\]|[^:\[\]]*)(?::(\d+))?", host)
    return (m[1].strip("[]").rstrip("."), m[2] or "80") if m else (host, "")


def port_of(host: str) -> str:
    return split_host(host)[1]


def is_loopback(host: str) -> bool:
    return split_host(host)[0] in ("localhost", "127.0.0.1", "::1")


def own_name(host: str) -> bool:
    """Could this Host be a machine at home, and not a website?

    An address, a bare machine name, or a name ending the way routers end
    them. A name with a public ending is a site that has pointed itself here.
    """
    name = split_host(host)[0]
    if "." not in name or ":" in name:
        return True
    if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", name):
        return True
    return name.endswith((".local", ".lan", ".home", ".internal", ".localdomain",
                          ".home.arpa", ".localhost")) \
        or name == socket.gethostname().lower()   # not getfqdn(): it asks the
                                                  # network, 10 s on a Mac


class Server(ThreadingHTTPServer):
    # On Windows "reuse" lets a second server take a port that is in use, and
    # the two then share the game between them. Everywhere else it only means
    # not waiting a minute after a restart.
    allow_reuse_address = sys.platform != "win32"
    # How many may knock at once. The usual 5 made a table arriving together
    # wait one or two seconds for the system to knock again.
    request_queue_size = 128

    def server_bind(self) -> None:
        # Python's own asks the network for this computer's full name, which
        # nothing here uses. A Mac can take seconds to find that it has none.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def read_manifest() -> dict:
    import shelf as shelf_mod                                  # noqa: PLC0415
    return shelf_mod.read_manifest({"manifest": MANIFEST})


def write_manifest(man: dict) -> None:
    import shelf as shelf_mod                                  # noqa: PLC0415
    shelf_mod.write_manifest(man, {"manifest": MANIFEST})


_hashes: dict[tuple, str] = {}


def inbox_hash(path: Path) -> str | None:
    """The hash of a file in the inbox, worked out once for each version of it."""
    try:
        st = path.stat()
        key = (str(path), st.st_size, st.st_mtime_ns)
        if key not in _hashes:
            _hashes[key] = file_hash(path)
        return _hashes[key]
    except OSError:
        return None


def autosplit_inbox() -> list[str]:
    """Split any PDF in the inbox that we have not already processed.

    Keyed by file HASH rather than name, so re-dropping the same document is a
    no-op and renaming it is not. Output goes to library/extracted/<document>/,
    never back into the inbox. One that was refused is known too, and only a
    person has it tried again.
    """
    tools_on_path()
    import shelf as shelf_mod                                  # noqa: PLC0415
    from extras import READ_PDF, missing                       # noqa: PLC0415
    # Without the packages nothing is recorded, so the files are split on the
    # first visit after they are installed.
    if missing(READ_PDF):
        return []
    names = []
    for path in sorted(INBOX.iterdir()) if INBOX.exists() else []:
        if not path.is_file() or path.suffix.lower() != ".pdf":
            continue
        digest = inbox_hash(path)
        if not digest or digest in read_manifest().get("processed", {}):
            continue
        with shelf_mod.one_at_a_time(digest):
            if digest in read_manifest().get("processed", {}):
                continue                                       # dropped on the page meanwhile
            try:
                new = shelf_mod.read_book(path, digest, {"file": path.name, "at": now_iso()}, _shelf_paths())
            except ImportError:
                break
            # Every manifest writer takes the one lock, and only after a change.
            with shelf_mod.manifest_lock(_shelf_paths()):
                man = read_manifest()
                man.setdefault("processed", {})[digest] = new
                write_manifest(man)
        names.append(path.name)
        _split_now.append(digest)
    if read_manifest().get("processed"):
        shelf_mod.refresh_small(_shelf_paths(), INBOX)
    return names


# The reading of the inbox goes on beside the page that asked for the list.
_split_now: list[str] = []      # hashes, in the order they were read; nothing is taken out
_inbox_reader: threading.Thread | None = None
_inbox_lock = threading.Lock()
INBOX_WAIT = 1.5        # a small file is done by then, and is in the first answer


def read_inbox() -> None:
    """Start reading what is new in the inbox, if nobody does."""
    global _inbox_reader
    started = None
    with _inbox_lock:
        if not (_inbox_reader and _inbox_reader.is_alive()):
            _inbox_reader = started = threading.Thread(target=autosplit_inbox, daemon=True)
            started.start()
    if started:
        started.join(INBOX_WAIT)


def split_since(heard: str) -> tuple[list[str], str]:
    """(files, mark): the books that were read in this run, from the inbox or
    sent from a page, after the mark `heard`, which an earlier answer gave.
    Asking uses nothing up, so each of the DM's screens hears of a book. One
    that could not be read is not among them, nor one that is gone again."""
    done = _split_now[:]
    said = re.fullmatch(RUN + r"-([0-9]{1,9})", heard)
    books = read_manifest().get("processed", {})
    new = [books.get(d, {}) for d in dict.fromkeys(done[int(said[1]) if said else 0:])]
    return [e["file"] for e in new if e.get("file") and e.get("outputDir") and not e.get("error")], f"{RUN}-{len(done)}"


def book_answer(entry: dict, digest: str) -> dict:
    """What the page is told after a book was read."""
    import shelf as shelf_mod                                  # noqa: PLC0415
    return {
        "ok": True, "alreadyKnown": entry.get("alreadyKnown", False),
        "name": entry.get("file"), "hash": entry.get("hash", digest),
        "category": entry.get("category"),
        "wordsOf": entry.get("wordsOf"),               # the app made it itself, out of the pictures of that one
        "confidence": entry.get("confidence"),
        "evidence": entry.get("evidence", []),
        "slug": shelf_mod.folder_name(entry),
        "written": entry.get("written", {}),
        "pages": entry.get("pages"),
        "error": entry.get("error"),
        **shelf_mod.found_in(entry),
        # A book that failed this time keeps what it gave before. Why it failed is the news.
        **({"say": entry["say"], "why": entry.get("why")} if entry.get("error") and entry.get("say") else {}),
    }


def _shelf_paths() -> dict:
    return {"shelf": SHELF, "extracted": EXTRACTED, "manifest": MANIFEST}


# --------------------------------------------------------------------------
# change feed
# --------------------------------------------------------------------------
#
# Every write bumps a counter and appends {rev, kind, id} to a small ring.
# Clients hold the last rev they saw and ask what has happened since, either by
# holding a stream open or by polling. That is the whole mechanism: the server
# says WHAT changed, never the record itself, so a client re-fetches only what
# it actually displays and there is one source of truth for the data.
#
# In memory on purpose. A restart resets the counter, and clients handle that
# by re-fetching everything - which is the correct response to "the server you
# were talking to went away".
_rev = 0
# Which run of the server this is. The counter starts again with it, so a
# phone that slept through a restart can hold a number this run has passed.
RUN = secrets.token_hex(4)
_changes: list[dict] = []
_rev_lock = threading.Lock()
_rev_wake = threading.Condition(_rev_lock)
MAX_CHANGES = 500

# One thread per held stream, so this is a real resource. Six players is
# nothing; a runaway client reconnecting in a loop is not.
MAX_STREAMS = 16
_streams = 0
_stream_lock = threading.Lock()


def bump(kind: str, rid: str | None = None, by: str | None = None, about: list | None = None,
         unseen: bool = False) -> int:
    """Record that something changed. Returns the new revision.

    `by` is the client that caused it, so a browser can ignore the echo of its
    own write. Without that a tab re-renders on its own keystrokes and the
    cursor jumps mid-word. `about` is the lines of the log it is for, when only
    some readers have them; _changes asks, and it is never sent. Nor is `unseen`:
    no player may know that this happened, and by the time they ask, the record
    may be gone and nobody could say so any more.
    """
    global _rev
    with _rev_wake:
        _rev += 1
        _changes.append({"rev": _rev, "kind": kind, "id": rid,
                         "by": by, "at": time.time(), **({"about": about} if about else {}),
                         **({"unseen": True} if unseen else {})})
        if len(_changes) > MAX_CHANGES:
            del _changes[:-MAX_CHANGES]
        _rev_wake.notify_all()
        return _rev


def changes_since(since: int, run: str | None = None) -> tuple[int, list[dict], bool]:
    """(current rev, changes after `since`, whether the gap was too large).

    `gap` is the honest answer to "you have been away longer than my memory".
    A client that sees it re-fetches everything rather than believing it is up
    to date on the strength of a partial list. `run` is the server run the
    client counted in; another one than this is a gap, whatever the numbers.
    """
    with _rev_lock:
        # A client AHEAD of us means this process restarted and the counter
        # reset. Everything they believe may be stale, so that is a gap too -
        # not "nothing new since 99".
        if since > _rev or (run and run != RUN):
            return _rev, [], True
        if not _changes:
            return _rev, [], False
        oldest = _changes[0]["rev"]
        gap = since < oldest - 1
        return _rev, [c for c in _changes if c["rev"] > since], gap


ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._()-]{0,180}$")
_write_lock = threading.Lock()
# Book uploads currently being split: content hash -> the name the page gave
# its sending. A double-drop of the same 300-page PDF must not run two
# pdfplumber passes into one output dir; the second request gets a 409 with the
# hash, and the page follows the first reading.
_shelving: dict[str, str] = {}
_sheets_read: set[str] = set()      # the seats whose character PDF is being read now
_coming: set[Path] = set()        # the files this server writes uploads to
LEFT_ALONE = 300.0                # seconds untouched, and nobody is at it any more


def being_read(digest: str) -> bool:
    """An upload on its way, or a book of the shelf that is read again."""
    tools_on_path()
    import pdf_guard                                           # noqa: PLC0415
    return digest in _shelving or (_pictures.get(digest) or {}).get("state") == "reading" or any(r["hash"] == digest for r in pdf_guard.reading())


# A book whose pages are only pictures: tools/page_words.py writes a copy with
# words, and the copy goes on the shelf as a book of its own. hash -> {state, error},
# and `copy` while the copy itself is read, which takes as long as any book.
_pictures: dict[str, dict] = {}
_pictures_lock = threading.Lock()


def pictures_now(digest: str, look: bool = False) -> tuple[dict, int]:
    """Can the pictures of this book be read here, how far is it, and what came of it."""
    tools_on_path()
    import page_words                                          # noqa: PLC0415
    import pdf_guard                                           # noqa: PLC0415
    done = read_manifest().get("processed", {})
    entry = done.get(digest)
    if not entry:
        return {"error": "That book is not in the library."}, 404
    if look:                               # somebody may have installed one since
        page_words.engine.cache_clear()
    with _pictures_lock:
        now = dict(_pictures.get(digest) or {})
    how = page_words.engine()
    own = now.get("copy")
    if own and now.get("halted") and now.get("state") == "reading":
        pdf_guard.stop(own)                # its own job may have begun only after the Stop
    row = next((r for r in pdf_guard.reading() if r["hash"] == (own or digest) and now.get("state") == "reading"), None)
    copy = done.get(entry.get("wordsCopy") or "")
    return {"engine": how, "with": page_words.NAMES.get(how), "system": sys.platform, "state": now.get("state"), "error": now.get("error"),
            **({"sorting": True} if own and now.get("state") == "reading" else {}),
            **({"page": row["page"], "pages": row["pages"], "waits": row["job"] == "waits"} if row else {}),
            "copy": book_answer(copy, entry["wordsCopy"]) if copy else None}, 200


def read_pictures(digest: str) -> tuple[dict, int]:
    """Begin to read them. pictures_now() says how it goes."""
    tools_on_path()
    import page_words                                          # noqa: PLC0415
    import shelf as shelf_mod                                  # noqa: PLC0415
    entry = read_manifest().get("processed", {}).get(digest)
    if not entry:
        return {"error": "That book is not in the library."}, 404
    source = shelf_mod._source_of(entry, digest, INBOX)
    if not source:
        return {"error": "The PDF of this book is no longer here. Drop it again, and then have its pages read."}, 404
    if not page_words.engine():
        return {"error": "This computer has no text recognition that the app can use."}, 501
    with _pictures_lock:
        if being_read(digest):
            return {"busy": True, "error": "That book is being read already."}, 409
        _pictures[digest] = {"state": "reading"}
    report = shelf_mod.report_of(entry.get("outputDir"))
    threading.Thread(target=_copy_with_words, args=(digest, source, entry, report), daemon=True).start()
    return {"ok": True, "state": "reading"}, 200


def take_off(entry: dict) -> list:
    """The PDF of a book off the shelf, and what was read from it. What was there."""
    removed = []
    src = Path(entry["shelfPath"]).resolve()
    if SHELF.resolve() in src.parents and src.exists():
        patiently(src.unlink)
        removed.append("pdf")
    if entry.get("outputDir"):
        out = Path(entry["outputDir"]).resolve()
        if EXTRACTED.resolve() in out.parents and out.exists():
            shutil.rmtree(out)
            removed.append("extraction")
    return removed


def stop_pictures(digest: str) -> bool:
    """End the reading of its pictures, or that of the copy that came of it."""
    import pdf_guard                                           # noqa: PLC0415
    with _pictures_lock:
        now = _pictures.get(digest) or {}
        if now.get("state") != "reading" or now.get("kept"):
            return False
        now["halted"] = True               # seen between two jobs too, when none is running that could be ended
        copy = now.get("copy")
    if copy:
        pdf_guard.stop(copy)
    return True


def _copy_with_words(digest: str, source: Path, entry: dict, report: dict) -> None:
    import pdf_guard                                           # noqa: PLC0415
    import shelf as shelf_mod                                  # noqa: PLC0415
    tmp = SHELF / ".incoming" / f"{secrets.token_hex(8)}.part"
    name = str(entry.get("file") or source.name)
    now = {"state": "failed", "error": "The pages could not be read. Try it again."}

    def go_on():
        with _pictures_lock:
            if _pictures[digest].get("halted"):
                raise pdf_guard.Stopped()
    try:
        tmp.parent.mkdir(parents=True, exist_ok=True)
        _coming.add(tmp)
        go_on()
        # The reader knows which pages it could not read, also where a shop put a line of text on each.
        made = pdf_guard.run("words", {"path": str(source), "copy": str(tmp), "garbled": report.get("garbled") or [], "pictures": report.get("unread") or []}, digest, name)
        go_on()
        if made["words"] < 5:
            now["error"] = "No words were found on these pages. They may be drawings or maps, or the scan is too faint."
        else:
            copy = shelf_mod.file_hash(tmp)
            # The same scan gives the same copy. One that is on the shelf from before is not ours to take off.
            had = copy in read_manifest().get("processed", {})
            with _pictures_lock:
                _pictures[digest]["copy"] = copy
            # It says nearly the same as the book it was made of, and is wanted all the same.
            answer, status = Handler._shelve(shelf_mod, tmp, None, f"{Path(name).stem} (with words).pdf", copy, {"told": ["apart"], "wordsOf": digest})
            with _pictures_lock:
                halted = _pictures[digest].get("halted")
                _pictures[digest]["kept"] = not halted
            if halted:
                now = {"state": "stopped"}
                with shelf_mod.manifest_lock(_shelf_paths()):
                    man = read_manifest()
                    half = man.get("processed", {}).get(copy)
                    if not had and half and half.get("shelfPath"):
                        take_off(half)
                        del man["processed"][copy]
                        write_manifest(man)
            elif status == 200:
                with shelf_mod.manifest_lock(_shelf_paths()):
                    man = read_manifest()
                    if digest in man.get("processed", {}):
                        man["processed"][digest]["wordsCopy"] = copy
                        write_manifest(man)
                now = {"state": "done"}
            else:
                now["error"] = answer["error"]
    except pdf_guard.Stopped:
        now = {"state": "stopped"}
    except pdf_guard.Heavy as exc:
        now["error"] = ("Reading these pages took too long, so it was stopped. Print a part of the book to a new PDF, and drop that one." if str(exc) == "time"
                        else "These pages need more memory than there is. Print a part of the book to a new PDF, and drop that one.")
    except pdf_guard.Unread as exc:
        if exc.kind == "NoWords":
            now["error"] = str(exc)
        elif f"[Errno {errno.ENOSPC}]" in str(exc):
            now["error"] = "The disk is full. Make room, and try it again."
        sys.stderr.write(f"  the pictures of a book were not read: {exc.kind}: {exc}\n")
    except ImportError as exc:
        import extras                                          # noqa: PLC0415
        now["error"] = " ".join([str(exc).split(". ")[0] + ".", *extras.how_to()])
    except Exception as exc:                                   # noqa: BLE001
        if getattr(exc, "errno", None) in DISK_FULL:
            now["error"] = "The disk is full. Make room, and try it again."
        sys.stderr.write(f"  the pictures of a book were not read: {type(exc).__name__}: {exc}\n")
    finally:
        _coming.discard(tmp)
        with _pictures_lock:
            _pictures[digest] = now
        try:
            if tmp.exists():
                patiently(tmp.unlink)
        except (OSError, FileBusy) as exc:     # clear_leftovers() takes it at the next start
            sys.stderr.write(f"  {tmp} could not be removed: {type(exc).__name__}\n")


def clear_leftovers() -> None:
    """What a server that was ended half way left: parts of uploads, and the
    unfinished folder of a reading. A second server may be at work in the same
    folder, on another port. So each one touches its own uploads, which can wait
    long for their turn, and only what nobody touched for minutes goes."""
    for mine in list(_coming):
        try:
            os.utime(mine)
        except OSError:
            pass                           # filed meanwhile
    old = time.time() - LEFT_ALONE
    for left in [*DATA.glob(".recordings-*.part"), *SHELF.glob(".incoming/*"), *EXTRACTED.glob("*/.new-*")]:
        try:
            if left in _coming or left.stat().st_mtime > old:
                continue
            if left.is_dir():
                shutil.rmtree(left, ignore_errors=True)
            else:
                left.unlink()
        except OSError:
            pass                           # in use, or not ours to remove


def _keep_clear() -> None:
    while True:
        try:
            clear_leftovers()
        except Exception as exc:                               # noqa: BLE001
            sys.stderr.write(f"  leftovers not cleared: {exc}\n")
        time.sleep(60)


def room_for_books() -> int | None:
    """The bytes a book may still take, or None if the disk does not say."""
    try:
        at = next(p for p in (SHELF, *SHELF.parents) if p.exists())
        return max(0, shutil.disk_usage(at).free - KEEP_FREE)
    except OSError:
        return None


def event_files() -> list[Path]:
    """The whole log, oldest file first. At MAX_LOG_BYTES the live file is set
    aside as events-<stamp>.jsonl; it is still the campaign's history, and
    reading only the live one made every total start again from nothing."""
    old = sorted(DATA.glob("events-*.jsonl"))
    return old + ([EVENT_LOG] if EVENT_LOG.exists() else [])


def lines_back(path: Path, block: int = 65536):
    """A file's lines, last first, reading only as far back as the caller goes."""
    with path.open("rb") as fh:
        fh.seek(0, 2)
        at, tail = fh.tell(), b""
        while at > 0:
            step = min(block, at)
            at -= step
            fh.seek(at)
            parts = (fh.read(step) + tail).split(b"\n")
            tail = parts[0]
            yield from reversed(parts[1:])
        yield tail


def parse_event(line: bytes) -> dict | None:
    try:
        ev = plain_json(line.decode("utf-8").strip()) if line.strip() else None
    except (ValueError, RecursionError):
        return None                      # a torn line must not kill the log
    return ev if isinstance(ev, dict) else None


def read_events(want, limit: int, types: tuple = ()) -> list[dict]:
    """The newest `limit` events that `want` accepts, oldest first; every one
    of them when limit is 0. The limit counts MATCHES. It used to cut the log
    first and filter after, so a chart of purchases lost its early days to
    whatever dice had been rolled since.

    With `types` a line that does not have one of them in it is not taken
    apart. A rare type was looked for through the whole log, on every hit."""
    names = [json.dumps(t).encode() for t in types]

    def read(lines):
        return map(parse_event, (ln for ln in lines if any(n in ln for n in names)) if names else lines)

    if limit <= 0:
        out = []
        for path in event_files():
            with path.open("rb") as fh:
                out += [ev for ev in read(fh) if ev and want(ev)]
        return out
    out = []
    for path in reversed(event_files()):
        for ev in read(lines_back(path)):
            if ev and want(ev):
                out.append(ev)
                if len(out) >= limit:
                    return out[::-1]
    return out[::-1]


def restore_events(events: list[dict], *, look: bool = False) -> int:
    """Put a backup's history back. Returns how many events were new, or would be with `look`.

    They go in a file of their own that sorts ahead of the live log, which is
    how the log already keeps its past: nothing that is there is rewritten.
    Compared whole rather than by id, because ids start again at e1 every time
    a page loads and two different nights share them."""
    def key(ev: dict) -> str:
        # A word between two players has no text in a backup, and is the same line.
        return json.dumps(table.closed_word(ev), sort_keys=True, ensure_ascii=False)

    DATA.mkdir(parents=True, exist_ok=True)
    with _write_lock:
        together.mend(DATA)
        have = Counter(key(ev) for ev in read_events(lambda _: True, 0))
        new = []
        for ev in events:
            k = key(ev)
            if have[k]:
                have[k] -= 1
            else:
                new.append(ev)
        if look or not new:
            return len(new)
        new.sort(key=lambda ev: str(ev.get("ts") or ""))
        digits = re.sub(r"[^0-9]", "", str(new[-1].get("ts") or ""))[:14].ljust(14, "0")
        n = len(list(DATA.glob("events-*-restored-*.jsonl")))
        path = DATA / f"events-{digits[:8]}-{digits[8:]}-restored-{n:04d}.jsonl"
        write_whole(path, "".join(json.dumps(ev, ensure_ascii=False) + "\n" for ev in new))
    return len(new)


def line_stamp() -> str:
    """When a line was written, as a browser writes it. A screen leaves out what is from
    before the table was opened, and that moment is kept to the thousandth: a line in whole
    seconds, written in the second the table was opened in, looked older and was never shown."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def append_events(events: list[dict]) -> None:
    """Add lines to the live log. Called under _write_lock.

    A crash can leave half a line at the end. What is written next must not be
    glued to it, or both are lost. And lines that do not fit on the disk are
    taken back whole, because the browser is told they were not saved.
    """
    data = "".join(json.dumps(ev, ensure_ascii=False) + "\n" for ev in events).encode("utf-8")
    with EVENT_LOG.open("ab+", buffering=0) as fh:
        end = fh.seek(0, 2)
        if end:
            fh.seek(end - 1)
            if fh.read(1) != b"\n":
                data = b"\n" + data
        try:
            rest = memoryview(data)
            while rest:
                rest = rest[fh.write(rest):]
        except OSError:
            fh.truncate(end)
            raise


# --------------------------------------------------------------------------
# one act, several records
# --------------------------------------------------------------------------

# Records whose change may end an effect on somebody else.
SETTLES = {"characters", "encounters", "campaigns"}


def _hero_kept(rid: str) -> dict | None:
    try:
        return read_record(kind_dir("characters") / f"{rid}.json") if safe_id(rid) else None
    except (Damaged, OSError):
        return giving.UNREAD


def _brew_kept(rid: str) -> dict | None:
    try:
        return read_record(kind_dir("homebrew") / f"{rid}.json") if safe_id(rid) else None
    except (Damaged, OSError):
        return None


def heroes_kept() -> dict:
    """Every hero that can be read, by id."""
    out = {}
    for path in kind_dir("characters").glob("*.json"):
        try:
            out[path.stem] = read_record(path)
        except (Damaged, OSError):
            continue
    return out


def fight_kept() -> dict | None:
    try:
        return read_record(kind_dir("encounters") / "current.json")
    except (Damaged, OSError):
        return None


def trades_kept(rid=None):
    """One trade by its id, or None. Without an id, all that can be read."""
    if rid is not None:
        path = kind_dir("trades") / f"{rid}.json"
        try:
            return read_record(path) if isinstance(rid, str) and safe_id(rid) else None
        except (Damaged, OSError):
            return None
    out = []
    for path in kind_dir("trades").glob("*.json"):
        try:
            out.append(read_record(path))
        except (Damaged, OSError):
            continue
    return out


def chest_kept(cid) -> dict:
    """The party chest of a campaign, or of none. One that cannot be read is
    never taken for an empty one."""
    rid = cid if safe_id(cid) else "party"
    try:
        return {**read_record(kind_dir("chests") / f"{rid}.json"), "id": rid}
    except FileNotFoundError:
        return {"id": rid, "campaignId": cid, "inventory": [], "currency": {}}
    except Damaged:
        raise together.Refused("The party chest cannot be read. A daily copy can be put back in Settings.") from None


def campaign_played():
    """The campaign marked as the one being played, for play with no table."""
    for path in sorted(kind_dir("campaigns").glob("*.json")):
        try:
            if read_record(path).get("active"):
                return path.stem
        except (Damaged, OSError):
            continue
    return None


def world_day_kept(cid):
    """How far that campaign has come, the hour in it. For what lasts so many minutes."""
    try:
        return giving.world_day(read_record(kind_dir("campaigns") / f"{cid}.json")) if safe_id(cid) else None
    except (Damaged, OSError):
        return None


def day_kept(cid):
    try:
        return read_record(kind_dir("campaigns") / f"{cid}.json").get("day") if safe_id(cid) else None
    except (Damaged, OSError):
        return None


def change_together(mod, who: dict | None, ident: str, records: dict, lines: list, answer: dict, also: dict | None = None) -> None:
    """Write several records and the Story's lines about them, all or none.

    `records` is {(kind, id): record}, worked out from what is on disk under
    the _write_lock that the caller still holds. `lines` are {type, characterId,
    payload}. An act asked again by the same `who` with the same `ident` never
    comes this far: together.said_before() has its answer. `also` are other acts
    that are done by this one, {ident: answer}. Raises OSError when nothing could
    be written.
    """
    files, now = {}, write_stamp()
    why = next(filter(None, (ending.shut(DATA, kind, rid, rec) for (kind, rid), rec in records.items())), None) \
        or ending.shut_lines(DATA, lines)       # a shop's sale is a line and no record of the shop
    if why:
        raise together.Refused(why, 403)
    for (kind, rid), rec in records.items():
        if kind in table.PACKS:
            rec = table.plain_veils(rec)
        files[f"{kind}/{rid}"] = {**rec, "id": rid, "updatedAt": now}
        keep_yesterday(kind, rid, kind_dir(kind) / f"{rid}.json")
    for other, said in (also or {}).items():
        files[f"acts/{other}"] = {"id": other, "who": (who or {}).get("id") or "here", "at": time.time(), "answer": said}
    told = [{"id": f"{ident}-{i}", "ts": line_stamp(), "actor": "table", **ln} for i, ln in enumerate(lines)]
    if told and mod is not None:
        idle = time.time() - EVENT_LOG.stat().st_mtime if EVENT_LOG.exists() else 0
        told = mod.stamp_events(told, who or {"role": "dm"}, idle, ours=True)
    was = fight_kept() if ("encounters", "current") in records else None
    texts = together.run(DATA, ident, (who or {}).get("id") or "here", files, told, answer, append_events)
    for (kind, rid) in records:
        keep_copy(kind, rid, texts[f"{kind}/{rid}"], time.time(), every=COPY_EVERY)
        # Nobody's own echo: also the screen that asked has to read them anew.
        bump(kind, rid, None, unseen=table.unsaid_fight(kind, was, records[(kind, rid)]))
    if told:
        # As in POST /api/events: lines that only some may read wake only them.
        some = mod is not None and all(mod.for_some(ev) for ev in told)
        bump("events", None, None, told if some else None)


# The fight on the one screen that plays with no table, as it last said. Only
# for whose turn it is: that screen asks for its own clock. After ten minutes
# of silence nobody plays it any more, or the next click there says it again.
_solo = {"fight": None, "at": 0.0}
SOLO_MOST = 600


def played_alone() -> dict | None:
    return _solo["fight"] if time.monotonic() - _solo["at"] < SOLO_MOST else None


def heroes_seen() -> dict:
    """heroes_kept(), and giving.UNREAD for one that is there and cannot be read:
    what it gave is not over because of a damaged file."""
    out = heroes_kept()
    for path in kind_dir("characters").glob("*.json"):
        out.setdefault(path.stem, giving.UNREAD)
    return out


def settle_effects(mod, who: dict | None, fight: dict | None, was: dict | None = None,
                   day: tuple | None = None, timed: bool = True, ours: bool = False) -> set:
    """What the fight's clock, a giver's concentration or a new day ended or
    brought back, on every hero, and on the rows of the table's own fight
    (`ours`). Called under _write_lock after that change is saved. It only
    compares, so one that fails is made good by the next.
    Returns what changed, as {(kind, id)}."""
    heroes = heroes_seen()
    known = giving.meet(heroes, fight)
    changed, now, lines = giving.settle_all({**heroes, **known}, fight, was, day, timed, played_alone())
    records = {("characters", hid): hero for hid, hero in {**known, **changed}.items()}
    if ours and fight and now != fight:
        records[("encounters", "current")] = now
    if records:
        try:
            change_together(mod, who, f"settle-{secrets.token_hex(8)}", records, lines, {"ok": True})
        except (OSError, together.Refused) as err:
            sys.stderr.write(f"  effects not settled: {err}\n")
            return set()
    return set(records)


_gave: dict = {}                  # seat -> when it gave something, lately
GIVES_A_MINUTE = 30


def gives_too_much(who: str) -> bool:
    now = time.monotonic()
    late = [t for t in _gave.get(who, []) if now - t < 60]
    _gave[who] = [*late, now] if len(late) < GIVES_A_MINUTE else late
    return len(late) >= GIVES_A_MINUTE


def moment(ts) -> str | None:
    """A time as text that sorts: UTC, without its zone. None if it is not one."""
    if not isinstance(ts, str):
        return None
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"        # Python 3.9 does not read the Z
    try:
        when = datetime.fromisoformat(ts)
        if when.tzinfo:
            when = when.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None
    return when.replace(tzinfo=None).isoformat(timespec="microseconds")


def new_lines(had: list, forget):
    """The lines the log has gained since `had` ([(file, bytes read)]), which
    is brought up to date on the way. `forget()` is called first when the log is
    another one than it was: a file set aside, put in front or cut short. Then
    all of it is read again. The caller holds the lock of what it keeps."""
    files = event_files()
    if len(files) < len(had) or any(
            str(p) != name or p.stat().st_size < done
            for p, (name, done) in zip(files, had)):
        had.clear()
        forget()
    for i, path in enumerate(files):
        if i == len(had):
            had.append((str(path), 0))
        done = had[i][1]
        if path.stat().st_size == done:
            continue
        with path.open("rb") as fh:
            fh.seek(done)
            for line in fh:
                if not line.endswith(b"\n"):
                    break                    # still being written
                done += len(line)
                yield line
        had[i] = (str(path), done)


_spent: dict = {"files": [], "by": {}, "sold": {}}
_spent_lock = threading.Lock()


def _read_sales() -> None:
    """Bring what the shops sold up to date with the Story. Under _spent_lock."""
    def forget():
        _spent["by"].clear()
        _spent["sold"].clear()
    for line in new_lines(_spent["files"], forget):
        ev = parse_event(line) if b'"purchase"' in line else None
        sale = table.spent_by(ev) if ev else None
        if sale:
            _spent["by"][sale[0]] = _spent["by"].get(sale[0], 0) + sale[1]
        said = ev.get("payload") if ev and ev.get("type") == "purchase" else None
        if isinstance(said, dict) and isinstance(said.get("shopId"), str):
            _spent["sold"].setdefault(said["shopId"], {}).setdefault(str(said.get("stockKey")), []).append(said.get("day"))


def shop_spent(shop_id) -> float:
    """The copper that went over one shop's counter, out of the whole Story.
    Kept until the log grows, so a list of shops reads it once."""
    with _spent_lock:
        _read_sales()
        return _spent["by"].get(shop_id, 0) if isinstance(shop_id, str) else 0


def shop_sold(shop_id: str) -> dict:
    """{key on the shelf: [the day of each sale]} of one shop, out of the whole Story."""
    with _spent_lock:
        _read_sales()
        return {key: list(days) for key, days in _spent["sold"].get(shop_id, {}).items()}


# table.py says what a player is sent of a shop, and the log is read here.
table.shop_spent = shop_spent

_readers = {"files": [], "changed": {}, "count": 0, "notes": []}
_readers_lock = threading.Lock()


def readers_changed(mod) -> tuple[dict, int]:
    """(who reads a line now, for each line where that was changed; how many
    changes there have been). In _readers["notes"] it leaves every line that
    says the DM told somebody something, oldest first. Kept, and topped up with what the log has gained:
    every answer needs it, and only a handful of lines in a log are changes."""
    word, note = mod.READERS_CHANGED.encode(), mod.NOTE_SHOWN.encode()
    with _readers_lock:
        for line in new_lines(_readers["files"], lambda: _readers.update(changed={}, count=0, notes=[])):
            ev = parse_event(line) if word in line or note in line else None
            if ev and ev.get("type") == mod.NOTE_SHOWN:
                _readers["notes"].append(ev)
            if ev and ev.get("type") == mod.READERS_CHANGED and isinstance(ev.get("payload"), dict):
                _readers["changed"][mod.line_key(ev, ev["payload"])] = ev["payload"].get("for")
                _readers["count"] += 1
        return _readers["changed"], _readers["count"]


# A place in the log is a number of bytes, and two of them say that a line was
# written in between and how long it is, to a reader who may not know of it. So
# a cursor is sealed, and never the same twice. The key is this run's: after a
# restart an old cursor opens nothing, and its reader starts over.
_SEAL = secrets.token_bytes(32)


def _keyed(what: bytes, size: int) -> bytes:
    return hmac.new(_SEAL, what, "sha256").digest()[:size]


def suggestions_of(mod, heroes: list) -> tuple[dict, set]:
    """({which: what it says}, those the DM has answered) of the suggestions in
    the name of these heroes."""
    asked, answered = {}, set()
    for path in event_files():
        with path.open("rb") as fh:
            for line in fh:
                ev = parse_event(line) if b'"suggestion' in line else None
                if not ev or ev.get("characterId") not in heroes or not isinstance(ev.get("payload"), dict):
                    continue
                if ev.get("type") == "suggestion":
                    asked.setdefault(mod.line_key(ev, ev), ev["payload"])
                elif ev.get("type") == "suggestion_answered":
                    answered.add(mod.line_key(ev, ev["payload"]))
    return asked, answered


def moves_sent(mod, heroes: set) -> dict:
    """{(hero, line id): what it says} of the moves these heroes sent the DM in talks."""
    sent = {}
    for path in event_files():
        with path.open("rb") as fh:
            for line in fh:
                ev = parse_event(line) if b'"social_move' in line else None
                if ev and ev.get("type") == mod.SOCIAL_MOVE and ev.get("characterId") in heroes \
                        and isinstance(ev.get("payload"), dict):
                    sent.setdefault((ev["characterId"], ev.get("id")), ev["payload"])
    return sent


def checks_sent(mod, heroes: set) -> list:
    """The lines of the checks these heroes were asked for, in the order of the log."""
    sent = []
    for path in event_files():
        with path.open("rb") as fh:
            for line in fh:
                ev = parse_event(line) if b'"check_' in line else None
                # A hero that is not a word is nobody's line: a backup is put back with
                # nobody asking what is in it, and a list cannot be looked up in a set.
                if ev and ev.get("type") in mod.CHECKS and isinstance(ev.get("characterId"), str) \
                        and ev["characterId"] in heroes and isinstance(ev.get("payload"), dict):
                    sent.append(ev)
    return sent


def lines_there(events: list) -> set:
    """Which of these lines (by their place in the list) are in the log already:
    the same id, kind, hero, reader and payload. Asked only when a request is
    seen to be a second sending, so a plain write never reads the log for it."""
    names = {json.dumps(ev["id"]).encode(): i for i, ev in enumerate(events) if isinstance(ev.get("id"), str)}
    there = set()
    if not names:
        return there
    same = ("id", "type", "characterId", "for", "payload")
    for path in event_files():
        with path.open("rb") as fh:
            for line in fh:
                for name in names:
                    if name not in line:
                        continue
                    had = parse_event(line)
                    for i, ev in enumerate(events):
                        if had and all(had.get(k) == ev.get(k) for k in same):
                            there.add(i)
                    break
    return there


def seal_place(viewer: str, file: int, offset: int) -> str:
    once = secrets.token_bytes(16)
    plain = file.to_bytes(4, "big") + offset.to_bytes(8, "big")
    hid = bytes(a ^ b for a, b in zip(plain, _keyed(b"hide" + once, 12)))
    return (once + hid + _keyed(b"sign" + once + hid + viewer.encode(), 16)).hex()


def open_place(viewer: str, cursor: str) -> tuple[int, int] | None:
    """(file, offset), or None when it was not sealed for this reader."""
    try:
        raw = bytes.fromhex(cursor)
    except ValueError:
        return None
    once, hid, sign = raw[:16], raw[16:28], raw[28:]
    if not hmac.compare_digest(sign, _keyed(b"sign" + once + hid + viewer.encode(), 16)):
        return None
    plain = bytes(a ^ b for a, b in zip(hid, _keyed(b"hide" + once, 12)))
    return int.from_bytes(plain[:4], "big"), int.from_bytes(plain[4:], "big")


def events_after(cursor: str, viewer: str, types: tuple = ()) -> tuple[list[dict], str, bool]:
    """(events since `cursor`, the next cursor, whether to forget the rest).

    The log only grows, so a screen that totals all of it can keep what it has
    and ask for the new lines. The cursor names the reader as well: what a DM
    may see and what a player may see are different logs, and a browser that
    changed seats must start over. So must one whose place is past the end,
    because the log it was reading is gone.

    With `types` only a line that has one of them in it is taken apart, as in read_events."""
    names = [json.dumps(t).encode() for t in types]
    files, at, offset = event_files(), 0, 0
    fresh = True
    place = open_place(viewer, cursor)
    if place and place[0] < len(files) and place[1] <= files[place[0]].stat().st_size:
        (at, offset), fresh = place, False
    out = []
    for i in range(at, len(files)):
        with files[i].open("rb") as fh:
            fh.seek(offset if i == at else 0)
            data = fh.read()
        whole = data[:data.rfind(b"\n") + 1]     # never half a line
        out += [ev for ev in map(parse_event, (ln for ln in whole.split(b"\n") if not names or any(n in ln for n in names))) if ev]
        if i == len(files) - 1:
            offset = (offset if i == at else 0) + len(whole)
    return out, seal_place(viewer, max(0, len(files) - 1), offset), fresh


def safe_name(raw: str) -> bool:
    """Filenames may contain spaces and parentheses; they may not traverse."""
    if not raw or ".." in raw or "/" in raw or "\\" in raw:
        return False
    # fullmatch, not match: `$` in a pattern matches BEFORE a trailing
    # newline, so "book.pdf\n" used to pass and name a file with a newline
    # in it. Same for safe_id below.
    return bool(NAME_RE.fullmatch(raw))


# Files whose bare text was refused too, so that asking again costs nothing.
_no_text: dict[str, str] = {}


def extract_pdf_text(path) -> tuple[str, str | None]:
    """Pull text out of a PDF.

    This is the lowest-fidelity ingest path by a wide margin: GM Binder and
    Homebrewery exports are multi-column with decorative frames, and pypdf
    recovers glyphs in layout order, which interleaves columns. We return what
    we get and flag it rather than pretending it is clean.
    """
    tools_on_path()
    import pdf_guard                                           # noqa: PLC0415
    import shelf as shelf_mod                                  # noqa: PLC0415
    from extras import READ_PDF, require                       # noqa: PLC0415
    try:
        require(READ_PDF[:1], "Reading PDFs")
        digest = file_hash(path)
        with shelf_mod.one_at_a_time(digest):
            entry = read_manifest().get("processed", {}).get(digest) or {}
            say = entry.get("say") if entry.get("why") in ("heavy", "stopped") else _no_text.get(digest)
            if say:
                return "", say
            return pdf_guard.run("text", {"path": str(path)}, digest, path.name), None
    except ImportError as exc:
        return "", str(exc)
    except pdf_guard.Heavy as exc:
        _no_text[digest] = shelf_mod.why_unread(exc)[0]
        return "", _no_text[digest]
    except pdf_guard.Stopped as exc:
        return "", shelf_mod.why_unread(exc)[0]
    except Exception as exc:                      # noqa: BLE001 - report, don't crash
        return "", f"{getattr(exc, 'kind', type(exc).__name__)}: {exc}"

mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("audio/mpeg", ".mp3")


_last_stamp = ""


def write_stamp() -> str:
    """When a record was saved, fine enough to put two saves in order.

    A browser drops a record older than the one it holds, so a clock that is
    set back must not make a new save look old. Called under _write_lock.
    """
    global _last_stamp
    now = datetime.now(timezone.utc)
    if _last_stamp and now <= (was := datetime.fromisoformat(_last_stamp)):
        if was - now > timedelta(seconds=1):       # the clock was set back: the next start has to know
            try:
                write_whole(DATA / STAMPED, (was + timedelta(microseconds=1)).isoformat())
            except OSError:
                pass                               # the files may still say so
        now = was + timedelta(microseconds=1)
    _last_stamp = now.isoformat(timespec="microseconds")
    return _last_stamp


STAMPED = ".last-stamp"

# The lines that may have waited on a phone: WAITS in app/core/outbox.js, and a test holds the two together.
WAITED = frozenset(("journal", "npc_met", "npc_relationship", "dialogue_beat", "choice_made", "promise_made", "promise_kept", "promise_broken",
                    "secret_learned", "secret_used", "quest_step", "quest_complete", "location_visited", "suggestion"))


def line_at(ev: dict) -> tuple | None:
    """What a line is known by, or None for one that says it in no usable way."""
    at = (ev.get("id"), ev.get("ts"))
    return at if all(isinstance(x, str) for x in at) else None


def seconds_at(ts) -> float | None:
    try:
        when = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return (when if when.tzinfo else when.replace(tzinfo=timezone.utc)).timestamp()
    except (AttributeError, ValueError, OverflowError):
        return None


def after_the_clock() -> None:
    """At start: stamps go on after the newest one on the disk.

    The clock can have been set back while nothing ran. Then every save looked
    older than what the phones held, and they dropped it. A file says by its own
    date that it is from later than now, so only those are read. What was saved
    since has the date of now and a later stamp, and write_stamp wrote that down.
    """
    global _last_stamp
    now = time.time()
    newest = datetime.now(timezone.utc)
    try:
        at = datetime.fromisoformat((DATA / STAMPED).read_text(encoding="utf-8").strip())
        if at - newest < timedelta(days=400):
            newest = max(newest, at)
    except (OSError, ValueError, TypeError):
        pass
    for kind in KINDS:
        for path in (DATA / kind).glob("*.json"):
            try:
                if path.stat().st_mtime <= now:
                    continue
                at = datetime.fromisoformat(str(read_record(path).get("updatedAt")).replace("Z", "+00:00"))
                # A clock that was years ahead would put every save there for good.
                if at.tzinfo and at - newest < timedelta(days=400):
                    newest = max(newest, at.astimezone(timezone.utc))
            except (Damaged, OSError, ValueError, AttributeError):
                continue
    _last_stamp = max(_last_stamp, newest.isoformat(timespec="microseconds"))


def kind_dir(kind: str) -> Path:
    d = DATA / kind
    d.mkdir(parents=True, exist_ok=True)
    return d


def _clamp(raw, low: float, high: float, default: float) -> float:
    """A number from a request body, forced into a range it cannot escape.

    Used on every knob that decides how much a connector call costs. The old
    code did `int(payload.get("maxTokens") or 400)` with no ceiling, which
    means a request could ask for any completion length it liked and bill the
    key owner for it. Junk falls back to the default rather than raising: the
    caller asked for something reasonable and got it.
    """
    try:
        val = float(raw)
    except (TypeError, ValueError, OverflowError):
        return default
    if val != val:                                         # NaN
        return default
    return max(low, min(high, val))


# --------------------------------------------------------------------------
# daily copies
# --------------------------------------------------------------------------
#
# data/copies/<day>/<kind>/<id>.json is that record as it was last seen on that
# day, and <id>~<time>.json what a restore, or the move of lore to pages,
# replaced. Nothing lists this folder but the two routes under /api/copies, so a
# copy is never a hero and never part of a backup. A copy is a kindness: it
# costs a save next to nothing, and one that fails is not a failed save.
#
# Seats are left out, as they are from a backup. The Story is only ever added to,
# so it is kept whole: story.jsonl.gz beside the kinds, of the last STORY_DAYS
# days it was written on.
COPY_KINDS = KINDS - {"profiles"}
COPY_DAYS = 14
COPY_BYTES = 200 * 1024 * 1024
COPY_EVERY = 600                  # seconds between copies of a record in play
DAY_RE = re.compile(r"\d{4}-\d\d-\d\d")
_copied = 0                       # bytes copied since the last tidying
_tidying = threading.Lock()
_story_lock = threading.Lock()
_story_day = ""                   # the day keep_story() last ran on


def day_of(when: float) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(when))


def damaged_dir() -> Path:
    return DATA / "copies" / "damaged"


def keep_copy(kind: str, rid: str, text: str, when: float, every: float = 0) -> None:
    """Keep `text` as the copy for the day of `when`. Called under _write_lock."""
    global _copied                                             # noqa: PLW0603
    if kind not in COPY_KINDS:
        return
    path = DATA / "copies" / day_of(when) / kind / f"{rid}.json"
    try:
        new_day = not path.parent.parent.exists()
        if every and path.exists() and abs(when - path.stat().st_mtime) < every:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        # Not flushed: it is a second copy already, and flushing costs a save.
        write_whole(path, text, sync=False)
        os.utime(path, (when, when))
    except OSError:
        return
    _copied += len(text)
    if new_day or _copied > COPY_BYTES // 10:
        _copied = 0
        threading.Thread(target=tidy_copies, args=(DATA,), daemon=True).start()


def keep_yesterday(kind: str, rid: str, path: Path) -> None:
    """Before the first change of a day: how the record ended the day before."""
    try:
        when = path.stat().st_mtime
        if day_of(when) != day_of(time.time()):
            keep_copy(kind, rid, patiently(path.read_text, "utf-8"), when)
    except (OSError, ValueError):
        pass


def copy_files(data: Path) -> list[tuple[str, str, str, Path]]:
    """Every copy as (day, kind, id, path), newest day first."""
    out = []
    root = data / "copies"
    for day in sorted(root.iterdir(), reverse=True) if root.exists() else []:
        if DAY_RE.fullmatch(day.name):
            out += [(day.name, p.parent.name, p.stem.split("~")[0], p)
                    for p in sorted(day.glob("*/*.json"))]
    return out


def tidy_copies(data: Path) -> None:
    """Drop copies past COPY_DAYS, then the oldest until they fit COPY_BYTES.

    The newest copy of a record that still exists stays whatever its age: a
    hero nobody has opened for a month is the one nobody would miss in time.
    """
    if not _tidying.acquire(blocking=False):
        return
    try:
        oldest, seen, rest, total = day_of(time.time() - COPY_DAYS * 86400), set(), [], 0
        for day, kind, rid, path in copy_files(data):
            newest = (kind, rid) not in seen and (data / kind / f"{rid}.json").exists()
            seen.add((kind, rid))
            try:
                if day < oldest and not newest:
                    path.unlink()
                    continue
                size = path.stat().st_size
            except OSError:
                continue
            total += size
            rest.append((newest, day, str(path), size))
        for _, _, path, size in sorted(rest):
            if total <= COPY_BYTES:
                break
            try:
                os.unlink(path)
                total -= size
            except OSError:
                pass
        # Only days that are over: a save may be about to use a newer folder.
        for folder in sorted((data / "copies").glob("*/*"), reverse=True):
            if DAY_RE.fullmatch(folder.parent.name) and folder.parent.name < oldest:
                for d in (folder, folder.parent):
                    try:
                        d.rmdir()             # refuses unless it is empty
                    except OSError:
                        pass
    finally:
        _tidying.release()


STORY_DAYS = 7


def story_copies() -> list[tuple[str, Path]]:
    """(day, file), newest first."""
    return [(p.parent.name, p) for p in sorted((DATA / "copies").glob("*/story.jsonl.gz"), reverse=True) if DAY_RE.fullmatch(p.parent.name)]


def story_lines(path: Path) -> bytes:
    try:
        with gzip.open(path, "rb") as fh:
            return fh.read()
    except (EOFError, gzip.BadGzipFile, zlib.error) as why:
        raise Damaged(f"{path.name} is damaged") from why


def keep_story() -> None:
    """The whole Story as today's copy. At start, when the table closes, and
    with the first line of a day. A copy of today with more in it stays: then
    lines went away since, and that copy is the one that has them."""
    global _story_day                                          # noqa: PLW0603
    _story_day = day_of(time.time())
    try:
        with _write_lock:
            body = b"".join(raw if raw.endswith(b"\n") else raw + b"\n"
                            for raw in (patiently(p.read_bytes) for p in event_files()) if raw)
        path = DATA / "copies" / day_of(time.time()) / "story.jsonl.gz"
        with _story_lock:
            if not body or (path.exists() and _size_of(path) >= len(body)):
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            part = path.with_name(f".story.{os.getpid()}.part")
            try:
                part.write_bytes(gzip.compress(body, 6))
                patiently(os.replace, part, path)
            finally:
                part.unlink(missing_ok=True)
            for _, old in story_copies()[STORY_DAYS:]:
                patiently(old.unlink)
    except OSError:
        pass                                   # a copy is a kindness


def _size_of(path: Path) -> int:
    try:
        return len(story_lines(path))
    except Damaged:
        return 0


def story_of(day: str) -> list[dict]:
    path = dict(story_copies()).get(day)
    if path is None:
        raise FileNotFoundError(day)
    out = []
    for line in story_lines(path).splitlines():
        try:
            ev = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(ev, dict):
            out.append(ev)
    return out


def copy_all() -> None:
    """At start: a copy of everything that has changed since its last one."""
    keep_story()
    for kind in sorted(COPY_KINDS):
        for path in sorted((DATA / kind).glob("*.json")):
            try:
                with _write_lock:
                    when = path.stat().st_mtime
                    have = DATA / "copies" / day_of(when) / kind / path.name
                    if have.exists() and have.stat().st_mtime >= when:
                        continue
                    read_record(path)
                    keep_copy(kind, path.stem, patiently(path.read_text, "utf-8"), when)
            except (Damaged, OSError):
                continue
    tidy_copies(DATA)


def _live_talk(kind: str, record) -> bool:
    """Is this a talk that the phones at the open table have, or had?"""
    return kind == "scenes" and table.live_here(record)


def _plain_name(rec: dict | None, kind: str) -> str | None:
    name = rec.get("name") if rec else None
    if rec and name is None and kind == "scenes":
        name = rec.get("title")
    if rec and name is None and isinstance(rec.get("thing"), dict):
        name = rec["thing"].get("name")         # in the drawer it is the thing that has one
    return name if isinstance(name, str) and name else None


def copies_kept() -> list[dict]:
    """What could be put back: each record that is damaged, gone or different
    from one of its copies, with the days it differs on, newest first."""
    kept: dict[tuple, list] = {}
    for day, kind, rid, path in copy_files(DATA):
        if kind in COPY_KINDS and safe_id(rid):
            kept.setdefault((kind, rid), []).append((day, path))
    for kind in COPY_KINDS:
        for path in (DATA / kind).glob("*.json"):
            kept.setdefault((kind, path.stem), [])

    def content(rec: dict) -> dict:
        return {k: v for k, v in rec.items() if k not in ("updatedAt", "active")}

    out = []
    for (kind, rid), copies in sorted(kept.items()):
        path = DATA / kind / f"{rid}.json"
        now, state = None, "saved"
        try:
            now = read_record(path)
        except FileNotFoundError:
            state = "gone"
        except (Damaged, OSError):
            state = "damaged"
        days, last, name = [], now, _plain_name(now, kind)
        for day, copy in copies:
            try:
                rec = read_record(copy)
            except (Damaged, OSError):
                continue
            name = name or _plain_name(rec, kind)
            if all(r is None or content(rec) != content(r) for r in (now, last)):
                clock = copy.stem.partition("~")[2]
                days.append({"day": day, "at": rec.get("updatedAt"),
                             **({"time": clock} if clock else {})})
            last = rec
        if days or state == "damaged":
            out.append({"kind": kind, "id": rid, "name": name or rid, "now": state,
                        "updatedAt": now.get("updatedAt") if now else None, "days": days})
    return out


def keep_replaced(kind: str, rid: str, path: Path) -> None:
    """Keep what is about to be replaced, under a name no later save writes
    over. Raises when it cannot. Called under _write_lock."""
    at = time.time()
    while (kept := DATA / "copies" / day_of(at) / kind
           / f"{rid}~{time.strftime('%H%M%S', time.localtime(at))}.json").exists():
        at += 1                                # two in one second
    kept.parent.mkdir(parents=True, exist_ok=True)
    write_whole(kept, patiently(path.read_text, "utf-8"))


def restore_copy(kind: str, rid: str, day: str, clock: str = "") -> tuple[dict, dict | None]:
    """Put one day's copy back. What it replaces is kept first, under a name of
    its own that no later save writes over, or, when it is damaged, to one side.
    If it cannot be kept, nothing is replaced. Gives (the record as it is now,
    what it was before or None)."""
    path = kind_dir(kind) / f"{rid}.json"
    with _write_lock:
        together.mend(DATA)
        name = f"{rid}~{clock}" if clock else rid
        rec = read_record(DATA / "copies" / day / kind / f"{name}.json")
        now = None
        try:
            now = read_record(path)
        except FileNotFoundError:
            pass
        except Damaged:
            set_aside(path, damaged_dir())
        why = ending.shut(DATA, kind, rid, now, rec)
        if why and (now is not None or kind != "campaigns"):
            raise together.Refused(why, 403)
        if now is not None:
            keep_replaced(kind, rid, path)
            if kind == "campaigns":
                ending.keep_ours(now, rec)     # an old copy does not put it away again
        if kind == "campaigns":
            # One campaign is being played at a time: the one being played now.
            rec["active"] = bool(now.get("active")) if now else bool(rec.get("active")) \
                and not any(_active(p) for p in kind_dir(kind).glob("*.json"))
        rec["id"] = rid
        rec["updatedAt"] = write_stamp()
        write_whole(path, json.dumps(rec, ensure_ascii=False, indent=1))
    return rec, now


def _active(path: Path) -> bool:
    try:
        return bool(read_record(path).get("active"))
    except (Damaged, OSError):
        return False


def lore_count(campaign) -> int:
    lore = campaign.get("lore") if campaign else None
    return len(lore) if isinstance(lore, list) else 0


def page_now(rid) -> dict | None:
    """The page of that id, or None when there is none or nobody can read it."""
    try:
        return read_page(kind_dir("pages") / f"{safe_id(rid)}.json")
    except (OSError, Damaged):
        return None


def safe_id(raw: str) -> str | None:
    """Reject anything that could escape the data directory."""
    if not isinstance(raw, str) or not ID_RE.fullmatch(raw):
        return None
    if ".." in raw or "/" in raw or "\\" in raw:
        return None
    return raw


# When a browser last made a real request. The idle watchdog reads it so
# the server can stop with the app rather than outliving it.
LAST_SEEN = time.time()


def touch() -> None:
    """Somebody is still here."""
    global LAST_SEEN                                           # noqa: PLW0603
    LAST_SEEN = time.time()


# What a player may send where the DM pasted links. Comparing two texts word by
# word takes the cube of their length, so a save has so many words of it, then as
# many lines. And whoever asks for a hero waits while its links are read.
COMPARED = 2000                   # words or lines, in all the texts of one save
LONG_LINKED = 200_000             # letters, in all the texts with links of one hero
TRIED = 2_000_000                 # letters, over again for each text that a link may be in
THINGS = 100_000                  # lists, fields and texts looked through for them
# A hero is some 20 KB, and holds no picture. Writing 30 MB of one takes two
# seconds in which nobody else can save.
PLAYERS_MOST = 1_000_000
# Lists and fields inside one another in what a browser sends. What reads a
# record or a line calls itself for each, and Python stops at 1000 of those.
MOST_DEEP = 100


def too_deep(value) -> bool:
    row = [value]
    for _ in range(MOST_DEEP):
        row = [x for v in row for x in (v.values() if isinstance(v, dict) else v) if isinstance(x, (dict, list))]
        if not row:
            return False
    return True


class TooLong(ValueError):
    """More text where links are than a save gets time for."""


def _texts(record, places: dict):
    """(place, kind of place, what holds it, its key there, text) for each text
    in a record. A place is the way down to it, by id where a list holds things
    with ids, and its kind is that without saying which one of the list.
    `places` numbers them, so that a deep one is no longer than another."""
    todo = deque([(record, None, None, 0, 0)])
    count = 0
    while todo:
        v, holder, key, place, kind = todo.popleft()
        if isinstance(v, str):
            yield place, kind, holder, key, v
        elif isinstance(v, (dict, list)):
            row, count = isinstance(v, list), count + len(v)
            if count > THINGS:
                raise TooLong
            for k, x in enumerate(v) if row else v.items():
                step = ("id", x["id"]) if row and isinstance(x, dict) and isinstance(x.get("id"), str) else k
                todo.append((x, v, k, places.setdefault((place, step), len(places) + 1),
                             places.setdefault((kind, "*" if row else k, row), len(places) + 1)))


def linked_letters(record) -> float:
    try:
        return sum(len(t[4]) for t in _texts(record, {}) if "](" in t[4])
    except TooLong:
        return float("inf")


def links_put_back(now: dict, stored: dict, seen: dict, links_of) -> dict:
    """`now` as a player saves it, with the links that are in `stored` again.

    They were sent `seen`, which has a name or "..." where the DM pasted a link,
    and they save that back. `links_of` finds the links in a text. A text they did not touch is what is stored, also
    when it moved in its list. In one they wrote in, a link stays while the word
    that stands for it does: at its place among the words they left alone, and
    otherwise at the next such word they wrote. It goes when they take that
    out of that text.

    Both are bounded. Past COMPARED only the ends of a text that are the same
    are compared, and a link between them goes to the next such word: it may
    stand at another "..." than it did, but it is there. Past LONG_LINKED,
    TRIED or THINGS it is TooLong: the save is refused, and what is stored stays as it is.
    """
    places: dict = {}
    gone = []                         # (place, its kind, as it was sent, as it is, its links, their words)
    for (p, kind, _, _, text), was in zip(_texts(seen, places), _texts(stored, {})):
        if text != was[4]:
            links, moved = [], 0      # (where in `text`, the word there, the link)
            for start, end, word in links_of(was[4]):
                links.append((start - moved, word, was[4][start:end]))
                moved += end - start - len(word)
            gone.append((p, kind, text, was[4], links, {word for _, word, _ in links}))
    if not gone:
        return now
    texts = list(_texts(now, places))
    left = {"words": COMPARED, "letters": LONG_LINKED, "tried": TRIED}

    def same(old, text):
        return old[3]

    def alike(old, text):
        a, b = _same_ends(old[2], text)
        return anyhow(old, text) if 2 * (a + b) >= min(len(old[2]), len(text)) else None

    def anyhow(old, text):
        words = old[5]
        there = any(word in text for word in words)
        left["tried"] -= len(words) * len(text) + (len(old[2]) if there else 0)
        if left["tried"] < 0:
            raise TooLong
        if not there:
            return None
        return _relinked(text, old[2], old[4], left)

    for by, how in (((0, 4), same), ((1, 4), same), ((0,), alike), ((1,), alike), ((0,), anyhow), ((1,), anyhow)):
        there: dict = {}
        for old in gone:
            there.setdefault(tuple(old[2 if i == 4 else i] for i in by), deque()).append(old)
        rest = []
        for t in texts:
            olds = there.get(tuple(t[i] for i in by))
            done = how(olds[0], t[4]) if olds else None
            if done is None:
                rest.append(t)
            else:
                olds.popleft()
                t[2][t[3]] = done
        gone = [old for olds in there.values() for old in olds]
        texts = rest
    return now


def _same_ends(a: str, b: str) -> tuple[int, int]:
    """How many letters two texts begin with alike, and then end with."""
    def alike(most, same):
        n = 0
        while n < most:                            # halves, so that each is compared once
            to = (n + most + 1) // 2
            if same(n, to):
                n = to
            else:
                most = to - 1
        return n
    n = alike(min(len(a), len(b)), lambda i, j: a[i:j] == b[i:j])
    return n, alike(min(len(a), len(b)) - n,
                    lambda i, j: a[len(a) - j:len(a) - i] == b[len(b) - j:len(b) - i])


def _relinked(now: str, seen: str, links: list, left: dict) -> str | None:
    """One text with its links again, or None when it has room for none."""
    left["letters"] -= len(now)
    if left["letters"] < 0:
        raise TooLong
    a, b = _same_ends(seen, now)
    ends = len(seen) - b, len(now) - b
    same = [(0, 0, a)]                             # (in `seen`, in `now`, how long)
    between = seen[a:ends[0]], now[a:ends[1]]
    if between[1] and len(between[0]) <= LONG_LINKED and any(
            at + len(word) > a and at < ends[0] for at, word, _ in links):
        for piece in (r"\.{3}|\w+|\W", r"[^\n]*\n|[^\n]+"):
            words = [re.findall(piece, t) for t in between]
            most = max(map(len, words))
            if most <= left["words"]:
                left["words"] -= most
                starts = [list(itertools.accumulate(map(len, w), initial=a)) for w in words]
                same += [(starts[0][i], starts[1][j], starts[0][i + n] - starts[0][i]) for i, j, n in
                         difflib.SequenceMatcher(None, *words).get_matching_blocks() if n]
                break
    same.append((*ends, b))
    taken = bytearray(len(now))
    for _, j, n in same:
        taken[j:j + n] = b"\1" * n
    put, moved_out = [], []
    firsts = [i for i, _, _ in same]
    for at, word, link in links:
        i, j, n = same[max(0, bisect.bisect_right(firsts, at) - 1)]
        if i <= at and at + len(word) <= i + n:
            put.append((j + at - i, word, link))
        else:
            moved_out.append((word, link))
    looked: dict = {}
    for word, link in moved_out:
        at = looked.get(word, 0)
        while (at := now.find(word, at)) >= 0:
            end = at + len(word)
            if taken[at]:
                at = taken.find(0, at)
                if at < 0:
                    break
            elif any(taken[at:end]) or (word[0].isalnum() and now[at - 1:at].isalnum()) \
                    or (word[-1].isalnum() and now[end:end + 1].isalnum()):
                at += 1
            else:
                taken[at:end] = b"\1" * len(word)
                put.append((at, word, link))
                at = end
                break
        looked[word] = at if at >= 0 else len(now)
    if not put:
        left["letters"] += len(now)                # it may be tried for another
        return None
    out, at = [], 0
    for start, word, link in sorted(put):
        out += [now[at:start], link]
        at = start + len(word)
    return "".join(out) + now[at:]


class Counted:
    """What a browser sends, and how much of this request's body is still unread."""

    def __init__(self, raw):
        self._raw, self.left = raw, 0

    def read(self, n: int = -1) -> bytes:
        piece = self._raw.read(n)
        self.left = max(0, self.left - len(piece))
        return piece

    def __getattr__(self, name):
        return getattr(self._raw, name)


# ---- the version in the address ------------------------------------------
#
# A phone asked about each of some 220 files at every start, only to hear that it
# had it already: 3.6 seconds on a slow line. So the page is sent with a mark of
# the app's files in front of every address, and what is asked for under it is kept
# for good. Any change to any file makes another mark, and so other addresses: what
# was true of no-cache, that nobody runs yesterday's code, still is.
#
# Nothing in the app knows of it. The files name each other by where they stand, so
# a file under the mark asks for the next one there; the import map is for a name that
# starts at the root. Without this server (a plain web host) the page is as it lies on the disk.
MARKED = re.compile(r"/~([0-9a-f]{12})/")
_mark = ""


def app_mark(look: bool = False) -> str:
    """The mark of the app's files as they are, or as they were at the last look."""
    global _mark
    if look or not _mark:
        seen = hashlib.sha256()
        for folder, dirs, files in os.walk(APP):
            dirs.sort()
            for name in sorted(files):
                try:
                    st = os.stat(os.path.join(folder, name))
                except OSError:
                    continue
                seen.update(f"{folder}/{name} {st.st_mtime_ns} {st.st_size}\n".encode("utf-8", "surrogateescape"))
        _mark = seen.hexdigest()[:12]
    return _mark


def marked_page(text: str, mark: str) -> str:
    """index.html with every file it asks for at once under the mark."""
    at = f"/~{mark}/"
    text = re.sub(r'(<(?:link rel="(?:stylesheet|modulepreload|preload)"[^>]*? href|script type="module" src)=")\./', rf"\1{at}", text)
    text = text.replace("l.href='./'+f", f"l.href='{at}'+f")
    names = json.dumps({"imports": {"/": at, at: at}})
    return text.replace('<meta charset="utf-8">', f'<meta charset="utf-8">\n<script type="importmap">{names}</script>', 1)


class Handler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    _keeps, _etag = False, None
    # An answer goes out as its head and then its body. Left to itself the system
    # holds the second back until the first is acknowledged, and the other side
    # waits 40 ms before it does that: every small answer took 44 ms, not 3.
    disable_nagle_algorithm = True

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(APP), **kw)

    # ---- plumbing ------------------------------------------------------
    def setup(self) -> None:
        super().setup()
        self.rfile = Counted(self.rfile)

    UNKNOWN = 1 << 62                 # nobody can say where the body ends

    def _body_size(self) -> int:
        said = {v.strip() for v in self.headers.get_all("Content-Length") or []}
        if self.headers.get("Transfer-Encoding") or len(said) > 1:
            return self.UNKNOWN
        size = next(iter(said), "0")
        return int(size) if re.fullmatch(r"[0-9]{1,18}", size) else self.UNKNOWN

    def handle_one_request(self) -> None:
        """One request, and all of it. A route that refuses may leave the body
        unread, and on a line that stays open the rest was read as the next
        request: what somebody wrote inside a refused one was then done."""
        self.rfile.left = 0
        super().handle_one_request()
        left = self.rfile.left
        if not left:
            return
        if left <= 1024 * 1024 and not self.close_connection:
            self.connection.settimeout(5)
            try:
                self.rfile.read(left)
            except OSError:
                pass
            self.connection.settimeout(None)
        if self.rfile.left:
            self._hang_up(10.0)

    def parse_request(self) -> bool:
        # A stamp per REAL request, and only a real one. Stamping on
        # every accepted socket instead meant a bare TCP connect - a
        # port probe, an editor polling the port, the launcher's own
        # readiness check - kept the server alive forever. Measured:
        # the idle exit never fired because the test harness was
        # connecting once a second to ask whether it had exited.
        ok = super().parse_request()
        if ok:
            touch()
            self.rfile.left = self._body_size()
        # Cleared per REAL request, not per connection. Keep-alive carries many
        # requests down one socket, and a validator left over from the last one
        # would be attached to the next file served - which is how a browser
        # ends up holding monsters.json under design.css's ETag.
        self._etag = None
        self._keeps = False                    # see app_mark
        self._as = None                        # see _look_as
        if ok and self._passed_on():
            self.close_connection = True
            self._drop_body()
            self._send_json({"error": self.THROUGH}, 403)
            return False
        if ok and self.command not in ("GET", "HEAD", "OPTIONS") and "as" in parse_qs(
                urlparse(self.path).query, keep_blank_values=True):
            self.close_connection = True
            self._drop_body()
            self._send_json({"error": "nothing is changed while you look as somebody else"}, 403)
            return False
        if ok and self._from_elsewhere():
            self.close_connection = True
            self._drop_body()
            self._send_json({"error": "that request came from another website"}, 403)
            return False
        return ok

    def _drop_body(self, most: int = 1024 * 1024) -> None:
        """Read what came with a request that is refused before its route. With
        something unread, closing the line can take the answer with it: Windows
        then tells the page of a lost connection, and not of the refusal."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if 0 < n <= most:
                self.connection.settimeout(2)      # it is closed after this
                self.rfile.read(n)
        except (ValueError, OSError):
            pass

    THROUGH = ("Toon Anvil does not play over the internet: this came through a tunnel or a proxy. "
               "Use the address on your own wifi, or this computer.")

    def _passed_on(self) -> bool:
        """Did a tunnel or a proxy bring this?

        One that runs on this computer calls from 127.0.0.1, and would be taken
        for the DM. Most say so in a header. What a header claims is never
        believed, only that it is there. One that says nothing still brings the
        address that was typed: a caller from here who asked for an address on
        the internet did not come from here. A tunnel that says nothing and
        writes "localhost" as the address cannot be told from the DM.
        """
        if any(h.lower() in self.PASSING or h.lower().startswith(self.PASSING_STARTS)
               for h in self.headers):
            return True
        try:
            asked = ipaddress.ip_address(split_host((self.headers.get("Host") or "").strip().lower())[0])
            mine = ipaddress.ip_address(self.connection.getsockname()[0].partition("%")[0])
        except (ValueError, OSError):
            return False                       # a name: see _from_elsewhere
        return asked.is_global and asked != mine and self._is_local()

    def _from_elsewhere(self) -> bool:
        """Was this sent by a web page that is not this app?

        Any site open on the DM's machine can send requests to this one, and
        they arrive from 127.0.0.1 like the DM's own. Being local is what
        opens a table, stops the server and reads the lore, so a page from
        somewhere else must not count as local. Two things give it away: the
        Origin it cannot leave out, and - when a site points its own name at
        this machine - the Host.
        """
        host = (self.headers.get("Host") or "").strip().lower()
        if host and not own_name(host):
            return True
        origin = (self.headers.get("Origin") or "").strip().lower()
        if not origin:
            return False
        there = origin.partition("://")[2]
        return there != host and not (is_loopback(there) and is_loopback(host)
                                      and port_of(there) == port_of(host))

    def log_message(self, fmt: str, *args) -> None:
        if getattr(self, "_quiet", False):
            return
        sys.stderr.write(f"  {self.address_string()} - {fmt % args}\n")

    def _send_json(self, payload, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if len(body) >= self._GZIP_FLOOR:
            self.send_header("Vary", "Accept-Encoding")
            if "gzip" in (self.headers.get("Accept-Encoding") or "").lower():
                # The quickest setting: JSON is mostly repeated keys, and the
                # laptop answers a whole table at once.
                body = gzip.compress(body, 1)
                self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _refuse(self, payload, status: int, most: float = 30.0) -> None:
        """Answer while the request is still coming in. What comes after is
        thrown away for a while, never kept: closing the line on it would take
        the answer with it, and the page could only say that the line broke."""
        self.close_connection = True
        try:
            self._send_json(payload, status)
        except OSError:
            return                         # they went away
        self._hang_up(most)

    def _hang_up(self, most: float) -> None:
        """The answer is out. Hear the rest of what they send, and end the line."""
        self.close_connection = True
        self.rfile.left = 0
        try:
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(3)
            end = time.monotonic() + most
            while time.monotonic() < end and self.connection.recv(1 << 18):
                pass
        except OSError:
            pass                           # they went away

    # ---- table identity -------------------------------------------------
    #
    # With NO TABLE OPEN none of this runs: single-player must not grow a
    # login. The moment a DM opens a table, every mutating route is checked
    # here - a player's browser can ask for anything, so hiding a button in
    # the UI proves nothing.
    def _table(self):
        try:
            tools_on_path()
            import table as table_mod                      # noqa: PLC0415
            return table_mod
        except Exception:                                  # noqa: BLE001
            return None

    def _is_local(self) -> bool:
        """Is this request from the machine running the server?

        Opening a table is a DM action taken at their own keyboard. Allowing it
        over the network would let a player rotate the code and shut the DM
        out of their own game.
        """
        if getattr(self, "_as", None):
            return False                       # a seat is a phone's
        host = (self.client_address[0] if self.client_address else "")
        if host in ("127.0.0.1", "::1", "localhost"):
            return True
        # The DM who opened the address meant for the phones: a caller whose
        # address is the one it reached us on is this same machine.
        try:
            return bool(host) and host == self.connection.getsockname()[0]
        except (AttributeError, OSError):
            return False

    KEYS_HERE = "Keys are added on the computer that runs Toon Anvil."

    def _at_this_computer(self) -> bool:
        """The app's page on the computer it runs on: see _no_keys for what else calls from there."""
        if not self._is_local() or any(self.headers.get(h) for h in self.PASSED_ON):
            return False
        host = (self.headers.get("Host") or "").strip().lower()
        try:
            mine = self.connection.getsockname()[0]
        except OSError:
            mine = None
        return bool(host) and (is_loopback(host) or split_host(host)[0] == mine)

    def _no_keys(self, writing: bool = True) -> str | None:
        """Why this caller may not save a key, or None when it may.

        Stricter than _is_local and _from_elsewhere, because a key is money:
        - a tunnel or a proxy on this computer calls from 127.0.0.1 too, and
          it says so in a header;
        - own_name lets any bare or .local name through, and somebody on the
          wifi can give such a name to 127.0.0.1. Only the loopback names and
          the very address the call came in on will do;
        - a browser always says where a POST comes from, so no Origin, another
          port or a browser extension's is a no;
        - at an open table it takes the DM's token: a player may be using a
          browser on this computer.
        """
        if not self._at_this_computer():
            return self.KEYS_HERE
        host = (self.headers.get("Host") or "").strip().lower()
        origin = (self.headers.get("Origin") or "").strip().lower()
        if (writing or origin) and origin != f"http://{host}":
            return "Keys are added in the app's own page."
        mod = self._table()
        if mod is None:
            return "The table's file could not be read."
        if mod.read().get("open"):
            who = mod.whoami(self._token())
            if not who or who.get("role") != "dm":
                return "While a table is open, only the DM adds keys."
        return None

    PASSED_ON = ("Forwarded", "Via", "X-Forwarded-For", "X-Forwarded-Host", "X-Real-Ip",
                 "Cf-Connecting-Ip", "X-Client-Ip", "True-Client-Ip", "X-Original-Host",
                 "X-Cluster-Client-Ip", "Fastly-Client-Ip")
    PASSING = {h.lower() for h in PASSED_ON}
    PASSING_STARTS = ("x-forwarded", "x-original-", "x-envoy-", "x-azure-", "cf-", "tailscale-", "ngrok-")

    def _client(self) -> str | None:
        """Which browser tab sent this. Absent for curl, which is fine."""
        return (self.headers.get("X-Toon-Client") or "").strip()[:40] or None

    # A browser that has not joined, while a table IS open. whoami() answers
    # None for two very different situations - "no table, nobody to hide
    # from" (solo play) and "a table is open and you are not seated" - and
    # the redactors, which see only a profile, cannot tell them apart. They
    # read None as the first, so an unjoined device on the wifi was handed
    # monster hit points, faction agendas, lore, prepared encounters and
    # secret clocks: everything the DM had decided not to show. The seat is
    # what earns the player view; no seat earns strictly less, never more.
    UNSEATED = {"id": None, "role": "unseated", "characterIds": []}
    # The seat the DM looks at the game as, for this one request: _look_as.
    _as = None

    def _look_as(self, who: str):
        """`?as=<hero or seat>` on a GET: the answer that seat would be given.

        The DM's, or this computer's with no table open: they may read all of
        it already. Everything after this asks _viewer or _dm_or_solo who is
        there, and those answer with the seat, so there is one set of rules.
        One thing is left out that the seat itself is given: a line its writer
        marked "only me" is on no screen of the DM's, and nothing here says so.
        """
        mod, me = self._table(), self._viewer()
        if mod is None or (me is not None and me.get("role") != "dm"):
            return {"error": "only the DM can look as somebody else"}, 403
        self._as = mod.seat_of(who)
        return None if self._as else ({"error": "nobody here is called that"}, 404)

    def _viewer(self):
        """The profile the redactors should judge this reader by."""
        if self._as:
            return self._as
        mod = self._table()
        if mod is None:
            return None if self._is_local() else dict(self.UNSEATED)
        who = mod.whoami(self._token())
        if who is not None:
            return who
        # Open table + no valid token: least privilege, not most. The same for
        # another device while no table is open.
        data = mod.read()
        return dict(self.UNSEATED) if data.get("open") or self._waits(data) else None

    def _reads(self, rec, me):
        """A record nothing else is hidden in, as this reader may have it: a
        link pasted into a hero or a shop is read as in any other text, and
        a hero does not say which foe they have not met laid something on them.
        What somebody wrote of their hero's life is for them and the DM."""
        mod = self._table()
        if mod is None or me is None or me.get("role") == "dm":
            return rec
        if isinstance(rec, dict) and rec.get("story") and "classes" in rec \
                and rec.get("id") not in (me.get("characterIds") or []) and (rec.get("ownerId") is None or rec["ownerId"] != me.get("id")):
            rec = {k: v for k, v in rec.items() if k != "story"}
        return mod.without_links(giving.veiled(rec), me, {})

    def _changes(self, items: list[dict], client: str | None) -> list[dict]:
        """The change notices as this reader may have them.

        `by` is told to the browser it names and to no other: it is there so
        that one can leave out the echo of its own writes, and it would tell
        the rest who had just written something. `client` is who asks; it is in
        the address because a stream cannot send a header.

        A notice names a record, and ids are made out of names. One this
        reader may not see keeps its kind and loses its id: something among
        the people changed, which is all a screen needs to look again.
        """
        mod = self._table()
        me = self._viewer()
        whole = me is None or me.get("role") == "dm"
        out, seen = [], {}
        for c in items:
            about = c.get("about")
            unseen = c.get("unseen")
            c = {k: v for k, v in c.items() if k not in ("about", "unseen")}
            if c["by"] != client:
                c["by"] = None
            if not whole and (unseen or about and not (mod and any(mod.event_is_there(ev, me, seen) for ev in about))):
                # A line they may not have is not "something in the log": they
                # would look, find nothing, and know. Left out, the number of
                # the next one would say it. So it is what every save of a
                # hidden page is. So is a talk that is only prepared, or a move
                # that somebody sent the DM. What a secret rule did is not even
                # that: it comes with a save of the DM's own, which is not said.
                if about and mod and all(mod.of_a_rule(ev) for ev in about):
                    continue
                c.update(kind="pages", id=None)
            out.append(c)
        items = out
        if whole:
            return items
        hides = mod.HIDES_WHOLE if mod else KINDS
        items = [c for c in items if c["kind"] not in (mod.DMS_OWN if mod else ())]

        def hidden(kind: str, rid: str | None) -> bool:
            if kind == "campaigns" and rid and me.get("role") == "unseated":
                return True                        # its id is made of its name
            if kind not in hides or not rid:
                return False
            try:
                rec = {"maps": read_map, "pages": read_page}.get(kind, read_record)(
                    kind_dir(kind) / f"{rid}.json")
            except (OSError, Damaged):
                rec = None
            return mod is None or mod.hidden_from(me, kind, rec)

        # That others trade is not said either, nor what a hidden rule counts: it is what a hidden page's save is.
        def quietly(c: dict) -> str:
            if c["kind"] == "rule-counts" and me.get("role") == "unseated" and not mod.hidden_from(
                    mod.EVERYBODY, "rule-counts", mod._read_by_id("rule-counts", c["id"])):
                # Its id is made of the campaign's name. That something is counted
                # is no secret, and the stream, which has no seat, says it to the phones.
                return "rule-counts"
            return "pages" if c["kind"] in ("trades", "rule-counts") else c["kind"]
        return [dict(c, id=None, kind=quietly(c)) if hidden(c["kind"], c["id"]) else c for c in items]

    TOO_LONG = ({"error": "Not saved: that text is too long. What was there is still there."}, 413)
    CLOSED = ({"error": "The table is closed.", "waiting": True}, 403)

    def _waits(self, data: dict | None = None) -> bool:
        """Is this another device, with no table open for it to sit at?

        "No table" means solo play, and solo play has no login: whoever asks
        may read and change everything. That is right at this computer and
        wrong for the phones that are still on the wifi after the DM closes
        the table. They wait for the next one. `--solo-lan` is for one person
        with a second device; a damaged table file is not a closed table, so
        that flag does not open one.
        """
        if self._as or self._is_local():
            return False
        if data is None:
            mod = self._table()
            data = mod.read() if mod else {}
        return not data.get("open") and not (SOLO_LAN and not data.get("damaged"))

    # What a waiting device may still ask for: a seat, or something that has
    # its own refusal.
    WAITING_POSTS = {"/api/quit", "/api/table/join", "/api/table/leave",
                     "/api/table/open", "/api/table/close"}

    BEING_READ = {"busy": True, "error": "That book is being read now. Wait until it is done."}
    NO_SUCH_PART = {"error": "The shelf has no such part. Choose Settings, Adventures, Player options, Bestiaries or Unsorted."}

    # What only the tools and the simulator write.
    TOOL_POSTS = {"/api/vectors", "/api/appgym", "/api/sim"}

    def _dm_or_here(self) -> bool:
        """The DM, or this machine: who may write what only the tools use."""
        if self._is_local():
            return True
        mod = self._table()
        who = mod.whoami(self._token()) if mod else None
        return bool(who and who.get("role") == "dm")

    def _dm_token(self, mod, refusal: str) -> bool:
        """Did the DM's own token come with this? If not, it is refused here.

        No exception for this computer, on purpose: see `forge` in do_POST.
        """
        who = mod.whoami(self._token())
        if who and who.get("role") == "dm":
            return True
        self._send_json(*(({"error": refusal}, 403) if who else ({"error": "join first"}, 401)))
        return False

    def _token(self) -> str | None:
        auth = self.headers.get("Authorization") or ""
        if auth.lower().startswith("bearer "):
            return auth[7:].strip() or None
        return self.headers.get("X-Toon-Token") or None

    def _claim(self, mod, profile: str, cid: str, is_dm: bool) -> dict:
        """Give a hero to a seat, and settle an owner written on the hero.

        The claim list and `ownerId` both name an owner. Only the first was
        asked, so a hero that said Alice could be claimed by Bob, and stayed
        Alice's as well after the DM handed them over.
        """
        path = kind_dir("characters") / f"{cid}.json"
        with _write_lock:
            together.mend(DATA)
            # By the letters of its file: Windows and macOS open ann.json for ANN
            # as well, and "ANN" is a second claim that no list here knows.
            if cid.lower() in mod.NO_HERO or not path.exists() or path.name not in os.listdir(path.parent):
                return {"ok": False, "error": "that hero is not here any more."}
            try:
                hero = read_record(path)
            except (Damaged, OSError):
                hero = None
            named = hero.get("ownerId") if hero else None
            seats = (mod.read().get("profiles") or {})
            if named and named != profile and named in seats and not is_dm:
                return {"ok": False, "error":
                        f"{seats[named].get('name')} is already playing that character."}
            out = mod.set_owner(profile, cid, force=is_dm)
            if out.get("ok") and named and named != profile:
                hero.pop("ownerId")
                write_whole(path, json.dumps(hero, ensure_ascii=False, indent=1))
        return out

    def _holds(self, cid: str) -> bool:
        """Is this the hero of whoever asks?"""
        mod = self._table()
        who = mod.whoami(self._token()) if mod else None
        return cid in ((who or {}).get("characterIds") or [])

    def _settle_after(self, kind: str, rid: str, before: dict | None, now: dict | None, who) -> set:
        """A save that moves the fight, a concentration or the day may end
        effects on others. Under _write_lock, once it is written."""
        def held(rec):
            return [(rec or {}).get(k) for k in ("concentration", "concentrationId", "concentrationLast")] + giving.behind(rec or {})

        mod = self._table()
        table = bool(mod and mod.read().get("open"))
        if kind == "encounters" and rid == "current":
            def clock(rec):
                return [(rec or {}).get(k) for k in ("started", "fightId", "round", "turn")] + [
                    [(c.get("id"), c.get("characterId"), *held({**c, "concentration": c.get("concentrating")}))
                     for c in (rec or {}).get("combatants") or [] if isinstance(c, dict)]]
            return settle_effects(mod, who, now, before, ours=True) if clock(now) != clock(before) else set()
        if kind == "characters" and before is not None and held(before) != held(now):
            # A hero who was not here yet had given nothing that could end now.
            # With no table open the fight is on one screen, which asks by itself.
            return settle_effects(mod, who, fight_kept() if table else None, timed=table, ours=True)
        if kind == "campaigns" and giving.world_day(now) is not None \
                and giving.world_day(before) != giving.world_day(now):
            return settle_effects(mod, who, fight_kept() if table else None, day=(rid, giving.world_day(now)), timed=table, ours=True)
        return set()

    def _give(self, payload: dict):
        """The one door through which somebody changes another's hero: to lay an
        effect on them, take it off, or use it up. What is asked for is a name
        and a target; what it does is built here."""
        mod = self._table()
        seated = bool(mod and mod.read().get("open"))
        who = self._viewer() if seated else None
        if seated and (not who or who == self.UNSEATED):
            return self._send_json({"error": "join the table first", "needsJoin": True}, 401)
        dm = not seated or who.get("role") == "dm"
        seat = who["id"] if seated else "here"
        ident, do = payload.get("act"), payload.get("do")
        if do == "clock":
            # Play with no table: the fight is on that one screen.
            if seated:
                return self._send_json({"error": "the DM's fight is the clock here"}, 403)
            with _write_lock:
                together.mend(DATA)
                _solo.update(fight=self._own_fight(payload.get("fight")), at=time.monotonic())
                changed = settle_effects(mod, None, _solo["fight"], self._own_fight(payload.get("was")))
            return self._send_json({"ok": True, "changed": sorted(hid for _, hid in changed)})
        if not isinstance(ident, str) or not together.ID.match(ident) or ident.startswith("settle-") \
                or do not in ("give", "end", "use", "heal"):
            return self._send_json({"error": "bad request"}, 400)
        try:
            with _write_lock:
                together.mend(DATA)
                said = together.said_before(DATA, ident, seat)
                if said is not None:
                    return self._send_json({**said, "again": True})
                if gives_too_much(seat):
                    raise together.Refused("That is a lot in one minute. Wait a moment.", 429)
                fight = fight_kept() if seated else self._own_fight(payload.get("fight"))
                work = {"give": self._lay, "heal": self._heal}.get(do, self._lift)
                records, lines, answer = work(payload, mod, who, dm, fight, heroes_seen(), ident)
                if not seated:
                    # That one screen's line-up. stamp_events makes a mark of it.
                    lines = [{**ln, "unmet": [*table.unmet(fight), *ln.get("unmet", [])]} for ln in lines]
                change_together(mod, who, ident, records, lines, answer)
        except together.Refused as no:
            return self._send_json({"error": no.words, **no.more}, no.status)
        return self._send_json(answer)

    def _trade(self, payload: dict):
        """The one door for what heroes hand each other, through the same
        act as _give. What is asked for and by whom is judged in trading.py."""
        mod = self._table()
        table = mod.read() if mod else {}
        seated = bool(table.get("open"))
        who = self._viewer() if seated else None
        if seated and (not who or who == self.UNSEATED):
            return self._send_json({"error": "join the table first", "needsJoin": True}, 401)
        seat = who["id"] if seated else "here"
        me = {"dm": not seated or who.get("role") == "dm", "solo": not seated, "heroes": (who or {}).get("characterIds") or []}
        me["name"] = "You" if not seated else "The DM" if me["dm"] else str(who.get("name") or "A player")[:60]
        me["seat"] = seat
        ident, do = payload.get("act"), payload.get("do")
        if not isinstance(ident, str) or not together.ID.match(ident) or ident.startswith("settle-") \
                or not isinstance(do, str) or do not in trading.Desk.DOES:
            return self._send_json({"error": "bad request"}, 400)
        claimed = {c for p in (table.get("profiles") or {}).values() for c in p.get("characterIds") or []}
        try:
            with _write_lock:
                together.mend(DATA)
                said = together.said_before(DATA, ident, seat)
                if said is not None:
                    return self._send_json(self._reads({**said, "again": True}, who), said.get("status", 200))
                if gives_too_much(seat):
                    raise together.Refused("That is a lot in one minute. Wait a moment.", 429)
                if (kind_dir("trades") / f"{trading.trade_id(ident)}.json").exists():
                    # Its answer is tidied away by now. A second trade by that
                    # id would be written over the first, and over its log.
                    raise together.Refused("That was asked before.")
                desk = trading.Desk(me, mod.trading_way(table) if seated else "free", heroes_kept(), claimed,
                                    trades_kept, chest_kept, day_kept, now_iso(),
                                    table.get("campaignId") if seated else campaign_played(),
                                    {p.stem for p in kind_dir("campaigns").glob("*.json")})
                records, lines, answer = desk.act(do, payload, ident)
                change_together(mod, who, ident, records, lines, answer)
        except together.Refused as no:
            return self._send_json(self._reads({"error": no.words, **no.more}, who), no.status)
        return self._send_json(self._reads(answer, who), answer.get("status", 200))

    def _buy(self, payload: dict):
        """One thing bought in a shop, through the same act as _give: coin,
        thing and the shop's line at once. Whether it is sold is judged in buying.py."""
        mod = self._table()
        seated = bool(mod and mod.read().get("open"))
        who = self._viewer() if seated else None
        if seated and (not who or who == self.UNSEATED):
            return self._send_json({"error": "join the table first", "needsJoin": True}, 401)
        seat = who["id"] if seated else "here"
        ident, hid = payload.get("act"), payload.get("hero")
        if not isinstance(ident, str) or not together.ID.match(ident) or ident.startswith("settle-") or not isinstance(hid, str):
            return self._send_json({"error": "bad request"}, 400)
        try:
            with _write_lock:
                together.mend(DATA)
                said = together.said_before(DATA, ident, seat)
                if said is not None:
                    return self._send_json({**said, "again": True})
                if seated and who.get("role") != "dm" and hid not in (who.get("characterIds") or []):
                    raise together.Refused("only the player of that hero buys and haggles for them", 403)
                hero = _hero_kept(hid)
                if hero is None or hero is giving.UNREAD:
                    raise together.Refused("That hero is not here.", 404)
                shop = table._read_by_id("shops", payload.get("shop"))
                records, lines, answer = buying.buy(
                    payload, hero, shop, shop_sold(payload["shop"]) if shop else {}, day_kept((shop or {}).get("campaignId")), ident)
                if (wrong := shape.wrong_in_hero(records["characters", hid], ["inventory"])) and not shape.wrong_in_hero(hero, ["inventory"]):
                    raise together.Refused(f"Not bought: the {wrong} could not be read with it.", 400)
                if seated and who.get("role") != "dm":
                    if ending.shut(DATA, "shops", str(shop.get("id")), shop):
                        raise together.Refused("That shop has closed", 403)       # what is put away is the DM's to know
                    # As a save is held to in do_PUT, or this would be the way round it.
                    was, new = (json.dumps(h, ensure_ascii=False, indent=1) for h in (hero, records["characters", hid]))
                    if len(new) > max(PLAYERS_MOST, len(was)) or "](" in new and linked_letters(records["characters", hid]) > max(linked_letters(hero), LONG_LINKED):
                        raise together.Refused("Not bought: this hero is too long to be saved with it.", 413)
                change_together(mod, who, ident, records, lines, answer)
        except together.Refused as no:
            return self._send_json({"error": no.words, **no.more}, no.status)
        return self._send_json(answer)

    def _land(self, payload: dict):
        """A save the DM applies, through the same act as _give: the fight,
        every sheet it hurts, the spell on whoever failed and the Story at once.
        Judged in landing.py."""
        mod = self._table()
        seated = bool(mod and mod.read().get("open"))
        who = self._viewer() if seated else None
        if seated and (not who or who == self.UNSEATED):
            return self._send_json({"error": "join the table first", "needsJoin": True}, 401)
        if seated and who.get("role") != "dm":
            return self._send_json({"error": "only the DM applies a save"}, 403)
        ident = payload.get("act")
        if not isinstance(ident, str) or not together.ID.match(ident) or ident.startswith("settle-"):
            return self._send_json({"error": "bad request"}, 400)
        try:
            with _write_lock:
                together.mend(DATA)
                answer = together.said_before(DATA, ident, who["id"] if seated else "here")
                if answer is not None:
                    answer = {**answer, "again": True}
                else:
                    fight = fight_kept() if seated else None
                    records, lines, answer = landing.land(payload, fight, _hero_kept, seated)
                    also = {}
                    if payload.get("lay") is not None:
                        try:
                            lay = landing.spell_of(payload, ident)
                            more, told, said = self._lay_with(lay, mod, who, records, seated)
                            records, lines, also = {**records, **more}, lines + told, {lay["act"]: said}
                        except together.Refused as no:
                            said = {"error": no.words}         # the blow is one thing, and stands without it
                        answer["lay"] = said
                    was = {("encounters", "current"): copy.deepcopy(fight)} | {k: _hero_kept(k[1]) for k in records if k[0] == "characters"}
                    change_together(mod, who, ident, records, lines, answer, also)
                    for (kind, rid), rec in records.items():
                        self._settle_after(kind, rid, was[(kind, rid)], rec, who)
                # As they stand now: what was settled is in it, and what came after an answer that was lost.
                now = {"fight": fight_kept() if seated else None, "heroes": {h: _hero_kept(h) for h in answer.get("heroes", [])}}
        except together.Refused as no:
            return self._send_json({"error": no.words, **no.more}, no.status)
        now["heroes"] = {h: rec for h, rec in now["heroes"].items() if isinstance(rec, dict)}
        return self._send_json({"ok": True, "again": answer.get("again", False), **({"lay": answer["lay"]} if "lay" in answer else {}), **now})

    def _lay_with(self, lay, mod, who, landed, seated) -> tuple:
        """The spell of a save, on everybody as the blow leaves them: what _lay()
        says, or Refused. An act of its own, so its caster's page is not asked for it too."""
        # A file that cannot be read says so too, or run() would trip over it with the blow half begun.
        if (together.folder(DATA) / f"{lay['act']}.json").exists():
            raise together.Refused("That was already given.")
        heroes = {**heroes_seen(), **{rid: rec for (kind, rid), rec in landed.items() if kind == "characters"}}
        fight = landed.get(("encounters", "current")) if seated else self._own_fight(lay.get("fight"))
        if lay.get("held"):
            by = heroes.get(lay["by"])
            row = next((c for c in (fight or {}).get("combatants") or [] if isinstance(c, dict) and c.get("id") == lay["by"]), {})
            if by is giving.UNREAD or (by.get("concentration") if by else row.get("concentrating")) != lay["held"]:
                name = (by.get("name") if isinstance(by, dict) else row.get("name")) or "the caster"
                raise together.Refused(f"{name} is not concentrating on it" if by or row else "That hero is not here.")
        ask = {k: v for k, v in lay.items() if k not in ("held", "fight")}
        records, lines, said = self._lay(ask, mod, who, True, fight, heroes, lay["act"])
        if not seated:
            lines = [{**ln, "unmet": [*table.unmet(fight), *ln.get("unmet", [])]} for ln in lines]
        return records, lines, said

    @staticmethod
    def _own_fight(raw):
        rows = raw.get("combatants") if isinstance(raw, dict) else None
        return raw if isinstance(rows, list) and len(rows) <= 200 \
            and all(isinstance(c, dict) for c in rows) else None

    @staticmethod
    def _in_reach(hero, giver, table, free, here):
        """May this giver do something to that hero? Refused when not. `free`:
        the DM, or somebody who does it to themselves."""
        if not free:
            if table.get("giving") is False:
                raise together.Refused("The DM has turned off giving between players.", 403)
            if not here:
                raise together.Refused("That hero is not at this table.", 403)
        there, ours = hero.get("campaignId"), (giver or {}).get("campaignId")
        if there and ours and there != ours:
            raise together.Refused("That hero is in another campaign.", 403)

    @staticmethod
    def _known(rows: dict, fight) -> dict:
        """These, by the id of their row, without whom no player may know of yet."""
        early = [c.get("id") for c in table.unmet(fight)]
        return {rid: x for rid, x in rows.items() if rid not in early}

    def _heal(self, ask, mod, who, dm, fight, heroes, _ident):
        """Hit points from one hero to others, or to an ally of the DM's who has
        no sheet: a spell, a potion, a paladin's hands. Paid for by the page
        that asks, as every casting is."""
        Refused = together.Refused                             # noqa: N806
        table = mod.read() if who else {}
        claimed = {c for p in (table.get("profiles") or {}).values() for c in p.get("characterIds") or []}
        rows = {c["id"]: c for c in (fight or {}).get("combatants") or []
                if isinstance(c, dict) and isinstance(c.get("id"), str)}
        unread, heroes = heroes, {h: rec for h, rec in heroes.items() if rec is not giving.UNREAD}
        by, amount, to = ask.get("by"), ask.get("amount"), ask.get("to")
        giver = heroes.get(by) if isinstance(by, str) else None
        if not giver:
            raise Refused("That hero is not here.", 404)
        if not dm and by not in (who.get("characterIds") or []):
            raise Refused("You can only heal with your own hero.", 403)
        if isinstance(amount, bool) or not isinstance(amount, int) or not 1 <= amount <= giving.MOST_HEALED:
            raise Refused("Say how many hit points.", 400)
        if not isinstance(to, list) or not 1 <= len(to) <= 20 or any(not isinstance(t, dict) for t in to):
            raise Refused("Say who gets it.", 400)
        with_what = str(ask.get("name") or "")[:60]
        if not dm:
            rows = self._known(rows, fight)
        now, lines, got, after = dict(unread), [], [], fight
        for t in to:
            hid, rid = t.get("hero"), t.get("row")
            if isinstance(rid, str) and rid in rows and rows[rid].get("characterId") in heroes:
                hid = rows[rid]["characterId"]
            if isinstance(hid, str) and hid in heroes:
                in_fight = any(c.get("characterId") == hid for c in rows.values())
                self._in_reach(heroes[hid], giver, table, dm or hid == by, hid in claimed or in_fight)
                now[hid], n = giving.healed(now[hid], amount, t.get("max"))
                name = str(heroes[hid].get("name") or "somebody")[:60]
                if n:
                    lines.append({"type": "healed", "characterId": hid, "payload": {
                        "target": name, "amount": n, **({"with": with_what} if with_what else {}),
                        **({"from": str(giver.get("name") or "somebody")[:60]} if hid != by else {})}})
            elif isinstance(rid, str) and rid in rows and who and rows[rid].get("side") != "enemy":
                row = rows[rid]
                had, top = giving._whole(row.get("hp")), giving._whole(row.get("hpMax"))
                hp = max(had, min(had + amount, top or had + amount))
                n, name = hp - had, str(row.get("name") or "somebody")[:60]
                after = {**after, "combatants": [{**c, "hp": hp} if isinstance(c, dict) and c.get("id") == rid else c
                                                 for c in after["combatants"]]}
                rows[rid] = {**row, "hp": hp}
            else:
                raise Refused("Somebody you picked is not here any more.", 404)
            got.append({"name": name, "amount": n})
        return *self._all_settled(unread, now, lines, fight, after, who), {"ok": True, "healed": got}

    def _lay(self, ask, mod, who, dm, fight, heroes, ident):
        Refused = together.Refused                             # noqa: N806
        table = mod.read() if who else {}
        claimed = {c for p in (table.get("profiles") or {}).values() for c in p.get("characterIds") or []}
        rows, was = {c["id"]: c for c in (fight or {}).get("combatants") or []
                     if isinstance(c, dict) and isinstance(c.get("id"), str)}, fight
        unread, heroes = heroes, {h: rec for h, rec in heroes.items() if rec is not giving.UNREAD}
        by = ask.get("by")
        giver = heroes.get(by) if isinstance(by, str) else None
        if giver and not dm and by not in (who.get("characterIds") or []):
            raise Refused("You can only give from your own hero.", 403)
        owed = giving.owes(giver, ident) if giver else None
        if owed and owed.get("held") and owed["held"] != giver.get("concentrationId"):
            raise Refused(f"You are not concentrating on {owed.get('name')} any more.")
        spell = giving.catalogue().get(ask["key"]) if isinstance(ask.get("key"), str) else None
        clock = giving.casting(giver, spell) if giver and spell else {}
        if clock.get("over") or clock.get("ends") and giving.running(fight) \
                and fight["fightId"] == clock["ends"]["fight"] and giving.past(fight, clock["ends"]):
            raise Refused(f"The time of {spell['name']} has run out. Cast it again to give it.")
        if clock.get("level"):
            ask = {**ask, "level": clock["level"]}    # a casting has the slot it was cast with
        entry, spec = giving.build(ask, dm, giver, _brew_kept)
        source = giving.NOBODY
        if not dm:
            rows = self._known(rows, fight)
        if by is not None and not giver and dm and by in rows:
            source = {"name": giving.row_name(rows[by]), "row": by}
        elif by is not None and not giver:
            raise Refused("That hero is not here.", 404)
        elif giver:
            source = {"name": str(giver.get("name") or "somebody")[:60], "hero": by}
        elif not dm:
            raise Refused("Say which hero gives it.", 400)
        entry.update(id=ident, at=now_iso(), **{"from": source}, **({"longer": clock["longer"]} if clock.get("longer") else {}))

        to = ask.get("to")
        if not isinstance(to, list) or not to or len(to) > giving.MOST \
                or any(not isinstance(t, dict) or len(t) != 1 for t in to):
            raise Refused("Say who gets it.", 400)
        heads, feet = [], []
        for t in to:
            hid, rid = t.get("hero"), t.get("row")
            if isinstance(rid, str) and rid in rows and rows[rid].get("characterId") in heroes:
                hid = rows[rid]["characterId"]      # a hero's row is the hero
            if isinstance(hid, str) and hid in heroes:
                in_fight = any(c.get("characterId") == hid for c in rows.values())
                self._in_reach(heroes[hid], giver, table, dm or hid == by, hid in claimed or in_fight)
                if not dm and hid != by and entry.get("harm"):
                    raise Refused("Only the DM lays that on a hero.", 403)
                heads.append(hid)
            elif isinstance(rid, str) and rid in rows and who:
                feet.append(rid)
            else:
                raise Refused("Somebody you picked is not here any more.", 404)
        heads, feet = list(dict.fromkeys(heads)), list(dict.fromkeys(feet))
        if spec.get("self") and (feet or heads != [by]) and not dm:
            raise Refused(f"{entry['name']} is for whoever uses it.", 400)

        if spec.get("others") and by in heads and not dm:
            raise Refused(f"{entry['name']} is for somebody else.", 400)
        if giving.is_held(spec, entry.get("level")) and source.get("dm") is None:
            holder = giver or {**rows[by], "concentration": rows[by].get("concentrating")}
            if holder.get("concentration") == spec["name"]:
                entry["hold"] = {"by": f"hero:{by}" if giver else by,
                                 "id": holder.get("concentrationId") or spec["name"], "spell": spec["name"]}
            elif not dm:
                raise Refused(f"You are not concentrating on {spec['name']} any more.")
        most = giving.most_targets(spec, entry.get("level"))
        lain = (fight or {}).get("effects") or {}
        if not dm:
            def ours(effects):
                return any(entry.get("hold") and not e.get("over") and e.get("hold") == entry["hold"] for e in giving.sound(effects))
            had = {f"hero:{h}" for h, rec in heroes.items() if ours(rec.get("effects"))} | {r for r, es in lain.items() if ours(es)}
            if len(had | {f"hero:{h}" for h in heads} | set(feet)) > most:
                raise Refused(f"{entry['name']} is for {most} at most.", 400)

        # A clock of its own day by day: the campaign of who gets it, else the table's or the giver's.
        def day_of(hero):
            for camp in (hero.get("campaignId"), table.get("campaignId"), (giver or {}).get("campaignId")):
                if camp:
                    day = world_day_kept(camp)
                    return {"day": day} if day is not None else {}
            return {}

        now, lines = dict(unread), []
        if giver and entry.get("hold"):
            clock = clock or giving.new_clock({**giver, "concentrationId": entry["hold"]["id"]}, entry.get("level"))
            if clock:
                get = [*(f"hero:{h}" for h in heads), *feet]
                clock = giving.started(clock, fight, entry.get("level"), day_of(giver), [f"hero:{by}", *get])
                if "time" in ask:
                    clock = giving.lasting(clock, {**day_of(giver), **entry}, fight, get)
                now[by] = {**giver, "concentrationClock": clock}
                if "time" not in ask:
                    # Whoever gets it later has it as long as the first.
                    entry.update({k: clock[k] for k in ("time", "ends", "left", "day") if k in clock})
        elif entry.get("hold") and "time" not in ask:
            for e in [e for es in [*(rec.get("effects") for rec in heroes.values()), *lain.values()] for e in giving.sound(es)]:
                if e.get("hold") == entry["hold"] and not e.get("over"):
                    entry.update({k: e[k] for k in ("time", "ends", "left", "day") if k in e})
                    break
        if giver:
            now[by], over = giving.handed_over(now[by], ident)
            lines += [{**x, "characterId": by} for x in over]
        targets = {f"hero:{h}" for h in heads} | set(feet)
        gone = giving.ends_others(entry, spec, targets)
        if gone:
            for hid, hero in heroes.items():
                less, off = giving.without({**now[hid], "id": hid}, lambda e, h=hid: gone(f"hero:{h}", e))
                if off:
                    now[hid] = less
                    lines += [giving.line("effect_ended", less, e, why="again") for e in off]
            lain = {r: [e for e in giving.sound(es) if not gone(r, e)] for r, es in lain.items()}
        # On a sheet, which its player reads: who gave it is not theirs to know before the start.
        unmet = {"unmet": True} if source.get("row") and not self._known({source["row"]: 1}, fight) else {}
        for i, hid in enumerate(heads):
            one = {**day_of(heroes[hid]), **entry, "id": f"{ident}-{i}", **unmet}
            now[hid] = giving.lay_on_hero({**now[hid], "id": hid}, one, fight)
            if hid != by:
                lines.append(giving.line("effect_gained", {"id": hid}, one))
        if feet or gone:
            lain = dict(lain)
            for i, rid in enumerate(feet):
                lain[rid] = giving.lay_on_row(lain.get(rid), {**day_of({}), **entry, "id": f"{ident}-r{i}"}, fight, rid)
            fight = giving.stop_rows({**fight, "effects": lain}) if fight and who else fight
        names = [str(heroes[h].get("name") or "somebody") for h in heads] \
            + [str(rows[r].get("name") or "somebody") for r in feet]
        if giver:
            lines.insert(0, {"type": "effect_given", "characterId": by,
                             "payload": {"name": entry["name"], "to": names}})
        return *self._all_settled(unread, now, lines, was, fight, who), {"ok": True, "name": entry["name"], "to": names}

    @staticmethod
    def _all_settled(heroes, now, lines, was, fight, who) -> tuple:
        """(records, lines): what an act changed, and what follows from it for
        everybody. Who lost their hold by it drops what they gave others."""
        changed, after, more = giving.settle_all(now, fight, timed=bool(who or fight), playing=played_alone())
        records = {("characters", h): rec for h, rec in {**now, **changed}.items() if rec is not heroes.get(h)}
        if who and after is not was:
            records[("encounters", "current")] = after
        return records, lines + more

    def _lift(self, ask, _mod, who, dm, fight, heroes, _ident):
        Refused = together.Refused                             # noqa: N806
        on, eid = ask.get("on") or {}, ask.get("effect")
        hid = on.get("hero") if isinstance(on, dict) else None
        rid = on.get("row") if isinstance(on, dict) else None
        if isinstance(hid, str) and heroes.get(hid, giving.UNREAD) is not giving.UNREAD:
            if not dm and hid not in (who.get("characterIds") or []):
                raise Refused("Only its player or the DM can take that off.", 403)
            hero = {**heroes[hid], "id": hid}
            _, one = giving.take_off(hero.get("effects"), eid)
            used = ask.get("do") == "use"
            now, _ = giving.without(hero, lambda e: e["id"] == eid, None if used else fight)
            records, lines = self._all_settled(heroes, {**heroes, hid: now}, [giving.line(
                "effect_ended", hero, one, why="used" if used else "hand")], fight, fight, who)
            return records, lines, {"ok": True, "name": one["name"]}
        lain = (fight or {}).get("effects") or {}
        if isinstance(rid, str) and rid in lain and who and (dm or rid in self._known(lain, fight)):
            if not dm:
                raise Refused("Only the DM can take that off.", 403)
            _, one = giving.take_off(lain[rid], eid)
            left = giving.row_without(lain[rid], eid, fight, rid)
            now = giving.stop_rows({**fight, "effects": {**lain, rid: left}})
            return *self._all_settled(heroes, dict(heroes), [], fight, now, who), {"ok": True, "name": one["name"]}
        raise Refused("That has ended already.")

    SAME = object()

    def _guard_write(self, kind: str, rid: str, incoming=None):
        """(allowed, response_tuple_or_None). Open door when no table.

        Loads the record from DISK to decide ownership. It must never be taken
        from the request body: that is attacker-controlled, and reading it from
        there let a player overwrite anybody's character just by omitting the
        ownerId field.

        Only a hero's file is opened for it: nothing in another record decides,
        and the time that takes would say that a hidden one is there.

        `incoming` (the PUT payload; None on DELETE) is passed through so the
        character-building gate can ask what CHANGED - identity fields are set
        at the forge, levelling needs the DM's grant. Ownership still comes
        from disk alone. SAME asks only who may write there at all.
        """
        mod = self._table()
        data = mod.read() if mod else {}
        if not data.get("open"):
            return (False, self.CLOSED) if self._waits(data) else (True, None)

        who = mod.whoami(self._token())
        path = kind_dir(kind) / f"{rid}.json"
        exists = who is not None and kind == "characters" and path.exists()
        stored = None
        if exists:
            try:
                stored = read_record(path)
            except (Damaged, OSError):
                stored = None
        if incoming is self.SAME:
            incoming = stored or {}
        ok, why = mod.may_write(who, kind, rid, stored, exists, incoming)
        if ok:
            return True, None
        return False, ({"error": why, "needsJoin": who is None},
                       401 if who is None else 403)

    def _may_spend(self) -> tuple | None:
        """Why this request may ask no model, as (answer, status), or None."""
        # THE GATE. These are the only routes that can spend the user's
        # money, and until now they were the only POST routes with no
        # guard of any kind - so under --lan any phone at the table could
        # run up the DM's bill, with maxTokens unclamped.
        #
        # Loopback-or-DM, the same shape /api/table/open already uses:
        # solo play on your own machine must not need a token, and once a
        # table is open only the DM's token spends. Deliberately without
        # close's local-machine hatch - that hatch is disaster recovery,
        # and a spending hatch would simply be the hole again.
        tbl = self._table()
        if tbl is not None and tbl.read().get("open"):
            who = tbl.whoami(self._token())
            if not who:
                return (
                    {"ok": False, "error": "join the table first"}, 401)
            if who.get("role") != "dm":
                return (
                    {"ok": False, "error": "only the DM's own key is spent "
                     "here, and only the DM spends it."}, 403)
        elif not self._is_local():
            return (
                {"ok": False, "error": "with no table open, only the "
                 "machine running the server may use a connector."}, 403)
        return None

    def _read_json(self, shape: str = "object", deep: bool = False):
        """The request body as JSON, or None when it is not the shape asked.

        `shape` is "object" (a dict, which is what every route but one
        takes) or "events" (a dict, or a list of dicts). Checked HERE, once,
        because a body that parsed as a list where a dict was expected used
        to reach `payload.get(...)` and raise inside the handler thread: the
        caller got a dropped connection instead of a refusal, on eleven
        routes (API-1). None is the one answer every caller already turns
        into a 400.

        One nested deeper than MOST_DEEP is a RecursionError, here and not in
        whoever reads it later; `saves` answers it. `deep` lets it through.
        """
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None
        if n > 32 * 1024 * 1024:
            self.close_connection = True       # the answer says so: _hang_up follows
        if n <= 0 or n > 32 * 1024 * 1024:
            return None
        try:
            payload = plain_json(self.rfile.read(n).decode("utf-8"))
        except ValueError:                          # NotPlain and bad UTF-8 too
            return None
        if not deep and isinstance(payload, (dict, list)) and too_deep(payload):
            raise RecursionError
        if isinstance(payload, dict):
            return payload
        if shape == "events" and isinstance(payload, list) \
                and all(isinstance(e, dict) for e in payload):
            return payload
        return None

    def _drain(self, cap: int = 64 * 1024 * 1024) -> bool:
        """Read a body that nobody wants, and keep none of it. False when there
        is none, or too much: then the line is closed after the answer."""
        try:
            left = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return False
        if left <= 0 or left > cap:
            return False
        while left:
            piece = self.rfile.read(min(left, 1 << 18))
            if not piece:
                return False
            left -= len(piece)
        return True

    def _book_length(self) -> tuple[int, tuple | None]:
        """(bytes, refusal) from the head of an upload."""
        said = (self.headers.get("Content-Length") or "").strip()
        if not said or self.headers.get("Transfer-Encoding"):
            return 0, ({"error": "The size of the PDF was not sent with it, so it was not taken."}, 411)
        if not re.fullmatch(r"[0-9]{1,18}", said):
            return 0, ({"error": "The size that was sent with the PDF is not a number."}, 400)
        n = int(said)
        if not n:
            return 0, ({"error": "That file is empty."}, 400)
        if n > MAX_BOOK_BYTES:
            return 0, ({"error": f"This PDF has {-(-n // (1 << 20))} MB. A book may have {MAX_BOOK_BYTES >> 20} MB at most. "
                                 "Print the part you need to a new PDF, and drop that one."}, 413)
        return n, None

    def _receive_book(self, n: int, put: Path) -> tuple[str | None, tuple | None]:
        """Write the `n` bytes that come to `put`, piece by piece. (hash,
        refusal): with a refusal nothing of it is left on the disk."""
        full = ({"error": "The disk is full. There is no room for this book, and nothing of it was kept."}, 507)
        part = ({"error": "Only a part of the PDF arrived, and nothing of it was kept. Drop it again."}, 400)
        h, left, done = hashlib.sha256(), n, False
        try:
            put.parent.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(put.parent).free < n + KEEP_FREE:
                return None, full
            self.connection.settimeout(BOOK_SILENCE)
            with put.open("xb") as out:
                while left:
                    try:
                        piece = self.rfile.read(min(left, 1 << 20))
                    except (TimeoutError, socket.timeout, ConnectionError):       # two names up to Python 3.9
                        return None, part
                    if left == n and piece[:5] != b"%PDF-":
                        return None, (({"error": "That is not a PDF."}, 400) if len(piece) >= min(n, 5) else part)
                    if len(piece) < min(left, 1 << 20):
                        return None, part
                    # Two big books at once can each have found room for one.
                    if shutil.disk_usage(put.parent).free < KEEP_FREE + len(piece):
                        return None, full
                    out.write(piece)
                    h.update(piece)
                    left -= len(piece)
                    touch()                    # nobody stops the server in the middle
            self.connection.settimeout(0.05)
            try:
                more = self.rfile.peek(1)
            except OSError:
                more = b""                     # nothing more, as it should be
            if more:
                return None, ({"error": "More of the PDF came than its size said, so it was not kept. Drop it again."}, 400)
            self.connection.settimeout(None)
            done = True
            return h.hexdigest()[:16], None
        except OSError as exc:
            if exc.errno in DISK_FULL:
                return None, full
            sys.stderr.write(f"  a book was not saved: {exc}\n")
            return None, ({"error": f"The PDF could not be saved: {exc.strerror or type(exc).__name__}."}, 500)
        finally:
            if not done:
                patiently(lambda: put.unlink(missing_ok=True))

    def _take_book(self, parsed) -> None:
        """A book arrives: write it down, detect what it is, file it under
        library/shelf/<category>/, extract it. Raw PDF body + X-Filename header;
        the answer comes when it is read. The reading is another process, so
        every other route goes on, and the page asks how far it is.

        Judged by its head, before the body: whoever may not file a book does
        not get a byte of it onto this disk. The line is closed after each one."""
        self.close_connection = True
        import shelf as shelf_mod                              # noqa: PLC0415
        allowed, err = self._shelf_guard()
        if not allowed:
            return self._refuse(*err)
        name = self.headers.get("X-Filename") or ""
        name = (unquote(name) if self.headers.get("X-Filename-Encoded") else name).strip()
        if not name.lower().endswith(".pdf") or re.search(r"[/\\\x00-\x1f]", name):
            return self._refuse({"error": "The name of this file cannot be used. Give it a simple name that ends in .pdf, and drop it again."}, 400)
        category = (parse_qs(parsed.query).get("category") or [None])[0]
        if category is not None and category not in shelf_mod.CATEGORIES:
            return self._refuse(self.NO_SUCH_PART, 400)
        n, err = self._book_length()
        if err:
            return self._refuse(*err)
        tmp = SHELF / ".incoming" / f"{secrets.token_hex(8)}.part"
        _coming.add(tmp)
        try:
            self._file_book(shelf_mod, n, tmp, category, name)
        finally:
            _coming.discard(tmp)

    def _file_book(self, shelf_mod, n: int, tmp: Path, category, name: str) -> None:
        """The body of the upload: received, filed, read and answered."""
        digest, err = self._receive_book(n, tmp)
        if err:
            _coming.discard(tmp)               # gone already, and the refusal can take a while
            return self._refuse(*err)
        # Big books take minutes, and a table can have been opened meanwhile.
        allowed, err = self._shelf_guard()
        if not allowed:
            patiently(tmp.unlink)
            return self._refuse(*err)
        with _write_lock:
            twice = digest in _shelving
            if not twice:
                _shelving[digest] = (self.headers.get("X-Upload") or "")[:64]
        try:
            if twice:
                answer, status = {"busy": True, "hash": digest, "error": "That book is being read already."}, 409
            else:
                answer, status = self._shelve(shelf_mod, tmp, category, shelf_mod.clean_name(name), digest)
        finally:
            if not twice:
                with _write_lock:
                    _shelving.pop(digest, None)
            if tmp.exists():                   # known already, or not filed
                patiently(tmp.unlink)
        allowed, err = self._shelf_guard()     # so has the reading. It is on the shelf, and the DM sees it there
        try:
            self._send_json(*((answer, status) if allowed else err))
        except ConnectionError:
            pass                               # they left. The book is on the shelf

    @staticmethod
    def _shelve(shelf_mod, tmp: Path, category, name: str, digest: str, more: dict | None = None) -> tuple[dict, int]:
        try:
            entry = shelf_mod.shelve_file(tmp, category, origin="upload", paths=_shelf_paths(), name=name, digest=digest, more=more)
            if entry.get("file") and not entry.get("alreadyKnown"):
                _split_now.append(digest)              # news for the workshop, whichever screen sent it
            return book_answer(entry, digest), 200
        except ImportError as exc:
            import extras                                      # noqa: PLC0415
            return {"error": " ".join([str(exc).split(". ")[0] + ".", *extras.how_to()]), "why": "packages", "fix": extras.how_to()}, 501
        except Exception as exc:                               # noqa: BLE001
            if getattr(exc, "errno", None) in DISK_FULL:
                return {"error": "The disk is full, so the book could not be read. Make room, and drop it again."}, 507
            sys.stderr.write(f"  a book was not filed: {type(exc).__name__}: {exc}\n")
            return {"error": "The book could not be filed. Drop it again."}, 500

    # ---- characters handed in as a PDF: tools/handin.py -----------------
    def _hander(self):
        """(seat, are they the DM, their profile) of who asks, or None for
        somebody with no seat. With no table open, whoever is here is both."""
        mod = self._table()
        if mod and mod.read().get("open"):
            who = self._viewer()
            return None if not who or who == self.UNSEATED else (who["id"], who.get("role") == "dm", who)
        return None if self._viewer() == self.UNSEATED or self._as else ("here", True, None)

    NO_SEAT = {"error": "join the table first", "needsJoin": True}, 401

    def _handins(self, rest: list) -> None:
        me = self._hander()
        if me is None:
            return self._send_json(*self.NO_SEAT)
        seat, dm, who = me
        if not rest:
            rows = [r for r in handin.everyone(DATA) if handin.seen_by(r, seat, dm)]
            return self._send_json([{**r, "mine": r.get("seat") == seat, **({"approved": self._reads(r["approved"], who)} if r.get("approved") else {})}
                                    for r in rows])
        try:
            rec = handin.of(DATA, rest[0])
            if len(rest) != 2 or rest[1] != "pdf" or not handin.seen_by(rec, seat, dm):
                raise handin.No("That character is not here.", 404)
            body = (handin.folder(DATA) / f"{rec['id']}.pdf").read_bytes()
        except FileNotFoundError:
            return self._send_json({"error": "That PDF is not here any more."}, 404)
        except handin.No as no:
            return self._send_json({"error": no.words}, no.status)
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        # Somebody else made it. It is saved, and never opened as a page of ours.
        self.send_header("Content-Disposition", 'attachment; filename="character.pdf"')
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return None

    def _take_sheet(self) -> None:
        """A character's PDF arrives: kept, read in a process of its own, and
        what it says is the answer. Judged by its head, as a book is."""
        self.close_connection = True
        me = self._hander()
        if me is None:
            return self._refuse(*self.NO_SEAT)
        seat, _, who = me
        n, err = self._book_length()
        if not err and n > handin.MOST_BYTES:
            err = {"error": f"This PDF has {-(-n // (1 << 20))} MB. A character sheet may have {handin.MOST_BYTES >> 20} MB at most."}, 413
        if err:
            return self._refuse(*err)
        with _write_lock:
            busy = seat in _sheets_read
            _sheets_read.add(seat)
        if busy:
            return self._refuse({"error": "Your last PDF is still being read. Wait a moment."}, 429)
        ident = f"hand-{secrets.token_hex(8)}"
        tmp = handin.folder(DATA) / f"{ident}.part"
        try:
            _, err = self._receive_book(n, tmp)
            answer, status = err or self._read_sheet(tmp, ident, seat, who)
        finally:
            # Before the answer is out: who has it may look, or send the next one.
            patiently(lambda: tmp.unlink(missing_ok=True))
            with _write_lock:
                _sheets_read.discard(seat)
        if err:
            return self._refuse(answer, status)
        try:
            self._send_json(answer, status)
        except ConnectionError:
            pass
        return None

    def _read_sheet(self, tmp: Path, ident: str, seat: str, who) -> tuple[dict, int]:
        import pdf_guard                                       # noqa: PLC0415
        name = unquote(self.headers.get("X-Filename") or "")
        name = re.sub(r"[/\\\x00-\x1f]", "", name).strip()[:120] or "character.pdf"
        try:
            said = pdf_guard.run("sheet", {"path": str(tmp)}, ident, name)
        except ImportError as exc:
            import extras                                      # noqa: PLC0415
            return {"error": str(exc).split(". ")[0] + ".", "why": "packages",
                    **({"fix": extras.how_to()} if self._is_local() else {})}, 501
        except pdf_guard.Unread as exc:
            locked = "locked" in str(exc) or "crypt" in str(exc).lower()
            return {"error": "This PDF is locked with a password. Save it without one, and try again." if locked
                    else "This PDF could not be opened. Save or print it to a new PDF, and try that one."}, 422
        except (pdf_guard.Heavy, pdf_guard.Stopped):
            return {"error": "This PDF is too heavy to be read as a character sheet."}, 422
        try:
            with _write_lock:
                handin.room_for(DATA, seat)
                tmp.replace(tmp.with_name(f"{ident}.pdf"))
                write_whole(handin.folder(DATA) / f"{ident}.json", json.dumps(
                    {"id": ident, "seat": seat, "by": str((who or {}).get("name") or "You")[:60], "state": "read", "at": now_iso(), "file": name},
                    ensure_ascii=False, indent=1))
        except handin.No as no:
            return {"error": no.words}, no.status
        return {"id": ident, "file": name, **said}, 200

    def _handin(self, ask: dict) -> None:
        me = self._hander()
        if me is None:
            return self._send_json(*self.NO_SEAT)
        seat, dm, who = me
        try:
            with _write_lock:
                together.mend(DATA)
                rec = handin.of(DATA, ask.get("id"))
                if not handin.seen_by(rec, seat, dm):
                    raise handin.No("That character is not here.", 404)
                out = self._handin_do(ask, rec, seat, dm, who)
        except handin.No as no:
            return self._send_json({"error": no.words}, no.status)
        except together.Refused as no:
            return self._send_json({"error": no.words}, no.status)
        # Whose it is, and that it is a hero's, is for the two who may know. The rest look, and find nothing new.
        bump("handins", None, None)
        return self._send_json(out)

    def _handin_do(self, ask: dict, rec: dict, seat: str, dm: bool, who) -> dict:
        """One step of one of them, under the _write_lock."""
        do, state, now = ask.get("do"), rec.get("state"), now_iso()
        path = handin.folder(DATA) / f"{rec['id']}.json"

        def keep(**more) -> dict:
            new = {**rec, **more}
            write_whole(path, json.dumps(new, ensure_ascii=False, indent=1))
            return {"ok": True, "id": rec["id"], "state": new["state"]}
        if do == "drop":
            if rec.get("seat") != seat and state == "sent":
                raise handin.No("Answer them first. Only the player takes back what waits.", 403)
            handin.drop(DATA, rec["id"])
            return {"ok": True, "id": rec["id"], "state": "gone"}
        if do == "send":
            if rec.get("seat") != seat:
                raise handin.No("Only its player hands that in.", 403)
            if state not in ("read", "back", "sent"):
                raise handin.No("The DM has said yes to that one already.")
            base = ask.get("base")
            if base is not None:
                if not safe_id(base) or not (dm or base in (who or {}).get("characterIds", [])):
                    raise handin.No("That is not your hero.", 403)
                if _hero_kept(base) in (None, giving.UNREAD):
                    raise handin.No("That hero is not here any more.", 404)
            return keep(state="sent", sentAt=now, hero=handin.hero_of(ask.get("hero")), base=base,
                        say=str(ask.get("say") or "").strip()[:handin.WORDS], said=handin.light(ask.get("said") or {}))
        if do not in ("back", "approve"):
            raise handin.No("bad request", 400)
        if not dm:
            raise handin.No("Only the DM answers that.", 403)
        if state != "sent":
            raise handin.No("That one does not wait any more. Look again.")
        notes = handin.notes_of(ask.get("notes"))
        if ask.get("sentAt") != rec.get("sentAt"):
            raise handin.No("The player has changed it since you looked. Look again.")
        if do == "back":
            if not notes:
                raise handin.No("Say what has to change, so that they know.", 400)
            return keep(state="back", notes=notes, answeredAt=now)
        hid = rec.get("base") or f"ch-{rec['id'][5:]}"
        kept = _hero_kept(hid) if rec.get("base") else None
        if rec.get("base") and kept in (None, giving.UNREAD):
            raise handin.No("That hero is not here any more. Send it back, and they can hand it in as a new one.")
        # The DM says yes to what they looked at: fitted to the rules, or as it was handed in.
        rec = {**rec, "hero": handin.hero_of(ask.get("hero") or rec["hero"])}
        hero = {**handin.merged(rec, kept if rec.get("base") else None, ask.get("hp")), "id": hid}
        if not rec.get("base"):
            hero["createdAt"] = now
        if (wrong := shape.impossible_in_hero(hero, None, kept)):
            raise handin.No(f"The hero's {wrong}.", 400)
        mod = self._table()
        change_together(mod, who, f"{rec['id']}-yes", {("characters", hid): hero}, [], {"ok": True})
        if not rec.get("base") and mod and rec.get("seat") != "here":
            mod.set_owner(rec["seat"], hid, force=True)
            bump("table", None, None)
        return {**keep(state="approved", notes=notes, answeredAt=now, heroId=hid, approved=hero,
                       changes=handin.changes_of(ask.get("changes"))), "heroId": hid}

    def _shelf_guard(self):
        """(allowed, response_tuple). The forge posture exactly: with no table
        open the door is open - solo must not grow a login - and the moment a
        table exists, filing books is strictly the DM's token. Deliberately no
        local-machine bypass: every browser on the DM's machine is local."""
        return self._dm_or_solo("only the DM files books on the shelf")

    def _cast(self, query: dict):
        """What is shown now, as this reader may have it. `tv=1` asks as a big
        screen: one with its own token, or a window on this computer."""
        since = (query.get("since") or [None])[0]
        token = self._token()
        me = self._viewer()
        dm = me is None or me.get("role") == "dm"
        if "tv" in query:
            mod = self._table()
            may = not self._as and (self._is_local() or (dm and not self._waits())
                                    or (mod is not None and mod.read().get("open") and castboard.is_screen(DATA, token)))
            if not may:
                return self._send_json({"error": "This screen has no place at the table.", "needsJoin": True}, 401)
            return self._send_json(castboard.reader(DATA, "tv", since, token if castboard.is_screen(DATA, token) else "here"))
        return self._send_json(castboard.reader(DATA, "dm" if dm else str(me.get("role")), since))

    def _new_screen(self, payload):
        """A place for a big screen: the DM asks for one, or the screen has the table's code."""
        with _write_lock:                 # no table closes or opens between the question and the answer
            out, status = self._place_for_screen(payload if isinstance(payload, dict) else {})
        return self._send_json(out, status)

    def _place_for_screen(self, payload: dict) -> tuple[dict, int]:
        mod = self._table()
        data = mod.read() if mod else {}
        if not data.get("open"):
            return {"error": "No table is open. Ask the DM to start one."}, 409
        who = mod.whoami(self._token())
        code = payload.get("code")
        dm = bool(who and who.get("role") == "dm")
        if not dm and not (isinstance(code, str) and data.get("code") and mod.normalise_code(code) == data["code"]):
            return {"error": "That code does not match."}, 403
        token = castboard.new_screen(DATA, dm)
        return ({"ok": True, "token": token}, 200) if token else ({"error": "There are as many screens as the table takes. Turn one off and try again."}, 429)

    def _dm_or_solo(self, refusal: str):
        """(allowed, response_tuple) for what is the DM's at a table, and
        yours when you play alone."""
        if self._as:
            return False, ({"error": refusal}, 403)
        mod = self._table()
        data = mod.read() if mod else {}
        if not data.get("open"):
            return (False, self.CLOSED) if self._waits(data) else (True, None)
        who = mod.whoami(self._token())
        if not who:
            return False, ({"error": "join first", "needsJoin": True}, 401)
        if who.get("role") != "dm":
            return False, ({"error": refusal}, 403)
        return True, None

    def end_headers(self) -> None:
        # The property to keep is "you never run yesterday's code". This used
        # to be enforced by refusing to store anything at all, and the comment
        # here argued that no-cache was not enough because the ES module
        # registry can reuse an already-resolved module for the same URL. That
        # was right about no-cache ALONE and wrong about the registry: it
        # belongs to the Document and does not outlive a reload, and within one
        # load a module is fetched once whatever the headers say.
        #
        # What actually made no-cache unsafe was having nothing to revalidate
        # AGAINST - a conditional request needs a validator the client is
        # allowed to keep, and forbidding storage forbids keeping one. With an
        # ETag the guarantee is enforced rather than approximated: no-cache
        # means the browser may store but may never reuse without asking, and
        # the ETag changes the instant the file does, so the answer after an
        # edit is always a fresh 200. The property is not traded away; it stops
        # costing 2.4 MB a load.
        #
        # must-revalidate is implied by no-cache, and Pragma is an HTTP/1.0
        # REQUEST header that never meant anything on a response.
        #
        # A file asked for under the mark of this very version (marked_page) is
        # kept without asking: the next version has another mark, so another address.
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "max-age=31536000, immutable" if self._keeps and self._etag else "no-cache")
            if getattr(self, "_etag", None):
                self.send_header("ETag", self._etag)
        super().end_headers()

    # ---- static files: a validator, and compression --------------------
    #
    # Measured before this existed: a cold boot into the Stage moved 2,462 KB
    # in 69 requests and not one byte of it was reusable, because every
    # response said no-store. Gzipped, the same boot set is about a quarter of
    # that; with a validator, the second load is a few dozen 304s and no body
    # bytes at all. On the DM's own machine that is worth ~50-100 ms; over the
    # wifi to a phone at the couch it is the difference between the app
    # appearing and the app arriving.
    #
    # The validator is mtime+size and deliberately NOT a hash: hashing
    # monsters.json costs about 1.5 ms per request BEFORE the 304 decision is
    # made, which spends exactly what the 304 was meant to save. Both halves
    # move on any real write, and the recovery from the collision that would
    # take - the same byte count written in the same nanosecond - is one hard
    # reload, which is what no-store forced on every load anyway.
    _GZIP_TYPES = frozenset({
        "application/json", "application/javascript",
        "application/manifest+json", "image/svg+xml",
    })
    # Under a kilobyte the gzip header costs more than it saves. Fonts and mp3
    # are excluded by TYPE rather than size, because they are already
    # compressed: measured, gzip makes a woff2 LARGER (116,000 -> 116,153).
    _GZIP_FLOOR = 1024

    @classmethod
    def _compressible(cls, ctype: str) -> bool:
        base = (ctype or "").split(";")[0].strip().lower()
        return base.startswith("text/") or base in cls._GZIP_TYPES

    # The app's own words that are the DM's. By what the file is and not by its
    # name: on Windows and on a Mac one file answers to more than one spelling.
    DMS_FILES = (APP / "data" / "social-dm.json",)

    def _dms_file(self, st) -> bool:
        return any((st.st_dev, st.st_ino) == (own.st_dev, own.st_ino) for own in (f.stat() for f in self.DMS_FILES if f.exists()))

    def send_head(self):
        # Only the ordinary "this is a real file" case is handled here.
        # Directories, redirects and missing files stay with the base class,
        # which is where that logic belongs and where it is already correct.
        path = Path(self.translate_path(self.path))
        if path.is_dir():
            # "/" is the app's own entry point and would otherwise be the one
            # document served with neither a validator nor compression, because
            # the base class resolves the index itself and answers before this
            # can add either. Only the already-slashed, index-present case is
            # taken here; the redirect when the slash is missing and the
            # listing when there is no index stay where they were.
            index = path / "index.html"
            if not self.path.split("?", 1)[0].endswith("/") or not index.is_file():
                return super().send_head()
            path = index
        try:
            st = path.stat()
        except OSError:
            return super().send_head()
        if not path.is_file():
            return super().send_head()
        # Before the ETag: a browser that was the DM's must not be told that its copy is still good.
        if self._dms_file(st):
            self._keeps = False
            if (self._viewer() or {"role": "dm"}).get("role") != "dm":
                self.send_error(404)
                return None
        page = path == APP / "index.html"
        self._keeps = self._keeps and not page
        mark = app_mark(True) if page else ""

        etag = f'"{st.st_mtime_ns:x}-{st.st_size:x}{mark and "-" + mark}"'
        self._etag = etag
        if any(t.strip() == etag
               for t in (self.headers.get("If-None-Match") or "").split(",")):
            # No body and no Content-Length: a 304 carries no representation,
            # and announcing a zero-length one would be a different statement
            # from "what you are holding is still current".
            self.send_response(304)
            self.end_headers()
            return None

        ctype = self.guess_type(str(path))
        try:
            f = io.BytesIO(marked_page(path.read_text(encoding="utf-8"), mark).encode()) if page else open(path, "rb")  # noqa: SIM115
        except OSError:
            self._keeps, self._etag = False, None      # held by a virus scanner for a moment, and not missing for a year
            return super().send_head()

        body = None
        # GET only. do_HEAD comes through here too, and a HEAD answering with a
        # compressed length for a body it does not send would be describing a
        # response that never existed.
        if (self.command == "GET"
                and self._compressible(ctype)
                and st.st_size >= self._GZIP_FLOOR
                and "gzip" in (self.headers.get("Accept-Encoding") or "").lower()):
            plain = f.read()
            f.close()
            packed = gzip.compress(plain, 6)
            # When it grew, it is sent as it was rather than pay to make it worse.
            body = packed if len(packed) < len(plain) else None
            f = io.BytesIO(plain)

        try:
            self.send_response(200)
            self.send_header("Content-type", ctype)
            self.send_header("Last-Modified", self.date_time_string(st.st_mtime))
            if self._compressible(ctype):
                # On every allowlisted response, compressed or not: the answer
                # genuinely varies by the request's Accept-Encoding, and a
                # cache that missed that would hand gzip to a client that
                # cannot read it.
                self.send_header("Vary", "Accept-Encoding")
            if body is not None:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                return io.BytesIO(body)
            self.send_header("Content-Length", str(f.seek(0, 2)))
            f.seek(0)
            self.end_headers()
            return f
        except Exception:
            f.close()
            raise

    # ---- routing -------------------------------------------------------
    CREDITS = ("/ATTRIBUTION.md", "/NOTICE", "/LICENSE")

    def _unmark(self) -> None:
        if (m := MARKED.match(self.path)):
            self._keeps = m[1] == app_mark()
            self.path = "/" + self.path[len(m[0]):].lstrip("/")      # "//there.com" would lead to another place

    def do_HEAD(self) -> None:
        self._unmark()
        super().do_HEAD()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        # /samples/ is handled by the API router too - it reads from the parent
        # folder, not from app/, so it must not reach the static handler.
        if (parsed.path.startswith("/api/") or parsed.path.startswith("/samples/")
                or parsed.path.startswith("/examples/")
                or parsed.path.startswith("/library/")):
            return self._api_get(parsed)
        if parsed.path in self.CREDITS:            # beside the app, and everybody's to read
            return self._send_file(ROOT / parsed.path[1:], "text/plain")
        self._unmark()
        parsed = urlparse(self.path)
        # SPA fallback: unknown non-file paths render the app shell.
        candidate = APP / parsed.path.lstrip("/")
        if parsed.path not in ("/", "") and not candidate.exists() and "." not in candidate.name:
            self.path = "/index.html"
        return super().do_GET()

    @staticmethod
    def _rules_shown(kind: str) -> list | None:
        """Which rules players may read, before the DM's own record of them is changed."""
        return table.rules_in_sight() if kind == "rules-dm" else None

    @staticmethod
    def _rules_told(rid: str, before: list | None, client: str | None) -> None:
        """A rule is no secret any more, or has become one. Nobody is told of
        the DM's own record, and only now is the campaign another to read. So
        it is said by every road that record changes on: saved, deleted, or a
        copy of it put back."""
        if before is not None and table.rules_in_sight() != before:
            bump("campaigns", rid, client)

    @saves
    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        parts = [p for p in parsed.path.split("/") if p]
        payload = self._read_json()              # drain before judging
        if len(parts) != 3 or parts[0] != "api" or parts[1] not in KINDS:
            return self._send_json({"error": "unknown endpoint"}, 404)
        rid = safe_id(parts[2])
        if not rid:
            return self._send_json({"error": "bad id"}, 400)
        if payload is None:
            return self._send_json({"error": "bad json body"}, 400)
        payload["id"] = rid       # the address decides, so no hero poses as another
        mod = self._table()
        if parts[1] == "characters" and mod and rid.lower() in mod.NO_HERO:
            return self._send_json({"error": "a hero cannot have that id"}, 400)
        if parts[1] == "maps":
            payload.pop("picture", None)      # ours, made anew for each answer
        path = kind_dir(parts[1]) / f"{rid}.json"
        query = parse_qs(parsed.query)
        changed = query.get("changed")
        new = "new" in query                  # only when there is none yet
        # What the sender believed those fields held before. Never stored.
        was = payload.pop("_was", None)
        # Of a fight: every field that page has ever heard of. Never stored.
        knows = payload.pop("_knows", None)
        held = None

        # Refused before anything is read or compared, and outside the lock: the
        # answer takes as long for a record that is hidden as for none.
        allowed, refusal = self._guard_write(parts[1], rid, self.SAME)
        if not allowed:
            return self._send_json(*refusal)
        me = self._viewer()
        player = me is not None and me.get("role") != "dm"
        if player and int(self.headers["Content-Length"]) > PLAYERS_MOST:
            return self._send_json(*self.TOO_LONG)
        keys = changed[0].split(",") if changed else None
        if parts[1] == "characters":
            # Every screen at the table opens every hero, so one that cannot
            # be opened is nobody's to save.
            wrong = shape.wrong_in_hero(payload, keys)
            if wrong:
                return self._send_json({"error": f"not saved: the hero's {wrong} cannot be read"}, 400)
        if parts[1] == "scenes" and (wrong := shape.wrong_in(payload, shape.SCENE, keys)):
            return self._send_json({"error": f"not saved: the talk's {wrong} cannot be read"}, 400)
        if parts[1] == "encounters" and (wrong := shape.wrong_in_fight(payload)):
            return self._send_json({"error": f"not saved: the fight's {wrong} cannot be read"}, 400)
        if parts[1] == "npcs" and shape.wrong_in_social(payload, keys):
            return self._send_json({"error": "not saved: the person's social cannot be read"}, 400)
        if (why := table.refuse_rules(parts[1], payload, keys)):
            return self._send_json({"error": why}, 400)

        # Read, judge and write under one lock, so nothing lands in between.
        with _write_lock:
            together.mend(DATA)                    # before it is read: it may write this very hero
            stored, damaged = None, False
            try:
                stored = read_record(path)
            except FileNotFoundError:
                pass
            except Damaged:
                damaged = True
            mod = self._table()
            # A backup that is put back is as it was, also what was put away.
            shut = None if "restore" in query and not player else ending.shut(DATA, parts[1], rid, stored, payload)
            if parts[1] == "campaigns" and ("restore" not in query or player):
                ending.keep_ours(stored, payload)
            live = _live_talk(parts[1], stored)    # before what was changed is laid into it
            linked = 0
            if stored is not None and (seen := self._reads(stored, me)) != stored:
                # A player saves the hero as they were sent them.
                linked, names = linked_letters(stored), {}
                try:
                    payload = giving.unveiled(links_put_back(payload, giving.veiled(stored), seen, lambda t: mod.links_read(t, me, names)), stored)
                except TooLong:
                    return self._send_json(*self.TOO_LONG)
                if isinstance(was, dict):
                    was = {k: stored[k] if k in stored and v == seen[k] else v for k, v in was.items()}
            before = copy.deepcopy(stored) if parts[1] in SETTLES else None
            # What players could read of the counts of rules: a secret rule's own is no news to them.
            told = table.redact_rule_counts({**stored, "id": rid}, table.EVERYBODY) if parts[1] == "rule-counts" and stored else None
            shown = self._rules_shown(parts[1])
            picture = (stored or {}).get(PICTURE_FIELD.get(parts[1]))
            had_lore = lore_count(stored) if parts[1] == "campaigns" else 0
            if new and stored is not None:
                held = stored
            if changed and stored is not None:
                # Only what the sender changed. Two people hold the same hero -
                # the player taking a hit, the DM handing out loot - and a whole
                # record from either one used to undo the other.
                there = light_record("pages", stored, rid) if parts[1] == "pages" else stored
                if isinstance(was, dict) and any(
                        there.get(k) != was.get(k) for k in changed[0].split(",")):
                    held = dict(stored)
                same_fight = parts[1] == "encounters" and payload.get("fightId") == stored.get("fightId")
                for key in changed[0].split(","):
                    if key in payload:
                        stored[key] = payload[key]
                    elif same_fight and not (isinstance(knows, list) and key in knows):
                        # A page from an older version sends the fight without
                        # what it never heard of, and that is not taking it away.
                        continue
                    else:
                        stored.pop(key, None)
                stored["id"] = rid
                payload = stored
            if parts[1] == "maps" and picture and not payload.get("image"):
                # Read without its picture and saved again: it keeps it, also
                # when the save names `image` and has none to give. A map loses
                # its picture to another picture, or with the map.
                payload["image"] = picture
            if parts[1] == "pages" and isinstance(payload.get("picture"), dict):
                # The address it was read with, and not a picture: it keeps
                # the one it has. Without `picture`, or with null, it has none.
                payload["picture"] = picture

            if player and parts[1] == "characters" and stored is None and payload.get("effects"):
                # What lies on a hero is the table's to say, also on one that
                # is new here: an exported hero comes in without it.
                mod.without_effects(payload)
            allowed, refusal = self._guard_write(parts[1], rid, payload)
            if damaged and (allowed or parts[1] == "characters" and self._holds(rid)):
                # Only to who might have saved it. To anybody else "damaged"
                # would say that somebody they may not see is there. Part of a
                # hero saved over a file nobody can read left a hero with an id
                # and hit points and nothing else.
                return self._send_json(
                    {"error": "not saved: the saved file is damaged. A daily copy "
                              "can be put back in Settings.", "damaged": True}, 409)
            if not allowed:
                return self._send_json(*refusal)
            if shut:
                return self._send_json({"error": shut}, 403)
            if parts[1] == "characters" and (wrong := shape.impossible_in_hero(payload, keys, before)):
                return self._send_json({"error": f"not saved: the hero's {wrong}"}, 400)
            if held is not None:
                # Two blows in one moment. Both were worked out from the same
                # hit points, so writing the second would undo the first. The
                # sender gets the hero as they are now and works it out again.
                return self._send_json(
                    {"error": "somebody changed that a moment ago",
                     "record": light_record(parts[1], self._reads(held, me), rid)}, 409)
            if changed and stored is None and (why := table.refuse_rules(parts[1], payload)):
                return self._send_json({"error": why}, 400)          # none was there, so all of it is written
            if changed and isinstance(was, dict) and not path.exists():
                return self._send_json({"error": "that is not saved here any more"}, 404)

            if parts[1] == "encounters":
                # What lies on the rows is the server's to write: see giving.py.
                # But for a backup that is put back, and says so: what lay on
                # them is part of that fight, as it was, until the next change.
                rows = payload.pop("effects", None)
                if "restore" not in query or changed or not isinstance(rows, dict) or not all(
                        isinstance(es, list) and all(isinstance(e, dict) for e in es) for es in rows.values()):
                    rows = giving.settle_rows((before or {}).get("effects"), payload, _hero_kept, before)
                if rows:
                    payload["effects"] = rows
                    payload = giving.stop_rows(payload)
                payload.pop("givers", None)          # no page's to say
            if parts[1] == "characters" and player:
                giving.clock_from_page(payload, before)
                giving.owed_from_page(payload, before)
            if parts[1] == "characters" and before and "X-Toon-App" not in self.headers and "restore" not in query:
                giving.hp_from_old_page(payload, before)
            if parts[1] in table.PACKS:
                # Whoever writes it: every player reads every pack.
                payload = table.plain_veils(payload)
            payload["updatedAt"] = write_stamp()
            text = json.dumps(payload, ensure_ascii=False, indent=1)
            if player and (len(text) > max(PLAYERS_MOST, path.stat().st_size if path.exists() else 0)
                           or "](" in text and linked_letters(payload) > max(linked, LONG_LINKED)):
                return self._send_json(*self.TOO_LONG)
            keep_yesterday(parts[1], rid, path)
            if had_lore > lore_count(payload):
                # Lore moved to pages. The campaign as it was is what an
                # older Toon Anvil can be given back, so it is kept or nothing
                # is replaced.
                keep_replaced(parts[1], rid, path)
            write_whole(path, text)       # atomic: never leave a half-written character
            keep_copy(parts[1], rid, text, time.time(), every=COPY_EVERY)
            # A backup put back is as it was, and nobody's turn or spell ends by it.
            settled = set() if "restore" in query and not player else self._settle_after(parts[1], rid, before, payload, me)
        if parts[1] == "pages" and changed and "given" in changed[0].split(","):
            mod = self._table()
            # Undo puts the last showing back, and that was not now: whoever has
            # it still may read it, and it opens on nobody's phone by itself.
            new, old = payload.get("given"), was.get("given") if isinstance(was, dict) else None
            key = new.get("id") if isinstance(new, dict) else None
            if mod and isinstance(key, str):
                if new.get("back") is True:
                    mod._given.pop(key, None)
                elif key not in mod._given and key != (old or {}).get("id"):
                    mod.just_given(payload)
        rev = bump(parts[1], rid, self._client(), unseen=parts[1] == "scenes" and not (live or _live_talk(parts[1], payload))
                   or parts[1] == "rule-counts" and told == table.redact_rule_counts(payload, table.EVERYBODY)
                   or table.unsaid_fight(parts[1], before, payload))
        self._rules_told(rid, shown, self._client())
        if parts[1] == "characters":
            # A grant is a promise to reach a level; once the character is
            # there, the promise is kept and the gate closes again. Whoever
            # made the write - the DM levelling a player's sheet consumes too.
            mod = self._table()
            if mod and mod.consume_grant(rid, payload):
                # Deliberately authorless: the WRITER's own client must see
                # this too (their Build has to disappear), and clients drop
                # changes carrying their own id as echoes of their own writes.
                # The grant clearing is the server's act, not the client's.
                bump("table", rid, None)
        if parts[1] == "profiles":
            # The table record is what status() hands every seat; the kind
            # file is the shelf copy. A recolour or rename must reach both -
            # and only the cosmetic fields cross. Authorless for the same
            # reason as grants: every seat repaints, including the writer's.
            mod = self._table()
            if mod and mod.restyle_profile(rid, self._reads(payload, self.UNSEATED)).get("ok"):
                bump("table", rid, None)
        out = {"ok": True, "id": rid, "rev": rev, "updatedAt": payload["updatedAt"]}
        if (parts[1], rid) in settled:
            payload = read_record(path)
            out["updatedAt"] = payload["updatedAt"]
        if changed:
            out["record"] = light_record(parts[1], self._reads(payload, me), rid)
        return self._send_json(out)

    @saves
    def do_POST(self) -> None:
        parsed = urlparse(self.path)

        if parsed.path == "/api/shelf":
            return self._take_book(parsed)     # before anything reads the body
        if parsed.path == "/api/handin/pdf":
            return self._take_sheet()
        if parsed.path == "/api/recordings":
            return self._take_recordings()
        if parsed.path == "/api/handin":
            payload = self._read_json()
            return self._handin(payload) if payload is not None else self._send_json({"error": "bad json body"}, 400)

        if parsed.path not in self.WAITING_POSTS and self._waits():
            if not self._drain():
                self.close_connection = True   # empty, or too much to drain
            return self._send_json(*self.CLOSED)

        if parsed.path in self.TOOL_POSTS and not self._dm_or_here():
            self._drain()
            return self._send_json({"error": "only the DM's machine may write that"}, 403)

        if parsed.path == "/api/give":
            payload = self._read_json()
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            return self._give(payload)

        if parsed.path == "/api/trade":
            payload = self._read_json()
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            return self._trade(payload)

        if parsed.path == "/api/buy":
            payload = self._read_json()
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            return self._buy(payload)

        if parsed.path == "/api/land":
            payload = self._read_json()
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            return self._land(payload)

        if parsed.path == "/api/campaign":
            payload = self._read_json()          # drain before judging
            allowed, err = self._dm_or_solo("only the DM decides about a campaign")
            if not allowed:
                return self._send_json(*err)
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            return self._campaign_act(payload)

        if parsed.path == "/api/copies/story":
            # Like a backup: before the table opens. `look` only counts.
            payload = self._read_json() or {}    # drain before judging
            allowed, err = self._dm_or_solo("only the DM can put back a daily copy")
            if not allowed:
                return self._send_json(*err)
            day, look = payload.get("day"), payload.get("look") is True
            mod = self._table()
            if not look and mod is not None and mod.read().get("open"):
                return self._send_json({"error": "close the table before restoring a backup"}, 403)
            if not isinstance(day, str) or not DAY_RE.fullmatch(day):
                return self._send_json({"error": "bad copy"}, 400)
            try:
                lines = story_of(day)
            except FileNotFoundError:
                return self._send_json({"error": "that copy is not kept any more"}, 404)
            except Damaged:
                return self._send_json({"error": "that copy is damaged too"}, 409)
            added = restore_events(lines, look=look)
            return self._send_json({"ok": True, "missing" if look else "added": added,
                                    **({} if look else {"rev": bump("events", None, self._client())})})

        if parsed.path == "/api/copies/restore":
            payload = self._read_json()          # drain before judging
            allowed, err = self._dm_or_solo("only the DM can put back a daily copy")
            if not allowed:
                return self._send_json(*err)
            payload = payload or {}
            kind, rid = payload.get("kind"), safe_id(payload.get("id"))
            day, clock = payload.get("day"), payload.get("time") or ""
            if not isinstance(clock, str) or not re.fullmatch(r"(\d{6})?", clock):
                return self._send_json({"error": "bad copy"}, 400)
            if not isinstance(kind, str) or kind not in COPY_KINDS or not rid \
                    or not isinstance(day, str) or not DAY_RE.fullmatch(day):
                return self._send_json({"error": "bad copy"}, 400)
            shown = self._rules_shown(kind)
            try:
                rec, was = restore_copy(kind, rid, day, clock)
            except FileNotFoundError:
                return self._send_json({"error": "that copy is not kept any more"}, 404)
            except Damaged:
                return self._send_json({"error": "that copy is damaged too"}, 409)
            except together.Refused as no:
                return self._send_json({"error": no.words}, no.status)
            # Authorless: every screen has to read it again, the asker's too.
            self._rules_told(rid, shown, None)
            return self._send_json({"ok": True, "id": rid, "updatedAt": rec["updatedAt"],
                                    "rev": bump(kind, rid, None, unseen=kind == "scenes" and not (
                                        _live_talk(kind, was) or _live_talk(kind, rec)) or table.unsaid_fight(kind, was, rec))})

        if parsed.path == "/api/quit":
            # Stopping is something the app can ASK for, so that closing it
            # can actually close it. Without this the only way out was the
            # idle watchdog, which does not exist at all unless the launcher
            # armed it - a server started as `python serve.py` ran until
            # somebody found it in Task Manager.
            #
            # Body drained before judging, like every route here: an early
            # return that leaves it unread poisons the keep-alive socket and
            # the NEXT request parses as '{"...":...}POST'.
            self._drain()
            # Loopback only, and deliberately not something a join code can
            # open. --lan puts this app on a shared network, and "anyone here
            # may stop the game" is a bad door to leave in it; a phone at the
            # table must not be able to end the DM's session.
            if not self._is_local():
                return self._send_json(
                    {"error": "only this machine can stop the server"}, 403)
            # Answer FIRST, then stop: shutdown() ends serve_forever, and a
            # caller that got no reply cannot tell "stopped" from "crashed".
            self._send_json({"ok": True, "stopping": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return

        if parsed.path == "/api/shelf/refile":
            # The unsorted rescue, and the fix for a wrong guess: move a book
            # between category folders. Works even when extraction failed.
            payload = self._read_json()          # drain before judging
            allowed, err = self._shelf_guard()
            if not allowed:
                return self._send_json(*err)
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            tools_on_path()
            import shelf as shelf_mod                          # noqa: PLC0415
            digest = str(payload.get("hash") or "")
            if being_read(digest):
                return self._send_json(self.BEING_READ, 409)
            category = str(payload.get("category") or "")
            if category not in shelf_mod.CATEGORIES:
                return self._send_json(self.NO_SUCH_PART, 400)
            with shelf_mod.manifest_lock(_shelf_paths()):
                man = read_manifest()
                entry = man.get("processed", {}).get(digest)
                if not entry or not entry.get("shelfPath"):
                    return self._send_json(
                        {"error": "no such book on the shelf"}, 404)
                src = Path(entry["shelfPath"])
                if SHELF.resolve() not in src.resolve().parents:
                    return self._send_json(
                        {"error": "manifest path is not under the shelf"}, 500)
                if not src.exists():
                    return self._send_json(
                        {"error": "the shelf copy is missing"}, 404)
                dest_dir = SHELF / category
                dest_dir.mkdir(parents=True, exist_ok=True)
                dest = dest_dir / src.name
                if src.resolve() != dest.resolve():
                    dest = shelf_mod._unique_dest(dest)        # another book may have this name there
                    shutil.move(str(src), str(dest))
                entry.update({"category": category, "shelfPath": str(dest),
                              "file": dest.name,
                              "confidence": 1.0,
                              "evidence": ["refiled by hand"],
                              "at": now_iso()})
                write_manifest(man)
            return self._send_json({"ok": True, "hash": digest,
                                    "category": category})

        if parsed.path in ("/api/shelf/stop", "/api/shelf/retry"):
            # {hash, as}: end the reading of a book, or read a refused one again.
            payload = self._read_json()          # drain before judging
            allowed, err = self._shelf_guard()
            if not allowed:
                return self._send_json(*err)
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            tools_on_path()
            import pdf_guard                                   # noqa: PLC0415
            import shelf as shelf_mod                          # noqa: PLC0415
            digest = str(payload.get("hash") or "")
            if parsed.path.endswith("stop"):
                return self._send_json({"ok": True, "stopped": any([pdf_guard.stop(digest), stop_pictures(digest)])})
            if any(r["hash"] == digest for r in pdf_guard.reading()):
                return self._send_json({"busy": True, "error": "that book is being read already"}, 409)
            _no_text.pop(digest, None)
            told = payload.get("as")                       # "fifth" or "apart": what the person knows better
            entry = shelf_mod.refresh(digest, _shelf_paths(), INBOX, asked=True, told=told if told in shelf_mod.TOLD else None)
            if not entry:
                return self._send_json({"error": "no such book in the library"}, 404)
            answer = book_answer(entry, digest)
            if shelf_mod.is_gone(entry, digest, INBOX):        # then nothing was read, and nobody is to think so
                answer.update(say=shelf_mod.GONE, error=shelf_mod.GONE, why="gone")
            return self._send_json(answer)

        if parsed.path == "/api/shelf/words":
            # {hash}: read the pages of a book that are only pictures. It takes minutes, so the answer is that it began.
            payload = self._read_json()          # drain before judging
            allowed, err = self._shelf_guard()
            if not allowed:
                return self._send_json(*err)
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            return self._send_json(*read_pictures(str(payload.get("hash") or "")))

        if parsed.path == "/api/shelf/adding":
            # Around "Add all to the library": {act: "begin", document}, then {act: "going", key} while it
            # lasts, then {act: "end", document, key, report}. tools/adding.py says what each is for.
            payload = self._read_json()          # drain before judging
            allowed, err = self._shelf_guard()
            if not allowed:
                return self._send_json(*err)
            if not isinstance(payload, dict):
                return self._send_json({"error": "bad json body"}, 400)
            act, document, key = payload.get("act"), payload.get("document"), str(payload.get("key") or "")
            if act == "going":
                return self._send_json({"ok": adding.going(key)})
            if act not in ("begin", "end") or not isinstance(document, str) or not safe_name(document):
                return self._send_json({"error": "bad request"}, 400)
            if act == "end":
                return self._send_json(*adding.end(EXTRACTED / document, key, payload.get("report")))
            if not (EXTRACTED / document).is_dir():
                return self._send_json({"error": "That book is not in the library."}, 404)
            return self._send_json(*adding.begin(DATA, document, key))

        if parsed.path == "/api/shelf/remove":
            # Undo an accidental drop. ONLY for uploads: an uploaded file's
            # source still sits wherever the user dragged it from, but a book
            # the CLI organised onto the shelf IS the user's only copy.
            payload = self._read_json()          # drain before judging
            allowed, err = self._shelf_guard()
            if not allowed:
                return self._send_json(*err)
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            tools_on_path()
            import shelf as shelf_mod                          # noqa: PLC0415
            digest = str(payload.get("hash") or "")
            if being_read(digest):
                return self._send_json(self.BEING_READ, 409)
            with shelf_mod.manifest_lock(_shelf_paths()):
                man = read_manifest()
                done = man.get("processed", {})
                entry = done.get(digest)
                if not entry or not entry.get("shelfPath"):
                    return self._send_json(
                        {"error": "no such book on the shelf"}, 404)
                if entry.get("origin") != "upload":
                    return self._send_json(
                        {"error": "this book was organised from your files - "
                                  "the shelf copy is the only copy, so remove "
                                  "it by hand if you really mean to"}, 403)
                removed = take_off(entry)
                del done[digest]
                write_manifest(man)
            return self._send_json({"ok": True, "removed": removed})

        if parsed.path == "/api/vectors":
            payload = self._read_json()
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            # A truncated or half-built payload must not clobber a good
            # artifact: refuse shapeless bodies, and keep the previous file
            # as _vectors.prev.json (safe from loadCorpus, which skips _*).
            if not isinstance(payload.get("axes"), list) or not payload["axes"]:
                return self._send_json(
                    {"error": "payload has no axes list - refusing to clobber"}, 400)
            if not isinstance(payload.get("vectors"), list) or not payload["vectors"]:
                return self._send_json(
                    {"error": "payload has no vectors - refusing to clobber"}, 400)
            LIBRARY.mkdir(parents=True, exist_ok=True)
            with _write_lock:
                vp = LIBRARY / "_vectors.json"
                if vp.exists():
                    write_whole(LIBRARY / "_vectors.prev.json", vp.read_text(encoding="utf-8"))
                write_whole(vp, json.dumps(payload, ensure_ascii=False, indent=1))
            return self._send_json({
                "ok": True,
                "vectors": len(payload.get("vectors", [])),
                "excluded": len(payload.get("excluded", [])),
            })

        if parsed.path == "/api/pdf":
            # Render a derived sheet to PDF. The numbers arrive pre-computed by
            # derive.js so there is exactly one rules engine, not two.
            payload = self._read_json()
            if not self._is_local() and self._viewer() == self.UNSEATED:
                return self._send_json({"error": "join the table first"}, 401)
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            sheet = payload.get("sheet") or payload
            if not isinstance(sheet, dict):
                return self._send_json({"error": "sheet must be an object"}, 400)
            # The name becomes a filename and a title. Unbounded, a 20,000
            # character name made the path too long for the filesystem and
            # the route answered 500 (API-2). A character's name on a sheet
            # is a line, not a page: bound it here, once, for both uses.
            name = str(sheet.get("name") or "sheet").strip()[:120] or "sheet"
            sheet = dict(sheet, name=name)
            try:
                tools_on_path()
                from extras import WRITE_PDF, require     # noqa: PLC0415
                require(WRITE_PDF, "Saving a sheet as PDF")
                from make_pdf import build as build_pdf   # noqa: PLC0415
            except ImportError as exc:
                return self._send_json({"error": str(exc)}, 501)

            out_dir = DATA / "sheets"
            out_dir.mkdir(parents=True, exist_ok=True)
            stem = re.sub(r"[^A-Za-z0-9._-]", "-",
                          f"{name}-L{sheet.get('level', '')}").strip("-.") or "sheet"
            path = out_dir / f"{stem}.pdf"
            try:
                with _write_lock:
                    build_pdf(sheet, path)
            except Exception as exc:                       # noqa: BLE001
                # What went wrong is for the DM's own window. Sent back, it
                # told a player which files this computer has.
                print(f"  A sheet could not be made: {type(exc).__name__}: {exc}", file=sys.stderr)
                return self._send_json({"error": "that sheet could not be made into a PDF"}, 500)

            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition",
                             f'attachment; filename="{path.name}"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return None

        # ---- the big screen (tools/castboard.py) -------------------------
        if parsed.path == "/api/cast/screen":
            return self._new_screen(self._read_json() or {})
        if parsed.path == "/api/cast":
            # The body first: a slow one may end after the table did, and is refused then.
            payload = self._read_json()
            with _write_lock:
                allowed, err = self._dm_or_solo("only the DM shows a map")
                if allowed and isinstance(payload, dict) and payload.get("table") is True and not (self._table() or table).read().get("open"):
                    # Sent from a table that closed meanwhile. Who plays alone does not say that there is one.
                    allowed, err = False, ({"error": "the table is closed"}, 409)
                out, status = err if not allowed else castboard.put(DATA, payload, self._client()) if isinstance(payload, dict) else ({"error": "bad json body"}, 400)
            if status == 200:
                bump("cast", None, self._client())
            return self._send_json(out, status)

        # ---- the table -------------------------------------------------
        if parsed.path.startswith("/api/table/"):
            mod = self._table()
            if mod is None:
                return self._send_json({"error": "table support unavailable"}, 503)
            payload = self._read_json() or {}
            action = parsed.path.rsplit("/", 1)[-1]

            if action == "open":
                # Only from the machine running the server. A player who could
                # open a table could rotate the code and lock the DM out.
                if not self._is_local():
                    return self._send_json(
                        {"error": "only the DM's own machine can open a table"}, 403)
                # The campaign is optional - a pickup game names none. The id
                # goes through safe_id because it becomes part of the record
                # other seats read; the name is display-only and table.py
                # trims it.
                camp = ending.campaigns(DATA).get(safe_id(str(payload.get("campaignId") or "")))
                if camp and camp[2]:
                    return self._send_json({"error": f"{camp[0]} is put away. Take it out again to play it."}, 409)
                with _write_lock:
                    # What was shown before is not for who sits down now.
                    off = castboard.over(DATA)
                    out = mod.open_table(
                        payload.get("name") or "DM",
                        campaign_id=safe_id(str(payload.get("campaignId") or ""))
                        or None,
                        campaign_name=payload.get("campaignName") or None)
                if off:
                    bump("cast")          # the DM's own page too: its map is off as well
                bump("table", None, self._client())
                return self._send_json(out)

            if action == "close":
                who = mod.whoami(self._token())
                if not self._is_local() and (not who or who.get("role") != "dm"):
                    return self._send_json({"error": "only the DM can close the table"}, 403)
                # Its fight goes with it, or the next table's phones open on
                # round 4 of a battle they were never in.
                fight = kind_dir("encounters") / "current.json"
                with _write_lock:
                    together.mend(DATA)
                    was = fight_kept() if fight.exists() else None
                    # Stopped for the night in the middle of a fight: it waits where no seat can ask for it.
                    if payload.get("hold") is True and giving.running(was):
                        kept = mod.held_path(mod.campaign_marked() or mod.read().get("campaignId"))
                        kept.parent.mkdir(parents=True, exist_ok=True)
                        patiently(shutil.copyfile, fight, kept)
                    out = mod.close_table()
                    if castboard.over(DATA):
                        bump("cast")
                    if fight.exists():
                        patiently(fight.unlink)
                        bump("encounters", "current", self._client(), unseen=table.unsaid_fight("encounters", was, None))
                        settle_effects(mod, who, None, was)
                threading.Thread(target=keep_story, daemon=True).start()
                bump("table", None, self._client())
                return self._send_json(out)

            if action == "join":
                # profileId is deliberately NOT forwarded any more - see
                # table.join(). A payload naming a profile is not evidence
                # it owns it, and "p-dm" is a profile like any other.
                out = mod.join(str(payload.get("code") or ""),
                               str(payload.get("name") or "Player"))
                if out.get("ok"):
                    bump("table", None, self._client())
                return self._send_json(out, 200 if out.get("ok") else 403)

            if action == "leave":
                out = mod.revoke(self._token() or "")
                bump("table", None, self._client())
                return self._send_json(out)

            if action == "reseat":
                # As with opening one: whoever sits at this computer may do that, and
                # opening a new table gives them the same seat and takes everybody else's.
                # It is quiet, so a page that somebody on the wifi points at this computer gets nothing.
                if not self._at_this_computer():
                    return self._send_json({"error": "the DM's seat is at the computer that runs the game. "
                                            f"There, open the app at http://localhost:{self.server.server_address[1]}"}, 403)
                out = mod.reseat(self._token())
                if out.get("ok"):
                    bump("table", None, self._client())
                return self._send_json(out, 200 if out.get("ok") else 409)

            if action == "free":
                if not self._dm_token(mod, "only the DM frees a seat"):
                    return None
                out = mod.free_seat(payload.get("profileId"))
                if out.get("ok"):
                    bump("table", None, self._client())
                return self._send_json(out, 200 if out.get("ok") else 409)

            if action == "ask":
                who = mod.whoami(self._token())
                if not who:
                    return self._send_json({"error": "join first"}, 401)
                cid = safe_id(str(payload.get("characterId") or "")) or None
                if who["role"] != "player" or (payload.get("characterId") and not cid):
                    return self._send_json({"error": "a player asks for a hero"}, 400)
                out = mod.ask_for(who["id"], cid)
                bump("table", None, self._client())
                return self._send_json(out, 200 if out.get("ok") else 409)

            if action == "answer":
                if not self._dm_token(mod, "only the DM hands a hero over"):
                    return None
                pid, cid = payload.get("profileId"), payload.get("characterId")
                by = mod.asked(pid, cid)
                if not by:
                    return self._send_json({"error": "They do not ask for that hero any more."}, 409)
                if payload.get("yes") is True:
                    out = self._claim(mod, pid, cid, True)
                    if not out.get("ok"):
                        return self._send_json(out, 409)
                mod.settle_ask(pid, by["id"] if payload.get("yes") is True else None)
                bump("table", cid, self._client())
                return self._send_json({"ok": True})

            if action == "claim":
                # Bind a character to the profile behind this token.
                who = mod.whoami(self._token())
                if not who:
                    return self._send_json({"error": "join first"}, 401)
                is_dm = who["role"] == "dm"
                target = payload.get("profileId") if is_dm else who["id"]
                cid = safe_id(str(payload.get("characterId") or ""))
                if not cid:
                    return self._send_json({"error": "bad character id"}, 400)
                # Only the DM may take a character off another player, and
                # that is a handover rather than a second claim.
                out = self._claim(mod, str(target or who["id"]), cid, is_dm)
                if not out.get("ok"):
                    return self._send_json(out, 409)
                bump("table", cid, self._client())
                return self._send_json(out)

            if action == "giving":
                if not self._dm_token(mod, "only the DM says who may give"):
                    return None
                out = mod.set_giving(payload.get("open") is not False)
                bump("table", None, self._client())
                return self._send_json(out, 200 if out.get("ok") else 409)

            if action == "words":
                if not self._dm_token(mod, "only the DM says whether players write to each other"):
                    return None
                out = mod.set_words(payload.get("open") is not False)
                bump("table", None, self._client())
                return self._send_json(out, 200 if out.get("ok") else 409)

            if action == "trading":
                if not self._dm_token(mod, "only the DM says how heroes trade"):
                    return None
                out = mod.set_trading(payload.get("how"))
                bump("table", None, self._client())
                return self._send_json(out, 200 if out.get("ok") else 409)

            if action == "forge":
                # Open or close character building. Strictly the DM's token -
                # deliberately NO local-machine bypass, unlike close. Close's
                # hatch is disaster recovery; a forge hatch would make every
                # browser on the DM's machine (including a player's) the DM.
                if not self._dm_token(mod, "only the DM can open or close the forge"):
                    return None
                out = mod.set_forge(bool(payload.get("open")))
                bump("table", None, self._client())
                return self._send_json(out)

            if action == "start":
                # Begin the session. DM token only, same reasoning as forge:
                # close has a local-machine hatch for disaster recovery, but a
                # start hatch would let any browser on the DM's machine drag
                # five phones out of the lobby.
                if not self._dm_token(mod, "only the DM starts the session"):
                    return None
                out = mod.set_started(bool(payload.get("started", True)))
                bump("table", None, self._client())
                return self._send_json(out)

            if action == "held":
                # The fight that was on when the table closed: go on with it, or let it go.
                if not self._dm_token(mod, "only the DM goes on with the fight"):
                    return None
                kept, fight = mod.held_path(mod.campaign_marked() or mod.read().get("campaignId")), kind_dir("encounters") / "current.json"
                with _write_lock:
                    together.mend(DATA)
                    try:
                        held = read_record(kept)
                    except (Damaged, OSError):
                        return self._send_json({"error": "no fight is waiting"}, 404)
                    if payload.get("do") == "bring" and shape.wrong_in_fight(held):      # it can have come in a file
                        return self._send_json({"error": "The fight that waits is damaged, so it cannot go on"}, 409)
                    if payload.get("do") == "bring":
                        now = fight_kept() if fight.exists() else None
                        if now and now.get("combatants") and now.get("fightId") != held.get("fightId"):
                            return self._send_json({"error": "Another fight is there. Clear it first, then go on with this one"}, 409)
                        # The same one, that the DM's own screen had kept and sent again: that is the newer.
                        if not (now and now.get("combatants")):
                            fight.parent.mkdir(parents=True, exist_ok=True)
                            write_whole(fight, json.dumps(held, ensure_ascii=False, indent=1))
                            bump("encounters", "current", self._client())
                            settle_effects(mod, mod.whoami(self._token()), held, None)
                    patiently(kept.unlink)
                bump("table", None, self._client())
                return self._send_json({"ok": True})

            if action == "pause":
                if not self._dm_token(mod, "only the DM pauses the session"):
                    return None
                out = mod.set_paused(payload.get("paused") is not False)
                bump("table", None, self._client())
                return self._send_json(out, 200 if out.get("ok") else 409)

            if action == "grant":
                # Permit a character (or every player's character) to level.
                # DM token only - same reasoning as the forge above.
                if not self._dm_token(mod, "only the DM grants level-ups"):
                    return None

                raw = str(payload.get("characterId") or "")
                if raw == "party":
                    data = mod.read()
                    targets = sorted({cid
                                      for prof in data.get("profiles", {}).values()
                                      if prof.get("role") == "player"
                                      for cid in prof.get("characterIds", [])})
                else:
                    cid = safe_id(raw)
                    if not cid:
                        return self._send_json({"error": "bad character id"}, 400)
                    targets = [cid]

                granted, revoked = {}, []
                for cid in targets:
                    if payload.get("revoke"):
                        if mod.clear_grant(cid):
                            revoked.append(cid)
                        continue
                    path = kind_dir("characters") / f"{cid}.json"
                    if not path.exists():
                        continue
                    try:
                        stored = read_record(path)
                    except (Damaged, OSError):
                        continue
                    cur = mod.total_level(stored)
                    try:
                        target = int(payload.get("toLevel") or cur + 1)
                    except (TypeError, ValueError):
                        target = cur + 1
                    target = max(1, min(20, target))
                    if target <= cur:
                        continue        # a no-op grant is not written
                    mod.set_grant(cid, target)
                    granted[cid] = target
                bump("table", None, self._client())
                return self._send_json({"ok": True, "granted": granted,
                                        "revoked": revoked})

            return self._send_json({"error": "unknown table action"}, 404)

        # ---- a key goes in, and never comes out -------------------------
        #
        # Write only: there is no GET. No answer holds what was sent, and
        # /api/providers says only that there is a key.
        if parsed.path == "/api/keys":
            payload = self._read_json()           # drain before judging
            refusal = self._no_keys()
            if refusal:
                return self._send_json({"error": refusal}, 403)
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            import connectors                              # noqa: PLC0415
            try:
                if "recapAway" in payload:
                    connectors.save_recap_away(payload["recapAway"])
                elif "booksAway" in payload:
                    connectors.save_books_away(payload["booksAway"])
                elif "rung" in payload:
                    connectors.save_rung(payload["rung"], payload.get("service"), payload.get("model"))
                elif "job" in payload:
                    connectors.save_job(payload["job"], payload.get("service"), payload.get("model"))
                else:
                    connectors.save_secret(payload.get("name"), payload.get("value"),
                                           remove=payload.get("remove") is True)
            except connectors.NotSaved as err:
                return self._send_json({"error": str(err)}, 400)
            return self._send_json({"ok": True})

        # ---- optional connectors ---------------------------------------
        #
        # The browser never receives a key: it posts here, and this process
        # calls the provider using whatever the USER configured in their
        # environment or secrets.json. No key ships with this project.
        if parsed.path in ("/api/sounds/keep", "/api/sounds/drop"):
            payload = self._read_json()
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            allowed, err = self._dm_or_solo("only the DM changes the sounds")
            if not allowed:
                return self._send_json(*err)
            tools_on_path()
            import soundpack                               # noqa: PLC0415
            try:
                wrong = soundpack.keep(DATA / "sounds", payload.get("name"), payload.get("audio"), payload.get("about")) \
                    if parsed.path.endswith("keep") else soundpack.drop(DATA / "sounds", payload.get("name"))
            except OSError as err:
                return self._send_json({"error": f"Not saved: {err.strerror or err}. The sound that was there still plays."}, 507)
            if wrong:
                return self._send_json({"error": wrong}, 400)
            return self._send_json({"ok": True, "sounds": soundpack.listing(DATA / "sounds", whole=True)})

        if parsed.path in ("/api/lines/make", "/api/lines/cast"):
            # Lines for the DM to play (tools/voicelines.py), out of the credits the DM's plan has.
            payload = self._read_json()
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            allowed, err = self._dm_or_solo("only the DM has lines made")
            if not allowed:
                return self._send_json(*err)
            tools_on_path()
            import voicelines                              # noqa: PLC0415
            folder = DATA / "lines"
            try:
                if parsed.path.endswith("cast"):
                    voicelines.choose(folder, payload.get("speaker"), payload.get("voice"))
                    return self._send_json({"ok": True})
                most, voice = payload.get("credits"), payload.get("voice")
                if type(most) is not int or most < 1 or not isinstance(payload.get("model"), str):
                    return self._send_json({"error": "The page did not say what it agreed to. Nothing was sent. Load it again."}, 400)
                known = {v["id"]: v for v in voicelines.voices()}
                if not isinstance(voice, str) or voice not in known:
                    return self._send_json({"error": "That voice is not in your ElevenLabs account."}, 400)
                out = voicelines.make(folder, payload.get("id"), voicelines.model(payload["model"]), known[voice], most=most)
                return self._send_json({"ok": True, **out, "made": voicelines.listing(folder)})
            except voicelines.Refused as why:
                return self._send_json(voicelines.connectors.without_keys({"error": str(why)}), 502)
            except OSError as err:
                return self._send_json({"error": f"It was made and could not be saved: {err.strerror or err}."}, 507)

        if parsed.path in ("/api/studio/plan", "/api/studio/say", "/api/studio/keep", "/api/studio/drop"):
            # What is made to be heard in one campaign (tools/studio.py).
            payload = self._read_json()          # drain before judging
            allowed, err = self._dm_or_solo("only the DM has things made for a campaign")
            if not allowed:
                return self._send_json(*err)
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            tools_on_path()
            import studio                                  # noqa: PLC0415
            does, sid, out = parsed.path.rsplit("/", 1)[1], payload.get("id"), {}
            try:
                where = studio.folder(DATA, payload.get("campaign"))
                if does == "plan":
                    out = {"plan": studio.keep_plan(where, payload.get("plan"), payload.get("was"))}
                elif does == "say":
                    # It costs the DM's credits, so it is asked for like every other purchase.
                    refusal = self._may_spend()
                    if refusal:
                        return self._send_json(*refusal)
                    out = studio.say(where, sid, payload.get("row"), model=payload.get("model"), voice=payload.get("voice"), credits=payload.get("credits"))
                elif does == "keep":
                    studio.keep(where, sid, payload.get("row"), payload.get("audio"))
                else:
                    studio.drop(where, sid)
                return self._send_json({"ok": True, **out, **({} if does == "plan" else {"made": studio.listing(where)})})
            except studio.Refused as why:
                return self._send_json(studio.connectors.without_keys({"error": str(why)}), 502 if does == "say" else 400)
            except OSError as err:
                return self._send_json({"error": f"It could not be saved: {err.strerror or err}."}, 507)

        if parsed.path == "/api/spoken":
            # The DM's own spoken note, for a program on this computer (tools/spoken.py).
            payload = self._read_json()          # drain before judging
            allowed, err = self._dm_or_solo("only the DM has notes written down")
            if not allowed:
                return self._send_json(*err)
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            tools_on_path()
            import spoken                                  # noqa: PLC0415
            try:
                return self._send_json({"ok": True, "text": spoken.write_down(payload.get("sound"))})
            except spoken.Refused as no:
                return self._send_json({"error": no.words}, no.status)

        if parsed.path == "/api/lot":
            # Several questions about one book, one after the other (tools/lots.py).
            payload = self._read_json()
            refusal = self._may_spend()
            if refusal:
                return self._send_json(*refusal)
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            tools_on_path()
            import connectors                              # noqa: PLC0415
            import lots                                    # noqa: PLC0415
            import overnight                               # noqa: PLC0415
            try:
                does, night = payload.get("do"), str(payload.get("id")).startswith("night-")
                if does == "overnight":
                    out = overnight.send(payload)
                elif night and does in ("stop", "taken", "close"):
                    out = overnight.taken(payload["id"], payload.get("n"), payload) if does == "taken" else getattr(overnight, does)(payload["id"])
                elif does == "terms":
                    out = lots.terms(payload)
                elif does == "start":
                    out = lots.start(payload)
                elif does == "stop":
                    out = lots.stop(payload.get("id"))
                elif does == "taken":
                    out = lots.taken(payload.get("id"), payload.get("n"), payload)
                elif does in ("asked", "mark", "forget"):
                    # What was said of the DM's homebrew, and what the DM made of it.
                    import asked                           # noqa: PLC0415
                    keys = payload.get("keys")
                    if does == "forget":
                        asked.forget(keys)
                    if does == "mark" and not asked.mark(payload.get("key"), payload.get("part"), payload.get("how")):
                        raise lots.Refused("That answer is no longer there. Load the page again.", 404)
                    out = {"asked": asked.these(keys if does == "asked" else [payload.get("key")])}
                elif does == "close":
                    out = lots.close(payload.get("id"), payload.get("lose"))
                else:
                    raise lots.Refused("That is not something the helper can be asked. Load the page again.")
            except lots.Refused as no:
                return self._send_json({"ok": False, "error": no.words, **no.more}, no.status)
            return self._send_json(connectors.without_keys({"ok": True, **out}))

        if parsed.path.startswith("/api/llm") or parsed.path.startswith("/api/image") \
                or parsed.path.startswith("/api/sfx"):
            payload = self._read_json()
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)

            refusal = self._may_spend()
            if refusal:
                return self._send_json(*refusal)

            try:
                tools_on_path()
                import connectors                          # noqa: PLC0415
                import spend                               # noqa: PLC0415
            except Exception as exc:                       # noqa: BLE001
                return self._send_json(
                    {"error": f"connectors unavailable: {exc}"}, 503)

            # An id that is not in the catalogue is refused here rather than in
            # each provider, because the ledger and the privacy rule both read
            # from that row. Naming nothing stays fine - that is a transport
            # probe, and it carries nothing of yours.
            cap_id = payload.get("capability")
            cap = connectors.capability(cap_id)
            if cap is None:
                return self._send_json(
                    {"ok": False, "error": f"'{cap_id}' is not a capability in "
                     "the catalogue, so there is no way to know whether it may "
                     "leave this machine or what it should cost. Refusing "
                     "rather than guessing."}, 400)

            import lots                                    # noqa: PLC0415
            if cap_id in lots.WORKS:
                return self._send_json({"ok": False, "error": "This one is asked in several questions, and has a press of its own. "
                                        "Nothing was sent."}, 400)

            how = {"/api/llm": "text", "/api/image": "image",
                   "/api/sfx/search": "find", "/api/sfx/generate": "make"}.get(parsed.path)
            if not how:
                return self._send_json({"error": "unknown endpoint"}, 404)
            prompt = str(payload.get("query" if how == "find" else "prompt") or "")
            system = str(payload["system"]) if payload.get("system") else None
            # CLAMPED. An unclamped integer out of a request body is how one
            # call becomes a hundred dollars.
            # A recap comes back as long as it went, so it may have more.
            max_tokens = int(_clamp(payload.get("maxTokens"), 1, 6000 if cap_id == connectors.RECAP else 2000, 400))
            seconds = _clamp(payload.get("seconds"), 0.5, 30, 4)

            # Who does it NOW. A page can be hours old, and the choice made on
            # another device since: words and money go only to the service and
            # model, at the price, that the page says it showed.
            def planned():
                return connectors.plan(
                    cap_id, how, payload.get("provider"), seconds,
                    letters=len(f"{system or ''}{prompt}".encode("utf-8", "surrogatepass")),
                    rung=payload.get("rung"))
            now = planned()
            # Passages of the DM's book, to show how it is written. The page only hands them
            # over: whether they go is decided here, for whoever does it at this moment.
            samples = payload.get("samples")
            if samples and how == "text" and not now.get("refusal"):
                wrong = connectors.samples_wrong(cap_id, samples)
                if wrong:
                    return self._send_json({"ok": False, "error": wrong}, 400)
                if connectors.samples_go(now):
                    system = connectors.with_samples(system, samples)
                    now = planned()
            if now.get("refusal"):
                return self._send_json({"ok": False, "capability": cap_id, "error": now["refusal"]}, 502)
            # The page says that the words of a picture or a sound were written out of the DM's book.
            # It may have read the switch a while ago, so it is asked here, for whoever does it now.
            if how in ("image", "make") and payload.get("book") is True and not connectors.stays_here(now) and not connectors.books_away():
                return self._send_json({"ok": False, "error": "These words come out of your book, and they stay on this computer. Nothing was sent. "
                                        "Settings, under Helpers, can let a service read parts of it."}, 403)
            said = payload.get("agreed")
            if (now["paid"] or said is not None) and not connectors.agreed(said, now):
                return self._send_json(
                    {"ok": False, "askAgain": True,
                     "error": "Who does this, or its price, has changed since this page asked. Nothing was sent."
                     if said is not None else
                     "This goes to a paid service, and nobody agreed to that here. Nothing was sent. "
                     "Load the page again."}, 409)

            prices = connectors.catalogue().get("prices", {})
            free = not now["paid"] or now["service"] == "freesound" \
                or (now["service"] in connectors.FREE_TRY and how == "text" and cap_id == "connector_test")
            hold = None
            if not free:
                # What THIS press costs, near enough, and never less than the usual one.
                about = connectors.about_cents(cap, now, f"{system or ''}{prompt}")
                hold, refusal = spend.reserve(about, connectors.most_cents(
                    cap, now, f"{system or ''}{prompt}", max_tokens))
                if refusal:
                    return self._send_json(refusal, 402)
                # After the limits: nobody is asked about what may not go anyway.
                again = spend.twice(about, said.get("twice"))
                if again:
                    spend.settle(hold)
                    return self._send_json(again, 409)
            row = {}
            try:
                if how == "text":
                    out = connectors.generate_text(
                        prompt, now, system=system, max_tokens=max_tokens, schema=lots.FORMS.get(str(payload.get("form"))),
                        temperature=_clamp(payload.get("temperature"), 0, 2, 0.9), cap_id=cap_id)
                elif how == "image":
                    out = connectors.generate_image(prompt, now, size=str(payload.get("size") or "512x512"))
                elif how == "find":
                    out = connectors.search_sounds(prompt, limit=int(_clamp(payload.get("limit"), 1, 50, 8)))
                else:
                    out = connectors.generate_sound(
                        prompt, now, seconds=seconds, loop=payload.get("loop") is True,
                        influence=_clamp(payload["influence"], 0, 1, 0.3) if "influence" in payload else None)

                # Record what it actually cost. Every provider already tells us,
                # and the app used to throw it away - so the ledger's figures are
                # measured rather than a second guess at the estimate. An answer
                # nobody could use was paid for too, and one that never came may be.
                not_known = bool(out.pop("notKnown", False)) and not free
                paid = out.get("ok") or (out.get("usage") or {}).get("measured") \
                    or out.get("costCents") is not None or not_known
                if paid and not out.get("free"):
                    who = now["service"]
                    row = {"cap_id": cap_id, "provider": who, "model": now["model"],
                           "kind": cap.get("kind") or {"text": "llm", "image": "image"}.get(how, "sfx"),
                           "usage": out.get("usage"), "cost_cents": out.get("costCents"),
                           "prices": {who: connectors.price_of(who, now["model"], prices)},
                           "est_cents": now["cents"] if free else about, "not_known": not_known}
            except Exception as exc:                       # noqa: BLE001
                # Never echo the request back: a provider error body can quote
                # headers, and headers carry the key.
                out = {"ok": False, "error": f"{type(exc).__name__}"}
            finally:
                kept = spend.settle(hold, **row)
            # A model, or whatever answers in its place, may say a key back.
            out = connectors.without_keys(out)
            if kept:
                out["spend"] = kept
            return self._send_json(out, 200 if out.get("ok") else 502)

        if parsed.path == "/api/appgym":
            payload = self._read_json()
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            payload["at"] = now_iso()
            DATA.mkdir(parents=True, exist_ok=True)
            with _write_lock:
                # Append-only. A regression must remain in the record; the
                # point of the history is that it can get worse.
                with (DATA / "appgym.jsonl").open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
            return self._send_json({"ok": True, "at": payload["at"]})

        if parsed.path == "/api/world/history":
            # A history from the world engine, of its made-up realms or of the
            # DM's own regions, when `land` is sent. Nothing is asked of any
            # service and nothing is saved here: the page keeps what was asked
            # on the campaign, and the DM keeps lines of it as events. It is
            # worked in a process of its own, so that the phones do not wait.
            payload = self._read_json()          # drain before judging
            allowed, err = self._dm_or_solo("only the DM can make a world's history")
            if not allowed:
                return self._send_json(*err)
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            import world_history
            try:
                made = world_history.make(payload.get("seed", 1), payload.get("years", 300),
                                          payload.get("realms"), payload.get("small") is True, apart=True,
                                          land=payload.get("land"), rulings=payload.get("rulings"))
            except world_history.Refused as e:
                return self._send_json({"error": str(e)}, 400)
            except world_history.NotMade as e:
                return self._send_json({"error": str(e)}, 503)
            return self._send_json(made)

        if parsed.path == "/api/realm/facts":
            # What is free to use about a published setting. The DM pressed for
            # it: nothing is asked of anybody before. Nothing is saved here,
            # the page puts it into the DM's own pack (app/core/realm.js).
            payload = self._read_json()          # drain before judging
            allowed, err = self._dm_or_solo("only the DM can gather facts about a world")
            if not allowed:
                return self._send_json(*err)
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            import realm_facts
            try:
                return self._send_json(realm_facts.facts(payload.get("setting")))
            except realm_facts.NoFacts as e:
                return self._send_json({"error": str(e)}, 503)

        if parsed.path == "/api/sim":
            payload = self._read_json()
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            sim_dir = DATA / "sim"
            sim_dir.mkdir(parents=True, exist_ok=True)
            label = re.sub(r"[^A-Za-z0-9._-]", "-", str(payload.get("label", "sweep")))
            stamp = time.strftime("%Y%m%d-%H%M%S")
            path = sim_dir / f"{label}-{stamp}.json"
            body = payload.get("payload", payload)
            with _write_lock:
                path.write_text(
                    json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8",
                )
                # A stable pointer so tooling never has to guess the newest run.
                (sim_dir / "latest.json").write_text(
                    json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8",
                )
            return self._send_json({"ok": True, "file": path.name,
                                    "bytes": path.stat().st_size})

        if parsed.path == "/api/events/restore":
            # Before the table opens, like any other solo act. During one, the
            # past is not something a seat may add to. A line that is too deep
            # was in the log it is a copy of: refusing it would lose the rest.
            payload = self._read_json(shape="events", deep=True)
            if payload is None:
                return self._send_json({"error": "bad json body"}, 400)
            mod = self._table()
            if mod is not None and mod.read().get("open"):
                return self._send_json(
                    {"error": "close the table before restoring a backup"}, 403)
            added = restore_events(payload if isinstance(payload, list) else [payload])
            return self._send_json({"ok": True, "added": added,
                                    "rev": bump("events", None, self._client())})

        if parsed.path != "/api/events":
            return self._send_json({"error": "unknown endpoint"}, 404)
        payload = self._read_json(shape="events")
        if payload is None:
            return self._send_json({"error": "bad json body"}, 400)
        events = payload if isinstance(payload, list) else [payload]
        if not all(isinstance(e.get("type", ""), str) for e in events):
            return self._send_json({"error": "an event's type is a word"}, 400)

        # The log is ungated ON PURPOSE - a seated player's roleplay beat has
        # to land even though the npcs KIND is the DM's (see rp.js). That is
        # a deliberate dependency and it stays. What does not stay is anyone
        # being able to forge the WORLD: a player POSTing a clock strike or a
        # faction shift writes DM prep into every seat's Chronicle, and the
        # redactor on the way out cannot tell a forged event from a real one.
        # The DM authors the world; everybody authors their own play.
        # And everybody is somebody with a seat: 9,999 damage to Kim was taken
        # from a device that had never joined.
        mod = self._table()
        if mod is not None and mod.read().get("open"):
            who = mod.whoami(self._token())
            if not who:
                return self._send_json(
                    {"error": "join the table first", "needsJoin": True}, 401)
            if who.get("role") != "dm":
                if int(self.headers["Content-Length"]) > PLAYERS_MOST:
                    # Everybody's Story holds it from then on, and every phone reads it.
                    return self._send_json({"error": "Not saved: that is too long for the Story."}, 413)
                forged = [e for e in events if e.get("type") in mod.WORLD_TYPES or mod.not_theirs(e, who)]
                if forged:
                    return self._send_json(
                        {"error": "only the DM writes what the world does",
                         "refused": [e.get("type") for e in forged]}, 403)
                mod.own_aims(events, who)

        if mod is not None:
            seats = mod.read().get("open")
            poster = mod.whoami(self._token()) if seats else None
            why = mod.refuse_readers(events, poster) or mod.refuse_counter(events, poster)
            if why:
                return self._send_json({"error": why}, 403)

        DATA.mkdir(parents=True, exist_ok=True)
        with _write_lock:
            together.mend(DATA)
            # Lines that waited on a phone without a connection (app/core/outbox.js). Two tabs
            # can send the same one, and the evening they belong to is the one they were written in.
            waited = {}
            for e in events:
                if e.pop("waited", None) and e.get("type") in WAITED and (at := line_at(e)) and (when := seconds_at(at[1])) is not None:
                    waited[at] = when
            near = []           # (when, campaign, evening) of the lines that were written not long before
            if waited:
                def came(ev):
                    if (at := line_at(ev)) in waited:
                        there.add(at)
                    if ev.get("sessionId") and (when := seconds_at(ev.get("ts"))) is not None and any(0 <= w - when <= table.SESSION_GAP for w in waited.values()):
                        near.append((when, ev.get("campaignId"), ev["sessionId"]))
                there = set()
                read_events(came, 0)
                events = [e for e in events if line_at(e) not in there]
                if not events:
                    return self._send_json({"ok": True, "written": 0, "rev": _rev})
            if EVENT_LOG.exists() and EVENT_LOG.stat().st_size > MAX_LOG_BYTES:
                stamp = time.strftime("%Y%m%d-%H%M%S")
                try:
                    patiently(EVENT_LOG.rename, DATA / f"events-{stamp}.jsonl")
                except FileBusy:
                    pass   # nothing is lost: it grows, and the next event tries again
            if mod is not None:
                idle = time.time() - EVENT_LOG.stat().st_mtime if EVENT_LOG.exists() else 0
                who = mod.whoami(self._token())
                if any(ev.get("type") == "suggestion" for ev in events):
                    asked, answered = suggestions_of(mod, (who or {}).get("characterIds") or [])
                    new = []
                    for ev in events:
                        key = mod.line_key(ev, ev) if ev.get("type") == "suggestion" else None
                        said = key and mod.plain_suggestion(ev)["payload"]
                        if key and key in asked:
                            if asked[key] != said:
                                return self._send_json({"error": "that one was sent already"}, 409)
                            continue            # word for word: the reply was lost
                        if key:
                            asked[key] = said
                        new.append(ev)
                    if not new:
                        return self._send_json({"ok": True, "written": 0, "rev": _rev})
                    events = new
                    if len(asked.keys() - answered) > mod.SUGGESTIONS_WAITING:
                        return self._send_json({"error": "the DM has enough from you to read for "
                                                "now. Send this one later."}, 429)
                if any(ev.get("type") == mod.SOCIAL_MOVE for ev in events):
                    events, refused = self._moves(mod, events)
                    if refused:
                        return self._send_json(*refused)
                    if not events:
                        return self._send_json({"ok": True, "written": 0, "rev": _rev})
                # In the shape it is kept in, before it is held against what is there:
                # a second sending is known by its words.
                events = [mod.plain_word(mod.plain_ask(mod.plain_suggestion(mod.plain_answer(ev))), who) for ev in events]
                if any(ev.get("type") in mod.CHECKS for ev in events):
                    events, refused = self._checks(mod, events, who)
                    if refused:
                        return self._send_json(*refused)
                    if not events:
                        return self._send_json({"ok": True, "written": 0, "rev": _rev})
                events = mod.stamp_events(events, who, idle)
                if who and who.get("role") == "player":
                    events = ending.outside(DATA, events)
            why = ending.shut_lines(DATA, events)
            if why:
                return self._send_json({"error": why}, 403)
            for ev in events:
                if (w := waited.get(line_at(ev))) is not None:
                    # The evening of this campaign that was on then. By its time: lines that waited stand late in the file.
                    own = [x for x in near if x[1] == ev.get("campaignId") and 0 <= w - x[0] <= table.SESSION_GAP]
                    ev["sessionId"], ev["fightId"] = max(own, key=lambda x: x[0])[2] if own else None, None
                ev.setdefault("ts", line_stamp())
            append_events(events)
        if _story_day != day_of(time.time()):
            threading.Thread(target=keep_story, daemon=True).start()
        # "Only me" is news to nobody: no other screen shows the line, so
        # nothing says that one was written. One for the DM is still said, as
        # "something in the log" like a die, or their Story would stand still.
        # A suggestion, its answer, and who comes next time would be a line that a player hears of
        # and cannot find. So it is said as a page that is not there: the DM
        # looks at the list again, and to a player it is what every save of a
        # hidden page is.
        #
        # Nor does anything say that somebody was told something. The save of
        # the page, a moment before, is what wakes their phone, and that looks
        # like any other save of a page.
        asides = mod.ASIDES if mod else ()
        unsaid = (*asides, mod.NOTE_SHOWN) if mod else ()
        rev = _rev
        checks = [ev for ev in events if mod and ev.get("type") in mod.CHECKS]
        if any(ev.get("type") in asides and ev.get("type") != mod.SOCIAL_MOVE and ev not in checks for ev in events):
            rev = bump("pages", "suggested", self._client())
        if checks:
            # The DM and the player of a hero in it hear "a check". To everybody
            # else it is what every save of a hidden page is: _changes asks
            # event_is_there() about these lines, and they are never sent.
            rev = bump("events", "check", self._client(), about=checks)
        for scene in sorted({ev["payload"]["sceneId"] for ev in events if mod and ev.get("type") == mod.SOCIAL_MOVE}):
            # The DM's poll hears which talk it is for. Nobody else hears that anybody moved.
            rev = bump("scenes", scene, self._client(), unseen=True)
        said = [ev for ev in events if ev.get("for") != "me" and ev.get("type") not in unsaid]
        if said:
            some = mod is not None and all(mod.for_some(ev) for ev in said)
            rev = bump("events", None, self._client(), said if some else None)
        return self._send_json({"ok": True, "written": len(events), "rev": rev})

    # ---- the end of a campaign (tools/ending.py) -------------------------

    @staticmethod
    def _stays(kind: str, rid: str, path: Path) -> str | None:
        """Why this record may not simply be removed, or None."""
        if kind not in ending.OWNED:
            return None
        try:
            stored = read_record(path)
        except (Damaged, FileNotFoundError):
            return None
        why = ending.shut(DATA, kind, rid, stored)
        if why or kind != "campaigns":
            return why
        # With things of its own left it is deleted by name, all of it at once.
        try:
            own = ending.holds(DATA, rid, [])["counts"]
        except Damaged:
            own = {"?": 2}
        return "A campaign is deleted with all that belongs to it. Put it away first." if sum(own.values()) > 1 else None

    @staticmethod
    def _campaign_held(cid: str | None) -> tuple:
        """(answer, status). Called under _write_lock."""
        path = kind_dir("campaigns") / f"{cid}.json"
        if not cid or not path.exists():
            return {"error": "that campaign is not here any more"}, 404
        try:
            held = ending.holds(DATA, cid, event_files())
        except Damaged as err:
            return {"error": f"A file that may belong to it cannot be read: {err}. "
                             "Put back a daily copy in Settings, then try again.", "damaged": True}, 409
        life = ending.life_of(read_record(path))
        return {"ok": True, "id": cid, **{k: held[k] for k in ("counts", "events", "mark")}, "heroes": len(held["heroes"]),
                "records": held["records"], "saved": life.get("fileMark") == held["mark"], "fileAt": life.get("fileAt")}, 200

    def _campaign_act(self, payload: dict):
        """Put a campaign away, take it out again, say that its file was saved, or delete it."""
        cid, do = safe_id(payload.get("id")), payload.get("do")
        if do not in ("away", "back", "filed", "delete"):
            return self._send_json({"error": "bad request"}, 400)
        path = kind_dir("campaigns") / f"{cid}.json"
        mod = self._table()
        with _write_lock:
            together.mend(DATA)
            if not cid or not path.exists():
                return self._send_json({"error": "that campaign is not here any more"}, 404)
            try:
                camp = read_record(path)
            except Damaged:
                return self._send_json({"error": "not saved: the saved file is damaged. A daily copy can be put back in Settings.", "damaged": True}, 409)
            life, now = dict(ending.life_of(camp)), write_stamp()
            at_table = mod.read() if mod else {}
            if do in ("away", "delete") and at_table.get("open") and at_table.get("campaignId") == cid:
                return self._send_json({"error": "The table is open with this campaign. Close the table first."}, 409)
            if do == "delete":
                return self._campaign_gone(mod, cid, camp, payload)
            if do == "away":
                life.setdefault("putAwayAt", now)
                camp["active"] = False
            elif do == "back":
                life.pop("putAwayAt", None)
                life.pop("finishedAt", None)       # back to Play. What was written for its end stays.
            else:
                held, status = self._campaign_held(cid)
                if status != 200:
                    return self._send_json(held, status)
                if payload.get("mark") != held["mark"]:
                    return self._send_json({"error": "Something in the campaign changed while the file was saved. Save the file again."}, 409)
                life.update(fileAt=now, fileMark=held["mark"])
            camp.update(life=life, id=cid, updatedAt=now)
            text = json.dumps(camp, ensure_ascii=False, indent=1)
            keep_yesterday("campaigns", cid, path)
            write_whole(path, text)
            keep_copy("campaigns", cid, text, time.time(), every=COPY_EVERY)
        # Authorless: the screen that asked has to read it again too.
        return self._send_json({"ok": True, "record": camp, "rev": bump("campaigns", cid, None)})

    def _campaign_gone(self, mod, cid: str, camp: dict, payload: dict):
        """Delete a campaign for good. Called under _write_lock."""
        global _SEAL                                              # noqa: PLW0603
        if not ending.life_of(camp).get("putAwayAt"):
            return self._send_json({"error": "Put the campaign away first. Then it can be deleted."}, 409)
        name = ending.text_of(camp.get("name")).strip()
        if name and ending.text_of(payload.get("name")).strip() != name:
            return self._send_json({"error": "That is not the name of this campaign. Nothing was deleted."}, 409)
        said, status = self._campaign_held(cid)
        if status != 200:
            return self._send_json(said, status)
        if not said["saved"]:
            return self._send_json({"error": "Save a file of the campaign first. Something changed since the last one, or there is none."}, 409)
        now, new, gone = time.time(), {}, []
        for kind, rid in said["records"]:
            path = kind_dir(kind) / f"{rid}.json"
            keep_copy(kind, rid, patiently(path.read_text, "utf-8"), now)
            gone.append(f"{kind}/{rid}.json")
        for rid, hero in ending.heroes_in(DATA, cid).items():
            path = kind_dir("characters") / f"{rid}.json"
            keep_copy("characters", rid, patiently(path.read_text, "utf-8"), now)
            text = json.dumps({**ending.freed(hero, cid), "updatedAt": write_stamp()}, ensure_ascii=False, indent=1)
            new[f"characters/{rid}.json"] = lambda to, text=text: to.write_text(text, encoding="utf-8")
        for path in event_files():
            with path.open("rb") as fh:
                has = any(ending.line_of(line, cid) for line in fh)
            if has:
                new[path.name] = lambda to, path=path: ending.without(path, cid, to)
        together.sweep(DATA, secrets.token_hex(8), new, gone)
        if mod:
            mod.forget_evening(cid)
            mod.held_path(cid).unlink(missing_ok=True)
        # What is remembered of the log is of another log now, and so is every place in it a browser holds.
        _SEAL = secrets.token_bytes(32)
        with _spent_lock:
            _spent.update(files=[], by={}, sold={})
        with _readers_lock:
            _readers.update(files=[], changed={}, count=0, notes=[])
        for kind in sorted({k for k, _ in said["records"]} - {"campaigns"}):
            bump(kind, None, None, unseen=True)        # no player need know that there was anything
        for name in new:
            if name.startswith("characters/"):
                bump("characters", name[11:-5], None)
        bump("events", None, None)
        return self._send_json({"ok": True, "deleted": cid, **{k: said[k] for k in ("counts", "events", "heroes")},
                                "rev": bump("campaigns", cid, None)})

    def _moves(self, mod, events: list) -> tuple[list, tuple | None]:
        """(what of these lines is still to be written, a refusal or None), for
        moves in a talk. Called under _write_lock.

        First whether it was sent before: word for word it is the same press,
        whose answer was lost, and that holds when the DM has used it since or
        the talk is over. Only then what the talk says to it.
        """
        sent, new = moves_sent(mod, {ev.get("characterId") for ev in events if ev.get("type") == mod.SOCIAL_MOVE}), []
        for ev in events:
            if ev.get("type") != mod.SOCIAL_MOVE:
                new.append(ev)
                continue
            ev = mod.plain_move(ev)
            key = (ev["characterId"], ev["id"])
            if key in sent:
                if sent[key] != ev["payload"]:
                    return [], ({"error": "that one was sent already"}, 409)
                continue
            why = mod.refuse_talk(ev)
            if why:
                return [], ({"error": why}, 403)
            sent[key] = ev["payload"]
            if mod.moves_waiting(ev, sent) > mod.MOVES_WAITING:
                return [], ({"error": mod.MOVES_ENOUGH}, 429)
            new.append(ev)
        return new, None

    def _checks(self, mod, events: list, who: dict | None) -> tuple[list, tuple | None]:
        """(what of these lines is still to be written, a refusal or None), for
        the lines of a check. Called under _write_lock, after refuse_readers()
        has said that each is one and who may send it.

        A line that is there word for word is the same press, whose answer was
        lost: it is left out and the reply is ok, also when the check is over by
        then. After that the first throw of a phone stands. Its later lines, by
        their number, correct it: a second try holds the whole total. A second
        throw is refused. A refusal refuses the whole request, and none of them
        names a DC or says how a total did.
        """
        if not who:
            return [], ({"error": "Open the table first."}, 403)      # it was closed a moment ago
        dm = who.get("role") == "dm"
        opened = moment(mod.read().get("createdAt")) or ""
        log, new = checks_sent(mod, {ev.get("characterId") for ev in events if ev.get("type") in mod.CHECKS}), []
        again = ({"error": "That one was sent already."}, 409)
        dm_has = ({"error": "The DM has a total for this already."}, 409)
        beside, twice = [], False         # the other lines of this request; was a check line of it sent before?
        for ev in events:
            if ev.get("type") not in mod.CHECKS:
                beside.append(ev)
                new.append(ev)
                continue
            ev = mod.plain_check(ev)
            hero, said = ev["characterId"], ev["payload"]
            mine = [e for e in log if e.get("characterId") == hero]
            same = next((e for e in mine if e.get("id") == ev["id"]), None)
            if same:
                if same.get("type") != ev["type"] or same["payload"] != said:
                    return [], again
                twice = True
                continue
            if ev["type"] == mod.CHECK_ANSWERED:
                call = next((e for e in reversed(mine) if e.get("type") == mod.CHECK_CALLED), None)
                on = call is not None and call["payload"].get("call") == said["call"] \
                    and (moment(call.get("ts")) or "") >= opened \
                    and not any(e.get("type") == mod.CHECK_CLOSED and e["payload"].get("call") == said["call"] for e in mine)
                if not on:
                    # Replaced by a newer call, closed, or of a table before this one.
                    return [], ({"error": "This check is over."}, 409)
                if not dm:
                    told = [e["payload"] for e in mine if e.get("type") == mod.CHECK_ANSWERED and e["payload"].get("call") == said["call"]]
                    if any(t.get("by") != "dm" and t.get("throw") != said["throw"] for t in told):
                        return [], ({"error": "You have sent a total for this already."}, 409)
                    # What the DM typed is not thrown over. A second try of a throw that is
                    # here may still follow it, since it holds the whole total. One of a
                    # throw this phone never sent is a throw under another name.
                    if any(t.get("by") == "dm" for t in told) and (said["n"] == 0 or all(t.get("by") == "dm" for t in told)):
                        return [], dm_has
                    step = next((t for t in told if t.get("by") != "dm" and t.get("n") == said["n"]), None)
                    if step:
                        if step != said:
                            return [], again
                        twice = True
                        continue
            log.append(ev)
            new.append(ev)
        if twice and beside:
            # The phone sends its roll with its total. When the total was here already,
            # the request is a second sending, and a roll of it that is here is not
            # written again. Any other line is written as it always was.
            had = lines_there(beside)
            gone = [ev for i, ev in enumerate(beside) if i in had]
            new = [ev for ev in new if not any(ev is g for g in gone)]
        return new, None

    @saves
    def do_DELETE(self) -> None:
        parts = [p for p in urlparse(self.path).path.split("/") if p]
        if len(parts) != 3 or parts[0] != "api" or parts[1] not in KINDS:
            return self._send_json({"error": "unknown endpoint"}, 404)
        rid = safe_id(parts[2])
        if not rid:
            return self._send_json({"error": "bad id"}, 400)
        path = kind_dir(parts[1]) / f"{rid}.json"

        # A delete needs the same check as a write - removing somebody's
        # character is the most destructive thing a player could do.
        allowed, refusal = self._guard_write(parts[1], rid)
        if not allowed:
            return self._send_json(*refusal)

        with _write_lock:
            together.mend(DATA)
            if not path.exists():
                return self._send_json({"error": "not found"}, 404)
            gone, shown = None, self._rules_shown(parts[1])
            why = self._stays(parts[1], rid, path)
            if why:
                return self._send_json({"error": why}, 403)
            try:
                gone = read_record(path)
                text, when = patiently(path.read_text, "utf-8"), path.stat().st_mtime
                patiently(path.unlink)
                keep_copy(parts[1], rid, text, when)
            except Damaged:
                set_aside(path, damaged_dir())
                text = "{}"
            self._settle_after(parts[1], rid, plain_json(text), None, self._viewer())
        self._rules_told(rid, shown, self._client())
        return self._send_json({"ok": True, "deleted": rid,
                                "rev": bump(parts[1], rid, self._client(),
                                            unseen=parts[1] == "scenes" and not _live_talk(parts[1], gone)
                                            or table.unsaid_fight(parts[1], gone, None))})

    # ---- the change stream ----------------------------------------------
    #
    # Server-Sent Events over the existing HTTP server. ThreadingHTTPServer
    # gives each held connection its own thread, which is fine for a table of
    # six and is why MAX_STREAMS exists - a client stuck in a reconnect loop
    # would otherwise eat the pool.
    #
    # Deliberately short-lived: the stream ends itself after a few minutes and
    # EventSource reconnects on its own. A connection that lives forever is a
    # connection nobody notices leaking.
    STREAM_SECONDS = 240
    HEARTBEAT_SECONDS = 20

    FILE_TYPES = {".html": "text/html", ".htm": "text/html", ".json": "application/json",
                  ".md": "text/markdown", ".markdown": "text/markdown", ".txt": "text/plain"}

    def _send_file(self, path: Path, otherwise: str) -> None:
        """A file as it is on disk. `otherwise` is the type of an unknown ending."""
        if not path.is_file():
            return self._send_json({"error": "not found"}, 404)
        body = path.read_bytes()
        ctype = self.FILE_TYPES.get(path.suffix.lower(), otherwise)
        self.send_response(200)
        self.send_header("Content-Type", ctype if ctype.startswith("audio/") else f"{ctype}; charset=utf-8")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _page_picture(self, book: str, page: str) -> None:
        """The caller has passed _shelf_guard(). The PDF is found in the list of
        books by the name of its folder, never by a path that was sent."""
        if not safe_name(book) or not re.fullmatch(r"[0-9]{1,5}", page):
            return self._send_json({"error": "Which book, and which page?"}, 400)
        digest, entry = next(((h, e) for h, e in read_manifest().get("processed", {}).items()
                              if e.get("outputDir") and Path(e["outputDir"]).name == book), (None, None))
        pdf = entry and (Path(entry["shelfPath"]) if entry.get("shelfPath") else INBOX / str(entry.get("file") or ""))
        homes = [p.resolve() for p in (SHELF, INBOX)]
        if not pdf or pdf.suffix.lower() != ".pdf" or not pdf.is_file() or not any(h in pdf.resolve().parents for h in homes) \
                or (not entry.get("shelfPath") and inbox_hash(pdf) != digest):      # another file may have taken its name
            return self._send_json({"error": "The PDF of this book is not on this computer any more."}, 404)
        tools_on_path()
        import page_picture                                    # noqa: PLC0415
        # Whoever turned on and left is still drawn for. Nobody waits for more than one of them.
        if not _ONE_PICTURE.acquire(timeout=page_picture.PATIENCE + 5):
            return self._send_json({"error": "Another page is being drawn. Try it again in a moment."}, 503)
        try:
            body = page_picture.picture(pdf, int(page))
        except page_picture.NoPicture as exc:
            return self._send_json({"error": str(exc)}, 422)
        finally:
            _ONE_PICTURE.release()
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _give_recordings(self) -> None:
        """The zip is made on the disk: it can be bigger than what fits in memory twice."""
        begun = False
        try:
            with tempfile.TemporaryFile(dir=DATA) as out:
                _, bad = recordings.pack(DATA, out)
                size = out.tell()
                out.seek(0)
                begun = True
                self.send_response(200)
                self.send_header("X-Left-Out", str(len(bad)))
                self.send_header("Content-Type", "application/zip")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                shutil.copyfileobj(out, self.wfile, 1 << 20)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except OSError as exc:
            if begun:                              # an answer now would stand inside the file
                self.close_connection = True
                return None
            return self._send_json({"error": f"The file could not be made: {exc.strerror or type(exc).__name__}."}, 507)

    def _take_recordings(self) -> None:
        """A zip that _give_recordings() made, as the body. Judged by its head first."""
        self.close_connection = True
        allowed, err = self._dm_or_solo("only the DM brings recordings in")
        if not allowed:
            return self._refuse(*err)
        said = (self.headers.get("Content-Length") or "").strip()
        n = int(said) if re.fullmatch(r"[0-9]{1,12}", said) else 0
        if not n or self.headers.get("Transfer-Encoding"):
            return self._refuse({"error": "That file is empty."}, 400)
        if n > recordings.MOST_ALL:
            return self._refuse({"error": "That file is too big. Nothing was added."}, 413)
        if shutil.disk_usage(DATA).free < n + KEEP_FREE:
            return self._refuse({"error": "There is not enough room on the disk. Nothing was added."}, 507)
        put = DATA / f".recordings-{secrets.token_hex(8)}.part"
        try:
            self.connection.settimeout(BOOK_SILENCE)
            left = n
            with put.open("xb") as out:
                while left:
                    piece = self.rfile.read(min(left, 1 << 20))
                    if not piece:
                        return self._send_json({"error": "Only a part of the file arrived. Nothing was added."}, 400)
                    out.write(piece)
                    left -= len(piece)
                    touch()
            out = recordings.unpack(DATA, put)
            bump("sounds")
            return self._send_json({"ok": True, **out})
        except recordings.Refused as why:
            return self._send_json({"error": str(why)}, 400)
        except (TimeoutError, socket.timeout, ConnectionError):
            return None
        except OSError as exc:
            return self._send_json({"error": f"Not all of it was added: {exc.strerror or type(exc).__name__}. The same file again goes on from there."}, 507)
        finally:
            patiently(lambda: put.unlink(missing_ok=True))

    def _stream(self, query) -> None:
        global _streams
        with _stream_lock:
            if _streams >= MAX_STREAMS:
                # Refuse rather than degrade. The client polls instead, which
                # is slower and completely correct.
                return self._send_json(
                    {"error": "too many open streams; poll /api/changes instead"}, 503)
            _streams += 1

        try:
            since = int((query.get("since") or ["0"])[0])
        except ValueError:
            since = 0

        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            # No Content-Length, so the body is delimited by the close. Telling
            # the base class not to reuse this connection keeps it honest.
            self.close_connection = True

            def send(payload: dict) -> None:
                self.wfile.write(
                    f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8"))
                self.wfile.flush()

            client = (query.get("client") or [None])[0]
            rev, items, gap = changes_since(since, (query.get("run") or [None])[0])
            news = self._changes(items, client)
            # A stream has no seat. What it may not name stays uncounted, so
            # that a poll, which has one, asks for it again.
            send({"type": "hello", "run": RUN, "rev": rev if news or gap or not items else since,
                  "gap": gap, "changes": news})

            deadline = time.time() + self.STREAM_SECONDS
            last = rev
            while time.time() < deadline:
                with _rev_wake:
                    # Wake on a write, or on the heartbeat - whichever first.
                    # One made while the last was being sent rang already:
                    # waiting then left a phone up to 20 seconds behind.
                    if _rev == last:
                        _rev_wake.wait(timeout=self.HEARTBEAT_SECONDS)
                    current = _rev
                if current != last:
                    rev, items, gap = changes_since(last)
                    news = self._changes(items, client)
                    # With nothing in it for this reader it would only tell
                    # them that, and when, the DM saved something of their own.
                    if news or gap:
                        send({"type": "change", "run": RUN, "rev": rev, "gap": gap, "changes": news})
                    last = rev
                else:
                    # Somebody is holding this stream open, so they are
                    # very much still here - one request that lasts
                    # minutes would otherwise read as an idle server.
                    touch()
                    # A comment line keeps proxies and idle timeouts happy
                    # without looking like data to the client.
                    self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()

            send({"type": "bye", "rev": last})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # The player closed the tab. Entirely normal; not worth a log line.
            pass
        except Exception as exc:                               # noqa: BLE001
            sys.stderr.write(f"  stream ended: {type(exc).__name__}\n")
        finally:
            with _stream_lock:
                _streams -= 1
        return None

    def _picture(self, kind: str, raw: str) -> None:
        """The picture of a map or a page, for whoever its rule in PLAYER_SEES
        leaves the address to and nobody else.

        A browser keeps it and asks each time whether it still may: the answer
        is a 304 of a few bytes, or a refusal once it has left the table. The
        address names the version for the app's own copy. The seat is in a
        header as always, never in the address, where a log would keep it.
        """
        rid = safe_id(raw)
        if not rid:
            return self._send_json({"error": "bad id"}, 400)
        me = self._viewer()
        if kind == "maps" and me and me.get("role") == "unseated":
            # Said of every map, there or not: its id may be made of the adventure's name.
            return self._send_json({"error": "join the table to see the map"}, 403)
        try:
            rec = read_record(kind_dir(kind) / f"{rid}.json")
            mod, light = self._table(), light_record(kind, rec, rid)
            seen = mod.PLAYER_SEES[kind](light, me) if mod else light
        except FileNotFoundError:
            return self._send_json({"error": "not found"}, 404)
        except FileBusy:
            return self._send_json({"error": "the file is in use, ask again"}, 503)
        except Exception:                                  # noqa: BLE001
            return self._send_json({"error": "unreadable record"}, 500)
        if seen is None:
            return self._send_json({"error": "not found"}, 404)       # as if it were not there
        if not isinstance(seen.get("picture"), dict):
            # That a page has a picture somebody else may see is not said.
            return self._send_json({"error": "not found"}, 404)
        ctype, body = picture_of(rec, PICTURE_FIELD[kind])
        now = light["picture"]["v"]
        same = any(t.strip() == f'"{now}"'
                   for t in (self.headers.get("If-None-Match") or "").split(","))
        self.send_response(304 if same else 200)
        self.send_header("ETag", f'"{now}"')
        self.send_header("Cache-Control", "private, no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
        if same:
            self.end_headers()
            return None
        if ctype in PICTURE_TYPES:
            self.send_header("Content-Type", ctype)
        else:
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", "attachment")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return None

    def _api_get(self, parsed) -> None:
        # Percent-decode each segment. urlparse does not, so a document named
        # "Monster Manual" arrived as "Monster%20Manual" and was rejected by
        # safe_name() - every file with a space in its name was unreachable.
        parts = [unquote(p) for p in parsed.path.split("/") if p]
        # An empty value is an answer here: `cursor=` asks from the beginning.
        query = parse_qs(parsed.query, keep_blank_values=True)
        if "as" in query:
            refusal = self._look_as(query["as"][0])
            if refusal:
                return self._send_json(*refusal)

        # The Story and the copies are what a backup is made of; a hero is
        # refused rather than "not found", which would read as deleted.
        if (parts[:2] in (["api", "events"], ["api", "copies"])
                or (len(parts) > 2 and parts[:2] == ["api", "characters"])) and self._waits():
            return self._send_json(*self.CLOSED)

        # A book is the DM's: whole chapters, the villain's name included.
        if parts[:2] in (["api", "library"], ["api", "drop"], ["api", "shelf"]) \
                or parts[:1] == ["library"]:
            allowed, err = self._shelf_guard()
            if not allowed:
                return self._send_json(*err)

        if parts == ["api", "cast"]:
            return self._cast(query)

        if parts == ["api", "handins"]:
            return self._handins([])
        if len(parts) == 4 and parts[:2] == ["api", "handins"]:
            return self._handins(parts[2:])

        if parts == ["api", "health"]:
            said = {
                "ok": True, "app": "toon-anvil", "version": VERSION,
                "time": now_iso(), "run": RUN,
                # Can other devices reach this run? run.py asks before it
                # tells a DM that the app is already running.
                "lan": self.server.server_address[0] in ("0.0.0.0", ""),
            }
            # The folder is for the check scripts, which make sure of it before
            # they write, and they run here.
            if self._is_local():
                said["dataDir"] = str(DATA)
            # How many people there are and how long the log is: the DM's, or
            # this computer's with no table open. To a player they tell of
            # hidden people and private lines.
            me = self._viewer()
            if me is None or me.get("role") == "dm":
                said["counts"] = {k: len(list(kind_dir(k).glob("*.json"))) for k in sorted(KINDS)}
                said["events"] = EVENT_LOG.stat().st_size if EVENT_LOG.exists() else 0
            return self._send_json(said)

        if parts == ["api", "copies"]:
            allowed, err = self._dm_or_solo("only the DM can see the daily copies")
            if not allowed:
                return self._send_json(*err)
            return self._send_json({"copies": copies_kept(), "days": COPY_DAYS, "story": [day for day, _ in story_copies()]})

        if parts == ["api", "recordings"]:
            allowed, err = self._dm_or_solo("only the DM has the recordings")
            if not allowed:
                return self._send_json(*err)
            return self._send_json(recordings.told(DATA))

        if parts == ["api", "recordings", "file"]:
            allowed, err = self._dm_or_solo("only the DM has the recordings")
            if not allowed:
                return self._send_json(*err)
            return self._give_recordings()

        if parts == ["api", "campaign"]:
            # What belongs to it, in numbers, and how it is now: before a file of it is saved, and before it is deleted.
            allowed, err = self._dm_or_solo("only the DM decides about a campaign")
            if not allowed:
                return self._send_json(*err)
            with _write_lock:
                together.mend(DATA)
                return self._send_json(*self._campaign_held(safe_id((query.get("id") or [""])[0])))

        if parts == ["api", "shelf"]:
            # The whole collection grouped by what each book IS. Deliberately
            # its own route: /api/library triggers the inbox autosplit on
            # every call, and the Deck needs a cheap, side-effect-free poll.
            tools_on_path()
            import shelf as shelf_mod                          # noqa: PLC0415
            cats: dict[str, list] = {c: [] for c in shelf_mod.CATEGORIES}
            for digest, e in read_manifest().get("processed", {}).items():
                if not e.get("category"):
                    continue        # inbox / seeded entries are not shelved
                sp = e.get("shelfPath")
                # The manifest's written counts are a snapshot from the drop.
                # The extraction dir's _report.json is the source of truth -
                # a re-extraction (better splitter, CLI re-run) updates it,
                # and the Deck must report what the book yields NOW.
                written = e.get("written", {})
                adventure = places = False
                out_dir = e.get("outputDir")
                if out_dir:
                    rep_fp = Path(out_dir) / "_report.json"
                    try:
                        if rep_fp.is_file():
                            report = json.loads(rep_fp.read_text(encoding="utf-8"))
                            written = report.get("written", written)
                            adventure, places = bool(report.get("adventure")), bool(report.get("places"))
                    except (OSError, ValueError):
                        pass
                cats.setdefault(e["category"], []).append({
                    "name": e.get("file"), "hash": digest,
                    "slug": shelf_mod.folder_name(e),
                    "document": Path(out_dir).name if out_dir else None,
                    "category": e["category"],
                    "confidence": e.get("confidence"),
                    "evidence": e.get("evidence", []),
                    "written": written, "adventure": adventure, "places": places,
                    "pages": e.get("pages"),
                    "origin": e.get("origin"),
                    "present": bool(sp and Path(sp).exists()),
                    "extractedOk": bool(e.get("outputDir")) and not e.get("error"),
                    "error": e.get("error"),
                    "say": e.get("say"), "why": e.get("why"),
                    "at": e.get("at"),
                })
            for rows in cats.values():
                rows.sort(key=lambda r: (r.get("name") or "").lower())
            return self._send_json({"shelfDir": str(SHELF), "categories": cats})

        if parts == ["api", "shelf", "reading"]:
            # What is being read now: hash, name, pages done, seconds. `upload`
            # is the name a page gave its sending. `most` and `room`, the bytes
            # a book may have and the bytes the disk has for it, are asked before one.
            allowed, err = self._shelf_guard()
            if not allowed:
                return self._send_json(*err)
            tools_on_path()
            import pdf_guard                                   # noqa: PLC0415
            now, sent = pdf_guard.reading(), dict(_shelving)
            seen = {r["hash"] for r in now}
            now += [{"hash": d, "name": "", "page": 0, "seconds": 0} for d in sent if d not in seen]
            return self._send_json({"reading": [{**r, **({"upload": sent[r["hash"]]} if r["hash"] in sent else {})} for r in now],
                                    "most": MAX_BOOK_BYTES, "room": room_for_books()})

        if len(parts) == 4 and parts[:3] == ["api", "shelf", "book"]:
            # What came of a reading, for a page that was not there at its end.
            entry = read_manifest().get("processed", {}).get(parts[3])
            if not entry or parts[3] in _shelving:
                return self._send_json({"error": "That book is not in the library."}, 404)
            return self._send_json(book_answer(entry, parts[3]))

        if parts == ["api", "shelf", "page"]:
            # A page of the DM's own book as a picture, to draw its map again after it.
            return self._page_picture((query.get("book") or [""])[0], (query.get("page") or [""])[0])

        if len(parts) == 4 and parts[:3] == ["api", "shelf", "words"]:
            return self._send_json(*pictures_now(parts[3], "look" in parse_qs(parsed.query, keep_blank_values=True)))

        if len(parts) == 4 and parts[:3] == ["api", "shelf", "sections"]:
            # A shelved book in reading order, ready for the Deck's review
            # rows. Statblock kinds stay out unless ?all=1 - they surface
            # one-by-one in the workshop, not as a thousand-row ingest.
            slug = unquote(parts[3])
            if not safe_name(slug):
                return self._send_json({"error": "bad document name"}, 400)
            tools_on_path()
            import shelf as shelf_mod                          # noqa: PLC0415
            include_all = (parse_qs(parsed.query).get("all") or ["0"])[0] == "1"
            shelf_mod.refresh_folder(slug, _shelf_paths(), INBOX)
            rows = shelf_mod.sections_for(slug, include_all=include_all, paths=_shelf_paths())
            return self._send_json({"slug": slug, "total": len(rows),
                                    "sections": rows})

        if parts == ["api", "library"] or parts == ["api", "drop"]:
            # One structured view of everything the app can see, grouped by
            # where it came from. The old flat list mixed 118 generated files
            # in with the corpus and whatever the user had dropped.
            read_inbox()
            just_split, news = split_since((parse_qs(parsed.query).get("news") or [""])[0])

            tools_on_path()
            import pdf_guard                                   # noqa: PLC0415
            known = read_manifest().get("processed", {})
            inbox_files = []
            if INBOX.exists():
                for p in sorted(INBOX.iterdir()):
                    if not p.is_file() or p.suffix.lower() not in DROP_SUFFIXES:
                        continue
                    # Our own instructions are not homebrew. Listing README.txt
                    # with an Analyse button next to it is noise, and it hides
                    # the empty state that offers the shipped example.
                    if p.name.lower() in ("readme.txt", "readme.md"):
                        continue
                    inbox_files.append({
                        "name": p.name, "size": p.stat().st_size,
                        "kind": p.suffix.lower().lstrip("."),
                        "url": f"/library/inbox/{p.name}",
                    })
                    if p.suffix.lower() == ".pdf":
                        digest = inbox_hash(p)
                        e = known.get(digest) or {}
                        inbox_files[-1].update(hash=digest, say=e.get("say"), why=e.get("why"))

            # Which shelf category (if any) each extraction belongs to, so the
            # workshop can badge a document without a second request.
            tools_on_path()
            import leftovers                                   # noqa: PLC0415
            import shelf as shelf_mod                          # noqa: PLC0415
            cat_by_doc, copies, made_of, stuck = {}, {}, {}, []
            all_books = read_manifest().get("processed", {})
            # Books whose PDF is still here, so that they can be read again.
            kept = set()
            for digest, e in all_books.items():
                if e.get("error") and e.get("say") and not e.get("outputDir") and e.get("why") != "unfinished":
                    stuck.append({"hash": digest, "name": e.get("file"), "say": e["say"], "why": e.get("why"), "origin": e.get("origin")})
                if e.get("wordsCopy") in all_books and e.get("outputDir"):
                    copies[Path(e["outputDir"]).name] = e["wordsCopy"]
                if e.get("wordsOf") and e.get("outputDir"):
                    made_of[Path(e["outputDir"]).name] = e["wordsOf"]
                if e.get("outputDir") and (Path(e["shelfPath"]).exists() if e.get("shelfPath")
                                           else (INBOX / e.get("file", "")).is_file()):
                    kept.add(Path(e["outputDir"]).name)
                if e.get("category") and e.get("outputDir"):
                    cat_by_doc[Path(e["outputDir"]).name] = e["category"]

            documents = []
            if EXTRACTED.exists():
                for d in sorted(EXTRACTED.iterdir()):
                    if not d.is_dir():
                        continue
                    report = {}
                    rp = d / "_report.json"
                    if rp.exists():
                        try:
                            report = json.loads(rp.read_text(encoding="utf-8"))
                        except ValueError:
                            report = {}
                    contents = {}
                    for f in sorted(d.glob("*.json")):
                        if f.name.startswith("_"):
                            continue
                        try:
                            items = json.loads(f.read_text(encoding="utf-8"))
                            contents[f.stem] = len(items) if isinstance(items, list) else 1
                        except ValueError:
                            contents[f.stem] = 0
                    # Monsters, items and spells alongside subclasses. Only a
                    # title and a size go in the listing; the text is fetched
                    # when something is actually opened, so a 258-page archive
                    # does not arrive with every page listing.
                    other = {}
                    for kind in ("monster", "magic_item", "spell", "feat", "species", "background", "equipment", "rule", "class", "class_options", "unclassified"):
                        f = d / f"{kind}.json"
                        if not f.exists():
                            continue
                        try:
                            rows = json.loads(f.read_text(encoding="utf-8"))
                        except ValueError:
                            continue
                        if isinstance(rows, list) and rows:
                            # What a part that no list took looks like, and one that reads like another kind than it is filed as: a guess, for the DM to say yes or no to.
                            looks = leftovers.looks(f, rows, kind)
                            other[kind] = [
                                {"title": r.get("title") or "(untitled)",
                                 "chars": len(r.get("text") or ""),
                                 "confidence": r.get("confidence"),
                                 "page": r.get("page"),
                                 # Whose spell the book says it is: the page counts those that are nobody's.
                                 **({"classes": r["record"].get("classes") or []} if kind == "spell" and isinstance(r.get("record"), dict) else {}),
                                 **(like if isinstance(like, dict) else {"looks": like} if like else {})}
                                for r, like in zip(rows, looks)
                            ]

                    seen = shelf_mod.found_in({"outputDir": str(d)})
                    documents.append({
                        **{k: seen[k] for k in ("say", "why", "scanned", "ocr", "kinds", "adventure", "places", "sameAs")},
                        "hash": report.get("hash"),
                        "stale": report.get("splitter", 0) < shelf_mod.VERSION and d.name in kept,
                        "gone": 0 < report.get("splitter", 0) < shelf_mod.VERSION and d.name not in kept,
                        "document": d.name,
                        "source": report.get("file", d.name),
                        "pages": report.get("pages"),
                        "category": cat_by_doc.get(d.name),
                        "wordsOf": made_of.get(d.name),
                        "wordsCopy": copies.get(d.name),       # its pages were pictures, and this one has the words
                        "contents": contents,
                        "subclasses": seen["subclasses"],
                        "other": other,
                        "added": adding.last(d),               # what came of "Add all to the library"
                        "url": f"/library/extracted/{d.name}",
                    })

            corpus_files = []
            for base in (CORPUS, DATA / "corpus"):
                if not base.exists():
                    continue
                for p in sorted(base.glob("*.json")):
                    if p.name.startswith("_"):
                        continue
                    corpus_files.append({
                        "name": p.name, "size": p.stat().st_size, "kind": "json",
                        "url": f"/library/corpus/{p.name}",
                    })
                break

            return self._send_json({
                "inboxDir": str(INBOX),
                "libraryDir": str(LIBRARY),
                "accepts": sorted(DROP_SUFFIXES),
                "inbox": inbox_files,
                "documents": documents,
                "unread": stuck,          # on the shelf, and nothing came of them
                "corpus": corpus_files,
                "justSplit": just_split,
                "news": news,              # sent back as ?news= it asks for what came after
                "reading": pdf_guard.reading(),
                # Kept so older callers keep working during the transition.
                "files": (
                    [{**f, "origin": "inbox"} for f in inbox_files]
                    + [{**f, "origin": "corpus"} for f in corpus_files]
                ),
            })

        if parts == ["api", "changes"]:
            # The polling half. Always available, never blocks, and the answer
            # a client falls back to when a held stream drops.
            try:
                since = int((query.get("since") or ["0"])[0])
            except ValueError:
                since = 0
            rev, items, gap = changes_since(since, (query.get("run") or [None])[0])
            return self._send_json({"run": RUN, "rev": rev,
                                    "gap": gap,
                                    "changes": self._changes(items, (query.get("client") or [None])[0])})

        if parts == ["api", "stream"]:
            return self._stream(query)

        if parts == ["api", "table"]:
            mod = self._table()
            if mod is None:
                return self._send_json({"open": False, "me": None, "profiles": []})
            out = mod.status(self._token(), self._as)
            if not out["open"] and self._waits():
                # Not `open: false`: that is what solo play looks like, and a
                # phone that reads it offers its owner the DM's seat.
                return self._send_json({"waiting": True, "me": None, "profiles": []})
            # The code goes to the machine running the server, or to whoever
            # holds the DM token: the DM who opened the table at the desk and
            # then sat on the couch with a laptop is still the DM. Players
            # never see it - status() itself never embeds it, this branch
            # adds it only for the trusted seat.
            me = out.get("me") or {}
            if out["open"] and (self._is_local() or me.get("role") == "dm"):
                out["code"] = mod.read().get("code")
                # Where players can actually reach this table, computed from
                # the socket the server bound - not from what run.py intended.
                # If 7801 was busy and we drifted to 7802, this says 7802.
                bhost, bport = self.server.server_address[:2]
                if bhost in ("0.0.0.0", ""):
                    lan = _lan_ip()
                    out["addresses"] = ([f"http://127.0.0.1:{bport}"]
                                        + ([f"http://{lan}:{bport}"] if lan
                                           else []))
                    out["lanHint"] = True
                else:
                    out["addresses"] = [f"http://{bhost}:{bport}"]
                    out["lanHint"] = False
            return self._send_json(out)

        if parts[:2] == ["api", "sounds"] and len(parts) in (2, 3):
            # The DM's own sounds. Everybody with a seat hears them, and only
            # the DM reads how they were made.
            me = self._viewer()
            if me is not None and me.get("role") == "unseated":
                return self._send_json({"error": "join the table first"}, 401)
            tools_on_path()
            import soundpack                               # noqa: PLC0415
            if len(parts) == 2:
                return self._send_json({"sounds": soundpack.listing(
                    DATA / "sounds", whole=me is None or me.get("role") == "dm")})
            path = soundpack.find(DATA / "sounds", parts[2].removesuffix(".mp3")) if parts[2].endswith(".mp3") else None
            if path is None:
                return self._send_json({"error": "not found"}, 404)
            return self._send_file(path, "audio/mpeg")

        if parts[:2] == ["api", "lines"] and len(parts) in (2, 3):
            # The DM's spoken lines. No player reads what a foe may say yet.
            allowed, err = self._dm_or_solo("only the DM has the spoken lines")
            if not allowed:
                return self._send_json(*err)
            tools_on_path()
            import voicelines                              # noqa: PLC0415
            folder = DATA / "lines"
            if len(parts) == 2:
                return self._send_json({"made": voicelines.listing(folder)})
            if parts == ["api", "lines", "desk"]:
                try:
                    return self._send_json(voicelines.connectors.without_keys(voicelines.desk(folder)))
                except voicelines.Refused as why:
                    return self._send_json(voicelines.connectors.without_keys({"error": str(why)}), 502)
            path = voicelines.find(folder, parts[2].removesuffix(".mp3")) if parts[2].endswith(".mp3") else None
            if path is None:
                return self._send_json({"error": "not found"}, 404)
            return self._send_file(path, "audio/mpeg")

        if parts[:2] == ["api", "studio"] and len(parts) in (3, 4):
            # The recordings of one campaign. A scene that was not played yet is in them.
            allowed, err = self._dm_or_solo("only the DM has what is made for a campaign")
            if not allowed:
                return self._send_json(*err)
            tools_on_path()
            import studio                                  # noqa: PLC0415
            try:
                where = studio.folder(DATA, parts[2])
            except studio.Refused as why:
                return self._send_json({"error": str(why)}, 404)
            if len(parts) == 3:
                return self._send_json({"made": studio.listing(where), "plan": studio.plan(where)})
            path = studio.find(where, parts[3].removesuffix(".mp3")) if parts[3].endswith(".mp3") else None
            if path is None:
                return self._send_json({"error": "not found"}, 404)
            return self._send_file(path, "audio/mpeg")

        if parts == ["api", "spoken"]:
            # Is whisper.cpp running here? The DM's to know, as the notes are the DM's.
            allowed, err = self._dm_or_solo("only the DM has notes written down")
            if not allowed:
                return self._send_json(*err)
            tools_on_path()
            import spoken                                  # noqa: PLC0415
            return self._send_json(spoken.found(fresh=parse_qs(urlparse(self.path).query).get("fresh", ["0"])[0] == "1"))

        if parts == ["api", "providers"]:
            # Reports only WHETHER each connector is configured - never a key's
            # value, so this is safe for the browser to hold and display.
            try:
                tools_on_path()
                import connectors                          # noqa: PLC0415
                # ?fresh=1 is the Settings screen's "Check again": re-probe the
                # local services instead of reading a recent answer. Every
                # other caller takes the cached one, which is what keeps this
                # endpoint off the critical path of both the screen and of
                # every model call that has to pick a provider.
                asked = parse_qs(urlparse(self.path).query)
                fresh = asked.get("fresh", ["0"])[0]
                said = connectors.describe(fresh=fresh not in ("0", "", "false"),
                                           letters=int(_clamp(asked.get("letters", ["0"])[0], 0, 10**7, 0)),
                                           seconds=_clamp(asked.get("seconds", ["4"])[0], 0.5, 30, 4),
                                           rung=asked.get("rung", [None])[0])
                why = self._no_keys(writing=False)
                # Whether THIS reader may add a key, and if not, why.
                said["keys"] = {"mayChange": why is None, "why": why}
                me = self._viewer()
                if me is not None and me.get("role") != "dm":
                    for name in ("jobs", "willDo", "tries", "recapAway", "booksAway", "ollamaElsewhere", "rungs"):
                        said.pop(name, None)
                    for cap in said["capabilities"]:
                        cap.pop("readyProviders", None)     # it names who was chosen for the pictures
                return self._send_json(said)
            except Exception as exc:                       # noqa: BLE001
                return self._send_json({
                    "available": False,
                    "reason": f"connectors unavailable: {type(exc).__name__}",
                    "providers": {},
                })

        if parts == ["api", "lot"]:
            # How far it is, and what came: the DM's alone, like all that a model writes.
            refusal = self._may_spend()
            if refusal:
                return self._send_json(*refusal)
            tools_on_path()
            import lots                                    # noqa: PLC0415
            import overnight                               # noqa: PLC0415
            return self._send_json({**lots.state(), **overnight.state()})

        if parts == ["api", "models"]:
            # Asked with the DM's key, for whoever may choose.
            why = self._no_keys(writing=False)
            if why:
                return self._send_json({"error": why}, 403)
            import connectors                              # noqa: PLC0415
            service = query.get("service", [""])[0]
            out = connectors.without_keys(
                connectors.models_on_rung(query["rung"][0], service) if "rung" in query
                else connectors.models_for(query.get("job", [""])[0], service))
            return self._send_json(out, 200 if out.get("ok") else 502)

        if parts == ["api", "spend"]:
            # What the connectors have actually cost. Read-only and local-ish
            # by nature: it carries no key, only counts and totals, and a
            # player seeing the DM's spend is not a secret worth defending.
            try:
                tools_on_path()
                import spend                               # noqa: PLC0415
                said = spend.summary()
                me = self._viewer()
                if me is not None and me.get("role") != "dm":
                    said.pop("limits", None)               # the DM's own to know
                    said.pop("overnight", None)
                return self._send_json(said)
            except Exception as exc:                       # noqa: BLE001
                return self._send_json({
                    "calls": 0, "cents": 0,
                    "reason": f"ledger unavailable: {type(exc).__name__}",
                })

        if parts == ["api", "appgym"]:
            # Graded runs of the application gym, newest last. Append-only so
            # the loop can be graphed over time; a run that regressed must stay
            # visible rather than being overwritten by the next green one.
            gp = DATA / "appgym.jsonl"
            if not gp.exists():
                return self._send_json([])
            rows = []
            for line in gp.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
            return self._send_json(rows[-200:])

        if parts == ["api", "vectors"]:
            vp = LIBRARY / "_vectors.json"
            if not vp.exists():
                return self._send_json({"error": "no vectors yet"}, 404)
            try:
                return self._send_json(plain_json(vp.read_text(encoding="utf-8")))
            except ValueError:
                return self._send_json({"error": "the vectors file is damaged"}, 500)

        if len(parts) == 4 and parts[0] == "library" and parts[1] == "extracted":
            doc, name = parts[2], parts[3]
            if not safe_name(doc) or not safe_name(name):
                return self._send_json({"error": "bad path"}, 400)
            tools_on_path()
            import shelf as shelf_mod                          # noqa: PLC0415
            shelf_mod.refresh_folder(doc, _shelf_paths(), INBOX)
            path = EXTRACTED / doc / name
            if not path.exists():
                return self._send_json({"error": "not found"}, 404)
            try:
                return self._send_json(plain_json(path.read_text(encoding="utf-8")))
            except ValueError:
                return self._send_json({"error": "unreadable record"}, 500)

        if len(parts) == 3 and parts[0] == "library":
            origin, name = parts[1], parts[2]
            bases = {"inbox": INBOX, "corpus": CORPUS if CORPUS.exists() else DATA / "corpus"}
            base = bases.get(origin)
            if base is None or not safe_name(name):
                return self._send_json({"error": "bad path"}, 400)
            path = base / name
            if not path.exists():
                return self._send_json({"error": "not found"}, 404)

            # PDFs are extracted to text server-side: pypdf is Python-only, and
            # keeping one extraction path means the browser only ever deals in
            # text. The response says it was extracted so the UI can warn.
            if path.suffix.lower() == ".pdf":
                text, err = extract_pdf_text(path)
                return self._send_json({
                    "name": name, "kind": "pdf", "extracted": True,
                    "text": text, "error": err,
                    "warning": "PDF text extraction loses column order and "
                               "formatting markers; check the parsed features.",
                })

            return self._send_file(path, "application/octet-stream")

        if parts == ["api", "examples"]:
            # Shipped with the repo, Apache 2.0 licensed. This is what a first-time
            # user presses when their inbox is empty, so it must always exist.
            found = []
            for p in sorted(EXAMPLES.glob("*.*")):
                if p.suffix.lower() in (".html", ".htm", ".md", ".json", ".txt"):
                    found.append({"name": p.name, "size": p.stat().st_size,
                                  "url": f"/examples/{p.name}"})
            return self._send_json({"files": found})      # no folder: a phone may ask too

        if len(parts) == 2 and parts[0] == "examples":
            name = parts[1]
            if "/" in name or "\\" in name or ".." in name:
                return self._send_json({"error": "bad name"}, 400)
            return self._send_file(EXAMPLES / name, "text/plain")

        if parts == ["api", "samples"]:
            # The user's hand-written homebrew pages live beside this project.
            # Listing them lets Homebrew mode offer one-click import instead of
            # making them hunt through a file picker every time.
            #
            # Loopback only. This is the one route that reaches OUTSIDE the
            # project, and under --lan it was handing every phone on the wifi
            # a directory listing of the folder holding the app - then serving
            # any .html in it whole. Reading the DM's drafts off their own
            # disk is a this-machine action; a player's phone has no business
            # in it, and a table being open does not change that.
            if not self._is_local():
                return self._send_json({"error": "that folder is only "
                                        "readable on the DM's own machine"}, 403)
            found = []
            for p in sorted(ROOT.parent.glob("*.htm*")):
                found.append({"name": p.name, "size": p.stat().st_size,
                              "url": f"/samples/{p.name}"})
            return self._send_json({"dir": str(ROOT.parent), "files": found})

        if len(parts) == 2 and parts[0] == "samples":
            # Same rule as the listing above: the folder beside the project
            # is the DM's own, and only reachable from the DM's own machine.
            if not self._is_local():
                return self._send_json({"error": "that folder is only "
                                        "readable on the DM's own machine"}, 403)
            name = parts[1]
            if "/" in name or "\\" in name or ".." in name or not name.endswith((".html", ".htm")):
                return self._send_json({"error": "bad name"}, 400)
            return self._send_file(ROOT.parent / name, "text/html")

        if parts == ["api", "events"]:
            # ?character= ?campaign= ?type=a,b   as they say; `type` takes a list
            # ?session=s-1a2b                    one night, by its sessionId
            # ?since=2026-03-01T19:00:00Z        from that time on, by the
            #     event's own `ts`; an event without a readable one is left out
            # ?limit=N   the newest N that match, 2000 unless given, 0 for all
            # ?cursor=   only what is new since the last answer, and then the
            #     reply is {events, cursor, reset} instead of a plain list. The
            #     filters above choose from it; `limit` does not apply.
            # ?own=<hero>   with no table open: that hero's own lines too, the
            #     ones marked "only me". A seated player has theirs unasked.
            # ?own=*        every line as it was written, for a backup. The
            #     DM's, or this computer's with no table open.
            # Filters only ever take away. What a seat may read is decided
            # after them, on every one of these answers.
            want_char = (query.get("character") or [None])[0]
            want_campaign = (query.get("campaign") or [None])[0]
            want_session = (query.get("session") or [None])[0]
            types = tuple(t for t in (query.get("type") or [""])[0].split(",") if t)    # a line's may be a list
            since = (query.get("since") or [""])[0].replace(" ", "+")   # + in a URL
            if since:
                since = moment(since)
                if since is None:
                    return self._send_json({"error": "since is a time like "
                                            "2026-03-01T19:00:00Z"}, 400)

            me, mod = self._viewer(), self._table()
            own = (query.get("own") or [""])[0]
            if me is not None and not (own == "*" and me.get("role") == "dm"):
                own = ""
            changed, moves = readers_changed(mod) if mod else ({}, 0)
            whole = me is None or me.get("role") == "dm"
            held: Counter = Counter()
            seen: dict = {}
            notes = list(_readers["notes"]) if mod else []
            standing, fallen = mod.notes_standing(notes, me, page_now) if notes else (set(), [])

            def want(ev: dict) -> bool:
                try:
                    return theirs(ev)
                except Exception:                          # noqa: BLE001
                    if whole:
                        raise
                    return False       # an odd line, from a backup: left out, and the rest is read

            def theirs(ev: dict) -> bool:
                # Who reads a line is asked here and not afterwards, so that a
                # limit counts what this reader may read. Coming up short of it
                # would say that something was left out.
                if not chosen(ev):
                    return False
                if mod is not None and own != "*" and ev.get("type") == mod.NOTE_SHOWN:
                    return mod.line_key(ev, ev) in standing
                if self._as and mod.readers_of(ev, changed) == "me":
                    return False
                if mod is None or mod.may_read_line(ev, me, changed, own):
                    return mod is None or mod.event_is_there(ev, me, seen)
                if whole and ev.get("type") != mod.READERS_CHANGED:
                    held[str(ev.get("campaignId") or "")] += 1
                return False

            def told(events: list[dict]) -> list[dict]:
                if own != "*":
                    events = [dict(ev, **{"for": changed[mod.line_key(ev, ev)]})
                              if ev.get("type") in mod.HAS_READERS
                              and mod.line_key(ev, ev) in changed else ev
                              for ev in events] if changed else events
                events = mod.redact_events(events, me)
                if me and me.get("role") == "unseated":
                    return [mod.unnamed(ev) for ev in events]
                # Who looks as a player is the DM, and a word is for the player.
                return [mod.closed_word(ev) for ev in events] if self._as else events

            def chosen(ev: dict) -> bool:
                if mod and ev.get("type") in mod.ASIDES and not types and own != "*":
                    return False
                return ((not types or ev.get("type") in types)
                        and (not want_char or ev.get("characterId") == want_char)
                        and (not want_campaign or ev.get("campaignId") == want_campaign)
                        and (not want_session or ev.get("sessionId") == want_session)
                        and (not since or (moment(ev.get("ts")) or "") >= since))

            if "cursor" in query:
                key = "all" if whole else f"{me.get('role')}-{me.get('id')}"
                # What this reader may read is another log once a hero is
                # claimed, or once somebody changes who reads an old line.
                # And so it is once something they were told is taken back.
                # And once a rule of the table is shown or hidden.
                mine = json.dumps([own, moves, [] if whole else me.get("characterIds"), fallen, bool(self._as),
                                   [] if whole or not mod else mod.rules_in_sight()])
                key += "-" + hashlib.sha256(mine.encode()).hexdigest()[:12]
                # A restore puts files in front of the ones a cursor counts.
                key += f"+{len(list(DATA.glob('events-*-restored-*.jsonl')))}"
                found, place, fresh = events_after(query["cursor"][0], key, types)
                found = [ev for ev in found if want(ev)]
                out = {"events": told(found) if mod else found, "cursor": place, "reset": fresh}
                if whole:
                    # Lines somebody kept to themselves, by campaign. The DM's
                    # Story says how many there are, and nothing about them.
                    out["held"] = dict(held)
                return self._send_json(out)
            try:
                limit = int((query.get("limit") or ["2000"])[0])
            except ValueError:
                limit = 2000

            out = read_events(want, limit, types)
            # The kind routes have redacted since the beginning. This one
            # never did, and it sits ABOVE them in the dispatch, so it was
            # never going to inherit it - which is how a secret clock's
            # label reached every player's Chronicle. Which lines there are is
            # asked in `want`, before the limit; this is what is in them.
            return self._send_json(told(out) if mod else out)

        if len(parts) == 4 and parts[0] == "api" and parts[1] in PICTURE_FIELD and parts[3] == "picture":
            return self._picture(parts[1], parts[2])

        if len(parts) >= 2 and parts[0] == "api" and parts[1] in KINDS:
            d, mod = kind_dir(parts[1]), self._table()
            me = self._viewer()
            # One rule for the list and the single record, because the list
            # was missed once and the leak was silent. A kind with no rule is
            # nobody's to read, the DM included, so that it is noticed.
            fn = mod.rule_for(parts[1]) if mod else None
            if fn is None and (mod or me is not None):
                return self._send_json({"error": "nothing says who may read that"}, 403)
            if fn is None or fn == mod.OPEN:
                fn = self._reads

            stranger = bool(mod and me and me.get("role") == "unseated")
            light = query.get("light") == ["1"]
            read = read_page if parts[1] == "pages" else read_record
            if query.get("whole") == ["1"] and (me is None or me.get("role") == "dm"):
                read = read_record                     # for a backup: pictures and all
            if parts[1] == "maps" and (light or len(parts) > 2):
                read = read_map

            def shown(path: Path) -> dict:
                """The record as this reader may see it. One that cannot be
                read, or whose insides are not what they should be, is one
                damaged entry and never the end of the whole list. One that is
                not for this reader is not there, and nor is a damaged one
                that might not be."""
                if len(parts) > 2 and mod and parts[1] in mod.HIDES_WHOLE \
                        and mod.hidden_from(me, parts[1], mod.what_decides(path)):
                    # From memory: a big one, read to be refused, took longer
                    # than one that is not there.
                    raise FileNotFoundError(path.name)
                try:
                    rec = read(path)
                    if parts[1] in ("campaigns", "rule-counts") and isinstance(rec, dict):
                        rec = {**rec, "id": path.stem}     # what is secret in it goes by its file's name
                    try:
                        out = fn(rec, me)
                    except Exception as err:               # noqa: BLE001
                        raise Damaged(path.name) from err
                except Damaged:
                    if mod and mod.hidden_from(me, parts[1], None):
                        raise FileNotFoundError(path.name) from None
                    raise
                if out is None:
                    raise FileNotFoundError(path.name)
                return mod.unnamed(out) if stranger else out

            if len(parts) == 2:
                records = []
                if parts[1] == "characters" and self._waits():
                    return self._send_json(records)
                files = sorted(d.glob("*.json"))
                if parts[1] == "maps" and mod:
                    files.sort(key=mod.map_place)
                for p in files:
                    try:
                        rec = shown(p)
                        records.append(list_map(rec) if light and parts[1] == "maps" else rec)
                    except FileNotFoundError:
                        continue                           # deleted this moment
                    except (Damaged, OSError):
                        # One that is in use cannot be asked whether it is this reader's.
                        if mod and mod.hidden_from(me, parts[1], None):
                            continue
                        # The file of a campaign is named after it, and that is for the table.
                        rid, name = ("the-adventure", "The adventure") if stranger and parts[1] == "campaigns" else (p.stem, p.stem)
                        records.append({"id": rid, "name": f"{name} (damaged file)", "_error": "unreadable"})
                if parts[1] == "pages" and query.get("tonight") == ["1"]:
                    # Pinned by the DM. No player is sent that word, so a
                    # player who asks has none.
                    records = [r for r in records if r.get("tonight") is True or any(
                        isinstance(p, dict) and p.get("tonight") is True
                        for p in (r["parts"] if isinstance(r.get("parts"), list) else []))]
                if parts[1] == "pages" and mod and light:
                    records = [{k: r[k] for k in (*mod.PAGE_LIGHT, "_error") if k in r}
                               for r in records]
                if parts[1] == "pages" and query.get("kind"):
                    records = [r for r in records if r.get("kind") == query["kind"][0]]
                return self._send_json(records)
            rid = safe_id(parts[2])
            if not rid:
                return self._send_json({"error": "bad id"}, 400)
            try:
                return self._send_json(shown(d / f"{rid}.json"))
            except FileNotFoundError:
                return self._send_json({"error": "not found"}, 404)
            except Damaged:
                return self._send_json({"error": "unreadable record"}, 500)
            except FileBusy:
                return self._send_json({"error": "the file is in use, ask again"}, 503)

        return self._send_json({"error": "unknown endpoint"}, 404)


def _lan_ip() -> str | None:
    """This machine's address on the local network, or None if unknowable.

    The UDP connect sends nothing; it asks the routing table which interface
    faces the network - the only reliable way to get the address a player
    should type.
    """
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("10.255.255.255", 1))
        ip = probe.getsockname()[0]
        probe.close()
        return ip
    except OSError:
        return None


def _players_seated() -> bool:
    """Is anyone actually at a table? Never strand a live session."""
    try:
        tools_on_path()
        import table as table_mod                              # noqa: PLC0415
        data = table_mod.read()
        if not data.get("open"):
            return False
        return any(p.get("role") == "player"
                   for p in (data.get("profiles") or {}).values())
    except Exception:                                          # noqa: BLE001
        # If we cannot tell, assume somebody IS there. Wrongly staying up
        # costs a stray process; wrongly exiting ends five people's game.
        return True


def _should_stop(quiet: float, seconds: float,
                 seated: bool, ceiling: float) -> bool:
    """Has the app gone? Pure, so the rule can be read instead of timed.

    `quiet` is how long since any real request. A seated table buys a longer
    grace than an empty one - but not an unlimited one, because "seated" is
    read off disk and can outlive the session that wrote it.
    """
    if quiet < seconds:
        return False
    return (not seated) or quiet >= ceiling


IDLE_NAP = 5


def _ceiling(seconds: float) -> float:
    """The longest silence a seated table is given."""
    return max(seconds * 15, 1800)


def _overslept(nap: float) -> bool:
    """Did the clock jump while the watchdog slept?

    A laptop shut for dinner wakes with 45 minutes on its clock that nobody
    could have used, and the phones have not had a second to ask for anything
    yet. A clock that is set by hand does the same, in either direction.
    """
    return nap < 0 or nap > IDLE_NAP * 4


def _idle_watch(srv, seconds: float) -> None:
    """Stop when the app has gone, so the server does not outlive it.

    Starting the server and starting the app are one act now, and stopping
    should be too: close the tab and this should not still be holding a
    port an hour later. Two guards keep that from becoming a foot-gun:

      - the app polls while any tab is open, so "idle" really does mean
        nobody is looking;
      - a table with players seated does not idle out on the usual timer,
        because the DM closing their own tab must not end everyone else's
        session, and a phone with its screen locked stops polling.

    That second guard used to have no upper bound, which is how the server
    came to outlive the app anyway: `open` lives in data/table.json and stays
    true until a table is explicitly closed, so one session where a player
    joined and nobody pressed the button left EVERY later run unable to stop
    itself. The unreadable case does the same, because it answers "assume
    somebody is there". So the guard now expires: half an hour of complete
    silence means nobody is on a break, they have gone home.
    """
    ceiling = _ceiling(seconds)
    while True:
        lay_down = time.time()
        time.sleep(IDLE_NAP)
        if _overslept(time.time() - lay_down):
            touch()               # everybody gets the full time again
            continue
        quiet = time.time() - LAST_SEEN
        if not _should_stop(quiet, seconds, _players_seated(), ceiling):
            continue
        import pdf_guard                                       # noqa: PLC0415
        if pdf_guard.reading():
            touch()               # a book is being read for somebody who left the page
            continue
        print()
        why = (f"no browser for {quiet:.0f}s"
               if quiet < ceiling
               else f"nothing at all for {quiet:.0f}s, seated or not")
        print(f"{why} - stopping")
        threading.Thread(target=srv.shutdown, daemon=True).start()
        return


def finish_acts() -> None:
    """What was under way when the server was stopped last time."""
    # All of the log and not its end: an act that has to wait is ended later,
    # and by then the Story has gone on.
    if together.finish_all(DATA, append_events, lambda i: bool(read_events(lambda ev: ev.get("id") == i, 1))):
        sys.stderr.write("  an unfinished change waits: a file is in use, or the disk is full\n")


def main() -> int:
    ap = argparse.ArgumentParser(description="Toon Anvil server")
    ap.add_argument("--port", type=int, default=7801)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--exit-when-idle", type=float, default=0,
                    metavar="SECONDS",
                    help="stop once no browser has called for this long "
                         "and no players are seated. 0 never exits.")
    ap.add_argument("--solo-lan", action="store_true",
                    help="let another device use everything here with no table open, "
                         "for one person with a second device")
    args = ap.parse_args()
    global SOLO_LAN                                            # noqa: PLW0603
    SOLO_LAN = args.solo_lan

    if not APP.exists():
        print(f"missing {APP}", file=sys.stderr)
        return 1
    DATA.mkdir(parents=True, exist_ok=True)
    for k in KINDS:
        kind_dir(k)
    INBOX.mkdir(parents=True, exist_ok=True)
    LIBRARY.mkdir(parents=True, exist_ok=True)
    EXTRACTED.mkdir(parents=True, exist_ok=True)

    readme = INBOX / "README.txt"
    if not readme.exists():
        readme.write_text(
            "PUT YOUR HOMEBREW FILES IN THIS FOLDER.\n"
            "Nothing else writes here, so it stays yours.\n\n"
            "Accepted: .pdf .html .htm .md .markdown .json .txt\n\n"
            "Drop a PDF and it is split automatically the next time you open\n"
            "the app. Whatever it finds - subclasses, spells, magic items,\n"
            "feats - lands in:\n\n"
            "    library/extracted/<name of your PDF>/\n\n"
            "and shows up in the app under 'From your PDFs'.\n\n"
            "How well a format reads:\n"
            "  .json  best  - already structured\n"
            "  .html  best  - formatting markers survive\n"
            "  .md    good  - headings give feature boundaries\n"
            "  .pdf   rough - text extraction loses columns; the app flags\n"
            "                 low-confidence results so you can check them\n",
            encoding="utf-8",
        )

    compendium = APP / "data" / "compendium" / "_meta.json"
    if compendium.exists():
        meta = json.loads(compendium.read_text(encoding="utf-8"))
        counts = meta.get("counts", {})
        print(f"compendium: SRD {meta.get('srdVersion')} - "
              f"{counts.get('spells', 0)} spells, {counts.get('monsters', 0)} monsters, "
              f"{counts.get('classes', 0)} classes")
    else:
        print("compendium: MISSING - run python tools/srd_convert.py")

    srv = Server((args.host, args.port), Handler)
    # After the port is ours: a second start on it ends above, and has not ended
    # an act that the first one is in the middle of.
    finish_acts()
    after_the_clock()
    threading.Thread(target=_keep_clear, daemon=True).start()
    # What the DM sent to be done overnight is found again, and counts as spent before the next press.
    tools_on_path()
    import overnight                                       # noqa: PLC0415
    overnight.wake()
    if args.host in ("0.0.0.0", ""):
        # 0.0.0.0 is a bind address, not a place a browser can go - print
        # the two URLs people actually type.
        lan_ip = _lan_ip() or "your-ip-address"
        print(f"\n  Toon Anvil (you)      ->  http://127.0.0.1:{args.port}")
        print(f"  Toon Anvil (players)  ->  http://{lan_ip}:{args.port}")
    else:
        print(f"\n  Toon Anvil  ->  http://{args.host}:{args.port}")
    for line in BANNER_NOTES:
        print(line)
    print(f"  data      ->  {DATA}")
    if SOLO_LAN:
        print("  WARNING   ->  --solo-lan: with no table open, anyone on this network "
              "can read and delete everything")
    print("  ctrl-c to stop\n")
    threading.Thread(target=copy_all, daemon=True).start()
    if args.exit_when_idle > 0:
        threading.Thread(target=_idle_watch, daemon=True,
                         args=(srv, args.exit_when_idle)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
