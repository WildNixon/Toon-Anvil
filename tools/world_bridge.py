"""The DM's own regions and factions as a world of the world engine, and the history back in the DM's names.

    land = {"places": [{"id", "name", "power": a power's id or None, "size", "terrain", "coast"}],
            "powers": [{"id", "name"}], "touch": [[a place's id, another's, "land" or "sea"]],
            "ties": [[a power's id, another's, "war", "rival" or "ally"]]}         how they stand today; may be left out

A place is a province of the engine and a power is a realm. Land that nobody holds is a realm of its own, told as "the
people of" that place. Inside, each has a mark for a name: letters only, worked from its id alone. So a new name or
another order of the lists changes nothing of what happens, and a name may hold anything: a number, a colon, an emoji.

NOTHING OF THE ENGINE'S OWN SETTING IS TOLD. The engine's sentences are not passed on. Each is known by its pattern
(SAID) and said again here, in words that are true of any world of fantasy; one that has no pattern is not told at all.
The houses, the bloodlines and the map of hexes are left out of the year, and nothing lies near a wasteland.

What holds what is the DM's and never changes here: a town that was taken in a war goes back at its peace, or before
the last year where there is none yet. IT ENDS IN TODAY. Who is at war by now is for the DM to say: a war of theirs gets
a beginning and a cause some years before the last, and is still on in it (_today); and no other war begins so late that
it would be. Those who are rivals or allies today have been so for some time.

How many people live in a place, how far apart two places lie and how the weather is shared out are first guesses from
four sizes and ten kinds of land. Every such number is PROVISIONAL: nobody has played them. How often war comes is the
engine's own and goes by no land: two or three in 300 years for all of it, in years drawn from the seed alone. So with
many regions each has fewer wars, and a size or a border put right changes who fights, why and how it ends, not when.

It raises ValueError with one plain sentence for the DM. tools/world_history.py is who asks.
"""
from __future__ import annotations

import hashlib
import re

MOST_PLACES = 40
MOST_NAME = 200
MOST_ID = 100
SIZES = {"tiny": (20000, 1), "small": (60000, 2), "middling": (160000, 3), "large": (400000, 4)}   # people fed on good
#                                                                                   land, days from its edge to its seat
# The campaign's word for the land: the engine's, and how much of good land's harvest it gives, in thousandths.
TERRAIN = {"forest": ("forest", 900), "mountain": ("mountains", 500), "swamp": ("marsh", 600), "coast": ("open", 1000),
           "underdark": ("mountains", 400), "urban": ("open", 1300), "desert": ("desert", 350),
           "arctic": ("desert", 300), "grave": ("hills", 500), "planar": ("open", 800)}
OTHER_LAND = "forest"                    # what the rest of the app takes a word for that it does not know
NO_SKY = ("underdark", "planar")         # no rain falls there and no storm stands over it
FIRST_PEOPLE = 50                        # one in so many of those the land feeds live there in the first year
SEA_DAYS, HILL_DAYS = 2, 1
SIDES = {"land": 5, "sea": 4}            # how wide a border is, in the engine's measure
PLACES_A_ZONE, MOST_ZONES = 6, 4         # the engine's own made-up world has four, of six provinces each
LEADERS = 3                              # one realm in so many, the largest, learns first
OPENING = 500                            # the first year any two may meet, as in the made-up world
DRAWN_TO = 1600                          # the last year that ties between realms are drawn for
TIES = ("war", "rival", "ally")           # how two powers may be said to stand today
TODAY = (40, 120)                        # they have stood so for 40 years at least, and up to 120 more
WAR_AGE = (2, 6)                         # a war of today began so many years ago: room for an army to march, and fewer
#                                          than the engine lets any war last (war_most)
TRIES = 5                                # so often a war of today begins in another year, until it has a fight in it
LEFT_OUT = ("sheet", "houses", "kin")
MOST_RULED = 40                          # what the DM struck and stated, in one history
# What the DM can strike, and for how many years after it that does not come to the same place or the same two either. A
# war that is struck takes its battles and its peace with it. An army that did not sit down before a town in the year
# the DM struck would sit there the next: so what belongs to a war stays away for as long as one can last.
STRIKES = {"war": 0, "battle": 8, "siege": 8, "taking": 8, "retreat": 8, "sickness": 5, "hunger": 5, "failed harvest": 0}
TELL = 5                                 # sentences of a battle
NO_RUIN = 30                             # a wall that did not fall in one year would fall in the next
RULES = "land-1"                         # changes when the numbers above or the way a land is made change

_ID = "[a-z]{24}"
_MARK = re.compile("Zq([prz])" + _ID)


# --------------------------------------------------------------------------
# what was sent
# --------------------------------------------------------------------------


def _text(value, most: int, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} must be given in words.")
    if len(value) > most:
        raise ValueError(f"{what} can be {most} letters at most: \"{value[:40].strip()}...\" is longer.")
    return value


def _name(value, what: str) -> str:
    """A name on one line. A half of a letter, which no file can hold, becomes a question mark."""
    text = " ".join("".join(ch if ch.isprintable() or ch.isspace() or ord(ch) > 159 else " "
                            for ch in _text(value, MOST_NAME, what)).split())
    return _text(text.encode("utf-16", "surrogatepass").decode("utf-16", "replace").replace("\ufffd", "?"),
                 MOST_NAME, what)


def _rows(land: dict, key: str, most: int, many: str) -> list:
    rows = land.get(key, [])
    if not isinstance(rows, list):
        raise ValueError(f"The land's {key} must be a list.")
    if len(rows) > most:
        raise ValueError(many)
    return rows


