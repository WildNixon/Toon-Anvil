"""A saving throw on a hit, and Hit Points the hero gives themselves.

Both are buttons on the sheet and are played in the written fights. A price must
come out between none at all and the same for nothing, and what is not read whole
is offered with its reason. Every sentence here is our own.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tests.test_items import NODE, ask
from tests.test_mapping_words import READ
from tests.test_priced_rules import PLAY, SHEET
from tests.test_written_campaign import rules
import extras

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

    def test_what_comes_of_itself_takes_no_part_of_the_turn(self):
        """It was pressed as an action: heroes gave up their attacks for what a kill or a hit gives, and laid a condition without a hit."""
        got = fights("""
const o = { seeds: 6, maxLevel: 10 }; const none = play('fighter', NONE, o);
for (const [when, gives] of [['kill', 'heal'], ['hit', 'temp'], ['turn', 'heal'], ['initiative', 'heal']]) {
  const p = play('fighter', [self({ when, gives, amount: '6d8' })], o);
  out[when] = p.hits > none.hits - 0.02 && p.hurt < none.hurt;
}
const { priced } = await import(app + 'sim/fitted.js');
const unarmed = (effect) => runCampaign({ classId: 'wizard', subclassId: 'probe', seed: 1, ...rest, maxLevel: 6, campaign, sources: { ...sources, homebrew: [brew('wizard', effect)] },
  fit: (sheet) => ({ ...priced(sheet), attacks: [] }) }).coverage.features.P || 0;
out.never = [hit({ conditions: ['stunned'] }), self({ when: 'hit', gives: 'heal', amount: '6d8' })].map(unarmed);
out.pressed = unarmed(self({ when: 'action', gives: 'heal', amount: '6d8' })) > 0;
""")
        self.assertEqual(got, {"kill": True, "hit": True, "turn": True, "initiative": True, "never": [0, 0], "pressed": True})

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

    def test_a_weak_use_leaves_the_pool_to_a_strong_one(self):
        """Every weak rule beside a strong one that the same pool pays for made the hero worse: nobody has to use it, and here everybody did."""
        got = fights("""
const cost = EMBER, o = { seeds: 8, maxLevel: 20 }; const strong = rider({ dice: '4d8', cost }), few = pool('2');
const points = (l) => 100 * scoreWritten(play('fighter', l, o), base).composite;
const none = play('fighter', NONE, o), base = play('fighter', [strong, few], o);
out.strong = 100 * scoreWritten(base, none).composite > 5;
for (const [k, l] of Object.entries({ stance: [stance({ cost: { resource: 'Embers', amount: 2 } }), { type: 'ac_bonus', value: 1, needsArmor: false, ...IN }], start: [self({ amount: '1', when: 'initiative', cost })],
  save: [hit({ save: { ability: 'wis', dc: 5 }, conditions: ['prone'], cost })], dice: [rider({ dice: '1d4', cost })], press: [self({ amount: '1d4', when: 'bonus', cost })],
  friend: [{ type: 'friend_help', name: 'P', gives: 'temp', amount: '1d4', to: 1, when: 'hit', cost }], blow: [{ type: 'action_option', name: 'P', action: 'bonus', expectedDamage: 2, cost }] })) {
  const [first, last] = [points([...l, strong, few]), points([strong, ...l, few])];
  out[k] = first > -1.5 && last > -1.5 || [first, last];
}
// What the pool has beyond the strong one is there for the weak one.
const much = play('fighter', [strong, pool('20', 'long')], o), both = play('fighter', [strong, rider({ dice: '1d4', cost }), pool('20', 'long')], o);
out.rest = both.hits > much.hits && both.spent('Embers') > much.spent('Embers');
""")
        self.assertEqual({k: v for k, v in got.items() if v is not True}, {})

    def test_of_what_could_follow_a_hit_the_best_goes(self):
        """The first in the list went, so a weak rule before a strong one took its place."""
        got = fights("""
