"""Names that no letter is known of.

Some makers draw their titles as outlines, or with a font that does not say which
letters it holds. Such a title is there, and where it stands is known, but its name is a
row of \\ufffd. That is no name, and nobody can look for it, tell it from the next, or
read it aloud. So the thing is called by what it is and where it stands, and the report
says on which pages the titles are drawn.

    lettered(name)                      is there a letter in it that is known?
    stand_ins(files)                    gives each nameless entry its stand-in; the pages they are on
"""
from __future__ import annotations

import re

from pdf_layout import LOST, _slug

CALLED = {"subclasses": "Subclass", "class": "Class", "class_options": "Class option", "spell": "Spell", "magic_item": "Magic item", "monster": "Monster", "feat": "Feat",
          "species": "Species", "background": "Background", "equipment": "List of gear", "rule": "Rule", "sections": "Part"}


def lettered(name):
    """"S\\ufffd\\ufffd\\ufffd\\ufffd" says something. "\\ufffd\\ufffd\\ufffd 2" does not."""
    return LOST not in (name or "") or bool(re.search(r"[^\W\d_]", name))


def _page(x, page=None):
    return x.get("page") or (x.get("pages") or [None])[0] or page


def _set(x, key, name):
    """The marks stay beside the name, so that whoever has the page can still see how long the words are."""
    was = x[key]
    x[key], x["marks"] = name, was
    record = x.get("record")
    if isinstance(record, dict) and record.get("name") == was:
        record["name"] = name


def stand_ins(files):
    """`files`: {kind: [entry]}. Entries are changed where they are."""
    pages, seen = [], {}
    shown_at = {p.get("id") for x in files.get("sections", ()) for p in x.get("parts") or ()}          # a place says by its id which thing stands there

    def name_it(x, key, called, page):
        first = f"{called} on page {page}" if page else called
        seen[first] = n = seen.get(first, 0) + 1
        _set(x, key, f"{first}{f', number {n}' if n > 1 else ''} (name not readable)")
        if x.get("id") and "parts" not in x and x["id"] not in shown_at:         # all of them had the same
            x["id"] = _slug(x[key])
            if isinstance(x.get("record"), dict) and "id" in x["record"]:
                x["record"]["id"] = x["id"]
        pages.append(page)

    for kind, rows in files.items():
        for x in rows:
            key = "title" if "title" in x else "name"
            if not lettered(x.get(key)):
                if kind == "unclassified":
                    x["marks"], x[key], x["untitled"] = x[key], "", True
                    pages.append(_page(x))
                else:
                    name_it(x, key, CALLED.get(kind, "Part"), _page(x))
            for f in x.get("features") or (x.get("record") or {}).get("features") or ():
                if isinstance(f, dict) and not lettered(f.get("name")):
                    # As a feature without any title is called: see pdf_layout.NAMELESS.
                    _set(f, "name", f"Level {f['level']} feature" if f.get("level") else "Feature")
                    pages.append(_page(f, _page(x)))
            for p in x.get("parts") or ():
                if isinstance(p, dict):
                    for k in ("title", "name"):
                        if not lettered(p.get(k)):
                            p[k] = ""
    # What a list or a class is of, in the words of its other entry.
    new = {}
    for kind in ("subclasses", "class", "class_options"):
        new.update({x["marks"]: x.get("title") or x.get("name") for x in files.get(kind, ()) if x.get("marks")})
    for rows in files.values():
        for x in rows:
            for k in ("of", "class", "subclass"):
                if isinstance(x.get(k), str) and not lettered(x[k]):
                    x[k] = new.get(x[k]) or (None if k == "class" else "")
    return sorted({p for p in pages if p}), len(pages)
