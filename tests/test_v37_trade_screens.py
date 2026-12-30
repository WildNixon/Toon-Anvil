"""Trades on the screens: two phones and the DM's computer at one server.

PICTURES=<folder> also leaves a picture of each step, at 390 and 1300 px.
"""
from __future__ import annotations

import os
import unittest
from pathlib import Path

import serve
import trading
from tests import _phone_pack as pack
from tests.test_link import hero
from tests.test_words import CAMPAIGN, Screens, setUpModule, tearDownModule   # noqa: F401  # they open and shut the browser

ANN = {**hero("ann", "Ann Vell"), "campaignId": "c", "currency": {"gp": 12, "sp": 4}, "inventory": [
    {"id": "sw", "name": "Moonblade", "kind": "weapon", "qty": 1, "equipped": True, "attuned": True, "attunement": True, "costCp": 500000, "weight": "3 lb."},
    {"id": "arr", "name": "Arrow", "kind": "gear", "qty": 20, "costCp": 5, "weight": "1/20 lb."},
    {"id": "anvil", "name": "Travelling anvil", "kind": "gear", "qty": 1, "costCp": 900, "weight": "150 lb."}]}
BOB = {**hero("bob", "Bob Tarn"), "campaignId": "c", "currency": {"gp": 5}, "inventory": [
    {"id": "lamp", "name": "Hooded <b>lamp</b>", "kind": "gear", "qty": 1, "costCp": 50, "weight": "2 lb."}]}
CHEST = ":chest"
WIDE = {"width": 1300, "height": 900}


class Trading(Screens):
    def setUp(self):
        super().setUp()
        self.keep("characters", ANN)
        self.keep("characters", BOB)
        code = self.request("POST", "/api/table/open", {"name": "Dee", "campaignId": "c"}).body
        self.dm = code["token"]
        self.seats = {}
        for hid in ("ann", "bob"):
            token = self.request("POST", "/api/table/join", {"code": code["code"], "name": f"P{hid}"}).body["token"]
            self.request("POST", "/api/table/claim", {"characterId": hid}, token=token)
            self.seats[hid] = token
        self.request("POST", "/api/table/started", {"started": True}, token=self.dm)
        serve._gave.clear()

    def phone(self, hid, mode="sheet"):
        page = self.page(role="player", last=hid, token=self.seats[hid])
        return self.go(page, mode)

    def desk(self, mode="dm-story"):
        page = self.page(role="dm", token=self.dm)
        page.set_viewport_size(WIDE)
        return self.go(page, mode)

    def go(self, page, mode):
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.goto(f"{self.base}/#{mode}")
        page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
        if mode == "sheet":
            page.click("#modes [data-place='pack']")
            page.wait_for_selector(".p-thing, .p-none")
        return page

    def tearDown(self):
        for ctx in self.contexts:
            for page in ctx.pages:
                self.assertEqual(getattr(page, "crashed", []), [])
        super().tearDown()

    def picture(self, page, name):
        folder = os.environ.get("PICTURES")
        if folder:
            Path(folder).mkdir(parents=True, exist_ok=True)
            page.wait_for_timeout(300)
            page.screenshot(path=f"{folder}/{name}-{page.viewport_size['width']}.png")

    def fits(self, page):
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        small = page.evaluate("""() => innerWidth > 600 ? [] : [...document.querySelectorAll('.trade-form button, .trade-form input:not([type=checkbox]), .trade-form select, .trade-card button, .trade-word button, .trade-form label')]
          .filter((n) => n.offsetParent && n.getBoundingClientRect().height < 43.5).map((n) => `${n.tagName} ${n.innerText || n.ariaLabel} ${n.getBoundingClientRect().height}`)""")
        self.assertEqual(small, [])

    def bag(self, hid):
        rec = self.disk("characters", hid)
        return {i["name"]: i.get("qty", 1) for i in rec["inventory"]}, trading.copper(rec["currency"])


