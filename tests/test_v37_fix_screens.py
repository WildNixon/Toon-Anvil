"""What the review of 3.7 found on the screens: giving, rolling, conditions, trades and the keyboard.

Each test is one finding, played as the person at the table met it.
"""
from __future__ import annotations

import json
import unittest

import tests.test_v37_effects as effects
import tests.test_v37_trade_screens as trades
import tests.test_words as words
from tests import _phone_pack as pack
from tests.doors import hero_page, hub, you
from tests.test_link import hero
from tests.test_v37_effects import FALLS, PANEL
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

DIE = {"id": "x", "key": "bardic-inspiration", "name": "Bardic Inspiration", "says": "Once.", "from": {"name": "Ann", "hero": "ann"},
       "one": True, "time": {"minutes": 60}, "rules": [{"type": "roll_die", "dice": "1d8", "on": "D20 Tests"}]}
VENOM = {"id": "v", "key": "own:venom", "name": "Venom", "says": "", "from": {"name": "the DM", "dm": True}, "time": {},
         "rules": [{"type": "condition", "condition": "Poisoned"}]}
BANE = {"id": "b", "key": "bane", "name": "Bane", "says": "Subtract", "from": {"name": "Ann", "hero": "ann"}, "harm": True,
        "time": {"rounds": 10}, "rules": [{"type": "roll_die", "dice": "1d4", "less": True, "on": "attack rolls and saving throws"}]}
FOLD = "details[data-keep='fold:conditions']"
FOCUS = "() => { const a = document.activeElement; return a === document.body ? 'nowhere' : a.getAttribute('aria-label') || a.innerText || a.tagName; }"
WIDE = {"width": 1300, "height": 900}


class Table(effects.Effects):
    def give(self, hid, *laid, **more):
        self.keep("characters", {**self.disk("characters", hid), **more, "effects": list(laid)})

    def falls(self, page, x):
        """From here on every die falls at `x` of its height. The app draws 256 at a time, so those are used up."""
        page.evaluate(FALLS, x)
        page.evaluate("async () => { const { defaultRng } = await import('/core/rng.js'); for (let i = 0; i < 256; i += 1) defaultRng.die(20); }")

    def text(self, page, where):
        return page.evaluate("(w) => [...document.querySelectorAll(w)].map((x) => x.innerText).join(' | ')", where)

    def pick(self, page, *names):
        # The only one there is ticked already.
        for n in names:
            page.locator(f".action-sheet .give-one:has-text('{n}') input").check()
        page.locator(".action-sheet button:text-is('Give it')").last.click()       # the sheet on top

    def spent(self, hid="ann"):
        return {k: v for k, v in (self.disk("characters", hid).get("slotState") or {}).items() if v}


