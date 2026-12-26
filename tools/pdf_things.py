"""All that a book holds besides its subclasses, spells and chapters of classes.

Each kind has a small module of its own; here they are called in order, each on what
those before it left, so that nothing is in two lists:

    pdf_folk      species and backgrounds
    pdf_feats     feats
    pdf_items     magic items, with their steps
    pdf_goods     lists of goods
    pdf_rows      creatures in a tight table
    pdf_rules     the book's own rules

    find(secs, document)    {"kinds": {kind: [row]}, "taken": {numbers of sections}}
"""
from __future__ import annotations

import re

import pdf_feats
import pdf_folk
import pdf_goods
import pdf_items
import pdf_rows
import pdf_rules
from pdf_layout import _flat
from pdf_parts import copies, is_title, row

# What the app calls each kind of file.
KINDS = ("species", "background", "feat", "magic_item", "equipment", "monster", "rule")


CREDIT = re.compile(r"^(?:(?:created|written|made|designed|homebrew|original|concept|art) )?by:? \S.{1,60}$", re.I)


def credited(secs):
    """"By Sedge Marrow" right under a title says who made the thing. The thing is named by the title over it, and its text goes on under that."""
    for a, b in zip(secs, secs[1:]):
        if is_title(a) and is_title(b) and not a.parts and b.rank < a.rank - 0.1 and not a.box and CREDIT.match(b.title.strip()):
            a.parts, b.parts, a.ends = [("p", b.title), *b.parts], [], max(a.ends, b.ends)
            b.title = b.printed = ""
    return secs


def find(secs, document, skip=(), doc=None):
    """`skip`: (the letters of a title, its page) of what another reader has whole already (spells).

    "taken" is what is a thing for certain. A rule or a list of goods may stand in the
    middle of a class, and is left there too. `doc` is the whole book, for what only its lines show
    (creatures set in two lines each)."""
    secs = credited(copies(secs))
    kinds, taken = {}, {i for i, s in enumerate(secs) if s.title and (_flat(s.title), s.page) in skip}
    for i in taken:
        secs[i].parts = []
    for kind, read in (("species", pdf_folk.read_species), ("background", pdf_folk.read_backgrounds), ("feat", pdf_feats.read_feats), ("magic_item", pdf_items.read_items)):
        kinds[kind], mine = read(secs, document)
        taken |= mine
        for i in mine:
            secs[i].parts = []                      # the title stays, as the border of what stands before it
    refused = set()
    kinds["monster"] = pdf_rows.read_rows(secs, document, refused, doc)
    if kinds["monster"]:
        for s in secs:
            s.parts = [(k, p) for k, p in s.parts if k != "table" or id(p) in refused or not pdf_rows.is_theirs(p)]
    kinds["equipment"], goods = pdf_goods.read_goods(secs, document)
    kinds["rule"], _ = pdf_rules.read_rules(secs, document, taken | goods)
    return {"kinds": {k: v for k, v in kinds.items() if v}, "taken": taken}


def own_name(name):
    """"Sage Subclass: Path of Reeds" -> "Path of Reeds"."""
    m = re.match(r"^(?:[A-Z][\w'\u2019]+ )?(?:Subclass|Archetype)\s*[:\u2013\u2014-]\s*(\S.+)$", name or "")
    return m.group(1) if m else name


ABOUT = re.compile(r"\bparts of an? \w+|^(?:feat|species|background|race|spell|item)s? (?:descriptions?|list|options)$", re.I)
OF_A_CLASS = re.compile(r"^(?:hit (?:point )?di(?:c|)e|hit points|proficiencies|starting equipment|[a-z]+ subclass|martial archetype|ability score improvement)$", re.I)


def is_class_itself(record, whole=None):
    """Are these the features of the class itself? They have the marks of one, and its text holds most of them."""
    feats = record["features"]
    inside = len(feats) if whole is None else sum(1 for f in feats if _flat(f["text"])[:60] in whole)
    # No subclass has a feature in which one chooses a subclass.
    if any(re.fullmatch(r"[a-z]+ subclass", f["name"].strip(), re.I) and re.search(r"\b(?:choose|select|pick)\b[^.]{0,60}\bsubclass\b", f["text"], re.I) for f in feats):
        return True
    return any(OF_A_CLASS.match(f["name"].strip()) for f in feats) and inside >= 0.6 * len(feats)


def is_grown(record):
    """Is this "subclass" a thing or a spell that grows by level?"""
    return pdf_items.grown(record["name"], record["features"], record.get("class"))


def grown_thing(record, document):
    """A thing with steps, that was cut out as a run of levels: its row, with what it does not say named."""
    steps = [{"at": f"level {f['level']}", "level": f["level"], "rarity": None, "text": f["text"]} for f in record["features"]]
    text = "\n\n".join(list((record.get("flavor") or {}).get("lede") or []) + [f"**{f['name'] or 'Level ' + str(f['level'])}.** {f['text']}" for f in record["features"]])
    return {**row(record["name"], text, record["pages"][0], {"kind": None, "rarity": None, "attunement": bool(re.search(r"attune", text, re.I)), "attunementNote": None, "text": text, "steps": steps},
                  ["rarity", "what kind of thing it is"], document), "last": record["pages"][1]}
