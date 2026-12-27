"""What looks like one thing and is another, and what was lost for looking like something else.

LIB-58, 60, 62, 63, 65 to 69, 75 to 77, 83 and 86 to 99 of docs/ACTION-PLAN-LIBRARY.md. Every page is drawn here and every word on it is made up.

    python3 tools/run_tests.py pdf_mistaken
"""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from tests.test_pdf_things import READY, Case, names, one, read

if READY:
    from tests.pdf_kinds import Sheet, monster
    from tests.pdfs import BODY, BOLD, ITALIC, nth

GAINS = "You gain the following benefits: Increase your Wisdom score by 1, to a maximum of 20."


def sheet(seed, **more):
    return Sheet(seed, **{"size": 10, "edge": 60, **more})


def features(p, rows, size=13):
    for name, level in rows:
        p.title(name, size)
        p.text(f"Starting at {nth(level)} level, you learn a new way. {p.w.rule()}")


def subs(got):
    return [(s["name"], [(f["level"], f["name"]) for f in s["features"]]) for s in got["files"].get("subclasses", [])]


@unittest.skipUnless(READY, "the PDF packages are not installed")
class HeadOfAPage(Case):                                                       # LIB-62
    THINGS = ("Reed Cloak", "Kiln Ring", "Slate Lamp", "Oar of Mist", "Vane of Rain")

    def test_one_thing_to_a_page_with_its_name_a_little_apart(self):
        """The name is no larger than a running title and stands over the frame of the text, at one height on every page: it is the thing's name all the same."""
        for gap in (2, 4, 10):
            for size in (11, 11.5):
                with self.subTest(gap=gap, size=size):
                    p = sheet(70, edge=72)
                    for n in self.THINGS:
                        p.words([(n, BOLD)], size=size)
                        p.y -= gap
                        p.italic("Wondrous item, rare")
                        p.y -= 4
                        p.text(p.w.prose(8), p.w.rule(), p.w.prose(8))
                        p.next_page()
                    self.assertEqual(sorted(names(read(p.key()), "magic_item")), sorted(self.THINGS))

    def test_one_spell_to_a_page(self):
        for gap in (4, 10):
            p = sheet(71, edge=72)
            for n in self.THINGS:
                p.words([(n, BOLD)], size=11)
                p.y -= gap
                p.italic("2nd-level evocation")
                p.y -= 4
                for a, b in (("Casting Time:", "1 action"), ("Range:", "60 feet"), ("Components:", "V, S"), ("Duration:", "1 minute")):
                    p.field(a, b)
                p.y -= 4
                p.text(p.w.prose(8), p.w.rule(), p.w.prose(8))
                p.next_page()
            self.assertEqual(sorted(names(read(p.key()), "spell")), sorted(self.THINGS), gap)

    def test_a_running_title_larger_than_the_text_parts_no_subclass(self):       # LIB-63
        """The chapter's name in large type over every page: a subclass goes on under it, in the middle of a sentence too."""
        p = sheet(72, edge=80)
        w, h = p.page

        def head():
            p.c.setFont(BODY, 22)
            p.c.drawString(80 if p.number % 2 else 380, h - 40, "Heroes of the Fen")
        for name in ("Weir Domain", "Kiln Domain"):
            head()
            p.title(name, 15)
            p.text(p.w.prose(30))
            features(p, [("Sluice Vow", 1), ("Reed Sense", 2)])
            p.text(p.w.prose(10))
            p.next_page()
            head()
            p.text(p.w.prose(9))
            features(p, [("Last Lock", 6), ("Flood", 17)])
            p.next_page()
        got = read(p.key())
        self.assertEqual([(n, [lv for lv, _ in f]) for n, f in subs(got)], [("Weir Domain", [1, 2, 6, 17]), ("Kiln Domain", [1, 2, 6, 17])])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Askew(Case):                                                             # LIB-86
    def test_a_note_written_askew_over_the_page(self):
        """Set a few degrees askew beside the text: its letters do not fall into the lines, and the note is kept by itself."""
        p = sheet(80, cols=2)
        p.title("Woes of the Weir", 18)
        rows = [("d6", "Woe"), *((str(n), p.w.line().split(",")[0].rstrip(".") + ".") for n in range(1, 7))]
        said = [r[1] for r in rows[1:]]
        for n, t in rows[1:]:
            p.text(f"{n}. {t}")
        p.next_col()
        p.text(p.w.prose(6))
        p.c.saveState()
        p.c.translate(70, 600)
        p.c.rotate(-5)
        p.c.setFont(ITALIC, 11)
        for n, line in enumerate(("Never trust a ferryman who", "hums before the bell has", "rung, said the old miller")):
            p.c.drawString(0, -13 * n, line)
        p.c.restoreState()
        got = read(p.key())
        text = "\n".join(r["text"] for rows in got["files"].values() for r in rows)
        flat = " ".join(text.split())
        for t in said:
            self.assertIn(t, flat)
        notes = [r for r in got["files"]["unclassified"] if "ferryman" in r["text"]]
        self.assertEqual([r["text"] for r in notes], ["Never trust a ferryman who hums before the bell has rung, said the old miller"])


    def test_the_dots_of_a_list_stand_at_the_edge_of_their_column(self):        # LIB-92
        """Prose on the left, a list on the right whose dots stand a little out: the dots cross no column."""
        import pdf_layout
        right = [[[321, 324], [332, 556]] if n % 4 == 0 else [[332, 550]] for n in range(40)]
        spans = [(n * 12, [[54, 313 if n == 3 else 290], *row]) for n, row in enumerate(right)]
        for left in range(10, 21):
            for cut in pdf_layout._gutters(spans, left + 0.23, 557.4):
                self.assertFalse(321 < cut < 324, (left, cut))


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Adventures(Case):                                                        # LIB-67
    def adventure(self, who, seed, often=3, count=7, opening="An adventure for four characters of 3rd to 5th level."):
        p = Sheet(seed, cols=2, size=9.5, footer="#", title="The Bell Under the Weir")
        w = p.w
        p.title("The Bell Under the Weir", 34, wide=True)
        p.text(f"{opening} {w.prose(2)}")
        p.title("Adventure Background", 20)
        p.text(w.prose(4))
        p.title("Adventure Hooks", 20)
        p.text("- " + w.prose(1), "- " + w.prose(1), w.prose(3))
        p.next_page()
        places = ("The Landing", "The Bell Pit", "The Miller's House", "The Flooded Stair")
        for n, part in enumerate(("The Dry Ferry", "Under the Weir"), 1):
            p.title(f"Part {n}: {part}", 24)
            p.text(f"When {who} come to the river, the ferry is gone. {w.prose(2)}")
            for t in places[2 * (n - 1):2 * n]:
                p.title(t, 15)
                for _ in range(often):
                    p.text(f"If {who} search the {w.thing()}, they find the {w.thing()}. The door holds {who} back until {who} lift the {w.thing()}. {w.prose(1)}")
                p.text(w.prose(3))
                p.title("Treasure", 12)
                p.text(w.prose(1))
        p.title("Rewards", 20)
        p.text(w.prose(1))
        p.next_page()
        p.title("Appendix: Creatures", 24)
        for k in range(count):
            monster(p, f"{('Bell', 'Weir', 'Reed', 'Kiln', 'Slate', 'Oar', 'Vane', 'Moss')[k]} Warden")
        p.next_page()
        p.title("Map 1: The Weir", 20)
        for i in range(14):
            p.c.circle(180 + 12 * i, 300, 40)
        return p

    def test_whatever_it_calls_the_heroes(self):
        for n, who in enumerate(("the PCs", "the players", "the player characters", "the characters")):
            with self.subTest(who):
                self.assertIn("adventure", read(self.adventure(who, 90 + n, opening="A story of the river.").key())["say"])

    def test_one_that_says_whom_it_is_for(self):
        self.assertIn("adventure", read(self.adventure("travellers", 95, often=1, count=8).key())["say"])

    def test_a_collection_with_parts_and_hooks_is_said_to_be_one(self):
        got = read(self.adventure("travellers", 96, often=1, count=8, opening="Creatures of the river.").key())
        self.assertNotIn("sections", got["files"])
        self.assertIn("parts and hooks like an adventure", got["say"])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Feats(Case):                                                             # LIB-66
    def feats(self, seed, *rows):
        p = sheet(seed)
        p.title("Feats", 24)
        p.text(p.w.prose(2))
        for n, t in (("Reed Ear", GAINS), *rows, ("Kiln Hand", GAINS)):
            p.title(n, 14)
            p.text(f"{t} {p.w.line()}")
        return names(read(p.key()), "feat")

    def test_ordinary_words_of_a_feat(self):
        for n, (name, text) in enumerate((("Trinket Hoarder", "You can attune to one more item. When you touch an item that requires attunement, you learn its properties."),
                                          ("Relic Bearer", GAINS + " You can use any item that requires attunement by a class."),
                                          ("Shield Friend", GAINS + " While you are holding this shield you know, you have advantage."),
                                          ("True Name", GAINS), ("Marsh Traits", GAINS))):
            with self.subTest(name):
                self.assertEqual(self.feats(100 + n, (name, text)), ["Reed Ear", name, "Kiln Hand"])

    def test_the_pattern_of_a_feat_is_none(self):
        """A chapter shows first how each of them is set, with what stands under the labels."""
        self.assertEqual(self.feats(110, ("Your Talent Name", "What the talent gives. You gain what is told here, and you can take it once.")), ["Reed Ear", "Kiln Hand"])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Twins(Case):                                                             # LIB-83
    def test_two_rings_of_one_name(self):
        p = sheet(111)
        p.title("Magic Items", 24)
        p.text(p.w.prose(2))
        for kind in ("fire", "cold"):
            p.title("Ring of Warding", 14)
            p.italic("Ring, rare (requires attunement)")
            p.text(f"You have resistance to {kind} damage while you wear this ring. The band is a plain hoop of dull metal, and it grows warm when a storm comes near. If you take it off, "
                   "the ring forgets you within one hour, and you must attune to it once more before it helps you again. Its maker cut a small mark on the inner side.")
        self.assertEqual(names(read(p.key()), "magic_item"), ["Ring of Warding"] * 2)

    def test_what_is_a_slip_and_what_is_another_thing(self):
        import pdf_same
        text = "The old lamp gives its bearer resistance to fire damage. A creature that touches it is frightened until the end of its next turn, and it does not burn. " * 2
        self.assertTrue(pdf_same.told_alike(text, text.replace("bearer", "bearrer", 1)))
        self.assertTrue(pdf_same.told_alike(text, text.replace("touches", "tou ches", 1)))
        for a, b in (("fire", "cold"), ("frightened", "charmed"), ("does not", "does"), ("lamp", "sword")):
            self.assertFalse(pdf_same.told_alike(text, text.replace(a, b, 1)), (a, b))


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Subclasses(Case):                                                        # LIB-63, LIB-65
    def alone(self, name, seed, rows=(("Sluice Vow", 3), ("Reed Sense", 6), ("Flood", 14))):
        p = sheet(seed)
        p.title(name, 18)
        p.text(p.w.prose(2))
        features(p, rows)
        return [n for n, _ in subs(read(p.key()))]

    def test_a_name_with_a_word_of_the_game_in_it(self):
        for n, name in enumerate(("College of Lost Spells", "School of Broken Spells", "Keeper of Class", "Hexblade Traits")):
            with self.subTest(name):
                self.assertEqual(self.alone(name, 60 + n), [name])

    def test_the_title_of_its_table_is_not_its_name(self):
        """The name and what kind of thing it is in two lines of one size, and then a table whose title says the name with a word more."""
        p = sheet(64)
        p.title("Mud Fever", 22)
        p.title("Sorcerous Origin", 22)
        p.text(p.w.prose(3))
        p.title("Mud Fever Feature", 16)
        p.rows([("Sorcerer Level", "Feature"), ("1st", "Sluice Vow"), ("6th", "Reed Sense"), ("14th", "Flood")], (0, 90))
        for name, level in (("Sluice Vow", 1), ("Reed Sense", 6), ("Flood", 14)):
            p.title(name, 16)
            p.italic(f"{nth(level)}-level Mud Fever feature")
            p.text("You learn a new way. " + p.w.rule())
        got = read(p.key())
        self.assertEqual([n for n, _ in subs(got)], ["Mud Fever"])
        self.assertTrue(got["files"]["subclasses"][0]["flavor"]["lede"])

    def test_the_line_under_the_name_says_only_what_it_is(self):
        p = sheet(65)
        for name in ("Bog Reader:", "Salt Reader:"):
            p.title(name, 22)
            p.title("A Sorcerer Subclass", 22)
            p.text(p.w.prose(3))
            features(p, (("Sluice Vow", 3), ("Reed Sense", 5), ("Last Lock", 9), ("Flood", 15)), 16)
        got = read(p.key())
        self.assertEqual([(s["name"], s["class"]) for s in got["files"]["subclasses"]], [("Bog Reader", "sorcerer"), ("Salt Reader", "sorcerer")])

    def test_its_story_and_its_name_on_two_lines(self):                        # LIB-91
        """The name goes on in small letters under a word of the game, and the first line of the story is bold and goes on in plain letters."""
        p = sheet(67)
        p.title("Paladin Oath", 22)
        p.y += 12
        p.title("of the Weir", 22)
        p.words([("The balance of the old weir and of all the reeds that grow in its shadow is a thing", BOLD)])
        p.text("that few can hold for long. " + p.w.prose(2))
        features(p, (("Sluice Vow", 3), ("Reed Sense", 7), ("Last Lock", 15), ("Flood", 20)), 16)
        got = read(p.key())["files"]["subclasses"][0]
        self.assertEqual((got["name"], got["class"]), ("Paladin Oath of the Weir", "paladin"))
        self.assertRegex(got["flavor"]["lede"][0], "^The balance .* is a thing that few can hold")

    def test_the_name_over_the_line_with_the_level(self):                        # LIB-87
        """Names in small capitals that come off the page in mixed letters, no larger than the reader counts as a title, over "2nd-level Circle of Mud feature"."""
        p = sheet(66, size=9.5)
        for sub in ("Circle of Mud", "Circle of Salt"):
            p.title(sub, 20)
            p.text(p.w.prose(3))
            for name, level in (("pulse Of the Fen", 2), ("bOdy Of ReEds", 6), ("wAlk the mire", 10), ("the last Flood", 14)):
                p.y -= 8
                p.words([(name, BODY)], size=10.2)
                p.y -= 4
                p.words([(f"{nth(level)}-level {sub} feature", BODY)])
                p.y -= 4
                p.text("You learn a new way. " + p.w.rule())
        want = [(2, "Pulse of the Fen"), (6, "Body of Reeds"), (10, "Walk the Mire"), (14, "The Last Flood")]
        got = read(p.key())
        self.assertEqual(subs(got), [("Circle of Mud", want), ("Circle of Salt", want)])
        self.assertNotIn("mire", got["files"]["subclasses"][0]["features"][1]["text"][-20:])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Options(Case):                                                           # LIB-60
    def test_a_plain_name_of_two_lines(self):                                   # LIB-87
        """"Channel Divinity:" and under it the name, both plain, over the line with the level."""
        p = sheet(123, size=9.5)
        for sub in ("Reed Domain", "Salt Domain"):
            p.title(sub, 20)
            p.text(p.w.prose(3))
            for name, level in ((("Gift of Reeds",), 1), (("Channel Divinity:", "Tide of Reeds"), 2), (("Low Water",), 6), (("The Last Flood",), 17)):
                p.y -= 8
                for t in name:
                    p.words([(t, BODY)], size=10.5)
                    p.y -= 4
                p.words([(f"{nth(level)}-level {sub} feature", BODY)])
                p.y -= 4
                p.text("You learn a new way. " + p.w.rule())
        want = ["Gift of Reeds", "Channel Divinity: Tide of Reeds", "Low Water", "The Last Flood"]
        for sub in read(p.key())["files"]["subclasses"]:
            self.assertEqual([f["name"] for f in sub["features"]], want)
            self.assertNotIn("Channel", sub["features"][0]["text"])

    def test_the_heading_over_a_list_where_names_are_plain(self):               # LIB-87
        """The names of the features stand plain over the line with the level, and the heading of the choices is printed as they are."""
        p = sheet(118, size=9.5)
        for sub in ("Circle of Mud", "Circle of Salt"):
            p.title(sub, 20)
            p.text(p.w.prose(3))
            for name, level in (("Pulse of the Fen", 2), ("Body of Reeds", 6), ("Walk the Mire", 10), ("The Last Flood", 14)):
                p.y -= 8
                p.words([(name, BODY)], size=10.5)
                p.y -= 4
                p.words([(f"{nth(level)}-level {sub} feature", BODY)])
                p.y -= 4
                p.text("You learn a new way. " + p.w.rule())
            p.y -= 8
            p.words([(f"{sub} Tricks", BODY)], size=10.5)
            p.y -= 4
            p.text("Whoever walks this road can use these tricks.")
            for name in ("Low Water (1 point)", "Slack Rope (2 points)", "High Bank (3 points)"):
                p.title(name, 12)
                p.text("You spend what it costs. " + p.w.rule())
        p.title("Curses", 20)
        p.text(p.w.prose(3))
        for n in (1, 2, 3, 4):
            p.y -= 8
            p.words([(f"Curse Level {n}", BODY)], size=10.5)
            p.y -= 4
            p.text(f"At the {nth(n)} level of the curse, you gain one more boon. " + p.w.rule())
        got = read(p.key())
        self.assertEqual(names(got, "class_options")[:3], ["Low Water (1 point)", "Slack Rope (2 points)", "High Bank (3 points)"])
        self.assertEqual([n for n, _ in subs(got)], ["Circle of Mud", "Circle of Salt"])
        for sub in got["files"]["subclasses"]:
            last = sub["features"][-1]
            self.assertEqual(last["name"], "The Last Flood")
            self.assertNotIn("Whoever walks this road", last["text"])

    def marks(self, seed, *kids):
        p = sheet(seed)
        p.title("Oath of the Weir", 18)
        p.text(p.w.prose(2))
        features(p, [("Sluice Vow", 3)])
        p.title("Water Marks", 13)
        p.text("When you reach 7th level, choose one of the following options.")
        for n in kids:
            p.title(n, 11)
            p.text(p.w.rule())
        features(p, [("Last Lock", 15), ("Flood", 20)])
        return read(p.key())

    def test_a_choice_whose_name_begins_like_something_else(self):
        for n, name in enumerate(("Cantrip Echo", "Art of Foam", "Unarmored", "Legend of Ice", "Variant Blow", "Twinned Spells", "Using the Tide", "Personality Theft")):
            with self.subTest(name):
                self.assertEqual(names(self.marks(40 + n, "Mark of Silt", "Mark of Reeds", name, "Mark of Clay"), "class_options"), ["Mark of Silt", "Mark of Reeds", name, "Mark of Clay"])

    def test_a_choice_of_few_words_or_about_a_spells_time(self):
        """"You can hear all bells." is a whole choice, and one may speak of a casting time."""
        p = sheet(51)
        p.title("Oath of the Weir", 18)
        p.text(p.w.prose(2))
        features(p, [("Sluice Vow", 3)])
        p.title("Water Marks", 13)
        p.text("When you reach 7th level, choose one of the following options.")
        for name, text in (("Mark of Silt", p.w.rule()), ("Ear of the Weir", "You can hear all bells."),
                           ("Hasty Mark", "If a spell has a casting time of 1 hour, you halve the casting time and need no material for it."), ("Mark of Clay", p.w.rule())):
            p.title(name, 11)
            p.text(text)
        features(p, [("Last Lock", 15), ("Flood", 20)])
        got = read(p.key())
        self.assertEqual(names(got, "class_options"), ["Mark of Silt", "Ear of the Weir", "Hasty Mark", "Mark of Clay"])
        self.assertNotIn("not taken for one", got["say"])

    def test_a_title_that_is_refused_among_them_is_said(self):
        got = self.marks(50, "Mark of Silt", "Mark of Reeds", "Regaining Uses", "Mark of Clay")
        self.assertEqual(names(got, "class_options"), ["Mark of Silt", "Mark of Reeds", "Mark of Clay"])
        self.assertIn("Regaining Uses", got["say"])


    def test_a_list_with_the_name_of_its_subclass(self):                         # LIB-60
        """The lists of all of them stand in a chapter of their own: "Bog Reader Tricks" are the Bog Reader's."""
        p = sheet(120)
        for name in ("Bog Reader", "Salt Reader"):
            p.title(name, 22)
            p.title("A Sorcerer Subclass", 16)
            p.text(p.w.prose(3))
            features(p, (("Sluice Vow", 3), ("Reed Sense", 6), ("Last Lock", 14)), 13)
        p.title("What They Can Do", 24)
        p.text(p.w.prose(8))
        p.next_page()
        for name in ("Bog Reader", "Salt Reader"):
            p.title(f"{name} Tricks", 18)
            p.text("If one of your tricks asks for a level of sorcerer, you can use it from that level on.")
            for n in ("Low Water", "Slack Rope", "High Bank"):
                p.title(f"{n} of {name.split()[0]}", 13)
                p.text("Prerequisite: 5th-level Sorcerer")
                p.text(p.w.rule())
        got = read(p.key())
        got = {x["title"]: x.get("subclass") for x in got["files"]["class_options"]}
        self.assertEqual((got["Low Water of Bog"], got["High Bank of Salt"]), ("Bog Reader", "Salt Reader"))

    def test_the_last_choice_ends_where_the_feature_speaks_of_all(self):        # LIB-94
        for n, end in enumerate(("You can use this feature a number of times equal to your proficiency bonus.", "Once you use a Water Mark, you can't use it again until you finish a long rest.",
                                 "Heron alternative, by Tam Sedge", "Written by Tam Sedge, Version 0.3", "You can choose one more option at 9th and 17th level.")):
            p = sheet(52 + n)
            p.title("Oath of the Weir", 18)
            p.text(p.w.prose(2))
            features(p, [("Sluice Vow", 3)])
            p.title("Water Marks", 13)
            p.text("When you reach 7th level, choose one of the following options.")
            for name in ("Mark of Silt", "Mark of Reeds", "Mark of Clay"):
                p.title(name, 11)
                p.text(p.w.rule())
            p.y -= 6
            p.text(end)
            features(p, [("Last Lock", 15), ("Flood", 20)])
            got = read(p.key())
            last = one(got, "class_options", "Mark of Clay")["text"]
            with self.subTest(end):
                self.assertNotIn(end[:20], last)
                self.assertGreater(len(last), 60)


