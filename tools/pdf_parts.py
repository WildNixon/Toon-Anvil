"""What the finders of feats, species, backgrounds, goods and rules share.

pdf_layout gives a book as sections: a title, and the paragraphs and tables under
it. A thing in a book is a title with all that stands under it until the next
title as large. Here such a thing is cut out, its labelled lines ("Speed: 30 feet")
are read, and it becomes a row of a file:

    {id, title, text, page, chars, record, missing}

`record` has the shape the app keeps for that kind, and `missing` names in plain
words what the page did not give.
"""
from __future__ import annotations

import copy
import re

from pdf_layout import _flat, _slug, markdown, shown


def copies(secs):
    """The sections, to be joined and cut without harm to the ones they came from."""
    out = [copy.copy(s) for s in secs]
    for s in out:
        s.parts, s.kinds = list(s.parts), list(s.kinds)
    return out


def nth(n):
    return f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def is_title(s):
    return bool(s.title) and not s.run_in


def end_of(secs, i):
    """Where the thing under title i ends: at the next title as large. A box beside the text ends nothing."""
    head = secs[i]
    return next((j for j in range(i + 1, len(secs)) if is_title(secs[j]) and secs[j].rank >= head.rank - 0.1
                 and (not secs[j].box or secs[j].box == head.box)), len(secs))


def under(secs, i):
    """The titles right under title i, by number: those of the size that most of them have."""
    kids = [j for j in range(i + 1, end_of(secs, i)) if is_title(secs[j]) and not secs[j].box]
    sizes = [round(secs[j].rank, 1) for j in kids]
    most = max(sorted(set(sizes), reverse=True), key=sizes.count, default=0)
    return [j for j, size in zip(kids, sizes) if size == most]


def over(secs, i):
    """The titles that title i stands under, the nearest first."""
    out, rank = [], secs[i].rank
    for j in range(i - 1, -1, -1):
        if is_title(secs[j]) and secs[j].rank > rank + 0.1 and not secs[j].box:
            out.append(secs[j])
            rank = secs[j].rank
    return out


def paragraphs(secs):
    """The parts of a thing as one list, each smaller title in bold before its text."""
    out = list(secs[0].parts) if secs else []
    for s in secs[1:]:
        name = (s.printed or s.title or (f"{nth(s.level)} Level" if s.wide and s.level else "")).strip(" .:")
        if not name:
            out += s.parts
        elif s.parts and s.parts[0][0] == "p" and not s.parts[0][1].startswith(("- ", "**")):
            out += [("p", f"**{name}.** {s.parts[0][1]}"), *s.parts[1:]]
        else:
            out += [("p", f"**{name}.**"), *s.parts]
    return out


def text_of(parts):
    return "\n\n".join(p if kind == "p" else markdown(p) for kind, p in parts).strip()


def labels_in(parts, names):
    """{key: value} of the labelled lines. `names` is {key: pattern}.

    A label begins a paragraph, or stands within one with a colon after it: a PDF
    does not say where a line of its own ends."""
    any_name = "|".join(f"(?:{p})" for p in names.values())
    at = re.compile(rf"(?:(?<=\n)|^)(?:- )?\**(?P<first>{any_name})(?:\s*[.:]\**|\**\s*[.:])\s*|(?<=\s)\**(?P<later>{any_name}):\**\s*", re.I)
    out = {}
    for kind, p in parts:
        if kind == "table":                      # "Speed | 30 feet", one to a row
            rows = [r for r in p if len(r) == 2] if len(p[0]) == 2 else []
            pairs = [(a.strip(" .:*"), b.strip()) for a, b in rows]
        else:
            hits = [m for m in at.finditer(p) if (m.group("first") or m.group("later"))[0].isupper()]
            pairs = [((m.group("first") or m.group("later")), p[m.end():(hits[n + 1].start() if n + 1 < len(hits) else len(p))].strip(" \n*"))
                     for n, m in enumerate(hits)]
        for name, value in pairs:
            # "... Proficiencies:" is a label whatever stands before it, and ends the field before it.
            value = re.split(r"(?:^|\s)\**[A-Z][a-z]+(?: [A-Za-z]+)? Proficienc(?:y|ies)\**:", value, maxsplit=1)[0].strip(" \n*")
            key = next((k for k, pattern in names.items() if re.fullmatch(pattern, name, re.I)), None)
            if key and key not in out and value:
                out[key] = value
    return out


def bold_entries(parts, skip=()):
    """[{name, text}] of the paragraphs that begin with a name in bold, each with what follows it."""
    out = []
    for kind, p in parts:
        m = re.match(r"\*\*(.{2,80}?)[.:]?\*\*\s*(.*)$", p, re.S) if kind == "p" else None
        if m:
            out.append({"name": m.group(1).strip(" .:"), "text": m.group(2).strip()})
        elif out:
            out[-1]["text"] = f"{out[-1]['text']}\n\n{p if kind == 'p' else markdown(p)}".strip()
    return [e for e in out if _flat(e["name"]) not in skip]


def row(title, text, page, record, missing=(), document=""):
    name = shown(title)
    record = {"id": _slug(name), "name": name, **record, "source": {"document": document, "page": page}, "custom": True}
    return {"id": record["id"], "title": name, "text": text, "page": page, "chars": len(text), "record": record, "missing": list(missing)}


def away(blocks, rows):
    """split_pdf's blocks without the lines that are in one of these rows, so that nothing is listed twice.

    `rows` have a page and a text. A line goes only when the thing has it on that page
    or one of the next, and a short one only beside another that goes."""
    said = {}
    for r in rows:
        words = _flat(re.sub(r"\|[-|]+\|", "", f"{r['title']} {r['text']}"))
        for page in range(r["page"], (r.get("last") or r["page"]) + 1):
            said.setdefault(page, []).append(words)
    out = []
    for b in blocks:
        here = said.get(b["page"], [])
        lines = [x for x in f"{b['title']}\n{b['text']}".split("\n") if x.strip()]
        flats = [_flat(x) for x in lines]
        in_ = [bool(f) and any(f in w for w in here) for f in flats]
        gone = [hit and (len(f) > 14 or any(in_[k] and len(flats[k]) > 14 for k in range(max(0, n - 2), min(len(lines), n + 3))))
                for n, (hit, f) in enumerate(zip(in_, flats))]
        if not any(gone):
            out.append(b)
            continue
        kept = [x.strip() for x, g, f in zip(lines, gone, flats) if not g and f]
        if kept:
            head = kept[0].rstrip(":") if len(kept) > 1 and len(kept[0]) <= 64 and re.match(r"[A-Z0-9]", kept[0]) and not kept[0].endswith((".", ",", ";")) else ""
            text = "\n".join(kept[1:] if head else kept)
            out.append({**b, "title": head, "text": text, "chars": len(text), "untitled": not head})
    return out
