"""The end of a campaign: what is its own, putting it away, and deleting it.

One question is asked here for all of it: which records belong to a campaign?
owner() answers for one record, and app/core/campaign-file.js asks the same in
the browser (OWN there; tests/test_campaign_end.py holds the two together).

  * a record that names its campaign in `campaignId` belongs to that one;
  * the party's chest, the DM's rules and their counts have the campaign's id;
  * a map from before each campaign had its own is the campaign's that shows it.

A hero belongs to a player. Homebrew, the books on the shelf, the seats and the
things of the whole table belong to no campaign. None of them is ever deleted
with one; a hero that was in it is only no longer in it.

The caller holds the write lock throughout, as for tools/together.py.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from table import Damaged, patiently, plain_json, read_record

# By the campaign it names, and by its own id. The two lists of campaign-file.js.
BY_FIELD = ("drawer", "encounters", "maps", "npcs", "pages", "preps", "scenes", "shops", "trades")
BY_ID = ("campaigns", "chests", "rule-counts", "rules-dm")
OWNED = (*BY_FIELD, *BY_ID)

# What the server alone writes into campaign.life. A page's save of the campaign keeps what is there.
OURS = ("putAwayAt", "fileAt", "fileMark")


def text_of(value) -> str:
    return value if isinstance(value, str) else ""


def life_of(camp) -> dict:
    life = camp.get("life") if isinstance(camp, dict) else None
    return life if isinstance(life, dict) else {}


# ---- which campaigns there are, and which are put away ---------------------

_known: dict = {}                 # path -> (what the file looked like, (name, the map it shows, put away?))


def _brief(path: Path) -> tuple | None:
    """From memory while the file is as it was: every save asks for all of them."""
    try:
        st = path.stat()
    except OSError:
        _known.pop(path, None)
        return None
    sig = (st.st_mtime_ns, st.st_size, st.st_ino)
    had = _known.get(path)
    if had is None or had[0] != sig:
        try:
            camp = read_record(path)
        except (Damaged, OSError):
            return None                        # not remembered: it may be readable in a moment
        had = _known[path] = (sig, (text_of(camp.get("name")).strip() or "This campaign",
                                    text_of(camp.get("mapId")), bool(life_of(camp).get("putAwayAt"))))
    return had[1]


def campaigns(data: Path) -> dict:
    """{id: (name, the map it shows, is it put away)} of those that can be read."""
    out = {}
    for path in (data / "campaigns").glob("*.json"):
        if (one := _brief(path)):
            out[path.stem] = one
    return out


def owner(kind: str, rid: str, record, camps: dict) -> str | None:
    """The id of the campaign this record belongs to, or None."""
    if kind in BY_ID:
        return rid
    if kind not in BY_FIELD or not isinstance(record, dict):
        return None
    named = record.get("campaignId")
    if named or kind != "maps":
        return named if isinstance(named, str) and named else None
    if rid.startswith("map-") and rid[4:] in camps:
        return rid[4:]
    shows = [cid for cid, (_, shown, _) in camps.items() if shown == rid]
    return shows[0] if len(shows) == 1 else None


def shut(data: Path, kind: str, rid: str, *records) -> str | None:
    """Why this may not be written, or None: it is in a campaign that is put
    away, as it is or as it would be."""
    if kind not in OWNED:
        return None
    camps = campaigns(data)
    if not any(away for _, _, away in camps.values()):
        return None
    for record in records or (None,):
        cid = owner(kind, rid, record, camps)
        if cid in camps and camps[cid][2]:
            return words(camps[cid][0])
    return None


def words(name: str) -> str:
    return f"{name} is put away. Take it out again to change it."


def outside(data: Path, events: list) -> list:
    """A player's lines, those of a campaign that is put away in none. No phone is told
    that one is, so it goes on naming it, and what its player does is still kept."""
    camps = campaigns(data) if any(ev.get("campaignId") for ev in events) else {}
    gone = {cid for cid, (_, _, away) in camps.items() if away}
    return [{**ev, "campaignId": None} if ev.get("campaignId") in gone else ev for ev in events] if gone else events


def shut_lines(data: Path, events: list) -> str | None:
    """Why these lines of the Story may not be written, or None."""
    named = {ev["campaignId"] for ev in events if isinstance(ev.get("campaignId"), str)}
    camps = campaigns(data) if named else {}
    return next((words(camps[cid][0]) for cid in sorted(named) if cid in camps and camps[cid][2]), None)


def keep_ours(stored, incoming: dict) -> None:
    """What only the server says about a campaign stays as the server has it."""
    had, life = life_of(stored), life_of(incoming)
    if not had and not life:
        return
    kept = {**{k: v for k, v in life.items() if k not in OURS}, **{k: had[k] for k in OURS if k in had}}
    if kept or "life" in incoming:
        incoming["life"] = kept


# ---- all that belongs to one -----------------------------------------------

def _content(camp: dict) -> bytes:
    """The campaign's record without what changes when nothing of it did."""
    life = {k: v for k, v in life_of(camp).items() if k not in OURS}
    return json.dumps({**{k: v for k, v in camp.items() if k not in ("updatedAt", "active", "life")}, "life": life},
                      sort_keys=True, ensure_ascii=False).encode("utf-8", "surrogatepass")


