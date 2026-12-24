"""Charges and Use: the numbers held to each item's own text, then the pack in a browser.

A wand counts its charges down, refuses past empty, and has them back when the
campaign's day turns. A potion is drunk from the stack and heals by its dice.
Each use is a line in the Story.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

import tests.test_link as link
from tests.test_link import Browser, hero

ROOT = Path(__file__).resolve().parent.parent
BOOK = ROOT / "app/data/compendium/magic-items.json"
RULES = ROOT / "app/data/compendium/item-charges.json"
CAMPAIGN = {"id": "c", "name": "The Drowned Bell", "active": True, "day": 12, "seed": 7,
            "currentRegionId": "r1", "lore": [], "clocks": [], "factions": [],
            "regions": [{"id": "r1", "name": "Salt March", "terrain": "swamp", "priceMod": 1}]}
WAND = {"id": "wand", "name": "Wand of Magic Missiles", "kind": "magic", "rarity": "Uncommon", "qty": 1}
POTION = {"id": "pot", "name": "Potion of Healing", "kind": "gear", "qty": 2, "costCp": 5000}
ROPE = {"id": "rope", "name": "Rope", "kind": "gear", "qty": 1}
# What says "charges" and is not counted, because its text does not say all three.
LEFT_OUT = {"gem-of-brightness", "luck-blade", "nine-lives-stealer", "ring-of-three-wishes",
            "scarab-of-protection", "talisman-of-pure-good", "talisman-of-ultimate-evil"}


def spaced(dice):
    """"1d6+1" as the book prints it: "1d6 + 1"."""
    return dice.replace("+", " + ")


class TheNumbersAreTheTexts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = {i["id"]: i for i in json.loads(BOOK.read_text(encoding="utf-8"))}
        cls.rules = json.loads(RULES.read_text(encoding="utf-8"))

    def test_the_file_is_what_the_tool_makes_today(self):
        out = subprocess.run([sys.executable, str(ROOT / "tools/item_charges.py"), "--check"],
                             capture_output=True, text=True, check=False)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_every_count_is_in_the_items_own_words(self):
        self.assertGreaterEqual(len(self.rules["charges"]), 40)
        for name, row in self.rules["charges"].items():
            with self.subTest(name):
                text = self.book[name]["text"]
                self.assertRegex(text, rf"\b(has|have|starts with) {row['max']} charges\b")
                back = row["regain"] if row["regain"] == "all" else spaced(row["regain"])
                self.assertRegex(text, rf"\bregains? {re.escape(back)} expended charges? daily at {row['when']}\b")
                self.assertIn(row["when"], ("dawn", "dusk"))
                self.assertRegex(row["regain"], r"^(all|\d+|\d+d\d+(\+\d+)?)$")
                # One at least comes back each day: chargesNow leans on it for a long time away.
                self.assertFalse(row["regain"] == "0")
                if row["most"] is not None:
                    self.assertTrue(1 < row["most"] <= row["max"])
                    self.assertTrue(re.search(rf"\b{row['most']}\b", text))
                if "last" in row:
                    self.assertIn(row["last"], text)
                    self.assertIn("last charge", row["last"])

    def test_nothing_that_says_charges_is_forgotten(self):
        says = {i for i, item in self.book.items() if re.search(r"\bcharges?\b", item["text"], re.I)}
        self.assertEqual(says - set(self.rules["charges"]), LEFT_OUT)
        self.assertEqual(set(self.rules["charges"]) - says, set())

    def test_what_one_use_may_spend_is_read_from_the_words(self):
        most = {k: v["most"] for k, v in self.rules["charges"].items()}
        self.assertEqual([most[k] for k in ("wand-of-magic-missiles", "wand-of-web", "staff-of-power",
                                             "staff-of-healing", "ring-of-the-ram", "eyes-of-charming",
                                             "rod-of-resurrection", "wand-of-binding")],
                         [3, None, 6, 5, 3, 3, 5, 5])

    def test_a_wand_that_may_crumble_has_the_books_words(self):
        for name, row in self.rules["charges"].items():
            if name.startswith("wand-of-") and row["max"] == 7:
                self.assertRegex(row["last"], r"roll 1d20\. On a 1, the wand crumbles into \w+ and is destroyed\.")
        self.assertNotIn("last", self.rules["charges"]["wand-of-secrets"])

    def test_every_potion_is_used_once_and_a_healing_one_says_its_dice(self):
        potions = {i for i, item in self.book.items() if item["kind"] == "Potion"}
        self.assertEqual(set(self.rules["consumables"]), potions)
        heals = {k: v["heal"] for k, v in self.rules["consumables"].items() if v["heal"]}
        self.assertEqual(heals, {"potion-of-healing": "2d4+2", "potion-of-healing-greater": "4d4+4",
                                 "potion-of-healing-superior": "8d4+8", "potion-of-healing-supreme": "10d4+20"})
        for name, dice in heals.items():
            self.assertIn(f"HP Regained: {spaced(dice)}", self.book[name]["text"])

    def test_the_new_files_are_kept_for_a_train(self):
        shell = (ROOT / "app/sw.js").read_text(encoding="utf-8")
        for path in ("./core/charges.js", "./modes/sheet/use.js", "./data/compendium/item-charges.json"):
            self.assertIn(f"'{path}'", shell)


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


class Screens(Browser):
    campaign = CAMPAIGN

    def setUp(self):
        super().setUp()
        if self.campaign:
            self.keep("campaigns", self.campaign)
        self.pack([WAND, POTION, ROPE])

    def pack(self, things, hp=10):
        self.keep("characters", {**hero("kim", "Kim Ironhand", hp), "inventory": things})

    def keep(self, kind, record):
        self.sandbox.write_record(kind, record["id"], record)

    def disk(self, kind, rid):
        return json.loads((self.sandbox.data / kind / f"{rid}.json").read_text(encoding="utf-8"))

    def carried(self, pack_id):
        return next((i for i in self.disk("characters", "kim")["inventory"] if i["id"] == pack_id), None)

    def story(self, kind="item_used"):
        path = self.sandbox.data / "events.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [e["payload"] for e in map(json.loads, lines) if e["type"] == kind]

    def open(self, mode="sheet", role="player"):
        page = self.page(role=role, last="kim")
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.goto(f"{self.base}/#{mode}")
        page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
        return page

    def inventory(self):
        page = self.open()
        self.press(page, "Inventory")
        page.wait_for_selector(".item:has-text('Rope')")
        return page

    def row(self, page, row, text):
        """A pack row says this. (`shows` reads plain CSS, and a row is found by its words.)"""
        try:
            page.locator(row).filter(has_text=text).first.wait_for(timeout=12000)
        except Exception:                                        # noqa: BLE001
            self.fail(f"{row} never showed {text!r}. It showed: {page.inner_text('main')[-400:]!r}")

    def charges(self, page):
        """The count on the wand's row once it has some, as a number."""
        self.row(page, WAND_ROW, re.compile(r"[1-7] of 7 charges"))
        return int(re.search(r"(\d) of 7 charges", page.inner_text(WAND_ROW)).group(1))

    def came(self, ask, want):
        end = link.time.monotonic() + 8
        while (got := ask()) != want and link.time.monotonic() < end:
            self.contexts[-1].pages[0].wait_for_timeout(50)
        self.assertEqual(got, want)


