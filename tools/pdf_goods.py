"""Lists of goods: weapons, armour, gear, tools, materials, poisons, wares and services.

A book sells its things in two ways, and both are read:

    a table         with a column of prices, or named for goods with what they do, or whose
                    rows have a price beside damage, armour class or weight
    priced titles   "Weir Oil (200 GP)" over its text, several of them alike
    priced points   "- Weir Oil (200 GP) burns for an hour", several of them in a list

    read_goods(secs, document)   [row]: one for each list, with record.goods

Each thing is {id, name, kind, category, damage, properties, weight, cost, costCp, text},
the shape of the app's own equipment, with only what is printed. A list without
prices says so in `missing`.
"""
from __future__ import annotations

import re

from pdf_layout import _slug, dice_of, markdown, shown
from pdf_parts import end_of, is_title, over, paragraphs, row, text_of

COIN = {"cp": 1, "sp": 10, "ep": 50, "gp": 100, "pp": 1000, "copper": 1, "silver": 10, "electrum": 50, "gold": 100, "platinum": 1000}
PRICE = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(cp|sp|ep|gp|pp|(?:copper|silver|electrum|gold|platinum)(?: pieces?| coins?)?)\b", re.I)
WEIGHT = re.compile(r"^(?:\d[\d,./\u00bc-\u00be]*\s*)(?:lbs?\.?|pounds?|kg)(?:\s*\([^)]*\))?$", re.I)
DAMAGE = re.compile(r"^(\d*d\d+(?:\s*\+\s*\d+)?|\d+)\s+(acid|bludgeoning|cold|fire|force|lightning|necrotic|piercing|poison|psychic|radiant|slashing|thunder)(?:\s+damage)?$", re.I)
JOINED = re.compile(r"^(\D{3,50}?)\s+((?:\d*d\d+|\d+)\s+(?:bludgeoning|piercing|slashing)\b.*)$", re.I)      # name and damage in one cell
JOINED_AC = re.compile(r"^(\D{3,50}?)\s+(\d{1,2}(?:\s*\+\s*Dex\b.*)?|\+\d)$", re.I)
COLUMN = {
    "cost": r"(?:base |market |average )?(?:cost|price|value)s?(?: \(?[gsc]p\)?)?(?:(?: per |\s*/\s*).*)?|pay|wages?|fees?|gp|sp|cp|gp value|buy(?:ing)?(?: price)?|purchase(?: price)?",
    "sell": r"sell(?:ing)?(?: price)?|resale(?: price| value)?", "weight": r"weight|wt\.?|lbs?\.?", "damage": r"damage|dmg",
    "properties": r"propert(?:y|ies)|qualit(?:y|ies)", "mastery": r"mastery", "ac": r"armou?r class(?: \(ac\))?|ac", "strength": r"strength|str\.?", "stealth": r"stealth",
    "category": r"type|kind|category", "rarity": r"rarity", "text": r"effects?|description|benefits?|details|notes?|uses?|special|stats?|propert(?:y|ies) and effects?",
}
NAME = re.compile(r"^(?:(?:simple|martial|exotic|new|firearms?|modern|adventuring|trade|magic|crafting|common|special|raw|light|medium|heavy|melee|ranged|mundane)\s+)*(?P<what>names?|items?|things?|objects?|weapons?|armou?rs?|shields?|gears?|goods|wares?|tools?|"
                  r"materials?|metals?|ores?|woods?|ingredients?|components?|reagents?|herbs?|plants?|poisons?|toxins?|venoms?|drugs?|potions?|elixirs?|ammunition|explosives?|mounts?(?: or other animal)?|"
                  r"vehicles?|ships?|carts?|food|meals?|drinks?|services?|lifestyles?|dish(?:es)?|hirelings?|clothes|clothing|outfits?|instruments?|kits?|gems?|gemstones?|treasures?|commodit(?:y|ies)|supplies|equipment)(?: name)?$", re.I)
