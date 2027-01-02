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


def hall(p, painted):
    """Ten rooms. `painted`: a scan that has its paper painted again, line by line, under the words."""
    p.band = painted
    p.title("The Salt Cellars", 30)
    p.text("An adventure for characters of 2nd level. " + p.w.prose(3))
    p.title("Adventure Background", 20)
    p.text(p.w.prose(4))
    for i, name in enumerate(("Brine Gate", "Drip Hall", "Rope Well", "Pale Kitchen", "Crab Pens", "Tide Stair", "Lamp Room", "Oar Store", "Shell Chapel", "Low Door")):
        room(p, f"{i + 1}. {name}")
        p.text(p.w.prose(6), p.w.prose(6))
        if i % 4 == 1:
            p.room(70)
            p.y -= 8
            p.strip(p.y - 36, 40, 0.75)
            p.text("You see a lamp that burns green. Your breath hangs white before you, and salt creaks under your boots. Somebody hums in the dark, and stops when you come near.")
            p.y -= 14


@unittest.skipUnless(READY, "the PDF packages are not installed")
class PaintedPaper(Case):
    def test_paper_that_is_painted_behind_the_words_is_no_box(self):
        plain, painted = (sheet(317) for _ in range(2))
        hall(plain, False)
        hall(painted, True)
        want, got = (read(p.key())["files"]["sections"] for p in (plain, painted))
        kinds = lambda rows: [(s["title"], [x["kind"] for x in s["parts"]]) for s in rows]   # noqa: E731
        self.assertEqual(kinds(got), kinds(want))
        self.assertEqual(sum(x["kind"] == "read" for s in got for x in s["parts"]), 3)
        self.assertEqual(len([s for s in got if s["title"][0].isdigit()]), 10)

    def test_a_book_with_a_long_box_in_every_room_keeps_its_boxes(self):
        p = sheet(77)
        p.title("The Salt Cellars", 30)
        p.text("An adventure for characters of 2nd level. " + p.w.prose(3))
        p.title("Adventure Background", 20)
        p.text(p.w.prose(4))
        for i, name in enumerate(("Brine Gate", "Drip Hall", "Rope Well", "Pale Kitchen", "Crab Pens", "Tide Stair", "Lamp Room", "Oar Store")):
            room(p, f"{i + 1}. {name}")
            p.sidebar(f"What the Tide Knows {i}", [p.w.prose(5) for _ in range(3)])
        got = read(p.key())["files"]["sections"]
        self.assertEqual(sum(x["kind"] == "sidebar" for s in got for x in s["parts"]), 8)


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
        self.assertEqual(pdf_book.name_of("Credits", "", [{"title": "Small Words", "size": 12, "page": 2}, {"title": "The Great Hall", "size": 30, "page": 40}], "123456789-1234567-5e-Reed-Lands"), "5e Reed Lands")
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


SIX = ("Gate Room", "Bell Room", "Hall Room", "Kiln Room", "Reed Room", "Last Room")
BELL = (("Cut the wood", "Take a plank that is as long as your arm and as thick as two fingers, and lay it on the floor by the door."),
        ("Boil the glue", "Put the pot on the fire until the glue runs like milk, and open a window so that the smoke leaves the room."),
        ("Set the frame", "Press the four parts together, hold them against the wall, and count to a hundred before you let them go."),
        ("Hang the bell", "Tie the rope with two knots, pull it over the roof beam, and see that the bell swings free of the wall."),
        ("Paint it", "Two coats of tar keep the rain out, and the second one goes on when the first is dry to the touch by the window."))
NIGHT = (("The bell rings", "At dusk it begins."), ("The guards leave", "They go north."), ("The fire starts", "It burns the mill."),
         ("The thief runs", "She goes over the roofs."), ("The river rises", "Water fills the cellar."), ("The sun rises", "All is over."))
KEY = (("Gatehouse", "Two guards sleep by the door; the key hangs on the north wall."), ("Coat Room", "Empty hooks line the wall, and a door leads east."),
       ("Kitchen", "A cook works here. Stairs lead down to the cellar."), ("Cellar", "Barrels fill the room. A tunnel runs to the river."),
       ("Shrine", "A cracked bell stands under the window in the west wall."), ("Tower", "The stairs are broken, and the roof is gone."),
       ("Guest Hall", "Four beds, one window, and a hidden door in the floor."))


