"""A war's fronts (block N2 fronts.py): soldiers split over borders by a filled table. Every war here is made up:
no map is read, no model is asked, and nothing is written."""
import ast
import itertools
import unittest

from .helpers import ROOT, captured
from .test_living_hexes import clean
from .test_world_turn import refused

from worldengine import chance, fronts, land

N = fronts.FRONTS_DEFAULTS


def front(worth, foe, feeds=99, kind="open"):
    return {"worth": worth, "foe": foe, "feeds": feeds, "kind": kind}


def worth_won(given, sent, table=fronts.WINS):
    """The plain total of worth times chance, with no limit for thin hopes: what every split is judged by."""
    return sum(f["worth"] * fronts.chance_of(s, f["foe"], table[f["kind"]]) for f, s in zip(given, sent))


def war(i, most=5):
    """The i-th made-up war: (units, fronts), the soldiers from two fifths to nearly twice what the enemy has."""
    pick = lambda what, k, low, high: low + chance.pick(77, what, i, k, of=high - low + 1)
    kinds = sorted(land.KINDS)
    given = [front(pick("worth", k, 1, 100), pick("foe", k, 2, 20), pick("feeds", k, 6, 40),
                   kinds[pick("kind", k, 0, 5)]) for k in range(pick("many", 0, 2, most))]
    return sum(f["foe"] for f in given) * pick("units", 0, 400, 1800) // 1000, given


def by_rule(units, given, weights):
    """A simple split: by weights, no front past what it feeds."""
    return [min(s, f["feeds"]) for s, f in zip(land.share(units, weights), given)]


