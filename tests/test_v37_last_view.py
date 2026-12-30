"""The last look at the screens of 3.7: the second Enter, where the focus goes, a lost answer,
a spent die on the other cards, and a die added to initiative while the fight goes on."""
from __future__ import annotations

import json
import unittest

import tests.doors as doors
import tests.test_v37_fix_screens as fix
import tests.test_v37_trade_screens as trades
from tests.test_link import hero
from tests.test_v37_effects import PANEL
from tests.test_v37_fix_screens import DIE, FOCUS, VENOM

setUpModule, tearDownModule = fix.setUpModule, fix.tearDownModule

SPELL = "() => document.activeElement.closest('.spell')?.querySelector('strong').textContent"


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
        for left in (1, 0):
            self.press(dm, "Approve", ".dm-trades")
            self.came(lambda: self.states().count("waiting"), left)
            self.until(dm, """(n) => [...document.querySelectorAll('.dm-trades button')]
              .filter((b) => b.textContent === 'Approve').length === n""", left)
        self.assertEqual(self.states(), ["done"] * 3)
        dm.click(".trade-log summary")
        self.twice(dm, ".trade-log", "Take it back")
        self.assertEqual(self.states(), ["back", "done", "done"])

    def test_nor_on_a_phone(self):
        self.offers(yes=False)
        bob = self.phone("bob")
        self.shows(bob, "3 trades are open", ".trade-waits")
        bob.click("[data-keep='trade:line']")
        self.shows(bob, "3 GP", ".trades")
        self.twice(bob, ".trades", "Yes, trade")
        self.assertEqual(self.states(), ["open", "open", "waiting"])


class Keys(doors.Doors, fix.Table):
    def test_cast_goes_back_to_the_same_spell(self):
        self.table()
        ann = self.phone("ann", self.ann)
        doors.hero_page(ann, "spells")
        rows = ann.locator("main button.spell")
        rows.last.focus()
        mine = ann.evaluate(SPELL)
        self.assertNotEqual(mine, rows.first.locator("strong").text_content())
        for how in ("Escape", "Enter"):
            rows.last.focus()
            ann.keyboard.press("Enter")
            ann.wait_for_selector(".action-sheet .f-main")
            ann.focus(".action-sheet .f-main")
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
        doors.hero_page(ann, "features")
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
        self.overview(bob)
        for words_, left, at in (("Use it", ["Venom"], "Effects"), ("Take it off", [], "Defences")):
            bob.locator(f"{PANEL} button:text-is('{words_}')").last.focus()
            bob.keyboard.press("Enter")
            self.came(lambda: self.has("bob"), left)
            bob.wait_for_timeout(900)
            self.assertIn(at, bob.evaluate(FOCUS))         # with the panel gone, the name of the page


class LostAnswer(doors.Doors, fix.Table):
    def lost(self):
        """Aid is on Bob, and the page went away before it heard so."""
        self.table()
        ann = self.phone("ann", self.ann)
        ann.route("**/api/give", lambda r: (r.fetch(), r.abort()))
        self.cast(ann, "Aid", level=2)
        self.pick(ann, "Bob")
        self.shows(ann, "Sent again", ".action-sheet")
        return ann

    def test_what_arrived_is_not_offered_again(self):
        ann = self.lost()
        ann.reload()
        ann.wait_for_selector("main .hero-vitals")
        self.came(lambda: self.disk("characters", "ann").get("toGive"), None)
        ann.wait_for_timeout(500)
        self.overview(ann)
        self.assertEqual(ann.locator("text=nobody has it yet").count(), 0)
        self.assertEqual((self.has("bob"), self.spent()), (["Aid"], {"2": 1}))

    def test_both_ways_look_first(self):
        self.table()
        for n, words_ in enumerate(("Give it", "Take it back")):
            with self.subTest(words_):
                act = f"a-lost-000{n}"
                self.give("ann", slotState={"2": 1}, toGive=[{"act": act, "name": "Aid", "spell": "aid", "level": 2, "took": {"slot": 2}}])
                self.give("bob")
                ann = self.phone("ann", self.ann)
                self.overview(ann)
                self.shows(ann, "Aid is paid for, and nobody has it yet.", PANEL)
                # It arrives while the thumb is on its way.
                ann.evaluate("""async ([where, words, act]) => {
                  const b = [...document.querySelectorAll(`${where} button`)].find((x) => x.textContent === words);
                  const { db } = await import('/core/db.js');
                  await db.give({ act, do: 'give', key: 'aid', by: 'ann', level: 2, to: [{ hero: 'bob' }] });
                  b.click(); }""", [PANEL, words_, act])
                self.told(ann, "Bob has Aid already")
                self.came(lambda: self.disk("characters", "ann").get("toGive"), None)
                self.assertEqual((self.has("bob"), self.has("kim"), self.spent(), ann.locator(".give-who").count()), (["Aid"], [], {"2": 1}, 0))
                ann.close()


