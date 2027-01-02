"""Saves that fail, two DM screens, and a long campaign's log, in a browser.

What a person reads when their work was not kept, that what they typed is
still there, and that pressing again saves it once. Then the other ways work
got lost: meeting somebody twice, selling a stack for the price of one, two
screens of one DM. And how much of the log each screen asks for.
"""
from __future__ import annotations

import datetime
import json
import time
import unittest

import tests.test_link as link
from tests._harness import hp_box, hurt
from tests import _phone_pack as pack
from tests.doors import cast, hero_page, spell_card
from tests.test_link import Browser, hero

SILENT = "Not saved: the server is not answering. Try again."
REFUSED = "the disk is full"
CAMPAIGN = {"id": "c", "name": "The Drowned Bell", "active": True, "day": 12, "seed": 7,
            "currentRegionId": "r1", "factions": [], "lore": [], "clocks": [],
            "regions": [{"id": "r1", "name": "Salt March", "terrain": "swamp", "priceMod": 1}]}
SHOP = {"id": "s1", "name": "Wick's", "type": "general", "size": "town", "campaignId": "c",
        "vendor": "Tobias", "stock": [{"key": "k1", "name": "Rope", "kind": "gear",
                                       "priceCp": 100, "qty": 3}]}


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
            {"id": "jav", "name": "Javelin", "kind": "weapon", "qty": 8, "costCp": 50}]})

    def keep(self, kind, record):
        self.sandbox.write_record(kind, record["id"], record)

    def disk(self, kind, rid):
        return json.loads((self.sandbox.data / kind / f"{rid}.json").read_text(encoding="utf-8"))

    def story(self, kind=None):
        path = self.sandbox.data / "events.jsonl"
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        lines = text[:text.rfind("\n") + 1].splitlines()          # the last one may be half written: the server is at it
        return [e for e in map(json.loads, lines) if kind in (None, e["type"])]

    def open(self, mode, role="player", token=None):
        page = self.page(role=role, last="kim", token=token)
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.asked_for_a_fight = []
        page.on("requestfinished", lambda r: page.asked_for_a_fight.append(r.url) if "/api/encounters/current" in r.url else None)
        page.goto(f"{self.base}/#{mode}")
        page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
        # Every toast there ever was: they are gone in a moment.
        page.evaluate("""() => { window.said = []; new MutationObserver(() => {
          const t = document.querySelector('#toast'); if (t && !t.hidden) window.said.push(t.innerText.trim());
        }).observe(document.querySelector('#toast'), { childList: true, subtree: true, attributes: true, characterData: true }); }""")
        return page

    def knows_of_no_fight(self, page):
        """It has asked for the fight and heard that there is none. One that is on when it asks is no news, and takes it nowhere."""
        end = time.monotonic() + 15
        while not page.asked_for_a_fight:
            self.assertLess(time.monotonic(), end, "the phone never asked whether there is a fight")
            page.wait_for_timeout(50)
        page.wait_for_timeout(150)

    def cut(self, page):
        """Reading works, nothing is saved."""
        page.route("**/api/**", lambda r: r.abort() if r.request.method != "GET" else r.fallback())

    def refuse(self, page):
        """The server answers, and it could not."""
        page.route("**/api/**", lambda r: r.fulfill(status=500, content_type="application/json", body='{"error": "not saved: the disk is full"}')
                   if r.request.method != "GET" else r.fallback())

    def mend(self, page):
        page.unroute("**/api/**")
        page.evaluate("() => { window.said.length = 0; }")

    def told(self, page, words):
        self.until(page, "(w) => window.said.some((s) => s.includes(w))", words)
        for said in page.evaluate("() => window.said"):
            self.assertNotRegex(said, r"/api|\bPUT\b|\bPOST\b|->|\b[45]\d\d\b|fetch")
        self.assertEqual(page.crashed, [])

    def came(self, ask, want):
        """Asked until it is so. What is not saved yet, a record or a part of one, is no answer yet."""
        end = link.time.monotonic() + 8

        def now():
            try:
                return ask()
            except (KeyError, IndexError, FileNotFoundError) as err:
                return err
        while (got := now()) != want and link.time.monotonic() < end:
            self.contexts[-1].pages[0].wait_for_timeout(50)
        if isinstance(got, Exception):
            raise got
        self.assertEqual(got, want)


