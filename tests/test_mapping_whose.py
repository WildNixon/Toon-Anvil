"""Whose words they are: what homebrew/mapping.js puts on the hero, and what it leaves with others.

A limit that ends an effect, a deed of a companion, one of several things to choose
from and a price nobody can read must not become a rule that is simply on. Each cause
is tried both ways: beside it stands a true gift, which has to stay. Every sentence
here is our own.
"""
from __future__ import annotations

import json
import unittest

from tests.test_items import NODE, ask
from tests.test_mapping_words import READ
from tests.test_priced_rules import SHEET

OWN = {"resource": "Gift of Tests", "amount": 1}
BUTTONS = ("action_option", "reaction_option")


def read(*texts, cls="fighter", level=7):
    """Each text as { on, off }, with the saving throws and the kind of action."""
    script = READ.replace("action, save, ...rest", "...rest").replace(
        "CASES", json.dumps([[cls, level, t] for t in texts]), 1)
    out = ask(script)
    for got in out:
        got["on"] = [{k: v for k, v in e.items() if v is not None} for e in got["on"]]
    return out


def whole(*features, table=None, cls="cleric"):
    """What is taken and offered of [name, level, text] read together, with the spells the app has."""
    return ask("""
const { suggestAll, isOn } = await import(app + 'homebrew/mapping.js');
const { feature } = await import(app + 'homebrew/reader.js');
const all = await (await fetch(app + 'data/compendium/spells.json')).json().catch(() => null);
const spells = all.spells || all;
const brew = { class: '%s', name: 'X', features: %s.map(([n, l, t]) => feature(n, t, l)), ...(%s ? { spellTable: { byLevel: %s } } : {}) };
console.log(JSON.stringify(suggestAll(brew, { spells }).features.map((f) => f.suggestions.map((s) => [s.effect.type, s.effect.byLevel ?? null, isOn(s), s.evidence]))));
""" % (cls, json.dumps(features), json.dumps(table), json.dumps(table)))


