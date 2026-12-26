"""What a whole class says of itself, taken from its text as the reader wrote it.

The reader gives a class as a name and a text with its tables in it. Here the hit
die, the saving throws, the proficiencies and the table of levels are read out of
that text, in both editions, into the shape the app keeps a class in. A title that
has none of these is a chapter about classes, and no class.
"""
from __future__ import annotations

import re

from pdf_layout import GENERIC, NTH, ORDINALS, _flat, markdown, shown
from pdf_parts import end_of, is_title, text_of

LABELS = {
    "primaryAbility": r"primary abilit(?:y|ies)|key abilit(?:y|ies)", "savingThrows": r"saving throw(?: proficiencie)?s?", "skillChoices": r"skills?(?: proficiencies)?",
    "weaponProficiencies": r"weapons?(?: proficiencies| training)?", "armorTraining": r"armou?r(?: training| proficiencies)?", "toolProficiencies": r"tools?(?: proficiencies)?",
    "startingEquipment": r"starting equipment", "spellcastingAbility": r"spellcasting ability",
}
AT = re.compile("|".join(rf"(?P<{k}>(?:(?<=\n)|(?<=[^\w ] )|(?<=[a-z\d] ))(?:\| |\*\*|- )?(?:{p})(?:\s*\||[.:]\*\*|\*\*[.:]?|:|\n+(?=You start)))" for k, p in LABELS.items()), re.I)
DIE = re.compile(r"\bHit (?:Point )?(?:Dice|Die)\b[\s*|:.]*(?:1\s?)?(d\d+)\b|\bHit (?:Point )?(?:Dice|Die)\b[^.\n]{0,40}?\b1?(d(?:6|8|10|12))\b", re.I)
ABOUT = re.compile(r"\b(?:by class|creation|multiclassing|class(?:es)? (?:features?|table|overview|list)|classes|chapter|appendix|step \d|how to)\b", re.I)


def _progression(text):
    """The table of levels: [{"level": 1, "cells": {column: text}}], from the longest table that counts them."""
    best, named = [], False
    for table in re.findall(r"(?:^\|.*\|[ ]*(?:\n|$))+", text, re.M):
        rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in table.strip().split("\n")]
        if len(rows) < 4 or not re.search(r"\blevel\b", rows[0][0], re.I):
            continue
        made = []
        for r in rows[2:]:
            m = re.match(rf"^(?:(\d{{1,2}})(?:st|nd|rd|th)?|({NTH}))$", r[0], re.I)
            if m:
                made.append({"level": int(m.group(1)) if m.group(1) else ORDINALS.index(m.group(2).lower()) + 1,
                             "cells": {h or f"Column {n + 2}": c for n, (h, c) in enumerate(zip(rows[0][1:], r[1:])) if c}})
        # A class has its levels from the 1st on, in some books past the 20th. A table that begins above the 20th, of the parties of levels 21 to 30, is none of a class.
        # The table that names the features of each level is the class's own, before a longer one of its spell slots.
        features = any(re.search(r"\bfeatures?\b", h, re.I) for h in rows[0][1:])
        if made and (features, len(made)) > (named, len(best)) and [m["level"] for m in made] == sorted({m["level"] for m in made}) and made[0]["level"] <= 20:
            best, named = made, features
    return best


def _features(progression):
    names = r"\bfeatures?\b"
    for row in progression:
        # A column's heading may have slipped by one; the names are where the words are.
        said = next((c for h, c in row["cells"].items() if re.search(names, h, re.I) and re.search(r"[A-Za-z]{3}", c)), None) \
            or next((c for c in row["cells"].values() if re.search(r"[A-Za-z]{4}", c)), "")
        row["features"] = [shown(x) for x in re.split(r",\s*(?![^(]*\))", said) if re.search(r"[A-Za-z]", x)]
    return progression