GENERAL = re.compile(r"^(?:names?|items?|things?|objects?|treasures?|components?|plants?)$", re.I)         # a name of goods only beside a price
KIND = (("weapon", r"weapon|firearm|ammunition"), ("armor", r"armou?r|shield"), ("poison", r"poison|toxin|venom"), ("material", r"material|metal|ore\b|wood|ingredient|reagent|herb"),
        ("tool", r"tool|kit\b|instrument"), ("vehicle", r"vehicle|ship|mount|cart"), ("service", r"service|food|drink|meal|lodging|inn\b"))
TREASURE = re.compile(r"\b(?:treasures?|loot|hoard|spoils|rewards?|valuables)\b", re.I)       # what is found, and not what is sold
FOR_SALE = re.compile(r"\b(?:equipment|gear|goods|trade|shops?|market|merchants?|prices?|materials?|metals?|wares)\b", re.I)
NO_GOODS = re.compile(r"^(?:\W*|\d[\d\s\u2013-]*(?:st|nd|rd|th)?|(?:very )?(?:common|uncommon|rare|legendary)|artifact|level.*|total|\d+d\d+.*)$", re.I)
PRICED = re.compile(r"^(.{3,60}?)\s*(?:\(\s*|[,:\u2013\u2014-]\s*)([^()]*?\d[\d,.]*\s*(?:cp|sp|ep|gp|pp)\b[^()]*)\)?$", re.I)


def in_copper(text):
    """45 GP -> 4500; None when no price is printed, and for "from 5 to 50 GP"."""
    found = PRICE.findall(text or "")
    if not found or re.search(r"\d\s*(?:-|\u2013|to)\s*\d", text):
        return None
    return round(sum(float(n.replace(",", "")) * COIN[coin.split()[0].lower()] for n, coin in found))


def _over_first(cell):
    """(the column's name, the first group's name) of a head cell that took in the heading of the first rows, or None."""
    t = cell.strip(" *:.")
    words = t.split()
    if NAME.match(t) or any(re.fullmatch(p, t, re.I) for p in COLUMN.values()):
        return None
    for k in (3, 2, 1):
        head, rest = " ".join(words[:k]), " ".join(words[k:])
        if not NAME.match(head) or not 2 < len(rest) <= 40 or not rest[0].isupper() or re.search(r"\d", rest):
            continue
        if any(re.fullmatch(p, w, re.I) for w in (rest, *rest.split()) for p in (r"names?", *COLUMN.values())):
            continue
        return head, rest
    return None


def first_group(cell, rows=None):
    """"Thing Short Blades": the name of the first group, which the table's head took in.

    With the rows of the table: only where other groups stand among them, each alone in its row, or each row has a price."""
    m = _over_first(cell)
    if m and rows is not None and not any(r and r[0].strip() and not any(c.strip() for c in r[1:]) for r in rows):
        full = [r for r in rows if sum(bool(c.strip()) for c in r) > 1]
        if not full or sum(1 for r in full if any(PRICE.search(c) for c in r[1:])) < 0.7 * len(full):
            return None                                  # one group alone: then the rows are of things with their prices
    return shown(m[1]) if m else None


def glued(cells):
    """Two rows that came as one: the same coin twice in a cell, or two marks where one stands."""
    marks = sum(1 for c in cells[1:] if re.fullmatch(r"([xX\u2713\u2714\u2022])(?:\s+\1)+", c.strip()))
    twice = sum(1 for c in cells[1:] if len(found := PRICE.findall(c)) > 1 and len({coin.lower() for _, coin in found}) < len(found))
    return marks > 0 or twice > 1


def _columns(cells, rows=None):
    out = []
    for n, c in enumerate(cells):
        t = c.strip(" *:.")
        if n == 0 and first_group(t, rows):
            t = _over_first(t)[0]
        m = re.match(r"^(names?|weapons?|items?|armou?r)\s+(damage|cost|price|weight|ac|armou?r class(?: \(ac\))?)$", t, re.I)
        for word in (m.groups() if m else (t,)):         # "Name Damage" stood too near one another
            out.append(next((k for k, p in COLUMN.items() if re.fullmatch(p, word, re.I)), None) or ("name" if NAME.match(word) else word.lower()))
    return out


