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
    # said another way
    ("You are immune to poison damage and the poisoned condition.", rule("immunity", types=["poison"]) + rule("condition_immunity", conditions=["Poisoned"])),
    ("While you aren't wearing armor, your Armor Class equals 10 plus your Dexterity modifier plus your Charisma modifier.",
     rule("ac_formula", base=10, ability="dex", secondAbility="cha", allowShield=False, requiresNoArmor=True)),
    ("You have advantage on saving throws against being charmed.", rule("advantage_rule", mode="advantage", on="saving throws", when="(against being charmed)")),
    ("YOU HAVE RESISTANCE TO COLD DAMAGE!", rule("resistance", types=["cold"])),
    ("You've got resistance to cold damage\u2026 The dead know you.", rule("resistance", types=["cold"])),
    ("You have resistance to cold damage \u2014 and you can walk on snow as if it were stone.", rule("resistance", types=["cold"])),
    ("You have a number of uses equal to 1 + your Charisma modifier. You regain all of them after a long rest.", uses("1 + cha")),
    ("You have two uses, and you regain all uses on a long rest.", uses("2")),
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
    "Until the end of your turn, you have advantage on saving throws against poison.",
    "You lose the bell. You have a +2 bonus to Initiative. This bonus ends when you sleep.",
]


COLD = "You have resistance to cold damage. "
SWIFT = "Your speed increases by 10 feet. "
GUARD = "You gain a +1 bonus to AC. "
FROST = "When you hit a creature with a weapon attack, you deal an extra 1d6 cold damage. "
cold, swift, guard = rule("resistance", types=["cold"]), rule("speed_bonus", value=10), rule("ac_bonus", value=1, needsArmor=False)
frost = rule("damage_rider", dice="1d6", damageType="cold", trigger="on_hit")

# A sentence beside the gift that tells a story, tells the uses or is another rule: the gift stays.
BESIDE = [
    (COLD + "The frost of the old pass never quite leaves your bones.", cold),
    (COLD + "Only the oldest shepherds remember why.", cold),
    (COLD + "They say a smith must burn once to learn this.", cold),
    (COLD + "When you breathe out, a thin mist hangs in the air.", cold),
    (COLD + "This gift was handed down by your grandmother.", cold),
    (COLD + "You don't need to wear warm clothing.", cold),
    (COLD + "This resistance works even while you are unconscious.", cold),
    (COLD + "You can hold your breath for up to 1 hour.", cold),
    (COLD + "A creature that ends its turn next to you feels a chill.", cold),
    (COLD + "You can end this glow at any time.", cold),
    (COLD + "At 10th level, you can also breathe frost in a 15-foot cone.", cold),
    (COLD + "When you are reduced to 0 hit points, each creature within 5 feet of you must make a Dexterity saving throw, or it is prone.", cold),
    ("Winter took your home when you were young. " + COLD, cold),
    ("You must have been born in a storm. " + COLD, cold),
    (SWIFT + "You leave no footprints unless you choose to.", swift),
    (SWIFT + "Difficult terrain doesn't cost you extra movement.", swift),
    (GUARD + "Your allies can see the shimmer, but enemies can't.", guard),
    (GUARD + "If a creature within 5 feet of you misses you, it takes 1d4 cold damage.", guard),
    (FROST + "The rime leaves no mark on you.", frost),
    ("You gain proficiency with smith's tools. If you already have it, choose another tool instead.", rule("proficiency", kind="tool", values=["Smith's Tools"])),
    ("You always have the bless spell prepared. This spell doesn't count against the number of spells you can prepare.", rule("always_prepared_spells", byLevel={"3": ["Bless"]})),
]

