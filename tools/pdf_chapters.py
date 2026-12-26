"""A book of whole classes: which titles are its subclasses, and whose they are.

pdf_layout.find_subclasses looks at each title and what stands under it. In a
book that prints whole classes this is not enough: a class's own features are
titles like the subclasses, and nothing over "The Lantern" says it is a
warlock's. But such a book has an order, and that tells them apart:

    a class     a chapter with hit dice and proficiencies in it
    its own     what stands before the first subclass, or in the table of levels
    a subclass  a title of the chapter with features under it, at the levels
                where the class says that its subclasses have them
    a list      what follows the subclasses: invocations, infusions, talents

The page of contents, or the PDF's own outline, is one more sign where a book
has one. Nothing rests on it alone, and a book without one is read as well.

    read_chapters(doc, secs, document)   {subclasses, classes, feats, rules, monsters, rest}, or None
    contents_of(doc)                     [{title, page, depth}]
    compare(contents, subclasses)        what the contents list against what was found
"""
from __future__ import annotations

import re
from collections import Counter
from difflib import SequenceMatcher

from pdf_layout import (GENERIC, JUNK, SHAPE, _edition, _flat, _tables, _with, features_of, markdown, record_of,
                        shown, NTH, ORDINALS)

HIT_DICE = re.compile(r"\bHit (?:Point )?(?:Dice|Die)\b\W{0,8}\d*\s?d\d+\s*(?:per|for each)\s+(?:(?!level)([\w' -]{2,24}?)\s+)?levels?\b"
                      r"|\bHit Points at (?:1st|first|level 1|higher)\b", re.I)
SKILLED = re.compile(r"\bSaving Throws?\b|\bSkills\b", re.I)
STAT = re.compile(r"\bArmor Class\b\W{0,6}\d", re.I)
STAT_PART = re.compile(r"^(?:(?:bonus |legendary |lair |mythic |villain |console )?actions?|reactions?|traits)\b", re.I)
STAT_LINE = re.compile(r"(?<=[^\n(]) (?=(?:Hit Points|Speed|Saving Throws|Skills|Damage (?:Vulnerabilities|Resistances|Immunities)|Condition Immunities|Senses|"
                       r"Languages|Challenge|Proficiency Bonus) [^a-z]*(?:[+\d]|[a-z]))(?<![a-z]\. )")
# Titles about the class, wherever they stand.
ABOUT = re.compile(r"^(?:creating|playing|building|becoming) an?\b|^quick build$|^multi-?class|^equipment$|^starting\b|^hit points?$|^proficienc|"
                   r"^spell ?casting$|^ability score (?:improvement|increase)$|\bspell list$|\bspells$|^class features?$", re.I)
FEATS = re.compile(r"^(?:new |general |origin |epic boon |epic |racial |species |weapon |fighting style |class |other |more )*feats$", re.I)
CONDITION = re.compile(r"^(?:restrictions?|prerequisites?|requirements?)\b", re.I)
# How a spell, or a magic item, begins under its name.
OWN_KIND = re.compile(r"[^.]{0,60}\b(?:cantrip|\d(?:st|nd|rd|th)[- ]level (?:abj|conj|div|ench|evoc|illu|necr|trans)\w+)|.{0,120}\bCasting Time\b"
                      r"|[^.]{0,60}\b(?:common|uncommon|rare|very rare|legendary|artifact)\b", re.I | re.S)
SMALL_WORDS = re.compile(r"\b(?:the|of|a|an|and)\b|&")


# --------------------------------------------------------------------------
# the page of contents
# --------------------------------------------------------------------------


def contents_of(doc) -> list[dict]:
    """The book's own list of its parts, from the PDF's outline or from the page of contents."""
    if len(doc.outline) > 3:
        return doc.outline
    out, stack = [], []
    for e in doc.contents:
        # Larger, or bold, or further to the left stands over what follows it.
        look = (e["size"], e["bold"], -e["x0"] + 1000 * int(e["col"]))
        while stack and not (stack[-1][0] > look[0] + 0.5 or (stack[-1][1] and not look[1])
                             or (stack[-1][1] == look[1] and int(stack[-1][3]) == int(e["col"]) and stack[-1][2] > look[2] + 3)):
            stack.pop()
        out.append({"title": e["title"], "page": e["page"], "depth": len(stack)})
        stack.append((*look, e["col"]))
    return out


