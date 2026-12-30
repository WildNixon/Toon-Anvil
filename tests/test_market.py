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
from tests import _phone_pack as pack
from tests._harness import LiveServer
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
        self.assertEqual((seen["standing"], seen["regard"]), (5, 5))

    def test_how_good_custom_is_counted_is_never_sent(self):
        # What a player is told is the regard in effect, and not when the DM last spoke or what they took off.
        for more in ({}, {"factionId": "fac-salt-guild-abc"}, {"regard": 9}):
            seen = table.redact_shop({**SHOP, **more, "standing": 1, "custom": {"on": False, "from": 41200}}, PLAYER)
            with self.subTest(more):
                self.assertNotIn("custom", seen)
                self.assertNotIn("41200", json.dumps(seen))
                self.assertEqual(seen["regard"], 1)
        self.assertEqual(len(table.redact_shop({**SHOP, "regard": 9}, PLAYER)["stock"]), 2)

    def test_a_regard_that_is_no_number_is_neutral(self):
        for odd in ("friendly", None, [], {"a": 1}, "nan", "inf", "5", True, float("inf"), float("nan")):
            self.assertEqual(self.names({**SHOP, "standing": odd}), ["Rope", "Plate Armor"])
        # A whole number too long to be a float is still a number, and a high one.
        self.assertEqual(len(self.names({**SHOP, "standing": 10 ** 400})), 3)
        self.assertEqual(len(self.names({**SHOP, "standing": -(10 ** 400)})), 2)
        self.assertEqual([len(self.names({**SHOP, "standing": n})) for n in (1.4, 1.5, 2.5)], [2, 3, 3])
        self.assertEqual(table.redact_shop("not a shop", PLAYER), "not a shop")
        self.assertEqual(table.redact_shop({"id": "x", "stock": "none"}, PLAYER), {"id": "x", "stock": "none", "regard": 0})

    def test_the_rule_is_the_one_every_other_route_uses(self):
        self.assertIs(table.PLAYER_SEES["shops"], table.redact_shop)

    def test_friendly_starts_where_the_app_says_it_does(self):
        src = (ROOT / "app/modes/shop/pricing.js").read_text(encoding="utf-8")
        neutral = re.search(r"id: 'neutral'.*?upTo: (-?\d+)", src, re.S)
        friendly = re.search(r"id: 'friendly'.*?reserve: (\w+)", src, re.S)
        self.assertEqual(int(neutral.group(1)) + 1, table.SHOP_FRIENDLY_FROM)
        self.assertEqual(friendly.group(1), "true")


