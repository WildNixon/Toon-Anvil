"""Food and people by province. Every land here is made up in the test: no
map is read, no model is asked, and a made-up land proves nothing about the DM's map."""
import subprocess
import sys
import unittest

from .helpers import ROOT, TmpCase, captured, REPO
from .test_world_turn import bad_numbers, refused, shipped

from worldengine import events, granary, land, turn
from worldengine.state import State

PLACES = [("Amber fields", 0, 1000, 10000)]
PAIR = [("Amber fields", 0, 9000, 10000), ("Birch hills", 1, 1000, 10000)]
STILL = {"granary_settle_odds": 0}


def small(places, borders=(), reads=(), realms=2):
    """A land of a few provinces: (name, realm, people, room), and pairs that touch."""
    size, sums = len(places), lambda k: [sum(p[k] for p in places if p[1] == r) for r in range(realms)]
    most = [max(a, b) for a, b in zip(sums(2), sums(3))]
    return land.check({
        "realms": ["Amber", "Birch", "Cedar"][:realms], "people": sums(2), "room": most, "zones": ["the north"],
        "provinces": [{"name": n, "realm": r, "people": p, "room": m, "kind": "open", "coast": False, "zone": 0}
                      for n, r, p, m in places],
        "borders": [(a, b, 4, "land") for a, b in borders], "reads": tuple(reads),
        "days": [0 if a == b else 5 for a in range(size) for b in range(size)]})


def pin(kind, subject, line="So the DM wrote it.", other=""):
    return {"kind": kind, "subject": subject, "line": line, "other": other}


def hold(kind, subject, since=0, until=9999):
    return {"kind": kind, "subject": subject, "other": "", "since": since, "until": until}


def play(world, years, over=None, feed=None, pins=None, holds=(), numbers=(), start=None, seed=7):
    """Work years one by one, checked and with the ledger of people. `feed` gives the lists other files would write,
    as they stand or by year. Returns the states, the events, the notes and the faults."""
    feed = {name: feed[name] for name in sorted(feed or {})}
    at = lambda name, year: list(feed[name](year) if callable(feed[name]) else feed[name])

    def others(hand):
        for name in feed:
            hand.write(name)[:] = at(name, hand.year)
    order = [turn.Step("others", others, writes=tuple(feed)), *granary.steps(world)]
    states = [State(0, {**{name: at(name, 0) for name in feed}, **granary.lists(world), **(start or {})})]
    turn.order(order, states[0].lists)
    base, rules, told, notes, faults = granary.numbers(over=over), turn.Rules(pins, holds, numbers), [], [], []
    for _ in range(years):
        after, out, said = turn.turn(states[-1], order, seed, rules, base)
        faults += turn.judge(states[-1], after, out, rules, bounds=granary.bounds(world))
        faults += granary.ledger(world, states[-1], after)
        states.append(after)
        told, notes = told + out, notes + said
    return states, told, notes, faults


def year(world, **given):
    """The lists after one year, which must be sound."""
    states, told, notes, faults = play(world, 1, **given)
    assert not faults, faults
    return states[1].lists, told, notes


