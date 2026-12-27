"""The things a book holds besides its subclasses: LIB-11 to LIB-21 and LIB-23 of docs/ACTION-PLAN-LIBRARY.md.

Every page is drawn here and every word on it is made up. Where the plan says "needs
a sample", nobody has shown the reader a real page of that kind yet: what stands here
says only that it reads the made ones.

    python3 tools/run_tests.py pdf_things
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests import _harness  # noqa: F401  (puts tools/ on the path)
import extras
import serve
import split_pdf
from tests._harness import ROOT, LiveServer
from tests.test_pdf_import import inbox_done, own_library

READY = not extras.missing(extras.READ_PDF + extras.WRITE_PDF)
if READY:
    from tests import pdf_kinds
    from tests.pdf_kinds import Sheet


def read(key, name="book.pdf", **more):
    """The files and the report of one made PDF."""
    with tempfile.TemporaryDirectory() as td:
        return pdf_kinds.read(key, split_pdf, None, Path(td)) if not more else _again(key, name, more)


def _again(key, name, more):
    with tempfile.TemporaryDirectory() as td:
        pdf, out = Path(td) / name, Path(td) / "out"
        pdf.write_bytes(key["data"])
        rep = split_pdf.split(pdf, out, **more)
        files = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in out.glob("*.json") if not p.name.startswith("_")}
        return {"files": files, "report": rep, "say": rep["say"], "why": rep["why"]}


def names(got, kind):
    return [x.get("title") or x.get("name") for x in got["files"].get(kind, [])]


def one(got, kind, name):
    return next(x for x in got["files"].get(kind, []) if (x.get("title") or x.get("name")) == name)


@unittest.skipUnless(READY, "the PDF packages are not installed")
class Case(unittest.TestCase):
    maxDiff = None


class TightTables(Case):                                                       # LIB-11, on made pages
    def test_each_row_is_a_creature(self):
        p = Sheet(201, size=10, edge=60)
        p.title("Dwellers of the Weir", 22)
        p.text(p.w.prose(3))
        p.rows([("NAME/TYPE", "AC/hp", "SPD", "ATT"), ("Weir Lurk/small fey", "13/18", "30 ft.", "Hook +4, 1d6+2 slashing"),
                ("Sluice Hag/medium fiend", "15/52", "40 ft.", "Rake +6, 2d6+3 slashing"), ("Reed Pup/tiny beast", "11/3", "20 ft.", "Nip +2, 1 piercing")], (0, 170, 230, 290))
        p.text(p.w.prose(2))
        got = read(p.key())
        self.assertEqual(names(got, "monster"), ["Weir Lurk", "Sluice Hag", "Reed Pup"])
        hag = one(got, "monster", "Sluice Hag")
        self.assertEqual([hag["record"][k] for k in ("size", "type", "ac", "hp", "speed")], ["Medium", "fiend", 15, 52, "40 ft."])
        self.assertEqual(hag["record"]["actions"], [{"name": "Rake", "text": "Rake +6, 2d6+3 slashing"}])
        self.assertEqual(hag["missing"], ["ability scores", "challenge"])
        self.assertIn("Armor Class 15\nHit Points 52", hag["text"])
        self.assertIn("3 monsters", got["say"])

    def test_a_table_of_armour_or_of_levels_is_no_creature(self):
        p = Sheet(202, size=10, edge=60)
        p.title("The Workshop", 22)
        p.text(p.w.prose(2))
        p.rows([("Armor", "Cost", "AC", "Weight"), ("Reed coat", "8 gp", "12", "9 lb."), ("Slate coat", "80 gp", "16", "40 lb.")], (0, 150, 210, 270))
        p.rows([("Level", "AC", "Hit Points"), ("3rd", "13", "20"), ("5th", "14", "30"), ("7th", "15", "40")], (0, 150, 210))
        got = read(p.key())
        self.assertEqual(names(got, "monster"), [])
        self.assertEqual([g["name"] for r in got["files"]["equipment"] for g in r["record"]["goods"]], ["Reed coat", "Slate coat"])


class NewerStatBlocks(Case):                                                   # LIB-12
    def block(self, p, more):
        p.title("Cistern Warden", 15)
        p.italic("Large Construct, Unaligned")
        for line in more:
            p.para(line)
        p.rows([("STR", "DEX", "CON", "INT", "WIS", "CHA"), ("18 (+4)", "9 (-1)", "16 (+3)", "6 (-2)", "12 (+1)", "5 (-3)")], (0, 45, 90, 135, 180, 225))
        p.para("Senses Darkvision 60 ft.; Passive Perception 11")
        p.para("Languages None")
        p.para("CR 4 (XP 1,100; PB +2)")
        p.title("Actions", 12)
        p.run_in("Multiattack", "The warden makes two Slam attacks.")
        p.run_in("Slam", "Melee Attack Roll: +6, reach 10 ft. Hit: 13 (2d8 + 4) Bludgeoning damage.")

    def test_the_numbers_on_one_line(self):
        for lines in (("AC 17 Initiative -1 (9)", "HP 66 (7d10 + 28)", "Speed 30 ft."), ("AC 17 HP 66 (7d10 + 28) Speed 30 ft.",), ("AC 17; HP 66 (7d10 + 28); Speed 30 ft.",)):
            with self.subTest(lines):
                p = Sheet(203, size=9.5, edge=72)
                p.title("Beasts of the Cellar", 24)
                p.text(p.w.prose(3))
                self.block(p, lines)
                got = read(p.key())
                self.assertEqual(names(got, "monster"), ["Cistern Warden"])
                r = one(got, "monster", "Cistern Warden")["record"]
                self.assertEqual([r[k] for k in ("ac", "hp", "hitDice", "speed", "cr", "xp")], [17, 66, "7d10 + 28", "30 ft.", 4, 1100])
                self.assertEqual([a["name"] for a in r["actions"]], ["Multiattack", "Slam"])

    def test_the_scores_of_the_newest_form(self):
        """"Con16" may stand without a space, and nothing of a block that was read is listed a second time."""
        p = Sheet(233, size=9.5, edge=72)
        p.title("Beasts of the Cellar", 24)
        p.text(p.w.prose(3))
        p.title("Cistern Warden", 15)
        p.italic("Large Construct, Unaligned")
        for line in ("AC 17 Initiative -1 (9)", "HP 66 (7d10 + 28)", "Speed 30 ft.", "MOD SAVE MOD SAVE MOD SAVE", "Str 18 +4 +4", "Dex 9 -1 -1", "Con16 +3 +5",
                     "Int 6 -2 -2", "WIS 12 +1 +3", "Cha 5 -3 -3", "Resistances Cold", "CR 4 (XP 1,100; PB +2)"):
            p.para(line)
        p.title("Actions", 12)
        p.run_in("Slam", "Melee Attack Roll: +6, reach 10 ft. Hit: 13 (2d8 + 4) Bludgeoning damage.")
        got = read(p.key())
        beast = one(got, "monster", "Cistern Warden")
        self.assertEqual({k: (a["score"], a["save"]) for k, a in beast["record"]["abilities"].items()},
                         {"str": (18, 4), "dex": (9, -1), "con": (16, 5), "int": (6, -2), "wis": (12, 3), "cha": (5, -3)})
        self.assertEqual(beast["missing"], [])
        self.assertIn("Initiative -1 (9)\n", beast["text"])
        self.assertIn("Saving Throws Con +5, Wis +3", beast["text"])
        left = "\n".join(f"{x['title']} {x['text']}" for x in got["files"].get("unclassified", []))
        for word in ("SAVE", "Initiative", "+5", "Cold", "Cistern"):
            self.assertNotIn(word, left)

    def test_a_line_that_many_pages_begin_with_is_no_running_head(self):
        """Three creatures, each at the top of a page: "Large Construct, Unaligned" is on each at the same height."""
        p = Sheet(204, size=9.5, edge=72)
        p.title("Beasts of the Cellar", 24)
        p.text(p.w.prose(3))
        for n, name in enumerate(("Barrel Warden", "Kiln Warden", "Gutter Warden", "Hinge Warden")):
            p.next_col()
            p.y += 32                                                              # as near to the edge as a header
            p.title(name, 15)
            p.size = 8.5
            p.italic("Large Construct, Unaligned")
            p.size = 9.5
            for line in ("AC 17 Initiative -1 (9)", f"HP {60 + n} (7d10 + 28)", "Speed 30 ft."):
                p.para(line)
            p.para("CR 4 (XP 1,100; PB +2)")
            p.title("Actions", 12)
            p.run_in("Slam", "Melee Attack Roll: +6, reach 10 ft. Hit: 13 (2d8 + 4) Bludgeoning damage.")
            p.text(p.w.prose(12))
        self.assertEqual(names(read(p.key()), "monster"), ["Barrel Warden", "Kiln Warden", "Gutter Warden", "Hinge Warden"])


class FeatsAndFolk(Case):                                                      # LIB-13, 14, 15
    def test_a_chapter_of_feats_without_prerequisites(self):
        p = Sheet(205, cols=2, size=9.5)
        p.title("Feats", 22)
        p.text(p.w.prose(3))
        for name in ("Barrel Rider", "Kiln Hands", "Slow Reader"):
            p.title(name, 12)
            p.text(f"{p.w.line()} You gain the following benefits:", "- Increase your Strength or Wisdom score by 1, to a maximum of 20.", "- " + p.w.rule())
        got = read(p.key())
        self.assertEqual(names(got, "feat"), ["Barrel Rider", "Kiln Hands", "Slow Reader"])
        self.assertEqual(names(got, "species"), [], "a feat that raises an ability is no species")

    def test_both_editions(self):
        for kind, file, want in (("feats_2014", "feat", 4), ("feats_2024", "feat", 3), ("species_with_subraces", "species", 1), ("species_with_lineages", "species", 2),
                                 ("backgrounds_2014", "background", 2), ("backgrounds_2024", "background", 3)):
            with self.subTest(kind):
                key = pdf_kinds.KINDS[kind]()
                got = read(key)
                rows = got["files"].get(file, [])
                self.assertEqual(len(rows), want)
                self.assertEqual([k for k in got["files"] if k not in (file, "unclassified")], [])
                for r in rows:
                    self.assertEqual(r["record"]["name"], r["title"])
                    self.assertTrue(r["record"]["custom"])

    def test_what_is_not_printed_is_named(self):
        got = read(pdf_kinds.KINDS["species_with_subraces"]())
        self.assertEqual(got["files"]["species"][0]["missing"], ["creature type"])
        self.assertEqual(got["files"]["species"][0]["record"]["speed"], "30 feet")
        got = read(pdf_kinds.KINDS["backgrounds_2014"]())
        self.assertIsNone(got["files"]["background"][0]["record"]["abilityScores"])

    def test_how_a_background_is_made_is_no_background(self):
        p = Sheet(206, size=10, edge=60)
        p.title("Backgrounds", 22)
        p.title("Parts of a Background", 14)
        p.field("Ability Scores:", "A background lists three ability scores.")
        p.field("Feat:", "A background gives a feat.")
        p.field("Skill Proficiencies:", "A background gives two skills.")
        p.field("Equipment:", "Each background offers a choice between two bundles.")
        p.title("Bell Founder", 14)
        p.field("Ability Scores:", "Strength, Constitution, Charisma")
        p.field("Feat:", "Barrel Rider")
        p.field("Skill Proficiencies:", "Athletics and Performance")
        p.field("Tool Proficiency:", "Smith's Tools")
        p.field("Equipment:", "Choose A or B: (A) Smith's Tools, Bell, 12 GP; or (B) 50 GP")
        got = read(p.key())
        self.assertEqual(names(got, "background"), ["Bell Founder"])
        self.assertTrue(one(got, "background", "Bell Founder")["record"]["equipment"].endswith("(B) 50 GP"))


class WholeClass(Case):                                                        # LIB-16
    def small(self, new):
        p = Sheet(207, cols=2, size=9.5)
        pdf_kinds.whole_class(p, "Gutter Sage", new)
        return p.key()

    def test_a_small_pdf_that_is_one_class(self):
        for new in (False, True):
            with self.subTest(new=new):
                got = read(self.small(new))
                self.assertEqual(names(got, "class"), ["Gutter Sage"])
                self.assertEqual(names(got, "subclasses"), [])
                c = got["files"]["class"][0]
                self.assertEqual((c["record"]["hitDie"], c["record"]["savingThrows"], c["missing"]), ("d8", ["Wisdom", "Charisma"], []))
                self.assertEqual([r["level"] for r in c["record"]["progression"]], list(range(1, 21)))
                self.assertIn("Wick and Snuffer", c["record"]["progression"][1]["features"])

    def test_a_chapter_about_classes_is_none(self):
        import pdf_class                                                           # noqa: PLC0415
        for name, text in (("Hit Points by Class", "Barbarians get 12, bards 8."), ("Making a Character", "First pick a class. Then roll."),
                           ("Class Creation", "Hit Die: d8 for most. Saving Throws: pick Wisdom and Charisma.")):
            self.assertEqual(pdf_class.class_record(name, text, 1, "b"), (None, []))

    def test_a_class_under_the_title_of_the_pdf(self):
        import pdf_class                                                           # noqa: PLC0415
        good, _ = pdf_class.finish([{"title": "Weir Pages, Issue 4", "page": 2, "text": "Hit Points\nHit Dice\n1d8 per gutter sage level\nSaving Throws: Wisdom, Charisma"}], "b")
        self.assertEqual([(c["title"], c["record"]["name"]) for c in good], [("Gutter Sage", "Gutter Sage")])

    def test_the_word_before_its_name(self):
        import pdf_things                                                          # noqa: PLC0415
        self.assertEqual(pdf_things.own_name("Sage Subclass: Path of Reeds"), "Path of Reeds")
        self.assertEqual(pdf_things.own_name("Order of the Brass Wick"), "Order of the Brass Wick")


class Grows(Case):                                                             # LIB-17, 18
    def test_a_growing_cantrip_is_no_subclass(self):
        p = Sheet(208, size=10, edge=60)
        p.title("Reed Whistle", 16)
        p.italic("Transmutation cantrip")
        for label, text in (("Casting Time:", "1 action"), ("Range:", "Self"), ("Components:", "S"), ("Duration:", "Instantaneous")):
            p.field(label, text)
        p.text(p.w.rule())
        for level in ("5th Level", "11th Level", "17th Level"):
            p.title(level, 12)
            p.text(f"The damage of this spell grows by one die. {p.w.line()}")
        got = read(p.key())
        self.assertEqual(names(got, "subclasses"), [])
        self.assertEqual(names(got, "spell"), ["Reed Whistle"])

    def test_a_weapon_with_tiers_is_one_thing_with_its_steps(self):
        p = Sheet(209, size=10, edge=60)
        p.title("Blades of the Weir", 22)
        p.text(p.w.prose(2))
        p.title("Sluice Cutter", 16)
        p.italic("Weapon (longsword), rare (requires attunement)")
        p.text(p.w.rule())
        for level in ("5th Level", "11th Level", "17th Level"):
            p.title(level, 12)
            p.text(f"While you hold this weapon it deals 1d6 more cold damage. {p.w.line()}")
        got = read(p.key())
        self.assertEqual(names(got, "subclasses"), [])
        self.assertEqual(names(got, "magic_item"), ["Sluice Cutter"])
        r = one(got, "magic_item", "Sluice Cutter")["record"]
        self.assertEqual([s["level"] for s in r["steps"]], [5, 11, 17])
        self.assertTrue(all("cold damage" in s["text"] for s in r["steps"]))
        self.assertEqual((r["rarity"], r["attunement"]), ("Rare", True))

    def test_steps_with_names_of_their_own(self):
        """Read as a subclass before, with the steps for its features, line or no line."""
        for line in (True, False):
            with self.subTest(line=line):
                p = Sheet(225, size=10, edge=60)
                p.title("Blades of the Weir", 22)
                p.text(p.w.prose(2))
                p.title("Sluice Cutter", 16)
                if line:
                    p.italic("Weapon (longsword), rare (requires attunement)")
                p.text(p.w.rule())
                for name in ("Wet Edge (5th level)", "Cold Edge (11th level)", "Last Edge (17th level)"):
                    p.title(name, 12)
                    p.text(f"While you hold this weapon it deals 1d6 more cold damage. {p.w.line()}")
                got = read(p.key())
                self.assertEqual((names(got, "subclasses"), names(got, "magic_item")), ([], ["Sluice Cutter"]))
                self.assertEqual([s["level"] for s in one(got, "magic_item", "Sluice Cutter")["record"]["steps"]], [5, 11, 17])

    def test_a_growing_thing_with_no_line_of_its_own(self):
        """Nothing says how rare it is, so that is named as missing."""
        p = Sheet(210, size=10, edge=60)
        p.title("The Lintel Blade", 18)
        p.text(f"This sword wakes with the one who carries it. {p.w.line()}")
        for level in ("3rd Level", "7th Level", "15th Level"):
            p.title(level, 12)
            p.text(f"While holding the sword, the wielder adds one die to its damage. The blade glows. {p.w.line()}")
        got = read(p.key())
        self.assertEqual(names(got, "subclasses"), [])
        r = one(got, "magic_item", "The Lintel Blade")
        self.assertEqual([s["level"] for s in r["record"]["steps"]], [3, 7, 15])
        self.assertIn("rarity", r["missing"])

    def test_states_a_table_and_one_name_with_many_rarities(self):
        p = Sheet(211, size=10, edge=60)
        p.title("Old Things", 22)
        p.title("Kiln Heart", 14)
        p.italic("Wondrous item, rarity varies (requires attunement)")
        p.text(p.w.line())
        for state in ("Dormant", "Awakened", "Exalted"):
            p.run_in(state, p.w.rule())
        for rare in ("Uncommon", "Rare", "Very Rare"):
            p.title(f"Ash Hook ({rare})", 14)
            p.italic(f"Weapon (sickle), {rare.lower()}")
            p.text(p.w.rule())
        got = read(p.key())
        self.assertEqual(names(got, "magic_item"), ["Kiln Heart", "Ash Hook"])
        self.assertEqual([s["at"] for s in one(got, "magic_item", "Kiln Heart")["record"]["steps"]], ["Dormant", "Awakened", "Exalted"])
        self.assertEqual([s["rarity"] for s in one(got, "magic_item", "Ash Hook")["record"]["steps"]], ["Uncommon", "Rare", "Very Rare"])

    def test_a_true_subclass_stays_one(self):
        self.assertEqual(names(read(pdf_kinds.KINDS["columns_1"]()), "subclasses"), [e["name"] for e in pdf_kinds.KINDS["columns_1"]()["want"]["subclass"]])


class Goods(Case):                                                             # LIB-19
    def test_a_shop_list(self):
        p = Sheet(212, size=10, edge=60)
        p.title("The Lock-Keeper's Stall", 22)
        p.text(p.w.prose(2))
        p.rows([("Item", "Cost", "Weight"), ("Reed rope", "4 sp", "6 lb."), ("Bell jar", "3 gp", "2 lb."), ("Lamp oil", "2 cp", "1 lb.")], (0, 170, 240))
        got = read(p.key())
        row = got["files"]["equipment"][0]
        self.assertEqual([(g["name"], g["cost"], g["costCp"], g["weight"]) for g in row["record"]["goods"]],
                         [("Reed rope", "4 sp", 40, "6 lb."), ("Bell jar", "3 gp", 300, "2 lb."), ("Lamp oil", "2 cp", 2, "1 lb.")])
        self.assertEqual((row["title"], row["missing"]), ("The Lock-Keeper's Stall", []))
        self.assertIn("1 list of gear with prices (3 things)", got["say"])

    def test_materials_and_poisons_with_no_price(self):
        p = Sheet(213, size=10, edge=60)
        p.title("Metals of the Hill", 20)
        p.text(p.w.prose(2))
        p.rows([("Material", "Effect"), ("Weir silver", "It rings near running water."), ("Kiln iron", "It never cools."), ("Bramble tin", "It bends toward north.")], (0, 150))
        got = read(p.key())
        row = got["files"]["equipment"][0]
        self.assertEqual([(g["name"], g["kind"], g["text"]) for g in row["record"]["goods"]][0], ("Weir silver", "material", "It rings near running water."))
        self.assertEqual(row["missing"], ["prices"])
        self.assertIn("without prices", got["say"])

    def test_prices_in_the_titles(self):
        p = Sheet(214, size=10, edge=60)
        p.title("Sample Poisons", 18)
        for name in ("Nettle Milk (150 GP)", "Ember Dust (1,200 GP)", "Slow Honey (90 GP)"):
            p.title(name, 12)
            p.italic("Ingested Poison")
            p.text(p.w.rule())
        got = read(p.key())
        self.assertEqual([(g["name"], g["costCp"], g["category"]) for g in got["files"]["equipment"][0]["record"]["goods"]],
                         [("Nettle Milk", 15000, "Ingested poison"), ("Ember Dust", 120000, "Ingested poison"), ("Slow Honey", 9000, "Ingested poison")])

    def test_a_table_for_a_die_or_of_levels_is_no_list(self):
        p = Sheet(215, size=10, edge=60)
        p.title("What Lies in the Weir", 20)
        p.rows([("d6", "Item"), ("1", "A bell"), ("2", "A boot worth 2 gp"), ("3", "A lamp")], (0, 60))
        p.rows([("Level", "Starting money"), ("1", "50 gp"), ("5", "500 gp"), ("11", "5,000 gp")], (0, 120))
        self.assertEqual(names(read(p.key()), "equipment"), [])


THREE_FIVE = ("Medium Monstrous Humanoid (Aquatic)", "Hit Dice: 4d8+8 (26 hp)", "Armor Class: 15 (+1 Dex, +4 natural), touch 11, flat-footed 14", "Base Attack/Grapple: +4/+6",
              "Attack: Hook +6 melee (1d6+2/19-20)", "Saves: Fort +3, Ref +5, Will +4", "Special Qualities: Damage reduction 5/magic, weir sight (Su)",
              "Level Adjustment: +2", "Reed Bind. Level: Sor/Wiz 3, Drd 2. Saving Throw: Will negates. Spell Resistance: Yes. Drawing the hook provokes an attack of opportunity.")
OLD_SCHOOL = ("AC 6 [13], HD 2+1 (10hp), Att 1 x hook (1d6), THAC0 18 [+1], MV 120' (40'), SV D12 W13 P14 B15 S16 (1), ML 8, AL Chaotic, XP 25, NA 1d6 (2d6), TT C",
              "The Referee checks for wandering monsters once every two turns.", "Magic-users may save versus spells to pass the weir. Duration: 6 turns.")


class OtherGames(Case):                                                        # LIB-20, on made pages
    def pages(self, seed, lines):
        p = Sheet(seed, size=10, edge=60)
        p.title("The Weir Lurk", 20)
        p.text(p.w.prose(3))
        for line in lines:
            p.para(line)
            p.y -= 3
        p.text(p.w.prose(3))
        return p.key()

    def test_said_and_not_filed(self):
        for lines, word in ((THREE_FIVE, "Dungeons & Dragons 3.5"), (OLD_SCHOOL, "Old School Essentials")):
            with self.subTest(word):
                key = self.pages(216, lines)
                got = read(key)
                self.assertEqual(list(got["files"]), ["unclassified"])
                self.assertIn(word, got["say"])
                self.assertIn("not fifth edition", got["say"])
                self.assertIn("Read it as fifth edition", got["say"])
                self.assertEqual(got["why"], "game")
                self.assertGreater(len(got["report"]["game"]["signs"]), 3)
                # Nothing is lost by it.
                held = re.sub(r"\W", "", " ".join(b["title"] + b["text"] for b in got["files"]["unclassified"]))
                self.assertEqual([x for x in key["pieces"] if re.sub(r"\W", "", x) not in held], [])

    def test_the_user_has_the_last_word(self):
        got = read(self.pages(217, OLD_SCHOOL), fifth=True)
        self.assertNotIn("game", got["report"])
        self.assertTrue(got["report"]["fifth"])
        self.assertNotIn("not fifth edition", got["say"])

    def test_one_word_tells_nothing(self):
        import pdf_games                                                           # noqa: PLC0415
        fifth = ("Melee Weapon Attack: +5 to hit. The target must make a DC 13 Dexterity saving throw with your proficiency bonus. As a bonus action, after a long rest. ")
        for text in ("The Referee rolls for morale.", "A touch attack catches it flat-footed.", fifth + " ".join(OLD_SCHOOL[1:]), fifth + THREE_FIVE[5]):
            self.assertIsNone(pdf_games.another_game(text), text)

    def test_no_made_page_of_fifth_edition_is_another_game(self):
        for name in ("monsters_2014", "monsters_2024", "spells_2014", "magic_items", "rulebook", "adventure", "not_dnd"):
            with self.subTest(name):
                self.assertNotIn("game", read(pdf_kinds.KINDS[name]())["report"])


class TheSameBook(Case):                                                       # LIB-21
    def test_told_by_its_words(self):
        import pdf_same                                                            # noqa: PLC0415
        w = pdf_kinds.Words(218)
        text = [w.prose(30) for _ in range(6)]
        one_, other = pdf_same.mark(text), pdf_same.mark([pdf_kinds.Words(219).prose(30) for _ in range(6)])
        again = pdf_same.mark(["Bought by someone else\n" + t.replace(". ", ".\n") for t in text])
        self.assertTrue(pdf_same.same_book(one_, again))
        self.assertFalse(pdf_same.same_book(one_, other))
        self.assertFalse(pdf_same.same_book(one_, pdf_same.mark(text + [w.prose(30)])), "a chapter more is another book")
        self.assertIsNone(pdf_same.mark(["Only a few words."]))
        self.assertFalse(pdf_same.same_book(None, None))


class OnTheShelf(Case):                                                        # LIB-20, 21
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.paths = {"shelf": self.root / "shelf", "extracted": self.root / "extracted", "manifest": self.root / "processed.json"}

    def bring(self, name, data):
        import shelf                                                               # noqa: PLC0415
        src = self.root / f"up-{name}"
        src.write_bytes(data)
        return shelf.shelve_file(src, "options", name=name, origin="upload", paths=self.paths)

    def test_the_same_book_under_another_name(self):
        import shelf                                                               # noqa: PLC0415
        one_, other = (self.book(maker) for maker in ("One Shop", "Another Shop"))
        self.assertNotEqual(one_, other)
        first, second = self.bring("weir.pdf", one_), self.bring("weir-bought-again.pdf", other)
        found, twin = shelf.found_in(first), shelf.found_in(second)
        self.assertEqual([k["kind"] for k in found["kinds"]], ["feat"])
        self.assertEqual((twin["kinds"], twin["subclasses"], twin["why"], twin["sameAs"]["file"]), ([], [], "twin", "weir.pdf"))
        self.assertIn('the same book as "weir.pdf"', twin["say"])
        self.assertIn("not filed a second time", twin["say"])
        self.assertTrue(Path(second["shelfPath"]).exists(), "the PDF itself stays")
        self.assertEqual([p.name for p in Path(second["outputDir"]).glob("*.json")], ["_report.json"])
        # The person has the last word, and it holds for later readings.
        again = shelf.refresh(second["hash"], self.paths, asked=True, told="apart")
        self.assertEqual([k["kind"] for k in shelf.found_in(again)["kinds"]], ["feat"])
        self.assertEqual(again["told"], ["apart"])
        self.assertFalse(shelf.is_stale(again))

    def test_when_the_first_is_gone_the_second_is_read(self):
        import shutil                                                              # noqa: PLC0415
        import shelf                                                               # noqa: PLC0415
        first, second = self.bring("weir.pdf", self.book("One Shop")), self.bring("again.pdf", self.book("Another Shop"))
        self.assertFalse(shelf.is_stale(second))
        shutil.rmtree(first["outputDir"])
        with shelf.manifest_lock(self.paths):
            man = shelf.read_manifest(self.paths)
            man["processed"].pop(first["hash"])
            shelf.write_manifest(man, self.paths)
        self.assertTrue(shelf.is_stale(second))
        self.assertEqual([k["kind"] for k in shelf.found_in(shelf.refresh(second["hash"], self.paths))["kinds"]], ["feat"])

    def test_another_game_until_the_user_says_so(self):
        import shelf                                                               # noqa: PLC0415
        entry = self.bring("lurk.pdf", OtherGames.pages(self, 222, OLD_SCHOOL)["data"])
        self.assertEqual((shelf.found_in(entry)["kinds"], shelf.found_in(entry)["why"]), ([], "game"))
        again = shelf.refresh(entry["hash"], self.paths, asked=True, told="fifth")
        self.assertNotEqual(shelf.found_in(again)["why"], "game")
        self.assertEqual(again["told"], ["fifth"])

    def book(self, maker):
        p = Sheet(223, size=10, edge=60, creator=maker)
        p.title("Feats", 22)
        for name in ("Barrel Rider", "Kiln Hands", "Slow Reader", "Lamp Bearer"):
            pdf_kinds.feat(p, name)
            p.text(p.w.prose(3))
        return p.key()["data"]


@unittest.skipUnless(READY, "the PDF packages are not installed")
class OverHttp(LiveServer):
    """What the page is told, and the button that says otherwise."""

    def setUp(self):
        super().setUp()
        own_library(self.sandbox)

    def tearDown(self):
        inbox_done()
        super().tearDown()

    def drop(self, data, name):
        return self.post("/api/shelf", raw=data, headers={"Content-Type": "application/pdf", "X-Filename": name}).body

    def test_another_game_is_read_when_the_person_says_so(self):
        got = self.drop(OtherGames.pages(None, 226, THREE_FIVE)["data"], "lurk.pdf")
        self.assertEqual((got["why"], got["kinds"]), ("game", []))
        again = self.post("/api/shelf/retry", {"hash": got["hash"], "as": "fifth"})
        self.assertEqual(again.status, 200, again.raw[:300])
        self.assertNotEqual(again.body["why"], "game")

    def older(self, got):
        """As if an older reader had read it."""
        path = serve.EXTRACTED / got["document"] / "_report.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "splitter": split_pdf.VERSION - 1, "pages": 40}), encoding="utf-8")
        with serve._write_lock:
            man = serve.read_manifest()
            man["processed"][got["hash"]]["pages"] = 40                            # thick: the list does not read it by itself
            serve.write_manifest(man)
        return serve.SHELF.joinpath(got["category"], got["name"])

    def listed(self, got):
        return next(d for d in self.get("/api/library").body["documents"] if d["document"] == got["document"])

    def test_a_book_that_fails_when_it_is_read_again_says_why_in_plain_words(self):
        got = self.drop(pdf_kinds.KINDS["feats_2014"]()["data"], "feats.pdf")
        self.older(got).write_bytes(b"%PDF-1.4\nnot much of a book\n")
        again = self.post("/api/shelf/retry", {"hash": got["hash"]}).body
        self.assertEqual(again["why"], "broken")
        self.assertTrue(again["say"].startswith("This PDF is damaged and could not be read."), again["say"])
        self.assertEqual([(k["kind"], k["count"]) for k in again["kinds"]], [("feat", 4)], "what it gave stays")
        self.assertEqual(self.get(f"/api/shelf/book/{got['hash']}").body["say"], again["say"])

    def test_a_book_whose_pdf_is_gone_is_not_said_to_be_read(self):
        got = self.drop(pdf_kinds.KINDS["feats_2014"]()["data"], "feats.pdf")
        self.assertEqual((self.listed(got)["stale"], self.listed(got)["gone"]), (False, False))
        pdf = self.older(got)
        self.assertEqual((self.listed(got)["stale"], self.listed(got)["gone"]), (True, False))
        pdf.unlink()
        self.assertEqual((self.listed(got)["stale"], self.listed(got)["gone"]), (False, True))
        again = self.post("/api/shelf/retry", {"hash": got["hash"]})
        self.assertEqual((again.status, again.body["why"], again.body["error"]), (200, "gone", again.body["say"]))
        self.assertEqual(again.body["say"], "The PDF of this book is no longer here, so it was not read again. What it gave before stays. Drop the PDF again to have it read anew.")
        self.assertEqual([k["count"] for k in again.body["kinds"]], [4])

    def test_the_library_has_the_new_kinds(self):
        got = self.drop(pdf_kinds.KINDS["backgrounds_2024"]()["data"], "folk.pdf")
        self.assertEqual([(k["kind"], k["count"]) for k in got["kinds"]], [("background", 3)])
        doc = next(d for d in self.get("/api/library").body["documents"] if d["document"] == got["document"])
        self.assertEqual(len(doc["other"]["background"]), 3)
        self.assertEqual(doc["hash"], got["hash"])


    def test_what_no_list_has_is_listed_too(self):
        """The row counts "other parts": the library names each of them, to be read there."""
        got = self.drop(pdf_kinds.KINDS["feats_2014"]()["data"], "feats.pdf")
        doc = next(d for d in self.get("/api/library").body["documents"] if d["document"] == got["document"])
        self.assertEqual(doc["contents"], {"feat": 4, "unclassified": 1})
        self.assertEqual({k: len(v) for k, v in doc["other"].items()}, doc["contents"])
        self.assertEqual(sorted(doc["other"]["unclassified"][0]), ["chars", "confidence", "page", "title"])


class OwnRules(Case):                                                          # LIB-23, on made pages
    def test_listed_and_nothing_switched_on(self):
        p = Sheet(220, size=10, edge=60)
        p.title("Life by the Weir", 24)
        p.text(p.w.prose(3))
        p.title("Optional Rule: Wet Boots", 14)
        p.text(p.w.prose(3))
        p.title("Variant: Slow Healing", 14)
        p.text(p.w.prose(3))
        p.title("Composure", 14)
        p.text(f"Each character has a new ability score, Composure. {p.w.prose(2)}")
        p.title("The Lock at Dusk", 14)
        p.text(p.w.prose(3))
        got = read(p.key())
        self.assertEqual([(r["title"], r["record"]["sort"], r["record"]["on"]) for r in got["files"]["rule"]],
                         [("Optional Rule: Wet Boots", "optional", False), ("Variant: Slow Healing", "variant", False), ("Composure", "score", False)])
        self.assertIn("3 rules of its own", got["say"])

    def test_a_variant_of_a_trap_is_no_rule(self):
        p = Sheet(224, size=10, edge=60)
        p.title("Traps", 24)
        p.title("Falling Hook Variant: The Kiln Door", 14)
        p.text(p.w.prose(3))
        self.assertEqual(names(read(p.key()), "rule"), [])

    def test_a_kind_of_creature_is_no_rule(self):
        p = Sheet(221, size=10, edge=60)
        p.title("Monsters", 24)
        p.title("Variant: Older Lurk", 14)
        p.text(p.w.prose(3))
        self.assertEqual(names(read(p.key()), "rule"), [])


THREE = ("Barrel Rider", "Kiln Hands", "Slow Reader")


class NotTaken(Case):
    """What a review of these readers found: things of one kind taken for another, or left out."""

    def sheet(self, seed, **more):
        return Sheet(seed, **{"size": 10, "edge": 60, **more})

    def table(self, seed, title, rows, at, **more):
        p = self.sheet(seed, **more)
        p.title("The Works", 22)
        p.text(p.w.prose(5))
        p.title(title, 16)
        p.text(p.w.prose(3))
        p.rows(rows, at)
        p.text(p.w.prose(5))
        return read(p.key())

    def test_feats_under_smaller_titles_after_the_last_background_or_species(self):           # LIB-13, 14, 15
        for what, line in (("background", "General Feat (Prerequisite: Level 4+)"), ("species", "Origin Feat"), ("background", None)):
            with self.subTest((what, line)):
                p = self.sheet(301, cols=2, size=9.5)
                p.title("Backgrounds and Feats" if line is None else "Origins", 26)
                p.text(p.w.prose(2))
                for name in ("Bell Founder", "Weir Keeper"):
                    if what == "species":
                        pdf_kinds.species_2024(p, name, [("Marsh", "a", "b"), ("Bog", "c", "d")], 16)
                    else:
                        (pdf_kinds.background_2024 if line else pdf_kinds.background_2014)(p, name, 16)
                for name in THREE:
                    p.title(name, 14)
                    if line:
                        p.italic(line)
                    p.text("You gain the following benefits:", "- " + p.w.rule(), "- " + p.w.rule())
                got = read(p.key())
                self.assertEqual((names(got, what), names(got, "feat")), (["Bell Founder", "Weir Keeper"], list(THREE)))
                self.assertNotIn("following benefits", one(got, what, "Weir Keeper")["text"])

    def test_talents_are_feats(self):                                                          # LIB-13
        p = self.sheet(302, cols=2, size=9.5)
        p.title("Talents", 24)
        p.text(p.w.prose(2))
        p.title("Magic Talents", 16)
        p.text(p.w.prose(1))
        for name, needs in zip(THREE, ("Ability to cast a spell", None, "Wisdom 13 or higher")):
            p.title(name, 11)
            if needs:
                p.italic("Prerequisite: " + needs)
            p.text("You can call one ember to your hand. " + p.w.rule())
        self.assertEqual(names(read(p.key()), "feat"), list(THREE))

    def test_a_table_whose_first_row_is_over_the_next(self):                                   # LIB-19
        rows = [("Armor", "Armor Class (AC)", "Strength", "Stealth", "Weight", "Cost"), ("Light Armor (1 Minute to Don or Doff)", "", "", "", "", ""),
                ("Reed Coat", "11 + Dex modifier", "-", "Disadvantage", "8 lb.", "5 GP"), ("Slate Coat", "12 + Dex modifier", "-", "-", "10 lb.", "10 GP"),
                ("Heavy Armor (10 Minutes to Don)", "", "", "", "", ""), ("Kiln Plate", "18", "Str 15", "Disadvantage", "65 lb.", "1,500 GP"),
                ("Weir Mail", "16", "Str 13", "Disadvantage", "55 lb.", "75 GP")]
        got = self.table(303, "Armor", rows, (0, 140, 250, 310, 380, 430))
        self.assertEqual([(g["name"], g["ac"], g["category"], g["cost"]) for g in one(got, "equipment", "Armor")["record"]["goods"]],
                         [("Reed Coat", "11 + Dex modifier", "Light Armor", "5 GP"), ("Slate Coat", "12 + Dex modifier", "Light Armor", "10 GP"),
                          ("Kiln Plate", "18", "Heavy Armor", "1,500 GP"), ("Weir Mail", "16", "Heavy Armor", "75 GP")])

    def test_other_words_for_a_price_and_a_price_that_stands_first(self):                      # LIB-19
        for title, rows in (("Barter", [("Cost", "Goods"), ("1 cp", "1 lb. of reeds"), ("2 cp", "1 lb. of moss"), ("5 sp", "one goose")]),
                            ("Hands", [("Service", "Pay"), ("Porter", "2 sp per day"), ("Guide", "1 gp per day"), ("Ferry", "3 cp per mile")]),
                            ("Upkeep", [("Lifestyle", "Price/Day"), ("Damp", "1 sp"), ("Dry", "1 gp"), ("Warm", "4 gp")]),
                            ("Fare", [("Dish", "Cost"), ("Eel pie", "3 sp"), ("Reed soup", "4 cp"), ("Bread", "2 cp")])):
            with self.subTest(title):
                goods = one(self.table(304, title, rows, (0, 150)), "equipment", title)["record"]["goods"]
                prices = rows[1:] if rows[0][0] != "Cost" else [(b, a) for a, b in rows[1:]]
                self.assertEqual([(g["name"], g["cost"]) for g in goods], prices)

    def test_what_is_found_is_not_for_sale(self):                                              # LIB-19
        found = [("Silver cup", "25 gp"), ("Bent crown", "250 gp"), ("Mossy coins", "40 gp")]
        for title, head in (("Treasure", ("Item", "Cost")), ("What the Wreck Holds", ("Item", "Value"))):
            with self.subTest(title):
                got = self.table(305, title, [head, *found], (0, 150))
                self.assertEqual(names(got, "equipment"), [])
                self.assertIn("Bent crown", str(got["files"]["unclassified"]))
        self.assertEqual(names(self.table(305, "Trade Goods", [("Item", "Value"), *found], (0, 150)), "equipment"), ["Trade Goods"])

    def test_doors_and_ships_in_a_tight_table_are_no_creatures(self):                          # LIB-11
        for title, rows in (("Doors", [("Name", "AC", "HP"), ("Oak door", "15", "18"), ("Iron gate", "19", "60")]),
                            ("Vehicles", [("Name", "AC", "HP", "Speed"), ("River Barge", "11", "100", "20 ft."), ("Hand Cart", "10", "18", "10 ft.")]),
                            ("Rough Numbers", [("Name", "AC", "HP"), ("Reed", "11", "4"), ("Slate", "17", "30")])):
            with self.subTest(title):
                self.assertEqual(names(self.table(306, title, rows, (0, 150, 210, 270)), "monster"), [])
        self.assertEqual(names(self.table(306, "Folk", [("Name", "Race", "Hit Points", "AC"), ("Old Marrow", "dwarf", "9", "10"), ("Tib Reed", "halfling", "4", "12")],
                                          (0, 150, 230, 310)), "monster"), ["Old Marrow", "Tib Reed"])

    def test_a_sentence_with_armour_and_hit_points_is_no_creature(self):                       # LIB-12
        p = self.sheet(307)
        p.title("Running Fights", 22)
        p.text(p.w.prose(3))
        p.title("Breaking Things", 14)
        p.text("A wooden door has Armor Class 15 and Hit Points 18, and an iron one has more. " + p.w.prose(4))
        p.title("How Armor Works", 14)
        p.para("Armor Class 15 is what most guards of the town have, and that is enough for the walls.")
        p.para("Hit Points 30 or fewer means the guard gives up at once.")
        p.text(p.w.prose(3))
        self.assertEqual(names(read(p.key()), "monster"), [])

    def test_the_friend_that_a_feature_calls_costs_no_subclass(self):                          # LIB-12
        p = self.sheet(308, cols=2, size=9.5)
        p.title("Path of Reeds", 20)
        p.italic("Barbarian Subclass")
        p.text(p.w.prose(2))
        for name, level in (("Reed Skin", "3rd"), ("Reed Friend", "6th"), ("Reed Storm", "10th")):
            p.title(name, 12)
            p.text(f"At {level} level, you call a reed friend. It has Armor Class 13 and Hit Points 20. " + p.w.rule())
        got = read(p.key())
        self.assertEqual(names(got, "monster"), [])
        self.assertEqual([(s["name"], s["class"], [f["level"] for f in s["features"]]) for s in got["files"]["subclasses"]], [("Path of Reeds", "barbarian", [3, 6, 10])])

    def test_the_people_of_a_story_are_no_backgrounds(self):                                   # LIB-15
        p = self.sheet(309)
        p.title("The Ferryman's Debt", 22)
        p.text(p.w.prose(4))
        for name, line, fields in (("Marrow", None, (("Skills:", "Athletics, Perception"), ("Languages:", "Common and Dwarvish"), ("Equipment:", "an oar and a lantern"))),
                                   ("Tilda Reed", "Halfling Rogue, level 3", (("Ability Scores:", "Str 8, Dex 17"), ("Skills:", "Stealth"), ("Languages:", "Common"), ("Feat:", "Lucky"))),
                                   ("Odo Kiln", None, (("Background:", "Criminal"), ("Skill Proficiencies:", "Stealth"), ("Equipment:", "Dagger, rope, 15 gp")))):
            p.title(name, 14)
            if line:
                p.italic(line)
            for a, b in fields:
                p.field(a, b)
            p.text(p.w.prose(2))
        self.assertEqual(names(read(p.key()), "background"), [])

    def test_a_people_in_a_story_is_no_species(self):                                          # LIB-14
        p = self.sheet(310)
        p.title("Travels in the Marsh", 22)
        p.text(p.w.prose(4))
        p.title("The Reedlings of the North Bank", 14)
        p.run_in("Creature Type", "Scholars still argue about what the Reedlings are.")
        p.run_in("Size", "Some are Small and some are Large.")
        p.run_in("Speed", "A runner of theirs covers 30 feet in a breath.")
        p.text(p.w.prose(3))
        self.assertEqual(names(read(p.key()), "species"), [])

    def test_a_speed_in_metres(self):                                                          # LIB-14
        p = self.sheet(311)
        p.title("Species", 24)
        p.text(p.w.prose(1))
        for name, speed in (("Reedling", "9 m"), ("Salter", "7.5 metres")):
            p.title(name, 18)
            p.text(p.w.prose(2))
            for a, b in (("Ability Score Increase", "Your Dexterity score increases by 2."), ("Size", "You are Medium."), ("Speed", f"Your walking speed is {speed}."), ("Languages", "Common.")):
                p.run_in(a, b)
        got = read(p.key())
        self.assertEqual([one(got, "species", n)["record"]["speed"] for n in ("Reedling", "Salter")], ["30 feet (9 metres)", "25 feet (7.5 metres)"])

    def test_any_kind_of_thing_with_a_rarity(self):                                            # LIB-18
        lines = (("Weir Cup", "Very rare wondrous item", "Very Rare", False), ("Bell Rope", "Rope, rare", "Rare", False), ("Moss Book", "Tome, uncommon (requires attunement)", "Uncommon", True),
                 ("Oar Sword", "Longsword, legendary (requires attunement)", "Legendary", True), ("Lamp Mask", "Mask, rare", "Rare", False), ("Ash Vial", "Poison, uncommon", "Uncommon", False))
        p = self.sheet(312)
        p.title("Magic Items", 22)
        for name, line, _, _ in lines:
            p.title(name, 13)
            p.italic(line)
            p.text(p.w.rule())
        got = read(p.key())
        self.assertEqual([(x["title"], x["record"]["rarity"], x["record"]["attunement"]) for x in got["files"]["magic_item"]], [(a, c, d) for a, _, c, d in lines])

    def test_rare_metals_in_a_sentence_are_no_item(self):                                      # LIB-18
        p = self.sheet(313)
        p.title("The Tale of the Ring", 20)
        p.text(p.w.prose(3))
        for name, text in (("The Vault", "Ring, Rare Metals and other finds lay about. "), ("The Forge", "Weapons, rare and terrible, hung on every wall. ")):
            p.title(name, 14)
            p.text(text + p.w.prose(2))
        self.assertEqual(names(read(p.key()), "magic_item"), [])

    def test_the_levels_of_a_companion_are_no_subclass(self):                                  # LIB-17
        p = self.sheet(314)
        p.title("Friends of the Road", 20)
        p.text(p.w.prose(2))
        pdf_kinds.monster(p, "Hedge Pup", kind="Small beast, unaligned")
        p.title("Hedge Pup Levels", 14)
        for name, level in (("Bite Harder", 3), ("Run Faster", 6), ("Bark Louder", 10)):
            p.title(name, 12, label=f"Level {level}: ")
            p.text(p.w.rule())
        got = read(p.key())
        self.assertEqual((names(got, "subclasses"), names(got, "monster")), ([], ["Hedge Pup"]))
        words = str(got["files"])
        for name in ("Bite Harder", "Run Faster", "Bark Louder"):
            self.assertIn(name, words)

    def test_new_rules_in_a_story_are_none_of_the_game(self):                                  # LIB-23
        p = self.sheet(315)
        p.title("The Two Kings", 20)
        p.text(p.w.prose(3))
        p.title("The New Rules of the House", 14)
        p.text("The king made a new law for the kitchen, and nobody was glad. " + p.w.prose(3))
        p.title("New Actions of the Guild", 14)
        p.text(p.w.prose(4))
        self.assertEqual(names(read(p.key()), "rule"), [])


class BesideTheName(Case):
    """LIB-12 and LIB-22: a book that prints the challenge beside the name, no scores, and spells in rings."""

    def creature(self, p, name, cr, kind, talk=True):
        p.title(f"{name}   CR {cr}", 9.5)
        p.italic(kind)
        p.text("Armor Class 13 (natural armor)", "Hit Points 25", "Speed 30 ft.", "Perception 13 Stealth 14", "Senses darkvision 60 ft.", "Languages Common")
        p.rows([("STR", "DEX", "CON", "INT", "WIS", "CHA"), ("-2", "+4", "+1", "-3", "+1", "-2")], (0, 34, 68, 102, 136, 170))
        p.run_in("Reed Step", "The lurk leaves no track in the reeds.")
        p.title("ACTIONS", 9)
        p.run_in("Bite", "Melee Weapon Attack: +4 to hit, reach 5 ft., one target. Hit: 5 (1d6 + 2) piercing damage.")

    def test_a_creature_is_named_by_its_name(self):
        p = Sheet(320, cols=2, size=9.5)
        p.title("Monsters", 24)
        p.text(p.w.prose(3))
        folk = (("Reed Lurk", "1/2", "Small Beast"), ("Weir Captain", "3", "Medium Humanoid (Any Lineage)"), ("Kiln Hound", "10", "Large Fiend (Demon)"))
        for name, cr, kind in folk:
            p.title(name.split()[1] + "s of the Weir", 18)
            p.text(p.w.prose(3))
            self.creature(p, name, cr, kind)
        got = read(p.key())
        self.assertEqual([(m["title"], m["record"]["crText"], m["record"]["size"]) for m in got["files"]["monster"]], [(n, c, k.split()[0]) for n, c, k in folk])
        m = one(got, "monster", "Weir Captain")
        self.assertEqual((m["record"]["ac"], m["record"]["hp"], m["record"]["speed"], m["record"]["languages"]), (13, 25, "30 ft.", "Common"))
        self.assertEqual([e["name"] for e in m["record"]["traits"] + m["record"]["actions"]], ["Reed Step", "Bite"])
        self.assertEqual((m["record"]["abilities"], m["missing"]), ({}, ["ability scores"]))
        self.assertIn("Ability modifiers: STR -2, DEX +4", m["text"])

    def test_a_name_at_the_head_of_a_page(self):
        p = Sheet(321, size=10)
        p.title("Monsters", 24)
        p.text(p.w.prose(3))
        for n, name in enumerate(("Reed Lurk", "Weir Captain", "Kiln Hound", "Salt Crab")):
            p.c.showPage()
            p.y = 792 - 40
            self.creature(p, name, str(n + 1), "Medium Humanoid (Any Lineage)")
            p.text(p.w.prose(4))
        self.assertEqual(names(read(p.key()), "monster"), ["Reed Lurk", "Weir Captain", "Kiln Hound", "Salt Crab"])

    def test_spells_in_rings_of_a_source(self):
        p = Sheet(322, cols=2, size=9.5)
        p.title("Spells", 24)
        spells = (("Reed Dart", "Arcane Cantrip (Evocation)", 0, "evocation"), ("Salt Ward", "3rd-Ring Arcane (Abjuration)", 3, "abjuration"),
                  ("Kiln/Weir Sight", "2nd-Ring Arcane and Divine (Divination)", 2, "divination"))
        for name, line, _, _ in spells:
            p.title(name.upper(), 10)
            p.text(line, "Casting Time: 1 action", "Range: 60 feet", "Components: V, S", "Duration: Instantaneous", p.w.rule())
        got = read(p.key())
        self.assertEqual([(x["title"], x["record"]["level"], x["record"]["school"].lower()) for x in got["files"]["spell"]], [(a, c, d) for a, _, c, d in spells])


@unittest.skipUnless(READY and shutil.which("node"), "node, or the PDF packages, are not installed")
class IntoTheApp(Case):
    """LIB-12 and LIB-24: what is kept from a book is what the reader of PDFs found, and not its text read once more."""

    def app(self, rows):
        out = subprocess.run([shutil.which("node"), "--input-type=module", "-e", """
