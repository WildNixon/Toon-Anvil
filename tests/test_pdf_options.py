"""What a class lets one choose from, what a class says of itself, and what is no subclass at all.

Every page here is made up. Each copies one way in which pages of the game are set, and none of its words."""
from __future__ import annotations

import unittest

from tests.test_pdf_classes import made, named
import extras

if not extras.missing(extras.WRITE_PDF):
    from tests import pdfs


def options(got):
    return [(x["title"], x["of"], x["class"]) for x in got["files"].get("class_options", [])]


def subs(got):
    return [(s["name"], s["class"], [f["level"] for f in s["features"]]) for s in got["files"].get("subclasses", [])]


@unittest.skipIf(extras.missing(extras.READ_PDF + extras.WRITE_PDF), "the PDF packages are not installed")
class Classes(unittest.TestCase):
    maxDiff = None

    def sheet(self, seed, **more):
        from tests.pdf_kinds import Sheet
        return Sheet(seed, **{"size": 10, "edge": 60, **more})

    def features(self, p, rows, size=13, says="Starting at {} level, you learn a new way. "):
        for name, level in rows:
            p.title(name, size)
            p.text((says.format(pdfs.nth(level)) if level else "") + p.w.rule())

    def oath(self, p, name="Oath of the Weir", size=18, rows=(("Sluice Vow", 3), ("Aura of Reeds", 7), ("Last Lock", 15), ("Flood", 20))):
        p.title(name, size)
        p.text(p.w.prose(2))
        self.features(p, rows)