@unittest.skipUnless(READY, "the PDF packages are not installed")
class NamedForTheBook(Case):                                                   # LIB-96
    def test_a_chapters_name_beside_a_title(self):
        """In large type over each page of one chapter among many, and in the next column a title begins a little lower."""
        p = Sheet(121, size=10, cols=2, edge=60)
        w, h = p.page

        def head(text):
            p.c.setFont(BODY, 22)
            p.c.drawString(40 if p.number % 2 else 380, h - 54, text)
        for n in range(30):
            if 1 < n < 6:
                head("Folk of the Fen")
            if n == 3:
                p.title("Oath of the Weir", 16)
                p.text(p.w.prose(2))
                features(p, (("Sluice Vow", 3), ("Reed Sense", 7)))
                p.next_col()
                p.title("Low Water", 13)
                p.text(f"Starting at 15th level, you learn a new way. {p.w.rule()}")
                p.next_page()
                head("Folk of the Fen")
                features(p, (("Last Lock", 20),))
                p.next_col()
                p.title("Other Water", 13)
                p.text(p.w.prose(3))
            else:
                p.text(p.w.prose(6))
            p.next_page()
        self.assertNotIn("Folk of the Fen", [n for n, _ in subs(read(p.key()))])

    def test_features_of_the_class_in_a_book_of_many(self):
        """The class's own features stand under no name between the subclasses: none is a subclass named for the file."""
        p = sheet(122)
        p.title("Cleric", 26)
        p.text(p.w.prose(2))
        features(p, (("Water Rite", 2), ("Second Rite", 6), ("Third Rite", 8)))
        for n in ("Reeds", "Kilns", "Salt", "Lamps", "Mud"):
            p.title(f"{n} Domain", 20)
            p.text(p.w.prose(2))
            features(p, ((f"{n} Vow", 1), (f"{n} Sense", 6), (f"{n} Lock", 17)))
        got = subs(read(p.key()))
        self.assertEqual(sorted(n for n, _ in got if "Domain" in n), sorted(f"{n} Domain" for n in ("Reeds", "Kilns", "Salt", "Lamps", "Mud")))
        self.assertEqual([n for n, _ in got if "Domain" not in n and n != "Optional Class"], [])

    def test_callings_that_give_something_at_three_levels(self):
        """A chapter of callings anybody may have, each with something at the 1st, 6th and 10th level; and a chapter that names a level once."""
        p = sheet(126)
        p.title("Callings", 22)
        p.text("Everybody has a calling. " + p.w.prose(2))
        p.title("Choosing a Calling", 16)
        p.text("You can choose a calling at 1st level. " + p.w.prose(2))
        for n in ("Miller", "Ferryman", "Salter", "Lamplighter", "Reeve", "Cooper", "Drover", "Tiler"):
            p.title(n, 16)
            p.text(p.w.prose(2))
            for name, level in ((f"{n}'s Eye", 1), (f"{n}'s Hand", 6), (f"{n}'s Due", 10)):
                p.run_in(name, f" At {nth(level)} level, you learn a new way. {p.w.rule()}")
        p.next_page()
        p.title("Changes to the Classes", 22)
        p.text(p.w.prose(2))
        for n in ("Bard", "Cleric", "Druid", "Fighter", "Monk", "Paladin", "Ranger", "Rogue", "Wizard"):
            p.title(n, 14)
            p.text("You are trained with the oar. " + p.w.prose(2))
        p.title("Rowing", 14)
        p.text("At 2nd level, you choose one of these. " + p.w.rule())
        p.title("Reed Cloak", 14)
        p.italic("Wondrous item, rare")
        p.text(p.w.rule())
        found = read(p.key())
        self.assertIn("of features by level", found["say"])
        got = [n for n, _ in subs(found)]
        self.assertNotIn("Callings", got)
        self.assertNotIn("Changes to the Classes", got)

    def test_the_story_stands_under_the_name(self):
        """The list of spells, "Weir Domain Spells", stands nearer to the features than the subclass's own title and its story."""
        p = sheet(124)
        p.title("Cleric", 26)
        p.title("Weir Domain", 16)
        p.text("The weir domain keeps the water. " + p.w.prose(3))
        p.title("Weir Domain Spells", 13)
        p.rows([("Cleric Level", "Spells"), ("1st", "fog cloud, shield"), ("3rd", "blur, web"), ("5th", "haste, fly")], (0, 90))
        p.text("* A new spell of this book.")
        for name, level in (("Sluice Vow", 1), ("Reed Sense", 2), ("Last Lock", 6)):
            p.run_in(name, f" Starting at {nth(level)} level, you learn a new way. {p.w.rule()}")
        got = read(p.key())["files"]["subclasses"]
        self.assertEqual([s["name"] for s in got], ["Weir Domain"])
        self.assertIn("The weir domain keeps the water", " ".join(got[0]["flavor"]["lede"]))

    def test_variants_with_titles_of_their_own(self):
        """The features say "Miller Origin"; under the title "Miller" stand two kinds of it, "Dry Miller" and "Wet Miller", each with its spells."""
        p = sheet(125)
        p.title("Sorcerous Origins", 24)
        p.text(p.w.prose(1))
        p.title("Miller", 16)
        p.text("You were born beside a mill. " + p.w.prose(3))
        for n, (name, level) in enumerate((("Miller's Curse", 1), ("Origin Spells", 1), ("Gaze of the Mill", 6), ("Grist", 14))):
            p.title(name, 13)
            p.italic(f"{nth(level)}-level Miller Origin feature")
            p.text("Once this origin is yours, you learn a new way. " + p.w.rule())
            for kind in ("Dry Miller", "Wet Miller") if n < 2 else ():
                p.title(kind + (" Origin Spells" if n else ""), 11.5)
                p.text(p.w.prose(2))
        got = read(p.key())["files"]["subclasses"]
        self.assertEqual([s["name"] for s in got], ["Miller"])
        self.assertIn("You were born beside a mill", " ".join(got[0]["flavor"]["lede"]))

    def test_a_rule_for_every_subclass(self):                                    # LIB-97
        p = sheet(123)
        p.title("Quarrels of the Schools", 20)
        p.text("The wizard subclasses each keep to one school. " + p.w.prose(3))
        for name, text in (("Reading by Lamp", "What you have from your subclass stays. From 2nd level on, you prepare one more spell, at 2nd level and after."),
                           ("Wider Shelves", "Beginning at 6th level, you regain one spell slot when you cast a spell of your school.")):
            p.title(name, 13)
            p.text(text + " " + p.w.prose(2))
        self.assertEqual(subs(read(p.key())), [])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class EndOfAnEntry(Case):                                                      # LIB-93
    def test_a_thing_in_a_box_ends_with_the_box(self):
        """An adventure whose titles are the small capitals of an old font, small letters in the file, with a box for an item among its rooms."""
        p = Sheet(112, cols=1, size=9, edge=60)
        p.title("The Mill Under the Weir", 26)
        p.text(p.w.prose(2))
        p.title("Adventure Background", 18)
        p.text(p.w.prose(4))
        for n, room in enumerate(("t1. mill room", "t2. grain loft"), 1):
            p.title(room, 13)
            p.text("The characters find the door open. " + p.w.prose(5))
            if n == 1:
                p.y -= 14
                top = p.y
                p.c.saveState()
                p.c.setFillGray(0.88)
                p.c.rect(p.x - 6, top - 86, 510, 92, fill=1, stroke=0)
                p.c.restoreState()
                p.words([("Lantern of Barley", BOLD)], size=11)
                p.italic("Wondrous item, common")
                p.text("While you hold this lantern, it sheds dim light in a 5-foot radius. " + p.w.prose(2))
                p.y = top - 104
                p.text("A successful DC 12 Wisdom (Perception) check finds a loose board. " + p.w.prose(3))
        for t in ("the wheel", "the last sluice"):
            p.title(t, 13)
            p.text("The characters hear water. " + p.w.prose(5))
        got = read(p.key())
        item = one(got, "magic_item", "Lantern of Barley")
        self.assertIn("5-foot radius", item["text"])
        self.assertNotIn("loose board", item["text"])
        self.assertNotIn("find the door", item["text"])

    def test_small_capitals_that_are_small_letters_in_the_file(self):
        p = Sheet(113, cols=1, size=9, edge=60)
        p.title("Mud Oath", 22)
        p.text(p.w.prose(2))
        features(p, (("sluice vow", 3), ("reed sense", 7), ("the last lock", 15)), 14)
        self.assertEqual(subs(read(p.key())), [("Mud Oath", [(3, "Sluice Vow"), (7, "Reed Sense"), (15, "The Last Lock")])])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Said(Case):
    def test_how_much_is_in_no_entry(self):                                      # LIB-95
        p = sheet(114)
        p.title("Tales of the Fen", 24)
        p.text(*(p.w.prose(6) for _ in range(9)))
        p.title("Reed Cloak", 14)
        p.italic("Wondrous item, rare")
        p.text(p.w.rule())
        self.assertRegex(read(p.key())["say"], r"About \d+ percent of the words are in none of these")

    def test_a_block_whose_last_lines_many_pages_have(self):                     # LIB-99
        """Blocks in smaller type end at the foot of the page, and all with the same words but for the numbers."""
        p = Sheet(131, size=10, cols=1, edge=60)
        for n, name in enumerate(("Reed Lurk", "Mud Lurk", "Salt Lurk", "Kiln Lurk")):
            while p.y > 330:
                p.text(p.w.prose(1))
            p.y = 300
            p.title(name, 14)
            p.size, was = 8, p.size
            p.italic("Large beast, unaligned")
            for a, b in (("Armor Class", " 12"), ("Hit Points", " 30 (4d10 + 8)"), ("Speed", " 30 ft.")):
                p.field(a, b)
            p.rows([("STR", "DEX", "CON", "INT", "WIS", "CHA"), ("14 (+2)", "12 (+1)", "14 (+2)", "2 (-4)", "10 (+0)", "5 (-3)")], (0, 40, 80, 120, 160, 200))
            p.field("Senses", " passive Perception 10")
            p.field("Challenge", " 1 (200 XP)")
            p.title("Actions", 11)
            p.y = 72
            for line in ("Claw. Melee Weapon Attack: +4 to hit, reach 5 ft., one target. Hit:", f"{n + 6} (1d{n + 6} + 2) slashing damage, and the target is grappled", f"(escape DC {n + 12}) until the lurk lets it go."):
                p.c.setFont(BODY, 8)
                p.c.drawString(p.x, p.y, line)
                p.y -= 10
            p.size = was
            p.next_page()
            p.text(*(p.w.prose(4) for _ in range(6)))
            p.next_page()
            p.text(*(p.w.prose(4) for _ in range(5)))
            p.next_page()
        got = read(p.key())
        for name in ("Reed Lurk", "Mud Lurk", "Salt Lurk", "Kiln Lurk"):
            self.assertIn("until the lurk lets it go", " ".join(one(got, "monster", name)["text"].split()), name)

    def test_a_column_that_runs_off_the_paper(self):                            # LIB-89
        """A page saved from a browser has a column too many, and only the first letters of its lines are in the file."""
        import pdf_layout
        line = lambda t, col, x0, x1, grid=None: SimpleNamespace(text=t, col=col, x0=x0, x1=x1, size=9, grid=grid, note=False)        # noqa: E731
        text = [line("The amber anvil keeps the crooked oar.", 0, 60, 280) for _ in range(30)]
        words = ("Mud", "At 15", "you le", "way of", "the fe", "each", "Wat", "At 18", "no on", "may p", "when", "you st", "Sal")
        cut = [line(t, 1, 580, 600) for t in words]
        self.assertTrue(pdf_layout._cut_column(text + cut, 612))
        self.assertTrue(all(x.note == "cut" for x in cut) and not any(x.note for x in text))
        for other in ([line("The brittle barrel folds the oar.", 1, 330, 600) for _ in range(30)], [line(str(n), 1, 580, 600) for n in range(20)], cut[:5]):
            for x in other:
                x.note = False
            self.assertFalse(pdf_layout._cut_column(text + other, 612))

    def test_actions_that_a_program_misread(self):                              # LIB-98
        """The small capitals of "Actions" come out of a scan as "Aclious": it is told by the attacks right under it."""
        import pdf_layout
        line = lambda t: SimpleNamespace(text=t, runs=[(t, False, False)], cells=[(t, 50, 90)], x0=50, x1=90, bold=False, italic=False)        # noqa: E731
        for word, below, want in (("Aclious", "Multlattack. The reed lurk makes two Claw attacks.", "Actions"), ("AcI lnS", "Claw. Melee Weapon Attack: +5 to hit, reach 5 ft.", "Actions"),
                                  ("Across", "Claw. Melee Weapon Attack: +5 to hit", "Across"), ("Acllons", "The mill stands empty.", "Acllons")):
            two = [line(word), line(below)]
            pdf_layout._mend(two)
            self.assertEqual(two[0].text, want)

    def test_first_letters_that_are_drawings(self):                             # LIB-90
        """The large first letter of each people's story is a picture: the file has "eeds grow ..." and no letter."""
        p = sheet(117)
        p.title("Races", 26)
        for name, story in (("Hollow Folk", "ollow folk live along the weir."), ("Mill Folk", "ill folk grind barley.")):
            p.title(name, 20)
            p.text(story + " " + p.w.prose(3))
            p.title(f"{name} Traits", 14)
            for a, b in (("Ability Score Increase", " Your Wisdom score increases by 2."), ("Age", " They live for 90 years."), ("Size", " Your size is Medium."),
                         ("Speed", " Your base walking speed is 30 feet."), ("Languages", " You can speak Common.")):
                p.run_in(a, b)
        got = read(p.key())
        self.assertEqual(names(got, "species"), ["Hollow Folk", "Mill Folk"])
        self.assertIn("2 texts begin without their first letter", got["say"])

    def test_a_name_set_again_beside_its_picture_with_a_slip(self):             # LIB-62
        p = sheet(122)
        p.title("Magic Items", 22)
        p.text(p.w.prose(3))
        for name, beside in (("Lantern of Marsh Light", "LANTREN OF MARSH LIGHT"), ("Ladle of the Weir", None)):
            p.title(name, 15)
            p.italic("Wondrous item, rare (requires attunement)")
            p.text(p.w.rule())
            if beside:
                p.y -= 30
                p.words([(beside, BOLD)], size=6.5)
                p.y -= 20
        self.assertNotIn("LANTREN", one(read(p.key()), "magic_item", "Lantern of Marsh Light")["text"])

    def test_a_first_letter_that_stands_apart(self):                            # LIB-87
        p = sheet(121)
        p.title("M arsh Goods", 22)
        p.text("What a marsh gives is sold at the weir. Marsh goods are cheap. " + p.w.prose(3))
        for name in ("Cloak of the M arsh", "Plan B for Eels"):
            p.title(name, 15)
            p.italic("Wondrous item, rare (requires attunement)")
            p.text(p.w.rule())
        self.assertEqual(names(read(p.key()), "magic_item"), ["Cloak of the Marsh", "Plan B for Eels"])

    def test_a_name_that_was_misread(self):
        import split_pdf
        for name in ("Rcd Lntrn", "R~ed Cloak", "ReeD CloAk", "|| *"):
            self.assertTrue(split_pdf._unreadable(name), name)
        for name in ("Reed Cloak", "+1 Sling", "Tam McSedge", "Oath of the Weir", "Ghoul", "Ale-Wife's Cup"):
            self.assertFalse(split_pdf._unreadable(name), name)


