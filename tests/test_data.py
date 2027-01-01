"""The bundled rules data, held to what its own text says.

Each check here is a slip that reached a table once: a +1 weapon priced like a
+3 one, a spell with no components, a dragon worth nothing, a pack that weighed
nothing, a starting kit naming a thing no list had. The files are made by
tools/srd_convert.py, so its readers are tested on a few lines of the source
as well: running it again must not bring any of them back.
"""
from __future__ import annotations

import json
import re
import unittest

from tests._harness import ROOT   # puts tools/ on the path
import srd_convert as srd

DATA = ROOT / "app" / "data" / "compendium"
RARITIES = {"Common", "Uncommon", "Rare", "Very Rare", "Legendary", "Artifact"}


def load(name: str):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


class Data(unittest.TestCase):
    def test_what_a_class_brings_beside_another_is_read(self):
        """The list itself is played in tests/test_second_class.py."""
        head = "#### As a Multiclass Character\n\n• Gain "
        for said, want in (("the following traits from the Core Fighter Traits table: Hit Point Die, proficiency with Martial weapons, and training with Light and Medium armor and Shields.\n", ("Martial weapons", "Light and Medium armor and Shields", "None")),
                           ("the following traits from the Core Rogue Traits table: Hit Point Die, proficiency in one skill of your choice from the Rogue's skill list, proficiency with Thieves' Tools, and training with Light armor.\n", ("None", "Light armor", "Thieves' Tools")),
                           ("the following traits from the Core Bard Traits table: Hit Point Die, proficiency in one skill of your choice, proficiency with one Musical Instrument of your choice, and training with Light armor.\n", ("None", "Light armor", "Choose 1 Musical Instrument")),
                           ("the Hit Point Die from the Core Wizard Traits table.\n", ("None", "None", "None"))):
            got = srd.as_second(head + said + "- Gain the level 1 features, with training with Heavy armor.")
            self.assertEqual((got["weaponProficiencies"], got["armorTraining"], got["toolProficiencies"]), want)
        self.assertEqual([c["id"] for c in load("classes") if not c.get("asSecond")], [])

    def test_no_id_is_used_twice(self):
        equipment = load("equipment")
        lists = {n: load(n) for n in ("spells", "monsters", "magic-items", "feats")}
        lists["equipment"] = equipment["weapons"] + equipment["armor"] + equipment["gear"]
        for name, records in lists.items():
            ids = [r["id"] for r in records]
            self.assertEqual(sorted({i for i in ids if ids.count(i) > 1}), [], name)

    def test_every_magic_item_is_one_version_with_a_rarity(self):
        items = load("magic-items")
        self.assertEqual([i["name"] for i in items if i["rarity"] not in RARITIES], [])
        self.assertEqual([i["name"] for i in items if "+1, +2" in i["name"]], [])
        rarity = {i["name"]: i["rarity"] for i in items}
        for stem, first in (("Weapon", "Uncommon"), ("Ammunition", "Uncommon"),
                            ("Shield", "Uncommon"), ("Wand of the War Mage", "Uncommon"),
                            ("Armor", "Rare")):
            order = ["Uncommon", "Rare", "Very Rare", "Legendary"]
            at = order.index(first)
            self.assertEqual([rarity[f"{stem}, +{n}"] for n in (1, 2, 3)], order[at:at + 3], stem)

    def test_the_old_ids_still_mean_something(self):
        items = load("magic-items")
        self.assertEqual({i["replaces"] for i in items if "replaces" in i}, {
            "ammunition-1-2-or-3", "armor-1-2-or-3", "shield-1-2-or-3", "weapon-1-2-or-3",
            "wand-of-the-war-mage-1-2-or-3", "belt-of-giant-strength", "feather-token",
            "figurine-of-wondrous-power", "ioun-stone", "potion-of-giant-strength",
            "potions-of-healing", "spell-scroll"})
        self.assertEqual({i["replaces"] for i in items if "replaces" in i}
                         & {i["id"] for i in items}, set())

    def test_every_spell_says_what_casting_it_takes(self):
        spells = load("spells")
        self.assertEqual([s["name"] for s in spells
                          if not re.fullmatch(r"[VSM](, [SM])*", s["components"])], [])
        self.assertEqual([s["name"] for s in spells
                          if ("M" in s["components"]) != bool(s["material"])], [])
        self.assertEqual([s["name"] for s in spells if "**Component" in s["text"]], [])

    def test_a_spells_head_holds_its_head_and_no_text(self):
        """LIB-27: eleven spells had their first paragraph in the duration."""
        for s in load("spells"):
            first = s["text"].split("\n")[0]
            for key in ("castingTime", "range", "components", "material", "duration"):
                with self.subTest(s["name"], key=key):
                    value = s[key] or ""
                    self.assertNotIn("\n", value)
                    self.assertFalse(first in value or (len(value) > 40 and value in s["text"]), value)
            with self.subTest(s["name"], key="how long"):
                self.assertRegex(s["duration"], r"^(Instantaneous|Special|Until dispelled( or triggered)?|((Concentration, u|U)p to )?\d+ (round|minute|hour|day)s?)$")
                self.assertEqual(s["concentration"], s["duration"].startswith("Concentration"))
                self.assertGreater(len(first), 20, "a spell says what it does")

    def test_the_table_of_reincarnate_counts_from_one_to_ten(self):
        text = next(s["text"] for s in load("spells") if s["id"] == "reincarnate")
        table = re.search(r"1d10\nSpecies\n(.*?)\n\nThe reincarnated", text, re.S).group(1)
        rows = [r.split("\n") for r in table.strip().split("\n\n")]
        self.assertEqual([r[0] for r in rows], [str(n) for n in range(1, 11)])
        self.assertEqual([r[1] for r in rows][::3], ["Roll again.", "Elf", "Halfling", "Tiefling"])

    def test_every_monster_has_its_xp(self):
        xp = {m["name"]: m["xp"] for m in load("monsters")}
        self.assertEqual([n for n, v in xp.items() if v is None], [])
        self.assertEqual([xp["Gold Dragon Wyrmling"], xp["Silver Dragon Wyrmling"],
                          xp["White Dragon Wyrmling"], xp["Young White Dragon"]],
                         [700, 450, 450, 2300])

    def test_gear_weighs_what_the_table_in_its_own_text_says(self):
        gear = {g["name"]: g for g in load("equipment")["gear"]}
        table = gear["Ammunition"]["text"].split("**Adventuring Gear**")[1].split("**")[0]
        rows = [r.split("\n") for r in table.strip().split("\n\n")][1:]
        self.assertGreater(len(rows), 75)
        for name, weight, _ in rows:
            if name.startswith("Spell Scroll"):
                continue   # a magic item, and it weighs nothing
            with self.subTest(name):
                said = gear[name]["weight"]
                if weight in ("--", "Varies"):
                    self.assertIsNone(said)
                else:
                    whole, half = re.match(r"(\d+(?!/))?\s*(1/2)?", weight).groups()
                    # A number a sheet can add up: "1/2" read as 1 is twice the weight.
                    self.assertEqual(float(said.split()[0]),
                                     int(whole or 0) + (0.5 if half else 0))

    def test_arrows_are_counted_singly_and_sold_by_the_twenty(self):
        arrow = next(g for g in load("equipment")["gear"] if g["name"] == "Arrow")
        self.assertEqual((arrow["costCp"], arrow["weight"]), (5, "0.05 lb."))
        self.assertEqual(arrow["bundle"], {"name": "Arrows (20)", "costCp": 100, "weight": "1 lb."})