def _core(name):
    return _flat(SMALL_WORDS.sub(" ", name.lower()))


def alike(a, b) -> float:
    """How near two names are. A book misspells its own in the contents."""
    x, y = _core(a), _core(b)
    if not x or not y:
        return 0.0
    if x == y:
        return 1.0
    # "Path of Ice" and "Path of Fire" share most of their letters, and nothing else.
    wa, wb = SMALL_WORDS.sub(" ", a.lower()).split(), SMALL_WORDS.sub(" ", b.lower()).split()
    if len(wa) == len(wb) and min(SequenceMatcher(None, p, q).ratio() for p, q in zip(wa, wb)) < 0.7:
        return 0.0
    r = SequenceMatcher(None, x, y).ratio()
    return r if r >= 0.84 else 0.0


def listed_under(contents, name):
    """What the contents list under the class of this name."""
    at = next((i for i, e in enumerate(contents) if alike(re.sub(r"^the\s+", "", e["title"], flags=re.I), name) >= 0.9), None)
    if at is None:
        return []
    out = []
    for e in contents[at + 1:]:
        if e["depth"] <= contents[at]["depth"]:
            break
        out.append(e)
    return out


# --------------------------------------------------------------------------
# chapters
# --------------------------------------------------------------------------


class Part:
    """A section with what the chapter road needs to know of it."""

    def __init__(self, sec, at):
        self.sec, self.at, self.title, self.rank = sec, at, sec.title, sec.rank
        self.inside = False              # of a stat block or a box: no title of the book


def _parts(secs):
    parts = [Part(s, i) for i, s in enumerate(secs)]
    titled = [p for p in parts if p.title]
    boxed = sum(1 for p in titled if p.sec.box) < 0.3 * len(titled)
    stat = None
    for p in parts:
        if p.title:
            if STAT.search(p.sec.text[:400]) or (boxed and p.sec.box and p.sec.rank > 0):
                p.inside, stat = True, p
            elif stat and (STAT_PART.match(p.title) or (p.sec.box and p.sec.box == stat.sec.box)):
                p.inside = True
            else:
                stat = None
        else:
            p.inside = True
        p.inside = p.inside or p.sec.run_in
    return parts


def _end(parts, i, rank=None):
    """Where what stands under a title ends: at the next one as large."""
    rank = parts[i].rank if rank is None else rank
    return next((j for j in range(i + 1, len(parts)) if not parts[j].inside and parts[j].rank >= rank - 0.1), len(parts))


def _chapters(parts):
    """[(first, end, name, body)] of every whole class."""
    bodies = []
    for i, p in enumerate(parts):
        m = HIT_DICE.search(p.sec.text)
        if m and not (bodies and i - bodies[-1][0] < 6) and any(SKILLED.search(x.sec.text) or SKILLED.search(x.title) for x in parts[i:i + 6]):
            word = next((x.group(1) for x in HIT_DICE.finditer(p.sec.text) if x.group(1)), None)
            bodies.append((i, word))
    out = []
    for n, (i, word) in enumerate(bodies):
        best, rank = None, 0
        for j in range(i, -1, -1):
            p = parts[j]
            if p.inside or p.rank <= rank + 0.1:
                continue
            if sum(1 for b, _ in bodies if j <= b < _end(parts, j)) > 1:
                break                            # it holds another class too
            best, rank = j, p.rank
        if best is None:
            continue
        # The title of a book of one class may say more than the class's name.
        title = shown(parts[best].title)
        name = title if not word or _flat(word) in (_flat(title), _flat(re.sub(r"^the\s+", "", title, flags=re.I))) else word.title()
        out.append((best, _end(parts, best), re.sub(r"^the\s+", "", name, flags=re.I), i))
    return out


def _named_in(sec):
    """The names in a table of levels, whatever stands over its columns."""
    out = set()
    for kind, rows in sec.parts:
        if kind != "table":
            continue
        for row in rows:
            if re.match(rf"^(?:{NTH}|\d{{1,2}})$", row[0].strip(), re.I):
                cell = next((c for c in row[1:] if len(re.findall(r"[A-Za-z]", c)) > 3), "")
                out.update(_flat(re.sub(r"\(.*?\)", "", n)) for n in cell.split(","))
    return out - {""}


