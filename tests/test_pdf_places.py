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
from tests.test_pdf_things import READY, Case, names, one, read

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


def in_words(p, name, scores="Abilities: STR 10 (+0) DEX 12 (+1) CON 11 (+0) INT 8 (-1) WIS 9 (-1) CHA 7 (-2)"):
    """A creature that only its words give: it has its numbers, and nothing of the look of a stat block."""
    p.title(name, 13)
    for line in ("Medium humanoid, neutral", "Armor Class 12", "Hit Points 22 (4d8 + 4)", "Speed 30 ft.", scores):
        p.para(line)
    p.text(f"It waits by the river. {p.w.prose(1)}")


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


LAWFUL = ("DUNGEONS & DRAGONS, D&D, Wizards of the Coast, the dragon ampersand, and all other Wizards of the Coast product names, and their respective logos, "
          "are trademarks of Wizards of the Coast in the USA and other countries. ")


@unittest.skipUnless(READY, "the PDF packages are not installed")
class WhatIsNoPlace(Case):
    def notices(self, seed, house="Wizards of the Coast", game="DUNGEONS & DRAGONS"):
        p = sheet(seed)
        p.title("Ways of the Weir", 30)
        p.text(p.w.prose(2))
        for n in ("Oath of the Weir", "Oath of the Kiln", "Oath of the Slate"):
            subclass(p, n, OATH)
        p.title("Support and Notices", 30)
        for n in ("The Notice", "The Agreement", "Marks and Logos", "Other Works"):
            p.title(n, 14)
            p.text(f"This work uses the property of Wizards of the Coast, and all other material here belongs to its writer. {LAWFUL}"
                   f"Wizards of the Coast has neither read nor approved this booklet. {p.w.prose(1)}".replace("Wizards of the Coast", house).replace("DUNGEONS & DRAGONS", game))
        return read(p.key())

    def test_the_names_of_the_house_and_of_the_game_are_no_places(self):
        for house, game in (("Wizards of the Coast", "DUNGEONS & DRAGONS"), ("Wizards of the Weir", "SPOONS & KETTLES")):
            with self.subTest(house):
                got = self.notices(401, house, game)
                self.assertEqual(names(got, "sections"), [])
                self.assertEqual(len(names(got, "subclasses")), 3)

    def test_a_chapter_on_trade_marks_deep_in_a_book_of_places_is_left_out_and_what_stands_under_it_stays(self):
        import pdf_places                                                       # noqa: PLC0415
        hall = "The hall stands north of the river. If the characters open the door, stairs go down to the cellar and the road leads to the old tower on the island. " * 4
        law = "All shops, towns and castles named here are trademarks of their owner. Copyright of the house by the river. All rights reserved for the hall and the tower. " * 4
        rows = (("a", None, "The Weir", hall), ("b", "a", "Our Marks", law), ("c", "b", "The Mill", hall), ("d", "a", "The Oar", hall), ("e", "a", "Credits", hall))
        tree = [{"id": i, "parent": up, "depth": 0, "order": n, "title": t, "text": x, "page": 1, "lastPage": 1, "front": False, "parts": [{"kind": "text", "text": x}]} for n, (i, up, t, x) in enumerate(rows)]
        got = pdf_places.places(tree)
        self.assertTrue(got["mostly"])
        self.assertEqual([(s["id"], s["parent"], s["depth"]) for s in got["sections"]], [("a", None, 0), ("c", "a", 1), ("d", "a", 1)])

    def test_a_list_of_rumours_stays_in_its_chapter(self):
        p = sheet(402)
        p.title("The Drowned Bell", 34)
        p.text("An adventure for four characters of 3rd level. " + p.w.prose(2))
        monster(p, "Weir Warden")
        for n in ("Gate Room", "Bell Room", "Hall Room"):
            room(p, n)
        p.title("What Is Said in the Tavern", 18)
        p.text("The characters hear these in the tavern by the docks, on the north road of the village. " + p.w.prose(1))
        for n, t in enumerate(("The bell rings. Nobody goes to the tower at night.", "The miller lies. His house stands over a cave.", "Stay off the bridge. The river takes one a year.",
                               "The gate is locked. The key is in the temple.", "Ask the smith. She knows the tunnel."), 1):
            p.text(f"{n}. {t}")
        p.text("After that the characters leave the tavern and stand in the street. " + p.w.prose(2))
        room(p, "Cellar Room")
        got = read(p.key())
        self.assertIn("an adventure", got["say"])
        self.assertEqual([t for t in names(got, "sections") if t[0].isdigit()], [])
        said = next(s for s in got["files"]["sections"] if s["title"] == "What Is Said in the Tavern")["text"]
        for words in ("5. Ask the smith.", "After that the characters leave the tavern"):
            self.assertIn(words, said)

    def test_what_follows_a_list_of_places_is_of_the_chapter(self):
        p = sheet(403)
        p.title("Seven Places", 34)
        p.text(p.w.prose(2))
        p.title("River Places", 24)
        for n, what in enumerate(("Gate", "Bridge", "Tower", "Cave", "Market", "Shrine", "Harbour"), 1):
            p.text(f"{n}. The Old {what}: A road runs north to the old door, and the walls of the {what.lower()} stand over the lake. {p.w.prose(2)}")
        p.text("Of all these places the ferryman knows a tale, and he tells it on the river. " + p.w.prose(1))
        rows = read(p.key())["files"]["sections"]
        self.assertEqual([s["title"] for s in rows if s["title"][0].isdigit()][-1], "7. The Old Harbour")
        self.assertEqual([s["title"] for s in rows if "the ferryman knows a tale" in s["text"]], ["River Places"])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class CreaturesOfAnAdventure(Case):                                             # LIB-104
    def test_whole_creatures_stay_however_many_only_the_words_give(self):
        p = sheet(411)
        p.title("The Drowned Bell", 34)
        p.text("An adventure for four characters of 3rd level. " + p.w.prose(2))
        room(p, "Gate Room")
        monster(p, "Weir Warden")
        room(p, "Bell Room")
        monster(p, "Kiln Lurk", kind="Large beast, unaligned")
        for n in ("Hall Room", "Cellar Room"):
            room(p, n)
        others = ("Reed Ferryman", "Slate Miller", "Oar Smith", "Vane Keeper", "Hinge Maker", "Rafter Child")
        p.title("Folk of the River", 24)
        p.text(p.w.prose(2))
        for n in others:
            in_words(p, n)
        in_words(p, "KIND: | HITS")
        got = read(p.key())
        self.assertIn("an adventure", got["say"])
        self.assertEqual(sorted(names(got, "monster")), sorted(("Weir Warden", "Kiln Lurk", *others)))
        for n in ("Weir Warden", "Kiln Lurk"):
            m = one(got, "monster", n)
            self.assertTrue(m["id"] and m["record"]["actions"], n)
        there = {m.get("id") for m in got["files"]["monster"]}
        links = [(s["title"], q["id"]) for s in got["files"]["sections"] for q in s["parts"] if q["kind"] == "monster"]
        self.assertEqual([t for t, _ in links], ["Gate Room", "Bell Room"])
        self.assertLessEqual({i for _, i in links}, there)


