"""A subclass of a class of your own has no bundled sibling: which standard
class it is measured against, and what is said of it. Everything here is
invented, and every campaign is a real one, only shorter."""
from __future__ import annotations

import unittest

from tests.test_items import NODE, ask

LOAD = """
const { closestClass, traitsOf } = await import(app + 'sim/closest.js');
const { priorityOf, kitOf, notJudged, withClass, withOwnRules } = await import(app + 'sim/ownhero.js');
const { measureOwn, judging, classWords, CLASS_BAND } = await import(app + 'sim/across.js');
const { runCampaign, makeCharacter } = await import(app + 'sim/campaign.js');
const { tune, SIBLING } = await import(app + 'sim/tune.js');
const { derive } = await import(app + 'core/derive.js');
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
// Quick and light, the likes of a Rogue, of which a fight shows least of all twelve.
const blade = { id: 'blade', kind: 'class', custom: true, name: 'Blade', primaryAbility: 'Dexterity', hitDie: 8, savingThrows: ['dex', 'int'], armorTraining: 'Light armor',
  weaponProficiencies: 'Simple weapons and Martial weapons that have the Finesse property', subclasses: [], spellList: [], casting: null,
  features: [f(1, 'Edge', 'More.', { type: 'damage_rider', dice: '1d6', trigger: 'on_hit' }), f(5, 'Extra Attack', 'You attack twice.')] };
const words = (n) => f(3 + n, `Deed ${n}`, 'You deal 8d6 extra damage.');
const cut = (id, dice, more = []) => ({ id, class: 'blade', name: id, features: [...dice.map((d, i) => f(3, `${id} cut ${i}`, 'More on a hit.', { type: 'damage_rider', dice: d, trigger: 'on_hit' })), ...more] });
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

    def test_a_record_that_says_too_little_is_not_a_sure_match(self):
        got = rules("""
const pick = (cls) => { const x = closestClass({ id: 'x', name: 'X', ...cls }, classes); return [x.sure, x.why.at(-1)]; };
out.nothing = pick({ features: [] }); out.ability = pick({ ...blade, id: 'x', primaryAbility: '' });
out.only = pick({ primaryAbility: 'Intelligence', features: [] }); out.enough = pick({ ...blade, id: 'x' })[0];
""")
        for k in ("nothing", "ability", "only"):
            self.assertEqual(got[k][0], "unknown", k)
            self.assertIn("says too little", got[k][1])
        self.assertNotEqual(got["enough"], "unknown")

    def test_training_is_read_in_other_words_too(self):
        got = rules("""
const t = (armorTraining, weaponProficiencies) => { const x = traitsOf({ ...blade, armorTraining, weaponProficiencies }); return [x.armour, x.shield, x.weapons]; };
out.all = t('All armor, shields', 'All weapons'); out.each = t('Any armour', 'Simple weapons, martial weapons');
out.but = t('All armor except heavy, no shields', 'All simple weapons'); out.odd = t('Whatever it finds', 'Daggers and nets');
out.none = t('None', 'None'); out.shield = t('Shields', 'Martial weapons with the Light property'); out.mute = t('', '');
const twice = { ...blade, armorTraining: 'All armor, shields', weaponProficiencies: 'All weapons', primaryAbility: 'Strength', hitDie: 10, savingThrows: ['str', 'con'],
  features: [f(5, 'Double Strike', 'You can attack twice, instead of once, whenever you take the Attack action.')] };
