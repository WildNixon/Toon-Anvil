"""A worn item does what it says: in the engine, on the sheet, on the DM's table.

The rules of the items are a data file written by hand, so the first tests hold
each line of it to the item's own text. The engine is then asked through the
G1 collector (tools/g1_collect.mjs), which imports the shipped modules in node:
what it writes is held to a reading of the SRD made here, not to the app's.
The last tests open a browser: the pack row's word, the Attune button's
refusal, the DM's party table.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import tests.test_link as link
from tests.test_link import Browser, hero

ROOT = Path(__file__).resolve().parent.parent
ABILITIES = ["str", "dex", "con", "int", "wis", "cha"]
NAMES = {"str": "Strength", "dex": "Dexterity", "con": "Constitution", "int": "Intelligence",
         "wis": "Wisdom", "cha": "Charisma"}
NODE = shutil.which("node")


def data(rel):
    return json.loads((ROOT / "app" / "data" / rel).read_text(encoding="utf-8"))


class TheDataFile(unittest.TestCase):
    """item-effects.json says no more than each item's own text."""

    def setUp(self):
        self.rules = data("item-effects.json")["items"]
        self.books = {m["id"]: m for m in data("compendium/magic-items.json")}

    def test_every_key_is_an_item_of_the_book(self):
        self.assertEqual([k for k in self.rules if k not in self.books], [])
        self.assertEqual(len(self.rules), 25)

    def test_each_rule_is_in_the_items_own_words(self):
        for key, effects in self.rules.items():
            text = self.books[key]["text"]
            for e in effects:
                with self.subTest(item=key, rule=e["type"]):
                    if e["type"] == "ac_bonus":
                        self.assertRegex(text, rf"\+{e['value']} bonus to Armor Class")
                        self.assertIs(e["needsArmor"], False)
                        if "no armor and using no Shield" in text:
                            self.assertEqual(e.get("unless"), "armor or shield")
                        else:
                            self.assertNotIn("unless", e)
                    elif e["type"] == "save_bonus":
                        self.assertRegex(text, rf"\+{e['value']} bonus to [^.]*saving throws")
                    elif e["type"] == "ability_set":
                        name = NAMES[e["ability"]]
                        self.assertRegex(text, rf"{name} is {e['value']} while|{name[:3]}\.: {e['value']}\b")
                    elif e["type"] == "ability_increase":
                        ((ability, add),) = e["add"].items()
                        self.assertIn(f"{NAMES[ability]} increases by {add}, to a maximum of {e['max']}", text)
                    elif e["type"] == "ac_formula":
                        self.assertIn(f"base Armor Class is {e['base']} plus your {NAMES[e['ability']]} modifier", text)
                    elif e["type"] == "advantage_rule":
                        self.assertIn("Advantage on", text)
                    else:
                        self.fail(f"a kind of rule this test does not know: {e['type']}")

    def test_no_item_of_the_book_with_such_a_plain_line_is_left_out(self):
        # The same sentences, looked for in every item: one found outside the file is a thing forgotten.
        plain = re.compile(r"You gain a \+\d bonus to Armor Class( and saving throws)? while"
                           r"|Your (Strength|Constitution|Intelligence) is \d+ while you wear")
        # Armour's own +1 (Elven Chain) is the pack entry's bonus, as any magic armour's is.
        found = {m["id"] for m in self.books.values() if plain.search(m["text"]) and m["kind"] != "Armor"}
        self.assertEqual(sorted(found - set(self.rules)), [])

    def test_the_new_files_are_in_the_shell(self):
        shell = (ROOT / "app" / "sw.js").read_text(encoding="utf-8")
        self.assertIn("'./core/items.js',", shell)
        self.assertIn("'./data/item-effects.json',", shell)


def mod(score):
    return (score - 10) // 2


# What each item gives, read from its text for this test: (to Armor Class, to every save).
BONUS = {"cloak-of-protection": (1, 1), "ring-of-protection": (1, 1), "ioun-stone-protection": (1, 0),
         "scarab-of-protection": (1, 0), "staff-of-power": (2, 2), "robe-of-stars": (0, 1), "luck-blade": (0, 1),
         "stone-of-good-luck-luckstone": (0, 1)}
