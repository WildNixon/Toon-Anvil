"""When the DM starts a fight, each phone is taken to one room with everything in it."""
from __future__ import annotations

import os
import unittest
from pathlib import Path

from tests.test_cards import CALL, CARD, AtTheTable, setUpModule, tearDownModule  # noqa: F401
from tests.test_evening import FIGHT, FOE

SHOTS = os.environ.get("SHOTS")
MOMENT = ".moment-fight"


class Room(AtTheTable):
    def picture(self, page, name):
        if SHOTS:
            page.wait_for_timeout(500)
            page.screenshot(path=str(Path(SHOTS) / f"{name}.png"))

    def phone(self, mode="now", token=None, size=(390, 844)):
        page = self.open(mode, token=token or self.kim)
        page.set_viewport_size({"width": size[0], "height": size[1]})
        page.wait_for_selector("#modes [data-place='now']")
        page.wait_for_timeout(400)
        if page.evaluate("async () => (await import('/core/session.js')).isOpen()"):      # with no table it asks for none
            self.knows_of_no_fight(page)
        return page

    def fight(self, who=("kim", "bo"), **more):
        names = {"kim": "Kim Ironhand", "bo": "Bo Reed"}
        pcs = [{"id": f"p{i}", "name": names[c], "side": "ally", "kind": "pc", "characterId": c, "ac": 15, "hp": 28, "hpMax": 28, "init": 18 - i, "conditions": []}
               for i, c in enumerate(who)]
        foes = [{**FOE, "id": f"g{n}", "name": f"Goblin {n}", "init": 9 - n, "conditions": ["Prone"] if n == 1 else []} for n in (1, 2, 3)]
        now = {**FIGHT, "fightId": "f-1", "combatants": [*pcs, {**FOE, "id": "o1", "name": "Ogre", "hp": 20, "hpMax": 59, "init": 15}, *foes], **more}
        now["combatants"] = sorted(now["combatants"], key=lambda c: -c["init"])
        res = self.request("PUT", "/api/encounters/current", now, token=self.dm)
        self.assertEqual(res.status, 200, res.body)

    def over(self, outcome="won", rounds=3):
        self.request("POST", "/api/events", {"type": "encounter_end", "fightId": "f-1", "payload": {"outcome": outcome, "rounds": rounds, "xp": 900}}, token=self.dm)
        res = self.request("DELETE", "/api/encounters/current", token=self.dm)
        self.assertIn(res.status, (200, 204), res.body)

    def in_room(self, page):
        self.until(page, "() => location.hash === '#fight' && document.querySelector('.room-order')")

    def place(self, page):
        return page.locator("#modes [data-place='now']").inner_text()