def _levels_of(parts):
    """The levels at which the class says that its subclasses have features."""
    said = Counter()
    for p in parts:
        for kind, rows in p.sec.parts:
            if kind != "table":
                continue
            for row in rows:
                m = re.match(rf"^({NTH}|\d{{1,2}})\b", row[0].strip(), re.I)
                if m and any(re.search(r"(?:^|,\s*)(?!class)[\w' -]{3,40}\bfeatures?\b", c, re.I) for c in row[1:]):
                    said[_number(m.group(1))] += 1
        text = p.sec.prose
        m = re.search(rf"\bfeatures?\b[^.]{{0,60}}\b(?:at|when you reach)\s+((?:\W*(?:level|levels|and|again|then|at|{NTH}|\d{{1,2}})\b)+)", text, re.I)
        if m and re.search(r"\b(?:choose|choice|select|pick|commit|grants?)\b", text, re.I):
            for x in re.findall(rf"{NTH}|\d{{1,2}}", m.group(1), re.I):
                said[_number(x)] += 1
            said[p.sec.level] += bool(p.sec.level)
    return {n for n in said if n and 1 <= n <= 20}


def _number(raw):
    raw = raw.lower()
    return int(re.match(r"\d+", raw).group()) if raw[0].isdigit() else ORDINALS.index(raw) + 1


def _chapter(doc, parts, first, end, name, body, listed, document):
    """(subclasses, the class itself, its lists) of one chapter."""
    cls = name.lower()
    own = {}
    for p in parts[first:end]:
        found = _named_in(p.sec)
        if len(found) > len(own):
            own = found                          # the table of the class is the longest
    # "Font of Focus or Quiet Mind" is two names in the table, or one.
    def is_own(title):
        flat = _flat(re.sub(r"\(.*?\)", "", title))
        return flat in own or any(alike(title, t) >= 0.9 for t in own if t)

    kids_of = {}

    def kids(i):
        if i not in kids_of:
            stop = min(end, _end(parts, i))
            kids_of[i] = [p for p in parts[i + 1:stop] if not p.inside]
        return kids_of[i]

    def levels_under(i):
        return {p.sec.level for p in kids(i) if p.sec.level and not ABOUT.search(p.title)}

    known = SHAPE.get(cls)

    def is_listed(title):
        return any(alike(title, e["title"]) >= 0.84 for e in listed)

    def may_be(i):
        t = parts[i].title
        return not (parts[i].inside or i <= body or ABOUT.search(t) or JUNK.match(t) or GENERIC.match(re.sub(r"\(.*?\)", "", t).strip()) or is_own(t))

    expected = _levels_of(parts[first:end][:max(1, _own_end(parts, first, end, body, own))])
    strong = []
    under = {i: levels_under(i) for i in range(body + 1, end) if may_be(i)}
    for i, lv in under.items():
        fits = len(lv & expected) if expected else len(lv)
        # The subclasses of a class have their features at the same levels, whatever its table says.
        same = sum(1 for j, other in under.items() if abs(parts[i].rank - parts[j].rank) <= 0.1 and len(lv & other) >= 3)
        if fits >= 2 or same > 2 or (known and re.search(known, parts[i].title, re.I) and lv) or (lv and fits and is_listed(parts[i].title)):
            strong.append(i)
    if not strong and expected:
        # All of them may be titles just like their features: a name with no level, then the levels in a row.
        rows = [i for i in under if not parts[i].sec.level and _same_size(parts, i, end, parts[i].rank, may_be, levels_under, expected)]
        if len(rows) > 1 or any(is_listed(parts[i].title) or (known and re.search(known, parts[i].title, re.I)) for i in rows):
            strong = rows
    # One that holds others is the title over them.
    strong = [i for i in strong if not any(i < j < _end(parts, i) for j in strong)]
    if strong:
        rank = Counter(round(parts[i].rank, 1) for i in strong).most_common(1)[0][0]
        strong = [i for i in strong if abs(parts[i].rank - rank) <= 0.1]
    heads, extra = {}, {}
    if strong:
        over = {}                                # the larger title each stands under
        last = None
        for i in range(first, end):
            if not parts[i].inside and parts[i].rank > rank + 0.1:
                last = i
            over[i] = last
        home = Counter(over[i] for i in strong).most_common(1)[0][0]
        now = None
        zone = min(i for i in strong if over[i] == home)
        # A subclass whose features are titles like its own may be the first of all.
        for i in range(body + 1, end):
            p = parts[i]
            if p.inside:
                continue
            if p.rank > rank + 0.1:
                now = None
                continue
            if abs(p.rank - rank) > 0.1 or over[i] != home:
                continue
            row = _same_size(parts, i, end, rank, may_be, levels_under, expected)
            if may_be(i) and not p.sec.level and (row and (i > zone or is_listed(p.title) or (known and re.search(known, p.title, re.I)))):
                now = i
                heads[i] = set()
                continue
            if i in strong or (i > zone and may_be(i) and levels_under(i) & (expected or levels_under(i))) or (
                    i > zone and may_be(i) and is_listed(p.title) and kids(i)):
                now = i
                heads[i] = set()
            elif now is not None:
                heads[now].add(i)                # a feature, or a list, of the one before
    # The level a subclass of this class begins at.
    have = [lv for lv in (levels_under(i) or {parts[j].sec.level for j in heads[i]} - {None} for i in heads) if lv]
    begins = Counter(map(min, have)).most_common(1)[0][0] if have else 3
    usual = sorted(n for n, times in Counter(n for lv in have for n in lv).items() if times > 0.5 * len(have) and n >= begins)
    subs = []
    for i, more in heads.items():
        stop = min([end, *(j for j in range(i + 1, end) if not parts[j].inside and parts[j].rank >= rank - 0.1 and j not in more)])
        subs.append(_subclass(doc, parts, i, stop, more, cls, document, begins, usual))
    starts = min(heads) if heads else end
    cut = starts
    while cut - 1 > body and not parts[cut - 1].inside and heads and parts[cut - 1].rank > rank + 0.1:
        cut -= 1                                 # "The Oaths", over the first of them
    ends = {i: min([end, *(j for j in range(i + 1, end) if not parts[j].inside and parts[j].rank >= rank - 0.1)]) for i in heads}
    lists, i = [], cut
    while heads and i < end:
        inside_sub = next((k for k in heads if k <= i < max([ends[k], *(_end(parts, m) for m in heads[k])])), None)
        if inside_sub is not None or parts[i].inside or parts[i].rank <= rank + 0.1:
            i += 1
            continue
        stop = min(end, _end(parts, i))
        if not any(i < h < stop for h in heads):
            lists.extend(_list(parts, i, stop, name))
        i += 1
    text = "\n\n".join("\n".join(x for x in (p.title, p.sec.text) if x) for p in parts[first:cut])
    return subs, {"title": name, "text": text, "page": parts[first].sec.page, "chars": len(text)}, lists


