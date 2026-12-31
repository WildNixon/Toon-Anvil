"""What a class or a subclass lets one choose from: invocations, maneuvers, fighting styles, runes.

Under a feature stands a run of small titles of one size, or of names in bold at the
start of their paragraphs, and the feature says that one of them is chosen. A run may
also be a list of its own ("Eldritch Invocations"), often with a line under each name
that says who may take it ("Prerequisite: 5th level"), or with what it costs in its
title ("(3 points)"). Each of them is a small rule with a name, and becomes an entry:

    {title, text, page, chars, of, class}      of: the feature or the list it is in

    lists(secs)                          the runs, from the sections alone
    read_options(runs, ...)              the entries, each with the class it is of
    without(secs, runs)                  the sections without the lists that are no part of a feature
    of_a_class(subclasses)               runs of features for the class itself, that are no subclass

The text of a feature keeps its options: without them it says "one of the following", and nothing follows.
"""
from __future__ import annotations

import re

from pdf_layout import CLASSES, GENERIC, JUNK, NOT_A_FEATURE, NTH, _flat, level_in_text, markdown, shown
from pdf_parts import end_of, is_title, paragraphs, text_of

SOME = r"(?:an?|one|two|three|four|five|six|any|either|up to \w+|the|your|\d)"
# "Choose one of the following options", "you learn two maneuvers of your choice, which are detailed below".
CHOOSE = re.compile(
    r"\b(?:choose|chooses|choosing|chosen|pick|picks|select|selects|learn|learns|know|gain|adopt|use|create|apply|grants?|have|take|impose|cause|invoke|add|activate|switch|assume|enter|place|manifest)\b[^.:]{0,90}?"
    r"\b(?:one|two|three|four|five|six|any|either|\d|more) (?:or (?:more|two|both) )?(?:of|from)(?: among)? (?:the|these) (?:\w+ ){0,3}?(?:following|below|options)\b"
    r"|\b(?:choose|pick|select)\b[^.:]{0,60}\b(?:from|between|among) (?:the|these)\b[^.:]{0,60}\b(?:following|below|options)\b"
    r"|\bone of the following\b[^.:]{0,60}\boptions? of your choice\b"
    r"|\bchoose (?:one|two|three|from)\b[^.:]{0,40}:\s*$"
    r"|\bof your choice\b[^.]{0,80}\b(?:following|below|at the end of|list(?:ed)?)\b"
    r"|\b(?:options?|choices)\b[^.:]{0,50}\b(?:are|is|can be found|listed|presented|detailed|described)\b[^.:]{0,40}\b(?:below|at the end|here)\b"
    r"|\bcan (?:use|expend|spend)\b[^.:]{0,60}\bthe following ways\b"
    r"|\b(?:choose|pick|select)\b[^\n]{0,500}\bas follows:\s*$"
    r"|\bfollowing (?:\w+ ){0,3}(?:are available|options (?:are|become) available)\b", re.I | re.M)
# What is given is not chosen: "you gain the following two options".
ROLLED = re.compile(r"\b(?:roll|rolls|rolling) (?:a|the|on|1?d\d+)\b[^.]{0,80}\b(?:determine|following|table)\b", re.I)
# A list that a class of the game chooses from, whatever stands over it.
OWN_LIST = {"warlock": r"\beldritch invocations?\b|\binvocations\b|\bpact boons?\b", "sorcerer": r"\bmeta ?magic\b", "artificer": r"\b(?:artificer )?infusions\b",
            "fighter": r"\bbattle ?master maneuvers\b|\bmaneuver options\b|\barcane shot options\b", "monk": r"\belemental disciplines\b"}
STYLES = re.compile(r"\bfighting styles?\b(?: options?)?$", re.I)
LIST_WORD = re.compile(r"\b(?:invocations?|infusions|man(?:eu|oeu)vers|meta ?magic|fighting styles?|boons|disciplines|talents|tricks|techniques|runes|glyphs|formula[es]?|discoveries|mutagens|mutations|"
                       r"rites|curses|hexes|gadgets|upgrades|modifications|stances|styles|flourishes|shots|callings|gifts|exploits|elixirs|bombs|grafts|options?)\b", re.I)
