"""Species and backgrounds, in the wording of 2014 and of 2024.

Both are told by their labelled lines, and never by one of them alone: a feat too
can say "Ability Score Increase", and a monster has a Speed.

    a species      Size and Speed, with Ability Score Increase or Creature Type; or a title "X Traits"
                   over an age or an ability score increase, where size and speed are those of others
    a lineage      an Ability Score Increase of its own, with a trait or more, printed away from its species
    a background   Skill Proficiencies, with a tool, a language, equipment, a feat,
                   ability scores or a feature, and nothing that only a class has

    read_species(secs, document), read_backgrounds(secs, document)
        ([row], {numbers of the sections they are made of})
"""
from __future__ import annotations

import re

from pdf_feats import first_feat
from pdf_layout import ANY_CLASS, GENERIC, _flat, dice_of, shown
from pdf_parts import bold_entries, end_of, is_title, labels_in, over, paragraphs, row, text_of

SPECIES = {
    "increase": r"ability score (?:increases?|improvements?|modifiers?)|ability scores? increases?", "creatureType": r"creature type|type", "size": r"size", "speed": r"speed",
    "age": r"age|life ?span", "alignment": r"alignment", "languages": r"languages?|language proficienc(?:y|ies)", "vision": r"(?:superior )?darkvision",
}
TRAITS = re.compile(r"\s+(?:racial |species |heritage |lineage )?(?:traits?|features?)$", re.I)
# Over a whole chapter of them, and the name of none.
CHAPTER = re.compile(r"^(?:chapter .*|part .*|(?:new |playable |character |player |homebrew |more |other )*(?:races?|species|ancestr(?:y|ies)|heritages?|lineages?|folk|peoples?|"
                     r"(?:advanced |custom |variant )?backgrounds?|origins?|(?:race|species|racial|background|player|character) (?:options?|descriptions?|traits?)|traits?))$", re.I)
# The signs of a class or of a creature, as labels: "the challenge of the climb" and "her armor class" in a sentence are none.
CLASS_ONLY = re.compile(r"(?i:\b(?:Armou?r|Weapons?|Armor Training|Weapon Training)\W{1,4}(?:None|All|Light|Simple|Martial)\b|\bHit (?:Dice|Die|Point Die)\s*:|\bHit Points at\b|\bSaving Throws?:)"
                        r"|\bHit (?:Dice|Die|Point Die)\b|\b(?:Armor Class|ARMOR CLASS|Challenge|CHALLENGE)\s*:?\s*\d")

BACKGROUND = {
    "abilityScores": r"ability scores?(?: increases?)?", "feat": r"(?:origin )?feat|talent",
    "skillProficiencies": r"skill proficienc(?:y|ies)|skills", "toolProficiency": r"tool proficienc(?:y|ies)|tools?|additional proficienc(?:y|ies)",
    "languages": r"languages?|language proficienc(?:y|ies)", "equipment": r"(?:suggested |starting )?equipment", "feature": r"(?:background )?feature",
}
# How such a thing is made up, and none of them.
CREATING = re.compile(r"\bparts of\b|^(?:creating|customi[sz]ing|building|choosing|using|about)\b|\ban? (?:background|species|race)\b", re.I)
A_BLOCKS_LINE = re.compile(r"(?:armou?r class|hit points|speed|challenge)\W+\d", re.I)         # the line of a stat block over its "Skills" is no name
# Smaller parts of a background, whatever the size of their titles.
ITS_PART = re.compile(r"^(?:feature\b|background feature|variant feature|suggested |personality|ideals?$|bonds?$|flaws?$|speciali[sz]|adventures and|variant\b|origins?$|"
                      r"d\d+\b|(?:roleplaying|connection|memento)s?\b)", re.I)


def _size_of(text):
    found = re.findall(r"\b(Tiny|Small|Medium|Large)\b", text or "", re.I)
    return " or ".join(dict.fromkeys(x.capitalize() for x in found)) or None


