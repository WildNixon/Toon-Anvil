"""A year's choice (blocks N0, N1, Y15 and H4 choices.py): what a realm does with its plenty, and why. Every
world here is made up in the test: no map is read, no model is asked, and nothing is written outside a
scratch folder."""
import json
import unittest
from unittest import mock

from .helpers import ROOT, TmpCase, captured, fresh_python
from .test_living_hexes import clean
from .test_world_turn import bad_numbers, book, refused, ships_on

from worldengine import chance, choices, history, land, turn
from worldengine.state import State

N = choices.DEFAULTS
T = choices.THINGS


def feeder(world, year):
    """A step that writes lists other parts would write: `year(hand, lists)` sets them each year."""
    names = tuple(n for n in ("pop", "store", "war_now", "rung", "seat_holder") if n in world["reads"])
    return turn.Step("feeder", lambda hand: year(hand.year, {n: hand.write(n) for n in names}), writes=names)


def play(world, years, over=None, seed=7, book=None, given=None, year=None, each=None):
    """A run of a made-up world under the yearly checker. `given` are the starting lists of other parts."""
    edges = {**land.bounds(world), **choices.bounds(world)}
    steps = land.steps(world) + choices.steps(world) + ([feeder(world, year)] if year else [])
    run = turn.Run(State(0, {**land.lists(world), **choices.lists(world), **(given or {})}), steps, seed,
                   choices.numbers(over=over), check=lambda *a: turn.judge(*a, bounds=edges))
    run.to(years, book, each=(lambda y: each(y, run.state.lists)) if each else None)
    return run


def world(reads=(), **more):
    return {**choices.made_up(), "reads": ("holder", *reads), **more}


def grown(w):
    """The people and a full larder by province, as the granary would hold them."""
    return {"pop": [p["people"] for p in w["provinces"]], "store": [p["people"] for p in w["provinces"]]}


