"""The living map, step 4: the DM's pins, passed to the step as
data. keep and shut are masks: they change who may move and where, and can make or lose nobody. set is the DM's
hand: every count it changes is a row of the ledger the step returns, so each realm's people after a step are its
people before, plus added, less removed. A pin that cannot be used is refused in words, named by its place, with the
state untouched. Every sheet here is made up in the test: no map file is read and no model is asked."""
import copy
import json
import unittest

from .helpers import fresh_python
from .test_living_board import SHEET, SIX, TALL, UNEVEN_EASE, UNEVEN_ROOM, WIDE, on_columns, uneven

from worldengine import living

ROOM, EASE = [4000, 4000, 2000], [1000, 1000, 500]                   # the row of the spec's worked case 4
QUIET = {"step": 1, "moved": [0], "pressed": [0], "ledger": [], "added": [0], "removed": [0], "moving": 0,
         "events": []}


def pin(kind, hexes, realm="Amber", count=None):
    """One pin as the DM's rulings would hand it over; `realm=None` and `count=None` leave the key out."""
    out = {"kind": kind, "hexes": list(hexes)}
    if realm is not None:
        out["realm"] = realm
    if count is not None:
        out["count"] = count
    return out


def totals(state):
    return [sum(row) for row in state["people"]]


def worked():
    """30 steps under pins of every kind: (the state, its mark and the mark of every step's ledger)."""
    numbers, ground = {**SIX, "press": 1000}, living.ground(WIDE, TALL, UNEVEN_ROOM, UNEVEN_EASE)
    pins = [pin("shut", [5 + WIDE * r for r in range(TALL)], realm=None), pin("keep", [2, 14, 26], count=2500),
            pin("set", [20, 3, 44], realm="Birch", count=700), pin("set", [20], count=0),
            pin("holder", [30, 54]), pin("never", [6], realm="Birch")]
    state, said = living.new(ground, ["Amber", "Birch"], [on_columns(0, 4, 3000), on_columns(6, 10, 3000)]), []
    for _ in range(30):
        state, report = living.step(state, ground, numbers, pins)
        said.append([report["ledger"], report["pressed"], report["moved"]])
    return state, living.mark(state, numbers) + " " + living.hexes.mark(json.dumps(said))


