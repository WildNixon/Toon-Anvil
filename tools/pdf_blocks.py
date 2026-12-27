"""Where the stat blocks of a book stand: from which line to which, and which of them say what.

The game sets a creature always in the same order: its name, a line with its size and
kind, armour class, hit points, speed, the six scores, and what it can do. A block is
found by armour class with hit points under it, and by what stands over the two:

    the name, larger or bolder than the block
    a line that says size and kind; some books leave it out

A name alone proves nothing (a door has armour class and hit points too): without a
line of size and kind there must be the six scores, a challenge or an attack.

    straighten(doc)    puts the parts of a block together that the page has apart
    cut(doc)           [Block], in the order of doc.lines
"""
from __future__ import annotations

import re
from collections import Counter

SIZES = r"tiny|small|medium|large|huge|gargantuan"
TYPES = r"aberration|beast|celestial|construct|dragon|elemental|fey|fiend|giant|humanoid|monstrosity|ooze|plant|undead"
# What the letters of a page may have between them, and no reader sees.
UNSEEN = re.compile("[\u00ad\u200b-\u200d\u2060\ufeff]")
DOT = re.compile(r"^[\u2022\u25cf\u25aa\u25e6\u2023\u00b7\u25a0\u25c6\uf0b7\uf0a7\u2217*]\s*")
SHORT = {"LG": "lawful good", "LN": "lawful neutral", "LE": "lawful evil", "NG": "neutral good", "N": "neutral", "NN": "neutral", "NE": "neutral evil",
         "CG": "chaotic good", "CN": "chaotic neutral", "CE": "chaotic evil", "U": "unaligned"}
SIZE = rf"(?:{SIZES})(?:(?:,?\s+or\s+|/|,\s*)(?:{SIZES}|smaller|larger))*"
TYPE_LINE = re.compile(rf"^({SIZES})(?:(?:,?\s+or\s+|/|,\s*)(?:{SIZES}|smaller|larger))*(?:\s+|(?-i:(?=[A-Z])))((?:swarm of (?:{SIZES})\s+)?(?:{TYPES}))(?:e?s)?\b\s*(\(([^)]*)\))?\s*(?:,\s*(.+))?$", re.I)
AC_LINE = re.compile(r"^(?:Armou?r Class|AC)\s*:?\s*\d", re.I)
HP_LINE = re.compile(r"^(?:Hit ?Points|HP)\s*:?\s*\d", re.I)
HP_BESIDE = re.compile(r"\b(?:Hit ?Points|HP)\s*:?\s*\d", re.I)
CHALLENGE = re.compile(r"^(?:challenge(?: rating)?|cr)(?![a-z])\s*:?\s*(?:[\d\u00bc\u00bd\u215b\u2014\u2013-]|$)", re.I)
# In a scan several values come as one line: "Languages Common, Dwarvish Challenge 1/2 (100 XP)".
CHALLENGE_LATER = re.compile(r"(?<=[^.] )Challenge(?: Rating)?:? [\d/]+ \([\d,]")
# "STR DEX CON INT WIS CHA" over the scores, "STR 14 (+2) DEX 15 (+2)" or "Str 14 (+2), Dex 15 (+2), Con 10 (+0)".
SCORES = re.compile(r"^STR\b.{0,24}\bDEX\b", re.I)
HEADS = {"traits": "traits", "actions": "actions", "bonus actions": "bonusActions", "reactions": "reactions",
         "legendary actions": "legendaryActions", "mythic actions": "legendaryActions"}
