"""How the pages of D&D books are set, whoever made them: what stands outside the text, names in small capitals,
titles no larger than the text, letters without a shape or without a code, and what a book is taken for.

LIB-61, 62, 67, 70 to 74, 79, 80, 82 and 84 of docs/ACTION-PLAN-LIBRARY.md. Every page here is invented; only the layout is that of real ones."""
from __future__ import annotations

import json
import unittest

from tests.test_pdf_classes import read
import extras

if not extras.missing(extras.WRITE_PDF):
    from reportlab.pdfbase.pdfmetrics import stringWidth

    from tests.pdf_kinds import Sheet, Words, item, manner, spell
    from tests.pdfs import BODY, BOLD, BOTH, ITALIC, SANS, SANS_BOLD, Press
    from tests.test_pdf_pages import lay


def flat(files, kind):
    return {x["title"]: x["text"] for x in files.get(kind, [])}


def block(p, name, title=None):
    """A creature as the web makers set it. `title(p, text)` sets the bar "Actions"."""
    p.room(330)
    p.head(name, 14)
    p.words([("Medium construct, unaligned", ITALIC)])
    for label, text in (("Armor Class", "12"), ("Hit Points", "22 (4d8 + 4)"), ("Speed", "30 ft.")):
        p.words([(label, BOLD), (text, p.font)])
    p.line = [("STR", 0), ("DEX", 40), ("CON", 80), ("INT", 120), ("WIS", 160), ("CHA", 200)]
    for row, font in ((p.line, BOLD), ([(x, at) for x, (_, at) in zip(("12 (+1)", "10 (+0)", "13 (+1)", "3 (-4)", "8 (-1)", "5 (-3)"), p.line)], p.font)):
        p.y -= p.size * 1.3
        p.c.setFont(font, p.size)
        for text, at in row:
            p.c.drawString(p.x + at, p.y, text)
    for label, text in (("Senses", "passive Perception 9"), ("Languages", "-"), ("Challenge", "1 (200 XP)")):
        p.words([(label, BOLD), (text, p.font)])
    p.y -= 6
    p.words([("Warm Clay.", BOTH), ("The lamp sheds dim light within 5 feet of it.", p.font)])
    p.y -= 6
    (title or (lambda q, t: q.head(t, 12)))(p, "Actions")
    p.words([("Slam.", BOTH), ("Melee Weapon Attack: +3 to hit, reach 5 ft., one target. Hit: 4 (1d6 + 1) bludgeoning damage.", p.font)])


