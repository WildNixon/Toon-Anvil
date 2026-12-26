"""How strong a spell is (app/homebrew/spell-power.js).

The spells here are made up. What is asked is what somebody who makes one relies
on: more dice are never weaker, what cannot be judged says so, the dice it
proposes do what it says, and it is quick. The weights are held to the tool that
fitted them, and the error on the spells it kept aside is worked out anew.
"""
from __future__ import annotations

import json
import subprocess
import unittest

from tests.test_items import NODE, ROOT, ask

LOAD = """
const p = await import(app + 'homebrew/spell-power.js');
const make = (level, how, more = {}) => ({ id: 'x', name: 'Tin Storm', level, castingTime: 'Action', range: '120 feet', duration: 'Instantaneous',
  concentration: false, text: 'Words of the table.', how, custom: true, ...more });
const dice = (d, type = 'force') => [{ dice: d, type }];
const ball = (d, more = {}) => ({ save: 'dex', half: true, damage: dice(d, 'fire'), area: { size: 20, shape: 'sphere' }, ...more });
"""


@unittest.skipUnless(NODE, "node is not here")
class ThePower(unittest.TestCase):
    def get(self, script):
        return ask(LOAD + "console.log(JSON.stringify(" + script + "));")

    def test_too_much_for_its_level_is_said_and_mended(self):
        got = self.get("p.spellPower(make(2, ball('8d6', { up: { damage: '1d6' } })))")
        self.assertEqual((got["judged"], got["verdict"], got["kind"]), (True, "over", "damage"))
        self.assertRegex(got["say"], r"^Plays like level \d( to \d)?\. You set it to 2\.$")
        self.assertGreater(got["low"], 2)
        self.assertRegex(got["change"]["say"], r"^For level 2, use \dd6( to \dd6)? instead of 8d6\.$")
        self.assertEqual({x["what"] for x in got["parts"]}, {"amount", "area"})
        for d in (got["change"]["from"], got["change"]["to"], got["change"]["best"]):
            self.assertEqual(self.get(f"p.spellPower(make(2, ball('{d}'))).verdict"), "level", d)

    def test_too_little_is_said_and_mended(self):
        got = self.get("p.spellPower(make(6, ball('2d6')))")
        self.assertEqual(got["verdict"], "under")
        self.assertEqual(self.get(f"p.spellPower(make(6, ball('{got['change']['best']}'))).verdict"), "level")

    def test_where_dice_do_not_do_it_something_else_is_named(self):
        got = self.get("p.spellPower(make(1, { attack: 'ranged', damage: dice('3d10'), rays: 8 }))")
        self.assertIsNone(got["change"]["from"])
        self.assertIn("fewer rays", got["change"]["say"])

    def test_more_is_never_weaker(self):
        rows = self.get("""[
          Array.from({ length: 60 }, (_, i) => p.spellPower(make(3, ball(`${i + 1}d6`))).middle),
          [5, 10, 20, 40, 60].map((size) => p.spellPower(make(3, ball('6d6', { area: { size, shape: 'sphere' } }))).middle),
          [1, 2, 3, 4, 6].map((targets) => p.spellPower(make(3, { save: 'wis', damage: dice('4d8'), targets })).middle),
          [1, 2, 3, 5].map((rays) => p.spellPower(make(3, { attack: 'ranged', damage: dice('2d6'), rays })).middle),
          [false, true].map((half) => p.spellPower(make(3, ball('6d6', { half }))).middle),
          ['Touch', '120 feet'].map((range) => p.spellPower(make(3, { attack: 'melee', damage: dice('6d6') }, { range })).middle),
          Array.from({ length: 12 }, (_, i) => p.spellPower(make(3, { healing: { dice: `${i + 1}d8` } })).middle)]""")
        for row in rows:
            self.assertEqual(row, sorted(row))
            self.assertLess(row[0], row[-1])

    def test_damage_that_comes_again_is_read_from_the_words(self):
        for words, again in (("A creature that ends its turn there takes it too.", True), ("As a Bonus Action on later turns you strike with it.", True),
                             ("The target repeats the save at the end of each of its turns, ending the spell on itself on a success.", False),
                             ("The light is blue.", False)):
            with self.subTest(words):
                got = self.get("p.spellPower(make(3, ball('4d6'), { duration: 'Concentration, up to 1 minute', concentration: true, text: %s }))" % json.dumps(words))
                self.assertEqual(any(x["what"] == "again" for x in got["parts"]), again)
        # What is over at once cannot come again.
        got = self.get("p.spellPower(make(3, ball('4d6'), { text: 'It burns each turn.' }))")
        self.assertNotIn("again", [x["what"] for x in got["parts"]])

    def test_what_cannot_be_judged_says_so(self):
        cases = {
            "words": "make(3, { words: true })", "not yet": "make(3, undefined)", "half typed": "make(3, { attack: 'ranged', damage: dice('8d') })",
            "a bonus": "make(1, { lays: { who: 'friend', rules: [{ type: 'ac_bonus', value: 2 }] } })",
            "a condition": "make(2, { save: 'wis', lays: { who: 'foe', rules: [{ type: 'condition', condition: 'Paralyzed' }] } })",
            "a summons": "make(4, { summons: 'a tin bear' })", "an hour": "make(5, ball('9d6'), { castingTime: '1 hour' })",
            "each hit": "make(1, { damage: dice('1d6') }, { text: 'You deal an extra 1d6 damage whenever you hit it.' })",
        }
        for name, spell in cases.items():
            with self.subTest(name):
                got = self.get(f"p.spellPower({spell})")
                self.assertEqual((got["judged"], got["verdict"], got["middle"], got["change"]), (False, "none", None, None))
                self.assertTrue(got["say"].startswith("Not judged. "), got["say"])

    def test_a_part_that_is_not_measured_never_makes_it_too_weak(self):
        got = self.get("""[make(6, { save: 'wis', damage: dice('2d6'), lays: { who: 'foe', rules: [{ type: 'condition', condition: 'Paralyzed' }] } }),
          make(6, { attack: 'ranged', damage: dice('2d6') }, { text: 'And 9d6 more at dawn.' }),
          make(6, { attack: 'ranged', damage: dice('2d6') }, { text: 'Each creature near it is hurt.' }),
          make(6, { damage: dice('2d6'), summons: 'a tin bear' })].map((s) => p.spellPower(s))""")
        for one in got:
            self.assertEqual((one["verdict"], one["atLeast"], one["change"]), ("part", True, None))
            self.assertTrue(one["say"].startswith("What can be measured plays like"), one["say"])
            self.assertTrue([c for c in one["cannot"] if c["more"]])
        # Two dice are not twelve of them.
        got = self.get("p.spellPower(make(6, { attack: 'ranged', damage: dice('12d6') }, { text: 'It takes 2d6.' }))")
        self.assertTrue(got["atLeast"])

    def test_a_cantrip_and_a_bigger_slot_are_judged_apart(self):
        grow = "{ attack: 'ranged', damage: dice('1d10'), grows: { dice: %s } }"
        usual, steep = "[[5, '2d10'], [11, '3d10'], [17, '4d10']]", "[[5, '5d10']]"
        got = self.get(f"[p.spellPower(make(0, {grow % usual})), p.spellPower(make(0, {grow % steep})), p.spellPower(make(0, {{ attack: 'ranged', damage: dice('1d10') }}))]")
        self.assertEqual([x["up"]["verdict"] for x in got], ["usual", "steep", "none"])
        self.assertEqual([x["verdict"] for x in got], ["level"] * 3)
        got = self.get("['1d6', '9d6'].map((damage) => p.spellPower(make(3, ball('6d6', { up: { damage } }))))")
        self.assertEqual([x["up"]["verdict"] for x in got], ["usual", "steep"])
        self.assertEqual(got[0]["say"], got[1]["say"])

    def test_the_numbers_of_the_file_say_the_same(self):
        got = self.get("""[p.spellPower(make(3, ball('6d6'))), p.spellPower(make(3, undefined), { kind: 'damage', damage: '6d6', damageType: 'fire',
          save: { ability: 'dex' }, halfOnSave: true, area: { size: 20, shape: 'sphere' } })].map((x) => [x.middle, x.say])""")
        self.assertEqual(got[0], got[1])

    def test_a_form_without_a_level_is_no_error(self):
        got = self.get("[p.spellPower(make(null, ball('6d6'))), p.spellPower(null), p.spellPower({}), p.spellPower(make(3, { damage: 'x', healing: 3, lays: 7 }))]")
        self.assertEqual([x["verdict"] for x in got], ["none"] * 4)
        self.assertRegex(got[0]["say"], r"^Plays like level \d( to \d)?\.$")

    def test_a_whole_list(self):
        got = self.get("""(() => { const list = [make(1, ball('14d6'), { name: 'A' }), make(8, ball('2d6'), { name: 'B' }), make(2, { words: true }, { name: 'C' }),
          make(3, undefined, { name: 'D' }), { id: 'n', name: 'E', sameAs: 'A' }, { id: 'b', _error: true }];
          const was = JSON.stringify(list);
          const out = p.spellPowers(list, (s) => (s.name === 'D' ? { kind: 'damage', damage: '1d4', attackRoll: 'ranged' } : null));
          return { same: was === JSON.stringify(list), say: out.say, rows: out.rows.length, groups: Object.fromEntries(Object.entries(out.groups).map(([k, v]) => [k, v.map((r) => r.spell.name)])),
            titles: p.GROUPS.map(([k]) => k), none: p.spellPowers([]).say }; })()""")
        self.assertTrue(got["same"], "it only looks")
        self.assertEqual(got["groups"], {"over": ["A"], "under": ["B", "D"], "part": [], "level": [], "none": ["C"]})
        self.assertEqual((got["rows"], sorted(got["titles"])), (4, sorted(got["groups"])))
        self.assertEqual(got["say"], "3 of 4 could be measured: 1 stronger than its level and 2 weaker than their level.")
        self.assertEqual(got["none"], "There is no spell to measure.")

    def test_it_is_quick_enough_for_every_key(self):
        ms = self.get("""(() => { const s = make(9, ball('2d6', { up: { damage: '1d6' } })); for (let i = 0; i < 300; i += 1) p.spellPower(s);
          const from = performance.now(); for (let i = 0; i < 300; i += 1) p.spellPower(s); return (performance.now() - from) / 300; })()""")
        self.assertLess(ms, 3)


