"""The market put right, at the server and in a browser.

What a player is sent of a shop, then what each seat reads on its own screen:
a price in gold, what a thing is and does, haggling that ends where the DM
said, and a shop that minds what the party has done.
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

import tests.test_link as link
from tests.test_link import Browser, hero
from tools import table

ROOT = Path(__file__).resolve().parent.parent
CAMPAIGN = {"id": "c", "name": "The Drowned Bell", "active": True, "day": 12, "seed": 7,
            "currentRegionId": "r1", "lore": [], "clocks": [],
            "factions": [{"id": "fac-salt-guild-abc", "name": "Salt Guild", "standing": 3, "public": False,
                          "agenda": "", "colour": "#105810"}],
            "regions": [{"id": "r1", "name": "Salt March", "terrain": "swamp", "priceMod": 1}]}
ROPE = {"key": "k1", "name": "Rope", "kind": "gear", "priceCp": 100, "costCp": 100, "qty": 3}
PLATE = {"key": "k2", "name": "Plate Armor", "kind": "armor", "priceCp": 150000, "costCp": 150000, "qty": 1,
         "ac": "18", "category": "Heavy Armor (10 Minutes to Don and 5 Minutes to Doff)"}
CLOAK = {"key": "k3", "name": "Cloak of Protection", "kind": "magic", "rarity": "Uncommon", "attunement": True,
         "priceCp": 46000, "costCp": 40000, "qty": 1, "reserve": True}
SHOP = {"id": "s1", "name": "Wick's", "type": "general", "size": "town", "campaignId": "c",
        "vendor": "Tobias", "standing": 0, "factionId": None, "stock": [ROPE, PLATE, CLOAK]}
PLAYER = {"id": "p-kim", "role": "player", "characterIds": ["kim"]}
DM = {"id": "p-dm", "role": "dm"}


class WhatAPlayerIsSent(unittest.TestCase):
    def names(self, shop, reader=PLAYER):
        return [i["name"] for i in table.redact_shop(shop, reader)["stock"]]

    def test_what_is_kept_for_friends_is_not_sent_to_strangers(self):
        self.assertEqual(self.names(SHOP), ["Rope", "Plate Armor"])
        self.assertEqual(self.names({**SHOP, "standing": 1}), ["Rope", "Plate Armor"])
        self.assertEqual(self.names({**SHOP, "standing": 2}), ["Rope", "Plate Armor", "Cloak of Protection"])
        self.assertEqual(self.names({**SHOP, "standing": -9}), ["Rope", "Plate Armor"])

    def test_the_dm_and_a_game_with_no_table_read_all_of_it(self):
        for reader in (DM, None):
            self.assertEqual(table.redact_shop({**SHOP, "factionId": "fac-x"}, reader), {**SHOP, "factionId": "fac-x"})

    def test_the_faction_a_shop_follows_is_never_sent(self):
        # Its id is made out of its name, and the players may not know of it.
        seen = table.redact_shop({**SHOP, "factionId": "fac-salt-guild-abc", "standing": 5}, PLAYER)
        self.assertNotIn("factionId", seen)
        self.assertNotIn("salt", json.dumps(seen).lower())
        self.assertEqual(seen["standing"], 5)

    def test_a_regard_that_is_no_number_is_neutral(self):
        for odd in ("friendly", None, [], {"a": 1}, "nan", "inf", "5", True, float("inf"), float("nan")):
            self.assertEqual(self.names({**SHOP, "standing": odd}), ["Rope", "Plate Armor"])
        # A whole number too long to be a float is still a number, and a high one.
        self.assertEqual(len(self.names({**SHOP, "standing": 10 ** 400})), 3)
        self.assertEqual(len(self.names({**SHOP, "standing": -(10 ** 400)})), 2)
        self.assertEqual([len(self.names({**SHOP, "standing": n})) for n in (1.4, 1.5, 2.5)], [2, 3, 3])
        self.assertEqual(table.redact_shop("not a shop", PLAYER), "not a shop")
        self.assertEqual(table.redact_shop({"id": "x", "stock": "none"}, PLAYER), {"id": "x", "stock": "none"})

    def test_the_rule_is_the_one_every_other_route_uses(self):
        self.assertIs(table.PLAYER_SEES["shops"], table.redact_shop)

    def test_friendly_starts_where_the_app_says_it_does(self):
        src = (ROOT / "app/modes/shop/pricing.js").read_text(encoding="utf-8")
        neutral = re.search(r"id: 'neutral'.*?upTo: (-?\d+)", src, re.S)
        friendly = re.search(r"id: 'friendly'.*?reserve: (\w+)", src, re.S)
        self.assertEqual(int(neutral.group(1)) + 1, table.SHOP_FRIENDLY_FROM)
        self.assertEqual(friendly.group(1), "true")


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
    def setUp(self):
        super().setUp()
        self.keep("campaigns", CAMPAIGN)
        self.keep("shops", SHOP)
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "currency": {"gp": 50}, "inventory": [
            {"id": "jav", "name": "Javelin", "kind": "weapon", "qty": 2, "costCp": 50},
            {"id": "cloak", "name": "Cloak of Protection", "kind": "magic", "rarity": "Uncommon", "attunement": True, "qty": 1},
            {"id": "key", "name": "A silver key", "kind": "gear", "qty": 1}]})

    def keep(self, kind, record):
        self.sandbox.write_record(kind, record["id"], record)

    def disk(self, kind, rid):
        return json.loads((self.sandbox.data / kind / f"{rid}.json").read_text(encoding="utf-8"))

    def story(self, kind):
        path = self.sandbox.data / "events.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [e for e in map(json.loads, lines) if e["type"] == kind]

    def open(self, mode, role="player"):
        page = self.page(role=role, last="kim")
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.goto(f"{self.base}/#{mode}")
        page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
        return page

    def counter(self, shop=None):
        if shop:
            self.keep("shops", shop)
        page = self.open("shop")
        self.press(page, "Wick's")
        page.wait_for_selector(".stall")
        return page

    def came(self, ask, want):
        end = link.time.monotonic() + 8
        while (got := ask()) != want and link.time.monotonic() < end:
            self.contexts[-1].pages[0].wait_for_timeout(50)
        self.assertEqual(got, want)


class AtTheCounter(Screens):
    def test_a_price_is_in_gold_and_a_thing_says_what_it_is(self):
        page = self.counter()
        self.shows(page, "1,500 GP", ".goods")
        self.assertNotIn(" PP", page.inner_text(".goods"))
        self.assertNotIn("Cloak of Protection", page.inner_text(".goods"))
        page.click(".goods-about summary:has-text('Plate Armor')")
        self.shows(page, "Armor Class 18", ".goods")
        self.shows(page, "Disadvantage on Stealth", ".goods")
        self.assertEqual(page.crashed, [])

    def test_haggling_ends_where_the_dm_said(self):
        page = self.counter({**SHOP, "haggle": {"on": True, "tries": 1, "most": 5}})
        self.shows(page, "1 try left today", ".haggle")
        self.press(page, "Haggle")
        self.came(lambda: len(self.story("haggle")), 1)
        said = self.story("haggle")[0]["payload"]
        self.assertLessEqual(said["attitude"], 5)
        self.assertEqual(said["day"], 12)
        page.wait_for_selector(".haggle button", state="detached")
        self.assertRegex(page.inner_text(".haggle"), r"heard enough for today|no lower than 5% off")
        self.assertEqual(page.crashed, [])

    def test_a_shop_that_does_not_haggle_says_so(self):
        page = self.counter({**SHOP, "haggle": {"on": False}})
        self.shows(page, "Tobias does not haggle", ".haggle")
        self.assertEqual(page.locator(".haggle button").count(), 0)

    def test_friends_pay_less_and_see_under_the_counter(self):
        page = self.counter({**SHOP, "standing": 3})
        self.shows(page, "Friendly", ".stall-regard")
        self.shows(page, "Cloak of Protection", ".goods")
        self.shows(page, "From under the counter", ".goods")
        self.shows(page, "9 SP, 5 CP", ".goods")
        page.click("button[aria-label='Buy Rope for 9 SP, 5 CP']")
        self.came(lambda: [e["payload"]["priceCp"] for e in self.story("purchase")], [95])

    def test_the_unfriendly_pay_more_and_may_not_haggle(self):
        page = self.counter({**SHOP, "standing": -3})
        self.shows(page, "1 GP, 1 SP", ".goods")
        self.shows(page, "will not hear an offer", ".haggle")
        self.assertEqual(page.locator(".haggle button").count(), 0)

    def test_the_hostile_are_not_served(self):
        page = self.counter({**SHOP, "standing": -8})
        self.shows(page, "will not serve you", ".stall-regard")
        self.assertTrue(page.is_disabled("button[aria-label^='Buy Rope']"))

    def test_the_dm_changes_a_rule_and_the_counter_follows(self):
        page = self.counter()
        self.shows(page, "3 tries left today", ".haggle")
        desk = self.open("dm-world", role="dm")
        desk.evaluate("""async () => { const { db } = await import('/core/db.js');
          const shop = (await db.list('shops')).find((s) => s.id === 's1');
          await db.put('shops', { ...shop, standing: 2, haggle: { on: true, tries: 5, most: 10 } }); }""")
        self.shows(page, "5 tries left today", ".haggle")
        self.shows(page, "Cloak of Protection", ".goods")


class InThePack(Screens):
    def test_a_thing_in_the_pack_says_what_it_is_and_keeps_a_note(self):
        page = self.open("sheet")
        self.press(page, "Inventory")
        page.click(".item:has-text('Javelin') summary")
        self.shows(page, "1d6 Piercing", "main")
        page.click(".item:has-text('Cloak of Protection') summary")
        self.shows(page, "bonus to Armor Class and saving throws", "main")
        page.click(".item:has-text('A silver key') summary")
        self.shows(page, "No book says what this is", "main")
        page.fill("textarea[aria-label='Your note on A silver key']", "Opens the vault under the mill.")
        self.press(page, "Keep my note", ".item:has-text('A silver key')")
        self.came(lambda: self.disk("characters", "kim")["inventory"][2].get("note"), "Opens the vault under the mill.")
        self.shows(page, "Opens the vault under the mill.", ".item-note")
        self.assertEqual(page.crashed, [])


class OnTheDesk(Screens):
    def shops(self):
        page = self.open("dm-world", role="dm")
        self.press(page, "Shops")
        page.click("summary:text-is(\"Wick's\")")
        return page

    def test_the_dm_reads_rarity_book_price_and_what_a_thing_does(self):
        page = self.shops()
        fold = "details[data-shop='s1']"
        self.shows(page, "Book price", fold)
        self.shows(page, "Magic, Uncommon", fold)
        self.shows(page, "Kept for friends", fold)
        self.shows(page, "400 GP", fold)          # what the book says a cloak is worth
        self.shows(page, "460 GP", fold)          # what this keeper asks
        page.click(f"{fold} summary:has-text('Cloak of Protection')")
        self.shows(page, "bonus to Armor Class and saving throws", fold)
        self.assertEqual(page.crashed, [])

    def test_the_dm_limits_haggling_and_sets_the_regard(self):
        page = self.shops()
        fold = "details[data-shop='s1']"
        # Past the most there is, it is kept at the most, and the box says so.
        page.fill(f"{fold} input[aria-label='Most off, in percent']", "50")
        page.press(f"{fold} input[aria-label='Most off, in percent']", "Tab")
        self.came(lambda: self.disk("shops", "s1").get("haggle"), {"on": True, "tries": 3, "most": 30})
        self.until(page, "(s) => document.querySelector(s)?.value === '30'", f"{fold} input[aria-label='Most off, in percent']")
        page.fill(f"{fold} input[aria-label='Most off, in percent']", "10")
        page.press(f"{fold} input[aria-label='Most off, in percent']", "Tab")
        self.came(lambda: self.disk("shops", "s1").get("haggle"), {"on": True, "tries": 3, "most": 10})
        page.fill(f"{fold} input[aria-label='Regard for the party']", "-7")
        page.press(f"{fold} input[aria-label='Regard for the party']", "Tab")
        self.came(lambda: self.disk("shops", "s1")["standing"], -7)
        self.shows(page, "Hostile", fold)
        page.uncheck(f"{fold} input[aria-label='Players may haggle here']")
        self.came(lambda: self.disk("shops", "s1")["haggle"]["on"], False)
        self.shows(page, "The price asked is the price.", fold)
        self.assertEqual(page.crashed, [])

    def test_a_shop_that_follows_a_faction_stands_where_it_stands(self):
        page = self.shops()
        fold = "details[data-shop='s1']"
        page.select_option(f"{fold} select[aria-label='Follows a faction']", "fac-salt-guild-abc")
        self.came(lambda: (self.disk("shops", "s1")["standing"], self.disk("shops", "s1")["factionId"]),
                  (3, "fac-salt-guild-abc"))
        self.shows(page, "It moves with Salt Guild's standing.", fold)
        self.assertTrue(page.is_disabled(f"{fold} input[aria-label='Regard for the party']"))

    def test_the_dm_looks_into_a_pack(self):
        page = self.open("dm-stage", role="dm")
        page.click("summary:text-is('What they carry')")
        self.shows(page, "Cloak of Protection", ".party-packs")
        page.click(".party-packs summary:has-text('Cloak of Protection')")
        self.shows(page, "bonus to Armor Class and saving throws", ".party-packs")
        self.assertEqual(page.crashed, [])

    def test_a_note_read_by_the_dm_is_not_called_theirs(self):
        kim = self.disk("characters", "kim")
        kim["inventory"][2]["note"] = "Opens the vault under the mill."
        self.keep("characters", kim)
        page = self.open("dm-stage", role="dm")
        page.click("summary:text-is('What they carry')")
        page.click(".party-packs summary:has-text('A silver key')")
        self.shows(page, "Their note Opens the vault under the mill.", ".party-packs")
        self.assertNotIn("Your note", page.inner_text(".party-packs"))


if __name__ == "__main__":
    unittest.main()