class SoloFight(Table):
    """No table open: the fight is in Combat, and a spell is cast on the Hero, side by side on a wide screen."""

    def cast(self, page, spell="Bless"):
        hero_page(page, "spells")
        page.locator("main .spell-row, main li, main .panel div", has_text=spell).locator("button:text-is('Cast')").last.click()

    def level(self, page, n):
        page.click(f".action-sheet button:has-text('Level {n}')")

    def fight(self, **ann):
        self.keep("characters", {**self.disk("characters", "ann"), "id": "kim", "name": "Kim", **ann})
        page = self.open("combat")
        page.set_viewport_size(WIDE)
        self.press(page, "New encounter")
        page.click("main button:has-text('Add Kim')")
        page.evaluate("""async () => { const s = await import('/core/store.js'); const e = s.getState().encounter;
          s.setState({ encounter: { ...e, combatants: [...e.combatants, { id: 'gob', name: 'Goblin', side: 'enemy', ac: 12, hp: 20,
            hpMax: 20, temp: 0, initiative: 1, conSave: 2, conditions: [] }] } }); }""")
        self.press(page, "Roll initiative & start")
        self.shows(page, "Round 1")
        return page

    def go(self, page, mode):
        page.evaluate("(m) => { location.hash = `#${m}`; }", mode)
        page.wait_for_selector(f"main [data-rendered='{mode}']")

    def rows(self, page):
        return page.evaluate("async () => (await import('/core/store.js')).getState().encounter")

    def test_what_they_had_before_waits_for_the_answer(self):
        page = self.fight(slotState={}, concentration=None)
        self.go(page, "sheet")
        self.cast(page, "Bless")
        self.level(page, 1)
        self.pick(page, "Kim", "Ann")
        self.told(page, "Bless given")
        for answer, left in (("off", ["Bless"]), ("nobody", [])):
            page.wait_for_timeout(700)
            self.cast(page, "Bane")
            self.level(page, 1)
            self.anyway(page)
            page.wait_for_selector(".give-who")
            page.wait_for_timeout(500)
            self.assertEqual((self.has("kim"), self.has("ann")), (["Bless"], ["Bless"]))
            if answer == "off":
                page.keyboard.press("Escape")
                self.told(page, "What Bane cost is back.")
                self.assertEqual(self.disk("characters", "kim")["concentration"], "Bless")
            else:
                page.click(".action-sheet button:text-is('Nobody: it missed, or they saved')")
            self.came(lambda: (self.has("kim"), self.has("ann")), (left, left))
            page.wait_for_timeout(400)
            self.assertEqual((self.has("kim"), self.has("ann")), (left, left))

    def test_a_spell_from_play_reaches_the_foe_in_combat(self):                        # joins-2
        for seen_combat in (False, True):
            with self.subTest(combat_had_an_effect=seen_combat):
                page = self.fight(effects=[DIE] if seen_combat else [], slotState={}, concentration=None)
                self.go(page, "sheet")
                self.cast(page, "Bless")
                self.level(page, 1)
                page.wait_for_selector(".give-who")
                self.assertNotIn("Goblin", self.text(page, ".give-who"), "Bless is not for a foe")
                page.keyboard.press("Escape")
                page.wait_for_selector(".action-sheet", state="detached")
                self.assertEqual(self.spent("kim"), {})
                self.cast(page, "Bane")
                self.level(page, 1)
                self.pick(page, "Goblin")
                self.told(page, "Bane given")
                self.assertEqual([e["name"] for e in self.rows(page)["effects"]["gob"]], ["Bane"])
                self.assertEqual(self.spent("kim"), {"1": 1})
                self.go(page, "combat")
                page.locator(".fighter", has_text="Bane, 10 rounds left").last.wait_for()
                page.close()

    def test_an_error_of_our_own_is_not_a_lost_answer(self):                           # joins-2
        page = self.fight()
        page.evaluate("""() => { const real = JSON.stringify; JSON.stringify = (x, ...more) => {
          if (x?.do === 'give') throw new TypeError('A thing the page got wrong'); return real(x, ...more); }; }""")
        self.go(page, "sheet")
        self.cast(page, "Bless")
        self.level(page, 1)
        self.pick(page, "Kim")
        self.told(page, "A thing the page got wrong. What Bless cost is back.")
        self.assertEqual(page.locator("button:text-is('Try again')").count(), 0)
        self.came(lambda: self.spent("kim"), {})

    def test_an_effect_from_a_foe_hangs_on_its_concentration(self):                    # rules-18
        page = self.fight()
        page.click(".fighter button[aria-label='More for Kim']")
        page.click(".action-sheet button:text-is('Give an effect')")
        page.select_option(".give-what", label="Bane")
        page.select_option(".give-form label:has-text('From') select", "gob")
        page.click(".action-sheet button:text-is('Give it')")
        self.told(page, "Bane given")
        self.assertEqual([c["concentrating"] for c in self.rows(page)["combatants"] if c["id"] == "gob"], ["Bane"])
        self.assertEqual(self.has("kim"), ["Bane"])
        page.fill("input[aria-label='Hit points for Goblin']", "30")
        page.click("button[aria-label='Hit Goblin']")
        self.came(lambda: self.has("kim"), [])

    def test_a_die_is_offered_in_combat_and_can_be_used_from_the_menu(self):           # joins-11
        page = self.fight(effects=[DIE])
        page.evaluate("() => document.querySelector('#rollcards')?.replaceChildren()")
        self.falls(page, 0.5)
        page.locator("main button", has_text="Unarmed Strike").first.click()
        self.shows(page, "Add 1d8: Bardic Inspiration", "#rollcards")
        page.click(".fighter button[aria-label='More for Kim']")
        page.click(".action-sheet button:text-is('Use Bardic Inspiration')")
        self.shows(page, "Add it to your roll (1d8)", "#rollcards")
        self.came(lambda: self.has("kim"), [])

    def test_a_die_moves_the_initiative_and_a_lost_save(self):                         # joins-11
        page = self.fight(effects=[DIE, {**DIE, "id": "y", "key": "other", "name": "Luck"}])
        page.click("#rollcards button:has-text('Luck')")
        self.shows(page, "Kim: initiative, with Luck", "#rollcards")
        total = page.evaluate("() => [...document.querySelectorAll('#rollcards .rollcard')].at(-1).querySelector('.rc-total').textContent")
        page.locator(".fighter:has-text('Kim') .fighter-at", has_text=total).wait_for()
        self.go(page, "sheet")
        self.cast(page, "Bless")
        self.level(page, 1)
        self.pick(page, "Kim")
        self.told(page, "Bless given")
        self.go(page, "combat")
        page.fill("input[aria-label='Hit points for Kim']", "4")
        page.click("button[aria-label='Hit Kim']")
        self.falls(page, 0.1)                           # 3 and 2 and 1 of Bless, and 8 more
        page.click(".fighter .focus-note button:has-text('Roll it')")
        self.came(lambda: self.disk("characters", "kim").get("concentration"), None)
        self.falls(page, 0.95)
        page.locator("#rollcards .rollcard", has_text="save to keep Bless").locator("button").click()
        self.told(page, "Bless holds after all")
        self.came(lambda: self.disk("characters", "kim").get("concentration"), "Bless")

    def test_a_foe_saves_with_what_lies_on_it(self):                                   # joins-11
        page = self.fight()
        page.evaluate("""async (bane) => { const s = await import('/core/store.js'); const e = s.getState().encounter;
          Object.assign(e.combatants.find((c) => c.id === 'gob'), { concentrating: 'Hold Person', concentrationId: 'q',
            concentrationSaves: { on: 'Hold Person', due: [{ id: 'd1', dc: 10 }] } });
          s.setState({ encounter: { ...e, effects: { gob: [bane] } } }); }""", BANE)
        self.go(page, "sheet")
        self.go(page, "combat")
        page.locator(".fighter:has-text('Goblin')", has_text="Bane, 10 rounds left").wait_for()
        self.falls(page, 0.42)
        page.click(".fighter:has-text('Goblin') .focus-note button:has-text('Roll it')")
        self.told(page, "-2 Bane")


