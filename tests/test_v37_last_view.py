"""The last look at the screens of 3.7: the second Enter, where the focus goes, a lost answer,
a spent die on the other cards, and a die added to initiative while the fight goes on."""
from __future__ import annotations

import json
import unittest

import tests.test_v37_fix_screens as fix
import tests.test_v37_trade_screens as trades
from tests.test_link import hero
from tests.test_v37_effects import PANEL
from tests.test_v37_fix_screens import DIE, FOCUS, VENOM

setUpModule, tearDownModule = fix.setUpModule, fix.tearDownModule

SPELL = "() => document.activeElement.closest('.spell')?.querySelector('strong').textContent + '/' + document.activeElement.textContent"


class Trades(trades.Trading):
    ask = fix.Phones.ask

    def offers(self, yes=True):
        for i in (1, 2, 3):
            t = self.ask(self.seats["ann"], "offer", **{"from": "ann", "to": "bob", "give": {"coins": {"gp": i}}}).body
            if yes:
                self.ask(self.seats["bob"], "yes", trade=t["id"], rev=t["rev"])

    def states(self):
        return sorted(json.loads(p.read_text())["state"] for p in (self.sandbox.data / "trades").glob("*.json"))

    def twice(self, page, where, words_):
        page.locator(f"{where} button:text-is('{words_}')").first.focus()
        page.keyboard.press("Enter")
        page.wait_for_timeout(300)
        page.keyboard.press("Enter")
        for _ in range(12):                                # and held down
            page.keyboard.down("Enter")
            page.wait_for_timeout(35)
        page.keyboard.up("Enter")
        page.wait_for_timeout(700)
        self.assertNotEqual(page.evaluate(FOCUS), "nowhere")

    def test_a_second_enter_answers_no_other_trade(self):
        self.offers()
        dm = self.desk()
        self.shows(dm, "3 GP", ".dm-trades")
        self.twice(dm, ".dm-trades", "Approve")
        self.assertEqual(self.states(), ["done", "waiting", "waiting"])
        self.assertEqual(dm.evaluate(FOCUS), "Trades")
        for _ in range(2):
            self.press(dm, "Approve", ".dm-trades")
            dm.wait_for_timeout(500)
        self.assertEqual(self.states(), ["done"] * 3)
        dm.click(".trade-log summary")
        self.twice(dm, ".trade-log", "Take it back")
        self.assertEqual(self.states(), ["back", "done", "done"])

    def test_nor_on_a_phone(self):
        self.offers(yes=False)
        bob = self.phone("bob")
        self.shows(bob, "3 GP", ".trades")
        self.twice(bob, ".trades", "Yes, trade")
        self.assertEqual(self.states(), ["open", "open", "waiting"])


class Keys(fix.Table):
    def test_cast_goes_back_to_the_same_spell(self):
        self.table()
        ann = self.phone("ann", self.ann)
        ann.click("main .tabs button:text-is('Spells')")
        last = ann.locator("main button:text-is('Cast')").last
        last.focus()
        mine = ann.evaluate(SPELL)
        self.assertNotEqual(mine, ann.locator("main button:text-is('Cast')").first.evaluate(
            "(b) => b.closest('.spell').querySelector('strong').textContent + '/Cast'"))
        for how in ("Escape", "Enter"):
            ann.locator("main button:text-is('Cast')").last.focus()
            ann.keyboard.press("Enter")
            ann.wait_for_selector(".action-sheet")
            ann.keyboard.press("Enter")
            ann.wait_for_selector(".give-who")
            if how == "Enter":
                ann.keyboard.press("Space")
                ann.focus(".action-sheet button:text-is('Give it')")
            ann.keyboard.press(how)
            ann.wait_for_timeout(1200)
            self.assertEqual((ann.locator(".action-sheet").count(), ann.evaluate(SPELL)), (0, mine), how)

    def test_a_feature_keeps_its_button(self):
        kin = hero("ann", "Ann")
        self.keep("characters", {**kin, "abilities": {**kin["abilities"], "wis": 16}, "classes": [{"class": "monk", "level": 5}]})
        self.table()
        ann = self.phone("ann", self.ann)
        ann.click("main .tabs button:text-is('Features')")
        ann.locator("details.feature summary", has_text="Stunning Strike").first.click()
        ann.focus(".give-at")
        ann.keyboard.press("Enter")
        ann.wait_for_selector(".give-who")
        ann.focus(".action-sheet button:text-is('Nobody: it missed, or they saved')")
        ann.keyboard.press("Enter")
        self.shows(ann, "4 left", ".give-cost")
        ann.wait_for_timeout(300)
        self.assertEqual(ann.evaluate(FOCUS), "Give Stunning Strike")

    def test_the_panel_keeps_the_focus(self):
        self.table()
        self.give("bob", DIE, VENOM)
        bob = self.phone("bob", self.bob)
        for words_, left, at in (("Use it", ["Venom"], "Effects"), ("Take it off", [], "Bob")):
            bob.locator(f"{PANEL} button:text-is('{words_}')").last.focus()
            bob.keyboard.press("Enter")
            self.came(lambda: self.has("bob"), left)
            bob.wait_for_timeout(900)
            self.assertIn(at, bob.evaluate(FOCUS))


if __name__ == "__main__":
    unittest.main()
