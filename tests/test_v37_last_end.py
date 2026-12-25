"""The last repairs of 3.7: the DM's time over a rest and when it is less, "It was extended" for
everybody, castings owed in any order, slips put right, and the debt that ends with the gift."""
from __future__ import annotations

import time
import unittest
from unittest import mock

import tests.test_v37_effects as effects
import tests.test_v37_fix_screens as screens
from tests import test_v37_fix_rules as rules
from tests import test_v37_last_back as back
from tests import test_v37_last_rules as last
from tests._harness import serve
from tests.test_v37_effects import PANEL
from tests.test_v37_given import fighter

setUpModule, tearDownModule = screens.setUpModule, screens.tearDownModule

RAGING = {"classes": [{"class": "barbarian", "level": 5}], "toggles": {"rage": "raging"}}


class Doors(back.Doors):
    node = rules.TheSheet.node

    def back(self, hid, act, token=None):
        """The real giveBack() of owed.js, saved as a page saves it."""
        now = self.disk("characters", hid)
        out = self.node("""const { giveBack } = await import(`${at}/app/core/owed.js`);
          return giveBack(given.hero, given.act).hero;""", hero=now, act=act)
        self.change(hid, token, **{k: v for k, v in out.items() if v != now.get(k)})

    def let_go(self, hid):
        now = self.disk("characters", hid)
        self.change(hid, concentration=None, concentrationId=None, concentrationSaves=None, concentrationLast={
            "id": "x", "on": now["concentration"], "why": "let go", "due": [], "held": now["concentrationId"]})

    def still(self, hid):
        note = self.disk("characters", hid)["concentrationLast"]
        self.change(hid, concentration=note["on"], concentrationId=note["held"], concentrationLast=None)

    def holds(self, hid):
        now = self.disk("characters", hid)
        return now["concentration"], now["concentrationId"], [x["name"] for x in now.get("toGive") or []]


class Owed(Doors):
    def two(self):
        self.haste()
        self.cast("ann", "Hold Person", "p-1", "owed-0001", level=2)
        self.cast("ann", "Bane", "b-1", "owed-0002")
        self.assertEqual(self.on("bob"), ["Haste"])

    def test_two_owed_are_taken_back_in_any_order(self):
        for order in (("owed-0001", "owed-0002"), ("owed-0002", "owed-0001")):
            for token in (None, self.dm):
                with self.subTest(order=order, dm=bool(token)):
                    self.two()
                    had, clock = self.disk("characters", "bob")["effects"], self.disk("characters", "ann")["toGive"][0]["was"]["concentrationClock"]
                    for act in order:
                        self.back("ann", act, token)
                        self.assertEqual(self.disk("characters", "bob")["effects"], had)
                    self.assertEqual((self.holds("ann"), self.disk("characters", "ann")["concentrationClock"]), (("Haste", "h-1", []), clock))
                    self.assertEqual(self.ended(), [])

    def test_three_with_the_middle_first(self):
        self.two()
        self.cast("ann", "Bless", "s-1", "owed-0003")
        for act in ("owed-0002", "owed-0001", "owed-0003"):
            self.back("ann", act)
            self.assertEqual(self.on("bob"), ["Haste"])
        self.assertEqual(self.holds("ann"), ("Haste", "h-1", []))

    def test_the_first_is_refused_while_the_second_is_owed(self):
        self.two()
        for token in (None, self.dm):
            self.assertIn("not concentrating on Hold Person", self.give("ann", "hold-person", "c4", act="owed-0001", token=token, want=409)["error"])
        self.back("ann", "owed-0001")
        self.back("ann", "owed-0002")
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Haste"], ("Haste", "h-1", [])))

    def test_the_first_for_nobody_is_still_a_casting(self):
        self.two()
        self.nobody("ann", "owed-0001")
        self.assertEqual(self.on("bob"), ["Worn out by Haste"])
        self.back("ann", "owed-0002")
        self.assertEqual(self.holds("ann"), ("Hold Person", "p-1", []))

    def test_a_page_cannot_write_what_was_before(self):
        self.two()
        one, two = self.disk("characters", "ann")["toGive"]
        clock = {**one["was"]["concentrationClock"], "time": {"minutes": 9000}}
        for was in ({**one["was"], "concentrationClock": clock}, {**one["was"], "concentration": "Bless"}, {**one["was"], "concentrationId": "z"}):
            self.change("ann", toGive=[{**two, "was": was}])
            self.assertEqual(self.disk("characters", "ann")["toGive"][0]["was"], two["was"])
            self.change("ann", self.dm, toGive=[one, two])


