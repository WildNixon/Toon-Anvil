"""Marriage, blood and why a head fell. KinTies: the file, its numbers, who may be joined to whom, and how long. KinBlood: the gift and the means are bred
by magic's own rules, and the old blood returns. KinCauses: an early end is given the best cause its realm holds, beside
the houses' own event. Every house here is made up; no map is read and no model is asked."""
import unittest

from .helpers import ROOT, TmpCase, captured, fresh_python
from .test_world_turn import book, shipped, told

from worldengine.magic import blood, powers
from worldengine import houses, kin, land, relations, turn, weather
from worldengine.state import State

CALM = {"fall": 0, "heirs_none": 0}                      # nobody is cut short and no line thins
EAGER = {**CALM, "kin_wed": 1000}
NEVER = {**CALM, "kin_wed": 0}
PLAIN = {"contact": 0, "war_now": 0, "siege": 0, "sick": 0, "ill": 0, "yield": 1000}
SIZES = {"contact": 64, "war_now": 256}
OLD = {"traits": {"old blood": {"inherit": 800, "ties": {"far sight": -300}}, "far sight": {"inherit": 600}},
       "old": "old blood", "lines": {}}


def house(name, realm=0, **more):
    return {"name": name, "realm": realm, "founded": 0, "span": 60, **more}


def world(*rows, lines=None):
    """The made-up land with these houses, no seat; `lines`: a house's key to its halves and its mean of old blood."""
    got = {key: {"halves": list(h), "means": {"old blood": mean}} for key, (h, mean) in sorted((lines or {}).items())}
    return {**land.made_up(), "houses": list(rows), "seats": [], "kin": {**OLD, "lines": got}}


def play(given, years, over=None, rulings=None, seed=7, others=None, each=None, sky=None):
    """A run under the yearly checker. `others`: the lists other modules would write, each a function of the year."""
    others = others or {}
    names = sorted(others)
    given = {**given, "reads": (*names, *(["weather"] if sky else []))}

    def write(hand):
        for name in names:
            hand.write(name)[:] = others[name](hand.year)
    start = {n: [PLAIN[n]] * SIZES.get(n, 24) for n in names}
    edges, steps = {}, []
    for part in (land, houses, kin):
        start.update(part.lists(given))
        edges.update(part.bounds(given))
        steps += part.steps(given)
    base = {**houses.numbers(), **kin.numbers(), **(sky or {}), **(over or {})}
    run = turn.Run(State(0, start), [turn.Step("others", write, writes=names), *steps], seed, base,
                   check=lambda *year: turn.judge(*year, bounds=edges))
    run.to(years, rulings, each=(lambda y: each(y, run.state.lists)) if each else None)
    return run


def rule(kind, year, event, subject, other="", **more):
    rulings = book()
    if kind != "drop":
        more["line"] = more.get("line", "As the DM has it.")
    rulings.add(kind, year, "a reason", "2026-12-24", event=event, subject=subject, other=other, **more)
    return rulings


