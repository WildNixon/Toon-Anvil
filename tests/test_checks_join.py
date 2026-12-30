"""The two halves of a check at one table: what the player's sheet logs is what
the DM's desk was waiting for. Tools, another ability and second tries included.
"""
from __future__ import annotations

import unittest

import tests.test_words as words
from tests.doors import check_page, hero_page
from tests.test_checks_sheet import CARDS, FALL
from tests.test_link import hero
from tests.test_v37_fix_screens import DIE
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

FOLD = "[data-keep='party:check']"
KIM = f"{FOLD} li[data-hero='kim']"
# Thieves' Tools from the rogue in her, and Tactical Mind from the fighter.
BOTH = {"classes": [{"class": "rogue", "subclass": None, "level": 1}, {"class": "fighter", "subclass": None, "level": 2}],
        "abilities": {"str": 14, "dex": 16, "con": 12, "int": 12, "wis": 10, "cha": 10},
        "skills": ["stealth", "sleight of hand"]}


class OneCheck(Screens):
    def table(self, who):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), **who})
        self.host()
        phone = self.open("sheet", token=self.seat("Kim", "kim"))
        hero_page(phone, "checks")
        desk = self.open("dm-stage", role="dm", token=self.dm)
        desk.click(f"{FOLD} > summary")
        return desk, phone

    def ask(self, desk, what, skill="", ability=""):
        """Set the check at the desk and watch. What the desk says it waits for."""
        if desk.locator(f"{FOLD} button:text-is('Stop watching')").count():
            self.press(desk, "Stop watching", FOLD)
        desk.select_option(f"{FOLD} [data-keep='party:check:what']", what)
        if what.startswith("t:"):
            desk.select_option(f"{FOLD} [data-keep='party:check:skill']", skill)
        desk.select_option(f"{FOLD} [data-keep='party:check:ability']", ability)
        desk.fill(f"{FOLD} [data-keep='party:check:dc']", "15")
        self.press(desk, "Watch for it", FOLD)
        self.shows(desk, "still to roll", KIM)
        return desk.inner_text(f"{KIM} .call-said")

    def fall(self, phone, *faces):
        phone.evaluate("() => document.querySelector('#rollcards').replaceChildren()")
        phone.evaluate(FALL, list(faces))

    def roll(self, phone, at, ability="", dc=""):
        """Make it ready, say there what the DM said and which ability, and roll it."""
        phone.click(f'main [data-keep="{at}"]')
        if ability:
            phone.select_option("[data-keep='check:ability']", ability)
        phone.fill("[data-keep='check:dc']", dc)
        phone.click(".action-sheet .f-main")

    def test_tools_and_other_abilities(self):
        desk, phone = self.table(BOTH)
        tool = phone.locator("details[data-keep=\"tool:Thieves' Tools\"]")
        # what the desk asks, what the phone chooses, the faces, and how it reads: Dexterity +3, Intelligence +1, proficiency +2
        for what, skill, ability, faces, wait, said in (
            ("t:Thieves' Tools", "", "", (9,), "Thieves' Tools", "14 failed"),
            ("t:Thieves' Tools", "sleight of hand", "", (4, 11), "Thieves' Tools with Sleight of Hand", "16 passed"),
            ("t:Thieves' Tools", "sleight of hand", "int", (4, 11), "Thieves' Tools with Sleight of Hand and Intelligence", "14 failed"),
            ("s:sleight of hand", "", "", (10,), "Sleight of hand", "15 passed"),
            ("s:sleight of hand", "", "int", (10,), "Sleight of Hand with Intelligence", "13 failed"),
        ):
            with self.subTest(wait):
                self.assertEqual(self.ask(desk, what, skill, ability), f"still to roll {wait}")
                check_page(phone, "Tools" if what.startswith("t:") else "Skills")
                if what.startswith("t:") and tool.get_attribute("open") is None:
                    tool.locator("summary").first.click()
                if skill:
                    tool.locator("select").select_option(skill)
                self.fall(phone, *faces)
                self.roll(phone, "tool:Thieves' Tools:roll" if what.startswith("t:") else "skill:sleight of hand", ability)
                self.shows(desk, said, KIM)
        self.assertEqual(desk.crashed + phone.crashed, [])

    def test_every_second_try_reaches_the_desk(self):
        desk, phone = self.table({**BOTH, "inspiration": True, "effects": [DIE]})
        self.ask(desk, "s:stealth")
        self.fall(phone, 2, 3, 1, 12)
        self.roll(phone, "skill:stealth", dc="28")
        self.shows(desk, "7 failed", KIM)
        if phone.locator(f"{CARDS} .rc-more:visible").count():
            phone.click(f"{CARDS} .rc-more")
        phone.click(f"{CARDS} button:has-text('Tactical Mind')")
        self.shows(desk, "10 failed", KIM)
        phone.click(f"{CARDS} button:has-text('Bardic Inspiration')")
        self.shows(desk, "11 failed", KIM)
        phone.click(f"{CARDS} button:has-text('Roll again')")
        self.shows(desk, "21 passed", KIM)
        self.assertEqual(phone.locator(f"{CARDS} .rc-total").all_text_contents(), ["21"])
        self.assertEqual(desk.crashed + phone.crashed, [])

    def test_strength_while_raging(self):
        desk, phone = self.table({"classes": [{"class": "barbarian", "subclass": None, "level": 3}], "toggles": {"rage": "raging"},
                                  "skills": ["intimidation"]})
        self.ask(desk, "s:intimidation")
        self.fall(phone, 3, 12)
        self.assertIn("or as Strength", phone.inner_text("[data-keep='skill:intimidation']"))
        self.roll(phone, "skill:intimidation", "str")
        self.shows(desk, "17 passed", KIM)


if __name__ == "__main__":
    unittest.main()