class GranaryNumbers(TmpCase):
    def test_the_file_the_switch_and_the_numbers_as_shipped(self):
        shipped(self, granary)
        self.assertIn("proves nothing about the DM's map", " ".join(granary.__doc__.split()))

    def test_a_bad_file_is_refused_by_name(self):
        bad_numbers(self, granary, (
                ('{"granary_run": 3, "granary_run": 4}', "world_granary.json: granary_run is written twice"),
                ("[1]", "world_granary.json: the file must be one { ... }"),
                ('{"granary_gold": 4}', "granary_gold is not a number this file has"),
                ('{"granary_famine": 2.5}', "granary_famine must be a whole number"),
                ('{"granary_ease": 0}', "granary_ease must be a whole number from 1 to 5000"),
                ('{"granary_grow": 40}', "granary_grow is more than granary_births"),
                ('{"granary_start": 1001}', "granary_start is more than granary_most"),
                ('{"granary_flee": 5}', "granary_move is more than granary_flee"),
                ('{"granary_settlers": 10}', "granary_least is more than granary_settlers")))

    def test_a_ruling_that_makes_the_numbers_unsound_is_refused_in_plain_words(self):
        refused(self, "a ruling on the numbers of the granary: granary_grow is more than granary_births",
                lambda: play(small(PLACES), 3, numbers=[(2, "granary_grow", 90)]))

    def test_the_years_to_double_by_hand(self):
        self.assertEqual(granary.doubling({"granary_grow": 100}), 8)                 # 1.1 to the eighth is 2.14
        self.assertEqual(granary.doubling(granary.DEFAULTS), 59)
        self.assertIsNone(granary.doubling({"granary_grow": 0}))

    def test_how_people_fare_by_hand(self):
        for food, need, want in ((100, 100, 500), (50, 100, 250), (0, 100, 0), (150, 100, 750), (200, 100, 1000),
                                 (900, 100, 1000), (0, 0, 500)):
            self.assertEqual(granary.reading(food, need, 1000), want)
        self.assertEqual(granary.reading(150, 100, 500), 1000)                       # half a year's food is ease enough

    def test_the_command_runs_alone_and_says_the_years_to_double(self):
        done, out, err = captured(granary.main, ["--years", "60"])
        self.assertEqual((done, err), (0, ""))
        self.assertSays(out, "Years to double on land with room to spare: 59.", "found 0 faults")
        for given, word in ((["--years", "0"], "--years must be 1 or more"), (["--years", "x"], "one whole number"),
                            (["--granary_grow", "60"], "granary_grow is more than granary_births")):
            done, out, err = captured(granary.main, given)
            self.assertEqual((done, len(err.strip().splitlines())), (1, 1))
            self.assertIn(word, err)