class ForgedAtTheCounter(LiveServer):
    """What a seated player may write of a shop: their own buying, of what
    they are shown, and haggling no further than the DM lets it go."""

    def setUp(self):
        super().setUp()
        self.shop = {**SHOP, "haggle": {"on": True, "tries": 3, "most": 10}}
        self.sandbox.write_record("shops", "s1", self.shop)
        for hid, name in (("kim", "Kim Ironhand"), ("bo", "Bo Reed")):
            self.sandbox.write_record("characters", hid, hero(hid, name))

    def host(self):
        out = self.post("/api/table/open", {"name": "DM"}).body
        self.dm, self.code = out["token"], out["code"]
        self.post("/api/table/start", {}, token=self.dm)
        self.kim, self.bo = (self.seat(n, h) for n, h in (("Kim", "kim"), ("Bo", "bo")))

    def seat(self, name, claim):
        token = self.post("/api/table/join", {"code": self.code, "name": name}).body["token"]
        self.assertEqual(self.post("/api/table/claim", {"characterId": claim}, token=token).status, 200)
        return token

    def haggle(self, attitude, who="kim", token=None, shop="s1"):
        return self.post("/api/events", {"type": "haggle", "characterId": who, "payload": {
            "shopId": shop, "attitude": attitude, "day": 12}}, token=token)

    def buy(self, key, who="kim", token=None, shop="s1"):
        return self.post("/api/events", {"type": "purchase", "characterId": who, "payload": {
            "shopId": shop, "stockKey": key}}, token=token)

    def written(self):
        path = self.sandbox.data / "events.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [(e["type"], e.get("characterId")) for e in map(json.loads, lines)
                if e["type"] in ("haggle", "purchase")]

    def refused(self, res, why):
        self.assertEqual(res.status, 403, res.body)
        self.assertIn(why, res.body["error"])

    def test_a_price_nobody_won_is_not_written(self):
        self.host()
        for attitude in (99, 11, 10.5, -16, -99, "10", True, None, [5]):
            with self.subTest(attitude=attitude):
                self.refused(self.haggle(attitude, token=self.kim), "further than the keeper")
        for attitude in (10, 9, 0, -5, -15):
            with self.subTest(attitude=attitude):
                self.assertEqual(self.haggle(attitude, token=self.kim).status, 200)
        self.assertEqual(self.written(), [("haggle", "kim")] * 5)

    def test_nobody_haggles_or_buys_for_another_players_hero(self):
        self.host()
        self.refused(self.haggle(-15, who="bo", token=self.kim), "only the player of that hero")
        self.refused(self.buy("k1", who="bo", token=self.kim), "only the player of that hero")
        for nobody in (None, "", "nobody", ["kim"]):
            self.refused(self.haggle(5, who=nobody, token=self.kim), "only the player of that hero")
        self.assertEqual(self.haggle(-5, who="bo", token=self.bo).status, 200)
        self.assertEqual(self.written(), [("haggle", "bo")])

    def test_what_is_kept_for_friends_is_not_sold_to_a_stranger(self):
        self.host()
        self.refused(self.buy("k3", token=self.kim), "not on the shelf")
        for key in ("k9", "", None, 3, ["k1"]):
            self.refused(self.buy(key, token=self.kim), "not on the shelf")
        self.assertEqual(self.buy("k1", token=self.kim).status, 200)
        # One good line does not carry a made-up one in with it.
        both = [{"type": "purchase", "characterId": "kim", "payload": {"shopId": "s1", "stockKey": k}}
                for k in ("k2", "k3")]
        self.refused(self.post("/api/events", both, token=self.kim), "not on the shelf")
        self.assertEqual(self.written(), [("purchase", "kim")])
        self.sandbox.write_record("shops", "s1", {**self.shop, "standing": 2})
        self.assertEqual(self.buy("k3", token=self.kim).status, 200)

    def test_a_shop_that_does_not_haggle_hears_no_offer(self):
        self.host()
        for shut in ({"haggle": {"on": False, "most": 20}}, {"standing": -2}, {"standing": -9}):
            self.sandbox.write_record("shops", "s1", {**self.shop, **shut})
            with self.subTest(shut):
                self.refused(self.haggle(5, token=self.kim), "does not haggle")
        self.sandbox.write_record("shops", "s1", {**self.shop, "standing": -1})
        self.assertEqual(self.haggle(5, token=self.kim).status, 200)

    def test_the_limit_is_the_one_the_app_reads(self):
        self.host()
        for said, most in ((None, 20), ({}, 20), ({"most": 0}, 0), ({"most": 99}, 30), ({"most": 4.5}, 5),
                           ({"most": -3}, 0), ("often", 20)):
            self.sandbox.write_record("shops", "s1", {**SHOP, "haggle": said})
            with self.subTest(said):
                self.assertEqual(self.haggle(most, token=self.kim).status, 200)
                self.refused(self.haggle(most + 1, token=self.kim), "further than the keeper")
        src = (ROOT / "app/modes/shop/pricing.js").read_text(encoding="utf-8")
        ask = lambda pattern: int(re.search(pattern, src, re.S).group(1))          # noqa: E731
        self.assertEqual(ask(r"HAGGLE_LOWEST = (-?\d+)"), table.HAGGLE_LOWEST)
        self.assertEqual(ask(r"HAGGLE_MOST = (\d+)"), table.HAGGLE_MOST)
        self.assertEqual(ask(r"HAGGLE = \{[^}]*most: (\d+)"), table.HAGGLE_USUAL)
        self.assertEqual(ask(r"id: 'unfriendly'.*?upTo: (-?\d+)") + 1, table.SHOP_HAGGLES_FROM)
        self.assertRegex(src, r"id: 'unfriendly'[^}]*haggles: false")
        self.assertRegex(src, r"id: 'neutral'[^}]*haggles: true")

    def test_the_dm_and_a_stall_nobody_kept_are_left_alone(self):
        self.host()
        self.assertEqual(self.haggle(99, token=self.dm).status, 200)
        self.assertEqual(self.buy("k3", who="bo", token=self.dm).status, 200)
        # A stall a player drew and did not keep is theirs: nobody else has it.
        self.assertEqual(self.buy("0-rope", token=self.kim, shop="shop-mine").status, 200)
        self.assertEqual(self.haggle(20, token=self.kim, shop="shop-mine").status, 200)
        self.refused(self.haggle(20, who="bo", token=self.kim, shop="shop-mine"), "only the player of that hero")
        self.assertEqual(self.post("/api/events", {"type": "purchase", "payload": {}}).status, 401)

    def test_with_no_table_open_nothing_is_asked(self):
        self.assertEqual(self.haggle(99).status, 200)
        self.assertEqual(self.haggle(-99, who="bo").status, 200)
        self.assertEqual(self.buy("k3").status, 200)
        self.assertEqual(self.buy("k9", who=None).status, 200)
        self.assertEqual(len(self.written()), 4)
        for reader in (None, DM):
            self.assertIsNone(table.refuse_counter([{"type": "haggle", "payload": {"shopId": "s1", "attitude": 99}}], reader))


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

    def counter(self, shop=None, wide=False):
        if shop:
            self.keep("shops", shop)
        page = self.open("shop")
        if wide:
            page.set_viewport_size({"width": 1300, "height": 900})
            self.press(page, "Wick's")
            page.wait_for_selector(".stall")
        else:
            pack.shop(page, "Wick's")
        return page

    def came(self, ask, want):
        end = link.time.monotonic() + 8
        while (got := ask()) != want and link.time.monotonic() < end:
            self.contexts[-1].pages[0].wait_for_timeout(50)
        self.assertEqual(got, want)


class AtTheCounter(Screens):
    def test_a_price_is_in_gold_and_a_thing_says_what_it_is(self):
        for wide in (False, True):
            with self.subTest(wide=wide):
                page = self.counter(wide=wide)
                shelf = ".goods" if wide else ".goods-rows"
                self.shows(page, "1,500 GP", shelf)
                self.assertNotIn(" PP", page.inner_text(shelf))
                self.assertNotIn("Cloak of Protection", page.inner_text(shelf))
                if not wide:
                    pack.ware(page, "Plate Armor")
                    shelf = pack.OWN
                page.click(f"{shelf} .item-about summary:has-text('Plate Armor')")
                self.shows(page, "Armor Class 18", f"{shelf} .item-about[open]")
                self.shows(page, "Disadvantage on Stealth", f"{shelf} .item-about[open]")
                self.assertEqual(page.crashed, [])

    def test_haggling_ends_where_the_dm_said(self):
        page = self.counter({**SHOP, "haggle": {"on": True, "tries": 1, "most": 5}})
        self.shows(page, "1 try left today", "[data-door='haggle']")
        pack.haggle(page)
        self.shows(page, "1 try left today", ".haggle")
        page.click(".haggle button[data-way='persuasion']")
        self.came(lambda: len(self.story("haggle")), 1)
        said = self.story("haggle")[0]["payload"]
        self.assertLessEqual(said["attitude"], 5)
        self.assertEqual(said["day"], 12)
        page.wait_for_selector(".haggle", state="detached")
        self.until(page, "() => /As low as it goes|No more today/.test(document.querySelector(\"[data-door='haggle']\").innerText)")
        pack.haggle(page)
        self.assertEqual(page.locator(".haggle button").count(), 0)
        self.assertRegex(page.inner_text(".haggle"), r"heard enough for today|no lower than 5% off")
        self.assertEqual(page.crashed, [])

    def test_a_shop_that_does_not_haggle_says_so(self):
        page = self.counter({**SHOP, "haggle": {"on": False}})
        pack.haggle(page)
        self.shows(page, "Tobias does not haggle", ".haggle")
        self.assertEqual(page.locator(".haggle button").count(), 0)

    def test_friends_pay_less_and_see_under_the_counter(self):
        page = self.counter({**SHOP, "standing": 3})
        self.shows(page, "Friendly", ".stall-regard")
        self.shows(page, "Cloak of Protection", ".goods-rows")
        self.shows(page, "From under the counter", ".goods-rows")
        self.shows(page, "9 SP, 5 CP", ".goods-rows")
        pack.ware(page, "Rope")
        self.assertEqual(self.story("purchase"), [], "a tap on the shelf buys nothing")
        page.click("button[aria-label='Buy Rope for 9 SP, 5 CP']")
        self.came(lambda: [e["payload"]["priceCp"] for e in self.story("purchase")], [95])

    def test_the_unfriendly_pay_more_and_may_not_haggle(self):
        page = self.counter({**SHOP, "standing": -3})
        self.shows(page, "1 GP, 1 SP", ".goods-rows")
        pack.haggle(page)
        self.shows(page, "will not hear an offer", ".haggle")
        self.assertEqual(page.locator(".haggle button").count(), 0)

    def test_the_hostile_are_not_served(self):
        page = self.counter({**SHOP, "standing": -8})
        self.shows(page, "will not serve you", ".stall-regard")
        pack.ware(page, "Rope")
        self.assertTrue(page.is_disabled("button[aria-label^='Buy Rope']"))

    def test_the_dm_changes_a_rule_and_the_counter_follows(self):
        page = self.counter()
        pack.haggle(page)
        self.shows(page, "3 tries left today", ".haggle")
        desk = self.open("dm-world", role="dm")
        desk.evaluate("""async () => { const { db } = await import('/core/db.js');
          const shop = (await db.list('shops')).find((s) => s.id === 's1');
          await db.put('shops', { ...shop, standing: 2, haggle: { on: true, tries: 5, most: 10 } }); }""")
        self.shows(page, "5 tries left today", ".haggle")
        self.shows(page, "Cloak of Protection", ".goods-rows")


