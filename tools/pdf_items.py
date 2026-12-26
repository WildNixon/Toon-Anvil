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
from pdf_parts import end_of, is_title, nth, over, paragraphs, row, text_of

RARE = r"(?:very rare|uncommon|common|rare|legendary|artifact|unique|mythic|epic)"
WHAT = r"(?:wonde?rous items?|weapons?|armou?rs?|shields?|rings?|rods?|staffs?|staves|wands?|potions?|elixirs?|scrolls?|ammunition|instruments?|tattoos?|adventuring gear|firearms?|implants?)"
LINE = re.compile(rf"^[*_]*(?P<kind>{WHAT}(?:\s*\([^)]*\))?)[*_]*\s*[,:\u2013\u2014-]?\s*[*_]*"
                  rf"(?P<rarity>rarity (?:varies|by [^(.\n]{{3,30}})|varies|(?:unknown|varying) rarity|{RARE}(?:\s*\((?![^)]*attun)[^)]{{1,40}}\))?(?:\s*(?:,\s*or|,|/|or|to|and)\s*{RARE}(?:\s*\((?![^)]*attun)[^)]{{1,40}}\))?)*)"
                  r"[*_]*(?:\s*,?\s*\(?\s*(?P<bond>(?:requires |cursed, requires )?attunement\b[^).\n]*)\)?)?[*_.]*(?=\s|$)\s*", re.I)
BACKWARD = re.compile(rf"^[*_]*(?P<rarity>{RARE})\s+(?P<kind>{WHAT}(?:\s*\([^)]*\))?)[*_]*(?:\s*,?\s*\(?\s*(?P<bond>(?:requires )?attunement\b[^).\n]*)\)?)?[*_.]*(?:\s*$|\s+(?=[A-Z]))", re.I)
# Any thing at all, where the line says no more than this: "Longsword, legendary (requires attunement)", "Mask, rare".
BRIEF = re.compile(rf"^[*_]*(?P<kind>(?!(?:the|an?|its?|very|this|some)\b)[A-Z][\w'\u2019-]+(?: [\w'\u2019-]+){{0,2}}(?:\s*\([^)]*\))?),\s*(?P<rarity>{RARE})[*_]*(?:\s*,?\s*\(?\s*(?P<bond>requires attunement\b[^).\n]*)\)?)?[*_.]*\s*$", re.I)
# "Armor, Leather, Rare 1,350 gp 11 lb Requires Attunement", "Wondrous item (rare)", "Wondrous item. Uncommon.", "Potion, major tier, common",
# "Rod, weapon, Legendary": what it is, then which of that kind, then how rare, with any mark between them. What says which is a word for armour or a
# weapon, a tier, or a second kind; any other word there makes a sentence of it.
WHICH_ONE = (r"(?:any|all|light|medium|heavy|simple|martial|melee|ranged|one-handed|two-handed|minor|major|tier|leather|hide|scale(?: mail)?|chain(?: mail| shirt)?|half[- ]plate|plate(?: mail)?|ring mail|padded|"
             r"studded(?: leather)?|breastplate|splint(?: mail)?|clubs?|daggers?|greatclubs?|handaxes?|javelins?|(?:light |war)?hammers?|mace|quarterstaff|sickles?|(?:war )?spears?|(?:light |heavy |hand )?crossbows?|darts?|"
             r"(?:short|long)?bows?|slings?|(?:battle|great)?axes?|flails?|glaives?|halberds?|lances?|mauls?|morningstars?|pikes?|rapiers?|scimitars?|(?:short|long|great)?swords?|tridents?|war pick|warhammers?|whips?|"
             rf"blowguns?|nets?|arrows?|bolts?|bullets?|{WHAT})")
