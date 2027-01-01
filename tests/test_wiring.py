"""The wiring between the page and the server, held to what tools/wiring.py reads."""
from __future__ import annotations

import unittest
from unittest import mock

from tests._harness import LiveServer, serve      # it puts tools/ on the path
import wiring


class Wiring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.got = wiring.read()

    def test_nothing_is_loose(self):
        self.assertEqual([f"{x['kind']}: {x['what']}" for x in wiring.not_waiting(self.got)], [])

    def test_what_waits_is_still_loose(self):
        known = wiring.json.loads(wiring.PLAN.read_text(encoding="utf-8"))["waiting"]
        self.assertLessEqual(set(known), {x["what"] for x in self.got["loose"]}, "mended since: take it out of docs/wiring-planned.json")

    def test_the_map_is_of_this_code(self):
        self.assertTrue(wiring.PAGE.read_text(encoding="utf-8") == wiring.page(self.got), "run: python tools/wiring.py")

    def test_what_it_reads_is_so(self):
        at = {s["id"]: s for s in self.got["screens"]}
        self.assertEqual(len(at), 21)
        self.assertIn("/api/shelf/sections", at["dm-deck"]["doors"])
        self.assertIn("campaigns", at["dm-screen"]["writes"])
        self.assertIn("dm_screen_draft", at["dm-screen"]["jobs"])
        self.assertNotIn("preps", at["sheet"]["reads"])
        self.assertNotIn("/api/llm", at["combat"]["doors"])
        self.assertIn("/api/stream", self.got["frame"]["doors"])
        self.assertEqual(self.got["kinds"]["preps"]["players"], "never")
        self.assertLessEqual({"connectors", "spend"}, set(self.got["doors"]["/api/llm"]["modules"]))

    def test_the_second_screen_and_the_engine_are_on_the_map(self):
        self.assertEqual(self.got["tv"]["doors"], ["/api/cast", "/api/cast/screen"])
        self.assertEqual(self.got["tv"]["writes"], [])
        self.assertEqual(self.got["engines"], {"world_history": ["worldengine/"]})
        self.assertIn("world_history", self.got["doors"]["/api/world/history"]["modules"])
        # serve.py takes castboard in at its top, not in the door.
        self.assertIn("data/cast.json", self.got["doors"]["/api/cast"]["keeps"])

    def test_a_cut_wire_is_found(self):
        real = wiring.server
        def cut():
            doors = real()
            del doors["/api/keys"]
            doors["/api/nobody"] = {"how": ["GET"], "line": 1, "modules": set()}
            return doors
        with mock.patch.object(wiring, "server", cut):
            loose = {(x["kind"], x["what"]) for x in wiring.read()["loose"]}
        self.assertLessEqual({("no door", "/api/keys"), ("nobody knocks", "/api/nobody")}, loose)

    def test_the_two_sides_are_joined(self):
        self.assertEqual(self.got["unjoined"], [])
        self.assertGreater(len(self.got["links"]), 30)

    def test_a_flag_goes_when_it_is_mended(self):
        self.assertEqual(self.got["mendedFlags"], [], "take it out of docs/wiring-sides.json")
        self.assertEqual({f["sort"] for f in self.got["flags"]} - {"broken", "missing", "redundant"}, set())
        cut = [{"what": "a", "while": [["serve.py", "no such words here"]]}, {"what": "b", "unless": [["serve.py", "import"]]}, {"what": "c", "loose": "gone"}, {"what": "d", "while": [["serve.py", "import"]]}]
        self.assertEqual(wiring.mended(cut, [{"what": "other"}]), ["a", "b", "c"])

    def test_a_link_that_is_cut_is_said(self):
        good = next(x for x in self.got["links"] if x["says"] == "save_rolled")
        front = wiring.Front()
        every = {side: set(front.uses) for side in ("player", "dm")}
        self.assertEqual(wiring.not_joined(front, every, [good]), [])
        for change, words in (({"from": "ui/components/fightside.js:gone"}, "there is no gone"), ({"says": "never_said"}, "does not name never_said"),
                              ({"via": "/api/nowhere"}, "the server has no"), ({"guard": "tools/table.py:nobody"}, "there is no nobody"), ({"wakes": "moon"}, "listens for moon")):
            self.assertIn(words, " ".join(wiring.not_joined(front, every, [{**good, **change}])), change)
        self.assertIn("no screen of the dm", " ".join(wiring.not_joined(front, {**every, "dm": set()}, [good])))

    def test_words_and_code_are_told_apart(self):
        code, bare = wiring.blank("a('it\\'s // b'); // c\nx = `t ${f(`u`)} v` / 2; r = /'[/]/g; /* d */ e")
        self.assertIn("it\\'s // b", code)
        self.assertEqual([w for w in "a b c d e f g r t u v x".split() if w in wiring.re.findall(wiring.NAME, bare)], ["a", "e", "f", "g", "r", "x"])


class TheDoors(LiveServer):
    """The map leaves out of a player's side what the server refuses to a phone. Asked of the server itself."""

    # They end the server or the seat, hold the line open, or are how one gets a seat at all.
    APART = {"/api/stream", "/api/quit", "/api/table/open", "/api/table/join", "/api/table/leave", "/api/table/close"}

    def test_what_a_phone_is_refused(self):
        got = wiring.read()
        seat = self.join(self.open_table("DM")["code"], "Kim")["token"]
        refused, ends = set(), {"/api/shelf/book": "/x", "/api/shelf/sections": "/x"}
        with mock.patch.object(serve.Handler, "_is_local", lambda _: False):
            for door, about in got["doors"].items():
                if door not in self.APART and all(self.request(how, door + ends.get(door, ""), {} if how == "POST" else None, token=seat).status == 403 for how in about["how"]):
                    refused.add(door)
            saved = [k for k in got["kinds"] if self.put(f"/api/{k}/zz", {"id": "zz", "name": "x"}, token=seat).status != 403]
            # Last: it would end the table.
            if self.post("/api/table/close", {}, token=seat).status == 403:
                refused.add("/api/table/close")
        self.assertEqual(refused | {"/api/quit"}, set(got["refused"]))
        self.assertEqual(saved, ["characters"], "the forge is open, and a hero is all a phone may save")


if __name__ == "__main__":
    unittest.main()