import { pathToFileURL } from 'node:url';
const { parseBlock } = await import(pathToFileURL(process.argv[1] + '/app/homebrew/parse-content.js').href);
let text = ''; for await (const x of process.stdin) text += x;
console.log(JSON.stringify(JSON.parse(text).map(([kind, block]) => parseBlock(kind, block, { source: { document: 'weir', page: 7 } }))));""", str(ROOT)],
                             input=json.dumps(rows), capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr[-800:])
        return json.loads(out.stdout)

    def test_a_creature_without_scores_is_kept_and_what_is_missing_is_named(self):
        p = Sheet(323, cols=2, size=9.5)
        p.title("Monsters", 24)
        p.text(p.w.prose(3))
        BesideTheName.creature(self, p, "Reed Lurk", "5", "Small Beast")
        got = self.app([["monster", x] for x in read(p.key())["files"]["monster"]])[0]
        self.assertEqual((got["ok"], got["missing"], got["record"]["name"], got["record"]["cr"]), (True, ["ability scores"], "Reed Lurk", 5))
        self.assertEqual(([t["name"] for t in got["record"]["traits"]], got["record"]["source"]), (["Reed Step"], {"document": "weir", "page": 7}))

    def test_a_spell_keeps_its_classes_and_its_material(self):                                # LIB-24
        p = Sheet(324, cols=2, size=9.5)
        p.title("Spells", 24)
        p.title("Salt Ward", 12)
        p.text("Level 3 Abjuration (Cleric, Ranger)", "Casting Time: Action", "Range: 60 feet", "Components: V, S, M (a pinch of grey salt)", "Duration: 1 hour", p.w.rule())
        r = self.app([["spell", x] for x in read(p.key())["files"]["spell"]])[0]["record"]
        self.assertEqual((r["classes"], r["material"], r["range"], r["level"]), (["Cleric", "Ranger"], "a pinch of grey salt", "60 feet", 3))

    def test_the_text_alone_gives_traits_saves_and_the_whole_of_the_experience(self):
        text = ("Reed Lurk\nSmall beast, unaligned\nArmor Class 13\nHit Points 25 (4d8 + 7)\nSpeed 30 ft.\nSTR DEX CON INT WIS CHA\n10 (+0) 14 (+2) 12 (+1) 3 (-4) 10 (+0) 5 (-3)\n"
                "Saving Throws Dex +5, Wis +3\nChallenge 10 (5,900 XP)\nReed Step. The lurk leaves no track.\nActions\nBite. Melee Weapon Attack: +4 to hit.")
        r = self.app([["monster", {"title": "Reed Lurk", "text": text, "page": 1}]])[0]["record"]
        self.assertEqual((r["xp"], [t["name"] for t in r["traits"]], [t["name"] for t in r["actions"]]), (5900, ["Reed Step"], ["Bite"]))
        self.assertEqual((r["abilities"]["dex"]["save"], r["abilities"]["wis"]["save"], r["abilities"]["con"]["save"]), (5, 3, 1))

    def test_a_ranger_is_no_range(self):
        text = "1st-level evocation (Druid, Ranger)\nCasting Time: 1 action\nRange: 60 feet\nComponents: V\nDuration: Instantaneous\nA reed leaps up."
        self.assertEqual(self.app([["spell", {"title": "Reed Dart", "text": text, "page": 1}]])[0]["record"]["range"], "60 feet")


if __name__ == "__main__":
    unittest.main()