SETS = {"gauntlets-of-ogre-power": ("str", 19), "amulet-of-health": ("con", 19), "headband-of-intellect": ("int", 19),
        "belt-of-giant-strength-hill": ("str", 21), "belt-of-giant-strength-frost-or-stone": ("str", 23),
        "belt-of-giant-strength-fire": ("str", 25), "belt-of-giant-strength-cloud": ("str", 27),
        "belt-of-giant-strength-storm": ("str", 29)}
RAISES = {"ioun-stone-strength": "str", "ioun-stone-agility": "dex", "ioun-stone-fortitude": "con",
          "ioun-stone-intellect": "int", "ioun-stone-insight": "wis", "ioun-stone-leadership": "cha",
          "belt-of-dwarvenkind": "con"}
OTHER = {"bracers-of-defense", "robe-of-the-archmagi"}


def truth(row):
    """Scores, Armor Class and saves by the 2024 rules and the items' text, from the row's own case."""
    worn = {i["id"]: i for i in row["items"] if i["equipped"] and (not i["needs_attunement"] or i["attuned"])}
    scores = dict(row["hero"]["scores"])
    for key in worn:
        if key in RAISES:
            a = RAISES[key]
            scores[a] = max(scores[a], min(20, scores[a] + 2))
    for key, item in worn.items():
        for a, v in [SETS[key]] if key in SETS else []:
            scores[a] = max(scores[a], v)
        for rule in item["custom"] or []:
            if rule["type"] == "ability_set":
                scores[rule["ability"]] = max(scores[rule["ability"]], rule["value"])
    dex = mod(scores["dex"])
    if row["armor"]:
        said = row["armor"]["ac"]
        ac = int(re.match(r"\d+", said).group()) + row["armor"]["bonus"]
        if "Dex" in said:
            ac += min(dex, 2) if "max 2" in said else dex
    else:
        ac = (15 if "robe-of-the-archmagi" in worn else 10) + dex
    if row["shield"]:
        ac += 2 + row["shield"]["bonus"]
    save = 0
    for key, item in worn.items():
        ac += BONUS.get(key, (0, 0))[0]
        save += BONUS.get(key, (0, 0))[1]
        if key == "bracers-of-defense" and not row["armor"] and not row["shield"]:
            ac += 2
        for rule in item["custom"] or []:
            if rule["type"] == "ac_bonus" and (row["armor"] or rule.get("needsArmor") is False):
                ac += rule["value"]
            if rule["type"] == "save_bonus":
                save += rule["value"]
    pb = row["hero"]["proficiency_bonus"]
    saves = {a: mod(scores[a]) + (pb if a in row["hero"]["save_proficiencies"] else 0) + save for a in ABILITIES}
    counted = sorted(k for k, i in worn.items() if k in BONUS or k in SETS or k in RAISES or k in OTHER or i["custom"])
    return scores, ac, saves, counted


def collect(folder, broken=None):
    env = {**os.environ, "GYM_RUN_DIR": str(folder)}
    env.pop("G1_BREAK", None)
    if broken:
        env["G1_BREAK"] = broken
    return subprocess.run([NODE, str(ROOT / "tools" / "g1_collect.mjs")], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=120)


def rows(folder, name):
    return [json.loads(line) for line in (Path(folder) / name).read_text(encoding="utf-8").splitlines()]


