"""The sky over the yearly turn: the squalls and their wet storms, the Waste's dry storms, lean years,
the eclipse and ships lost. Every world here is made up in the test: no map is read, no model is
asked, and nothing here says how the DM's own map would fare."""
import json
import subprocess
import sys
import unittest

from .helpers import ROOT, TmpCase, captured, REPO
from .test_world_turn import book, refused, shipped, told

from worldengine import age, land, turn, weather
from worldengine.state import State

QUIET = {"weather_surge": 0, "weather_swing": 0, "weather_sway": 0, "weather_own_sway": 0, "weather_lean": 0,
         "weather_lean_ill": 0, "weather_lean_again": 0, "weather_ordinary": 1000}
NORTH, EAST, SOUTH, WEST = land.made_up()["zones"]


def play(years, over=None, seed=7, rules=None, world=None, start=None, each=None):
    """The weather alone, or with lists of others that stand still, under the yearly checker."""
    world = world or weather.made_up(True)
    edges = weather.bounds(world)
    run = turn.Run(State(0, {**weather.lists(world), **(start or {})}), weather.steps(world), seed,
                   weather.numbers(over=over),
                   check=lambda before, after, out, law: turn.judge(before, after, out, law, bounds=edges))
    run.to(years, rules, each=(lambda y: each(y, run.state.lists)) if each else None)
    return run


