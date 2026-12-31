"""The yearly turn (with the save's replay and the yearly checker): the year's steps and their
order, written in code. Each step says which lists it reads as they stood last year, which it reads as written this
year, and which it writes; a list has one writer, and a step that would read this year's value before it is written
is refused when the steps are loaded, by name. A year is a pure working of last year's state, the seed and the
DM's rulings: no clock, no model, no decimal, so a year worked twice is the same twice, and the chain of
fingerprints proves it.

A run keeps a saved year at intervals. After a ruling it is worked again only from the last saved year before the
ruling's own year, and only as far as asked."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import ROOT, chance, events, hexes, living
from .living import _whole as whole, laid
from .state import State, link

SWITCH = "world_turn"


def on(root: Path = ROOT, switch: str = SWITCH) -> bool:
    """True only when config/pipeline.json can be read and holds a true true; anything else is off."""
    return living.on(root, switch)


def limited(out: dict, limits: dict, name: str) -> dict:
    """The numbers, each a whole one inside its limits: a refusal is one plain line naming its source and the key."""
    for key in sorted(out, key=str):
        if key not in limits:
            raise ValueError(f"{name}: {key} is not a number this file has")
    for key in sorted(limits):
        low, high = limits[key]
        if not whole(out[key]) or not low <= out[key] <= high:
            raise ValueError(f"{name}: {key} must be a whole number from {low} to {high}")
    return out


def refused(e: Exception) -> int:
    """A command of the world's parts, stopped by a flag it cannot use: one plain sentence, never a traceback."""
    print(str(e) if not isinstance(e, argparse.ArgumentError) else f"{e.argument_name} must be given one whole number" if e.argument_name
          else str(e).replace("unrecognized arguments:", "the command has no such flag:"), file=sys.stderr)
    return 1


class Step:
    """One step of the year. `work` is handed a Hand. `every` 10 runs it in years 10, 20, 30 and so on."""

    def __init__(self, name: str, work, last=(), now=(), writes=(), every: int = 1):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("a step needs a name")
        if isinstance(every, bool) or not isinstance(every, int) or every < 1:
            raise ValueError(f"step {name}: every is a whole number of years, 1 or more")
        self.name, self.work, self.every = name, work, every
        self.last, self.now, self.writes = tuple(last), tuple(now), tuple(writes)


def order(steps, lists) -> None:
    """Refuse, in one plain line, a set of steps that cannot be a year: two steps of one name, a list the state does
    not have, two writers of one list, or a read of this year's value before its writer has run."""
    seen, writer = [], {}
    for s in steps:
        if s.name in seen:
            raise ValueError(f"two steps are named {s.name}")
        seen.append(s.name)
        for n in (*s.last, *s.now, *s.writes):
            if n not in lists:
                raise ValueError(f"step {s.name} names the list {n}, which the state does not have")
        for n in s.now:
            if n not in writer:
                raise ValueError(f"step {s.name} reads this year's {n} before any step has written it")
        for n in s.writes:
            if n in writer:
                raise ValueError(f"steps {writer[n]} and {s.name} both write {n}; a list has one writer")
            writer[n] = s.name


class Rules:
    """What the DM's rulings ask of the years: pins by year, holds, and numbers changed from a year on."""

    def __init__(self, pins=None, holds=(), numbers=()):
        self.pins = pins or {}
        self.holds = list(holds)
        self.numbers = sorted(numbers, key=lambda c: (c[0], c[1]))      # (from year, name, value)


