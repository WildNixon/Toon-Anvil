"""Kinds of rule the sheet and the test fights had already, open to homebrew.

A bonus to Initiative, attacks, damage, Hit Points, a save DC or speed, and more
attacks with one action: each is checked, written in the form, and works on the
sheet with a number, a sum, steps by level and the column of a class.
"""
from __future__ import annotations

import unittest

from tests.test_items import NODE, ask
from tests.test_words import Screens, setUpModule, tearDownModule  # noqa: F401

SHEET = """
const { derive } = await import(app + 'core/derive.js');
const E = await import(app + 'homebrew/effects.js');
const [srdEffects, all, equipment] = [await read('srd-effects.json'), await read('compendium/classes.json'), await read('compendium/equipment.json')];
const abilities = { str: 16, dex: 12, con: 14, int: 10, wis: 14, cha: 8 };
const bow = { id: 'b', name: 'Shortbow', kind: 'weapon', equipped: true, damage: '1d6 piercing', category: 'Simple Ranged Weapons', properties: 'Ammunition, Two-Handed' };
const axe = { id: 'a', name: 'Greataxe', kind: 'weapon', equipped: true, damage: '1d12 slashing', category: 'Martial Melee Weapons', properties: 'Heavy, Two-Handed' };
const plate = { id: 'p', name: 'Plate Armor', kind: 'armor', equipped: true, category: 'Heavy Armor', ac: '18', type: 'heavy' };
const sheet = (cls, level, effects, more = {}, classes = all) => derive({ abilities, classes: [{ class: cls, level, subclass: 'g' }], inventory: [bow, axe], ...more },
  { srdEffects, classes, equipment, homebrew: [{ id: 'g', name: 'G', kind: 'subclass', class: cls, features: [{ id: 'f', name: 'F', level: 3, text: 'x', effects }] }] });
const by = (d) => Object.fromEntries(d.attacks.map((a) => [a.name, [a.attackBonus, a.damageBonus]]));
"""


@unittest.skipUnless(NODE, "needs node")
class OnTheSheet(unittest.TestCase):
    def test_a_number_a_sum_and_steps_by_level(self):
        got = ask(SHEET + """
const init = (level, value, more) => sheet('fighter', level, value === null ? [] : [{ type: 'initiative_bonus', value, ...more }]).initiative;
const steps = [[3, 1], [9, 4]];
console.log(JSON.stringify([[init(5, null), init(5, 2), init(5, 'wis'), init(5, 'pb'), init(5, 'pb + wis'), init(5, 'level')], [init(5, steps), init(9, steps)], init(5, 'cha', { min: 1 })]));""")
        self.assertEqual(got, [[1, 3, 3, 4, 6, 6], [2, 5], 2], "Dexterity gives 1, and a poor ability takes nothing off where a least is said")

    def test_the_column_of_a_class_of_the_tables_own(self):
        got = ask(SHEET + """
const own = { id: 'smelter', name: 'Smelter', custom: true, hitDie: 10, savingThrows: ['str', 'con'], features: [], subclasses: [], columns: [{ key: 'heat', name: 'Heat', kind: 'number', steps: [[1, 2], [6, 5]] }] };
const e = { type: 'initiative_bonus', value: 'heat' };
const at = (level) => sheet('smelter', level, [e], {}, [...all, own]).initiative;
console.log(JSON.stringify([at(4), at(6), E.validateEffect(e, own.columns), E.validateEffect(e).length]));""")
        self.assertEqual(got, [3, 6, [], 1])

    def test_each_goes_where_it_says(self):
        got = ask(SHEET + """
const bare = by(sheet('fighter', 5, []));
const moved = (e) => { const now = by(sheet('fighter', 5, [e])); return Object.fromEntries(Object.entries(now).map(([k, [hit, harm]]) => [k, [hit - bare[k][0], harm - bare[k][1]]])); };
const wizard = (list) => { const d = sheet('wizard', 5, list); return [d.saveDcs[0].saveDc, d.spellcasting.attackBonus]; };
const speed = (more) => sheet('fighter', 5, [{ type: 'speed_bonus', value: 10, unless: 'heavy' }], more).speeds.walk - sheet('fighter', 5, [], more).speeds.walk;
const saves = (more) => { const d = sheet('fighter', 5, [{ type: 'save_bonus', value: 'wis', ...more }]).saves; const o = sheet('fighter', 5, []).saves; return Object.keys(d).filter((a) => d[a].mod - o[a].mod === 2).join(); };
console.log(JSON.stringify({ any: moved({ type: 'attack_bonus', value: 2, weapons: 'any' }), ranged: moved({ type: 'attack_bonus', value: 2, weapons: 'ranged' }), melee: moved({ type: 'damage_bonus', value: 'wis', weapons: 'melee' }),
  fists: moved({ type: 'damage_bonus', value: 1 }), dc: [wizard([]), wizard([{ type: 'spell_dc', value: 1 }])], hp: sheet('fighter', 5, [{ type: 'hp_bonus', value: 'level' }]).hp.max - sheet('fighter', 5, []).hp.max,
  speed: [speed({ inventory: [] }), speed({ inventory: [plate] })], saves: [saves({}), saves({ abilities: ['dex', 'con'] })],
  attacks: [[1, null], [5, null], [3, 2], [5, 2], [5, 3]].map(([l, value]) => sheet('fighter', l, value ? [{ type: 'extra_attacks', value }] : []).attacksPerAction) }));""")
        row = lambda fist, bow, axe: {"Unarmed Strike": fist, "Shortbow": bow, "Greataxe": axe}  # noqa: E731
        self.assertEqual(got["any"], row([0, 0], [2, 0], [2, 0]))
        self.assertEqual(got["ranged"], row([0, 0], [2, 0], [0, 0]))
        self.assertEqual(got["melee"], row([0, 0], [0, 0], [0, 2]))
        self.assertEqual(got["fists"], row([0, 1], [0, 1], [0, 1]))
        self.assertEqual(got["dc"][1], [got["dc"][0][0] + 1, got["dc"][0][1]], "the attack rolls of spells stay")
        self.assertEqual((got["hp"], got["speed"]), (5, [10, 0]))
        self.assertEqual(got["saves"], ["str,dex,con,int,wis,cha", "dex,con"])
        self.assertEqual(got["attacks"], [1, 2, 2, 2, 3], "the most counts, and two do not add up")


