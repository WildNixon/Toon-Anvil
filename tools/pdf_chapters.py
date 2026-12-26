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

import copy
import re
from collections import Counter
from difflib import SequenceMatcher

from pdf_layout import (ANY_CLASS, dice_of, find_subclasses, GENERIC, JUNK, SHAPE, _edition, _flat, _tables, _with, features_of, markdown, record_of,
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
                   r"^spell ?casting$|^ability score (?:improvement|increase)$|\bspell list$|\bspells$|\bclass features?$|\bsubclass(?:es)?$", re.I)
FEATS = re.compile(r"^(?:new |general |origin |epic boon |epic |racial |species |weapon |fighting style |class |other |more |magic |martial |technical |combat |character |player )*(?:feats|talents)$", re.I)
# A title over things to choose from, each with a name of its own.
LISTS = re.compile(r"\b(?:talents|invocations|infusions|maneuvers|metamagic|options|rites|mutagens|tricks|techniques|formulas|runes|gadgets|secrets|curses)$", re.I)
CONDITION = re.compile(r"^(?:restrictions?|prerequisites?|requirements?)\b", re.I)
# "Base Trick, Prerequisite: 3rd level": the kind of the entry may stand before what it asks.
ASKS = re.compile(r"^(?:[A-Z][\w' -]{2,30}[,;.]\s+)?(?:restrictions?|prerequisites?|requirements?)\s*:", re.I)
# "Reed Walker Subclass" is the name of one; "Subclasses" and "Sage Subclass" are titles over them.
ONE_OF = re.compile(r"^(?P<name>\S.*?)\s+sub-?class$", re.I)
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


def _one_of(title, cls=""):
    """The name in "Reed Walker Subclass", or None for a title that says no name."""
    m = ONE_OF.match(re.sub(r"\(.*?\)", "", title).strip(" :"))
    if not m or GENERIC.match(m.group("name")) or GENERIC.match(title.strip()) or re.match(r"(?:an?|the|your|each|every|this|that|no|choos\w+|new)$", m.group("name"), re.I):
        return None
    return None if cls and alike(re.sub(r"^the\s+", "", m.group("name"), flags=re.I), cls) >= 0.9 else m.group("name")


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
        self.stat = None                 # the title of the stat block it is of
        self.note = False                # a box beside the text
        self.caption = False             # the title of a table


def _parts(secs):
    parts = [Part(s, i) for i, s in enumerate(secs)]
    titled = [p for p in parts if p.title]
    boxed = sum(1 for p in titled if p.sec.box) < 0.3 * len(titled)
    stat = None
    for p in parts:
        if p.title:
            if STAT.search(p.sec.text[:400]):
                p.inside, stat = True, p
            elif stat and (STAT_PART.match(p.title) or p.sec.box and p.sec.box == stat.sec.box or p.sec.run_in and p.sec.box == stat.sec.box):
                p.inside = True
            else:
                stat = None
                p.inside = p.note = bool(boxed and p.sec.box and p.sec.rank > 0)
            p.stat = stat
        else:
            p.inside = True
        p.inside = p.inside or p.sec.run_in
    return parts


def _of_a_table(sec):
    """Nothing under this title but a table, and at most a line that says what its columns are."""
    kinds = [k for k, _ in sec.parts]
    return "table" in kinds and all(k == "table" or k == "p" and len(t) < 60 for k, t in sec.parts) and kinds.count("p") < 2


def _end(parts, i, rank=None):
    """Where what stands under a title ends: at the next one as large."""
    rank = parts[i].rank if rank is None else rank
    return next((j for j in range(i + 1, len(parts)) if not parts[j].inside and parts[j].rank >= rank - 0.1), len(parts))