def _price_last(rows):
    """"Cost | Goods": the name stands in the second column. The same rows with the name first."""
    for n, cells in enumerate(rows[:3]):
        if len(cells) == 2 and _columns(cells) == ["cost", "name"]:
            return rows[:n] + [[r[1], r[0]] for r in rows[n:]]
    return rows


def _is_found(table, cols, n, s, named, above):
    """Is this a list of what somebody finds, with what it is worth?"""
    if any(TREASURE.search(t) or NO_WARES.search(t) for t in (s.title or "", named)):
        return True
    heads = [c.strip(" *:.").lower() for c in table[n]] if n >= 0 else []
    worth = any(re.match(r"(?:gp )?values?\b", h) for h in heads) and not any(re.match(r"(?:cost|price)", h) for h in heads)
    return worth and bool(GENERAL.match(heads[0])) and not any(FOR_SALE.search(t) for t in (s.title or "", named, *above))


def _by_coins(cols, rows):
    """A column of prices is known by its coins, whatever word stands over it: the first is what a thing costs, a second what is paid for it."""
    known = {*COLUMN, "name"}
    for at, col in enumerate(cols):
        if at == 0 or col in known:
            continue
        cells = [r[at].strip() for r in rows if at < len(r) and r[at].strip() and sum(bool(c.strip()) for c in r) > 1]
        if len(cells) > 1 and sum(1 for c in cells if PRICE.fullmatch(c)) >= 0.7 * len(cells):
            free = next((k for k in ("cost", "sell") if k not in cols), None)
            if free:
                cols = [*cols[:at], free, *cols[at + 1:]]
    return cols


# Over a first column that names no goods, whatever stands in the others.
NO_NAMES = re.compile(r"^(?:.*\blevels?|.*\brarity|class(?:es)?|spells?.*|population|town|size|tier|rank|time|days?|hours?|bonus|properties|features?|total|cr|.*\bdc|value|difference.*|\d.*)$", re.I)
ROLLED = re.compile(r"^(?:\d*d\d+|#|no\.?|nr\.?|roll)$", re.I)


def unnumbered(table):
    """"d8 | Drink | Price": a list to buy from that one may also roll on. The same table without the numbers."""
    if len(table) > 2 and len(table[0]) > 2 and ROLLED.match(table[0][0].strip(" *")) and any(re.fullmatch(r"cost|price", c.strip(" *:."), re.I) for c in table[0][2:]):
        return [r[1:] if len(r) > 1 else r for r in table]
    return table


# What one pays with nothing to take home, or is paid.
NO_WARES = re.compile(r"\b(?:fines?|tolls?|bount(?:y|ies)|rewards?|wanted|crimes?|offen[cs]es?|penalt(?:y|ies)|punishments?|tax(?:es)?|bribes?|debts?|wagers?|bets?|entr(?:y|ance) fees?)\b", re.I)


def _by_price(rows):
    """A column named for the price, with a price in nearly every row: then the first column names what is sold, whatever word stands over it."""
    for n, cells in enumerate(rows[:3]):
        cols = _columns(cells)
        if any(NO_WARES.search(c) for c in cells) or any(PRICE.search(c) for c in cells) or len(cells) < 2 or cols[0] in COLUMN and cols[0] != "category" or NO_NAMES.match(cells[0].strip(" *:.")) or "cost" not in cols[1:]:
            continue
        at = cols.index("cost", 1)
        if not re.search(r"cost|price", cells[at], re.I):
            continue
        full = [r for r in rows[n + 1:] if sum(bool(c.strip()) for c in r) > 1 and at < len(r)]
        if len(full) > 1 and sum(1 for r in full if PRICE.match(r[at].strip())) >= 0.7 * len(full):
            return ["name", *(c if c != "name" else "text" for c in cols[1:])], n
    return None


AC = re.compile(r"^\+?\d{1,2}(?:\s*\+\s*(?:your )?Dex(?:terity)?\b.*)?$", re.I)


