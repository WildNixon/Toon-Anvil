"""What a homebrew text says of the friends of a hero, read into rules for the test fights
(app/homebrew/friend-words.js), and those rules by hand: the list of known rules, their form, export and import.

The forty phrasings were written before the reader was mended. It read 2 of the 24 that help, 4 wrong, and gave
no false alarm. That is the honest score of a new text; what stands here now is no longer one."""
from __future__ import annotations

import json
import unittest

from tests.test_items import NODE, ask

MISSED = None       # help tied to another feature by its name: nobody can say when that is used
# (words, [(when, what, how much, how many, its uses or its price)], level)
SAID = [
    ("When you hit a creature with a melee weapon, you can bark an order to one ally within 30 feet who can hear you. That ally can use its Reaction to make one weapon attack against the same creature.",
     [['hit', 'strike', None, 1, None]]),
    ("Pack Signal. As a Bonus Action, choose up to three friendly creatures within 30 feet of you. Each of them adds 1d4 to the attack rolls it makes until the start of your next turn. You can do this a number of times equal to your Proficiency Bonus, and you regain all uses when you finish a Long Rest.",
     [['bonus', 'hit', '1d4', 3, 'pb long']]),
    ("Starting at 6th level, you and friendly creatures within 10 feet of you gain a +1 bonus to AC so long as you aren't incapacitated. At 14th level this bonus becomes +2.",
     [['always', 'ac', [[6, '1'], [14, '2']], 'all', None]], 6),
    ("You hum the forge-song while others sleep. At the end of a Short or Long Rest, up to six creatures of your choice that heard the song each gain Temporary Hit Points equal to your level plus your Charisma modifier.",
     [['rest', 'temp', 'level + cha', 6, None]]),
    ("If a creature you can see within 30 feet of you takes damage, you may spend your reaction to reduce that damage by 1d10 + your Wisdom modifier + your warden level.",
     [['hurt', 'less', '1d10 + wis + level', 1, None]]),
    ("Smell of Blood: While a foe within 5 feet of you is missing any of its Hit Points, your allies have Advantage on melee attack rolls against it.",
     [['always', 'edge', None, 'all', None]]),
    ("You can expend 1 Grit Point when an ally within 60 feet misses with an attack roll. The ally rolls a d8 and adds it to the roll, potentially turning the miss into a hit.",
     [['miss', 'roll', '1d8', 1, '1 Grit Points']]),
    ("Magic action: you raise the tattered banner. For 1 minute, allies who start their turn within 30 feet of the banner deal an extra 1d6 Radiant damage the first time they hit with an attack on that turn. Once you raise the banner, you can't do so again until you finish a Short or Long Rest.",
     [['magic', 'damage', '1d6', 'all', '1 short']]),
    ("At 7th level, the hush around you steadies nearby hearts. Whenever you or a friendly creature within 10 feet must make a saving throw, the creature gains a bonus to the save equal to your Intelligence modifier (minimum of +1).",
     [['always', 'save', 'int', 'all', None]], 7),
    ("Instead of attacking yourself, let the big fellow do it! When you take the Attack action on your turn, you can forgo one of your attacks and name a willing companion within 30 feet; it can immediately use its Reaction to make one attack with a weapon, adding 1d8 to the damage if it hits. The die becomes a d10 at 10th level and a d12 at 18th.",
     [['forgo', 'strike', [[3, '1d8'], [10, '1d10'], [18, '1d12']], 1, None]]),
    ("As a Bonus Action you sling a clay charm to an ally you can see within 30 feet. The ally gains 2d6 temporary hit points, which last for 1 hour. You have 4 charms, and you craft replacements for spent ones whenever you finish a long rest.",
     [['bonus', 'temp', '2d6', 1, '4 long']]),
    ("Shieldmate's Oath. When an attacker you can see hits an ally standing within 5 feet of you, you can take a Reaction to add your Proficiency Bonus to that ally's AC against the attack, possibly causing it to miss. You must be holding a Shield.",
     [['struck', 'foil', 'pb', 1, None]]),
    ("Once per turn when you hit a creature with a spell attack, you leave a shimmering brand on it. The next attack roll made against that creature by someone other than you before the start of your next turn has Advantage.",
     [['hit', 'edge', None, 1, None]]),
    ("3rd Level: Choir of Knives. You have a pool of d6s equal to twice your Proficiency Bonus. When a creature within 60 feet of you that isn't you hits with an attack, you can spend one die from the pool, roll it, and add the result to the attack's damage. The pool refills on a Long Rest.",
     [['theirhit', 'damage', '1d6', 1, '2 * pb long']]),
    ("All allies within 30 feet of you who can see you have Resistance to Bludgeoning, Piercing, and Slashing damage until the end of your next turn when you use this feature, which takes an action and can be used once per long rest.",
     [['action', 'half', None, 'all', '1 long']]),
    ("Beginning at 9th level, whenever you spend a spell slot to cast a spell, choose one ally within 30 feet; it gains temporary hit points equal to three times the level of the slot.",
     [['slot', 'temp', '3 * slot', 1, None]], 9),
    ("You see the blow before it lands. Three times per day, when a friend within 30 feet fails a saving throw, you can use your reaction to let them reroll it, and they must use the new roll.",
     [['failed', 'again', None, 1, '3 long']]),
    ("Tactical Overture: when you roll Initiative, you and up to three allies you can see gain a bonus to damage rolls equal to your Charisma modifier. The bonus lasts until the end of the first round of combat.",
     [['initiative', 'damage', 'cha', 3, None]]),
    ("Your bound hound harries the enemy's flank. While the hound is within 5 feet of a hostile creature, the first attack made against that creature each round by any of your allies gains a bonus equal to half your Proficiency Bonus (rounded up).",
     [['turn', 'hit', '0.5 * pb', 1, None]]),
    ("As an action, you distribute the last of the bitterroot tea: each creature of your choice within 10 feet regains 1d8 hit points and has advantage on the next saving throw it makes within the next minute. Usable twice between long rests.",
     [['action', 'heal', '1d8', 'all', '2 long'], ['action', 'sure', None, 'all', '2 long']]),
    ("When you use your Second Breath, one ally within 30 feet of you can use its Reaction to stand its ground, gaining Temporary Hit Points equal to 1d10 plus your Fighter level and making one melee attack.",
     MISSED),
    ("Level 5: Mantle of Embers. Your allies' weapons smoulder while they are within 10 feet of you. A weapon attack by such an ally deals an extra 1 Fire damage. This extra damage increases to 2 at level 11 and 3 at level 17.",
     [['always', 'damage', [[5, '1'], [11, '2'], [17, '3']], 'all', None]], 5),
    ("You take the wound that was meant for another. When a creature within 5 feet of you takes damage, you can use your Reaction to magically halve that damage and take the other half yourself.",
     [['hurt', 'less', None, 1, None]]),
    ("For 2 Focus Points and a Bonus Action, you weave a thread of moonlight between yourself and one willing creature within 30 feet. For 1 minute, or until you lose Concentration, attack rolls against that creature have Disadvantage.",
     [['bonus', 'ward', None, 1, '2 Focus Points']]),
    ("On your turn, you can whistle sharply, and up to two allies within 30 feet can move up to half their Speed without provoking opportunity attacks.",
     []),
    ("The villages along the Saltmarch still sing of your order, whose captains stood beside their soldiers and never asked of an ally what they would not do themselves.",
     []),
    ("Whenever an ally within 30 feet of you reduces a hostile creature to 0 hit points, you gain advantage on your next attack roll before the end of your next turn.",
     []),
    ("At 3rd level, choose one of the following drills: Drill of the Lance, Drill of the Wall, or Drill of the Open Hand. Each drill describes how you train the companions who travel with you.",
     []),
    ("Vengeful Bristles. If a foe within 5 feet of you hits one of your allies, you can use your Reaction to deal 2d6 Piercing damage to that foe.",
     []),
    ("You and up to five companions can travel stealthily at a normal pace, and none of you can become lost in forest or fen except by magic.",
     []),
    ("As a bonus action, you coach a friend within 30 feet, who adds 1d6 to the next ability check it makes within 10 minutes.",
     []),
    ("While at least one ally is within 5 feet of you, you have a +1 bonus to AC and can't be Frightened.",
     []),
    ("During a long rest you can cook a meal for up to eight creatures. Those who eat it remove one additional level of exhaustion and need no more food that day.",
     []),
    ("Step into my shadow: when you teleport using this subclass's features, you can bring along one willing creature within 5 feet of you, and it appears in an unoccupied space next to you.",
     []),
    ("When an enemy within 60 feet attacks a creature other than you, it must succeed on a Wisdom saving throw against your spell save DC or take 1d8 Psychic damage and have its Speed reduced to 0 until the end of its turn.",
     []),
    ("You learn the names, moods, and minor grievances of everyone you share a campfire with. You can communicate telepathically with up to four such allies while they are within 1 mile of you.",
     []),
    ("Each time an ally you can see is healed by a spell, you regain one expended Zeal Die. You can add a Zeal Die to your own weapon damage rolls.",
     []),
    ("Friendly creatures within 10 feet of you have Advantage on Dexterity (Stealth) checks and on Wisdom (Perception) checks that rely on hearing.",
     []),
    ("When an ally within 5 feet of you hits a creature, you can use your Reaction to make one melee weapon attack against that creature with a +2 bonus to the attack roll.",
     []),
    ("You hang a lantern over the camp. Until dawn, your sleeping allies cannot be surprised by weather, vermin or bad dreams, and the lantern sheds dim light in a 20-foot radius.",
     []),
]
READ = """
const { suggestForFeature } = await import(app + 'homebrew/mapping.js');
const { validateEffect } = await import(app + 'homebrew/effects.js');
const lines = LINES;
const pool = (c, all) => { if (!c) return null; const r = all.find((e) => e.type === 'resource' && e.name === c.resource); return r ? `${String(r.max).replace('proficiencyBonus', 'pb')} ${r.recharge}` : `${c.amount} ${c.resource}`; };
console.log(JSON.stringify(lines.map(([text, level]) => {
  const all = suggestForFeature({ id: 'x', name: 'Thing', level, text }, { class: '' }).filter((s) => s.confidence >= 0.7).map((s) => s.effect);
  const help = all.filter((e) => e.type === 'friend_help');
  return { help: help.map((e) => [e.when, e.gives, e.amount ?? null, e.to, pool(e.cost, all)]), whole: help, bad: help.flatMap((e) => validateEffect(e)), riders: all.filter((e) => e.type === 'damage_rider').length };
})));
"""