class Hand:
    """What a step holds while it works: last year's lists, this year's, its own draws, the pins and an offer."""

    def __init__(self, step: Step, before: State, after: State, seed: int, rules: Rules, base: dict, out: list):
        self.step, self.year, self.seed = step, after.year, seed
        self._before, self._after, self._rules, self._base, self._out = before, after, rules, base, out
        self.held = []                                   # what this step offered and a hold forbade

    def _ask(self, name: str, allowed: tuple, how: str):
        if name not in allowed:
            raise PermissionError(f"step {self.step.name} did not say it {how} {name}")

    def last(self, name: str) -> list:
        """A list as it stood at the end of last year. Read it; do not change it."""
        self._ask(name, self.step.last, "reads last year's")
        return self._before.lists[name]

    def now(self, name: str) -> list:
        """A list as an earlier step wrote it this year."""
        self._ask(name, self.step.now, "reads this year's")
        return self._after.lists[name]

    def write(self, name: str) -> list:
        """This year's list, to change in place. It starts as last year's."""
        self._ask(name, self.step.writes, "writes")
        return self._after.lists[name]

    def draws(self, *keys, count: int = 1) -> list[int]:
        return chance.draws(self.seed, self.step.name, self.year, *keys, count=count)

    def under(self, *keys, odds: int, out_of: int) -> bool:
        return chance.under(self.seed, self.step.name, self.year, *keys, odds=odds, out_of=out_of)

    def number(self, name: str) -> int:
        """A number of the rules: its base value, or the DM's latest change that has come into force."""
        value = self._base[name]
        for since, which, changed in self._rules.numbers:
            if which == name and since <= self.year:
                value = changed
        return value

    def pinned(self, kind: str) -> list[dict]:
        """The events of this kind the DM has pinned to this year. The step must make each one happen."""
        return [p for p in self._rules.pins.get(self.year, ()) if p["kind"] == kind]

    def offer(self, kind: str, subject: str, line: str, **more) -> bool:
        """Offer an event. False when one of the DM's drops forbids it: the step then leaves the world as it
        was. True when it stands, and the step may act on it."""
        event = events.make(kind, subject, self.year, line, **more)
        if events.held(self._rules.holds, event):
            self.held.append(event)
            return False
        self._out.append(event)
        return True


def turn(state: State, steps, seed: int, rules: Rules | None = None, base: dict | None = None) -> tuple:
    """Work one year. Returns the new state, the year's events, and plain notes. A pin no step answered still
    stands: it is entered as an event whose cause reads "no cause found", and a note says so plainly. No step has
    looked at it, so it is marked unfit."""
    rules, base = rules or Rules(), base or {}
    year = state.year + 1
    due = [s for s in steps if year % s.every == 0]
    written = {n for s in due for n in s.writes}
    after = State(year, {n: (list(state.lists[n]) if n in written else state.lists[n]) for n in sorted(state.lists)},
                  checked=True)
    out, notes = [], []
    for s in due:
        s.work(Hand(s, state, after, seed, rules, base, out))
    for pin in rules.pins.get(year, ()):
        if not any(events.meets(pin, e) for e in out):
            out.append(events.make(pin["kind"], pin["subject"], year, pin["line"], other=pin.get("other", ""),
                                   causes=(events.NO_CAUSE,), rank=1, fit=False))
            notes.append(f"Year {year}: {pin['kind']} of {pin['subject']} is pinned and stands, but nothing in the "
                         "world as it was brought it about.")
    return after, out, notes


def judge(before: State, after: State, out, rules: Rules | None = None, kept=(), bounds=None) -> list[str]:
    """The yearly checker: plain lines on what is wrong with a year, none when it is sound. `kept` names lists
    whose total may not change; `bounds` gives a least and a most for a list's every number."""
    rules, found = rules or Rules(), []
    if after.year != before.year + 1 or sorted(after.lists) != sorted(before.lists):
        found.append(f"Year {after.year}: the year or the set of lists is not what a turn leaves.")
        return found
    for n in kept:
        was, has = sum(before.lists[n]), sum(after.lists[n])
        if was != has:
            found.append(f"Year {after.year}: the total of {n} changed from {was:,} to {has:,}.")
    for n in sorted(bounds or {}):
        low, high = bounds[n]
        bad = [i for i, v in enumerate(after.lists[n]) if not low <= v <= high]
        if bad:
            found.append(f"Year {after.year}: {n}[{bad[0]}] is {after.lists[n][bad[0]]:,}, outside {low:,} to "
                         f"{high:,} ({len(bad):,} such).")
    for e in out:
        if e["year"] != after.year:
            found.append(f"Year {after.year}: an event is dated {e['year']}.")
        if events.held(rules.holds, e):
            found.append(f"Year {after.year}: {e['kind']} of {e['subject']} happened though the DM dropped it.")
    for pin in rules.pins.get(after.year, ()):
        if not any(events.meets(pin, e) for e in out):
            found.append(f"Year {after.year}: the pinned {pin['kind']} of {pin['subject']} is missing.")
    return found


