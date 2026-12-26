"""Bringing homebrew in, as a person does it: from the drop to the hero's sheet."""
from __future__ import annotations

import base64
import json
import unittest
from pathlib import Path

from tests.test_link import hero
from tests.test_words import Screens, setUpModule, tearDownModule  # noqa: F401

HERE = Path(__file__).parent / "homebrew"
DROP = """([files, folder]) => { const dt = new DataTransfer();
  for (const [name, b64] of files) dt.items.add(new File([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], name));
  document.querySelector('[aria-label="Drop homebrew pages or PDF books"]')
    .dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dt })); }"""


class Door(Screens):
    def bench(self, wide=False):
        page = self.open("dm-setup", role="dm")
        if wide:
            page.set_viewport_size({"width": 1300, "height": 900})
        self.shows(page, "Ingest a homebrew page")
        page.wait_for_selector(".hb-drop")       # the workshop comes a moment after its heading
        return page

    def drop(self, page, *files):
        """Names of tests/homebrew, or (name, content)."""
        out = [(f, (HERE / f).read_bytes()) if isinstance(f, str) else f for f in files]
        page.evaluate(DROP, [[[n, base64.b64encode(b if isinstance(b, bytes) else b.encode()).decode()] for n, b in out], False])

    def review(self, page):
        page.wait_for_selector(".hb-review")
        page.crashed.clear()        # the harness's own scripts, refused in the page's sandbox
        return page.locator(".hb-review")

    def unfold(self, page, feature):
        fold = page.locator(".hb-feature", has=page.locator(f"summary strong:text-is(\"{feature}\")"))
        if not fold.evaluate("(n) => n.open"):
            fold.locator("> summary").click()
        return fold

    def saved(self, page, name):
        page.locator(".hb-review").get_by_text("Save to library", exact=True).click()
        self.told(page, f"Saved {name}")

    def to_the_sheet(self, name, cls, level, *words):
        """Pick it in Build, as its class, and read the sheet."""
        lee = hero("lee", "Lee")
        lee["classes"] = [{"class": cls, "subclass": None, "level": level}]
        self.keep("characters", lee)
        page = self.page(role="player", last="lee")
        page.goto(f"{self.base}/#build")
        name += " (homebrew)"
        page.wait_for_selector(f"main option:text-is('{name}')", state="attached")
        page.locator("select", has=page.locator(f"option:text-is('{name}')")).select_option(label=name)
        self.came(lambda: bool(self.disk("characters", "lee")["classes"][0]["subclass"]), True)
        page.goto(f"{self.base}/#sheet")
        page.wait_for_selector("main [data-rendered='sheet']")
        page.get_by_text("Features", exact=True).first.click()
        page.wait_for_function("(all) => { const t = document.querySelector('main').textContent.replace(/\\s+/g, ' '); return all.every((w) => t.includes(w)); }", arg=list(words))
        return page


