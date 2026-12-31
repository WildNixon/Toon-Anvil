"""Sheets whose boxes were flattened into the page: read by where the words stand (tools/handin.py, app/core/sheetplaces.js).

The sheets are invented and drawn by tests/_flat_sheets.py.
"""
from __future__ import annotations

import logging
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import _flat_sheets as flat
from tests._harness import ROOT  # noqa: F401  # it puts tools/ on the path
from tests._sheets import SHEET, sheet_pdf
from tests.test_sheet_words import read
import extras
import handin

ALL = [*flat.FIRST, *flat.SECOND, *flat.THIRD, *flat.OWN]


def taken(pdf: bytes) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "a.pdf"
        path.write_bytes(pdf)
        return handin.read_pdf(path, lambda _n: None)


def came(got, fact):
    """What was taken as sure; None for what is asked."""
    if fact == "classes":
        return None if "level" in got["missing"] else [(c["class"], c["level"]) for c in got["classes"]] or None
    if fact.startswith(("score ", "said ")):
        kind, key = fact.split()
        return got["scores" if kind == "score" else "said"].get(key)
    return sorted(got[fact]) if fact in ("skills", "expertise", "spells") else got[fact]


def wrong(got, hero):
    """Every fact that was taken as sure and is not so. A list may have less than the page, and nothing else."""
    out = []
    for fact, want in flat.wanted(hero).items():
        have = came(got, fact)
        if fact in ("skills", "expertise", "spells"):
            bad = set(have) - set(want)
        elif fact == "items":
            bad = {n: q for n, q in have.items() if q not in (want.get(n), 1) or n not in want}
        elif fact == "coins":
            bad = {k: n for k, n in have.items() if want.get(k) != n}
        else:
            bad = have not in (None, "", want) and [have]
        if bad:
            out.append((fact, want, bad))
    return out


