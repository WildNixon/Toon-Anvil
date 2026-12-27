"""Feats, rules, goods, species and backgrounds in forms that many makers share: LIB-66, 75, 76, 77 and 85 of docs/ACTION-PLAN-LIBRARY.md.

Every page is drawn here and every word on it is made up. A page copies the way real
pages were set, and nothing of what stood on them.

    python3 tools/run_tests.py pdf_folk
"""
from __future__ import annotations

import unittest

from tests.test_pdf_things import READY, Case, names, one, read

if READY:
    from tests.pdf_kinds import Sheet


def sheet(seed, **more):
    return Sheet(seed, **{"size": 10, "edge": 60, **more})


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Feats(Case):                                                             # LIB-66
    def gift(self, p, name, needs=None, gives="You add 1d4 to the first check you make each day."):
        p.title(name, 14)
        p.text(p.w.prose(1))
        if needs:
            p.run_in("Prerequisite", needs)
        p.run_in("Benefit", gives)

    def test_prerequisite_and_benefit_under_another_name(self):
        p = sheet(601)
        p.title("Gifts of the Weir", 24)
        p.text(p.w.prose(2))
        self.gift(p, "Reed Ear", "Wisdom 13.")
        self.gift(p, "Sluice Hand")
        self.gift(p, "Kiln Rage", "Barbarian level 6.", "Your rage deals 1 more damage.")
        got = read(p.key())
        self.assertEqual(names(got, "feat"), ["Reed Ear", "Sluice Hand", "Kiln Rage"])
        row = one(got, "feat", "Kiln Rage")
        self.assertEqual(row["record"]["prerequisite"], "Barbarian level 6")
        self.assertEqual([b["name"] for b in row["record"]["benefits"]], ["Benefit"])

    def test_baths_with_a_benefit_are_no_feats(self):
        p = sheet(602)
        p.title("The Bath House", 24)
        for t in ("Steam Room", "Mud Bath", "Cold Spring"):
            self.gift(p, t, None, "For an hour here you gain 5 temporary hit points.")
        self.assertEqual(names(read(p.key()), "feat"), [])

    def test_what_only_a_feat_asks(self):
        for n, needs in enumerate(("Dexterity 13 or higher", "The ability to cast at least one spell", "Proficiency with Tinker's Tools", "Reed Novice feat")):
            with self.subTest(needs):
                p = sheet(610 + n)
                p.title("Along the Weir", 24)
                p.text(p.w.prose(3))
                p.title("Sluice Adept", 14)
                p.italic(f"Prerequisite: {needs}")
                p.text(f"When you hold a lantern, you can use your reaction to add 2 to your Armor Class. {p.w.line()}")
                self.assertEqual(names(read(p.key()), "feat"), ["Sluice Adept"])

    def test_a_feat_that_asks_for_another_by_its_name(self):
        p = sheet(618)
        p.title("Along the Weir", 24)
        p.text(p.w.prose(3))
        for name, needs in (("Sluice Adept", "Proficiency in Athletics"), ("Sluice Master", "Sluice Adept")):
            p.title(name, 14)
            p.italic(f"Prerequisite: {needs}")
            p.text(f"You can hold your breath for an hour. {p.w.line()}")
        self.assertEqual(names(read(p.key()), "feat"), ["Sluice Adept", "Sluice Master"])

    def test_a_property_of_a_thing_between_feats_is_none(self):
        p = sheet(677)
        p.title("Gifts of the Weir", 24)
        p.text(p.w.prose(2))
        for name in ("Sluice Adept", "Reed Cutter"):
            p.title(name, 14)
            p.italic("Prerequisite: Proficiency with smith's tools")
            p.text(f"You gain the following benefits: you can hold your breath for an hour. {p.w.line()}")
            if name == "Sluice Adept":
                for thing, line in (("Guarding", "varies (requires attunement)"), ("Quickwater", "varies")):
                    p.title(thing, 14)
                    p.italic(f"Magic Item Property, {line}")
                    p.text(f"While attuned to this item, you gain the following benefits: you have a bonus to your speed. {p.w.line()}")
        self.assertEqual(names(read(p.key()), "feat"), ["Sluice Adept", "Reed Cutter"])

    def test_what_a_class_lets_one_choose_is_no_feat(self):
        for n, (home, needs) in enumerate((("Eldritch Invocations", "5th level, Pact of the Tome feature"), ("Eldritch Invocations", "Charisma 13 or higher"), ("Along the Weir", "7th level"))):
            with self.subTest(needs):
                p = sheet(620 + n)
                p.title(home, 24)
                p.text(p.w.prose(3))
                for t in ("Lantern Gaze", "Moss Whisper"):
                    p.title(t, 14)
                    p.italic(f"Prerequisite: {needs}")
                    p.text(f"You can cast light at will. {p.w.line()}")
                self.assertEqual(names(read(p.key()), "feat"), [])

    def test_one_among_many_that_says_it_in_other_words(self):
        p = sheet(630)
        p.title("Classic Feats", 24)
        for n in range(9):
            p.title(f"{('Reed', 'Kiln', 'Moss', 'Weir', 'Slate', 'Jetty', 'Oar', 'Vane', 'Quill')[n]} Adept", 14)
            p.text(p.w.prose(1) if n != 4 else "- You learn two cantrips of your choice.")
            if n != 4:
                p.text("You gain the following benefits:", "- Increase your Wisdom score by 1, to a maximum of 20.", f"- {p.w.rule()}")
        self.assertIn("Slate Adept", names(read(p.key()), "feat"))


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Folk(Case):                                                              # LIB-75
    def test_labels_that_run_on_in_the_line(self):
        p = sheet(640)
        p.title("Marshborn", 24)
        p.text(p.w.prose(3))
        p.title("Marshborn Traits", 15)
        p.text(f"You share these traits with other Marshborn: Ability Score Increase. Your Wisdom score increases by 2. Age. Marshborn live for 90 years. "
               f"Size. Your size is Medium. Speed. Your base walking speed is 30 feet. Reed Lungs. You can hold your breath for an hour. {p.w.line()}")
        got = read(p.key())
        self.assertEqual(names(got, "species"), ["Marshborn"])
        self.assertEqual([one(got, "species", "Marshborn")["record"][k] for k in ("size", "speed")], ["Medium", "30 feet"])

    def test_a_label_with_a_word_beside_it(self):
        p = sheet(641)
        for name in ("Kilnborn", "Vanefolk"):
            p.title(name, 24)
            p.title("Traits", 14)
            for label, text in (("Ability Score Increase (recommended)", "Your Charisma score increases by 2."), ("Age", "They live for 150 years."), ("Size", "Your size is Medium."),
                                ("Speed", "Your base walking speed is 30 feet."), ("Kiln Skin", p.w.rule())):
                p.run_in(label, text)
        self.assertEqual(names(read(p.key()), "species"), ["Kilnborn", "Vanefolk"])

    def test_each_in_a_box_of_its_own(self):
        p = sheet(645)
        p.title("Folk to Play", 24)
        for name in ("Kilnborn", "Vanefolk"):
            top = p.y
            p.title(name, 16)
            p.title("TRAITS", 11)
            p.text(f"As a {name} you have these traits.")
            p.text("Ability Score Increase (recommended).", "Your Charisma score increases by 2.")
            for label, text in (("Age", "They live for 150 years."), ("Size", "Your size is Medium."), ("Speed", "Your base walking speed is 30 feet."), ("Kiln Skin", p.w.rule())):
                p.run_in(label, text)
            p.c.rect(p.x - 6, p.y - 4, 500, top - p.y + 4)
            p.y -= 30
        self.assertEqual(names(read(p.key()), "species"), ["Kilnborn", "Vanefolk"])

    def test_size_and_speed_are_those_of_another(self):
        p = sheet(642)
        p.title("Hollow Folk", 24)
        p.text(p.w.prose(2))
        p.title("Hollow Folk Traits", 15)
        for label, text in (("Ability Score Increase", "Your Constitution score increases by 1."), ("Age", "You do not age."), ("Past Life", "Your size and your speed are those of the species you were.")):
            p.run_in(label, text)
        got = read(p.key())
        self.assertEqual(names(got, "species"), ["Hollow Folk"])
        self.assertEqual(one(got, "species", "Hollow Folk")["missing"], ["size", "speed", "creature type"])

    def test_a_lineage_away_from_its_species(self):
        p = sheet(643)
        p.title("Folk of the Weir", 24)
        p.text(p.w.prose(3))
        p.title("Ash Elf Traits", 15)
        p.run_in("Ability Score Increase", "Your Dexterity score increases by 1.")
        p.run_in("Ember Sight", f"You can see through smoke. {p.w.line()}")
        self.assertEqual(names(read(p.key()), "species"), ["Ash Elf"])

    def test_a_feat_that_raises_a_score_is_no_lineage(self):
        p = sheet(644)
        p.title("Sluice Wit", 15)
        p.run_in("Ability Score Increase", "Increase your Intelligence or Wisdom score by 1, to a maximum of 20.")
        p.run_in("Quick Study", f"You learn one language. {p.w.line()}")
        self.assertEqual(names(read(p.key()), "species"), [])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Backgrounds(Case):                                                       # LIB-85
    def lines(self, p):
        for label, text in (("Skill Proficiencies:", "History, Insight"), ("Languages:", "Two of your choice"), ("Equipment:", "A lantern, a quill, and a pouch with 10 gp")):
            p.field(label, text)

    def test_a_credit_under_the_name(self):
        p = sheet(650)
        p.title("Background: Lock Keeper", 16)
        p.title("By Sedge Marrow", 12)
        p.text(p.w.prose(3))
        self.lines(p)
        p.title("Feature: Known at the Weir", 13)
        p.text(p.w.prose(2))
        self.assertEqual(names(read(p.key()), "background"), ["Lock Keeper"])

    def test_the_lines_stand_under_a_part_of_it(self):
        p = sheet(651)
        p.title("Backgrounds", 22)
        p.text(p.w.prose(1))
        p.title("Background: Reed Healer", 15)
        p.text(p.w.prose(3))
        p.title("Specialist", 15)
        p.text("Each healer has a field of work.")
        p.rows([("d4", "Field"), ("1", "Roots"), ("2", "Bones"), ("3", "Sleep"), ("4", "Salves")], (0, 30))
        self.lines(p)
        got = read(p.key())
        self.assertEqual(names(got, "background"), ["Reed Healer"])
        self.assertIn("Salves", one(got, "background", "Reed Healer")["text"])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Goods(Case):                                                             # LIB-77
    AT = (0, 130, 190, 300, 360)

    def test_rows_without_a_heading(self):
        p = sheet(660)
        p.title("More Weapons of the Weir", 16)
        p.rows([("Reed Hook", "2 sp", "1d6 piercing", "3 lb.", "Light"), ("Sluice Blade", "15 gp", "1d8 slashing", "2 lb.", "Finesse"), ("Kiln Maul", "20 gp", "2d6 bludgeoning", "9 lb.", "Heavy")], self.AT, label_rows=0)
        goods = one(read(p.key()), "equipment", "More Weapons of the Weir")["record"]["goods"]
        self.assertEqual([(g["name"], g["kind"], g["cost"], g["damage"], g["weight"]) for g in goods],
                         [("Reed Hook", "weapon", "2 sp", "1d6 piercing", "3 lb."), ("Sluice Blade", "weapon", "15 gp", "1d8 slashing", "2 lb."), ("Kiln Maul", "weapon", "20 gp", "2d6 bludgeoning", "9 lb.")])

    def test_a_price_column_beside_any_name(self):
        p = sheet(661)
        p.title("False Limbs", 16)
        p.rows([("Limb", "Cost", "What it does"), ("Oak Hand", "50 gp", "It holds a cup."), ("Tin Foot", "75 gp", "It does not rust.")], (0, 130, 190))
        got = read(p.key())
        self.assertEqual([(g["name"], g["cost"]) for g in one(got, "equipment", "False Limbs")["record"]["goods"]], [("Oak Hand", "50 gp"), ("Tin Foot", "75 gp")])

    def test_a_menu_to_roll_on(self):
        p = sheet(662)
        p.title("The Crooked Ladle", 16)
        p.rows([("d4", "Drinks", "Cost"), ("1", "Moss Ale", "2 cp"), ("2", "Reed Wine", "4 sp"), ("3", "Weir Water", "1 cp"), ("4", "Kiln Rum", "1 gp")], (0, 40, 190))
        self.assertEqual([g["name"] for g in one(read(p.key()), "equipment", "The Crooked Ladle")["record"]["goods"]], ["Moss Ale", "Reed Wine", "Weir Water", "Kiln Rum"])

    def test_prices_by_rarity_or_level_are_no_wares(self):
        for n, rows in enumerate(([("Rarity", "Cost"), ("Common", "50 gp"), ("Uncommon", "200 gp"), ("Rare", "2,000 gp")], [("Level", "Cost"), ("1st", "50 gp"), ("2nd", "100 gp"), ("3rd", "150 gp")])):
            with self.subTest(rows[0]):
                p = sheet(663 + n)
                p.title("What It Costs", 16)
                p.rows(rows, (0, 130))
                self.assertEqual(names(read(p.key()), "equipment"), [])

    def test_a_list_of_points_with_prices(self):
        p = sheet(665)
        p.title("The Jetty Stall", 20)
        p.text(p.w.prose(2))
        p.title("Inventory List", 14)
        for name, cost in (("Reed Lute", "40 gp"), ("Moss Drum", "25 gp"), ("Kiln Whistle", "3 sp")):
            p.text(f"\u2022 {name} ({cost}) {p.w.line()}")
        goods = read(p.key())["files"]["equipment"][0]["record"]["goods"]
        self.assertEqual([(g["name"], g["costCp"]) for g in goods], [("Reed Lute", 4000), ("Moss Drum", 2500), ("Kiln Whistle", 30)])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Rules(Case):                                                             # LIB-76
    def test_a_subject_the_game_has_rules_for(self):
        p = sheet(670)
        p.title("The Long Marsh", 24)
        p.text(p.w.prose(3))
        for t in ("Thirst and Starvation", "Short-Term Madness", "Weather"):
            p.title(t, 14)
            p.text(f"A character makes a DC 12 Wisdom check once each day, and on a failed check takes 1d6 cold damage. {p.w.prose(1)}")
        p.title("The Falling Lantern", 14)
        p.text(f"The inn has 3 rooms at 5 sp each day, and the keeper has advantage on checks. {p.w.prose(1)}")
        got = read(p.key())
        self.assertEqual(names(got, "rule"), ["Thirst and Starvation", "Short-Term Madness", "Weather"])
        self.assertFalse(any(r["record"]["on"] for r in got["files"]["rule"]))

    def test_a_condition_that_is_defined(self):
        p = sheet(671)
        p.title("Woes of the Weir", 24)
        p.text(p.w.prose(2))
        p.title("Mudbound", 14)
        p.text(f"A mudbound creature has its speed halved, and it has disadvantage on attack rolls. {p.w.line()}")
        p.title("Frosted", 14)
        p.text(f"The lantern on the shelf is cold, and a room is 5 sp for each day. {p.w.line()}")
        self.assertEqual(names(read(p.key()), "rule"), ["Mudbound"])

    def test_one_subject_in_two_lands(self):
        p = sheet(672)
        for land in ("The Upper Vale", "The Salt Shore"):
            p.title(land, 22)
            p.text(p.w.prose(2))
            p.title("Weather", 14)
            p.text(f"Every 12 hours, roll a d20 for the wind. On a 1, each creature takes 1d4 cold damage. {p.w.line()}")
        self.assertEqual(names(read(p.key()), "rule"), ["Weather (The Upper Vale)", "Weather (The Salt Shore)"])

    def test_the_same_in_every_land_is_a_part_of_each(self):
        p = sheet(673)
        for land in ("The Upper Vale", "The Salt Shore", "The Fen", "The Old Quarry", "The Moor"):
            p.title(land, 22)
            p.text(p.w.prose(2))
            p.title("Weather", 14)
            p.text(f"Every 12 hours, roll a d20 for the wind. On a 1, each creature takes 1d4 cold damage. {p.w.line()}")
        self.assertEqual(names(read(p.key()), "rule"), [])

    def test_a_smaller_table_stays_with_its_rule(self):
        p = sheet(674)
        p.title("On the Road", 24)
        p.text(p.w.prose(3))
        p.title("Foraging", 16)
        p.text(f"A character makes a Wisdom check once each day against the DC below. {p.w.prose(1)}")
        p.title("Foraging Results", 12)
        p.text("On a success by 5 or more the character finds food for 3 days, and on a failed check none.")
        got = read(p.key())["files"]["rule"]
        self.assertEqual([r["title"] for r in got], ["Foraging"])
        self.assertIn("food for 3 days", got[0]["text"])

    def test_what_one_place_offers_is_no_rule(self):
        p = sheet(676)
        p.title("The Lantern Inn", 24)
        p.text(p.w.prose(3))
        p.title("Long Rest Effects", 14)
        p.text("Whoever sleeps by the stove here for a long rest wakes with 1d8 more hit points, and has advantage on the first check of the day.")
        p.title("Brewing Common Potions", 14)
        p.text("Old Barley boils a sack of reeds into syrup for 35 gp, and it takes 4 days. For a jar with a lid he asks 12 gp more, and 9 hours.")
        self.assertEqual(names(read(p.key()), "rule"), [])

    def test_a_spell_with_the_name_of_a_rule(self):
        p = sheet(675)
        p.title("Notes from the Mill", 24)
        p.text(p.w.prose(3))
        p.title("Drowning", 14)
        p.text("3rd-level conjuration [Mill Notes] Casting Time: 1 bonus action Range: 45 feet Components: V, M")
        p.text("Each creature makes a DC 15 saving throw or takes 2d6 damage and has disadvantage on checks.")
        self.assertEqual(names(read(p.key()), "rule"), [])


if __name__ == "__main__":
    unittest.main()