@unittest.skipUnless(READY, "the PDF packages are not installed")
class WhatItIsCalled(Case):
    def places(self, first, name="reed_lands.pdf", title="", seed=421):
        """A book of places, whose first page is under the title `first`."""
        p = sheet(seed)
        if title:
            p.c.setTitle(title)
        p.title(first, 34)
        p.text(p.w.prose(2))
        p.next_page()
        p.title("The Lands of the Weir", 30)
        p.text(p.w.prose(2))
        for n in ("Gate Room", "Bell Room", "Hall Room", "Kiln Room", "Reed Room", "Last Room"):
            room(p, n, 20)
        return read(p.key(), name, fifth=False)

    def test_a_list_of_contents_or_a_page_size_is_no_name_of_a_book(self):
        for n, (first, title) in enumerate((("Contents", ""), ("Cover", ""), ("Credits", "A4"), ("Table of Contents", "US Letter 8.5 x 11 in"), ("On the Cover", "Layout 1 - InDesign"))):
            with self.subTest(first):
                got = self.places(first, title=title, seed=421 + n)
                self.assertIn("a book of places: The Lands of the Weir, ", got["say"])
                self.assertEqual(got["report"]["places"]["title"], "The Lands of the Weir")

    def test_its_own_name_stays(self):
        self.assertIn("a book of places: The Reed Cover, ", self.places("The Reed Cover", seed=427)["say"])
        self.assertIn("a book of places: Letters from the Weir, ", self.places("Contents", title="Letters from the Weir", seed=428)["say"])

    def test_with_no_title_at_all_it_has_the_name_of_its_file(self):
        import pdf_book                                                         # noqa: PLC0415
        self.assertEqual(pdf_book.name_of("Cover", "A5", [], "the_reed_lands"), "The reed lands")
        self.assertEqual(pdf_book.name_of("Backer Credits", "", [{"title": "Small Words", "size": 12, "page": 2}, {"title": "The Great Hall", "size": 30, "page": 40}], "123456789-1234567-5e-Reed-Lands"), "5e Reed Lands")
        self.assertEqual(pdf_book.name_of("", "", [{"title": "Introduction", "size": 30, "page": 1}, {"title": "Chapter 1: Doors", "size": 30, "page": 2}, {"title": "Doors of the Weir", "size": 30, "page": 3},
                                                   {"title": "Too Late", "size": 30, "page": 9}], "x"), "Doors of the Weir")