class AtAnOpenTable(Screens):
    def test_a_seated_player_still_buys_and_haggles(self):
        self.keep("shops", {**SHOP, "standing": 3, "haggle": {"on": True, "tries": 2, "most": 10}})
        self.host()
        page = self.page(token=self.seat("Kim", claim="kim"), last="kim")
        page.goto(f"{self.base}/#shop")
        page.wait_for_selector("main [data-rendered='shop'] button:visible")
        pack.shop(page, "Wick's")
        self.shows(page, "Cloak of Protection", ".goods-rows")
        pack.ware(page, "Rope")
        page.click("button[aria-label='Buy Rope for 9 SP, 5 CP']")
        self.came(lambda: [e["payload"]["stockKey"] for e in self.story("purchase")], ["k1"])
        page.wait_for_selector(".action-sheet", state="detached")
        pack.haggle(page)
        page.click(".haggle button[data-way='persuasion']")
        self.came(lambda: len(self.story("haggle")), 1)
        said = self.story("haggle")[0]
        self.assertEqual(said["characterId"], "kim")
        self.assertTrue(-15 <= said["payload"]["attitude"] <= 10)


class OnlyTheDmMakes(Screens):
    """A player's screens have no generator, and nothing made comes from there."""
    ASK = """async () => { const p = await import('/core/providers.js'); const { drawFor } = await import('/core/portraits.js');
      const got = await Promise.all([p.generateText({ prompt: 'x' }), p.generateImage({ prompt: 'x' }), p.generateSound({ prompt: 'x' }),
        p.searchSounds({ query: 'x' })]);
      return got.map((r) => [r.ok, r.reason]); }"""

    def test_a_player_has_no_generator_and_reaches_the_dms_when_alone(self):
        page = self.open("shop")
        self.assertNotRegex(page.inner_text("main"), "Stock a shop|Generate|Settlement|Keep this shop")
        self.assertEqual(page.locator("main button:has-text('Close this shop')").count(), 0)
        (self.sandbox.data / "shops" / "s1.json").unlink()
        page = self.open("shop")
        self.shows(page, "No shop is open", "main")
        self.press(page, "Open a shop as the DM")
        page.wait_for_selector("main button:text-is('Stock a shop')")
        self.assertEqual(page.evaluate("location.hash"), "#dm-world")
        self.assertEqual(page.crashed, [])

    def test_at_a_table_the_player_waits_for_the_dm(self):
        (self.sandbox.data / "shops" / "s1.json").unlink()
        self.host()
        page = self.page(token=self.seat("Kim", claim="kim"), last="kim")
        page.goto(f"{self.base}/#shop")
        self.shows(page, "The DM opens the shops", "main")
        self.assertEqual(page.locator("main button:has-text('as the DM')").count(), 0)

    def test_words_pictures_and_sounds_are_made_for_the_dm_only(self):
        self.keep("npcs", {"id": "npc-x", "name": "Ilse", "disposition": 0, "notes": []})
        page = self.open("rp")
        asked = []
        page.on("request", lambda r: asked.append(r.url) if r.method == "POST" and "/api/" in r.url else None)
        self.assertEqual(page.evaluate(self.ASK), [[False, "Only the DM can have things made."]] * 4)
        self.assertEqual([u for u in asked if "llm" in u or "image" in u or "sfx" in u], [])
        self.shows(page, "Ilse", "main")
        self.assertEqual(page.locator("main button:has-text('portrait')").count(), 0)


LOOK = {"id": "look", "name": "Old sword", "kind": "weapon", "qty": 1, "equipped": False, "base": "Longsword", "costCp": 1500,
        "text": "Notched.", "veil": "u-0123456789abcdef"}
FLAME = {"id": "look", "name": "Flame Tongue", "kind": "magic", "rarity": "Rare", "magical": True, "qty": 1, "equipped": False, "costCp": 400000}
UNSAID = "Nobody has said what this is."


