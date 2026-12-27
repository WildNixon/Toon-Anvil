"""What a page holds and nothing else has taken: the words nobody claimed.

    page_texts(doc)          the plain text of each page, out of the lines as they are read
    unclaimed(doc, files)    the rows of unclassified.json: every line of the book whose words
                             stand in no other entry, under the title the page gives them

A reader that finds a thing puts its words into the thing's entry. This looks at
the entries themselves, not at who made them: a line is claimed when its words stand
there in the same order. So a new finder needs to say nothing to this file, and a
finder that loses words is found out by it."""
from __future__ import annotations

import copy
import re
import unicodedata

from pdf_layout import MARK, MARK_ALONE, PAGE_NO, SITE, level_from

# What an entry says of itself, and not of the page.
OURS = {"id", "evidence", "confidence", "page", "pages", "order", "chars", "source", "fidelity", "adapter", "nameSource", "classSource",
        "extractionWarning", "mappingStatus", "missing", "parent", "depth", "stitched", "kind", "document", "hash"}


# A stat block of 2024 says these in short, and the entry in full.
SHORT = {"ac": "armor class", "hp": "hit points", "cr": "challenge"}
SHORTS = re.compile(r"\b(AC|HP|CR)(?= \d)")
# "Damage Resistances" of the older form is "Resistances" in the newer.
DAMAGE = re.compile(r"^Damage (?=(?:Resistances|Immunities|Vulnerabilities)\b)", re.M)
OVER_SCORES = re.compile(r"(?:\s*(?:mod|save)\b)+\s*", re.I)
# "STR 16 +3 +3": the score, what it adds, and the save.
SCORE = re.compile(r"(str|dex|con|int|wis|cha)\s*(\d{1,2})\s*([+\u2212\u2013-]\d{1,2})\s*([+\u2212\u2013-]\d{1,2})\s*", re.I)


def words(text: str) -> list[str]:
    """The words of a text, whatever way they are written: no case, no hyphen, "fi" as two letters."""
    text = DAMAGE.sub("", text)
    text = SHORTS.sub(lambda m: SHORT[m.group(1).lower()], text)
    text = unicodedata.normalize("NFKC", text).lower().translate({0x2019: None, 0x27: None, 0xAD: None})
    return re.findall(r"\w+", re.sub(r"(?<=\w)[-\u2010-\u2015\u2212](?=\w)", "", text))