# "Classes" over the one class of a book is the chapter's title, and no class.
OVER_ALL = re.compile(r"^(?:(?:chapter|part)\s+\w+\s*[:.\u2013\u2014-]?\s*)?(?:the\s+)?(?:(?:new|base|core|character|player|homebrew)\s+)*class(?:es)?(?:\s+options?)?$", re.I)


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
            if best is not None and OVER_ALL.match(p.title.strip(" :")):
                break
            best, rank = j, p.rank
        if best is None:
            continue
        # The title of a book of one class may say more than the class's name.
        title = shown(parts[best].title)
        # "Lords of the Marsh: The Reed Knight": the class is what its own words call it.
        last = re.sub(r"^the\s+", "", title.split(": ")[-1], flags=re.I)
        if ": " in title and re.search(rf"\b{re.escape(last)} levels?\b|\b[Aa]n? {re.escape(last)}\b", " ".join(x.sec.text for x in parts[best:i + 12]), re.I):
            title = last
        own = _own_title(parts, best, i)
        name = shown(own.title) if own else title if not word or _flat(word) in (_flat(title), _flat(re.sub(r"^the\s+", "", title, flags=re.I))) else word.title()
        out.append((best, _end(parts, best), re.sub(r"^the\s+", "", name, flags=re.I), i))
    # "Subclasses", and a list of things to choose that the class speaks of, may be titles as large as the class's own, right after it.
    # In a book of several classes a bare "Subclasses" holds those of all of them, and is brought home part by part.
    starts = {i for _, i in bodies}
    for n, (first, end, name, body) in enumerate(out):
        while end < len(parts) and not parts[end].inside and abs(parts[end].rank - parts[first].rank) <= 0.1:
            stop = _end(parts, end)
            kids = [p for p in parts[end + 1:stop] if not p.inside]
            top = max((p.rank for p in kids), default=0)
            title = re.sub(rf"^(?:the\s+)?(?:{re.escape(name)}(?:'s)?\s+)?", "", parts[end].title.strip(" :"), flags=re.I)
            if starts & set(range(end, stop)) or not kids or FEATS.match(parts[end].title.strip(" :")) or not (
                    re.fullmatch(r"sub-?class(?:es)?(?:\s+options?)?", title, re.I) and len(kids) > 2 and (len(out) == 1 or title != parts[end].title.strip(" :"))
                    or _asked([p for p in kids if p.rank >= top - 0.1]) and _spoken_of(parts[end].title, parts[first:end], name)):
                break
            end = stop
        out[n] = (first, end, name, body)
    return out


def _own_title(parts, first, body):
    """The title that is the class's name for certain: the class says "As a lamplighter, you gain the following class features".

    A book of one class may stand under a longer title, and a hit die copied from another class names that one."""
    said = re.search(r"\bAs an? ([\w' -]{3,30}?), you (?:gain|get|have) the following\b(?! (?:racial|species|ancestry|lineage|\w+ traits|traits))", " ".join(p.sec.text for p in parts[first:body + 6]), re.I)
    return said and next((p for p in parts[first:body + 1] if not p.inside and _flat(re.sub(r"^the\s+", "", p.title, flags=re.I)) == _flat(said.group(1))), None)


