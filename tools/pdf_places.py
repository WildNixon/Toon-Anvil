"""Which chapters of a book tell of places and of what happens there.

A book is seldom one thing. An adventure has feats at its end, a book of classes has
a chapter of lairs, a book of cities has no adventure in it at all. So nobody asks here
"is this an adventure?" and closes the other lists by the answer. Each chapter is
judged by its own words, and what tells of places is kept as a tree of its own:

    numbered(tree, pages)   the tree, with "1. The Drowned Bell: ...", "2. ..." as parts of their own
    places(tree)   {"sections": the chapters that tell of places, each a root with all that is under it,
                    "mostly": are they most of the book, "story": is a party led through them,
                    "rules": does the book, as a whole, speak in rules at every turn}

What tells them apart is the game's own way of speaking, and no list of titles. A page
of rules speaks to one reader and says what "you can" do, on which action and at which
level. A page of places says what stands in the room, where the door leads, and what
happens when "the characters" come in.
"""
from __future__ import annotations

import re

import pdf_layout

ROOM = re.compile(
    r"\b(?:rooms?|chambers?|halls?|hallways?|corridors?|passages?|passageways?|tunnels?|caves?|caverns?|doors?|doorways?|stairs?|stairways?|staircases?|ceilings?|floors?|walls?|gates?|towers?|"
    r"ruins?|islands?|villages?|towns?|city|cities|streets?|alleys?|districts?|taverns?|inns?|shops?|stores?|markets?|bridges?|roads?|rivers?|lakes?|coasts?|harbou?rs?|docks?|forests?|woods|swamps?|deserts?|"
    r"mountains?|hills?|valleys?|cliffs?|camps?|castles?|keeps?|forts?|fortress(?:es)?|temples?|shrines?|crypts?|tombs?|lairs?|dungeons?|courtyards?|cellars?|houses?|buildings?|entrances?|"
    r"windows?|roofs?|north|south|east|west|northern|southern|eastern|western)\b", re.I)
# "The door", "its northern wall": a place that is there. "A castle costs" is talk of castles.
THERE = re.compile(r"\b(?:the|this|its|their)\s+(?:\w+\s+){0,2}(?=" + ROOM.pattern + ")", re.I)
# Whom an adventure speaks of. The books of one house say "the characters", those of others "the PCs" or "the players".
THEM = re.compile(r"\b(?:the|if|once|when) (?:player[- ]characters|characters|players|adventurers|party|heroes|PCs)\b|\bPCs\b", re.I)
RULE = re.compile(
    r"\byou (?:can|gain|have|must|learn|know|may|make|choose|take|cast|regain|add|become)\b|\byour (?:turn|proficiency|spell|choice|next|attack|speed|level)|\bbonus action\b|\bas an action\b|"
    r"\bspell slots?\b|\bspell save\b|\bprerequisite|\battunement\b|\bhit point maximum\b|\bability score\b|\b\d(?:st|nd|rd|th)[- ]level\b", re.I)
# Whom advice on the running of a game speaks to, and of: the table, and no place in the world.
TABLE = re.compile(r"\b(?:DMs?|GMs?|Dungeon Masters?|Game Masters?|campaigns?|(?:the|your) players)\b")
# "The Coast" of the publisher's name, and the dungeons of the game's own, are no places. Each such name counts as one word.
HOUSE = re.compile(r"\bwizards of the coast\b|\bdungeons?\s*(?:&|and)\s*dragons\b|\bdungeon masters?\b", re.I)
WORD = re.compile(r"[^\W\d_]{2,}")


# What is about the book itself, and tells of nothing. The whole of a title: "Legal Notices" is that, and "Legal Tender" may be an adventure.
ABOUT_IT = re.compile(r"^(?:(?:table of )?contents|index|(?:backer |special )?(?:credits?|thanks)(?:(?: and| &|,|:) .*)?|(?:the )?(?:open game |ogl )?licen[sc]es?(?: (?:version|v)?\.? ?[\d.]+\w?| information| text| agreement)?|"
                      r"legal(?: (?:notices?|information|info|text|stuff|disclaimers?|matters)(?: .*)?)?|(?:about|the) (?:the |this )?(?:authors?|artists?|publishers?|book))$", re.I)
