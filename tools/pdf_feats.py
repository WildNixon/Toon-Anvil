"""Feats, in the wording of 2014 and of 2024.

Most feats ask for nothing, so "Prerequisite" is only one sign. A feat is told by

    its own line      "General Feat (Prerequisite: Level 4+)"
    its place         one of several titles alike under "Feats"
    its two labels    "Prerequisite:" and "Benefit:", as feats have been printed since they were
                      first made, whatever the book calls them (talents, boons, gifts)
    what it asks      a prerequisite that is no level of a class, and benefits
    its neighbours    a title just like those of the feats before and after it, with benefits

    read_feats(secs, document)   ([row], {numbers of the sections they are made of})
"""
from __future__ import annotations

import re

from pdf_chapters import FEATS, LISTS, OWN_KIND
from pdf_layout import ANY_CLASS, GENERIC, JUNK, _flat, shown
from pdf_parts import bold_entries, end_of, is_title, over, paragraphs, row, text_of, under

KINDS = r"origin|general|epic boon|fighting style|racial|species|background|class|skill|combat|weapon|armou?r|magic|dragonmark|lineage|heroic|half|minor|major|greater|lesser|regional|martial|technical|vocational"
# "Origin Feat", "General Feat (Prerequisite: Level 4+)", at the head of the text.
LINE = re.compile(rf"^[*_]*(?:(?P<kind>{KINDS})\s+)?feat\b[*_]*(?:\s*[,:]\s*(?P<after>{KINDS}))?\s*(?:\(?\s*(?:prerequisites?|requires?)\s*:?\s*(?P<needs>[^)\n]*?)\s*\)|(?=\s*$|\s+[A-Z]))[*_.]*\s*", re.I)
NEEDS = re.compile(r"^[*_(]*(?:prerequisites?|requirements?|requires)\**\s*[:.]\**\s*", re.I)
OF_A_CLASS = re.compile(rf"\b(?:{ANY_CLASS})\b(?! (?:spell|cantrip))|\bpact of the\b|\b\d+(?:st|nd|rd|th)[- ]level\b(?! (?:character|spell|or (?:higher|above|later|more)))|\bfeature\b", re.I)
BENEFITS = re.compile(r"\bfollowing benefits?\b|\bincrease (?:your|one)\b[^.]{0,80}\b(?:score|by 1|by one)\b|\bscore increases? by 1\b|\byou (?:gain|learn|have|can|know|become|are|also|don't|no longer|may|get|take|ignore|must)\b|\byour?\b", re.I)
# What only a feat asks: a score, a proficiency, spellcasting of any kind, or another feat. What a class lets one choose asks for a level or a part of the class.
OF_ANYONE = re.compile(r"^(?:(?:an? )?(?:Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma)\b(?:,? (?:or|and) \w+)*(?: score)?(?: of)? \d+(?: or (?:higher|more|greater|above))?"
                       r"|(?:the )?(?:ability|capacity) to cast (?:at least )?(?:one|an?|any|\w+ level) .*\bspells?\b|proficien(?:cy|t) (?:in|with)\b(?!.*\blevel\b)|(?:the )?spellcasting(?: or pact magic)?(?: class)? feature$|[^.;]{3,50} feat$)", re.I)
# Over what a class lets one choose.
TO_CHOOSE = re.compile(r"\b(?:invocations?|infusions?|metamagic|maneuvers?|discover(?:y|ies)|exploits?|fighting styles?|mutagens?|runes?|disciplines?|arcane shots?)\b", re.I)
BENEFIT = re.compile(r"(?:^|\n)\W*Benefits?\W{0,3}[.:]")
STRONG = re.compile(r"\bfollowing benefits?\b|\b(?:increase|increases)\b[^.]{0,90}\bby 1\b", re.I)
# How to use feats, and not one of them.
ABOUT = re.compile(r"^(?:(?:using|about|choosing|gaining|taking|what (?:is|are)|parts of|creating|designing|reading|building)\b.*|.*\bfeats?(?: (?:descriptions?|list|table|options?|by .*))?|.*\bprerequisites?|"
                   r"repeatable.*|category|benefits?|introduction|sidebar.*|(?:(?:feat|talent|the|your|new) )*name)$", re.I)


