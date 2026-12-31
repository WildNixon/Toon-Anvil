"""Sickness that travels: the same
seed takes the same path, a cut way stops it, and those who had it are spared for a time. Every world here is made up in
the test: no map is read, and no model is asked."""

from .helpers import ROOT, TmpCase, captured
from .test_world_trade import world
from .test_world_turn import bad_numbers, book, shipped

from worldengine import land, sickness, turn
from worldengine.state import State

QUIET = {"sick_start": 0, "sick_crowded": 0, "sick_hungry": 0, "sick_siege": 0, "sick_met": 0}
SURE = {**QUIET, "sick_catch": 1000, "sick_far": 0}         # none starts by itself, and it always passes to a neighbour


def play(w, years, over=None, given=None, rulings=None, each=None, seed=7, start=None):
    """A run under the yearly checker. `given` holds the lists other modules would write; they stand still here."""
    given = given or {}
    w = {**w, "reads": tuple(sorted(given))}
    edges = sickness.bounds(w)
    run = turn.Run(State(0, {**sickness.lists(w), **given, **(start or {})}), sickness.steps(w), seed,
                   sickness.numbers(over=over),
                   check=lambda a, b, out, rules: turn.judge(a, b, out, rules, bounds=edges))
    run.to(years, rulings, each=(lambda y: each(y, run)) if each else None)
    return run


def told(run):
    return [(e["year"], e["subject"], e["other"]) for e in run.told()]


def pinned(place="Ash", year=1, more=()):
    b = book()
    b.add("pin", year, "The DM says so.", "2026-12-24", event="sickness", subject=place, line="The sickness began.")
    for kind, at, words in more:
        b.add(kind, at, "So ruled.", "2026-12-24", **words)
    return b


