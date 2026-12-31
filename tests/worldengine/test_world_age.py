"""The age on the yearly turn: the years after the founding and the climb to the great ships. Every
world here is made up; no map is read and no model is asked."""
import json
import tempfile
import unittest
from pathlib import Path

from .helpers import ROOT, captured, refusal
from .test_living_hexes import clean
from .test_world_turn import book

from worldengine import age, events, rulings, turn
from worldengine.state import State


def run(world=None, seed=1600, over=None, book=None, years=1000):
    world = world or age.made_up()
    r = turn.Run(State(0, age.lists(world)), age.steps(world), seed, age.numbers(over=over),
                 check=age.checker(world, alone=True))
    r.to(years, book)
    return r


def year_of(r, kind, subject):
    return next((e["year"] for e in r.told() if e["kind"] == kind and e["subject"] == subject), None)


class AgeNumbers(unittest.TestCase):
    def test_the_file_as_shipped_is_the_defaults_and_holds_the_dm_s_rulings(self):
        nums = age.numbers()
        self.assertEqual(nums, age.DEFAULTS)
        self.assertEqual((nums["opening"], nums["window_from"], nums["window_to"], nums["years"]), (500, 860, 900, 1600))
        self.assertIn("PROVISIONAL", json.loads((ROOT / age.FILE).read_text(encoding="utf-8"))["note"])

    def test_the_module_holds_no_decimal_no_clock_and_no_chance_of_its_own(self):
        self.assertEqual(clean(ROOT / "age.py"), [])

    def test_the_switch_ships_on(self):
        self.assertTrue(age.on())
        self.assertFalse(age.on(Path(tempfile.gettempdir()) / "nowhere-at-all"))

    def test_a_bad_file_is_refused_by_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "config").mkdir()
            path = Path(tmp) / age.FILE
            for text, word in (('{"opening": 2000}', "opening must be a year before"), ('{"lead": 0}', "lead must be"),
                               ('{"spread": 1.5}', "spread must be a whole number"), ('{"speed": 3}', "speed is not"),
                               ('{"lead": 5, "lead": 6}', "lead is written twice"), ("[1]", "one { ... }"),
                               ('{"window_from": 400}', "the window"), ("{", "cannot be read"),
                               ('{"want_yard": 700}', "must come in that order")):
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError) as e:
                    age.numbers(Path(tmp))
                self.assertIn(word, str(e.exception), text)
                self.assertTrue(str(e.exception).startswith("world_age.json: "))
            path.write_text('{"note": "x", "lead": 700}', encoding="utf-8")
            self.assertEqual(age.numbers(Path(tmp))["lead"], 700)

    def test_a_bad_world_is_refused_in_plain_words(self):
        good = age.made_up()
        for change, word in (({"realms": ["Amber", "Amber"]}, "different names"), ({"realms": ["Realm 1"]}, "no number"),
                             ({"people": [1]}, "for each of the 8 realms"), ({"rivers": [(0, 0)]}, "two different"),
                             ({"people": [10 ** 7] * 8}, "more people than it has room"), ({"leaders": [9]}, "a leader"),
                             ({"routes": [{"name": "Run", "reach": [44]}]}, "a Waste route needs"),
                             ({"routes": [{"name": "Run", "reach": [0]}] * 2}, "share a name")):
            refusal(self, ValueError, lambda: age.check({**good, **change}), word)


