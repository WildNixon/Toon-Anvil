"""Split a mixed homebrew PDF into typed content files.

    python tools/split_pdf.py inbox/your-compendium.pdf
    python tools/split_pdf.py --all
    python tools/split_pdf.py --compare book.pdf    the book's own contents against what was found in it


Homebrew PDFs are rarely one thing. A single Unearthed Arcana carries
subclasses, spells and equipment in one document; a community archive carries
forty subclasses. Feeding the whole file to the subclass analyser produces
nonsense, so this classifies each block first and routes it.


Classification is SIGNATURE-based, the same approach srd_convert.py uses:

    spell        "Casting Time:" with a Range or Duration line
    magic item   a rarity plus an item category, or "requires attunement"
    monster      Armor Class + Hit Points + a STR/DEX/CON run
    feat         "Prerequisite:" near the top of a block
    species      "Ability Score Increase" with Age/Size/Speed traits
    subclass     level-gated feature phrasing ("At 3rd level", "Beginning at")
    equipment    a cost-and-weight table row shape

Subclasses are found by the looks of the page first (pdf_layout), and in a book
of whole classes by its chapters (pdf_chapters). That book's invocations,
infusions and talents go to class_options.json, each with its class.

Spells are found by the looks of the page too (pdf_spells), each whole: spell.json
has its text, and its fields as a record of the app. So are species, backgrounds,
feats, magic items, lists of goods, creatures in a tight table and the book's own rules
(pdf_things). For feats, species, items and goods the words alone are no longer enough.

A book for another game (pdf_games) is said to be one, and all of it goes to
unclassified.json unless the user says that it is fifth edition.


Output goes to library/extracted/<pdf-stem>/ as one JSON file per type. The app
lists them, subclasses too, under "From your PDFs".


Everything that does NOT classify is written to unclassified.json rather than
dropped. A splitter that silently discards what it does not understand is how
you end up believing a 40-subclass archive contained 6.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_book                                             # noqa: E402
import pdf_chapters                                         # noqa: E402
import pdf_class                                            # noqa: E402
import pdf_folk                                             # noqa: E402
import pdf_games                                            # noqa: E402
import pdf_layout                                           # noqa: E402
import pdf_names                                            # noqa: E402
import pdf_options                                          # noqa: E402
import pdf_parts                                            # noqa: E402
import pdf_places                                           # noqa: E402
import pdf_rest                                             # noqa: E402
import pdf_same                                             # noqa: E402
import pdf_spells                                           # noqa: E402
import pdf_things                                           # noqa: E402


ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = ROOT / "inbox"
OUT_ROOT = ROOT / "library" / "extracted"
INBOX = ROOT / "inbox"

# One more with every change to what comes out. A book read by an older one is
# read again when it is opened (shelf.refresh).
VERSION = 12
NUMBERS = re.compile(r"\barmor class\b.*\bhit points\b.*\bspeed\b.*\bstr\b.*\bdex\b.*\bcha\b", re.I | re.S)
SLOTS = re.compile(r"^\W*(?:\d+|at will|one|two|three|four)\s*(?:spell )?slots?\W*$", re.I)


DMG = ("Acid|Bludgeoning|Cold|Fire|Force|Lightning|Necrotic|Piercing|Poison|"
       "Psychic|Radiant|Slashing|Thunder")
RARITY = "common|uncommon|rare|very rare|legendary|artifact"
ITEM_KIND = ("wondrous item|weapon|armor|ring|rod|staff|wand|potion|scroll|"
             "ammunition")
LEVEL_RE = re.compile(
    # Three phrasings occur in the wild and all three matter:
    #   "Level 3:"                      2024 style
    #   "At 3rd level" / "Beginning at" 2014 style
    #   "5th level Wyrmforger feature"  bare subheading, very common
    # The prefix is OPTIONAL. Requiring it missed all 295 feature markers in
    # Armokil's archive, which is why a 39-subclass document read as one.
    # The ordinal-to-"level" joint accepts a hyphen: official UA titles its
    # features "3rd-level College of Eloquence feature", and the whitespace-
    # only form missed every one of them.
    r"Level\s+(\d+)\s*:"
    r"|(?:(?:at|beginning at|starting at|when you reach)\s+)?"
    r"(\d+)(?:st|nd|rd|th)[-\s]+level",
    re.I)


def level_of(text: str, default: int = 3) -> int:
    """First level referenced in the text, whichever phrasing it uses."""
    m = LEVEL_RE.search(text)
    if not m:
        return default
    raw = m.group(1) or m.group(2)
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return default
    return n if 1 <= n <= 20 else default


# --------------------------------------------------------------------------
# extraction
# --------------------------------------------------------------------------


def _pick_gutter(words: list[dict], left: float, right: float):
    """The gutter DECISION, split from the pdfplumber glue so the selftest
    can feed it synthetic word boxes.

    A vertical band through the middle of the page that no word crosses is
    essentially always a real gutter - running prose spans the centre. The
    old rule additionally demanded a near-balanced word split (>0.35), which
    rejected the Monster Manual's commonest layout: art in one column, a
    statblock in the other. Every such page then extracted with its columns
    ZIPPED line-by-line, which is where "Languages Infernal, telepathy
    120ft. The creature then makes a DC 17 Dexterity saving throw" came
    from. Balance is now only a tiebreak; the gate is that both sides hold
    enough words to be columns at all.
    """
    if len(words) < 40:
        return None
    width = right - left
    if width <= 0:
        return None

    # A few words may legitimately STRADDLE the gutter: a full-width
    # small-caps title crosses it on exactly the pages that need the split
    # most, and demanding zero crossers left those pages line-zipped. But
    # only TITLE-SIZED words are forgiven - an ordinary body-height word
    # crossing the candidate is real evidence of single-column prose, and
    # forgiving those cut an adventure's statblocks in half vertically.
    def _h(w):
        return w.get("bottom", 0) - w.get("top", 0)

    heights = sorted(_h(w) for w in words)
    median_h = heights[len(heights) // 2] or 1.0

    best = None
    for frac in [0.40 + i * 0.01 for i in range(21)]:
        x = left + width * frac
        crossers = [w for w in words if w["x0"] < x < w["x1"]]
        body = sum(1 for w in crossers if _h(w) < 1.5 * median_h)
        if body == 0 and len(crossers) <= 3:
            l_n = sum(1 for w in words if w["x1"] <= x)
            r_n = sum(1 for w in words if w["x0"] >= x)
            if l_n < 8 or r_n < 8:
                continue
            balance = min(l_n, r_n) / max(l_n, r_n)
            if best is None or (len(crossers), -balance) < (best[1], -best[2]):
                best = (x, len(crossers), balance)
    return best[0] if best else None


def _column_split(page):
    """Find the x of a two-column gutter, or None for single-column pages.

    D&D documents are overwhelmingly two-column, and naive extraction reads
    across the gutter: Armokil's archive produced lines like "create new ones,
    at As an action, so long as you have", which is column one and column two
    welded together. Every downstream heuristic then fails on text that is not
    actually a sentence.
    """
    words = page.extract_words(use_text_flow=False, keep_blank_chars=False)
    return _pick_gutter(words, float(page.bbox[0]), float(page.bbox[2]))


def _scatter_score(text: str) -> float:
    """Case alternations inside words, per thousand characters.

    Zipped text - two overlapping streams merged character by character -
    reads "This pYlayStesTt dIocCum ent". Real prose almost never puts a
    capital between two lowercase letters mid-word, so the rate of that
    pattern is a direct, text-level detector for the pathology. Clean pages
    measure near zero; a zipped page measures in the tens.
    """
    if not text:
        return 0.0
    hits = len(re.findall(r"[a-z][A-Z][a-z]", text))
    # ALL-CAPS scatter has no lowercase at all, so the alternation pattern
    # is blind to it - "M S (R )" scored zero and one page kept its salad.
    # Isolated single-capital pairs are its signature; they weigh double
    # because they cluster in short heading lines. A stray initialism in
    # clean prose cannot open the gate alone, and even if it did, the
    # halving guard holds: rebuilding clean text reproduces the same pairs.
    hits += 2 * len(re.findall(r"\b[A-Z]\s+[A-Z]\b(?!\w)", text))
    return hits * 1000.0 / max(1, len(text))


def _window_scatter(text: str, span: int = 300) -> float:
    """The scatter score of the WORST span-sized window of the text."""
    if len(text) <= span:
        return _scatter_score(text)
    step = span // 2
    return max(_scatter_score(text[i:i + span])
               for i in range(0, len(text) - step, step))


def _lines_from_chars(chars: list[dict]) -> str:
    """Rebuild text by clustering glyphs on their BASELINE, not their top.

    Two failure modes share one cure. A small-caps heading draws its initial
    as a LARGE glyph - different top, same baseline as the rest of the word -
    and top-clustering strands the initials on their own line ("M S ARRIOR
    OF THE YSTIC RTS ONK"). Some UA PDFs also carry two text streams offset
    by under two points; their TOPS fall within the default tolerance, so
    the two texts zip together character by character, but their BASELINES
    differ cleanly. Clustering on bottom with a tight tolerance merges the
    initial into its word and separates the overlapped streams into their
    own lines.

    Known cost, accepted: a three-line drop cap shares a baseline with the
    LAST line it spans, so its letter lands there rather than on the first -
    one stray letter, against whole paragraphs of zip.

    The baseline is read from the char's text matrix (matrix[5], the y
    translation), NOT from `bottom`: bottom is the glyph BOX, and a 29pt
    initial's box dips several points deeper than its 15pt neighbours on
    the very same baseline, which kept the initials stranded. The matrix
    is in bottom-up PDF space, so lines sort descending.
    """
    real = [c for c in chars if str(c.get("text") or "").strip("\x00")]
    if not real:
        return ""
    use_matrix = bool(real[0].get("matrix"))

    def baseline(c):
        return c["matrix"][5] if use_matrix else -c["bottom"]

    orderable = sorted(real, key=lambda c: -baseline(c))
    lines: list[list[dict]] = []
    for c in orderable:
        if lines and abs(baseline(c) - baseline(lines[-1][-1])) <= 1.0:
            lines[-1].append(c)
        else:
            lines.append([c])
    out = []
    for line in lines:
        line.sort(key=lambda c: c["x0"])
        parts = []
        prev = None
        for c in line:
            if prev is not None:
                gap = c["x0"] - prev["x1"]
                if gap > max(1.0, 0.22 * min(prev["size"], c["size"])):
                    parts.append(" ")
            parts.append(c["text"])
            prev = c
        out.append("".join(parts))
    return "\n".join(out)


def _region_text(region) -> str:
    """One column's text: the standard extraction unless it is ZIPPED.

    The baseline rebuild only wins when the default output measures badly
    scattered AND the rebuild measures materially cleaner - so the twelve
    books that extract fine keep their exact bytes, and the gate cannot
    trade a good extraction for a different-but-equal one.
    """
    text = region.extract_text(layout=True) or ""
    # The score is taken over the WORST 300-char window, not the region
    # average: one scattered "LEVEL 3:" heading inside three thousand clean
    # characters dilutes to nothing region-wide, and those stranded
    # headings were exactly what kept slipping through. The halving guard
    # still protects clean regions - rebuilding clean text reproduces the
    # same words, so a CamelCase-driven window cannot halve.
    score = _window_scatter(text)
    if score > 8.0:
        rebuilt = _lines_from_chars(region.chars)
        if _window_scatter(rebuilt) < score / 2:
            return rebuilt
    return text


# Each visit to the library reads these files, so they must stay small enough
# for that. A book of 500 pages makes some 5 million letters.
MOST_TEXT = 60_000_000


def slug_for(name: str) -> str:
    """The folder of a document. Also for a name with no Latin letter in it."""
    stem = Path(name).stem
    return portable(re.sub(r"[^A-Za-z0-9._-]+", "-", stem).strip("-.")[:120].strip("-.")
                    or "pdf-" + hashlib.sha256(stem.encode("utf-8", "replace")).hexdigest()[:8])


def portable(name: str) -> str:
    """A name that Windows can make too. It has no : ? * and the like, no dot or
    space at the end, and it keeps CON, NUL, COM1 and some more for itself, also
    as "nul.txt"."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name).strip(" ").rstrip(" .")
    if re.match(r"(?i)(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9\u00b9\u00b2\u00b3])\s*(?:\.|$)", name):
        name = f"book-{name}"
    return name


def outline_of(pdf) -> list[dict]:
    """The PDF's own list of its parts: [{title, page, depth}]. Many have none, and a broken one is none."""
    from pdfminer.pdftypes import resolve1
    from pdfminer.psparser import PSLiteral
    try:
        at = {p.page_obj.pageid: p.page_number for p in pdf.pages}
        out = []
        for level, title, dest, action, _ in pdf.doc.get_outlines():
            if dest is None and action is not None:
                dest = (resolve1(action) or {}).get("D")
            if isinstance(dest, PSLiteral):
                dest = dest.name
            if isinstance(dest, (bytes, str)):
                dest = pdf.doc.get_dest(dest.encode() if isinstance(dest, str) else dest)
            dest = resolve1(dest)
            dest = resolve1(dest.get("D")) if isinstance(dest, dict) else dest
            page = at.get(getattr(dest[0], "objid", None)) if isinstance(dest, list) and dest else None
            words = " ".join(str(title or "").replace("\x00", "").split())
            if words:
                out.append({"title": words, "page": page, "depth": level - 1})
            if len(out) >= 5000:
                break
        return out
    except MemoryError:
        raise
    except Exception:                                  # noqa: BLE001
        return []


