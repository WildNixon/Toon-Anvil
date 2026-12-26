"""The spells of a PDF, each whole.

pdf_layout.py gives the lines, how they look and which box they stand in. A spell
is told by what is under its title, not by the title's looks: a line that says its
level and its school, and a run of labelled lines with "Casting Time" among them.
The lines may come in any order. Its text goes on until the next spell, or until a
title as large as its own.

    read_spells(doc, dots)   {spells, lines, monsters}
    dots_of(page)            the round marks of a list that are drawn, not written
    without(blocks, lines)   split_pdf's blocks with the lines of the spells taken out

A box beside the text (a note, an example) is no part of a spell. A stat block is
part of the spell that names it, and is left to the monsters when none does.
"""
from __future__ import annotations

import copy
import re
from difflib import get_close_matches

from pdf_book import AC_LINE, FIELD, HEADS, TYPE_LINE
from pdf_layout import BULLET, CLASSES, NTH, ORDINALS, _slug, markdown, shown

SCHOOLS = ("abjuration", "conjuration", "divination", "enchantment", "evocation", "illusion", "necromancy", "transmutation")
CASTING = "time"
CORE = (CASTING, "range", "components", "duration")
LABELS = {
    "time": r"casting\s*time|cast\s*time|time to cast", "range": r"range(?:\s*(?:/|and|&)\s*(?:area|target))?",
    "components": r"components?", "duration": r"duration",
    "classes": r"classes|class(?: lists?)?|spell\s*lists?|available (?:to|for)", "level": r"(?:spell )?level", "school": r"school(?: of magic)?",
    "ritual": r"ritual", "concentration": r"concentration", "source": r"source",
}
LABEL = re.compile("|".join(f"(?P<{k}>{v})" for k, v in LABELS.items()), re.I)
AT_LABEL = re.compile(rf"^(?:{'|'.join(LABELS.values())})\s*(?P<mark>[:.])?(?=\s|$)", re.I)
INSIDE = re.compile(rf"(?<=[\w).])\s+(?=(?:{'|'.join(LABELS[k] for k in CORE)})\s*:)", re.I)
OTHER = re.compile(r"^([A-Z][\w'/ -]{2,24}):\s+(\S.*)$")
HIGHER = re.compile(r"^(?:at higher(?: spell)?(?: slot)? levels?|(?:using|with) a higher[- ]level (?:spell )?slot|using a higher[- ]level spell slot|"
                    r"higher[- ]levels?|upcast(?:ing)?|(?P<cantrip>cantrip (?:upgrade|scaling)))\s*(?:[.:\u2013\u2014-]|$)\s*", re.I)
SLOT = re.compile(r"^(?:when|if) you cast this spell (?:using|with) (?:a|an) (?:spell )?slot of", re.I)
GROWS = re.compile(r"\b5(?:th)?\b.*\b11(?:th)?\b.*\b17(?:th)?\b", re.S)
GROW_SAID = re.compile(r"(?<=[.!)] )(?:This|The) (?:spell(?:'s)? )?[\w' ]{0,30}increases? by [^.]*\b5(?:th)?\b[^.]*\b11(?:th)?\b[^.]*\b17(?:th)?\b[^.]*\.$")
NUMBERED = re.compile(r"^\(?\d{1,2}[.,:)]\s*(?=[A-Z])")
BY_BLOCK = re.compile(r"\bstat(?:istic)?s?[- ]?blocks?\b|\bstatistics\b", re.I)
SCORE = re.compile(r"\d+\s*\(\s*[+\u2212\u2013-]?\s*\d+\s*\)")
ABILITIES = re.compile(r"^STR\W+DEX\W+CON\W+INT\W+WIS\W+CHA$", re.I)
# "Str 19 +4 +4 Dex 14 +2 +2 Con 17 +3 +3": the abilities as the 2024 books set them, over two lines.
SCORES = re.compile(r"\b(str|dex|con|int|wis|cha)\w*\s+(\d+)\s+([+\u2212\u2013-]?\d+)\s+([+\u2212\u2013-]?\d+)", re.I)
WORDS = {"spell", "level", "lvl", "of", "the", "school", "ritual", "a", "magic"}
NO_SCHOOL = {"slot", "slots", "spells", "feature", "features", "feat", "power", "powers", "character", "ability", "cantrips", "and", "or", "to", "at", "by", *CLASSES}
NAME_LEVEL = re.compile(rf"\s*[(\[]\s*(?:{NTH}|cantrip|level\s*\d)(?:[- ]level)?\s*[)\]]$", re.I)


def dots_of(page) -> list[tuple[float, float]]:
    """(right edge, middle) of each small round mark on a page."""
    out = []
    for d in [*page.curves, *page.rects]:
        w, h = d["x1"] - d["x0"], d["y1"] - d["y0"]
        if d.get("fill") and 1.5 < w < 7 and abs(w - h) < 0.25 * w:
            out.append((d["x1"], -(d["y0"] + d["y1"]) / 2))
    return out if len(out) < 300 else []            # more is a pattern or a drawing