@unittest.skipUnless(NODE, "node is not installed")
class TheEngine(unittest.TestCase):
    """derive(), partyRow(), setItemRules() and canAttune(), asked through the collector."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="toon-anvil-test-g1-"))
        cls.ran = collect(cls.dir / "run")
        cls.effects = rows(cls.dir / "run", "effects.jsonl") if cls.ran.returncode == 0 else []

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def book_rows(self):
        self.assertEqual(self.ran.returncode, 0, self.ran.stderr[-600:])
        self.assertNotIn("error", self.effects[0], self.effects[0])
        # A DM's own item reaches a pack with its rules through carry() in stock.js, which is another test's.
        return [r for r in self.effects if not any(i["custom"] for i in r["items"])]

    def test_it_writes_every_file_and_the_same_rows_twice(self):
        self.assertEqual(self.ran.returncode, 0, self.ran.stderr[-600:])
        again = collect(self.dir / "again")
        self.assertEqual(again.returncode, 0, again.stderr[-600:])
        names = ["effects.jsonl", "custom.jsonl", "attune.jsonl", "charges.jsonl", "potions.jsonl",
                 "shelf.jsonl", "give.jsonl"]
        manifest = json.loads((self.dir / "run" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(manifest["rows"]), sorted(names))
        self.assertEqual((manifest["contract"], manifest["break"]), ("G1", None))
        for name in names:
            self.assertEqual((self.dir / "run" / name).read_text(encoding="utf-8"),
                             (self.dir / "again" / name).read_text(encoding="utf-8"), name)
            self.assertEqual(manifest["rows"][name], len(rows(self.dir / "run", name)))

    def test_the_sheet_and_the_party_table_hold_what_the_text_says(self):
        checked = 0
        for row in self.book_rows():
            scores, ac, saves, counted = truth(row)
            with self.subTest(row=row["id"], items=[i["id"] for i in row["items"]]):
                self.assertEqual(row["derived"]["scores"], scores)
                self.assertEqual(row["derived"]["ac"], ac)
                self.assertEqual(row["derived"]["saves"], saves)
                self.assertEqual(row["party"], {"ac": ac, "saves": saves})
                self.assertEqual(sorted(row["derived"]["counted"]), counted)
                checked += 1
        self.assertGreaterEqual(checked, 64)

    def test_the_cases_move_the_numbers(self):
        # A reading that agreed with an engine that ignored every item would prove nothing.
        moved = [r for r in self.book_rows()
                 if r["derived"]["scores"] != r["hero"]["scores"] or r["derived"]["counted"]]
        self.assertGreaterEqual(len(moved), 40)
        every = {i for r in self.book_rows() for i in r["derived"]["counted"]}
        self.assertEqual(sorted(every), sorted(set(BONUS) | set(SETS) | set(RAISES) | OTHER))

    def test_two_of_one_named_item_count_once(self):
        twice = [r for r in self.book_rows() if len(r["items"]) == 2 and r["items"][0]["id"] == r["items"][1]["id"]
                 and all(i["equipped"] and i["attuned"] for i in r["items"])]
        self.assertGreaterEqual(len(twice), 6)
        for row in twice:
            self.assertEqual(row["derived"]["counted"], [row["items"][0]["id"]], row["id"])
            self.assertEqual(row["derived"]["attuned"], 2, row["id"])

    def test_a_thing_not_worn_or_not_attuned_changes_nothing_and_says_why(self):
        whys = set()
        for row in self.book_rows():
            for miss in row["derived"]["not_counted"]:
                whys.add(miss["why"])
                item = next(i for i in row["items"] if i["id"] == miss["id"])
                if miss["why"] == "not attuned":
                    self.assertTrue(item["equipped"] and item["needs_attunement"] and not item["attuned"], row["id"])
                if miss["why"] == "not equipped":
                    self.assertFalse(any(i["equipped"] for i in row["items"] if i["id"] == miss["id"]), row["id"])
        self.assertEqual(whys, {"not attuned", "not equipped", "no effect"})

    def test_the_editor_keeps_a_good_rule_and_refuses_a_bad_one(self):
        def good(e):
            whole = type(e.get("value")) is int
            if e["type"] in ("ac_bonus", "save_bonus"):
                return whole and 1 <= e["value"] <= 5
            return e["type"] == "ability_set" and whole and 1 <= e["value"] <= 30 and e.get("ability") in ABILITIES
        asked = rows(self.dir / "run", "custom.jsonl")
        self.assertGreaterEqual(len(asked), 18)
        for row in asked:
            want = all(good(e) for e in row["asked"])
            with self.subTest(row=row["id"], asked=row["asked"]):
                self.assertEqual(row["accepted"], want)
                self.assertEqual(row["kept"], row["asked"] if want else row["item"]["rules"])
                self.assertEqual(bool(row["problems"]), not want)
                for kind in ("ac_bonus", "save_bonus", "ability_set"):
                    self.assertIn(kind, row["offered"])
        self.assertTrue(any(r["accepted"] for r in asked) and not all(r["accepted"] for r in asked))

    def test_attunement_asks_who_may_before_how_many(self):
        casters = {"bard", "cleric", "druid", "paladin", "ranger", "sorcerer", "warlock", "wizard"}
        asked = rows(self.dir / "run", "attune.jsonl")
        seen = set()
        for row in asked:
            note, who = row["item"]["note"], row["hero"]
            if not row["item"]["needs_attunement"]:
                want = "no_attunement"
            else:
                may, kind = True, "class"
                if note and "Spellcaster" in note:
                    may, kind = who["class"] in casters, "spellcaster"
                elif note and "Dwarf" in note:
                    may = who["species"] == "Dwarf" or any(b["id"] == "belt-of-dwarvenkind" for b in row["attuned_before"])
                    kind = "species"
                elif note:
                    may = who["class"].capitalize() in re.findall(r"[A-Z][a-z]+", note)
                want = kind if not may else "limit" if len(row["attuned_before"]) >= row["limit"] else "ok"
            seen.add(want)
            with self.subTest(row=row["id"], hero=who, item=row["item"]["id"]):
                self.assertEqual(row["reason"], want)
                self.assertEqual(row["answer"], "accepted" if want == "ok" else "refused")
                self.assertEqual(row["attuned_after"], want == "ok")
                if want in ("class", "species"):
                    for word in re.findall(r"\b(?!Creature|Attuned)[A-Z][a-z]+", note):
                        self.assertIn(word, row["says"])
                if want == "ok":
                    self.assertEqual(row["says"], "")
        self.assertEqual(seen, {"ok", "class", "spellcaster", "species", "limit", "no_attunement"})
        noted = {m["id"] for m in data("compendium/magic-items.json") if m.get("attunementNote")}
        for answer in ("accepted", "refused"):
            self.assertEqual(noted - {r["item"]["id"] for r in asked if r["answer"] == answer}, set(), answer)

    def test_a_run_broken_on_purpose_is_seen(self):
        broken = collect(self.dir / "broken", "effects")
        self.assertEqual(broken.returncode, 0, broken.stderr[-600:])
        self.assertEqual(json.loads((self.dir / "broken" / "manifest.json").read_text())["break"], "effects")
        wrong = [r["id"] for r in rows(self.dir / "broken", "effects.jsonl")
                 if not any(i["custom"] for i in r["items"]) and (r["derived"]["scores"], r["derived"]["ac"],
                                                                 r["derived"]["saves"]) != truth(r)[:3]]
        self.assertGreaterEqual(len(wrong), 40)
        lied = rows(self.dir / "broken-attune", "attune.jsonl") if collect(
            self.dir / "broken-attune", "attune").returncode == 0 else []
        self.assertTrue(lied and all(r["answer"] == "accepted" for r in lied))
        odd = collect(self.dir / "odd", "everything")
        self.assertNotEqual(odd.returncode, 0)
        self.assertFalse((self.dir / "odd").exists())

    def test_a_rule_carried_in_the_pack_counts_like_a_books(self):
        # A DM's own item carries its rules with it. Asked of derive() directly, with the pack as it would be.
        script = """
