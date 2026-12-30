"""The common ways a homebrew text says a plain rule, and their look-alikes.

Each wording that homebrew/mapping.js takes stands beside one that reads almost
the same and gives the hero something else, for a time, or nothing at all: that
one is refused or only offered. Every sentence here is our own.
"""
from __future__ import annotations

import json
import unittest

from tests.test_items import NODE, ask
from tests.test_mapping_words import read

ALL = ["acid", "bludgeoning", "cold", "fire", "force", "lightning", "necrotic", "piercing", "poison", "psychic", "radiant", "slashing", "thunder"]
ACTION = "action_option"


def rule(kind, /, **rest):
    return [{"type": kind, **rest}]


def uses(most, recharge="long", **rest):
    return rule("resource", max=most, recharge=recharge, **rest)


def skills(count, level=3, **rest):
    return rule("choice", key="expertise-gift-of-tests", **{"from": "expertise"}, count=[[level, count]], **rest)


# What the hero has all day, and what may be used so often. All at level 3 of a fighter.
TAKEN = [
    # how often, and when it comes back
    ("You can do this twice. When you finish a long rest, you regain all expended uses.", uses("2")),
    ("You can use this feature three times. After you finish a short or long rest, you regain all of its expended uses.", uses("3", "short")),
    ("Once you have used this feature, you must wait until you finish a short rest to use it again.", uses("1", "short")),
    ("Once you use this ability, you must wait until you have finished a long rest before you can use it again.", uses("1")),
    ("You can use your lantern to cast the fog cloud spell. Once you cast it in this way, you can't cast it again until you finish a long rest.", uses("1")),
    ("You can use this feature a number of times equal to your Wisdom modifier (minimum of once), regaining all uses when you finish a long rest.", uses("wis", min=1)),
    ("You have a bell of ash. This feature can't be used again until you finish a short rest.", uses("1", "short")),
    # initiative
    ("You can add your Wisdom modifier to your initiative rolls.", rule("initiative_bonus", value="wis")),
    ("You can add your Intelligence modifier (minimum of +1) to your initiative rolls.", rule("initiative_bonus", value="int", min=1)),
    ("When you roll initiative, you can add your proficiency bonus to the roll.", rule("initiative_bonus", value="pb")),
    ("Starting at 3rd level, you gain a bonus to initiative rolls equal to your Charisma modifier.", rule("initiative_bonus", value="cha")),
    ("You have a +2 bonus to Initiative.", rule("initiative_bonus", value=2)),
    # saving throws
    ("You gain a bonus to Wisdom saving throws equal to your Charisma modifier (minimum of +1).", rule("save_bonus", value="cha", abilities=["wis"], min=1)),
    ("You add your Intelligence modifier to Strength and Constitution saving throws.", rule("save_bonus", value="int", abilities=["str", "con"])),
    ("You gain a +1 bonus to all saving throws you make.", rule("save_bonus", value=1)),
    # speed
    ("Your walking speed increases by 10 feet.", rule("speed_bonus", value=10)),
    ("Your speed increases by 5 feet, and you ignore mud.", rule("speed_bonus", value=5)),
    ("While you aren't wearing heavy armor, your speed increases by 10 feet.", rule("speed_bonus", value=10, unless="heavy")),
    ("Your speed increases by 10 feet while you are not wearing armor or wielding a shield.", rule("speed_bonus", value=10, unless="armor or shield")),
    ("You gain a 10-foot bonus to your walking speed.", rule("speed_bonus", value=10)),
    # attacks with one action
    ("You can attack twice, instead of once, whenever you take the Attack action on your turn.", rule("extra_attacks", value=2)),
    ("You can attack three times instead of once when you take the Attack action.", rule("extra_attacks", value=3)),
    ("You can make two attacks, instead of one, whenever you take the Attack action on your turn.", rule("extra_attacks", value=2)),
    # Hit Points
    ("Your hit point maximum increases by 3 and by 1 again whenever you gain a level in this class.", rule("hp_bonus", value="level")),
    ("Your hit point maximum increases by 5, and it increases by 1 whenever you gain another fighter level.", rule("hp_bonus", value="level + 2")),
    ("Your Hit Point maximum increases by an amount equal to your fighter level.", rule("hp_bonus", value="level")),
    ("Your hit point maximum increases by 10.", rule("hp_bonus", value=10)),
    # resistance
    ("You have resistance to all damage.", rule("resistance", types=ALL)),
    ("You have resistance to all damage except psychic damage.", rule("resistance", types=[t for t in ALL if t != "psychic"])),
    # Armor Class, attacks, damage
    ("You gain a +1 bonus to AC.", rule("ac_bonus", value=1, needsArmor=False)),
    ("While you are wearing armor, you gain a +1 bonus to your Armor Class.", rule("ac_bonus", value=1, needsArmor=True)),
    ("You gain a +2 bonus to attack rolls you make with ranged weapons.", rule("attack_bonus", value=2, weapons="ranged")),
    ("You have a +1 bonus to attack and damage rolls with melee weapons.", rule("attack_bonus", value=1, weapons="melee") + rule("damage_bonus", value=1, weapons="melee")),
    ("You add your Charisma modifier to the damage of your weapon attacks.", rule("damage_bonus", value="cha", weapons="any")),
    ("Your spell save DC increases by 1.", rule("spell_dc", value=1)),
    # extra dice without a type
    ("Once per turn when you hit a creature with a weapon attack, you can deal an extra 1d6 damage.", rule("damage_rider", dice="1d6", trigger="on_hit", oncePerTurn=True)),
    ("Your weapon attacks deal an extra 1d4 damage.", rule("damage_rider", dice="1d4", trigger="on_hit")),
    # training
    ("You gain expertise in two of your skill proficiencies of your choice.", skills(2)),
    ("Choose two of your skill proficiencies. Your proficiency bonus is doubled for any ability check you make that uses either of the chosen proficiencies.", skills(2)),
    ("You gain expertise in the Stealth skill.", skills(1, only=["stealth"])),
    ("You can add half your proficiency bonus, rounded down, to any ability check you make that doesn't already include your proficiency bonus.", rule("half_proficiency")),
    ("You gain proficiency with smith's tools and land vehicles.", rule("proficiency", kind="tool", values=["Smith's Tools", "Land Vehicles"])),
    ("You gain proficiency with vehicles (land and water).", rule("proficiency", kind="tool", values=["Land Vehicles", "Water Vehicles"])),
]