ASKS = re.compile(r"^\W*(?:(?:[A-Z][\w' -]{2,30}[,;.]\s+)?(?:prerequisites?|requirements?|requires)\s*:|\((?:prerequisites?|requires)\b)", re.I)
COSTS = re.compile(r"\((?:costs? )?(?:\d+|one|two|three)(?:(?:,| or| to|-|\u2013)+ ?(?:\d+|more))*(?:,? or (?:more )?\d*)? ?(?:or more )?(?!st\b|nd\b|rd\b|th\b|level)[a-z][\w' -]{2,20}\)?$", re.I)
COST_LINE = re.compile(r"^\W*Cost\s*:", re.I)
# Titles in a run that name no choice: tables, the parts of a class, what a creature or a spell has.
NO_CHOICE = re.compile(r"^(?:hit (?:points?|dice|die)(?: at .*)?|proficienc(?:y|ies)(?: bonus)?|equipment|starting (?:equipment|gold|wealth|proficienc(?:y|ies))|quick build|(?:creating|playing) an? .*|"
                       r"spell ?casting(?: (?:ability|focus|modifier))?|spell save.*|saving throws?|preparing (?:and casting )?spells?|cantrips?(?: known| \(.*\))?|spell slots|spells? known.*|"
                       r"ritual casting|casting spells of .*|multi-?class(?:ing)?|number of uses|regaining (?:uses?|expended .*|spell slots?|points?)|(?:at )?higher levels?|actions?|reactions?|bonus actions?|legendary actions?|lair actions?|traits|"
                       r"ability score (?:increases?|improvements?)|art(?: by .*| credits?| and .*)?|.*\bcredits?|"
                       r"(?:the )?.*\bfeatures?(?: table)?|.*\bspell lists?|.*\btable|level \d+|" + NTH + r"[- ]level(?: spells?)?|(?:optional|variant)(?:\s*:.*| (?:rules?|features?|class features?))|"
                       r"using (?:your |these |the )?(?:options?|features?|points?|invocations?|infusions|man(?:eu|oeu)vers|meta ?magic|boons|disciplines|talents|tricks|techniques|runes)|"
                       r"casting time|range|components?|duration|targets?|prerequisites?|requirements?|enhancements?|defects?|benefits?|drawbacks?|effects?|armou?r|weapons?|tools|skills?|"
                       r"languages?|speed|size|age|alignment|notes?|examples?|special|trigger|cost|dc|hit|failure|success|legend|personality(?: traits?)?|suggested characteristics|flavou?r(?: text)?|melee attacks?|ranged attacks?)$", re.I)
# Under these a run is no choice: the rules an oath lives by, what one is told of a person, how a thing is made.
NO_LIST = re.compile(r"\btenets?\b|\bcreed\b|\bquirks?\b|\bspell ?casting\b|\bpact magic\b|\bspells?$|\bchannel divinity\b|\bcreating\b|\bplaying\b|\bbuild(?:ing)?\b|\bpersonality\b|\bbackgrounds?\b|\bfeats?\b|"
                     r"\bsub-?class(?:es)?\b|\barchetypes?\b|\bmagic items?\b|\bbestiary\b|\bmonsters?\b|\bequipment\b|\bclass features\b|\bquick\b|\bcredits?\b|\bchapter\b|\bappendix\b|\blevel$", re.I)
ATTACK = re.compile(r"^\W*(?:Melee|Ranged)(?: or Ranged)? (?:Weapon |Spell )?Attack", re.I)
# A choice may speak of "the casting time of a spell": that line of a spell says none.
SPELL = re.compile(r"(?<!\ba )(?<!\bthe )(?<!\bits )\bCasting Time\b(?! (?:of|to|is|for|and|or|by|from)\b)|^\W*(?:\w+ cantrip|\d(?:st|nd|rd|th)[- ]level \w+)\b", re.I)
ITEM = re.compile(r"^\W*(?:wondrous item|weapon|armou?r|ring|rod|staff|wand|potion|scroll)\b[^.]{0,60}\b(?:common|uncommon|rare|legendary|artifact)\b", re.I)
CONTINUED = re.compile(r"\s*\((?:continued|cont\.?)\)\s*$", re.I)
RUN_IN = re.compile(r"(?:^|\n)(?:- )?\*\*(?P<name>[^*\n]{2,60}?)[.:]?\*\*[.:]?\s*(?=\S)")

