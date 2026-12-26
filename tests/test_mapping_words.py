"""What homebrew/mapping.js reads out of a feature's words, in both editions.

A rule that is taken stands on the sheet all day, so a number is taken only
where the words give it to the hero, whole, and always. Every sentence here is
our own.
"""
from __future__ import annotations

import json
import re
import unittest

from tests.test_items import NODE, ROOT, ask, data

# What is read of [class, level, words], and whether it is taken.
READ = """
const { suggestForFeature, isOn } = await import(app + 'homebrew/mapping.js');
const say = (e) => {
  const { type, text, name, action, save, ...rest } = e;
  return { type, ...rest };
};
console.log(JSON.stringify(CASES.map(([cls, level, text]) => {
  const all = suggestForFeature({ name: 'Gift of Tests', level, text }, { class: cls });
  return { on: all.filter((s) => isOn(s)).map((s) => say(s.effect)), off: all.filter((s) => !isOn(s)).map((s) => s.effect.type) };
})));
"""


def read(*cases):
    return ask(READ.replace("CASES", json.dumps(cases), 1))


@unittest.skipUnless(NODE, "needs node")
class WhatIsTaken(unittest.TestCase):
    def takes(self, *rows):
        """rows of (class, level, words, the rules that must be taken, no more)."""
        got = read(*[r[:3] for r in rows])
        for (_, _, text, want), g in zip(rows, got):
            with self.subTest(text=text):
                self.assertEqual([{k: v for k, v in e.items() if v is not None} for e in g["on"]], want)

    def test_both_editions_say_the_same_gift(self):
        cold = [{"type": "resistance", "types": ["cold"]}]
        fly = [{"type": "speed_grant", "mode": "fly", "value": 30}]
        self.takes(
            ("fighter", 3, "You have Resistance to Cold damage.", cold),
            ("fighter", 3, "Starting at 3rd level, you gain resistance to cold damage.", cold),
            ("fighter", 3, "You're resistant to cold damage.", cold),
            ("fighter", 3, "You gain a flying speed of 30 feet.", fly),
            ("fighter", 3, "You gain a Fly Speed of 30 feet.", fly),
            ("fighter", 3, "You gain a climbing speed and a swimming speed equal to your walking speed.",
             [{"type": "speed_grant", "mode": "climb", "value": "equal"}, {"type": "speed_grant", "mode": "swim", "value": "equal"}]),
            ("fighter", 3, "You can't be charmed or frightened.", [{"type": "condition_immunity", "conditions": ["Charmed", "Frightened"]}]),
            ("fighter", 3, "You have immunity to the Poisoned condition.", [{"type": "condition_immunity", "conditions": ["Poisoned"]}]),
        )

    def test_a_list_of_proficiencies_is_taken_whole(self):
        self.takes(
            ("bard", 3, "You gain proficiency with medium armor, shields, and martial weapons.",
             [{"type": "proficiency", "kind": "armor", "values": ["Medium armor", "Shields"]},
              {"type": "proficiency", "kind": "weapon", "values": ["Martial weapons"]}]),
            ("bard", 3, "You gain proficiency in Wisdom saving throws.", [{"type": "proficiency", "kind": "save", "values": ["wis"]}]),
            ("bard", 3, "You gain proficiency in the Insight or Medicine skill (your choice).",
             [{"type": "proficiency", "kind": "skill", "values": ["Insight", "Medicine"], "choose": 1}]),
            ("bard", 3, "You gain proficiency in two of the following skills of your choice: Arcana, Nature, or Survival.",
             [{"type": "proficiency", "kind": "skill", "values": ["Arcana", "Nature", "Survival"], "choose": 2}]),
        )

    def test_what_holds_only_at_times_is_not_taken(self):
        rows = [
            "For 1 minute, you gain resistance to cold damage.",
            "You have resistance to cold damage while your lantern burns.",
            "As a bonus action, you gain a flying speed of 30 feet.",
            "As an action, you touch cold stone. You gain resistance to cold damage.",
            "As an action, you put on the mask for 10 minutes. You have resistance to cold damage.",
            "As an action, you put on the mask. While you wear it, you gain the following benefits. You have a flying speed of 30 feet.",
            "When you finish a long rest, choose one of the following benefits: You gain a swimming speed equal to your walking speed.",
            "The benefits are based on the season you chose. Summer. You gain resistance to fire damage. Winter. You gain resistance to cold damage.",
            "The hound has resistance to cold damage.",
            "Each creature within 5 feet of you has resistance to cold damage.",
            "Whenever you study a rune, you have advantage on the check.",
        ]
        for text, got in zip(rows, read(*[["fighter", 3, t] for t in rows])):
            with self.subTest(text=text):
                self.assertEqual([e for e in got["on"] if e["type"] not in ("action_option",)], [])

    def test_an_advantage_that_waits_is_a_reminder_when_ticked(self):
        got = ask("""
const { suggestForFeature } = await import(app + 'homebrew/mapping.js');
console.log(JSON.stringify(['If you are tired, you have advantage on attack rolls.', 'You have advantage on attack rolls.']
  .map((text) => suggestForFeature({ name: 'G', level: 3, text }, { class: 'fighter' })[0].effect.when)));
""")
        self.assertEqual(got, ["(If you are tired)", ""])

    def test_words_before_the_button_are_not_timed_by_it(self):
        got = read(["fighter", 3, "You have resistance to cold damage. As an action, you light a flame for 1 minute."])[0]
        self.assertIn({"type": "resistance", "types": ["cold"]}, got["on"])

    def test_a_number_that_is_another_one_is_not_taken(self):
        """Numbers that stood on the sheet and were not what the words say."""
        got = read(
            ["fighter", 3, "Your weapon attacks score a critical hit on a roll of 4 or 20."],
            ["fighter", 3, "Your weapon attacks score a critical hit on a roll of 18-20."],
            ["fighter", 3, "A burst hits each foe near you for fire damage equal to 2d6."],
            ["monk", 3, "When you hit with an unarmed strike, you deal an extra 1d4 cold damage."],
            ["fighter", 3, "You have resistance to cold or fire damage."],
            ["fighter", 3, "You gain proficiency in Dexterity saving throws."],
            ["cleric", 8, "Once on each of your turns when you hit a creature with a weapon attack, you can cause the attack to deal "
                          "an extra 1d8 cold damage to the target. When you reach 14th level, the extra damage increases to 2d8."],
        )
        self.assertEqual(got[0]["on"], [])
        self.assertEqual(got[1]["on"], [{"type": "crit_range", "range": 18}])
        self.assertNotIn("damage_rider", [e["type"] for e in got[2]["on"]])
        self.assertNotIn("unarmed_strike", [e["type"] for e in got[3]["on"]])
        self.assertEqual(got[4]["on"], [])
        self.assertEqual([e["kind"] for e in got[5]["on"]], ["save"])
        self.assertEqual([(e["dice"], e["oncePerTurn"]) for e in got[6]["on"]], [("divineStrike", True)])

    def test_uses_come_back_as_the_words_say(self):
        pool = {"type": "resource", "recharge": "long"}
        self.takes(
            ("bard", 3, "You can use this feature a number of times equal to your Wisdom modifier (minimum of once), and you regain all "
                        "expended uses when you finish a long rest.", [{**pool, "max": "wis", "min": 1}]),
            ("bard", 3, "You can hum a number of times equal to your proficiency bonus, and you regain all expended uses when you finish a "
                        "long rest.", [{**pool, "max": "pb"}]),
            ("bard", 3, "Once you use this feature, you can't use it again until you finish a short or long rest.",
             [{"type": "resource", "recharge": "short", "max": "1"}]),
            ("bard", 3, "You can use this feature twice, and you regain all expended uses when you finish a Long Rest.", [{**pool, "max": "2"}]),
        )

    def test_a_price_is_paid_from_the_pool_of_the_class(self):
        got = read(
            ["monk", 3, "You can spend 2 ki points to hum."],
            ["monk", 3, "You can expend 2 Focus Points to hum."],
            ["bard", 3, "You can spend 2 ki points to hum."],
            ["druid", 3, "As a bonus action, you can expend one use of your Wild Shape to hum."],
        )
        cost = [[e.get("cost") for e in g["on"] if e["type"] == "action_option"] for g in got]
        self.assertEqual(cost, [[{"resource": "Focus Points", "amount": 2}]] * 2 + [[]] + [[{"resource": "Wild Shape", "amount": 1}]])

    def test_spells_by_name_and_by_table(self):
        spells = "always_prepared_spells"
        self.takes(
            ("sorcerer", 3, "You learn the light cantrip.", [{"type": spells, "byLevel": {"3": ["Light"]}}]),
            ("sorcerer", 1, "When you reach 3rd level in this class, you learn the darkness spell.",
             [{"type": spells, "byLevel": {"3": ["Darkness"]}}]),
            # A page out of a PDF that lost the lines of its table.
            ("ranger", 3, "You learn an additional spell when you reach certain levels in this class. Ranger Level Spell 3rd fear 5th haste",
             [{"type": spells, "byLevel": {"3": ["Fear"], "5": ["Haste"]}}]),
            ("bard", 3, "You learn one cantrip of your choice.", []),
        )

    def test_a_raging_barbarian_and_a_later_level(self):
        """Both are gates the sheet has: a stance, and a level."""
        self.takes(
            ("barbarian", 3, "While you're raging, you have resistance to cold damage.",
             [{"type": "resistance", "types": ["cold"], "requiresToggle": "rage:raging"}]),
            ("monk", 3, "While you're raging, you have resistance to cold damage.", []),
            # A rage beside it leaves it to be ticked by a person. One of several that somebody chose is nobody's by itself, raging or not.
            ("barbarian", 3, "You gain a benefit based on the season of your choice. Summer. While raging, you have resistance to fire damage.", []),
            ("barbarian", 3, "You have advantage on Stealth checks, and while you are raging you growl.", []),
            ("barbarian", 3, "Choose the type of moon that fits you, and you gain the corresponding features. New Moon. You have resistance to cold damage.", []),
            ("fighter", 3, "At 9th level, you also gain resistance to cold damage.",
             [{"type": "resistance", "types": ["cold"], "minLevel": 9}]),
        )
        out = ask("""
const { derive } = await import(app + 'core/derive.js');
const { suggestForFeature } = await import(app + 'homebrew/mapping.js');
const text = "While you're raging, you have resistance to cold damage.";
const effects = suggestForFeature({ name: 'G', level: 3, text }, { class: 'barbarian' }).map((s) => s.effect);
const homebrew = [{ id: 'g', name: 'G', class: 'barbarian', features: [{ name: 'G', level: 3, text, effects }] }];
const srdEffects = await read('srd-effects.json');
const classes = await read('compendium/classes.json');
const has = (rage) => derive({ abilities: {}, classes: [{ class: 'barbarian', level: 3, subclass: 'g' }], toggles: rage ? { rage } : {} },
  { homebrew, srdEffects, classes }).resistances.includes('cold');
console.log(JSON.stringify([has(null), has('raging')]));
""")
        self.assertEqual(out, [False, True])


