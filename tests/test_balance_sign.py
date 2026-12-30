"""The balance score has the right sign: tough counts as strong, a button counts as nothing.

A standard subclass gets one more feature and is measured by the one without it,
with the same dice. Real campaigns to level 20, by tune() itself, so the first class takes a while.
What is not held here: that a single point of armour class is seen, and that a
price for an action means anything.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor

from tests.test_items import NODE, READER, ROOT, ask
from tests.test_v36_homebrew import GUARD, QUICK, Bench
from tests.test_words import setUpModule, tearDownModule  # noqa: F401

CAMPAIGNS = """
const { runCampaign } = await import(app + 'sim/campaign.js');
const { SIBLING, ...t } = await import(app + 'sim/tune.js');
const c = {}; for (const k of ['classes', 'species', 'backgrounds', 'feats', 'equipment', 'monsters', 'spells']) c[k] = await read(`compendium/${k}.json`);
const { monsters, spells, ...lists } = c;
const srdEffects = await read('srd-effects.json'); const { mechanics } = await read('spell-mechanics.json');
const rules = { monsters, spells, mechanics };
const its = (k) => c.classes.find((x) => x.id === k).subclasses.find((s) => s.id === SIBLING[k]);
const planted = (k, effects) => ({ ...its(k), id: 'planted', class: k, features: [
  ...its(k).features.map((f) => ({ ...f, effects: f.effects?.length ? f.effects : srdEffects[k]?.[f.name] || [] })),
  { id: 'p', name: 'Lamp Dance', level: 3, text: '', effects }] });
const play = (k, brew, seed, maxLevel = 20) => runCampaign({ ...rules, sources: { ...lists, srdEffects, homebrew: [brew] }, classId: k, subclassId: brew.id, seed, maxLevel });
const mean = (list) => Object.fromEntries(Object.keys(list[0]).map((k) => [k, list.reduce((n, m) => n + m[k], 0) / list.length]));
const act = (more) => ({ type: 'action_option', name: 'Lamp Dance', action: 'bonus', ...more });
const cost = { resource: 'Lamp Light', amount: 1 };
const pool = { type: 'resource', name: 'Lamp Light', max: '1', recharge: 'short' };
const PLANT = { resist: [{ type: 'resistance', types: ['bludgeoning', 'piercing', 'slashing'] }], hp2: [{ type: 'hp_bonus', value: '2*level' }],
  idle: [act()], prone: [act({ save: { ability: 'str', dc: 'spell' }, conditions: ['prone'], forcedMove: 15 })],
  paid: [act({ cost }), pool], paidturn: [act({ action: 'magic', cost, save: { ability: 'wis', dc: 'spell' }, conditions: ['frightened'] }), pool],
  area: [act({ action: 'action', expectedDamage: 28, aoe: true })], heals: [{ type: 'always_prepared_spells', byLevel: { 3: ['Cure Wounds', 'Healing Word'] } }],
  feeble: [act({ action: 'action', expectedDamage: 3 })], strong: [act({ action: 'magic', expectedDamage: 40 })],
  empty: [act({ cost, conditions: ['frightened'] }), { ...pool, max: 'cha' }], bare: [{ ...pool, max: 'cha' }], hollow: [{ ...pool, max: '0' }],
  blow: [act({ expectedDamage: 9 })], second: [act({ name: 'Lamp Wink' }), act({ expectedDamage: 9 })], paidblow: [act({ expectedDamage: 9, cost }), pool] };
