"""The living map, steps 2 and 3: the numbers and their refusals, the
switch "world_living" (off, and read by nothing in a run), the ground, a new state and its fingerprint; then people
moving, with nobody made or lost. Every sheet here is made up in the test: no map file is read and no model is asked."""
import ast
import copy
import json
import os
import re
import subprocess
import sys
import unittest

from .helpers import ROOT, TmpCase, fresh_python, refusal, REPO
from .test_living_hexes import clean
from .test_world_turn import FAMILY, ships_on

from worldengine import hexes, living

SIX = {"rate": 300, "top": 2000, "press": 0, "margin": 200, "stand": 3, "calm": 1000}
RANGES = {"rate": (0, 1000), "top": (1000, 4000), "press": (0, 4000), "margin": (0, 4000), "stand": (1, 1000),
          "calm": (0, 1000000)}
WIDE, TALL = 12, 8                                                   # the made-up sheets of the moving tests
SHEET = WIDE * TALL


def on_columns(low, high, count):
    """One realm's people: `count` on every hex of columns low to high, nobody elsewhere."""
    return [count if low <= i % WIDE <= high else 0 for i in range(SHEET)]


def level(count, room=4000):
    """A level sheet, Amber on columns 0 to 4 and Birch on columns 6 to 10, `count` a hex."""
    ground = living.ground(WIDE, TALL, [room] * SHEET)
    return ground, living.new(ground, ["Amber", "Birch"], [on_columns(0, 4, count), on_columns(6, 10, count)])


