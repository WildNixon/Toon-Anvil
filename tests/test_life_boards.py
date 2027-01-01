"""The two boards on Main: "Bring in" and "Get ready" (app/modes/dm/bring-in.js, get-ready.js).

A book on its way is Main until somebody looked it through, from wherever it was
sent, and only what the server said is counted. Then every chapter is one bar,
with what the table needs under it. All books and names here are invented.
"""
from __future__ import annotations

import json
import re

import serve
import tests.test_v361_adventure as adventure
import tests.test_words as words
from tests.test_screen import Bell, page as a_page
from tests.test_words import CAMPAIGN

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

GO = "[data-keep='life:go']"
STEP = ".life-steps button:has-text('{}')"
DROP = """([on, name, kind]) => { const data = new DataTransfer(); data.items.add(new File(['x'], name, { type: kind }));
  for (const e of on) document.querySelector('.desk-middle').dispatchEvent(new DragEvent(e, { dataTransfer: data, bubbles: true, cancelable: true })); }"""


def board(page, which):
    page.wait_for_selector(f".board-{which}")


def tiles(page):
    return page.evaluate("() => Object.fromEntries([...document.querySelectorAll('.found .stat')].map((t) => [t.querySelector('.k').textContent, t.querySelector('.v').textContent]))")


class BringIn(adventure.Mill):
    """The server's answers are the ones it gives (tools/shelf.py), and the reading itself is not run here."""

    def setUp(self):
        super().setUp()
        self.now, self.sent, self.stopped = [], [], []
        self.book = {**self.shelf["categories"]["adventures"][0], "scanned": 2, "say": "The adventure is ready to look over."}
        self.listed = True

    def main(self, campaign=None, place="dm-screen/main", sections=(), **kw):
        if campaign is None:
            (self.sandbox.data / "campaigns" / "c.json").unlink()
        else:
            self.keep("campaigns", {**CAMPAIGN, "regions": [], **campaign})
        page = self.page(role="dm", last="kim", **kw)
        page.set_viewport_size({"width": 1366, "height": 768})
        page.crashed = []
        page.on("pageerror", lambda e: page.crashed.append(str(e)))
        page.route("**/api/library*", lambda r: r.fulfill(json=self.library))
        empty = {**self.shelf, "categories": {k: [] for k in self.shelf["categories"]}}

        def shelf(route):
            if route.request.method == "POST":
                self.sent.append(route.request.headers.get("x-filename"))
                self.listed = True
                route.fulfill(json={"ok": True, "subclasses": [], "kinds": [], **self.book})
            else:
                route.fulfill(json=self.shelf if self.listed else empty)
        page.route(re.compile(r"/api/shelf(\?.*)?$"), shelf)
        page.route("**/api/shelf/sections/**", lambda r: r.fulfill(json={"sections": list(sections)}))
        page.route("**/api/shelf/reading", lambda r: r.fulfill(json={"reading": self.now, "most": 10 ** 9, "room": 10 ** 9}))
        page.route("**/api/shelf/stop", lambda r: (self.stopped.append(r.request.post_data_json["hash"]), self.now.clear(), r.fulfill(json={"stopped": True})))
        page.route("**/api/shelf/book/*", lambda r: r.fulfill(json=self.book))
        page.goto(f"{self.base}/#{place}")
        page.wait_for_selector(f"main [data-rendered='{place.split('/')[0]}'] button:visible")
        return page

    def test_with_no_campaign_main_is_bring_in_and_a_name_is_enough(self):
        self.listed = False
        page = self.main()
        board(page, "in")
        self.assertEqual(page.get_attribute(GO, "data-says"), "Begin")
        self.assertEqual(page.locator(".found").count(), 0, "nothing was found, and nothing is said of it")
        page.click(GO)
        name = page.locator(".board-in input[aria-label='Campaign name']")
        name.fill("The Bell Below")
        page.get_by_role("button", name="Found the campaign").click()
        board(page, "ready")
        self.shows(page, "The Bell Below", "#life")
        self.assertEqual([c["name"] for c in self.all("campaigns")], ["The Bell Below"])
        # The step that is done opens again from the row, and the one it is at leads back.
        page.click(STEP.format("Bring in"))
        board(page, "in")
        self.assertEqual(page.get_attribute(STEP.format("Bring in"), "aria-pressed"), "true")
        page.click(STEP.format("Get ready"))
        board(page, "ready")
        self.assertEqual(page.crashed, [])

    def test_while_a_book_is_read_main_is_the_reading(self):
        self.now = [{"hash": "abc", "name": "Drowned_Mill.pdf", "page": 3, "pages": 12, "job": "read", "upload": "u"}]
        self.listed = False
        page = self.main({})
        board(page, "in")
        bar = page.locator(".read-bar")
        self.assertEqual((bar.get_attribute("aria-valuenow"), bar.get_attribute("aria-valuemax")), ("3", "12"))
        self.shows(page, "Reading page 3 of 12.", ".board-in")
        self.assertEqual(page.locator(".found").count(), 0, "nobody knows yet what is in it")
        self.now[0]["page"] = 9
        self.shows(page, "Reading page 9 of 12.", ".board-in")
        page.get_by_role("button", name="Stop reading").click()
        self.came(lambda: self.stopped, ["abc"])
        board(page, "ready")
        self.assertEqual(page.crashed, [])

    def test_dropped_anywhere_counted_looked_through_and_brought_in(self):
        self.listed = False
        page = self.main({})
        board(page, "ready")
        self.tab_to(page, "campaign")
        page.evaluate(DROP, [["dragover"], "Drowned_Mill.pdf", "application/pdf"])
        page.wait_for_selector(".book-over")
        page.evaluate(DROP, [["drop"], "Drowned_Mill.pdf", "application/pdf"])
        page.wait_for_selector(".board-in .found")
        self.assertEqual(page.locator(".book-over").count(), 0)
        self.assertEqual(self.sent, ["Drowned_Mill.pdf"])
        # What the book holds, counted out of the list that is then looked through: the front matter is no chapter.
        self.assertEqual(tiles(page), {"Chapters": "3", "Scenes": "4", "People": "1", "Monsters": "3", "Items": "1", "Maps": "2", "Tables": "0", "Could not read": "2"})
        self.assertEqual(page.get_attribute(GO, "data-says"), "Look through")
        page.reload()
        page.wait_for_selector(".board-in .found")                       # and the page loaded anew still knows it
        page.click("[data-keep='scr:look']")
        page.locator(".board .adv-rows").first.wait_for()
        self.assertEqual(page.locator(".board .adv").count(), 1)
        page.locator(".board .adv").get_by_role("button", name="Bring in").first.click()
        page.click("[data-keep='adv-open']")
        board(page, "ready")
        self.assertGreater(page.locator("[data-chapter]").count(), 0)
        self.assertEqual(page.evaluate("() => JSON.parse(localStorage.getItem('toonanvil.booksRead'))"), [])
        self.assertEqual(page.crashed, [])

    def tab_to(self, page, place):
        page.click(f"#modes [data-place='{place}']")
        page.wait_for_function("(p) => location.hash.includes(p)", arg=place)

    def test_a_book_from_the_workshop_waits_on_main_too(self):
        page = self.main({}, place="dm-setup")
        page.evaluate("async () => { const m = await import('/core/shelf.js'); await m.uploadPdf(new File(['x'], 'Drowned_Mill.pdf'), null, () => {}); }")
        page.evaluate("() => { location.hash = '#dm-screen/main'; }")
        page.wait_for_selector(".board-in .found")
        page.click("[data-keep='scr:book:later']")
        board(page, "ready")
        self.assertEqual(page.crashed, [])

    def test_a_number_nobody_knows_is_not_shown(self):
        self.book.pop("scanned")
        (serve.EXTRACTED / "drowned-mill" / "sections.json").unlink()           # read before the reader kept a tree
        old = [{"kind": "text", "title": "The Yard", "body": "Words of it.", "page": 1}, {"kind": "monster", "title": "Mill Thug", "body": "Mill Thug", "page": 2}]
        page = self.main({"sourceSlug": "drowned-mill", "sourceName": "Drowned_Mill.pdf"}, sections=old)
        page.wait_for_selector(".board-in .found")
        got = tiles(page)
        self.assertNotIn("Could not read", got)
        for name in ("Chapters", "Tables", "Maps"):
            self.assertNotIn(name, got)
        self.assertEqual((got["Scenes"], got["Monsters"]), ("1", "1"))

    def test_a_setting_goes_to_the_bench_and_makes_its_campaign(self):
        self.book = {**self.book, "category": "settings"}
        self.shelf["categories"] = {**{k: [] for k in self.shelf["categories"]}, "settings": [self.book]}
        page = self.main()
        page.route("**/api/shelf/sections/**", lambda r: r.fulfill(json={"sections": [{"title": "The March", "body": "Salt and reeds."}, {"title": "The Guild", "body": "They buy it."}]}))
        page.evaluate(DROP, [["dragover", "drop"], "Drowned_Mill.pdf", "application/pdf"])
        page.wait_for_selector(".board-in .found")
        self.assertEqual(tiles(page)["Parts"], "2")
        page.eval_on_selector("[data-keep='scr:look']", "(n) => { n.click(); n.click(); }")
        # Its parts go into a campaign, and nothing is saved before the DM named one.
        name = page.locator(".sheet-backdrop input")
        self.assertEqual((page.locator(".sheet-backdrop").count(), name.input_value(), self.all("campaigns")), (1, "Drowned Mill", []))
        page.keyboard.press("Escape")
        page.wait_for_selector(".sheet-backdrop", state="detached")
        self.assertEqual(self.all("campaigns"), [])
        page.click("[data-keep='scr:look']")
        name.fill("The March Wars")
        page.click(".sheet-backdrop button:text-is('OK')")
        row = page.locator(".board .file-row", has_text="The March")
        row.locator("button:text-is('faction')").click()
        self.shows(page, "filed as faction", ".board")
        self.assertEqual([[f["name"] for f in c["factions"]] for c in self.all("campaigns")], [["The March"]])
        self.assertEqual([c["name"] for c in self.all("campaigns")], ["The March Wars"])
        # The same bench stands on the Deck.
        page.evaluate("() => { location.hash = '#dm-deck'; }")
        page.wait_for_selector("main [data-rendered='dm-deck'] .today")
        self.shows(page, "filed as faction", "main")
        self.assertEqual(page.crashed, [])

    def test_no_book_a_book_and_a_file_that_is_none(self):
        page = self.main({})
        page.evaluate(DROP, [["dragover", "drop"], "notes.png", "image/png"])
        self.shows(page, "Only a PDF", "#toast")
        self.assertEqual(self.sent, [])
        page.evaluate("() => { location.hash = '#dm-prep'; }")
        page.wait_for_selector("main [data-rendered='dm-prep']")
        page.evaluate("() => { const d = new DataTransfer(); d.items.add(new File(['x'], 'a.pdf')); document.body.dispatchEvent(new DragEvent('drop', { dataTransfer: d, bubbles: true })); }")
        page.wait_for_timeout(300)
        self.assertEqual(self.sent, [], "only on the DM's screen")

    OLD = {"name": "Old_Atlas.pdf", "hash": "old", "slug": "old-atlas", "document": "old-atlas", "category": "settings", "pages": 40, "written": {}, "extractedOk": True, "origin": "upload"}

    def atlas(self, **campaign):
        """A campaign begun from a setting, which is on the shelf beside the adventure."""
        self.shelf["categories"]["settings"] = [self.OLD]
        return self.main({"sourceSlug": "old-atlas", "sourceName": "Old_Atlas.pdf", **campaign}, sections=[{"title": "The March", "body": "Salt and reeds."}, {"title": "The Guild", "body": "They buy it."}])

    def reads(self, page, name):
        self.until(page, "(n) => document.querySelector('.board-in h3')?.textContent === n", name)

    def drop(self, page, *names):
        page.evaluate("""(names) => { const data = new DataTransfer(); for (const n of names) data.items.add(new File([n], n, { type: 'application/pdf' }));
          document.querySelector('.desk-middle').dispatchEvent(new DragEvent('drop', { dataTransfer: data, bubbles: true, cancelable: true })); }""", list(names))

    def test_a_part_that_was_not_saved_is_not_filed(self):
        page = self.atlas()
        page.click(GO)
        row = page.locator(".board .file-row", has_text="The March")
        row.wait_for()
        page.route("**/api/campaigns/**", lambda r: r.abort() if r.request.method != "GET" else r.fallback())
        row.locator("button:text-is('faction')").click()
        page.wait_for_selector("#toast:not([hidden])")
        page.wait_for_timeout(300)
        self.assertNotIn("filed as", page.inner_text(".board"))
        self.assertEqual(self.story("section_filed"), [])
        page.unroute("**/api/campaigns/**")
        row.locator("button:text-is('faction')").click()
        self.came(lambda: [f["name"] for f in self.disk("campaigns", "c")["factions"]], ["The March"])
        self.shows(page, "filed as faction", ".board")

    def test_the_last_book_read_comes_first_in_the_row_and_on_the_board(self):
        page = self.atlas()
        self.reads(page, "Old Atlas")
        self.shows(page, "look through Old_Atlas", "#life")
        self.drop(page, "Drowned_Mill.pdf")
        self.reads(page, "Drowned Mill")
        self.shows(page, "look through Drowned_Mill", "#life")
        page.wait_for_selector(".found")
        self.assertEqual(tiles(page)["Chapters"], "3")
        # The board and the row open the same one.
        page.click(GO)
        page.wait_for_selector(".board .adv-rows")
        page.click(".board .adv button:text-is('Leave it')")
        page.click("[data-keep='scr:book:later']")
        self.reads(page, "Old Atlas")
        self.shows(page, "look through Old_Atlas", "#life")

    def test_a_book_that_is_in_already_is_not_the_next(self):
        page = self.atlas(filed=[{"book": "Old_Atlas.pdf", "id": "x", "as": "lore", "ref": None}])
        board(page, "ready")
        self.drop(page, "Drowned_Mill.pdf")
        self.reads(page, "Drowned Mill")
        self.shows(page, "look through Drowned_Mill", "#life")

    def test_the_book_that_was_opened_last_is_the_one_on_the_glass(self):
        page = self.atlas()
        page.click("button[aria-label='Look through Drowned Mill']")            # from the shelf
        page.wait_for_selector(".board .adv-rows")
        self.shows(page, "look through Old_Atlas", "#life")
        page.click(GO)
        page.wait_for_selector(".board .file-row")
        self.assertEqual(page.locator(".adv").count(), 0)
        page.click("button:text-is('Done - clear the bench')")
        page.wait_for_selector(".board .adv-rows")                              # as it was left

    def test_the_book_a_campaign_is_begun_from_comes_before_the_others(self):
        self.shelf["categories"]["settings"] = [self.OLD]
        page = self.main(None)
        page.evaluate("""async () => { const m = await import('/core/books-read.js');
          for (const doc of ['old-atlas', 'drowned-mill']) { m.bookSent(doc, doc); m.bookCame(doc, { status: 200, category: 'settings', document: doc, name: doc }); }
          await (await import('/modes/dm/founding.js')).foundCampaign({ book: { slug: 'old-atlas', name: 'Old_Atlas.pdf' } }); }""")
        page.reload()
        self.reads(page, "Old Atlas")

    def test_a_reading_that_was_cut_off_goes_on(self):
        self.book = {**self.book, "error": "The app was closed while it read.", "say": "The app was closed while it read.", "why": "unfinished"}
        self.shelf["categories"]["adventures"][0]["extractedOk"] = False
        page = self.main({}, place="dm-setup")
        again = []

        def retry(route):
            again.append(route.request.post_data_json["hash"])
            for k in ("error", "why"):
                self.book.pop(k)
            route.fulfill(json=self.book)
        page.route("**/api/shelf/retry", retry)
        page.evaluate("() => localStorage.setItem('toonanvil.booksRead', JSON.stringify([{ id: 'u', name: 'Drowned_Mill.pdf', hash: 'abc' }]))")
        page.goto(f"{self.base}/#dm-screen/main")
        page.reload()
        self.reads(page, "Drowned Mill")
        self.assertEqual(again, ["abc"])

    def test_a_reading_that_failed_says_so(self):
        self.book = {**self.book, "error": "It is locked.", "say": "It is locked with a password.", "why": "locked"}
        page = self.main({}, place="dm-setup")
        page.evaluate("() => localStorage.setItem('toonanvil.booksRead', JSON.stringify([{ id: 'u', name: 'Drowned_Mill.pdf', hash: 'abc' }]))")
        page.goto(f"{self.base}/#dm-screen/main")
        page.reload()
        self.shows(page, "It is locked with a password.", "#toast")

    def test_another_book_that_is_read_does_not_turn_the_page_back(self):
        page = self.main({"sourceSlug": "drowned-mill", "sourceName": "Drowned_Mill.pdf"})
        page.click("[data-keep='scr:look']")
        page.click(".board button[aria-label=\"Look at 1. The Traitor's Yard\"]")
        text = page.locator(".board .adv-read")
        text.wait_for()
        page.add_style_tag(content=".adv-read { max-height: 60px !important; }")
        text.focus()
        text.evaluate("(n) => { n.scrollTop = 40; n.dataset.was = 'here'; }")
        self.now = [{"hash": "x", "name": "Two.pdf", "page": 3, "pages": 12, "job": "read", "upload": "x"}]
        page.evaluate("async () => (await import('/ui/life-row.js')).lookAgain()")
        page.wait_for_selector(".adv-read:not([data-was])")
        page.wait_for_timeout(100)
        self.assertEqual(text.evaluate("(n) => [n.scrollTop, n === document.activeElement]"), [40, True])

    def test_a_text_that_was_just_scrolled_is_drawn_again_where_it_is(self):
        page = self.main({"sourceSlug": "drowned-mill", "sourceName": "Drowned_Mill.pdf"})
        page.click("[data-keep='scr:look']")
        page.click(".board button[aria-label=\"Look at 1. The Traitor's Yard\"]")
        page.locator(".board .adv-read").wait_for()
        page.add_style_tag(content=".adv-read { max-height: 60px !important; }")
        # In one breath: the browser has told nobody of the scroll yet. Then twice, the second
        # before the first was put back. And the last box, which is gone, says that it is at its top.
        got = page.evaluate("""async () => {
          const now = () => document.querySelector('.adv-read'); const out = [];
          const frames = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(r))));
          const again = () => { const was = now(); document.querySelector('.adv-tick input').click(); return now() !== was; };
          for (const [top, times] of [[40, 1], [25, 2], [33, 3]]) {
            now().scrollTop = top;
            const drawn = Array.from({ length: times }, again).every(Boolean);
            await frames();
            out.push([drawn, now().scrollTop]);
          }
          return out; }""")
        self.assertEqual(got, [[True, 40], [True, 25], [True, 33]])
        # Another part begins at its top.
        page.locator(".board button[aria-label^='Look at ']").nth(1).click()
        self.assertEqual(page.locator(".board .adv-read").evaluate("(n) => n.scrollTop"), 0)

    def test_a_book_taken_off_the_shelf_is_offered_no_more(self):
        page = self.main({"sourceSlug": "drowned-mill", "sourceName": "Drowned_Mill.pdf"}, place="dm-deck")
        page.evaluate("async () => { const m = await import('/core/shelf.js'); await m.uploadPdf(new File(['x'], 'Drowned_Mill.pdf'), null, () => {}); }")
        page.route("**/api/shelf/remove", lambda r: (self.shelf["categories"]["adventures"].clear(), r.fulfill(json={"ok": True})))
        gone = page.locator("button[aria-label='Remove Drowned_Mill.pdf']")
        gone.click()
        gone.click()
        self.came(lambda: self.disk("campaigns", "c").get("sourceSlug"), None)
        page.evaluate("() => { location.hash = '#dm-screen/main'; }")
        board(page, "ready")
        self.assertEqual(page.locator("[data-keep='scr:book:waits']").count(), 0)

    def test_a_book_that_is_gone_is_not_counted_as_empty(self):
        self.shelf["categories"]["adventures"] = []
        page = self.main({"sourceSlug": "drowned-mill", "sourceName": "Drowned_Mill.pdf"})
        self.shows(page, "This book is not on the shelf any more", ".board-in")
        self.assertEqual(page.locator(".found").count(), 0)

    def test_a_count_that_failed_is_counted_again(self):
        page = self.main({}, place="dm-setup")
        broken = "**/library/extracted/**"
        page.route(broken, lambda r: r.abort())
        self.keep("campaigns", {**CAMPAIGN, "regions": [], "sourceSlug": "drowned-mill", "sourceName": "Drowned_Mill.pdf"})
        page.evaluate("() => { location.hash = '#dm-screen/main'; }")
        page.wait_for_selector(".board-in [role=alert]")
        page.unroute(broken)
        page.click("[data-keep='scr:book:count']")
        page.wait_for_selector(".board-in .found")

    def test_every_book_that_is_dropped_is_sent(self):
        self.listed = False
        page = self.main({})
        board(page, "ready")
        held = []
        page.route(re.compile(r"/api/shelf$"), lambda r: held.append(r) if r.request.method == "POST" else r.fallback())
        names = [f"Book_{i}.pdf" for i in range(12)]
        self.drop(page, *names)
        self.came(lambda: len(held), 2)                                         # two at a time: the server reads two
        self.shows(page, "11 more books are still to be sent", ".board-in")
        page.unroute(re.compile(r"/api/shelf$"))
        for r in held:
            r.fallback()
        self.came(lambda: sorted(self.sent), sorted(names))