// By the way the app itself makes the number, and not by a sum of our own.
const HAD = {};
const number = async (k, effects, seeds) => {
  const got = await t.tune({ ...rules, sources: { ...lists, srdEffects, homebrew: [] }, brew: planted(k, effects), seeds, maxRounds: 0, measured: { sibling: HAD[`${k}${seeds}`] } });
  HAD[`${k}${seeds}`] = got.sibling;
  return got.baselineScore.composite;
};
const out = {};
"""


def long(script):
    done = subprocess.run([NODE, "--input-type=module", "-e", READER + CAMPAIGNS + script + "\nconsole.log(JSON.stringify(out));", str(ROOT)],
                          capture_output=True, text=True, encoding="utf-8", timeout=1200)
    if done.returncode:
        raise AssertionError(done.stderr[-800:])
    return json.loads(done.stdout)


CLASSES = ["barbarian", "bard", "cleric", "druid", "fighter", "monk", "paladin", "ranger", "rogue", "sorcerer", "warlock", "wizard"]


@unittest.skipUnless(NODE, "node is not installed")
class TheSign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ask_for = lambda some: long("""
for (const k of %s) {
  out[k] = {};
  for (const [name, seeds] of [['resist', 4], ['hp2', 4], ['idle', 1], ['prone', 1], ['paid', 1], ['paidturn', 1], ['area', 1], ['heals', 1], ['empty', 1], ['bare', 1], ['hollow', 1],
    ['feeble', 4], ['strong', 1], ['blow', 1], ['second', 1], ['paidblow', 1]]) out[k][name] = await number(k, PLANT[name], seeds);
}""" % json.dumps(some))  # noqa: E731
        with ThreadPoolExecutor(2) as two:
            cls.got = {k: v for part in two.map(ask_for, (CLASSES[::2], CLASSES[1::2])) for k, v in part.items()}

    def of(self, what):
        return {k: v[what] for k, v in self.got.items()}

    def test_a_tough_hero_is_never_weaker_for_it(self):
        self.assertEqual(len(self.got), 12)
        for what in ("resist", "hp2"):
            low = [k for k, n in self.of(what).items() if n < 0]
            self.assertLessEqual(len(low), 1, f"{what} lowers the number for {low}")

    def test_an_action_without_an_effect_moves_the_number_by_nothing(self):
        # Paid from a pool that a short rest fills, it sent the whole party to rest: 17 points for nothing.
        for what in ("idle", "prone", "paid", "paidturn", "empty", "bare", "hollow"):
            with self.subTest(what):
                self.assertEqual(self.of(what), dict.fromkeys(CLASSES, 0))

    def test_an_empty_pool_of_magic_sends_nobody_to_rest_either(self):
        got = ask('''
const { fitted } = await import(app + 'sim/fitted.js'); const { shouldShortRest } = await import(app + 'sim/policy.js');
const pool = (name, current, max) => ({ name, current, max, recharge: 'short' });
const rests = (...resources) => shouldShortRest(fitted({ hp: { current: 9, max: 9 }, attacks: [], resources, saveDcs: [{ points: { pool: 'Glow' } }] }), 1);
console.log(JSON.stringify([rests(pool('Glow', 0, 0)), rests(pool('Glow', 0, 4)), rests(pool('Glow', 4, 4)), rests(pool('Odd', 0, 4))]));''')
        self.assertEqual(got, [False, True, False, False], "a spent pool of magic is a reason to rest, as pact slots are")

    def test_what_is_named_as_not_weighed_moves_it_by_nothing_too(self):
        for what in ("area", "heals"):
            with self.subTest(what):
                self.assertEqual(self.of(what), dict.fromkeys(CLASSES, 0))

    def test_an_action_nobody_has_to_use_is_no_loss(self):
        self.assertEqual({k: n for k, n in self.of("feeble").items() if n < -0.10}, {})
        self.assertEqual({k: n for k, n in self.of("strong").items() if n <= 0.05}, {}, "a Magic action is the action of the turn")

    def test_a_blow_counts_whatever_stands_before_it_and_its_price_makes_it_no_stronger(self):
        self.assertEqual({k: n for k, n in self.of("blow").items() if n <= 0.05}, {})
        self.assertEqual(self.of("second"), self.of("blow"), "the idle one before it takes no turn from it")
        self.assertEqual({k: v for k, v in self.got.items() if not 0 < v["paidblow"] < v["blow"]}, {})


MAP = """
const { acceptSuggestions, suggestForFeature } = await import(app + 'homebrew/mapping.js');
const from = (k, name, text) => acceptSuggestions({ class: k, features: [{ id: 'p', name, level: 3, text, suggestions: suggestForFeature({ id: 'p', name, level: 3, text }, { class: k }) }] }).features[0].effects;
const WARD = 'When you are hit by an attack, you can use your Reaction to halve the damage.'; const ONCE = " Once you use this feature, you can't use it again until you finish a Long Rest.";
"""


@unittest.skipUnless(NODE, "node is not installed")
class TheReaction(unittest.TestCase):
    def test_one_with_a_limit_is_weaker_than_the_same_without(self):
        got = long(MAP + """
for (const k of ['fighter', 'rogue', 'cleric']) {
  const once = from(k, 'Lamp Ward', WARD + ONCE);
  out[k] = [await number(k, from(k, 'Lamp Ward', WARD), 2), await number(k, once, 2), await number(k, once.map(({ cost: _, ...e }) => e), 2)];
}""")
        for k, (free, once, saved) in got.items():
            with self.subTest(k):
                self.assertGreater(free, 0)
                self.assertLess(once, free * 0.75, "once a day is not every round")
                self.assertEqual(saved, once, "a rule that was saved without its price is weighed with it too")

    def test_its_price_is_its_own_or_that_of_its_sentence(self):
        got = ask(MAP + """
const cost = (k, text) => from(k, 'Lamp Ward', text).find((e) => e.type === 'reaction_option').cost;
console.log(JSON.stringify([cost('fighter', WARD), cost('fighter', WARD + ONCE), cost('monk', 'When you are hit by an attack, you can use your Reaction to expend 1 Focus Point and halve the damage.'),
  cost('monk', WARD + ' Afterwards you can expend 1 Focus Point to walk away.')]));""")
        self.assertEqual(got, [None, {"resource": "Lamp Ward", "amount": 1}, {"resource": "Focus Points", "amount": 1}, None])


@unittest.skipUnless(NODE, "node is not installed")
class TheDice(unittest.TestCase):
    def test_dice_that_hurt_no_foe_are_no_damage(self):
        got = ask(MAP + """
