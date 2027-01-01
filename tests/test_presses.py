"""The rules the DM presses for somebody in the fight, and the ticks on one
attack: cover, surprise, grabbing and shoving, knocked out, luck on loan, armor
against one kind, taking 10. A tilt counts once and is gone, a cover is one
effect and never two, and what a secret rule does is read by no seat.
"""
from __future__ import annotations

import re
import unittest

from tests._harness import table  # noqa: F401  (puts tools/ on the path)
from tests.doors import hero_page
from tests.test_items import NODE, ask
from tests.test_v37_fight import Table, setUpModule, shoot, tearDownModule  # noqa: F401  (the browser is lent)
from tools import giving

CORE = """const F = await import(app + 'core/fight.js'); const T = await import(app + 'core/tablerules.js'); const book = await read('table-rules.json'); const say = (x) => console.log(JSON.stringify(x));
  const lay = (set) => T.joinRules(book, { v: 1, seen: T.RULES_VERSION, set, own: [] }); const bow = { ranged: true, weapon: true, types: ['piercing'], pb: 3 }; const club = { ranged: false, weapon: true, types: ['bludgeoning'], pb: 3 };
  const short = (t) => t && [t.advantage, t.disadvantage, t.plus, t.ids];"""


@unittest.skipUnless(NODE, "needs node")
class TheTicks(unittest.TestCase):
    def test_a_rule_that_is_off_has_no_tick_and_one_left_ticked_does_nothing(self):
        got = ask(CORE + """const off = lay(Object.fromEntries(book.rules.map((r) => [r.id, { on: false }]))); const all = new Set(['into-melee', 'called-shots', 'aim-first', 'unseen', 'hidden', 'underwater']);
          say([F.ticksFor(off, [bow, club]), F.tickedOn(off, bow, all), F.ticksFor(null, [bow]), F.tickNames(['unseen', '<b>', 5]), F.tickNames('unseen')])""")
        self.assertEqual(got, [[], None, [], ["I cannot see it"], []])

    def test_what_each_does_to_which_attack(self):
        got = ask(CORE + """const r = lay({ 'into-melee': { on: true }, 'called-shots': { on: true, settings: { costs: 'dis' } }, 'aim-first': { on: true }, light: { on: true }, underwater: { on: true } });
          const on = (a, ...ids) => short(F.tickedOn(r, a, new Set(ids)));
          say([on(bow, 'into-melee'), on(club, 'into-melee'), on(club, 'called-shots'), on(bow, 'aim-first'), on({ ...bow, weapon: false }, 'aim-first'), on({ ...bow, pb: null }, 'aim-first'),
            on(bow, 'unseen', 'hidden'), on(club, 'underwater'), on({ ...club, swims: true }, 'underwater'), on({ ...club, types: ['piercing'] }, 'underwater'), on({ ...bow, swims: true }, 'underwater'), on(bow, 'into-melee', 'aim-first')])""")
        self.assertEqual(got, [[False, False, -2, ["into-melee"]], None, [False, True, 0, ["called-shots"]], [False, False, -3, ["aim-first"]], None, None,
                               [True, True, 0, ["unseen", "hidden"]], [False, True, 0, ["underwater"]], None, None, [False, True, 0, ["underwater"]], [False, False, -5, ["into-melee", "aim-first"]]])

    def test_the_door_takes_a_bonus_to_some_saves_alone(self):
        rule = {"type": "save_bonus", "value": 2, "abilities": ["dex"]}
        self.assertEqual(giving.own_effect({"name": "Cover", "rules": [rule], "group": "half-cover", "amount": 2}),
                         {"key": "own:cover", "name": "Cover", "says": "", "rules": [rule], "amount": 2, "group": "half-cover"})
        self.assertNotIn("group", giving.own_effect({"name": "Cover", "group": "anything"}))
        for bad in ([], ["luck"], "dex", [["dex"]], [None], ["dex"] * 7, {"dex": 1}):
            with self.subTest(bad), self.assertRaises(giving.Refused):
                giving.own_effect({"name": "Cover", "rules": [{**rule, "abilities": bad}]})


