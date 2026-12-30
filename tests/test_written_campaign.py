"""The written test campaign (app/data/test-campaign.json, app/sim/written.js),
beside the first one, which must not move by a single number."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_items import NODE, ROOT, ask

LOAD = """
const { createHash } = await import('node:crypto');
const { runCampaign } = await import(app + 'sim/campaign.js');
const { score, SIBLING } = await import(app + 'sim/tune.js');
const { heroOf } = await import(app + 'sim/hero.js');
const { playFitted } = await import(app + 'sim/fitted.js');
const { campaignOf, fightsOfPages, fightsPrepared, fightsPlayed } = await import(app + 'sim/owncampaign.js');
const { derive } = await import(app + 'core/derive.js');
const { spendResource, useSlot } = await import(app + 'core/engine.js');
const [classes, equipment, srdEffects, monsters, spells, m, campaign] = await Promise.all(['compendium/classes.json', 'compendium/equipment.json',
  'srd-effects.json', 'compendium/monsters.json', 'compendium/spells.json', 'spell-mechanics.json', 'test-campaign.json'].map(read));
const sources = { classes, equipment, srdEffects, homebrew: [], species: [], backgrounds: [], feats: [] };
const rest = { monsters, spells, mechanics: m.mechanics };
const brew = (cls, ...effects) => ({ id: 'probe', name: 'Probe', kind: 'subclass', class: cls, ruleset: '2024', features: [{ id: 'p', name: 'P', level: 3, text: 'Probe.', effects }] });
// The standard subclass with one feature more, as a homebrew one.
const standard = (c, ...effects) => ({ ...brew(c), features: [...classes.find((x) => x.id === c).subclasses.find((x) => x.id === SIBLING[c]).features
  .map((f, i) => ({ id: `s${i}`, ...f, effects: srdEffects[SIBLING[c]]?.[f.name] || srdEffects[c]?.[f.name] || [] })), ...brew(c, ...effects).features] });
const run = (classId, own, more = {}) => runCampaign({ classId, subclassId: own ? 'probe' : SIBLING[classId], seed: 1, ...rest, sources: { ...sources, homebrew: own ? [own] : [] }, campaign, ...more });
const mean = (list) => Object.fromEntries(['hits', 'hurt', 'helps'].map((k) => [k, list.reduce((n, x) => n + x.metrics[k], 0) / list.length]));
const out = {};
"""


def rules(script, timeout=240):
    return ask(LOAD + script + "\nconsole.log(JSON.stringify(out));", timeout)


@unittest.skipUnless(NODE, "node is not installed")
class TheWrittenCampaign(unittest.TestCase):
    def test_neither_campaign_has_moved(self):
        """Kept answers go by the mark of their campaign and not by the version of the app. When this is red
        and the change is meant, the campaign needs a new id or a measure more (app/sim/measured.js)."""
        got = rules("""
const hash = (x) => createHash('md5').update(JSON.stringify(x)).digest('hex');
const cfg = (c, maxLevel) => ({ classId: c, subclassId: SIBLING[c], seed: 3, ...rest, sources, maxLevel });
out.first = Object.fromEntries(Object.keys(SIBLING).map((c) => [c, [hash(runCampaign(cfg(c, 8)).metrics), hash(playFitted(cfg(c, 8)).metrics)]]));
out.written = Object.fromEntries(Object.keys(SIBLING).map((c) => [c, hash(playFitted({ ...cfg(c, 20), campaign }).metrics)]));
""")
        self.assertEqual(got["first"], PINNED, "answers kept from the first campaign would say something else now")
        self.assertEqual(got["written"], PINNED_WRITTEN, "and so would those of the written one")

    def test_the_way_from_the_measures_to_the_answer_is_pinned_too(self):
        """The hashes above are of the measures. This holds what is made of them, and one whole answer with a
        condition in it: a weight that moves is a measure more (app/sim/measured.js), or old and new stand in one list."""
        got = rules("""
const { judge } = await import(app + 'sim/judge.js');
out.score = score({ hits: 0.6, hurt: 0.8, helps: 0.3 }, { hits: 0.5, hurt: 1, helps: 0.2 });
const own = brew('fighter', { type: 'damage_rider', dice: '3d8', damageType: 'force', trigger: 'on_hit', oncePerTurn: true },
  { type: 'action_option', name: 'P', action: 'bonus', cost: null, save: { ability: 'wis', dc: 'spell' }, conditions: ['stunned'] });
const answer = await judge(own, { campaign: 'written-1' });
out.moved = answer.applied.length > 0;
// An answer says which measure it is of. The pins are of what it says beside that: a raise that moves no pinned hero leaves them.
const hash = (x) => createHash('md5').update(JSON.stringify(x).replaceAll('"written-1","measure":3', '"written-1","measure":2').replaceAll('cwritten-1m3', 'cwritten-1m2')).digest('hex');
out.by = answer.by;
out.answer = hash(answer);
// Of a caster: one that is conjured and thrown, two for the bonus action, one that holds a foe,.
const magic = brew('druid', { type: 'always_prepared_spells', byLevel: { 3: ['Produce Flame', 'Healing Word', 'Spiritual Weapon'], 7: ['Banishment'] } });
out.magic = hash(await judge(magic, { campaign: 'written-1' }));
""")
        parts = {**got["score"]["axes"], "rms": got["score"]["rms"], "all": got["score"]["composite"]}
        for what, worth in {"dDmg": 0.2, "dSurv": 0.25, "dCtl": 0.4, "rms": 0.295804, "all": 0.283333}.items():
            self.assertAlmostEqual(parts[what], worth, places=5, msg=what)
        self.assertTrue(got["moved"], "the search is in the answer too")
        self.assertEqual(got["by"], {"campaign": "written-1", "measure": 3})
        self.assertEqual(got["answer"], PINNED_ANSWER, "answers kept from the written campaign would say something else now")
        self.assertEqual(got["magic"], PINNED_MAGIC, "and so would those of a caster")

    def test_the_same_dice_give_the_same_answer_and_nothing_costs_nothing(self):
        got = rules("""