# "Combat Actions", "Attacks": other books call them so. What a lair or a region does is no part of the creature.
OF_ACTIONS = re.compile(r"(?!lair|regional|villain|bonus|legendary|mythic)(?:[a-z]+ )?actions?(?: stations)?|(?:[a-z]+ )?attacks?", re.I)
# Small titles over the numbers themselves. They say nothing.
# What an attack of a creature begins with. "+4 to hit" may be said of a ram against a gate.
REAL_ATTACK = re.compile(r"\b(?:Melee|Ranged)(?: or (?:Melee|Ranged))?(?: (?:Weapon|Spell))? Attack\b|\bMultiattack\b")
OVER_NUMBERS = re.compile(r"(?:base |basic |combat )?(?:stat(?:istic)?s|ability scores|abilities|defen[cs]es?)", re.I)
# Values that may stand between the line of size and kind and armour class.
BETWEEN = re.compile(r"(?:senses|languages|skills|initiative|speed|proficiency bonus|(?:creature|cargo|crew|passenger) capacity|crew(?: contingent)?|gear|challenge|cr|xp)\b", re.I)
ATTACK = re.compile(r"\b(?:Melee|Ranged)(?: or Ranged)?(?: (?:Weapon|Spell))? Attack\b|\bAttack Roll:|\bto hit\b|\bMultiattack\b")
STRIKE = re.compile(r"\b(?:Weapon|Spell) Attack:|\bAttack Roll:|\bMultiattack\b")
RARE = re.compile(r"\b(?:common|uncommon|rare|legendary|artifact)\b", re.I)


def plain(text):
    return re.sub(r"\s+", " ", re.sub(r"[\u2212\u2010\u2011]", "-", UNSEEN.sub("", text))).strip()


def bare(text):
    """A line of a block as it reads, without the dot that some books put before each of its values."""
    return DOT.sub("", plain(text))


def head_of(text):
    """Which part of a block a small title opens, or None."""
    t = re.sub(r"(?:[.:]|\s*_[_\s]*)$", "", bare(text))
    # "A CTIONS": the large first letter of small capitals may stand apart.
    t = re.sub(r"\b([A-Z]) (?=[A-Z]{2})", r"\1", t)
    # "attacks" alone in a line is the end of a sentence.
    return HEADS.get(re.sub(r"^combat (?=reactions)", "", t.lower())) or ("actions" if len(t) < 24 and t[:1].isupper() and OF_ACTIONS.fullmatch(t) else None)


def kind_of(text):
    """{size, kind, tags, alignment} of the line under a creature's name, or None. The alignment may stand first."""
    t = re.sub(r"\s+(?:XP\s*[\d,]+|[\d,]+\s*XP)$", "", bare(text)).rstrip(" ,;")
    m = TYPE_LINE.match(t)
    if m:
        size, kind, _, tags, alignment = m.groups()
        return {"size": size, "kind": kind, "tags": tags, "alignment": alignment}
    m = re.match(rf"^(?P<al>(?:any |typically |usually )?(?:unaligned|(?:lawful |chaotic |neutral |true )?(?:good|evil|neutral)|any alignment)|(?-i:[LNC][GNE]|[NU]))\s+(?P<rest>(?:{SIZES})\b.*)$", t, re.I)
    m = m and TYPE_LINE.match(m.group("rest")), m and m.group("al")
    return {"size": m[0].group(1), "kind": m[0].group(2), "tags": m[0].group(4), "alignment": SHORT.get(m[1], m[1])} if m[0] else None


def any_kind(text):
    """The same of a line that says a size and a kind the game does not know: "Medium Toadling, True Neutral", "Large vehicle (750 lb.)"."""
    t = bare(text)
    m = re.match(rf"^({SIZES}|colossal)(?:(?:,?\s+or\s+|/|,\s*)(?:{SIZES}|smaller|larger))*\s+([A-Za-z][A-Za-z' /-]{{2,40}}?)\s*(?:\(([^)]*)\))?\s*(?:,\s*([^,.]{{3,60}}))?$", t, re.I)
    if not m or RARE.search(t) or len(t) > 90:
        return None
    return {"size": m.group(1), "kind": m.group(2).lower(), "tags": m.group(3), "alignment": m.group(4)}


class Block:
    """One stat block: doc.lines[start:end], its name in [start:under], its line of kind (one or two lines) in [under:body]."""

    def __init__(self, start, under, body, ac, end, kind):
        self.start, self.under, self.body, self.ac, self.end, self.kind = start, under, body, ac, end, kind