class ToldWhileItReads(Screens):
    """A screen reads, somebody else changes the thing, and only then the old answer comes."""

    def comes_late(self, mode, path, kind, record, role="player", first="now", words=None):
        page = self.open(first, role=role)
        self.heard_all(page)
        held = []

        def hold(route):
            if held or route.request.method != "GET":
                route.fallback()
            else:
                held.append((route, route.fetch()))
        page.route(path, hold)
        page.evaluate("(to) => { location.hash = to; }", mode)
        for _ in range(200):
            if held:
                break
            page.wait_for_timeout(50)
        self.assertTrue(held, f"{mode} asked for nothing at {path}")
        self.assertEqual(self.put(f"/api/{kind}/{record['id']}", record).status, 200)
        self.heard_all(page)
        route, answer = held[0]
        route.fulfill(response=answer)
        self.shows(page, words or record["name"], "main")
        self.assertEqual(page.crashed, [])

    def test_a_screen_that_takes_long_comes_all_the_same(self):
        # The page says after a while that it takes long, and offers to load again. Then the answer comes.
        page = self.page(last="kim")
        held = []
        page.route("**/api/shops*", lambda route: held.append(route))
        page.goto(f"{self.base}/#shop")
        self.shows(page, "This is taking a long time", "main")
        page.unroute("**/api/shops*")
        for route in held:
            route.fallback()
        self.shows(page, "Wick's", "main")
        self.assertNotIn("taking a long time", page.inner_text("main"))

    def test_the_market(self):
        self.comes_late("shop", "**/api/shops*", "shops", {**SHOP, "name": "The Late Lantern"})

    def test_the_lobby(self):
        self.comes_late("lobby", "**/api/campaigns*", "campaigns", {**CAMPAIGN, "name": "The Late Lantern"}, role="dm", first="dm-setup")

    def test_the_mechanics(self):
        count = lambda name: {**CAMPAIGN, "tableRules": {"v": 1, "set": {}, "own": [{"id": "own-late1", "name": name, "on": "hero", "range": {"min": 0, "max": 5}, "state": {"on": True}, "steps": []}]}}
        self.keep("campaigns", count("Old Dread"))
        self.comes_late("dm-mechanics", "**/api/campaigns*", "campaigns", count("New Dread"), role="dm", first="dm-setup", words="New Dread")

    def test_the_world_book(self):
        self.comes_late("dm-book", "**/api/npcs*", "npcs", {"id": "late", "campaignId": "c", "name": "Lantern Lou"}, role="dm", first="dm-setup")