@unittest.skipUnless(NODE, "needs node")
class TheNamesItKnows(unittest.TestCase):
    """Lists in mapping.js that are copies of the rules' data are held to it."""

    def test_the_pools_are_those_of_the_classes(self):
        pools = ask("const m = await import(app + 'homebrew/mapping.js'); console.log(JSON.stringify(m.CLASS_POOLS.map((p) => [p.name, p.classes])));")
        rules = data("srd-effects.json")
        for name, classes in pools:
            for cls in classes:
                with self.subTest(pool=name, cls=cls):
                    self.assertIn(name, [e["name"] for es in rules[cls].values() if isinstance(es, list)
                                         for e in es if isinstance(e, dict) and e.get("type") == "resource"])

    def test_the_weapons_and_the_older_spell_names(self):
        source = (ROOT / "app" / "homebrew" / "mapping.js").read_text(encoding="utf-8")
        listed = re.findall(r"'([^']+)'", re.search(r"const WEAPONS = \[(.*?)\];", source, re.S)[1])
        self.assertEqual(sorted(listed), sorted(w["name"] for w in data("srd-effects.json")["lists"]["weapons"]))
        old = re.findall(r"'([^']+)'", re.search(r"const SHORTER = new Set\(\[(.*?)\]\)", source, re.S)[1])
        have = {s["name"] for s in data("compendium/spells.json")}
        self.assertEqual([n for n in old if n not in have], [])
        got = ask("const m = await import(app + 'homebrew/mapping.js'); console.log(JSON.stringify([\"Otto's irresistible dance\", 'feeblemind', 'Fireball'].map(m.spellNow)));")
        self.assertEqual(got, ["Irresistible Dance", "Befuddlement", "Fireball"])


if __name__ == "__main__":
    unittest.main()
