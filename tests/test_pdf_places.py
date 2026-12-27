"""A book is seldom one thing: rules with a chapter of lairs, an adventure with feats at its end.

What a book mostly is closes no list. Its chapters of places are kept as a tree beside
everything else in it, and a chapter of rules is no part of a story. Here too: features
that say from which level on they are had, and names of which no letter is known.
Every page is drawn here and every word on it is made up.

    python3 tools/run_tests.py pdf_places
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from tests.test_pdf_things import READY, Case, names, read

if READY:
    from tests import pdf_kinds
    from tests.pdf_kinds import TITLE, Sheet, monster
    from tests.pdfs import nth


def sheet(seed, **more):
    return Sheet(seed, **{"size": 10, "edge": 60, **more})


def room(p, name, size=14):
    """What stands in a room, and what happens there."""
    w = p.w
    p.title(name, size)
    p.text(f"This chamber lies north of the hall. A door in the eastern wall leads to the {w.thing()}, and stairs go down to the cellar. {w.prose(2)}",
           f"If the characters open the door, the {w.thing()} falls from the ceiling. The corridor behind it runs west to the tower. {w.prose(2)}")


def spell(p, name):
    p.title(name, 13)
    p.italic("2nd-level evocation")
    for a, b in (("Casting Time:", "1 action"), ("Range:", "60 feet"), ("Components:", "V, S"), ("Duration:", "1 minute")):
        p.field(a, b)
    p.text(p.w.rule())


def subclass(p, name, rows, level="Starting at {} level, you learn a new way. "):
    p.title(name, 20)
    p.text(p.w.prose(2))
    for feature, n in rows:
        p.title(feature, 13)
        said = level.format(nth(n))
        if said.endswith("\n"):
            p.italic(said.strip())
            said = ""
        p.text(f"{said}You can use a bonus action to lift it. {p.w.rule()}", f"Once you use it, you must finish a long rest. {p.w.prose(1)}")


OATH = (("Reed Step", 3), ("Bell Ear", 7), ("Weir Wall", 15), ("Deep Voice", 20))


def rules(p):
    """Two subclasses, spells and gear, each under a chapter that is called a part."""
    p.title("The Reed and the Kiln", 34)
    p.text("New ways for the heroes of your table. The characters choose them, the characters learn them. " + p.w.prose(2))
    p.title("Part 1: Ways of the Weir", 26)
    p.text("Your characters find a new way here, and the characters may leave it. " + p.w.prose(1))
    subclass(p, "Oath of the Weir", OATH)
    subclass(p, "Oath of the Kiln", (("Ash Step", 3), ("Coal Ear", 7), ("Brick Wall", 15), ("Hot Voice", 20)))
    subclass(p, "Oath of the Slate", (("Grey Step", 3), ("Flat Ear", 7), ("Thin Wall", 15), ("Cold Voice", 20)))
    p.title("Part 2: Spells", 26)
    p.text("What the characters of the river cast. " + p.w.prose(1))
    for n in ("Reed Lantern", "Kiln Breath", "Slate Rain"):
        spell(p, n)
    p.title("Part 3: Adventure Hooks", 26)
    p.text("The characters hear of an oath. " + p.w.prose(2))
    p.title("Creatures", 26)
    monster(p, "Weir Warden")


@unittest.skipUnless(READY, "the PDF packages are not installed")
class WhatABookIs(Case):
    def test_a_rules_book_in_parts_with_hooks_keeps_its_finds(self):
        p = sheet(301)
        rules(p)
        got = read(p.key())
        self.assertNotIn("adventure", got["say"])
        self.assertNotIn("sections", got["files"])
        subs = got["files"].get("subclasses", [])
        self.assertEqual([s["name"] for s in subs], ["Oath of the Weir", "Oath of the Kiln", "Oath of the Slate"])
        self.assertEqual([f["name"] for f in subs[0]["features"]], [n for n, _ in OATH])
        self.assertEqual(sorted(names(got, "spell")), ["Kiln Breath", "Reed Lantern", "Slate Rain"])

    def test_a_chapter_of_places_in_a_rules_book_is_kept_and_nothing_else_of_it(self):
        p = sheet(302)
        rules(p)
        p.title("The Drowned Hall", 26)
        p.text("The hall stands on an island in the river. A road leads north to its gate. " + p.w.prose(1))
        for n in ("The Gate Room", "The Bell Chamber", "The Flooded Stair", "The Kiln Room"):
            room(p, n)
        got = read(p.key())
        self.assertEqual(names(got, "sections"), ["The Drowned Hall", "The Gate Room", "The Bell Chamber", "The Flooded Stair", "The Kiln Room"])
        self.assertIsNone(got["report"].get("adventure"))
        self.assertFalse(got["report"]["places"]["mostly"])
        self.assertIn("5 sections that tell of places", got["say"])
        self.assertEqual(len(names(got, "subclasses")), 3)
        self.assertEqual(len(names(got, "spell")), 3)

    def test_an_adventure_that_does_not_call_itself_one(self):
        p = sheet(303)
        p.title("The Hall Below", 34)
        p.text(p.w.prose(3))
        for n in ("The Gate Room", "The Bell Chamber", "The Flooded Stair", "The Kiln Room", "The Cold Cellar", "The Last Door"):
            room(p, n, 18)
        p.title("Oaths of the Hall", 26)
        subclass(p, "Oath of the Weir", OATH)
        got = read(p.key())
        self.assertLessEqual({"The Gate Room", "The Bell Chamber", "The Flooded Stair", "The Kiln Room", "The Cold Cellar", "The Last Door"}, set(names(got, "sections")))
        self.assertNotIn("Reed Step", names(got, "sections"))
        self.assertEqual(names(got, "subclasses"), ["Oath of the Weir"])

    def test_places_in_one_numbered_paragraph_each(self):
        p = sheet(304)
        p.title("Fifty Places", 34)
        p.text(p.w.prose(2))
        want = []
        for land in ("River", "Hill"):
            p.title(f"{land} Places", 24)
            for n, what in enumerate(("Gate", "Bridge", "Tower", "Cave", "Market", "Shrine", "Harbour"), 1):
                want.append(f"{n}. The {land} {what}")
                p.text(f"{n}. The {land} {what}: A road runs north to the old door, and the walls of the {what.lower()} stand over the lake. {p.w.prose(2)}")
        got = read(p.key())
        self.assertEqual([t for t in names(got, "sections") if t[0].isdigit()], want)
        rows = got["files"]["sections"]
        self.assertEqual([s["order"] for s in rows], list(range(len(rows))))
        self.assertEqual({next(x["title"] for x in rows if x["id"] == s["parent"]) for s in rows if s["title"].startswith("1. ")}, {"River Places", "Hill Places"})
        self.assertIn("a book of places", got["say"])

    def test_shops_of_one_form_are_places_though_most_of_each_is_a_price_list(self):
        p = sheet(305)
        p.title("Doors on the Market", 34)
        p.text("Shops for any town. " + p.w.prose(1))
        shops = ("The Reed Lamp", "Kiln and Daughter", "The Slate Oar", "The Quiet Vane", "Hinge and Bell", "The Pale Rafter")
        for n in shops:
            p.title(n, 22)
            p.title("The House", 14)
            p.text(f"The shop stands on the north side of the street, and stairs lead from its door to the cellar. The windows look on the market. {p.w.prose(1)}")
            p.title("On the Shelves", 14)
            p.text(p.w.prose(6))
            p.title("Who Works Here", 14)
            p.text(p.w.prose(2))
        got = read(p.key())
        self.assertLessEqual(set(shops), set(names(got, "sections")))
        self.assertIn("a book of places", got["say"])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class NamesAndLevels(Case):
    def test_a_prerequisite_that_is_only_the_level_of_the_subclass_makes_no_choice(self):
        p = sheet(311)
        p.title("Ways of the Weir", 26)
        p.text(p.w.prose(2))
        rows = (("Reed Step", 3), ("Tools of the Weir", 3), ("Bell Ear", 5), ("Weir Wall", 9), ("Deep Voice", 15))
        subclass(p, "Weir Warden", rows, "Prerequisite: {}-level Weir Warden feature\n")
        got = read(p.key())
        self.assertEqual([(s["name"], [(f["name"], f["level"]) for f in s["features"]]) for s in got["files"].get("subclasses", [])], [("Weir Warden", list(rows))])
        self.assertEqual(names(got, "class_options"), [])

    def drawn(self, seed):
        p = sheet(seed)
        p.text(p.w.prose(3))
        for n in ("Reed Lantern", "Kiln Breath", "Slate Rain"):
            spell(p, n)
            p.next_page()
        got = p.key()
        got["data"] = pdf_kinds.manner(got["data"], {TITLE: ("AAAAAA+Drawn", {chr(n): "\ufffd" for n in range(0x21, 0x7F)})})
        return got

    def test_a_name_of_which_no_letter_is_known_is_not_shown_as_one(self):
        got = read(self.drawn(312))
        rows = got["files"]["spell"]
        self.assertEqual([r["title"] for r in rows], [f"Spell on page {n} (name not readable)" for n in (1, 2, 3)])
        self.assertEqual([r["record"]["name"] for r in rows if "record" in r], [r["title"] for r in rows if "record" in r])
        self.assertTrue(all(set(r["marks"]) <= {"\ufffd", " "} for r in rows))
        self.assertEqual(got["report"]["drawnTitles"], {"count": 3, "pages": [1, 2, 3]})
        self.assertIn("titles on pages 1 to 3 are drawings", got["say"])

    def test_a_name_with_one_known_letter_stays(self):
        import pdf_names                                                        # noqa: PLC0415
        self.assertTrue(pdf_names.lettered("S\ufffd\ufffd Bell"))
        self.assertTrue(pdf_names.lettered(""))
        self.assertFalse(pdf_names.lettered("\ufffd\ufffd 2"))


class OnTheShelf(unittest.TestCase):
    """What the shelf hands to the screens for a book of rules with places in it."""

    def test_the_places_stand_beside_the_rest(self):
        import shelf                                                            # noqa: PLC0415
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "weir"
            home.mkdir()
            for name, rows in {
                "_report": {"splitter": shelf.VERSION, "written": {"rule": 1}, "subclasses": [], "pages": 4, "scanned": 0, "ocr": False, "say": "",
                            "places": {"title": "Weir", "levels": None, "lede": "", "mostly": False, "sections": 1, "front": 0, "readAloud": 0, "sidebars": 0, "maps": []}},
                "sections": [{"id": "hall", "parent": None, "depth": 0, "order": 0, "title": "The Hall", "page": 2, "lastPage": 2, "parts": [], "text": "A door."}],
                "rule": [{"id": "reed", "title": "Reed Lantern", "text": "Light.", "page": 3}]}.items():
                (home / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
            got = shelf.sections_for(home)
            self.assertEqual([(r["title"], r["kind"]) for r in got], [("The Hall", "section"), ("Reed Lantern", "rule")])
            found = shelf.found_in({"outputDir": str(home), "slug": "weir"})
            self.assertIsNone(found["adventure"])
            self.assertTrue(found["places"]["url"].endswith("/sections.json"))


if __name__ == "__main__":
    unittest.main()
