"""Magic items, each whole: with its table, and with its steps when it grows.

An item is a title with a line under it that says what it is and how rare:
"Wondrous item, uncommon (requires attunement)". What stands under it until the next
title as large is its text.

Some grow. The steps stand under small titles ("Dormant", "5th Level", "Rare"), in a
table by level, in the text ("At 5th level, the blade ..."), or as items of one name
one after the other ("Ash Hook (Rare)", "Ash Hook (Very Rare)"). Each way gives one
thing with record.steps = [{at, level, rarity, text}].

    read_items(secs, document)    ([row], {numbers of the sections they are made of})
    steps_of(parts)               the steps in the text of any one thing
    grown(name, text)             "thing", "spell" or None: what a run of levels with no classes in it is of
"""
from __future__ import annotations

import re

from pdf_layout import NTH, ORDINALS, _flat, dice_of, shown
from pdf_parts import end_of, is_title, nth, paragraphs, row, text_of

RARE = r"(?:very rare|uncommon|common|rare|legendary|artifact|unique|mythic|epic)"
WHAT = r"(?:wondrous items?|weapons?|armou?rs?|shields?|rings?|rods?|staffs?|staves|wands?|potions?|elixirs?|scrolls?|ammunition|instruments?|tattoos?|adventuring gear|firearms?|implants?)"
LINE = re.compile(rf"^[*_]*(?P<kind>{WHAT}(?:\s*\([^)]*\))?)[*_]*\s*[,:\u2013\u2014-]?\s*[*_]*"
                  rf"(?P<rarity>rarity (?:varies|by [^(.\n]{{3,30}})|varies|(?:unknown|varying) rarity|{RARE}(?:\s*\((?![^)]*attun)[^)]{{1,40}}\))?(?:\s*(?:,\s*or|,|/|or|to|and)\s*{RARE}(?:\s*\((?![^)]*attun)[^)]{{1,40}}\))?)*)"
                  r"[*_]*(?:\s*,?\s*\(?\s*(?P<bond>(?:requires |cursed, requires )?attunement\b[^).\n]*)\)?)?[*_.]*(?=\s|$)\s*", re.I)
BACKWARD = re.compile(rf"^[*_]*(?P<rarity>{RARE})\s+(?P<kind>{WHAT}(?:\s*\([^)]*\))?)[*_]*(?:\s*,?\s*\(?\s*(?P<bond>(?:requires )?attunement\b[^).\n]*)\)?)?[*_.]*(?:\s*$|\s+(?=[A-Z]))", re.I)
# Any thing at all, where the line says no more than this: "Longsword, legendary (requires attunement)", "Mask, rare".
BRIEF = re.compile(rf"^[*_]*(?P<kind>(?!(?:the|an?|its?|very|this|some)\b)[A-Z][\w'\u2019-]+(?: [\w'\u2019-]+){{0,2}}(?:\s*\([^)]*\))?),\s*(?P<rarity>{RARE})[*_]*(?:\s*,?\s*\(?\s*(?P<bond>requires attunement\b[^).\n]*)\)?)?[*_.]*\s*$", re.I)
STATE = r"(?:dormant|awakened|awakening|exalted|stirring|wakened|ascended|unawakened|attuned|slumbering|empowered|perfected|base|final)"
STEP = re.compile(rf"^(?:(?P<state>{STATE}(?:\s+(?:state|form|stage))?)|(?P<rare>{RARE})(?:\s*\((?P<bonus>\+\d)\))?|(?P<plus>\+\d)|(?:tier|stage|rank|step|grade|form)\s+(?P<tier>\d+|[ivx]+)"
                  rf"|(?:at\s+)?(?P<nth>{NTH})[- ]level|(?:at\s+)?level\s+(?P<level>\d{{1,2}}))(?:\s*[(:\u2013\u2014-]\s*(?P<more>.{{0,60}}?)\)?)?$", re.I)
GROWS = re.compile(rf"(?:^|(?<=[.!?)]\s))(?P<all>(?:At|When you reach|Once you reach|Starting at|Upon reaching|By)\s+(?:character\s+)?(?:level\s+(?P<level>\d{{1,2}})|(?P<nth>{NTH})[- ]level)\b[^.]*\.)", re.I)
HEAD = re.compile(r"^(?:(?:character |wielder'?s? |attuned )?levels?|tiers?|stages?|ranks?|rarity|states?|steps?)$", re.I)
OF_THING = re.compile(r"\b(?:attun(?:ed?|ement)|while (?:holding|wearing|wielding|you (?:hold|wear|wield))|the wielder|(?:this|the) (?:magic )?(?:weapon|blade|sword|axe|bow|hammer|dagger|spear|staff|wand|rod|ring|armou?r|shield|cloak|amulet|item|artifact|relic|helm|boots|gloves)(?:'s)?)\b", re.I)
OF_SPELL = re.compile(r"\b(?:th(?:is|e) spell(?:'s)?|this cantrip(?:'s)?|spell attack|spell save|casting time)\b", re.I)