class Converter(unittest.TestCase):
    def test_a_spells_text_right_under_its_duration(self):
        md = """### Ember Knock

_Level 2 Evocation (Bard)_

**Casting Time:** Action
**Range:** 60 feet
**Component:** V
**Duration:** Concentration, up to 1 minute
A door of your choice glows.

Roll on the table.

<table>
  <tr><th>1d4</th><th>Glow</th><th>1d4</th><th>Glow</th></tr>
  <tr><td>1</td><td>Red</td><td>3</td><td>Blue</td></tr>
  <tr><td>2</td><td>Green</td><td>4</td><td>White</td></tr>
</table>
"""
        [s] = srd.parse_spells(srd.split_blocks(md, "x.md"))
        self.assertEqual((s["duration"], s["concentration"], s["components"]), ("Concentration, up to 1 minute", True, "V"))
        self.assertTrue(s["text"].startswith("A door of your choice glows.\n\nRoll on the table."))
        self.assertEqual(s["text"].split("table.")[1].split(), "1d4 Glow 1 Red 2 Green 3 Blue 4 White".split())

    def test_a_version_for_each_rarity(self):
        got = srd.parse_magic_items(srd.split_blocks(
            "#### Weapon, +1, +2, or +3\n\n"
            "_Weapon (Any Simple or Martial), Uncommon (+1), Rare (+2), or Very Rare (+3)_\n\nText.\n\n"
            "#### Stone\n\n_Wondrous Item, Rarity Varies_\n\nLead.\n\n"
            "_Red (Rare)._ Hot.\n\n_Blue (Legendary)_. Cold.\n", "t"))
        self.assertEqual([(i["id"], i["rarity"], i["replaces"]) for i in got], [
            ("weapon-1", "Uncommon", "weapon-1-2-or-3"), ("weapon-2", "Rare", "weapon-1-2-or-3"),
            ("weapon-3", "Very Rare", "weapon-1-2-or-3"),
            ("stone-red", "Rare", "stone"), ("stone-blue", "Legendary", "stone")])
        self.assertEqual(got[4]["text"], "Lead.\n\nCold.")

    def test_the_odd_ways_the_source_writes_things(self):
        self.assertEqual(srd.parse_cr("**CR** 3 (700 XP; PB +2)")["xp"], 700)
        self.assertEqual(srd.parse_cr("**CR** 10 (XP 5,900, or 7,200 in lair; PB +4)")["xp"], 5900)
        self.assertEqual([srd.pounds(srd.norm(w)) for w in ("58½ lb.", "½ lb.", "5 lb. (full)", "—")],
                         ["58.5 lb.", "0.5 lb.", "5 lb. (full)", None])
        spell = srd.parse_spells(srd.split_blocks(
            "#### Jump\n\n_Level 1 Transmutation (Druid)_\n\n**Casting Time:** Action\n\n"
            "**Component:** V, S, M (a leg)\n\n**Duration:** 1 minute\n\nHop.\n", "t"))[0]
        self.assertEqual((spell["components"], spell["material"], spell["text"]),
                         ("V, S, M", "a leg", "Hop."))


if __name__ == "__main__":
    unittest.main()