class EveryKind(Door):
    def way(self, file, name, cls, level, *words):
        page = self.bench()
        self.drop(page, file)
        self.assertIn(name, self.review(page).inner_text())
        self.assertIn("open below", page.locator(".hb-report").inner_text())
        self.saved(page, name)
        self.shows(page, "It is in your library", ".hb-report")
        self.assertEqual(page.crashed, [])
        self.to_the_sheet(name, cls, level, *words)

    def test_html(self):
        self.way("homebrewery-saved.html", "Way of the Lantern", "monk", 6, "Lamplight", "you can spend 1 ki point", "Shuttered Step", "teleport up to 30 feet")

    def test_word(self):
        self.way("word.htm", "Storm Farrier", "fighter", 7, "Hot Iron", "smith's tools", "Galvanised Blow", "2d6 lightning damage")

    def test_markdown(self):
        self.way("homebrewery-v3.md", "Circle of the Tide Pool", "druid", 10, "Salt Skin", "swimming speed of 30 feet", "Barnacle Hide", "+2 bonus to AC")

    def test_text_a_machine_read(self):
        self.way("scanned.txt", "Path of the Iron Kettle", "barbarian", 14, "Loud Whistle", "Steam Legs", "increases by 10 feet", "Boiled Dry", "drop to 0 hit points", "2d6 fire damage")

    def test_json(self):
        self.way("ours.json", "Moss Domain", "cleric", 6, "Soft Step", "+5 bonus to your speed", "Green Word")

    def test_json_of_5etools(self):
        page = self.bench()
        self.drop(page, "tools.json")
        self.review(page)
        self.saved(page, "Oath of Ink")
        # The monster in the same file has its own row and its own list.
        page.click("button[aria-label='Save Ink Blob']")
        self.told(page, "Saved Ink Blob")
        self.assertEqual(self.disk("custom-monsters", "ink-blob")["hp"], 22)
        self.to_the_sheet("Oath of Ink", "paladin", 7, "Signed Name", "1d6 psychic damage", "Blot")

    def test_a_sheet_opened_before_the_save_is_back_gets_it_too(self):
        page = self.bench()
        self.drop(page, "tools.json")
        self.review(page)
        self.saved(page, "Oath of Ink")
        self.keep("characters", {**hero("lee", "Lee"), "classes": [{"class": "paladin", "subclass": None, "level": 7}]})
        page = self.page(role="player", last="lee")
        page.goto(f"{self.base}/#build")
        name, held = "Oath of Ink (homebrew)", []
        page.wait_for_selector(f"main option:text-is('{name}')", state="attached")
        page.route("**/api/characters/lee*", lambda r: held.append((r, r.fetch())) if r.request.method == "PUT" else r.fallback())
        page.locator("select", has=page.locator(f"option:text-is('{name}')")).select_option(label=name)
        self.came(lambda: page.wait_for_timeout(50) or len(held), 1)
        page.goto(f"{self.base}/#sheet")
        page.click("main [data-rendered='sheet'] button:text-is('Features')")
        page.wait_for_selector("main h3:text-is('Features')")
        self.assertNotIn("Signed Name", page.inner_text("main"))
        held[0][0].fulfill(response=held[0][1])
        self.shows(page, "Signed Name", "main")

    def test_pasted_text(self):
        page = self.bench()
        self.press(page, "Paste text")
        page.fill(".hb-paste textarea", (HERE / "plain.txt").read_text(encoding="utf-8"))
        self.press(page, "Read it")
        self.review(page)
        self.saved(page, "College of the Lost Glove")
        self.to_the_sheet("College of the Lost Glove", "bard", 6, "Single Handed", "The Other One", "less than 5 pounds")

    def test_pasted_from_a_page(self):
        """The clipboard has the page beside its words, and the page says more."""
        page = self.bench()
        self.press(page, "Paste text")
        page.evaluate("""(html) => { const box = document.querySelector('.hb-paste textarea'); const dt = new DataTransfer();
          dt.setData('text/html', html); dt.setData('text/plain', 'only words'); box.focus();
          box.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }));
          document.execCommand('insertText', false, 'only words'); }""",
                      "<meta charset='utf-8'><b style='font-weight:normal;' id='docs-internal-guid-1'><h1>Oath of Rope</h1><p>Paladin subclass</p><h3>Knot</h3><p>At 3rd level, you can tie anything in 6 seconds.</p></b>")
        page.wait_for_timeout(100)
        self.press(page, "Read it")
        self.assertIn("Oath of Rope", self.review(page).inner_text())
        self.saved(page, "Oath of Rope")
        self.to_the_sheet("Oath of Rope", "paladin", 3, "Knot", "in 6 seconds")

    def test_a_pdf_of_a_book(self):
        """What the server says of a PDF is shown, and one press opens the review."""
        rec = {"id": "path-of-the-iron-kettle", "name": "Path of the Iron Kettle", "kind": "subclass", "class": "barbarian", "classSource": "said", "ruleset": "2014",
               "features": [{"id": n.lower().replace(" ", "-"), "name": n, "level": at, "text": t} for n, at, t in [
                   ("Loud Whistle", 3, "You whistle.\n\n- One\n- Two\n\n| d4 | Tune |\n|---|---|\n| 1 | Low |"), ("Steam Legs", 6, "Your speed increases by 10 feet."), ("Boiled Dry", 10, "You drop to 1 instead."), ("Lid Off", 14, "2d6 fire damage.")]]}
        row = {"id": rec["id"], "name": rec["name"], "class": "barbarian", "features": 4, "levels": [3, 6, 10, 14], "pages": [1, 1], "index": 0, "url": "/library/extracted/kettle/subclasses.json"}
        page = self.bench()
        page.route("**/api/shelf", lambda r: r.fulfill(json={"ok": True, "name": "kettle.pdf", "category": "options", "slug": "kettle", "written": {}, "document": "kettle",
                   "subclasses": [row], "kinds": [{"kind": "monster", "count": 2, "url": "/x"}], "say": "Found 1 subclass: Path of the Iron Kettle (barbarian, 4 features).", "why": None, "scanned": 1}))
        page.route("**/library/extracted/kettle/subclasses.json", lambda r: r.fulfill(json=[rec]))
        self.drop(page, ("kettle.pdf", b"%PDF-1.4"))
        self.shows(page, "Found 1 subclass: Path of the Iron Kettle", ".hb-report")
        self.assertIn("2 monsters", page.locator(".hb-report").inner_text())
        page.click("button[aria-label='Open the review of Path of the Iron Kettle']")
        self.assertIn("scanned", self.review(page).inner_text())
        self.saved(page, "Path of the Iron Kettle")
        self.assertIn("d4 | Tune\n1 | Low", self.disk("homebrew", rec["id"])["features"][0]["text"])
        sheet = self.to_the_sheet(rec["name"], "barbarian", 14, "Loud Whistle", "Steam Legs", "increases by 10 feet", "Boiled Dry", "Lid Off")
        self.assertNotIn("|---|", sheet.locator("main").inner_text())

    def test_a_pdf_that_gave_nothing(self):
        page = self.bench()
        page.route("**/api/shelf", lambda r: r.fulfill(status=501, json={"error": "The PDF reader is not installed.", "why": "packages", "fix": ["pip install something"]}))
        self.drop(page, ("a.pdf", b"%PDF-1.4"))
        self.shows(page, "The PDF reader is not installed.", ".hb-report")
        self.assertIn("pip install something", page.locator(".hb-report").inner_text())
        page.unroute("**/api/shelf")
        page.route("**/api/shelf", lambda r: r.fulfill(json={"ok": True, "category": "unsorted", "slug": "b", "document": "b", "subclasses": [], "kinds": [], "say": "These are pictures of pages, and there are no words to read.", "why": "scan", "scanned": 3}))
        self.drop(page, ("b.pdf", b"%PDF-1.4"))
        self.shows(page, "These are pictures of pages", ".hb-report")
        page.locator(".hb-report", has_text="b.pdf").get_by_text("Write it by hand").click()
        self.press(page, "A subclass")
        self.assertTrue(page.locator(".hb-name").evaluate("(n) => n === document.activeElement"))


