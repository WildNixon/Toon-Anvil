"""The skill of a species is a question of its own in Build (3.7), in a browser."""
from __future__ import annotations

import os

import tests.test_words as words
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
HUMAN = "[data-choice='species:skillful'] select"
ELF = "[data-choice='species:keen-senses'] select"


class SpeciesSkills(Screens):
    def build(self, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "background": "soldier",
                                 "skills": ["perception", "insight"], **more})
        page = self.open("build")
        page.set_viewport_size({"width": 390, "height": 844})
        return page

    def kim(self):
        return self.disk("characters", "kim")

    def offered(self, page, select):
        return page.locator(f"{select} option").evaluate_all("(all) => all.map((o) => o.value).filter(Boolean)")

    def row(self, page, skill):
        box = page.locator(".skill-pick", has_text=skill)
        return box.locator("input").is_checked(), box.locator("input").is_disabled(), "from Human" in box.inner_text()

    def shoot(self, page, name, at):
        if os.environ.get("SPECIES_SHOTS"):
            for w in (390, 1300):
                page.set_viewport_size({"width": w, "height": 844})
                page.locator(at).first.scroll_into_view_if_needed()
                page.wait_for_timeout(300)
                page.screenshot(path=f"{os.environ['SPECIES_SHOTS']}/{name}-{w}.png")
            page.set_viewport_size({"width": 390, "height": 844})

    def test_a_human_is_asked_and_the_sheet_says_so(self):
        page = self.build()
        page.click("#level-guide button:text-is('Skill from Human')")
        self.until(page, "(s) => document.activeElement === document.querySelector(s)", HUMAN)
        self.assertFalse({"perception", "insight", "athletics", "intimidation"} & set(self.offered(page, HUMAN)))
        self.shoot(page, "asked", HUMAN)
        page.select_option(HUMAN, "survival")
        self.came(lambda: self.kim().get("choices"), {"species:skillful": "survival"})
        page.wait_for_selector(".skill-pick:has-text('from Human')")
        self.assertEqual(self.row(page, "Survival"), (True, True, True))
        self.assertEqual(page.locator("#level-guide button:text-is('Skill from Human')").count(), 0)
        self.assertEqual(self.kim()["skills"], ["perception", "insight"])
        self.shoot(page, "class-skills", ".skill-pick:has-text('Survival')")
        page.click("nav button:text-is('Play')")
        page.wait_for_selector("button.skill.is-prof:has-text('Survival'):has-text('from Human')")
        self.shoot(page, "sheet", "button.skill:has-text('Survival')")
        self.assertEqual(page.crashed, [])

    def test_it_goes_with_the_species(self):
        page = self.build(choices={"species:skillful": "survival"})
        page.wait_for_selector(HUMAN)
        page.select_option("[data-choice=species] select", "elf")
        page.wait_for_selector(ELF)
        self.assertEqual(self.offered(page, ELF), ["survival"], "the other two are ticked for the class")
        self.assertEqual(self.row(page, "Survival"), (False, False, False))
        self.came(lambda: self.kim().get("choices"), {})
        page.select_option("[data-choice=species] select", "orc")
        self.until(page, "(s) => !document.querySelector(s)", ELF)
        page.select_option("[data-choice=species] select", "human")
        page.wait_for_selector(HUMAN)
        self.assertEqual(page.input_value(HUMAN), "")

    def test_an_old_human_who_ticked_it_for_the_class(self):
        page = self.build(skills=["perception", "insight", "survival"])
        page.wait_for_selector(HUMAN)
        self.assertEqual((page.input_value(HUMAN), self.kim()["skills"]), ("", ["perception", "insight", "survival"]))
        self.assertNotIn("more skill", page.locator("#level-guide").inner_text())
        self.assertEqual(self.row(page, "Survival"), (True, False, False))
        self.shoot(page, "old-human", HUMAN)
        page.select_option(HUMAN, "survival")
        self.came(lambda: (self.kim()["skills"], self.kim().get("choices")),
                  (["perception", "insight"], {"species:skillful": "survival"}))
        page.wait_for_selector(".skill-pick:has-text('from Human')")
        self.assertEqual(self.row(page, "Survival"), (True, True, True))

    def test_answered_at_the_table_with_the_forge_closed(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "background": "soldier",
                                 "skills": ["perception", "insight", "survival"]})
        self.host()
        token = self.seat("Ann", claim="kim")
        self.post("/api/table/forge", {"open": False}, token=self.dm)
        page = self.open("sheet", token=token)
        pick = page.locator("select[aria-label='Skill from Human']")
        pick.wait_for(state="attached")
        page.evaluate("() => document.querySelectorAll('details').forEach((d) => { d.open = true; })")
        pick.select_option("survival")
        page.locator(".choice", has=pick).locator("button:text-is('Choose')").click()
        page.wait_for_selector("button.skill:has-text('Survival'):has-text('from Human')")
        self.came(lambda: self.kim().get("choices"), {"species:skillful": "survival"})
        self.assertEqual(self.kim()["skills"], ["perception", "insight", "survival"])
        self.assertEqual(page.crashed, [])
