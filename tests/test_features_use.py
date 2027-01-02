"""Each feature of docs/features.json is walked to in a real browser, as a person gets there: tests/_features.py."""
import json
import unittest
from pathlib import Path

from tests import _features
from tests.test_words import setUpModule, tearDownModule  # noqa: F401

LIST = json.loads((Path(__file__).resolve().parent.parent / "docs" / "features.json").read_text(encoding="utf-8"))
WAYS = [(f["name"], w) for a in LIST["areas"] for f in a["features"] for w in f.get("ways", [])]


class Walked(_features.Ways):
    def walk(self, *states, part=0, of=1):
        for state in states:
            mine = [x for x in WAYS if x[1]["state"] == state][part::of]
            self.assertTrue(mine, state)
            self.stand(state)
            for name, way in mine:
                with self.subTest(name, at=way["at"]):
                    self.assertIsNone(self.go(self.device(state), way))
                self.afresh()

    def test_no_way_begins_at_a_table_that_is_not_laid(self):
        self.assertLessEqual({w["state"] for _, w in WAYS}, set(self.STATES))

    def test_the_dm_plays_1(self):
        self.walk("run", part=0, of=3)

    def test_the_dm_plays_2(self):
        self.walk("run", part=1, of=3)

    def test_the_dm_plays_3(self):
        self.walk("run", part=2, of=3)

    def test_a_player_on_a_phone_1(self):
        self.walk("player", part=0, of=2)

    def test_a_player_on_a_phone_2(self):
        self.walk("player", part=1, of=2)

    def test_in_a_fight(self):
        self.walk("fight", "pfight")

    def test_with_no_table_yet_alone_and_on_the_big_screen(self):
        self.walk("empty", "new", "solo", "tv", "alone")


if __name__ == "__main__":
    unittest.main()