class ALookIsSold(Screens):
    """A thing nobody has named goes for what it looks to be, and only after a question."""

    def pack(self, *things):
        self.keep("characters", {**self.disk("characters", "kim"), "inventory": list(things)})

    def row(self, page, words=LOOK["name"]):
        """The thing in the list of what can be sold to this shop, and its sheet."""
        pack.shut(page)
        if not page.locator(".is-sell").count():
            page.click("[data-door='sell-here']")
        return page.locator(".sell-rows .p-ware", has_text=words)

    def asked(self, page, words=LOOK["name"]):
        self.row(page, words).click()
        page.wait_for_selector(pack.OWN)
        return page.locator(f"{pack.OWN} .f-main")

    def has(self):
        return [i["name"] for i in self.disk("characters", "kim")["inventory"]]

    def test_a_look_is_sold_as_it_looks(self):
        self.pack(LOOK)
        page = self.counter()
        self.assertIn(UNSAID, self.row(page).inner_text())
        press = self.asked(page)
        self.assertEqual([b.get_attribute("aria-label") for b in press.all()], ["Sell Old sword as it looks for 7 GP, 5 SP"])
        self.shows(page, UNSAID, ".action-sheet")
        self.assertEqual((self.has(), self.story("sale")), (["Old sword"], []), "one press sells nothing")
        self.press(page, "Keep it", ".action-sheet")
        page.wait_for_timeout(300)
        self.assertEqual((self.has(), self.story("sale")), (["Old sword"], []))
        press = self.asked(page)
        for width in (390, 360):
            page.set_viewport_size({"width": width, "height": 844})
            self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), width)
        press.click()
        self.came(lambda: len(self.story("sale")), 1)
        now = self.disk("characters", "kim")
        worth = {"pp": 1000, "gp": 100, "sp": 10, "cp": 1}
        self.assertEqual((now["inventory"], sum(worth.get(c, 0) * n for c, n in now["currency"].items())), ([], 5750))
        said = self.story("sale")[0]["payload"]
        self.assertEqual({k: said.get(k) for k in ("item", "priceCp", "qty", "veil", "vendor", "shopId", "day")},
                         {"item": "Old sword", "priceCp": 750, "qty": 1, "veil": LOOK["veil"], "vendor": "Wick's", "shopId": "s1", "day": 12})
        self.assertEqual(page.crashed, [])

    def test_named_while_the_sheet_was_open_it_is_not_sold(self):
        """The same id in the same place, and another thing. The news of it has not reached this phone."""
        for now in (FLAME, {**LOOK, "costCp": 9000}, {**LOOK, "veil": "u-fedcba9876543210"}):
            with self.subTest(now["name"], cost=now["costCp"]):
                self.pack(LOOK)
                page = self.counter()
                press = self.asked(page)
                for way in ("**/api/changes**", "**/api/stream**"):
                    page.route(way, lambda r: r.abort())
                self.pack(now)
                press.click()
                self.shows(page, "It is not as it was. Look again.")
                self.assertEqual(self.disk("characters", "kim")["inventory"], [now])
                self.assertEqual((self.disk("characters", "kim")["currency"], self.story("sale")), ({"gp": 50}, []))
                self.shows(page, now["name"], ".sell-rows")
                self.assertEqual(page.crashed, [])

    def test_a_look_worth_nothing_has_no_button(self):
        self.pack({**LOOK, "name": "Grey ring", "kind": "gear", "costCp": 0}, {**LOOK, "id": "l2", "name": "Bent pin", "costCp": 1},
                  {"id": "key", "name": "A silver key", "kind": "gear", "qty": 1})
        page = self.counter()
        for name in ("Grey ring", "Bent pin"):
            self.assertEqual(self.asked(page, name).count(), 0)
            self.shows(page, f"{UNSAID} It does not look worth anything to a shop.", pack.OWN)
        self.assertEqual(self.asked(page, "A silver key").count(), 1, "a named thing is as it was")

    def test_what_has_a_name_is_sold_at_one_press_and_names_the_shop(self):
        for n, wide in enumerate((False, True), 1):
            with self.subTest(wide=wide):
                page = self.counter(wide=wide)
                if not wide:
                    self.row(page, "Javelin").click()
                page.click(f"button[aria-label='Sell {'' if wide else 'one '}Javelin for 2 SP, 5 CP']")
                self.came(lambda: len(self.story("sale")), n)
                page.wait_for_selector(".action-sheet", state="detached")
                said = self.story("sale")[-1]["payload"]
                self.assertEqual(("veil" in said, said["vendor"]), (False, "Wick's"))


class InThePack(Screens):
    def test_a_thing_in_the_pack_says_what_it_is_and_keeps_a_note(self):
        page = self.open("sheet")
        page.click("#modes [data-place='pack']")
        for name, words in (("Javelin", "1d6 Piercing"), ("Cloak of Protection", "bonus to Armor Class and saving throws"), ("A silver key", "No book says what this is")):
            pack.thing(page, name).locator("summary").click()
            self.shows(page, words, f"{pack.OWN} .item-about[open]")
        page.fill("textarea[aria-label='Your note on A silver key']", "Opens the vault under the mill.")
        self.press(page, "Keep my note", pack.OWN)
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
        self.came(lambda: self.disk("shops", "s1").get("haggle"), {"on": True, "tries": 3, "most": 30, "dc": 15})
        self.until(page, "(s) => document.querySelector(s)?.value === '30'", f"{fold} input[aria-label='Most off, in percent']")
        page.fill(f"{fold} input[aria-label='Most off, in percent']", "10")
        page.press(f"{fold} input[aria-label='Most off, in percent']", "Tab")
        self.came(lambda: self.disk("shops", "s1").get("haggle"), {"on": True, "tries": 3, "most": 10, "dc": 15})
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


