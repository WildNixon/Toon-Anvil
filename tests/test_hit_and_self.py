"""A saving throw on a hit, and Hit Points the hero gives themselves.

Both are buttons on the sheet and are played in the written fights. A price must
come out between none at all and the same for nothing, and what is not read whole
is offered with its reason. Every sentence here is our own.
"""
from __future__ import annotations

import json
import unittest

from tests.test_items import NODE, ask
from tests.test_mapping_words import READ
from tests.test_priced_rules import PLAY, SHEET
from tests.test_written_campaign import rules

MORE = """
const hit = (more = {}) => ({ type: 'hit_effect', name: 'P', save: { ability: 'wis', dc: 20 }, conditions: ['frightened'], once: true, ...more });
const self = (more = {}) => ({ type: 'self_help', name: 'P', gives: 'temp', amount: '2d6', when: 'turn', ...more });
"""


def read(*cases):
    """What is taken and what is offered, with the saving throw, which the other tests of the words leave out."""
    return ask(READ.replace("action, save, ...rest", "action, ...rest").replace("CASES", json.dumps(cases), 1))


def fights(script):
    return rules(PLAY + MORE + script)


@unittest.skipUnless(NODE, "needs node")
class InTheFights(unittest.TestCase):
    def test_a_save_on_a_hit_spares_the_hero(self):
        got = fights("""
const none = play('fighter', NONE), free = play('fighter', [hit()]), all = play('fighter', [hit({ once: false })]);
const paid = play('fighter', [hit({ cost: EMBER }), pool('pb')]);
out.less = free.hurt < none.hurt; out.ran = free.ran > 0 && all.ran >= free.ran && paid.ran < free.ran;
out.spent = paid.spent('Embers') > 0 && paid.spent('Embers') === paid.ran;
out.empty = same(none, play('fighter', [hit({ cost: EMBER }), pool('0')])) && same(none, play('fighter', [hit({ cost: EMBER })]));
out.unplayed = same(none, play('fighter', [hit({ conditions: ['charmed'] })]));
out.broken = none.broken + free.broken + all.broken + paid.broken;
""")
        self.assertEqual(got, {"less": True, "ran": True, "spent": True, "empty": True, "unplayed": True, "broken": 0})

    def test_what_a_hero_gives_themselves(self):
        got = fights("""
const none = play('fighter', NONE);
for (const when of ['bonus', 'hit', 'kill', 'turn', 'initiative']) for (const gives of ['temp', 'heal']) {
  if (gives === 'heal' && when === 'initiative') continue;      // a fight begins with a hero who has lost little
  const p = play('fighter', [self({ when, gives })]);
  out[`${when} ${gives}`] = p.ran > 0 && !same(none, p) && !p.broken;
}
const paid = play('fighter', [self({ gives: 'heal', cost: EMBER }), pool('2')]), free = play('fighter', [self({ gives: 'heal' })]);
out.paid = paid.spent('Embers') > 0 && paid.spent('Embers') === paid.ran && paid.ran < free.ran;
out.empty = same(none, play('fighter', [self({ cost: EMBER }), pool('0')]));
""")
        self.assertEqual([k for k, v in got.items() if v is not True], [])

    def test_the_first_campaign_plays_neither_and_says_so(self):
        got = fights("""
const { inert, executableSplit } = await import(app + 'sim/executable.js');
const none = play('fighter', NONE, { first: true });
for (const [k, e] of Object.entries({ hit: hit(), self: self({ when: 'bonus' }) })) {
  const p = play('fighter', [e], { first: true });
  out[k] = [p.dpr === none.dpr && p.ran === 0, inert(e), inert(e, null, 'written-1')];
}
out.odd = [inert(hit({ conditions: ['deafened'] }), null, 'written-1'), inert(hit({ conditions: ['frightened', 'deafened'] }), null, 'written-1')];
""")
        self.assertEqual(got, {"hit": [True, "all", None], "self": [True, "all", None], "odd": ["all", "more"]})

    def test_an_aura_of_advantage_on_one_kind_of_save(self):
        """Help with Dexterity saves alone is worth something, and less than help with all of them."""
        got = fights("""
const aura = (abilities) => ({ type: 'friend_help', name: 'P', gives: 'sure', when: 'always', to: 'all', self: true, ...(abilities ? { abilities } : {}) });
const [none, one, all] = [NONE, [aura(['dex'])], [aura()]].map((l) => play('fighter', l, { seeds: 6 }));
out.order = none.hurt > one.hurt && one.hurt > all.hurt;
""")
        self.assertEqual(got, {"order": True})


