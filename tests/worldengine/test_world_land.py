"""The land under the yearly turn, on its own made-up world: what it refuses, a share-out that adds up,
the fronts, and that a province changes hands only by the DM's pin. Free; no map file is read."""
import copy
import unittest

from . import helpers  # noqa: F401
from worldengine import land, turn
from worldengine.state import State

PIN = {"kind": "taking", "subject": "Amber edge", "other": "Birch", "line": "Birch took the edge of Amber."}


def small():
    """Three provinces of two realms in a row: 0 and 1 are held by the first."""
    place = lambda n, r: {"name": n, "realm": r, "people": 10, "room": 20, "kind": "open", "coast": False, "zone": 0}  # noqa: E731
    return {"realms": ["Oak", "Pine"], "people": [20, 10], "room": [40, 20], "zones": ["one sky"],
            "provinces": [place("Near", 0), place("Mid", 0), place("Far", 1)],
            "borders": [(0, 1, 3, "land"), (0, 2, 1, "sea"), (1, 2, 2, "land")], "days": [0, 2, 5, 2, 0, 3, 5, 3, 0]}


class LandWorld(unittest.TestCase):
    def run_to(self, years, pins=None):
        world = land.made_up()
        edges, rules = land.bounds(world), turn.Rules(pins=pins or {})
        state, told, notes = State(0, land.lists(world)), [], []
        for _ in range(years):
            before = state
            state, out, said = turn.turn(before, land.steps(world), 5, rules)
            self.assertEqual(turn.judge(before, state, out, rules, bounds=edges), [])
            told, notes = told + out, notes + said
        return world, state, told, notes

    def test_the_made_up_world_and_the_small_one_are_sound(self):
        for world in (land.made_up(), small()):
            self.assertIs(land.check(world), world)
        self.assertEqual(land.made_up(), land.made_up())
        self.assertEqual(len(land.made_up()["provinces"]), 24)

    def test_each_refusal_is_one_plain_line(self):
        def bad(change):
            world = copy.deepcopy(small())
            change(world)
            with self.assertRaises(ValueError) as e:
                land.check(world)
            self.assertNotIn("\n", str(e.exception))
            return str(e.exception)
        place = lambda n, **k: lambda w: w["provinces"][n].update(k)                                   # noqa: E731
        for change, said in (
                (lambda w: w.update(zones=[]), "a land needs zones"), (lambda w: w.update(zones=["sky 2"]), "a land needs zones"),
                (lambda w: w.update(provinces=[]), "a land needs provinces"), (place(0, name="Near 1"), "a province needs a name"),
                (place(0, name="Mid"), "two provinces share a name"), (place(2, realm=2), "Far: realm must be"),
                (place(2, zone=1), "Far: zone must be"), (place(2, people=-1), "Far: people must be"),
                (place(2, room=True), "Far: room must be"), (place(2, kind="swamp"), "Far: kind is one of"),
                (place(2, coast="yes"), "Far: kind is one of"),
                (lambda w: w.pop("borders"), "a land needs its borders"),
                (lambda w: w["borders"].append((2, 1, 1, "land")), "a border is two provinces"),
                (lambda w: w["borders"].append((0, 1, 0, "sea")), "a border is two provinces"),
                (lambda w: w["borders"].append((0, 1, 1, "air")), "a border is two provinces"),
                (lambda w: w["borders"].append((0, 1, 9, "land")), "the border of Near and Mid by land is written twice"),
                (lambda w: w.update(days=[0] * 8), "days must be one whole number"),
                (lambda w: w["days"].__setitem__(1, -2), "days must be one whole number"),
                (lambda w: w["days"].__setitem__(1, 7), "days from Mid must be nothing to itself and the same both ways"),
                (lambda w: w["days"].__setitem__(8, 1), "days from Far must be")):
            self.assertIn(said, bad(change))

    def test_a_list_is_there_only_when_the_world_says_so(self):
        self.assertFalse(land.has(small(), "store"))
        self.assertTrue(land.has({**small(), "reads": ("store",)}, "store"))

    def test_a_share_out_loses_nothing_and_the_odd_ones_go_to_the_largest_remainders(self):
        self.assertEqual(land.share(10, [1, 1, 1]), [4, 3, 3])
        self.assertEqual(land.share(7, [5, 3, 2]), [4, 2, 1])            # 3.5, 2.1, 1.4: the odd one to the first
        self.assertEqual(land.share(5, [0, 0]), [0, 0])
        self.assertEqual(land.share(0, [3, 4]), [0, 0])
        self.assertEqual(land.share(-5, [1, 2]), [0, 0])
        for total in range(40):
            self.assertEqual(sum(land.share(total, [3, 0, 7, 11])), total)

    def test_neighbours_by_any_border_and_fronts_only_by_land_between_two_holders(self):
        world = small()
        self.assertEqual(land.near(world), [[1, 2], [0, 2], [0, 1]])
        self.assertEqual(land.fronts(world, [0, 0, 1]), [(0, 1, 1, 2, 2)])
        self.assertEqual(land.fronts(world, [1, 0, 0]), [(0, 1, 1, 0, 3)])       # the lower realm first, with its own province
        self.assertEqual(land.fronts(world, [1, 1, 1]), [])

    def test_nothing_changes_hands_in_three_hundred_years_without_a_pin(self):
        world, state, told, _notes = self.run_to(300)
        self.assertEqual((state.lists["holder"], told), (land.lists(world)["holder"], []))

    def test_a_pin_moves_one_province_in_its_year_in_the_dm_s_words(self):
        world, state, told, notes = self.run_to(5, {3: [PIN]})
        want = land.lists(world)["holder"]
        want[[p["name"] for p in world["provinces"]].index("Amber edge")] = world["realms"].index("Birch")
        self.assertEqual(state.lists["holder"], want)
        self.assertEqual([(e["year"], e["line"], e["rank"]) for e in told], [(3, PIN["line"], 1)])
        self.assertEqual(notes, [])

    def test_a_pin_to_no_such_realm_or_to_the_holder_itself_moves_nothing_and_is_noted(self):
        for other in ("Nowhere", "Amber"):
            world, state, told, notes = self.run_to(3, {2: [{**PIN, "other": other}]})
            self.assertEqual(state.lists["holder"], land.lists(world)["holder"])
            self.assertEqual((len(notes), told[0]["causes"]), (1, ["no cause found"]))

    def test_a_holder_that_is_no_realm_is_caught_by_the_checker(self):
        world = land.made_up()
        before, after = State(0, land.lists(world)), State(1, {"holder": [8] + land.lists(world)["holder"][1:]})
        self.assertIn("holder[0] is 8", turn.judge(before, after, [], bounds=land.bounds(world))[0])


if __name__ == "__main__":
    unittest.main()