class Giving(Table):
    def test_calling_it_off_costs_nothing(self):                                       # joins-3 and the decision
        self.table()
        self.give("ann", concentration="Aid of old", concentrationId="old")
        ann = self.phone("ann", self.ann)
        self.cast(ann, level=3)
        self.anyway(ann)
        self.shows(ann, "Up to 5", ".give-who")
        ann.keyboard.press("Escape")
        ann.wait_for_timeout(400)
        now = self.disk("characters", "ann")
        self.assertEqual((self.spent(), now["concentration"], now["concentrationId"]), ({}, "Aid of old", "old"))
        self.assertEqual(self.story("spell_cast"), [])
        # For somebody the app does not know: cast, paid for, and nobody asked again.
        self.cast(ann, level=3)
        self.anyway(ann)
        ann.click(".action-sheet button:text-is('Cast it for nobody here')")
        self.came(self.spent, {"3": 1})
        self.overview(ann)
        self.shows(ann, "Nobody has your Bless yet.", PANEL)
        ann.click("#modes [data-place='now']")
        you(ann)
        self.shows(ann, "Nobody has your Bless yet.", ".action-sheet .effects")
        self.press(ann, "Give it", ".action-sheet .effects")
        self.shows(ann, "Up to 5", ".give-who")
        self.pick(ann, "Bob")
        self.came(lambda: [e["level"] for e in self.disk("characters", "bob").get("effects") or []], [3])

    def test_a_spell_at_a_foe_that_is_called_off_after_the_dice_goes_back(self):       # the decision
        self.table()
        self.give("ann", concentration="Bless", concentrationId="old")
        ann = self.phone("ann", self.ann)
        self.cast(ann, "Bane", level=2)
        self.anyway(ann)
        ann.wait_for_selector(".give-who")
        self.assertEqual(self.spent(), {"2": 1}, "it is rolled for, so it is paid for")
        ann.keyboard.press("Escape")
        self.told(ann, "What Bane cost is back.")
        now = self.disk("characters", "ann")
        self.assertEqual((self.spent(), now["concentration"], now["concentrationId"], now.get("toGive")), ({}, "Bless", "old", None))

    def test_a_page_that_went_away_leaves_it_to_be_given(self):                        # joins-3
        self.table()
        ann = self.phone("ann", self.ann)
        self.cast(ann, "Bane", level=2)
        ann.wait_for_selector(".give-who")
        ann.reload()
        self.shows(ann, "Bane is paid for, and nobody has it yet.", PANEL)
        self.press(ann, "Give it", PANEL)
        self.shows(ann, "Up to 4", ".give-who")
        self.pick(ann, "Goblin 5")
        self.came(lambda: [e["level"] for e in self.disk("encounters", "current").get("effects", {}).get("c5", [])], [2])
        self.came(lambda: self.disk("characters", "ann").get("toGive"), None)
        self.assertEqual(self.spent(), {"2": 1})

    def test_refused_it_costs_nothing(self):                                           # the decision
        self.table()
        self.request("POST", "/api/table/giving", {"on": False}, token=self.dm)
        ann = self.phone("ann", self.ann)
        ann.route("**/api/give", lambda r: r.fulfill(status=403, content_type="application/json", body='{"error": "The DM has giving switched off."}'))
        self.cast(ann, "Aid", level=2)
        self.pick(ann, "Bob")
        self.told(ann, "The DM has giving switched off. What Aid cost is back.")
        self.came(self.spent, {})
        self.assertIsNone(self.disk("characters", "ann").get("toGive"))

    def test_no_answer_and_it_had_arrived(self):                                       # the decision
        self.table()
        ann = self.phone("ann", self.ann)

        def swallow(route):
            route.fetch()
            route.abort()
        ann.route("**/api/give", swallow)
        self.cast(ann, "Aid", level=2)
        self.pick(ann, "Bob")
        self.shows(ann, "Sent again, it still counts only once", ".action-sheet")
        ann.click(".action-sheet button:text-is('Cancel')")
        self.told(ann, "Aid given")
        self.came(lambda: (self.spent(), self.has("bob"), self.disk("characters", "ann").get("toGive")), ({"2": 1}, ["Aid"], None))

    def test_a_feature_costs_its_use(self):                                            # gaps-7
        kin = hero("ann", "Ann")
        self.keep("characters", {**kin, "abilities": {**kin["abilities"], "cha": 14}, "classes": [{"class": "bard", "level": 5}]})
        self.table()
        ann = self.phone("ann", self.ann)
        hero_page(ann, "features")
        its = ann.locator("details.feature", has_text="Bardic Inspiration").first
        its.locator("summary").click()
        go = its.locator("button:text-is('Give Bardic Inspiration')")
        for left in (1, 0):
            go.click()
            self.pick(ann, "Bob")
            self.came(lambda: (self.disk("characters", "ann").get("resourceState") or {}).get("Bardic Inspiration"), left)
            ann.wait_for_selector(".action-sheet", state="detached")
            if left:
                go.click()
                ann.wait_for_selector(".give-who")
                ann.keyboard.press("Escape")
                ann.wait_for_timeout(300)
        self.until(ann, "() => [...document.querySelectorAll('.give-at')].some((b) => b.disabled)")
        self.shows(ann, "No Bardic Inspiration left", "details.feature[open]")
        # The hero is written first and the Story's line after, so it may be on its way.
        self.came(lambda: len(self.story("effect_given")), 2)

    def test_with_no_foe_it_says_when(self):                                           # joins-12
        self.host()
        token = self.seat("Ann", "ann")
        self.seat("Bob", "bob")
        self.give("ann", concentration="Bane", concentrationId="mine")
        ann = self.phone("ann", token)
        self.overview(ann)
        self.shows(ann, "Nobody has your Bane yet. Bane can be given in a fight.", PANEL)
        self.assertEqual(ann.locator(f"{PANEL} button:text-is('Give it')").count(), 0)

    def test_the_level_is_the_new_choices_own(self):                                   # gaps-8
        self.table()
        dm = self.desk()
        dm.click("button[data-keep='fight:give']")
        dm.select_option(".give-what", "foresight")
        dm.select_option(".give-what", "aid")
        self.assertEqual(dm.locator(".give-field:has-text('Slot level') select").input_value(), "2")
        self.pick(dm, "Bob")
        self.came(lambda: self.disk("characters", "bob")["hp"]["max"], 33)

    def test_the_dms_own_bad_effect_looks_bad(self):                                   # joins-13
        self.table()
        dm, bob = self.desk(), self.phone("bob", self.bob)
        self.overview(bob)
        dm.click("button[data-keep='fight:give']")
        dm.fill(".give-form label:has-text('Name') input", "Venom of the well")
        dm.get_by_role("combobox", name="Condition", exact=True).select_option("Poisoned")
        dm.get_by_role("combobox", name="A die", exact=True).select_option("-1d4")
        dm.get_by_role("combobox", name="The die counts on", exact=True).select_option("D20 Tests")
        self.assertEqual([dm.get_by_role("combobox", name=n, exact=True).count() for n in ("Advantage or disadvantage", "It counts on", "on")], [1, 1, 0])
        self.pick(dm, "Bob")
        self.shows(bob, "subtract 1d4 from every d20 roll and Poisoned", ".given-one.is-harm")
        self.shows(dm, "Venom of the well", ".c-given .chip.bad")