const does = (text) => from('fighter', 'Lamp Deal', `As a Bonus Action, ${text}`).find((e) => e.type === 'action_option').expectedDamage ?? null;
console.log(JSON.stringify({ none: ['an ally within 30 feet takes 1d10 less damage from each attack.', 'an ally takes 1d10 fewer points of damage.', 'you lessen a blow by 1d8 damage. You reduce it by 1d8 points of damage.',
    'you take 1d6 Necrotic damage and shine.', 'you then take 2d6 Fire damage.', 'you deal 1d6 Fire damage to yourself.', 'you regain 2d8 Hit Points when you take damage.', 'you subtract 1d8 from the damage.'].map(does),
  some: ['one creature takes 2d6 Force damage.', 'you take 1d6 Necrotic damage, and one creature takes 2d6 Force damage.', 'a foe near you must save or take 2d6 Cold damage.', 'you deal 2d6 Force damage.', 'you both take 2d6 Fire damage.',
    'you reduce its Speed to 0 and it takes 2d6 Cold damage.', 'the creature that hit you takes 2d6 Fire damage.', 'you regain 1d8 Hit Points and it takes 2d6 Fire damage.'].map(does) }));""")
        self.assertEqual(got["none"], [None] * 8)
        self.assertEqual(got["some"], [7] * 8)


@unittest.skipUnless(NODE, "node is not installed")
class TheCampaign(unittest.TestCase):
    # Of the campaign as it was before the falls were counted (103d858). Another number here is another
    # campaign: then CAMPAIGN in app/sim/measured.js moves too, and the bars are measured anew.
    AS_BEFORE = {"fighter": "ef3e9d9db88e139f", "wizard": "ac83743766fe00ef", "monk": "a49c615ef3b353f0"}

    def test_it_plays_to_the_digit_as_before_and_counts_the_falls_beside_it(self):
        got = long("""
for (const [k, seed] of [['fighter', 0], ['wizard', 1], ['monk', 2]]) {
  const r = runCampaign({ ...rules, sources: { ...lists, srdEffects, homebrew: [] }, classId: k, subclassId: SIBLING[k], seed });
  const { falls, fallRate, wipes, downed, encounters } = r.metrics;
  out[k] = { falls, fallRate, wipes, downed, encounters, by: r.campaign, levels: r.perLevel.reduce((n, l) => n + l.falls, 0) };
  delete r.campaign; delete r.metrics.falls; delete r.metrics.fallRate; r.perLevel.forEach((l) => { delete l.falls; });
  out[k].text = JSON.stringify(r);
}""")
        for k, r in got.items():
            with self.subTest(hero=k):
                self.assertEqual(hashlib.sha256(r["text"].encode()).hexdigest()[:16], self.AS_BEFORE[k])
                self.assertGreater(r["falls"], r["downed"], "counted before the allies pick the hero up")
                self.assertGreaterEqual(r["falls"], r["wipes"])
                self.assertLessEqual(r["falls"], r["encounters"], "once a fight")
                self.assertEqual((r["falls"], r["by"]), (r["levels"], 1))
                self.assertAlmostEqual(r["fallRate"], r["falls"] / r["encounters"], 4)


@unittest.skipUnless(NODE, "node is not installed")
class TheWord(unittest.TestCase):
    def test_with_something_not_weighed_it_is_never_under(self):
        got = ask("""
const b = await import(app + 'homebrew/balance.js'); const x = await import(app + 'sim/executable.js'); const { wordOf } = await import(app + 'sim/tune.js');
const f = (name, ...effects) => ({ id: name, name, level: 3, text: '', effects, suggestions: effects.map((effect) => ({ effect, confidence: 1 })) });
const plate = f('Frost Plate', { type: 'ac_formula', base: 13, ability: 'dex' });
const hum = f('Quiet Step', { type: 'action_option', name: 'Quiet Step', action: 'bonus' });
const blow = f('Lamp Strike', { type: 'action_option', name: 'Lamp Strike', action: 'bonus', expectedDamage: 7 });
const push = f('Lamp Push', { type: 'action_option', name: 'Lamp Push', action: 'bonus', expectedDamage: 7, forcedMove: 10 });
const words = f('Lamp Word', { type: 'reaction_option', trigger: 'other', response: { kind: 'other' } });
const halve = f('Lamp Ward', { type: 'reaction_option', trigger: 'takes_damage', response: { kind: 'reduce_damage', halve: true } });
const brew = (...features) => ({ id: 'a', name: 'a', class: 'fighter', features });
const left = x.notWeighed(brew(plate, hum, blow, push, words, halve));
const out = { left, says: x.notWeighedWords(left), one: x.notWeighedWords(left.slice(0, 1)), none: x.notWeighedWords([]), beside: x.notWeighed(brew(plate, hum), brew(hum)) };
out.words = [[-0.3, []], [-0.3, left], [0.3, left], [-0.05, left]].map(([n, l]) => wordOf(n, l));
const at = (after, l) => b.groupOf({ status: 'done', brew: brew(plate, hum), result: { after, before: after, applied: [], axes: { dDmg: after, dSurv: after }, left: l } });
out.groups = [at(-0.3, []), at(-0.3, left), at(0.3, left), at(-0.05, left)];
out.say = [b.offWords(-0.3, left), b.offWords(0.3, left), b.offWords(-0.3)];
console.log(JSON.stringify(out));""")
        self.assertEqual(got["left"], [{"name": "Quiet Step", "more": False}, {"name": "Lamp Push", "more": True}, {"name": "Lamp Word", "more": False}])
        self.assertEqual(got["says"], "Not weighed: Quiet Step, Lamp Push beyond its damage, Lamp Word. No fight shows what they do.")
        self.assertEqual((got["one"], got["none"]), ("Not weighed: Quiet Step. No fight shows what it does.", ""))
        self.assertEqual(got["beside"], [], "what its neighbour has too is no difference")
        self.assertEqual(got["words"], ["under", "atleast", "over", "level"])
        self.assertEqual(got["groups"], ["off", "atleast", "off", "level"])
        self.assertEqual(got["say"], ["at least level (30% under without what is not weighed)", "30% over", "30% under"])

    def test_damage_to_an_area_healing_and_a_whole_turn_are_named(self):
        got = ask("""
