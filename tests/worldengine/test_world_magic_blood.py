"""The edges of magical bloodlines: bounds, rounding, events both ways, trees out of order, numbers refused by
name. Made-up traits, houses and maps only; the magic file is read, never changed. No model is called."""
import copy
import unittest

from . import helpers  # noqa: F401
from worldengine import magic
from worldengine.magic import blood as B
from worldengine.magic import field as F
from .helpers import numbers

TRAITS = {"emberkin": {"favoured_by": {"fire": 1000}, "select": 200, "inherit": 500, "ties": {"hale": -1000}, "apart_at": 500},
          "hale": {"favoured_by": {}, "select": 0, "inherit": 300, "apart_at": 500},
          "glut": {"favoured_by": {"fire": 1000}, "select": 5000, "inherit": 1000, "ties": {"hale": 1000}, "apart_at": 500}}


class WorldBloodlinesEdges(unittest.TestCase):
    def rules(self, **blood):
        r = numbers(blood=blood)
        r["traits"] = copy.deepcopy(TRAITS)
        return r

    def ground(self, w, top=0):
        return F.new(magic.load(), F.grid(w, 1), top, -1100)

    def test_a_share_never_leaves_nothing_to_all_however_hard_the_ground_favours_it(self):
        # favour 5000 on full ground: half the people would become one and three quarters of them
        self.assertEqual(B.spread([500], self.ground(1, 1000), self.rules(change=0, by_magic=0), "glut")[0], [1000])

    def test_the_ground_favours_a_trait_most_where_the_people_are_divided(self):
        r, s = self.rules(change=0, by_magic=0), self.ground(1, 1000)
        self.assertEqual([B.spread([p], s, r, "emberkin")[0] for p in (0, 500, 900, 1000)], [[0], [550], [918], [1000]])

    def test_blight_pulls_toward_half_and_half_by_its_square_and_magic_by_its_sum(self):
        r, s = self.rules(change=0, by_magic=0), self.ground(1)
        s["blight"][0] = 3000  # 50 x 3 x 3 = 450 thousandths of the way from all to nothing
        self.assertEqual((B.spread([1000], s, r, "hale")[0], B.spread([500], s, r, "hale")[0]), ([550], [500]))
        s["blight"][0] = 2000
        self.assertEqual(B.spread([0], s, r, "hale")[0], [200])
        full = self.ground(1, 1000)
        self.assertEqual(B.spread([0], full, self.rules(change=0, by_magic=1), "hale")[0], [len(F.strands(full))])

    def test_wandering_moves_a_place_toward_the_mean_of_those_beside_it(self):
        self.assertEqual(B.spread([0, 100, 1000], self.ground(3), self.rules(change=0, by_magic=0), "hale")[0], [5, 120, 955])

    def test_a_people_that_falls_back_below_the_mark_is_alike_again(self):
        s = self.ground(2)
        share, events = B.spread([600, 0], s, self.rules(change=0, by_magic=0, wander=1000), "hale")
        self.assertEqual((share, [(e["kind"], e["cell"], e["id"]) for e in events]),
                         ([0, 600], [("alike", 0, "alike:-1100:0:hale"), ("apart", 1, "apart:-1100:1:hale")]))
        self.assertEqual(B.spread([600, 600], s, self.rules(change=0, by_magic=0), "hale"), ([600, 600], []))

    def test_rounding_takes_no_side_so_wandering_alone_drains_nothing(self):
        r, pair = self.rules(change=0, by_magic=0), self.ground(2)
        self.assertEqual(B.spread([499, 500], pair, r, "hale")[0], [499, 500])
        share = [1000, 0]
        for _ in range(500):
            share = B.spread(share, pair, r, "hale")[0]
            self.assertEqual(sum(share), 1000, share)
        self.assertEqual(B.spread([1000, 0], pair, r, "hale")[0], [950, 50])
        s, share = F.new(magic.load(), F.grid(5, 5), 0, -1100), [10] * 12 + [0] + [10] * 12
        for _ in range(300):
            share = B.spread(share, s, r, "hale")[0]
        self.assertEqual(share, [10] * 12 + [0] + [10] * 12)  # a gap too small to move a whole part moves nobody, up or down

    def test_a_pull_up_and_a_pull_down_of_the_same_size_move_a_share_by_the_same_size(self):
        s = self.ground(2)
        self.assertEqual(B.spread([200, 800], s, self.rules(change=3, by_magic=0, wander=0), "hale")[0], [201, 799])
        self.assertEqual(B.spread([200, 800], s, self.rules(change=1, by_magic=0, wander=0), "hale")[0], [200, 800])
        self.assertEqual(B.spread([0, 1000], s, self.rules(change=1, by_magic=0, wander=0), "hale")[0], [1, 999])

    def test_breeding_keeps_every_trait_between_nothing_and_all(self):
        r = self.rules()
        self.assertEqual(B.breed({"hale": 50, "emberkin": 900}, {"emberkin": 1000}, r), {"hale": 0, "emberkin": 950})
        self.assertEqual(B.breed({"glut": 0, "hale": 950}, {"glut": 1000}, r), {"glut": 1000, "hale": 1000})

    def test_breeding_up_and_breeding_down_move_a_trait_by_the_same_size(self):
        r = self.rules()
        self.assertEqual((B.breed({"hale": 0}, {"hale": 1000}, r), B.breed({"hale": 1000}, {"hale": 0}, r)), ({"hale": 300}, {"hale": 700}))
        self.assertEqual((B.breed({"hale": 500}, {"hale": 501}, r), B.breed({"hale": 500}, {"hale": 499}, r)), ({"hale": 500}, {"hale": 500}))
        both = {"emberkin": 500, "hale": 500}
        self.assertEqual(B.breed(both, {"emberkin": 503}, r), {"emberkin": 501, "hale": 497})
        self.assertEqual(B.breed(both, {"emberkin": 497}, r), {"emberkin": 499, "hale": 503})

    def test_breeding_a_trait_that_is_not_written_is_refused_by_name(self):
        with self.assertRaisesRegex(ValueError, "no such trait.*moonmark"):
            B.breed({"hale": 50, "moonmark": 900}, {}, self.rules())

    def test_a_family_tree_with_a_child_before_a_parent_is_refused_by_name(self):
        late = {"sire": (None, None), "kid": ("sire", "dam"), "dam": (None, None)}
        with self.assertRaisesRegex(ValueError, "kid is written before a parent"):
            B.inbred(late, "kid")
        with self.assertRaisesRegex(ValueError, "kid is written before a parent"):
            B.kinship(late, "sire", "dam")
        self.assertEqual(B.inbred({"kid": ("a stranger", "another")}, "kid"), 0)  # parents named but not written are no known kin

    def test_the_textbook_marriages_cost_what_the_textbook_says(self):
        tree = {k: (None, None) for k in ("g1", "g2", "g3", "g4", "far")}
        tree.update({"p": ("g1", "g2"), "q": ("g1", "g2"), "u": ("g3", "g4"), "v": ("g3", "g4"), "x": ("p", "u"), "y": ("q", "v"),
                     "of double first cousins": ("x", "y"), "niece": ("q", "far"), "of uncle and niece": ("p", "niece"),
                     "h1": ("g1", "g3"), "h2": ("g1", "g4"), "of half siblings": ("h1", "h2"), "of strangers": ("p", "u")})
        memo = {}
        for child, cost in (("of double first cousins", 125), ("of uncle and niece", 125), ("of half siblings", 125), ("of strangers", 0)):
            self.assertEqual((child, B.inbred(tree, child), B.inbred(tree, child, memo)), (child, cost, cost))
        self.assertEqual((B.kinship(tree, "p", "p"), B.kinship(tree, "p", "q"), B.kinship(tree, "q", "p", memo)), (2 ** 39, 2 ** 38, 2 ** 38))

    def test_one_memo_for_a_whole_house_gives_the_same_answers_as_none(self):
        tree = {f"0.{i}": (None, None) for i in range(12)}
        for g in range(1, 25):  # each takes the one above and that one's neighbour: 300 people, every marriage within the house
            tree.update({f"{g}.{i}": (f"{g - 1}.{i}", f"{g - 1}.{(i + 1) % 12}") for i in range(12)})
        memo = {}
        alone, shared = [B.inbred(tree, k) for k in tree], [B.inbred(tree, k, memo) for k in tree]
        self.assertEqual((len(tree), shared), (300, alone))
        self.assertEqual((alone[12:24], alone[24:36]), ([0] * 12, [125] * 12))  # children of founders; then of half-siblings
        self.assertTrue(alone[36:48] == [187] * 12 and all(187 < x <= 1000 for x in alone[48:]), alone[36:])


if __name__ == "__main__":
    unittest.main()
