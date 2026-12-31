"""Which words belong to a button: what homebrew/mapping.js lays on a deed, and what it leaves with the next one.

A save, a condition, a range, an area, damage and feet are read from the sentence with the
action and from those that carry it on. Where another deed, a trigger, a form, an option or
a later level begins, the button ends. Each cause is tried both ways: what truly belongs has
to stay. Every sentence here is our own.
"""
from __future__ import annotations

import json
import unittest

from tests.test_items import NODE, ask
from tests.test_mapping_whose import BUTTONS, OWN, read, whole


@unittest.skipUnless(NODE, "needs node")
class TheWordsOfADeed(unittest.TestCase):
    def details(self, *texts, **more):
        """For each text what its one button carries, without a name, a price and the kind of action."""
        out = []
        for text, got in zip(texts, read(*texts, **more)):
            found = [e for e in got["on"] if e["type"] in BUTTONS]
            self.assertEqual(len(found), 1, (text, got))
            out.append({k: v for k, v in found[0].items() if k in ("save", "conditions", "range", "aoe", "expectedDamage", "forcedMove")})
        return out

    def test_what_carries_the_deed_on_stays(self):
        save = {"ability": "str", "dc": "spell"}
        got = self.details(
            "As a bonus action, you slam your bell against a creature within 5 feet of you. It must make a Strength saving throw. On a failed save, the target takes 2d6 thunder damage and is pushed 10 feet away from you.",
            "As an action, you stamp the deck. Each creature within 20 feet of you must make a Strength saving throw. On a failure, it is knocked prone.",
            "As an action, you stamp the deck. When you do so, each creature within 20 feet of you must succeed on a Strength saving throw or be knocked prone.",
            "When you hit a creature with a melee attack, you can use a bonus action to force it to make a Strength saving throw. If it fails, you push it up to 15 feet away.",
            "As a bonus action, you make a melee spell attack with a rope of foam. When you hit with it, the target takes 1d8 cold damage.",
            "As an action, you raise a wall of foam.\n\n\u2022 Each creature within 20 feet of you must succeed on a Strength saving throw or be knocked prone.\n\n\u2022 When you cast a spell, a creature you can see takes 1d6 cold damage.",
        )
        self.assertEqual(got, [
            {"range": "5 feet", "save": save, "forcedMove": 10, "expectedDamage": 7},
            {"range": "20 feet", "save": save, "conditions": ["prone"], "aoe": True},
            {"range": "20 feet", "save": save, "conditions": ["prone"], "aoe": True},
            {"save": save, "forcedMove": 15},
            {"expectedDamage": 4.5},
            {"range": "20 feet", "save": save, "conditions": ["prone"], "aoe": True},
        ])

    def test_the_next_trigger_takes_its_details_along(self):
        got = self.details(
            "As a bonus action, you put on the tide's mask for 1 minute. When you cast a spell, a creature within 30 feet must succeed on a Strength saving throw or be pushed 10 feet.",
            "As an action, you become a living tide. Once per turn when you strike with your shell, the one you struck must succeed on a Constitution saving throw or be petrified.",
            "As a bonus action, you ring your bell. Whenever an enemy strikes you in melee, the echo deals 1d4 thunder damage to it.",
            "As a bonus action, you ring your bell. In addition, whenever you score a critical hit, the target must succeed on a Wisdom saving throw or be frightened.",
            "As a bonus action, you hang a shell on a friend. The next time the friend is hit, the attacker must make a Dexterity saving throw or be blinded.",
            "As an action, you ring your bell. At 14th level, each creature within 30 feet must succeed on a Wisdom saving throw or be frightened.",
        )
        self.assertEqual(got, [{}] * 6)

    def test_what_stands_before_a_trigger_of_its_own_is_not_borrowed(self):
        got = self.details("Once per turn, when your lantern burns somebody, they start to glow. A glowing creature must succeed on a Constitution saving throw or take 1d6 radiant damage.\n\n"
                           "When a glowing creature within 30 feet of you makes a saving throw, you can use your reaction to dim its luck.")
        self.assertEqual(got, [{"range": "30 feet"}])
        self.assertEqual(self.details("You sing to a creature within 30 feet of you. It must succeed on a Wisdom saving throw or be charmed. You do this as a bonus action."),
                         [{"range": "30 feet", "save": {"ability": "wis", "dc": "spell"}, "conditions": ["charmed"]}])

    def test_damage_of_some_or_of_a_later_moment(self):
        lead = "As an action, choose one creature within 30 feet. "
        got = self.details(lead + "If it is undead, it takes 2d8 radiant damage instead.", lead + "For 1 minute, whenever it speaks, it takes 1d8 psychic damage.", lead + "It takes 1d8 psychic damage.")
        self.assertEqual([g.get("expectedDamage") for g in got], [None, None, 4.5])

    def test_another_action_is_another_deed(self):
        got = self.details(
            "As a bonus action, you hum. Additionally, when a creature within 30 feet of you falls, you can use your reaction to move up to 30 feet towards it and knock it prone.",
            "As a bonus action, you can put up or take down a sail; and your oar strike now deals 1d6 bludgeoning damage.",
        )
        self.assertEqual(got, [{}, {}])
        # To keep it up is no other deed.
        got = self.details("As an action, one creature within 30 feet must succeed on a Wisdom saving throw or be charmed. While it is charmed, you can use your action to sustain this effect. Once the song is over, the target takes 2d10 psychic damage.")
        self.assertEqual(got[0].get("expectedDamage"), 11)

    def test_a_name_of_its_own_is_another_power(self):
        lead = "As an action, you open your third eye in a cone. "
        got = self.details(
            lead + "\n\n**Salt Eye.** Spells fail in the cone.\n\n**Storm Eye.** A creature in the cone must succeed on a Charisma saving throw or be frightened of you.",
            lead + "\n\n**Effect.** A creature in the cone must succeed on a Charisma saving throw or be frightened of you.\n\n**Range.** The cone is 30 feet long.",
        )
        self.assertEqual(got, [{}, {"save": {"ability": "cha", "dc": "spell"}, "conditions": ["frightened"]}])

    def test_what_a_called_thing_does_is_its_own(self):
        got = self.details("As an action, you conjure a gull of glass. The gull can fly and force a creature to make a Strength saving throw or be knocked prone.",
                           "As an action, you conjure a gull of glass. It bursts, and each creature within 10 feet of it must succeed on a Dexterity saving throw or be knocked prone.")
        self.assertEqual([g.get("conditions") for g in got], [None, ["prone"]])

    def test_an_area_in_other_words(self):
        got = self.details("As an action, you ring the drowned bell. Each undead within 30 feet must make a Wisdom saving throw.",
                           "As an action, you spit brine. Creatures in a 15-foot cone must make a Dexterity saving throw, taking 2d6 cold damage on a failure.",
                           "As an action, you spit brine. One creature within 15 feet must make a Dexterity saving throw.")
        self.assertEqual([g.get("aoe") for g in got], [True, True, None])

    def test_the_dc_may_stand_anywhere(self):
        got = self.details("As an action, you call the tide. Each creature within 20 feet of you must make a Strength saving throw. On a failure, it takes 2d8 cold damage. When you cast a spell, you hum. "
                           "The save DC equals 8 + your proficiency bonus + your Wisdom modifier.")
        self.assertEqual(got[0]["save"], {"ability": "str", "dc": "wis"})

    def test_a_limit_behind_the_next_deed_is_still_a_limit(self):
        got = read("As a bonus action, you ring your bell. When you cast a spell, you may ring it again. You can't ring the bell more than twice before you finish a rest at sea.")[0]
        self.assertEqual([e for e in got["on"] if e["type"] in BUTTONS], [])


