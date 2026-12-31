"""leftovers.py - a second look at the parts of a book: those that no list took, and those in the wrong one.

The reader of PDFs knows a spell by its "Casting Time:" and an item by its "Wondrous
item, rare". A book that prints no such line leaves the words in unclassified.json.
This says of such a part what it looks like, by how it is written:

    looks_like(text, title="")  "spell", "item", "creature", "feature", "rule", or None
    reads_otherwise(kind, text, title="")   the same of a part that is filed as `kind`, only when it reads like
                                something else; "other" is a story, or any text that is no thing at all
    things_in(text)             the things that stand in one part, where a book prints its names like its text and
                                the reader could not tell them apart: [{title, looks, at, to}]
    looks(path, rows, kind)     what is said of every row of a list of a book, kept until the file changes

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


# How a sentence of a thing begins. "Crooked Kettle For the duration" is a name and a sentence.
BEGINS = set("""A An The This These Those That You Your When Whenever While If As At For In On Once Each Every Any All Until During Before After With Without By From To Of One Two Three
    Choose Make Take Touch Place Point Pick Roll Give Speak Whisper Say Call Throw Draw Hold Name Whoever Whatever Whichever Anyone Anybody Everybody Nobody No It Its Up Starting Beginning Only
    Some Most Both Creatures Creature Characters Instead Not Now Then There Through Over Under Using Wearing Worn Made Carved Drinking Holding Neither Within""".split())
_SMALL = "of|the|and|in|a|an|to|for|from|with|on"
_CAPITAL = r"[A-Z][\w'\u2019-]*"
_PLAIN = re.compile(rf"((?:{_CAPITAL}|{_SMALL})(?: (?:{_CAPITAL}|{_SMALL})){{0,6}}) ({_CAPITAL}),? (?=[a-z\d])")
_STOP = re.compile(rf"({_CAPITAL}(?: (?:{_CAPITAL}|{_SMALL})){{1,6}})[.:] (?=[A-Z])")
# Names that stand inside a thing.
_INSIDE = re.compile(r"at higher levels|using a higher|cantrip upgrade|higher levels|ability score|random propert|sentien|personality|curse|benefits?|repeatable|option|charges|destroying|variant|level \d", re.I)


def name_over(paragraph: str) -> tuple[str, str] | None:
    """(name, how) of a paragraph that begins with the name of a thing: "plain", "stop" with a full stop after it,
    or "maybe" when the sentence begins with a word that could be a name as well."""
    m = _STOP.match(paragraph)
    if m:
        return None if _INSIDE.search(m[1]) else (m[1], "stop")
    m = _PLAIN.match(paragraph)
    if not m or not m[1].split()[-1][0].isupper() or m[1].split()[0] in BEGINS - {"The", "A", "An"} or m[1] in BEGINS or _INSIDE.search(m[1]):
        return None
    return m[1], "plain" if m[2] in BEGINS else "maybe"


def _at_least(sure: float, text: str, title: str, m: dict) -> str | None:
    return looks_like(text, title, {**m, "sure": sure})


def things_in(text: str, model: dict | None = None) -> list[dict]:
    """The things in one part, each with its paragraphs `at` up to `to`. Empty when it is one thing, or none."""
    m = model or _load()
    parts = str(text or "").split("\n\n")
    names = [(i, *n) for i, x in enumerate(parts) if (n := name_over(x))]
    # A name that is only a guess has to have a thing under it.
    names = [n for n in names if n[2] != "maybe" or _at_least(m["surer"], parts[n[0]][len(n[1]):], n[1], m)]
    if not names or names == [names[0]] and names[0][0] == 0:
        return []
    # What stands before the first name is a thing itself: the names are parts of it ("Healing Light", "Searing Light").
    if names[0][0] and looks_like("\n\n".join(parts[:names[0][0]]), model=m):
        return []
    # "Keen Smell. ..." and "Bite. ..." are of one creature, and a feature has its parts like that too: see several().
    if all(how == "stop" for _, _, how in names) and looks_like(text, model=m) in ("creature", "feature", "rule"):
        return []
    out = []
    for (at, name, _), to in zip(names, [i for i, _, _ in names[1:]] + [len(parts)]):
        looks = looks_like("\n\n".join(parts[at:to])[len(name):].lstrip(".: "), name, m)
        if looks:
            out.append({"title": name, "looks": looks, "at": at, "to": to})
    return out


def several(text: str) -> bool:
    """Names stand in it more than once. Whether they are things or parts of one thing nobody can tell from the words."""
    return sum(1 for x in str(text or "").split("\n\n") if name_over(x)) > 1


def _look(row, kind: str) -> str | dict | None:
    if not isinstance(row, dict):
        return None
    text, title = row.get("text") or "", row.get("title") or ""
    if kind != "unclassified":
        return reads_otherwise(kind, text, title)
    if row.get("evidence") != TOLD:
        return None
    things = things_in(text)
    if things:
        at = {t["at"] for t in things}
        more = sum(1 for i, x in enumerate(text.split("\n\n")) if i not in at and (n := name_over(x)) and n[1] != "maybe")
        return {"things": things, **({"more": more} if more else {})}
    kind = looks_like(text, title)
    return {"looks": kind, "several": True} if kind and several(text) else kind


def looks(path: Path, rows: list, kind: str = "unclassified") -> list:
    """For each row one word, None, or more than a word: {looks, several} or {things, more}. A list of parts is asked for at every look at the library, so it is worked out once."""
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
