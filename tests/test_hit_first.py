"""The hit first, then the damage: two presses, on a phone and on the DM's screen."""
from __future__ import annotations

import os
import unittest
from pathlib import Path

import tests.test_words as words
from tests._harness import table
from tests.test_items import NODE, ask
from tests.test_link import hero
from tests.doors import hero_page
from tests.test_v37_fight import FALLS, HIGH, Table

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

CORE = """const T = await import(app + 'core/twostep.js'), F = await import(app + 'core/fight.js'), E = await import(app + 'core/engine.js'), L = await import(app + 'core/tablerules.js');
  const say = (x) => console.log(JSON.stringify(x)); const fight = { started: true, fightId: 'f', struck: [] }; const ts = new Date().toISOString();
  const die = (face) => ({ die: (s) => (s === 20 ? face : 3) }); const blow = (face) => E.resolveAttack({ name: 'Sword', attackBonus: 5, damage: '1d8', damageBonus: 3, damageTypes: ['slashing'] }, { rng: die(face) });
  const ev = (id, type, payload, who = 'h') => ({ id, type, ts, fightId: 'f', characterId: who, payload });"""


@unittest.skipUnless(NODE, "needs node")
class TwoSteps(unittest.TestCase):
    def test_the_damage_is_not_in_the_first_line(self):
        got = ask(CORE + """const a = blow(12), one = blow(1), crit = blow(20);
          say([T.holdBlow(a.events).map((x) => x.payload), T.holdBlow(one.events)[0].payload.waits ?? null, T.holdBlow(crit.events).map((x) => x.payload.damage ?? null),
            T.typedParts(a.damageParts, 9), T.hitFirst(null)])""")
        self.assertTrue(got[0][0]["waits"])
        self.assertEqual(got[0][0]["total"], 17)
        self.assertNotIn("damage", got[0][0])
        self.assertNotIn("parts", got[0][0])
        self.assertEqual(got[1:], [None, [None, None], [{"amount": 9, "type": "slashing"}], True])

    def test_the_dm_hears_the_roll_then_the_damage_or_the_miss(self):
        got = ask(CORE + """const a = blow(12); const first = ev('a', 'attack', T.holdBlow(a.events)[0].payload);
          const second = ev('b', 'attack_damage', T.blowPayload('Sword', 'a', 0, a.damageParts)); const missed = ev('c', 'attack_damage', T.blowPayload('Sword', 'a', 0, null));
          const show = (list) => F.openHits(list, fight).map((h) => [h.id, h.total, Boolean(h.waits), h.parts]);
          const ray = T.holdHits({ line: 'x', hits: [{ total: 15, nat: 9, crit: false, parts: [{ amount: 4, type: 'fire' }] }, { total: 8, nat: 2, crit: false, parts: [{ amount: 6, type: 'fire' }] }] });
          const cast = ev('s', 'spell_cast', { spell: 'Scorching Ray', hits: ray.hits });
          say([show([first]), show([first, second]), show([first, missed]), show([first, { ...second, characterId: 'other' }]), ray.line,
            show([cast, ev('d', 'attack_damage', T.blowPayload('Ray', 's', 1, [{ amount: 6, type: 'fire' }]))])])""")
        self.assertEqual(got[0], [["a", 17, True, []]])
        self.assertEqual(got[1], [["a", 17, False, [{"amount": 6, "type": "slashing"}]]])
        self.assertEqual(got[2], [])
        self.assertEqual(got[3], got[0], "somebody else's word does not count")
        self.assertEqual(got[4], "15 to hit, 8 to hit")
        self.assertEqual(got[5], [["s:0", 15, True, []], ["s:1", 8, False, [{"amount": 6, "type": "fire"}]]])


KIM_PALADIN = {**hero("kim", "Kim Ironhand"), "classes": [{"class": "paladin", "subclass": None, "level": 5}],
               "abilities": {"str": 16, "dex": 10, "con": 14, "int": 10, "wis": 10, "cha": 16}, "resourceState": {"Free Divine Smite": 0},
               "spells": {"known": [], "prepared": ["divine-smite"]},
               "inventory": [{"id": "s", "name": "Longsword", "kind": "weapon", "qty": 1, "damage": "1d8 Slashing", "properties": "", "category": "Martial Melee", "equipped": True}]}