@unittest.skipUnless(NODE, "needs node")
class WhoIsMoved(unittest.TestCase):
    def feet(self, *texts):
        return [next(e.get("forcedMove") for e in g["on"] if e["type"] in BUTTONS) for g in read(*texts)]

    def test_only_somebody_else(self):
        self.assertEqual(self.feet(
            "As a bonus action, you can move the kite up to 30 feet.",
            "As a bonus action, you can move up to 30 feet toward a creature.",
            "As a bonus action, you leap. Your speed increases by 10 feet, and you moved 20 feet already.",
            "As a bonus action, you can pull your hound 15 feet back to you.",
            "When a creature misses you, you can use your reaction to move 5 feet along the rail.",
        ), [None] * 5)

    def test_a_foe_who_is(self):
        self.assertEqual(self.feet(
            "As an action, you pull a creature within 30 feet 10 feet closer to you.",
            "As an action, you choose a creature within 30 feet. You can move it up to 15 feet.",
            "As an action, one creature within 30 feet must succeed on a Strength saving throw or be pushed 20 feet away.",
            "As an action, one creature within 30 feet must succeed on a Strength saving throw or take 2d6 cold damage and be shoved 5 feet.",
        ), [10, 15, 20, 5])

    def test_dice_that_give_hit_points_are_no_damage(self):
        got = read("As an action, you cut your palm and lose hit points equal to your level. Each creature of your choice within 30 feet gains temporary hit points equal to 1d4 + what you lost.",
                   "As an action, you throw a shell. Each creature within 30 feet takes 1d4 cold damage.")
        self.assertEqual([[(e.get("expectedDamage"), e.get("aoe")) for e in g["on"] if e["type"] == "action_option"] for g in got], [[(None, None)], [(2.5, True)]])