class Slips(Doors):
    def owed(self):
        self.haste()
        self.cast("ann", "Hold Person", "p-1", "owed-0001", level=2)

    def test_next_and_back_while_the_question_is_open(self):
        self.owed()
        self.fight(1, 2)
        self.assertEqual(self.on("bob"), ["Worn out by Haste"])
        self.fight(1, 1)
        self.assertEqual(self.on("bob"), ["Haste"])
        self.back("ann", "owed-0001")
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Haste"], ("Haste", "h-1", [])))

    def test_a_turn_further_back_ends_nothing(self):
        self.owed()
        self.fight(1, 0)
        self.assertEqual((self.on("bob"), self.ended()), (["Haste"], []))

    def test_taken_back_after_the_turn_she_can_say_that_she_still_has_it(self):
        self.owed()
        self.fight(1, 2)
        clock = self.disk("characters", "ann")["toGive"][0]["late"]["concentrationClock"]
        self.back("ann", "owed-0001")
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Worn out by Haste"], (None, None, [])))
        self.still("ann")
        ann = self.disk("characters", "ann")
        self.assertEqual((self.on("bob"), ann["concentrationId"], ann["concentrationClock"]), (["Haste"], "h-1", clock))

    def test_let_go_and_still_have(self):
        self.owed()
        self.let_go("ann")
        self.assertEqual(self.on("bob"), ["Worn out by Haste"])
        self.still("ann")
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Haste"], ("Hold Person", "p-1", ["Hold Person"])))
        self.back("ann", "owed-0001")
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Haste"], ("Haste", "h-1", [])))

    def test_let_go_and_taken_back(self):
        self.owed()
        self.let_go("ann")
        self.back("ann", "owed-0001")
        self.assertEqual((self.on("bob"), self.holds("ann")), (["Haste"], ("Haste", "h-1", [])))

    def test_who_was_struck_down_holds_nothing_by_taking_it_back(self):
        self.owed()
        self.change("ann", concentration=None, concentrationId=None, concentrationLast={"id": "x", "on": "Hold Person", "why": "down", "due": [], "held": "p-1"})
        self.back("ann", "owed-0001")
        ann = self.disk("characters", "ann")
        self.assertEqual((ann["concentration"], ann["concentrationLast"]["why"], ann["concentrationLast"]["held"]), (None, "down", "h-1"))
        self.still("ann")
        self.assertEqual(self.on("bob"), ["Haste"])

    def test_the_next_fight_ends_it_for_good(self):
        self.owed()
        self.fight(1, 2)
        self.fight(1, 0, fightId="f-2")
        one = self.disk("characters", "ann")["toGive"][0]
        self.assertEqual({"was", "late", "since"} & set(one), set())
        self.assertEqual([x for x in self.ended() if x[0] == "concentration_broken"], [("concentration_broken", "ann", "Haste")], "told once")


class Times(last.Last):
    def test_a_shorter_time_for_who_has_it_already(self):
        self.fight(1, 1)
        self.holding("ann", "Bless", "b-1")
        self.dm_gives("ann", "bless", "bob", time={"rounds": 20})
        self.dm_gives("ann", "bless", "bob", time={"rounds": 12})
        self.assertEqual(self.ends("bob", "Bless"), 13)
        self.give("ann", "bless", "bob")
        self.assertEqual(self.ends("bob", "Bless"), 13, "the same casting once more says nothing about its time")


class AtATable(screens.Table):
    def test_the_dms_time_lasts_over_a_rest(self):
        self.table()
        hp = self.disk("characters", "ann")["hp"]
        for time_, kind, stays in (({"minutes": 480}, "Short", True), ({"rounds": 10}, "Short", False), ({}, "Long", True), ({"minutes": 480}, "Long", False)):
            with self.subTest(time=time_, kind=kind):
                self.give("ann", concentration="Bless", concentrationId=f"b-{len(time_)}{kind}{stays}", concentrationClock=None, effects=[], hp=hp)
                self.give("bob")
                self.request("POST", "/api/give", {"act": f"act-{kind}-{stays}-000", "do": "give", "key": "bless", "by": "ann",
                                                   "to": [{"hero": "bob"}], "time": time_}, token=self.dm)
                self.assertEqual(self.has("bob"), ["Bless"])
                ann = self.phone("ann", self.ann)
                self.overview(ann)
                ann.click(f"main button:text-is('{kind} rest')")
                if kind == "Short":
                    ann.click(".action-sheet button:text-is('Take the rest')")
                self.told(ann, f"{kind} rest taken")
                self.came(lambda: (self.disk("characters", "ann").get("concentration"), self.has("bob")), ("Bless", ["Bless"]) if stays else (None, []))
                ann.close()

    def test_two_owed_on_the_screen(self):
        a = self.disk("characters", "ann")
        known = ["haste", "hold-person", "bane"]
        self.keep("characters", {**a, "classes": [{"class": "wizard", "level": 9}], "spells": {"known": known, "prepared": known}})
        self.table()
        ann = self.phone("ann", self.ann)
        self.cast(ann, "Haste")
        self.pick(ann, "Bob")
        self.came(lambda: self.has("bob"), ["Haste"])
        for spell, level in (("Hold Person", 2), ("Bane", 1)):
            ann.wait_for_timeout(700)
            self.cast(ann, spell)
            self.level(ann, level)
            ann.wait_for_selector(".give-who")
            ann.reload()
            ann.wait_for_selector("main .hero")
        self.press(ann, "Give it", f"{PANEL} .given-mine:has-text('Hold Person is paid')")
        self.pick(ann, "Goblin 5")
        self.shows(ann, "What Hold Person cost is back.", "#toast")
        self.press(ann, "Take it back", f"{PANEL} .given-mine:has-text('Bane is paid')")
        self.shows(ann, "What Bane cost is back.", "#toast")
        self.assertEqual((self.has("bob"), self.disk("characters", "ann")["concentration"], self.spent()), (["Haste"], "Haste", {"3": 1}))
        self.shows(ann, "Your Haste is on Bob.", PANEL)


if __name__ == "__main__":
    unittest.main()
