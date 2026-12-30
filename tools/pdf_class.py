"""What a whole class says of itself, taken from its text as the reader wrote it.

The reader gives a class as a name and a text with its tables in it. Here the hit
die, the saving throws, the proficiencies and the table of levels are read out of
that text, in both editions, into the shape the app keeps a class in. A title that
has none of these is a chapter about classes, and no class.
"""
from __future__ import annotations

import re
from collections import Counter

from pdf_layout import CLASS_PART, GENERIC, JUNK, NTH, ORDINALS, _flat, markdown, shown
from pdf_parts import end_of, is_title, paragraphs, text_of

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
        if len(rows) > 4 and not re.search(r"\b(?:level|lvl?)\b", rows[0][0], re.I) and re.fullmatch(r"(?:class )?(?:level|lvl?)\.?", rows[2][0], re.I):
            # The heading is of two lines: "Spell Slots" over the numbers, and the names of the columns under it.
            rows = [[c or rows[0][n] for n, c in enumerate(rows[2])], rows[1], *rows[3:]]
        if len(rows) < 4 or not re.search(r"\b(?:level|lvl?)\b", rows[0][0], re.I):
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


def features_in(secs, progression):
    """The class's own features, each with its level and its text: the titles that its table names, or that say a level, and are of one size."""
    named = {_flat(re.sub(r"\(.*?\)", "", f)): r["level"] for r in reversed(progression) for f in r["features"]}
    titles = [i for i, s in enumerate(secs) if is_title(s) and not s.box and not CLASS_PART.match(s.title.strip(" :")) and not JUNK.match(s.title)]
    level = {i: secs[i].level or named.get(_flat(re.sub(r"\(.*?\)", "", secs[i].title))) for i in titles}
    sure = [i for i in titles if level[i]]
    if len(sure) < 2:
        return []
    size = Counter(round(secs[i].rank, 1) for i in sure).most_common(1)[0][0]
    mine = [i for i in titles if level[i] and (abs(secs[i].rank - size) <= 0.1 or _flat(re.sub(r"\(.*?\)", "", secs[i].title)) in named)]
    out = []
    for n, i in enumerate(mine):
        stop = next((j for j in titles if j > i and (j in mine or secs[j].rank >= secs[i].rank - 0.1)), len(secs))
        out.append({"name": _said_level(shown(secs[i].title)), "level": level[i], "text": text_of(paragraphs(secs[i:stop])), "page": secs[i].page})
    return out


def _said_level(title):
    """"1st Level: Spellcasting", "Level 1: Spellcasting" -> "Spellcasting"."""
    return re.sub(rf"^(?:{NTH}[- ]level|level \d+)\s*[:\u2013\u2014-]\s*(?=\w)", "", title, flags=re.I)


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
        return _by_its_words(secs, document, subclasses) if not tables else None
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
    record["features"] = features_in(secs[first:stop], record["progression"])
    title = name.title() if name.isupper() else name          # as it is set, "THE LAMPLIGHTER"
    record["name"] = title
    return {"title": title, "text": text, "page": secs[first].page, "chars": len(text), "record": record, "missing": missing}


GAINS = re.compile(r"\b(?:As an?|An?) ([\w' -]{3,30}?),? (?:you )?gains? the following class features\b", re.I)


def _by_its_words(secs, document, subclasses=()):
    """A class whose table is a picture, or is not there: its page says "As a lamplighter, you gain the following class features",
    and a hit die and saving throws stand under it."""
    names = {_flat(x): x for x in GAINS.findall("\n".join(s.text for s in secs))}
    if len(names) != 1:
        return None
    flat, name = next(iter(names.items()))
    heads = [i for i, s in enumerate(secs) if is_title(s) and _flat(_bare(s.title)) == flat]
    die = next((i for i, s in enumerate(secs) if DIE.search(f"{s.title}: {s.text}")), None)
    if die is None:
        return None
    first = min([i for i in heads if i <= die] or [die])
    own = {_flat(s["name"]) for s in subclasses}
    # A subclass begins under the title over its first feature.
    firsts = [next((i for i, s in enumerate(secs) if i > die and is_title(s) and _flat(s.title) == _flat(x["features"][0]["name"]) and x["pages"][0] <= s.page <= x["pages"][1]), None)
              for x in subclasses if x["features"]]
    after = [max((j for j in range(die + 1, i) if is_title(secs[j]) and secs[j].rank > secs[i].rank + 0.1), default=i) for i in firsts if i is not None] + [i for i, s in enumerate(secs) if i > die and is_title(s) and _flat(s.title) in own] \
        + [i for i, s in enumerate(secs) if i > die and is_title(s) and (GENERIC.match(s.title.strip(" :")) and re.search(r"sub-?class", s.title, re.I) or re.search(r"\bspells$|\bspell list$", s.title, re.I))
             and s.rank >= max(x.rank for x in secs[die:i] if is_title(x)) - 0.1 and any(x.level for x in secs[die:i])]
    stop = min(after, default=len(secs))
    title = shown(name.title())
    text = text_of([(k, p) for part in secs[first:stop] for k, p in ([("p", _title(part))] if _title(part) and part is not secs[first] else []) + part.parts])
    record, missing = class_record(title, text, secs[first].page, document)
    features = features_in(secs[first:stop], []) if record else []
    if not record or not record["hitDie"] or not record["savingThrows"] or len(features) < 3:
        return None
    record["features"] = features
    return {"title": title, "text": text, "page": secs[first].page, "chars": len(text), "record": record, "missing": missing}


