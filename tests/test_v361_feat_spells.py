"""What a feat or a background gives by itself (3.6.1), in a browser."""
from __future__ import annotations

import os

import tests.test_words as words
from tests.doors import cast, hero_page, spell_card
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


class FeatSpells(Screens):
    def shoot(self, page, name):
        if os.environ.get("FEAT_SHOTS"):
            page.wait_for_timeout(300)
            page.screenshot(path=f"{os.environ['FEAT_SHOTS']}/{name}.png", full_page=True)

    def test_a_fighter_picks_them_and_casts_them(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "classes": [{"class": "fighter", "level": 4}],
                                 "choices": {"feat:fighter:4": "magic-initiate"}})
        page = self.open("sheet")
        page.set_viewport_size({"width": 390, "height": 844})
        hero_page(page, "spells")
        for key, value in (("list", "list-wizard"), ("ability", "int"), ("cantrip-1", "Fire Bolt"),
                           ("cantrip-2", "Light"), ("spell", "Magic Missile")):
            pick = page.locator(f"select[data-keep='choice:feat:fighter:4:{key}']")
            pick.wait_for()
            if key == "ability":
                self.shoot(page, "feat-pick")
            pick.select_option(value)
            page.locator(".choice", has=pick).locator("button:text-is('Choose')").click()
            self.came(lambda k=key: self.disk("characters", "kim")["choices"].get(f"feat:fighter:4:{k}"), value)
        missile = page.locator(".spell", has_text="Magic Missile")
        missile.wait_for()
        self.shoot(page, "feat-spells")
        spell_card(page, "Magic Missile")
        self.press(page, "Cast free", ".action-sheet")
        self.came(lambda: [e["payload"]["spell"] for e in self.story("spell_cast")], ["Magic Missile"])
        # The free one is used, and a fighter has no slot for another.
        page.click("main .spell.is-off:has-text('Magic Missile')")
        self.shows(page, "There is no slot left for it.", ".action-sheet")
        self.assertEqual(page.locator(".action-sheet .f-main").count(), 0)
        page.click(".sheet-x")
        cast(page, "Fire Bolt")
        self.came(lambda: [e["payload"]["spell"] for e in self.story("spell_cast")], ["Magic Missile", "Fire Bolt"])
        page.evaluate("location.hash = '#build'")
        page.wait_for_selector("[data-choice=spells]:has-text('Fire Bolt, Light, Magic Missile')")

    def test_the_skills_of_a_background(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "background": "soldier", "skills": ["perception"]})
        page = self.open("build")
        page.set_viewport_size({"width": 390, "height": 844})
        row = page.locator(".skill-pick", has_text="Athletics")
        row.wait_for()
        self.assertEqual((row.locator("input").is_checked(), row.locator("input").is_disabled()), (True, True))
        self.assertIn("Soldier gives Athletics and Intimidation", page.locator("[data-choice=skills]").inner_text())
        row.scroll_into_view_if_needed()
        self.shoot(page, "background-skills")
        page.locator(".skill-pick", has_text="Insight").locator("input").click()
        self.came(lambda: self.disk("characters", "kim")["skills"], ["perception", "insight"])