def extract_pages(path: Path, layout: list | None = None, tick=lambda at: None) -> list[str]:
    """Layout-aware page text, column by column. `layout` is given each page as
    pdf_layout reads it, and the text of such a page is made of those lines
    later (pdf_rest.page_texts); only one that pdf_layout cannot read is read
    here. `tick` is told how many pages there are, and then the number of each
    one done.

    pypdf reads glyphs in layout order, which interleaves columns and, on some
    documents, returns the encoded space glyph verbatim (UA_ModernMagic extracts
    every space as ")"). pdfplumber reconstructs spacing from glyph geometry and
    lets us crop each column, so the text comes out in reading order.
    """
    import pdfplumber

    pages: list[str] = []
    proved: dict = {}                      # fonts whose own codes one page has shown
    with pdfplumber.open(str(path)) as pdf:
        meta = pdf.metadata or {}
        tick(f"pages {len(pdf.pages)}")
        for number, page in enumerate(pdf.pages, start=1):
            tick(number - 1)
            harm = None
            try:
                page = pdf_layout.whole_sheet(page)
                harm = pdf_layout.damage(page)
                pdf_layout.plain_letters(page.chars, proved)
            except MemoryError:
                raise
            except Exception:                          # noqa: BLE001
                pass                                   # the page says for itself below what is wrong with it
            if layout is not None:
                try:
                    layout.append({**pdf_layout.read_page(page, number), "dots": pdf_spells.dots_of(page), "meta": meta})
                except MemoryError:
                    raise
                except Exception:                      # noqa: BLE001
                    layout.append({"failed": True})        # its words are put in below, as far as they can be had
                if harm and not layout[-1].get("failed"):
                    layout[-1]["broken"] = harm if layout[-1]["lines"] else "all"
                    layout[-1]["picture"] = False
                if not layout[-1].get("failed"):
                    pages.append("")
                    page.close()
                    continue
            try:
                gutter = _column_split(page)
            except MemoryError:
                raise
            except Exception:                          # noqa: BLE001
                gutter = None
            try:
                if gutter:
                    x0, top, x1, bottom = page.bbox
                    left_col = page.crop((x0, top, gutter, bottom))
                    right_col = page.crop((gutter, top, x1, bottom))
                    text = "\n".join([
                        _region_text(left_col),
                        _region_text(right_col),
                    ])
                else:
                    text = _region_text(page)
            except MemoryError:
                raise
            except Exception:                          # noqa: BLE001
                try:
                    text = page.extract_text() or ""
                except MemoryError:
                    raise
                except Exception:                      # noqa: BLE001
                    text = ""
            # layout=True pads with runs of spaces to preserve position; collapse
            # them so line content is comparable to any other adapter's output.
            text = re.sub(r"[ \t]{2,}", " ", text)
            text = "\n".join(ln.rstrip() for ln in text.split("\n"))
            pages.append(text)
            if layout is not None:
                layout[-1] = {**pdf_layout.plain_page(repair_spaces(text), number), "meta": meta}
            page.close()                   # a big book's letters are not all kept at once
        if layout:
            layout[0]["outline"] = outline_of(pdf)
    return pages


LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl",
             "\ufb03": "ffi", "\ufb04": "ffl"}


def repair_spaces(text: str) -> str:
    """Some PDFs encode the space glyph as punctuation.


    UA_ModernMagic extracts as "Unearthed)Arcana:)Modern)Magic)When)the" - every
    word is present, but each space is a ")". Without repairing this the whole
    document reads as one enormous token and nothing downstream can parse it.


    The tell is a character appearing far more often than any real punctuation
    would while actual spaces are almost absent.

    Repaired per RUN, not per page or per line.

    The corruption belongs to one FONT, so a two-column page can carry a broken
    sidebar beside a clean body column - and column splitting often merges the
    two into a single line, like:

        depend&on&a&character's&presence&in&an&urban& From 1st level, you are

    Any whole-line or whole-page test lets the clean half vouch for the broken
    half and the damage survives. UA_ModernMagic extracted a subclass literally
    named "Many&of&the&class&features&and&spells&in&this&article&" that way.

    So target the runs themselves: three or more word-tokens welded together by
    the same punctuation character with no spaces anywhere among them. Real
    prose never looks like that, and "Bob & Alice" has spaces around its
    ampersand, so it cannot match.
    """
    if not text:
        return text
    # How many welds it takes before a run is certainly corruption.
    #
    # "&" is the only one of these with real no-space usage in English - R&D,
    # AT&T - so it needs three tokens before we touch it. Nobody writes
    # "Bonus)Proficiencies", so one weld is already proof for the others, and
    # requiring three there left short headings mangled.
    MIN_WELDS = {"&": 2, ")": 1, "|": 1, "~": 1}

    # ")" only counts as a space when the document is using it as one, and the
    # tell is that closing parens massively outnumber opening ones. Without
    # this check, ordinary prose that lost a space - "(rounded down)applies" -
    # gets its closing paren eaten and the parentheses left unbalanced.
    if text.count(")") <= text.count("(") * 3 + 3:
        MIN_WELDS.pop(")")

    for ch, welds in MIN_WELDS.items():
        esc = re.escape(ch)
        text = re.sub(
            rf"\w+(?:{esc}[\w',.:;!?-]+){{{welds},}}{esc}?",
            lambda m: m.group(0).replace(ch, " ").rstrip(),
            text,
        )
    return text


def normalise(text: str) -> str:
    for lig, rep in LIGATURES.items():
        text = text.replace(lig, rep)
    text = repair_spaces(text)
    text = text.replace("\t", " ")
    text = text.replace("\u00a0", " ").replace("\u2019", "'")
    text = text.replace("\u2014", "-").replace("\u2013", "-")
    # PDF extraction frequently hyphen-breaks across lines.
    text = re.sub(r"(\w)-\n[ \t]*(?=[a-z])", r"\1", text)
    # Art boxes and page furniture leave runs of dozens of blank lines
    # (layout=True preserves vertical position). They carry nothing, and a
    # thirty-line void in the middle of a statblock reads as a chapter break
    # to every heuristic downstream.
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def blocks_from(pages: list[str]) -> list[dict]:
    """Split page text into candidate blocks on heading-shaped lines.


    With no markup, a heading is guessed from typography: a short, title-cased
    line that is not a sentence, followed by prose. This is the weakest link in
    the whole pipeline and the reason PDF is reported as low fidelity.
    """
    out = []
    for pageno, raw in enumerate(pages, start=1):
        text = normalise(raw)
        lines = text.split("\n")
        marks = []
        for i, line in enumerate(lines):
            t = line.strip()
            if not (3 <= len(t) <= 64):
                continue
            # A trailing colon is HEADING punctuation ("Quint Farm:",
            # "Upriver:") - a whole adventure produced two blocks because
            # every one of its headings ended this way. Sentence punctuation
            # still disqualifies.
            if t.endswith((".", ",", ";")):
                continue
            if not re.match(r"^[A-Z0-9]", t):
                continue
            words = t.split()
            if len(words) > 8 or t.count(")") > t.count("("):       # the second half of a condition is no title
                continue
            # Title-case convention lowercases connectors, so they must not
            # count against the caps ratio: "College of the Gym" is 2/4 the
            # naive way and a perfectly good heading - as is every "Path of
            # the X" subclass name in the game.
            connectors = {"of", "the", "and", "a", "an", "or", "in", "to"}
            counted = [w for w in words if w.lower() not in connectors]
            caps = sum(1 for w in counted if re.match(r"^[A-Z0-9(]", w))
            if caps / max(1, len(counted)) < 0.55:
                continue
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            # A size-and-type line under a caps heading is a creature header
            # no matter how short it runs - "Tiny beast, Unaligned" is 21
            # characters and the 25-char floor was eating the creature name.
            if len(nxt) < 25 and not SIZE_LINE.match(nxt):
                continue
            marks.append(i)

        # No text left behind. Text before the first heading - or a whole
        # page with no heading-shaped line at all - used to VANISH, which
        # broke the splitter's own credo (unclassified is kept, silence is
        # not) and put a floor under every downstream number: the census
        # cannot count a statblock the block stream never carried.
        if not marks:
            body = text.strip()
            if len(body) >= 60:
                out.append({"title": "", "text": body, "page": pageno,
                            "chars": len(body), "untitled": True})
            continue
        lead = "\n".join(lines[:marks[0]]).strip()
        if len(lead) >= 60:
            out.append({"title": "", "text": lead, "page": pageno,
                        "chars": len(lead), "untitled": True})

        for j, at in enumerate(marks):
            end = marks[j + 1] if j + 1 < len(marks) else len(lines)
            body = "\n".join(lines[at + 1:end]).strip()
            # Short bodies are NOT discarded any more: a statblock's own
            # label lines ("Armor Class 17" over a one-line body) are
            # heading-shaped, and dropping them deleted the very lines the
            # stitcher needs. The 60-char floor now applies only to
            # untitled fragments above.
            if not body and not lines[at].strip():
                continue
            out.append({
                "title": lines[at].strip().rstrip(":"),
                "text": body,
                "page": pageno,
                "chars": len(body),

            })
    return stitch_statblocks(out)


# A statblock is one thing to a reader and several blocks to this splitter: the
# ability table, "Challenge", and every action name are all heading-shaped, so
# each starts a new block. On a real Monster Manual that left BUGBEAR as 116
# characters ending at "Speed 30ft." - correct AC and hit points, and no
# abilities, challenge rating or actions, because they were in the next four
# blocks. The parser was blamed for this before the cause was found.
STATBLOCK_START = re.compile(r"Armor Class\s*\d+", re.I)
STATBLOCK_END = re.compile(r"Challenge\s*[\d/]+|CR\s*[\d/]+", re.I)
# The size-and-type line every 5e statblock opens with ("Large aberration,
# Lawful Evil"). It is how the next creature's HEADER is told apart from one
# more action heading once the challenge rating has been seen.
SIZE_LINE = re.compile(
    r"^\s*(?:Tiny|Small|Medium|Large|Huge|Gargantuan)\b", re.I)
# Headings that continue a statblock rather than beginning something new.
CONTINUATION = re.compile(
    r"^\s*(?:actions?|reactions?|bonus actions?|legendary actions?|traits?"
    r"|lair actions?|regional effects?|villain actions?"
    r"|(?:str|dex|con|int|wis|cha)\b.*"
    r"|[A-Z][A-Za-z'()\-\d/ ]{0,40}\.?)\s*$",
)


def _starts_statblock(b: dict) -> bool:
    """The run's start signal, in the TITLE or the head of the text.

    blocks_from no longer discards short-bodied label blocks, so "Armor
    Class 17" now arrives as a block TITLE with a one-line body - the old
    text-only test never saw it.
    """
    return bool(STATBLOCK_START.search(b["title"])
                or STATBLOCK_START.search(b["text"][:400]))


def _is_name_block(b: dict) -> bool:
    """A creature-name heading directly above its statblock: a real name for
    a title (not a label or container) over a size line or nothing at all."""
    if not b.get("title") or is_heading_title(b["title"]):
        return False
    body = b["text"].strip()
    return not body or (len(body) <= 200 and bool(SIZE_LINE.match(body)))


def _name_shaped(line: str) -> bool:
    """A line that could be a creature's name heading."""
    t = line.strip()
    if not (2 <= len(t) <= 40) or len(t.split()) > 5:
        return False
    if t.endswith((".", ",", ";", ":")) or not re.match(r"^[A-Z0-9]", t):
        return False
    return not (is_heading_title(t) or SIZE_LINE.match(t))


def _rescue_name_from_tail(prev: dict):
    """Cut a creature name (and its size line) off the END of a block.

    In the Monster Manual, 209 of 216 refused AC-orphans were fully
    stitched statblocks whose NAME line sat at the tail of the preceding
    lore block or the previous page's last block - the statblock itself
    started at its Armor Class line, classify refused the label title, and
    a complete creature was lost for want of two lines. This fires only
    when a statblock run needs a name, and a heading directly above a
    statblock is almost always that name.

    Returns (name, size_line_or_None) and MUTATES prev, or None.
    """
    lines = prev["text"].rstrip().split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return None
    if SIZE_LINE.match(lines[-1].strip()) and len(lines) >= 2 \
            and _name_shaped(lines[-2]):
        size = lines.pop().strip()
        name = lines.pop().strip()
    elif _name_shaped(lines[-1]):
        size = None
        name = lines.pop().strip()
    else:
        return None
    prev["text"] = "\n".join(lines).rstrip()
    prev["chars"] = len(prev["text"])
    return name, size


def stitch_statblocks(blocks: list[dict]) -> list[dict]:
    """Re-join the pieces of a statblock into one block.

    Starts at a block whose title or head carries "Armor Class N", pulls the
    creature-NAME block back in from just above (its body is the size line,
    so it is never mistaken for a trailing action), and absorbs following
    blocks until the challenge rating has been seen AND a following block
    looks like a new creature rather than a continuation. Conservative on
    purpose: over-merging two creatures is worse than under-merging one, so
    a second "Armor Class" always ends the run, and so does the next
    creature's size line.
    """
    out: list[dict] = []
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if not _starts_statblock(b):
            out.append(b)
            i += 1
            continue

        merged = dict(b)
        # The start block's own title is content when it is a LABEL ("Armor
        # Class 17") - fold it into the text. A name title stays a title.
        if STATBLOCK_START.search(b["title"]):
            parts = [f"{b['title']}\n{b['text']}"]
        else:
            parts = [b["text"]]
        # Pull the creature's name back in from the block above - either a
        # whole name block, or a name line stranded at the tail of whatever
        # was emitted last (the page-break case).
        if out and _is_name_block(out[-1]) and b["page"] - out[-1]["page"] <= 1:
            name = out.pop()
            merged["title"] = name["title"]
            merged["page"] = name["page"]
            if name["text"].strip():
                parts.insert(0, name["text"])
        elif ((not merged["title"] or is_heading_title(merged["title"]))
                and out and b["page"] - out[-1]["page"] <= 1):
            rescued = _rescue_name_from_tail(out[-1])
            if rescued:
                merged["title"] = rescued[0]
                if rescued[1]:
                    parts.insert(0, rescued[1])
        seen_cr = bool(STATBLOCK_END.search(parts[0]))
        j = i + 1
        while j < len(blocks):
            nxt = blocks[j]
            # A second statblock always ends the run, whatever else is true -
            # and so does the next creature's header (a size line right under
            # a name-shaped title).
            if _starts_statblock(nxt):
                break
            if seen_cr and SIZE_LINE.match(nxt["text"]):
                break
            # Once the challenge rating has been seen, only continuation-shaped
            # headings keep the run going.
            if seen_cr and not CONTINUATION.match(nxt["title"]):
                break
            # Never swallow more than a couple of pages: a runaway merge would
            # turn a chapter into one "monster".
            if nxt["page"] - b["page"] > 2:
                break
            parts.append(f"{nxt['title']}\n{nxt['text']}")
            seen_cr = seen_cr or bool(STATBLOCK_END.search(nxt["text"]))
            j += 1

        merged["text"] = "\n".join(parts)
        merged["chars"] = len(merged["text"])
        merged["stitched"] = j - i
        out.append(merged)
        i = j
    return out


