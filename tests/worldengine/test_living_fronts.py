"""The living map, step 5: who holds each hex, who else clearly leads
there and for how long, all read from who lives there; and what the step offers. Held land never changes holder
except by a pin: where a rival has led for the stated steps the step offers a front, as plain data, once. Land nobody
held passes to its first clear settlers, with a report. Every sheet here is made up in the test: no map file is read
and no model is asked."""
import copy
import json
import re
import unittest

from .helpers import ROOT, TmpCase, fresh_python
from .test_living_board import SHEET, SIX, TALL, WIDE, on_columns, spec_mark, uneven
from .test_living_pins import pin, totals

from worldengine import living

STILL = {**SIX, "rate": 0}                                           # nobody moves: the test puts every count by hand
PRESS = {**SIX, "press": 1000}
FRONT = ("People of Birch now outnumber those of Amber on land that Amber holds, and have for some time. Birch could "
         "claim it; nothing changes hands unless the DM rules so.")
SETTLED = "People of Amber have settled land that nobody held, and now hold it."
KEYS = {"kind", "subject", "other", "place", "step", "causes", "text"}
COLUMN_FIVE, COLUMN_SIX = [5 + WIDE * r for r in range(TALL)], [6 + WIDE * r for r in range(TALL)]
MUSTER = [pin("set", COLUMN_FIVE, count=12000)]
_BORDER = []


def row_of_three(*people, realms=("Amber", "Birch")):
    """Worked cases 7 and 8's row: three hexes side by side that feed 4000 each."""
    ground = living.ground(3, 1, [4000] * 3)
    return ground, living.new(ground, list(realms), [list(row) for row in people])


def told(state, ground, counts, numbers=STILL, pins=()):
    """Put these counts down by hand ({(realm's place, hex): count}), then one step. Only for a rate of nought, where
    nothing the hand puts down can move; the state given is left as it was."""
    state = copy.deepcopy(state)
    for (r, h), count in counts.items():
        state["people"][r][h] = count
    return living.step(state, ground, numbers, pins)


def brief(events):
    return sorted((e["kind"], e["subject"], e["other"], e["place"], e["step"]) for e in events)


def by_name(state):
    return [state["realms"][r] if r >= 0 else "" for r in state["holder"]]


def border():
    """A level sheet with Amber on its west half and Birch on its east, pressing, after 300 quiet steps: (the ground,
    the state, every event of those steps, the holders at the start). Worked once and handed out as copies."""
    if not _BORDER:
        ground = living.ground(WIDE, TALL, [4000] * SHEET)
        state = living.new(ground, ["Amber", "Birch"], [on_columns(0, 5, 3000), on_columns(6, 11, 3000)])
        first, events = list(state["holder"]), []
        for _ in range(300):
            state, report = living.step(state, ground, PRESS)
            events += report["events"]
        _BORDER.append((ground, state, events, first))
    return copy.deepcopy(_BORDER[0])