class Rolls(Table):
    def test_a_die_turns_a_death_save(self):                                           # joins-6
        self.table()
        for height, after in ((0.4, {"successes": 1, "failures": 0}), (0.2, {"successes": 0, "failures": 1})):      # 9 and 4, 5 and 2
            with self.subTest(after):
                self.give("bob", DIE, hp={"current": 0, "max": 28, "temp": 0}, deathSaves={"successes": 0, "failures": 0})
                bob = self.phone("bob", self.bob)
                self.falls(bob, height)
                bob.click(".death-panel button")
                self.came(lambda: self.disk("characters", "bob")["deathSaves"], {"successes": 0, "failures": 1})
                bob.click("#rollcards .rc-offers button")
                self.came(lambda: self.has("bob"), [])
                self.came(lambda: self.disk("characters", "bob")["deathSaves"], after)
                self.told(bob, "That makes it a success" if after["successes"] else "It stays a failure")
                bob.close()

    def test_no_die_is_offered_where_none_can_help(self):                              # joins-6
        self.table()
        self.give("bob", DIE, hp={"current": 0, "max": 28, "temp": 0}, deathSaves={"successes": 0, "failures": 0})
        bob = self.phone("bob", self.bob)
        self.falls(bob, 0.7)
        bob.click(".death-panel button")
        self.came(lambda: self.disk("characters", "bob")["deathSaves"], {"successes": 1, "failures": 0})
        bob.wait_for_timeout(600)
        self.assertEqual(bob.locator("#rollcards .rc-offers").count(), 0)

    def test_a_die_keeps_a_lost_spell(self):                                           # joins-6, the same cause
        self.table()
        self.give("bob", DIE, concentration="Bless", concentrationId="old", concentrationSaves={"on": "Bless", "due": [{"id": "d1", "dc": 10}]})
        bob = self.phone("bob", self.bob)
        self.falls(bob, 0.1)
        bob.click(".focus-note button:has-text('Roll it')")
        self.came(lambda: self.disk("characters", "bob")["concentration"], None)
        self.falls(bob, 0.95)
        bob.click("#rollcards .rc-offers button")
        self.came(lambda: [self.disk("characters", "bob")[k] for k in ("concentration", "concentrationId")], ["Bless", "old"])

    def test_a_die_moves_the_initiative_that_was_told(self):                           # joins-6, the same cause
        self.table()
        self.give("bob", DIE)
        bob = self.phone("bob", self.bob)
        self.falls(bob, 0.5)
        bob.click("[data-keep='hero:Initiative']")
        bob.click("#rollcards .rc-offers button")
        self.shows(bob, "Initiative, with Bardic Inspiration", "#rollcards")
        self.came(lambda: len(self.story("initiative")), 2)
        first, second = [e["payload"]["total"] for e in self.story("initiative")]
        self.assertGreater(second, first)

    def test_haggling_counts_what_lies_on_them(self):                                  # joins-11
        guide = {"id": "g", "key": "guidance", "name": "Guidance: Persuasion", "says": "", "from": {"name": "Ann", "hero": "ann"},
                 "time": {"rounds": 10}, "rules": [{"type": "roll_die", "dice": "1d4", "on": "Persuasion checks"}]}
        self.keep("characters", {**self.disk("characters", "kim"), "campaignId": "c", "conditions": ["Poisoned"], "effects": [guide, DIE]})
        page = self.open("shop")
        pack.shop(page)
        pack.haggle(page)
        self.shows(page, "+1d4, with disadvantage", ".haggle")
        self.falls(page, 0.3)
        page.click(".haggle button[data-way='persuasion']")
        self.until(page, "() => window.said.some((s) => s.includes('+2 Guidance: Persuasion'))")
        self.assertEqual(page.locator("#rollcards .rc-faces .face").count(), 2)
        pack.haggle(page)
        self.shows(page, "bristled", ".haggle")
        pack.shut(page)
        self.falls(page, 0.95)
        page.click("#rollcards button:has-text('Add 1d8')")
        pack.haggle(page)
        self.shows(page, "softened", ".haggle")
        self.shows(page, "% off for you", ".haggle")
        self.assertEqual([(e["payload"]["success"], e["payload"].get("again")) for e in self.story("haggle")], [(False, None), (True, True)])
        self.shows(page, "2 tries left today", ".haggle")                              # one try, told twice
        self.assertTrue(page.locator(".haggle button[data-way='persuasion']").is_enabled(), "and it was not lost")

    def test_the_dms_foe_saves_with_what_lies_on_it(self):                             # joins-11
        self.table()
        fight = self.disk("encounters", "current")
        fight["combatants"][4].update(concentrating="Hold Person", conSave=2, concentrationId="q",
                                      concentrationSaves={"on": "Hold Person", "due": [{"id": "d1", "dc": 10}]})
        self.keep("encounters", {**fight, "effects": {"c5": [BANE]}})
        dm = self.desk()
        self.falls(dm, 0.42)
        dm.locator(".combatant", has_text="Goblin 5").locator("button", has_text="Roll it").click()
        self.told(dm, "loses Hold Person: 9 against DC 10, with -2 Bane")