def _title(s):
    name = shown(s.printed or s.title or "")
    return f"Level {s.level}" if not name and s.wide and s.level else name


def finish(classes, document):
    """(the classes with their record, the titles that are none)."""
    good, bad = [], []
    for c in classes:
        # A class cut out under the title of the whole PDF says its own name with its hit die.
        own = re.search(r"\bHit (?:Point )?(?:Dice|Die)\b[\s*|:.]*1?\s?d\d+ per ([A-Za-z][\w' -]{2,28}?) level\b", c["text"], re.I)
        mine = c.pop("secs", None)
        sure = c.pop("sure", False)              # its own pages say its name, whatever class the hit die was copied from
        if own and _flat(own.group(1)) not in _flat(c["title"]) and not sure:
            c["was"], c["title"] = c["title"], shown(own.group(1).title())
            # Its own title further on is where it begins: what stands before it is of the document.
            at = next((i for i, s in enumerate(mine or []) if is_title(s) and _flat(_bare(s.title)) == _flat(c["title"])), 0)
            if at and not any(DIE.search(f"{s.title}: {s.text}") for s in mine[:at]):
                mine = mine[at:]
                c["page"] = mine[0].page
                c["text"] = text_of([(k, p) for s in mine for k, p in ([("p", _title(s))] if _title(s) else []) + s.parts])
                c["chars"] = len(c["text"])
        record, missing = class_record(c["title"], c["text"], c.get("page"), document)
        if record:
            record["features"] = features_in(mine, record["progression"]) if mine else []
            c["record"], c["missing"] = record, missing
            good.append(c)
        else:
            bad.append(c)
    return good, bad


def carry_on(subclasses):
    """Put together what a picture's caption or a companion's block has cut in two.

    Every subclass of the game begins by the 3rd level. A run right behind one, that begins later and where
    that one ends, is the rest of it, and the title between them named something else."""
    out = []
    for s in subclasses:
        first = min((f["level"] for f in s["features"]), default=0)
        before = [] if first <= 3 or s.get("classSource") == "said" else [
            x for x in out if x["pages"][0] <= s["pages"][0] <= x["pages"][1] + 1 and max(f["level"] for f in x["features"]) <= first and min(f["level"] for f in x["features"]) <= 3]
        if before:
            x = before[-1]
            x["features"] = x["features"] + s["features"]
            x["pages"] = [x["pages"][0], max(x["pages"][1], s["pages"][1])]
            x["extractionWarning"] = re.sub(r"^Read from pages \d+ to \d+", f"Read from pages {x['pages'][0]} to {x['pages'][1]}", x["extractionWarning"])
        else:
            out.append(s)
    return out


def adopt(subclasses, classes, secs):
    """Give the subclasses that name no class to the whole class of the document they stand behind.

    The class must be theirs by more than its place: a title over them is one of its features ("Following Suit"),
    their words or a title over them say its name, or they come at the very levels where its table says so."""
    classes = sorted((c for c in classes if c.get("page")), key=lambda c: c["page"])
    for s in subclasses:
        c = next((c for c in reversed(classes) if c["page"] <= s["pages"][0]), None)
        # Its class was guessed from its words or its levels: a title over it that is a feature of the class knows better.
        guessed = s.get("class") and s.get("classSource") in ("words", "levels")
        if c is None or s.get("class") and not guessed:
            continue
        at = next((i for i, x in enumerate(secs) if is_title(x) and _flat(x.title) == _flat(s["name"]) and s["pages"][0] - 1 <= x.page <= s["pages"][1]), None)
        over, rank = [], secs[at].rank if at is not None else 0
        for x in reversed(secs[:at] if at is not None else []):
            if x.page < c["page"]:
                break
            if is_title(x) and x.rank > rank + 0.1:
                over.append(x)
                rank = x.rank
        one = lambda t: re.sub(r"(?:ies|y|s)$", "", _flat(t))          # noqa: E731
        rows = c["record"].get("progression") or []
        gives = Counter(one(f) for r in rows for f in r["features"] if not re.search(r"ability score|\(", f, re.I))
        names = {one(f["name"]) for f in c["record"].get("features", [])} | set(gives)
        name = re.compile(rf"\b{re.escape(c['title'])}s?\b", re.I)
        words = " ".join([*(f"{x.title} {x.prose[:600]}" for x in over), *(f["text"] for f in s["features"]), *map(str, s["flavor"]["lede"])])
        often = {f for f, n in gives.items() if n > 2 and re.search("feature|path|archetype|subclass|speciali", f)}
        when = {r["level"] for r in rows if often & {one(f) for f in r["features"]}}
        mine = bool({one(x.title) for x in over} & names)
        if mine or not guessed and (name.search(words) or {f["level"] for f in s["features"]} == when and when):
            s["class"], s["classSource"] = c["title"].lower(), "chapter"
    return subclasses