class Refused(Screens):
    """One test for each row of the audit's table."""

    def test_roleplay_keeps_the_promise_in_its_form(self):
        page = self.open("rp")
        self.press(page, "Made a promise")
        page.fill(".beat-form label:nth-of-type(1) input", "Ilse")
        page.fill(".beat-form label:nth-of-type(2) input", "Bring the ledger back")
        self.refuse(page)
        self.press(page, "Record the promise")
        self.shows(page, REFUSED, ".beat-form")
        # Off to another form and back: the words are still there. Each is a sheet on a phone.
        self.press(page, "Back", ".action-sheet")
        self.press(page, "Made a choice")
        self.press(page, "Back", ".action-sheet")
        self.press(page, "Made a promise")
        self.assertEqual(page.input_value(".beat-form label:nth-of-type(2) input"), "Bring the ledger back")
        self.mend(page)
        self.press(page, "Record the promise")
        self.shows(page, "Bring the ledger back", "[data-threads]")
        self.assertEqual(page.locator(".beat-form").count(), 0)
        self.came(lambda: [e["payload"]["to"] for e in self.story("promise_made")], ["Ilse"])
        self.press(page, "Made a promise")
        self.assertEqual(page.input_value(".beat-form label:nth-of-type(2) input"), "")

    def test_only_the_reply_was_lost(self):
        page = self.open("rp")
        self.press(page, "Made a choice")
        page.fill(".beat-form input", "Let her go")

        def swallow(route):
            if route.request.method == "POST":
                route.fetch()
                route.abort()
            else:
                route.fallback()
        page.route("**/api/events", swallow)
        self.press(page, "Record the choice")
        self.told(page, "Choice recorded")
        self.came(lambda: len(self.story("choice_made")), 1)

    def test_chronicle_keeps_the_journal(self):
        page = self.open("chronicle")
        page.click(".s-write")                                   # on a phone the journal is a sheet
        page.fill(".action-sheet textarea", "We lost the mule")
        self.refuse(page)                 # with no answer at all it would wait on the phone: tests/test_phone_story.py
        self.press(page, "Add to tonight")
        self.told(page, REFUSED)
        self.assertEqual(page.input_value(".action-sheet textarea"), "We lost the mule")
        self.mend(page)
        self.press(page, "Add to tonight")
        self.shows(page, "We lost the mule", ".s-thing")
        self.assertEqual(page.locator(".action-sheet").count(), 0)
        page.click(".s-write")
        self.assertEqual(page.input_value(".action-sheet textarea"), "")
        self.came(lambda: len(self.story("journal")), 1)

    def test_build_says_a_new_hero_was_not_made(self):
        page = self.open("build")
        self.cut(page)
        self.press(page, "New character")
        self.told(page, SILENT)

    def test_build_keeps_the_new_name(self):
        page = self.open("build")
        name = "[data-keep='build:name:kim']"
        self.cut(page)
        page.fill(name, "Morwen of the Reeds")
        page.keyboard.press("Tab")
        self.told(page, SILENT)
        self.until(page, "(n) => document.querySelector(n)?.value === 'Morwen of the Reeds'", name)
        self.mend(page)
        page.focus(name)
        page.keyboard.press("Tab")
        self.came(lambda: self.disk("characters", "kim")["name"], "Morwen of the Reeds")

    def test_lobby_keeps_the_campaigns_name(self):
        page = self.open("lobby", role="dm")
        page.click("main summary:has-text('Begin a new campaign')")
        page.fill("input[aria-label='Campaign name']", "The Bell")
        self.cut(page)
        self.press(page, "Found the campaign")
        self.told(page, SILENT)
        self.assertEqual(page.input_value("input[aria-label='Campaign name']"), "The Bell")
        self.mend(page)
        self.press(page, "Found the campaign")
        self.shows(page, "Playing: The Bell", "main")
        self.assertEqual(page.input_value("input[aria-label='Campaign name']"), "")

    def test_a_table_that_did_not_close_is_still_the_dms(self):
        self.host()
        page = self.open("lobby", role="dm", token=self.dm)
        for path, words in (("/api/table/close$", "Close the table"),
                            ("/api/table/forge$", "Close the forge")):
            lost = self.drop(page, path)
            page.evaluate("() => { window.said.length = 0; }")       # or the first refusal answers for the second
            self.press(page, words)
            self.came(lambda: len(lost), 1)
            self.told(page, "The server is not answering")
            self.assertNotIn("The table is closed", page.inner_text("body"))
        self.assertEqual(page.evaluate("() => localStorage.getItem('toonanvil.token')"), self.dm)
        self.press(page, "Close the table")
        self.shows(page, "The table is closed")

    def test_the_deck_does_not_count_a_day_that_was_not_saved(self):
        page = self.open("dm-deck", role="dm")
        self.cut(page)
        self.press(page, "Advance the day")
        self.told(page, SILENT)
        page.fill("[data-keep='faction-name']", "The Ledger")
        self.press(page, "Add faction")
        self.until(page, "() => document.querySelector('[data-keep=\"faction-name\"]').value === 'The Ledger'")
        self.assertIn("12", page.inner_text(".today"))
        self.mend(page)
        self.press(page, "Advance the day")
        self.told(page, "Day 13 dawns")
        self.came(lambda: [e["payload"]["day"] for e in self.story("day_advanced")], [13])
        self.assertEqual(self.disk("campaigns", "c")["day"], 13)

    def test_play_keeps_the_amount(self):
        page = self.open("sheet")
        hp_box(page).fill("9")
        self.cut(page)
        self.press(page, "Damage")
        self.told(page, SILENT)
        self.until(page, "() => document.querySelector('#hp-amount')?.value === '9'")
        self.mend(page)
        self.press(page, "Damage")
        self.came(lambda: self.disk("characters", "kim")["hp"]["current"], 19)
        self.came(lambda: [e["payload"]["amount"] for e in self.story("damage_taken")], [9])

    def test_market_says_nothing_was_bought(self):
        page = self.open("shop")
        pack.shop(page)
        pack.ware(page, "Rope")
        self.cut(page)
        page.click(f"{pack.OWN} button[aria-label^='Buy Rope']")
        self.told(page, SILENT)
        self.assertFalse([s for s in page.evaluate("() => window.said") if "Bought" in s])

    def test_the_story_missed_it_but_the_purse_did_not(self):
        page = self.open("shop")
        self.drop(page, "/api/events", method="POST")
        # What is bought is written with its line in one go (tests/test_last_one.py). Coin spent elsewhere is two saves still.
        page.click(".p-purse")
        page.fill("[aria-label='How much coin']", "1")
        self.press(page, "Lose", ".action-sheet")
        self.told(page, "Not saved in the Story: the server is not answering.")
        self.came(lambda: sum((self.disk("characters", "kim")["currency"].get(c) or 0) * n
                              for c, n in (("pp", 1000), ("gp", 100), ("ep", 50), ("sp", 10), ("cp", 1))), 4900)
        pack.shut(page)
        self.shows(page, "49 GP", ".p-purse")

    def test_a_refusal_is_a_sentence(self):
        self.keep("characters", hero("ren", "Ren"))
        self.host()
        self.seat("Ren", "ren")
        page = self.open("sheet", token=self.seat("Kim", "kim"))
        said = page.evaluate("""async (h) => { const { db } = await import('/core/db.js');
          return db.put('characters', h).catch((e) => [e.message, e.refused, e.detail]); }""", hero("ren", "Mine"))
        self.assertEqual(said[:2], ["That is somebody else's hero.", True])
        self.assertIn("403", said[2])           # for the console, and only there

    @staticmethod
    def saying(status, error):
        return lambda route: route.fulfill(status=status, json={"error": error})

    def test_what_the_server_says_to_programs_is_not_shown(self):
        page = self.open("sheet")
        for status, error, words in (
                (400, "bad json body", "Not saved: the server could not do that. Try again."),
                (500, "TypeError: 'NoneType'", "Not saved: the server could not do that. Try again."),
                (500, "not saved: the disk is full", "Not saved: the disk is full."),
                (404, "that is not saved here any more", "That is not saved here any more.")):
            with self.subTest(error):
                page.route("**/api/shops/*", self.saying(status, error))
                self.assertEqual(page.evaluate("""async () => { const { db } = await import('/core/db.js');
                  return db.put('shops', { id: 'x' }).catch((e) => e.message); }"""), words)
                page.unroute("**/api/shops/*")


