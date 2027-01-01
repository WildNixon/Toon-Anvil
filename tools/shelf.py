"""shelf.py - the library shelf: detect what a PDF is, file it, extract it.

The inbox answers "how do I get a file in"; the shelf answers "where do the
books LIVE". Every source PDF gets one home under library/shelf/<category>/,
a manifest entry keyed by content hash, and an extraction under
library/extracted/<slug>/ - so dropping the same book twice is a no-op and
the app can list a DM's whole collection by what each book is FOR.

Categories:
    settings    - campaign settings (feed the Deck: regions, factions, lore)
    adventures  - modules and one-shots (also Deck material)
    options     - player options: UA, subclass/spell/feat archives (workshop)
    bestiaries  - monster books (workshop)
    unsorted    - the detector could not tell; refile by hand, one click

The detector is pure and deterministic - filename rules first, then keyword
scoring over a few sampled pages. It prefers an honest "unsorted" over a
confident wrong guess, and always says WHY in its evidence list.

Usage:
    python tools/shelf.py --dry <files-or-folders...>       classify, no writes
    python tools/shelf.py --seed-existing <files...>        record hashes of
                                            already-extracted books (run FIRST,
                                            or --apply re-splits them)
    python tools/shelf.py --apply <files-or-folders...>     move + extract
    python tools/shelf.py --selftest                        detector + shelving

Folders are searched one level deep (*.pdf, non-recursive). Run --apply with
the app server STOPPED: a browsing tab rewrites the manifest.
"""

from __future__ import annotations

import errno
import hashlib
import json
import re
import shutil
import sys
import threading
import time
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_guard  # noqa: E402
import pdf_same  # noqa: E402
from split_pdf import KIND_WORDS, VERSION, portable, slug_for  # noqa: E402
from table import Damaged, read_record, set_aside, write_whole  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LIBRARY = ROOT / "library"
EXTRACTED = LIBRARY / "extracted"
SHELF = LIBRARY / "shelf"
MANIFEST = LIBRARY / "_manifest.json"

CATEGORIES = ("settings", "adventures", "options", "bestiaries", "unsorted")


def default_paths() -> dict:
    return {"shelf": SHELF, "extracted": EXTRACTED, "manifest": MANIFEST}


_manifest_lock = threading.Lock()
LOCK_WAIT = 60.0


def _wait_for(fh, msvcrt) -> None:
    """The lock of a file on Windows. Its own LK_LOCK asks once a second and
    gives up after ten: a server that is always a moment late went on without
    the lock, and one of two books of the same name was lost."""
    end = time.monotonic() + LOCK_WAIT
    while True:
        try:
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            return
        except OSError as exc:
            # EACCES: another has it. Anything else is a disk that knows no locks.
            if exc.errno != errno.EACCES or time.monotonic() > end:
                raise
        time.sleep(0.01)


@contextmanager
def manifest_lock(paths: dict | None = None):
    """EVERY writer of the manifest holds this, serve.py too, and so does every
    move onto the shelf, whose free name must still be free. Held only around
    the read-modify-write, never across a split (a big book takes minutes).

    The file beside the manifest keeps out a second server on another port. A
    disk that knows no such locks gives the lock inside this process alone."""
    p = (paths or default_paths())["manifest"]
    with _manifest_lock:
        fh = None
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            fh = p.with_suffix(".lock").open("ab")
            if sys.platform == "win32":
                import msvcrt                                  # noqa: PLC0415
                fh.seek(0)
                _wait_for(fh, msvcrt)
            else:
                import fcntl                                   # noqa: PLC0415
                fcntl.flock(fh, fcntl.LOCK_EX)
        except OSError as exc:
            sys.stderr.write(f"  {p.name} is not locked for other servers: {exc}\n")
        try:
            yield
        finally:
            if fh:
                if sys.platform == "win32":                    # closing it gives it up there too, but not at once
                    try:
                        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                    except OSError:
                        pass                                   # it was never had
                fh.close()                                     # and with it the lock


# --------------------------------------------------------------------------
# small shared helpers. serve.py takes the first two from here. They must work
# without the PDF packages.
# --------------------------------------------------------------------------


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def clean_name(raw: str) -> str:
    """The name a book is kept under: people's own have accents, quotes and
    letters of any alphabet, and a folder must take them all."""
    stem, dot, _ = str(raw).rpartition(".")
    plain = unicodedata.normalize("NFKD", (stem if dot else str(raw)).replace("'", "").replace("\u2019", ""))
    plain = re.sub(r"[^A-Za-z0-9 ._()-]+", " ", plain.encode("ascii", "ignore").decode())
    plain = re.sub(r"\s+", " ", re.sub(r"\.{2,}", ".", plain)).strip(" ._()-")[:120].strip()
    return portable(f"{plain or slug_for(str(raw))}.pdf")


def read_manifest(paths: dict | None = None) -> dict:
    """The list of books. One that cannot be read is answered from the copy
    kept at the last change, so a damaged list costs one book and not the shelf."""
    p = (paths or default_paths())["manifest"]
    for path in (p, _previous(p)):
        try:
            man = read_record(path)
            if isinstance(man.get("processed", {}), dict):
                return _at_home(man, p.parent)
        except FileNotFoundError:
            if path == p:
                break                    # no list yet, or somebody removed it
        except (Damaged, OSError):
            pass
    return {"processed": {}}