const a = run('wizard'); const b = run('wizard');
out.same = JSON.stringify(a) === JSON.stringify(b);
// A subclass with nothing in it, by another id, beside no subclass at all.
const none = brew('fighter', { type: 'narrative_only' });
out.nothing = score(run('fighter', none).metrics, run('fighter', null, { subclassId: null }).metrics).composite;
out.levels = a.perLevel.length;
""")
        self.assertEqual(got, {"same": True, "nothing": 0, "levels": 20})

    def test_what_guards_a_hero_never_makes_them_weaker(self):
        got = rules("""
const probes = { resist: { type: 'resistance', types: ['bludgeoning', 'piercing', 'slashing'] }, hp: { type: 'hp_bonus', value: 'level' },
  halve: { type: 'reaction_option', name: 'R', action: 'reaction', trigger: 'hit_by_attack', response: { kind: 'reduce_damage', halve: true } },
  hits: { type: 'damage_rider', dice: '1d6', damageType: 'force', trigger: 'on_hit' } };
for (const c of ['fighter', 'wizard']) {
  const play = (own) => mean([0, 1, 2, 3].map((seed) => run(c, own, { seed })));
  const bare = play(brew(c, { type: 'narrative_only' }));
  for (const [k, e] of Object.entries(probes)) out[`${c} ${k}`] = score(play(brew(c, e)), bare).composite;
}
""")
        # The wizard here casts and never swings the dagger, so a die on a hit is worth nothing to them.
        self.assertAlmostEqual(got.pop("wizard hits"), 0, delta=0.02)
        for what, worth in got.items():
            self.assertGreater(worth, 0, what)

    def test_the_sheet_that_is_kept_says_what_a_new_one_would(self):
        got = rules("""
for (const c of Object.keys(SIBLING)) {
  const hero = heroOf({ classId: c, subclassId: SIBLING[c], sources, campaign, ...rest });
  const sheet = hero.to(11);
  const pool = sheet.resources.find((r) => r.max > 0);
  if (pool) hero.character.resourceState = spendResource(hero.character, sheet, pool.name, 1).resourceState;
  if (sheet.spellcasting) { const { events, error, ...spent } = useSlot(hero.character, sheet, 1); Object.assign(hero.character, spent); }
  hero.character.hp.current -= 5;
  const kept = hero.sync();
  const now = derive(hero.character, sources);
  const told = (d) => JSON.stringify([d.resources.map((r) => [r.name, r.current]), d.spellcasting?.slotState, d.spellcasting?.pact?.used, d.hp.current, d.hitDice.pools.map((p) => p.left)]);
  out[c] = told(kept) === told(now) || [told(kept), told(now)];
}
""")
        self.assertEqual({v if v is True else str(v) for v in got.values()}, {True}, got)

    def test_the_hero_grows_as_its_class_says(self):
        got = rules("""
const withFeats = { ...sources, feats: await read('compendium/feats.json') };
const at = (c, level) => { const h = heroOf({ classId: c, subclassId: SIBLING[c], sources: withFeats, campaign, ...rest }); const sheet = h.to(level); return { sheet, all: Object.values(h.character.abilities).reduce((n, x) => n + x, 0) }; };
out.gained = Object.fromEntries(['fighter', 'rogue', 'wizard'].map((c) => [c, at(c, 16).all - at(c, 1).all]));
// Each answer in the file is one the sheet asks for and takes.
out.open = Object.entries(campaign.hero.choices).flatMap(([c, answers]) => { const { choices } = at(c, 17).sheet; return Object.entries(answers).filter(([k, v]) => choices.find((x) => x.key === k)?.value !== v).map(([k]) => `${c} ${k}`); });
const bard = at('bard', 5).sheet; const bow = bard.attacks.find((a) => a.kind !== 'unarmed');
out.bard = bow.attackBonus - bard.mods.dex - 1 - bard.proficiencyBonus;
""")
        self.assertEqual(got["gained"], {"fighter": 12, "rogue": 10, "wizard": 8})
        self.assertEqual(got["open"], [])
        self.assertEqual(got["bard"], 0, "the bard fights with a weapon it is trained with")

    def test_a_condition_comes_only_with_what_brings_it(self):
        got = rules("""
const { readFoe } = await import(app + 'sim/foes.js');
const foe = (text) => readFoe({ id: 'x', name: 'X', type: 'beast', cr: 1, hp: 9, ac: 12, abilities: {}, actions: [{ name: 'Bite', text: `_Melee Attack Roll:_ +4, reach 5 ft. _Hit:_ 4 (1d4 + 2) Piercing damage. ${text}` }] }, rest).swings[0];
const say = (text) => { const a = foe(text); return [a.states, a.then && [a.then.save, a.then.dc, a.then.states]]; };
out.plain = say('If the target is a Large or smaller creature, it has the Prone condition.');
out.run = say('If the target is a Large or smaller creature and the ram moved 20+ feet straight toward it immediately before the hit, the target has the Prone condition.');
out.down = say('If the target is reduced to 0 Hit Points by this attack, the target becomes Stable but has the Paralyzed condition for 1 hour.');
out.save = say('_Constitution Saving Throw:_ DC 12. _Failure:_ The target has the Paralyzed condition until the end of its next turn. _Failure by 5 or More:_ The target has the Unconscious condition.');
""")
        self.assertEqual(got, {"plain": [["prone"], None], "run": [[], None], "down": [[], None], "save": [[], ["con", 12, ["paralyzed"]]]})

    def test_a_broken_rule_is_told_and_no_standard_hero_breaks_one(self):
        got = rules("""
out.clean = Object.keys(SIBLING).flatMap((c) => run(c).violations.map((v) => `${c} ${v.id}`));
out.broken = [...new Set(run('fighter', brew('fighter', { type: 'ac_bonus', value: 40 })).violations.map((v) => v.id))];
""")
        self.assertEqual(got, {"clean": [], "broken": ["ac_is_sane"]})

    def test_what_is_kept_off_the_party_is_what_would_have_reached_it(self):
        got = rules("""