def _own_end(parts, first, end, body, own):
    """How many parts of a chapter are surely the class's own: up to the last title its table names."""
    last = body
    for i in range(body, end):
        if not parts[i].inside and _flat(parts[i].title) in own:
            last = i
    return last - first + 1


def _same_size(parts, i, end, rank, may_be, levels_under, expected):
    """Do features follow this title that are titles just like it, with nothing under them?"""
    seen = []
    for j in range(i + 1, end):
        p = parts[j]
        if p.inside:
            continue
        if p.rank < rank - 0.1:
            if not seen:
                return False
            continue
        if p.rank > rank + 0.1 or not p.sec.level or levels_under(j):
            break
        seen.append(p.sec.level)
    return len(set(seen)) >= 2 and (not expected or len(set(seen) & expected) >= 2)


def _add(built, p):
    """What stands under a feature in a smaller title is part of its text."""
    s = p.sec
    if not s.title:
        built["parts"].extend(s.parts)
    elif s.parts and s.parts[0][0] == "p":
        built["parts"] += [("p", f"**{s.title}.** {s.parts[0][1]}"), *s.parts[1:]]
    else:
        built["parts"] += [("p", f"**{s.title}.**"), *s.parts]


def _subclass(doc, parts, i, stop, more, cls, document, begins=3, usual=()):
    head = parts[i].sec
    mine = parts[i + 1:stop]
    ranks = [p.rank for p in mine if not p.inside and p.at not in more]
    top = max(ranks, default=0)
    # One title for all of its levels, and the later ones only over the lists below it.
    levels = {p.sec.level for p in mine if p.sec.level and not p.inside and (p.at in more or p.rank >= top - 0.1)}
    lower = {p.at for p in mine if not p.inside and p.sec.level and p.sec.level > max(levels, default=20) and p.sec.prose} if len(levels) == 1 else set()
    built, before, spells = [], {"parts": []}, {}
    for p in mine:
        for k, v in _tables(p.sec)[1].items():
            spells.setdefault(k, []).extend(x for x in v if x not in spells.get(k, []))
        if not p.inside and (p.at in more or p.at in lower or p.rank >= top - 0.1) and not JUNK.match(p.title):
            if CONDITION.match(p.title) and not p.sec.level:
                _add(before, p)
                continue
            built.append({"sec": p.sec, "title": shown(p.title), "parts": list(p.sec.parts), "level": p.sec.level, "guess": not p.sec.level})
        else:
            _add(built[-1] if built else before, p)
    # A list with no level of its own ("Arrow Tricks") has that of the feature that speaks of it.
    for n, b in enumerate(built):
        if not b["level"]:
            word = re.sub(r"\s+(?:options?|list|effects?)$", "", b["title"], flags=re.I)
            said = [x["level"] for x in built[:n] if x["level"] and not x["guess"] and (
                _flat(word) == _flat(x["title"]) or re.search(rf"\b{re.escape(b['title'])}\b", " ".join(t for k, t in x["parts"] if k == "p")))]
            if said:
                b["level"] = min(said)
    # Not one level after the first is printed: the last features stand at the levels its sisters have them.
    later = [n for n in usual if n > begins]
    tail = built[-len(later):] if later else []
    if tail and len(built) > len(later) and not any(b["level"] and b["level"] > begins for b in built) and not any(b["level"] for b in tail):
        for b, n in zip(tail, later):
            b["level"] = n
    now = begins
    for b in built:
        now = b["level"] = b["level"] or now
    feats = features_of(built, begins)
    feats.sort(key=lambda f: f["level"])
    pages = [head.page, max([head.ends, *(max(p.sec.ends, p.sec.page) for p in mine)])]
    lede = [t if k == "p" else markdown(t) for k, t in [*head.parts, *before["parts"]]]
    spells = {k: v for k, v in spells.items() if v}
    return record_of(doc, document, shown(head.title), cls, "chapter", feats, lede, pages, spells or None, "anchor",
                     _edition([_with(b) for b in built]), next(iter(head.kinds), ""))