def _speed_of(text):
    m = re.search(r"(\d+)\s*(?:feet|foot|ft)", text or "", re.I)
    if m:
        return f"{m.group(1)} feet"
    m = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:m|met(?:re|er)s?)\b", text or "", re.I)      # 1.5 metres are 5 feet in every such book
    return f"{round(float(m.group(1).replace(',', '.')) / 1.5) * 5} feet ({m.group(1)} metres)" if m else None


OF_A_KIND = re.compile(r"^\W*(?:(?:you|your)\b.{0,60}\b|an? |the )?(?:aberration|beast|celestial|construct|dragon|elemental|fey|fiend|giant|humanoid|monstrosity|ooze|plant|undead)", re.I)
TO_YOU = re.compile(r"^\W*(?:\d|tiny\b|small\b|medium\b|large\b)|\byour?\b", re.I)


def _over(secs, i):
    """The titles over title i. What stands in a box has the box's own title over it."""
    if not secs[i].box:
        return over(secs, i)
    own = next((secs[j] for j in range(i - 1, -1, -1) if secs[j].box == secs[i].box and is_title(secs[j]) and secs[j].rank > secs[i].rank + 0.1), None)
    return [own] if own else over(secs, i)


def read_species(secs, document=""):
    rows, taken = [], set()
    for i, s in enumerate(secs):
        if i in taken or not is_title(s):
            continue
        own = labels_in(_apart(_until_title(secs, i)), SPECIES)
        if CREATING.search(s.title) or not _is_species(own) and not (_has_traits(secs, i, own) or _is_lineage(secs, i, own)):
            continue
        at = i
        name = OF_ITS_KIND.sub("", TRAITS.sub("", shown(s.title)))
        home = next((o for o in _over(secs, i) if not CHAPTER.match(o.title) and not re.search(r"\bnames$", o.title, re.I)), None)
        # "Kilnborn Traits", or only "Traits", under "Kilnborn".
        if TRAITS.search(s.title) or re.fullmatch(r"(?:racial |species )?traits?", s.title, re.I):
            j = next((j for j in range(i - 1, -1, -1) if secs[j] is home), None) if home else None
            if j is not None and j not in taken and (_flat(name) in ("traits", "racialtraits", "speciestraits") or _alike(home.title, name)):
                at, name = j, shown(home.title)
        if CHAPTER.match(name) or not name:
            continue
        stop = first_feat(secs, i, end_of(secs, at), lines_only=True)
        # A second one within the first ("Elf" and "Dwarf" under a title nobody took for a chapter's) is not swallowed.
        inner = [k for k in range(max(at, i) + 1, stop) if is_title(secs[k]) and _is_species(labels_in(_until_title(secs, k), SPECIES))]
        if inner:
            stop = min(k for k in inner)
            back = [o for o in over(secs, stop) if o is not secs[at]]
            stop = min([stop, *(j for j in range(i + 1, stop) if secs[j] in back)])
        mine = [secs[k] for k in range(at, stop) if not (secs[k].box and secs[k].box != secs[at].box)]
        parts = paragraphs(mine)
        said = labels_in(_apart(parts), SPECIES)
        # The traits are the names in bold from the first label on.
        entries = bold_entries(parts)
        first = next((n for n, e in enumerate(entries) if any(re.fullmatch(p, e["name"], re.I) for p in SPECIES.values())), 0)
        traits = [e for e in entries[first:] if not re.fullmatch(rf"{SPECIES['creatureType']}|{SPECIES['size']}|{SPECIES['speed']}", e["name"], re.I)
                  and not re.fullmatch(rf"{re.escape(name)}\s+(?:traits?|lineages?)", e["name"], re.I)]
        record = {"creatureType": (said.get("creatureType") or "").split(".")[0].strip() or None, "size": _size_of(said.get("size")),
                  "speed": _speed_of(said.get("speed")), "traits": traits, "text": text_of(parts),
                  "ruleset": "2024" if said.get("creatureType") and not said.get("increase") else "2014"}
        missing = [w for w, v in (("size", record["size"]), ("speed", record["speed"]), ("creature type", record["creatureType"])) if not v]
        rows.append({**row(OF_ITS_KIND.sub("", name), record["text"], secs[at].page, record, missing, document), "last": max(x.ends for x in mine), "at": at})
        taken.update(k for k in range(at, stop) if secs[k] in mine)
    rows = sorted(rows + _templates(secs, taken, document), key=lambda r: r["at"])
    for r in rows:
        del r["at"]
    return rows, taken