# --------------------------------------------------------------------------
# classification
# --------------------------------------------------------------------------


# Titles that are a section heading or an extraction fragment, never a record.
#
# Real output contained "STR DEX CON INT WIS CHA" and "Armor Class 18" filed as
# monsters, and "Spell Descriptions" and "ACTIONS" filed as spells. Each of
# those then PARSED, because the fields of the first real record inside the
# section were sitting right there - producing a confident, fully-covered,
# entirely wrong entry. Rejecting the container is the only honest fix; the
# records inside it are picked up as their own blocks.
HEADING_TITLE = re.compile(
    r"^\s*(?:"
    r"(?:spell|tattoo|item|monster|creature|feat|trait|action)s?\s+"
    r"(?:descriptions?|list|table|options?)"
    r"|new\s+(?:spell|item|monster|feat|species)s?"
    r"|actions?|reactions?|bonus actions?|legendary actions?|traits?"
    # A statblock or spell LABEL captured as a title - "Components: V, S",
    # "Prerequisite: 10th-level artificer", "Armor Class 18".
    r"|(?:armor class|hit points|speed|challenge|casting time|components?"
    r"|duration|range|prerequisite|target|classes|saving throw|hit)\b.*"
    r"|(?:str|dex|con|int|wis|cha)(?:\s+(?:str|dex|con|int|wis|cha)){2,}"
    # A phrase left hanging on a conjunction is the middle of a sentence.
    r"|.*\b(?:and|or|of|the|with|for|to|by|in|that|which)\s*"
    r")\s*$",
    re.I,
)

RUNS_INTO_PROSE = re.compile(r"\.\s+[A-Z]")


def is_heading_title(title: str) -> bool:
    """A container or a fragment, rather than the name of a thing."""
    t = (title or "").strip()
    if not t or len(t) < 3:
        return True
    # "Healing Touch (1/Day). The celestial touches..." is a captured line, not
    # a name. So is anything long enough to be a sentence.
    if len(t) > 60 or RUNS_INTO_PROSE.search(t):
        return True
    return bool(HEADING_TITLE.match(t))


AC_AT = re.compile(r"(?:^|\n)\W*(?:Armou?r Class|AC)\W*\d+", re.I)
HP_AT = re.compile(r"(?:^|\n)\W*(?:Hit Points|HP)\W*\d+", re.I)
SIZE_AND_KIND = re.compile(rf"(?:^|\n)\W*(?:{pdf_book.SIZES})\b[^.\n]{{0,40}}\b(?:{pdf_book.TYPES})s?\b[^.\n]{{0,70}}(?=\n|$)", re.I)


def _is_statblock(text: str) -> bool:
    """Two of a stat block's own lines, and what only a creature has.

    "A door has Armor Class 15 and Hit Points 18" is a sentence, and the friend that
    a feature calls has armour too. A run of abilities alone is mostly the head of a table."""
    lines = bool(AC_AT.search(text[:900])) + bool(HP_AT.search(text[:900]))
    scores = bool(re.search(r"\bSTR\b.{0,30}\bDEX\b.{0,30}\bCON\b", text, re.S))
    if LEVEL_RE.search(text) and not scores:
        return False
    more = scores or bool(SIZE_AND_KIND.search(text[:600])) or bool(re.search(r"(?:^|\n)\W*(?:Challenge|CR)\b\W*[\d\u00bc\u00bd\u215b]", text))
    return lines == 2 and more or scores and (lines > 0 or bool(re.search(r"(?:^|\n)\W*(?:Armor Class|Hit Points|Challenge)\b", text, re.I)))


def classify(block: dict) -> tuple[str, float, str]:
    """Return (kind, confidence, evidence)."""
    t = block["text"]
    title = block["title"]
    head = t[:600]

    # A block whose TITLE is a heading is a container, whatever its body looks
    # like. Checked first so the strong body signals below cannot override it.
    if is_heading_title(title):
        return "unclassified", 0.0, f"heading or fragment title: {title[:40]!r}"

    if re.search(r"Casting Time:", head, re.I) and re.search(
            r"\bRange:|\bDuration:", head, re.I):
        # More than one "Casting Time" means this is a run of spells, not a
        # spell. Splitting them is a separate job; claiming to be one of them
        # is worse than admitting we cannot tell.
        if len(re.findall(r"Casting Time:", t, re.I)) > 1:
            return "unclassified", 0.0, "several spells in one block"
        return "spell", 0.95, "Casting Time + Range/Duration"

    if re.search(r"requires attunement", t, re.I):
        return "magic_item", 0.9, "requires attunement"
    m = re.search(rf"\b({ITEM_KIND})\b[^.\n]{{0,40}}\b({RARITY})\b", head, re.I)
    if m:
        return "magic_item", 0.85, m.group(0)[:48]

    if _is_statblock(t) and not LEVEL_RE.search(title):
        # Same again: two AC lines means several statblocks ran together.
        if len(AC_AT.findall(t)) > 1:
            return "unclassified", 0.0, "several statblocks in one block"
        return "monster", 0.9, "AC + Hit Points"

    if re.search(r"Prerequisite:", head, re.I):
        return "feat", 0.85, "Prerequisite:"

    if re.search(r"Ability Score Increase", head, re.I) and re.search(
            r"\bAge\b|\bSize\b|\bSpeed\b", head, re.I):
        return "species", 0.85, "Ability Score Increase + Age/Size/Speed"

    if LEVEL_RE.search(t):
        return "subclass_feature", 0.75, LEVEL_RE.search(t).group(0).strip()
    # 2020-era UA puts the level marker in the SUBHEADING and writes pure
    # prose beneath it - "3rd-level Oath of the Kiln feature" over a body
    # with no level phrasing at all. Reading only the body dropped whole
    # subclasses with perfect names into unclassified.
    if LEVEL_RE.search(title):
        return "subclass_feature", 0.7, f"level in title: {title[:40]}"

    # Equipment tables survive extraction as cost/weight runs.
    if re.search(r"\b\d+\s*(?:gp|sp|cp)\b", t, re.I) and re.search(
            r"\b\d+(?:\.\d+)?\s*lb", t, re.I):
        return "equipment", 0.6, "cost + weight"

    if re.search(rf"\d+d\d+\s+({DMG})\s+damage", t, re.I):
        return "mechanic", 0.4, "damage expression, type unclear"

    return "unclassified", 0.0, ""


# --------------------------------------------------------------------------
# subclass assembly
# --------------------------------------------------------------------------


CLASSES = ["barbarian", "bard", "cleric", "druid", "fighter", "monk",
           "paladin", "ranger", "rogue", "sorcerer", "warlock", "wizard",
           "artificer", "blood hunter", "mystic"]


SUBCLASS_HINT = re.compile(
    r"\b(path|college|domain|circle|archetype|oath|conclave|school|patron|way|"
    r"order|tradition|discipline|creed|bloodline|origin)\b", re.I)


# A TITLE that is the name of a subclass: "College of Kilns", "Salt
# Domain", "Oath of the Kiln". Both word orders 5e uses, bounded length so a
# sentence can't qualify. This is the shape the grouping census counts and
# the anchor detector matches - one regex, so the ruler and the assembler
# cannot drift apart.
SUBCLASS_NAME_SHAPE = re.compile(
    r"^\s*(?:"
    r"(?:Path|College|Circle|Oath|Order|School|Way|Warden)\s+of\s+"
    r"(?:the\s+)?[A-Z][A-Za-z'\- ]{2,32}"
    r"|[A-Z][A-Za-z'\- ]{2,32}\s+"
    r"(?:Domain|Patron|Archetype|Conclave|Tradition|Origin|Bloodline)"
    r")\s*$")

# 2026-format UA titles each subclass "WARRIOR OF THE MYSTIC ARTS (MONK)" -
# any name at all, with the class in parentheses. The parens are the
# strongest class signal there is, stronger even than the name's shape.
# Deliberately NOT anchored at the end: a sidebar heading can share the
# baseline and merge into the same line ("VESTIGE PATRON (WARLOCK) VESTIGE
# COMPANION"), and the trailing words must not cost the anchor.
CLASS_PAREN_ANCHOR = re.compile(
    r"^\s*([A-Z][A-Za-z'\- ]{2,40}?)\s*\("
    r"(barbarian|bard|cleric|druid|fighter|monk|paladin|ranger|rogue|"
    r"sorcerer|warlock|wizard|artificer)\)",
    re.I,
)

# The same format marks each feature "LEVEL 3: SPELLGUARD STRIKE" - the
# level rides the title, and the display name is what follows the colon.
LEVEL_TITLE_PREFIX = re.compile(r"^\s*LEVEL\s+\d+\s*:\s*", re.I)


def _display_name(raw: str) -> str:
    """ALL-CAPS headings become title case, connectors staying lowercase."""
    t = raw.strip()
    if not t or t != t.upper():
        return t
    small = {"of", "the", "and", "a", "an", "or", "in", "to"}
    words = []
    for i, w in enumerate(t.split()):
        lw = w.lower()
        words.append(lw if (i and lw in small) else lw.capitalize())
    return " ".join(words)


# What the name's own SHAPE says about the class. Only unambiguous forms are
# mapped - "Order of X" belongs to several classes and stays unmapped.
NAME_SHAPE_CLASS = [
    (re.compile(r"^Path of\b", re.I), "barbarian"),
    (re.compile(r"^College of\b", re.I), "bard"),
    (re.compile(r"\bDomain$", re.I), "cleric"),
    (re.compile(r"^Circle of\b", re.I), "druid"),
    (re.compile(r"^Way of\b", re.I), "monk"),
    (re.compile(r"^Oath of\b", re.I), "paladin"),
    (re.compile(r"\bConclave$", re.I), "ranger"),
    (re.compile(r"\b(?:Origin|Bloodline)$", re.I), "sorcerer"),
    (re.compile(r"\bPatron$", re.I), "warlock"),
    (re.compile(r"^School of\b", re.I), "wizard"),
]


# "3rd level Toymaker feature" / "15th-level Wyrmforger feature".
#
# This is the single best signal a community-authored PDF gives us, and it was
# being thrown away. Grouping by level ordering alone named subclasses after
# their FIRST FEATURE - a document full of "CLOCKWORK COMPANIONS" and "ARMOR
# REPLICATION" rather than Toymaker and Wyrmforger - and split one subclass
# into several whenever the level run was interrupted. In one real archive this
# phrasing names 103 of 117 features.
SUBCLASS_IN_TEXT = re.compile(
    r"\b\d+\s*(?:st|nd|rd|th)[-\s]+level\s+"
    r"([A-Z][A-Za-z'’\-]*(?:\s+[A-Z][A-Za-z'’\-]*){0,3}?)\s+feature",
    re.I,
)


# A bonus-spell table row survives extraction as "3 Detect Magic, Shield" -
# a level and a letters-heavy list. Spell-slot rows ("10 7 4 3 - -") are
# digits and dashes and do not qualify.
SPELL_ROW = re.compile(r"^\s*(\d{1,2})(?:st|nd|rd|th)?\s+"
                       r"([A-Za-z][A-Za-z ,'/\-]{5,})\s*$")


def _collect_anchors(blocks: list[dict]) -> list[dict]:
    """Subclass anchors from the block stream, with their spell tables.

    Two heading styles anchor a subclass: a name-shaped title ("College of
    Kilns"), and the 2026 style "WARRIOR OF THE MYSTIC ARTS (MONK)" -
    where the parenthesised class is carried as an EXPLICIT class, the
    strongest signal there is. Spell-table rows that follow an anchor
    ("3 Detect Magic, Shield") attach to it as {level, spells}.
    """
    anchors: list[dict] = []

    def scan_rows(snippet: str) -> None:
        # Rows appear as block TITLES when the line after them was long
        # enough to mark, and inside block BODIES when it was not - both
        # happen in the same document. Every spell name is capitalised,
        # which is what keeps prose like "2 or lower (the target..." out.
        if not (anchors and snippet):
            return
        for line in snippet.split("\n"):
            row = SPELL_ROW.match(line.strip())
            if not row:
                continue
            spells = [s.strip() for s in row.group(2).split(",") if s.strip()]
            if (1 <= len(spells) <= 6
                    and all(s[0].isupper() and len(s) <= 30 for s in spells)):
                anchors[-1]["spellRows"].append(
                    {"level": int(row.group(1)), "spells": spells})

    for b in blocks:
        t = (b.get("title") or "").strip()
        if not t and not b.get("text"):
            continue
        m = CLASS_PAREN_ANCHOR.match(t)
        if m:
            anchors.append({"name": _display_name(m.group(1)),
                            "cls": m.group(2).lower(),
                            "page": b["page"], "order": b["order"],
                            "text": b["text"][:300], "spellRows": []})
            scan_rows(b["text"][:600])
            continue
        if SUBCLASS_NAME_SHAPE.match(t):
            anchors.append({"name": t, "cls": None,
                            "page": b["page"], "order": b["order"],
                            "text": b["text"][:300], "spellRows": []})
            scan_rows(b["text"][:600])
            continue
        if anchors and b["page"] - anchors[-1]["page"] <= 5:
            scan_rows(t)
            scan_rows(b["text"][:600])
    return anchors


def subclass_named_in(text: str) -> str | None:
    """The subclass this feature says it belongs to, if it says so at all."""
    m = SUBCLASS_IN_TEXT.search(text[:300])
    if not m:
        return None
    name = " ".join(m.group(1).split()).strip(" -'’")
    # "3rd level Optional feature" and friends name a category, not a subclass.
    if name.lower() in {"optional", "class", "subclass", "bonus", "additional"}:
        return None
    return name if 2 <= len(name) <= 40 else None