def _is_class(parts):
    """Hit dice and skills may be a companion's. A class has a table of levels, or says what its heroes begin with."""
    return any(len(_named_in(p.sec)) > 4 for p in parts) or any(
        re.search(r"\bHit Points at (?:1st|first|level 1|higher)\b|\bProficiencies\b|\bStarting Equipment\b", f"{p.title} {p.sec.text}", re.I) and not p.stat for p in parts)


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
    # The titles of tables may be set larger than the titles they stand among. They are no titles of the class for that.
    # Such a title stands out of the smaller one before it, and all titles of its size are titles of tables.
    sized, before = {}, None
    for p in parts[body + 1:end]:
        if not p.inside and p.rank < parts[first].rank - 0.1:
            sized.setdefault(round(p.rank, 1), []).append((p, before))
        before = p if not p.inside else before
    for mine in sized.values():
        if all(_of_a_table(p.sec) and last is not None and p.rank > last.rank + 0.1 for p, last in mine):
            for p, _ in mine:
                p.inside = p.caption = True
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

    def entries(i):
        """The titles right under this one, without what stands under them."""
        return [p for p in kids(i) if p.rank >= max(q.rank for q in kids(i)) - 0.1]

    known = SHAPE.get(cls)

    def is_listed(title):
        return any(alike(title, e["title"]) >= 0.84 for e in listed)

    def may_be(i):
        t = parts[i].title
        return not (parts[i].inside or i <= body or ABOUT.search(t) and not _one_of(t, cls) or JUNK.match(t) or GENERIC.match(re.sub(r"\(.*?\)", "", t).strip()) or is_own(t))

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
    heads, more_lists = {}, []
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
            elif now is not None and LISTS.search(p.title) and (not p.sec.level or is_own(p.title)) and _to_choose(entries(i)) \
                    and (_spoken_of(p.title, parts[first:min(heads)], name) or _conditions(entries(i))):
                now = None                       # "Eldritch Invocations", as large as a patron's name
                more_lists.append(i)
            elif now is not None:
                heads[now].add(i)                # a feature, or a list, of the one before
    # The level a subclass of this class begins at.
    have = [lv for lv in (levels_under(i) or {parts[j].sec.level for j in heads[i]} - {None} for i in heads) if lv]
    begins = Counter(map(min, have)).most_common(1)[0][0] if have else 3
    usual = sorted(n for n, times in Counter(n for lv in have for n in lv).items() if times > 0.5 * len(have) and n >= begins)
    subs = []
    for i, more in heads.items():
        stop = min([end, *(j for j in range(i + 1, end) if not parts[j].inside and parts[j].rank >= rank - 0.1 and j not in more)])
        subs.append(_subclass(doc, parts, i, stop, more, cls, document, begins, usual, expected))
    starts = min(heads) if heads else end
    cut = starts
    while cut - 1 > body and not parts[cut - 1].inside and heads and parts[cut - 1].rank > rank + 0.1:
        cut -= 1                                 # "The Oaths", over the first of them
    ends = {i: min([end, *(j for j in range(i + 1, end) if not parts[j].inside and parts[j].rank >= rank - 0.1)]) for i in heads}
    lists, feats, i, others, free, after = [], [], cut, [], set(), []
    while heads and i < end:
        inside_sub = next((k for k in heads if k <= i < max([ends[k], *(_end(parts, m) for m in heads[k])])), None)
        if inside_sub is not None or parts[i].inside or parts[i].rank <= rank + 0.1 and i not in more_lists:
            i += 1
            continue
        stop = min(end, _end(parts, i))
        if i > starts and not any(i < h < stop for h in heads):
            asked = _asked(entries(i)) and _spoken_of(parts[i].title, parts[first:starts], name)
            found = [] if asked or LISTS.search(parts[i].title) else _by_looks(doc, document, [p.sec for p in parts[i:stop]])
            if found:                            # subclasses for other classes, after the class
                others.extend(found)
            elif FEATS.match(parts[i].title):
                feats.extend(_feats(parts, i)[0])
            elif i in more_lists or _spoken_of(parts[i].title, parts[first:starts], name):
                mine = _list(parts, i, stop, name)
                lists.extend(mine)
                if mine:                         # what is said of the whole list is the class's
                    lead = next((p.at for p in parts[i + 1:stop] if not p.inside), stop)
                    after.extend(x for x in (parts[i].title, *(p.sec.text for p in parts[i:lead])) if x)
                else:                            # a thing or a spell at the end of the class is found by its own signs
                    free.update(p.at for p in parts[i + 1:stop] if p.title and OWN_KIND.match(p.sec.text))
            else:
                free.update(range(i, stop))      # rules of their own
                stop = i + 1                     # and perhaps feats within them
            i = stop
            continue
        i += 1
    text = "\n\n".join(["\n".join(x for x in (p.sec.printed or p.title, p.sec.text) if x) for p in parts[first:starts]] + after)
    return subs + others, {"title": name, "text": text, "page": parts[first].sec.page, "chars": len(text), "secs": [p.sec for p in parts[first:starts]]}, lists, feats, free


def _by_looks(doc, document, secs):
    """What pdf_layout makes of these sections, on copies: it joins them as it goes."""
    mine = [copy.copy(s) for s in secs]
    for s in mine:
        s.parts, s.kinds = list(s.parts), list(s.kinds)
    return find_subclasses(doc, document, mine)[0]


def _conditions(entries):
    """Do most of these ask something of the one who takes them?"""
    return sum(1 for p in entries if ASKS.match(p.sec.text.strip("* ")) or CONDITION.match(p.sec.text.strip("* "))) > 0.5 * len(entries)


def _asked(entries):
    """Three things or more, of which some ask something of the one who takes them: no subclass has such features."""
    return len(entries) > 2 and sum(1 for p in entries if ASKS.match(p.sec.text.strip("* "))) >= max(2, 0.25 * len(entries))


def _to_choose(entries):
    """Three things or more, and no levels at which they come by themselves."""
    return len(entries) > 2 and (_conditions(entries) or not any(p.sec.level for p in entries))