class AtTheTable(Trading):
    def test_a_trade_with_the_dms_yes(self):
        ann, bob, dm = self.phone("ann"), self.phone("bob", "rp"), self.desk("dm-stage")
        pack.trades(ann)
        self.press(ann, "Trade or give")
        ann.select_option(".trade-whos select", "bob")
        ann.wait_for_selector(".trade-cols section:nth-of-type(2)")
        self.shows(ann, "In use and attuned. It arrives neither in use nor attuned.", ".trade-cols")
        ann.click(".trade-thing label:has-text('Moonblade')")
        ann.click(".trade-thing label:has-text('Arrow')")
        ann.fill("[aria-label='How many Arrow']", "5")
        ann.click(".trade-thing label:has-text('Hooded')")
        ann.fill("[aria-label='GP from Bob Tarn']", "9")
        self.shows(ann, "Bob Tarn does not have that much coin.", ".trade-sum")
        self.assertTrue(ann.is_disabled("button:text-is('Offer this trade')"))
        ann.fill("[aria-label='GP from Bob Tarn']", "3")
        self.shows(ann, "Ann Vell gives: Moonblade and 5 x Arrow", ".trade-sum")
        self.fits(ann)
        self.picture(ann, "1-offer")
        ann.dblclick("button:text-is('Offer this trade')")
        self.shows(ann, "Waiting for Bob Tarn.", ".trades")
        self.assertEqual(len(list((self.sandbox.data / "trades").glob("*.json"))), 1)

        # On whatever screen he is.
        self.shows(bob, "Ann Vell offers you a trade.", ".trade-word")
        self.picture(bob, "2-word")
        self.fits(bob)
        self.press(bob, "Look")
        self.shows(bob, "You get: Moonblade and 5 x Arrow", ".trade-one")
        self.assertIn("Hooded <b>lamp</b>", bob.inner_text(".trade-one"), "names are words")
        self.assertNotIn("worth", bob.inner_text(".trade-one"))
        self.fits(bob)
        self.picture(bob, "3-asked")
        self.press(bob, "Yes, trade")
        self.assertEqual(self.bag("bob")[1], 500)

        self.shows(dm, "Ann Vell and Bob Tarn want to trade.", ".trade-word")
        self.press(dm, "Look")
        self.shows(dm, "(worth ", ".trade-one")
        self.picture(dm, "4-dm")
        self.press(dm, "Approve")
        pack.back(ann)
        self.until(ann, "() => [...document.querySelectorAll('.p-thing')].some((n) => n.innerText.includes('Hooded'))")
        self.assertEqual(self.bag("ann"), ({"Arrow": 15, "Travelling anvil": 1, "Hooded <b>lamp</b>": 1}, 1540))
        self.assertEqual(self.bag("bob"), ({"Moonblade": 1, "Arrow": 5}, 200))

    def test_a_thing_nobody_has_named_yet(self):
        """On every screen it passes: its holder's sheet, the trade as it is made and as it is asked, and the DM's desk."""
        look = {"id": "look", "name": "A grey ring", "kind": "gear", "qty": 1, "equipped": False, "costCp": 0, "text": "Cold to the touch.", "veil": "u-0123456789abcdef"}
        self.keep("characters", {**ANN, "inventory": [*ANN["inventory"], look]})
        ann, bob = self.phone("ann"), self.phone("bob", "rp")
        said = "Nobody has said what this is"
        for wide in (360, 390):
            ann.set_viewport_size({"width": wide, "height": 800})
            pack.shut(ann)
            self.assertEqual(ann.locator(".p-thing").filter(has_text=said).count(), 1, "under that one thing and no other")
            self.assertIn("A grey ring", ann.locator(".p-thing").filter(has_text=said).inner_text())
            row = pack.thing(ann, "A grey ring")
            row.locator("summary").first.evaluate("(n) => { n.parentElement.open = true; }")
            self.assertIn(said, row.inner_text())
            self.assertEqual(row.locator("button:has-text('Attun')").count(), 0, "nothing on it says that there is more to know")
            self.fits(ann)
            self.picture(ann, "v1-sheet")
        pack.trades(ann)
        self.press(ann, "Trade or give")
        ann.select_option(".trade-whos select", "bob")
        ann.wait_for_selector(".trade-cols section:nth-of-type(2)")
        self.assertEqual(ann.locator(".trade-thing:has-text('A grey ring')").filter(has_text=said).count(), 1)
        self.assertEqual(ann.locator(".trade-thing").filter(has_text=said).count(), 1, "and on no other")
        ann.click(".trade-thing label:has-text('A grey ring')")
        for wide in (360, 390):
            ann.set_viewport_size({"width": wide, "height": 800})
            self.fits(ann)
            self.picture(ann, "v2-offer")
        ann.click("button:text-is('Offer this gift')")
        self.shows(bob, "Ann Vell offers you a trade.", ".trade-word")
        self.press(bob, "Look")
        self.shows(bob, "You get: A grey ring", ".trade-one")
        self.shows(bob, said, ".trade-one")
        for wide in (360, 390):
            bob.set_viewport_size({"width": wide, "height": 800})
            self.fits(bob)
            self.picture(bob, "v3-asked")
        self.press(bob, "Yes, trade")
        dm = self.desk("dm-stage")
        self.shows(dm, "want to trade", ".trade-word")
        self.press(dm, "Look")
        self.shows(dm, said, ".trade-one")
        self.press(dm, "Approve")
        pack.back(ann)
        ann.wait_for_selector(".p-thing")
        self.until(ann, "() => ![...document.querySelectorAll('.p-thing')].some((n) => n.innerText.includes('grey ring'))")
        self.assertEqual([i.get("veil") for i in self.disk("characters", "bob")["inventory"]], [None, look["veil"]])
        bob = self.phone("bob")
        self.shows(bob, said, "main")
        # The DM sees at a glance which of the things in the packs waits for their word.
        dm.reload()
        dm.click("summary:text-is('What they carry')")
        self.shows(dm, "A grey ring veiled", ".party-packs")
        self.assertEqual(dm.locator(".party-pack li").filter(has_text="veiled").count(), 1)
        for wide in (360, 390):
            dm.set_viewport_size({"width": wide, "height": 800})
            dm.locator(".party-pack li").filter(has_text="veiled").scroll_into_view_if_needed()
            self.fits(dm)
            self.picture(dm, "v4-packs")
        for page in (ann, bob, dm):
            self.assertNotIn("u-0123", page.inner_text("body"))

    def test_the_dm_refuses_with_words_and_changes_one(self):
        ann, dm = self.phone("ann"), self.desk()
        make = {"do": "offer", "from": "bob", "to": "ann", "give": {"coins": {"gp": 1}}, "want": {"items": [{"id": "anvil", "qty": 1}]}}
        first = self.request("POST", "/api/trade", {**make, "act": "act-00000001"}, token=self.seats["bob"]).body
        self.shows(ann, "Bob Tarn offers you a trade.", ".trade-word")
        self.press(ann, "Later")
        self.assertEqual(ann.locator(".trade-word").count(), 0)
        self.shows(ann, "Bob Tarn", ".f-say")
        pack.trades(ann)
        self.shows(ann, "Bob Tarn would be encumbered.", ".trades .trade-card")
        self.press(ann, "Yes, trade", ".trades")
        self.shows(dm, "want to trade", ".trade-word")
        self.press(dm, "Later")
        self.press(dm, "Refuse", ".dm-trades")
        dm.fill(".trade-why input", "Not while you are in the river")
        dm.click(".action-sheet button:text-is('Refuse')")
        ann.click(".trade-over summary")
        self.shows(ann, "The DM says: Not while you are in the river", ".trades")
        self.assertEqual(self.disk("trades", first["id"])["state"], "refused")

        self.request("POST", "/api/trade", {**make, "act": "act-00000002"}, token=self.seats["bob"])
        self.shows(dm, "Waiting for Ann Vell.", ".dm-trades")
        self.press(dm, "Change it", ".dm-trades")
        dm.wait_for_selector("[aria-label='GP from Bob Tarn']")
        dm.fill("[aria-label='GP from Bob Tarn']", "4")
        dm.click(".action-sheet button:text-is('Change it')")
        self.shows(ann, "Your trade with Bob Tarn was changed.", ".trade-word")
        self.shows(ann, "You get: 4 GP", ".trades")
        self.assertEqual(self.bag("bob")[1], 500)

    def test_change_my_side_keeps_what_was_typed_when_nothing_answers(self):
        self.request("POST", "/api/table/trading", {"how": "free"}, token=self.dm)
        self.request("POST", "/api/trade", {"act": "act-00000001", "do": "offer", "from": "bob", "to": "ann", "give": {"coins": {"gp": 1}},
                                            "want": {"items": [{"id": "sw", "qty": 1}]}}, token=self.seats["bob"])
        ann, dm = self.phone("ann"), self.desk()
        # It was offered while her phone was in her pocket.
        self.shows(ann, "Bob Tarn offers you a trade.", ".trade-word")
        self.press(ann, "Later")
        pack.trades(ann)
        self.press(ann, "Change my side")
        ann.wait_for_selector(".trade-thing")
        self.assertEqual(ann.locator("[aria-label='GP from Bob Tarn']").count(), 0, "his side is his")
        ann.click(".trade-thing label:has-text('Moonblade')")
        ann.click(".trade-thing label:has-text('Arrow')")
        ann.fill("[aria-label='How many Arrow']", "7")
        self.cut(ann)
        ann.click(".action-sheet button:text-is('Change it')")
        self.until(ann, "() => /Press again/.test(document.querySelector('#toast')?.innerText || '')")
        self.assertEqual(ann.input_value("[aria-label='How many Arrow']"), "7")
        ann.unroute("**/api/**")
        ann.click(".action-sheet button:text-is('Change it')")
        self.shows(ann, "Waiting for Bob Tarn.", ".trades")
        bob = self.phone("bob")
        if bob.locator(".trade-word").count():
            self.press(bob, "Later")
        pack.trades(bob)
        self.press(bob, "Yes, trade", ".trades")
        self.shows(dm, "Bob Tarn and Ann Vell have traded.", ".trade-word")
        self.assertEqual(self.bag("bob"), ({"Hooded <b>lamp</b>": 1, "Arrow": 7}, 400))
        # And from the log it goes back.
        dm.click(".trade-log summary")
        self.shows(dm, "Bob Tarn to Ann Vell: 1 GP, for 7 x Arrow (worth 3 SP, 5 CP)", ".trade-log")
        self.press(dm, "Take it back", ".trade-log")
        self.shows(dm, "Taken back.", ".trade-log")
        self.assertEqual(self.bag("ann")[0]["Arrow"], 20)
        self.picture(dm, "5-log")

    def test_the_setting_the_chest_and_the_dms_own_hand(self):
        ann, dm = self.phone("ann"), self.desk()
        pack.trades(ann)
        self.press(ann, "Party chest")
        self.shows(ann, "No things here.", ".trade-cols section:nth-of-type(2)")
        ann.click(".trade-thing label:has-text('Travelling anvil')")
        self.press(ann, "Ask the DM")
        self.shows(ann, "Waiting for the DM.", ".trades")
        self.press(dm, "Approve", ".dm-trades")
        self.shows(dm, "Party chest: Travelling anvil", ".dm-trades")
        self.press(dm, "Take from the chest")
        dm.select_option(".trade-whos select[aria-label='To']", "bob")
        dm.click(".trade-thing label:has-text('Travelling anvil')")
        self.shows(dm, "Bob Tarn would be encumbered.", ".trade-sum")
        self.fits(dm)
        self.picture(dm, "6-move")
        self.press(dm, "Do it")
        self.shows(dm, "Party chest: empty", ".dm-trades")
        self.assertIn("Travelling anvil", self.bag("bob")[0])
        dm.select_option("[aria-label='Trading between heroes']", "off")
        self.shows(ann, "The DM has trading switched off.", ".trades")
        dm.click(".trade-log summary")
        dm.select_option("[aria-label='Whose trades']", "ann")
        self.assertEqual(dm.locator(".trade-log > ul > li").count(), 1)

    def test_the_chest_has_a_limit_when_the_table_says_so(self):
        # Ann has Strength 16 and carries 154 of 240 pounds, Bob 2 of 240. The chest holds 300.
        self.keep("chests", {"id": "c", "campaignId": "c", "inventory": [{"id": "st", "name": "Statue", "qty": 2, "weight": "150 lb."}], "currency": {}})
        big = {"id": "b", "name": "Bronze door", "kind": "gear", "qty": 1, "weight": "80 lb."}
        self.keep("characters", {**BOB, "inventory": [*BOB["inventory"], big]})
        bob, dm = self.phone("bob"), self.desk()
        pack.trades(bob)
        self.press(bob, "Party chest")
        bob.wait_for_selector(".trade-thing")
        self.assertNotIn("Holds", bob.inner_text(".trade-cols"))
        bob.click(".action-sheet button:text-is('Close')")
        camp = self.disk("campaigns", "c")
        out = self.request("PUT", "/api/campaigns/c", {**camp, "tableRules": {"v": 1, "seen": 3, "set": {"chest-limit": {"on": True}}, "own": []}}, token=self.dm)
        self.assertEqual(out.status, 200)
        self.until(bob, "async () => (await import('/core/store.js')).sources().tableRules?.get('chest-limit')?.state.on")
        pack.trades(bob)
        self.press(bob, "Party chest")
        self.shows(bob, "Holds 300 of 244 lb. That is what all heroes together can still carry.", ".trade-cols")
        bob.click(".trade-thing label:has-text('Bronze door')")
        self.shows(bob, "The party chest would hold 380 lb, and all heroes together can still carry 324 lb. The DM can still put it in.", ".trade-sum")
        self.assertTrue(bob.is_disabled("button:text-is('Ask the DM')"))
        self.fits(bob)
        bob.click(".trade-thing label:has-text('Bronze door')")
        bob.click(".trade-cols section:nth-of-type(2) .trade-thing label:has-text('Statue')")
        self.until(bob, "() => ![...document.querySelectorAll('.action-sheet button')].find((b) => b.innerText === 'Ask the DM').disabled")
        self.assertNotIn("would hold", bob.inner_text(".trade-sum"))
        self.press(dm, "Move things")
        dm.select_option(".trade-whos select[aria-label='From']", "bob")
        dm.select_option(".trade-whos select[aria-label='To']", CHEST)
        dm.click(".trade-thing label:has-text('Bronze door')")
        self.shows(dm, "The party chest would hold 380 lb, and all heroes together can still carry 324 lb.", ".trade-sum")
        self.assertNotIn("The DM can", dm.inner_text(".trade-sum"))
        self.press(dm, "Do it")
        self.shows(dm, "Bronze door", ".dm-trades")

    def test_with_the_keyboard(self):
        ann = self.phone("ann")
        pack.trades(ann)
        ann.focus(".trades button:text-is('Party chest')")
        ann.keyboard.press("Enter")
        ann.wait_for_selector(".trade-thing")
        for _ in range(12):
            ann.keyboard.press("Tab")
            self.assertTrue(ann.evaluate("() => Boolean(document.activeElement.closest('.action-sheet'))"))
        ann.keyboard.press("Escape")
        self.assertEqual(ann.locator(".action-sheet").count(), 0)
        self.assertEqual(ann.evaluate("() => document.activeElement.innerText"), "Party chest")


    def test_a_worn_thing_in_the_chest_says_so(self):
        worn = {"id": "ax", "name": "Notched axe", "kind": "weapon", "qty": 1, "weight": "4 lb.", "marks": {"wear": 2}}
        self.keep("chests", {"id": "c", "campaignId": "c", "inventory": [worn], "currency": {}})
        self.request("PUT", "/api/campaigns/c", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 4, "set": {"wear": {"on": True}}, "own": []}}, token=self.dm)
        bob = self.phone("bob")
        self.until(bob, "async () => (await import('/core/store.js')).sources().tableRules?.get('wear')?.state.on")
        pack.trades(bob)
        self.press(bob, "Party chest")
        self.shows(bob, "2 of 3 marks, \u22122 to attack rolls.", ".trade-thing .item-worn")
        self.fits(bob)

    def test_who_is_offered_a_worn_thing_reads_that_it_is(self):
        axe = {"id": "ax", "name": "Notched axe", "kind": "weapon", "qty": 1, "weight": "4 lb.", "marks": {"wear": 2}, "equipped": True}
        self.keep("characters", {**ANN, "inventory": [*ANN["inventory"], axe, {**axe, "id": "ay", "marks": {}, "equipped": False}]})
        self.request("PUT", "/api/campaigns/c", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 4, "set": {"wear": {"on": True}}, "own": []}}, token=self.dm)
        ann, bob, dm = self.phone("ann"), self.phone("bob", "rp"), self.desk("dm-stage")
        pack.trades(ann)
        self.press(ann, "Trade or give")
        ann.select_option(".trade-whos select", "bob")
        ann.wait_for_selector(".trade-cols section:nth-of-type(2)")
        self.shows(ann, "In use. It arrives neither in use nor attuned.", ".trade-cols")
        ann.click(".trade-thing:has(.item-worn) label")
        says = "Notched axe (2 of 3 marks, \u22122 to attack rolls)"
        self.shows(ann, f"Ann Vell gives: {says}", ".trade-sum")
        self.press(ann, "Offer this gift")
        self.shows(ann, says, ".trades")
        self.press(bob, "Look")
        self.shows(bob, f"You get: {says}", ".trade-one")
        self.fits(bob)
        self.press(bob, "Yes, trade")
        self.press(dm, "Look")
        self.shows(dm, f"Ann Vell gives: {says}", ".trade-one")

    def test_loot_into_the_chest_and_the_players_story(self):
        dm = self.desk("dm-world")
        dm.get_by_role("tab", name="Treasure").click()
        dm.click("main button:text-is('Roll')")
        dm.dblclick("main button:text-is('Put in the party chest')")
        self.until(dm, "() => /into the party chest/.test(document.querySelector('#toast')?.innerText || '')")
        chest = self.disk("chests", "c")
        self.assertTrue(chest["inventory"] or trading.copper(chest["currency"]))
        self.assertEqual(len(list((self.sandbox.data / "trades").glob("*.json"))), 1)
        self.request("POST", "/api/trade", {"act": "act-00000001", "do": "offer", "from": "bob", "to": "ann", "give": {"coins": {"gp": 1}}}, token=self.dm)
        self.shows(self.phone("ann", "chronicle"), "Got 1 GP from Bob Tarn", "main")

    def test_the_tables_own_chest_and_whose_step_it_was(self):
        """A hero that still names another campaign is shown this table's chest, not that one's."""
        self.keep("campaigns", {"id": "other", "name": "Other"})
        self.keep("chests", {"id": "other", "campaignId": "other", "inventory": [{"id": "orb", "name": "Orb", "qty": 1}], "currency": {}})
        self.keep("chests", {"id": "c", "campaignId": "c", "inventory": [{"id": "rope", "name": "Rope", "qty": 1}], "currency": {}})
        self.keep("characters", {**BOB, "campaignId": "other"})
        dm = self.desk()
        self.press(dm, "Take from the chest")
        dm.select_option(".trade-whos select[aria-label='To']", "bob")
        self.shows(dm, "Rope", ".trade-cols")
        self.assertNotIn("Orb", dm.inner_text(".trade-cols"))
        dm.keyboard.press("Escape")
        self.keep("characters", BOB)
        self.ask("offer", "ann", **{"from": "ann", "to": "bob", "give": {"coins": {"gp": 1}}})
        self.ask("no", "bob", trade="tr-act-chest-1")
        dm = self.desk()
        dm.click(".trade-log summary")
        self.shows(dm, "Turned down by Pbob (Bob Tarn)", ".trade-log")
        dm.click(".trade-log summary:text-is('Step by step')")
        self.shows(dm, "Pann (Ann Vell) offered", ".trade-log")

    def ask(self, do, who, **body):
        self.asked = getattr(self, "asked", 0) + 1
        out = self.request("POST", "/api/trade", {"act": f"act-chest-{self.asked}", "do": do, **body}, token=self.seats[who])
        self.assertEqual(out.status, 200, out.raw)


