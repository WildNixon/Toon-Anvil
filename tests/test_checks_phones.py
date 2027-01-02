"""A check the DM asks the phones for, from the desk: one call to every hero,
their totals in the DM's list, and who passed worked out on the DM's screen
alone. A DC the DM keeps stays in the DM's own tab.

The phone's own card is another hand's work (tests/test_checks_phone_side.py).
Here a phone answers as its card would: with a line of its own, sent with its
own token. What its page is sent, and what it keeps, is read for the DC.
"""
from __future__ import annotations

import gzip
import json
import re
import unittest

import tests.test_checks_desk as at
from tests.test_checks_desk import DC, FOLD, WHAT, Table
from tests.test_link import hero

setUpModule, tearDownModule = at.setUpModule, at.tearDownModule

KIM, ADA = f"{FOLD} li[data-hero='kim']", f"{FOLD} li[data-hero='ada']"
TALLY = f"{FOLD} [data-tally]"
KEPT = re.compile(r"(?<![\w.])87(?!\w)")
# What the phone's card reads: the lines of a check, as this seat is given them.
READ = """async () => { const { db } = await import('/core/db.js');
  return (await db.eventsAfter('', { type: ['check_called', 'check_answered', 'check_closed'] })).events; }"""
STORED = "() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }, location.href, document.body.innerText])"


class Asked(Table):
    def ask(self, desk, what="s:stealth", dc="87", tell=False, group=True):
        desk.select_option(WHAT, what)
        desk.fill(DC, dc)
        desk.set_checked(f"{FOLD} [data-keep='party:check:said']", tell)
        if desk.locator(f"{FOLD} [data-keep='party:check:group']").count():
            desk.set_checked(f"{FOLD} [data-keep='party:check:group']", group)
        self.press(desk, "Ask their phones", FOLD)
        self.shows(desk, "Finish the check", FOLD)

    def call(self, who):
        return [e for e in self.story("check_called") if e["characterId"] == who][-1]["payload"]

    def answer(self, token, who, total, n=0, throw="t-1", using=None):
        self.sent = getattr(self, "sent", 0) + 1
        res = self.post("/api/events", [{"id": f"ans-{who}-{self.sent}", "type": "check_answered", "characterId": who,
                                         "payload": {"call": self.call(who)["call"], "throw": throw, "n": n, "total": total,
                                                     "nat": None, "by": "player", "with": using}}], token=token)
        self.assertEqual(res.status, 200, res.body)

    def count(self, desk, who, total):
        desk.fill(f"{FOLD} [data-keep='party:check:total:{who}']", str(total))
        desk.keyboard.press("Enter")

    def files(self):
        # The day's copies of the Story are packed, and hold what it holds.
        return [(gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()).decode("utf-8") for p in self.sandbox.data.rglob("*.json*")]


