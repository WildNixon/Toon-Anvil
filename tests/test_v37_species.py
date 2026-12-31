"""The skill of a species is a question of its own in Build (3.7), in a browser."""
from __future__ import annotations

import os

import tests.test_words as words
from tests.doors import check_page, hero_page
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

    def ticked(self, page, select):
        return [t for t in page.locator(f"{select} option").all_text_contents() if "already ticked" in t]

    def guide(self, page):
        at = page.locator("#level-guide")
        return at.inner_text() if at.count() else ""

    def from_whom(self, page, skill, who):
        """The Hero says that they are trained in it, and by what."""
        hero_page(page, "checks")
        check_page(page, "Skills")
        page.click(f"button.skill.is-prof:has-text('{skill}')")
        self.shows(page, f"Trained in it by {who}.", ".action-sheet")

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
        self.assertFalse({"athletics", "intimidation"} & set(self.offered(page, HUMAN)))
        self.came(lambda: self.ticked(page, HUMAN), ["Insight (already ticked)", "Perception (already ticked)"])
        self.shoot(page, "asked", HUMAN)
        page.select_option(HUMAN, "survival")
        self.came(lambda: self.kim().get("choices"), {"species:skillful": "survival"})
        page.wait_for_selector(".skill-pick:has-text('from Human')")
        self.assertEqual(self.row(page, "Survival"), (True, True, True))
        self.assertEqual(page.locator("#level-guide button:text-is('Skill from Human')").count(), 0)
        self.assertEqual(self.kim()["skills"], ["perception", "insight"])
        self.shoot(page, "class-skills", ".skill-pick:has-text('Survival')")
        page.click("#modes [data-place='hero']")
        self.from_whom(page, "Survival", "Human")
        self.shoot(page, "sheet", "button.skill:has-text('Survival')")
        self.assertEqual(page.crashed, [])

    def test_it_goes_with_the_species(self):
        page = self.build(choices={"species:skillful": "survival"})
        page.wait_for_selector(HUMAN)
        page.select_option("[data-choice=species] select", "elf")
        page.wait_for_selector(ELF)
        self.assertEqual(self.offered(page, ELF), ["insight", "perception", "survival"])
        self.came(lambda: self.ticked(page, ELF), ["Insight (already ticked)", "Perception (already ticked)"])
        self.assertEqual(self.row(page, "Survival"), (False, True, False))     # both class skills are chosen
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
        self.came(lambda: self.kim().get("choices"), {"species:skillful": "survival"})
        page.wait_for_selector(".skill-pick:has-text('from Human')")
        self.assertEqual(self.row(page, "Survival"), (True, True, True))
        self.assertNotIn("more skill", self.guide(page))

    def test_an_elf_who_ticked_all_three_is_still_asked(self):
        page = self.build(species="elf", background="acolyte", skills=["perception", "stealth"],
                          classes=[{"class": "ranger", "level": 1, "subclass": None}])
        page.wait_for_selector(ELF)
        page.locator(".skill-pick", has_text="Survival").locator("input").check()
        self.came(lambda: sorted(self.kim()["skills"]), ["perception", "stealth", "survival"])
        page.wait_for_selector("#level-guide button:text-is('Skill from Elf')")
        self.came(lambda: self.ticked(page, ELF), ["Perception (already ticked)", "Survival (already ticked)"])
        self.shoot(page, "elf-all-ticked", ELF)
        page.select_option(ELF, "perception")
        page.wait_for_selector("#level-guide button:text-is('1 more skill')")
        page.locator(".skill-pick", has_text="Nature").locator("input").check()
        self.until(page, "() => !/more skill|Skill from/.test(document.querySelector('#level-guide')?.innerText || '')")
        self.assertEqual(page.crashed, [])

    def test_a_homebrew_subclass_asks_as_well(self):
        """Four ticks, two of them for the subclass: asked for, and never called too many."""
        words = "You gain proficiency in two skills of your choice."
        self.keep("homebrew", {"id": "hb", "kind": "subclass", "class": "fighter", "name": "Scholar", "features": [
            {"level": 3, "name": "Learned", "text": words, "effects": [{"type": "proficiency", "kind": "skill", "values": [], "choose": 2}]}]})
        page = self.build(species="orc", skills=["perception", "insight", "arcana", "history"],
                          classes=[{"class": "fighter", "level": 3, "subclass": "hb"}])
        first, second = ("[data-choice='brew:hb:learned-%d'] select" % n for n in (1, 2))
        page.wait_for_selector(second)
        self.assertNotIn("too many", self.guide(page))
        self.assertIn("Arcana (already ticked)", self.ticked(page, first))
        self.shoot(page, "homebrew", first)
        page.select_option(first, "arcana")
        self.came(lambda: self.kim().get("choices"), {"brew:hb:learned-1": "arcana"})
        page.select_option(second, "history")
        self.came(lambda: self.kim().get("choices"), {"brew:hb:learned-1": "arcana", "brew:hb:learned-2": "history"})
        self.until(page, "() => !/skill/i.test(document.querySelector('#level-guide')?.innerText || '')")
        box = page.locator(".skill-pick", has_text="Arcana")
        self.assertTrue("from Learned" in box.inner_text() and box.locator("input").is_disabled())
        page.click("#modes [data-place='hero']")
        self.from_whom(page, "Arcana", "Learned")
        self.assertEqual(page.crashed, [])

    def test_nothing_left_to_name_says_why(self):
        more = {"species": "elf", "background": "acolyte", "feats": ["skilled"], "skills": ["stealth"],
                "choices": {"feat:listed-1:pick-1": "Perception", "feat:listed-1:pick-2": "Survival"}}
        page = self.build(**more)
        page.wait_for_selector("[data-choice='species:keen-senses']:has-text('Perception from Skilled')")
        self.assertEqual(self.offered(page, ELF), [])
        self.assertIn("Skill from Elf", self.guide(page))
        self.shoot(page, "nothing-left", ELF)
        page.click("#modes [data-place='hero']")
        hero_page(page, "choices")
        page.wait_for_selector(".choice:has-text('Skill from Elf')", state="attached")
        self.assertIn("The rules give no other skill",
                      page.locator(".choice", has_text="Skill from Elf").first.text_content())

    def test_a_wrong_answer_is_put_right(self):
        page = self.build(skills=["perception", "insight", "survival"])
        page.wait_for_selector(HUMAN)
        page.select_option(HUMAN, "perception")
        self.came(lambda: self.kim().get("choices"), {"species:skillful": "perception"})
        page.wait_for_selector(".skill-pick:has-text('Perception'):has-text('from Human')")
        page.select_option(HUMAN, "survival")
        page.wait_for_selector(".skill-pick:has-text('Survival'):has-text('from Human')")
        self.assertEqual([self.row(page, s)[0] for s in ("Perception", "Insight", "Survival")], [True] * 3)
        self.assertNotIn("more skill", self.guide(page))
        page.select_option(HUMAN, "stealth")
        page.wait_for_selector("text=Survival is given up.")

    def test_a_skill_from_skilled_says_so(self):
        page = self.build(choices={"feat:species": "skilled", "feat:species:pick-1": "Stealth"})
        page.wait_for_selector(".skill-pick:has-text('Stealth'):has-text('from Skilled')")
        page.click("#modes [data-place='hero']")
        self.from_whom(page, "Stealth", "Skilled")

    def test_answered_at_the_table_with_the_forge_closed(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "background": "soldier",
                                 "skills": ["perception", "insight", "survival"]})
        self.host()
        token = self.seat("Ann", claim="kim")
        self.post("/api/table/forge", {"open": False}, token=self.dm)
        page = self.open("sheet", token=token)
        hero_page(page, "choices")
        pick = page.locator("select[aria-label='Skill from Human']")
        pick.wait_for(state="attached")
        page.evaluate("() => document.querySelectorAll('details').forEach((d) => { d.open = true; })")
        pick.select_option("survival")
        self.assertIn("Survival (already ticked)", pick.locator("option").all_text_contents())
        page.locator(".choice", has=pick).locator("button:text-is('Choose')").click()
        self.came(lambda: self.kim().get("choices"), {"species:skillful": "survival"})
        self.from_whom(page, "Survival", "Human")
        self.assertEqual(self.kim()["skills"], ["perception", "insight", "survival"])
        self.assertEqual(page.crashed, [])

    def lines(self, page):
        page.wait_for_selector(".is-hero-choices .accent", state="attached")
        return page.locator(".is-hero-choices .owed").all_text_contents()

    def test_taken_back_when_the_class_is_full(self):
        page = self.build(skills=["perception", "insight", "survival"], choices={"species:skillful": "perception"})
        page.wait_for_selector(HUMAN)
        self.assertNotIn("too many", self.guide(page))
        page.select_option(HUMAN, "")
        page.wait_for_selector("#level-guide button:text-is('1 class skill too many')")
        self.assertEqual(self.kim()["skills"], ["perception", "insight", "survival"])
        self.shoot(page, "too-many", "#level-guide")
        page.select_option(HUMAN, "acrobatics")
        self.until(page, "() => !/Skill from/.test(document.querySelector('#level-guide').innerText)")
        self.assertIn("1 class skill too many", self.guide(page))
        page.click("#level-guide button:text-is('1 class skill too many')")
        self.assertTrue(page.evaluate("() => Boolean(document.activeElement.closest('[data-choice=skills]'))"))
        page.locator(".skill-pick", has_text="Survival").locator("input").uncheck()
        self.until(page, "() => !/too many/.test(document.querySelector('#level-guide')?.innerText || '')")
        self.assertEqual(page.crashed, [])

    def test_skilled_and_the_background_give_the_same(self):
        page = self.build(classes=[{"class": "cleric", "level": 1, "subclass": None}], skills=["medicine", "persuasion"],
                          choices={"species:skillful": "survival", "feat:species": "skilled", "feat:species:pick-1": "Religion",
                                   "feat:species:pick-2": "Stealth", "feat:species:pick-3": "Arcana"})
        page.wait_for_selector(HUMAN)
        self.assertNotIn("taken twice", page.locator("main").inner_text())
        page.select_option("[data-choice=background] select", "acolyte")
        page.wait_for_selector("#level-guide button:text-is('Religion is taken twice (Skilled: skill or tool 1)')")
        page.wait_for_selector("[data-choice='feat:species:pick-1']:has-text('Religion is taken twice. It counts once.')")
        self.shoot(page, "twice", "#level-guide")
        page.click("#modes [data-place='hero']")
        hero_page(page, "choices")
        self.assertEqual(self.lines(page), ["Religion is taken twice (Skilled: skill or tool 1)"])
        self.shoot(page, "twice-play", ".is-hero-choices .owed")

    def test_play_says_what_build_owes_with_the_forge_closed(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "species": "elf", "background": "acolyte",
                                 "classes": [{"class": "ranger", "level": 1, "subclass": None}],
                                 "skills": ["perception", "stealth", "survival"]})
        self.host()
        token = self.seat("Ann", claim="kim")
        self.post("/api/table/forge", {"open": False}, token=self.dm)
        page = self.open("sheet", token=token)
        hero_page(page, "choices")
        pick = page.locator("select[aria-label='Skill from Elf']")
        pick.wait_for(state="attached")
        self.assertEqual(self.lines(page), [])
        page.evaluate("() => document.querySelectorAll('details').forEach((d) => { d.open = true; })")
        pick.select_option("perception")
        page.locator(".choice", has=pick).locator("button:text-is('Choose')").click()
        page.wait_for_selector(".is-hero-choices .owed:text-is('1 more skill')")
        self.assertIn("Build does this when the DM opens it.", page.inner_text(".is-hero-choices"))
        self.assertEqual(page.locator("#rb-menu button:text-is('Build')").count(), 0)
        self.shoot(page, "play-owed", ".is-hero-choices .owed")
        self.assertEqual(page.crashed, [])