def _level(m):
    raw = m.group("level") or m.group("nth")
    if not raw:
        return None
    return int(re.match(r"\d+", raw).group()) if raw[0].isdigit() else ORDINALS.index(raw.lower()) + 1


def _step(name, text):
    m = STEP.match(name.strip(" .:*"))
    return {"at": shown(name), "level": _level(m), "rarity": m.group("rare").title() if m.group("rare") else None, "text": text} if m else None


def steps_of(parts):
    """[{at, level, rarity, text}] of a thing that grows, from its small titles, its table, or its sentences."""
    named = []
    for kind, p in parts:
        m = re.match(r"\*\*(.{1,70}?)[.:]?\*\*\s*(.*)$", p, re.S) if kind == "p" else None
        step = _step(m.group(1), m.group(2)) if m else None
        if step:
            named.append(step)
        elif named:
            named[-1]["text"] = f"{named[-1]['text']}\n\n{text_of([(kind, p)])}".strip()
    if len(named) > 1:
        return named
    for kind, rows in parts:
        if kind == "table" and len(rows) > 2 and HEAD.match(rows[0][0].strip()):
            out = []
            for r in rows[1:]:
                bare = r[0].strip()
                step = _step(f"level {bare}" if bare.isdigit() else f"{bare} level" if re.fullmatch(NTH, bare, re.I) else bare, "")
                if step:
                    out.append({**step, "at": bare, "text": "; ".join(f"{h}: {c}" if h else c for h, c in zip(rows[0][1:], r[1:]) if c)})
            if len(out) > 1 and len(out) == len(rows) - 1:
                return out
    said = [m for kind, p in parts if kind == "p" for m in GROWS.finditer(p)]
    levels = [_level(m) for m in said]
    if len(said) > 1 and levels == sorted(set(levels)):
        return [{"at": f"level {n}", "level": n, "rarity": None, "text": m.group("all")} for m, n in zip(said, levels)]
    return []


def _by_level(secs):
    """The steps that have names of their own: "Wet Edge (5th level)"."""
    out = []
    for s in secs:
        if s.level and (not out or s.level > out[-1]["level"]):
            name = shown(s.printed or s.title or "")
            out.append({"at": f"level {s.level}", "name": name or None, "level": s.level, "rarity": None, "text": text_of(s.parts)})
        elif out and not s.level:
            out[-1]["text"] += "\n\n" + text_of(paragraphs([type(s)("", 0, s.page), s]))
    return out if len(out) > 1 else []


def grown(name, features, of_class=None):
    """What a run of levels is of, when no class has them: "thing", "spell", or None for a subclass.

    The names of its parts say it: a subclass's features have names of their own, and
    the steps of a thing are called "5th Level" or "Rare", or all of them by the thing's
    own name."""
    text = " ".join(f["text"] for f in features)
    bare = sum(1 for f in features if STEP.match(f["name"].strip(" .:")) or _flat(f["name"]) in ("", _flat(name)))
    # With names of their own they are a thing's only if no class is known and nearly each of them speaks of it.
    named = not of_class and len(features) > 1
    thing, spell = (sum(1 for f in features if of.search(f["text"])) for of in (OF_THING, OF_SPELL))
    if (bare >= 0.6 * len(features) or named and max(thing, spell) >= 0.8 * len(features)) and thing + spell > 1 and thing + spell >= 0.5 * len(features) and not re.search(r"\b(?:subclass|archetype|your class)\b", text, re.I):
        return "spell" if spell > thing else "thing"
    return None


def _base(title):
    """"Ash Hook (Very Rare)", "Ash Hook, +2" -> "Ash Hook"."""
    t = re.sub(rf"\s*(?:[,:\u2013\u2014-]\s*|\(\s*)(?:\+\d|{RARE}|{STATE}(?:\s+(?:state|form))?|(?:tier|rank|stage)\s+\w+|(?:level\s+\d+|{NTH}[- ]level))\s*\)?$", "", title, flags=re.I)
    return t if t != title else re.sub(r"\s+(?:\+\d|I{1,3}|IV|V)$", "", title)


def head_of(s):
    """(what it is and how rare, the text after it) of a title with an item's line under it."""
    if not s.parts or s.parts[0][0] != "p":
        return None
    text = s.parts[0][1]
    m = LINE.match(text) or BACKWARD.match(text) or BRIEF.match(text)
    if not m and (first := re.match(r"[*_]*[^.*_]{5,90}?(?:\)[*_]*|[*_]+)(?=\s+[A-Z])", text)):        # the text may run on after it
        m = BRIEF.match(first.group())
    if not m and (first := re.match(rf"[A-Z][^.,]{{3,40}}, {RARE}(?=\s+(?:You|While|This|The|When|As|If|Any|An?|It)\b)", text)):
        m = BRIEF.match(first.group())
    # "Weapon, common in the south, ..." is a sentence, and so is "Ring, Rare Metals and other finds ...".
    if not m or text[m.end():m.end() + 1].islower() or not m.group("bond") and re.match(r"\s*[A-Z][a-z]+ (?:and|or|of|in)\b", text[m.end():]):
        return None
    return m, text[m.end():].strip()