@unittest.skipUnless(NODE, "needs node")
class Menus(unittest.TestCase):
    def named(self, name, text, cls="fighter"):
        [rows] = whole([name, 7, text], cls=cls)
        return [r[0] for r in rows if r[2]], [r[0] for r in rows if not r[2]]

    def test_a_list_of_upgrades_is_offered(self):
        text = ("Brass Lung\n\nAs an action, you can breathe steam without a flask. Once you use this gadget, you can't use it again until you finish a short or long rest.\n\n"
                "Copper Heel\n\nWhen a creature misses you, you can use your reaction to kick it.")
        on, off = self.named("Upgrades", text)
        self.assertEqual(on, [])
        self.assertIn("resource", off)
        # Without a word that it is a list, two powers under two names are two powers.
        self.assertIn("action_option", self.named("Ways of the Forge", text.replace(" gadget", " feature"))[0])

    def test_a_word_of_what_is_needed_makes_it_a_list(self):
        text = "Brass Lung Prerequisite: Iron Rib\n\nYou have resistance to fire damage.\n\nCopper Heel Prerequisite: Brass Lung\n\nYou have resistance to cold damage."
        self.assertEqual(self.named("Works of the Forge", text)[0], [])

    def test_the_gift_of_one_chosen_tide(self):
        text = "The tide you chose hands you a gift.\n\n**Gift of the Ebb.** You learn the Light cantrip.\n\n**Gift of the Flood.** You learn the Mending cantrip."
        self.assertEqual(self.named("Tidal Favor", text), ([], ["always_prepared_spells"] * 2))
        self.assertEqual(len(self.named("Tidal Favor", text.replace("The tide you chose hands you a gift.", "You gain the following benefits."))[0]), 2)


