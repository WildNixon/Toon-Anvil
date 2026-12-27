"""An adventure out of a PDF: its parts as a tree, its boxes, its stat blocks.

pdf_layout.py gives the lines, how they look and which box they stand in. Here
they become what a DM reads at the table:

    read_book(doc)   {title, levels, lede, sections, monsters, items, maps, adventure, mostly}

Stat blocks are cut out first, because they run over columns and pages and have
titles of their own. What is left is titles with text, tables and boxes under
them, in the order a person reads.
"""
from __future__ import annotations

import re
from collections import Counter
from statistics import median

import pdf_places
import pdf_same
from pdf_blocks import AC_LINE, DOT, HEADS, SCORES, SIZES, TYPE_LINE, TYPES, any_kind, bare, cut, head_of, kind_of, straighten  # noqa: F401  (others take them from here)
from pdf_blocks import OVER_NUMBERS as NUMBERS_TITLE
from pdf_blocks import plain as _plain
from pdf_layout import SPELL_LIST, Section, _slug, markdown, shown

FIELDS = {"armor class": "ac", "ac": "ac", "initiative": "initiative", "hit points": "hp", "hitpoints": "hp", "hp": "hp", "speed": "speed",
          "saving throws": "saves", "saves": "saves", "skills": "skills", "damage vulnerabilities": "vulnerabilities", "vulnerabilities": "vulnerabilities",
          "damage resistances": "resistances", "resistances": "resistances", "damage immunities": "immunities", "immunities": "immunities",
          "condition immunities": "conditions", "resistant": "resistances", "resist": "resistances", "immune": "immunities", "vulnerable": "vulnerabilities", "senses": "senses", "languages": "languages", "gear": "gear",
          "challenge rating": "challenge", "challenge": "challenge", "cr": "challenge", "proficiency bonus": "pb"}
FIELD = re.compile(rf"^({'|'.join(sorted(FIELDS, key=len, reverse=True))})(?![a-z])\s*:?\s*(.*)$", re.I)
KEYS = ("str", "dex", "con", "int", "wis", "cha")
# "Hill Lurk   CR 1/2": the challenge may stand beside the name, and nowhere else.
NAME_CR = re.compile(r"^(?P<name>.*\w\W?)\s+(?:CR|Challenge(?: Rating)?)\s*:?\s*(?P<cr>\d+(?:/\d+)?|[\u00bc\u00bd\u215b])(?:\s*\([\d,]+ XP\))?$", re.I)
XP = {0: 10, .125: 25, .25: 50, .5: 100, 1: 200, 2: 450, 3: 700, 4: 1100, 5: 1800, 6: 2300, 7: 2900, 8: 3900, 9: 5000, 10: 5900}

RARITY = r"(?:very rare|uncommon|common|rare|legendary|artifact|unique|rarity varies|varies)"
ITEM = re.compile(rf"^((?:wondrous item|weapon|armou?r|ring|rod|staff|wand|potion|scroll|ammunition)\b(?:\s*\([^)]*\))?),?\s*({RARITY})\b"
                  r"\s*(?:\((requires attunement[^)]*)\))?$", re.I)

STORY = re.compile(r"^(?:the )?(?:adventure |story )?(?:background|synopsis|overview|summary|hooks?)\b|^adventure\b.*hooks?$|^(?:part|chapter|act|episode|scene)\s+(?:\d|[ivx]+\b|one\b)", re.I)
PART = re.compile(r"^(?:part|chapter|act|episode)\s+(?:\d+|[ivx]+\b|one|two|three|four|five|six|seven|eight|nine|ten)\b", re.I)
TOP = re.compile(r"^(?:rewards|appendix|appendices|conclusion|epilogue|aftermath|concluding the adventure|map \d+|handouts?|index)\b", re.I)
A_PLACE = re.compile(r"^(?:[A-Z]{0,2}\d{1,3}[a-z]?[.:]\s|(?:area|room|location|encounter)\s+[A-Z]?\d)", re.I)
# Whom an adventure speaks of. The books of one house say "the characters", those of others "the PCs" or "the players".
HEROES = re.compile(r"\bthe (?:player[- ]characters|characters|players|adventurers|party|heroes)\b|\b(?:the )?PCs\b", re.I)
# "An adventure for four characters of 3rd to 5th level": it says so itself.
MADE_FOR = re.compile(r"\b(?:adventure|module|scenario|one-?shot|quest)\b[^.]{0,60}\bfor\b[^.]{0,60}\b(?:characters?|part(?:y|ies)|players|adventurers|PCs|heroes)\b[^.]{0,60}\blevels?\b"
                      r"|\b(?:adventure|module|scenario|one-?shot|quest)\b[^.]{0,60}\bfor\b[^.]{0,60}\blevels?\b[^.]{0,30}\b(?:characters?|part(?:y|ies)|players|adventurers|PCs|heroes)\b", re.I)
