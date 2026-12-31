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
            "You brew a paste. Your ally carries the pot, and they may smear some on as an action.",
            "The ash hangs in the air for 1 minute. You can dismiss it as a bonus action.",
            "The veil stays until you stop it (this needs no hand) or as a bonus action.",
        )
        self.assertEqual([[e for e in g["on"] if e["type"] in BUTTONS] for g in got], [[], [], [], []])
        kept = read(
            "You call a stone hound. It waits for your word. You can use a bonus action to send it running.",
            "As an action, you fill the air with ash. You can dismiss it as a bonus action.",
            "As an action, you drift up to 30 feet. Your wisp can use its reaction to burn a creature for 1d4 fire damage.",
            "As an action, you throw a flask at a creature within 30 feet. The flask deals 2d6 fire damage.",
        )
        self.assertEqual([(b["action"], b.get("expectedDamage")) for b in map(self.button, kept)],
                         [("bonus", None), ("action", None), ("action", None), ("action", 7)])

    def test_who_does_it_when_the_words_go_another_way(self):
        burst = "Each creature within 10 feet of you must make a Dexterity saving throw against your spell save DC or take 2d6 fire damage."
        # Passive, or the deed of what the hero wields; "force" and "let" with the hero before them; letting go with something that comes of it.
        for text, action in (
            ("The jar can be thrown as an action. " + burst, "action"), ("This blow can be struck as a bonus action.", "bonus"), ("The wearer can leap 30 feet as a bonus action.", "bonus"),
            ("You swing your mace. The mace can release a wave as a bonus action. " + burst, "bonus"),
            ("You can force a foe within 30 feet to dance as an action. " + burst, "action"), ("You can order your hound to bark as a bonus action.", "bonus"),
            ("You can cause the floor to shake as an action. " + burst, "action"), ("You can let your shadow slip away as a bonus action.", "bonus"),
            ("You can release this heat as an action, dealing 2d6 fire damage to a creature within 30 feet.", "action"), ("You hold a flame. You can release it as an action. " + burst, "action"),
            ("You can drop your shield as a bonus action to leap 10 feet.", "bonus"), ("As an action, you can end your fear and run 10 feet.", "action"),
            ("You can end the halo as an action to deal 3d6 radiant damage to a creature within 30 feet.", "action"),
        ):
            with self.subTest(text=text):
                self.assertEqual(self.button(read(text)[0])["action"], action)
        # Nobody says whose it is: offered, and not lost.
        for text in ("You own a stone cat. The cat can leap 20 feet as a bonus action.", "You can let an ally within 30 feet leap 10 feet as a bonus action."):
            with self.subTest(text=text):
                got = read(text)[0]
                self.assertEqual((got["on"], got["off"]), ([], ["action_option"]))
        # And these are still another's, or only an end.
        for text in ("The paste can be eaten by an ally as an action.", "The horn lets the hound charge as an action.", "You hold a creature in your fist. You can release it as a bonus action.",
                     "A mist hangs over you. It can be ended as a bonus action.", "You wear the skin of a wolf. You can end this form as a bonus action and return to your own shape."):
            with self.subTest(text=text):
                self.assertEqual(read(text)[0], {"on": [], "off": []})

    def test_the_dc_of_the_heros_own_save_is_not_the_foes(self):
        foe = "As an action, one creature within 30 feet must make a Wisdom saving throw{} or be charmed. "
        own = "You must make a DC 11 Constitution saving throw or fall asleep."
        got = read(foe.format(" against your spell save DC") + own, foe.format("") + own, foe.format(" (DC 14)") + own, foe.format("") + "The save DC equals 8 + your proficiency bonus + your Charisma modifier. " + own,
                   "As an action, you must make a DC 12 Constitution saving throw. One creature within 30 feet must make a Wisdom saving throw against your spell save DC or be charmed.")
        self.assertEqual([self.button(g)["save"] for g in got], [{"ability": "wis", "dc": dc} for dc in ("spell", "spell", 14, "cha", "spell")])

    def test_what_follows_the_numbers_of_a_beast_is_the_heros(self):
        beast = "You gain a wisp.\n\n**Red Wisp**\n*Tiny fey, unaligned*\n\n**Armor Class** 12\n**Hit Points** 5\n**Speed** 30 ft.\n\n**Keen.** The wisp has advantage on Perception checks.\n\n**Zap.** *Melee Spell Attack:* +5 to hit. *Hit:* 1d6 fire damage.\n\n"
        warm = [{"type": "resistance", "types": ["fire"]}]
        got = read(beast + "You have resistance to fire damage.", beast + "**Warm Hands.** You have resistance to fire damage.", beast + "**Warm Hands**\n\nYou have resistance to fire damage.", beast)
        self.assertEqual([g["on"] for g in got], [warm, warm, warm, []])

    def test_a_blade_of_light_strikes_for_the_hero(self):
        got = read("As a bonus action, you conjure a hammer. The hammer makes a melee spell attack against a creature within 5 feet of it, dealing 1d8 force damage on a hit.",
                   "As a bonus action, you call a wolf. The wolf makes a melee attack against a creature within 5 feet of it, dealing 1d8 piercing damage on a hit.",
                   "As an action, each creature within 15 feet of your space takes 1d8 cold damage.", "As an action, each creature within 15 feet of your hound takes 1d8 cold damage.")
        self.assertEqual([(b.get("expectedDamage"), b.get("range")) for b in map(self.button, got)], [(4.5, None), (None, None), (4.5, "15 feet"), (4.5, None)])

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

    def test_a_heading_alone_makes_no_list(self):
        fire, cold = "You have resistance to fire damage.", "You have resistance to cold damage."
        got = read(f"You learn from old **Muttered Invocations**. {fire}", f"{fire} You can apply this modification to your armor during a long rest.",
                   f"**Dawn.** {fire}\n\n**Effect.** You can't be charmed.\n\n**Dusk.** {cold}\n\n**Effect.** Your speed increases by 5 feet.\n\n**Night.** You can't be frightened.",
                   f"**Flour Skin.** 3rd-level feature\n\n{fire}", f"**The Miller.** 2nd-level pact\n\n**Flour Skin.** {fire}")
        self.assertEqual([(len(g["on"]), len(g["off"])) for g in got], [(1, 0), (1, 0), (5, 0), (1, 0), (0, 1)])

    def test_a_limit_for_one_target_is_none_of_the_button(self):
        for text in ("As a bonus action, you glare at a foe within 30 feet. You can't glare at the same foe again until you finish a long rest.",
                     "As an action, you mend a creature you touch. You can't mend that creature again until you finish a short rest.",
                     "As an action, you hum at a beast within 30 feet. If it runs, you can't soothe it again until you finish a long rest.",
                     "As an action, you hum at a beast within 30 feet. You must finish a long rest before you soothe that beast again.",
                     "As an action, you mend a creature you touch. You can't use this feature on that creature again until it finishes a long rest.",
                     "As an action, you hex a foe within 30 feet. It can't be affected by this again until dawn."):
            with self.subTest(text=text):
                got = read(text)[0]
                self.assertEqual((self.button(got).get("cost"), len(got["on"]), got["off"]), (None, 1, []))
        # Said of a thing or of what is called, it is the limit of the button.
        got = read("As an action, you ring the bell at a creature within 30 feet. You can't ring it again until you finish a long rest.",
                   "As a bonus action, you summon a spirit within 30 feet. You can't summon the spirit again until you finish a long rest.",
                   "As an action, you hex a foe within 30 feet. You can't hex the same foe again until you finish a long rest. Once you use this feature, you can't use it again until you finish a short rest.",
                   "As an action, you soothe a beast within 30 feet. You can't soothe a beast again until you finish a long rest.")
        self.assertEqual([self.button(g).get("cost") for g in got], [OWN] * 4)
        # A shape of a beast is no beast that is met.
        for text in ("As an action, you take the shape of a bear. You can't turn into the beast again until you finish a long rest.", "As an action, you change your shape. You can't change shape again until the next dawn."):
            with self.subTest(text=text):
                got = read(text)[0]
                self.assertTrue("action_option" in got["off"] or self.button(got).get("cost") == OWN, got)

    def test_a_limit_told_of_the_thing_is_not_lost(self):
        ring = "As an action, you ring the bell and each creature within 30 feet takes 2d6 thunder damage. "
        for text in ("It can't be used again until the next dawn.", "Once rung, it can't be rung again until dawn.", "It can't move, and you can't use this feature again until the next dawn."):
            with self.subTest(text=text):
                self.assertEqual(read(ring + text)[0], {"on": [], "off": ["action_option"]})

    def test_a_rest_or_a_moment_that_limits_nothing(self):
        for text in ("As an action, you mark a stone. Only you can see the mark until you finish a long rest.", "As an action, you bind a word. You can only have one such word at a time, and it stays until you finish a long rest.",
                     "As an action, you paint a glyph. You can't have more than one glyph at a time, and it fades after you finish a long rest.", "As a bonus action, you hum. The kind of tune can be changed only after a long rest.",
                     "As an action, you can spend a moment staring at a creature within 30 feet."):
            with self.subTest(text=text):
                got = read(text)[0]
                self.assertEqual((self.button(got).get("cost"), got["off"]), (None, []))

    def test_a_count_by_a_level_that_is_none_of_the_class(self):
        hum = "As a bonus action, you hum. You can do so a number of times equal to your {} level, and you regain all expended uses when you finish a long rest."
        got = read(*[hum.format(w) for w in ("fighter", "ferryman", "exhaustion", "spell")])
        self.assertEqual([(len(g["on"]), g["off"]) for g in got], [(2, []), (2, []), (0, ["action_option"]), (0, ["action_option"])])

    def test_a_further_price_is_not_the_price_of_the_button(self):
        throw = "As an action, you throw a stone at a creature within 30 feet, dealing 1d8 bludgeoning damage. "
        got = read(throw + "You can expend one ember die to add its roll to the damage.", throw + "You can also spend 1 ember point to push it 10 feet.", "As a bonus action, you leap 10 feet. You can spend 1 ember point to leap 30 feet instead.",
                   "As an action, you call on the embers. You can expend one ember die to deal 2d6 fire damage to a creature within 30 feet.")
        self.assertEqual([(b.get("cost"), b.get("forcedMove")) for b in map(self.button, got)], [(None, None)] * 3 + [({"resource": "Ember Dice", "amount": 1}, None)])

    def test_a_button_has_its_limit(self):
        hum = "As a bonus action, you hum. "
        got = read(
            hum + "Once you use this feature, you can't use it again until you finish a long rest.",
            hum + "You can do this a number of times equal to your Wisdom modifier (minimum of once), regaining all uses on a long rest.",
            hum + "Once you use it, you can't do so again until you finish a long rest, unless you expend a spell slot of 3rd level or higher.",
            hum + "Once you have used this feature, you have to complete a short or long rest to get back the use of it.",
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
            "As an action, you can expend a torch to hum.",
            "As an action, you can expend a berry to hum.",
        )
        self.assertEqual([self.button(g).get("cost") for g in got],
                         [{"resource": "Ember Dice", "amount": 1}, {"resource": "Tide Points", "amount": 2}, {"resource": "Charged Shells", "amount": 1}, None, {"resource": "Ember Song", "amount": 1},
                          {"resource": "Torches", "amount": 1}, {"resource": "Berries", "amount": 1}])

    def test_a_reaction_to_one_kind_of_attack_does_not_answer_all(self):
        got = read(
            "When you are hit by a ranged attack, you can use your reaction to lower the damage by 1d8.",
            "When a foe within 5 feet hits you with a melee attack, you can use your reaction to halve the damage.",
            "When you are hit by an attack, you can use your reaction to halve the damage.",
            "When you are hit by an attack, you can use your reaction to deal 2d6 thunder damage to the attacker.",
            "When you take fire damage, you can use your reaction to halve it.",
            "When you are hit by a melee or ranged attack, you can use your reaction to halve the damage.",
            "When a creature hits you with a ranged or melee weapon attack, you can use your reaction to halve the damage.",
            "When you are hit by a weapon or spell attack, you can use your reaction to halve the damage.",
            "When you are hit by a melee or ranged spell attack, you can use your reaction to halve the damage.",
        )
        self.assertEqual([(b["trigger"], b.get("damageTypes")) for b in map(self.button, got)],
                         [("other", None), ("other", None), ("hit_by_attack", None), ("hit_by_attack", None), ("takes_damage", ["fire"])] + [("hit_by_attack", None)] * 3 + [("other", None)])

    def test_dice_that_grow_with_the_hero_are_not_fixed_at_an_example(self):
        got = read("As an action, you throw a shard at a creature within 60 feet, dealing d6s of cold damage equal to your proficiency bonus. For example, at 5th level it deals 3d6 cold damage.",
                   "As an action, you throw a shard at a creature within 60 feet, dealing 3d6 cold damage.")
        self.assertEqual([self.button(g).get("expectedDamage") for g in got], [None, 10.5])


