"""What stands between realms. Every world here is made up in the
test: no map is read, no model is asked, and nothing is written outside a scratch folder."""
import subprocess
import sys
import unittest

from .helpers import ROOT, TmpCase, captured, REPO
from .test_world_turn import bad_numbers, book, refused, shipped, told

from worldengine import events, relations, turn
from worldengine.state import State

FOUR = ["Amber", "Birch", "Cedar", "Dune"]
OFTEN = {"war_out_of": 3}                                # a war one year in three: far more than the shipped odds
NEVER = {"war_odds": 0}
CLAIM, RIVALRY, EMBARGO, WRONG, EVEN = (t[0] for t in relations.TERMS)


def tie(kind, a, b, since=0, until=None):
    return {"kind": kind, "a": a, "b": b, "since": since, "until": until}


def fact(a, b, size=-60, year=-40, fade=100, kind="old wrong"):
    return {"kind": kind, "a": a, "b": b, "year": year, "size": size, "fade": fade}


def land(*ties, facts=(), **more):
    return {"realms": list(FOUR), "ties": list(ties), "facts": list(facts), **more}


def play(world, years, over=None, seed=7, book=None, extra=None, each=None):
    """A run of a made-up world to a year, under the yearly checker."""
    edges = relations.bounds(world)
    run = turn.Run(State(0, {**relations.lists(world), **(extra or {})}), relations.steps(world), seed,
                   relations.numbers(over=over),
                   check=lambda before, after, out, law: turn.judge(before, after, out, law, bounds=edges))
    run.to(years, book, each=(lambda y: each(y, run)) if each else None)
    return run


def pair(e):
    return tuple(sorted((e["subject"], e["other"])))


class RelationsTies(TmpCase):
    def setUp(self):
        super().setUp()
        (self.tmp / "config").mkdir()

    def write(self, text):
        (self.tmp / relations.FILE).write_text(text, encoding="utf-8")

    def test_the_file_the_switch_and_the_numbers_as_shipped(self):
        shipped(self, relations, ("argparse", "json", "sys"), ("__future__", "pathlib", "", "state"))
        self.write('{"note": "words", "truce": 25}')
        self.assertEqual(relations.numbers(self.tmp, over={"fade_war": 90}),
                         {**relations.DEFAULTS, "truce": 25, "fade_war": 90})

    def test_a_bad_numbers_file_is_refused_by_name(self):
        bad_numbers(self, relations, (
                ('{"truce": 5, "truce": 9}', "world_relations.json: truce is written twice"),
                ("{", "world_relations.json: the file cannot be read"),
                ("[1]", "world_relations.json: the file must be one { ... }"),
                ('{"tribute": 4}', "world_relations.json: tribute is not a number this file has"),
                ('{"truce": 0}', "world_relations.json: truce must be a whole number from 1 to 1000"),
                ('{"truce": 2.5}', "truce must be a whole number"),
                ('{"w_claim": true}', "w_claim must be a whole number"),
                ('{"op_rival": 5}', "op_rival must be a whole number from -200 to 0"),
                ('{"fade_war": 0}', "fade_war must be a whole number from 1 to 2000: a cause that never fades"),
                ('{"fade_war": 5000}', "fade_war must be a whole number from 1 to 2000"),
                ('{"war_odds": 2, "war_out_of": 1}', "war_odds is more than war_out_of"),
                ('{"war_longest": 9}', "war_longest is more than war_most"),
                ('{"op_bloc": 150, "op_alliance": 60}', "the op_ numbers can sum to 255 and to -180, past the scale"),
                ('{"op_rival": -200}', "the op_ numbers can sum to 90 and to -280")))
        self.write("{}")
        refused(self, "war_out_of must be a whole number", lambda: relations.numbers(self.tmp, over={"war_out_of": 0}))

    def test_a_bad_world_is_refused_by_name(self):
        for word, world in (
                ("it must be one { ... } with a list of realms", {"realms": []}),
                ("it must be one { ... } with a list of realms", ["Amber"]),
                ("every realm must have a name", {"realms": ["Amber", " "]}),
                ("the realm name Amber\u2168 holds a digit", {"realms": ["Amber\u2168"]}),
                ("two realms are both named Amber", {"realms": ["Amber", "Amber"]}),
                ("it may have at most 200 realms", {"realms": ["r" + "x" * i for i in range(201)]}),
                ("reads may name only", land(reads=("herds",))),
                ("opening must be a whole year", land(opening=-1)),
                ("memory must give realms of this world", land(memory={"Elm": 30})),
                ("memory must give realms of this world", land(memory={"Amber": 0})),
                ("tie 0: its kind must be one of bloc, alliance", land(tie("tribute", "Amber", "Birch"))),
                ("tie 1 must name two different realms", land(tie("bloc", "Amber", "Dune"), tie("bloc", "Amber", "E"))),
                ("tie 0 must name two different realms", land(tie("rival", "Amber", "Amber"))),
                ("tie 0: since must be a whole year", land(tie("rival", "Amber", "Birch", 9, 3))),
                ("fact 0: its kind must be one of old kindness, old wrong", land(facts=[fact("Dune", "E", kind="x")])),
                ("fact 0 must name two different realms", land(facts=[fact("Amber", "Elm")])),
                ("fact 0: year must be 0 or earlier", land(facts=[fact("Amber", "Birch", year=3)])),
                ("fact 0: year must be 0 or earlier", land(facts=[fact("Amber", "Birch", size=60)])),
                ("fact 0: year must be 0 or earlier", land(facts=[fact("Amber", "Birch", size=-201)])),
                ("fact 0: fade must be from 1 to 2000 years: a cause that never fades",
                 land(facts=[fact("Amber", "Birch", fade=0)])),
                ("fact 0: it would be spent by year 60, no later than year 300",
                 land(facts=[fact("Amber", "Birch")], opening=300)),
                ("fact 1: Amber already holds one old wrong against Birch",
                 land(facts=[fact("Amber", "Birch"), fact("Amber", "Birch", size=-5)]))):
            for work in (relations.lists, relations.steps):
                refused(self, "the world given: " + word if "must name" not in word else word, lambda: work(world))

    def test_the_lists_at_year_nought_hold_only_what_the_world_starts_with(self):
        world = land(tie("rival", "Amber", "Cedar"), facts=[fact("Dune", "Amber"), fact("Amber", "Dune", 20, -5, 50,
                                                                                         "old kindness")])
        got = relations.lists(world)
        self.assertEqual(sorted(got), sorted(relations.LISTS))
        self.assertTrue(all(name.startswith(("tie_", "war_")) for name in got))
        self.assertEqual({name: len(got[name]) for name in sorted(got)},
                         {"tie_cause": 192, "tie_closed": 16, "tie_truce": 16, "tie_won": 16, "war_now": 64, "war_toll": 4})
        at = (3 * 4 + 0) * relations.SLOTS * 4                                       # what Dune holds against Amber
        self.assertEqual(got["tie_cause"][at:at + 4], [3, -40, -60, 100])
        self.assertEqual(got["tie_cause"][36:40], [4, -5, 20, 50])                   # and Amber against Dune
        self.assertEqual(sum(1 for n in got["tie_cause"] if n), 8)
        self.assertEqual(sum(map(sum, (got[name] for name in relations.LISTS[1:]))), 0)
        State(0, got)                                                                # whole numbers, eight bytes each
        self.assertEqual(relations.lists(land()), {name: [0] * len(got[name]) for name in got})