import { readFile } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
globalThis.fetch = async (u) => { const t = await readFile(fileURLToPath(String(u)), 'utf8');
  return { ok: true, status: 200, json: async () => JSON.parse(t) }; };
const app = pathToFileURL(process.argv[1] + '/app/').href;
const read = async (f) => JSON.parse(await readFile(process.argv[1] + '/app/data/' + f, 'utf8'));
const { derive } = await import(app + 'core/derive.js');
const { partyRow } = await import(app + 'modes/dm/party.js');
const sources = { classes: await read('compendium/classes.json'), species: await read('compendium/species.json'),
  equipment: await read('compendium/equipment.json'), srdEffects: await read('srd-effects.json') };
const hero = (inventory) => ({ id: 'h', name: 'H', species: 'human', classes: [{ class: 'wizard', subclass: null, level: 3 }],
  abilities: { str: 8, dex: 14, con: 12, int: 16, wis: 10, cha: 10 }, inventory });
const sash = (more) => ({ id: 'a', name: 'Moonlit Sash', kind: 'magic', qty: 1, equipped: true,
  effects: [{ type: 'ac_bonus', value: 2, needsArmor: false }, { type: 'save_bonus', value: 1 },
    { type: 'ability_set', ability: 'str', value: 18 }], ...more });
const see = (inventory) => { const d = derive(hero(inventory), sources); const p = partyRow(hero(inventory), sources);
  return { ac: d.ac, str: d.abilities.str, strSave: d.saves.str.mod, partyAc: p.ac, partyStr: p.saves.str,
    said: d.itemEffects.map((w) => [w.key, w.counted, w.why]), feature: d.features.filter((f) => f.origin === 'Item').map((f) => f.id) }; };
console.log(JSON.stringify({ bare: see([]), worn: see([sash()]), off: see([sash({ equipped: false })]),
  unattuned: see([sash({ attunement: true })]), attuned: see([sash({ attunement: true, attuned: true })]),
  two: see([sash(), sash({ id: 'b' })]),
  book: see([{ id: 'c', name: 'Cloak of Protection', kind: 'magic', qty: 1, equipped: true, attunement: true, attuned: true,
    effects: [{ type: 'save_bonus', value: 3 }] }]) }));
