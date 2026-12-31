"""Characters that players hand in as a PDF, and the DM's answer to each.

One is `data/handins/<id>.json` with its PDF beside it. A player sends a PDF
and gets back what stands in it; the page works a hero out of that, which the
player looks over and hands in. Nothing becomes a hero before the DM says yes.

    read      only the PDF is here, and nobody but its player knows
    sent      waits for the DM
    back      the DM asks for something else, with notes
    approved  a hero now, with the DM's notes

What is private: a player has their own and nobody else's. The DM has those
that were handed in. Standard library only; serve.py holds the lock.
"""
from __future__ import annotations

import json
import re
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path

import shape
from table import Damaged, read_record

MOST_BYTES = 15 * 1024 * 1024        # a sheet with a portrait has two or three
OF_ONE, IN_ALL = 6, 80
WORDS = 1000                         # one note
PARTS = ("all", "class", "background", "species", "scores", "skills", "spells", "gear")
ID = re.compile(r"hand-[0-9a-f]{16}\Z", re.ASCII)

# What a sheet can say of a hero. Whose they are, what lies on them and what was
# played is never a PDF's to say.
FIELDS = ("name", "ruleset", "species", "background", "classes", "abilities", "abilityMethod", "abilityBonuses", "skills", "expertise",
          "feats", "choices", "toggles", "spells", "story")
NEW_ONLY = ("inventory", "currency", "startingEquipment", "startingEquipmentBg")


class No(Exception):
    def __init__(self, words: str, status: int = 409):
        super().__init__(words)
        self.words, self.status = words, status


def folder(data: Path) -> Path:
    return data / "handins"


def of(data: Path, ident) -> dict:
    if not isinstance(ident, str) or not ID.match(ident):
        raise No("That character is not here.", 404)
    try:
        return read_record(folder(data) / f"{ident}.json")
    except (FileNotFoundError, Damaged):
        raise No("That character is not here any more.", 404) from None


def everyone(data: Path) -> list[dict]:
    out = []
    for path in folder(data).glob("hand-*.json"):
        try:
            out.append(read_record(path))
        except (FileNotFoundError, Damaged):
            continue
    return sorted(out, key=lambda r: str(r.get("at")))


def drop(data: Path, ident: str) -> None:
    for end in ("json", "pdf"):
        (folder(data) / f"{ident}.{end}").unlink(missing_ok=True)


def room_for(data: Path, seat: str) -> None:
    """Room for one more of this seat: their unsent one goes, and so does the
    oldest that was answered. What waits for the DM is never thrown away."""
    rows = everyone(data)
    for r in [r for r in rows if r.get("seat") == seat and r.get("state") == "read"]:
        drop(data, r["id"])
        rows.remove(r)
    for mine, most in ((True, OF_ONE), (False, IN_ALL)):
        some = [r for r in rows if not mine or r.get("seat") == seat]
        for r in [r for r in some if r.get("state") == "approved"][:max(0, len(some) - most + 1)]:
            drop(data, r["id"])
            some.remove(r)
            rows.remove(r)
        if len(some) >= most:
            raise No("There are too many characters waiting. Take one back first." if mine
                     else "Too many characters wait for the DM. Try again when some are answered.", 429)


def seen_by(rec: dict, seat: str | None, dm: bool) -> bool:
    return rec.get("seat") == seat or (dm and rec.get("state") != "read")


