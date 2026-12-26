"""A check from the DM's desk to the players' phones and back: both sides as they
are shipped, in two and three browsers at one table. Nothing is posted by hand
here but the one line no test can bring about by pressing.

The desk alone is tests/test_checks_phones.py and the phone alone is
tests/test_checks_phone_side.py.

Run: flock <browser lock> python3 -m unittest tests.test_checks_together
"""
from __future__ import annotations

import json
import re

import tests.test_checks_desk as at
from tests.test_checks_desk import DC, FOLD
from tests.test_checks_phone_side import ASK, BOTH, SAID, TOTAL
from tests.test_checks_phones import ADA, KEPT, KIM, READ, STORED, TALLY, Asked
from tests.test_checks_sheet import CARDS, FALL
from tests.test_link import hero

setUpModule, tearDownModule = at.setUpModule, at.tearDownModule

# What a phone must never be given of a kept DC: how it went, by any of the desk's words.
WENT = re.compile(r"\bpassed\b|\bfailed\b|group passes|group fails|made it")


class Together(Asked):
    def setUp(self):
        super().setUp()
        # Kim has Tactical Mind from the fighter in her. Stealth is +5.
        self.keep("characters", {**hero("kim", "Kim Ironhand"), **BOTH})

    def phone(self, token, who="kim"):
        page = self.opened("sheet", token, "player")
        if who != "kim":
            page.evaluate("(who) => localStorage.setItem('toonanvil.lastCharacter', who)", who)
            page.reload()
            page.wait_for_selector("main [data-rendered='sheet'] button:visible")
            page.sent.clear()
        return page

    def reached(self, page):
        """What this page was sent since it was last asked: a reload loses the answers of before."""
        words = super().reached(page)
        page.sent.clear()
        return words

    def fall(self, page, *faces):
        page.evaluate("() => document.querySelector('#rollcards')?.replaceChildren()")
        page.evaluate(FALL, list(faces))

    def answers(self):
        return [(e["characterId"], e["payload"]["total"], e["payload"]["n"], e["payload"]["by"], e["payload"]["with"])
                for e in self.story("check_answered")]

    def test_a_kept_dc_for_the_group_a_second_try_and_a_reload(self):
        ada_seat = self.seat("Ada", "ada")
        desk, kim, ada = self.desk(), self.phone(self.kim), self.phone(ada_seat, "ada")
        self.assertIn("Ada Reed", ada.inner_text("body"))
        self.ask(desk, dc="87")
        heard = []
        for page in (kim, ada):
            self.shows(page, "The DM asks", ASK)
            card = page.inner_text(ASK)
            self.assertIn("Stealth", card)
            self.assertIn("At least half of you must make it.", card)
            for word in ("DC", "%", "kept", "secret", "87"):
                self.assertNotIn(word, card)
            self.assertEqual(page.locator(ASK).count(), 1, "each is asked for their own hero only")
        self.shows(desk, "still to roll Stealth", KIM)

        # A reload before the dice: the card is read again from what the desk wrote.
        heard += self.reached(kim)
        kim.reload()
        self.shows(kim, "The DM asks", ASK)
        self.fall(kim, 2, 6)
        kim.locator(f"{ASK} button", has_text="Roll it").click()
        self.shows(kim, "Stealth: 7, the DM has it.", SAID)
        self.shows(desk, "7 failed", KIM)
        # A second try on the phone corrects the row on the desk.
        if kim.locator(f"{CARDS} .rc-more:visible").count():
            kim.click(f"{CARDS} .rc-more")
        kim.click(f"{CARDS} button:has-text('Tactical Mind')")
        self.shows(kim, "Stealth: 13, the DM has it.", SAID)
        self.shows(desk, "13 failed, was 7, with Tactical Mind", KIM)
        # Ada rolled real dice: her total goes to the DM alone.
        ada.fill(TOTAL, "9")
        ada.locator(TOTAL).press("Enter")
        self.shows(ada, "Stealth: 9, the DM has it.", SAID)
        self.shows(desk, "9 failed", ADA)
        self.shows(desk, "0 of 2 passed. Fewer than half: the group fails.", TALLY)
        self.came(self.answers, [("kim", 7, 0, "player", None), ("kim", 13, 1, "player", "Tactical Mind"), ("ada", 9, 0, "hand", None)])
        self.assertEqual([(e["characterId"], e["payload"]["total"]) for e in self.story("roll")], [("kim", 7), ("kim", 13)],
                         "an app roll and its second try are on the table's dice; a typed total is not")

        # A reload after the answer rolls nothing and sends nothing again.
        self.heard_all(kim)
        heard += self.reached(kim)
        kim.reload()
        self.shows(kim, "Stealth: 13, the DM has it.", SAID)
        self.assertEqual(kim.locator(ASK).count(), 0)
        # The DM thinks again: with a lower DC one of them made it, on the desk alone.
        desk.fill(DC, "12")
        self.shows(desk, "13 passed, was 7, with Tactical Mind", KIM)
        self.shows(desk, "1 of 2 passed. At least half: the group passes.", TALLY)
        desk.fill(DC, "87")
        self.shows(desk, "0 of 2 passed.", TALLY)
        self.assertEqual(len(self.answers()), 3)

        for page in (kim, ada):
            self.heard_all(page)
            self.assertNotRegex(page.inner_text("body"), WENT)
            self.assertNotRegex(page.inner_text("body"), KEPT)
        self.assertEqual([e["type"] for e in kim.evaluate(READ)], ["check_called", "check_answered", "check_answered"])
        self.assertEqual({e["characterId"] for e in ada.evaluate(READ)}, {"ada"})
        heard += self.reached(kim) + self.reached(ada)
        self.assertTrue(any("check_called" in x for x in heard), "the phones read their call")
        for where, words in (("what the phones were sent", heard), ("the server's files", self.files()),
                             ("the phones' own pages", [kim.evaluate(STORED), ada.evaluate(STORED)])):
            self.assertEqual([x[:300] for x in words if KEPT.search(x)], [], where)
            self.assertEqual([x[:300] for x in words if re.search(r"\bpassed\b|\"failed\"|group passes|group fails|of 2 passed", x)], [], where)

        self.press(desk, "Finish the check", FOLD)
        for page in (kim, ada):
            self.until(page, f"() => !document.querySelector({json.dumps(SAID)}) && !document.querySelector({json.dumps(ASK)})")
        self.assertEqual(desk.crashed + kim.crashed + ada.crashed, [])

    def test_a_dc_that_is_told_and_what_stands_behind_a_total(self):
        desk, kim = self.desk(), self.phone(self.kim)
        self.ask(desk, dc="15", tell=True, group=False)
        self.shows(desk, "DC 15, told to the players", FOLD)
        self.shows(kim, "Stealth, DC 15", ASK)
        self.assertNotIn("At least half", kim.inner_text(ASK))
        self.fall(kim, 12)
        kim.locator(f"{ASK} button", has_text="Roll it").click()
        self.shows(kim, "Stealth: 17, made it.", SAID)
        self.shows(desk, "17 passed", KIM)
        self.count(desk, "ada", 9)
        self.shows(desk, "9 failed, typed by you", ADA)
        self.shows(desk, "1 of 2 passed.", TALLY)
        self.assertNotIn("group", desk.inner_text(TALLY))
        # Tactical Mind that could not be paid for comes off again, and the phone says so in these words.
        (first,) = [e["payload"] for e in self.story("check_answered") if e["characterId"] == "kim"]
        for n, total, using in ((1, 21, "Tactical Mind"), (2, 17, "nothing added after all")):
            self.answer(self.kim, "kim", total, n=n, throw=first["throw"], using=using)
        self.shows(desk, "17 passed, nothing added after all", KIM)
        self.assertNotIn("with nothing", desk.inner_text(KIM))
        self.press(desk, "Finish the check", FOLD)
        self.until(kim, f"() => !document.querySelector({json.dumps(SAID)})")
        self.assertEqual(desk.crashed + kim.crashed, [])
