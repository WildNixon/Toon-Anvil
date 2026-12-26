"""Creatures set as a tight table: a heading such as NAME/TYPE, AC/HP, ATT, and a creature in each row.

A heading with a stroke in it names two things, and its cells hold both, with a
stroke, a comma or a new line between. A row gives a creature with only the numbers
that are printed: `missing` names all the rest, and nothing is made up.

    read_rows(secs, document)    [row]
"""
from __future__ import annotations

import re

from pdf_book import KEYS, XP, lacking
from pdf_layout import _slug, shown
from pdf_parts import is_title

SIZE = r"(?:tiny|small|medium|large|huge|gargantuan)"
KIND = r"(?:aberration|beast|celestial|construct|dragon|elemental|fey|fiend|giant|humanoid|monstrosity|ooze|plant|undead)"
COLUMN = {
    "name": r"names?|creatures?|monsters?|npcs?|foes?|enem(?:y|ies)|opponents?|beasts?", "type": r"types?|kind|race|size", "ac": r"ac|a\.c\.|armou?r(?: class)?",
    "hp": r"hp|h\.p\.|hits?|hit points?", "hd": r"hd|hit dice|hit die", "speed": r"spe?e?d?|speed|mv|move|movement", "att": r"(?:att?(?:ac)?k?s?|to hit|actions?|weapons?)\.?(?: ?\d)?(?: bonus)?",
    "damage": r"dmg|dam|damage", "cr": r"cr|challenge(?: rating)?|level", "xp": r"xp|exp", "init": r"init(?:iative)?", "save": r"sav(?:e|ing throw)s?|dc", "pp": r"pp|pass(?:ive)?\.?(?: perc(?:eption)?\.?)?",
    "special": r"special(?: abilit(?:y|ies)| traits?)?|abilities|traits?|notes?|skills?|senses|sa|sq|other", "number": r"no\.?|number|#|qty",
    **{k: rf"{k}|{word}" for k, word in zip(KEYS, ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"))},
}
NUMBERS = {"ac", "hp", "hd", "att", "damage", "speed", "cr", "init", "save", "pp", *KEYS}
# What has armour and hit points, and is no creature.
A_THING = re.compile(r"\b(?:doors?|gates?|walls?|windows?|locks?|chests?|portcullis|objects?|items?|materials?|structures?|buildings?|vehicles?|ships?|boats?|barges?|rafts?|galleys?|skiffs?|carts?|wagons?|carriages?|"
                     r"siege|ballistas?|catapults?|cannons?|ropes?|statues?|barrels?|bridges?|towers?|airships?|vessels?)\b", re.I)
OF_A_CREATURE = {"type", "att", "damage", "cr", "xp", "save", "pp", "special", *KEYS}
CRS = {"\u215b": "1/8", "\u00bc": "1/4", "\u00bd": "1/2"}


def _keys(cell):
    out = []
    for word in re.split(r"\s*[/\n&]\s*", cell.strip(" *:.")):
        out.append(next((k for k, p in COLUMN.items() if re.fullmatch(p, word.strip(" *:.()"), re.I)), None))
    return out


def _header(rows):
    for n, cells in enumerate(rows[:3]):
        keys = [_keys(c) for c in cells]
        flat = [k for c in keys for k in c if k]
        # A name, and armour with hits: a table of armour has a name and AC too, and so have the levels of a companion.
        if "name" in flat and "ac" in flat and ({"hp", "hd"} & set(flat)) and len(NUMBERS & set(flat)) >= 2 and "name" in keys[0] and not re.search(r"\blevel\b", cells[0], re.I):
            return keys, n
    return None


def is_theirs(table):
    return _header(table) is not None


def _split(cell, n):
    """The cell's text as n parts, as its heading has them."""
    if n == 1:
        return [cell.strip()]
    for mark in (r"\s*\n\s*", r"\s+/\s+", r"\s*/\s*(?!\d+(?:\s*ft|\)))", r"\s*[;|]\s*", r"\s*,\s*", r"\s*[(]"):
        got = [p.strip(" )") if "(" in mark else p.strip() for p in re.split(mark, cell.strip(), maxsplit=n - 1)]
        if len(got) == n and all(got):
            return got
    if n == 2 and re.fullmatch(r"\d+\s+\d+(?:\s*\([^)]*\))?", cell.strip()):
        return cell.split(None, 1)
    return [cell.strip(), *[""] * (n - 1)]


def _whole(text):
    m = re.search(r"\d[\d,]*", text or "")
    return int(m.group().replace(",", "")) if m else None


def _creature(got, page, document):
    name = shown(re.sub(r"^\W*\d+\s*(?:x|\u00d7)\s*", "", got["name"]).strip(" .:*"))
    if not re.match(r"[^\W\d]", name) or not re.search(r"[A-Za-z]{2}", name) or len(name) > 60 or _whole(got.get("ac")) is None or _whole(got.get("hp") or got.get("hd")) is None:
        return None
    what = got.get("type", "")
    dice = re.search(r"\d+\s*d\s*\d+(?:\s*[+\u2212-]\s*\d+)?", f"{got.get('hp', '')} {got.get('hd', '')}")
    hp = _whole(re.sub(r"\([^)]*\)|\d+\s*d\s*\d+(?:\s*[+\u2212-]\s*\d+)?", "", got.get("hp", "")))
    abilities = {}
    for k in KEYS:
        n = _whole(got.get(k))
        if n is not None and not re.match(r"^\s*[+\u2212-]", got[k]):
            abilities[k] = {"score": n, "mod": (n - 10) // 2, "save": (n - 10) // 2}
    size, kind = re.search(rf"\b{SIZE}\b", what, re.I), re.search(rf"\b{KIND}", what, re.I)
    cr_text = CRS.get((got.get("cr") or "").strip(), (re.search(r"\d+(?:/\d+)?", got.get("cr", "")) or [None])[0])
    top, _, low = (cr_text or "").partition("/")
    cr = None if not cr_text else int(top) / int(low) if low and int(low) else int(top)
    actions = [{"name": shown(re.split(r"\s*(?:[:.(,]|[+\u2212]\s*\d|\b\d)", a, maxsplit=1)[0].strip()) or "Attack", "text": a.strip()}
               for a in [x for x in (*got["attacks"], ) if re.search(r"\w", x)]]
    if got.get("damage"):
        if actions and len(actions) == 1:
            actions[0]["text"] += f"; damage {got['damage']}"
        else:
            actions.append({"name": "Damage", "text": got["damage"]})
    traits = [{"name": word, "text": got[k]} for k, word in (("special", "Special"), ("save", "Saves"), ("pp", "Passive Perception")) if re.search(r"\w", got.get(k, ""))]
    speed = got.get("speed", "").strip() or None
    if speed and re.fullmatch(r"\d+", speed):
        speed += " ft."
    init = re.search(r"[+\u2212-]?\s*\d+", got.get("init", ""))
    record = {
        "id": _slug(name), "name": name, "size": size.group().capitalize() if size else None, "type": (kind.group() if kind else what).lower() or None, "tags": None, "alignment": None,
        "ac": _whole(got.get("ac")), "acNote": (re.search(r"\((.*?)\)", got.get("ac", "")) or [None, None])[1], "initiative": int(re.sub(r"\s", "", init.group()).replace("\u2212", "-")) if init else None,
        "hp": hp, "hitDice": re.sub(r"\s", "", dice.group()) if dice else None, "speed": speed, "abilities": abilities, "skills": None, "senses": None, "languages": None,
        "resistances": None, "immunities": None, "vulnerabilities": None, "gear": None, "cr": cr, "crText": cr_text, "xp": _whole(got.get("xp")) or XP.get(cr), "pb": None,
        "traits": traits, "actions": actions, "bonusActions": [], "reactions": [], "legendaryActions": [], "legendaryLead": None,
        "source": {"document": document, "page": page}, "custom": True}
    text = [name, " ".join(x for x in (record["size"], kind.group().lower() if kind else what) if x), f"Armor Class {got['ac']}"]
    text += [f"Hit Points {hp if hp is not None else ''}{f' ({dice.group()})' if dice else ''}".strip()] if hp is not None or dice else []
    text += [f"Speed {speed}"] if speed else []
    if len(abilities) == 6:
        text += ["STR DEX CON INT WIS CHA", " ".join(f"{abilities[k]['score']} ({abilities[k]['mod']:+d})" for k in KEYS)]
    text += [f"Challenge {cr_text}"] if cr_text else []
    text += [f"{t['name']}. {t['text']}" for t in traits] + (["Actions"] + [f"{a['name']}. {a['text']}" for a in actions] if actions else [])
    missing = lacking(record) + ([] if record["type"] else ["what kind of creature it is"])
    return {"id": record["id"], "title": name, "text": "\n".join(x for x in text if x), "page": page, "record": record, "missing": missing}


def _tables(secs):
    """(section, table), with the two halves of a wide table that the page's columns cut put side by side."""
    out = []
    for s in secs:
        for table in [p for kind, p in s.parts if kind == "table"]:
            was = out[-1][1] if out else None
            if was and _header(was) and not _header(table) and s.page == out[-1][0].page and len(was) == len(table):
                keys = [k for c in table[0] for k in _keys(c)]
                if all(k and k != "name" for k in keys):
                    out[-1] = (out[-1][0], [a + b for a, b in zip(was, table)])
                    continue
            out.append((s, table))
    return out


def _of_things(s, above, keys, table):
    """Doors, walls and ships in a table of the same make."""
    names = [r[0] for r in table if r[0].strip()]
    some = sum(1 for x in names if A_THING.search(x))
    return bool(A_THING.search(s.title or above)) or some > 1 and some >= 0.3 * len(names) or not OF_A_CREATURE & {k for c in keys for k in c}


def read_rows(secs, document="", refused=None):
    """`refused` is given the ids of tables that look like one of these, and are of things."""
    out, now = [], None
    titles, above = {}, ""
    for s in secs:
        above = s.title if is_title(s) else above
        titles[id(s)] = above
    for s, table in _tables(secs):
        head = _header(table)
        if head and _of_things(s, titles[id(s)], head[0], table[head[1] + 1:]):
            now = None
            if refused is not None:
                refused.add(id(table))
            continue
        if head:
            keys, first = head[0], head[1] + 1
            now = (keys, s.ends)
        elif now and s.page - now[1] <= 1 and all(len(r) == len(now[0]) for r in table):
            keys, first = now[0], 0
        else:
            now = None
            continue
        found = []
        for cells in table[first:]:
            got = {"attacks": []}
            for names, cell in zip(keys, cells):
                for k, v in zip(names, _split(cell, len(names))):
                    if k == "att":
                        got["attacks"].append(v)
                    elif k and v and not re.fullmatch(r"[\u2014\u2013-]+", v):
                        got[k] = f"{got[k]}; {v}" if k in got else v
            if not got.get("name") and found and any(c.strip() for c in cells):
                continue
            made = _creature(got, s.page, document) if got.get("name") else None
            if made:
                found.append(made)
        if len(found) >= 0.5 * sum(1 for r in table[first:] if any(c.strip() for c in r)):
            out += [{**f, "last": s.ends} for f in found]
    return out
