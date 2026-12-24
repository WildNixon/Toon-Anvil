"""What a person makes reaches the screens that need it, and the way out takes
all of it along: custom spells on the sheet, the lists in Homebrew, a sandbox
with its Story, and closing the table from Setup."""
from __future__ import annotations

import json
import re

import tests.test_words as words
from tests._harness import ROOT
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

# As parse-content.js reads one out of a book: no class says it may have it.
ZAP = {"id": "zap-bolt", "name": "Zap Bolt", "level": 1, "school": None, "castingTime": "1 action", "range": "60 feet",
       "components": "V", "duration": "Concentration, up to 1 minute", "concentration": True, "ritual": False,
       "text": "A bolt that zaps.", "source": None, "custom": True}
FIZZ = {**ZAP, "id": "zap-cantrip", "name": "Zap Cantrip", "level": 0, "concentration": False}


class Caster(Screens):
    def setUp(self):
        super().setUp()
        for s in (ZAP, FIZZ):
            self.keep("custom-spells", s)

    def wizard(self, known, prepared):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "classes": [{"class": "wizard", "subclass": None, "level": 3}],
                                 "spells": {"known": known, "prepared": prepared}})


class OwnSpells(Caster):
    def test_one_is_picked_in_build_and_cast_on_the_sheet(self):
        self.wizard(["fire-bolt"], ["magic-missile"])
        page = self.open("build")
        page.fill("[aria-label='Search spells']", "zap")
        page.locator(".pick-row", has_text="Zap Bolt").locator("button:text-is('Prepare')").click()
        self.shows(page, "Prepared 2 of")
        self.assertEqual(page.locator("text=off-list").count(), 0)
        page.evaluate("() => { location.hash = 'sheet'; }")
        page.wait_for_selector("#hp-amount")
        page.click("button:text-is('Spells')")
        row = page.locator(".spell", has_text="Zap Bolt")
        row.locator("summary").click()
        self.shows(page, "A bolt that zaps.")
        row.locator("button:text-is('Cast')").click()
        self.until(page, "() => window.said.some((t) => t.includes('Zap Bolt cast at level 1'))")
        kim = self.disk("characters", "kim")
        self.assertEqual((kim["slotState"]["1"], kim["concentration"]), (1, "Zap Bolt"))
        self.assertEqual([e["payload"]["spell"] for e in self.story("spell_cast")], ["Zap Bolt"])
        self.assertEqual(page.crashed, [])

    def test_cantrips_too_and_one_that_was_removed_is_named(self):
        self.wizard(["fire-bolt", "zap-cantrip"], ["magic-missile", "gone-spell"])
        page = self.open("sheet")
        page.click("button:text-is('Spells')")
        for name in ("Zap Cantrip", "Fire Bolt", "Magic Missile"):
            self.assertEqual(page.locator(".spell summary", has_text=name).count(), 1, name)
        self.shows(page, "Chosen, but not found here: gone-spell.")
        page.locator(".spell", has_text="Zap Cantrip").locator("button:text-is('Cast')").click()
        self.until(page, "() => window.said.some((t) => t.includes('Zap Cantrip cast'))")
        self.assertEqual(page.crashed, [])


OGRE = {"id": "bog-ogre", "name": "Bog Ogre", "cr": 3, "ac": 11, "hp": 60, "abilities": {}, "custom": True}


class OwnLists(Caster):
    def test_they_are_listed_and_removed_after_a_question(self):
        self.wizard([], ["zap-bolt"])
        # A name the rules have too: it is shown under an id of its own, and removed all the same.
        self.keep("custom-spells", {**ZAP, "id": "fire-bolt", "name": "Fire Bolt"})
        self.keep("custom-monsters", OGRE)
        self.keep("encounters", {"id": "fight", "name": "At the ford", "combatants": [{"monsterId": "bog-ogre"}]})
        page = self.open("dm-setup", role="dm")
        asked = []
        page.evaluate("() => { window.asked = []; window.confirm = (t) => { window.asked.push(t); return window.yes; }; }")

        def remove(kind, name, yes):
            page.evaluate("(y) => { window.yes = y; }", yes)
            fold = page.locator("details", has=page.locator(f"summary:text-is('{kind}')"))
            if fold.get_attribute("open") is None:
                fold.locator("summary").click()
            page.click(f"[aria-label='Remove {name}']")
            n = len(asked) + 1
            self.until(page, "(n) => window.asked.length === n", n)
            asked[:] = page.evaluate("() => window.asked")
            return asked[-1]
        self.assertIn("Kim Ironhand (hero)", remove("3 custom spells", "Zap Bolt", False))
        self.assertTrue(self.disk("custom-spells", "zap-bolt"))
        remove("3 custom spells", "Zap Bolt", True)
        self.shows(page, "2 custom spells")
        self.assertNotIn("Still in use", remove("2 custom spells", "Zap Cantrip", True))
        self.shows(page, "1 custom spell")
        remove("1 custom spell", "Fire Bolt", True)
        self.assertIn("At the ford (fight)", remove("1 custom monster", "Bog Ogre", True))
        self.until(page, "() => !document.body.innerText.includes('Your monsters, items and spells')")
        left = [p.name for k in ("custom-spells", "custom-monsters") for p in (self.sandbox.data / k).glob("*.json")]
        self.assertEqual(left, [])
        self.assertEqual(page.crashed, [])


class FromTheFolder(Screens):
    PAGE = "<h1>Path of the Wire</h1><h2>3rd-level: Spark</h2><p>You gain a +1 bonus to AC.</p>"

    def test_the_folder_is_read_from_the_server_in_use(self):
        """An extension's page is not on the server's address, so nothing may ask the page's own."""
        page = self.page(role="dm", last="kim")
        page.route("**/api/**", lambda r: r.abort())
        page.route("**/samples/**", lambda r: r.abort())
        page.route("**/elsewhere/**", lambda r: r.continue_(url=r.request.url.replace("/elsewhere", "")))
        page.route("**/elsewhere/api/samples", lambda r: r.fulfill(json={"dir": "/brews", "files": [
            {"name": "wire.html", "url": "/samples/wire.html"}, {"name": "gone.html", "url": "/samples/gone.html"}]}))
        page.route("**/elsewhere/samples/wire.html", lambda r: r.fulfill(body=self.PAGE, content_type="text/html"))
        page.route("**/elsewhere/samples/gone.html", lambda r: r.fulfill(status=404, json={"error": "not found"}))
        source = (ROOT / "app/core/db.js").read_text(encoding="utf-8")
        moved = source.replace("return location.origin;", "return `${location.origin}/elsewhere`;")
        self.assertNotEqual(source, moved)
        page.route("**/core/db.js", lambda r: r.fulfill(body=moved, content_type="text/javascript"))
        page.goto(f"{self.base}/#dm-setup")
        page.click("button:text-is('Import from /brews')")
        page.wait_for_selector("button:text-is('Save to library')")
        self.assertNotIn("by hand below", page.inner_text("body"))
