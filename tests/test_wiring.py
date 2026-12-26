"""The wiring between the page and the server, held to what tools/wiring.py reads."""
from __future__ import annotations

import unittest
from unittest import mock

import tests._harness  # noqa: F401 - puts tools/ on the path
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
        self.assertEqual(len(at), 17)
        self.assertIn("/api/shelf/sections", at["dm-deck"]["doors"])
        self.assertIn("campaigns", at["dm-screen"]["writes"])
        self.assertIn("dm_screen_draft", at["dm-screen"]["jobs"])
        self.assertNotIn("preps", at["sheet"]["reads"])
        self.assertNotIn("/api/llm", at["combat"]["doors"])
        self.assertIn("/api/stream", self.got["frame"]["doors"])
        self.assertEqual(self.got["kinds"]["preps"]["players"], "never")
        self.assertLessEqual({"connectors", "spend"}, set(self.got["doors"]["/api/llm"]["modules"]))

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

    def test_words_and_code_are_told_apart(self):
        code, bare = wiring.blank("a('it\\'s // b'); // c\nx = `t ${f(`u`)} v` / 2; r = /'[/]/g; /* d */ e")
        self.assertIn("it\\'s // b", code)
        self.assertEqual([w for w in "a b c d e f g r t u v x".split() if w in wiring.re.findall(wiring.NAME, bare)], ["a", "e", "f", "g", "r", "x"])


if __name__ == "__main__":
    unittest.main()