@unittest.skipIf(extras.missing(extras.WRITE_PDF), "needs reportlab")
class Letters(unittest.TestCase):
    def test_a_bar_in_small_capitals_whose_first_letter_is_tall(self):
        """The first letter is near twice as large as the text, and no larger beside the others than a capital is: no chapter begins here (LIB-61)."""
        def bar(p, text):
            p.y -= 18
            at = p.x
            for n, ch in enumerate(text.upper()):
                size = 16.4 if n == 0 else 11.2
                p.c.setFont(BOLD, size)
                p.c.drawString(at, p.y, ch)
                at += stringWidth(ch, BOLD, size)
        p = Press(size=9, cols=2)
        for name in ("Kiln Warden", "Lamp Keeper", "Ferry Post"):
            block(p, name, bar)
        _, files = read(p.done())
        self.assertEqual({x["title"]: len(x["record"]["actions"]) for x in files["monster"]}, {"Kiln Warden": 1, "Lamp Keeper": 1, "Ferry Post": 1})

    def test_signs_without_a_shape_are_no_letters(self):
        """A word joiner behind a capital changes no word."""
        p = Press(size=9, cols=2)
        for name in ("Kiln Warden", "Lamp Keeper", "Ferry Post"):
            block(p, name)
        _, files = read(manner(p.done(), {BOLD: ("Lantern-Bold", {"A": "A\u2060", "L": "\u200dL"})}))
        self.assertEqual({x["title"]: len(x["record"]["actions"]) for x in files["monster"]}, {"Kiln Warden": 1, "Lamp Keeper": 1, "Ferry Post": 1})

    def test_a_shape_that_is_said_to_be_nothing_is_a_letter_nobody_can_tell(self):
        """The file says "no sign" for the two letters drawn as one. It is as wide as a letter, so it is not left out in silence."""
        p = Sheet(ligatures=True)
        p.head("The Lamp Trade", 16)
        p.para("The first lamp burns with fire until you find the fifth. A final lamp burns five days, and the fire has no end. Nobody finds the first one.")
        _, files = read(manner(p.done(), {BODY: ("ABCDEF+Lantern", {"\u00ae": "\x00"})}))
        text = json.dumps(files["unclassified"], ensure_ascii=False)
        self.assertIn("first lamp burns with fire until you find the fifth", text)

    def test_a_stamp_without_any_letter_is_not_counted_with_the_text(self):
        """A line at the foot of each page whose font tells no letter at all: the text of the page is whole, and nothing is said to be missing in it."""
        w, p = Words(4), Press()
        for n in range(4):
            if n:
                p.next_page()
            p.head("The Lamp Trade", 16)
            p.para(w.prose(6))
            p.c.setFont(ITALIC, 12)
            p.c.drawString(50, 16, "Sold to nobody at all by the ferry")
        rep, _ = read(manner(p.done(), {ITALIC: ("ABCDEF+Stamp", {x: "\x00" for x in "Soldtnbyaer hf"})}))
        self.assertNotIn("could not be told", rep["say"])

    def test_the_book_s_own_words_tell_a_rare_shape(self):
        """In bold there is one word with the shape, too few to prove it. In plain letters the book has the same word in full."""
        p = Press()
        p.head("The Lamp Trade", 16, font=SANS)
        p.para("A kilnfisher mends the lamp. Another kilnfisher sells it.")
        p.words([("Old Kiln\u00aesher.", BOLD), ("He has gone away.", p.font)])
        _, files = read(manner(p.done(), {BOLD: ("Lantern-Bold", {"\u00ae": "\ue0a7"})}))
        self.assertIn("Old Kilnfisher", json.dumps(files["unclassified"], ensure_ascii=False))

    def test_a_space_that_takes_no_room_behind_joined_letters(self):
        p = Press()
        p.head("The Lamp Trade", 16)
        for words in (("The ", "\u00ae", "re in the lamp takes long."), ("It is dif", "\u00ae", "cult to mend.")):
            p.y -= 14
            at = p.x
            p.c.setFont(BODY, 10)
            for t in words:
                p.c.drawString(at, p.y, t)
                at += stringWidth(t, BODY, 10)
                if t == "\u00ae":
                    p.c.drawString(at - 2.6, p.y, " ")
        _, files = read(manner(p.done(), {BODY: ("ABCDEF+Lantern", {"\u00ae": "\ufb01"})}))
        text = json.dumps(files["unclassified"], ensure_ascii=False)
        self.assertIn("The fire in the lamp", text)
        self.assertIn("difficult to mend", text)

    def test_the_small_noise_of_a_file_s_numbers_is_no_air_between_letters(self):
        """No sign for the space, words a fifth of the size apart, and each letter a thousandth of a point from the next (LIB-82)."""
        p = Press()
        p.head("Lamp", 16)
        for line in ("The basket of the old ferry holds a lamp", "and a kettle that sings by night until it", "is lifted from the water by both handles."):
            p.y -= 14
            at = p.x
            p.c.setFont(BODY, 10)
            for word in line.split():
                for ch in word:
                    p.c.drawString(at, p.y, ch)
                    at += stringWidth(ch, BODY, 10) + 0.004
                at += 1.9
        _, files = read(p.done())
        self.assertIn("The basket of the old ferry holds a lamp and a kettle", json.dumps(files["unclassified"]))

    def test_capitals_typed_into_small_capitals(self):
        """"KilN WArDeN": some letters are typed large in a face that shows all of them as capitals (LIB-71)."""
        p = Press(size=9, cols=2)
        for name in ("KilN WArDeN", "the lAmp Keeper", "FerrY Post of the DArK"):
            block(p, name)
        _, files = read(p.done())
        self.assertEqual(sorted(x["title"] for x in files["monster"]), ["Ferry Post of the Dark", "Kiln Warden", "The Lamp Keeper"])

    def test_one_name_with_a_capital_inside_stays(self):
        p = Press(size=9, cols=2)
        for name in ("Kiln Warden", "Old McFerry", "Lamp Keeper", "Ferry Post", "Reed Cutter"):
            block(p, name)
        _, files = read(p.done())
        self.assertIn("Old McFerry", [x["title"] for x in files["monster"]])

    def test_a_word_cut_in_a_cell_is_made_whole(self):
        p = Sheet()
        p.head("The Lamp Trade", 16)
        p.para("The lamps of the old ferry are lightweight. A lightweight lamp swings.")
        p.rows([("Lamp", "What it is"), ("Reed", "a light- weight thing of the 2nd- and 3rd-level halls"), ("Clay", "a heavy one")], (0, 100))
        _, files = read(p.key()["data"])
        text = json.dumps(files["unclassified"])
        self.assertIn("a lightweight thing of the 2nd- and 3rd-level halls", text)