# What is laid over a creature that somebody plays already. The word stands after the name, before it, or in brackets with how it is come by.
TEMPLATE = (re.compile(r"^(?P<name>.{2,50}?)\s*[\[(]\s*(?:(?P<how>[^\])]*?)\s+)?template\b\s*:?\s*(?P<got>[^\])]*)[\])]$", re.I),
            re.compile(r"^(?:(?P<how>[A-Za-z][\w' -]{0,24}?)\s+)?template\s*[:\u2013\u2014-]\s*(?P<name>.{2,50})$", re.I),
            re.compile(r"^(?P<name>.{2,50}?)\s+template$", re.I))
A_STEP = re.compile(r"^\W*(?:level\b|\d{1,2}(?:st|nd|rd|th)\b)", re.I)


def _template(title):
    """(name, how it is come by) of a title that names a template, or None."""
    for form in TEMPLATE:
        m = form.match(title.strip())
        if m:
            said = m.groupdict()
            return m.group("name").strip(" :-\u2013\u2014"), shown(said.get("got") or said.get("how") or "")
    return None


def _for_a_player(mine, traits):
    """Does the template speak to whoever plays the creature? One for the DM's foes speaks of "the creature", and has no levels to grow by."""
    leveled = any(kind == "table" and sum(1 for r in p[1:] if r and A_STEP.match(r[0])) > 1 for x in mine for kind, p in x.parts)
    to_you = [e for e in traits if re.search(r"\byour?\b", e["text"], re.I)]
    return leveled or bool(traits) and len(to_you) >= 0.5 * len(traits)


def read_templates(secs, document=""):
    """([row], {numbers of their sections}), before anything else is read: a template's table of levels is no class's."""
    taken = set()
    rows = _templates(secs, taken, document)
    for r in rows:
        del r["at"]
    return rows, taken


def _templates(secs, taken, document):
    """A template is told by its tag, and by the traits it adds under a title of their own."""
    rows = []
    for i, s in enumerate(secs):
        m = _template(s.title) if is_title(s) and i not in taken else None
        stop = end_of(secs, i) if m else i
        if not m or any(k in taken for k in range(i, stop)) or stop - i > 80 or not any(is_title(k) and TRAITS.search(k.title) for k in secs[i + 1:stop]):
            continue
        mine = [secs[k] for k in range(i, stop) if not (secs[k].box and secs[k].box != s.box)]
        parts = paragraphs(mine)
        entries = bold_entries(parts)
        first = next((n for n, e in enumerate(entries) if TRAITS.search(e["name"])), -1)
        if not _for_a_player(mine, entries[first + 1:]):
            continue
        record = {"template": m[1] or True, "creatureType": None, "size": None, "speed": None, "traits": entries[first + 1:], "text": text_of(parts), "ruleset": "2014"}
        rows.append({**row(m[0], record["text"], s.page, record, [], document), "last": max(x.ends for x in mine), "at": i})
        taken.update(k for k in range(i, stop) if secs[k] in mine)
    return rows


OF_ITS_KIND = re.compile(r"^(?:race|species|lineage|ancestry|heritage)\s*[-\u2013\u2014:]\s*(?=\S)", re.I)       # "Race - Kilnborn"