class RelationsLedger(unittest.TestCase):
    def test_an_opinion_worked_by_hand(self):
        world = land(tie("bloc", "Amber", "Birch"), tie("trade", "Amber", "Birch", 5, 20),
                     tie("bloc", "Birch", "Amber"),                                  # written twice: it counts once
                     tie("rival", "Amber", "Cedar"), tie("claim", "Amber", "Cedar"),
                     tie("embargo", "Dune", "Cedar", 0, 9),
                     facts=[fact("Dune", "Amber"), fact("Amber", "Dune", 20, -5, 50, "old kindness")])
        got, n = relations.lists(world), relations.numbers()
        see = lambda year, a, b: relations.opinion(world, got, year, n, a, b)
        self.assertEqual(see(10, "Amber", "Birch"), (35, [("of one bloc", 25), ("a trade agreement", 10)]))
        self.assertEqual(see(4, "Birch", "Amber"), (25, [("of one bloc", 25)]))      # the trade tie has not begun
        self.assertEqual(see(21, "Birch", "Amber")[0], 25)                           # and it has ended
        self.assertEqual(see(10, "Amber", "Cedar"), (-125, [("our rival", -100), ("they hold what we claim", -25)]))
        self.assertEqual(see(10, "Cedar", "Amber"), (-125, [("our rival", -100), ("they claim what we hold", -25)]))
        self.assertEqual(see(9, "Cedar", "Dune"), (-25, [("an embargo stands", -25)]))
        self.assertEqual(see(10, "Dune", "Cedar"), (0, []))
        # Dune's old wrong: 60 in year -40, fading over 100 years, so half of it is left in year 10.
        self.assertEqual(see(10, "Dune", "Amber"), (-30, [("an old wrong", -30)]))
        # Amber's old kindness: 20 in year -5 over 50 years; in year 10, 35 of 50 years are left: 20 * 35 // 50 is 14.
        self.assertEqual(see(10, "Amber", "Dune"), (14, [("an old kindness", 14)]))
        self.assertEqual(see(10, "Birch", "Dune"), (0, []))
        self.assertEqual([relations.band(v) for v in (-200, -100, -99, -50, -11, -10, 0, 9, 10, 49, 50, 99, 100, 200)],
                         ["hostile", "hostile", "cold", "cold", "poor", "poor", "neutral", "neutral", "cordial",
                          "cordial", "amicable", "amicable", "friendly", "friendly"])

    def test_an_opinion_is_held_inside_the_scale(self):
        world = land(tie("rival", "Amber", "Birch"), tie("claim", "Amber", "Birch"), tie("claim", "Birch", "Amber"),
                     tie("embargo", "Amber", "Birch"), tie("embargo", "Birch", "Amber"),
                     facts=[fact("Amber", "Birch", -200, 0, 500)])
        total, terms = relations.opinion(world, relations.lists(world), 1, relations.numbers(), "Amber", "Birch")
        self.assertEqual((total, sum(v for _, v in terms)), (-200, -399))

    def test_a_cause_fades_in_a_straight_line_to_exactly_nothing_and_never_below(self):
        for size in (-60, 60, -1, 7):
            worth = [relations._worth(size, -40, 100, year) for year in range(-40, 200)]
            self.assertEqual((worth[0], worth[50], worth[99]), (size, size // 2 if size > 0 else -(-size // 2), 0)
                             if abs(size) > 7 else (size, worth[50], 0))
            self.assertEqual(set(worth[100:]), {0})                                  # the end year and every year after
            steps = [abs(a) - abs(b) for a, b in zip(worth, worth[1:])]
            self.assertTrue(all(0 <= s <= 1 for s in steps), size)                   # never a jump, never back up
            self.assertTrue(all(v * size >= 0 for v in worth), size)                 # never past nothing
        self.assertEqual(relations._worth(-60, 0, 0, 0), 0)                          # no fade at all: worth nothing

    def test_in_a_quiet_run_a_spent_cause_leaves_the_state_in_its_end_year(self):
        world = land(tie("rival", "Amber", "Cedar"), facts=[fact("Dune", "Amber", -60, 0, 40)])
        seen = {}

        def each(y, run):
            seen[y] = relations.opinion(world, run.state.lists, y, relations.numbers(), "Dune", "Amber")[0]
        run = play(world, 300, NEVER, each=each)
        self.assertEqual((seen[1], seen[20], seen[39], seen[40], seen[41]), (-58, -30, -1, 0, 0))
        self.assertEqual(run.saved[25] != run.saved[50], True)
        self.assertEqual(run.state.lists, relations.lists(land()))                   # every list empty again
        self.assertEqual(State.unpack(run.saved[25]).lists["tie_cause"][144:148], [3, 0, -60, 40])
        self.assertEqual((run.told(), run.faults), ([], []))
        rest = relations.opinion(world, run.state.lists, 300, relations.numbers(), "Amber", "Cedar")
        self.assertEqual(rest, (-100, [("our rival", -100)]))                        # the standing terms and no more

    def test_a_new_cause_takes_its_own_kind_s_slot_then_an_empty_one_then_the_faintest(self):
        causes = [0] * (4 * relations.SLOTS * 4)
        hold = lambda kind, made, size, fade: relations._hold(causes, 2, 50, 0, 1, kind, made, size, fade)
        hold(3, -10, -60, 100)
        hold(1, 40, -30, 30)
        self.assertEqual(causes[12:24], [3, -10, -60, 100, 1, 40, -30, 30, 0, 0, 0, 0])
        hold(1, 50, -30, 30)                                                         # the same kind: it is replaced
        self.assertEqual(causes[12:24], [3, -10, -60, 100, 1, 50, -30, 30, 0, 0, 0, 0])
        hold(4, 0, 9, 100)
        self.assertEqual(causes[20:24], [4, 0, 9, 100])
        hold(2, 50, -30, 30)                           # all full: worth today 24, 30 and 4, so the kindness goes
        self.assertEqual(causes[12:24], [3, -10, -60, 100, 1, 50, -30, 30, 2, 50, -30, 30])
        self.assertEqual(relations._live(causes, 2, 50, 0, 1), [(3, -24), (1, -30), (2, -30)])
        self.assertEqual(causes[:12] + causes[24:], [0] * 36)                        # nobody else's slots were touched
        causes[12:16] = [2, 50, -30, 30]                                             # two of one worth: the older goes
        causes[16:20] = [1, 49, -30, 30]
        hold(3, 50, -5, 10)
        self.assertEqual(causes[16:20], [3, 50, -5, 10])

    def test_two_pairs_alike_today_but_with_different_pasts_differ(self):
        world = land(tie("rival", "Amber", "Birch"), tie("rival", "Cedar", "Dune"), facts=[fact("Cedar", "Dune")])
        got, n = relations.lists(world), relations.numbers()
        self.assertEqual(relations.opinion(world, got, 5, n, "Amber", "Birch")[0], -100)
        self.assertEqual(relations.opinion(world, got, 5, n, "Cedar", "Dune")[0], -133)
        self.assertEqual(relations.opinion(world, got, 5, n, "Dune", "Cedar")[0], -100)   # held by one side only


class RelationsWar(unittest.TestCase):
    QUARREL = (tie("rival", "Amber", "Birch"), tie("claim", "Amber", "Birch"), tie("rival", "Cedar", "Dune"))

    def test_the_same_twice_and_another_seed_another_history(self):
        a, b, c = (play(land(*self.QUARREL), 300, OFTEN, seed=seed) for seed in (7, 7, 8))
        self.assertEqual((a.chain, a.told()), (b.chain, b.told()))
        self.assertNotEqual(a.chain[300], c.chain[300])
        self.assertTrue(told(a, "war") and told(c, "war"))

    def test_the_command_runs_the_same_in_any_process_and_refuses_in_one_line(self):
        asked = [sys.executable, "-m", "worldengine.relations", "--years", "400", "--war_out_of", "9"]
        got = [subprocess.run(asked, cwd=REPO, capture_output=True, text=True,
                              env={"PYTHONHASHSEED": seed, "SYSTEMROOT": "C:\\Windows"}) for seed in "38"]
        self.assertEqual([g.returncode for g in got], [0, 0], got[0].stderr)
        self.assertEqual(got[0].stdout, got[1].stdout)
        out = got[0].stdout
        self.assertIn("Years 300 to 399", out)
        self.assertIn("went to war with", out)
        self.assertIn("the yearly checker found 0 faults", out)
        self.assertRegex(out.splitlines()[-1], r"^Chain [0-9a-f]{64}$")
        quiet = out.split("Years 300 to 399")[0]
        self.assertEqual(quiet.count("Nothing passed between the realms."), 3)       # nobody can meet before then
        for argv, word in ((["--truce", "0"], "truce must be a whole number"), (["--years", "x"], "one whole number"),
                           (["--years", "-1"], "--years must be 0 or more"), (["--map", "1"], "no such flag")):
            code, _, err = captured(relations.main, argv)
            self.assertEqual(code, 1)
            self.assertIn(word, err)
            self.assertEqual(err.count("\n"), 1)

    def test_no_contact_means_no_war_and_no_event_in_five_hundred_years(self):
        world = land(*self.QUARREL, facts=[fact("Dune", "Amber", fade=900)], reads=("contact",))
        run = play(world, 500, {"war_out_of": 1}, extra={"contact": [0] * 16})
        self.assertEqual((run.told(), run.faults), ([], []))
        start = relations.lists(world)
        self.assertEqual({n: run.state.lists[n] for n in start}, start)              # and nothing in the state moved
        shut = play(land(*self.QUARREL, opening=400), 399, {"war_out_of": 1})        # with no contact list: the opening
        self.assertEqual(shut.told(), [])
        self.assertEqual(told(play(land(*self.QUARREL, opening=400), 400, {"war_out_of": 1}), "war")[0]["year"], 400)

    def test_only_a_pair_in_contact_goes_to_war(self):
        contact = [0] * 16
        contact[3 * 4 + 2] = 1                                                       # Dune reaches Cedar, one way
        run = play(land(*self.QUARREL, reads=("contact", "people")), 200, OFTEN,
                   extra={"contact": contact, "people": [5, 5, 5, 5]})
        self.assertTrue(told(run, "war"))
        self.assertEqual({pair(e) for e in run.told()}, {("Cedar", "Dune")})

    def test_no_war_without_a_named_cause(self):
        calm = land(tie("trade", "Amber", "Birch"), tie("marriage", "Cedar", "Dune"),
                    facts=[fact("Amber", "Cedar", 40, kind="old kindness")])
        self.assertEqual(play(calm, 300, {"war_out_of": 1}).told(), [])
        for war in told(play(land(*self.QUARREL), 300, OFTEN), "war"):
            self.assertIn(war["causes"][0], (CLAIM, RIVALRY, WRONG))
            self.assertNotEqual(war["causes"], [events.BY_CHANCE])

    def test_the_cause_is_the_heaviest_term_and_the_heaviest_pair_is_chosen(self):
        first = told(play(land(*self.QUARREL), 60, OFTEN), "war")[0]
        # Amber and Birch: claim 60 and rival 50 and even strength 5, against Cedar and Dune's rival 50 and 5.
        self.assertEqual((pair(first), first["causes"]), (("Amber", "Birch"), [CLAIM, RIVALRY, EVEN]))
        self.assertEqual(first["line"], "Amber went to war with Birch over what Birch holds and Amber claims.")
        self.assertEqual((first["rank"], 1 <= first["ends"] - first["year"] <= 4), (1, True))
        other = told(play(land(*self.QUARREL), 60, {**OFTEN, "w_rival": 90}), "war")[0]
        self.assertEqual((other["causes"], other["line"]),
                         ([RIVALRY, CLAIM, EVEN], "Amber went to war with Birch, its rival, to humble it."))
        heavy = told(play(land(*self.QUARREL), 60, {**OFTEN, "w_claim": 0, "w_even": 0},
                          extra=None), "war")[0]
        self.assertEqual((pair(heavy), heavy["causes"]), (("Amber", "Birch"), [RIVALRY]))   # a tie: the first pair
        # The side with the cause begins it, whichever comes first in the list of realms.
        late = told(play(land(tie("claim", "Dune", "Amber")), 60, OFTEN), "war")[0]
        self.assertEqual((late["subject"], late["other"], late["line"]),
                         ("Amber", "Dune", "Dune went to war with Amber over what Amber holds and Dune claims."))
        wrong = told(play(land(facts=[fact("Cedar", "Birch", -80, -10, 900)]), 60, OFTEN), "war")[0]
        self.assertEqual((wrong["causes"][0], wrong["line"]),
                         (WRONG, "Cedar went to war with Birch over a wrong not yet answered."))

    def test_unequal_strength_drops_the_smallest_term_and_decides_who_prevails(self):
        world = land(tie("claim", "Amber", "Birch"), reads=("people",))
        run = play(world, 400, OFTEN, extra={"people": [10 ** 9, 1, 50, 50]})
        self.assertTrue(all(e["causes"] == [CLAIM] for e in told(run, "war")))
        lines = {e["line"] for e in told(run, "peace")}
        self.assertEqual(len(lines), 2)                                              # nothing won, or Amber prevailed
        self.assertFalse(any("held off" in line for line in lines))
        self.assertEqual(play(world, 400, OFTEN, extra={"people": [0, 0, 0, 0]}).faults, [])

    def test_a_truce_forbids_war_between_its_pair_until_its_end_year(self):
        run = play(land(*self.QUARREL), 600, {"war_out_of": 1, "truce": 25})
        wars, peaces = told(run, "war"), told(run, "peace")
        self.assertGreater(len(peaces), 20)
        for peace in peaces:
            soon = [w for w in wars if pair(w) == pair(peace) and peace["year"] <= w["year"] <= peace["year"] + 25]
            self.assertEqual(soon, [], peace)
        again = [w["year"] - p["year"] for p in peaces for w in wars if pair(w) == pair(p) and w["year"] > p["year"]]
        self.assertEqual(min(again), 26)                                             # and the year after, it may come

    def test_a_friend_s_tie_or_a_placed_truce_keeps_a_pair_from_war_while_it_stands(self):
        for kind in ("bloc", "alliance", "guarantee", "truce"):
            run = play(land(*self.QUARREL, tie(kind, "Birch", "Amber", 0, 150)), 300, OFTEN)
            ours = [w["year"] for w in told(run, "war") if pair(w) == ("Amber", "Birch")]
            self.assertTrue(ours and min(ours) > 150, (kind, ours[:3]))
        wed = play(land(*self.QUARREL, tie("marriage", "Birch", "Amber")), 100, OFTEN)   # a marriage forbids nothing
        self.assertTrue([w for w in told(wed, "war") if pair(w) == ("Amber", "Birch")])

    def test_a_drop_stops_a_war_and_the_world_is_left_as_it_was(self):
        world = land(tie("rival", "Amber", "Cedar"))
        plain = play(world, 80, OFTEN)
        first = told(plain, "war")[0]
        b = book()
        b.add("drop", first["year"], "No war so soon.", "2026-12-23", event="war", subject=first["subject"],
              other=first["other"])
        ruled = play(world, first["year"] - 1, OFTEN, book=b)
        before = {n: list(ruled.state.lists[n]) for n in sorted(ruled.state.lists)}
        ruled.to(first["year"], b)
        self.assertEqual(ruled.state.lists, before)
        self.assertEqual(before, relations.lists(world))
        ruled.to(80, b)
        self.assertNotIn(events.name(first), [events.name(e) for e in ruled.told()])
        self.assertEqual(ruled.chain[first["year"] - 1], plain.chain[first["year"] - 1])
        self.assertNotEqual(ruled.chain[first["year"]], plain.chain[first["year"]])
        self.assertEqual(ruled.faults, [])
        b.add("drop", 1, "These two never fight.", "2026-12-23", event="war", subject="Amber", other="Cedar", until=80)
        self.assertEqual(play(world, 80, OFTEN, book=b).told(), [])                  # a hold on the pair, either way

    def test_a_keep_holds_a_war_in_place_when_an_earlier_ruling_shifts_the_rest(self):
        world = land(*self.QUARREL)
        plain = play(world, 200, OFTEN)
        third = told(plain, "war")[2]
        b = book()
        b.add("keep", third["year"], "This war is kept.", "2026-12-23", event="war", subject=third["subject"],
              other=third["other"], line=third["line"])
        b.add("number", 1, "A quiet age.", "2026-12-23", name="war_odds", value=0)
        ruled = play(world, 200, OFTEN, book=b)
        wars = told(ruled, "war")
        self.assertEqual([events.name(w) for w in wars], [events.name(third)])       # that war, and only that war
        self.assertIn(wars[0]["causes"][0], (CLAIM, RIVALRY))                        # with the world's own cause
        self.assertEqual(len(told(ruled, "peace")), 1)
        self.assertEqual(ruled.faults, [])

    def test_a_pinned_war_with_no_cause_in_the_world_is_made_and_says_so(self):
        b = book()
        b.add("pin", 50, "The DM says so.", "2026-12-23", event="war", subject="Dune", other="Birch",
              line="Dune fell on Birch without warning.")
        run = play(land(), 80, NEVER, book=b)
        war, peace = told(run, "war"), told(run, "peace")
        self.assertEqual([(w["year"], w["subject"], w["other"], w["causes"]) for w in war],
                         [(50, "Dune", "Birch", [relations.PIN])])
        self.assertEqual([(p["subject"], p["other"], p["causes"]) for p in peace], [("Birch", "Dune", [relations.PIN])])
        self.assertEqual(peace[0]["year"], war[0]["ends"])
        self.assertIn(peace[0]["line"], [text.format(a="Dune", d="Birch") for text in (*relations.PEACE,
                                                                                      relations.WON[""])])
        self.assertEqual((run.faults, [n for y in sorted(run.notes) for n in run.notes[y]]), ([], []))


    def test_a_ruling_on_a_number_is_held_to_the_limits_and_the_lists_to_their_bounds(self):
        for name, value, word in (("war_longest", 5000, "the numbers of relations: war_longest must be a whole number"),
                                  ("war_most", 2, "war_longest is more than war_most")):
            b = book()
            b.add("number", 30, "Longer wars.", "2026-12-23", name=name, value=value)
            refused(self, word, lambda: play(land(), 40, book=b))
        world = land(facts=[fact("Amber", "Birch", year=-900, fade=1500)])
        was = State(0, relations.lists(world))
        for name in relations.LISTS:
            bad = State(1, {**was.lists, name: [-901] * len(was.lists[name])})
            self.assertIn(f"{name}[0] is -901, outside", turn.judge(was, bad, [], bounds=relations.bounds(world))[0])
        self.assertEqual(turn.judge(was, State(1, was.lists), [], bounds=relations.bounds(world)), [])


def fought(world, years, points, over=None, seed=7, people=None, book=None, late=0):
    """A run in which every war has gone so in the field each year it is on: (battles won by the lower realm of the
    pair, by the higher, places won by the lower, by the higher). battles neither had may come fifth.
    `late` puts the count down to another war."""
    given = {"war_field": [0] * (6 * 16), **({"people": people} if people else {})}
    world = {**world, "reads": tuple(sorted(given))}

    def campaigns(hand):
        war, field = hand.last("war_now"), hand.write("war_field")
        for at in range(16):
            field[6 * at:6 * at + 6] = [war[4 * at + 1] - late, *points, 0][:6] if war[4 * at] else [0] * 6
    run = turn.Run(State(0, {**relations.lists(world), **given}),
                   [turn.Step("campaign", campaigns, last=("war_now",), writes=("war_field",)), *relations.steps(world)],
                   seed, relations.numbers(over=over))
    run.to(years, book)
    return run


class RelationsField(unittest.TestCase):
    """What was won in the field and the peace that follows it."""
    HATE = land(tie("rival", "Amber", "Birch"))
    BEATEN, AHEAD, NOTHING = ("held off", "Amber humbled its rival", "nothing won")      # Amber always begins it

    def peaces(self, *args, **more):
        """A lost war leaves nothing to avenge here (op_war), so each war is over the rivalry and Amber begins it."""
        over = {**OFTEN, "op_war": 0, **more.pop("over", {})}
        return [(e["line"], tuple(e["causes"])) for e in told(fought(self.HATE, 3000, *args, over, **more), "peace")]

    def share(self, rows, word):
        return 100 * sum(word in line for line, _ in rows) // len(rows)

    def test_the_side_that_wins_every_battle_nearly_always_prevails_even_when_it_is_small(self):
        for people in (None, [100, 900, 5, 5], [900, 100, 5, 5]):
            up, down = (self.peaces(points, people=people) for points in ((3, 0, 0, 0), (0, 3, 0, 0)))
            self.assertGreater(len(up), 150)
            self.assertGreater(self.share(up, self.AHEAD), 80, people)
            self.assertGreater(self.share(down, self.BEATEN), 80, people)
        luck = [line for line, _ in self.peaces((3, 0, 0, 0), people=[100, 900, 5, 5]) if self.BEATEN in line]
        self.assertTrue(luck)                                                        # and now and then it does not

    def test_one_battle_or_one_place_tells_less_than_many(self):
        one, place, many = (self.share(self.peaces(p), self.AHEAD) for p in ((1, 0, 0, 0), (0, 0, 1, 0), (4, 1, 1, 0)))
        even = self.share(self.peaces((2, 1, 0, 1)), self.AHEAD)
        self.assertTrue(even < 50 < one < many, (even, one, many))
        self.assertEqual(one, place)

    def test_a_war_without_a_battle_ends_as_it_did_before(self):
        plain = play(self.HATE, 1000, OFTEN)
        for run in (fought(self.HATE, 1000, (0, 0, 0, 0), OFTEN),
                    fought(self.HATE, 1000, (9, 0, 9, 0), OFTEN, late=1)):           # nor does another war's count tell
            self.assertEqual(run.told(), plain.told())
            self.assertEqual({n: run.state.lists[n] for n in relations.LISTS}, plain.state.lists)

    def test_the_causes_say_why_and_are_true(self):
        for points, won, other, none in (
                ((2, 0, 1, 0), ("Amber won the field", "Birch opened gates to Amber"), "Birch was lucky in the peace", 1),
                ((0, 1, 0, 0), ("Birch won the field",), "Amber was lucky in the peace", 2),
                ((0, 1, 2, 0), ("Birch opened gates to Amber",), "Birch was lucky in the peace", 1),
                ((1, 1, 0, 0), ("the field was even",), None, 0),
                ((0, 0, 0, 0, 1), ("the field was even",), None, 0)):                # a battle that neither had
            seen = {self.AHEAD: won, self.BEATEN: won, self.NOTHING: (*won, "neither could go on")}
            if other:
                against = self.BEATEN if none == 1 else self.AHEAD
                seen[against] = (*won, other)
            rows = self.peaces(points, over={"peace_field_most": 40})
            for word, causes in seen.items():
                self.assertEqual({why for line, why in rows if word in line}, {(*causes, RIVALRY)}, (points, word))
        small = self.peaces((1, 0, 0, 0), people=[100, 900, 5, 5], over={"peace_field_most": 40})
        self.assertIn(("Amber won the field", "Birch was the greater realm", RIVALRY), {why for _, why in small})
        near = self.peaces((1, 0, 0, 0), people=[80, 100, 5, 5], over={"peace_field_most": 40})      # and a war between
        self.assertEqual({why[1] for line, why in near if self.BEATEN in line}, {"Birch was lucky in the peace"})   # equals

    def test_a_drawn_battle_changes_the_words_of_a_peace_and_not_who_has_it(self):
        drawn, none = (self.peaces(p) for p in ((0, 0, 0, 0, 2), (0, 0, 0, 0)))
        self.assertEqual([line for line, _ in drawn], [line for line, _ in none])

    def test_a_pinned_war_and_a_dropped_peace_read_the_field_too(self):
        got = []
        for seed in range(30):
            b = book(seed)
            b.add("pin", 10, "The DM says so.", "2027-01-01", event="war", subject="Cedar", other="Amber",
                  line="Cedar marched on Amber.")
            b.add("drop", 11, "No peace yet.", "2027-01-01", event="peace", subject="Amber", other="Cedar", until=15)
            got += told(fought(land(), 40, (0, 2, 0, 0), NEVER, seed=seed, book=b), "peace")
        self.assertEqual({e["year"] for e in got}, {16})
        ours = [e for e in got if "Cedar prevailed over Amber" in e["line"]]
        self.assertGreater(len(ours), 22)
        self.assertEqual({tuple(e["causes"]) for e in ours}, {("Cedar won the field", relations.PIN)})


class RelationsDrawn(unittest.TestCase):
    RING = [(i, (i + 1) % 8) if i < 7 else (0, 7) for i in range(8)]
    REALMS = ["Amber", "Birch", "Cedar", "Dune", "Elm", "Flint", "Gorse", "Heath"]

    def drawn(self, seed, touch=RING):
        return relations.drawn(self.REALMS, sorted(touch), seed, 500, 1600)

    def test_the_same_seed_the_same_ties_and_another_seed_others(self):
        self.assertEqual(self.drawn(3), self.drawn(3))
        sets = [self.drawn(seed) for seed in range(1, 41)]
        self.assertTrue(all(a != b for i, a in enumerate(sets) for b in sets[:i]))
        self.assertEqual(len({pair({"subject": s["ties"][0]["a"], "other": s["ties"][0]["b"]}) for s in sets}), 8)

    def test_every_draw_is_sound_and_no_year_is_without_a_quarrel(self):
        near = {tuple(sorted((self.REALMS[a], self.REALMS[b]))) for a, b in self.RING}
        for seed in range(60):
            got = self.drawn(seed)
            relations.lists({"realms": self.REALMS, "opening": 500, **got})          # refused here if unsound
            of = lambda *kinds: {tuple(sorted((t["a"], t["b"]))) for t in got["ties"] + got["facts"]
                                 if t["kind"] in kinds}
            foes, friends = of("rival", "claim", "embargo", "old wrong"), of("alliance", "bloc", "guarantee", "trade",
                                                                             "old kindness")
            self.assertFalse(foes & friends, seed)
            self.assertTrue(friends and len(foes) > 3, seed)
            self.assertLessEqual(foes, near, seed)                                   # an army can reach every foe
            first = got["ties"][0]
            self.assertEqual((first["kind"], first["since"], first["until"]), ("rival", 0, None))
            self.assertIn(tuple(sorted((first["a"], first["b"]))), near)

    def test_few_realms_or_none_that_touch(self):
        for touch in ([], [(0, 1)], [(0, 1), (1, 2)], [(0, 1), (1, 2), (0, 2)]):
            got = self.drawn(5, touch)
            relations.lists({"realms": self.REALMS, "opening": 500, **got})
            self.assertEqual(bool(got["ties"]), bool(touch))


class RelationsDue(unittest.TestCase):
    """How often war comes: once in every span of years, and nobody can tell in which of them."""
    def years(self, seed, over, last=1200):
        return [e["year"] for e in told(play(land(tie("rival", "Amber", "Birch")), last, over, seed=seed), "war")]

    def test_wars_neither_bunch_nor_stay_away(self):
        gaps, firsts = set(), set()
        for seed in range(12):
            got = self.years(seed, {"war_out_of": 100})
            self.assertTrue(11 <= len(got) <= 13, got)
            for start in range(1, 900, 50):              # wherever a window of three hundred years begins
                self.assertTrue(2 <= sum(start <= y < start + 300 for y in got) <= 4, (seed, start, got))
            gaps.update(b - a for a, b in zip(got, got[1:]))
            firsts.add(got[0])
        self.assertTrue(min(gaps) < 40 and max(gaps) > 160 and len(gaps) > 60, sorted(gaps))
        self.assertGreater(len(firsts), 8)

    def test_odds_over_one_give_a_span_so_many_wars_and_nought_gives_none(self):
        self.assertTrue(35 <= len(self.years(3, {"war_odds": 3, "war_out_of": 100})) <= 37)
        self.assertEqual(self.years(3, {"war_odds": 0, "war_out_of": 100}), [])


class RelationsPeace(unittest.TestCase):
    CLAIMS = (tie("claim", "Amber", "Birch"), tie("embargo", "Cedar", "Dune"))

    def test_every_war_ends_in_time_and_every_peace_makes_a_truce_a_memory_and_a_toll(self):
        world, seen = land(*self.CLAIMS, memory={"Birch": 150}), []

        def each(y, run):
            for e in run.events[y]:
                if e["kind"] == "peace":
                    seen.append((e, {n: list(run.state.lists[n]) for n in relations.LISTS}))
        run = play(world, 400, OFTEN, each=each)
        wars = {(pair(w), w["ends"]): w for w in told(run, "war")}
        self.assertGreater(len(seen), 20)
        for peace, got in seen:
            war = wars[pair(peace), peace["year"]]                                   # it ends in the year it named
            self.assertTrue(1 <= peace["year"] - war["year"] <= 4)
            i, j = (FOUR.index(name) for name in pair(peace))
            self.assertEqual(got["war_now"][4 * (i * 4 + j):4 * (i * 4 + j) + 4], [0, 0, 0, 0])
            self.assertEqual(got["tie_truce"][i * 4 + j], peace["year"] + 10)
            self.assertTrue(1 <= got["war_toll"][i] <= 3 and 1 <= got["war_toll"][j] <= 3)
            for x, y in ((i, j), (j, i)):
                slots = [got["tie_cause"][s:s + 4] for s in relations._slots(4, x, y)]
                fresh = [s for s in slots if s[1] == peace["year"]]
                self.assertEqual(len(fresh), 1, slots)
                self.assertIn(fresh[0][0], (1, 2))
                self.assertEqual(fresh[0][2:], [-30, 150 if FOUR[x] == "Birch" else 30])   # each people's own memory
            lost = [FOUR[x] for x, y in ((i, j), (j, i)) for s in relations._slots(4, x, y)
                    if got["tie_cause"][s:s + 2] == [2, peace["year"]]]
            began = war["line"].split()[0]                                           # the side that began it
            beaten = began if "held off" in peace["line"] else [name for name in pair(peace) if name != began][0]
            self.assertEqual(lost, [] if "nothing won" in peace["line"] else [beaten], peace["line"])
        self.assertEqual(run.faults, [])

    def test_the_toll_is_read_for_one_year_only(self):
        tolls = {}
        run = play(land(*self.CLAIMS), 120, OFTEN, each=lambda y, r: tolls.update({y: list(r.state.lists["war_toll"])}))
        years = {e["year"] for e in told(run, "peace")}
        self.assertEqual({y for y in sorted(tolls) if any(tolls[y])}, years)

    def test_a_change_of_holder_is_only_ever_offered(self):
        world = land(*self.CLAIMS)
        run = play(world, 1000, OFTEN)
        offers = told(run, "claim pressed")
        self.assertGreater(len(offers), 5)
        self.assertEqual({(o["subject"], o["other"], o["line"]) for o in offers}, {("Amber", "Birch", (
            "Amber won its war and could now take what it claims from Birch; nothing changes hands unless the DM "
            "rules so."))})
        self.assertEqual(told(run, "holding passes"), [])
        self.assertFalse(any(v & 1 for v in run.state.lists["tie_closed"]))          # no claim was settled by the run
        after = [w for w in told(run, "war") if w["year"] > offers[0]["year"] and w["causes"][0] == CLAIM]
        self.assertTrue(after)                                                       # the claim weighs as before
        again = relations.AGAIN.format(a="Amber", d="Birch")                         # and a war over it says so
        self.assertEqual({w["line"] for w in after}, {again})
        self.assertNotIn(again, [w["line"] for w in told(run, "war") if w["year"] <= offers[0]["year"]])
        self.assertEqual({e["kind"] for e in run.told()}, {"war", "peace", "claim pressed"})

    def test_the_dm_s_pin_moves_the_holding_and_the_claim_is_settled(self):
        world = land(*self.CLAIMS)
        offer = told(play(world, 300, OFTEN), "claim pressed")[0]
        b = book()
        b.add("pin", offer["year"] + 1, "Amber takes the vale.", "2026-12-23", event="holding passes", subject="Amber",
              other="Birch", line="The vale passed from Birch to Amber.")
        run = play(world, 300, OFTEN, book=b)
        passed = told(run, "holding passes")
        self.assertEqual([(e["year"], e["causes"]) for e in passed], [(offer["year"] + 1, [relations.PIN])])
        self.assertEqual(run.state.lists["tie_closed"][0 * 4 + 1], 1)
        self.assertEqual([w for w in told(run, "war") if w["year"] > offer["year"] + 1 and w["causes"][0] == CLAIM], [])
        self.assertEqual(relations.opinion(world, run.state.lists, 300, relations.numbers(), "Amber", "Birch")[1],
                         [t for t in relations.opinion(world, run.state.lists, 300, relations.numbers(), "Amber",
                                                       "Birch")[1] if t[0] != "they hold what we claim"])
        self.assertEqual(run.faults, [])
        b.add("pin", 5, "No claim stands here.", "2026-12-23", event="holding passes", subject="Dune", other="Amber",
              line="The pass went to Dune.")
        odd = play(world, 10, OFTEN, book=b)                                         # no claim: the kernel says so
        self.assertEqual(told(odd, "holding passes")[0]["causes"], [events.NO_CAUSE])
        self.assertFalse(any(v & 1 for v in odd.state.lists["tie_closed"]))

    def test_a_term_that_moves_no_holding_is_applied(self):
        run = play(land(tie("embargo", "Cedar", "Dune")), 400, OFTEN)
        wars, ended = told(run, "war"), [p for p in told(run, "peace") if "the embargo was ended" in p["line"]]
        self.assertEqual(len(ended), 1)
        self.assertEqual({w["line"] for w in wars if w["year"] < ended[0]["year"]},
                         {"Dune went to war with Cedar to break the embargo."})
        self.assertEqual(run.state.lists["tie_closed"][2 * 4 + 3], 2)
        later = [w for w in wars if w["year"] > ended[0]["year"]]
        self.assertTrue(all(w["causes"][0] == WRONG for w in later))                 # only a lost war is left to fight
        # A war over a wrong, won, answers it: the old wrong is gone from the winner's slots.
        world = land(facts=[fact("Cedar", "Birch", -80, -10, 900)], reads=("people",))
        run = play(world, 100, OFTEN, extra={"people": [1, 1, 10 ** 9, 1]})
        won = [p for p in told(run, "peace") if "the old wrong is answered" in p["line"]][0]
        state = play(world, won["year"], OFTEN, extra={"people": [1, 1, 10 ** 9, 1]}).state.lists
        self.assertEqual([state["tie_cause"][s] for s in relations._slots(4, 2, 1)].count(3), 0)
        self.assertEqual([state["tie_cause"][s] for s in relations._slots(4, 1, 2)].count(2), 1)   # Birch lost

    def test_a_dropped_peace_lets_the_war_run_to_its_longest_and_end_with_nothing_won(self):
        b = book()
        b.add("pin", 10, "The DM says so.", "2026-12-23", event="war", subject="Amber", other="Cedar",
              line="Amber marched on Cedar.")
        b.add("drop", 10, "No peace yet.", "2026-12-23", event="peace", subject="Amber", other="Cedar", until=100)
        at_war = []
        run = play(land(tie("rival", "Amber", "Cedar")), 60, NEVER, book=b,
                   each=lambda y, r: at_war.append(y) if r.state.lists["war_now"][4 * 2] else None)
        self.assertEqual(at_war, list(range(10, 18)))                                # eight years, the most allowed
        self.assertEqual((told(run, "peace"), run.faults), ([], []))
        self.assertEqual(State.unpack(run.saved[25]).lists["tie_truce"][2], 28)
        kinds = [State.unpack(run.saved[25]).lists["tie_cause"][s] for x, y in ((0, 2), (2, 0))
                 for s in relations._slots(4, x, y)]
        self.assertEqual(sorted(kinds), [0, 0, 0, 0, 1, 1])                          # remembered by both, lost by none

    def test_relations_return_to_rest(self):
        world = land(*RelationsWar.QUARREL, *self.CLAIMS, facts=[fact("Dune", "Amber", fade=900)])
        years, pairs = {}, [(i, j) for i in range(4) for j in range(i + 1, 4)]

        def each(y, run):
            for i, j in pairs:
                years[i, j] = years.get((i, j), 0) + (run.state.lists["war_now"][4 * (i * 4 + j)] > 0)
        run = play(world, 1000, {"war_out_of": 1}, each=each)
        self.assertGreater(max(years[p] for p in pairs), 150)                        # the test bites: there is much war
        for p in pairs:
            self.assertLessEqual(years[p] * 3, 1000, p)                              # no pair at war a third of the age
        self.assertFalse(any(v & 1 for v in run.state.lists["tie_closed"]))          # and nobody lost a holding
        self.assertEqual({e["kind"] for e in run.told()} - {"war", "peace", "claim pressed"}, set())
        b = book()
        b.add("number", 1001, "The long peace.", "2026-12-23", name="war_odds", value=0)
        run.to(1040, b)                                # the last war's four years, then a memory of thirty
        got = run.state.lists
        self.assertEqual((sum(map(abs, got["tie_cause"])), sum(got["war_now"]), sum(got["war_toll"])), (0, 0, 0))
        n = relations.numbers()
        stands = -25 * (got["tie_closed"][2 * 4 + 3] == 0)                           # Cedar's embargo, if it stands
        self.assertEqual([relations.opinion(world, got, 1040, n, a, b)[0] for a, b in (("Amber", "Birch"),
                         ("Birch", "Amber"), ("Cedar", "Dune"), ("Dune", "Amber"))], [-125, -125, -100 + stands, 0])
        self.assertEqual(run.faults, [])

    def test_six_hundred_years_under_the_yearly_checker_and_no_sentence_holds_a_digit(self):
        world = land(*RelationsWar.QUARREL, *self.CLAIMS, facts=[fact("Dune", "Amber", fade=900)], opening=100,
                     memory={"Dune": 120})
        top = 10 ** 6
        check = lambda a, b, out, rules: turn.judge(a, b, out, rules, bounds={
            "war_toll": (0, 3), "tie_closed": (0, 3), "tie_truce": (0, 700), "war_now": (0, 700),
            "tie_cause": (-200, top)})
        run = turn.Run(State(0, relations.lists(world)), relations.steps(world), 11, relations.numbers(over=OFTEN),
                       check=check)
        run.to(600)
        self.assertEqual(run.faults, [])
        self.assertGreater(len(run.told()), 100)
        self.assertEqual(min(e["year"] for e in run.told()), 103)                    # the first war due after the opening
        for e in run.told():
            self.assertFalse(any(ch.isdigit() for ch in e["line"]), e["line"])
            self.assertTrue(e["causes"] and e["causes"] != [events.BY_CHANCE] and e["fit"])
        self.assertTrue(events.chronicle(run.told())[1])
        shipped = play(world, 600, seed=11)                                          # at the shipped odds: a few wars
        self.assertLess(len(told(shipped, "war")), 12)
        self.assertEqual(shipped.faults, [])


if __name__ == "__main__":
    unittest.main()
