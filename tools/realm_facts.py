"""What is free to use about a published setting: names of places, gods, people and groups out of Wikidata, and the first
lines of their articles out of Wikipedia. Asked only when the DM presses for it (app/modes/dm/realm.js).

What leaves this computer: the number Wikidata has for the setting, and the titles of its articles. Nothing of the
campaign, and nobody's name.

What comes back is kept in the DM's own pack (data/realms/) and is no part of the app. Wikidata is public domain (CC0).
A text of Wikipedia is CC BY-SA 4.0, so each keeps the address of its article. Nothing of any book is asked for.

Most settings have next to nothing there. For those the DM's own books are the source, and the page says so: only the
settings in FREE are offered here.

    python tools/realm_facts.py forgotten-realms      (prints how much there is; saves nothing)"""
from __future__ import annotations

import json
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# The setting, and what Wikidata calls it. FREE in app/core/realm.js has the same names.
FREE = {"forgotten-realms": ("Q853499",), "greyhawk": ("Q2447657",), "dragonlance": ("Q746244",)}
QUERY = "https://query.wikidata.org/sparql"
WIKI = "https://en.wikipedia.org/w/api.php"
AGENT = "ToonAnvil (a local game master's tool)"
MOST_BYTES = 12 * 1024 * 1024
MOST_ARTICLES = 300
AT_ONCE = 20                             # the most that Wikipedia gives the first lines of in one answer
PAUSE = 1.0                              # between two questions to Wikipedia
ENOUGH = 75.0                            # seconds for all of it: what has come by then is what there is
LONGEST = 420
# What a thing is, by the words of its class. The first that fits; what fits none is left out (species, spells, novels).
KINDS = (
    ("god", r"\b(deity|demigod|archfey|archdevil|demon lord|pantheon|quasi-deity)\b"),
    ("faction", r"\b(organization|order of chivalry|company|family|cult|ethnic group)\b"),
    ("event", r"\b(war|occurrence|disaster)\b"),
    ("place", r"\b(country|region|town|city|city-state|village|mountain|forest|river|island|lake|valley|continent|ruins|fortress|bay|castle|hamlet|"
              r"marsh|magocracy|sea|moor|pass|county|settlement|glacier|desert|swamp|kingdom|dungeon|megadungeon|strait|tower|archipelago|oasis|location|"
              r"canyon|ocean|inn|prison|bridge|library|waterfall|ford|peninsula|plain|tomb|hill|cliff|volcano|cape|cave|house|grassland|road|trail|"
              r"fjord|confederation|monument|sound|planet|moon|plane)\b"),
    ("person", r"\b(character|human|drow|half-elf|lich|tiefling|illithid|elf|dwarf|dragon|halfling|githyanki)\b"),
)
NOT_ONE = re.compile(r"\b(race|class|species|creature type|ability|language|substance|entities|calendar|timeline|campaign setting|novel|film)\b")
ID = re.compile(r"Q\d+\Z")


class NoFacts(Exception):
    """One plain sentence for the DM."""


def _get(url: str, asked: dict, timeout: float) -> dict:
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(asked)}", headers={"User-Agent": AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        raw = res.read(MOST_BYTES + 1)
    if len(raw) > MOST_BYTES:
        raise ValueError("the answer is too long")
    got = json.loads(raw.decode("utf-8"))
    if not isinstance(got, dict):
        raise ValueError("the answer is no record")
    return got


def _asking(ids) -> str:
    of = " ".join(f"wd:{i}" for i in ids if ID.match(i))
    name = lambda what: f'?{what} rdfs:label ?{what}L FILTER(LANG(?{what}L) = "en")'
    return (f"SELECT ?x ?xL ?c ?cL ?inL ?landL ?byL ?a WHERE {{ VALUES ?u {{ {of} }} ?x wdt:P1080 ?u ; wdt:P31 ?c . {name('x')} . {name('c')} . "
            f"OPTIONAL {{ ?x wdt:P17 ?in . {name('in')} }} OPTIONAL {{ ?x wdt:P706|wdt:P361 ?land . {name('land')} }} "
            f"OPTIONAL {{ ?x wdt:P47 ?by . {name('by')} }} "
            "OPTIONAL { ?a schema:about ?x ; schema:isPartOf <https://en.wikipedia.org/> } }")


def line(text, most: int = LONGEST) -> str:
    """On one line, and whole sentences as far as they fit."""
    text = " ".join(str(text or "").split())
    if len(text) <= most:
        return text
    cut = text[:most]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[:end + 1] if end > 60 else cut.rsplit(" ", 1)[0] + "\u2026"


def kind_of(classes) -> str:
    """What these classes make of it, or "" when it is none of ours."""
    said = [c.lower() for c in classes if not NOT_ONE.search(c.lower())]
    return next((kind for kind, words in KINDS if any(re.search(words, c) for c in said)), "")