const x = await import(app + 'sim/executable.js'); const { leftOut } = await import(app + 'sim/tune.js'); const { wordOf } = await import(app + 'sim/tune.js');
const book = { spells: await read('compendium/spells.json'), ...(await read('spell-mechanics.json')) };
const f = (name, ...effects) => ({ id: name, name, level: 3, text: '', effects });
const act = (name, action, more) => f(name, { type: 'action_option', name, action, ...more });
const gives = (name, ...spells) => f(name, { type: 'always_prepared_spells', byLevel: { 3: spells } });
const said = (...features) => { const left = leftOut({ id: 'a', name: 'a', class: 'fighter', features }, { classes: [] }, book); return [x.notWeighedWords(left), wordOf(-0.3, left)]; };
const out = { area: said(act('Reed Burst', 'action', { expectedDamage: 28, aoe: true })), turn: said(act('Reed Blow', 'magic', { expectedDamage: 9 })),
  heals: said(gives('Warm Hand', 'Cure Wounds', 'Fire Bolt')), fire: said(gives('Hot Hand', 'Fire Bolt')), free: said(act('Reed Edge', 'free', { expectedDamage: 9 })), blow: said(act('Reed Jab', 'bonus', { expectedDamage: 9 })) };
out.beside = x.notWeighed({ features: [gives('Warm Hand', 'Cure Wounds')] }, { features: [gives('Life', 'Bless', 'Cure Wounds')] }, book);
const split = x.executableSplit({ features: [f('a', { type: 'temp_hp', value: 'level' }), act('b', 'bonus', {}), act('c', 'bonus', { expectedDamage: 4 })] });
out.split = [split.executed, split.inert, Object.keys(split.reasons).sort()];
console.log(JSON.stringify(out));""")
        self.assertEqual(got["area"], ["Not weighed: Reed Burst. Only damage to one foe is in the number, and not damage to an area.", "atleast"])
        self.assertEqual(got["turn"], ["Weighed only in part: Reed Blow. It takes the place of an attack, and its damage is counted but not taken off the foe, so the number can come out far too low.", "atleast"])
        self.assertEqual(got["heals"], ["Not weighed: the healing in Warm Hand. No spell heals anybody in these fights.", "atleast"])
        self.assertEqual(got["free"], ["Not weighed: Reed Edge. No fight shows what it does.", "atleast"], "no hero in a fight ever presses it")
        self.assertEqual((got["fire"], got["blow"], got["beside"]), (["", "under"], ["", "under"], []))
        self.assertEqual(got["split"], [{"action_option": 1}, {"temp_hp": 1, "action_option": 1}, ["action_option", "temp_hp"]], "no sheet gives a hero temporary hit points of a feature")

    def test_what_is_only_in_words_is_named_and_never_makes_it_under(self):
        got = ask('''
const x = await import(app + 'sim/executable.js'); const { leftOut, wordOf } = await import(app + 'sim/tune.js'); const b = await import(app + 'homebrew/balance.js');
const book = { spells: await read('compendium/spells.json'), ...(await read('spell-mechanics.json')) };
const f = (name, ...effects) => ({ id: name, name, level: 3, text: `${name}.`, effects, suggestions: effects.map((effect) => ({ effect, confidence: 1 })) });
const its = { id: 'champion', name: 'Champion', features: [f('Reed Lore')] };
const said = (...features) => { const left = leftOut({ id: 'a', class: 'fighter', features }, { classes: [{ id: 'fighter', subclasses: [its] }] }, book); return [x.notWeighedWords(left), wordOf(-0.3, left)]; };
const edge = f('Edge', { type: 'damage_rider', dice: '1d4', trigger: 'on_hit' });
const out = { words: said(edge, f('Reed Heart'), f('Reed Song', { type: 'narrative_only' })), one: said(edge, f('Reed Heart')), hearts: said(edge, f('Reed Heart', { type: 'temp_hp', value: 'level' })),
  saves: said(edge, f('Reed Eyes', { type: 'advantage_rule', mode: 'advantage', on: 'Dexterity saving throws' })), sneak: said(edge, f('Soft Foot', { type: 'advantage_rule', mode: 'advantage', on: 'Stealth checks' })),
  skill: said(edge, f('Reader', { type: 'proficiency', kind: 'skill', values: ['Arcana'] })), theirs: said(edge, f('Reed Lore')), common: said(edge, f('Ability Score Improvement'), f('Extra Attack')),
  pool: said(edge, f('Embers', { type: 'resource', name: 'Embers', max: '3' })), full: said(edge, f('Hide', { type: 'hp_bonus', value: 'level' }), f('Plate', { type: 'ac_bonus', value: 1 })) };
const brew = (...features) => ({ id: 'a', class: 'fighter', features });
out.seen = [b.seenWords(brew(f('Reed Eyes', { type: 'advantage_rule', mode: 'advantage', on: 'Dexterity saving throws' }))), b.countsOf(brew(edge, f('Hide', { type: 'hp_bonus', value: 'level' }))).counted];
console.log(JSON.stringify(out));''')
        self.assertEqual(got["words"], ["Not weighed: Reed Heart, Reed Song. They have no rule yet, only words.", "atleast"])
        self.assertEqual(got["one"], ["Not weighed: Reed Heart. It has no rule yet, only words.", "atleast"])
        self.assertEqual(got["hearts"], ["Not weighed: Reed Heart. No fight shows what it does.", "atleast"])
        self.assertEqual(got["saves"], ["Not weighed: Reed Eyes. No fight shows what it does.", "atleast"])
        self.assertEqual(got["pool"], ["Not weighed: Embers. No fight shows what it does.", "atleast"])
        for what in ("sneak", "skill", "theirs", "common", "full"):
            self.assertEqual(got[what], ["", "under"], what)
        self.assertEqual(got["seen"], ["0 of its 1 features are in the measure. Left out: 1 with rules no fight shows.", 2])

    def test_a_kind_of_rule_is_in_the_measure_when_it_moves_a_fight_and_only_then(self):
        got = long('''
const { EFFECT_TYPES } = await import(app + 'homebrew/effects.js'); const { inFight } = await import(app + 'sim/ownhero.js'); const { playFitted } = await import(app + 'sim/fitted.js');
// Strong enough to be seen in one campaign. What is not here is its own example.
const strong = { ac_formula: { base: 18, ability: 'dex' }, ac_bonus: { value: 4, needsArmor: false }, save_bonus: { value: 8 }, ability_set: { ability: 'con', value: 26 }, crit_range: { range: 10 }, unarmed_strike: { die: '4d12', types: ['force'] },
  ability_substitution: { replace: 'int', with: 'dex', scope: ['save_dc', 'spell_attack'] }, resistance: { types: ['slashing', 'piercing', 'bludgeoning'] }, immunity: { types: ['slashing', 'piercing', 'bludgeoning'] }, advantage_rule: { mode: 'advantage', on: 'Dexterity saving throws' },
  action_option: { action: 'bonus', expectedDamage: 9 }, reaction_option: { trigger: 'takes_damage', response: { kind: 'reduce_damage', halve: true } }, always_prepared_spells: { byLevel: { 3: ['Scorching Ray'], 5: ['Fireball'] } }, damage_rider: { trigger: 'on_hit', dice: '3d6', damageType: 'force' },
  hit_effect: { save: { ability: 'wis', dc: 20 }, conditions: ['frightened'], once: true }, self_help: { gives: 'heal', amount: '4d8', when: 'turn' },
  initiative_bonus: { value: 20 }, extra_attacks: { value: 4 }, attack_bonus: { value: 10 }, damage_bonus: { value: 10 }, hp_bonus: { value: '5 * level' }, spell_dc: { value: 5 }, speed_bonus: { value: 30 } };
const run = (k, effects) => { const brew = planted(k, effects); const { metrics } = playFitted({ ...rules, sources: { ...lists, srdEffects, homebrew: [brew] }, classId: k, subclassId: brew.id, seed: 0, maxLevel: 12 }); return JSON.stringify([metrics.dpr, metrics.fallRate]); };
const plain = { fighter: run('fighter', []), wizard: run('wizard', []), cleric: run('cleric', []) };
for (const type of Object.keys(EFFECT_TYPES)) {
  if (type === 'resource') continue;                 // counts with what it pays for
  const e = { type, ...(strong[type] || EFFECT_TYPES[type].example) };
  out[type] = [Object.keys(plain).some((k) => run(k, [e]) !== plain[k]), Boolean(inFight(e, new Set(), rules))];
}''')
        self.assertEqual({k: v for k, v in got.items() if v[0] != v[1]}, {}, "[it moved a fight, it is said to]")
        self.assertGreater(sum(v[0] for v in got.values()), 10)

    def test_the_list_counts_a_pool_only_with_what_it_pays_for(self):
        got = ask("""
