"""What a fight was worth, for the DM alone, and Heroic Inspiration from the DM's hand."""
from __future__ import annotations

import json
import unittest

import tests.test_checks_desk as desk
from tests._harness import without_chance
from tests.test_items import NODE, ask
from tests.test_checks_desk import setUpModule, tearDownModule  # noqa: F401

RUNNER = """
const r = await import(app + 'modes/dm/runner.js');
const foe = (name, hp, xp, more) => ({ id: name, kind: 'monster', side: 'enemy', name, hp, hpMax: 9, xp, ...more });
const pc = (id, more) => ({ id, kind: 'pc', side: 'ally', characterId: id, name: id, hp: 9, hpMax: 9, level: 3, ...more });
const of = (combatants, gone = []) => { Object.assign(r.state, { combatants, gone }); return r.fightXp(); };
"""
XP = "[data-xp]"
FOLD = "[data-keep='party:inspired']"


@unittest.skipUnless(NODE, "node is needed to ask the shipped modules")
class TheSum(unittest.TestCase):
    def test_the_beaten_are_shared_and_the_rest_is_said(self):
        got = ask(RUNNER + """
const out = [of([pc('ann')]),
  of([pc('ann'), pc('bob'), pc('cid'), foe('Ogre', 0, 450), foe('Rat', 0, 10)]),
  // Ann left and came back; the goblin was tidied away; one hurt foe got away, one is up; a hero of the foes and a friend are no foes.
  of([pc('ann'), pc('bob', { side: 'enemy' }), foe('Wolf', 9, 50), foe('Aid', 0, 99, { side: 'ally' })],
    [pc('ann'), foe('Goblin', 0, 51), foe('Thief', 4, 100)]),
  of([pc('ann'), foe('Seahorse', 0, 0), foe('Clay Man', 0, undefined, { kind: 'custom' })]), of([foe('Ogre', 0, 450)])];
r.reset();
r.addMonsters({ id: 'a', name: 'A', cr: 0, xp: 0, hp: 1 }); r.addMonsters({ id: 'b', name: 'B', cr: 2, hp: 1 }); r.addMonsters({ id: 'c', name: 'C', hp: 1 });
out.push(r.state.combatants.map((c) => c.xp), r.fightReport().unrated);
console.log(JSON.stringify(out));""")
        self.assertEqual(got, [
            None,
            {"earned": 460, "heroes": 3, "each": 153, "up": 0, "more": 0, "none": []},
            {"earned": 51, "heroes": 2, "each": 25, "up": 2, "more": 150, "none": []},
            {"earned": 0, "heroes": 1, "each": 0, "up": 0, "more": 0, "none": ["Clay Man"]},
            {"earned": 450, "heroes": 0, "each": None, "up": 0, "more": 0, "none": []},
            [0, 450, None], 1])


class ByChance(unittest.TestCase):
    def test_a_number_in_an_id_or_a_clock_is_not_the_number(self):
        made = {"id": "e-9906095489638672", "ts": "2026-12-30T10:38:13.867Z", "sessionId": "s-36b3867b9a86", "cursor": "3867" * 22, "at": 1798743628.3433867}
        self.assertNotIn("867", without_chance(json.dumps(made)))
        for said in ("3867", '{"earned": 7734, "id": "e-1", "each": 3867}', "e-3867", "s-3867", '{"at": 3867}', '{"xp": 1798743628.3433867}'):
            self.assertIn("3867", without_chance(said))