class ThePhoneSaysIt(Table):
    """The DM's screen has the Armor Class and sends one word. A hit offers the smite."""

    def shot(self, page, name):
        if os.environ.get("PICTURES"):
            page.wait_for_timeout(400)
            page.screenshot(path=str(Path(os.environ["PICTURES"]) / f"{name}.png"))

    def swing(self, face, foes=(("Ogre", 1),)):
        self.keep("characters", KIM_PALADIN)
        dm = self.desk()
        self.fight(dm, *foes)
        phone = self.open("sheet", token=self.kim)
        phone.evaluate("() => { location.hash = '#now'; }")
        phone.wait_for_selector("[data-keep='ready:ask']")
        phone.evaluate(FALLS, face)
        phone.click(".f-cmd:has-text('Longsword')")
        phone.wait_for_timeout(350)
        phone.click("[data-keep='ready:go']")
        phone.wait_for_selector(".rc-damage", state="attached")
        return dm, phone

    def told(self):
        return [e["payload"] for e in self.story("hit_told")]

    def test_a_hit_is_told_and_the_smite_comes_after_it(self):
        dm, phone = self.swing(HIGH)
        phone.wait_for_selector(".rc-told.is-hit:text-is('Hit: Ogre')")
        self.assertFalse(phone.locator(".rc-damage button:text-is('It missed')").is_visible())
        self.shot(phone, "told-hit")
        self.shot(dm, "told-desk")
        self.assertEqual(self.disk("characters", "kim").get("slotState") or {}, {}, "nothing is spent before the hit")
        phone.click(".rc-damage button:text-is('Divine Smite')")
        self.shot(phone, "smite-slots")
        phone.click(".action-sheet button:has-text('Level 2 slot: 3d8')")
        self.shows(phone, "Divine Smite, 3d8 goes with it", ".rc-damage")
        self.assertEqual(self.disk("characters", "kim")["slotState"], {"2": 1})
        phone.click(".rc-damage button:text-is('Roll the damage')")
        self.shows(phone, "(Divine Smite)", "#rollcards")
        self.came(lambda: [[p["type"] for p in e["payload"]["parts"]] for e in self.story("attack_damage")], [["slashing", "radiant"]])
        self.shows(dm, "radiant", ".hit-call")
        self.assertNotIn("ac", self.told()[0])
        self.assertEqual((phone.crashed, dm.crashed), ([], []))

    def test_a_miss_is_told_and_the_dm_has_the_last_word(self):
        dm, phone = self.swing(0.1)                     # a 3: 9 to hit, and an ogre has 11
        phone.wait_for_selector(".rc-told.is-miss:text-is('Missed Ogre')")
        self.assertFalse(phone.locator(".rc-damage").is_visible())
        self.shot(phone, "told-miss")
        self.shows(dm, "Their phone says so", ".hit-call")
        dm.click(".hit-call button:text-is('Hits after all')")
        phone.wait_for_selector(".rc-told.is-hit")
        phone.click(".rc-damage button:text-is('Roll the damage')")
        dm.locator(".hit-call button:has-text('Ogre')").first.click()
        self.came(lambda: [c["hpMax"] - c["hp"] > 0 for c in self.shared()["combatants"] if c["kind"] != "pc"], [True])
        self.assertEqual([p["hit"] for p in self.told()], [False, True])

    def test_with_nobody_tapped_the_dm_says_whom(self):
        dm, phone = self.swing(HIGH, foes=(("Ogre", 1), ("Zombie", 1)))
        dm.click(".hit-call button[aria-label$='hits Zombie: tell them']")
        phone.wait_for_selector(".rc-told.is-hit:text-is('Hit: Zombie')")

    def lay(self, rule):
        self.keep("campaigns", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 2, "set": {"hit-first": rule}, "own": []}})

    def test_the_dm_may_keep_the_word(self):
        self.lay({"on": True, "settings": {"says": "dm"}})
        dm, phone = self.swing(HIGH)
        self.shows(dm, "Say if it hits", ".hit-call")
        dm.wait_for_timeout(1500)
        self.assertEqual(self.told(), [])
        dm.click(".hit-call button:text-is('It missed')")
        phone.wait_for_selector(".rc-told.is-miss:text-is('Missed Ogre')")
        self.assertEqual(self.disk("characters", "kim").get("slotState") or {}, {})

    def test_all_in_one_roll_still_has_the_box(self):
        self.lay({"on": False})
        self.keep("characters", KIM_PALADIN)
        phone = self.open("sheet", token=self.kim)
        hero_page(phone, "attacks")
        phone.click("main button[aria-label='Roll Longsword']")
        phone.locator(".action-sheet .extra", has_text="Divine Smite").locator("input").check()
        phone.evaluate(FALLS, HIGH)                     # a natural 1 would have no damage to show
        phone.click(".action-sheet .f-main")
        self.shows(phone, "(Divine Smite)", "#rollcards")

    def test_no_player_says_it(self):
        self.assertIsNotNone(table.refuse_readers([{"type": "hit_told", "characterId": "kim", "payload": {"of": "x", "hit": True}}], {"id": "p", "role": "player", "characterIds": ["kim"]}))


if __name__ == "__main__":
    unittest.main()