@unittest.skipUnless(NODE, "needs node")
class PoolsAndPrices(unittest.TestCase):
    def pools(self, *texts, **more):
        return [[(e["max"], e["recharge"]) for e in g["on"] if e["type"] == "resource"] for g in read(*texts, **more)]

    def test_a_pool_takes_its_steps(self):
        self.assertEqual(self.pools(
            "You can use this feature once. From 6th level on, you can use your Gift of Tests feature twice, and from 14th level on three times between rests. You regain all expended uses when you finish a short or long rest.",
            "You have two uses of this feature, and you regain all expended uses when you finish a long rest. You have three uses from 6th level, and four from 14th.",
            "You can use this feature once per long rest. At 9th level, you can use it twice.", level=3),
            [[([[3, 1], [6, 2], [14, 3]], "short")], [([[3, 2], [6, 3], [14, 4]], "long")], [([[3, 1], [9, 2]], "long")]])

    def test_steps_nobody_can_read_are_said(self):
        got = read("As a bonus action, you ring the bell. You can use this feature twice, and you regain all expended uses when you finish a long rest. The number of uses increases at 9th level by as many as your bells.", level=3)[0]
        self.assertEqual((got["on"], got["off"]), ([], ["action_option", "resource"]))
        # The level of a slot is no step.
        self.assertEqual(self.pools("As a bonus action, you ring the bell. Once you use this feature, you can't use it again until you finish a long rest, unless you pay with a spell slot of 3rd level or higher.", level=3), [[("1", "long")]])

    def test_a_limit_of_a_thing_makes_no_pool(self):
        got = read("When you take damage, you can use your reaction to expend a lit salt lamp to reduce the damage by 1d8. Once a salt lamp has been expended, you can't light it again until you finish a long rest.")[0]
        self.assertEqual([e["type"] for e in got["on"]], ["reaction_option"])
        self.assertEqual(got["on"][0]["cost"], {"resource": "Lit Salt Lamps", "amount": 1})

    def test_what_brings_a_use_back_costs_none(self):
        got = read("You can quicken a spell. Once you use this feature, you must finish a long rest before you can use it again. Before that, you can use your bonus action to roll a d20 and, on a 15 or more, regain the use of this feature.",
                   "You can use your bonus action to quicken a spell. Once you use this feature, you must finish a long rest before you can use it again.")
        self.assertEqual([[e.get("cost") for e in g["on"] if e["type"] == "action_option"] for g in got], [[None], [OWN]])

    def test_a_fixed_price_is_on_the_button(self):
        got = read("As a bonus action, you cheer on a friend within 60 feet and give it one of your unexpended salt dice.",
                   "As a bonus action, you cheer on a friend within 60 feet and give it one of your shirts.")
        self.assertEqual([[e.get("cost") for e in g["on"] if e["type"] == "action_option"] for g in got], [[{"resource": "Salt Dice", "amount": 1}], [None]])
        got = read("When a creature hits you, you can use your reaction and 15 points of your Lay on Hands to stay on your feet.", cls="paladin")[0]
        self.assertEqual(got["on"][0]["cost"], {"resource": "Lay On Hands", "amount": 15})

    def test_a_critical_hit_is_not_any_hit(self):
        got = read("When a creature hits you with a critical hit, you can use your reaction to stay on your feet.", "When a creature hits you, you can use your reaction to stay on your feet.")
        self.assertEqual([g["on"][0]["trigger"] for g in got], ["other", "hit_by_attack"])

    def test_plain_words_for_a_number_of_uses(self):
        self.assertEqual(self.pools(
            "You can use this feature once, regaining its use after a short or long rest.",
            "You learn the Fly spell. You can cast it once between long rests for free.",
            "You can whistle up a gale. You can use this feature again after a short or long rest.",
            "You can set a number of snares equal to your Wisdom modifier (minimum of 1), and you regain all expended snares when you finish a long rest.",
            "You gain a number of Tide Marks equal to your Charisma modifier. These Tide Marks recharge after a long rest.",
            "You can befriend a number of gulls equal to your Wisdom modifier."),
            [[("1", "short")], [("1", "long")], [("1", "short")], [("wis", "long")], [("cha", "long")], []])


@unittest.skipUnless(NODE, "needs node")
class ListsOfSpells(unittest.TestCase):
    TABLE = "\n\n| Cleric Level | Spells |\n|---|---|\n| 3rd | Bane, Bless |\n| 5th | Fly, Haste |"

    def lists(self, *features, name="Tide Warden", table=None, heading=None):
        return ask("""
const { suggestAll, isOn } = await import(app + 'homebrew/mapping.js');
const { feature } = await import(app + 'homebrew/reader.js');
const brew = { class: 'cleric', name: '%s', features: %s.map(([n, l, t]) => feature(n, t, l)), ...(%s ? { spellTable: { byLevel: %s, heading: %s } } : {}) };
console.log(JSON.stringify(suggestAll(brew).features.map((f) => f.suggestions.filter((s) => s.effect.type === 'always_prepared_spells').map((s) => isOn(s)))));
""" % (name, json.dumps(features), json.dumps(table), json.dumps(table), json.dumps(heading)))

    def test_a_table_under_the_name_of_another_is_offered(self):
        self.assertEqual(self.lists(["Conclave Spells", 3, "**Ash Hunter Spells.**" + self.TABLE]), [[False]])
        for head in ("Tide Warden Spells", "Warden Spells", "Domain Spells", "Conclave Spells"):
            with self.subTest(head=head):
                self.assertEqual(self.lists(["Conclave Spells", 3, f"**{head}.**" + self.TABLE]), [[True]])

    def test_a_list_hangs_on_what_speaks_of_it(self):
        table = {"3": ["Bane", "Bless"], "5": ["Fly", "Haste"]}
        steel, power = ["Steel Skin", 3, "You gain proficiency with heavy armor."], ["Ringing Spell", 6, "When you cast a spell, it rings."]
        words = ["Song of the Tide", 3, "The songs you know keep some spells prepared, and the domain spells table shows them."]
        self.assertEqual(self.lists(steel, power, words, table=table), [[], [], [True]])
        self.assertEqual(self.lists(steel, power, table=table), [[False], []], "nobody says whose it is")
        self.assertEqual(self.lists(steel, words, table=table, heading="Ash Hunter Spells"), [[], [False]])