class AKeptDc(Asked):
    def test_a_kept_dc_reaches_no_phone_and_the_desk_says_who_passed(self):
        desk, phone = self.desk(), self.opened("sheet", self.kim, "player")
        other = self.opened("table", self.seat("Mo"), "player")
        self.shows(desk, "A DC you do not tell stays on this screen.", FOLD)
        self.ask(desk, dc="87")
        self.shows(desk, "still to roll Stealth", KIM)
        self.shows(desk, "nobody plays Ada Reed here: type the total", ADA)
        self.assertEqual([(e["characterId"], e["payload"]["said"], e["payload"]["dc"], e["payload"]["skill"]) for e in self.story("check_called")],
                         [("ada", False, None, "stealth"), ("kim", False, None, "stealth")])
        self.assertEqual(len({e["payload"]["call"] for e in self.story("check_called")}), 1, "one press is one call")

        self.answer(self.kim, "kim", 90)
        self.shows(desk, "90 passed", KIM)
        self.count(desk, "ada", 17)
        self.shows(desk, "17 failed, typed by you", ADA)
        self.shows(desk, "1 of 2 passed. At least half: the group passes.", TALLY)
        self.assertEqual([(e["characterId"], e["payload"]["by"], e["payload"]["total"]) for e in self.story("check_answered")],
                         [("kim", "player", 90), ("ada", "dm", 17)])
        # A second try of the same throw corrects the row.
        self.answer(self.kim, "kim", 95, n=1, using="Tactical Mind")
        self.shows(desk, "95 passed, was 90, with Tactical Mind", KIM)
        # The DM thinks again about the DC: it is theirs to change while it is kept.
        desk.fill(DC, "96")
        self.shows(desk, "95 failed", KIM)
        desk.fill(DC, "87")
        self.shows(desk, "95 passed", KIM)

        for page in (phone, other):
            self.heard_all(page)
        mine, theirs = phone.evaluate(READ), other.evaluate(READ)
        self.assertEqual([e["type"] for e in mine], ["check_called", "check_answered", "check_answered"])
        self.assertEqual(theirs, [], "nobody is told who else was asked")
        reached = self.reached(phone) + self.reached(other)
        self.assertTrue(any("check_called" in x for x in reached), "the phone reads its call")
        for where, words in (("the phones", reached), ("the desk's requests", [x for x in desk.asked if "/api/" in x]),
                             ("the server's files", self.files()), ("the phones' own pages", [phone.evaluate(STORED), other.evaluate(STORED)])):
            self.assertEqual([x[:300] for x in words if KEPT.search(x)], [], where)
            if where != "the desk's requests":
                self.assertEqual([x[:300] for x in words if re.search(r"\bpassed\b|\"failed\"|group passes|of 2 passed", x)], [], where)
        # In the DM's own tab, and nowhere else of this browser.
        self.assertEqual(json.loads(desk.evaluate("() => sessionStorage.getItem('toonanvil.kept')"))["dc"], "87")
        self.assertNotRegex(desk.evaluate("() => JSON.stringify([{ ...localStorage }, location.href])"), KEPT)

        self.press(desk, "Finish the check", FOLD)
        self.shows(desk, "Ask their phones", FOLD)
        self.assertEqual(sorted(e["characterId"] for e in self.story("check_closed")), ["ada", "kim"])
        self.assertEqual(desk.crashed + phone.crashed + other.crashed, [])

    def test_a_reload_keeps_the_dc_in_this_tab_and_another_desk_asks_for_it(self):
        desk = self.desk()
        self.ask(desk, dc="87")
        self.answer(self.kim, "kim", 90)
        self.shows(desk, "90 passed", KIM)
        desk.reload()
        desk.wait_for_selector("main [data-rendered='dm-stage'] button:visible")
        self.shows(desk, "Watching for Stealth", f"{FOLD}[open]")
        self.assertEqual(desk.input_value(DC), "87")
        self.shows(desk, "90 passed", KIM)

        second = self.opened("dm-stage", self.dm, "dm")
        self.shows(second, "The DC was kept on another screen. Type it here to see who passed.", f"{FOLD}[open]")
        self.shows(second, "90", KIM)
        self.assertNotRegex(second.inner_text(KIM), r"passed|failed")
        self.assertEqual(second.input_value(DC), "")
        second.fill(DC, "91")
        self.shows(second, "90 failed", KIM)
        self.assertNotRegex(second.evaluate("() => JSON.stringify([{ ...localStorage }, location.href])"), r"\b(87|91)\b")
        # Taken out here, she is out on the other desk too; and there is no putting back, only asking again.
        second.click(f"{FOLD} button[aria-label='Take Ada Reed out of the check']")
        self.until(desk, f"() => !document.querySelector(\"{ADA}\")")
        self.assertEqual(desk.locator(f"{FOLD} button:has-text('Put Ada Reed back')").count(), 0)
        self.assertEqual(desk.crashed + second.crashed, [])

    def test_a_dc_that_is_told_is_in_the_call_and_plain_on_the_desk(self):
        desk, phone = self.desk(), self.opened("sheet", self.kim, "player")
        desk.select_option(WHAT, "s:stealth")
        desk.fill(DC, "")
        desk.set_checked(f"{FOLD} [data-keep='party:check:said']", True)
        self.press(desk, "Ask their phones", FOLD)
        self.shows(desk, "Type the DC first, or do not tell it.")
        self.assertEqual(self.story(), [])
        self.ask(desk, dc="13", tell=True)
        self.assertEqual({(e["payload"]["said"], e["payload"]["dc"]) for e in self.story("check_called")}, {(True, 13)})
        self.assertEqual(desk.locator(DC).count(), 0, "a DC that was said is not changed after")
        self.shows(desk, "DC 13, told to the players", FOLD)
        self.answer(self.kim, "kim", 13)
        self.shows(desk, "13 passed", KIM)
        self.heard_all(phone)
        self.assertEqual([e["payload"].get("dc") for e in phone.evaluate(READ) if e["type"] == "check_called"], [13])
        # No DC at all, and not told: only totals come.
        self.press(desk, "Finish the check", FOLD)
        self.ask(desk, dc="")
        self.answer(self.kim, "kim", 4, throw="t-2")
        self.shows(desk, "With no DC only the totals are shown.", TALLY)
        self.shows(desk, "4", f"{KIM} .call-said")
        self.assertNotRegex(desk.inner_text(KIM), r"passed|failed")
        self.assertEqual(desk.crashed + phone.crashed, [])

    def test_a_reply_that_is_lost_and_a_press_that_never_arrives(self):
        desk = self.desk()
        desk.select_option(WHAT, "s:stealth")
        # Never sent at all: nobody was asked, and the fold is as it was.
        self.drop(desk, r"/api/events$", times=1, method="POST")
        self.press(desk, "Ask their phones", FOLD)
        self.shows(desk, "Nobody was asked.")
        self.assertEqual(self.story(), [])
        self.assertEqual(desk.locator(f"{FOLD} button:text-is('Ask their phones')").count(), 1)
        # Written, and the reply lost: the same press again sends the same lines, and they are there once.
        lost = []

        def no_reply(route):
            if not lost and route.request.method == "POST":
                lost.append(route.request.post_data)
                route.fetch()
                route.abort()
            else:
                route.fallback()
        desk.route(re.compile(r"/api/events$"), no_reply)
        self.press(desk, "Ask their phones", FOLD)
        self.until(desk, "() => /Nobody was asked/.test(document.body.innerText)")
        self.came(lambda: len(self.story("check_called")), 2)
        self.assertEqual(desk.locator(f"{FOLD} button:text-is('Finish the check')").count(), 0)
        self.press(desk, "Ask their phones", FOLD)
        self.shows(desk, "Finish the check", FOLD)
        self.assertEqual([e["id"] for e in self.story()], [f"{self.call('ada')['call']}.ada", f"{self.call('kim')['call']}.kim"])
        self.assertEqual(self.call("ada")["call"], self.call("kim")["call"])
        self.assertEqual(desk.crashed, [])

    def test_two_desks_ask_and_the_older_one_says_so(self):
        first, second = self.desk(), self.desk()                 # both folds are drawn before anybody asks
        self.ask(first, dc="12")
        self.ask(second, dc="9")
        self.shows(first, "asked for something else since", KIM)
        self.shows(first, "asked for something else since", ADA)
        self.assertEqual(first.locator(f"{KIM} input:visible, {KIM} button:visible:text-is('Count it')").count(), 0)
        self.answer(self.kim, "kim", 10)
        self.shows(second, "10 passed", KIM)
        self.assertNotIn("10", first.inner_text(KIM))
        # The newer desk finishes: on the older one nobody is left in it.
        self.press(second, "Finish the check", FOLD)
        self.press(first, "Finish the check", FOLD)
        self.shows(first, "Ask their phones", FOLD)
        self.assertEqual(first.crashed + second.crashed, [])

    def test_a_server_that_takes_no_checks_gets_the_fold_of_before(self):
        def older(route):
            res = route.fetch()
            body = res.json()
            body.pop("checks", None)
            route.fulfill(response=res, json=body)

        page = self.page(token=self.dm, role="dm", last="kim")
        page.route(re.compile(r"/api/table(\?.*)?$"), older)
        page.goto(f"{self.base}/#dm-stage")
        page.wait_for_selector("main [data-rendered='dm-stage'] button:visible")
        page.click(f"{FOLD} > summary")
        self.assertEqual(page.locator(f"{FOLD} button:text-is('Watch for it')").count(), 1)
        self.assertEqual(page.locator(f"{FOLD} button:text-is('Ask their phones'), {FOLD} [data-keep='party:check:said'], "
                                      f"{FOLD} [data-keep='party:check:group']").count(), 0)
        self.press(page, "Watch for it", FOLD)
        self.shows(page, "Stop watching", FOLD)
        self.assertEqual(self.story(), [])


