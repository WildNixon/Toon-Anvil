"""Build, one step at a time: from an empty hero to one who is ready, on a phone."""
from __future__ import annotations

import os

import tests.test_words as words
from tests import _ear as ear
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


class Steps(Screens):
    BUILD_WAY = None

    def shoot(self, page, name):
        if os.environ.get("BUILD_SHOTS"):
            page.wait_for_timeout(200)
            page.screenshot(path=f"{os.environ['BUILD_SHOTS']}/{name}.png")

    def fresh(self, token=None, **more):
        self.keep("characters", {**hero("kim", "New Character"), "species": None, "background": None, "skills": [], "inventory": [],
                                 "classes": [{"class": "fighter", "subclass": None, "level": 1}], "abilities": {a: 10 for a in ("str", "dex", "con", "int", "wis", "cha")}, "abilityMethod": "pointbuy", **more})
        page = self.open("build", token=token)
        page.set_viewport_size({"width": 390, "height": 844})
        return page

    def kim(self):
        return self.disk("characters", "kim")

    def go(self, page, name):
        page.click(f".build-next:has-text('Next: {name}')")
        page.wait_for_selector(f".build-step-head h3:text-is('{name}')")

    def answer(self, page):
        """The first answer to every question that is open on this step."""
        for _ in range(12):
            left = page.locator(".build-by-steps [data-choice] select").evaluate_all(
                "all => { const s = all.find((x) => !x.value && !x.disabled && x.options.length > 1); if (!s) return null; const o = [...s.options].find((y) => y.value); s.value = o.value; s.dispatchEvent(new Event('change', { bubbles: true })); return true; }")
            if not left:
                return
            page.wait_for_timeout(250)

    def test_from_nothing_to_ready(self):
        ear.fill(self.sandbox)
        page = self.fresh()
        page.wait_for_selector(".build-by-steps")
        self.shoot(page, "1-class")
        page.click(".gallery-card:has-text('Wizard')")
        page.wait_for_selector(".gallery-card.is-mine:has-text('Wizard')")
        self.shows(page, "was", ".build-numbers")
        self.go(page, "Background")
        self.assertEqual(page.evaluate("document.activeElement.textContent"), "Background", "the reader goes along")
        self.shoot(page, "2-background")
        page.click(".pick-card:has-text('Sage')")
        page.wait_for_selector(".pick-card.is-mine:has-text('Sage')")
        self.answer(page)
        self.go(page, "Species")
        page.click(".pick-card:has-text('Elf')")
        page.wait_for_selector(".pick-card.is-mine:has-text('Elf')")
        self.answer(page)
        self.shoot(page, "3-species")
        self.go(page, "Ability scores")
        self.shows(page, "A Wizard leans on Intelligence, then Constitution", ".build-suggest")
        self.shows(page, "15 points to spend", ".build-left")
        page.click("text=Set them for a Wizard")
        self.came(lambda: self.kim()["abilities"]["int"], 15)
        self.answer(page)
        self.shoot(page, "4-scores")
        self.go(page, "Skills")
        for skill in ("Medicine", "Nature"):
            page.locator(".skill-pick", has_text=skill).locator("input").click()
            page.wait_for_selector(f".skill-pick.is-on:has-text('{skill}')")
        self.assertEqual(page.locator(".build-left").count(), 0)
        self.shoot(page, "5-skills")
        self.go(page, "Spells")
        for query, press in (("Cantrips", "Learn"), ("Level 1", "Prepare")):
            for _ in range(8):
                page.click(f".build-levels button:text-is('{query}')")
                left = page.locator(f".pick-row button:text-is('{press}'):enabled")
                if not left.count():
                    break
                left.first.click()
                page.wait_for_timeout(200)
        self.shoot(page, "6-spells")
        self.go(page, "Gear")
        page.click("text=Take option A")
        page.wait_for_selector("text=Took option A")
        page.click(".build-next")
        self.shows(page, "Name and check: A name", ".questions")
        page.fill("[data-choice=name] input", "Ilse Varrow")
        page.keyboard.press("Tab")
        page.wait_for_selector(".build-ready")
        self.shoot(page, "7-check")
        kim = self.kim()
        self.assertEqual((kim["name"], kim["species"], kim["background"], kim["classes"][0]["class"], len(kim["spells"]["known"])), ("Ilse Varrow", "elf", "sage", "wizard", 3))
        ear.listen(page)
        for want in (["hero-ready"], []):            # once: whoever comes back to look hears nothing
            page.click(".build-next:text-is('Open the sheet')")
            page.wait_for_selector("main [data-rendered='sheet'] button:visible")
            self.assertEqual(ear.heard(page), want)
            page.evaluate("() => { location.hash = '#build'; }")
            page.wait_for_selector(".build-ready")
        self.assertEqual(page.crashed, [])

    def test_an_ancestry_says_what_it_does_and_what_a_change_would_do(self):
        page = self.fresh(species="goliath", classes=[{"class": "fighter", "subclass": None, "level": 5}])
        page.click(".build-steps button[aria-label*='Species']")
        box = "[data-choice='giant-ancestry']"
        # Before a pick: all six side by side, with what they do.
        self.shows(page, "What each one does", box)
        self.assertEqual(page.locator(f"{box} .told-one").count(), 6)
        self.shows(page, "deal 1d10 Fire damage more", box)
        self.assertNotIn("You would", page.inner_text(box))
        page.click(f"{box} .told-one:has-text('Stone giant')")
        self.came(lambda: self.kim()["choices"].get("giant-ancestry"), "stone")
        page.wait_for_selector(f"{box} .told-mine:has-text('take 1d12 plus your Constitution modifier less')")
        self.assertEqual(page.evaluate("document.activeElement.closest('[data-choice]')?.dataset.choice"), "giant-ancestry")
        page.wait_for_selector(f"{box} .told-one:has-text('Fire giant') .told-swap:text-is(\"You would lose Stone's Endurance and get Fire's Burn.\")")
        self.shoot(page, "ancestry")
        page.set_viewport_size({"width": 1366, "height": 768})
        self.shoot(page, "ancestry-wide")
        self.assertEqual(self.kim()["choices"]["giant-ancestry"], "stone", "to look is not to change")
        # An elf: spells and Speed come and go.
        page.click(".pick-card:has-text('Elf')")
        box = "[data-choice='elven-lineage']"
        page.select_option(f"{box} select", "high-elf")
        said = page.locator(f"{box} .told-one:has-text('Wood Elf') .told-swap")
        self.until(page, "(s) => /Speed 30 to 35/.test(document.querySelector(s)?.textContent)", f"{box} .told-one:last-child .told-swap")
        self.assertIn("lose Prestidigitation, Detect Magic, Misty Step and get Druidcraft, Longstrider, Pass without Trace", said.inner_text())
        self.assertNotIn("Free ", said.inner_text())
        self.assertEqual(page.crashed, [])

    def test_every_answer_of_a_species_has_its_words(self):
        import json
        from tests._harness import ROOT
        for name, traits in json.loads((ROOT / "app/data/srd-effects.json").read_text("utf-8"))["species"].items():
            for effects in traits.values() if isinstance(traits, dict) else []:
                for e in effects:
                    if e["type"] == "choice" and "options" in e:
                        self.assertEqual([o["label"] for o in e["options"] if not o.get("text")], [], name)

    def test_a_pick_is_taken_back_and_nothing_else(self):
        page = self.fresh()
        page.wait_for_selector(".build-by-steps")
        self.assertTrue(page.is_disabled("[data-keep='build:undo']"))
        page.click(".gallery-card:has-text('Rogue')")
        self.came(lambda: self.kim()["classes"][0]["class"], "rogue")
        page.click(".gallery-card:has-text('Bard')")
        self.came(lambda: self.kim()["classes"][0]["class"], "bard")
        page.click("[aria-label^='Step'][aria-label*='Gear']")
        page.click("text=Take option A")
        page.wait_for_selector("text=Took option A")
        page.click("[data-keep='build:undo']")
        self.came(lambda: self.kim()["classes"][0]["class"], "rogue")
        self.assertTrue(self.kim()["inventory"], "what was taken into the pack stays")
        page.click("[data-keep='build:undo']")
        self.came(lambda: self.kim()["classes"][0]["class"], "fighter")
        page.wait_for_selector("[data-keep='build:undo']:disabled")
        self.assertEqual(page.crashed, [])

    def test_two_quick_presses_take_two_picks_back(self):
        page = self.fresh()
        page.wait_for_selector(".build-by-steps")
        for name in ("Rogue", "Bard"):
            page.click(f".gallery-card:has-text('{name}')")
            self.came(lambda: self.kim()["classes"][0]["class"], name.lower())
        page.wait_for_selector("[data-keep='build:undo']:enabled")
        page.evaluate("() => { const b = document.querySelector(\"[data-keep='build:undo']\"); b.click(); b.click(); }")
        self.came(lambda: self.kim()["classes"][0]["class"], "fighter")
        page.wait_for_selector("[data-keep='build:undo']:disabled")
        self.assertEqual(page.crashed, [])

    def test_a_screen_drawn_while_a_pick_is_saved_keeps_the_way_back(self):
        page = self.fresh()
        page.wait_for_selector(".build-by-steps")
        page.click(".gallery-card:has-text('Rogue')")
        self.came(lambda: self.kim()["classes"][0]["class"], "rogue")
        page.wait_for_selector("[data-keep='build:undo']:enabled")
        held = []
        page.route("**/api/characters/**", lambda r: r.fallback() if r.request.method == "GET" else held.append(r))
        page.click(".gallery-card:has-text('Bard')")
        for _ in range(400):
            if held:
                break
            page.wait_for_timeout(20)
        self.assertTrue(held, "nothing was saved")
        page.click(".build-way button:has-text('Step by step')")          # draws it anew
        for r in held:
            r.continue_()
        page.unroute("**/api/characters/**")
        self.came(lambda: self.kim()["classes"][0]["class"], "bard")
        for back in ("rogue", "fighter"):
            page.click("[data-keep='build:undo']:enabled")
            self.came(lambda: self.kim()["classes"][0]["class"], back)
        page.wait_for_selector("[data-keep='build:undo']:disabled")
        self.assertEqual(page.crashed, [])

    def test_undo_pressed_while_a_pick_is_saved_takes_back_that_pick(self):
        """It took back the one before as well: the screen did not know yet of the pick that was on its way."""
        page = self.fresh()
        page.wait_for_selector(".build-by-steps")
        page.click(".gallery-card:has-text('Rogue')")
        self.came(lambda: self.kim()["classes"][0]["class"], "rogue")
        page.wait_for_selector("[data-keep='build:undo']:enabled")
        held, sent = [], []
        page.route("**/api/characters/**", lambda r: r.fallback() if r.request.method == "GET" else (sent.append(r.request.post_data or ""), r.continue_() if len(sent) > 1 else held.append(r)))
        page.click(".gallery-card:has-text('Bard')")
        for _ in range(400):
            if held:
                break
            page.wait_for_timeout(20)
        self.assertTrue(held, "nothing was saved")
        page.click("[data-keep='build:undo']:enabled")
        page.wait_for_timeout(200)
        held[0].continue_()
        for _ in range(400):
            if len(sent) > 1:
                break
            page.wait_for_timeout(20)
        self.assertGreater(len(sent), 1, "nothing was taken back")
        page.wait_for_timeout(500)
        self.assertEqual(self.kim()["classes"][0]["class"], "rogue")
        page.click("[data-keep='build:undo']:enabled")
        self.came(lambda: self.kim()["classes"][0]["class"], "fighter")
        self.assertEqual(page.crashed, [])

    def test_looking_ahead_saves_nothing(self):
        page = self.fresh()
        page.wait_for_selector(".build-by-steps")
        before = self.kim()
        page.click(".look-ahead > summary")
        page.wait_for_selector(".look-ahead .rises")
        page.select_option("[aria-label='How many']", "4")
        page.wait_for_selector(".look-ahead .stat:has-text('Attacks each turn')")
        page.select_option("[aria-label='More levels of']", "wizard")
        page.wait_for_selector(".look-ahead .stat:has-text('spell slots')")
        page.locator(".look-ahead").scroll_into_view_if_needed()
        self.shoot(page, "8-ahead")
        self.assertEqual(self.kim(), before)
        self.assertEqual(page.crashed, [])

    def test_the_way_is_kept_on_this_device(self):
        page = self.fresh()
        page.click("text=All on one page")
        page.wait_for_selector("[data-choice=skills]")
        self.assertEqual(page.locator(".build-by-steps").count(), 0)
        page.reload()
        page.wait_for_selector("[data-choice=skills]")
        page.click("text=Step by step")
        page.wait_for_selector(".build-by-steps")
        self.assertEqual(page.crashed, [])

    def test_the_steps_go_when_the_forge_closes_and_come_with_a_level(self):
        self.host()
        self.keep("characters", hero("kim", "Kim Ironhand"))
        token = self.seat("Ann", claim="kim")
        self.post("/api/table/forge", {"open": True}, token=self.dm)
        page = self.open("build", token=token)
        self.shows(page, "The forge is open")
        page.click(".build-way button:has-text('Step by step')")
        page.wait_for_selector(".build-by-steps")
        self.post("/api/table/forge", {"open": False}, token=self.dm)
        page.wait_for_function("() => !document.querySelector('.build-by-steps')?.checkVisibility()")
        level = self.kim()["classes"][0]["level"]
        self.assertEqual(self.post("/api/table/grant", {"characterId": "kim", "level": level + 1}, token=self.dm).status, 200)
        page.goto(f"{self.base}/#hero")
        page.goto(f"{self.base}/#build")
        page.wait_for_selector(".build-by-steps")
        self.shows(page, f"you can reach level {level + 1}")
        box = page.locator(".build-by-steps input[type=number]").first
        box.fill(str(level + 1))
        box.press("Tab")
        self.came(lambda: self.kim()["classes"][0]["level"], level + 1)
        self.assertEqual(page.crashed, [])

    def test_it_fits_every_width(self):
        page = self.fresh(species="elf", background="sage")
        page.wait_for_selector(".build-by-steps")
        for width, height in ((320, 640), (390, 844), (1366, 768)):
            page.set_viewport_size({"width": width, "height": height})
            for i in range(page.locator(".build-steps button").count()):
                page.locator(".build-steps button").nth(i).click()
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width, (width, i))
            self.shoot(page, f"9-wide-{width}")
        page.locator(".build-steps button").first.click()
        self.shoot(page, "10-desk-class")


if __name__ == "__main__":
    words.unittest.main()
