"""A commander's plan (block N3 commander.py). Every army is made up; no map is read, no model asked."""
import unittest
from unittest import mock

from .helpers import ROOT, captured, refusal
from .test_living_hexes import clean

from worldengine import magic
from worldengine import battle, commander

MIXED = [["heavy_foot", 5], ["pikes", 2], ["light_riders", 2], ["archers", 3]]


class CommanderPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r, cls.system, cls.n = battle.rules(), magic.load(), dict(commander.COMMANDER_DEFAULTS)
        cls.ours, cls.foe = battle.army("the men of the ford", MIXED), battle.army("the men of the hill", MIXED)

    def plan(self, skill, seed=5, **more):
        given = {"r": self.r, "system": self.system, "n": self.n, **more}
        return commander.plan(self.ours, self.foe, skill, seed, 12, "the ford", **given)

    def test_the_file_is_clean(self):
        self.assertEqual(clean(ROOT / "commander.py"), [])
        self.assertEqual(sorted(commander.COMMANDER_LIMITS), sorted(commander.COMMANDER_DEFAULTS))

    def test_no_skill_is_the_plain_plan_and_the_same_battle_to_the_last_man(self):
        with mock.patch.object(battle, "fight") as fight:
            army, why = self.plan(0)
        self.assertEqual((fight.call_count, why), (0, commander.PLAIN))
        self.assertIs(army, self.ours)
        fought = [battle.fight(a, self.foe, self.r, self.system, 40) for a in (self.ours, army)]
        self.assertEqual(fought[0], fought[1])

    def test_an_arrangement_adds_and_loses_nobody_and_puts_the_kind_where_it_was_asked(self):
        for side in (0, 1):
            plan = ("light_riders", "pikes", "", "heavy_foot", "close")
            got = commander.arrange(MIXED, plan, side, 9)
            men = [kind for kind, n in got for _ in range(n)]
            self.assertEqual(sorted(men), sorted(kind for kind, n in MIXED for _ in range(n)))
            wing = [battle.wing_of(side, i, 9) for i in range(9)]
            self.assertEqual([k for k, w in zip(men, wing) if w == "left"].count("light_riders"), 2)
            self.assertEqual([k for k, w in zip(men, wing) if w == "centre"].count("pikes"), 2)
            self.assertEqual(men[9:], ["heavy_foot"] * 3)
            battle.sound({"name": "us", "bands": got}, self.r)
        self.assertIs(commander.arrange(MIXED, commander.NONE, 0, 9), MIXED)

    def test_the_width_he_reckons_with_is_the_battle_s_own(self):
        for mine, foe, ground in ((12, 12, "open"), (30, 26, "hills"), (3, 9, "pass"), (50, 44, "forest")):
            one, two = battle.army("a", [["heavy_foot", mine]]), battle.army("b", [["heavy_foot", foe]])
            seen = []

            def look(side, place, front):
                seen.append(front)
                return real(side, place, front)
            real = battle.wing_of
            with mock.patch.object(battle, "wing_of", look):
                battle.fight(one, two, self.r, self.system, 3, land=ground)
            self.assertEqual({commander.front_of(mine, foe, ground, self.r)}, set(seen))

    def test_a_scout_blurs_what_he_sees_and_shows_no_more_than_the_bands(self):
        foe = battle.army("the men of the hill", [["heavy_foot", 100], ["war_beasts", 4]], defends=True, skill=1300,
                          order="loose")
        seen = [commander.scout(foe, 200, 5, day, r=self.r) for day in range(40)]
        foot = [s["bands"][0][1] for s in seen]
        self.assertTrue(all(80 <= n <= 120 for n in foot) and len(set(foot)) > 10, foot)
        self.assertEqual((set(seen[0]), seen[0]["bands"][1]), ({"name", "bands", "defends"}, ["war_beasts", 1]))
        self.assertEqual(commander.scout(foe, 0, 5, r=self.r)["bands"][0], ["heavy_foot", 100])

    def test_he_is_no_prophet_his_trial_seeds_are_never_a_real_one(self):
        seeds = []

        def look(one, two, r, system, seed, **more):
            seeds.append(seed)
            return real(one, two, r, system, seed, **more)
        real = battle.fight
        with mock.patch.object(battle, "fight", look):
            self.plan(1)
        self.assertEqual(len(set(seeds)), self.n["commander_trials"])                # the same days for every plan
        self.assertTrue(all(s % 2 == 1 for s in seeds))
        self.assertTrue(all(commander.real(draw) % 2 == 0 for draw in (0, 1, 7, 2 ** 32 - 1)))

    def test_the_same_question_gets_the_same_plan_with_its_reason_in_words(self):
        got = [self.plan(3, seed) for seed in (5, 5, 6, 8)]
        self.assertEqual(got[0], got[1])
        self.assertTrue(any(why != commander.PLAIN for _, why in got))
        for army, why in got:
            self.assertFalse(any(ch.isdigit() for ch in why))
            self.assertEqual(sum(n for _, n in army["bands"]), 12)

    def test_a_change_is_kept_only_when_it_did_better_on_the_same_days(self):
        loose = lambda one, two, *rest, **more: {
            "winner": 0 if one.get("order") == "loose" else 1, "dead": [0, 0], "start": [1, 1]}
        with mock.patch.object(battle, "fight", loose):
            army, why = self.plan(2)
        self.assertEqual((army["order"], army["bands"], why), ("loose", MIXED, "had the men stand loose"))
        flat = {"winner": None, "dead": [0, 0], "start": [1, 1]}
        with mock.patch.object(battle, "fight", lambda *a, **k: flat):
            self.assertEqual(self.plan(3), (self.ours, commander.PLAIN))             # nothing helped

    def test_a_skill_out_of_range_is_refused(self):
        for bad in (-1, 4, True, "two"):
            refusal(self, ValueError, lambda: self.plan(bad), "a whole number from 0 to 3")

    def test_the_measure_is_fair_and_the_command_refuses_in_words(self):
        won, lost, none = commander.measure(60, 0)
        self.assertEqual(won, lost)                                                  # the plain plan against itself
        self.assertEqual(won + lost + none, 60)
        self.assertEqual(captured(commander.main, ["--ground", "the moon"])[0], 2)


if __name__ == "__main__":
    unittest.main()
