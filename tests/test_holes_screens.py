"""What tests/test_holes.py asks of the server and the files, on the screen."""
from __future__ import annotations

import json
import unittest

import tests.test_v37_effects as effects
import tests.test_words as words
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
          r.adopt({ ...r.snapshot(), early: ['e'], casts: { e: {} }, effects: {} }); let knows;
          const real = window.fetch; window.fetch = (u, o) => { if (o?.method === 'PUT' && String(u).includes('/encounters/')) knows ??= JSON.parse(o.body)._knows; return real(u, o); };
          r.nextTurn(); await r.publish(); return [Object.keys(r.snapshot()).filter((k) => k !== 'id'), knows]; }""")
        self.assertEqual([k for k in got[0] if k not in got[1]], [])


if __name__ == "__main__":
    unittest.main()
