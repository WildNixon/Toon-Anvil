"""Feats, in the wording of 2014 and of 2024.

Most feats ask for nothing, so "Prerequisite" is only one sign. A feat is told by

    its own line      "General Feat (Prerequisite: Level 4+)"
    its place         one of several titles alike under "Feats"
    what it asks      a prerequisite that is no level of a class, and benefits
    its neighbours    a title just like those of the feats before and after it, with benefits

    read_feats(secs, document)   ([row], {numbers of the sections they are made of})
"""
from __future__ import annotations

import re

from pdf_chapters import FEATS, LISTS, OWN_KIND
from pdf_layout import ANY_CLASS, GENERIC, JUNK, shown
from pdf_parts import bold_entries, end_of, is_title, over, paragraphs, row, text_of, under

KINDS = r"origin|general|epic boon|fighting style|racial|species|background|class|skill|combat|weapon|armou?r|magic|dragonmark|lineage|heroic|half|minor|major|greater|lesser|regional|martial|technical|vocational"
# "Origin Feat", "General Feat (Prerequisite: Level 4+)", at the head of the text.
LINE = re.compile(rf"^[*_]*(?:(?P<kind>{KINDS})\s+)?feat\b[*_]*(?:\s*[,:]\s*(?P<after>{KINDS}))?\s*(?:\(?\s*(?:prerequisites?|requires?)\s*:?\s*(?P<needs>[^)\n]*?)\s*\)|(?=\s*$|\s+[A-Z]))[*_.]*\s*", re.I)
NEEDS = re.compile(r"^[*_(]*(?:prerequisites?|requirements?|requires)\**\s*[:.]\**\s*", re.I)
OF_A_CLASS = re.compile(rf"\b(?:{ANY_CLASS})\b(?! (?:spell|cantrip))|\bpact of the\b|\b\d+(?:st|nd|rd|th)[- ]level\b(?! (?:character|spell|or (?:higher|above|later|more)))|\bfeature\b", re.I)
BENEFITS = re.compile(r"\bfollowing benefits?\b|\bincrease (?:your|one)\b[^.]{0,80}\b(?:score|by 1|by one)\b|\bscore increases? by 1\b|\byou (?:gain|learn|have|can|know|become|are|also|don't|no longer|may|get|take|ignore|must)\b|\byour?\b", re.I)
STRONG = re.compile(r"\bfollowing benefits?\b|\b(?:increase|increases)\b[^.]{0,90}\bby 1\b", re.I)
# How to use feats, and not one of them.
ABOUT = re.compile(r"^(?:(?:using|about|choosing|gaining|taking|what (?:is|are)|parts of|creating|designing|reading|building)\b.*|.*\bfeats?(?: (?:descriptions?|list|table|options?|by .*))?|.*\bprerequisites?|"
                   r"repeatable.*|category|benefits?|introduction|sidebar.*)$", re.I)


# "Epic Boons" over "Boon of ..." after "Boon of ...": feats by another word, given past the last level.
BOONS = re.compile(r"^(?:(?P<kind>new|epic|mythic|legendary|divine|greater|lesser|other|more)\s+)*boons$", re.I)


GIVEN_LATE = ("epic", "mythic", "legendary", "divine")
IN_RULES = re.compile(r"\b\d*d\d+\b|\bsaving throws?\b|\bability (?:scores?|checks?)\b|\b(?:Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma)\b|\bhit points?\b|\bproficien\w+|\bspeed\b|\bprerequisites?\b"
                      r"|\b(?:dis)?advantage\b|\bresistan\w+ to\b|\b(?:attack|damage) rolls?\b|\b(?:bonus action|reaction)\b|\b(?:long|short) rest\b|\bDC \d|\bArmor Class\b|\bspell slots?\b|\bcantrips?\b")


def _group(title):
    """Is this the title over a chapter of feats?"""
    return FEATS.match(title.strip(" :")) or BOONS.match(title.strip(" :"))


