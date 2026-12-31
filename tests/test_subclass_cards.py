"""What a subclass is before and after it is chosen, two of them side by side, and a picture for homebrew."""
from __future__ import annotations

import json
import os

import tests.test_v36_keys as keys
import tests.test_words as words
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

DOT = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
EMBER = {"id": "ember-guard", "kind": "subclass", "name": "Ember Guard", "class": "fighter", "intro": "They stand where the fire is.",
         "features": [
             {"name": "Warm Hide", "level": 3, "text": "You are used to heat. Your hit points rise.", "effects": [{"type": "hp_bonus", "value": "level"}]},
             {"name": "Walk Through Fire", "level": 7, "text": "Flames part for you.", "effects": []}]}


class Shots(Screens):
    def shoot(self, page, name):
        if os.environ.get("SUB_SHOTS"):
            page.wait_for_timeout(300)
            page.screenshot(path=f"{os.environ['SUB_SHOTS']}/{name}.png", full_page=name.endswith("-page"))


class Cards(Shots):
    def build(self, sub=None, level=3, **more):
        self.keep("homebrew", {**EMBER, **more})
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "classes": [{"class": "fighter", "subclass": sub, "level": level}]})
        return self.open("build")

    def sub(self):
        return self.disk("characters", "kim")["classes"][0]["subclass"]

    def test_a_card_says_what_was_picked(self):
        page = self.build(picture=DOT)
        self.assertEqual(page.locator(".sub-card").count(), 0)
        page.select_option(".class-row select[aria-label='Subclass']", "ember-guard")
        page.wait_for_selector(".sub-card[data-subclass='ember-guard']")
        card = page.locator(".sub-card")
        for said in ("Ember Guard", "homebrew", "They stand where the fire is.", "Warm Hide", "You are used to heat.", "Walk Through Fire", "From level 7."):
            self.assertIn(said, card.inner_text())
        self.assertNotIn("From level 3", card.inner_text())
        self.assertEqual(card.locator("img.own-picture").get_attribute("src"), DOT)
        card.scroll_into_view_if_needed()
        self.shoot(page, "card")
        page.select_option(".class-row select[aria-label='Subclass']", "champion")
        page.wait_for_selector(".sub-card[data-subclass='champion']")
        self.assertIn("Improved Critical", card.inner_text())
        self.assertEqual(page.crashed, [])

    def test_two_side_by_side_and_one_is_taken(self):
        page = self.build(sub="champion", level=5)
        page.click("button:text-is('Compare two subclasses')")
        page.wait_for_selector(".sub-compare")
        self.shoot(page, "compare")
        both = page.locator(".sub-compare")
        cell = lambda name, at: both.locator(f"[aria-label='{name}, {at}']").inner_text()
        self.assertIn("Improved Critical", cell("Champion", "Level 3"))
        self.assertIn("Warm Hide", cell("Ember Guard", "Level 3"))
        self.assertIn("Nothing new", cell("Ember Guard", "Level 18"))
        self.assertIn("as it is now", cell("Champion", "On your sheet at level 5"))
        self.assertRegex(cell("Ember Guard", "On your sheet at level 5"), r"Hit points: \d+, now \d+")
        self.assertTrue(both.get_by_role("button", name="Champion is yours").is_disabled())
        self.assertEqual(self.sub(), "champion", "looking changes nothing")
        # The same one twice is no comparison.
        self.assertTrue(both.locator("select").nth(1).locator("option[value='champion']").is_disabled())
        wide = page.evaluate("() => document.documentElement.scrollWidth <= innerWidth && [...document.querySelectorAll('.sub-compare > *')].every((n) => n.getBoundingClientRect().right <= innerWidth)")
        self.assertTrue(wide)
        both.get_by_role("button", name="Choose Ember Guard").click()
        self.came(self.sub, "ember-guard")
        page.wait_for_selector(".sub-card[data-subclass='ember-guard']")
        self.assertEqual(page.crashed, [])

    def test_before_its_level_it_can_be_read_and_not_taken(self):
        page = self.build(level=1)
        page.click("button:text-is('Compare two subclasses')")
        page.wait_for_selector(".sub-compare")
        self.assertEqual(page.locator(".sub-compare button.act").count(), 0)
        self.assertIsNone(self.sub())

    def test_on_the_sheet_it_is_read_before_the_one_answer(self):
        self.keep("homebrew", EMBER)
        page = self.open("sheet")
        page.click("text=choices to make")
        pick = page.locator("select[aria-label='Fighter subclass']")
        pick.select_option("champion")
        page.wait_for_selector(".sub-card[data-subclass='champion']")
        page.click("button:text-is('Compare two subclasses')")
        page.click(".sub-compare button:text-is('Choose Ember Guard')")
        page.wait_for_selector(".sub-card[data-subclass='ember-guard']")
        self.assertEqual(pick.input_value(), "ember-guard")
        self.assertIsNone(self.sub(), "it still waits for the press")
        page.click(".choice-row:has(select[aria-label='Fighter subclass']) button")
        self.came(self.sub, "ember-guard")
        self.assertEqual(page.crashed, [])


