"""The grader of the wars (tools/world_grade.py), and a quick guard with its measure: what it counts on a few seeds.
The command itself works twenty seeds and more; this only notices when the wars stop making sense."""
import sys
import unittest

from .helpers import REPO, captured

if str(REPO / "tools") not in sys.path:
    sys.path.insert(0, str(REPO / "tools"))
import world_grade

from worldengine import campaign, relations

HOLDER = {"Amber seat": "Amber", "Birch seat": "Birch", "Birch edge": "Birch", "Cedar seat": "Cedar"}


def event(kind, year, subject, other, line="It was so."):
    return {"kind": kind, "year": year, "subject": subject, "other": other, "line": line}


def battle(year, a, place, how):
    return event("battle", year, place, a, campaign.FOUGHT[how].format(a=a, d=HOLDER[place], p=place))


class GradeCounts(unittest.TestCase):
    def test_the_field_is_battles_and_places_and_only_of_the_war_that_is_on(self):
        told = [battle(9, "Amber", "Birch seat", 0), event("war", 10, "Amber", "Birch"),
                battle(11, "Amber", "Birch seat", 0), battle(12, "Amber", "Birch edge", 1),
                battle(12, "Birch", "Amber seat", 0), battle(13, "Birch", "Amber seat", 2),
                event("taking", 13, "Amber seat", "Birch"), battle(13, "Cedar", "Birch seat", 0),
                event("peace", 13, "Amber", "Birch", relations.WON["rival"].format(a="Amber", d="Birch")),
                battle(14, "Amber", "Birch seat", 0), event("war", 20, "Birch", "Cedar"),
                event("siege", 21, "Cedar seat", "Birch")]
        one, two = world_grade.wars(told, HOLDER)
        self.assertEqual((one["field"], one["fights"], one["victor"], one["peace"]), ({"Amber": 1, "Birch": 3}, 4, "Amber", 13))
        self.assertEqual(world_grade.in_the_field(one), "Birch")
        self.assertEqual((one["blows"], two["blows"], two["fights"]), (5, 1, 0))
        self.assertEqual((two["peace"], world_grade.in_the_field(two)), (None, ""))

    def test_every_peace_the_engine_can_tell_names_its_victor(self):
        pair = ("Amber", "Birch")
        for a, d in (pair, pair[::-1]):
            for line in relations.WON.values():
                self.assertEqual(world_grade._victor(line.format(a=a, d=d), pair), a)
            self.assertEqual(world_grade._victor(relations.PEACE[1].format(a=a, d=d), pair), d)
            self.assertEqual(world_grade._victor(relations.PEACE[0].format(a=a, d=d), pair), "")

    def test_each_target_can_fail(self):
        good = {"pair": ("Amber", "Birch"), "peace": 9, "victor": "Amber", "fights": 1, "blows": 1,
                "field": {"Amber": 1, "Birch": 0}}
        row = {"seed": 1, "window": 2, "faults": 0, "same": True, "wars": [good], "many": [good] * 6,
               "fights": {"battle": [0, 1, 1]}}
        passed = lambda **change: [t["pass"] for t in world_grade.grade([{**row, **change}])["targets"]]
        self.assertEqual(passed(), [True] * 8)
        bad, empty = {**good, "victor": "Birch"}, {**good, "fights": 0, "blows": 0}
        for place, change in enumerate(({"many": [good] * 4 + [bad] * 2}, {"many": [good] * 5}, {"window": 5},
                                        {"wars": []}, {"wars": [good] * 8 + [empty]}, {"fights": {"battle": [0, 2, 0]}},
                                        {"faults": 1}, {"same": False})):
            self.assertEqual(passed(**change), [i != place for i in range(8)], change)
        self.assertEqual(passed(wars=[empty])[3:5], [False, False])                  # a pair that only declares war

    def test_a_bad_asking_is_refused_in_one_line(self):
        code, _, err = captured(world_grade.main, ["--seeds", "0"])
        self.assertEqual((code, err.count("\n")), (2, 1))


class GradeGuard(unittest.TestCase):
    def test_wars_make_sense_on_three_seeds(self):
        rows, got = world_grade.measure((1, 2, 6), jobs=2)
        by = {t["what"].split(",")[0]: t["pass"] for t in got["targets"]}
        self.assertEqual(len(by), 8)
        self.assertEqual([what for what, good in by.items() if not good], [], got)


if __name__ == "__main__":
    unittest.main()
