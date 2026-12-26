"""An adventure out of a PDF: its parts as a tree, its boxes, its stat blocks.

pdf_layout.py gives the lines, how they look and which box they stand in. Here
they become what a DM reads at the table:

    read_book(doc)   {title, levels, lede, sections, monsters, items, maps, adventure}

Stat blocks are cut out first, because they run over columns and pages and have
titles of their own. What is left is titles with text, tables and boxes under
them, in the order a person reads.
"""
from __future__ import annotations

import re
from collections import Counter
from statistics import median

from pdf_layout import ANY_CLASS, SPELL_LIST, Section, _slug, markdown, shown

SIZES = r"tiny|small|medium|large|huge|gargantuan"
TYPES = r"aberration|beast|celestial|construct|dragon|elemental|fey|fiend|giant|humanoid|monstrosity|ooze|plant|undead"
TYPE_LINE = re.compile(rf"^({SIZES})(?:(?:\s+or\s+|/)(?:{SIZES}|smaller|larger))?\s+((?:swarm of (?:{SIZES})\s+)?(?:{TYPES}))(?:e?s)?\b\s*(\(([^)]*)\))?\s*(?:,\s*(.+))?$", re.I)
AC_LINE = re.compile(r"^(?:Armor Class|AC)\b\s*:?\s*\d", re.I)
FIELDS = {"armor class": "ac", "ac": "ac", "initiative": "initiative", "hit points": "hp", "hp": "hp", "speed": "speed",
          "saving throws": "saves", "skills": "skills", "damage vulnerabilities": "vulnerabilities", "vulnerabilities": "vulnerabilities",
          "damage resistances": "resistances", "resistances": "resistances", "damage immunities": "immunities", "immunities": "immunities",
          "condition immunities": "conditions", "resistant": "resistances", "immune": "immunities", "vulnerable": "vulnerabilities", "senses": "senses", "languages": "languages", "gear": "gear",
          "challenge rating": "challenge", "challenge": "challenge", "cr": "challenge", "proficiency bonus": "pb"}
FIELD = re.compile(rf"^({'|'.join(sorted(FIELDS, key=len, reverse=True))})\b\s*:?\s*(.*)$", re.I)
HEADS = {"traits": "traits", "actions": "actions", "bonus actions": "bonusActions", "reactions": "reactions",
         "legendary actions": "legendaryActions", "mythic actions": "legendaryActions"}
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


def _plain(text):
    return re.sub(r"\s+", " ", re.sub(r"[\u2212\u2010\u2011]", "-", text)).strip()


def _cut_blocks(doc):
    """[(start, end)] over doc.lines, each a whole stat block with its name."""
    lines, out, i = doc.lines, [], 0
    while i < len(lines):
        near = lines[i + 1:i + 5]
        if not TYPE_LINE.match(_plain(lines[i].text)) or not any(AC_LINE.match(ln.text) for ln in near) or i == 0:
            i += 1
            continue
        start = i - 1
        name = lines[start]
        while start > (out[-1][1] if out else 0) and doc._style(lines[start - 1]) == doc._style(name) \
                and lines[start - 1].col == name.col and lines[start - 1].page == name.page and i - start < 3 \
                and 0 < lines[start].gap <= 1.5 * name.size and name.size > doc.body:
            start -= 1
        size = Counter(ln.size for ln in lines[i + 1:i + 9]).most_common(1)[0][0]
        done, j = bool(NAME_CR.match(_plain(lines[i - 1].text))), i + 1
        while j < len(lines):
            ln = lines[j]
            head = re.sub(r"[.:]$", "", ln.text.strip()).lower() in HEADS
            if not head and (name.box or None) != (ln.box or None) and name.box and name.page == ln.page and name.col == ln.col:
                break
            if TYPE_LINE.match(_plain(lines[j + 1].text)) if j + 1 < len(lines) else False:
                break
            if done and not head:
                if ln.size >= name.size > size + 0.5 or (doc._rank(ln) and ln.size > size + 0.9):
                    break
                if abs(ln.size - size) > 0.35 and abs(ln.size - doc.body) < 0.1:
                    break               # the page's own text goes on
            if re.match(r"^(?:challenge|cr)\b", ln.text, re.I):
                done = True
            j += 1
        # A name over two lines belongs whole to the next block.
        while j < len(lines) and j - 1 > i and doc._style(lines[j - 1]) == doc._style(lines[j]) == doc._style(name) and name.size > size + 0.5:
            j -= 1
        if done:
            out.append((start, j))
        i = max(j, i + 1)
    return out


