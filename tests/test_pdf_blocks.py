"""Stat blocks, items and doubles as real books set them: LIB-52, 68, 69, 78 and 83 of docs/ACTION-PLAN-LIBRARY.md.

Every page is drawn here and every word on it is made up. Each page imitates the
way a real page was set, and nothing of what stood on it.

    python3 tools/run_tests.py pdf_blocks
"""
from __future__ import annotations

import unittest

from tests.test_pdf_things import READY, Case, names, one, read

if READY:
    import pdf_blocks
    import pdf_items
    import pdf_same
    from tests.pdf_kinds import Sheet
    from tests.pdfs import BODY, BOLD, ITALIC, SANS, SANS_BOLD

SCORES = ("STR DEX CON INT WIS CHA", "14 (+2) 12 (+1) 13 (+1) 8 (\u22121) 10 (+0) 7 (\u22122)")


def sheet(seed, **more):
    return Sheet(seed, **{"size": 10, "edge": 54, "cols": 2, **more})


def small(p, text, font=None, size=8.5):
    p.words([(text, font or SANS)], size=size)


def top(p, name, kind="Medium humanoid, neutral", ac="12", hp="22 (4d8 + 4)", cr="1 (200 XP)", size=15):
    """A stat block as far as its challenge."""
    small(p, name, SANS_BOLD, size)
    if kind:
        small(p, kind, ITALIC)
    small(p, f"Armor Class {ac}")
    small(p, f"Hit Points {hp}")
    small(p, "Speed 30 ft.")
    small(p, SCORES[0], SANS_BOLD)
    small(p, SCORES[1])
    small(p, "Senses passive Perception 10")
    small(p, "Languages Common")
    if cr:
        small(p, f"Challenge {cr}")


def trait(p, name, text=None):
    p.words([(name + ".", SANS_BOLD), (text or p.w.prose(1), SANS)], size=8.5)


def deeds(p, *strikes, head="Actions", size=12):
    small(p, head, BODY, size)
    for s in strikes:
        trait(p, s, "Melee Weapon Attack: +4 to hit, reach 5 ft., one target. Hit: 6 (1d8 + 2) piercing damage.")


def acts(got, name):
    return [a["name"] for a in one(got, "monster", name)["record"]["actions"]]


