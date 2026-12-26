"""The rules a book brings of its own: optional, variant and house rules, and new scores.

A rule without such a word in its title is known by its subject, when that is one the game
has rules for ("Crafting", "Short-Term Madness"), or as a condition that is defined there.

They are listed, with the page, for a table to read and to agree on. Nothing here is
switched on, and no file of the app reads them for its numbers.

    read_rules(secs, document)    ([row], {numbers of the sections they are made of})
"""
from __future__ import annotations

import re

import pdf_same
from pdf_layout import _slug, shown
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
# What the game's own books have a rule under the name of, and nothing besides. A title made of these words, and of small ones between them, is over a rule.
SUBJECT = re.compile(r"^(?:craft(?:ing)?|downtime|travell?(?:ing)?|exhaustion|multiclass(?:ing|ed)?|encumbrance|madness|sanity|insanity|starvation|dehydration|thirst|suffocat(?:ion|ing)|drowning|falling|flanking|initiative|dying|"
                     r"resurrection|renown|piety|loyalty|morale|hirelings?|sieges?|weather|hazards?|diseases?|identif(?:y|ying|ication)|attunement|harvest(?:ing)?|forag(?:ing|e)|hunting|gathering|gambling|chases?|advancement|"
                     r"rests?|resting|proficienc(?:y|ies)|enchanting|scribing|brewing|injur(?:y|ies)|wounds?|visibility|climate|corruption|rules?|mechanics|systems?)$", re.I)
# Only beside one of those: "Travel and Weather", "Harvesting Common Poisons".
BESIDE = re.compile(r"^(?:a|an|and|&|or|the|of|to|in|on|at|as|by|with|for|from|past|beyond|your|their|new|magic(?:al)?|items?|custom|common|weapons?|firearms?|armou?r|equipment|gear|potions?|poisons?|scrolls?|spells?|tables?|chart|"
                    r"effects?|results?|checks?|speeds?|pace|short|long|term|indefinite|instant|lingering|levels?|\d+(?:st|nd|rd|th)?|requirements?|costs?|times?|materials?|activit(?:y|ies)|conditions?|death|healing|natural|"
                    r"environmental|extreme|overland|random|creatures?|monsters?|components?|ingredients?|basics?|general|core|special|standard|reminder|using|combat|mounted|underwater|epic|optional|variant|initial|additional|complications?|successful|failed)$", re.I)
# What one is good at, or how one rests, is a part of a class or a thing; "Starting Proficiencies" is none of the book's rules.
WEAK = re.compile(r"^(?:rests?|proficienc(?:y|ies)|loyalty|morale|gathering|wounds?|climate|advancement|corruption|visibility|rules?|mechanics|systems?)$", re.I)
SAYS_A_RULE = re.compile(r"\bDC\b|\bd(?:4|6|8|10|12|20|100)\b|\b(?:[Aa]bility (?:[Ss]cores?|checks?)|levels?|saving throws?|checks?|(?:dis)?advantage|proficien\w+|(?:short|long) rests?|hit points?|half damage|modifier|speed|spell slots?|"
                         r"level(?:s)? of exhaustion|(?:gp|sp|cp|gold pieces)|bonus|feet|(?:per|each|every) (?:day|hour|week|round|turn)|\d+ (?:days?|hours?|weeks?|minutes?|rounds?)|damage|Dungeon Master|Game Master|[DG]M)\b")