@unittest.skipUnless(READY, "the PDF packages are not installed")
class SpellLists(Case):                                                        # LIB-58
    def test_each_name_on_a_line_of_its_own(self):
        """The names stand in columns, a little larger than the running text, each on a line, with a mark for the book it is in."""
        p = sheet(115, cols=2, size=9)
        p.title("Reed Warden", 24)
        p.text(p.w.prose(2))
        p.title("Class Features", 16)
        p.text("As a reed warden, you gain the following class features.")
        for a, b in (("Hit Dice:", "1d10 per reed warden level"), ("Saving Throws:", "Wisdom, Charisma"), ("Skills:", "Choose two from Insight and Religion")):
            p.field(a, b)
        features(p, (("Sluice Vow", 1), ("Reed Sense", 2), ("Last Lock", 5)))
        p.text(*(p.w.prose(5) for _ in range(6)))
        p.next_page()
        p.title("Spell List", 20)
        p.text("A reed warden has access to the following spells.")
        names_ = {1: ("Mud Step", "Lantern Bolt", "Shield from Rain and Hail", "Reed Whisper*", "Still Water"), 2: ("Fog Bell", "Stone Oar*", "Kiln Breath", "Sudden Tide"), 3: ("Weir Gate", "Long Night", "Salt Wind")}
        for level, mine in names_.items():
            p.title(f"{nth(level)} Level", 13)
            for x in mine:
                p.words([(x, BODY)], size=10)
        got = read(p.key())["files"]["class"][0]
        self.assertEqual(got["record"].get("spellList"), {str(k): [x.strip("*") for x in v] for k, v in names_.items()})

    def test_a_list_that_cannot_be_read_is_said(self):
        p = sheet(116, size=9)
        p.title("Reed Warden", 24)
        p.text(p.w.prose(2))
        p.title("Class Features", 16)
        p.text("As a reed warden, you gain the following class features.")
        for a, b in (("Hit Dice:", "1d10 per reed warden level"), ("Saving Throws:", "Wisdom, Charisma"), ("Skills:", "Choose two from Insight and Religion")):
            p.field(a, b)
        features(p, (("Sluice Vow", 1), ("Reed Sense", 2), ("Last Lock", 5)))
        p.title("Spell List", 20)
        for level in (1, 2):
            p.title(f"{nth(level)} Level", 13)
            p.text(p.w.prose(3))
        got = read(p.key())
        self.assertNotIn("spellList", got["files"]["class"][0]["record"])
        self.assertIn("The spell list of the Reed Warden", got["say"])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class NoWares(Case):                                                           # LIB-77
    def test_fines_tolls_and_bounties(self):
        p = sheet(101)
        p.title("The Quay", 24)
        p.text(p.w.prose(3))
        p.title("Ferry Tolls", 14)
        p.rows([("d8", "Destination", "Price"), ("1", "The Old Mill", "2 gp"), ("2", "The Far Bank", "3 gp"), ("3", "The Kiln Yard", "1 gp")], (0, 60, 200))
        p.title("Bounties", 14)
        p.rows([("Wanted", "Crime", "Price"), ("Sedge Marrow", "arson", "200 gp"), ("Old Tam", "theft", "30 gp"), ("Reed Wil", "forgery", "50 gp")], (0, 120, 200))
        p.title("Fines", 14)
        p.text("- Loud Singing (5 gp) at night", "- Mooring Without Leave (2 gp) on the quay", "- Striking a Warden (50 gp) or a clerk", "- Unlit Lantern (1 gp) after dusk")
        self.assertEqual(names(read(p.key()), "equipment"), [])

    def test_a_row_of_the_table_is_not_its_heading(self):                        # LIB-88
        """A list of armour whose heading is lost: its first line is a ware, with a price in it."""
        p = sheet(103, cols=1)
        p.title("Wares of the Weir", 20)
        p.text(*(p.w.prose(4) for _ in range(4)))
        p.title("Armor of the Fen", 16)
        p.rows([("Reed Coat", "5 gp", "11 + Dex modifier", "8 lb."), ("Mud Shirt", "10 gp", "12 + Dex modifier", "10 lb."), ("Shell Vest", "50 gp", "14 + Dex modifier (max 2)", "20 lb."),
                ("Kiln Plate", "400 gp", "18", "60 lb.")], (0, 110, 190, 380), label_rows=0)
        p.text(*(p.w.prose(4) for _ in range(3)))
        found = one(read(p.key()), "equipment", "Armor of the Fen")
        goods = found["record"]["goods"]
        self.assertRegex(found["text"], r"^\W*\n")          # and the printed table has an empty heading
        self.assertEqual([(g["name"], g["cost"]) for g in goods], [("Reed Coat", "5 gp"), ("Mud Shirt", "10 gp"), ("Shell Vest", "50 gp"), ("Kiln Plate", "400 gp")])


    def test_a_list_that_goes_on_overleaf(self):                                # LIB-93
        p = sheet(104, cols=1)
        head = ("Item", "Cost", "Weight")
        for n, wares in enumerate((("Reed Pump", "Mud Rake", "Salt Sieve"), ("Kiln Tongs", "Slate Saw", "Weir Hook"))):
            p.text(*(p.w.prose(4) for _ in range(4)))
            p.title("Tools of the Weir" + (", Continued" if n else ""), 14)
            p.rows([head, *((w, f"{i + 2} gp", f"{i + 1} lb.") for i, w in enumerate(wares))], (0, 160, 260))
            p.text(p.w.prose(4))
            p.next_page()
        got = read(p.key())
        self.assertEqual(names(got, "equipment"), ["Tools of the Weir"])
        self.assertEqual(len(one(got, "equipment", "Tools of the Weir")["record"]["goods"]), 6)