LEVELS = (re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s*(?:-|\u2013|\u2014|to|through)\s*(\d{1,2})(?:st|nd|rd|th)?[- ]level\b", re.I),
          re.compile(r"\blevels?\s+(\d{1,2})(?:st|nd|rd|th)?\s*(?:-|\u2013|\u2014|to|through)\s*(\d{1,2})\b", re.I),
          re.compile(r"\bcharacters? of (\d{1,2})(?:st|nd|rd|th) level\b()|\bfor (?:a |an )?(\d{1,2})(?:st|nd|rd|th)[- ]level (?:characters|party|adventur)", re.I))


# --------------------------------------------------------------------------
# lines -> paragraphs
# --------------------------------------------------------------------------


def _parts(doc, lines, own=False):
    """Paragraphs and tables. `own`: a box, with edges and steps of its own."""
    if not lines:
        return []
    was = doc.step
    kept = [(ln.left, ln.right) for ln in lines]
    if own:
        edges = {}
        for ln in lines:
            lo, hi = edges.get((ln.page, ln.col), (ln.x0, ln.x1))
            edges[ln.page, ln.col] = min(lo, ln.x0), max(hi, ln.x1)
        for ln in lines:
            ln.left, ln.right = edges[ln.page, ln.col]
        gaps = [ln.gap for ln in lines if 0 < ln.gap < 2.2 * ln.size]
        doc.step = median(gaps) if gaps else was
    sec, ranks, i = Section(), [0.0] * len(lines), 0
    out = [sec]
    while i < len(lines):
        rows, after = doc._table(lines, i)
        if rows:
            sec.parts.append(("table", rows))
            i = after
        else:
            i = doc._paragraph(lines, ranks, i, out, names=False)
    doc.step = was
    for ln, (left, right) in zip(lines, kept):
        ln.left, ln.right = left, right
    return sec.parts


# --------------------------------------------------------------------------
# stat blocks
# --------------------------------------------------------------------------


def _number(text):
    m = re.search(r"-?\d[\d,]*", text or "")
    return int(m.group().replace(",", "")) if m else None


# "AC 17   Initiative +7 (17)", "AC 13, HP 45 (6d8 + 18), Speed 30 ft.": several of them in one line.
AND_MORE = re.compile(r"\s*[|;,\u00b7\u2022]?\s+(?=(?:Initiative\s*[+-]?\d|(?:HP|Hit ?Points|Speed|CR|Challenge(?: Rating)?|AC|Armor Class)\s*:?\s*\d))")
# "Damage Resistances poison Senses darkvision 60 ft.": a label in the middle of a line begins a value of its own.
IN_LINE = re.compile(r"(?<=[^,;]) (?=(?:Saving Throws|Skills|Damage (?:Resistances|Immunities|Vulnerabilities)|Condition Immunities|Senses|Languages|Challenge(?: Rating)?|Proficiency Bonus) [\dA-Za-z+\u2014-])")
OVER_SCORES = re.compile(r"^(?:\s*(?:mod|save|score|modifier|saving throw)s?\b)+$", re.I)


def _said_in(ln):
    """The labelled values of one line of a stat block, each by itself."""
    t = bare(ln.text)
    if FIELD.match(t) or IN_LINE.search(t):
        t = IN_LINE.sub("\n", t)
    if "\n" in t:
        return [x for part in t.split("\n") for x in (AND_MORE.split(part) if AC_LINE.match(part) else [part])]
    return AND_MORE.split(t) if AC_LINE.match(t) or re.match(r"(?:Initiative|HP|Hit Points|Speed)\b", t) else [t]


def _bold_lead(ln):
    """The bold words that a line begins with, when others follow them."""
    lead = ""
    for text, b, _ in ln.runs:
        if not b and text.strip():
            return _plain(lead)
        lead += text
    return ""


def _set_apart(ln):
    """(name, rest) where only the bold face ends the name: "Keen Nose The lurk has advantage ..."."""
    lead, t = _bold_lead(ln), _plain(ln.text)
    m = re.match(r"^[A-Z][\w'-]*(?: (?:[A-Z(+][\w'/)+-]*|of|the|and|in|to|with|a|from|or|\d[\w/-]*\)?)){0,6}$", lead)
    rest = t[len(lead):].strip() if m and t.startswith(lead) else ""
    return (lead, rest) if len(lead) > 2 and re.match(r"[A-Z(]", rest) and not FIELD.match(lead) else None