def _spoken_of(title, own, name):
    """Does the class itself speak of this list, or the list of the class?"""
    pieces = [t for t in re.split(r"\s*(?:&|,|\band\b)\s*", re.sub(r"\(.*?\)", "", title)) if t.strip()]
    if len(pieces) > 1:                          # "Wick Tricks & Refinements": the class may speak of either
        return any(_spoken_of(t, own, name) for t in pieces)
    word = re.sub(r"s$", "", re.sub(r"\(.*?\)", "", title).strip(), flags=re.I)
    if any(re.search(rf"\b{re.escape(w)}", title, re.I) for w in name.split() if len(w) > 3):
        return True
    last = re.sub(r"(?:ies|s)$", "", word.split()[-1], flags=re.I) if word else ""
    text = " ".join(f"{p.title} {p.sec.text}" for p in own)
    return bool(word) and bool(re.search(rf"\b{re.escape(word)}", text, re.I) or len(last) > 4 and re.search(rf"\b{re.escape(last)}", text, re.I))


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
    elif s.parts and s.parts[0][0] == "p" and not s.parts[0][1].startswith("- "):
        built["parts"] += [("p", f"**{s.printed.strip(' .:')}.** {s.parts[0][1]}"), *s.parts[1:]]
    else:
        built["parts"] += [("p", f"**{s.printed.strip(' .:')}.**"), *s.parts]


