"""The map of the features holds to the code: docs/features.json, tools/features.py and docs/FEATURES.html."""
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import features  # noqa: E402
import wiring  # noqa: E402


class TheMap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.all = features.read()
        cls.front = wiring.Front()

    def wrong(self, change):
        given = copy.deepcopy(self.all["given"])
        change(given, {f["id"]: f for a in given["areas"] for f in a["features"]})
        return features.joined(given, self.front, self.all["got"])[1]

    def test_every_feature_joins_the_wiring_and_nothing_is_left_over(self):
        self.assertEqual(self.all["wrong"], [], "say in docs/features.json which feature it belongs to")

    def test_the_page_is_made_anew(self):
        self.assertEqual(features.PAGE.read_text(encoding="utf-8"), features.page(self.all), "run python tools/features.py")

    def test_what_is_cut_or_new_is_told(self):
        def gone(given, by):
            by["build"]["from"].append("modes/build/build.js:noSuchPart")
        self.assertEqual(self.wrong(gone), ["%s: there is no modes/build/build.js:noSuchPart" % next(f["name"] for f in self.all["features"] if f["id"] == "build")])

        def nobodys(given, by):
            by["heal"]["from"] = ["modes/sheet/sheet.js"]
        self.assertIn("app/modes/sheet/heal.js belongs to no feature", self.wrong(nobodys))

        def elsewhere(given, by):
            by["heal"]["at"] = ["tv"]
        self.assertTrue(any("does not lead to it" in x for x in self.wrong(elsewhere)))

    def test_each_is_walked_to_or_says_what_it_needs_and_which_test_plays_it(self):
        def alone(given, by):
            by["build"].pop("ways")
        self.assertTrue(any(x.endswith(": nobody walks to it") for x in self.wrong(alone)))

        def lost(given, by):
            by["heal"]["by"] = "test_v37_reach.py:test_that_is_not_there"
        self.assertTrue(any("there is no test test_v37_reach.py:test_that_is_not_there" in x for x in self.wrong(lost)))


if __name__ == "__main__":
    unittest.main()
