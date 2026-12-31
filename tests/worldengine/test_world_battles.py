"""A battle and its account, and who may work magic. Made-up armies, houses, clans and
faiths only; the magic file is read, never changed. No model is called."""
import copy
import itertools
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import helpers  # noqa: F401
from worldengine import magic
from worldengine.magic import powers as P
from worldengine import battle as B

ROOT = Path(__file__).resolve().parent.parent
SYSTEM = magic.load()
RULES = B.rules()
CASTER = {"name": "Oda", "temper": 11, "strands": ["fire"]}
HUGE = {"name": "Vast", "temper": 20, "strands": ["fire"]}
RING = {"name": "the circle", "mages": 8, "temper": 4, "strands": []}
BIG = {"bands": [["heavy_foot", 30]]}


def changed(**boxes):
    r = copy.deepcopy(RULES)
    for box, keys in boxes.items():
        r[box].update(keys)
    return r


def fight(seed=1, one=None, two=None, r=RULES, **k):
    return B.fight({"name": "the first", "bands": [["heavy_foot", 20]], **(one or {})}, {"name": "the second", "bands": [["heavy_foot", 20]], **(two or {})}, r, SYSTEM, seed, **k)


def wins(n=300, **k):
    got = [fight(seed, **k)["winner"] for seed in range(n)]
    return got.count(0) * 100 // max(1, n - got.count(None))


def kinds(g, side=None):
    return [t["kind"] for t in g["turning_points"] if side is None or t["side"] == side]


class WorldBattleSums(unittest.TestCase):
    def test_the_order_of_what_acts_on_a_band_never_matters(self):
        acts = [{"add": 333}, {"mult": 777}, {"flat": 7}, {"mult": 1501}, {"add": -120, "post": 3}]
        self.assertEqual(len({B.add_up(1037, list(p)) for p in itertools.permutations(acts)}), 1)

    def test_the_four_boxes_by_hand_and_the_bounds(self):
        self.assertEqual(B.add_up(100, [{"flat": 20}, {"add": 200}, {"add": -100}, {"mult": 500}, {"post": 4}]), 70)  # 120 x 1.1 x 0.5 + 4
        self.assertEqual(B.add_up(100, [{"add": -700}, {"add": -700}]), 1)  # more than all taken away is nothing, never less
        self.assertEqual(B.add_up(100, [{"mult": 0}, {"post": 9}]), 9)
        self.assertEqual(B.add_up(100, [], most=50), 50)

    def test_states_are_one_bit_each_and_some_make_another(self):
        names = list(RULES["states"])
        self.assertEqual(B.bits(["rain"], RULES), 1 << names.index("rain"))
        self.assertEqual(B.bits(["rain", "marsh"], RULES), 1 << names.index("rain") | 1 << names.index("mud"))
        self.assertEqual(B.bits(["open"], RULES), 0)

    def test_a_state_touches_only_the_kinds_it_names(self):
        worth, rain = B.worth_of(RULES), B.bits(["rain"], RULES)
        self.assertLess(worth("archers", "pikes", "open", rain, 0, True), worth("archers", "pikes", "open", 0, 0, True))
        self.assertEqual(worth("archers", "pikes", "open", rain, 0), worth("archers", "pikes", "open", 0, 0))  # a wet bow is nothing to a man with a knife
        self.assertEqual(worth("pikes", "archers", "open", rain, 0), worth("pikes", "archers", "open", 0, 0))

    def test_worth_by_hand_with_the_enemy_the_ground_and_the_edge(self):
        worth = B.worth_of(RULES)
        self.assertEqual(worth("heavy_foot", "archers", "hills", 0, 0), 1000)
        self.assertEqual(worth("pikes", "heavy_riders", "open", 0, 0), 1592)  # 910, and its best ground and what it is strong against
        self.assertEqual(worth("heavy_foot", "archers", "hills", 0, 4), 1200)

    def test_a_bad_number_is_refused_by_name(self):
        for box, keys, said in (("battle", {"rush": 1001}, "battle.rush"), ("battle", {"impaled": 1001}, "battle.impaled"), ("battle", {"front": 0}, "battle.front"), ("magic", {"pace": 1.5}, "magic\\.pace"),
                                ("lands", {"open": {"front": 0, "edge": 0}}, "land open.front"), ("states", {"mud": {"mult": -1}}, "state mud"),
                                ("states", {"mud": {"only": ["cows"]}}, "state mud"), ("states", {"rain": {"ad": -300, "only": ["archers"]}}, "state rain.*no part"),
                                ("magic", {"workings": dict(RULES["magic"]["workings"], veil={"on": "us", "heart": 60, "mend": 0, "open": True})}, "working veil.*no part"), ("powers", {"oath": {"from": 31, "dies": 1001, "legions": 1}}, "oath.dies"),
                                ("powers", {"blood": {"full": 8, "fade": [12], "plain": 2}}, "outdo a founder"), ("powers", {"clan": {}}, "clan.children"), ("battle", {"turns": 120}, "battle.turns"),
                                ("magic", {"workings": {}}, "every one a battle uses"), ("kinds", {"pikes": {"men": 1, "strike": [1, 1, 1], "guard": [1, 1, 1], "speed": 1}}, "kind pikes")):
            with self.assertRaisesRegex(ValueError, said):
                (P if box == "powers" else B).check(changed(**{box: keys}))
        for rule in ({"al": ["rain"], "gives": "mud"}, {"all": ["rain", "weary"], "gives": "mud"}, {"all": ["rain"], "gives": "mudd"}):
            with self.assertRaisesRegex(ValueError, "together"):
                B.check(dict(RULES, together=[rule]))
        with self.assertRaisesRegex(ValueError, "no such weather"):
            fight(1, sky=["hail"])

    def test_a_file_that_is_missing_broken_or_of_the_wrong_shape_is_refused_in_words(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / P.FILE
            path.parent.mkdir()
            with self.assertRaisesRegex(ValueError, "world_battles.json is missing"):
                B.rules(Path(folder))
            for text, said in (("{", "cannot be read"), ("[]", "must hold its parts by name")):
                path.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, said):
                    B.rules(Path(folder))
        for part in ("battle", "magic", "kinds", "lands", "states"):
            with self.assertRaisesRegex(ValueError, part + " must hold its entries by name"):
                B.check(dict(RULES, **{part: [1]}))
        for box, keys, said in (("kinds", {"pikes": 5}, "kind pikes must hold"), ("lands", {"open": 5}, "land open must hold"), ("states", {"mud": 5}, "state mud must hold"),
                                ("kinds", {"pikes": dict(RULES["kinds"]["pikes"], ground=[["open"]])}, "kind pikes: name, against"), ("states", {"mud": {"only": 5}}, "state mud: whole"),
                                ("powers", {"clan": dict(RULES["powers"]["clan"], bands=[1, 2, 3])}, "clan.bands"), ("powers", {"blood": [5]}, "blood must hold")):
            with self.assertRaisesRegex(ValueError, said):
                (P if box == "powers" else B).check(changed(**{box: keys}))
        with self.assertRaisesRegex(ValueError, "together must name"):
            B.check(dict(RULES, together=["mud"]))
        with mock.patch.object(B, "rules", side_effect=ValueError("the file is missing")), self.assertRaisesRegex(SystemExit, "Nothing was fought: the file is missing"):
            B.main([])

    def test_an_army_that_cannot_be_fought_with_is_refused_in_words(self):
        for one, said in (({"bands": None}, "bands must be pairs"), ({"bands": [["cows", 5]]}, "bands must be pairs"), ({"bands": [["pikes", -5], ["pikes", 9]]}, "bands must be pairs"),
                          ({"fiends": -5}, "fiends and skill"), ({"skill": -1}, "fiends and skill"), ({"sworn": -1}, "sworn, fiends"), ({"order": "lose"}, "close or loose"),
                          ({"casters": [{"name": "x", "temper": 11}]}, "a caster needs"), ({"casters": [dict(CASTER, temper=-5)]}, "a caster needs")):
            with self.assertRaisesRegex(ValueError, "the first: .*" + said):
                fight(1, one=one)
        with self.assertRaisesRegex(ValueError, "no such land"):
            fight(1, land="moon")
        self.assertTrue(20 <= wins(100, one={"skill": 0}, two={"skill": 0}) <= 80)  # two hopeless commanders are even