const o = { seeds: 8, maxLevel: 20 }; const stun = (more) => hit({ save: { ability: 'wis', dc: 16 }, conditions: ['stunned'], ...more }), weak = (dc = 16) => hit({ save: { ability: 'wis', dc }, conditions: ['poisoned'] });
const of = (l, c = 'fighter') => play(c, l, o); const better = (a, b) => scoreWritten(a, b).composite > 0;
const alone = of([stun()]), first = of([weak(), stun()]);
out.either = same(first, of([stun(), weak()])); out.more = better(first, alone); out.likely = better(of([weak(20), stun()]), alone);
out.often = better(of([weak(), stun({ once: false })]), of([stun({ once: false })]));
const slot = (dice) => rider({ dice, cost: { slot: 1 } });
const [big, one, two] = [[slot('6d8')], [slot('6d8'), slot('1d4')], [slot('1d4'), slot('6d8')]].map((l) => of(l, 'paladin'));
out.slot = same(one, two) && one.hits > big.hits * 0.99;
const less = (dice) => ({ type: 'reaction_option', name: 'P', trigger: 'hit_by_attack', response: { kind: 'reduce_damage', dice } });
out.answer = of([less('1d4'), less('4d12')]).hurt <= of([less('4d12')]).hurt * 1.01;
""")
        self.assertEqual({k: v for k, v in got.items() if v is not True}, {})

    def test_a_stance_is_weighed_by_what_hangs_on_it(self):
        """Who said what it takes was never entered for these, and nobody said so."""
        got = fights("""
const { inert, notWeighed } = await import(app + 'sim/executable.js'); const { inFight } = await import(app + 'sim/ownhero.js');
const o = { seeds: 6 }; const none = play('fighter', NONE, o);
const roll = (on) => ({ type: 'advantage_rule', mode: 'advantage', on });
const less = { type: 'reaction_option', name: 'P', trigger: 'hit_by_attack', response: { kind: 'reduce_damage', dice: '4d12' } };
for (const [k, e] of Object.entries({ temp: self({ amount: '4d12' }), heal: self({ gives: 'heal', amount: '4d12' }), attacks: roll('attack rolls'), less })) {
  const p = play('fighter', [stance(), { ...e, ...IN }], o); out[k] = scoreWritten(p, none).composite > 0.02 && !p.broken;
}
const late = { hp: { type: 'hp_bonus', value: 200 }, first: { type: 'initiative_bonus', value: 5 }, start: self({ when: 'initiative' }), calm: { type: 'condition_immunity', conditions: ['Poisoned'] }, quick: roll('Initiative rolls') };
for (const [k, e] of Object.entries(late)) {
  const held = { ...e, ...IN };
  const said = (at) => notWeighed({ features: [{ name: 'Ember Cloak', effects: [stance({ default: at }), held] }] }, null, null, campaign).map((x) => x.name).join();
  out[k] = same(none, play('fighter', [stance(), held], o)) && inert(held, null, campaign) === 'all' && !inFight(held, new Set(), null, campaign) && inFight(e, new Set(), null, campaign)
    && inert(held) === inert(e) && said('off') === 'Ember Cloak' && said('on') === '';
}
""")
        self.assertEqual({k: v for k, v in got.items() if v is not True}, {})

    def test_another_ability_to_attack_with_is_no_duty(self):
        got = fights("""
const swap = (replace, by) => ({ type: 'ability_substitution', replace, with: by, scope: ['attack'] });
out.worse = same(play('fighter', NONE), play('fighter', [swap('str', 'int')])); out.better = play('wizard', [swap('str', 'int'), swap('dex', 'int')]).hits > 0;
const back = (dice) => ({ type: 'reaction_option', name: 'P', trigger: 'hit_by_attack', response: { kind: 'counterattack', ...(dice ? { dice } : {}) } });
out.dice = play('fighter', [back('9d12')]).hits > play('fighter', [back('1d4')]).hits && play('fighter', [back('1d4')]).hits > play('fighter', [back()]).hits;
""")
        self.assertEqual(got, {"worse": True, "better": True, "dice": True})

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

    def test_who_has_no_hit_points_written_down_has_all_of_them(self):
        """The sheet showed them whole, and a press of the button left them with what it had rolled."""
        got = ask(SHEET + """
