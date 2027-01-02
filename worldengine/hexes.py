"""A hex toolkit for the living map: who is beside whom on a
sheet of hexes laid out in rows, a share-out that adds up exactly, a fingerprint and a text
picture. Whole numbers only, no chance and no clock, so the same inputs give the same bytes in any process and a Rust
copy can give the same answer."""
from __future__ import annotations

import hashlib
import struct


def near(wide: int, tall: int) -> list[tuple[int, ...]]:
    """For every hex, the hexes beside it: east, south-east, south-west, west, north-west, north-east, in that order.
    Hex i is in row i // wide, column i % wide; every odd row sits half a hex to the
    right. A neighbour off the sheet is left out, so an edge hex has fewer than six."""
    out = []
    for i in range(wide * tall):
        r, c = divmod(i, wide)
        odd = r % 2
        beside = ((r, c + 1), (r + 1, c + odd), (r + 1, c + odd - 1), (r, c - 1), (r - 1, c + odd - 1), (r - 1, c + odd))
        out.append(tuple(y * wide + x for y, x in beside if 0 <= x < wide and 0 <= y < tall))
    return out


def share(amount: int, weights) -> list[int]:
    """Split a whole amount by whole weights so that the shares add up to it exactly. Each place gets its share
    rounded down; the units left over go one each to the places with the largest remainder, the earlier place first
    on a tie. With every weight 0 everyone gets 0: nothing is sent."""
    weights = list(weights)
    if amount < 0 or any(w < 0 for w in weights):
        raise ValueError("an amount or a weight under 0 cannot be shared out")
    total = sum(weights)
    if total == 0:
        return [0] * len(weights)
    out = [amount * w // total for w in weights]
    left = amount - sum(out)                             # always fewer than there are places with a remainder
    for i in sorted(range(len(weights)), key=lambda i: (-(amount * weights[i] % total), i))[:left]:
        out[i] += 1
    return out


def _whole(n) -> bytes:
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError(f"a fingerprint takes whole numbers and words only, not {n!r}")
    if not -2 ** 63 <= n < 2 ** 63:
        raise ValueError(f"a fingerprint takes whole numbers that fit in eight bytes, not {n}")
    return struct.pack("<q", n)                          # signed, eight bytes, low byte first: the yearly turn's layout


def _wholes(values) -> bytes:
    """Each of them as `_whole` writes it. All at once where they are plain whole numbers: a year's state holds tens of
    thousands, and this is most of the work of a large world."""
    if all(type(n) is int for n in values):
        try:
            return struct.pack(f"<{len(values)}q", *values)
        except struct.error:                             # one is too great: below it is refused by name
            pass
    return b"".join(_whole(n) for n in values)


def mark(*parts) -> str:
    """The SHA-256 of the parts, one after another, as 64 hex characters. A word is written with its length, and a
    list with its count, so that two names, or two lists, can never run together."""
    h = hashlib.sha256()
    for part in parts:
        if isinstance(part, str):
            raw = part.encode("utf-8")
            h.update(b"s" + _whole(len(raw)) + raw)
        elif isinstance(part, (list, tuple)):
            h.update(b"l" + _whole(len(part)) + _wholes(part))
        else:
            h.update(b"i" + _whole(part))
    return h.hexdigest()


def picture(wide: int, tall: int, glyphs) -> str:
    """One line of text a row, one character a hex, with a space set before every odd row so the half-hex shift shows."""
    return "\n".join(" " * (r % 2) + " ".join(glyphs[r * wide:(r + 1) * wide]) for r in range(tall))