class KinTies(TmpCase):
    def test_the_file_is_clean_its_switch_is_on_and_its_numbers_are_explained(self):
        shipped(self, kin, mark=":")
        for over, word in (({"kin_wed": 1001}, "world_kin.json: kin_wed must be a whole number from 0 to 1000"),
                           ({"kin_span": 0}, "kin_span must be"), ({"wed": 1}, "wed is not a number this file has")):
            with self.assertRaisesRegex(ValueError, word):
                kin.numbers(over=over)

    def test_a_house_is_joined_to_the_strongest_it_can_reach_and_never_to_its_own_line(self):
        rows = [house("Alder"), house("Bryn", parent="Alder", founded=1), house("Corr", 1), house("Dace", 4)]
        # Amber touches Birch by land; Elm is across the ring, so only the DM could join Dace to it.
        run = play(world(*rows), 40, EAGER)
        pairs = {(e["subject"], e["other"]) for e in told(run, "marriage")}
        self.assertEqual(pairs, {("house:amber:alder", "house:birch:corr")})
        e = told(run, "marriage")[0]
        self.assertEqual((e["line"], e["rank"], e["fit"]),
                         ("House Alder of Amber and House Corr of Birch were joined in marriage.", 2, False))
        self.assertEqual(run.state.lists["kin_tie"], [2, -1, 0, -1])

    def test_the_named_cause_is_the_heaviest(self):
        rows = [house("Alder"), house("Bryn"), house("Corr")]
        given = world(*rows, lines={"house:amber:corr": ((1, 1), 900)})
        for over, want in (({"kin_blood": 1000, "kin_luck": 0}, ("the old blood it shows", "house:amber:corr")),
                           ({"kin_blood": 0, "kin_luck": 1000}, ("by chance", None))):
            e = told(play(given, 1, {**EAGER, "strength_step": 1, **over}), "marriage")[0]
            self.assertEqual(e["causes"], [want[0]])
            self.assertIn(want[1] or e["other"], (e["subject"], e["other"]))
            self.assertEqual(e["rank"], 3)               # a match within a realm is a small thing

    def test_contact_is_read_where_there_is_one_and_a_war_forbids_the_match(self):
        rows, met, war = [house("Alder"), house("Dace", 4)], [0] * 64, [0] * 256
        met[4] = 1
        war[4 * 4] = 9
        joined = lambda **more: len(told(play(world(*rows), 10, EAGER, others=more), "marriage"))
        self.assertEqual(joined(contact=lambda y: [0] * 64), 0)
        self.assertEqual(joined(contact=lambda y: met), 1)
        self.assertEqual(joined(contact=lambda y: met, war_now=lambda y: war), 0)

    def test_a_tie_ends_with_its_years_or_with_a_house(self):
        rows, seen = [house("Alder"), house("Bryn")], {}
        run = play(world(*rows), 30, {**EAGER, "kin_span": 10},
                   each=lambda y, got: seen.update({y: got["kin_since"][0]}))
        self.assertEqual([e["year"] for e in told(run, "marriage")], [1, 12, 23])
        self.assertEqual((seen[11], seen[12]), (1, 12))
        run = play(world(*rows), 20, {**EAGER, "kin_span": 50}, rule("pin", 9, houses.OVER, "house:amber:bryn"))
        self.assertEqual((run.state.lists["kin_tie"], run.state.lists["house_stage"][1]), ([-1, -1], houses.ENDED))

    def test_a_held_house_is_let_alone_and_the_dm_may_join_any_two(self):
        rows = [house("Alder", held=True), house("Bryn"), house("Dace", 4)]
        self.assertEqual(told(play(world(*rows), 50, EAGER), "marriage"), [])
        pin = rule("pin", 7, "marriage", "house:elm:dace", "house:amber:alder", line="Dace wed Alder.")
        run = play(world(*rows), 20, EAGER, pin)
        e = told(run, "marriage")
        self.assertEqual([(x["year"], x["line"], x["causes"], x["rank"]) for x in e],
                         [(7, "Dace wed Alder.", ["the DM's pin"], 1)])
        self.assertEqual((run.state.lists["kin_tie"], run.faults), ([2, -1, 0], []))

    def test_a_pin_breaks_an_older_tie_and_one_that_cannot_be_is_noted(self):
        rows = [house("Alder"), house("Bryn"), house("Dace", 4)]
        run = play(world(*rows), 6, EAGER, rule("pin", 5, "marriage", "house:amber:alder", "house:elm:dace"))
        self.assertEqual(run.state.lists["kin_tie"], [2, -1, 0])
        run = play(world(*rows), 6, EAGER, rule("pin", 5, "marriage", "house:amber:alder", "house:amber:nobody"))
        self.assertIn("nothing in the world as it was brought it about", run.notes[5][0])
        self.assertEqual(run.state.lists["kin_tie"], [1, 0, -1])

    def test_a_drop_holds_the_pair_whichever_of_them_seeks(self):
        drop = rule("drop", 1, "marriage", "house:amber:alder", "house:amber:bryn", until=20)
        run = play(world(house("Alder"), house("Bryn")), 30, EAGER, drop)
        self.assertEqual(([e["year"] for e in told(run, "marriage")], run.faults), ([21], []))

    def test_relations_reads_a_marriage_between_two_realms_in_its_opinion(self):
        given = world(house("Alder"), house("Bryn", 1))
        run = play(given, 5, EAGER)
        got = kin.ties(given, run.state.lists)
        self.assertEqual(got, [{"kind": "marriage", "a": "Amber", "b": "Birch", "since": 1, "until": 61}])
        between = {"realms": given["realms"], "ties": got}
        n = relations.numbers()
        self.assertEqual(relations.opinion(between, relations.lists(between), 5, n, "Birch", "Amber"),
                         (n["op_marriage"], [("a marriage tie", n["op_marriage"])]))
        self.assertEqual(kin.ties(world(house("Alder"), house("Bryn")), play(
            world(house("Alder"), house("Bryn")), 5, EAGER).state.lists), [])


