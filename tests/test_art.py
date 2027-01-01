"""The pixel art of the player's screens: every picture is here, small, listed offline, and gives nothing away."""
import json
import re
import struct
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "app/assets/art"


def node(code, given=None):
    done = subprocess.run(["node", "--input-type=module", "-e", code], cwd=ROOT, input=json.dumps(given), capture_output=True, text=True, encoding="utf-8", timeout=60)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


def size(path):
    return list(struct.unpack(">II", path.read_bytes()[16:24]))


class Pictures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = node("""globalThis.document = { documentElement: { dataset: {} } };
          const { ART } = await import('./app/ui/art.js'); console.log(JSON.stringify(ART));""")

    def test_the_list_and_the_files_are_the_same(self):
        named = {f"{s}/{n}.png": [w, h] for s, (w, h, names) in self.table.items() for n in names}
        there = {p.relative_to(ART).as_posix(): size(p) for p in ART.rglob("*") if p.is_file()}
        self.assertEqual(named, there)

    def test_all_of_them_work_offline(self):
        shell = set(re.findall(r"^  '\./(assets/art/[^']+)',$", (ROOT / "app/sw.js").read_text(), re.M))
        there = {p.relative_to(ROOT / "app").as_posix() for p in ART.rglob("*.png")}
        self.assertEqual(shell, there)

    def test_they_stay_small(self):
        files = [p for p in ART.rglob("*.png") if p.parent.name != "fights"]
        self.assertLess(sum(p.stat().st_size for p in files), 400 * 1024)
        self.assertEqual([p.name for p in files if p.stat().st_size > 6 * 1024], [])
        # Behind a fight they fill the screen, so they have a limit of their own: for 16 of them in the end.
        large = list((ART / "fights").glob("*.png"))
        self.assertLess(sum(p.stat().st_size for p in large), 700 * 1024)
        self.assertEqual([p.name for p in large if p.stat().st_size > 48 * 1024], [])

    def test_every_place_of_a_fight_has_a_picture(self):
        got = node("""globalThis.document = { documentElement: { dataset: {} } };
          const { ART, FIGHT_PLACES } = await import('./app/ui/art.js'); console.log(JSON.stringify([Object.keys(FIGHT_PLACES), [...ART.fights[2], ...ART.lands[2]]]));""")
        self.assertEqual(set(got[0]), set(got[1]))

    def test_each_says_how_it_was_made(self):
        told = json.loads((ROOT / "docs/art-sources.json").read_text())
        there = {p.relative_to(ART).with_suffix("").as_posix() for p in ART.rglob("*.png")}
        self.assertEqual(there, set(told["pictures"]))
        self.assertEqual(set(told["pictures"].values()), set(told["orders"]))

    def test_only_people_of_the_free_rules(self):
        text = json.dumps(json.loads((ROOT / "app/data/compendium/species.json").read_text())).lower()
        for name in self.table["species"][2]:
            self.assertIn(name.rsplit("-", 1)[0], text)

    def test_every_class_condition_and_school_has_one(self):
        from_app = node("""const { CLASSES } = await import('./app/ui/classes.js'); console.log(JSON.stringify(Object.keys(CLASSES)));""")
        self.assertEqual(sorted(from_app), sorted(self.table["class"][2]))

    def test_every_deed_has_a_medal_and_every_medal_a_deed(self):
        src = (ROOT / "app/ui/art.js").read_text()
        medals = dict(re.findall(r"(\w+): '(\w+)'", src[src.index("const DEEDS"):src.index("export const deedArt")]))
        deeds = set(re.findall(r"\bid: '(\w+)'", (ROOT / "app/core/deeds.js").read_text()))
        self.assertEqual(set(medals), deeds)
        self.assertEqual(set(medals.values()), set(self.table["deeds"][2]))


class Things(unittest.TestCase):
    def kinds(self, items):
        return node("""const { itemKind } = await import('./app/core/itemkind.js');
          const { readFileSync } = await import('node:fs');
          console.log(JSON.stringify(JSON.parse(readFileSync(0)).map((i) => itemKind(i))));""", items)

    def test_every_thing_of_the_rules_has_a_picture(self):
        data = ROOT / "app/data/compendium"
        gear = json.loads((data / "equipment.json").read_text())
        items = [*gear["weapons"], *gear["armor"], *gear["gear"], *json.loads((data / "magic-items.json").read_text())]
        there = {p.stem for p in (ART / "items").iterdir()}
        kinds = self.kinds(items)
        self.assertEqual(set(kinds), there)
        armour = {k for i, k in zip(items, kinds) if i in gear["armor"]}
        self.assertEqual(armour, {"armor-light", "armor-medium", "armor-heavy", "shield"})

    def test_a_name_says_what_it_is(self):
        want = {"Longsword": "sword", "Greatsword": "greatsword", "Dagger": "dagger", "Crossbow Bolt": "arrows", "Light Crossbow": "crossbow",
                "Ring Mail": "armor-heavy", "Ring of the Ram": "ring", "Case, Map or Scroll": "scroll", "Thieves\u2019 Tools": "tools",
                "Oil of Sharpness": "bottle", "Priest's Pack": "pack", "Wand of Lightning Bolts": "wand", "Lantern, Hooded": "lantern", "Glimmerthing": "trinket"}
        self.assertEqual(self.kinds([{"name": n} for n in want]), list(want.values()))

    def test_what_nobody_named_gives_nothing_away(self):
        true = {"kind": "Weapon", "category": "Heavy Armor"}
        for sign in ({"veil": "Sword of Doom"}, {"veiled": True}):
            with self.subTest(sign):
                self.assertEqual(self.kinds([{**true, **sign, "name": n} for n in ("A strange thing", "Strange ring", "Unmarked vial")]),
                                 ["trinket", "ring", "bottle"])


if __name__ == "__main__":
    unittest.main()