class People(Screens):
    def meet(self, page, name, where):
        self.press(page, "Met someone")
        page.fill(".beat-form label:nth-of-type(1) input", name)
        page.fill(".beat-form label:nth-of-type(2) input", where)
        self.press(page, "Record the meeting")
        self.told(page, f"Met {name}")

    def test_meeting_somebody_again_wipes_nothing(self):
        ilse = {"id": "npc-ilse", "name": "Ilse", "disposition": 4, "want": "", "where": "The winch house",
                "notes": ["Owes us"], "portrait": "data:image/png;base64,AA==", "firstMet": "2026-01-01"}
        self.keep("npcs", ilse)
        page = self.open("rp")
        self.meet(page, "ilse", "The docks")
        now = self.disk("npcs", "npc-ilse")
        self.assertEqual({k: now[k] for k in ilse}, ilse)
        self.assertEqual(len(list((self.sandbox.data / "npcs").glob("*.json"))), 1)

    def test_two_names_the_id_cannot_tell_apart_are_two_people(self):
        page = self.open("rp")
        self.meet(page, "Иван", "The docks")
        self.meet(page, "Олег", "The keep")
        names = [json.loads(p.read_text(encoding="utf-8"))["name"]
                 for p in (self.sandbox.data / "npcs").glob("*.json")]
        self.assertEqual(sorted(names), ["Иван", "Олег"])

    def test_filing_a_page_of_a_book_adds_to_them(self):
        self.keep("npcs", {"id": "npc-ilse", "name": "Ilse", "disposition": 4, "notes": ["Owes us"]})
        page = self.open("dm-deck", role="dm")
        page.fill("[data-keep='setting-text']", "# Ilse\n\nKeeps the winch house and its secrets.\n\n"
                                                "# The keep\n\nA tower by the sea.\n")
        self.press(page, "Split the text")
        page.locator(".file-row", has_text="Ilse").locator("button", has_text="npc").click()
        self.told(page, "Ilse is an NPC")
        now = self.disk("npcs", "npc-ilse")
        self.assertEqual((now["disposition"], now["notes"][0], len(now["notes"])), (4, "Owes us", 2))