class LivingPins(unittest.TestCase):
    def row(self, pins, people=((0, 6000, 0),), realms=("Amber",)):
        """One step of worked case 4's row under these pins: (the new state, the report)."""
        ground = living.ground(3, 1, ROOM, EASE)
        return living.step(living.new(ground, realms, people), ground, SIX, pins)

    def test_shut_keep_and_set_by_hand(self):
        # With no pin 375 leave the middle hex: 75 east and 300 west (the step-3 test). shut on hex 0: the 300 stay.
        state, report = self.row([pin("shut", [0])])
        self.assertEqual((state["people"], state["carry"]), ([[0, 5925, 75]], [[0, 0, 0]]))
        self.assertEqual(report, {**QUIET, "moved": [75], "pressed": [300], "moving": 75 * 1000000 // 6000})
        # keep 5800 on hex 1: 200 are free. 200 x 300 x 1,250,000 = 75,000,000,000 = 12 x 6,000,000,000 and half.
        state, report = self.row([pin("keep", [1], count=5800)])
        self.assertEqual((state["people"], state["carry"]), ([[10, 5988, 2]], [[0, 3000000000, 0]]))
        self.assertEqual(report, {**QUIET, "moved": [12], "moving": 2000})
        # set 500 on hex 0: written down, then moving from [500, 6000, 0]. Hex 0 scores 2000 - 125 = 1875 and the
        # middle 500: a gap of 1375 counts as 1000, so 375 leave as before. 375 x 1,000,000 // 6500 = 57692.
        state, report = self.row([pin("set", [0], count=500)])
        self.assertEqual((state["people"], state["carry"]), ([[800, 5625, 75]], [[0, 0, 0]]))
        self.assertEqual(report, {**QUIET, "moved": [375], "added": [500], "moving": 57692,
                                  "ledger": [{"pin": 0, "realm": "Amber", "hex": 0, "was": 0, "now": 500}]})
        self.assertEqual(sum(state["people"][0]), 6000 + 500)
        self.assertEqual((state["step"], state["holder"], state["rival"], state["lead"]),    # no count pin touches who
                         (1, [-1, 0, -1], [0, -1, 0], [1, 0, 1]))     # holds: Amber leads on the ends, a first step

    def test_a_wall_holds_and_what_pressed_on_it_is_counted(self):
        ground = living.ground(WIDE, TALL, [4000] * SHEET)
        state = living.new(ground, ["Amber"], [on_columns(0, 5, 5000)])
        wall = [pin("shut", [6 + WIDE * r for r in range(TALL)])]
        east = [h for h in range(SHEET) if h % WIDE >= 6]
        pressed = moved = 0
        for _ in range(300):
            state, report = living.step(state, ground, SIX, wall)
            self.assertEqual([h for h in east if state["people"][0][h]], [], state["step"])
            self.assertEqual(totals(state), [240000], state["step"])
            self.assertEqual((report["ledger"], report["added"], report["removed"]), ([], [0], [0]))
            pressed += report["pressed"][0]
            moved += report["moved"][0]
        self.assertEqual((pressed, moved), (1125000, 0))             # level ground behind the wall: nowhere else to go
        free, _ = living.step(living.new(ground, ["Amber"], [on_columns(0, 5, 5000)]), ground, SIX)
        self.assertGreater(sum(free["people"][0][h] for h in east), 0)    # and without the wall they do cross

    def test_shut_with_no_realm_named_shuts_every_realm(self):
        two, people = ("Amber", "Birch"), [[0, 6000, 0], [0, 3000, 0]]
        state, report = self.row([pin("shut", [0], realm=None)], people, two)
        self.assertEqual([row[0] for row in state["people"]], [0, 0])
        self.assertTrue(all(report["pressed"]), report)
        self.assertEqual(totals(state), [6000, 3000])
        state, report = self.row([pin("shut", [0], realm="Birch")], people, two)    # named: only that realm
        self.assertGreater(state["people"][0][0], 0)
        self.assertEqual((state["people"][1][0], report["pressed"][0]), (0, 0))
        self.assertGreater(report["pressed"][1], 0)

    def test_people_behind_a_wall_may_leave(self):
        state, report = self.row([pin("shut", [1])])
        self.assertEqual(state["people"], [[300, 5625, 75]])
        self.assertEqual((report["moved"], report["pressed"]), ([375], [0]))

    def test_a_kept_count_is_never_fallen_under(self):
        ground = living.ground(WIDE, TALL, [4000] * SHEET)
        state = living.new(ground, ["Amber"], [[30000 if h == 40 else 0 for h in range(SHEET)]])
        kept = [pin("keep", [40], count=20000)]
        for _ in range(300):
            state, report = living.step(state, ground, SIX, kept)
            self.assertGreaterEqual(state["people"][0][40], 20000, state["step"])
            self.assertEqual(totals(state), [30000], state["step"])
            self.assertEqual((report["ledger"], report["added"], report["removed"]), ([], [0], [0]))
        self.assertEqual(state["people"][0][40], 20000)              # all who were free have gone, and no more
        self.assertGreater(sum(1 for n in state["people"][0] if n), 7)    # and they went on past the hexes beside it

    def test_a_keep_holds_only_the_realm_it_names(self):
        """Two realms of 3000 on one hex beside an empty one; Birch is kept. Amber alone moves: everyone on hex 0
        is 6000 on ground that feeds 6000, so the gap is 1000 and 3000 x 300 x 1,000,000 = 150 x 6,000,000,000."""
        ground = living.ground(2, 1, [6000, 6000])
        start = living.new(ground, ["Amber", "Birch"], [[3000, 0], [3000, 0]])
        state, report = living.step(start, ground, SIX, [pin("keep", [0], realm="Birch", count=3000)])
        self.assertEqual((state["people"], report["moved"]), ([[2850, 150], [3000, 0]], [150, 0]))
        state, report = living.step(start, ground, SIX, [pin("keep", [0], count=3000)])      # and the other way
        self.assertEqual((state["people"], report["moved"]), ([[3000, 0], [2850, 150]], [0, 150]))

    def test_keep_makes_nobody(self):
        state, report = self.row([pin("keep", [1], count=9000)])     # more are asked to stay than live there
        self.assertEqual((state["people"], state["carry"]), ([[0, 6000, 0]], [[0, 0, 0]]))
        self.assertEqual(report, QUIET)
        # Two keeps on one hex: the larger holds, whichever comes first.
        for pins in ([pin("keep", [1], count=5800), pin("keep", [1], count=100)],
                     [pin("keep", [1], count=100), pin("keep", [1], count=5800)]):
            state, report = self.row(pins)
            self.assertEqual((state["people"], report["moved"]), ([[10, 5988, 2]], [12]))
        state, report = self.row([pin("keep", [1], count=0)])        # a keep of nought holds nobody
        self.assertEqual(state["people"], [[300, 5625, 75]])

    def test_a_set_that_takes_away_is_counted_too(self):
        # From [0, 1000, 0]: the middle scores 1750, a gap of 250; pulls 62,500 and 250,000; 1000 x 300 x 312,500 is
        # 15 x 6,000,000,000 and 3,750,000,000 over; 15 by those pulls is 3 east and 12 west.
        state, report = self.row([pin("set", [1], count=1000)])
        self.assertEqual(report["ledger"], [{"pin": 0, "realm": "Amber", "hex": 1, "was": 6000, "now": 1000}])
        self.assertEqual((report["added"], report["removed"], report["moved"]), ([0], [5000], [15]))
        self.assertEqual((state["people"], state["carry"]), ([[12, 985, 3]], [[0, 3750000000, 0]]))
        self.assertEqual(report["moving"], 15 * 1000000 // 1000)     # of everyone there is after the DM's hand

    def test_a_set_that_changes_nothing_writes_no_row(self):
        plain, plain_report = self.row([])
        state, report = self.row([pin("set", [1], count=6000), pin("set", [0, 2], count=0)])
        self.assertEqual((state, report), (plain, plain_report))
        self.assertEqual((report["ledger"], report["added"], report["removed"]), ([], [0], [0]))
        # Set pins are applied in the order given, each row with its own pin's place and what it found there.
        state, report = self.row([pin("set", [0], count=500), pin("set", [0], count=200), pin("set", [0], count=200)])
        self.assertEqual(report["ledger"], [{"pin": 0, "realm": "Amber", "hex": 0, "was": 0, "now": 500},
                                            {"pin": 1, "realm": "Amber", "hex": 0, "was": 500, "now": 200}])
        self.assertEqual((report["added"], report["removed"], sum(state["people"][0])), ([500], [300], 6200))

    def test_every_step_balances_to_its_ledger(self):
        ground, state = uneven()
        script = {5: [pin("set", [2], count=9000)],                              # adds
                  12: [pin("set", [8], realm="Birch", count=0)],                 # takes away
                  30: [pin("set", [13, 14], count=5000), pin("keep", [13], count=4000)]}    # two hexes, then held
        rows = {}
        for n in range(1, 41):
            before = totals(state)
            state, report = living.step(state, ground, SIX, script.get(n, ()))
            self.assertEqual(state["step"], n)
            rows[n] = report["ledger"]
            for r, name in enumerate(state["realms"]):
                grew = report["added"][r] - report["removed"][r]
                self.assertEqual(sum(state["people"][r]), before[r] + grew, (n, name))
                change = sum(row["now"] - row["was"] for row in report["ledger"] if row["realm"] == name)
                self.assertEqual(change, grew, (n, name))
            self.assertGreaterEqual(min(min(row) for row in state["people"]), 0, n)
            if n not in script:
                self.assertEqual((report["ledger"], report["added"], report["removed"]), ([], [0, 0], [0, 0]), n)
            if n == 5:
                self.assertGreater(report["added"][0], 0)
                self.assertEqual((report["removed"], report["added"][1]), ([0, 0], 0))
            if n == 12:
                self.assertGreater(report["removed"][1], 0)
                self.assertEqual((report["added"], report["removed"][0]), ([0, 0], 0))
        self.assertEqual([(row["pin"], row["realm"], row["hex"], row["now"]) for n in (5, 12, 30) for row in rows[n]],
                         [(0, "Amber", 2, 9000), (0, "Birch", 8, 0), (0, "Amber", 13, 5000), (0, "Amber", 14, 5000)])

    def test_a_set_pin_every_step_is_a_pump_and_the_ledger_says_so(self):
        ground = living.ground(3, 1, ROOM, EASE)
        state = living.new(ground, ["Amber"], [[0, 6000, 0]])
        pump, pumped = [pin("set", [1], count=6000)], 0
        for n in range(100):
            before = sum(state["people"][0])
            state, report = living.step(state, ground, SIX, pump)
            self.assertEqual(report["removed"], [0])
            self.assertEqual(sum(row["now"] - row["was"] for row in report["ledger"]), report["added"][0])
            self.assertEqual(sum(state["people"][0]), before + report["added"][0])
            pumped += report["added"][0]
        self.assertGreater(pumped, 0)
        self.assertEqual(sum(state["people"][0]), 6000 + pumped)     # made from nothing, and every one on record
        held = living.new(ground, ["Amber"], [[0, 6000, 0]])
        for _ in range(100):                                         # the same place held by a mask makes nobody
            held, _ = living.step(held, ground, SIX, [pin("keep", [1], count=6000)])
        self.assertEqual(held["people"], [[0, 6000, 0]])

    def test_a_pin_that_cannot_be_used_is_refused_in_words(self):
        ground = living.ground(4, 1, ROOM + [0], EASE + [1000])      # hex 3 is water
        state = living.new(ground, ["Amber", "Birch"], [[0, 6000, 0, 0], [0, 0, 500, 0]])
        before = copy.deepcopy(state)

        def refused(pins, words, place=0):
            with self.assertRaises(ValueError, msg=pins) as caught:
                living.step(state, ground, SIX, pins)
            said = str(caught.exception)
            self.assertTrue(said.startswith(f"pin {place}: "), said)
            self.assertIn(words, said)
            self.assertNotIn("\n", said)
            self.assertEqual(state, before, pins)                    # nothing moved and nothing was set

        refused(["keep"], "a pin must be one { ... }")
        refused([None], "a pin must be one { ... }")
        refused([pin("grow", [1])], "the kind 'grow' is not one of keep, shut, set, holder, never")
        refused([{"realm": "Amber", "hexes": [1]}],
                "the pin names no kind; it must be one of keep, shut, set, holder, never")
        refused([pin("keep", [1], realm="Cedar", count=5)], "the realm 'Cedar' is not on this map")
        refused([pin("shut", [1], realm="Cedar")], "the realm 'Cedar' is not on this map")
        for kind in ("keep", "set", "holder", "never"):              # only shut may leave the realm out
            refused([pin(kind, [1], realm=None, count=5)], f"a {kind} pin must name its realm")
        for bad in (4, -1, True, "1", 1.5, None):
            refused([pin("shut", [0, bad])], "is not a hex of this sheet, whose hexes are 0 to 3")
        refused([{"kind": "shut", "realm": "Amber"}], "hexes must be a list of hex numbers")
        refused([{"kind": "shut", "realm": "Amber", "hexes": 1}], "hexes must be a list of hex numbers")
        for kind in ("keep", "set"):
            for bad in (-1, True, 1.5, "3"):
                refused([pin(kind, [1], count=bad)], "count must be a whole number of 0 or more")
            refused([pin(kind, [1])],                                # and it may not be left out
                    f"count must be a whole number of 0 or more, and a {kind} pin must give one")
        for kind in ("keep", "set", "holder", "never"):
            refused([pin(kind, [1, 3], count=5)], "hex 3 is water or closed ground")
        # The two clashes name both sides, and the pin they are found at is the later of the two.
        refused([pin("holder", [2]), pin("holder", [0, 2], realm="Birch")],
                "two pins cannot both hold: hex 2 must be held by Amber and by Birch", place=1)
        for pair in ([pin("holder", [2]), pin("never", [2])], [pin("never", [2]), pin("holder", [2])]):
            refused(pair, "two pins cannot both hold: hex 2 must be held by Amber and must never be", place=1)
        # A set that would take a realm past a billion: the whole step is refused, by the pin that did it.
        refused([pin("set", [0], count=10 ** 9)], "Amber would have more than 1,000,000,000 people in all")
        refused([pin("set", [2], count=7), pin("set", [0], count=10 ** 9 - 6006)], "Amber would have more than",
                place=1)
        refused([pin("shut", [0]), pin("keep", [1], count=-5)], "count must be a whole number", place=1)
        # No one set may pass a billion, whatever a later pin does: every count a set changes is a row to be stored.
        refused([pin("set", [0], count=10 ** 9 + 1)], "count must be no more than 1,000,000,000, not 1,000,000,001")
        refused([pin("set", [0], count=10 ** 30), pin("set", [0], count=0)], "count must be no more than 1,000,000,000")
        refused([pin("set", [2], count=7), pin("set", [0], count=10 ** 30), pin("set", [0], count=0)],
                "count must be no more than", place=1)
        # And what may be said is not refused: every one of these is a step like any other.
        for pins in ([pin("shut", [3])], [pin("shut", [0, 3], realm=None)], [pin("keep", [], count=5)],
                     [pin("holder", [2]), pin("holder", [2])], [pin("never", [2]), pin("never", [2])],
                     [pin("holder", [2]), pin("never", [2], realm="Birch")], [pin("keep", [1], count=10 ** 12)],
                     [pin("set", [0], count=10 ** 9 - 6000)], (pin("shut", (0,)),)):
            after, report = living.step(state, ground, SIX, pins)
            self.assertEqual((after["step"], report["step"]), (1, 1), pins)
            self.assertEqual(state, before, pins)
        after, report = living.step(state, ground, SIX, [pin("set", [0], count=10 ** 9 - 6000)])
        self.assertEqual((sum(after["people"][0]), report["added"]), (10 ** 9, [10 ** 9 - 6000, 0]))

    def test_the_pins_given_are_not_changed_and_holder_pins_move_nobody(self):
        ground, state = uneven()
        pins = [pin("holder", [30, 54]), pin("never", [6]), pin("never", [7], realm="Birch")]
        asked = copy.deepcopy(pins)
        plain, plain_report = living.step(state, ground, SIX)
        after, report = living.step(state, ground, SIX, pins)
        self.assertEqual(pins, asked)
        # holder and never rule who holds a hex (tests/test_living_fronts.py) and nothing else: every count, every
        # remainder and every line of the report but its events is that of a step without them.
        self.assertEqual((after["people"], after["carry"]), (plain["people"], plain["carry"]))
        self.assertEqual({**report, "events": []}, {**plain_report, "events": []})
        self.assertEqual([state["holder"][h] for h in (30, 54, 6, 7)], [1, 1, 1, 1])     # all four are Birch's
        self.assertEqual([plain["holder"][h] for h in (30, 54, 6, 7)], [1, 1, 1, 1])
        self.assertEqual([after["holder"][h] for h in (30, 54, 6, 7)], [0, 0, 1, -1])    # never for Amber: no matter

    def test_the_same_fingerprint_in_two_processes(self):
        """The pins are sorted into dictionaries and sets; one walked in hash order would show here. Two fresh
        Pythons with different hash seeds must give the very mark and ledger worked in this one."""
        state, here = worked()
        self.assertGreater(sum(state["people"][1][h] for h in (3, 20, 44)), 0)
        code = "import tests.worldengine.test_living_pins as t; print(t.worked()[1])"
        for seed in (1, 4242):
            self.assertEqual(fresh_python(self, code, "", seed), here, seed)


if __name__ == "__main__":
    unittest.main()