class Correcting(Door):
    def test_by_hand_from_nothing(self):
        page = self.bench()
        self.press(page, "Start from nothing")
        self.press(page, "A subclass")
        self.press(page, "Save to library")
        self.told(page, "Give the subclass a name first.")
        page.fill(".hb-name", "Order of the Bent Spoon")
        self.press(page, "Save to library")
        self.told(page, "Choose the class of Order of the Bent Spoon first.")
        # The new name draws the form once more a moment later. The cursor goes along,
        # and a field held from before that is no longer the one on the screen.
        self.until(page, "() => document.activeElement.matches('.hb-class')")
        page.select_option(".hb-class", "cleric")
        page.get_by_label("Name of the feature").fill("Stir")
        page.get_by_label("Level", exact=True).select_option("1")
        page.get_by_label("Text", exact=True).fill("While you aren't wearing armor, your base AC equals 13 + your Dexterity modifier.")
        page.get_by_label("Text", exact=True).blur()
        self.shows(page, "AC = 13 + DEX mod", ".hb-review")       # the words are read for rules too
        self.press(page, "Add a feature by hand")
        page.get_by_label("Name of the feature").last.fill("Bend")
        page.get_by_label("Level", exact=True).last.select_option("2")
        page.get_by_label("Text", exact=True).last.fill("You bend 3 spoons.")
        self.saved(page, "Order of the Bent Spoon")
        rec = self.disk("homebrew", "order-of-the-bent-spoon")
        self.assertEqual([(f["id"], f["level"]) for f in rec["features"]], [("stir", 1), ("bend", 2)])
        self.assertNotIn('"_', json.dumps(rec))
        sheet = self.to_the_sheet("Order of the Bent Spoon", "cleric", 3, "Stir", "You bend 3 spoons.")
        sheet.get_by_text("Overview", exact=True).first.click()
        self.assertIn("14", sheet.locator("main .is-ac").first.inner_text())

    def test_everything_can_be_put_right(self):
        page = self.bench()
        self.drop(page, "no-levels.txt")
        box = self.review(page)
        self.assertIn("No level was found", box.inner_text())
        page.fill(".hb-name", "The Taxman")
        page.select_option(".hb-review .hb-class", "bard")
        fold = self.unfold(page, "Surcharge")
        fold.get_by_text("Change name, level or text").click()
        page.get_by_label("Level", exact=True).select_option("6")
        page.get_by_label("Name of the feature").fill("Extra Charge")
        page.get_by_label("Text", exact=True).fill("You take 1d8 coins.\n\nLate Fee\nYou take 2 more.")
        # Split where the second one begins, and it takes its name from there.
        page.get_by_label("Text", exact=True).evaluate("(n) => { n.selectionStart = n.selectionEnd = n.value.indexOf('Late Fee'); }")
        self.press(page, "Split at the cursor")
        self.assertEqual(page.get_by_label("Name of the feature").last.input_value(), "Late Fee")
        fold = self.unfold(page, "Final Notice")
        fold.get_by_text("Change name, level or text").click()
        fold.get_by_text("Remove", exact=True).click()
        self.shows(page, "Put Final Notice back", ".hb-review")
        # Refused by the server: nothing typed is lost.
        page.route("**/api/homebrew/**", lambda r: r.fulfill(status=500, json={"error": "The disk is full."}))
        self.press(page, "Save to library")
        self.told(page, "The disk is full.")
        self.assertEqual(page.input_value(".hb-name"), "The Taxman")
        page.unroute("**/api/homebrew/**")
        self.saved(page, "The Taxman")
        rec = self.disk("homebrew", "the-taxman")
        self.assertEqual((rec["class"], [(f["name"], f["level"], f["text"]) for f in rec["features"][1:]]),
                         ("bard", [("Extra Charge", 6, "You take 1d8 coins."), ("Late Fee", 6, "You take 2 more.")]))
        # The same file again brings the corrections along.
        self.drop(page, "no-levels.txt")
        self.review(page)
        self.assertEqual((page.input_value(".hb-name"), page.input_value(".hb-review .hb-class")), ("The Taxman", "bard"))
        self.assertIn("Extra Charge", page.locator(".hb-review").inner_text())
        self.assertIn("Late Fee", page.locator(".hb-review").inner_text())
        self.saved(page, "The Taxman")
        self.assertFalse((self.sandbox.data / "homebrew" / "the-tax-collector.json").exists())

    def test_two_that_belong_together(self):
        page = self.bench()
        self.drop(page, ("a.md", "# Way of Tea\nMonk subclass\n\n## Pour (3rd level)\nYou pour.\n\n## Sip (3rd level)\nYou sip 2 cups.\n"))
        self.review(page)
        fold = self.unfold(page, "Sip")
        fold.get_by_text("Change name, level or text").click()
        self.press(page, "Join with the one above")
        self.saved(page, "Way of Tea")
        self.assertEqual([f["text"] for f in self.disk("homebrew", "way-of-tea")["features"]], ["You pour.\n\n**Sip.** You sip 2 cups."])
        # In the library it is changed the same way, and another screen's work stays.
        page.wait_for_selector(".hb-review", state="detached")
        page.click("button[aria-label='Edit Way of Tea']")
        self.review(page)
        there = self.disk("homebrew", "way-of-tea")
        there["features"].append({"id": "steep", "level": 6, "name": "Steep", "text": "You wait.", "effects": [{"type": "narrative_only"}], "mappingStatus": "unmapped"})
        self.keep("homebrew", there)
        page.fill(".hb-name", "Way of the Teapot")
        self.press(page, "Save changes")
        self.came(lambda: self.disk("homebrew", "way-of-tea")["name"], "Way of the Teapot")
        self.assertEqual([f["name"] for f in self.disk("homebrew", "way-of-tea")["features"]], ["Pour", "Steep"])

    def test_a_class_we_do_not_have(self):
        page = self.bench()
        self.drop(page, "artificer.html")
        self.assertIn("The page names artificer", self.review(page).inner_text())
        self.press(page, "Save to library")
        self.told(page, "Choose the class of Glassblower first.")

    def test_a_page_read_as_the_wrong_thing(self):
        page = self.bench()
        self.drop(page, ("c.txt", "Soup Spoon\nFighter subclass\n\nBig Spoon\nAt 3rd level, you gain a +1 bonus to AC.\n"))
        self.review(page)
        page.get_by_label("What it is").select_option("magic-item")
        page.click("button[aria-label^='Look at Soup Spoon']")
        page.get_by_label("Rarity").fill("Rare")
        page.click("button[aria-label='Save Soup Spoon']")
        self.told(page, "Saved Soup Spoon")
        self.assertEqual(self.disk("custom-items", "soup-spoon")["rarity"], "Rare")
        self.assertFalse(list((self.sandbox.data / "homebrew").glob("*.json")) if (self.sandbox.data / "homebrew").exists() else [])