@unittest.skipUnless(READY, "the PDF packages are not installed")
class OverTheColumn(Case):                                                     # LIB-52
    def test_the_foot_of_the_page_stands_between_the_halves(self):
        p = sheet(601)
        p.text(*(p.w.prose(4) for _ in range(5)))
        p.y = 220
        top(p, "Weir Warden")
        p.c.setFont(BODY, 10)
        p.c.drawString(p.x, 32, "The Keepers of the Weir")
        p.next_col()
        deeds(p, "Hooked Pole", "Wet Net")
        p.y -= 14
        top(p, "Sluice Runner")
        deeds(p, "Short Oar")
        got = read(p.key())
        self.assertEqual(names(got, "monster"), ["Weir Warden", "Sluice Runner"])
        self.assertEqual(acts(got, "Weir Warden"), ["Hooked Pole", "Wet Net"])
        self.assertEqual(acts(got, "Sluice Runner"), ["Short Oar"])

    def test_the_text_of_the_page_stands_over_the_second_half(self):
        p = sheet(602)
        p.text(*(p.w.prose(4) for _ in range(6)))
        p.y = 230
        top(p, "Kiln Warden")
        trait(p, "Slow Ember")
        p.next_col()
        p.text(*(p.w.prose(4) for _ in range(3)))
        p.y -= 16
        deeds(p, "Long Tongs", "Hot Ash")
        got = read(p.key())
        self.assertEqual(acts(got, "Kiln Warden"), ["Long Tongs", "Hot Ash"])
        self.assertEqual([t["name"] for t in one(got, "monster", "Kiln Warden")["record"]["traits"]], ["Slow Ember"])

    def test_a_block_over_the_whole_page_in_two_halves(self):
        """The lower band has a block of its own in two columns, and its name ends the first column of the upper band."""
        p = sheet(603)
        top(p, "Jetty Warden")
        deeds(p, "Boat Hook")
        p.y = 278
        small(p, "Reed Dancer", SANS_BOLD, 15)
        p.next_col()
        top(p, "Meadow Warden")
        deeds(p, "Hay Fork", "Thrown Sheaf")
        p.c.setFillGray(0.93)                                                   # a box over both columns begins under the name
        p.c.rect(44, 44, 524, 212, stroke=1, fill=1)
        p.c.setFillGray(0)
        p.col, p.y = 0, 252
        small(p, "Small fey, neutral", ITALIC)
        for t in ("Armor Class 13", "Hit Points 9 (2d6 + 2)", "Speed 40 ft.", *SCORES, "Senses passive Perception 10", "Languages Sylvan", "Challenge 1/4 (50 XP)"):
            small(p, t)
        deeds(p, "Reed Whip")
        p.col, p.y = 1, 252
        trait(p, "Blown Seed", "Ranged Weapon Attack: +4 to hit, range 20/60 ft., one target. Hit: 4 (1d4 + 2) piercing damage.")
        got = read(p.key())
        self.assertEqual(sorted(names(got, "monster")), ["Jetty Warden", "Meadow Warden", "Reed Dancer"])
        self.assertEqual(acts(got, "Reed Dancer"), ["Reed Whip", "Blown Seed"])
        self.assertEqual(acts(got, "Jetty Warden"), ["Boat Hook"])

    def test_a_head_of_the_makers_own_words(self):
        for head in ("Combat Actions", "Attacks"):
            p = sheet(604)
            top(p, "Cellar Warden")
            trait(p, "Cool Air")
            deeds(p, "Iron Key", head=head)
            got = read(p.key())
            self.assertEqual(acts(got, "Cellar Warden"), ["Iron Key"], head)
            self.assertEqual([t["name"] for t in one(got, "monster", "Cellar Warden")["record"]["traits"]], ["Cool Air"], head)

    def test_what_stands_at_the_head_of_page_after_page_is_still_the_blocks(self):
        """Title and line of kind at the top edge of many pages: not the page's own name, which has no block right under it."""
        p = sheet(606, cols=1)
        who = ("Barge Warden", "Mill Warden", "Dyke Warden", "Weir Warden", "Lock Warden")
        for name in who:
            p.text(*(p.w.prose(4) for _ in range(5)))
            p.y = 260
            top(p, name, kind="NE Medium humanoid (human) XP 200", cr=None)
            p.next_page()
            deeds(p, "Hooked Pole", head="Combat Actions")
        got = read(p.key())
        self.assertEqual(names(got, "monster"), list(who))
        for name in who:
            self.assertEqual(acts(got, name), ["Hooked Pole"], name)

    def test_senses_between_the_line_of_kind_and_the_numbers(self):
        p = sheet(608, cols=1, edge=30)
        who = ("Barge Warden", "Mill Warden", "Dyke Warden", "Weir Warden", "Lock Warden")
        for name in who:
            for text, font, size in ((name, SANS_BOLD, 12), ("NE Medium humanoid (human) XP 200", ITALIC, 8.5), ("Senses average Perception 10", SANS, 8.5), ("Languages Common", SANS, 8.5), ("Base Stats", SANS_BOLD, 8.5),
                                     ("Armor Class 12", SANS, 8.5), ("Hit Points 22 (4d8 + 4)", SANS, 8.5), ("Speed 30 ft.", SANS, 8.5), (SCORES[0], SANS_BOLD, 8.5), (SCORES[1], SANS, 8.5)):
                small(p, text, font, size)
            deeds(p, "Hooked Pole")
            p.text(*(p.w.prose(4) for _ in range(3)))
            p.next_page()
        got = read(p.key())
        self.assertEqual({m["title"]: m["record"]["alignment"] for m in got["files"]["monster"]}, dict.fromkeys(who, "Neutral Evil"))

    def test_the_line_of_kind_at_the_head_of_page_after_page(self):
        p = sheet(607, cols=1, edge=30)
        who = ("Barge Warden", "Mill Warden", "Dyke Warden", "Weir Warden", "Lock Warden")
        for name in who:
            top(p, name, kind="NE Medium humanoid (human) XP 200", cr=None, size=12)
            deeds(p, "Hooked Pole")
            p.text(*(p.w.prose(4) for _ in range(3)))
            p.next_page()
        got = read(p.key())
        self.assertEqual({m["title"]: m["record"]["alignment"] for m in got["files"]["monster"]}, dict.fromkeys(who, "Neutral Evil"))

    def test_a_mark_before_each_label(self):
        p = sheet(605, cols=1)
        p.title("Folk of the Yard", 20)
        p.text(p.w.prose(3))
        small(p, "Barrel Warden", SANS_BOLD, 14)
        small(p, "Medium humanoid, neutral", ITALIC, 10)
        for t in ("Armor Class 12", "Hit Points 22 (4d8 + 4)", "Speed 30 ft."):
            small(p, "\u2022 " + t, SANS, 10)
        small(p, SCORES[0], SANS_BOLD, 10)
        small(p, SCORES[1], SANS, 10)
        for t in ("Senses passive Perception 10", "Languages Common", "Challenge 1 (200 XP)"):
            small(p, "\u2022 " + t, SANS, 10)
        small(p, "Actions", SANS_BOLD, 14)
        p.words([("\u2022 Stave.", SANS_BOLD), ("Melee Weapon Attack: +4 to hit, reach 5 ft., one target. Hit: 6 (1d8 + 2) bludgeoning damage.", SANS)])
        got = read(p.key())
        self.assertEqual(acts(got, "Barrel Warden"), ["Stave"])
        self.assertEqual([one(got, "monster", "Barrel Warden")["record"][k] for k in ("ac", "hp", "crText")], [12, 22, "1"])

    def test_the_word_attacks_that_ends_a_sentence_is_no_head(self):
        self.assertEqual(pdf_blocks.head_of("Attacks"), "actions")
        self.assertIsNone(pdf_blocks.head_of("attacks."))