const b = await import(app + 'homebrew/balance.js'); const { SIBLING } = await import(app + 'sim/tune.js');
const f = (name, ...effects) => ({ id: name, name, level: 3, text: '', effects, suggestions: effects.map((effect) => ({ effect, confidence: 1 })) });
const pool = { type: 'resource', name: 'Lamp Step', max: '1', recharge: 'short' }; const cost = { resource: 'Lamp Step', amount: 1 };
const step = f('Lamp Step', { type: 'action_option', name: 'Lamp Step', action: 'bonus', cost }, pool);
const jab = f('Lamp Jab', { type: 'action_option', name: 'Lamp Jab', action: 'bonus', cost, expectedDamage: 5 });
const edge = f('Edge', { type: 'damage_rider', dice: '1d4', trigger: 'on_hit' });
const brew = (...features) => ({ id: 'a', name: 'a', class: 'fighter', features });
const out = { seen: b.seenWords(brew(step, edge)), why: b.whyNot(brew(step), SIBLING), paid: b.countsOf(brew(f('Light', pool), jab)).counted, idle: b.countsOf(brew(f('Light', pool), step)).counted,
  thin: [b.thinWords({ brew: brew(step, edge), result: { after: 0.1, axes: { dDmg: 0.2, dSurv: 0 } } }), b.thinWords({ brew: brew(step, step, edge), result: { after: 0.1, axes: { dDmg: 0.2, dSurv: 0 } } })] };