const stun = brew('fighter', { type: 'action_option', name: 'P', action: 'bonus', cost: null, save: { ability: 'wis', dc: 'spell' }, conditions: ['stunned'] });
const kept = (reach) => run('fighter', stun, { campaign: { ...campaign, foes: { ...campaign.foes, reach } }, maxLevel: 5 }).perLevel.reduce((n, l) => n + l.spared, 0);
out.none = kept(0);
out.some = kept(0.6) > 0;
""")
        self.assertEqual(got, {"none": 0, "some": True}, "blows that reach nobody were counted as kept off")

    def test_magic_that_hits_nobody_is_not_cast_as_an_attack(self):
        got = rules("""
const ids = new Set(spells.map((s) => s.id));
out.unknown = campaign.notCast.spells.filter((id) => !ids.has(id));
out.cast = ['cleric', 'druid'].flatMap((c) => Object.keys(run(c).coverage.spells)).filter((n) => campaign.notCast.spells.includes(spells.find((s) => s.name === n).id));
const plus = (e) => run('sorcerer', brew('sorcerer', e)).metrics.hits;
out.more = plus({ type: 'spell_damage', cantripsOf: 'Sorcerer', value: 'cha' }) > plus({ type: 'narrative_only' });
""")
        self.assertEqual(got, {"unknown": [], "cast": [], "more": True})

    def test_the_search_steps_over_a_step_too_small_to_see(self):
        got = rules("""
const { tune, HOW_WRITTEN } = await import(app + 'sim/tune.js');
const strong = brew('rogue', { type: 'damage_rider', dice: '3d8', damageType: 'force', trigger: 'on_hit', oncePerTurn: true });
const t = await tune({ ...HOW_WRITTEN, brew: strong, sources, ...rest, campaign });
Object.assign(out, { converged: t.converged, after: Math.abs(t.finalScore.composite) <= t.band, moved: t.applied.length > 1 });
""")
        self.assertEqual(got, {"converged": True, "after": True, "moved": True})

    def test_the_file_holds_what_can_be_played(self):
        got = rules("""
const ids = new Set(monsters.map((x) => x.id));
const steps = campaign.levels.flatMap((l) => l.days.flatMap((d) => d.steps));
const fights = steps.filter((s) => s.foes);
out.unknown = fights.flatMap((s) => [...s.foes, ...(s.wave?.foes || [])]).map(([id]) => id).filter((id) => !ids.has(id));
out.levels = campaign.levels.map((l) => l.level).join();
out.kinds = [...new Set(campaign.levels.flatMap((l) => l.days.map((d) => d.kind)))].sort();
out.played = run('fighter').metrics.encounters === fights.length;
out.rows = campaign.allies.rows.length;
""")
        self.assertEqual(got["unknown"], [])
        self.assertEqual(got["levels"], ",".join(str(n) for n in range(1, 21)))
        self.assertEqual(got["kinds"], ["boss", "delve", "journey", "town", "wild"])
        self.assertTrue(got["played"])
        self.assertEqual(got["rows"], 20)

    def test_the_file_is_what_its_program_writes_and_holds_no_scene(self):
        file = ROOT / "app" / "data" / "test-campaign.json"
        before = file.read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            made = Path(tmp) / "made.json"
            done = subprocess.run([NODE, str(ROOT / "tools" / "write_test_campaign.mjs"), str(made)], capture_output=True, text=True, encoding="utf-8", timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr[-500:])
            # On Windows git may give the file that system's line ends. The program writes the plain ones.
            self.assertEqual(made.read_bytes().decode("utf-8"), before.decode("utf-8").replace("\r\n", "\n"), "write it with the program, never by hand")
        self.assertEqual(file.read_bytes(), before)
        campaign = json.loads(before)
        keys = {k for lv in campaign["levels"] for d in lv["days"] for s in d["steps"] for k in s}
        self.assertEqual(keys, {"fight", "hard", "foes", "wave", "rest"}, "nothing plays checks, saves and talks")
        self.assertIn("guess", campaign["numbersFrom"]["gear"].lower())
        self.assertNotIn("outside", campaign["numbersFrom"])

    def test_every_new_file_is_kept_for_offline(self):
        shell = (ROOT / "app" / "sw.js").read_text(encoding="utf-8")
        for path in ("sim/written.js", "sim/hero.js", "sim/newhero.js", "sim/foes.js", "sim/owncampaign.js", "data/test-campaign.json"):
            self.assertTrue((ROOT / "app" / path).is_file(), path)
            self.assertIn(f"'./{path}'", shell)
        self.assertFalse((ROOT / "app" / "sim" / "outside.js").exists())

    def test_armour_and_items_come_by_level(self):
        got = rules("""
for (const c of ['fighter', 'cleric', 'rogue']) { const h = heroOf({ classId: c, subclassId: SIBLING[c], sources, campaign, ...rest });
  out[c] = [1, 3, 5, 11].map((l) => { h.to(l); return h.character.inventory.find((i) => i.kind === 'armor' && i.name !== 'Shield').name; }); }
const at = (l) => { const h = heroOf({ classId: 'fighter', subclassId: null, sources, campaign, ...rest }); const s = h.to(l); const d = derive(h.character, sources); return [s.attacks[0].attackBonus - d.attacks[0].attackBonus, s.ac - d.ac, s.saves.wis.mod - d.saves.wis.mod]; };
out.plus = [4, 5, 11, 17].map(at);
""")
        self.assertEqual(got["fighter"], ["Chain Mail", "Chain Mail", "Splint Armor", "Plate Armor"])
        self.assertEqual(got["cleric"], ["Chain Shirt", "Chain Shirt", "Breastplate", "Half Plate Armor"])
        self.assertEqual(got["rogue"], ["Leather Armor"] + ["Studded Leather Armor"] * 3)
        self.assertEqual(got["plus"], [[0, 0, 0], [1, 0, 0], [2, 1, 1], [3, 2, 2]])

    def test_a_magic_action_is_the_action_and_a_reaction_has_its_price(self):
        got = rules("""
