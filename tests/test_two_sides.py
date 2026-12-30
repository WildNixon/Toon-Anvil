"""What one side of the table writes down and the other side has to hear: a quest
that a player calls over, a person they met, a place they went to. And what a
phone is not told of the DM's computer."""
from __future__ import annotations

import json
import unittest
from unittest import mock

import tests.test_words as words
from tests._harness import LiveServer, serve, table
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

LAND = {**CAMPAIGN, "regions": [{"id": "r1", "name": "The Old Mill"}, {"id": "r2", "name": "Saltmarsh"}], "currentRegionId": "r1"}


class NoFolder(LiveServer):
    def test_no_answer_to_a_phone_holds_a_folder(self):
        seat = self.join(self.open_table("DM")["code"], "Kim")["token"]
        for path in ("/api/spend", "/api/examples", "/api/health", "/api/providers"):
            with mock.patch.object(serve.Handler, "_is_local", lambda _: False):
                got = self.get(path, token=seat)
            self.assertEqual(got.status, 200, path)
            for folder in {serve.ROOT, serve.EXAMPLES, self.sandbox.data}:
                self.assertNotIn(json.dumps(str(folder))[1:-1], json.dumps(got.body), path)


class Heard(Screens):
    def setUp(self):
        super().setUp()
        self.keep("campaigns", LAND)
        got = self.open_table("DM")
        seat = self.join(got["code"], "Kim")
        table.set_owner(seat["profile"]["id"], "kim")
        self.dm, self.kim = got["token"], seat["token"]

    def desk(self, mode):
        page = self.open(mode, role="dm", token=self.dm)
        page.set_viewport_size({"width": 1280, "height": 900})
        return page

    def say(self, kind, **payload):
        got = self.post("/api/events", [{"id": f"e-{kind}-{len(self.story())}", "type": kind, "cat": "rp", "v": 2, "characterId": "kim",
                                         "campaignId": "c", "summary": kind, "payload": payload}], token=self.kim)
        self.assertEqual(got.status, 200, got.body)

    def people(self):
        return {p["name"]: p for p in self.get("/api/npcs", token=self.dm).body}

    def test_a_quest_a_player_calls_over_is_said_beside_it(self):
        self.keep("pages", {"id": "pg-q", "campaignId": "c", "kind": "quest", "name": "The light", "shown": True, "parts": [], "state": "open", "told": ["state"],
                            "steps": [{"id": "s1", "text": "Bring oil", "done": False, "shown": True}], "threads": [{"key": "Ilse:Bring oil", "kind": "promise", "stepId": "s1"}]})
        page = self.desk("dm-deck")
        row = page.locator("[data-quest='pg-q']")
        self.assertEqual(row.locator(".quest-over").count(), 0)
        self.say("quest_step", quest="The light", step="Seen it", threadKey="quest:the light")
        phone = self.open("rp", token=self.kim)
        phone.locator("[data-end='quest']").first.click()
        phone.get_by_label("How did it end?").fill("The lamp burns.")
        phone.get_by_role("button", name="Finish it").click()
        self.came(lambda: len(self.story("quest_complete")), 1)
        self.shows(page, "Kim Ironhand says it is done: The lamp burns.", "[data-quest='pg-q'] .quest-over")
        self.say("promise_kept", to="Ilse", what="Bring oil", threadKey="Ilse:Bring oil")
        self.until(page, "() => document.querySelectorAll('[data-quest=pg-q] .quest-over').length === 2")
        self.assertIn('Kim Ironhand says "Bring oil" is kept.', row.inner_text())
        page.get_by_role("button", name="Done: The light").click()
        self.came(lambda: self.disk("pages", "pg-q")["state"], "done")
        self.until(page, "() => !document.querySelector('.quest-over')")
        self.assertEqual((page.crashed, phone.crashed), ([], []))

    def test_whom_they_met_can_be_taken_into_the_book(self):
        page, phone = self.desk("dm-book"), self.open("rp", token=self.kim)
        self.assertNotIn("The players met", page.inner_text("main"))
        phone.get_by_role("button", name="Met someone").first.click()
        phone.get_by_label("Who did you meet?").fill("Gerrit")
        phone.get_by_label("Where?").fill("the mill")
        phone.get_by_role("button", name="Record the meeting").click()
        self.say("npc_met", name="Tam")
        self.shows(page, "The players met, and not in the World book: 2", "[data-met]")
        page.click("[data-met] summary")
        self.assertIn("Met by Kim Ironhand in the mill.", page.inner_text("[data-person='gerrit']"))
        page.get_by_role("button", name="Add to People: Gerrit").click()
        self.told(page, "Gerrit is in People, and players can see them")
        got = self.people()["Gerrit"]
        self.assertEqual((got["where"], got["shown"], got["campaignId"]), ("the mill", True, "c"))
        self.shows(page, "Gerrit", ".book-rows")
        page.get_by_role("button", name="Leave it: Tam").click()
        self.came(lambda: self.disk("campaigns", "c").get("metLeft"), ["tam"])
        self.until(page, "() => !document.querySelector('[data-person]')")
        page.reload()
        self.shows(page, "Gerrit", ".book-rows")
        self.assertEqual(page.locator("[data-person]").count(), 0)
        for path in ("/api/campaigns/c", "/api/campaigns"):
            for seat in (self.kim, None):
                self.assertNotIn(b"metLeft", self.get(path, token=seat).raw, (path, seat))
        self.assertEqual((page.crashed, phone.crashed), ([], []))

    def test_whom_they_met_is_said_when_the_evening_ends(self):
        self.say("npc_met", name="Gerrit")
        page = self.desk("dm-screen")
        page.click("[data-keep='scr:start']")
        page.click("[data-keep='scr:close']")
        self.shows(page, "That was tonight", "main")
        page.get_by_role("button", name="Add to People: Gerrit").click()
        self.told(page, "Gerrit is in People")
        self.assertEqual(page.crashed, [])

    def test_a_place_is_offered_by_the_dms_name(self):
        phone = self.open("rp", token=self.kim)
        phone.get_by_role("button", name="Visited somewhere").first.click()
        self.assertEqual(phone.eval_on_selector_all(".beat-form datalist option", "(all) => all.map((o) => o.value)"), ["The Old Mill", "Saltmarsh"])
        phone.get_by_label("Where did you go?").fill("the old mill")
        phone.get_by_role("button", name="Record the place").click()
        self.came(lambda: [e["payload"]["name"] for e in self.story("location_visited")], ["The Old Mill"])


if __name__ == "__main__":
    unittest.main()