def _subclass(doc, parts, i, stop, more, cls, document, begins=3, usual=(), expected=()):
    head = parts[i].sec
    mine = parts[i + 1:stop]
    ranks = [p.rank for p in mine if not p.inside and p.at not in more]
    top = max(ranks, default=0)
    # One title for all of its levels, and the later ones only over the lists below it.
    levels = {p.sec.level for p in mine if p.sec.level and not p.inside and (p.at in more or p.rank >= top - 0.1)}
    lower = {p.at for p in mine if not p.inside and p.sec.level and p.sec.level > max(levels, default=20) and p.sec.prose} if len(levels) == 1 else set()
    def words(b):
        return " ".join(t for k, t in b["parts"] if k == "p")

    def calls(title, among, loose=True):
        """The features with this name, or else those that speak of it, the likeliest first."""
        stem = re.sub(r"\s+(?:options?|list|effects?|table)$", "", title, flags=re.I)
        name, how = re.escape(stem), re.I if " " in stem else 0
        tests = (lambda b: _flat(b["title"]) in (_flat(title), _flat(stem)),
                 lambda b: re.search(rf"\b{name}\b(?=[^.]{{0,20}}\b(?:stat|list|table|below)\b)", words(b), how),
                 lambda b: re.search(rf"\b{name}\b", words(b), how), lambda b: _flat(title) in _flat(b["title"]) or _flat(b["title"]) in _flat(title))
        for test in tests:
            hits = [b for b in among if test(b)]
            if hits:
                return hits
            if test is tests[2] and not loose:
                break
        return []

    built, before, spells = [], {"parts": []}, {}
    blocks, notes, tables = [], [], []
    for p in mine:
        for k, v in _tables(p.sec)[1].items():
            spells.setdefault(k, []).extend(x for x in v if x not in spells.get(k, []))
        if p.stat:                               # it goes to the feature that calls it, and not to the one it happens to follow
            if not blocks or blocks[-1][0] is not p.stat:
                blocks.append((p.stat, {"parts": []}))
            _add(blocks[-1][1], p)
            if p is p.stat:
                blocks[-1][1]["parts"] = [(k, STAT_LINE.sub("\n\n", t) if k == "p" else t) for k, t in blocks[-1][1]["parts"]]
        elif p.note:
            notes.append({"name": shown(p.title), "text": p.sec.text})
        elif not p.inside and (p.at in more or p.at in lower or p.rank >= top - 0.1) and not JUNK.match(p.title):
            if CONDITION.match(p.title) and not p.sec.level:
                _add(before, p)
                continue
            title = shown(p.title)
            built.append({"sec": p.sec, "title": f"{title}... (cut off on the page)" if p.sec.cut else title, "parts": list(p.sec.parts),
                          "level": p.sec.level, "guess": not p.sec.level})
        elif p.title and not p.inside and re.search(r"\bspells$", p.title, re.I) and _tables(p.sec)[1] \
                and not (built and re.search(r"\bspell", f"{built[-1]['title']} {words(built[-1])}", re.I)):
            # "Kiln Spells" over a table is a part of its own, however small its title.
            built.append({"sec": p.sec, "title": shown(p.title), "parts": list(p.sec.parts), "level": min(map(int, _tables(p.sec)[1])), "guess": False})
        elif p.title and not p.inside and p.sec.parts and all(k == "table" for k, _ in p.sec.parts) and built:
            tables.append((p, built[-1]))
        else:
            _add(built[-1] if built else before, p)
    for p, last in tables:                       # a table with its own small title is of the feature that speaks of it
        _add(next(iter(calls(shown(p.title), built, loose=False)), last), p)

    # A title with nothing but a die's table under it is the table of the feature that names it, or of the introduction.
    for b in [b for b in built if not b["level"] and len(words(b)) < 400 and dice_of([("", b["parts"])])]:
        others = [x for x in built if x is not b]
        home = next(iter(calls(b["title"], others)), None) or (before if not any(x["level"] for x in built[:built.index(b)]) and others else None)
        if home:
            _add(home, Part(b["sec"], 0))
            built = others
    home = None
    for head_of, block in blocks:                # four beasts, and the text names the first: they stay together
        home = next(iter(calls(shown(head_of.title), built)), None) or home
        if home:
            home["parts"] += block["parts"]
        else:
            notes.append({"name": shown(head_of.title), "text": "\n\n".join(t if k == "p" else markdown(t) for k, t in block["parts"])})

    # Not one level after the first is printed: the last features stand at the levels its sisters have them.
    later = [n for n in usual if n > begins]
    tail = built[-len(later):] if later else []
    if tail and len(built) > len(later) and not any(b["level"] and b["level"] > begins for b in built) and not any(b["level"] for b in tail):
        for b, n in zip(tail, later):
            b["level"] = n
    now, printed = begins, False
    for n, b in enumerate(built):
        if not b["level"]:
            # "At 5th, you learn it": the number is there, and the word is not.
            m = re.match(r"\W*(?:(?:starting|beginning) )?(?:at|from) (\d{1,2})(?:st|nd|rd|th)?\b(?! (?:feet|or))", words(b), re.I)
            home = min(calls(b["title"], built[:n], loose=False), key=lambda x: x["level"], default=None)
            spare = [x for x in usual if x > now and x not in {y["level"] for y in built}]
            after = next((x["level"] for x in built[n + 1:] if x["level"]), 21)
            if m and int(m.group(1)) in {*usual, *expected}:
                b["level"] = int(m.group(1))
            elif home and home["level"]:
                b["level"] = home["level"]       # a list ("Arrow Tricks") has that of the feature that speaks of it
                continue
            elif printed and now > begins and spare and spare[0] < after and len(words(b)) > 80 and not re.match(r"(?:optional|variant|alternat)", b["title"], re.I) and re.search(r"\byou can\b", words(b)):
                b["level"] = spare[0]            # its sisters have a feature there, and this one is named nowhere else
        else:
            printed = True
        now = b["level"] = b["level"] or now
    feats = features_of(built, begins)
    feats.sort(key=lambda f: f["level"])
    pages = [head.page, max([head.ends, *(max(p.sec.ends, p.sec.page) for p in mine)])]
    lede = [t if k == "p" else markdown(t) for k, t in [*head.parts, *before["parts"]]]
    spells = {k: v for k, v in spells.items() if v}
    return record_of(doc, document, shown(_one_of(head.title, cls) or head.title), cls, "chapter", feats, lede, pages, spells or None, "anchor",
                     _edition([_with(b) for b in built]), next(iter(head.kinds), ""),
                     dice_of([(shown(head.title), before["parts"] + head.parts), *((b["title"], b["parts"]) for b in built)]), notes)