@unittest.skipUnless(READY, "the PDF packages are not installed")
class OtherForms(Case):                                                        # LIB-69
    def test_people_of_a_place_with_numbers_and_no_line_of_kind(self):
        p = sheet(611)
        p.title("The Weir House", 20)
        for name, summary in (("Orla Thimble", "She keeps the keys."), ("Bram Kettle", "He mends the nets.")):
            small(p, name, SANS_BOLD, 13)
            for t in ("Armor Class 12", "Hit Points 21 (6d6)", "Speed 30 ft.", *SCORES, "Skills Insight +3", "Languages Common"):
                small(p, t)
            p.words([("Summary", SANS_BOLD), (summary, SANS)], size=8.5)
            p.y -= 8
        got = read(p.key())
        self.assertEqual(names(got, "monster"), ["Orla Thimble", "Bram Kettle"])
        orla = one(got, "monster", "Orla Thimble")
        self.assertEqual([orla["record"][k] for k in ("ac", "hp", "type", "cr")], [12, 21, None, None])
        self.assertEqual(orla["record"]["languages"], "Common")
        self.assertEqual([(t["name"], t["text"]) for t in orla["record"]["traits"]], [("Summary", "She keeps the keys.")])
        self.assertIn("what kind of creature it is", orla["missing"])
        self.assertIn("challenge", orla["missing"])

    def test_small_heads_over_the_numbers_and_names_without_a_full_stop(self):
        p = sheet(612)
        p.title("Beasts of the Yard", 20)
        for name, hp in (("Yard Badger", "26 (4d8+8)"), ("Kiln Stoat", "11 (2d8+2)")):
            small(p, name, SANS_BOLD, 13)
            small(p, "Unaligned Medium beast XP 450", ITALIC)
            small(p, "Senses average Perception 12")
            small(p, "THE NUMBERS", SANS_BOLD, 7.5)
            for t in ("AC 13", f"hp {hp}", "Speed 40 ft."):
                small(p, t)
            small(p, "ABILITY SCORES", SANS_BOLD, 7.5)
            small(p, "Str 16 (+3), Dex 12 (+1), Con 15 (+2)")
            small(p, "Int 3 (\u20134), Wis 12 (+1), Cha 6 (\u20132)")
            small(p, "TRAITS", SANS_BOLD, 7.5)
            p.words([("Keen Nose", SANS_BOLD), ("The beast has advantage on checks to smell the ferry.", SANS)], size=8.5)
            small(p, "COMBAT ACTIONS", SANS_BOLD, 7.5)
            p.words([("Bite", SANS_BOLD), ("Melee weapon attack: +5 to hit, reach 5 ft., one target. Hit: 1d8+3 piercing damage.", SANS)], size=8.5)
            p.y -= 10
        got = read(p.key())
        self.assertEqual(names(got, "monster"), ["Yard Badger", "Kiln Stoat"])
        r = one(got, "monster", "Yard Badger")["record"]
        self.assertEqual([r[k] for k in ("size", "type", "alignment", "ac", "hp", "xp")], ["Medium", "beast", "Unaligned", 13, 26, 450])
        self.assertEqual([a["score"] for a in r["abilities"].values()], [16, 12, 15, 3, 12, 6])
        self.assertEqual([[e["name"] for e in r[k]] for k in ("traits", "actions")], [["Keen Nose"], ["Bite"]])

    def test_a_ship_has_a_size_and_no_kind_that_the_rules_know(self):
        p = sheet(613)
        p.title("On the River", 20)
        top(p, "Reed Barge", "Gargantuan vehicle (60 ft. by 20 ft.)", "13", "200", cr="")
        deeds(p, "Ram")
        got = read(p.key())
        self.assertEqual(names(got, "monster"), ["Reed Barge"])
        r = one(got, "monster", "Reed Barge")["record"]
        self.assertEqual([r[k] for k in ("size", "ac", "hp")], ["Gargantuan", 13, 200])
        self.assertIn("challenge", one(got, "monster", "Reed Barge")["missing"])

    def test_a_thing_with_an_armour_class_in_a_sentence_is_none(self):
        p = sheet(614)
        p.title("The Lock Gate", 20)
        p.text("The gate has AC 15, 30 hit points, and immunity to poison. " + p.w.prose(2), "Armor Class 15 is what the gate has when it is wet. " + p.w.prose(2))
        self.assertEqual(names(read(p.key()), "monster"), [])