# And one that takes it back at times: offered, with those words as the reason.
TAKES_BACK = [
    (COLD, "You can only do so near a glacier."), (COLD, "This benefit is lost for 1 hour after you eat hot food."),
    (COLD, "While you wear metal armor, this resistance has no effect."), (COLD, "If you are wearing heavy armor, you don't gain this benefit."),
    (COLD, "The resistance doesn't apply to magical cold."), (COLD, "Your cloak must be on your shoulders."), (COLD, "It works as long as you carry the shard."),
    (COLD, "Until you atone, a broken oath takes this gift from you."), (COLD, "Boiling water quenches this protection."), (COLD, "The shard dies at dusk."),
    (COLD, "Fey cold is not reduced by half."), (COLD, "You take double damage from heat."), (COLD + "The shard in your chest shines. ", "You must be able to see the stars."),
    (COLD + "You can hold your breath for up to 1 hour. ", "You can't use this feature while you are poisoned."), (COLD, "(Only in snow.)"),
    (SWIFT, "It drops back to normal when you wear armor."), (SWIFT, "You need both hands free."), (SWIFT, "You can't be carrying a shield."), (SWIFT, "Requires bare feet."),
    (GUARD, "Ranged attacks ignore this bonus."), (GUARD, "You have to hold a lantern."), (GUARD, "You forfeit this bonus while restrained."), (GUARD, "The bonus is halved against giants."),
    (FROST, "The target must be your size or smaller."), (FROST, "Constructs take no extra damage."), (FROST, "This requires a horn in your other hand."),
    ("You gain a flying speed of 30 feet. ", "You fall if you end your turn in the air."), ("You gain a flying speed of 30 feet. ", "You can't fly while wearing heavy armor."),
    ("You gain a flying speed of 30 feet. ", "Your wings can't lift you if you wear heavy armor."),
    ("You can't be charmed or frightened. ", "Dragons are an exception."),
    ("You can attack twice, instead of once, whenever you take the Attack action on your turn. ", "The second attack must be made with a dagger."),
    ("Your weapon attacks score a critical hit on a roll of 19 or 20. ", "You must be unseen."),
]
# The same said first.
BEFORE = ["You must be barefoot.", "To use this feature you must be barefoot.", "This feature works only on holy ground.", "The lantern must be lit.", "Your shard sleeps after sunset."]


@unittest.skipUnless(NODE, "needs node")
class OtherSentences(unittest.TestCase):
    """A gift is on all day only where the rest of the feature is harmless."""

    def test_a_story_or_another_rule_takes_nothing_away(self):
        for (text, want), got in zip(BESIDE, read(*[["fighter", 3, t] for t, _ in BESIDE])):
            with self.subTest(text=text):
                for one in want:
                    self.assertIn(one, got["on"])

    def test_a_limit_in_another_sentence_holds_the_gift_back(self):
        texts = [a + b for a, b in TAKES_BACK] + [f"{b} {gift}" for b in BEFORE for gift in (COLD, SWIFT)]
        for text, got in zip(texts, read(*[["fighter", 3, t] for t in texts])):
            with self.subTest(text=text):
                self.assertEqual([e for e in got["on"] if e["type"] != ACTION], [])
                self.assertTrue(got["off"], "it is offered, not lost")

    def test_the_reason_is_the_sentence_itself(self):
        got = ask("""
const { suggestForFeature } = await import(app + 'homebrew/mapping.js');
console.log(JSON.stringify(['You need both hands free.', 'This bonus grows by 5 feet at 9th level.'].map((more) => suggestForFeature({ name: 'G', level: 3, text: `Your speed increases by 10 feet. ${more}` }, { class: 'fighter' }).map((s) => [s.held, s.limit, s.confidence]))));""")
        self.assertEqual(got, [[["You need both hands free.", "limit", 0.5]], [["it grows with the level", "limit", 0.5]]])

    def test_a_die_that_chooses(self):
        got = read(["fighter", 3, "Roll a d4 at dawn.\n1. You have resistance to cold damage.\n2. Your speed increases by 10 feet."],
                   ["fighter", 3, "Roll a d6 when you finish a long rest. On a 1-3, you have resistance to cold damage. On a 4-6, you have resistance to fire damage."],
                   ["fighter", 3, "You can roll a d4 and add it to one check. " + COLD])
        self.assertEqual([[e["type"] for e in g["on"]] for g in got], [[], [], ["resistance"]])

    def test_words_that_go_on_after_you(self):
        texts = ["You gain a +2 bonus to initiative rolls you make at sea.", "You gain a +1 bonus to your spell save DC you can use in a storm."]
        for text, got in zip(texts, read(*[["wizard", 3, t] for t in texts])):
            with self.subTest(text=text):
                self.assertEqual(got["on"], [])

    def test_an_aura_that_stops(self):
        aura = "Allies within 10 feet of you gain a +1 bonus to AC. "
        got = read(["paladin", 3, aura + "You must be conscious and have your lantern raised."], ["paladin", 3, aura + "The aura is suppressed in daylight."],
                   ["paladin", 3, aura + "The light is soft."])
        self.assertEqual([[e["type"] for e in g["on"]] for g in got], [[], [], ["friend_help"]])