def read(*texts, level=3):
    return ask(READ.replace("LINES", json.dumps([[t, level] if isinstance(t, str) else list(t) for t in texts]), 1))


@unittest.skipUnless(NODE, "node is not installed")
class WhatTheWordsSay(unittest.TestCase):
    def test_the_forty_phrasings(self):
        got = read(*[(row[0], row[2] if len(row) > 2 else 3) for row in SAID])
        for row, g in zip(SAID, got):
            with self.subTest(text=row[0][:60]):
                self.assertEqual(g["bad"], [])
                self.assertEqual([x for x in g["help"] if x[1] != "move"], row[1] or [])

    def test_no_rule_where_a_part_of_it_cannot_be_read(self):
        got = read(
            # one of several, and nobody can say which is in play
            "As a Bonus Action you light one of two lamps. **Red Lamp.** Allies within 30 feet of you deal an extra 1d6 damage. **Blue Lamp.** Allies within 30 feet of you gain 5 temporary hit points.",
            # a condition the fights do not ask about
            "While you are raging, allies within 10 feet of you have advantage on attack rolls.",
            "While you wear the crown, friendly creatures within 10 feet of you gain a +2 bonus to AC.",
            "Allies within 15 feet of you have advantage on attack rolls against creatures that are standing in water.",
            # a limit or a price nobody could read
            "As an action, each ally within 30 feet regains 4d8 hit points. The lamp must drink the light of a dawn before it does so again.",
            "As a Bonus Action, expend some of your ember dice. One ally within 30 feet gains a +2 bonus to AC until the start of your next turn.",
            # the foe's, the hero's own, and a beast that was charmed
            "Each foe within 5 feet of you has disadvantage on attack rolls against creatures other than you, and advantage on attack rolls against you.",
            "As an action, choose a beast within 60 feet. If it fails a Wisdom save, it becomes friendly to you. A clever one has advantage on the saving throw.",
            # for saves of one kind only
            "Allies within 10 feet of you add your Wisdom modifier to saving throws against poison.",
            "A creature of your choice within range regains hit points equal to 1d4 + your spellcasting ability modifier.",
            "For the duration, up to six willing creatures within range gain a +2 bonus to AC.",
            "When a target is hit by a bolt from the quiver, the target takes an extra 6d6 fire damage.",
            "The rain harms your allies' foes. Undead are not hurt by it and instead regain 2d8 hit points.",
            "When you use your Copper Whistle, one ally within 30 feet of you gains 2d6 temporary hit points.")
        self.assertEqual([g["help"] for g in got], [[]] * len(got))

    def test_what_is_not_understood_to_the_last_word_makes_no_rule(self):
        """A wrong rule is far worse than none. Each of these has a limit, a condition or a harm in it that was lost
        before, and most were played as if it were not there."""
        lost = [
            "As a Bonus Action, one ally you can see within 60 feet gains temporary hit points equal to 1d8 plus your Wisdom modifier. The ally loses them if it moves more than 10 feet.",
            "Allies within 10 feet of you have a +2 bonus to AC against ranged attacks.",
            "As a Bonus Action, one ally within 30 feet of you adds 1d6 to damage rolls against undead until the start of your next turn.",
            "As a Magic action, each ally within 30 feet of you regains 2d8 hit points, but only if it has not eaten today.",
            "As a Bonus Action you mark an ally. Each creature that hits that ally before your next turn regains 1d6 hit points.",
            "At the start of each of your turns, one ally within 10 feet of you who is Bloodied regains hit points equal to your Constitution modifier.",
            "As a Bonus Action, you and one ally within 30 feet swap places, and the ally takes 1d6 psychic damage and gains a +2 bonus to attack rolls until the start of your next turn.",
            "As an action, an ally within 30 feet of you gains a +3 bonus to AC until the start of your next turn. It has a -3 penalty to attack rolls for the same time.",
            "As a Bonus Action, one ally within 60 feet of you that has fewer hit points than you regains 1d10 hit points. A creature can benefit from this only once per day.",
            "When an ally within 30 feet hits a creature that is Prone, it deals an extra 1d8 damage.",
            "You learn to cook. An ally who eats your stew gains 1d8 Temporary Hit Points.",
            "Your allies within 30 feet gain a +1 bonus to attack rolls against Undead.",
            "In a tavern, allies within 10 feet of you gain a +2 bonus to saving throws.",
            "Enemies within 10 feet of your allies gain a +1 bonus to attack rolls.",
            "When you hit a creature with a weapon attack, you can use a Bonus Action to let one ally within 30 feet gain 1d6 temporary hit points.",
            "One ally within 30 feet of you gains a +2 bonus to AC.",
            "Allies within 10 feet of you gain 5 temporary hit points.",
            "Once per round, when an ally within 30 feet of you hits with an attack roll, it deals an extra 1d6 damage.",
            "When an ally within 30 feet of you takes damage from Undead, you can use your Reaction to reduce that damage by 1d10.",
            "As a Bonus Action, one ally within 30 feet of you gains a +2 bonus to ranged attack rolls until the start of your next turn.",
            "At the end of a Long Rest, each ally gains 5 temporary hit points and a +1 bonus to attack rolls for 1 hour.",
        ]
        for text, g in zip(lost, read(*lost)):
            with self.subTest(text=text[:70]):
                self.assertEqual(g["help"], [])
                self.assertEqual(g["riders"], 0, "nor are the dice of a friend taken for the hero's")

    def test_a_limit_that_a_rule_can_say_is_carried(self):
        said = [
            ("When an ally within 5 feet of you takes fire damage, you can use your Reaction to reduce the damage by 1d10.",
             [['hurt', 'less', '1d10', 1, None]], "types", ['fire']),
            ("Once per turn when an ally within 10 feet of you hits with an attack roll, the attack deals an extra 1d4 fire damage.",
             [['theirhit', 'damage', '1d4', 1, None]], "once", True),
            ("When you hit a creature, you cheer. One ally within 30 feet of you gains 2d8 temporary hit points.",
             [['hit', 'temp', '2d8', 1, None]], "once", None),
            ("Once per turn when you hit a creature, one ally within 30 feet of you gains 1d6 temporary hit points.",
             [['hit', 'temp', '1d6', 1, None]], "once", True),
            ("Allies within 10 feet of you gain a +1 bonus to attack rolls and damage rolls.",
             [['always', 'hit', '1', 'all', None], ['always', 'damage', '1', 'all', None]], "feet", 10),
            ("When an ally within 30 feet of you takes fire or cold damage, you can use your Reaction to give it resistance to that damage.",
             [['hurt', 'half', None, 1, None]], "types", ['fire', 'cold']),
            ("As a Magic action, you plant your banner. It lasts for 10 minutes. Allies within 20 feet of the banner gain a +1 bonus to attack rolls.",
             [['magic', 'hit', '1', 'all', None]], "lasts", 'fight'),
            ("As a Reaction when an ally within 30 feet is hit by an attack, you add 3 to its AC against that attack.",
             [['struck', 'foil', '3', 1, None]], "react", True),
            ("As a Bonus Action, one ally within 30 feet of you regains 1d8 hit points and can move up to half its Speed without provoking Opportunity Attacks.",
             [['bonus', 'heal', '1d8', 1, None], ['bonus', 'move', None, 1, None]], "cost", None),
        ]
        for (text, want, key, value), g in zip(said, read(*[x[0] for x in said])):
            with self.subTest(text=text[:70]):
                self.assertEqual((g["bad"], g["help"]), ([], want))
                self.assertEqual(g["whole"][0].get(key), value)

    def test_a_reaction_that_was_not_understood_is_not_played_by_its_button(self):
        got = ask("""
const { suggestForFeature } = await import(app + 'homebrew/mapping.js');
const { inert } = await import(app + 'sim/executable.js');
const all = (text) => suggestForFeature({ id: 'x', name: 'Thing', level: 3, text }, { class: '' }).map((s) => s.effect).filter((e) => e.type === 'reaction_option').map((e) => inert(e, null, 'written-1'));
console.log(JSON.stringify(['', ' from Undead'].map((w) => all(`When a creature within 5 feet of you takes damage${w}, you can use your Reaction to reduce the damage by 1d10.`))));
""")
        self.assertEqual(got, [[None], ["all"]])

    def test_more_ways_to_say_it(self):
        got = read(
            "As a Bonus Action, you shout. Up to ten other creatures of your choice within 60 feet have advantage on attack rolls and saving throws until the start of your next turn. Once you do, you can't do so again until you finish a Long Rest.",
            "As a Bonus Action, you can expend one battle die to point at a gap. One ally who can hear you can use its reaction to make one weapon attack.",
            "Whenever a friendly creature within 30 feet of you makes an attack roll or a saving throw, it can add a d4 to the roll.",
            "When another creature you can see within 10 feet of you is hit by an attack roll, you can use your reaction to grant a bonus to the target's AC against that attack. The bonus equals your Charisma modifier.",
            "In place of making an attack, you can grant a friendly creature that can hear you an additional attack.",
            "As a Bonus Action, choose a number of creatures within 60 feet equal to your Charisma modifier. Each of these allies gains 5 temporary hit points. This increases to 8 at 5th level and 11 at 10th level.")
        self.assertEqual([g["help"] for g in got], [
            [["bonus", "edge", None, 10, "1 long"], ["bonus", "sure", None, 10, "1 long"]],
            [["bonus", "strike", None, 1, "1 Battle Dice"]],
            [["always", "hit", "1d4", "all", None], ["always", "save", "1d4", "all", None]],
            [["struck", "foil", "cha", 1, None]],
            [["forgo", "strike", None, 1, None]],
            [["bonus", "temp", [[3, "5"], [5, "8"], [10, "11"]], "cha", None]]])

    def test_harm_to_the_foe_of_a_friend_is_no_extra_damage_of_the_hero(self):
        got = read("An enemy that attacks one of your allies takes an extra 1d6 fire damage.")
        self.assertEqual((got[0]["riders"], got[0]["help"]), (0, []))