def _asks(text):
    """(what it asks, the rest of the text); None when it asks nothing. A PDF may run the text on after it."""
    m = NEEDS.match(text)
    if not m:
        return None, text
    first, _, rest = text[m.end():].partition("\n\n")
    # The condition is on a line of its own; the sentence after it begins like one.
    cut = re.search(r"(?<=[\w)+.])\s+(?=(?:You(?:r|'ve)?|When|While|Whenever|Through|Having|Once|By|After|Thanks|Prerequisite|This|The|In|As|If) [a-z'])", first)
    if cut:
        first, rest = first[:cut.start()], f"{first[cut.end():]}\n\n{rest}".strip()
    return first.strip(" *_.)"), rest


def _read(s):
    """{needs, kind, line, text}: how the text under a title begins."""
    text = s.text
    m = LINE.match(text) if len(text) > 20 else None
    if m and (m.group("kind") or m.group("after") or m.group("needs")):
        return {"needs": m.group("needs"), "kind": m.group("kind") or m.group("after"), "line": True, "text": text[m.end():].strip()}
    needs, rest = _asks(text)
    return {"needs": needs, "kind": None, "line": False, "text": rest}


def first_feat(secs, i, stop, lines_only=False):
    """Where feats begin among sections i+1 to stop: they may follow the last background under smaller titles.

    A feat says so itself, or several titles alike, one after the other, each give "the following benefits"."""
    def gives(k):
        return bool(re.search(r"\bfollowing benefits?\b", secs[k].text, re.I)) and not secs[k].box

    titles = [k for k in range(i + 1, stop) if is_title(secs[k])]
    for n, k in enumerate(titles):
        if _read(secs[k])["line"]:
            return k
        if not lines_only and n + 1 < len(titles) and secs[k].style == secs[titles[n + 1]].style and gives(k) and gives(titles[n + 1]):
            return k
    return stop


def read_feats(secs, document=""):
    placed, asked = set(), set()
    told = {}
    for i, s in enumerate(secs):
        if not is_title(s) or s.box and len(s.text) < 80 or GENERIC.match(s.title) or JUNK.match(s.title) or LISTS.search(s.title) and not NEEDS.match(s.text) or _group(s.title):
            continue
        told[i] = _read(s)
        if told[i]["line"]:
            placed.add(i)
        elif told[i]["needs"] and not OF_A_CLASS.search(told[i]["needs"]) and STRONG.search(_all(secs, i)) and not _other(s, among=True):
            asked.add(i)
    for i, s in enumerate(secs):                 # by their place under "Feats"
        beside = is_title(s) and re.search(r"\b(?:and|&) (?:new )?feats$", s.title.strip(" :"), re.I)
        if not is_title(s) or not beside and not _group(s.title):
            continue
        # In "Backgrounds and Feats" the backgrounds are taken already: of them no word is left.
        kids = [j for j in _entries(secs, i) if j in told]
        if beside:
            left = [j for j in range(i + 1, end_of(secs, i)) if j in told and is_title(secs[j]) and secs[j].text.strip()]
            kids = [j for j in left if secs[j].rank >= max(secs[k].rank for k in left) - 0.1]
        good = [j for j in kids if _is_feat(secs, j, told[j])]
        boons = BOONS.match(s.title.strip(" :"))
        if boons and (boons.group("kind") or "").lower() not in GIVEN_LATE:
            # The boons of a story are its thanks, and they speak to "you" as well: a boon that is a feat is named one, or speaks in rules.
            good = [j for j in good if re.match(r"(?:\w+ )?boon\b", secs[j].title, re.I) or IN_RULES.search(_all(secs, j))]
        if len(good) > 4 and len(good) >= 0.8 * len(kids):
            # Among so many feats, one that speaks of cantrips or of a casting time is a feat too, and no spell.
            good = [j for j in kids if _is_feat(secs, j, told[j], among=True)]
        if len(good) >= 2 and len(good) >= 0.6 * len([j for j in kids if not ABOUT.match(secs[j].title)]) or len(kids) == len(good) == 1:
            placed.update(good)
    # A document with a prerequisite or two among many alike: the ones beside them, set just so.
    sure = placed | asked
    for style in {secs[i].style for i in sure}:
        near = [i for i in told if secs[i].style == style]
        those = [i for i in near if i in sure]
        if len(those) < 2:
            continue
        for i in near:
            if i not in sure and those[0] < i < those[-1] + 2 and STRONG.search(_all(secs, i)) and not secs[i].level and _is_feat(secs, i, told[i]):
                placed.add(i)
    rows, taken = [], set()
    for i in sorted(placed | asked):
        if i in taken or any(o.level for o in over(secs, i)[:1]):       # a choice within a feature of some level
            continue
        stop = end_of(secs, i)
        mine = [secs[k] for k in range(i, stop) if not (secs[k].box and secs[k].box != secs[i].box)]
        # "General Feats" after the last origin feat may be no larger than a feat's name.
        parts = paragraphs(mine)
        whole = text_of(parts)
        said = told[i]
        body = whole[len(secs[i].text) - len(said["text"]):].strip() if whole.endswith(said["text"]) or whole.startswith(secs[i].text) else whole
        benefits = bold_entries([("p", x) for x in body.split("\n\n")])
        # What a feat asks may be a paragraph of its own under the first sentence, with its label in bold.
        asked_for = next((e for e in benefits if re.match(r"(?:prerequisites?|requirements?)$", e["name"].strip(" .:"), re.I)), None)
        if asked_for and not said["needs"] and len(asked_for["text"]) < 200:
            said = {**said, "needs": asked_for["text"].strip().rstrip(".")}
            benefits = [e for e in benefits if e is not asked_for]
        repeat = next((e for e in benefits if re.match(r"repeatable$", e["name"], re.I)), None)
        kind = said["kind"].title() if said["kind"] else _chapter_kind(secs, i)
        record = {"category": kind, "prerequisite": said["needs"] or None, "benefits": benefits or [{"name": "", "text": x[2:]} for x in body.split("\n\n") if x.startswith("- ")],
                  "text": body, "repeatable": bool(repeat or re.search(r"\b(?:take|select|choose) this feat (?:more than once|multiple times)", body, re.I)),
                  "ruleset": "2024" if said["line"] or kind in ("Origin", "General", "Epic Boon") else "2014"}
        rows.append({**row(secs[i].title, whole, secs[i].page, record, [] if kind or not said["line"] else ["category"], document), "last": max(x.ends for x in mine)})
        taken.update(k for k in range(i, stop) if secs[k] in mine)
    return rows, taken