TWICE = " You can use this feature twice, and you regain all expended uses when you finish a long rest."
FLY = "You have a flying speed of 30 feet"

# The moment is set in the sentence before the gift.
SCENES = ["When night falls, your eyes turn silver.", "If you stand on stone, the hill hears you.", "Once blood is spilled, the hunt begins.", "Whenever a friend falls, grief fills you. The world turns red.",
          "At dusk the shadows gather around you.", "Under the full moon, you change.", "The forest wakes when you enter it.", "Near running water, you are at home.", "You can expend one use of your Second Wind."]
# The past, how the hero came to be one of them, and long work set none.
TALES = ["When you were a child, a wolf spared you.", "When the hill fell, you climbed out alone.", "The night you were born, every candle went out.", "Once, a dragon breathed on you.",
         "When you take this oath, the bell tolls for you.", "When you join the brotherhood, they mark your arms.", "After years on the road, your legs never tire."]
# An end or a use for some things only, in words that are on no list.
ENDS = [
    (SWIFT, "The magic wears off after an hour."), (SWIFT, "You slow down again after a minute."), (SWIFT, "The wind laughs. It leaves you when you stop moving."),
    (GUARD, "The shell cracks once you take 20 damage."), (GUARD, "The paint washes off in rain."), (GUARD, "The amulet hums softly. It must be charged each dawn to go on working."),
    (GUARD, "You must have finished a long rest in the last 8 hours to benefit from this."), (GUARD, "You can keep the shell up for 10 minutes."), (FLY + ". ", "At sunset, the wings turn to dust."),
    (FLY + ". ", "Your wings are smoke. They last for 10 minutes."), (FLY + ". You gain proficiency in Arcana. ", "You can't use the wings in heavy armor."), (FLY + ". " + GUARD, "Both benefits end when you put on a shield."),
    (GUARD, "This applies to ranged attacks."), (GUARD, "The bonus applies against giants."), (COLD, "This holds in the hills."), (FROST, "This works against giants and dragons."), (COLD, "It is of no use against magic."),
    (COLD, "Prayer undoes it."), (FLY + "; ", "you can't be wearing medium or heavy armor."), (FLY + "; ", "your wings can't carry you in heavy armor."),
]
# How it looks, who has it and where it comes from.
PLAIN = [
    (COLD + "Your eyes turn pale blue when you are angry.", cold), (COLD + "Dogs follow you when you walk through a village.", cold), (COLD + "It must run in the family.", cold),
    (COLD + "Not everyone is so lucky.", cold), (GUARD + "This bonus applies to all your armor.", guard), (GUARD + "The metal never rusts, even in rain.", guard),
    ("You are light as a leaf: your speed increases by 10 feet.", swift), ("Thanks to your old blood, you have resistance to cold damage.", cold), ("Born in the ash, you have resistance to cold damage.", cold),
    ("You have resistance to cold damage, thanks to your old blood.", cold), ("You gain a +1 bonus to AC and a +2 bonus to initiative.", guard + rule("initiative_bonus", value=2)),
    ("You gain proficiency in Stealth and a +1 bonus to AC.", rule("proficiency", kind="skill", values=["Stealth"]) + guard), ("Your AC increases by 1.", guard), ("You have resistance to cold damage, and your mind can never be read.", cold),
    ("You gain a +2 bonus to ranged weapon attack rolls.", rule("attack_bonus", value=2, weapons="ranged")), ("You can no longer be knocked prone.", rule("condition_immunity", conditions=["Prone"])),
]


