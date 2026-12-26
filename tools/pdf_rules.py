"""The rules a book brings of its own: optional, variant and house rules, and new scores.

They are listed, with the page, for a table to read and to agree on. Nothing here is
switched on, and no file of the app reads them for its numbers.

    read_rules(secs, document)    ([row], {numbers of the sections they are made of})
"""
from __future__ import annotations

import re

from pdf_parts import end_of, is_title, over, paragraphs, row, text_of

SORTS = (
    ("optional", re.compile(r"\boptional\b(?=.{0,30}\b(?:rules?|system|mechanics?|class features?|:|\())|\brules?\b.{0,12}\boptional\b|\boptional:", re.I)),
    # "Falling Hook Variant: ..." is a kind of trap.
    ("variant", re.compile(r"^\W*variant(?: rules?)?\s*[:.\u2013\u2014-]|\bvariant rules?\b|\b(?:rules?|system) variants?\b|\balternat(?:e|ive) rules?\b|\(variant\)", re.I)),
    ("house", re.compile(r"\bhouse ?rules?\b|\bhomebrew rules?\b|\btable rules?\b|\bcampaign rules?\b", re.I)),
    ("new", re.compile(r"\bnew (?:ability scores?|rules?|mechanics?|scores?|conditions?|actions?|skills?|statistics?|combat (?:options|rules))\b|\bnew stat\b|\b(?:additional|special|setting|extra) rules\b", re.I)),
)
# A new score is known by what is done with it, not by its name.
SCORE = re.compile(r"\b(?:has|have|gains?|adds?|roll|begins? with|starts? with|track)\b[^.]{0,60}\b(?:new|seventh|additional|extra|another) (?:ability )?(?:score|ability|statistic)\b"
                   r"|\b(?:this|the) (?:new |seventh |additional )(?:ability )?(?:score|ability|statistic)\b|\bseventh ability\b", re.I)
# The title of a chapter of rules is made of words for rules and for what was done to them, and of nothing else: "Rules", "New Rules and Changes".
A_RULE = r"rul(?:es?|ings?)|mechanics|systems"
CHANGED = r"chang\w+|clarif\w+|updat\w+|errata|tweak\w*|rulings?|additions?|revis\w+|modif\w+|amend\w+|adjust\w+|expan\w+|options|variants|modules"
GROUP = re.compile(rf"^(?:(?:the|new|additional|special|setting|house|home ?brew|homebrew|optional|variant|table|campaign|extra|other|more|and|&|or|{CHANGED})\W+)*(?:{A_RULE})(?:\W+(?:and|&|or|new|other|{A_RULE}|{CHANGED}))*$"
                   r"|^(?:new|optional|variant) (?:mechanics|systems|conditions|actions|skills)$", re.I)
TO_A_PLAYER = re.compile(r"\byour?\b|\bd(?:4|6|8|10|12|20|100)\b|\bDC\b|\b(?:ability|saving throws?|scores?|checks?|bonus action|initiative|advantage|proficien\w+|short rest|long rest)\b", re.I)
SORT_WORDS = {"optional": "Optional rule", "variant": "Variant rule", "house": "House rule", "new": "New rule", "score": "New score"}
# "Variant: Feral Elf" under a species, and "Variant Human", are kinds of a thing.
OF_ELSE = re.compile(r"\b(?:species|races?|lineages?|backgrounds?|monsters?|bestiary|creatures?|spells?|magic items?|classes)\b", re.I)


def _sort(title):
    return next((name for name, at in SORTS if at.search(title)), None)


def _chapter_sort(secs, home):
    """What the rules under a chapter's title are, where the title says it: the book's own, when the title speaks of new or changed rules and most of its parts speak in rules."""
    title = home.title.strip(" .:")
    if not GROUP.match(title):
        return None
    sort = _sort(title)
    if sort or not re.search(rf"\b(?:{CHANGED})\b", title, re.I):
        return sort
    at = next(k for k, s in enumerate(secs) if s is home)
    parts = [secs[k] for k in range(at + 1, end_of(secs, at)) if is_title(secs[k]) and not secs[k].box]
    return "new" if len(parts) > 1 and sum(1 for x in parts if TO_A_PLAYER.search(x.text)) >= 0.6 * len(parts) else None


def read_rules(secs, document="", taken=()):
    rows, used = [], set()
    for i, s in enumerate(secs):
        if i in used or i in taken or not is_title(s) or len(s.title) > 90:
            continue
        above = over(secs, i)
        home = above[0].title if above else ""
        sort = _sort(s.title)
        stop = end_of(secs, i)
        inner = [k for k in range(i + 1, stop) if is_title(secs[k]) and not secs[k].box]
        if GROUP.match(s.title.strip(" .:")) and inner:
            continue                                      # a chapter of rules: each of them is taken by itself
        if not sort and home:
            sort = _chapter_sort(secs, above[0])
        if not sort and re.search(r"\b(?:score|abilit(?:y|ies)|statistics?)\b", f"{s.title} {home}", re.I) or not sort and SCORE.search(s.text[:600]):
            sort = "score" if SCORE.search(s.text[:900]) else None
        if not sort or sort == "variant" and any(OF_ELSE.search(a.title) for a in above[:2]) or stop - i > 60:
            continue
        mine = [k for k in range(i, stop) if k not in taken]
        parts = paragraphs([secs[k] for k in mine])
        text = text_of(parts)
        if len(re.sub(r"\W", "", text)) < 60 or re.match(r"^\W*(?:prerequisite|level \d+\b)", text, re.I):
            continue
        if sort == "new" and not TO_A_PLAYER.search(text):
            continue                                      # "The New Rules of the House" may be a story
        record = {"sort": sort, "says": SORT_WORDS[sort], "on": False, "text": text}
        rows.append({**row(s.title, text, s.page, record, [], document), "last": max(secs[k].ends for k in mine)})
        used.update(mine)
    return rows, used