@unittest.skipUnless(NODE, "node is not installed")
class TheRuleByHand(unittest.TestCase):
    def test_it_is_a_known_rule_and_says_itself_in_plain_words(self):
        got = ask("""
const { EFFECT_TYPES, HELP_GIVES, HELP_WHEN, HELP_NEEDS, describeEffect, effectProblems } = await import(app + 'homebrew/effects.js');
const { GIVES } = await import(app + 'sim/executable.js');
const e = { type: 'friend_help', ...EFFECT_TYPES.friend_help.example };
const wrong = (more) => effectProblems({ ...e, ...more }).map((p) => p.field);
console.log(JSON.stringify({ whole: effectProblems(e), played: [...GIVES].filter((g) => !HELP_GIVES[g]), known: Object.keys(HELP_GIVES).filter((g) => !GIVES.has(g)), need: [...HELP_NEEDS].filter((g) => !HELP_GIVES[g]),
  say: [describeEffect(e), describeEffect({ type: 'friend_help', gives: 'strike', amount: [[3, '1d8'], [10, '1d10']], to: 'all', when: 'hurt', react: true, cost: { resource: 'Song', amount: 2 } })],
  wrong: [wrong({ gives: 'luck' }), wrong({ when: 'later' }), wrong({ amount: '' }), wrong({ amount: '1d6 + luck' }), wrong({ to: 'some' }), wrong({ amount: [[10, '1d8'], [3, '1d6']] }), wrong({ cost: { resource: 'Song', amount: 0 } })],
  right: [wrong({ amount: '3 * slot', when: 'slot' }), wrong({ amount: '1d6 + cha + 0.5 * level' }), wrong({ amount: [[3, '1d6'], [10, '2d6']] }), wrong({ to: 'pb' }), wrong({ gives: 'edge', amount: undefined })] }));
""")
        self.assertEqual((got["whole"], got["played"], got["known"], got["need"]), ([], [], ["move"], []))
        self.assertEqual(got["say"], ["Help for one friend: Temporary Hit Points (1d6). As a Bonus Action",
                                      "Help for every friend near: An attack at once (1d8, 1d10 from level 10). When a friend is hurt, with a Reaction - 2 Song"])
        self.assertEqual(got["wrong"], [["gives"], ["when"], ["amount"], ["amount"], ["to"], ["amount"], ["cost"]])
        self.assertEqual(got["right"], [[]] * 5)

    def test_every_when_of_the_form_is_played(self):
        """A choice in the form that no fight acts on would be a rule that quietly does nothing."""
        got = ask("""
const { HELP_WHEN } = await import(app + 'homebrew/effects.js');
const fs = await import('node:fs');
const code = fs.readFileSync(new URL(app + 'sim/written.js'), 'utf8') + fs.readFileSync(new URL(app + 'sim/friends.js'), 'utf8');
console.log(JSON.stringify(Object.keys(HELP_WHEN).filter((w) => !new RegExp(`'${w}'|[ {]${w}: '`).test(code.replace(/[/][*][^]*?[*][/]/g, '')))));
""")
        self.assertEqual(got, [])

    def test_the_form_the_check_the_fight_and_what_is_named_go_by_one_table(self):
        """Forty pairs could be chosen that no fight ever played, and "It counts in the test fights" stood beside them."""
        got = ask("""
const { HELP_GIVES, HELP_WHEN, HELP_NEEDS, effectProblems } = await import(app + 'homebrew/effects.js');
const { HELP_PLAYED, helpPlays, inert } = await import(app + 'sim/executable.js');
const { lendOf } = await import(app + 'sim/friends.js');
const sheet = { proficiencyBonus: 3, abilities: { cha: 16 } };
const odd = []; let n = 0;
for (const when of Object.keys(HELP_WHEN)) for (const gives of Object.keys(HELP_GIVES)) {
  const e = { type: 'friend_help', when, gives, to: 1, ...(HELP_NEEDS.has(gives) ? { amount: 2 } : {}) };
  const say = [helpPlays(e), inert(e, null, 'written-1') === null, Boolean(lendOf(e, { level: 5, sheet })), gives !== 'move' && !effectProblems(e).length];
  n += say[0];
  if (new Set(say).size > 1) odd.push([when, gives, ...say]);
}
console.log(JSON.stringify({ odd, n, whens: Object.keys(HELP_PLAYED).sort().join() === Object.keys(HELP_WHEN).sort().join(),
  not: [['healing', 'edge'], ['healing', 'ac'], ['struck', 'ac'], ['hurt', 'temp'], ['hurt', 'heal'], ['failed', 'sure'], ['miss', 'hit'], ['bonus', 'less'], ['always', 'heal']].filter(([when, gives]) => helpPlays({ when, gives })) }));
""")
        self.assertEqual((got["odd"], got["not"], got["whens"]), ([], [], True))
        self.assertGreater(got["n"], 100)

    def test_export_and_import_keep_it_and_an_unknown_one_is_refused(self):
        got = ask("""
const { validateEffect } = await import(app + 'homebrew/effects.js');
const rules = await import(app + 'homebrew/rules.js');
const e = { type: 'friend_help', gives: 'temp', amount: [[3, '1d6'], [10, '2d6 + cha']], to: 'cha', min: 1, when: 'bonus', cost: { resource: 'Song', amount: 1 }, conc: true, lasts: 'fight' };
const brew = { id: 'x', name: 'X', kind: 'subclass', class: 'bard', features: [{ id: 'a', name: 'A', level: 3, text: 'One ally within 30 feet gains 1d6 temporary hit points.', effects: [e] }] };
const back = JSON.parse(JSON.stringify(brew));
const bench = rules.reopen(back);
const kept = bench.features[0].suggestions.filter((s) => s.on !== false && s.effect.type === 'friend_help').map((s) => s.effect);
console.log(JSON.stringify({ same: kept.some((k) => JSON.stringify(k) === JSON.stringify(e)), n: kept.length, bad: validateEffect(back.features[0].effects[0]), odd: validateEffect({ ...e, gives: 'crown' }).length }));
""")
        self.assertEqual(got, {"same": True, "n": 1, "bad": [], "odd": 1})

    def test_the_measure_says_what_it_played_and_what_not(self):
        got = ask("""
const { notWeighed, executableSplit } = await import(app + 'sim/executable.js');
const { inFight } = await import(app + 'sim/ownhero.js');
const { howGood } = await import(app + 'sim/scales/how-good.js');
const W = 'written-1';
const help = (gives) => ({ type: 'friend_help', gives, amount: '1d6', to: 1, when: 'bonus' });
const button = { type: 'action_option', name: 'Hum', action: 'bonus' };
const brew = (...effects) => ({ features: [{ name: 'Hum', level: 3, text: '', effects }] });
const plays = (e) => inFight(e, new Set(), null, W);
console.log(JSON.stringify({ played: notWeighed(brew(button, help('temp')), null, null, W), moved: notWeighed(brew(button, help('move')), null, null, W).map((x) => x.name),
  first: executableSplit(brew(help('temp'))).reasons.friend_help, now: executableSplit(brew(help('temp')), plays).counts, move: executableSplit(brew(help('move')), plays).reasons.friend_help, fold: howGood(W).missing.join(' ') }));
""")
        self.assertEqual((got["played"], got["moved"]), ([], ["Hum"]), "the button of a feature whose help is played is not named as left out")
        self.assertEqual(got["first"], "no friend is helped in these fights")
        self.assertEqual(got["now"], {"executed": 1, "inert": 0, "total": 1})
        self.assertIn("no map", got["move"])
        self.assertNotIn("It has none yet for an extra attack", got["fold"])
        for words in ("a rule of the kind Help for friends", "it misses some wordings", "cannot change the numbers of help for friends yet"):
            self.assertIn(words, got["fold"])

    def test_it_makes_no_feature_live_on_the_sheet(self):
        """The sheet does nothing with it, and "live" is what the sheet does."""
        got = ask("""
const { liveCount } = await import(app + 'homebrew/live.js');
const f = (effects) => liveCount({ id: 'x', name: 'X', class: 'bard', features: [{ id: 'a', name: 'A', level: 3, text: 'Allies within 10 feet of you gain a +1 bonus to AC.', effects }] }, { spells: [], classes: ['bard'] });
const [a, b] = [f([]), f([{ type: 'friend_help', gives: 'ac', amount: 1, to: 'all', feet: 10, when: 'always' }])];
console.log(JSON.stringify([a.live, b.live, a.mapped, b.mapped]));
""")
        self.assertEqual(got, [0, 0, 0, 0])


if __name__ == "__main__":
    unittest.main()