@unittest.skipUnless(NODE, "needs node")
class UsesScenesAndEnds(unittest.TestCase):
    def nothing_but_buttons(self, texts):
        for text, got in zip(texts, read(*[["fighter", 3, t] for t in texts])):
            with self.subTest(text=text):
                self.assertEqual([e for e in got["on"] if e["type"] not in (ACTION, "resource", "proficiency")], [])
                self.assertTrue(got["off"], "it is offered, not lost")

    def kept(self, rows):
        for (text, want), got in zip(rows, read(*[["fighter", 3, t] for t, _ in rows])):
            with self.subTest(text=text):
                for one in want:
                    self.assertIn(one, got["on"])

    def test_a_gift_with_uses_that_nothing_else_spends_is_not_there_all_day(self):
        again = " Once you use this feature, you can't use it again until you finish a long rest."
        self.nothing_but_buttons([gift + more for gift in (GUARD, COLD, SWIFT, "Allies within 10 feet of you gain a +1 bonus to AC.") for more in (TWICE, again)]
                                 + [COLD + "You can hold your breath for 10 minutes." + TWICE, COLD + "You can use this trait once, and you regain the use when you finish a short rest.",
                                    COLD + "Once you use this ability, you must finish a short rest before using it again."])
        self.kept([(COLD + more + TWICE, cold) for more in ("As a bonus action, you put out a fire.", "You can force a creature to fall back.", "You can cast the bless spell without a spell slot.",
                                                            "When you hit a creature with a weapon attack, you can deal an extra 1d8 cold damage.")])

    def test_the_sentence_before_sets_the_moment(self):
        self.nothing_but_buttons([f"{s} {gift}" for s in SCENES for gift in (GUARD, SWIFT)])
        self.kept([(f"{s} {gift}", want) for s in TALES for gift, want in ((GUARD, guard), (COLD, cold))])

    def test_an_end_or_a_use_in_any_words(self):
        self.nothing_but_buttons([a + b for a, b in ENDS])
        self.kept(PLAIN)
        got = read(["fighter", 3, "When you roll initiative, you gain 5 temporary hit points. It works at night."])[0]
        self.assertEqual((got["on"], got["off"]), ([], ["self_help"]))

    def test_powers_under_their_names_are_all_there_unless_one_is_chosen(self):
        two = "**Hide.** You have resistance to cold damage.\n\n**Quick.** Your speed increases by 10 feet."
        self.kept([(lead + two, cold + swift) for lead in ("", "Your blood changes you in two ways.\n\n")] + [("The hills remake you:\n- You have resistance to cold damage.\n- Your speed increases by 10 feet.", cold + swift)])
        self.nothing_but_buttons([lead + "\n\n" + two for lead in ("Pick one gift.", "You learn one of these gifts.", "The mask changes with your mood.", "Each stone holds a gift.", "You can carry one stone at a time.")])

    def test_what_grows_is_the_nearest_or_both_are_offered(self):
        climb = "You have a climbing speed of 20 feet. "
        got = read(["fighter", 3, SWIFT + climb + "This speed increases to 40 feet at 9th level."], ["fighter", 3, "You gain a +1 bonus to initiative. " + "You gain a +1 bonus to all saving throws. " + "This bonus increases to +2 at 9th level."],
                   ["fighter", 3, "You gain a +1 bonus to initiative. You gain a +1 bonus to all saving throws. The bonus increases to +2 at 9th level."])
        self.assertEqual((got[0]["on"], got[0]["off"]), (swift, ["speed_grant"]))
        self.assertEqual(got[1]["on"], rule("initiative_bonus", value=1) + rule("save_bonus", value=[[3, 1], [9, 2]]))
        self.assertEqual((got[2]["on"], sorted(got[2]["off"])), ([], ["initiative_bonus", "save_bonus"]))

    def test_a_stance_with_a_drawback_is_no_switch(self):
        lead = "As a bonus action, you gain a +2 bonus to AC for 1 minute. "
        bad = ["Your speed is 0 for that time.", "You are blinded for the duration.", "Your attacks deal no damage.", "The stone crumbles when you move."]
        got = read(*[["fighter", 3, lead + b] for b in [*bad, "Your skin turns to bark."]])
        self.assertEqual([[e["type"] for e in g["on"]] for g in got], [[ACTION]] * 4 + [["toggle", "ac_bonus"]])

    def test_a_condition_never_comes_without_its_save(self):
        hit = "When you hit a creature with a weapon attack, you can spend 1 focus point "
        ways = ["to force a Constitution saving throw. On a failure, the target is stunned until the end of your next turn.",
                "to make it attempt a Constitution saving throw. If it fails, it is stunned until the end of your next turn.",
                "and it rolls a Constitution saving throw. It is stunned on a failure.", "and the target is stunned if it fails a Constitution saving throw.", "and the target is stunned unless it saves."]
        got = ask("""
const { suggestForFeature, isOn } = await import(app + 'homebrew/mapping.js');
console.log(JSON.stringify(TEXTS.map((text) => suggestForFeature({ name: 'G', level: 3, text }, { class: 'monk' }).filter((s) => isOn(s) && s.effect.conditions).map((s) => [s.effect.type, s.effect.save?.ability || null]))));"""
                  .replace("TEXTS", json.dumps([hit + w for w in ways])))
        self.assertEqual(got[:2], [[["hit_effect", "con"]]] * 2)
        self.assertNotIn(None, [save for g in got for _, save in g], "laid on a foe for certain")