@unittest.skipUnless(READY, "the PDF packages are not installed")
class RulesAmongPlaces(Case):                                                   # LIB-101
    def test_a_general_subject_among_the_places_is_no_rule_and_a_rule_of_its_own_is_in_both_lists(self):
        p = sheet(431)
        p.title("The Lands of the Weir", 34)
        p.text(p.w.prose(2))
        for n in ("Gate Room", "Bell Room", "Hall Room", "Kiln Room", "Reed Room", "Last Room"):
            room(p, n, 20)
        for n in ("Foraging", "Optional Rule: Deep Water"):
            p.title(n, 20)
            p.text("When the characters travel north through the forest, each character can make a Wisdom (Survival) check with a DC of 12. On a success the character finds food at the river. "
                   "On a failure the party walks on hungry to the village. " + p.w.prose(2))
        got = read(p.key())
        self.assertIn("a book of places", got["say"])
        self.assertLessEqual({"Foraging", "Optional Rule: Deep Water"}, set(names(got, "sections")))
        self.assertEqual(names(got, "rule"), ["Optional Rule: Deep Water"])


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

    def test_a_choice_that_asks_for_a_feature_of_the_class_stays_a_choice(self):
        rows = (("Bell Bargain", 5), ("Kiln Bargain", 5), ("Slate Bargain", 7), ("Weir Bargain", 9), ("Oar Bargain", 12))
        for n, line in enumerate(("Prerequisite: {}-level Warlock feature", "Prerequisite: {}-level class feature", "Prerequisite: {}-level feature", "Prerequisite: {}-level ability", "Prerequisite: {} level")):
            with self.subTest(line):
                p = sheet(441 + n)
                subclass(p, "Oath of the Weir", OATH)
                p.title("Reed Bargains", 20)
                p.text("When you gain a bargain, you choose one of these options. " + p.w.prose(1))
                for name, level in rows:
                    p.title(name, 13)
                    p.italic(line.format(nth(level)))
                    p.text("You can use a bonus action to lift it. " + p.w.rule())
                got = read(p.key())
                self.assertEqual(names(got, "subclasses"), ["Oath of the Weir"])
                # Where no class is named the reader does not say whose they are, and keeps the words apart.
                self.assertLessEqual({n for n, _ in rows}, set(names(got, "class_options" if "Warlock" in line else "unclassified")))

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