const play = (c, ...effects) => playFitted({ classId: c, subclassId: 'probe', seed: 1, ...rest, sources: { ...sources, homebrew: [brew(c, ...effects)] }, campaign, maxLevel: 8 });
const blow = (action) => play('fighter', { type: 'action_option', name: 'P', action, expectedDamage: 60, save: { ability: 'wis', dc: 'spell' } }).metrics.hits;
out.magic = blow('magic') > play('fighter').metrics.hits;
// The same as any other action for who has no Action Surge, and below the levels where a foe resists magic.
const same = (action) => JSON.stringify(play('barbarian', { type: 'action_option', name: 'P', action, expectedDamage: 60, save: { ability: 'wis', dc: 'spell' } }).perLevel.slice(0, 3));
out.same = same('magic') === same('action');
const pool = { type: 'resource', name: 'P', max: '1', recharge: 'long' };
const halve = { type: 'reaction_option', name: 'P', trigger: 'hit_by_attack', response: { kind: 'reduce_damage', halve: true } };
const used = (...e) => play('fighter', ...e).metrics.reactionsUsed;
out.free = used(halve); out.once = used(halve, pool); out.said = used({ ...halve, cost: { resource: 'P', amount: 1 } }, pool);
""")
        self.assertTrue(got["magic"])
        self.assertTrue(got["same"])
        self.assertEqual(got["once"], got["said"])
        self.assertLess(got["once"] * 2, got["free"])

    def test_a_kind_of_rule_is_in_the_measure_when_it_moves_a_fight_and_only_then(self):
        got = rules("""
const { EFFECT_TYPES } = await import(app + 'homebrew/effects.js'); const { inFight } = await import(app + 'sim/ownhero.js');
const strong = { ac_formula: { base: 18, ability: 'dex' }, ac_bonus: { value: 4, needsArmor: false }, save_bonus: { value: 8 }, ability_set: { ability: 'con', value: 26 }, crit_range: { range: 10 }, unarmed_strike: { die: '4d12', types: ['force'] },
  ability_substitution: { replace: 'int', with: 'dex', scope: ['save_dc', 'spell_attack'] }, resistance: { types: ['slashing', 'piercing', 'bludgeoning'] }, immunity: { types: ['slashing', 'piercing', 'bludgeoning'] }, advantage_rule: { mode: 'advantage', on: 'Dexterity saving throws' },
  condition_immunity: { conditions: ['Frightened', 'Prone', 'Poisoned'] }, action_option: { action: 'bonus', conditions: ['frightened'] }, reaction_option: { trigger: 'takes_damage', response: { kind: 'reduce_damage', halve: true } }, always_prepared_spells: { byLevel: { 3: ['Hold Person', 'Healing Word'] } }, damage_rider: { trigger: 'on_hit', dice: '3d6', damageType: 'force' },
  hit_effect: { save: { ability: 'wis', dc: 20 }, conditions: ['frightened'], once: true }, self_help: { gives: 'heal', amount: '4d8', when: 'turn' },
  initiative_bonus: { value: 20 }, extra_attacks: { value: 4 }, attack_bonus: { value: 10 }, damage_bonus: { value: 10 }, hp_bonus: { value: '5 * level' }, spell_dc: { value: 5 }, speed_bonus: { value: 30 } };
const more = { sneak: { type: 'advantage_rule', mode: 'advantage', on: 'Stealth checks' }, focus: { type: 'advantage_rule', mode: 'advantage', on: 'concentration' }, first: { type: 'advantage_rule', mode: 'advantage', on: 'Initiative' }, blows: { type: 'advantage_rule', mode: 'advantage', on: 'attack rolls' },
  charm: { type: 'condition_immunity', conditions: ['Charmed'] }, push: { type: 'action_option', action: 'bonus', forcedMove: 15 }, area: { type: 'action_option', action: 'bonus', expectedDamage: 12, aoe: true },
  charms: { type: 'action_option', action: 'bonus', conditions: ['charmed'] }, stone: { type: 'always_prepared_spells', byLevel: { 3: ['Meld into Stone'] } }, spells: { type: 'spell_damage', cantripsOf: 'Wizard', value: 5 }, none: { type: 'spell_damage', value: 5 },
  friend: { type: 'friend_help', when: 'always', gives: 'ac', amount: 4, to: 'all' }, led: { type: 'friend_help', when: 'always', gives: 'move', amount: 1 }, order: { type: 'action_option', action: 'bonus', helps: { gives: 'strike', to: 1 } },
  shield: { type: 'reaction_option', trigger: 'ally_damaged', response: { kind: 'reduce_damage', dice: '2d8' } }, bless: { type: 'always_prepared_spells', byLevel: { 3: ['Bless'] } } };
const play = (k, e) => { const r = playFitted({ classId: k, subclassId: 'probe', seed: 0, ...rest, sources: { ...sources, homebrew: [brew(k, ...e)] }, campaign, maxLevel: 12 }).metrics; return JSON.stringify([r.hits, r.hurt, r.helps]); };
const plain = { fighter: play('fighter', []), wizard: play('wizard', []), bard: play('bard', []) };
const book = { spells, mechanics: m.mechanics, notCast: campaign.notCast.spells };
const probe = (e) => [Object.keys(plain).some((k) => play(k, [e]) !== plain[k]), Boolean(inFight(e, new Set(), book, campaign))];
for (const type of Object.keys(EFFECT_TYPES)) if (type !== 'resource') out[type] = probe({ type, ...(strong[type] || EFFECT_TYPES[type].example) });
for (const [k, e] of Object.entries(more)) out[k] = probe(e);
""")
        self.assertEqual({k: v for k, v in got.items() if v[0] != v[1]}, {}, "[it moved a fight, it is said to]")
        self.assertEqual([k for k in ("condition_immunity", "advantage_rule", "area", "blows", "friend", "order", "shield", "bless") if not got[k][0]], [], "the first campaign weighs none of these")

# One foe of our own beside the party at one level, for one rule at a time.
OWN = """
const block = (name, action, more = {}) => ({ id: `cm-${name}`, name, type: 'humanoid', cr: 1, hp: 4000, ac: 40, initiative: 20, abilities: Object.fromEntries(['str', 'dex', 'con', 'int', 'wis', 'cha'].map((k) => [k, { mod: 0, save: more.saves?.[k] ?? 0 }])),
  actions: action ? [action].flat() : [{ name: 'Stare', text: 'It looks.' }], ...more });