def assemble_subclasses(features: list[dict], doc_title: str,
                        anchors: list[dict] | None = None) -> list[dict]:
    """Group level-gated feature blocks into subclasses.

    Three signals, in order of trustworthiness:

    1. The text says which subclass it belongs to - "3rd level Toymaker
       feature". Explicit, so features are grouped by that name no matter how
       far apart they sit or how their levels run.
    2. An ANCHOR heading - a block titled like a subclass name ("College of
       Kilns") sitting above the features. Real documents are built this
       way, and ignoring the headings named groups after their first feature.
       A feature attaches to the nearest preceding anchor within five pages.
    3. Nothing says. Fall back to level ordering: a new subclass starts where
       the level sequence resets. Imperfect, and stated as such.

    Every result keeps its page range and records which signal named it, so a
    human can check the guesses and ignore the certainties.
    """
    anchors = sorted(anchors or [], key=lambda a: a["order"])
    named: dict[str, dict] = {}
    unnamed: list[dict] = []

    def anchor_for(f: dict):
        order = f.get("order")
        if order is None:
            return None
        best = None
        for a in anchors:
            if a["order"] < order and f["page"] - a["page"] <= 5:
                best = a
        return best

    for f in features:
        lvl = level_of(f["title"] + " " + f["text"][:300])
        entry = {
            "name": _display_name(LEVEL_TITLE_PREFIX.sub("", f["title"]))
            or f["title"],
            "level": lvl, "text": f["text"], "page": f["page"],
        }
        sub = subclass_named_in(f["text"]) or subclass_named_in(f["title"])
        source = "text"
        intro = ""
        cls_hint = None
        spell_rows: list = []
        if not sub:
            a = anchor_for(f)
            if a:
                sub, source, intro = a["name"], "anchor", a.get("text", "")
                cls_hint = a.get("cls")
                spell_rows = a.get("spellRows", [])
        if sub:
            key = re.sub(r"\s+", " ", sub.lower())
            g = named.setdefault(key, {
                "name": sub, "features": [], "firstPage": f["page"],
                "candidateNames": [sub], "nameSource": source,
                "introText": intro, "explicitClass": cls_hint,
                "spellRows": spell_rows,
            })
            g["features"].append(entry)
            g["firstPage"] = min(g["firstPage"], f["page"])
            g["lastPage"] = max(g.get("lastPage", f["page"]), f["page"])
            # In-text naming outranks an anchor for the same group.
            if source == "text" and g["nameSource"] == "anchor":
                g["nameSource"] = "text"
        else:
            unnamed.append(entry)

    # The same subclass can arrive under two names: the anchor heading says
    # "Path of the Dapper" while the in-text marker says "3rd level Dapper
    # feature". Merge a short key into the anchor key it suffixes - the
    # full name is the real one, and features carrying the short form are
    # confirmation, not a second subclass.
    for short in [k for k in list(named) if len(k) >= 4]:
        for full in list(named):
            if full != short and full.endswith(" " + short) \
                    and short in named and full in named:
                g_full, g_short = named[full], named.pop(short)
                g_full["features"].extend(g_short["features"])
                g_full["firstPage"] = min(g_full["firstPage"],
                                          g_short["firstPage"])
                g_full["lastPage"] = max(g_full.get("lastPage", 0),
                                         g_short.get("lastPage", 0))
                if g_short["nameSource"] == "text":
                    g_full["nameSource"] = "text"
                break

    groups: list[dict] = list(named.values())

    # Level-reset grouping, for whatever the text never claimed.
    current: dict | None = None
    last_level = 99
    for entry in unnamed:
        lvl = entry["level"]
        if lvl <= last_level or current is None:
            if current and current["features"]:
                groups.append(current)
            current = {
                "name": None, "features": [], "firstPage": entry["page"],
                "candidateNames": [], "nameSource": "inferred",
            }
        current["features"].append(entry)
        current["lastPage"] = entry["page"]
        if SUBCLASS_HINT.search(entry["name"]):
            current["candidateNames"].append(entry["name"])
        last_level = lvl
    if current and current["features"]:
        groups.append(current)

    out = []
    for g in groups:
        if len(g["features"]) < 2:
            continue
        # An inferred group is a GUESS assembled from level ordering alone.
        # Two stray level-marked blocks make a "subclass" out of noise - the
        # Monster Manual shipped one called SPELLCASTING that way. A guess
        # needs at least three features to be worth showing; a named or
        # anchored group has outside evidence and keeps the lower bar.
        if g.get("nameSource", "inferred") == "inferred" \
                and len(g["features"]) < 3:
            continue
        name = (g["name"] or (g["candidateNames"][0] if g["candidateNames"]
                              else g["features"][0]["name"]))
        # Class signals in order of strength: the 2026 anchor's own
        # parenthesised class beats everything; then the name's shape
        # ("College of X" is a bard's wherever the word bard hides); then
        # the anchor's intro prose; then the features' joined text - the
        # search that once called a cleric's domain a druid.
        cls = g.get("explicitClass")
        if not cls:
            cls = next((c for s, c in NAME_SHAPE_CLASS if s.search(name)),
                       None)
        if not cls:
            intro = str(g.get("introText") or "").lower()
            cls = next((c for c in CLASSES if c in intro), None)
        if not cls:
            joined = " ".join(f["text"] for f in g["features"])[:4000].lower()
            cls = next((c for c in CLASSES if c in joined), None)
        out.append({
            "id": re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"),
            "name": name,
            "class": cls,
            "kind": "subclass",
            "ruleset": "2014",
            "features": [{
                "id": re.sub(r"[^a-z0-9]+", "-", f["name"].lower()).strip("-"),
                "name": f["name"], "level": f["level"], "text": f["text"],
                "terms": [], "costs": [], "effects": [],
                "mappingStatus": "unmapped",

            } for f in sorted(g["features"], key=lambda x: x["level"])],
            "flavor": {"eyebrow": doc_title, "subtitle": "", "quote": "", "lede": []},
            "rollTables": [],
            # Bonus-spell rows that followed this group's anchor heading -
            # "3 Detect Magic, Shield" - in the app's own shape: the mapper
            # reads spellTable.byLevel and turns it into always-prepared
            # spells, so any other shape breaks staging.
            "spellTable": ({"byLevel": {str(r["level"]): r["spells"]
                                        for r in g["spellRows"]}}
                           if g.get("spellRows") else None),
            "designNotes": [],
            "pages": [g["firstPage"], g.get("lastPage", g["firstPage"])],
            "adapter": "pdf",
            "fidelity": "low",
            # Say which signal named this one. A group the document explicitly
            # labelled is a far stronger claim than one inferred from level
            # ordering, and giving both the same warning taught people to
            # ignore the warning.
            "nameSource": g.get("nameSource", "inferred"),
            "extractionWarning": (
                "Assembled from PDF text. The document names this subclass "
                f"explicitly, so its features are grouped by that name. Check "
                f"pages {g['firstPage']}-{g.get('lastPage')} for anything the "
                "text did not label."
                if g.get("nameSource") == "text" else
                "Assembled from PDF text. The document shows this name as a "
                "heading above these features, so they are grouped under it. "
                f"Check pages {g['firstPage']}-{g.get('lastPage')} in case a "
                "neighbouring subclass's features sat under the same heading."
                if g.get("nameSource") == "anchor" else
                "Assembled from PDF text. Nothing in the document says which "
                "subclass these features belong to, so the grouping is inferred "
                "from level ordering and may split or merge subclasses "
                f"incorrectly - check pages {g['firstPage']}-{g.get('lastPage')} "
                "against the original."
            ),
            "source": {"document": doc_title, "licenseUrl": None},

        })
    return out


# --------------------------------------------------------------------------
# selftest
# --------------------------------------------------------------------------
#
# Fixtures are rendered from the bundled SRD 5.2.1 monsters (CC-BY, ours to
# ship) - NEVER from extracted book text, which must stay out of the repo.
# Each case pins a property the pipeline holds today; a stage improvement
# lands together with the new case that proves it.


def _render_fixture(m: dict) -> str:
    """One SRD monster as conventional 2014-shaped statblock text."""
    lines = [
        f"{m['size']} {m['type']}, {m.get('alignment') or 'unaligned'}",
        f"Armor Class {m['ac']}",
        f"Hit Points {m['hp']} ({m.get('hitDice') or '1d8'})",
        f"Speed {m.get('speed') or '30 ft.'}",
        "STR DEX CON INT WIS CHA",
        " ".join(str(m["abilities"][k]["score"])
                 for k in ("str", "dex", "con", "int", "wis", "cha")),
    ]
    if m.get("skills"):
        lines.append(f"Skills {m['skills']}")
    if m.get("senses"):
        lines.append(f"Senses {m['senses']}")
    if m.get("languages"):
        lines.append(f"Languages {m['languages']}")
    lines.append(f"Challenge {m.get('crText') or m['cr']} (XP {m.get('xp') or 0})")
    for group in ("traits", "actions"):
        for entry in (m.get(group) or [])[:3]:
            lines.append(f"{entry['name']}.")
            lines.append(str(entry.get("text") or "")[:200])
    return "\n".join(lines)


def _srd_monsters(n: int = 3) -> list[dict]:
    fp = ROOT / "app" / "data" / "compendium" / "monsters.json"
    data = json.loads(fp.read_text(encoding="utf-8"))
    # Deterministic picks with traits AND actions, so fixtures have headings.
    rich = [m for m in data if (m.get("traits") and m.get("actions"))]
    return rich[:n]