WHICH = rf"{WHICH_ONE}(?:(?:,? or |,? and | |/){WHICH_ONE})*"
GOODS = r"(?:[\d,]+(?:\.\d+)?\s*(?:gp|sp|cp|pp)|(?:n/a|[\d.,/]+)\s*(?:lbs?\.?|pounds?)|weightless)"
LOOSE = re.compile(rf"^[*_]*(?P<what>{WHAT})(?:\s*\((?P<in>[^()]*)\))?(?P<which>(?:\s*,\s*(?!{RARE}){WHICH})*)(?P<plus>\s*\+\d)?[*_]*\s*(?P<mark>[,.;:(/\u2013\u2014-])\s*[*_]*"
                   rf"(?P<rarity>any rarity|{RARE}(?:\s*\(\+\d\))?(?:\s*(?:,\s*or|,|/|or|to|and)\s*{RARE}(?:\s*\(\+\d\))?)*)\)?[*_.]*"
                   rf"(?P<goods>(?:[\s,]*{GOODS})*)(?:[\s,.;]*\(?\s*(?P<more>[^()]{{1,20}}, )?(?P<bond>requires attunement\b(?:\s+by\b[^).\n]*(?=[).\n]))?|(?<=\()attunement[^).\n]*)\)?)?[*_.]*(?=\s|$)\s*", re.I)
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


class Head:
    """The line of a thing whose words stand in another order than the game's own, with the same names for its parts."""

    def __init__(self, m):
        which = [w for w in re.split(r"\s*,\s*", (m.group("which") or "").strip(" ,")) if w]
        of_kind = [w for w in which if not re.search(r"\btier\b", w, re.I)]
        inside = m.group("in") or (", ".join(of_kind).lower() if of_kind else "")
        said = m.group("rarity")
        self.parts = {"kind": m.group("what") + (f" ({inside})" if inside else ""), "rarity": "rarity varies" if said.lower() == "any rarity" else said, "bond": m.group("bond")}
        self.line, self.at = re.sub(r"[*_]+", "", m.group()).strip(), m.end()

    def group(self, name):
        return self.parts[name]

    def end(self):
        return self.at


def loose_line(text):
    """What an item's line in another order says, as Head, or None when the words are a sentence."""
    m = LOOSE.match(text)
    if not m:
        return None
    rest = text[m.end():]
    # After a full stop, and where no mark ends the line, the next words must begin a sentence.
    if m.group("mark") == "." and not re.match(rf"[^\n]*{RARE}[*_]*(?:\.|\s*$|\s*\()", m.group(), re.I):
        return None
    if m.group("mark") == "(" and ")" not in m.group()[m.start("rarity"):]:
        return None
    return None if re.match(r"[a-z]", rest) else Head(m)


def head_of(s):
    """(what it is and how rare, the text after it) of a title with an item's line under it."""
    if not s.parts or s.parts[0][0] != "p":
        return None
    text = s.parts[0][1]
    m = LINE.match(text)
    if not m or not m.group("rarity") or re.match(r"\s*\([^()]{1,20},\s*requires attunement|\s*(?:[\d,]+\s*gp\b|requires attunement\b)", text[m.end():], re.I):
        m = loose_line(text) or m
    m = m or BACKWARD.match(text) or BRIEF.match(text)
    if not m and (first := re.match(r"[*_]*[^.*_]{5,90}?(?:\)[*_]*|[*_]+)(?=\s+[A-Z])", text)):        # the text may run on after it
        m = BRIEF.match(first.group())
    if not m and (first := re.match(rf"[A-Z][^.,]{{3,40}}, {RARE}(?=\s+(?:You|While|This|The|When|As|If|Any|An?|It)\b)", text)):
        m = BRIEF.match(first.group())
    # "Weapon, common in the south, ..." is a sentence, and so is "Ring, Rare Metals and other finds ...".
    if not m or text[m.end():m.end() + 1].islower() or not m.group("bond") and re.match(r"\s*[A-Z][a-z]+ (?:and|or|of|in)\b", text[m.end():]):
        return None
    return m, text[m.end():].strip()


# Under the line, in a row of its own or in small cells: what it costs, what it weighs, and that it must be attuned to.
BOND_UNDER = re.compile(r"(?:[\d,.]+ ?[a-z]{2,3}\b(?: per \w+)?[ ,;]*|N/A (?:lb\b)?[ ,;]*|- *)*requires attunement\b", re.I)