def _stands_out(doc, ln, of):
    """Does this line look like a name over the line `of` of the block?"""
    from pdf_book import NAME_CR                             # noqa: PLC0415  (it takes its patterns from here)
    t = plain(ln.text)                                       # small capitals may come off the page as "mOss keeper"
    if not re.match(r"[\"'(\u201c\u2018]?[^\W_a-z]", t) and not re.search(r"[a-z][A-Z]", t) and ln.size < 1.3 * of.size or len(t) > 70 or t.endswith((".", ";", ":")) or len(ln.cells) > 1 and not NAME_CR.match(t) or AC_LINE.match(t) or HP_LINE.match(t) or RARE.search(t) and "," in t:
        return False
    return bool(doc._rank(ln)) or ln.size > of.size + 0.9 or ln.bold and not of.bold or ln.caps and not of.caps


def _names(doc, ln, of):
    """The line over a line of kind is a name, unless it plainly is the end of something else."""
    t = plain(ln.text)
    return _stands_out(doc, ln, of) or not (re.search(r"[.;,]$", t) or t[:1].islower() and len(t.split()) > 4 or ATTACK.search(t) or kind_of(t))


def _over(lines, i, ln):
    """Is `ln` right above line i on the page, and not only before it in the list?"""
    low = lines[i]
    return ln.page == low.page and ln.y < low.y and low.y - ln.y < 3.2 * max(ln.size, low.size) and ln.x0 < low.x1 and ln.x1 > low.x0 - 4


def _kind_above(lines, i):
    """(kind, first line of it, line after it) over armour class at i."""
    for k in range(i - 1, max(-1, i - 7), -1):
        if lines[k].page != lines[i].page and lines[k].page != lines[i].page - 1:
            return None
        t = bare(lines[k].text)
        found = kind_of(t)
        if found and k + 1 < i and t.endswith((",", ";")) and not found["alignment"] and not BETWEEN.match(bare(lines[k + 1].text)):
            return {**found, "alignment": bare(lines[k + 1].text)}, k, k + 2           # the alignment on a line of its own
        if not found and k + 1 < i and re.match(rf"(?:{SIZES})\b", t, re.I) and len(t) < 80:
            both = kind_of(f"{t} {bare(lines[k + 1].text)}")
            if both:
                return both, k, k + 2
        if found:
            return found, k, k + 1
        if AC_LINE.match(t) or HP_LINE.match(t):
            return None
    return None


def _starts(doc):
    """[(first line of the name or None, line of kind, line after it, armour class, kind)]"""
    lines, out = doc.lines, []
    for i, ln in enumerate(lines):
        t = bare(ln.text)
        if not AC_LINE.match(t) or i == 0:
            continue
        near = [bare(x.text) for x in lines[i + 1:i + 5]]
        hits = bool(HP_BESIDE.search(t)) or any(HP_LINE.match(x) for x in near)
        above = _kind_above(lines, i)
        if above:
            out.append((above[1], above[2], i, above[0]))
            continue
        if not hits:
            continue
        # Without a line that names one of the game's kinds the block must prove itself.
        after = []
        for x in lines[i + 1:i + 60]:
            if AC_LINE.match(bare(x.text)):
                break
            after.append(bare(x.text))
        if not any(SCORES.match(x) or CHALLENGE.match(x) for x in after[:24]) and (
                not (any(head_of(x) for x in after[:12]) and any(REAL_ATTACK.search(x) for x in after[:16])) or any(re.match(r"damage threshold\b", x, re.I) for x in after[:12])):
            continue                     # a gate or a boat's hull has armour class and hit points too
        k = i - 1
        while k > i - 6 and k > 0 and (BETWEEN.match(bare(lines[k].text)) or OVER_NUMBERS.fullmatch(bare(lines[k].text))):
            k -= 1
        kind = any_kind(lines[k].text)
        if kind and k and _stands_out(doc, lines[k - 1], lines[k]):
            out.append((k, k + 1, i, kind))
        elif k and (of := re.fullmatch(rf"(?:\w+ ){{1,3}}({TYPES})", bare(lines[k].text), re.I)) and lines[k - 1].size > lines[k].size + 0.9 and _stands_out(doc, lines[k - 1], lines[k]):
            out.append((k, k + 1, i, {"size": None, "kind": of.group(1).lower(), "tags": None, "alignment": None}))          # the size misspelt
        elif _stands_out(doc, lines[k], ln) and _over(lines, k + 1, lines[k]) and not head_of(lines[k].text):
            out.append((k + 1, k + 1, i, None))
    return out