def by_form(rows):
    """Rows that say themselves that they are wares: each has a price, and beside it damage, armour class or weight, as the game's own lists have.
    (names of the columns, -1 or the row before the first), or None. What stood over the columns may be lost."""
    full = [r for r in rows if sum(bool(c.strip()) for c in r) > 2]
    fit = [r for r in full if not NO_GOODS.match(r[0].strip()) and any(PRICE.fullmatch(c.strip()) for c in r[1:])
           and any(DAMAGE.match(c.strip()) or WEIGHT.match(c.strip()) or re.match(r"^\d{1,2}\s*\+\s*Dex", c.strip(), re.I) for c in r[1:])]
    if len(fit) < 2 or len(fit) < 0.7 * len(full):
        return None
    cols = ["name"]
    for at in range(1, max(len(r) for r in fit)):
        cells = [r[at].strip() for r in fit if at < len(r) and re.search(r"\w", r[at])]
        said = next((k for k, p in (("cost", PRICE), ("damage", DAMAGE), ("weight", WEIGHT), ("ac", AC)) if cells and sum(1 for c in cells if p.match(c)) >= 0.6 * len(cells) and k not in cols), None)
        cols.append(said or ("properties" if "properties" not in cols else f"more{at}"))
    first = next(n for n, r in enumerate(rows) if r is fit[0])
    # A heading that is left over is no ware.
    return cols, next((n for n in range(first - 1, -1, -1) if sum(bool(c.strip()) for c in rows[n]) > 2), -1)


def _header(rows):
    """(names of the columns, the row they stand in) of a table of goods, or None."""
    return _named(rows) or _by_price(rows)


def _named(rows):
    for n, cells in enumerate(rows[:3]):
        if re.match(r"^\d*d\d+$", cells[0].strip(), re.I):
            return None
        cols = _columns(cells, rows[n + 1:])
        if cols[0] != "name" or len(cols) < 2:
            continue
        cols = _by_coins(cols, rows[n + 1:])
        what = NAME.match(re.split(r"\s+(?=damage|cost|price|weight|ac$|armou?r class)", cells[0].strip(" *:."), flags=re.I)[0])
        general = not what or GENERAL.match(what.group("what"))
        if "cost" not in cols and "sell" in cols:           # the one price that is printed
            cols[cols.index("sell")] = "cost"
        if "cost" in cols or not general and set(cols[1:]) & {"damage", "ac", "properties", "text", "rarity", "category", "weight"} or {"weight", "damage"} <= set(cols):
            return cols, n
    return None


def _kind(words):
    return next((k for k, p in KIND if re.search(rf"\b(?:{p})", words, re.I)), "gear")


def _thing(cells, cols, group, kind):
    cells = [c.strip() for c in cells]
    joined = JOINED.match(cells[0]) or cols[1:2] == ["ac"] and JOINED_AC.match(cells[0])
    if joined and len(cells) < len(cols):
        cells = [joined.group(1), joined.group(2), *cells[1:]]
    got = {"name": cells[0]}
    for col, cell in zip(cols[1:], cells[1:]):
        if cell and not re.fullmatch(r"[\u2014\u2013-]+", cell):
            got[col] = cell
    # A cell says itself what it is, where the columns have slipped.
    for cell in cells[1:]:
        if PRICE.fullmatch(cell) and not PRICE.search(got.get("cost", "")):
            got["cost"] = cell
        elif WEIGHT.match(cell) and not WEIGHT.match(got.get("weight", "")):
            got["weight"] = cell
        elif DAMAGE.match(cell) and not got.get("damage"):
            got["damage"] = cell
    cost = got.get("cost")
    if cost and re.fullmatch(r"\d[\d,.]*", cost):       # the coin is over the column
        cost = f"{cost} {got.get('coin') or 'GP'}"
    known = {"id": _slug(got["name"]), "name": shown(got.pop("name")), "kind": kind, "category": got.pop("category", None) or ("Shield" if cells[0].lower() == "shield" else group), "cost": cost, "costCp": in_copper(cost)}
    got.pop("cost", None)
    return {**known, **got}