WAND_ROW = ".item:has-text('Wand of Magic Missiles')"
POTION_ROW = ".item:has-text('Potion of Healing')"


class AWand(Screens):
    def test_it_counts_down_and_the_story_is_told(self):
        page = self.inventory()
        self.row(page, WAND_ROW, "7 of 7 charges")
        self.row(page, WAND_ROW, "1d6+1 back at dawn")
        self.assertEqual(page.locator(".item:has-text('Rope') .item-use").count(), 0)
        page.click("button[aria-label='Use Wand of Magic Missiles']")
        # No more than three at once, its text says.
        self.shows(page, "How many charges of Wand of Magic Missiles?", ".action-sheet")
        self.assertEqual(page.locator(".action-sheet button.sheet-act").all_inner_texts(),
                         ["1 charge", "2 charges", "3 charges", "Cancel"])
        self.press(page, "2 charges", ".action-sheet")
        self.came(lambda: self.carried("wand").get("charges"), {"left": 5, "day": 12})
        self.row(page, WAND_ROW, "5 of 7 charges")
        self.came(self.story, [{"item": "Wand of Magic Missiles", "itemKey": "wand-of-magic-missiles",
                                "day": 12, "charges": 2, "left": 5}])
        self.assertEqual(page.crashed, [])

    def test_an_empty_one_waits_for_dawn_and_the_deck_brings_it(self):
        self.pack([{**WAND, "charges": {"left": 0, "day": 12}}, ROPE])
        page = self.inventory()
        self.row(page, WAND_ROW, "No charges until dawn")
        self.assertTrue(page.is_disabled("button[aria-label='Use Wand of Magic Missiles']"))
        desk = self.open("dm-deck", role="dm")
        self.press(desk, "Advance the day")
        self.came(lambda: self.disk("campaigns", "c")["day"], 13)
        back = self.charges(page)
        self.assertGreaterEqual(back, 2)                 # 1d6+1
        self.assertTrue(page.is_enabled("button[aria-label='Use Wand of Magic Missiles']"))
        # Nothing was written for the dawn: the count is worked out from the day.
        self.assertEqual(self.carried("wand")["charges"], {"left": 0, "day": 12})
        # And it is the same number on another phone, and on this one drawn again.
        other = self.inventory()
        self.row(other, WAND_ROW, f"{back} of 7 charges")
        page.reload()
        page.wait_for_selector("main [data-rendered='sheet'] button:visible")
        self.press(page, "Inventory")
        self.row(page, WAND_ROW, f"{back} of 7 charges")
        # A use after the dawn writes what is left, on the new day.
        page.click("button[aria-label='Use Wand of Magic Missiles']")
        self.press(page, "1 charge", ".action-sheet")
        self.came(lambda: self.carried("wand")["charges"], {"left": back - 1, "day": 13})
        self.assertEqual(page.crashed, [])

    def test_the_last_charge_of_one_that_may_crumble_is_asked_for(self):
        self.pack([{**WAND, "charges": {"left": 1, "day": 12}}, ROPE])
        page = self.inventory()
        self.row(page, WAND_ROW, "1 of 7 charges")
        page.click("button[aria-label='Use Wand of Magic Missiles']")
        self.shows(page, "Spend the last charge of Wand of Magic Missiles?", ".action-sheet")
        self.shows(page, "On a 1, the wand crumbles into ashes and is destroyed.", ".action-sheet")
        self.press(page, "Cancel", ".action-sheet")
        page.wait_for_selector(".action-sheet", state="detached")
        self.assertEqual(self.carried("wand")["charges"], {"left": 1, "day": 12})
        self.assertEqual(self.story(), [])
        page.click("button[aria-label='Use Wand of Magic Missiles']")
        self.press(page, "Spend the last charge", ".action-sheet")
        self.came(lambda: self.carried("wand")["charges"], {"left": 0, "day": 12})
        self.row(page, WAND_ROW, "No charges until dawn")
        self.came(lambda: [(p["charges"], p["left"]) for p in self.story()], [(1, 0)])
        self.assertEqual(page.crashed, [])

    def test_a_use_past_empty_or_past_what_one_use_may_spend_is_refused(self):
        # The button is off at none, so the rule is asked of the module the button goes through.
        page = self.inventory()
        got = page.evaluate("""async () => {
          const { chargeSpec, chargesNow, spend } = await import('/core/charges.js');
          const wand = { id: 'wand', name: 'Wand of Magic Missiles', charges: { left: 2, day: 12 } };
          const spec = chargeSpec(wand);
          const said = (r) => [r.ok, r.reason, chargesNow(r.item, spec, 12).left];
          return [said(spend(wand, spec, 12, 3)), said(spend(wand, spec, 12, 4)), said(spend(wand, spec, 12, 2)),
                  said(spend({ ...wand, charges: { left: 0, day: 12 } }, spec, 12, 1))]; }""")
        self.assertEqual(got, [[False, "empty", 2], [False, "too many", 2], [True, "ok", 0], [False, "empty", 0]])