def _at_home(man: dict, library: Path) -> dict:
    """The list with every book in this library. People move the folder of the
    app, and the installer brings the books of an older copy along: the list
    then names the place where they lay, maybe on another computer. Followed,
    it had this copy read and file books in the older one."""
    for entry in man.get("processed", {}).values():
        for key in ("shelfPath", "outputDir", "sameAs") if isinstance(entry, dict) else ():
            said = entry.get(key)
            if not isinstance(said, str) or not said or Path(said).is_relative_to(library):
                continue
            parts = re.split(r"[\\/]+", said)                 # also of the other kind of computer
            if key != "shelfPath" and parts[-2:-1] == [EXTRACTED.name]:
                entry[key] = str(library.joinpath(*parts[-2:]))
            elif key == "shelfPath" and parts[-3:-2] == [SHELF.name] and parts[-2] in CATEGORIES:
                entry[key] = str(library.joinpath(*parts[-3:]))
    return man


def _previous(p: Path) -> Path:
    return p.with_name(p.stem + ".prev.json")


def write_manifest(man: dict, paths: dict | None = None) -> None:
    p = (paths or default_paths())["manifest"]
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        try:
            read_record(p)
            write_whole(_previous(p), p.read_text(encoding="utf-8"))
        except Damaged:
            set_aside(p, p.parent / "damaged")
    write_whole(p, json.dumps(man, ensure_ascii=False, indent=1))


# --------------------------------------------------------------------------
# the detector
# --------------------------------------------------------------------------
#
# Stage 1: filename rules - cheap and precise (AL module codes, "Plane Shift",
# "Monster Manual", UA prefixes). First match wins.
#
# Stage 2: keyword scores over sampled page text. Weights were calibrated
# against the thirteen real books this shipped with (see --selftest): the
# generic phrase "dungeon master" is deliberately ABSENT - it appears in
# every book's boilerplate and once mis-scored the Monster Manual as an
# adventure - and the adventure signal is "adventure for", not "an adventure
# for", because covers say "A Rat Queens adventure for 3rd-level characters".

FILENAME_RULES = (
    (r"^(ddex|ddal|ddhc|ddep|ddia|ccc|dra)[-_ ]?\d", "adventures", 0.95),
    (r"plane[-_ ]?shift", "settings", 0.90),
    (r"monster manual|bestiary|monstrous|creature codex|tome of beasts",
     "bestiaries", 0.95),
    # \bUA\b would miss "UA_Waterborne" - the underscore is a word character.
    (r"^(dnd)?ua[-_0-9]|unearthed", "options", 0.90),
    (r"subclass|archetype|player'?s? (option|companion)", "options", 0.85),
)

CONTENT_SIGNALS = {
    "settings": (
        (r"gazetteer", 3), (r"the world of", 2), (r"the plane of", 2),
        (r"pantheon", 2), (r"geography", 2), (r"\bcultures?\b", 1),
        (r"its people", 1), (r"\bnations?\b", 1), (r"\bdeit(y|ies)\b", 1),
    ),
    "adventures": (
        (r"adventurers league", 3), (r"adventure for", 3),
        (r"read[- ]?aloud", 3), (r"for characters of", 3),
        (r"boxed text", 2), (r"\bone[- ]shot\b", 2), (r"\bencounters?\b", 1),
    ),
    "options": (
        (r"unearthed arcana", 3), (r"playtest", 3), (r"\bsubclass(es)?\b", 2),
        (r"\barchetypes?\b", 2), (r"at 3rd level", 2), (r"new spells", 2),
        (r"when you (choose|reach)", 1), (r"\bfeats?\b", 1),
    ),
}

# Bestiaries are a density gate, not a keyword vote: pages that are wall-to-
# wall statblocks all carry these three markers together.
BEAST_MARKERS = (r"armor class", r"hit points", r"challenge \d")

SCORE_FLOOR = 4      # best score must reach this ...
SCORE_LEAD = 2       # ... and beat the runner-up by this, or it's unsorted


def _norm_pages(pages) -> list[tuple[int, str]]:
    """Accept a string, a list of strings, or (page_no, text) pairs."""
    if isinstance(pages, str):
        return [(1, pages)]
    out = []
    for i, item in enumerate(pages):
        if isinstance(item, (tuple, list)) and len(item) == 2:
            out.append((int(item[0]), str(item[1])))
        else:
            out.append((i + 1, str(item)))
    return out