def _after_story(s):
    """The number of the part that is an item's line by itself, where a tale of the thing stands between its name and the line.
    One line only: under two of them the title is of a chapter. Where the tale goes on in the middle of a sentence the title is its beginning, and no name."""
    alone = [k for k, (kind, p) in enumerate(s.parts) if kind == "p" and len(p) < 120 and (m := LINE.match(p)) and m.group("rarity") and m.end() == len(p)]
    return alone[0] if len(alone) == 1 and not s.parts[0][1][:1].islower() and 0 < alone[0] < 5 and alone[0] + 1 < len(s.parts) and all(kind == "p" for kind, _ in s.parts[:alone[0]]) else None


def _named_above(secs, heads):
    """{number of a title: (what it is called, the thing's own name)} for the titles over an item's line that name a part of it and not the thing.

    "Statistics" stands over the line of every thing in the book, and "Dormant Form" is a step of one. The name is the
    larger title they stand under: another one for each thing, or it is a chapter's."""
    said = {}
    for i in heads:
        said.setdefault(_flat(secs[i].title), []).append(i)
    out = {}
    # "Lofty Form" beside "Dormant Form", under one name: a step too, though only its maker calls one so.
    stepped = {id(over(secs, i)[0]) for i in heads if STEP.match(secs[i].title.strip(" .:")) and over(secs, i)}
    for nums in said.values():
        step = STEP.match(secs[nums[0]].title.strip(" .:")) or re.search(r"\w (?:form|state|stage)$", secs[nums[0]].title.strip(" .:"), re.I) and all(
            over(secs, i) and id(over(secs, i)[0]) in stepped for i in nums)
        above = {i: over(secs, i)[0] for i in nums if over(secs, i)}
        names = [_flat(a.title) for a in above.values()]
        own = {i: a for i, a in above.items() if names.count(_flat(a.title)) == 1}
        if len(nums) > 2 and len(own) >= 0.8 * len(nums):              # one or two may stand under a title that a page lost
            for i, a in own.items():
                name = a.title.strip(" .:") if step else a.title
                out[i] = (f"{name} ({secs[i].title.strip(' .:')})" if step else name, name)
    return out


def read_items(secs, document=""):
    late = {i: k for i, s in enumerate(secs) if is_title(s) and len(s.title) < 80 and not head_of(s) and (k := _after_story(s))}
    for i, k in late.items():                      # from here on the line stands where it stands in all others
        s = secs[i]
        secs = [*secs[:i], (moved := type(s)(s.title, s.rank, s.page)), *secs[i + 1:]]
        moved.__dict__.update(s.__dict__)
        moved.parts = [s.parts[k], *s.parts[:k], *s.parts[k + 1:]]
    heads = {i: h for i, s in enumerate(secs) if is_title(s) and len(s.title) < 80 and (h := head_of(s))}
    above = _named_above(secs, heads)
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
        name, steps, last = shown(above[i][0] if i in above else secs[i].title), steps_of(parts) or _by_level([secs[k] for k in mine[1:]]), max(secs[k].ends for k in mine)
        record = {"kind": m.group("kind").strip().capitalize(), "rarity": _rarity(m), "attunement": bool(m.group("bond") or BOND_UNDER.match(re.sub(r"[|*_\s]+|-{3,}", " ", text[:160]).strip())),
                  "attunementNote": (m.group("bond") or "").strip() or None, "text": text, "steps": steps, "rollTables": dice_of([(name, parts)])}
        was = rows[-1] if rows else None
        base = shown(above[i][1]) if i in above else _base(name)
        if was and base != name and _flat(_base(was["title"])) == _flat(base) and was["at"] == i:
            _add_step(was, name, base, record, line)
            was.update(last=last, at=stop)
        else:
            rows.append({**row(name, f"{line}\n\n{text}", secs[i].page, record, [], document), "last": last, "at": stop, "line": line})
        taken.update(mine)
    rows += _tiered(secs, taken, document)
    rows += _nameless(secs, taken, document)
    rows += _stock(secs, taken, document)
    for r in rows:
        del r["at"], r["line"]
        r["record"].pop("joined", None)
        if not r["record"]["steps"]:
            del r["record"]["steps"]
        if not r["record"]["rollTables"]:
            del r["record"]["rollTables"]
        r["chars"] = len(r["text"])
    return rows, taken