class Conditions(Table):
    def test_a_condition_of_an_effect_says_so(self):                                   # joins-8, rules-16
        self.table()
        self.give("bob", VENOM, hp={"current": 10, "max": 28, "temp": 0})
        bob = self.phone("bob", self.bob)
        self.overview(bob)
        self.shows(bob, "Poisoned, from Venom", FOLD)
        hub(bob)
        bob.click("[data-door='rest']")
        bob.click(".action-sheet button:text-is('Long rest')")
        self.came(lambda: self.disk("characters", "bob")["hp"]["current"], 28)
        self.assertEqual(bob.locator(".action-sheet").count(), 1, "there is nothing of his own to ask about")
        bob.click(".action-sheet button:text-is('Back')")
        self.overview(bob)
        self.assertEqual(self.has("bob"), ["Venom"])
        bob.click(f"{FOLD} summary")
        bob.click(f"{FOLD} button:has-text('Poisoned')")
        self.shows(bob, "Poisoned comes from Venom, given by the DM.", ".action-sheet")
        bob.click(".action-sheet button:text-is('Take off Venom')")
        self.came(lambda: self.has("bob"), [])
        self.until(bob, "(w) => document.querySelector(w).getAttribute('aria-pressed') === 'false'", f"{FOLD} button.chip:nth-of-type(11)")

    def test_and_on_the_dms_rows(self):                                                # joins-8
        self.table()
        self.give("bob", VENOM)
        self.keep("encounters", {**self.disk("encounters", "current"), "effects": {"c5": [VENOM]}})
        dm = self.desk()
        for who, cid in (("Bob", "c3"), ("Goblin 5", "c5")):
            line = dm.locator(".combatant", has_text=who)
            line.locator(f"button[data-keep='more:{cid}']").click()
            line.locator("button:text-is('Poisoned, from Venom')").click()
            dm.click(".action-sheet button:text-is('Take off Venom')")
            line.locator("button[aria-pressed='false']:text-is('Poisoned')").wait_for()
        self.came(lambda: (self.has("bob"), self.disk("encounters", "current")["effects"].get("c5") or []), ([], []))


