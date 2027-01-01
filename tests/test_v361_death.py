"""Death saves with advantage, and conditions that do something (3.6.1), in a browser.

The sheet and the DM's fight roll them like any other save: the hero's own
rules count by themselves, and the roll mode somebody armed counts too.
"""
from __future__ import annotations

import os

import tests.test_words as words
from tests.doors import check_page, hero_page, hub
from tests.test_link import hero
from tests.test_words import Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


class DeathSaves(Screens):
    def down(self, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "hp": {"current": 0, "max": 28, "temp": 0},
                                 "deathSaves": {"successes": 0, "failures": 0}, **more})

    def rolled(self):
        """Every death save in the story: how many dice, and which way."""
        return [(len(r["faces"]), r["advantage"], r["disadvantage"]) for r in
                (e["payload"] for e in self.story("roll")) if r.get("label") == "Death save"]

    def shoot(self, page, name):
        if os.environ.get("DEATH_SHOTS"):
            page.wait_for_timeout(300)
            page.screenshot(path=f"{os.environ['DEATH_SHOTS']}/{name}.png")

    def test_the_armed_mode_counts_once(self):
        self.down()
        page = self.open("sheet")
        page.set_viewport_size({"width": 390, "height": 844})
        # Two 20s, once in 400, bring the hero back up, and then the bar for the next roll is rightly gone.
        page.evaluate("""() => { Math.random = () => 0.5; crypto.getRandomValues = (a) => {
          for (let i = 0; i < a.length; i += 1) a[i] = Math.floor(0.5 * (2 ** (8 * a.BYTES_PER_ELEMENT) - 1)); return a; }; }""")
        page.click("#rollmode button:text-is('Disadvantage')")
        page.click("main button:text-is('Death save')")
        self.came(self.rolled, [(2, False, True)])
        self.assertEqual(page.locator("#rollmode [aria-pressed=true]").inner_text(), "Normal")

    def test_a_champion_has_it_without_asking(self):
        self.down(classes=[{"class": "fighter", "level": 18, "subclass": "champion"}])
        page = self.open("sheet")
        page.set_viewport_size({"width": 390, "height": 844})
        button = page.locator("main button:text-is('Death save, with advantage')")
        button.scroll_into_view_if_needed()
        self.shoot(page, "sheet")
        button.click()
        self.came(self.rolled, [(2, True, False)])

    def test_given_by_hand_in_solo_combat(self):
        self.down()
        page = self.open("combat")
        page.click("main button:text-is('New encounter')")
        page.click("main button:has-text('Add Kim Ironhand')")
        # Two dice that never fall alike: a 2 and a 19, also when many are drawn at once.
        page.evaluate("""() => { let n = 0; const x = () => (n++ % 2 ? 0.93 : 0.06); Math.random = x;
          crypto.getRandomValues = (a) => { for (let i = 0; i < a.length; i += 1) {
            a[i] = Math.floor(x() * (2 ** (8 * a.BYTES_PER_ELEMENT) - 1)); } return a; }; }""")
        page.click(".fighter button[aria-label='More for Kim Ironhand']")
        self.shoot(page, "solo-menu")
        page.click("button:text-is('Death save: give it advantage')")
        self.came(lambda: [e["payload"]["roll"] for e in self.story("death_save")], [19])
        self.came(lambda: self.disk("characters", "kim")["deathSaves"], {"successes": 1, "failures": 0})