class LinesOfABlock(unittest.TestCase):                                         # LIB-52, LIB-69
    def test_the_line_of_kind_in_its_forms(self):
        import pdf_blocks                                                       # noqa: PLC0415
        for text, size, kind, alignment in (("LE Small fey XP 450", "Small", "fey", "lawful evil"), ("LargeHumanoid, neutral", "Large", "humanoid", "neutral"),
                                            ("Medium undead, chaotic evil", "Medium", "undead", "chaotic evil")):
            got = pdf_blocks.kind_of(text)
            self.assertEqual((got["size"], got["kind"].lower(), got["alignment"]), (size, kind, alignment), text)
        self.assertEqual(pdf_blocks.any_kind("Colossal construct, unaligned")["size"], "Colossal")
        self.assertIsNone(pdf_blocks.kind_of("The large humanoid at the gate is neutral"))

    def test_the_heads_of_its_parts(self):
        import pdf_blocks                                                       # noqa: PLC0415
        for text, head in (("A CTIONS", "actions"), ("Actions ____", "actions"), ("Combat Reactions", "reactions"), ("attacks", None)):
            self.assertEqual(pdf_blocks.head_of(text), head, text)


@unittest.skipUnless(READY, "the PDF packages are not installed")
class NamesOfCreatures(Case):                                                  # LIB-78
    def test_a_line_of_kind_over_two_lines(self):
        p = sheet(621)
        p.title("Folk of the Weir", 20)
        small(p, "Otter Singer", SANS_BOLD, 13)
        small(p, "Medium humanoid (any race of the river and the sea),", ITALIC)
        small(p, "typically neutral good", ITALIC)
        for t in ("Armor Class 12", "Hit Points 21 (6d6)", "Speed 30 ft.", *SCORES, "Senses passive Perception 10", "Languages Common", "Challenge 1 (200 XP)"):
            small(p, t)
        deeds(p, "Willow Staff")
        got = read(p.key())
        self.assertEqual(names(got, "monster"), ["Otter Singer"])
        self.assertIn("Neutral Good", one(got, "monster", "Otter Singer")["record"]["alignment"])

    def test_the_end_of_a_sentence_is_no_name(self):
        p = sheet(622)
        p.title("Folk of the Weir", 20)
        p.text("The numbers of the third warden are given here.")
        for t in ("Medium humanoid, neutral", "Armor Class 12", "Hit Points 21 (6d6)", "Speed 30 ft.", *SCORES, "Senses passive Perception 10", "Languages Common", "Challenge 1 (200 XP)"):
            small(p, t)
        deeds(p, "Willow Staff")
        self.assertFalse([n for n in names(read(p.key()), "monster") if n.endswith(".") or "given here" in n])

    def test_small_capitals_that_come_off_the_page_as_mixed_letters(self):
        p = sheet(662)
        p.title("Those Who Are Met", 20)
        for name in ("kEepeR of the Weir Under sTones", "mOss Carrier"):
            top(p, name, size=10)
            trait(p, "Wet Boots.")
            deeds(p, "Oar.")
        self.assertEqual(len(names(read(p.key()), "monster")), 2)


