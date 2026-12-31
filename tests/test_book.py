"""The World book in a browser: everything the DM wrote down can be read,
found, changed and removed, nothing typed is lost, and what each text says
about who can read it is what the server does."""
from __future__ import annotations

import json
import time

import tests.test_words as words
from tests.test_words import CAMPAIGN, SILENT, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

LONG = "The tide keeps its own ledger. " * 40            # 1,240 letters
WORLD = {**CAMPAIGN,
         "regions": [{"id": "r1", "name": "Salt March", "terrain": "swamp", "priceMod": 1, "note": "REGIONNOTE"},
                     {"id": "r2", "name": "High Fell", "terrain": "mountain", "priceMod": 1, "note": ""}],
         "factions": [{"id": "f1", "name": "The Veil", "standing": 2, "agenda": "AGENDATEXT",
                       "public": False, "colour": "#105810"}],
         # As 3.0.0 kept them: no ids, and two that are the same.
         "lore": [{"title": "LORETITLE", "text": "LOREBODY", "source": "ingest"},
                  {"title": "Twin", "text": "Same", "source": "ingest"},
                  {"title": "Twin", "text": "Same", "source": "ingest"}]}
VEX = {"id": "npc-vex", "name": "Baron Vex", "disposition": 0, "where": "WHERETEXT",
       "want": "WANTTEXT", "notes": ["NPCNOTE", "Second note"]}


