"""What two pieces of work have to do with each other: the DM's one screen, and
the checks, the hidden heroes and the crafts that were made for the Stage and
the Deck."""
from __future__ import annotations

import unittest

from tests.test_checks_desk import DC, FOLD, HIDDEN
from tests.test_crafting import JOB, SMITH
from tests.test_link import hero
from tests.test_screen import Bell, setUpModule, tearDownModule  # noqa: F401 - the server of these tests


class OnTheOneScreen(Bell):
    def at(self, name):
        page = self.desk()
        page.select_option("[data-keep='scr:scene']", "ch1")
        self.until(page, "() => document.querySelector(\"[data-keep='scr:scene']\").value === 'ch1'")
        self.tab(page, name)
        return page

    def test_a_check_of_a_scene_fills_the_fold_and_the_screen_stays(self):
        self.keep("characters", hero("kim", "Kim Ironhand"))
        page = self.at("Out")
        page.locator("button[aria-label^='Call it: ']").filter(visible=True).first.click()
        self.until(page, "(at) => document.querySelector(at)?.value === '14'", DC)
        self.shows(page, "Acrobatics", FOLD)
        self.assertIn("#dm-screen", page.url)
        self.assertEqual(self.story("check_called"), [], "it asks nobody by itself")
        self.assertEqual(page.crashed, [])

    def test_a_day_turned_here_lands_what_is_made(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "currency": {"gp": 31}, "inventory": [], **SMITH, "making": {**JOB, "since": 11}})
        page = self.at("Campaign")
        page.click("[data-keep='height:world']")
        page.click("[data-keep='scr:day']")
        self.came(lambda: self.disk("characters", "kim").get("making"), None)
        self.assertEqual([(i["name"], i["qty"]) for i in self.disk("characters", "kim")["inventory"]], [("Longsword", 1)])
        self.told(page, "Kim Ironhand has finished a Longsword. It is in their pack.")
        self.came(lambda: [e["payload"]["name"] for e in self.story("making_done")], ["Longsword"])
        self.assertEqual(page.crashed, [])

    def test_who_hides_stands_beside_every_tab(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "effects": [
            {"id": "e-hid", "act": "a-1", "key": "own:hidden", "name": "Hidden", "amount": 17, "rules": [{"type": "condition", "condition": "Invisible"}]}]})
        page = self.at("Main")
        for name in ("Main", "Combat", "Out", "Talk", "Campaign"):
            self.tab(page, name)
            self.shows(page, "Kim Ironhand", f"{HIDDEN} [data-hides='kim']")
            self.assertEqual(page.locator(f"{HIDDEN}:visible").count(), 1, name)
        self.assertEqual(page.crashed, [])

    def test_a_player_reading_another_screen_is_told_of_a_check(self):
        self.keep("characters", hero("kim", "Kim Ironhand"))
        self.host()
        phone = self.open("sheet", token=self.seat("Kim", "kim"))
        self.assertEqual(phone.locator(".card-up").count(), 0)
        call = {"call": "chk-000000000001", "skill": "stealth", "tool": None, "ability": "", "save": None, "said": False, "dc": None, "group": False}
        self.assertEqual(self.post("/api/events", [{"id": "chk-000000000001.kim", "type": "check_called", "characterId": "kim", "payload": call}], token=self.dm).status, 200)
        self.shows(phone, "The DM asks for a check", ".card-up")
        self.press(phone, "Show it", ".card-up")
        self.assertIn("#now", phone.url)
        phone.locator(".check-ask:visible button", has_text="Roll it").click()
        self.came(lambda: len(self.story("check_answered")), 1)
        phone.click("#modes [data-place='hero']")
        phone.wait_for_timeout(600)
        self.assertEqual(phone.locator(".card-up").count(), 0)
        self.assertEqual(phone.crashed, [])


if __name__ == "__main__":
    unittest.main()