@unittest.skipUnless(NODE, "node is not here")
class TheWeights(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run([NODE, str(ROOT / "tools/spell_power_fit.mjs"), "--json"], capture_output=True, text=True, encoding="utf-8", timeout=60)
        if out.returncode:
            raise AssertionError(out.stderr[-800:])
        cls.out = json.loads(out.stdout)

    def test_they_are_those_of_the_tool(self):
        self.assertEqual(ask("console.log(JSON.stringify((await import(app + 'homebrew/spell-power-numbers.js')).default));"), self.out["numbers"],
                         "run: node tools/spell_power_fit.mjs --write")

    def test_the_spells_it_kept_aside_are_told_well(self):
        report = self.out["report"]
        held = report["held"]
        self.assertGreaterEqual(held["n"], 20)
        self.assertLess(held["off"], report["guess"]["off"] / 2, "hardly better than always saying the same level")
        self.assertGreaterEqual(held["band"] / held["n"], 0.7, "the band is too narrow for how far off it is")
        self.assertIn(f"off by {held['off']} levels on average", self.out["numbers"]["say"])

    def test_every_weight_pulls_the_way_it_should(self):
        _, amount, foes, again, condition, near = self.out["numbers"]["weights"]["damage"]
        self.assertGreater(min(amount, foes, again, condition), 0)
        self.assertLess(near, 0)

    def test_the_files_are_kept_for_offline(self):
        shell = (ROOT / "app/sw.js").read_text(encoding="utf-8")
        for name in ("spell-power.js", "spell-power-numbers.js"):
            self.assertTrue(f"'./homebrew/{name}'," in shell, name)


if __name__ == "__main__":
    unittest.main()