const heal = { type: 'self_help', gives: 'heal', amount: '2d6', when: 'bonus', cost: { resource: 'Embers', amount: 2 } };
console.log(JSON.stringify([undefined, {}, { current: null }].map((hp) => { const [c, d] = hero('fighter', [heal, pool], { hp }); const r = acts.useAction(d.actions[0], c, d); return [d.hp.current === d.hp.max, r.error || null, r.patch?.hp.current > 0]; })));""")
        full = "You are at full Hit Points, so nothing was used"
        self.assertEqual(got, [[True, full, False], [True, full, False], [False, None, True]])

    def test_a_sum_with_dice_is_rolled_as_it_is_said(self):
        got = ask(SHEET + """
const { average, sumWords } = await import(app + 'core/dice.js');
const of = (more, scores = {}) => { const [c, d] = hero('fighter', [{ type: 'self_help', gives: 'heal', when: 'bonus', amount: '1d6', ...more }], { hp: { current: 0 }, deathSaves: { successes: 1, failures: 1 } });
  if (scores.cha) { c.abilities.cha = scores.cha; }
  return [c, scores.cha ? derive(c, { classes, equipment, srdEffects, homebrew: [{ id: 'b', name: 'B', kind: 'subclass', class: 'fighter', features: [{ id: 'f', name: 'Cinder', level: 3, text: 'x', effects: [{ type: 'self_help', gives: 'heal', when: 'bonus', amount: '1d6', ...more }] }] }], species: [], backgrounds: [], feats: [] }) : d]; };
const low = { die: () => 1, float: () => 0 };
const back = ([c, d]) => { const r = acts.useAction(d.actions[0], c, d, low); return [d.actions[0].mends, r.patch.hp.current, Boolean(r.patch.deathSaves)]; };
const hit = { type: 'reaction_option', name: 'R', trigger: 'takes_damage', response: { kind: 'reduce_damage', dice: '1d10 + cha' } };
console.log(JSON.stringify([back(of({ amount: '2d6-10' })), back(of({ amount: '1d6 + cha' }, { cha: 6 })), back(of({ amount: '1d6 - cha' }, { cha: 6 })), back(of({ amount: '1d6', min: 4 })), acts.actionSays(of({ amount: '1d6', min: 4 })[1].actions[0]),
  average('2d6 - 10'), sumWords([], -3), hero('fighter', [hit])[1].reactions[0].response.dice]));""")
        self.assertEqual(got, [["2d6 - 10", 0, False], ["1d6 - 2", 0, False], ["1d6 + 2", 3, True], ["1d6", 4, True], "As a Bonus Action: 1d6, at least 4, Hit Points back", -3, "0", "1d10 + 2"])


@unittest.skipUnless(NODE, "needs node")
class OutOfAPastedFile(unittest.TestCase):
    """A file can hold anything. What the check lets through must not throw anywhere later."""

    def test_whatever_passes_the_check_can_be_shown(self):
        got = ask(SHEET + """
const { EFFECT_TYPES, validateEffect, describeEffect } = await import(app + 'homebrew/effects.js');
const { sheetHtml } = await import(app + 'homebrew/sheet.js'); const { fromJson } = await import(app + 'homebrew/read-json.js');
const odd = ['prone', [null], [{}], {}, ['banana'], 'constructor', 'toString', true, 7, [[1, 2]], [[null, null]], [[1, 'constructor']], { ability: ['wis'] }, { ability: 'wis', dc: ['str'] },
  { resource: {}, amount: 1 }, 'on', [null, null], { 3: 'x' }, { 3: [null] }, [], null];