@unittest.skipUnless(READY, "the PDF packages are not installed")
class ANoticeAmongThePlaces(Case):
    def book(self, seed, at=None, extra="", first=""):
        """A book of places. `extra` stands at the end of the room `at`, and `first` over all rooms."""
        p = sheet(seed)
        p.title("The Lands of the Weir", 34)
        p.text(first + p.w.prose(2))
        for n in SIX:
            room(p, n, 20)
            if n == at:
                p.text(extra)
        return p

    def test_a_room_with_a_credit_or_a_thief_with_a_trademark_stays(self):
        for n, extra in enumerate(("Map copyright \u00a9 2021 Orla Reed.",
                                   "The thief leaves her trademark, a black feather, on every sill. The characters may know the trademark from the market in the town.",
                                   "The guild of printers holds the copyright of every map in the city, and the clerk at the door asks who broke that copyright.")):
            with self.subTest(extra):
                got = read(self.book(501 + n, "Hall Room", extra).key())
                self.assertLessEqual(set(SIX), set(names(got, "sections")))
                self.assertIn(extra[:30], one(got, "sections", "Hall Room")["text"])

    def test_a_chapter_over_rooms_stays_when_its_opening_has_the_credit(self):
        p = sheet(504)
        rules(p)
        p.title("The Drowned Hall", 26)
        p.text("The hall stands on an island in the river. A road leads north to its gate. Map copyright \u00a9 2021 Orla Reed. " + p.w.prose(1))
        for n in ("The Gate Room", "The Bell Chamber", "The Flooded Stair", "The Kiln Room"):
            room(p, n)
        self.assertEqual(names(read(p.key()), "sections"), ["The Drowned Hall", "The Gate Room", "The Bell Chamber", "The Flooded Stair", "The Kiln Room"])

    def test_the_first_chapter_stays_with_a_line_on_who_wrote_it(self):
        import pdf_places                                                       # noqa: PLC0415
        for seed in (505, 506, 507):
            with self.subTest(seed):
                w = sheet(seed).w
                s = {"title": "The Lands of the Weir", "text": "Written by Orla Reed. Copyright 2021 Orla Reed. All rights reserved. " + w.prose(6)}
                self.assertFalse(pdf_places.about_itself(s, True))
        house = ("Weir Press is a small house of one person, and it makes books on bells and reeds for any table that likes them. We hope that you like this one as much as we liked to make it. "
                 "\u00a9 Weir Press. All Rights Reserved. The Weir Press name and its reed are protected by copyright. "
                 "Any reproduction or unauthorized use of what stands in here is prohibited without the express written permission of Weir Press.")
        self.assertTrue(pdf_places.about_itself({"title": "Who We Are", "text": house}))
        self.assertTrue(pdf_places.about_itself({"title": "Small Print", "text": "Copyright 2021 Orla Reed. All rights reserved. The Weir and its bell are trademarks of Orla Reed. " + LAWFUL}, True))

    def test_a_notice_on_the_first_page_does_not_make_it_a_cover(self):
        for seed in (511, 512, 513):
            for how in ("notice", "credit"):
                with self.subTest(f"{seed} {how}"):
                    line = "Copyright \u00a9 2021 Orla Reed. " if how == "notice" else ""
                    p = self.book(seed, "Gate Room" if not line else None, "Map copyright \u00a9 2021 Orla Reed.", "Written by Orla Reed. " + line)
                    got = read(p.key())
                    self.assertLessEqual(set(SIX), set(names(got, "sections")))

    def test_a_cover_with_a_line_about_the_book_is_still_one(self):
        p = sheet(514)
        p.title("The Drowned Bell and the Long Reeds of the Weir", 34)        # two lines of it
        p.text(p.w.prose(3))
        p.title("An Adventure for Four Characters of 3rd Level", 16)
        p.text("The bell under the river rings again. " + p.w.prose(2))
        p.title("Credits", 14)
        p.text("Written by Orla Reed. Drawn by Tam Slate. Copyright \u00a9 2021 Orla Reed. All rights reserved.")
        p.next_page()
        p.title("Adventure Background", 24)
        p.text(p.w.prose(3))
        monster(p, "Weir Warden")
        for n in SIX:
            room(p, n)
        got = read(p.key())
        self.assertIn("an adventure: The Drowned Bell and the Long Reeds of the Weir", got["say"])
        self.assertNotIn("An Adventure for Four Characters of 3rd Level", names(got, "sections"))
        self.assertLessEqual(set(SIX), set(names(got, "sections")))