class Selling(Screens):
    def test_one_of_a_stack_and_then_all_of_it(self):
        page = self.open("shop")
        page.click("[data-door='sell']")
        self.shows(page, "Javelin ×8", ".sell-rows")
        # Half of 5 SP is 2 SP 5 CP for one, and 2 GP for eight.
        page.click(".sell-rows .p-ware")
        self.assertEqual(self.story("sale"), [], "a tap in the list sells nothing")
        page.click("button[aria-label='Sell one Javelin for 2 SP, 5 CP']")
        self.shows(page, "Javelin ×7", ".sell-rows")
        self.came(lambda: self.disk("characters", "kim")["inventory"][0]["qty"], 7)
        page.wait_for_selector(".action-sheet", state="detached")
        page.click(".sell-rows .p-ware")
        self.press(page, "All of them", pack.OWN)
        page.click("button[aria-label='Sell all Javelin for 1 GP, 7 SP, 5 CP']")
        self.shows(page, "Your pack is empty", "main")
        now = self.disk("characters", "kim")
        self.assertEqual(now["inventory"], [])
        worth = {"pp": 1000, "gp": 100, "sp": 10, "cp": 1}
        self.assertEqual(sum(worth.get(c, 0) * n for c, n in now["currency"].items()), 5200)
        self.came(lambda: [(e["payload"]["qty"], e["payload"]["priceCp"]) for e in self.story("sale")],
                  [(1, 25), (7, 175)])


class TwoScreens(Screens):
    """A laptop and a tablet, and the news from one never reaching the other."""

    def desk(self, mode):
        page = self.open(mode, role="dm")
        page.route("**/api/changes**", lambda r: r.abort())
        page.route("**/api/stream**", lambda r: r.abort())
        page.evaluate("async () => (await import('/core/live.js')).stop()")
        return page

    def named(self, page, key, words, button):
        page.fill(f"[data-keep='{key}']", words)
        self.press(page, button)
        self.shows(page, words, "main")

    def test_both_keep_their_changes(self):
        self.keep("campaigns", {**CAMPAIGN, "encounterTemplates": [
            {"id": "t1", "name": "Ambush", "monsters": []}, {"id": "t2", "name": "Siege", "monsters": []}]})
        laptop, tablet, stage = self.desk("dm-deck"), self.desk("dm-deck"), self.desk("dm-stage")
        self.named(laptop, "clock-name", "The ritual", "Start a clock")
        self.assertNotIn("The ritual", tablet.inner_text("main"))
        self.press(tablet, "Advance the day")
        self.told(tablet, "Day 13 dawns")
        self.named(laptop, "faction-name", "The Ledger", "Add faction")
        # The same list from the other side, which has never seen the first.
        self.named(tablet, "faction-name", "The Cult", "Add faction")
        self.named(tablet, "region-name", "High Fell", "Add region")
        self.press(laptop, "Advance the day")
        self.told(laptop, "Day 14 dawns")
        stage.click("button[aria-label='Forget Ambush']")
        self.until(stage, "() => !document.querySelector(\"[aria-label='Forget Ambush']\")")
        now = self.disk("campaigns", "c")
        self.assertEqual((now["day"], [c["label"] for c in now["clocks"]], [f["name"] for f in now["factions"]],
                          [r["name"] for r in now["regions"]], [t["id"] for t in now["encounterTemplates"]]),
                         (14, ["The ritual"], ["The Ledger", "The Cult"], ["Salt March", "High Fell"], ["t2"]))


    def test_both_keep_their_pins(self):
        self.keep("maps", {"id": "map-c", "name": "Salt March", "w": 400, "h": 200, "pins": [
            {"id": "p1", "x": 0.5, "y": 0.8, "kind": "location", "label": "Old mill"}], "image":
            "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='400' height='200'/%3E"})
        self.keep("campaigns", {**CAMPAIGN, "mapId": "map-c"})
        laptop, tablet = self.desk("dm-deck"), self.desk("dm-deck")
        for page, at in ((laptop, 80), (tablet, 240)):
            page.click("main button:has-text('+ location')")
            page.locator(".map-img").click(position={"x": at, "y": 40})
            page.fill("input[aria-label='Pin label']", f"Pin {at}")
            page.press("input[aria-label='Pin label']", "Tab")
        self.came(lambda: sorted(p["label"] for p in self.disk("maps", "map-c")["pins"]),
                  ["Old mill", "Pin 240", "Pin 80"])
        # Taken off on one screen, it is not put back by the other.
        laptop.click(".map-pin[aria-label^='Old mill']")
        self.assertEqual(laptop.input_value("input[aria-label='Pin label']"), "Old mill")
        self.press(laptop, "Remove")
        self.came(lambda: len(self.disk("maps", "map-c")["pins"]), 2)
        tablet.fill("input[aria-label='Pin label']", "The weir")
        tablet.press("input[aria-label='Pin label']", "Tab")
        self.came(lambda: sorted(p["label"] for p in self.disk("maps", "map-c")["pins"]), ["Pin 80", "The weir"])