class ChoicesScore(TmpCase):
    def test_the_file_is_clean_and_its_switch_ships_on(self):
        self.assertEqual(clean(ROOT / "choices.py"), [])
        ships_on(self, lambda root=ROOT: turn.on(root, "world_choices"), "world_choices")

    def test_the_numbers_as_shipped_are_the_defaults_and_each_is_explained(self):
        self.assertEqual(choices.numbers(), N)
        self.assertEqual(choices.numbers(self.tmp), N)
        self.assertEqual(sorted(choices.LIMITS), sorted(N))
        got = json.loads((ROOT / choices.FILE).read_text(encoding="utf-8"))
        note = got["note"]
        self.assertEqual(list(got)[0], "note")
        self.assertIn("PROVISIONAL", note)
        for key in N:
            if key.startswith("choice_w_"):
                self.assertTrue(key.split("_")[2] in note and key.split("_")[3] in note, key)
            elif not key.startswith("choice_cost_") and not key[-1].isdigit():
                self.assertIn(key + ":", note)
        for said in ("w_THING_READING", "cost_THING", "rise_0 to", "fall_0 to", "hump_0 to"):
            self.assertIn("choice_" + said, note)

    def test_bad_numbers_are_refused_by_name(self):
        bad_numbers(self, choices, (
                ('{"choice_keep": 1, "choice_keep": 2}', "world_choices.json: choice_keep is written twice"),
                ('{"choice_luck": 1}', "choice_luck is not a number this file has"),
                ('{"choice_share": 1.5}', "choice_share must be a whole number from 0 to 1000"),
                ('{"choice_w_walls_threat": 7}', "choice_w_walls_threat must be a whole number from 0 to 6"),
                ('{"choice_w_walls_threat": 4}', "the weights of walls sum to 7 and those of fields to 6"),
                ('{"choice_rise_0": 5}', "a reading at nothing is the veto"),
                ('{"choice_rise_1": 900}', "choice_rise_0 to choice_rise_4 must only rise"),
                ('{"choice_fall_4": 900}', "choice_fall_0 to choice_fall_4 must only fall"),
                ('{"choice_cost_walls": 0}', "choice_cost_walls must be a whole number from 1")))

    def test_leanings_bents_and_larders_are_refused_by_name(self):
        for word, more in (("leanings are given by realm", {"leanings": {"Nowhere": {}}}),
                           ("the leaning of Amber to walls", {"leanings": {"Amber": {"walls": 6}}}),
                           ("the leaning of Amber to song", {"leanings": {"Amber": {"song": 1}}}),
                           ("a bent is given by house", {"bents": {"Alder": "walls"}}),
                           ("a larder is one whole number a realm", {"larder": [5]})):
            refused(self, word, lambda: choices.lists(world(**more)))
            refused(self, word, lambda: choices.steps(world(**more)))

    def test_a_curve_by_hand(self):
        rise = choices.POINTS["rise"]
        self.assertEqual([choices.curve(r, rise) for r in (0, 125, 250, 600, 1000)], [0, 150, 300, 650, 1000])
        self.assertEqual(choices.curve(900, choices.POINTS["fall"]), 400 - 250 * 150 // 250)

    def test_a_score_by_hand(self):
        """Walls: danger to the third power, what is left to the second, food in hand to the first."""
        readings = {"food": 1, "crowd": 2, "threat": 1000, "far": 3, "undone": 500, "hands": 250}
        got = choices.factors("walls", readings, 2, N)
        self.assertEqual(got, [("food", 1), ("crowd", 1), ("threat", 1000 ** 3), ("far", 1), ("undone", 550 ** 2),
                               ("hands", 300), ("leaning", 2)])
        self.assertEqual(choices.score(got), 10 * 1000 ** 3 * 550 ** 2 * 300 * 2)
        self.assertEqual(choices.score(got, True) * 10, choices.score(got) * 11)

    def test_one_reading_at_nothing_is_a_veto_no_bent_and_no_leaning_lifts(self):
        table = {"walls": [("threat", 0), ("hands", 1000), ("leaning", 5)], "roads": [("threat", 1), ("hands", 1),
                                                                                    ("leaning", 1)]}
        self.assertEqual(choices.ranked(table, "walls"), ["roads"])

    def test_ties_go_by_the_order_of_the_list_and_a_bent_turns_a_near_one(self):
        table = {t: [("hands", v)] for t, v in (("walls", 100), ("fields", 100), ("store", 109))}
        self.assertEqual(choices.ranked(table), ["store", "fields", "walls"])
        self.assertEqual(choices.ranked(table, "walls"), ["walls", "store", "fields"])
        table["store"] = [("hands", 111)]                # a tenth and no more
        self.assertEqual(choices.ranked(table, "walls")[0], "store")

    def test_with_nothing_in_hand_nothing_is_allowed_whatever_the_weights(self):
        place = {"food": 1000, "crowd": 1000, "threat": 1000, "far": 1000, "undone": {}, "need": 1000, "yard": True}
        self.assertEqual(choices.weigh({**place, "budget": 0}, [5] * 8, N), {})
        self.assertEqual(sorted(choices.weigh({**place, "budget": 25}, [1] * 8, N)),
                         ["fields", "roads", "settle", "soldiers", "store"])         # what it can pay for, at 20 to 25
        self.assertNotIn("yard", choices.weigh({**place, "budget": 900, "yard": False}, [1] * 8, N))


class ChoicesYear(unittest.TestCase):
    def test_a_year_by_hand(self):
        """Amber: 810,000 people with 700 thousandths of a year's food each. Spare 450 of them, a fifth spent: 72,900.
        A lot of fields costs 16,200, so with nothing else wanted one is broken, in the fullest province."""
        w = world(leanings={"Amber": {t: 0 for t in T if t != "fields"}})
        run = play(w, 1)
        self.assertEqual(run.state.lists["chosen"][0], T.index("fields"))
        self.assertEqual(run.state.lists["tilled"][:3], [20, 0, 0])
        self.assertEqual((run.state.lists["called"][0], run.state.lists["walls"][:3]), (0, [0, 0, 0]))

    def test_the_plenty_is_spent_down_the_order_until_it_is_gone(self):
        """Dune at war, 180,000 people with a year's food: 27,000 to spend. Walls 5,400, soldiers 1,800, and so on; a
        store takes what is left, so what stands below it is not done."""
        only = lambda *t: {"Dune": {x: int(x in t) for x in T}}
        lists = play(world(leanings=only("walls", "soldiers", "roads")), 1).state.lists
        self.assertEqual((lists["walls"][9:12], lists["called"][3], lists["choice_works"][9]), ([1, 0, 0], 720, 60))
        lean = world(leanings={"Dune": {**only("walls", "store")["Dune"], "store": 5}}, larder=[400] * 8)
        lists = play(lean, 1).state.lists
        self.assertEqual((lists["chosen"][3], sum(lists["walls"][9:12])), (T.index("store"), 0))

    def test_with_the_granary_at_nothing_nobody_does_anything_in_a_thousand_made_up_years(self):
        """Stores drawn afresh each year, a third of them empty, wars as they fall, leanings and bents on."""
        w = world(("pop", "store", "war_now", "rung"), bents={"Alder": "soldiers", "Bryn": "academy"},
                  houses=[{"name": "Alder"}, {"name": "Bryn"}], leanings={"Amber": {"soldiers": 5, "academy": 5}},
                  seats=[{"realm": 0, "holder": "Alder"}, {"realm": 1, "holder": "Bryn"}])
        people, bare, seen = grown(w)["pop"], [], {"idle": 0, "busy": 0}

        def year(y, lists):
            for r in range(8):
                part = max(0, chance.pick(3, "store", y, r, of=1500) - 500)
                lists["store"][3 * r:3 * r + 3] = [m * part // 1000 for m in people[3 * r:3 * r + 3]]
            for i in range(7):
                lists["war_now"][4 * (8 * i + i + 1)] = chance.pick(3, "war", y, i, of=2)
        before = {}

        def each(y, lists):
            for r in range(8):
                mine = range(3 * r, 3 * r + 3)
                if r in bare:
                    seen["idle"] += 1
                    self.assertEqual((lists["chosen"][r], lists["called"][r]), (-1, 0))
                    self.assertTrue(all(lists[k][p] <= before[k][p] for k in ("walls", "tilled") for p in mine))
                    self.assertTrue(all(lists["choice_works"][p] <= before["choice_works"][p] for p in mine))
                else:
                    seen["busy"] += lists["chosen"][r] >= 0
            bare[:] = [r for r in range(8) if not any(lists["store"][3 * r:3 * r + 3])]
            before.update({k: list(lists[k]) for k in ("walls", "tilled", "choice_works")})
        run = play(w, 1000, year=year, each=each, given={**grown(w), "war_now": [0] * 256, "rung": [5] * 8})
        self.assertEqual(run.faults, [])
        self.assertGreater(min(seen.values()), 1000)

    def test_leanings_and_bents_tell_over_a_hundred_years_and_the_same_ones_end_alike(self):
        ends = lambda **more: play(world(**more), 100).state.lists
        plain = ends()
        self.assertEqual(plain, ends(leanings={"Birch": {t: 1 for t in T}}, bents={}))
        walls = ends(leanings={"Birch": {"walls": 5, "academy": 0}})
        self.assertGreater(sum(walls["walls"][3:6]) + 100 * (walls["chosen"][1] != plain["chosen"][1]),
                           sum(plain["walls"][3:6]))
        houses = {"houses": [{"name": "Alder"}], "seats": [{"realm": 2, "holder": "Alder"}]}
        bent = {thing: ends(**houses, bents={"Alder": thing}) for thing in ("fields", "academy")}
        self.assertNotEqual(bent["fields"], bent["academy"])
        self.assertEqual(plain, ends(**houses, bents={}))

    def test_the_bent_is_that_of_the_house_that_holds_the_seat_now(self):
        w = world(("seat_holder",), houses=[{"name": "Alder"}, {"name": "Bryn"}], bents={"Bryn": "fields"},
                  seats=[{"realm": 2, "holder": "Alder"}])
        marks = [play(w, 100, given={"seat_holder": [at]}).state.lists for at in (0, 1, -1)]
        for lists in marks:
            del lists["seat_holder"]
        self.assertEqual(marks[0], marks[2])
        self.assertNotEqual(marks[0], marks[1])

    def test_without_care_walls_fall_and_fields_go_back_slowly(self):
        w = world(leanings={r: {t: 0 for t in T} for r in choices.made_up()["realms"]})
        begun = {"walls": [5] * 24, "tilled": [500] * 24, "called": [1000] * 8, "choice_works": [1000] * 24}
        after = play(w, 40, given=begun).state.lists
        self.assertEqual(after["walls"], [4] * 24)
        self.assertTrue(all(300 < v < 400 for v in after["tilled"]), after["tilled"])
        self.assertLess(max(after["called"]), 100)
        after = play(w, 900, given=begun).state.lists
        self.assertEqual({sum(after[k]) for k in begun}, {0})

    def test_war_calls_soldiers_up_to_the_most_and_peace_sends_them_home(self):
        w = world(("war_now",), leanings={"Dune": {t: int(t == "soldiers") for t in T}})
        war = [0] * 256
        war[4 * (2 * 8 + 3)] = 99
        most = 180000 * N["choice_most"] // 1000
        got = []
        play(w, 20, given={"war_now": war}, each=lambda y, lists: got.append(lists["called"][3]))
        self.assertEqual(got[0], 720)
        self.assertTrue(all(a <= b <= most for a, b in zip(got, got[1:]) if b < 9 * most // 10), got)
        self.assertGreaterEqual(max(got), most * 9 // 10)

    def test_the_fallen_do_not_serve_again(self):
        w = world(("fallen",), leanings={r: {t: 0 for t in T} for r in choices.made_up()["realms"]})
        got = [play(w, 1, given={"called": [1000] * 8, "fallen": [dead] * 24}).state.lists["called"][0]
               for dead in (0, 100, 9000)]
        self.assertEqual(got, [900, 630, 0])

    def test_a_province_no_road_reaches_is_the_farthest_there_is(self):
        w, seen = world(), []
        for a, b in ((0, 1), (0, 2)):
            w["days"][24 * a + b] = w["days"][24 * b + a] = land.FAR
        real = choices.weigh
        with mock.patch.object(choices, "weigh", lambda place, *a: seen.append(place["far"]) or real(place, *a)):
            play(w, 1)
        self.assertEqual(seen[0], 1000)

    def test_a_realm_does_not_turn_about_every_year(self):
        """With food, weather and people that move: each realm turns less than once in twelve years."""
        parts = ["weather", "choices", "granary"]
        run = history.begin(history.made_up(parts), parts, 7)
        run.to(400)
        self.assertLess(sum(e["kind"] == "choice" for e in run.told()), 400 * 8 // 12)

    def test_a_yard_waits_for_its_craft(self):
        w = world(("rung",), leanings={"Dune": {t: int(t == "yard") for t in T}})
        self.assertEqual([play(w, 1, given={"rung": [rung] * 8}).state.lists["chosen"][3] for rung in (3, 4)],
                         [-1, T.index("yard")])

    def test_a_province_that_changes_hands_is_its_new_holders_to_care_for(self):
        law = book()
        law.add("pin", 2, "a test", "2026-12-24", event=land.TAKING, subject="Amber edge", other="Birch",
                line="Birch took the edge of Amber.")
        run = play(world(), 60, book=law)
        self.assertEqual(run.faults, [])
        self.assertEqual(run.state.lists["holder"][2], 1)

    def test_a_pin_is_done_though_nothing_is_in_store_and_a_drop_keeps_the_old_way(self):
        law = book()
        for year, other, line in ((5, "walls", "Elm walled its seat."), (6, "song", "Elm sang.")):
            law.add("pin", year, "a test", "2026-12-24", event="choice", subject="Elm", other=other, line=line)
        run = play(world(), 6, book=law)                 # Elm has nothing to spare in any year
        told = [e for e in run.told() if e["subject"] == "Elm"]
        self.assertEqual([(e["year"], e["line"], e["rank"]) for e in told], [(5, "Elm walled its seat.", 1),
                                                                             (6, "Elm sang.", 1)])
        self.assertEqual((sum(run.state.lists["walls"][12:15]), len(run.notes[5]), len(run.notes[6])), (1, 0, 1))
        self.assertEqual(run.faults, [])
        free = play(world(), 60)
        turns = [e for e in free.told() if e["subject"] == "Cedar"]
        self.assertGreater(len(turns), 1)
        law = book()
        law.add("drop", turns[1]["year"], "a test", "2026-12-24", event="choice", subject="Cedar", until=60)
        held = play(world(), 60, book=law)
        self.assertEqual(held.faults, [])
        self.assertEqual(T[held.state.lists["chosen"][2]], turns[0]["other"])

    def test_a_ruling_on_a_number_is_checked_when_it_comes_into_force(self):
        law = book()
        law.add("number", 3, "a test", "2026-12-24", name="choice_w_walls_threat", value=5)
        refused(self, "a ruling on the numbers of a year's choice: the weights of walls",
                lambda: play(world(), 5, book=law))

    def test_three_hundred_years_are_sound_and_the_same_twice_in_any_process(self):
        run = play(world(), 300)
        self.assertEqual(run.faults, [])
        self.assertLess(len(run.told()), 300)
        code = ("import sys; from worldengine import choices as c, land, turn; from worldengine.state import State; "
                "w = c.made_up(); r = turn.Run(State(0, {**land.lists(w), **c.lists(w)}), land.steps(w) + c.steps(w), "
                "7, c.numbers()); r.to(300); print(r.chain[300])")
        self.assertEqual({fresh_python(self, code, "", seed) for seed in (1, 2)}, {run.chain[300]})

    def test_the_checker_catches_a_planted_fault(self):
        w = world()
        bad = play(w, 1, given={"walls": [9] * 24})
        self.assertTrue(any("walls[" in line for _y, line in bad.faults), bad.faults)

    def test_the_command_says_what_each_chose_and_why(self):
        code, out, _ = captured(choices.main, [])
        self.assertEqual(code, 0)
        self.assertIn("Elm had nothing to spare.", out)
        self.assertIn("Amber broke new fields: what decided it was how many the land must feed.", out)
        self.assertEqual(captured(choices.main, ["--years", "0"])[0], 2)


class ChoicesReasons(unittest.TestCase):
    """Hand-worked cases of three things, each with three readings."""

    def case(self, *rows):
        names = ("food", "threat", "hands")
        return {t: list(zip(names, values)) for t, values in rows}

    def why(self, table, done=None, bent=""):
        order = choices.ranked(table, bent)
        return choices.reasons(table, order, done or order[:1], bent)

    def test_the_reading_that_turns_the_order_is_the_reason(self):
        """Walls 5 x 9 x 5 = 225, fields 6 x 4 x 6 = 144, store 1. Only with the other's danger (5 x 4 x 5 = 100) do
        walls fall behind."""
        got = self.why(self.case(("walls", (5, 9, 5)), ("fields", (6, 4, 6)), ("store", (1, 1, 1))))
        self.assertEqual(got, {"passed": ["walls", "fields", "store"], "done": ["walls"], "over": "fields",
                               "causes": [choices.WHY["threat"]]})

    def test_it_is_weighed_against_the_best_not_done_and_the_weightiest_reason_comes_first(self):
        """Walls 6 x 9 x 1 = 54 over store 3 x 3 x 5 = 45, fields done too: food 3 x 9 = 27, danger 6 x 3 = 18."""
        table = self.case(("walls", (6, 9, 1)), ("fields", (5, 5, 2)), ("store", (3, 3, 5)))
        got = self.why(table, ["walls", "fields"])
        self.assertEqual((got["over"], got["causes"]), ("store", [choices.WHY["threat"], choices.WHY["food"]]))

    def test_when_nothing_turns_it_the_words_are_true(self):
        better = self.case(("walls", (9, 9, 9)), ("fields", (8, 8, 8)))              # 648 is still over 512
        self.assertEqual(self.why(better)["causes"], [choices.ALL])
        mixed = self.case(("walls", (9, 9, 5)), ("fields", (6, 6, 6)))               # 270 over 216, one reading worse
        self.assertEqual(self.why(mixed)["causes"], [choices.TOGETHER])
        self.assertEqual(self.why(better, ["walls", "fields"])["causes"], [choices.SPARE])
        self.assertEqual(self.why(self.case(("walls", (1, 1, 1))))["causes"], [choices.ONLY])

    def test_a_bent_is_named_when_taking_it_away_turns_the_order(self):
        near = self.case(("fields", (10, 10, 10)), ("roads", (10, 10, 9)), ("walls", (10, 10, 9)))
        near["roads"][2] = ("hands", 95)
        near["fields"][2] = ("hands", 100)
        got = self.why(near, bent="roads")
        self.assertEqual((got["passed"][0], got["causes"][0]), ("roads", choices.BENT))
        self.assertNotIn(choices.BENT, self.why(near, bent="fields")["causes"])

    def test_no_reason_told_holds_a_number_and_each_names_its_cause(self):
        for thing in T:
            for cause in (*choices.WHY.values(), choices.BENT, choices.ALL, choices.TOGETHER, choices.SPARE,
                          choices.ONLY):
                line = choices.told("Amber", thing, [cause])
                self.assertFalse(any(ch.isdigit() for ch in line))
                self.assertIn(cause, line)
        run = play(world(), 200)
        self.assertGreater(len(run.told()), 8)
        for e in run.told():
            self.assertEqual((e["kind"], e["rank"]), ("choice", 3))
            self.assertIn(e["other"], T)
            self.assertIn(e["causes"][0], e["line"])


if __name__ == "__main__":
    unittest.main()