@unittest.skipUnless(READY, "the PDF packages are not installed")
class NumberedLists(Case):
    def listed(self, seed, head, rows):
        p = sheet(seed)
        p.title("The Old Weir", 34)
        p.text(p.w.prose(2))
        p.title(head, 24)
        for n, (a, b) in enumerate(rows, 1):
            p.text(f"{n}. {a}. {b}")
        for n in ("Gate Room", "Bell Room"):
            room(p, n, 24)
        return names(read(p.key()), "sections")

    def test_a_key_to_a_map_with_a_short_line_to_each_room(self):
        for seed in (521, 522, 523):
            with self.subTest(seed):
                self.assertEqual([t for t in self.listed(seed, "The Mill", KEY) if t[0].isdigit()], [f"{n}. {a}" for n, (a, _) in enumerate(KEY, 1)])

    def test_steps_and_what_happens_in_a_night_are_no_places(self):
        there = " The characters see it from the street, and whoever waits at the door of the tavern hears the bell from the tower over the river."
        capitals = [(" ".join(x if x in ("the", "it") else x.capitalize() for x in a.split()), b) for a, b in BELL]
        for n, (head, rows) in enumerate((("How a Bell Is Built", BELL), ("How a Bell Is Built", capitals), ("What Happens in the Night", [(a, b + there) for a, b in NIGHT]))):
            with self.subTest(head + str(n)):
                got = self.listed(531 + n, head, rows)
                self.assertEqual([t for t in got if t[0].isdigit()], [])
                self.assertLessEqual({head, "Gate Room", "Bell Room"}, set(got))