# A line that says "requires attunement" and no rarity: the rarity stands at each tier. A tier is a short label before a colon
# that is a rarity, or holds one in brackets, with a level or a name of its own on either side.
BOND_ONLY = re.compile(r"^[*_]*(?:(?P<kind>[A-Z][\w'\u2019-]*(?: [\w'\u2019-]+){0,3}(?:\s*\([^)]*\))?),\s*)?(?P<bond>requires attunement)\b[*_]*", re.I)
TIER = re.compile(rf"(?:^|(?<=\n\n)|(?<=[.!?]\s)|(?<=[.!?]\s\s))[*_]*(?P<at>(?P<rare>{RARE})(?:\s*\((?P<when>[^()\n]{{1,30}})\))?|(?P<label>[A-Za-z0-9][\w'\u2019 -]{{0,30}}?)\s*\((?:(?!very\b)[a-z]+\s+){{0,2}}(?P<then>{RARE})\))"
                  r"[*_]*(?::|(?<=\))(?=\s+[A-Z]))[*_]*\s*", re.I)


def _bond(text):
    """(what the line says of attunement, where it ends): "by a Reedcutter or a Ferryman" runs until the sentence after it begins."""
    m = re.match(r"\s+by\b", text)
    if not m:
        return "", 0
    end, last = m.end(), "by"
    for word in re.finditer(r"\s+([\w'\u2019-]+,?)", text[m.end():]):
        w = word.group(1)
        if word.start() != end - m.end() or w[0].isupper() and last[0].isupper() and not last.endswith(","):
            break
        end, last = m.end() + word.end(), w
    return text[:end], end


def _tiered(secs, taken, document):
    """Things whose line says no rarity, because they have one at each tier."""
    rows = []
    for i, s in enumerate(secs):
        if i in taken or not is_title(s) or len(s.title) > 80 or not s.parts or s.parts[0][0] != "p":
            continue
        m = BOND_ONLY.match(s.parts[0][1])
        if not m:
            continue
        stop = end_of(secs, i)
        if any(k in taken for k in range(i, stop)):
            continue
        note, more = _bond(s.parts[0][1][m.end():])
        first = type(s)(s.title, s.rank, s.page)
        first.parts = [("p", s.parts[0][1][m.end() + more:].lstrip(" .*_")), *s.parts[1:]]
        whole = text_of([x for x in paragraphs([first, *secs[i + 1:stop]]) if not (x[0] == "p" and not x[1])])
        marks = list(TIER.finditer(whole))
        marks = [t for t in marks if not t.group("at")[0].islower()]
        if len(marks) < 2:
            continue
        steps = []
        for n, t in enumerate(marks):
            rarity = t.group("rare") or t.group("then")
            level = re.search(r"\blevel\s+(\d{1,2})\b|\b(\d{1,2})(?:st|nd|rd|th)[ -]level\b", t.group("label") or t.group("when") or "", re.I)
            steps.append({"at": shown(re.sub(r"\s*\(.*", "", t.group("at"))), "level": int(level.group(1) or level.group(2)) if level else None, "rarity": rarity.title() if rarity else None,
                          "text": whole[t.end():marks[n + 1].start() if n + 1 < len(marks) else len(whole)].strip()})
        kind = (m.group("kind") or "").strip().capitalize() or None
        bond = f"requires attunement{note}"
        line = f"{kind}, {bond}" if kind else bond.capitalize()
        record = {"kind": kind, "rarity": "Varies", "attunement": True, "attunementNote": bond if note else None, "text": whole, "steps": steps, "rollTables": []}
        rows.append({**row(s.title, f"{line}\n\n{whole}", s.page, record, [] if kind else ["what kind of thing it is"], document),
                     "last": max(k.ends for k in secs[i:stop]), "at": stop, "line": line})
        taken.update(range(i, stop))
    return rows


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


# "Hook of the Sluice: A hook that pulls. (Rare, +1 to attack rolls)", one of a list.
LISTED = re.compile(rf"^(?:- )?\**(?P<name>[A-Z][^:*\n]{{2,60}}?)\**:\**\s+(?P<text>.+?)\s*\((?P<rarity>{RARE})(?:\s*[,;]\s*(?P<stats>[^()]*(?:\([^()]*\)[^()]*)*))?\)\.?$", re.I | re.S)