def _from_table(rows, cols, start, title, group=None):
    """(the things of one table, the last heading among its rows); no things when most rows are none."""
    over_all = rows[start - 1][0] if start else ""
    kind = _kind(f"{title} {_over_first(over_all)[0] if first_group(over_all, rows[start:]) else over_all}")
    goods, seen, bad = [], set(), 0
    for cells in rows[start:]:
        filled = [c for c in cells if c.strip()]
        if not filled:
            continue
        if len(filled) == 2 and len(cells) > 2 and cells[1].strip().isalpha() and cells[1].strip().islower() and cells[0].strip()[-1:].islower() and NAME.match(cells[0].strip() + cells[1].strip()):
            cells = [cells[0].strip() + cells[1].strip()] + [""] * (len(cells) - 1)          # "Martial Sli|ngs": the edge of a cell went through it
            filled = cells[:1]
        if len(filled) == 1 and cells[0].strip():
            joined = JOINED.match(cells[0])
            if not joined:
                group = re.sub(r"\s*\([^)]*\)$", "", shown(cells[0]))                  # "Simple Melee Weapons" over those that follow
                continue
        if NO_GOODS.match(cells[0].strip()) or len(cells[0]) > 80:
            bad += 1
            continue
        if glued(cells):
            continue                                     # which name has which price is not to be told
        if _columns(cells)[:2] == cols[:2]:
            continue                                     # the heading once more, in the next column
        thing = _thing(cells, cols, group, kind if kind != "gear" else _kind(group or ""))
        if thing["name"] not in seen:
            seen.add(thing["name"])
            goods.append(thing)
    return (goods if goods and bad <= 0.34 * (len(goods) + bad) else None), group


HEADING = re.compile(r"^(?:level|hit points|hp|speed|size|d\d+|spell|feature|bonus|number|distance|range|time)s?$", re.I)


def pieces(table):
    """Two tables that stood right under one another came as one: cut before the second heading."""
    starts = [0]
    for n, row in enumerate(table[1:], 1):
        cells = [c.strip(" *:.") for c in row if c.strip()]
        if len(cells) > 1 and all(HEADING.match(c) or NAME.match(c) or any(re.fullmatch(p, c, re.I) for p in COLUMN.values()) for c in cells) and [c.strip() for c in row] != [c.strip() for c in table[0]]:
            starts.append(n)
    return [table[a:b] for a, b in zip(starts, [*starts[1:], len(table)])]


def _tables(parts):
    """[(table, the short line right over it)]: "Simple Slings" between two halves of a list is over the rows that follow."""
    out, lead = [], None
    for kind, p in parts:
        if kind == "table":
            for x in pieces(unnumbered(p)):
                out.append((_price_last(x), lead))
                lead = None
        else:
            lead = shown(p) if len(p) < 50 and (NAME.match(p.strip(" *:.")) or re.fullmatch(r"[A-Z][\w'\u2019-]*(?: [\w'\u2019&-]+){0,4}", p.strip(" *"))) else None
    return out


A_LIST = re.compile(r"^(?:(?:item|magic item|product)s? )?(?:descriptions?|inventory|stock|wares|goods|items?(?: for sale)?|price ?lists?|for sale)$", re.I)


def home_of(secs, i):
    """The title that a list stands under: the shop, and not "Inventory"."""
    return next((shown(o.title) for o in over(secs, i) if not A_LIST.match(o.title.strip(" :."))), None)


# "Reed Lute (400 gp) This lute ...": a name with its price in brackets, and what it is right after it.
POINT = re.compile(r"^(?:[-\u2022*]+\s+)?\**(?P<name>[A-Z][^()|\n.:;]{2,60}?)\s*\((?P<cost>\d[\d,.]*\s*(?:cp|sp|ep|gp|pp|(?:copper|silver|electrum|gold|platinum)(?: pieces?)?)(?: each| per [\w ]{2,20})?)\)[*.:]*\s*(?P<text>.*)$", re.I | re.S)


def priced_points(s):
    """[(thing, its paragraph)] of a list in which every point names a ware with its price. Two or more, and most of the points."""
    points = [p for kind, p in s.parts if kind == "p" and re.match(r"[-\u2022]\s|\*\*", p)]
    found = [(m, p) for p in points if (m := POINT.match(p)) and in_copper(m.group("cost")) is not None and len(m.group("name").split()) < 9]
    if len(found) < 3 or len(found) < 0.7 * len(points) or TREASURE.search(s.title or "") or NO_WARES.search(s.title or ""):
        return []
    return [({"id": _slug(m.group("name")), "name": shown(m.group("name")), "kind": _kind(m.group("name")), "category": None, "cost": m.group("cost").strip(),
              "costCp": in_copper(m.group("cost")), "text": m.group("text").strip()}, p) for m, p in found]