def no_subclass(s):
    """A run of features by level that is no subclass: what a background, a kind of people or a prize gives, or a list of pages.

    The game names no subclass "Benefits" or "Traits", and no feature after the page it stands on."""
    if s.get("ofNone") or re.search(r"\bclasses\b|\bclass (?:features?|options?|abilit(?:y|ies)|table|details|variants?|guide|changes)\b|^(?:(?:the|your|new|a|prestige|base|homebrew|custom|class) )*class\b(?! of\b)", s["name"], re.I):
        return True
    if s.get("class") and s.get("classSource") in ("said", "chapter"):
        return False
    pages = sum(bool(re.search(r"\b(?:page|p\.) ?\d+$", f["name"].strip(), re.I)) for f in s["features"])
    # A subclass may be called "Reed Traits": its features come at three levels or more, past the 10th, and it is of a class.
    steps = {f["level"] for f in s["features"]}
    whole = s.get("class") and len(steps) > 2 and max(steps) > 10 and len(s["name"].split()) > 1
    return bool(re.search(r"\b(?:benefits|traits|boons)$", s["name"], re.I)) and not whole or pages > 1


LIST = re.compile(r"\bspell list$|\bspells$", re.I)
AT_LEVEL = re.compile(r"^(?:(?P<zero>cantrips?)(?: ?\(.*\))?|(?:(?P<n>\d)(?:st|nd|rd|th)[- ]level|level (?P<m>\d))(?: spells?)?)$", re.I)


def _in_list(s):
    """The names in a list of spells, or None where the page does not part one from the next."""
    out = []
    for kind, p in s.parts:
        if kind == "table":
            return None
        out += [x.strip(" -*\u2022") for x in (re.split(r",\s*", p) if p.count(",") > 1 else p.split("\n"))]
    out = [x for x in out if x]
    return out if len(out) > 1 and all(len(x.split()) < 7 and re.match(r"[A-Z]", x) and not re.search(r"[.:]$", x) for x in out) else None


def _by_lines(s, lines):
    """The names under the title of a level that are each a line of their own, however they are set; or None.

    `lines` are the lines of the book: a paragraph made of them no longer says where one name ends."""
    at = next((i for i, ln in enumerate(lines) if ln.page == s.page and _flat(ln.text) == _flat(s.printed or s.title or "")), None)
    if at is None or at + 1 >= len(lines):
        return None
    head, first, out = lines[at], lines[at + 1], []
    for ln in lines[at + 1:]:
        if ln.page > head.page + 1 or abs(ln.size - first.size) > 0.6 or ln.bold != first.bold or AT_LEVEL.match(ln.text.strip(" :")) or ln.y - head.y > 0 and ln.page == head.page and ln.gap > 3 * ln.size:
            break
        for t, _, _ in ln.cells:
            t = t.strip(" -*\u2022")
            if out and t and (t[0].islower() or out[-1].split()[-1].lower() in ("of", "the", "and", "from", "to", "with")):
                out[-1] += " " + t                       # a long name on two lines
            elif t:
                out.append(t)
    return out if len(out) > 1 and all(len(x.split()) < 8 and len(x) < 50 and re.match(r"[A-Z]", x) and not re.search(r"[.:,;]$", x) for x in out) else None


def spell_lists(classes, secs, lines=()):
    """Put into a class's record the spells it may learn, by level, from the pages "Lamplighter Spell List" with a title for each level.

    A level whose names run into one another is left out, and "spellListCut" says so. [(class, page)] of the lists that could not be read."""
    lost = []
    for c in classes:
        at = [i for i, s in enumerate(secs) if is_title(s) and LIST.search(s.title.strip(" :")) and s.page >= (c.get("page") or 0)
              and (re.search(rf"\b{re.escape(c['title'])}\b", s.title, re.I) or len(classes) == 1 and re.fullmatch(r"(?:the )?(?:class )?spell list", s.title.strip(" :"), re.I))]
        for i in at:
            found, cut = {}, []
            for s in secs[i + 1:end_of(secs, i)]:
                m = not s.run_in and AT_LEVEL.match(_title(s).strip(" :"))
                if m:
                    level = "0" if m.group("zero") else m.group("n") or m.group("m")
                    names = _by_lines(s, lines) or _in_list(s)
                    if names and level not in found:
                        found[level] = names
                    elif not names:
                        cut.append(int(level))
            if len(found) > 1 or found and cut:
                c["record"]["spellList"] = found
                if cut:
                    c["record"]["spellListCut"] = sorted(set(cut))
                break
        else:
            lost += [(c["title"], secs[at[0]].page)] if at else []
    return lost