class Options(Classes):                                                          # LIB-60
    def test_small_titles_under_a_feature_that_lets_one_choose(self):
        p = self.sheet(601)
        self.oath(p, rows=[("Sluice Vow", 3)])
        p.title("Water Marks", 13)
        p.text("When you reach 7th level, choose one of the following options.")
        for name in ("Mark of Silt", "Mark of Foam", "Mark of Ice"):
            p.title(name, 11)
            p.text(p.w.rule())
        self.features(p, [("Last Lock", 15), ("Flood", 20)])
        got = made(p)
        self.assertEqual(options(got), [(n, "Water Marks", "paladin") for n in ("Mark of Silt", "Mark of Foam", "Mark of Ice")])
        self.assertEqual({x["subclass"] for x in got["files"]["class_options"]}, {"Oath of the Weir"})
        self.assertEqual(subs(got), [("Oath of the Weir", "paladin", [3, 7, 15, 20])])
        # The feature keeps them: without them it says "one of the following", and nothing follows.
        self.assertIn("Mark of Foam", got["files"]["subclasses"][0]["features"][1]["text"])

    def test_names_in_bold_under_a_feature_that_lets_one_choose(self):
        p = self.sheet(602)
        self.oath(p, rows=[("Sluice Vow", 3)])
        p.title("Water Marks", 13)
        p.text("When you reach 7th level, you learn one of the following marks of your choice.")
        for name in ("Silt", "Foam", "Ice"):
            p.run_in(name, p.w.rule())
        self.features(p, [("Last Lock", 15), ("Flood", 20)])
        self.assertEqual(options(made(p)), [(n, "Water Marks", "paladin") for n in ("Silt", "Foam", "Ice")])

    def test_names_in_a_list_with_dots_and_nothing_in_bold(self):
        p = self.sheet(606)
        self.oath(p, rows=[("Sluice Vow", 3)])
        p.title("Water Marks", 13)
        p.text("When you reach 7th level, you may place one of the following marks upon a creature.")
        for name in ("Note of Silt", "Cold Foam", "Black Ice"):
            p.text(f"\u2022 {name}. The creature {p.w.rule()}")
        self.features(p, [("Last Lock", 15), ("Flood", 20)])
        self.assertEqual(options(made(p)), [(n, "Water Marks", "paladin") for n in ("Note of Silt", "Cold Foam", "Black Ice")])

    def test_titles_with_what_each_costs_are_a_list_and_no_features(self):
        p = self.sheet(607)
        for name, marks in (("Oath of the Weir", ("Undertow (2 points)", "Slack Water (1 point)", "Spate (4 points)")), ("Oath of the Kiln", ("Flashover (3 points)", "Draught (1 point)", "Cold Hearth (2 points)"))):
            self.oath(p, name)
            for mark in marks:
                p.title(mark, 13)
                p.text(p.w.rule())
        got = made(p)
        self.assertEqual(subs(got), [("Oath of the Weir", "paladin", [3, 7, 15, 20]), ("Oath of the Kiln", "paladin", [3, 7, 15, 20])])
        self.assertEqual([(x["title"], x["subclass"]) for x in got["files"]["class_options"]], [
            ("Undertow (2 points)", "Oath of the Weir"), ("Slack Water (1 point)", "Oath of the Weir"), ("Spate (4 points)", "Oath of the Weir"),
            ("Flashover (3 points)", "Oath of the Kiln"), ("Draught (1 point)", "Oath of the Kiln"), ("Cold Hearth (2 points)", "Oath of the Kiln")])

    def test_features_with_their_level_in_brackets_are_no_list(self):
        p = self.sheet(608)
        self.oath(p, rows=[])
        for name, level in (("Sluice Vow", 3), ("Aura of Reeds", 7), ("Last Lock", 15), ("Flood", 20)):
            p.title(f"{name} ({pdfs.nth(level)} Level)", 13)
            p.text(p.w.rule())
        got = made(p)
        self.assertEqual((subs(got), options(got)), ([("Oath of the Weir", "paladin", [3, 7, 15, 20])], []))

    def test_spells_with_their_schools_under_each_patron_are_no_options(self):
        p = self.sheet(609)
        self.oath(p, rows=[("Sluice Vow", 3)])
        p.title("Learning Deep Secrets", 13)
        p.text("When you reach 7th level, you learn one of the following spells, by the water you serve.")
        for water, spells in (("Still", "Wall of Ice (evocation), Hold the Tide (abjuration), Cold Lake (conjuration)"), ("Running", "Swift Current (conjuration), Open Sluice (evocation), White Water (evocation)"), ("Deep", "Drowned Voices (necromancy), Black Water (illusion), Undertow (enchantment)")):
            p.title(water, 11)
            p.text(spells)
        self.features(p, [("Last Lock", 15), ("Flood", 20)])
        self.assertEqual(options(made(p)), [])

    def test_a_chapter_and_the_levels_of_spells_are_no_choice(self):
        import pdf_options
        for title, of in (("Chapter 4: Boats", "Ferry Rites"), ("Licence", "Ferry Rites"), ("3rd Level", "Ferry Rites"), ("Slack Water", "Ferry Spells"), ("Oars", "Weapons")):
            self.assertTrue(pdf_options.no_option({"title": title, "of": of}), title)
        for title, of in (("Part the Reeds", "Ferry Rites"), ("Chaptered Oath", "Ferry Rites"), ("Level Water", "Weapon Marks")):
            self.assertFalse(pdf_options.no_option({"title": title, "of": of}), title)

    def test_what_is_given_or_rolled_is_not_chosen(self):
        p = self.sheet(603)
        self.oath(p, rows=[("Sluice Vow", 3)])
        p.title("Two Gifts", 13)
        p.text("When you reach 7th level, you gain the following benefits.")
        for name in ("Silt", "Foam"):
            p.run_in(name, p.w.rule())
        p.title("Odd Weather", 13)
        p.text("At 15th level, roll a d4 to determine which of the following comes to pass.")
        for name in ("Rain", "Hail", "Sleet"):
            p.title(name, 11)
            p.text(p.w.rule())
        self.features(p, [("Flood", 20)])
        self.assertEqual(options(made(p)), [])

    def test_a_list_of_its_own_whose_name_says_the_class(self):
        p = self.sheet(604)
        self.oath(p)
        p.title("Eldritch Invocations", 18)
        p.text("Some of these name a prerequisite, and you may take them only when you have it.")
        for name, needs in (("Tongue of Eels", "5th level"), ("Cold Lantern", None), ("Mud Gait", "9th level"), ("Nine Hooks", "Pact of the Blade feature")):
            p.title(name, 13)
            if needs:
                p.italic(f"Prerequisite: {needs}")
            p.text(p.w.rule())
        got = made(p)
        self.assertEqual(options(got), [(n, "Eldritch Invocations", "warlock") for n in ("Tongue of Eels", "Cold Lantern", "Mud Gait", "Nine Hooks")])
        self.assertEqual(subs(got), [("Oath of the Weir", "paladin", [3, 7, 15, 20])])

    def test_subclasses_under_a_title_that_says_choose_are_no_options(self):
        p = self.sheet(605)
        p.title("Sacred Oaths", 22)
        p.text("At 3rd level you choose one of the following options.")
        for name in ("Oath of the Weir", "Oath of the Kiln", "Oath of the Moss"):
            self.oath(p, name)
        got = made(p)
        self.assertEqual([s["name"] for s in got["files"]["subclasses"]], ["Oath of the Weir", "Oath of the Kiln", "Oath of the Moss"])
        self.assertEqual(options(got), [])