class AtTheTable(Table):
    def lay(self, *on, **more):
        rules = {**{i: {"on": True} for i in on}, **more}
        got = self.put("/api/campaigns/c", {**self.disk("campaigns", "c"), "tableRules": {"v": 1, "seen": 8, "set": rules, "own": []}}, token=self.dm)
        self.assertEqual(got.status // 100, 2, got.raw)

    def on(self, hero="kim"):
        return [(e["name"], e.get("amount")) for e in self.disk("characters", hero).get("effects", []) if not e.get("over")]

    def test_cover_is_one_effect_and_never_two(self):
        self.lay("cover")
        dm = self.desk()
        self.press(dm, "Everyone")
        pick = self.more(dm, "Kim Ironhand").locator("select[aria-label^='Cover of']")
        pick.select_option("half")
        self.came(self.on, [("Cover", 2)])
        # It is on the disk a moment before the page has its answer.
        self.came(lambda: dm.evaluate("async () => { const r = await import('/modes/dm/runner.js'); return r.nowOf(r.state.combatants.find((c) => c.characterId === 'kim')).ac; }"), 13)
        self.until(dm, "() => document.querySelector('select[aria-label^=\"Cover of Kim\"]')?.value === 'half'")
        shoot(dm, "press-cover")
        self.more(dm, "Kim Ironhand").locator("select[aria-label^='Cover of']").select_option("three")
        self.came(self.on, [("Cover", 5)])
        self.until(dm, "() => document.querySelector('select[aria-label^=\"Cover of Kim\"]')?.value === 'three'")
        self.more(dm, "Kim Ironhand").locator("select[aria-label^='Cover of']").select_option("")
        self.came(self.on, [])
        self.assertEqual(dm.crashed, [])

    def test_a_choice_made_while_the_last_is_saved_is_not_lost(self):
        """GitHub's slower computer found it: the second of two quick choices was dropped without a word."""
        self.lay("cover")
        dm = self.desk()
        self.press(dm, "Everyone")
        self.more(dm, "Kim Ironhand")
        dm.evaluate("""() => { const s = document.querySelector('select[aria-label^="Cover of Kim"]');
          for (const v of ['half', 'three', '', 'half']) { s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); } }""")
        self.came(self.on, [("Cover", 2)])
        dm.evaluate("""() => { const s = document.querySelector('select[aria-label^="Cover of Kim"]');
          for (const v of ['three', '']) { s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); } }""")
        self.came(self.on, [])
        self.until(dm, "() => document.querySelector('select[aria-label^=\"Cover of Kim\"]')?.value === ''")
        self.assertEqual(dm.crashed, [])

    def test_surprise_is_over_when_the_order_is_rolled(self):
        self.lay("surprise")
        dm = self.desk()
        self.press(dm, "Everyone")
        self.foe(dm, "Goblin Warrior")
        dm.click("button[aria-label^='Kim Ironhand is surprised']")
        self.came(self.on, [("Surprised", None)])
        dm.click("button[aria-label^='Goblin Warrior is surprised']")
        self.until(dm, "() => document.querySelector('button[aria-label^=\"Goblin Warrior is surprised\"]')?.getAttribute('aria-pressed') === 'true'")
        self.press(dm, "Roll initiative & start")
        self.came(self.on, [])
        self.came(lambda: [e for es in (self.shared().get("effects") or {}).values() for e in es if not e.get("over")], [])
        self.assertTrue(self.shared()["started"])
        self.assertEqual(dm.locator("button:text-is('Surprised')").count(), 0)

    def test_luck_is_lent_paid_back_and_gone(self):
        self.lay("luck-on-loan")
        dm = self.desk()
        self.press(dm, "Everyone")
        kinds = lambda: [r["mode"] for e in self.disk("characters", "kim").get("effects", []) if not e.get("over") for r in e["rules"]]  # noqa: E731
        for words, want in (("Luck on loan", ["advantage"]), ("The lucky roll is made", ["disadvantage"]), ("The bad roll is made", [])):
            row = self.more(dm, "Kim Ironhand")
            row.locator(f"button:text-is('{words}')").click()
            self.came(kinds, want)
        self.came(lambda: self.line(dm, "Kim Ironhand").locator("button:text-is('Luck on loan')").count(), 1)

    def test_a_foe_is_knocked_out_and_still_beaten(self):
        self.lay("knock-out")
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        dm.evaluate("""async () => { const r = await import('/modes/dm/runner.js'); const g = r.state.combatants.find((c) => c.kind !== 'pc'); await r.blow(g.id, -99, null, {}); }""")
        self.press(dm, "Next turn")
        dm.click("button[aria-label^='Goblin Warrior is knocked out']")
        foe = lambda: next(c for c in self.shared()["combatants"] if c["kind"] != "pc")  # noqa: E731
        self.came(lambda: (foe()["hp"], foe()["conditions"]), (1, ["Unconscious"]))
        got = dm.evaluate("async () => { const r = await import('/modes/dm/runner.js'); const x = r.fightXp(); return [JSON.stringify(x), r.state.combatants.find((c) => c.kind !== 'pc').spared]; }")
        self.assertTrue(got[1])
        self.assertIn("50", got[0], "the experience of a beaten goblin")
        # After a reload it is the same.
        dm.reload()
        dm.wait_for_selector(".combatant")
        self.assertTrue(dm.evaluate("async () => (await import('/modes/dm/runner.js')).state.combatants.find((c) => c.kind !== 'pc').spared"))

    def test_a_grapple_opens_the_save_filled_in(self):
        self.lay("grapple-shove")
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        row = self.more(dm, "Goblin Warrior")
        row.locator("button:text-is('Grapple')").click()
        dm.wait_for_selector("[data-keep^='call:repeats'], [data-call-form], .call-form")
        got = dm.evaluate("async () => (await import('/modes/dm/marks.js')).gripOf({ kind: 'monster' }, { abilities: { str: { score: 8 } }, pb: 2 })")
        self.assertEqual(got, 9)
        shoot(dm, "press-grapple")

    def test_armor_against_shots_counts_for_shots_alone_and_is_the_dms(self):
        self.lay("armor-against-one")
        dm = self.desk()
        self.press(dm, "Everyone")
        self.more(dm, "Kim Ironhand").locator("select[aria-label^='Armor of']").select_option("ranged:3")
        self.came(lambda: self.disk("rules-dm", "c").get("wards"), {"kim": {"kind": "ranged", "plus": 3}})
        got = dm.evaluate("async () => { const m = await import('/modes/dm/marks.js'); return ['melee', 'ranged', 'spell'].map((k) => m.wardAgainst({ characterId: 'kim' }, k)?.plus || 0); }")
        self.assertEqual(got, [0, 3, 0])
        self.assertNotIn(b"wards", self.get("/api/sync", token=self.kim).raw)

    def test_a_rule_that_is_off_shows_nothing(self):
        self.lay(**{i: {"on": False} for i in ("surprise", "cover", "grapple-shove", "luck-on-loan", "knock-out", "armor-against-one")})
        dm = self.desk()
        self.fight(dm, ("Goblin Warrior", 1))
        self.more(dm, "Kim Ironhand")
        self.assertEqual(dm.locator(".marks").count(), 0)

    def test_a_called_shot_costs_once_and_is_gone(self):
        self.lay("called-shots")
        phone = self.open("sheet", role="player", token=self.kim)
        hero_page(phone, "attacks")
        open_attack = lambda: phone.locator("button.f-row.attack").first.click() if phone.locator("button.f-row.attack").count() else None  # noqa: E731
        open_attack()
        phone.click(".extras-more > summary")
        box = "input[aria-label='Called shot']"
        phone.check(box)
        shoot(phone, "press-called")
        self.assertRegex(phone.inner_text(".sheet-act.f-main"), r" \+0$", "the button says what is rolled")
        phone.locator("button:text-matches('^(Roll|Attack)')").first.click()
        said = lambda: [e["payload"]["ticks"] for e in self.get("/api/events", token=self.dm).body if e.get("payload", {}).get("ticks")]  # noqa: E731
        self.came(said, [["called-shots"]])
        phone.wait_for_timeout(300)
        self.assertFalse(phone.evaluate(f"() => Boolean(document.querySelector(\"{box}\")?.checked)"), "the next one costs nothing")

    def test_taking_10_and_20(self):
        self.lay("take-ten")
        dm = self.desk()
        fold = "[data-keep='party:check']"
        dm.click(f"{fold} > summary")
        dm.select_option(f"{fold} [data-keep='party:check:what']", "s:stealth")
        dm.fill(f"{fold} [data-keep='party:check:dc']", "15")
        dm.wait_for_selector(f"{fold} [data-take='kim']")
        words = dm.inner_text(f"{fold} [data-take='kim']")
        ten, twenty = (int(x) for x in re.findall(r"for (-?\d+)", words))
        self.assertEqual(twenty - ten, 10)
        self.assertIn("not enough" if ten < 15 else ", enough", words.split(". ")[0])
        dm.select_option(f"{fold} [data-keep='party:check:what']", "v:dex")
        self.until(dm, "() => !document.querySelector('[data-take]')")      # a save is never taken


if __name__ == "__main__":
    unittest.main()