const m = (after, axes) => b.mostly({ after, axes });
out.mostly = [m(0.3, { dDmg: 0.1, dSurv: 0.5 }), m(-0.3, { dDmg: -0.1, dSurv: -0.5 }), m(0.3, { dDmg: 0.7, dSurv: -0.1 }), m(-0.3, { dDmg: -0.7, dSurv: 0.1 })];
console.log(JSON.stringify(out));""")
        self.assertEqual(got["seen"], "1 of its 2 features is in the measure. Left out: 1 with rules no fight shows.")
        self.assertEqual(got["why"], "Not weighed: Lamp Step. No fight shows what it does.", "by its name, and as beside a number")
        self.assertEqual((got["paid"], got["idle"]), (2, 0))
        self.assertEqual([bool(x) for x in got["thin"]], [False, True])
        self.assertEqual(got["mostly"], [f"Mostly because {w}." for w in ("the hero goes down less often", "the hero goes down more often", "it does more damage", "it does less damage")])

    def test_the_search_raises_no_price_till_nobody_can_pay_it(self):
        got = long("""
const f = (name, ...effects) => ({ id: name, name, level: 3, text: '', effects });
const knobs = (brew, holds) => t.findKnobs(brew, holds).map((k) => [k.path, k.steps(k.get(brew))]);
const button = f('Hollow Gaze', act({ cost, save: { ability: 'wis', dc: 'spell' }, conditions: ['frightened'] }), pool);
const jab = f('Lamp Jab', act({ cost, expectedDamage: 9 }), pool);
out.idle = knobs({ features: [button] });
out.jab = [knobs({ features: [jab] }, () => 1), knobs({ features: [jab] }, () => 3), knobs({ features: [f('Lamp Jab', act({ cost: { ...cost, amount: 3 }, expectedDamage: 9 }))] }, () => 1)];
out.table = knobs({ features: [f('Odd Luck', { type: 'trigger', on: 'nat_roll', natRange: [1], rollTable: 'Luck' })] });
// Far too strong by what it is told, so the search tries all there is to try.
const go = async (k, ...features) => { const seen = []; const brew = { id: 'hot', name: 'Hot', class: k, features };
  const r = await t.tune({ ...rules, sources: { ...lists, srdEffects, homebrew: [brew] }, brew, seeds: 1, maxRounds: 1, maxLevel: 6, onProgress: (x) => seen.push([x.knob, x.to]),
    measured: { sibling: { stDpr: 2, fallRate: 0.9 }, siblingB: { stDpr: 2, fallRate: 0.9 } } });
  return { seen, applied: r.applied.map((a) => a.knob) }; };
out.rogue = await go('rogue', button, f('Ember Edge', { type: 'damage_rider', dice: '1d4', damageType: 'fire', trigger: 'on_hit' }));
out.fighter = await go('fighter', jab);
out.focus = await go('monk', f('Lamp Palm', act({ cost: { resource: 'Focus Points', amount: 1 }, expectedDamage: 9 })));
""")
        self.assertEqual((got["idle"], got["table"]), ([], []), "what no fight weighs has no number to turn")
        self.assertEqual(got["jab"], [[["cost.amount", []]], [["cost.amount", [2]]], [["cost.amount", [2]]]])
        self.assertEqual({k for k, _ in got["rogue"]["seen"]}, {"Ember Edge: bonus damage"})
        self.assertEqual(got["fighter"], {"seen": [], "applied": []}, "its pool holds one")
        self.assertEqual(got["focus"]["seen"], [["Lamp Palm: resource cost", 2]], "the pool of the class holds three by then")

    def test_no_number_is_made_stronger_to_make_up_for_what_is_not_weighed(self):
        got = long("""
const { tune } = t;
const weak = (more) => ({ id: 'weak', name: 'Weak', class: 'fighter', features: [
  { id: 'a', name: 'Frail', level: 3, text: '', effects: [{ type: 'hp_bonus', value: '-3*level' }, { type: 'damage_rider', dice: '1d4', damageType: 'fire', trigger: 'on_hit' }] }, ...more] });
const idle = { id: 'p', name: 'Lamp Dance', level: 3, text: '', effects: PLANT.idle };
const go = async (brew) => { const r = await tune({ ...rules, sources: { ...lists, srdEffects, homebrew: [brew] }, brew, seeds: 1, maxRounds: 1, maxLevel: 8,
  measured: { mine: { stDpr: 5, fallRate: 0.6 }, sibling: { stDpr: 10, fallRate: 0.3 } } }); return [r.history.length, r.applied.length, r.reason, r.left, r.by]; };