class WorldBattles(unittest.TestCase):
    def test_the_same_seed_is_the_same_battle_and_another_is_not(self):
        self.assertEqual(fight(5), fight(5))
        self.assertNotEqual(fight(5)["turning_points"], fight(6)["turning_points"])
        self.assertFalse(fight(5)["fit"])

    def test_the_dead_are_never_more_than_came_nor_fewer_than_none(self):
        sure = changed(magic={"pace": 1000})
        for seed in range(60):
            g = fight(seed, one={"casters": [dict(HUGE, strands=["healing"])]}, r=sure)  # mending returns only the wounded
            self.assertTrue(all(0 <= d <= s for d, s in zip(g["dead"], g["start"])), g["id"])
            self.assertEqual(g["start"], [2000, 2000])

    def test_mending_saves_some_and_not_all(self):
        slow = changed(magic={"pace": 1000}, battle={"turns": 12, "army_breaks": 1000, "breaks": 0})  # the same stretch of fighting for both
        plain, mended = (sum(fight(seed, one={"casters": [dict(HUGE, strands=s)] * 5}, r=slow)["dead"][0] for seed in range(30)) for s in ([], ["healing"]))
        self.assertTrue(0 < mended < plain, (mended, plain))

    def test_neither_side_is_favoured_by_its_place(self):
        self.assertTrue(44 <= wins(800) <= 56)

    def test_more_men_win_often_and_not_always_and_fright_is_why(self):
        self.assertTrue(65 <= wins(one=BIG) <= 95)
        self.assertLess(wins(one=BIG) + 8, wins(one=BIG, r=changed(battle={"fright": 0, "dread": 0})))

    def test_ground_helps_those_who_hold_it(self):
        self.assertLess(wins(one=BIG, two={"defends": True}, land="hills") + 5, wins(one=BIG, land="hills"))

    def test_a_better_commander_wins_more_and_the_defender_s_edge_counts_in_the_one_roll(self):
        self.assertGreater(wins(one={"skill": 1200}), 60)
        self.assertLess(wins(one={"skill": 800}), 40)
        held = sum(B.one_roll(100, 100, (10, 10), 5, i) for i in range(1000))
        self.assertGreater(held, sum(B.one_roll(100, 100, (10, 10), 0, i) for i in range(1000)) + 100)

    def test_what_a_soldier_is_good_against_and_weariness_are_felt(self):
        self.assertGreater(wins(one={"bands": [["pikes", 20]]}, two={"bands": [["heavy_riders", 20]]}), 52)
        tired = copy.deepcopy(RULES)
        tired["states"]["weary"] = {"mult": 1}  # a weary band is worth nothing: battles must change
        self.assertTrue(any(fight(seed) != fight(seed, r=tired) for seed in range(10)))

    def test_each_wing_is_named_from_its_own_side(self):
        for side in (0, 1):
            seen = {t["wing"] for seed in range(60) for t in fight(seed)["turning_points"] if t["side"] == side and t["kind"] == "reserve"}
            self.assertEqual(seen, {"left", "centre", "right"})
        self.assertEqual([B.wing_of(0, c, 10) for c in (0, 2, 3, 6, 7, 9)], ["left", "left", "centre", "centre", "right", "right"])
        self.assertEqual([B.wing_of(1, c, 10) for c in (0, 9)], ["right", "left"])
        self.assertEqual([B.wing_of(0, 0, 1), B.wing_of(1, 0, 1), B.wing_of(0, 0, 2), B.wing_of(1, 0, 2)], ["centre", "centre", "left", "right"])

    def test_an_army_breaks_when_half_its_bands_have(self):
        early, late = (sum(fight(seed, r=changed(battle={"army_breaks": x, "fright": 0, "dread": 0}))["turn"] for seed in range(40)) for x in (100, 900))
        self.assertLess(early * 2, late)

    def test_the_line_that_held_is_one_that_was_struck(self):
        never = changed(battle={"rush": 0})
        self.assertFalse(any("holds" in kinds(fight(seed, r=never)) for seed in range(20)))
        self.assertTrue(any("holds" in kinds(fight(seed)) for seed in range(20)))

    def test_riders_cut_down_a_beaten_army(self):
        def lost(**k):
            got = [g["dead"][1] * 100 // g["start"][1] for g in (fight(seed, **k) for seed in range(200)) if g["winner"] == 0]
            return sum(got) // len(got)
        self.assertGreater(lost(one={"bands": [["heavy_foot", 14], ["light_riders", 6]]}), 2 * lost())

    def test_the_faster_run_down_the_slower(self):
        cut = lambda one, two, **k: {t["cut"] for s in range(40) for g in [fight(s, one={"bands": one}, two={"bands": two}, **k)] if g["winner"] == 0 for t in g["turning_points"] if t["kind"] == "rout"}  # noqa: E731
        foot, riders = [["heavy_foot", 20]], [["heavy_foot", 14], ["light_riders", 6]]
        self.assertEqual(cut(foot, foot), {100})
        self.assertEqual(cut([["heavy_foot", 1]], [["heavy_foot", 1]]), {100})  # nobody is left standing: they run no slower for that
        self.assertEqual(cut([["heavy_foot", 1]], [["light_riders", 1]]), {50})  # and foot do not run down riders: the least there is
        self.assertEqual(cut([["pikes", 1]], [["heavy_foot", 1]]), {50})
        self.assertEqual(cut([["light_riders", 26]], [["levies", 20]]), {600})  # the most there is
        self.assertEqual(cut([["light_riders", 3]], [["levies", 1]], r=changed(battle={"chase_each": 7})), {163})  # 100, and 7 for each of nine miles an hour
        self.assertGreater(min(cut(riders, foot)), 150)
        self.assertEqual((min(cut(foot, riders)), max(cut(foot, riders))), (50, 100))  # riders among the beaten hold them off, while any still stand
        mixed = cut([["heavy_riders", 20]], [["heavy_foot", 1], ["war_beasts", 1]], r=changed(battle={"army_breaks": 1000, "chase_each": 100, "chase_most": 1000}))
        self.assertEqual(mixed, {725})  # a hundred men at 3 miles an hour and 12 beasts at 10 are 3.75, by the head and not rounded before it is used: 100, and 6.25 hundreds

    def test_a_line_that_stands_turns_a_charge(self):
        steady = changed(battle={"stands": 0, "through": 0})
        met = [k for seed in range(40) for k in kinds(fight(seed, one={"bands": [["heavy_riders", 20]]}, r=steady))]
        self.assertNotIn("charge_home", met)
        self.assertIn("charge_fails", met)
        self.assertLess(wins(one={"bands": [["heavy_riders", 20]]}, r=changed(battle={"stands": 0})), wins(one={"bands": [["heavy_riders", 20]]}) - 10)

    def test_war_beasts_are_rare_and_costly(self):
        beasts = lambda n, foot: {"name": "x", "bands": [["war_beasts", n], ["heavy_foot", foot]]}  # noqa: E731
        self.assertEqual((B.price(beasts(2, 18), RULES), B.price(beasts(1, 0), RULES)), (2400, 300))  # one is always allowed
        for few in (beasts(3, 17), {"name": "x", "bands": [["war_beasts", 1], ["heavy_foot", 17], ["war_beasts", 1]]}):
            with self.assertRaisesRegex(ValueError, "war beasts are rare"):
                fight(1, one=few)
        self.assertEqual(max(RULES["kinds"].values(), key=lambda k: k["price"])["name"], "war beasts")
        self.assertEqual(fight(1, one=beasts(2, 18))["price"], [2400, 2000])
        self.assertEqual(B.price(beasts(1, 17), RULES), B.price({"name": "y", "bands": [["heavy_foot", 20]]}, RULES))
        self.assertLess(wins(600, one=beasts(1, 17)), 50)  # for the same money, foot alone does better

    def test_riders_alone_gain_by_numbers_and_never_all_at_once(self):
        few, more = (wins(200, one={"bands": [["light_riders", n]]}) for n in (26, 30))
        self.assertTrue(few < more < 90, (few, more))

    def test_pikes_break_more_riders_than_other_foot_and_can_still_be_beaten_by_numbers(self):
        riders = lambda n, foot: wins(200, one={"bands": [["light_riders", n]]}, two={"bands": [[foot, 20]]})  # noqa: E731
        self.assertLess(riders(30, "pikes"), riders(30, "heavy_foot") - 25)
        self.assertLess(riders(30, "pikes"), 50)
        self.assertGreater(riders(60, "pikes"), 60)
        beasts = lambda n: [fight(seed, one={"bands": [["light_riders", 2]]}, two={"bands": [["war_beasts", 1]]}, r=changed(battle={"impaled": n})) for seed in range(20)]  # noqa: E731
        self.assertNotEqual(beasts(0), beasts(1000))  # any line strong against riders, not pikes by name

    def test_levies_lose_their_nerve_sooner_than_trained_men(self):
        firm = copy.deepcopy(RULES)
        del firm["kinds"]["levies"]["nerve"]
        levies = {"bands": [["levies", 20]]}
        rode = lambda n, r=RULES: wins(200, one={"bands": [["light_riders", n]]}, two=levies, r=r)  # noqa: E731
        self.assertGreater(rode(20), 80)  # riders alone, band for band, now beat them, and rest does not make levies as firm as others
        self.assertLess(rode(20, firm), 55)
        self.assertLess(rode(14), 35)  # and numbers still tell
        for seed in range(10):
            self.assertEqual(fight(seed), fight(seed, r=firm))  # nobody else is changed
            for whose in ({"fiends": True}, {"sworn": 20, "relic": True}):  # nor are fiends, or men with an oath to hold them
                self.assertEqual(fight(seed, two=dict(levies, **whose), year=60), fight(seed, two=dict(levies, **whose), year=60, r=firm))
        foot = lambda kind: {"bands": [["heavy_foot", 5], [kind, 1], ["heavy_foot", 14]], "sworn": 5, "relic": True}  # noqa: E731
        self.assertTrue(any(fight(s, two=foot("levies"), year=60) != fight(s, two=foot("levies"), year=60, r=firm) for s in range(20)))  # an oath spares only those who swore it
        self.assertEqual(fight(5, two=dict(levies, sworn=20), year=60), fight(5, two=levies, year=60))  # and with no relic there is no oath
        for nerve in (100, 1001):
            with self.assertRaisesRegex(ValueError, "kind levies"):
                B.check(changed(kinds={"levies": dict(RULES["kinds"]["levies"], nerve=nerve)}))

    def test_a_band_that_shoots_is_strong_from_afar_and_weak_up_close(self):
        worth = B.worth_of(RULES)
        self.assertEqual((worth("archers", "light_foot", "open", 0, 0, True), worth("archers", "light_foot", "open", 0, 0)), (1000, 310))  # his bow; his knife, coat and body
        self.assertEqual((worth("engineers", "pikes", "open", 0, 0, True), worth("engineers", "pikes", "open", 0, 0)), (1500, 88))  # good against packed men, and only from afar
        shooters = [k for k, v in RULES["kinds"].items() if "volley" in v]
        self.assertEqual((shooters, [k for k in shooters if RULES["kinds"][k].get("skirmish")]), (["archers", "engineers"], ["archers"]))
        still = lambda **k: changed(battle={"rush": 0, "strain": 0, "strain_dead": 0, "luck": 0, **k})  # noqa: E731  nothing but the shooting
        dead = lambda n=40, r=None, **k: sum(fight(s, r=r or still(), **k)["dead"][1] for s in range(n))  # noqa: E731
        bows = lambda n=10: {"bands": [["archers", n]]}  # noqa: E731
        far, best = dead(one=bows(), r=still(shot_best=0)), dead(one=bows(), r=still(shot_long=0))
        self.assertTrue(0 < far * 3 < best < far * 5, (far, best))  # at long range they hit, and not often
        self.assertEqual(dead(one=bows(), r=still(shot_long=0, shot_best=0)), 0)
        self.assertEqual(dead(one=bows(20)), dead(one=bows(30)))  # two bands deep and no more
        self.assertLess(dead(one=bows(), sky=["gale"]) * 3, dead(one=bows()) * 2)
        self.assertLess(dead(one=bows(), two={"order": "loose"}) * 2, dead(one=bows()))
        self.assertLess(dead(one=bows(), two={"defends": True}, land="walls"), dead(one=bows(), land="walls"))
        hard = copy.deepcopy(still())
        hard["kinds"]["heavy_foot"]["guard"] = [200, 0, 0]
        bare = copy.deepcopy(still())
        bare["kinds"]["heavy_foot"]["guard"] = [0, 0, 1]
        self.assertLess(dead(one=bows(), r=hard) * 2, dead(one=bows()))  # the well guarded are hurt less, and the bare twice as much
        self.assertTrue(dead(one=bows()) * 3 < dead(one=bows(), r=bare) * 2 < dead(one=bows()) * 5)
        quick = copy.deepcopy(still())
        quick["kinds"]["heavy_foot"]["speed"] = RULES["battle"]["quick"]
        self.assertLess(dead(one=bows(), r=quick) * 3, dead(one=bows()) * 2)  # the quick cross in half the time
        both = fight(2, one=bows(), two=bows(), r=still())
        self.assertTrue(min(both["dead"]) > 0 and kinds(both).count("shot") == 6)  # both sides at once, told for each wing

    def test_archers_give_ground_before_a_rush_and_only_while_they_can(self):
        bows = {"bands": [["archers", 20]]}
        sure = lambda **k: changed(battle={"slip": 1000, **k})  # noqa: E731
        slipped = lambda foe="heavy_foot", r=None, n=12, **k: sum("slip" in kinds(fight(s, one=bows, two={"bands": [[foe, 20]]}, r=r or sure(), **k), 0) for s in range(n))  # noqa: E731
        self.assertEqual((slipped(), slipped(r=sure(slips=0)), slipped(r=sure(slip=0))), (12, 0, 0))
        self.assertEqual([slipped(f) for f in ("light_foot", "light_riders", "heavy_riders", "fliers")], [0] * 4)  # nobody outruns these
        self.assertEqual((slipped(land="pass"), slipped(land="pass", r=sure(slips=3))), (0, 12))  # nowhere to go in a pass, unless there is more room
        self.assertGreater(wins(200, one=bows), wins(200, one=bows, r=changed(battle={"slip": 0})) + 4)
        self.assertEqual(fight(4, one={"bands": [["engineers", 20]]}), fight(4, one={"bands": [["engineers", 20]]}, r=sure()))  # engineers cannot
        told = " ".join(B.account(fight(1, one=bows, r=sure())))
        self.assertIn("the archers of the first shot, and men fell", told)
        self.assertIn("the archers of the first did not stand to be caught", told)
        shot = lambda n: [fight(s, one=bows, r=sure(shot_close=n))["dead"][1] for s in range(20)]  # noqa: E731
        self.assertGreater(sum(shot(1000)), sum(shot(0)))  # and they shoot as they go

    def test_giving_ground_is_no_magic(self):
        ever = lambda **k: changed(battle={"slip": 1000, "slips": 50, "rush": 1000, "through": 0, **k})  # noqa: E731
        bows, mixed = {"bands": [["archers", 20]]}, {"bands": [["archers", 10], ["heavy_foot", 10]]}
        self.assertTrue(any(fight(s, one=bows, r=ever()) != fight(s, one=bows, r=ever(slips=2)) for s in range(5)))  # the room is used up
        self.assertGreater(fight(1, one=mixed, r=ever(slips=100, shot=0, shot_dead=0, strain=0, strain_dead=0))["dead"][0], 0)  # they pass behind, and the foot meet the next rush
        shaken = [t["turn"] for s in range(20) for t in fight(s, one={"bands": [["archers", 10]]}, r=ever(rush=100, tired=1000, rest=0))["turning_points"] if t["kind"] == "slip"]
        self.assertEqual(set(shaken), {1})  # men who are spent do not get away
        hidden = fight(1, one=bows, two={"casters": [dict(HUGE, strands=["veil"])]}, r=changed(battle={"slip": 1000, "slips": 50, "rush": 1000, "through": 0}, magic={"pace": 1000}))
        self.assertIn("through", kinds(hidden, 1))  # nor from those they did not see

    def test_archers_need_somebody_before_them_against_riders(self):
        riders = {"bands": [["light_riders", 20]]}
        alone, behind = (wins(150, one={"bands": b}, two=riders) for b in ([["archers", 20]], [["pikes", 10], ["archers", 10]]))
        self.assertTrue(alone < 10 and behind > 75, (alone, behind))
        self.assertGreater(wins(100, one={"bands": [["archers", 20]]}, two={"bands": [["light_riders", 5]]}), 70)  # a few riders are still only a few
        self.assertLess(wins(150, one={"bands": [["archers", 20]]}, two={"bands": [["light_foot", 32]]}), 30)  # and enough light foot run them down
        self.assertGreater(wins(300, one={"bands": [["heavy_foot", 10], ["archers", 16]]}), 60)  # with foot before them they are worth their money
        self.assertLess(wins(300, one={"bands": [["archers", 20]]}), 45)  # and alone they do not stand up to as many shielded men

    def test_arrows_shake_a_line_and_do_not_break_it_before_it_has_met_anybody(self):
        for kind in RULES["kinds"]:  # a battle of a kind against its own nearly always ends one way
            if "rare" not in RULES["kinds"][kind]:
                same = {"bands": [[kind, 20]]}
                self.assertLess(sum(fight(s, one=same, two=same)["winner"] is None for s in range(60)), 12, kind)
        levies, bows = {"bands": [["levies", 60]]}, {"bands": [["archers", 20]]}
        self.assertTrue(50 < wins(100, one=levies, two=bows) < 95)  # enough of them can win
        self.assertLess(wins(100, one=levies, two=bows, r=changed(battle={"shot_leaves": 0})), wins(100, one=levies, two=bows) - 20)  # as it was
        still = changed(battle={"rush": 0, "strain": 0, "strain_dead": 0, "shot": 5000, "turns": 1})
        self.assertFalse(any(k in ("wing", "rout") for s in range(5) for k in kinds(fight(s, one=bows, r=still))))
        self.assertTrue(any("rout" in kinds(fight(s, one=bows, r=dict(still, battle=dict(still["battle"], shot_leaves=0)))) for s in range(5)))

    def test_a_shooting_number_that_is_wrong_is_refused(self):
        kind = lambda name, **k: changed(kinds={name: dict(RULES["kinds"][name], **k)})  # noqa: E731
        for r, word in ((changed(battle={"shot_best": 1001}), "shot_best"), (changed(battle={"shot_against": 0}), "shot_against"), (changed(battle={"slips": -1}), "slips"), (changed(battle={"shot_leaves": 1001}), "shot_leaves"),
                        (kind("archers", volley=0), "archers.volley"), (kind("pikes", strike=[1, 2]), "pikes: strike"), (kind("pikes", strike=[1, 2, True]), "pikes: strike"), (kind("pikes", strike=[1, 2, 3, 4]), "pikes: strike"), (kind("pikes", strike=[1.5, 2, 3]), "pikes: strike"), (kind("pikes", strike=None), "pikes: strike"),
                        (kind("engineers", voley=250), "engineers: mounted"), (kind("pikes", damage=22), "pikes: mounted"), (kind("light_riders", mounted="no"), "light_riders: mounted"), (kind("pikes", guard=[0, 0, 0]), "pikes: guard"),
                        (kind("pikes", guard=[-1, 9, 9]), "pikes: guard"), (kind("pikes", speed=0), "pikes.speed"), (changed(battle={"quick": 0}), "quick"), (kind("pikes", skirmish=True), "pikes: skirmish"), (kind("archers", skirmish=1), "archers: skirmish")):
            with self.assertRaisesRegex(ValueError, word):
                B.check(r)

    def test_a_great_army_does_not_fall_apart_at_the_first_bands_that_run(self):
        big = lambda n, r=RULES: [fight(seed, one={"bands": [["heavy_foot", n]]}, two={"bands": [["heavy_foot", 100]]}, r=r) for seed in range(60)]  # noqa: E731
        even, more = big(100), big(150)
        self.assertLess(sum(g["winner"] is None for g in even), 12)
        self.assertGreaterEqual(sum(g["winner"] == 0 for g in more), 48)
        self.assertGreater(sum(g["turn"] for g in even), 1.2 * sum(g["turn"] for g in big(100, changed(battle={"whole": 1000}))))  # as it was before
        self.assertEqual(fight(5), fight(5, r=changed(battle={"whole": 1000})))  # twenty bands a side fight as they did
        next_up = {"bands": [["heavy_foot", 21]]}
        self.assertTrue(any(fight(s, one=next_up, two=next_up) != fight(s, one=next_up, two=next_up, r=changed(battle={"whole": 1000})) for s in range(10)))  # and twenty-one do not
        few, more = {"bands": [["heavy_foot", 20]]}, {"bands": [["heavy_foot", 30]]}
        for seed in range(15):  # it goes by the smaller army
            self.assertEqual(fight(seed, one=more, two=few), fight(seed, one=more, two=few, r=changed(battle={"whole": 1000})))
        small = lambda **k: [fight(seed, one={"bands": [["heavy_foot", 40]]}, two={"bands": [["heavy_foot", 40]]}, r=changed(battle=dict(whole=1, **k)))["turn"] for seed in range(20)]  # noqa: E731
        self.assertNotEqual(small(), small(dread=0))  # shares under one are not lost to rounding: they add up
        thin = lambda n: [fight(seed, one={"bands": [["heavy_foot", 25]]}, two={"bands": [["heavy_foot", 25]]}, r=changed(battle={"whole": 1, "dread": n})) for seed in range(40)]  # noqa: E731
        self.assertEqual(thin(1), thin(0))  # nor rounded up: 1 among 25 bands is nothing until 25 have run
        lost = lambda n: [fight(seed, two={"casters": [RING]}, r=changed(battle={"whole": 1}, magic={"maker_shock": n})) for seed in range(80)]  # noqa: E731
        self.assertTrue(any("maker" in kinds(g, 1) for g in lost(0)))
        self.assertEqual(lost(19), lost(0))  # one circle among twenty bands: under one each, so nothing; a caster's loss is shared as well
        with self.assertRaisesRegex(ValueError, "whole"):
            B.check(changed(battle={"whole": 0}))

    def test_riders_caught_at_a_line_that_stood_are_told_as_broken_and_not_as_veering_off(self):
        sure = changed(battle={"stands": 0, "turned": 1000, "through": 0})
        for seed in range(20):
            g = fight(seed, one={"bands": [["heavy_riders", 20]]}, r=sure)
            self.assertFalse({"charge_fails", "through"} & set(kinds(g)))
            self.assertTrue(any("The line stood, and broke them." in x for x in B.account(g)))

    def test_an_army_of_one_band_and_an_empty_one(self):
        self.assertIn(fight(3, one={"bands": [["levies", 1]]}, two={"bands": [["pikes", 1]]})["winner"], (0, 1, None))
        with self.assertRaisesRegex(ValueError, "a band at least"):
            fight(1, one={"bands": []})

    def test_the_account_has_no_number_and_ends_with_the_end(self):
        for seed in range(80):
            g = fight(seed, one={"casters": [CASTER], "leader": "Hald"}, two={"bands": [["pikes", 10], ["light_riders", 10]], "leader": "Reve",
                                                                             "casters": [dict(RING, strands=["fire"])]}, sky=["rain"], land="ford")
            told = B.account(g)
            self.assertFalse([x for x in told if re.search(r"\d|\{|None", x)], told)
            self.assertTrue(told[-1] == B.SAY["none"] or " broke " in told[-1], told)
            self.assertEqual(len(told), len(set(told)))

    def test_the_account_says_only_what_happened(self):
        one = [["heavy_foot", 1]]
        both = [g for g in (fight(seed, one={"bands": one}, two={"bands": one}) for seed in range(40)) if "both" in kinds(g)]
        self.assertTrue(both and all("Both sides were spent" in B.account(g)[-1] for g in both))
        calm = fight(1, r=changed(battle={"rush": 0, "strain": 0, "strain_dead": 0}))
        self.assertEqual((calm["winner"], calm["turn"], B.account(calm)), (None, 60, [B.SAY["none"]]))
        on_foot = [B.account(g)[-1] for g in (fight(seed, one={"bands": [["light_foot", 40]]}) for seed in range(60)) if g["winner"] == 0]
        self.assertTrue(on_foot and not any("riders" in x for x in on_foot))
        healer = {"casters": [dict(CASTER, strands=["healing"])]}
        told = " ".join(x for seed in range(20) for x in B.account(fight(seed, one=healer, two={"casters": [RING]}, r=changed(magic={"pace": 1000}))))
        self.assertIn("tried to mend the wounded of the first", told)
        self.assertNotIn("Oda worked against", told)

    def test_a_band_that_ran_may_come_back_once_and_only_behind_its_own(self):
        always, never = changed(battle={"rally": 1000}), changed(battle={"rally": 0})
        one = {"bands": [["heavy_foot", 4]]}  # four bands abreast: nobody stands behind, so there is no line to come back to
        for seed in range(30):
            self.assertNotIn("rally", kinds(fight(seed, r=never)))
            self.assertNotIn("rally", kinds(fight(seed, one=one, two=one, r=always)))
        self.assertTrue(all("rally" in kinds(fight(seed, r=always)) for seed in range(30)))
        self.assertTrue(all(any(t["kind"] in ("rout", "both") for t in fight(seed, r=always)["turning_points"]) for seed in range(30)))  # once each, so it ends
        with self.assertRaisesRegex(ValueError, "rally_heart"):
            B.check(changed(battle={"rally_heart": 300}))

    def test_a_band_comes_back_once_counts_again_as_standing_and_sooner_near_a_leader(self):
        hard = dict(rush=1000, through=1000, fright=0, dread=0, leader_falls=0)  # every rush breaks a band
        end = lambda **k: [fight(seed, r=changed(battle=dict(hard, **k)))["turn"] for seed in range(20)]  # noqa: E731
        few = {"bands": [["heavy_foot", 3]]}  # one file, three deep: were a band to come back again and again, this would not end
        self.assertLess(max(fight(seed, one=few, two=few, land="pass", r=changed(battle=dict(hard, rally=1000, army_breaks=1000)))["turn"] for seed in range(20)), 20)
        self.assertGreater(sum(end(rally=1000)), sum(end(rally=0)))
        led = changed(states={"leader": {"add": 0}}, battle=dict(fright=0, dread=0, leader_falls=0, rally=300))  # all a leader does here is bring men back
        self.assertTrue(any(fight(seed, one={"leader": "Hald"}, r=led) != fight(seed, r=led) for seed in range(20)))

    def test_each_shock_is_felt(self):
        def felt(one, *rules):
            a, b = rules
            return any(fight(seed, one=one, r=a)["dead"] != fight(seed, one=one, r=b)["dead"] for seed in range(40))
        self.assertTrue(felt({}, RULES, changed(battle={"open_flank": 900})))
        self.assertTrue(felt({"leader": "Hald"}, changed(battle={"leader_shock": 0, "leader_falls": 1000}), changed(battle={"leader_shock": 900, "leader_falls": 1000})))
        self.assertTrue(felt({"casters": [RING]}, changed(magic={"maker_shock": 0}), changed(magic={"maker_shock": 900})))
        calm = changed(states={"leader": {"add": 0}}, battle={"rally": 0, "leader_falls": 0})  # all a leader does here is steady those beside him
        self.assertTrue(any(fight(seed, one={"leader": "Hald"}, r=calm) != fight(seed, r=calm) for seed in range(20)))

    def test_rest_never_wholly_mends_a_fright(self):
        self.assertNotEqual([fight(s)["turn"] for s in range(20)], [fight(s, r=changed(battle={"scar": 0}))["turn"] for s in range(20)])

    def test_a_band_that_came_back_is_never_whole_again(self):
        long = changed(battle={"rally": 1000, "rest": 900, "fright": 0, "dread": 0, "strain": 0, "scar": 1000})
        short = changed(battle={"rally": 1000, "rest": 900, "fright": 0, "dread": 0, "strain": 0, "scar": 0})  # scar is all that keeps it down here
        self.assertTrue(any(fight(seed, r=long) != fight(seed, r=short) for seed in range(20)))

    def test_the_one_roll(self):
        def share(a, b):
            return sum(B.one_roll(a, b, (10, 10), 0, i) == 0 for i in range(2000)) / 20
        self.assertTrue(45 <= share(100, 100) <= 55)
        self.assertEqual(share(300, 100), 100)

    def test_the_command_refuses_what_it_does_not_know(self):
        self.assertEqual((B.main(["nonsense"]), B.main(["trial", "x"]), B.main(["--5"]), B.main(["\u00b2"])), (2, 2, 2, 2))


class WorldBattleShots(unittest.TestCase):
    def test_six_rules_of_shooting_by_hand(self):
        def one_turn(a="archers", b="heavy_foot", skill=1000, **k):  # a band a side for one turn, and nothing but the shooting: at full worth half of those before it fall
            r = changed(battle={"turns": 1, "luck": 0, "strain": 0, "strain_dead": 0, "rush": 0, "shot": 0, "shot_long": 0, "shot_best": 1000, "shot_dead": 50000, **k})
            r["kinds"]["archers"]["guard"] = [50, 0, 0]  # as well guarded as heavy foot: so the sums are round
            return fight(1, one={"bands": [[a, 1]], "skill": skill}, two={"bands": [[b, 1]]}, r=r)
        back = {"rush": 1000, "slip": 1000, "shot_best": 0, "shot_close": 1000}  # rushed for certain, and away for certain
        near = one_turn(shot=2000, shot_dead=0, **back)
        for rule, got, want in (
                ("half the skill is half the dead", one_turn(skill=500)["dead"], [0, 25]),
                ("the luck of the day counts, a bad day for the worse: skill 908", one_turn(luck=1000)["dead"] in ([0, 45], [0, 46]), True),
                ("half a band shoots half as much: 50 fall, then a tenth of the 50 left", one_turn(b="archers", shot_long=1000, shot_best=400)["dead"], [55, 55]),
                ("both shoot at the same time, so the last man of each falls", one_turn(b="archers", shot_dead=100000)["dead"], [100, 100]),
                ("no floor under heart at close range: they run at once", (near["winner"], near["turn"]), (0, 1)),
                ("when both fall back, both shoot", one_turn(b="archers", **dict(back, shot_dead=100000))["dead"], [100, 100]),
                ("the quick take half", one_turn(quick=3)["dead"], [0, 25])):
            with self.subTest(rule):
                self.assertEqual(got, want)


class WorldWarMagic(unittest.TestCase):
    def test_with_no_casters_magic_changes_nothing(self):
        self.assertEqual(fight(4), fight(4, r=changed(magic={"pace": 1000, "turn_often": 0})))

    def test_mages_who_can_do_nothing_great_change_nothing(self):
        crowd = {"casters": [{"name": f"m{i}", "temper": 4, "strands": ["fire"]} for i in range(8)]}
        for seed in range(30):
            self.assertEqual(fight(seed, one=crowd), fight(seed))

    def test_an_ordinary_human_does_no_great_working_but_can_once_by_overreach(self):
        always, human = changed(magic={"pace": 1000}), {"name": "Tam", "temper": 4, "strands": ["fire"]}
        self.assertNotIn("working", kinds(fight(1, one={"casters": [human]}, r=always)))
        g = fight(1, one={"casters": [dict(human, overreach=True)]}, r=always)
        self.assertEqual([t["toll"] for t in g["turning_points"] if t["kind"] == "working"], ["blood"])
        self.assertTrue([x for x in B.account(g) if x.endswith("paid for it in blood, twice over.")])

    def test_no_working_goes_past_the_highest_heat_and_only_one_who_can_go_further_overreaches(self):
        for temper in range(1, 21):
            x = B.makers({"casters": [dict(HUGE, temper=temper, overreach=True)]}, RULES, SYSTEM, -900, 1, 0, 10)[0]
            x["left"] = 0
            self.assertTrue(B.ready(x, 5) == 0 if x["heat"] == 9 or x["heat"] < 2 else B.ready(x, 5) == min(9, x["heat"] + 3), temper)
            for seed in range(5):
                fight(seed, one={"casters": [dict(HUGE, temper=temper, overreach=True)]}, r=changed(magic={"pace": 1000}))

    def test_workings_are_counted_as_the_file_counts_them(self):
        always = changed(magic={"pace": 1000}, battle={"army_breaks": 1000})
        for temper in (11, 12, 16):
            s = magic.sheet(SYSTEM, {"name": "x", "temper": temper})
            most = max(kinds(fight(seed, one={"casters": [dict(CASTER, temper=temper)]}, r=always)).count("working") for seed in range(20))
            self.assertEqual(most, s["embers"][s["reach"]])

    def test_a_working_kills_by_its_heat_and_far_fewer_in_loose_order(self):
        still = changed(magic={"pace": 1000}, battle={"turns": 2, "rush": 0, "strain_dead": 0})

        def killed(temper, order="close"):
            return sum(fight(seed, one={"casters": [dict(CASTER, temper=temper)]}, two={"order": order}, r=still)["dead"][1] for seed in range(60))
        low, high, spread = killed(11), killed(17), killed(17, "loose")
        for got, temper in ((low, 11), (high, 17)):  # sixty battles of two turns, against bands of a hundred men
            s = magic.sheet(SYSTEM, {"name": "x", "temper": temper})
            worked = 60 * min(2, s["embers"][s["reach"]])
            self.assertAlmostEqual(got, worked * 100 * (RULES["magic"]["workings"]["fire"]["dead"] * s["reach"] // 5) / B.LAKH, delta=got * 0.1)
        self.assertAlmostEqual(spread, high * RULES["magic"]["loose_share"] / 1000, delta=high * 0.1)

    def test_a_strand_that_is_not_yet_in_the_world_does_nothing(self):
        for strand, year, there in (("bane", -21, False), ("bane", -20, True), ("ward", 30, False), ("ward", 31, True)):
            g = fight(2, one={"casters": [dict(HUGE, strands=[strand])]}, year=year, r=changed(magic={"pace": 1000}))
            self.assertEqual("working" in kinds(g), there, (strand, year))
            g = fight(2, one={"casters": [CASTER]}, two={"casters": [dict(HUGE, strands=[strand])]}, year=year, r=changed(magic={"pace": 1000, "turn_often": 1000}))
            self.assertEqual("turned" in kinds(g, 0), there, (strand, year))  # nor does its caster turn another's

    def test_the_higher_force_turns_a_working_and_a_tie_goes_to_the_one_withstanding(self):
        sure = changed(magic={"pace": 1000, "turn_often": 1000})
        self.assertNotIn("turned", kinds(fight(1, one={"casters": [HUGE]}, two={"casters": [dict(CASTER, temper=9, name="low")]}, r=sure), 0))
        self.assertIn("turned", kinds(fight(1, one={"casters": [CASTER]}, two={"casters": [RING]}, r=sure), 0))  # the same Force
        short = dict(RING, mages=7)  # one doubling short of it
        self.assertNotIn("turned", kinds(fight(1, one={"casters": [CASTER]}, two={"casters": [short]}, r=sure), 0))

    def test_a_circle_always_turns_what_it_can_and_each_turning_spends_a_working(self):
        for seed in range(10):
            g = fight(seed, one={"casters": [dict(CASTER, name=f"c{i}") for i in range(6)]}, two={"casters": [RING]}, r=changed(magic={"pace": 1000, "turn_often": 0}))
            self.assertEqual(sum(t["kind"] == "turned" for t in g["turning_points"]), RULES["powers"]["circle"]["workings"])

    def test_a_hidden_band_goes_right_through(self):
        shown = copy.deepcopy(changed(magic={"pace": 1000}))
        shown["magic"]["workings"]["veil"]["opens"] = False
        hides = {"casters": [dict(CASTER, strands=["veil"])]}
        self.assertTrue(any(fight(seed, one=hides, r=changed(magic={"pace": 1000}))["dead"] != fight(seed, one=hides, r=shown)["dead"] for seed in range(20)))

    def test_a_circle_is_lost_when_the_men_before_it_break(self):
        self.assertTrue(any("maker" in kinds(fight(seed, two={"casters": [RING]}), 1) for seed in range(80)))

    def test_loose_order_loses_a_plain_fight_and_gains_as_magic_grows(self):
        many = [dict(CASTER, name=f"c{i}") for i in range(24)]
        plain, magical = (wins(400, one={"order": "loose", "casters": c}, two={"casters": c}) for c in ([], many))
        self.assertLess(plain, 45)
        self.assertGreater(magical, plain + 10)

    def test_paladins_only_with_the_tear_and_only_from_its_year(self):
        for seed in range(15):
            self.assertEqual(fight(seed, year=60), fight(seed, one={"sworn": 20}, year=60))  # no relic, no power
            both = [fight(seed, one={"sworn": 20, "relic": True}, two={"sworn": 20, "relic": True}, year=60, r=changed(battle={"fright": x, "dread": x})) for x in (0, 900)]
            self.assertEqual(*both)  # the sworn take no fright
        self.assertEqual(fight(3), fight(3, one={"sworn": 20, "relic": True}))  # before AB 31
        self.assertGreater(wins(one={"sworn": 20, "relic": True}, year=60), 55)

    def test_the_unholy_break_at_the_sight_of_the_tear(self):
        with self.subTest("fiends"):
            self.assertIn("relic", kinds(fight(1, year=60, one={"relic": True}, two={"fiends": True}), 1))
        sight = {"one": {"relic": True}, "two": {"unholy": True}}
        seen = next(t for t in fight(1, year=60, **sight)["turning_points"] if t["kind"] == "relic")
        self.assertEqual((seen["side"], seen["turn"]), (1, 1))
        self.assertGreater(wins(year=60, **sight), 60)
        self.assertNotIn("relic", kinds(fight(1, year=30, **sight)))


class WorldFiends(unittest.TestCase):
    ALL = {"fiends": True}

    def test_they_neither_tire_nor_take_fright(self):
        for keys in ({"strain": 0}, {"fright": 0, "dread": 0}, {"fright": 900, "dread": 900}, {"tired": 1000}, {"army_breaks": 100}, {"grief": 90}, {"leader_shock": 900}):
            changes = [fight(seed, one=self.ALL, two=self.ALL, r=changed(battle=keys)) != fight(seed, one=self.ALL, two=self.ALL) for seed in range(15)]
            self.assertFalse(any(changes), keys)
            if "leader_shock" not in keys:
                self.assertTrue(any(fight(seed, r=changed(battle=keys)) != fight(seed) for seed in range(15)), keys)

    def test_they_do_not_flee_rally_or_waver_before_a_charge(self):
        for seed in range(40):
            g = fight(seed, one={"bands": [["heavy_riders", 60]]}, two=self.ALL)
            self.assertFalse({"rally", "charge_home", "rout"} & (set(kinds(g, 1)) | ({"charge_home"} & set(kinds(g, 0)))))
            if g["winner"] == 0:
                self.assertEqual(g["dead"][1], g["start"][1])
                self.assertIn("None of them had fled", B.account(g)[-1])

    def test_among_men_who_break_they_fight_on_and_none_is_left(self):
        for fiends in (5, 20):
            lost = [g for g in (fight(seed, one={"bands": [["heavy_foot", 40]]}, two={"fiends": fiends}) for seed in range(40)) if g["winner"] == 0]
            self.assertTrue(lost)
            for g in lost:
                self.assertGreaterEqual(g["dead"][1], fiends * 100)
                self.assertEqual("None of them had fled" in B.account(g)[-1], fiends == 20)
            self.assertEqual(any("cut down where they stood" in B.account(g)[-1] for g in lost), fiends == 5)

    def test_no_account_says_none_had_fled_after_the_tear_drove_some_mad(self):
        told = [B.account(g) for g in (fight(seed, one={"bands": [["heavy_foot", 60]], "relic": True}, two=self.ALL, year=60) for seed in range(20)) if g["winner"] == 0]
        self.assertTrue(told and all("went mad and ran" in " ".join(x) and "who had not run mad" in x[-1] and "None of them had fled" not in x[-1] for x in told))

    def test_a_number_that_equals_another_does_not_make_a_blow_a_standing_off(self):
        a, b = (sum(fight(seed, one={"bands": [["heavy_foot", 60]]}, two=self.ALL, r=changed(battle={"open_dead": x}))["turn"] for seed in range(60)) for x in (160, 161))
        self.assertLess(abs(a - b), 60)

    def test_blows_still_stop_them_and_men_among_them_are_still_men(self):
        self.assertTrue(wins(100, one=self.ALL) > 80 and wins(60, one={"bands": [["heavy_foot", 100]]}, two=self.ALL) > 20)
        self.assertGreater(wins(200, one={"fiends": 5}), 52)
        self.assertEqual(fight(3), fight(3, one={"fiends": 0}))


class WorldPowers(unittest.TestCase):
    def test_a_circle_by_the_file_s_force(self):
        demigod = magic.sheet(SYSTEM, {"name": "x", "temper": 11})["force"]
        self.assertEqual([P.circle(SYSTEM, RULES, n, 4)["force"] for n in (1, 7, 8)], [demigod - 3, demigod - 1, demigod])
        self.assertEqual([P.circle(SYSTEM, RULES, n, 4)["heat"] for n in (1, 2, 8, 4096)], [2, 3, 5, 5])

    def test_blood_hides_returns_and_never_outdoes_the_founder(self):
        self.assertEqual([P.temper((1, 0), n, RULES) for n in (1, 2, 4, 5, 40)], [12, 8, 5, 2, 2])
        self.assertEqual((P.temper((1, 1), 40, RULES), P.temper((0, 0), 1, RULES)), (12, 2))
        self.assertTrue(450 < [P.child((1, 0), (0, 1), i) for i in range(2000)].count((1, 1)) < 550)  # one in four
        self.assertEqual({P.child((1, 1), (0, 0), i) for i in range(50)}, {(1, 0)})

    def test_a_returned_gift_is_an_event_and_never_for_a_line_that_is_the_dm_s(self):
        tree, seen = {"c": ("a", "b")}, 0
        for seed in range(80):
            gifts = {"a": (1, 0), "b": (0, 1)}
            events = P.born(tree, gifts, "c", 40, RULES, seed)
            self.assertEqual(bool(events), gifts["c"] == (1, 1))
            self.assertFalse(any(e["fit"] for e in events))
            seen += bool(events)
        self.assertGreater(seen, 5)
        self.assertEqual(P.born(tree, {"a": (1, 1), "b": (1, 1)}, "c", 40, RULES, 1), [])  # it never left
        for held in ("a", "c"):
            with self.assertRaisesRegex(ValueError, "theirs to say"):
                P.born(tree, {}, "c", 40, RULES, 1, held=(held,))
        with self.assertRaisesRegex(ValueError, "theirs to say"):  # however far down the line
            P.born({"a": ("Set", "y"), "c": ("a", "b")}, {}, "c", 40, RULES, 1, held=("Set",))

    def test_a_house_cut_to_a_few_may_lose_its_gift_or_find_it(self):
        def house(seed, left):
            people = [(int(P.chance(seed, i, "f") < 200), int(P.chance(seed, i, "m") < 200)) for i in range(100)]
            for g in range(8):
                people = people[:left] if g == 3 else people
                pick = lambda i, side: people[P.chance(seed, g, i, side) * len(people) // 1000]  # noqa: B023, E731
                people = [P.child(pick(i, "p"), pick(i, "q"), seed, g, i) for i in range(left if 3 <= g < 5 else 100)]
            return sum(sum(p) == 2 for p in people)
        calm, cut = ([house(seed, left) for seed in range(100)] for left in (100, 4))
        self.assertGreater(cut.count(0), calm.count(0) + 15)
        self.assertGreater(sum(x > 25 for x in cut), sum(x > 25 for x in calm) + 4)

    def test_a_dragon_clan_casts_to_the_grandchildren_and_no_further(self):
        far = {"name": "d", "age": 100, "children": []}
        elder = {"name": "a", "age": 6000, "hoard": 1000, "children": [{"name": "b", "age": 3000, "children": [{"name": "c", "age": 1000, "children": [far]}]}]}
        self.assertEqual([(m["name"], m["temper"]) for m in P.clan(elder, RULES)], [("a", 16), ("b", 12), ("c", 8)])
        self.assertEqual([m["temper"] for m in P.clan(dict(elder, hoard=0), RULES)], [14, 10, 6])  # robbed: every caster is weaker
        self.assertEqual([m["name"] for m in P.clan(dict(elder, dead=True), RULES)], ["b", "c"])
        with self.assertRaisesRegex(ValueError, "at most"):
            P.clan(dict(elder, children=[far] * 4), RULES)
        with self.assertRaisesRegex(ValueError, "under 300 years old when d was born"):
            P.clan({"name": "y", "age": 350, "hoard": 0, "children": [far]}, RULES)

    def test_worship_is_strength_and_a_god_stays_a_god(self):
        self.assertEqual([P.god_temper(x, RULES) for x in (0, 500, 1000, 5000)], [17, 18, 20, 20])
        self.assertEqual((P.strength(0, 1000, RULES), P.strength(10 ** 9, 1000, RULES)), (0, 1000))

        def years(killed, left):
            f = {"followers": 1000, "fervour": 500, "rest": 500}
            return [P.strength(1000, 500, RULES)] + [P.faith(f, RULES, killed, left) for _ in range(30)]
        calm, drift, small, great = years(0, 0), years(0, 20), years(20, 0), years(100, 0)
        self.assertEqual(len(set(calm)), 1)
        self.assertEqual(drift, sorted(drift, reverse=True))
        self.assertGreater(max(small), small[0])
        self.assertTrue(small[0] > small[-1] > great[-1])
        for fervour in range(0, 1001, 50):  # killing most of a faith always weakens its god
            for killed in (501, 600, 900):
                f = {"followers": 1000, "fervour": fervour, "rest": fervour}
                self.assertLessEqual(P.faith(f, RULES, killed), P.strength(1000, fervour, RULES))
        for start in (100, 900):
            f = {"followers": 40, "fervour": start, "rest": 500}
            for _ in range(80):
                P.faith(f, RULES, left=20)
            self.assertEqual(f, {"followers": 0, "fervour": 500, "rest": 500})
        self.assertEqual(P.faith({"followers": 0, "fervour": 500, "rest": 500}, RULES, 500, 500), 0)

    def test_breaking_the_oath_takes_the_power_and_nearly_always_the_life(self):
        got = [P.break_oath(f"p{i}", 60, RULES, 1) for i in range(5000)]
        self.assertFalse(any(g["power"] for g in got))
        self.assertTrue(4910 <= sum(g["dies"] for g in got) <= 4985)
        self.assertTrue(all(bool(g["events"]) != g["dies"] for g in got))
        with self.assertRaisesRegex(ValueError, "the DM's"):
            P.break_oath("Uruk", 60, RULES, 1, held=("Uruk",))
        self.assertEqual([P.sworn(y, RULES, t) for y, t in ((30, True), (31, True), (31, False))], [False, True, False])

    def test_an_academy_grows_forgets_and_can_be_burned(self):
        school = {"name": "the league", "mages": 40, "lore": 0}
        for _ in range(80):
            self.assertEqual(P.term(school, RULES, 200), [])
        self.assertEqual((school["mages"], school["lore"], P.schooled(school["lore"], RULES)), (200, 800, 4))
        P.term(school, RULES, 200, burned=900)
        self.assertLess(school["mages"], 30)
        self.assertEqual(P.schooled(school["lore"], RULES), 1)
        self.assertEqual([e["kind"] for e in P.term(school, RULES, 200, 5, burned=1000)], ["academy_ends"])
        self.assertEqual((school["mages"], school["lore"], P.term(school, RULES, 200)), (0, 0, []))

    def test_turning_a_people_has_a_tipping_point_and_a_strong_watch_stops_it(self):
        def after(share, spies, watch):
            for year in range(200):
                share = P.turned(share, spies if year < 30 else 0, watch, RULES)
            return share
        self.assertEqual((after(50, 0, 1000), after(0, 10, 1000)), (0, 0))
        self.assertGreater(after(100, 0, 1000), 500)  # past the point it spreads by itself
        self.assertGreater(after(0, 100, 1000), 500)  # and it outlives the spies
        self.assertEqual((after(100, 0, 3000), after(0, 100, 3000)), (0, 0))

if __name__ == "__main__":
    unittest.main()