# A sentence that is one of these words and nothing else is a label, wherever the page has it.
IN_THE_LINE = re.compile(r"(?<=[.!?)]) (?=(?:Ability Score Increase|Creature Type|Age|Alignment|Size|Speed|Languages|(?:Superior )?Darkvision)\. [A-Z])")
# "Ability Score Increase (recommended).", "Speed \u2013 your walking speed": labels with a word beside them, or a dash after them.
SAID_BESIDE = re.compile(r"(?m)^((?:- )?\**(?:Ability Score (?:Increase|Improvement)s?|Size|Speed|Age|Alignment|Languages?))\s*(?:\([a-z][\w ,]{2,30}\)(?=\s*[.:])|(?= ?[\u2013\u2014] )[ ]?[\u2013\u2014])", re.I)


def _apart(parts):
    """"Creature Type. Fey Size. Your size is Medium.": two labels that the page set on one line, each on its own."""
    def cut(p):
        p = re.sub(r"(?<=[\w.)]) (?=(?:Size|Speed)\. Your\b)", "\n", p)
        p = IN_THE_LINE.sub("\n", re.sub(r" (?=Ability Score Increase(?: \([a-z ]+\))?\. (?:Your|You|One|Two|Increase)\b)", "\n", p))
        return SAID_BESIDE.sub(lambda m: m.group(1) + ("" if ")" in m.group(0) else "."), p)
    out = []
    for kind, p in parts:
        p = cut(p) if kind == "p" else p
        # A label with a line to itself, and what it says in the next.
        if kind == "p" and out and out[-1][0] == "p" and re.fullmatch(r"(?:- )?\**(?:Ability Score (?:Increase|Improvement)s?|Size|Speed|Age|Alignment|Languages?)\W{0,4}", out[-1][1], re.I) and not p.startswith(("**", "- ")):
            out[-1] = (kind, f"{out[-1][1].rstrip()} {p}")
        else:
            out.append((kind, p))
    return out


RAISED = re.compile(r"\byour?\b[^.]{0,90}\b(?:scores?|by)\b[^.]{0,60}\b(?:\d|one|two)\b|\b(?:one|two|an) (?:other |different )?ability scores?\b[^.]{0,60}\bby\b", re.I)


def _has_traits(secs, i, said):
    """"Marshborn Traits" over an age or an increase and another such label: a species whose size or speed is not said, or is said to be another's."""
    title = secs[i].title
    if not re.search(r"\btraits?$", title.strip(" .:"), re.I) or _template(title) or secs[i].box:
        return False
    told = set(said) - {"creatureType"}
    grows = "increase" in told and RAISED.search(said["increase"]) or "age" in told and re.search(r"\b(?:you|adult\w*|matur\w*|live|years?|lifespans?|age)\b", said["age"], re.I)
    return bool(grows) and len(told) > 1 and bool(re.search(r"\byour?\b", secs[i].prose, re.I))


# Over a people, or in its name.
OF_FOLK = re.compile(r"\b(?:sub-?)?(?:races?|racial|species|ancestr(?:y|ies)|heritages?|lineages?|bloodlines?|folk|peoples?)\b", re.I)


def _is_lineage(secs, i, said):
    """An increase of its own under a title of its own, with a trait after it: a lineage, that says neither size nor speed. A feat says what one gains by it, a background what one is good at."""
    parts = _apart(_until_title(secs, i))
    text = text_of(parts)
    m = re.search(r"(?m)^\W*Ability Score Increases?\b", text)
    if not m or not RAISED.match(said.get("increase", "")) and not RAISED.search(said.get("increase", "")[:160]) or secs[i].level or secs[i].box:
        return False
    if re.search(r"\bprerequisite|\bfollowing benefits?\b|\bskill proficienc(?:y|ies)\W{0,3}:|\bfeats?\b|\bmaximum of (?:20|30)\b|\bCasting Time\b|\b(?:at|reach) \d+(?:st|nd|rd|th) level, (?:your|one) ", text[:3000], re.I):
        return False
    # A blessing or a mark may raise a score too. A people is told by its title, by the chapter it stands in, or by what is said of age, size or tongue.
    if not (TRAITS.search(secs[i].title) or any(OF_FOLK.search(o.title) for o in _over(secs, i)) or OF_FOLK.search(secs[i].title) or {"age", "size", "speed", "languages", "creatureType"} & set(said)):
        return False
    after = text[m.end():]
    return len(re.findall(r"(?m)^\W*(?:[A-Z][\w'\u2019-]*(?: (?:of|the|and|to|in|a|[A-Z][\w'\u2019-]*)){0,5})[.:]\**\s+[A-Z]", after)) >= 1 and bool(re.search(r"\byou\b", after, re.I))