UNEVEN_ROOM = [0 if i % WIDE == 11 else 1000 + 1000 * ((3 * (i % WIDE) + 5 * (i // WIDE)) % 7) for i in range(SHEET)]
UNEVEN_EASE = [300 + 100 * ((i % WIDE + 2 * (i // WIDE)) % 8) for i in range(SHEET)]


def uneven():
    """Rooms from 1000 to 7000, a column of water down the east side, ease from 300 to 1000; 3000 a hex."""
    ground = living.ground(WIDE, TALL, UNEVEN_ROOM, UNEVEN_EASE)
    return ground, living.new(ground, ["Amber", "Birch"], [on_columns(0, 4, 3000), on_columns(6, 10, 3000)])


def spec_mark(state, numbers):
    """The fingerprint as the spec first wrote it down, before the review added `offered` to what is stored: the
    first four values were worked on this layout, and the tests still hold the build to them through it."""
    rules = [part for key in sorted(numbers) for part in (key, numbers[key])]
    return hexes.mark("toonanvil-living", state["format"], state["step"], len(state["realms"]), *state["realms"],
                      *rules, *state["people"], *state["carry"], state["holder"], state["rival"], state["lead"])


def run(state, ground, numbers, steps, each=None):
    """`steps` steps on; `each(state, report)` is called after every one. Gives the last state and report."""
    report = None
    for _ in range(steps):
        state, report = living.step(state, ground, numbers)
        if each:
            each(state, report)
    return state, report


class LivingSwitch(TmpCase):
    def test_the_switch_ships_on_and_only_a_true_true_is_on(self):
        self.assertEqual(living.SWITCH, "world_living")
        ships_on(self, living.on, "world_living")

    def test_the_numbers_as_shipped(self):
        self.assertEqual(living.DEFAULTS, SIX)
        self.assertEqual(living.LIMITS, RANGES)
        self.assertEqual(living.numbers(), SIX)
        shipped = json.loads((ROOT / living.FILE).read_text(encoding="utf-8"))
        self.assertEqual(sorted(shipped), sorted([*SIX, "note"]))
        self.assertEqual({k: v for k, v in shipped.items() if k != "note"}, SIX)
        self.assertIsInstance(shipped["note"], str)
        self.assertTrue(shipped["note"].strip())
        self.assertNotIn("note", living.numbers())

class LivingNumbers(TmpCase):
    def put(self, value):
        file = self.tmp / "config" / "world_living.json"
        file.parent.mkdir(exist_ok=True)
        file.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")

    def refused(self, pattern, over=None):
        with self.assertRaisesRegex(ValueError, pattern) as caught:
            living.numbers(self.tmp, over=over)
        self.assertNotIn("\n", str(caught.exception))                # one plain line, whatever the refusal
        return str(caught.exception)

    def test_a_missing_file_or_key_is_the_default(self):
        self.assertEqual(living.numbers(self.tmp), SIX)              # no file
        self.put({})
        self.assertEqual(living.numbers(self.tmp), SIX)
        self.put({"note": "words, not a number", "rate": 120, "stand": 7})
        self.assertEqual(living.numbers(self.tmp), {**SIX, "rate": 120, "stand": 7})
        self.assertEqual(living.DEFAULTS, SIX)                       # the defaults were not written on

    def test_every_bad_number_is_refused_by_name(self):
        for key, (low, high) in RANGES.items():
            line = rf"^world_living\.json: {key} must be a whole number from {low} to {high}$"
            for bad in (low - 1, high + 1, True, 1.5, "3", None):
                self.put({key: bad})
                self.refused(line)
            for edge in (low, high):                                 # both ends of the range are inside it; the other
                self.put({"rate": 0, "top": 1000, key: edge})        # numbers are set low so only the range is asked
                self.assertEqual(living.numbers(self.tmp)[key], edge)
        self.put({"speed": 5})
        self.assertEqual(self.refused("speed"), "world_living.json: speed is not a number this file has")
        for not_a_table in ([300, 2000], "300", 7, "{ broken"):
            self.put(not_a_table if not_a_table == "{ broken" else json.dumps(not_a_table))
            self.refused(r"^world_living\.json: .*\{ \.\.\. \}")
        self.put("[" * 100000)                                       # brackets nested past what Python will follow
        self.refused(r"^world_living\.json: the file cannot be read")
        # A number written twice: the later one would win without a word, so the file is refused by that number's name.
        self.put('{"rate": 300, "rate": 200}')
        self.assertEqual(self.refused("twice"), "world_living.json: rate is written twice; write it once")

    def test_a_file_that_cannot_be_opened_is_refused_in_one_sentence(self):
        (self.tmp / "config" / "world_living.json").mkdir(parents=True)      # a folder where the file should be
        self.refused(r"^world_living\.json: the file cannot be read")
        (self.tmp / "config" / "pipeline.json").mkdir()
        self.assertIs(living.on(self.tmp), False)

    def test_over_is_laid_on_the_file_and_checked_the_same(self):
        self.put({"rate": 120, "margin": 50})
        self.assertEqual(living.numbers(self.tmp, over={"rate": 200, "press": 1000}),
                         {**SIX, "rate": 200, "margin": 50, "press": 1000})
        self.assertEqual(living.numbers(self.tmp, over={}), {**SIX, "rate": 120, "margin": 50})
        self.refused(r"world_living\.json: stand must be a whole number from 1 to 1000", over={"stand": 0})
        self.refused(r"world_living\.json: rate must be a whole number from 0 to 1000", over={"rate": 2.0})
        self.refused("speed is not a number this file has", over={"speed": 1})
        self.put({"rate": 5000})                                     # a bad file is not mended by a good flag elsewhere
        self.refused("rate must be a whole number", over={"press": 10})
        self.assertEqual(living.numbers(self.tmp, over={"rate": 10})["rate"], 10)    # the flag is what is checked

    def test_numbers_that_would_never_settle_are_refused(self):
        for over, product, allowed in (
                ({}, 5_400_000_000, True),
                ({"rate": 666}, 11_988_000_000, True),
                ({"rate": 667}, 12_006_000_000, False),
                ({"press": 1000}, 10_800_000_000, True),
                ({"rate": 333, "press": 1000}, 11_988_000_000, True),
                ({"rate": 334, "press": 1000}, 12_024_000_000, False),
                ({"press": 1300}, 12_420_000_000, False)):
            got = {**SIX, **over}
            self.assertEqual(got["rate"] * got["top"] * (1000 + got["press"]) * 9, product)    # the sum, by hand
            self.assertEqual(product <= 12_000_000_000, allowed)
            if allowed:
                self.assertEqual(living.numbers(self.tmp, over=over), got)
            else:
                said = self.refused("never settle", over=over)
                self.assertIn("no more than 1,333,333,333", said)
                self.assertTrue(said.startswith("world_living.json: rate, top and press are too high together"))
        self.assertEqual(living.numbers(self.tmp, over={"rate": 0, "top": 4000, "press": 4000})["rate"], 0)
        self.put({"rate": 667})                                      # and the same from the file as from a flag
        self.refused("never settle")


class LivingState(unittest.TestCase):
    def tiny(self):
        ground = living.ground(2, 1, [4000, 4000])
        return ground, living.new(ground, ["Amber"], [[4000, 0]])

    def test_the_ground_is_checked(self):
        ground = living.ground(3, 2, [4000, 0, 10 ** 9, 1, 2, 3])
        self.assertEqual(sorted(ground), ["ease", "near", "room", "tall", "wide"])
        self.assertEqual((ground["wide"], ground["tall"]), (3, 2))
        self.assertEqual(ground["ease"], [1000] * 6)
        self.assertEqual(ground["near"], hexes.near(3, 2))
        self.assertEqual(ground["room"], [4000, 0, 10 ** 9, 1, 2, 3])
        self.assertEqual(living.ground(3, 1, [1, 2, 3], [0, 500, 1000])["ease"], [0, 500, 1000])
        room = [5, 5]
        made = living.ground(2, 1, room)
        room[0] = 9                                                  # the caller's list is not the ground's
        self.assertEqual(made["room"], [5, 5])
        for said, args in (
                ("room must have one number for each of the 3 hexes, not 2", (3, 1, [1, 2])),
                ("ease must have one number for each of the 3 hexes, not 4", (3, 1, [1, 2, 3], [1, 2, 3, 4])),
                ("room on hex 1 must be a whole number from 0 to 1,000,000,000, not -1", (3, 1, [1, -1, 3])),
                ("room on hex 0 must be a whole number from 0 to 1,000,000,000, not 1000000001", (1, 1, [10 ** 9 + 1])),
                ("ease on hex 2 must be a whole number from 0 to 1,000, not 1001", (3, 1, [1, 2, 3], [0, 0, 1001])),
                ("ease on hex 0 must be a whole number from 0 to 1,000, not -1", (1, 1, [1], [-1])),
                ("room on hex 0 must be a whole number from 0 to 1,000,000,000, not 1.5", (1, 1, [1.5])),
                ("room on hex 0 must be a whole number from 0 to 1,000,000,000, not True", (1, 1, [True])),
                ("ease on hex 0 must be a whole number from 0 to 1,000, not 2.0", (1, 1, [1], [2.0])),
                ("ease on hex 0 must be a whole number from 0 to 1,000, not False", (1, 1, [1], [False])),
                ("the sheet must be a whole number of hexes wide and tall", (0, 1, [])),
                ("the sheet must be a whole number of hexes wide and tall", (2, True, [1, 1]))):
            refusal(self, ValueError, lambda: living.ground(*args), said)

    def test_a_new_state_by_hand(self):
        ground = living.ground(3, 1, [4000, 4000, 4000])
        realms, amber, birch = ["Amber", "Birch"], [5, 5, 0], [3, 5, 0]
        state = living.new(ground, realms, [amber, birch])
        self.assertEqual(sorted(state), ["carry", "format", "holder", "lead", "offered", "people", "realms", "rival",
                                         "step"])
        self.assertEqual(state, {"format": 1, "step": 0, "realms": ["Amber", "Birch"],
                                 "people": [[5, 5, 0], [3, 5, 0]], "carry": [[0, 0, 0], [0, 0, 0]],
                                 "holder": [0, -1, -1],              # most; a tie for most; nobody there
                                 "rival": [-1, -1, -1], "lead": [0, 0, 0], "offered": [0, 0, 0]})
        realms.append("Cedar")
        amber[0] = 99
        birch[2] = 99
        self.assertEqual((state["realms"], state["people"]), (["Amber", "Birch"], [[5, 5, 0], [3, 5, 0]]))
        state["carry"][0][0] = 7                                     # each realm's carry is a list of its own
        self.assertEqual(state["carry"][1], [0, 0, 0])
        self.assertEqual(state["lead"], [0, 0, 0])
        state["lead"][0] = 7                                         # and so are lead and offered
        self.assertEqual(state["offered"], [0, 0, 0])
        three = living.new(ground, ["Amber", "Birch", "Cedar"], [[1, 2, 0], [2, 2, 7], [0, 1, 7]])
        self.assertEqual(three["holder"], [1, -1, -1])               # the second realm; ties of two, low and high
        self.assertEqual(living.new(ground, [], [])["holder"], [-1, -1, -1])
        self.assertEqual(json.loads(json.dumps(state)), state)       # plain lists and numbers: it stores as it is

    def test_a_state_that_cannot_be_is_refused_in_words(self):
        ground = living.ground(3, 1, [4000, 0, 4000])
        for said, realms, people in (
                ("two realms are both named Amber", ["Amber", "Amber"], [[0, 0, 0], [0, 0, 0]]),
                ("every realm must have a name", ["Amber", ""], [[0, 0, 0], [0, 0, 0]]),
                ("every realm must have a name", ["  "], [[0, 0, 0]]),
                ("every realm must have a name", [7], [[0, 0, 0]]),
                ("the realm name Amber2 holds a digit", ["Amber2"], [[0, 0, 0]]),
                # Numbers that are not the ten digits: a half, a Roman nine, the Chinese three.
                ("holds a digit", ["Legion \u00bd"], [[0, 0, 0]]),
                ("holds a digit", ["Clan \u2168"], [[0, 0, 0]]),
                ("holds a digit", ["\u4e09"], [[0, 0, 0]]),
                # One spelling for one name: a space at an end, an accent written as a letter and a mark (which looks
                # the same as the one letter and would be a second realm), half a character, a line break.
                ("must have no space at either end", [" Amber", "Amber"], [[0, 0, 0], [0, 0, 0]]),
                ("must have no space at either end", ["Amber "], [[0, 0, 0]]),
                ("an accented letter must be written as one letter", ["Am\u00e9", "Ame\u0301"], [[0, 0, 0], [0, 0, 0]]),
                ("no odd character", ["A\ud800"], [[0, 0, 0]]),
                ("no odd character", ["Am\nber"], [[0, 0, 0]]),
                ("a map may have at most 1,000 realms, not 1,001", ["R" + "x" * n for n in range(1001)],
                 [[0, 0, 0]] * 1001),
                ("people must have one list for each of the 2 realms, not 1", ["Amber", "Birch"], [[0, 0, 0]]),
                ("the people of Birch must have one count for each of the 3 hexes, not 2", ["Amber", "Birch"],
                 [[0, 0, 0], [0, 0]]),
                ("the people of Amber on hex 2 must be a whole number of 0 or more, not -1", ["Amber"], [[0, 0, -1]]),
                ("the people of Amber on hex 0 must be a whole number of 0 or more, not 1.5", ["Amber"], [[1.5, 0, 0]]),
                ("the people of Amber on hex 0 must be a whole number of 0 or more, not True", ["Amber"],
                 [[True, 0, 0]]),
                ("Amber has people on hex 1, which is water or closed ground", ["Amber"], [[0, 1, 0]]),
                ("Birch has more than 1,000,000,000 people in all", ["Amber", "Birch"],
                 [[10 ** 9, 0, 0], [10 ** 9, 0, 1]])):
            with self.assertRaises(ValueError, msg=said) as caught:
                living.new(ground, realms, people)
            self.assertIn(said, str(caught.exception))
            self.assertNotIn("\n", str(caught.exception))
        full = living.new(ground, ["Amber", "Birch"], [[10 ** 9, 0, 0], [0, 0, 10 ** 9]])   # a billion each is allowed
        self.assertEqual(full["holder"], [0, -1, 1])
        accented = living.new(ground, ["Am\u00e9", "Two Rivers"], [[1, 0, 0], [0, 0, 0]])   # the one letter is allowed
        self.assertRegex(living.mark(accented, SIX), "^[0-9a-f]{64}$")
        self.assertEqual(len(living.new(ground, ["R" + "x" * n for n in range(1000)], [[0, 0, 0]] * 1000)["realms"]),
                         1000)                                       # and a thousand realms are

    def test_a_thousand_realms_keep_pressing_inside_eight_bytes(self):
        """The widest pressing sum there can be: 999 other realms of a billion each beside a hex that feeds one, at
        the most `press`. It is under 2^63, which is why a map may have no more than 1,000 realms."""
        self.assertEqual((living.MOST, living.REALMS, RANGES["press"][1]), (10 ** 9, 1000, 4000))
        self.assertLess(4000 * (999 * 10 ** 9 * 1000 // 1), 2 ** 63)
        self.assertGreater(4000 * (2400 * 10 ** 9 * 1000 // 1), 2 ** 63)     # and 2,400 realms would pass it

    def test_the_fingerprint_of_a_tiny_state(self):
        _, state = self.tiny()
        want = "20c5c9d44bb89e5aefd578fce41e4725b143a9386ad812d79f36164278720737"
        self.assertEqual(living.mark(state, living.DEFAULTS), want)
        # The same bytes laid out by hand, so the order written in the spec is what is pinned, not this code's own:
        # the spec's own value first (K1, worked before `offered` was stored), then with `offered` last.
        spec = ("toonanvil-living", 1, 0, 1, "Amber", "calm", 1000, "margin", 200, "press", 0, "rate", 300, "stand", 3,
                "top", 2000, [4000, 0], [0, 0], [0, -1], [-1, -1], [0, 0])
        self.assertEqual(hexes.mark(*spec), "ab737fce8c07987c91148f91ab62e4208ad1ede48901f2e8e50a8ed221f97139")
        self.assertEqual(spec_mark(state, living.DEFAULTS), hexes.mark(*spec))
        self.assertEqual(hexes.mark(*spec, [0, 0]), want)
        backwards = dict(reversed(list(living.DEFAULTS.items())))    # the order the numbers are held in is not in it
        self.assertEqual(living.mark(state, backwards), want)

    def test_the_fingerprint_covers_everything_stored(self):
        ground = living.ground(3, 1, [4000, 4000, 4000])
        state = living.new(ground, ["Amber", "Birch"], [[5, 5, 0], [3, 5, 0]])
        base = living.mark(state, SIX)
        seen = {base}

        def changed(path, value, numbers=SIX):
            other = copy.deepcopy(state)
            at = other
            for key in path[:-1]:
                at = at[key]
            if path:
                at[path[-1]] = value
            got = living.mark(other, numbers)
            self.assertNotIn(got, seen, (path, value, numbers))      # unlike the base and unlike every other change
            seen.add(got)

        changed(("people", 0, 0), 6)
        changed(("people", 1, 2), 1)
        changed(("carry", 0, 1), 1)
        changed(("carry", 1, 1), 1)                                  # the same carry, the other realm: another state
        changed(("holder", 1), 1)
        changed(("rival", 0), 1)
        changed(("lead", 2), 1)
        changed(("offered", 2), 1)
        changed(("step",), 1)
        changed(("format",), 2)
        changed(("realms", 0), "Amberr")
        changed(("realms",), ["Birch", "Amber"])
        for key in SIX:
            changed((), None, {**SIX, key: SIX[key] + 1})
        self.assertEqual(living.mark(copy.deepcopy(state), dict(SIX)), base)    # and an equal state marks the same

    def test_no_float_no_clock_no_dice(self):
        self.assertEqual(clean(ROOT / "living.py"), [])
        # `clean` is a list of what is barred; this is the list of what is let in, and it is short.
        tree = ast.parse((ROOT / "living.py").read_text(encoding="utf-8"))
        loaded = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
        loaded += [f"{'.' * n.level}{n.module or ''}:{a.name}" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
                   for a in n.names]
        self.assertEqual(sorted(loaded), [".:Asked", ".:ROOT", ".:hexes", "__future__:annotations", "argparse", "json",
                                          "pathlib:Path", "sys", "unicodedata"])


class LivingPeople(TmpCase):
    """Step 3: people move hex to hex toward less crowded ground, and nobody is made or lost by it."""

    def row(self, room, people, ease=None, numbers=SIX, realms=("Amber",)):
        """One step on a sheet one hex tall: (the new state, the report)."""
        ground = living.ground(len(room), 1, room, ease)
        return living.step(living.new(ground, realms, people), ground, numbers)

    def test_two_hexes_by_hand(self):
        ground = living.ground(2, 1, [4000, 4000])
        state = living.new(ground, ["Amber"], [[4000, 0]])
        start = living.mark(state, SIX)
        # Step 1: scores 1000 and 2000, pull 1,000,000; 4000 x 300 x 1,000,000 = 200 x 6,000,000,000.
        state, report = living.step(state, ground, SIX)
        self.assertEqual((state["people"], state["carry"]), ([[3800, 200]], [[0, 0]]))
        self.assertEqual(report, {"step": 1, "moved": [200], "pressed": [0], "ledger": [], "added": [0],
                                  "removed": [0], "moving": 50000, "events": []})
        self.assertEqual(state, {"format": 1, "step": 1, "realms": ["Amber"], "people": [[3800, 200]],
                                 "carry": [[0, 0]], "holder": [0, -1], "rival": [-1, 0], "lead": [0, 1],
                                 "offered": [0, 0]})
        # (The 200 who arrived on hex 1, which nobody holds, lead there for the first step: tests/test_living_fronts.)
        self.assertNotEqual(living.mark(state, SIX), start)
        # Step 2: scores 1050 and 1950, pull 900,000; 3800 x 300 x 900,000 = 171 x 6,000,000,000.
        state, report = living.step(state, ground, SIX)
        self.assertEqual((state["people"], state["carry"]), ([[3629, 371]], [[0, 0]]))
        self.assertEqual((report["step"], report["moved"], report["moving"]), (2, [171], 171 * 1000000 // 4000))
        # Step 3: scores 1093 and 1908, pull 815,000; 3629 x 300 x 815,000 = 887,290,500,000 = 147 x 6e9 and a rest.
        state, report = living.step(state, ground, SIX)
        self.assertEqual((state["people"], state["carry"]), ([[3482, 518]], [[5290500000, 0]]))
        self.assertEqual((report["step"], report["moved"], report["moving"]), (3, [147], 36750))
        self.assertEqual(state["step"], 3)

    def test_a_thin_people_moves_because_the_remainder_is_carried(self):
        ground = living.ground(2, 1, [4000, 4000])
        state = living.new(ground, ["Amber"], [[50, 0]])
        for n in range(1, 34):                                       # 50 x 300 x 12,000 = 180,000,000 a step, owed
            state, report = living.step(state, ground, SIX)
            self.assertEqual((state["people"], state["carry"]), ([[50, 0]], [[180000000 * n, 0]]))
            self.assertEqual((report["moved"], report["moving"]), ([0], 0))
        self.assertEqual(state["carry"], [[5940000000, 0]])
        state, report = living.step(state, ground, SIX)              # step 34: 6,120,000,000 is one person and a rest
        self.assertEqual((state["people"], state["carry"]), ([[49, 1]], [[120000000, 0]]))
        self.assertEqual((report["moved"], report["moving"]), ([1], 20000))

    def test_a_big_hex_does_not_flood_a_small_one(self):
        """The pull is 1000 x 1000 x 500 // 9000 = 55,555, so 24 go; unscaled, 450 would have: nearly all the small
        hex feeds, in one step."""
        state, report = self.row([9000, 500], [[9000, 0]])
        self.assertEqual((state["people"], state["carry"]), ([[8976, 24]], [[5998500000, 0]]))
        self.assertEqual(report["moved"], [24])
        back, _ = self.row([500, 9000], [[0, 9000]])                 # and the same from the other side
        self.assertEqual((back["people"], back["carry"]), ([[24, 8976]], [[0, 5998500000]]))

    def test_three_in_a_row_by_hand(self):
        """The middle hex's neighbours are east first: pulls 250,000 east and 1,000,000 west, 375 leave, 75 and 300."""
        state, report = self.row([4000, 4000, 2000], [[0, 6000, 0]], ease=[1000, 1000, 500])
        self.assertEqual((state["people"], state["carry"]), ([[300, 5625, 75]], [[0, 0, 0]]))
        self.assertEqual((report["moved"], report["moving"]), ([375], 62500))

    def test_hard_ground_is_entered_more_slowly(self):
        state, report = self.row([4000, 4000, 4000], [[0, 6000, 0]], ease=[1000, 1000, 500])
        self.assertEqual((state["people"], state["carry"]), ([[300, 5550, 150]], [[0, 0, 0]]))
        self.assertEqual(report["moved"], [450])
        shut, report = self.row([4000, 4000, 4000], [[0, 6000, 0]], ease=[1000, 1000, 0])    # ease 0: not entered
        self.assertEqual((shut["people"], report["moved"]), ([[300, 5700, 0]], [300]))

    def test_pressing_by_hand(self):
        two = ("Amber", "Birch")
        people = [[4000, 0, 0], [0, 0, 4000]]
        apart = living.numbers(self.tmp)                             # as shipped: press 0
        self.assertEqual(apart, SIX)
        state, report = self.row([4000] * 3, people, numbers=apart, realms=two)
        self.assertEqual(state["people"], [[3800, 200, 0], [0, 200, 3800]])
        self.assertEqual((report["moved"], report["moving"]), ([200, 200], 50000))
        # press 1000: hex 1 sees 4000 others on ground that feeds 12,000: foes 333, score 1667, gap 667, 133 leave.
        pressed = living.numbers(self.tmp, over={"press": 1000})
        state, report = self.row([4000] * 3, people, numbers=pressed, realms=two)
        self.assertEqual(state["people"], [[3867, 133, 0], [0, 133, 3867]])
        self.assertEqual(state["carry"], [[2400000000, 0, 0], [0, 0, 2400000000]])
        self.assertEqual((report["moved"], report["pressed"]), ([133, 133], [0, 0]))
        # Unlike rooms, 1000, 4000 and 9000, so that "the ground round a hex" is the sum of its rooms and nothing else.
        # Amber, 900 on hex 0: scores 2000 - 900 = 1100 there (no foes on hexes 0 and 1). Hex 1 is empty and sees
        # Birch's 4000 on ground that feeds 14,000: foes 285, score 1715. The gap of 615 is scaled by the smaller
        # room over its own (1000 over 1000): 900 x 300 x 615,000 = 27 x 6,000,000,000 and 4,050,000,000 over.
        # Birch, 4000 on hex 2: 2000 - 444 = 1556. Hex 1 sees Amber's 900 on 14,000: foes 64, score 1936. The gap of
        # 380 is scaled 4000 over 9000 (168,888): 4000 x 300 x 168,888 = 33 x 6,000,000,000 and 4,665,600,000 over.
        state, report = self.row([1000, 4000, 9000], [[900, 0, 0], [0, 0, 4000]], numbers=pressed, realms=two)
        self.assertEqual((state["people"], report["moved"]), ([[873, 27, 0], [0, 33, 3967]], [27, 33]))
        self.assertEqual(state["carry"], [[4050000000, 0, 0], [0, 0, 4665600000]])

    def test_nobody_is_pressed_into_the_water(self):
        """Under pressing a full hex's score goes below nought, and water scores nought: only the rule that ground
        with no room is never entered keeps people out of it. Here both peoples are hemmed in and nobody moves."""
        ground = living.ground(3, 1, [0, 1000, 1000])
        state = living.new(ground, ["Amber", "Birch"], [[0, 3000, 0], [0, 3100, 3000]])
        for _ in range(20):
            state, report = living.step(state, ground, {**SIX, "press": 1000})
            self.assertEqual(([row[0] for row in state["people"]], report["moved"]), ([0, 0], [0, 0]))
        self.assertEqual(state["people"], [[0, 3000, 0], [0, 3100, 3000]])

    def test_a_state_that_is_not_whole_is_refused_by_the_step(self):
        """The step is what a caller holding a stored state will call: it takes neither the state nor the numbers on
        trust. Before this a short carry lost a whole realm without a word."""
        ground = living.ground(3, 1, [1000] * 3)
        good = living.new(ground, ["Amber", "Birch"], [[900, 0, 0], [0, 0, 900]])
        self.assertEqual(living.step(good, ground, SIX)[0]["people"], [[860, 40, 0], [0, 40, 860]])

        def refused(words, numbers=SIX, **change):
            state = {**copy.deepcopy(good), **change}
            with self.assertRaises(ValueError, msg=change) as caught:
                living.step(state, ground, numbers)
            self.assertSays(str(caught.exception), words, never=("\n",))

        refused("people and carry must each have one list for each of the 2 realms", carry=[[0, 0, 0]])
        refused("people and carry must each have one list for each of the 2 realms", people=[[900, 0, 0]])
        refused("people and carry must each have one list", carry=[[0, 0, 0]] * 3)
        refused("every list of people must hold one whole number of 0 or more for each of the 3 hexes",
                people=[[900.0, 0, 0], [0, 0, 900]])
        for key, bad in (("people", [[900, 0], [0, 0, 900]]), ("people", [[900, 0, -1], [0, 0, 900]]),
                         ("people", [[True, 0, 0], [0, 0, 900]]), ("carry", [[0, 0, 0], [0, 0, 0.5]]),
                         ("carry", [[0, 0, 0], [0, -1, 0]]), ("holder", [0, -1]), ("holder", [0, -2, 1]),
                         ("rival", [-1, -1, "1"]), ("lead", [0, 0, -1]), ("lead", [0, 0]), ("offered", [0, 0, None])):
            refused(f"every list of {key} must hold one whole number", **{key: bad})
        for key, bad, most in (("holder", [0, -1, 2], "1"), ("rival", [5, -1, -1], "1"), ("offered", [0, 2, 0], "1"),
                               ("people", [[10 ** 9, 1, 0], [0, 0, 900]], "1,000,000,000")):
            refused(f"a number of {key} is too large: the most is {most}", **{key: bad})
        for key in good:                                             # whichever part is missing, one plain sentence
            with self.assertRaisesRegex(ValueError, f"not whole: {key} is missing"):
                living.step({k: v for k, v in good.items() if k != key}, ground, SIX)
        for key in ("near", "room", "ease"):
            with self.assertRaisesRegex(ValueError, f"not whole: {key} is missing"):
                living.step(good, {k: v for k, v in ground.items() if k != key}, SIX)
        with self.assertRaisesRegex(ValueError, "near and ease of the ground must have one entry"):
            living.step(good, {**ground, "ease": [1000]}, SIX)
        refused("the state is of format 2; this step reads format 1 only", format=2)
        refused("step must be a whole number of 0 or more, not 'x'", step="x")
        gone = copy.deepcopy(good)
        del gone["offered"]                                          # a state stored before `offered` was
        with self.assertRaisesRegex(ValueError, "offered is missing or is not a list"):
            living.step(gone, ground, SIX)
        refused("something the step reads is missing or is not a list", lead=7)
        # The numbers are held to their ranges here too: a caller can hand in a dictionary that no loader checked.
        refused("rate must be a whole number from 0 to 1000", numbers={**SIX, "rate": 300.0})
        refused("stand must be a whole number from 1 to 1000", numbers={**SIX, "stand": 0})
        refused("press must be a whole number from 0 to 4000", numbers={**SIX, "press": True})
        refused("margin is missing", numbers={k: v for k, v in SIX.items() if k != "margin"})

    def test_ground_that_closes_under_people_is_said_not_passed_over(self):
        """The land is given anew each step. Where it closes under a people they could never leave, and the holder
        would be wiped: the step says so, and a set pin of 0 there takes them off with its ledger row."""
        state = living.new(living.ground(3, 1, [4000] * 3), ["Amber"], [[0, 600, 0]])
        closed = living.ground(3, 1, [4000, 0, 4000])
        with self.assertRaisesRegex(ValueError, "Amber has people on hex 1, which is now water or closed ground"):
            living.step(state, closed, SIX)
        pins = [{"kind": "set", "realm": "Amber", "hexes": [1], "count": 0},
                {"kind": "set", "realm": "Amber", "hexes": [0], "count": 600}]
        after, report = living.step(state, closed, SIX, pins)
        self.assertEqual((after["people"], report["added"], report["removed"], len(report["ledger"])),
                         ([[600, 0, 0]], [600], [600], 2))

    def test_what_is_owed_lapses_where_nowhere_is_better_and_waits_where_nobody_is(self):
        ground = living.ground(2, 1, [4000, 4000])
        state = living.new(ground, ["Amber"], [[25, 25]])
        state["carry"][0] = [5, 7]                                   # level ground: no pull either way
        after, report = living.step(state, ground, SIX)
        self.assertEqual((after["people"], after["carry"], report["moved"]), ([[25, 25]], [[0, 0]], [0]))
        state = living.new(ground, ["Amber"], [[0, 50]])
        state["carry"][0] = [9, 0]                                   # nobody on hex 0 to go: its carry is left as it is
        after, _ = living.step(state, ground, SIX)
        self.assertEqual((after["people"], after["carry"]), ([[0, 50]], [[9, 180000000]]))

    def test_no_more_leave_than_are_there(self):
        """A carry no step could leave behind, put in by hand: everyone free goes, and nobody who is not there."""
        ground = living.ground(2, 1, [4000, 4000])
        state = living.new(ground, ["Amber"], [[5, 0]])
        state["carry"][0][0] = 10 * living.FULL
        after, report = living.step(state, ground, SIX)
        self.assertEqual((after["people"], report["moved"]), ([[0, 5]], [5]))

    def test_nobody_is_made_or_lost_in_any_step(self):
        over_full = level(7000)
        self.assertGreater(7000 * 1000 // 4000, 1000)                # more on a hex than it feeds
        for name, (ground, start) in (("level and thin", level(2000)), ("uneven", uneven()),
                                      ("level and over-full", over_full)):
            totals = [sum(row) for row in start["people"]]
            closed = [h for h, feeds in enumerate(ground["room"]) if not feeds]
            self.assertEqual(len(closed), 8 if name == "uneven" else 0)
            for press in (0, 1000):
                seen = []

                def law(state, report):
                    where = (name, press, state["step"])
                    self.assertEqual([sum(row) for row in state["people"]], totals, where)
                    self.assertGreaterEqual(min(min(row) for row in state["people"]), 0, where)
                    self.assertEqual([row[h] for row in state["people"] for h in closed if row[h]], [], where)
                    self.assertEqual((report["added"], report["removed"], report["ledger"]), ([0, 0], [0, 0], []))
                    seen.append(sum(report["moved"]))

                last, _ = run(start, ground, {**SIX, "press": press}, 500, law)
                self.assertEqual((last["step"], len(seen)), (500, 500))
                self.assertGreater(sum(seen), 0, (name, press))      # and people did move: the law was not idle
                self.assertNotEqual(last["people"], start["people"])

    def test_the_state_given_is_not_changed(self):
        ground, state = uneven()
        state, _ = run(state, ground, {**SIX, "press": 1000}, 7)     # a state with carries in it, not a fresh one
        self.assertTrue(any(any(row) for row in state["carry"]))
        before = copy.deepcopy((state, ground, SIX))
        numbers = dict(SIX, press=1000)
        after, _ = living.step(state, ground, numbers)
        self.assertEqual((state, ground, SIX), before)
        self.assertEqual(numbers, dict(SIX, press=1000))
        for key in ("realms", "people", "carry", "holder", "rival", "lead"):    # and nothing is shared with the new one
            self.assertIsNot(after[key], state[key], key)
        for mine, given in zip(after["people"] + after["carry"], state["people"] + state["carry"]):
            self.assertIsNot(mine, given)

    def test_people_settle(self):
        ground, state = level(2000)
        state, _ = run(state, ground, SIX, 300)
        late = []
        run(state, ground, SIX, 200, lambda _, report: late.append(report["moving"]))
        self.assertEqual(len(late), 200)
        self.assertLessEqual(max(late), 1000, late)                  # at or under `calm` as shipped, every step

    def test_a_slosh_is_shown_not_hidden(self):
        """Fullness near 1,500 with rate 1000 never comes to rest. The loader refuses such numbers; a caller who
        hands them in by hand gets a true report of it, and still nobody is made or lost."""
        ground = living.ground(WIDE, TALL, [4000] * SHEET)
        start = living.new(ground, ["Amber"], [[6 * (900 + (17 * i) % 201) for i in range(SHEET)]])
        total = sum(start["people"][0])
        wild = {**SIX, "rate": 1000}
        with self.assertRaisesRegex(ValueError, "never settle"):
            living.numbers(self.tmp, over={"rate": 1000})
        state, report = run(start, ground, wild, 300)
        self.assertGreater(report["moving"], 100000)
        self.assertEqual(sum(state["people"][0]), total)
        self.assertGreaterEqual(min(state["people"][0]), 0)
        calm, report = run(start, ground, SIX, 300)
        self.assertLess(report["moving"], 1000)
        self.assertEqual(sum(calm["people"][0]), total)

    def test_a_thin_people_reaches_all_the_land(self):
        ground = living.ground(WIDE, TALL, [100] * SHEET)
        start = living.new(ground, ["Amber"], [on_columns(0, 5, 60)])
        state, _ = run(start, ground, SIX, 600)
        self.assertEqual(state["people"][0].count(0), 0)
        self.assertEqual(sum(state["people"][0]), 48 * 60)
        state = start
        for _ in range(600):                                         # the same, with what is owed thrown away each step
            state, _ = living.step(state, ground, SIX)
            state["carry"] = [[0] * SHEET]
        self.assertGreaterEqual(state["people"][0].count(0), 30)

    def test_a_people_the_score_cannot_see_stands_still(self):
        """A floor of the rule, on record: a people thinner than one in a thousand of what a hex feeds is not seen
        by the score at all (3 * 1000 // 4000 is 0), so every hex looks empty, none looks better, and nobody moves."""
        self.assertEqual(3 * 1000 // 4000, 0)
        ground = living.ground(WIDE, TALL, [4000] * SHEET)
        start = living.new(ground, ["Amber"], [on_columns(0, 5, 3)])
        moved = []
        state, _ = run(start, ground, SIX, 200, lambda _, report: moved.append(report["moved"]))
        self.assertEqual((state["people"], state["carry"]), (start["people"], start["carry"]))
        self.assertEqual(moved, [[0]] * 200)

    def test_the_same_whichever_order_the_realms_come_in(self):
        ground = living.ground(WIDE, TALL, [4000] * SHEET)
        people = {"Amber": on_columns(0, 4, 2000), "Birch": on_columns(4, 8, 3000), "Cedar": on_columns(7, 11, 1000)}
        numbers = {**SIX, "press": 1000}
        ends = []
        for order in (("Amber", "Birch", "Cedar"), ("Cedar", "Amber", "Birch")):
            state, report = run(living.new(ground, order, [people[name] for name in order]), ground, numbers, 200)
            ends.append((dict(zip(order, state["people"])), dict(zip(order, state["carry"])),
                         dict(zip(order, report["moved"])), report["moving"]))
        self.assertEqual(ends[0], ends[1])
        self.assertNotEqual(ends[0][0], people)                      # and the 200 steps did something

    def test_pressing_keeps_peoples_apart(self):
        def shared(press):
            ground, state = level(2000)
            state, _ = run(state, ground, {**SIX, "press": press}, 500)
            amber, birch = state["people"]
            return sum(1 for a, b in zip(amber, birch) if a and b)

        mingled, pressed = shared(0), shared(1000)
        self.assertGreaterEqual(mingled, 10)
        self.assertLess(pressed * 2, mingled, (mingled, pressed))

    def test_only_whole_numbers_come_out(self):
        def leaves(thing):
            if isinstance(thing, dict):
                self.assertTrue(all(isinstance(key, str) for key in thing))
                thing = list(thing.values())
            if isinstance(thing, (list, tuple)):
                return [leaf for part in thing for leaf in leaves(part)]
            return [thing]

        ground, state = uneven()
        state, report = run(state, ground, {**SIX, "press": 1000}, 50)
        for what in (state, report):
            found = leaves(what)
            self.assertGreater(len(found), 8)
            for leaf in found:
                self.assertTrue(isinstance(leaf, str) or (isinstance(leaf, int) and not isinstance(leaf, bool)),
                                repr(leaf))
        self.assertEqual(sorted(report), ["added", "events", "ledger", "moved", "moving", "pressed", "removed", "step"])
        self.assertEqual(json.loads(json.dumps([state, report])), [state, report])

    def test_the_same_fingerprint_in_two_processes(self):
        """A dictionary or a set walked in hash order would show here: two fresh Pythons with different hash seeds
        must give the very mark worked in this one."""
        ground, state = uneven()
        numbers = {**SIX, "press": 1000}
        state, _ = run(state, ground, numbers, 50)
        here = living.mark(state, numbers)
        code = ("import tests.worldengine.test_living_board as t; ground, state = t.uneven(); "
                "n = {**t.SIX, 'press': 1000}; print(t.living.mark(t.run(state, ground, n, 50)[0], n))")
        for seed in (1, 4242):
            self.assertEqual(fresh_python(self, code, "", seed), here, seed)
        self.assertRegex(here, r"^[0-9a-f]{64}$")

    def test_stop_save_and_go_on_is_the_same_as_straight_through(self):
        ground, start = uneven()
        straight, _ = run(start, ground, SIX, 100)
        half, _ = run(start, ground, SIX, 50)
        self.assertTrue(any(any(row) for row in half["carry"]))      # there is something owed to be saved
        saved = json.loads(json.dumps(half))
        self.assertEqual(saved, half)
        resumed, _ = run(saved, ground, SIX, 50)
        self.assertEqual(resumed, straight)
        self.assertEqual(living.mark(resumed, SIX), living.mark(straight, SIX))
        saved = json.loads(json.dumps(half))
        saved["carry"] = [[0] * SHEET for _ in saved["realms"]]      # the carry thrown away at the stop: another story
        forgot, _ = run(saved, ground, SIX, 50)
        self.assertNotEqual(living.mark(forgot, SIX), living.mark(straight, SIX))
        self.assertEqual([sum(row) for row in forgot["people"]], [sum(row) for row in start["people"]])


if __name__ == "__main__":
    unittest.main()
