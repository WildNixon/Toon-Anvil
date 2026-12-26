"""Is this the same book as one that is here already, under another name?

Two files of one book often differ in every byte: bought twice, saved again, stamped
for another buyer. Their words are the same. From the words of a book a small mark
is made: of all runs of five words, each made a number, the smallest 200. Two books
share as many of these as they share words.

    mark(pages)           {"words": n, "runs": [numbers]}, or None for a file with few words
    alike(a, b)           0.0 to 1.0
    same_book(a, b)       True when they are one book

And inside one book: a spell printed in its chapter and again at the back is one spell.

    told_alike(a, b)      two texts with the same numbers, and the same words but for a slip
    once(rows)            the rows without the second printing, which the first names under "also"
"""
from __future__ import annotations

import difflib
import heapq
import re
import zlib

RUNS = 200


def mark(pages):
    words = re.findall(r"[a-z0-9]+", re.sub(r"(?<=[a-z])-\s*\n\s*(?=[a-z])", "", "\n".join(pages).lower()))
    if len(words) < 150:
        return None
    runs = {zlib.crc32(" ".join(words[i:i + 5]).encode()) for i in range(len(words) - 4)}
    return {"words": len(words), "runs": heapq.nsmallest(RUNS, runs)}


def alike(a, b):
    if not a or not b:
        return 0.0
    one, two = set(a["runs"]), set(b["runs"])
    least = heapq.nsmallest(RUNS, one | two)
    return sum(1 for x in least if x in one and x in two) / len(least)


def same_book(a, b):
    """A later printing with a chapter more is another book; one with a few letters put right is not."""
    return bool(a and b) and min(a["words"], b["words"]) >= 0.95 * max(a["words"], b["words"]) and alike(a, b) >= 0.85


# Two of these are two things, however near their letters are: what a rule is about, how much, and whether at all.
TELLS = re.compile(r"(?:acid|bludgeoning|cold|fire|force|lightning|necrotic|piercing|poison|psychic|radiant|slashing|thunder|strength|dexterity|constitution|intelligence|wisdom|charisma|"
                   r"blinded|charmed|deafened|exhaust\w+|frightened|grappled|incapacitated|invisible|paralyzed|petrified|poisoned|prone|restrained|stunned|unconscious|"
                   r"tiny|small|medium|large|huge|gargantuan|no|not|never|without|cannot|cant|dont|doesnt|isnt|arent|wont|increas\w+|decreas\w+|(?:dis)?advantage|"
                   r"one|two|three|four|five|six|seven|eight|nine|ten|twice|half|double|first|second|third|gain\w*|regain\w*|lose\w*|short|long|bonus|melee|ranged)")


def _slip(a, b):
    """Is `b` the word `a` with a letter or two misread or lost?"""
    if a == b:
        return True
    if TELLS.fullmatch(a) and TELLS.fullmatch(b) or min(len(a), len(b)) < 3 or abs(len(a) - len(b)) > 2:
        return False
    # The least number of letters to change, put in or take out; more than two is another word, and in a short one more than one.
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        old, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            old, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, old + (x != y))
    return row[-1] <= (2 if min(len(a), len(b)) > 5 else 1)


def told_alike(a, b):
    """The same numbers, and the same words but for a few slips of a letter or two. Another number is another thing, a sword +1 is no sword +2; so is another word: a ring against fire is none against cold."""
    if re.findall(r"\d+", a) != re.findall(r"\d+", b):
        return False
    one, two = (re.findall(r"[^\W_]+", re.sub(r"(?<=\w)['\u2019](?=\w)", "", t).lower()) for t in (a, b))
    joined = "".join(one), "".join(two)
    if joined[0] == joined[1]:
        return True
    if min(map(len, joined)) <= 200 or min(map(len, joined)) < 0.97 * max(map(len, joined)):
        return False
    slips = 0
    for how, i, i2, j, j2 in difflib.SequenceMatcher(None, one, two, False).get_opcodes():
        if how == "equal" or "".join(one[i:i2]) == "".join(two[j:j2]):
            continue                                     # a word cut in two is no slip
        if i2 - i == j2 - j:
            if not all(map(_slip, one[i:i2], two[j:j2])):
                return False
        elif {*one[i:i2], *two[j:j2]} - {"a", "an", "the"} and not _slip("".join(one[i:i2]), "".join(two[j:j2])):
            return False
        slips += max(i2 - i, j2 - j)
    return slips <= max(3, 0.03 * len(one))


def once(rows):
    """What a book prints twice under one name and in the same words is one thing, with every page it stands on."""
    out, named = [], {}
    for r in rows:
        name = re.sub(r"[\W_]+", "", r.get("title") or "").lower()
        twin = next((x for x in named.get(name, ()) if told_alike(x["text"], r["text"])), None) if name and r.get("text") else None
        if twin is None:
            named.setdefault(name, []).append(r)
            out.append(r)
        elif r.get("page") and r["page"] != twin.get("page"):
            twin["also"] = sorted({*twin.get("also", []), r["page"], *r.get("also", [])})
    return out