@unittest.skipUnless(NODE, "needs node")
class WhatIsRefused(unittest.TestCase):
    def test_a_wrong_number_and_a_wrong_word(self):
        good = [
            {"type": "initiative_bonus", "value": "pb + wis"}, {"type": "initiative_bonus", "value": "3"}, {"type": "speed_bonus", "value": [[2, 10], [6, 15]], "unless": "armor or shield"},
            {"type": "extra_attacks", "value": 4}, {"type": "attack_bonus", "value": 1, "weapons": "melee"}, {"type": "save_bonus", "value": "con", "abilities": ["dex"], "min": 1},
            {"type": "hp_bonus", "value": "2 * level"}, {"type": "spell_dc", "value": 1}, {"type": "damage_bonus", "value": 2},
            {"type": "damage_rider", "trigger": "on_hit", "dice": "1d6", "cost": {"resource": "Embers", "amount": 1}},
            {"type": "toggle", "key": "k", "options": [{"key": "a"}], "cost": {"resource": "Embers", "amount": 1}, "action": "action", "endsOnRest": True},
        ]
        bad = [
            {"type": "initiative_bonus"}, {"type": "initiative_bonus", "value": 0}, {"type": "initiative_bonus", "value": "luck"}, {"type": "initiative_bonus", "value": "1d4"}, {"type": "initiative_bonus", "value": {"a": 1}},
            {"type": "extra_attacks", "value": 1}, {"type": "extra_attacks", "value": 5}, {"type": "extra_attacks", "value": "pb"}, {"type": "speed_bonus", "value": [[6, 10], [2, 15]]}, {"type": "speed_bonus", "value": 10, "unless": "name"},
            {"type": "attack_bonus", "value": 1, "weapons": "name"}, {"type": "attack_bonus", "value": 11}, {"type": "save_bonus", "value": 6}, {"type": "save_bonus", "value": 1, "abilities": []}, {"type": "save_bonus", "value": 1, "abilities": ["luck"]},
            {"type": "spell_dc", "value": 2.5}, {"type": "hp_bonus", "value": "level", "min": "x"},
            {"type": "damage_rider", "trigger": "on_hit", "dice": "1d6", "cost": {"amount": 1}}, {"type": "damage_rider", "trigger": "on_hit", "dice": "1d6", "cost": {"resource": "Embers", "amount": 0}},
            {"type": "toggle", "key": "k", "options": [{"key": "a"}], "cost": {"resource": "Embers"}}, {"type": "toggle", "key": "k", "options": [{"key": "a"}], "action": "dance"},
            {"type": "toggle", "key": "k", "options": [{"key": "a"}], "endsOnRest": "yes"},
        ]
        import json
        got = ask(f"const E = await import(app + 'homebrew/effects.js'); console.log(JSON.stringify([{json.dumps(good)}, {json.dumps(bad)}].map((l) => l.map((e) => E.validateEffect(e)))));")
        for e, said in zip(good, got[0]):
            self.assertEqual(said, [], e)
        for e, said in zip(bad, got[1]):
            self.assertEqual(len(said), 1, (e, said))

    def test_each_is_said_in_one_line(self):
        got = ask("""const E = await import(app + 'homebrew/effects.js');
console.log(JSON.stringify([{ type: 'initiative_bonus', value: 'wis', min: 1 }, { type: 'extra_attacks', value: 2 }, { type: 'attack_bonus', value: 1, weapons: 'ranged' }, { type: 'damage_bonus', value: 2 }, { type: 'save_bonus', value: 1 },
  { type: 'save_bonus', value: 'con', abilities: ['dex'] }, { type: 'speed_bonus', value: [[2, 10], [6, 15]], unless: 'heavy' }, { type: 'spell_dc', value: 1 }, { type: 'damage_rider', trigger: 'on_hit', dice: '1d6', cost: { resource: 'Embers', amount: 1 } }].map(E.describeEffect)));""")
        self.assertEqual(got, ["+wis (at least 1) to Initiative", "2 attacks with the Attack action", "+1 to attack rolls with a ranged weapon", "+2 to damage", "+1 to saving throws",
                               "+con to DEX saving throws", "Feet of speed: +10 from level 2, 15 from level 6, not in heavy armour", "+1 to the spell save DC", "+1d6 weapon damage on a hit - 1 Embers"])