class Alone(Screens):
    def test_a_backup_puts_back_what_lay_on_a_fight(self):
        lain = {"c1": [{"id": "x1", "key": "own:bless", "name": "Bless", "says": "", "from": {"name": "the DM", "dm": True}, "time": {}, "rules": []}]}
        fight = {"id": "current", "started": True, "fightId": "f1", "round": 2, "turn": 0, "effects": lain,
                 "combatants": [{"id": "c1", "kind": "monster", "name": "Goblin", "hp": 7, "hpMax": 7}]}
        page = self.page()
        page.goto(f"{self.base}/#home")
        page.wait_for_selector("main [data-rendered] button:visible")      # drawn, so its store is open
        page.evaluate("""async (fight) => { const { db } = await import('/core/db.js'); const t = await import('/core/transfer.js');
          await t.restore(db, await t.planRestore(db, { events: [], records: { encounters: [fight] } })); }""", fight)
        self.assertEqual(self.disk("encounters", "current")["effects"], lain)

    def test_the_first_things_in_a_chest_on_this_device(self):
        page = self.page(role="player", last="ann")
        page.add_init_script("localStorage.setItem('toonanvil.dataSource', 'local')")
        page.goto(f"{self.base}/#sheet")
        page.wait_for_selector("main button:visible")
        got = page.evaluate("""async ([c, ann]) => { const { db } = await import('/core/db.js'); const { trade, CHEST } = await import('/core/trade.js');
          const { clashFor } = await import('/core/transfer.js');
          await db.put('campaigns', c); await db.put('characters', ann);
          const none = [await db.get('chests', 'nobody') === undefined, await clashFor(db, { id: 'nobody' })];
          const said = [];
          for (const [what, body] of [['offer', { from: 'ann', to: CHEST, give: { items: [{ id: ann.inventory[0].id, qty: 1 }], coins: {} }, want: {} }],
            ['loot', { items: [{ name: 'Garnet', qty: 1 }], coins: { gp: 2 }, campaign: c.id }]]) {
            said.push(await trade(what, body).then((t) => t.state, (err) => err.message));
          }
          const [chest] = await db.list('chests');
          return [db.mode, none, said, chest?.inventory.map((i) => i.name), chest?.currency.gp]; }""", [CAMPAIGN, ANN])
        self.assertEqual(got, ["local", [True, None], ["done", "done"], [ANN["inventory"][0]["name"], "Garnet"], 2])

    def test_two_heroes_of_one_person(self):
        """On the server's computer with no table, and in the browser's own storage."""
        for local in (False, True):
            with self.subTest(local=local):
                self.keep("characters", ANN)
                self.keep("characters", BOB)
                page = self.page(role="player", last="ann")
                if local:
                    page.add_init_script("localStorage.setItem('toonanvil.dataSource', 'local')")
                page.goto(f"{self.base}/#sheet")
                if local:
                    page.wait_for_selector("main button:visible")
                    page.evaluate("""async (rows) => { const { db } = await import('/core/db.js');
                      for (const [k, r] of rows) await db.put(k, r); }""", [["campaigns", CAMPAIGN], ["characters", ANN], ["characters", BOB]])
                    page.reload()
                page.click("#modes [data-place='pack']")
                pack.trades(page)
                self.press(page, "Trade or give")
                page.select_option(".trade-whos select", "bob")
                page.click(".trade-thing label:has-text('Moonblade')")
                self.press(page, "Do it")
                pack.back(page)
                page.wait_for_selector(".p-thing")
                self.until(page, "() => ![...document.querySelectorAll('.p-thing')].some((n) => n.innerText.includes('Moonblade'))")
                got = page.evaluate("""async () => { const { db } = await import('/core/db.js');
                  const line = (await db.queryEvents({ type: 'traded' }))[0];
                  return [(await db.get('characters', 'bob')).inventory.map((i) => [i.name, Boolean(i.equipped), Boolean(i.attuned)]), line.summary]; }""")
                self.assertEqual(got, [[["Hooded <b>lamp</b>", False, False], ["Moonblade", False, False]], "Gave Moonblade to Bob Tarn"])
                page.close()


if __name__ == "__main__":
    unittest.main()