class AGroup(Asked):
    def setUp(self):
        super().setUp()
        self.keep("characters", hero("bo", "Bo Tan"))
        self.keep("characters", hero("cy", "Cy Vale"))

    def test_at_least_half_and_the_phones_hear_no_tally(self):
        desk, phone = self.desk(), self.opened("sheet", self.kim, "player")
        self.assertTrue(desk.is_checked(f"{FOLD} [data-keep='party:check:group']"), "as a group at first")
        self.assertFalse(desk.is_checked(f"{FOLD} [data-keep='party:check:said']"), "kept at first")
        self.ask(desk, dc="12")
        self.assertEqual({e["payload"]["group"] for e in self.story("check_called")}, {True})
        self.answer(self.kim, "kim", 5)
        self.shows(desk, "0 of 4 passed. At least half is 2, and 3 still to roll.", TALLY)
        self.count(desk, "ada", 15)
        self.shows(desk, "15 passed", ADA)
        self.count(desk, "bo", 20)
        self.shows(desk, "2 of 4 passed. At least half: the group passes.", TALLY)       # 2 of 4 is enough
        self.assertNotIn("SRD", desk.inner_text(FOLD))
        self.press(desk, "Finish the check", FOLD)
        self.shows(desk, "At least half pass (2 of 4)", FOLD)
        self.assertNotIn("SRD", desk.inner_text(FOLD))

        # Three of them: one of three is not half.
        desk.click(f"{FOLD} button[aria-label='Cy Vale tries']")
        self.ask(desk, dc="12")
        self.assertEqual(sorted(e["characterId"] for e in self.story("check_called")[4:]), ["ada", "bo", "kim"])
        self.answer(self.kim, "kim", 5, throw="t-2")
        self.count(desk, "bo", 20)
        self.shows(desk, "20 passed", f"{FOLD} li[data-hero='bo']")
        self.count(desk, "ada", 3)
        self.shows(desk, "1 of 3 passed. Fewer than half: the group fails.", TALLY)
        self.press(desk, "Finish the check", FOLD)

        # Each for themselves: the count, and no word about a group.
        self.ask(desk, dc="12", group=False)
        self.assertEqual({e["payload"]["group"] for e in self.story("check_called")[7:]}, {False})
        self.count(desk, "bo", 20)
        self.shows(desk, "1 of 3 passed.", TALLY)
        self.assertNotIn("half", desk.inner_text(TALLY))

        self.heard_all(phone)
        phone.evaluate(READ)
        reached = self.reached(phone) + [phone.evaluate(STORED)] + self.files()
        self.assertTrue(any("check_called" in x for x in reached))
        self.assertEqual([x[:300] for x in reached if re.search(r"group passes|group fails|of [34] passed|At least half is", x)], [])
        self.assertEqual(desk.crashed + phone.crashed, [])


if __name__ == "__main__":
    unittest.main()