const hits = (text) => ({ name: 'Claw', text: `_Melee Attack Roll:_ +40, reach 5 ft. _Hit:_ ${text}` });
const small = (own, level = 5, steps = null) => ({ ...campaign, id: 'own-test', foes: { ...campaign.foes, reach: 1 }, monsters: own, levels: [{ level, days: [{ kind: 'own', name: 'A', steps: steps || [{ fight: 'F', foes: own.map((m) => [m.id, 1]) }] }] }] });
const act = (more) => ({ type: 'action_option', name: 'P', action: 'bonus', cost: null, ...more });
const seeds = (f, n = 6) => Array.from({ length: n }, (_, seed) => f(seed));
const total = (list, k) => list.reduce((n, r) => n + r.metrics[k], 0);
const turns = (classId, own, more = {}) => { const told = []; run(classId, own, { log: (x) => { if (x.turn) told.push(x); }, fit: priced, ...more }); return told; };
const { priced } = await import(app + 'sim/fitted.js');
"""


# What one more spell still costs who has it: with 24 sets of dice Sleep comes to -0.019 for the cleric and -0.026 for the druid.
KNOWN_LOSS = {"cleric Sleep": -0.03, "druid Sleep": -0.04}


@unittest.skipUnless(NODE, "node is not installed")
class TheRulesOfATurn(unittest.TestCase):
    """The 2024 rules a fight of the written campaign keeps."""

    def test_no_turn_takes_two_spell_slots(self):
        got = rules(OWN + """
for (const c of ['cleric', 'wizard', 'warlock', 'paladin', 'ranger']) {
  const own = { ...brew(c, { type: 'always_prepared_spells', byLevel: { 3: ['Spiritual Weapon', 'Healing Word', 'Divine Favor'] } }) };
  const all = seeds((seed) => turns(c, own, { seed }), 2).flat().map((t) => t.did.filter((d) => d.slot).length);
  out[c] = [Math.max(...all), all.filter(Boolean).length > 20];
}
""")
        self.assertEqual(got, {c: [1, True] for c in ("cleric", "wizard", "warlock", "paladin", "ranger")}, "[most slots in one turn, slots were used]")

    def test_a_spell_more_is_never_a_loss(self):
        """One slot a turn makes a choice of it, and the hero takes what does more."""
        got = rules(OWN + """
for (const c of ['wizard', 'bard', 'druid']) {
  const play = (...effects) => mean(seeds((seed) => run(c, brew(c, ...effects), { seed }), 12));
  const bare = play({ type: 'narrative_only' });
  for (const name of ['Healing Word', 'Spiritual Weapon', 'Produce Flame', "Dragon's Breath", "Hunter's Mark"]) out[`${c} ${name}`] = score(play({ type: 'always_prepared_spells', byLevel: { 3: [name] } }), bare).composite;
}
// These beside all their subclass gives, as somebody would play them.
for (const c of ['ranger', 'paladin', 'cleric', 'druid']) {
  const play = (...effects) => mean(seeds((seed) => run(c, standard(c, ...effects), { seed }), 24));
  const bare = play({ type: 'narrative_only' });
  for (const name of ['Banishment', 'Sleep']) out[`${c} ${name}`] = score(play({ type: 'always_prepared_spells', byLevel: { 3: [name] } }), bare).composite;
}
""")
        # Sleep is one, still: who sleeps is left alone, so the fight lasts longer, and that costs more than the foe's lost turns give.
        for who, most in KNOWN_LOSS.items():
            self.assertGreater(got.pop(who), most, who)
        self.assertEqual({k: v for k, v in got.items() if v < -0.005}, {})
        self.assertGreater(got["wizard Healing Word"], 0.01, "spoken whenever somebody was hurt, in place of a bigger spell, it is worth nothing")

    def test_what_a_bonus_action_only_conjures_is_thrown_with_the_action(self):
        got = rules(OWN + """
const { judge } = await import(app + 'sim/judge.js');
const sub = classes.find((c) => c.id === 'cleric').subclasses.find((s) => s.id === SIBLING.cleric);
const flame = { ...sub, id: 'flame', name: 'Flame', kind: 'subclass', class: 'cleric', features: [...sub.features.map((f, i) => ({ id: `s${i}`, ...f, effects: srdEffects[SIBLING.cleric]?.[f.name] || [] })),
  { id: 'p', name: 'P', level: 3, text: 'Probe.', effects: [{ type: 'always_prepared_spells', byLevel: { 3: ['Produce Flame'] } }] }] };
out.flame = Math.abs((await judge(flame, { campaign: 'written-1' })).before);
const conjured = ['Produce Flame', "Dragon's Breath", 'Flame Blade'];
const given = brew('cleric', { type: 'always_prepared_spells', byLevel: { 3: conjured } });
const two = seeds((seed) => turns('cleric', given, { seed }), 6).flat().filter((t) => t.did.some((d) => conjured.includes(d.spell)));
out.used = two.length > 5;
out.beside = two.filter((t) => t.did.filter((d) => d.spell && !conjured.includes(d.spell) && spells.find((s) => s.name === d.spell).castingTime === 'Action').length).length;
""")
        self.assertLessEqual(got["flame"], 0.05, "one cantrip more made a cleric too strong")
        self.assertTrue(got["used"])
        self.assertEqual(got["beside"], 0, "it was thrown beside another spell that takes the action")

    def test_action_surge_is_no_magic_action(self):
        got = rules(OWN + """
const did = (kind) => seeds((seed) => turns('fighter', brew('fighter', act({ action: kind, expectedDamage: 200, save: { ability: 'dex', dc: 'spell' } })), { seed, maxLevel: 8 }), 3).flat().flatMap((t) => t.did.filter((d) => d.act === 'P'));
const n = (list) => [list.length > 10, list.filter((d) => d.surge).length > 0];
out.magic = n(did('magic')); out.plain = n(did('action'));
""")
        self.assertEqual(got, {"magic": [True, False], "plain": [True, True]}, "[used, used with Action Surge]")

    def test_a_foe_chooses_to_succeed_while_it_can(self):
        got = rules(OWN + """