def _is_species(said):
    # A story about a people has such labels too, but it does not speak to whoever plays one.
    if "increase" not in said and not (OF_A_KIND.match(said.get("creatureType", "")) and TO_YOU.search(said.get("size", "")) and TO_YOU.search(said.get("speed", ""))):
        return False
    return "size" in said and "speed" in said and bool(_size_of(said["size"])) and bool(_speed_of(said["speed"])) \
        and ("increase" in said or "creatureType" in said) and len(said) >= 3


def _alike(a, b):
    """"Reed Wardens" over "Reed Warden Traits", "Kilnbodies" over "Kilnbody Traits"."""
    a, b = (re.sub(r"(?:ies|es|s|y)$", "", _flat(x)) for x in (a, b))
    return bool(a and b) and (a in b or b in a)


def _until_title(secs, i):
    """The parts right under title i: its own, those of names in the line, and of the small titles that are labels."""
    mine = [secs[i]]
    for s in secs[i + 1:]:
        if is_title(s) and (s.rank >= secs[i].rank - 0.1 or not any(re.fullmatch(p, s.title.strip(" .:"), re.I) for p in (*SPECIES.values(), *BACKGROUND.values()))):
            break
        mine.append(s)
    return paragraphs(mine)


def _begins(secs, i):
    return " ".join(f"{x.title} {x.text}" for x in secs[i:min(i + 12, end_of(secs, i))])[:4000]


def _purse(text):
    """The equipment to its last coin: the story may go on right after it."""
    m = re.match(r"(.*\b\d+ ?gp\b[).]*)\s+(?=(?:[A-Z][a-z']*|A) )", text or "", re.I | re.S)
    return m.group(1) if m else text


PERSON = re.compile(rf"^\W*(?:[A-Z][\w'-]+[ /]){{1,4}}(?:{ANY_CLASS})\b\W*(?:(?:level )?\d+(?:st|nd|rd|th)?(?: level)?\b\W*)?(?:$|(?=(?:Ability|Background|Skills?|Size|Speed|Alignment|Languages)\b))|^\W*level \d+ .{{0,40}}\b(?:{ANY_CLASS})\b", re.I)


def _is_a_person(secs, i, near):
    """Somebody of a story, or a hero ready to be played, has skills and belongings as well."""
    words = "\n".join(p for kind, p in near if kind == "p")
    if re.search(r"(?:^|\n)\W*(?:Background|Speed|Size|Hit Points|Armou?r Class)\W{0,3}[:.]", words) or any(PERSON.match(p.split("\n")[0]) for kind, p in near[:2] if kind == "p"):
        return True
    if re.search(r"skill proficienc|proficien", words, re.I):
        return False
    return not any(re.match(r"(?:background )?feature\b", x.title, re.I) for x in secs[i + 1:i + 8]) and not re.search(r"\bability scores?\W", words, re.I) \
        and not any(re.search(r"\b(?:backgrounds?|origins?)\b", o.title, re.I) for o in over(secs, i))