def _name_of(ln, bold):
    """(name, rest) when a trait or an action begins on this line."""
    if bold:
        lead = ""
        for text, b, _ in ln.runs:
            if not b and text.strip():
                break
            lead += text
        lead, t = DOT.sub("", _plain(lead)), DOT.sub("", _plain(ln.text))
        # The full stop after a name is not always bold with it.
        # The first word of the text may be bold with it: "Stone Memory (3/Day). If".
        more = re.match(r"^(.{2,80}?[\w)])\.\s+\w{1,12}$", lead)
        if more and t.startswith(more.group(1)):
            return more.group(1), t[len(more.group(1)) + 1:].strip()
        m = re.match(r"^(.{2,80}?)[.:]?$", lead)
        if not m or not t.startswith(lead) or not re.match(r"[.:]", t[len(m.group(1)):]):
            return None
        return m.group(1), t[len(m.group(1)) + 1:].strip()
    m = re.match(r"^((?:[A-Z][\w'-]*|of|the|and|in|to|with|a|from)(?: (?:[A-Z][\w'-]*|of|the|and|in|to|with|a|from)){0,5}(?: \([^)]*\))?)\.\s+(.*)$", _plain(ln.text))
    return (m.group(1), m.group(2)) if m else None


def _monster(doc, block, document):
    lines, at = doc.lines[block.start:block.end], block.under - block.start
    beside = NAME_CR.match(_plain(" ".join(ln.text for ln in lines[:at])))
    name = shown(beside.group("name") if beside else _plain(" ".join(ln.text for ln in lines[:at])))
    kind_line = " ".join(_plain(ln.text) for ln in lines[at:block.body - block.start])
    is_ = block.kind or {"size": None, "kind": None, "tags": None, "alignment": None}
    size, kind, tags, alignment = is_["size"], is_["kind"], is_["tags"], is_["alignment"]
    if kind and kind.lower().startswith("swarm"):
        kind = re.sub(r"(?<!s)(?<!undead)$", "s", kind)
    at = block.body - block.start - 1
    said, now, i = {}, None, at + 1
    numbers, traits, aside = "", False, []
    rows = [(i, t) for i in range(at + 1, len(lines)) for t in _said_in(lines[i])]
    for n, (i, t) in enumerate([*rows, (len(lines), "actions")]):
        if head_of(t) == "traits" and n + 1 < len(rows) and FIELD.match(rows[n + 1][1]):         # some set the saves and the immunities under this head too
            traits = True
            continue
        # Other labels than the game's own ("Summary", "Trade") are no more of the languages: they are what the page says of the one it has no kind for.
        own = (traits or not kind and now in ("languages", "senses", "skills", "aside")) and not FIELD.match(t) and i < len(lines) and _set_apart(lines[i])
        if own and any(re.match(r"STR\b", x) for _, x in rows[n + 1:n + 9]):                      # the scores are still to come
            now = "aside"
        elif head_of(t) or own:
            break
        if now == "aside" and not FIELD.match(t) and not re.match(r"STR\b", t, re.I):
            aside.append(lines[i])
            continue
        if NUMBERS_TITLE.fullmatch(t):
            continue
        m = FIELD.match(t) if t[:1].isupper() or re.match(r"hp \d", t) else None
        if beside and now != "senses" and re.match(r"(?:Perception|Stealth)\s+\d+\b", t):           # what others must beat to see it, or to hide from it
            now = "passive"
            said[now] = f"{said[now]} {t}" if now in said else t
            continue
        if OVER_SCORES.match(t):
            continue
        if m:
            now = FIELDS[m.group(1).lower()]
            if now in ("ac", "hp", "challenge") and now in said:
                break
            said[now] = m.group(2)
        elif re.match(r"^STR\b", t, re.I):
            now, numbers = "abilities", t
        elif numbers and re.match(r"^INT\s+WIS\s+CHA\b", t):                                      # the other half of the scores, across a gap
            now, numbers = "abilities", f"{numbers} {t}"
        elif now == "abilities" and (beside or "challenge" in said) and len(re.findall(r"(?<!\d)[+\u2013\u2014-]\s?\d+", numbers)) >= 6:
            break                                      # no line with the challenge stands between the scores and the traits
        elif now == "abilities":
            numbers += " " + t
        elif now in ("challenge", "pb") and "challenge" in said:
            break
        elif now:
            said[now] += " " + t
    body = aside + lines[i:]
    if beside and "challenge" not in said:
        said["challenge"] = beside.group("cr")

    abilities, numbers = {}, re.sub(r"[\u2013\u2014]", "-", numbers)
    pairs = re.findall(r"(\d{1,2})\s*\(\s*([+-]?\s*\d+)\s*\)?", numbers)
    if len(pairs) < 6 and re.search(r"\bCHA\b", numbers):       # "12 (+1) 0 0 0": a thing with no mind
        loose = re.findall(r"(?<![\d+-])(\d{1,2})(?:\s*\(\s*([+-]?\s*\d+)\s*\)|(?=\s|$))", re.split(r"\bCHA\b", numbers)[-1])
        if len(loose) == 6 and len(pairs) > 1:
            pairs = [(a, b or str((int(a) - 10) // 2)) for a, b in loose]
    rows = dict((k.lower(), v) for k, *v in re.findall(r"\b(STR|DEX|CON|INT|WIS|CHA)\s*(\d{1,2})\s*([+-]\s?\d+)\s*([+-]\s?\d+)", numbers, re.I))
    for n, k in enumerate(KEYS):
        if k in rows:
            score, mod, save = (int(x.replace(" ", "")) for x in rows[k])
        elif len(pairs) == 6:
            score, mod = int(pairs[n][0]), int(pairs[n][1].replace(" ", ""))
            save = mod
        else:
            continue
        abilities[k] = {"score": score, "mod": mod, "save": save}
    for k, v in re.findall(r"\b(str|dex|con|int|wis|cha)\w*\s*([+-]\s?\d+)", said.get("saves", ""), re.I):
        if k.lower() in abilities:
            abilities[k.lower()]["save"] = int(v.replace(" ", ""))

    lists = {k: [] for k in HEADS.values()}
    lead, to = "", "traits"
    bold = any(_name_of(ln, True) for ln in body)
    apart = not bold and any(_set_apart(ln) for ln in body)
    for ln in body:
        t = _plain(ln.text)
        head = head_of(t)
        if head:
            to = head
            continue
        begins = None if SPELL_LIST.match(t) or re.match(r"^\d/day\b", t, re.I) else _set_apart(ln) if apart else _name_of(ln, bold)
        if begins:
            lists[to].append({"name": begins[0], "text": begins[1]})
        elif lists[to]:
            e = lists[to][-1]
            e["text"] = f"{e['text']}\n{t}" if SPELL_LIST.match(t) or ("\n" in e["text"] and re.match(r"^[A-Z]", t) and e["text"].endswith(".")) \
                else doc._join(e["text"], t)
        elif to == "legendaryActions":
            lead = doc._join(lead, t)
        else:
            lists[to].append({"name": "", "text": t})

    # The word "Actions" may be lost to the edge of the page. An attack is an action all the same.
    if not lists["actions"]:
        first = next((n for n, e in enumerate(lists["traits"]) if re.match(r"multiattack\b", e["name"], re.I) or re.match(r"\(?(?:melee|ranged|melee or ranged)\b.{0,20}\battack\b", e["text"], re.I)), None)
        if first is not None:
            lists["actions"], lists["traits"] = lists["traits"][first:], lists["traits"][:first]

    cr_text = re.match(r"\s*([\d/]+|\u00bd|\u00bc|\u215b)?", said.get("challenge", "")).group(1) or None
    cr_text = {"\u00bd": "1/2", "\u00bc": "1/4", "\u215b": "1/8"}.get(cr_text, cr_text)
    cr = None
    if cr_text:
        top, _, under = cr_text.partition("/")
        cr = int(top) / int(under) if under and int(under) else int(top or 0)
        cr = int(cr) if cr == int(cr) else cr
    xp = re.search(r"([\d,]+)\s*XP|XP\s*([\d,]+)", said.get("challenge", "") or kind_line)
    pb = _number(said.get("pb")) or _number((re.search(r"PB\s*\+?(\d+)", said.get("challenge", "")) or [""])[0])
    note = re.search(r"\((.*)\)", said.get("ac", ""))
    dice = re.search(r"\(([^)]*d[^)]*)\)", said.get("hp", ""))
    immune = "; ".join(x for x in (said.get("immunities"), said.get("conditions")) if x)

    def tell(key):
        v = said.get(key, "").strip()
        return v if v and not re.fullmatch(r"[-\u2013\u2014]+", v) else None

    record = {
        "id": _slug(name), "name": name, "size": size and size.capitalize(), "type": kind and kind.lower(), "tags": tags,
        "alignment": alignment and " ".join(w.capitalize() if w != "or" else w for w in alignment.split()),
        "ac": _number(said.get("ac")), "acNote": note.group(1) if note else None,
        "initiative": _number(said.get("initiative")) if said.get("initiative") else abilities.get("dex", {}).get("mod"),
        "hp": _number(said.get("hp")), "hitDice": dice.group(1) if dice else None, "speed": tell("speed"), "abilities": abilities,
        "skills": tell("skills"), "senses": tell("senses"), "languages": tell("languages") or "None",
        "resistances": tell("resistances"), "immunities": immune or None, "vulnerabilities": tell("vulnerabilities"), "gear": tell("gear"),
        "cr": cr, "crText": cr_text, "xp": int(next(x for x in xp.groups() if x).replace(",", "")) if xp else XP.get(cr),
        "pb": pb or (max(2, 2 + (int(cr) - 1) // 4) if cr is not None else None),
        **lists, "legendaryLead": lead or None,
        "source": {"document": document, "page": lines[0].page}, "custom": True,
    }
    # Written out the way a stat block is, for whoever reads the text.
    text = [name, *([kind_line] if kind_line else []), f"Armor Class {said.get('ac', '')}",
            *([f"Initiative {said['initiative']}"] if said.get("initiative") else []), f"Hit Points {said.get('hp', '')}", f"Speed {said.get('speed', '')}"]
    if said.get("passive"):
        text.append(said["passive"])
    bare = re.findall(r"(?<![\d+-])[+-]\s?\d+", numbers) if not abilities else []
    if len(bare) == 6:                             # some books print no scores, only what is added to a roll
        text.append("Ability modifiers: " + ", ".join(f"{k.upper()} {n.replace(' ', '')}" for k, n in zip(KEYS, bare)))
    if len(abilities) == 6:
        text += ["STR DEX CON INT WIS CHA", " ".join(f"{abilities[k]['score']} ({abilities[k]['mod']:+d})" for k in KEYS)]
    better = ", ".join(f"{k.capitalize()} {a['save']:+d}" for k, a in abilities.items() if a["save"] != a["mod"])
    if better and not said.get("saves"):           # the newer form prints each save beside its score
        text.append(f"Saving Throws {better}")
    for label, key in (("Saving Throws", "saves"), ("Skills", "skills"), ("Damage Vulnerabilities", "vulnerabilities"), ("Damage Resistances", "resistances"),
                       ("Damage Immunities", "immunities"), ("Condition Immunities", "conditions"), ("Senses", "senses"), ("Languages", "languages"),
                       ("Gear", "gear"), ("Challenge", "challenge")):
        if said.get(key):
            text.append(f"{label} {said[key]}")
    for title, key in (("", "traits"), ("Actions", "actions"), ("Bonus Actions", "bonusActions"), ("Reactions", "reactions"), ("Legendary Actions", "legendaryActions")):
        if lists[key] or (key == "legendaryActions" and lead):
            text += ([title] if title else []) + ([lead] if key == "legendaryActions" and lead else [])
            text += [f"{e['name']}. {e['text']}" if e["name"] else e["text"] for e in lists[key]]
    return {"id": record["id"], "title": name, "text": "\n".join(text), "page": lines[0].page, "record": record, "missing": lacking(record) + ([] if kind else ["what kind of creature it is"])}


def lacking(record):
    """What a stat block did not give, in plain words."""
    return [word for word, there in (
        ("armour class", record["ac"] is not None), ("hit points", record["hp"] is not None), ("speed", record["speed"]), ("ability scores", len(record["abilities"]) == 6),
        ("challenge", record["cr"] is not None), ("actions", record["actions"])) if not there]


# --------------------------------------------------------------------------
# sections
# --------------------------------------------------------------------------


def _title_at(doc, lines, i):
    """(title, line after it). Lines alike under one another are one title."""
    title, first = lines[i].text, lines[i]
    j = i + 1
    while j < len(lines) and not isinstance(lines[j], tuple) and doc._style(lines[j]) == doc._style(first) and lines[j].page == first.page and lines[j].col == first.col \
            and 0 < lines[j].gap <= 1.45 * first.size and len(lines[j].cells) == 1 and len(title) < 90 \
            and not re.match(r"^\d+[.)]\s", lines[j].text) and not PART.match(lines[j].text):
        title = doc._join(title, lines[j].text)
        j += 1
    return shown(title), j


def _box(doc, lines):
    how = lines[0].box[2]
    title, i = "", 0
    if len(lines) > 1 and (lines[0].bold or lines[0].size > lines[-1].size + 0.9) and not re.search(r"[.!?\"]$", lines[0].text):
        title, i = _title_at(doc, lines, 0)
    parts = _parts(doc, lines[i:], own=True)
    text = "\n\n".join(p if k == "p" else markdown(p) for k, p in parts)
    spoken = how != "fill" or (not title and re.search(r"\byou(?:r|rs)?\b|^\"", text, re.I))
    return {"kind": "read" if spoken and not title else "sidebar", "title": title, "text": text, "how": how}


def _sections(doc, lines, monsters, skip):
    """Every title with its parts, not yet a tree. `lines` holds a (id, name) where a stat block was."""
    out = [{"title": "", "size": 0.0, "page": 1, "parts": []}]
    flow, i = [], 0

    def pour():
        parts = [{"kind": "text", "text": p} if k == "p" else {"kind": "table", "title": "", "rows": p, "text": markdown(p)}
                 for k, p in _parts(doc, flow)]
        flow.clear()
        mine = out[-1]["parts"]
        for p in parts:
            back = mine[-2] if len(mine) > 1 and mine[-1]["kind"] in ("read", "sidebar") else None
            if p["kind"] == "text" and back and back["kind"] == "text" and re.search(r"[\w,;-]$", back["text"]) and re.match(r"[a-z(]", p["text"]):
                back["text"] = doc._join(back["text"], p["text"])       # a box stood in the middle of a sentence
            elif p["kind"] == "text" and mine and mine[-1]["kind"] == "text":
                mine[-1]["text"] += "\n\n" + p["text"]
            else:
                mine.append(p)

    while i < len(lines):
        ln = lines[i]
        if isinstance(ln, tuple):
            pour()
            out[-1]["parts"].append({"kind": "monster", "id": ln[0], "name": ln[1]})
            i += 1
            continue
        if ln.box:
            out[-1]["lastPage"] = ln.page
            j = i
            while j < len(lines) and not isinstance(lines[j], tuple) and lines[j].box == ln.box:
                j += 1
            pour()
            box, mine = _box(doc, lines[i:j]), out[-1]["parts"]
            last = mine[-1] if mine else None
            if last and last.get("how") == box["how"] and not box["title"] and last["at"] != (ln.page, ln.col):
                last["text"] = _on(doc, last["text"], box["text"])       # it goes on in the next column
            else:
                mine.append({**box, "at": (ln.page, ln.col)})
            i = j
            continue
        if doc._rank(ln) and not ITEM.match(ln.text):
            title, after = _title_at(doc, lines, i)
            rest = lines[after:after + 80]
            rest = rest[:next((k for k, x in enumerate(rest) if isinstance(x, tuple)), len(rest))]
            rows, n = doc._table(rest, 0) if rest and ln.bold and ln.size <= doc.body + 2.5 else (None, 0)
            if rows:                       # the name of a table, not of a section
                pour()
                out[-1]["parts"].append({"kind": "table", "title": title, "rows": rows, "text": markdown(rows)})
                i = after + n
                continue
            pour()
            if title != skip:
                out.append({"title": title, "size": ln.size, "page": ln.page, "lastPage": ln.page, "parts": []})
            i = after
            continue
        out[-1]["lastPage"] = ln.page
        flow.append(ln)
        i += 1
    pour()
    return [s for s in out if s["title"] or s["parts"]]


def _on(doc, a, b):
    if re.search(r"[.!?:\")*]$", a) or not re.match(r"[a-z(]", b):
        return f"{a}\n\n{b}"
    return doc._join(a, b)


def _tree(secs, story):
    """Give every section its parent: the nearest one before it with a larger title."""
    sizes = sorted({s["size"] for s in secs if s["title"]}, reverse=True)
    if len(sizes) > 1:
        top, second = sizes[:2]
        first = next(i for i, s in enumerate(secs) if s["size"] == top)
        later = sum(1 for s in secs[first:] if s["size"] == second)
        # "Background" in 20 points before "Part 1" in 24, and "Rewards" in 20
        # after it, are beside the parts and not in them.
        if any(s["size"] == second for s in secs[:first]) and later <= sum(1 for s in secs if s["size"] == top):
            for s in secs:
                s["size"] = top if s["size"] == second else s["size"]
        for s in secs:
            if TOP.match(s["title"]):
                s["size"] = max(s["size"], top)
    stack, seen, out = [], Counter(), []
    for i, s in enumerate(secs):
        while stack and stack[-1]["size"] <= s["size"]:
            stack.pop()
        if stack and re.match(r"^general features$", s["title"], re.I) and len(stack) == 1 and not PART.match(stack[0]["title"]) \
                and not re.match(r"^\d", stack[0]["title"]):
            stack.clear()                 # of the whole place, not of the hook it happens to follow
            s["size"] = max(x["size"] for x in secs)
        parent = stack[-1]["id"] if stack else None
        sid = f"{parent}/{_slug(s['title'])}" if parent else _slug(s["title"] or "beginning")
        seen[sid] += 1
        s["id"] = sid if seen[sid] == 1 else f"{sid}-{seen[sid]}"
        out.append({"id": s["id"], "parent": parent, "depth": len(stack), "order": i, "title": s["title"], "front": i < story,
                    "page": s["page"], "lastPage": max(s["page"], s.get("lastPage", 0)), "parts": s["parts"]})
        stack.append(s)
    return out


def _flat_text(parts, monsters, items):
    out = []
    for p in parts:
        kind = p["kind"]
        if kind == "read":
            out.append("\n".join("> " + x if x else ">" for x in p["text"].split("\n")))
        elif kind in ("sidebar", "table"):
            out.append(f"**{p['title']}**\n\n{p['text']}" if p["title"] else p["text"])
        elif kind == "text":
            out.append(p["text"])
        elif kind == "map":
            out.append(f"(Map on page {p['page']})")
        elif kind == "monster":
            out.append(f"**{p['name']}** (stat block)")
        elif kind == "item":
            out.append(next(x["text"] for x in items if x["id"] == p["id"]))
    return "\n\n".join(out)


def _items(secs, document):
    """A section that begins "Wondrous item, rare" is one."""
    out = []
    for s in secs:
        if not s["title"] or not s["parts"] or s["parts"][0]["kind"] != "text":
            continue
        line, _, rest = s["parts"][0]["text"].partition("\n\n")
        m = ITEM.match(line)
        if not m or not rest:
            continue
        record = {"id": _slug(s["title"]), "name": s["title"], "kind": m.group(1).capitalize(), "rarity": m.group(2).title(),
                  "attunement": bool(m.group(3)), "attunementNote": m.group(3), "text": rest,
                  "source": {"document": document, "page": s["page"]}, "custom": True}
        out.append({"id": record["id"], "title": s["title"], "text": f"{line}\n\n{rest}", "page": s["page"], "record": record})
        s["parts"][0] = {"kind": "item", "id": record["id"], "name": s["title"]}
    return out


def _levels(text):
    for pattern in LEVELS:
        for m in pattern.finditer(text):
            low, high = (int(x) if x else None for x in (m.group(1) or (m.lastindex and m.group(m.lastindex)), m.group(2)))
            high = high or low
            if low and 1 <= low <= high <= 20:
                return [low, high]
    return None


def _a_catalogue(titles, boxes, text, things):
    """A book of creatures and items, with a story to each, has parts and hooks and boxes like an adventure. But an adventure goes from place to place:
    its places have numbers, or boxes to read aloud, or its text speaks of what the characters do. A catalogue has more things than all of these."""
    places = sum(1 for t in titles if A_PLACE.match(t))
    to_them = len(HEROES.findall(text))
    return things > 5 and things > 2 * (places + boxes) and to_them < 0.005 * len(text.split())


# A cover, a list of contents or a chapter's own title is no name of a book, and neither is what a layout program calls its file: "A4", "Layout 1".
NO_NAME = re.compile(r"^(?:(?:on |about )?the cover|(?:front |back )?cover(?: page| art| image)?|title page|chapter|part|beginning|page \d+|map)$", re.I)
OF_A_PROGRAM = re.compile(r"\b(?:a[3-6]|(?:us )?letter|legal|tabloid|half letter|layout|page|pages|spreads?|print|screen|web|final|draft|version|copy|template|portrait|landscape|bleed|untitled|document|"
                          r"adobe|indesign|illustrator|photoshop|affinity|publisher|scribus|canva|powerpoint|word|google docs|homebrewery|gm ?binder|indd|pdf|x|in|inch(?:es)?|mm|cm)\b", re.I)
# The whole of it: "Legal Notices" is a chapter, and "Legal Tender" may be a book.
A_CHAPTER = re.compile(r"^(?:(?:table of )?contents|index|(?:backer |special )?(?:credits?|thanks)(?:(?: and| &|,) .*)?|(?:the )?(?:open game |ogl )?licen[sc]es?(?: (?:version|v)?\.? ?[\d.]+\w?| information| text| agreement)?|"
                       r"legal(?: (?:notices?|information|info|text|stuff|disclaimers?|matters))?|(?:about|the) (?:the |this )?(?:authors?|artists?|publishers?|book|adventure|module)|"
                       r"introduction(?: to (?:the|this) (?:book|game|adventure|module|setting))?|foreword|preface|inspirations?|acknowledge?ments?|(?:design|designer'?s) notes|(?:creator |author )?bios?|bibliography)$", re.I)


def _names_a_book(title, of_a_file=False):
    """`of_a_file`: what the PDF says of itself, where a layout program may have spoken."""
    t = re.sub(r"\s+", " ", title or "").strip(" .:-_")
    return len(re.findall(r"[^\W\d_]", OF_A_PROGRAM.sub("", t) if of_a_file else t)) > 2 and not (NO_NAME.match(t) or A_CHAPTER.match(t))


def name_of(title, meta, secs, name):
    """What the book is called: the large title of its first page, what the PDF says, a title of its next pages that is as large as any, or the name of its file."""
    most = max((s["size"] for s in secs if s["title"]), default=0)
    largest = next((s["title"] for s in secs if s["title"] and s["page"] <= 5 and s["size"] >= most - 0.1 and len(s["title"].split()) > 1 and _names_a_book(s["title"]) and not any(x.match(s["title"]) for x in (PART, STORY, TOP))), "")
    # "123456789-The-Reed-Lands": the number is of the place it was fetched from.
    clean = re.sub(r"^(?:\d{5,}[\s_-]+)+", "", name)
    clean = shown(re.sub(r"[_\s]+" if " " in clean else r"[_-]+", " ", clean).strip())
    return next((t for t in (title, meta, largest) if _names_a_book(t, t is meta)), clean[:1].upper() + clean[1:])


def _tells(doc, first, big):
    """Does the book begin on its first page, with a title and a notice over it? Then two chapters have text there, or one has much of it. A cover has a line under its title, a blurb and the credits."""
    words, now = [], None
    for ln in first:
        if doc._rank(ln):
            now = None if ln.size >= big.size - 0.1 or A_CHAPTER.match(ln.text.strip(" :")) else 0
            if now is not None:
                words.append(0)
        elif now is not None and not re.search(r"\u00a9|\ball rights reserved\b", ln.text, re.I):
            words[-1] += len(ln.text.split())
    return sum(n >= 25 for n in words) > 1 or any(n >= 150 for n in words)


def read_book(doc, document: str) -> dict:
    straighten(doc)
    lines = doc.lines
    monsters, seen, flow, at = [], Counter(), [], 0
    for block in cut(doc):
        m = _monster(doc, block, document)
        # A creature that is printed where it is met and again at the back is one creature.
        twin = next((x for x in monsters if x["title"] == m["title"] and pdf_same.told_alike(x["text"], m["text"])), None)
        if twin:
            twin["also"] = [*twin.get("also", []), m["page"]]
            flow += [*lines[at:block.start], (twin["id"], twin["title"])]
            at = block.end
            continue
        seen[m["id"]] += 1
        if seen[m["id"]] > 1:
            m["id"] = m["record"]["id"] = f"{m['id']}-{seen[m['id']]}"
        monsters.append(m)
        flow += [*lines[at:block.start], (m["id"], m["title"])]
        at = block.end
    flow += lines[at:]
    printed = [ln for ln in flow if not isinstance(ln, tuple)]

    # The book's own title is the largest thing on its first page.
    first = [ln for ln in printed if ln.page == 1]
    big = max((ln for ln in first if doc._rank(ln)), key=lambda ln: ln.size, default=None)
    title = ""
    if big and big.size >= max(ln.size for ln in printed) - 0.1:
        title = _title_at(doc, first, first.index(big))[0]
    lede = ""
    # A cover holds a line or two about the book, and credits.
    if title and any(re.match(r"^credits?$", ln.text, re.I) or "\u00a9" in ln.text for ln in first) and not any(
            STORY.match(ln.text) for ln in first if doc._rank(ln)) and not _tells(doc, first, big):
        after = first[first.index(big):]
        stop = next((k for k, ln in enumerate(after) if ln.size != big.size and doc._rank(ln)), len(after))
        lede = "\n\n".join(p for k, p in _parts(doc, [ln for ln in after[:stop] if ln.size != big.size]) if k == "p")
        flow = [x for x in flow if isinstance(x, tuple) or x.page > 1]

    secs = _sections(doc, flow, monsters, title)
    if secs and not secs[0]["title"]:
        secs[0]["title"] = title or shown(doc.name.replace("_", " "))
    items = _items(secs, document)

    # Pages with a drawing and next to no words.
    maps = []
    for p in doc.pages:
        words = [ln for ln in lines if ln.page == p["number"]]
        here = [s for s in secs if s["page"] == p["number"]]
        if p["number"] == 1 or sum(len(ln.text) for ln in words) > 200 or not (p["picture"] or p.get("drawn")
                                                                              or any(re.search(r"\bmap\b", s["title"], re.I) for s in here)):
            continue
        maps.append({"title": here[0]["title"] if here else "", "page": p["number"]})
        if here:
            here[0]["parts"].append({"kind": "map", "title": here[0]["title"], "page": p["number"]})

    story = next((i for i, s in enumerate(secs) if STORY.match(s["title"])), 0)
    tree = _tree(secs, story)
    for s in tree:
        for p in s["parts"]:
            p.pop("how", None)
            p.pop("at", None)
            if p["kind"] == "read":
                p.pop("title", None)
        s["text"] = _flat_text(s["parts"], monsters, items)

    kinds = Counter(p["kind"] for s in tree for p in s["parts"])
    opening = " ".join([doc.meta, lede, *(ln.text for ln in printed if ln.page <= 3)])
    everything = " ".join(ln.text for ln in printed)
    titles = [s["title"] for s in tree]
    said = {}
    for ln in printed:
        said[ln.page] = f"{said.get(ln.page, '')}\n{ln.text}"
    tree = pdf_places.numbered(tree, said)
    for s in tree:
        s["text"] = _flat_text(s["parts"], monsters, items)
    signs = (3 * any(re.search(r"\badventure (?:background|hooks?|overview|synopsis|summary)\b", t, re.I) for t in titles)
             + 2 * (sum(1 for t in titles if PART.match(t)) > 1 and len(HEROES.findall(everything)) > 4)
             + 2 * bool(re.search(r"\badventure\b[^.]{0,60}\b(?:characters?|party)\b", opening, re.I)) + (kinds["read"] > 1) + (len(monsters) > 0))
    made_for = bool(MADE_FOR.search(opening))
    like = signs >= 3 and len(tree) > 2
    catalogue = like and not made_for and _a_catalogue(titles, kinds["read"], everything, len(monsters) + len(items))
    places = pdf_places.places(tree, catalogue)
    # "Part 1" and "Adventure Hooks" stand in books of rules too. What such a book says is rules all the same.
    adventure = like and not catalogue and (made_for or not places["rules"]) or places["mostly"] and places["story"] and (made_for or kinds["read"] > 1)
    # An adventure is a tree from its first page to its last. Of any other book the chapters are kept that tell of places.
    held = tree if adventure else places["sections"]
    return {"title": name_of(title, doc.meta, secs, doc.name), "levels": _levels(opening), "lede": lede, "sections": held,
            "monsters": monsters, "items": items, "maps": maps, "readAloud": sum(p["kind"] == "read" for s in held for p in s["parts"]),
            "sidebars": sum(p["kind"] == "sidebar" for s in held for p in s["parts"]),
            "adventure": adventure, "mostly": adventure or places["mostly"], "catalogue": catalogue}