def _list(parts, i, stop, name):
    """Invocations, infusions, talents: each its own small rule of the class."""
    kids = [p for p in parts[i + 1:stop] if not p.inside]
    # The spells and the treasure of a class are not options of it: they are found by their own signs.
    if len(kids) < 3 or sum(1 for p in kids if OWN_KIND.match(p.sec.text)) > 0.5 * len(kids):
        return []
    top = max(p.rank for p in kids)
    out = []
    for p, x in zip([p for p in parts[i + 1:stop] if not p.inside and p.rank >= top - 0.1], _leaves(parts[i + 1:stop], top)):
        within = [q for q in parts[p.at + 1:_end(parts, p.at)] if not q.inside]
        said = [q for q in within if q.sec.text.strip()]     # "Long Wick Refinements", with nothing under it, only says what follows
        high = max((q.rank for q in said), default=0)
        # Talents under "Ember Talents": each is one of its own. So is what builds on an entry and asks for it.
        if LISTS.search(p.title) and len(within) > 2 or said and _conditions([q for q in said if q.rank >= high - 0.1]):
            head = "\n\n".join(_leaves([p, *(q for q in parts[p.at + 1:within[0].at])], p.rank)[0]["text"].split("\n\n"))
            if head:
                out.append({"title": x["title"], "text": head, "page": x["page"], "chars": len(head), "of": shown(parts[i].title), "class": name.lower()})
            out += [{**y, "of": x["title"], "class": name.lower()} for y in _leaves(parts[p.at + 1:_end(parts, p.at)], high) if y["text"]]
        else:
            out.append({**x, "of": shown(parts[i].title), "class": name.lower()})
    return out


def _leaves(parts, top):
    out = []
    for p in parts:
        if not p.inside and p.rank >= top - 0.1:
            out.append({"sec": p.sec, "title": shown(p.title), "parts": list(p.sec.parts)})
        elif out:
            _add(out[-1], p)
    made = []
    twice = {t for t, n in Counter(_flat(x["title"]) for x in out).items() if n > 1}
    for x in out:
        if _flat(x["title"]) in twice and x["sec"].printed:      # "Deep Lamp (Level 2)": the title as printed tells them apart
            x["title"] = shown(x["sec"].printed)
        text = "\n\n".join(t if k == "p" else markdown(t) for k, t in x["parts"]).strip()
        made.append({"title": x["title"], "text": text, "page": x["sec"].page, "chars": len(text)})
    return made


def _feats(parts, i):
    """(feats, lists, end) under a title "Feats", with those under "Racial Feats" within it.

    A list with entries of its own among them ("Late Talents") is no part of the feat it follows."""
    stop = _end(parts, i)
    # A second list of the same size follows ("Racial Feats" after "Feats").
    kids = [p for p in parts[i + 1:stop] if not p.inside and not FEATS.match(p.title)]
    if len(kids) < 3:
        return [], [], stop
    top = Counter(p.rank for p in kids).most_common(1)[0][0]
    lists, out = [], set()
    for p in kids:
        end = _end(parts, p.at)
        if p.at not in out and LISTS.search(p.title) and len([q for q in parts[p.at + 1:end] if not q.inside]) > 2:
            lists.append((p.at, end))
            out.update(range(p.at, end))
    inner = [p for p in parts[i + 1:stop] if p.at not in out and (p.inside or not FEATS.match(p.title))]
    return [f for f in _leaves(inner, top) if f["text"]], lists, stop


def _stat_blocks(parts):
    """The creatures that stand among the features, each to its last action."""
    out = []
    for i, p in enumerate(parts):
        if p.title and p.inside and STAT.search(p.sec.text[:400]):
            text = [_said(p.sec)]
            for q in parts[i + 1:]:
                if not q.inside or not q.title or STAT.search(q.sec.text[:400]):
                    break
                named = q.sec.printed or q.title
                text.append(f"{named}. {_said(q.sec)}" if q.sec.run_in else f"{named}\n{_said(q.sec)}")
            text = "\n".join(text)
            out.append({"title": shown(p.title), "text": text, "page": p.sec.page, "chars": len(text)})
    return out


def _said(sec):
    """The words of a stat block, each of its labels on a line of its own."""
    return STAT_LINE.sub("\n", "\n".join(t if k == "p" else "\n".join(" ".join(c for c in row if c) for row in t) for k, t in sec.parts)).replace("**", "")


def _brought_home(secs, parts, chapters):
    """The sections, with "Weaver Subclasses" at the end of its class though the book has them in a part of their own."""
    home, moved = {}, set()
    for i, p in enumerate(parts):
        if p.inside or i in moved or any(first <= i < end for first, end, _, _ in chapters):
            continue
        for first, end, name, _ in chapters:
            if parts[first].rank > p.rank + 0.1 and re.fullmatch(rf"(?:the\s+)?(?:new\s+)?{re.escape(name)}s?(?:'s?)?\s+sub-?class(?:es)?(?:\s+options?)?", p.title, re.I):
                mine = range(i, _end(parts, i))
                home.setdefault(end, []).extend(mine)
                moved.update(mine)
                break
    if not moved:
        return secs
    return [secs[j] for i in range(len(secs) + 1) for j in [*home.get(i, []), *([i] if i < len(secs) and i not in moved else [])]]