class LivingHold(unittest.TestCase):
    def test_a_lead_by_hand(self):
        """Worked case 7. Amber holds hex 1 with 1000; margin 200, so Birch leads from 1200 (1,200,000 is not under
        1000 x 1200) and not at 1199; stand 3, so the third step of a lead running is offered, once."""
        ground, state = row_of_three([0, 1000, 0], [0, 0, 0])
        self.assertEqual(state["holder"], [-1, 0, -1])
        table = [(1100, -1, 0, False), (1199, -1, 0, False), (1200, 1, 1, False), (1200, 1, 2, False),
                 (1200, 1, 3, True), (1200, 1, 4, False), (1000, -1, 0, False), (1300, 1, 1, False),
                 (1300, 1, 2, False), (1300, 1, 3, True)]
        for n, (birch, rival, lead, offered) in enumerate(table, 1):
            state, report = told(state, ground, {(1, 1): birch})
            self.assertEqual((state["step"], state["rival"], state["lead"]), (n, [-1, rival, -1], [0, lead, 0]))
            self.assertEqual(state["offered"], [0, int(lead >= 3), 0], n)        # stored from the offer till it breaks
            self.assertEqual(state["holder"], [-1, 0, -1], n)        # Amber's throughout: nothing changes hands
            self.assertEqual(state["people"], [[0, 1000, 0], [0, birch, 0]], n)
            want = [("front", "Birch", "Amber", [1], n)] if offered else []
            self.assertEqual(brief(report["events"]), want, n)
            self.assertEqual([e["causes"] for e in report["events"]], [["outnumbered"]] * len(want), n)

    def test_land_nobody_holds_by_hand(self):
        """Worked case 8: a tie breaks a lead, and the third step of a lead running gives the land to its settlers."""
        ground, state = row_of_three([0, 0, 0], [0, 0, 0])
        self.assertEqual(state["holder"], [-1, -1, -1])
        table = [(5, 0, -1, 0, 1), (5, 5, -1, -1, 0), (5, 0, -1, 0, 1), (5, 0, -1, 0, 2), (5, 0, 0, -1, 0)]
        for n, (amber, birch, holder, rival, lead) in enumerate(table, 1):
            state, report = told(state, ground, {(0, 0): amber, (1, 0): birch})
            self.assertEqual((state["holder"], state["rival"], state["lead"]),
                             ([holder, -1, -1], [rival, -1, -1], [lead, 0, 0]), n)
            self.assertEqual(report["events"], [] if n < 5 else [
                {"kind": "settled", "subject": "Amber", "other": "", "place": [0], "step": 5,
                 "causes": ["first_settlers"], "text": SETTLED}], n)
        state, report = told(state, ground, {})                      # and the holder leads nowhere on its own land
        self.assertEqual((state["holder"], state["rival"], state["lead"], report["events"]),
                         ([0, -1, -1], [-1, -1, -1], [0, 0, 0], []))

    def test_a_tie_for_most_leads_nowhere(self):
        three = ("Amber", "Birch", "Cedar")
        # Hex 0 is Amber's with two rivals level above it; hex 2 is nobody's with two peoples level on it.
        ground, state = row_of_three([1000, 0, 0], [0, 0, 0], [0, 0, 0], realms=three)
        level = {(1, 0): 3000, (2, 0): 3000, (0, 2): 7, (1, 2): 7}
        for n in range(1, 9):
            state, report = told(state, ground, level)
            self.assertEqual((state["holder"], state["rival"], state["lead"], report["events"]),
                             ([0, -1, -1], [-1, -1, -1], [0, 0, 0], []), n)
        # One more of Birch on each and the tie is over: Birch leads on both, from a first step.
        state, report = told(state, ground, {(1, 0): 3001, (1, 2): 8})
        self.assertEqual((state["holder"], state["rival"], state["lead"]), ([0, -1, -1], [1, -1, 1], [1, 0, 1]))
        state, report = told(state, ground, {(2, 0): 3001, (0, 2): 8})    # level again: both leads are broken
        self.assertEqual((state["rival"], state["lead"], report["events"]), ([-1, -1, -1], [0, 0, 0], []))
        # A lead that passes from one rival to another starts again at one; it does not carry on.
        state, _ = told(state, ground, {(1, 0): 3002})
        state, _ = told(state, ground, {})
        self.assertEqual((state["rival"][0], state["lead"][0]), (1, 2))
        state, report = told(state, ground, {(2, 0): 3003})
        self.assertEqual((state["rival"][0], state["lead"][0], report["events"]), (2, 1, []))

    def test_water_is_never_held(self):
        ground, state = uneven()
        water = [h for h, feeds in enumerate(ground["room"]) if not feeds]
        self.assertEqual(water, [11 + WIDE * r for r in range(TALL)])
        named = set()
        for _ in range(200):
            state, report = living.step(state, ground, PRESS)
            for key, nought in (("holder", -1), ("rival", -1), ("lead", 0)):
                self.assertEqual([state[key][h] for h in water], [nought] * TALL, (key, state["step"]))
            named.update(h for e in report["events"] for h in e["place"])
        self.assertEqual(named & set(water), set())
        self.assertGreater(len(named), 0)                            # and land was settled or offered meanwhile
        # A state made by hand with a holder on water is put right by the step, not carried on.
        state["holder"][11], state["rival"][23], state["lead"][23] = 0, 1, 7
        state, _ = living.step(state, ground, PRESS)
        self.assertEqual((state["holder"][11], state["rival"][23], state["lead"][23]), (-1, -1, 0))

    def test_a_holder_pin_holds_and_stays(self):
        ground = living.ground(3, 1, [4000, 4000, 2000], [1000, 1000, 500])
        start = living.new(ground, ["Amber", "Birch"], [[0, 6000, 0], [0, 0, 0]])
        self.assertEqual(start["holder"], [-1, 0, -1])
        plain, plain_report = living.step(start, ground, SIX)
        # Hex 1 is Amber's and hex 0 is empty and nobody's: one pin, for one step, gives both to Birch.
        state, report = living.step(start, ground, SIX, [pin("holder", [0, 1], realm="Birch")])
        self.assertEqual((state["holder"], state["rival"], state["lead"]), ([1, 1, -1], [-1, -1, 0], [0, 0, 1]))
        self.assertEqual((state["people"], state["carry"]), (plain["people"], plain["carry"]))
        self.assertEqual(state["people"], [[300, 5625, 75], [0, 0, 0]])
        self.assertEqual((report["ledger"], report["added"], report["removed"], report["events"]),
                         ([], [0, 0], [0, 0], []))
        self.assertEqual({**report, "events": []}, {**plain_report, "events": []})
        offered = []
        for _ in range(20):                                          # the pin is gone; Birch still holds both
            state, report = living.step(state, ground, SIX)
            self.assertEqual(state["holder"][:2], [1, 1], state["step"])
            offered += report["events"]
        self.assertEqual(totals(state), [6000, 0])
        # Amber, who lives there, is offered both back at the third step, once; and it settles the far end.
        self.assertEqual(brief(offered), [("front", "Amber", "Birch", [0, 1], 4), ("settled", "Amber", "", [2], 3)])
        self.assertEqual((state["rival"], state["lead"]), ([0, 0, -1], [20, 20, 0]))

    def test_never_unseats_a_holder_and_touches_nobody(self):
        ground, start = row_of_three([0, 6000, 0], [0, 0, 0])
        plain, _ = living.step(start, ground, SIX)
        barred = [pin("never", [1])]
        state, report = living.step(start, ground, SIX, barred)
        self.assertEqual((state["holder"][1], state["rival"][1], state["lead"][1]), (-1, -1, 0))
        self.assertEqual((state["people"], state["carry"]), (plain["people"], plain["carry"]))
        self.assertEqual((report["ledger"], report["added"], report["removed"], report["events"]),
                         ([], [0, 0], [0, 0], []))
        for _ in range(6):                                           # while the pin stands Amber leads nowhere there
            state, report = living.step(state, ground, SIX, barred)
            self.assertEqual((state["holder"][1], state["rival"][1], state["lead"][1]), (-1, -1, 0))
            self.assertEqual([e for e in report["events"] if 1 in e["place"]], [])
        self.assertEqual(totals(state), [6000, 0])
        seen = []
        for _ in range(3):                                           # lifted: a lead from one, and settled at three
            state, report = living.step(state, ground, SIX)
            seen.append((state["holder"][1], state["rival"][1], state["lead"][1], brief(report["events"])))
        self.assertEqual(seen, [(-1, 0, 1, []), (-1, 0, 2, []), (0, -1, 0, [("settled", "Amber", "", [1], 10)])])
        # A never pin that names a realm other than the holder unseats nobody.
        state, report = living.step(start, ground, SIX, [pin("never", [1], realm="Birch")])
        self.assertEqual((state, report), living.step(start, ground, SIX))

    def test_land_just_unseated_is_nobody_s_and_a_rival_must_stand_again(self):
        """The DM's never pin says Amber must not hold the hex. It does not say Birch should: Birch's long lead
        there was a lead over Amber, so it starts again at one on land that is now nobody's, and when Birch does
        take it the report's "land that nobody held" is true. (Before the review it passed to Birch in the same
        step, with that sentence.)"""
        barred = [pin("never", [1])]
        for stand, steps_after in ((3, 2), (1, 1), (2, 1)):
            numbers = {**STILL, "stand": stand}
            ground, state = row_of_three([0, 1000, 0], [0, 0, 0])
            for _ in range(6):
                state, _ = told(state, ground, {(1, 1): 2000}, numbers)
            self.assertEqual((state["holder"][1], state["rival"][1], state["lead"][1], state["offered"][1]),
                             (0, 1, 6, 1), stand)
            state, report = told(state, ground, {}, numbers, barred)
            self.assertEqual((state["holder"][1], state["rival"][1], state["lead"][1], state["offered"][1]),
                             (-1, 1, 1, 0), stand)                   # nobody's, whatever `stand` is; the count restarts
            self.assertEqual(report["events"], [], stand)
            seen = []
            for _ in range(steps_after):                             # the pin still stands: it bars Amber, not Birch
                state, report = told(state, ground, {}, numbers, barred)
                seen.append((state["holder"][1], brief(report["events"])))
            self.assertEqual(seen[-1], (1, [("settled", "Birch", "", [1], 7 + steps_after)]), stand)
            self.assertEqual([holder for holder, _ in seen[:-1]], [-1] * (steps_after - 1), stand)
            self.assertEqual(state["people"], [[0, 1000, 0], [0, 2000, 0]])

    def test_an_offer_is_not_lost_when_stand_is_changed(self):
        """Whether a hex has been offered is stored, not read off the count. Lower `stand` under a lead that is
        already standing and the front is offered at the next step, once; raise it and nothing is offered twice."""
        ground, state = row_of_three([0, 1000, 0], [0, 0, 0])
        events = []
        for n in range(1, 24):
            state, report = told(state, ground, {(1, 1): 2000}, {**STILL, "stand": 5 if n <= 3 else 2})
            events += report["events"]
            self.assertEqual(state["offered"], [0, int(n > 3), 0], n)
        self.assertEqual((state["holder"], state["rival"], state["lead"]), ([-1, 0, -1], [-1, 1, -1], [0, 23, 0]))
        self.assertEqual(brief(events), [("front", "Birch", "Amber", [1], 4)])
        for stand in (40, 24, 3):                                    # raised past the lead, met by it, lowered again
            state, report = told(state, ground, {}, {**STILL, "stand": stand})
            self.assertEqual((report["events"], state["offered"][1]), ([], 1), stand)
        state, _ = told(state, ground, {(1, 1): 1000})               # the lead breaks, and with it the mark
        self.assertEqual((state["rival"][1], state["lead"][1], state["offered"][1]), (-1, 0, 0))
        events = []
        for _ in range(3):
            state, report = told(state, ground, {(1, 1): 2000})
            events += report["events"]
        self.assertEqual(brief(events), [("front", "Birch", "Amber", [1], 30)])
        # A holder pin rules, and wipes the mark with the lead; so does a lead that passes to another rival.
        kept, _ = told(state, ground, {}, pins=[pin("holder", [1])])
        self.assertEqual((kept["holder"][1], kept["lead"][1], kept["offered"][1]), (0, 0, 0))
        ground, state = row_of_three([0, 1000, 0], [0, 0, 0], [0, 0, 0], realms=("Amber", "Birch", "Cedar"))
        for _ in range(3):
            state, _ = told(state, ground, {(1, 1): 2000})
        self.assertEqual((state["rival"][1], state["offered"][1]), (1, 1))
        state, report = told(state, ground, {(2, 1): 3000})
        self.assertEqual((state["rival"][1], state["lead"][1], state["offered"][1], report["events"]), (2, 1, 0, []))

    def test_the_same_whichever_order_the_realms_come_in(self):
        ground = living.ground(WIDE, TALL, [4000] * SHEET)
        people = {"Amber": on_columns(0, 4, 3000), "Birch": on_columns(6, 11, 3000),
                  "Cedar": [2500 if h // WIDE == 3 else 0 for h in range(SHEET)]}

        def work(names):
            state, events = living.new(ground, names, [people[name] for name in names]), []
            for _ in range(200):
                state, report = living.step(state, ground, PRESS)
                events += report["events"]
            return dict(zip(names, state["people"])), by_name(state), brief(events)

        one, other = work(["Amber", "Birch", "Cedar"]), work(["Cedar", "Amber", "Birch"])
        self.assertEqual(one, other)
        events = one[2]
        self.assertEqual((len(events), sum(1 for e in events if e[0] == "front")), (11, 9))
        self.assertEqual({name: sum(row) for name, row in one[0].items()},
                         {"Amber": 120000, "Birch": 144000, "Cedar": 30000})

    def test_the_tiny_state_after_one_step(self):
        """K1's second value: the spec's own fingerprint of a whole step, people, holders, rivals and leads."""
        ground = living.ground(2, 1, [4000, 4000])
        state, report = living.step(living.new(ground, ["Amber"], [[4000, 0]]), ground, SIX)
        self.assertEqual(state, {"format": 1, "step": 1, "realms": ["Amber"], "people": [[3800, 200]],
                                 "carry": [[0, 0]], "holder": [0, -1], "rival": [-1, 0], "lead": [0, 1],
                                 "offered": [0, 0]})
        self.assertEqual(report["events"], [])
        self.assertEqual(spec_mark(state, SIX), "07f96e2732b7ff05cf437d7a3155365a5bf9238bb4403565debf737901d95c06")
        self.assertEqual(living.mark(state, SIX), "d4ef851e053899f082574cd9781a1073238e4c942fd746f50d6a1c50102ba1d5")


class LivingFronts(TmpCase):
    def offered(self):
        """Worked case 7 as far as its first offer: (the state, the report) of step 5."""
        ground, state = row_of_three([0, 1000, 0], [0, 0, 0])
        for birch in (1100, 1199, 1200, 1200, 1200):
            state, report = told(state, ground, {(1, 1): birch})
        return state, report

    def test_an_event_is_seven_plain_things(self):
        _, report = self.offered()
        self.assertEqual(len(report["events"]), 1)
        event = report["events"][0]
        self.assertEqual(set(event), KEYS)
        self.assertEqual(event, {"kind": "front", "subject": "Birch", "other": "Amber", "place": [1], "step": 5,
                                 "causes": ["outnumbered"], "text": FRONT})
        self.assertFalse(any(ch.isdigit() for ch in event["text"]), event["text"])
        self.assertTrue(event["text"].isascii())
        self.assertEqual(json.loads(json.dumps(report)), report)     # plain data: it goes through JSON unchanged
        self.assertEqual(set(report), {"step", "moved", "pressed", "ledger", "added", "removed", "moving", "events"})

    def test_the_cause_is_named(self):
        _, report = self.offered()
        self.assertEqual(report["events"][0]["causes"], ["outnumbered"])
        # The holder has nobody on the place at all: five of Birch, alone for three steps on Amber's hex 1.
        ground, state = row_of_three([0, 1000, 0], [0, 0, 0])
        for n in (1, 2, 3):
            state, report = told(state, ground, {(0, 1): 0, (1, 1): 5})
        self.assertEqual(report["events"], [{"kind": "front", "subject": "Birch", "other": "Amber", "place": [1],
                                             "step": 3, "causes": ["holder_absent"], "text": FRONT}])
        self.assertEqual(state["holder"], [-1, 0, -1])
        # Absent from one hex of the place but not from the other: the holder is there, so it is outnumbered.
        ground, state = row_of_three([1000, 1000, 0], [0, 0, 0])
        for n in (1, 2, 3):
            state, report = told(state, ground, {(0, 1): 0, (1, 0): 1200, (1, 1): 5})
        self.assertEqual([(e["place"], e["causes"]) for e in report["events"]], [([0, 1], ["outnumbered"])])
        # Land nobody held (worked case 8's last three steps).
        ground, state = row_of_three([0, 0, 0], [0, 0, 0])
        for n in (1, 2, 3):
            state, report = told(state, ground, {(0, 0): 5})
        self.assertEqual([(e["kind"], e["causes"], e["text"]) for e in report["events"]],
                         [("settled", ["first_settlers"], SETTLED)])
        for event in report["events"]:
            self.assertEqual(set(event), KEYS)
            self.assertFalse(any(ch.isdigit() for ch in event["text"]))

    def test_nothing_changes_hands_by_itself(self):
        ground, state, quiet, first = border()
        self.assertEqual(quiet, [])                                  # 300 steps of a held border: nothing offered
        self.assertEqual((first.count(0), first.count(1), state["holder"]), (48, 48, first))
        self.assertEqual(totals(state), [144000, 144000])
        state, report = living.step(state, ground, PRESS, MUSTER)    # the DM musters Amber along the line
        self.assertEqual([(row["pin"], row["realm"], row["hex"], row["now"]) for row in report["ledger"]],
                         [(0, "Amber", h, 12000) for h in COLUMN_FIVE])
        self.assertEqual((report["added"], report["removed"]), ([76398, 0], [0, 0]))
        self.assertEqual((state["holder"], report["events"]), (first, []))
        fronts = []
        for _ in range(60):
            state, report = living.step(state, ground, PRESS)
            self.assertEqual(state["holder"], first, state["step"])  # offered, and never taken
            self.assertEqual((report["ledger"], report["added"], report["removed"]), ([], [0, 0], [0, 0]))
            self.assertEqual(totals(state), [144000 + 76398, 144000], state["step"])
            fronts += report["events"]
        self.assertGreaterEqual(len(fronts), 1)
        for event in fronts:
            self.assertEqual((event["kind"], event["subject"], event["other"]), ("front", "Amber", "Birch"), event)
            self.assertEqual([h for h in event["place"] if h % WIDE != 6], [], event)
            self.assertEqual(event["place"], sorted(event["place"]))
            self.assertEqual(event["causes"], ["outnumbered"])
        self.assertEqual((fronts[0]["step"], fronts[0]["place"]), (304, [30, 54, 78]))
        named = [h for event in fronts for h in event["place"]]
        self.assertEqual(len(named), len(set(named)))                # no hex is offered twice while its lead stands

    def test_a_kept_offer_is_a_holder_pin(self):
        ground, state, _, first = border()
        state, report = living.step(state, ground, PRESS, MUSTER)
        while not report["events"]:
            state, report = living.step(state, ground, PRESS)
        offer = report["events"][0]
        self.assertEqual((offer["subject"], offer["place"], state["step"]), ("Amber", [30, 54, 78], 304))
        before = totals(state)
        plain, _ = living.step(state, ground, PRESS)
        state, report = living.step(state, ground, PRESS, [pin("holder", offer["place"], realm=offer["subject"])])
        want = [0 if h in offer["place"] else r for h, r in enumerate(first)]
        self.assertEqual(state["holder"], want)                      # those three are Amber's, and no other changed
        self.assertEqual((state["people"], totals(state)), (plain["people"], before))
        self.assertEqual((report["ledger"], report["added"], report["removed"]), ([], [0, 0], [0, 0]))
        self.assertEqual([(state["rival"][h], state["lead"][h]) for h in offer["place"]], [(-1, 0)] * 3)
        for _ in range(20):                                          # the pin is gone, and the ruling stays
            state, report = living.step(state, ground, PRESS)
            self.assertEqual(state["holder"], want, state["step"])
            self.assertEqual(totals(state), before)
            for event in report["events"]:                           # and nothing more is offered for the kept land
                self.assertEqual(set(event["place"]) & set(offer["place"]), set(), event)

    def test_a_dropped_offer_is_a_never_pin(self):
        ground, state, _, first = border()
        drop = [pin("never", COLUMN_SIX)]
        state, report = living.step(state, ground, PRESS, MUSTER + drop)
        events = list(report["events"])
        for _ in range(59):
            state, report = living.step(state, ground, PRESS, drop)
            self.assertEqual([state["rival"][h] for h in COLUMN_SIX], [-1] * TALL, state["step"])
            self.assertEqual([state["lead"][h] for h in COLUMN_SIX], [0] * TALL, state["step"])
            events += report["events"]
        self.assertEqual([e for e in events if set(e["place"]) & set(COLUMN_SIX)], [])
        self.assertEqual(state["holder"], first)                     # a never for Amber unseats nobody of Birch's
        self.assertEqual((state["step"], PRESS["stand"]), (360, 3))
        after = []
        for n in range(1, PRESS["stand"] + 1):                       # lifted: the lead starts again from one
            state, report = living.step(state, ground, PRESS)
            self.assertEqual([state["lead"][h] for h in COLUMN_SIX], [n] * TALL)
            after.append(brief(report["events"]))
        self.assertEqual(after, [[], [], [("front", "Amber", "Birch", COLUMN_SIX, 363)]])
        self.assertEqual(state["holder"], first)

    def test_events_come_in_one_order(self):
        """Six hexes, each with one clear leader for three steps. Fronts first, by the claiming realm's place among
        the realms and then the holder's; then the settled; every place lowest hex first."""
        ground = living.ground(6, 1, [4000] * 6)
        held = {"Amber": [0] * 6, "Birch": [100, 0, 100, 100, 0, 0], "Cedar": [0, 100, 0, 0, 0, 0]}
        lead = {("Cedar", 0): 900, ("Amber", 1): 900, ("Amber", 2): 900, ("Amber", 3): 900, ("Cedar", 4): 5,
                ("Amber", 5): 5}

        def work(names):
            state = living.new(ground, names, [held[name] for name in names])
            self.assertEqual(by_name(state), ["Birch", "Cedar", "Birch", "Birch", "", ""])
            counts = {(names.index(name), h): count for (name, h), count in lead.items()}
            for n in (1, 2, 3):
                state, report = told(state, ground, counts)
                if n < 3:
                    self.assertEqual(report["events"], [])
            self.assertEqual(by_name(state), ["Birch", "Cedar", "Birch", "Birch", "Cedar", "Amber"])
            return [(e["kind"], e["subject"], e["other"], e["place"]) for e in report["events"]]

        self.assertEqual(work(["Amber", "Birch", "Cedar"]), [
            ("front", "Amber", "Birch", [2, 3]), ("front", "Amber", "Cedar", [1]), ("front", "Cedar", "Birch", [0]),
            ("settled", "Amber", "", [5]), ("settled", "Cedar", "", [4])])
        self.assertEqual(work(["Cedar", "Birch", "Amber"]), [                    # the realms' places, not their names
            ("front", "Cedar", "Birch", [0]), ("front", "Amber", "Cedar", [1]), ("front", "Amber", "Birch", [2, 3]),
            ("settled", "Cedar", "", [4]), ("settled", "Amber", "", [5])])

    def child(self, seed):
        """A fresh Python with this hash seed and the scratch folder as its working folder: the mustering, 12 steps
        on with a holder and a never pin; it prints the state's mark and a mark of every event."""
        code = ("import json, sys; from worldengine import living\n"
                "numbers, people, script = json.loads(sys.argv[1])\n"
                "ground = living.ground(12, 8, [4000] * 96)\n"
                "state = living.new(ground, ['Amber', 'Birch'], people); said = []\n"
                "for n in range(312):\n"
                "    state, report = living.step(state, ground, numbers, script.get(str(n + 1), []))\n"
                "    said.append(report['events'])\n"
                "print(living.mark(state, numbers), living.hexes.mark(json.dumps(said)))")
        given = json.dumps([PRESS, [on_columns(0, 5, 3000), on_columns(6, 11, 3000)], self.script()])
        return fresh_python(self, code, given, seed, cwd=self.tmp)

    def script(self):
        return {"301": MUSTER, "305": [pin("holder", [30, 54, 78])], "306": [pin("never", [6, 18])],
                "307": [pin("never", [6, 18])]}

    def test_the_same_offers_in_two_processes(self):
        """The claims and the settled are gathered in dictionaries; one walked in hash order would show here."""
        ground, state, events, _ = border()
        said = [[e] for e in events] + [[] for _ in range(300 - len(events))]
        self.assertEqual(events, [])
        for n in range(301, 313):
            state, report = living.step(state, ground, PRESS, self.script().get(str(n), []))
            said.append(report["events"])
        self.assertGreater(sum(len(events) for events in said), 1)
        here = living.mark(state, PRESS) + " " + living.hexes.mark(json.dumps(said))
        self.assertEqual([self.child(1), self.child(4242)], [here, here])

    def test_the_step_writes_nothing(self):
        for name in ("living.py", "hexes.py"):
            source = (ROOT / name).read_text(encoding="utf-8")
            for word in ("write_text", "write_bytes", ".write("):
                self.assertNotIn(word, source, name)
            self.assertEqual(re.findall(r"""open\([^)\n]*["'][rb+]*[wax]""", source), [], name)
        self.assertEqual(re.findall(r"""open\([^)\n]*["'][rb+]*[wax]""", 'open(path, "w")  open(p, mode="ab")'),
                         ['open(path, "w', 'open(p, mode="a'])       # and the pattern does bite
        self.child(1)                                                # 312 steps, pins and events, run in the scratch
        self.assertEqual(list(self.tmp.iterdir()), [])               # folder: nothing was left in it


if __name__ == "__main__":
    unittest.main()