def selftest() -> dict:
    """Pin the pipeline's honest properties on SRD-rendered fixtures."""
    cases = []

    def case(name: str, ok: bool, note: str = "") -> None:
        cases.append({"name": name, "ok": bool(ok), "note": note})

    mons = _srd_monsters(3)
    m0 = mons[0]

    # 1. FLIPPED from KNOWN_DEFECT_whole_statblock_shatters: a whole
    #    statblock under its name heading is now ONE classified monster
    #    carrying the creature's name. It used to shatter - every label line
    #    is heading-shaped, and the sub-60-char bodies between them were
    #    silently discarded, deleting the AC line before the stitcher could
    #    see a start signal. blocks_from now keeps every marked block and
    #    the stitcher starts on a title OR text signal and pulls the name
    #    block back in from above.
    page = f"{m0['name'].upper()}\n{_render_fixture(m0)}"
    blocks = blocks_from([page])
    monsters = [b for b in blocks if classify(b)[0] == "monster"]
    case("whole_statblock_is_one_monster",
         len(monsters) == 1
         and monsters[0]["title"].lower() == m0["name"].lower(),
         f"monsters={[b['title'] for b in monsters]}")

    # 1b. TWO statblocks on one page come out as two, each under its own
    #     name - the size line under a name heading is the boundary.
    page2 = (f"{m0['name'].upper()}\n{_render_fixture(m0)}\n"
             f"{mons[1]['name'].upper()}\n{_render_fixture(mons[1])}")
    blocks2 = blocks_from([page2])
    monsters2 = [b for b in blocks2 if classify(b)[0] == "monster"]
    case("two_statblocks_two_monsters",
         len(monsters2) == 2
         and {b["title"].lower() for b in monsters2}
         == {m0["name"].lower(), mons[1]["name"].lower()},
         f"monsters={[b['title'] for b in monsters2]}")

    # 1c. No text left behind: a page with no heading-shaped line at all
    #     still reaches the block stream (as an untitled block), so the
    #     census can count what it carries.
    plain = ("The road to the mill winds through fields of blighted wheat. "
             "Anyone searching the millhouse finds the ledger the smugglers "
             "kept, and the miller will talk if pressed politely.")
    lead_blocks = blocks_from([plain])
    case("headingless_page_survives",
         len(lead_blocks) == 1 and lead_blocks[0].get("untitled") is True
         and "ledger" in lead_blocks[0]["text"],
         f"blocks={len(lead_blocks)}")

    # 1e. The page-break case: the creature's name is the LAST line of one
    #     page and its statblock opens the next. The name is rescued off the
    #     previous block's tail; without it the statblock classifies under a
    #     label title and is refused - 209 of the Monster Manual's 216
    #     refused AC-orphans died exactly this way.
    lore = ("The old mill has stood empty for a decade, and the ferrymen "
            "refuse to moor within sight of it after dark. Those who ask "
            "in the village hear the same name whispered.")
    page_a = f"CHAPTER TWO\n{lore}\n{mons[2]['name'].upper()}"
    page_b = _render_fixture(mons[2])
    split_blocks = blocks_from([page_a, page_b])
    split_monsters = [b for b in split_blocks
                      if classify(b)[0] == "monster"]
    case("page_break_name_rescued",
         len(split_monsters) == 1
         and split_monsters[0]["title"].lower() == mons[2]["name"].lower(),
         f"monsters={[b['title'] for b in split_monsters]}")

    # 1d. Colon headings ("Quint Farm:") mark blocks - a whole adventure
    #     yielded two blocks because every heading ended with a colon.
    colon_page = ("Quint Farm:\nThe farmstead sits a mile east of the river "
                  "crossing, its barn newly burned and its well fouled.\n"
                  "Upriver:\nThe lumber camp pays double for an escort, and "
                  "the foreman knows more than he admits about the fires.")
    colon_blocks = blocks_from([colon_page])
    case("colon_headings_mark_blocks",
         len(colon_blocks) == 2
         and colon_blocks[0]["title"] == "Quint Farm"
         and colon_blocks[1]["title"] == "Upriver",
         f"titles={[b['title'] for b in colon_blocks]}")

    # 2. The stitcher rejoins a statblock fragmented at its action headings -
    #    the designed case: the run STARTS at a block whose head carries
    #    "Armor Class N".
    stat = _render_fixture(m0)
    at = stat.index("Challenge")
    head, tail = stat[:at], stat[at:]
    frag_blocks = [
        {"title": m0["name"].upper(), "text": head, "page": 1, "chars": len(head)},
        {"title": "Actions", "text": tail, "page": 1, "chars": len(tail)},
    ]
    stitched = stitch_statblocks(frag_blocks)
    case("fragmented_statblock_stitches",
         len(stitched) == 1
         and classify(stitched[0])[0] == "monster",
         f"blocks={len(stitched)}")

    # 3. Containers and label-fragments are refused, never parsed confidently
    #    from the first record inside them.
    for title in ("Spell Descriptions", "ACTIONS", "Armor Class 18",
                  "STR DEX CON INT WIS CHA"):
        k, _, _ = classify({"title": title, "text": _render_fixture(m0)})
        case(f"container_refused:{title[:20]}", k == "unclassified", k)

    # 4. Two creatures in one block is refused, not guessed at.
    two = {"title": m0["name"],
           "text": _render_fixture(mons[0]) + "\n" + _render_fixture(mons[1])}
    case("two_statblocks_refused", classify(two)[0] == "unclassified",
         classify(two)[2])

    # 5. Spells and items still classify from their own signatures.
    sp = {"title": "Mage Hand",
          "text": "Casting Time: 1 action\nRange: 30 feet\nDuration: 1 minute\n"
                  "A spectral hand appears."}
    case("spell_classifies", classify(sp)[0] == "spell", classify(sp)[2])
    it = {"title": "Cloak of Protection",
          "text": "Wondrous item, uncommon (requires attunement)\n"
                  "You gain a +1 bonus to AC and saving throws."}
    case("item_classifies", classify(it)[0] == "magic_item", classify(it)[2])

    # 6. The census regex used by tools/yield_eval.py counts rendered
    #    statblocks exactly - renderer and ruler must not drift apart.
    sys.path.insert(0, str(ROOT / "tools"))
    from yield_eval import CENSUS                        # noqa: PLC0415
    both = _render_fixture(mons[0]) + "\n" + _render_fixture(mons[1])
    case("census_counts_two", len(CENSUS.findall(both)) == 2,
         f"found={len(CENSUS.findall(both))}")

    # 7. Gutter decision on synthetic word boxes. The unbalanced case is the
    #    Monster Manual's bread and butter - art in one column, a statblock
    #    in the other - and rejecting its gutter zips the columns.
    def col(x0, x1, n, y0=50):
        return [{"x0": x0, "x1": x1, "top": y0 + i * 12,
                 "bottom": y0 + i * 12 + 10} for i in range(n)]
    balanced = col(40, 280, 40) + col(320, 560, 40)
    case("gutter_balanced_two_col",
         _pick_gutter(balanced, 0, 600) is not None, "")
    lopsided = col(40, 280, 60) + col(320, 560, 9)
    case("gutter_unbalanced_two_col",
         _pick_gutter(lopsided, 0, 600) is not None,
         "art-beside-statblock layout must still split")
    # Single-column prose: words span the centre, so no zero-crossing band.
    prose = [{"x0": 40 + (i % 4) * 130, "x1": 40 + (i % 4) * 130 + 140,
              "top": 50 + i * 12, "bottom": 50 + i * 12 + 10}
             for i in range(48)]
    case("gutter_single_col_refused",
         _pick_gutter(prose, 0, 600) is None, "")
    # A full-width TITLE straddles the gutter on exactly the pages that
    # need the split most - title-sized crossers must not veto it...
    spanned = (balanced
               + [{"x0": 250, "x1": 350, "top": 12, "bottom": 34},
                  {"x0": 260, "x1": 340, "top": 12, "bottom": 34}])
    case("gutter_survives_spanning_title",
         _pick_gutter(spanned, 0, 600) is not None, "")
    # ...but BODY-sized crossers are real evidence of one column, and even
    # a couple of them must refuse the split - forgiving those once cut an
    # adventure's statblocks in half vertically.
    body_crossed = (balanced
                    + [{"x0": 250, "x1": 350, "top": 300, "bottom": 310},
                       {"x0": 255, "x1": 345, "top": 420, "bottom": 430}])
    case("gutter_refused_on_body_crossers",
         _pick_gutter(body_crossed, 0, 600) is None, "")

    # --- subclass grouping, in the three styles real documents use -------

    def assemble_pages(pages: list[str]) -> list[dict]:
        # Mirrors split(): stream order annotated, anchors collected by the
        # same helper, both handed to the assembler.
        blocks = blocks_from(pages)
        for i, b in enumerate(blocks):
            b["order"] = i
        feats = [b for b in blocks if classify(b)[0] == "subclass_feature"]
        return assemble_subclasses(feats, "gym-fixture",
                                   _collect_anchors(blocks))

    # 2a. In-text naming (the Armokil style): "3rd-level Gymnast feature"
    #     as a subheading inside the feature text. This path has worked
    #     since the grouping shipped - pin it.
    # The subheading stays lowercase-'level' and unhyphenated, as Armokil
    # writes it - at 2/4 caps it is NOT heading-shaped, so it stays in the
    # feature body where subclass_named_in reads it.
    style_a = "\n".join([
        "IRON FIST",
        "3rd level Gymnast feature",
        "You gain a bonus to unarmed strikes while you are conscious of "
        "your breathing and footwork in every exchange.",
        "PERFECT BALANCE",
        "10th level Gymnast feature",
        "You can move along ropes and ledges at full speed, and standing "
        "up from prone costs you no movement at all.",
        "SPRING HEEL",
        "3rd level Tumbler feature",
        "Your jump distance doubles, and you can stand from prone as a "
        "reaction when a creature misses you with a melee attack.",
        "ROLLING RECOVERY",
        "14th level Tumbler feature",
        "When you fall, reduce the falling damage you take by an amount "
        "equal to five times your proficiency bonus, always.",
    ])
    groups_a = assemble_pages([style_a])
    case("grouping_in_text_names",
         {g["name"] for g in groups_a} == {"Gymnast", "Tumbler"}
         and all(g["nameSource"] == "text" for g in groups_a),
         f"names={sorted(g['name'] for g in groups_a)}")

    # 2b. FLIPPED from KNOWN_DEFECT_level_in_title_features_lost: the level
    #     marker in the TITLE and pure prose in the body - how 2020-era UA
    #     is written. classify() now reads the title too, and the name in
    #     the marker groups AND classes the result ("College of" = bard,
    #     wherever the word bard hides).
    style_b = "\n".join([
        "3rd-level College of the Gym feature",
        "You learn to turn an audience's applause into a palpable force "
        "that steadies your allies in the thick of a performance.",
        "6th-level College of the Gym feature",
        "Your routines sharpen into weapons; a flourish of the baton can "
        "drive an enemy back a step even when it misses you.",
        "14th-level College of the Gym feature",
        "Your grand finale leaves every foe that watches it dazzled and "
        "every friend emboldened beyond their ordinary limits.",
    ])
    groups_b = assemble_pages([style_b])
    case("level_in_title_features_assemble",
         len(groups_b) == 1
         and groups_b[0]["name"] == "College of the Gym"
         and groups_b[0]["nameSource"] == "text"
         and groups_b[0]["class"] == "bard"
         and [f["level"] for f in groups_b[0]["features"]] == [3, 6, 14],
         f"groups={[(g['name'], g.get('class')) for g in groups_b]}")

    # 2c. FLIPPED from KNOWN_DEFECT_anchor_name_lost: an anchor heading
    #     over bare "At 3rd level..." prose now names the group, and the
    #     shape of the name supplies the class.
    style_c = "\n".join([
        "College of the Gym",
        "Bards of this college treat the training hall as a stage and "
        "the drill as a performance worth an encore.",
        "STARLIT STEP",
        "At 3rd level, you learn to slide between training apparatus in "
        "a blur, and your Speed increases by ten feet.",
        "CHALKED HANDS",
        "At 6th level, you cannot be disarmed while you are conscious, "
        "and you have advantage on checks made to grip or climb.",
        "ENCORE",
        "At 14th level, when you finish a performance, one ally who "
        "watched it regains expended Bardic Inspiration immediately.",
    ])
    groups_c = assemble_pages([style_c])
    case("anchor_names_the_group",
         len(groups_c) == 1
         and groups_c[0]["name"] == "College of the Gym"
         and groups_c[0]["nameSource"] == "anchor"
         and groups_c[0]["class"] == "bard",
         f"groups={[(g['name'], g.get('nameSource')) for g in groups_c]}")

    # 2d. Two stray level-marked blocks with no name and no anchor are a
    #     GUESS, and a two-feature guess is noise - the Monster Manual
    #     shipped a "SPELLCASTING" subclass that way. Three or more still
    #     assemble as an inferred group.
    frag = "\n".join([
        "LOOSE END ONE",
        "At 3rd level, something entirely unrelated to a subclass "
        "happens in the middle of an adventure's boxed text.",
        "LOOSE END TWO",
        "At 6th level, another stray reference appears in a different "
        "chapter with no connection to the first.",
    ])
    case("two_feature_guess_dropped", len(assemble_pages([frag])) == 0,
         "")
    run4 = "\n".join([
        "OPENING STANCE",
        "At 3rd level, you adopt a stance that steadies your allies "
        "whenever you hold your ground beside them in a fight.",
        "MEASURED ADVANCE",
        "At 6th level, you may move through allied spaces freely and "
        "grant one ally the same freedom until your next turn begins.",
        "COUNTER TEMPO",
        "At 10th level, when an enemy misses you, you can lend your "
        "reaction to an ally so they may strike in your place instead.",
        "FINAL CADENCE",
        "At 14th level, once per rest you can grant every ally within "
        "thirty feet one immediate weapon attack as their tempo peaks.",
    ])
    groups_d = assemble_pages([run4])
    case("four_feature_run_still_infers",
         len(groups_d) == 1 and groups_d[0]["nameSource"] == "inferred",
         f"groups={len(groups_d)}")

    # --- overlapping-stream extraction (the small-caps scatter) ----------

    def ch(text, x0, ty, size, dip=0.0):
        # `dip` models the glyph BOX reaching below the shared baseline -
        # the bigger the glyph, the deeper its box - while matrix[5]
        # carries the true baseline.
        w = size * 0.55
        return {"text": text, "x0": x0, "x1": x0 + w, "size": size,
                "bottom": 900 - ty + dip,
                "matrix": (1, 0, 0, 1, x0, ty)}

    # 3a. A small-caps heading: the large initial shares its BASELINE with
    #     the smaller capitals even though its glyph BOX dips deeper, so
    #     matrix clustering reunites the word that box-bottom clustering
    #     strands as "W" + "ARRIOR".
    caps = [ch("W", 50, 700, 16, dip=3.2)] + [
        ch(letter, 60 + i * 6, 700, 11)
        for i, letter in enumerate("ARRIOR")]
    case("smallcaps_initial_rejoins_word",
         _lines_from_chars(caps).strip() == "WARRIOR",
         repr(_lines_from_chars(caps)))

    # 3b. Two text streams offset by under two points zip together under
    #     top-tolerance; their baselines differ, so they come out as two
    #     clean lines - both texts survive, neither mangles the other.
    run_a = [ch(c, 50 + i * 5, 700.0, 10) for i, c in enumerate("articles")]
    run_b = [ch(c, 51 + i * 5, 698.2, 10) for i, c in enumerate("playtest")]
    two = _lines_from_chars(run_a + run_b).split("\n")
    case("offset_streams_separate",
         len(two) == 2
         and [t.strip() for t in two] == ["articles", "playtest"],
         repr(two))

    # 3c. The scatter score tells zipped text from prose, and the GATE only
    #     fires on the zipped side - a clean page keeps its exact default
    #     extraction bytes.
    zipped = "This pYlayStesTt dIocCum ent iUs paBrt oCf aL seAriesS"
    prose = ("This playtest document is part of a series of articles that "
             "present material for the game.")
    case("scatter_score_separates",
         _scatter_score(zipped) > 8.0 and _scatter_score(prose) < 2.0,
         f"zipped={_scatter_score(zipped):.1f} prose={_scatter_score(prose):.1f}")

    # 3d. ALL-CAPS scatter has no lowercase, which left the alternation
    #     pattern blind - "M S (R )" scored zero and kept its salad. The
    #     single-capital-pair signal catches it, while ordinary title-case
    #     prose ("A Midsummer Night") stays cold.
    caps_salad = "M S (R )\nL 3:D M\nSteal magic to empower your strikes."
    caps_prose = ("A Midsummer Night performance earns the troupe a "
                  "standing ovation in the town square.")
    case("allcaps_scatter_detected",
         _window_scatter(caps_salad) > 8.0
         and _scatter_score(caps_prose) < 2.0,
         f"salad={_window_scatter(caps_salad):.1f} "
         f"prose={_scatter_score(caps_prose):.1f}")

    # 3e. The 2026 format, end to end: a "NAME (CLASS)" anchor over
    #     "LEVEL N: FEATURE" headings and a bonus-spell table row. The
    #     anchor names the group, the parens supply the class outright,
    #     the level prefix leaves the feature's display name, and the
    #     spell rows land as {level, spells}.
    style_d = "\n".join([
        "STORM CALLERS (MONK)",
        "These monks pull the sky down into their fists and pay for it "
        "in bruises and singed knuckles every single time.",
        "3 Thunderwave, Shield",
        "5 Gust of Wind, Shatter",
        "LEVEL 3: THUNDER FIST",
        "Your unarmed strikes crackle; once per turn you can deal an "
        "extra die of Lightning damage to a creature you hit.",
        "LEVEL 6: RIDE THE WIND",
        "You gain a Fly Speed equal to your walking speed until the end "
        "of your turn whenever you spend a Focus Point.",
        "LEVEL 10: EYE OF THE STORM",
        "Creatures of your choice within ten feet subtract your Wisdom "
        "modifier from damage they take from Lightning or Thunder.",
    ])
    groups_e = assemble_pages([style_d])
    ok_e = (len(groups_e) == 1
            and groups_e[0]["name"] == "Storm Callers"
            and groups_e[0]["class"] == "monk"
            and groups_e[0]["nameSource"] == "anchor"
            and [f["name"] for f in groups_e[0]["features"]]
            == ["Thunder Fist", "Ride the Wind", "Eye of the Storm"]
            and [f["level"] for f in groups_e[0]["features"]] == [3, 6, 10]
            and groups_e[0]["spellTable"]
            == {"byLevel": {"3": ["Thunderwave", "Shield"],
                            "5": ["Gust of Wind", "Shatter"]}})
    case("format_2026_assembles", ok_e,
         json.dumps([(g["name"], g.get("class"),
                      [f["name"] for f in g["features"]],
                      g.get("spellTable")) for g in groups_e])[:220])

    failed = [c for c in cases if not c["ok"]]
    return {"ok": not failed, "passed": len(cases) - len(failed),
            "failed": len(failed), "cases": cases}