def checked(land) -> dict:
    """The land, checked, with everything in the order of the ids, and nothing in it that was not asked for. How long
    each list is comes first: this runs in the server, and a body can be large."""
    if not isinstance(land, dict):
        raise ValueError("The land must be given as its places, its powers and what touches what.")
    too_many = f"A history can hold {MOST_PLACES} regions at most."
    places = _rows(land, "places", MOST_PLACES, too_many)
    powers = _rows(land, "powers", MOST_PLACES, f"A history can hold {MOST_PLACES} factions at most.")
    touch = _rows(land, "touch", 2 * MOST_PLACES * MOST_PLACES, "The list of regions that touch is too long.")
    stand = _rows(land, "ties", MOST_PLACES * MOST_PLACES, "The list of how your factions stand is too long.")
    if not places:
        raise ValueError("A history of your regions needs one region at least.")
    held, lands, pairs = {}, {}, set()
    for row in powers:
        if not isinstance(row, dict):
            raise ValueError("Each faction must be given with its id and its name.")
        key = _text(row.get("id"), MOST_ID, "A faction's id")
        if key in held:
            raise ValueError("Two factions were sent with the same id.")
        held[key] = {"id": key, "name": _name(row.get("name"), "A faction's name")}
    for row in places:
        if not isinstance(row, dict):
            raise ValueError("Each region must be given with its id, its name, its size and its land.")
        key, name = _text(row.get("id"), MOST_ID, "A region's id"), _name(row.get("name"), "A region's name")
        if key in lands:
            raise ValueError("Two regions were sent with the same id.")
        power, size, terrain, coast = (row.get(k) for k in ("power", "size", "terrain", "coast"))
        if power is not None and (not isinstance(power, str) or power not in held):
            raise ValueError(f"\"{name}\" is held by a faction that was not sent.")
        if not isinstance(size, str) or size not in SIZES:
            raise ValueError(f"The size of \"{name}\" must be tiny, small, middling or large.")
        if not isinstance(terrain, str) or len(terrain) > MOST_ID:
            raise ValueError(f"The land of \"{name}\" must be one word.")
        if not isinstance(coast, bool):
            raise ValueError(f"Whether \"{name}\" is on the coast must be yes or no.")
        lands[key] = {"id": key, "name": name, "power": power, "size": size,
                      "terrain": terrain if terrain in TERRAIN else OTHER_LAND, "coast": coast}
    for row in touch:
        if not isinstance(row, list) or len(row) != 3 or not all(isinstance(x, str) for x in row):
            raise ValueError("Each two regions that touch must be given as two ids, and land or sea.")
        a, b, how = row
        if a not in lands or b not in lands:
            raise ValueError("A region was said to touch one that was not sent.")
        if a == b:
            raise ValueError(f"\"{lands[a]['name']}\" was said to touch itself.")
        if how not in SIDES:
            raise ValueError("Two regions touch by land or by sea.")
        # Nobody sails from a place that has no coast: there the way goes over land.
        pairs.add((min(a, b), max(a, b), how if lands[a]["coast"] and lands[b]["coast"] else "land"))
    used, ties = {p["power"] for p in lands.values()}, {}
    for row in stand:
        if not isinstance(row, list) or len(row) != 3 or not all(isinstance(x, str) for x in row):
            raise ValueError("How two factions stand must be given as two ids, and war, rival or ally.")
        a, b, how = row
        if a not in held or b not in held:
            raise ValueError("It was said how a faction stands that was not sent.")
        if a == b:
            raise ValueError(f"It was said how \"{held[a]['name']}\" stands with itself.")
        if how not in TIES:
            raise ValueError("Two factions are at war, rivals or allies.")
        if ties.setdefault((min(a, b), max(a, b)), how) != how:
            raise ValueError(f"\"{held[a]['name']}\" and \"{held[b]['name']}\" were said to stand in two ways.")
    return {"places": [lands[k] for k in sorted(lands)], "powers": [held[k] for k in sorted(held) if k in used],
            "touch": [list(p) for p in sorted(pairs)],
            "ties": [[*pair, ties[pair]] for pair in sorted(ties) if used.issuperset(pair)]}


def checked_rulings(rows) -> list[dict]:
    """What the DM struck and stated of a history, checked, in the order it was made: {"id", "do": "strike", "at",
    "kind", "subject", "other"} is one of its lines that never happened, and {"id", "do": "state", "ago", "subject",
    "other"} a war between two that did, so many years before the last. The two are the DM's own ids."""
    if rows is None:
        return []
    if not isinstance(rows, list):
        raise ValueError("What you struck and stated must be a list.")
    if len(rows) > MOST_RULED:
        raise ValueError(f"A history can hold {MOST_RULED} things you struck or stated at most.")
    out = []
    for row in rows:
        if not isinstance(row, dict) or row.get("do") not in ("strike", "state"):
            raise ValueError("Each thing you ruled on is struck or stated.")
        one = {"id": _text(row.get("id"), MOST_ID, "The mark of what you ruled"), "do": row["do"],
               "subject": _text(row.get("subject"), MOST_ID, "Whom it is about")}
        other, year = row.get("other", ""), row.get("at" if one["do"] == "strike" else "ago")
        if not isinstance(other, str) or len(other) > MOST_ID:
            raise ValueError("Whom it is about must be given as ids.")
        if isinstance(year, bool) or not isinstance(year, int) or not 0 <= year <= 5000:
            raise ValueError("What you struck or stated needs its year, as a whole number.")
        if one["id"] in (x["id"] for x in out):
            raise ValueError("Two things you ruled on have the same mark.")
        one.update({"other": other, "at": year, "kind": _text(row.get("kind"), 40, "What happened")} if one["do"] == "strike" else
                   {"other": other, "ago": year})
        out.append(one)
    return out


def _hashed(*parts: str) -> bytes:
    return hashlib.sha256(b"".join(b"%d:" % len(raw) + raw for raw in (p.encode("utf-8", "surrogatepass") for p in parts))).digest()


def mark_of(land: dict) -> str:
    """A short mark of a checked land, its names left out: while it is the same, so is the history."""
    rows = [RULES, *(x for p in land["places"] for x in (p["id"], "-" if p["power"] is None else "+" + p["power"], p["size"],
                                                         p["terrain"], str(p["coast"]))),
            "touch", *(x for row in land["touch"] for x in row)]
    if land["ties"]:                                     # with none it is the mark it was before there were any
        rows += ["ties", *(x for row in land["ties"] for x in row)]
    return _hashed(*rows).hex()[:12]


# --------------------------------------------------------------------------
# the engine's world
# --------------------------------------------------------------------------


def _token(what: str, key: str) -> str:
    """The engine's name for a place (p), a realm (r) or a stretch of weather (z). All are of one length and begin with
    two letters that no word of the engine has together, so none is a part of another or of anything else."""
    n, out = int.from_bytes(_hashed(what, key), "big"), ""
    for _ in range(24):
        n, k = divmod(n, 26)
        out += chr(97 + k)
    return "Zq" + what + out


def _realms(land: dict) -> list[dict]:
    """Who stands for what: each power, and each place that nobody holds. In the order of the ids, a power first."""
    of = {}
    for i, p in enumerate(land["places"]):
        of.setdefault(("", p["power"]) if p["power"] is not None else ("free", p["id"]), []).append(i)
    names = {("", p["id"]): p["name"] for p in land["powers"]}
    names.update({("free", p["id"]): p["name"] for p in land["places"]})
    return [{"id": key[1], "free": key[0] == "free", "name": names[key], "places": of[key],
             "token": _token("r", key[0] + ":" + key[1])} for key in sorted(of, key=lambda k: (k[1], k[0]))]


def _days(land: dict, far: int) -> tuple[list, list]:
    """(the borders, the days from each place to each other): the sum of the steps from seat to seat, the shortest way."""
    places, size = land["places"], len(land["places"])
    at = {p["id"]: i for i, p in enumerate(places)}
    days = [far] * (size * size)
    for i in range(size):
        days[i * size + i] = 0
    out = lambda p: SIZES[p["size"]][1] + HILL_DAYS * (TERRAIN[p["terrain"]][0] == "mountains")
    borders = []
    for a, b, how in land["touch"]:
        i, j = at[a], at[b]                              # the places are in the order of their ids, so i < j
        borders.append((i, j, SIDES[how], how))
        step = out(places[i]) + out(places[j]) + SEA_DAYS * (how == "sea")
        if days[i * size + j] == far or step < days[i * size + j]:
            days[i * size + j] = days[j * size + i] = step
    for m in range(size):
        for a in range(size):
            one = days[a * size + m]
            if one != far:
                for b in range(size):
                    two = days[m * size + b]
                    if two != far and (days[a * size + b] == far or one + two < days[a * size + b]):
                        days[a * size + b] = one + two
    return sorted(borders), days


