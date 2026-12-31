"""A world's history for a campaign: tools/world_history.py and its route.

The engine under it has its own tests in tests/worldengine. These hold what
Toon Anvil adds: the DM's own names for the realms, plain refusals, the same
history for the same asking, and a route that only the DM's side may call.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

from tests._harness import LiveServer, serve
import world_history

ROOT = Path(__file__).resolve().parent.parent
YEARS = 60


class TheTool(unittest.TestCase):
    def test_the_same_asking_gives_the_same_history(self):
        one, two = world_history.make(7, YEARS), world_history.make(7, YEARS)
        self.assertEqual(one, two)
        self.assertEqual(one["faults"], 0)
        self.assertTrue(one["events"])
        self.assertNotEqual(one["check"], world_history.make(8, YEARS)["check"])

    def test_an_event_is_a_year_a_weight_a_kind_and_a_line(self):
        made = world_history.make(3, YEARS, small=True)
        self.assertEqual(made["left_out"], 0)
        for e in made["events"]:
            self.assertEqual(set(e), {"year", "rank", "kind", "about", "line", "causes"})
            self.assertIn(e["rank"], (1, 2, 3))
            self.assertIn(e["about"], ("war", "land", "house", "realm"))
            self.assertTrue(e["line"].strip())
        years = [e["year"] for e in made["events"]]
        self.assertEqual(years, sorted(years))
        self.assertLessEqual(years[-1] - years[0], YEARS)

    def test_the_small_things_are_left_out_unless_asked_for(self):
        big, every = world_history.make(3, YEARS), world_history.make(3, YEARS, small=True)
        self.assertEqual(len(big["events"]) + big["left_out"], len(every["events"]))
        self.assertTrue(all(e["rank"] <= 2 for e in big["events"]))
        self.assertTrue(any(e["rank"] == 3 for e in every["events"]))

    def test_the_dms_names_replace_the_made_up_ones_everywhere(self):
        plain = world_history.make(5, YEARS, small=True)
        names = ["Vale of Orr", "Kesh", "Low Marches", "Thane"]
        named = world_history.make(5, YEARS, names, small=True)
        self.assertEqual(named["realms"][:4], names)
        self.assertEqual(named["faults"], 0)               # a name is part of what chance is keyed on: another history
        told = " ".join(e["line"] + " " + " ".join(e["causes"]) for e in named["events"])
        for old in plain["realms"][:4]:
            self.assertIsNone(re.search(rf"\b{re.escape(old)}\b", told, re.I), old)
        self.assertIn("Kesh", told)

    def test_bad_askings_are_refused_in_a_plain_sentence(self):
        for args in ((-1,), (2 ** 31,), ("7",), (True,), (1.5,),
                     (1, 0), (1, world_history.MOST_YEARS + 1), (1, "300"), (1, None),
                     (1, YEARS, {"a": 1}), (1, YEARS, ["Kesh", "kesh"]), (1, YEARS, ["R2D2"]),
                     (1, YEARS, ["a:b"]), (1, YEARS, ["x" * 41]), (1, YEARS, ["Dune"]),
                     (1, YEARS, [3]), (1, YEARS, ["n"] * 9), (1, YEARS, [{"name": "x"}])):
            with self.subTest(args):
                with self.assertRaises(world_history.Refused) as caught:
                    world_history.make(*args)
                said = str(caught.exception)
                self.assertTrue(said and "Traceback" not in said and len(said) < 200, said)


class TheRoute(LiveServer):
    PATH = "/api/world/history"

    def test_the_dm_gets_a_history(self):
        res = self.post(self.PATH, {"seed": 7, "years": YEARS})
        self.assertEqual(res.status, 200)
        self.assertEqual(res.body, world_history.make(7, YEARS))

    def test_names_may_come_as_one_line_with_commas_and_empty_ones_are_skipped(self):
        self.assertEqual(world_history.clean_names(" Kesh ,  Low   Marches,, \nThane"), ["Kesh", "Low Marches", "Thane"])
        self.assertEqual(world_history.clean_names(["", "  "]), [])
        self.assertEqual(world_history.clean_names(None), [])

    def test_a_bad_asking_is_a_400_with_the_reason(self):
        for body in ({"seed": -1}, {"years": 99999}, {"seed": "x"}, {"realms": 7},
                     {"realms": ["Kesh", "Kesh"]}, {"years": None}):
            res = self.post(self.PATH, body)
            self.assertEqual(res.status, 400, body)
            self.assertTrue(res.body["error"], body)

    def test_a_body_that_is_no_object_is_refused_and_not_dropped(self):
        for raw in (b"[]", b"[1, 2]", b'"a string"', b"42", b"true", b"null", b"{", b""):
            res = self.post(self.PATH, raw=raw)
            self.assertFalse(res.dropped, raw)
            self.assertEqual(res.status, 400, raw)
        self.assertEqual(self.get("/api/health").status, 200)

    def test_a_player_and_a_stranger_are_turned_away(self):
        here = serve.Handler._is_local
        serve.Handler._is_local = lambda self: False
        try:
            dm = self.open_table()
            kim = self.join(dm["code"], "Kim")
            self.assertEqual(self.post(self.PATH, {"years": YEARS}).status, 401)
            self.assertEqual(self.post(self.PATH, {"years": YEARS}, token=kim["token"]).status, 403)
            self.assertEqual(self.post(self.PATH, {"years": YEARS}, token=dm["token"]).status, 200)
        finally:
            serve.Handler._is_local = here


class TheShell(unittest.TestCase):
    def test_the_offline_shell_names_the_panel(self):
        self.assertIn("'./modes/dm/worldhistory.js'", (ROOT / "app" / "sw.js").read_text(encoding="utf-8"))

    def test_the_panel_and_the_tool_agree_on_the_limits(self):
        js = (ROOT / "app" / "modes" / "dm" / "worldhistory.js").read_text(encoding="utf-8")
        self.assertIn(f"MOST_YEARS = {world_history.MOST_YEARS}", js)
        self.assertIn("MOST_SEED = 2 ** 31 - 1", js)
        self.assertEqual(world_history.MOST_SEED, 2 ** 31 - 1)


if __name__ == "__main__":
    unittest.main()