# Nothing of these may be taken. A button is no rule that is on all day, and may stand.
LOOKALIKES = [
    "When you finish a long rest, you regain one expended use.",
    "You can do this twice. When you finish a long rest, you regain all expended Hit Dice.",
    "You can do this twice per turn. When you finish a long rest, you regain all expended uses.",
    "You can cast each of these spells once per long rest.",
    "You can cast fog cloud and gust of wind. Once you cast one of these spells, you can't cast it again until you finish a long rest.",
    "One ally adds your Wisdom modifier to its initiative roll.",
    "While you hold your bell, you can add your Wisdom modifier to your initiative rolls.",
    "You can add your Wisdom modifier to the next saving throw you make.",
    "You gain a bonus to saving throws against poison equal to your Charisma modifier.",
    "You gain a +2 bonus to saving throws until the end of your turn.",
    "You add your proficiency bonus to Wisdom saving throws.",
    "Your speed increases by 10 feet until the end of your turn.",
    "Your mount's speed increases by 10 feet.",
    "While you are invisible, your speed increases by 10 feet.",
    "Your flying speed increases by 10 feet.",
    "You can attack twice, instead of once, with a sling whenever you take the Attack action on your turn.",
    "Your hound can attack twice, instead of once, whenever it takes the Attack action.",
    "At night, you can attack twice, instead of once, whenever you take the Attack action on your turn.",
    "The target's hit point maximum increases by 5.",
    "Your hit point maximum increases by 5 until you finish a long rest.",
    "Your hit point maximum increases by 2 and by 1 again whenever you gain a level.",
    "Your hit point maximum increases by an amount equal to your wizard level.",
    "You have resistance to all damage while your bell rings.",
    "For 1 minute, you have resistance to all damage.",
    "You have resistance to all damage dealt by traps.",
    "One ally gains a +1 bonus to AC.",
    "You gain a +2 bonus to AC against that attack.",
    "You gain a +2 bonus to attack rolls with slings against giants.",
    "You gain a +2 bonus to attack rolls with weapons you made.",
    "You add your Charisma modifier to the damage of weapons you made.",
    "You gain a +1 bonus to attack rolls.",
    "You add your Strength modifier to the damage of your thrown torches.",
    "Your spell save DC increases by 1 for the next spell you cast.",
    "When you hit a creature you have already wounded, you deal an extra 1d8 damage.",
    "An ally's next hit deals an extra 1d6 damage.",
    "When you hit a creature with a weapon attack, you can spend one Ember Point to deal an extra 1d8 damage.",
    "Choose two of your skill proficiencies, or one of them and your proficiency with tools. Your proficiency bonus is doubled for any ability check you make that uses either of the chosen proficiencies.",
    "Your proficiency bonus is doubled for any Intelligence check you make about bells.",
    "You can add half your proficiency bonus to any Strength check you make that doesn't already include your proficiency bonus.",
    "Your steed gains proficiency with land vehicles.",
    "You would gain a +2 bonus to Initiative.",
    "You lose the bell. You have a +2 bonus to Initiative. This bonus ends when you sleep.",
]