def straighten(doc):
    """Put doc.lines in the order in which a block reads, where the page itself has it apart.

    A name at a column's foot may stand before the whole next column in the list: it belongs over the
    line of kind that stands under it on the page. And a block that runs on under the page's own text
    in the next column goes on there: that text belongs before the block."""
    lines = doc.lines
    for at, _, _, _ in _starts(doc):                                     # the name
        first = lines[at]
        if at == 0 or _over(lines, at, lines[at - 1]):
            continue
        name = next((k for k in range(at - 2, max(-1, at - 260), -1) if lines[k].page == first.page and lines[k].col == first.col
                     and _over(lines, at, lines[k]) and _stands_out(doc, lines[k], first)), None)
        if name is None or any(lines[k].page == first.page and lines[k].col == first.col and lines[k].x0 < first.x1 and lines[k].x1 > first.x0 for k in range(name + 1, at)):
            continue
        top = name
        while top and lines[top - 1].page == first.page and lines[top - 1].col == first.col and doc._style(lines[top - 1]) == doc._style(lines[name]) and 0 < lines[top].gap <= 1.5 * lines[name].size:
            top -= 1
        first.gap = first.y - lines[name].y
        lines[top:at] = lines[name + 1:at] + lines[top:name + 1]
    blocks = cut(doc)
    for n in range(len(blocks) - 1, -1, -1):                             # what stands between its two halves
        b = blocks[n]
        stop = blocks[n + 1].start if n + 1 < len(blocks) else len(lines)
        found = _goes_on(doc, b, stop) or _second_half(doc, b, stop)
        if found:
            m = found
            lines[b.start:m] = lines[b.end:m] + lines[b.start:b.end]


def _size_in(lines, at, end):
    return Counter(ln.size for ln in lines[at:end]).most_common(1)[0][0]


def _second_half(doc, b, stop):
    """A block without actions, and further on a column that begins with a name or a list of spells and comes to the
    head "Actions" before anything else begins: that column is the block's. What stands between is the page's own."""
    from pdf_book import _set_apart                          # noqa: PLC0415  (it takes its patterns from here)
    lines, last = doc.lines, doc.lines[b.end - 1]
    if b.end >= stop or any(head_of(x.text) == "actions" or STRIKE.search(x.text) for x in lines[b.ac:b.end]):
        return None
    for top in range(b.end, min(stop, b.end + 90)):
        before, ln = lines[top - 1], lines[top]
        if ln.page - last.page > 1:
            return None
        if (ln.page, ln.col) == (before.page, before.col):
            continue
        # The name of the chapter may stand at the head of the page.
        m = next((k for k in range(top, min(stop, top + 3)) if head_of(lines[k].text) and lines[k].page == ln.page), top)
        t = bare(lines[m].text)
        # A sentence that is not at its end goes on there itself.
        if m == top > b.end and before.size < last.size + 0.9 and not re.search(r"[.!?:)\"\u201d]$", plain(before.text)) or abs(lines[m].size - last.size) > 1.1 and not head_of(t):
            continue
        if not head_of(t) and not re.match(r"(?:cantrips?|\d(?:st|nd|rd|th)[- ]level|\d/day|at will)\b", t, re.I) and not re.match(r"[A-Z][\w' ()/,-]{2,50}\. [A-Z]", t) and not _set_apart(lines[m]):
            continue
        for x in lines[m:min(stop, m + 45)]:
            if (x.page, x.col) != (lines[m].page, lines[m].col) or doc._rank(x) and x.size > last.size + 0.9 and not head_of(x.text):
                break
            if head_of(x.text):
                if head_of(x.text) == "actions":
                    return m
                break
    return None


