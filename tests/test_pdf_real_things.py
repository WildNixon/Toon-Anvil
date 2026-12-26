"""What real books showed of the things a book holds: LIB-11, 13, 15, 18, 23, 40 and 54 of docs/ACTION-PLAN-LIBRARY.md.

Every page is drawn here and every word on it is made up. Each page imitates the
way a real page was set, and nothing of what stood on it.

    python3 tools/run_tests.py pdf_real_things
"""
from __future__ import annotations

import unittest

from tests.test_pdf_things import READY, Case, names, one, read

if READY:
    from tests.pdf_kinds import Sheet
    from tests.pdfs import BOTH


def sheet(seed, **more):
    return Sheet(seed, **{"size": 10, "edge": 60, **more})


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Shops(Case):                                                             # LIB-40
    AT = (0, 190, 250, 310, 370, 430)
    HEAD = ("Asked", "Paid", "Hamlet", "Port", "Fort")                             # what a thing costs, what the shop gives for it, and where it is to be had

    def test_what_a_shop_asks_and_what_it_pays(self):
        p = sheet(401)
        p.title("The Weir Forge", 24)
        p.text(p.w.prose(2))
        p.title("Blades", 20)
        p.rows([("Ware Short Blades", *self.HEAD), ("Reed Knife", "2 gp", "1 gp", "x", "x", "x"), ("Sluice Hook", "5 sp", "2 sp", "", "x", "x"),
                ("Long Blades", "", "", "", "", ""), ("Kiln Sabre", "25 gp", "12 gp", "x", "x", "x"), ("Jetty Pike", "5 gp", "2.5 gp", "x", "x", "x")], self.AT)
        got = read(p.key())
        row = one(got, "equipment", "Blades")
        self.assertEqual([(g["name"], g["category"], g["cost"], g["costCp"], g.get("sell")) for g in row["record"]["goods"]],
                         [("Reed Knife", "Short Blades", "2 gp", 200, "1 gp"), ("Sluice Hook", "Short Blades", "5 sp", 50, "2 sp"),
                          ("Kiln Sabre", "Long Blades", "25 gp", 2500, "12 gp"), ("Jetty Pike", "Long Blades", "5 gp", 500, "2.5 gp")])
        self.assertEqual(row["record"]["goods"][1].get("hamlet"), None)
        self.assertEqual(row["record"]["goods"][1]["port"], "x")
        self.assertIn("with prices (4 things)", got["say"])

    def test_the_price_a_shop_pays_stands_first(self):
        p = sheet(402)
        p.title("The Weir Forge", 24)
        p.title("Metals", 20)
        p.rows([("Metal", "Sell", "Buy", "Hamlet", "Port"), ("Marsh Ore (a sack)", "2 sp", "8 sp", "x", "x"), ("Kiln Tin (a bar)", "6 sp", "3 gp", "", "x")], self.AT)
        got = read(p.key())
        self.assertEqual([(g["name"], g["cost"], g["sell"]) for g in one(got, "equipment", "Metals")["record"]["goods"]],
                         [("Marsh Ore (a sack)", "8 sp", "2 sp"), ("Kiln Tin (a bar)", "3 gp", "6 sp")])

    def test_two_rows_that_came_as_one_are_no_thing(self):
        p = sheet(403)
        p.title("The Weir Forge", 24)
        p.title("Coats", 20)
        p.rows([("Ware Light Coats", *self.HEAD), ("Reed Coat Heavy Coats Slate Coat", "45 gp 50 gp", "22 gp 25 gp", "x x", "x x", "x x"),
                ("Moss Coat", "10 gp", "5 gp", "x", "x", "x"), ("Kiln Coat", "30 gp", "15 gp", "", "x", "x")], self.AT)
        got = read(p.key())
        self.assertEqual([g["name"] for g in one(got, "equipment", "Coats")["record"]["goods"]], ["Moss Coat", "Kiln Coat"])

    def test_two_shops_with_lists_of_one_name(self):
        p = sheet(404)
        for shop, things in (("The Weir Forge", ("Reed Knife", "Sluice Hook")), ("The Jetty Stall", ("Kiln Sabre", "Moss Axe"))):
            p.title(shop, 24)
            p.text(p.w.prose(2))
            p.title("Blades", 20)
            p.rows([("Ware", *self.HEAD), *((t, "2 gp", "1 gp", "x", "x", "x") for t in things)], self.AT)
        got = read(p.key())
        self.assertEqual(names(got, "equipment"), ["Blades (The Weir Forge)", "Blades (The Jetty Stall)"])
        self.assertEqual([[g["name"] for g in r["record"]["goods"]] for r in got["files"]["equipment"]], [["Reed Knife", "Sluice Hook"], ["Kiln Sabre", "Moss Axe"]])

    def stock(self, p, shop, things):
        p.title(shop, 24)
        p.text(p.w.prose(2))
        p.title("Inventory", 20)
        p.rows([("Ware Charmed Blades", "Rarity", "Effect", "Asked", "Paid", "Port"),
                *((name, rarity, does, asked, paid, "x") for name, rarity, does, asked, paid, _ in things)], (0, 150, 210, 390, 440, 490))
        p.title("Descriptions", 15)
        for name, rarity, does, _, _, text in things:
            p.text(f"- {name}: {text} ({rarity}, {does})")
        p.title("What Else the Keeper Does", 15)
        p.text("- Mending: The keeper mends what the weir broke.", "- Lore: The keeper tells what a thing is for.")

    THINGS = (("Blade of the Weir", "Very Rare", "+2 to attack rolls, deals 1d6 cold damage", "700 gp", "350 gp", "A wet sword that chills what it cuts."),
              ("Hook of the Sluice", "Rare", "+1 to attack rolls", "300 gp", "150 gp", "A hook that pulls a foe near."),
              ("Lamp of Embers", "Legendary", "sheds light for 60 feet", "2000 gp", "1000 gp", "A lamp that never cools."))

    def test_the_stock_of_a_shop_is_magic_items(self):
        p = sheet(405)
        self.stock(p, "The Jetty Stall", self.THINGS)
        got = read(p.key())
        self.assertEqual(names(got, "magic_item"), ["Blade of the Weir", "Hook of the Sluice", "Lamp of Embers"])
        blade = one(got, "magic_item", "Blade of the Weir")
        self.assertEqual([blade["record"][k] for k in ("rarity", "cost", "costCp", "of")], ["Very Rare", "700 gp", 70000, "The Jetty Stall"])
        self.assertIn("A wet sword that chills what it cuts.", blade["record"]["text"])
        self.assertIn("+2 to attack rolls, deals 1d6 cold damage", blade["record"]["text"])
        self.assertEqual(blade["missing"], ["what kind of thing it is"])
        self.assertEqual(names(got, "equipment"), ["Inventory"])
        self.assertNotIn("Mending", str(got["files"]["magic_item"]))

    def test_a_row_with_a_rarity_and_no_words_about_it(self):
        p = sheet(406)
        p.title("The Jetty Stall", 24)
        p.text(p.w.prose(2))
        p.title("Inventory", 20)
        p.rows([("Ware", "Rarity", "Effect", "Asked", "Paid"), *((n, r, s, b, sell) for n, r, s, b, sell, _ in self.THINGS)], (0, 130, 190, 370, 420))
        got = read(p.key())
        self.assertEqual(names(got, "magic_item"), ["Blade of the Weir", "Hook of the Sluice", "Lamp of Embers"])
        self.assertEqual(one(got, "magic_item", "Lamp of Embers")["record"]["text"], "sheds light for 60 feet")

    def test_one_name_in_two_shops(self):
        p = sheet(407)
        self.stock(p, "The Jetty Stall", self.THINGS[:2])
        p.next_page()
        self.stock(p, "The Weir Forge", (("Hook of the Sluice", "Legendary", "+3 to attack rolls", "900 gp", "450 gp", "A hook that pulls a foe near."), self.THINGS[2]))
        got = read(p.key())
        self.assertEqual([(r["title"], r["record"]["of"], r["record"]["rarity"]) for r in got["files"]["magic_item"]],
                         [("Blade of the Weir", "The Jetty Stall", "Very Rare"), ("Hook of the Sluice", "The Jetty Stall", "Rare"),
                          ("Hook of the Sluice", "The Weir Forge", "Legendary"), ("Lamp of Embers", "The Weir Forge", "Legendary")])
        self.assertEqual(len({r["id"] for r in got["files"]["magic_item"]}), 4)

    def test_herbs_with_a_rarity_are_no_magic_items(self):
        """A column of rarities alone makes no magic thing: the table must say of each what it does."""
        p = sheet(409)
        p.title("Herbs of the Weir", 22)
        p.text(p.w.prose(2))
        p.rows([("Herb", "Rarity", "Where it grows", "Price"), ("Fogwort", "Common", "ditches", "2 sp"), ("Crone's Thumb", "Rare", "graves", "15 gp"), ("Dusk Nettle", "Uncommon", "hedges", "3 gp")],
               (0, 120, 200, 310))
        got = read(p.key())
        self.assertEqual(names(got, "magic_item"), [])
        self.assertEqual([(g["name"], g["rarity"], g["cost"]) for g in one(got, "equipment", "Herbs of the Weir")["record"]["goods"]],
                         [("Fogwort", "Common", "2 sp"), ("Crone's Thumb", "Rare", "15 gp"), ("Dusk Nettle", "Uncommon", "3 gp")])

    def test_a_column_of_prices_is_known_by_its_coins(self):
        for cell, cols in (("Ware Short Blades", ("Asked", "Paid")), ("Weapon Short Blades", ("Price", "Resale")), ("Thing Short Blades", ("In coin", "For yours"))):
            with self.subTest(cell=cell, cols=cols):
                p = sheet(410)
                p.title("The Weir Forge", 24)
                p.text(p.w.prose(2))
                p.title("Blades", 20)
                p.rows([(cell, *cols), ("Reed Knife", "2 gp", "1 gp"), ("Sluice Hook", "5 sp", "2 sp"), ("Long Blades", "", ""), ("Kiln Sabre", "25 gp", "12 gp")], (0, 190, 260))
                goods = one(read(p.key()), "equipment", "Blades")["record"]["goods"]
                self.assertEqual([(g["name"], g["category"], g["cost"], g.get("sell")) for g in goods],
                                 [("Reed Knife", "Short Blades", "2 gp", "1 gp"), ("Sluice Hook", "Short Blades", "5 sp", "2 sp"), ("Kiln Sabre", "Long Blades", "25 gp", "12 gp")])

    def test_a_list_of_people_with_brackets_is_no_stock(self):
        p = sheet(408)
        p.title("Who Comes Here", 20)
        p.text("- Ferrymen: They buy rope and tar. (Common, every week)", "- Millers: They buy nothing at all. (Rare, in winter)")
        self.assertEqual(names(read(p.key()), "magic_item"), [])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class TwoLinesEach(Case):                                                      # LIB-11
    AT, UNDER = (0, 150, 195, 240, 420), (22, 150, 195, 240, 420)
    BEASTS = ((("Weir Lurk", "13", "+4", "1d6+2 (5) hook", "4d6+4"), ("S fey", "18", "12", "1d4 (2) dart", "(1/2) 100")),
              (("Sluice Hag", "15", "+6", "2d6+3 (10) rake", "8d8+16"), ("M fiend", "52", "14", "", "(3) 700")),
              (("Reed Pup", "11", "+2", "1 nip", "1d4+1"), ("T beast", "3", "10", "", "(0) 10")),
              (("Kiln Warden", "17", "+5", "1d10+3 (8) slam", "9d10+18"), ("L construct", "67", "9", "1d8 (4) ember", "(4) 1100")))

    head = ("Creature / Kind", "AC/Hit", "Aim/Wit", "Blow 1 / Blow 2", "Hit Dice / Exp")

    def page(self, p, beasts, between=None):
        from tests.pdfs import BOLD
        p.line_of(self.head, self.AT, BOLD)
        for first, second in beasts:
            p.line_of(first, self.AT, p.font)
            if between and first[0] == between[0]:
                p.line_of(("", "", "", between[1], ""), self.AT, p.font)
            p.line_of(second, self.UNDER, p.font)

    def test_a_creature_in_two_lines_under_a_head_of_pairs(self):
        p = sheet(411)
        self.page(p, self.BEASTS[:2])
        p.next_page()
        self.page(p, self.BEASTS[2:], between=("Kiln Warden", "2d6+3 (10) brand"))
        p.line_of(("Mara", "12", "+3", "1d4 (2) knife", "5d8"), self.AT, p.font)
        p.line_of(("Underhill", "22", "11", "", "(1) 200"), self.UNDER, p.font)
        p.line_of(("Female smith", "", "", "at will - mends the weir", ""), self.UNDER, p.font)
        got = read(p.key())
        self.assertEqual(names(got, "monster"), ["Weir Lurk", "Sluice Hag", "Reed Pup", "Kiln Warden", "Mara Underhill"])
        hag = one(got, "monster", "Sluice Hag")["record"]
        self.assertEqual([hag[k] for k in ("size", "type", "ac", "hp", "hitDice", "crText", "xp")], ["Medium", "fiend", 15, 52, "8d8+16", "3", 700])
        warden = one(got, "monster", "Kiln Warden")
        self.assertEqual([warden["record"][k] for k in ("size", "type", "ac", "hp", "cr")] + [warden["page"]],
                         ["Large", "construct", 17, 67, 4, 2])
        self.assertIn("2d6+3 (10) brand", warden["text"])
        mara = one(got, "monster", "Mara Underhill")
        self.assertEqual((mara["record"]["hp"], mara["record"]["type"]), (22, None))
        self.assertIn("what kind of creature it is", mara["missing"])
        self.assertIn("Female smith", mara["text"])
        self.assertEqual(one(got, "monster", "Reed Pup")["record"]["cr"], 0)

    def test_one_line_each_under_a_head_of_pairs_is_one_creature_each(self):
        """The head names two things in a cell, and each creature has both in its one line: no two of them are one."""
        from tests.pdfs import BOLD
        p = sheet(413)
        p.title("Dwellers of the Weir", 20)
        at = (0, 190, 250, 420)
        p.line_of(("Creature / Kind", "AC/Hits", "Blow / Harm", "CR / Exp"), at, BOLD)
        for name, ac, hp, blow, cr in (("Weir Lurk, S fey", "13", "18", "+4 hook / 1d6+2", "1/2 / 100"), ("Sluice Hag, M fiend", "15", "52", "+6 rake / 2d6+3", "3 / 700"),
                                       ("Reed Pup, T beast", "11", "3", "+2 nip / 1", "0 / 10"), ("Kiln Warden, L construct", "17", "67", "+5 slam / 1d10+3", "4 / 1100"),
                                       ("Jetty Drake, M dragon", "14", "40", "+5 bite / 1d8+3", "2 / 450"), ("Mill Shade, M undead", "12", "30", "+4 touch / 2d6", "2 / 450")):
            p.line_of((name, f"{ac} / {hp}", blow, cr), at, p.font)
        got = read(p.key())
        self.assertEqual([(m["title"], m["record"]["type"], m["record"]["ac"], m["record"]["hp"]) for m in got["files"].get("monster", [])],
                         [("Weir Lurk", "fey", 13, 18), ("Sluice Hag", "fiend", 15, 52), ("Reed Pup", "beast", 11, 3), ("Kiln Warden", "construct", 17, 67),
                          ("Jetty Drake", "dragon", 14, 40), ("Mill Shade", "undead", 12, 30)])

    def test_two_lines_under_no_such_head_are_no_creatures(self):
        p = sheet(412)
        p.title("Rooms of the Mill", 20)
        from tests.pdfs import BOLD
        p.line_of(("Room", "Doors", "Steps", "What lies there", "Light"), self.AT, BOLD)
        for first, second in self.BEASTS:
            p.line_of(first, self.AT, p.font)
            p.line_of(second, self.UNDER, p.font)
        self.assertEqual(names(read(p.key()), "monster"), [])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class GrowsInTiers(Case):                                                      # LIB-18
    def thing(self, p, name, line, tiers, glued=False):
        p.title(name, 16)
        first = f"{line} This {p.w.thing()} was made beside the weir."
        steps = [f"{at}: {p.w.rule()}" for at in tiers]
        p.text(*([f"{first} {steps[0]}", *steps[1:]] if glued else [first, *steps]))

    TIERS = ("Uncommon", "From level 4 (then Rare)", "From level 9 (then Very Rare)", "From level 14 (then Legendary)")

    def test_the_rarity_stands_only_at_its_tiers(self):
        p = sheet(421)
        p.title("Coats and Shields", 21)
        self.thing(p, "Weir Plate", "Scale coat, requires attunement", self.TIERS)
        self.thing(p, "Sluice Buckler", "Buckler, requires attunement", self.TIERS, glued=True)
        self.thing(p, "Reed Bangle", "Requires Attunement by a Reedcutter or a Ferryman", self.TIERS)
        self.thing(p, "Kiln Horn", "Wondrous Item (Drum), Requires Attunement", self.TIERS[:3])
        got = read(p.key())
        self.assertEqual(names(got, "magic_item"), ["Weir Plate", "Sluice Buckler", "Reed Bangle", "Kiln Horn"])
        plate = one(got, "magic_item", "Weir Plate")["record"]
        self.assertEqual([plate[k] for k in ("kind", "rarity", "attunement")], ["Scale coat", "Varies", True])
        self.assertEqual([(s["at"], s["level"], s["rarity"]) for s in plate["steps"]],
                         [("Uncommon", None, "Uncommon"), ("From level 4", 4, "Rare"), ("From level 9", 9, "Very Rare"), ("From level 14", 14, "Legendary")])
        self.assertEqual(len(one(got, "magic_item", "Sluice Buckler")["record"]["steps"]), 4)
        bangle = one(got, "magic_item", "Reed Bangle")
        self.assertEqual((bangle["record"]["kind"], bangle["record"]["attunementNote"], bangle["missing"]), (None, "requires attunement by a Reedcutter or a Ferryman", ["what kind of thing it is"]))
        self.assertTrue(bangle["record"]["text"].startswith("This "))
        self.assertEqual(one(got, "magic_item", "Kiln Horn")["record"]["kind"], "Wondrous item (drum)")
        self.assertEqual(names(got, "subclasses"), [])

    def test_tiers_in_other_words(self):
        """A tier is a short label before a colon that is a rarity or holds one in brackets, whatever else it says."""
        for tiers, want in ((("Asleep (Uncommon)", "Stirring (Rare)", "Awake (Very Rare)"), [("Asleep", None, "Uncommon"), ("Stirring", None, "Rare"), ("Awake", None, "Very Rare")]),
                            (("Uncommon", "6th level (Rare)", "12th level (Very Rare)"), [("Uncommon", None, "Uncommon"), ("6th level", 6, "Rare"), ("12th level", 12, "Very Rare")]),
                            (("Rank 1 (Uncommon)", "Rank 2 (Rare)", "Rank 3 (Legendary)"), [("Rank 1", None, "Uncommon"), ("Rank 2", None, "Rare"), ("Rank 3", None, "Legendary")]),
                            (("Uncommon", "Rare (level 6)", "Very Rare (level 12)"), [("Uncommon", None, "Uncommon"), ("Rare", 6, "Rare"), ("Very Rare", 12, "Very Rare")])):
            with self.subTest(tiers=tiers):
                p = sheet(423)
                p.title("Coats and Shields", 21)
                self.thing(p, "Weir Plate", "Scale coat, requires attunement", tiers)
                self.thing(p, "Sluice Buckler", "Buckler, requires attunement", tiers)
                got = read(p.key())
                self.assertEqual(names(got, "magic_item"), ["Weir Plate", "Sluice Buckler"])
                self.assertEqual([(s["at"], s["level"], s["rarity"]) for s in one(got, "magic_item", "Weir Plate")["record"]["steps"]], want)

    def test_a_feature_that_names_levels_is_no_thing(self):
        p = sheet(422)
        p.title("The Weir Keeper", 21)
        p.title("Reed Step", 16)
        p.text("You step along the weir. " + p.w.rule(), "Level 5: " + p.w.rule(), "Level 10: " + p.w.rule())
        self.assertEqual(names(read(p.key()), "magic_item"), [])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Boons(Case):                                                             # LIB-13
    def test_a_chapter_of_boons_is_feats(self):
        p = sheet(431)
        p.title("Epic Boons", 24)
        p.text("These boons are given to a character who has passed the last level. " + p.w.prose(1))
        for name in ("Boon of the Weir", "Boon of Reeds", "Boon of the Kiln", "Boon of Long Breath"):
            p.title(name, 16)
            p.text("You gain a swimming speed equal to your walking speed." if "Weir" in name else "Your hit point maximum increases by 40." if "Kiln" in name else p.w.rule())
        p.title("Mythic Boons", 24)
        for name, needs in (("Boon of the Deep Weir", "Boon of the Weir"), ("Boon of Tall Reeds", "Boon of Reeds")):
            p.title(name, 16)
            p.text(f"Prerequisite: the boon named {needs}", p.w.rule())
        got = read(p.key())
        self.assertEqual(names(got, "feat"), ["Boon of the Weir", "Boon of Reeds", "Boon of the Kiln", "Boon of Long Breath", "Boon of the Deep Weir", "Boon of Tall Reeds"])
        self.assertEqual(one(got, "feat", "Boon of the Kiln")["record"]["category"], "Epic Boon")
        deep = one(got, "feat", "Boon of the Deep Weir")["record"]
        self.assertEqual((deep["category"], deep["prerequisite"]), ("Mythic Boon", "the boon named Boon of the Weir"))
        self.assertEqual(names(got, "subclasses"), [])

    def test_a_feat_for_one_people_from_some_level_on(self):
        p = sheet(433)
        p.title("Feats of the Weir Folk", 22)
        p.text(p.w.prose(2))
        for name, needs, first in (("Reed Drills", "Weirling", "The drills of the weir are hard."), ("Sluice Secrets", "Weirling", "You keep what the sluice told you."),
                                   ("Moss Cunning", "Weirling of the 8th level or above", "The moss taught you its ways."), ("Kiln Runner", "Weirling", "No one crosses the kiln yard faster."),
                                   ("Ferry Knots", "Weirling", "A rope obeys your hands."), ("Jetty Watch", "Weirling", "You watch the jetty.")):
            p.title(name, 13)
            p.text(f"Prerequisite: {needs}", f"{first} You gain the following benefits:", "- Increase your Wisdom score by 1, to a maximum of 20.", "- " + p.w.rule())
        got = read(p.key())
        self.assertEqual(names(got, "feat"), ["Reed Drills", "Sluice Secrets", "Moss Cunning", "Kiln Runner", "Ferry Knots", "Jetty Watch"])
        self.assertEqual(one(got, "feat", "Moss Cunning")["record"]["prerequisite"], "Weirling of the 8th level or above")
        self.assertEqual((names(got, "subclasses"), names(got, "magic_item")), ([], []))

    def test_what_a_feat_asks_stands_in_a_paragraph_of_its_own_with_a_bold_label(self):
        p = sheet(435)
        p.title("Feats", 22)
        p.text(p.w.prose(2))
        for name, needs in (("Reed Lungs", "Constitution 12 or higher"), ("Kiln Hands", "Strength 11 or higher"), ("Jetty Eyes", ""), ("Sluice Wits", "Wisdom 12 or higher")):
            p.title(name, 14)
            p.text("You are more than you were.")
            if needs:
                p.run_in("Prerequisite", needs + ".")
            p.run_in("Benefit", "Increase your Constitution score by 1, to a maximum of 20. " + p.w.rule())
        got = read(p.key())
        self.assertEqual(names(got, "feat"), ["Reed Lungs", "Kiln Hands", "Jetty Eyes", "Sluice Wits"])
        self.assertEqual([r["record"]["prerequisite"] for r in got["files"]["feat"]], ["Constitution 12 or higher", "Strength 11 or higher", None, "Wisdom 12 or higher"])
        self.assertEqual([[b["name"] for b in r["record"]["benefits"]] for r in got["files"]["feat"]], [["Benefit"]] * 4)
        self.assertIn("Constitution 12 or higher", one(got, "feat", "Reed Lungs")["text"])

    def test_the_boons_of_a_story_are_none(self):
        p = sheet(432)
        p.title("Boons", 24)
        p.text("When the tale is done, the folk of the weir may thank the heroes in these ways.")
        for name, thanks in (("The Miller's Thanks", "You may sleep at the mill whenever you like, and the miller gives you bread."), ("A Night at the Inn", "The keeper lets you and your friends stay for a week."),
                             ("The Ferry Pass", "You can cross the river for free until the year ends."), ("A Word at Court", "Your name is spoken well of at court.")):
            p.title(name, 16)
            p.text(thanks + " " + p.w.prose(2))
        self.assertEqual(names(read(p.key()), "feat"), [])

    def test_boons_that_speak_in_rules_are_feats_under_the_bare_word(self):
        p = sheet(434)
        p.title("Boons", 24)
        for name, gift in (("Gift of the Weir", "You gain a swimming speed of 30 feet."), ("The Kiln's Blessing", "You have resistance to fire damage, and your hit point maximum increases by 10."),
                           ("Reed Sense", "You have advantage on Wisdom (Perception) checks near water.")):
            p.title(name, 16)
            p.text(gift + " " + p.w.prose(1))
        self.assertEqual(names(read(p.key()), "feat"), ["Gift of the Weir", "The Kiln's Blessing", "Reed Sense"])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Backgrounds(Case):                                                       # LIB-15
    def test_a_background_whose_story_speaks_of_a_challenge(self):
        p = sheet(441)
        p.title("Backgrounds", 22)
        for name, story in (("Weir Runner", "You ran the weir each spring, and no challenge was too hard for you."), ("Kiln Guard", "You wore a coat of slate, and your armor class was the talk of the kiln."),
                            ("Reed Cutter", "You cut reeds for the ferry.")):
            p.title(name, 16)
            p.text(story + " " + p.w.prose(1))
            p.field("Skill Proficiencies: ", "Athletics, Survival")
            p.field("Tool Proficiencies: ", "One kind of boat")
            p.field("Equipment: ", "A reed knife, a lamp and a pouch with 10 gp")
            p.title("Feature: Known at the Weir", 12)
            p.text(p.w.prose(2))
        self.assertEqual(names(read(p.key()), "background"), ["Weir Runner", "Kiln Guard", "Reed Cutter"])


    def test_a_label_of_proficiencies_ends_the_field_before_it(self):
        p = sheet(442)
        p.title("Backgrounds", 22)
        for name in ("Weir Runner", "Kiln Guard", "Reed Cutter"):
            p.title(name, 16)
            p.text("You ran the weir each spring. " + p.w.prose(1))
            # The page gives the two labelled lines as one paragraph.
            p.text("Skill Proficiencies: Athletics, Survival Language Proficiencies: One of your choice Boat Proficiencies: Barges")
            p.field("Equipment: ", "A reed knife, a lamp and a pouch with 10 gp")
            p.title("Feature: Known at the Weir", 12)
            p.text(p.w.prose(2))
        got = read(p.key())
        self.assertEqual(names(got, "background"), ["Weir Runner", "Kiln Guard", "Reed Cutter"])
        for r in got["files"]["background"]:
            self.assertEqual((r["record"]["skillProficiencies"], r["record"]["languages"]), ("Athletics, Survival", "One of your choice"), r["record"])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class NothingFound(Case):                                                      # LIB-54
    def test_the_sentence_gives_no_reason_that_it_does_not_know(self):
        p = sheet(451)
        p.title("Streets of the Weir", 22)
        for name in ("Jetty Row", "Kiln Lane", "Reed Walk"):
            p.title(name, 14)
            p.text(p.w.prose(4))
        got = read(p.key())
        self.assertEqual(got["why"], "nothing")
        self.assertIn("Nothing found in 1 page.", got["say"])
        self.assertNotIn("subclass of", got["say"])
        self.assertIn("All of its words are kept", got["say"])

    def test_what_the_words_alone_found_is_named(self):
        import split_pdf
        report = {"pages": 3, "scanned": 0, "ocr": False, "subclasses": [], "written": {"mechanic": 2, "unclassified": 9}}
        say, why = split_pdf.sentence(report)
        self.assertEqual(why, "nothing")
        self.assertIn("2 pieces read like rules by their words alone, and are kept apart.", say)


