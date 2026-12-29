"""The Pack and the Market on a player's phone: they fit, every door leads where it says, and every write still lands."""
from __future__ import annotations

import unittest

from tests import _phone_pack as pack
from tests.test_link import hero
from tests.test_market import CLOAK, PLATE, ROPE, SHOP
from tests.test_phone_play import LETTERS, SIZES
from tests.test_words import CAMPAIGN, Screens, setUpModule, tearDownModule  # noqa: F401

SMALL = {"width": 360, "height": 640}
LONG = "The Ever-Burning Lantern of the Third Watch at Saltmarsh Gate"
MANY = [{"key": f"m{i}", "name": n, "kind": "gear", "priceCp": 100 * (i + 1), "costCp": 100 * (i + 1), "qty": 4, "weight": "2 lb."}
        for i, n in enumerate(("Torch", "Bedroll", "Crowbar", "Tinderbox", "Backpack", LONG))]
POTION = {"key": "pot", "name": "Potion of Healing", "kind": "gear", "priceCp": 1000, "costCp": 1000, "qty": 30, "weight": "0.5 lb."}
GREEN = {**SHOP, "id": "s2", "name": "The Green Jar and Daughters of the Eastern Gate", "type": "alchemist", "stock": [POTION]}
THINGS = [
    {"id": "pot", "name": "Potion of Healing", "kind": "gear", "qty": 2, "costCp": 5000},
    {"id": "dag", "name": "Dagger", "kind": "weapon", "damage": "1d4 Piercing", "properties": "Finesse, Light, Thrown (Range 20/60)", "mastery": "Nick", "qty": 1, "costCp": 200},
    {"id": "plate", "name": "Plate Armor", "kind": "armor", "ac": "18", "category": "Heavy Armor (10 Minutes to Don and 5 Minutes to Doff)", "weight": "65 lb.", "qty": 1, "costCp": 150000},
    {"id": "cloak", "name": "Cloak of Protection", "kind": "magic", "rarity": "Uncommon", "attunement": True, "qty": 1, "equipped": True},
    {"id": "band", "name": "Scratched grey band", "kind": "gear", "qty": 1, "veil": "u-0123456789abcdef", "text": "A thin band.", "costCp": 0},
    {"id": "long", "name": LONG, "kind": "gear", "qty": 12, "costCp": 40},
    *({"id": f"r{i}", "name": f"Ration {i}", "kind": "gear", "qty": 1, "costCp": 50} for i in range(12))]


class Pack(Screens):
    def setUp(self):
        super().setUp()
        self.keep("shops", {**SHOP, "stock": [ROPE, PLATE, CLOAK, *MANY]})
        self.keep("shops", GREEN)
        self.kim(inventory=THINGS)

    def kim(self, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "campaignId": "c", "currency": {"gp": 50}, "hp": {"max": 28, "current": 10, "temp": 0}, **more})

    def now(self):
        return self.disk("characters", "kim")

    def carried(self, iid):
        return next((i for i in self.now()["inventory"] if i["id"] == iid), None)

    def coin(self):
        worth = {"pp": 1000, "gp": 100, "ep": 50, "sp": 10, "cp": 1}
        return sum(worth[c] * n for c, n in self.now()["currency"].items())

    def small(self, mode="pack", token=None):
        page = self.page(role="player", last="kim", token=token)
        page.set_viewport_size(SMALL)
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.goto(f"{self.base}/#{mode}")
        page.wait_for_selector(f"main [data-rendered='{mode}'] .frame")
        return page

    def fits(self, page, what):
        page.wait_for_timeout(150)
        got = page.evaluate(SIZES, "main .frame, .action-sheet")
        self.assertEqual((got["page"], got["low"]), ([360, 640], []), what)
        self.assertLessEqual(set(got["fonts"]), LETTERS, what)
        wide = page.evaluate("() => [...document.querySelectorAll('main .frame *, .action-sheet *')].filter((e) => e.checkVisibility() && e.getBoundingClientRect().right > innerWidth + 1).map((e) => e.className || e.tagName)")
        self.assertEqual(wide, [], what)
        # Whatever is typed in capitals was written so.
        odd = page.evaluate("() => [...document.querySelectorAll('main .frame *, .action-sheet .p-own *')].filter((e) => getComputedStyle(e).textTransform !== 'none').map((e) => e.className || e.tagName)")
        self.assertEqual(odd, [], what)

    def tall(self, page, selector, least):
        box = page.locator(selector).first.bounding_box()
        self.assertGreaterEqual(round(box["height"]), least, selector)

    def gone(self, page):
        page.wait_for_selector(".action-sheet", state="detached")

    def tearDown(self):
        for ctx in self.contexts:
            for page in ctx.pages:
                self.assertEqual(getattr(page, "crashed", []), [])
        super().tearDown()