class Paid(Screens):
    """What was paid for is shown, and a bouncing thumb pays once."""

    def caster(self, cls, level, spells, fair=0.6):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "classes": [{"class": cls, "level": level}],
                                 "abilities": {"str": 16, "dex": 10, "con": 14, "int": 16, "wis": 10, "cha": 16},
                                 "spells": {"known": [], "prepared": spells}, "hasMaterials": ["focus"]})
        page = self.open("sheet")
        # No natural 1 and no 20, whichever the app draws from.
        page.evaluate("(x) => { Math.random = () => x; crypto.getRandomValues = (a) => a.fill("
                      "Math.floor(x * (2 ** (8 * a.BYTES_PER_ELEMENT) - 1))); }", fair)
        return page

    def twice(self, page, where):
        """Two taps as a thumb bounces, whatever the screen did in between."""
        page.evaluate("""async (w) => { const at = () => [...document.querySelectorAll(w)].find((b) => b.checkVisibility());
          at().click(); await new Promise((r) => { setTimeout(r, 600); }); at()?.click(); }""", where)
        page.wait_for_timeout(700)

    def bounce(self, page, where):
        """The same with a real thumb, that lands on one spot whatever stands there by then."""
        box = page.locator(where).bounding_box()
        for _ in range(2):
            page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            page.wait_for_timeout(150)
        page.wait_for_timeout(700)

    def attack(self, page, name="Unarmed Strike"):
        """The sheet of an attack, where what goes with it is ticked."""
        hero_page(page, "attacks")
        page.click(f"main button[aria-label='Roll {name}']")
        page.wait_for_selector(".action-sheet .f-main")

    def test_a_smite_the_story_missed_is_still_rolled(self):
        page = self.caster("paladin", 5, ["divine-smite"])
        self.attack(page)
        page.route("**/api/events", lambda r: r.abort() if r.request.method == "POST" else r.fallback())
        page.click(".action-sheet .f-main")
        page.click(".rc-damage button:text-is('Divine Smite')")
        page.click(".action-sheet button:has-text('Free: 2d8')")
        self.shows(page, "Divine Smite, 2d8 goes with it", ".rc-damage")
        self.assertEqual(self.disk("characters", "kim")["resourceState"], {"Free Divine Smite": 0})

    def test_a_double_tap_pays_once(self):
        page = self.caster("wizard", 5, ["fireball"])
        hero_page(page, "spells")
        spell_card(page, "Fireball")
        self.bounce(page, ".action-sheet .f-main")
        self.came(lambda: len(self.story("spell_cast")), 1)
        self.assertEqual(self.disk("characters", "kim")["slotState"], {"3": 1})
        # And from the commands of Now, where the first tap only makes it ready.
        page.keyboard.press("Escape")
        page.click("#modes [data-place='now']")
        page.locator(".f-cmd", has_text="Fireball").wait_for()
        self.bounce(page, ".f-cmd:has-text('Fireball')")
        self.assertEqual(len(self.story("spell_cast")), 1, "a bounce makes it ready and does not cast it")
        self.bounce(page, "[data-keep='ready:go']")
        self.came(lambda: len(self.story("spell_cast")), 2)
        self.assertEqual(self.disk("characters", "kim")["slotState"], {"3": 2})

    def test_a_double_tap_on_rage_stays_raging(self):
        page = self.caster("barbarian", 3, [])
        rage = ".action-sheet .extra input[aria-label='Rage']"
        self.attack(page)
        self.twice(page, rage)
        # Paid for and in the Story: the first tap is all done, and the second changed nothing.
        self.came(lambda: len(self.story("resource_spent")), 1)
        self.until(page, "(w) => [...document.querySelectorAll(w)].find((b) => b.checkVisibility()).checked", rage)
        page.wait_for_timeout(700)
        self.assertTrue(page.locator(rage).is_checked())
        self.assertEqual(self.disk("characters", "kim")["toggles"], {"rage": "raging"})

    def test_a_smite_can_wait_for_the_hit(self):
        page = self.caster("paladin", 5, ["divine-smite"])
        hero_page(page, "spells")
        cast(page, "Divine Smite")
        self.came(lambda: ["radiant damage" in e["payload"].get("result", "") for e in self.story("spell_cast")], [True])

    def test_dice_that_did_not_load_are_owned_up_to(self):
        page = self.caster("wizard", 5, ["fireball"])
        page.route("**/spell-mechanics.json*", lambda r: r.abort())
        hero_page(page, "spells")
        cast(page, "Fireball")
        self.told(page, "Roll it by hand from its text.")