@unittest.skipUnless(READY, "the PDF packages are not installed")
class RulesOfTheBook(Case):                                                    # LIB-23
    def test_each_part_of_a_chapter_of_changed_rules(self):
        for n, title in enumerate(("Rules and Rulings", "Changed Rules", "Rule Tweaks and Additions", "New Rules and Errata")):
            with self.subTest(title):
                p = sheet(461 + n)
                p.title(title, 22)
                p.text(p.w.prose(2))
                for name in ("Wading", "Lamps Under Water", "Rest on a Barge"):
                    p.title(name, 14)
                    p.text("When you make a saving throw near the weir, you have advantage on it. " + p.w.prose(2))
                got = read(p.key())
                self.assertEqual(names(got, "rule"), ["Wading", "Lamps Under Water", "Rest on a Barge"])
                self.assertEqual({r["record"]["sort"] for r in got["files"]["rule"]}, {"new"})

    def test_a_chapter_about_rules_that_tells_a_story_brings_none(self):
        p = sheet(466)
        p.title("Rules and Rulings", 22)
        p.text(p.w.prose(2))
        for name in ("The Old Judge", "Courts of the Weir", "A Famous Case"):
            p.title(name, 14)
            p.text(p.w.prose(3))
        self.assertEqual(names(read(p.key()), "rule"), [])


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Templates(Case):                                                         # LIB-48
    def folk(self, p, name, tag=""):
        p.title(f"{name}{tag}", 16)
        p.text(p.w.prose(2))
        if tag:
            p.title(f"Becoming a {name}", 13)
            p.text(p.w.prose(2))
        p.title(f"{name} Traits", 13)
        if tag:
            p.text(f"All of them have the following traits, added to those of the creature they were.")
            p.rows([("Level", "Hit Dice", "Gift"), ("0", "-", "Cold Hand"), ("1", "1d8", "Grave Sight"), ("2", "2d8", "Long Night")], (0, 80, 160))
        else:
            p.run_in("Ability Score Increase", "Your Wisdom score increases by 2.")
            p.run_in("Size", "Your size is Medium.")
            p.run_in("Speed", "Your base walking speed is 30 feet.")
        p.run_in("Cold Hand", "Your touch chills. " + p.w.rule())
        p.run_in("Grave Sight", "You can see in the dark within 60 feet of you.")

    def test_a_template_is_filed_with_the_species_and_is_no_class(self):
        p = sheet(471)
        p.title("Folk of the Weir", 22)
        self.folk(p, "Reedling")
        self.folk(p, "Ash Wight", " [Overlay Template: Earned]")
        self.folk(p, "Kilnborn")
        got = read(p.key())
        self.assertEqual(sorted(names(got, "species")), ["Ash Wight", "Kilnborn", "Reedling"])
        wight = one(got, "species", "Ash Wight")
        self.assertEqual((wight["record"]["template"], wight["missing"]), ("Earned", []))
        self.assertEqual([t["name"] for t in wight["record"]["traits"]], ["Cold Hand", "Grave Sight"])
        self.assertIn("Becoming a Ash Wight", wight["text"])
        self.assertEqual((names(got, "class"), names(got, "subclasses")), ([], []))

    def test_the_word_stands_before_the_name_after_it_or_in_brackets(self):
        for title, how in (("Ash Wight Template", True), ("Template: Ash Wight", True), ("Ash Wight (Earned Template)", "Earned"), ("Earned Template - Ash Wight", "Earned"), ("Ash Wight [Template, Earned]", "Earned")):
            with self.subTest(title):
                p = sheet(473)
                p.title("Folk of the Weir", 22)
                p.text(p.w.prose(2))
                p.title(title, 16)
                p.text(p.w.prose(2))
                p.title("Ash Wight Traits", 13)
                p.text("All of them have the traits below, on top of those of the creature they were.")
                p.run_in("Cold Hand", "You have resistance to cold damage.")
                p.run_in("Slow Heart", "You do not need to breathe.")
                got = read(p.key())
                self.assertEqual(names(got, "species"), ["Ash Wight"])
                self.assertEqual(one(got, "species", "Ash Wight")["record"]["template"], how)

    def test_a_template_for_the_foes_of_a_dungeon_master_is_no_species(self):
        p = sheet(474)
        p.title("Building Foes", 24)
        p.text("A Dungeon Master can lay these over any stat block to make a new foe. " + p.w.prose(2))
        p.title("Swarm Template", 20)
        p.text("Use this to turn one beast into a swarm of them. The foe's challenge rating rises by 1.")
        p.title("Swarm Traits", 14)
        p.run_in("Swarm", "The swarm can occupy another creature's space and vice versa.")
        p.run_in("Hit Points", "The swarm's hit points are doubled.")
        got = read(p.key())
        self.assertEqual((names(got, "species"), names(got, "class"), names(got, "subclasses")), ([], [], []))

    def test_a_people_named_in_the_plural_with_two_labels_on_one_line(self):               # LIB-14
        p = sheet(472)
        p.title("Folk of the Weir", 22)
        p.title("Reed Bodies", 16)
        p.text(p.w.prose(2))
        p.title("Reed Body Traits", 13)
        p.text("Reed bodies share the following traits.")
        p.words([("Creature Type.", BOTH), ("Undead Size. Your size is Medium.", p.font)])
        p.run_in("Speed", "Your base walking speed is 25 feet.")
        p.run_in("Dry Skin", "You have resistance to cold damage.")
        p.run_in("Subrace", "Choose one of these subraces.")
        for sub in ("Bog Body", "Kiln Body"):
            p.text(sub)
            p.run_in("Ability Score Increase", "+1 Strength, +1 Wisdom.")
            p.run_in("Slow Rot", p.w.rule())
        p.title("Race - Jettyfolk", 16)
        p.text(p.w.prose(2))
        p.run_in("Ability Score Increase", "Your Dexterity score increases by 2.")
        p.run_in("Size", "Your size is Small.")
        p.run_in("Speed", "Your base walking speed is 30 feet.")
        got = read(p.key())
        self.assertEqual(names(got, "species"), ["Reed Bodies", "Jettyfolk"])
        mummy = one(got, "species", "Reed Bodies")
        self.assertEqual([mummy["record"][k] for k in ("creatureType", "size", "speed")], ["Undead", "Medium", "25 feet"])
        self.assertIn("Kiln Body", mummy["text"])


if __name__ == "__main__":
    unittest.main()