# "- Claws: your fingers grow long", each an entry of a list with a rule after its name.
COLON = re.compile(r"^- (?P<name>[A-Z][\w'\u2019-]*(?: [\w'\u2019-]+){0,4}):\s+(?=[A-Z])", re.M)

# "Turning Cut. You step aside", in a file that does not say what is bold.
PLAIN = re.compile(r"^(?:- )?(?P<name>[A-Z][\w'\u2019-]*(?: (?:[A-Z][\w'\u2019-]*|of|the|and|in|to)){0,4})\. (?=[A-Z])")


def _table_names(parts):
    """The names a table under a feature lists: "| 1 | Reed Skin |"."""
    out = set()
    for kind, rows in parts:
        if kind == "table":
            for row in rows:
                out.update(_flat(re.sub(r"\(.*?\)", "", c)) for c in row if 3 < len(c) < 50)
    return out


def _said(s):
    return " ".join(p for k, p in s.parts if k == "p")


def _entry(name, text, page):
    return {"title": shown(name), "text": text, "page": page, "chars": len(text)}


def _names(kids):
    """Titles that could be the names of choices."""
    # "Marsh Spells" is over a list of spells; a trick called "Twinned Spells" has a text that speaks to whoever does it.
    listed = lambda s: re.search(r"\bspells$", s.title.strip(" :"), re.I) and not re.search(r"\byou\b", s.prose, re.I)          # noqa: E731
    return [s for s in kids if not NO_CHOICE.match(s.title.strip(" :")) and not listed(s) and not JUNK.match(s.title) and not GENERIC.match(s.title.strip(" :"))]


# After the last choice the feature speaks once more of them all: "You can use this feature a number of times", "Once you use a Water Mark".
OF_ALL = re.compile(r"^\W*(?:you (?:can|may) (?:only )?use this feature\b|you have \w+ uses of this feature\b|once you(?:'ve|\u2019ve| have)? used? (?:this feature|any (?:one )?of these|one of these)\b|you (?:can )?(?:choose|gain|learn|select) (?:another|an additional|one (?:additional|more)|a second) (?:of these|one|option|choice)\b|you regain (?:all|any) (?:expended|spent) uses\b)", re.I)
CREDIT = re.compile(r"^\W*(?:[A-Z][^.!?]{0,60},? )?(?:[Aa]rt(?:work)?|[Ii]llustrat\w+|[Ii]mage|[Aa]lternative)\b[^.!?]{0,30}\bby [A-Z][^.!?]{2,60}\W*$"
                    r"|^\W*(?:(?:[Ww]ritten|[Cc]reated|[Dd]esigned|[Mm]ade|[Ll]ayout) by \S.{2,60}|[Cc]redits?\W*)$")


def _to_its_end(rows, of):
    """The rows, the last of them without the paragraph that is of the whole feature, and without the name of who drew the picture beside it.

    Where another choice has such a paragraph too, each has its own. The feature itself keeps every word."""
    if len(rows) < 2:
        return rows
    one = re.escape(re.sub(r"s$", "", of.strip()))
    of_all = lambda p: OF_ALL.match(p) or len(one) > 5 and re.match(rf"\W*once you use an? {one}\b", p, re.I)          # noqa: E731
    paras = rows[-1]["text"].split("\n\n")
    others = any(of_all(p) for r in rows[:-1] for p in r["text"].split("\n\n")[1:])
    while len(paras) > 1 and (CREDIT.match(paras[-1]) or not others and of_all(paras[-1])):
        paras.pop()
    text = "\n\n".join(paras)
    return [*rows[:-1], {**rows[-1], "text": text, "chars": len(text)}]


def _is_rule(s, text):
    """A name with a rule under it, and not a spell, a thing, a creature or a table."""
    return len(re.findall(r"[a-z]{2,}", text)) > 4 and not SPELL.search(text[:200]) and not ITEM.match(text) and not NOT_A_FEATURE.search(text[:500]) \
        and not (s.parts and all(k == "table" for k, _ in s.parts)) and 2 < len(s.title) < 70


def _asks(s):
    said = _said(s).strip()
    return bool(ASKS.match(said) or COSTS.search(s.printed or s.title) or COST_LINE.match(said))