def _stock(secs, taken, document):
    """What a shop has for sale: rows of a table with a column of rarities, and a list that says of each what it is.

    A list alone is of things only where a table of the same shop names them."""
    import pdf_goods                                                   # noqa: PLC0415  (it reads the same tables after this)
    rows, seen = [], {}
    homes = {}
    for i, s in enumerate(secs):
        if i in taken or not any(kind == "table" or LISTED.match(p) for kind, p in s.parts):
            continue
        top = next((o for o in over(secs, i) if not pdf_goods.A_LIST.match(o.title.strip(" :."))), None)
        homes.setdefault(id(top) if top else -i - 1, (top, []))[1].append(i)
    for top, mine in homes.values():
        shop = shown(top.title) if top else None
        priced, tables = {}, ""
        for i in mine:
            for table in [x for kind, p in secs[i].parts if kind == "table" for x in pdf_goods.pieces(p)]:
                tables += _flat(" ".join(c for r in table for c in r)) + "|"
                head = pdf_goods._header(table)
                if not head or "rarity" not in head[0]:
                    continue
                cols, n = head
                for cells in table[n + 1:]:
                    got = {c: v.strip() for c, v in zip(cols, cells) if v.strip()}
                    if re.fullmatch(RARE, got.get("rarity", ""), re.I) and not pdf_goods.glued(cells) and len(got.get("name", "")) < 60 and re.match(r"[^\W\d]", got.get("name", "")):
                        priced.setdefault(_flat(got["name"]), (i, got))
        found = []
        for i in mine:
            hits = [(k, m) for k, (kind, p) in enumerate(secs[i].parts) if kind == "p" and (m := LISTED.match(p))]
            hits = [(k, m) for k, m in hits if _flat(m.group("name")) in tables]
            if len(hits) > 1:
                found += [(i, k, m) for k, m in hits]
        things = []
        if found:
            for i, k, m in found:
                row_ = priced.get(_flat(m.group("name")), (None, {}))[1]
                stats = (m.group("stats") or "").strip()
                things.append((i, shown(m.group("name")), m.group("rarity"), m.group("text").strip() + (f" ({stats})" if stats else ""), row_.get("cost")))
            gone = {(i, k) for i, k, _ in found}
            for i in {i for i, _, _ in found}:
                secs[i].parts = [x for k, x in enumerate(secs[i].parts) if (i, k) not in gone]
        else:
            # A rarity alone makes no magic thing: herbs and gems are rare too. The table must say of each what it does.
            does = [(i, got, " ".join(x for x in (got.get("text"), got.get("properties")) if x)) for i, got in priced.values()]
            does = [(i, got, text) for i, got, text in does if re.search(r"[A-Za-z]{3}", text)]
            if len(does) > 1 and len(does) >= 0.5 * len(priced):
                things = [(i, shown(got["name"]), got["rarity"], text, got.get("cost")) for i, got, text in does]
        for i, name, rarity, text, cost in things:
            same = seen.setdefault(_flat(name), [])
            if (shop, rarity.lower(), _flat(text)) in same:
                continue                                  # the same page once more
            same.append((shop, rarity.lower(), _flat(text)))
            record = {"kind": None, "rarity": rarity.title(), "attunement": bool(re.search(r"attun", text, re.I)), "attunementNote": None, "text": text, "steps": [], "rollTables": [],
                      **({"cost": cost, "costCp": pdf_goods.in_copper(cost)} if cost else {}), **({"of": shop} if shop else {})}
            made = {**row(name, f"{rarity.title()}\n\n{text}".strip(), secs[i].page, record, ["what kind of thing it is"], document), "last": secs[i].ends, "at": i, "line": ""}
            if len(same) > 1:
                made["id"] = made["record"]["id"] = f"{made['id']}-{re.sub(r'[^a-z0-9]+', '-', (shop or str(len(same))).lower()).strip('-')}" + (f"-{len(same)}" if any(x[0] == shop for x in same[:-1]) else "")
            rows.append(made)
    return rows


def _line(m):
    if isinstance(m, Head):
        return m.line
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