@unittest.skipUnless(NODE, "needs node")
class CommonWords(unittest.TestCase):
    def test_what_is_said_whole_is_taken_and_no_more(self):
        for (text, want), got in zip(TAKEN, read(*[["fighter", 3, t] for t, _ in TAKEN])):
            with self.subTest(text=text):
                self.assertEqual(got["on"], want)

    def test_what_only_looks_like_it_is_not_taken(self):
        self.assertGreaterEqual(len(TAKEN) + len(LOOKALIKES), 80)
        for text, got in zip(LOOKALIKES, read(*[["fighter", 3, t] for t in LOOKALIKES])):
            with self.subTest(text=text):
                self.assertEqual([e for e in got["on"] if e["type"] != ACTION], [])

    def test_what_holds_at_times_is_offered_and_not_lost(self):
        rows = [("While you are invisible, your speed increases by 10 feet.", "speed_bonus"), ("You gain a +2 bonus to AC against that attack.", "ac_bonus"),
                ("While your bell rings, you have resistance to all damage.", "resistance"), ("At night, you can attack twice, instead of once, whenever you take the Attack action on your turn.", "extra_attacks"),
                ("You add your proficiency bonus to Wisdom saving throws.", "save_bonus"), ("Your hit point maximum increases by 2 and by 1 again whenever you gain a level.", "hp_bonus")]
        for (text, kind), got in zip(rows, read(*[["fighter", 3, t] for t, _ in rows])):
            with self.subTest(text=text):
                self.assertEqual((got["on"], got["off"]), ([], [kind]))

    def test_rage_and_a_later_level(self):
        got = read(["barbarian", 3, "While you're raging, your speed increases by 10 feet."], ["fighter", 3, "At 9th level, your speed increases by 10 feet."],
                   ["fighter", 3, "At 9th level, you gain expertise in two of your skill proficiencies."])
        self.assertEqual([g["on"] for g in got], [rule("speed_bonus", value=10, requiresToggle="rage:raging"), rule("speed_bonus", value=10, minLevel=9),
                                                 rule("choice", key="expertise-gift-of-tests-9", **{"from": "expertise"}, count=[[9, 2]])])

    def test_extra_attack_by_its_name_is_left_to_the_sheet(self):
        got = ask("""
const { suggestForFeature } = await import(app + 'homebrew/mapping.js'); const { liveCount } = await import(app + 'homebrew/live.js'); const { suggestAll, acceptSuggestions } = await import(app + 'homebrew/mapping.js');
const text = 'You can attack twice, instead of once, whenever you take the Attack action on your turn.';
const of = (name) => liveCount(acceptSuggestions(suggestAll({ id: 'b', name: 'B', class: 'fighter', features: [{ name, level: 5, text }] })), {}).each[0].rules.map((r) => r.state);
console.log(JSON.stringify([suggestForFeature({ name: 'Extra Attack', level: 5, text }, { class: 'fighter' }).length, of('Extra Attack'), of('Twin Blows')]));""")
        self.assertEqual(got, [0, ["self"], ["self"]], "counted once under either name")


REACTIONS = [
    ("When you are hit by an attack, you may use your reaction to reduce the damage by your Wisdom modifier.", {"kind": "reduce_damage", "dice": "wis"}, None),
    ("When you take fire damage, you can use your reaction to reduce it by 1d10 + your level.", {"kind": "reduce_damage", "dice": "1d10 + level"}, ["fire"]),
    ("When you take cold, fire, or thunder damage, you can take a Reaction to reduce that damage by 2d6.", {"kind": "reduce_damage", "dice": "2d6"}, ["cold", "fire", "thunder"]),
    ("When an attack hits you, you can use your reaction to reduce the damage by 1d8 plus your Dexterity modifier.", {"kind": "reduce_damage", "dice": "1d8 + dex"}, None),
    # What it does for a further price is not what the reaction does.
    ("When an attack hits you, you can take a Reaction to reduce the damage by 1d6. If you do, you can expend 1 Focus Point, and the attacker must make a Strength saving throw or be knocked prone.", {"kind": "reduce_damage", "dice": "1d6"}, None),
    ("When an attack hits you, you can use your reaction to halve the attack's damage.", {"kind": "reduce_damage", "halve": True}, None),
    # A part of the sum nobody can read, or something else that is made less.
    ("When an attack hits you, you can use your reaction to reduce the damage by 1d8 plus the number of bells you carry.", {"kind": "other"}, None),
    ("When an attack hits you, you can use your reaction to reduce the attacker's speed by 10 feet.", {"kind": "other"}, None),
]


