"""The Ready action: on the phone, in the DM's sight, and a spell that is held."""
from __future__ import annotations

import os
import unittest
from pathlib import Path

import tests.test_words as words
from tests.test_items import NODE, ask
from tests.test_v37_fight import FALLS, HIGH, Table

setUpModule, tearDownModule = words.setUpModule, words.tearDownModule

CORE = """const R = await import(app + 'core/ready.js'), C = await import(app + 'core/casting.js'), V = await import(app + 'core/derive.js'); const { compendia, dataFile } = await import(app + 'core/db.js');
  const say = (x) => console.log(JSON.stringify(x)); const rules = await compendia('classes', 'species', 'backgrounds', 'feats', 'equipment', 'spells'); await C.loadMaterials();
  const hero = { id: 'ada', name: 'Ada', ruleset: '2024', classes: [{ class: 'wizard', level: 3 }], abilities: { str: 8, dex: 14, con: 12, int: 16, wis: 12, cha: 10 }, hp: { current: 15, max: 15 }, inventory: [],
    spells: { known: ['fire-bolt'], prepared: ['magic-missile', 'hold-person'] } };
  const spell = (id) => rules.spells.find((s) => s.id === id); const fight = { started: true, fightId: 'f', round: 2 };
  const cast = (h, s, how) => C.castNow(h, V.derive(h, rules), s, how, { agreed: ['gear', 'material:missing:0'] });"""


@unittest.skipUnless(NODE, "needs node")
class Held(unittest.TestCase):
    def test_the_slot_goes_at_once_and_the_spell_with_it_when_it_goes_off(self):
        got = ask(CORE + """const mm = spell('magic-missile'); const ready = R.readyOf(fight, { when: '  when the  door opens ', what: 'casts Magic Missile' });
          const a = cast(hero, mm, { ready }); const b = cast(a.hero, mm, { held: true, level: 1 });
          say([a.ok, a.hero.slotState, a.hero.concentration, a.hero.readied.spell, R.readyWords(ready), b.ok, b.paid, b.hero.slotState, b.hero.concentration ?? null, b.hero.readied ?? null,
            R.readiedIn(a.hero, fight).lost, R.readiedIn({ ...a.hero, concentration: null }, fight).lost, R.readiedIn(a.hero, { ...fight, fightId: 'g' })])""")
        self.assertEqual(got[:5], [True, {"1": 1}, "Magic Missile", {"id": "magic-missile", "name": "Magic Missile", "level": 1}, "when the door opens: casts Magic Missile"])
        self.assertEqual(got[5:], [True, "held", {"1": 1}, None, None, False, True, None])

    def test_one_that_needs_concentration_goes_on_and_one_that_never_came_is_gone(self):
        got = ask(CORE + """const hp = spell('hold-person'); const a = cast(hero, hp, { ready: R.readyOf(fight, { when: 'x', what: 'y' }) });
          const b = cast(a.hero, hp, { held: true, level: 2 }); const over = R.readyOver(a.hero);
          say([b.ok, b.hero.concentration, b.hero.concentrationId !== a.hero.concentrationId, over.hero.concentration, over.hero.readied ?? null, over.events.length, over.hero.slotState])""")
        self.assertEqual(got, [True, "Hold Person", True, None, None, 1, {"2": 1}])


def shoot(page, name):
    if os.environ.get("PICTURES"):
        page.wait_for_timeout(400)
        page.screenshot(path=str(Path(os.environ["PICTURES"]) / f"{name}.png"))


class AtTheTable(Table):
    def heard(self, kind):
        res = self.request("GET", f"/api/events?type={kind}&limit=9", token=self.dm)
        lines = res.body if isinstance(res.body, list) else res.body.get("events", [])
        return [e["payload"] for e in lines if e.get("type") == kind]

    def test_the_fight_on_a_wide_screen_has_it_too(self):
        dm = self.desk()
        self.fight(dm, ("Ogre", 1))
        page = self.open("fight", token=self.kim)
        page.set_viewport_size({"width": 1200, "height": 900})
        page.reload()
        page.click("[data-keep='ready:ask']")
        page.fill("[data-keep='ready:when']", "the ogre steps in")
        page.click("[data-keep='ready:keep']")
        self.shows(page, "the ogre steps in", ".ready-row")
        self.assertEqual(page.crashed, [])

    def test_ready_then_the_hit_and_then_the_damage(self):
        dm = self.desk()
        self.fight(dm, ("Ogre", 1))
        phone = self.open("now", token=self.kim)
        phone.evaluate(FALLS, HIGH)
        phone.click("[data-keep='ready:ask']")
        phone.fill("[data-keep='ready:when']", "the ogre steps in")
        shoot(phone, "ready-form")
        phone.click("[data-keep='ready:keep']")
        self.shows(phone, "the ogre steps in", ".ready-row")
        self.assertEqual(self.heard("readied")[0]["when"], "the ogre steps in")
        self.shows(dm, "Kim Ironhand is ready", ".ready-call")
        shoot(dm, "ready-desk")
        dm.click("button[aria-label=\"Kim Ironhand's readied action happens\"]")
        phone.wait_for_selector("[data-keep='ready:now']")
        shoot(phone, "ready-now")
        phone.click("[data-keep='ready:now']")
        phone.wait_for_selector(".rc-damage")
        shoot(phone, "hit-card")
        self.came(lambda: [(p.get("waits"), "damage" in p, "parts" in p) for p in self.heard("attack")], [(True, False, False)])
        self.assertIsNone(self.disk("characters", "kim").get("readied"))
        # The DM has the roll and whom it hits, and nothing to land yet.
        self.shows(dm, "They roll the damage next", ".hit-call.is-waiting")
        self.shows(dm, "hits Ogre", ".hit-call")
        shoot(dm, "hit-waits")
        phone.fill(".rc-damage input", "7")
        phone.click(".rc-damage .act:has-text('That is the damage')")
        self.came(lambda: [p["damage"] for p in self.heard("attack_damage")], [7])
        self.shows(dm, "7 ", ".hit-call:not(.is-waiting)")
        dm.locator(".hit-call button[aria-label*='Ogre']").first.click()
        self.came(lambda: next(c["hp"] for c in self.shared()["combatants"] if c["name"] == "Ogre"), 61)
        self.assertEqual(dm.crashed + phone.crashed, [])

    def test_it_is_over_when_their_turn_comes_and_real_dice_count(self):
        dm = self.desk()
        self.fight(dm, ("Ogre", 1))
        phone = self.open("now", token=self.kim)
        phone.click("[data-keep='ready:ask']")
        phone.fill("[data-keep='ready:when']", "somebody runs")
        phone.select_option("[data-keep='ready:what']", "")
        phone.fill("[data-keep='ready:own']", "shut the gate")
        phone.click("[data-keep='ready:keep']")
        self.came(lambda: (self.disk("characters", "kim").get("readied") or {}).get("what"), "shut the gate")
        for _ in range(3):
            dm.locator("button:text-is('Next turn'), [data-keep='fight:next']").first.click()
            dm.wait_for_timeout(500)
        self.came(lambda: self.disk("characters", "kim").get("readied"), None)
        phone.wait_for_selector("[data-keep='ready:ask']")
        self.assertEqual(phone.crashed + dm.crashed, [])


if __name__ == "__main__":
    unittest.main()