def read_chapters(doc, secs, document) -> dict | None:
    """What a book of whole classes holds, or None when it is none."""
    parts = _parts(secs)
    chapters = _chapters(parts)
    if not chapters:
        return None
    ordered = _brought_home(secs, parts, chapters)
    if ordered is not secs:
        secs, parts = ordered, _parts(ordered)
        chapters = _chapters(parts)
    contents = contents_of(doc) if doc.use_contents else []
    out = {"subclasses": [], "classes": [], "feats": [], "rules": [], "monsters": _stat_blocks(parts)}
    taken = set()
    for first, end, name, body in chapters:
        subs, whole, lists, feats, free = _chapter(doc, parts, first, end, name, body, listed_under(contents, name), document)
        if _own_title(parts, first, body):
            whole["sure"] = True
        if not subs:
            # No subclass by the class's own order: what the looks of each title alone make of it.
            subs = _by_looks(doc, document, secs[first:end])
            title = shown(parts[first].title)
            if len(chapters) > 1:                # "Weaver Class", over the class's own features, is the class
                subs = [s for s in subs if _flat(s["name"]) != _flat(f"{title} class")]
            if len(chapters) == 1 and whole.get("sure") and _is_class(parts[first:end]) and not any(len(_named_in(p.sec)) > 4 for p in parts[first:end]):
                # A class by itself whose table of levels is a picture, or is not there: what has levels in it is the class's own.
                # A title about the class ("Spellcasting", "Hit Points") with the class's features under it is no subclass of it.
                subs = [s for s in subs if not ABOUT.search(s["name"]) and alike(s["name"], title) < 0.84]
                for s in subs:
                    s["class"], s["classSource"] = (s["class"], s["classSource"]) if s["classSource"] == "said" else (name.lower(), "chapter")
                out["subclasses"] += subs
                out["classes"].append(whole)
                taken.update(range(first, end))
                continue
            if len(chapters) == 1 or any(alike(s["name"], title) >= 0.84 for s in subs) or not _is_class(parts[first:end]):
                continue                         # a class by itself, or a subclass whose companion has hit dice
            for s in subs:
                s["class"], s["classSource"] = (s["class"], s["classSource"]) if s["classSource"] == "said" else (name.lower(), "chapter")
        out["subclasses"] += subs
        out["classes"].append(whole)
        out["rules"] += lists
        out["feats"] += feats
        taken.update(set(range(first, end)) - free)
    if not out["classes"]:
        return None
    i = 0
    while i < len(parts):
        if i not in taken and not parts[i].inside and FEATS.match(parts[i].title):
            feats, lists, stop = _feats(parts, i)
            if feats:
                out["feats"] += feats
                for at, to in lists:             # whose they are, their conditions say
                    said = " ".join(p.sec.text for p in parts[at:to])
                    kind = shown(parts[at].title).split()[-1].lower()
                    whose = max((c["title"] for c in out["classes"]), key=lambda c: len(re.findall(rf"\b{re.escape(c)}\b", said, re.I))
                                + 5 * any(x["class"] == c.lower() and x["of"].lower().endswith(kind) for x in out["rules"]))
                    out["rules"] += _list(parts, at, to, whose)
                taken.update(range(i, stop))
                i = stop
                continue
        i += 1
    # The titles that are spoken for: what the words alone make of them is not a second thing.
    out["titles"] = {_flat(p.title) for i, p in enumerate(parts) if i in taken and p.title and not p.inside and not OWN_KIND.match(p.sec.text)}
    out["rest"] = [s for i, s in enumerate(secs) if i not in taken]
    return out


# --------------------------------------------------------------------------
# a class carried on past its last level
# --------------------------------------------------------------------------

LATE = re.compile(r"\b(?:at|reach(?:es|ing)?|from|by)\s+(?:level\s+(\d\d)|(\d\d)(?:st|nd|rd|th)[- ]level)\b", re.I)