class Rests(Screens):
    def sick(self, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "classes": [{"class": "barbarian", "level": 5}],
                                 "hp": {"current": 20, "temp": 0}, "toggles": {"rage": "raging"}, "concentration": "Bless",
                                 "conditions": ["Poisoned", "Petrified", "Frightened"], "exhaustion": 2, **more})

    def rest(self, kind):
        page = self.open("sheet")
        page.set_viewport_size({"width": 390, "height": 844})
        page.click("[data-door='rest']")
        page.click(f".action-sheet button:text-is('{kind}')")
        page.wait_for_selector(".rest-over")
        if os.environ.get("DEATH_SHOTS"):
            page.wait_for_timeout(300)
            page.screenshot(path=f"{os.environ['DEATH_SHOTS']}/{kind.replace(' ', '-')}.png")
        return page

    def now(self):
        kim = self.disk("characters", "kim")
        return [kim["conditions"], kim.get("exhaustion"), kim["toggles"].get("rage"), kim.get("concentration")]

    def test_a_night_ends_all_but_what_the_player_keeps(self):
        self.sick()
        page = self.rest("Long rest")
        self.assertFalse(page.locator(".rest-over label:has-text('Petrified') input").is_checked())
        page.uncheck(".rest-over label:has-text('Frightened') input")
        page.click("button:text-is('Take the rest')")
        self.came(self.now, [["Petrified", "Frightened"], 1, "calm", None])
        self.came(lambda: [e["payload"]["condition"] for e in self.story("condition_cleared")], ["Poisoned"])

    def test_not_now_changes_nothing(self):
        self.sick()
        before = self.now()
        page = self.rest("Long rest")
        page.click("button:text-is('Cancel')")
        page.wait_for_selector(".rest-over", state="detached")
        self.assertEqual((self.now(), self.story("rest_long")), (before, []))

    def test_an_hour_ends_what_lasts_minutes(self):
        self.sick()
        page = self.rest("Short rest")
        page.check(".rest-over label:has-text('Frightened') input")
        page.click("button:text-is('Take the rest')")
        self.came(self.now, [["Poisoned", "Petrified"], 2, "calm", None])

    def test_a_spell_of_eight_hours_is_kept(self):
        self.sick(concentration="Control Weather", conditions=["Poisoned"])
        page = self.rest("Short rest")
        page.click("button:text-is('Take the rest')")
        self.came(self.now, [["Poisoned"], 2, "calm", "Control Weather"])

    def test_a_wizard_is_told_of_arcane_recovery(self):
        self.sick(classes=[{"class": "wizard", "level": 4}], toggles={}, conditions=["Prone"])
        page = self.rest("Short rest")
        page.click("button:text-is('Take the rest')")
        page.wait_for_selector("text=You can use Arcane Recovery now")


class Conditions(Screens):
    def test_a_tap_on_the_sheet_changes_the_rolls(self):
        page = self.open("sheet")
        page.set_viewport_size({"width": 390, "height": 844})
        hero_page(page, "defences")
        page.locator("summary:has-text('Conditions')").click()
        for name in ("Poisoned", "Restrained", "Stunned"):
            page.click(f"details button:text-is('{name}')")
            page.wait_for_selector(f".condition-note:has-text('{name}:')")
        page.locator(".condition-note").first.scroll_into_view_if_needed()
        if os.environ.get("DEATH_SHOTS"):
            page.screenshot(path=f"{os.environ['DEATH_SHOTS']}/conditions.png")
        hub(page)
        self.assertIn("restrained", page.locator(".h-number:has-text('Speed')").inner_text().lower())
        hero_page(page, "checks")
        page.click("[data-keep='skill:stealth']")
        # What is on them is in the forecast already.
        self.shows(page, "Poisoned", ".action-sheet")
        self.shows(page, "Disadvantage", ".action-sheet .f-cast-words")
        page.click(".action-sheet .f-main")
        page.locator("#rollcards .rollcard:has-text('Poisoned'):has-text('disadvantage')").first.wait_for()
        rolls = lambda: [e["payload"] for e in self.story("roll")]
        self.came(lambda: [(r["disadvantage"], len(r["faces"])) for r in rolls()], [(True, 2)])
        # Stunned: the save is not rolled at all.
        check_page(page, "Saves")
        page.click("[data-keep='save:str']")
        self.shows(page, "Stunned", ".action-sheet")
        page.click(".action-sheet .f-main")
        self.came(lambda: [e["payload"]["text"] for e in self.story("journal") if "fails" in e["payload"]["text"]],
                  ["Strength save fails: Stunned"])
        self.assertEqual(len(rolls()), 1)
        self.assertEqual(page.crashed, [])