@unittest.skipUnless(NODE, "needs node")
class WhatTheWordsGive(unittest.TestCase):
    HIT = "When you hit a creature with a weapon attack, "
    FEAR = "it must succeed on a Wisdom saving throw or be frightened until the end of your next turn."
    USES = " You can use this feature a number of times equal to your proficiency bonus, and you regain all expended uses when you finish a long rest."

    def rule(self, rows, kind):
        """The one rule of that kind that is taken, without its words, and that no empty button stands beside it."""
        got = read(*[[cls, 3, text] for cls, text, _ in rows])
        for (_, text, want), g in zip(rows, got):
            with self.subTest(text=text):
                self.assertEqual([{k: v for k, v in e.items() if k not in ("type", "name", "text")} for e in g["on"] if e["type"] == kind], [want])
                self.assertNotIn("action_option", [e["type"] for e in g["on"]] + g["off"])

    def test_a_save_on_a_hit(self):
        fear = {"save": {"ability": "wis", "dc": "spell"}, "conditions": ["frightened"], "once": False}
        own = {"resource": "Gift of Tests", "amount": 1}
        self.rule([
            ("cleric", self.HIT + self.FEAR, fear),
            ("wizard", "Once per turn, " + self.HIT[0].lower() + self.HIT[1:] + self.FEAR, {**fear, "once": True}),
            ("fighter", self.HIT + "it must succeed on a Wisdom saving throw (DC 8 + your proficiency bonus + your Strength modifier) or have the Frightened condition until the start of your next turn.",
             {**fear, "save": {"ability": "wis", "dc": "str"}}),
            ("cleric", self.HIT + "you can force it to make a Constitution saving throw against your spell save DC. On a failed save, the target is poisoned until the end of your next turn." + self.USES,
             {"save": {"ability": "con", "dc": "spell"}, "conditions": ["poisoned"], "once": True, "cost": own}),
            ("paladin", self.HIT + "you can expend one use of your Channel Divinity to force the target to make a Strength saving throw. On a failure, it is knocked prone.",
             {"save": {"ability": "str", "dc": "spell"}, "conditions": ["prone"], "once": True, "cost": {"resource": "Channel Divinity", "amount": 1}}),
        ], "hit_effect")

    def test_what_the_hero_gets(self):
        own = {"resource": "Gift of Tests", "amount": 1}
        self.rule([
            ("cleric", "When you reduce a hostile creature to 0 hit points, you gain temporary hit points equal to your Charisma modifier + your cleric level (minimum of 1).",
             {"gives": "temp", "amount": "cha + level", "when": "kill", "min": 1}),
            ("fighter", self.HIT + "you regain 1d4 hit points.", {"gives": "heal", "amount": "1d4", "when": "hit"}),
            ("fighter", "At the start of each of your turns, you regain 5 hit points if you have at least 1 hit point.", {"gives": "heal", "amount": "5", "when": "turn"}),
            ("rogue", "When you roll initiative, you gain temporary hit points equal to twice your proficiency bonus.", {"gives": "temp", "amount": "2 * pb", "when": "initiative"}),
            ("fighter", "As a Bonus Action, you regain Hit Points equal to 1d10 plus your fighter level. Once you use this feature, you can't use it again until you finish a short or long rest.",
             {"gives": "heal", "amount": "1d10 + level", "when": "bonus", "cost": own}),
            ("cleric", "As a bonus action, you can expend one use of your Channel Divinity to gain 2d6 temporary hit points.",
             {"gives": "temp", "amount": "2d6", "when": "bonus", "cost": {"resource": "Channel Divinity", "amount": 1}}),
        ], "self_help")

    def test_what_says_more_is_offered_or_left(self):
        rows = [
            ("cleric", self.HIT + "the target must succeed on a Wisdom saving throw or be frightened for 1 minute. It can repeat the save at the end of each of its turns.", "hit_effect"),
            ("cleric", self.HIT.replace("weapon", "melee weapon") + self.FEAR, "hit_effect"),
            ("cleric", self.HIT + self.FEAR + " A creature that is larger than you is immune.", "hit_effect"),
            ("fighter", self.HIT + self.FEAR, "hit_effect"),
            ("fighter", "At the start of each of your turns, you regain 5 hit points if you have no more than half of your hit points left.", "self_help"),
            ("fighter", "When you reduce a creature to 0 hit points with a melee attack, you gain 5 temporary hit points.", "self_help"),
            ("fighter", "While you are in dim light, when you roll initiative, you gain 5 temporary hit points.", None),
            ("fighter", "When you take damage, you gain temporary hit points equal to your fighter level.", None),
            ("cleric", "When a creature hits you, " + self.FEAR, None),
            ("cleric", "As an action, you touch a creature, and it regains 2d8 hit points.", None),
        ]
        for (_, text, off), g in zip(rows, read(*[[c, 3, t] for c, t, _ in rows])):
            with self.subTest(text=text):
                self.assertEqual({"hit_effect", "self_help"} & {e["type"] for e in g["on"]}, set())
                if off:
                    self.assertIn(off, g["off"])

    def test_what_another_power_does_is_no_part_of_a_button(self):
        """Four ways a rule was taken with a number or a word that was not its own."""
        react, friend, grows, calm = read(
            ["wizard", 6, "**Cold Hand.** As a reaction when a creature leaves your reach, you slow it.\n\n**Hot Hand.** You throw a coal. A creature must make a Charisma saving throw or take 2d6 fire damage."],
            ["wizard", 6, "When a friendly creature within 30 feet of you casts a spell, you can use your reaction to brighten it."],
            ["wizard", 3, "As an action, a creature within 30 feet must make an Intelligence saving throw or take 1d8 psychic damage. The damage increases to 2d8 at 5th level and 3d8 at 11th level."],
            ["bard", 9, "As an action, you make a Charisma (Persuasion) check contested by a creature's Wisdom (Insight) check. If you succeed and the creature isn't hostile to you, it is charmed by you for 1 minute."])
        r = next(e for e in react["on"] if e["type"] == "reaction_option")
        self.assertEqual((r.get("save"), "expectedDamage" in r), (None, False))
        self.assertEqual([e["trigger"] for e in friend["on"] if e["type"] == "reaction_option"], ["other"])
        self.assertEqual([("expectedDamage" in e, e["save"]["ability"]) for e in grows["on"] if e["type"] == "action_option"], [(False, "int")])
        self.assertEqual([e.get("conditions") for e in calm["on"] if e["type"] == "action_option"], [None])

    def test_an_aura_names_its_saves(self):
        one, fear = read(["paladin", 7, "You and your allies within 10 feet of you have advantage on Wisdom saving throws."],
                         ["paladin", 7, "You and your allies within 10 feet of you have advantage on saving throws against being frightened."])
        self.assertEqual([(e["type"], e.get("abilities"), e.get("on")) for e in one["on"]],
                         [("advantage_rule", None, "Wisdom saving throws"), ("friend_help", ["wis"], None)])
        self.assertEqual(fear["on"], [])