class ADraftShelf(Screens):
    """A shop that is stocked and not yet open: the DM works its shelf (ITEM-05, decision D3)."""

    def stocked(self):
        page = self.open("dm-world", role="dm")
        self.press(page, "Shops")
        self.press(page, "Stock a shop")
        page.wait_for_selector(".shelf-draft tr[data-row]")
        return page

    def rows(self, page):
        """The draft as the screen has it: key, name, price in copper, count, kept for friends."""
        return page.evaluate("""() => [...document.querySelectorAll('.shelf-draft tr[data-row]')].map((tr) => ({
          key: tr.dataset.row, name: tr.querySelector('strong').textContent,
          priceCp: Math.round(Number(tr.querySelector("input[aria-label^='Price of']").value) * 100),
          qty: Number(tr.querySelector("input[aria-label^='How many']").value),
          reserve: tr.querySelector("input[type='checkbox']").checked }))""")

    def row(self, page, key):
        return next(r for r in self.rows(page) if r["key"] == key)

    def type_in(self, page, key, label, text):
        box = f".shelf-draft tr[data-row={json.dumps(key)}] input[aria-label^={json.dumps(label)}]"
        page.fill(box, text)
        page.press(box, "Tab")

    def opened(self):
        """The one shop on disk that this test opened."""
        new = [p for p in (self.sandbox.data / "shops").glob("*.json") if p.stem != "s1"]
        try:
            return json.loads(new[0].read_text(encoding="utf-8")) if len(new) == 1 else None
        except FileNotFoundError:                               # closed between the look and the reading
            return None

    def test_the_dearest_are_held_back_until_the_dm_unticks_it(self):
        page = self.stocked()
        rows = self.rows(page)
        want = max(1, int(len(rows) * 0.15 + 0.5)) if len(rows) >= 6 else 0
        kept = [r["key"] for r in rows if r["reserve"]]
        self.assertGreaterEqual(len(rows), 6, "a town's general store is a long shelf")
        self.assertEqual(len(kept), want)
        self.assertGreaterEqual(min(r["priceCp"] for r in rows if r["reserve"]),
                                max(r["priceCp"] for r in rows if not r["reserve"]))
        self.assertTrue(page.is_checked("input[aria-label='Keep the dearest back for friends']"))
        self.shows(page, f"{want} of {len(rows)}", "[data-shelf-desk]")

        # One of them, by itself.
        page.uncheck(f".shelf-draft tr[data-row={json.dumps(kept[0])}] input[type='checkbox']")
        self.until(page, "(n) => document.querySelectorAll('.shelf-draft input[type=checkbox]:checked').length === n", want - 1)
        # All of them.
        page.uncheck("input[aria-label='Keep the dearest back for friends']")
        self.until(page, "() => document.querySelectorAll('.shelf-draft input[type=checkbox]:checked').length === 0")
        self.shows(page, "Nothing is kept back", "[data-shelf-desk]")
        # And the default again.
        page.check("input[aria-label='Keep the dearest back for friends']")
        self.until(page, "(n) => document.querySelectorAll('.shelf-draft input[type=checkbox]:checked').length === n", want)
        self.assertEqual([r["key"] for r in self.rows(page) if r["reserve"]], kept)
        page.uncheck("input[aria-label='Keep the dearest back for friends']")
        self.until(page, "() => document.querySelectorAll('.shelf-draft input[type=checkbox]:checked').length === 0")
        page.fill("input[aria-label='Shop name']", "Nothing Hidden")
        self.press(page, "Open this shop")
        self.came(lambda: (self.opened() or {}).get("name"), "Nothing Hidden")
        shop = self.opened()
        self.assertEqual([i for i in shop["stock"] if i.get("reserve")], [])
        self.assertNotIn("holdBack", shop, "the tick was about the draft; it is not part of a kept shop")
        self.assertEqual(len(table.redact_shop(shop, PLAYER)["stock"]), len(rows), "a stranger is sent the whole shelf")
        self.assertEqual(page.crashed, [])

    def test_the_dm_changes_a_shelf_and_opens_it_as_changed(self):
        page = self.stocked()
        before = self.rows(page)
        first, second, third = (before[i]["key"] for i in (0, 1, 2))
        free = next(r["key"] for r in before if not r["reserve"] and r["key"] not in (first, second, third))

        self.type_in(page, first, "Price of", "12.34")
        self.until(page, "(k) => document.querySelector(`.shelf-draft tr[data-row=\"${k}\"]`).innerText.includes('12 GP')", first)
        self.type_in(page, first, "How many", "7")
        self.until(page, "(k) => document.querySelector(`.shelf-draft tr[data-row=\"${k}\"] input[aria-label^='How many']`).defaultValue === '7'", first)
        # No price and too many: the first is put back, the second is kept at the most there is.
        self.type_in(page, second, "Price of", "0")
        self.type_in(page, second, "How many", "500")
        self.until(page, "(k) => document.querySelector(`.shelf-draft tr[data-row=\"${k}\"] input[aria-label^='How many']`).defaultValue === '99'", second)
        self.assertEqual(self.row(page, second)["priceCp"], before[1]["priceCp"])

        page.check(f".shelf-draft tr[data-row={json.dumps(free)}] input[type='checkbox']")
        self.until(page, "(k) => document.querySelector(`.shelf-draft tr[data-row=\"${k}\"] input[type=checkbox]`).checked", free)
        page.click(f".shelf-draft tr[data-row={json.dumps(third)}] button:text-is('Remove')")
        self.until(page, "(n) => document.querySelectorAll('.shelf-draft tr[data-row]').length === n", len(before) - 1)

        page.fill("input[aria-label='Add a thing by name']", "a thing in no book")
        self.press(page, "Add to the shelf")
        self.shows(page, "nothing was added")
        self.assertEqual(len(self.rows(page)), len(before) - 1)
        page.fill("input[aria-label='Add a thing by name']", "  cloak of PROTECTION ")
        self.press(page, "Add to the shelf")
        self.until(page, "(n) => document.querySelectorAll('.shelf-draft tr[data-row]').length === n", len(before))
        added = self.rows(page)[-1]
        self.assertEqual((added["name"], added["qty"], added["reserve"], bool(re.fullmatch(r"[0-9a-z]{1,8}-cloak-of-protection", added["key"]))),
                         ("Cloak of Protection", 1, False, True))
        self.assertEqual(page.input_value("input[aria-label='Add a thing by name']"), "")
        self.type_in(page, added["key"], "Price of", "380")

        page.fill("input[aria-label='Shop name']", "The Changed Shelf")
        self.type_in(page, first, "How many", "8")           # the name typed is not lost when the shelf is drawn again
        self.until(page, "(k) => document.querySelector(`.shelf-draft tr[data-row=\"${k}\"] input[aria-label^='How many']`).defaultValue === '8'", first)
        self.assertEqual(page.input_value("input[aria-label='Shop name']"), "The Changed Shelf")
        on_screen = self.rows(page)
        self.press(page, "Open this shop")
        self.came(lambda: (self.opened() or {}).get("name"), "The Changed Shelf")
        shop = self.opened()
        kept = {i["key"]: i for i in shop["stock"]}
        self.assertEqual([(i["key"], i["priceCp"], i["qty"], bool(i.get("reserve"))) for i in shop["stock"]],
                         [(r["key"], r["priceCp"], r["qty"], r["reserve"]) for r in on_screen])
        self.assertEqual((kept[first]["priceCp"], kept[first]["qty"]), (1234, 8), "the price is as typed, not rounded")
        self.assertEqual(kept[second]["qty"], 99)
        self.assertTrue(kept[free]["reserve"])
        self.assertNotIn(third, kept)
        self.assertEqual((kept[added["key"]]["priceCp"], kept[added["key"]]["attunement"]), (38000, True))

        # What is kept for friends is refused at the server, not hidden on the screen.
        sent = [i["key"] for i in table.redact_shop(shop, PLAYER)["stock"]]
        self.assertEqual(sent, [i["key"] for i in shop["stock"] if not i.get("reserve")])
        self.assertNotIn(free, sent)
        self.assertIn(free, [i["key"] for i in table.redact_shop({**shop, "standing": 2}, PLAYER)["stock"]])

        # Open, it is written once: its shelf has no box to change it by.
        fold = f"details[data-shop='{shop['id']}']"
        page.click("summary:text-is('The Changed Shelf')")
        self.shows(page, "Cloak of Protection", fold)
        # "Call it" under a thing's words fills the fold "A check" and changes no shelf.
        self.assertEqual(page.locator(f"{fold} .shop-shelf input, {fold} .shop-shelf button:not([data-callit])").count(), 0)
        self.assertEqual(page.locator(".shelf-draft").count(), 0)
        self.assertEqual(page.crashed, [])

    def test_a_thing_is_added_as_the_books_have_it_now(self):
        sash = dict(OneThingToOneHero.SASH)
        rules = sash.pop("effects")
        self.keep("custom-items", sash)
        page = self.stocked()
        before = len(self.rows(page))
        self.keep("custom-items", {**sash, "effects": rules})
        self.keep("custom-items", {**sash, "id": "new-thing", "name": "New Thing"})
        for n, name in enumerate(("Moon Sash", "New Thing"), 1):
            page.fill("input[aria-label='Add a thing by name']", name)
            # Pressed twice while the books are read: one thing.
            page.evaluate("() => { const b = [...document.querySelectorAll('button')].find((x) => x.textContent === 'Add to the shelf'); b.click(); b.click(); }")
            self.until(page, "(n) => document.querySelectorAll('.shelf-draft tr[data-row]').length >= n", before + n)
        page.wait_for_timeout(300)
        self.assertEqual([r["name"] for r in self.rows(page)][before:], ["Moon Sash", "New Thing"])
        self.press(page, "Open this shop")
        self.came(lambda: bool(self.opened()), True)
        self.assertEqual(self.opened()["stock"][before].get("effects"), rules)

    def slow_press(self, page, sel):
        """A finger: down, a moment, up. What is under it is whatever is there at the time."""
        page.locator(sel).scroll_into_view_if_needed()
        at = page.locator(sel).bounding_box()
        page.mouse.move(at["x"] + at["width"] / 2, at["y"] + at["height"] / 2)
        page.mouse.down()
        page.wait_for_timeout(80)
        page.mouse.up()

    def test_a_row_of_the_shelf_fits_a_phone(self):
        page = self.stocked()
        for width in (390, 360):
            page.set_viewport_size({"width": width, "height": 800})
            out = page.evaluate("""(w) => [...document.querySelectorAll('.shelf-draft tr[data-row] :is(input, button)')]
              .map((n) => [n.getAttribute('aria-label'), n.getBoundingClientRect(), n.type])
              .filter(([, r, type]) => r.left < 0 || r.right > w - 8 || (type === 'checkbox' ? r.width > 30 : r.height < 44)).map(([l, r]) => [l, r.right, r.width])""", width)
            self.assertEqual(out, [], width)
            self.assertLessEqual(page.evaluate("() => { const w = document.querySelector('.shelf-draft').parentNode; return w.scrollWidth - w.clientWidth; }"), 0)

    def test_the_first_press_after_typing_in_a_box_counts(self):
        page = self.stocked()
        before = self.rows(page)
        cell = lambda key, label: f".shelf-draft tr[data-row={json.dumps(key)}] input[aria-label^='{label}']"
        page.fill(cell(before[0]["key"], "How many"), "7")
        self.slow_press(page, f".shelf-draft tr[data-row={json.dumps(before[1]['key'])}] button:text-is('Remove')")
        self.until(page, "(n) => document.querySelectorAll('.shelf-draft tr[data-row]').length === n", len(before) - 1, timeout=3)
        self.assertEqual(self.row(page, before[0]["key"])["qty"], 7)
        page.fill(cell(before[0]["key"], "Price of"), "12.34")
        self.slow_press(page, "button:text-is('Open this shop')")
        self.came(lambda: bool(self.opened()), True)
        first = self.opened()["stock"][0]
        self.assertEqual((first["key"], first["priceCp"], first["qty"]), (before[0]["key"], 1234, 7))
        self.assertEqual(page.crashed, [])

    def test_the_first_press_after_typing_a_regard_counts(self):
        page = self.stocked()
        page.fill("input[aria-label='Regard for the party']", "7")
        self.slow_press(page, "button:text-is('Open this shop')")
        self.came(lambda: bool(self.opened()), True)
        self.assertEqual(self.opened()["standing"], 7)
        self.assertEqual(page.crashed, [])

    def test_closing_a_shop_still_asks_once_after_its_panel_is_drawn_again(self):
        page = self.stocked()
        page.click("button:text-is('Open this shop')")
        self.came(lambda: bool(self.opened()), True)
        sid = self.opened()["id"]
        fold = f"details[data-shop='{sid}']"
        page.click(f"{fold} > summary")
        page.fill(f"{fold} input[aria-label='Regard for the party']", "6")
        self.slow_press(page, f"{fold} button:text-is('Close this shop')")
        self.came(lambda: (self.opened() or {}).get("standing"), 6)
        page.wait_for_timeout(400)
        page.click(f"{fold} button:text-is('Close it for good?')")
        self.came(self.opened, None)
        self.assertEqual(page.crashed, [])