@unittest.skipUnless(NODE, "needs node")
class Whose(unittest.TestCase):
    def button(self, got):
        found = [e for e in got["on"] if e["type"] in BUTTONS]
        self.assertEqual(len(found), 1, got)
        return found[0]

    def test_what_ends_an_effect_is_not_laid_on_a_foe(self):
        got = read(
            "As a bonus action, you mark a creature within 60 feet. The mark lasts for 1 hour or until you become incapacitated.",
            "As a bonus action, you wrap yourself in smoke. It ends early if you are blinded, or if you fall unconscious.",
            "As an action, one creature within 30 feet must succeed on a Wisdom saving throw or be frightened of you. The effect ends early if you are incapacitated.",
            "As an action, one creature within 30 feet must succeed on a Strength saving throw or be knocked prone.",
        )
        self.assertEqual([self.button(g).get("conditions") for g in got], [None, None, ["frightened"], ["prone"]])

    def test_a_dc_told_in_words_is_that_dc(self):
        lead = "As an action, one creature within 30 feet must make a Constitution saving throw "
        got = read(
            lead + "(DC 8 + your proficiency bonus + your Strength modifier) or be poisoned.",
            lead + "against a DC equal to 8 + your proficiency bonus + your Charisma modifier or be poisoned.",
            lead + "against your spell save DC or be poisoned.",
            lead + "or be poisoned.",
        )
        self.assertEqual([self.button(g)["save"]["dc"] for g in got], ["str", "cha", "spell", "spell"])
        self.assertEqual(self.button(read("As an action, one creature within 30 feet must make a DC 14 Dexterity saving throw or be knocked prone.")[0])["save"],
                         {"ability": "dex", "dc": 14})

    def test_the_sheet_says_the_dc_that_was_read(self):
        got = ask(SHEET + """
const of = (dc) => hero('wizard', [{ type: 'action_option', name: 'Cinder', action: 'action', save: { ability: 'con', dc } }])[1].actions.find((a) => a.name === 'Cinder').saveDc;
console.log(JSON.stringify([of('str'), of('spell'), of(17)]));
""")
        self.assertEqual(got, [14, 11, 17])

    def test_a_deed_of_another_is_no_button_of_the_hero(self):
        got = read(
            "You call a stone hound. As an action, the hound bites a creature within 5 feet for 1d8 piercing damage.",
            "You brew a paste. You can hand it to an ally and they can apply it as an action.",
            "The ash hangs in the air for 1 minute. You can dismiss it as a bonus action.",
            "The veil stays until you end it (no action required) or as a bonus action.",
        )
        self.assertEqual([[e for e in g["on"] if e["type"] in BUTTONS] for g in got], [[], [], [], []])
        kept = read(
            "You call a stone hound. It takes its turn after yours. You can use a bonus action to command it.",
            "As an action, you fill the air with ash. You can dismiss it as a bonus action.",
            "As an action, you drift up to 30 feet. Your wisp can use its reaction to burn a creature for 1d4 fire damage.",
            "As an action, you throw a flask at a creature within 30 feet. The flask deals 2d6 fire damage.",
        )
        self.assertEqual([(b["action"], b.get("expectedDamage")) for b in map(self.button, kept)],
                         [("bonus", None), ("action", None), ("action", None), ("action", 7)])

    def test_a_limit_of_one_part_stays_with_that_part(self):
        got = read(
            "**Ember.** As an action, you throw fire at a creature within 60 feet for 2d6 fire damage.\n\n"
            "**Frost.** As a bonus action, you freeze the ground within 10 feet. Once you use Frost, you can't use it again until you finish a short rest.")[0]
        self.assertEqual([(e["action"], e.get("cost"), e.get("range")) for e in got["on"] if e["type"] == "action_option"],
                         [("action", None, "60 feet"), ("bonus", {"resource": "Frost", "amount": 1}, "10 feet")])

    def test_one_of_several_is_offered_and_all_of_them_are_taken(self):
        bullets = "\n\n- You have resistance to fire damage.\n\n- You have advantage on Dexterity saving throws."
        two = ["resistance", "advantage_rule"]
        got = read("Choose one of the following features." + bullets, "You gain one of the following benefits." + bullets, "You gain the following benefits." + bullets,
                   "**Ember Gifts.** You learn two of the following gifts.\n\n**Warm Skin.** You have resistance to fire damage.\n\n**Cinder Step.** As a bonus action, you teleport up to 30 feet.",
                   "**Ember Upgrades.**\n\n**Warm Skin.** You have resistance to fire damage.\n\n**Cinder Step.** As a bonus action, you teleport up to 30 feet.",
                   "**Warm Skin.** You have resistance to fire damage.\n\n**Cinder Step.** As a bonus action, you teleport up to 30 feet.")
        self.assertEqual([[e["type"] for e in g["on"]] for g in got], [[], [], two, [], [], ["resistance", "action_option"]])
        self.assertEqual([g["off"] for g in got[:2]], [two, two])

    def test_a_button_has_its_limit(self):
        hum = "As a bonus action, you hum. "
        got = read(
            hum + "Once you use this feature, you can't use it again until you finish a long rest.",
            hum + "You can do this a number of times equal to your Wisdom modifier (minimum of once), regaining all uses on a long rest.",
            hum + "Once you use it, you can't do so again until you finish a long rest, unless you expend a spell slot of 3rd level or higher.",
            hum + "Once you use this feature, you must take a short or long rest to regain your use of it.",
            hum + "You can use this feature a number of times per long rest equal to your proficiency bonus.",
        )
        self.assertEqual([self.button(g).get("cost") for g in got], [OWN] * 5)
        self.assertEqual([next((e["max"], e["recharge"]) for e in g["on"] if e["type"] == "resource") for g in got],
                         [("1", "long"), ("wis", "long"), ("1", "long"), ("1", "short"), ("pb", "long")])

    def test_a_limit_nobody_can_read_is_offered_and_one_for_a_foe_is_none(self):
        hum = "As a bonus action, you hum. "
        got = read(hum + "Once you use this feature, you can't use it again until the next dawn.", hum + "This feature recharges after a short rest.",
                   hum + "It shares its uses with your other songs, three uses between rests.")
        self.assertEqual([(g["on"], g["off"]) for g in got], [([], ["action_option"])] * 3)
        got = read(hum + "A creature can't benefit from this again until it finishes a long rest.",
                   "As a bonus action, choose a creature within 30 feet. You can't use this on the same creature again for 24 hours.", hum + "Once per turn you may also sing.")
        self.assertEqual([self.button(g).get("cost") for g in got], [None] * 3)

    def test_a_price_in_a_pool_the_app_does_not_know(self):
        got = read(
            "As a bonus action, you can expend one ember die to hum.",
            "As a bonus action, you can spend 2 tide points to hum.",
            "As an action, you expend a charged shell and hum.",
            "As a bonus action, you can spend a minute humming.",
            "As a bonus action, you can expend one use of your Ember Song to hum.",
        )
        self.assertEqual([self.button(g).get("cost") for g in got],
                         [{"resource": "Ember Dice", "amount": 1}, {"resource": "Tide Points", "amount": 2}, {"resource": "Charged Shells", "amount": 1}, None, {"resource": "Ember Song", "amount": 1}])

    def test_a_reaction_to_one_kind_of_attack_does_not_answer_all(self):
        got = read(
            "When you are hit by a ranged attack, you can use your reaction to lower the damage by 1d8.",
            "When a foe within 5 feet hits you with a melee attack, you can use your reaction to halve the damage.",
            "When you are hit by an attack, you can use your reaction to halve the damage.",
            "When you are hit by an attack, you can use your reaction to deal 2d6 thunder damage to the attacker.",
            "When you take fire damage, you can use your reaction to halve it.",
        )
        self.assertEqual([(b["trigger"], b.get("damageTypes")) for b in map(self.button, got)],
                         [("other", None), ("other", None), ("hit_by_attack", None), ("hit_by_attack", None), ("takes_damage", ["fire"])])

    def test_dice_that_grow_with_the_hero_are_not_fixed_at_an_example(self):
        got = read("As an action, you throw a shard at a creature within 60 feet, dealing d6s of cold damage equal to your proficiency bonus. For example, at 5th level it deals 3d6 cold damage.",
                   "As an action, you throw a shard at a creature within 60 feet, dealing 3d6 cold damage.")
        self.assertEqual([self.button(g).get("expectedDamage") for g in got], [None, 10.5])