def sorted_out(rows: list) -> list[dict]:
    """One entry for each thing, out of the rows of the answer: [{"name", "kind", "is", "in", "near", "url", "title"}]."""
    found: dict = {}
    for row in rows:
        at = {k: v.get("value", "") for k, v in row.items() if isinstance(v, dict)} if isinstance(row, dict) else {}
        key, name = at.get("x", ""), line(at.get("xL"), 120)
        if not key or not name:
            continue
        one = found.setdefault(key, {"name": name, "classes": set(), "in": set(), "land": set(), "near": set(), "title": "", "url": key.replace("http://", "https://")})
        for field, word in (("classes", "cL"), ("in", "inL"), ("land", "landL"), ("near", "byL")):
            if at.get(word):
                one[field].add(line(at[word], 120))
        if at.get("a", "").startswith("https://en.wikipedia.org/wiki/"):
            one["title"] = urllib.parse.unquote(at["a"].rsplit("/wiki/", 1)[1]).replace("_", " ")
    out = []
    for one in found.values():
        kind = kind_of(one["classes"])
        if not kind:
            continue
        # The plainest of its classes says what it is.
        what = min((c for c in one["classes"] if kind_of([c]) == kind), key=lambda c: (len(c), c))
        what = re.sub(r"^fictional | in a work of fiction$", "", what)
        out.append({"name": one["name"], "kind": kind, "is": what, "in": sorted((one["in"] or one["land"]) - {one["name"]})[:3],
                    "near": sorted(one["near"] - {one["name"]})[:12], "title": one["title"], "url": one["url"]})
    return sorted(out, key=lambda f: (f["name"].casefold(), f["url"]))


def patient(get, rest, until: float):
    """`get`, and once more when they ask for a pause that there is time for."""
    def asks(*asked):
        try:
            return get(*asked)
        except urllib.error.HTTPError as e:
            said = str((e.headers or {}).get("Retry-After") or "")
            wait = min(int(said), 3600) if said.isdigit() else 10
            if e.code != 429 or time.monotonic() + wait > until:
                raise
            rest(wait + 1)
            return get(*asked)
    return asks


def articles(titles: list, until: float, get=None, rest=time.sleep) -> tuple[dict, bool]:
    """({title: the first lines of its article}, did all of them come?). In another order each time: when they stop
    answering halfway, the next asking brings others, and the page keeps both."""
    get, out = patient(get or _get, rest, until), {}
    titles = random.sample(titles, len(titles))
    for i in range(0, len(titles), AT_ONCE):
        if i:
            rest(PAUSE)
        if time.monotonic() > until:
            return out, False
        some = titles[i:i + AT_ONCE]
        try:
            got = get(WIKI, {"action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1, "exlimit": AT_ONCE, "format": "json",
                             "formatversion": 2, "titles": "|".join(some)}, 20).get("query") or {}
            back = {r["to"]: r["from"] for r in got.get("normalized") or []}
            for page in got.get("pages") or []:
                if page.get("extract"):
                    out[back.get(page["title"], page["title"])] = line(page["extract"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return out, False                            # they ask to be left alone for a while: what there is will do
    return out, True


def facts(setting, get=None, rest=time.sleep) -> dict:
    """{"facts": [{"name", "kind", "is", "in", "near", "url", "text", "textUrl"}], "whole"} for one of FREE. Raises NoFacts."""
    if not isinstance(setting, str) or setting not in FREE:
        raise NoFacts("There are no free facts for that setting. Use your own books.")
    until = time.monotonic() + ENOUGH
    try:
        rows = patient(get or _get, rest, until)(QUERY, {"query": _asking(FREE[setting]), "format": "json"}, 60)["results"]["bindings"]
        found = sorted_out(rows)
    except urllib.error.HTTPError as e:
        raise NoFacts(f"Wikidata did not give an answer ({e.code}). Try it again in a few minutes.") from None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise NoFacts("Wikidata could not be reached. Is this computer on the internet? Nothing was changed.") from None
    titles = list(dict.fromkeys(f["title"] for f in found if f["title"]))[:MOST_ARTICLES]
    said, whole = articles(titles, until, get, rest)
    out = []
    for f in found:
        title = f.pop("title")
        text = said.get(title, "")
        out.append({**f, "text": text, "textUrl": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")) if text else ""})
    return {"facts": out, "whole": whole}


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in FREE:
        print(f"Say which one: {', '.join(FREE)}.")
        return 2
    try:
        got = facts(argv[0])
    except NoFacts as e:
        print(e)
        return 1
    kinds: dict = {}
    for f in got["facts"]:
        kinds[f["kind"]] = kinds.get(f["kind"], 0) + 1
    print(f"{len(got['facts'])} facts ({', '.join(f'{k} {n}' for k, n in sorted(kinds.items()))}), "
          f"{sum(bool(f['text']) for f in got['facts'])} with a few lines about them, {sum(bool(f['in']) for f in got['facts'])} with where they lie."
          + ("" if got["whole"] else " Not all of the articles came."))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