ANYONE = re.compile(r"\b(?:characters?|creatures?|players?|you|crafters?|adventurers?|part(?:y|ies)|vehicles?|anyone|someone|everyone)\b", re.I)
# A rule says in one breath who, what it takes, and what comes of it: "A creature that marches longer makes a DC 10 saving throw or gains one level of exhaustion."
WHOEVER = re.compile(r"\b(?:an?|any|each|every|no|the|one|another) (?:\w+ ){0,2}?(?:characters?|creatures?|player|part(?:y|ies)|vehicle|adventurer|crafter|target|spellcaster|group)\b|\b(?:you|anyone|someone|everyone|characters|creatures|players|adventurers|vehicles|crafters)\b", re.I)
TAKES = re.compile(r"\bDC\b|\bat (?:level \d+|\d+(?:st|nd|rd|th) level)\b|\bsaving throws?\b|\bchecks?\b|\bproficien\w+|\broll\w*\b|\bd(?:4|6|8|10|12|20|100)\b|\b(?:\d[\d,]*|one|two|three|four|five|six|eight|ten|half|per|each|every|an?) (?:gp|sp|cp|gold|days?|hours?|weeks?|minutes?|miles?|feet|workdays?|workweeks?)\b", re.I)
COMES = re.compile(r"\bdamage\b|\bexhaustion\b|\b(?:dis)?advantage\b|\b(?:speed|hit points?|modifier|bonus|penalty|level|levels)\b|\b(?:gains?|loses?|fails?|failed|failure|success\w*|succeeds?|regains?|must|can|can't|cannot|may|dies|suffers?|reduced?|halved?|doubled?|requires?|creates?|crafts?|learns?|finds?|covers?)\b", re.I)
# What a tale tells happened once, to somebody by the way. "The players in the tavern" are none of those at the table.
TALE = re.compile(r"\bthe (?:players|crowd|guests|villagers|locals) (?:in|at|of|from)\b", re.I)
# What a condition does to whoever has it.
DOES = re.compile(r"\b(?:speed|(?:dis)?advantage|can't|can\u2019t|cannot|can not|incapacitated|saving throws?|attack rolls?|ability checks?|resistan\w+|immun\w+|vulnerab\w+|exhaustion)\b|\btakes? [^.]{0,40}\bdamage\b|\bhalf\b[^.]{0,20}\bhit points?\b|\b(?:loses?|regains?|reduced?) [^.]{0,30}\bhit points?\b", re.I)
# "Frozen": "A frozen creature's speed is halved." A word that says what somebody is, and what follows from it.
STATE = re.compile(r"^[A-Z][a-z]{1,14}(?:ed|en|ened|ing|ous|ic|less|bound|struck|sick)$")
SORT_WORDS = {"subject": "Rule of its own", "condition": "New condition", "optional": "Optional rule", "variant": "Variant rule", "house": "House rule", "new": "New rule", "score": "New score"}
# "Variant: Feral Elf" under a species, and "Variant Human", are kinds of a thing.
OF_ELSE = re.compile(r"\b(?:species|races?|lineages?|backgrounds?|monsters?|bestiary|creatures?|spells?|magic items?|classes)\b", re.I)


def _sort(title):
    return next((name for name, at in SORTS if at.search(title)), None)


def _breaths(text):
    """Each sentence with the one after it, "Roll a d20 for the wind. On a 1, each creature takes 1d4 cold damage", and a list with what stands over it."""
    said = re.split(r"(?<=[a-z)][.!?])\s+(?!\d+\. |- )|\n+(?!\n|\d+\. |- )", text)
    return [" ".join(said[n:n + 2]) for n in range(len(said))]


def on_subject(title, text):
    """Is this title made of the words the game has for its own rules, over a text that speaks in rules?"""
    words = re.findall(r"[\w']+", re.sub(r"\(continued\)|,? continued$", "", title, flags=re.I))
    named = [w for w in words if SUBJECT.match(w)]
    if not named or len(words) > 8 or not all(SUBJECT.match(w) or BESIDE.match(w) for w in words):
        return False
    if len(words) == 1 and WEAK.match(words[0]) or all(WEAK.match(w) for w in named) and re.match(r"(?:starting|bonus|additional|weapon|armou?r|tool)\b", title, re.I):
        return False
    # A rule is for anyone, anywhere: what a rest "here" gives, or what one smith makes for a price, belongs to that place.
    if re.search(r"\bhere\b", text[:120]) or not ANYONE.search(text) and "|---" not in text:
        return False
    if len({m.group(0).lower() for m in SAYS_A_RULE.finditer(text)}) < 2:
        return False
    # The rows of a table are what comes of the roll that stands over them.
    return "|---" in text and bool(re.search(r"(?m)^\|\s*(?:\d*d\d+|\d+)\b", text)) or any(WHOEVER.search(x) and TAKES.search(x) and COMES.search(x) and not TALE.search(x) for x in _breaths(text))


