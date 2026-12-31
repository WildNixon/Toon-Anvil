"""What somebody types is theirs until it is saved: another screen's words, a
way out of the screen, or an entry removed elsewhere never takes it, and a
field that was only entered never puts old words over newer ones."""
from __future__ import annotations

import tests.test_book as book
import tests.test_words as words
from tests.test_book import VEX, WORLD
from tests.test_map import a_map, data_url, pin, png
from tests.test_words import SILENT, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

PAGES = [{"id": f"pg-{name.lower()}", "campaignId": "c", "kind": "lore", "name": name, "shown": False,
          "parts": [{"id": "p1", "text": text, "who": "dm"}]} for name, text in (("Tide", "ORIGINAL"), ("Bell", "BELLTEXT"))]
TIDE = ("pages", "pg-tide")
TABLET = {"X-Toon-Client": "tablet"}
BOTH = "Both wordings are kept."


class Typed(Screens):
    desk, deaf, read, camp = book.Book.desk, book.Book.deaf, book.Book.read, book.Book.camp

    def setUp(self):
        super().setUp()
        self.keep("campaigns", {**WORLD, "lore": [], "mapId": "map-c"})
        for page in PAGES:
            self.keep("pages", page)
        self.keep("npcs", VEX)
        self.keep("maps", a_map(image=data_url(png(300, 200)), w=300, h=200, pins=[pin("Keep", note="OLDNOTE")]))

    def lore(self):
        return self.disk(*TIDE)["parts"][0]["text"]

    def tablet(self, page, change, kind="campaigns", rid="c"):
        """Another screen of the DM's changes a record, and this one hears it."""
        rec = self.disk(kind, rid)
        change(rec)
        self.assertEqual(self.put(f"/api/{kind}/{rid}", rec, headers=TABLET).status, 200)
        if page:
            self.heard_all(page)

    def gone(self, page, kind, rid):
        self.assertEqual(self.delete(f"/api/{kind}/{rid}", headers=TABLET).status, 200)
        self.heard_all(page)

    def field(self, page, label):
        return page.get_by_label(label, exact=True).first

    def pin(self, page):
        page.locator(".map-pin").first.click()
        return self.field(page, "Your note")

    def agenda(self, page):
        fold = page.locator("summary", has_text="Agenda").first
        fold.wait_for()
        if not self.field(page, "The Veil agenda").is_visible():     # what was open is open on the way back
            fold.click()
        return self.field(page, "The Veil agenda")

    def away(self, page, mode):
        page.evaluate("(m) => { location.hash = m; }", mode)
        page.wait_for_selector(f"main [data-rendered='{mode}'] button:visible")

    # ---- 1: only entered ----

    def test_a_field_only_entered_takes_the_newer_words(self):
        def lore(p):
            p["parts"][0]["text"] = "FROM THE TABLET"

        def note(m):
            m["pins"][0]["note"] = "FROM THE TABLET"
        page = self.desk()
        self.read(page, "Tide")
        self.field(page, "Text").focus()
        self.tablet(page, lore, *TIDE)
        self.assertEqual(self.field(page, "Text").input_value(), "FROM THE TABLET")
        self.assertEqual(page.evaluate("() => document.activeElement.value"), "FROM THE TABLET", "it keeps the focus")
        page.keyboard.press("Tab")
        page.wait_for_timeout(400)
        self.assertEqual(self.lore(), "FROM THE TABLET")
        self.away(page, "dm-deck")
        self.pin(page).focus()
        self.tablet(page, note, "maps", "map-c")
        self.assertEqual(self.field(page, "Your note").input_value(), "FROM THE TABLET")
        page.keyboard.press("Tab")
        page.wait_for_timeout(400)
        self.assertEqual(self.disk("maps", "map-c")["pins"][0]["note"], "FROM THE TABLET")

    def test_words_typed_and_taken_back_do_not_undo_the_newer_ones(self):
        page = self.desk()
        self.read(page, "Tide")
        self.field(page, "Text").fill("ORIGINAL and")
        self.tablet(page, lambda p: p["parts"][0].update(text="FROM THE TABLET"), *TIDE)
        self.field(page, "Text").fill("ORIGINAL")
        page.keyboard.press("Tab")
        page.wait_for_timeout(400)
        self.assertEqual((self.lore(), self.field(page, "Text").input_value()), ("FROM THE TABLET",) * 2)

    # ---- 2: every way out ----

    def test_every_way_out_of_the_book_saves(self):
        for how in ("back", "hash", "reload"):
            with self.subTest(how):
                page = self.desk("dm-story")
                self.away(page, "dm-book")
                self.read(page, "Tide")
                self.field(page, "Text").fill(f"typed, then {how}")
                if how == "back":
                    page.go_back()
                    page.go_back()
                    page.wait_for_selector("main [data-rendered='dm-story'] button:visible")
                elif how == "hash":
                    self.away(page, "dm-deck")
                else:
                    page.reload()
                self.came(self.lore, f"typed, then {how}")
                self.assertEqual(page.crashed, [])

    def test_back_closes_the_entry_and_then_the_book(self):
        page = self.desk("dm-story", wide=False)
        self.away(page, "dm-book")
        self.read(page, "Tide")
        self.field(page, "Text").fill("typed on a phone")
        page.go_back()
        self.until(page, "() => !document.querySelector('.book.is-open')")
        self.assertTrue(page.locator(".book-list").is_visible())
        self.came(self.lore, "typed on a phone")
        page.go_forward()
        self.until(page, "() => document.querySelector('.book.is-open .book-pane h3')?.textContent === 'Tide'")
        # One entry after another, or the button on the page: still one step.
        page.set_viewport_size({"width": 1280, "height": 900})
        self.read(page, "Bell")
        self.press(page, "Remove this page")
        self.until(page, "() => !document.querySelector('.book.is-open') && !history.state?.entry")
        page.go_back()
        page.wait_for_selector("main [data-rendered='dm-story'] button:visible")

    def test_the_browser_asks_only_while_something_is_unsaved(self):
        page = self.desk()
        asked = []
        page.on("dialog", lambda d: asked.append(d.type))   # answered in _harness
        self.read(page, "Tide")
        self.field(page, "Text").click()
        page.keyboard.type("Saved. ")
        page.keyboard.press("Tab")
        self.came(lambda: "Saved. " in self.lore(), True)
        self.until(page, "async () => !(await import('/core/store.js')).drafts.size")
        page.reload()
        page.wait_for_selector(".book-pane h3")
        self.assertEqual(asked, [])
        self.cut(page)
        self.field(page, "Text").click()
        page.keyboard.type("Not saved. ")
        page.keyboard.press("Tab")
        self.until(page, "() => document.querySelector('.book-pane .book-waits:not([hidden])')")
        page.reload()
        self.assertEqual(asked, ["beforeunload"])

    def test_the_deck_saves_and_waits_too(self):
        page = self.desk("dm-deck")
        self.agenda(page).fill("Take the bridge")
        self.away(page, "dm-story")
        self.came(lambda: self.camp()["factions"][0]["agenda"], "Take the bridge")
        self.away(page, "dm-deck")
        self.pin(page).fill("Under the mud")
        self.away(page, "dm-story")
        self.came(lambda: self.disk("maps", "map-c")["pins"][0]["note"], "Under the mud")
        # Not saved: it is in its field again on the way back.
        self.away(page, "dm-deck")
        self.agenda(page).fill("Burn the bridge")
        self.cut(page)
        self.away(page, "dm-story")
        self.told(page, SILENT)
        self.mend(page)
        self.away(page, "dm-deck")
        self.assertEqual(self.agenda(page).input_value(), "Burn the bridge")
        self.away(page, "dm-story")
        self.came(lambda: self.camp()["factions"][0]["agenda"], "Burn the bridge")

    def test_a_form_left_half_written_is_there_on_the_way_back(self):
        page = self.open("chronicle")
        page.click(".s-write")                                   # on a phone it is written in a sheet
        page.fill("[data-keep^='chronicle:journal']", "Nobody else may know")
        page.click(".action-sheet button:text-is('Only me')")
        self.press(page, "Back", ".action-sheet")
        self.away(page, "rp")
        self.press(page, "Made a promise")
        page.locator(".beat-form input").first.fill("Bring the bell home")
        self.press(page, "Back", ".action-sheet")
        self.away(page, "chronicle")
        page.click(".s-write")
        self.assertEqual(page.input_value("[data-keep^='chronicle:journal']"), "Nobody else may know")
        self.assertEqual(page.locator(".action-sheet [aria-pressed='true']").all_inner_texts(), ["Only me"], "and still for nobody else")
        self.press(page, "Back", ".action-sheet")
        self.away(page, "rp")
        self.press(page, "Made a promise")
        self.assertEqual(page.locator(".beat-form input").first.input_value(), "Bring the bell home")
        self.assertEqual(self.story("journal"), [])

    # ---- 3: two screens, one text ----

    def test_two_wordings_of_one_text_are_both_kept(self):
        def both(name, label, change, now, kind="campaigns", rid="c", heard=True):
            page = self.desk()
            if not heard:
                self.deaf(page)
            self.read(page, name)
            self.field(page, label).fill("Laptop words")
            self.tablet(page if heard else None, change, kind, rid)
            self.assertEqual(self.field(page, label).input_value(), "Laptop words")
            page.keyboard.press("Tab")
            self.told(page, BOTH)
            text = now()
            self.assertTrue("Laptop words" in text and "Tablet words" in text, text)
            self.assertEqual(self.field(page, label).input_value(), text)
            # And it is one text from now on.
            page.evaluate("() => { window.said.length = 0; }")
            self.field(page, label).fill("One wording")
            page.keyboard.press("Tab")
            self.came(now, "One wording")
            self.assertEqual(page.evaluate("() => window.said"), [])
        for heard in (True, False):
            for name, label, change, now, *where in (
                    ("Tide", "Text", lambda p: p["parts"][0].update(text="Tablet words"), self.lore, *TIDE),
                    ("Salt March", "Note", lambda c: c["regions"][0].update(note="Tablet words"),
                     lambda: self.camp()["regions"][0]["note"]),
                    ("The Veil", "Agenda", lambda c: c["factions"][0].update(agenda="Tablet words"),
                     lambda: self.camp()["factions"][0]["agenda"]),
                    ("Baron Vex", "Wants", lambda n: n.update(want="Tablet words"),
                     lambda: self.disk("npcs", "npc-vex")["want"], "npcs", "npc-vex")):
                with self.subTest(label, heard=heard):
                    both(name, label, change, now, *where, heard=heard)

    def test_two_wordings_on_the_deck_are_both_kept(self):
        page = self.desk("dm-deck")
        self.agenda(page).fill("Laptop words")
        self.tablet(page, lambda c: c["factions"][0].update(agenda="Tablet words"))
        page.keyboard.press("Tab")
        self.told(page, BOTH)
        self.came(lambda: sorted(w in self.camp()["factions"][0]["agenda"] for w in ("Laptop words", "Tablet words")), [True, True])
        for heard in (True, False):
            with self.subTest("pin", heard=heard):
                page = self.desk("dm-deck")
                if not heard:
                    self.deaf(page)
                self.pin(page).fill(f"Laptop {heard}")
                self.tablet(page if heard else None, lambda m: m["pins"][0].update(note=f"Tablet {heard}"), "maps", "map-c")
                page.keyboard.press("Tab")
                self.told(page, BOTH)
                note = self.disk("maps", "map-c")["pins"][0]["note"]
                self.assertTrue(f"Laptop {heard}" in note and f"Tablet {heard}" in note, note)

    def test_the_field_says_both_when_the_map_is_read_again_meanwhile(self):
        """On a slow line the newer map came while the words were being saved. Both were kept, and nobody was told."""
        for wait in (300, 330, 360, 390):
            with self.subTest(wait=wait):
                self.keep("maps", {**self.disk("maps", "map-c"), "pins": [{**self.disk("maps", "map-c")["pins"][0], "note": "OLDNOTE"}]})
                page = self.desk("dm-deck")
                page.evaluate("""(ms) => { const f = window.fetch; window.fetch = async (u, o) => { const r = await f(u, o);
                  if ((!o?.method || o.method === 'GET') && String(u.url || u).includes('api/maps')) await new Promise((ok) => setTimeout(ok, ms)); return r; }; }""", wait)
                self.pin(page).fill("Laptop words")
                self.tablet(page, lambda m: m["pins"][0].update(note="Tablet words"), "maps", "map-c")
                page.keyboard.press("Tab")
                self.told(page, BOTH)
                note = self.disk("maps", "map-c")["pins"][0]["note"]
                self.assertTrue("Laptop words" in note and "Tablet words" in note, note)
                self.until(page, "(w) => [...document.querySelectorAll('textarea')].some((n) => n.value === w)", note)
                # And it is one text from now on.
                self.field(page, "Your note").fill("One wording")
                page.keyboard.press("Tab")
                self.came(lambda: self.disk("maps", "map-c")["pins"][0]["note"], "One wording")
                self.assertEqual(page.crashed, [])
                page.close()

    # ---- 4: removed elsewhere ----

    def test_an_entry_removed_elsewhere_leaves_the_words(self):
        page = self.desk()
        self.read(page, "Tide")
        self.field(page, "Text").fill("A long page typed he")
        self.gone(page, *TIDE)
        self.shows(page, "This was removed on another screen while you were writing.", ".book-pane")
        page.keyboard.type("re")                              # the hands never stopped
        self.assertEqual(self.field(page, "Text").input_value(), "A long page typed here")
        # Another entry is read meanwhile: the list says where the words are.
        self.read(page, "Bell")
        self.shows(page, "Tide was removed on another screen. What you typed is still here.", ".book-list")
        self.press(page, "Read it")
        self.assertEqual(self.field(page, "Text").input_value(), "A long page typed here")
        self.press(page, "Add it again")
        self.came(lambda: (self.sandbox.data / "pages" / "pg-tide.json").exists(), True)
        self.assertEqual(self.disk(*TIDE)["parts"], [{"id": "p1", "text": "A long page typed here", "who": "dm"}])
        self.shows(page, "Remove this page", ".book-pane")
        self.assertEqual(page.locator(".book-notice", has_text="What you typed").count(), 0)

    def test_a_part_removed_elsewhere_leaves_the_words(self):
        """The page is still there, and only the part somebody writes in is not."""
        self.keep("pages", {**PAGES[0], "parts": [{"id": "p0", "text": "First", "who": "party"},
                                                  {"id": "p1", "text": "ORIGINAL", "who": "party"}]})
        page = self.desk()
        self.read(page, "Tide")
        self.field(page, "Part 2").fill("Half a senten")
        self.tablet(page, lambda p: p["parts"].pop(1), *TIDE)
        page.keyboard.type("ce")
        self.assertEqual(self.field(page, "Part 2").input_value(), "Half a sentence")
        page.keyboard.press("Tab")
        # It comes back as the DM's own: whom it was for went with the part.
        self.came(lambda: self.disk(*TIDE)["parts"], [{"id": "p0", "text": "First", "who": "party"},
                                                      {"id": "p1", "text": "Half a sentence", "who": "dm"}])

    def test_a_person_removed_before_the_news_came_keeps_the_words(self):
        page = self.deaf(self.desk())
        self.read(page, "Baron Vex")
        self.field(page, "Note").fill("He limps")
        (self.sandbox.data / "npcs" / "npc-vex.json").unlink()
        page.keyboard.press("Tab")
        self.shows(page, "This was removed on another screen", ".book-pane")
        self.assertFalse((self.sandbox.data / "npcs" / "npc-vex.json").exists())
        self.press(page, "Add it again")
        self.came(lambda: (self.sandbox.data / "npcs" / "npc-vex.json").exists(), True)
        self.assertEqual({k: v for k, v in self.disk("npcs", "npc-vex").items() if k in ("name", "want", "notes")},
                         {"name": "Baron Vex", "want": "WANTTEXT", "notes": ["He limps", "Second note"]})

    def test_words_nobody_wants_can_go(self):
        page = self.desk()
        self.read(page, "Tide")
        self.field(page, "Text").fill("Never mind")
        self.gone(page, *TIDE)
        self.press(page, "Throw it away")
        self.until(page, "() => !document.querySelector('.book.is-open')")
        self.assertNotIn("What you typed", page.inner_text(".book-list"))
        self.assertEqual(page.evaluate("async () => (await import('/core/store.js')).drafts.size"), 0)


del Screens          # so that nothing of test_words runs twice