class TheStart(Room):
    def test_the_phone_is_taken_there_and_brought_back(self):
        page = self.phone("pack")
        self.assertEqual(self.place(page), "Now")
        self.fight()
        page.wait_for_selector(MOMENT)
        said = page.locator(MOMENT).inner_text()
        for words in ("A fight begins!", "Ogre", "Goblin \u00d73", "You go first!"):
            self.assertIn(words, said)
        self.in_room(page)
        self.picture(page, "room-moment")
        self.assertEqual(self.place(page), "Fight")
        self.assertEqual(page.locator("#modes [aria-current='true']").inner_text(), "Fight")
        self.until(page, "() => !document.querySelector('.moment-fight')")
        self.picture(page, "room-turn")
        self.over()
        self.shows(page, "The fight is won!", "main")
        self.shows(page, "It took 3 rounds.", "main")
        self.assertNotIn("900", page.locator("main").inner_text())
        self.picture(page, "room-won")
        self.assertEqual(self.place(page), "Now")
        self.press(page, "Back to the pack", "main")
        self.until(page, "() => location.hash === '#pack'")

    def test_nobody_is_torn_from_what_they_write(self):
        page = self.phone("table")
        page.click("[data-door='notes']")
        page.click("[data-words] button:has-text('Write a word')")
        page.get_by_label("What you say").fill("The baker lied")
        self.fight()
        page.wait_for_selector(MOMENT)
        self.picture(page, "room-asking")
        self.assertIn("#table", page.url)
        self.assertEqual(page.get_by_label("What you say").input_value(), "The baker lied")
        page.keyboard.press("Escape")
        self.press(page, "Not now", MOMENT)
        self.shows(page, "The fight is on.", CARD)
        self.press(page, "To the fight", CARD)
        self.in_room(page)

    def test_who_comes_later_gets_a_card_and_no_fanfare(self):
        self.fight(round=4)
        page = self.phone("pack")
        self.shows(page, "The fight is on.", CARD)
        self.assertEqual(page.locator(MOMENT).count(), 0)
        self.press(page, "To the fight", CARD)
        self.in_room(page)
        page.reload()
        self.in_room(page)
        self.assertEqual(page.locator(MOMENT).count(), 0)

    def test_the_next_blow_is_no_new_fight(self):
        page = self.phone("pack")
        self.fight()
        self.in_room(page)
        page.click("#modes [data-place='hero']")
        self.until(page, "() => !document.querySelector('.moment-fight')")
        self.fight(turn=1)
        page.wait_for_timeout(700)
        self.assertEqual(page.locator(MOMENT).count(), 0)
        self.assertIn("#sheet", page.url)

    def test_who_is_not_in_it_may_watch(self):
        page = self.phone("table", token=self.bo)
        self.fight(who=("kim",))
        self.assertIn("Watch the fight", page.locator(MOMENT).inner_text())
        self.assertIn("#table", page.url)
        self.press(page, "Watch the fight", MOMENT)
        self.in_room(page)
        self.shows(page, "You are watching this one.", "main")


