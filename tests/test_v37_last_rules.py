"""How long a held spell lasts, for everybody the same, and what a turn taken back gives back."""
from __future__ import annotations

import unittest

from tests._harness import serve
from tests import test_v37_fix_rules as rules
from tests.test_v37_given import fighter
import giving

WIZARD = [{"class": "wizard", "level": 9}]


class Last(rules.Rules):
    def ends(self, hid, name):
        return self.only(hid, name)["ends"]["round"]

    def holds(self, hid):
        return self.disk("characters", hid)["concentration"]

    def dm_gives(self, by, key, *to, **more):
        return self.give(by, key, *to, token=self.dm, **more)

    def note(self, hid, kind):
        """What the buttons of modes/combat/focus.js save."""
        now = self.disk("characters", hid)
        last, clock = now["concentrationLast"], now.get("concentrationClock") or {}
        if kind == "OK":
            return self.change(hid, concentrationLast=None)
        more = {"concentrationClock": {"id": last["held"], "name": last["on"], **({"level": clock["level"]} if "level" in clock else {}),
                                       "longer": {k: clock[k] for k in ("time", "ends", "left", "day") if k in clock}}} if last["why"] == "time" else {}
        return self.change(hid, concentration=last["on"], concentrationId=last["held"], concentrationLast=None, **more)


class AloneAtThisComputer(Last):
    def setUp(self):
        super().setUp()
        self.send("/api/table/close", {}, self.dm)
        self.change("eve", self.dm, classes=WIZARD, concentration="Haste", concentrationId="h-1")
        self.dm_gives("eve", "haste", "bob")

    def clock(self, fight, was=None):
        self.send("/api/give", {"do": "clock", "fight": fight, "was": was})

    def solo(self, *who, round_=1, turn=0, name="solo-1"):
        return {"fightId": name, "started": True, "round": round_, "turn": turn, "combatants": [fighter(i, h) for i, h in enumerate(who, 2)]}

    def lets_go(self):
        self.change("eve", self.dm, concentration=None, concentrationId=None, concentrationLast={**rules.LAST, "on": "Haste", "held": "h-1"})

    def test_who_is_not_in_that_fight_is_not_worn_out(self):
        self.clock(self.solo("ann"))
        self.lets_go()
        self.assertEqual(self.on("bob"), [])

    def test_who_is_in_it_is_until_the_end_of_their_turn(self):
        self.clock(self.solo("ann", "bob"))
        self.lets_go()
        self.assertEqual((self.on("bob"), self.only("bob", "Worn out by Haste")["ends"]["round"]), (["Worn out by Haste"], 1))
        self.clock(self.solo("ann", "bob", round_=2), self.solo("ann", "bob"))
        self.assertEqual(self.on("bob"), [])

    def test_a_screen_that_was_closed_costs_no_turn_of_the_next_fight(self):
        self.clock(self.solo("ann", "bob"))
        self.lets_go()
        self.clock(self.solo("bob", name="solo-2"))
        self.assertEqual(self.on("bob"), [])


class OddTimes(Last):
    def test_an_odd_effect_stops_no_gift(self):
        self.fight(1, 1)
        for part in ({"rest": ["a"]}, {"turn": {}}, {"of": ["x"]}, {"turn": "end", "of": {}}):
            with self.subTest(part):
                self.change("bob", self.dm, effects=[{"id": "q", "key": "aid", "name": "Aid", "from": {"name": "Cid", "hero": "cid"},
                                                      "time": part, "rules": []}])
                self.give("cid", "aid", "bob")
                self.assertEqual(self.on("bob"), ["Aid"])

    def test_nor_does_any_odd_field(self):
        fight = {"fightId": "f-1", "started": True, "round": 2, "turn": 0, "combatants": [fighter(1), fighter(3, "bob")]}
        new = {"id": "n", "key": "bless", "name": "Bless", "from": {"name": "Ann", "hero": "ann"}, "level": 1, "amount": 1, "day": 1,
               "hold": {"by": "hero:ann", "id": "b-1"}, "time": {"minutes": 1}, "rules": []}
        for odd in rules.OneOddHero.odd_ones(rules.OneOddHero):
            for e in (odd, {k: v for k, v in odd.items() if k != "over"}):
                giving.lay_on_hero({"id": "bob", "effects": [e]}, new, fight)


if __name__ == "__main__":
    unittest.main()