const bad = []; let passed = 0;
const tries = (what, f) => { try { f(); } catch (e) { bad.push(`${what}: ${e.message}`); } };
for (const [type, t] of Object.entries(EFFECT_TYPES)) for (const field of new Set([...Object.keys({ ...t.fields, ...t.measured, ...t.example }), 'name', 'text', 'cost', 'min', 'requiresToggle'])) for (const v of odd) {
  const e = { type, ...t.example, [field]: v }; const what = `${type}.${field} = ${JSON.stringify(v)}`; let wrong = [];
  tries(`check ${what}`, () => { wrong = validateEffect(e); });
  if (wrong.length) continue;
  passed += 1;
  tries(what, () => {
    describeEffect(e);
    const brew = { id: 'b', name: 'B', kind: 'subclass', class: 'fighter', features: [{ id: 'f', name: 'Cinder', level: 3, text: 'x', effects: [e] }] };
    const [c, d] = hero('fighter', [e], { hp: { current: 5 } });
    for (const a of d.actions) { acts.actionSays(a); acts.useAction(a, c, d); }
    acts.extrasFor(d); d.toggles.forEach(acts.stanceSays);
    sheetHtml(brew, 5, { classes, equipment, srdEffects, homebrew: [brew], species: [], backgrounds: [], feats: [] });
    fromJson(JSON.stringify(brew));
  });
}
console.log(JSON.stringify([bad.slice(0, 5), bad.length, passed > 500, validateEffect({ type: 'constructor' }).length]));""")
        self.assertEqual(got, [[], 0, True, 1])

    def test_one_bad_word_does_not_lose_the_rest_of_the_file(self):
        got = ask("""
const { fromJson } = await import(app + 'homebrew/read-json.js');
const ok = { type: 'ac_bonus', value: 1 };
const effects = [ok, { type: 'initiative_bonus', value: 'constructor' }, { type: 'self_help', gives: 'heal', when: 'hit', amount: 'toString' },
  { type: 'hit_effect', save: { ability: ['wis'] }, conditions: ['prone'] }, { type: 'hit_effect', save: { ability: 'wis', dc: ['str'] }, conditions: ['prone'] },
  { type: 'hit_effect', save: { ability: 'wis', dc: 'str' }, conditions: 'prone' }, { type: 'hit_effect', save: { ability: 'wis' }, conditions: ['banana'] },
  { type: 'self_help', gives: ['temp'], when: 'hit', amount: '1d6' }, { type: 'toggle', key: 'a', name: 'A', options: 'on' }, { type: 'toggle', key: 'a', name: 'A', options: [null, null] }];
const got = fromJson(JSON.stringify({ name: 'B', class: 'fighter', features: [{ name: 'Cinder', level: 3, text: 'A blow.', effects }] }));
const find = (x) => (Array.isArray(x) ? x.flatMap(find) : x && typeof x === 'object' ? [...(x.effects || []), ...Object.values(x).flatMap(find)] : []);
console.log(JSON.stringify([...new Set(find(got).map((e) => JSON.stringify(e)))]));""")
        self.assertEqual([json.loads(x) for x in got], [{"type": "ac_bonus", "value": 1}])

    def test_sums_have_a_ceiling_and_dice_are_only_added(self):
        got = ask("""
const { effectProblems } = await import(app + 'homebrew/effects.js');
const wrong = (e) => effectProblems(e).map((p) => p.say).join();
const self = (amount) => wrong({ type: 'self_help', gives: 'heal', when: 'hit', amount }); const more = (type, value) => wrong({ type, value });
console.log(JSON.stringify([
  ['2*1d6', '1d6*3', '(1d6 + 1) * 2', '10 - 1d6', '1000000000', '99999999*level', '99d12', '1d6 + 900 / level'].map(self),
  ['2d6 + 3', '2d6-10', '1d6 + 2d4 + cha', '1d8 + 2 * pb', 'level * 5', 'pb', '1d6 + (level / 2)'].map(self),
  [more('hp_bonus', '99999999*level'), more('speed_bonus', '99999999*level'), more('hp_bonus', '4000 / level'), more('save_bonus', [[1, '99*pb']]), wrong({ type: 'reaction_option', name: 'R', response: { kind: 'reduce_damage', dice: '2*1d6' } })],
  [more('hp_bonus', '2 * level'), more('hp_bonus', 'level * con'), more('save_bonus', 'pb'), more('initiative_bonus', 'level'), more('speed_bonus', '5 * pb'), more('attack_bonus', 'pb + cha'), wrong({ type: 'reaction_option', name: 'R', response: { kind: 'reduce_damage', dice: '1d10 + dex + level' } })]]));""")
        for said in (*got[0], *got[2]):
            self.assertRegex(said, r"^Dice can only be added|is the most$")
        self.assertEqual(set(got[1] + got[3]), {""})


    def test_a_price_a_least_and_feet_are_checked_for_every_kind(self):
        got = ask("""