def _by_title(secs, i):
    """The run of smaller titles under title i, or []."""
    end = end_of(secs, i)
    kids = [j for j in range(i + 1, end) if is_title(secs[j]) and not (secs[j].box and secs[j].box != secs[i].box)]
    if len(kids) < 2:
        return []
    # The names are the largest titles under it, or, where a small title of a table or of a rule stands first, those that are most.
    sizes = {}
    for j in kids:
        sizes.setdefault(round(secs[j].rank, 1), []).append(j)
    listed = _table_names([p for j in range(i, end) for p in secs[j].parts])
    best = []
    for size, mine in sorted(sizes.items(), reverse=True):
        named = [j for j in mine if _flat(re.sub(r"\(.*?\)", "", secs[j].title)) in listed]
        chosen = named if len(named) > 2 and len(named) >= 0.6 * len(mine) else mine
        if len(chosen) > len(best) and (not best or not any(_asks(secs[j]) for j in best)):
            best = chosen
    # Larger titles among them part the run: then these are things of more than one title.
    over = [j for j in kids if best and j < best[-1] and secs[j].rank > secs[best[0]].rank + 0.1]
    if len(over) > 1:
        return []
    # One larger title that holds them all is the title of their list.
    return [] if any(secs[j].rank > secs[best[0]].rank + 0.1 and end_of(secs, j) > best[-1] for j in kids if best and j < best[0]) else best


# A spell named with its school: a row of a list of spells, and no rule of its own.
SCHOOL = re.compile(r"\((?:abjuration|conjuration|divination|enchantment|evocation|illusion|necromancy|transmutation)\)", re.I)


def lists(secs, taken=()):
    """[{"at": i, "of": title, "kids": [(first, end)], "feature": is it part of a feature, "names": in bold}]."""
    out, used = [], set()
    # What the features say, to know a list that one of them sends the reader to ("see the Lamp Tricks section").
    told = {i: _said(s) for i, s in enumerate(secs) if s.level and s.title}
    for run in _priced(secs, taken):
        out.append(run)
        used.update(range(run["kids"][0][0] - 1, run["end"]))
    for i, s in enumerate(secs):
        if i in used or i in taken or not is_title(s) or s.box and STAT(s):
            continue
        said, end = _said(s), end_of(secs, i)
        run = _by_title(secs, i)
        run = [] if sum(j in used for j in run) > 0.5 * len(run) else run          # they are entries of a list under a smaller title
        lead = " ".join([said, *(_said(x) for x in secs[i + 1:run[0]] if not x.title or x.run_in)]) if run else said
        kids = [j for j in run if secs[j] in _names([secs[j]]) and j not in taken]
        rows = []
        for n, j in enumerate(kids):
            stop = next((k for k in range(j + 1, end) if is_title(secs[k]) and secs[k].rank >= secs[j].rank - 0.1 and not secs[k].box), end)
            text = text_of(paragraphs(secs[j:stop]))
            if len({x.level for x in secs[j + 1:stop] if is_title(x) and x.level}) > 1:
                rows = []            # features of two levels stand under it: these are subclasses
                break
            if _is_rule(secs[j], text):
                rows.append((j, stop, text))
        asking = sum(1 for j, _, _ in rows if _asks(secs[j]))
        chosen = CHOOSE.search(lead) and not ROLLED.search(lead)
        asked = len(rows) > 1 and asking >= max(2, 0.25 * len(rows))
        listed = LIST_WORD.search(s.title) and len(rows) > 2 and not any(secs[j].level for j, _, _ in rows if not _grows(secs[j]))
        if not listed and len(rows) > 2 and not s.level and len(s.title.split()) > 1 and not _levels(secs, rows):
            name = re.escape(re.sub(r"(?:ies|s)$", "", shown(s.title), flags=re.I))
            listed = any(re.search(rf"\b{name}", words) for j, words in told.items() if not i <= j < end)
        of = shown(s.title)
        if i and re.fullmatch(r"(?:options?|list)", of, re.I) and is_title(secs[i - 1]) and abs(secs[i - 1].rank - s.rank) <= 0.1 and not secs[i - 1].parts:
            of = f"{shown(secs[i - 1].title)} {of}"            # a title on two lines
        if CONTINUED.search(of) and out:         # the same list on the next page
            bare = _flat(CONTINUED.sub("", of))
            if bare and _flat(out[-1]["of"]).endswith(bare):
                of, listed, asked = out[-1]["of"], True, True
        if sum(bool(SCHOOL.search(text)) for *_, text in rows) > 0.5 * len(rows):
            continue
        if rows and len(rows) >= 0.5 * len(run) and (not NO_LIST.search(s.title) or asked and not re.search(r"\bfeats?\b", s.title, re.I)) and (
                asked or chosen and len(rows) > 1 and not _levels(secs, rows) or listed):
            out.append({"at": i, "of": of, "level": s.level, "feature": bool(s.level), "sure": asked or bool(chosen), "end": rows[-1][1],
                        "kids": [(j, stop) for j, stop, _ in rows], "rows": [_entry(secs[j].printed or secs[j].title if COSTS.search(secs[j].printed or "") else secs[j].title + "... (cut off on the page)" * secs[j].cut, text, secs[j].page) for j, _, text in rows]})
            used.update(range(rows[0][0], rows[-1][1]))
            # What stands among them, set just so, and was not taken for one: the report names it.
            out[-1]["left"] = [(shown(secs[j].title), secs[j].page) for j in run if rows[0][0] < j < rows[-1][0] and j not in {r[0] for r in rows} and j not in taken and secs[j].text.strip()]
            continue
        # Names in bold, each at the start of its paragraph.
        if s.level and not NO_LIST.search(s.title):
            stop = next((j for j in range(i + 1, len(secs)) if is_title(secs[j])), len(secs))
            mine = paragraphs(secs[i:stop])
            named = _in_bold(mine, s.page) or _in_bold(mine, s.page, COLON) or _in_bold(mine, s.page, PLAIN)
            if named:
                out.append({"at": i, "of": shown(s.title), "level": s.level, "feature": True, "sure": True, "end": stop, "kids": [], "rows": named})
    for run in out:
        run["rows"] = _to_its_end(run["rows"], run["of"] if run["feature"] else "")
    return out