@unittest.skipUnless(READY, "the PDF packages are not installed")
class NoRules(Case):                                                           # LIB-76
    def rule(self, title, text, seed):
        p = sheet(seed)
        p.title("Along the Weir", 24)
        p.text(p.w.prose(3))
        p.title(title, 14)
        p.text(text)
        p.text(p.w.prose(3))
        p.title("The Old Kiln", 14)
        p.text(p.w.prose(3))
        return names(read(p.key()), "rule")

    def test_a_tale_under_the_name_of_a_rule(self):
        self.assertEqual(self.rule("The Hunting", "Every hour the players in the tavern roll 1d6 and pay 5 gp to the winner. The old lord takes no damage and the hunting party feasts.", 21), [])
        self.assertEqual(self.rule("Wounded", "A wounded creature lies by the kiln with 3 hit points left. It asks the characters for water.", 24), [])

    def test_a_rule_all_the_same(self):
        self.assertEqual(self.rule("Travel Pace", "A party that moves at a slow pace covers 18 miles each day. A creature that marches more than 8 hours makes a DC 10 Constitution saving throw or gains one level of exhaustion.", 23),
                         ["Travel Pace"])
        self.assertEqual(self.rule("Frozen", "A frozen creature's speed is halved, and it has disadvantage on Dexterity saving throws.", 25), ["Frozen"])
        self.assertEqual(self.rule("Multiclassing beyond Level 20", "A character that takes a second class so late gains less. At level 22, you raise one of your ability scores. At level 26, you gain a feat.", 26), ["Multiclassing beyond Level 20"])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class NoFolk(Case):                                                            # LIB-75
    def test_a_line_of_a_block_is_no_background(self):
        p = sheet(119)
        p.title("Backgrounds and Customers", 26)
        p.text(p.w.prose(3))
        for name, hp in (("Tam Sedge", 9), ("Old Barley", 12)):
            p.title(name, 18)
            p.text("Armor Class 11")
            p.title(f"Hit Points {hp}", 11)
            for a, b in (("Skills.", " Nature +4, Athletics +5"), ("Languages.", " Common"), ("Feature.", " Counts every seed.")):
                p.run_in(a, b)
            p.text(p.w.prose(2))
        self.assertEqual(names(read(p.key()), "background"), [])

    def test_a_blessing_that_raises_a_score_is_no_people(self):
        p = sheet(104)
        p.title("Blessings of the Weir", 24)
        p.text(p.w.prose(3))
        for t in ("Mark of the Reed", "Mark of the Kiln"):
            p.title(t, 14)
            p.run_in("Ability Score Increase", "Your Wisdom score increases by 1.")
            p.run_in("Reed Lungs", "You can hold your breath for an hour.")
        self.assertEqual(names(read(p.key()), "species"), [])

    def test_a_lineage_in_a_chapter_of_them(self):
        p = sheet(105)
        p.title("New Lineages", 24)
        p.text(p.w.prose(3))
        for t in ("Marsh Elf", "Kiln Dwarf"):
            p.title(t, 14)
            p.run_in("Ability Score Increase", "Your Wisdom score increases by 1.")
            p.run_in("Reed Lungs", "You can hold your breath for an hour.")
        self.assertEqual(names(read(p.key()), "species"), ["Marsh Elf", "Kiln Dwarf"])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class NoCreature(Case):                                                        # LIB-69
    def test_a_gate_with_a_head_for_what_it_does(self):
        p = sheet(106)
        p.title("Traps", 24)
        p.text(p.w.prose(3))
        p.title("Iron Gate", 14)
        p.text("Armor Class 19", "Hit Points 40", "Damage Threshold 10", "Speed 0 ft.")
        p.text(p.w.prose(2))
        p.title("Actions", 12)
        p.text("The gate falls. Anyone can push it: DC 15, +4 to hit with a ram.")
        self.assertEqual(names(read(p.key()), "monster"), [])


if __name__ == "__main__":
    unittest.main()