@unittest.skipIf(extras.missing(extras.WRITE_PDF), "needs reportlab")
class Edges(unittest.TestCase):
    """LIB-62: what is the page's own is no text of the entry above it."""

    THINGS = ("Hook of the Sluice", "Lantern of Reeds", "Kettle of the Ferry", "Barrel of Night", "Anvil of Salt")

    def pages(self, foot, column=False):
        p = Sheet(cols=2 if column else 1, seed=5)
        for n, name in enumerate(self.THINGS):
            if n:
                p.next_page()
            for x in (name, f"{name} the Second"):
                item(p, x, "Wondrous item", "rare")
            foot(p, n, name)
        return read(p.key()["data"])[1]

    def test_the_name_of_the_page_s_thing_at_its_foot(self):
        """In the size of the text, with the number of the page, and other words on each page."""
        def foot(p, n, name):
            p.c.setFont(BODY, 10)
            p.c.drawString(300, 30, f"{name} {n + 11}")
        got = flat(self.pages(foot), "magic_item")
        self.assertEqual(len(got), 10)
        for name, text in got.items():
            self.assertRegex(text, r"[a-z]\.$", name)

    def test_a_number_on_the_outer_edge(self):
        def foot(p, n, name):
            p.c.setFont(BODY, 10)
            p.c.drawString(20 if n % 2 else 585, 110, str(n + 11))
        for name, text in flat(self.pages(foot), "magic_item").items():
            self.assertRegex(text, r"[a-z]\.$", name)

    def test_the_name_beside_the_picture(self):
        """At another height on each page, with nothing under it."""
        def foot(p, n, name):
            p.c.setFont(BODY, 10)
            p.c.drawString(200, 300 - 21 * n, name)
        got = flat(self.pages(foot), "magic_item")
        self.assertEqual(len(got), 10)
        for name, text in got.items():
            self.assertRegex(text, r"[a-z]\.$", name)

    def test_names_in_small_type_beside_the_pictures_of_the_next_page(self):
        """Set over two lines, with a bonus of their own, or one under the other."""
        def foot(p, n, name):
            p.c.setFont(BODY, 6.5)
            following = self.THINGS[(n + 1) % 5] if n < 4 else name
            for y, text in ((330, name.rsplit(" ", 1)[0]), (320, name.rsplit(" ", 1)[1] + ", +2"), (308, following)):
                p.c.drawString(200 + 20 * n, y - 13 * n, text)
        got = flat(self.pages(foot), "magic_item")
        self.assertEqual(len(got), 10)
        for name, text in got.items():
            self.assertRegex(text, r"[a-z]\.$", name)

    def test_the_last_line_of_a_column_stays(self):
        """Text that ends at the same height on every page is text."""
        w, p = Words(4), Press(cols=1, page=(612, 792))
        ends = []
        for n in range(6):
            if n:
                p.next_page()
            p.head(self.THINGS[n % 5] + " " * n, 14)
            while p.y > 80:
                p.words([(w.line(), BODY)])
            ends.append(w.line().split(",")[0].rstrip(".") + ".")
            p.y = 56 + 12
            p.words([(ends[-1], BODY)])
        text = json.dumps(read(p.done())[1], ensure_ascii=False)
        for x in ends:
            self.assertIn(x.split()[-3], text)
            self.assertIn(x[-40:], " ".join(text.replace("\\n", " ").split()))