@unittest.skipUnless(NODE, "needs node")
class SpellLists(unittest.TestCase):
    def lists(self, text, **more):
        return [(b, on) for t, b, on, _ in whole(["Hearth Spells", 3, text], **more)[0] if t == "always_prepared_spells"]

    def test_names_that_ran_together_are_parted_and_marks_dropped(self):
        table = "You always have these prepared.\n\n| Cleric Level | Spells |\n|---|---|\n| 3rd | Silence Darkness, XQ Fly |\n| 5th | Haste., Ashen Lullaby |"
        self.assertEqual(self.lists(table), [({"3": ["Silence", "Darkness", "Fly"], "5": ["Haste", "Ashen Lullaby"]}, True)])

    def test_a_column_of_spell_levels_names_no_spell(self):
        self.assertEqual(self.lists("You give up blood.\n\n| Cleric Level | Maximum Spell Level |\n|---|---|\n| 3rd | 2nd |\n| 5th | 3rd |"), [])

    def test_the_tables_of_other_paths_are_not_mixed_in(self):
        def one(a, b):
            return f"You always have these prepared.\n\n| Cleric Level | Spells |\n|---|---|\n| 3rd | {a} |\n| 5th | {b} |"
        got = whole(["Tide Spells", 3, one("Bane", "Fly")], ["Ash Spells", 3, one("Bless", "Haste")], table={"3": ["Bane", "Bless"], "5": ["Fly", "Haste"]})
        taken = [b for f in got for t, b, on, _ in f if t == "always_prepared_spells" and on]
        self.assertNotIn({"3": ["Bane", "Bless"], "5": ["Fly", "Haste"]}, taken)
        self.assertIn({"3": ["Bane"], "5": ["Fly"]}, taken)


@unittest.skipUnless(NODE, "needs node")
class PlainRules(unittest.TestCase):
    def on(self, *texts, **more):
        return [g["on"] for g in read(*texts, **more)]

    def test_prone(self):
        prone = [{"type": "condition_immunity", "conditions": ["Prone"]}]
        self.assertEqual(self.on("You can't be knocked prone.", "You cannot be knocked prone or pushed against your will.", "While you stand still, you can't be knocked prone."), [prone, prone, []])

    def test_tools_beside_skills(self):
        for text in ("You gain proficiency in the Stealth skill and with cobbler's tools.", "You gain proficiency in Stealth as well as cobbler's tools."):
            self.assertEqual(self.on(text)[0], [{"type": "proficiency", "kind": "skill", "values": ["Stealth"]}, {"type": "proficiency", "kind": "tool", "values": ["Cobbler's Tools"]}])

    def test_a_tool_that_is_still_to_be_chosen_is_offered(self):
        got = read("You gain proficiency in Performance and with one musical instrument of your choice.")[0]
        self.assertEqual(([e["values"] for e in got["on"]], got["off"]), ([["Performance"]], ["proficiency"]))

    def test_a_doubled_bonus_for_one_skill_is_expertise(self):
        got = self.on("You gain proficiency in Stealth. Your proficiency bonus is doubled for any check you make with that skill.", "You gain proficiency in Stealth.")
        self.assertEqual([[(e["from"], e["only"]) for e in g if e["type"] == "choice"] for g in got], [[("expertise", ["stealth"])], []])

    def test_two_attacks_in_any_words(self):
        two = [{"type": "extra_attacks", "value": 2}]
        self.assertEqual(self.on("You can attack twice, instead of once, whenever you take the Attack action.", "When you take the Attack action, you can make two attacks instead of one.",
                                 "You can strike twice as part of the Attack action.", "Once per day, you can attack twice when you take the Attack action."), [two, two, two, []])

    def test_healing_with_a_use(self):
        got = self.on("On your turn, you can use a bonus action to regain hit points equal to 1d10 + your fighter level. You can't use this again until you finish a short or long rest.")[0]
        self.assertEqual(got[0], {"type": "self_help", "gives": "heal", "amount": "1d10 + level", "when": "bonus", "cost": OWN})
        self.assertEqual((got[1]["max"], got[1]["recharge"]), ("1", "short"))

    def test_a_free_cast_has_its_use(self):
        got = self.on("You always have the Fly spell prepared. You can cast it once without a spell slot, and you regain the ability to do so when you finish a long rest.",
                      "You always have the Fly spell prepared.")
        self.assertEqual([[(e["max"], e["recharge"]) for e in g if e["type"] == "resource"] for g in got], [[("1", "long")], []])

    def test_a_score_that_becomes_a_number(self):
        got = self.on("Your Strength score increases to 16 if it is lower than 16.", "When you reach 9th level, your Strength score increases to 16 if it is lower.")
        self.assertEqual(got, [[{"type": "ability_set", "ability": "str", "value": 16}], [{"type": "ability_set", "ability": "str", "value": 16, "minLevel": 9}]])


if __name__ == "__main__":
    unittest.main()