# --------------------------------------------------------------------------
# driver
# --------------------------------------------------------------------------


# What a person calls each kind, one and many.
KIND_WORDS = {"monster": ("monster", "monsters"), "magic_item": ("magic item", "magic items"),
              "spell": ("spell", "spells"), "feat": ("feat", "feats"), "species": ("species", "species"),
              "equipment": ("piece of equipment", "pieces of equipment"), "class": ("whole class", "whole classes"),
              "class_options": ("class option", "class options"), "background": ("background", "backgrounds"),
              "goods": ("list of gear", "lists of gear"), "rule": ("rule of its own", "rules of its own")}


CARDINALS = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty"
LEVEL_NAME = re.compile(rf"^(?:level\s+(?:\d{{1,2}}|{CARDINALS.replace(' ', '|')})|(?:{pdf_layout.NTH})[- ]level)$", re.I)


def _unreadable(name: str) -> bool:
    """A name that a program misread in a scan: a word with no vowel or with a capital in its middle, or a sign that stands in no name."""
    words = re.findall(r"[^\s/-]+", name)
    odd = lambda w: re.search(r"[|~_\\{}<>*#=\u2022\u00a3-\u00bf\ufffd]|[a-z][A-Z](?!c)", w) and not re.match(r"(?:Mc|Mac|De|La|Le|Van)[A-Z]", w) \
        or len(re.sub(r"\W", "", w)) > 3 and re.fullmatch(r"\W*[^\W\d_aeiouyAEIOUY\u00c0-\u017f]+\W*", w)          # noqa: E731
    return not re.search(r"[A-Za-z]{3}", name) or any(odd(w) for w in words)


def _share(doc, rows) -> int:
    """How much of a book's words, in a hundred, no entry has."""
    count = lambda t: len(re.findall(r"[^\W\d_]{2,}", t))          # noqa: E731
    kept = sum(count(r["text"]) for r in rows if r.get("evidence") not in ("a list of contents", "a running title or a note at the foot"))
    return round(100 * kept / max(1, sum(count(ln.text) for ln in doc.lines)))


def _many(n: int, one: str, more: str) -> str:
    return f"{n} {one if n == 1 else more}"


def _unread(report: dict) -> str:
    """What of the book could not be read, and on which pages."""
    on, pages = pdf_rest.pages_in_words, report["pages"]
    maps = [m["page"] for m in (report.get("adventure") or report.get("places") or {}).get("maps", [])]
    out = ""
    runs = report.get("levelRuns") or []
    if report.get("catalogue"):
        out += " It has parts and hooks like an adventure, but holds more creatures and items than places, so it was read as a collection."
    if report.get("nameless"):
        n = report["nameless"]
        out += f" {_many(n, 'feature has', 'features have')} no name that could be found on the page, so {'it is' if n == 1 else 'they are'} called by {'its' if n == 1 else 'their'} level."
    if report.get("drawnTitles"):
        n = report["drawnTitles"]["count"]
        out += (f" The titles on {on(report['drawnTitles']['pages'])} are drawings, or their letters are kept in a way that does not say which they are, "
                f"so {_many(n, 'thing has', 'things have')} no name here and {'is' if n == 1 else 'are'} called by {'its' if n == 1 else 'their'} page.")
    for cls, page in report.get("lostLists") or []:
        out += f" The spell list of the {cls} on page {page} could not be read as a list, and its names are kept with the parts that are not recognised."
    left = report.get("leftTitles") or []
    if left:
        out += (f" {_many(len(left), 'title', 'titles')} among the class options {'was' if len(left) == 1 else 'were'} not taken for one: "
                + ", ".join(f"{t} (page {p})" for t, p in left[:4]) + (f" and {len(left) - 4} more" if len(left) > 4 else "") + ".")
    if report.get("firstLetters"):
        n = report["firstLetters"]
        out += f" {_many(n, 'text begins', 'texts begin')} without {'its' if n == 1 else 'their'} first letter, which is a drawing on the page and no letter in the file."
    if report.get("cutColumns"):
        out += f" A column runs off the paper on {on(report['cutColumns'])}, so its features cannot be read."
    if report.get("notes"):
        out += f" A note is written askew on {on(report['notes'])}. Its words are kept by themselves."
    if runs:
        n = len(runs)
        out += (f" {_many(n, 'run', 'runs')} of features by level on {on(sorted({r['page'] for r in runs}))} {'belongs' if n == 1 else 'belong'} to no class, "
                f"and {'is' if n == 1 else 'are'} kept with the parts that are not recognised.")
    long = report.get("long") or []
    if long:
        out += (f" {', '.join(f'{t} (page {p})' for t, p in long[:3])}{f' and {len(long) - 3} more' if len(long) > 3 else ''} {'runs' if len(long) == 1 else 'run'} over more than two pages, "
                f"so look whether {'it holds' if len(long) == 1 else 'they hold'} what comes after.")
    if report.get("share", 0) > 33:
        out += f" About {report['share']} percent of the words are in none of these, and are kept with the parts that are not recognised."
    if report["ocr"]:
        out += " The pages were scanned and their letters read by a program, so look over the words."
        if report.get("unreadable"):
            out += f" {_many(report['unreadable'], 'name looks', 'names look')} misread."
    bare = [] if not report["scanned"] else report.get("unread", [])
    if bare or report["scanned"]:
        n = report["scanned"]
        out += f" {_many(n, 'page is', 'pages are')} only pictures, and could not be read."
        if bare:
            out += f" {'It is' if len(bare) == 1 else 'They are'} {on(bare)}."
    elif report.get("cover"):
        out += " The cover is a picture."
    titled = [n for n in report.get("titled", []) if n not in maps]
    if titled[:1] == [1] and pages > 1:
        del titled[0]
        out += " The cover is a picture, and the words on it are kept."
    if titled:
        out += f" On {on(titled)} only a few words stand over a picture. Those words are kept, and what the picture shows is not read."
    if report.get("garbled"):
        out += f" The letters on {on(report['garbled'])} are kept in a way that does not say which letters they are, so {'that page' if len(report['garbled']) == 1 else 'those pages'} could not be read."
    broken = report.get("broken") or {}
    if broken.get("all"):
        said = on(broken["all"])
        out += f" {said[0].upper()}{said[1:]} could not be read."
    if broken.get("part"):
        out += f" The PDF is damaged on {on(broken['part'])}, so some words of {'that page' if len(broken['part']) == 1 else 'those pages'} may be missing."
    if broken.get("order"):
        out += f" Of {on(broken['order'])} only the bare words could be read. They are kept, but may stand in the wrong order."
    small = report.get("leftOut")
    if small and small["pages"]:
        out += f" {_many(small['count'], 'letter', 'letters')} on {on(small['pages'])} {'is' if small['count'] == 1 else 'are'} far too small to see or printed as in a mirror, and {'was' if small['count'] == 1 else 'were'} not read."
    lost = report.get("lostLetters")
    if lost and lost["pages"]:
        out += f" {_many(lost['count'], 'letter', 'letters')} on {on(lost['pages'])} could not be told, and {'stands' if lost['count'] == 1 else 'stand'} as \ufffd in the text."
    return out


def sentence(report: dict) -> tuple[str, str | None]:
    """(what came of a PDF, in one or two sentences; why nothing did, or None)."""
    pages, scanned = report["pages"], report["scanned"]
    book = report.get("adventure")
    look = _unread(report)
    if report.get("game"):
        return pdf_games.words(report["game"]) + look, "game"
    subs = report["subclasses"]
    parts = []
    tells = book or report.get("places")
    if tells:
        low, high = tells["levels"] or (None, None)
        maps = [m["page"] for m in tells["maps"]]
        if maps:
            look = (f" {'Maps are' if len(maps) > 1 else 'A map is'} on page{'s' if len(maps) > 1 else ''} "
                    + (f"{maps[0]} to {maps[-1]}" if len(maps) > 2 and maps[-1] - maps[0] == len(maps) - 1 else ", ".join(map(str, maps)))
                    + "." + look)
    if book:
        parts.append(f"an adventure: {book['title']}"
                     + (f" (level {low})" if low and low == high else f" (levels {low} to {high})" if low else "")
                     + f", {_many(book['sections'], 'section', 'sections')}")
    elif tells and tells["mostly"]:
        parts.append(f"a book of places: {tells['title']}, {_many(tells['sections'], 'section', 'sections')}")
    if len(subs) == 1:
        s = subs[0]
        parts.append(f"1 subclass: {s['name']} ({s['class'] or 'class not known'}, "
                     f"{_many(s['features'], 'feature', 'features')})")
    elif subs:
        parts.append(f"{len(subs)} subclasses: {', '.join(s['name'] for s in subs[:4])}"
                     + (f" and {len(subs) - 4} more" if len(subs) > 4 else ""))
    for k, n in report["written"].items():
        if k == "equipment" and report.get("goods"):
            priced = report["goods"]["priced"]
            parts.append(f"{_many(n, *KIND_WORDS['goods'])}{' with prices' if priced else ' without prices'} ({_many(report['goods']['things'], 'thing', 'things')})")
        elif k in KIND_WORDS:
            parts.append(_many(n, *KIND_WORDS[k]))
    if tells and not book and not tells["mostly"]:
        parts.append(f"{_many(tells['sections'], 'section', 'sections')} that tell{'s' if tells['sections'] == 1 else ''} of places")
    if parts:
        return f"Found {'; '.join(parts)}.{look}", None
    if report.get("form"):
        return (f"This is a filled-in character sheet, and it holds nothing for the library. What was typed into it is kept with the parts that are not recognised.{look}"), "nothing"
    if pages and len(report.get("garbled", [])) > 0.5 * pages:
        return ("Nothing found: the letters of this PDF are kept in a way that does not say which letters they are, so it cannot be read. "
                "Open it in your PDF reader and look for a way to recognise its text, or type the text in."), "scan"
    if pages and scanned >= pages:
        return ("Nothing found: every page of this PDF is a picture, so there are no letters to read. "
                "Scan it again with text recognition, or type the text in."), "scan"
    if pages and len((report.get("broken") or {}).get("all", [])) >= pages:
        return "Nothing found: no page of this PDF could be read. The file may be damaged, so try to open it in your PDF reader and save it once more.", "nothing"
    if report.get("namesOnly"):
        return (f"Nothing found in {_many(pages, 'page', 'pages')}. This is a list of {report['namesOnly']} names of subclasses that says where each is printed, "
                f"with nothing under them, so there is nothing to file.{look}"), "nothing"
    if report.get("byLevel"):
        return (f"Nothing found in {_many(pages, 'page', 'pages')}. The titles here are levels with the features a hero has at each, "
                f"and nothing names a class or a subclass that they could be filed as. The words are kept.{look}"), "nothing"
    if report.get("onlyNames"):
        return (f"Nothing found in {_many(pages, 'page', 'pages')}. This is a list: names and short entries, with no text beside them that says what each one does, "
                f"so there is nothing to file. The words are kept.{look}"), "nothing"
    # Why nothing came of it is not known: a list of prices, a table of creatures and a story all end here.
    by_words = report["written"].get("mechanic", 0)
    kept = (f" {_many(by_words, 'piece reads', 'pieces read')} like rules by {'its' if by_words == 1 else 'their'} words alone, and {'is' if by_words == 1 else 'are'} kept apart."
            if by_words else "")
    return (f"Nothing found in {_many(pages, 'page', 'pages')}. There is text, but nothing in it is set as this reader knows a class, a subclass, a spell, "
            f"a creature, a feat, an item or a list of goods. All of its words are kept with the parts that are not recognised.{kept}{look}"), "nothing"


def as_one_book(subclasses: list[dict], folder: str, title: str) -> None:
    """Each subclass has an id of its own in its book, and names the folder it
    lies in: two books can have one title. The app knows a saved one by both."""
    met: set[str] = set()
    for s in subclasses:
        first, n = s["id"], 1
        while s["id"] in met:
            n += 1
            s["id"] = f"{first}-{re.sub(r'[^a-z0-9]+', '-', s['class'].lower())}" if n == 2 and s["class"] else f"{first}-{n}"
        met.add(s["id"])
        s["source"] = {**s["source"], "document": folder, "title": title}


def _creatures(book: list[dict], chapters: list[dict]) -> list[dict]:
    """The creatures of a book that has whole classes too. Those among the features
    of a class are cut out best by the chapters; all the others only pdf_book knows,
    and what it knows has its numbers. Where both have one, pdf_book's is taken,
    unless it ran on into the text after it."""
    flat = lambda m: (pdf_layout._flat(m["title"]), m.get("page"))        # noqa: E731
    among = {flat(m): m for m in chapters}
    known = {flat(m): m for m in book if flat(m) not in among or len(m["text"]) < 1.5 * len(among[flat(m)]["text"]) + 100}
    # What holds the block of one that is known by its looks is the text around it ("Animals").
    whole = [(re.compile(rf"(?<!\w){re.escape(m['title'])}(?: CR [\d/]+)?\s+(?:{pdf_book.SIZES})\b", re.I), m.get("page")) for m in known.values() if m.get("record")]
    out = [*known.values(), *(m for at, m in among.items() if at not in known and (m.get("record") or not any(
        page == at[1] and name.search(m["text"]) for name, page in whole)))]
    return sorted(out, key=lambda m: m.get("page") or 0)


def _of_scrolls(sub: dict) -> bool:
    """Is this a list of things and no subclass? "Spell scroll (3rd level)" says the level of a spell, not of a hero."""
    things = sum(bool(re.search(r"\bspell scroll\b|\bpotion of\b", f["name"], re.I)) for f in sub["features"])
    return 2 * things >= len(sub["features"])