class AtTheTable(desk.Table):
    def test_the_dm_reads_the_xp_and_no_player_is_sent_it(self):
        def row(rid, kind, **more):
            return {"id": rid, "kind": kind, "side": "enemy" if kind != "pc" else "ally", "init": 9, "conditions": [], "ac": 12, "temp": 0, **more}
        self.keep("encounters", {"id": "current", "started": True, "round": 2, "turn": 0, "fightId": "f-xp", "gone": [], "combatants": [
            row("c1", "pc", name="Kim Ironhand", characterId="kim", hp=20, hpMax=28, level=3),
            row("c2", "pc", name="Ada Reed", characterId="ada", hp=20, hpMax=28, level=3),
            row("c3", "monster", name="Mud Ogre", hp=0, hpMax=59, xp=7734),
            row("c4", "custom", name="Clay Man", hp=3, hpMax=15)]})
        phone, page = self.opened("sheet", self.kim, "player"), self.opened("dm-stage", self.dm, "dm")
        page.wait_for_selector("[aria-label='Clay Man hit points'], .order")
        self.assertEqual(page.locator(XP).count(), 0, "one is still up")
        line = page.locator(".order .fighter, .order > *").filter(has_text="Clay Man").last
        line.locator("input[type=number]").first.fill("3")
        line.locator("button:text-is('Hit')").click()
        self.shows(page, "The foes are out: 7,734 XP, 3,867 for each of the 2 heroes.", XP)
        self.shows(page, "No XP is written for Clay Man, so that is not counted.", XP)
        self.press(page, "Clear")
        self.shows(page, "The last fight: 7,734 XP, 3,867 for each of the 2 heroes.", XP)
        self.came(lambda: [(e["payload"]["earned"], e["payload"]["heroes"]) for e in self.story("encounter_end")], [(7734, 2)])
        page.goto(f"{self.base}/#dm-story")
        self.shows(page, "at least 7,734 XP, 3,867 for each hero", "main")
        phone.goto(f"{self.base}/#chronicle")
        phone.click("[data-door='night']")
        self.shows(phone, "A fight well won", "main")
        for word in self.reached(phone):
            for told in ("7734", "3867", "7,734", "earned"):
                self.assertNotIn(told, word)
        self.assertEqual((page.crashed, phone.crashed), ([], []))

    def test_a_player_does_not_write_the_dms_line_of_it(self):
        self.seat("Ada", "ada")

        def say(token, kind, who, **said):
            return self.post("/api/events", {"type": kind, "characterId": who, "payload": said}, token=token).status
        for kind in ("inspiration_gained", "inspiration_spent"):
            with self.subTest(kind):
                self.assertEqual([say(self.kim, kind, "kim", by="dm"), say(self.kim, kind, "ada", by="dm"), say(self.kim, kind, "ada")], [403] * 3)
                self.assertEqual([say(self.kim, kind, "kim"), say(self.dm, kind, "ada", by="dm")], [200] * 2)
        self.assertEqual(len(self.story("inspiration_")), 4)

    def test_inspiration_is_given_and_taken_back_and_never_twice(self):
        page, phone = self.opened("dm-stage", self.dm, "dm"), self.opened("sheet", self.kim, "player")
        page.click(f"{FOLD} > summary")
        self.shows(page, "Heroic Inspiration: nobody", FOLD)
        self.press(page, "Give it to Kim Ironhand", FOLD)
        self.shows(phone, "Kim Ironhand: You have Heroic Inspiration")
        self.shows(phone, "Use it", ".h-inspired")
        self.shows(page, "Heroic Inspiration: Kim Ironhand", FOLD)
        self.shows(page, "can pass it on", FOLD)
        self.assertTrue(self.disk("characters", "kim")["inspiration"])
        self.press(page, "Take it back from Kim Ironhand", FOLD)
        self.shows(phone, "Gain it", ".h-inspired")
        self.shows(page, "Heroic Inspiration: nobody", FOLD)
        self.came(lambda: [(e["type"], e["characterId"], e["summary"]) for e in self.story("inspiration_")], [
            ("inspiration_gained", "kim", "Got Heroic Inspiration from the DM"),
            ("inspiration_spent", "kim", "The DM took Heroic Inspiration back")])
        # She has it already, and this screen has not heard: no second one, and no line.
        self.keep("characters", {**self.disk("characters", "ada"), "inspiration": True})
        self.press(page, "Give it to Ada Reed", FOLD)
        self.shows(page, "Ada Reed has it already, and can have only one")
        self.shows(page, "Heroic Inspiration: Ada Reed", FOLD)
        self.assertEqual(len(self.story("inspiration_")), 2)
        self.assertEqual((page.crashed, phone.crashed), ([], []))


if __name__ == "__main__":
    unittest.main()
