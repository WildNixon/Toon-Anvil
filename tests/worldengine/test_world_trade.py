"""Trade as reach and dependence:
nothing shipped that was not spare, nothing over a crossing that it cannot carry, and a cut way that starves or leaves
unsold. Every world here is made up in the test: no map is read, and no model is asked."""
import unittest

from .helpers import ROOT, TmpCase, captured
from .test_world_turn import bad_numbers, book, shipped

from worldengine import chance, granary, land, trade, turn
from worldengine.state import State


def world(people, room=None, borders=None, realms=None, days=None, **more):
    """Provinces in a row, Ash, Bay, Cole and so on, four days from each to the next, each a realm of its own."""
    names, size = ("Ash", "Bay", "Cole", "Dell", "Eddy", "Ford"), len(people)
    realms = realms or list(range(size))
    houses = [f"The {n} Folk" for n in names[:max(realms) + 1]]
    room = room or people
    return {"realms": houses, "people": [0] * len(houses), "room": [0] * len(houses), "zones": ["the sky"],
            "provinces": [{"name": names[i], "realm": realms[i], "people": people[i], "room": room[i], "kind": "open",
                           "coast": True, "zone": 0} for i in range(size)],
            "borders": [(i, i + 1, 1, "land") for i in range(size - 1)] if borders is None else borders,
            "days": days or [4 * abs(a - b) for a in range(size) for b in range(size)], **more}


def play(w, years=1, over=None, given=None, rulings=None, each=None, seed=7):
    """A run under the yearly checker. `given` holds the lists other modules would write; they stand still here."""
    given = given or {}
    w = {**w, "reads": tuple(sorted(given))}
    edges = trade.bounds(w)
    still = turn.Step("others", lambda hand: None, writes=tuple(sorted(given)))
    run = turn.Run(State(0, {**trade.lists(w), **given}), [still, *trade.steps(w)], seed, trade.numbers(over=over),
                   check=lambda a, b, out, rules: turn.judge(a, b, out, rules, bounds=edges))
    run.to(years, rulings, each=(lambda y: each(y, run)) if each else None)
    return run


def told(run):
    return [(e["year"], e["kind"], e["subject"], e["other"]) for e in run.told()]