@unittest.skipIf(extras.missing(extras.WRITE_PDF), "needs reportlab")
class Titles(unittest.TestCase):
    def test_the_scrolls_in_a_list_are_no_subclass(self):
        """"Spell scroll (3rd level)" names the level of a spell."""
        import split_pdf
        of = lambda *names: {"features": [{"name": n} for n in names]}         # noqa: E731
        self.assertTrue(split_pdf._of_scrolls(of("Spell scroll (1st level)", "Spell scroll (2nd level) Scroll", "Reed Lamp")))
        self.assertFalse(split_pdf._of_scrolls(of("Lamp Bearer", "Ferry Step", "Potion of the Kiln")))

    def test_one_small_title_under_one_chapter_names_no_thing(self):
        """Three things with one name, two of them right under the chapter: the chapter's title is not their name."""
        w, p = Words(5), Press(size=10, seed=3)
        for chapter in ("Descriptions", "Descriptions", "More"):
            p.head(chapter, 26)
            p.head("Wooden Hand", 14)
            p.words([("Wondrous item, common", ITALIC)])
            p.para(w.rule())
        self.assertIn("Wooden Hand", [x["title"] for x in read(p.done())[1]["magic_item"]])

    def test_a_name_of_the_text_s_size_over_an_item_s_line(self):
        """The line under it proves it (LIB-70). The line itself is bold in one book and plain in another."""
        for name_font, line_font in ((SANS_BOLD, SANS), (SANS, BOLD), (SANS, ITALIC)):
            p = Press(size=10, seed=3)
            p.head("Magic Items", 18)
            w = Words(3)
            for name in ("Hook of the Sluice", "Lantern of Reeds", "Kettle of the Ferry"):
                p.y -= 12
                p.words([(name, name_font)])
                p.words([("Wondrous Item (Lamp), Rare (Requires Attunement)", line_font)], size=10 if line_font == BOLD else 9)
                p.y -= 4
                p.words([(f"While you hold the lamp, you hear the {w.thing()}. {w.line()}", SANS)])
            got = flat(read(p.done())[1], "magic_item")
            self.assertEqual(sorted(got), ["Hook of the Sluice", "Kettle of the Ferry", "Lantern of Reeds"], (name_font, line_font))

    def test_the_same_small_title_over_the_line_of_every_thing(self):
        """"Statistics" is no thing's name, and neither is "Dormant Form": the larger title above them is."""
        w = Words(5)
        p = Press(size=10, seed=3)
        p.head("Magic Items", 26)
        for name in ("Hook of the Sluice", "Lantern of Reeds", "Kettle of the Ferry"):
            p.head(name, 18)
            p.para(w.prose(2))
            for title, rarity in (("Dormant Form", "rare"), ("Awakened Form", "very rare")) if name[0] != "K" else ():
                p.head(title, 12)
                p.words([(f"Wondrous item, {rarity} (requires attunement)", ITALIC)])
                p.para(w.rule())
        for name in ("Barrel of Night", "Anvil of Salt", "Ladder of Smoke"):
            p.head(name, 18)
            p.head("History", 12)
            p.para(w.prose(2))
            p.head("Statistics", 12)
            p.words([("Wondrous item, rare (requires attunement)", ITALIC)])
            p.para(w.rule())
        got = flat(read(p.done())[1], "magic_item")
        self.assertEqual(sorted(x for x in got if x[0] in "BALS" and "Form" not in x), ["Anvil of Salt", "Barrel of Night", "Ladder of Smoke"])

    def test_the_forms_of_one_thing_are_its_steps(self):
        w = Words(5)
        p = Press(size=10, seed=3)
        p.head("Magic Items", 26)
        for name in ("Hook of the Sluice", "Lantern of Reeds", "Kettle of the Ferry"):
            p.head(name, 18)
            p.para(w.prose(2))
            for title, rarity in (("Dormant Form", "rare"), ("Awakened Form", "very rare"), ("Lofty Form", "legendary")):      # the last is the maker's own word
                p.head(title, 12)
                p.words([(f"Wondrous item, {rarity} (requires attunement)", ITALIC)])
                p.para(w.rule())
        got = {x["title"]: [s["rarity"] for s in x["record"].get("steps", [])] for x in read(p.done())[1]["magic_item"]}
        self.assertEqual(got, {n: ["Rare", "Very Rare", "Legendary"] for n in ("Hook of the Sluice", "Lantern of Reeds", "Kettle of the Ferry")})

    def test_new_actions_of_each_creature_are_no_rules_of_the_book(self):
        p = Press(size=10, seed=3)
        p.head("Changed Creatures", 26)
        for name in ("Kiln Touched", "Reed Touched", "Ferry Touched"):
            p.head(name, 18)
            p.para("A creature of the lamp has other actions, and its speed is ten feet more.")
            p.head("New Actions", 12)
            p.para(f"{name} Breath. Each creature within 10 feet must make a DC 13 Dexterity saving throw, or it takes 7 (2d6) fire damage.")
        self.assertNotIn("rule", read(p.done())[1])

    def test_a_new_condition_beside_each_creature_that_brings_it(self):
        """The same words three times are one rule of the book, printed where it is needed."""
        p = Press(size=10, seed=3)
        p.head("Changed Creatures", 26)
        for name in ("Kiln Touched", "Reed Touched", "Ferry Touched"):
            p.head(name, 18)
            p.para("A creature of the lamp has other actions, and its speed is ten feet more.")
            p.head("New Condition: Lamplit", 12)
            p.para("A lamplit creature has disadvantage on ability checks and cannot take reactions.")
        rules = read(p.done())[1]["rule"]
        self.assertEqual([r["title"] for r in rules], ["New Condition: Lamplit"])

    def test_the_end_of_a_sentence_over_such_a_line_is_no_title(self):
        p = Press(size=10, seed=3)
        p.head("Magic Items", 18)
        p.para("In the tables each thing is written with its kind and with how rare it is, so that you find it at once, and each has a line like this under its name. "
               "The keeper of the ferry has written all of them down")
        p.words([("Wondrous item, rare", ITALIC)])
        p.para("That is all there is to say of the line.")
        self.assertEqual(flat(read(p.done())[1], "magic_item"), {})

    def test_a_saying_in_larger_type_is_no_row_of_titles(self):
        """Under the facts of each spell stands what somebody said of it, as large as the names (LIB-73)."""
        p = Sheet(seed=9, size=9)
        for name in ("Reed Whisper", "Lamp Tide", "Kiln Door"):
            with p.entry("spell", name):
                p.title(name, 12)
                p.italic("2nd-level", "evocation")
                for label, text in (("Casting Time:", "1 action"), ("Range:", "60 feet"), ("Components:", "V, S"), ("Duration:", "1 minute")):
                    p.field(label, text)
                p.y -= 4
                p.words([("The old ferry goes over the river by night and Nobody who stands at the bank has seen the lamp that it carries, or the hand that "
                          "Holds it. I asked the keeper of the kiln, and he told me nothing.", SANS)], size=12)
                p.y -= 4
                p.text("Choose one creature that you can see. It takes 3d8 cold damage, and the lamp goes out.")
        got = flat(read(p.key()["data"])[1], "spell")
        self.assertEqual(sorted(got), ["Kiln Door", "Lamp Tide", "Reed Whisper"])
        for text in got.values():
            self.assertIn("It takes 3d8 cold damage", text)
            self.assertIn("The old ferry goes over the river", text)

    def test_what_stands_behind_the_school_of_a_spell(self):
        """"for" whom it is, by what it was inspired (LIB-74)."""
        p = Press(seed=2)
        for name, line in (("Reed Whisper", "4th level evocation for Wizard, Reedcaller, The Kiln & The Lampwright"), ("Lamp Tide", "2nd-level conjuration, inspired by an Old Song"),
                           ("Kiln Door", "1st Level Transmutation/Lampcraft"), ("Night Kettle", "evocation cantrip, inspired by the Ferry Tales")):
            p.head(name, 13)
            p.words([(line, ITALIC)])
            for label, text in (("Casting Time:", "1 action"), ("Range:", "60 feet"), ("Components:", "V, S"), ("Duration:", "1 minute")):
                p.words([(label, BOLD), (text, p.font)])
            p.para("Choose one creature that you can see. It takes 3d8 cold damage, and the lamp goes out.")
        files = read(p.done())[1]
        spells = {x["title"]: x["record"] for x in files.get("spell", [])}
        self.assertEqual({k: (v["level"], v["school"].lower()) for k, v in spells.items()},
                         {"Reed Whisper": (4, "evocation"), "Lamp Tide": (2, "conjuration"), "Kiln Door": (1, "transmutation"), "Night Kettle": (0, "evocation")})
        self.assertIn("Wizard", json.dumps(spells["Reed Whisper"]["classes"]))
        self.assertIn("inspired by an Old Song", json.dumps(files))