class WeatherYear(TmpCase):
    def test_the_file_the_switch_and_the_numbers_as_shipped(self):
        shipped(self, weather)
        self.assertTrue(all(key.startswith("weather_") for key in weather.DEFAULTS))
        self.assertEqual(next(iter(json.loads((ROOT / weather.FILE).read_text(encoding="utf-8")))), "note")

    def test_a_bad_number_is_refused_by_name_in_the_file_and_in_a_ruling(self):
        (self.tmp / "config").mkdir()
        for text, word in (('{"weather_rain": 1}', "world_weather.json: weather_rain is not a number this file has"),
                           ('{"weather_squalls_most": 8}', "weather_squalls_least must be under weather_squalls_most"),
                           ('{"weather_lean": 900}', "come to more than 1000"),
                           ('{"weather_great": 900}', "weather_great must be a whole number from 1501"),
                           ('{"weather_lesser_times": 500}', "weather_lesser_times must be a whole number from 1000"),
                           ('{"weather_born": 0}', "weather_born must be a whole number from 1")):
            (self.tmp / weather.FILE).write_text(text, encoding="utf-8")
            refused(self, word, lambda: weather.numbers(self.tmp))
        b = book()
        b.add("number", 5, "Try it.", "2026-12-24", name="weather_squalls_least", value=40)
        refused(self, "a ruling on the numbers of the weather: weather_squalls_least must be", lambda: play(9, rules=b))

    def test_the_nearness_to_the_ring_is_checked_and_has_a_made_up_spread(self):
        self.assertEqual(weather.near_waste(land.made_up()), [0, 1, 2, 4])
        self.assertEqual(weather.near_waste({"zones": ["a sky"]}), [2])
        for bad in ([1, 2], [1, 2, 3, 6], [1, 2, 3, True], "near"):
            refused(self, "waste_near must be one whole number from 0 to 5", lambda: weather.lists(
                {**land.made_up(), "waste_near": bad}))

    def test_a_still_sky_gives_exactly_a_usual_harvest_and_only_the_eclipse_lowers_it(self):
        seen = {}
        run = play(45, QUIET, each=lambda y, now: seen.update({y: set(now["yield"])}))
        self.assertEqual({y for y in seen if seen[y] != {1000}}, {15, 30, 45})
        self.assertEqual(seen[30], {800})                                 # a usual 1000, less 200 in the 1000
        self.assertEqual({e["kind"] for e in run.told()} - {"great gathering"}, set())

    def test_the_eclipse_is_a_calendar_fact_that_nothing_offers_and_nothing_can_drop(self):
        self.assertEqual([y for y in range(-15, 50) if weather.dark(y, 15)], [15, 30, 45])
        self.assertFalse(any(weather.dark(y, 0) for y in range(50)))
        b = book()
        for kind in ("eclipse", "the eclipse", "dark"):
            b.add("drop", 1, "No dark.", "2026-12-24", event=kind, subject=NORTH, until=99)
        self.assertEqual(play(15, QUIET, rules=b).state.lists["yield"], [800] * 24)
        run = play(300)
        self.assertEqual({e["kind"] for e in run.told()} - set(weather.KINDS), set())
        self.assertNotIn("eclipse", " ".join(e["line"].lower() for e in run.told()))

    def test_dust_and_a_failed_harvest_lower_the_yield_of_that_sky_alone(self):
        b = book()
        b.add("pin", 3, "The DM says so.", "2026-12-24", event="failed harvest", subject=EAST,
              line="The east starved that winter.")
        b.add("pin", 5, "The DM says so.", "2026-12-24", event="dust surge", subject=NORTH,
              line="Dust lay on the north.")
        seen = {}
        run = play(6, QUIET, rules=b, each=lambda y, now: seen.update({y: list(now["yield"])}))
        east = [p for p, place in enumerate(weather.made_up()["provinces"]) if place["zone"] == 1]
        self.assertTrue(all((500 < v < 800) == (p in east) and (p in east or v == 1000) for p, v in enumerate(seen[3])))
        self.assertEqual(set(seen[4]), {1000})
        self.assertEqual([seen[5][0], seen[5][6]], [940, 1000])                      # two grades of dust, 30 each
        [failed], [surge] = told(run, "failed harvest"), told(run, "dust surge")
        self.assertEqual((failed["line"], failed["causes"], failed["rank"]), ("The east starved that winter.",
                                                                             ["the DM's pin"], 1))
        self.assertEqual(surge["line"], "Dust lay on the north.")

    def test_a_dropped_harvest_does_not_fail_and_a_run_of_them_is_the_greater_news(self):
        sure = {**QUIET, "weather_lean": 1000}
        ranks = [e["rank"] for e in told(play(4, sure), "failed harvest") if e["subject"] == NORTH]
        self.assertEqual(ranks, [3, 2, 1, 1])
        lines = [e["line"] for e in told(play(3, sure), "failed harvest") if e["subject"] == NORTH]
        self.assertEqual([[w in line for w in ("failed again", "went on")] for line in lines],
                         [[False, False], [True, False], [False, True]])
        b = book()
        b.add("drop", 1, "Not there.", "2026-12-24", event="failed harvest", subject=NORTH, until=9)
        run = play(4, sure, rules=b)
        self.assertNotIn(NORTH, {e["subject"] for e in run.told() if e["kind"] == "failed harvest"})
        self.assertEqual((run.state.lists["yield"][0], run.state.lists["lean_run"][0]), (1000, 0))
        self.assertLess(run.state.lists["yield"][6], 800)

    def test_a_surge_harms_the_harvest_under_every_sky_and_is_news_only_far_from_the_ring(self):
        b = book()
        for name in (NORTH, EAST, SOUTH, WEST):                      # beside the Waste the grade has no room for two more
            b.add("pin", 2, "So ruled.", "2026-12-24", event="dust surge", subject=name, line="Dust came.")
        run = play(2, {**QUIET, "weather_lean_ill": 1000, "weather_stay": 1000, "weather_born": 1,
                       "weather_fade": 1}, rules=b)
        self.assertEqual([(e["subject"], e["causes"]) for e in told(run, "failed harvest")],
                         [(name, ["dust lay on the fields"]) for name in (NORTH, EAST, SOUTH, WEST)])
        self.assertEqual({(e["subject"], e["rank"]) for e in told(play(800), "dust surge")},
                         {(EAST, 2), (SOUTH, 3), (WEST, 3)})

    def test_an_event_kept_as_it_was_offered_changes_nothing_else(self):
        fly = {"world": {**weather.made_up(True), "reads": ("seagoing",)}, "start": {"seagoing": [1] * 8}}
        run = play(90, **fly)
        for kind in weather.KINDS:
            e = told(run, kind)[-1]
            b = book()
            b.add("keep", e["year"], "Yes.", "2026-12-24", event=kind, subject=e["subject"], line=e["line"])
            self.assertEqual(play(90, rules=b, **fly).chain[90], run.chain[90], kind)

    def test_the_long_mean_of_the_harvest_is_near_usual_over_three_seeds(self):
        for seed in (1, 2, 3):
            total = []
            play(400, seed=seed, each=lambda y, now: total.append(sum(now["yield"])))
            self.assertTrue(970 <= sum(total) // (400 * 24) <= 1030, (seed, sum(total) // 9600))
            self.assertGreater(max(total) - min(total), 3000)                        # and it is no flat line

    def test_every_sentence_is_fit_and_the_news_does_not_flood(self):
        run = play(800)
        self.assertEqual(run.faults, [])
        self.assertTrue(all(e["causes"] and e["causes"] != ["by chance"] for e in run.told()))
        for kind in weather.KINDS[:3]:
            self.assertGreater(len(told(run, kind)), 10, kind)
        self.assertLess(sum(e["rank"] < 3 for e in run.told()), 150)


class WeatherPods(unittest.TestCase):
    def test_the_wet_grade_by_hand(self):
        grade = lambda squalls, usual=3000: weather.wet_grade(squalls, usual, 2200)
        self.assertEqual([grade(p) for p in range(9)], [0, 1, 2, 3, 3, 4, 4, 5, 5])  # the usual is three
        self.assertEqual([grade(p, 1000) for p in range(5)], [0, 2, 3, 4, 5])        # few squalls never make a great storm
        self.assertEqual(grade(6, 6000), 3)                                  # the usual, however many, is no news
        self.assertEqual(grade(1, 0), 2)

    def test_the_herd_stays_in_its_band_changes_by_a_pod_at_most_and_never_sits_still(self):
        for seed in (1, 2):
            herd = []
            run = play(400, seed=seed, each=lambda y, now: herd.append(sum(now["squalls"])))
            self.assertEqual(run.faults, [])
            self.assertTrue(8 <= min(herd) < max(herd) <= 13, (min(herd), max(herd)))
            self.assertLessEqual(max(abs(a - b) for a, b in zip(herd, herd[1:])), 1)
            self.assertTrue(all(len(set(herd[y:y + 40])) > 1 for y in range(0, 360, 40)), seed)

    def test_a_band_the_dm_moves_is_reached_a_pod_a_year(self):
        herd = []
        b = book()
        b.add("number", 10, "More of them.", "2026-12-24", name="weather_squalls_most", value=30)
        b.add("number", 10, "More of them.", "2026-12-24", name="weather_squalls_least", value=25)
        play(60, rules=b, each=lambda y, now: herd.append(sum(now["squalls"])))
        self.assertEqual(herd[10] - herd[9], 1)
        self.assertTrue(all(25 <= h <= 30 for h in herd[30:]))

    def test_a_surge_leaves_a_bloom_in_the_next_sky_and_the_pods_go_to_it_and_eat_it(self):
        pulled = {**QUIET, "weather_pull": 100, "weather_stay": 0}
        b = book()
        b.add("pin", 2, "So ruled.", "2026-12-24", event="dust surge", subject=EAST, line="Dust came off the Waste.")
        seen = {}
        play(12, pulled, rules=b, each=lambda y, now: seen.update({y: {k: list(now[k]) for k in now}}))
        self.assertEqual(seen[2]["dry"], [0, 3, 2, 4])                               # nearness 1, and two grades more
        self.assertEqual(seen[1]["bloom"], [0] * 4)
        self.assertEqual([z for z in range(4) if seen[2]["bloom"][z]], [2])
        self.assertGreaterEqual(seen[3]["squalls"][2], sum(seen[3]["squalls"]) - 2)        # nearly every squall went
        self.assertEqual((seen[3]["wet"][2], seen[12]["bloom"]), (5, [0] * 4))
        still = play(3, {**QUIET, "weather_stay": 1000, "weather_born": 1, "weather_fade": 1}, rules=b)
        self.assertEqual(still.state.lists["squalls"], weather.lists(weather.made_up(True))["squalls"])

    def test_dry_storms_rise_toward_the_ring_and_wet_ones_do_not(self):
        dry, wet = [0] * 4, [0] * 4

        def each(_y, now):
            for z in range(4):
                dry[z] += now["dry"][z]
                wet[z] += now["wet"][z]
        play(600, each=each)
        self.assertEqual(dry, sorted(dry))
        self.assertGreater(dry[3], 3 * 600)
        self.assertLess(dry[0], 600)
        self.assertLess(max(wet) - min(wet), 600)                                    # less than a grade between them

    def test_a_great_gathering_is_news_when_it_begins_and_a_pin_and_a_drop_are_obeyed(self):
        first = next(e for e in told(play(200), "great gathering"))
        b = book()
        b.add("drop", first["year"], "Not that year.", "2026-12-24", event="great gathering", subject=first["subject"])
        b.add("pin", 2, "So ruled.", "2026-12-24", event="great gathering", subject=WEST, line="The sky went white.")
        seen = {}
        run = play(200, rules=b, each=lambda y, now: seen.update({y: {k: list(now[k]) for k in ("squalls", "wet")}}))
        self.assertEqual(run.faults, [])
        self.assertEqual((seen[2]["wet"][3], told(run, "great gathering")[0]["line"]), (5, "The sky went white."))
        self.assertGreater(seen[2]["squalls"][3], 4)                                    # the squalls it needs were drawn in
        self.assertTrue(8 <= sum(seen[2]["squalls"]) <= 13)                             # and none was made
        zone = [NORTH, EAST, SOUTH, WEST].index(first["subject"])
        alone = play(first["year"], rules=book_with(first))
        self.assertEqual(alone.state.lists["wet"][zone], 4)
        wet = {}
        news = told(play(200, each=lambda y, now: wet.update({y: list(now["wet"])})), "great gathering")
        starts = sum(wet[y][z] == 5 and (y == 1 or wet[y - 1][z] < 5) for y in wet for z in range(4))
        self.assertEqual(len(news), starts)

    def test_the_same_seed_gives_the_same_history_in_another_process_and_another_seed_does_not(self):
        code = ("from tests.worldengine.test_world_weather import play\n"
                "print(play(120).chain[120])")
        other = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True)
        self.assertEqual(other.stdout.strip().splitlines()[-1:], [play(120).chain[120]], other.stderr)
        self.assertNotEqual(play(120, seed=8).chain[120], play(120).chain[120])