def detect_book(filename: str, pages) -> tuple[str, float, list[str]]:
    """Classify a whole document. Pure - no I/O, deterministic."""
    stem = Path(str(filename)).stem.lower()
    for pattern, category, conf in FILENAME_RULES:
        if re.search(pattern, stem):
            return category, conf, [f"filename matches '{pattern}'"]

    # Collapse ALL whitespace to single spaces before matching: some PDFs
    # encode every space as a tab ("a\trat\tqueens\tadventure\tfor..."), and a
    # multi-word pattern with a literal space silently misses the whole book.
    pairs = [(no, re.sub(r"\s+", " ", t).lower())
             for no, t in _norm_pages(pages)]
    joined = " \n ".join(t for _, t in pairs)

    scores: dict[str, float] = {}
    hits: dict[str, list[str]] = {}
    for category, signals in CONTENT_SIGNALS.items():
        score = 0
        found = []
        for pattern, weight in signals:
            n = min(5, len(re.findall(pattern, joined)))
            if n:
                score += weight * n
                found.append(f"'{pattern}' x{n}")
        scores[category] = score
        hits[category] = found

    # Bestiary gate first: every marker at least 4 times overall AND at least
    # two sampled mid-pages (past the cover matter) carrying all three -
    # unless the adventure score says this is a module with a monster
    # appendix.
    marker_counts = [len(re.findall(p, joined)) for p in BEAST_MARKERS]
    mid_all3 = sum(
        1 for no, text in pairs
        if no > 6 and all(re.search(p, text.lower()) for p in BEAST_MARKERS))
    if (min(marker_counts) >= 4 and mid_all3 >= 2
            and scores["adventures"] < 6):
        return "bestiaries", 0.80, [
            f"statblock density: {marker_counts[0]}x armor class, "
            f"{marker_counts[1]}x hit points, {marker_counts[2]}x challenge; "
            f"{mid_all3} sampled pages are full statblocks"]

    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    (best_cat, best), (_, second) = ranked[0], ranked[1]
    if best >= SCORE_FLOOR and best - second >= SCORE_LEAD:
        conf = min(0.85, 0.4 + best / 20)
        return best_cat, conf, hits[best_cat][:4]

    evidence = [f"score {best:.0f} (needs >= {SCORE_FLOOR}, "
                f"lead >= {SCORE_LEAD} over {second:.0f})"]
    evidence += hits[best_cat][:3]
    return "unsorted", 0.0, evidence


def sniff_pdf(path: Path, first: int = 6,
              marks=(0.25, 0.5, 0.75), tick=lambda at: None) -> list[tuple[int, str]]:
    """Sampled page text for the detector: the front matter plus a few spread
    pages, so a bestiary without a helpful filename still shows its density.
    pypdf, not pdfplumber - this is a sniff, not the extraction."""
    from extras import READ_PDF, require
    require(READ_PDF, "Reading PDFs")
    from pypdf import PdfReader   # local: the detector itself needs no PDF lib
    # Given a path, pypdf takes the whole file into memory. A book can have a
    # gigabyte, so it gets the open file.
    with Path(path).open("rb") as fh:
        reader = PdfReader(fh)
        total = len(reader.pages)
        tick(f"pages {total}")
        idx = sorted({*range(min(first, total)),
                      *(min(total - 1, int(total * m)) for m in marks)})
        pages = []
        for i in idx:
            tick(i)
            try:
                text = reader.pages[i].extract_text() or ""
            except MemoryError:
                raise
            except Exception:                              # noqa: BLE001
                text = ""
            pages.append((i + 1, text))
    return pages


# --------------------------------------------------------------------------
# shelving
# --------------------------------------------------------------------------


def _unique_dest(dest: Path) -> Path:
    if not dest.exists():
        return dest
    n = 2
    while True:
        cand = dest.with_name(f"{dest.stem} ({n}){dest.suffix}")
        if not cand.exists():
            return cand
        n += 1