def read_goods(secs, document=""):
    rows, done = [], set()
    before = None                                        # the last table, that may go on
    for i, s in enumerate(secs):
        if i in done:
            continue
        named = shown(s.title) if s.title and not s.run_in else next((shown(x.title) for x in reversed(secs[:i]) if is_title(x)), "")
        first = PRICED.match(s.title) if is_title(s) else None
        if first and in_copper(first.group(2)) is not None:
            mine, stop = [i], end_of(secs, i)
            while stop < len(secs) and secs[stop].rank >= s.rank - 0.1 and secs[stop].rank <= s.rank + 0.1 and PRICED.match(secs[stop].title):
                mine.append(stop)
                stop = end_of(secs, stop)
            if len(mine) > 1:
                rows.append(_priced(secs, mine, stop, document))
                done.update(range(i, stop))
                before = None
                continue
        listed = priced_points(s)
        if listed:
            title, home = named or "Goods", home_of(secs, i)
            if re.fullmatch(r"descriptions?", title, re.I) and home:
                title = f"{home}: goods"
            rows.append({**row(title, "\n\n".join(p for _, p in listed), s.page, {"kind": listed[0][0]["kind"], "goods": [g for g, _ in listed]}, [], document),
                         "last": s.ends, "goods": len(listed), "home": home_of(secs, i)})
            before = None
        for table, lead in _tables(s.parts):
            if lead and before:
                before["group"] = lead
            head = _header(table)
            formed = None if head else by_form(table)
            if formed and before and is_title(s) and {"ac", "damage"} & set(formed[0]) != {"ac", "damage"} & set(before["cols"]):
                before = None                                # weapons, under a title of their own, do not go on a list of armour
            if head and _is_found(table, *head, s, named, [o.title for o in over(secs, i)]):
                before = None
                continue
            if head:
                cols, n = head
                goods, group = _from_table(table, cols, n + 1, f"{named} {s.title}", first_group(table[n][0], table[n + 1:]))
            elif before and before["row"] is None and s.page - before["page"] <= 1 and _goes_on(table, before["cols"]):
                # The heading stood alone at the end of a page or a column.
                cols, n = before["cols"], -1
                goods, group = _from_table(table, cols, 0, named, before["group"])
            elif before and before["row"] and s.page - before["page"] <= 1 and _goes_on(table, before["cols"]):
                cols = before["cols"]
                goods, before["group"] = _from_table(table, cols, 0, before["row"]["title"], before["group"])
                if goods:
                    old = before["row"]["record"]["goods"]
                    old += [g for g in goods if g["name"] not in {x["name"] for x in old}]
                    before["row"]["text"] += "\n\n" + markdown(table)
                    before["row"]["chars"], before["row"]["last"] = len(before["row"]["text"]), s.ends
                    before["page"] = s.ends
                continue
            elif formed and not _is_found(table, *formed, s, named, [o.title for o in over(secs, i)]):
                cols, n = formed
                goods, group = _from_table(table, cols, n + 1, f"{named} {s.title}")
                if goods and goods[0]["kind"] == "gear":
                    kind = "weapon" if "damage" in cols else "armor" if "ac" in cols else "gear"
                    goods = [{**g, "kind": kind} for g in goods]
            else:
                before = None
                continue
            if not goods or len(goods) < 2 and not any(g["costCp"] or g.get("damage") and g["kind"] == "weapon" for g in goods):
                before = {"cols": cols, "row": None, "page": s.ends, "group": group} if head and not goods and len(table) - n < 4 else None
                continue
            title = named or shown(table[max(n, 0)][0])
            if re.match(r"^(?:chapter|part)\b", title, re.I):
                title = shown(table[max(n, 0)][0])
            title = re.sub(r"^table\s+[\dA-Z]{1,3}(?:[.\u2013-]\d+)?\s*[:.\u2013-]\s*(?=\S)", "", title, flags=re.I)
            priced = any(g["cost"] for g in goods)
            made = {**row(title, markdown(table), s.page, {"kind": goods[0]["kind"], "goods": goods}, [] if priced else ["prices"], document), "last": s.ends, "goods": len(goods),
                    "home": home_of(secs, i)}
            rows.append(made)
            before = {"cols": cols, "row": made, "page": s.ends, "group": group}
    return _joined(rows), done


