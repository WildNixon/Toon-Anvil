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
        self.assertRegex(got["change"]["say"], r"^To play like level 2 it would roll about \dd6( to \dd6)? instead of 8d6\.$")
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
                             ("The light is blue.", False), ("Take your action on any turn until the spell ends to strike with it.", True),
                             ("Creatures starting their turns beside it take the damage.", True), ("At the start of each of the target's turns it takes the damage.", True),
                             ("You can use your action to strike with it.", True), ("Every time it moves it takes the damage.", True),
                             ("The target takes the damage whenever it casts a spell.", True), ("On each of your turns you can take a Magic action to hurl one more.", True),
                             ("The target makes a save at the end of each of its turns. It takes 4d6 damage on a failed one.", True),
                             ("The mist can be cleared by a creature that takes a Bonus Action to do so.", False),
                             ("As a Bonus Action you can change the colour of the light.", False), ("You never have to say the word again.", False),
                             ("The tin moves 10 feet at the start of each of your turns.", False), ("It takes the damage and is slow until the start of your next turn.", False),
                             ("The target can use its action to put out the sparks, ending the damage.", False)):
            with self.subTest(words):
                got = self.get("p.spellPower(make(3, ball('4d6'), { duration: 'Concentration, up to 1 minute', concentration: true, text: %s }))" % json.dumps(words))
                self.assertEqual(any(x["what"] == "again" for x in got["parts"]), again)
        # What is over at once cannot come again.
        got = self.get("p.spellPower(make(3, ball('4d6'), { text: 'It burns each turn.' }))")
        self.assertNotIn("again", [x["what"] for x in got["parts"]])

    def test_a_spell_of_the_book_is_read_as_the_maker_reads_it(self):
        """core/spellwork.js says how a spell works, for the maker and for this measure alike."""
        got = ask(LOAD + """
          const spells = await read('compendium/spells.json'), { mechanics } = await read('spell-mechanics.json');
          const work = await import(app + 'core/spellwork.js');
          const of = (id) => spells.find((s) => s.id === id);
          const keys = ['attack', 'save', 'half', 'damage', 'addsMod', 'healing', 'up', 'grows'];
          const same = spells.filter((s) => mechanics[s.id]).map((s) => [s.name, p.traitsOf(s, mechanics[s.id]), work.howFrom(mechanics[s.id])]).filter(([, t]) => !t.none)
            .filter(([, t, how]) => keys.some((k) => JSON.stringify(t.how[k]) !== JSON.stringify(how[k]))).map(([name]) => name);
          console.log(JSON.stringify({ same, blast: p.spellPower(of('eldritch-blast'), mechanics['eldritch-blast']).verdict, ball: p.spellPower(of('fireball'), mechanics.fireball).judged,
            made: p.traitsOf(make(3, ball('6d6')), mechanics.fireball).how.damage[0].dice, words: p.spellPower(of('aid'), mechanics.aid).say }));""")
        self.assertEqual(got["same"], [])
        self.assertEqual((got["blast"], got["ball"], got["made"]), ("level", True, "6d6"))
        self.assertEqual(got["words"], "Not judged. There is no damage and no healing in it to measure.")

    def test_who_makes_it_may_say_whether_it_comes_again(self):
        got = self.get("""[true, false, undefined].map((again) => p.spellPower(make(8, ball('4d6', { again }), { duration: '1 minute', text: 'It glows.' })))""")
        self.assertEqual([any(x["what"] == "again" for x in g["parts"]) for g in got], [True, False, False])
        self.assertEqual([g["verdict"] for g in got], ["under", "under", "part"], "what was not found is no fact, so it is not called too weak")
        self.assertEqual([c["say"] for c in got[2]["cannot"]], ["Nothing was found in its words that brings the damage back on later turns, so it is counted once."])
        self.assertEqual(got[1]["cannot"], [])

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
    def test_strength_that_stands_only_in_the_words_is_seen(self):
        base = "make(5, { save: 'con', half: true, damage: dice('4d8', 'cold') }, { text: 'Tin falls on one creature. ' + %s })"
        for words, named in (("A creature that fails the save dies.", "dying"), ("It drops to 0 Hit Points.", "dying"), ("It has the Stunned condition until dawn.", "Stunned"),
                             ("The strands restrain it.", "Restrained"), ("The target is paralysed.", "Paralyzed"), ("It gains 3 levels of Exhaustion.", "Exhaustion"),
                             ("You also gain Resistance to all damage.", "Resistance"), ("You have Immunity to cold.", "Immunity"),
                             ("Your AC can't be lower than 19.", "AC"), ("It has Disadvantage on attack rolls.", "Disadvantage"), ("Its Speed is halved.", "Speed"),
                             ("You regain Hit Points equal to the damage dealt.", "healing"), ("You gain 10 Temporary Hit Points.", "temporary hit points"),
                             ("It is pushed 10 feet away.", "moving a creature"),
                             ("Every creature within 30 feet is hurt.", "several creatures"), ("All creatures within 30 feet are hurt.", "several creatures"),
                             ("All other creatures nearby are hurt.", "several creatures")):
            with self.subTest(words):
                got = self.get("p.spellPower(%s)" % (base % json.dumps(words)))
                self.assertEqual((got["verdict"], got["change"]), ("part", None))
                self.assertTrue([c for c in got["cannot"] if c["more"] and named in c["say"]], got["cannot"])
        for words in ("The tin is loud.", "The spell ends if the target dies.", "The spell ends early if you drop to 0 Hit Points.", "Roll the die.",
                      "A Large creature has Advantage on this save.", "It comes at great speed, with blinding light."):
            with self.subTest(words):
                self.assertEqual(self.get("p.spellPower(%s)" % (base % json.dumps(words)))["verdict"], "under")
        # What its numbers hold is not told a second time.
        got = self.get("""[make(6, { save: 'wis', damage: dice('2d6'), lays: { who: 'foe', rules: [{ type: 'condition', condition: 'Poisoned' }] } }, { text: 'It has the Poisoned condition.' }),
          make(9, { healing: { dice: '1d8' } }, { text: 'It regains Hit Points.' }), make(9, { tempHp: { dice: '1d8' } }, { text: 'It gains Temporary Hit Points.' })].map((s) => p.spellPower(s))""")
        self.assertEqual([x["verdict"] for x in got], ["under"] * 3)

    def test_dice_on_other_attacks_are_not_judged_in_more_wordings(self):
        for words in ("Your weapon attacks do an additional 1d8 damage.", "Each hit with it deals an additional 1d8 damage.", "Whenever you hit, it takes an additional 1d8 damage.",
                      "While it lasts, attacks you make deal 1d8 extra damage."):
            with self.subTest(words):
                self.assertFalse(self.get("p.spellPower(make(4, { damage: dice('1d8') }, { duration: '1 minute', text: %s }))" % json.dumps(words))["judged"])

    def test_healing_beside_the_damage_is_told(self):
        got = self.get("""[{ healing: { dice: '20d8' } }, { tempHp: { dice: '20d8' } }].map((more) => p.spellPower(make(3, { attack: 'melee', damage: dice('3d6'), ...more })))
          .concat(p.spellPower(make(8, { healing: { dice: '1d8' }, tempHp: { dice: '50' } })))""")
        self.assertEqual([(g["verdict"], g["change"]) for g in got], [("part", None)] * 3)
        for g, what in zip(got, ("healing", "temporary hit points", "temporary hit points")):
            self.assertIn({"say": f"The {what} in it {'is' if what == 'healing' else 'are'} not in this number.", "more": True}, g["cannot"])

    def test_several_conditions_are_all_named(self):
        got = self.get("p.spellPower(make(8, ball('6d6', { lays: { who: 'foe', rules: ['Blinded', 'Frightened', 'Poisoned'].map((condition) => ({ type: 'condition', condition })) } })))")
        self.assertIn("Blinded, Frightened and Poisoned", next(x["say"] for x in got["parts"] if x["what"] == "condition"))
        self.assertIn({"say": "Only one of its conditions is counted.", "more": True}, got["cannot"])
        self.assertEqual(got["verdict"], "part")

    def test_more_than_a_fight_holds_is_told(self):
        got = self.get("""[ball('6d6', { area: { size: 5280, shape: 'sphere' } }), { save: 'dex', damage: dice('6d6'), targets: 1000 }, ball('6d6', { area: { size: 60, shape: 'sphere' } }),
          { save: 'dex', damage: dice('6d6'), targets: 6 }].map((how) => p.spellPower(make(3, how)).cannot.map((c) => c.say))""")
        said = "It reaches more than a usual fight holds. Only 6 are counted."
        self.assertEqual([said in x for x in got], [True, True, False, False])
        # A slot that only adds some past the sixth is not weak for it.
        got = self.get("[6, 5, 1].map((targets) => p.spellPower(make(3, { save: 'dex', damage: dice('6d6'), targets, up: { targets: 1 } })).up)")
        self.assertEqual((got[0]["each"], got[0]["verdict"]), (None, "none"))
        self.assertIn("not counted", got[0]["say"])
        self.assertGreater(got[1]["each"], 0)
        self.assertNotEqual(got[2]["verdict"], "none")
        # Nobody heals foes.
        got = self.get("p.spellPower(make(5, { healing: { dice: '3d8' }, area: { size: 30, shape: 'sphere' } })).parts.map((x) => x.say).join(' ')")
        self.assertIn("creatures", got)
        self.assertNotIn("foes", got)

    def test_nothing_rolled_is_not_judged(self):
        got = self.get("""[make(0, { attack: 'ranged', damage: dice('0d6') }), make(1, { attack: 'ranged', damage: dice('1d4-10') }), make(1, { healing: { dice: '0' } }),
          make(1, { tempHp: { dice: '0', addsMod: true } })].map((s) => { const x = p.spellPower(s); return [x.judged, x.say]; })""")
        self.assertEqual(got[:3], [[False, "Not judged. It rolls nothing yet."]] * 3)
        self.assertTrue(got[3][0])

    def test_dice_alone_are_only_given_up_when_none_do_it(self):
        got = self.get("""(() => { const bad = []; let said = 0;
          const shapes = [(a) => ({ attack: 'ranged', damage: dice(a) }), (a) => ({ attack: 'ranged', damage: dice(a), rays: 3 }), (a) => ball(a), (a) => ({ healing: { dice: a } }), (a) => ({ tempHp: { dice: a } })];
          for (const [kind, had, all] of [['d6', [1, 3, 8, 20, 40], 99], ['', [1, 12, 50, 120], 300]]) for (const shape of shapes) {
            const fits = Array.from({ length: 10 }, () => 0);
            for (let n = 1; n <= all; n += 1) { const x = p.spellPower(make(0, shape(n + kind))); for (let l = x.low; l <= Math.min(9, x.high); l += 1) fits[l] = n + kind; }
            for (const n of had) for (let l = 0; l < 10; l += 1) {
              const { change, verdict } = p.spellPower(make(l, shape(n + kind)));
              if (!change) continue;
              if (!change.from) { said += 1; if (fits[l]) bad.push([n + kind, l, fits[l], change.say]); }
              else for (const d of [change.from, change.to, change.best]) { const v = p.spellPower(make(l, shape(d))).verdict; if (v !== 'level') bad.push([n + kind, l, d, v]); }
            }
          } return { bad: bad.slice(0, 5), n: bad.length, said }; })()""")
        self.assertEqual((got["n"], got["bad"]), (0, []))

    def test_no_answer_looks_surer_than_it_is(self):
        got = self.get("""Array.from({ length: 40 }, (_, i) => p.spellPower(make(3, ball(`${i + 1}d6`, { area: { size: 15, shape: 'cone' }, lays: { who: 'foe', rules: [{ type: 'condition', condition: 'Poisoned' }] } }), { range: 'Self' })))""")
        for x in got:
            self.assertTrue(x["high"] > x["low"] or x["high"] in (0, 10), x["say"])
            for part in x["parts"][1:]:
                self.assertNotRegex(part["say"], r"\d\.[1-46-9]")
        self.assertRegex(next(x["say"] for x in got[0]["parts"] if x["what"] == "area"), r"catches a little more than one foe, and that adds a little\.$")
        self.assertRegex(self.get("p.spellPower(make(3, ball('6d6'))).parts[1].say"), r"catches about \d foes, and that adds about ")

    def test_what_holds_for_the_rules_own_spells_is_told(self):
        self.assertRegex(self.get("p.HOW_GOOD"), r"Of all 75, \d+ come out stronger and \d+ weaker than their level, Fireball among the stronger ones\.")

    def test_two_dice_are_not_twelve_of_them(self):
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
          list[1].look = ['damage'];
          const was = JSON.stringify(list);
          const out = p.spellPowers(list, (s) => (s.name === 'D' ? { kind: 'damage', damage: '1d4', attackRoll: 'ranged' } : null));
          return { same: was === JSON.stringify(list), say: out.say, rows: out.rows.length, groups: Object.fromEntries(Object.entries(out.groups).map(([k, v]) => [k, v.map((r) => r.spell.name)])),
            note: out.note, plain: p.spellPowers([list[0]]).note, mech: p.spellPowers([list[3]], () => ({ kind: 'damage', damage: '1d4' })).note, titles: p.GROUPS.map(([k]) => k), none: p.spellPowers([]).say }; })()""")
        self.assertTrue(got["same"], "it only looks")
        self.assertEqual(got["groups"], {"over": ["A"], "under": ["B", "D"], "part": [], "level": [], "none": ["C"]})
        self.assertEqual((got["rows"], sorted(got["titles"])), (4, sorted(got["groups"])))
        self.assertEqual(got["say"], "3 of 4 could be measured: 1 stronger than its level and 2 weaker than their level.")
        said = "Some numbers were read out of the words by a machine. Look them over before you change a spell."
        self.assertEqual((got["note"], got["plain"], got["mech"]), (said, None, said))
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
        said = self.out["numbers"]["say"]
        self.assertIn(f"off by {held['off']} levels on average", said)
        outside = report["outside"]
        self.assertIn(f"{outside['over']} come out stronger and {outside['under']} weaker", said)
        self.assertLess(outside["over"] + outside["under"], 75 / 5)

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