# --------------------------------------------------------------------------
# one line
# --------------------------------------------------------------------------


def _plain(text):
    return re.sub(r"\s+", " ", BULLET.sub("", text.strip())).strip()


def _flat(text):
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _named(text):
    return [c.strip(" .*") for c in re.split(r"[,;/]|\band\b", text) if c.strip(" .*")]


def _is_class(name):
    return name.lower() in CLASSES


def head_of(text) -> dict | None:
    """{level, school, classes, tags, ritual, odd} of a line that says level and school, in any order."""
    text = _plain(text).strip("*_ ")
    if not 5 < len(text) < 200 or text.endswith((",", ";")):
        return None
    beside = " , ".join(re.findall(r"[(\[]([^)\]]*)[)\]]?", text))
    rest = re.sub(r"[(\[][^)\]]*[)\]]?", " ", text)
    level, school, odd, strange = None, None, None, []
    m = re.search(rf"\b(?:({NTH}|0)[-\s]*(?:level|lvl)|(?:level|lvl)\.?\s*(\d))\b", rest, re.I)
    if m:
        raw = (m.group(1) or m.group(2)).lower()
        level = int(re.match(r"\d+", raw).group()) if raw[0].isdigit() else ORDINALS.index(raw) + 1
        rest = rest[:m.start()] + " " + rest[m.end():]
    if re.search(r"\bcantrip\b", rest, re.I):
        level, rest = 0, re.sub(r"\bcantrip\b", " ", rest, flags=re.I)
    if level is None or level > 9 or len(rest) > 60:
        return None
    ritual = bool(re.search(r"\britual\b", f"{rest} {beside}", re.I))
    # Outside the brackets there is nothing but the school. A slip of a letter in it is no other school.
    for word in re.findall(r"[^\W\d_]+", rest):
        near = get_close_matches(word.lower(), SCHOOLS, 1, 0.8)
        if near and school is None:
            school, odd = near[0], None if near[0] == word.lower() else word
        elif word.lower() not in WORDS:
            strange.append(word)
    said = _named(beside)
    if school is None:
        inside = [s for s in said if s.lower() in SCHOOLS]
        if inside:
            school = inside[0].lower()
            said.remove(inside[0])
    if any(w.lower() in NO_SCHOOL for w in strange) or len(strange) > (0 if school else 1) or not (school or strange) or (strange and not rest.strip(" ,.-").replace(" ", "").isalpha()):
        return None
    said = [s for s in said if not re.fullmatch(r"ritual", s, re.I)]
    classes = [s for s in said if re.match(r"[A-Z]", s)] if any(map(_is_class, said)) else []
    return {"level": level, "school": school, "classes": classes, "tags": [s for s in said if s not in classes], "ritual": ritual, "odd": odd or (strange or [None])[0]}


def _head_at(lines, i):
    """(the level and school said from line i on, how many lines it takes): a long list of classes goes on below."""
    head = head_of(lines[i].text)
    if head or not re.search(r"level|cantrip", lines[i].text, re.I):
        return head, 1
    text = lines[i].text
    for n in (1, 2, 3):
        if text.count("(") <= text.count(")") or i + n >= len(lines) or labels_of(lines[i + n]):
            break
        text += " " + lines[i + n].text
    head = head_of(text) if "(" in text and _balanced(text) else None
    return head, n if head else 1


def labels_of(ln, free=False) -> list[tuple[str, str]]:
    """[(which, what it says)] of a line that begins with a label. `free`: a label without its colon will do."""
    text = _plain(ln.text if hasattr(ln, "text") else ln).strip("*_ ")
    out = []
    for part in INSIDE.split(text):
        m = AT_LABEL.match(part)
        if not m:
            break
        value = part[m.end():].strip(" :*_")
        which = next(k for k, v in LABEL.match(part).groupdict().items() if v)
        apart = len(getattr(ln, "cells", ())) > 1 or (getattr(ln, "runs", None) and _lead(ln))
        if not m.group("mark") and (which not in CORE or AT_LABEL.match(value) or not value or not (free or apart)):
            break
        if m.group("mark") == "." and which not in ("classes", "source"):
            break
        out.append((which, value))
    return out


def _lead(ln):
    """The bold words that a line begins with, if it goes on after them."""
    lead = ""
    for text, bold, _ in ln.runs:
        if not bold and text.strip() and not (not lead and BULLET.fullmatch(text)):
            break
        lead += text
    lead = re.sub(r"\s+", " ", BULLET.sub("", lead.strip())).strip()
    return lead if 1 < len(lead) <= 70 and lead != _plain(ln.text) else ""


def _balanced(text):
    return text.count("(") <= text.count(")")


# --------------------------------------------------------------------------
# lines -> paragraphs
# --------------------------------------------------------------------------