def is_state(title, text):
    """"Frozen" over "A frozen creature ...": a condition, defined where it stands."""
    word = title.strip(" .:")
    if not STATE.match(word) or len(text) > 2500:
        return False
    w = re.escape(word.lower())
    said = re.match(rf"\W*(?:(?:[A-Z][\w ,']{{0,60}} )?(?:an? {w} (?:creature|character|target)\b|(?:a|the) (?:creature|character|target) (?:that is|who is|is|becomes) {w}\b|(?:while|when) {w}\b|{w} (?:creatures|characters)\b))", text, re.I)
    return bool(said) and bool(DOES.search(text))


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
        # A spell may be called "Fumble", and what a class gives at some level "Crafting".
        if not sort and not (home and OF_ELSE.fullmatch(home.strip(" .:"))) and not s.level and not re.search(r"\bCasting Time\b", s.text[:400]):
            words = " ".join(secs[k].text for k in range(i, min(stop, i + 40)))
            sort = "condition" if is_state(s.title, s.text) else "subject" if on_subject(s.title, words) else None
        if not sort or sort == "variant" and any(OF_ELSE.search(a.title) for a in above[:2]) or stop - i > 60:
            continue
        if sort == "subject":                             # what has a rule's own title further on is that rule
            stop = next((k for k in range(i + 1, stop) if is_title(secs[k]) and not secs[k].box and _sort(secs[k].title)), stop)
        mine = [k for k in range(i, stop) if k not in taken and not (sort == "subject" and k > i and secs[k].box and is_title(secs[k]) and _sort(secs[k].title))]
        parts = paragraphs([secs[k] for k in mine])
        text = text_of(parts)
        if len(re.sub(r"\W", "", text)) < 60 or re.match(r"^\W*(?:prerequisite|level \d+\b)", text, re.I):
            continue
        if sort == "new" and len({x.prose[:80] for x in secs if x.title == s.title and is_title(x)}) > 2:
            continue                                      # "New Actions" of one creature, and others of the next
        if sort == "new" and not TO_A_PLAYER.search(text):
            continue                                      # "The New Rules of the House" may be a story
        record = {"sort": sort, "says": SORT_WORDS[sort], "on": False, "text": text}
        rows.append({**row(s.title, text, s.page, record, [], document), "last": max(secs[k].ends for k in mine), "home": shown(home), "made": mine})
        used.update(mine)
    # A title that comes again under every land or town is a part of what the book says of each, and no rule of its own.
    again = {}
    for r in rows:
        if r["record"]["sort"] == "subject":
            again.setdefault(_slug(r["title"]), []).append(r["home"])
    rows = [r for r in rows if r["record"]["sort"] != "subject" or len(set(again[_slug(r["title"])])) < 4]
    used = {k for r in rows for k in r.pop("made")}      # what is left out goes back to the text nobody took
    rows = pdf_same.once(rows)                            # a condition printed beside each creature that brings it is one rule
    # "Weather" in one land and "Weather" in the next: each is named with what it stands under.
    homes = {}
    for r in rows:
        homes.setdefault(r["title"], set()).add(r["home"])
    for r in rows:
        home = r.pop("home")
        if len(homes[r["title"]]) > 1 and home and home != r["title"]:
            r["record"]["of"] = home
            r["title"] = r["record"]["name"] = f"{r['title']} ({home})"
            r["id"] = r["record"]["id"] = _slug(r["title"])
    return rows, used
