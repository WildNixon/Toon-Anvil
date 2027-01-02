"""Where a fight is: the DM picks it, and the picture behind the fight on the players' screens follows once initiative is rolled."""
import json
import os
import unittest
from pathlib import Path

from tests.test_fight_menu import Fight, setUpModule, tearDownModule  # noqa: F401
from tests.test_fight_room import Room

PICK = "[data-keep='fight:where']"
SHOWN = """() => { const box = document.querySelector('.scene, .room-stage'), i = box?.querySelector('.art-scene img'); if (!i?.complete || !i.naturalWidth) return null;
  const a = i.getBoundingClientRect(), b = box.getBoundingClientRect();
  return { src: i.getAttribute('src').split('/art/')[1], times: [a.width / i.naturalWidth, a.height / i.naturalHeight], covers: a.left <= b.left + 3 && a.right >= b.right - 3 && a.top <= b.top + 3 && a.bottom >= b.bottom - 3, under: a.bottom - b.bottom }; }"""


def behind(test, page, name):
    test.until(page, "(n) => document.querySelector('.scene .art-scene img, .room-stage .art-scene img')?.getAttribute('src').endsWith(n)", name)


def shots(page, name):
    if os.environ.get("SHOTS"):
        page.wait_for_timeout(300)
        page.screenshot(path=str(Path(os.environ["SHOTS"]) / f"{name}.png"))


class TheDmPicks(Fight):
    def sent(self):
        return self.request("GET", "/api/encounters/current", token=self.kim).body

    def test_the_phones_hear_it_with_the_initiative(self):
        dm = self.fight(started=False, round=0, turn=0)
        self.kim = self.seat("Kim", "kim")
        phone = self.open("now", token=self.kim)
        phone.set_viewport_size({"width": 390, "height": 844})
        dm.click("[data-keep='stage:grid']")        # on the squares it is the ground of the map, below
        self.assertEqual(dm.input_value(PICK), "")
        dm.select_option(PICK, "hall")
        self.came(lambda: self.disk("encounters", "current").get("where"), "hall")
        self.assertNotIn("where", self.sent(), "where the party is led is the DM's until they roll")
        shots(dm, "where-before")
        dm.click("button:has-text('Roll initiative & start')")
        behind(self, phone, "fights/hall.png")
        self.assertEqual(self.sent()["where"], "hall")
        # Another place in the middle of it, one with no large picture yet, and then none: that is the swamp of the region.
        dm.click("summary:has-text('Add to the fight')")
        dm.locator(PICK).scroll_into_view_if_needed()
        shots(dm, "where-after")
        dm.select_option(PICK, "desert")
        behind(self, phone, "lands/desert.png")
        dm.select_option(PICK, "")
        behind(self, phone, "fights/swamp.png")
        self.assertEqual(dm.crashed + phone.crashed, [])

    def test_with_the_grid_on_the_ground_follows_what_is_picked(self):
        dm = self.fight(started=False, round=0, turn=0)
        self.kim = self.seat("Kim", "kim")
        phone = self.open("now", token=self.kim)
        phone.set_viewport_size({"width": 390, "height": 844})
        ground = lambda: (self.sent()["arena"].get("map") or {}).get("ground")  # noqa: E731
        squares = lambda: {c["id"]: c.get("sq") for c in self.disk("encounters", "current")["combatants"]}  # noqa: E731
        dm.select_option(PICK, "hall")
        self.came(lambda: self.disk("encounters", "current")["arenaDm"]["map"]["ground"], "stone")
        self.assertNotIn("stone", json.dumps(self.sent()), "nor does the arena say it before they roll")
        dm.click("button:has-text('Roll initiative & start')")
        phone.wait_for_selector(".scene .lm", state="attached")
        self.assertEqual(ground(), "stone")
        self.assertEqual(phone.locator(".art-scene").count(), 0, "the arena is there in place of the picture")
        was = squares()
        self.assertTrue(all(was.values()))
        dm.click("summary:has-text('Add to the fight')")
        dm.locator(PICK).scroll_into_view_if_needed()
        dm.select_option(PICK, "desert")
        self.came(ground, "desert")
        self.assertEqual(squares(), was, "nobody is moved once it has begun")
        self.assertEqual(dm.crashed + phone.crashed, [])


class OnTheScreen(Room):
    def test_it_is_never_stretched_and_covers_the_box(self):
        page = self.phone("now")
        self.fight(where="town")
        self.in_room(page)
        self.until(page, "() => !document.querySelector('.moment-fight')")
        for w, h in ((360, 640), (390, 844), (412, 915), (430, 1200), (768, 1024), (1000, 700), (1280, 800), (1920, 1080)):
            with self.subTest(w=w, h=h):
                page.set_viewport_size({"width": w, "height": h})
                page.wait_for_timeout(200)
                shots(page, f"place-{w}")
                self.until(page, SHOWN)
                got = page.evaluate(SHOWN)
                self.assertEqual(got["src"], "fights/town.png")
                self.assertTrue(got["covers"], got)
                self.assertEqual(got["times"][0], got["times"][1])
                self.assertIn(round(got["times"][0], 3), (2, 3, 4))
        self.assertEqual(page.crashed, [])

    def test_a_place_this_app_does_not_know_is_the_land_of_the_region(self):
        page = self.phone("now")
        self.fight(where="../../elsewhere")
        self.in_room(page)
        behind(self, page, "fights/swamp.png")
        self.assertEqual(page.crashed, [])


if __name__ == "__main__":
    unittest.main()