def _paragraphs(doc, lines, block=False):
    """[(what, text or rows)]: "p", "table", or "head" for a small title of its own."""
    if not lines:
        return []
    out, i = [], 0
    step, top = doc.step, block                     # the fields at the head of a stat block have a line each
    if block:
        gaps = sorted(b.gap for a, b in zip(lines, lines[1:]) if 0 < b.gap < 1.8 * b.size)
        step = gaps[len(gaps) // 2] if gaps else step
        left = {}
        for ln in lines:
            left[ln.page, ln.col] = min(left.get((ln.page, ln.col), ln.x0), ln.x0)
        for ln in lines:
            ln.left = left[ln.page, ln.col]
    while i < len(lines):
        ln = lines[i]
        if block and i + 1 < len(lines) and ABILITIES.match(ln.text) and len(SCORE.findall(lines[i + 1].text)) == 6:
            out.append(("table", [ln.text.split(), [re.sub(r"\s+", " ", s) for s in SCORE.findall(lines[i + 1].text)]]))
            i += 2
            continue
        _split_head(lines, i)
        if block and len(SCORES.findall(ln.text)) == 3 and i + 1 < len(lines) and len(SCORES.findall(lines[i + 1].text)) == 3:
            six = SCORES.findall(f"{ln.text} {lines[i + 1].text}")
            if out and re.fullmatch(r"(?:MOD|SAVE|\s)+", str(out[-1][1])):
                out.pop()
            out.append(("table", [["", *(x[0].upper() for x in six)], *([name, *(x[n] for x in six)] for n, name in ((1, "Score"), (2, "Mod"), (3, "Save")))]))
            i += 2
            continue
        rows, after = _dice_table(lines, i)
        if not rows:
            rows, after = doc._table(lines, i)
        # "Damage" beside "2d6 fire" is a table. A label and its words are not, nor is prose with a wide space in it.
        if rows and not any(len(r) == 1 for r in rows[:1]):
            rows = [[re.sub(r"(?<=[a-z])- (?!(?:and|or|to)\b)(?=[a-z])", "", re.sub(r"\s+", " ", c).strip()) for c in r] for r in rows]
            half = len(rows[0]) // 2
            if len(rows[0]) in (4, 6) and rows[0][:half] == rows[0][half:]:         # it goes on beside itself
                rows = [r[:half] for r in rows] + [r[half:] for r in rows[1:] if any(r[half:])]
            _add_table(out, rows)
            i = after
            continue
        if _heads(doc, ln, block):
            out.append(("head", ln.text))
            i += 1
            continue
        text, at = ln.text, i + 1
        top = top and not any(x[0] == "head" for x in out) and not re.search(r"[.:]$", _lead(ln) or "x")
        while at < len(lines) and not _begins(doc, lines, at, text, step, block, top):
            text = doc._join(text, lines[at].text)
            at += 1
        lead, dot = _lead(ln), BULLET.match(text)
        body = re.sub(r"\s+", " ", text[dot.end():] if dot else text).strip()
        if not lead and ln.bold and at > i + 1 and _plain(ln.text):
            # A name that fills its line, or goes on into the next.
            whole = re.match(r"^.*[.:](?=\s|$)", _plain(ln.text))
            lead = whole.group() if whole else doc._join(_plain(ln.text), _lead(lines[i + 1])) if _lead(lines[i + 1]) else ""
        if lead and body.startswith(lead) and re.search(r"[.:]$", lead):
            body = f"**{lead}** {body[len(lead):].strip()}"
        out.append(("p", ("- " if dot else "") + body))
        i = at
    return out


def _dice_table(lines, i):
    """(rows, the line after) of a table under "1d10 Behavior", whose cells stand too close together to be told apart by the gap."""
    ln = lines[i]
    m = re.match(r"^(\d?d\d{1,3})\s+([A-Z].*)$", ln.text)
    if not m or not (ln.bold or ln.caps) or len(ln.text) > 70:
        return None, i
    many = len(ln.cells) if len(ln.cells) > 2 else 2
    rows, at, left = [[m.group(1), m.group(2)] if many == 2 else [c[0] for c in ln.cells]], i + 1, None
    while at < len(lines):
        ln, prev = lines[at], lines[at - 1]
        same = (ln.page, ln.col) == (prev.page, prev.col)
        row = re.match(r"^(\d{1,3}(?:\s*[\u2013\u2014-]\s*\d{1,3})?\+?)\s+(\S.*)$", ln.text)
        if row and (left is None or not same or abs(ln.x0 - left) < 14) and abs(ln.size - lines[i].size) < 1.2:
            rows.append([row.group(1), row.group(2)] if many == 2 or len(ln.cells) != many else [c[0] for c in ln.cells])
            left = ln.x0
        elif left is not None and many == 2 and ln.x0 > (left if same else ln.left) + 11 and (not same or ln.gap < 1.45 * ln.size) and ln.size == prev.size:
            rows[-1][1] = re.sub(r"(?<=[a-z])-\s(?=[a-z])", "", f"{rows[-1][1]} {ln.text}")
        else:
            break
        at += 1
    return (rows, at) if len(rows) > 2 else (None, i)


def _split_head(lines, i):
    """"d6 Energy" printed close together over a table is its first row, and has two cells."""
    ln = lines[i]
    m = re.match(r"^(\d?d\d{1,3}|roll|level)\s+(\S.*)$", ln.text, re.I) or (ln.bold and re.match(r"^([A-Z]\w+)\s+([A-Z]\w+)$", ln.text))
    if m and len(ln.cells) == 1 and i + 2 < len(lines) and len(lines[i + 1].cells) == len(lines[i + 2].cells) == 2 and lines[i + 1].col == ln.col \
            and re.match(r"\d", lines[i + 1].cells[0][0]):
        ln.cells = [(m.group(1), *lines[i + 1].cells[0][1:]), (m.group(2), *lines[i + 1].cells[1][1:])]


def _add_table(out, rows):
    """The same head right under a table is the table going on, in the next column or beside itself."""
    if out and out[-1][0] == "table" and out[-1][1][0] == rows[0]:
        out[-1][1].extend(rows[1:])
    else:
        out.append(("table", rows))


def _heads(doc, ln, block):
    """Is the line a small title? In a stat block a bold line may be the name of a trait, and runs on."""
    if BULLET.match(ln.text) or not doc._rank(ln) or not (ln.size > doc.body + 0.9 or ln.bold or ln.caps):
        return False
    return not block or ln.text.lower().strip(" .:") in HEADS or ln.size > doc.body + 0.9


def _begins(doc, lines, at, text, step, block, top):
    """Does a new paragraph begin with this line?"""
    ln, prev = lines[at], lines[at - 1]
    if BULLET.match(ln.text) or doc._table(lines, at)[0] or _dice_table(lines, at)[0] or _heads(doc, ln, block):
        return True
    ended = bool(re.search(r"[.!?:)\"]$", prev.text))
    if HIGHER.match(_plain(ln.text)) and (ended or _lead(ln)):
        return True
    if top and (ABILITIES.match(ln.text) or SCORES.match(ln.text) or (FIELD.match(ln.text) or ln.text.startswith("Proficiency ")) and prev.text[-1] != "," and ln.text[0].isupper()
                or re.fullmatch(r"(?:MOD|SAVE|\s)+", ln.text)):
        return True
    same = ln.col == prev.col and ln.page == prev.page
    listed = BULLET.match(text) or NUMBERED.match(text)
    if same and ln.gap > (1.22 if ended else 1.35) * step:
        return True
    if ended and (NUMBERED.match(ln.text) and (listed or prev.text.endswith(":")) or re.search(r"[.:]$", _lead(ln) or "x")):
        return True
    if block and (TYPE_LINE.match(text) or re.search(r"[.:]$", _lead(ln) or "x") and (ended or not prev.bold)):
        return True
    if listed:
        return ended and same and ln.x0 < prev.x0 - 5
    if same and not top and ln.x0 > ln.left + 5 and prev.x0 <= prev.left + 2 and (ended or ln.text[0].isupper() and doc.indents):
        return True
    if not same and ended and ln.x0 > ln.left + 5:
        return True
    return ended and not doc.indents and not block and doc._fits(prev, ln) and bool(re.match(r"[A-Z\"(]", ln.text))


# --------------------------------------------------------------------------
# what is no part of the running text: stat blocks and boxes
# --------------------------------------------------------------------------


def _stat_blocks(doc, lines):
    """[(start, end)] of whole stat blocks, with the name over them."""
    out, i = [], 1
    while i < len(lines):
        near = [_plain(ln.text) for ln in lines[i + 1:i + 14]]
        if not TYPE_LINE.match(_plain(lines[i].text)) or not any(AC_LINE.match(t) for t in near[:4]) or not any(re.match(r"(?:hit points|hp)\b", t, re.I) for t in near):
            i += 1
            continue
        name, box = lines[i - 1], lines[i].box
        size = lines[i + 1].size
        apart = abs(size - doc.body) > 0.35
        j = i + 1
        while j < len(lines):
            ln = lines[j]
            t = _plain(ln.text)
            if box and ln.box != box and ln.page == name.page:
                break
            if re.sub(r"[.:]$", "", t).lower() not in HEADS:
                nextly = lines[j + 1:j + 5]
                if any(_head_at(lines, q)[0] for q in (j, j + 1) if q < len(lines)) and any(labels_of(x) for x in nextly) or HIGHER.match(t):
                    break
                if TYPE_LINE.match(_plain(nextly[0].text)) if nextly else False:
                    break
                if ln.size > size + 0.9 and ln.size >= name.size - 0.1 or (apart and not box and abs(ln.size - doc.body) < 0.1 and not SCORES.match(t)):
                    break
                # The same type as the page's own: it ends where the words stop being those of a stat block.
                if not apart and not box and ln.col == lines[j - 1].col and ln.gap > 1.5 * doc.step and not _lead(ln) and not FIELD.match(t) and not ABILITIES.match(t) \
                        and not SCORE.match(t) and not SCORE.match(_plain(lines[j - 1].text)) and not BULLET.match(ln.text):
                    break
            j += 1
        out.append((i - 1, j))
        i = j + 1
    return out


def _block_text(doc, lines):
    out = [f"**{shown(lines[0].text)}**"]
    for what, part in _paragraphs(doc, lines[1:], block=True):
        out.append(markdown(part) if what == "table" else f"**{part}**" if what == "head" else part)
    return "\n\n".join(out)


def _all_lines(doc):
    """The document's lines, and those lines of a spell that it took for a page's heading or foot.

    "Casting Time: 1 action" stands at the head of many pages of a book of spells, as a running title does."""
    kept = {id(ln) for ln in doc.lines}
    after, start = {}, []
    for p in doc.pages:
        last = None
        for ln, nxt in zip(p["lines"], [*p["lines"][1:], None]):
            # Close over or under words of its own type it is no running title, which stands apart.
            near = [x for x in (last, nxt) if x is not None and id(x) in kept and x.col == ln.col and abs(x.size - ln.size) < 0.2 and abs(x.y - ln.y) < 1.3 * doc.step]
            if id(ln) in kept:
                last = ln
            elif ln.margin and (labels_of(ln) or head_of(ln.text) or near and abs(ln.size - doc.body) < 0.2):
                (start if last is None else after.setdefault(id(last), [])).append(ln)
    out = []
    for ln in doc.lines:
        # What stands over all that was kept of its page comes before it.
        while start and start[0].page <= ln.page:
            out.append(start.pop(0))
        out += [ln, *after.get(id(ln), [])]
    out += start
    edges = {(ln.page, ln.col): (ln.left, ln.right) for ln in doc.lines}
    made = [copy.copy(ln) for ln in out]
    for ln in made:
        if (ln.page, ln.col) in edges:
            ln.left, ln.right = edges[ln.page, ln.col]
    return made


def _flow(doc, lines, dots):
    """(the running lines, [(name, lines)] of stat blocks)."""
    for ln in lines:
        near = [x for x, y in dots.get(ln.page, ()) if 0 < ln.x0 - x < 1.8 * ln.size and -0.1 * ln.size < ln.y - y < 0.75 * ln.size]
        if near and not BULLET.match(ln.text):
            ln.text, ln.runs = f"\u2022 {ln.text}", [("\u2022 ", False, False), *ln.runs]
            if len(ln.cells) == 1:
                ln.cells = [(ln.text, ln.x0, ln.x1)]
    blocks, inside = [], set()
    for start, end in _stat_blocks(doc, lines):
        blocks.append((shown(lines[start].text), lines[start:end]))
        inside.update(range(start, end))
    boxes = {}
    for i, ln in enumerate(lines):
        if ln.box and i not in inside:
            boxes.setdefault(ln.box, []).append(ln)
    aside, before = set(), {id(b): a for a, b in zip(lines, lines[1:])}
    for box, mine in boxes.items():
        spell = any(k == CASTING for ln in mine for k, _ in labels_of(ln)) or len(mine) < 4 and any(head_of(ln.text) for ln in mine)
        # A row of a table may lie on a strip of grey. What goes on from the line over it is no note.
        over = before.get(id(mine[0]))
        goes_on = over is not None and (over.page, over.col) == (mine[0].page, mine[0].col) and over.box != box and abs(over.size - mine[0].size) < 0.1 \
            and 0 < mine[0].y - over.y < 1.4 * mine[0].size and not mine[0].bold
        if not spell and not goes_on and sum(len(ln.cells) > 1 for ln in mine) < 0.6 * len(mine):
            aside.add(box)
    out, last = [], None
    for i, ln in enumerate(lines):
        if i in inside or ln.box in aside:
            continue
        if last is not None and (last.page, last.col) == (ln.page, ln.col):
            ln.gap = max(0.0, ln.y - last.y)
        out.append(ln)
        last = ln
    return out, blocks


# --------------------------------------------------------------------------
# where a spell begins, and what its lines say
# --------------------------------------------------------------------------


def _header(doc, lines, i, floor):
    """The spell whose casting time is said in line i: its title, its lines and where its text begins."""
    free = not re.match(r"[^:]{0,20}:", _plain(lines[i].text))
    said, head, at, first, long = {}, None, None, i, 1
    # Up to the level and the title. There is nothing between them and here but labels, and a line of classes or of flavour.
    j, loose = i - 1, 0
    while j >= floor and j >= i - 12 and head is None:
        labs = labels_of(lines[j], free)
        if any(k == CASTING for k, _ in labs):
            break
        head, long = _head_at(lines, j)
        if head is None and len(lines[j].cells) > 1:             # the title, and the level at the right end of its line
            head = head_of(lines[j].cells[-1][0])
            if head:
                at, first = j, j
                title = " ".join(c[0] for c in lines[j].cells[:-1])
                break
        if head is None:
            m = re.match(r"^(.{3,60}?)\s*(?:[(\[]|[\u2013\u2014|:-]\s)\s*(.+?)[)\]]?$", lines[j].text)
            both = head_of(m.group(2)) if m and re.match(r"[A-Z]", m.group(1)) and not head_of(m.group(1)) and not labs else None
            if both and both["school"]:
                head, at, first, title = both, j, j, m.group(1)
                break
        if head is None and not labs:
            loose += 1
            if loose > 3:
                break
        elif labs:
            first, loose = j, 0
        if head:
            at = j
            first = min(first, j)
        j -= 1
    else:
        title = None
    if at is None or head is None:
        title = None
    if head and title is None:
        # Labels may stand over the level too, but the title is over all of them.
        k = first
        while k - 1 >= floor and labels_of(lines[k - 1], free):
            k -= 1
        first = k
    # Down over the rest.
    k, now, order = first if title is None else first + 1, None, []
    head_at = at if title is None else None
    while k < len(lines) and k < i + 30:
        ln = lines[k]
        if k == head_at:
            k, now = k + long, None
            continue
        labs = labels_of(ln, free)
        fresh = [x for x in labs if x[0] not in said]
        if labs and len(fresh) == len(labs) and (k <= i or set(CORE) - set(said) or labs[0][0] not in CORE):
            for which, value in labs:
                said[which] = value
                now = which
                order.append(which)
            k += 1
            continue
        if labs and k > i:
            break
        if head is None and k > i:
            below, long = _head_at(lines, k)
            if below:
                head, k, now = below, k + long, None
                names = _named(_plain(lines[k].text)) if k < len(lines) else []
                if names and all(map(_is_class, names)) and "classes" not in said:
                    said["classes"] = _plain(lines[k].text)
                    k += 1
                continue
        if k > i and not set(CORE) - set(said) or k > i:
            # It is the end of the label's words, or the text begins.
            if now is None:
                break
            more = any(x[0] in CORE and x[0] not in said for y in lines[k + 1:k + 5] for x in labels_of(y, free))
            prev = lines[k - 1]
            same = (prev.page, prev.col) == (ln.page, ln.col)
            wraps = not doc._fits(prev, ln) and (not same or ln.gap < 1.3 * doc.step) and not (said[now].endswith(".") and now != "range")
            other = OTHER.match(_plain(ln.text))
            if not (more or not _balanced(said[now]) and len(said[now]) < 400 or wraps) or other:
                break
            said[now] = f"{said[now]} {ln.text}"
        elif now and (not _balanced(said[now]) or not doc._fits(lines[k - 1], ln)) and (head_at is None or not head_at <= k - 1 < head_at + long):
            said[now] = f"{said[now]} {ln.text}"
        else:
            names = _named(_plain(ln.text))
            if names and all(map(_is_class, names)) and "classes" not in said:
                said["classes"] = _plain(ln.text)
        k += 1
    if CASTING not in said or sum(x in said for x in CORE) < 2:
        return None
    if head is None and "level" in said:
        level = said["level"]
        head = head_of(level) or head_of(f"{level} {said.get('school', '')}" if re.search(r"level|cantrip", level, re.I)
                                         else f"level {level} {said.get('school', '')}" if level.isdigit() else f"{level}-level {said.get('school', '')}")
        if not head:
            return None
    if head is None:
        return None
    if title is None:
        t = first - 1
        if t < floor or len(lines[t].cells) > 1 or labels_of(lines[t], free) or len(lines[t].text) > 90 or lines[t].text.endswith((".", ",", ";")):
            return None
        title, top = lines[t].text, t
        while t - 1 >= floor and doc._rank(lines[t]) and doc._style(lines[t - 1]) == doc._style(lines[t]) and lines[t - 1].page == lines[t].page \
                and lines[t - 1].col == lines[t].col and 0 < lines[t].gap <= 1.45 * lines[t].size and doc._runs_on(lines[t - 1], lines[t]):
            t -= 1
            title = f"{lines[t].text} {title}"
        first = t
    else:
        top = first
    title = shown(NAME_LEVEL.sub("", title.strip("*_# ")))
    if not re.search(r"[^\W\d_]", title):
        return None
    return {"title": title, "head": head, "said": said, "start": first, "text": k, "rank": doc._rank(lines[top]), "size": lines[top].size, "page": lines[first].page}


def _ends(doc, lines, s, stop):
    """The line after a spell's last one."""
    last = s["page"]
    for k in range(s["text"], stop):
        ln = lines[k]
        rank = doc._rank(ln)
        if ln.page > last + 1 or ln.page > s["page"] + 4:        # a page of nothing but a picture, or too long for one spell
            return k
        last = ln.page
        if rank and rank >= s["rank"] - 0.05 and not HIGHER.match(ln.text) and (rank > s["rank"] + 0.5 or ln.bold or ln.caps or ln.size > doc.body + 0.9):
            # Not the first row of a table, however bold.
            if s["size"] > doc.body + 0.9 or not (k + 1 < stop and len(lines[k + 1].cells) > 1):
                return k
    return stop


# --------------------------------------------------------------------------
# the record
# --------------------------------------------------------------------------


def _components(said):
    """("V, S, M", "a pinch of ash") out of the line."""
    m = re.match(r"^([^(]*)\((.*)\)?\s*$", said, re.S)
    asks, material = (m.group(1), re.sub(r"\)\s*[.*\u2020]*$", "", m.group(2)).strip()) if m else (said, "")
    if not m and re.search(r"\bM\b\s*[:,\u2013-]\s*[a-z]", said):
        asks, material = re.split(r"(?<=\bM)\b\s*[:,\u2013-]\s*", said, maxsplit=1)
    found = []
    for word in re.findall(r"[^\W\d_]+", asks):
        letter = {"v": "V", "verbal": "V", "s": "S", "somatic": "S", "m": "M", "material": "M"}.get(word.lower())
        if letter is None:
            return re.sub(r"\s+", " ", asks).strip(" ,"), material       # a letter of the book's own
        if letter not in found:
            found.append(letter)
    return ", ".join(found), material


def _nth(n):
    return f"{n}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(n, 'th')}"


def _record(doc, s, lines, blocks, document):
    said, head = {k: re.sub(r"\s+", " ", v).strip() for k, v in s["said"].items()}, s["head"]
    classes = head["classes"] or _named(said.get("classes", ""))
    school = head["school"]
    odd = head["odd"]
    if not school and said.get("school"):
        near = get_close_matches(said["school"].split()[0].lower(), SCHOOLS, 1, 0.8)
        school = near[0] if near else None
    text, higher, upgrade, to = [], [], [], None
    for what, part in _paragraphs(doc, lines):
        t = markdown(part) if what == "table" else part
        bare = re.sub(r"\*\*", "", t) if what != "table" else ""
        m = HIGHER.match(bare)
        slot = SLOT.match(bare)
        lists = re.match(r"^(?:classes|(?:spell|class) lists?|available (?:to|for))\s*[.:]\s*(.+)$", bare, re.I)
        if lists and any(map(_is_class, _named(lists.group(1)))):
            classes = classes or _named(lists.group(1))
            continue
        if m:
            to = upgrade if m.group("cantrip") or head["level"] == 0 else higher
            t = bare[m.end():].strip()
        elif slot and head["level"]:
            to = higher
        elif to is None and head["level"] == 0 and text and what == "p" and GROWS.search(bare) and not bare.startswith("- "):
            upgrade.append(bare)
            continue
        elif to is None and head["level"] == 0 and not text and what == "p" and GROW_SAID.search(bare):
            cut = GROW_SAID.search(bare)
            upgrade.append(cut.group())
            t = bare[:cut.start()].strip()
        elif what == "head":
            t = f"**{part}**"
        if t:
            (text if to is None else to).append(t)
    flags = " ".join([said.get("time", ""), said.get("duration", "")])
    components, material = _components(said.get("components", ""))
    stats = [{"title": name, "text": _block_text(doc, [copy.copy(ln) for ln in mine])} for name, mine in blocks]
    record = {
        "id": _slug(s["title"]), "name": s["title"], "level": head["level"], "school": school.capitalize() if school else None, "classes": classes,
        "castingTime": said.get("time", ""), "range": said.get("range", ""), "components": components, "material": material or None, "duration": said.get("duration", ""),
        "concentration": bool(re.search(r"\bconcentration\b", said.get("duration", ""), re.I)) or said.get("concentration", "").lower().startswith("y"),
        "ritual": head["ritual"] or bool(re.search(r"\britual\b", flags, re.I)) or said.get("ritual", "").lower().startswith("y"),
        "text": "\n\n".join([*text, *(x["text"] for x in stats)]), "higherLevel": "\n\n".join(higher) or None, "cantripUpgrade": "\n\n".join(upgrade) or None,
        "source": document}
    missing = [k for k in ("school", "castingTime", "range", "components", "duration", "text") if not record[k]] + ([] if classes else ["classes"])
    # The same words as lines, in the manner every reader of the app knows.
    beside = "; ".join(x for x in (", ".join(classes), ", ".join(head["tags"]), "ritual" if record["ritual"] else "") if x)
    first = f"{record['school'] or odd or ''} cantrip" if head["level"] == 0 else f"{_nth(head['level'])}-level {(school or odd or '').lower()}"
    asks = components + (f" ({material})" if material else "")
    top = [first + (f" ({beside})" if beside else ""), f"Casting Time: {record['castingTime']}", *(f"{k}: {v}" for k, v in (("Range", record["range"]), ("Components", asks), ("Duration", record["duration"])) if v)]
    whole = ["\n".join(top), record["text"]]
    whole += [f"At Higher Levels. {record['higherLevel']}"] if higher else []
    whole += [f"Cantrip Upgrade. {record['cantripUpgrade']}"] if upgrade else []
    body = "\n\n".join(x for x in whole if x)
    pages = [s["page"], max([ln.page for ln in lines] + [s["page"]])]
    row = {"title": s["title"], "text": body, "page": s["page"], "pages": pages, "chars": len(body), "kind": "spell", "confidence": 0.95 if not set(missing) - {"classes"} else 0.7,
           "evidence": "level, school and Casting Time under a title", "record": record, "missing": missing}
    if head["tags"]:
        row["tags"] = head["tags"]
    if stats:
        row["statBlocks"] = stats
    if odd and school:
        row["note"] = f'The page says "{odd}".'
    elif odd:
        row["note"] = f'The page gives "{odd}" as the school.'
    return row


def _owners(spells, blocks):
    """{which spell: its stat blocks}. The spell that names a block has it, or else the one before it that speaks of one."""
    out, free = {}, []
    for name, mine in blocks:
        page = mine[0].page
        near = [(abs(s["page"] - page), n) for n, s in enumerate(spells) if abs(s["page"] - page) < 4 and _flat(name) in s["flat"]]
        if near:
            out.setdefault(min(near)[1], []).append((name, mine))
        else:
            free.append((name, mine, page))
    left = []
    for name, mine, page in free:
        before = [n for n, s in enumerate(spells) if s["at"] < (page, mine[0].col, mine[0].y) and page - s["last"] < 2]
        n = before[-1] if before else None
        if n is not None and n not in out and BY_BLOCK.search(spells[n]["words"]):
            out[n] = [(name, mine)]
        else:
            left.append(name)
    return out, left


def read_spells(doc, dots=None, document="") -> dict:
    """{spells, lines, blocks}: the rows for spell.json, every printed line that is in one, and the names of the stat blocks among them."""
    nothing = {"spells": [], "lines": [], "blocks": []}
    lines = _all_lines(doc)
    if not any(k == CASTING for ln in lines for k, _ in labels_of(ln)):
        return nothing
    lines, blocks = _flow(doc, lines, dots or {})
    starts, floor = [], 0
    for i, ln in enumerate(lines):
        if i >= floor and any(k == CASTING for k, _ in labels_of(ln)):
            s = _header(doc, lines, i, floor)
            if s:
                starts.append(s)
                floor = s["text"]
    for s, nxt in zip(starts, [*starts[1:], None]):
        s["end"] = _ends(doc, lines, s, nxt["start"] if nxt else len(lines))
        mine = lines[s["text"]:s["end"]]
        first = lines[s["start"]]
        s["words"] = " ".join(ln.text for ln in mine)
        s["flat"], s["at"], s["last"] = _flat(s["words"]), (first.page, first.col, first.y), max([ln.page for ln in mine] + [s["page"]])
    has, _ = _owners(starts, blocks)
    spells, used, seen = [], [], {}
    for n, s in enumerate(starts):
        mine = lines[s["text"]:s["end"]]
        extra = []
        # "Replaces: ..." under the four lines is a line of its own.
        while mine and OTHER.match(_plain(mine[0].text)) and len(mine[0].cells) == 1 and (len(mine) == 1 or doc._fits(mine[0], mine[1])) and mine[0].gap < 1.3 * doc.step:
            extra.append(mine.pop(0))
        row = _record(doc, s, mine, has.get(n, []), document)
        if extra:
            said = "\n\n".join("**{}:** {}".format(*OTHER.match(_plain(ln.text)).groups()) for ln in extra)
            was = row["record"]["text"]
            row["record"]["text"] = f"{said}\n\n{was}".strip()
            row["text"] = row["text"].replace(was, row["record"]["text"], 1) if was else f"{row['text']}\n\n{said}"
            row["chars"] = len(row["text"])
        key = row["record"]["id"]
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            row["record"]["id"] = f"{key}-{seen[key]}"
        row["id"] = row["record"]["id"]
        spells.append(row)
        used += [ln.text for ln in lines[s["start"]:s["end"]]] + [ln.text for _, part in has.get(n, []) for ln in part]
    return {"spells": spells, "lines": used, "blocks": [name for part in has.values() for name, _ in part]}


def without(blocks, used):
    """The blocks of words that are left when the lines of the spells are gone, so that no part of a spell is listed beside it."""
    whole = {_flat(t) for t in used}
    run = "\n".join(_flat(t) for t in used)
    joined = run.replace("\n", "")
    out = []
    for b in blocks:
        kept, gone = [], 0
        for line in f"{b['title']}\n{b['text']}".split("\n"):
            f = _flat(line)
            if f and (f in whole or len(f) > 14 and f in joined):
                gone += 1
            elif f:
                kept.append(line.strip())
        if not gone:
            out.append(b)
            continue
        text = "\n".join(kept)
        if len(text) < 60:
            continue
        title = kept[0].rstrip(":") if len(kept) > 1 and len(kept[0]) <= 64 and re.match(r"[A-Z0-9]", kept[0]) and not kept[0].endswith((".", ",", ";")) else ""
        text = "\n".join(kept[1:]) if title else text
        out.append({**b, "title": title, "text": text, "chars": len(text), "untitled": not title})
    return out