class SicknessYear(TmpCase):
    def test_the_file_the_switch_and_the_numbers(self):
        shipped(self, sickness, exact=True)
        bad_numbers(self, sickness, (
                ('{"sick_far": 2, "sick_far": 3}', "world_sickness.json: sick_far is written twice"),
                ('{"cure": 1}', "world_sickness.json: cure is not a number this file has"),
                ('{"sick_years": 0}', "world_sickness.json: sick_years must be a whole number from 1 to 20"),
                ('{"sick_light": 90}', "sick_light and sick_great are parts of a hundred"),
                ('{"sick_loss_light": 31}', "must come in that order")))

    def test_a_sickness_stands_its_years_takes_its_share_and_then_spares(self):
        seen = {}
        run = play(world([1000]), 60, SURE, rulings=pinned(), each=lambda y, r: seen.update(
            {y: [r.state.lists[n][0] for n in ("sick", "ill", "sick_kind", "sick_safe")]}))
        self.assertEqual([seen[y] for y in (1, 2, 3)], [[2, 30, 2, 42], [1, 30, 2, 42], [0, 0, 0, 42]])
        self.assertEqual([(e["line"], e["causes"], e["rank"]) for e in run.told()],
                         [("The sickness began.", ["the DM's pin"], 1)])
        self.assertEqual((run.faults, run.notes[1]), ([], []))
        for least, again in ((40, 43), (0, 3)):                      # spared to year 42, or to year 2: then free again
            always = {**QUIET, "sick_start": 100000, "sick_spared": least}
            self.assertEqual([y for y, *_ in told(play(world([1000]), 50, always))][:2], [1, again])

    def test_the_dead_are_a_share_of_the_people_as_they_stood_last_year(self):
        for kind, share in (("light", 8), ("common", 30), ("great", 120)):
            parts = {"light": (100, 0), "common": (0, 0), "great": (0, 100)}[kind]
            run = play(world([9]), 1, {**QUIET, "sick_start": 100000, "sick_light": parts[0], "sick_great": parts[1]},
                       {"pop": [5000]})
            self.assertEqual(run.state.lists["ill"], [5 * share])
            self.assertEqual(run.told()[0]["rank"], {"light": 3, "common": 2, "great": 1}[kind])
            self.assertEqual(run.told()[0]["causes"], ["by chance"])
        empty = play(world([9]), 40, {**QUIET, "sick_start": 100000}, {"pop": [0]})
        self.assertEqual((empty.told(), empty.state.lists["ill"]), ([], [0]))        # nobody there to fall sick

    def test_it_starts_where_people_are_crowded_hungry_besieged_or_newly_met_and_says_so(self):
        six, plenty = [100] * 6, [1000] * 6
        for key, given, w, cause in (
                ("sick_siege", {"siege": [0, 0, 30, 0, 0, 0]}, world(six, plenty), "the siege"),
                ("sick_hungry", {"fare": [500, 500, 299, 500, 500, 300]}, world(six, plenty), "hunger"),
                ("sick_crowded", {}, world(six, [1000, 1000, 110, 1000, 1000, 112]), "crowding"),
                ("sick_met", {"met": [-1, -1, 0, -1, -1, -1]}, world(six, plenty), "newly met peoples")):
            start = {"sick_first": [1] * 6}                          # what first contact brings is tried apart
            run = play(w, 1, {**QUIET, key: 100000}, given, start=start)
            self.assertEqual(told(run), [(1, "Cole", "")], key)
            self.assertEqual(run.told()[0]["causes"], [cause])
            self.assertEqual(play(w, 1, QUIET, given, start=start).told(), [])
        late = {"met": [-1, -1, 0, -1, -1, -1]}
        run = play(world(six, plenty), 60, {**QUIET, "sick_met": 100000, "sick_met_years": 0}, late,
                   start={"sick_first": [1] * 6})
        self.assertEqual(run.told(), [])                             # the years after a meeting are over
        both = {"siege": [5], "fare": [100]}
        self.assertEqual(play(world([9], [1000]), 1, {**QUIET, "sick_siege": 90000, "sick_hungry": 10000}, both).told()[
            0]["causes"], ["the siege", "hunger"])                   # the weightiest first

    def test_the_likelier_place_is_struck_more_often(self):
        got = [told(play(world([100] * 2, [1000] * 2, borders=[], days=[0, -1, -1, 0]), 1, {
            **QUIET, "sick_start": 10000, "sick_siege": 40000}, {"siege": [0, 9]}, seed=seed)) for seed in range(300)]
        where = [e[0][1] for e in got if e]
        self.assertTrue(140 <= len(where) <= 220, len(where))        # sixty in the hundred of 300 worlds is 180
        self.assertTrue(110 <= where.count("Bay") <= 190 and 10 <= where.count("Ash") <= 55, where.count("Bay"))

    def test_first_contact_brings_an_old_sickness_once(self):
        w = world([50, 90, 70], realms=[0, 0, 1])
        w["provinces"][1]["coast"] = False                           # the most people, but no coast
        run = play(w, 200, {**QUIET, "sick_catch": 0, "sick_far": 0}, {"met": [0, -1]})
        self.assertEqual([(e["year"], e["subject"], e["causes"], e["rank"]) for e in run.told()],
                         [(1, "Ash", ["first contact"], 2)])
        self.assertEqual(run.state.lists["sick_first"], [1, 0])
        first = play(w, 1, {**QUIET, "sick_loss_old": 100}, {"met": [0, -1]}).state.lists
        self.assertEqual((first["ill"], first["sick_kind"]), ([5, 0, 0], [4, 0, 0]))
        b = book()
        b.add("drop", 1, "Not in Ash.", "2026-12-24", event="sickness", subject="Ash", until=9)
        self.assertEqual(told(play(w, 40, {**QUIET, "sick_catch": 0, "sick_far": 0}, {"met": [0, -1]}, b)),
                         [(10, "Ash", "")])                          # held off while the drop stands, and no longer

    def test_a_drop_leaves_a_province_untouched_and_a_bad_ruling_is_refused(self):
        drop = ("drop", 2, {"event": "sickness", "subject": "Bay", "until": 90})
        run = play(world([1000] * 3), 90, SURE, rulings=pinned(more=[drop]))
        self.assertEqual((told(run), run.faults), ([(1, "Ash", "")], []))   # and Cole, behind Bay, is spared too
        self.assertEqual([run.state.lists[n][1] for n in ("sick", "ill", "sick_safe")], [0, 0, 0])
        bad = ("number", 5, {"name": "sick_years", "value": 50})
        with self.assertRaisesRegex(ValueError, "a ruling on the numbers of sickness: sick_years must be a whole"):
            play(world([9]), 6, SURE, rulings=pinned(more=[bad]))