class AgeLadder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = run()
        cls.world = age.made_up()

    def test_nothing_at_all_happens_in_the_five_hundred_years_alone(self):
        r = run(years=499)
        self.assertEqual(r.told(), [])
        self.assertEqual((sum(r.state.lists["contact"]), set(r.state.lists["rung"]), set(r.state.lists["met"])),
                         (0, {0}, {-1}))
        self.assertTrue(all(now > was for now, was in zip(r.state.lists["people"], self.world["people"])))

    def test_the_chain_comes_in_order_and_the_leaders_come_first(self):
        got = age.firsts(self.base.told())
        years = [got[k][0] for k in ("delvers", "colonial", "refining", "yard", "crossing")]
        self.assertEqual(years, sorted(years))
        self.assertTrue(all(got[k][1] in ("Amber", "Birch", "Cedar") for k in ("delvers", "colonial", "refining", "yard")))
        self.assertLess(max(year_of(self.base, "colonial", n) for n in ("Amber", "Birch", "Cedar")),
                        min(year_of(self.base, "colonial", n) for n in ("Dune", "Flint", "Gorse", "Heath")))

    def test_on_this_made_up_world_each_link_falls_within_ten_years_of_the_year_proposed(self):
        got, nums = age.firsts(self.base.told()), age.numbers()
        for kind in ("delvers", "colonial", "refining", "yard", "crossing"):
            self.assertLessEqual(abs(got[kind][0] - nums["want_" + kind]), 10, kind)
        self.assertTrue(nums["window_from"] <= got["crossing"][0] <= nums["window_to"])
        self.assertEqual(len(age.report(self.base.told(), nums)), 5)

    def test_no_realm_sifts_or_refines_without_a_ring_route_of_its_own(self):
        holders = {e["other"] for e in self.base.told() if e["kind"] == "route"}
        for kind in ("delvers", "refining", "yard"):
            self.assertLessEqual({e["subject"] for e in self.base.told() if e["kind"] == kind}, holders, kind)
        self.assertEqual(holders, {"Amber", "Birch", "Cedar", "Elm"})
        self.assertIsNone(year_of(self.base, "delvers", "Dune"))
        self.assertIsNotNone(year_of(self.base, "colonial", "Dune"))       # no route, and still a colonial age

    def test_a_realm_with_no_yard_flies_only_once_a_yard_it_can_reach_will_sell(self):
        first_yard = age.firsts(self.base.told())["yard"][0]
        for e in self.base.told():
            if e["kind"] == "fleet":
                self.assertGreaterEqual(e["year"], first_yard + age.numbers()["buy_wait"])
                self.assertTrue(e["causes"][0].startswith("ships bought from "))

    def test_contact_is_by_a_shared_stream_until_someone_flies_and_then_everywhere(self):
        mid = run(years=700).state.lists
        reach = lambda lists, i, j: lists["contact"][i * 8 + j]
        self.assertEqual((reach(mid, 0, 1), reach(mid, 1, 0), reach(mid, 0, 4), reach(mid, 0, 2), reach(mid, 3, 3)),
                         (1, 1, 1, 0, 0))
        end = self.base.state.lists
        self.assertEqual(sum(end["contact"]), 8 * 7)
        self.assertTrue(all(500 <= met < 530 for met in end["met"]))

    def test_sickness_comes_only_in_the_years_after_a_realm_first_meets_another(self):
        ills = [e for e in self.base.told() if e["kind"] == "sickness"]
        self.assertTrue(ills)
        met = dict(zip(self.world["realms"], self.base.state.lists["met"]))
        self.assertTrue(all(met[e["subject"]] <= e["year"] <= met[e["subject"]] + 80 for e in ills))

    def test_no_sentence_holds_a_number_and_the_checker_finds_no_fault(self):
        self.assertEqual(self.base.faults, [])
        self.assertFalse([e["line"] for e in self.base.told() if any(ch.isdigit() for ch in e["line"])])
        self.assertTrue(age.standing(self.base.state, self.world))

    def test_the_same_twice_and_another_seed_another_history(self):
        self.assertEqual(run().chain[1000], self.base.chain[1000])
        self.assertNotEqual(run(seed=1601).chain[1000], self.base.chain[1000])


class AgeRulings(unittest.TestCase):
    def test_a_dropped_yard_waits_and_everything_that_hangs_on_it_waits_too(self):
        plain = run()
        b = book(1600)
        for name in ("Amber", "Birch", "Cedar", "Elm"):
            b.add("drop", 840, "No yard so early.", "2026-12-23", event="yard", subject=name, until=880)
        ruled = run(book=b)
        self.assertEqual(age.firsts(ruled.told())["yard"][0], 881)
        self.assertGreaterEqual(age.firsts(ruled.told())["crossing"][0], 881 + 50)
        self.assertEqual(ruled.chain[839], plain.chain[839])
        self.assertEqual(ruled.faults, [])

    def test_a_pinned_yard_stands_in_its_year_with_the_pin_as_its_cause(self):
        b = book(1600)
        b.add("pin", 820, "A yard already old.", "2026-12-23", event="yard", subject="Cedar",
              line="Cedar raised its first great shipyard.")
        ruled = run(book=b)
        yard = [e for e in ruled.told() if e["kind"] == "yard" and e["subject"] == "Cedar"]
        self.assertEqual([(e["year"], e["causes"]) for e in yard], [(820, ["the DM's pin"])])
        self.assertEqual(ruled.faults, [])

    def test_a_realm_that_loses_its_routes_flies_on_a_generation_and_is_then_grounded(self):
        b = book(1600)
        b.add("pin", 870, "Amber's route is taken in the war.", "2026-12-23", event="route lost",
              subject="Ember Passage", line="The Ember Passage was lost.")
        b.add("drop", 871, "Nobody takes it up again.", "2026-12-23", event="route", subject="Ember Passage", until=1000)
        ruled = run(book=b)
        self.assertEqual(year_of(ruled, "laid up", "Amber"), 870 + 25 + 1)
        self.assertEqual(run(book=b, years=895).state.lists["rung"][0], 5)
        self.assertEqual(ruled.state.lists["rung"][0], 3)
        self.assertEqual(ruled.faults, [])

    def test_a_number_ruling_slows_the_climb_from_its_year_on(self):
        b = book(1600)
        b.add("number", 760, "Refining is harder than that.", "2026-12-23", name="wait_refining", value=300)
        ruled = run(book=b)
        self.assertGreater(age.firsts(ruled.told())["refining"][0], 850)
        self.assertEqual(age.firsts(ruled.told())["colonial"], age.firsts(run().told())["colonial"])