# How a number grows, and the rules it makes. Level 3 of a fighter.
STEPS = [
    (SWIFT + "This bonus increases to 15 feet at 6th level and 20 feet at 10th level.", rule("speed_bonus", value=[[3, 10], [6, 15], [10, 20]])),
    ("You gain a +1 bonus to all saving throws. At 13th level, this bonus becomes +2.", rule("save_bonus", value=[[3, 1], [13, 2]])),
    ("You gain a +1 bonus to damage rolls with melee weapons, which increases to +2 when you reach 9th level in this class.", rule("damage_bonus", value=[[3, 1], [9, 2]], weapons="melee")),
    ("You can use this feature twice. You regain all expended uses when you finish a long rest. At 11th level, you can use it three times.", uses([[3, 2], [11, 3]])),
    ("As a bonus action, you regain 1d10 hit points. The healing increases to 2d10 at 11th level.", rule("self_help", gives="heal", amount=[[3, "1d10"], [11, "2d10"]], when="bonus")),
    ("Your unarmed strikes deal 1d6 bludgeoning damage. The die becomes a d8 at 11th level.",
     rule("unarmed_strike", die="1d6", types=["bludgeoning"], magical=False) + rule("unarmed_strike", die="1d8", types=["bludgeoning"], magical=False, minLevel=11)),
    ("You can attack twice, instead of once, whenever you take the Attack action on your turn. The number of attacks increases to three when you reach 11th level in this class.",
     rule("extra_attacks", value=3, minLevel=11) + rule("extra_attacks", value=2)),
]
# In words nobody has checked, or in a kind that holds one number: offered.
GROWS = [
    FROST + "The extra damage increases to 2d6 when you reach 11th level.", FROST + "The die becomes a d8 at 6th level and a d10 at 14th level.",
    FROST + "This damage increases by 1d6 at 11th level and again at 17th level.", FROST + "Starting at 14th level, you deal 2d6 instead.",
    GUARD + "This bonus increases to +2 at 11th level.", SWIFT + "This bonus increases by 5 feet at 6th level.", GUARD + "The bonus becomes higher as you gain levels in this class.",
]