class Pictures(keys.Kept, Shots):
    def bench(self, yes=True, **more):
        self.keep("homebrew", {**EMBER, **more})
        page = self.open("dm-setup", role="dm")
        page.evaluate("(y) => { window.asks = []; window.confirm = (t) => { window.asks.push(t); return y; }; }", yes)
        return page

    def brew(self):
        return self.disk("homebrew", "ember-guard")

    def drawn(self):
        return [b for _w, p, _k, b in self.box.asked if p == "inferences"]

    def with_ink(self):
        self.give("retrodiffusion")
        self.choose("homebrew_picture", "retrodiffusion", "rd_lite__default")

    def test_it_is_seen_first_and_then_kept(self):
        self.with_ink()
        page = self.bench()
        page.click("[aria-label='Picture of Ember Guard']")
        page.fill("[data-keep='picture:ember-guard']", "a shield in the fire")
        page.click("button:text-is('Draw a picture')")
        page.wait_for_selector("button:text-is('Keep it')")
        self.assertNotIn("picture", self.brew())
        self.shoot(page, "drawn")
        sent, = self.drawn()
        self.assertIn("A Fighter of the subclass Ember Guard. a shield in the fire.", sent["prompt"])
        for kept in ("Warm Hide", "where the fire is", "Flames part"):
            self.assertNotIn(kept, json.dumps(sent))
        asked, = page.evaluate("() => window.asks")
        self.assertIn(sent["prompt"], asked)
        page.click("button:text-is('Keep it')")
        self.came(lambda: self.brew().get("picture", "")[:14], "data:image/png")
        self.assertEqual({k: v for k, v in self.brew().items() if k not in ("picture", "updatedAt")}, EMBER)
        # Changed on the bench afterwards, it is still there.
        page.click("[aria-label='Edit Ember Guard']")
        page.fill(".hb-review .hb-name", "Ember Watch")
        page.locator(".hb-review").get_by_role("button", name="Save", exact=False).first.click()
        self.came(lambda: self.brew()["name"], "Ember Watch")
        self.assertTrue(self.brew().get("picture"))
        page.click("button:text-is('Remove the picture')")
        self.came(lambda: "picture" in self.brew(), False)
        self.assertEqual(page.crashed, [])

    def test_no_is_no_and_thrown_away_is_gone(self):
        self.with_ink()
        page = self.bench(yes=False)
        page.click("[aria-label='Picture of Ember Guard']")
        page.click("button:text-is('Draw a picture')")
        self.told(page, "Nothing was sent")
        self.assertEqual(self.drawn(), [])
        page.evaluate("() => { window.confirm = () => true; }")
        page.click("button:text-is('Draw a picture')")
        page.click("button:text-is('Throw it away')")
        page.wait_for_selector("button:text-is('Draw a picture')")
        self.assertNotIn("picture", self.brew())

    def test_a_species_keeps_its_picture_when_it_is_changed(self):
        self.keep("homebrew", {"id": "mossling", "kind": "species", "name": "Mossling", "custom": True, "about": "Small and green.", "size": "Small", "speed": 30,
                               "creatureType": "Humanoid", "text": "**Size:** Small\n\n**Speed:** 30 feet", "traits": [{"name": "Soft Step", "text": "You are quiet.", "effects": []}], "picture": DOT})
        page = self.bench()
        page.click("[aria-label='Edit Mossling']")
        page.fill(".hb-origin .hb-name", "Mossfolk")
        page.locator(".hb-origin").get_by_role("button", name="Save", exact=False).first.click()
        self.came(lambda: self.disk("homebrew", "mossling")["name"], "Mossfolk")
        self.assertEqual(self.disk("homebrew", "mossling")["picture"], DOT)

    def test_nobody_can_draw(self):
        page = self.bench()
        page.click("[aria-label='Picture of Ember Guard']")
        self.shows(page, "Nobody can draw here yet")
        page.wait_for_selector("button:text-is('Open Settings')")

    def test_a_picture_from_a_file_names_no_address(self):
        page = self.bench(picture="https://elsewhere.example/spy.png")
        self.assertEqual(page.evaluate("""async () => { const { ownPicture } = await import('/ui/art.js');
          return ['https://elsewhere.example/spy.png', 'data:image/svg+xml;base64,AAAA', 'data:text/html;base64,AAAA', null].map((picture) => ownPicture({ picture })); }"""), [None] * 4)