class KinBlood(unittest.TestCase):
    ALDER = "house:amber:alder"

    def line(self, halves, mean, years=600, over=None, seed=7, rulings=None, rows=None, **lines):
        """A house alone with this blood: its halves and means at the end of each year, and the run."""
        seen = {}
        run = play(world(*(rows or [house("Alder")]), lines={self.ALDER: (halves, mean), **lines}), years,
                   {**NEVER, **(over or {})}, rulings, seed,
                   each=lambda y, got: seen.update({y: (tuple(got["kin_half"]), tuple(got["kin_mean"]),
                                                        tuple(got["house_band"]))}))
        self.assertEqual(run.faults, [])
        return seen, run

    def test_a_line_that_weds_only_its_own_and_is_all_of_the_blood_keeps_it(self):
        seen, run = self.line((1, 1), 1000, over={"kin_own": 1000})
        self.assertEqual({s[0] for s in seen.values()}, {(1, 1)})
        self.assertGreater(run.state.lists["house_band"][0], 20)
        self.assertEqual(told(run, kin.BACK), [])        # it never left, so it does not return

    def test_with_strangers_only_it_is_gone_and_does_not_return(self):
        seen, run = self.line((1, 1), 1000, over={"kin_own": 0})
        self.assertEqual((seen[600][0], told(run, kin.BACK)), ((0, 0), []))
        self.assertEqual({sum(s[0]) for s in seen.values()}, {2, 1, 0})

    def test_it_hides_and_returns_and_each_return_is_told_once(self):
        back = 0
        for seed in range(4):
            seen, run = self.line((1, 1), 500, seed=seed)
            turns = [y for y in range(2, 601) if seen[y][2] != seen[y - 1][2]]
            self.assertTrue(all(seen[y][0] == seen[y - 1][0] for y in range(2, 601) if y not in turns))
            for e in told(run, kin.BACK):
                self.assertEqual((seen[e["year"]][0], e["rank"], e["fit"]), ((1, 1), 2, False))
                self.assertLess(sum(seen[e["year"] - 1][0]), 2)
                self.assertEqual(e["subject"], f"head:{self.ALDER}:{seen[e['year']][2][0]}")
                back += 1
        self.assertGreater(back, 3)

    def test_a_dropped_return_leaves_the_gift_hidden(self):
        own = {"kin_own": 1000}
        _, run = self.line((1, 0), 500, over=own)
        e = told(run, kin.BACK)[0]
        seen, run = self.line((1, 0), 500, over=own, rulings=rule("drop", 1, kin.BACK, e["subject"], until=600))
        self.assertEqual(seen[e["year"]][0], (1, 0))
        self.assertNotIn(e["subject"], [x["subject"] for x in told(run, kin.BACK)])

    def test_a_pinned_return_happens_in_any_house(self):
        head = f"head:{self.ALDER}:0"
        seen, run = self.line((0, 0), 0, 6, rulings=rule("pin", 5, kin.BACK, head, line="The blood woke."))
        self.assertEqual((seen[4][0], seen[5][0]), ((0, 0), (1, 1)))
        self.assertEqual([(e["line"], e["causes"]) for e in told(run, kin.BACK)],
                         [("The blood woke.", ["the DM's pin"])])

    def test_a_marriage_breeds_by_magic_s_own_rules(self):
        bryn = "house:birch:bryn"
        seen, run = self.line((1, 1), 900, 40, {"kin_wed": 1000, "kin_span": 200},
                              rows=[house("Alder"), house("Bryn", 1)], **{bryn: ((0, 0), 100)})
        year = next(y for y in range(2, 41) if seen[y][2][0] != seen[y - 1][2][0])
        was, now = seen[year - 1], seen[year]            # the traits in order: far sight, old blood
        means = lambda row, h: {"far sight": row[1][2 * h], "old blood": row[1][2 * h + 1]}
        one, two = means(was, 0), means(was, 1)
        wed = {k: (one[k] + two[k]) // 2 for k in one}
        self.assertEqual(means(now, 0), blood.breed(one, wed, {"traits": OLD["traits"]}))
        head = f"head:{self.ALDER}:{now[2][0]}"
        self.assertEqual(now[0][:2], powers.child(was[0][:2], was[0][2:], 7, year, head))

    def test_a_younger_line_begins_with_the_elder_s_blood_and_a_held_house_is_not_bred(self):
        rows = [house("Alder"), house("Bryn", parent="Alder", founded=3)]
        seen, _ = self.line((1, 0), 700, 4, rows=rows)
        self.assertEqual((seen[2][0], seen[3][0]), ((1, 0, 0, 0), (1, 0, 1, 0)))
        self.assertEqual(seen[3][1], (0, 700, 0, 700))
        seen, run = self.line((1, 0), 700, 300, rows=[house("Alder", held=True)])
        self.assertEqual(({s[:2] for s in seen.values()}, told(run, kin.BACK)), ({((1, 0), (0, 700))}, []))

    def test_bad_blood_is_refused_by_name(self):
        line = lambda **more: {**OLD, "lines": {self.ALDER: {"halves": [0, 1], **more}}}
        tied = {"old blood": {"inherit": 1, "ties": {"luck": 5}}}
        for given, word in ((5, "kin must be one"), ({**OLD, "old": "luck"}, "old must name one of its traits"),
                            ({**OLD, "traits": {"old blood": {"inherit": 1200}}}, "the trait 'old blood' needs"),
                            ({**OLD, "traits": tied}, "ties to other traits"),
                            ({**OLD, "lines": {"house:amber:nobody": {}}}, "house:amber:nobody is not a house"),
                            (line(halves=[1, 2]), "alder needs halves"),
                            (line(means={"luck": 5}), "alder needs halves")):
            with self.assertRaisesRegex(ValueError, "^the blood of the world: .*" + word):
                kin.steps({**world(house("Alder")), "kin": given})
        plain = {k: v for k, v in world(house("Alder"), house("Bryn")).items() if k != "kin"}
        self.assertEqual((play(plain, 60, EAGER).faults, kin.lists(plain)["kin_mean"]), ([], []))    # no blood at all


class KinCauses(unittest.TestCase):
    HEAD = "head:house:amber:alder:0"

    def fall(self, rulings=None, sky=None, year=5, **others):
        """The head of Alder is cut short by the DM's pin in `year`, with these lists in the world."""
        rulings = rulings or book()
        rulings.add("pin", year, "a reason", "2026-12-24", event=houses.FALL, subject=self.HEAD, line="The head fell.")
        run = play(world(house("Alder"), house("Corr", 1)), year + 1, NEVER, rulings, sky=sky,
                   others={name: (lambda y, row=row: row) for name, row in others.items()})
        self.assertEqual((run.faults, len(told(run, houses.FALL))), ([], 1))
        return told(run, kin.WHY), run.state.lists["kin_why"]

    def test_each_cause_is_named_and_the_weightiest_first(self):
        at = lambda p, n, plain=0, size=24: [n if i == p else plain for i in range(size)]
        given = {"siege": at(1, 40), "war_now": at(4, 9, size=256), "sick": at(2, 3), "ill": at(0, 12),
                 "yield": [600] * 3 + [1000] * 21}
        for names, place in ((("siege", "war_now", "sick", "yield"), 1), (("war_now", "sick", "yield"), 2),
                             (("sick", "yield"), 3), (("ill",), 3), (("yield",), 4)):
            got, counted = self.fall(**{name: given[name] for name in names})
            self.assertEqual([(e["subject"], e["causes"], e["rank"], e["fit"]) for e in got],
                             [(self.HEAD, [kin.CAUSES[place - 1][0]], 3, False)], names)
            self.assertEqual(counted, [int(i == place) for i in range(6)])
        self.assertEqual(got[0]["line"],
                         "The head of House Alder of Amber died before their time in a year of lean harvest.")

    def test_another_realm_s_trouble_is_no_cause_and_chance_is_only_counted(self):
        far = [0] * 3 + [9] * 21
        got, counted = self.fall(siege=far, sick=far, **{"yield": [1000] * 3 + [100] * 21})
        self.assertEqual((got, counted), ([], [1, 0, 0, 0, 0, 0]))
        self.assertEqual(self.fall(), ([], [1, 0, 0, 0, 0, 0]))

    def test_an_eclipse_is_the_weather_s_own(self):
        every = weather.DEFAULTS["weather_dark_every"]
        for year, want in ((every, [0, 0, 0, 0, 0, 1]), (every - 1, [1, 0, 0, 0, 0, 0])):
            self.assertEqual(self.fall(sky={"weather_dark_every": every}, year=year)[1], want)

    def test_the_dm_s_own_word_on_why_and_a_drop(self):
        pin = rule("pin", 5, kin.WHY, self.HEAD, line="Poison, it was said.")
        got, counted = self.fall(pin, sick=[1] * 24)
        self.assertEqual((got[0]["line"], got[0]["causes"], counted[3]),
                         ("Poison, it was said.", ["the DM's pin", "a sickness in the realm"], 1))
        self.assertEqual(self.fall(rule("drop", 5, kin.WHY, self.HEAD), sick=[1] * 24), ([], [0] * 6))

    def test_keeping_any_event_as_it_was_offered_changes_no_list(self):
        rows, sick = [house("Alder"), house("Corr", 1), house("Dace", 1), house("Holt", 2)], {"sick": lambda y: [1] * 24}
        given = world(*rows, lines={f"house:{key}": ((1, 0), 900) for key in
                                    ("amber:alder", "birch:corr", "birch:dace", "cedar:holt")})
        over = {"fall": 300, "heirs_none": 250, "heirs_one": 100, "heirs_two": 100, "kin_wed": 40, "kin_own": 1000}
        seen, kinds = {}, set()
        plain = play(given, 150, over, others=sick,
                     each=lambda y, got: seen.update({y: {k: list(got[k]) for k in sorted(got)}}))
        for e in plain.told():
            kept = rule("keep", e["year"], e["kind"], e["subject"], e["other"], line=e["line"])
            got = play(given, e["year"], over, kept, others=sick)
            self.assertEqual((got.state.lists, got.faults), (seen[e["year"]], []), e["line"])
            falls = {x["year"] for x in told(got, kin.WHY)}
            kinds |= {e["kind"], (e["kind"], e["year"] in falls)}
        self.assertLessEqual({kin.WED, kin.BACK, kin.WHY, (houses.OVER, True)}, kinds)

    def test_a_natural_end_is_never_explained(self):
        run = play(world(house("Alder")), 300, NEVER, others={"sick": lambda y: [1] * 24})
        self.assertGreater(len(told(run, houses.END)), 8)
        self.assertEqual((told(run, kin.WHY), sum(run.state.lists["kin_why"])), ([], 0))
        head = told(run, houses.END)[0]
        early = play(world(house("Alder")), 6, NEVER, rule("pin", 5, houses.END, head["subject"]),
                     others={"sick": lambda y: [1] * 24})
        self.assertEqual((len(told(early, houses.END)), told(early, kin.WHY)), (1, []))

    def test_three_hundred_years_one_reason_a_fall_beside_the_houses_own(self):
        seen, sick = {}, lambda y: [int(y % 3 == 0)] * 24
        run = play(kin.made_up(), 300, {"fall": 300, "kin_wed": 40}, others={"sick": sick},
                   each=lambda y, got: seen.update({y: list(got["kin_why"])}))
        self.assertEqual(run.faults, [])
        fell = {(e["subject"], e["year"]) for e in told(run, houses.FALL)}
        why = [(e["subject"], e["year"]) for e in told(run, kin.WHY)]
        self.assertEqual(sorted(why), sorted(f for f in fell if f[1] % 3 == 0))
        self.assertEqual((sum(seen[300]), seen[300][3]), (len(fell), len(why)))
        self.assertGreater(len(why), 10)

    def test_the_same_twice_in_any_process_and_the_command(self):
        code = ("import tests.worldengine.test_world_kin as t; "
                "print(t.play(t.kin.made_up(), 90).chain[90])")
        here = play(kin.made_up(), 90).chain[90]
        self.assertEqual([fresh_python(self, code, "", seed) for seed in (1, 2)], [here, here])
        done, out, err = captured(kin.main, ["--years", "90"])
        self.assertEqual((done, err), (0, ""))
        for word in ("Free: no model is called", "world_kin is on", "found 0 faults"):
            self.assertIn(word, out)
        self.assertEqual(captured(kin.main, ["--years", "0"])[0], 1)


if __name__ == "__main__":
    unittest.main()
