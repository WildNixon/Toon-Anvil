"""People hex by hex as a step of the year. SheetLedger: the file, its numbers, its ground, and every head accounted for. SheetYear: people move exactly
as the living map's own step moves them, crossings are counted, and a change of holder is only ever offered. SheetReal:
a real map's people laid out, on a small made-up one. No map is read and no model is asked."""
import unittest

from .helpers import ROOT, TmpCase, captured, fresh_python
from .test_world_turn import book, shipped

from worldengine import land, living, sheet, turn
from worldengine.state import State

GIVEN = {"born": 0, "died": 0, "ill": 0, "fallen": 0, "tilled": 0, "yield": 1000}


def little(rooms=(100, 100, 100, 100), people=(60, 0), wide=4, realms=(0, 1)) -> dict:
    """Two provinces, West and East, two hexes each on one row, held by Amber and by Birch."""
    here = [{"name": name, "realm": r, "people": n, "room": 200, "kind": "open", "coast": False, "zone": 0}
            for name, r, n in zip(("West", "East"), realms, people)]
    return {"realms": ["Amber", "Birch"], "people": [100, 100], "room": [200, 200], "provinces": here,
            "zones": ["a sky"], "borders": [(0, 1, 1, "land")], "days": [0, 4, 4, 0],
            "sheet": {"wide": wide, "tall": 1, "province": [0, 0, 1, 1], "room": list(rooms)}}


def play(world, years, given=None, over=None, rulings=None, seed=7, each=None):
    """A run under the yearly checker. `given` works the lists other modules would write: name: (year, last pop) to a
    list by province."""
    given = given or {}
    names, size = sorted(given), len(world["provinces"])
    world = {**world, "reads": tuple(names)}

    def others(hand):
        for name in names:
            hand.write(name)[:] = given[name](hand.year, hand.last("pop"))
    start = {**land.lists(world), **sheet.lists(world), **{n: [GIVEN[n]] * size for n in names}}
    steps = [*land.steps(world), turn.Step("others", others, last=("pop",), writes=names), *sheet.steps(world)]
    run = turn.Run(State(0, start), steps, seed, sheet.numbers(over=over), check=sheet.checker(world))
    run.to(years, rulings, each=(lambda y: each(run.state.lists)) if each else None)
    return run


def full(world):
    """The same world with every province two thirds full, so that people do move."""
    for p in world["provinces"]:
        p["people"] = p["room"] * 2 // 3
    return world


