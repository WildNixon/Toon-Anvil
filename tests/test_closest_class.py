"""A subclass of a class of your own has no bundled sibling: which standard
class it is measured against, and what is said of it. Everything here is
invented, and every campaign is a real one, only shorter."""
from __future__ import annotations

import unittest

from tests.test_items import NODE, ask

LOAD = """
const { closestClass } = await import(app + 'sim/closest.js');
const { priorityOf, kitOf, notJudged, withClass } = await import(app + 'sim/ownhero.js');
const { measureOwn, CLASS_BAND } = await import(app + 'sim/across.js');
const { runCampaign, makeCharacter } = await import(app + 'sim/campaign.js');
const { tune, SIBLING } = await import(app + 'sim/tune.js');
const { seededRng } = await import(app + 'core/rng.js');
const [classes, equipment, srdEffects, monsters, spells, m] = await Promise.all(['compendium/classes.json', 'compendium/equipment.json',
  'srd-effects.json', 'compendium/monsters.json', 'compendium/spells.json', 'spell-mechanics.json'].map(read));
const book = { sources: { classes, equipment, srdEffects, homebrew: [], species: [], backgrounds: [], feats: [] }, monsters, spells, mechanics: m.mechanics };
const f = (level, name, text, ...effects) => ({ id: name.toLowerCase().replace(/ /g, '-'), level, name, text, effects });
const spellsAt = (byLevel) => ({ type: 'always_prepared_spells', byLevel });
// Thinks, wears little, and pays for its spells with Sparks.
const tinker = { id: 'tinker', kind: 'class', custom: true, name: 'Tinker', primaryAbility: 'Intelligence', hitDie: 6, savingThrows: ['int', 'wis'],
  armorTraining: 'Light armor', weaponProficiencies: 'Simple weapons', subclassLevel: 1, subclasses: [], spellList: [],
  columns: [{ key: 'spark_limit', name: 'Spark limit', kind: 'number', steps: [[1, 1], [3, 2], [5, 3]] }],
  casting: { castsAs: null, ability: 'int', points: { pool: 'Sparks', cost: 'level', most: 'spark_limit' } },
  options: { knacks: [{ id: 'hum', name: 'Hum', text: 'It hums.', effects: [] },
    { id: 'gears', name: 'Gears', text: 'Fire.', effects: [spellsAt({ 1: ['Burning Hands'], 5: ['Fireball'] })] }] },
  features: [f(1, 'Sparks', 'You have Sparks.', { type: 'resource', name: 'Sparks', max: 'classLevel', recharge: 'short' }),
    f(1, 'Knacks', 'Choose one.', { type: 'choice', key: 'own:tinker:knacks', name: 'Knack', from: 'class options', class: 'tinker', list: 'knacks' })] };
const sub = (id, dice, more = []) => ({ id, class: 'tinker', name: id, features: [f(1, `${id} hand`, 'More on a hit.', { type: 'damage_rider', dice, trigger: 'on_hit', damageType: 'fire' }), ...more] });
// Leads, hits twice, and what it does is done by its friends.
const caller = { id: 'caller', kind: 'class', custom: true, name: 'Caller', primaryAbility: 'Wisdom or Charisma', hitDie: 8, savingThrows: ['wis', 'cha'],
  armorTraining: 'Light and Medium armor', weaponProficiencies: 'Simple weapons', subclasses: [], spellList: [], casting: null,
  features: [f(1, 'Shout', 'An ally may attack.'), f(2, 'Drums', 'You have drums.', { type: 'resource', name: 'Drums', max: 'classLevel', recharge: 'short' }),
    f(2, 'March', 'Each friendly creature moves.'), f(5, 'Extra Attack', 'You attack twice.')] };
const says = (list) => list.join(' ');
const out = {};
"""


def rules(script):
    return ask(LOAD + script + "\nconsole.log(JSON.stringify(out));")