class Doors(Screens):
    def test_a_screen_that_did_not_arrive(self):
        page = self.open("sheet")
        page.route("**/modes/shop/shop.js*", lambda r: r.abort())
        page.evaluate("() => { location.hash = '#shop'; }")
        self.shows(page, "Part of the app did not arrive.", "main")
        self.assertNotIn("http", page.inner_text("main"))
        page.unroute("**/modes/shop/shop.js*")
        self.press(page, "Try again")
        self.shows(page, "Wick's", "main")

    def test_one_person_under_two_spellings(self):
        self.keep("npcs", {"id": "npc-old-tom", "name": "Old Tom", "disposition": 4, "notes": []})
        page = self.open("rp")
        People.meet(self, page, "old tom", "The docks")
        self.shows(page, "1 you know. Newest: Old Tom", "main")
        page.click("[data-door='people']")
        self.shows(page, "1 person you know", "main")

    def test_the_end_of_the_night_is_written_once(self):
        self.host()
        page = self.open("lobby", role="dm", token=self.dm)
        for _ in range(2):
            self.drop(page, "/api/table/close$")
            self.press(page, "Close the table")
            self.told(page, "The server is not answering")
            page.evaluate("() => { window.said.length = 0; }")
        self.press(page, "Close the table")
        self.shows(page, "The table is closed")
        self.came(lambda: len(self.story("session_end")), 1)

    def test_a_player_can_leave(self):
        self.host()
        token = self.seat("Kim", claim="kim")
        page = self.open("lobby", token=token)
        self.press(page, "Leave the table")
        page.click(".action-sheet button:has-text('Leave')")
        self.shows(page, "You have left the table")
        self.assertIsNone(page.evaluate("() => localStorage.getItem('toonanvil.token')"))
        self.seat("Ada", claim="kim")

    def test_a_feed_that_stumbles_is_asked_again(self):
        page = self.page(last="kim")
        asked = []

        def once(route):
            asked.append("count")
            route.fulfill(status=500, body="{}") if len(asked) == 1 else route.fallback()

        def read(route):
            asked.append("heroes")
            route.fallback()
        page.route("**/api/changes?since=0*", once)
        page.route("**/api/characters", read)
        page.goto(f"{self.base}/#sheet")
        page.wait_for_selector(".hero-vitals")
        # The count first, or a hit between the two is never heard of.
        self.assertEqual(asked[:3], ["count", "count", "heroes"])