@unittest.skipIf(extras.missing(extras.WRITE_PDF), "needs reportlab")
class WhatItIs(unittest.TestCase):
    def test_a_catalogue_with_chapters_and_hooks_is_no_adventure(self):
        """Creatures and items, each with a story and hooks (LIB-67)."""
        p = Press(size=9, cols=2, title="Things of the Ferry")
        w = Words(8)
        p.head("Chapter 1: The Folk of the Kiln", 20)
        p.head("Adventure Hooks", 14)
        p.para("The characters hear of the kiln. " + w.prose(3))
        for name in ("Kiln Warden", "Lamp Keeper", "Ferry Post", "Reed Cutter"):
            block(p, name)
            p.para(w.prose(2))
        p.head("Chapter 2: Things", 20)
        for name in ("Hook of the Sluice", "Lantern of Reeds", "Kettle of the Ferry", "Barrel of Night"):
            p.head(name, 13)
            p.words([("Wondrous item, rare", ITALIC)])
            p.para(w.rule())
        p.head("Chapter 3: Feats", 20)
        for name in ("Steady Hand", "Long Practice"):
            p.head(name, 13)
            p.words([("Prerequisite: Dexterity 13 or higher", ITALIC)])
            p.para("You have learned from the ferry. You gain the following benefits:")
            p.para("- Increase your Dexterity score by 1, to a maximum of 20.")
            p.para("- " + w.rule())
        rep, files = read(p.done())
        self.assertNotIn("adventure", rep)
        self.assertEqual(sorted(flat(files, "feat")), ["Long Practice", "Steady Hand"])
        self.assertEqual((len(files["monster"]), len(files["magic_item"])), (4, 4))

    def test_the_feats_at_the_end_of_an_adventure(self):
        """An adventure stays one, and what it holds for the players is found all the same."""
        p = Press(size=9, title="The Lamp Under the Ferry")
        w = Words(8)
        p.head("The Lamp Under the Ferry", 24)
        p.para("An adventure for four characters of 3rd level.")
        p.head("Adventure Background", 16)
        p.para("The characters come to the ferry. " + w.prose(3))
        for n in range(1, 8):
            p.head(f"{n}. The {w.thing()} Room".title(), 13)
            p.para("When the characters enter, the party sees a lamp. The characters can open the door. " + w.prose(2))
        block(p, "Kiln Warden")
        p.head("Appendix: Feats", 16)
        for name in ("Steady Hand", "Long Practice"):
            p.head(name, 13)
            p.words([("Prerequisite: Dexterity 13 or higher", ITALIC)])
            p.para("You have learned from the ferry. You gain the following benefits:")
            p.para("- Increase your Dexterity score by 1, to a maximum of 20.")
            p.para("- " + w.rule())
        rep, files = read(p.done())
        self.assertIn("adventure", rep)
        self.assertEqual(sorted(flat(files, "feat")), ["Long Practice", "Steady Hand"])
        self.assertIn("2 feats", rep["say"])

    def test_a_picture_of_its_own_under_each_page_makes_no_scan(self):
        """The fonts are cut out and put into the file: a program that reads a scan does no such thing (LIB-79)."""
        w = Words(3)
        p = Press(seed=4)
        for n in range(5):
            if n:
                p.next_page()
            lay(p, n + 1)
            p.head("The Lamp Trade", 16)
            p.para(w.prose(8))
        data = p.done()
        self.assertTrue(read(data)[0]["ocr"])
        self.assertFalse(read(manner(data, {BODY: ("ABCDEF+Lantern", {}), BOLD: ("ABCDEG+Lantern-Bold", {})}))[0]["ocr"])

    def test_a_sheet_to_tick_spells_off_is_called_a_list(self):
        """LIB-80."""
        w = Words(3)
        p = Press(cols=3)
        for n in range(90):
            p.words([(f"___ {w.thing()} (Lamp, 1 hour)".title(), SANS)])
        rep, _ = read(p.done())
        self.assertRegex(rep["say"], r"^Nothing found in \d pages?\. This is a list: names")


if __name__ == "__main__":
    unittest.main()