def _goes_on(doc, b, stop):
    """Where block b goes on after the page's own text at the head of the next column, or None."""
    lines, j = doc.lines, b.end
    if j >= stop or j >= len(lines):
        return None
    last, ln, size = lines[j - 1], lines[j], _size_in(lines, b.ac, min(b.ac + 9, b.end))
    if abs(size - doc.body) < 0.3:
        return None
    m = j
    while m < stop and m - j < 3 and (lines[m].page, lines[m].col) == (last.page, last.col):       # a line at the foot of the page
        m += 1
    if m >= stop or (lines[m].page, lines[m].col) == (last.page, last.col) or lines[m].page - last.page > 1:
        return None
    ln = lines[m]
    while m < stop and (lines[m].page, lines[m].col) == (ln.page, ln.col) and abs(lines[m].size - size) > 0.3:
        m += 1
    if m == j or m >= stop or (lines[m].page, lines[m].col) != (ln.page, ln.col):
        return None
    if any(lines[k].size > size + 0.9 and head_of(lines[k].text) for k in range(j, m)):
        m = next(k for k in range(j, m) if lines[k].size > size + 0.9 and head_of(lines[k].text))
    # Nothing that begins there may be a thing of its own: it has the block's look, and what a block says.
    more = [bare(x.text) for x in lines[m:min(stop, m + 40)] if x.page == ln.page]
    halved = not re.search(r"[.!?:)\"]$", plain(last.text))
    said = any(ATTACK.search(x) or head_of(x) for x in more)
    has = any(head_of(x.text) == "actions" for x in lines[b.ac:b.end])
    return m if halved or said and (not has or ATTACK.search(" ".join(more[:3]))) else None


def cut(doc):
    lines, starts, out = doc.lines, _starts(doc), []
    begins = {}
    for n, (at, after, ac, kind) in enumerate(starts):
        floor = out[-1].end if out else 0
        start = at
        if at > floor and (lines[at - 1].page != lines[at].page or lines[at - 1].col != lines[at].col or lines[at - 1].y < lines[at].y):
            start = at - 1
            name = lines[start]
            while start > floor and doc._style(lines[start - 1]) == doc._style(name) and lines[start - 1].col == name.col and lines[start - 1].page == name.page \
                    and at - start < 3 and not re.search(r"[.!?:;]$", lines[start - 1].text) and 0 < lines[start].gap <= 1.5 * name.size and name.size > doc.body:
                start -= 1
        if start == at or not _names(doc, lines[at - 1], lines[at]):
            continue                                       # no line over it that could be its name
        nextly = next((s for s in starts[n + 1:]), None)
        end = _end(doc, lines[at - 1], at, ac, nextly[0] if nextly else None)
        if end:
            out.append(Block(start, at, after, ac, end, kind))
    return out


def _end(doc, name, at, ac, limit):
    """The line after the block's last, or None when nothing shows that it is one."""
    from pdf_book import NAME_CR                             # noqa: PLC0415  (it takes its patterns from here)
    lines = doc.lines
    size = _size_in(lines, at + 1, at + 9)
    done, scored, j = bool(NAME_CR.match(plain(name.text))), None, at + 1
    while j < len(lines):
        ln, t = lines[j], bare(lines[j].text)
        head = bool(head_of(t))
        if not head and (name.box or None) != (ln.box or None) and name.box and name.page == ln.page and name.col == ln.col \
                and not (j + 1 < len(lines) and lines[j + 1].box == name.box and lines[j + 1].col == ln.col):          # one line may cross the frame
            break
        if limit is not None and j + 1 >= limit or done and AC_LINE.match(t) and j > ac + 1:
            break
        if done and not head:
            if ln.size >= name.size > size + 0.5 or (doc._rank(ln) or id(ln) in doc.prose) and ln.size > size + 0.9:      # a title, or a story set larger than the block
                break
            if abs(ln.size - size) > 0.35 and abs(ln.size - doc.body) < 0.1:
                break               # the page's own text goes on
        if SCORES.match(t):
            scored = j
        # Where no challenge is printed the scores are the last of the numbers.
        if CHALLENGE.match(t) or CHALLENGE_LATER.search(t) or scored is not None and j > scored + 1 and abs(ln.size - size) < 0.2 or head and j > ac + 1 and ATTACK.search(" ".join(x.text for x in lines[j + 1:j + 4])):
            done = True
        j += 1
    # A name over two lines belongs whole to the next block.
    while j < len(lines) and j - 1 > at and doc._style(lines[j - 1]) == doc._style(lines[j]) == doc._style(name) and name.size > size + 0.5:
        j -= 1
    return j if done else None