@unittest.skipUnless(READY, "the PDF packages are not installed")
class LinesOfItems(Case):                                                      # LIB-68
    FORMS = (("Armor, Leather, Rare 1,350gp 11lb Requires Attunement", "Rare"), ("Wondrous item (rare)", "Rare"), ("Wondrous item. Uncommon.", "Uncommon"),
             ("Rod, weapon, Legendary", "Legendary"), ("Weapon (sickle) +2, very rare", "Very Rare"))

    def test_the_same_parts_in_another_order(self):
        for n, (line, rarity) in enumerate(self.FORMS):
            p = sheet(630 + n)
            p.title("The Treasury", 20)
            for name in ("Lantern of the Weir", "Thimble of Quiet"):
                p.title(name, 13)
                p.italic(line)
                p.text(p.w.rule())
            got = read(p.key())
            self.assertEqual(names(got, "magic_item"), ["Lantern of the Weir", "Thimble of Quiet"], line)
            self.assertEqual(one(got, "magic_item", "Thimble of Quiet")["record"]["rarity"].lower(), rarity.lower(), line)

    def test_attunement_in_a_row_of_price_and_weight_under_the_line(self):
        for n, (under, bound) in enumerate((("1,350gp 11lb Requires Attunement", True), ("1,350gp 11lb N/A", False))):
            p = sheet(636 + n)
            p.title("The Treasury", 20)
            for name in ("Lantern of the Weir", "Thimble of Quiet"):
                p.title(name, 13)
                p.italic("Wondrous item, rare")
                p.text(under)
                p.text(p.w.rule())
            row = one(read(p.key()), "magic_item", "Thimble of Quiet")
            self.assertEqual(row["record"]["attunement"], bound, under)

    def test_the_tale_of_a_thing_before_its_line(self):
        p = sheet(638)
        p.title("The Treasury", 20)
        for name in ("Lantern of the Weir", "Thimble of Quiet"):
            p.title(name, 13)
            p.text(p.w.prose(2))
            p.y -= 8
            p.italic("Weapon (sickle), rare")
            p.y -= 8
            p.text(p.w.rule())
        got = read(p.key())
        self.assertEqual(names(got, "magic_item"), ["Lantern of the Weir", "Thimble of Quiet"])
        row = one(got, "magic_item", "Thimble of Quiet")
        self.assertEqual([row["record"][k] for k in ("kind", "rarity")], ["Weapon (sickle)", "Rare"])
        self.assertTrue(row["text"].startswith("Weapon (sickle), rare"))

    def test_the_first_line_of_a_tale_is_no_name(self):
        import types                                                            # noqa: PLC0415
        tale = lambda first: types.SimpleNamespace(parts=[("p", first), ("p", "Wondrous item, rare"), ("p", "It hums.")])
        self.assertIsNone(pdf_items._after_story(tale("glass and a little sand at the bottom of it.")))
        self.assertEqual(pdf_items._after_story(tale("Glass, and a little sand at the bottom of it.")), 1)

    def test_a_sentence_about_rare_things_is_no_line(self):
        for text in ("Weapon. Rare metals are used", "Armor and weapons, rare or not", "Ring the bell, uncommon as it is, and wait"):
            self.assertIsNone(pdf_items.loose_line(text), text)


@unittest.skipUnless(READY, "the PDF packages are not installed")
class PrintedTwice(Case):                                                      # LIB-83
    def test_one_creature_with_both_its_pages(self):
        p = sheet(641)
        for part in ("The Lower Weir", "Those Who Are Met"):
            p.title(part, 20)
            p.text(p.w.prose(3))
            top(p, "Weir Warden")
            p.words([("Wet Boots.", SANS_BOLD), ("The warden walks on the reeds as on a road, and leaves no print there.", SANS)], size=8.5)
            deeds(p, "Hooked Pole")
            p.next_page()
        p.text(p.w.prose(3))
        got = read(p.key())
        self.assertEqual(names(got, "monster"), ["Weir Warden"])
        warden = one(got, "monster", "Weir Warden")
        self.assertEqual((warden["page"], warden["also"]), (1, [2]))
        self.assertFalse([r for r in got["files"].get("unclassified", []) if "Hooked Pole" in r["text"]])

    def test_another_number_is_another_thing(self):
        row = lambda text, page: {"title": "Reed Blade", "text": text, "page": page}        # noqa: E731
        text = "You gain a +{} bonus to what you roll with this blade. " + "It hums when the water is near. " * 8
        self.assertEqual(len(pdf_same.once([row(text.format(1), 3), row(text.format(2), 4)])), 2)
        self.assertEqual(pdf_same.once([row(text.format(1), 3), row(text.format(1), 9)])[0]["also"], [9])


if __name__ == "__main__":
    unittest.main()