// A point of damage with it: for the condition alone nobody would go on trying (the next test).
const stun = brew('fighter', act({ save: { ability: 'wis', dc: 40 }, expectedDamage: 1, conditions: ['stunned'] }));
const boss = (...traits) => small([block('boss', hits('4 (1d4 + 2) Slashing damage.'), { traits })]);
const lost = (...traits) => run('fighter', stun, { campaign: boss(...traits) }).perLevel.reduce((n, l) => n + l.spared, 0);
const once = lost() / 20;
const text = 'If the boss fails a saving throw, it can choose to succeed instead.';
out.held = [lost({ name: 'Legendary Resistance (3/Day)', text }), lost({ name: 'Legendary Resistance (4/Day, or 5/Day in Lair)', text })].map((n) => Math.round((lost() - n) / once));
""")
        self.assertEqual(got["held"], [3, 4], "it failed as many times fewer as its stat block says")

    def test_no_condition_is_laid_again_on_a_foe_that_was_seen_to_shrug_it_off(self):
        got = rules(OWN + """
// A boss worth holding, whose blows reach nobody, so the hero is not hurt.
const boss = (...traits) => ({ ...small([block('boss', hits('90 (20d8) Slashing damage.'), { traits, xp: 90000, saves: { cha: -30 } })], 17), foes: { reach: 0 } });
const holds = brew('ranger', { type: 'always_prepared_spells', byLevel: { 3: ['Banishment'] } });
const cast = (...traits) => seeds((seed) => turns('ranger', holds, { seed, campaign: boss(...traits) }).flatMap((t) => t.did).filter((d) => d.spell === 'Banishment').length, 4);
out.shrugs = cast({ name: 'Legendary Resistance (3/Day)', text: 'If the boss fails a saving throw, it can choose to succeed instead.' });
out.held = cast().every((n) => n > 0);
""")
        self.assertEqual(got, {"shrugs": [1] * 4, "held": True}, "once nobody can know; after that a slot and a turn are lost for nothing")

    def test_a_spell_that_is_free_at_will_takes_no_slot(self):
        got = rules(OWN + """
const gives = (more) => brew('cleric', { type: 'always_prepared_spells', byLevel: { 3: ['Fireball'] }, ...more });
const cast = (more) => seeds((seed) => turns('cleric', gives(more), { seed, maxLevel: 8 }), 2).flat().flatMap((t) => t.did.filter((d) => d.spell === 'Fireball'));
const [free, paid] = [cast({ atWill: true }), cast({})];
out.free = [free.length > paid.length, free.filter((d) => d.slot).length]; out.paid = paid.length > 0 && paid.every((d) => d.slot);
""")
        self.assertEqual(got, {"free": [True, 0], "paid": True}, "[cast more often than for slots, castings that took a slot]")

    def test_a_flame_that_burns_leaves_the_bonus_action_free(self):
        got = rules(OWN + """
const both = brew('cleric', { type: 'always_prepared_spells', byLevel: { 3: ['Produce Flame'] } }, act({ name: 'Blow', expectedDamage: 1, save: { ability: 'dex', dc: 15 } }));
const told = seeds((seed) => turns('cleric', both, { seed }), 6).flat();
const lit = new Set(); let [later, beside, first] = [0, 0, 0];
for (const t of told) { if (!t.did.some((d) => d.spell === 'Produce Flame')) continue; const blow = t.did.some((d) => d.act === 'Blow'); if (t.turn === 1) lit.clear();
  if (lit.has(t.where)) { later += 1; beside += blow; } else { first += blow; lit.clear(); lit.add(t.where); } }
Object.assign(out, { many: later > 10, most: beside > later * 0.8, first });
""")
        self.assertEqual(got, {"many": True, "most": True, "first": 0}, "only conjuring it takes the bonus action")

    def test_the_spell_of_the_action_is_weighed_against_a_smite(self):
        """One slot a turn: a spell a little better than the blows is worse than the blows and a smite."""
        got = rules(OWN + """
const foe = small([block('ogre', hits('9 (2d8) Slashing damage.'), { ac: 5, xp: 90000, hp: 400, saves: { con: -30 } })], 3);
const told = seeds((seed) => turns('paladin', brew('paladin', { type: 'always_prepared_spells', byLevel: { 3: ['Guiding Bolt'] } }), { seed, campaign: foe }), 6).flat().flatMap((t) => t.did.map((d) => d.spell));
out.bolts = told.filter((n) => n === 'Guiding Bolt').length; out.smites = told.filter((n) => /Smite/.test(n)).length > 5;
""")
        self.assertEqual(got, {"bolts": 0, "smites": True})

    def test_magic_resistance_is_advantage_against_magic_only(self):
        got = rules(OWN + """
const text = 'The guard has Advantage on saving throws against spells and other magical effects.';
const guard = (...traits) => small([block('guard', null, { traits, hp: 100000 })]);
const dealt = (c, own, ...traits) => total(seeds((seed) => run(c, own, { seed, campaign: guard(...traits), fit: priced })), 'damageDealt');
const part = (c, own, name, t = text) => dealt(c, own, { name, text: t }) / dealt(c, own);
const blast = (action) => brew('fighter', act({ action, expectedDamage: 100, save: { ability: 'dex', dc: 11 } }));
out.magic = part('fighter', blast('magic'), 'Magic Resistance'); out.plain = part('fighter', blast('bonus'), 'Magic Resistance');
out.never = part('fighter', blast('magic'), 'Greater Magic Resistance', 'The guard automatically succeeds on saving throws against spells and other magical effects, and the attack rolls of spells automatically miss it.');
""")
        self.assertAlmostEqual(got["magic"], 0.5, delta=0.12)
        self.assertEqual(got["plain"], 1, "a blow that is no magic is saved against as ever")
        self.assertLess(got["never"], 0.1)

    def test_a_big_thing_comes_back_as_often_as_its_stat_block_says(self):
        got = rules(OWN + """
