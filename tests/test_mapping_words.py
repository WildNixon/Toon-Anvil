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

    def test_a_limit_nobody_listed_holds_a_rule_back(self):
        """Only a gift that stands alone, or beside another gift, is on all day."""
        rows = [
            "At night, you gain a flying speed of 60 feet.", "On holy ground you can't be frightened.", "In forests, you have advantage on Stealth checks.",
            "From dusk to dawn, you have proficiency in Stealth.", "Once unleashed, you have a flying speed of 60 feet.",
            "Within your sanctum, you are immune to the charmed condition.", "You put on the mask. You have a flying speed of 60 feet.",
            "You have a flying speed of 60 feet, provided you carry nothing heavy.", "You have resistance to fire damage, except from dragons.",
            "Those who love you have resistance to fire damage.", "In moonlight, while you aren't wearing armor, your AC equals 16 + your Dexterity modifier.",
            "In fury, your unarmed strikes deal 1d10 damage.", "When you finish a long rest, you gain resistance to cold damage.",
            "While you aren't wearing heavy armor, you have a flying speed of 30 feet.", "When you enter the forest, you gain a climbing speed of 30 feet.",
            "You have a flying speed of 60 feet. To use this speed, you can't be wearing heavy armor.",
            "You have resistance to fire damage or you have resistance to cold damage.",
            "Your weapon attacks score a critical hit on a roll of 19 or 20 with longswords.",
            "At night, your weapon attacks score a critical hit on a roll of 19 or 20.",
            # Denied, wished for, or somebody else's.
            "You don't have resistance to fire damage.", "You no longer have resistance to fire damage.", "You never gain resistance to fire damage.",
            "You would have resistance to fire damage.", "You do not gain proficiency in Stealth.",
            "Your companion's attacks score a critical hit on a roll of 19 or 20.", "Your spell attacks score a critical hit on a roll of 19 or 20.",
            # One of several.
            "The mask decides.\n\u2022 Ash. You have resistance to fire damage.\n\u2022 Ice. You have resistance to cold damage.",
            "Each mask has its own boon.\n\u2022 Ash. You have resistance to fire damage.\n\u2022 Ice. You have resistance to cold damage.",
            "You have resistance to cold damage. Or you have resistance to fire damage.",
            "You gain one benefit. You have resistance to cold damage. You have resistance to fire damage.",
            "You have resistance to fire damage and your shield must be raised.",
            "When you finish a long rest, choose one. You have resistance to fire damage.",
            "The mask decides. Ash. You have resistance to fire damage. Ice. You have a climbing speed of 30 feet.",
        ]
        for text, got in zip(rows, read(*[["fighter", 3, t] for t in rows])):
            with self.subTest(text=text):
                self.assertEqual(got["on"], [])
        fire = {"type": "resistance", "types": ["fire"]}
        self.takes(
            ("fighter", 3, "You gain the following benefits.\n\u2022 Ash. You have resistance to fire damage.\n\u2022 Ice. You have resistance to cold damage.",
             [fire, {"type": "resistance", "types": ["cold"]}]),
            ("fighter", 3, "When you choose this archetype at 3rd level, you gain resistance to fire damage.", [fire]),
            ("fighter", 3, "You gain resistance to fire damage, and you can breathe smoke.", [fire]),
            ("rogue", 3, "You climb well, granting you these benefits. _Climber._ You gain a Climb Speed equal to your Speed. _Jumper._ You leap.",
             [{"type": "speed_grant", "mode": "climb", "value": "equal"}]),
            ("fighter", 3, "Your attack rolls with weapons can now score a Critical Hit on a roll of 19 or 20 on the d20.", [{"type": "crit_range", "range": 19}]),
            ("fighter", 3, "You don't need to eat, and you have resistance to fire damage.", [fire]),
            ("fighter", 3, "You and allies within 10 feet of you have resistance to fire damage.",
             [fire, {"type": "friend_help", "gives": "half", "types": ["fire"], "to": "all", "feet": 10, "self": True, "when": "always"}]),   # the friends' part, for the test fights
            ("fighter", 3, "Your study of ash grants you these benefits: You gain resistance to fire damage.", [fire]),
        )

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

    def test_a_price_that_buys_the_use_back_is_not_the_price_of_a_press(self):
        got = read(
            ["sorcerer", 14, "As a Bonus Action, you grow wings of ash. Once you use this feature, you can't use it again until you finish a Long Rest unless you "
                             "spend 3 Sorcery Points (no action required) to restore your use of it."],
            ["cleric", 3, "As a Magic action, you glow. You can use this feature twice, and you regain all expended uses when you finish a Long Rest. You can also "
                          "expend a use of your Channel Divinity to regain one use."],
            ["barbarian", 3, "While using Rage, you can jump up to 30 feet."],
            ["barbarian", 3, "You are cloaked in ash until you use Rage."],
            ["fighter", 3, "When you use Second Wind, you glow."],
            ["bard", 3, "You can roll a d6 instead of expending a Bardic Inspiration."],
            ["monk", 3, "If you have no uses left, you can spend 1 ki point to use it again."],
            ["monk", 3, "As an action, you hum. You must finish a long rest before you hum again, or expend 2 ki points."],
            ["monk", 3, "When you hit a creature, you can spend 1 ki point to regain hit points."],
        )
        own = {"resource": "Gift of Tests", "amount": 1}
        cost = [[e.get("cost") for e in g["on"] if e["type"] == "action_option"] for g in got]
        self.assertEqual(cost, [[own], [own], [], [], [], [], [], [None], [{"resource": "Focus Points", "amount": 1}]])
        self.assertEqual([[e["max"] for e in g["on"] if e["type"] == "resource"] for g in got[:2]], [["1"], ["2"]])
        marked = ask("""
const { suggestForFeature, isOn } = await import(app + 'homebrew/mapping.js');
const of = (text, raw) => suggestForFeature({ name: 'G', level: 3, text, costs: [{ raw, amount: 2, resource: 'ki points' }] }, { class: 'monk' })
  .filter((s) => isOn(s)).map((s) => [s.effect.type, s.effect.cost?.resource]);
console.log(JSON.stringify([
  of("As an action, you hum. Once you use this feature, you can't use it again until you finish a long rest, unless you spend 2 ki points.", 'spend 2 ki points'),
  of('As an action, you can spend 2 ki points to hum.', 'spend 2 ki points')]));
""")
        self.assertEqual(marked, [[["action_option", "G"], ["resource", None]], [["action_option", "Focus Points"]]])

    def test_a_list_of_spells_is_doubted_only_where_the_list_is_chosen(self):
        table = "\n\n| Paladin Level | Spells |\n|---|---|\n| 3 | Bless, Bane |"
        two = table + "\n\n| Paladin Level | Spells |\n|---|---|\n| 3 | Fly, Haste |"
        on = [bool(g["on"]) for g in read(
            ["paladin", 3, "When you choose this oath, you always have the listed spells prepared." + table],
            ["paladin", 3, "You always have the listed spells prepared. You learn the light cantrip. At 5th level you can choose to learn another cantrip." + table],
            ["paladin", 3, "Choose a land. You always have the spells of its table prepared." + table],
            ["paladin", 3, "You always have the listed spells prepared." + two],
            ["paladin", 3, "These spells are paladin spells for you." + table],
        )]
        self.assertEqual(on, [True, True, False, False, False])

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
        old = re.findall(r"'([^']+)'", re.search(r"const SHORTER = \{(.*?)\};", source, re.S)[1])
        have = {s["name"] for s in data("compendium/spells.json")}
        self.assertEqual([n for n in old if n not in have], [])
        got = ask("const m = await import(app + 'homebrew/mapping.js'); console.log(JSON.stringify([\"Otto's irresistible dance\", 'feeblemind', 'Fireball', \"Reaper's Hand\", \"Queen's Sword\", \"Bigby's Hand\"].map((n) => m.spellNow(n))));")
        self.assertEqual(got, ["Irresistible Dance", "Befuddlement", "Fireball", "Reaper's Hand", "Queen's Sword", "Arcane Hand"])


if __name__ == "__main__":
    unittest.main()