BUSY = {"born": lambda y, pop: [n * 35 // 1000 for n in pop],
        "died": lambda y, pop: [n * (25 + 7 * (p % 3)) // 1000 for p, n in enumerate(pop)],
        "ill": lambda y, pop: [n // 9 if (y + p) % 40 == 0 else 0 for p, n in enumerate(pop)],
        "fallen": lambda y, pop: [n // 50 if (y + 2 * p) % 31 == 0 else 0 for p, n in enumerate(pop)],
        "yield": lambda y, pop: [600 + (y * 37 + p * 113) % 700 for p in range(len(pop))],
        "tilled": lambda y, pop: [min(500, y + p) for p in range(len(pop))]}


class SheetLedger(TmpCase):
    def test_the_file_is_clean_its_switch_is_on_and_its_numbers_are_explained(self):
        shipped(self, sheet, mark=":")

    def test_bad_numbers_are_refused_by_name(self):
        for over, word in (({"sheet_rate": 1001}, "world_sheet.json: sheet_rate must be a whole number from 0 to 1000"),
                           ({"sheet_most": 499}, "sheet_most must be a whole number from 500"),
                           ({"sheet_every": 0}, "sheet_every must be"), ({"sheet_years": 2.5}, "sheet_years must be"),
                           ({"rate": 3}, "rate is not a number this file has"),
                           ({"sheet_rate": 1000}, "sheet_rate, sheet_top and sheet_press are too high together")):
            with self.assertRaises(ValueError) as e:
                sheet.numbers(over=over)
            self.assertSays(str(e.exception), word, never=("\n",))

    def test_a_ruling_that_would_never_settle_is_refused_in_plain_words(self):
        rulings = book()
        rulings.add("number", 5, "a trial", "2026-12-24", name="sheet_top", value=4000)
        rulings.add("number", 5, "a trial", "2026-12-24", name="sheet_rate", value=1000)
        with self.assertRaisesRegex(ValueError, "^a ruling on the numbers of the sheet: .*too high together"):
            play(little(), 6, rulings=rulings)

    def test_a_bad_sheet_is_refused(self):
        for changes, word in ((None, "a sheet needs wide and tall"), ({"wide": 0}, "a sheet needs wide and tall"),
                              ({"room": [1, 2, 3]}, "the sheet's room must be one whole number"),
                              ({"province": [0, 0, 1, 2]}, "the sheet's province must be"),
                              ({"room": [100, 100, 0, 0]}, "East has no hex of the sheet that feeds anybody")):
            world = little()
            world["sheet"] = {**world["sheet"], **changes} if changes else None
            with self.assertRaisesRegex(ValueError, word):
                sheet.steps(world)

    def test_only_land_with_room_is_kept_and_neighbours_are_the_sheet_s_own(self):
        g = sheet.ground(sheet.made_up())
        self.assertEqual((len(g["hexes"]), [len(own) for own in g["inside"]]), (96, [4] * 24))
        world = little(rooms=(100, 0, 100, 100))
        g = sheet.ground(world)
        self.assertEqual((g["hexes"], g["of"], g["near"]), ([0, 2, 3], [0, 1, 1], [(), (2,), (1,)]))

    def test_the_first_people_are_the_provinces_dealt_by_room_and_all_the_holder_s(self):
        got = sheet.lists(little(rooms=(300, 100, 100, 100), people=(61, 0)))
        self.assertEqual(got["hex_people"], [46, 0, 15, 0, 0, 0, 0, 0])
        self.assertEqual((got["pop"], got["hex_holder"]), ([61, 0], [0, 0, -1, -1]))

    def test_births_and_deaths_by_hand(self):
        still = {"sheet_rate": 0}
        run = play(little(rooms=(300, 100, 100, 100), people=(60, 8)), 1, over=still, given={
            "born": lambda y, pop: [10, 0], "died": lambda y, pop: [2, 1], "ill": lambda y, pop: [3, 0],
            "fallen": lambda y, pop: [0, 2]})
        got = run.state.lists                            # 45 and 15 gain 5: 3.75 and 1.25; 4 and 4 lose 3
        self.assertEqual((got["hex_people"], got["pop"]), ([49, 0, 16, 0, 0, 2, 0, 3], [65, 5]))
        self.assertEqual(run.faults, [])

    def test_the_born_of_an_empty_province_are_its_holder_s(self):
        run = play(little(rooms=(100, 100, 300, 100)), 1, over={"sheet_rate": 0}, given={"born": lambda y, pop: [0, 8]})
        self.assertEqual((run.state.lists["hex_people"][4:], run.faults), ([0, 6, 0, 2], []))

    def test_more_dead_than_living_empties_a_province_and_the_checker_says_so(self):
        run = play(little(), 1, given={"died": lambda y, pop: [70, 0]})
        self.assertEqual(run.state.lists["pop"], [0, 0])
        self.assertEqual(run.faults,
                         [(1, "Year 1: West should have -10 people, is said to have 0, and its hexes hold 0.")])

    def test_three_hundred_busy_years_lose_nobody_and_break_no_bound(self):
        crossed = []
        run = play(full(sheet.made_up()), 300, BUSY, each=lambda got: crossed.append(sum(got["left"])))
        self.assertEqual(run.faults, [])
        self.assertGreater(sum(crossed), 1000)
        self.assertTrue(all(n == 0 for y, n in enumerate(crossed, 1) if y % 5))      # they move once in five years

    def test_a_planted_fault_is_caught(self):
        world = full(sheet.made_up())
        run = play(world, 5)
        after = run.state.copy()
        after.lists["hex_people"][0] += 1
        self.assertIn("Amber seat should have", sheet.ledger(world, run.state, after)[0])
        after = run.state.copy()
        after.lists["left"] = [1] + [0] * 23
        self.assertIn("left a province and 0 arrived", sheet.ledger(world, after, after)[-1])


class SheetYear(unittest.TestCase):
    def test_people_move_and_hold_exactly_as_the_living_map_s_own_step_has_it(self):
        world = full(sheet.made_up())
        g, count = sheet.ground(world), 8
        for press in (0, 1000):
            over = {"sheet_every": 1, "sheet_press": press}
            start = sheet.lists(world)
            rows = lambda name, got: [got[name][r::count] for r in range(count)]
            state = {"format": 1, "step": 0, "realms": world["realms"], "people": rows("hex_people", start),
                     "carry": rows("hex_carry", start), "holder": start["hex_holder"], "rival": start["hex_rival"],
                     "lead": start["hex_led"], "offered": start["hex_offered"]}
            rules, seen = {**living.DEFAULTS, "press": press}, []
            crop = lambda y, pop: [500 + (y * 37 + 101 * p) % 900 for p in range(24)]
            play(world, 40, {"yield": crop}, over, each=lambda got: seen.append({k: list(got[k]) for k in sorted(got)}))
            for y, got in enumerate(seen, 1):
                room = [feeds * crop(y, ())[p] // 1000 for feeds, p in zip(g["room"], g["of"])]
                before = state
                state, _ = living.step(state, {"near": g["near"], "room": room, "ease": [1000] * 96}, rules)
                self.assertEqual(state["people"], rows("hex_people", got), (press, y))
                self.assertEqual(state["carry"], rows("hex_carry", got), (press, y))
                self.assertEqual((state["holder"], state["rival"], state["lead"], state["offered"]),
                                 tuple(got[k] for k in sheet.HELD), (press, y))
                for p, own in enumerate(g["inside"]):    # and the crossings are the province's own gain
                    gain = sum(state["people"][r][h] - before["people"][r][h] for r in range(count) for h in own)
                    self.assertEqual(gain, got["arrived"][p] - got["left"][p])
            self.assertNotEqual(seen[0]["hex_people"], seen[-1]["hex_people"])

    def test_the_crossings_by_hand(self):
        run = play(little(people=(200, 0)), 1, over={"sheet_every": 1, "sheet_rate": 1000, "sheet_top": 1000})
        got = run.state.lists                            # only hex 1 has an empty neighbour: a sixth goes
        self.assertEqual((got["hex_people"][::2], got["left"], got["arrived"]), ([100, 84, 16, 0], [16, 0], [0, 16]))

    def test_a_good_harvest_and_new_fields_draw_people(self):
        world, last = little(people=(80, 80), realms=(0, 0)), {}
        for name, good in (("yield", [500, 1500]), ("tilled", [0, 500])):
            last[name] = play(world, 100, {name: lambda y, pop, good=good: good}).state.lists["pop"]
            self.assertGreater(last[name][1], last[name][0])
        self.assertEqual(play(world, 100).state.lists["pop"], [80, 80])

    def outnumbered(self, rulings=None, years=60, **more):
        """Amber's people fill the West; the East is Birch's, and most of its few people die of a sickness."""
        gone = more.pop("gone", lambda y, pop: [0, pop[1] * 9 // 10 if y == 1 else 0])
        return play(little(people=(200, 40)), years, {"ill": gone}, {"sheet_every": 2, "sheet_years": 20}, rulings)

    def test_a_change_of_holder_is_offered_once_and_nothing_changes_hands(self):
        run = self.outnumbered()
        told = run.told()
        self.assertEqual([(e["kind"], e["subject"], e["other"], e["rank"]) for e in told],
                         [("taking", "East", "Amber", 2)])
        self.assertEqual(told[0]["line"],
                         "Most of the people of East had long been of Amber, though Birch held it.")
        self.assertEqual((run.state.lists["holder"], run.state.lists["sheet_who"]), ([0, 1], [-1, 0]))
        self.assertGreaterEqual(told[0]["year"], 20)
        self.assertEqual(run.faults, [])

    def test_the_offer_comes_again_only_when_its_cause_has_cleared_and_come_back(self):
        def gone(y, pop):                                # everybody in the East dies in a year when none move
            return [0, pop[1] if y == 71 else pop[1] * 9 // 10 if y == 1 else 0]
        years = [e["year"] for e in self.outnumbered(years=140, gone=gone).told()]
        self.assertEqual(len(years), 2)
        self.assertGreaterEqual(years[1], 90)

    def test_a_keep_changes_the_holder_and_a_drop_holds(self):
        first = self.outnumbered().told()[0]
        keep = book()
        keep.add("keep", first["year"], "it suits", "2026-12-24", event="taking", subject="East", other="Amber",
                 line=first["line"])
        run = self.outnumbered(keep)
        self.assertEqual((run.state.lists["holder"], len(run.told()), run.faults), ([0, 0], 1, []))
        drop = book()
        drop.add("drop", 1, "not yet", "2026-12-24", event="taking", subject="East", until=50)
        self.assertEqual([e["year"] for e in self.outnumbered(drop).told()], [51])

    def test_the_same_twice_in_any_process(self):
        code = ("import tests.worldengine.test_world_sheet as t; "
                "print(t.play(t.full(t.sheet.made_up()), 60, t.BUSY).chain[60])")
        here = play(full(sheet.made_up()), 60, BUSY).chain[60]
        self.assertEqual([fresh_python(self, code, "", seed).strip() for seed in (1, 2)], [here, here])

    def test_the_command_says_what_it_did_and_refuses_in_one_line(self):
        code, out, err = captured(sheet.main, ["--years", "20"])
        self.assertEqual((code, err), (0, ""))
        for word in ("Free: no model is called", "world_sheet is on", "People at the start 90,000, at the end 90,000",
                     "found 0 faults"):
            self.assertIn(word, out)
        self.assertEqual(captured(sheet.main, ["--years", "0"]), (1, "", "--years must be from 1 to 5000\n"))




if __name__ == "__main__":
    unittest.main()
