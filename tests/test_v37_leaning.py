"""Advantage that a rule gives is rolled, and the card says who gave it (3.7), in a browser."""
from __future__ import annotations

import os

import tests.test_words as words
from tests.doors import check_page, hero_page
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


class Leaning(Screens):
    def rolled(self, label):
        return [(r["advantage"], len(r["faces"])) for r in (e["payload"] for e in self.story("roll")) if r.get("label") == label]

    def test_a_raging_barbarian(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "toggles": {"rage": "raging"},
                                 "classes": [{"class": "barbarian", "level": 3, "subclass": None}]})
        page = self.open("sheet")
        page.set_viewport_size({"width": 390, "height": 844})
        hero_page(page, "checks")
        for tab, button, label, by in (("Saves", "button.ability-save[aria-label^='Dexterity'][aria-label$='with advantage']", "DEX save", "Danger Sense"),
                                       ("Saves", "button.ability-save[aria-label^='Strength'][aria-label$='with advantage']", "STR save", "Rage"),
                                       ("Skills", "button.skill:has-text('Athletics'):has-text('advantage')", "Athletics", "Rage")):
            check_page(page, tab)
            page.locator(button).click()
            # Who gives it is said before the roll too.
            self.shows(page, f"Advantage: {by}", ".action-sheet .f-cast-words")
            page.click(".action-sheet .f-main")
            page.locator(f"#rollcards .rollcard:has-text('{label}'):has-text('{by}')").first.wait_for()
            self.came(lambda label=label: self.rolled(label), [(True, 2)])
        check_page(page, "Saves")
        page.locator("button.ability-save[aria-label^='Wisdom']").click()
        self.assertNotIn("dvantage", page.inner_text(".action-sheet .f-cast-words"))
        page.click(".action-sheet .f-main")
        self.came(lambda: self.rolled("WIS save"), [(False, 1)])
        if os.environ.get("LEAN_SHOTS"):
            for w in (390, 1300):
                page.set_viewport_size({"width": w, "height": 844})
                page.locator("button.ability-save").first.scroll_into_view_if_needed()
                page.wait_for_timeout(300)
                page.screenshot(path=f"{os.environ['LEAN_SHOTS']}/leaning-{w}.png")
        self.assertEqual(page.crashed, [])
