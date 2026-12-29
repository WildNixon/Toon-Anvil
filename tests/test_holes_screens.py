"""What tests/test_holes.py asks of the server and the files, on the screen."""
from __future__ import annotations

import json
import unittest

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


if __name__ == "__main__":
    unittest.main()