@unittest.skipUnless(NODE, "needs node")
class Reactions(unittest.TestCase):
    def test_what_a_reaction_takes_off(self):
        got = ask("""
const { suggestForFeature } = await import(app + 'homebrew/mapping.js');
console.log(JSON.stringify(TEXTS.map((text) => suggestForFeature({ name: 'G', level: 3, text }, { class: 'fighter' }).map((s) => s.effect).filter((e) => e.type === 'reaction_option').map((e) => [e.response, e.damageTypes || null, e.save || e.conditions || null]))));"""
                  .replace("TEXTS", json.dumps([t for t, _, _ in REACTIONS] + ["An enemy may use its reaction to reduce the damage.", "You reduce the damage of your own spell by your Wisdom modifier."])))
        for (text, response, types), g in zip(REACTIONS, got):
            with self.subTest(text=text):
                self.assertEqual(g, [[response, types, None]])
        self.assertEqual(got[-2:], [[], []])

    def test_a_sum_is_a_number_on_the_sheet(self):
        from tests.test_open_kinds import SHEET
        got = ask(SHEET + """
const re = (dice) => sheet('fighter', 5, [{ type: 'reaction_option', name: 'Duck', trigger: 'hit_by_attack', response: { kind: 'reduce_damage', dice } }]).reactions[0].response.dice;
console.log(JSON.stringify([re('1d10 + dex + level'), re('wis'), re('2d6'), re('1d6+2')]));""")
        self.assertEqual(got, ["1d10 + 6", "2", "2d6", "1d6+2"], "plain dice stay as they were written")


SPLIT = """
const { suggestForFeature, isOn } = await import(app + 'homebrew/mapping.js');
console.log(JSON.stringify(CASES.map(([cls, name, text]) => suggestForFeature({ name, level: 3, text }, { class: cls }).filter((s) => isOn(s)).map(({ effect: e, spans }) => [e.type, e.name || null, e.cost?.resource || null, e.save?.ability || null,
  spans && e.type === 'action_option' ? text.slice(...spans[0]) : null]))));"""

GROWL = "**Growl.** As an action, one creature within 30 feet must make a Wisdom saving throw or be frightened of you until the end of your next turn."
LEAP = "**Leap.** As a bonus action, you jump up to 20 feet. One creature must make a Strength saving throw or be knocked prone."
BARE = [["action_option", "Growl", None, "wis", "As an action"], ["action_option", "Leap", None, "str", "As a bonus action"]]