const used = (back) => { const one = { ...block('drake', { name: `Breath (Recharge ${back})`, text: '_Dexterity Saving Throw:_ DC 60, one creature. _Failure:_ 1 Fire damage.' }), hp: 100000 };
  return total(seeds((seed) => run('fighter', null, { seed, subclassId: null, campaign: { ...small([one]), allies: { ...campaign.allies, rows: campaign.allies.rows.map((r) => [r[0], r[1], 0.001, ...r.slice(3)]) } } }), 40), 'damageTaken') / 40; };
out.six = used('6'); out.five = used('5-6'); out.four = used('4-6');
""")
        # 20 rounds: the first is sure, and each after it has its chance. Who is down takes none, and one point hurts nobody much.
        self.assertGreater(got["four"] / got["six"], 1.8)
        self.assertGreater(got["five"], got["six"])
        self.assertGreater(got["four"], got["five"])

    def test_who_is_stable_rolls_no_more(self):
        got = rules(OWN + """
const told = seeds((seed) => turns('wizard', null, { seed }), 6);
let stable = 0; out.moved = 0;
for (const list of told) list.forEach((t, i) => { const next = list[i + 1];
  if (!t.down || t.saves.won < 3 || !next || next.where !== t.where) return;
  stable += 1; if (next.down && JSON.stringify(next.saves) !== JSON.stringify(t.saves)) out.moved += 1; });
out.seen = stable > 0;
""")
        self.assertEqual(got, {"moved": 0, "seen": True})

    def test_who_is_stunned_holds_no_spell(self):
        got = rules(OWN + """
const gaze = block('gazer', [hits('1 Slashing damage.'), { name: 'Gaze', text: '_Wisdom Saving Throw:_ DC 14, one creature. _Failure:_ The target has the Stunned condition.' }], { initiative: 2, ac: 12 });
const told = seeds((seed) => turns('ranger', null, { seed, campaign: small([gaze, { ...gaze, id: 'cm-b' }, { ...gaze, id: 'cm-c' }]) }), 8).flat();
out.held = told.filter((t) => t.holds && !t.lost).length > 0;
out.lost = told.filter((t) => t.lost).length > 3;
out.kept = told.filter((t) => t.lost && t.holds).length;
""")
        self.assertEqual(got, {"held": True, "lost": True, "kept": 0})

    def test_who_is_helpless_fails_strength_and_dexterity_saves(self):
        got = rules(OWN + """
// A foe: held by the action, and struck by the bonus action after it. Its Dexterity save is one it never fails else.
const foe = small([block('ape', null, { hp: 100000, saves: { wis: -30, dex: 60 } })]);
const both = (name) => brew('fighter', act({ name: 'Hold', action: 'action', expectedDamage: 90, save: { ability: 'wis', dc: 20 }, conditions: [name] }), act({ name: 'Blow', expectedDamage: 1000, save: { ability: 'dex', dc: 20 } }));
const dealt = (name) => run('fighter', both(name), { campaign: foe }).metrics.damageDealt;
out.foe = [dealt('stunned') > 10000, dealt('poisoned') < 5000, dealt('incapacitated') < 5000];
// The hero: a claw that holds, and a fire anybody saves against who can move.
const fire = block('fire', { name: 'Fire', text: '_Dexterity Saving Throw:_ DC 1, one creature. _Failure:_ 3 Fire damage.' }, { initiative: 20 });
const claw = (word) => block('claw', hits(`1 Slashing damage, and the target has the ${word} condition.`), { initiative: 30 });
const burnt = (word) => total(seeds((seed) => run('fighter', null, { seed, campaign: small([claw(word), fire]) })), 'damageTaken');
out.hero = burnt('Paralyzed') > burnt('Grappled');
""")
        self.assertEqual(got, {"foe": [True, True, True], "hero": True})


@unittest.skipUnless(NODE, "node is not installed")
class TheDmsOwn(unittest.TestCase):
    def test_a_list_of_fights_becomes_a_campaign(self):
        got = rules("""
const own = [{ ...monsters.find((x) => x.id === 'ogre'), id: 'cm-bog', name: 'Bog Thing' }, { id: 'cm-empty', name: 'Only A Name', hp: 0, actions: [] }];
const fights = [{ name: 'Gate', level: 3, foes: [{ id: 'cm-bog', count: 1 }, { name: 'goblin warrior', count: 4 }] }, { name: 'Well', level: 3, foes: [{ id: 'wolf', count: 3 }] },
  { name: 'Barn', level: 3, foes: [{ id: 'wolf', count: 2 }] }, { name: 'Hill', level: 3, foes: [{ id: 'ogre', count: 1 }] },
  { name: 'Hall', level: 4, foes: [{ id: 'cm-empty', count: 1 }, { name: 'Nobody', count: 1 }] }, { name: 'Peak', level: 4, foes: [{ name: 'Tarrasque', count: 1 }] }, { name: 'Lost', foes: [{ id: 'wolf' }] }];
const { campaign: mine, left } = campaignOf({ fights, monsters, own, base: campaign });
Object.assign(out, { left, days: mine.levels.map((l) => l.days.map((d) => d.steps.map((s) => s.rest || s.fight))), monsters: mine.monsters.map((x) => x.id) });
const got = runCampaign({ classId: 'cleric', subclassId: 'life-domain', seed: 1, ...rest, sources, campaign: mine });
out.played = [got.metrics.encounters, got.perLevel.map((l) => l.level)];
""")
        self.assertEqual(got["days"], [[["Gate", "Well", "short", "Barn"], ["Hill"]]])
        self.assertEqual(got["played"], [4, [3]])
        self.assertEqual(got["monsters"], ["cm-bog"])
        self.assertEqual(len(got["left"]), 4, got["left"])

    def test_it_takes_along_all_the_written_one_says_and_its_id_is_no_name(self):
        got = rules("""