# The same deep in a book, where "The Book" or "Contents" may be of a room.
ABOUT_DEEP = re.compile(r"^(?:backer )?credits?$|^(?:open game )?licen[sc]es?$|^about (?:the |this )?(?:authors?|artists?|publishers?|book)$|^legal (?:notices?|information|text)$", re.I)
# Whom the words belong to. A thief may leave her trademark, and a guild hold the copyright of its maps: that is a story.
LEGAL = re.compile(r"\u00a9|\bCopyright\b|\bCOPYRIGHT\b|(?i:\b(?:is|are) (?:an? )?(?:registered )?trade ?marks?\b|\bregistered trade ?marks?\b|\btrade ?marks? (?:of|and)\b|\bcopyrighted\b|\bprotected by copyright\b|\bunauthori[sz]ed (?:use|copying|reproduction)\b|\bwritten permission|\ball rights reserved\b|"
                   r"\bopen game (?:licen[sc]e|content)\b|\bproduct identity\b|\bcommunity content\b|\bfan content policy\b|\bunder (?:the|an?|this) [^.]{0,50}\b(?:licen[sc]e|agreement)\b)")
SENTENCE = re.compile(r"(?<=[.!?])\s+|\n\n")
FRONT = re.compile(r"^(?:introduction|foreword|preface|inspiration|acknowledge?ments?|(?:design|designer'?s) notes|(?:creator |author )?bios?|bibliography|the authors)\b", re.I)
NUMBERED = re.compile(r"^(?:[A-Z]{0,2}\d{1,3}[a-z]?[.:)]|(?:area|room|location) [A-Z]?\d)", re.I)
SHORT = 20                                            # words: less is a line of a list, and a place only under the name of one
LEAST, SURE, LONG, PARTS = 200, 300, 1000, 3          # words in a book and in a chapter, and titles: less is a paragraph that speaks of a room


def _count(s):
    text = HOUSE.sub("Name", f"{s['title']} {s['text']}")
    return [len(WORD.findall(text)), len(ROOM.findall(text)), len(THEM.findall(text)), len(RULE.findall(text)), 1, len(TABLE.findall(text)), len(THERE.findall(text))]


def _plain(title):
    """"Shopkeeper: Orla Reed" -> "shopkeeper"."""
    return re.sub(r"[\W\d_]+", " ", title.split(":")[0]).strip().lower()


def about_itself(s, top=False):
    """Is this chapter about the book: its credits, its licence, its trade marks? A line on who drew the map makes no notice of a room: a good part of its words must stand in sentences of that kind."""
    if (ABOUT_IT if top else ABOUT_DEEP).match(s["title"].strip(" :")):
        return True
    said = [x for x in SENTENCE.split(s["text"]) if WORD.search(x)]
    legal = [x for x in said if LEGAL.search(x)]
    return len(legal) > 1 and 5 * sum(len(WORD.findall(x)) for x in legal) >= 2 * sum(len(WORD.findall(x)) for x in said)


def _sum(counts):
    return [sum(x) for x in zip(*counts)]


def told(c, enough=12):
    """What a text with these counts tells of: "places", "rules", or "" for neither."""
    words, room, them, rule, *_ = c
    if words < 60:
        return ""
    place, rate = room + 2 * them, 1000 / words
    if place * rate >= enough and place > 2 * rule:
        return "places"
    return "rules" if rule * rate >= 8 and rule > 1.5 * place else ""


# "7. The Drowned Bell: Under the pier ...", "7. The Drowned Bell. Under the pier ..."
ENTRY = re.compile(r"^(\d{1,3})[.)]\s*([^\W\d_][^:.\n]{1,60}(?:\([^)\n]*\))?)[:.]\s+(?=\S)")
# "Cut the wood", "Take a plank": an order to the reader. "Behind the Door" is a place.
ORDER = re.compile(r"^(?!(?:%s)\b)[A-Z][a-z]+(?<!ing) (?:the|an?|your|it|them|this|these|each|every|all|both|one|two|three|four)\b" % "|".join(
    "The A An This That These Those In On At By Of To Up And Or But If When While Where Once After Before Behind Below Beneath Under Above Over Beyond Beside Between Inside Outside Within Into Onto Through "
    "Across Along Around Among Against Near Next Past Toward Towards Down Off From For With Without As Is Are All Both Only Even Every Each Not Here There".split()))
NO_CAPITAL = frozenset("the a an of and or in on at to by for from with under over near".split())


def _a_name(title):
    """"Coat Room", "Hall of the Weir", "Old gate" are names of places. "The guards leave" is a sentence."""
    words = re.findall(r"[^\W\d_][\w'\u2019-]*", title)
    return bool(words) and not ORDER.match(title) and (all(w[0].isupper() or w in NO_CAPITAL for w in words) or len(words) < 5 and bool(ROOM.fullmatch(words[-1])))


