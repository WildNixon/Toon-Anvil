"""The last look at the screens of 3.7: the second Enter, where the focus goes, a lost answer,
a spent die on the other cards, and a die added to initiative while the fight goes on."""
from __future__ import annotations

import json
import unittest

import tests.test_v37_fix_screens as fix
import tests.test_v37_trade_screens as trades
from tests.test_v37_fix_screens import FOCUS

setUpModule, tearDownModule = fix.setUpModule, fix.tearDownModule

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


if __name__ == "__main__":
    unittest.main()