class FrontsSplit(unittest.TestCase):
    refused = refused

    def test_the_file_is_clean_and_reaches_the_battle_only_to_make_its_table(self):
        path = ROOT / "fronts.py"
        self.assertEqual(clean(path), [])
        tree = ast.parse(path.read_text(encoding="utf-8"))
        top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
        self.assertNotIn("battle", [a.name for n in top for a in n.names])

    def test_the_table_covers_every_ground_and_never_falls(self):
        self.assertLessEqual({*land.KINDS, "walls"}, set(fronts.WINS))
        for kind, row in sorted(fronts.WINS.items()):
            self.assertEqual((len(row), row[0]), (len(fronts.SHARES), 0), kind)
            self.assertEqual(list(row), sorted(row))
            self.assertLessEqual(row[-1], 1000)

    def test_a_figure_of_the_table_is_what_the_battle_gives(self):
        """One cell fought again. If this fails the battle's numbers have moved: python -m worldengine.fronts --table."""
        from worldengine import magic
        from worldengine import battle
        r, system, two = battle.rules(), magic.load(), battle.army("the second army", defends=True)
        one = battle.army("the first army", [["heavy_foot", 30]])
        won = sum(battle.fight(one, two, r, system, 5000 + i, land="open")["winner"] == 0 for i in range(160))
        self.assertEqual(won * 1000 // 160, fronts.WINS["open"][fronts.SHARES.index(1500)])

    def test_a_chance_is_read_off_by_straight_lines(self):
        row = fronts.WINS["open"]
        self.assertEqual(fronts.chance_of(10, 10, row), 425)
        self.assertEqual(fronts.chance_of(21, 20, row), 425 + (487 - 425) * 50 // 100)
        self.assertEqual(fronts.chance_of(90, 10, row), 950)
        self.assertEqual([fronts.chance_of(a, b, row) for a, b in ((0, 5), (0, 0), (1, 0))], [0, 0, 1000])

    def test_no_split_there_is_does_better(self):
        """Against every split there is, on small wars, thin hopes counted."""
        n = {**N, "front_poor": 0}
        for i in range(25):
            units, given = war(i, most=3)
            units = min(units, 14)
            sent, why = fronts.split(units, given, fronts.WINS, n)
            best = max(worth_won(given, way) for way in itertools.product(range(units + 1), repeat=len(given))
                       if sum(way) <= units and all(s <= f["feeds"] for s, f in zip(way, given)))
            self.assertEqual(worth_won(given, sent), best, i)
            self.assertEqual(len(why), len(given))

    def test_it_beats_an_even_split_and_a_split_by_worth(self):
        better, count = [0, 0], 300
        for i in range(count):
            units, given = war(1000 + i)
            sent, _ = fronts.split(units, given, fronts.WINS, {**N, "front_poor": 0})
            got = worth_won(given, sent)
            for k, weights in enumerate(([1] * len(given), [f["worth"] for f in given])):
                plain = worth_won(given, by_rule(units, given, weights))
                self.assertGreaterEqual(got, plain, i)
                better[k] += got > plain
        self.assertGreaterEqual(min(better), count * 6 // 10, better)

    def test_as_shipped_it_still_beats_both_and_feeds_nobody_in_piecemeal(self):
        better, count, thin, every = [0, 0], 300, 0, 0
        for i in range(count):
            units, given = war(2000 + i)
            sent, _ = fronts.split(units, given)
            for k, weights in enumerate(([1] * len(given), [f["worth"] for f in given])):
                better[k] += worth_won(given, sent) > worth_won(given, by_rule(units, given, weights))
            thin += sum(3 * s > f["foe"] and 5 * s < 4 * f["foe"] for s, f in zip(sent, given))
            every += len(given)
        self.assertGreaterEqual(min(better), count * 6 // 10, better)
        self.assertLess(thin * 20, every)

    def test_with_the_enemy_guessed_wrong_by_half_it_still_beats_an_even_split(self):
        better = worse = 0
        for i in range(300):
            units, given = war(3000 + i)
            wrong = [{**f, "foe": f["foe"] * (3 if chance.pick(5, "wrong", i, k, of=2) else 1) // 2}
                     for k, f in enumerate(given)]
            sent, _ = fronts.split(units, wrong)
            mine, plain = worth_won(given, sent), worth_won(given, by_rule(units, given, [1] * len(given)))
            better, worse = better + (mine > plain), worse + (mine < plain)
        self.assertGreater(better, worse, (better, worse))

    def test_no_front_gets_more_than_it_feeds_and_none_are_made(self):
        for i in range(100):
            units, given = war(4000 + i)
            for screen in (0, 2):
                sent, _ = fronts.split(units, given, fronts.WINS, {**N, "front_screen": screen})
                self.assertLessEqual(sum(sent), units)
                self.assertTrue(all(0 <= s <= f["feeds"] for s, f in zip(sent, given)))

    def test_each_reason_by_hand(self):
        given = [front(900, 10), front(500, 60), front(5, 10), front(700, 4, feeds=0), front(300, 4, feeds=4)]
        sent, why = fronts.split(34, given)
        self.assertEqual((sent, why), ([30, 0, 0, 0, 4], [fronts.SENT, fronts.STRONG, fronts.OTHER, fronts.UNFED,
                                                          fronts.FED]))
        self.assertTrue(all(why[i].startswith("given up") for i, s in enumerate(sent) if not s))
        self.assertFalse(any(ch.isdigit() for line in why for ch in line))
        sent, why = fronts.split(33, [front(900, 10), front(5, 40)], fronts.WINS, {**N, "front_screen": 2})
        self.assertEqual((sent, why), ([30, 2], [fronts.SENT, fronts.SCREEN]))       # one stays home: it adds nothing
        self.assertEqual(fronts.split(6, [front(9, 12)]), ([6], [fronts.SOME]))      # a thin hope, where all are thin

    def test_nobody_to_send_nothing_to_hold_and_nobody_there(self):
        self.assertEqual(fronts.split(0, [front(9, 9)]), ([0], [fronts.STRONG]))
        self.assertEqual(fronts.split(9, []), ([], []))
        self.assertEqual(fronts.split(9, [front(5, 0)]), ([1], [fronts.SENT]))
        self.assertEqual(fronts.split(9, [front(0, 5)])[0], [0])

    def test_a_guess_is_wrong_by_no_more_than_the_blur(self):
        for draw in range(0, 4000, 7):
            self.assertTrue(850 <= fronts.guess(1000, 10, draw, N) <= 1150)
            self.assertTrue(500 <= fronts.guess(1000, 400, draw, N) <= 1500)
        self.assertEqual(fronts.guess(1000, 0, 12345, N), 1000)

    def test_what_is_refused(self):
        self.refused("0 to 1,000 units", lambda: fronts.split(1001, []))
        self.refused("0 to 1,000 units", lambda: fronts.split(True, []))
        for bad in ({"worth": -1}, {"foe": 1.5}, {"feeds": None}, {"kind": "sky"}):
            self.refused("a front needs worth", lambda: fronts.split(3, [{**front(1, 1), **bad}]))
        self.refused("front_poor must be a whole number from 0 to 1000",
                     lambda: fronts.numbers(ROOT / "nowhere", {"front_poor": 2000}))
        self.assertEqual(fronts.numbers(ROOT / "nowhere"), N)

    def test_the_command_tells_a_made_up_war(self):
        code, out, _ = captured(fronts.main, [])
        self.assertEqual(code, 0)
        self.assertIn("the river towns", out)
        self.assertIn("given up", out)
        self.assertEqual(captured(fronts.main, ["--units", "-1"])[0], 2)


if __name__ == "__main__":
    unittest.main()