@unittest.skipUnless(READY, "the PDF packages are not installed")
class WhatTheSecondReviewFound(Case):
    def test_a_title_that_begins_like_a_chapter_is_the_name_of_the_book(self):
        import pdf_book                                                         # noqa: PLC0415
        rooms = [{"title": "Gate Room", "size": 34, "page": 1}]
        for title in ("License to Kiln", "Legal Tender", "Inspiration Point", "Introduction to the Weir", "Credits of the Dead", "Preface to a Drowning", "Print Page", "Letter X", "Web"):
            self.assertEqual(pdf_book.name_of(title, "", rooms, "reeds"), title)
        for title in ("Introduction", "Legal Notices", "Legal Information", "Open Game License Version 1.0a", "License", "Credits", "Preface", "Foreword", "Page 3", "Table of Contents", "About the Author"):
            self.assertEqual(pdf_book.name_of(title, "A4", rooms, "reeds"), "Gate Room", title)
        p = sheet(541)
        p.title("License to Kiln", 34)
        p.text("An adventure for four characters of 3rd level. " + p.w.prose(2))
        for n in SIX:
            room(p, n)
        monster(p, "Weir Warden")
        self.assertIn("an adventure: License to Kiln", read(p.key())["say"])

    def test_the_first_chapter_stays_under_such_a_title(self):
        for n, title in enumerate(("License to Kiln", "Legal Tender", "Credits of the Dead")):
            with self.subTest(title):
                p = sheet(545 + n)
                p.title(title, 34)
                p.text(p.w.prose(2))
                for x in SIX:
                    room(p, x, 20)
                self.assertEqual(names(read(p.key()), "sections"), [title, *SIX])

    def tricks(self, seed, head, line, oath):
        p = sheet(seed)
        p.title("Ways of the Weir", 30)
        p.text(p.w.prose(2))
        if oath:
            subclass(p, "Oath of the Weir", OATH)
        p.title(head, 20)
        p.text("When you gain a trick, you choose one of these options. " + p.w.prose(1))
        rows = (("Bell Trick", 5), ("Kiln Trick", 5), ("Slate Trick", 7), ("Weir Trick", 9), ("Oar Trick", 12), ("Reed Trick", 15))
        for name, level in rows:
            p.title(name, 13)
            p.italic(line.format(nth(level)))
            p.text("You can use a bonus action to lift it. " + p.w.rule())
        return read(p.key()), {n for n, _ in rows}

    def test_a_list_of_choices_for_a_class_of_ones_own_is_no_subclass(self):
        got, rows = self.tricks(551, "Warden Tricks", "Prerequisite: {}-level Warden feature", False)
        self.assertEqual(names(got, "subclasses"), [])
        self.assertLessEqual(rows, set(names(got, "class_options") + names(got, "unclassified")))

    def test_choices_that_ask_for_a_feature_of_the_subclass_are_none_of_its_features(self):
        got, rows = self.tricks(552, "Tricks of the Weir", "Prerequisite: {}-level Oath of the Weir feature", True)
        self.assertEqual([(s["name"], [f["name"] for f in s["features"]]) for s in got["files"]["subclasses"]], [("Oath of the Weir", [n for n, _ in OATH])])
        self.assertLessEqual(rows, set(names(got, "class_options") + names(got, "unclassified")))

    def test_a_chapter_of_places_takes_no_rule_out_of_a_book_of_rules(self):
        p = sheet(561)
        rules(p)
        p.title("The Drowned Hall", 26)
        p.text("The hall stands on an island in the river. A road leads north to its gate. " + p.w.prose(1))
        for n in ("The Gate Room", "The Bell Chamber", "The Flooded Stair", "The Kiln Room"):
            room(p, n)
        p.title("Rules for the Road", 26)
        p.text(p.w.prose(2))
        for n in ("Foraging", "Travel", "Downtime", "Crafting"):
            p.title(n, 14)
            p.text("When the characters travel north through the forest, each character can make a Wisdom (Survival) check with a DC of 12. On a success the character finds food at the river. "
                   "On a failure the party walks on hungry to the village. " + p.w.prose(1))
        self.assertEqual(sorted(names(read(p.key()), "rule")), ["Crafting", "Downtime", "Foraging", "Travel"])

    def test_a_creature_told_again_in_plain_words_pages_on_is_there_once(self):
        def book(again):
            p = sheet(571)
            p.title("The Drowned Bell", 34)
            p.text("An adventure for four characters of 3rd level. " + p.w.prose(2))
            room(p, "Gate Room")
            monster(p, "Weir Warden")
            for n in SIX[1:]:
                room(p, n)
            p.next_page()
            p.next_page()
            p.title("All Creatures at a Glance", 24)
            p.text(p.w.prose(2))
            for n, ac, hp in again:
                p.title(n, 13)
                for line in ("Medium humanoid, neutral", f"Armor Class {ac}", f"Hit Points {hp}", "Speed 30 ft.", "Abilities: STR 10 (+0) DEX 12 (+1) CON 11 (+0) INT 8 (-1) WIS 9 (-1) CHA 7 (-2)"):
                    p.para(line)
                p.text("It waits by the river. " + p.w.prose(1))
            return read(p.key())
        first = one(book(()), "monster", "Weir Warden")["record"]
        # Another of the same name, with other numbers, is another creature.
        self.assertEqual(names(book((("Weir Warden", first["ac"] + 3, first["hp"] + 40),)), "monster"), ["Weir Warden"] * 2)
        got = book((("Weir Warden", first["ac"], first["hp"]), ("Reed Ferryman", 12, 22)))
        self.assertEqual(sorted(names(got, "monster")), ["Reed Ferryman", "Weir Warden"])
        warden = one(got, "monster", "Weir Warden")
        self.assertEqual(len(warden["also"]), 1)
        self.assertGreater(warden["also"][0], warden["page"] + 1)
        self.assertTrue(warden["id"])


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