class GranaryYear(unittest.TestCase):
    def one(self, feed=None, places=PLACES, **given):
        got, _, _ = year(small(places, reads=tuple(sorted(feed or {}))), feed=feed, **given)
        return {name: got[name][0] for name in ("pop", "store", "fare", "born", "died", "odd")}

    def test_a_usual_year_by_hand(self):
        # They sow for 1,250; the court takes 62; with the 500 in store 1,688 is on hand and 688 is over, a tenth of
        # it spoils. Growth is 12 in the thousand, by 8,000 parts of 9,000: 10 people and 666 thousandths carried.
        self.assertEqual(self.one(), {"pop": 1010, "store": 619, "fare": 844, "born": 35, "died": 25, "odd": 666})

    def test_a_year_with_no_harvest_by_hand(self):
        # The 500 in store feed half of them; a quarter of the other 500 die, and nobody is added.
        self.assertEqual(self.one({"yield": [0]}), {"pop": 875, "store": 0, "fare": 250, "born": 35, "died": 160,
                                                    "odd": 666})

    def test_the_sick_and_the_fallen_are_taken_off_the_people_and_do_not_eat(self):
        got = self.one({"ill": [40], "fallen": [60]})
        self.assertEqual(got["pop"], 900 + got["born"] - got["died"])
        self.assertEqual(got["store"], (500 + 1125 - 56 - 900) * 900 // 1000)

    def test_an_army_s_food_and_what_trade_takes_come_off_the_store_and_what_it_lands_goes_on(self):
        self.assertEqual(self.one({"eaten": [300]})["store"], (1688 - 300 - 1000) * 900 // 1000)
        self.assertEqual(self.one({"landed": [-200]})["store"], (1688 - 200 - 1000) * 900 // 1000)
        self.assertEqual(self.one({"landed": [150]})["store"], (1688 + 150 - 1000) * 900 // 1000)
        self.assertEqual(self.one({"eaten": [10 ** 6]})["fare"], 0)                  # never less than nothing

    def test_new_fields_feed_more_and_raise_the_resting_point(self):
        full = [("Amber fields", 0, 9000, 10000)]                                    # at rest: nine tenths of the room
        self.assertEqual(self.one(places=full)["pop"], 9000)
        got = self.one({"tilled": [200]}, places=full)
        self.assertGreater(got["pop"], 9000)
        self.assertGreater(got["store"], self.one(places=full)["store"])

    def test_the_court_never_takes_what_the_people_need_to_eat(self):
        tight = [("Amber fields", 0, 1000, 1020)]
        self.assertEqual(self.one(places=tight)["store"], (500 + 1020 - 20 - 1000) * 900 // 1000)
        self.assertEqual(self.one({"yield": [900]}, places=tight, over={"granary_burden": 1000})["store"],
                         (500 + 918 - 1000) * 900 // 1000)

    def test_those_called_to_arms_do_not_sow(self):
        self.assertEqual(self.one({"called": [200, 0]})["store"], (500 + 1000 - 1000) * 900 // 1000)
        self.assertEqual(self.one({"called": [10 ** 6, 0]})["fare"], 250)            # all called: only the store

    def test_a_store_holds_a_most_and_a_land_with_nobody_keeps_nothing(self):
        self.assertEqual(self.one({"yield": [2000]}, over={"granary_most": 600})["store"], 600)
        self.assertEqual(self.one(places=[("Amber fields", 0, 0, 10000)], over=STILL),
                         {"pop": 0, "store": 0, "fare": 500, "born": 0, "died": 0, "odd": 0})

    def test_eighty_people_grow_though_a_year_adds_less_than_a_person(self):
        states, _, _, faults = play(small([("Amber fields", 0, 80, 10000)]), 60)
        self.assertEqual(faults, [])
        self.assertEqual(states[1].lists["pop"], [80])
        self.assertGreater(states[60].lists["pop"][0], 150)                          # about double, as it should be

    def test_a_people_settles_at_the_stated_margin_and_never_passes_it(self):
        for people in (500, 8000, 9000, 10000):
            states, _, _, faults = play(small([("Amber fields", 0, people, 10000)]), 900)
            seen = [s.lists["pop"][0] for s in states]
            self.assertEqual(faults, [])
            self.assertLessEqual(abs(seen[-1] - 9000), 90, people)
            self.assertLessEqual(max(seen), max(people, 9000))
            self.assertEqual(seen, sorted(seen, reverse=people > 9000))              # one way only: no swing

    def test_after_a_shock_the_people_come_back_without_overshoot(self):
        world = small([("Amber fields", 0, 9000, 10000)], reads=("yield",))
        states, told, _, faults = play(world, 300, feed={"yield": lambda y: [300 if 20 <= y < 26 else 1000]})
        seen = [s.lists["pop"][0] for s in states]
        self.assertEqual(faults, [])
        self.assertLess(min(seen), 6000)
        self.assertGreater(min(seen), 1000)
        self.assertGreater(seen[-1], 8500)
        self.assertLessEqual(max(seen), 9000)
        self.assertEqual([(e["kind"], e["rank"], e["causes"]) for e in told], [("hunger", 2, ["poor harvests"])])

    def hungry(self, **given):
        world = small(PLACES, reads=("yield",))
        return play(world, 8, feed={"yield": [500]}, **given)

    def test_a_run_of_hungry_years_is_told_once_at_its_stated_year(self):
        states, told, _, faults = self.hungry()
        first = next(s.year for s in states if s.lists["lean"][0] == 1)
        self.assertEqual([e["year"] for e in told], [first + 2])
        self.assertEqual(told[0]["line"], "Amber fields went hungry year upon year, for the harvests had failed.")
        self.assertEqual(faults, [])

    def test_the_cause_of_a_hunger_is_named(self):
        for feed, places, cause in (({"eaten": [5000]}, PLACES, "an army fed from the land"),
                                    ({"eaten": [1], "yield": [500]}, PLACES, "poor harvests"),
                                    ({"called": [900, 0]}, PLACES, "too many called to arms"),
                                    ({"yield": [1000]}, [("Amber fields", 0, 9000, 4000)],
                                     "more people than the land feeds")):
            _, told, _, _ = play(small(places, reads=tuple(feed)), 6, feed=feed)
            self.assertEqual(told[0]["causes"], [cause])

    def test_a_dropped_hunger_leaves_them_fed(self):
        states, told, _, faults = self.hungry(holds=[hold("hunger", "Amber fields")])
        self.assertEqual((told, faults), ([], []))
        self.assertLess(max(s.lists["lean"][0] for s in states), 3)
        self.assertIn(500, [s.lists["fare"][0] for s in states[1:]])

    def test_a_pinned_hunger_happens_in_a_good_year_and_in_the_dm_s_words(self):
        got, told, notes = year(small(PLACES), pins={1: [pin("hunger", "Amber fields")]})
        self.assertEqual((got["fare"], got["died"], notes), ([300], [35 + 100], []))
        self.assertEqual((told[0]["line"], told[0]["causes"], told[0]["rank"]),
                         ("So the DM wrote it.", ["the DM's pin"], 1))


class GranaryMoving(unittest.TestCase):
    def test_leavers_go_to_better_living_and_the_ledger_balances(self):
        got, told, _ = year(small(PAIR, [(0, 1)]), over={"granary_ease": 200}, start={"fare": [500, 1000]})
        self.assertEqual(got["left"], [45, 0])                                       # 9,000 by 10 by half
        self.assertEqual(got["arrived"], [0, 45])
        self.assertEqual(told, [])

    def test_nobody_moves_for_a_small_gain_or_to_a_full_or_far_land(self):
        for fare, places, borders in (([500, 550], PAIR, [(0, 1)]), ([500, 1000], PAIR, []),
                                      ([500, 1000], [PAIR[0], ("Birch hills", 1, 9500, 10000)], [(0, 1)])):
            self.assertEqual(year(small(places, borders), start={"fare": fare})[0]["left"], [0, 0])

    def test_no_crowd_is_sent_past_the_resting_point(self):
        places = [("Amber fields", 0, 90000, 100000), ("Birch hills", 1, 800, 1000), ("Cedar vale", 0, 90000, 100000)]
        got, _, _ = year(small(places, [(0, 1), (1, 2)]), start={"fare": [100, 1000, 100]})
        self.assertEqual(got["left"], [33, 0, 33])                                   # a third each of the 100 places
        self.assertLessEqual(got["pop"][1], 900)

    def test_the_order_of_the_provinces_does_not_matter(self):
        three = [*PAIR, ("Cedar vale", 1, 3000, 9000)]
        one, _, _ = year(small(three, [(0, 1), (0, 2)]), start={"fare": [400, 1000, 800]})
        two, _, _ = year(small([three[2], three[1], three[0]], [(0, 2), (1, 2)]), start={"fare": [800, 1000, 400]})
        self.assertEqual(one["pop"], two["pop"][::-1])

    def fleeing(self, **given):
        return year(small(PAIR, [(0, 1)]), start={"fare": [200, 1000], "lean": [3, 0]}, **given)

    def test_people_in_want_leave_in_numbers_and_it_is_told(self):
        got, told, _ = self.fleeing()
        self.assertEqual(got["left"], [720, 0])                                      # 9,000 by 100 by eight tenths
        self.assertEqual(told[0]["line"],
                         "People left Amber fields in great numbers for Birch hills, driven out by hunger.")
        self.assertEqual((told[0]["other"], told[0]["causes"], told[0]["rank"]), ("Birch hills", ["hunger"], 2))
        got, told, _ = self.fleeing(holds=[hold("leaving", "Amber fields")])
        self.assertEqual((got["left"], told), ([0, 0], []))                          # dropped: they stay

    def test_a_pinned_leaving_happens_and_goes_where_the_pin_says(self):
        places = [*PAIR, ("Cedar vale", 1, 1000, 10000)]
        got, told, notes = year(small(places, [(0, 1), (0, 2)]),
                                pins={1: [pin("leaving", "Amber fields", other="Cedar vale")]})
        self.assertEqual((got["left"], got["arrived"], notes), ([900, 0, 0], [0, 0, 900], []))
        got, _, notes = year(small(places, [(0, 1)]), pins={1: [pin("leaving", "Amber fields", other="Cedar vale")]})
        self.assertEqual((sum(got["left"]), len(notes)), (0, 1))                     # no way there: the note says so

    def empty(self, **given):
        return year(small([PAIR[0], ("Birch hills", 1, 0, 10000)], [(0, 1)]), **given)

    def test_an_event_kept_just_as_it_was_offered_changes_no_list(self):
        thin = [PAIR[0], ("Birch hills", 1, 15, 10000), ("Cedar vale", 1, 30, 0)]
        for world, given in ((small(PLACES, reads=("yield",)), {"feed": {"yield": [500]}}),
                             (small([*PAIR, thin[2]], [(0, 1), (0, 2)]), {"start": {"fare": [200, 1000, 500]}}),
                             (small(thin, [(0, 1), (1, 2)]), {"over": {"granary_settle_odds": 1000}})):
            states, told, _, _ = play(world, 6, **given)
            for e in told:
                again = play(world, 6, pins={e["year"]: [pin(e["kind"], e["subject"], e["line"], e["other"])]}, **given)
                self.assertEqual([s.lists for s in states], [s.lists for s in again[0]], e["line"])
                self.assertEqual((len(again[1]), again[2:]), (len(told), ([], [])))
        self.assertLessEqual({"settled", "emptied"}, {e["kind"] for e in told})
        got, _, notes = year(small(PAIR, [(0, 1)]), pins={1: [pin("settled", "Birch hills")]})
        self.assertEqual((sum(got["left"]), len(notes)), (0, 1))                     # it is not empty: the note says so

    def test_an_empty_land_beside_a_crowded_one_is_settled(self):
        got, told, _ = self.empty(over={"granary_settle_odds": 1000})
        self.assertEqual((got["left"], got["pop"][1]), ([200, 0], 200))
        self.assertEqual([(e["kind"], e["subject"], e["other"], e["rank"]) for e in told],
                         [("settled", "Birch hills", "Amber fields", 2)])
        sure = {"granary_settle_odds": 1000}
        for given in ({"over": STILL}, {"over": sure, "holds": [hold("settled", "Birch hills")]},
                      {"over": sure, "start": {"pop": [1500, 0]}}):
            got, told, _ = self.empty(**given)
            self.assertEqual((got["pop"][1], told), (0, []))
        got, _, notes = self.empty(over=STILL, pins={1: [pin("settled", "Birch hills")]})
        self.assertEqual((got["pop"][1], notes), (200, []))

    def test_the_last_few_leave_and_a_land_lies_empty(self):
        world = small([PAIR[0], ("Birch hills", 1, 15, 10000)], [(0, 1)])
        got, told, _ = year(world, over=STILL)
        self.assertEqual((got["pop"][1], got["left"][1]), (0, 15))
        self.assertEqual([(e["kind"], e["rank"], e["causes"]) for e in told],
                         [("emptied", 1, ["too few hands to go on"])])
        got, told, _ = year(world, over=STILL, holds=[hold("emptied", "Birch hills")])
        self.assertEqual((got["pop"][1], told), (15, []))
        got, _, notes = year(small(PAIR, [(0, 1)]), pins={1: [pin("emptied", "Birch hills")]})
        self.assertEqual((got["pop"][1], notes), (0, []))

    def test_a_land_whose_people_all_died_is_told_as_empty(self):
        world = small(PAIR, [(0, 1)], reads=("ill",))
        got, told, _ = year(world, feed={"ill": [0, 1000]}, over=STILL)
        self.assertEqual((got["pop"][1], told[0]["kind"], told[0]["causes"]), (0, "emptied", ["the sickness"]))

    def test_a_planted_fault_is_found_by_the_ledger(self):
        world = small(PAIR, [(0, 1)])
        states, _, _, _ = play(world, 1)
        bad = states[1].copy()
        bad.lists["pop"][0] += 1
        self.assertIn("Amber fields should hold", granary.ledger(world, states[0], bad)[0])
        bad.lists["arrived"][0] += 1                                                 # it adds up there, not in all
        self.assertIn("arrived", granary.ledger(world, states[0], bad)[0])

    def test_with_the_sheet_joined_it_moves_nobody_and_writes_no_people(self):
        world = small(PAIR, [(0, 1)], reads=("sheet",))
        self.assertFalse({"pop", "left", "arrived"} & {*granary.lists(world), *granary.bounds(world)})
        step = granary.steps(world)[0]
        self.assertFalse({"pop", "left", "arrived"} & set(step.writes))
        before = State(0, {**granary.lists(world), "pop": [9000, 1000], "fare": [100, 1000]})
        after, _, _ = turn.turn(before, [step], 7, turn.Rules(), granary.numbers())
        self.assertEqual(after.lists["pop"], [9000, 1000])
        self.assertGreater(after.lists["born"][1], after.lists["died"][1])

    def test_the_realms_sums_follow_the_holder_and_the_new_fields(self):
        world = small(PAIR, reads=("holder", "tilled"))
        lists = {"pop": [9000, 1000], "holder": [1, 1], "tilled": [100, 0], "people": [0, 0], "room": [0, 0]}
        given = turn.Step("given", lambda hand: None, writes=("pop", "holder", "tilled"))
        step = granary.realms(world)
        turn.order([given, step], lists)
        after, _, _ = turn.turn(State(0, lists), [given, step], 7)
        self.assertEqual((step.name, after.lists["people"], after.lists["room"]), ("people", [0, 10000], [0, 21000]))

    def long(self, years=300, seed=9):
        world = granary.made_up()
        lists, order, edges = granary.joined(world)
        run = turn.Run(State(0, lists), order, seed, granary.numbers(), check=lambda b, a, out, law: turn.judge(
            b, a, out, law, bounds=edges) + granary.ledger(world, b, a))
        run.to(years)
        return run, world

    def test_three_hundred_years_balance_and_neither_collapse_nor_overshoot(self):
        run, world = self.long()
        self.assertEqual(run.faults, [])
        rest = [p["room"] * 9 // 10 for p in world["provinces"]]
        for now, most in zip(run.state.lists["pop"], rest):
            self.assertLessEqual(now, most)
        self.assertGreater(sum(run.state.lists["pop"]), 5 * sum(p["people"] for p in world["provinces"]))
        self.assertEqual(sum(run.state.lists["people"]), sum(run.state.lists["pop"]))

    def test_a_whole_age_does_not_flood_the_dm_or_die_out(self):
        run, _ = self.long(1600)
        self.assertEqual(run.faults, [])
        book = events.chronicle(run.told(), below=2)
        self.assertLess(sum(len(book[c]) for c in sorted(book)), 300)
        self.assertGreater(sum(run.state.lists["pop"]) * 10, sum(run.state.lists["room"]) * 5)
        self.assertEqual(run.state.lists["pop"].count(0), 0)

    def test_the_same_seed_gives_the_same_history_in_another_process(self):
        run, _ = self.long(60)
        self.assertEqual(run.chain[60], self.long(60)[0].chain[60])
        self.assertNotEqual(run.chain[60], self.long(60, seed=10)[0].chain[60])
        done = subprocess.run([sys.executable, "-m", "worldengine.granary", "--years", "60"], cwd=REPO, capture_output=True,
                              text=True, timeout=60)
        self.assertIn("Chain " + run.chain[60], done.stdout)


if __name__ == "__main__":
    unittest.main()
