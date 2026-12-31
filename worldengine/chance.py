"""One chance function for the yearly turn. A draw is worked
from the world's seed and the keys that name it (the step, the year, the realm), never from a clock or from how many
draws came before, so the same thing draws the same number in any process, in any order, on any rerun. Keys are
written with their lengths (hexes.py mark), so two names can never run together. Whole numbers only. The battle
keeps its own dice (battle.py): this is for new code."""
from __future__ import annotations

from . import hexes

TOP = 2 ** 32                                            # a draw is a whole number from 0 to TOP - 1


def draws(seed: int, *keys, count: int = 1) -> list[int]:
    """`count` draws (1 to 8) for one seed and one set of keys: the SHA-256 of the word "chance", the seed and the
    keys, cut into four-byte pieces, low byte first."""
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 8:
        raise ValueError("one set of keys gives from 1 to 8 draws; add a key for more")
    raw = bytes.fromhex(hexes.mark("chance", seed, *keys))
    return [int.from_bytes(raw[4 * i:4 * i + 4], "little") for i in range(count)]


def pick(seed: int, *keys, of: int) -> int:
    """A whole number from 0 to of - 1, each as likely as the next to within one part in TOP."""
    if isinstance(of, bool) or not isinstance(of, int) or not 1 <= of <= TOP:
        raise ValueError(f"a pick is among 1 to {TOP:,} things")
    return draws(seed, *keys)[0] * of // TOP


def under(seed: int, *keys, odds: int, out_of: int) -> bool:
    """True `odds` times in `out_of`, compared as whole numbers: no decimal is made."""
    for n in (odds, out_of):
        if isinstance(n, bool) or not isinstance(n, int):
            raise ValueError("odds are whole numbers")
    if out_of < 1 or not 0 <= odds <= out_of:
        raise ValueError("odds run from 0 in N to N in N, with N at least 1")
    return draws(seed, *keys)[0] * out_of < odds * TOP