class AgeKept(unittest.TestCase):
    """What the DM keeps or pins is what the world does (R6667, R6669, R6672, R6674)."""

    def ruled(self, *rows, world=None, years=1000):
        b = book(1600)
        for kind, year, event, subject, more in rows:
            more = more if kind == "drop" else {"line": f"{subject} had its way.", **more}
            b.add(kind, year, "The DM's word.", "2026-12-23", event=event, subject=subject, **more)
        return run(world=world, book=b, years=years)

    def test_keeping_any_one_thing_the_engine_offered_leaves_the_history_as_it_was(self):
        r = run()
        chain, told, ills = dict(r.chain), r.told(), 0
        for e in told:
            ills += e["kind"] == "sickness"
            if e["kind"] == "sickness" and ills > 2:     # two of them are enough
                continue
            b = book(1600)
            b.add("keep", e["year"], "Yes.", "2026-12-23", event=e["kind"], subject=e["subject"], other=e["other"],
                  line=e["line"])
            r.to(1000, b)
            self.assertEqual(r.chain, chain, events.name(e))
            self.assertEqual(sorted(events.name(x) for x in r.told()), sorted(events.name(x) for x in told))
            self.assertEqual((r.faults, [n for y in sorted(r.notes) for n in r.notes[y]]), ([], []))
        self.assertLessEqual({"ships", "delvers", "colonial", "refining", "yard", "route", "fleet", "crossing"},
                             {e["kind"] for e in told})

    def test_a_pinned_yard_takes_a_free_route_and_with_none_to_be_had_is_not_grounded_for_losing_one(self):
        got = self.ruled(("pin", 560, "yard", "Cedar", {}), years=620)
        self.assertIn(2, got.state.lists["route"])
        bare = {**age.made_up(), "routes": []}
        for r in (got, self.ruled(("pin", 820, "yard", "Cedar", {}), world=bare, years=900)):
            self.assertEqual((r.state.lists["rung"][2], year_of(r, "laid up", "Cedar"), r.faults), (5, None, []))

    def test_each_thing_the_dm_pins_is_done_in_the_world_and_not_only_told(self):
        at = lambda r, name, i=3: r.state.lists[name][i]
        r = self.ruled(("pin", 700, "fleet", "Dune", {"other": "Elm"}), years=700)
        self.assertEqual((at(r, "seagoing"), r.events[700][-1]["other"], r.events[700][-1]["line"]),
                         (2, "Elm", "Dune had its way."))
        r = self.ruled(("pin", 700, "route", "Glass Run", {"other": "Dune"}), years=700)
        self.assertEqual(at(r, "route", 1), 3)
        r = self.ruled(("pin", 700, "lesser craft", "Dune", {}), years=700)
        self.assertEqual((at(r, "seagoing"), at(r, "lesser")), (1, 1))
        r = self.ruled(("pin", 700, "fleet", "Dune", {}), ("pin", 710, "laid up", "Dune", {}), years=710)
        self.assertEqual(at(r, "seagoing"), 0)
        r = self.ruled(("pin", 940, "laid up", "Dune", {}), years=941)      # a yard will sell to it, but not that year
        self.assertEqual([(e["kind"], e["year"]) for e in r.told() if e["subject"] == "Dune" and e["year"] >= 940],
                         [("laid up", 940), ("fleet", 941)])
        self.assertEqual(at(self.ruled(("pin", 700, "crossing", "the peoples", {}), years=700), "joined_up", 0), 1)
        self.assertLess(at(self.ruled(("pin", 300, "sickness", "Dune", {}), years=300), "people"),
                        at(run(years=300), "people"))
        r = self.ruled(("pin", 700, "route lost", "Glass Run", {"other": "Dune"}),
                       ("pin", 700, "route", "No Such Run", {"other": "Dune"}), years=700)
        self.assertEqual((len(r.notes[700]), at(r, "route", 1)), (2, 1))     # Birch holds it: neither can be done

    def test_a_ruling_on_a_number_is_held_to_the_numbers_own_limits(self):
        for name, value, word in (("wait_sifter", 9, "ruling 1 changes wait_sifter, which is not a number of these"),
                                  ("plague_loss", 1500, "the numbers of the age: plague_loss must be a whole number"),
                                  ("plague_loss", 3000, "from 0 to 900")):
            b = book(1600)
            b.add("number", 520, "Try it.", "2026-12-23", name=name, value=value)
            refusal(self, ValueError, lambda: run(book=b, years=560), word)
        world, was = age.made_up(), State(0, age.lists(age.made_up()))
        bad = State(1, {**was.lists, "people": [-1] * 8})
        self.assertIn("people[0] is -1, outside 0", age.checker(world)(was, bad, [], turn.Rules())[0])
        with self.assertRaises(ValueError) as e:         # a mistake in the world's houses is said, not passed over
            age.joined({**world, **age.peopled(), "houses": [{"name": "Alder", "realm": 99}]})
        self.assertIn("house 1", str(e.exception))

    def test_the_dm_is_shown_what_is_kept_from_a_writer_s_call_how_much_is_left_out_and_every_note(self):
        r = turn.Run(State(0, {"n": [0]}), [turn.Step("say", lambda hand: [hand.offer(
            "seat passes", "a seat", f"House {word} took the seat.", rank=rank, fit=False)
            for word, rank in (("Alder", 2), ("Bryn", 3))])], 1600)
        b = book(1600)
        b.add("pin", 890, "It is so.", "2026-12-23", event="eclipse", subject="the sky", line="The sky went dark.")
        r.to(890, b)
        got = age.offered(r, {"window_from": 890, "window_to": 890})
        self.assertIn("61 small ones in these years are not shown", got[0])
        self.assertIn("  Year 890: House Alder took the seat.", got)
        self.assertTrue(got[-1].startswith("Note: Year 890: eclipse of the sky is pinned and stands"))