def _middle(zone: list, days: list, size: int, far: int, places: list) -> int:
    """The place a stretch is named after: one under the sky, that reaches the most of it, and is nearest to them all."""
    def key(a: int) -> tuple:
        ways = [days[a * size + b] for b in zone]
        return (places[a]["terrain"] in NO_SKY, ways.count(far), sum(d for d in ways if d != far), a)
    return min(zone, key=key)


def _zones(land: dict, days: list, far: int) -> list[dict]:
    """The stretches of country that share their weather: what lies together, cut where it is largest. Places that no
    way joins are put with others only so that the weather is not told for each of them."""
    places, size, zones, seen = land["places"], len(land["places"]), [], set()
    for a in range(size):
        if a not in seen:
            zones.append([b for b in range(size) if days[a * size + b] != far])
            seen.update(zones[-1])
    want = max(1, min(MOST_ZONES, -(-size // PLACES_A_ZONE)))
    while len(zones) > 1:                                # the smallest together first: a lone island has no weather
        one, two = sorted(zones, key=lambda z: (len(z), z))[:2]                                     # of its own
        if len(zones) <= want and len(one) + len(two) > size // want:
            break
        zones = [z for z in zones if z is not one and z is not two] + [sorted(one + two)]
    while len(zones) < want:
        most = max(zones, key=lambda z: (len(z), [-a for a in z]))
        if len(most) < 2:
            break
        way = lambda a, b: days[a * size + b] if days[a * size + b] != far else 10 ** 6
        _gone, one, two = max((way(a, b), -a, -b) for a in most for b in most if a < b)
        near = [a for a in most if way(a, -one) <= way(a, -two)]
        zones = [z for z in zones if z is not most] + [near, [a for a in most if a not in near]]
    out = []
    for z in sorted(zones):
        m = _middle(z, days, size, far, places)
        out.append({"places": z, "middle": m, "alone": all(days[m * size + b] == far for b in z if b != m),
                    "sky": any(places[a]["terrain"] not in NO_SKY for a in z), "token": _token("z", places[m]["id"])})
    return out


def _stood(land: dict, seed: int, last: int) -> list[tuple]:
    """How the DM's powers stand today: (the lower mark, the higher, war, rival or ally, since when)."""
    from worldengine import chance
    marks = {("" if r["free"] else r["id"]): r["token"] for r in _realms(land)}
    return [(marks[a], marks[b], how, max(1, last - TODAY[0] - chance.pick(seed, "today", marks[a], marks[b], of=TODAY[1])))
            for a, b, how in land["ties"]]


def _led_up(drawn: dict, stood: list, seed: int) -> dict:
    """The drawn ties with those of today among them. What was drawn for two of the DM's ends where it would deny how
    they stand now. Two that are at war today are rivals, or one has a claim on land of the other: that is its cause."""
    from worldengine import chance
    hostile, ties = ("rival", "claim", "embargo"), list(drawn["ties"])
    for a, b, how, since in stood:
        kept = []
        for t in ties:
            if {t["a"], t["b"]} == {a, b} and (t["kind"] in hostile) == (how == "ally"):
                if t["since"] >= since:
                    continue
                t = {**t, "until": since - 1 if t["until"] is None else min(t["until"], since - 1)}
            kept.append(t)
        kind = "alliance" if how == "ally" else "claim" if how == "war" and chance.pick(seed, "cause", a, b, of=2) else "rival"
        one, two = (a, b) if chance.pick(seed, "whose", a, b, of=2) else (b, a)
        ties = [*kept, {"kind": kind, "a": one, "b": two, "since": since, "until": None}]
    return {**drawn, "ties": ties}


def world_of(land: dict, seed: int, last: int = 900) -> dict:
    """The engine's world of a checked land. Who hates, claims and helps whom is drawn from the seed, among those that
    touch, and leads up to how the DM's powers stand in the `last` year."""
    from worldengine import land as ground
    from worldengine import relations
    places, realms = land["places"], _realms(land)
    borders, days = _days(land, ground.FAR)
    zones = _zones(land, days, ground.FAR)
    of = {i: r for r, realm in enumerate(realms) for i in realm["places"]}
    zone = {i: z for z, row in enumerate(zones) for i in row["places"]}
    room = [SIZES[p["size"]][0] * TERRAIN[p["terrain"]][1] // 1000 for p in places]
    people = [n // FIRST_PEOPLE for n in room]
    added = lambda values: [sum(values[i] for i in r["places"]) for r in realms]
    touch = sorted({(min(of[a], of[b]), max(of[a], of[b])) for a, b, _sides, _how in borders if of[a] != of[b]})
    names, large = [r["token"] for r in realms], added(room)
    first = sorted(range(len(realms)), key=lambda r: (-large[r], r))[:-(-len(realms) // LEADERS)]
    return {"realms": names, "people": added(people), "room": large, "rivers": touch, "routes": [],
            "leaders": sorted(first), "opening": OPENING, "zones": [z["token"] for z in zones],
            "waste_near": [0] * len(zones), "borders": borders, "days": days,
            "provinces": [{"name": _token("p", p["id"]), "realm": of[i], "people": people[i], "room": room[i],
                           "kind": TERRAIN[p["terrain"]][0], "coast": p["coast"], "zone": zone[i]}
                          for i, p in enumerate(places)],
            **_led_up(relations.drawn(names, touch, seed, OPENING, DRAWN_TO), _stood(land, seed, last), seed)}


# --------------------------------------------------------------------------
# what is told
# --------------------------------------------------------------------------

# In the patterns: {a} {d} a realm, {p} {q} a place, {z} a stretch of weather. In what is said also {ap} {dp}: the
# place of a realm that is land nobody holds. A name goes in once, by itself, and is never read again.
#
# Each: a kind, the engine's sentence, and what is said. Where there is a second, it is said when the place at stake
# ({p}, or the land of {d}) has nobody over it: "X, which the people of X held" is no sentence. No "its", "is" or
# "was" stands by a power's name: one may be "Kesh" and the next "the Merchant Princes".
TRUCE = " A truce followed."
NO_FIGHT = " It never came to a battle."         # before the truce, or a side would prevail out of nothing
WAR = "{a} went to war with {d}"
OVER = (" over land that {d} held and {a} claimed.", " over {dp}, which {a} claimed.")
SAID = (
    ("ships", "{a} learned to sail the rivers.", "{a} opened the way to the neighbouring lands, after a long age apart."),
    ("colonial", "{a} came into its colonial age, with shared ventures and true charts.",
     "{a} came into an age of learning, with true maps and ventures shared with the neighbouring lands."),
    ("war", "{a} went to war with {d} over what {d} holds and {a} claims.", WAR + OVER[0], WAR + OVER[1]),
    ("war", "{a} went to war with {d} again over what {d} holds and {a} claims: an earlier peace had given it nothing.",
     WAR + " again over the same claim: an earlier peace had brought no land."),
    ("war", "{a} went to war with {d}, its rival, to humble it.", WAR + ", an old rival."),
    ("war", "{a} went to war with {d} to break the embargo.", WAR + " to break an embargo."),
    ("war", "{a} went to war with {d} over a wrong not yet answered.", WAR + " over a wrong not yet answered."),
    ("war", "{a} went to war with {d}, its equal in strength.", WAR + ", for the two were near equal in strength."),
    ("war", "{a} went to war with {d}.", WAR + "."),     # the DM stated it, and nothing in the world explains it
    ("peace", "{a} and {d} made peace with nothing won. A truce stands between them.",
     "{a} and {d} made peace, and neither gained anything by it." + TRUCE),
    ("peace", "{d} held off {a}, and peace was made with nothing conceded. A truce stands between them.",
     "{d} held off {a}, and peace was made with nothing given up." + TRUCE),
    ("peace", "{a} prevailed over {d}, and peace was made. A truce stands between them.",
     "{a} prevailed over {d}, and peace was made." + TRUCE),
    ("peace", "{a} prevailed over {d}, and peace was made; what {a} claims is the DM's to rule on. A truce stands between them.",
     "{a} prevailed over {d}, and peace was made." + TRUCE),
    ("peace", "{a} humbled its rival {d}, and peace was made. A truce stands between them.",
     "{a} humbled {d}, an old rival, and peace was made." + TRUCE),
    ("peace", "{a} prevailed over {d}, and the embargo was ended. A truce stands between them.",
     "{a} prevailed over {d}, and the embargo was ended." + TRUCE),
    ("peace", "{a} prevailed over {d}, and the old wrong is answered. A truce stands between them.",
     "{a} prevailed over {d}, and the wrong was put right." + TRUCE),
    ("claim pressed", "{a} won its war and could now take what it claims from {d}; nothing changes hands unless the DM rules so.",
     "{d} kept the land that {a} claimed, though {a} had won the war.",
     "{dp} stayed free, though {a} had won the war and claimed the land."),
    ("battle", "{a} came against {d} at {p}, and had the field.", "{a} fought {d} at {p} and won the field.",
     "{a} fought the people of {p} and won the field."),
    ("battle", "{d} met {a} at {p}, and held the field.", "{a} fought {d} at {p}, and {d} held the field.",
     "{a} fought the people of {p}, who held the field."),
    ("battle", "{a} and {d} met at {p}, and neither had the field.", "{a} and {d} fought at {p}, and neither won.",
     "{a} and the people of {p} fought, and neither won."),
    ("siege", "{a} sat down before {p}, which {d} holds.", "{a} laid siege to {p}, which {d} held.", "{a} laid siege to {p}."),
    ("retreat", "The army of {a} found too little to eat in {p}, and turned back.",
     "An army sent by {a} found too little to eat in {p}, and turned back."),
    ("sickness", "{w} broke out in {p}, {v}.", "{w} broke out in {p}, {v}."),
    ("sickness", "The sickness in {p} came to {q} {v}.", "The sickness in {p} came to {q} {v}."),
    ("sickness", "Strangers brought an old sickness to {p}, where nobody had had it before.",
     "Strangers brought an old sickness to {p}, where nobody had had it before."),
    ("hunger", "{p} went hungry year upon year, for {v}.", "{p} went hungry year upon year, for {v}."),
    ("leaving", "People left {p} in great numbers for {q}, {v}.", "People left {p} in great numbers for {q}, {v}."),
    ("settled", "People from {q}, where land was short, settled {p}, which lay empty.",
     "People from {q}, where land was short, settled {p}, which lay empty."),
    ("emptied", "The last people of {p} were gone, and it lay empty: the cause was {v}.",
     "The last people of {p} were gone, and the land lay empty. The cause was {v}."),
    ("great gathering", "The squalls met on their road and stood in a great storm across {z}.", "A great storm stood over {z}."),
    ("failed harvest", "The harvest failed across {z} because {v}.", "The harvest failed across {z} because {v}."),
    ("failed harvest", "The harvest failed again across {z} because {v}.", "The harvest failed again across {z} because {v}."),
    ("failed harvest", "The harvests went on failing across {z} because {v}.",
     "The harvests went on failing across {z} because {v}."),
    ("food from abroad", "{p} can no longer feed itself, and lives on food from {q}.",
     "{p} could no longer feed itself, and came to live on food from {q}."),
    ("trade cut", "Food from {q} no longer comes to {p}: {v}.", "Food from {q} no longer came to {p}, for {v}."),
    ("choice", "{a} {w}: what decided it was {v}.", "{a} {w}. What decided it was {v}."),
    ("choice", "{a} {w}: {v}.", "{a} {w}. {v}."),
)
TAKEN = "{p} opened its gates to {a} when its food was gone; only the DM's word can make it {a}'s."
FELL = "{p} opened the gates to {a} when the food was gone"
BACK = (", and went back to {d} at the peace.", ", and was free again at the peace.")       # once the war is over
STILL = (", but {d} won the town back.", ", but was soon free again.")     # where it is still on: today the place is its holder's, as the DM says
# Words inside a sentence, where the engine's own would not do. What is not here and holds no mark is said as it is,
# when it is in PLAIN: nothing of the engine's is passed on that nobody has read.
WORDS = {
    "its own craft": "the skill of the people at home",
    "the opening of the rivers": "the old fears had faded", "first contact": "the first meeting with strangers",
    "for too few were left to work its fields": "for too few were left to work the fields",
    "too few were left to work its fields": "too few were left to work the fields",
    "it held more people than it could feed": "there were more people than the land could feed",
    "more mouths than its own fields can feed": "more mouths than the fields could feed",
    "too little food in its store": "too little food in store", "the squalls' own road": "the winds of that year",
    "what the other holds and it claims": "a claim on land", "an embargo that stands": "an embargo",
    "the food inside was gone": "the food inside the walls was gone",
    # what a realm did with its good years, and why
    "sent settlers to its emptiest land": "sent settlers to the emptiest land",
    "turned to its roads": "spent the good years on roads", "turned to its walls": "spent the good years on walls",
    "gave its plenty to learning": "gave the plenty of the land to learning",
    "chose to keep its store": "put the plenty of the land into store",
    "the state of its granaries": "the state of the granaries",
    "how many the land must feed": "how many mouths there were to feed",
    "how things stood on its borders": "how near danger lay", "how far apart its lands lie": "how far apart the lands lay",
    "what it could afford": "how much there was to spend", "its people's own leaning": "the leaning of the people",
    "it was the better on every count": "it was the better choice on every count",
    "several things told together": "several things together decided it", "there was enough for all it weighed": "there was enough for everything",
}
PLAIN = frozenset((
    "a light sickness", "a sickness", "a great sickness", "an old sickness", "which lay under siege",
    "where the people went hungry", "where too many lived too close", "which strangers had begun to visit",
    "and nobody could say from where", "by sea", "along the road", "with the traders", "with travellers", "the siege",
    "hunger", "crowding", "newly met peoples", "an army had eaten the land bare", "the harvests had failed",
    "an army fed from the land", "poor harvests", "too many called to arms", "more people than the land feeds",
    "driven out by hunger", "where the living was better", "a better living elsewhere",
    "a crowded land beside an empty one", "the war", "the sickness", "too few hands to go on", "the rains kept away",
    "storms lay on the fields", "the season turned cold", "broke new fields", "called up soldiers",
    "how much was still to be done", "nothing else could be done", "an old rivalry", "a wrong not yet answered",
    "near-equal strength", "the field was even", "neither could go on", "no food on the march",
    "no food before the walls", "a war won over the claim", "by chance", "the war between them"))
# The causes, and ends of sentences, that name somebody.
NAMING = (
    ("learned from {a}", "learned from {a}"), ("the sickness in {p}", "the sickness in {p}"),
    ("{a} won the field", "{a} won the field"), ("{a} was the greater realm", "the greater strength of {a}"),
    ("{d} opened gates to {a}", "gates in the land of {d} were opened to {a}", "the gates of {dp} were opened to {a}"),
    ("{a} was lucky in the peace", "the luck of {a} in the peace"),
    ("{a} sent nobody (given up: no army could be fed there)", "{a} sent nobody, for no army could be fed there"),
    ("{a} sent nobody (given up: the enemy there was thought too strong)",
     "{a} sent nobody, for the enemy there seemed too strong"),
    ("{a} sent nobody (given up: other ground was worth more)", "{a} sent nobody, for other ground was worth more"),
    ("war between {a} and {d}", "war between {a} and {d}"), ("{a} and {d} are at war", "{a} and {d} were at war"),
    ("an embargo between {a} and {d}", "an embargo between {a} and {d}"),
    ("an embargo stands between {a} and {d}", "an embargo stood between {a} and {d}"),
    ("no way between {a} and {d}", "no way between {a} and {d}"),
    ("{a} and {d} no longer reach each other", "{a} and {d} could no longer reach each other"),
)
# What turned a peace against the field. The engine names with it what the other side had won, and the page says all of
# them after "Because": what a peace came about in spite of is no reason for it, and the battles tell of it already.
TURNED = (" was the greater realm", " was lucky in the peace", "neither could go on")
# What a war was about. The engine gives it with its peace too, and nobody makes peace because of an old rivalry.
GROUNDS = ("what the other holds and it claims", "an old rivalry", "an embargo that stands", "a wrong not yet answered",
           "near-equal strength")
IN_SPITE = re.compile(r".* (?:won the field|opened gates to \w+)")
# Towns. What is built, and why.
BUILT = {"walls": "Walls were", "harbour": "A harbour was", "market": "A market was", "granary": "A granary was",
         "temple": "A temple was", "academy": "An academy was", "workshop": "Workshops were"}
WHY_BUILT = {"there was a coast and people enough to use it": "there was a coast, and people enough to use it",
             "there were people enough to trade": "", "there were mouths to store for": "there were many mouths to store for",
             "there were people enough to keep it": "", "there were people enough to live by a craft": "",
             "there were true charts and people enough to teach": "there were true maps, and people enough to teach"}
CHOSE = "the realm chose it"
WHY_RUINED = {"a long siege": "in the siege", "a sickness that emptied the town": "after a great sickness",
              "hunger": "in a time of hunger", "long neglect": "after long neglect"}
RUINED = {"a sickness that emptied the town": "a great sickness"}
NO_RAIN = {"the rains kept away": "a blight lay on the crops", "storms lay on the fields": "a blight lay on the crops",
           "the season turned cold": "a blight lay on the crops"}


def _pattern(words: str):
    """An engine's sentence as a pattern. {w} and {v} are words of its own, looked up one by one."""
    slot = {"p": "Zqp" + _ID, "q": "Zqp" + _ID, "z": "Zqz" + _ID, "w": r"[^:]+?", "v": r".+"}
    seen, out = set(), ""
    for i, part in enumerate(re.split(r"\{(\w)\}", words)):
        out += re.escape(part) if i % 2 == 0 else f"(?P={part})" if part in seen else \
            f"(?P<{part}>{slot.get(part, 'Zqr' + _ID)})"
        seen.update({part} if i % 2 else ())
    return re.compile(out)


_SAID = {}
for _kind, _theirs, *_ours in SAID:
    _SAID.setdefault(_kind, []).append((_pattern(_theirs), _ours))
_NAMING = [(_pattern(theirs), ours) for theirs, *ours in NAMING]
_TAKEN = _pattern(TAKEN)


class Teller:
    """The engine's events of one land, in the DM's names."""

    def __init__(self, land: dict, zones: list[dict]):
        places = land["places"]
        self.place = {_token("p", p["id"]): p for p in places}
        self.realm = {r["token"]: r for r in _realms(land)}
        self.zone = {z["token"]: (places[z["middle"]], z) for z in zones}
        self.over = {_token("p", places[i]["id"]): r for r in self.realm.values() for i in r["places"]}
        self.peace = {}                                  # the years in which each two made peace
        self.war = {}                                    # and went to war
        self.fight = {}                                  # and met: a battle, a siege or a place that fell
        self.today = set()                               # which two are still at war in the last year
        self.named = set()                               # the ids of everybody the last line was about

    def told(self, events: list[dict]) -> list[dict]:
        """Those that have a sentence here, each with its names and ids put back. Two things are added. `who` is the ids
        of everybody the line names, for whoever asks later if the players know them all. `says` is a mark of what is
        said, whatever anybody is called: with another land the same two can make peace in the same year, and the other
        side has won."""
        for e in events:
            if e["kind"] in ("war", "peace"):
                years = self.war if e["kind"] == "war" else self.peace
                years.setdefault(frozenset((e["subject"], e["other"])), []).append(e["year"])
            elif e["kind"] in ("battle", "siege", "taking") and e["subject"] in self.over:
                self.fight.setdefault(frozenset((e["other"], self.over[e["subject"]]["token"])), []).append(e["year"])
        out = []
        for e in events:
            self.named = set()
            line = self.line(e)
            if line:
                who, quiet = sorted(self.named), e["kind"] == "peace" and self.unfought(e)
                if quiet:
                    line = line[:-len(TRUCE)] + NO_FIGHT + TRUCE
                says = _hashed(e["line"], *e["causes"][:e["kind"].split(" ")[0] in BUILT], *["no fight"] * quiet).hex()[:8]
                why = [x for part in e["causes"] for x in part.split("; ")]
                if e["kind"] == "peace" and any(x.endswith(TURNED) for x in why):
                    why = [x for x in why if not IN_SPITE.fullmatch(x)]
                if e["kind"] == "peace":
                    why = [x for x in why if x[:1].lower() + x[1:] not in GROUNDS]
                causes = [c for c in (self.cause(x, e) for x in why) if c]
                out.append({**e, "line": line, "causes": causes, "subject": self.id(e["subject"]),
                            "other": self.id(e["other"]), "who": who, "says": says})
        return out

    def unfought(self, peace: dict) -> bool:
        """Did this war end before the two had met at all? Not of a war whose beginning is not known. No war
        ends in the year it began, so one of that year is the next one."""
        both = frozenset((peace["subject"], peace["other"]))
        began = max((y for y in self.war.get(both, ()) if y < peace["year"]), default=None)
        return began is not None and not any(began <= y <= peace["year"] for y in self.fight.get(both, ()))

    def id(self, word: str) -> str:
        """The DM's id for a mark: a stretch of weather goes by the place it is named after."""
        return self.zone[word][0]["id"] if word in self.zone else (self.place.get(word) or self.realm.get(word) or {"id": word})["id"]

    def own(self, place: str) -> bool:
        """Is there nobody over this place to name? A power of the same name is no news either."""
        realm = self.over[place]
        return realm["free"] or realm["name"].casefold() == self.place[place]["name"].casefold()

    def ruler(self, place: str) -> str:
        if self.own(place):
            return "the people there"
        self.named.add(self.over[place]["id"])
        return self.name(self.over[place]["token"])

    def name(self, mark: str) -> str:
        if mark in self.place:
            return self.place[mark]["name"]
        if mark in self.zone:
            place, zone = self.zone[mark]
            return place["name"] if zone["alone"] else "the lands around " + place["name"]
        realm = self.realm[mark]
        return ("the people of " if realm["free"] else "") + realm["name"]

    def put(self, words: str, got: dict) -> str:
        """The sentence with its names in it, all put in at once, so that no name is ever read as part of it. It begins
        with a capital, as far as its first letter has one."""
        names = {k: self.name(v) if _MARK.fullmatch(v) else v for k, v in got.items()}
        names.update({k + "p": self.realm[v]["name"] for k, v in got.items() if v in self.realm})
        marks = (got.get(k[0]) for k in re.findall(r"\{(\w+)\}", words))
        self.named.update(self.id(v) for v in marks if v and _MARK.fullmatch(v))
        return re.sub(r"\{(\w+)\}", lambda m: names[m.group(1)], words)

    @staticmethod
    def begun(line: str) -> str:
        return (line[0].upper() if len(line[0].upper()) == 1 else line[0]) + line[1:]

    def cause(self, words: str, e: dict) -> str:
        """A few words of the engine's in ours, or "" for those nobody has read."""
        low = words[:1].lower() + words[1:]
        if low in NO_RAIN and not self.zone[e["subject"]][1]["sky"]:
            return NO_RAIN[low]
        if low in WORDS or low in PLAIN:
            return WORDS.get(low, low)
        if words == CHOSE:
            return "the will of " + self.ruler(e["subject"])
        if words in WHY_BUILT or words in WHY_RUINED:
            return WHY_BUILT.get(words) or RUINED.get(words) or words
        for pattern, ours in _NAMING:
            m = pattern.fullmatch(words)
            if m:
                got = m.groupdict()
                return self.put(ours[-1] if "d" in got and self.realm[got["d"]]["free"] else ours[0], got)
        return ""

    def line(self, e: dict) -> str:
        """What is said of an event, or "" when it is not to be told."""
        kind, words = e["kind"], e["line"]
        if kind == "taking":
            m = _TAKEN.fullmatch(words)
            return self.taken(e, m.groupdict()) if m else ""
        if kind.split(" ")[0] in BUILT:
            return self.town(e)
        for pattern, ours in _SAID.get(kind, ()):
            m = pattern.fullmatch(words)
            if not m:
                continue
            got = m.groupdict()
            for k in ("w", "v"):
                if k in got:
                    got[k] = self.cause(got[k], e)
                    if not got[k]:
                        return ""
            if kind in ("sickness", "choice"):           # words that begin a sentence of their own
                k = "w" if kind == "sickness" else "v"
                if k in got and (kind == "sickness" or ours[0].endswith(". {v}.")):
                    got[k] = self.begun(got[k])
            if kind == "great gathering" and not self.zone[got["z"]][1]["sky"]:
                return ""                                # no sky, no storm
            own = self.own(got["p"]) if "p" in got else "d" in got and self.realm[got["d"]]["free"]
            return self.begun(self.put(ours[-1] if own else ours[0], got))
        return ""

    def taken(self, e: dict, got: dict) -> str:
        """A place that fell. Who holds what never changes here, so at the peace it went back, and before that in a war
        of today, which has none yet."""
        holder = self.over[got["p"]]
        got["d"] = holder["token"]
        both, free = frozenset((got["a"], got["d"])), self.own(got["p"])
        over = any(year >= e["year"] for year in self.peace.get(both, ()))
        return self.begun(self.put(FELL + (BACK[free] if over else STILL[free] if both in self.today else "."), got))

    def town(self, e: dict) -> str:
        """What was built or fell. The engine knows one town to a province, and the DM's region may be a kingdom: so
        things are built in it, and it builds nothing itself."""
        (what, how), cause, place = e["kind"].split(" "), e["causes"][0], e["subject"]
        got = {"p": place}
        if how == "ruined":
            if cause not in WHY_RUINED:
                return ""
            return self.put(f"The {what if what != 'workshop' else 'workshops'} of {{p}} fell into ruin {WHY_RUINED[cause]}.", got)
        if cause == CHOSE:
            why = " by the will of {h}"
            got["h"] = self.ruler(place)
        elif cause in WHY_BUILT:
            why = ", for " + (WHY_BUILT[cause] or cause)
        else:
            return ""
        if how == "raised":
            return self.put(f"{BUILT[what]} {'raised' if what == 'walls' else 'built'} in {{p}}{why}.", got)
        many = what in ("walls", "workshop")
        return self.put(f"The {'workshops' if what == 'workshop' else what} of {{p}} {'were' if many else 'was'} "
                        f"{'raised' if what == 'walls' else 'built'} again out of the ruin{why}.", got)


# --------------------------------------------------------------------------
# the work
# --------------------------------------------------------------------------


def begin(land: dict, seed: int, last: int = 900, book: dict | None = None) -> tuple:
    """(a run ready to work, its rulings, who tells it) for a checked land, whose `last` year is the campaign's own.
    `book`, where given, is filled with the account of every battle (campaign.py)."""
    from worldengine import history
    from worldengine.rulings import Rulings
    parts = [name for name, _switch in history.PARTS if name not in LEFT_OUT]
    world = world_of(land, seed, last)
    run = history.begin(world if book is None else {**world, "battle_book": book}, parts, seed)
    rulings = Rulings(run.seed, run.tied["rules"], run.tied["numbers"], run.tied["map"])
    # The great ships, and the craft that stands in for them, are the engine's own setting. With no route to what they
    # are built from nobody has the first, and with this nobody finds the second.
    rulings.add("number", 1, "there are no great ships in the DM's land", "always", name="lesser_odds", value=0)
    return run, rulings, Teller(land, _zones(land, _days(land, -1)[1], -1))


def _today(run, rulings, land: dict, last: int) -> dict:
    """Work to the last year with the DM's wars of today on in it: {(the lower mark, the higher): its first year}. Each
    is stated to the engine some years before the last, and its peace is held back. A war need not come to blows by
    itself. So one that has none is begun in another year, and only those last years are worked again; one that has
    none in any of them, though the two touch, is given its battle."""
    from worldengine import campaign, chance
    wars, realms, out = {(a, b): _ for a, b, how, _ in _stood(land, run.seed, last) if how == "war"}, _realms(land), {}
    if not wars:
        run.to(last, rulings)
        return {}
    marks = [r["token"] for r in realms]
    wars = sorted(tuple(sorted(pair, key=marks.index)) for pair in wars)
    least, most = WAR_AGE
    over = {_token("p", p["id"]): realms[r]["token"] for r, realm in enumerate(realms) for p in (land["places"][i] for i in realm["places"])}
    at = {p["id"]: _token("p", p["id"]) for p in land["places"]}
    touch = [(at[a], at[b]) for a, b, _how in land["touch"]]
    edges = {pair: next(((p, q) for p, q in touch if {over[p], over[q]} == set(pair)), None) for pair in wars}
    first = {pair: chance.pick(run.seed, "war of today", *pair, of=most - least + 1) for pair in wars}
    made, todo, given = {}, list(wars), set()
    while todo:
        for pair in todo:
            (a, b), tried = pair, len(made.get(pair, ())) // 3
            if tried > TRIES:                            # in vain so often: now it is given its battle
                given.add(pair)
                p = edges[pair][chance.pick(run.seed, "where", a, b, of=2)]
                foe, own = (b, a) if over[p] == a else (a, b)
                rulings.add("pin", out[pair] + 1, "they are at war today", "always", event="battle", subject=p, other=foe,
                            line=campaign.FOUGHT[2].format(a=foe, d=own, p=p))
                continue
            for n in made.setdefault(pair, [])[-3:]:
                rulings.add("lift", 1, "it came to no blows", "always", ruling=n)
            out[pair] = last - least - (first[pair] + tried) % (most - least + 1)
            line = f"{a} went to war with {b}."
            # No other war of these two runs into it: the last one before it is long over by then.
            made[pair] += [rulings.add(kind, year, "they are at war today", "always", event=event, subject=a, other=b, **more)["n"]
                           for kind, year, event, more in (("drop", max(1, last - 3 * most), "war", {"until": max(1, out[pair] - 1)}),
                                                           ("pin", out[pair], "war", {"line": line}), ("drop", out[pair], "peace", {"until": last}))]
        run.to(last, rulings)
        met = {(frozenset((e["other"], over[e["subject"]])), e["year"]) for e in run.told()
               if e["year"] > last - most - 1 and e["kind"] in FIGHTS}
        # All of them are looked at each time: where one begins moves the armies of the others.
        todo = [pair for pair in wars if edges[pair] and pair not in given
                and not any((frozenset(pair), y) in met for y in range(out[pair] + 1, last + 1))]
    return out


FIGHTS = ("battle", "siege", "taking")


def _war_line(state, marks: list, pair) -> str:
    """The engine's own sentence for the war that is on between two, with who began it and why: a thing that is stated
    to the engine is told in the words it was stated in."""
    from worldengine import relations
    i, j = sorted(marks.index(m) for m in pair)
    count = len(marks)
    _ends, _year, who, code = state.lists["war_now"][4 * (i * count + j):4 * (i * count + j) + 4]
    a, d = (i, j) if who == 1 else (j, i)
    again = code == 1 and state.lists["tie_won"][a * count + d]
    words = relations.AGAIN if again else relations.TERMS[code - 1][1] if code else "{a} went to war with {d}."
    return words.format(a=marks[a], d=marks[d])


def _ruled(run, rulings, teller, land: dict, rows: list, last: int) -> tuple[list, dict]:
    """Work the years with what the DM struck and stated: ([{"id", "fits", "why"}] in the order it was sent, and the
    sentence of each war that was stated, by its year and the two).

    The regions may have changed since, so each is tried again. What is struck has to be there to be struck. They go by
    their years, for no year changes one before it, so the history is worked once, and a few years of it again for
    each. One that no longer fits does nothing, and that is said: none is lost without a word."""
    from worldengine import events, relations
    realms = _realms(land)
    marks = [r["token"] for r in realms]
    own = {r["id"]: r["token"] for r in sorted(realms, key=lambda r: not r["free"])}     # a power before a place of its id
    today = {frozenset((a, b)) for a, b, how, _since in _stood(land, run.seed, last) if how == "war"}
    over = {_token("p", land["places"][i]["id"]): r["token"] for r in realms for i in r["places"]}
    longest, found, said, struck = relations.numbers()["war_longest"], {}, {}, set()
    now_at_war = last - 3 * WAR_AGE[1]                  # from here on _today drops the wars of those who are at war today
    its = "It belongs to a war that is on today. Say under \"How your factions stand\" that the two are not at war."
    year_of = lambda row: row["at"] if row["do"] == "strike" else last - row["ago"]

    def strike(row: dict, year: int) -> str:
        run.to(year, rulings)
        kind = row["kind"]
        stays = NO_RUIN if kind.endswith(" ruined") else STRIKES.get(kind)
        if stays is None:
            return "This is not a thing that can be struck."
        e = next((e for e in run.events.get(year, ()) if e["kind"] == kind and teller.id(e["subject"]) == row["subject"]
                  and teller.id(e["other"]) == row["other"]), None)
        if e is None:
            # What a war of today brings comes into the years after all this, so it cannot be found here.
            here = {own.get(row["subject"]), over.get(_token("p", row["subject"]))}
            if year > last - WAR_AGE[1] and any(here & pair and (kind.endswith(" ruined") or kind in (*FIGHTS, "retreat")) for pair in today):
                return its
            return "It is not in the history of your regions as they are now."
        pair = frozenset((e["subject"], e["other"]) if kind == "war" else (over.get(e["subject"]), e["other"]))
        if pair in today and kind in ("war", *FIGHTS, "retreat") and year >= now_at_war:
            return its
        if kind == "war":
            if (year, *sorted(pair, key=marks.index)) in said:
                return "You said yourself that this war happened. Take that back instead."
            struck.add((year, pair))
        rulings.add("drop", year, "it never happened", "always", event=kind, subject=e["subject"], other=e["other"],
                    until=min(last, year + stays))
        return ""

    def state(row: dict, year: int) -> str:
        a, b = own.get(row["subject"]), own.get(row["other"])
        if not a or not b or a == b:
            return "One of the two holds no region now."
        a, b = sorted((a, b), key=marks.index)
        if (year, a, b) in said:
            return "You have said that already."
        if (year, frozenset((a, b))) in struck:
            return "You said that this war never happened. Take that back first."
        if frozenset((a, b)) in today and year >= now_at_war:
            return "The two are at war today, and this is too close to the beginning of that war."
        if year > last - longest:
            return f"A war can last {longest} years, and would still be on today. Choose an earlier year."
        line = f"{a} went to war with {b}."
        n = rulings.add("pin", year, "it happened", "always", event="war", subject=a, other=b, line=line)["n"]
        run.to(year, rulings)
        if any(e["kind"] == "war" and (e["subject"], e["other"]) == (a, b) and e["causes"] != [events.NO_CAUSE]
               for e in run.events.get(year, ())):
            said[year, a, b] = _war_line(run.state, marks, (a, b))
            return ""
        rulings.add("lift", 1, "they were at war already", "always", ruling=n)
        return "The two were at war already in that year."
    for row in sorted(rows, key=year_of):                # of one year in the order they were made
        year = year_of(row)
        found[row["id"]] = (strike if row["do"] == "strike" else state)(row, year) if 1 <= year <= last else \
            "Its year is not in this history."
    return [{"id": row["id"], "fits": not found[row["id"]], "why": found[row["id"]]} for row in rows], said


def _as_said(events: list[dict], wars: dict, state, land: dict, stated: dict | None = None) -> list[dict]:
    """The wars of today and those the DM stated in the engine's own sentence. And what was fought in those of today is
    told, however small."""
    realms, out = _realms(land), []
    marks = [r["token"] for r in realms]
    over = {frozenset(pair): year for pair, year in wars.items()}
    holder = {_token("p", land["places"][i]["id"]): r["token"] for r in realms for i in r["places"]}
    for e in events:
        pair = frozenset((e["subject"], e["other"]))
        if e["kind"] == "war" and over.get(pair) == e["year"]:
            e = {**e, "line": _war_line(state, marks, pair), "today": True}
        elif e["kind"] == "war" and (e["year"], e["subject"], e["other"]) in (stated or {}):
            e = {**e, "line": stated[e["year"], e["subject"], e["other"]], "stated": True}
        elif e["kind"] in FIGHTS and e["year"] > over.get(frozenset((e["other"], holder.get(e["subject"]))), e["year"]):
            e = {**e, "rank": min(e["rank"], 2)}
        out.append(e)
    return out


def _stands(run, land: dict, teller: Teller, wars: dict, last: int) -> list[dict]:
    """How things stand in the last year, in six lines at most: [{"kind", "line", "who", "at"}]. `at` is the year since
    when, or None. What is so for nobody has no line."""
    from worldengine import towns
    lists, realms = run.state.lists, [r["token"] for r in _realms(land)]
    places, count, rows = [_token("p", p["id"]) for p in land["places"]], len(realms), []
    told = run.told()

    def say(kind: str, words: str, got: dict, at=None) -> None:
        teller.named = set()
        rows.append({"kind": kind, "line": teller.begun(teller.put(words, got)), "who": sorted(teller.named), "at": at})

    def all_of(kind: str, before: str, marks: list, after: str = ".") -> None:
        """One line for all the places it is so in: three by name, and how many more."""
        if marks:
            got = {"abc"[i]: m for i, m in enumerate(marks[:3])}
            names, more = ["{" + k + "}" for k in got], len(marks) - 3
            if more > 0:
                names.append(f"{more} more")
            say(kind, before + " and ".join([", ".join(names[:-1])] * (len(names) > 1) + names[-1:]) + after, got)
    on = sorted(wars.items(), key=lambda w: (w[1], w[0]))
    for (a, b), year in on[:3 if len(on) < 4 else 2]:
        say("war", "{a} and {b} are at war.", {"a": a, "b": b}, year)
    if len(on) > 3:
        rows.append({"kind": "war", "line": f"{len(on) - 2} more wars are on.", "who": [], "at": None})
    holds = {place: r for r, realm in enumerate(_realms(land)) for place in realm["places"]}
    # A siege of this year is over when the peace was made in it.
    shut = [(places[p], realms[a]) for p, a in enumerate(lists["siege_by"])
            if a >= 0 and lists["war_now"][4 * (min(a, holds[p]) * count + max(a, holds[p]))]]
    if len(shut) == 1:
        say("siege", "{p} lies under siege by {a}.", {"p": shut[0][0], "a": shut[0][1]})
    else:
        all_of("siege", "Under siege: ", [p for p, _a in shut])
    for e in reversed(told):
        i, j = sorted(realms.index(x) for x in (e["subject"], e["other"])) if e["kind"] == "peace" else (0, 0)
        if i != j and lists["tie_truce"][i * count + j] >= last and not lists["war_now"][4 * (i * count + j)]:
            say("truce", "A truce holds between {a} and {b}.", {"a": realms[i], "b": realms[j]}, e["year"])
            break
    all_of("hunger", "Hunger in ", sorted({e["subject"] for e in told if e["kind"] == "hunger" and e["year"] >= last - 1}, key=places.index))
    all_of("sickness", "Sickness in ", [places[p] for p, left in enumerate(lists["sick"]) if left > 0])
    all_of("ruin", "Walls in ruin: ", [places[p] for p in range(len(places)) if lists["built"][p * len(towns.KINDS) + towns.WALLS] == towns.RUIN])
    leans = [(p, q) for p, q in enumerate(lists["lean_on"]) if q >= 0]
    if len(leans) == 1:
        say("food", "{p} lives on food from {q}.", {"p": places[leans[0][0]], "q": places[leans[0][1]]})
    else:
        all_of("food", "Living on food from abroad: ", [places[p] for p, _q in leans])
    return rows[:6]


def _battles(told: list[dict], book: dict, teller: Teller) -> None:
    """Each battle told in a few sentences, in the DM's names: how it began, what came last before the end, and the end.
    It is the battle the line is about, and not another like it: the engine writes its account while it is fought."""
    marks = re.compile("Zq[prz]" + _ID)
    for e in told:
        if e["kind"] == "battle" and (e["year"], *e["mark"]) in book:
            whole = book[(e["year"], *e["mark"])]["told"]
            some = whole if len(whole) <= TELL else [whole[0], *whole[1 - TELL:]]
            e["told"] = [teller.begun(marks.sub(lambda m: teller.name(m.group()), line)) for line in some]


def _towns(run, land: dict, teller: Teller, last: int) -> dict:
    """The chief town of each region in the last year: {its id: {"quarters": [{"name", "bearing", "condition",
    "since", "why"}], "walls": {"condition", "since", "why"} or None}}. All of it is invented by rule."""
    from worldengine import towns
    world, n, out = world_of(land, run.seed, last), towns.numbers(), {}
    for p in land["places"]:
        mark = _token("p", p["id"])
        facts = towns.of_run(world, run, mark, n)
        row = lambda condition, since, cause: {"condition": condition, "since": None if condition == "whole" else since,
                                               "why": WHY_RUINED.get(cause, "") if condition == "in ruin" else ""}
        ring = towns.circuit(run.seed, facts, last, n)
        out[p["id"]] = {"quarters": [{"name": q["name"], "kind": q["kind"], "bearing": q["bearing"], **row(q["condition"], q["since"], q["cause"])}
                                     for q in towns.plan(run.seed, facts, last, n)],
                        "walls": ring and row(*ring[2:])}
    return out


def work(seed: int, years: int, land: dict, ruled: list | None = None) -> dict:
    """The history of a checked land, with what the DM struck and stated in it: {"told": the engine's events with our
    words in them, "stands": how things are in the last year, "ruled": which of the DM's words fit, "towns", "faults",
    "check", "realms", "rules"}."""
    from worldengine import history, relations
    book = {}
    run, rulings, teller = begin(land, seed, years, book)
    # The last year is the campaign's own. Another war still on in it would tell the DM that two of theirs are at war
    # today, and leave a place they hold with its enemy.
    late = max(1, years - relations.numbers()["war_longest"] + 1)
    rulings.add("number", late, "who is at war by the last year is the DM's to say", "always", name="war_odds", value=0)
    fits, stated = _ruled(run, rulings, teller, land, ruled or [], years)
    wars = _today(run, rulings, land, years)
    teller.today = {frozenset(pair) for pair in wars}
    told = teller.told([{**e, "mark": (e["subject"], e["other"])} for e in _as_said(run.told(), wars, run.state, land, stated)])
    _battles(told, book, teller)
    return {"told": told, "stands": _stands(run, land, teller, wars, years), "ruled": fits, "towns": _towns(run, land, teller, years),
            "faults": len(run.faults), "check": run.chain[run.state.year][:16], "realms": [r["name"] for r in teller.realm.values()],
            "rules": history.RULES + " " + RULES}