@unittest.skipUnless(NODE, "needs node")
class SeveralPowers(unittest.TestCase):
    def split(self, *rows):
        return ask(SPLIT.replace("CASES", json.dumps([list(r) for r in rows]), 1))

    def test_each_power_under_its_heading_is_a_button_of_its_own(self):
        table = "Your bell has these powers.\n\n| Ability | Description |\n|---|---|\n| Growl | {} |\n| Leap | {} |".format(GROWL[11:], LEAP[10:])
        got = self.split(
            ("fighter", "Bell", f"Your bell has two voices.\n\n{GROWL}\n\n{LEAP}"),
            ("fighter", "Bell", f"{GROWL}\n\n{LEAP}"),
            ("fighter", "Bell", table),
            ("fighter", "Bell", "The bell gives you the following abilities.\n\n**_Growl._** " + GROWL[11:] + "\n\n**_Leap._** " + LEAP[10:]),
        )
        self.assertEqual(got, [BARE] * 4)

    def test_what_stands_before_them_is_told_of_all(self):
        got = self.split(
            ("fighter", "Bell", f"You gain two powers. You can use this feature twice, and you regain all expended uses when you finish a long rest.\n\n{GROWL}\n\n{LEAP}"),
            ("paladin", "Channel Divinity", f"When you take this oath, you gain the following two Channel Divinity options.\n\n{GROWL}\n\n{LEAP}"),
            ("fighter", "Bell", f"The bell is yours.\n\n{GROWL} Once you use this ability, you can't use it again until you finish a short rest.\n\n{LEAP}"),
        )
        self.assertEqual([[x[:3] for x in g] for g in got], [
            [["action_option", "Growl", "Bell"], ["action_option", "Leap", "Bell"], ["resource", "Bell", None]],
            [["action_option", "Growl", "Channel Divinity"], ["action_option", "Leap", "Channel Divinity"]],
            [["action_option", "Growl", "Growl"], ["resource", "Growl", None], ["action_option", "Leap", None]]])

    def test_a_choice_a_list_of_things_and_a_form_are_not_taken_apart(self):
        got = self.split(
            ("fighter", "Bell", f"Choose one of the following powers.\n\n{GROWL}\n\n{LEAP}"),
            ("fighter", "Bell", f"When you finish a long rest, the bell has either of two powers.\n\n{GROWL}\n\n{LEAP}"),
            ("fighter", "Bell", f"You can make the following items.\n\n{GROWL}\n\n{LEAP}"),
            ("fighter", "Infusions", f"{GROWL}\n\n{LEAP}"),
            ("fighter", "Bell", "The pack holds this.\n\n| Item | Effect |\n|---|---|\n| Growl | " + GROWL[11:] + " |\n| Leap | " + LEAP[10:] + " |"),
            ("fighter", "Bell", f"As a bonus action, you put on the bell for 1 minute. You gain these powers.\n\n{GROWL}\n\n{LEAP}"),
            ("fighter", "Bell", f"You gain two powers. Each costs 1 Ember Point.\n\n{GROWL}\n\n{LEAP}"),
            ("fighter", "Bell", f"You gain two powers.\n\n{GROWL}\n\n{LEAP} Once you use this feature, you can't use it again until you finish a long rest."),
            ("fighter", "Bell", "You gain two powers.\n\n" + GROWL.replace("Growl.", "Growl (2 points).") + f"\n\n{LEAP}"),
            ("fighter", "Bell", f"The bell is made of **brass** and **tin** alone. {GROWL[11:]}"),
        )
        for g in got:
            self.assertFalse({x[1] for x in g} & {"Growl", "Leap"}, "no button of a part")

    def test_what_is_simply_there_keeps_the_words_before_it(self):
        got = read(["fighter", 3, f"While your bell rings, you gain two powers.\n\n{GROWL}\n\n**Brass.** You have resistance to fire damage."],
                   ["fighter", 3, f"Your bell gives you two powers.\n\n{GROWL}\n\n**Brass.** At night, you have resistance to fire damage."])
        for g in got:
            self.assertNotIn("resistance", [e["type"] for e in g["on"]])


@unittest.skipUnless(NODE, "needs node")
class OnTheSheet(unittest.TestCase):
    def test_expertise_is_asked_and_counts_twice(self):
        from tests.test_open_kinds import SHEET
        got = ask(SHEET + """
const { suggestForFeature } = await import(app + 'homebrew/mapping.js');
const [{ effect }] = suggestForFeature({ name: 'Old Hand', level: 3, text: 'You gain expertise in two of your skill proficiencies.' }, { class: 'fighter' });
const at = (more, list = [effect]) => sheet('fighter', 5, list, { skills: ['stealth', 'athletics'], ...more });
const asked = at({}).choices.filter((c) => /^expertise/.test(c.group)).map((c) => [c.key, c.options.map((o) => o.key)]);
const half = { type: 'half_proficiency' };
console.log(JSON.stringify({ problems: [E.validateEffect(effect), E.validateEffect(half), E.validateEffect({ ...effect, count: [] }).length, E.validateEffect({ type: 'choice', key: 'k', name: 'N', from: 'styles' })], words: [E.describeEffect(effect), E.describeEffect(half)],
  asked, gain: at({ choices: { [asked[0][0]]: 'stealth' } }).skills.stealth.mod - at({}).skills.stealth.mod, half: [at({}, [half]).skills.arcana.mod - at({}, []).skills.arcana.mod, at({}, [half]).skills.stealth.mod - at({}, []).skills.stealth.mod] }));""")
        self.assertEqual(got["problems"], [[], [], 1, ['unknown effect type "choice"']])
        self.assertEqual(got["words"], ["Expertise in 2 of the hero's skills", "Half the proficiency bonus on skills without proficiency"])
        self.assertEqual(got["asked"], [["expertise-old-hand-1", ["athletics", "stealth"]], ["expertise-old-hand-2", ["athletics", "stealth"]]])
        self.assertEqual((got["gain"], got["half"]), (3, [1, 0]))


if __name__ == "__main__":
    unittest.main()