class AgeLesser(unittest.TestCase):
    def test_a_realm_with_no_route_and_no_seller_may_find_the_lesser_lift(self):
        world = {"realms": ["Amber", "Birch", "Cedar"], "people": [90000] * 3, "room": [900000] * 3,
                 "rivers": [(0, 1), (1, 2)], "routes": [], "leaders": []}
        r = run(world, over={"lesser_odds": 40}, years=1400)
        found = [e for e in r.told() if e["kind"] == "lesser craft"]
        self.assertTrue(found)
        self.assertEqual(max(r.state.lists["rung"]), 3)                   # nobody refines: there is no route
        self.assertTrue(all(f in (0, 1) for f in r.state.lists["seagoing"]))
        self.assertEqual(r.state.lists["lesser"], [int(f == 1) for f in r.state.lists["seagoing"]])
        self.assertEqual(r.faults, [])
        self.assertFalse([e for e in run(world, over={"lesser_odds": 0}, years=1400).told() if e["kind"] == "lesser craft"])

    def test_houses_and_relations_join_the_age_on_one_turn_and_leave_the_ladder_as_it_was(self):
        world = {**age.made_up(), **age.peopled()}
        all_lists, all_steps, base = age.joined(world)
        self.assertEqual([s.name for s in all_steps], ["people", "ladder", "contact", "houses", "seats", "relations"])
        r = turn.Run(State(0, all_lists), all_steps, 1600, base, check=age.checker(world))
        r.to(1000)
        self.assertEqual(r.faults, [])
        kinds = {e["kind"] for e in r.told()}
        self.assertTrue({"yard", "crossing", "head ends", "seat passes", "war"} <= kinds, sorted(kinds))
        self.assertEqual(age.firsts(r.told()), age.firsts(run().told()))
        first = min(e["year"] for e in r.told() if e["kind"] == "war")
        self.assertGreaterEqual(first, 500)                               # nobody can reach anybody before the opening
        again = turn.Run(State(0, all_lists), all_steps, 1600, base)
        again.to(1000)
        self.assertEqual(again.chain[1000], r.chain[1000])

    def test_the_command_runs_and_says_what_it_is(self):
        code, text, _ = captured(age.main, ["--alone", "--years", "920"])
        self.assertEqual(code, 0)
        for word in ("A made-up world", "PROVISIONAL", "The climb to the great ships:", "the window is 860 to 900",
                     "Faults the yearly checker found: 0"):
            self.assertIn(word, text)
        code, _, err = captured(age.main, ["--alone", "--years", "0"])
        self.assertEqual(code, 2)
        self.assertIn("--years must be 1 or more", err)


if __name__ == "__main__":
    unittest.main()