class Names(Classes):                                                            # LIB-63
    def test_the_title_of_a_table_of_spells_is_no_subclass(self):
        p = self.sheet(611)
        p.title("Oath of the Weir", 24)
        p.text(p.w.prose(2))
        p.title("Oath of the Weir Spells", 18)
        p.rows([("Paladin Level", "Spells"), ("3rd", "bane, command"), ("5th", "hold person, web"), ("9th", "fear, slow")], (0, 90))
        self.features(p, [("Sluice Vow", 3), ("Aura of Reeds", 7), ("Last Lock", 15), ("Flood", 20)])
        self.assertEqual(subs(made(p)), [("Oath of the Weir", "paladin", [3, 7, 15, 20])])

    def test_the_class_stands_before_the_name(self):
        p = self.sheet(612)
        for name, rows in (("Cleric: Weir Domain", (("Wet Hands", 1), ("Undertow", 2), ("Deep Hymn", 6), ("High Water", 17))),
                           ("Ranger: Reed Stalker", (("Soft Step", 3), ("Low Bridge", 7), ("Far Bank", 11), ("Last Reed", 15)))):
            p.title(name, 24)
            p.text(p.w.prose(2))
            self.features(p, rows, 18)
        self.assertEqual(subs(made(p)), [("Weir Domain", "cleric", [1, 2, 6, 17]), ("Reed Stalker", "ranger", [3, 7, 11, 15])])

    def test_the_class_and_a_name_as_large_as_a_feature(self):
        p = self.sheet(613)
        p.title("Cleric: Weir Domain", 24)
        p.text(p.w.prose(2))
        self.features(p, [("Wet Hands", 1), ("Undertow", 2), ("Deep Hymn", 6), ("High Water", 17)], 18)
        p.title("Paladin: Oath of Moss", 18)
        p.text(p.w.prose(2))
        self.features(p, [("Green Vow", 3), ("Aura of Damp", 7), ("Soft Fall", 15), ("Old Growth", 20)], 18)
        self.assertEqual(subs(made(p)), [("Weir Domain", "cleric", [1, 2, 6, 17]), ("Oath of Moss", "paladin", [3, 7, 15, 20])])

    def test_features_that_everybody_of_a_class_may_take(self):
        p = self.sheet(614)
        for cls, rows in (("Bard", (("Loud Reed", 2), ("Low Note", 6))), ("Monk", (("Wet Palm", 3), ("Still Pond", 5)))):
            p.title(cls, 26)
            p.title("Optional Class Features", 18)
            p.text("You gain class features when you reach certain levels. Your DM says whether you may take these.")
            self.features(p, rows, 13)
        got = made(p)
        self.assertEqual(subs(got), [])
        self.assertEqual([(x["title"], x["class"], x["level"]) for x in got["files"]["class_options"]],
                         [("Loud Reed", "bard", 2), ("Low Note", "bard", 6), ("Wet Palm", "monk", 3), ("Still Pond", "monk", 5)])

    def test_the_number_of_a_version_is_no_part_of_a_name(self):
        p = self.sheet(615)
        self.oath(p, "Oath of the Weir (v1.2)")
        self.assertEqual(subs(made(p)), [("Oath of the Weir", "paladin", [3, 7, 15, 20])])