class SicknessSpread(TmpCase):
    ROW = [(1, "Ash", ""), (2, "Bay", "Ash"), (3, "Cole", "Bay"), (4, "Dell", "Cole")]

    def test_it_goes_a_neighbour_a_year_and_names_where_it_came_from(self):
        run = play(world([1000] * 4), 60, SURE, rulings=pinned())
        self.assertEqual(told(run), self.ROW)                        # and never back: those behind are spared
        self.assertEqual([(e["line"], e["causes"], e["rank"]) for e in run.told()[1:2]],
                         [("The sickness in Ash came to Bay along the road.", ["the sickness in Ash"], 3)])
        self.assertEqual(sum(run.state.lists["sick"]), 0)
        sea = world([9] * 2, borders=[(0, 1, 1, "sea")])
        self.assertEqual(play(sea, 2, SURE, rulings=pinned()).told()[1]["line"],
                         "The sickness in Ash came to Bay by sea.")

    def test_a_cut_way_stops_it(self):
        cut = world([1000] * 4, borders=[(0, 1, 1, "land"), (2, 3, 1, "land")],
                    days=[0, 4, -1, -1, 4, 0, -1, -1, -1, -1, 0, 4, -1, -1, 4, 0])
        self.assertEqual(told(play(cut, 90, {**SURE, "sick_far": 1000}, rulings=pinned())), self.ROW[:2])

    def test_it_reaches_past_the_neighbours_only_within_its_days(self):
        w, far = world([1000] * 4), {**SURE, "sick_far": 1000}       # four days from each to the next
        self.assertEqual(told(play(w, 60, {**far, "sick_days": 8}, rulings=pinned())),
                         [(1, "Ash", ""), (2, "Bay", "Ash"), (2, "Cole", "Ash"), (3, "Dell", "Cole")])
        self.assertEqual(told(play(w, 60, {**far, "sick_days": 7}, rulings=pinned())), self.ROW)
        alone = {**far, "sick_catch": 0, "sick_days": 8}
        self.assertEqual(told(play(w, 2, alone, rulings=pinned())), [(1, "Ash", ""), (2, "Cole", "Ash")])

    def test_it_goes_with_the_trade_however_far(self):
        w, lean = world([1000] * 4), {"lean_on": [-1, -1, -1, 0]}    # Dell lives on Ash's food
        run = play(w, 2, SURE, lean, pinned())
        self.assertEqual(told(run), [(1, "Ash", ""), (2, "Bay", "Ash"), (2, "Dell", "Ash")])
        self.assertIn("came to Dell with the traders", run.told()[2]["line"])
        self.assertEqual(told(play(w, 2, SURE, lean, pinned("Dell")))[1:], [(2, "Ash", "Dell"), (2, "Cole", "Dell")])

    def test_it_crosses_only_between_realms_that_reach_each_other(self):
        none, reach = [0] * 16, [0] * 16
        reach[1 * 4 + 0] = 1                                         # Bay's folk reach Ash's, and no others meet
        self.assertEqual(told(play(world([9] * 4), 60, SURE, {"contact": none}, pinned())), self.ROW[:1])
        self.assertEqual(told(play(world([9] * 4), 60, SURE, {"contact": reach}, pinned())), self.ROW[:2])
        self.assertEqual(told(play(world([9] * 4, realms=[0] * 4), 60, SURE, {"contact": [0]}, pinned())), self.ROW)
        held = {"contact": none, "holder": [0, 0, 2, 3]}             # Ash's folk hold Bay now
        self.assertEqual(told(play(world([9] * 4), 60, SURE, held, pinned())), self.ROW[:2])

    def test_a_great_sickness_stays_great_as_it_goes(self):
        great = {"sick": [2, 0, 0], "sick_kind": [3, 0, 0], "sick_safe": [40, 0, 0]}
        run = play(world([1000] * 3), 1, SURE, start=great)
        self.assertEqual((run.state.lists["sick_kind"], run.state.lists["ill"]), ([3, 3, 0], [120, 120, 0]))
        last = play(world([1000] * 3), 1, SURE, start={**great, "sick": [1, 0, 0]})   # its last year passes it on too
        self.assertEqual(last.state.lists["sick_kind"], [0, 3, 0])

    def test_the_same_seed_takes_the_same_path_and_another_seed_another(self):
        a, b, c = (play(land.made_up(), 300, seed=seed) for seed in (7, 7, 8))
        self.assertEqual((a.chain, a.told()), (b.chain, b.told()))
        self.assertNotEqual(told(a), told(c))
        for run in (a, c):
            self.assertEqual(run.faults, [])
            self.assertTrue(run.told())
            self.assertLess(sum(e["rank"] < 3 for e in run.told()), 20)
            self.assertFalse([e["line"] for e in run.told() if any(ch.isdigit() for ch in e["line"])])
        w = land.made_up()
        was = State(0, sickness.lists(w))
        for name, value in (("sick", 21), ("sick_kind", 5), ("ill", -1), ("sick_first", 2)):
            bad = State(1, {**was.lists, name: [value] * len(was.lists[name])})
            self.assertIn(f"{name}[0] is {value}, outside", turn.judge(was, bad, [], bounds=sickness.bounds(w))[0])

    def test_one_kept_just_as_it_was_offered_changes_no_list(self):
        met = {"met": [0] * 8}                                       # so that first contact brings its own as well
        run = play(land.made_up(), 200, {"sick_start": 200}, met)
        firsts = {e["line"].split(" in ")[0].split(" to ")[0]: e for e in reversed(run.told()) if e["year"] < 190}
        self.assertIn("Strangers brought an old sickness", firsts)
        for e in firsts.values():
            b = book()
            b.add("keep", e["year"], "So ruled.", "2026-12-24", event="sickness", subject=e["subject"],
                  other=e["other"], line=e["line"])
            self.assertEqual(play(land.made_up(), 200, {"sick_start": 200}, met, b).chain, run.chain, e["line"])

    def test_in_a_long_run_nobody_is_struck_while_spared(self):
        struck = {}
        for year, place, _ in told(play(land.made_up(), 1000, {"sick_start": 300})):
            self.assertGreater(year, struck.get(place, -99) + 41, place)             # two years of it, and forty spared
            struck[place] = year
        self.assertEqual(len(struck), 24)

    def test_the_command_prints_a_plain_account(self):
        code, out, err = captured(sickness.main, ["--years", "300"])
        self.assertEqual((code, err), (0, ""))
        for word in ("PROVISIONAL", "broke out in", "along the road", "found: 0"):
            self.assertIn(word, out)
        self.assertEqual(captured(sickness.main, ["--years", "0"])[::2], (2, "--years must be 1 or more\n"))


if __name__ == "__main__":
    import unittest
    unittest.main()