def _priced(secs, taken):
    """Titles of one size in a row that say what each costs, "Iron Turn (2 points)": a list, however small the title over it is."""
    out, i = [], 0
    titles = [j for j, s in enumerate(secs) if is_title(s) and not s.box]
    while i < len(titles):
        j = titles[i]
        if not COSTS.search(secs[j].printed or secs[j].title):
            i += 1
            continue
        n = i
        while n + 1 < len(titles) and abs(secs[titles[n + 1]].rank - secs[j].rank) <= 0.1 and (
                COSTS.search(secs[titles[n + 1]].printed or secs[titles[n + 1]].title)
                or n + 2 < len(titles) and COSTS.search(secs[titles[n + 2]].printed or secs[titles[n + 2]].title) and abs(secs[titles[n + 2]].rank - secs[j].rank) <= 0.1):
            n += 1
        mine = [k for k in titles[i:n + 1] if k not in taken]
        end = titles[n + 1] if n + 1 < len(titles) else len(secs)
        i = n + 1
        rows = [(k, k2, text_of(paragraphs(secs[k:k2]))) for k, k2 in zip(mine, [*mine[1:], end])]
        rows = [r for r in rows if _is_rule(secs[r[0]], r[2])]
        # The title right over them may be of the feature before them. The list is that title when it names one, or what is under the next larger title.
        head = None
        for k in reversed([k for k in titles if k < j]):
            head = k
            if LIST_WORD.search(secs[k].title) or secs[k].rank > secs[j].rank + 0.1:
                break
        if len(rows) < 3 or head is None or _levels(secs, rows):
            continue
        out.append({"at": head, "of": shown(secs[head].title), "level": secs[head].level, "feature": False, "sure": True, "end": end, "kids": [(a, b) for a, b, _ in rows],
                    "rows": [_entry(secs[k].printed or secs[k].title, text, secs[k].page) for k, _, text in rows]})
    return out


def STAT(s):
    return bool(re.search(r"\bArmor Class\b\W{0,6}\d", s.text[:400], re.I))