# "Epic Boons" over "Boon of ..." after "Boon of ...": feats by another word, given past the last level.
BOONS = re.compile(r"^(?:(?P<kind>new|epic|mythic|legendary|divine|greater|lesser|other|more)\s+)*boons$", re.I)


GIVEN_LATE = ("epic", "mythic", "legendary", "divine")
IN_RULES = re.compile(r"\b\d*d\d+\b|\bsaving throws?\b|\bability (?:scores?|checks?)\b|\b(?:Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma)\b|\bhit points?\b|\bproficien\w+|\bspeed\b|\bprerequisites?\b"
                      r"|\b(?:dis)?advantage\b|\bresistan\w+ to\b|\b(?:attack|damage) rolls?\b|\b(?:bonus action|reaction)\b|\b(?:long|short) rest\b|\bDC \d|\bArmor Class\b|\bspell slots?\b|\bcantrips?\b")


# "Classic Feats", "Feats of the Marsh": feats in the plural are a chapter, and no name.
ANY_FEATS = re.compile(r"^(?!(?:using|about|choosing|gaining|taking|creating|designing|reading|building|no|without)\b)(?:[\w'\u2019-]+ ){1,3}feats$|^feats (?:of|for|from) (?:[\w'\u2019-]+ ?){1,4}$", re.I)


def _group(title):
    """Is this the title over a chapter of feats?"""
    return FEATS.match(title.strip(" :")) or BOONS.match(title.strip(" :")) or ANY_FEATS.match(title.strip(" :"))


def _labelled(secs, i):
    """(does it say what it asks, does it have its benefit under a label) of the entry under title i."""
    stop = end_of(secs, i)
    if stop - i > 12:
        return False, False
    mine = secs[i:stop]
    text = "\n".join(p for s in mine for kind, p in s.parts if kind == "p")
    asks = any(re.fullmatch(r"prerequisites?", s.title.strip(" .:"), re.I) for s in mine[1:]) or bool(re.search(r"(?:^|\n)\W*Prerequisites?\W{0,3}[.:]", text))
    gives = sum(1 for s in mine[1:] if re.fullmatch(r"benefits?", s.title.strip(" .:"), re.I)) + len(BENEFIT.findall(text))
    # A title over several of them ("Goblin" over the feats of goblins) is none itself.
    return asks, gives == 1 and bool(mine[0].parts)


