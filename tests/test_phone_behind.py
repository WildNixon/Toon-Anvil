"""A phone that has not heard of the hit yet still does the right thing.

Its copy of the hero is old: it shows 28 of 28, and the hero has 10. What is
pressed there is worked out on the hero as they are, and not on that copy.
"""
from __future__ import annotations

import unittest

from tests.test_cards import AtTheTable, setUpModule, tearDownModule  # noqa: F401
from tests.test_link import hero
from tests.test_words import Screens

# Every die falls in the middle, so a potion of 2d4 + 2 heals 8.
MIDDLE = "() => { const all = crypto.getRandomValues.bind(crypto); crypto.getRandomValues = (a) => (a instanceof Uint32Array ? a.fill(0x80000000) : all(a)); Math.random = () => 0.5; }"


def behind(page):
    """What others do to a hero does not reach this page any more. Its own saves go through."""
    page.route("**/api/characters**", lambda r: r.abort() if r.request.method == "GET" else r.continue_())


class Behind:
    def saved(self, **fields):
        """The hero as they are now, without the page being able to read it."""
        res = self.put("/api/characters/kim?changed=" + ",".join(fields), {**self.disk("characters", "kim"), **fields},
                       token=getattr(self, "dm", None))
        self.assertEqual(res.status, 200, res.body)

    def hp(self, current, temp=0):
        self.saved(hp={"max": 28, "current": current, "temp": temp})

    def has(self, field="hp", key="current"):
        return lambda: (self.disk("characters", "kim").get(field) or {}).get(key)


class APhone(Behind, AtTheTable):
    def phone(self, mode="now", **fields):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "campaignId": "c", **fields})
        page = self.open(mode, token=self.kim)
        page.evaluate(MIDDLE)
        page.wait_for_timeout(400)
        behind(page)
        return page

    def rest(self, page, which):
        page.click("[data-keep='now:rest']")
        page.click(f".action-sheet button:text-is('{which} rest')")
        page.wait_for_timeout(300)
        if page.locator("button:text-is('Take the rest')").count():
            page.click("button:text-is('Take the rest')")

    def test_a_potion_heals_who_was_hit(self):
        page = self.phone("pack", inventory=[{"id": "i1", "name": "Potion of Healing", "qty": 1}])
        self.hp(10)
        page.click("[data-thing='i1']")
        page.click(".action-sheet button[aria-label='Drink Potion of Healing']")
        self.told(page, "hit points back")
        now = self.disk("characters", "kim")
        self.assertEqual(now["inventory"], [])
        self.assertGreaterEqual(now["hp"]["current"], 14)
        healed = [e["payload"]["amount"] for e in self.story("healed")]
        self.assertEqual(healed, [now["hp"]["current"] - 10])

    def test_a_rest_gives_back_what_this_phone_does_not_know_was_lost(self):
        """Each by itself: one field that the rest changes anyway would have the phone look at all of them."""
        whole = {"hitDice": {"spent": {}, "remaining": 3}, "slotState": {}, "resourceState": {}, "exhaustion": 0, "conditions": [],
                 "deathSaves": {"successes": 0, "failures": 0}, "concentration": None}
        got = lambda kim: [kim["hp"]["current"], kim["exhaustion"], kim["hitDice"]["spent"], kim["resourceState"], kim["deathSaves"]["failures"], kim["concentration"]]  # noqa: E731
        lost = [("hp", {"max": 28, "current": 10, "temp": 0}, {}), ("exhaustion", 2, {1: 1}), ("hitDice", {"spent": {"fighter": 2}, "remaining": 1}, {}),
                ("resourceState", {"Action Surge": 0}, {}), ("deathSaves", {"successes": 0, "failures": 1, "keep": "long"}, {}), ("concentration", "Bless", {})]
        for field, value, left in lost:
            with self.subTest(field=field):
                page = self.phone(**whole)
                self.saved(**{field: value})
                self.rest(page, "Long")
                self.told(page, "Long rest taken")
                want = [28, 0, {}, {}, 0, None]
                for i, v in left.items():
                    want[i] = v
                self.assertEqual(got(self.disk("characters", "kim")), want)
        with self.subTest("a short one"):
            page = self.phone(**whole)
            self.saved(resourceState={"Action Surge": 0})
            self.rest(page, "Short")
            self.told(page, "Short rest taken")
            self.assertEqual(self.disk("characters", "kim")["resourceState"], {})

    def test_a_short_rest_asks_about_the_dice_after_a_hit_it_had_not_heard_of(self):
        """It showed 28 of 28, so it asked nothing, and the rest was gone with no hit points back."""
        page = self.phone(hitDice={"spent": {}, "remaining": 3})
        self.hp(10)
        page.click("[data-keep='now:rest']")
        page.click(".action-sheet button:text-is('Short rest')")
        self.told(page, "had not heard of")
        self.shows(page, "You are 18 hit points down")
        self.assertEqual(self.story("rest_short"), [])
        page.click("button:text-is('Take the rest')")
        self.told(page, "Short rest taken")
        now = self.disk("characters", "kim")
        self.assertGreater(now["hp"]["current"], 10)
        self.assertGreater(now["hitDice"]["spent"]["fighter"], 0)
        self.assertEqual(len(self.story("rest_short")), 1)

    def test_a_long_rest_asks_about_a_condition_it_had_not_heard_of(self):
        page = self.phone(conditions=["Prone"])
        self.saved(conditions=["Prone", "Poisoned"])
        page.click("[data-keep='now:rest']")
        page.click(".action-sheet button:text-is('Long rest')")
        page.click("button:text-is('Take the rest')")
        self.told(page, "had not heard of")
        page.wait_for_selector(".rest-over label:has-text('Poisoned')")
        page.click("button:text-is('Take the rest')")
        self.told(page, "Long rest taken")
        self.assertEqual(self.disk("characters", "kim")["conditions"], [])
        self.assertEqual(len(self.story("rest_long")), 1)

    def test_a_potion_stops_at_a_maximum_it_had_not_heard_of(self):
        page = self.phone("pack", inventory=[{"id": "i1", "name": "Potion of Healing", "qty": 1}], hp={"max": 28, "current": 14, "temp": 0})
        res = self.post("/api/give", {"act": "act-gravebite", "do": "give", "to": [{"hero": "kim"}], "time": {"rest": "long"},
                                      "own": {"name": "Grave bite", "rules": [{"type": "hp_less", "value": 12}], "harm": True}}, token=self.dm)
        self.assertEqual(res.status, 200, res.body)
        laid = self.disk("characters", "kim")
        page.click("[data-thing='i1']")
        page.click(".action-sheet button[aria-label='Drink Potion of Healing']")
        self.told(page, "hit points back")
        now = self.disk("characters", "kim")
        self.assertEqual((now["hp"]["current"], now["effects"]), (16, laid["effects"]))
        self.assertEqual([e["payload"]["amount"] for e in self.story("healed")], [2])

    def test_temporary_hit_points_that_are_gone_are_no_reason_to_refuse_new_ones(self):
        page = self.phone(hp={"max": 28, "current": 28, "temp": 8})
        self.hp(28, 0)
        page.click(".rb-hp")
        page.fill("#hp-amount", "5")
        page.click("#rb-hp button:text-is('Temp')")
        self.came(self.has(key="temp"), 5)
        self.told(page, "5 temporary hit points")

    def test_a_death_save_of_somebody_who_was_healed_does_not_count(self):
        page = self.phone(hp={"max": 28, "current": 0, "temp": 0}, deathSaves={"successes": 0, "failures": 0})
        self.hp(12)
        page.click("main button:text-matches('^Death save')")
        self.told(page, "Already back up")
        self.assertEqual(self.disk("characters", "kim")["deathSaves"], {"successes": 0, "failures": 0})
        self.assertEqual(self.story("death_save"), [])