class APotion(Screens):
    def test_it_is_drunk_from_the_stack_and_heals_by_its_dice(self):
        page = self.inventory()
        self.row(page, POTION_ROW, "x2")
        self.row(page, POTION_ROW, "Heals 2d4+2")
        page.click("button[aria-label='Drink Potion of Healing']")
        self.came(lambda: self.carried("pot")["qty"], 1)
        self.came(lambda: len(self.story()), 1)
        told = self.story()[0]
        hp = self.disk("characters", "kim")["hp"]
        self.assertEqual((told["item"], told["itemKey"], told["day"], told["usedUp"]),
                         ("Potion of Healing", "potion-of-healing", 12, True))
        self.assertEqual(told["roll"]["expr"], "2d4+2")
        self.assertTrue(4 <= told["roll"]["total"] <= 10, told)
        self.assertEqual((hp["current"], hp["max"]), (10 + told["roll"]["total"], 28))
        self.assertEqual(told["healed"], told["roll"]["total"])
        page.locator(POTION_ROW).filter(has_not_text="x2").first.wait_for()
        # The last of them: the entry goes, and the rest of the pack stays in its order.
        page.click("button[aria-label='Drink Potion of Healing']")
        self.came(lambda: [i["id"] for i in self.disk("characters", "kim")["inventory"]], ["wand", "rope"])
        page.wait_for_selector(POTION_ROW, state="detached")
        self.came(lambda: len(self.story()), 2)
        self.assertEqual(page.crashed, [])

    def test_it_never_heals_past_full(self):
        self.pack([POTION], hp=27)
        page = self.open()
        self.press(page, "Inventory")
        page.click("button[aria-label='Drink Potion of Healing']")
        self.came(lambda: self.disk("characters", "kim")["hp"]["current"], 28)
        self.came(lambda: [p["healed"] for p in self.story()], [1])


class WithNoCampaign(Screens):
    campaign = None

    def test_a_nights_sleep_is_the_dawn(self):
        self.pack([{**WAND, "charges": {"left": 0, "day": 0}}, ROPE], hp=28)
        page = self.inventory()
        self.row(page, WAND_ROW, "No charges until dawn")
        self.press(page, "Overview")
        self.press(page, "Long rest")
        self.came(lambda: self.disk("characters", "kim").get("restDay"), 1)
        self.press(page, "Inventory")
        self.assertGreaterEqual(self.charges(page), 2)
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