const { effectProblems } = await import(app + 'homebrew/effects.js');
const bad = (e) => effectProblems(e).map((p) => p.field).join();
const help = { type: 'friend_help', gives: 'ac', amount: '1', to: 'all', when: 'always' }, act = { type: 'action_option', name: 'Cinder', action: 'bonus' }, blow = { type: 'damage_rider', trigger: 'on_hit', dice: '1d6' };
const pool = { type: 'resource', name: 'Embers', max: 'cha' };
console.log(JSON.stringify([
  [[1], [null], [{}], [], [[1, 'x']], [[5, 10], [1, 30]], 0].map((feet) => bad({ ...help, feet })), ['10', 30, [[1, 10], [18, 30]]].map((feet) => bad({ ...help, feet })),
  [{ amount: 5 }, { resource: {}, amount: 2 }, { resource: ' ', amount: 1 }, { resource: 'Embers', amount: 1.5 }, { resource: 'Embers' }].flatMap((cost) => [help, act, blow, { type: 'reaction_option', name: 'R' }].map((e) => bad({ ...e, cost }))),
  [help, act, blow].map((e) => bad({ ...e, cost: { resource: 'Embers', amount: 2 } })), [bad({ ...blow, cost: { slot: 1 } }), bad({ ...blow, cost: { slot: 0 } }), bad({ ...act, cost: { slot: 1 } })],
  [bad({ type: 'ac_bonus', value: 1, min: 'x' }), bad({ ...pool, min: 'x' }), bad({ ...help, min: 1.5 }), bad({ ...pool, min: 1 })]]));""")
        self.assertEqual(set(got[0]), {"feet"})
        self.assertEqual(set(got[1] + got[3]), {""})
        self.assertEqual(set(got[2]), {"cost"})
        self.assertEqual(got[4:], [["", "cost", "cost"], ["value", "max", "amount", ""]])


@unittest.skipUnless(NODE, "needs node")
@unittest.skipIf(extras.missing(extras.WRITE_PDF), "reportlab is not installed")
class OnPaper(unittest.TestCase):
    def test_the_pdf_says_the_price_and_when(self):
        import make_pdf                                          # noqa: PLC0415
        sheet = ask(SHEET + """
const { sheetJson } = await import(app + 'homebrew/sheet.js');
const cost = { resource: 'Embers', amount: 2 };
const effects = [pool, { type: 'damage_rider', trigger: 'on_hit', dice: '1d6', damageType: 'fire', cost }, { type: 'hit_effect', save: { ability: 'wis', dc: 14 }, conditions: ['prone'], once: true, cost },
  { type: 'toggle', key: 'ash', name: 'Ash Cloak', options: [{ key: 'off', label: 'Off' }, { key: 'on', label: 'On' }], default: 'off', endsOnRest: true, action: 'bonus', cost }];
const brew = { id: 'b', name: 'Cinder Path', kind: 'subclass', class: 'fighter', features: [{ id: 'f', name: 'Cinder Lash', level: 3, text: 'x', effects }] };
console.log(JSON.stringify(sheetJson(brew, 5, { classes, equipment, srdEffects, homebrew: [brew], species: [], backgrounds: [], feats: [] })));""")
        said = []
        real = make_pdf.Paragraph
        make_pdf.Paragraph = lambda text, *more: said.append(text) or real(text, *more)
        try:
            with tempfile.TemporaryDirectory() as d:
                make_pdf.build(sheet, Path(d) / "a.pdf")
        finally:
            make_pdf.Paragraph = real
        page = "\n".join(said)
        self.assertIn("+1d6 fire on a hit for 2 Embers", page)
        self.assertIn("After a hit, once a turn: WIS save, DC 14, or prone", page)
        self.assertRegex(page, r"Ash Cloak:.*for 2 Embers")


if __name__ == "__main__":
    unittest.main()
