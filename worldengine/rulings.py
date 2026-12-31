"""The DM's rulings, which are the saved game. One file, added to and never rewritten: a first line
that ties the history to the map, the rules, the numbers and the seed that made it, then one line for each ruling in
the order the DM made them. With the start map, the rules and the seed, this list is enough to work any year
out again (turn.py Run).

The kinds of ruling:
  keep    an offered event stands: a pin on its kind, subject and year
  pin     the same, for a thing the DM states unasked
  drop    this kind of thing does not happen to this subject, from the ruling's year to `until` (that year alone
          when none is given: PROVISIONAL, the plans hold three answers and the DM has not chosen)
  number  one of the rules' numbers has a new value from this year on
  lift    an earlier ruling is taken back, as if never made; the line stays in the file

Every ruling carries the DM's reason and the date it was made, which the caller gives: this file holds no
clock."""
from __future__ import annotations

import json
from pathlib import Path

from .turn import Rules, whole

FORMAT = 1
KINDS = ("keep", "pin", "drop", "number", "lift")
HEAD = ("format", "seed", "rules", "numbers", "map")


def _words(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _kept(line: dict) -> str:
    """A line as the file holds it; refused when it holds half a letter, which no file can keep."""
    text = json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n"
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("a ruling holds half a letter, which cannot be written to the file; type it again") from None
    return text


class Rulings:
    def __init__(self, seed: int, rules: str, numbers: str, map: str, lines=()):
        """`rules` is the rules' version, `numbers` and `map` the fingerprints of the number files and the start
        map: a history worked under others is another history."""
        if not whole(seed) or not all(_words(v) for v in (rules, numbers, map)):
            raise ValueError("the first line needs a whole seed and words for the rules, the numbers and the map")
        self.head = {"format": FORMAT, "seed": seed, "rules": rules, "numbers": numbers, "map": map}
        _kept(self.head)
        self.lines, self.filed = [], False               # filed: read from a file, so it must be compared (tied)
        for place, line in enumerate(lines, 1):          # a lift points at a line by its number
            if not whole(line.get("n")) or line["n"] != place:
                raise ValueError(f"ruling {place} is numbered {line.get('n')!r}: a line was taken out, moved or put in "
                                 "by hand, and a lift could then take back the wrong ruling")
            self.add(**{k: line[k] for k in sorted(line) if k != "n"})

    def add(self, kind: str, year: int, reason: str, made: str, **more) -> dict:
        """Add a ruling, checked. A ruling that is refused changes nothing. Returns the line as kept."""
        if kind not in KINDS:
            raise ValueError(f"a ruling is one of {', '.join(KINDS)}, not {kind!r}")
        if not whole(year) or year < 0:
            raise ValueError("a ruling names its year: a whole number, 0 or more")
        if not _words(reason) or not _words(made):
            raise ValueError("a ruling carries the DM's reason and the date it was made")
        if kind in ("keep", "pin") and year < 1:
            raise ValueError(f"a {kind} is for year 1 or later: year 0 is the start, and nothing is worked in it")
        line = {"n": len(self.lines) + 1, "kind": kind, "year": year, "reason": reason, "made": made}
        allowed = {"keep": ("event", "subject", "other", "line"), "pin": ("event", "subject", "other", "line"),
                   "drop": ("event", "subject", "other", "until"), "number": ("name", "value"),
                   "lift": ("ruling",)}[kind]
        for key in sorted(more):
            if key not in allowed:
                raise ValueError(f"a {kind} does not take {key}")
        if kind in ("keep", "pin", "drop"):
            if not _words(more.get("event")) or not _words(more.get("subject")):
                raise ValueError(f"a {kind} names the kind of event and its subject")
            if not isinstance(more.get("other", ""), str):
                raise ValueError("the other party is a word, or left out")
            line.update(event=more["event"], subject=more["subject"], other=more.get("other", ""))
        if kind in ("keep", "pin"):
            text = more.get("line")
            if not _words(text) or any(ch.isdigit() for ch in text):
                raise ValueError(f"a {kind} carries the event's sentence, with no number in it")
            line["line"] = text
        elif kind == "drop":
            until = more.get("until", year)
            if not whole(until) or until < year:
                raise ValueError("a drop holds until a year no earlier than its own")
            line["until"] = until
        elif kind == "number":
            if not _words(more.get("name")) or not whole(more.get("value")):
                raise ValueError("a number ruling names the number and gives its new whole value")
            line.update(name=more["name"], value=more["value"])
        else:
            target = more.get("ruling")
            if not whole(target) or not 1 <= target <= len(self.lines):
                raise ValueError("a lift names an earlier ruling by its number")
            if self.lines[target - 1]["kind"] == "lift" or target in self._lifted():
                raise ValueError(f"ruling {target} is a lift or is already lifted")
            line["ruling"] = target
            line["year"] = self.lines[target - 1]["year"]            # a lift acts in the year of what it lifts
        _kept(line)
        self.lines.append(line)
        return line

    def tied(self, **now) -> None:
        """Refuse to go on when this history was made under another seed, rules, numbers or map than those given.
        Rulings that came from a file are refused too when any of these is not given to compare."""
        missing = [key for key in ("seed", "rules", "numbers", "map") if key not in now] if self.filed else []
        if missing:
            raise ValueError(f"these rulings came from a file, and the {' and '.join(missing)} they are to be worked "
                             "under were not given, so nothing shows they belong here")
        for key in sorted(now):
            if self.head[key] != now[key]:
                raise ValueError(f"these rulings do not belong here: their {key} is {self.head[key]}, not {now[key]}; "
                                 f"worked here they would make another history. Go back to that {key}, or move their file "
                                 "aside to begin afresh")

    def _lifted(self) -> set:
        return {l["ruling"] for l in self.lines if l["kind"] == "lift"}

    def live(self) -> list[dict]:
        """The rulings in force: every line that is not a lift and has not been lifted."""
        gone = self._lifted()
        return [l for l in self.lines if l["kind"] != "lift" and l["n"] not in gone]

    def rules(self) -> Rules:
        pins, holds, numbers = {}, [], []
        for l in self.live():
            if l["kind"] in ("keep", "pin"):
                pins.setdefault(l["year"], []).append({"kind": l["event"], "subject": l["subject"],
                                                       "other": l["other"], "line": l["line"]})
            elif l["kind"] == "drop":
                holds.append({"kind": l["event"], "subject": l["subject"], "other": l["other"],
                              "since": l["year"], "until": l["until"]})
            else:
                numbers.append((l["year"], l["name"], l["value"]))
        return Rules(pins, holds, numbers)

    def text(self) -> str:
        return "".join(_kept(x) for x in (self.head, *self.lines))

    def store(self, path) -> None:
        """Write the file. If it is there already, what it holds must be the start of what is written: a ruling is
        added, never changed or removed. Otherwise nothing is written. The whole text goes to a new file beside it,
        which then takes its place: a write that is cut off leaves the old file as it was."""
        from . import atomic_write
        path, text = Path(path), self.text()
        if path.exists() and not text.startswith(path.read_text(encoding="utf-8")):
            raise ValueError(f"{path.name}: the file holds rulings this list does not; it is added to, never rewritten")
        atomic_write(path, text)

    @classmethod
    def read(cls, path) -> "Rulings":
        path = Path(path)
        try:
            # split, not splitlines: a reason pasted in may hold other marks that splitlines takes for a line's end
            rows = [json.loads(row) for row in path.read_text(encoding="utf-8").split("\n") if row.strip()]
        except (OSError, ValueError, RecursionError):
            raise ValueError(f"{path.name}: the rulings cannot be read; each line must be one {{ ... }}") from None
        if not rows or not isinstance(rows[0], dict) or any(k not in rows[0] for k in HEAD):
            raise ValueError(f"{path.name}: the first line must name the format, seed, rules, numbers and map")
        if rows[0]["format"] != FORMAT:
            raise ValueError(f"{path.name}: these rulings are in format {rows[0]['format']!r}; this engine reads "
                             f"format {FORMAT}")
        if any(not isinstance(row, dict) for row in rows[1:]):
            raise ValueError(f"{path.name}: each ruling must be one {{ ... }}")
        try:
            got = cls(rows[0]["seed"], rows[0]["rules"], rows[0]["numbers"], rows[0]["map"], rows[1:])
            got.filed = True
            return got
        except (KeyError, TypeError) as e:
            raise ValueError(f"{path.name}: a ruling is missing a part ({e})") from None
        except ValueError as e:
            raise ValueError(f"{path.name}: {e}") from None