def _list(parts, i, stop, name):
    """Invocations, infusions, talents: each its own small rule of the class."""
    kids = [p for p in parts[i + 1:stop] if not p.inside]
    # The spells and the treasure of a class are not options of it: they are found by their own signs.
    if len(kids) < 3 or sum(1 for p in kids if OWN_KIND.match(p.sec.text)) > 0.5 * len(kids):
        return []
    top = max(p.rank for p in kids)
    return [{**x, "of": shown(parts[i].title), "class": name.lower()} for x in _leaves(parts[i + 1:stop], top)]


def _leaves(parts, top):
    out = []
    for p in parts:
        if not p.inside and p.rank >= top - 0.1:
            out.append({"sec": p.sec, "title": shown(p.title), "parts": list(p.sec.parts)})
        elif out:
            _add(out[-1], p)
    made = []
    for x in out:
        text = "\n\n".join(t if k == "p" else markdown(t) for k, t in x["parts"]).strip()
        made.append({"title": x["title"], "text": text, "page": x["sec"].page, "chars": len(text)})
    return made


def _feats(parts, i):
    """Every feat under a title "Feats", with those under "Racial Feats" within it."""
    stop = _end(parts, i)
    # A second list of the same size follows ("Racial Feats" after "Feats").
    kids = [p for p in parts[i + 1:stop] if not p.inside and not FEATS.match(p.title)]
    if len(kids) < 3:
        return [], stop
    top = Counter(p.rank for p in kids).most_common(1)[0][0]
    inner = [p for p in parts[i + 1:stop] if p.inside or not FEATS.match(p.title)]
    return [f for f in _leaves(inner, top) if f["text"]], stop


def _stat_blocks(parts):
    """The creatures that stand among the features, each to its last action."""
    out = []
    for i, p in enumerate(parts):
        if p.title and p.inside and STAT.search(p.sec.text[:400]):
            text = [_said(p.sec)]
            for q in parts[i + 1:]:
                if not q.inside or not q.title or STAT.search(q.sec.text[:400]):
                    break
                text.append(f"{q.title}. {_said(q.sec)}" if q.sec.run_in else f"{q.title}\n{_said(q.sec)}")
            text = "\n".join(text)
            out.append({"title": shown(p.title), "text": text, "page": p.sec.page, "chars": len(text)})
    return out