@unittest.skipUnless(NODE, "needs node")
class Growth(unittest.TestCase):
    def test_steps_are_read_where_the_kind_holds_them(self):
        for (text, want), got in zip(STEPS, read(*[["fighter", 3, t] for t, _ in STEPS])):
            with self.subTest(text=text):
                self.assertEqual(got["on"], want)

    def test_and_offered_where_it_does_not(self):
        for text, got in zip(GROWS, read(*[["fighter", 3, t] for t in GROWS])):
            with self.subTest(text=text):
                self.assertEqual(got["on"], [])
                self.assertTrue(got["off"])

    def test_what_grows_beside_it_is_no_growth_of_it(self):
        got = read(["fighter", 3, COLD + GUARD + "This bonus increases to +2 at 9th level."], ["fighter", 3, GUARD + "The healing of your potions increases at 9th level."],
                   ["fighter", 3, GUARD + "At 9th level, your speed increases by 10 feet."])
        self.assertEqual([[e["type"] for e in g["on"]] for g in got], [["resistance"], ["ac_bonus"], ["ac_bonus", "speed_bonus"]])

    def test_the_sheet_goes_by_the_steps(self):
        from tests.test_open_kinds import SHEET
        got = ask(SHEET + """
const { suggestForFeature, isOn } = await import(app + 'homebrew/mapping.js'); const { validateEffect } = await import(app + 'homebrew/effects.js');
const of = (text) => suggestForFeature({ name: 'Gift', level: 3, text }, { class: 'fighter' }).filter((s) => isOn(s)).map((s) => s.effect);
const TEXTS = """ + json.dumps([STEPS[0][0], STEPS[5][0], STEPS[6][0], STEPS[3][0]]) + """;
const see = [(d) => d.speeds.walk, (d) => d.attacks[0].damage, (d) => d.attacksPerAction, (d) => d.resources.find((r) => r.name === 'Gift').max];
console.log(JSON.stringify(TEXTS.map((t, i) => [...[3, 6, 11].map((level) => see[i](sheet('fighter', level, of(t)))), of(t).flatMap((e) => validateEffect(e))])));""")
        self.assertEqual(got, [[40, 45, 50, []], ["1d6", "1d6", "1d8", []], [2, 2, 3, []], [2, 2, 3, []]])


@unittest.skipUnless(NODE, "needs node")
class PricedDice(unittest.TestCase):
    def test_one_use_is_the_price_of_the_dice(self):
        pool = " You can use this feature three times, and you regain all expended uses when you finish a long rest."
        hit = "When you hit a creature with a weapon attack, you can "
        dice = "deal an extra 2d6 fire damage."
        texts = [hit + way + dice + pool for way in ("expend one use of this feature to ", "expend one use to ", "use this feature to ", "spend a use of Gift of Tests to ", "")]
        texts.append("You can expend one use of this feature to deal an extra 2d6 fire damage when you hit a creature with a weapon attack." + pool)
        want = rule("damage_rider", dice="2d6", damageType="fire", trigger="on_hit", cost={"resource": "Gift of Tests", "amount": 1}) + uses("3")
        for text, got in zip(texts, read(*[["fighter", 3, t] for t in texts])):
            with self.subTest(text=text):
                self.assertEqual(got["on"], want)

    def test_no_empty_button_stands_beside_them(self):
        paid = "you can spend 1 focus point to deal an extra 1d8 necrotic damage."
        got = read(["monk", 3, "When you hit a creature with an attack roll, " + paid], ["monk", 3, "When you hit a creature with a weapon attack, " + paid + " Giants take 2d8 instead."],
                   ["monk", 3, "When you hit a creature with a weapon attack, " + paid + " This increases to 2d8 at 11th level."])
        self.assertEqual([[(e["type"], e["cost"]) for e in g["on"]] for g in got], [[("damage_rider", {"resource": "Focus Points", "amount": 1})], [], []])
        self.assertEqual([g["off"] for g in got[1:]], [["damage_rider"]] * 2)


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