class Dice(doors.Doors, fix.Table):
    def test_a_spent_die_leaves_every_card(self):
        self.table()
        self.give("bob", DIE, {**DIE, "id": "y", "key": "other", "name": "Luck"})
        bob = self.phone("bob", self.bob)
        offers = bob.locator("#rollcards .rc-offers button")
        doors.hero_page(bob, "checks")
        doors.check_page(bob, "Saves")
        for n, save in ((2, "wis"), (4, "str")):
            doors.roll_check(bob, f"save:{save}")
            self.until(bob, "(n) => document.querySelectorAll('#rollcards .rc-offers button').length === n", n)
        offers.first.click()
        self.shows(bob, ", with Bardic Inspiration", "#rollcards")
        self.until(bob, "() => document.querySelectorAll('#rollcards .rc-offers button').length === 2")
        self.assertEqual(set(offers.all_inner_texts()), {"Add 1d8: Luck"})
        # Gone by another hand, it leaves the cards as well.
        self.overview(bob)
        self.press(bob, "Take it off", PANEL)
        self.until(bob, "() => !document.querySelector('#rollcards .rc-offers button')")


class Solo(fix.Table):
    fight, go = fix.SoloFight.fight, fix.SoloFight.go

    def order(self, page):
        return page.evaluate("""async () => { const e = (await import('/core/store.js')).getState().encounter;
          return [e.round, e.combatants[e.turn].name, e.combatants.map((c) => c.name)]; }""")

    def started(self, turns, orcs, before=lambda page: None):
        """Orcs before Kim, `turns` presses of Next, and then the die on Kim's card, an 8."""
        page = self.fight(effects=[DIE])
        page.evaluate("""async (orcs) => { const s = await import('/core/store.js'); const e = s.getState().encounter;
          const k = e.combatants.find((c) => c.characterId);
          const o = (n) => ({ id: n, name: n, side: 'enemy', ac: 1, hp: 5, hpMax: 5, temp: 0, initiative: null, initiativeMod: 6, conditions: [] });
          s.setState({ encounter: { ...e, combatants: [...orcs.map(o), { ...k, initiative: null }], started: false, round: 0, turn: 0 } }); }""", orcs)
        page.evaluate("() => document.querySelector('#rollcards').replaceChildren()")
        self.go(page, "sheet")
        self.go(page, "combat")
        self.falls(page, 0.35)
        self.press(page, "Roll initiative & start")
        page.wait_for_selector("#rollcards button")
        for _ in range(turns):
            self.press(page, "Next turn")
        self.falls(page, 0.97)
        before(page)
        kim = "async () => (await import('/core/store.js')).getState().encounter.combatants.find((c) => c.characterId).initiative"
        was = page.evaluate(kim)
        page.click("#rollcards .rc-offers button")
        self.came(lambda: self.has("kim"), [])
        self.came(lambda: page.evaluate(kim), was + 8)
        return page

    def turns(self, page, n):
        out = [self.order(page)[:2]]
        for _ in range(n):
            self.press(page, "Next turn")
            out.append(self.order(page)[:2])
        return out

    def test_a_die_costs_nobody_the_first_turn(self):
        page = self.started(1, ["A", "B", "C"])
        self.assertEqual(self.order(page), [1, "B", ["A", "B", "Kim", "C"]])
        self.assertEqual(self.turns(page, 3), [[1, "B"], [1, "Kim"], [1, "C"], [2, "A"]])

    def test_a_turn_passed_while_a_sheet_is_saved_stays_passed(self):
        page = self.started(0, ["A"])
        self.assertEqual(self.turns(page, 1), [[1, "Kim"], [1, "A"]])
        page.evaluate("""async () => { const s = await import('/core/store.js'); const e = s.getState().encounter;
          e.combatants.find((c) => c.characterId).conditions = [{ name: 'Prone', rounds: 1 }]; s.setState({ encounter: { ...e } }); }""")
        held = []
        page.route("**/api/characters/kim*", lambda r: held.append(r) if r.request.method == "PUT" and not held else r.fallback())
        self.press(page, "Next turn")                            # Kim's, and Prone runs out on the sheet
        self.came(lambda: page.wait_for_timeout(50) or len(held), 1)
        self.press(page, "Next turn")                            # A's again
        self.assertEqual(self.order(page)[:2], [2, "A"])
        held[0].continue_()
        self.came(lambda: page.wait_for_timeout(50) or self.disk("characters", "kim").get("conditions") or [], [])
        page.wait_for_timeout(300)
        self.assertEqual(self.order(page)[:2], [2, "A"])

    def test_a_die_counts_when_the_story_did_not_hear_of_it(self):
        """The die is spent by then: with no line of it in the Story, it was spent for nothing."""
        page = self.started(1, ["A", "B", "C"], lambda p: p.route("**/api/events", lambda r: (
            r.abort() if r.request.method == "POST" else r.fallback())))
        self.assertEqual(self.order(page), [1, "B", ["A", "B", "Kim", "C"]])
        self.told(page, "Not saved in the Story")

    def test_nor_gives_anybody_a_second_one(self):
        page = self.started(2, ["A", "B"])
        self.assertEqual(self.turns(page, 1), [[1, "Kim"], [2, "A"]])


if __name__ == "__main__":
    unittest.main()