class LongLog(Screens):
    """6,000 lines of dice, none of which the Market has any use for."""

    def setUp(self):
        super().setUp()
        start = datetime.datetime(2025, 1, 1)
        kinds = ("roll", "damage_dealt", "roll", "npc_met", "roll", "purchase", "roll", "roll", "roll", "roll")
        with (self.sandbox.data / "events.jsonl").open("w", encoding="utf-8") as fh:
            for i in range(6000):
                kind = kinds[i % 10]
                fh.write(json.dumps({
                    "id": f"x{i}", "ts": (start + datetime.timedelta(minutes=5 * i)).isoformat() + "Z",
                    "type": kind, "cat": "rp" if kind == "npc_met" else "combat", "v": 2, "characterId": "kim",
                    "campaignId": "c", "sessionId": f"s{i // 400}", "summary": f"{kind} {i * 7919 % 6000}",
                    "payload": {"total": i * 31 % 23, "name": f"NPC {i % 50}", "amount": i % 9}}) + "\n")

    def watch(self, page):
        page.asked = []
        page.on("response", lambda r: page.asked.append((r.url, int(r.headers.get("content-length", 0))))
                if "/api/events" in r.url else None)

    def visit(self, page, mode):
        page.asked.clear()
        page.evaluate("(m) => { location.hash = m; }", mode)
        page.wait_for_selector(f"main [data-rendered='{mode}'] :is(.panel, .frame):visible")
        page.wait_for_timeout(400)         # the feed is a request that never ends
        # The dice rail asks for its own twenty.
        return sum(n for url, n in page.asked if "limit=20" not in url)

    def test_each_screen_reads_the_log_once(self):
        page = self.open("build")
        self.watch(page)
        first = {m: self.visit(page, m) for m in ("shop", "rp", "chronicle")}
        self.assertGreater(first["chronicle"], 50_000)        # the whole log, so the rest means something
        self.assertLess(first["shop"], first["chronicle"] / 4)
        self.assertLess(first["rp"], first["chronicle"] / 4)
        for mode in ("shop", "rp", "chronicle"):
            with self.subTest(mode):
                self.visit(page, "build")
                self.assertLess(self.visit(page, mode), 1000)
        # And what is new still arrives.
        self.post("/api/events", {"id": "new", "ts": "2026-12-01T10:00:00Z", "type": "npc_met", "cat": "rp",
                                  "v": 2, "characterId": "kim", "campaignId": "c", "summary": "Met Osric",
                                  "payload": {"name": "Osric"}})
        self.visit(page, "rp")
        self.shows(page, "Osric", "main")

    def test_tonight_asks_for_one_day(self):
        now = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        self.post("/api/events", {"id": "hit", "ts": now, "type": "damage_dealt", "cat": "combat", "v": 2,
                                  "characterId": "kim", "campaignId": "c", "sessionId": "tonight",
                                  "summary": "Dealt 17", "payload": {"amount": 17}})
        page = self.open("chronicle")                            # a phone has the night behind a door of the Story
        # The opening asks by itself which deeds were given (ui/moments.js). On a busy machine that came after the click.
        self.until(page, "() => Array.isArray(JSON.parse(localStorage.getItem('toonanvil.deeds') || '{}').kim)")
        page.wait_for_timeout(400)
        self.watch(page)
        page.click("[data-door='night']")
        self.shows(page, "17", ".tonight-body")
        page.wait_for_timeout(400)              # a second read would be here by now
        read = [n for url, n in page.asked if "limit=20" not in url]
        self.assertEqual(len(read), 1)
        self.assertLess(read[0], 2000)


class TheSandbox(Browser):
    def test_the_warning_on_leaving_names_the_button_that_is_there(self):
        page = self.page(role="player", used=True)
        page.goto(f"{self.base}/?storage=memory#sheet")
        self.shows(page, "Leave sandbox", "#sandbox-bar")       # the app has opened its store
        # The bar counts anew when the app's state moves, as it does after every save of a screen.
        page.evaluate("""async (h) => { const { db } = await import('/core/db.js'); await db.put('characters', h);
            (await import('/core/store.js')).setState({ characters: await db.list('characters') }); }""", hero("ann", "Ann"))
        keep = page.locator("#sandbox-bar .keep")
        for words in ("Save to my library", "Save again"):
            with self.subTest(words):
                page.wait_for_function("(w) => { const b = document.querySelector('#sandbox-bar .keep'); return b && !b.disabled && b.textContent === w; }", arg=words)
                # Stay: what the warning says is asked for, and nothing is left.
                page.evaluate("() => { window.confirm = (m) => { window.asked = m; return false; }; }")
                self.press(page, "Leave sandbox")
                self.assertIn(f'Use "{words}" first', page.evaluate("() => window.asked"))
                self.assertEqual("unsaved item" in page.evaluate("() => window.asked"), words != "Save again", "what is in the library is not lost")
                page.evaluate("() => { window.confirm = () => true; }")
                keep.click()


if __name__ == "__main__":
    unittest.main()
