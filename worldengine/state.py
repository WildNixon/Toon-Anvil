"""The yearly turn's store of numbers: a year, and named flat lists of whole numbers, one list for each
thing counted (people by hex, a rung by realm). It has a fingerprint, a digest for each list so that two states that
differ can say where, and a packed form of fixed bytes (eight bytes a number, low byte first) that a Rust reader can
open. Whole numbers only, no clock and no chance."""
from __future__ import annotations

import struct

from . import hexes

FORMAT = 1
MAGIC = b"TAWH"
LOW, HIGH = -2 ** 63, 2 ** 63


def _name(name) -> str:
    if not isinstance(name, str) or not name or name != name.strip() or len(name.encode("utf-8")) > 200:
        raise ValueError(f"a list's name is a short word or two with no space at either end, not {name!r}")
    return name


class State:
    """The world at the end of a year. Year 0 is the start (for the age, the founding)."""

    def __init__(self, year: int, lists: dict, checked: bool = False):
        if isinstance(year, bool) or not isinstance(year, int) or year < 0:
            raise ValueError("a year is a whole number, 0 or more")
        self.year = year
        self.lists = lists if checked else {_name(n): self._whole(n, lists[n]) for n in sorted(lists)}

    @staticmethod
    def _whole(name: str, values) -> list:
        values = list(values)
        for i, n in enumerate(values):
            if isinstance(n, bool) or not isinstance(n, int) or not LOW <= n < HIGH:
                raise ValueError(f"{name}[{i}] must be a whole number that fits in eight bytes, not {n!r}")
        return values

    def copy(self) -> "State":
        return State(self.year, {n: list(self.lists[n]) for n in sorted(self.lists)}, checked=True)

    def digests(self) -> dict:
        """A fingerprint for each list, by name."""
        return {n: hexes.mark(n, self.lists[n]) for n in sorted(self.lists)}

    def mark(self) -> str:
        """The fingerprint of the whole state: the year, then each list's name and digest in the names' order."""
        got = self.digests()
        return hexes.mark("state", FORMAT, self.year, *[part for n in sorted(got) for part in (n, got[n])])

    def differs(self, other: "State") -> str:
        """One plain sentence on the first difference from another state, or "" when they are the same."""
        if self.year != other.year:
            return f"The years differ: {self.year} and {other.year}."
        mine, theirs = self.digests(), other.digests()
        for n in sorted(set(mine) | set(theirs)):
            if n not in mine or n not in theirs:
                return f"In year {self.year} only one of the two has the list {n}."
            if mine[n] != theirs[n]:
                return f"In year {self.year} the list {n} differs."
        return ""

    def pack(self) -> bytes:
        out = [MAGIC, struct.pack("<qqq", FORMAT, self.year, len(self.lists))]
        for n in sorted(self.lists):
            raw, values = n.encode("utf-8"), self.lists[n]
            out.append(struct.pack("<q", len(raw)) + raw + struct.pack(f"<q{len(values)}q", len(values), *values))
        return b"".join(out)

    @classmethod
    def unpack(cls, raw: bytes) -> "State":
        try:
            if raw[:4] != MAGIC:
                raise ValueError("this is not a saved year of the world")
            form, year, count = struct.unpack_from("<qqq", raw, 4)
            if form != FORMAT:
                raise ValueError(f"this saved year is in format {form}; this engine reads format {FORMAT}")
            at, lists = 28, {}
            for _ in range(count):
                (size,) = struct.unpack_from("<q", raw, at)
                name = raw[at + 8:at + 8 + size].decode("utf-8")
                at += 8 + size
                (n,) = struct.unpack_from("<q", raw, at)
                lists[name] = list(struct.unpack_from(f"<{n}q", raw, at + 8))
                at += 8 + 8 * n
            if at != len(raw) or len(lists) != count:
                raise ValueError("this saved year is cut short or has bytes left over")
        except (struct.error, UnicodeDecodeError):
            raise ValueError("this saved year is cut short or damaged") from None
        return cls(year, lists)


def link(before: str, state: State) -> str:
    """The chain value after a year: the chain before it and that year's fingerprint. Two runs with the same chain
    value at year N were the same in every year up to N."""
    return hexes.mark("chain", before, state.mark())