class TradeShares(TmpCase):
    def go(self, spare, short, roads, room=(), rounds=1):
        spare, short, room = list(spare), list(short), list(room)
        return trade.shared(spare, short, roads, room, rounds), spare, short, room

    def test_nothing_is_shipped_that_was_not_spare(self):
        # The case the old formula failed: a hundred to spare and twelve hundred wanted ships a hundred.
        sent, spare, short, _ = self.go([100, 0], [0, 1200], [(0, 1, 3, ())])
        self.assertEqual((sent, spare, short), ([100], [0, 0], [0, 1100]))
        self.assertEqual(self.go([0, 0], [0, 1200], [(0, 1, 3, ())])[0], [0])

    def test_the_spare_is_shared_by_need_over_days(self):
        # Needs of 300 and 300, at 2 and 5 days: weights 100 and 50, so 90 goes as 60 and 30.
        sent = self.go([90, 0, 0], [0, 300, 300], [(0, 1, 2, ()), (0, 2, 5, ())])[0]
        self.assertEqual(sent, [60, 30])

    def test_a_buyer_takes_no_more_than_it_lacks_and_the_rest_is_shared_again(self):
        roads = [(0, 1, 0, ()), (0, 2, 9, ())]                       # weights 10 to 9: 100 goes as 53 and 47 at first
        sent, spare, short, _ = self.go([100, 0, 0], [0, 50, 450], roads)
        self.assertEqual((sent, spare), ([50, 47], [3, 0, 0]))
        sent, spare, short, _ = self.go([100, 0, 0], [0, 50, 450], roads, rounds=2)
        self.assertEqual((sent, spare, short), ([50, 50], [0, 0, 0], [0, 0, 400]))
        # Two sellers and one small buyer: it takes 10 in all, from each by what it offered.
        sent, spare, _, _ = self.go([30, 10, 0], [0, 0, 10], [(0, 2, 1, ()), (1, 2, 1, ())])
        self.assertEqual((sent, spare), ([8, 2], [22, 8, 0]))

    def test_a_crossing_carries_what_it_can_and_every_load_is_cut_alike(self):
        roads = [(0, 2, 1, (0, 1)), (1, 2, 1, (1,))]
        sent, spare, short, room = self.go([60, 30, 0], [0, 0, 900], roads, [1000, 30])
        self.assertEqual((sent, room, spare), ([20, 10], [980, 0], [40, 20, 0]))
        self.assertEqual(self.go([60, 30, 0], [0, 0, 900], roads, [0, 90])[0], [0, 30])   # a shut one stops its own

    def test_numbering_the_places_otherwise_changes_nothing(self):
        spare, short = [700, 0, 0, 500], [0, 310, 620, 0]
        roads = [(s, d, 2 + s + d, (0,) if s else (0, 1)) for s in (0, 3) for d in (1, 2)]
        plain, turned = self.go(spare, short, roads, [800, 350], 3), [3, 2, 1, 0]
        other = self.go(spare[::-1], short[::-1], [(turned[s], turned[d], n, over) for s, d, n, over in roads],
                        [800, 350], 3)
        self.assertEqual(plain[0], other[0])
        self.assertEqual((plain[1], plain[2]), (other[1][::-1], other[2][::-1]))

    def test_no_seed_makes_goods_or_overfills_a_crossing(self):
        for seed in range(150):
            dice = lambda *keys, of: chance.pick(seed, *keys, of=of)
            spare = [dice("spare", i, of=500) * (i < 4) for i in range(8)]
            short = [dice("short", i, of=900) * (i > 3) for i in range(8)]
            roads = [(s, d, dice("days", s, d, of=20), tuple(c for c in range(3) if dice("over", s, d, c, of=2)))
                     for s in range(4) for d in range(4, 8) if dice("road", s, d, of=4)]
            room = [dice("room", c, of=700) for c in range(3)]
            sent, left, lack, still = self.go(spare, short, roads, room, 3)
            self.assertGreaterEqual(min(sent + left + lack + still), 0)
            for i in range(8):
                self.assertEqual(spare[i] - left[i], sum(n for n, r in zip(sent, roads) if r[0] == i))
                self.assertEqual(short[i] - lack[i], sum(n for n, r in zip(sent, roads) if r[1] == i))
            for c in range(3):
                self.assertEqual(room[c] - still[c], sum(n for n, r in zip(sent, roads) if c in r[3]))

    def test_the_ways_are_the_shortest_over_the_borders(self):
        # A ring of four: 0-1-2-3 at four days each, and 0-3 at nine by sea: 0 to 3 goes by sea, 0 to 2 by land.
        rows = [(0, 1, 2, "land"), (0, 3, 1, "sea"), (1, 2, 2, "land"), (1, 2, 1, "sea"), (2, 3, 2, "land")]
        days = [0, 4, 8, 9, 4, 0, 4, 8, 8, 4, 0, 4, 9, 8, 4, 0]
        w = world([1] * 4, borders=rows, days=days)
        self.assertEqual(trade.crossings(w), [(0, 1, 2, 0), (0, 3, 0, 1), (1, 2, 2, 1), (2, 3, 2, 0)])
        got = trade.ways(w)
        self.assertEqual((got[0, 3], got[0, 2], got[3, 1]), ((9, (1,), ()), (8, (0, 2), (1,)), (8, (3, 2), (2,))))
        lone = world([1] * 3, borders=[(0, 1, 1, "land")])           # days are known, but no border leads there
        self.assertEqual(sorted(trade.ways(lone)), [(0, 1), (1, 0)])

    def test_the_file_the_switch_and_the_numbers(self):
        shipped(self, trade, ("argparse", "heapq", "sys"), exact=True)
        bad_numbers(self, trade, (
                ('{"trade_reach": 2, "trade_reach": 3}', "world_trade.json: trade_reach is written twice"),
                ('{"tax": 1}', "world_trade.json: tax is not a number this file has"),
                ('{"trade_rounds": 0}', "world_trade.json: trade_rounds must be a whole number from 1"),
                ('{"trade_want": 600}', "trade_want is more than trade_keep")))

    def test_a_bad_material_is_refused_by_name(self):
        good = {"name": "soft tin", "from": [0], "makes": 5, "wants": 1}
        for bad, word in (({"name": "tin 2"}, "a material needs a name"), ({"from": [7]}, "soft tin: from must be"),
                          ({"from": [0, 0]}, "different provinces"), ({"makes": -1}, "soft tin: makes must be"),
                          ({"wants": True}, "soft tin: wants must be")):
            with self.assertRaisesRegex(ValueError, word):
                trade.steps(world([1, 1], goods=[{**good, **bad}]))
        with self.assertRaisesRegex(ValueError, "a material needs a name"):
            trade.lists(world([1, 1], goods=[good, good]))