class GetReady(Bell):
    def desk(self, token=None):
        page = self.open("dm-screen", role="dm", token=token)
        page.set_viewport_size({"width": 1366, "height": 768})
        page.wait_for_selector("#life:not([data-waits]) .life-go")
        return page

    def played(self, n):
        with (self.sandbox.data / "events.jsonl").open("a", encoding="utf-8") as f:
            for i in range(n):
                f.write(json.dumps({"id": f"n{i}", "ts": f"2026-01-0{i + 1}T20:00:00Z", "type": "session_start", "cat": "session", "v": 2, "campaignId": "c", "sessionId": f"s-{i}", "payload": {}}) + "\n")

    def test_each_chapter_is_a_bar_and_opens_its_first_open_scene(self):
        page = self.desk()
        board(page, "ready")
        rows = page.locator("[data-chapter]")
        self.assertEqual(rows.count(), 2)
        self.assertIn("9 open", rows.nth(0).inner_text())
        self.assertIn("You play this next", rows.nth(0).inner_text())
        self.assertNotIn("You play this next", rows.nth(1).inner_text())
        self.assertIn("Only the chapter you play next has to be ready", page.inner_text(".board-ready"))
        # Told apart without colour: another picture for each, and a legend in words.
        looks = page.evaluate("() => [...document.querySelectorAll('.ready-swatch')].map((x) => { const s = getComputedStyle(x); return s.backgroundImage.slice(0, 12) + s.borderStyle; })")
        self.assertEqual(len(set(looks)), 4, looks)
        self.assertEqual([x.strip() for x in page.locator(".ready-key li").all_inner_texts()], ["from the book", "yours", "filled by the app", "open"])
        page.click("[data-keep='scr:run']")
        self.assertEqual(page.locator(".board").count(), 0, "Run is for playing")
        page.click(STEP.format("Get ready"))
        board(page, "ready")
        page.click("[data-chapter='ch2']")
        self.came(lambda: self.disk("campaigns", "c")["screen"]["scene"], "ch2")
        # It is on the disk a moment before the page goes there.
        self.until(page, "() => { const at = document.querySelector('.scr-body')?.getAttribute('aria-label'); return at && at !== 'Main'; }")
        self.assertEqual(page.get_attribute("[data-keep='scr:setup']", "aria-pressed"), "true", "Run hides what is open")
        self.assertEqual(page.crashed, [])

    def test_the_numbers_go_with_what_is_filled(self):
        page = self.desk()
        page.click("[data-keep='scr:ready:fill']")
        self.until(page, "() => /Ready$/.test(document.querySelector('[data-chapter]').innerText.trim())")
        self.assertIn("9 filled by the app", page.inner_text("[data-chapter='ch1']"))
        self.assertEqual(page.locator("[data-chapter='ch1'] .is-open").count(), 0)
        self.assertGreater(page.locator("[data-chapter='ch1'] .is-app").count(), 0)

    def test_the_four_things_of_the_table(self):
        page = self.desk()
        rows = page.locator(".ready-table .check-row")
        self.assertEqual(rows.count(), 4)
        self.assertIn("By the book", rows.nth(0).inner_text())
        page.click("[data-keep='scr:ready:host']")
        page.wait_for_selector(".ready-door .big-code")
        self.assertEqual(page.get_attribute(".scr-body", "aria-label"), "Main")
        self.assertIn("Nobody has joined yet", rows.nth(1).inner_text())
        self.post("/api/table/join", {"code": page.inner_text(".ready-door .big-code"), "name": "Kim"})
        self.shows(page, "1 player has joined: Kim.", ".ready-table")
        self.assertIn("Kim has none yet", rows.nth(2).inner_text())
        page.click("[data-keep='scr:ready:day']")
        page.fill("[data-keep='next:date']", "2099-05-01")
        page.fill("[data-keep='next:place']", "At Kim's")
        page.click("button:text-is('Ask who comes')")
        self.came(lambda: (self.disk("campaigns", "c").get("nextSession") or {}).get("place"), "At Kim's")
        self.shows(page, "At Kim's", ".ready-table")
        self.assertEqual(page.crashed, [])

    def test_the_day_is_set_for_the_campaign_it_was_begun_in(self):
        self.keep("campaigns", {**CAMPAIGN, "id": "d", "name": "Second Tale", "active": False})
        page = self.desk()
        page.click("[data-keep='scr:ready:day']")
        page.fill("[data-keep='next:place']", "At Kim's")
        page.click(".life-camp")
        page.click(".life-list button:text-is('Second Tale')")
        self.until(page, "() => document.querySelector('.life-camp').textContent === 'Second Tale'")
        page.wait_for_selector("[data-keep='scr:ready:day']")
        self.assertEqual(page.locator("[data-keep='next:place']").count(), 0)

    def test_a_played_campaign_keeps_its_main_and_the_boards_are_in_the_row(self):
        self.played(2)
        self.host()
        page = self.desk(token=self.dm)
        self.assertEqual(page.locator(".board").count(), 0)
        self.assertTrue(page.locator(".scr-tiles").first.is_visible())
        page.click(STEP.format("Get ready"))
        board(page, "ready")
        page.click(STEP.format("Bring in"))
        board(page, "in")
        page.click(STEP.format("Play"))
        page.wait_for_selector(".board", state="detached")
        for width in (1100, 1000, 800):                                         # a small window has the way too
            page.set_viewport_size({"width": width, "height": 768})
            for name, which in (("Get ready", "ready"), ("Bring in", "in")):
                page.click(STEP.format(name), timeout=5000)
                board(page, which)
            got = page.evaluate("() => { const r = document.querySelector('#life'); return [r.scrollWidth - r.clientWidth, document.documentElement.scrollWidth - innerWidth]; }")
            self.assertLessEqual(max(got), 0, width)
        self.assertEqual(page.crashed, [])

    def test_four_chapters_fit_a_small_laptop(self):
        for i in (3, 4):
            self.keep("pages", a_page(f"ch{i}", f"The Long Way to Number {i}", i * 20, {"text": "Mud and reeds."}))
        page = self.desk()

        def on_the_wifi(route):
            got = route.fetch()
            route.fulfill(response=got, json={**got.json(), "lanHint": True, "addresses": ["http://192.168.100.100:8777"]})
        page.route(re.compile(r"/api/table(\?.*)?$"), on_the_wifi)
        page.click("[data-keep='scr:ready:host']")
        page.wait_for_selector(".ready-door .qr svg")                              # the board at its tallest
        self.assertIn("/?code=", page.input_value(".ready-door .join-link"))
        self.assertEqual(page.locator("[data-chapter]").count(), 4)
        # The line about a book that waits stands over it as well.
        page.evaluate("async () => { const m = await import('/core/books-read.js'); m.bookSent('u', 'x'); m.bookCame('u', { status: 200, category: 'adventures', document: 'mill', name: 'Drowned_Mill.pdf' }); }")
        page.wait_for_selector("[data-keep='scr:book:waits']")
        for size in ((1366, 768), (1920, 1080), (390, 844)):
            page.set_viewport_size({"width": size[0], "height": size[1]})
            page.evaluate("() => scrollTo(0, 0)")
            page.wait_for_timeout(200)
            bottom, wide = page.evaluate("() => [document.querySelector('.board').getBoundingClientRect().bottom, document.documentElement.scrollWidth - innerWidth]")
            self.assertLessEqual(wide, 0, size)
            if size[0] > 1000:
                self.assertLessEqual(bottom, size[1], size)

    def test_a_player_gets_neither_board(self):
        dm = self.open_table()
        kim = self.join(dm["code"], "Kim")
        asked = []
        page = self.page(role="player", token=kim["token"])
        page.on("request", lambda r: asked.append(r.url))
        page.goto(f"{self.base}/#dm-screen/main")
        page.wait_for_selector("main [data-rendered] button:visible")
        page.wait_for_timeout(500)
        self.assertEqual(page.locator(".board").count(), 0)
        self.assertEqual([u for u in asked if re.search(r"(bring-in|get-ready|bench)\.js", u)], [])