def numbered(tree, pages):
    """Places told in one paragraph each, one numbered after the other, are places of their own,
    though no title stands over them. `pages`: {page: its text}, to know where each one is."""
    out = []
    for s in tree:
        out.append(s)
        at = [(i, k, m) for i, p in enumerate(s["parts"]) if p["kind"] == "text" for k, para in enumerate(p["text"].split("\n\n")) if (m := ENTRY.match(para))]
        run = []
        for x in at:
            if int(x[2][1]) == len(run) + 1:
                run.append(x)
        if len(run) < 5 or told(_count(s), 8) != "places":
            continue
        # What one place says: all up to the next, and of the last one only its own paragraph. A list of rumours or of steps has numbers too, and a sentence or two to each.
        # A key to a map is as short, but over its lines stand names and no sentences, and next to every one tells of a room.
        at_all = [(i, k, para) for i, p in enumerate(s["parts"]) for k, para in enumerate(p["text"].split("\n\n") if p["kind"] == "text" else (None,))]
        begins = [next(n for n, x in enumerate(at_all) if x[:2] == y[:2]) for y in run]
        mine = [at_all[a:b] for a, b in zip(begins, [*begins[1:], begins[-1] + 1])]
        said = [" ".join(x[2] or "" for x in one) for one in mine]
        named = [_a_name(m[2]) for _, _, m in run]
        long_ones = [len(WORD.findall(x)) >= SHORT and (m[0].rstrip().endswith(":") or name and bool(ROOM.search(x))) for x, name, (_, _, m) in zip(said, named, run)]
        a_key = [name and bool(ROOM.search(x)) for x, name in zip(said, named)]
        orders = sum(bool(ORDER.match(m[2]) or ORDER.match(x[m.end():])) for x, (_, _, m) in zip(said, run))
        if 2 * orders >= len(run) or 4 * sum(long_ones) < 3 * len(run) and 10 * sum(a_key) < 9 * len(run) - 5:
            continue
        # Where each of the others is one paragraph, what follows the last is of the chapter.
        after = at_all[begins[-1] + 1][:2] if begins[-1] + 1 < len(at_all) and 4 * sum(len(x) == 1 for x in mine[:-1]) >= 3 * len(mine[:-1]) else None
        starts, now, page = {(i, k): m for i, k, m in run}, s, s["page"]
        parts, s["parts"], s["text"] = s["parts"], [], ""
        for i, p in enumerate(parts):
            for k, para in enumerate(p["text"].split("\n\n")) if p["kind"] == "text" else ((0, None),):
                m = starts.get((i, k))
                if after == (i, k):
                    now = s
                if m:
                    page = next((n for n in range(page, s["lastPage"] + 1) if re.search(rf"^\W*{m[1]}[.)]\s*{re.escape(m[2][:12])}", pages.get(n, ""), re.M)), page)
                    now = {**s, "id": f"{s['id']}/{m[1]}-{re.sub(r'[^a-z0-9]+', '-', m[2].lower()).strip('-')}", "parent": s["id"], "depth": s["depth"] + 1,
                           "title": f"{m[1]}. {m[2]}", "page": page, "lastPage": page, "parts": [], "text": ""}
                    out.append(now)
                    para = para[m.end():]
                if para is None:
                    now["parts"].append(p)
                elif now["parts"] and now["parts"][-1]["kind"] == "text" and now["parts"][-1].get("cut"):
                    now["parts"][-1]["text"] += "\n\n" + para
                else:
                    now["parts"].append({"kind": "text", "text": para, "cut": True})
        for x in out[out.index(s):]:
            for p in x["parts"]:
                p.pop("cut", None)
            x["text"] = "\n\n".join(p["text"] for p in x["parts"] if p.get("text"))
    for i, s in enumerate(out):
        s["order"] = i
    return out


def without(sections, taken, words=""):
    """The tree without what another reader found: a spell under a title of its own is a spell, and no place. `taken`: {(title in plain small letters, page)}, `words`: all that they say, flat.
    A chapter of which nothing else is left goes with it."""
    gone, kids = set(), {}
    for s in sections:
        kids.setdefault(s["parent"], []).append(s["id"])
        if s["parent"] in gone or (_plain(s["title"]), s["page"]) in taken or len(start := pdf_layout._flat(s["text"])[:60]) == 60 and start in words:
            gone.add(s["id"])
    for s in reversed(sections):
        mine = kids.get(s["id"])
        if mine and gone.issuperset(mine) and len(WORD.findall(s["text"])) < 60:
            gone.add(s["id"])
    left = [s for s in sections if s["id"] not in gone]
    for i, s in enumerate(left):
        s["order"] = i
    return left