class WithNoTable(Behind, Screens):
    """The Combat screen of somebody who plays alone, in two windows."""

    def fight(self, other=False):
        if other:
            self.keep("characters", hero("ann", "Ann Ashdown"))
        page = self.open("combat")
        page.click("main button:text-is('Add Kim Ironhand')")
        page.wait_for_selector("[aria-label='Heal Kim Ironhand']")
        if other:                                   # somebody else is in hand
            page.click("#who")
            page.select_option("[aria-label='Active character']", "ann")
            page.wait_for_timeout(400)
        behind(page)
        return page

    def more(self, page, what):
        page.click("[aria-label='More for Kim Ironhand']")
        page.click(f".action-sheet button:text-is('{what}')")

    def test_a_heal_counts(self):
        for other in (False, True):
            with self.subTest(other=other):
                self.keep("characters", hero("kim", "Kim Ironhand"))
                page = self.fight(other)
                self.hp(10)
                page.fill("[aria-label='Hit points for Kim Ironhand']", "4")
                page.click("[aria-label='Heal Kim Ironhand']")
                self.came(self.has(), 14)
                self.shows(page, "14/28", ".fighter")

    def test_a_death_save_is_taken_by_who_is_down(self):
        page = self.fight()
        self.hp(0)
        self.more(page, "Death save")
        self.told(page, "Kim Ironhand death save")
        self.came(lambda: len(self.story("death_save")), 1)

    def test_conditions_it_has_not_heard_of_are_cleared(self):
        self.keep("characters", {**hero("kim", "Kim Ironhand"), "conditions": []})
        page = self.fight()
        self.saved(conditions=["Prone"])
        self.more(page, "Clear conditions")
        self.came(lambda: self.disk("characters", "kim").get("conditions"), [])


if __name__ == "__main__":
    unittest.main()