class ReadsByPlace(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.WARNING)         # a mark on its side is left out, and pypdf says so
        self.addCleanup(logging.disable, logging.NOTSET)

    def whole(self, pdfs):
        for (design, _, hero), got in zip(ALL, read([taken(p) for p in pdfs])):
            for fact, want in flat.wanted(hero).items():
                with self.subTest(design=design, hero=hero["name"], fact=fact):
                    self.assertEqual(came(got, fact), want)
            self.assertEqual(got["strange"], ["Background: Entertainer"] if hero["background"] == "Entertainer" else [])

    def test_a_spell_of_a_feat_or_a_staff_is_not_the_heros_own(self):
        """Beside each spell stands what it comes from, and where most say a class the others are given."""
        def sheet(sources):
            pages = [[[60, 60 + 14 * i, 70, 9, name], [260, 60 + 14 * i, 60, 9, source]] for i, (name, source) in enumerate(sources)]
            labels = ["Armor Class", "Initiative", "Speed", "Strength", "Dexterity", "Constitution", "Intelligence", "Wisdom",
                      "Charisma", "Stealth", "Arcana", "History", "Insight", "Nature", "Religion"]
            words = [[60 + 170 * (i % 3), 500 + 30 * (i // 3), 60, 7, label] for i, label in enumerate(labels)]
            return {"boxes": {}, "text": "Class & Level: Wizard 5", "laid": "", "places": [[[60, 40, 40, 11, "Spells"], *(w for row in pages for w in row), *words]]}
        rows = [("Fireball", "Wizard"), ("Shield", "Wizard"), ("Fly", "Wizard"), ("Bless", "Magic Initiate"), ("Light", "Old Staff")]
        mixed, plain = read([sheet(rows), sheet([(n, "Evocation") for n, _ in rows])])
        self.assertEqual(sorted(mixed["spells"]), ["fireball", "fly", "shield"])
        self.assertEqual([(g["spell"], g["from"]) for g in mixed["gifts"]], [("Bless", "Magic Initiate"), ("Light", "Old Staff")])
        self.assertEqual((sorted(plain["spells"]), plain["gifts"]), (["bless", "fireball", "fly", "light", "shield"], []))

    @unittest.skipIf(extras.missing(extras.WRITE_PDF), "needs reportlab")
    def test_every_design_is_read_whole(self):
        """The rules on them name spells, weapons and tools that are not the hero's, and none of those is taken."""
        self.whole([draw(hero) for _, draw, hero in ALL])

    @unittest.skipUnless(shutil.which("pdftocairo"), "pdftocairo is not here")
    @unittest.skipIf(extras.missing(extras.WRITE_PDF), "needs reportlab")
    def test_printed_to_a_pdf_once_more(self):
        with tempfile.TemporaryDirectory() as tmp:
            def again(pdf):
                (Path(tmp) / "a.pdf").write_bytes(pdf)
                subprocess.run(["pdftocairo", "-pdf", "a.pdf", "b.pdf"], cwd=tmp, check=True, timeout=60)
                return (Path(tmp) / "b.pdf").read_bytes()
            self.whole([again(draw(hero)) for _, draw, hero in ALL])
            # The boxes of this one have no look of their own: only its title is left, and nothing is made up.
            [got] = read([taken(again(sheet_pdf(SHEET)))])
            self.assertEqual((got["classes"], got["scores"], got["skills"], got["said"], got["items"]), ([], {}, [], {}, {}))

    @unittest.skipIf(extras.missing(extras.WRITE_PDF), "needs reportlab")
    def test_half_empty_and_nothing_wrong_is_sure(self):
        """Where a value is missing the next one is near, and must not be taken for it."""
        rng = random.Random(7)
        put = flat.Sheet.value
        for share in (0.1, 0.3, 0.6):
            def value(sheet, *a, **k):
                if rng.random() >= share:
                    put(sheet, *a, **k)
            with mock.patch.object(flat.Sheet, "value", value):
                pages = [taken(draw(hero)) for _ in range(2) for _, draw, hero in ALL]
            for (design, _, hero), got in zip(ALL * 2, read(pages)):
                with self.subTest(design=design, hero=hero["name"], share=share):
                    self.assertEqual(wrong(got, hero), [])

    @unittest.skipIf(extras.missing(extras.WRITE_PDF), "needs reportlab")
    def test_a_number_that_nothing_bears_out_is_a_question(self):
        put = flat.Sheet.value
        with mock.patch.object(flat.Sheet, "value", lambda s, x, y, words, *a, **k: None if words in ("Rogue 9", "9d8") else put(s, x, y, words, *a, **k)):
            [got] = read([taken(flat.framed(flat.OSK))])
        self.assertNotIn("hp", got["said"])
        self.assertEqual(got["likely"]["hp"], {"value": 66, "quote": "Hit Point Maximum: 66"})
        self.assertIn("class", got["missing"])

    def test_the_largest_page_does_not_hold_anybody_up(self):
        labels = ["Strength", "Armor Class", "Hit Point Maximum", "Arcana", "Stealth", "GP", "Level", "Name", "Qty", "Dexterity", "Constitution", "Intelligence", "Wisdom", "Charisma", "Speed", "History"]
        words = [labels[i // 3 % 16] if i % 3 == 0 else str(i % 30 + 1) for i in range(1000)]
        spread = [[[i % 25 * 24, i // 25 * 19, 20, 7, w] for i, w in enumerate(words)]] * 4
        heap = [[[100 + i % 7, 100 + i % 5, 10, 7, w] for i, w in enumerate(words)]] * 4
        for got in read([{"places": spread}, {"places": heap}, {"places": [None, 3, [["a"], [None] * 5, [1, 2, 3, 4, {}]]]}]):
            self.assertLess(got["ms"], 3000)     # 0.2 s on a quiet machine
            self.assertEqual(got["scores"], {})


class WhoCameBefore(unittest.TestCase):
    def test_the_dead_one_is_not_the_hero(self):
        a, b, c = read(["Ulla Brand, dwarf fighter 5, died last week. This is her daughter Greta Brand, a dwarf cleric 1.",
                        "Ulla Brand, dwarf fighter 5, died last week.",
                        "Ulla Brand is a dwarf fighter 5. Her brother Oswin died at sea."])
        self.assertEqual((a["name"], [(x["class"], x["level"]) for x in a["classes"]]), ("Greta Brand", [("cleric", 1)]))
        self.assertIn("Ulla Brand, dwarf fighter 5, died last week.", a["story"])
        # Nobody comes after her: it is asked.
        self.assertEqual((b["name"], b["classes"], b["species"], b["likely"]["name"][0]["value"]), ("", [], None, "Ulla Brand"))
        self.assertEqual((c["name"], [(x["class"], x["level"]) for x in c["classes"]]), ("Ulla Brand", [("fighter", 5)]))


class Cells(unittest.TestCase):
    def line(self, words, *, x=10.0, y=50.0, size=10.0, wide=5.0, gap=0.0):
        return [(x + i * (wide + gap), y, wide, size, c) for i, c in enumerate(words)]

    def test_letters_become_words(self):
        got = handin.cells([*self.line("Armor Class"), *self.line("17", x=200, size=20, wide=10), *self.line("HERO", x=300, gap=4)])
        self.assertEqual([c[4] for c in got], ["Armor Class", "17", "HERO"])
        # Bold by printing twice, and a letter far off the page.
        self.assertEqual([c[4] for c in handin.cells([*self.line("Bold"), *self.line("Bold", x=10.3), (float("nan"), 1, 1, 1, "x"), (1e9, 1, 1, 1, "x")])], ["Bold"])

    def test_there_is_an_end_to_it(self):
        many = [(x * 30.0, y * 3.0, 5.0, 2.0, "x") for x in range(40) for y in range(60)]
        self.assertEqual(len(handin.cells(many)), handin.MOST_CELLS)

    @unittest.skipIf(extras.missing(extras.WRITE_PDF), "needs reportlab")
    def test_the_words_have_their_place_and_a_form_with_boxes_needs_none(self):
        got = taken(flat.grouped(flat.BRAM))
        self.assertEqual(len(got["places"]), got["pages"])
        [ac] = [c for c in got["places"][0] if c[4] == "18" and c[3] == 18]
        self.assertAlmostEqual(ac[0] + ac[2] / 2, 420, delta=1)
        self.assertAlmostEqual(ac[1], 792 - 732, delta=1)
        self.assertEqual(taken(sheet_pdf(SHEET))["places"], [])

    @unittest.skipIf(extras.missing(extras.WRITE_PDF), "needs reportlab")
    def test_without_the_better_reader_the_words_still_have_places(self):
        with mock.patch.object(handin, "_marks", side_effect=ImportError):
            self.assertIn("Armor Class", [c[4] for c in taken(flat.ledger(flat.VARDA))["places"][0]])


if __name__ == "__main__":
    unittest.main()