def _two_labels(secs):
    """The entries printed with "Prerequisite" and "Benefit", and those set just so beside them that ask for nothing."""
    alike = {}
    for i, s in enumerate(secs):
        if is_title(s) and not s.box and not re.fullmatch(r"(?:benefits?|prerequisites?)", s.title.strip(" .:"), re.I) and not ABOUT.match(s.title.strip(" :")) and not _group(s.title):
            asks, gives = _labelled(secs, i)
            if gives and not _other(s, among=True) and not any(TO_CHOOSE.search(o.title) for o in over(secs, i)[:2]):
                alike.setdefault(round(s.rank, 1), []).append((i, asks))
    # Baths in a bath house have their "Benefit" too: something of the kind must ask for something.
    return {i for those in alike.values() if sum(1 for _, asks in those if asks) >= max(2, 0.15 * len(those)) for i, _ in those}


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
    told, labelled = {}, _two_labels(secs)
    for i, s in enumerate(secs):
        if i in labelled:
            told[i] = _read(s)
            placed.add(i)
            continue
        if not is_title(s) or s.box and len(s.text) < 80 or GENERIC.match(s.title) or JUNK.match(s.title) or LISTS.search(s.title) and not NEEDS.match(s.text) or _group(s.title):
            continue
        told[i] = _read(s)
        if told[i]["line"]:
            placed.add(i)
        elif told[i]["needs"] and _of_anyone(secs, i, told[i]):
            asked.add(i)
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
        if not FEATS.match(s.title.strip(" :")) and not BOONS.match(s.title.strip(" :")) and not beside:
            # "Mythic Feats" may hold what the book says of its own kind of feats too, so there each must look like one.
            good = [j for j in good if told[j]["needs"] or told[j]["line"] or STRONG.search(_all(secs, j))]
        boons = BOONS.match(s.title.strip(" :"))
        if boons and (boons.group("kind") or "").lower() not in GIVEN_LATE:
            # The boons of a story are its thanks, and they speak to "you" as well: a boon that is a feat is named one, or speaks in rules.
            good = [j for j in good if re.match(r"(?:\w+ )?boon\b", secs[j].title, re.I) or IN_RULES.search(_all(secs, j))]
        if len(good) > 4 and len(good) >= 0.8 * len(kids):
            # Among so many feats, one that speaks of cantrips or of a casting time is a feat too, and no spell.
            good = [j for j in kids if _is_feat(secs, j, told[j], among=True)]
        if len(good) >= 2 and len(good) >= 0.6 * len([j for j in kids if not ABOUT.match(secs[j].title)]) or len(kids) == len(good) == 1:
            placed.update(good)
    # A feat may ask for another feat, by its name.
    while True:
        called = {_flat(secs[i].title) for i in placed | asked}
        more = {i for i, x in told.items() if i not in placed | asked and x["needs"] and len(x["needs"]) < 60 and _flat(x["needs"]) in called and not secs[i].level and _is_feat(secs, i, x, among=True)}
        if not more:
            break
        asked |= more
    # A document with a prerequisite or two among many alike: the ones beside them, set just so.
    sure = placed | asked
    for style in {secs[i].style for i in sure}:
        near = [i for i in told if secs[i].style == style]
        those = [i for i in near if i in sure]
        if len(those) < 2:
            continue
        # Among many feats set alike, the few that stand between them are feats too, whatever words they use.
        between = [i for i in near if those[0] < i < those[-1]]
        dense = len(those) >= 6 and len([i for i in between if i in sure]) >= 0.7 * len(between)
        for i in near:
            if dense and i in between and i not in sure and _amid(secs, near, i, sure) and not secs[i].level and _is_feat(secs, i, told[i], among=True) and not OF_A_CLASS.search(told[i]["needs"] or ""):
                placed.add(i)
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


def _amid(secs, near, i, sure):
    """Is there a feat right before this title and one right after it (or one title further), all under the same chapter?"""
    at, home = near.index(i), next(iter(over(secs, i)), None)
    sides = near[max(0, at - 2):at], near[at + 1:at + 3]
    return all(any(k in sure and next(iter(over(secs, k)), None) is home for k in side) for side in sides)


def _of_anyone(secs, i, said):
    """Does it ask for what only a feat asks, and give something to whoever takes it?"""
    text = _all(secs, i)
    return bool(OF_ANYONE.match(said["needs"].strip(" *_"))) and bool(BENEFITS.search(text)) and not _other(secs[i], among=True) and not secs[i].level \
        and not any(TO_CHOOSE.search(o.title) for o in over(secs, i)[:2]) and len(said["needs"]) < 160


def _all(secs, i):
    return " ".join(secs[k].text for k in range(i, end_of(secs, i)))[:4000]


def _other(s, among=False):
    # One is attuned to a thing, and the line of its kind says so. A feat may speak of attunement and of a shield in its text.
    if re.match(r"\W*magic item\b|[^.\n(]{0,60}\(\W*requires attunement\b", s.text, re.I) or not re.search(r"\bfollowing benefits?\b", s.text[:400], re.I) and re.search(
            r"\b(?:while|when) (?:you are |you're )?(?:attuned to|holding|wearing|wielding) this (?:item|weapon|shield|armou?r|ring|cloak)\b", s.text[:300], re.I):
        return True
    return bool(OWN_KIND.match(s.text)) and not (among and not re.match(r".{0,80}\bCasting Time\s*:", s.text, re.S)) or bool(re.search(r"\bArmor Class\s+\d|\bHit (?:Dice|Points)\b\s*[:\d]", s.text[:400]))


def _is_feat(secs, i, said, among=False):
    s = secs[i]
    text = _all(secs, i)
    # "Kilnborn Traits" are those of a people, where no benefits are counted under them as under a feat.
    return not ABOUT.match(s.title.strip(" :")) and not (re.search(r"traits$", s.title, re.I) and not re.search(r"\bfollowing benefits?\b", text, re.I)) and len(text) > 20 and bool(BENEFITS.search(text)) and not _other(s, among) \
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