def line_of(raw: bytes, cid: str) -> bool:
    """Is this line of the log the campaign's?"""
    if cid.encode() not in raw:
        return False                           # most are not, and are not taken apart
    try:
        ev = plain_json(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        return False                           # a torn line is nobody's
    return isinstance(ev, dict) and ev.get("campaignId") == cid


def holds(data: Path, cid: str, logs: list) -> dict:
    """What there is of a campaign: {"records": [(kind, id)], "counts", "events",
    "heroes": [ids], "mark"}. The mark is another one as soon as anything of it
    changed. Raises Damaged when one of the files that may be its own cannot
    be read: then nobody can say what belongs to it."""
    camps, digest = campaigns(data), hashlib.sha256()
    records, counts = [], {}
    for kind in sorted(OWNED):
        paths = [data / kind / f"{cid}.json"] if kind in BY_ID else sorted((data / kind).glob("*.json"))
        for path in paths:
            try:
                raw = patiently(path.read_bytes)
            except FileNotFoundError:
                continue
            try:
                record = plain_json(raw.decode("utf-8"))
            except (ValueError, RecursionError) as err:
                raise Damaged(f"{kind}/{path.name}") from err
            if not isinstance(record, dict):
                raise Damaged(f"{kind}/{path.name}")
            if owner(kind, path.stem, record, camps) != cid:
                continue
            records.append((kind, path.stem))
            counts[kind] = counts.get(kind, 0) + 1
            digest.update(f"{kind}/{path.stem}\0".encode())
            digest.update(hashlib.sha256(_content(record) if kind == "campaigns" else raw).digest())
    events = 0
    for path in logs:
        with path.open("rb") as fh:
            for line in fh:
                if line_of(line, cid):
                    events += 1
                    digest.update(hashlib.sha256(line.strip()).digest())
    return {"records": records, "counts": counts, "events": events, "heroes": sorted(heroes_in(data, cid)),
            "mark": digest.hexdigest()[:32]}


def heroes_in(data: Path, cid: str) -> dict:
    """{id: hero} of those that say they are in this campaign. One that cannot be read stays as it is."""
    out = {}
    for path in (data / "characters").glob("*.json"):
        try:
            hero = read_record(path)
        except (Damaged, OSError):
            continue
        making = hero.get("making")
        if hero.get("campaignId") == cid or isinstance(making, dict) and making.get("campaignId") == cid:
            out[path.stem] = hero
    return out


def freed(hero: dict, cid: str) -> dict:
    """The hero, in no campaign any more. Nothing else about them changes."""
    out = {k: v for k, v in hero.items() if not (k == "campaignId" and v == cid)}
    making = out.get("making")
    if isinstance(making, dict) and making.get("campaignId") == cid:
        out["making"] = {**making, "campaignId": None}
    return out


def without(path: Path, cid: str, to: Path) -> int:
    """Write the log file again without the campaign's lines. How many there were."""
    gone = 0
    with path.open("rb") as fh, to.open("wb") as out:
        for line in fh:
            if line_of(line, cid):
                gone += 1
            else:
                out.write(line)
    return gone