class LeftOver(Door):
    def test_what_was_not_placed_is_shown_and_added(self):
        page = self.bench()
        self.drop(page, "no-names.txt")
        box = self.review(page)
        self.assertIn("3 parts of the text are in no feature", box.inner_text())
        page.locator("button[aria-label^='Add as a feature: At 6th level']").click()
        self.assertEqual(page.get_by_label("Level", exact=True).input_value(), "6")
        page.get_by_label("Name of the feature").fill("Rain Call")
        page.locator("button[aria-label^='Leave out: At 14th']").click()
        self.shows(page, "One part of the text is in no feature", ".hb-review")
        self.assertEqual(page.get_by_label("Name of the feature").input_value(), "Rain Call")
        self.saved(page, "Storm Soul")
        self.assertNotIn("_left", self.disk("homebrew", "storm-soul"))
        self.to_the_sheet("Storm Soul", "sorcerer", 6, "Rain Call", "2 sorcery points")

    def test_a_level_no_feature_has(self):
        page = self.bench()
        self.drop(page, "two-in-one.md")
        self.assertIn("names level 17, and no feature has that level", self.review(page).inner_text())
        page.click("button[aria-label='Look at Shake, which names level 17']")
        text = page.get_by_label("Text", exact=True)
        text.evaluate("(n) => { n.selectionStart = n.selectionEnd = n.value.indexOf('Then,'); }")
        self.press(page, "Split at the cursor")
        page.get_by_label("Name of the feature").last.fill("Hold Water")
        page.get_by_label("Level", exact=True).last.select_option("17")
        page.wait_for_function("() => !document.querySelector('.hb-left')")

    def test_a_greeting_waits_folded(self):
        page = self.bench()
        self.drop(page, "reddit.md")
        self.review(page)
        self.assertFalse(page.locator(".hb-left details").evaluate("(n) => n.open"))