def _is_one_of(block: dict, found: list[dict]) -> bool:
    """Is this creature, known by its words alone, one of those found whole? Its name may be the last
    line of theirs, or its line of size and kind."""
    name, start = pdf_layout._flat(block["title"]), pdf_layout._flat(block["text"])[:60]
    for m in found:
        there = block.get("page") or 0
        if not (m.get("page") or 0) - 1 <= there <= (m.get("last") or m.get("page") or 0) + 1 and not any(p - 1 <= there <= p + 1 for p in m.get("also") or ()):
            continue
        title, text = pdf_layout._flat(m["title"]), pdf_layout._flat(m["text"])
        if name and (name == title or len(name) > 3 and title.endswith(name)) or name and name in text[:len(title) + len(name) + 80] or len(start) > 30 and start in text:
            return True
    return False


def _told_before(block: dict, found: list[dict]) -> bool:
    """The same name with the same armour class and hit points, however many pages on: the creature is there, and its page is noted with it."""
    numbers = [re.search(rf"\b{what}\W*(\d+)", block["text"], re.I) for what in ("armor class", "hit points")]
    if not all(numbers):
        return False
    same = next((m for m in found if pdf_layout._flat(m["title"]) == pdf_layout._flat(block["title"])
                 and [m["record"].get("ac"), m["record"].get("hp")] == [int(x[1]) for x in numbers]), None)
    if same and block.get("page") and block["page"] != same.get("page") and block["page"] not in same.get("also", ()):
        same["also"] = [*same.get("also", []), block["page"]]
    return bool(same)


def split(path: Path, out_dir: Path | None = None, digest: str | None = None, tick=lambda at: None, fifth: bool = False) -> dict:
    """Read one PDF into a folder of its own. What the folder held before stays
    until all of the new is there, so a failed run costs nothing. `fifth`: the user
    says that it is fifth edition, whatever its pages look like."""
    from extras import READ_PDF, require
    require(READ_PDF, "Reading PDFs")      # before a folder is made for it
    out_dir = Path(out_dir or OUT_ROOT / slug_for(path.name))

    layout: list[dict] = []
    pages = extract_pages(path, layout, tick)
    tick(len(pages))
    meta = layout[0]["meta"] if layout else {}
    title = str(meta.get("Title") or "")
    if re.fullmatch(r"(?i)\W*(?:untitled.*|document\d*|microsoft word - .*|.*\.(?:docx?|pdf|indd|html?)|about:blank|https?:.*)?\W*", title):
        title = ""
    doc = pdf_layout.Document(layout, path.stem, title, " ".join(str(meta.get(k) or "") for k in ("Producer", "Creator")))
    pages = [new or old for new, old in zip(pdf_rest.page_texts(doc), pages)]
    blocks = blocks_from(pages)
    book = pdf_book.read_book(doc, path.stem)
    tick(len(pages))
    game = None if fifth else pdf_games.another_game("\n".join(pages))
    # A spell is taken out whole, and nothing of it is left among the other blocks.
    spells = pdf_spells.read_spells(doc, {p["number"]: p.get("dots") or [] for p in layout}, path.stem)
    subclasses, whole, chapters, things, late, runs, lists = [], [], None, {}, [], [], []
    # A book is seldom one thing: an adventure has feats at its end, and a book of classes a chapter of lairs. So every reader reads every book.
    if not game:
        secs = pdf_layout.with_levels(doc)
        # What is laid over a creature has a small table of levels, and is no class: it goes to the species first.
        laid, theirs = pdf_folk.read_templates(secs, path.stem)
        secs = [s for i, s in enumerate(secs) if i not in theirs]
        chapters = pdf_chapters.read_chapters(doc, secs, path.stem)
        rest = chapters["rest"] if chapters else secs
        # Pages that carry a class on past its 20th level are no class and no subclass.
        late, gone = pdf_chapters.carried_on(rest, [c["title"] for c in chapters["classes"]] if chapters else ())
        rest = [s for i, s in enumerate(rest) if i not in gone]
        found = pdf_things.find(rest, path.stem, {(pdf_layout._flat(name), page) for name, page in spells["blocks"]}, doc)
        things = found["kinds"]
        if laid:
            things["species"] = sorted(things.get("species", []) + laid, key=lambda r: r["page"])
        # A list of things to choose from is no run of features: each of its entries is one of its own.
        mine = {id(s) for i, s in enumerate(rest) if i in found["taken"]}
        runs = pdf_options.lists(secs, {i for i, s in enumerate(secs) if id(s) in mine})
        cut = {id(s) for s in pdf_options.without(secs, runs)}
        subclasses, whole = pdf_layout.find_subclasses(doc, path.stem, [s for s in rest if id(s) in cut and id(s) not in mine])
        # An item that stands among the places has its own words there, and is one of the items all the same.
        among = {p["id"] for x in book["sections"] for p in x["parts"] if p["kind"] == "item"}
        book["items"] = [m for m in book["items"] if m["id"] in among]
        have = {pdf_layout._flat(m["title"]) for m in book["items"]}
        if have:
            things["magic_item"] = sorted(book["items"] + [r for r in things.get("magic_item", []) if pdf_layout._flat(r["title"]) not in have], key=lambda m: m.get("page") or 0)
    if chapters:
        subclasses, whole = chapters["subclasses"] + subclasses, chapters["classes"] + whole
    whole, _ = pdf_class.finish(whole, path.stem)
    # A class that says its own name late gives it to its subclasses too.
    renamed = {c.pop("was").lower(): c["title"].lower() for c in whole if c.get("was")}
    for s in subclasses:
        s["class"] = renamed.get((s["class"] or "").lower(), s["class"])
    if not chapters and not game and not any(c["record"]["progression"] for c in whole):
        one = pdf_class.alone(secs, [s for s in subclasses if not pdf_things.is_class_itself(s)], path.stem)
        if one:
            whole = [one]
            subclasses = [s for s in subclasses if pdf_layout._flat(s["name"]) != pdf_layout._flat(one["title"])]
    apart = []
    if not game:
        # "3rd level (2 slots)" is a line of a creature that casts spells.
        subclasses = [s for s in subclasses if not s["features"] or not all(SLOTS.match(f["name"]) for f in s["features"])]
        subclasses, apart = pdf_options.of_a_class(subclasses, secs)
        subclasses = pdf_class.adopt(pdf_class.carry_on(subclasses), whole, secs)
        lists = pdf_class.spell_lists(whole, secs, doc.lines)
        # Their words stay with the parts that are not recognised, and the report says that they are there.
        loose = [s for s in subclasses if pdf_class.no_subclass(s)]
        subclasses = [s for s in subclasses if s not in loose]
    else:
        loose = []
    # The buyer's own line goes into no file.
    for line in doc.buyer:
        stamp = re.compile(r"\s*".join(re.escape(ch) for ch in re.sub(r"\s+", "", line)))
        pages = [stamp.sub("", p) for p in pages]
        title = stamp.sub("", title)
    if doc.buyer:
        blocks = blocks_from(pages)
    if spells["spells"] and not game:
        blocks = pdf_spells.without(blocks, spells["lines"])

    # Nor of the other things that were found whole.
    if things:
        blocks = pdf_parts.away(blocks, [r for kind, rows in things.items() if kind != "rule" for r in rows])

    buckets: dict[str, list] = {}
    # What the chapters hold already, as letters only: the same words are not a rule of their own too.
    held = pdf_layout._flat("|".join([x["text"] for s in subclasses for x in s["features"] + s["designNotes"]] + [
        x["text"] for k in ("classes", "feats", "rules") for x in chapters[k]])) if chapters else ""
    for i, b in enumerate(blocks):
        b["order"] = i
        kind, conf, evidence = classify(b)
        b["kind"] = kind
        b["confidence"] = conf
        b["evidence"] = evidence
        start = pdf_layout._flat(b["text"])[:60] if kind == "mechanic" else ""
        if chapters and kind in ("spell", "magic_item", "mechanic", "feat") and (
                pdf_layout._flat(b["title"]) in chapters["titles"] or len(start) == 60 and start in held):
            kind = b["kind"] = "unclassified"
            b["confidence"], b["evidence"] = 0.0, "a part of its class"
        if kind in ("feat", "species", "equipment", "magic_item"):
            # Words alone take a chapter's opening for a species, and a rule for a feat. What is one was found by its looks.
            kind = b["kind"] = "unclassified"
            b["confidence"], b["evidence"] = 0.0, "like a " + b["evidence"] if b["evidence"] else ""
        buckets.setdefault(kind, []).append(b)

    # What the words alone make of a chapter that tells of places is no find: "if the characters fail a DC 12 check" is of the room it stands in.
    if book["sections"]:
        told = pdf_layout._flat(" ".join(x["title"] + " " + x["text"] for x in book["sections"]))
        # "Downtime" and "Travel" stand in every book of places, over what comes of it there. A rule of the book's own says that it is one, and is in both lists.
        # In a book of rules one chapter of places takes nothing away from them.
        if "rule" in things and book["mostly"]:
            things["rule"] = [r for r in things["rule"] if r["record"]["sort"] != "subject" or pdf_layout._flat(r["text"])[:60] not in told]
        buckets = {k: left for k, rows in buckets.items() if (left := [b for b in rows if ((start := pdf_layout._flat(b["text"])[:60]) not in told or not start
                                                                        or k == "monster" and NUMBERS.search(b["text"]))])}
    if game or book["adventure"]:
        # Of a creature that only its words give, those with all of its numbers are sure.
        buckets = {"monster": whole_ones} if not game and (whole_ones := [b for b in buckets.get("monster", []) if NUMBERS.search(b["text"])]) else {}
    # A stat block found by its looks is whole; one found by its words often is not.
    for kind, items in () if game else (("monster", _creatures(book["monsters"], chapters["monsters"]) if chapters else book["monsters"]),):
        by_words = buckets.get(kind, [])
        printed = len(items) + sum(len(m.get("also") or ()) for m in items)
        # Those of an adventure have a place in it, which knows them by their id. They all stay, and what only the words give is added to them.
        if items and book["adventure"]:
            by_words = [b for b in by_words if "|" not in b["title"] and not _told_before(b, items)]           # "KIND: | HITS" is a row of a table
            buckets[kind] = sorted(items + [b for b in by_words if not _is_one_of(b, items)], key=lambda m: m.get("page") or 0)
        elif items and printed >= len(by_words):
            buckets[kind] = items
        elif items and kind == "monster" and printed >= 0.6 * len(by_words):
            # Most were found by their looks, with their numbers. Of the others only those that are none of these.
            buckets[kind] = sorted(items + [b for b in by_words if not _is_one_of(b, items)], key=lambda m: m.get("page") or 0)
    for kind, rows in things.items():
        # Creatures in a tight table are beside those with a stat block. The items are all here, with what the words alone found.
        same = {pdf_layout._flat(r["title"]) for r in buckets.get(kind, [])}
        buckets[kind] = buckets.get(kind, []) + [r for r in rows if pdf_layout._flat(r["title"]) not in same] if kind == "monster" else rows
    if not subclasses and not whole and not game:
        # The page's looks gave nothing. Words alone may, where they give the name.
        subclasses = [s for s in assemble_subclasses(buckets.get("subclass_feature", []), path.stem, _collect_anchors(blocks))
                      if s["nameSource"] != "inferred" and not _of_scrolls(s)]
    # "Level Two" over the features a hero has at that level is the name of no subclass.
    levels = [s for s in subclasses if LEVEL_NAME.match(s["name"].strip())]
    subclasses = [s for s in subclasses if not LEVEL_NAME.match(s["name"].strip())]
    # A thing or a spell that grows by level is no subclass. It keeps its steps.
    for s in subclasses:
        name = pdf_things.own_name(s["name"])
        if name != s["name"]:
            s["name"], s["id"] = name, pdf_layout._slug(name)
    grown = {id(s): what for s in subclasses if (what := pdf_things.is_grown(s))}
    for s in subclasses:
        if grown.get(id(s)) == "thing" and pdf_layout._flat(s["name"]) not in {pdf_layout._flat(r["title"]) for r in buckets.get("magic_item", [])}:
            buckets.setdefault("magic_item", []).append(pdf_things.grown_thing(s, path.stem))
    # A rule or a list in the middle of a class is the class's, and the class itself is none of its subclasses.
    of_class = pdf_layout._flat("|".join(c["text"] for c in whole))
    # The levels of a companion stand right after its stat block, and are of no class.
    beasts = [(pdf_layout._flat(m["title"]), m.get("page") or 0) for m in buckets.get("monster", [])]
    pets = {id(s) for s in subclasses if not s.get("class") and any(
        len(name) > 3 and pdf_layout._flat(s["name"]).startswith(name) and -1 <= s["pages"][0] - page <= 1 for name, page in beasts)}
    # A spell that the spell reader has whole is no subclass, though the line of its level looks like a title with a level.
    cast = {(pdf_layout._flat(x["title"]), x.get("page")) for x in spells["spells"]} if not game else set()
    dropped = [s for s in subclasses if id(s) in grown or id(s) in pets or whole and pdf_things.is_class_itself(s, of_class)
               or (pdf_layout._flat(s["name"]), s["pages"][0]) in cast]
    if dropped:
        lost = {pdf_layout._flat(x) for s in dropped for x in (s["name"], *(f["name"] for f in s["features"]))}
        buckets.setdefault("unclassified", []).extend(b for b in buckets.get("subclass_feature", []) if pdf_layout._flat(b["title"]) in lost)
        subclasses = [s for s in subclasses if not any(s is d for d in dropped)]
    within = of_class + "|" + pdf_layout._flat("|".join(x["text"] for s in subclasses for x in s["features"] + s["designNotes"]))
    for kind in ("rule", "equipment"):
        if kind in things:
            buckets[kind] = [r for r in buckets[kind] if len(start := pdf_layout._flat(r["text"])[:80]) < 40 or start not in within]
    if spells["spells"] and not game:
        # What the words alone took for a spell, and the page does not, stays in the list.
        buckets["spell"] = spells["spells"] + buckets.get("spell", [])
        mine = {(pdf_layout._flat(name), page) for name, page in spells["blocks"]}
        beasts = [m for m in buckets.get("monster", []) if (pdf_layout._flat(m["title"]), m.get("page")) not in mine]
        buckets.pop("monster", None)
        if beasts:
            buckets["monster"] = beasts
    as_one_book(subclasses, out_dir.name, path.stem)
    if whole:
        buckets["class"] = whole
    if chapters:
        for kind, items in (("feat", chapters["feats"]), ("class_options", chapters["rules"])):
            items = [x for x in items if not pdf_things.ABOUT.search(x["title"]) and not (kind == "class_options" and pdf_options.no_option(x))]
            if items:
                have = {pdf_layout._flat(x["title"]) for x in items}
                buckets[kind] = items + [x for x in things.get(kind, []) if pdf_layout._flat(x["title"]) not in have]
    if late or apart:
        buckets["class_options"] = buckets.get("class_options", []) + late + apart
    if runs and not game:
        # "Deep Lamp (Level 2)" is there already when its title says "Deep Lamp".
        have = {(pdf_layout._flat(name), x.get("page")) for k, rows in buckets.items() if k not in ("unclassified", "mechanic", "subclass_feature", "class") for x in rows
                for name in (x["title"], re.sub(r"\(.*?\)\s*$", "", x["title"]))}
        options = pdf_options.read_options(runs, secs, subclasses, whole, have)
        if options:
            buckets["class_options"] = sorted(buckets.get("class_options", []) + options, key=lambda x: x["page"])
    if game:
        # All of its words are kept, and none is taken for a thing of this game.
        buckets = {"unclassified": [{**b, "kind": "unclassified", "confidence": 0.0, "evidence": "another game"} for b in blocks]}
        subclasses, whole, book = [], [], {**book, "adventure": False, "mostly": False, "sections": []}

    for kind in ("monster", "magic_item", "spell", "feat", "species", "background"):
        if kind in buckets:
            buckets[kind] = pdf_same.once(buckets[kind])

    if book["sections"] and not book["adventure"]:
        found = [x for rows in (subclasses, *(buckets.get(k, ()) for k in ("spell", "feat", "species", "background", "class", "class_options", "monster"))) for x in rows]
        book["sections"] = pdf_places.without(
            book["sections"], {(pdf_places._plain(x.get("title") or x.get("name") or ""), x.get("page") or (x.get("pages") or [None])[0]) for x in found},
            " ".join(pdf_layout._flat(t) for x in found for t in (x.get("text") or "", *(f.get("text") or "" for f in x.get("features") or ()))))
    # Last of all: every word of the book that none of these lists has.
    buckets.pop("unclassified", None)
    rest = pdf_rest.unclaimed(doc, [
        {k: v for k, v in buckets.items() if k != "subclass_feature"}, subclasses, book["sections"],
        [book["title"], book["lede"]] if book["adventure"] else []], spells["lines"])
    if rest:
        buckets["unclassified"] = rest
    nameless = sum(1 for s in subclasses for f in s["features"] if pdf_layout.NAMELESS.match(f["name"]))
    drawn_on, drawn_titles = pdf_names.stand_ins({**{k: v for k, v in buckets.items() if k not in ("subclass_feature", "mechanic")}, "subclasses": subclasses, "sections": book["sections"]})
    if not pdf_names.lettered(book["title"]):
        book["title"] = pdf_layout.shown(doc.name.replace("_", " "))

    written = {}
    files = {}
    for kind, items in sorted(buckets.items()):
        if kind != "subclass_feature" and items:
            files[f"{kind}.json"] = items
            written[kind] = len(items)
    if book["sections"]:
        files["sections.json"] = book["sections"]
    if subclasses:
        files["subclasses.json"] = subclasses
        written["subclasses"] = len(subclasses)
        # Deliberately NOT copied into the inbox. Output landing in the folder a
        # human drops files into is exactly what buried the inbox under 118
        # generated files and made it impossible to find anything.

    report = {
        "file": path.name,
        "splitter": VERSION,
        "hash": digest,
        "pages": len(pages),
        "scanned": doc.scanned,
        "unread": doc.unread,
        "titled": doc.titled,
        "garbled": doc.garbled,
        "lostLetters": doc.lost,
        "broken": doc.broken,
        "leftOut": doc.left_out,
        "form": doc.form,
        "ocr": doc.ocr,
        "blocks": len(blocks),
        "written": written,
        "subclasses": [
            {"id": s["id"], "name": s["name"], "class": s["class"], "classSource": s.get("classSource"),
             "features": len(s["features"]), "levels": sorted({f["level"] for f in s["features"]}),
             "pages": s["pages"], "ruleset": s["ruleset"],
             # So the library can show which names the document actually gave
             # us and which we inferred - the reader needs to know which rows
             # deserve a second look before combining them.
             "nameSource": s.get("nameSource", "inferred")}
            for s in subclasses],
        "unclassified": len(buckets.get("unclassified", [])),
        "outputDir": str(out_dir),
    }
    if game:
        report["game"] = game
    if fifth:
        report["fifth"] = True
    if buckets.get("equipment"):
        goods = [g for r in buckets["equipment"] for g in (r.get("record") or {}).get("goods", [])]
        report["goods"] = {"things": len(goods), "priced": sum(1 for g in goods if g["cost"])}
    words = pdf_same.mark(pages)
    if words:
        report["mark"] = words
    if book["sections"]:
        # "adventure" is what the book mostly is. "places" are chapters of places in a book that is something else, or many places and no adventure.
        maps = book["maps"] if book["mostly"] else [m for m in book["maps"] if any(p["kind"] == "map" and p["page"] == m["page"] for x in book["sections"] for p in x["parts"])]
        report["adventure" if book["adventure"] else "places"] = {
            "title": book["title"], "levels": book["levels"], "lede": book["lede"], "mostly": book["mostly"],
            "sections": len(book["sections"]), "front": sum(1 for s in book["sections"] if s["front"]),
            "readAloud": book["readAloud"], "sidebars": book["sidebars"], "maps": maps}
        report["scanned"] = 0 if len(maps) >= doc.scanned else doc.scanned
    if spells["spells"] and doc.scanned == 1 and doc.count > 3 and doc.pages[0]["picture"]:
        report["scanned"], report["cover"] = 0, True          # nothing to read is lost with it
    if subclasses:
        # The book's own list of its parts, as a check on what was found.
        report["contents"] = pdf_chapters.compare(
            pdf_chapters.contents_of(doc), subclasses, [c["title"] for c in whole], (chapters or {}).get("titles") or ())
    if loose:
        report["levelRuns"] = [{"title": s["name"], "page": s["pages"][0]} for s in loose]
    if rest and not game and (subclasses or book["sections"] or set(written) - {"unclassified", "mechanic"}):
        report["share"] = _share(doc, rest)
    long = [[r["title"], r["page"]] for kind in ("rule", "magic_item", "feat", "equipment") for r in buckets.get(kind, []) if r.get("page") and (r.get("last") or 0) - r["page"] > 1]
    if long and not game:
        report["long"] = long
    if doc.ocr and not game:
        report["unreadable"] = sum(1 for kind, rows in buckets.items() if kind in KIND_WORDS or kind == "equipment" for r in rows if _unreadable(r["title"])) \
            + sum(1 for s in subclasses for x in (s, *s["features"]) if _unreadable(x["name"]))
    if book.get("catalogue") and not game:
        report["catalogue"] = True
    if drawn_titles:
        report["drawnTitles"] = {"count": drawn_titles, "pages": drawn_on}
    if nameless:
        report["nameless"] = nameless
    if lists:
        report["lostLists"] = lists
    drawn = sum(1 for kind in ("species", "background", "rule", "class") for r in buckets.get(kind, []) if re.match(r"[a-z]{2,} [a-z]", r.get("text") or ""))
    if drawn > 1 and not game:
        report["firstLetters"] = drawn
    if doc.cut_columns:
        report["cutColumns"] = doc.cut_columns
    if any(ln.note != "cut" for ln in doc.notes):
        report["notes"] = sorted({ln.page for ln in doc.notes if ln.note != "cut"})
    if buckets.get("class_options") and not game:
        filed = {pdf_layout._flat(x["title"]) for x in buckets["class_options"]}
        anywhere = {pdf_layout._flat(x["title"]) for kind, rows in buckets.items() if kind not in ("unclassified", "mechanic") for x in rows if x.get("title")}
        report["leftTitles"] = [[t, p] for r in runs if any(pdf_layout._flat(x["title"]) in filed for x in r["rows"]) for t, p in r.get("left", []) if pdf_names.lettered(t) and pdf_layout._flat(t) not in anywhere]
    if levels and not subclasses:
        report["byLevel"] = len(levels)
    if not subclasses and not whole and not book["sections"] and not game:
        listed = pdf_chapters.names_only(secs)
        if listed > 5:
            report["namesOnly"] = listed
        # Sentences end with a full stop. A sheet to tick spells off on, or an index, has next to none.
        said = " ".join(ln.text for ln in doc.lines)
        if len(said.split()) > 80 and len(said.split()) > 35 * (1 + len(re.findall(r"[a-z)]\.(?:\s|$)", said))):
            report["onlyNames"] = True
    report["say"], report["why"] = sentence(report)
    texts = {name: json.dumps(data, ensure_ascii=False, indent=1) for name, data in {**files, "_report.json": report}.items()}
    if sum(map(len, texts.values())) > MOST_TEXT:
        raise MemoryError("more text than a book has")
    tick("saving")
    _put(out_dir, texts)
    return report