class OneThingToOneHero(Screens):
    """One thing out of a hoard, to one hero (ITEM-06). The buttons are in app/modes/dm/panels.js."""

    def setUp(self):
        if "giveOne" not in (ROOT / "app/modes/dm/panels.js").read_text(encoding="utf-8"):
            self.skipTest("the Treasure screen has no give-one choice yet: app/modes/dm/panels.js does not use giveOne")
        super().setUp()
        self.keep("characters", {**hero("bo", "Bo Reed"), "currency": {"gp": 7}, "inventory": []})

    SASH = {"id": "moon-sash", "name": "Moon Sash", "kind": "Wondrous Item", "rarity": "Rare", "attunement": False,
            "text": "A sash of grey silk.", "effects": [{"type": "ac_bonus", "value": 1, "needsArmor": False}]}
    REWARD = "50 gp, a Bag of Holding, the Moon Sash and a Cloak of Protection"

    def rewarded(self, words=REWARD):
        """The Treasure screen, as a finished quest's "Give the reward" opens it."""
        page = self.open("dm-setup", role="dm")
        page.evaluate("""async (words) => (await import('./modes/dm/shared.js')).openInWorld('loot', { name: words, from: 'The bell' })""", words)
        self.shows(page, "The reward of", "main")
        return page

    def give(self, page, place, who):
        page.select_option(f"select[data-give='{place}']", label=who)
        page.click(f".loot-give:has(select[data-give='{place}']) button")

    def pack(self, hid):
        return [i["name"] for i in self.disk("characters", hid)["inventory"]]

    def lines(self, page):
        return page.locator("select[data-give]").count()

    def test_a_dms_own_item_keeps_its_rules_and_words_out_of_a_hoard(self):
        self.keep("custom-items", self.SASH)
        page = self.rewarded("the Moon Sash")
        self.press(page, "Give to Kim Ironhand")
        self.came(lambda: self.pack("kim")[-1], "Moon Sash")
        self.shows(page, "of loot to Kim Ironhand")
        self.give(page, "items:0", "Bo Reed")
        self.came(lambda: self.pack("bo"), ["Moon Sash"])
        for hid in ("kim", "bo"):
            sash = self.disk("characters", hid)["inventory"][-1]
            self.assertEqual((sash.get("text"), sash.get("effects")), (self.SASH["text"], self.SASH["effects"]), hid)
        # Rolled and not written: the same words, and a book's item carries none.
        rolled = page.evaluate("""async (sash) => { const l = await import('./modes/dm/loot.js');
          const tables = await (await fetch('./data/dm-tables.json')).json();
          const hoard = (m) => { for (let seed = 1; ; seed += 1) { const h = l.rollHoard({ tables, magicItems: [m], cr: 8, seed }); if (h.items.length) return h; } };
          const got = (m) => l.applyToCharacter({ inventory: [] }, hoard(m)).inventory[0];
          const own = got({ ...sash, custom: true }); const book = got({ ...sash });
          return [own.text, own.effects, 'text' in book, 'effects' in book, 'custom' in own]; }""", self.SASH)
        self.assertEqual(rolled, [self.SASH["text"], self.SASH["effects"], False, False, False])
        self.shows(page, "All of it has been handed out.", "main")
        self.assertNotIn("names no coins", page.inner_text("main"))
        self.assertEqual(page.crashed, [])

    def test_the_arrow_keys_choose_and_only_the_button_gives(self):
        page = self.rewarded()
        page.focus("select[data-give='items:0']")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("ArrowDown")
        page.wait_for_timeout(400)
        self.assertEqual((self.pack("bo"), len(self.pack("kim")), self.story("item_gained")), ([], 3, []))
        page.select_option("select[data-give='items:0']", "")
        page.click(".loot-give:has(select[data-give='items:0']) button")
        self.shows(page, "Choose a hero first")
        self.assertEqual(self.story("item_gained"), [])

    def test_two_quick_gives_and_a_second_tap_double_nothing(self):
        self.keep("custom-items", self.SASH)
        page = self.rewarded()
        was = self.lines(page)
        self.assertEqual(was, 3)
        page.evaluate("""() => { const at = (n) => document.querySelector(`select[data-give='items:${n}']`);
          const pick = (n, id) => { at(n).value = id; at(n).dispatchEvent(new Event('change')); };
          const first = at(0).nextElementSibling; const second = at(1)?.nextElementSibling;
          pick(0, 'bo'); pick(1, 'kim'); first?.click(); first?.click(); second?.click(); }""")
        # The line goes once the first gift is saved and in the Story, and then another may begin.
        self.until(page, "(n) => document.querySelectorAll('select[data-give]').length === n", was - 1)
        self.shows(page, "to Bo Reed")
        page.wait_for_timeout(400)
        self.assertEqual((len(self.pack("bo")), len(self.pack("kim"))), (1, 3))
        self.assertEqual((self.lines(page), len(self.story("item_gained"))), (was - 1, 1))
        # What was chosen for the other line is still chosen, and pressing again gives it.
        self.assertEqual(page.input_value("select[data-give='items:0']"), "kim")
        page.click(".loot-give:has(select[data-give='items:0']) button")
        self.came(lambda: len(self.pack("kim")), 4)
        self.until(page, "() => document.querySelectorAll('select[data-give]').length === 1")
        self.assertEqual(len(set(self.pack("bo") + self.pack("kim")[3:])), 2, "two things, each given once")
        self.assertEqual(page.crashed, [])

    def test_a_lost_story_line_does_not_offer_the_thing_again(self):
        page = self.rewarded("a Bag of Holding and 50 gp")
        lost = self.drop(page, r"/api/events", times=9, method="POST")
        self.give(page, "items:0", "Bo Reed")
        self.came(lambda: self.pack("bo"), ["Bag of Holding"])
        self.until(page, "() => !document.querySelector('select[data-give]')")
        self.assertTrue(lost, "the Story's line was lost")
        self.assertEqual(self.story("item_gained"), [])

    def test_a_give_that_was_not_saved_puts_the_thing_back(self):
        page = self.rewarded("a Bag of Holding and 50 gp")
        def refuse(r):
            r.fulfill(status=403, content_type="application/json", body='{"error": "No."}') if r.request.method == "PUT" else r.fallback()
        page.route("**/api/characters/bo*", refuse)
        self.give(page, "items:0", "Bo Reed")
        self.shows(page, "No.", "#toast")
        self.assertEqual((self.pack("bo"), self.lines(page), self.story("item_gained")), ([], 1, []))
        page.unroute("**/api/characters/bo*")
        page.click(".loot-give:has(select[data-give='items:0']) button")
        self.came(lambda: self.pack("bo"), ["Bag of Holding"])
        self.until(page, "() => !document.querySelector('select[data-give]')")

    def test_a_thing_is_given_by_its_name_with_no_hoard(self):
        self.keep("custom-items", {**self.SASH, "rarity": "Unknown"})       # no price: never for sale, and still a gift
        page = self.open("dm-world", role="dm")
        self.press(page, "Treasure")
        self.shows(page, "Nothing rolled yet.", "main")
        box, who, give = ".loot-gift input", ".loot-gift select", ".loot-gift button"
        self.until(page, "() => ['Rope', 'Moon Sash', 'Cloak of Protection'].every((n) => [...document.querySelectorAll('#gift-names option')].some((o) => o.value === n))")
        self.assertEqual(page.get_attribute(box, "list"), "gift-names")
        page.select_option(who, label="Bo Reed")
        page.click(give)
        self.shows(page, "Write the name of the thing first")
        page.fill(box, "a thing in no book")
        page.click(give)
        self.shows(page, "nothing was given")
        self.assertEqual(page.input_value(box), "a thing in no book")
        page.fill(box, " moon SASH ")
        page.evaluate("(s) => { const b = document.querySelector(s); b.click(); b.click(); }", give)
        self.came(lambda: self.pack("bo"), ["Moon Sash"])
        self.came(lambda: [(e["characterId"], e["payload"]) for e in self.story("item_gained")],
                  [("bo", {"items": ["Moon Sash"], "given": True, "day": 12})])
        self.until(page, "() => document.querySelector('.loot-gift input').value === ''")
        page.wait_for_timeout(300)
        self.assertEqual(self.pack("bo"), ["Moon Sash"], "pressed twice, given once")
        self.assertEqual(self.disk("characters", "bo")["inventory"][0]["effects"], self.SASH["effects"])
        self.assertEqual(page.crashed, [])

    def test_the_giving_is_made_for_a_thumb(self):
        page = self.rewarded()
        page.set_viewport_size({"width": 360, "height": 740})
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), 360)
        small = page.evaluate("""() => [...document.querySelectorAll('.loot-give select, .loot-give button, .loot-gift input')]
          .map((n) => [n.getAttribute('aria-label') || n.type, n.getBoundingClientRect()])
          .filter(([, r]) => r.height < 44 || r.width < 44 || r.left < 0 || r.right > 360).map(([l, r]) => [l, r.width, r.height, r.right])""")
        self.assertEqual(small, [])

    def test_the_storys_record_of_a_gift_is_one_function(self):
        page = self.open("dm-world", role="dm")
        self.assertEqual(page.evaluate("""async () => { const { itemGivenEvent } = await import('./modes/dm/loot.js');
          return [itemGivenEvent('bo', ['Rope'], { id: 'c', day: 9 }), itemGivenEvent('bo', ['Rope'])]; }"""),
                         [{"type": "item_gained", "characterId": "bo", "payload": {"items": ["Rope"], "given": True, "day": 9}},
                          {"type": "item_gained", "characterId": "bo", "payload": {"items": ["Rope"], "given": True}}])
        src = (ROOT / "app/modes/dm/panels.js").read_text(encoding="utf-8")
        self.assertNotIn("'item_gained'", src)

    def test_one_thing_goes_to_one_hero_and_the_rest_stays(self):
        page = self.open("dm-world", role="dm")
        self.press(page, "Treasure")
        page.fill("main input[type='number'] >> nth=0", "12")
        for seed in range(1, 40):
            page.fill("main input[type='number'] >> nth=1", str(seed))
            self.press(page, "Roll")
            if page.locator("select[data-give^='items:']").count() >= 2:
                break
        else:
            self.fail("no hoard with two magic items in forty seeds")
        lines = page.locator("select[data-give]").count()
        coins = page.evaluate("() => [...document.querySelectorAll('main p')].map((p) => p.innerText).find((t) => /\\d (PP|GP|SP|CP)/.test(t))")
        name = page.get_attribute("select[data-give='items:1']", "aria-label")[len("Give "):-len(" to one hero")]
        other = page.get_attribute("select[data-give='items:0']", "aria-label")[len("Give "):-len(" to one hero")]
        was = self.disk("characters", "kim")
        self.give(page, "items:1", "Bo Reed")
        self.came(lambda: [i["name"] for i in self.disk("characters", "bo")["inventory"]], [name])
        self.came(lambda: len(self.story("item_gained")), 1)
        said = self.story("item_gained")[0]
        self.assertEqual((said["characterId"], said["payload"]), ("bo", {"items": [name], "given": True, "day": 12}))
        got = self.disk("characters", "bo")
        self.assertEqual((got["inventory"][0]["qty"], got["currency"]), (1, {"gp": 7}), "one thing, and not a coin")
        self.assertEqual(self.disk("characters", "kim"), was, "nobody else got anything")
        self.assertEqual(self.story("gold_change"), [])

        # The line has gone; the rest of the hoard is still there to hand out.
        self.until(page, "(n) => document.querySelectorAll('select[data-give]').length === n", lines - 1)
        self.assertEqual(page.get_attribute("select[data-give='items:0']", "aria-label"), f"Give {other} to one hero")
        self.shows(page, coins, "main")
        self.assertEqual(page.locator("button:text-is('Give to Kim Ironhand')").count(), 1, "the whole hoard can still go to one hero")
        self.shows(page, f"{name} to Bo Reed")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