def _strings(x):
    if isinstance(x, dict):
        name, text = x.get("title") or x.get("name"), x.get("text")
        if isinstance(name, str) and isinstance(text, str):        # printed as one: "Ember Fist (Prerequisite: 5th level)"
            yield f"{name} {text[:200]}"
        for k, v in x.items():
            if k not in OURS:
                yield from _strings(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from _strings(v)
    elif isinstance(x, str) and x:
        yield x


def _rows_in(x):
    """Every entry in these lists."""
    if isinstance(x, dict) and ("title" in x or "name" in x):
        yield x
    elif isinstance(x, (dict, list, tuple)):
        for v in x.values() if isinstance(x, dict) else x:
            yield from _rows_in(v)


def _loose(x):
    """The texts that stand in no entry: the title of a book, say."""
    if isinstance(x, str):
        yield x
    elif isinstance(x, (dict, list, tuple)) and not (isinstance(x, dict) and ("title" in x or "name" in x)):
        for v in x.values() if isinstance(x, dict) else x:
            yield from _loose(v)


class Claimed:
    """All that the entries hold, to be looked up by a few words in a row."""

    def __init__(self, texts):
        self.pairs, self.threes, self.fours, self.names = set(), set(), set(), set()
        for t in texts:
            w = words(t)
            self.pairs.update(zip(w, w[1:]))
            self.threes.update(zip(w, w[1:], w[2:]))
            self.fours.update(zip(w, w[1:], w[2:], w[3:]))
            if len(t) < 100:
                self.names.add("".join(w))
            # The names inside a text: "**Ember Fist.** At 3rd level", and the lines of a table.
            for part in re.findall(r"\*\*(.{2,90}?)\*\*", t) if "**" in t else ():
                self.names.add("".join(words(part)))
            for part in re.split(r"[\n|]", t) if "\n" in t or "|" in t else ():
                if len(part) < 100:
                    self.names.add("".join(words(part)))

    def has(self, w: list[str], before=(), after=()) -> bool:
        """Do these words of one line stand in an entry, all of them? A few words prove
        nothing by themselves: they need to be a name, or to stand beside the words round them."""
        n = len(w)
        if not n or "".join(w) in self.names:
            return True
        if n < 3:
            sides = (tuple([*before[n - 4:], *w]), tuple([*w, *after[:4 - n]]))
            return any(t in self.fours if len(t) == 4 else t in self.threes for t in sides if len(t) > 2)
        size, known = (4, self.fours) if n > 7 else (3, self.threes)
        hit = [tuple(w[i:i + size]) in known for i in range(n - size + 1)]
        return all(any(hit[max(0, i - size + 1):i + 1]) for i in range(n))


class OnPage:
    """The entries that can hold a line of one page. "Casting Time: 1 action" in a spell of page 4 says
    nothing of the same words on page 90."""

    def __init__(self, entries):
        self.entries = entries

    def has(self, w, before=(), after=()):
        return any(e.has(w, before, after) for e in self.entries)

    def pair(self, w):
        return any(tuple(w) in e.pairs for e in self.entries)


def _reach(entry):
    """(first, last) page that an entry can have words of, or None when it does not say where it is from."""
    pages = entry.get("pages")
    size = sum(map(len, _strings(entry)))
    if isinstance(pages, (list, tuple)) and pages and all(isinstance(p, int) for p in pages):
        return pages[0] - 1, max(pages[-1], pages[0] + size // 6000) + 1
    page = entry.get("page")
    return (page - 1, page + 1 + size // 800) if isinstance(page, int) else None


def _reaches(entry):
    """The same, for each place where the book prints it."""
    first = _reach(entry)
    pages = [p for p in entry.get("also") or () if isinstance(p, int)] if first else []
    return [r for r in (first, *(_reach({**entry, "pages": None, "page": p}) for p in pages)) if r]


def _joined(doc, lines):
    """[words of each line], where a word that a line's end cuts in two belongs whole to the first line;
    and the numbers of the lines that have no word left for that."""
    out, gone = [words(ln.text) for ln in lines], []
    for i, (a, b) in enumerate(zip(lines, lines[1:])):
        if out[i] and out[i + 1] and re.search(r"\w[-\u2010\u00ad]$", a.text) and re.match(r"\w", b.text):
            out[i][-1] += out[i + 1].pop(0)
            if not out[i + 1]:
                gone.append(i + 1)
    return out, gone


def page_texts(doc) -> list[str]:
    """The text of each page: its lines in the order a person reads them, column by column,
    and a word broken at a line's end in one piece."""
    pages = {p["number"]: [] for p in doc.pages}
    last = None
    for ln in doc.lines:
        out, text = pages[ln.page], ln.text
        if out and last is not None and last.page == ln.page:
            if ln.gap > 1.7 * max(ln.size, last.size) and re.search(r"[.!?:)\"]$", last.text) and not doc._rank(last):
                out.append("")
            if re.search(r"\w[-\u2010\u00ad]$", out[-1]) and re.match(r"\w", text) and not doc._rank(ln):
                head, _, rest = text.partition(" ")
                out[-1] = doc._join(out[-1], head)
                text = rest
        if text:
            out.append(text)
        last = ln
    return ["\n".join(pages[p["number"]]) for p in doc.pages]


def _row(title, text, page, why):
    return {"title": title, "text": text, "page": page, "chars": len(text), "untitled": not title, "kind": "unclassified", "confidence": 0.0, "evidence": why}


def _at_the_edge(texts):
    """What stands at the edge of the pages, each once. Lines that differ in their number alone stand
    together, with every number they had."""
    alike = {}
    for t in texts:
        if len(re.sub(r"[\W\d_]+", "", t)) > 2 and not PAGE_NO.fullmatch(t) and not SITE.search(t):
            mine = alike.setdefault(re.sub(r"[\W_]+", "", re.sub(r"\d+", "#", t.lower())), {})
            mine.setdefault(re.sub(r"[\W_]+", "", t.lower()), t)
    out = []
    for mine in alike.values():
        said = list(mine.values())
        if len(said) > 12:                     # the number of the page beside the name of the book
            first = re.findall(r"\d+", said[0])
            moved = [list(dict.fromkeys(n)) for n in zip(*(re.findall(r"\d+", t) for t in said))]
            said = [f"{said[0]} (on other pages with {' and '.join(_in_runs(n) for n, a in zip(moved, first) if len(n) > 1)} for a number)"]
        out += said
    return out


def _in_runs(numbers):
    """"2 to 40, 52 and 60"."""
    runs = []
    for n in sorted(set(map(int, numbers))):
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    said = [str(a) if a == b else f"{a} to {b}" for a, b in runs]
    return ", ".join(said[:-1]) + (" and " if len(said) > 1 else "") + said[-1]


def unclaimed(doc, files: dict, also=()) -> list[dict]:
    """Rows for what no entry of `files` holds. `also` are (page, words) of lines that are taken care of already."""
    lines = [ln for ln in doc.lines]
    by_page, anywhere = {}, []
    for entry in _rows_in(files):
        claim, reaches = Claimed(_strings(entry)), _reaches(entry)
        if not reaches:
            anywhere.append(claim)
        for reach in reaches:
            for n in range(max(1, reach[0]), min(doc.count, reach[1]) + 1):
                by_page.setdefault(n, []).append(claim)
    beside = {}
    for n, text in also:
        beside.setdefault(n, []).append(text)
    for n, texts in beside.items():            # as they stand on the page, one after the other
        by_page.setdefault(n, []).append(Claimed([*texts, " ".join(texts)]))
    anywhere.append(Claimed([t for t in _loose(files)]))
    on = {p["number"]: OnPage([*by_page.get(p["number"], []), *anywhere]) for p in doc.pages}
    each, tails = _joined(doc, lines)
    free = []
    for i, ln in enumerate(lines):
        before, after = each[i - 1] if i else [], each[i + 1] if i + 1 < len(lines) else []
        w, told = each[i], on[ln.page]
        if told.has(w, before, after):
            free.append(False)
        elif len(ln.cells) > 1:                # the cells of one row may stand apart in the entry
            cells = [words(t) for t, _, _ in ln.cells]
            sure = [told.has(c) or len(c) == 2 and told.pair(c) for c in cells if len(c) != 1]
            free.append(not (sure and all(sure)))
        else:
            free.append(True)
    # A line in the middle of a paragraph that nobody has, though the same words stand in some entry, stays in its paragraph.
    prose = [free[i] and len(each[i]) > 4 and not doc._rank(ln) for i, ln in enumerate(lines)]
    for i in range(len(lines)):
        for j in (i + 2, i + 3, i + 4):
            if prose[i] and j < len(lines) and prose[j] and not any(free[i + 1:j]) and not any(doc._rank(ln) or ln.gap > 1.35 * doc.step for ln in lines[i + 1:j + 1]):
                free[i + 1:j] = [True] * (j - i - 1)
    # The scores of a creature are in its entry in another order. A line of them stays when no creature near it has just those.
    beasts = [m for m in _rows_in(files) if isinstance(m.get("record"), dict) and "abilities" in m["record"]]
    known = {}
    for m in beasts:
        for n in (n + k for n in (m.get("page") or 0, *(m.get("also") or ())) for k in (0, 1)):            # a stat block may run on over the page
            known.setdefault(n, set()).update((k, a.get("score"), a.get("mod"), a.get("save", a.get("mod"))) for k, a in m["record"]["abilities"].items())
    number = lambda t: int(re.sub("[\u2212\u2013]", "-", t))        # noqa: E731
    for i, ln in enumerate(lines):
        if free[i] and ln.page in known and not SCORE.sub("", OVER_SCORES.sub("", ln.text)).strip():
            free[i] = any((k.lower(), int(s), number(a), number(b)) not in known[ln.page] for k, s, a, b in SCORE.findall(ln.text))
    # "3rd-level Oath feature" under a feature that is found has become the feature's level.
    for i, ln in enumerate(lines):
        if free[i] and MARK.match(ln.text) and (i and not free[i - 1] or i + 1 < len(lines) and not free[i + 1]):
            free[i] = False
    for i in tails:                            # the end of a word goes where its beginning went
        free[i] = free[i - 1]
    rows, bare, i = [], [], 0
    while i < len(lines):
        if not free[i]:
            i += 1
            continue
        j = i
        while j < len(lines) and free[j]:
            j += 1
        mine, was, bare_was = [copy.copy(ln) for ln in lines[i:j]], len(rows), len(bare)
        for sec in doc._sections(mine):
            text = "\n\n".join([*(k for k in sec.kinds), *([sec.text] if sec.text else [])])
            if text:
                # "Level 3" by itself over a text is its title here, where nothing has the level.
                named = sec.title or next((ln.text for ln in mine if sec.level and ln.page == sec.page and (m := MARK_ALONE.match(ln.text)) and level_from(m) == sec.level), "")
                rows.append(_row(named, text, sec.page if sec.title else lines[i].page, "no other list has these words"))
            elif sec.title:
                bare.append((sec.title, sec.page))
        # What the building of sections used for itself, or left out.
        has = Claimed([*_strings(rows[was:]), *(t for t, _ in bare[bare_was:])])
        left = [ln.text for ln, w in zip(lines[i:j], each[i:j]) if not has.has(w) and not (len(w) < 3 and has.has(w, each[i - 1] if i else [], []))]
        left = [t for t in left if not any(t in r["text"] for r in rows[was:])]
        if left:
            rows.append(_row("", "\n".join(left), lines[i].page, "no other list has these words"))
        i = j
    if bare:
        rows.append(_row("Titles with nothing under them", "\n".join(f"{t} (page {p})" for t, p in bare), bare[0][1], "what stood under each is in another list"))
    for n in sorted({ln.page for ln in doc.notes}):
        mine = ""
        for ln in doc.notes:
            mine = doc._join(mine, ln.text) if ln.page == n else mine
        rows.append(_row("A column cut off by the edge of the paper", mine, n, "a column cut off by the paper") if n in doc.cut_columns else
                    _row("A note set askew beside the text", mine, n, "a note beside the text"))
    contents = [f"{c['title']}, {c['page']}" if c["page"] else c["title"] for c in doc.contents]
    if contents:
        rows.append(_row("The book's list of contents", "\n".join(contents), 1, "a list of contents"))
    edge = _at_the_edge(doc.furniture)
    if edge:
        rows.append(_row("Printed at the edge of the pages", "\n".join(edge), 1, "a running title or a note at the foot"))
    return rows


def pages_in_words(numbers) -> str:
    """"page 4", "pages 3, 5 and 8 to 12"."""
    runs = []
    for n in sorted(set(numbers)):
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    said = [x for a, b in runs for x in ([str(a)] if a == b else [str(a), str(b)] if b == a + 1 else [f"{a} to {b}"])]
    if len(said) > 12:
        said = [*said[:11], f"{len(said) - 11} more places"]
    return f"page{'' if len(said) == 1 and ' ' not in said[0] else 's'} " + (", ".join(said[:-1]) + " and " if len(said) > 1 else "") + said[-1]
