"""What tests/test_holes.py asks of the server and the files, on the screen."""
from __future__ import annotations

import json
import os
import unittest

import tests.test_v37_effects as effects
import tests.test_words as words
from tests._harness import table
from tests.test_holes import ANN, SCORES
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


class Backup(Screens):
    ILL = {**ANN, "id": "mia", "name": "Mia", "abilities": {**SCORES, "str": 99}}

    def test_saving_a_copy_says_which_hero_is_wrong(self):
        self.keep("characters", self.ILL)
        page = self.open("settings")
        self.assertEqual(page.locator(".backup-odd").count(), 0)
        with page.expect_download():
            self.press(page, "Save a backup")
        self.shows(page, "Mia has numbers no hero can have. STR was 99 and comes back as 30.", ".backup-odd")

    def test_a_file_with_such_a_hero_is_restored(self):
        page = self.open("settings")
        with page.expect_file_chooser() as chosen:
            self.press(page, "Restore from a file")
        text = json.dumps({"format": "toon-anvil-backup", "version": 1, "events": [],
                           "records": {"characters": [self.ILL, {**ANN, "inventory": [None]}], "npcs": [{"id": "n1", "name": "Ilse"}]}})
        chosen.value.set_files([{"name": "all.json", "mimeType": "application/json", "buffer": text.encode()}])
        self.shows(page, "STR was 99 and comes back as 30.", ".staged")
        self.shows(page, "Ann is damaged and is left out.", ".staged")
        self.press(page, "Add what is missing")
        self.came(lambda: (self.sandbox.data / "npcs" / "n1.json").exists(), True)
        self.came(lambda: self.disk("characters", "mia")["abilities"]["str"], 30)
        self.assertFalse((self.sandbox.data / "characters" / "ann.json").exists())


class AStranger(Screens):
    def test_the_name_comes_with_the_seat(self):
        """The queue names the adventure after joining, without a reload."""
        dm = table.open_table("DM", "c", "The Drowned Bell")
        page = self.open("lobby")
        page.wait_for_function("() => document.querySelector('[aria-label=\"Join the table\"]')")
        self.assertNotIn("Drowned Bell", page.evaluate("() => document.body.innerText"))
        page.fill(".welcome [aria-label='Join code']", dm["code"])
        page.fill(".welcome [aria-label='Your name']", "Kim")
        page.locator(".welcome .join-go button").first.click()
        self.press(page, "Just watch", ".welcome")
        self.until(page, "() => /Playing The Drowned Bell/.test(document.body.innerText)")
        self.assertEqual(page.crashed, [])


class NewerFight(effects.Effects):
    def test_the_desk_keeps_a_field_it_does_not_know(self):
        """The page of today is the old one of the next version."""
        self.table()
        dm = self.desk()
        there = self.disk("encounters", "current")
        self.keep("encounters", {**there, "newer": {"a": 1}, "early": ["e-1"]})
        dm.reload()
        dm.wait_for_selector(".combatant")
        dm.evaluate("async () => { const r = await import('/modes/dm/runner.js'); r.nextTurn(); await r.publish(); }")
        self.came(lambda: self.disk("encounters", "current")["turn"] != there["turn"], True)
        self.assertEqual(self.disk("encounters", "current").get("newer"), {"a": 1})

    def test_the_list_names_every_field_that_is_sent(self):
        self.table()
        dm = self.desk()
        got = dm.evaluate("""async () => { const r = await import('/modes/dm/runner.js');
          r.adopt({ ...r.snapshot(), early: ['e'], casts: { e: {} }, effects: {}, near: { a: ['b'] }, odds: { rows: {}, sheets: [] } }); let knows;
          const real = window.fetch; window.fetch = (u, o) => { if (o?.method === 'PUT' && String(u).includes('/encounters/')) knows ??= JSON.parse(o.body)._knows; return real(u, o); };
          r.nextTurn(); await r.publish(); return [Object.keys(r.snapshot()).filter((k) => k !== 'id'), knows]; }""")
        self.assertEqual([k for k in got[0] if k not in got[1]], [])


class Credits(Screens):
    def test_settings_shows_whose_work_ships_with_the_app(self):
        page = self.open("settings")
        self.shows(page, "This work includes material from the System Reference Document 5.2.1", "#credits")
        page.click("#credits summary")
        for text in ("SIL Open Font License 1.1", "Project Nayuki", "Kenney.nl", "Juan Pablo del Peral", "Copyright 2026 Toon Anvil contributors"):
            self.shows(page, text, "#credits .credits-text")
        shown = page.locator("#credits .credits-text").inner_text()
        for left in ("**", "](", "|--", "## "):
            self.assertNotIn(left, shown.split("Notice")[0])
        self.assertEqual(page.locator("#credits a:not([rel~='noopener'])").count(), 0)
        page.click("#credits summary:text('The licence of the code, whole')")
        self.shows(page, "TERMS AND CONDITIONS FOR USE", "#credits details details pre")
        for width in (390, 1300):
            page.set_viewport_size({"width": width, "height": 844})
            self.assertLessEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0, width)
            if folder := os.environ.get("CREDIT_SHOTS"):
                page.evaluate("() => document.querySelector('#credits').scrollIntoView()")
                page.screenshot(path=f"{folder}/credits-{width}.png")
        self.assertEqual(page.crashed, [])

    def test_without_the_files_it_says_where_they_are(self):
        page = self.open("settings")
        page.route("**/ATTRIBUTION.md", lambda r: r.abort())
        page.click("#credits summary")
        self.shows(page, "It is also in the app's folder, in ATTRIBUTION.md.", "#credits")
        page.unroute("**/ATTRIBUTION.md")
        page.click("#credits summary")
        page.click("#credits summary")
        self.shows(page, "Kenney.nl", "#credits")


if __name__ == "__main__":
    unittest.main()
