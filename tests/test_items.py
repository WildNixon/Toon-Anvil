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
from tests import _phone_pack as pack
from tests.doors import hero_page
from tests.test_link import Browser, hero

ROOT = Path(__file__).resolve().parent.parent
ABILITIES = ["str", "dex", "con", "int", "wis", "cha"]
NAMES = {"str": "Strength", "dex": "Dexterity", "con": "Constitution", "int": "Intelligence",
         "wis": "Wisdom", "cha": "Charisma"}
NODE = shutil.which("node")
# The shipped modules in node, given a reader for their own data files.
READER = """
import { readFile } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
globalThis.fetch = async (u) => { const t = await readFile(fileURLToPath(String(u)), 'utf8');
  return { ok: true, status: 200, json: async () => JSON.parse(t) }; };
const app = pathToFileURL(process.argv[1] + '/app/').href;
const read = async (f) => JSON.parse(await readFile(process.argv[1] + '/app/data/' + f, 'utf8'));
"""


def ask(script, timeout=60):
    """What a script says of the shipped modules: it logs one line of JSON.

    The script goes in by stdin: Windows takes no command line over 32,767 letters.
    Node then has a "-" in front of the folder, which is taken out again."""
    out = subprocess.run([NODE, "--input-type=module", "-", str(ROOT)], input="process.argv.splice(1, 1);" + READER + script,
                         capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    if out.returncode:
        raise AssertionError(out.stderr[-800:])
    return json.loads(out.stdout)


def data(rel):
    return json.loads((ROOT / "app" / "data" / rel).read_text(encoding="utf-8"))


class TheDataFile(unittest.TestCase):
    """item-effects.json says no more than each item's own text."""

    def setUp(self):
        self.rules = data("item-effects.json")["items"]
        self.books = {m["id"]: m for m in data("compendium/magic-items.json")}

    def test_every_key_is_an_item_of_the_book(self):
        self.assertEqual([k for k in self.rules if k not in self.books], [])
        self.assertEqual(len(self.rules), 60)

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
                        self.assertRegex(text, rf"{name} is {e['value']} (while|unless)|{name[:3]}\.: {e['value']}\b")
                    elif e["type"] == "ability_increase":
                        ((ability, add),) = e["add"].items()
                        self.assertIn(f"{NAMES[ability]} increases by {add}, to a maximum of {e['max']}", text)
                    elif e["type"] == "ac_formula":
                        self.assertIn(f"base Armor Class is {e['base']} plus your {NAMES[e['ability']]} modifier", text)
                    elif e["type"] == "advantage_rule":
                        self.assertIn("Advantage on", text)
                        # Every word that can narrow it is one of the text's. The
                        # few put in to join them are named.
                        said = set(re.findall(r"[a-z0-9]+", text.lower()))
                        own = set(re.findall(r"[a-z0-9]+", e["on"].lower())) - {
                            "a", "an", "the", "it", "is", "that", "rely", "on", "to", "or", "end", "while", "saves", "within", "deal"}
                        self.assertEqual(sorted(w for w in own if w not in said and w.rstrip("s") not in said
                                                and f"{w}s" not in said), [])
                    elif e["type"] in ("resistance", "immunity"):
                        said = re.search(rf"\b{e['type'].capitalize()} to ([^.]*?) damage\b", text).group(1).lower()
                        self.assertEqual([t for t in e["types"] if t not in said], [])
                    elif e["type"] == "condition_immunity":
                        self.assertIn(f"Immunity to the {e['conditions'][0]} condition", text)
                    elif e["type"] == "speed_grant":
                        said = re.search(rf"\b{e['mode'].capitalize()} Speed (?:and a Swim Speed )?(of \d+ feet|equal to your Speed)", text)
                        self.assertEqual(said.group(1), "equal to your Speed" if e["value"] == "equal"
                                         else f"of {e['value']} feet")
                    elif e["type"] == "skill_bonus":
                        self.assertIn(f"+{e['value']} bonus to Dexterity (Sleight of Hand) checks.", text)
                        self.assertEqual(e["skills"], ["sleight of hand"])
                    elif e["type"] == "spell_dc":
                        self.assertRegex(text, rf"spell save DC [^.]*increase by {e['value']}\b")
                    elif e["type"] == "hp_bonus":
                        self.assertIn("Hit Point maximum increases by 1 for each level", text)
                        self.assertEqual(e["value"], "level")
                    else:
                        self.fail(f"a kind of rule this test does not know: {e['type']}")

    def test_no_item_of_the_book_with_such_a_plain_line_is_left_out(self):
        # The same sentences, looked for in every item: one found outside the file is a thing forgotten.
        plain = re.compile(r"You gain a \+\d bonus to Armor Class( and saving throws)? while"
                           r"|Your (Strength|Constitution|Intelligence) is \d+ while you wear")
        # Armour's own +1 (Elven Chain) is the pack entry's bonus, as any magic armour's is.
        found = {m["id"] for m in self.books.values() if plain.search(m["text"]) and m["kind"] != "Armor"}
        self.assertEqual(sorted(found - set(self.rules)), [])

    def test_a_lasting_resistance_speed_or_skill_is_in_the_file_or_named_in_its_note(self):
        whole = data("item-effects.json")
        note = " ".join(whole["_about"])
        gives = re.compile(r"[Yy]ou (?:also )?(?:have|gain) (?:Resistance|Immunity) to|Immunity to the \w+ condition"
                           r"|(?:Climb|Swim|Fly) Speed (?:of|equal)|bonus to [A-Z]\w+ \([A-Z][^)]*\) checks"
                           r"|spell save DC (?:and [^.]*)?(?:each )?increase|Strength is \d+")
        # Mounts, vehicles, summoned things and what lasts an hour are not something worn.
        skip = {"apparatus-of-the-crab", "carpet-of-flying", "horn-of-valhalla", "instant-fortress", "winged-boots",
                "wings-of-flying", "broom-of-flying", "rod-of-lordly-might", "mirror-of-life-trapping"}
        left = [m["name"] for m in self.books.values() if gives.search(m["text"]) and m["kind"] != "Potion"
                and m["id"] not in whole["items"] and m["id"] not in skip and m["name"].split(" (")[0] not in note]
        self.assertEqual(left, [])

    def test_what_needs_attunement_is_the_books_list(self):
        self.assertEqual(data("item-effects.json")["attunement"],
                         sorted(k for k, m in self.books.items() if m.get("attunement")))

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


def collect(folder, broken=None, root=ROOT):
    env = {**os.environ, "GYM_RUN_DIR": str(folder)}
    env.pop("G1_BREAK", None)
    if broken:
        env["G1_BREAK"] = broken
    return subprocess.run([NODE, str(root / "tools" / "g1_collect.mjs")], cwd=root, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=120)


def rows(folder, name):
    return [json.loads(line) for line in (Path(folder) / name).read_text(encoding="utf-8").splitlines()]


def moves(row):
    return truth(row)[:3] != truth({**row, "items": []})[:3]


# Each check below reads one row as the contract does and says what is wrong with it: [] is a right row.
DICE = re.compile(r"(\d+)d(\d+)(?:\+(\d+))?")


def span(dice):
    """The least and the most a throw can give; a plain number is both."""
    if re.fullmatch(r"\d+", dice):
        return int(dice), int(dice)
    n, faces, more = (int(x or 0) for x in DICE.fullmatch(dice).groups())
    return n + more, n * faces + more


def effects_wrong(row):
    scores, ac, saves, counted = truth(row)
    got = row["derived"]
    return [w for w, ok in (("scores", got["scores"] == scores), ("ac", got["ac"] == ac), ("saves", got["saves"] == saves),
                            ("party", row["party"] == {"ac": ac, "saves": saves}),
                            ("counted", sorted(got["counted"]) == counted)) if not ok]


def custom_wrong(row):
    def good(e):
        whole = type(e.get("value")) is int
        if e["type"] in ("ac_bonus", "save_bonus"):
            return whole and 1 <= e["value"] <= 5
        return e["type"] == "ability_set" and whole and 1 <= e["value"] <= 30 and e.get("ability") in ABILITIES
    want = all(good(e) for e in row["asked"])
    return [w for w, ok in (("accepted", row["accepted"] == want), ("problems", bool(row["problems"]) != want),
                            ("kept", row["kept"] == (row["asked"] if want else row["item"]["rules"]))) if not ok]


# The most charges one use may spend, read from each text by hand. Anything not named here: 1.
MOST = {"cube-of-force": 5, "dragon-orb": 4, "eyes-of-charming": 3, "pipes-of-the-sewers": 3,
        "ring-of-elemental-command": 5, "ring-of-shooting-stars": 3, "ring-of-the-ram": 3, "rod-of-resurrection": 5,
        "staff-of-fire": 4, "staff-of-frost": 5, "staff-of-healing": 5, "staff-of-power": 6, "staff-of-striking": 3,
        "staff-of-swarming-insects": 5, "staff-of-the-magi": 7, "staff-of-the-woodlands": 6, "wand-of-binding": 5,
        "wand-of-fear": 3, "wand-of-fireballs": 3, "wand-of-lightning-bolts": 3, "wand-of-magic-missiles": 3}


def charges_wrong(row, text):
    """The script of one thing with charges, against the thing's own text."""
    out = []
    if row["item"]["id"] == "robe-of-stars":                 # it counts in stars, in words of its own
        max_, back, when = 6, re.search(r"Daily at dusk, (\d+d\d+) removed stars reappear", text).group(1), "dusk"
    else:
        max_ = int(re.search(r"(?:has|have|starts with) (\d+) charges", text).group(1))
        back, when = re.search(r"regains? (all|[\dd +]+?) expended charges? daily at (dawn|dusk)", text).groups()
    back = back.replace(" ", "")
    if (row["max"], row["regain"], row["when"], row["most"]) != (max_, back, when, MOST.get(row["item"]["id"], 1)):
        out.append("the text")
    day, left = row["steps"][0]["day"], max_
    for n, step in enumerate(row["steps"]):
        if step["do"] == "use":
            ok = step["spend"] <= min(left, row["most"])
            left -= step["spend"] if ok else 0
            if step["accepted"] != ok:
                out.append(f"step {n}: accepted")
        elif step["do"] == "dawn":
            day += 1
            low, high = (max_, max_) if back == "all" else span(back)
            if step["roll"] is None or not low <= step["roll"] <= high:
                out.append(f"step {n}: roll")
            left = min(max_, left + (step["roll"] or 0))
        if (step["day"], step["left"]) != (day, left):
            out.append(f"step {n}: day or left")
    return out


def potion_wrong(row, text):
    said = re.search(r"^HP Regained: (.+)$", text, re.M)
    heals = said.group(1).replace(" ", "") if said else None
    name, was, now = row["potion"]["name"], row["hp_before"], row["hp_after"]
    pack = [{**i, "qty": i["qty"] - (i["name"] == name)} for i in row["pack_before"]]
    hp = was["current"]
    out = [] if row["heals"] == heals else ["heals"]
    if heals:
        low, high = span(heals)
        if row["roll"]["expr"] != heals or not low <= row["roll"]["total"] <= high:
            out.append("roll")
        hp = min(was["max"], hp + row["roll"]["total"])
    elif row["roll"] is not None:
        out.append("roll")
    if now != {"current": hp, "max": was["max"]}:
        out.append("hp")
    if row["pack_after"] != [i for i in pack if i["qty"]]:
        out.append("pack")
    if (row["event"]["type"], row["event"]["payload"]["item"]) != ("item_used", name):
        out.append("event")
    return out


def held_back(shelf):
    """D3: the dearest few of six rows or more, a half rounded up."""
    n = max(1, (len(shelf) * 15 + 50) // 100) if len(shelf) >= 6 else 0
    kept = {r["key"] for r in sorted(shelf, key=lambda r: -r["priceCp"])[:n]}
    return [{**r, "reserve": r["key"] in kept} for r in shelf]


def shelf_wrong(row, books):
    out = [] if row["before"] == held_back(row["before"]) and row["hold_back_before"] is True else ["before"]
    shelf = row["before"]
    for n, op in enumerate(row["ops"]):
        has = any(r["key"] == op.get("key") for r in shelf)
        change = lambda **to: [{**r, **to} if r["key"] == op["key"] else r for r in shelf]  # noqa: E731
        kind, ok = op["op"], has
        if kind == "price":
            ok = has and type(op["priceCp"]) is int and op["priceCp"] >= 1
            want = change(priceCp=op["priceCp"])
        elif kind == "count":
            ok = has and type(op["qty"]) is int and 1 <= op["qty"] <= 99
            want = change(qty=op["qty"])
        elif kind == "reserve":
            want = change(reserve=op["on"])
        elif kind == "remove":
            want = [r for r in shelf if r["key"] != op["key"]]
        elif kind == "add":
            name = op["name"].strip().lower()
            ok = name in books
            new = op["shelf"][-1] if op["shelf"] else {}
            want = [*shelf, {"key": new.get("key"), "name": books.get(name), "kind": new.get("kind"),
                             "priceCp": op["priceCp"], "qty": op["qty"], "reserve": False}]
            if ok and new.get("key") in {r["key"] for r in shelf}:
                out.append(f"op {n}: a key twice")
        else:
            ok = True
            want = held_back(shelf) if op["on"] else [{**r, "reserve": False} for r in shelf]
        want = want if ok else shelf
        if op["accepted"] != ok or op["shelf"] != want:
            out.append(f"op {n}: {kind}")
        shelf = want
    if row["after"] != shelf:
        out.append("after")
    every = [r["key"] for r in shelf]
    if row["sent"] != {"dm": every, "friend": every, "stranger": [r["key"] for r in shelf if not r["reserve"]]}:
        out.append("sent")
    return out


def give_wrong(row):
    give, to = row["give"], row["give"]["to"]
    heroes = [{**h, "pack": [*h["pack"], {"name": give["name"], "qty": 1}]} if h["id"] == to else h
              for h in row["heroes_before"]]
    out = [] if row["heroes_after"] == heroes else ["heroes"]
    if give["from"] != "name":
        left = json.loads(json.dumps(row["hoard_before"]))
        if left[give["from"]].pop(give["index"])["name"] != give["name"]:
            out.append("name")
        if row["hoard_after"] != left:
            out.append("hoard")
    elif (row["hoard_before"], row["hoard_after"], give["index"]) != (None, None, None):
        out.append("hoard")
    said = row["event"]
    if (said["type"], said["characterId"], said["payload"]["items"], said["payload"]["given"]) != (
            "item_gained", to, [give["name"]], True):
        out.append("event")
    return out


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

    def wrong(self, folder, name):
        """The rows of one file that are not what the text and the rules say: [(id, what)]."""
        texts = {m["id"]: m["text"] for m in data("compendium/magic-items.json")}
        gear = data("compendium/equipment.json")
        books = {e["name"].lower(): e["name"] for part in (gear["weapons"], gear["armor"], gear["gear"],
                                                           data("compendium/magic-items.json")) for e in part}
        check = {"effects": effects_wrong, "custom": custom_wrong, "give": give_wrong,
                 "charges": lambda r: charges_wrong(r, texts[r["item"]["id"]]),
                 "potions": lambda r: potion_wrong(r, texts[r["potion"]["id"]]),
                 "shelf": lambda r: shelf_wrong(r, books)}[name]
        # A line where the app threw or gave nothing is wrong, whatever else it holds.
        return [(r["id"], w) for r in rows(folder, f"{name}.jsonl")
                for w in [[r["app_error"]] if "app_error" in r else check(r)] if w]

    def test_every_row_is_what_the_text_and_the_rules_say(self):
        self.assertEqual(self.ran.returncode, 0, self.ran.stderr[-600:])
        for name in ("effects", "custom", "charges", "potions", "shelf", "give"):
            with self.subTest(file=name):
                self.assertEqual(self.wrong(self.dir / "run", name), [])

    def test_the_cases_hold_what_the_grader_asks(self):
        # G1-grader-notes.md, B1 to B5, counted here from the rows and not by the collector.
        own = [r for r in self.effects if any(i["custom"] for i in r["items"])]
        self.assertGreaterEqual(sum(moves(r) for r in self.book_rows()), 32)
        self.assertGreaterEqual(sum(moves(r) for r in own), 4)
        kept = [r["accepted"] for r in rows(self.dir / "run", "custom.jsonl")]
        self.assertGreaterEqual(min(kept.count(True), kept.count(False)), 6)
        for row_id, most in (("potion-of-healing", 10), ("potion-of-healing-greater", 20),
                             ("potion-of-healing-superior", 40), ("potion-of-healing-supreme", 60)):
            self.assertTrue(any(r["potion"]["id"] == row_id and r["hp_before"]["max"] - r["hp_before"]["current"] >= most
                                for r in rows(self.dir / "run", "potions.jsonl")), row_id)
        shelves = rows(self.dir / "run", "shelf.jsonl")
        self.assertGreaterEqual(sum(any(x["reserve"] for x in r["after"]) for r in shelves), 12)
        hoards = [r["hoard_before"] for r in rows(self.dir / "run", "give.jsonl") if r["hoard_before"]]
        self.assertGreaterEqual(sum(bool(h["coins"]) and len(h["items"] + h["valuables"]) >= 2 for h in hoards), 12)
        # Nobody is attuned to a thing that asks for no attunement.
        self.assertEqual([r["id"] for r in self.effects for i in r["items"] if i["attuned"] and not i["needs_attunement"]], [])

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

    CASES = {"effects": ("hero", "armor", "shield", "items"), "custom": ("item", "asked"),
             "attune": ("hero", "attuned_before", "item"), "charges": ("item",),
             "potions": ("potion", "hp_before", "pack_before"), "shelf": ("shop", "before"),
             "give": ("hoard_before", "give", "heroes_before")}

    def test_no_two_lines_ask_the_same(self):
        for name, fields in self.CASES.items():
            asked = [json.dumps([r[f] for f in fields]) for r in rows(self.dir / "run", f"{name}.jsonl")]
            self.assertEqual(len(set(asked)), len(asked), name)

    def test_the_storys_records_are_the_apps_own(self):
        source = (ROOT / "tools" / "g1_collect.mjs").read_text(encoding="utf-8")
        for typed in ("item_used", "item_gained", "usedUp", "given: true"):
            self.assertNotIn(typed, source)
        for row in rows(self.dir / "run", "potions.jsonl"):
            self.assertEqual((row["event"]["characterId"], row["event"]["payload"]["usedUp"]), ("g1-hero", True), row["id"])

    def broken_app(self, name, edits):
        """A copy of the app with one thing wrong in it, asked by the same collector."""
        root = self.dir / f"app-{name}"
        for part in ("app", "tools"):
            shutil.copytree(ROOT / part, root / part, ignore=shutil.ignore_patterns("__pycache__", "fonts", "icons", "*.png"))
        shutil.copy(ROOT / "VERSION", root / "VERSION")
        for rel, was, to in edits:
            text = (root / rel).read_text(encoding="utf-8")
            if callable(was):
                text = was(text)
            else:
                self.assertEqual(text.count(was), 1, f"{rel}: {was}")
                text = text.replace(was, to)
            (root / rel).write_bytes(text.encode("utf-8"))
        folder = self.dir / f"out-{name}"
        ran = collect(folder, root=root)
        self.assertEqual(ran.returncode, 0, ran.stderr[-600:])
        whole = {f: [r["id"] for r in rows(self.dir / "run", f"{f}.jsonl")] for f in self.CASES}
        self.assertEqual({f: [r["id"] for r in rows(folder, f"{f}.jsonl")] for f in self.CASES}, whole)
        return folder

    def test_a_fault_of_the_app_is_a_wrong_row_and_not_a_missing_one(self):
        """R61: the collector counts what it asks. What the app answers never stops it."""
        def without(part, key):
            def edit(text):
                all_ = json.loads(text)
                del all_[part][key]
                return json.dumps(all_)
            return edit
        good = {f: {r["id"]: r for r in rows(self.dir / "run", f"{f}.jsonl")} for f in self.CASES}

        # An item's rules are gone.
        folder = self.broken_app("rules", [("app/data/item-effects.json", without("items", "cloak-of-protection"), None)])
        bad = {i for i, _ in self.wrong(folder, "effects")}
        worn = {r["id"] for r in good["effects"].values() if "cloak-of-protection" in r["derived"]["counted"]}
        self.assertGreaterEqual(len(worn), 5)
        self.assertEqual(bad, worn)

        # Everybody may attune to everything.
        folder = self.broken_app("who-may", [("app/core/items.js", "  if (said) {\n", "  if (false) {\n")])
        bad = {r["id"] for r in rows(folder, "attune.jsonl") if r["answer"] != good["attune"][r["id"]]["answer"]}
        self.assertEqual(bad, {i for i, r in good["attune"].items() if r["reason"] in ("class", "spellcaster", "species")
                               and len(r["attuned_before"]) < 3})
        self.assertGreaterEqual(len(bad), 20)

        # The records say something else (R62).
        folder = self.broken_app("records", [
            ("app/modes/dm/loot.js", "type: 'item_gained'", "type: 'gold_change'"),
            ("app/core/charges.js", "      item: item.name, itemKey", "      item: 'a thing', itemKey")])
        self.assertEqual(self.wrong(folder, "give"), [(i, ["event"]) for i in good["give"]])
        self.assertEqual(self.wrong(folder, "potions"), [(i, ["event"]) for i in good["potions"]])

        # A thing has lost its count.
        folder = self.broken_app("count", [("app/data/compendium/item-charges.json", without("charges", "wand-of-web"), None)])
        self.assertEqual([i for i, _ in self.wrong(folder, "charges")],
                         [i for i, r in good["charges"].items() if r["item"]["id"] == "wand-of-web"])

    def test_a_function_that_throws_for_one_case_is_that_row(self):
        good = {f: {r["id"]: r for r in rows(self.dir / "run", f"{f}.jsonl")} for f in self.CASES}
        folder = self.broken_app("throws", [
            ("app/core/items.js", "export function setItemRules(record, effects, more = () => []) {\n",
             "export function setItemRules(record, effects, more = () => []) {\n"
             "  if (record.name === 'Moonlit Sash') throw new Error('boom');\n"),
            ("app/core/items.js", "  const name = item?.name || 'this';\n",
             "  const name = item.name;\n  if (name === 'Holy Avenger') throw new Error('boom');\n"),
            ("app/core/charges.js", "  const { left } = chargesNow(item, spec, day);\n",
             "  const { left } = chargesNow(item, spec, day);\n  if (item.name === 'Wand of Web') throw new Error('boom');\n"),
            ("app/core/charges.js", "  const pack = character?.inventory || [];\n",
             "  const pack = character?.inventory || [];\n  if (pack.some((x) => x.name === 'Philter of Love')) throw new Error('boom');\n"),
            ("app/modes/dm/loot.js", "  const list = packed[from] &&", "  if (index === 2) throw new Error('boom');\n  const list = packed[from] &&"),
            ("tools/table.py", "def redact_shop(record: dict, profile: dict | None) -> dict:\n",
             "def redact_shop(record: dict, profile: dict | None) -> dict:\n    if len(record['stock']) > 50:\n        raise ValueError('boom')\n")])
        want = {"effects": lambda r: any(i["name"] == "Moonlit Sash" for i in r["items"]),
                "custom": lambda r: r["item"]["name"] == "Moonlit Sash", "attune": lambda r: r["item"]["id"] == "holy-avenger",
                "charges": lambda r: r["item"]["id"] == "wand-of-web", "potions": lambda r: r["potion"]["id"] == "philter-of-love",
                "shelf": lambda r: len(r["after"]) > 50, "give": lambda r: r["give"]["index"] == 2}
        for name, test in want.items():
            with self.subTest(file=name):
                got = rows(folder, f"{name}.jsonl")
                threw = {r["id"] for r in got if "boom" in r.get("app_error", "")}
                self.assertEqual(threw, {i for i, r in good[name].items() if test(r)})
                self.assertTrue(threw)
                # Every other line is what it was.
                self.assertEqual([r for r in got if r["id"] not in threw],
                                 [r for i, r in good[name].items() if i not in threw])
        # And when it throws for every case, every line is still there and none is right.
        folder = self.broken_app("dead", [
            ("app/modes/dm/loot.js", "  const rng = seededRng(seed, `hoard:${cr}`);\n", "  throw new Error('boom');\n"),
            ("app/modes/shop/stock.js", "export function makeShop(", "export function makeShop() { throw new Error('boom'); }\nfunction neverMakes("),
            ("app/core/derive.js", "export function derive(", "export function derive() { throw new Error('boom'); }\nfunction neverDerives(")])
        self.assertEqual(len(self.wrong(folder, "effects")), len(good["effects"]))
        self.assertEqual(len(self.wrong(folder, "shelf")), len(good["shelf"]))
        self.assertEqual({r["give"]["from"] for r in rows(folder, "give.jsonl") if "app_error" not in r}, {"name"})

    def test_a_run_broken_on_purpose_is_seen(self):
        """Each of the six words makes rows of its own requirement wrong, on the same cases."""
        least = {"effects": [("effects", 40)], "custom": [("custom", 6), ("effects", 4)], "attune": [("attune", 20)],
                 "charges": [("charges", 43), ("potions", 24)], "shelf": [("shelf", 24)], "give": [("give", 24)]}
        for word, files in least.items():
            with self.subTest(broken=word):
                folder = self.dir / f"broken-{word}"
                ran = collect(folder, word)
                self.assertEqual(ran.returncode, 0, ran.stderr[-600:])
                self.assertEqual(json.loads((folder / "manifest.json").read_text())["break"], word)
                for name, fields in self.CASES.items():
                    self.assertEqual([[r[f] for f in fields] for r in rows(folder, f"{name}.jsonl")],
                                     [[r[f] for f in fields] for r in rows(self.dir / "run", f"{name}.jsonl")], name)
                for name, n in files:
                    if name == "attune":
                        said = rows(folder, "attune.jsonl")
                        self.assertTrue(all(r["answer"] == "accepted" for r in said))
                        wrong = [r for r in rows(self.dir / "run", "attune.jsonl") if r["answer"] == "refused"]
                    else:
                        wrong = self.wrong(folder, name)
                    self.assertGreaterEqual(len(wrong), n, name)
        odd = collect(self.dir / "odd", "everything")
        self.assertNotEqual(odd.returncode, 0)
        self.assertFalse((self.dir / "odd").exists())

    def test_a_rule_carried_in_the_pack_counts_like_a_books(self):
        # A DM's own item carries its rules with it. Asked of derive() directly, with the pack as it would be.
        got = ask("""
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
""")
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


ENGINE = """
const { derive } = await import(app + 'core/derive.js');
const { canAttune, countedWords, setItemRules } = await import(app + 'core/items.js');
const { carry } = await import(app + 'modes/shop/stock.js');
const magic = await import(app + 'modes/shop/magic.js');
const equipment = await read('compendium/equipment.json');
const book = await read('compendium/magic-items.json');
const sources = { classes: await read('compendium/classes.json'), species: await read('compendium/species.json'),
  equipment, srdEffects: await read('srd-effects.json') };
const hero = (inventory, more = {}) => ({ id: 'h', name: 'H', species: 'human',
  classes: [{ class: 'wizard', subclass: null, level: 3 }],
  abilities: { str: 10, dex: 14, con: 12, int: 14, wis: 10, cha: 10 }, inventory, ...more });
const see = (inventory, more) => derive(hero(inventory, more), sources);
const worn = (name, more = {}) => ({ id: `p-${name}`, name, kind: 'magic', qty: 1, equipped: true, attuned: true,
  attunement: true, ...more });
"""


@unittest.skipUnless(NODE, "node is not installed")
class TheReviewsFindings(unittest.TestCase):
    """R45, R46, R49, R50 and R52 of the 3.8 review, and the words beside the bracers."""

    def test_a_dms_own_weapon_keeps_its_rules_when_it_is_made(self):
        got = ask(ENGINE + """
const brand = { id: 'frostbrand', name: 'Frostbrand', kind: 'Weapon (longsword)', rarity: 'Rare', custom: true,
  attunement: true, text: 'A cold sword.', effects: [{ type: 'resistance', types: ['cold'] }] };
const mail = { ...brand, id: 'wardmail', name: 'Wardmail', kind: 'Armor (chain mail)',
  effects: [{ type: 'save_bonus', value: 2 }] };
const books = { equipment, items: [...book, brand, mail] };
const made = async (entry) => { const it = await magic.askMade(carry({ ...entry, kind: 'magic' }), books);
  return { it, d: see([{ ...it, equipped: true, attuned: true }]) }; };
const a = await made(brand); const b = await made(mail);
const plain = await magic.askMade(carry({ ...book.find((m) => m.id === 'sun-blade'), kind: 'magic' }), books);
console.log(JSON.stringify({ kind: a.it.kind, text: a.it.text, res: a.d.resistances, damage: a.it.damage,
  save: b.d.saves.wis.bonus, plain: [plain.text ?? null, plain.effects ?? null] }));""")
        self.assertEqual(got, {"kind": "weapon", "text": "A cold sword.", "res": ["cold"], "damage": "1d8 Slashing",
                               "save": 2, "plain": [None, None]})

    def test_who_may_attune_is_asked_in_any_letters_and_a_free_condition_stops_nobody(self):
        got = ask(ENGINE + """
const say = (note, more) => { const h = hero([], more);
  const s = canAttune(h, worn('Moot Ring', { attuned: false }), derive(h, sources), note); return [s.ok, s.reason]; };
const dwarf = { species: 'dwarf', classes: [{ class: 'fighter', subclass: null, level: 3 }] };
console.log(JSON.stringify({ low: say('by a dwarf', dwarf), high: say('by a Dwarf', dwarf),
  human: say('by a dwarf', {}), good: say('by a creature of good alignment', dwarf),
  mixed: say('by a paladin or a creature of good alignment', dwarf), wizard: say('by a WIZARD', {}),
  fighter: say('by a wizard', dwarf), caster: say('by a spellcaster', dwarf) }));""")
        self.assertEqual(got, {"low": [True, "ok"], "high": [True, "ok"], "human": [False, "species"],
                               "good": [True, "ok"], "mixed": [True, "ok"], "wizard": [True, "ok"],
                               "fighter": [False, "class"], "caster": [False, "spellcaster"]})

    def test_the_lasting_bonuses_reach_the_sheet(self):
        got = ask(ENGINE + """
const of = (name) => see([worn(name)]);
const bare = see([]);
console.log(JSON.stringify({
  str: [bare.abilities.str, of('Thunderous Greatclub').abilities.str,
    see([worn('Thunderous Greatclub')], { abilities: { str: 22, dex: 10, con: 10, int: 10, wis: 10, cha: 10 } }).abilities.str],
  dc: of('Robe of the Archmagi').spellcasting.saveDc - bare.spellcasting.saveDc,
  frost: of('Staff of Frost').resistances, fire: of('Frost Brand').resistances,
  poison: [of('Periapt of Proof against Poison').immunities, of('Periapt of Proof against Poison').conditionImmunities],
  spider: [of('Cloak of Arachnida').resistances, of('Cloak of Arachnida').speeds.climb],
  gloves: of('Gloves of Swimming and Climbing').speeds, ring: of('Ring of Swimming').speeds.swim,
  thief: of('Gloves of Thievery').skills['sleight of hand'].mod - bare.skills['sleight of hand'].mod,
  first: [bare.initiativeAdvantage, of('Sentinel Shield').initiativeAdvantage, of('Weapon of Warning').initiativeAdvantage],
  axe: of('Berserker Axe').hp.max - bare.hp.max, off: see([worn('Staff of Frost', { attuned: false })]).resistances }));
""")
        self.assertEqual(got, {
            "str": [10, 20, 22], "dc": 2, "frost": ["cold"], "fire": ["fire"], "poison": [["poison"], ["poisoned"]],
            "spider": [["poison"], 30], "gloves": {"walk": 30, "climb": 30, "swim": 30}, "ring": 40, "thief": 5,
            "first": [False, True, True], "axe": 3, "off": []})

    def test_lasting_advantage_is_rolled_where_the_words_can_be_read(self):
        got = ask(ENGINE + """
const { readRolls } = await import(app + 'core/tilts.js');
const rules = (await read('item-effects.json')).items;
const lean = Object.entries(rules).filter(([, es]) => es.every((e) => e.type === 'advantage_rule'));
const of = (name, more) => { const it = worn(name, { id: 'x', ...more }); const d = see([it]);
  return [d.skills.stealth.advantage === true, d.advantages.length, countedWords({ inventory: d.inventory }, d.itemEffects).x]; };
console.log(JSON.stringify({ rolled: lean.filter(([, es]) => readRolls(es[0].on)).map(([k]) => k).sort(),
  told: lean.filter(([, es]) => !readRolls(es[0].on)).length, bare: see([]).skills.stealth.advantage === true,
  boots: of('Boots of Elvenkind'), cloak: of('Cloak of Elvenkind'), off: of('Cloak of Elvenkind', { attuned: false }),
  bag: of('Boots of Elvenkind', { equipped: false }), eyes: of('Eyes of the Eagle'), mantle: of('Mantle of Spell Resistance') }));""")
        says = "You say when it counts"
        self.assertEqual(got, {"rolled": ["boots-of-elvenkind", "cloak-of-elvenkind", "cloak-of-the-bat",
                                          "ioun-stone-awareness", "rod-of-alertness", "sentinel-shield", "weapon-of-warning"],
                               "told": 13, "bare": False, "boots": [True, 1, "counted"], "cloak": [True, 1, "counted"],
                               "off": [False, 0, "Attune to count it"], "bag": [False, 0, got["bag"][2]],
                               "eyes": [False, 1, says], "mantle": [False, 1, says]})
        self.assertNotEqual(got["bag"][2], "counted")

    def test_an_entry_that_is_only_a_name_still_needs_its_attunement(self):
        got = ask(ENGINE + """
const bare = { id: 'c', name: 'Cloak of Protection', equipped: true };
const row = (it) => [see([it]).ac, countedWords(hero([it])).c || ''];
console.log(JSON.stringify({ named: row(bare), attuned: row({ ...bare, attuned: true }),
  own: row({ ...bare, attunement: false }), may: canAttune(hero([]), bare, see([]), '').reason,
  key: canAttune(hero([]), { name: 'A silver key' }, see([]), '').reason }));""")
        self.assertEqual(got, {"named": [12, "Attune to count it"], "attuned": [13, "counted"],
                               "own": [13, "counted"], "may": "ok", "key": "no_attunement"})

    def test_the_copy_that_is_worn_gives_its_rules(self):
        got = ask(ENGINE + """
const sash = (id, value, more) => ({ id, name: 'Moonlit Sash', kind: 'magic', qty: 1,
  ...(value ? { effects: [{ type: 'ac_bonus', value, needsArmor: false }] } : {}), ...more });
const on = { equipped: true };
console.log(JSON.stringify([see([sash('a', 3), sash('b', 1, on)]).ac, see([sash('b', 1, on), sash('a', 3)]).ac,
  see([sash('a', 3, { ...on, attunement: true }), sash('b', 1, on)]).ac, see([sash('a', 3), sash('b', 0, on)]).ac,
  see([sash('a', 3)]).ac]));""")
        self.assertEqual(got, [13, 13, 13, 12, 12])

    def test_bracers_say_why_they_add_nothing(self):
        got = ask(ENGINE + """
const bracers = worn('Bracers of Defense', { id: 'b' });
const leather = { id: 'l', name: 'Leather Armor', kind: 'armor', ac: '11 + Dex modifier', category: 'Light Armor', equipped: true };
const shield = (name) => ({ id: 's', name, kind: 'armor', ac: '+2', equipped: true });
const bulwark = { id: 'b', name: 'Bulwark Stud', equipped: true, effects: [{ type: 'ac_bonus', value: 2 }] };
const say = (it, ...pack) => { const d = see([it, ...pack]);
  return [countedWords({ inventory: d.inventory }, d.itemEffects).b, d.ac - see(pack).ac]; };
console.log(JSON.stringify({ bare: say(bracers), armour: say(bracers, leather), shield: say(bracers, shield('Shield')),
  magic: say(bracers, shield('Sentinel Shield')), brooch: say(bracers, { ...shield('Brooch of Shielding'), kind: 'magic' }),
  both: say(bracers, leather, shield('Shield')), off: say(bracers, { ...leather, equipped: false }),
  stud: say(bulwark), studOn: say(bulwark, leather), robe: say(worn('Robe of the Archmagi', { id: 'b' }), leather)[0] }));""")
        self.assertEqual(got, {
            "bare": ["counted", 2], "armour": ["Adds nothing with armour on", 0],
            "shield": ["Adds nothing with a shield on", 0], "magic": ["Adds nothing with a shield on", 0],
            "brooch": ["counted", 2], "both": ["Adds nothing with armour and a shield on", 0], "off": ["counted", 2],
            "stud": ["Adds nothing without armour on", 0], "studOn": ["counted", 2], "robe": "counted"})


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
            {"id": "ring", "name": "Ring of Protection"},                       # only a name, as an import may be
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
        hero_page(page, "defences")
        self.shows(page, "Armor Class 12", "main")                        # 10 + 1 Dexterity + 1 cloak, once
        page.click("#modes [data-place='pack']")
        page.wait_for_selector(".p-thing:has-text('Counted once')")
        self.assertEqual(page.locator(".p-thing:has-text('Attune to count it')").count(), 1)
        self.assertEqual(pack.thing(page, "A silver key").locator("button:text-is('Attune')").count(), 0)
        self.assertEqual(pack.thing(page, "Ring of Protection").locator("button:text-is('Attune')").count(), 1)
        self.assertNotIn("without", pack.thing(page, "Cloak of Protection").inner_text(), "with two of them, neither alone changes anything")
        pack.shut(page)
        page.set_viewport_size({"width": 1300, "height": 900})
        page.wait_for_selector(".item:has-text('Cloak of Protection') .item-counted")
        said = page.locator(".item .item-counted").all_inner_texts()
        self.assertEqual(said, ["counted", "Counted once", "Attune to count it"])
        self.assertEqual(page.locator(".item:has-text('A silver key') .item-counted").count(), 0)
        self.assertEqual(page.locator(".item:has-text('A silver key') button:text-is('Attune')").count(), 0)
        self.assertEqual(page.locator(".item:has-text('Ring of Protection') button:text-is('Attune')").count(), 1)
        # One of the two laid off, the other says what it is worth.
        page.set_viewport_size({"width": 390, "height": 844})
        page.click(".p-thing[data-thing='cloak2']")
        self.press(page, "Take it off", ".action-sheet .p-own")
        self.came(lambda: self.disk("characters", "kim")["inventory"][1]["equipped"], False)
        pack.shut(page)
        page.click(".p-thing[data-thing='cloak']")
        self.shows(page, "Armor Class 12 with it, 11 without", ".action-sheet")
        self.assertEqual(page.crashed, [])

    def test_boots_of_elvenkind_put_two_dice_in_a_stealth_check(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "inventory": [
            thing("b", "Boots of Elvenkind", attunement=False, equipped=True),
            thing("m", "Mantle of Spell Resistance", equipped=True, attuned=True)]})
        page = self.open("sheet")
        hero_page(page, "checks")
        page.click("button.skill:has-text('Stealth')")
        self.shows(page, "Advantage: Boots of Elvenkind", ".action-sheet")
        page.click(".action-sheet .f-main")
        page.locator("#rollcards .rollcard:has-text('Stealth'):has-text('Boots of Elvenkind')").first.wait_for()
        log = self.sandbox.data / "events.jsonl"
        self.came(lambda: [(e["payload"]["advantage"], len(e["payload"]["faces"])) for e in map(json.loads,
                  log.read_text(encoding="utf-8").splitlines()) if e["type"] == "roll"] if log.exists() else [], [(True, 2)])
        # What no roll can know of stays in words.
        hero_page(page, "features")
        self.shows(page, "saving throws against spells")
        page.click("#modes [data-place='pack']")
        self.shows(page, "You say when it counts")
        self.assertEqual(page.crashed, [])

    def test_attuning_to_the_gauntlets_makes_strength_19(self):
        page = self.open("sheet")
        page.click("#modes [data-place='pack']")
        pack.thing(page, "Gauntlets of Ogre Power", "Attune")
        self.came(lambda: self.attuned("gaunt"), True)
        self.shows(page, "Attuned", ".p-thing[data-thing='gaunt'] .p-marks")
        self.assertEqual(page.evaluate(
            "async () => (await import('./core/store.js')).getState().derived.abilities.str"), 19)
        self.assertEqual(page.crashed, [])

    def test_a_fighter_is_told_who_may_attune_and_is_not_attuned(self):
        page = self.open("sheet")
        page.click("#modes [data-place='pack']")
        pack.thing(page, "Holy Avenger", "Attune")
        self.shows(page, "Only a Paladin can attune to Holy Avenger.")
        pack.thing(page, "Wand of Web", "Attune")
        self.shows(page, "Only a spellcaster can attune to Wand of Web.")
        self.assertEqual((self.attuned("sword"), self.attuned("wand")), (False, False))
        self.assertEqual(page.crashed, [])

    def test_a_paladin_may_and_ending_it_is_never_refused(self):
        kim = self.disk("characters", "kim")
        kim["classes"] = [{"class": "paladin", "subclass": None, "level": 3}]
        self.keep("characters", kim)
        page = self.open("sheet")
        page.click("#modes [data-place='pack']")
        pack.thing(page, "Holy Avenger", "Attune")
        self.came(lambda: self.attuned("sword"), True)
        # Three now. A fourth is refused for the number, and one may still be ended.
        pack.thing(page, "Gauntlets of Ogre Power", "Attune")
        self.shows(page, "Attuned to 3 things already. End one first.")
        pack.thing(page, "Holy Avenger", "End attunement")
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
        self.assertNotRegex(rows_[6], r"counted|Counted")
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


@unittest.skipUnless(NODE, "needs node")
class Mithral(unittest.TestCase):
    """"The mithral version of the armor doesn't": no Strength asked, and Stealth not hindered."""

    def test_it_hinders_nobody_whoever_put_it_in_the_pack(self):
        got = ask("""
          globalThis.localStorage = globalThis.sessionStorage = { getItem: () => null, setItem() {}, removeItem() {} };
          const { forge, madeOn } = await import(app + 'modes/shop/magic.js');
          const { describeItem } = await import(app + 'modes/shop/describe.js');
          const { veiledEntry } = await import(app + 'core/veil.js');
          const { derive } = await import(app + 'core/derive.js');
          const equipment = await read('compendium/equipment.json');
          const items = await read('compendium/magic-items.json');
          const sources = { equipment, homebrew: [] };
          for (const k of ['classes', 'species', 'backgrounds', 'feats']) sources[k] = await read(`compendium/${k}.json`);
          const plate = { ...equipment.armor.find((a) => a.name === 'Plate Armor'), kind: 'armor' };
          const on = (name) => { const e = items.find((m) => m.name === name); return forge(e, plate, madeOn(e, equipment)); };
          const seen = (it) => {
            const hero = { id: 'h', name: 'H', classes: [{ class: 'fighter', level: 1 }], abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 10 },
              species: 'human', inventory: [{ ...it, equipped: true }] };
            return [derive(hero, sources).speeds.walk, describeItem(it, { equipment, items }).facts.filter((f) => /Needs Str|Stealth/.test(f)), 'strength' in it, 'stealth' in it];
          };
          const mithral = on('Mithral Armor');
          console.log(JSON.stringify({ made: seen(mithral), told: seen({ ...mithral, strength: 'Str 15', stealth: 'Disadvantage' }).slice(0, 2), other: seen(on('Armor, +1')),
            look: seen(veiledEntry(mithral, { name: 'Bright plate' }, equipment, 'u-0123456789abcdef')) }));""")
        heavy = [20, ["Needs Str 15", "Disadvantage on Stealth"], True, True]
        self.assertEqual(got["made"], [30, [], False, False])
        self.assertEqual(got["told"], [30, []], "one that a pack holds from before")
        self.assertEqual(got["other"], heavy, "other magic plate is as heavy as plate")
        self.assertEqual(got["look"], heavy, "and a look says what plate says, until the DM says more")


if __name__ == "__main__":
    unittest.main()
