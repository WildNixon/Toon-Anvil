"""A spell wherever it is named opens the one card, with Cast for who can cast it and its conditions to open."""
from __future__ import annotations

import os
import unittest
from pathlib import Path

import tests.test_words as words
from tests.test_asks import wizard
from tests.test_items import NODE, ask
from tests.test_v37_fight import Table

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


@unittest.skipUnless(NODE, "needs node")
class WhatItSpeaksOf(unittest.TestCase):
    def test_the_conditions_in_its_words(self):
        got = ask("""const L = await import(app + 'ui/spell-links.js'); const x = await read('compendium/spells.json'); const all = x.spells || x;
          console.log(JSON.stringify(['hold-person', 'web', 'fire-bolt', 'blindness-deafness', 'greater-invisibility'].map((id) => L.conditionsIn(all.find((s) => s.id === id)))));""")
        self.assertEqual(got, [["Paralyzed"], ["Restrained"], [], ["Blinded", "Deafened"], ["Invisible"]])


class InPlay(Table):
    def shot(self, page, name):
        if os.environ.get("PICTURES"):
            page.wait_for_timeout(400)
            page.screenshot(path=str(Path(os.environ["PICTURES"]) / f"{name}.png"))

    def test_what_they_concentrate_on_is_a_card_with_cast(self):
        self.keep("characters", {**wizard(level=5), "spells": {"known": ["fire-bolt"], "prepared": ["hold-person", "web"]}, "concentration": "Hold Person", "concentrationId": "x",
                                 "inventory": [{"id": "p", "name": "Component Pouch", "qty": 1}]})
        phone = self.open("sheet", token=self.kim)
        phone.click("main [data-opens='defences'], main button:has-text('Defences')")
        phone.click(".spell-link:text-is('Hold Person')")
        phone.wait_for_selector(".action-sheet .f-facts")
        self.assertGreater(phone.locator(".action-sheet button:has-text('Cast at level')").count(), 0)
        phone.click(".action-sheet .spell-cond > summary:text-is('Paralyzed')")
        self.shows(phone, "Critical Hit", ".action-sheet .spell-cond")
        self.shot(phone, "spell-card")
        self.assertEqual(phone.crashed, [])

    def test_the_dm_reads_it_from_the_stat_block(self):
        dm = self.desk()
        dm.evaluate("async () => { const { openMonster } = await import('/modes/dm/shared.js'); openMonster('lich'); }")
        dm.locator(".spell-link:text-is('Fireball')").first.click()
        dm.locator(".action-sheet:has-text('taking 8d6 Fire damage')").last.wait_for()
        self.shot(dm, "spell-stat")
        self.assertEqual(dm.crashed, [])


if __name__ == "__main__":
    unittest.main()