class Run:
    """A history that can be worked again. It holds a saved year every `every` years, the chain value of every year
    reached, and the events and notes by year. `to` works on to a year under the rulings given; when the rulings
    differ from those of the last call, everything from the earliest differing ruling's year on is worked again.
    `tied` holds what this run is made of, as a rulings file names it (rules, numbers, map): rulings made under
    others, or under another seed, are refused, and rulings read from a file are refused unless all three are given."""

    def __init__(self, start: State, steps, seed: int, base: dict | None = None, every: int = 25, check=None,
                 tied: dict | None = None):
        order(steps, start.lists)
        if isinstance(every, bool) or not isinstance(every, int) or every < 1:
            raise ValueError("a year is saved every so many years: a whole number, 1 or more")
        self.steps, self.seed, self.base, self.every, self.check = list(steps), seed, dict(base or {}), every, check
        self.tied = {**(tied or {}), "seed": seed}
        self.saved = {start.year: start.pack()}
        self.chain = {start.year: hexes.mark("start", start.mark())}
        self.events, self.notes, self.faults = {}, {}, []
        self.state, self._used, self.worked = start, [], 0

    def _forget(self, year: int) -> None:
        """Keep only what was true at the end of `year`: later years are stale."""
        for book in (self.saved, self.chain, self.events, self.notes):
            for y in [y for y in sorted(book) if y > year]:
                del book[y]
        self.faults = [f for f in self.faults if f[0] <= year]
        if self.state.year > year:
            self.state = State.unpack(self.saved[max(self.saved)])

    def to(self, year: int, rulings=None, each=None) -> State:
        """Work on (or back) to the end of `year`. `each`, if given, is called with every year worked; when it
        returns False the work stops there, and a later call goes on from that year."""
        lines = rulings.live() if rulings is not None else []
        if rulings is not None:
            rulings.tied(**self.tied)
        for l in lines:
            if l["kind"] == "number" and l["name"] not in self.base:
                raise ValueError(f"ruling {l['n']} changes {l['name']}, which is not a number of these rules")
        changed = [l for l in lines if l not in self._used] + [l for l in self._used if l not in lines]
        if changed:
            self._forget(max(min(l["year"] for l in changed) - 1, min(self.saved)))
            self._used = list(lines)
        if year < self.state.year:                       # asked for an earlier year: go back to a saved one
            self.state = State.unpack(self.saved[max(y for y in self.saved if y <= year)])
        rules = rulings.rules() if rulings is not None else Rules()
        while self.state.year < year:
            before = self.state
            self.state, out, notes = turn(before, self.steps, self.seed, rules, self.base)
            y = self.state.year
            self.worked += 1
            self.events[y], self.notes[y] = out, notes
            self.chain[y] = link(self.chain[y - 1], self.state)
            if self.check is not None:
                self.faults = [f for f in self.faults if f[0] != y] + [(y, line) for line in
                                                                        self.check(before, self.state, out, rules)]
            if y % self.every == 0:
                self.saved[y] = self.state.pack()
            if each is not None and each(y) is False:
                break
        return self.state

    def told(self) -> list[dict]:
        """Every event reached so far, in the order of the years. A keep or a pin is told in the DM's own
        sentence, whatever its `fit` says. Nothing here has checked it."""
        return [e for y in sorted(self.events) for e in self.events[y]]
