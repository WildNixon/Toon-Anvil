"""Is this the same book as one that is here already, under another name?

Two files of one book often differ in every byte: bought twice, saved again, stamped
for another buyer. Their words are the same. From the words of a book a small mark
is made: of all runs of five words, each made a number, the smallest 200. Two books
share as many of these as they share words.

    mark(pages)           {"words": n, "runs": [numbers]}, or None for a file with few words
    alike(a, b)           0.0 to 1.0
    same_book(a, b)       True when they are one book
"""
from __future__ import annotations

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