def _said(sec):
    """The words of a stat block, each of its labels on a line of its own."""
    return STAT_LINE.sub("\n", "\n".join(t if k == "p" else "\n".join(" ".join(c for c in row if c) for row in t) for k, t in sec.parts)).replace("**", "")


def read_chapters(doc, secs, document) -> dict | None:
    """What a book of whole classes holds, or None when it is none."""
    parts = _parts(secs)
    chapters = _chapters(parts)
    if not chapters:
        return None
    contents = contents_of(doc) if doc.use_contents else []
    out = {"subclasses": [], "classes": [], "feats": [], "rules": [], "monsters": _stat_blocks(parts)}
    taken = set()
    for first, end, name, body in chapters:
        subs, whole, lists = _chapter(doc, parts, first, end, name, body, listed_under(contents, name), document)
        if not subs and len(chapters) == 1:
            return None                          # a class by itself, or something else that has hit dice
        out["subclasses"] += subs
        out["classes"].append(whole)
        out["rules"] += lists
        taken.update(range(first, end))
    i = 0
    while i < len(parts):
        if i not in taken and not parts[i].inside and FEATS.match(parts[i].title):
            feats, stop = _feats(parts, i)
            if feats:
                out["feats"] += feats
                taken.update(range(i, stop))
                i = stop
                continue
        i += 1
    # The titles that are spoken for: what the words alone make of them is not a second thing.
    out["titles"] = {_flat(p.title) for i, p in enumerate(parts) if i in taken and p.title and not p.inside and not OWN_KIND.match(p.sec.text)}
    out["rest"] = [s for i, s in enumerate(secs) if i not in taken]
    return out


def compare(contents, subclasses, classes=(), own=()) -> dict | None:
    """What the book's contents list against what was found: {listed, same, missed, extra, other}.

    `classes` are the names of the whole classes found, `own` the flat titles that
    are known to be something else (a feature, a talent). None for a book that
    lists nothing to compare with."""
    names = {*SHAPE, *(c.lower() for c in classes)}
    over, rows = [], []                          # the titles over each line of the contents
    for i, e in enumerate(contents):
        over = over[:e["depth"]]
        cls = next((n for t in reversed(over) for n in names if t and alike(re.sub(r"^the\s+", "", t, flags=re.I), n) >= 0.9), None)
        rows.append({"name": e["title"], "page": e["page"], "class": cls, "depth": e["depth"], "at": i, "is": None})
        over += [""] * (e["depth"] - len(over)) + [e["title"]]
    free = list(range(len(subclasses)))
    for near in (1.0, 0.84):                     # the names that are the same first, then the misspelled
        for same_class in (True, False):
            for r in rows:
                if r["is"] is None:
                    fit = [(alike(r["name"], subclasses[k]["name"]), -k) for k in free if not same_class or r["class"] == subclasses[k]["class"]]
                    best = max(fit, default=(0, 0))
                    if best[0] >= near:
                        r["is"] = -best[1]
                        free.remove(r["is"])
    hits = [r for r in rows if r["is"] is not None]
    if not hits and not any(r["class"] for r in rows):
        return None
    depths = {}
    for r in hits:
        depths.setdefault(r["class"], set()).add(r["depth"])
    usual = {d for ds in depths.values() for d in ds}
    missed = []
    for i, r in enumerate(rows):
        if r["is"] is not None or not r["class"] or r["depth"] not in (depths.get(r["class"]) or usual or {r["depth"]}):
            continue
        t = r["name"]
        if ABOUT.search(t) or FEATS.match(t) or JUNK.match(t) or GENERIC.match(t) or _flat(t) in own or any(alike(t, n) >= 0.9 for n in names):
            continue
        inside = [x for x in rows[i + 1:next((j for j in range(i + 1, len(rows)) if rows[j]["depth"] <= r["depth"]), len(rows))]]
        if not any(x["is"] is not None for x in inside):
            missed.append(r)
    def found(k):
        s = subclasses[k]
        return {"name": s["name"], "class": s["class"], "page": s["pages"][0]}
    return {"listed": len(hits) + len(missed), "same": sum(1 for r in hits if r["class"] in (None, subclasses[r["is"]]["class"])),
            "missed": [{k: r[k] for k in ("name", "class", "page")} for r in missed],
            "extra": [found(k) for k in free],
            "other": [{**found(r["is"]), "listed": r["class"]} for r in hits if r["class"] not in (None, subclasses[r["is"]]["class"])]}