"""
        out = subprocess.run([NODE, "--input-type=module", "-e", script, str(ROOT)], capture_output=True,
                             text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr[-600:])
        got = json.loads(out.stdout)
        bare = {"ac": 12, "str": 8, "strSave": -1, "partyAc": 12, "partyStr": -1, "said": [], "feature": []}
        worn = {"ac": 14, "str": 18, "strSave": 5, "partyAc": 14, "partyStr": 5,
                "said": [["moonlit-sash", True, "ok"]], "feature": ["item:moonlit-sash"]}
        self.assertEqual(got["bare"], bare)
        self.assertEqual(got["worn"], worn)
        self.assertEqual(got["attuned"], worn)
        self.assertEqual(got["two"], worn)
        self.assertEqual(got["off"], {**bare, "said": [["moonlit-sash", False, "not equipped"]]})
        self.assertEqual(got["unattuned"], {**bare, "said": [["moonlit-sash", False, "not attuned"]]})
        # What the entry carries is used in place of the book's line for that name, not on top of it.
        self.assertEqual((got["book"]["ac"], got["book"]["strSave"]), (12, 2))


def setUpModule():
    if link.sync_playwright is None:
        return
    link._pw = link.sync_playwright().start()
    try:
        link._browser = link.gym.launch(link._pw)
    except Exception as exc:                                     # noqa: BLE001
        print(f"no browser, so the browser tests are skipped: {type(exc).__name__}")


def tearDownModule():
    link.close_browser()
    link._pw = link._browser = None


def thing(pid, name, **more):
    return {"id": pid, "name": name, "kind": "magic", "qty": 1, "attunement": True, **more}


class Screens(Browser):
    PACK = [thing("cloak", "Cloak of Protection", equipped=True, attuned=True),
            thing("cloak2", "Cloak of Protection", equipped=True, attuned=True),
            thing("gaunt", "Gauntlets of Ogre Power", equipped=True),
            thing("sword", "Holy Avenger"),
            thing("wand", "Wand of Web"),
            {"id": "key", "name": "A silver key", "kind": "gear", "qty": 1, "equipped": True}]

    def setUp(self):
        super().setUp()
        # A fighter of level 3 in no armour: Strength 16, Dexterity 12, so Armor Class 11 with nothing worn.
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "inventory": self.PACK})

    def keep(self, kind, record):
        self.sandbox.write_record(kind, record["id"], record)

    def disk(self, kind, rid):
        return json.loads((self.sandbox.data / kind / f"{rid}.json").read_text(encoding="utf-8"))

    def open(self, mode, role="player"):
        page = self.page(role=role, last="kim")
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.goto(f"{self.base}/#{mode}")
        page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
        return page

    def came(self, ask, want):
        end = link.time.monotonic() + 8
        while (got := ask()) != want and link.time.monotonic() < end:
            self.contexts[-1].pages[0].wait_for_timeout(50)
        self.assertEqual(got, want)

    def attuned(self, pid):
        return bool(next(i for i in self.disk("characters", "kim")["inventory"] if i["id"] == pid).get("attuned"))


class OnTheSheet(Screens):
    def test_a_worn_cloak_is_in_the_armor_class_and_the_row_says_so(self):
        page = self.open("sheet")
        self.shows(page, "12", ".is-ac")                        # 10 + 1 Dexterity + 1 cloak, once
        self.press(page, "Inventory")
        page.wait_for_selector(".item:has-text('Cloak of Protection') .item-counted")
        said = page.locator(".item .item-counted").all_inner_texts()
        self.assertEqual(said, ["counted", "Counted once", "Attune to count it"])
        self.assertEqual(page.locator(".item:has-text('A silver key') .item-counted").count(), 0)
        self.assertEqual(page.crashed, [])

    def test_attuning_to_the_gauntlets_makes_strength_19(self):
        page = self.open("sheet")
        self.press(page, "Inventory")
        page.click(".item:has-text('Gauntlets of Ogre Power') button:text-is('Attune')")
        self.came(lambda: self.attuned("gaunt"), True)
        page.wait_for_selector(".item:has-text('Gauntlets of Ogre Power') .item-counted:text-is('counted')")
        self.assertEqual(page.evaluate(
            "async () => (await import('./core/store.js')).getState().derived.abilities.str"), 19)
        self.assertEqual(page.crashed, [])

    def test_a_fighter_is_told_who_may_attune_and_is_not_attuned(self):
        page = self.open("sheet")
        self.press(page, "Inventory")
        page.click(".item:has-text('Holy Avenger') button:text-is('Attune')")
        self.shows(page, "Only a Paladin can attune to Holy Avenger.")
        page.click(".item:has-text('Wand of Web') button:text-is('Attune')")
        self.shows(page, "Only a spellcaster can attune to Wand of Web.")
        self.assertEqual((self.attuned("sword"), self.attuned("wand")), (False, False))
        self.assertEqual(page.crashed, [])

    def test_a_paladin_may_and_ending_it_is_never_refused(self):
        kim = self.disk("characters", "kim")
        kim["classes"] = [{"class": "paladin", "subclass": None, "level": 3}]
        self.keep("characters", kim)
        page = self.open("sheet")
        self.press(page, "Inventory")
        page.click(".item:has-text('Holy Avenger') button:text-is('Attune')")
        self.came(lambda: self.attuned("sword"), True)
        # Three now. A fourth is refused for the number, and one may still be ended.
        page.click(".item:has-text('Gauntlets of Ogre Power') button:text-is('Attune')")
        self.shows(page, "Attuned to 3 things already. End one first.")
        page.click(".item:has-text('Holy Avenger') button:text-is('Attuned')")
        self.came(lambda: self.attuned("sword"), False)
        self.assertEqual(page.crashed, [])


class OnTheDesk(Screens):
    def test_the_dms_table_has_the_same_armor_class_and_says_what_counts(self):
        page = self.open("dm-stage", role="dm")
        self.shows(page, "Kim Ironhand", ".party-now")
        self.assertEqual(page.inner_text(".party-now tr:has-text('Kim Ironhand') td >> nth=1"), "12")
        page.click("summary:text-is('What they carry')")
        self.shows(page, "Cloak of Protection", ".party-packs")
        rows_ = page.locator(".party-pack li").all_inner_texts()
        self.assertRegex(rows_[0], r"in use attuned counted\b")
        self.assertRegex(rows_[1], r"in use attuned Counted once")
        self.assertRegex(rows_[2], r"in use Attune to count it")
        self.assertNotRegex(rows_[5], r"counted|Counted")
        self.assertEqual(page.crashed, [])


class TheEditor(Screens):
    """ITEM-02: the rule form of the subclasses, offered on an item of the DM's own."""

    SASH = {"id": "moonlit-sash", "name": "Moonlit Sash", "kind": "Wondrous Item", "rarity": "Rare",
            "attunement": False, "text": "A sash of grey silk."}

    def rules(self):
        return self.disk("custom-items", "moonlit-sash").get("effects", [])

    def test_the_dm_gives_an_item_of_their_own_a_rule_and_takes_it_away(self):
        self.keep("custom-items", self.SASH)
        page = self.open("dm-setup", role="dm")
        page.click("summary:has-text('1 custom item')")
        page.click("button[aria-label='Rules of Moonlit Sash']")
        self.shows(page, "It has no rules", ".own-rules")
        self.press(page, "Add a rule", ".own-rules")
        kinds = page.locator(".own-rules .rule-kinds button strong").all_inner_texts()
        self.assertEqual(len(kinds), 9)
        for kind in ("Bonus to Armor Class", "Bonus to saving throws", "An ability score that is set"):
            self.assertIn(kind, kinds)
        self.assertNotIn("Something to spend", kinds)
        page.click(".own-rules .rule-kinds button:has-text('Bonus to Armor Class')")
        page.fill(".own-rules .rule-form input[type=number]", "9")
        self.press(page, "Add this rule", ".own-rules")
        self.shows(page, "A whole number from 1 to 5", ".own-rules")
        self.assertEqual(self.rules(), [])
        page.fill(".own-rules .rule-form input[type=number]", "2")
        self.press(page, "Add this rule", ".own-rules")
        self.came(self.rules, [{"type": "ac_bonus", "value": 2, "needsArmor": False}])
        self.shows(page, "+2 to Armor Class", ".own-rules")
        self.shows(page, "Rules (1)", ".own-row")
        page.click("button[aria-label='Remove the rule: +2 to Armor Class']")
        self.came(self.rules, [])
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