def report_of(folder) -> dict:
    """What the last reading of a book said about it, or {}."""
    try:
        got = json.loads((Path(folder) / "_report.json").read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def kind_of(exc: Exception) -> str:
    return getattr(exc, "kind", type(exc).__name__)


def why_unread(exc: Exception) -> tuple[str, str]:
    """(sentence, why) for a PDF that could not be opened."""
    if isinstance(exc, pdf_guard.Heavy):
        return ("This PDF is too heavy to read. It asked for more time or memory than a whole book needs, so the reading was "
                "stopped. Open it in your PDF reader, print it to a new PDF, and drop that one."), "heavy"
    if isinstance(exc, pdf_guard.Stopped):
        return "You stopped the reading of this PDF. Drop it again to read it.", "stopped"
    name = f"{kind_of(exc)} {exc!r}"
    if "[Errno 28]" in name:               # no room, on every system
        return "The disk was full while this PDF was read. Make room, and drop it again.", "full"
    if "Password" in name:
        return ("This PDF is locked with a password. Open it in your PDF reader, print it to a new PDF, "
                "and drop that one."), "locked"
    return ("This PDF is damaged and could not be read. Open it in your PDF reader, print it to a new PDF, "
            "and drop that one."), "broken"


def folder_name(entry: dict) -> str:
    return Path(entry["outputDir"]).name if entry.get("outputDir") else slug_for(entry.get("file", ""))


def found_in(entry: dict) -> dict:
    """What a book gave, for the screen: the fields the upload and the list share."""
    folder = Path(entry["outputDir"]) if entry.get("outputDir") else None
    report = report_of(folder) if folder else {}
    if not report:
        return {"document": folder.name if folder else None, "subclasses": [], "kinds": [], "adventure": None, "places": None, "scanned": 0, "ocr": False, "sameAs": None,
                "say": entry.get("say") or "This PDF could not be read.", "why": entry.get("why") or "broken"}
    url = f"/library/extracted/{folder.name}"
    return {
        "document": folder.name,
        "subclasses": [{**s, "url": f"{url}/subclasses.json", "index": i} for i, s in enumerate(report.get("subclasses", []))],
        "kinds": [{"kind": k, "count": n, "url": f"{url}/{k}.json"} for k, n in report.get("written", {}).items() if k in KIND_WORDS],
        # What the book mostly is, or the chapters of places in a book that is something else.
        **{k: {**report[k], "url": f"{url}/sections.json"} if report.get(k) else None for k in ("adventure", "places")},
        "scanned": report.get("scanned", 0), "ocr": bool(report.get("ocr")),
        "say": report.get("say") or "", "why": report.get("why"),
        "written": report.get("written", {}), "pages": report.get("pages"),
        "sameAs": report.get("sameAs"),
    }


def is_stale(entry: dict) -> bool:
    """Read by an older splitter, not to its end, or gone since."""
    first = entry.get("sameAs")                            # the same book, which is gone now: then this one counts
    return entry.get("why") == "unfinished" or report_of(entry.get("outputDir")).get("splitter", 0) < VERSION or bool(first and not report_of(first))


# One book is read once at a time, however many screens ask for it.
_reading: dict[str, threading.RLock] = {}
_reading_lock = threading.Lock()


def one_at_a_time(digest: str):
    with _reading_lock:
        return _reading.setdefault(digest, threading.RLock())


def refused(entry: dict | None) -> bool:
    """Tried by this reader, and it failed. Only a person tries it again."""
    return bool(entry) and entry.get("tried", 0) >= VERSION


def _source_of(entry: dict, digest: str, inbox: Path | None) -> Path | None:
    if entry.get("shelfPath"):
        p = Path(entry["shelfPath"])
        return p if p.exists() else None
    p = inbox / entry.get("file", "") if inbox and entry.get("file") else None
    try:
        return p if p and p.is_file() and file_hash(p) == digest else None
    except OSError:
        return None


GONE = "The PDF of this book is no longer here, so it was not read again. What it gave before stays. Drop the PDF again to have it read anew."


def is_gone(entry: dict, digest: str, inbox: Path | None = None) -> bool:
    """Is there only what it gave, and its PDF neither on the shelf nor in the inbox? One that gave nothing keeps the reason it has."""
    return bool(report_of(entry.get("outputDir"))) and _source_of(entry, digest, inbox) is None


def refresh(digest: str, paths: dict | None = None, inbox: Path | None = None, asked: bool = False, told: str | None = None) -> dict | None:
    """Read a known book again if an older splitter read it. Its entry, new or not.
    A book whose PDF is gone keeps what it had. `asked`: by a person, so one
    that was refused is tried again. `told`: what a person knows better, "fifth"
    (it is fifth edition) or "apart" (it is not the book it looks like). It is
    kept with the book, for every later reading."""
    paths = paths or default_paths()
    with one_at_a_time(digest):
        with manifest_lock(paths):
            entry = read_manifest(paths).get("processed", {}).get(digest)
        if entry and told in TOLD:
            entry = {**entry, "told": sorted({*entry.get("told", []), told})}
        elif not entry or not is_stale(entry) or (refused(entry) and not asked):
            return entry
        from extras import READ_PDF, missing               # noqa: PLC0415
        source = _source_of(entry, digest, inbox)
        if not source or missing(READ_PDF):
            return entry
        new = read_book(source, digest, entry, paths)
        with manifest_lock(paths):
            man = read_manifest(paths)
            now = man.setdefault("processed", {}).get(digest)
            if now is None:                                # removed while it was read
                _forget(new, source, man, paths)
                return None
            for key in ("outputDir", "written", "pages", "error", "say", "why", "tried", "told", "sameAs"):
                if key in new:
                    now[key] = new[key]
                else:
                    now.pop(key, None)
            write_manifest(man, paths)
            return now


def _forget(entry: dict, source: Path, man: dict, paths: dict) -> None:
    """What a removed book gave goes too. If its PDF is there, nobody removed
    it: the list was lost, and then nothing is deleted."""
    folder = Path(entry["outputDir"]).resolve() if entry.get("outputDir") else None
    used = {Path(e["outputDir"]).resolve() for e in man["processed"].values() if e.get("outputDir")}
    if folder and not source.exists() and folder not in used and paths["extracted"].resolve() in folder.parents:
        shutil.rmtree(folder, ignore_errors=True)


def refresh_folder(name: str, paths: dict | None = None, inbox: Path | None = None) -> None:
    for digest, e in read_manifest(paths).get("processed", {}).items():
        if e.get("outputDir") and Path(e["outputDir"]).name == name:
            refresh(digest, paths, inbox)
            return


def refresh_small(paths: dict | None = None, inbox: Path | None = None, pages: int = 12, seconds: float = 60.0) -> None:
    """Read the thin old books again after a list was made. A thick one waits
    until it is opened: a whole shelf would keep the computer busy for long."""
    start = time.monotonic()
    for digest, e in read_manifest(paths).get("processed", {}).items():
        if time.monotonic() - start > seconds:
            return
        failed = e.get("error")                            # a newer splitter may manage it
        if any(r["hash"] == digest for r in pdf_guard.reading()):
            continue                                       # somebody's upload, and it is under way
        small = e.get("outputDir") and (e.get("pages") or report_of(e["outputDir"]).get("pages") or 0) <= pages
        if (failed or small) and is_stale(e) and not refused(e):
            refresh(digest, paths, inbox)


def _folder_for(name: str, digest: str, entry: dict, paths: dict) -> Path:
    """The book's own folder. Two books of one name must not share it."""
    if entry.get("outputDir") and Path(entry["outputDir"]).name:
        return Path(entry["outputDir"])
    root = paths["extracted"]
    folder = root / slug_for(name)
    others = {Path(e["outputDir"]).name for d, e in read_manifest(paths).get("processed", {}).items()
              if d != digest and e.get("outputDir")}
    theirs = report_of(folder).get("hash")
    if folder.name in others or (theirs and theirs != digest):
        folder = root / f"{folder.name}-{digest[:6]}"
    return folder


# What a person may say of a book that its pages do not show.
TOLD = ("fifth", "apart")


def split(pdf: Path, folder: Path, digest: str, fifth: bool = False) -> dict:
    """split_pdf.split, in a process of its own that is stopped at a limit."""
    try:
        return pdf_guard.run("book", {"path": str(pdf), "folder": str(folder), "digest": digest, "fifth": fifth}, digest, pdf.name)
    except Exception:
        for left in folder.glob(".new-*"):                 # it was ended while it wrote
            shutil.rmtree(left, ignore_errors=True)
        raise


def twin_of(report: dict, digest: str, paths: dict) -> dict | None:
    """The entry of the same book, here already under another name."""
    mark = report.get("mark")
    if not mark:
        return None
    for other, e in read_manifest(paths).get("processed", {}).items():
        if other != digest and e.get("outputDir") and not e.get("sameAs") and pdf_same.same_book(mark, report_of(e["outputDir"]).get("mark")):
            return e
    return None


def _file_as_twin(report: dict, twin: dict) -> dict:
    """Of a book that is here twice only the report is kept, and it says which book it is. The PDF stays."""
    folder, first = Path(report["outputDir"]), Path(twin["outputDir"]).name
    name = twin.get("file") or first
    for f in folder.glob("*.json"):
        f.unlink()
    small = {k: report[k] for k in ("file", "splitter", "hash", "pages", "scanned", "ocr", "outputDir", "mark") if k in report}
    small.update(written={}, subclasses=[], sameAs={"document": first, "file": name}, why="twin",
                 say=f'This is the same book as "{name}", which is here already. What is in it was not filed a second time.')
    (folder / "_report.json").write_text(json.dumps(small, ensure_ascii=False, indent=1), encoding="utf-8")
    return small


def read_book(pdf: Path, digest: str, entry: dict, paths: dict) -> dict:
    """The entry with what a reading of the PDF gave, or with why it failed."""
    new = {k: v for k, v in entry.items() if k not in ("error", "say", "why", "tried", "sameAs")}
    told = entry.get("told", [])
    before = report_of(entry.get("outputDir"))
    try:
        folder = _folder_for(pdf.name, digest, entry, paths)
        report = split(pdf, folder, digest, fifth=True) if "fifth" in told else split(pdf, folder, digest)
        # A book that gave something before keeps it: somebody may use it.
        twin = None if "apart" in told or before and not before.get("sameAs") else twin_of(report, digest, paths)
        if twin:
            report = _file_as_twin(report, twin)
            new["sameAs"] = twin["outputDir"]
        new.update(outputDir=report["outputDir"], written=report["written"], pages=report["pages"])
    except ImportError:
        raise                              # no PDF packages: not this file's fault
    except Exception as exc:                               # noqa: BLE001
        new = failed_entry(new, exc)
    return new


def failed_entry(entry: dict, exc: Exception) -> dict:
    say, why = why_unread(exc)
    return {**entry, "tried": VERSION, "error": f"{kind_of(exc)}: {exc}".rstrip(": "), "say": say, "why": why}


UNFINISHED = "This book is not read to its end. If nothing reads it now, open the library in the workshop, and it is read again."


def shelve_file(src: Path, category: str | None = None, *,
                origin: str, name: str | None = None,
                paths: dict | None = None, digest: str | None = None, more: dict | None = None) -> dict:
    """File one PDF onto the shelf. Idempotent by content hash, two notches:

    - hash known AND its shelf copy exists  -> no-op, alreadyKnown
    - hash known but never categorised (seeded from an old extraction)
                                            -> detect + move, SKIP the split
    - hash unknown                          -> detect + move + split

    A failed split still shelves the file and records the error - same
    posture as the inbox autosplit: record, don't crash. `more` are fields of
    the entry that whoever files it knows, before the book is read.
    """
    src = Path(src)
    if category is not None and category not in CATEGORIES:
        raise ValueError(f"unknown category '{category}'")
    digest = digest or file_hash(src)
    with one_at_a_time(digest):
        return _shelve(src, digest, category, origin, name, paths or default_paths(), more or {})


def _shelve(src: Path, digest: str, category: str | None, origin: str, name: str | None, paths: dict, more: dict) -> dict:
    with manifest_lock(paths):
        entry = read_manifest(paths).get("processed", {}).get(digest)

    shelf_path = Path(entry["shelfPath"]) if entry and entry.get("shelfPath") else None
    if entry and entry.get("category") and shelf_path and shelf_path.exists():
        return {**(refresh(digest, paths, asked=True) or entry), "alreadyKnown": True}

    # Before anything moves. Filing a book nobody can read would leave it on
    # the shelf unsplit, and its hash would then count as done for good.
    from extras import READ_PDF, require                   # noqa: PLC0415
    require(READ_PDF, "Reading PDFs")

    # The book's identity is the caller's name for it, not whatever staging
    # name the file arrived under - the upload route stages bytes as
    # ".incoming/<hash>-<name>", and letting that leak into the shelf once
    # gave a book a hash-prefixed title and a hash-prefixed slug.
    true_name = portable(name or src.name)

    # What is it?
    halted = None
    if category is None:
        try:
            pages = pdf_guard.run("sniff", {"path": str(src)}, digest, true_name)
            category, confidence, evidence = detect_book(true_name, pages)
        except (pdf_guard.Heavy, pdf_guard.Stopped) as exc:
            halted = exc                                   # and no second reading of it
            category, confidence, evidence = "unsorted", 0.0, ["the reading was stopped"]
        except Exception as exc:                           # noqa: BLE001
            category, confidence = "unsorted", 0.0
            evidence = [f"unreadable: {kind_of(exc)}: {exc}"]
    else:
        confidence, evidence = 1.0, ["filed by hand"]

    # Move it home.
    dest_dir = paths["shelf"] / category
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / true_name
    moved = src.resolve() != dest.resolve()
    if moved:
        with manifest_lock(paths):
            dest = _unique_dest(dest)
            shutil.move(str(src), str(dest))

    def write_down(what: dict) -> None:
        # Re-read under the lock: another thread may have shelved a DIFFERENT
        # book while our split ran, and a stale write would erase its entry.
        nonlocal moved
        try:
            with manifest_lock(paths):
                man = read_manifest(paths)
                man.setdefault("processed", {})[digest] = what
                write_manifest(man, paths)
        except Exception:
            if moved:                      # on the shelf and on no list, no screen would show it
                try:
                    shutil.move(str(dest), str(src))
                except OSError as exc:
                    sys.stderr.write(f"  {dest} is on no list, and could not be moved back: {exc}\n")
            raise
        moved = False

    # Extract it - unless a previous run already did.
    new_entry = {**(entry or {}), **more}
    filed = {"file": dest.name, "hash": digest, "category": category, "confidence": confidence, "evidence": evidence,
             "shelfPath": str(dest), "at": now_iso(), "origin": new_entry.get("origin", origin)}
    if not halted and is_stale(new_entry):
        # Written down before the reading, which takes minutes: if the app is
        # closed meanwhile, the book is known, and is read at the next visit.
        write_down({**new_entry, **filed, "error": UNFINISHED, "why": "unfinished", "say": UNFINISHED})
    if halted:
        new_entry = failed_entry(new_entry, halted)
    elif is_stale(new_entry):
        new_entry = read_book(dest, digest, new_entry, paths)

    new_entry.update(filed)
    write_down(new_entry)
    return {**new_entry, "alreadyKnown": False}


def seed_existing(files, paths: dict | None = None) -> list[dict]:
    """Record hashes for PDFs whose extraction already exists, so --apply
    will not re-split them. Run BEFORE anything else touches the files -
    the six pre-shelf extractions were made via explicit CLI paths and the
    manifest never learned their hashes."""
    paths = paths or default_paths()
    with manifest_lock(paths):
        return _seed_locked(files, paths)


def _seed_locked(files, paths: dict) -> list[dict]:
    man = read_manifest(paths)
    done = man.setdefault("processed", {})
    out = []
    changed = False
    for f in files:
        f = Path(f)
        digest = file_hash(f)
        slug = slug_for(f.name)
        report_path = paths["extracted"] / slug / "_report.json"
        if digest in done:
            out.append({"file": f.name, "seeded": False,
                        "reason": "hash already known"})
            continue
        if not report_path.exists():
            out.append({"file": f.name, "seeded": False,
                        "reason": "no existing extraction"})
            continue
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except ValueError:
            report = {}
        done[digest] = {
            "file": f.name, "hash": digest, "at": now_iso(),
            "outputDir": str(report_path.parent),
            "written": report.get("written", {}),
            "pages": report.get("pages"),
            "origin": "cli",
        }
        changed = True
        out.append({"file": f.name, "seeded": True, "reason": "linked"})
    if changed:
        write_manifest(man, paths)
    return out


# --------------------------------------------------------------------------
# sections - a shelved book, in reading order, for the Deck's review rows
# --------------------------------------------------------------------------

# Statblock kinds are deliberately left out: a bestiary would hand the Deck
# thousands of rows, and those records already surface one-by-one in the
# workshop. Settings prose lands almost entirely in "unclassified", which is
# exactly what region/faction/lore filing wants.
SECTION_SKIP = {"monster", "spell", "magic_item"}


def sections_for(slug: str, include_all: bool = False,
                 paths: dict | None = None) -> list[dict]:
    paths = paths or default_paths()
    doc_dir = paths["extracted"] / slug
    if not doc_dir.is_dir():
        return []
    rows = []
    # A book read as an adventure has its parts in order, and no loose blocks. In any other the chapters of places stand among the rest.
    if (doc_dir / "sections.json").exists() and not report_of(doc_dir).get("places"):
        try:
            return [{**s, "body": s["text"], "kind": "section"}
                    for s in json.loads((doc_dir / "sections.json").read_text(encoding="utf-8")) if s.get("text")]
        except (ValueError, KeyError, TypeError):
            pass
    for fp in sorted(doc_dir.glob("*.json")):
        if fp.name.startswith("_"):                        # _report.json, and what came of "Add all": no part of the book
            continue
        kind = fp.stem
        if not include_all and kind in SECTION_SKIP:
            continue
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if kind == "subclasses":
            for sub in data:
                page = (sub.get("pages") or [0])[0]
                for feat in sub.get("features", []):
                    if feat.get("name") and feat.get("text"):
                        rows.append({"title": f"{sub.get('name', '?')}: {feat['name']}",
                                     "body": feat["text"], "page": page,
                                     "kind": "subclass"})
        else:
            for block in data:
                if block.get("title") and block.get("text"):
                    rows.append({"title": block["title"], "body": block["text"],
                                 "page": int(block.get("page") or 0),
                                 "kind": "section" if kind == "sections" else kind})
    rows.sort(key=lambda r: r["page"])
    return rows


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def _collect(args: list[str]) -> list[Path]:
    """Explicit files, or one level of *.pdf inside a folder. Never recursive
    (grimoire itself lives under D:/Dnd - a recursive sweep would eat the
    app's own generated character sheets), never files already shelved."""
    out = []
    for a in args:
        p = Path(a)
        if p.is_dir():
            out.extend(sorted(x for x in p.glob("*.pdf") if x.is_file()))
        elif p.is_file() and p.suffix.lower() == ".pdf":
            out.append(p)
        else:
            print(f"  skip (not a pdf): {a}")
    shelf_root = default_paths()["shelf"].resolve()
    return [p for p in out if shelf_root not in p.resolve().parents]


def _print_verdict(name: str, category: str, conf: float, evidence: list):
    print(f"  {name}\n    -> {category}  ({conf:.2f})  "
          f"[{'; '.join(str(e) for e in evidence[:3])}]")


def main(argv: list[str]) -> int:
    flags = {a for a in argv if a.startswith("--")}
    args = [a for a in argv if not a.startswith("--")]

    if "--selftest" in flags:
        return run_selftest()

    files = _collect(args)
    if not files:
        print(__doc__)
        return 1

    if "--seed-existing" in flags:
        for row in seed_existing(files):
            mark = "seeded" if row["seeded"] else "-"
            print(f"  {mark:7s} {row['file']}  ({row['reason']})")
        return 0

    from extras import READ_PDF, Missing, require         # noqa: PLC0415
    try:
        require(READ_PDF, "Reading PDFs")
    except Missing as exc:
        print(exc, file=sys.stderr)
        return 1

    if "--apply" in flags:
        for f in files:
            r = shelve_file(f, origin="cli")
            note = "already on the shelf" if r.get("alreadyKnown") else \
                   f"error: {r['error']}" if r.get("error") else \
                   f"split {sum((r.get('written') or {}).values())} blocks"
            _print_verdict(r["file"], r["category"], r.get("confidence", 0),
                           r.get("evidence", []))
            print(f"    {note} -> {r.get('shelfPath')}")
        return 0

    # default / --dry: classify only, touch nothing
    for f in files:
        try:
            pages = pdf_guard.run("sniff", {"path": str(f)}, str(f), f.name)
            cat, conf, ev = detect_book(f.name, pages)
        except Exception as exc:                           # noqa: BLE001
            cat, conf, ev = "unsorted", 0.0, [f"unreadable: {exc}"]
        _print_verdict(f.name, cat, conf, ev)
    return 0


# --------------------------------------------------------------------------
# selftest - the thirteen real books this shipped with, as recorded fixtures
# (filename + genuine sniffed text), so a signal tweak can never silently
# reshuffle the library. Plus threshold edges and a real temp-dir shelving.
# --------------------------------------------------------------------------

FIXTURES = [
    # Filename-rule books: the rule decides, the snippet is corroboration.
    ("Monster Manual.pdf", "bestiaries",
     "Armor Class 17 Hit Points 135 Challenge 9"),
    ("Plane Shift Zendikar.pdf", "settings",
     "PLANE SHIFT: ZENDIKAR the world of Zendikar, its people and cultures"),
    ("Plane-Shift_Kaladesh.pdf", "settings",
     "the world of Kaladesh and its people"),
    ("DDEX16_TheScrollThief.pdf", "adventures",
     "D&D Adventurers League. Read-aloud text appears in boxes."),
    ("DRA18_CryptsKelemvor.pdf", "adventures",
     "a one-shot Dungeons & Dragons adventure for characters of levels 3 to 5"),
    ("DRA12_barbersilverymoon_jbt.pdf", "adventures",
     "People have been disappearing at night in the city of Silverymoon."),
    ("DNDUA2021.pdf", "options",
     "Unearthed Arcana: Feats for Races. This Is Playtest Material."),
    ("UA2026-MysticSubclasses.pdf", "options",
     "UNEARTHED ARCANA 2026 MYSTIC SUBCLASSES This playtest document"),
    ("UA_ModernMagic.pdf", "options",
     "Unearthed Arcana: Modern Magic archetypes"),
    ("UA_Waterborne_v3.pdf", "options",
     "Unearthed Arcana: Waterborne Adventures playtest archetypes"),
    ("Armokil's Archive of Subclasses (V3) (2).pdf", "options",
     "ARCHIVE OF SUBCLASSES These 39 subclasses are designed by me"),
    # Content-only books - the snippets are what the real sniff found.
    ("FoFD.pdf", "adventures",
     "Our heroes take a contract. An adventure for four players. The forest "
     "encounters are keyed. Random encounters occur at night. deities"),
    # Recorded verbatim: this PDF encodes spaces as TABS. The fixture pins
    # the whitespace-normalisation step - without it the book scores 3 and
    # lands unsorted, exactly as it did on first contact.
    ("Wiebe_TheHangover.pdf", "adventures",
     "the hangover a\trat\tqueens\tadventure\tfor\t3rd-level\tcharacters\t\t"
     "encounter one. encounter\ttwo. encounter three."),
]


def run_selftest() -> int:
    import tempfile
    fails = []

    def check(label, ok):
        print(f"  {'ok ' if ok else 'FAIL'} {label}")
        if not ok:
            fails.append(label)

    print("detector fixtures (the 13 real books):")
    for name, expect, snippet in FIXTURES:
        cat, conf, ev = detect_book(name, snippet)
        check(f"{name} -> {expect} (got {cat} {conf:.2f})", cat == expect)
        if cat == expect and cat != "unsorted":
            check(f"{name} confidence >= 0.4", conf >= 0.4)
            check(f"{name} has evidence", bool(ev))

    print("threshold edges:")
    cat, _, ev = detect_book("mystery.pdf", "a gazetteer of somewhere")
    check(f"score 3 -> unsorted with reasons (got {cat})",
          cat == "unsorted" and len(ev) >= 1)
    cat, _, _ = detect_book(
        "mystery.pdf", "gazetteer pantheon adventurers league encounter")
    check(f"lead 1 (5 vs 4)  -> unsorted (got {cat})", cat == "unsorted")
    cat, _, _ = detect_book(
        "mystery.pdf", "defeat the feature and its features in one defeat")
    check(f"'feature'/'defeat' never count as feats (got {cat})",
          cat == "unsorted")
    cat, _, _ = detect_book("mystery.pdf", [
        (1, "intro"), (8, "armor class 12 hit points 8 challenge 1"),
        (9, "armor class 13 hit points 20 challenge 2"),
        (10, "armor class 14 hit points 30 challenge 3"),
        (11, "armor class 15 hit points 40 challenge 4")])
    check(f"statblock density -> bestiaries (got {cat})", cat == "bestiaries")

    print("shelving in a temp tree:")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        paths = {"shelf": tmp / "shelf", "extracted": tmp / "extracted",
                 "manifest": tmp / "_manifest.json"}
        pdf = tmp / "Tiny Gazetteer.pdf"
        _make_fixture_pdf(pdf)

        spare = tmp / "copy of Tiny Gazetteer.pdf"
        shutil.copy2(pdf, spare)

        r1 = shelve_file(pdf, origin="cli", paths=paths)
        check(f"fixture files as settings (got {r1['category']})",
              r1["category"] == "settings")
        check("fixture was split",
              not r1.get("error") and sum((r1.get("written") or {}).values()) >= 1)
        check("file moved onto the shelf",
              Path(r1["shelfPath"]).exists() and not pdf.exists())

        r2 = shelve_file(spare, origin="cli", paths=paths)
        check("same bytes again -> alreadyKnown", r2.get("alreadyKnown") is True)
        check("duplicate copy not moved", spare.exists())

        secs = sections_for(slug_for(r1["file"]), paths=paths)
        check(f"sections_for returns rows in page order (got {len(secs)})",
              len(secs) >= 2 and
              all(a["page"] <= b["page"] for a, b in zip(secs, secs[1:])))

        # Seeding: a fresh manifest + an existing extraction = linked, no split.
        paths2 = {"shelf": tmp / "shelf2", "extracted": paths["extracted"],
                  "manifest": tmp / "_manifest2.json"}
        shutil.copy2(Path(r1["shelfPath"]), tmp / "Tiny Gazetteer.pdf")
        rows = seed_existing([tmp / "Tiny Gazetteer.pdf"], paths=paths2)
        check("seed-existing links the old extraction",
              rows[0]["seeded"] is True)
        r3 = shelve_file(tmp / "Tiny Gazetteer.pdf", origin="cli", paths=paths2)
        check("seeded book still gets moved + categorised",
              r3["category"] == "settings" and not r3.get("alreadyKnown")
              and Path(r3["shelfPath"]).exists())

    print(f"\n{'PASS' if not fails else 'FAIL'} - "
          f"{len(fails)} failure(s)" if fails else "\nPASS - all checks green")
    return 1 if fails else 0


def _make_fixture_pdf(path: Path) -> None:
    """A tiny real PDF (reportlab) with enough setting-flavoured prose for
    the detector and two headed sections for the splitter.

    Everything sits on one uniform 14pt baseline grid: a bigger heading font
    makes pdfplumber emit a blank line under the title, and blocks_from
    requires the very NEXT line to be prose - the heading is recognised by
    its text shape, not its size."""
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=letter)
    for title, lines in (
        ("The Tiny Gazetteer", [
            "A gazetteer of the world of Testia, its people and cultures.",
            "The pantheon of Testia is small. The geography is smaller.",
            "Nations rise and fall between breakfast and lunch."]),
        ("The Vale Of Gyms", [
            "The vale holds one town and a stubborn weather pattern.",
            "Its people measure everything, then measure it again."]),
    ):
        y = 720
        c.setFont("Helvetica-Bold", 12)
        c.drawString(72, y, title)
        y -= 14
        c.setFont("Helvetica", 12)
        for ln in lines:
            c.drawString(72, y, ln)
            y -= 14
        c.showPage()
    c.save()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