@unittest.skipUnless(NODE, "node is not installed")
class TheClosest(unittest.TestCase):
    def test_it_goes_by_what_a_class_does_and_not_by_its_name(self):
        got = rules("""
out.tinker = closestClass(tinker, classes);
out.named = closestClass({ ...tinker, name: 'Fighter of Fists' }, classes).id;
const brute = { ...caller, name: 'Brute', primaryAbility: 'Strength', hitDie: 12, savingThrows: ['str', 'con'], armorTraining: 'Light and Medium armor and Shields',
  weaponProficiencies: 'Simple and Martial weapons', features: [f(5, 'Extra Attack', 'twice')] };
out.brute = closestClass(brute, classes).id;
out.bare = closestClass({ id: 'x', name: 'X', primaryAbility: 'Intelligence', casting: { castsAs: null }, features: [] }, classes);
""")
        t = got["tinker"]
        self.assertEqual((t["id"], t["how"], t["sure"]), ("wizard", "reckoned", "clear"))
        self.assertIn("Both go by Intelligence.", t["why"])
        self.assertIn("It is trained in light armour, a Wizard in none.", t["why"])
        self.assertEqual(t["runnersUp"][0]["id"], "warlock", "magic that comes back on a short rest")
        self.assertEqual((got["named"], got["brute"]), ("wizard", "barbarian"))
        self.assertIn("The record does not say its hit die, its saving throws, its armour training and its weapon training, so they are not counted.", got["bare"]["why"])

    def test_the_dm_and_the_record_win_over_the_reckoning(self):
        got = rules("""
const pick = (more) => { const x = closestClass({ ...tinker, ...more }, classes); return [x.id, x.how, x.sure]; };
out.chosen = pick({ measuredAgainst: 'sorcerer', basedOn: 'rogue', castsAs: 'bard' });
out.based = pick({ basedOn: 'rogue', castsAs: 'bard' });
out.casts = pick({ casting: { castsAs: 'cleric', ability: 'int' } });
out.nonsense = pick({ measuredAgainst: 'tinker', basedOn: 'nobody' });
out.why = closestClass({ ...tinker, measuredAgainst: 'sorcerer' }, classes).why;
""")
        self.assertEqual(got["chosen"], ["sorcerer", "chosen", "far"])
        self.assertEqual(got["based"], ["rogue", "said", "far"])
        self.assertEqual(got["casts"][:2], ["cleric", "said"])
        self.assertEqual(got["nonsense"], ["wizard", "reckoned", "clear"])
        self.assertEqual(got["why"][:2], ["You chose the Sorcerer.", "By its traits alone it would be the Wizard."])

    def test_a_thin_case_is_said_as_such(self):
        got = rules("out.x = closestClass(caller, classes);")["x"]
        self.assertEqual(got["sure"], "tie")
        self.assertTrue(any("nearly as good a match" in w for w in got["why"]), got["why"])

    def test_each_standard_class_is_most_like_itself(self):
        got = rules("""
for (const c of classes) out[c.id] = closestClass({ ...c, id: 'copy', custom: true, castsAs: undefined,
  casting: { points: c.id === 'warlock' ? { pool: 'x' } : null } }, classes).id;
""")
        self.assertEqual({k: v for k, v in got.items() if k != v}, {})


@unittest.skipUnless(NODE, "node is not installed")
class TheHero(unittest.TestCase):
    def test_it_fights_as_itself_and_not_as_a_fighter(self):
        got = rules("""
const all = withClass(book.sources, tinker);
const hero = makeCharacter('tinker', null, 5, all);
out.best = hero.abilities.int; out.gear = hero.inventory.map((i) => i.name); out.hp = hero.hp.max;
out.lead = [priorityOf(caller), priorityOf(caller, { casting: { ability: 'cha' } }).slice(0, 2), kitOf(caller)];
out.heavy = kitOf(caller, { features: [f(1, 'Iron', '', { type: 'proficiency', kind: 'armor', values: ['heavy armor'] }, { type: 'proficiency', kind: 'weapon', values: ['martial weapons'] })] });
for (const [k, go] of [['unknown', () => makeCharacter('nobody', null, 1, all)],
  ['mute', () => makeCharacter('mute', null, 1, withClass(book.sources, { id: 'mute', name: 'Mute', hitDie: 8, features: [] }))]]) {
  try { go(); out[k] = 'played'; } catch (e) { out[k] = e.message; }
}
""")
        self.assertEqual((got["best"], got["gear"]), (15, ["Dagger", "Leather Armor"]))
        self.assertEqual(got["hp"], 6 + 4 * 4 + 5 * 2)
        self.assertEqual(got["lead"][0][:3], ["wis", "str", "con"])
        self.assertEqual(got["lead"][1:], [["cha", "str"], {"weapon": "Mace", "armor": "Chain Shirt"}])
        self.assertEqual(got["heavy"], {"weapon": "Greatsword", "armor": "Chain Mail"})
        self.assertIn("not among the rules here", got["unknown"])
        self.assertIn("does not say its main ability", got["mute"])

    def test_its_points_pay_for_the_spells_of_what_it_chose(self):
        got = rules("""
const go = (cls, maxLevel = 6) => runCampaign({ ...book, sources: withClass(book.sources, cls), classId: 'tinker', subclassId: null, seed: 1, maxLevel });
const x = go(tinker);
out.spells = x.coverage.spells; out.wrong = x.violations.length;
out.dry = go({ ...tinker, casting: { ...tinker.casting, points: { ...tinker.casting.points, cost: { 1: 9 } } } }).coverage.spells;
out.limit = go({ ...tinker, columns: [{ key: 'spark_limit', steps: [[1, 1]] }] }).coverage.spells;
""")
        self.assertGreater(got["spells"]["Burning Hands"], 0)
        self.assertGreater(got["spells"]["Fireball"], 0)
        self.assertEqual((got["wrong"], got["dry"]), (0, {}))
        self.assertNotIn("Fireball", got["limit"], "never more at once than the class may")

    def test_two_classes_with_one_seed_meet_the_same_monsters(self):
        got = rules("""
const met = (label) => { const r = seededRng(3, label).stream('encounter'); return [r.float(), r.float(), r.float()]; };
out.same = JSON.stringify(met('wizard:evoker')) === JSON.stringify(met('tinker:brass'));
""")
        self.assertTrue(got["same"])