def _grows(s):
    """Its level stands later in its text, "at 9th level it is two dice": it does not come at that level."""
    said = _said(s)
    if s.level is None or re.search(r"\d", s.printed or "") and re.search(r"\blevel\b", s.printed, re.I) or level_in_text(said) != s.level:
        return False
    return not re.match(rf"\W*(?:\w+ ){{0,6}}?(?:{NTH}[- ]level|level \d+)\b", said, re.I)


def _levels(secs, rows):
    """Do these come by themselves, each at its level? Then they are features, and nobody chooses."""
    own = [secs[j].level for j, _, _ in rows if secs[j].level and not _grows(secs[j])]
    return len(own) > 0.5 * len(rows)


def _in_bold(parts, page, name=RUN_IN):
    """The names in bold that follow the words "choose one of the following"."""
    out, open_ = [], False
    for kind, p in parts:
        if kind == "table":
            if out:
                out[-1]["text"] += "\n\n" + markdown(p)
            continue
        hits = [m for m in name.finditer(p) if not NO_CHOICE.match(m.group("name").strip())]
        lead = p[:hits[0].start()] if hits else p
        if not hits:
            if out and open_ and not CHOOSE.search(p):
                out[-1]["text"] += "\n\n" + p
            elif CHOOSE.search(p) and not ROLLED.search(p):
                open_ = True
            continue
        if CHOOSE.search(lead) and not ROLLED.search(lead):
            open_ = True
        if not open_:
            continue
        for n, m in enumerate(hits):
            text = p[m.end():hits[n + 1].start() if n + 1 < len(hits) else len(p)].strip()
            out.append(_entry(m.group("name"), text, page))
    out = [e for e in out if len(e["text"]) > 20]
    good = [e for e in out if not ATTACK.match(e["text"]) and len(e["title"].split()) < 8 and re.match(r"[A-Z0-9'\"\u201c]", e["title"])]
    for e in good:
        e["chars"] = len(e["text"])
    return good if len(good) > 1 and len(good) == len(out) else []


def without(secs, runs):
    """The sections without the lists that are no part of a feature: the features before them do not go on in them."""
    gone = {j for run in runs if not run["feature"] for a, b in run["kids"] for j in range(a, b)}
    return [s for j, s in enumerate(secs) if j not in gone]


# --------------------------------------------------------------------------
# whose they are
# --------------------------------------------------------------------------


def of_a_class(subclasses, secs):
    """(the subclasses, the entries): features that everybody of a class may take ("Optional Class Features") are entries of the class, each with its level."""
    rest, out = [], []
    for s in subclasses:
        if not s.pop("ofClass", False):
            # "Pact Boon: Pact of the Lantern" is one thing to choose, with what belongs to it.
            cls = next((c for c, p in OWN_LIST.items() if re.search(p, s["name"], re.I)), None)
            if cls and len({f["level"] for f in s["features"]}) == 1:
                text = "\n\n".join([*map(str, s["flavor"]["lede"]), *(f"**{f['name']}.** {f['text']}" for f in s["features"])])
                out.append({**_entry(s["name"].split(": ")[-1], text, s["pages"][0]), "of": shown(s["name"].split(": ")[0]), "class": cls})
            else:
                rest.append(s)
        elif s.get("class"):             # one with no class goes to the parts that are not recognised
            for f in s["features"]:
                page = next((x.page for x in secs if x.title and _flat(x.title) == _flat(f["name"]) and s["pages"][0] <= x.page <= s["pages"][1]), s["pages"][0])
                out.append({**_entry(f["name"], f["text"], page), "of": s["name"] if re.search(r"\b(?:features?|options?)\b", s["name"], re.I) else s["name"] + " Features", "class": s["class"], "level": f["level"]})
    return rest, out


# The next chapter, or the licence at a book's end, stands under the last title of a class and is none of its choices.
# What stands under "Spells" is a spell or the level of some, and under "Weapons" a table of goods.
ELSE = re.compile(rf"^(?:chapter|part|appendix) (?:\d+|[ivx]+|[a-z])\b|^(?:open gam(?:e|ing) )?licen[sc]e$|^(?:cantrips?\b.*|{NTH}[- ]level(?: spells?)?)$", re.I)
OF_ELSE = re.compile(r"\bspells?$|\bspell lists?$|^(?:weapons?|armou?r|equipment|gear)$", re.I)