def _joined(rows):
    """One list that the text cuts in pieces ("Adventuring Gear", and what each piece of it does) is one."""
    out = []
    for r in rows:
        bare = re.sub(r"\W+(?:continued|cont[.'\u2019]d?)\W*$", "", r["title"], flags=re.I)
        goes_on = bare != r["title"] and any(x["title"] == bare for x in out)                 # "Reed Tools, continued" goes on "Reed Tools"
        if goes_on:
            r["title"] = r["record"]["name"] = bare
        old = next((x for x in out if x["title"] == r["title"] and r["page"] - x["last"] <= 2 and (goes_on or x.get("home") == r.get("home"))), None)
        if not old:
            out.append(r)
            continue
        have = {g["name"]: g for g in old["record"]["goods"]}
        for g in r["record"]["goods"]:
            if g["name"] in have:
                have[g["name"]].update({k: v for k, v in g.items() if v and not have[g["name"]].get(k)})
            else:
                old["record"]["goods"].append(g)
        old["text"] += "\n\n" + r["text"]
        old["last"] = max(old["last"], r["last"])
        old["missing"] = [m for m in old["missing"] if m in r["missing"]]
    # "Blades" in one shop and "Blades" in the next: each is named with the shop it stands in.
    homes = {}
    for r in out:
        homes.setdefault(r["title"], set()).add(r.get("home"))
    for r in out:
        home = r.pop("home", None)
        if home and len(homes[r["title"]]) > 1 and home != r["title"]:
            r["record"]["of"] = home
            r["title"] = r["record"]["name"] = f"{r['title']} ({home})"
            r["id"] = r["record"]["id"] = _slug(r["title"])
        r["goods"], r["chars"] = len(r["record"]["goods"]), len(r["text"])
    return out


def _goes_on(table, cols):
    """Rows of the same list, without its heading: names first, and what they cost or weigh or do."""
    good = [r for r in table if sum(bool(c.strip()) for c in r) > 1]
    fit = [r for r in good if abs(len(r) - len(cols)) <= 1 and any(PRICE.fullmatch(c.strip()) or DAMAGE.match(c.strip()) for c in r[1:]) and not NO_GOODS.match(r[0].strip())]
    return bool(good) and len(fit) >= 0.7 * len(good)


def _priced(secs, mine, stop, document):
    home = next(iter(over(secs, mine[0])), None)
    title = shown(home.title) if home else "Goods"
    goods, words = [], []
    for n, i in enumerate(mine):
        end = mine[n + 1] if n + 1 < len(mine) else stop
        name, cost = PRICED.match(secs[i].title).groups()
        parts = paragraphs(secs[i:end])
        text = text_of(parts)
        # "Ingested Poison" in slanted letters under the name.
        sort = re.match(r"^\W*((?:contact|ingested|inhaled|injury)(?: poison)?)\b", text, re.I)
        goods.append({"id": _slug(name), "name": shown(name), "kind": _kind(f"{title} {name}"), "category": sort.group(1).capitalize() if sort else None, "cost": cost.strip(), "costCp": in_copper(cost),
                      "text": text, **({"rollTables": rolls} if (rolls := dice_of([(shown(name), parts)])) else {})})
        words.append(f"**{shown(secs[i].title)}**\n\n{text}")
    text = "\n\n".join(words)
    last = max(secs[k].ends for k in range(mine[0], stop))
    return {**row(title, text, secs[mine[0]].page, {"kind": goods[0]["kind"], "goods": goods}, [], document), "last": last, "goods": len(goods)}