class TradeYear(unittest.TestCase):
    # Ash has 1,000 people and 2,000 in store, so 1,500 to spare; Bay has 1,000 and nothing, so it lacks 250.
    STORE = {"pop": [1000, 1000], "store": [2000, 0]}

    def test_a_year_worked_by_hand(self):
        got = play(world([1000, 1000]), given=self.STORE).state.lists
        self.assertEqual(got["landed"], [-250, 246])                 # four days on the road lose 16 in the thousand
        self.assertEqual((got["trade_lost"], got["trade_unsold"], got["trade_lack"]), ([4], [1250], [0]))
        self.assertEqual((got["lean_on"], got["trade_leans"], got["trade_carried"]), ([-1, 0], [-1, 0], [250]))
        thin = play(world([1000, 1000]), over={"trade_land": 100}, given=self.STORE, years=3).state.lists
        self.assertEqual((thin["landed"], thin["trade_unsold"], thin["trade_lack"]), ([-100, 99], [1400], [150]))
        self.assertEqual(thin["trade_carried"], [300])               # three years of all the crossing carries
        far = play(world([1000, 1000]), over={"trade_reach": 3}, given=self.STORE).state.lists
        self.assertEqual((far["landed"], far["lean_on"], far["trade_lack"]), ([0, 0], [-1, -1], [250]))

    def test_with_no_store_the_harvest_less_the_eating_stands_for_it(self):
        w = world([1000, 1000], room=[2000, 900])
        self.assertEqual(play(w).state.lists["landed"], [-350, 345])                 # Ash has 500 over, Bay lacks 350
        poor = play(w, given={"yield": [700, 1000]}).state.lists                     # 1,400 less 1,000 is under the 500
        self.assertEqual((poor["landed"], poor["trade_lack"]), ([0, 0], [350]))

    def test_a_material_goes_from_its_sources_to_those_who_want_it(self):
        tin = {"name": "soft tin", "from": [0], "makes": 100, "wants": 30}
        w = world([1000, 1000, 1000], goods=[tin])
        got = play(w, given={"store": [400, 400, 400]}).state.lists  # food enough for all, and none to sell
        self.assertEqual((got["landed"], got["trade_lost"]), ([0, 0, 0], [0]))
        self.assertEqual((got["trade_unsold"], got["trade_lack"]), ([0, 10], [0, 0]))   # 100, less 30 for each
        self.assertEqual((got["lean_on"], got["trade_leans"]), ([-1, 0, 0], [-1, -1, -1]))
        self.assertEqual(got["trade_carried"], [60, 30])
        full = play(w, over={"trade_land": 100, "trade_want": 500}, given={"store": [2000, 0, 400]}).state.lists
        # Food goes first and fills the crossing, all but the one lost in rounding: the tin stays at home.
        self.assertEqual((full["landed"][0], full["trade_unsold"][1], full["trade_lack"][1]), (-99, 70, 60))

    def test_only_realms_that_can_reach_each_other_trade(self):
        self.assertEqual(play(world([9, 9]), given={**self.STORE, "contact": [0] * 4}).state.lists["landed"], [0, 0])
        for one_way in ([0, 1, 0, 0], [0, 0, 1, 0]):
            got = play(world([9, 9]), given={**self.STORE, "contact": one_way}).state.lists
            self.assertEqual(got["landed"], [-250, 246])
        one_realm = {**self.STORE, "contact": [0]}                   # within a realm no contact is asked for
        self.assertEqual(play(world([9, 9], realms=[0, 0]), given=one_realm).state.lists["landed"], [-250, 246])
        self.assertEqual(play(world([9, 9]), given={**self.STORE, "holder": [1, 1], "contact": [0] * 4}).state.lists[
            "landed"], [-250, 246])                                  # and who holds a province is read this year

    def test_war_an_embargo_and_an_enemy_on_the_way_shut_it(self):
        war = [0] * 16
        war[4 * (0 * 2 + 1)] = 9
        shut = play(world([9, 9]), given={**self.STORE, "war_now": war}).state.lists
        self.assertEqual((shut["landed"], shut["trade_unsold"], shut["trade_lack"]), ([0, 0], [1500], [250]))
        ban = {"kind": "embargo", "a": "The Bay Folk", "b": "The Ash Folk", "since": 0, "until": None}
        self.assertEqual(play(world([9, 9], ties=[ban]), given=self.STORE).state.lists["landed"], [0, 0])
        ended = {**self.STORE, "tie_closed": [0, 0, 2, 0]}           # Bay's embargo on Ash was ended by a war
        self.assertEqual(play(world([9, 9], ties=[ban]), given=ended).state.lists["landed"], [-250, 246])
        row, three = {"pop": [1000, 0, 1000], "store": [2000, 0, 0]}, [0] * 36
        self.assertEqual(play(world([9] * 3), given=row).state.lists["landed"], [-250, 0, 242])
        three[4 * (1 * 3 + 2)] = 9                                   # Bay is at war with Cole, and lies between
        self.assertEqual(play(world([9] * 3), given={**row, "war_now": three}).state.lists["landed"], [0, 0, 0])

    def test_it_is_told_when_a_province_comes_to_live_on_another_realm_and_when_that_ends(self):
        ban = {"kind": "embargo", "a": "The Ash Folk", "b": "The Bay Folk", "since": 20, "until": 30}
        run = play(world([9, 9], ties=[ban]), 60, given=self.STORE)
        self.assertEqual(told(run), [(1, trade.FED, "Bay", "Ash"), (20, trade.CUT, "Bay", "Ash")])
        first, cut = run.told()
        self.assertEqual((first["rank"], first["line"]), (
            2, "Bay can no longer feed itself, and lives on food from Ash."))
        self.assertEqual((cut["causes"], cut["line"]), (["an embargo between The Ash Folk and The Bay Folk"], (
            "Food from Ash no longer comes to Bay: an embargo stands between The Ash Folk and The Bay Folk.")))
        again = play(world([9, 9], ties=[ban]), 60, {"trade_quiet": 30}, self.STORE)
        self.assertEqual([(e["year"], e["rank"]) for e in again.told()], [(1, 2), (20, 2), (31, 3)])
        self.assertEqual(told(play(world([9, 9], realms=[0, 0]), 9, given=self.STORE)), [])   # its own realm feeds it
        self.assertEqual(told(play(world([9, 9]), 9, {"trade_heavy": 251}, self.STORE)), [])  # too little to live on

    def test_a_drop_leaves_the_world_without_it(self):
        ban = {"kind": "embargo", "a": "The Ash Folk", "b": "The Bay Folk", "since": 20, "until": 30}
        b = book()
        b.add("drop", 1, "Bay feeds itself.", "2026-12-24", event=trade.FED, subject="Bay", until=5)
        b.add("drop", 20, "The grain gets through.", "2026-12-24", event=trade.CUT, subject="Bay", until=24)
        seen = {}
        run = play(world([9, 9], ties=[ban]), 40, given=self.STORE, rulings=b,
                   each=lambda y, r: seen.update({y: r.state.lists["landed"][1]}))
        self.assertEqual([seen[y] for y in (1, 5, 6, 19, 20, 24, 25, 30, 31)], [0, 0, 246, 246, 246, 246, 0, 0, 246])
        self.assertEqual((told(run), run.faults), ([(6, trade.FED, "Bay", "Ash"), (25, trade.CUT, "Bay", "Ash")], []))

    def test_a_pin_cuts_the_trade_in_the_dm_s_own_words(self):
        b = book()
        b.add("pin", 8, "The DM says so.", "2026-12-24", event=trade.CUT, subject="Bay",
              line="No carts came that year.")
        seen = {}
        run = play(world([9, 9]), 12, given=self.STORE, rulings=b,
                   each=lambda y, r: seen.update({y: r.state.lists["landed"][1]}))
        self.assertEqual([seen[y] for y in (7, 8, 9)], [246, 0, 246])
        self.assertEqual([(e["line"], e["causes"]) for e in run.told() if e["year"] == 8],
                         [("No carts came that year.", ["the DM's pin"])])
        self.assertEqual((run.faults, [n for y in sorted(run.notes) for n in run.notes[y]]), ([], []))
        b.add("number", 10, "Slower carts.", "2026-12-24", name="trade_want", value=900)
        with self.assertRaisesRegex(ValueError, "a ruling on the numbers of trade: trade_want is more than trade_keep"):
            play(world([9, 9]), 12, given=self.STORE, rulings=b)

    def test_a_cut_kept_just_as_it_was_offered_leaves_the_other_ways_open(self):
        ban = {"kind": "embargo", "a": "The Ash Folk", "b": "The Bay Folk", "since": 20, "until": 30}
        w, given = world([9] * 3, ties=[ban]), {"pop": [1000] * 3, "store": [2000, 0, 900]}
        run, b = play(w, 40, given=given), book()
        cut = next(e for e in run.told() if e["kind"] == trade.CUT)
        b.add("keep", 20, "So ruled.", "2026-12-24", **{k: cut[k] for k in ("subject", "other", "line")}, event=trade.CUT)
        self.assertEqual(play(w, 40, given=given, rulings=b).chain, run.chain)

    def test_the_cause_of_living_on_others_is_true(self):
        for more, cause in (({}, "more mouths than its own fields can feed"),
                            ({"tilled": [0, 200]}, "too little food in its store")):
            run = play(world([1000, 1000], room=[1000, 900]), given={**self.STORE, **more})
            self.assertEqual(run.told()[0]["causes"], [cause])

    def test_with_the_granary_no_food_is_sold_that_is_not_there_when_it_goes(self):
        w = {**granary.made_up(), "reads": ("holder", "yield", "landed", "pop", "store")}
        lists, order, _ = granary.joined(w)
        sent = []

        def check(was, now, out, rules):
            sent.append(now.lists["trade_lost"][0])
            self.assertEqual(sum(now.lists["landed"]), -sent[-1])
            self.assertGreaterEqual(min(s + n for s, n in zip(was.lists["store"], was.lists["landed"])), 0)
            return []
        turn.Run(State(0, {**lists, **trade.lists(w)}), order + trade.steps(w), 3,
                 {**granary.numbers(), **trade.numbers(over={"trade_keep": 250})}, check=check).to(300)
        self.assertGreater(sum(sent), 0)

    def test_three_hundred_years_of_the_made_up_world_balance_every_year(self):
        w, runs = trade.made_up(), []
        cross, most = trade.crossings(w), trade.numbers()

        def each(y, run):
            got = run.state.lists
            self.assertEqual(sum(got["landed"]), -got["trade_lost"][0])              # only the road's share is lost
            for (_a, _b, by_land, by_sea), was, has in zip(cross, before[0], got["trade_carried"]):
                self.assertLessEqual(has - was, by_land * most["trade_land"] + by_sea * most["trade_sea"])
            before[0] = got["trade_carried"]
        for _ in range(2):
            before = [[0] * len(cross)]
            runs.append(play(w, 300, each=each))
        self.assertEqual((runs[0].chain, runs[0].faults), (runs[1].chain, []))
        self.assertGreater(runs[0].state.lists["trade_lost"][0], 0)
        self.assertIn((120, trade.CUT, "Birch seat", "Amber fields"), told(runs[0]))
        self.assertLess(len(runs[0].told()), 20)
        self.assertEqual(turn.judge(State(0, trade.lists(w)), State(1, {**trade.lists(w), "lean_on": [24] * 24}), [],
                                    bounds=trade.bounds(w))[0][:27], "Year 1: lean_on[0] is 24, o")

    def test_the_command_prints_a_plain_account(self):
        code, out, err = captured(trade.main, ["--years", "130"])
        self.assertEqual((code, err), (0, ""))
        for word in ("PROVISIONAL", "lives on food from", "an embargo stands between Amber and Birch", "found: 0"):
            self.assertIn(word, out)
        self.assertEqual(captured(trade.main, ["--years", "0"])[::2], (2, "--years must be 1 or more\n"))


if __name__ == "__main__":
    unittest.main()
