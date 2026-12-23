"""Saves that fail, two DM screens, and a long campaign's log, in a browser.

What a person reads when their work was not kept, that what they typed is
still there, and that pressing again saves it once. Then the other ways work
got lost: meeting somebody twice, selling a stack for the price of one, two
screens of one DM. And how much of the log each screen asks for.
"""
from __future__ import annotations

import datetime
import json
import unittest

import tests.test_link as link
from tests.test_link import Browser, hero

SILENT = "Not saved: the server is not answering. Try again."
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
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [e for e in map(json.loads, lines) if kind in (None, e["type"])]

    def open(self, mode, role="player", token=None):
        page = self.page(role=role, last="kim", token=token)
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.goto(f"{self.base}/#{mode}")
        page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")
        # Every toast there ever was: they are gone in a moment.
        page.evaluate("""() => { window.said = []; new MutationObserver(() => {
          const t = document.querySelector('#toast'); if (t && !t.hidden) window.said.push(t.innerText.trim());
        }).observe(document.querySelector('#toast'), { childList: true, subtree: true, attributes: true, characterData: true }); }""")
        return page

    def cut(self, page):
        """Reading works, nothing is saved."""
        page.route("**/api/**", lambda r: r.abort() if r.request.method != "GET" else r.fallback())

    def mend(self, page):
        page.unroute("**/api/**")
        page.evaluate("() => { window.said.length = 0; }")

    def told(self, page, words):
        self.until(page, "(w) => window.said.some((s) => s.includes(w))", words)
        for said in page.evaluate("() => window.said"):
            self.assertNotRegex(said, r"/api|\bPUT\b|\bPOST\b|->|\b[45]\d\d\b|fetch")
        self.assertEqual(page.crashed, [])

    def came(self, ask, want):
        end = link.time.monotonic() + 8
        while (got := ask()) != want and link.time.monotonic() < end:
            self.contexts[-1].pages[0].wait_for_timeout(50)
        self.assertEqual(got, want)


class Refused(Screens):
    """One test for each row of the audit's table."""

    def test_roleplay_keeps_the_promise_in_its_form(self):
        page = self.open("rp")
        self.press(page, "Made a promise")
        page.fill(".beat-form label:nth-of-type(1) input", "Ilse")
        page.fill(".beat-form label:nth-of-type(2) input", "Bring the ledger back")
        self.cut(page)
        self.press(page, "Record the promise")
        self.shows(page, SILENT, ".beat-form")
        # Off to another form and back: the words are still there.
        self.press(page, "Made a choice")
        self.press(page, "Made a promise")
        self.assertEqual(page.input_value(".beat-form label:nth-of-type(2) input"), "Bring the ledger back")
        self.mend(page)
        self.press(page, "Record the promise")
        self.shows(page, "Bring the ledger back", ".thread-cols")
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
        page.fill("main textarea", "We lost the mule")
        self.cut(page)
        self.press(page, "Add entry")
        self.told(page, SILENT)
        self.assertEqual(page.input_value("main textarea"), "We lost the mule")
        self.mend(page)
        self.press(page, "Add entry")
        self.shows(page, "We lost the mule", ".timeline")
        self.assertEqual(page.input_value("main textarea"), "")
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
            self.press(page, words)
            self.shows(page, "The server is not answering")
            self.assertEqual(len(lost), 1)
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
        page.fill("#hp-amount", "9")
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
        page.click("main .shop-sign button")
        self.cut(page)
        page.click("main button[aria-label^='Buy Rope']")
        self.told(page, SILENT)
        self.assertFalse([s for s in page.evaluate("() => window.said") if "Bought" in s])

    def test_the_story_missed_it_but_the_purse_did_not(self):
        page = self.open("shop")
        page.click("main .shop-sign button")
        self.drop(page, "/api/events", method="POST")
        page.click("main button[aria-label^='Buy Rope']")
        self.told(page, "Not saved in the Story: the server is not answering.")
        self.shows(page, "4 PP\n9 GP", ".purse-bar")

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
        self.shows(page, "Javelin ×8", ".pack-lines")
        # Half of 5 SP is 2 SP 5 CP for one, and 2 GP for eight.
        page.click("button[aria-label='Sell one Javelin for 2 SP, 5 CP']")
        self.shows(page, "Javelin ×7", ".pack-lines")
        self.came(lambda: self.disk("characters", "kim")["inventory"][0]["qty"], 7)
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
        page.wait_for_selector(f"main [data-rendered='{mode}'] .panel:visible")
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
        page = self.open("sheet")
        self.watch(page)
        page.click("main summary:has-text('Tonight')")
        self.shows(page, "17", ".tonight-body")
        read = [n for url, n in page.asked if "limit=20" not in url]
        self.assertEqual(len(read), 1)
        self.assertLess(read[0], 2000)


if __name__ == "__main__":
    unittest.main()
