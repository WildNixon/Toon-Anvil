"""What the feature map found that was there and could not be used (docs/FEATURES.html)."""

import unittest

from tests import test_words as words
from tests.test_campaign_heights import WORLD
from tests.test_link import hero

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


class Mended(words.Screens):
    def test_a_language_chosen_in_build_is_kept_and_the_hero_with_it(self):
        """It sent the languages alone, with no id and no name, and was told that the hero is not there any more."""
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "languages": ["Elvish"]})
        page = self.open("build")
        pick = page.locator("[data-keep='tongue:add:kim']").first
        pick.select_option("Dwarvish")
        self.came(lambda: self.disk("characters", "kim")["languages"], ["Elvish", "Dwarvish"])
        self.assertEqual(self.disk("characters", "kim")["name"], "Kim Ironhand")
        page.click("[aria-label='Take Elvish off']")
        self.came(lambda: self.disk("characters", "kim")["languages"], ["Dwarvish"])
        self.assertEqual(self.disk("characters", "kim")["classes"], hero("kim", "Kim Ironhand")["classes"])
        self.assertEqual([p.name for p in (self.sandbox.data / "characters").glob("*.json")], ["kim.json"])
        self.assertEqual(page.crashed, [])

    def test_the_campaign_of_a_hero_is_picked_by_its_name(self):
        """It was a box for the name of a file. Who typed what the campaign is called took the hero out of it."""
        self.keep("campaigns", {"id": "c2", "name": "The Long Winter", "day": 1, "seed": 2, "regions": [], "factions": [], "clocks": []})
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "campaignId": "c"})
        page = self.open("build")
        pick = page.get_by_label("Campaign", exact=True)
        page.wait_for_selector("option:text-is('The Long Winter')", state="attached")
        self.assertEqual(pick.evaluate("(s) => [s.tagName, s.selectedOptions[0].text]"), ["SELECT", "The Drowned Bell"])
        pick.select_option(label="The Long Winter")
        self.came(lambda: self.disk("characters", "kim")["campaignId"], "c2")
        page.get_by_label("Campaign", exact=True).select_option(label="None")
        self.came(lambda: self.disk("characters", "kim")["campaignId"], None)

    def test_a_campaign_that_is_not_in_the_list_is_not_taken_from_them(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "campaignId": "gone"})
        page = self.open("build")
        page.wait_for_selector("option:text-is('The Drowned Bell')", state="attached")
        self.assertEqual(page.get_by_label("Campaign", exact=True).evaluate("(s) => s.selectedOptions[0].text"), "The one they are in")
        self.assertEqual(self.disk("characters", "kim")["campaignId"], "gone")

    def test_a_campaign_that_is_put_away_is_offered_only_to_who_is_in_it(self):
        self.keep("campaigns", {"id": "old", "name": "The First Winter", "day": 1, "seed": 2, "regions": [], "factions": [], "clocks": [],
                                "life": {"putAwayAt": "2026-01-01T00:00:00Z"}})
        names = "(s) => [...s.options].map((o) => o.text)"
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "campaignId": "c"})
        page = self.open("build")
        page.wait_for_selector("option:text-is('The Drowned Bell')", state="attached")
        self.assertEqual(page.get_by_label("Campaign", exact=True).evaluate(names), ["None", "The Drowned Bell"])
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "campaignId": "old"})
        page = self.open("build")
        page.wait_for_selector("option:text-is('The Drowned Bell')", state="attached")
        self.assertIn("The First Winter (put away)", page.get_by_label("Campaign", exact=True).evaluate(names))

    def test_a_list_that_could_not_be_read_takes_no_rules_away(self):
        """Build was opened while the campaigns did not answer, and the rules of the table were gone from that device."""
        self.keep("campaigns", {**WORLD, "houseRules": [], "tableRules": {"v": 1, "seen": 8, "set": {"diseases": {"on": True}}, "own": []}})
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "campaignId": "c"})
        page = self.open("sheet")
        has = "async () => { const s = (await import('/core/store.js')).getState().tableRules; return Boolean(s) && (await import('/core/campaign.js')).campaignHere()?.id; }"
        self.assertEqual(page.evaluate(has), "c")
        page.route("**/api/campaigns*", lambda r: r.abort())
        page.evaluate("location.hash = '#build'")
        page.wait_for_selector("[data-rendered='build']")
        page.wait_for_timeout(1200)
        self.assertEqual(page.evaluate(has), "c")

    def test_the_button_of_a_trade_has_its_words_before_anybody_is_picked(self):
        """Move things opened with a button that said nothing, until both sides were picked."""
        page = self.open("dm-story", role="dm")
        page.get_by_role("button", name="Move things").click()
        button = page.locator("button.sheet-act:not(.ghost):visible")
        self.assertEqual(button.inner_text().strip(), "Do it")
        self.assertTrue(button.is_disabled())

    def test_a_name_in_the_text_of_the_book_opens_on_the_first_screen_there_is(self):
        """What heard the press was read by a few screens only. On Out of combat, opened first, the monsters of the text were dead."""
        from tests.test_screen import BELL
        self.keep("campaigns", {**WORLD, "houseRules": [], "screen": {"scene": "cellar", "mode": "run"}})
        for p in BELL:
            self.keep("pages", p)
        page = self.page(role="dm")
        page.set_viewport_size({"width": 1366, "height": 680})
        page.goto(f"{self.base}/#dm-screen/out")
        page.locator("button.ref", has_text="Ogre").first.click()
        page.wait_for_selector(".beside-head h2:text-is('Ogre')")


if __name__ == "__main__":
    unittest.main()
