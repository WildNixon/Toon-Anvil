"""The edges of the world's magic as a field, each number worked out by hand. Made-up peoples and maps. No model is called."""
import unittest

from . import helpers  # noqa: F401
from worldengine import magic
from worldengine.magic import field as F
from .helpers import numbers

STILL = {"spread": 0, "drift": 0, "recharge": 0}
PLAIN = {"affinity": {}, "home": {}, "width": 300}
SUN = {"affinity": {"fire": 1000}, "home": {"fire": 800}, "width": 300}


class WorldMagicFieldEdges(unittest.TestCase):
    system = magic.load()

    def one(self, top=1000, w=1):
        return F.new(self.system, F.grid(w, 1), top, -1100)

    def test_every_missing_part_number_or_out_of_bounds_number_is_named(self):
        bad = {"blight.waste": numbers(blight={"waste": 1500}), "sway.screen": numbers(sway={"screen": 0}),
               "blight.rise": numbers(blight={"rise": -5000}), "sway.ward_step": numbers(sway={"ward_step": -100}),
               "field.draw_per_heat": numbers(field={"draw_per_heat": 1.5}), "people.least": numbers(people={"least": True}),
               "sway.rounds": numbers(sway={"rounds": "2"}), "join.craft_weight": numbers(join={"craft_weight": 1001}),
               "people x.width": numbers(peoples={"x": {"width": 0, "affinity": {}, "home": {}}}),
               "people x: home": numbers(peoples={"x": {"width": 3, "affinity": {}}}),
               "people x: affinity": numbers(peoples={"x": {"width": 3, "affinity": {"fire": 1001}, "home": {}}})}
        del bad.setdefault("join.step", numbers())["join"]["step"]
        for name, r in bad.items():
            with self.assertRaisesRegex(ValueError, name + " must", msg=name):
                F.check(r)
        gone = {k: v for k, v in numbers(blight={"wild_at": -1}).items() if k != "field"}
        with self.assertRaisesRegex(ValueError, "field.spread must.*field.drift must.*field.recharge must.*field.draw_per_heat must.*wild_at must"):
            F.check(gone)
        F.check(numbers(field={"spread": 800, "drift": 200}))  # together exactly 1000: a place sends out all it has, no more
        faults, each = [], "it must give each strand a whole number from 0 to 1000"
        F.whole(faults, "box", {"a": 0, "b": 1000, "c": 1001, "d": -1, "e": 1.0}, ("a", "b", "c", "d", "e", "f"), 0, 1000)
        F.whole(faults, "box", {"a": 1, "b": 0}, ("a", "b"), 1)
        self.assertEqual(faults, [f"box.{k} must be a whole number from 0 to 1000" for k in "cdef"] + ["box.b must be a whole number, 1 or more"])
        for box in ({"p": 0, "q": 1000}, {}, {"p": 1001}, {"p": -1}, {"p": 1.0}, {"p": True}, None, [5]):
            F.strands_of(faults, "it", box)
        self.assertEqual(faults[5:], [each] * 6)

    def test_a_field_is_refused_for_a_top_of_the_wrong_length_or_a_place_off_the_map(self):
        ids, near = [d["id"] for d in self.system["disciplines"]], F.grid(3, 1)
        self.assertEqual(F.new(self.system, near, {a: [7, 8, 9] for a in ids}, -1100)["mana"]["veil"], [7, 8, 9])
        with self.assertRaisesRegex(ValueError, "top needs 3 numbers for fire, veil$"):
            F.new(self.system, near, {a: [7, 8] if a == "fire" else [7, 8, 9] for a in ids if a != "veil"}, -1100)
        for ley, beside in (([(0, 3)], near), ([(-1, 2)], near), ((), [[1], [0, 2], [3]])):
            with self.assertRaisesRegex(ValueError, "no such place"):
                F.new(self.system, beside, 1000, -1100, ley=ley)
        self.assertEqual([F.new(self.system, near, 1000, y)["mana"]["bane"] for y in (-21, -20)], [[0] * 3, [1000] * 3])  # full from its own year

    def test_a_working_that_cannot_be_is_refused_and_one_of_a_strand_not_yet_in_the_world_does_nothing(self):
        for cast in ((0, "fire", -1), (-1, "fire", 5), (2, "fire", 5), (0, "sunfire", 5)):
            with self.assertRaises(ValueError, msg=cast):
                F.turn(self.one(w=2), numbers(), [cast])
        s = self.one()
        self.assertEqual(F.turn(s, numbers(), [(0, "bane", 50), (0, "ward", 50)]), [])
        self.assertEqual((s["blight"], s["mana"]["bane"], s["mana"]["ward"], s["mana"]["fire"]), ([0], [0], [0], [1000]))

    def test_a_working_runs_thin_once_for_a_place_and_strand_and_not_at_all_when_the_ground_feeds_it(self):
        self.assertEqual(F.turn(self.one(), numbers(), [(0, "fire", 10)]), [])
        twice = F.turn(self.one(), numbers(), [(0, "fire", 5000), (0, "fire", 5000)])
        self.assertEqual([e["id"] for e in twice], ["dry:-1099:0:fire"])  # 1000 taken, 300 of blight, 270 after fading: not wild
        both = F.turn(self.one(), numbers(), [(0, "fire", 5000), (0, "veil", 5000)])
        self.assertEqual([e["id"] for e in both], ["dry:-1099:0:fire", "dry:-1099:0:veil", "wild:-1099:0"])  # 600 of blight, 540 after fading

    def test_blight_makes_a_working_dearer_by_the_numbers_and_the_last_of_it_fades(self):
        r, s = numbers(field=STILL), self.one()
        s["blight"][0] = 200
        self.assertEqual(F.cost(s, r, 0), 1100)  # 1000 + 200 x 500 / 1000
        s["blight"][0] = 400
        self.assertEqual(F.cost(s, r, 0), 2200)  # at wild_at the magic is wild: + 200 + the spike of 1000
        s["blight"][0] = 1000
        F.turn(s, r, [(0, "fire", 100)])
        self.assertEqual(s["mana"]["fire"], [750])  # a cost of 2500: the working of 100 takes 250
        s["blight"][0] = 1
        F.turn(s, r)
        self.assertEqual(s["blight"], [0])

    def test_no_magic_comes_from_nothing_and_two_ley_lines_share_one_drift(self):
        s = self.one()
        s["mana"] = {a: [0] for a in s["mana"]}
        F.turn(s, numbers(field=STILL))
        self.assertEqual(F.total(s), 0)
        s = F.new(self.system, F.grid(3, 1), 0, -1100, ley=[(0, 1), (0, 2)])
        s["mana"]["fire"] = [1000, 0, 0]
        F.turn(s, numbers(field={"spread": 0, "recharge": 0, "drift": 600}))
        self.assertEqual(s["mana"]["fire"], [400, 300, 300])

    def test_a_people_fits_by_the_fourth_power_out_to_three_widths_and_sickens_past_one(self):
        # one width: (1000 - 111) ^ 4 / 1000 ^ 3. Two widths: (1000 - 444) ^ 4 / 1000 ^ 3
        self.assertEqual((F.fit(SUN, {"fire": 500}), F.fit(SUN, {"fire": 800, "veil": 600})), ((624, 90000), (95, 360000)))
        self.assertEqual(F.growth(SUN, {"fire": 800, "veil": 300}, numbers()), 49)  # at one width, not past it: output 499, the blessing only
        self.assertEqual(F.growth(SUN, {"fire": 800, "veil": 400}, numbers()), -13)  # fit 415, output 332: 33 - 200 x 400 / 1000 x 585 / 1000

    def test_two_peoples_as_one_gain_in_proportion_and_stay_within_bounds(self):
        full = {"fire": 1000}
        self.assertEqual((F.mix(full, full, 500, vigour=100), F.mix(full, full, 500, vigour=-2000)), (full, {"fire": 0}))
        self.assertEqual(F.mix(full, {"veil": 0}, 500, vigour=100), {"fire": 550, "veil": 0})
        self.assertEqual(F.mix({"fire": 1000, "veil": 200}, {"veil": 600}, 250, vigour=200), {"fire": 287, "veil": 575})  # a lift of 150
        for vigour in range(-1000, 1001, 40):
            for share in range(0, 1001, 125):
                got = F.mix({"fire": 1000, "veil": 333, "sleep": 0}, {"veil": 777, "fortune": 1}, share, vigour)
                self.assertTrue(all(0 <= v <= 1000 for v in got.values()) and got["sleep"] == 0, (vigour, share, got))

    def test_handcraft_weighs_what_the_file_says_and_a_blend_of_equals_is_what_went_in(self):
        self.assertEqual([F.works(400, 900, numbers(join={"kind": k, "craft_weight": 800})) for k in ("either", "blend", "both")], [500, 484, 450])
        even, craft_only = numbers(join={"kind": "blend"}), numbers(join={"kind": "blend", "craft_weight": 1000})
        self.assertEqual([c for c in range(1001) if F.works(c, c, even) != c or F.works(c, 1000 - c, craft_only) != c], [])
        self.assertEqual(F.lean(10, 0, 10, 0, numbers()), 500)  # a step in either adds nothing: half and half

    def test_a_movement_rises_at_the_lead_and_under_the_output_the_file_gives_and_only_where_people_are_held(self):
        r, s = numbers(), self.one()
        self.assertEqual(F.backlash(s, r, {}, ["b"], [PLAIN]), [])
        self.assertEqual([e["id"] for e in F.backlash(s, r, {"a": [50], "b": [0]}, ["b"], [PLAIN])], ["backlash:-1100:0"])  # a lead of strain_at
        self.assertEqual(F.backlash(self.one(), r, {"a": [49], "b": [0]}, ["b"], [PLAIN]), [])
        self.assertEqual(F.backlash(self.one(), r, {"a": [500]}, ["a"], [PLAIN]), [])  # the holder's own magic leads
        s = self.one(top=100)
        at_low = {"affinity": {"fire": 1000}, "home": {a: 100 for a in F.strands(s)}, "width": 300}
        self.assertEqual((F.output(at_low, F.spectrum(s, 0)), F.backlash(s, r, {"a": [500], "b": [0]}, ["b"], [at_low]), s["ward"]), (100, [], [0]))
        s = self.one(w=3)
        found = F.backlash(s, r, {"a": [500] * 3, "b": [0] * 3}, ["b", None, "b"], [None, PLAIN, PLAIN])
        self.assertEqual(([e["cell"] for e in found], s["ward"]), ([2], [0, 0, 100]))
        s = self.one(w=3)
        s["ward"][2] = 950
        F.backlash(s, r, {"a": [500] * 3, "b": [0] * 3}, ["b", None, "b"], [None, PLAIN, PLAIN])
        self.assertEqual(s["ward"], [0, 0, 1000])

    def test_a_movement_is_proposed_once_while_it_holds_whether_kept_or_dropped(self):
        r, sways, ids = numbers(), {"a": [500, 500], "b": [0, 0]}, ["backlash:-1099:0", "backlash:-1099:1"]
        for forbid, ward in ((ids, [0, 0]), ((), [100, 100])):
            s, years = self.one(w=2), []
            for _ in range(3):
                F.turn(s, r)
                years.append([e["id"] for e in F.backlash(s, r, sways, ["b", "b"], [PLAIN] * 2, forbid=forbid)])
            self.assertEqual((years, s["ward"]), ([ids, [], []], ward))
        self.assertEqual(F.backlash(s, r, {"a": [0, 500], "b": [0, 0]}, ["b", "b"], [PLAIN] * 2), [])
        self.assertEqual([e["id"] for e in F.backlash(s, r, sways, ["b", "b"], [PLAIN] * 2)], ["backlash:-1097:0"])  # place 0: stopped, began again