class Answers(Door):
    def test_an_adventure_goes_to_the_shelf_of_the_deck(self):
        page = self.bench()
        page.route("**/api/shelf", lambda r: r.fulfill(json={"ok": True, "name": "mill.pdf", "category": "adventures", "slug": "mill", "document": "mill", "subclasses": [], "why": None, "scanned": 0,
                   "kinds": [{"kind": "magic_item", "count": 1, "url": "/x"}, {"kind": "monster", "count": 3, "url": "/y"}], "say": "Found an adventure: The Mill.", "adventure": None})
                   if r.request.method == "POST" else r.fulfill(json={"categories": {"options": [{"slug": f"b{i}", "name": f"Book {i}", "category": "options", "hash": str(i)} for i in range(6)],
                                                                                 "adventures": [{"slug": "mill", "name": "mill.pdf", "category": "adventures", "hash": "m", "written": {}}]}}))
        self.drop(page, ("mill.pdf", b"%PDF-1.4"))
        self.shows(page, "It is filed under Adventures.", ".hb-report")
        self.assertIn("1 magic item and 3 monsters", page.locator(".hb-report").inner_text())
        self.press(page, "Open in the Deck")
        self.shows(page, "On the shelf")
        self.until(page, "() => { const n = document.querySelector('.shelf'); const r = n?.getBoundingClientRect(); return r && r.top < innerHeight && r.bottom > 0 && document.activeElement?.closest('.shelf .desk-row')?.textContent.includes('mill.pdf'); }")

    def test_the_library_counts_in_words(self):
        page = self.open("dm-setup", role="dm")
        page.route("**/api/library", lambda r: r.fulfill(json={"inbox": [], "inboxDir": "inbox", "accepts": [], "corpus": [], "documents": [
            {"document": "mill", "contents": {"magic_item": 1, "monster": 3, "subclasses": 2}, "subclasses": [], "other": {}}]}))
        self.press(page, "Open library")
        self.shows(page, "1 magic item, 3 monsters and 2 subclasses", ".hb-library")
        self.assertNotIn("magic_item", page.locator(".hb-library").inner_text())

    def test_several_at_once(self):
        page = self.bench()
        self.drop(page, "gmbinder.html", "links.html", "species.html", ("notes.docx", b"PK\x03\x04"), "several.html", "monster.md", "empty.md")
        page.wait_for_function("() => document.querySelectorAll('.hb-review').length === 4")
        said = " ".join(page.locator(".hb-door").inner_text().split())
        for words in ("notes.docx cannot be read here", "Web Page, Filtered", "list of names or links", "It is empty.", "Puddlefolk is a species. Look it over before it is saved.",
                      "College of Echoes: Bard, 4 features", "Ditch Warden Conclave: Ranger, 2 features", "Lamp Heron: challenge 1"):
            self.assertIn(words, said)
        # The sentence stays, and says what to do next.
        page.locator(".hb-report", has_text="links.html").get_by_text("Paste the text").click()
        self.assertTrue(page.locator(".hb-paste textarea").evaluate("(n) => n === document.activeElement"))
        self.press(page, "Save all 4")
        self.came(lambda: len(list((self.sandbox.data / "homebrew").glob("*.json"))), 4)

    def test_a_folder(self):
        """Chosen, and dropped: what hides and what a saved page keeps beside it stay out."""
        files = [["mine/deep/a.md", (HERE / "reddit.md").read_text(encoding="utf-8")], ["mine/page_files/ad.html", "<h1>An ad</h1>"], ["mine/photo.png", "x"], ["mine/.hidden.txt", "x"]]
        for way in ("chosen", "dropped"):
            with self.subTest(way):
                page = self.bench()
                with page.expect_file_chooser():
                    self.press(page, "Choose a folder")
                self.assertTrue(page.locator("input[type=file]").evaluate("(n) => n.webkitdirectory"))
                page.evaluate("""([files, way]) => {
                  const made = files.map(([path, text]) => Object.defineProperty(new File([text], path.split('/').pop()), 'webkitRelativePath', { value: path }));
                  if (way === 'chosen') {
                    const input = document.querySelector('input[type=file]');
                    Object.defineProperty(input, 'files', { value: made });
                    input.dispatchEvent(new Event('change'));
                    return;
                  }
                  const root = {};
                  for (const f of made) { const parts = f.webkitRelativePath.split('/'); const last = parts.pop(); let at = root; for (const p of parts) at = at[p] ||= {}; at[last] = f; }
                  const entry = (name, x) => (x instanceof File ? { name, isFile: true, file: (ok) => ok(x) }
                    : { name, isDirectory: true, createReader: () => { let left = Object.entries(x).map((e) => entry(...e)); return { readEntries: (ok) => { ok(left); left = []; } }; } });
                  const drop = new Event('drop', { bubbles: true, cancelable: true });
                  drop.dataTransfer = { files: [new File([''], 'mine')], items: [{ webkitGetAsEntry: () => entry('mine', root.mine) }] };
                  document.querySelector('.hb-drop').dispatchEvent(drop);
                }""", [files, way])
                self.assertIn("The Quiet Neighbour", self.review(page).inner_text())
                said = page.locator(".hb-door").inner_text()
                self.assertIn("1 other file of the folder was left alone", said)
                self.assertNotIn("ad.html", said)

    def test_nothing_of_the_page_runs_or_leaves(self):
        page = self.bench()
        asked = []
        page.on("requestfailed", lambda r: asked.append(r.url + " " + str(r.failure)))
        page.evaluate("() => { window.hit = 0; }")
        self.drop(page, ("bad.html", """<html><body><h1>Oath of <img src=x onerror="top.hit=1">Tricks</h1><p>Paladin subclass <img src="http://127.0.0.1:9/spy.png"></p>
          <h3>Trap &lt;img src=x onerror="window.hit=1"&gt;</h3><p>At 3rd level, you gain &lt;script&gt;hit=1&lt;/script&gt; <a href="javascript:hit=1">5 feet</a>.</p>
          <script>fetch('http://127.0.0.1:9/spy'); try { parent.hit = 1; } catch (e) {} document.body.append('ran');</script></body></html>"""),
                  ("bad.json", json.dumps({"name": "Bad <b onclick=hit=1>Bark</b>", "class": "druid", "accent": "red;background:url(http://127.0.0.1:9/spy)", "__proto__": {"x": 1},
                                           "features": [{"name": "<img src=x onerror=hit=1>", "level": 2, "text": "<img src=x onerror=hit=1>You bark 2 times.", "effects": [{"type": "evil", "code": "hit=1"}]}]})))
        page.wait_for_function("() => document.querySelectorAll('.hb-review').length === 2")
        page.evaluate("() => document.querySelectorAll('details').forEach((d) => { d.open = true; })")
        page.wait_for_timeout(300)
        self.assertEqual(page.evaluate("() => window.hit"), 0)
        self.assertEqual(page.locator("main .hb-review :is(img, script, a[href^=javascript], b[onclick])").count(), 0)
        self.assertEqual([u for u in asked if ":9/" in u and not u.endswith(" csp")], [])      # refused before it leaves
        page.get_by_text("Save all 2").click()
        self.came(lambda: len(list((self.sandbox.data / "homebrew").glob("*.json"))), 2)
        kept = "".join(f.read_text(encoding="utf-8") for f in (self.sandbox.data / "homebrew").glob("*.json"))
        self.assertNotIn("evil", kept)
        self.assertNotIn("url(", kept)

    def test_it_fits_a_phone(self):
        page = self.bench()
        self.press(page, "Paste text")
        self.drop(page, "no-levels.txt", "monster.md", "links.html")
        self.review(page)
        self.unfold(page, "Audit").get_by_text("Change name, level or text").click()
        page.click("button[aria-label^='Look at Lamp Heron']")
        self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth"), 390)
        low = page.evaluate("""() => [...document.querySelectorAll(':is(.hb-door, .hb-review) :is(button, select, summary, input[type=text])')]
          .filter((n) => n.offsetParent && n.getBoundingClientRect().height < 43.5).map((n) => n.textContent.trim().slice(0, 40) || n.tagName)""")
        self.assertEqual(low, [])


if __name__ == "__main__":
    unittest.main()