@unittest.skipUnless(NODE, "needs node")
class OnTheSheet(unittest.TestCase):
    def test_the_buttons_say_and_do_it(self):
        got = ask(SHEET + """
const cost = { resource: 'Embers', amount: 2 };
const save = { type: 'hit_effect', save: { ability: 'wis', dc: 'str' }, conditions: ['frightened'], once: true, cost };
const heal = { type: 'self_help', gives: 'heal', amount: '4 + wis', when: 'bonus', cost }, temp = { type: 'self_help', gives: 'temp', amount: 'level', when: 'kill' };
const at = (current, t = 0) => ({ hp: { current, temp: t } });
const [c, d] = hero('fighter', [save, heal, temp, pool], at(3, 2));
const [a, b, t] = d.actions;
const press = (x, h = c, s = d) => { const r = acts.useAction(x, h, s); return r.error || [r.patch.hp || null, r.patch.resourceState?.Embers ?? null, r.told.map((y) => y.text).join()]; };
const [full, fd] = hero('fighter', [save, heal, temp, pool], at(d.hp.max));
const [down, dd] = hero('fighter', [heal, pool], { ...at(0), deathSaves: { successes: 1, failures: 2 } });
console.log(JSON.stringify([[a, b, t].map(acts.actionSays), acts.actionSays({ name: 'x' }), press(a), press(b), press(t), press(b, full, fd), acts.useAction(dd.actions[0], down, dd).patch.deathSaves]));""")
        says, other, a, b, t, full, saves = got
        self.assertEqual(says, ["After a hit, once a turn: WIS save, DC 14, or frightened until the end of your next turn", "As a Bonus Action: 6 Hit Points back",
                                "When you bring a foe to 0 Hit Points: 5 temporary Hit Points"])
        self.assertIsNone(other)
        self.assertEqual((a[0], a[1]), (None, 1))
        self.assertIn("WIS save, DC 14, or frightened", a[2])
        self.assertEqual((b[0]["current"], b[1]), (9, 1))
        self.assertEqual((t[0]["current"], t[0]["temp"], t[1]), (3, 5, None))
        self.assertEqual(full, "You are at full Hit Points, so nothing was used")
        self.assertEqual(saves, {"successes": 0, "failures": 0})

    def test_a_rule_that_cannot_be_right_is_named(self):
        got = ask("""
const { effectProblems, describeEffect } = await import(app + 'homebrew/effects.js');
const hit = { type: 'hit_effect', save: { ability: 'wis', dc: 'spell' }, conditions: ['prone'] }, self = { type: 'self_help', gives: 'heal', amount: '1d6', when: 'hit' };
const bad = (e) => effectProblems(e).map((p) => p.field);
console.log(JSON.stringify([bad(hit), bad(self), bad({ ...hit, save: null }), bad({ ...hit, save: { ability: 'wis', dc: 99 } }), bad({ ...hit, conditions: [] }), bad({ ...self, gives: 'gold' }), bad({ ...self, when: 'noon' }), bad({ ...self, amount: 'lots' }),
  describeEffect({ ...hit, cost: { resource: 'Embers', amount: 1 } }), describeEffect(self)]));""")
        self.assertEqual(got[:8], [[], [], ["save"], ["save"], ["conditions"], ["gives"], ["when"], ["amount"]])
        self.assertEqual(got[8:], ["On a hit, once a turn: WIS save or prone - 1 Embers", "Hit Points back for the hero: 1d6. When the hero hits"])


if __name__ == "__main__":
    unittest.main()