def light(value, deep: int = 0):
    """Of what a page sends beside the hero: words, numbers and short lists."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value[:300]
    if isinstance(value, list) and deep < 3:
        return [light(v, deep + 1) for v in value[:120]]
    if isinstance(value, dict) and deep < 3:
        return {str(k)[:60]: light(v, deep + 1) for k, v in list(value.items())[:60]}
    return None


def notes_of(raw) -> dict:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise No("The notes could not be read.", 400)
    return {k: raw[k].strip()[:WORDS] for k in PARTS if isinstance(raw.get(k), str) and raw[k].strip()}


def hero_of(raw) -> dict:
    """The hero a page worked out, with only what a sheet can say."""
    if not isinstance(raw, dict):
        raise No("There is no hero in that.", 400)
    hero = {k: raw[k] for k in (*FIELDS, *NEW_ONLY) if k in raw}
    name = hero.get("name")
    hero["name"] = " ".join(name.split())[:120] if isinstance(name, str) else ""
    if not hero["name"]:
        raise No("Give them a name first.", 400)
    if not hero.get("classes"):
        raise No("Say which class they have first.", 400)
    most = (raw.get("hp") or {}).get("max") if isinstance(raw.get("hp"), dict) else None
    hero["hp"] = {"max": most if isinstance(most, int) and not isinstance(most, bool) and 1 <= most <= 1000 else 1}
    if (wrong := shape.wrong_in_hero(hero)):
        raise No(f"The hero's {wrong} could not be read.", 400)
    if (wrong := shape.impossible_in_hero(hero)):
        raise No(f"The hero's {wrong}.", 400)
    if len(json.dumps(hero)) > 200_000:
        raise No("That hero is too long to be handed in.", 413)
    return hero


def changes_of(raw) -> list[str]:
    """What was changed to fit the rules, in the words the DM saw."""
    return [w[:400] for w in raw[:60] if isinstance(w, str)] if isinstance(raw, list) else []


def merged(rec: dict, now: dict | None, hp=None) -> dict:
    """The hero that a yes makes. One who is played already keeps what they
    carry, their coins and their wounds; only who they are is new."""
    said = rec["hero"]
    if now is None:
        out = {"slotState": {}, "resourceState": {}, "toggles": {}, "conditions": [], "exhaustion": 0,
               "deathSaves": {"successes": 0, "failures": 0}, **said}
        out["hp"] = {"max": said["hp"]["max"], "current": hp or said["hp"]["max"], "temp": 0}
    else:
        out = {**now, **{k: said[k] for k in FIELDS if k in said and k != "toggles"}}
        out["toggles"] = {**(now.get("toggles") or {}), **(said.get("toggles") or {})}
        out["hp"] = dict(now.get("hp") or {})
    if hp is not None:
        if isinstance(hp, bool) or not isinstance(hp, int) or not 1 <= hp <= 1000:
            raise No("Hit points are a whole number from 1 to 1000.", 400)
        out["hp"]["override"] = hp
    return out


def columns_apart(laid: str) -> str | None:
    """A page with its columns one after the other, or None when it has none.

    `laid` is the page as it looks, with spaces for the room between its words.
    Read line by line, two columns run through each other, and "her brother" on
    the right has what the hero on the left is. A table of labels and values
    looks the same but has single words on one side: that is read across.
    """
    lines = [ln.rstrip() for ln in laid.split("\n") if ln.strip()]
    ends = Counter()
    for ln in lines:
        for gap in re.finditer(r"(?<=\S) {3,}(?=\S)", ln):
            ends[gap.end()] += 1
    if not ends:
        return None
    # The right column begins at one place, give or take a letter.
    at = max(ends, key=lambda x: (ends[x - 1] + ends[x] + ends[x + 1], ends[x]))
    out, left, right, both, words = [], [], [], 0, [0, 0]

    def done():
        for side in (left, right):
            if side:
                # A sentence may go on at the top of the next column.
                out.append("\n".join(side) + ("" if side is left and right and re.search(r"[a-z,] [a-z]+,?$", side[-1]) else "\n"))
            side.clear()
    for ln in lines:
        cut = next((g for g in re.finditer(r"(?<=\S) {3,}(?=\S)", ln) if abs(g.end() - at) < 2), None)
        lead = len(ln) - len(ln.lstrip())
        if cut:
            both += 1
            for n, (side, part) in enumerate(((left, ln[:cut.start()]), (right, ln[cut.end():]))):
                side.append(part.strip())
                words[n] += len(re.findall(r"[^\W\d_]{2,}|\d+", part))
        elif abs(lead - at) < 2:
            right.append(ln.strip())
        elif len(ln) <= at:
            left.append(ln.strip())
        else:
            done()
            out.append(ln.strip())
    done()
    return "\n".join(out) if both >= 3 and min(words) >= both * 1.7 else None


def _laid(page) -> str:
    """The page as it looks, or nothing: some pages cannot be laid out, and their plain words do."""
    try:
        return page.extract_text(extraction_mode="layout", layout_mode_space_vertically=False) or ""
    except Exception:                                          # noqa: BLE001
        return ""


MOST_CELLS, MOST_PLACED = 1000, 4000  # of one page, and of all
MOST_DRAWN = 4_000_000                # bytes of what draws one page


def _marks(path: Path, pages: int, until: float, tick):
    """Each letter of each page with its place: [(x, y down from the top, width, size, letter)].

    pdfplumber's own reader, without its lines and pictures, which take long
    and say nothing here. It follows drawings inside drawings, and those are
    what the boxes of a sheet become when it is printed to a PDF.
    """
    from pdfminer.converter import PDFLayoutAnalyzer           # noqa: PLC0415
    from pdfminer.layout import LTChar                         # noqa: PLC0415
    from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager  # noqa: PLC0415
    from pdfminer.pdfpage import PDFPage                       # noqa: PLC0415
    got = []

    class Letters(PDFLayoutAnalyzer):
        def paint_path(self, *_a, **_k):
            pass

        def render_image(self, *_a, **_k):
            pass

        def receive_layout(self, ltpage):
            top, left, look = ltpage.y1, ltpage.x0, [ltpage]
            while look and len(got) < 40_000:
                for item in look.pop():
                    if isinstance(item, LTChar):
                        # What stands on its side is an ornament, and would lie across the lines.
                        if item.upright and item.size > 0.5:
                            got.append((item.x0 - left, top - item.matrix[5], item.x1 - item.x0, item.size, item.get_text()))
                    elif hasattr(item, "__iter__"):
                        look.append(item)
    shared = PDFResourceManager()
    interpreter = PDFPageInterpreter(shared, Letters(shared))
    with path.open("rb") as fh:
        for n, page in enumerate(PDFPage.get_pages(fh, maxpages=pages)):
            if time.monotonic() > until:
                return
            if sum(len(c.get_data()) for c in page.contents if hasattr(c, "get_data")) <= MOST_DRAWN:
                interpreter.process_page(page)
            tick(n + 1)
            yield got
            got = []


def _marks_plain(reader, pages: int, until: float, tick):
    """The same without pdfplumber: pieces of text, their width by guess."""
    for n in range(pages):
        got = []
        page = reader.pages[n]
        top = float(page.mediabox.top)

        def visit(text, cm, tm, _font, size, got=got, top=top):
            if len(got) < 20_000 and text.strip():
                x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                tall = abs(size * (tm[3] * cm[3] or 1)) or 10
                for i, line in enumerate(text.strip("\n").split("\n")):
                    got.append((x, top - y + i * tall, len(line) * tall * 0.5, tall, line))
        if time.monotonic() > until:
            return
        page.extract_text(visitor_text=visit)
        tick(n + 1)
        yield got


def cells(marks: list) -> list:
    """Letters put together: [[x, y, width, size, text]], one for what stands on a line without a gap."""
    marks = [m for m in marks if all(-20_000 < v < 20_000 for v in m[:4])]
    marks.sort(key=lambda m: (m[1], m[0]))
    lines, out = [], []
    for m in marks:
        # The same line, give or take: a big number beside small words has its own foot.
        if lines and m[1] - lines[-1][0][1] < 0.2 * min(m[3], lines[-1][0][3]):
            lines[-1].append(m)
        else:
            lines.append([m])
    for line in lines:
        line.sort(key=lambda m: m[0])
        now, end, gaps, space, last = None, 0.0, [], False, None
        for x, y, wide, size, text in line:
            if not text.strip():
                space = True
                continue
            if last and last[0] == text and abs(x - last[1]) < 0.15 * size:
                continue                                       # printed twice, to be bold
            gap = x - end
            if now is None or gap > 0.75 * size or gap < -1.5 * size or not 0.75 < size / now[3] < 1.34:
                if now:
                    out.append((now, gaps))
                now, gaps = [x, y, 0.0, size, ""], []
            elif space or gap > 0.17 * size:
                now[4] += " "
                gaps.append(gap)
            now[4] += text
            last, space, end = (text, x), False, x + wide
            now[2] = end - now[0]
        if now:
            out.append((now, gaps))
    done = []
    for (x, y, wide, size, text), gaps in out:
        # L E T T E R S set wide apart are one word.
        if len(gaps) > 2 and all(len(w) == 1 for w in text.split()):
            text = text.replace(" ", "")
        done.append([round(x, 1), round(y, 1), round(wide, 1), round(size, 1), text[:300]])
        if len(done) >= MOST_CELLS:
            break
    return done


def places(path: Path, reader, pages: int, tick) -> list:
    """The words of each page with their places. Empty when nobody can say."""
    until, left, out = time.monotonic() + 12, MOST_PLACED, []
    for how in (lambda: _marks(path, pages, until, tick), lambda: _marks_plain(reader, pages, until, tick)):
        try:
            for marks in how():
                out.append(cells(marks)[:left])
                left -= len(out[-1])
            return out
        except Exception:                                      # noqa: BLE001
            out, left = [], MOST_PLACED
    return out


SHEET_PICTURES, ONE_PICTURE = 60.0, 35.0    # seconds for the pictures of one sheet, and for one of them: a player stands and waits


def _off_the_pages(path: Path, tick) -> dict | None:
    """A sheet whose pages are pictures, read with the text recognition this
    computer has (tools/page_words.py). None when it has none, or it found nothing."""
    import page_words                                          # noqa: PLC0415
    at, end, over = [0], time.monotonic() + SHEET_PICTURES, threading.Event()

    def still_here():
        # A page of small print takes a slow computer long, and it is no reason to refuse the sheet.
        while not over.wait(10) and time.monotonic() < end + ONE_PICTURE:
            tick(at[0])

    def heard(n):
        if time.monotonic() > end:
            raise page_words.NoWords("It took too long.")
        if isinstance(n, int):
            at[0] = n
        tick(at[0])
    threading.Thread(target=still_here, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory(prefix="toon-sheet-") as td:
            copy = Path(td) / "words.pdf"
            if not page_words.engine() or page_words.add_words(path, copy, most=12, wait=ONE_PICTURE, at_once=4 if page_words.engine() == "tesseract" else 1, tick=heard)["words"] < 5:
                return None
            return read_pdf(copy, tick, again=True)
    except Exception:                                          # noqa: BLE001
        return None                        # whatever went wrong, the sheet can still be filled in by hand
    finally:
        over.set()


def read_pdf(path: Path, tick, again: bool = False) -> dict:
    """What a character sheet says: its boxes, its words, and in `laid` the
    words again as they stand on the page. `places` has them with where they
    stand (cells()), for the pages of a printed form. In the process of tools/pdf_guard.py,
    never in the server's own. `pictures` is there when its pages are pictures:
    "read" or "unread". `again`: this is the copy with the words."""
    from extras import READ_PDF, require                       # noqa: PLC0415
    require(READ_PDF[:1], "Reading a character PDF")
    from pypdf import PdfReader                                # noqa: PLC0415
    with path.open("rb") as fh:
        reader = PdfReader(fh)
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("locked")
        boxes, left = {}, 400_000

        def put(name, value):
            nonlocal left
            if name is None or value is None or len(boxes) >= 6000 or left <= 0 or str(name)[:120] in boxes:
                return
            words = str(value)[:6000].replace("\r\n", "\n").replace("\r", "\n").strip()
            if words and words != "/Off":
                boxes[str(name)[:120]] = words
                left -= len(words)
        for name, box in (reader.get_fields() or {}).items():
            put(name, box.get("/V"))
        # The best known export has its boxes on the pages, and no list of them in the file.
        for page in reader.pages[:60]:
            for note in page.get("/Annots") or []:
                note = note.get_object()
                if note.get("/Subtype") == "/Widget":
                    put(note.get("/T"), note.get("/V"))
        tick(0)
        count, text, laid = len(reader.pages), [], []
        until = time.monotonic() + 10
        for n in range(min(count, 12)):
            page = reader.pages[n]
            text.append(page.extract_text() or "")
            tick(n + 1)
            # With boxes nobody reads the page, and laying out takes as long again.
            if len(boxes) <= 5 and len(text[-1]) <= 30_000 and time.monotonic() < until:
                laid.append(_laid(page)[:60_000])
                text[-1] = columns_apart(laid[-1]) or text[-1]
                tick(n + 1)
        placed = places(path, reader, min(count, 12), tick) if len(boxes) <= 5 else []
    import page_words                                          # noqa: PLC0415
    # A sheet that was scanned, or photographed: its words are read off the pages.
    if not boxes and count and not again and len("".join("".join(text).split())) < 25 * min(count, 12):
        read = _off_the_pages(path, tick)
        if read:
            return {**read, "pictures": "read", "pages": count}
        return {"boxes": {}, "text": "\n".join(text)[:120_000], "laid": "", "places": [], "pages": count, "pictures": "unread" if page_words.engine() else "none"}
    return {"boxes": boxes, "text": "\n".join(text)[:120_000], "laid": "\n\n".join(laid)[:120_000], "places": placed, "pages": count}