class Book(Screens):
    def setUp(self):
        super().setUp()
        self.keep("campaigns", WORLD)
        self.keep("npcs", VEX)

    def desk(self, mode="dm-book", wide=True, **kw):
        page = self.open(mode, role="dm", **kw)
        if wide:
            page.set_viewport_size({"width": 1280, "height": 900})
        return page

    def deaf(self, page):
        """No news from anybody else reaches this screen."""
        page.route("**/api/changes**", lambda r: r.abort())
        page.route("**/api/stream**", lambda r: r.abort())
        page.evaluate("async () => (await import('/core/live.js')).stop()")
        return page

    def read(self, page, name):
        page.click(f".book-row:has(strong:text-is({json.dumps(name)})) >> nth=0")
        self.until(page, "(n) => document.querySelector('.book-pane h3')?.textContent === n", name)

    def write(self, page, label, text):
        page.get_by_label(label, exact=True).first.fill(text)
        page.keyboard.press("Tab")

    def camp(self):
        return self.disk("campaigns", "c")

    def written(self):
        """The pages on disk, by name and then by their text."""
        found = [json.loads(p.read_text(encoding="utf-8")) for p in (self.sandbox.data / "pages").glob("*.json")]
        return sorted(found, key=lambda p: (p["name"], p["parts"][0]["text"]))

    # ---- the plan's "done when" ----

    def test_all_seven_texts_are_found_and_changed(self):
        page = self.desk()
        self.shows(page, "Pages 3", ".book-list")
        for find, name, label, now in (
                ("regionnote", "Salt March", "Note", lambda: self.camp()["regions"][0]["note"]),
                ("agendatext", "The Veil", "Agenda", lambda: self.camp()["factions"][0]["agenda"]),
                ("loretitle", "LORETITLE", "Name", lambda: self.written()[0]["name"]),
                ("lorebody", "LORETITLE changed", "Text", lambda: self.written()[0]["parts"][0]["text"]),
                ("npcnote", "Baron Vex", "Note", lambda: self.disk("npcs", "npc-vex")["notes"][0]),
                ("wanttext", "Baron Vex", "Wants", lambda: self.disk("npcs", "npc-vex")["want"]),
                ("wheretext", "Baron Vex", "Where", lambda: self.disk("npcs", "npc-vex")["where"])):
            with self.subTest(find):
                page.fill("[data-keep='book-search']", find)
                self.assertEqual(page.locator(".book-row").count(), 1)
                self.read(page, name)
                field = page.get_by_label(label, exact=True).first
                was = field.input_value()
                self.assertEqual(was.lower().replace(" changed", ""), find)
                self.write(page, label, was + " changed")
                self.came(now, was + " changed")
        # Nothing else moved: the lore is all there, each entry a page.
        lore = self.written()
        self.assertEqual([(e["name"], e["parts"][0]["text"], e["source"]) for e in lore],
                         [("LORETITLE changed", "LOREBODY changed", "ingest"), ("Twin", "Same", "ingest"),
                          ("Twin", "Same", "ingest")])
        self.assertEqual(len({e["id"] for e in lore}), 3)
        self.assertEqual(self.disk("npcs", "npc-vex")["notes"], ["NPCNOTE changed", "Second note"])
        self.assertEqual(page.crashed, [])

    def test_every_text_says_truly_who_can_read_it(self):
        self.keep("campaigns", {**WORLD, "factions": [
            {"id": "f1", "name": "FACTIONONE", "standing": 2, "agenda": "AGENDAONE", "public": False},
            {"id": "f2", "name": "FACTIONTWO", "standing": 3, "agenda": "AGENDATWO", "public": True}]})
        self.host()
        kim = self.seat("Kim", "kim")
        sent = json.dumps([self.get(f"/api/{k}", token=kim).body for k in ("campaigns", "npcs")])
        page = self.desk(token=self.dm)
        checked = 0
        for name in ("Baron Vex", "Salt March", "FACTIONONE", "FACTIONTWO", "LORETITLE"):
            self.read(page, name)
            said = page.evaluate("""() => [...document.querySelectorAll('.book-pane .book-field')].map((f) =>
              [f.querySelector('input, textarea, select').value, f.querySelector('.book-readers').innerText])""")
            for text, readers in said:
                if len(text) < 5:
                    continue                                  # a number, or nothing yet
                with self.subTest(name, text=text):
                    self.assertEqual(readers, "Players can see this" if text in sent else "Only you can see this")
                    checked += 1
        self.assertGreater(checked, 10)

    # ---- nothing typed is lost ----

    def test_a_save_that_failed_waits_while_another_entry_is_read(self):
        page = self.desk()
        self.read(page, "Salt March")
        self.cut(page)
        self.write(page, "Note", "The bell is under the mud")
        self.told(page, SILENT)
        self.shows(page, "Not saved yet.", ".book-pane")
        self.read(page, "The Veil")
        self.assertNotIn("Not saved yet.", page.inner_text(".book-pane"))
        self.read(page, "Salt March")
        self.assertEqual(page.get_by_label("Note", exact=True).input_value(), "The bell is under the mud")
        self.assertEqual(self.camp()["regions"][0]["note"], "REGIONNOTE")
        # Leaving it tried once more, and that has failed too.
        self.shows(page, "Not saved yet.", ".book-pane")
        self.mend(page)
        page.click("button:text-is('Save again'):visible")
        self.came(lambda: self.camp()["regions"][0]["note"], "The bell is under the mud")
        self.until(page, "() => document.querySelector('.book-pane .book-waits:not([hidden])') === null")
        # A new note and a new name too.
        self.read(page, "Baron Vex")
        self.cut(page)
        self.write(page, "New note", "Owes the ferryman")
        self.told(page, SILENT)
        self.assertEqual(page.get_by_label("New note").input_value(), "Owes the ferryman")
        self.mend(page)
        self.press(page, "Add note")
        self.came(lambda: self.disk("npcs", "npc-vex")["notes"], ["NPCNOTE", "Second note", "Owes the ferryman"])
        self.assertEqual(page.get_by_label("New note").input_value(), "")

    def test_news_does_not_take_the_words_from_the_field(self):
        page = self.desk()
        self.read(page, "Baron Vex")
        page.get_by_label("Note", exact=True).nth(1).fill("Half a tho")
        self.put("/api/campaigns/c", {**WORLD, "day": 40, "name": "The New Bell"})
        self.shows(page, "The New Bell", ".book-list")
        vex = {**self.disk("npcs", "npc-vex"), "notes": ["Second note"], "where": "Gone to sea"}
        self.put("/api/npcs/npc-vex", vex)                    # and the note above it is removed
        self.until(page, "() => [...document.querySelectorAll('.book-pane input')].some((i) => i.value === 'Gone to sea')")
        page.keyboard.type("ught")
        page.keyboard.press("Tab")
        self.came(lambda: self.disk("npcs", "npc-vex")["notes"], ["Half a thought"])

    def test_two_screens_keep_both_changes(self):
        one, two = self.desk(), self.desk()
        for page in (one, two):
            self.shows(page, "Pages 3", ".book-list")
            self.deaf(page)
        for page, title, name, label in ((one, "LORETITLE", "Baron Vex", "Where"), (two, "Twin", "Baron Vex", "Wants")):
            self.read(page, title)
            self.write(page, "Text", f"By {title}")
            self.read(page, name)
            self.write(page, label, f"By {label}")
        self.came(lambda: (self.disk("npcs", "npc-vex")["where"], self.disk("npcs", "npc-vex")["want"]),
                  ("By Where", "By Wants"))
        self.came(lambda: [e["parts"][0]["text"] for e in self.written()], ["By LORETITLE", "By Twin", "Same"])
        # The same note, changed on both: neither wording is thrown away.
        for page, text in ((one, "From the laptop"), (two, "From the tablet")):
            self.write(page, "Note", text)
            self.came(lambda t=text: t in self.disk("npcs", "npc-vex")["notes"], True)
        self.assertEqual(self.disk("npcs", "npc-vex")["notes"], ["From the laptop", "Second note", "From the tablet"])

    def test_a_note_changed_twice_is_one_note(self):
        page = self.desk()
        self.read(page, "Baron Vex")
        for text in ("Once", "Twice"):
            self.write(page, "Note", text)
            self.came(lambda t=text: self.disk("npcs", "npc-vex")["notes"], [text, "Second note"])
        page.locator("button[aria-label^='Remove the note']").first.click()
        self.came(lambda: self.disk("npcs", "npc-vex")["notes"], ["Second note"])

    def test_a_note_is_removed_while_its_change_is_on_its_way(self):
        page = self.desk()
        self.read(page, "Baron Vex")
        # The server has it, and this screen has not heard so yet.
        page.evaluate("""() => { const plain = window.fetch; window.fetch = async (...a) => {
          const got = await plain(...a); if (a[1]?.method === 'PUT') await new Promise((ok) => setTimeout(ok, 700)); return got; }; }""")
        page.get_by_label("Note", exact=True).first.fill("Changed just now")
        page.locator("button[aria-label^='Remove the note']").first.click()
        self.came(lambda: self.disk("npcs", "npc-vex")["notes"], ["Second note"])
        self.until(page, "() => document.querySelectorAll(\"button[aria-label^='Remove the note']\").length === 1")
        self.assertEqual(page.crashed, [])

    # ---- adding, hiding, removing ----

    def test_each_kind_is_added_and_removed(self):
        page = self.desk()
        asked = []
        page.on("dialog", lambda d: asked.append(d.message))
        page.click("summary:text-is('Add to the book')")
        for kind, name in (("people", "Ilse"), ("places", "The Weir"), ("factions", "The Ledger"), ("lore", "The Flood")):
            page.select_option("[aria-label='What to add']", kind)
            page.fill("[aria-label='Name of the new entry']", name)
            self.press(page, "Add")
            self.until(page, "(n) => document.querySelector('.book-pane h3')?.textContent === n", name)
        made = [json.loads(p.read_text(encoding="utf-8")) for p in (self.sandbox.data / "npcs").glob("*.json")]
        self.assertEqual([(p["name"], p["shown"], p["campaignId"]) for p in made if p["name"] == "Ilse"], [("Ilse", False, "c")])
        now = self.camp()
        self.assertEqual((now["regions"][-1]["name"], now["factions"][-1]["name"], now["factions"][-1]["public"],
                          len(now["lore"])), ("The Weir", "The Ledger", False, 0))
        self.assertEqual([(p["name"], p["kind"], p["shown"]) for p in self.written()],
                         [("LORETITLE", "lore", False), ("The Flood", "lore", False), ("Twin", "lore", False), ("Twin", "lore", False)])
        for name, what in (("Ilse", "person"), ("Salt March", "region"), ("The Veil", "faction"), ("LORETITLE", "page")):
            self.read(page, name)
            self.press(page, f"Remove this {what}")
            self.told(page, f"{name} is removed")
            self.assertIn(f"Remove {name}?", asked[-1])
        self.assertTrue(any("The party is here now and will be in High Fell." in a for a in asked), asked)
        now = self.camp()
        self.assertEqual((now["currentRegionId"], [r["name"] for r in now["regions"]], [f["name"] for f in now["factions"]],
                          [p["name"] for p in self.written()]),
                         ("r2", ["High Fell", "The Weir"], ["The Ledger"], ["The Flood", "Twin", "Twin"]))
        self.assertEqual(len(list((self.sandbox.data / "npcs").glob("*.json"))), 1)

    def test_older_people_are_hidden_or_left_as_the_dm_says(self):
        self.keep("npcs", {"id": "npc-old", "name": "Old Tom", "disposition": 0})
        self.keep("npcs", {"id": "npc-met", "name": "Met", "disposition": 0, "shown": True})
        self.keep("npcs", {"id": "npc-far", "name": "Elsewhere", "disposition": 0, "campaignId": "other"})
        # Theirs is a campaign that is still here: one that is gone would leave them with everybody.
        self.keep("campaigns", {"id": "other", "name": "Other", "regions": [], "factions": []})
        page = self.desk()
        self.shows(page, "Players can see 2 people saved earlier.", ".book-list")
        self.shows(page, "Players can see 3 of 3 people", ".book-list")
        self.assertNotIn("Elsewhere", page.inner_text(".book-list"))
        self.press(page, "Hide them all")
        self.shows(page, "Players can see 1 of 3 people", ".book-list")
        self.assertEqual([self.disk("npcs", i).get("shown") for i in ("npc-old", "npc-vex", "npc-met", "npc-far")],
                         [False, False, True, None])
        # Another notice may stand for a moment: lore from before becoming pages.
        self.assertEqual(page.locator(".book-notice", has_text="saved earlier").count(), 0)
        self.read(page, "Baron Vex")
        self.press(page, "Players can see this person")
        self.came(lambda: self.disk("npcs", "npc-vex")["shown"], True)
        self.shows(page, "Players can see 2 of 3 people", ".book-list")
        self.keep("npcs", {"id": "npc-old", "name": "Old Tom", "disposition": 0})
        page = self.desk()
        self.press(page, "Leave as they are")
        self.until(page, "() => !document.querySelector('.book-notice:not([data-whose-people])')")
        self.assertNotIn("shown", self.disk("npcs", "npc-old"))
        page = self.desk()
        self.assertEqual(page.locator(".book-notice:not([data-whose-people])").count(), 0)

    def test_a_standing_is_in_the_story_too(self):
        page = self.desk()
        self.read(page, "The Veil")
        self.shows(page, "Friendly (+2)", ".book-pane .book-step")
        self.write(page, "Standing, from -10 to 10", "-4")
        self.shows(page, "Unfriendly (-4)", ".book-pane .book-step")
        self.shows(page, "Unfriendly (-4)", ".book-row[aria-current]")
        self.came(lambda: [e["payload"]["value"] for e in self.story("faction_standing")], [-4])
        self.assertEqual(self.camp()["factions"][0]["standing"], -4)
        # A person has words of their own for it, on their own screen.
        self.read(page, "Baron Vex")
        self.assertEqual(page.locator(".book-pane .book-step").count(), 0)

    # ---- the ways in ----

    def test_filing_keeps_the_whole_text_and_opens_it(self):
        page = self.desk("dm-deck")
        far = "word " * 5000                                  # 25,000 letters
        page.fill("[data-keep='setting-text']", f"# The Keep\n\n{LONG}\n\n# The Ledger\n\n{LONG}\n\n# Ilse\n\n{LONG}\n\n"
                                                f"# The Chapter\n\n{far}\n\n# The Annals\n\n{far}\n")
        self.press(page, "Split the text")
        for title, kind in (("The Keep", "region"), ("The Ledger", "faction"), ("Ilse", "npc"),
                            ("The Chapter", "region"), ("The Annals", "lore")):
            page.locator(".file-row", has_text=title).first.locator("button", has_text=kind).click()
            self.until(page, "([t, k]) => [...document.querySelectorAll('.file-row')].some((r) => "
                             "r.querySelector('strong').textContent === t && r.innerText.includes('filed as ' + k))", [title, kind])
        now = self.camp()
        self.assertEqual(now["regions"][2]["note"], LONG.strip())
        self.assertEqual(now["factions"][1]["agenda"], LONG.strip())
        ilse = next(json.loads(p.read_text(encoding="utf-8")) for p in (self.sandbox.data / "npcs").glob("npc-ilse*"))
        self.assertEqual((ilse["notes"], ilse["shown"]), ([LONG.strip()], False))
        self.assertEqual(next(p for p in self.written() if p["name"] == "The Annals")["parts"][0]["text"], far.strip())
        kept = now["regions"][3]["note"]
        self.assertTrue(19000 < len(kept) <= 20000 and kept.endswith("word"))
        said = page.locator(".file-row", has_text="The Chapter").first.inner_text()
        self.assertIn("only the first 20,000 of 24,999 letters were kept", said)
        self.assertEqual(page.inner_text("main").count("letters were kept"), 1)
        page.locator(".file-row", has_text="Ilse").first.locator("button", has_text="Open in the World book").click()
        self.until(page, "() => document.querySelector('.book-pane h3')?.textContent === 'Ilse'")
        self.assertEqual(page.get_by_label("Note", exact=True).input_value(), LONG.strip())

    def test_a_section_that_was_not_filed_says_so(self):
        page = self.desk("dm-deck")
        page.fill("[data-keep='setting-text']", "# The Keep\n\nA tower.\n\n# The Mill\n\nA mill.\n")
        self.press(page, "Split the text")
        self.cut(page)
        button = page.locator(".file-row", has_text="The Keep").locator("button", has_text="region")
        button.click()
        self.told(page, SILENT)
        self.mend(page)
        button.click()
        self.shows(page, "filed as region", ".file-row")
        self.assertEqual([r["name"] for r in self.camp()["regions"]], ["Salt March", "High Fell", "The Keep"])

    def test_names_on_the_deck_and_in_the_story_open_their_entry(self):
        page = self.desk("dm-deck")
        self.press(page, "Salt March", ".region-row")
        self.until(page, "() => document.querySelector('.book-pane h3')?.textContent === 'Salt March'")
        self.post("/api/events", [{"id": "e1", "type": "faction_standing", "cat": "world", "campaignId": "c", "v": 2,
                                   "ts": "2026-12-24T10:00:00Z", "payload": {"factionId": "f1", "value": 1}}])
        page = self.desk("dm-story")
        self.shows(page, "The Veil: Neutral (+1)", ".feed-row")
        self.press(page, "The Veil", ".feed-row")
        self.until(page, "() => document.querySelector('.book-pane h3')?.textContent === 'The Veil'")

    # ---- size ----

    def test_a_phone_shows_the_list_and_then_the_entry(self):
        page = self.desk(wide=False)
        self.assertFalse(page.locator(".book-pane").is_visible())
        self.read(page, "Salt March")
        self.assertFalse(page.locator(".book-list").is_visible())
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), 390)
        self.press(page, "Back to the list")
        self.assertTrue(page.locator(".book-list").is_visible())
        self.assertEqual(page.evaluate("() => document.activeElement.dataset.ref"), "places:r1")

    def test_five_hundred_of_each_stay_quick(self):
        self.keep("campaigns", {**WORLD, "lore": [
            {"title": f"Legend {i}", "text": f"{LONG} needle{i}", "source": "ingest"} for i in range(500)]})
        for i in range(500):
            self.keep("npcs", {"id": f"npc-{i}", "name": f"Person {i}", "disposition": 0, "shown": False,
                               "notes": [f"{LONG} pin{i}"]})
        page = self.desk()
        self.shows(page, "People 501", ".book-list")
        begun = time.monotonic()
        self.until(page, "() => /Pages 500/.test(document.querySelector('.book-list').innerText)"
                         " && !document.querySelector('.book-notice[role=status]')")
        print(f"500 lore entries became pages in {time.monotonic() - begun:.1f} s")
        took = page.evaluate("""async () => {
          const box = document.querySelector('[data-keep="book-search"]'); const out = {};
          const time = async (name, act) => { const t = performance.now(); act(); document.body.offsetHeight; out[name] = performance.now() - t; };
          const type = (v) => { box.value = v; box.dispatchEvent(new Event('input', { bubbles: true })); };
          await time('first', () => type('n')); await time('second', () => type('needle499'));
          out.found = [...document.querySelectorAll('.book-row strong')].map((n) => n.textContent).join();
          await time('clear', () => type(''));
          await time('people', () => [...document.querySelectorAll('.book-kinds button')].find((b) => b.textContent.startsWith('People')).click());
          out.rows = document.querySelectorAll('.book-row').length;
          await time('open', () => document.querySelector('.book-row').click());
          return out; }""")
        print("World book, 501 people and 500 lore, ms:", {k: v if isinstance(v, str) else round(v) for k, v in took.items()})
        self.assertEqual((took.pop("found"), took.pop("rows")), ("Legend 499", 200))
        self.assertLess(max(took.values()), 500, took)


del Screens          # so that nothing of test_words runs twice
