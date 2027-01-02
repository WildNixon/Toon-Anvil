"""The rest of what the crew of testers found in the fight, and three older ones
on the sheet: a turn taken back twice, one condition from two sources, names
that were taken, a reaction that came back too soon, a double tap.

Run: python3 -m unittest tests.test_v37_crew_rest
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tests.test_v37_crew as crew
import tests.test_words as words
from tests._harness import serve, hp_box, hurt
from tests.test_link import hero
from tests.test_words import CAMPAIGN, Screens

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule
Fight, LOW = crew.Fight, crew.LOW
VENOM = {"id": "v", "key": "own:venom", "name": "Venom", "says": "", "from": {"name": "the DM", "dm": True}, "time": {},
         "rules": [{"type": "condition", "condition": "Poisoned"}]}
PHONE = {"width": 360, "height": 740}


class TheOrder(Fight):
    def names(self):
        return [c["name"] for c in self.shared()["combatants"]]

    def up(self, who):
        self.shows(self.dm_page, f"{who}'s turn", ".fight-now")

    def test_back_finds_who_was_up_however_the_order_changed(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        self.press(dm, "Next turn")
        self.more(dm, "Kim Ironhand").locator("button:text-is('Later')").click()
        self.came(self.names, ["Ann Ashdown", "Kim Ironhand", "Ogre"])
        self.press(dm, "Back")
        self.up("Kim Ironhand")
        self.came(lambda: self.shared()["round"], 1)

    def test_each_back_takes_one_turn_back_and_the_first_stays(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        self.effect("Ogre", "Restrained", "start of their next turn")
        for _ in range(3):
            self.press(dm, "Next turn")
        self.up("Kim Ironhand")
        self.came(lambda: self.shared()["timers"], [])
        self.press(dm, "Back")
        self.press(dm, "Back")
        self.up("Ann Ashdown")
        self.came(lambda: [t["name"] for t in self.shared()["timers"]], ["Restrained"])
        self.assertEqual(self.shared()["combatants"][2]["conditions"], ["Restrained"])
        self.press(dm, "Back")
        self.press(dm, "Back")                       # nobody was up before the first
        self.up("Kim Ironhand")
        self.came(lambda: (self.shared()["round"], self.shared()["turn"]), (1, 0))

    def test_those_who_come_later_have_names_of_their_own_and_the_dead_are_not_next(self):
        dm = self.dm_page
        self.fight(dm, ("Goblin Warrior", 2))
        self.foe(dm, "Goblin Warrior", 2)
        self.came(lambda: sorted(n for n in self.names() if "Goblin" in n), [f"Goblin Warrior {n}" for n in (1, 2, 3, 4)])
        self.press(dm, "Next turn")
        first, second = self.names()[2:4]
        row = self.more(dm, first)
        row.locator("input[type=number]").first.fill("99")
        row.locator("button:text-is('Hit')").first.click()
        self.came(lambda: next(c["hp"] for c in self.shared()["combatants"] if c["name"] == first), 0)
        self.shows(dm, f"Then {second}", ".fight-now")

    def test_what_was_rolled_stays_when_somebody_comes_in_before(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        self.press(dm, "Next turn")
        self.press(dm, "Next turn")
        self.line(dm, "Ogre").locator(".acts-list button.ghost").first.click()
        self.came(lambda: dm.locator(".swing").count(), 1)
        dm.evaluate("""async () => { const r = await import('/modes/dm/runner.js');
          r.addCustom({ name: 'Scout', initMod: 90 }); await r.publish(); }""")
        dm.evaluate("async () => (await import('/core/live.js')).wake('encounters')")
        self.sees(dm.locator(".combatant"), "Scout")
        self.assertEqual(dm.locator(".swing").count(), 1)


class OneConditionTwoSources(Fight):
    def test_by_hand_and_from_an_effect_are_two(self):
        self.keep("characters", {**self.disk("characters", "kim"), "effects": [VENOM]})
        dm = self.dm_page = self.desk()
        self.fight(dm, ("Ogre", 1))
        self.effect("Kim Ironhand", "Poisoned", "end of their next turn")
        self.came(lambda: self.on("kim"), ["Poisoned"])
        for _ in range(4):
            self.press(dm, "Next turn")
        self.shows(dm, "Poisoned ends on Kim Ironhand, who still has it from Venom", ".combatants, .fight-notes, main")
        self.came(lambda: self.on("kim"), [])
        self.came(lambda: len(self.story("condition_cleared")), 1)

    def test_a_condition_typed_in_small_letters_is_that_condition(self):
        self.fight(self.dm_page, ("Ogre", 1))
        row = self.more(self.dm_page, "Ogre")
        row.locator("[data-keep^='effect-name']").fill("stunned")
        row.locator("button:text-is('Add effect')").click()
        self.came(lambda: self.shared()["combatants"][2]["conditions"], ["Stunned"])

    def test_one_a_player_took_off_does_not_end_the_next(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        self.effect("Kim Ironhand", "Prone", "a minute (10 of their turns)")
        self.came(lambda: self.on("kim"), ["Prone"])
        self.sees(self.line(dm, "Kim Ironhand").locator(".c-effects"), "Prone")
        self.put("/api/characters/kim?changed=conditions", {"conditions": []}, token=self.kim)
        self.until(dm, "() => !document.querySelector('.c-effects')")
        self.press(dm, "Next turn")
        self.came(lambda: self.shared()["timers"], [])


class TheSave(Fight):
    def test_two_kinds_of_damage_are_resisted_apart_and_land_at_once(self):
        # Down already: two blows would be two failed death saves.
        self.keep("characters", {**self.disk("characters", "ann"), "hp": {"max": 28, "current": 0, "temp": 0}})
        dm = self.dm_page = self.desk()
        self.fight(dm, ("Vampire Spawn", 1))
        dm.evaluate(LOW)
        row = self.more(dm, "Vampire Spawn")
        row.locator("button:text-matches('^Bite')").first.click()
        self.shows(dm, "A save against Bite", ".call-form")
        dm.fill("[data-keep^='call:damage:']", "9")
        dm.fill("[data-keep^='call:damage1:']", "6")
        self.assertEqual(dm.input_value("[data-keep^='call:type1:']"), "necrotic")
        dm.click(".call-who button:text-is('Ann Ashdown, down')")
        dm.click(".call-form button:text-matches('^Ask')")
        self.shows(dm, "9 piercing and 6 necrotic", ".call-open")
        for who in ("Kim Ironhand", "Ann Ashdown"):
            dm.click(f".call-open li:has-text('{who}') button:text-is('Failed')")
        dm.click(crew.APPLY)
        self.came(lambda: self.hp("kim"), 13)
        self.came(lambda: (self.disk("characters", "ann").get("deathSaves") or {}).get("failures"), 1)
        # The Story is written after the sheets, so it is waited for: one blow each.
        self.came(lambda: sorted(e.get("characterId") for e in self.story("damage_taken")), ["ann", "kim"])
        out = dm.evaluate("""async () => { const f = await import('/core/fight.js'); const e = await import('/core/engine.js');
          const call = f.newCall({ ability: 'con', dc: 10, targets: ['a'], parts: [{ amount: 9, type: 'piercing' }, { amount: 7, type: 'necrotic' }] });
          f.decideCall(call, 'a', false); const all = f.savedParts(call, 'a'); f.decideCall(call, 'a', true); const half = f.savedParts(call, 'a');
          const res = e.applyDamage({ hp: 50, hpMax: 50, concentrating: 'Bless' }, -16, { parts: all, resistances: ['necrotic'] });
          return [all, half, f.callDamage(call, 'a'), res.hp, res.concentrationDc]; }""")
        self.assertEqual([[p["amount"] for p in part] for part in out[:2]] + out[2:], [[9, 7], [4, 3], 7, 38, 10])

    def test_who_left_is_not_asked_and_a_button_says_why_it_waits(self):
        dm = self.dm_page
        self.fight(dm, ("Adult Red Dragon", 1), ("Ogre", 1))
        self.press(dm, "Call for a save")
        self.press(dm, "Everyone", ".call-form")
        self.more(dm, "Ogre").locator("button[aria-label='Take Ogre out of the fight']").click()
        self.shows(dm, "Ask 3", ".call-form")
        dm.click(".call-form button:text-matches('^Ask')")
        self.more(dm, "Adult Red Dragon").locator("button[aria-label='Fire Breath: ask for the save']").click()
        self.told(dm, "Another save is open")


class Prepared(Fight):
    def test_quick_foes_can_be_prepared(self):
        self.keep("campaigns", CAMPAIGN)
        dm = self.dm_page = self.desk()
        dm.click(".quick-foes summary")
        dm.click(".quick-foes button:has-text('Brute')")
        self.press(dm, "Save as prepared")
        dm.fill(".action-sheet input", "The alley")
        self.press(dm, "OK", ".action-sheet")
        self.shows(dm, "1× Brute")
        self.press(dm, "Clear")
        self.came(lambda: dm.locator(".combatant").count(), 0)
        self.press(dm, "Deploy")
        self.sees(dm.locator(".combatant"), "Brute")


class ThePhone(Fight):
    def used(self, page):
        return page.locator(".react-bar button:text-is('Reaction used')").first.get_attribute("aria-pressed")

    def test_the_reaction_is_kept_until_their_turn_begins(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        self.press(dm, "Next turn")
        self.press(dm, "Next turn")
        # Before her phone opens: a turn of hers that begins after the press gives the reaction back.
        self.came(lambda: (self.shared()["round"], self.shared()["turn"]), (1, 2))
        ann = self.open("now", token=self.ann)
        ann.click(".react-bar button:text-is('Reaction used')")
        self.came(lambda: self.used(ann), "true")
        ann.reload()
        ann.wait_for_selector(".react-bar")
        self.assertEqual(self.used(ann), "true")
        # Her turn comes and goes while she reads the Chronicle.
        ann.evaluate("() => { location.hash = '#chronicle'; }")
        ann.wait_for_selector(".react-bar", state="detached")
        for _ in range(3):
            self.press(dm, "Next turn")
        self.came(lambda: (self.shared()["round"], self.shared()["turn"]), (2, 2))
        ann.evaluate("() => { location.hash = '#now'; }")
        ann.wait_for_selector(".react-bar")
        self.came(lambda: self.used(ann), "false")

    def test_they_react_reaches_the_phone_and_is_asked_once(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        ann = self.open("now", token=self.ann)
        ann.click(".react-bar button:text-is('Reaction!')")
        self.shows(dm, "Ann Ashdown calls a reaction", ".react-call")
        self.press(dm, "They react", ".react-call")
        self.shows(ann, "The DM has it as used", ".react-bar")
        self.came(lambda: len(self.shared().get("heard") or []), 1)
        dm.reload()
        self.sees(self.line(dm, "Ann Ashdown"), "reaction used")
        dm.wait_for_timeout(600)
        self.assertEqual(dm.locator(".react-call").count(), 0)
        self.assertNotIn("heard", self.get("/api/encounters/current", token=self.ann).body)

    def test_next_and_reaction_are_on_the_first_screen(self):
        dm = self.dm_page
        self.fight(dm, ("Ogre", 1))
        ann = self.open("now", token=self.ann)
        ann.set_viewport_size(PHONE)
        self.shows(ann, "You are next", ".f-top")
        for part in (".f-top .room-up", ".react-bar .react"):
            # Found and measured in one go: news of the table may draw it anew in between.
            low = ann.wait_for_function("(q) => document.querySelector(q)?.getBoundingClientRect().bottom", arg=part).json_value()
            self.assertLess(low, PHONE["height"], part)
        crew.fight.shoot(ann, "first-screen")

    def test_two_heroes_of_one_player_are_told_apart(self):
        self.keep("characters", hero("bo", "Bo Reed"))
        self.assertEqual(self.post("/api/table/claim", {"characterId": "bo"}, token=self.ann).status, 200)
        dm = self.dm_page = self.desk()
        self.fight(dm, ("Ogre", 1))                    # Kim, Ann, and then Bo and the ogre
        page = self.open("now", token=self.ann)
        bar = lambda who: page.locator(f".react-bar[aria-label='Reaction of {who}']")  # noqa: E731
        bar("Ann Ashdown").locator("button:text-is('Reaction used')").click()
        self.came(lambda: bar("Ann Ashdown").locator(".react").is_disabled(), True)
        self.assertFalse(bar("Bo Reed").locator(".react").is_disabled())
        self.ask(failed=())
        # A card at the foot may say it first. It goes once the screen has its own, and then each stands once.
        self.until(page, "() => document.querySelectorAll('main .save-ask').length === 2")
        self.until(page, "() => document.querySelectorAll('.save-ask').length === 2")
        self.assertEqual(sorted(page.locator(".save-ask h3").all_inner_texts()),
                         ["Ann Ashdown: Dexterity save", "Bo Reed: Dexterity save"])
        self.press(dm, "Drop it")
        # Ann reacts on her own turn. Bo's turn gives Bo's back, and not hers.
        self.press(dm, "Next turn")
        self.shows(page, "Reaction", ".left-bar")
        page.click(".left-bar button:text-is('Reaction')")
        while self.shared()["combatants"][self.shared()["turn"]]["name"] != "Bo Reed":
            at = self.shared()["turn"]
            self.press(dm, "Next turn")
            self.came(lambda: self.shared()["turn"] != at, True)
        self.came(lambda: page.locator(".react-bar .react").all_inner_texts(), ["Ann Ashdown: Reaction!"])
        self.assertTrue(bar("Ann Ashdown").locator(".react").is_disabled())
        # Ann is in hand, so what Bo has left is one press away, and all of it is there.
        self.press(page, "Play Bo Reed", ".frame-asks")
        page.wait_for_selector(".left-bar")
        self.assertEqual(page.locator(".left-bar button").evaluate_all("(all) => all.map((b) => b.ariaPressed)"), ["false"] * 4)


class OnTheSheet(Screens):
    def slow(self, page):
        page.route("**/api/characters/*", lambda r: (page.wait_for_timeout(300), r.continue_())
                   if r.request.method == "PUT" else r.fallback())

    def test_a_thumb_that_bounces_is_one_press(self):
        page = self.open("sheet")
        self.slow(page)
        was = self.disk("characters", "kim")["hp"]["current"]
        hp_box(page).fill("10")
        page.locator("#rb-hp button:text-is('Damage')").dblclick()
        page.wait_for_timeout(1500)
        self.assertEqual(self.disk("characters", "kim")["hp"]["current"], was - 10)
        page.locator("#rb-hp button:text-is('Damage')").click()          # a new press counts
        self.came(lambda: self.disk("characters", "kim")["hp"]["current"], was - 11)

    def test_a_death_save_tapped_twice_is_one(self):
        self.keep("characters", {**self.disk("characters", "kim"), "hp": {"current": 0, "max": 28, "temp": 0},
                                 "deathSaves": {"successes": 0, "failures": 0}})
        page = self.open("sheet")
        self.slow(page)
        page.locator("main button:text-is('Death save')").dblclick()
        self.came(lambda: len(self.story("death_save")) > 0, True)
        page.wait_for_timeout(900)
        self.assertEqual(len(self.story("death_save")), 1)

    def test_solo_combat_is_there_after_a_reload(self):
        page = self.open("combat")
        self.press(page, "New encounter")
        page.click("main button:has-text('Add Kim')")
        self.press(page, "Roll initiative & start")
        self.shows(page, "Round 1")
        page.reload()
        self.shows(page, "Round 1")
        # The one from last week is nobody's any more.
        page.evaluate("""() => { const k = 'toonanvil.encounter'; const x = JSON.parse(localStorage.getItem(k));
          localStorage.setItem(k, JSON.stringify({ ...x, at: x.at - 2 * 86400000 })); }""")
        page.reload()
        self.shows(page, "No encounter running")


class TheLog(unittest.TestCase):
    def test_a_rare_type_is_found_without_taking_every_line_apart(self):
        lines = [json.dumps({"id": f"e{n}", "type": "turn_done" if n % 500 == 0 else "roll",
                             "summary": 'said "turn_done"' if n == 7 else "x"}).encode() for n in range(2000)]
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "events.jsonl"
            log.write_bytes(b"\n".join(lines) + b"\n")
            taken, was = [], serve.parse_event
            with mock.patch.object(serve, "event_files", lambda: [log]), \
                    mock.patch.object(serve, "parse_event", lambda ln: (taken.append(ln), was(ln))[1]):
                for limit in (60, 0):
                    taken.clear()
                    out = serve.read_events(lambda ev: ev["type"] == "turn_done", limit, {"turn_done"})
                    self.assertEqual([e["id"] for e in out], ["e0", "e500", "e1000", "e1500"])
                    self.assertEqual(len(taken), 4)


if __name__ == "__main__":
    unittest.main()
