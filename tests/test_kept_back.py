"""A monster of the DM's own, kept from the players and given back.

The stat block has the button. Kept back, no phone is sent the record or its
name, and the DM has it as before.
"""
from __future__ import annotations

import re
import unittest

from tests.test_v361_adventure import LiveServer, Mill, setUpModule, tearDownModule  # noqa: F401  (the browser is lent)

KING = {"id": "mud-king", "name": "Mud King", "size": "Large", "type": "Giant", "alignment": "Neutral", "ac": 17, "hp": 91, "cr": 5, "crText": "5", "xp": 1800,
        "speed": "30 ft.", "abilities": {}, "traits": [], "actions": [{"name": "Slam", "text": "It hits with mud."}]}
# The book has a Goblin Boss as well: this one is the DM's.
BOSS = {**KING, "id": "goblin-boss", "name": "Goblin Boss of Mine"}
BOOKS = {**KING, "id": "yard-thug", "name": "Yard Thug", "dmOnly": True, "book": "drowned-mill"}


class KeptBack(Mill, LiveServer):
    def setUp(self):
        super().setUp()
        got = self.open_table("DM")
        self.dm = got["token"]
        self.kim = self.join(got["code"], "Kim")["token"]
        for m in (KING, BOSS, BOOKS):
            self.keep("custom-monsters", m)

    def names(self, token):
        return sorted(m["name"] for m in self.get("/api/custom-monsters", token=token).body)

    def bestiary(self, name):
        page = self.desk("dm-world", token=self.dm)
        page.get_by_role("tab", name="Bestiary").click()
        self.look(page, name)
        return page

    def look(self, page, name):
        page.fill("[data-keep='bestiary']", name)
        page.locator(".statblock h3", has_text=name).wait_for()

    def test_the_button_keeps_it_back_and_shows_it_again(self):
        page = self.bestiary("Mud King")
        block = page.locator(".statblock")
        self.assertIn("can read it", block.inner_text())
        self.assertEqual(self.names(self.kim), ["Goblin Boss of Mine", "Mud King"])
        block.get_by_role("button", name="Keep it from the players").click()
        block.get_by_role("button", name="Stop keeping it back").wait_for()
        self.assertIn("Kept from the players.", block.inner_text())
        # Not one word of it goes to a phone, and the DM has all of it.
        self.assertEqual(self.names(self.kim), ["Goblin Boss of Mine"])
        self.assertEqual(self.get("/api/custom-monsters/mud-king", token=self.kim).status, 404)
        for path in ("/api/events", "/api/changes?since=0", "/api/table", "/api/campaigns", "/api/pages"):
            self.assertNotIn("mud", self.get(path, token=self.kim).raw.decode("utf-8", "replace").lower(), path)
        king = next(m for m in self.all("custom-monsters") if m["id"] == "mud-king")
        self.assertEqual({k: king[k] for k in (*KING, "dmOnly")}, {**KING, "dmOnly": True})
        # It is so when the page is opened anew, and one press takes it back.
        page.reload()
        page.get_by_role("tab", name="Bestiary").click()
        self.look(page, "Mud King")
        block.get_by_role("button", name="Stop keeping it back").click()
        block.get_by_role("button", name="Keep it from the players").wait_for()
        self.assertEqual(self.names(self.kim), ["Goblin Boss of Mine", "Mud King"])
        self.assertEqual(page.crashed, [])

    def test_which_monsters_have_the_button(self):
        page = self.bestiary("Ogre")
        self.assertEqual(page.locator(".statblock-kept").count(), 0, "the book's are everybody's")
        self.look(page, "Yard Thug")
        self.assertIn("It came with an adventure.", page.inner_text(".statblock-kept"))
        self.assertEqual(page.locator(".statblock-kept button").count(), 0)
        # One whose id the book has too: it is the DM's record that changes.
        self.look(page, "Goblin Boss of Mine")
        page.get_by_role("button", name="Keep it from the players").click()
        page.get_by_role("button", name="Stop keeping it back").wait_for()
        self.assertEqual(self.names(self.kim), ["Mud King"])
        self.assertEqual(sorted(m["id"] for m in self.all("custom-monsters")), ["goblin-boss", "mud-king", "yard-thug"])

    def test_a_save_that_fails_says_so_and_changes_nothing(self):
        page = self.bestiary("Mud King")
        page.route(re.compile("/api/custom-monsters/mud-king"), lambda r: r.fulfill(status=500, json={"error": "no room"}) if r.request.method == "PUT" else r.continue_())
        page.get_by_role("button", name="Keep it from the players").click()
        self.told(page, "Not saved")
        self.assertIn("can read it", page.inner_text(".statblock-kept"))
        self.assertIn("Mud King", self.names(self.kim))

    def test_new_words_over_it_leave_it_kept_back(self):
        self.keep("custom-monsters", {**KING, "dmOnly": True})
        page = self.desk("dm-world", token=self.dm)
        page.evaluate("""async (record) => { const { contentRow } = await import('/homebrew/correct.js');
          const x = { record, kind: 'monster' }; const box = document.createElement('div'); document.querySelector('main').prepend(box);
          const draw = () => box.replaceChildren(contentRow(x, { draw, saved: () => {} })); draw(); }""", {**KING, "ac": 18})
        page.get_by_role("button", name="Save Mud King").click()
        self.until(page, "() => /It is in your library/.test(document.querySelector('main').innerText)")
        king = next(m for m in self.all("custom-monsters") if m["id"] == "mud-king")
        self.assertEqual((king["ac"], king.get("dmOnly")), (18, True))


if __name__ == "__main__":
    unittest.main()
