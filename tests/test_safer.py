"""Faster and safer, groups A to C (docs/ACTION-PLAN-FASTER-SAFER.md): wrong results, seats, and copies."""
from __future__ import annotations

import json
import unittest

import tests.test_words as words
from tests._harness import ROOT, LiveServer, serve
from tests.test_campaign_end import Two
from tests.test_link import hero
from tests.test_v37_fight import FALLS, Table

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule


class ShopsOfTheOthers(Two):
    def test_a_campaign_that_is_deleted_leaves_the_sales_of_the_others_as_they_were(self):
        """The Story was read anew, and what was sold was counted on top of what it was."""
        self.post("/api/events", [{"id": "s1", "ts": "2026-01-09T20:00:00Z", "type": "purchase", "cat": "play", "v": 2, "campaignId": "d",
                                   "payload": {"shopId": "b-shop", "stockKey": "rope", "day": 1, "priceCp": 100, "qty": 1}}])
        self.assertEqual(serve.shop_sold("b-shop"), {"rope": [1]})
        spent = serve.shop_spent("b-shop")
        self.ready()
        self.assertEqual(self.act("delete", name="The Drowned Bell").status, 200)
        self.assertEqual((serve.shop_sold("b-shop"), serve.shop_spent("b-shop")), ({"rope": [1]}, spent))


class TheLibraryOfWhoRunsTheTests(LiveServer):
    def test_it_is_not_written_to(self):
        real = ROOT / "library" / "_vectors.json"
        was = real.read_bytes()
        res = self.request("POST", "/api/vectors", {"axes": ["a"], "vectors": [{"id": "x"}]})
        self.assertEqual(res.status, 200, res.raw)
        self.assertEqual(real.read_bytes(), was)
        self.assertEqual(json.loads((serve.LIBRARY / "_vectors.json").read_text(encoding="utf-8"))["axes"], ["a"])
        self.assertIn(self.sandbox.dir, serve.SHELF.parents)


class StruckWhileDown(Table):
    """SRD 5.2.1: any damage at 0 is a failed death save, and a critical hit is two."""

    def down(self, **more):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "hp": {"current": 0, "max": 28, "temp": 0}, "deathSaves": {"successes": 1, "failures": 0}, **more})

    def fails(self):
        return self.disk("characters", "kim")["deathSaves"]["failures"]

    def test_the_hand_of_the_player_has_a_tick_only_while_down(self):
        self.down()
        page = self.open("sheet", token=self.kim)
        page.set_viewport_size({"width": 360, "height": 740})
        page.click(".rb-hp")
        tick = page.locator(".rb-adjust .crit-tick")
        self.assertTrue(tick.is_visible())
        self.assertEqual(page.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
        tick.click()
        page.click(".rb-adjust button:text-is('Damage')")
        self.came(self.fails, 2)
        self.keep("characters", hero("kim", "Kim Ironhand"))
        page = self.open("sheet", token=self.kim)
        page.click(".rb-hp")
        page.wait_for_selector(".rb-adjust button:text-is('Damage')")
        self.assertEqual(page.locator(".crit-tick").count(), 0)

    def test_the_dm_ticks_it_and_it_belongs_to_that_hit_alone(self):
        self.down()
        dm = self.desk()
        self.fight(dm, ("Ogre", 1))
        row = self.line(dm, "Kim Ironhand")
        for ticked, want in ((True, 2), (False, 3)):
            row.locator("input[aria-label='Amount for Kim Ironhand']").fill("3")
            if ticked:
                row.locator(".crit-tick input").check()
            row.locator("button:text-is('Hit')").click()
            self.came(self.fails, want)

    def test_a_hit_from_near_is_critical_when_the_dm_says_it_was_from_near(self):
        self.down()
        dm = self.desk()
        dm.evaluate(FALLS, 0.7)                             # a 15: a hit, and no natural 20
        self.fight(dm, ("Ogre", 1))
        for _ in range(2):
            self.press(dm, "Next turn")
        self.shows(dm, "Ogre's turn", ".fight-now")
        dm.click("button[aria-label='Who Ogre attacks']")
        dm.click(".action-sheet button:has-text('Kim Ironhand')")
        dm.click("button[aria-label^='Greatclub, ']")
        dm.click(".swings button:has-text('Roll the damage')")
        near = dm.locator("button:has-text('From within 5 feet?')")
        before = dm.locator(".swing").inner_text()
        near.click()
        after = dm.locator(".swing.is-crit").inner_text()
        harm = lambda t: int(t.split("Apply ")[1].split()[0])      # noqa: E731
        self.assertGreater(harm(after), harm(before))
        dm.click(".swings button:has-text('to Kim Ironhand')")
        self.came(self.fails, 2)
        self.shows(dm, "two failed death saves", ".swings")
        self.assertEqual(dm.crashed, [])


class SetupSendsToTheLevels(Table):
    def test_the_words_and_the_button_lead_to_the_levels(self):
        self.request("POST", "/api/table/forge", {"open": False}, token=self.dm)
        dm = self.open("dm-setup", role="dm", token=self.dm)
        dm.click("button:text-is('Grant levels')")
        dm.wait_for_selector("button:text-matches('^Grant level [0-9]'):visible")
        self.assertIn("dm-screen/main", dm.url)


if __name__ == "__main__":
    unittest.main()
