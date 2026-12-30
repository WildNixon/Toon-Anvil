"""leftovers.py - a second look at the parts of a book: those that no list took, and those in the wrong one.

The reader of PDFs knows a spell by its "Casting Time:" and an item by its "Wondrous
item, rare". A book that prints no such line leaves the words in unclassified.json.
This says of such a part what it looks like, by how it is written:

    looks_like(text, title="")  "spell", "item", "creature", "feature", "rule", or None
    reads_otherwise(kind, text, title="")   the same of a part that is filed as `kind`, only when it reads like
                                something else; "other" is a story, or any text that is no thing at all
    looks(path, rows, kind)     one of the two for every row of a list of a book, kept until the file changes

It decides nothing. No file is written to and no part is moved: the DM says yes or no
to each. When it is not sure it says nothing, and to speak against the reader, who saw
the page, it has to be surer.

The numbers are in leftovers.json: for each word, and each few words in a row, how much
it speaks for each kind. They were learned by tools/leftovers_train.py from the free
rules (SRD 5.2.1) and from invented text, and from no other book.
"""
from __future__ import annotations

import json
import math
import re
import threading
from pathlib import Path

NUMBERS = Path(__file__).resolve().parent / "leftovers.json"
FEWEST, MOST = 12, 120         # words: with fewer nothing is said, and more are not looked at
TOLD = "no other list has these words"        # pdf_rest.py says this of a part, and other things of a list of contents or a running title
# What a part of each list may well read like. A list that is not here is not asked about.
FILED = {"spell": {"spell"}, "magic_item": {"item"}, "monster": {"creature"}, "feat": {"feature"}, "class_options": {"feature"}, "rule": {"rule"},
         "species": {"feature", "rule", "other"}, "background": {"feature", "rule", "other"}}
# Words that say the same of a text: one kind of damage is as good as another.
GROUP = {w: f"~{name}" for name, all_ in {
    "damage": "acid cold fire force lightning necrotic poison psychic radiant thunder slashing piercing bludgeoning",
    "ability": "strength dexterity constitution intelligence wisdom charisma",
    "condition": "blinded charmed deafened frightened grappled incapacitated invisible paralyzed petrified poisoned prone restrained stunned unconscious exhaustion",
    "class": "barbarian bard cleric druid fighter monk paladin ranger rogue sorcerer warlock wizard artificer",
    "number": "one two three four five six seven eight nine ten twenty hundred",
    "time": "minute minutes hour hours round rounds day days week weeks",
    "gear": "ring cloak boots gloves helm hat amulet necklace sword blade dagger bow staff wand rod robe armor shield belt cap lantern bottle vial potion flask coin key mirror bell knife hammer "
            "spoon mask scarf brooch",
    "body": "bite claw claws tail tentacle tentacles jaws beak horn horns wing wings maw sting stinger talons slam",
}.items() for w in all_.split()}

_model = None
_seen: dict[str, tuple] = {}
_lock = threading.Lock()


def words_of(text: str, title: str = "") -> list[str]:
    """What is looked at: small letters, any number as "#", any dice as "#d#", and its own name as "thing"."""
    text = re.sub(r"[*_|]+", " ", str(text or "")).replace("\u2019", "'")
    text = re.sub(r"(?<=\w)[-\u00ad]\s*\n\s*(?=[a-z])", "", text)
    if len(title) > 2:
        text = re.sub(rf"(?<!\w){re.escape(title)}(?!\w)", "thing", text, flags=re.I)
    found = re.findall(r"[a-z']+|\d+d\d+|\d+|[+:]", text.lower())[:MOST]
    return ["#" if w.isdigit() else "#d#" if w[0].isdigit() else w for w in found]


def _group(w: str) -> str:
    """The group a word is of, or the word without its ending."""
    if w in GROUP:
        return GROUP[w]
    return next((w[:-len(e)] for e in ("ing", "ies", "ed", "es", "s", "ly") if len(w) > len(e) + 3 and w.endswith(e)), w)


def marks_of(words: list[str]) -> set[str]:
    """What is counted, each once: words and two in a row; "=" groups, two and three in a row; "^" how it begins."""
    g = [_group(w) for w in words]
    pairs, threes = zip(words, words[1:]), zip(g, g[1:], g[2:])
    return {*words, *map(" ".join, pairs), *("=" + a for a in g), *(f"={a} {b}" for a, b in zip(g, g[1:])), *("=" + " ".join(x) for x in threes),
            *("^" + w for w in words[:1]), "^" + " ".join(words[:2]), "^" + " ".join(g[:3])}


def _load() -> dict:
    global _model
    if _model is None:
        _model = json.loads(NUMBERS.read_text(encoding="utf-8"))
    return _model


def chances(words: list[str], model: dict | None = None) -> dict[str, float]:
    """How likely each kind is, together 1."""
    m = model or _load()
    marks, table = marks_of(words), m["marks"]
    sums = [0.0] * len(m["kinds"])
    for mark in marks:
        for i, n in enumerate(table.get(mark, ())):
            sums[i] += n
    size = m["unit"] / math.sqrt(max(1, len(marks)))
    sums = [s * size + b for s, b in zip(sums, m["base"])]
    top = max(sums)
    each = [math.exp(s - top) for s in sums]
    return {k: e / sum(each) for k, e in zip(m["kinds"], each)}


def looks_like(text: str, title: str = "", model: dict | None = None) -> str | None:
    m = model or _load()
    words = words_of(text, title)
    if len(words) < FEWEST:
        return None
    kind, sure = max(chances(words, m).items(), key=lambda x: x[1])
    return kind if kind != "other" and sure >= m["sure"] else None


def reads_otherwise(filed: str, text: str, title: str = "", model: dict | None = None) -> str | None:
    m = model or _load()
    words = words_of(text, title)
    if filed not in FILED or len(words) < FEWEST:
        return None
    kind, sure = max(chances(words, m).items(), key=lambda x: x[1])
    return kind if kind not in FILED[filed] and sure >= m["surer"] else None


def _look(row, kind: str) -> str | None:
    if not isinstance(row, dict):
        return None
    text, title = row.get("text") or "", row.get("title") or ""
    if kind != "unclassified":
        return reads_otherwise(kind, text, title)
    return looks_like(text, title) if row.get("evidence") == TOLD else None


def looks(path: Path, rows: list, kind: str = "unclassified") -> list[str | None]:
    """One word or None for each row. A list of parts is asked for at every look at the library, so it is worked out once."""
    try:
        is_ = path.stat()
        stamp = (is_.st_mtime_ns, is_.st_size, len(rows))
        with _lock:
            had = _seen.get(str(path))
        if had and had[0] == stamp:
            return had[1]
        said = [_look(r, kind) for r in rows]
    except (OSError, ValueError, KeyError, TypeError):
        return [None] * len(rows)              # the list of the book is worth more than a guess about it
    with _lock:
        _seen[str(path)] = (stamp, said)
    return said