class InTheForm(Screens):
    def test_each_kind_is_written_and_read_back(self):
        page = self.open("dm-setup", role="dm")
        got = page.evaluate("""async () => {
          const { begin, kindPicker, ruleForm, whatItHas } = await import('/homebrew/rule-form.js');
          const { compendia, dataFile } = await import('/core/db.js'); const { getState } = await import('/core/store.js');
          const have = whatItHas({ id: 'g', class: 'wizard', features: [] }, { ...getState().compendium, homebrew: [] });
          const out = {};
          const names = [...kindPicker(() => {}).querySelectorAll('strong')].map((n) => n.textContent);
          for (const [type, typed] of Object.entries({ initiative_bonus: { value: 'wis' }, extra_attacks: { value: '3' }, attack_bonus: { value: '2', weapons: 'ranged' }, damage_bonus: { value: 'pb', weapons: '' },
            hp_bonus: { value: '2 * level' }, spell_dc: { value: '1' }, speed_bonus: { value: '10', unless: 'heavy' }, save_bonus: { value: 'con' } })) {
            let done = null;
            const form = ruleForm(begin(type, { id: 'f', name: 'F' }, have), { id: `f:${type}`, have, isNew: true, done: (e) => { done = e; }, cancel() {} });
            document.body.append(form);
            for (const [field, v] of Object.entries(typed)) { const at = form.querySelector(`[data-keep="rule:f:${type}:${field}"]`); at.value = v; at.dispatchEvent(new Event(at.tagName === 'SELECT' ? 'change' : 'input')); }
            if (type === 'save_bonus') form.querySelector('.rule-checks input').click();
            const labels = [...form.querySelectorAll('.rule-fields label.field, .rule-fields legend')].map((n) => n.textContent);
            form.requestSubmit(); form.remove();
            out[type] = [done, labels];
          }
          return [out, names]; }""")
        rules, names = got
        self.assertEqual({k: v[0] for k, v in rules.items()}, {
            "initiative_bonus": {"type": "initiative_bonus", "value": "wis"}, "extra_attacks": {"type": "extra_attacks", "value": 3},
            "attack_bonus": {"type": "attack_bonus", "value": 2, "weapons": "ranged"}, "damage_bonus": {"type": "damage_bonus", "value": "pb"},
            "hp_bonus": {"type": "hp_bonus", "value": "2 * level"}, "spell_dc": {"type": "spell_dc", "value": 1},
            "speed_bonus": {"type": "speed_bonus", "value": 10, "unless": "heavy"}, "save_bonus": {"type": "save_bonus", "value": "con", "abilities": ["str"]}})
        for kind, (_, labels) in rules.items():
            self.assertNotIn("undefined", labels, kind)
            self.assertTrue(all(labels), (kind, labels))
        self.assertIn("Bonus to Initiative", names)
        self.assertEqual(rules["speed_bonus"][1][0], "Feet")


if __name__ == "__main__":
    unittest.main()