def book_with(event):
    b = book()
    b.add("drop", event["year"], "Not that year.", "2026-12-24", event=event["kind"], subject=event["subject"])
    return b


class WeatherShips(unittest.TestCase):
    N = weather.DEFAULTS

    def fly(self, seagoing, years=1, over=None, route=(-1, -1, -1), rules=None, reads=("seagoing", "route"), each=None):
        return play(years, over, rules=rules, world={**weather.made_up(True), "reads": reads},
                    start={"seagoing": list(seagoing), "route": list(route)}, each=each)

    def test_the_dm_s_rule_by_hand(self):
        loss = lambda seagoing, dry, wet: weather.ship_loss(seagoing, dry, wet, self.N)
        for dry in range(6):
            for wet in range(6):
                true, lesser = loss(2, dry, wet), loss(1, dry, wet)
                self.assertEqual(loss(0, dry, wet), (0, 0))
                self.assertEqual(true, (20 * max(0, dry - 2), 0))                    # wet storms take no true great ship
                self.assertEqual(lesser[0], 2 * true[0])                             # dry storms take twice as many
                self.assertEqual(lesser[1], 50 * max(0, wet - 3))                    # and the squalls' storms its own
        self.assertEqual((loss(2, 5, 5), loss(1, 5, 5)), ((60, 0), (120, 100)))

    def test_who_loses_ships(self):
        got = self.fly([0, 2, 1, 0, 0, 0, 2, 1], over=QUIET).state.lists["ships_lost"]
        # Zones by realm: the first two under the north, the last two under the west, where the Waste is near.
        self.assertEqual([got[r] for r in (0, 1, 3, 4, 5)], [0] * 5)
        self.assertTrue(20 <= got[6] <= 60, got)                              # dry grade 4: 40, half to half again
        self.assertTrue(40 <= got[7] <= 270, got)
        held = self.fly([0, 2, 0, 0, 0, 0, 0, 0], over=QUIET, route=(1, -1, -1)).state.lists["ships_lost"]
        self.assertTrue(20 <= held[1] <= 60, held)                                   # a holder's ships work at the Waste
        for reads in ((), ("route",)):                                               # nobody says who seagoing: no loss
            self.assertEqual(self.fly([2] * 8, reads=reads).state.lists["ships_lost"], [0] * 8)

    def test_a_hard_year_is_told_with_its_true_cause_a_pin_makes_one_and_a_drop_spares_the_ships(self):
        run = self.fly([1] * 8, 200)
        self.assertEqual(run.faults, [])
        news = told(run, "ships lost")
        self.assertEqual({c for e in news for c in e["causes"]}, {"a year of dry storms", "a year of wet storms"})
        for e in news:
            self.assertIn(e["causes"][0].split()[3], e["line"])
        true = self.fly([2] * 8, 200)
        self.assertEqual({e["causes"][0] for e in told(true, "ships lost")}, {"a year of dry storms"})
        self.assertGreater(len(news), 2 * len(told(true, "ships lost")))
        first, realms = news[0], weather.made_up()["realms"]
        spared = self.fly([1] * 8, first["year"], rules=book_with(first))
        self.assertEqual(spared.state.lists["ships_lost"][realms.index(first["subject"])], 0)
        b = book()
        for name in realms[:2]:
            b.add("pin", 1, "So ruled.", "2026-12-24", event="ships lost", subject=name, line="They did not come home.")
        run = self.fly([2] + [0] * 7, over=QUIET, rules=b)
        self.assertEqual(run.state.lists["ships_lost"][:2], [self.N["weather_ship_news"], 0])
        self.assertEqual(len(run.notes[1]), 1)                                       # the second realm had none to lose
        self.assertEqual(run.faults, [])

    def test_a_planted_fault_is_caught(self):
        world = weather.made_up(True)
        was = State(0, weather.lists(world))
        now = State(1, {**weather.lists(world), "yield": [2500] + [1000] * 23, "wet": [6, 0, 0, 0]})
        self.assertEqual(len(turn.judge(was, now, [], bounds=weather.bounds(world))), 2)

    def test_joined_with_the_land_and_the_climb_to_flight_the_command_tells_a_plain_account(self):
        code, out, err = captured(weather.main, ["--years", "300"])
        self.assertEqual((code, err), (0, ""))
        self.assertIn("The yearly checker found 0 faults", out)
        for bad in (["--years", "0"], ["--years", "x"], ["--storms"]):
            code, out, err = captured(weather.main, bad)
            self.assertEqual((code, len(err.strip().splitlines())), (1, 1), bad)

    def test_the_names_do_not_meet_the_land_s_or_the_age_s(self):
        world = weather.made_up()
        self.assertEqual(set(weather.lists(world)) & (set(land.lists(world)) | set(age.lists(world))), set())
        self.assertEqual(set(weather.DEFAULTS) & set(age.DEFAULTS), set())
        self.assertEqual(sorted(weather.lists(world)), sorted(weather.bounds(world)))


if __name__ == "__main__":
    unittest.main()