# "AC 17   Initiative +7 (17)", "AC 13, HP 45 (6d8 + 18), Speed 30 ft.": several of them in one line.
AND_MORE = re.compile(r"\s*[|;,\u00b7\u2022]?\s+(?=(?:Initiative\s*[+-]?\d|(?:HP|Hit Points|Speed|CR|Challenge(?: Rating)?|AC|Armor Class)\s*:?\s*\d))")
OVER_SCORES = re.compile(r"^(?:\s*(?:mod|save|score|modifier|saving throw)s?\b)+$", re.I)


def _said_in(ln):
    """The labelled values of one line of a stat block, each by itself."""
    t = _plain(ln.text)
    return AND_MORE.split(t) if AC_LINE.match(t) or re.match(r"(?:Initiative|HP|Hit Points|Speed)\b", t) else [t]


def _name_of(ln, bold):
    """(name, rest) when a trait or an action begins on this line."""
    if bold:
        lead = ""
        for text, b, _ in ln.runs:
            if not b and text.strip():
                break
            lead += text
        lead = _plain(lead)
        t = _plain(ln.text)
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


def _monster(doc, lines, document):
    at = next(i for i, ln in enumerate(lines) if TYPE_LINE.match(_plain(ln.text)))
    beside = NAME_CR.match(_plain(" ".join(ln.text for ln in lines[:at])))
    name = shown(beside.group("name") if beside else " ".join(ln.text for ln in lines[:at]))
    size, kind, _, tags, alignment = TYPE_LINE.match(_plain(lines[at].text)).groups()
    if kind.lower().startswith("swarm"):
        kind = re.sub(r"(?<!s)(?<!undead)$", "s", kind)
    said, now, i = {}, None, at + 1
    numbers = ""
    rows = [(i, t) for i in range(at + 1, len(lines)) for t in _said_in(lines[i])]
    for i, t in [*rows, (len(lines), "actions")]:
        if re.sub(r"[.:]$", "", t).lower() in HEADS:
            break
        m = FIELD.match(t) if t[:1].isupper() else None
        if beside and now != "senses" and re.match(r"(?:Perception|Stealth)\s+\d+\b", t):           # what others must beat to see it, or to hide from it
            now = "passive"
            said[now] = f"{said[now]} {t}" if now in said else t
            continue
        if OVER_SCORES.match(t):
            continue
        if m:
            now = FIELDS[m.group(1).lower()]
            said[now] = m.group(2)
        elif re.match(r"^STR\b", t, re.I):
            now, numbers = "abilities", t
        elif now == "abilities" and beside and len(re.findall(r"(?<!\d)[+-]\s?\d+", numbers)) >= 6:
            break                                      # no line with the challenge stands between the scores and the traits
        elif now == "abilities":
            numbers += " " + t
        elif now in ("challenge", "pb") and "challenge" in said:
            break
        elif now:
            said[now] += " " + t
    body = lines[i:]
    if beside and "challenge" not in said:
        said["challenge"] = beside.group("cr")

    abilities = {}
    pairs = re.findall(r"(\d{1,2})\s*\(\s*([+-]?\s*\d+)\s*\)", re.sub(r"[\u2013\u2014]", "-", numbers))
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
    for ln in body:
        t = _plain(ln.text)
        head = HEADS.get(re.sub(r"[.:]$", "", t).lower())
        if head:
            to = head
            continue
        begins = None if SPELL_LIST.match(t) or re.match(r"^\d/day\b", t, re.I) else _name_of(ln, bold)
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
        first = next((n for n, e in enumerate(lists["traits"]) if re.match(r"multiattack\b", e["name"], re.I) or re.match(r"(?:melee|ranged|melee or ranged)\b.{0,20}\battack\b", e["text"], re.I)), None)
        if first is not None:
            lists["actions"], lists["traits"] = lists["traits"][first:], lists["traits"][:first]

    cr_text = re.match(r"\s*([\d/]+|\u00bd|\u00bc|\u215b)?", said.get("challenge", "")).group(1) or None
    cr_text = {"\u00bd": "1/2", "\u00bc": "1/4", "\u215b": "1/8"}.get(cr_text, cr_text)
    cr = None
    if cr_text:
        top, _, under = cr_text.partition("/")
        cr = int(top) / int(under) if under and int(under) else int(top or 0)
        cr = int(cr) if cr == int(cr) else cr
    xp = re.search(r"([\d,]+)\s*XP|XP\s*([\d,]+)", said.get("challenge", ""))
    pb = _number(said.get("pb")) or _number((re.search(r"PB\s*\+?(\d+)", said.get("challenge", "")) or [""])[0])
    note = re.search(r"\((.*)\)", said.get("ac", ""))
    dice = re.search(r"\(([^)]*d[^)]*)\)", said.get("hp", ""))
    immune = "; ".join(x for x in (said.get("immunities"), said.get("conditions")) if x)

    def tell(key):
        v = said.get(key, "").strip()
        return v if v and not re.fullmatch(r"[-\u2013\u2014]+", v) else None

    record = {
        "id": _slug(name), "name": name, "size": size.capitalize(), "type": kind.lower(), "tags": tags,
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
    text = [name, _plain(lines[at].text), f"Armor Class {said.get('ac', '')}",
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
    return {"id": record["id"], "title": name, "text": "\n".join(text), "page": lines[0].page, "record": record, "missing": lacking(record)}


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


def read_book(doc, document: str) -> dict:
    lines = doc.lines
    cuts = _cut_blocks(doc)
    monsters, seen, flow, at = [], Counter(), [], 0
    for start, end in cuts:
        m = _monster(doc, lines[start:end], document)
        seen[m["id"]] += 1
        if seen[m["id"]] > 1:
            m["id"] = m["record"]["id"] = f"{m['id']}-{seen[m['id']]}"
        monsters.append(m)
        flow += [*lines[at:start], (m["id"], m["title"])]
        at = end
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
            STORY.match(ln.text) for ln in first if doc._rank(ln)):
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
    signs = (3 * any(re.search(r"\badventure (?:background|hooks?|overview|synopsis|summary)\b", t, re.I) for t in titles)
             + 2 * (sum(1 for t in titles if PART.match(t)) > 1 and len(re.findall(r"\bthe (?:characters|adventurers|party|heroes)\b", everything, re.I)) > 4)
             + 2 * bool(re.search(r"\badventure\b[^.]{0,60}\b(?:characters?|party)\b", opening, re.I)) + (kinds["read"] > 1) + (len(monsters) > 0))
    # A book for players speaks of classes on every page, and is no adventure.
    rules = len(re.findall(rf"\b(?:{ANY_CLASS}) level|you gain (?:a|the) feature|as an? (?:{ANY_CLASS}),", everything, re.I))
    return {"title": title or doc.meta or titles[0] if titles else doc.name, "levels": _levels(opening), "lede": lede, "sections": tree,
            "monsters": monsters, "items": items, "maps": maps, "readAloud": kinds["read"], "sidebars": kinds["sidebar"],
            "adventure": signs >= 3 and rules < 6 and len(tree) > 2}