def _late_rows(sec):
    """{name: level} of a table of levels that begins after the 20th, or None: such a table carries a class on."""
    for kind, rows in sec.parts:
        if kind != "table":
            continue
        levels = [(int(m.group(1)), row) for row in rows if (m := re.match(r"^(\d\d)(?:st|nd|rd|th)?$", row[0].strip(), re.I))]
        if len(levels) > 2 and min(n for n, _ in levels) > 20 and [n for n, _ in levels] == list(range(levels[0][0], levels[0][0] + len(levels))):
            out = {}
            for n, row in levels:
                cell = next((c for c in row[1:] if len(re.findall(r"[A-Za-z]", c)) > 3), "")
                for name in cell.split(","):
                    out.setdefault(_flat(re.sub(r"\(.*?\)", "", name)), n)
            out.pop("", None)
            return out
    return None


def _late_level(p, named):
    m = LATE.search(re.split(r"(?<=[a-z])\.\s", p.sec.text, maxsplit=1)[0][:200])       # in its first sentence
    n = int(m.group(1) or m.group(2)) if m else None
    if n and 20 < n <= 40:
        return n
    return named.get(_flat(p.title)) or next((lv for t, lv in named.items() if alike(p.title, t) >= 0.84), None)


def carried_on(secs, classes=()) -> tuple[list[dict], set[int]]:
    """(the features of pages that carry a class on past its 20th level, the numbers of their sections).

    Such a page has the class in its title, a table of levels that begins after the 20th, and
    features that say "At 21st level". It is no class and no subclass: its table and its
    features are filed with the class they belong to, each with its level."""
    parts = _parts(secs)
    known = [*ANY_CLASS.split("|"), *(c.lower() for c in classes)]
    out, taken = [], set()
    for t, at in enumerate(parts):
        named = None if t in taken else _late_rows(at.sec)
        if named is None:
            continue
        # The features are the first titles after the table that have such a level; the page's title is the larger one over them.
        first = next((p for p in parts[t + 1:t + 8] if not p.inside and _late_level(p, named)), None)
        if first is None:
            continue
        head = at if at.title and not at.inside and at.rank > first.rank + 0.1 else next(
            (p for p in reversed(parts[max(0, t - 3):t]) if not p.inside and p.rank > first.rank + 0.1), None)
        if head is None:
            continue
        said = f"{head.title} {at.title}"
        cls = next((c for c in known if re.search(rf"\b{re.escape(c)}s?\b", said, re.I)), None)
        stop = min(_end(parts, head.at), next((p.at for p in parts[t + 1:] if _late_rows(p.sec) is not None), len(parts)))
        built = []
        for p in parts[first.at:stop]:
            if not p.inside and p.rank >= first.rank - 0.1 and (level := _late_level(p, named)):
                built.append({"sec": p.sec, "title": shown(p.title), "parts": list(p.sec.parts), "level": level})
            else:
                _add(built[-1], p)               # a title the table does not name is part of the feature before it
        if not cls or len(built) < 2:
            continue
        # The table itself, and what the page says before its first feature, stay with the page's title.
        own = {"sec": head.sec, "title": shown(head.title), "parts": list(head.sec.parts), "level": min(named.values(), default=min(b["level"] for b in built))}
        for p in parts[head.at + 1:first.at]:
            _add(own, p)
        for b in [own] * bool(own["parts"]) + built:
            text = "\n\n".join(x if k == "p" else markdown(x) for k, x in b["parts"]).strip()
            out.append({"title": b["title"], "text": text, "page": b["sec"].page, "chars": len(text), "of": shown(head.title), "class": cls, "level": b["level"]})
        taken.update(range(head.at, stop))
    return out, taken


# --------------------------------------------------------------------------
# a list of names
# --------------------------------------------------------------------------

POINTER = re.compile(r"^(?:hide\s+)?([A-Z][\w'\u2019 /-]{2,50}?)[*\u2020\u2021]?\s*\((?=[^)]*(?:\bp(?:age|g)?\.?\s?\d|\b[A-Z]{2,}\b))[^)]{2,60}\)$")


def names_only(secs) -> int:
    """How many names a list of subclasses gives with nothing under them but where each is printed.

    "Path of Reeds (Marsh Book p. 9)" under a title that names a class: there is nothing to file."""
    n = 0
    for s in secs:
        if s.title and re.search(rf"\b(?:{ANY_CLASS})s?\b", s.title, re.I):
            lines = [t.strip() for k, t in s.parts if k == "p" for t in re.split(r"\n|(?<=\))\s+(?=[A-Z])", t)]
            mine = sum(1 for t in lines if POINTER.match(t))
            n += mine if mine > 0.6 * len(lines) else 0
    return n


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