class InTheRoom(Room):
    def test_it_is_all_there(self):
        page = self.phone("now")
        self.fight()
        self.in_room(page)
        self.until(page, "() => !document.querySelector('.moment-fight')")
        main = page.locator("main")
        for words in ("Round 1", "Your turn!", "End turn", "Unarmed Strike"):
            self.assertIn(words, main.inner_text())
        # Whoever is up stands first, and no foe's number is told.
        names = page.locator(".room-order .order-one").all_text_contents()
        self.assertEqual(names, ["Kim Ironhand", "Bo Reed", "Ogre", "Goblin 1", "Goblin 2"])
        self.assertEqual(page.locator(".scene .room-one").count(), 6, "the faces are the next five, and everybody stands in the scene")
        self.assertIn("Bloodied", page.locator(".room-one.is-foe").first.get_attribute("aria-label"))
        self.assertNotIn("59", main.inner_text() + " ".join(page.locator(".room-one").evaluate_all("(all) => all.map((e) => e.ariaLabel)")))
        # In sight without a scroll, on the smallest phone: the turn, the hit points, a command, More and End turn.
        page.set_viewport_size({"width": 360, "height": 640})
        for what in (".room-order", "#ribbon .rb-hp", ".f-cmd:has-text('Unarmed Strike')", ".f-cmd:has-text('More')", ".end-turn"):
            box = page.locator(what).first.bounding_box()
            self.assertLessEqual(box["y"] + box["height"], 640, what)
        self.assertEqual(page.evaluate("() => document.documentElement.scrollHeight"), 640)
        # Ready, then roll: the first press says what it would do and rolls nothing.
        page.click(".f-cmd:has-text('Unarmed Strike')")
        self.shows(page, "bludgeoning", ".f-say")
        self.assertEqual(page.locator("#rollcards .rollcard").count(), 0)
        page.wait_for_timeout(300)             # a second tap at once is a slip of the thumb
        page.click("[data-keep='ready:go']")
        self.shows(page, "Unarmed Strike", "#rollcards")
        if page.locator("#rollcards [data-asks]").count():      # all but a natural 1: the card waits for the damage
            page.click("#rollcards button:text-is('Roll the damage')")
        page.click(".f-tabs .tab:has-text('Checks')")
        self.assertTrue(page.locator(".room .skill:has-text('Stealth')").first.is_visible())
        self.assertFalse(page.locator(".f-cmd").first.is_visible())
        self.picture(page, "room-checks")
        page.click(".f-tabs .tab:has-text('Act')")
        page.click(".room-one:has-text('Goblin 1')")
        self.shows(page, "Prone", ".room-closer")
        page.click("#ribbon .rb-hp")
        page.wait_for_selector("#rb-hp", state="visible")
        self.assertEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)

    def test_between_turns_a_reaction_and_a_save(self):
        page = self.phone("now")
        self.fight(turn=1)
        self.in_room(page)
        self.assertIn("Bo Reed is up", page.locator(".f-top").inner_text())
        self.assertEqual(page.locator(".room .end-turn").count(), 0)
        self.assertTrue(page.locator(".room button:has-text('Reaction!')").is_visible())
        self.fight(turn=5)
        self.shows(page, "You are next", ".f-top")
        self.assertEqual(page.locator(".room-order .order-one").all_text_contents()[:2], ["Goblin 3", "Kim Ironhand"])
        self.fight(turn=5, call=CALL)
        page.wait_for_selector(".room .save-ask")
        self.until(page, "() => !document.querySelector('.moment-fight')")
        self.until(page, "() => !document.querySelector('.card-up')")
        self.picture(page, "room-save")

    def test_the_order_shows_the_heroes_as_they_are(self):
        """A hit on a hero does not send the fight again: their hit points are in the hero, not in the fight."""
        kim, bo = self.phone("now"), self.phone("now", token=self.bo)
        self.fight()
        for page in (kim, bo):
            self.in_room(page)
        full = self.disk("characters", "kim")
        for hp, down in ((9, 0), (0, 1), (5, 0)):
            now = {**full, "hp": {**full["hp"], "current": hp}, "conditions": ["Prone"] if hp == 9 else []}
            self.assertEqual(self.put("/api/characters/kim?changed=hp,conditions", now, token=self.dm).status, 200)
            for page in (kim, bo):
                self.shows(page, f"{hp}/28", "[data-keep='room:p0']")
                self.assertEqual(page.locator(".room-one.is-down").count(), down)
                self.assertEqual(page.locator("[data-keep='room:p0'] .room-conds").count(), int(hp == 9))
        bo.click("[data-keep='room:p0']")
        self.shows(bo, "5/28 hit points", ".room-closer")
        self.assertEqual(self.disk("encounters", "current")["combatants"][0]["hp"], 28, "the fight itself still says what it said")

    def test_down_puts_the_death_saves_first(self):
        hero = self.disk("characters", "kim")
        self.keep("characters", {**hero, "hp": {**hero["hp"], "current": 0}})
        page = self.phone("now")
        self.fight(turn=2)
        self.in_room(page)
        page.wait_for_selector(".room-dying")
        self.until(page, "() => !document.querySelector('.moment-fight')")
        self.assertEqual(page.locator(".f-cmd").count(), 0, "at nothing left there is one thing to do")
        box = page.locator(".room-dying").bounding_box()
        self.assertLessEqual(box["y"] + box["height"], 844)
        self.picture(page, "room-down")

    def test_a_caster_finds_spells_slots_and_a_potion(self):
        hero = self.disk("characters", "kim")
        self.keep("characters", {**hero, "classes": [{"class": "wizard", "level": 5}], "spells": {"known": ["fire-bolt"], "prepared": ["magic-missile", "shield", "fireball"], "slotsUsed": {}},
                                 "inventory": [{"id": "i1", "name": "Potion of Healing", "qty": 2}]})
        page = self.phone("now")
        self.fight()
        self.in_room(page)
        self.until(page, "() => !document.querySelector('.moment-fight')")
        self.shows(page, "Fireball", ".room .f-act")
        self.picture(page, "room-caster")
        page.click(".f-tabs .tab:has-text('Powers')")
        self.shows(page, "What you can spend", ".room")
        page.click(".f-tabs .tab:has-text('Items')")
        self.shows(page, "Potion of Healing", ".room")
        self.picture(page, "room-items")
        self.assertEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)

    def test_the_table_s_rules_and_the_dm_s_new_spell_are_here_too(self):
        self.keep("campaigns", {"id": "c", "name": "The Salt Road", "active": True, "day": 1, "tableRules": {"v": 1, "seen": 2, "set": {"dying": {"settings": {"keep": "long"}}}, "own": []}})
        hero = self.disk("characters", "kim")
        self.keep("characters", {**hero, "campaignId": "c", "classes": [{"class": "wizard", "level": 5}], "spells": {"known": [], "prepared": ["tin-lance"], "slotsUsed": {}},
                                 "deathSaves": {"successes": 0, "failures": 2, "keep": "long"}})
        lance = {"id": "tin-lance", "name": "Tin Lance", "level": 1, "school": "Evocation", "classes": ["wizard"], "text": "Tin.", "castingTime": "Action", "range": "60 feet", "custom": True}
        self.keep("custom-spells", {**lance, "dmOnly": True})
        page = self.phone("now")
        self.fight()
        self.in_room(page)
        self.until(page, "() => !document.querySelector('.moment-fight')")
        page.click("[data-keep='room:p0']")
        self.shows(page, "2 failed death saves still count, until a long rest.", ".action-sheet")
        page.keyboard.press("Escape")
        self.assertNotIn("Tin Lance", page.locator("main").inner_text())
        self.assertEqual(self.put("/api/custom-spells/tin-lance", lance, token=self.dm).status, 200)
        self.shows(page, "Tin Lance", ".room .f-act")
        self.assertEqual(page.crashed, [])

    def test_house_rules_and_the_rests_that_are_left(self):
        self.keep("campaigns", {"id": "c", "name": "The Salt Road", "active": True, "day": 1, "tableRules": {"v": 1, "seen": 2, "set": {"rests": {"settings": {"shortRests": 1}}}, "own": []}})
        self.keep("characters", {**self.disk("characters", "kim"), "campaignId": "c"})
        self.post("/api/events", [{"id": "r1", "ts": "2026-03-01T12:00:00Z", "type": "rest_short", "cat": "rest", "v": 2, "characterId": "kim", "campaignId": "c", "payload": {}}], token=self.kim)
        page = self.phone("now")
        self.fight()
        self.in_room(page)
        self.until(page, "() => !document.querySelector('.moment-fight')")
        page.click("[data-keep='room:p0']")
        page.click(".action-sheet .house-rules:has-text('House rules at this table (1)')")
        self.until(page, "() => [...document.querySelectorAll('.action-sheet, dialog')].some((e) => e.innerText.includes('House rules at this table') && !e.querySelector('.house-rules'))")
        page.keyboard.press("Escape")
        page.keyboard.press("Escape")
        self.assertEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        self.over()
        self.shows(page, "The table allows 1 short rest a day. You have taken it.", ".room")
        self.assertTrue(page.locator(".room button:text-is('Short rest')").is_disabled())
        self.assertEqual(page.locator(".room button:text-is('Long rest')").count(), 0)

    def test_who_has_no_hero_watches_and_plays_nobody_else_s(self):
        cy = self.seat("Cy")
        self.keep("characters", {**self.disk("characters", "kim"), "inspiration": True})
        page = self.phone("table", token=cy, size=(1366, 768))
        page.evaluate("async () => { const { getState, setState } = await import('/core/store.js'); setState({ character: getState().characters.find((c) => c.id === 'kim'), characterId: 'kim' }); }")
        self.fight()
        self.press(page, "Watch the fight", MOMENT)
        self.in_room(page)
        self.shows(page, "You are watching this one.", "main")
        self.shows(page, "Everyone in the fight", "main")
        for what in (".room-do", ".room-you", ".room-dying"):
            self.assertEqual(page.locator(what).count(), 0, what)
        self.over()
        self.shows(page, "The fight is won!", "main")
        self.assertNotIn("You have", page.inner_text("main"))
        self.assertEqual(page.locator(".room button:text-is('Short rest')").count(), 0)

    def test_a_laptop_has_it_side_by_side(self):
        page = self.phone("now", size=(1366, 768))
        self.fight()
        self.in_room(page)
        self.until(page, "() => !document.querySelector('.moment-fight')")
        for what in (".act-bar", ".room .skill >> nth=0", ".room-you", ".room-side .combatant >> nth=0"):
            self.assertTrue(page.locator(what).first.is_visible(), what)
        self.assertEqual(page.evaluate("() => document.documentElement.scrollWidth - innerWidth"), 0)
        self.picture(page, "room-wide")


if __name__ == "__main__":
    unittest.main()