class ClassItself(Classes):
    def trade(self, p, name="Kiln Reeve", table=True):
        p.title(name, 26)
        p.text(p.w.prose(2))
        by = {1: "Hot Hands, Order", 3: "Glaze", 5: "Slow Fire", 6: "Order feature", 10: "Order feature", 14: "Order feature", 20: "White Heat"}
        if table:
            p.title(f"The {name}", 12)
            p.rows([(table if isinstance(table, str) else "Level", "Bonus", "Features"), *((pdfs.nth(n), f"+{2 + (n - 1) // 4}", by.get(n, "\u2014")) for n in range(1, 21))], (0, 50, 100))
        p.title("Class Features", 20)
        p.text(f"As a {name.lower()}, you gain the following class features.")
        p.title("Hit Points", 13)
        p.field("Hit Dice:", f"1d8 per {name.lower()} level")
        p.field("Hit Points at 1st Level:", "8 + your Constitution modifier")
        p.title("Proficiencies", 13)
        p.field("Armor:", "Light armor")
        p.field("Saving Throws:", "Wisdom, Charisma")
        p.field("Skills:", "Choose two from Insight, Medicine and Stealth")
        self.features(p, [("Hot Hands", 1), ("Glaze", 3), ("Slow Fire", 5), ("White Heat", 20)], 16)

    def test_a_class_keeps_its_features_each_with_its_level(self):               # LIB-57
        p = self.sheet(621)
        self.trade(p)
        got = made(p)
        self.assertEqual(named(got, "class"), ["Kiln Reeve"])
        record = got["files"]["class"][0]["record"]
        self.assertEqual([(f["name"], f["level"]) for f in record["features"]], [("Hot Hands", 1), ("Glaze", 3), ("Slow Fire", 5), ("White Heat", 20)])
        self.assertTrue(all(len(f["text"]) > 40 for f in record["features"]))
        self.assertEqual(subs(got), [])

    def test_a_class_whose_table_is_a_picture(self):                             # LIB-57, LIB-81
        p = self.sheet(622)
        self.trade(p, table=False)
        got = made(p)
        self.assertEqual((named(got, "class"), subs(got)), (["Kiln Reeve"], []))
        self.assertEqual(got["files"]["class"][0]["missing"], ["the table of levels"])
        self.assertEqual([f["level"] for f in got["files"]["class"][0]["record"]["features"]], [1, 3, 5, 20])

    def test_a_table_that_counts_in_lv(self):                                    # LIB-57
        p = self.sheet(623)
        self.trade(p, table="Lv")
        got = made(p)
        self.assertEqual(len(got["files"]["class"][0]["record"]["progression"]), 20)

    def test_a_table_whose_heading_is_of_two_lines(self):                        # LIB-57
        import pdf_class
        text = "|  |  | Spell Slots |\n|---|---|---|\n| Lv | Features | 1st |\n" + "\n".join(f"| {n} | Glaze {n} | {n} |" for n in range(1, 12))
        got = pdf_class._progression(text)
        self.assertEqual([r["level"] for r in got], list(range(1, 12)))
        self.assertEqual(got[1]["cells"], {"Features": "Glaze 2", "1st": "2"})

    def test_the_subclasses_behind_a_class_are_its_own(self):                    # LIB-64
        p = self.sheet(624)
        self.trade(p)
        p.title("Orders", 20)
        p.text(p.w.prose(2))
        for name, rows in (("Bone Ash", (("Fine Dust", 1), ("Hard Edge", 6), ("Clear Ring", 10), ("Bell Tone", 14))),
                           ("Salt Glaze", (("Orange Peel", 1), ("Crackle", 6), ("Long Fume", 10), ("Sea Skin", 14)))):
            p.title(name, 16)
            p.text(p.w.prose(2))
            self.features(p, rows, 13)
        self.assertEqual(subs(made(p)), [("Bone Ash", "kiln reeve", [1, 6, 10, 14]), ("Salt Glaze", "kiln reeve", [1, 6, 10, 14])])

    def test_the_spells_of_a_class_by_level(self):                               # LIB-58
        p = self.sheet(625)
        self.trade(p)
        p.title("Kiln Reeve Spell List", 20)
        for title, names in (("Cantrips", "Ember Tap, Dull Glow, Draft"), ("1st Level", "Bank the Fire, Smoke Ring, Warm Brick"), ("2nd Level", "Ash Cloak, Red Heat, Slow Cool")):
            p.title(title, 13)
            p.text(names)
        got = made(p)
        self.assertEqual(got["files"]["class"][0]["record"]["spellList"], {
            "0": ["Ember Tap", "Dull Glow", "Draft"], "1": ["Bank the Fire", "Smoke Ring", "Warm Brick"], "2": ["Ash Cloak", "Red Heat", "Slow Cool"]})
        self.assertEqual(options(got), [])