def _all(secs, i):
    return " ".join(secs[k].text for k in range(i, end_of(secs, i)))[:4000]


def _other(s, among=False):
    return bool(OWN_KIND.match(s.text)) and not (among and not re.match(r".{0,80}\bCasting Time\s*:", s.text, re.S)) or bool(re.search(r"\bArmor Class\s+\d|\bHit (?:Dice|Points)\b\s*[:\d]", s.text[:400]))


def _is_feat(secs, i, said, among=False):
    s = secs[i]
    text = _all(secs, i)
    return not ABOUT.match(s.title.strip(" :")) and len(text) > 20 and bool(BENEFITS.search(text)) and not _other(s, among) \
        and any(k == "p" for x in secs[i:end_of(secs, i)] for k, _ in x.parts)


def _entries(secs, i):
    """The titles that may be feats under "Feats": those of the usual size, and of lists within ("Racial Feats")."""
    first = under(secs, i)
    out = []
    for j in first:
        if _group(secs[j].title) or re.search(r"\bfeat (?:descriptions?|options?)$", secs[j].title, re.I):
            out += under(secs, j)
        else:
            out.append(j)
    if first and not all(j in out for j in first):
        return out
    stop = end_of(secs, i)
    more = [j for j in range(i + 1, stop) if is_title(secs[j]) and _group(secs[j].title)]
    for j in more:
        out += [k for k in under(secs, j) if k not in out]
    return sorted(set(out))


def _chapter_kind(secs, i):
    for o in over(secs, i):
        m = re.match(rf"^({KINDS})\s+feats?$", o.title.strip(" :"), re.I)
        if m:
            return shown(m.group(1)).title()
        m = BOONS.match(o.title.strip(" :"))
        if m:
            return f"{m.group('kind').title()} Boon" if m.group("kind") and m.group("kind").lower() not in ("new", "other", "more") else "Boon"
    return None