def _put(out_dir: Path, files: dict) -> None:
    """Write the new files beside the old, then change them over. A file that
    somebody changed by hand since it was made is kept in "before"."""
    out_dir.mkdir(parents=True, exist_ok=True)
    new = Path(tempfile.mkdtemp(prefix=".new-", dir=out_dir))
    try:
        for name, data in files.items():
            (new / name).write_text(data, encoding="utf-8")
        made = out_dir / "_report.json"
        when = made.stat().st_mtime if made.exists() else None
        # The report goes last each way: with no report, the folder is read anew.
        made.unlink(missing_ok=True)
        for old in list(out_dir.glob("*.json")):
            if old.name.startswith("_"):
                continue
            if when is not None and old.stat().st_mtime > when + 2:
                (out_dir / "before").mkdir(exist_ok=True)
                old.replace(out_dir / "before" / old.name)
            else:
                old.unlink()
        for name in files:
            (new / name).replace(out_dir / name)
    finally:
        shutil.rmtree(new, ignore_errors=True)


def compared(rep: dict) -> list[str]:
    """The lines of --compare."""
    c = rep.get("contents")
    if not c:
        return [f"  {rep['say']}", "  This book has no contents page, and no outline, that lists its subclasses. There is nothing to compare."]
    on = lambda x: f" (page {x['page']})" if x["page"] else ""                                       # noqa: E731
    out = [f"  The contents list {_many(c['listed'], 'subclass', 'subclasses')}. {c['same']} found under the class it is listed under."]
    if c["missed"]:
        out += [f"  Listed, but not found: {len(c['missed'])}"] + [f"    {x['name']}, {x['class']}{on(x)}" for x in c["missed"]]
    if c["other"]:
        out += [f"  Found under another class: {len(c['other'])}"] + [
            f"    {x['name']}: {x['class'] or 'class not known'}, listed under {x['listed']}{on(x)}" for x in c["other"]]
    if c["extra"]:
        out += [f"  Found, but not listed: {len(c['extra'])}"] + [f"    {x['name']}, {x['class'] or 'class not known'}{on(x)}" for x in c["extra"]]
    if not (c["missed"] or c["other"] or c["extra"]):
        out.append("  Nothing is missing, and nothing is extra.")
    return out


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    do_all = "--all" in sys.argv

    if "--selftest" in sys.argv:
        rep = selftest()
        for c in rep["cases"]:
            mark = "ok " if c["ok"] else "FAIL"
            print(f"  {mark} {c['name']}  {c['note']}")
        print(f"{rep['passed']} passed, {rep['failed']} failed")
        return 0 if rep["ok"] else 1

    if "--compare" in sys.argv:
        logging.getLogger("pdfminer").setLevel(logging.ERROR)      # what it says of a font is no news here
        # Read into a folder that is thrown away: nothing of the library is changed.
        bad = not args
        if bad:
            print("Name the PDF: python tools/split_pdf.py --compare book.pdf", file=sys.stderr)
        for path in map(Path, args):
            if not path.is_file():
                print(f"  MISSING {path}", file=sys.stderr)
                bad = True
                continue
            print(path.name)
            with tempfile.TemporaryDirectory(prefix="compare-") as tmp:
                try:
                    print("\n".join(compared(split(path, Path(tmp) / "book"))))
                except Exception as exc:                  # noqa: BLE001
                    print(f"  FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
                    bad = True
        return 1 if bad else 0

    if do_all:
        targets = sorted(SOURCE_DIR.glob("*.pdf"))
    elif args:
        targets = [Path(a) for a in args]
    else:
        print(__doc__)
        return 1

    if not targets:
        print(f"no PDFs found in {SOURCE_DIR}", file=sys.stderr)
        return 1


    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    totals: dict[str, int] = {}
    for path in targets:
        if not path.exists():
            print(f"  MISSING {path}", file=sys.stderr)
            continue
        print(f"\n{path.name}")
        try:
            rep = split(path)
        except Exception as exc:                      # noqa: BLE001
            print(f"  FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
            continue
        print(f"  {rep['pages']} pages -> {rep['blocks']} blocks")
        print(f"  {rep['say']}")
        for kind, n in sorted(rep["written"].items(), key=lambda kv: -kv[1]):
            totals[kind] = totals.get(kind, 0) + n
            print(f"    {kind:<18} {n:>4}")
        if rep["subclasses"]:
            print("    subclasses found:")
            for s in rep["subclasses"][:12]:
                cls = s["class"] or "class?"
                print(f"      {s['name'][:44]:<44} {cls:<10} "
                      f"{s['features']} feats  p{s['pages'][0]}-{s['pages'][1]}")
            if len(rep["subclasses"]) > 12:
                print(f"      ... and {len(rep['subclasses']) - 12} more")
        if rep["unclassified"]:
            print(f"    ! {rep['unclassified']} blocks unclassified "
                  f"(kept in _unclassified, not discarded)")

    print("\n" + "=" * 60)
    print("TOTAL")
    for kind, n in sorted(totals.items(), key=lambda kv: -kv[1]):
        print(f"  {kind:<18} {n:>4}")
    print(f"\noutput: {OUT_ROOT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