class CutInTwo(Classes):                                                         # LIB-64
    def test_a_caption_among_the_features_begins_no_subclass(self):
        p = self.sheet(641)
        for name in ("Oath of the Weir", "Oath of the Kiln"):
            p.title(name, 18)
            p.text(p.w.prose(2))
            self.features(p, [("Sluice Vow", 3), ("Aura of Reeds", 7)])
            if name.endswith("Kiln"):
                p.title("A Stoker at Rest", 24)
                p.text("Drawn from life.")
            self.features(p, [("Last Lock", 15), ("Flood", 20)])
        self.assertEqual(subs(made(p)), [("Oath of the Weir", "paladin", [3, 7, 15, 20]), ("Oath of the Kiln", "paladin", [3, 7, 15, 20])])


class NoSubclass(Classes):                                                       # LIB-65
    def test_what_a_background_gives_by_level_is_no_subclass_and_the_report_says_so(self):
        p = self.sheet(631)
        self.oath(p)
        p.title("Ferry Child", 22)
        p.text(p.w.prose(2))
        p.title("Ferry Child Benefits", 18)
        p.text(p.w.prose(1))
        self.features(p, [("Rope Skill", 1), ("Known Fare", 6), ("Fleet Owner", 10)])
        got = made(p)
        self.assertEqual([s["name"] for s in got["files"]["subclasses"]], ["Oath of the Weir"])
        self.assertIn("1 run of features by level on page", got["say"])
        self.assertIn("Fleet Owner", str(got["files"]["unclassified"]))

    def test_the_parts_of_a_class_are_no_subclass(self):                         # LIB-81
        p = self.sheet(632)
        p.title("Bard Class Features", 24)
        p.text("These are changed for this table.")
        p.title("Hit Points", 15)
        p.field("Hit Dice:", "1d8 per bard level")
        p.field("Hit Points at 1st Level:", "8 + your Constitution modifier")
        p.title("Proficiencies", 15)
        p.field("Armor:", "Light armor")
        self.features(p, [("Loud Reed", 2), ("Low Note", 6)], 18)
        self.assertFalse({"Hit Points", "Proficiencies"} & set(named(made(p), "subclasses")))


if __name__ == "__main__":
    unittest.main()
