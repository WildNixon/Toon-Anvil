"""Grievance by province: five causes with a weight each, a resting value
inside the scale, and nothing moved by it. Every land here is made up in the test and proves nothing about the
DM's map; no model is asked."""
import unittest

from .helpers import ROOT, captured
from .test_world_granary import PAIR, refused, small
from .test_world_turn import shipped

from worldengine import granary, grievance, turn
from worldengine.state import State

N = grievance.DEFAULTS


def play(feed, years, over=None, start=None, numbers=()):
    """Years of grievance on two provinces, with the lists others would write as they stand or by year."""
    feed = {name: feed[name] for name in sorted(feed)}
    at = lambda name, year: list(feed[name](year) if callable(feed[name]) else feed[name])
    world = small(PAIR, [(0, 1)], reads=tuple(feed))

    def others(hand):
        for name in feed:
            hand.write(name)[:] = at(name, hand.year)
    run = turn.Run(State(0, {**{name: at(name, 0) for name in feed}, **grievance.lists(world), **(start or {})}),
                   [turn.Step("others", others, writes=tuple(feed)), *grievance.steps(world)], 7,
                   grievance.numbers(over=over),
                   check=lambda b, a, out, law: turn.judge(b, a, out, law, bounds=grievance.bounds(world)))
    seen = []
    run.to(years, each=lambda y: seen.append(run.state.lists["grief"][0]))
    return run, seen


class GrievanceYear(unittest.TestCase):
    def test_the_file_is_clean_the_switch_is_on_and_the_numbers_are_explained(self):
        shipped(self, grievance)

    def test_weights_that_would_sit_at_the_top_are_refused_by_name(self):
        refused(self, "world_grievance.json: the weights grievance_fall, grievance_want", lambda: grievance.numbers(
            over={"grievance_fall": 301}))
        refused(self, "grievance_leak must be a whole number from 1", lambda: grievance.numbers(
            over={"grievance_leak": 0}))
        refused(self, "grievance_gold is not a number", lambda: grievance.numbers(over={"grievance_gold": 1}))
        world = small(PAIR)
        run = turn.Run(State(0, grievance.lists(world)), grievance.steps(world), 7, {**N, "grievance_want": 900})
        refused(self, "a ruling on the numbers of grievance: the weights", lambda: run.to(1))

    def test_each_push_by_hand(self):
        quiet = {"fare": 700, "used": 700, "stranger": False, "called": 0, "people": 1000, "siege": 0}
        push = lambda **given: dict(grievance.pushes(N, **{**quiet, **given}))
        self.assertEqual(push(), dict.fromkeys(grievance.CAUSES, 0))
        self.assertEqual(push(fare=600)["fall"], 30)                                 # a tenth of the scale, by 300
        self.assertEqual(push(fare=900)["fall"], 0)                                  # better than they were used to
        self.assertEqual(push(fare=250, used=250), {**push(), "want": 175})          # halfway under the floor, by 350
        self.assertEqual(push(stranger=True)["stranger"], 100)
        self.assertEqual([push(called=c)["arms"] for c in (25, 50, 900)], [50, 100, 100])
        self.assertEqual([push(siege=d)["siege"] for d in (90, 180, 365)], [75, 150, 150])
        self.assertEqual(push(called=5, people=0)["arms"], 0)

    def test_it_goes_to_its_resting_value_and_back_in_a_stated_number_of_years(self):
        run, seen = play({"holder": lambda y: [1 if y <= 80 else 0, 1]}, 160)
        self.assertEqual(seen[:3], [10, 19, 27])                                     # a tenth of the way each year
        self.assertEqual((seen[79], max(seen)), (100, 100))                          # its weight, and never past it
        self.assertEqual(seen[80], 90)
        # Back: 90, 81, 73, 66, 60, 54, 49, 45, 41, 37, 34, 31, 28, 26, 24, 22, 20, 18, then a point a year.
        self.assertEqual(seen.index(0, 80) - 79, 36)
        self.assertEqual(run.faults, [])

    def test_from_the_very_top_it_leaks_to_rest_in_fifty_nine_years(self):
        _, seen = play({}, 60, start={"grief": [1000, 1000]})
        self.assertEqual(seen, sorted(seen, reverse=True))
        self.assertEqual(seen.index(0) + 1, 59)

    def test_every_cause_at_once_and_for_ever_never_passes_the_scale(self):
        run, seen = play({"fare": [0, 0], "holder": [1, 0], "called": [9000, 9000], "siege": [365, 365],
                          "pop": [9000, 1000]}, 300)
        self.assertEqual(run.faults, [])
        self.assertLess(max(seen), 1000)
        self.assertEqual(seen[-1], 700)                                              # they are used to it

    def test_a_fall_hurts_and_fades_but_want_never_does(self):
        fall, seen = play({"fare": lambda y: [900 if y <= 100 else 600, 900]}, 300)
        self.assertEqual(seen[99], 0)
        self.assertGreater(max(seen[100:]), 40)
        self.assertEqual((seen[-1], fall.state.lists["used"][0]), (0, 600))
        self.assertEqual(play({"fare": [250, 500]}, 300)[1][-1], 175)

    def test_where_nobody_lives_nobody_has_a_grievance(self):
        self.assertEqual(play({"holder": [1, 1], "pop": [0, 9]}, 9)[1][-1], 0)

    def test_soldiers_called_do_not_lower_it(self):
        starving = play({"fare": [100, 500], "pop": [9000, 1000]}, 100)[1]
        armed = play({"fare": [100, 500], "pop": [9000, 1000], "called": [900, 0]}, 100)[1]
        self.assertTrue(all(a >= s for a, s in zip(armed, starving)))
        self.assertEqual(armed[-1] - starving[-1], 100)

    def test_it_is_reported_only(self):
        run, _ = play({"fare": [0, 0], "siege": [365, 0]}, 50)
        self.assertEqual(run.told(), [])
        self.assertEqual(grievance.steps(small(PAIR))[0].writes, ("grief", "used"))
        world = {**granary.made_up(), "reads": ("holder", "yield", "fare", "pop")}   # the granary with it and without
        lists, order, _ = granary.joined(world)
        base = {**granary.numbers(), **grievance.numbers()}
        one = turn.Run(State(0, lists), order, 9, base).to(80)
        two = turn.Run(State(0, {**lists, **grievance.lists(world)}), order + grievance.steps(world), 9, base).to(80)
        self.assertEqual(one.lists, {name: two.lists[name] for name in sorted(one.lists)})

    def test_the_report_names_the_worst_and_why(self):
        world = small(PAIR, reads=("holder",))
        got = grievance.report(world, {"grief": [40, 90], "used": [500, 500], "holder": [0, 0]}, N)
        self.assertEqual(got, ["Birch hills: 90 in 1000, for a realm not their own holds them",
                               "Amber fields: 40 in 1000, for what is past and fading"])

    def test_the_command_runs_alone(self):
        done, out, err = captured(grievance.main, ["--years", "120"])
        self.assertEqual((done, err), (0, ""))
        self.assertIn("found 0 faults in 120 years", out)
        self.assertEqual(captured(grievance.main, ["--years", "0"])[0], 1)


if __name__ == "__main__":
    unittest.main()