def read_backgrounds(secs, document=""):
    rows, taken = [], set()
    for i, s in enumerate(secs):
        if i in taken or not is_title(s):
            continue
        near = _until_title(secs, i)
        said = labels_in(near, BACKGROUND)
        if ITS_PART.match(s.title):
            # The lines of the background may stand under one of its parts ("Specialist" with a table), and the name over that.
            head = next((j for j in range(i - 1, max(-1, i - 4), -1) if is_title(secs[j]) and not ITS_PART.match(secs[j].title)), None)
            if "skillProficiencies" not in said or head is None or head in taken or secs[head].rank < s.rank - 0.1 or not (
                    re.match(r"background\b", secs[head].title, re.I) or any(re.search(r"\bbackgrounds?\b", o.title, re.I) for o in over(secs, head))):
                continue
            s = secs[head]
            i_named = head
        else:
            i_named = i
        if "skillProficiencies" not in said or len(said) < 2 or GENERIC.match(s.title) or CREATING.search(s.title) or CLASS_ONLY.search(_begins(secs, i)):
            continue
        if A_BLOCKS_LINE.match(s.title) or _is_a_person(secs, i, near):
            continue
        at, name = i_named, shown(s.title)
        if CHAPTER.match(name) or re.search(r"\b(?:proficienc(?:y|ies)|traits?)$", name, re.I):
            j = next((j for j in range(i - 1, -1, -1) if is_title(secs[j]) and secs[j].rank > s.rank + 0.1), None)
            if j is None or CHAPTER.match(shown(secs[j].title)):
                continue
            at, name = j, shown(secs[j].title)
        name = re.sub(r"^backgrounds?\s*:\s*|^(?:new )?backgrounds\s+(?=[A-Z])", "", name, flags=re.I)
        stop = at + 1
        while stop < len(secs) and (stop <= i or not is_title(secs[stop]) or secs[stop].rank < secs[at].rank - 0.1 or secs[stop].box and secs[stop].box != secs[at].box
                                    or stop > i and ITS_PART.match(secs[stop].title) and secs[stop].rank <= secs[at].rank + 0.1):
            # One that has a background's own lines is the next one, though its title be smaller.
            if stop > i and is_title(secs[stop]) and not ITS_PART.match(secs[stop].title) and "skillProficiencies" in labels_in(_until_title(secs, stop), BACKGROUND):
                break
            stop += 1
        stop = first_feat(secs, i, stop)
        mine = [secs[k] for k in range(at, stop) if not (secs[k].box and secs[k].box != secs[at].box)]
        parts = paragraphs(mine)
        said = labels_in(parts, BACKGROUND)
        if said.get("equipment") and not re.search(r"\d ?gp\b", said["equipment"], re.I):
            # The list may have been cut at the end of a line that looked like a paragraph's.
            n = next((n for n, (k, p) in enumerate(parts) if k == "p" and p.rstrip(" *").endswith(said["equipment"])), None)
            after = parts[n + 1][1] if n is not None and n + 1 < len(parts) and parts[n + 1][0] == "p" else ""
            if not after.startswith("**") and re.search(r"\d ?gp\b", after, re.I):
                said["equipment"] += " " + after
        feature = next(({"name": shown(re.sub(r"^(?:background )?feature\s*[:\u2013\u2014-]?\s*", "", x.title, flags=re.I)) or "Feature", "text": x.text} for x in mine[1:]
                        if re.match(r"(?:background )?feature\b", x.title, re.I)), None)
        new = "abilityScores" in said and "feat" in said
        record = {"abilityScores": said.get("abilityScores"), "feat": said.get("feat"), "skillProficiencies": said["skillProficiencies"], "toolProficiency": said.get("toolProficiency"),
                  "languages": said.get("languages"), "equipment": _purse(said.get("equipment")), "feature": feature, "ruleset": "2024" if new else "2014",
                  "rollTables": dice_of([(name, parts)]), "text": text_of(parts)}
        missing = [w for w, v in (("tools", record["toolProficiency"]), ("equipment", record["equipment"]),
                                  *((("ability scores", record["abilityScores"]), ("feat", record["feat"])) if "abilityScores" in said or "feat" in said or not feature else ())) if not v]
        rows.append({**row(name, record["text"], secs[at].page, record, missing, document), "last": max(x.ends for x in mine)})
        taken.update(k for k in range(at, stop) if secs[k] in mine)
    return rows, taken