class Phones(trades.Trading):
    def ask(self, who, do, **body):
        self.n = getattr(self, "n", 0) + 1
        return self.request("POST", "/api/trade", {"act": f"act-0000{self.n:04}", "do": do, **body}, token=who)

    def test_with_the_keyboard_alone(self):                                            # joins-9
        ann, bob = self.phone("ann"), self.phone("bob")
        pack.trades(ann)
        ann.focus(".trades button:text-is('Trade or give')")
        ann.keyboard.press("Enter")
        ann.wait_for_selector(".trade-form")
        ann.keyboard.press("b")
        ann.wait_for_selector(".trade-cols section:nth-of-type(2)")
        self.assertEqual(ann.evaluate(FOCUS), "With")
        ann.keyboard.press("Escape")
        self.assertEqual(ann.locator(".action-sheet").count(), 0)
        self.assertEqual(ann.evaluate(FOCUS), "Trade or give")

        ann.keyboard.press("Enter")
        ann.keyboard.press("b")
        ann.fill("[aria-label='GP from Ann Vell']", "1")
        ann.focus(".action-sheet button:text-is('Offer this gift')")
        ann.keyboard.press("Enter")
        ann.wait_for_selector(".trades .trade-card")
        ann.wait_for_timeout(500)
        self.assertEqual(ann.evaluate(FOCUS), "Trade or give")

        bob.focus(".trade-word button:text-is('Look')")
        bob.keyboard.press("Enter")
        bob.focus(".trade-one button:text-is('Yes, trade')")
        tid = bob.get_attribute(".trade-one [data-trade]", "data-trade")
        self.assertEqual(self.ask(self.seats["ann"], "change", trade=tid, rev=1, sides={"ann": {"items": [], "coins": {"cp": 1}}}).status, 200)
        self.shows(bob, "1 CP", ".trade-one")
        self.assertTrue(bob.evaluate("() => Boolean(document.activeElement.closest('.trade-one'))"))
        bob.keyboard.press("Escape")
        self.assertEqual(bob.locator(".action-sheet").count(), 0)
        self.assertNotEqual(bob.evaluate(FOCUS), "nowhere")

    def test_escape_shuts_a_sheet_that_lost_the_focus(self):                           # joins-9
        ann = self.phone("ann")
        pack.trades(ann)
        self.press(ann, "Trade or give")
        ann.evaluate("() => document.activeElement.blur()")
        ann.keyboard.press("Escape")
        self.assertEqual(ann.locator(".action-sheet").count(), 0)

    def test_a_changed_trade_waits_for_another_look(self):                             # joins-10
        bob, dm = self.phone("bob"), self.desk()
        tid = self.ask(self.seats["ann"], "offer", **{"from": "ann", "to": "bob", "give": {"coins": {"gp": 1}}}).body["id"]
        self.press(bob, "Look")
        yes = bob.locator(".trade-one button:text-is('Yes, trade')")
        yes.wait_for()
        self.assertTrue(yes.is_enabled())
        self.shows(dm, "Ann Vell gives: 1 GP", ".dm-trades")
        self.ask(self.seats["ann"], "change", trade=tid, rev=1, sides={"ann": {"items": [], "coins": {"cp": 1}}})
        self.shows(bob, "This trade was changed a moment ago. Look at both sides again.", ".trade-one")
        self.assertTrue(yes.is_disabled())
        self.press(bob, "I have seen it", ".trade-one")
        self.assertEqual(bob.locator("text=was changed a moment ago").count(), 0, "neither here nor in the pack")
        self.shows(dm, "Ann Vell gives: 1 CP", ".dm-trades")
        yes.click()
        self.came(lambda: self.disk("trades", tid)["state"], "waiting")
        # What a player changes themselves is no news to them, and the DM saw the first offer.
        self.shows(dm, "This trade was changed", ".dm-trades")
        self.assertTrue(dm.is_disabled(".dm-trades button:text-is('Approve')"))
        self.press(dm, "I have seen it", ".dm-trades")
        self.press(dm, "Approve", ".dm-trades")
        self.came(lambda: self.bag("bob")[1], 501)

    def test_a_thing_that_is_gone_can_be_taken_out(self):                              # gaps-5
        self.request("POST", "/api/table/trading", {"how": "free"}, token=self.dm)
        t = self.ask(self.seats["ann"], "offer", **{"from": "ann", "to": "bob", "give": {"items": [{"id": "arr", "qty": 5}, {"id": "anvil", "qty": 1}]},
                                                    "want": {"items": [{"id": "lamp", "qty": 1}]}}).body
        ann_now = self.disk("characters", "ann")
        self.keep("characters", {**ann_now, "inventory": [i for i in ann_now["inventory"] if i["id"] != "anvil"]})
        self.assertEqual(self.ask(self.seats["bob"], "yes", trade=t["id"], rev=t["rev"]).status, 409)
        for page, where in ((self.phone("bob"), ".trades"), (self.desk(), ".dm-trades"), (self.phone("ann"), ".trades")):
            if page.locator(".trade-word").count():
                self.press(page, "Later")
            mine = where == ".trades"
            if mine:
                pack.trades(page)
            self.press(page, "Change my side" if mine else "Change it", where)
            page.wait_for_selector(".trade-thing")
            go = page.locator(".action-sheet button:text-is('Change it')")
            gone = page.locator(".trade-thing", has_text="Travelling anvil")
            if page.locator(".trade-thing", has_text="Arrow").count():
                self.assertTrue(go.is_disabled())
                self.assertIn("Not there any more", gone.inner_text())
                gone.locator("input").uncheck()
            self.until(page, "() => ![...document.querySelectorAll('.action-sheet button')].find((b) => b.innerText === 'Change it').disabled")
            if page.locator(".trade-thing", has_text="Moonblade").count() and mine:
                go.click()
                self.came(lambda: [i["name"] for i in self.disk("trades", t["id"])["sides"][0]["items"]], ["Arrow"])

    def test_the_roll_cards_stand_above_a_notice(self):                                # joins-14
        self.keep("characters", {**self.disk("characters", "bob"), "effects": [DIE]})
        bob = self.phone("bob")
        bob.set_viewport_size({"width": 320, "height": 700})
        bob.click("#modes [data-place='hero']")
        bob.click("[data-keep='hero:Initiative']")
        bob.wait_for_selector("#rollcards button")
        self.ask(self.seats["ann"], "offer", **{"from": "ann", "to": "bob", "give": {"coins": {"gp": 1}}})
        bob.wait_for_selector(".trade-word")
        bob.wait_for_timeout(300)
        self.assertTrue(bob.evaluate("""() => { const b = document.querySelector('#rollcards button'); const r = b.getBoundingClientRect();
          return b.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)); }"""))
        self.press(bob, "Later")
        # Put off is not gone: a small number stays, and the rolls stand above it too.
        self.shows(bob, "1 waiting", ".card-up")
        self.assertLessEqual(bob.evaluate("() => document.querySelector('#rollcards').getBoundingClientRect().bottom - document.querySelector('.card-up').getBoundingClientRect().top"), 0)