const wolf = { id: 'cm-w', name: 'My Wolf', hp: 11, ac: 12, actions: monsters.find((x) => x.id === 'wolf').actions, abilities: {} };
const make = (more = {}, fight = {}, own = [wolf]) => campaignOf({ name: 'The Secret Of The Mill', fights: [{ name: 'The Traitor', level: 6, foes: [{ id: 'cm-w', count: 3 }], ...fight }, { level: 6, foes: [{ id: 'ogre', count: 2 }] }], monsters, own, base: campaign, ...more }).campaign;
const mine = make();
out.forgot = Object.keys(campaign).filter((k) => !(k in mine) && k !== 'about');
out.stone = playFitted({ classId: 'cleric', subclassId: 'life-domain', seed: 1, ...rest, sources, campaign: make({}, { foes: [{ id: 'hill-giant', count: 4 }] }) }).coverage.spells['Meld into Stone'] || 0;
out.id = /^own-[a-z0-9]+$/.test(mine.id);
out.same = [make({ name: 'Other' }).id, make({}, { name: 'Other' }).id, make({}, {}, [{ ...wolf, name: 'Grey' }]).id].map((id) => id === mine.id);
out.other = [make({}, { level: 7 }).id, make({}, { foes: [{ id: 'cm-w', count: 4 }] }).id, make({}, {}, [{ ...wolf, hp: 90 }]).id, make({}, { wave: { round: 2, foes: [{ id: 'ogre', count: 1 }] } }).id, make({ base: { ...campaign, id: 'written-2' } }).id].map((id) => id === mine.id);
""")
        self.assertEqual(got, {"forgot": [], "stone": 0, "id": True, "same": [True] * 3, "other": [False] * 5})

    def test_the_three_places_that_have_one(self):
        got = rules("""
const page = (order, name, foes, text) => ({ id: `p${order}`, order, name, foes, parts: [{ id: 'a', as: 'text', text }] });
out.pages = fightsOfPages([page(3, 'Cave', ['ogre'], 'Dark.'), page(1, 'Road', [], 'Three wary [wolves](monsters/wolf) wait.'), page(2, 'Inn', [], 'Nobody.')], { low: 2, high: 3 });
out.prepared = fightsPrepared({ encounterTemplates: [{ id: 't', name: 'Bridge', monsters: [{ monsterId: 'wolf', count: 2 }] }] }, 5);
out.played = fightsPlayed([{ type: 'encounter_start', payload: { name: 'Ford', combatants: ['Mira', 'Wolf', 'Wolf 2'] } }, { type: 'encounter_start', payload: { combatants: 5, xp: 200 } }], { level: 2, heroes: ['Mira'] });
""")
        self.assertEqual(got["pages"], [{"name": "Road", "foes": [{"id": "wolf", "count": 3}], "level": 2}, {"name": "Cave", "foes": [{"id": "ogre", "count": 1}], "level": 3}])
        self.assertEqual(got["prepared"], [{"name": "Bridge", "level": 5, "foes": [{"id": "wolf", "count": 2}]}])
        self.assertEqual(got["played"], [{"name": "Ford", "level": 2, "foes": [{"name": "Wolf", "count": 2}]}])


# Metrics of seed 3. The first campaign, all twelve standard heroes at levels 1 to 8, as it plays and as a balance plays it, taken
# from commit cccdf31, the last one without a second campaign.
PINNED = {
    "fighter": ["320bdb203819a2cacf040f14bd5080d7", "320bdb203819a2cacf040f14bd5080d7"],
    "wizard": ["31e40e731af456418f645f47ca0efb08", "31e40e731af456418f645f47ca0efb08"],
    "warlock": ["fcd264234395281f714fe13811d89341", "fcd264234395281f714fe13811d89341"],
    "monk": ["3ba91a68a69996b632179abbc24d1999", "2f84fd625fbd1396abee1e78a48b5344"],
    "sorcerer": ["ddff3a197a07db07c9aabc4653c6825d", "ddff3a197a07db07c9aabc4653c6825d"],
    "barbarian": ["1e98128969779e764a127092d365f97b", "1e98128969779e764a127092d365f97b"],
    "rogue": ["cea521431c5f897e9a22ef5ea9811d53", "cea521431c5f897e9a22ef5ea9811d53"],
    "cleric": ["7df778f151ed5d701de186fe5ee61815", "177d1c13238805353d773f7f588cc51b"],
    "druid": ["bb948f28d7628ae39627ad664efb11f7", "361e564546b1052b49f590718925ced4"],
    "paladin": ["32d1c5306abe6021d7ee175b4e1c8ad4", "7d1b9859fbfb08447e33d2f5481bbba4"],
    "ranger": ["1fcc7f236788fbc40b6567d5adea51a4", "2cf98981a87e23ce60578f698b61247b"],
    "bard": ["44d27cff97e1c5009baf9c5a8f5285b7", "960906419d169957ebd8bba89d67d90b"],
}
# The written one: all twelve standard heroes, all levels, measure 2. All twelve moved against measure 1, for the foes
# are read in full now; the bard, the cleric and the paladin help their friends as well, and who heals is no longer
# struck more for it. No version of the app that went out had measure 1, so no answer of it is kept by anybody.
PINNED_WRITTEN = {
    "sorcerer": "4c7b2ce5799c7aca19a50559a1ca0c99",
    "monk": "10b517f8d33d18d453c41c2cf991251b",
    "fighter": "6998428ec7b79e2e572b400512972338",
    "barbarian": "baac40c0f8e6f2f281c04a028a53abb9",
    "rogue": "051418c6b33d503d10f0a273b0ecfa71",
    "cleric": "bdcac1589bd6e045929d9d6bc076db41",
    "druid": "006ccfad76bfb210b77cc0a359735ebf",
    "paladin": "05803d1498686290ac85b24a06c2e7b5",
    "ranger": "f84a07f6437affae2bc82f99fad4fdc4",
    "bard": "14f6c52d6f178ee56d4b3a2652ff6d55",
    "warlock": "b2d28f5a2332dde7350b3c7da9590c26",
    "wizard": "adc2f520cfe34de11e037b043ad84ba7",
}

# Moved with measure 2, as the twelve above. Measure 3 moved none of all these: what it plays anew no standard hero has.
# Whole answers of judge() in the written campaign, the first with its search and its check: a fighter's and a druid's.
PINNED_ANSWER = "f939ddd566bc2eb63d07a2d66d9e2023"
PINNED_MAGIC = "5d355312b9ded5feef9cb407ad84b22b"

if __name__ == "__main__":
    unittest.main()