class ThePack(Pack):
    def test_the_hub_fits_and_only_the_list_scrolls(self):
        page = self.small()
        self.fits(page, "the pack")
        self.assertTrue(page.evaluate("() => { const l = document.querySelector('.f-look'); return l.scrollHeight > l.clientHeight || [...l.querySelectorAll('*')].some((n) => n.scrollHeight > n.clientHeight + 40); }"))
        for what, least in ((".p-thing", 60), (".p-give", 48), (".p-purse", 44), (".f-foot .f-switch button", 48)):
            self.tall(page, what, least)
        for words in ("Carrying", "0 of 3", "18"):
            self.shows(page, words, ".p-numbers")
        self.shows(page, "Worn", "[data-thing='cloak'] .p-marks")
        self.shows(page, "Heals 2d4+2", "[data-thing='pot']")
        self.shows(page, "Nobody has said what this is", "[data-thing='band']")
        for shown, first, n in (("Worn", "Cloak of Protection", 1), ("To use", "Potion of Healing", 1), ("All", "Potion of Healing", 18)):
            page.click(f".f-foot button:text-is('{shown}')")
            self.shows(page, first, ".f-rows")
            self.assertEqual(page.locator(".p-thing").count(), n)
            self.fits(page, shown)
        for size in ({"width": 390, "height": 844}, {"width": 320, "height": 568}):
            page.set_viewport_size(size)
            page.wait_for_timeout(200)
            self.assertEqual(page.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]"), [size["width"], size["height"]])

    def test_every_sheet_fits_and_back_spends_nothing(self):
        page = self.small()
        was = self.now()
        for iid in ("pot", "dag", "plate", "cloak", "band", "long"):
            for back in (lambda: page.click(".sheet-x"), page.go_back, lambda: page.keyboard.press("Escape")):
                page.click(f"[data-thing='{iid}']")
                page.wait_for_selector(pack.OWN)
                self.assertEqual(page.locator(".action-sheet").count(), 1)
                self.tall(page, f"{pack.OWN} .f-main", 48)
                self.fits(page, iid)
                back()
                self.gone(page)
                self.assertIn("#pack", page.url)
        self.assertEqual((self.now(), self.story()), (was, []))

    def test_it_says_what_it_would_do_now(self):
        page = self.small()
        for name, big, says in (("Potion of Healing", "Drink one", "Heals 4 to 10"), ("Dagger", "Hold it", "to hit, 1d4"),
                                ("Plate Armor", "Put it on", "Armor Class 11 now, 18 with it"), ("Cloak of Protection", "Attune", "It wants attunement")):
            sheet = pack.thing(page, name)
            self.assertEqual(sheet.locator(".f-main").inner_text(), big)
            self.shows(page, says, pack.OWN)
        pack.thing(page, "Scratched grey band")
        self.assertNotIn("ttune", page.inner_text(pack.OWN), "nothing says that there is more to know")

    def test_each_press_lands(self):
        page = self.small()
        pack.thing(page, "Plate Armor", "Plate Armor equipped")
        self.came(lambda: self.carried("plate").get("equipped"), True)
        self.shows(page, "Worn", "[data-thing='plate'] .p-marks")
        self.assertEqual(pack.thing(page, "Plate Armor").locator(".f-main").inner_text(), "Take it off")
        page.click(f"{pack.OWN} .f-main")
        self.came(lambda: self.carried("plate").get("equipped"), False)
        pack.thing(page, "Cloak of Protection", "Attune")
        self.came(lambda: self.carried("cloak").get("attuned"), True)
        self.shows(page, "1 of 3", ".p-numbers")
        pack.thing(page, "Cloak of Protection", "End attunement")
        self.came(lambda: self.carried("cloak").get("attuned"), False)
        pack.thing(page, "Potion of Healing", "Drink Potion of Healing")
        self.came(lambda: self.carried("pot")["qty"], 1)
        self.assertGreaterEqual(self.now()["hp"]["current"], 14)
        self.gone(page)
        pack.thing(page, "Dagger", "Drop Dagger")
        self.came(lambda: self.carried("dag"), None)
        self.came(lambda: [e["payload"]["item"] for e in self.story("item_lost")], ["Dagger"])
        # The note, in the fold of what it is.
        sheet = pack.thing(page, "Ration 0")
        sheet.locator("summary").click()
        page.fill(f"{pack.OWN} textarea", "From the abbey")
        self.press(page, "Keep my note", pack.OWN)
        self.came(lambda: "From the abbey" in str(self.carried("r0")), True)

    def test_found_something_is_at_the_end_of_the_list(self):
        page = self.small()
        page.fill("[aria-label='Something you found']", "A silver key")
        page.locator(".found button").click()
        self.came(lambda: self.now()["inventory"][-1]["name"], "A silver key")

    def test_a_thing_that_went_while_its_sheet_was_open(self):
        page = self.small()
        pack.thing(page, "Dagger")
        # From the DM's desk, or another phone.
        page.evaluate("async () => { const { db } = await import('/core/db.js'); const c = await db.get('characters', 'kim'); const r = await fetch('/api/characters/kim', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...c, inventory: c.inventory.filter((i) => i.id !== 'dag') }) }); if (!r.ok) throw new Error(r.status); }")
        self.shows(page, "It is not in your pack any more", pack.OWN)
        self.assertEqual(page.locator(f"{pack.OWN} .f-main").count(), 0)

    def test_a_tablet_turned_in_a_shop_stays_in_it_and_the_next_shop_opens_at_its_top(self):
        page = self.small("shop")
        page.click(".p-shop[data-shop='s1']")
        page.wait_for_selector(".is-shop")
        page.evaluate("() => { document.querySelector('.f-look').scrollTop = 200; }")
        self.until(page, "() => document.querySelector('.f-look').scrollTop > 50")
        page.wait_for_timeout(100)
        page.click(".f-back")
        page.click(".p-shop[data-shop='s1']")
        page.wait_for_selector(".is-shop")
        page.wait_for_timeout(100)
        self.assertEqual(page.evaluate("() => document.querySelector('.f-look').scrollTop"), 0)
        page.set_viewport_size({"width": 1200, "height": 820})
        page.wait_for_selector("main .purse-bar")
        page.set_viewport_size(SMALL)
        page.wait_for_selector(".is-shop")
        self.shows(page, "Wick", ".is-shop")
        page.go_back()
        page.wait_for_selector(".is-market")
        # Another shop on the wide screen is the one it goes on in.
        page.click(".p-shop[data-shop='s1']")
        page.wait_for_selector(".is-shop")
        page.set_viewport_size({"width": 1200, "height": 820})
        page.click("main button:has-text('The Green Jar')")
        self.until(page, "() => document.querySelector('main [aria-pressed=true]')?.innerText.includes('Green Jar')")
        page.set_viewport_size(SMALL)
        self.shows(page, "The Green Jar", ".is-shop")
        self.assertEqual(page.crashed, [])

    def test_nothing_carried_yet(self):
        self.kim(inventory=[], currency={})
        page = self.small()
        self.shows(page, "Nothing carried. Visit the Market.", ".f-look")
        self.assertEqual(page.locator("[aria-label='Something you found']").count(), 1)
        self.fits(page, "an empty pack")
        page.click(".f-foot button:text-is('Worn')")
        self.shows(page, "Nothing worn, in hand or attuned", ".f-look")
        page.click(".f-top button:text-is('Market')")
        page.wait_for_selector(".is-market")
        page.click("[data-door='sell']")
        self.shows(page, "Your pack is empty", ".is-sell")
        self.fits(page, "nothing to sell")

    def test_give_or_trade_and_a_thing_given_from_its_sheet(self):
        self.keep("characters", {**hero("bob", "Bob Tarn"), "campaignId": "c"})
        page = self.small()
        for back in (page.go_back, lambda: page.click(".f-back")):
            page.click("[data-door='trades']")
            self.shows(page, "Trade or give", ".is-trades")
            self.fits(page, "give or trade")
            back()
            page.wait_for_selector(".p-numbers")
            self.assertIn("#pack", page.url)
        pack.thing(page, "Dagger", "Give Dagger")
        page.wait_for_selector(".trade-form")
        self.assertTrue(page.locator(".trade-thing", has_text="Dagger").locator("input[type=checkbox]").is_checked(), "it is the one that was asked for")
        self.fits(page, "the trade form")
        self.assertIsNotNone(self.carried("dag"))
        self.press(page, "Do it", ".action-sheet")
        self.came(lambda: [i["name"] for i in self.disk("characters", "bob").get("inventory", [])], ["Dagger"])
        self.assertIsNone(self.carried("dag"))
        pack.thing(page, LONG, f"{LONG} to the party chest")
        page.wait_for_selector(".trade-form")
        self.press(page, "Do it", ".action-sheet")
        # There is no chest on the disk until the first thing is in it.
        chest = self.sandbox.data / "chests" / "c.json"
        self.came(lambda: [i["name"] for i in self.disk("chests", "c")["inventory"]] if chest.exists() else [], [LONG])

    def test_an_offer_stands_over_the_list_and_is_answered(self):
        self.keep("characters", {**hero("bob", "Bob Tarn"), "campaignId": "c", "currency": {"gp": 5}})
        self.host()
        kim, bob = self.seat("Kim", "kim"), self.seat("Bob", "bob")
        self.assertEqual(self.request("POST", "/api/table/trading", {"how": "free"}, token=self.dm).status, 200)
        page = self.small(token=kim)
        self.assertEqual(self.request("POST", "/api/trade", {"act": "act-00000001", "do": "offer", "from": "bob", "to": "kim", "give": {"coins": {"gp": 1}}}, token=bob).status, 200)
        self.press(page, "Later")
        self.shows(page, "Bob Tarn", ".f-say")
        self.fits(page, "with an offer")
        self.tall(page, ".f-say button", 44)
        page.click(".f-say button")
        page.wait_for_selector(".trade-card, .trade-one")
        self.fits(page, "the offer")
        self.press(page, "Yes, trade")
        self.came(self.coin, 5100)

    def test_an_armed_advantage_is_seen_and_put_away(self):
        page = self.small()
        self.assertEqual(page.locator("#rollmode").count(), 0)
        page.evaluate("async () => (await import('/modes/sheet/rollmode.js')).arm('adv')")
        page.click(".f-foot button:text-is('Worn')")
        page.click(".f-foot button:text-is('All')")
        page.wait_for_selector("#rollmode [data-mode='adv'][aria-pressed='true']")
        self.fits(page, "an armed roll")
        page.click("#rollmode button:text-is('Normal')")
        page.click(".f-foot button:text-is('Worn')")
        page.wait_for_selector("#rollmode", state="detached")

    def test_somebody_elses_hero(self):
        self.host()
        page = self.small(token=self.seat("Zed"))
        self.shows(page, "No hero of yours is in hand", ".is-pack")
        self.assertEqual(page.locator(".p-thing").count(), 0)
        self.fits(page, "somebody else's hero")
        page.click(".f-top button:text-is('Market')")
        page.wait_for_selector(".is-market")
        page.click(".f-top button:text-is('Carried')")
        page.wait_for_selector(".is-pack")

    def test_no_hero_at_all(self):
        (self.sandbox.data / "characters" / "kim.json").unlink()
        page = self.page(role="player")
        page.set_viewport_size(SMALL)
        page.goto(f"{self.base}/#pack")
        self.shows(page, "No character selected", ".is-pack")
        self.fits(page, "no hero")
        # A wide window has the wide layout.
        page.set_viewport_size({"width": 1300, "height": 900})
        page.wait_for_selector("main .frame", state="detached")
        self.shows(page, "No character selected", "main")
        page.set_viewport_size(SMALL)
        page.click(".is-pack button:text-is('Go to Build')")
        self.until(page, "() => location.hash.startsWith('#build')")

    def test_wide_it_is_as_it_was(self):
        page = self.open("pack")
        page.wait_for_selector(".p-thing")
        page.set_viewport_size({"width": 1300, "height": 900})
        page.wait_for_selector(".item:has-text('Dagger') input[aria-label='Dagger equipped']")
        self.assertEqual(page.locator("main .frame").count(), 0)
        self.assertGreater(page.locator(".trades button:text-is('Trade or give'), .trades button:text-is('Party chest')").count(), 0)