out.idle = await go(weak([idle]));
out.words = await go(weak([{ id: 'w', name: 'Reed Heart', level: 3, text: 'You gain Temporary Hit Points.', effects: [] }]));
""")
        self.assertEqual(got["idle"][:2], [1, 0], "not one campaign was played for it")
        self.assertIn("not weighed", got["idle"][2])
        self.assertEqual(got["idle"][3], [{"name": "Lamp Dance", "more": False}])
        self.assertEqual((got["words"][:2], got["words"][3]), ([1, 0], [{"name": "Reed Heart", "more": False, "why": "words"}]))
        self.assertEqual(got["idle"][4], {"campaign": 1, "measure": 4}, "the answer says where it came from")

    def test_the_bars_are_the_ones_that_are_used(self):
        bars = json.loads((ROOT / "sim" / "bars.json").read_text(encoding="utf-8"))
        got = ask("""
const t = await import(app + 'sim/tune.js'); const m = await import(app + 'sim/measured.js'); const b = await import(app + 'homebrew/balance.js'); const v = await import(app + 'sim/vectors.js');
const s = t.score({ stDpr: 12, fallRate: 0.25, wipeRate: 1, cpa: 9 }, { stDpr: 10, fallRate: 0.5, wipeRate: 0, cpa: 0 });
console.log(JSON.stringify({ fall: t.FALL_SCALE, band: [t.HOW.band, b.BAND], by: [m.CAMPAIGN, m.MEASURE_VERSION, v.MEASURE_VERSION], s, key: b.answerKey({ key: 'k' }), axes: v.AXES }));""")
        self.assertEqual((bars["version"], bars["fallRateScale"], [0.10, 0.10]), (3, got["fall"], got["band"]))
        self.assertNotIn("balanceBand", bars, "a band stands in app/sim/scales/subclass-numbers.js alone")
        self.assertEqual([bars["campaign"], bars["measure"], bars["measure"]], got["by"])
        self.assertFalse({"wipeRateScale", "controlScale"} & set(bars))
        self.assertAlmostEqual(got["s"]["composite"], 0.6)
        self.assertEqual(list(got["s"]["axes"]), ["dDmg", "dSurv"], "neither wipes nor buttons")
        self.assertEqual(got["key"], "c1m4-k", "a second campaign can stand beside this one")
        self.assertNotIn("wipeRate", got["axes"])


def balanced(id, name, by=None, hand=False):
    brew = json.loads(json.dumps(GUARD))
    brew.update(id=id, name=name, **({"balancedBy": by} if by else {}))
    if not hand:
        brew["features"][0]["effects"][0].update(base=12, ownNumbers={"base": 14})
    return brew


class TheNotice(Bench):
    OLD = ".hb-old"

    def setUp(self):
        super().setUp()
        for brew in (balanced("reed-guard", "Reed Guard"), balanced("moss-guard", "Moss Guard", {"campaign": 1, "measure": 3}),
                     balanced("dawn-guard", "Dawn Guard", {"campaign": "written-1", "measure": 3}), balanced("plain-guard", "Plain Guard", hand=True)):
            self.keep("homebrew", brew)
        self.was = self.all_of()

    def all_of(self):
        return {i: self.disk("homebrew", i) for i in ("reed-guard", "moss-guard", "dawn-guard", "plain-guard")}

    def test_it_names_the_right_ones_once_and_changes_none(self):
        page = self.bench()
        page.wait_for_selector(self.OLD)
        said = page.inner_text(self.OLD)
        self.assertIn("Balance is measured in a new way", said)
        self.assertIn("These 2 still have numbers that the old measure changed", said)
        self.assertIn("It also counted toughness the wrong way round and took any button for strength", said)
        self.assertIn("Reed Guard", said)
        self.assertIn("Moss Guard", said)
        self.assertNotRegex(said, "Dawn|Plain")
        self.assertEqual(self.all_of(), self.was)
        self.press(page, "Leave the numbers as they are")
        page.wait_for_selector(self.OLD, state="detached")
        page.reload()
        page.wait_for_selector(".hb-row[data-brew='reed-guard']")
        self.assertEqual(page.locator(self.OLD).count(), 0, "said once")
        self.assertEqual(self.all_of(), self.was)
        # The own numbers are as near as before.
        row = page.locator(".hb-row[data-brew='reed-guard']")
        row.locator("summary").click()
        row.get_by_text("Go back to your own numbers", exact=True).click()
        self.came(lambda: self.disk("homebrew", "reed-guard")["features"][0]["effects"][0]["base"], 14)

    def test_stopped_before_it_was_measured_it_is_said_again(self):
        page = self.bench()
        page.route("**/sim/campaign.js", lambda r: r.fulfill(content_type="text/javascript", body=QUICK.replace("const brew =", "for (const t = Date.now(); Date.now() - t < 300;); const brew =")))
        page.wait_for_selector(self.OLD)
        self.press(page, "Balance them again")
        page.click(".hb-balance button:text-is('Stop')")
        self.assertEqual(page.locator(self.OLD).count(), 0, "it stands in the list, with Go on")
        page.reload()
        page.wait_for_selector(self.OLD)
        self.assertIn("These 2 still have numbers", page.inner_text(self.OLD))
        self.assertEqual(self.all_of(), self.was)

    def test_an_own_number_that_was_level_all_along_can_go_back_from_the_list(self):
        for i in ("reed-guard", "moss-guard"):
            brew = self.disk("homebrew", i)
            brew["features"][0]["effects"][0].update(base=11, ownNumbers={"base": 12})
            self.keep("homebrew", brew)
        page = self.bench()
        page.route("**/sim/campaign.js", lambda r: r.fulfill(content_type="text/javascript", body=QUICK.replace("hurt: 1,", "hurt: brew ? 1.01 : 1,")))
        chip = ".hb-row[data-brew='{}'] .chip.warn:text-is('Changed by an older measure')"
        page.wait_for_selector(chip.format("reed-guard"))
        self.assertEqual(page.locator(chip.format("dawn-guard")).count(), 0)
        page.wait_for_selector(".hb-row[data-brew='dawn-guard'] .chip:text-is('Numbers changed')")
        self.press(page, "Balance them again")
        self.until(page, "() => /Measured: 2 of 2/.test(document.querySelector('.hb-balance')?.innerText || '')", timeout=60)
        folds = page.locator(".hb-balance > details:not([open]) > summary")      # each that opens is one fewer
        while folds.count():
            folds.first.click()
        self.shows(page, "Your own number is level, so there is no need for the one in use now.", ".hb-balance")
        page.click(".hb-balance button[aria-label='Go back to your own numbers: Reed Guard']")
        self.came(lambda: self.disk("homebrew", "reed-guard")["features"][0]["effects"][0].get("ownNumbers"), None)
        self.assertEqual(self.disk("homebrew", "reed-guard")["features"][0]["effects"][0]["base"], 12)
        self.shows(page, "It has your own numbers again.", ".hb-balance")
        self.assertEqual(self.disk("homebrew", "moss-guard")["features"][0]["effects"][0]["base"], 11, "the other was not asked for")

    def test_the_bench_says_what_the_list_says_when_nothing_is_weighed(self):
        lamp = {"id": "lamp-scare", "level": 3, "name": "Lamp Scare", "mappingStatus": "hand", "text": "As a Bonus Action you charm a foe.",
                "effects": [{"type": "action_option", "name": "Lamp Scare", "action": "bonus", "conditions": ["charmed"]}]}
        self.keep("homebrew", {**GUARD, "features": [lamp]})
        page = self.bench()
        self.quick(page)
        page.click("button[aria-label='Edit Storm Guard']")
        page.wait_for_selector(".hb-review")
        self.press(page, "Measure + auto-balance")
        self.shows(page, "Cannot be measured", ".hb-review")
        self.shows(page, "Not weighed: Lamp Scare. No fight shows what it does.", ".hb-review")
        self.assertNotRegex(page.inner_text(".hb-review"), "No large difference|Champion")

    def test_balanced_again_it_is_measured_and_kept_only_when_asked(self):
        page = self.bench()
        self.quick(page)
        page.wait_for_selector(self.OLD)
        self.press(page, "Balance them again")
        self.until(page, "() => /Measured: 2 of 2/.test(document.querySelector('.hb-balance')?.innerText || '')", timeout=60)
        self.assertEqual(self.all_of(), self.was, "nothing is moved unasked")
        # Measured from the author's own number, and not from where the old measure left it.
        self.shows(page, "Measured with your own number. Frost Plate: the armour class starts at 14, and 12 since an older measure moved it.", ".hb-balance")
        self.shows(page, "14, would be 12", ".hb-balance")
        self.assertEqual(page.locator(self.OLD).count(), 0)
        self.assertNotIn("Dawn Guard", page.inner_text(".hb-balance"))
        # What is kept from now on says which measure moved it.
        self.keep("homebrew", {**self.HOT, "id": "hot-guard", "name": "Hot Guard"})
        page.reload()
        page.wait_for_selector("button[aria-label='Edit Hot Guard']")
        page.click("button[aria-label='Edit Hot Guard']")
        page.wait_for_selector(".hb-review")
        self.press(page, "Measure + auto-balance")
        self.shows(page, "These are not in use yet", ".hb-review")
        self.press(page, "Keep this version")
        self.came(lambda: self.disk("homebrew", "hot-guard").get("balancedBy"), {"campaign": "written-1", "measure": 3})
        page.wait_for_selector(".hb-review", state="detached")
        self.assertEqual(page.locator(self.OLD).count(), 0)
        row = page.locator(".hb-row[data-brew='hot-guard']")
        row.locator("summary").click()
        row.get_by_text("Go back to your own numbers", exact=True).click()
        self.came(lambda: self.disk("homebrew", "hot-guard")["features"][0]["effects"][0], self.HOT["features"][0]["effects"][0])
        self.assertNotIn("balancedBy", self.disk("homebrew", "hot-guard"))


if __name__ == "__main__":
    unittest.main()