def no_option(entry):
    return bool(ELSE.match(entry["title"].strip(" .:")) or OF_ELSE.search(str(entry.get("of") or "").strip(" .:")))


def _class_in(words, classes):
    """The one class these words name, or None."""
    hits = [c for c in classes if re.search(rf"\b{re.escape(c)}s?\b", words, re.I)]
    return hits[0].lower() if len(hits) == 1 else None


def read_options(runs, secs, subclasses, whole, have=(), document=""):
    """The entries of the runs that are a class's, each with its list and its class.

    `have`: {(letters of a title, page)} of what is an entry already."""
    known = [*CLASSES, *(c["title"] for c in whole)]
    whole = sorted((c for c in whole if c.get("page")), key=lambda c: c["page"])
    words = {id(c): _flat(c["text"]) for c in whole}
    out, seen, had = [], set(have), set(have)
    for run in runs:
        s, flat = secs[run["at"]], _flat(run["of"])
        word = lambda f: len(flat) > 5 and _flat(f["name"]).endswith(flat)                  # noqa: E731
        first = _flat(re.sub(r"[|*]", "", run["rows"][0]["text"].split("\n")[0]))[:50]
        sub = next((x for x in subclasses if x["pages"][0] - 1 <= s.page <= x["pages"][1] + 1
                    and any(_flat(f["name"]) == flat or first and first in _flat(f["text"]) for f in x["features"])), None)
        sub = sub or None if run["feature"] else sub or next((x for x in subclasses if x["pages"][0] <= s.page <= x["pages"][1] + 1 and any(map(word, x["features"]))), None)
        if run["kids"] and not run["feature"]:                      # the subclass whose title is over it
            over = next((x.title for x in reversed(secs[:run["at"] + 1]) if is_title(x) and x.rank > secs[run["kids"][0][0]].rank + 0.1), None)
            sub = next((x for x in subclasses if over and _flat(x["name"]) == _flat(over) and x["pages"][0] <= s.page <= x["pages"][1] + 2), None) or sub
        # "Reed Reader Tricks" are the Reed Reader's, wherever they stand.
        sub = sub or next((x for x in subclasses if len(_flat(x["name"])) > 4 and re.match(rf"(?:the )?{re.escape(x['name'])}(?:'s|s)? \w+$", run["of"].strip(" :"), re.I)), None)
        # The class whose own pages these are.
        own = next((c for c in reversed(whole) if c["page"] <= s.page and (flat in words[id(c)] or _flat(run["rows"][0]["title"]) in words[id(c)])), None)
        titles = " ".join([s.title, *(x.title for x in secs[max(0, run["at"] - 40):run["at"]] if is_title(x) and x.rank > s.rank + 0.1)][:1])
        asks = " ".join(re.split(r"\n", r["text"], maxsplit=1)[0][:160] for r in run["rows"] if ASKS.match(r["text"]))
        cls = sub["class"] if sub else own["title"].lower() if own else None
        cls = cls or next((c for c, p in OWN_LIST.items() if re.search(p, run["of"], re.I)), None) or _class_in(titles, known) or _class_in(asks, known)
        if not cls and not sub and len(whole) == 1 and whole[0]["page"] <= s.page and run["sure"]:
            cls = whole[0]["title"].lower()
        if not cls and not sub:          # the nearest larger title that is a class, or says one
            rank = s.rank
            for x in reversed(secs[:run["at"]]):
                if is_title(x) and x.rank > rank + 0.1:
                    rank = x.rank
                    cls = _class_in(x.title, known)
                    if cls:
                        break
        if not cls and not sub and STYLES.search(run["of"]):
            cls = None
        elif not cls and not sub:
            continue
        # The features of a subclass, in a book that says their levels in its table alone.
        if any(_flat(x["name"]) == flat and sum(_flat(r["title"]) in {_flat(f["name"]) for f in x["features"]} for r in run["rows"]) > 0.4 * len(run["rows"]) for x in subclasses):
            continue
        for r in run["rows"]:
            at, bare = (_flat(r["title"]), r["page"]), (_flat(re.sub(r"\(.*?\)\s*$", "", r["title"])), r["page"])
            if at in seen or bare in had:
                continue
            seen.add(at)
            out.append({**r, "of": run["of"], "class": cls, **({"subclass": sub["name"]} if sub else {})})
    return out