def class_record(name, text, page, document):
    """(record, missing) of a class; (None, []) for a title that is none."""
    die = DIE.search(text)
    hits = list(AT.finditer("\n" + text))
    said = {}
    for n, m in enumerate(hits):
        end = hits[n + 1].start() if n + 1 < len(hits) else len(text) + 1
        value = re.split(r"\n\n|\|\s*\n|\n", ("\n" + text)[m.end():end].strip("\n"), maxsplit=1)[0].strip(" |*-\n")
        if m.lastgroup == "startingEquipment" and value.endswith(":"):
            value = "; ".join(re.findall(r"^- (.+)$", ("\n" + text)[m.end():end], re.M)) or value
        if value and m.lastgroup not in said and len(value) < 900:
            said[m.lastgroup] = value
    saves = re.findall(r"\b(Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma|STR|DEX|CON|INT|WIS|CHA)\b", said.get("savingThrows", ""), re.I)
    progression = _features(_progression(text))
    if ABOUT.search(name) and not progression or not (die or len(saves) > 1 or len(progression) > 9):
        return None, []
    record = {"id": re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"), "name": name, "hitDie": (die.group(1) or die.group(2)).lower() if die else None,
              "savingThrows": [s.title() if len(s) > 3 else s.upper() for s in saves][:3], **{k: said.get(k) for k in LABELS if k != "savingThrows"},
              "progression": progression, "source": {"document": document, "page": page}, "custom": True}
    missing = [word for word, there in (("hit die", die), ("saving throws", saves), ("the table of levels", progression)) if not there]
    return record, missing


def _bare(title):
    """"The Lamplighter", "Class: Lamplighter", "Lamplighter Features" -> "Lamplighter"."""
    t = re.sub(r"^(?:the|(?:new |homebrew |base )?class\s*[:\u2013\u2014-])\s+", "", title.strip(" .:"), flags=re.I)
    return re.sub(r"\s+(?:(?:class )?(?:features|table|traits|details)|(?:base |homebrew )?class)$", "", t, flags=re.I).strip()


def alone(secs, subclasses, document):
    """The one class that a small PDF is about, whole, or None.

    It has one table of levels, a hit die or saving throws, and a name that its own
    lines say ("1d8 per lamplighter level", "As a lamplighter, you gain")."""
    tables = [i for i, s in enumerate(secs) for k, p in s.parts if k == "table" and len(_progression(markdown(p))) >= 10]
    if len(tables) != 1:
        return None
    table = tables[0]
    names = [(i, _bare(secs[i].title)) for i in range(len(secs)) if is_title(secs[i])]
    words = "\n".join(s.text for s in secs)
    said = {_flat(x) for x in re.findall(r"\bper ([\w' -]{3,30}?) level\b|\bAs an? ([\w' -]{3,30}?), you\b", words, re.I) for x in x if x}
    parents = [(i, n) for i, n in names if i <= table < end_of(secs, i) and n and not ABOUT.search(n) and not GENERIC.match(n)]
    sure = [(i, n) for i, n in names if _flat(n) in said] or [(i, n) for i, n in parents if sum(_flat(m).startswith(_flat(n)) for _, m in names) > 1]
    if not sure or not parents:
        return None
    at, name = sure[0]
    first = min(at, next((i for i, n in parents if _flat(n) == _flat(name)), at), table)
    own = {_flat(s["name"]) for s in subclasses}
    stop = next((i for i, n in names if i > max(first, table) and (_flat(secs[i].title) in own or _flat(n) in own)), len(secs))
    text = text_of([(k, p) for part in secs[first:stop] for k, p in ([("p", _title(part))] if _title(part) and part is not secs[first] else []) + part.parts])
    record, missing = class_record(name, text, secs[first].page, document)
    if not record or not record["hitDie"] and not record["savingThrows"]:
        return None
    return {"title": name, "text": text, "page": secs[first].page, "chars": len(text), "record": record, "missing": missing}


def _title(s):
    name = shown(s.printed or s.title or "")
    return f"Level {s.level}" if not name and s.wide and s.level else name


def finish(classes, document):
    """(the classes with their record, the titles that are none)."""
    good, bad = [], []
    for c in classes:
        # A class cut out under the title of the whole PDF says its own name with its hit die.
        own = re.search(r"\bHit (?:Point )?(?:Dice|Die)\b[\s*|:.]*1?\s?d\d+ per ([A-Za-z][\w' -]{2,28}?) level\b", c["text"], re.I)
        sure = c.pop("sure", False)              # its own pages say its name, whatever class the hit die was copied from
        if own and _flat(own.group(1)) not in _flat(c["title"]) and not sure:
            c["title"] = shown(own.group(1).title())
        record, missing = class_record(c["title"], c["text"], c.get("page"), document)
        if record:
            c["record"], c["missing"] = record, missing
            good.append(c)
        else:
            bad.append(c)
    return good, bad