def read_items(secs, document=""):
    heads = {i: h for i, s in enumerate(secs) if is_title(s) and len(s.title) < 80 and (h := head_of(s))}
    rows, taken = [], set()
    for i, (m, rest) in heads.items():
        if i in taken:
            continue
        stop = end_of(secs, i)
        # Its steps may have titles as large as its name.
        while stop < len(secs) and stop not in heads and is_title(secs[stop]) and STEP.match(secs[stop].title) and abs(secs[stop].rank - secs[i].rank) <= 0.1:
            stop = end_of(secs, stop)
        inner = [k for k in heads if i < k < stop]
        if inner:
            stop = inner[0]
        mine = [k for k in range(i, stop) if not (secs[k].box and secs[k].box != secs[i].box)]
        body = [*([("p", rest)] if rest else []), *secs[i].parts[1:]]
        first = type(secs[i])(secs[i].title, secs[i].rank, secs[i].page)
        first.parts = body
        parts = paragraphs([first, *(secs[k] for k in mine[1:])])
        text = text_of(parts)
        line = _line(m)
        if not text:                              # the line alone is a row of a list
            continue
        name, steps, last = shown(secs[i].title), steps_of(parts) or _by_level([secs[k] for k in mine[1:]]), max(secs[k].ends for k in mine)
        record = {"kind": m.group("kind").strip().capitalize(), "rarity": _rarity(m), "attunement": bool(m.group("bond")),
                  "attunementNote": (m.group("bond") or "").strip() or None, "text": text, "steps": steps, "rollTables": dice_of([(name, parts)])}
        was = rows[-1] if rows else None
        base = _base(name)
        if was and base != name and _flat(_base(was["title"])) == _flat(base) and was["at"] == i:
            _add_step(was, name, base, record, line)
            was.update(last=last, at=stop)
        else:
            rows.append({**row(name, f"{line}\n\n{text}", secs[i].page, record, [], document), "last": last, "at": stop, "line": line})
        taken.update(mine)
    rows += _nameless(secs, taken, document)
    for r in rows:
        del r["at"], r["line"]
        r["record"].pop("joined", None)
        if not r["record"]["steps"]:
            del r["record"]["steps"]
        if not r["record"]["rollTables"]:
            del r["record"]["rollTables"]
        r["chars"] = len(r["text"])
    return rows, taken


def _nameless(secs, taken, document):
    """Things that say nowhere what they are and how rare, but grow by level while somebody holds them."""
    rows = []
    for i, s in enumerate(secs):
        stop = end_of(secs, i)
        if i in taken or not is_title(s) or s.level or not 2 < stop - i < 12:
            continue
        steps = [(f"{nth(k.level)} Level" if k.wide and k.level and not k.title else k.title, k) for k in secs[i + 1:stop]]
        if any(k in taken for k in range(i, stop)) or not all(STEP.match(name.strip(" .:")) for name, _ in steps):
            continue
        if grown(s.title, [{"name": name, "text": k.text} for name, k in steps]) != "thing":
            continue
        parts = paragraphs(secs[i:stop])
        text = text_of(parts)
        rows.append({**row(s.title, text, s.page, {"kind": None, "rarity": None, "attunement": bool(re.search(r"attune", text, re.I)), "attunementNote": None, "text": text,
                                                   "steps": steps_of(parts), "rollTables": dice_of([(shown(s.title), parts)])}, ["rarity", "what kind of thing it is"], document),
                     "last": max(k.ends for k in secs[i:stop]), "at": stop, "line": ""})
        taken.update(range(i, stop))
    return rows


def _line(m):
    bond = f" ({m.group('bond').strip()})" if m.group("bond") else ""
    return f"{m.group('kind').strip().capitalize()}, {m.group('rarity').strip()}{bond}"


def _rarity(m):
    said = m.group("rarity").strip()
    return "Varies" if re.search(r"var(?:ies|ying)|by ", said, re.I) else said.title() if re.fullmatch(RARE, said, re.I) else said


def _add_step(was, name, base, record, line):
    """"Ash Hook (Rare)" after "Ash Hook (Uncommon)": one thing, and this its next step."""
    r = was["record"]
    if not r.get("joined"):
        r["steps"] = [{"at": was["title"], "level": None, "rarity": r["rarity"], "text": r["text"]}]
        r["joined"], r["name"] = True, base
        r["text"] = f"**{was['title']}.** {was['line']}\n\n{r['text']}"
        was["title"] = base
        r["id"] = was["id"] = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")
        was["text"] = r["text"]
    r["steps"].append({"at": name, "level": None, "rarity": record["rarity"], "text": record["text"]})
    r["text"] += f"\n\n**{name}.** {line}\n\n{record['text']}"
    was["text"] = r["text"]
    r["rarity"] = "Varies" if len({s["rarity"] for s in r["steps"]}) > 1 else r["rarity"]
    r["attunement"] = r["attunement"] or record["attunement"]