class TheMarket(Pack):
    def test_every_page_fits_and_back_returns(self):
        page = self.small("shop")
        self.fits(page, "the shops")
        self.assertEqual(page.locator(".p-shop").count(), 2)
        self.tall(page, ".p-shop", 84)
        self.shows(page, "You can afford", "[data-shop='s1']")
        for into, leads, words in (("[data-shop='s1']", ".is-shop", "Rope"), ("[data-shop='s2']", ".is-shop", "Potion"), ("[data-door='sell']", ".is-sell", "Dagger")):
            for back in (page.go_back, lambda: page.click(".f-back")):
                page.click(into)
                self.shows(page, words, leads)
                self.fits(page, into)
                self.tall(page, ".p-ware", 60)
                # The way back keeps its size beside the longest name there is.
                self.assertGreaterEqual(page.locator(".f-back").bounding_box()["width"], 60)
                back()
                page.wait_for_selector(".p-shops")
                self.assertIn("#shop", page.url)
        page.click("[data-door='chest']")
        page.wait_for_selector(".trade-form")
        self.fits(page, "the chest")
        page.go_back()
        self.gone(page)
        pack.shop(page, "Wick's")
        for into in ("[data-ware='k1']", "[data-ware='k2']", "[data-ware='m5']", "[data-door='haggle']"):
            page.click(into)
            page.wait_for_selector(pack.OWN)
            self.fits(page, into)
            page.go_back()
            self.gone(page)
            self.assertEqual(page.locator(".is-shop").count(), 1, "a sheet goes, and the shop stays")
        page.click("[data-door='sell-here']")
        self.shows(page, "Sell at Wick's", ".is-sell")
        self.assertEqual((self.story(), self.coin()), ([], 5000), "looking costs nothing")

    def test_what_is_out_of_reach_is_there_and_says_so(self):
        page = self.small("shop")
        pack.shop(page, "Wick's")
        plate = page.locator("[data-ware='k2']")
        self.assertIn("1,450 GP short", plate.inner_text())
        self.assertEqual(plate.locator("s").inner_text(), "1,500 GP")
        plate.click()
        self.shows(page, "Out of reach", pack.OWN)
        self.assertTrue(page.is_disabled("[data-keep='buy']"))
        self.assertEqual(page.locator("[aria-label='One more']").count(), 0)
        pack.shut(page)
        page.click(".f-foot button:has-text('I can afford')")
        page.wait_for_selector("[data-ware='k2']", state="detached")
        self.assertEqual(page.locator("[data-ware='k1']").count(), 1)

    def test_as_many_as_the_shelf_holds(self):
        page = self.small("shop")
        pack.shop(page, "Wick's")
        page.click("[data-ware='k1']")
        more = page.locator("[aria-label='One more']")
        self.tall(page, "[aria-label='One more']", 48)
        self.assertTrue(page.is_disabled("[aria-label='One fewer']"))
        more.click()
        more.click()
        self.assertTrue(more.is_disabled())
        self.shows(page, "The shop has 3", f"{pack.OWN} .p-says")
        self.shows(page, "Carrying after", pack.OWN)
        self.fits(page, "three of them")
        self.assertEqual(self.story("purchase"), [], "a count spends nothing")
        go = page.locator("[data-keep='buy']")
        self.assertRegex(go.get_attribute("aria-label"), r"^Buy 3 × Rope for ")
        # Two presses are one.
        page.evaluate("() => { const b = document.querySelector('[data-keep=buy]'); b.click(); b.click(); }")
        self.gone(page)
        said = [e["payload"]["priceCp"] for e in self.story("purchase")]
        self.assertEqual(len(said), 3)
        self.assertEqual(5000 - self.coin(), sum(said), "what the purse lost is what the Story tells")
        self.assertEqual(sum(i.get("qty", 1) for i in self.now()["inventory"] if i["name"] == "Rope"), 3)
        self.shows(page, "Sold out", "[data-ware='k1']")

    def test_as_many_as_the_purse_pays(self):
        page = self.small("shop")
        pack.shop(page, "Green Jar")
        page.click("[data-ware='pot']")
        more = page.locator("[aria-label='One more']")
        for _ in range(30):
            if more.is_disabled():
                break
            more.click()
        self.assertTrue(more.is_disabled())
        self.shows(page, "You can afford", f"{pack.OWN} .p-says")
        n = int(page.inner_text(f"{pack.OWN} .p-count strong, {pack.OWN} .p-count output"))
        self.assertTrue(1 < n <= 5, n)
        page.click("[data-keep='buy']")
        self.gone(page)
        self.assertEqual(len(self.story("purchase")), n)
        self.assertGreaterEqual(self.coin(), 0)

    def test_a_purse_that_shrinks_under_the_open_sheet(self):
        page = self.small("shop")
        pack.shop(page, "Green Jar")
        page.click("[data-ware='pot']")
        page.click("[aria-label='One more']")
        page.click("[aria-label='One more']")
        self.shows(page, "Buy 3 for", pack.OWN)
        spent = """async (gp) => { const c = await (await fetch('/api/characters/kim')).json();
          const r = await fetch('/api/characters/kim', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...c, currency: { gp } }) }); if (!r.ok) throw new Error(r.status); }"""
        page.evaluate(spent, 12)
        self.shows(page, "Buy 1 for 10 GP", pack.OWN)
        self.assertTrue(page.is_disabled("[aria-label='One more']"))
        self.assertEqual(page.locator(".action-sheet").count(), 1)
        page.evaluate(spent, 3)
        self.shows(page, "Not enough coin", pack.OWN)
        self.assertTrue(page.is_disabled("[data-keep='buy']"))
        page.eval_on_selector("[data-keep='buy']", "(b) => { b.disabled = false; b.click(); }")
        page.wait_for_timeout(400)
        self.assertEqual((self.story("purchase"), self.coin(), len(self.now()["inventory"])), ([], 300, len(THINGS)))

    def test_a_purse_emptied_where_this_phone_did_not_hear_it(self):
        page = self.small("shop")
        pack.shop(page, "Green Jar")
        page.click("[data-ware='pot']")
        page.click("[aria-label='One more']")
        self.shows(page, "Buy 2 for", pack.OWN)
        # Straight to the disk: no word of it reaches the page, and the save finds it.
        self.keep("characters", {**self.now(), "currency": {"gp": 1}})
        page.click("[data-keep='buy']")
        page.wait_for_timeout(700)
        self.assertGreaterEqual(self.coin(), 0)
        got = sum(i.get("qty", 1) for i in self.now()["inventory"] if i["name"] == "Potion of Healing" and i["id"] != "pot")
        self.assertEqual((got, len(self.story("purchase"))), (0, 0))

    def test_nothing_answers_and_nothing_is_bought(self):
        page = self.small("shop")
        pack.shop(page, "Wick's")
        page.click("[data-ware='k1']")
        self.cut(page)
        page.click("[data-keep='buy']")
        self.until(page, "() => /not answering|Not saved|not saved/.test(document.querySelector('#toast')?.innerText || '')")
        self.assertEqual((page.locator("[data-keep='buy']").is_enabled(), self.coin(), self.story("purchase")), (True, 5000, []))
        page.unroute("**/api/**")
        page.click("[data-keep='buy']")
        self.came(lambda: len(self.story("purchase")), 1)

    def test_selling_some_of_a_stack_and_what_nobody_named(self):
        page = self.small("shop")
        page.click("[data-door='sell']")
        page.click("[data-sell='long']")
        self.shows(page, "You have 12", pack.OWN)
        page.click("[aria-label='One more']")
        self.shows(page, "Sell 2 for 4 SP", pack.OWN)
        self.fits(page, "selling")
        self.assertEqual(self.story("sale"), [])
        page.click("[data-keep='sell']")
        self.gone(page)
        self.came(lambda: self.carried("long")["qty"], 10)
        self.assertEqual(self.coin(), 5040)
        self.came(lambda: len(self.story("sale")) > 0, True)
        page.click("[data-sell='band']")
        self.shows(page, "It does not look worth anything to a shop", pack.OWN)
        self.assertEqual(page.locator("[data-keep='sell']").count(), 0)

    def test_the_shops_say_what_is_so_now(self):
        self.keep("shops", {**SHOP, "stock": [ROPE]})
        self.keep("characters", {**hero("bob", "Bob Tarn"), "campaignId": "c", "currency": {"gp": 50}})
        self.host()
        page = self.small("shop", token=self.seat("Kim", "kim"))
        self.shows(page, "You can afford 1 of 1", "[data-shop='s1']")
        # Somebody else has the last of it.
        bob = self.page(role="player", last="bob", token=self.seat("Bob", "bob"))
        bob.set_viewport_size(SMALL)
        bob.goto(f"{self.base}/#shop")
        pack.shop(bob, "Wick's")
        pack.ware(bob, "Rope")
        bob.click("[aria-label='One more']")
        bob.click("[aria-label='One more']")
        bob.click("[data-keep='buy']")
        self.gone(bob)
        self.shows(page, "Nothing left to buy", "[data-shop='s1']")
        # And the DM changes a shop.
        self.assertEqual(self.put("/api/shops/s1", {**self.disk("shops", "s1"), "standing": -9}, token=self.dm).status, 200)
        self.shows(page, "You are not served here", "[data-shop='s1']")
        self.assertEqual(self.put("/api/shops/s2", {**self.disk("shops", "s2"), "stock": []}, token=self.dm).status, 200)
        self.shows(page, "Nothing left to buy", "[data-shop='s2']")

    def test_which_weapon_is_asked_in_the_only_sheet(self):
        self.keep("shops", {**SHOP, "stock": [{"key": "wp", "name": "Weapon, +1", "kind": "magic", "rarity": "Uncommon", "priceCp": 1000, "costCp": 1000, "qty": 2}]})
        page = self.small("shop")
        pack.shop(page, "Wick's")
        ask = lambda: (pack.ware(page, "Weapon, +1"), page.click("[data-keep='buy']"), page.wait_for_selector(".action-sheet[aria-label$='which weapon?']"))
        ask()
        self.assertEqual(page.locator(".action-sheet").count(), 1)
        page.go_back()
        self.gone(page)
        self.assertEqual((page.locator(".is-shop").count(), self.coin(), self.story("purchase")), (1, 5000, []))
        ask()
        self.press(page, "Dagger", ".action-sheet")
        self.gone(page)
        self.came(lambda: len(self.story("purchase")), 1)
        self.assertEqual((self.coin(), self.now()["inventory"][-1]["name"]), (4000, "Dagger, +1"))

    def test_haggling_and_what_came_of_it(self):
        page = self.small("shop")
        pack.shop(page, "Wick's")
        pack.haggle(page)
        page.click("[data-way='persuasion']")
        self.came(lambda: len(self.story("haggle")), 1)
        self.gone(page)
        self.shows(page, "2 tries left today", "[data-door='haggle']")
        pack.haggle(page)
        self.shows(page, "You rolled", ".haggle")

    def test_the_purse_and_coin_that_went(self):
        page = self.small("shop")
        page.click(".p-purse")
        self.shows(page, "50 GP", ".purse-held")
        self.fits(page, "the purse")
        page.fill("[aria-label='How much coin']", "3")
        self.press(page, "Lose", ".action-sheet")
        self.came(self.coin, 4700)
        pack.shut(page)
        self.shows(page, "47 GP", ".p-purse")

    def test_a_hostile_keeper_sells_nothing(self):
        self.keep("shops", {**SHOP, "standing": -9})
        page = self.small("shop")
        self.shows(page, "You are not served here", "[data-shop='s1']")
        pack.shop(page, "Wick's")
        self.shows(page, "No offer is heard", "[data-door='haggle']")
        page.click("[data-ware='k1']")
        self.assertTrue(page.is_disabled("[data-keep='buy']"))
        self.assertIn("not served", page.inner_text(pack.OWN))

    def test_no_shop_at_a_table_and_alone(self):
        for r in ("s1", "s2"):
            (self.sandbox.data / "shops" / f"{r}.json").unlink()
        page = self.small("shop")
        self.shows(page, "Open a shop as the DM", ".is-market")
        self.fits(page, "no shop, alone")
        self.host()
        page = self.small("shop", token=self.seat("Kim", "kim"))
        self.shows(page, "The DM opens the shops", ".is-market")
        self.assertEqual(page.locator("button:text-is('Open a shop as the DM')").count(), 0)
        self.fits(page, "no shop, at a table")
        # The next one shows by itself, and a page of one that closes says so.
        self.assertEqual(self.put("/api/shops/s9", {**GREEN, "id": "s9"}, token=self.dm).status, 200)
        page.click("[data-shop='s9']")
        page.wait_for_selector("[data-ware='pot']")
        page.click("[data-ware='pot']")
        page.wait_for_selector("[data-keep='buy']")
        self.assertEqual(self.request("DELETE", "/api/shops/s9", token=self.dm).status, 200)
        self.shows(page, "This shop has closed. Nothing was bought", pack.OWN)
        pack.shut(page)
        self.shows(page, "This shop has closed", ".is-shop")
        page.click(".f-back")
        self.shows(page, "The DM opens the shops", ".is-market")


del Screens
if __name__ == "__main__":
    unittest.main()