@unittest.skipUnless(NODE, "needs node")
class SpellLists(unittest.TestCase):
    def lists(self, text, **more):
        return [(b, on) for t, b, on, _ in whole(["Hearth Spells", 3, text], **more)[0] if t == "always_prepared_spells"]

    def test_names_that_ran_together_are_parted_and_marks_dropped(self):
        table = "You always have these prepared.\n\n| Cleric Level | Spells |\n|---|---|\n| 3rd | Silence Fire Bolt, XQ Fly |\n| 5th | Haste., Ashen Lullaby |"
        self.assertEqual(self.lists(table), [({"3": ["Silence", "Fire Bolt", "Fly"], "5": ["Haste", "Ashen Lullaby"]}, True)])

    def test_two_short_names_side_by_side_may_be_one_of_the_pages_own(self):
        table = "You always have these prepared.\n\n| Cleric Level | Spells |\n|---|---|\n| 3rd | Light Shield, Bane |\n| 5th | Web Command, Fly |"
        self.assertEqual(self.lists(table), [({"3": ["Light Shield"], "5": ["Web Command"]}, False), ({"3": ["Bane"], "5": ["Fly"]}, True)])

    def test_a_column_of_spell_levels_names_no_spell(self):
        self.assertEqual(self.lists("You give up blood.\n\n| Cleric Level | Max. Level of a Spell |\n|---|---|\n| 3rd | 2nd |\n| 5th | 3rd |"), [])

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

    def test_a_score_that_passes_or_sinks_is_not_taken(self):
        got = read("After you drink the brew, your Strength score increases to 23 if it is lower.", "While you wear the belt, your Strength score becomes 23 if it is lower.", "Your Charisma score changes to 10 if it is higher than 10.",
                   "Your Strength score becomes 19 unless it is already higher.")
        self.assertEqual([(len(g["on"]), g["off"]) for g in got], [(0, ["ability_set"]), (0, ["ability_set"]), (0, []), (1, [])])


if __name__ == "__main__":
    unittest.main()