@unittest.skipUnless(NODE, "needs node")
class PlainRules(unittest.TestCase):
    def on(self, *texts, **more):
        return [g["on"] for g in read(*texts, **more)]

    def test_speed_in_other_words(self):
        fast = [{"type": "speed_bonus", "value": 5}]
        self.assertEqual(self.on("Your base movement speed increases by 5 feet.", "Your movement speed increases by 5 feet.", "While you sing, your movement speed increases by 5 feet.", "Your hound's movement speed increases by 5 feet."), [fast, fast, [], []])

    def test_what_cannot_be_done_to_the_hero(self):
        def free(*names):
            return [{"type": "condition_immunity", "conditions": list(names)}]
        self.assertEqual(self.on("You can't be frightened or possessed.", "You can't be grappled or restrained against your will.", "You and your allies within 15 feet of you can't be forcibly restrained while you're conscious.",
                                 "Your allies within 15 feet of you can't be charmed.", "While you sing, you can't be charmed.", "You can't be possessed."),
                         [free("Frightened"), free("Grappled", "Restrained"), free("Restrained"), [], [], []])
        got = read("You have immunity to either the poisoned or prone condition (your choice).")[0]
        self.assertEqual((got["on"], got["off"]), ([], ["condition_immunity"]))

    def test_a_reminder_for_a_plain_deed(self):
        got = self.on("You can use a bonus action on your turn to hum a scale.", "You can take a reaction when you're the target of an attack to duck.",
                      "You have a bonus action you can take to whistle.", "The gull has a bonus action it can take to whistle.")
        self.assertEqual([[e.get("type") for e in g] for g in got], [["action_option"], ["reaction_option"], ["action_option"], []])
        self.assertEqual(got[1][0]["trigger"], "targeted_pre_roll")

    def test_twice_the_bonus_for_one_skill(self):
        got = self.on("You add twice your proficiency bonus to any Intelligence (Nature) check you make.", "Your proficiency bonus is doubled for Stealth checks you make.", "You add your proficiency bonus to any Intelligence (Nature) check you make.")
        self.assertEqual([[(e["from"], e["only"]) for e in g if e["type"] == "choice"] for g in got], [[("expertise", ["nature"])], [("expertise", ["stealth"])], []])

    def test_more_skills_at_later_levels(self):
        text = "You gain proficiency with one of the following skills of your choice: Medicine, Performance, and Survival. You gain one more skill from the same list at 6th and 11th level."
        got = self.on(text, level=3)[0]
        self.assertEqual([(e["choose"], e["values"], e.get("minLevel")) for e in got], [(1, ["Medicine", "Performance", "Survival"], lvl) for lvl in (None, 6, 11)])

    def test_a_skill_of_a_later_level_is_not_asked_before_it(self):
        got = ask("""
const { brewSkills } = await import(app + 'core/feats.js');
const f = { name: 'Lore', text: 'You gain a skill.' };
console.log(JSON.stringify(brewSkills('x', [f], 0, [{ type: 'proficiency', kind: 'skill', values: [], choose: 1 }, { type: 'proficiency', kind: 'skill', values: [], choose: 1, minLevel: 6 }]).map((e) => e.count)));""")
        self.assertEqual(got, [[[1, 1]], [[6, 1]]])

    def test_weapons_beside_a_choice_of_skills(self):
        got = self.on("You gain proficiency with improvised weapons and in your choice of Acrobatics or Stealth.")[0]
        self.assertEqual([(e["kind"], e["values"], e.get("choose")) for e in got], [("weapon", ["Improvised weapons"], None), ("skill", ["Acrobatics", "Stealth"], 1)])


if __name__ == "__main__":
    unittest.main()