class Desk(Screens):
    def test_loot_goes_where_the_table_is(self):                                       # gaps-6
        self.keep("characters", hero("ann", "Ann"))
        self.keep("campaigns", {**CAMPAIGN, "active": True})
        code = self.request("POST", "/api/table/open", {"name": "Dee"}).body
        self.request("POST", "/api/table/started", {"started": True}, token=code["token"])
        dm = self.open("dm-world", role="dm", token=code["token"])
        dm.get_by_role("tab", name="Treasure").click()
        dm.click("main button:text-is('Roll')")
        dm.click("main button:text-is('Put in the party chest')")
        self.told(dm, "into the party chest")
        self.assertEqual([p.name for p in (self.sandbox.data / "chests").glob("*.json")], ["party.json"])
        dm.goto(f"{self.base}/#dm-story")
        dm.wait_for_selector(".trade-chest strong")
        self.assertNotIn("empty", dm.inner_text(".trade-chest"))


class OwnDevice(Screens):
    def test_an_open_trade_can_be_called_off(self):                                    # gaps-10
        page = self.page(role="player", last="ann")
        page.add_init_script("localStorage.setItem('toonanvil.dataSource', 'local')")
        page.goto(f"{self.base}/#sheet")
        page.wait_for_selector("main button:visible")

        def side(hid, name, items, yes):
            return {"hero": hid, "name": name, "items": items, "coins": {}, "yes": yes, "worth": 0}
        t = {"id": "tr-x", "kind": "trade", "state": "open", "rev": 1, "by": "ann", "campaignId": "c", "startedAt": "2026-12-20T10:00:00Z", "log": [],
             "sides": [side("ann", "Ann Vell", [{"id": "arr", "name": "Arrow", "qty": 5}], True), side("bob", "Bob Tarn", [], False)]}
        page.evaluate("""async (rows) => { const { db } = await import('/core/db.js'); for (const [k, r] of rows) await db.put(k, r); }""",
                      [["campaigns", CAMPAIGN], ["characters", trades.ANN], ["characters", trades.BOB], ["trades", t]])
        page.reload()
        page.click("#modes [data-place='pack']")
        pack.trades(page)
        page.wait_for_selector(".trades .trade-card")
        self.assertEqual(page.locator(".trade-card button").all_inner_texts(), ["Call it off"])
        page.click(".trade-card button")
        self.until(page, "async () => (await (await import('/core/db.js')).db.get('trades', 'tr-x')).state === 'off'")
        self.assertEqual(json.loads(page.evaluate("""async () => { const { db } = await import('/core/db.js');
          return JSON.stringify((await db.get('characters', 'ann')).inventory.map((i) => i.qty)); }""")), [1, 20, 1])


if __name__ == "__main__":
    unittest.main()