@unittest.skipUnless(NODE, "node is not installed")
class TheMeasure(unittest.TestCase):
    SHORT = "const how = { ...book, cls: tinker, seeds: 2, maxLevel: 5 };\n"

    def test_a_weak_class_is_not_repaired_in_its_subclasses(self):
        got = rules(self.SHORT + """
// One small spell, and it takes all the Sparks of a morning.
const poor = { ...tinker, options: { knacks: [{ id: 'gears', name: 'Gears', text: '', effects: [spellsAt({ 5: ['Burning Hands'] })] }] } };
const [a, b] = [sub('brass', '1d4'), sub('lead', '1d4')];
how.cls = poor;
const x = await measureOwn({ ...how, sub: a, subs: [a, b] });
const y = await measureOwn({ ...how, sub: b, subs: [a, b], level: JSON.parse(JSON.stringify(x.level)), pause: () => { throw new Error('measured again'); } });
out.judged = x.judging.judged; out.by = x.level.by;
out.whole = Math.abs(x.whole.composite - x.class.composite); out.itself = [x.itself.composite, y.itself.verdict];
out.gap = x.class.composite; out.tune = [x.tune, y.tune]; out.words = x.words;
""")
        self.assertEqual((got["judged"], got["by"]), (True, ["brass", "lead"]))
        self.assertLess(got["gap"], -0.2, "it is a weak class")
        self.assertEqual((got["whole"], got["itself"]), (0, [0, "level"]), "all of the gap is the class's")
        self.assertEqual(got["tune"], [None, None])
        self.assertTrue(got["words"]["line"].startswith("Measured against Wizard (Evoker), the closest standard class: "), got["words"])
        self.assertTrue(any("The class Tinker by itself" in p for p in got["words"]["parts"]))

    def test_the_balance_brings_one_to_the_level_of_its_class(self):
        got = rules(self.SHORT + """
const subs = [sub('brass', '1d4'), sub('lead', '1d4'), sub('gold', '3d8')];
const x = await measureOwn({ ...how, sub: subs[2], subs });
out.before = [x.itself.verdict, x.itself.composite];
const t = await tune({ ...how, sources: withClass(book.sources, tinker), brew: subs[2], maxRounds: 2, ...x.tune });
out.from = t.baselineScore.composite; out.after = t.finalScore.composite; out.applied = t.applied.map((a) => [a.from, a.to]); out.against = t.siblingId;
""")
        self.assertEqual(got["before"][0], "strong")
        self.assertAlmostEqual(got["from"], got["before"][1])
        self.assertLess(abs(got["after"]), got["from"])
        self.assertEqual(got["applied"][0], ["3d8", "2d10"])
        self.assertEqual(got["against"], "the level of Tinker")

    def test_with_one_subclass_the_class_is_measured_without_it(self):
        got = rules(self.SHORT + """
const x = await measureOwn({ ...how, sub: sub('brass', '1d4') });
out.by = x.level.by; out.says = says(x.words.parts);
""")
        self.assertEqual(got["by"], ["brass"])
        self.assertIn("the class without one", got["says"])

    def test_what_the_simulator_cannot_play_is_neither_weak_nor_strong(self):
        got = rules("""
const no = { ...book, pause: () => { throw new Error('a campaign was played'); } };
const horn = { id: 'horn', class: 'caller', name: 'Horn', features: [f(3, 'Loud', 'More.', { type: 'damage_rider', dice: '1d6', trigger: 'on_hit' })] };
const x = await measureOwn({ ...no, cls: caller, sub: horn });
out.caller = [x.judging.judged, x.judging.why, x.judging.seen, x.judging.all, x.whole, x.tune]; out.words = x.words;
const y = await measureOwn({ ...no, cls: { ...tinker, options: {} }, sub: sub('brass', '1d4') });
const z = await measureOwn({ ...no, cls: { ...tinker, features: [...tinker.features, ...[2, 3, 5, 6].map((n) => f(n, `Later ${n}`, 'Words.'))] }, sub: sub('brass', '1d4') });
out.words6 = [z.judging.judged, z.judging.why, z.judging.share < z.judging.theirShare];
out.mute = [y.judging.judged, y.judging.why]; out.why = y.words.notJudged;
""")
        self.assertEqual(got["caller"][0], False)
        self.assertEqual(got["caller"][1][:2], ["pool", "others"])
        self.assertEqual(got["caller"][2:], [2, 5, None, None])
        self.assertIn("Not judged against Cleric (Life Domain)", got["words"]["line"])
        self.assertIn("2 of 5 features", got["words"]["line"])
        self.assertIn("Shout and March help others", got["words"]["notJudged"])
        self.assertNotRegex(str(got["words"]), "weaker|stronger")
        self.assertEqual(got["words6"], [False, ["little"], True], "more than half of it is words, though no more is missing than of a Wizard")
        self.assertEqual(got["mute"][0], False)
        self.assertIn("the simulator can cast none of its spells", got["why"])


if __name__ == "__main__":
    unittest.main()