def places(tree, catalogue=False):
    """`catalogue`: it has more creatures and things than places. Such a book is none of places, whatever is told of each,
    and only a long chapter of them is more than the story to one thing."""
    kids, own = {}, {s["id"]: _count(s) for s in tree}
    for s in tree:
        kids.setdefault(s["parent"], []).append(s)
    sums = dict(own)
    for s in reversed(tree):                    # a part stands after what it is a part of
        if s["parent"] in sums:
            sums[s["parent"]] = _sum((sums[s["parent"]], sums[s["id"]]))
    judged = {i: told(c) for i, c in sums.items()}
    beasts = {s["id"]: sum(p["kind"] == "monster" for p in s["parts"]) for s in tree}
    for s in reversed(tree):
        if s["parent"] in beasts:
            beasts[s["parent"]] += beasts[s["id"]]
    # "Description" and "Inventory" under every shop, "Rumors" and "Conclusion" under every quest: chapters of one form are of one nature.
    # A long list of goods in each says nothing of places, so there the part speaks that is about them.
    form = {s["id"]: {_plain(k["title"]): sums[k["id"]] for k in kids.get(s["id"], ())} for s in tree}
    for mine in kids.values():
        left = [s for s in mine if len(form[s["id"]]) > 1]
        while left:
            first = form[left[0]["id"]]
            like = [s for s in left if 2 * len(form[s["id"]].keys() & first.keys()) >= len(first)]
            if len(like) > 2:
                says = told(_sum(sums[s["id"]] for s in like))
                if not says and len(like) > 4 and told(_sum(sums[s["id"]] for s in like), 8) == "places":
                    says = next(("places" for part in first if told(_sum(f[part] for s in like if part in (f := form[s["id"]])), 30) == "places"), "")
                judged.update({s["id"]: says for s in like})
            left = [s for s in left if s not in like]
    # Chapters of creatures belong to the creatures, whatever caves they live in.
    dens = {i for i, n in beasts.items() if n > 4 and 3 * n > sums[i][4]}
    itself = {s["id"] for s in tree if about_itself(s, s["parent"] is None)}
    top, keep = kids.get(None, []), {}

    def take(s, parent=None, depth=0):
        """Keep it with all under it, but for a chapter of rules."""
        if judged[s["id"]] == "rules" and sums[s["id"]][0] >= 150 or s["id"] in dens and judged[s["id"]] != "places":
            return
        if s["id"] in itself:
            for k in kids.get(s["id"], ()) if parent or not ABOUT_IT.match(s["title"]) else ():     # what a notice, set larger, happens to stand over
                if judged[k["id"]] == "places":
                    take(k, parent, depth)
            return
        keep[s["id"]] = {**s, "parent": parent, "depth": depth}
        for k in kids.get(s["id"], ()):
            take(k, s["id"], depth + 1)

    def held():
        return _sum([[0] * 7, *(c for i, c in own.items() if i in keep)])

    total, todo = _sum([[0] * 7, *own.values()]), list(top)
    while todo:
        s = todo.pop()
        c = sums[s["id"]]
        if judged[s["id"]] == "places":
            take(s)
        else:
            todo += kids.get(s["id"], ())
    words, *_, titles, _, _ = held()
    mostly = not catalogue and words >= LEAST and titles >= PARTS and 2 * words >= total[0] and 1000 * total[1] >= 8 * total[0] and total[1] >= 4 * total[5]
    keep.clear()

    def sure(mine):
        """Places that are there, and told to a reader: not talk of what a castle costs, and not advice on how a game is led."""
        words, rooms, them, _, titles, table, there = _sum([[0] * 7, *(sums[x["id"]] for x in mine)])
        return words >= (LONG if catalogue else SURE) and titles >= PARTS and rooms + 2 * them >= 4 * table and 1000 * rooms >= 8 * words \
            and 1000 * (rooms + 2 * them) >= 25 * words and 1000 * (there + them) >= 13 * words and 3 * sum(beasts[x["id"]] for x in mine) <= titles

    def look(mine):
        """In a book that is something else: only what is sure. Small chapters are judged with those beside them."""
        run = []
        for s in [*mine, None]:
            if s and s["id"] not in itself and (judged[s["id"]] == "places" and (sums[s["id"]][0] < SURE or sure([s])) or run and sums[s["id"]][0] < 60 and not kids.get(s["id"])):
                run.append(s)
                continue
            while run and judged[run[-1]["id"]] != "places" and not NUMBERED.match(run[-1]["title"]):
                run.pop()
            run = [x for x in run if not FRONT.match(x["title"])]
            whole = sure(run)
            for x in run:
                if whole:
                    take(x)
                else:
                    look(kids.get(x["id"], ()))
            run = []
            if s:
                look(kids.get(s["id"], ()))

    if mostly:                                  # the chapters between them, on people and on what happened long ago, belong to it
        for s in top:
            take(s)
    else:
        look(top)
    words, _, them, *_ = held()
    kept = [keep[s["id"]] for s in tree if s["id"] in keep]
    for i, s in enumerate(kept):
        s["order"] = i
    return {"sections": kept, "mostly": mostly, "story": 200 * them >= words > 0 and total[2] > total[3],
            "rules": 200 * total[3] >= total[0] > 0 and 3 * total[3] > total[1] + 2 * total[2]}
