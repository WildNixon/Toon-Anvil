"""One shape for everything the yearly turn offers the DM: what happened, to whom, with whom, in which
year, why, and a sentence with no number in it. An event is named by its kind, its subject, the other party and its
year, never by a serial number, so the same event keeps its name when an earlier ruling shifts the years around it.
The DM's keep makes a pin (this happens); a drop makes a hold (this kind of thing does not happen to this
subject over these years). Whole numbers and words only."""
from __future__ import annotations

BY_CHANCE = "by chance"
NO_CAUSE = "no cause found"                              # a pinned event the world gave no reason for (see turn.py)


def make(kind: str, subject: str, year: int, line: str, other: str = "", ends: int | None = None, causes=(),
         rank: int = 3, fit: bool = True) -> dict:
    """An event, checked. `causes` are words for what brought it about, the weightiest first; none given means it
    fell by chance, and says so. `rank` 1 is the most worth reading, 3 the least. `fit` False keeps it from every
    reader below the DM."""
    for what, value in (("kind", kind), ("subject", subject)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"an event needs a {what} in words")
    if not isinstance(other, str):
        raise ValueError("the other party is a word, or left empty")
    for what, value in (("year", year), ("ends", year if ends is None else ends), ("rank", rank)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"an event's {what} is a whole number, 0 or more")
    if (ends is not None and ends < year) or rank not in (1, 2, 3):
        raise ValueError("an event ends no sooner than it starts, and its rank is 1, 2 or 3")
    if not isinstance(line, str) or not line.strip() or any(ch.isdigit() for ch in line):
        raise ValueError("an event is told in a sentence with no number in it")
    causes = tuple(causes) or (BY_CHANCE,)
    if any(not isinstance(c, str) or not c.strip() for c in causes):
        raise ValueError("each cause is a few words")
    return {"kind": kind, "subject": subject, "other": other, "year": year, "ends": year if ends is None else ends,
            "causes": list(causes), "rank": rank, "line": line, "fit": fit is True}


def name(event: dict) -> tuple:
    """What names an event: kind, subject, other party, year."""
    return (event["kind"], event["subject"], event["other"], event["year"])


def held(holds, event: dict) -> bool:
    """Is this event forbidden by one of the DM's drops? A hold names a kind and a subject (and an other party,
    or "" for any) and the years it covers, both ends counted."""
    return any(h["kind"] == event["kind"] and h["subject"] == event["subject"]
               and h.get("other", "") in ("", event["other"]) and h["since"] <= event["year"] <= h["until"]
               for h in holds)


def meets(pin: dict, event: dict) -> bool:
    """Does this event answer a pin? The pin names the kind and the subject, and the other party if it gave one."""
    return (pin["kind"] == event["kind"] and pin["subject"] == event["subject"]
            and pin.get("other", "") in ("", event["other"]))


def chronicle(events, below: int = 3) -> dict:
    """The events by century (0 for years 0 to 99), each century's in the order of year, rank and name, as plain
    lines "Year N: sentence". Only events of rank `below` or better, and never one marked unfit."""
    out = {}
    for e in sorted(events, key=lambda e: (e["year"], e["rank"], e["kind"], e["subject"], e["other"])):
        if e["fit"] and e["rank"] <= below:
            out.setdefault(e["year"] // 100, []).append(f"Year {e['year']}: {e['line']}")
    return out