const x = closestClass(twice, classes); out.pick = [x.id, x.sure, says(x.why)]; out.kit = kitOf(twice);
const all = withOwnRules(withClass(book.sources, twice), twice);
out.trained = derive(makeCharacter('blade', null, 5, all), all).untrained;
out.words = judging(twice, cut('a', ['1d6']), 'fighter', book).why;
out.told = closestClass({ ...blade, armorTraining: 'Whatever it finds' }, classes).why.join(' ');
""")
        self.assertEqual(got["all"], [3, True, 3])
        self.assertEqual(got["each"], [3, False, 3])
        self.assertEqual(got["but"], [2, False, 1])
        self.assertEqual(got["odd"], [None, False, None], "not understood is not the same as none")
        self.assertEqual((got["none"], got["shield"], got["mute"]), ([0, False, 0], [0, True, 2], [None, False, None]))
        self.assertEqual(got["pick"][:2], ["fighter", "clear"])
        self.assertIn("Both attack twice from level 5.", got["pick"][2])
        self.assertEqual(got["kit"], {"weapon": "Greatsword", "armor": "Chain Mail"})
        self.assertEqual(got["trained"], [])
        self.assertIn("strikes", got["words"], "a second attack in words alone is half of its damage missing")
        self.assertIn("its armour training in words the app does not know", got["told"])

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
// A column of numbers, as the class screen writes one: the sheet reads no other, and a limit that is gone is no limit.
out.limit = go({ ...tinker, columns: [{ key: 'spark_limit', name: 'Spark limit', kind: 'number', steps: [[1, 1]] }] }).coverage.spells;
out.gone = Object.keys(go({ ...tinker, columns: [] }).coverage.spells);
""")
        self.assertGreater(got["spells"]["Burning Hands"], 0)
        self.assertGreater(got["spells"]["Fireball"], 0)
        self.assertEqual((got["wrong"], got["dry"]), (0, {}))
        self.assertNotIn("Fireball", got["limit"], "never more at once than the class may")
        self.assertIn("Fireball", got["gone"], "as on the sheet: a limit that names a column the class has no more is no limit")

    def test_one_that_casts_as_a_class_of_the_rules_is_played_as_itself(self):
        """It has the slots of that class on its sheet, so its spells are cast and it is judged; with no spell a fight shows it is still not."""
        got = rules("""
const mage = { ...tinker, id: 'mage', name: 'Mage', columns: [], options: {}, casting: { castsAs: 'wizard', ability: 'int', points: null },
  spellList: [{ name: 'Burning Hands', level: 1 }, { name: 'Fireball', level: 3 }, { name: 'Fire Bolt', level: 0 }],
  features: [f(1, 'Spellcasting', 'You cast.', spellsAt({ 1: ['Burning Hands'], 5: ['Fireball'] }))] };
const half = { ...mage, id: 'halfmage', casting: { castsAs: 'paladin', ability: 'int', points: null }, features: [f(1, 'Spellcasting', 'You cast.')] };
const quiet = { ...mage, id: 'quiet', spellList: [{ name: 'Light', level: 0 }, { name: 'Alarm', level: 1 }], features: [f(1, 'Spellcasting', 'You cast.')] };
for (const c of [mage, half, quiet]) {
  const all = withClass(book.sources, c);
  const sheet = derive(makeCharacter(c.id, null, 5, all), all);
  const j = judging(c, sub('brass', '1d4'), 'wizard', book);
  const run = runCampaign({ ...book, sources: all, classId: c.id, subclassId: null, seed: 1, maxLevel: 6 });
  out[c.id] = { slots: sheet.spellcasting?.slots, dc: sheet.saveDcs.map((x) => [x.class, x.ability, x.saveDc]), judged: j.judged, why: j.why, cast: run.coverage.spells, wrong: run.violations.length };
}
""")
        self.assertEqual((got["mage"]["slots"], got["mage"]["dc"]), ([4, 3, 2], [["mage", "int", 13]]), "a Wizard's slots at level 5, with its own ability")
        self.assertEqual((got["mage"]["judged"], got["mage"]["why"], got["mage"]["wrong"]), (True, [], 0))
        self.assertGreater(got["mage"]["cast"]["Burning Hands"], 0)
        self.assertGreater(got["mage"]["cast"]["Fireball"], 0)
        self.assertEqual((got["halfmage"]["slots"], got["halfmage"]["judged"]), ([4, 2], True), "a Paladin's slots, and the spells of its own list")
        self.assertGreater(got["halfmage"]["cast"]["Burning Hands"], 0)
        self.assertNotIn("Fireball", got["halfmage"]["cast"], "no slot of level 3 at level 6")
        self.assertEqual((got["quiet"]["judged"], got["quiet"]["why"]), (False, ["magic"]), "slots, and not one spell a fight shows: still not judged")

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
        self.assertLess(got["gap"], -0.05, "it is a weaker class")
        self.assertEqual((got["whole"], got["itself"]), (0, [0, "level"]), "all of the gap is the class's")
        self.assertEqual(got["tune"], [None, None])
        self.assertTrue(got["words"]["line"].startswith("Measured against Wizard (Evoker), the closest standard class: "), got["words"])
        self.assertTrue(any("The class Tinker by itself" in p for p in got["words"]["parts"]))

    def test_a_button_that_does_nothing_is_worth_nothing_in_a_class_of_your_own_too(self):
        got = rules(self.SHORT + """
const wink = [f(1, 'Wink', 'You wink.', { type: 'action_option', name: 'Wink', action: 'bonus', cost: { resource: 'Winks', amount: 1 }, conditions: ['charmed'] }, { type: 'resource', name: 'Winks', max: '1', recharge: 'short' }),
  f(1, 'Warmth', 'You heal.', spellsAt({ 1: ['Cure Wounds'] }))];
const [a, b] = [sub('brass', '1d4'), sub('lead', '1d4', wink)];
const x = await measureOwn({ ...how, sub: b, subs: [a, b] });
out.itself = x.itself.composite; out.same = JSON.stringify(x.level.mine.brass) === JSON.stringify(x.level.mine.lead); out.left = x.itself.left.map((l) => l.name);
""")
        self.assertEqual(got, {"itself": 0, "same": True, "left": ["Wink", "Warmth"]})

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

    def test_one_subclass_alone_is_balanced_against_nothing(self):
        got = rules(self.SHORT + """
const x = await measureOwn({ ...how, sub: sub('brass', '1d4') });
out.by = x.level.by; out.says = says(x.words.parts); out.tune = x.tune;
const y = await measureOwn({ ...how, cls: { ...blade, measuredAgainst: 'monk' }, sub: cut('a', ['3d8', '3d8']) });
out.monk = [y.tune, y.itself.verdict, y.itself.composite > 0, says(y.words.parts)];
""")
        self.assertEqual((got["by"], got["tune"]), (["brass"], None))
        self.assertIn("nothing to be balanced against", got["says"])
        self.assertEqual(got["monk"][:3], [None, "alone", True], "it adds to its class, whatever the Monk gets")
        self.assertNotIn("the balance goes by", got["monk"][3])

    def test_words_alone_are_never_made_up_for_with_a_number(self):
        got = rules("""
const how = { ...book, cls: blade, seeds: 2, maxLevel: 5 };
const no = { ...how, pause: () => { throw new Error('a campaign was played'); } };
const strong = ['b', 'c'].map((id) => cut(id, ['3d8', '3d8']));
const go = async (cfg, s) => { const x = await measureOwn({ ...cfg, sub: s, subs: [s, ...strong] }); return [x.judging.judged, x.judging.why, x.itself?.verdict, x.tune, says(x.words.parts)]; };
out.closest = closestClass(blade, classes).id;
out.none = await go(no, cut('a', [], [words(1), words(2)]));
out.half = await go(no, cut('a', ['1d4'], [words(1)]));
out.skill = (await go(how, cut('a', ['1d4'], [f(3, 'Eye', 'Sharp.', { type: 'proficiency', kind: 'skill', values: ['Perception'] })])))[0];
out.part = await go(how, cut('a', ['1d4', '1d4'], [words(1)]));
out.hero = await go({ ...no, cls: { ...blade, features: [...blade.features, ...[1, 2, 3, 4].map(words)] } }, cut('a', ['1d4']));
""")
        self.assertEqual(got["closest"], "rogue")
        self.assertEqual(got["none"][:2], [False, ["subclass"]])
        self.assertEqual(got["half"][:2], [False, ["subclass"]])
        self.assertTrue(got["skill"], "a skill is no power that a fight fails to show")
        self.assertEqual((got["part"][0], got["part"][2:4]), (True, ["weak", None]))
        self.assertIn("only words", got["part"][4])
        self.assertEqual(got["hero"][:2], [False, ["little"]], "a Rogue with 18 of 19 missing is no excuse")

    def test_one_strong_subclass_does_not_pull_the_sound_ones_up(self):
        got = rules("""
const how = { ...book, cls: blade, seeds: 2, maxLevel: 5 };
const [a, b, gold] = [cut('a', ['1d8']), cut('b', ['1d8']), cut('gold', ['3d8', '3d8', '3d8'])];
const x = await measureOwn({ ...how, sub: a, subs: [a, b, gold] });
const y = await measureOwn({ ...how, sub: gold, subs: [a, b, gold], level: x.level });
out.three = [x.itself.verdict, x.tune, y.itself.verdict, !!y.tune, says(x.words.parts)];
const z = await measureOwn({ ...how, sub: a, subs: [a, gold] }); const w = await measureOwn({ ...how, sub: gold, subs: [a, gold], level: z.level });
out.two = [z.tune, w.tune, says(z.words.parts)];
const fair = cut('fair', ['2d8', '2d8']); const g2 = cut('g2', ['3d8', '3d8', '3d8']); const g3 = { ...g2, id: 'g3', name: 'g3' };
const v = await measureOwn({ ...how, sub: fair, subs: [fair, gold, g2, g3] });
out.most = [v.itself.verdict, v.itself.hold, v.whole.composite >= 0, v.tune];
""")
        self.assertEqual(got["three"][:4], ["level", None, "strong", True])
        self.assertIn("this one among them", got["three"][4])
        self.assertEqual(got["two"][:2], [None, None])
        self.assertIn("do not agree", got["two"][2])
        self.assertEqual(got["most"], ["weak", "whole", True, None], "already as strong as a standard hero")

    def test_the_words_name_the_class_as_it_was_found(self):
        got = rules("""
const how = { ...book, seeds: 1, maxLevel: 3, sub: cut('a', ['1d8']) };
const line = async (more) => (await measureOwn({ ...how, cls: { ...blade, ...more } })).words.line;
out.said = await line({ basedOn: 'fighter' }); out.far = await line({ basedOn: 'wizard' }); out.chosen = await line({ measuredAgainst: 'fighter' });
""")
        self.assertIn("Fighter (Champion), the class its record names:", got["said"])
        self.assertIn("Wizard (Evoker), the class its record names:", got["far"])
        self.assertIn("the class you chose", got["chosen"])

    def test_an_average_does_not_hide_what_is_far_apart(self):
        got = rules("""
const part = (dDmg, dSurv) => classWords('Blade', { composite: (dDmg + dSurv) / 2, axes: { dDmg, dSurv }, band: CLASS_BAND, verdict: 'level' }, 'Rogue (Thief)');
out.even = part(0.1, -0.1); out.odd = part(-0.92, 0.9);
""")
        self.assertIn("nothing out of the way", got["even"])
        self.assertNotIn("nothing out of the way", got["odd"])
        self.assertIn("damage 92% weaker", got["odd"])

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
