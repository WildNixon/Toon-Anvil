/**
 * Application gym - graded integration testing for the app itself.
 *
 * The campaign emulator grades GAME BALANCE: is this subclass too strong. This
 * grades the APPLICATION: do the features work, do they work together, and do
 * they stay working. Different question, same discipline - pre-registered bars,
 * coverage that is measured rather than assumed, and failures that are named
 * instead of averaged away.
 *
 * Two tiers, because they catch different things and pretending they are one
 * measurement would flatter both:
 *
 *   logic  scripted through the real modules with a memory-backed store, a
 *          seeded RNG and a frozen clock. Deterministic, assertion-dense, and
 *          the place a wrong number shows up.
 *   ui     drives the actual rendered modes in the page. Few assertions and
 *          slower, but it is the only tier that catches a mode whose wiring
 *          broke while its logic stayed perfect.
 *
 * A suite that cannot run reports as ERROR, never as passing-with-zero-checks.
 * A scenario with no assertions is itself a failure: the harness refuses to
 * count an empty test as a green one, which is the oldest way a suite lies.
 */

import { seededRng } from '../core/rng.js';
import { d20 } from '../core/dice.js';
import * as heroacts from '../core/heroacts.js';
import { byName, entriesNamed, forge, madeOn, unmade } from '../modes/shop/magic.js';
import * as spellcast from '../core/spellcast.js';
import { derive, setChoice } from '../core/derive.js';
import { attacksAgainst, conditionRules } from '../core/conditions.js';
import * as feats from '../core/feats.js';
import * as levelup from '../core/levelup.js';
import { checkAll, INVARIANT_IDS } from './invariants.js';
import { serverBase } from '../core/db.js';
import { STANDARD_ARRAY } from '../core/rules2024.js';
import * as drawerMoves from '../modes/dm/drawer.js';
import { basesOf, makeItem } from '../modes/shop/making.js';
import * as SOCIAL_RULES from '../core/social.js';

/**
 * Render a monster to conventional statblock text.
 *
 * Exists so the parser can be tested against real data rather than a handful
 * of hand-written fixtures: render each of the 330 bundled monsters, read it
 * back, and the numbers must match. A fixture proves the parser handles the
 * fixture; this proves it handles the corpus.
 */
function renderStatblock(m) {
  const lines = [];
  lines.push(m.name);
  lines.push(`${m.size || ''} ${m.type || ''}${m.tags ? ` (${m.tags})` : ''}`
    + `${m.alignment ? `, ${m.alignment}` : ''}`.trim());
  lines.push(`Armor Class ${m.ac}`);
  lines.push(`Hit Points ${m.hp}${m.hitDice ? ` (${m.hitDice})` : ''}`);
  lines.push(`Speed ${m.speed || '30 ft.'}`);

  for (const k of ['str', 'dex', 'con', 'int', 'wis', 'cha']) {
    const a = m.abilities?.[k];
    if (!a) continue;
    const mod = a.mod >= 0 ? `+${a.mod}` : `${a.mod}`;
    const save = a.save >= 0 ? `+${a.save}` : `${a.save}`;
    lines.push(`${k.toUpperCase()} ${a.score} ${mod} ${save}`);
  }

  if (m.skills) lines.push(`Skills ${m.skills}`);
  if (m.resistances) lines.push(`Damage Resistances ${m.resistances}`);
  if (m.immunities) lines.push(`Damage Immunities ${m.immunities}`);
  if (m.vulnerabilities) lines.push(`Damage Vulnerabilities ${m.vulnerabilities}`);
  if (m.senses) lines.push(`Senses ${m.senses}`);
  if (m.languages) lines.push(`Languages ${m.languages}`);
  if (m.gear) lines.push(`Gear ${m.gear}`);
  lines.push(`Challenge ${m.crText || m.cr} (XP ${m.xp || 0}; PB +${m.pb || 2})`);

  for (const [heading, list] of [
    ['Traits', m.traits], ['Actions', m.actions],
    ['Bonus Actions', m.bonusActions], ['Reactions', m.reactions],
    ['Legendary Actions', m.legendaryActions]]) {
    if (!list?.length) continue;
    lines.push('');
    lines.push(heading);
    for (const a of list) lines.push(`${a.name}. ${a.text}`);
  }
  return lines.join('\n');
}

/* ------------------------------------------------------------------ */
/* assertion harness                                                   */
/* ------------------------------------------------------------------ */

/**
 * Per-scenario recorder.
 *
 * Every assertion is counted whether it passes or fails, so "3 checks, 3
 * passed" can be told apart from "0 checks, nothing failed" - the second is
 * not a pass and this harness will not report it as one.
 */
export class Check {
  constructor(scenario) {
    this.scenario = scenario;
    this.passed = 0;
    this.failures = [];
    this.touched = new Set();
    this.metrics = new Map();
  }

  /** Record that a feature was actually exercised. */
  feature(...names) { for (const n of names) this.touched.add(n); }

  ok(condition, label, detail = '') {
    if (condition) { this.passed += 1; return true; }
    this.failures.push({ label, detail });
    return false;
  }

  eq(actual, expected, label) {
    const a = JSON.stringify(actual);
    const e = JSON.stringify(expected);
    return this.ok(a === e, label, `expected ${e}, got ${a}`);
  }

  near(actual, expected, tol, label) {
    return this.ok(Math.abs(actual - expected) <= tol, label,
      `expected ${expected} +/- ${tol}, got ${actual}`);
  }

  /**
   * Record a MEASUREMENT, not a claim.
   *
   * ok/eq/near answer "is this right". This answers "how much", which has
   * no pass and no fail - so it deliberately does not touch `passed` or
   * `failures`, and the rule that a scenario asserting nothing is not a
   * pass stays exactly as it was. A scenario that only measures still
   * counts as empty, which is correct: it proved nothing.
   *
   * A non-finite value is refused LOUDLY rather than stored, because a NaN
   * that silently becomes 0 is how a chart ends up lying. `value` is
   * positional and is never ||-defaulted anywhere on this path: 0 is a
   * legitimate reading (already on screen, nothing spent) and must survive.
   *
   * `of` names the subject when one scenario measures many things - the
   * question id, the seat, the screen - so rows stay distinguishable.
   */
  metric(name, value, { unit = null, of = null } = {}) {
    if (!Number.isFinite(value)) {
      this.failures.push({
        label: `metric "${name}" was not a finite number`,
        detail: `${of ? `${of}: ` : ''}${String(value)}`,
      });
      return null;
    }
    const row = { name, value, unit, of };
    this.metrics.set(of ? `${name}@${of}` : name, row);
    return row;
  }

  /** Deep equality, for round-trip checks where a diff is the useful output. */
  same(a, b, label) {
    const diff = firstDifference(a, b);
    return this.ok(diff === null, label, diff || '');
  }

  get total() { return this.passed + this.failures.length; }
}

/** First differing path between two structures - far more useful than false. */
export function firstDifference(a, b, path = '') {
  if (a === b) return null;
  if (typeof a !== typeof b) return `${path || '<root>'}: ${typeof a} vs ${typeof b}`;
  if (a === null || b === null || typeof a !== 'object') {
    return `${path || '<root>'}: ${JSON.stringify(a)} vs ${JSON.stringify(b)}`;
  }
  if (Array.isArray(a) !== Array.isArray(b)) return `${path}: array vs object`;
  if (Array.isArray(a) && a.length !== b.length) {
    return `${path}.length: ${a.length} vs ${b.length}`;
  }
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  for (const k of keys) {
    const d = firstDifference(a[k], b[k], path ? `${path}.${k}` : k);
    if (d) return d;
  }
  return null;
}

/* ------------------------------------------------------------------ */
/* fixtures                                                            */
/* ------------------------------------------------------------------ */

/** A complete, valid character. Explicit so a schema change fails loudly. */
export function makeChar(over = {}) {
  return {
    id: over.id || 'gym-char',
    name: over.name || 'Gym Subject',
    ruleset: '2024',
    species: over.species ?? 'human',
    background: over.background ?? 'soldier',
    classes: over.classes || [{ class: 'fighter', level: 5, subclass: null }],
    abilities: over.abilities || { str: 16, dex: 14, con: 14, int: 10, wis: 12, cha: 8 },
    abilityBonuses: over.abilityBonuses || {},
    skills: over.skills || ['athletics', 'perception'],
    feats: over.feats || [],
    hp: over.hp || {},
    hitDice: over.hitDice || {},
    inventory: over.inventory || [],
    currency: over.currency || { gp: 50 },
    spells: over.spells || { prepared: [], known: [] },
    slotState: over.slotState || {},
    resourceState: over.resourceState || {},
    toggles: over.toggles || {},
    conditions: over.conditions || [],
    exhaustion: over.exhaustion ?? 0,
    deathSaves: over.deathSaves || { successes: 0, failures: 0 },
    ...over,
  };
}

/* ------------------------------------------------------------------ */
/* suites                                                              */
/* ------------------------------------------------------------------ */

/**
 * Each scenario gets (check, ctx) where ctx carries the loaded compendium and
 * a seeded rng. Scenarios must not depend on each other's state; the runner
 * gives each a fresh Check and they are safe to reorder.
 */
/* ------------------------------------------------------------------ */
/* the drawer                                                          */
/* ------------------------------------------------------------------ */

/** A Watchful Ring of the Gecko: two Uncommon properties, so it is Rare. */
const GECKO = { base: 'ring', properties: [{ id: 'ward-1' }, { id: 'climb' }], quirk: { id: 'hums' } };

/** The modules of a made thing and of the drawer, as a mutation left them, and the books they ask for. */
async function drawerParts(ctx) {
  const [drawer, making, veil] = await Promise.all([
    import('../modes/dm/drawer.js'), import('../modes/shop/making.js'), import('../core/veil.js')]);
  return { drawer: { ...drawer, ...ctx.drawer }, making: { ...making, ...ctx.making }, veil: { ...veil, ...ctx.veil },
    books: { equipment: ctx.sources.equipment, items: ctx.magicItems } };
}

/**
 * A table of its own for one scenario: a campaign, two heroes, and a store that
 * can be made to fail. `spoil` puts its own functions in front of the store's
 * for as long as `work` runs; each is given the kind, the real call, and what
 * was passed. The store the other suites share is put back at the end.
 */
async function atTheDrawer(ctx, play) {
  const { db, initDb, MemoryAdapter } = await import('../core/db.js');
  const { setState, getState } = await import('../core/store.js');
  const { CHEST } = await import('../core/trade.js');
  const panel = await import('../modes/dm/drawer-panel.js');
  const parts = await drawerParts(ctx);
  const shared = await db.init();
  const was = { characters: getState().characters, characterId: getState().characterId };
  const store = new MemoryAdapter();
  await initDb({ inject: store });
  const spoil = async (over, work) => {
    for (const [name, fn] of Object.entries(over)) {
      store[name] = async (...args) => fn(args[0], () => MemoryAdapter.prototype[name].apply(store, args), args[1]);
    }
    try { await work(); } finally { for (const name of Object.keys(over)) delete store[name]; }
  };
  try {
    await db.put('campaigns', { id: 'gym-drawer', name: 'Gym drawer', active: true, day: 3 });
    const heroes = [];
    for (const name of ['Mira', 'Bo']) {
      heroes.push(await db.put('characters', makeChar({ id: `gym-${name.toLowerCase()}`, name, campaignId: 'gym-drawer', inventory: [] })));
    }
    setState({ characters: heroes, characterId: null });
    await play({
      ...parts, db, panel, spoil, CHEST,
      lines: () => store.events,
      record: (id) => db.get('drawer', id),
      hero: (name) => db.get('characters', `gym-${name}`),
      make: async () => {
        const { item } = parts.making.makeItem(GECKO, parts.books);
        return (await db.add('drawer', parts.drawer.newRecord({ thing: item, made: GECKO, campaignId: 'gym-drawer' }))).record.id;
      },
    });
  } finally {
    await initDb({ inject: shared });
    setState(was);
  }
}

/** core/scenes.js and core/social.js, with what a mutation puts in front of them. */
async function talkParts(ctx) {
  const [scenes, social] = await Promise.all([import('../core/scenes.js'), import('../core/social.js')]);
  const rules = await scenes.talkWords();
  const engine = { ...social, ...ctx.talkEngine };
  return { scenes: { ...scenes, ...ctx.scenes }, social: engine, rules };
}

/** Two people, a campaign and a talk that is on, in a store of their own. `lose` takes the answer of saves of one kind. */
async function atATalk(ctx, play) {
  const { db, initDb, MemoryAdapter } = await import('../core/db.js');
  const { scenes, social, rules } = await talkParts(ctx);
  const shared = await db.init();
  const store = new MemoryAdapter();
  await initDb({ inject: store });
  const how = { rules, engine: social };
  /** `times` saves of `kind` land and nobody answers; with `never` they do not land. */
  const lose = async (kind, work, { never = false, times = 1 } = {}) => {
    let left = times;
    const name = kind === 'events' ? 'appendEvents' : 'put';
    store[name] = async (...args) => {
      const hit = left > 0 && (kind === 'events' || args[0] === kind);
      if (hit) left -= 1;
      if (hit && never) throw new Error('nobody answered');
      const out = await MemoryAdapter.prototype[name].apply(store, args);
      if (hit) throw new Error('nobody answered');
      return out;
    };
    try { return await work().catch((err) => ({ failed: err.message })); } finally { delete store[name]; }
  };
  try {
    await db.put('campaigns', { id: 'gym-talk', name: 'Gym talk', active: true, day: 1, factions: [{ id: 'f1', name: 'The mill', standing: 0, public: true }] });
    for (const name of ['Maren', 'Odo']) await db.put('npcs', { id: `npc-${name.toLowerCase()}`, name, shown: true, campaignId: 'gym-talk', disposition: 0 });
    const ready = async (more = {}) => (await db.add('scenes', { ...scenes.newScene({ campaignId: 'gym-talk', title: 'At the mill', cast: ['npc-maren', 'npc-odo'] }), ...more })).record;
    const first = await ready();
    const { scene } = await scenes.goLive(first, how);
    await play({
      db, store, scenes, social, rules, how, lose, ready, scene,
      stored: (id = scene.id) => db.get('scenes', id),
      person: (name) => db.get('npcs', `npc-${name}`),
      campaign: () => db.get('campaigns', 'gym-talk'),
      lines: (type) => store.events.filter((e) => e.type === type),
      turn: (now, more = {}, total = 30) => social.playTurn(now, { id: null, heroId: 'mira', approach: 'appeal', stance: 'sincere', find: null, token: null,
        help: false, claim: null, lean: null, attitude: null, ...more }, { total }, rules).scene,
    });
  } finally { await initDb({ inject: shared }); }
}

/** A talk with one person in it, who is nothing to anybody yet. `person` and `more` are laid over them. */
function gymTalk(person = {}, more = {}) {
  return { id: 'gym-talk', state: 'live', cast: ['npc'], speaker: 'npc', interest: 2, patience: 3, helped: false, flat: false, simple: false,
    objections: [], facts: [], claims: [], turns: [],
    people: { npc: { name: 'Tamsin', archetype: 'keeper', int: 10, trust: 0, respect: 0, fear: 0, affection: 0, suspicion: 0, start: 0, motivations: [], pitfalls: [], gates: [], reply: null, ...person } }, ...more };
}

const gymMove = (approach, more = {}) => ({ id: null, heroId: 'gym-mira', approach, stance: 'sincere', find: null, help: false, token: null, claim: null, lean: null, attitude: null, ...more });
const gymRoll = (a, b, skill, more = {}) => ({ dice: [a, b], skill, total: null, added: null, ...more });

const TALK_ONLY = 'TALKONLYTHEDMSEES';
const TALK_KEYS = ['id', 'state', 'title', 'campaignId', 'updatedAt', 'liveAt', 'cast', 'patienceBand', 'objections', 'found', 'helped', 'simple',
  'tokens', 'played', 'heard', 'interest'];
const TALK_INSIDE = { cast: ['name', 'speaking'], objections: ['text', 'answered'], found: ['kind', 'approach', 'text'], tokens: ['id', 'kind', 'text'], heard: ['id', 'what'] };

export const SUITES = [

  /* ---------------- derivation ------------------------------------ */
  {
    id: 'derive',
    title: 'Derivation engine',
    why: 'Every screen and every export reads from derive(). If it is wrong or '
       + 'impure, everything downstream is wrong in the same way.',
    scenarios: [
      {
        id: 'purity',
        title: 'derive() is pure and repeatable',
        run(c, { sources }) {
          const ch = makeChar();
          const snapshot = structuredClone(ch);
          const a = derive(ch, sources);
          const b = derive(ch, sources);
          c.feature('derive');
          c.same(ch, snapshot, 'derive does not mutate the character it is given');
          c.same(a, b, 'derive is deterministic for identical input');
        },
      },
      {
        id: 'hp_scaling',
        title: 'Hit points follow class, level and Constitution',
        run(c, { sources }) {
          c.feature('derive', 'hp');
          const hp = (cls, level, con) => derive(
            makeChar({ classes: [{ class: cls, level, subclass: null }],
              abilities: { str: 10, dex: 10, con, int: 10, wis: 10, cha: 10 } }),
            sources,
          ).hp.max;
          // d10 fighter, con 10: 10 at L1, +6 per level after.
          c.eq(hp('fighter', 1, 10), 10, 'fighter L1 con10 = 10');
          c.eq(hp('fighter', 5, 10), 34, 'fighter L5 con10 = 34');
          // +2 con adds 2 per level, so +10 across five levels.
          c.eq(hp('fighter', 5, 14), 44, 'fighter L5 con14 = 44');
          c.eq(hp('wizard', 5, 10), 22, 'wizard L5 con10 = 22');
          c.ok(hp('fighter', 5, 10) > hp('wizard', 5, 10),
            'a d10 class out-scales a d6 class at equal level');
        },
      },
      {
        id: 'shield_ac',
        title: 'A shield adds two exactly once - it is never the body armour',
        run(c, { sources }) {
          c.feature('derive', 'ac', 'inventory');
          // The equipment list files Shield under kind:'armor' with ac '+2'.
          // Selecting it as the WORN armour once fed armorAc a base of 2 and
          // produced AC 4 for a hero holding nothing but a shield.
          const shield = { id: 'i-shield', name: 'Shield', kind: 'armor',
            ac: '+2', equipped: true };
          const chainShirt = { id: 'i-cs', name: 'Chain Shirt', kind: 'armor',
            ac: '13 + Dex modifier (max 2)', equipped: true };
          const dex14 = { str: 10, dex: 14, con: 10, int: 10, wis: 10, cha: 10 };

          const both = derive(makeChar({
            abilities: dex14, inventory: [shield, chainShirt] }), sources);
          c.eq(both.ac, 17, 'chain shirt + shield at dex 14 = 13 + 2 + 2');
          c.ok(both.acSource !== 'Shield', 'the armour named is never the shield');

          const only = derive(makeChar({
            abilities: dex14, inventory: [shield] }), sources);
          c.eq(only.ac, 14, 'shield alone = unarmored 10 + dex 2 + shield 2');

          // Order independence: the bug was .find() order-dependent.
          const flipped = derive(makeChar({
            abilities: dex14, inventory: [chainShirt, shield] }), sources);
          c.eq(flipped.ac, both.ac, 'inventory order cannot change the answer');
        },
      },
      {
        id: 'hp_override',
        title: 'A rolled maximum wins, says so, and steps aside cleanly',
        run(c, { sources }) {
          c.feature('derive', 'hp', 'hp-override');
          const base = {
            classes: [{ class: 'fighter', level: 5, subclass: null }],
            abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 10 },
          };
          const d0 = derive(makeChar(base), sources);
          c.eq(d0.hp.max, 34, 'the rules derive 34');
          c.ok(d0.hp.derived, 'and say the number is theirs');

          const d1 = derive(makeChar({ ...base, hp: { override: 60 } }), sources);
          c.eq(d1.hp.max, 60, 'an override of 60 wins');
          c.ok(!d1.hp.derived, 'and is flagged as not derived');

          const d2 = derive(makeChar({ ...base,
            hp: { override: 60, current: 50 } }), sources);
          c.eq(d2.hp.current, 50, 'current rides within the rolled maximum');

          const d3 = derive(makeChar({ ...base, hp: { current: 50 } }), sources);
          c.eq(d3.hp.current, 34, 'cleared, current clamps back to the rules');

          const d4 = derive(makeChar({ ...base, hp: { override: -5 } }), sources);
          c.eq(d4.hp.max, 1, 'a nonsense override still floors at one');
        },
      },
      {
        id: 'multiclass',
        title: 'Multiclassing sums levels without double-counting first-level HP',
        run(c, { sources }) {
          c.feature('derive', 'multiclass');
          const d = derive(makeChar({
            classes: [{ class: 'fighter', level: 3, subclass: null },
              { class: 'wizard', level: 2, subclass: null }],
            abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 10 },
          }), sources);
          c.eq(d.level, 5, 'total level is the sum of class levels');
          c.eq(d.proficiencyBonus, 3, 'proficiency comes from TOTAL level');
          // fighter: 10 + 2x6 = 22, wizard: 2x4 = 8. Max die once only.
          c.eq(d.hp.max, 30, 'only the first class gets its maximum hit die');
        },
      },
      {
        id: 'feat_rules_match_the_book',
        title: 'Every feat has a rule entry, and every class its feat levels',
        why: 'The fighter gets feats at 6 and 14 and the rogue at 10. The '
           + 'feature list only says so in a sentence, and a list of feats '
           + 'with one missing looks exactly like a complete one.',
        run(c, { sources, spells }) {
          c.feature('derive', 'feats');
          c.eq(Object.keys(feats.RULES.feats).sort(), sources.feats.map((f) => f.id).sort(),
            'one entry for each SRD feat, and none for anything else');
          for (const [list, kinds] of Object.entries(feats.RULES.spellLists)) {
            for (const [kind, level] of [['cantrips', 0], ['level1', 1]]) {
              c.eq([...kinds[kind]].sort(), spells.filter((s) => s.level === level
                && s.classes.includes(list)).map((s) => s.name).sort(),
              `${list} ${kind} agree with the spell list`);
            }
          }
          for (const cls of sources.classes) {
            const text = cls.features.find((f) => f.name === 'Ability Score Improvement').text;
            const said = /at \w+ levels ([^.]+)\./.exec(text)[1].match(/\d+/g).map(Number);
            const got = feats.featLevels(cls);
            c.eq(got.filter((x) => !x.boon).map((x) => x.level), [4, ...said],
              `${cls.id}: the level table says what the sentence says`);
            c.eq(got.filter((x) => x.boon).map((x) => x.level), [19], `${cls.id}: a boon at 19`);
          }
          const at = (id) => feats.featLevels(sources.classes.find((x) => x.id === id))
            .map((x) => x.level);
          c.eq([at('fighter'), at('rogue'), at('wizard')], [[4, 6, 8, 12, 14, 16, 19],
            [4, 8, 10, 12, 16, 19], [4, 8, 12, 16, 19]], 'the fighter and the rogue get more');
        },
      },
      {
        id: 'feat_hero_level_1_by_hand',
        title: 'By hand: a level 1 human criminal, Alert and Skilled',
        why: 'Alert gave no initiative and Skilled gave no skills.',
        run(c, { sources }) {
          c.feature('derive', 'feats');
          // Array 15 14 13 12 10 8 in Dex Con Int Wis Cha Str. Criminal lists
          // Dex, Con, Int: +2 Dex, +1 Con. So Dex 17 (+3), Con 15 (+2).
          const ch = makeChar({ species: 'human', background: 'criminal', abilityMethod: 'array',
            classes: [{ class: 'rogue', level: 1, subclass: null }],
            abilities: { str: 8, dex: 15, con: 14, int: 13, wis: 12, cha: 10 },
            skills: ['stealth', 'sleight of hand'],
            choices: { 'background:increase': 'dex+2,con+1', 'feat:background': 'alert',
              'feat:species': 'skilled', 'feat:species:pick-1': 'Perception',
              'feat:species:pick-2': 'Arcana', 'feat:species:pick-3': 'Navigator\'s Tools' } });
          const d = derive(ch, sources);
          c.eq([d.abilities.dex, d.abilities.con, d.abilities.int], [17, 15, 13], 'the scores');
          c.eq(d.hp.max, 10, 'HP: 8 for the die, 2 for Con');
          c.eq(d.initiative, 5, 'initiative: Dex 3 plus proficiency 2, from Alert');
          c.eq(d.ac, 13, 'AC: 10 plus Dex 3');
          c.eq(d.skills.perception.mod, 3, 'Perception: Wis 1 plus 2, from Skilled');
          c.eq(d.passivePerception, 13, 'and the passive score follows');
          c.eq(d.skills.arcana.mod, 3, 'Arcana: Int 1 plus 2');
          c.eq(d.skills.stealth.mod, 5, 'Stealth: Dex 3 plus 2, ticked by hand');
          c.ok(/You chose: Perception, Arcana, Navigator's Tools/
            .test(d.features.find((f) => f.name === 'Skilled').text), 'the tool is written down');
          c.eq(d.choices.filter((x) => !x.value && x.panel === 'feats'), [], 'no feat is left open');
        },
      },
      {
        id: 'feat_hero_level_8_by_hand',
        title: 'By hand: a level 8 fighter who took Grappler and two increases',
        run(c, { sources }) {
          c.feature('derive', 'feats');
          // Str 15 +2 (Soldier) +1 (Grappler) +2 (level 8) = 20, +5.
          // Con 14 +1 (Soldier) +1 (level 6) = 16, +3. Dex 13 +1 = 14, +2.
          const ch = makeChar({ species: 'orc', background: 'soldier', abilityMethod: 'array',
            classes: [{ class: 'fighter', level: 8, subclass: 'champion' }],
            abilities: { str: 15, dex: 13, con: 14, int: 8, wis: 12, cha: 10 },
            skills: ['athletics', 'intimidation'],
            inventory: [{ id: 'l', name: 'Longsword', kind: 'weapon', equipped: true,
              damage: '1d8 Slashing', category: 'Martial Melee Weapons' }],
            choices: { 'background:increase': 'str+2,con+1', 'feat:background': 'savage-attacker',
              'feat:fighter:4': 'grappler', 'feat:fighter:4:increase': 'str+1',
              'feat:fighter:6': 'ability-score-improvement',
              'feat:fighter:6:increase': 'dex+1,con+1',
              'feat:fighter:8': 'ability-score-improvement', 'feat:fighter:8:increase': 'str+2' } });
          const d = derive(ch, sources);
          c.eq([d.abilities.str, d.abilities.dex, d.abilities.con], [20, 14, 16], 'the scores');
          c.eq(d.hp.max, 76, 'HP: 10 + 3, then seven levels of 6 + 3');
          const sword = d.attacks.find((a) => a.name === 'Longsword');
          c.eq([sword.attackBonus, sword.damageBonus], [8, 5], 'Longsword: +5 Str, +3 proficiency');
          c.eq(d.skills.athletics.mod, 8, 'Athletics: the same 5 and 3');
          c.eq(d.saves.con.mod, 6, 'Con save: 3 and 3');
          c.ok(d.advantages.some((a) => /Grappled/.test(a.when)), 'Grappler\'s advantage is listed');
          c.eq(d.choices.filter((x) => !x.value && x.panel === 'feats'), [], 'no feat is left open');
          const at7 = derive({ ...ch, classes: [{ class: 'fighter', level: 7, subclass: 'champion' }] },
            sources);
          c.eq([at7.abilities.str, at7.hp.max], [18, 67], 'a level lower, the level 8 feat waits');
        },
      },
      {
        id: 'feat_heroes_level_20_by_hand',
        title: 'By hand: a level 20 wizard and a level 20 fighter, boons and all',
        why: 'A boon goes past 20 and nothing else does. The two limits meet '
           + 'on the same score at level 19.',
        run(c, { sources }) {
          c.feature('derive', 'feats');
          // Int 15 +2 (Sage) +2 (4) +1 (8) = 20, +1 (boon) = 21, +5.
          // Con 14 +1 (Sage) +1 (8) +2 (12) = 18, +4. Dex 13 +2 (16) = 15, +2.
          const asi = 'ability-score-improvement';
          const wizard = makeChar({ species: 'halfling', background: 'sage', abilityMethod: 'array',
            classes: [{ class: 'wizard', level: 20, subclass: 'evoker' }],
            abilities: { str: 8, dex: 13, con: 14, int: 15, wis: 12, cha: 10 },
            choices: { 'background:increase': 'int+2,con+1', 'feat:background': 'magic-initiate',
              'feat:background:ability': 'wis', 'feat:background:cantrip-1': 'Light',
              'feat:background:cantrip-2': 'Mending', 'feat:background:spell': 'Mage Armor',
              'feat:wizard:4': asi, 'feat:wizard:4:increase': 'int+2',
              'feat:wizard:8': asi, 'feat:wizard:8:increase': 'con+1,int+1',
              'feat:wizard:12': asi, 'feat:wizard:12:increase': 'con+2',
              'feat:wizard:16': asi, 'feat:wizard:16:increase': 'dex+2',
              'feat:wizard:19': 'boon-of-spell-recall', 'feat:wizard:19:increase': 'int+1' } });
          const w = derive(wizard, sources);
          c.eq([w.abilities.int, w.abilities.con, w.abilities.dex], [21, 18, 15], 'the scores');
          c.eq(w.hp.max, 162, 'HP: 6 + 4, then nineteen levels of 4 + 4');
          c.eq([w.spellcasting.saveDc, w.spellcasting.attackBonus], [19, 11],
            'spells: 8 + 6 + 5, and 6 + 5');
          c.eq(w.spellcasting.slots, [4, 3, 3, 3, 3, 2, 2, 1, 1], 'the slots of a level 20 caster');
          c.eq(w.grantedSpells.map((s) => s.name), ['Light', 'Mending', 'Mage Armor'],
            'Magic Initiate brings its three');
          const mi = w.features.find((f) => f.name === 'Magic Initiate');
          c.ok(/use Wisdom: save DC 15, \+7 to hit/.test(mi.text),
            'cast with the ability chosen for the feat, not the class\'s', mi.text.slice(-60));
          const free = w.resources.find((r) => /^Mage Armor/.test(r.name));
          c.eq([free?.max, free?.recharge], [1, 'long'], 'once a day without a slot');

          // Str 15 +2 +2 (4) +1 (6) = 20, +1 (boon) = 21. Con 14 +1 +1 (6)
          // +2 (8) +2 (12) = 20. Dex 13 +2 (14) +1 (16) = 16. Wis 12 +1 (16) = 13.
          const fighter = makeChar({ species: 'orc', background: 'soldier', abilityMethod: 'array',
            classes: [{ class: 'fighter', level: 20, subclass: 'champion' }],
            abilities: { str: 15, dex: 13, con: 14, int: 8, wis: 12, cha: 10 },
            choices: { 'background:increase': 'str+2,con+1', 'feat:background': 'savage-attacker',
              'feat:fighter:4': asi, 'feat:fighter:4:increase': 'str+2',
              'feat:fighter:6': asi, 'feat:fighter:6:increase': 'str+1,con+1',
              'feat:fighter:8': asi, 'feat:fighter:8:increase': 'con+2',
              'feat:fighter:12': asi, 'feat:fighter:12:increase': 'con+2',
              'feat:fighter:14': asi, 'feat:fighter:14:increase': 'dex+2',
              'feat:fighter:16': asi, 'feat:fighter:16:increase': 'dex+1,wis+1',
              'feat:fighter:19': 'boon-of-irresistible-offense', 'feat:fighter:19:increase': 'str+1' } });
          const f = derive(fighter, sources);
          c.eq([f.abilities.str, f.abilities.dex, f.abilities.con, f.abilities.wis],
            [21, 16, 20, 13], 'the scores, through seven feats');
          c.eq(f.hp.max, 224, 'HP: 10 + 5, then nineteen levels of 6 + 5');
          c.eq(f.initiative, 3, 'initiative: Dex alone');
          c.eq(f.attacks[0].attackBonus, 11, 'a punch: 5 and 6');
          c.eq(f.choices.filter((x) => !x.value && x.panel === 'feats'), [], 'nothing left open');

          const greedy = derive({ ...fighter, choices: { ...fighter.choices,
            'feat:fighter:8:increase': 'str+2' } }, sources);
          c.eq(greedy.abilities.str, 21, 'an increase past 20 stops at 20, and the boon still counts');
          c.ok(/already 20/.test(greedy.choices.find((x) => x.key === 'feat:fighter:8:increase').problem),
            'and it says the points were wasted');
          const night = derive({ ...fighter, toggles: { 'night-spirit': 'dark' },
            choices: { ...fighter.choices, 'feat:fighter:19': 'boon-of-the-night-spirit' } }, sources);
          c.eq([night.resistances.length, night.resistances.includes('psychic')], [11, false],
            'the Night Spirit resists all but psychic and radiant, in the dark');
        },
      },
      {
        id: 'level_20_increases_by_hand',
        title: 'By hand: what a barbarian and a monk gain at level 20, once and to 25',
        why: 'Two builders worked on ability increases apart. Counted twice, '
           + 'or past the limit, it moves every number on the sheet.',
        run(c, { sources }) {
          c.feature('derive', 'feats', 'class-features');
          const mods = (d, list) => list.map((a) => d.saves[a].mod);
          // Str 15 +2 (Soldier) = 17, +4 = 21, +5. Con 14 +1 = 15, +4 = 19, +4.
          const barb = (level, more = {}) => derive(makeChar({ species: 'orc', background: 'soldier',
            abilityMethod: 'array', abilities: { str: 15, dex: 13, con: 14, int: 8, wis: 12, cha: 10 },
            classes: [{ class: 'barbarian', level, subclass: 'path-of-the-berserker' }], skills: [],
            ...more, choices: { 'background:increase': 'str+2,con+1', ...more.choices } }), sources);
          const [b19, b20] = [barb(19), barb(20)];
          c.eq([b19.abilities.str, b19.abilities.con], [17, 15], 'barbarian 19: not yet');
          c.eq(b19.hp.max, 176, 'HP at 19: 12 + 2, then eighteen levels of 7 + 2');
          c.eq([b20.abilities.str, b20.abilities.con, b20.abilities.dex], [21, 19, 13], 'barbarian 20: +4 and +4');
          c.eq(b20.hp.max, 225, 'HP at 20: 12 + 4, then nineteen levels of 7 + 4');
          c.eq(b20.ac, 15, 'AC: 10 + 1 + 4');
          c.eq(mods(b20, ['str', 'con', 'dex']), [11, 10, 1], 'saves: 5 + 6, 4 + 6, and 1');

          // Str 17 +2 (4) +1 (8) = 20, +1 (boon) = 21, +4 = 25 exactly.
          const asi = 'ability-score-improvement';
          const top = { 'feat:barbarian:4': asi, 'feat:barbarian:4:increase': 'str+2',
            'feat:barbarian:8': asi, 'feat:barbarian:8:increase': 'str+1,con+1',
            'feat:barbarian:12': asi, 'feat:barbarian:12:increase': 'con+2',
            'feat:barbarian:16': asi, 'feat:barbarian:16:increase': 'con+2',
            'feat:barbarian:19': 'boon-of-irresistible-offense', 'feat:barbarian:19:increase': 'str+1' };
          const full = barb(20, { choices: top });
          c.eq([full.abilities.str, full.abilities.con], [25, 24], 'through every feat: 25, and 20 + 4');
          c.eq([full.hp.max, full.ac, full.saves.str.mod], [285, 18, 13],
            'HP 12 + 7 and nineteen of 7 + 7, AC 10 + 1 + 7, save 7 + 6');
          c.eq(barb(20, { choices: top, abilityBonuses: { str: 3 } }).abilities.str, 25,
            'a tome on top does not lift it past 25');

          // Dex 15 +2 = 17, +4 = 21, +5. Wis 14 +4 = 18, +4. Con 13 +1 = 14, +2.
          const monk = (level) => derive(makeChar({ species: 'orc', background: 'soldier',
            abilityMethod: 'array', abilities: { str: 12, dex: 15, con: 13, int: 10, wis: 14, cha: 8 },
            classes: [{ class: 'monk', level, subclass: 'warrior-of-the-open-hand' }], skills: [],
            choices: { 'background:increase': 'dex+2,con+1' } }), sources);
          const [m19, m20] = [monk(19), monk(20)];
          c.eq([m19.abilities.dex, m19.abilities.wis, m19.ac], [17, 14, 15], 'monk 19: not yet');
          c.eq([m20.abilities.dex, m20.abilities.wis, m20.abilities.con], [21, 18, 14], 'monk 20: +4 and +4');
          c.eq([m20.hp.max, m20.ac, m20.initiative], [143, 19, 5],
            'HP 8 + 2 and nineteen of 5 + 2, AC 10 + 5 + 4, initiative 5');
          c.eq(mods(m20, ['dex', 'wis', 'con', 'str']), [11, 10, 8, 7], 'saves, all proficient');
          c.eq(m20.attacks[0].attackBonus, 11, 'a punch: 5 + 6');
        },
      },
      {
        id: 'typed_scores_are_not_raised_twice',
        title: 'What was typed into the numbers is asked about, warned about, never doubled in silence',
        why: 'A monk of 20 who had typed Dexterity 24 was given four more points '
           + 'on both scores, and nobody had been asked.',
        run(c, { sources }) {
          c.feature('derive', 'feats', 'choices');
          const monk = (dex, wis, more = {}) => derive(makeChar({ species: 'orc', background: 'soldier',
            abilityMethod: 'manual', abilities: { str: 10, dex, con: 14, int: 10, wis, cha: 10 },
            classes: [{ class: 'monk', level: 20, subclass: null }], ...more }), sources);
          const ask = (d) => d.choices.find((x) => x.key === 'capstone:monk');
          const line = (d) => [d.abilities.dex, d.abilities.wis, d.ac, ask(d)?.value];
          const add = 'dex+4,wis+4';
          c.eq(line(monk(24, 20)), [24, 20, 22, null], 'Dex 24, Wis 20: not applied, and the question is open');
          c.eq(line(monk(24, 20, { choices: { 'capstone:monk': feats.IN_SCORES } })),
            [24, 20, 22, feats.IN_SCORES], 'said to be in the scores: settled');
          c.eq(line(monk(24, 20, { choices: { 'capstone:monk': add } })), [25, 24, 24, add], 'said not to be: added, to 25');
          c.eq(line(monk(20, 16)), [24, 20, 22, add], 'nothing over 20: added, and still theirs to change');
          c.eq(line(monk(20, 16, { choices: { 'capstone:monk': feats.IN_SCORES } })), [20, 16, 18, feats.IN_SCORES],
            'and changed');
          c.eq(ask(monk(15, 14, { abilityMethod: 'pointbuy' })), undefined, 'bought scores are not asked about');
          const boon = monk(20, 16, { choices: { 'feat:monk:19': 'boon-of-irresistible-offense',
            'feat:monk:19:increase': 'dex+1' } });
          c.eq(line(boon), [25, 20, 22, add], 'a boon chosen here takes Dexterity to 21, which proves nothing');
          c.eq(derive(makeChar({ abilityMethod: 'manual', abilities: { str: 24, dex: 10, con: 20, int: 8, wis: 8, cha: 8 },
            classes: [{ class: 'barbarian', level: 20, subclass: null }] }), sources).abilities.str, 24, 'a barbarian the same');

          // Soldier, Str +2 and Con +1 typed, who becomes a Criminal.
          const crim = makeChar({ background: 'criminal', abilityMethod: 'array', abilityBonuses: { str: 2, con: 1 },
            abilities: { str: 15, dex: 14, con: 13, int: 8, wis: 10, cha: 12 },
            choices: { 'background:increase': 'dex+2,con+1' } });
          const three = (ch) => { const { str, dex, con } = derive(ch, sources).abilities; return [str, dex, con]; };
          const inc = derive(crim, sources).choices.find((x) => x.key === 'background:increase');
          c.ok(inc.clear && /typed by hand also count: Strength \+2, Constitution \+1/.test(inc.problem),
            'both sets of bonuses: it says so and offers to clear the typed ones', inc.problem);
          c.eq(three({ ...crim, abilityBonuses: {} }), [15, 16, 14], 'cleared: 15, 16, 14');
          c.eq(derive({ ...crim, abilityBonuses: {} }, sources).choices
            .find((x) => x.key === 'background:increase').problem, null, 'and nothing more to say');
          const asi = derive(makeChar({ abilityBonuses: { dex: 1 }, choices: {
            'feat:fighter:4': 'ability-score-improvement', 'feat:fighter:4:increase': 'str+2' } }), sources).choices
            .find((x) => x.key === 'feat:fighter:4:increase');
          c.ok(asi.clear, 'a feat\'s increase says it when the background has not');
        },
      },
      {
        id: 'a_feat_held_twice_counts_once',
        title: 'Two roads to one feat give it once, and say so',
        run(c, { sources }) {
          c.feature('derive', 'feats');
          const d = (more) => derive(makeChar({ species: 'orc', background: 'criminal', ...more }), sources);
          const gift = { 'feat:background': 'alert' };
          const lock = (choices) => d({ classes: [{ class: 'warlock', level: 5, subclass: null }],
            choices: { ...gift, ...choices } });
          const one = 'eldritch-invocation-1';
          // Dex 14: +2, and +3 proficiency at level 5.
          c.eq(lock({}).initiative, 5, 'Alert once');
          const both = lock({ [one]: 'lessons-of-the-first-ones', [`${one}-feat`]: 'alert' });
          c.eq(both.initiative, 5, 'with Lessons as well: still once');
          c.ok(/taken twice/.test(both.choices.find((x) => x.key === `${one}-feat`).problem), 'and Lessons is flagged');
          c.eq(d({ feats: ['alert'], choices: gift }).initiative, 5, 'with an old feat list as well: once');
          c.eq(d({ feats: ['alert', 'alert'] }).initiative, 5, 'listed twice: once');
          const mail = { name: 'Chain Mail', kind: 'armor', ac: '16', equipped: true };
          const twice = d({ inventory: [mail], classes: [{ class: 'fighter', level: 6, subclass: null }],
            choices: { 'feat:fighter:4': 'defense', 'feat:fighter:6': 'defense' } });
          c.eq(twice.ac, 17, 'Defense at 4 and at 6: AC 17');
          c.eq(['feat:fighter:4', 'feat:fighter:6'].map((k) => Boolean(twice.choices.find((x) => x.key === k).problem)),
            [false, true], 'the second one is the one flagged');
          const list = lock({ [one]: 'lessons-of-the-first-ones' }).choices.find((x) => x.key === `${one}-feat`);
          c.eq(list.options.map((o) => o.key), ['magic-initiate', 'savage-attacker', 'skilled'], 'Lessons leaves Alert out');
          const two = lock({ [one]: 'lessons-of-the-first-ones', [`${one}-feat`]: 'magic-initiate',
            'eldritch-invocation-2': 'lessons-of-the-first-ones' });
          c.ok(!two.choices.find((x) => x.key === 'eldritch-invocation-2-feat').options
            .some((o) => o.key === 'magic-initiate'), 'and never offers one it has given');

          const magic = d({ background: 'sage', classes: [{ class: 'warlock', level: 5, subclass: null }],
            choices: { 'feat:background': 'magic-initiate', [one]: 'lessons-of-the-first-ones',
              [`${one}-feat`]: 'magic-initiate', 'feat:warlock:4': 'magic-initiate', 'feat:warlock:4:list': 'list-druid' } });
          c.eq(magic.choices.find((x) => x.key === 'feat:held:magic-initiate:list').options.map((o) => o.label),
            ['Cleric'], 'Magic Initiate from Lessons: not the Sage\'s Wizard, nor the Druid picked at 4');
          const skill = d({ classes: [{ class: 'barbarian', level: 4, subclass: null }], skills: [],
            choices: { 'feat:barbarian:4': 'skilled', 'feat:barbarian:4:pick-1': 'Nature' } })
            .choices.find((x) => x.key === 'primal-knowledge');
          c.ok(skill.options.length === 5 && !skill.options.some((o) => o.key === 'nature'),
            'Primal Knowledge does not offer what Skilled gave');
        },
      },
      {
        id: 'dwarven_toughness',
        title: 'A dwarf has a hit point more for each level, and a typed maximum stays',
        run(c, { sources }) {
          c.feature('derive', 'hp', 'species');
          const d = (classes, more = {}) => derive(makeChar({ species: 'dwarf',
            classes: classes.map(([id, level]) => ({ class: id, level, subclass: null })), ...more }), sources);
          // Con 14. Fighter: 10 + 2, then 6 + 2 a level.
          c.eq([1, 5, 20].map((n) => d([['fighter', n]]).hp.max), [13, 49, 184], 'fighter 1, 5 and 20');
          c.eq(d([['fighter', 5]], { species: 'orc' }).hp.max, 44, 'an orc has five fewer');
          // 12 + 8 + 8, then two wizard levels of 4 + 2, then five.
          c.eq(d([['fighter', 3], ['wizard', 2]]).hp.max, 45, 'every level counts, of either class');
          const typed = d([['fighter', 5]], { hp: { max: 60, current: 60, override: 60 } }).hp;
          c.eq([typed.max, typed.current, typed.derived], [60, 60, false], 'a maximum typed in is left alone');
          const hurt = d([['fighter', 5]], { hp: { max: 44, current: 20 } }).hp;
          c.eq([hurt.max, hurt.current], [49, 20], 'a wound is not healed by it');
        },
      },
      {
        id: 'feat_prerequisites_hold',
        title: 'A feat is offered only to a hero who qualifies',
        run(c, { sources }) {
          c.feature('derive', 'feats');
          const slot = (more, key) => derive(makeChar({ abilityMethod: 'array', ...more }), sources)
            .choices.find((x) => x.key === key);
          const one = (cls, level, subclass = null) => ({ classes: [{ class: cls, level, subclass }] });
          const why = (s, id) => s.blocked.find((b) => b.key === id)?.why;
          const has = (s, id) => s.options.some((o) => o.key === id);

          const weak = slot({ ...one('wizard', 4), abilities: { str: 8, dex: 12, con: 14, int: 15,
            wis: 13, cha: 10 } }, 'feat:wizard:4');
          c.ok(!has(weak, 'grappler') && /13/.test(why(weak, 'grappler')), 'Grappler wants a 13');
          c.eq(why(weak, 'boon-of-fate'), 'needs level 19', 'a boon wants level 19');
          c.eq(why(weak, 'archery'), 'needs the Fighting Style feature', 'a style wants the feature');
          c.ok(has(weak, 'alert'), 'an origin feat is open to anyone');
          const late = slot(one('wizard', 20), 'feat:wizard:4');
          c.ok(!has(late, 'boon-of-fate'), 'reaching 20 does not open boons to the level 4 feat');
          c.ok(has(slot(one('wizard', 19), 'feat:wizard:19'), 'boon-of-spell-recall'), 'a wizard recalls');
          for (const cls of ['fighter', 'warlock']) {
            c.ok(!has(slot(one(cls, 19), `feat:${cls}:19`), 'boon-of-spell-recall'),
              `a ${cls} has no Spellcasting feature`);
          }
          c.ok(has(slot(one('fighter', 4), 'feat:fighter:4'), 'defense'), 'a fighter may take a style');

          // A style from the class, and an origin feat from an invocation.
          const held = ['defense', 'alert'].map((id) => ({ id: `feat:${id}`, origin: 'Class 2',
            level: 2, effects: [] }));
          const other = feats.heroFeats(makeChar(one('fighter', 4)), sources, 4, held)
            .choices.find((x) => x.key === 'feat:fighter:4');
          c.eq([why(other, 'defense'), why(other, 'alert')],
            ['you already have it', 'you already have it'], 'feats from another road count as had');
          c.eq(held.map((f) => f.effects.length), [0, 1], 'and an origin feat from there works too');

          const twice = slot({ ...one('fighter', 6), choices: { 'feat:fighter:4': 'grappler' } },
            'feat:fighter:6');
          c.eq(why(twice, 'grappler'), 'you already have it', 'Grappler once');
          c.ok(has(twice, 'ability-score-improvement'), 'an increase as often as you like');
          c.eq(slot({ choices: { 'feat:species': 'grappler' } }, 'feat:species').value, null,
            'a human\'s extra feat is an origin feat');
          c.eq(slot({ choices: { 'feat:background': 'alert' } }, 'feat:background').value, null,
            'a soldier does not get Alert');
          const lapsed = slot({ ...one('fighter', 4), abilities: { str: 10, dex: 10, con: 10, int: 10,
            wis: 10, cha: 10 }, choices: { 'feat:fighter:4': 'grappler' } }, 'feat:fighter:4');
          c.ok(lapsed.value === 'grappler' && /needs Strength or Dexterity 13/.test(lapsed.problem),
            'a feat they no longer qualify for is flagged, not stripped');
          const multi = derive(makeChar({ classes: [{ class: 'fighter', level: 5, subclass: null },
            { class: 'rogue', level: 4, subclass: null }] }), sources).choices.filter((x) => x.feat);
          c.eq(multi.map((x) => x.key), ['feat:background', 'feat:species', 'feat:fighter:4',
            'feat:rogue:4'], 'each class counts its own levels');
        },
      },
      {
        id: 'old_heroes_are_asked_not_changed',
        title: 'A hero from before feats keeps every number until a choice is made',
        why: 'Months of play are saved on numbers nobody asked to change.',
        run(c, { sources }) {
          c.feature('derive', 'feats', 'choices');
          const numbers = (d) => [d.abilities, d.hp, d.ac, d.initiative, d.skills, d.saves,
            d.resources, d.grantedSpells, d.attacks];
          const bare = { ...sources, feats: [],
            backgrounds: sources.backgrounds.map((b) => ({ ...b, abilityScores: '', feat: '' })) };
          for (const [cls, level] of [['fighter', 14], ['wizard', 9], ['rogue', 20]]) {
            const old = makeChar({ background: 'criminal', abilityBonuses: { dex: 2, con: 1 },
              classes: [{ class: cls, level, subclass: null }] });
            const d = derive(old, sources);
            c.eq(numbers(d), numbers(derive(old, bare)), `${cls} ${level}: not one number moved`);
            c.ok(d.choices.filter((x) => x.feat && !x.value).length > 2, `${cls} ${level}: feats are open`);
          }
          const inc = (more) => derive(makeChar(more), sources).choices
            .find((x) => x.key === 'background:increase');
          const typed = inc({ abilityBonuses: { str: 2, con: 1 } });
          c.eq([typed.value, /typed by hand/.test(typed.options.at(-1).label)], [feats.IN_SCORES, true],
            'the background bonus typed by hand is the choice, already made');
          c.eq(inc({ abilityBonuses: { str: 4 } }).value, null, 'anything else is asked about');
          const settled = makeChar({ abilityBonuses: { str: 4 },
            choices: { 'background:increase': feats.IN_SCORES } });
          c.eq([derive(settled, sources).abilities.str, derive(settled, sources).choices
            .find((x) => x.key === 'background:increase').value], [20, feats.IN_SCORES],
          'and "already in my scores" settles it without adding anything');
          c.ok(!inc({ abilityMethod: 'pointbuy', abilities: { str: 15, dex: 14, con: 13, int: 8,
            wis: 10, cha: 12 } }).options.some((o) => o.key === feats.IN_SCORES),
          'a point-buy hero cannot claim it');
          c.eq(derive(makeChar({ feats: ['alert'] }), sources).initiative, 5,
            'a feat somebody wrote in by hand now does what it says');
        },
      },
      {
        id: 'every_class_to_20_leaves_nothing_unasked',
        title: 'All twelve classes, level by level, every feat question answered',
        run(c, { sources }) {
          c.feature('derive', 'feats', 'levelling');
          for (const cls of sources.classes) {
            let ch = makeChar({ species: 'human', background: 'acolyte', abilityMethod: 'array',
              abilities: { str: 10, dex: 14, con: 12, int: 8, wis: 15, cha: 13 },
              classes: [{ class: cls.id, level: 1, subclass: null }], choices: {} });
            let asked = 0;
            let bad = null;
            for (let level = 1; level <= 20 && !bad; level += 1) {
              ch = { ...ch, classes: [{ class: cls.id, level, subclass: null }] };
              for (let i = 0; i < 60; i += 1) {
                const open = derive(ch, sources).choices.find((x) => x.panel === 'feats' && !x.value);
                if (!open) break;
                if (!open.options.length) { bad = `${level}: ${open.key} offers nothing`; break; }
                asked += open.feat ? 1 : 0;
                ch = { ...ch, choices: { ...ch.choices, [open.key]: open.options.at(-1).key } };
              }
              const d = derive(ch, sources);
              if (d.choices.some((x) => x.panel === 'feats' && (!x.value || x.problem))) {
                bad = `${level}: still open or wrong`;
              }
              if (Object.values(d.abilities).some((v) => v > (level < 19 ? 20 : level < 20 ? 21 : 25))) {
                bad = `${level}: a score past its limit`;
              }
              const broken = checkAll({ character: ch, derived: d }, { cls: cls.id, level });
              if (broken.length) bad = `${level}: ${broken.map((x) => x.id).join(', ')}`;
            }
            c.eq(bad, null, `${cls.id} reaches 20`);
            c.eq(asked, 2 + feats.featLevels(cls).length, `${cls.id}: every feat was asked for`);
          }
        },
      },
      {
        id: 'level_up_says_what_changed',
        title: 'The level-up guide lists what moved and what is left',
        run(c, { sources, spells }) {
          c.feature('derive', 'levelling');
          const at = (cls, level) => derive(makeChar({ species: 'orc', abilities: { str: 10, dex: 10,
            con: 14, int: 16, wis: 10, cha: 10 },
          classes: [{ class: cls, level, subclass: null }] }), sources);
          const wiz = levelup.levelChanges(at('wizard', 4), at('wizard', 5));
          const row = (g, name) => { const r = g.rows.find((x) => x.name === name); return r && [r.from, r.to]; };
          c.eq([wiz.from, wiz.to], [4, 5], 'it names the levels');
          // d6: 6 + 2, then 4 + 2 a level. 26 at 4, 32 at 5.
          c.eq(row(wiz, 'Hit points'), ['26', '32'], 'hit points');
          c.eq(row(wiz, 'Proficiency'), ['+2', '+3'], 'proficiency');
          c.eq(row(wiz, 'Level 3 spell slots'), ['0', '2'], 'third-level slots arrive');
          c.eq(row(wiz, 'Level 2 spell slots'), undefined, 'a pool that did not move is not listed');
          c.eq(row(wiz, 'Spell save DC'), ['13', '14'], 'the save DC');
          c.ok(wiz.features.some((f) => f.name === 'Memorize Spell'), 'the new feature is named',
            wiz.features.map((f) => f.name).join(', '));
          const fig = levelup.levelChanges(at('fighter', 4), at('fighter', 5));
          c.eq(row(fig, 'Attacks each turn'), ['1', '2'], 'a fighter\'s second attack');
          c.eq(row(fig, 'Spell save DC'), undefined, 'and no spell talk for a fighter');

          const compendium = { ...sources, spells };
          const ask = (ch) => levelup.openQuestions(ch, derive(ch, sources), compendium);
          const fresh = makeChar({ species: 'human', background: 'sage', skills: [],
            classes: [{ class: 'wizard', level: 3, subclass: null }] });
          const open = ask(fresh).map((q) => q.key);
          for (const key of ['subclass:0', 'background:increase', 'feat:background', 'feat:species',
            'skills', 'spells']) c.ok(open.includes(key), `it asks about ${key}`, open.join(', '));
          const texts = ask({ ...fresh, skills: ['arcana', 'history', 'insight'] }).map((q) => q.text);
          c.ok(texts.includes('1 more skill') && texts.includes('Skill from Human'),
            'five skills for a human sage wizard: three ticked, one for the class and one for the human to go',
            texts.join(', '));
          const done = makeChar({ species: 'orc', background: 'soldier', abilityMethod: 'array',
            abilityBonuses: { str: 2, con: 1 }, choices: { 'feat:background': 'savage-attacker' },
            skills: ['athletics', 'intimidation', 'perception', 'insight'],
            classes: [{ class: 'fighter', level: 1, subclass: null }] });
          c.eq(ask(done).filter((q) => /^(feat|background|skills|spells|subclass|species)/.test(q.key)),
            [], 'a finished hero is asked nothing');
        },
      },
      {
        id: 'invariants',
        title: 'Derived state holds every invariant across a level sweep',
        run(c, { sources }) {
          c.feature('derive', 'invariants');
          let checked = 0;
          for (const cls of ['fighter', 'wizard', 'rogue', 'cleric', 'barbarian']) {
            for (let level = 1; level <= 20; level += 1) {
              const ch = makeChar({ classes: [{ class: cls, level, subclass: null }] });
              const d = derive(ch, sources);
              const v = checkAll({ character: ch, derived: d }, { cls, level });
              checked += 1;
              if (v.length) {
                c.ok(false, `${cls} L${level} invariants`,
                  v.map((x) => x.id).join(', '));
                return;
              }
            }
          }
          c.ok(checked === 100, `swept ${checked} class/level combinations`);
          c.ok(true, `all ${INVARIANT_IDS.length} invariants held throughout`);
        },
      },
    ],
  },

  /* ---------------- worn items -------------------------------------- */
  {
    id: 'items',
    title: 'Worn items',
    why: 'A cloak that is worn and attuned to has to be in the Armor Class the '
       + 'player reads and in the one the DM reads. One that is only carried must not be.',
    scenarios: [
      {
        id: 'worn_and_attuned_counts',
        title: 'An item counts when it is equipped and, where it asks, attuned to',
        async run(c, { sources }) {
          c.feature('derive', 'ac', 'inventory', 'item-effects');
          const { wornEffects } = await import('../core/items.js');
          const dex14 = { str: 10, dex: 14, con: 10, int: 10, wis: 10, cha: 10 };
          const cloak = (more = {}) => ({ id: 'i-cloak', name: 'Cloak of Protection', kind: 'magic',
            attunement: true, equipped: true, attuned: true, ...more });
          const ring = { id: 'i-ring', name: 'Ring of Protection', kind: 'magic', attunement: true,
            equipped: true, attuned: true };
          const see = (inventory) => derive(makeChar({ abilities: dex14, inventory }), sources);
          const bare = see([]);
          const worn = see([cloak()]);
          c.eq([bare.ac, worn.ac], [12, 13], 'a cloak adds one with no armour on');
          c.eq(worn.saves.wis.mod - bare.saves.wis.mod, 1, 'and one to a save');
          c.eq(see([cloak({ attuned: false })]).ac, 12, 'not attuned: nothing');
          c.eq(see([cloak({ equipped: false })]).ac, 12, 'attuned and in the pack: nothing');
          c.eq(see([cloak(), cloak({ id: 'i-cloak-2' })]).ac, 13, 'two of one named item count once');
          c.eq(see([cloak(), ring]).ac, 14, 'two different items both count');
          c.eq(wornEffects({ inventory: [cloak({ attuned: false }), cloak({ id: 'i-2', equipped: false })] })
            .map((w) => [w.key, w.counted, w.why, w.from.length]), [['cloak-of-protection', false, 'not attuned', 2]],
          'one entry for the name, and why it does not count');
          c.eq(worn.features.filter((f) => f.origin === 'Item').map((f) => f.id), ['item:cloak-of-protection'],
            'it is a feature like any other');
          c.eq(worn.attuned, 1, 'attunement is counted as before');
        },
      },
      {
        id: 'ability_set',
        title: 'An item that sets a score raises a lower one and leaves a higher one',
        run(c, { sources }) {
          c.feature('derive', 'abilities', 'item-effects');
          const thing = (name) => ({ id: `i-${name}`, name, kind: 'magic', attunement: true, equipped: true, attuned: true });
          const see = (str, ...names) => derive(makeChar({
            abilities: { str, dex: 10, con: 14, int: 10, wis: 10, cha: 10 }, inventory: names.map(thing) }), sources);
          const weak = see(10, 'Gauntlets of Ogre Power');
          c.eq([weak.abilities.str, weak.mods.str], [19, 4], 'Strength 10 becomes 19');
          c.eq(weak.saves.str.mod - see(10).saves.str.mod, 4, 'and the Strength save follows');
          c.eq(see(20, 'Gauntlets of Ogre Power').abilities.str, 20, 'a higher score is left alone');
          c.eq(see(10, 'Gauntlets of Ogre Power', 'Belt of Giant Strength (Fire)').abilities.str, 25, 'the higher of two sets');
          c.eq(see(18, 'Ioun Stone (Strength)').abilities.str, 20, 'an increase of 2');
          c.eq(see(19, 'Ioun Stone (Strength)').abilities.str, 20, 'stops at 20');
          c.eq(see(16, 'Ioun Stone (Strength)', 'Gauntlets of Ogre Power').abilities.str, 19, 'the set is read after the increase');
          c.eq(see(10, 'Amulet of Health').hp.max - see(10).hp.max, 10, 'Constitution 19 is in the hit points: +2 a level');
        },
      },
      {
        id: 'ac_bonus_needs_armour_or_not',
        title: 'A bonus to Armor Class counts without armour only when it says so',
        run(c, { sources }) {
          c.feature('derive', 'ac', 'item-effects');
          const dex14 = { str: 10, dex: 14, con: 10, int: 10, wis: 10, cha: 10 };
          const leather = { id: 'i-l', name: 'Leather Armor', kind: 'armor', ac: '11 + Dex modifier', equipped: true,
            category: 'Light Armor' };
          const shield = { id: 'i-s', name: 'Shield', kind: 'armor', ac: '+2', equipped: true };
          const own = (effects) => ({ id: 'i-own', name: 'A thing of the DM\'s', kind: 'magic', equipped: true, effects });
          const bracers = { id: 'i-b', name: 'Bracers of Defense', kind: 'magic', attunement: true, equipped: true, attuned: true };
          const robe = { id: 'i-r', name: 'Robe of the Archmagi', kind: 'magic', attunement: true, equipped: true, attuned: true };
          const ac = (...inventory) => derive(makeChar({ abilities: dex14, inventory }), sources).ac;
          c.eq(ac(own([{ type: 'ac_bonus', value: 2 }])), 12, 'a bonus to armour, and none worn');
          c.eq(ac(leather, own([{ type: 'ac_bonus', value: 2 }])), 15, 'the same with armour on');
          c.eq(ac(own([{ type: 'ac_bonus', value: 2, needsArmor: false }])), 14, 'one that needs no armour');
          c.eq(ac(leather, own([{ type: 'ac_bonus', value: 2, needsArmor: false }])), 15, 'counts in armour too');
          c.eq([ac(bracers), ac(bracers, leather), ac(bracers, shield)], [14, 13, 14], 'bracers: not in armour, not with a shield');
          c.eq([ac(robe), ac(robe, shield), ac(robe, leather)], [17, 19, 13], 'the robe is a base of 15 with no armour');
        },
      },
      {
        id: 'item_rules_match_the_books',
        title: 'Every item with rules is an item of the book, and the DM reads the same numbers',
        async run(c, { sources }) {
          c.feature('inventory', 'item-effects', 'party');
          const { ITEM_RULES, itemKey, countedWords } = await import('../core/items.js');
          const { partyRow } = await import('../modes/dm/party.js');
          const books = await (await import('../core/db.js')).compendium('magic-items');
          const keys = Object.keys(ITEM_RULES.items || {});
          c.eq(keys.length, 60, 'the passive items of the SRD that are built');
          c.eq(keys.filter((k) => !books.some((m) => m.id === k)), [], 'each key is an id in magic-items.json');
          c.eq(books.filter((m) => itemKey(m) !== m.id).map((m) => m.id), [], 'the key of every book item is its id');
          const pack = keys.slice(0, 3).map((k, n) => {
            const m = books.find((x) => x.id === k);
            return { id: `i-${n}`, name: m.name, kind: 'magic', attunement: m.attunement, equipped: true, attuned: true };
          });
          const hero = makeChar({ inventory: [...pack, { ...pack[0], id: 'i-again' }, { ...pack[1], id: 'i-off', attuned: false }] });
          const d = derive(hero, sources);
          const row = partyRow(hero, sources);
          c.eq([row.ac, row.saves], [d.ac, Object.fromEntries(Object.entries(d.saves).map(([a, s]) => [a, s.mod]))],
            'the party table has the sheet\'s numbers');
          c.ok(d.ac > derive(makeChar(), sources).ac, 'and they moved');
          c.eq(countedWords(hero), { 'i-0': 'counted', 'i-1': 'counted', 'i-2': 'counted', 'i-again': 'Counted once',
            'i-off': 'Counted once' }, 'what each pack row says');
          c.eq(countedWords(makeChar({ inventory: [{ ...pack[0], attuned: false }] })), { 'i-0': 'Attune to count it' },
            'and what it says to one who has not attuned');
        },
      },
      {
        id: 'attunement_by_class',
        title: 'Attuning asks who may before it asks how many',
        async run(c, { sources }) {
          c.feature('inventory', 'attunement');
          const { canAttune } = await import('../core/items.js');
          const item = (name) => ({ id: `i-${name}`, name, kind: 'magic', attunement: true });
          const full = ['Cloak of Protection', 'Ring of Protection', 'Amulet of Health']
            .map((n) => ({ ...item(n), equipped: true, attuned: true }));
          const ask = (over, name, note, inventory = []) => {
            const hero = makeChar({ ...over, inventory: [...inventory, item(name)] });
            const said = canAttune(hero, item(name), derive(hero, sources), note);
            return [said.ok, said.reason];
          };
          const paladin = { classes: [{ class: 'paladin', level: 3, subclass: null }] };
          const wizard = { classes: [{ class: 'wizard', level: 3, subclass: null }] };
          c.eq(ask({}, 'Holy Avenger', 'by a Paladin'), [false, 'class'], 'a fighter and a paladin\'s sword');
          c.eq(ask(paladin, 'Holy Avenger', 'by a Paladin'), [true, 'ok'], 'a paladin');
          c.eq(ask({ classes: [{ class: 'fighter', level: 4, subclass: null }, { class: 'paladin', level: 1, subclass: null }] },
            'Holy Avenger', 'by a Paladin'), [true, 'ok'], 'any level in the class');
          c.eq(ask(wizard, 'Staff of Healing', 'by a Bard, Cleric, or Druid'), [false, 'class'], 'a list of three');
          c.eq(ask({}, 'Wand of Web', 'by a Spellcaster'), [false, 'spellcaster'], 'a fighter is no spellcaster');
          c.eq(ask(wizard, 'Wand of Web', 'by a Spellcaster'), [true, 'ok'], 'a wizard is');
          const thrower = 'by a Dwarf or a Creature Attuned to a Belt of Dwarvenkind';
          c.eq(ask({}, 'Dwarven Thrower', thrower), [false, 'species'], 'a human');
          c.eq(ask({ species: 'dwarf' }, 'Dwarven Thrower', thrower), [true, 'ok'], 'a dwarf');
          c.eq(ask({}, 'Dwarven Thrower', thrower, [{ ...item('Belt of Dwarvenkind'), equipped: true, attuned: true }]),
            [true, 'ok'], 'the belt stands in');
          c.eq(ask({}, 'Gauntlets of Ogre Power', '', full), [false, 'limit'], 'three already');
          c.eq(ask({}, 'Holy Avenger', 'by a Paladin', full), [false, 'class'], 'who may is said before how many');
          c.eq(canAttune(makeChar(), { name: 'Rope', attunement: false }, derive(makeChar(), sources), '').reason,
            'no_attunement', 'a thing that asks for none');
          const said = canAttune(makeChar(), item('Staff of Healing'), derive(makeChar(), sources), 'by a Bard, Cleric, or Druid').says;
          c.eq(said, 'Only a Bard, Cleric or Druid can attune to Staff of Healing.', 'the words name who may');
        },
      },
      {
        id: 'rules_on_a_dms_own_item',
        title: 'A rule is kept on a DM\'s own item only when it is one an item may have',
        async run(c) {
          c.feature('homebrew', 'item-effects');
          const { ITEM_RULE_KINDS, setItemRules } = await import('../core/items.js');
          const record = { id: 'custom-sash', name: 'Moonlit Sash', custom: true, effects: [{ type: 'save_bonus', value: 1 }] };
          const keep = (effects) => setItemRules(record, effects);
          const good = [{ type: 'ac_bonus', value: 1, needsArmor: false }, { type: 'ability_set', ability: 'dex', value: 18 }];
          c.eq(keep(good).record.effects, good, 'good rules are kept');
          c.eq(keep(good).problems, [], 'with nothing to say');
          c.ok(keep(good).record !== record && record.effects.length === 1, 'the record handed in is not changed');
          for (const [bad, why] of [
            [{ type: 'ac_bonus', value: 0 }, 'a bonus of 0'], [{ type: 'save_bonus', value: 6 }, 'a bonus of 6'],
            [{ type: 'save_bonus', value: 2.5 }, 'half a point'], [{ type: 'save_bonus', value: '2' }, 'text for a number'],
            [{ type: 'ability_set', ability: 'luck', value: 18 }, 'an ability that is not one'],
            [{ type: 'ability_set', ability: 'str', value: 31 }, 'a score of 31'],
            [{ type: 'resource', name: 'Sparks', max: 3 }, 'a kind no item may have'],
          ]) {
            const got = keep([good[0], bad]);
            c.ok(got.record === record && got.problems.length > 0, `${why}: nothing is kept, and it says why`, got.problems.join('; '));
          }
          c.eq(['ac_bonus', 'save_bonus', 'ability_set'].filter((k) => !ITEM_RULE_KINDS.includes(k)), [], 'the three are offered');
          c.eq(keep([]).record.effects, [], 'an empty list takes the rules away');
        },
      },
    ],
  },

  /* ---------------- persistence ------------------------------------ */
  {
    id: 'persistence',
    title: 'Storage round-trip',
    why: 'A character that does not survive a save/load cycle byte-for-byte is '
       + 'a character that will quietly lose someone\'s work.',
    scenarios: [
      {
        id: 'roundtrip',
        title: 'Every record kind round-trips unchanged',
        async run(c, { db, KINDS }) {
          c.feature('storage');
          for (const kind of KINDS) {
            const rec = { id: `gym-${kind}`, name: `Gym ${kind}`,
              nested: { list: [1, 2, { deep: true }], when: '2026-01-01' } };
            await db.put(kind, rec);
            const back = await db.get(kind, rec.id);
            c.same(back, rec, `${kind} round-trips unchanged`);
          }
        },
      },
      {
        id: 'character_roundtrip',
        title: 'A played character survives save/load with its play state',
        async run(c, { db, sources }) {
          c.feature('storage', 'play-state');
          const ch = makeChar({ id: 'gym-played' });
          const d0 = derive(ch, sources);
          // Simulate real play state rather than a pristine character.
          ch.hp = { ...d0.hp, current: d0.hp.max - 9 };
          ch.conditions = ['poisoned'];
          ch.exhaustion = 2;
          ch.resourceState = { 'Second Wind': 1 };
          await db.put('characters', ch);
          const back = await db.get('characters', ch.id);
          c.same(back, ch, 'character round-trips with damage and conditions');
          const d1 = derive(back, sources);
          c.eq(d1.hp.current, d0.hp.max - 9, 'damage survives the round trip');
          c.eq(d1.exhaustion, 2, 'exhaustion survives the round trip');
          c.ok(d1.conditions.includes('poisoned'), 'conditions survive');
        },
      },
      {
        id: 'two_hands_on_one_record_add_up',
        title: 'A save that lost the race is worked out again, not written over',
        why: 'The DM hits for 10 and the player taps 7 in the same moment. '
           + 'Both started from 76, and the second save undid the first.',
        async run(c, { db }) {
          c.feature('storage', 'conflict');
          const { MemoryAdapter, changeRecord } = await import('../core/db.js');
          const real = MemoryAdapter.prototype.put;
          const hero = { id: 'gym-race', hp: 76 };
          const hit = (n) => (h) => ({ ...h, hp: h.hp - n });
          let calls = 0;
          const answer = (err) => { MemoryAdapter.prototype.put = async function put(kind, rec) {
            calls += 1;
            if (calls === 1) throw await err(this, rec);
            return real.call(this, kind, rec);
          }; };
          const taken = Object.assign(new Error('taken'), { status: 409 });
          try {
            answer(async () => Object.assign(taken, { stored: { id: 'gym-race', hp: 66 } }));
            c.eq((await changeRecord('characters', hero, hit(7))).hp, 59, '76 less 10 less 7');
            c.eq([calls, hero.hp], [2, 76], 'asked twice, and the caller\'s copy is untouched');

            calls = 0;   // the save lands and only the reply is lost
            answer(async (store, rec) => { await real.call(store, 'characters', rec);
              return new TypeError('Failed to fetch'); });
            c.eq((await changeRecord('characters', { ...hero }, hit(7))).hp, 69, 'a lost reply is looked up');
            c.eq(calls, 1, 'and not sent again, which would hit twice');

            calls = 0;
            answer(async () => Object.assign(new Error('no'), { refused: true, status: 403 }));
            let said = null;
            await changeRecord('characters', hero, hit(7)).catch((e) => { said = e; });
            c.eq([said?.refused, calls], [true, 1], 'a refusal is final');

            // Edits made without waiting, all handed the same first copy.
            MemoryAdapter.prototype.put = async function put(kind, rec) {
              await new Promise((r) => { setTimeout(r, 5); });
              if (rec.level > 1) throw Object.assign(new Error('no'), { refused: true, status: 403 });
              return real.call(this, kind, structuredClone(rec));
            };
            const first = { id: 'gym-race', hp: 76, items: [] };
            const quick = (fn) => changeRecord('characters', first, fn);
            const pack = (x) => (h) => ({ ...h, items: [...h.items, x] });
            const done = await Promise.allSettled([quick((h) => ({ ...h, name: 'Kim' })),
              quick(pack('rope')), quick((h) => ({ ...h, level: 9 })), quick(pack('lamp')), quick(hit(7))]);
            const { name, items, level, hp } = await db.get('characters', 'gym-race');
            c.eq([name, hp], ['Kim', 69], 'two fields changed at once are both kept');
            c.eq(items, ['rope', 'lamp'], 'and two additions to one list');
            c.eq([done.map((d) => d.status === 'fulfilled'), level], [[true, true, false, true, true], undefined],
              'a refused one in the middle leaves nothing and stops nobody');
          } finally {
            MemoryAdapter.prototype.put = real;
            await db.del('characters', 'gym-race');
          }
        },
      },
      {
        id: 'a_file_is_checked_before_it_is_a_hero',
        title: 'Only a whole Toon Anvil hero is imported',
        why: 'Any JSON was accepted: another app\'s file became a blank hero '
           + 'under the word "Imported", and so did a sandbox download.',
        async run(c, { sources }) {
          c.feature('storage', 'import');
          const { readFile, heroProblems } = await import('../core/transfer.js');
          const ids = sources.classes.map((x) => x.id);
          const read = (v) => readFile(typeof v === 'string' ? v : JSON.stringify(v), ids);
          const hero = makeChar({ id: 'gym-file' });
          c.eq(heroProblems(hero, ids), [], 'a hero of ours is fine');
          c.eq(read(hero).heroes[0].id, 'gym-file', 'and keeps its id');
          c.eq(read({ ...hero, id: '../../x' }).heroes[0].id.startsWith('ch-'), true,
            'an id that is not a name gets a new one');
          c.eq(read({ ...hero, inventory: undefined }).heroes[0].inventory, [],
            'what an old file left out is filled in');
          const refused = {
            'cut short': JSON.stringify(hero).slice(0, -9),
            'a list': [hero], nothing: null, 'a number': 7,
            'another app': { format: 'borealis-character', build: { name: 'X' } },
            'no class': { ...hero, classes: [] },
            'an unknown class': { ...hero, classes: [{ class: 'jester', level: 3 }] },
            'level 21': { ...hero, classes: [{ class: 'fighter', level: 21 }] },
            'levels past 20': { ...hero, classes: [{ class: 'fighter', level: 15 }, { class: 'wizard', level: 6 }] },
            'a missing score': { ...hero, abilities: { str: 10 } },
            'a text score': { ...hero, abilities: { ...hero.abilities, str: '18' } },
            'a broken pack': { ...hero, inventory: [null] },
            'text for hit points': { ...hero, hp: { current: 'lots', max: 10 } },
            'spells that are not a list': { ...hero, spells: { prepared: 'all' } },
            'a newer backup': { format: 'toon-anvil-backup', version: 99, records: {} },
            'half a backup': { format: 'toon-anvil-backup', version: 1, records: { characters: [hero, null] } },
            'a backup with a bad hero': { format: 'toon-anvil-backup', version: 1, records: { characters: [{ ...hero, classes: 4 }] } },
          };
          for (const [what, file] of Object.entries(refused)) {
            c.ok(read(file).error && !read(file).heroes, `${what} is refused, with a reason`);
          }
          c.ok(/Borealis/.test(read(refused['another app']).error), 'and it says whose file it is');
          c.eq(read({ kind: 'toon-anvil-sandbox', characters: [hero] }).heroes.length, 1,
            'a sandbox download gives its heroes back');
        },
      },
      {
        id: 'a_backup_brings_everything_back',
        title: 'A backup restores whole, and never over something without a yes',
        async run(c) {
          c.feature('storage', 'backup');
          const { MemoryAdapter } = await import('../core/db.js');
          const { BACKUP_KINDS, makeBackup, planRestore, readFile, restore, clashFor, asCopy } = await import('../core/transfer.js');
          const a = new MemoryAdapter();
          for (const kind of BACKUP_KINDS) await a.put(kind, { ...makeChar({ id: `x-${kind}` }), kind });
          await a.put('campaigns', { id: 'mine', name: 'Mine', active: true });
          // Two nights whose first event is e1: ids start again with the page.
          await a.appendEvents([{ id: 'e1', type: 'roll', ts: '2026-01-01T20:00:00Z' },
            { id: 'e1', type: 'roll', ts: '2026-01-08T20:00:00Z' }]);
          const file = readFile(JSON.stringify(await makeBackup(a)));
          c.ok(!file.error, 'our own backup reads', file.error);
          const b = new MemoryAdapter();
          await restore(b, await planRestore(b, file));
          const bare = async (s) => JSON.stringify([...await Promise.all(BACKUP_KINDS.map((k) => s.list(k))), s.events])
            .replace(/"updatedAt":"[^"]*"/g, '');
          c.eq(await bare(b), await bare(a), 'an empty machine ends up the same');
          const again = await planRestore(b, file);
          c.eq([again.add.length, again.differ.length], [0, 0], 'a second time there is nothing to add');
          c.eq((await restore(b, again)).events, 0, 'and the Story is not doubled');

          const d = new MemoryAdapter();
          await d.put('characters', makeChar({ id: 'x-characters', name: 'Newer' }));
          await d.put('campaigns', { id: 'other', name: 'Tonight', active: true });
          await d.appendEvents([{ id: 'e1', type: 'roll', ts: '2026-02-01T20:00:00Z' }]);
          const plan = await planRestore(d, file);
          c.eq(plan.differ.map(([, r]) => r.id), ['x-characters'], 'the one that differs is named');
          await restore(d, plan);
          c.eq((await d.get('characters', 'x-characters')).name, 'Newer', 'and left alone');
          c.eq((await d.list('campaigns')).filter((r) => r.active).map((r) => r.id), ['other'],
            'the campaign being played is still the one being played');
          c.eq(d.events.map((e) => e.ts.slice(5, 10)), ['01-01', '01-08', '02-01'], 'the past goes before the present');
          await restore(d, plan, { replace: true });
          c.ok((await d.get('characters', 'x-characters')).name !== 'Newer', 'a yes replaces it');

          const old = makeChar({ id: 'x-characters', name: 'Newer', classes: [{ class: 'fighter', level: 1 }] });
          c.ok((await clashFor(d, old)).same === false, 'one hero that differs is noticed');
          c.eq(await clashFor(d, makeChar({ id: 'gym-new' })), null, 'a new one is not');
          c.ok(asCopy(old).id !== old.id, 'keeping both gives the copy its own id');
          // 3.0.1 reads version 1, and would drop pages without a word.
          const bareOne = new MemoryAdapter();
          c.eq((await makeBackup(bareOne)).version, 1, 'a backup with no pages still opens in an older app');
          await bareOne.put('pages', { id: 'pg-1', name: 'The Weir', parts: [] });
          c.eq((await makeBackup(bareOne)).version, 2, 'and one with pages is refused there, in words');
          await bareOne.put('custom-items', { id: 'lamp', name: 'Lamp of Ebb', dmOnly: true });
          const third = await makeBackup(bareOne);
          c.eq([third.version, readFile(JSON.stringify(third)).records?.['custom-items']?.length], [3, 1], 'what 3.6.1 would show to the players it refuses, and this app reads');
          const older = readFile(JSON.stringify({ format: 'toon-anvil-backup', version: 1,
            records: { campaigns: [{ id: 'c', lore: [{ title: 'A' }] }] }, events: [] }));
          c.eq([older.error, older.records?.campaigns?.length], [undefined, 1], 'a backup from before pages still reads');
          const broken = { list: async () => [{ id: 'kim', _error: 'unreadable' }], queryEvents: async () => [] };
          const said = await makeBackup(broken).then(() => '', (e) => e.message);
          c.ok(/kim/.test(said), 'a record that cannot be read stops the backup and is named');
        },
      },
      {
        id: 'a_daily_copy_says_what_it_replaces',
        title: 'Daily copies: the damaged first, and a question that names what goes',
        async run(c) {
          c.feature('storage', 'backup');
          const { copiesInOrder, restoreQuestion } = await import('../core/transfer.js');
          const row = (name, now, kind = 'characters') => ({ kind, id: name, name, now, updatedAt: 'T1', days: [] });
          c.eq(copiesInOrder([row('Ash', 'saved'), row('Ren', 'gone'), row('Vale', 'damaged', 'campaigns'),
            row('Kim', 'damaged')]).map((r) => r.name), ['Kim', 'Vale', 'Ren', 'Ash'], 'the order of need');
          const saved = restoreQuestion(row('Kim', 'saved'), 'Monday', (t) => `at ${t}`);
          c.ok(/Replace Kim \(hero\)/.test(saved) && /at T1/.test(saved), 'what is there now, and since when', saved);
          c.ok(/undone/.test(saved) && /a copy of its own/.test(saved), 'what is lost, and how to get it back');
          c.ok(/damaged file is kept/.test(restoreQuestion(row('Kim', 'damaged'), 'Monday')), 'a damaged one');
          c.ok(/nothing is replaced/.test(restoreQuestion(row('Kim', 'gone'), 'Monday')), 'a deleted one');
        },
      },
      {
        id: 'list_and_delete',
        title: 'Listing and deletion behave',
        async run(c, { db }) {
          c.feature('storage');
          await db.put('characters', makeChar({ id: 'gym-a', name: 'A' }));
          await db.put('characters', makeChar({ id: 'gym-b', name: 'B' }));
          const list = await db.list('characters');
          const ids = list.map((r) => r.id);
          c.ok(ids.includes('gym-a') && ids.includes('gym-b'), 'list returns saved records');
          await db.del('characters', 'gym-a');
          const after = (await db.list('characters')).map((r) => r.id);
          c.ok(!after.includes('gym-a'), 'deleted record is gone');
          c.ok(after.includes('gym-b'), 'deletion does not take neighbours with it');
        },
      },
    ],
  },

  /* ---------------- play loop -------------------------------------- */
  {
    id: 'play',
    title: 'Play loop',
    why: 'Damage, healing, rests and resource spending are the moment-to-moment '
       + 'app. They are also where state corruption shows up first.',
    scenarios: [
      {
        id: 'damage_kind_only_where_it_matters',
        title: 'The damage type is asked for only when the answer changes',
        why: 'SHEET-2: a player\'s own sheet never passed a type or a '
           + 'resistance, so the fire-resistant dwarf took all of it.',
        async run(c, { ribbon, engine }) {
          c.feature('play', 'resistance');
          c.eq(ribbon.damageKind({ resistances: [], immunities: [] }, 'k'), null,
            'nobody else is asked');
          const pick = ribbon.damageKind(
            { resistances: ['fire', 'poison'], immunities: ['poison'] }, 'k');
          c.eq([...pick.options].map((o) => o.value), ['', 'fire', 'poison'],
            'their own types, once each, untyped first');
          c.ok(/half/.test(pick.options[1].textContent)
            && /none/.test(pick.options[2].textContent), 'saying what each does');
          const hit = (type) => engine.applyDamage({ hp: { current: 20 }, hpMax: 20 }, -9,
            { damageType: type, resistances: ['fire'], immunities: ['poison'] }).hp;
          c.eq([hit(null), hit('fire'), hit('poison')], [11, 16, 20],
            'untyped, resisted and immune');
        },
      },
      {
        id: 'a_choice_brings_what_it_says',
        title: 'Which dragon, which legacy, which land: each brings its own',
        why: 'The traits that depend on a choice stayed prose because the '
           + 'app had nowhere to write the choice down.',
        async run(c, { sources }) {
          c.feature('derive', 'choices');
          const overlay = sources.srdEffects;
          const spells = new Set((sources.spells || []).map((s) => s.name));
          const named = [];
          const walk = (v) => {
            if (!v || typeof v !== 'object') return;
            if (v.type === 'always_prepared_spells') named.push(...Object.values(v.byLevel).flat());
            Object.values(v).forEach(walk);
          };
          walk(overlay);
          if (spells.size) c.eq(named.filter((n) => !spells.has(n)), [], 'every spell named exists');
          for (const [id, traits] of Object.entries(overlay.species)) {
            const real = sources.species.find((s) => s.id === id).traits.map((t) => t.name);
            c.eq(Object.keys(traits).filter((t) => !real.includes(t)), [], `${id}: real traits`);
          }
          const d = (more) => derive(makeChar(more), sources);
          const blank = d({ species: 'dragonborn' });
          c.eq([blank.resistances, blank.choices[0].value], [[], null], 'unmade is unmade');
          c.eq(d({ species: 'dragonborn', choices: { 'draconic-ancestry': 'silver' } }).resistances,
            ['cold'], 'a silver dragonborn');
          c.eq(d({ species: 'dragonborn', choices: { 'draconic-ancestry': 'plaid' } })
            .choices[0].value, null, 'a dragon that does not exist is no choice');
          c.eq(d({ species: 'dwarf', choices: { 'draconic-ancestry': 'red' } }).resistances,
            ['poison'], 'a choice left over from another species does nothing');
          const imp = d({ species: 'tiefling', choices: { 'fiendish-legacy': 'infernal' },
            classes: [{ class: 'fighter', level: 3 }] });
          c.eq(imp.grantedSpells.map((s) => s.name), ['Fire Bolt', 'Hellish Rebuke'],
            'spells arrive by level, even for a fighter');
          c.eq(d({ species: 'elf', choices: { 'elven-lineage': 'wood-elf' } }).speeds.walk, 35,
            'a wood elf is quick');
          const druid = (land, level, extra = []) => d({ species: 'human',
            toggles: land ? { land } : {},
            classes: [{ class: 'druid', level, subclass: 'circle-of-the-land' }, ...extra] });
          c.eq([druid(null, 10).resistances, druid('polar', 10).resistances,
            druid('arid', 10).resistances], [[], ['cold'], ['fire']], 'the land they slept in');
          c.eq(druid('arid', 3, [{ class: 'fighter', level: 6 }]).grantedSpells
            .filter((s) => s.from !== 'Druidic').length, 3,
            'circle spells follow the druid level, not the total');
        },
      },
      {
        id: 'every_choice_is_asked_for',
        title: 'Twelve classes, twenty levels: every pick is asked for, and can be made',
        why: 'Fighting styles, masteries, expertise, invocations and metamagic '
           + 'were prose: a hero could reach level 20 and never be asked.',
        run(c, { sources }) {
          c.feature('derive', 'choices');
          const hero = (cls, level, more = {}) => makeChar({ species: 'human',
            classes: [{ class: cls, level,
              subclass: sources.classes.find((x) => x.id === cls).subclasses[0].id }],
            skills: ['arcana', 'athletics', 'history', 'perception', 'stealth', 'persuasion'],
            ...more });
          const asked = (cls, level, group) => derive(hero(cls, level), sources).choices
            .filter((x) => x.group === group).length;
          // How many, against the class's own printed table.
          const column = (cls, name) => {
            const prog = sources.classes.find((x) => x.id === cls).progression;
            return prog.slice(1).filter((r) => r[0]).map((r) => Number(r[prog[0].indexOf(name)]));
          };
          const twenty = Array.from({ length: 20 }, (_, i) => i + 1);
          for (const cls of ['barbarian', 'fighter']) {
            c.eq(twenty.map((n) => asked(cls, n, `weapon-mastery-${cls}`)),
              column(cls, 'Weapon Mastery'), `${cls}: masteries as printed`);
          }
          c.eq(twenty.map((n) => asked('warlock', n, 'eldritch-invocation')),
            column('warlock', 'Eldritch Invocations'), 'warlock: invocations as printed');
          c.eq([1, 2, 9, 10, 16, 17].map((n) => asked('sorcerer', n, 'metamagic')),
            [0, 2, 2, 4, 4, 6], 'sorcerer: metamagic');
          c.eq([1, 5, 6].map((n) => asked('rogue', n, 'expertise-rogue')), [2, 2, 4], 'rogue: expertise');
          c.eq([1, 2, 8, 9].map((n) => asked('bard', n, 'expertise-bard')), [0, 2, 2, 4], 'bard: expertise');
          const kinds = (cls) => [...new Set(derive(hero(cls, 20), sources).choices
            .filter((x) => x.panel !== 'feats').map((x) => x.group))].sort();
          // makeChar's hero is a soldier, who picks a gaming set.
          const set = 'tool-background-soldier';
          const human = 'species:skillful';
          c.eq(kinds('cleric'), ['blessed-strikes', 'divine-order', human, set], 'cleric');
          c.eq(kinds('druid'), ['elemental-fury', 'primal-order', human, set], 'druid');
          c.eq(kinds('ranger'), ['defensive-tactics', 'expertise-ranger', 'expertise-ranger-deft',
            'fighting-style-ranger', 'hunters-prey', 'language-ranger', human, set, 'weapon-mastery-ranger'], 'ranger');
          c.eq(kinds('wizard'), ['expertise-wizard', 'signature-spell-1', 'signature-spell-2', human,
            'spell-mastery-1', 'spell-mastery-2', set], 'wizard');

          // Grow each class a level at a time, answering everything. A pick
          // made early must still stand at 20, and no key may come up twice.
          for (const cls of sources.classes.map((x) => x.id)) {
            const kept = {};
            const wrong = [];
            let ch = hero(cls, 1);
            for (const level of twenty) {
              ch = { ...ch, classes: [{ ...ch.classes[0], level }] };
              for (let left = 200; left; left -= 1) {
                const open = derive(ch, sources).choices.find((x) => !x.value);
                if (!open) break;
                if (!open.options.length) { wrong.push(`${open.key} L${level}: nothing to pick`); break; }
                const v = open.options[level % open.options.length].key;
                ch = setChoice(structuredClone(ch), open, v);
                kept[open.key] = v;
              }
              const d = derive(ch, sources);
              const keys = d.choices.map((x) => x.key);
              if (new Set(keys).size !== keys.length) wrong.push(`L${level}: a key twice`);
              if (d.choices.some((x) => !x.value)) wrong.push(`L${level}: still open`);
              if (d.choices.some((x) => !x.assumed && kept[x.key] !== x.value)) wrong.push(`L${level}: a pick moved`);
              if (checkAll({ character: ch, derived: d }, {}).length) wrong.push(`L${level}: invariant`);
            }
            c.eq(wrong, [], `${cls}: ${Object.keys(kept).length} picks, all made and all kept`);
          }
        },
      },
      {
        id: 'tools_and_who_taught_them',
        title: 'By hand: which tools a hero is proficient with, from whom, and which are picked',
        why: "A rogue was never told of Thieves' Tools, and a bard never asked for instruments.",
        run(c, { sources }) {
          c.feature('derive', 'choices', 'feats');
          const d = (classes, background, more = {}, src = sources) => derive(makeChar({ species: 'orc', background,
            classes: classes.map((x) => ({ class: x, level: 1, subclass: null })), ...more }), src);
          const held = (x) => x.tools.map((t) => `${t.name}: ${t.from.join(' and ')}`);
          const asks = (x) => x.choices.filter((q) => q.tool);
          const set = { 'tool-background-soldier': 'dragonchess' };

          c.eq(held(d(['rogue'], 'criminal')), ["Thieves' Tools: Rogue and Background (Criminal)"], 'one tool, both sources');
          c.eq(held(d(['druid'], 'sage')), ['Herbalism Kit: Druid', "Calligrapher's Supplies: Background (Sage)"], 'two tools');
          c.eq([held(d(['fighter', 'druid'], null)), held(d(['druid', 'fighter'], null))], [[], ['Herbalism Kit: Druid']],
            'the first class teaches all its tools');
          c.eq([held(d(['fighter', 'rogue'], null)), asks(d(['fighter', 'bard'], null)).map((q) => [q.key, q.options.length])],
            [["Thieves' Tools: Rogue"], [['tool-bard', 10]]], 'and a second one the few the rules name');
          c.eq([held(d(['fighter'], 'soldier')), held(d(['fighter'], 'soldier', { choices: set }))],
            [[], ['Dragonchess: Background (Soldier)']], 'a gaming set waits for its pick');

          const bard = d(['bard'], 'soldier', { choices: { 'tool-bard-2': 'lute', 'tool-bard-3': 'thieves-tools' } });
          c.eq(asks(bard).map((q) => [q.key, q.value, q.options.length]), [['tool-bard-1', null, 9], ['tool-bard-2', 'lute', 10],
            ['tool-bard-3', null, 9], ['tool-background-soldier', null, 4]], 'three instruments, none twice, and no lockpicks');
          const [monk] = asks(d(['monk'], 'acolyte'));
          c.eq([monk.name, monk.options.length], ["Artisan's tools or musical instrument", 26],
            "17 tools and 10 instruments, less the acolyte's own");
          c.ok(['navigator-s-tools', 'thieves-tools', 'disguise-kit'].every((k) => !monk.options.some((o) => o.key === k)),
            'and nothing that is no craft');
          const twice = asks(d(['monk'], 'acolyte', { choices: { 'tool-monk': 'calligrapher-s-supplies' } }))[0];
          c.ok(/taken twice/.test(twice.problem), 'an answer given twice is kept and said');

          const skilled = d(['rogue'], null, { species: 'human', choices: { 'feat:species': 'skilled',
            'feat:species:pick-1': "Thieves' Tools" } });
          c.eq(held(skilled), ["Thieves' Tools: Skilled and Rogue"], 'the Skilled feat is a source too');
          c.ok(!skilled.choices.find((q) => q.key === 'feat:species:pick-2').options.some((o) => o.key === "Thieves' Tools"),
            'and does not offer what they have');

          const brew = { id: 'fence', kind: 'subclass', class: 'rogue', name: 'Fence', features: [
            { name: 'Forger', level: 1, text: '', effects: [{ type: 'proficiency', kind: 'skill', values: ['Deception', 'Forgery Kit'] }] },
            { name: 'Odd Jobs', level: 1, text: '', effects: [{ type: 'proficiency', kind: 'tool', values: [], choose: 2 }] }] };
          const fence = derive(makeChar({ species: 'orc', background: null, classes: [{ class: 'rogue', level: 3, subclass: 'fence' }],
            choices: { 'tool-odd-jobs-1': 'lute' } }), { ...sources, homebrew: [brew] });
          c.eq(held(fence), ['Forgery Kit: Forger', "Thieves' Tools: Rogue", 'Lute: Odd Jobs'], 'and so is homebrew');
          c.eq(asks(fence).length, 2, 'which asks for the two it does not name');
          c.eq(d(['bard'], null).features.filter((f) => /tool/i.test(f.id)), [], 'no feature appears that the class does not have');
        },
      },
      {
        id: 'every_weapon_word_has_its_rule',
        title: 'Each mastery and property of each weapon is explained, and only that',
        why: 'The words were on every phone and on no screen. The text of Vex had the whole weapon table behind it.',
        async run(c, { sources }) {
          c.feature('derive');
          const { weaponWords } = await import('../modes/sheet/words.js');
          const words = (item) => weaponWords(item, sources.equipment);
          const all = sources.equipment.weapons.flatMap((w) => words(w).map((x) => ({ ...x, of: w.name })));
          c.eq(all.filter((x) => !x.texts.length).map((x) => `${x.of}: ${x.label}`), [], 'a rule for every word');
          c.eq(all.filter((x) => x.mastery).length, sources.equipment.weapons.length, 'a mastery for every weapon');
          c.eq(all.filter((x) => x.texts.some((t) => /\*\*|Weight|\bGP\b/.test(t))).map((x) => x.label), [], 'and no table in it');
          const bow = words(sources.equipment.weapons.find((w) => w.name === 'Longbow'));
          c.eq(bow.map((x) => [x.label, x.texts.length]), [['Slow', 1], ['Ammunition (Range 150/600; Arrow)', 2], ['Heavy', 1], ['Two-Handed', 1]],
            'a comma in brackets parts nothing, and a range is explained too');
          c.eq(words({ mastery: 'Shatter', properties: 'Humming, Light' }).map((x) => [x.label, x.texts.length]),
            [['Shatter', 0], ['Humming', 0], ['Light', 1]], 'an unknown word is only a word');
          c.eq([words({ properties: '--' }), words({})], [[], []], 'and none is none');
        },
      },
      {
        id: 'no_question_without_an_answer',
        title: 'Nothing is asked that cannot be answered, or that was answered elsewhere',
        why: 'With all three damage cantrips taken, Agonizing Blast could be '
           + 'picked a fourth time and then asked for a cantrip that is not there.',
        run(c, { sources }) {
          c.feature('derive', 'choices', 'feats');
          const d = (cls, level, more = {}) => derive(makeChar({ species: 'orc',
            classes: [{ class: cls, level, subclass: null }], ...more }), sources);
          const inv = (n) => `eldritch-invocation-${n}`;
          const lock = (picks) => d('warlock', 20, { choices: Object.fromEntries(picks) }).choices;
          const blasts = ['chill-touch', 'eldritch-blast', 'poison-spray']
            .flatMap((k, i) => [[inv(i + 1), 'agonizing-blast'], [`${inv(i + 1)}-cantrip`, k]]);
          const offers = (list, key, v) => list.find((x) => x.key === key).options.some((o) => o.key === v);
          c.ok(offers(lock(blasts.slice(0, 4)), inv(3), 'agonizing-blast'), 'two taken: a third is offered');
          const three = lock(blasts);
          c.eq([offers(three, inv(4), 'agonizing-blast'), offers(three, inv(4), 'repelling-blast')],
            [false, true], 'three taken: no fourth, while another blast is still open');
          c.eq(three.find((x) => x.key === inv(2)).value, 'agonizing-blast', 'and the three stand');
          c.ok(!offers(lock([...blasts.slice(0, 4), [inv(3), 'agonizing-blast']]), inv(4), 'agonizing-blast'),
            'nor while the third still waits for its cantrip');
          c.ok(lock([...blasts, [inv(4), 'agonizing-blast']]).every((x) => x.value || x.options.length),
            'a hero who already has the fourth is not asked');

          // Always take what repeats or asks more, which is what runs out.
          for (const cls of sources.classes.map((x) => x.id)) {
            let ch = makeChar({ species: 'human', background: 'sage', choices: {},
              classes: [{ class: cls, level: 20, subclass: sources.classes.find((x) => x.id === cls).subclasses[0].id }] });
            const bad = [];
            for (let i = 0; i < 200; i += 1) {
              const open = derive(ch, sources).choices.filter((x) => !x.value);
              bad.push(...open.filter((x) => !x.options.length).map((x) => x.key));
              if (!open.length || bad.length) break;
              const o = open[0].options;
              ch = setChoice(structuredClone(ch), open[0], (o.find((x) => x.key === 'magic-initiate')
                || o.find((x) => (x.effects || []).some((e) => e.type === 'choice')) || o[0]).key);
            }
            c.eq(bad, [], `${cls}: greedy to the end, never an empty list`);
          }

          const grab = { 'feat:fighter:4': 'grappler' };
          const strong = d('fighter', 4, { abilityMethod: 'array', choices: grab, abilityBonuses: {},
            abilities: { str: 15, dex: 15, con: 10, int: 10, wis: 10, cha: 10 } });
          c.ok(strong.choices.some((x) => x.key === 'feat:fighter:4:increase'), 'Grappler asks which score goes up');
          const none = d('rogue', 1, { skills: [], background: '' });
          c.ok(!none.choices.some((x) => /expertise/.test(x.key)), 'expertise waits for a skill');
          c.ok(d('rogue', 1, { skills: ['stealth'] }).choices.some((x) => /expertise/.test(x.key)), 'and then asks');

          const lessons = (choices, more) => d('warlock', 2, { ...more, choices: {
            [inv(1)]: 'lessons-of-the-first-ones', ...choices } }).choices.find((x) => x.key === `${inv(1)}-feat`);
          c.ok(!lessons({ 'feat:background': 'alert' }, { background: 'criminal' }).options
            .some((o) => o.key === 'alert'), 'Lessons does not offer the feat the background gave');
          const bard = d('bard', 3, { classes: [{ class: 'bard', level: 3, subclass: 'college-of-lore' }],
            species: 'human', choices: { 'feat:species': 'skilled', 'lore-skill-1': 'stealth' } }).choices;
          c.ok(!offers(bard, 'feat:species:pick-1', 'Stealth'), 'Skilled does not offer a skill the class gave');
        },
      },
      {
        id: 'a_choice_knows_its_limits',
        title: 'Prerequisites, no pick twice, and an old hero keeps what they had',
        run(c, { sources }) {
          c.feature('derive', 'choices');
          const d = (cls, level, more = {}) => derive(makeChar({
            classes: [{ class: cls, level, subclass: null }], ...more }), sources);
          const inv = (level, choices) => d('warlock', level, { choices }).choices
            .filter((x) => x.group === 'eldritch-invocation');
          const offers = (x, key) => x.options.some((o) => o.key === key);
          c.eq([offers(inv(4, {})[0], 'thirsting-blade'), offers(inv(5, {})[0], 'thirsting-blade'),
            offers(inv(5, { 'eldritch-invocation-1': 'pact-of-the-blade' })[1], 'thirsting-blade')],
          [false, false, true], 'Thirsting Blade waits for level 5 AND the pact');
          const both = { 'eldritch-invocation-1': 'pact-of-the-blade',
            'eldritch-invocation-2': 'thirsting-blade' };
          c.eq(inv(5, both).slice(0, 2).map((x) => x.value), ['pact-of-the-blade', 'thirsting-blade'], 'both stand');
          c.eq(inv(5, { 'eldritch-invocation-2': 'thirsting-blade' })[1].value, null,
            'without the pact it falls');
          c.eq(offers(inv(5, both)[2], 'pact-of-the-blade'), false, 'taken once is taken');
          c.ok(offers(inv(5, { 'eldritch-invocation-1': 'agonizing-blast' })[2], 'agonizing-blast'),
            'unless the book says it repeats');

          const before = makeChar({ classes: [{ class: 'rogue', level: 1 }],
            skills: ['stealth', 'perception', 'athletics'], expertise: ['stealth', 'perception'] });
          const old = derive(before, sources);
          const picks = old.choices.filter((x) => x.group === 'expertise-rogue');
          c.eq(picks.map((x) => x.value), ['stealth', 'perception'], 'ticked before it was asked: already answered');
          c.eq([old.skills.stealth.expertise, old.skills.athletics.expertise], [true, false], 'and still worth the same');
          const moved = setChoice(structuredClone(before), picks[0], 'athletics');
          c.eq([moved.expertise, derive(moved, sources).skills.stealth.expertise], [['perception'], false],
            'changing it gives the old one up');

          const prey = d('ranger', 3, {}).choices.find((x) => x.group === 'weapon-mastery-ranger');
          const kept = setChoice(makeChar(), prey, 'longbow');
          c.eq([kept.toggles[prey.key], kept.choices], ['longbow', undefined],
            'what a rest can change is kept with the stances, which are never frozen');

          // The weapon list is copied into the overlay; hold it to the book.
          const { weapons } = sources.equipment;
          c.eq(sources.srdEffects.lists.weapons.map((w) => [w.name, w.mastery]),
            weapons.map((w) => [w.name, w.mastery]), 'every weapon, with its mastery');
          for (const cls of sources.classes) {
            const real = [cls, ...cls.subclasses].flatMap((x) => x.features.map((f) => f.name));
            c.eq(Object.keys(sources.srdEffects[cls.id]).filter((n) => !real.includes(n)), [],
              `${cls.id}: every rule hangs on a real feature`);
          }
        },
      },
      {
        id: 'species_and_spells_by_the_book',
        title: 'Speeds, free castings and lists, held to the rulebook',
        run(c, { sources, spells }) {
          c.feature('derive', 'species', 'choices');
          const d = (more) => derive(makeChar({ classes: [{ class: 'fighter', level: 5, subclass: null }], ...more }), sources);
          c.eq(sources.species.filter((s) => d({ species: s.id }).speeds.walk !== 30).map((s) => [s.id, d({ species: s.id }).speeds.walk]),
            [['goliath', 35]], 'a goliath walks 35 feet, everyone else 30');

          const free = (x) => x.grantedSpells.filter((s) => s.pool)
            .map((s) => [s.name, x.resources.find((r) => r.name === s.pool)?.max]);
          c.eq(free(d({ species: 'elf', choices: { 'elven-lineage': 'drow' } })),
            [['Faerie Fire', 1], ['Darkness', 1]], 'a drow casts each once a day for nothing');
          c.eq(free(d({ species: 'tiefling', choices: { 'fiendish-legacy': 'infernal' },
            classes: [{ class: 'fighter', level: 3, subclass: null }] })), [['Hellish Rebuke', 1]], 'a tiefling of 3 has the first');
          c.eq(free(d({ species: 'gnome', choices: { 'gnomish-lineage': 'forest' } })), [['Speak with Animals', 3]], 'a forest gnome');
          c.eq(free(d({ species: 'orc', background: 'sage', choices: { 'feat:background': 'magic-initiate',
            'feat:background:spell': 'Shield' } })), [['Shield', 1]], 'and Magic Initiate');

          const wiz = d({ classes: [{ class: 'wizard', level: 20, subclass: null }] });
          for (const level of [1, 2]) {
            const offered = wiz.choices.find((x) => x.key === `spell-mastery-${level}`).options.map((o) => o.label.split(' (')[0]);
            const quick = new Set((spells || []).filter((s) => /^Action/.test(s.castingTime)).map((s) => s.name));
            const real = sources.classes.find((x) => x.id === 'wizard').spellList
              .filter((s) => s.level === level && quick.has(s.name)).map((s) => s.name).sort((a, b) => a.localeCompare(b));
            c.eq(offered, real, `Spell Mastery ${level}: every wizard spell cast as an action, and no other`);
          }
          const far = d({ classes: [{ class: 'warlock', level: 5, subclass: null }],
            choices: { 'eldritch-invocation-1': 'eldritch-spear' } }).choices.find((x) => x.key === 'eldritch-invocation-1-cantrip');
          const reach = (o) => parseInt((spells || []).find((s) => s.name === o.label)?.range, 10);
          c.ok(far.options.length === 2 && far.options.every((o) => reach(o) >= 10), 'Eldritch Spear wants a range of 10 feet',
            far.options.map((o) => o.label).join(', '));
        },
      },
      {
        id: 'pools_and_fists_have_a_floor',
        title: 'A pool is never below none, and a punch is 1 + Strength',
        run(c, { sources, engine }) {
          c.feature('derive', 'resources', 'attacks');
          const low = { str: 6, dex: 8, con: 8, int: 8, wis: 8, cha: 8 };
          const names = [];
          for (const cls of sources.classes) {
            for (const level of [1, 5, 20]) {
              const d = derive(makeChar({ abilities: low, classes: [{ class: cls.id, level,
                subclass: cls.subclasses[0].id }] }), sources);
              names.push(...d.resources.filter((r) => r.max < 1 || r.current < 1).map((r) => `${cls.id} ${level} ${r.name}`));
            }
          }
          c.eq(names, [], 'with every score at 8, each pool still holds one');
          const own = { name: 'Embers', text: '', level: 1,
            effects: [{ type: 'resource', name: 'Embers', max: 'cha', recharge: 'long' }] };
          const pool = (cha, state) => derive(makeChar({ customFeatures: [own], resourceState: state,
            abilities: { ...low, cha } }), sources).resources.find((r) => r.name === 'Embers');
          c.eq([pool(6).max, pool(6).current, pool(16).max], [0, 0, 3], 'a homebrew pool stops at none');
          c.eq(pool(16, { Embers: -2 }).current, 0, 'and so does what is left in it');

          const fist = (more) => derive(makeChar(more), sources).attacks[0];
          const plain = fist({});
          c.eq([plain.damage, plain.damageBonus, plain.source], ['1', 3, 'Base rules'], 'a fighter: 1 + 3');
          const rng = (n) => ({ die: () => n });
          c.eq([engine.resolveAttack(plain, { rng: rng(12) }).total, engine.resolveAttack(plain, { rng: rng(20) }).total],
            [4, 4], 'four, and four on a critical hit: there is no die to double');
          c.eq(engine.resolveAttack(fist({ abilities: low }), { rng: rng(12) }).total, 0, 'a weak arm does nothing, not less');
          c.eq(fist({ classes: [{ class: 'monk', level: 1, subclass: null }] }).damage, '1d6', 'a monk has a die');
        },
      },
      {
        id: 'class_features_change_the_sheet',
        title: 'The class features that are numbers are numbers',
        why: 'Read off the SRD text by hand, one line each. Most were prose: a '
           + 'level 11 fighter attacked twice, and a Champion crit on 20.',
        run(c, { sources }) {
          c.feature('derive', 'class-features');
          const sub = Object.fromEntries(sources.classes.map((x) => [x.id, x.subclasses[0].id]));
          const abilities = { str: 14, dex: 14, con: 14, int: 14, wis: 14, cha: 16 };
          const d = (cls, level, more = {}) => derive(makeChar({ species: 'human', abilities,
            skills: ['stealth'], classes: [{ class: cls, level, subclass: sub[cls] }], ...more }), sources);
          const pool = (x, name) => x.resources.find((r) => r.name === name)?.max;
          const item = (name, more = {}) => {
            const it = [...sources.equipment.weapons, ...sources.equipment.armor].find((w) => w.name === name);
            return { ...it, equipped: true, ...more };
          };
          const plate = item('Plate Armor');

          c.eq([4, 5, 11, 20].map((n) => d('fighter', n).attacksPerAction), [1, 2, 3, 4], 'fighter: attacks');
          c.eq([2, 3, 15].map((n) => d('fighter', n).critRange), [20, 19, 18], 'champion: crits');
          c.eq([8, 9, 13, 17].map((n) => pool(d('fighter', n), 'Indomitable')), [undefined, 1, 2, 3], 'indomitable');
          c.eq([4, 5].map((n) => d('barbarian', n).speeds.walk), [30, 40], 'fast movement');
          c.eq(d('barbarian', 5, { inventory: [plate], abilities: { ...abilities, str: 15 } }).speeds.walk, 30,
            'not in heavy armour');
          c.eq([1, 2, 6, 10, 14, 18].map((n) => d('monk', n).speeds.walk), [30, 40, 45, 50, 55, 60], 'monk: speed');
          c.eq(d('monk', 2, { inventory: [item('Shield')] }).speeds.walk, 30, 'not with a shield');
          c.eq(Object.values(d('monk', 14).saves).every((s) => s.proficient), true, 'disciplined survivor');
          c.eq(['wis', 'cha'].map((a) => d('rogue', 15).saves[a].proficient), [true, true], 'slippery mind');
          c.eq([5, 6].map((n) => d('paladin', n).saves.str.mod), [2, 5], 'aura of protection adds Charisma');
          c.eq([6, 7, 10].map((n) => d('paladin', n).conditionImmunities),
            [[], ['charmed'], ['frightened', 'charmed']], 'the other auras');
          // d6: 6 + 2, then 4 + 2 a level, then +1 a level for the scales.
          c.eq([2, 3, 5].map((n) => d('sorcerer', n).hp.max), [14, 23, 37], 'draconic resilience: hit points');
          c.eq(d('sorcerer', 3).ac, 15, 'and 10 + Dexterity + Charisma');
          c.eq([d('ranger', 6).speeds], [{ walk: 40, climb: 40, swim: 40 }], 'roving');
          c.eq([d('bard', 1).skills.arcana.mod, d('bard', 2).skills.arcana.mod], [2, 3], 'jack of all trades');
          c.eq(d('rogue', 13).attunementLimit, 4, 'use magic device');
          c.eq(d('sorcerer', 1, { toggles: { 'innate-sorcery': 'on' } }).spellcasting.saveDc,
            d('sorcerer', 1).spellcasting.saveDc + 1, 'innate sorcery: DC');
          const rage = (n) => d('barbarian', n, { toggles: { rage: 'raging' } }).attacks[0].damageBonus;
          c.eq([rage(1), rage(9), rage(16)], [4, 5, 6], 'rage damage');
          c.eq(d('bard', 1, { abilities: { ...abilities, cha: 8 } }).resources[0].max, 1, 'inspiration: at least one');

          // What the choices do.
          const bow = (more) => d('fighter', 1, { inventory: [item('Longbow')], ...more }).attacks[1];
          c.eq([bow({}).attackBonus, bow({ choices: { 'fighting-style-fighter': 'archery' } }).attackBonus],
            [4, 6], 'archery');
          c.eq([bow({}).masteryReady, bow({ toggles: { 'weapon-mastery-fighter-2': 'longbow' } }).masteryReady],
            [false, true], 'a mastery works once it is practised');
          const def = { choices: { 'fighting-style-fighter': 'defense' } };
          c.eq([d('fighter', 1, def).ac, d('fighter', 1, { ...def, inventory: [plate] }).ac], [12, 19],
            'defense, only in armour');
          const twice = d('fighter', 7, { inventory: [plate], choices: {
            'fighting-style-fighter': 'defense', 'fighting-style-champion': 'defense' } });
          c.eq(twice.ac, 19, 'and never twice');
          c.eq(d('cleric', 1, { choices: { 'divine-order': 'thaumaturge' } }).skills.religion.mod, 4, 'thaumaturge');
          const blade = d('warlock', 5, { inventory: [item('Longsword')], choices: {
            'eldritch-invocation-1': 'pact-of-the-blade', 'eldritch-invocation-2': 'thirsting-blade' } });
          c.eq([blade.attacks[1].attackBonus, blade.attacks[1].perAction], [6, 2], 'a pact weapon swings with Charisma, twice');
          c.eq([blade.attacks[0].perAction, blade.attacksPerAction], [1, 1], 'and nothing else does');
          const staff = d('monk', 5, { inventory: [item('Quarterstaff')], abilities: { ...abilities, dex: 18 } }).attacks[1];
          c.eq([staff.damage, staff.ability], ['1d8', 'dex'], 'a monk weapon uses the Martial Arts die and Dexterity');
        },
      },
      {
        id: 'the_rules_own_resistances_count',
        title: 'A dwarf resists poison, and a barbarian resists blades while raging',
        why: 'Resistances only ever came from homebrew: the bundled species '
           + 'and classes carried theirs as prose, so nobody playing by the '
           + 'book had any.',
        async run(c, { sources }) {
          c.feature('derive', 'resistance');
          c.eq(derive(makeChar({ species: 'dwarf' }), sources).resistances, ['poison'],
            'a dwarf');
          c.eq(derive(makeChar(), sources).resistances, [], 'a human has none');
          const barb = (toggles) => derive(makeChar({ toggles,
            classes: [{ class: 'barbarian', level: 3, subclass: null }] }), sources);
          c.eq(barb({}).resistances, [], 'a calm barbarian has none');
          c.eq(barb({ rage: 'raging' }).resistances,
            ['bludgeoning', 'piercing', 'slashing'], 'a raging one has three');
          c.ok(barb({}).toggles.some((t) => t.key === 'rage'),
            'and the sheet has the switch');
        },
      },
      {
        id: 'death_saves_end_above_zero',
        title: 'Off the floor, the death saves are gone',
        why: 'Soak finding FIGHT-4: only a long rest cleared them, so a healed '
           + 'hero began the next fight part-way to dead.',
        async run(c, { engine }) {
          c.feature('play', 'death-saves');
          const down = makeChar({ hp: { current: 0, max: 30 },
            deathSaves: { successes: 1, failures: 2 } });
          c.eq(engine.settleDeathSaves(down).deathSaves, { successes: 1, failures: 2 },
            'at zero they stand');
          const up = engine.settleDeathSaves({ ...down, hp: { current: 5, max: 30 } });
          c.eq(up.deathSaves, { successes: 0, failures: 0 }, 'above zero they are wiped');
          c.eq(up.hp.current, 5, 'and nothing else moved');
          c.ok(engine.settleDeathSaves(up) === up, 'a clean slate is left as it is');
        },
      },
      {
        id: 'damage_heal',
        title: 'Damage and healing move HP correctly and clamp at the ends',
        async run(c, { sources, engine }) {
          c.feature('play', 'damage');
          const ch = makeChar();
          const d = derive(ch, sources);
          const max = d.hp.max;

          let s = engine.applyDamage({ hp: { current: max }, hpMax: max }, -7);
          c.eq(s.hp, max - 7, '7 damage removes exactly 7');

          s = engine.applyDamage({ hp: { current: 3 }, hpMax: max }, -50);
          c.eq(s.hp, 0, 'overkill floors at 0, never negative');
          c.ok(s.downed, 'dropping to 0 reports downed');

          s = engine.applyDamage({ hp: { current: max - 2 }, hpMax: max }, +10);
          c.eq(s.hp, max, 'healing cannot exceed maximum');

          s = engine.applyDamage({ hp: { current: max }, hpMax: max, temp: 5 }, -8);
          c.eq(s.temp, 0, 'temporary HP is consumed first');
          c.eq(s.hp, max - 3, 'only the remainder reaches real HP');
        },
      },
      {
        id: 'resistance',
        title: 'Resistance, immunity and vulnerability apply in the right order',
        run(c, { engine }) {
          c.feature('play', 'damage', 'resistance');
          const m = (n, type, o) => engine.mitigate(n, type, o).amount;
          c.eq(m(10, 'fire', { resistances: ['fire'] }), 5, 'resistance halves');
          c.eq(m(10, 'fire', { immunities: ['fire'] }), 0, 'immunity zeroes');
          c.eq(m(10, 'fire', { vulnerabilities: ['fire'] }), 20, 'vulnerability doubles');
          c.eq(m(7, 'fire', { resistances: ['fire'] }), 3, 'halving rounds down');
          c.eq(m(10, 'cold', { resistances: ['fire'] }), 10, 'wrong type is untouched');
          c.eq(m(10, null, { resistances: ['fire'] }), 10, 'untyped damage is never mitigated');
          c.eq(m(10, 'fire', { resistances: ['fire'], immunities: ['fire'] }), 0,
            'immunity beats resistance');
          c.eq(m(10, 'fire', { resistances: ['fire'], vulnerabilities: ['fire'] }), 10,
            'resistant and vulnerable nets out');
          c.eq(m(25, 'fire', { resistances: ['fire'], vulnerabilities: ['fire'] }), 24,
            'halved first, rounding down, and doubled after');
        },
      },
      {
        id: 'resources',
        title: 'Resource pools spend and refuse to overdraw',
        run(c, { sources, engine }) {
          c.feature('play', 'resources');
          const ch = makeChar();
          const d = derive(ch, sources);
          const pool = d.resources[0];
          c.ok(!!pool, 'a level 5 fighter has at least one resource pool');
          if (!pool) return;

          const spend = engine.spendResource(ch, d, pool.name, 1);
          c.ok(!spend.error, `${pool.name} can be spent`);
          c.eq(spend.resourceState[pool.name], pool.max - 1, 'spending decrements by one');

          const over = engine.spendResource(
            { ...ch, resourceState: { [pool.name]: 0 } }, d, pool.name, 1,
          );
          c.ok(!!over.error, 'an empty pool refuses to be spent');
          const missing = engine.spendResource(ch, d, 'No Such Pool', 1);
          c.ok(!!missing.error, 'an unknown pool refuses rather than inventing itself');
        },
      },
      {
        id: 'exhaustion',
        title: 'Exhaustion applies the 2024 penalty and is bounded',
        run(c, { sources }) {
          c.feature('play', 'conditions', 'exhaustion');
          const at = (n) => derive(makeChar({ exhaustion: n }), sources);
          const base = at(0);
          const three = at(3);
          c.eq(three.exhaustion, 3, 'exhaustion level is carried through');
          // 2024: -2 per level to d20 tests.
          const dropped = base.saves.str.mod - three.saves.str.mod;
          c.eq(dropped, 6, 'three levels of exhaustion cost 6 on d20 tests');
          c.ok(at(6).hp.max >= 1, 'exhaustion 6 does not produce an impossible sheet');
        },
      },
    ],
  },

  /* ---------------- charges and use -------------------------------- */
  {
    id: 'item_use',
    title: 'Charges and Use',
    why: 'A wand that never ran out, or a potion that stayed in the pack after '
       + 'it was drunk, is a number the table stops believing.',
    scenarios: [
      {
        id: 'the_counts_are_the_books',
        title: 'How many, what comes back and when are each item\'s own words',
        async run(c, { magicItems }) {
          c.feature('item-charges');
          const { CHARGE_RULES, chargeSpec, consumable } = await import('../core/charges.js');
          const rows = Object.entries(CHARGE_RULES.charges || {});
          c.ok(rows.length >= 40, 'the file arrived, with the wands and staffs in it', `${rows.length} things`);
          const wrong = [];
          for (const [id, spec] of rows) {
            const text = magicItems.find((m) => m.id === id)?.text || '';
            const back = spec.regain === 'all' ? 'all' : spec.regain.replace('+', ' + ');
            // The one that counts in stars says it in its own words.
            if (id === 'robe-of-stars') {
              if (!/Six stars,[^]*Daily at dusk, 1d6 removed stars reappear/.test(text)
                || spec.max !== 6 || back !== '1d6' || spec.when !== 'dusk') wrong.push(id);
              continue;
            }
            if (!new RegExp(`\\b(has|have|starts with) ${spec.max} charges\\b`).test(text)
              || !new RegExp(`regains? ${back.replace(/[+]/g, '\\+')} expended charges? daily at ${spec.when}`).test(text)
              || (spec.last && !text.includes(spec.last))) wrong.push(id);
          }
          c.eq(wrong, [], 'every count is in the text of the item it is for');
          c.eq(chargeSpec({ name: 'Wand of Web' })?.max, 7, 'a carried thing is found by its name');
          c.eq(chargeSpec({ name: 'Wand of Web, cracked', magic: 'Wand of Web' })?.max, 7, 'or by what it is made as');
          c.eq([chargeSpec({ name: 'Rope' }), chargeSpec({ name: 'Ring of Three Wishes' })], [null, null],
            'and a thing whose text is not regular has no count');
          const potions = magicItems.filter((m) => m.kind === 'Potion');
          c.ok(potions.length > 20 && potions.every((p) => consumable({ name: p.name })),
            'every potion is used up by one use');
          c.eq(['Potion of Healing', 'Potion of Flying', 'Rope'].map((name) => consumable({ name })?.heal ?? null),
            ['2d4+2', null, null], 'and a healing one says its dice');
        },
      },
      {
        id: 'a_wand_counts_down_and_dawn_brings_it_back',
        title: 'Spent, refused past empty, and back when the day turns',
        async run(c) {
          c.feature('item-charges', 'dawn-recharge');
          const { chargeSpec, chargesNow, spend, dayOf } = await import('../core/charges.js');
          let wand = { id: 'gym-wand', name: 'Wand of Magic Missiles', qty: 1 };
          const spec = chargeSpec(wand);
          const frozen = JSON.stringify(wand);
          c.eq(chargesNow(wand, spec, 12), { left: 7, max: 7, dawns: [] }, 'one never used is full');
          const three = spend(wand, spec, 12, 3);
          c.eq([three.ok, three.left, three.item.charges], [true, 4, { left: 4, day: 12 }],
            'three at once, as its text allows, and the day is written with what is left');
          c.eq(JSON.stringify(wand), frozen, 'the item that went in is not changed');
          const four = spend(three.item, spec, 12, 4);
          c.eq([four.ok, four.reason, four.item === three.item], [false, 'too many', true],
            'more than one use may spend is refused, and nothing moves');
          wand = spend(spend(three.item, spec, 12, 3).item, spec, 12, 1).item;
          c.eq(chargesNow(wand, spec, 12).left, 0, 'down to none');
          const dry = spend(wand, spec, 12, 1);
          c.eq([dry.ok, dry.reason, dry.left], [false, 'empty', 0], 'a use past empty is refused');
          c.eq([0, 1.5, -1, '1'].map((n) => spend(three.item, spec, 12, n).ok), [false, false, false, false],
            'and so is a number that is no number of charges');

          const next = chargesNow(wand, spec, 13);
          c.ok(next.dawns.length === 1 && next.dawns[0].roll >= 2 && next.dawns[0].roll <= 7
            && next.left === next.dawns[0].roll, 'one dawn rolls 1d6+1', JSON.stringify(next));
          c.same(chargesNow(wand, spec, 13), next, 'and drawing it again does not roll again');
          c.eq(wand.charges, { left: 0, day: 12 }, 'nothing is written when the day turns');
          c.eq(chargesNow(wand, spec, 11).left, 0, 'a day that goes backwards gives nothing');
          const week = chargesNow(wand, spec, 19);
          c.ok(week.left === 7 && week.dawns.length === 7 && week.dawns.every((d) => d.left <= 7),
            'a week fills it and never past full');
          const rolls = new Set();
          for (let i = 0; i < 60; i += 1) {
            rolls.add(chargesNow({ ...wand, id: `gym-wand-${i}` }, spec, 13).dawns[0].roll);
          }
          c.ok(rolls.size >= 4 && [...rolls].every((r) => r >= 2 && r <= 7),
            'each wand has its own dice, all of them inside 1d6+1', [...rolls].join(' '));
          const days = new Set(chargesNow(wand, { ...spec, max: 99 }, 40).dawns.map((d) => d.roll));
          c.ok(days.size >= 4, 'and one wand does not roll the same every morning', [...days].join(' '));
          const long = chargesNow(wand, spec, 100000);
          c.ok(long.left === 7 && long.dawns.length <= 8, 'a hundred thousand days is not that many dice');
          const used = spend(wand, spec, 13, 1);
          c.eq(used.item.charges, { left: next.left - 1, day: 13 }, 'a use after the dawn starts from what it brought');

          const eyes = chargeSpec({ name: 'Eyes of Charming' });
          c.eq(chargesNow({ id: 'e', charges: { left: 0, day: 3 } }, eyes, 4).dawns, [{ day: 4, roll: 3, left: 3 }],
            'one that regains all of them is full the next morning');
          const rod = chargeSpec({ name: 'Rod of Resurrection' });
          c.eq(chargesNow({ id: 'r', charges: { left: 0, day: 3 } }, rod, 6).left, 3, 'and one a day is one a day');
          c.eq([dayOf({ day: 12 }, { restDay: 4 }), dayOf(null, { restDay: 4 }), dayOf(null, {}), dayOf({}, {})],
            [12, 4, 0, 1], 'the day is the campaign\'s, or with none the nights slept');
        },
      },
      {
        id: 'a_potion_is_drunk_from_the_stack',
        title: 'One fewer, gone at none, and hit points up by its dice',
        async run(c) {
          c.feature('item-use', 'inventory', 'hp');
          const { drink } = await import('../core/charges.js');
          const hero = makeChar({ hp: { current: 5, max: 30, temp: 0 }, inventory: [
            { id: 'a', name: 'Rope', qty: 1 },
            { id: 'p', name: 'Potion of Healing', qty: 2 },
            { id: 'f', name: 'Potion of Flying', qty: 1 }] });
          const frozen = JSON.stringify(hero);
          const one = drink(hero, 'p', { rng: seededRng(11), maxHp: 30 });
          c.ok(one.ok && one.roll.expr === '2d4+2' && one.roll.total >= 4 && one.roll.total <= 10,
            'it rolls the dice its text names', JSON.stringify(one.roll));
          c.eq([one.character.hp.current, one.healed], [5 + one.roll.total, one.roll.total], 'and heals that much');
          c.eq(one.character.inventory.map((i) => [i.id, i.qty]), [['a', 1], ['p', 1], ['f', 1]],
            'one fewer in the stack, the rest as it was');
          c.eq(JSON.stringify(hero), frozen, 'the hero that went in is not changed');
          c.eq(drink(hero, 'p', { rng: seededRng(11), maxHp: 30 }).roll, one.roll, 'the same dice give the same roll');
          const two = drink(one.character, 'p', { rng: seededRng(12), maxHp: 30 });
          c.eq(two.character.inventory.map((i) => i.id), ['a', 'f'], 'the last one takes the entry with it');
          const near = drink({ ...hero, hp: { current: 29, max: 30, temp: 0 } }, 'p', { maxHp: 30 });
          c.eq([near.character.hp.current, near.healed, near.character.hp.max], [30, 1, 30], 'never past full');
          const fly = drink(hero, 'f', { maxHp: 30 });
          c.eq([fly.ok, fly.roll, fly.healed, fly.character.hp.current, fly.character.inventory.length],
            [true, null, 0, 5, 2], 'one that heals nothing is used up and moves no hit points');
          const rope = drink(hero, 'a', { maxHp: 30 });
          c.ok(!rope.ok && rope.character === hero, 'a rope is not drunk');
          c.ok(!drink(hero, 'nothing', {}).ok, 'and nor is what is not there');
          const totals = new Set();
          for (let s = 0; s < 200; s += 1) totals.add(drink(hero, 'p', { rng: seededRng(s), maxHp: 99 }).roll.total);
          c.eq([Math.min(...totals), Math.max(...totals)], [4, 10], 'over many, 2d4+2 runs from 4 to 10');
        },
      },
    ],
  },

  /* ---------------- what a casting asks ---------------------------- */
  {
    id: 'casting',
    title: 'What a casting asks',
    why: 'A casting that ended Bless, burned a diamond or took a second slot in one turn did it '
       + 'without a word, and what was paid by a slip was paid.',
    scenarios: [
      {
        id: 'nothing_is_paid_until_all_is_agreed',
        title: 'Three questions at once, and nothing paid until each has its yes',
        async run(c, { sources, spells, casting }) {
          c.feature('spells', 'cast-questions', 'concentration');
          const { derive } = await import('../core/derive.js');
          await casting.loadMaterials();
          const path = spells.find((s) => s.id === 'find-the-path');
          const hero = makeChar({ classes: [{ class: 'cleric', level: 11, subclass: null }], spells: { known: [], prepared: [path.id] },
            concentration: 'Bless', slotTurn: { turn: 'f|1|c', spells: ['Guiding Bolt'] } });
          const frozen = JSON.stringify(hero);
          const cast = (h, more = {}, how = {}) => casting.castNow(h, derive(h, sources), path, how, { turn: 'f|1|c', ...more });
          const asked = cast(hero);
          c.eq([asked.ok, asked.questions.map((q) => q.kind)], [false, ['concentration', 'slot', 'material']], 'all of it is asked in one go');
          c.ok(asked.hero === hero && JSON.stringify(hero) === frozen, 'and the hero is the one that went in');
          c.ok(asked.questions.every((q) => casting.questionWords(q, path).length > 20), 'each has its sentence');
          const keys = asked.questions.map((q) => q.key);
          c.eq(cast(hero, { agreed: keys.slice(0, 2) }).questions.map((q) => q.kind), ['material'], 'a yes to two of them is no yes to the third');
          const done = cast(hero, { agreed: keys });
          c.eq([done.ok, done.level, done.hero.slotState, done.hero.concentration], [true, 6, { 6: 1 }, path.name], 'agreed to, it is one slot and one thing held');
          c.eq(done.events.map((e) => e.type), ['concentration_broken'], 'and the Story hears that Bless ended');
          c.eq(cast({ ...hero, concentration: 'Haste' }, { agreed: keys }).questions.map((q) => q.on), ['Haste'],
            'a hero who changed meanwhile is asked about again');
          c.ok(cast({ ...hero, concentration: null }, { turn: 'f|2|c', agreed: keys }).ok, 'and the next turn has a slot of its own');
        },
      },
      {
        id: 'a_ritual_takes_time_and_no_slot',
        title: 'A Ritual needs no slot, takes ten minutes more, and is for who has it prepared',
        async run(c, { sources, spells, casting }) {
          c.feature('spells', 'rituals');
          const { derive } = await import('../core/derive.js');
          const spell = (id) => spells.find((s) => s.id === id);
          const hero = makeChar({ classes: [{ class: 'wizard', level: 3, subclass: null }],
            spells: { known: [], prepared: ['detect-magic', 'magic-missile'] }, slotState: { 1: 4, 2: 2 } });
          const d = derive(hero, sources);
          const magic = spell('detect-magic');
          c.eq(casting.castNow(hero, d, magic).reason, 'no slot', 'with every slot spent it cannot be cast the short way');
          const done = casting.castNow(hero, d, magic, { ritual: true });
          c.eq([done.ok, done.paid, done.minutes, done.hero.slotState], [true, 'ritual', 10, { 1: 4, 2: 2 }], 'and as a Ritual it can');
          const line = casting.castEvent(hero, magic, done).payload;
          c.eq([line.ritual, line.level, line.minutes], [true, 1, 10], 'which the Story is told');
          c.eq(casting.ritualMinutes(spell('find-familiar')), 70, 'an hour of casting is an hour and ten minutes');
          c.eq([casting.canRitual(d, spell('magic-missile')), casting.canRitual(d, spell('find-familiar'))], [false, false],
            'not without the tag, and not unprepared');
        },
      },
      {
        id: 'points_and_slots_change_places',
        title: 'Font of Magic: points into a slot, a slot into points, and a night ends what was made',
        async run(c, { sources, casting, engine }) {
          c.feature('font-of-magic', 'rest');
          const { derive } = await import('../core/derive.js');
          const sheet = (h) => derive(h, sources);
          const hero = makeChar({ classes: [{ class: 'sorcerer', level: 7, subclass: null }], resourceState: { 'Sorcery Points': 5 } });
          const third = (h) => sheet(h).spellcasting.slots[2];
          const points = (h) => sheet(h).resources.find((r) => r.name === 'Sorcery Points').current;
          const made = casting.slotFromPoints(hero, sheet(hero), 3);
          c.eq([made.ok, points(made.hero), third(made.hero) - third(hero)], [true, 0, 1], 'five points are one more level 3 slot');
          const none = casting.slotFromPoints(made.hero, sheet(made.hero), 1);
          c.eq([none.ok, none.hero === made.hero], [false, true], 'and with none left there is no other');
          const back = casting.pointsFromSlot(made.hero, sheet(made.hero), 2);
          c.eq([back.ok, back.gained, points(back.hero), back.hero.slotState], [true, 2, 2, { 2: 1 }], 'a level 2 slot is two points');
          c.eq([third(back.hero), sheet(hero).spellcasting.slots.length], [third(hero) + 1, 4], 'nobody else\'s table of slots has changed');
          const morning = { ...back.hero, ...engine.longRest(back.hero, sheet(back.hero)).patch };
          c.eq([third(morning), points(morning)], [third(hero), 7], 'after a Long Rest the made slot is gone and the points are back');
        },
      },
    ],
  },

  /* ---------------- dice and rng ----------------------------------- */
  {
    id: 'dice',
    title: 'Dice and randomness',
    why: 'Every measured number in this project rests on the RNG being uniform '
       + 'and reproducible. A biased die would quietly bend every result.',
    scenarios: [
      {
        id: 'determinism',
        title: 'The same seed produces the same stream, different seeds do not',
        run(c) {
          c.feature('rng');
          const a = seededRng(42);
          const b = seededRng(42);
          const x = seededRng(43);
          const rollN = (r, n) => Array.from({ length: n }, () => r.die(20));
          const ra = rollN(a, 50);
          c.same(rollN(b, 50), ra, 'identical seeds give identical rolls');
          c.ok(JSON.stringify(rollN(x, 50)) !== JSON.stringify(ra),
            'a different seed gives a different stream');
        },
      },
      {
        id: 'streams',
        title: 'Named sub-streams are independent',
        run(c) {
          c.feature('rng');
          const r = seededRng(7);
          const combat = r.stream('combat');
          const loot = r.stream('loot');
          const a = Array.from({ length: 30 }, () => combat.die(20));
          const b = Array.from({ length: 30 }, () => loot.die(20));
          c.ok(JSON.stringify(a) !== JSON.stringify(b),
            'two named streams do not produce the same sequence');
          const combat2 = seededRng(7).stream('combat');
          c.same(Array.from({ length: 30 }, () => combat2.die(20)), a,
            'a named stream is reproducible from the root seed');
        },
      },
      {
        id: 'uniformity',
        title: 'd20 is uniform - no modulo bias',
        run(c) {
          c.feature('rng', 'dice');
          const r = seededRng(99);
          const counts = new Array(21).fill(0);
          const N = 60000;
          for (let i = 0; i < N; i += 1) counts[r.die(20)] += 1;
          const expected = N / 20;

          // Chi-square, not "every face within X%".
          //
          // A percentage bound is the wrong instrument: at N=60000 one face is
          // expected to sit ~2.8 standard deviations out simply because there
          // are twenty of them, so a 5% bound fails on a PERFECTLY fair die
          // roughly as often as not. The first run of this gym did exactly
          // that - 5.13% - and the die was fine. Chi-square asks the question
          // that actually matters: is the whole distribution consistent with
          // uniform?
          let chi2 = 0;
          for (let f = 1; f <= 20; f += 1) {
            chi2 += ((counts[f] - expected) ** 2) / expected;
          }
          // 19 degrees of freedom; critical value at p=0.001 is 43.82. Modulo
          // bias on a 32-bit source produces a systematic excess far beyond it.
          c.ok(counts[0] === 0, 'a d20 never returns 0');
          c.ok(counts.slice(1, 21).every((n) => n > 0), 'every face appears');
          c.ok(chi2 < 43.82, 'face distribution is consistent with uniform (chi-square)',
            `chi2 = ${chi2.toFixed(2)} on 19 df, critical 43.82 at p=0.001`);
        },
      },
    ],
  },

  /* ---------------- events and chronicle --------------------------- */
  {
    id: 'chronicle',
    title: 'Event log and chronicle',
    why: 'The chronicle is the thing a player hands their DM. If events go '
       + 'missing or summarise wrongly, the export is fiction.',
    scenarios: [
      {
        id: 'log_and_query',
        title: 'Logged events come back out',
        async run(c, { events }) {
          c.feature('events', 'chronicle');
          let n = 0;
          const off = events.subscribe(() => { n += 1; });
          await events.log('damage_taken', { amount: 7, source: 'goblin' });
          await events.log('kill', { target: 'goblin' });
          await events.log('gold_spent', { amount: 250 });
          off?.();
          const all = await events.query({});
          const ids = all.map((e) => e.type);
          c.ok(ids.includes('damage_taken'), 'damage event is queryable');
          c.ok(ids.includes('kill'), 'kill event is queryable');
          c.ok(n >= 3, 'subscribers are notified of each event', `saw ${n}`);
        },
      },
      {
        id: 'each_version_has_its_price',
        title: 'A +1 weapon costs what a +1 weapon costs, and a kit names things that exist',
        why: 'One entry stood for +1, +2 and +3 and was priced by the +3: a +1 '
           + 'sword was 50,000 gp. Seven more had no rarity, so nobody sold or '
           + 'found one. Arrows and tools were in no list at all.',
        async run(c, { sources, rules, tables, magicItems, dm }) {
          c.feature('shop', 'loot', 'starting-gear');
          const stock = await import('../modes/shop/stock.js');
          const catalog = await stock.loadCatalog();
          const gp = (name) => catalog.filter((i) => i.name === name).map((i) => i.costCp / 100);
          c.eq(['Weapon, +1', 'Weapon, +2', 'Weapon, +3', 'Armor, +1'].map(gp),
            [[400], [4000], [40000], [4000]], 'each version by its own rarity, at the value the SRD gives it');
          c.eq([gp('Potion of Healing'), gp('Potion of Healing (greater)'), gp('Spell Scroll (Level 1)')],
            [[50], [200], [50]], 'the price the book prints wins, a potion is worth half its rarity, and one potion is not sold at two');
          c.eq([gp('Arrows (20)'), gp('Arrow'), gp('Arcane Focus'), gp('Arcane Focus (orb)')],
            [[1], [], [], [20]], 'arrows by the twenty, and nothing without a price');
          c.eq(catalog.filter((i) => !(i.costCp > 0)).map((i) => i.name), [], 'all of it has a price');
          c.eq([stock.magicItem(magicItems, 'weapon-1-2-or-3')?.name,
            stock.magicItem(magicItems, 'weapon-3')?.name, stock.magicItem(magicItems, 'none')],
          ['Weapon, +1', 'Weapon, +3', null], 'an id from before still finds one');

          const found = new Set();
          for (const cr of [3, 8, 14, 20]) {
            const { rarities } = dm.loot.bandFor(tables, cr).magicItems;
            for (let seed = 0; seed < 150; seed += 1) {
              for (const i of dm.loot.rollHoard({ tables, magicItems, cr, seed }).items) {
                found.add(i.name);
                if (!rarities.includes(i.rarity)) c.ok(false, `${i.name} belongs in a CR ${cr} hoard`);
              }
            }
          }
          c.ok(found.has('Weapon, +1') && [...found].some((n) => n.startsWith('Ioun Stone (')),
            'hoards hold a +1 weapon and a stone of a kind', `${found.size} different things`);
          const kept = dm.loot.applyToCharacter({}, { coins: [], valuables: [], items: [
            { id: 'potion-of-healing', name: 'Potion of Healing', rarity: 'Common', costCp: 5000 },
            { id: 'x', name: 'From an old hoard', rarity: 'Rare' }] });
          c.eq(kept.inventory.map((i) => i.costCp), [5000, 400000], 'and are kept at that price');

          const loose = [];
          for (const x of [...sources.classes, ...sources.backgrounds]) {
            const kit = rules.parseStartingEquipment(x.startingEquipment || x.equipment, sources.equipment);
            for (const o of kit.options) loose.push(...o.items.filter((i) => !i.resolved).map((i) => `${x.id}: ${i.name}`));
          }
          c.eq(loose, ["monk: Artisan's Tools or Musical Instrument chosen for the tool proficiency above"],
            'only the monk still has a choice to make');
          const kit = (id) => rules.parseStartingEquipment(sources.classes.find((x) => x.id === id)
            .startingEquipment, sources.equipment).options[0].items.map((i) => i.ref?.name);
          c.ok(kit('rogue').includes('Arrow') && kit('rogue').includes("Thieves' Tools")
            && kit('sorcerer').includes('Arcane Focus (crystal)') && kit('warlock').includes('Book'),
          'a rogue has arrows and tools, and a sorcerer a crystal');
        },
      },
      {
        id: 'shops_are_counted_from_the_story',
        title: 'A kept shop knows what is left without anybody rewriting it',
        why: 'WIRING-7: a shop lived on one screen. Kept, only the DM may write '
           + 'it at a table, so what a player bought never left the shelf.',
        async run(c, { sources }) {
          c.feature('shop', 'inventory');
          const { derive } = await import('../core/derive.js');
          const stock = await import('../modes/shop/stock.js');
          const catalog = await stock.loadCatalog();
          const shop = stock.makeShop(catalog, 'smith', 'city', { campaignId: 'c1' });
          const all = Math.min(55, catalog.filter((i) => ['weapon', 'armor'].includes(i.kind)).length);
          c.eq(shop.stock.length, all, 'a city smith has all it can hold');
          c.eq(new Set(shop.stock.map((i) => i.key)).size, all, 'each with its own place on the shelf');
          const [first, second] = shop.stock;
          const at = (type, payload, characterId = 'h1') => ({ type, characterId, payload: { shopId: shop.id, ...payload } });
          const log = [at('purchase', { stockKey: first.key }), at('purchase', { stockKey: first.key }),
            at('haggle', { attitude: 10 }), at('haggle', { attitude: -5 }, 'h2'),
            { type: 'purchase', payload: { item: second.name } }];
          const mine = stock.standing(shop, log, 'h1');
          c.eq(mine.left[first.key], 0, 'one sold twice is gone, and not below zero');
          c.eq(mine.left[second.key], second.qty, 'a sale somewhere else takes nothing here');
          c.eq([mine.attitude, stock.standing(shop, log, 'h2').attitude, stock.standing(shop, log, 'h3').attitude],
            [10, -5, 0], 'and the vendor remembers each hero apart');
          c.eq(stock.shopsOf([shop, { ...shop, id: 'x', campaignId: null }], { id: 'c1' }).length, 1,
            'a campaign has its own shops');

          const bow = stock.carry(catalog.find((i) => i.name === 'Shortbow'));
          const hero = (item) => derive({ id: 'g', name: 'G', classes: [{ class: 'fighter', level: 1 }],
            abilities: { str: 8, dex: 16, con: 10, int: 10, wis: 10, cha: 10 },
            inventory: [{ ...item, equipped: true }] }, sources).attacks.find((a) => a.name === 'Shortbow').ability;
          c.eq(hero(bow), 'dex', 'a bought bow is shot with Dexterity');
          const { category, ...old } = bow;
          c.eq(hero(old), 'dex', 'also one bought before the category was kept');
          c.ok(stock.carry(first).id !== stock.carry(first).id, 'and two of one thing are two things');
        },
      },
      {
        id: 'quests_and_nights_close',
        title: 'A quest is open until it is finished, and closing a night is not another night',
        why: 'WIRING-11: nine kinds of entry were read, coloured and counted, and never written.',
        run(c, { events }) {
          c.feature('events', 'chronicle');
          const ev = (type, payload = {}, more = {}) => ({ id: `${type}${payload.step || ''}`, ts: '2026-01-01', type,
            cat: events.EVENT_TYPES[type].cat, payload, summary: events.describe(type, payload), ...more });
          const step = (s) => ev('quest_step', { quest: 'The keeper', step: s, threadKey: 'quest:the keeper' });
          const open = events.openThreads([step('a boat'), step('a light')]);
          c.eq(open.map((t) => [t.kind, t.summary]), [['quest', 'The keeper: a light']], 'one quest, as far as its last step');
          c.eq(events.openThreads([step('a boat'),
            ev('quest_complete', { quest: 'The keeper', threadKey: 'quest:the keeper' })]).length, 0, 'finished, it is closed');
          const night = events.numberSessions([ev('session_start', {}, { sessionId: 's1' }),
            ev('session_end', {}, { sessionId: 's1' }), ev('session_end', {}, { sessionId: 's2' })]);
          c.eq(night.count, 1, 'an end by itself is no night');
          c.eq(events.newFeatures({ features: [{ name: 'Rage' }] },
            { features: [{ name: 'Rage' }, { name: 'Rage' }, { name: 'Danger Sense' }] }),
          ['Rage', 'Danger Sense'], 'what a level gave is what was not there before');
          for (const t of ['session_end', 'feature_gained', 'inspiration_gained', 'inspiration_spent', 'item_gained',
            'item_lost', 'attuned', 'quest_step', 'quest_complete', 'gold_change']) {
            c.ok(!/undefined|NaN/.test(events.describe(t, {})), `${t} reads as words with nothing filled in`, events.describe(t, {}));
          }
        },
      },
      {
        id: 'roleplay_closes_secrets_and_hears_of_people',
        title: 'A secret can be used, and a new NPC joins an open screen',
        why: 'WIRING-3 and 6: nothing wrote secret_used, so a secret stayed '
           + 'open for ever, and People waited for a reload.',
        async run(c, { events, db, live }) {
          c.feature('events', 'chronicle', 'rp');
          const rp = await import('../modes/rp/rp.js');
          const root = document.createElement('div');
          root.dataset.rendered = 'rp';
          document.body.append(root);
          const wait = () => new Promise((r) => { setTimeout(r, 30); });
          const press = async (label) => {
            [...root.querySelectorAll('button')].find((b) => b.textContent === label).click();
            await wait();
          };
          const secrets = async () => events.openThreads(await events.query({}))
            .filter((t) => t.key === 'Gym: the mayor is a lich').length;
          // A slow machine takes longer than one wait to write a line.
          const came = async (n) => { for (let i = 0; i < 100 && await secrets() !== n; i += 1) await wait(); };
          try {
            await rp.render(root);
            await press('Learned a secret');
            root.querySelector('form input').value = 'Gym: the mayor is a lich';
            await press('Record the secret');
            await came(1);
            c.eq(await secrets(), 1, 'a secret learned is an open thread');
            await press('Used a secret');
            const pick = root.querySelector('form select');
            pick.value = [...pick.options].find((o) => o.textContent.includes('Gym:')).value;
            await press('Close it');
            await came(0);
            c.eq(await secrets(), 0, 'and a secret used is not');
            c.ok((await events.query({ type: 'secret_used' })).at(-1).summary.includes('lich'),
              'the Story says which one');

            await press('Made a promise');
            root.querySelector('form input').value = 'half a w';
            await db.put('npcs', { id: 'gym-ilse', name: 'Gym Ilse', disposition: 0 });
            const rev = live.status().rev + 1;
            live.apply({ rev, changes: [{ rev, kind: 'npcs', id: 'gym-ilse', by: 'tab-dm' }] });
            await wait();
            c.ok(root.querySelector('[data-people]').textContent.includes('Gym Ilse'),
              'somebody the DM adds is among the people');
            c.eq(root.querySelector('form input').value, 'half a w', 'what was being typed stays');
            await press('Cancel');
            root.dataset.rendered = 'sheet';
            const had = live.status().subscribers;
            live.apply({ rev: rev + 1, changes: [{ rev: rev + 1, kind: 'npcs', id: 'x', by: 'tab-dm' }] });
            c.eq(live.status().subscribers, had - 1, 'and a screen that was left stops listening');
          } finally { root.remove(); await db.del('npcs', 'gym-ilse'); }
        },
      },
      {
        id: 'a_line_says_who_reads_it',
        title: 'A line only its writer reads is on no DM screen, and in every backup',
        async run(c, { events }) {
          c.feature('events', 'chronicle', 'backup');
          const { MemoryAdapter, readable } = await import('../core/db.js');
          const { makeBackup, planRestore, privateLines, readFile, restore } = await import('../core/transfer.js');
          const line = (n, more) => ({ id: 'e1', ts: `2026-01-0${n}T20:00:00Z`, type: 'secret_learned', v: 2,
            characterId: 'ann', campaignId: 'x', payload: { what: `s${n}` }, ...more });
          const log = [line(1, { for: 'me' }), line(2, { for: 'dm' }), line(3, { for: 'party' }), line(4),
            line(5, { for: 'me', characterId: 'bo' }), line(6, { for: 'nonsense' }),
            { id: 'e2', ts: '2026-01-07T20:00:00Z', type: 'readers_changed', characterId: 'ann',
              payload: { id: 'e1', ts: '2026-01-03T20:00:00Z', for: 'me' } },
            { id: 'e3', ts: '2026-01-08T20:00:00Z', type: 'readers_changed', characterId: 'bo',
              payload: { id: 'e1', ts: '2026-01-01T20:00:00Z', for: 'party' } }];
          const days = (list) => list.map((e) => Number(e.ts.slice(9, 10)));
          c.eq(days(readable(log).events), [2, 4], 'a DM\'s screen has what the DM may read');
          c.eq(readable(log).held, { x: 4 }, 'and is told how many it has not');
          c.eq(days(readable(log, 'ann').events), [1, 2, 3, 4, 6], 'the hero in hand has their own as well');
          c.eq(readable(log, 'ann').events[2].for, 'me', 'with the last word on who reads it');
          c.eq(readable(log, '*').events, log, 'and a backup has every line as it was written');

          const a = new MemoryAdapter();
          await a.appendEvents(log);
          const file = readFile(JSON.stringify(await makeBackup(a)));
          c.eq(file.events, log, 'the backup file holds them');
          c.eq(privateLines(file.events), 4, 'and they can be counted');
          const b = new MemoryAdapter();
          c.eq((await restore(b, await planRestore(b, file))).events, log.length, 'all of them come back');
          c.eq((await restore(b, await planRestore(b, file))).events, 0, 'once');
          c.eq(days((await b.eventsAfter('', { type: 'secret_learned', own: 'bo' })).events), [2, 4, 5], 'each hero has their own');
          c.eq(events.READERS[0][0], 'dm', 'a new line starts with its writer and the DM');
        },
      },
      {
        id: 'who_reads_it_is_chosen_and_changed',
        title: 'Roleplay and the Chronicle ask who reads a line, and it can be changed',
        async run(c, { events, db }) {
          c.feature('chronicle', 'rp', 'events');
          const [rp, chronicle, store, session] = await Promise.all([import('../modes/rp/rp.js'),
            import('../modes/chronicle/chronicle.js'), import('../core/store.js'), import('../core/session.js')]);
          const root = document.createElement('div');
          document.body.append(root);
          const wait = () => new Promise((r) => { setTimeout(r, 40); });
          const press = async (label) => {
            [...root.querySelectorAll('button')].find((b) => b.textContent === label).click();
            await wait();
          };
          const was = store.getState().characterId;
          const role = session.localRole();
          const ctx = events.getContext();
          const own = { own: 'gym-ann' };
          const line = async (type, who = {}) => (await events.query({ type, characterId: 'gym-ann', ...who })).at(-1);
          try {
            session.setLocalRole('player');
            store.setState({ characterId: 'gym-ann' });
            events.setContext({ characterId: 'gym-ann' });
            root.dataset.rendered = 'rp';
            await rp.render(root);
            await press('Learned a secret');
            const pick = () => root.querySelector('form select');
            c.eq(pick().value, 'dm', 'it starts with you and the DM');
            pick().value = 'me';
            pick().dispatchEvent(new Event('input', { bubbles: true }));
            c.ok(/Private, not locked: the file is on the DM's computer\./.test(root.querySelector('form').textContent),
              'and "only me" says what it is not');
            root.querySelector('form input').value = 'Gym: Bo is a spy';
            await press('Record the secret');
            c.eq((await line('secret_learned', own))?.for, 'me', 'the choice is kept');
            c.ok(!await line('secret_learned'), 'and the line is on no other screen');
            c.ok(/Bo is a spy/.test(root.textContent) && /Only me/.test(root.textContent), 'the writer reads it, marked');
            await press('Used a secret');
            await press('Close it');
            c.eq((await line('secret_used', own))?.for, 'me', 'using it does not give it away');

            root.dataset.rendered = 'chronicle';
            await chronicle.render(root);
            const picks = () => [...root.querySelectorAll('.readers-pick')];
            const mine = picks().find((p) => /Learned: Gym: Bo is a spy/.test(p.getAttribute('aria-label')));
            c.eq(mine?.value, 'me', 'the Chronicle shows who reads it');
            mine.value = 'party';
            mine.dispatchEvent(new Event('change'));
            await wait(); await wait();
            c.eq((await line('secret_learned'))?.for, 'party', 'and it can be shared later');
            c.eq((await line('secret_used'))?.for, 'party', 'with the line that says it again');

            // From before there was a choice: everybody read it.
            const { d20, fmt } = await import('../core/dice.js');
            await events.log('journal', { text: 'Gym: an older page' });
            await events.log('journal', { text: `Gym check: ${fmt(d20({ mod: 2 }))}` });
            root.dataset.rendered = 'chronicle';
            await chronicle.render(root);
            const old = () => picks().find((p) => /Gym: an older page/.test(p.getAttribute('aria-label')));
            c.eq(old()?.value, 'party', 'an older line says that the whole party reads it');
            c.ok(/Gym check: /.test(root.textContent) && !picks().some((p) => /Gym check/.test(p.getAttribute('aria-label'))),
              'a check the sheet rolled has no such choice');
            old().value = 'me';
            old().dispatchEvent(new Event('change'));
            await wait(); await wait();
            c.ok(!(await events.query({ type: 'journal', characterId: 'gym-ann' })).some((e) => /older page/.test(e.summary)),
              'and its writer can make it private');
            c.ok(/^No other player and no DM screen shows it now\. Private, not locked/.test(store.getState().toast?.message),
              'in words that are true on the DM\'s own computer too', store.getState().toast?.message);

            const box = () => root.querySelector('textarea');
            const choice = () => root.querySelector('.journal-readers select');
            c.eq(choice().value, 'dm', 'a journal line starts the same');
            box().value = 'Gym: I miss home';
            choice().value = 'me';
            await press('Add entry');
            c.eq((await line('journal', own))?.for, 'me', 'and keeps its choice');
            c.eq(choice().value, 'dm', 'the next one starts again');

            let file = '';
            const real = URL.createObjectURL;
            URL.createObjectURL = (blob) => { blob.text().then((t) => { file = t; }); return 'blob:gym'; };
            try { await press('Raw JSON'); await wait(); } finally { URL.createObjectURL = real; }
            c.ok(file.includes('Bo is a spy') && !file.includes('I miss home'), 'what goes to the DM leaves out "only me"');

            // What a DM's screen reads. The Story itself is a journey in uiflows.js.
            const had = await events.wholeLog();
            c.ok(!had.some((e) => /I miss home/.test(e.summary)), 'a DM\'s screen does not get it');
            c.ok(events.heldBack() >= 1, 'and is told that something was left out');
          } finally {
            root.remove();
            store.setState({ characterId: was });
            events.setContext(ctx);
            session.setLocalRole(role);
          }
        },
      },
      {
        id: 'a_cast_for_each_campaign',
        title: 'People start hidden, belong to a campaign, and older ones are asked about once',
        async run(c, { db }) {
          c.feature('campaign', 'rp');
          const campaign = await import('../core/campaign.js');
          const { peopleQuestion } = await import('../modes/dm/whose-people.js');
          const all = await db.list('campaigns');
          const playing = all.find((x) => x.active)?.id;
          const ids = [];
          const person = async (...args) => { const p = await campaign.writePerson(...args); ids.push(p.id); return p; };
          try {
            for (const id of ['gym-cast-a', 'gym-cast-b']) {
              // eslint-disable-next-line no-await-in-loop
              await db.put('campaigns', { ...campaign.newCampaign('Gym cast'), id });
            }
            await campaign.setActive('gym-cast-a');
            const tom = await person({ name: 'Gym Tom', want: 'Ale' });
            c.eq([tom.shown, tom.campaignId], [false, 'gym-cast-a'], 'a new person is hidden, in the campaign being played');
            const met = await person({ name: 'gym tom', where: 'The inn' }, {}, { met: true });
            c.eq([met.id, met.shown, met.want, met.where], [tom.id, true, 'Ale', 'The inn'], 'meeting them shows them');
            c.eq((await person({ name: 'Gym Tom', note: 'More' })).shown, true, 'and filing more does not hide them again');
            c.eq((await campaign.setShown(met, false)).shown, false, 'the DM can');

            await campaign.setActive('gym-cast-b');
            const other = await person({ name: 'Gym Tom' });
            c.ok(other.id !== tom.id, 'two campaigns each have a Tom');
            await db.put('npcs', { id: 'gym-old', name: 'Gym Old', disposition: 0 });
            ids.push('gym-old');
            const cast = async (id) => campaign.castOf(await db.list('npcs'), { id }).map((n) => n.id).filter((n) => ids.includes(n)).sort();
            c.eq(await cast('gym-cast-a'), [tom.id, 'gym-old'].sort(), 'each has its own people, and the older ones');
            c.eq(await cast('gym-cast-b'), [other.id, 'gym-old'].sort(), 'in both');
            c.eq((await person({ name: 'Gym Old', where: 'Here' })).id, 'gym-old', 'an older one is known by name');

            const ask = async () => peopleQuestion({ campaign: { id: 'gym-cast-b', name: 'B' }, after: () => {},
              people: (await db.list('npcs')).filter((n) => ids.includes(n.id)) });
            const wait = () => new Promise((r) => { setTimeout(r, 40); });
            (await ask()).querySelectorAll('button')[1].click();
            await wait();
            c.ok(!await ask(), 'left in every campaign, it is not asked again');
            c.ok((await cast('gym-cast-a')).includes('gym-old'), 'and they are still in both');
            await db.put('npcs', { id: 'gym-old', name: 'Gym Old', disposition: 0 });
            (await ask()).querySelector('button').click();
            await wait();
            c.ok(!await ask(), 'answered, it is not asked again');
            c.ok(!(await cast('gym-cast-a')).includes('gym-old'), 'and they are in the one it was');
            await db.del('campaigns', 'gym-cast-b');
            await campaign.listCampaigns();
            c.ok((await cast('gym-cast-a')).includes('gym-old'), 'people of a campaign that is gone are not lost');
          } finally {
            for (const id of new Set(ids)) await db.del('npcs', id).catch(() => {});   // eslint-disable-line no-await-in-loop
            await db.del('campaigns', 'gym-cast-a').catch(() => {});
            await db.del('campaigns', 'gym-cast-b').catch(() => {});
            if (playing) await campaign.setActive(playing); else await campaign.listCampaigns();
          }
        },
      },
      {
        id: 'summarise',
        title: 'The summary counts what actually happened',
        async run(c, { events }) {
          c.feature('chronicle');
          const list = [
            { type: 'kill', payload: { target: 'goblin' } },
            { type: 'kill', payload: { target: 'orc' } },
            { type: 'crit', payload: {} },
            { type: 'damage_dealt', payload: { amount: 12 } },
            { type: 'damage_taken', payload: { amount: 5 } },
            // Spending is a `purchase` priced in COPPER - that is how shop
            // mode logs it. An earlier version of this test invented a
            // "gold_spent" event and then reported the app as broken for not
            // counting it.
            { type: 'purchase', payload: { item: 'Rope', priceCp: 100 } },
            { type: 'npc_met', payload: { name: 'Dockmaster' } },
          ];
          const s = events.summarise(list);
          c.eq(s.kills, 2, 'two kills are counted as two');
          c.eq(s.crits, 1, 'one crit is counted as one');
          c.eq(s.damageDealt, 12, 'damage dealt is totalled');
          c.eq(s.damageTaken, 5, 'damage taken is totalled separately');
          c.eq(s.copperSpent, 100, 'purchases are totalled in copper');
          c.eq(s.npcsMet, 1, 'distinct NPCs are counted');
          c.eq(s.total, list.length, 'the total counts every event');
        },
      },
      {
        id: 'threads',
        title: 'Open threads are the promises with no resolution',
        run(c, { events }) {
          c.feature('chronicle', 'threads');
          // Shaped like real logged events: id, ts, summary and a threadKey.
          const ev = (id, type, what, ts) => ({
            id, type, ts, summary: what, payload: { what, threadKey: what },
          });
          const open = events.openThreads([
            ev('1', 'promise_made', 'find the sword', '2026-01-01T10:00:00Z'),
            ev('2', 'promise_made', 'pay the smith', '2026-01-01T11:00:00Z'),
            ev('3', 'promise_kept', 'pay the smith', '2026-01-02T09:00:00Z'),
          ]);
          c.ok(Array.isArray(open), 'openThreads returns a list');
          const keys = open.map((t) => t.key);
          c.ok(keys.includes('find the sword'), 'an unresolved promise stays open');
          c.ok(!keys.includes('pay the smith'), 'a kept promise is closed');

          // A row with no timestamp must not take the whole chronicle down.
          // events.jsonl is hand-editable on disk, so this is a real input.
          let survived = true;
          try {
            events.openThreads([
              { id: 'x', type: 'promise_made', payload: { what: 'undated' } },
              ev('y', 'promise_made', 'dated', '2026-01-01T10:00:00Z'),
            ]);
          } catch { survived = false; }
          c.ok(survived, 'an event with no timestamp does not crash the chronicle');
        },
      },
    ],
  },

  /* ---------------- homebrew pipeline ------------------------------ */
  {
    id: 'homebrew',
    title: 'Homebrew pipeline',
    why: 'This is the headline feature. Ingest, mapping and the emitters have '
       + 'to agree with the engine or the page it produces is decoration.',
    scenarios: [
      {
        id: 'the_sweep_takes_subclasses_only',
        title: 'Only a subclass of your own is swept as one',
        why: 'A feat, a species or a whole class lies in the same store. Swept '
           + 'as a subclass it would be a fighter with nothing in it.',
        async run(c, { sources }) {
          c.feature('homebrew', 'sweep');
          const { buildMatrix } = await import('./runner.js');
          const own = [{ id: 'gym-feat', kind: 'feat', name: 'Gym Feat' }, { id: 'gym-folk', kind: 'species', name: 'Gymfolk' },
            { id: 'gym-guard', name: 'Gym Guard', class: 'fighter', features: [] }, { id: 'gym-class', kind: 'class', name: 'Gym Class', class: 'fighter' }];
          const swept = (homebrew) => buildMatrix({ ...sources, homebrew });
          c.eq(swept(own).filter((x) => x.kind === 'homebrew').map((x) => x.name), ['Gym Guard'],
            'the one with no kind is the subclass, and the only one');
          for (const h of own.filter((x) => x.kind)) c.eq(swept([h]).length, swept([]).length, `${h.name} adds nothing to the sweep`);
        },
      },
      {
        id: 'formats',
        title: 'Every declared input format ingests',
        async run(c, { hb }) {
          c.feature('homebrew', 'ingest');
          const md = [
            '## Path of the Gym',
            '### Iron Discipline',
            'At 3rd level, you gain Resistance to Cold damage.',
            '### Heavy Hands',
            'At 6th level, your weapon attacks deal an extra 1d6 Force damage.',
          ].join('\n\n');
          const fromMd = hb.parse('markdown', md, { filename: 'gym.md' });
          c.ok(fromMd.features.length >= 2, 'markdown yields both features',
            `got ${fromMd.features.length}`);
          c.eq(fromMd.features[0].level, 3, 'the 2014 phrasing "At 3rd level" is read');

          const json = { id: 'gym-json', name: 'Gym JSON', class: 'fighter',
            desc: '#### Gym Feature\nAt 3rd level, you gain Resistance to Fire damage.' };
          const fromJson = hb.parse('open5e', json);
          c.ok(fromJson.features.length >= 1, 'open5e JSON yields a feature');

          // The plain-text adapter needs a body of real length under a
          // heading - it deliberately ignores a heading followed by a stub,
          // because in an unstructured document that is usually a caption.
          const txt = [
            'Gym Text Path',
            '',
            'Acid Skin',
            'Starting at 3rd level, your skin sloughs and reforms constantly.',
            'You gain Resistance to Acid damage, and creatures that grapple you',
            'take 1d4 Acid damage at the end of your turn.',
          ].join('\n');
          const fromTxt = hb.parse('text', txt, { filename: 'gym.txt' });
          c.ok(fromTxt.features.length >= 1, 'plain text yields a feature',
            `got ${fromTxt.features.length}`);
          c.eq(fromTxt.fidelity, 'low',
            'plain text is honestly reported as the lowest-fidelity path');
          c.ok(['low', 'medium', 'high'].includes(fromTxt.fidelity),
            'every adapter declares a fidelity');
        },
      },
      {
        id: 'mapping_to_mechanics',
        title: 'Prose becomes mechanics the engine can execute',
        async run(c, { hb, sources }) {
          c.feature('homebrew', 'mapping');
          const brew = hb.accept(hb.suggest(hb.parse('markdown', [
            '## Gym Path',
            '### Cold Blooded',
            'At 3rd level, you gain Resistance to Cold damage.',
            '### Searing Strikes',
            'At 6th level, your weapon attacks deal an extra 1d6 Fire damage.',
          ].join('\n\n'), { filename: 'g.md' })));
          brew.class = 'barbarian';

          const types = brew.features.flatMap((f) => (f.effects || []).map((e) => e.type));
          c.ok(types.includes('resistance'), 'a resistance sentence maps to a resistance');
          c.ok(types.includes('damage_rider'), 'a damage sentence maps to a rider');

          // The real test: does the ENGINE see it?
          const ch = makeChar({
            classes: [{ class: 'barbarian', level: 6, subclass: brew.id }],
          });
          const d = derive(ch, { ...sources, homebrew: [brew] });
          c.ok(d.resistances.includes('cold'),
            'the mapped resistance reaches the derived sheet');
          c.ok((d.damageRiders || []).length > 0,
            'the mapped rider reaches the derived sheet');

          // Collision precedence: a brew that shares a BUNDLED subclass id
          // must win, or the compendium's thinner copy silently shadows it.
          // That shadowing is exactly how every SRD corpus brew came to be
          // measured with empty effect lists.
          const shadow = { ...brew, id: 'path-of-the-berserker' };
          const ch2 = makeChar({
            classes: [{ class: 'barbarian', level: 6,
              subclass: 'path-of-the-berserker' }],
          });
          const d2 = derive(ch2, { ...sources, homebrew: [shadow] });
          c.ok(d2.resistances.includes('cold'),
            'on an id collision the ingested brew beats the bundled copy');
        },
      },
      {
        id: 'an_import_files_tools_as_tools',
        title: 'A tool in an imported feature is a tool and not a skill',
        why: 'Tools were filed under skills, where the sheet found no such skill, '
           + 'and "the Disguise Kit" was not found at all.',
        async run(c, { hb, sources }) {
          c.feature('homebrew', 'mapping');
          const { toolName } = await import('../homebrew/mapping.js');
          const read = (text) => hb.suggest(hb.parse('markdown', ['## Gym Path', '### Gift', text].join('\n\n'), { filename: 'g.md' }))
            .features[0].suggestions.map((s) => s.effect).filter((e) => e.type === 'proficiency')
            .map((e) => [e.kind, e.values.length ? e.values : e.choose]);
          for (const [text, want] of [
            ['You gain proficiency with the Disguise Kit.', [['tool', ['Disguise Kit']]]],
            ["You gain proficiency with thieves\u2019 tools.", [['tool', ["Thieves' Tools"]]]],
            ['You gain proficiency with the Lute.', [['tool', ['Lute']]]],
            ["You gain proficiency in Stealth and with Smith's Tools.", [['skill', ['Stealth']], ['tool', ["Smith's Tools"]]]],
            ["You gain proficiency in Stealth and Poisoner's Kit.", [['skill', ['Stealth']], ['tool', ["Poisoner's Kit"]]]],
            ['You gain proficiency in Acrobatics.', [['skill', ['Acrobatics']]]],
            ['You gain proficiency with two tools of your choice.', [['tool', 2]]],
            ['You gain proficiency with three skills of your choice.', [['skill', 3]]],
          ]) c.eq(read(text), want, text);
          const tools = sources.equipment.gear.filter((g) => g.category === 'Tools').map((g) => g.name);
          c.eq(tools.map(toolName), tools, 'every tool of the equipment list is known by the same name');
        },
      },
      {
        id: 'an_import_never_makes_a_hero_worse',
        title: 'An imported subclass adds to a hero and takes nothing away',
        why: 'A monk whose new subclass said "Unarmed Strikes deal 1d6 Force" fell '
           + 'from 1d12+5 to 1d6+0. "While you are Raging" was on all day. And '
           + '"Cone Of Cold" is no spell: it lost its level and its text.',
        async run(c, { hb, sources }) {
          c.feature('homebrew', 'mapping', 'spells');
          const mapping = await import('../homebrew/mapping.js');
          const spells = await (await import('../core/db.js')).compendium('spells');
          const read = (text, cls = 'monk') => {
            const brew = hb.accept(hb.suggest(hb.parse('markdown',
              ['## Gym Path', '### Gift', text].join('\n\n'), { filename: 'g.md' })));
            brew.class = cls;
            return brew;
          };
          const monk = (brew) => derive(makeChar({
            classes: [{ class: 'monk', level: 17, subclass: brew?.id || null }],
            abilities: { str: 10, dex: 20, con: 10, int: 10, wis: 10, cha: 16 },
          }), { ...sources, homebrew: brew ? [brew] : [] }).attacks[0];
          const own = monk(null);
          c.eq([own.damage, own.damageBonus], ['1d12', 5], 'the monk to begin with');
          const force = monk(read('At 3rd level, your Unarmed Strikes deal 1d6 Force damage.'));
          c.eq([force.damage, force.damageBonus, force.attackBonus], [own.damage, own.damageBonus, own.attackBonus],
            'a smaller die leaves them their own, and Dexterity');
          c.eq(force.damageTypes, ['force'], 'and the new kind of damage arrives');
          const old = read('x');
          old.features[0].effects = [{ type: 'unarmed_strike', die: '1d6', types: ['bludgeoning'], ability: 'str', magical: true }];
          c.eq([monk(old).damage, monk(old).attackBonus, monk(old).magical], [own.damage, own.attackBonus, true],
            'also a subclass imported before this');
          old.features[0].effects = [{ type: 'unarmed_strike', die: '2d8', types: ['force'], ability: 'cha' }];
          c.eq([monk(old).damage, monk(old).damageBonus], ['2d8', 5], 'a bigger die counts');

          const takes = (text) => read(text).features.flatMap((f) => f.effects.map((e) => e.type))
            .filter((t) => ['resistance', 'speed_grant', 'crit_range', 'ac_formula'].includes(t));
          for (const [text, want] of [
            ['While you are Raging, you have Resistance to Psychic damage.', []],
            ['For 1 minute, you gain Resistance to Fire damage and a Fly Speed equal to your Speed.', []],
            ['You burn for 1 minute. You have Resistance to Fire damage.', []],
            ['You have Resistance to Fire damage until the start of your next turn.', []],
            ['When you reach level 6, you gain Resistance to Cold damage.', ['resistance']],
            ['You have Resistance to Poison damage. While you are Raging, you growl.', ['resistance']],
            ["While you aren't wearing armor, your base AC equals 13 + your Dexterity modifier.", ['ac_formula']],
          ]) c.eq(takes(text), want, `"${text}" gives ${want.join() || 'nothing by itself'}`);
          const asked = mapping.suggestForFeature({ name: 'G', text: 'While you are Raging, you have Resistance to Psychic damage.' });
          c.eq(asked.map((s) => [s.effect.type, s.confidence]), [['resistance', 0.5]], 'but it is offered to tick');
          c.ok(asked[0].evidence.includes('While you are Raging'), 'with the reason', asked[0].evidence);

          const lost = [];
          for (const { name } of spells) {
            for (const typed of [name, name.toLowerCase(), name.toUpperCase()]) {
              const got = mapping.spellTableFrom(`| Level | Spells |\n|---|---|\n| 3 | ${typed} |`)[3]?.[0];
              if (got !== name) lost.push(`${typed} -> ${got}`);
            }
          }
          c.ok(spells.length === 339 && !lost.length, 'every spell name survives, whatever its capitals', lost.slice(0, 5).join('; '));
          old.features[0].effects = [{ type: 'always_prepared_spells', byLevel: { 3: ['Cone Of Cold', "Hunter'S Mark", 'Zap II'] } }];
          c.eq(derive(makeChar({ classes: [{ class: 'monk', level: 5, subclass: old.id }] }), { ...sources, homebrew: [old] })
            .grantedSpells.map((s) => s.name), ['Cone of Cold', "Hunter's Mark", 'Zap II'], 'also from an import made before this');
        },
      },
      {
        id: 'every_rule_offered_reaches_the_sheet',
        title: 'Every kind of rule the editor offers changes the sheet',
        why: 'A rule a DM picks from the list and that then does nothing is worse '
           + 'than none: the sheet is wrong and nobody is told.',
        async run(c, { effects, sources }) {
          c.feature('homebrew', 'effects', 'editor');
          const { begin, idleWords, readSpells, whatItHas } = await import('../homebrew/rule-form.js');
          const feature = { id: 'gift', name: 'Gift', level: 3, text: 'A gift.' };
          const brew = (...list) => ({ id: 'gym-rules', name: 'Gym Rules', class: 'fighter',
            features: [{ ...feature, effects: list }] });
          const sheet = ({ cls = 'fighter', ...toggles }, ...list) => derive(makeChar({ toggles,
            abilities: { str: 10, dex: 14, con: 10, int: 10, wis: 10, cha: 18 },
            classes: [{ class: cls, level: 5, subclass: 'gym-rules' }] }), { ...sources, homebrew: [{ ...brew(...list), class: cls }] });
          const plain = sheet({});
          const reads = { ac_bonus: (d) => d.ac, save_bonus: (d) => d.saves.wis.mod, ability_set: (d) => d.abilities.str,
            ac_formula: (d) => d.ac, unarmed_strike: (d) => [d.attacks[0].damage, d.attacks[0].damageBonus],
            ability_substitution: (d) => d.initiative, resource: (d) => d.resources.map((r) => [r.name, r.max]), action_option: (d) => d.actions, hit_effect: (d) => d.actions, self_help: (d) => d.actions,
            damage_rider: (d) => d.damageRiders, crit_range: (d) => d.critRange, resistance: (d) => d.resistances,
            immunity: (d) => d.immunities, condition_immunity: (d) => d.conditionImmunities, speed_grant: (d) => d.speeds.walk,
            proficiency: (d) => d.skills.acrobatics.mod, advantage_rule: (d) => d.advantages,
            always_prepared_spells: (d) => d.grantedSpells, roll_table: (d) => d.rollTables, toggle: (d) => d.toggles,
            trigger: (d) => d.triggers, reaction_option: (d) => d.reactions, initiative_bonus: (d) => d.initiative, extra_attacks: (d) => d.attacksPerAction,
            attack_bonus: (d) => d.attacks[0].attackBonus, damage_bonus: (d) => d.attacks[0].damageBonus, hp_bonus: (d) => d.hp.max,
            spell_dc: (d) => d.saveDcs[0].saveDc, speed_bonus: (d) => d.speeds.walk,
            half_proficiency: (d) => d.skills.arcana.mod, choice: (d) => d.choices.map((x) => x.key) };
          // Help for friends has no place on the hero's own sheet. It is played in the test fights, and it says so before and after it is picked.
          const { inert } = await import('./executable.js');
          const help = begin('friend_help', feature, whatItHas(brew(), sources)).effect;
          c.eq(effects.effectProblems(help), [], 'friend_help begins as a finished rule');
          c.eq([inert(help, null, 'written-1'), JSON.stringify(sheet({}, help).actions) === JSON.stringify(plain.actions)], [null, true], 'it is played in the fights, and changes no sheet');
          c.ok(/^The sheet does nothing with it/.test(idleWords(help, whatItHas(brew(), sources))) && /The sheet shows the words/.test(effects.EFFECT_TYPES.friend_help.hint), 'and the form and the list both say so');
          const kinds = Object.keys(effects.EFFECT_TYPES).filter((t) => t !== 'narrative_only' && t !== 'friend_help');
          c.eq(kinds.filter((t) => !reads[t]), [], 'each other kind has a place on the sheet to look at');
          for (const type of kinds) {
            const have = whatItHas({ ...brew({ type: 'roll_table', name: 'T', die: 'd1', entries: [{ n: 1, text: 'x' }] }), class: /^(?:spell_dc|hit_effect)$/.test(type) ? 'wizard' : 'fighter' }, sources);
            const { effect } = begin(type, feature, have);
            if (type === 'roll_table') Object.assign(effect, { die: 'd1', entries: [{ n: 1, text: 'x' }] });
            if (type === 'extra_attacks') effect.value = 3;           // a fighter of level 5 has two
            if (/^(?:attack|damage)_bonus$/.test(type)) delete effect.weapons;   // this hero has only fists
            if (type === 'ability_substitution') Object.assign(effect, { replace: 'dex', with: 'cha', scope: ['initiative'] });
            c.eq(effects.effectProblems(effect), [], `${type} begins as a finished rule`);
            c.eq(idleWords(effect, have), null, `${type}: and nothing says it is idle`);
            // A save DC of spells is seen on somebody who casts.
            const on = /^(?:spell_dc|hit_effect)$/.test(type) ? { cls: 'wizard' } : {};
            c.ok(JSON.stringify(reads[type](sheet(on, effect))) !== JSON.stringify(reads[type](on.cls ? sheet(on) : plain)), `${type} changes the sheet`);
          }
          for (const e of [{ type: 'proficiency', kind: 'language', values: ['Elvish'] },
            { type: 'trigger', on: 'nat_save', natRange: [1] }, { type: 'resistance', types: ['cold'], requiresToggle: 'gone:on' }]) {
            c.ok(Boolean(idleWords(e, whatItHas(brew(), sources))), `${e.type} that does nothing says so`);
          }

          const stance = { type: 'toggle', name: 'Storm', key: 'storm', default: 'calm',
            options: [{ key: 'calm', label: 'Calm' }, { key: 'wild', label: 'Wild' }] };
          const cold = { type: 'resistance', types: ['cold'], requiresToggle: 'storm:calm' };
          c.eq(sheet({}, stance, cold).resistances, ['cold'], 'a stance nobody pressed stands at its default');
          c.eq(sheet({ storm: 'wild' }, stance, cold).resistances, [], 'and the rule waits when it is changed');

          const swap = (scope, replace = 'wis') => ({ type: 'ability_substitution', replace, with: 'con', scope });
          const as = (cls, ...list) => whatItHas({ ...brew(...list), class: cls }, sources);
          c.eq(idleWords(swap(['unarmored_defense']), as('fighter')), 'No armour class without armour here uses Wisdom, so this changes nothing',
            'a class without such an armour class says so');
          c.ok(/for Unarmored Defense this changes nothing/.test(idleWords(swap(['unarmored_defense', 'save_dc']), as('fighter'))), 'and what does count is not denied');
          c.eq([idleWords(swap(['unarmored_defense']), as('monk')), idleWords(swap(['save_dc']), as('fighter')),
            idleWords(swap(['unarmored_defense']), as('fighter', { type: 'ac_formula', base: 10, ability: 'dex', secondAbility: 'wis' }))],
          [null, null, null], 'a monk has one, a save DC needs none, and the subclass may bring its own');

          // Tools are offered as soon as the sheet lists them, and not before.
          const tool = { type: 'proficiency', kind: 'tool', values: ['Lute'] };
          c.eq(idleWords(tool, whatItHas(brew(), sources)) === null, Array.isArray(plain.tools), 'a tool is offered when the sheet lists tools');

          const priced = { type: 'damage_rider', trigger: 'on_hit', dice: '1d6', cost: { resource: 'Embers', amount: 1 } };
          c.ok(/^There is no pool called Embers/.test(idleWords(priced, whatItHas(brew(), sources))) && idleWords(priced, whatItHas(brew({ type: 'resource', name: 'Embers', max: '3', recharge: 'long' }), sources)) === null && /no save DC/.test(idleWords({ type: 'spell_dc', value: 1 }, whatItHas(brew(), sources))), 'a price with no pool and a DC nobody has say so, and a price that is taken does not');
          c.eq(readSpells('3: magic missile, Shield\n5 fireball').byLevel, { 3: ['Magic Missile', 'Shield'], 5: ['Fireball'] }, 'spells by level');
          c.ok(Boolean(readSpells('Shield').wrong), 'a line without a level is refused');
        },
      },
      {
        id: 'the_sheet_honours_all_that_the_form_can_say',
        title: 'Any number on the d20, any way of moving, and disadvantage',
        why: 'The form had to say that the sheet knew only a natural 1, only '
           + 'walking and only advantage.',
        async run(c, { effects, sources }) {
          c.feature('homebrew', 'effects', 'attacks');
          const { idleWords, readNumbers, whatItHas } = await import('../homebrew/rule-form.js');
          const { otherSpeeds } = await import('../core/derive.js');
          const { sheetHtml, sheetJson } = await import('../homebrew/sheet.js');
          const table = { type: 'roll_table', name: 'Luck', die: 'd1', entries: [{ n: 1, text: 'a coin' }] };
          const brew = (cls, ...list) => ({ id: 'gym-says', name: 'Gym Says', class: cls,
            features: [{ id: 'gift', name: 'Gift', level: 3, text: 'A gift.', effects: list }] });
          const hero = (cls, list, more = {}) => derive(makeChar({ classes: [{ class: cls, level: 5, subclass: 'gym-says' }], ...more }),
            { ...sources, homebrew: [brew(cls, ...list)] });
          const always = (n) => ({ die: (sides) => Math.min(n, sides) });
          const have = whatItHas(brew('fighter', table), sources);
          const says = (e) => c.eq([effects.effectProblems(e), idleWords(e, have)], [[], null], `no excuse for ${effects.describeEffect(e)}`);

          for (const [natRange, want] of [[[1, 2], [1, 2]], [[2], [2]], [[20], [20]], [undefined, [1]]]) {
            const rule = { type: 'trigger', on: 'nat_roll', ...(natRange && { natRange }), rollTable: 'Luck' };
            says(rule);
            const d = hero('wizard', [table, rule]);
            const bolt = { name: 'Bolt', kind: 'attack', times: 1, toHit: 5, dice: '1d10', type: 'fire', note: '' };
            const swing = [];
            const cast = [];
            for (let n = 1; n <= 20; n += 1) {
              const hit = heroacts.rollAttack({ ...d.attacks[0], damage: '1d1' }, d, { rng: always(n) });
              if (hit.told.length) swing.push(n);
              if (hit.told.length !== hit.events.filter((e) => e.type === 'homebrew_trigger').length) swing.push(`${n} untold`);
              if (spellcast.rollSpell(bolt, d, { rng: always(n) }).told.length) cast.push(n);
            }
            c.eq(swing, want, `an attack sets it off on ${want}`);
            c.eq(cast, want, `and so does a spell attack, on ${want}`);
          }
          c.eq(['1, 2', '1-3', '2 or 1', '20', '5-2', 'one'].map(readNumbers), [[1, 2], [1, 2, 3], [1, 2], [20], [NaN], [NaN]], 'numbers as typed');
          for (const natRange of [[], [NaN], [0], [21], [1.5]]) {
            c.eq(effects.effectProblems({ type: 'trigger', on: 'nat_roll', natRange }).map((p) => p.field), ['natRange'], `${natRange} is no face of a d20`);
          }

          const wings = [{ type: 'speed_grant', mode: 'fly', value: 'equal' }, { type: 'speed_grant', mode: 'burrow', value: 15 }];
          wings.forEach(says);
          c.eq(otherSpeeds(hero('fighter', wings)), ['fly 30', 'burrow 15'], 'flying as far as walking, and a number');
          c.eq(otherSpeeds(hero('fighter', [])), [], 'nothing for a hero who only walks');
          const [with_, without] = [brew('fighter', ...wings), brew('fighter')];
          c.ok(/fly 30<.*burrow 15</s.test(sheetHtml(with_, 5, sources)) && !/fly|burrow/.test(sheetHtml(without, 5, sources)), 'on the printed sheet');
          c.eq([with_, without].map((b) => sheetJson(b, 5, sources).otherSpeeds), [['fly 30', 'burrow 15'], []], 'and in what the PDF is made of');
          const dragon = (level, on) => derive(makeChar({ species: 'dragonborn', classes: [{ class: 'fighter', level }],
            toggles: on ? { 'draconic-flight': 'on' } : {} }), sources);
          c.eq([dragon(5), dragon(5, true), dragon(4, true)].map(otherSpeeds), [[], ['fly 30'], []], 'a dragonborn flies from level 5, with the wings out');
          c.eq([4, 5].map((n) => dragon(n).toggles.length), [0, 1], 'and has no such stance before');

          const rule = (mode, on) => ({ type: 'advantage_rule', mode, on });
          const both = hero('fighter', [rule('advantage', 'Stealth checks'), rule('disadvantage', 'Persuasion checks')]);
          says(rule('disadvantage', 'Persuasion checks'));
          c.eq([both.advantages, both.disadvantages].map((l) => l.map((a) => a.on)), [['Stealth checks'], ['Persuasion checks']], 'each in its own list');
          const init = (...modes) => { const d = hero('fighter', modes.map((m) => rule(m, 'Initiative'))); return [d.initiativeAdvantage, d.initiativeDisadvantage]; };
          c.eq([init('advantage'), init('disadvantage'), init('advantage', 'disadvantage')], [[true, false], [false, true], [true, true]], 'and Initiative is rolled that way');
          c.eq(init(undefined), [true, false], 'an older rule that does not say is advantage');
          c.eq(['initiative rolls', 'Initiative roll', ' your Initiative checks ', 'Dexterity checks', 'saves after initiative'].map((on) => hero('fighter', [rule('advantage', on)]).initiativeAdvantage),
            [true, true, true, true, false], 'however Initiative is written, and as the Dexterity check it is');
        },
      },
      {
        id: 'a_formula_is_refused_or_works',
        title: 'What the editor says about a formula is what the sheet does with it',
        async run(c, { effects }) {
          c.feature('homebrew', 'effects', 'editor');
          const ctx = { level: 6, proficiencyBonus: 3, abilities: { cha: 18 } };
          for (const [f, want] of [['level', 6], ['pb + cha', 7], ['level / 2', 3], ['(pb+1)*2', 8], ['3', 3], ['-1 + pb', 2]]) {
            c.eq(effects.formulaProblem(f), null, `"${f}" is taken`);
            c.eq(effects.resolveFormula(f, ctx), want, `and is ${want}`);
          }
          for (const f of ['strenght', 'pb +', '1/0', 'pb pb', '3 4', '2cha', 'level; alert(1)', '(pb', '//', '2**3', 'd6']) {
            c.ok(Boolean(effects.formulaProblem(f)), `"${f}" is refused`);
          }
          const dice = (d) => effects.validateEffect({ type: 'damage_rider', trigger: 'on_hit', dice: d }).length;
          c.eq(['1d6', '2d8+2', '1d4 + 1d6', 'sneakAttackDice'].map(dice), [0, 0, 0, 0], 'dice');
          c.eq(['d', '2d', '0d6', '1d0', 'six', '1d6+'].map(dice), [1, 1, 1, 1, 1, 1], 'and what is none');
        },
      },
      {
        id: 'what_a_person_decided_stays',
        title: 'A rule set by hand outlives a new guess, and a balanced number can go back',
        async run(c, { hb }) {
          c.feature('homebrew', 'mapping', 'editor');
          const rules = await import('../homebrew/rules.js');
          const page = () => hb.parse('markdown', ['## Gym Path', '### Cold Skin', 'At 3rd level, you gain Resistance to Cold damage.',
            '### Searing Strikes', 'At 6th level, your weapon attacks deal an extra 1d6 Fire damage.'].join('\n\n'), { filename: 'g.md' });
          const first = rules.stage(page());
          const old = hb.accept(hb.suggest(page()));
          c.eq(rules.finished(first).features.map((f) => f.mappingStatus), ['auto', 'auto'], 'nobody decided anything yet');

          const again = rules.reopen(old);
          c.ok(!rules.anyChange(again), 'opened and not touched is no change');
          c.eq(rules.mergedInto(old, again), old, 'and saving it writes the record as it was');
          const [skin] = again.features[0].suggestions;
          skin.effect = { type: 'resistance', types: ['fire'] };
          const saved = rules.mergedInto(old, again);
          c.eq(saved.features.map((f) => [f.mappingStatus, f.effects[0].type]), [['hand', 'resistance'], ['auto', 'damage_rider']], 'one was decided');
          again.features[0].suggestions.push({ effect: { type: 'crit_range', range: 19 }, own: true, on: true });
          const landed = rules.mergedInto(old, again);
          c.eq(rules.mergedInto(landed, again), landed, 'a save that landed and was sent again does nothing twice');
          c.eq(rules.reopen(saved).features[0].suggestions[0].guess.types, ['cold'], 'the guess is kept beside it');
          c.eq(rules.finished(rules.stage(page(), saved)).features[0].effects, saved.features[0].effects, 'the same page again leaves it');
          c.eq(rules.mergedInto(saved, rules.stage(page())).features[0].effects, saved.features[0].effects, 'also when it was decided after the reading');
          const other = page();
          other.features = other.features.slice(1);
          c.eq(rules.stage(other, saved)._lost, ['Cold Skin'], 'a feature that is gone is named');

          const bench = rules.reopen(saved);
          const variant = structuredClone(hb.accept(bench));
          variant.features[1].effects[0].dice = '1d4';
          const kept = rules.mergedInto(saved, rules.withBalance(bench, { variant, applied: [{ at: { featureIndex: 1, effectIndex: 0, path: 'dice' } }] }));
          c.eq([kept.features[1].effects[0].dice, kept.features[1].effects[0].ownNumbers, kept.features[1].mappingStatus],
            ['1d4', { dice: '1d6' }, 'auto'], 'balanced, with the own number beside it, and nobody\'s decision');
          c.eq(bench.features[1].suggestions[0].effect.dice, '1d6', 'the bench is as it was, for a save that fails');
          c.eq(rules.balancedNumbers(kept).map((n) => [n.feature, n.now, n.own]), [['Searing Strikes', '1d4', '1d6']], 'what changed is told');
          c.ok(rules.same(rules.withOwnNumbers(kept), saved), 'and going back is all the way back');
          const twice = rules.reopen(kept);
          const lower = structuredClone(hb.accept(twice));
          lower.features[1].effects[0].dice = '1d8';
          c.eq(rules.withBalance(twice, { variant: lower, applied: [{ at: { featureIndex: 1, effectIndex: 0, path: 'dice' } }] })
            .features[1].suggestions[0].effect.ownNumbers, { dice: '1d6' }, 'balanced twice, the first number is still the own one');
          const was = kept.features[1].effects[0];
          c.eq(rules.settleNumbers(was, { ...was, dice: '3d6' }).ownNumbers, undefined, 'a number set by hand is one\'s own');
          c.eq(rules.settleNumbers(was, { ...was, damageType: 'cold' }).ownNumbers, { dice: '1d6' }, 'another word changed leaves it');
        },
      },
      {
        id: 'executable_registry',
        title: 'The executable registry is honest about what runs, per reaction',
        async run(c, { hb, exec }) {
          c.feature('homebrew', 'coverage', 'reactions');
          // Two reactions, one on each side of the bounded model: Riposte
          // triggers on a MISS - a bucket the loop does not dispatch - and
          // must land inert with the reason naming that bucket; the halve-
          // on-hit runs. The old set-membership invariant cannot survive
          // per-instance verdicts, so this scenario grew instance eyes.
          const brew = hb.accept(hb.suggest(hb.parse('markdown', [
            '## Gym Reactions',
            '### Riposte',
            'At 3rd level, when a creature misses you with a melee attack, you can '
            + 'use your Reaction to strike back.',
            '### Stone Skin',
            'At 6th level, when an attacker hits you with a weapon attack, you '
            + 'can use your reaction to halve the damage that you take.',
          ].join('\n\n'), { filename: 'r.md' })));
          const split = exec.executableSplit(brew);
          c.ok(split.counts.total > 0, 'the split sees the brew\'s effects');
          c.eq(split.executed.reaction_option, 1, 'the supported reaction runs');
          c.eq(split.inert.reaction_option, 1, 'the unsupported one does not');
          c.ok(/missed_by_attack/.test(split.reasons.reaction_option || ''),
            'and the reason names the unmodelled trigger',
            split.reasons.reaction_option);
          for (const t of Object.keys(split.executed)) {
            if (t === 'reaction_option') continue;
            c.ok(exec.EXECUTABLE.has(t), `${t} is genuinely in the executable set`);
          }
          for (const t of Object.keys(split.inert)) {
            if (t === 'reaction_option') continue;
            c.ok(!exec.EXECUTABLE.has(t), `${t} is correctly reported as inert`);
          }
        },
      },
      {
        id: 'reaction_classifier',
        title: 'Reaction triggers and responses classify from their own sentences',
        async run(c, { hb }) {
          c.feature('homebrew', 'reactions');
          // Verbatim corpus phrasings - the review artifact for the
          // sentence-window classifier. One brew, one feature each.
          const md = [
            '## Gym Reaction Corpus',
            '### Retaliation',
            'At 3rd level, when you take damage from a creature that is within '
            + '5 feet of you, you can use your reaction to make a melee weapon '
            + 'attack against that creature.',
            '### Jester Style',
            'At 3rd level, when an attacker that you can see hits you with a '
            + 'weapon attack, you can use your reaction to halve the damage '
            + 'that you take.',
            '### Fight for Every Step',
            'At 6th level, when you take damage from a melee attack, you can '
            + 'use your reaction to brace yourself, reducing the damage you '
            + 'take from the attack by 1d6.',
            '### Adaptive Shroud',
            'At 6th level, when you take damage, you can use your reaction to '
            + 'gain resistance to the triggering damage type until the start '
            + 'of your next turn.',
            '### Stormshield',
            'At 6th level, when you take lightning or thunder damage, you can '
            + 'use your reaction to gain resistance to lightning and thunder '
            + 'damage until the end of your next turn.',
            '### Feline Reflexes',
            'At 3rd level, when a creature you can see misses you with an '
            + 'attack, you can use your reaction to take the Dodge action.',
            '### Cutting Words',
            'At 3rd level, when a creature that you can see within 60 feet of '
            + 'you makes an attack roll, an ability check, or a damage roll, '
            + 'you can use your reaction to expend one use of your inspiration.',
            '### Deflect Strike',
            'At 7th level, when an ally you can see within 30 feet is hit by '
            + 'a melee attack, you can use your reaction to reduce the damage '
            + 'by 1d10.',
            '### Improved Feline Reflexes',
            'At 11th level, when you take no damage after succeeding on a '
            + 'Dexterity saving throw against an effect, you can use your '
            + 'reaction to move away.',
          ].join('\n\n');
          const brew = hb.accept(hb.suggest(hb.parse('markdown', md,
            { filename: 'rx.md' })));
          const rx = (name) => (brew.features.find((f) => f.name === name)
            ?.effects || []).find((e) => e.type === 'reaction_option');

          const pin = (name, trigger, respKind) => {
            const e = rx(name);
            c.ok(!!e, `${name} maps as a reaction`);
            if (!e) return null;
            c.eq(e.trigger, trigger, `${name} trigger is ${trigger}`);
            if (respKind) {
              c.eq(e.response?.kind, respKind, `${name} response is ${respKind}`);
            }
            return e;
          };
          pin('Retaliation', 'takes_damage', 'counterattack');
          const jester = pin('Jester Style', 'hit_by_attack', 'reduce_damage');
          c.ok(jester?.response?.halve === true, 'Jester Style halves');
          // Only a melee attack is answered, and no fight here knows a near blow from a far one: a reminder.
          const brace = pin('Fight for Every Step', 'other', 'reduce_damage');
          c.eq(brace?.response?.dice, '1d6', 'Fight for Every Step reduces by 1d6');
          const shroud = pin('Adaptive Shroud', 'takes_damage', 'reduce_damage');
          c.ok(shroud?.response?.resist === true, 'Adaptive Shroud grants resistance');
          const storm = pin('Stormshield', 'takes_damage', 'reduce_damage');
          c.same(storm?.damageTypes, ['lightning', 'thunder'],
            'Stormshield only fires on its own damage types');
          pin('Feline Reflexes', 'missed_by_attack', null);
          pin('Cutting Words', 'roll_made', null);
          pin('Deflect Strike', 'ally_damaged', null);
          const neg = rx('Improved Feline Reflexes');
          c.eq(neg?.trigger, 'other',
            '"take NO damage" is the negation guard, not takes_damage');
        },
      },
      {
        id: 'action_payloads',
        title: 'Feature payloads parse: what an action does, not just that it exists',
        async run(c, { hb }) {
          c.feature('homebrew', 'reactions', 'payloads');
          const brew = hb.accept(hb.suggest(hb.parse('markdown', [
            '## Gym Payloads',
            '### Hard Shove',
            'At 3rd level, as a Bonus Action, you can force a creature within '
            + '30 feet to make a Wisdom saving throw. On a failure it is '
            + 'pushed 15 feet and has the Frightened condition.',
            '### Nova Burst',
            'At 5th level, as a Magic action, each creature within 10 feet of '
            + 'you must make a Dexterity saving throw, taking 2d6 fire damage '
            + 'on a failure.',
          ].join('\n\n'), { filename: 'pl.md' })));
          const eff = (name) => (brew.features.find((f) => f.name === name)
            ?.effects || []).find((e) => e.type === 'action_option');

          const shove = eff('Hard Shove');
          c.ok(!!shove, 'Hard Shove maps as an action');
          c.same(shove?.conditions, ['frightened'], 'the condition is named');
          c.eq(shove?.forcedMove, 15, 'the push distance is parsed');
          c.ok(!shove?.aoe, 'a single-target action is not an aoe');

          const nova = eff('Nova Burst');
          c.ok(!!nova, 'Nova Burst maps as an action');
          c.ok(nova?.aoe === true, 'each-creature phrasing is an aoe');
          c.eq(nova?.expectedDamage, 7, '2d6 averages to 7, deterministically');
        },
      },
      {
        id: 'dangling_costs',
        title: 'An action costing a resource nobody grants is reported',
        async run(c, { exec, sources }) {
          c.feature('homebrew', 'coverage');
          const brew = {
            id: 'gym-dangle', name: 'Dangler', class: 'fighter', ruleset: '2024',
            features: [{
              id: 'f1', name: 'Costly', level: 3, text: 'Spend 1 Vigour.',
              effects: [{ type: 'action_option', name: 'Costly', action: 'bonus',
                cost: { resource: 'Vigour', amount: 1 } }],
            }],
          };
          const d = derive(makeChar({
            classes: [{ class: 'fighter', level: 5, subclass: 'gym-dangle' }],
          }), { ...sources, homebrew: [brew] });
          const dangling = exec.danglingCosts(d);
          c.ok(dangling.length === 1, 'the unfunded cost is caught',
            JSON.stringify(dangling));
          c.ok(dangling[0]?.resource === 'Vigour', 'it names the missing resource');
        },
      },
      {
        id: 'emitters_agree',
        title: 'Every emitted format reports the same numbers as the engine',
        async run(c, { hb, sources }) {
          c.feature('homebrew', 'emitters', 'sheet');
          const brew = hb.accept(hb.suggest(hb.parse('markdown', [
            '## Gym Emit', '### Tough', 'At 3rd level, you gain Resistance to Cold damage.',
          ].join('\n\n'), { filename: 'e.md' })));
          brew.class = 'fighter';

          const level = 8;
          const data = hb.sheetData(brew, level, sources);
          const json = hb.sheetJson(brew, level, sources);
          const html = hb.sheetHtml(brew, level, sources);

          c.eq(json.ac, data.derived.ac, 'JSON AC matches the derived AC');
          // sheetJson emits hp as a plain number (the maximum), not an object.
          c.eq(json.hp, data.derived.hp.max,
            'JSON max HP matches the derived max HP');
          c.eq(json.proficiencyBonus, data.derived.proficiencyBonus,
            'JSON proficiency bonus matches the engine');
          c.eq(json.attacks.length, data.derived.attacks.length,
            'JSON lists every attack the engine derived');
          c.ok(html.includes(String(data.derived.ac)),
            'the HTML sheet prints the derived AC');
          c.ok(html.includes(String(data.derived.hp.max)),
            'the HTML sheet prints the derived max HP');
          c.ok(html.includes(brew.name), 'the HTML sheet is about the right subclass');

          const page = hb.emitHtml({ brew, coverage: { features: 1, live: 1 } });
          c.ok(page.includes('<!doctype html>') || page.includes('<!DOCTYPE html>'),
            'the emitted page is a complete document');
          c.ok(!/https?:\/\/(?!github\.com|creativecommons|www\.dndbeyond)/.test(
            page.replace(/<!--[\s\S]*?-->/g, '')),
          'the emitted page makes no external requests');
        },
      },
    ],
  },

  /* ---------------- combat engine ---------------------------------- */
  {
    id: 'combat',
    title: 'Combat engine',
    why: 'Attacks, crits, death saves and rests are the rules the app is '
       + 'trusted to get right. A wrong crit rule silently changes every '
       + 'balance number this project reports.',
    scenarios: [
      {
        id: 'castable_now',
        title: 'A spell is offered only when a slot could actually cast it',
        run(c, { engine }) {
          c.feature('combat', 'spells', 'slots');
          // The upcast rule, which the act bar asks BEFORE drawing a button
          // and castSpell asks when spending one. They were two copies of
          // this loop; a spell offered with no slot it can use is a button
          // whose only job is to answer "no slot high enough is left".
          const sc = (slotState) => ({ slots: [4, 3, 2], slotState });

          // Level 1 spent: a level 1 spell upcasts into the level 2 slot.
          c.eq(engine.slotForSpell(sc({ 1: 4, 2: 0, 3: 0 }), 1), 2,
            'a level 1 spell upcasts when its own slots are gone');
          c.eq(engine.slotForSpell(sc({ 1: 4, 2: 0, 3: 0 }), 3), 3,
            'and a level 3 spell still has its own');

          // Only level 1 left: nothing above it can be cast at all.
          c.eq(engine.slotForSpell(sc({ 1: 3, 2: 3, 3: 2 }), 1), 1,
            'a level 1 spell uses the level 1 slot it has');
          c.eq(engine.slotForSpell(sc({ 1: 3, 2: 3, 3: 2 }), 3), null,
            'a level 3 spell with only a level 1 slot left is NOT castable');

          // Nothing left: every levelled spell is out.
          const dry = sc({ 1: 4, 2: 3, 3: 2 });
          c.eq(engine.slotForSpell(dry, 1), null, 'no slots left, level 1 out');
          c.eq(engine.slotForSpell(dry, 3), null, 'no slots left, level 3 out');

          // Cantrips never consult this, and neither does a caster without
          // slots - both must answer null rather than throw.
          c.eq(engine.slotForSpell(sc({}), 0), null, 'level 0 is not a slot question');
          c.eq(engine.slotForSpell(null, 1), null, 'a non-caster does not crash');
          c.eq(engine.slotForSpell({ slots: [], slotState: {} }, 1), null,
            'a caster with no slot table is not offered levelled spells');
        },
      },
      {
        id: 'pact_magic',
        title: 'A warlock\'s slots are spent, and a short rest brings them back',
        why: 'The app counted them and refused to cast with them: "Pact Magic is '
           + 'not modelled yet - spend it narratively".',
        run(c, { sources, engine }) {
          c.feature('combat', 'spells', 'slots', 'pact-magic');
          const hero = (classes, more = {}) => makeChar({ classes, ...more });
          const lock = (level) => derive(hero([{ class: 'warlock', level }]), sources).spellcasting;
          const prog = sources.classes.find((x) => x.id === 'warlock').progression;
          const col = (n) => prog.slice(1).map((r) => Number(r[prog[0].indexOf(n)]));
          const all = Array.from({ length: 20 }, (_, i) => lock(i + 1));
          c.eq(all.map((s) => s.pact.n), col('Spell Slots'), 'levels 1 to 20: how many, as printed');
          c.eq(all.map((s) => s.pact.lvl), col('Slot Level'), 'and of what level');
          c.eq(all.every((s) => s.slots.length === 0), true, 'and no ordinary slots');

          // Play it: level 5 has two slots of level 3.
          let ch = hero([{ class: 'warlock', level: 5 }]);
          const d = () => derive(ch, sources);
          const cast = (level, how) => {
            const { error, events, ...state } = engine.useSlot(ch, d(), level, how);
            if (!error) ch = { ...ch, ...state };
            return error || engine.pactLeft(d().spellcasting);
          };
          c.eq(engine.pickSlot(d().spellcasting, 1), { level: 3, pact: true }, 'a level 1 spell goes at level 3');
          c.eq(engine.slotForSpell(d().spellcasting, 4), null, 'a level 4 spell does not go at all');
          c.eq([cast(3), cast(3)], [1, 0], 'two casts');
          c.ok(/no/.test(cast(3)), 'a third is refused');
          c.eq(engine.slotForSpell(d().spellcasting, 1), null, 'and not offered');
          ch = { ...ch, ...engine.shortRest(ch, d()).patch };
          c.eq(cast(3), 1, 'after a short rest there are two again');
          ch = { ...ch, ...engine.longRest(ch, d()).patch };
          c.eq(engine.pactLeft(d().spellcasting), 2, 'and after a long one');

          // Magical Cunning: half, rounded up, once a long rest.
          c.ok(engine.useRecovery(ch, d(), 'Magical Cunning').error, 'nothing spent, so it is not wasted');
          cast(3); cast(3);
          const rite = engine.useRecovery(ch, d(), 'Magical Cunning');
          ch = { ...ch, ...rite.patch };
          c.eq(engine.pactLeft(d().spellcasting), 1, 'one of two back');
          ch = { ...ch, ...engine.shortRest(ch, d()).patch };
          c.ok(engine.useRecovery(ch, d(), 'Magical Cunning').error, 'a short rest does not bring the rite back');
          ch = hero([{ class: 'warlock', level: 20 }], { pactUsed: 4 });
          c.eq(engine.useRecovery(ch, d(), 'Magical Cunning').patch.pactUsed, 0, 'a level 20 warlock gets all four');

          // Warlock 3 / wizard 3: 2 pact slots of level 2, beside 4 and 2.
          ch = hero([{ class: 'warlock', level: 3 }, { class: 'wizard', level: 3 }]);
          let sc = d().spellcasting;
          c.eq([sc.slots, sc.pact.n, sc.pact.lvl], [[4, 2], 2, 2], 'both kinds, each by its own class');
          c.eq([engine.pickSlot(sc, 1), engine.pickSlot(sc, 2)],
            [{ level: 1, pact: false }, { level: 2, pact: true }], 'lowest first, and the pact slot on a tie');
          cast(2, { pact: true }); cast(1, { pact: false }); cast(2, { pact: false });
          c.eq([ch.pactUsed, ch.slotState], [1, { 1: 1, 2: 1 }], 'each kind counts its own');
          ch = { ...ch, ...engine.shortRest(ch, d()).patch };
          c.eq([ch.pactUsed, ch.slotState], [0, { 1: 1, 2: 1 }], 'a short rest gives back only the pact slots');
          cast(2, { pact: true }); cast(2, { pact: true });
          sc = d().spellcasting;
          c.eq(engine.pickSlot(sc, 2), { level: 2, pact: false }, 'pact spent: the wizard\'s slot does');
          c.ok(engine.useSlot(ch, d(), 2, { pact: true }).error, 'and asking for a pact slot is refused');
        },
      },
      {
        id: 'half_casters_round_up',
        title: 'Paladins and rangers have the slots their own table says',
        why: 'Half their level was rounded down, the 2014 rule: a level 1 paladin '
           + 'had none, and at every odd level they were one step behind.',
        run(c, { sources }) {
          c.feature('combat', 'slots');
          const slots = (...classes) => derive(makeChar({
            classes: classes.map(([k, level]) => ({ class: k, level })) }), sources).spellcasting.slots;
          for (const cls of sources.classes.filter((x) => x.spellList.length && x.id !== 'warlock')) {
            const prog = cls.progression;
            const from = prog[0].findIndex((h) => /Slots per/.test(h));
            const rows = prog.slice(2).map((r) => r.slice(from).map(Number).filter((n) => n > 0));
            c.eq(rows.map((_, i) => slots([cls.id, i + 1])), rows, `${cls.id}: levels 1 to 20 as printed`);
          }
          c.eq(slots(['ranger', 4], ['sorcerer', 3]), [4, 3, 2], 'the SRD\'s own example counts as level 5');
          c.eq(slots(['paladin', 1], ['ranger', 1]), [3], 'rounded for each class, not on the sum');
        },
      },
      {
        id: 'a_short_rest_gives_one_back',
        title: 'What a short rest gives back is what the feature says',
        run(c, { sources, engine }) {
          c.feature('combat', 'rests', 'resources');
          const after = (cls, level, name, more = {}) => {
            const ch = makeChar({ classes: [{ class: cls, level, subclass: null }],
              resourceState: { [name]: 0 }, ...more });
            const rested = { ...ch, ...engine.shortRest(ch, derive(ch, sources)).patch };
            const r = derive(rested, sources).resources.find((x) => x.name === name);
            return `${r.current}/${r.max}`;
          };
          c.eq([after('barbarian', 3, 'Rage'), after('fighter', 4, 'Second Wind'),
            after('cleric', 6, 'Channel Divinity'), after('druid', 6, 'Wild Shape')],
          ['1/3', '1/3', '1/3', '1/3'], 'one use of these');
          c.eq([after('monk', 5, 'Focus Points'), after('fighter', 2, 'Action Surge')], ['5/5', '1/1'], 'all of these');
          const cha = { abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 16 } };
          c.eq([after('bard', 4, 'Bardic Inspiration', cha), after('bard', 5, 'Bardic Inspiration', cha)],
            ['0/3', '3/3'], 'inspiration only from level 5');
          c.eq(['paladin', 'paladin'].map((k, i) => derive(makeChar({ classes: [{ class: k, level: [10, 11][i] }] }),
            sources).resources.find((r) => r.name === 'Channel Divinity').max), [2, 3], 'a paladin has fewer than a cleric');
          const two = derive(makeChar({ classes: [{ class: 'cleric', level: 2 }, { class: 'paladin', level: 3 }] }), sources);
          c.eq(two.resources.filter((r) => /Channel/.test(r.name)).map((r) => r.name),
            ['Channel Divinity', 'Channel Divinity (Paladin)'], 'two classes, two pools');

          // Arcane Recovery: half the wizard level, rounded up, highest first.
          const wiz = makeChar({ classes: [{ class: 'wizard', level: 5 }], slotState: { 1: 4, 2: 1, 3: 0 } });
          const got = engine.useRecovery(wiz, derive(wiz, sources), 'Arcane Recovery');
          c.eq(got.patch.slotState, { 1: 3, 2: 0, 3: 0 }, 'three levels of slots: a 2 and a 1');
          c.eq(got.patch.resourceState, { 'Arcane Recovery': 0 }, 'once');
        },
      },
      {
        id: 'attack_resolution',
        title: 'Attack rolls hit, miss, crit and fumble by the book',
        run(c, { engine }) {
          c.feature('combat', 'attacks');
          const atk = { name: 'Longsword', attackBonus: 5, damage: '1d8',
            damageBonus: 3, damageTypes: ['slashing'] };
          // Force each outcome with a stub rng rather than rolling until it
          // happens - a test that waits for a 20 is a test that is sometimes
          // a different test. rollDie() only ever calls rng.die(sides).
          const fixed = (n) => ({ die: () => n, int: () => n - 1, float: () => 0.5,
            pick: (a) => a[0], stream() { return this; } });
          // The target is an OBJECT carrying ac, not a bare number.
          const crit = engine.resolveAttack(atk, { target: { ac: 10 }, rng: fixed(20) });
          c.ok(crit.crit, 'a natural 20 is a critical hit');
          c.ok(crit.hit, 'a critical hit hits regardless of AC');
          c.ok(crit.total > 0, 'a hit deals damage');

          const fumble = engine.resolveAttack(atk, { target: { ac: 1 }, rng: fixed(1) });
          c.ok(fumble.fumble, 'a natural 1 is a fumble');
          c.ok(!fumble.hit, 'a fumble misses even against AC 1');
          c.eq(fumble.total, 0, 'a miss deals no damage');

          const normal = engine.resolveAttack(atk, { target: { ac: 30 }, rng: fixed(10) });
          c.ok(!normal.hit, 'a 10 + 5 does not beat AC 30');
          c.ok(crit.events.some((e) => e.type === 'crit'),
            'a critical hit emits a crit event for the chronicle');
        },
      },
      {
        id: 'expected_damage_monotonic',
        title: 'Expected damage falls as target AC rises',
        run(c, { engine }) {
          c.feature('combat');
          const atk = { attackBonus: 5, damage: '1d8', damageBonus: 3 };
          const easy = engine.expectedDamage(atk, 10);
          const hard = engine.expectedDamage(atk, 20);
          c.ok(easy > hard, 'higher AC means less expected damage',
            `AC10 ${easy.toFixed(2)} vs AC20 ${hard.toFixed(2)}`);
          c.ok(easy > 0 && Number.isFinite(easy), 'expected damage is a finite number');
        },
      },
      {
        id: 'rests',
        title: 'Short and long rests restore the right things',
        run(c, { sources, engine }) {
          c.feature('combat', 'rests', 'resources');
          const ch = makeChar();
          const d = derive(ch, sources);
          const hurt = { ...ch, hp: { ...d.hp, current: 1 }, exhaustion: 2 };
          // Rests return {patch, events} - they never mutate the character.
          const long = engine.longRest(hurt, derive(hurt, sources));
          c.eq(long.patch.hp.current, d.hp.max, 'a long rest restores full HP');
          c.eq(long.patch.exhaustion, 1, 'a long rest removes one level of exhaustion');
          c.ok(long.events.some((e) => e.type === 'rest_long'),
            'a long rest is recorded as an event');

          const short = engine.shortRest(hurt, derive(hurt, sources), { spendHitDice: 1 });
          c.ok(short.patch.hp.current >= 1, 'a short rest does not reduce HP');
          c.ok(short.patch.hp.current <= d.hp.max,
            'a short rest cannot exceed maximum HP');
        },
      },
      {
        id: 'hit_dice_are_spent',
        title: 'A short rest spends Hit Dice, each class its own',
        why: 'No screen could spend one, so a short rest healed nobody, and a '
           + 'barbarian/wizard would have rolled a d8 for either.',
        run(c, { sources, engine }) {
          c.feature('combat', 'rests', 'hit-dice');
          const three = { die: () => 3 };
          const sheet = (ch) => derive(ch, sources);
          const rest = (ch, how) => engine.shortRest(ch, sheet(ch), { rng: three, ...how });

          // As it was saved before: "remaining" stood still from level 1.
          const old = makeChar({ hp: { current: 10 }, hitDice: { die: 10, remaining: 1 } });
          c.eq([sheet(old).hitDice.remaining, sheet(old).hitDice.max], [5, 5], 'an old hero has all of them');
          let res = rest(old, { dice: { fighter: 2 } });
          c.eq([res.healed, res.patch.hp.current], [10, 20], 'two dice: 3 and Con 2, twice');
          let ch = { ...old, ...res.patch };
          c.eq(sheet(ch).hitDice.remaining, 3, 'and two fewer are left');
          c.eq(rest(ch, { dice: { fighter: 9 } }).rolled.length, 3, 'nobody spends more than they have');
          ch.classes = [{ class: 'fighter', level: 6 }];
          c.eq(sheet(ch).hitDice.remaining, 4, 'a new level brings a die');
          c.eq(rest({ ...old, hp: { current: sheet(old).hp.max - 1 } }, { dice: { fighter: 1 } }).healed, 1,
            'healed is what came back, not what was rolled');

          const two = makeChar({ hp: { current: 1 },
            classes: [{ class: 'wizard', level: 4 }, { class: 'barbarian', level: 1 }] });
          const sides = [];
          engine.shortRest(two, sheet(two), { dice: { barbarian: 1, wizard: 2 },
            rng: { die: (n) => { sides.push(n); return 1; } } });
          c.eq(sides, [12, 6, 6], 'a d12 for the barbarian, a d6 for the wizard');
          c.eq(engine.suggestHitDice(sheet(two)), { barbarian: 1, wizard: 4 }, 'the biggest are offered first');
          c.eq(engine.suggestHitDice(sheet({ ...two, hp: {} })), {}, 'and none to a hero who is whole');

          ch = { ...two, hitDice: { spent: { wizard: 4, barbarian: 1 } }, exhaustion: 2,
            conditions: ['Petrified', 'Poisoned'] };
          const long = engine.longRest(ch, sheet(ch)).patch;
          c.eq(sheet({ ...ch, ...long }).hitDice.remaining, 5, 'a long rest brings every one back');
          c.eq(long.conditions, ['Petrified'], 'the poison is over by morning, and nobody is cured of being petrified');
          const cursed = engine.longRest(ch, sheet(ch), { over: ['Petrified'] });
          c.eq([cursed.patch.conditions, cursed.events.map((e) => e.payload.condition).filter(Boolean)],
            [['Poisoned'], ['Petrified']], 'the player has the last word');

          const spent = makeChar({ classes: [{ class: 'barbarian', level: 5 }], toggles: { rage: 'raging', mine: 'on' },
            conditions: ['Poisoned', 'Prone'], concentration: 'Bless', hp: { current: 9, temp: 4 } });
          const hour = engine.shortRest(spent, sheet(spent));
          c.eq([hour.patch.toggles, hour.patch.conditions, 'concentration' in hour.patch, hour.patch.hp.temp],
            [{ rage: 'calm', mine: 'on' }, undefined, false, 4], 'an hour ends Rage, and no condition by itself');
          const told = engine.shortRest(spent, sheet(spent), { over: ['Prone'], spellOver: true });
          c.eq([told.patch.conditions, told.patch.concentration, told.events.map((e) => e.type)],
            [['Poisoned'], null, ['rest_short', 'condition_cleared', 'concentration_broken']], 'it ends what it is told to');
          c.eq(engine.longRest(spent, sheet(spent)).patch.toggles.rage, 'calm', 'and so does a night');

          const down = makeChar({ hp: { current: 0 } });
          c.ok(/0 hit points/.test(rest(down, {}).error), 'nobody rests at 0 hit points');
          c.ok(engine.longRest(down, sheet(down)).error, 'nor the whole night');
        },
      },
      {
        id: 'a_background_gives_its_skills',
        title: 'The two skills of a background count without a tick',
        why: 'Its tools and its feat were theirs at once, and its skills were left for the player to tick by hand.',
        run(c, { sources }) {
          c.feature('characters', 'backgrounds', 'skills');
          const at = (background, skills = [], more = {}) => derive(makeChar({ classes: [{ class: 'fighter', level: 1 }],
            species: 'orc', background, skills, ...more }), sources);
          const has = (d) => Object.entries(d.skills).filter(([, s]) => s.proficient).map(([k]) => k).sort();
          c.eq(['acolyte', 'criminal', 'sage', 'soldier'].map((b) => has(at(b))),
            [['insight', 'religion'], ['sleight of hand', 'stealth'], ['arcana', 'history'], ['athletics', 'intimidation']], 'each of the four');
          const one = at('soldier').skills.athletics;
          c.eq([one.mod, at('soldier', ['athletics']).skills.athletics.mod], [5, 5], 'Strength 3 and proficiency 2, once, ticked or not');
          c.eq(has(at('')), [], 'none without a background');
          const owed = (skills) => {
            const ch = makeChar({ classes: [{ class: 'fighter', level: 1 }], species: 'orc', background: 'soldier', skills });
            return levelup.openQuestions(ch, derive(ch, sources), { ...sources, spells: [] }).find((q) => q.key === 'skills')?.text;
          };
          c.eq([owed([]), owed(['perception', 'insight']), owed(['athletics', 'perception'])],
            ['2 more skills', undefined, '1 more skill'], 'and a class pick spent on one of them is still owed');
        },
      },
      {
        id: 'a_species_asks_for_its_skill',
        title: 'The skill of a human or an elf is a question of its own',
        why: 'Nobody asked. People ticked it among the class skills, or missed it.',
        async run(c, { sources }) {
          c.feature('characters', 'species', 'skills');
          const { pickSpecies } = levelup;
          const soldier = (species, skills, more = {}) => makeChar({ classes: [{ class: 'fighter', level: 1, subclass: null }],
            species, background: 'soldier', skills, choices: {}, ...more });
          const at = (ch, src = sources) => derive(ch, src);
          const ask = (d) => d.choices.filter((x) => /^species:/.test(x.key));
          const keys = (q) => q.options.map((o) => o.key);
          const has = (d) => Object.keys(d.skills).filter((k) => d.skills[k].proficient).sort();
          const owed = (ch) => levelup.openQuestions(ch, at(ch), { ...sources, spells: [] })
            .filter((q) => q.key === 'skills' || /^species:/.test(q.key)).map((q) => q.text);

          c.eq(sources.species.filter((s) => ask(at(soldier(s.id, []))).length).map((s) => s.id), ['elf', 'human'],
            'of the species in the book these two ask, by their own words');
          const elf = ask(at(soldier('elf', [])))[0];
          c.eq([elf.name, elf.value, keys(elf)], ['Skill from Elf', null, ['insight', 'perception', 'survival']], 'an elf, one of three');

          const fresh = soldier('human', ['perception', 'insight']);
          const [q] = ask(at(fresh));
          c.eq(keys(q).filter((k) => ['athletics', 'intimidation'].includes(k)), [], 'a human is not offered what the background gave');
          c.eq(q.options.filter((o) => o.note).map((o) => [o.key, o.note]), [['insight', 'already ticked'], ['perception', 'already ticked']],
            'the ticks of the class are, and say so');
          c.eq([keys(q).length, owed(fresh)], [16, ['Skill from Human']], 'any of the others, and it is said to be open');
          const done = setChoice(structuredClone(fresh), q, 'survival');
          c.eq([at(done).skills.survival.from, at(done).skills.athletics.from, at(done).skills.insight.from, owed(done)],
            ['Human', 'Soldier', null, []], 'answered, it says where it is from');
          c.eq(at(done).skills.survival.mod, at(fresh).skills.survival.mod + 2, 'and counts');

          const more = at({ ...done, classes: [{ class: 'bard', level: 3, subclass: 'college-of-lore' }],
            choices: { ...done.choices, 'feat:species': 'skilled' } }).choices;
          const offers = (key, v) => more.find((x) => x.key === key).options.some((o) => o.key.toLowerCase() === v);
          c.eq([offers('lore-skill-1', 'survival'), offers('feat:species:pick-1', 'survival'), offers('lore-skill-1', 'athletics')],
            [false, false, false], 'neither a class feature nor Skilled offers it again');
          const both = at({ ...done, choices: { 'feat:species': 'skilled', 'feat:species:pick-1': 'Stealth' } });
          c.ok(!keys(ask(both)[0]).includes('stealth'), 'nor the human what Skilled gave');
          c.ok(/Insight is taken twice/.test(ask(at(soldier('human', [], { background: 'acolyte', choices: { 'species:skillful': 'insight' } })))[0].problem),
            'one the background brings later is kept, and said');

          const old = soldier('human', ['Perception', 'insight', 'survival', 'athletics']);
          const [open] = ask(at(old));
          c.eq([open.value, has(at(old)), owed(old)],
            [null, ['athletics', 'insight', 'intimidation', 'perception', 'survival'], ['Skill from Human', '1 class skill too many']],
            'a human who ticked it for the class keeps all, gains none, and is asked');
          c.ok(['perception', 'insight', 'survival'].every((k) => keys(open).includes(k)) && !keys(open).includes('athletics'),
            'and may name the one that was meant');
          const named = setChoice(structuredClone(old), open, 'survival');
          c.eq([has(at(named)), owed(named), at(named).skills.survival.from], [has(at(old)), [], 'Human'],
            'which changes nothing on the sheet');
          c.eq(named.skills, old.skills, 'nor what a closed forge keeps shut');
          c.eq(owed({ ...named, skills: ['insight', 'survival'] }), ['1 more skill'], 'and that tick is no class skill any more');
          c.ok(keys(ask(at(makeChar({ species: 'elf', background: 'soldier', skills: ['arcana', 'perception'],
            classes: [{ class: 'wizard', level: 1, subclass: null }] })))[0]).includes('perception'),
          'a tick the class does not have can only be the elf\'s');
          const again = setChoice(structuredClone(named), ask(at(named))[0], 'stealth');
          c.eq(has(at(again)), ['athletics', 'insight', 'intimidation', 'perception', 'stealth'], 'another answer gives the old one up');

          const gone = pickSpecies({ ...named, expertise: ['survival'] }, 'elf', at(named));
          c.eq([gone.species, gone.choices, has(at(gone)), gone.expertise], ['elf', {}, ['athletics', 'insight', 'intimidation', 'perception'], []],
            'and another species forgets it');
          c.eq(pickSpecies(old, 'orc', at(old)).skills, old.skills, 'but not a tick nobody called the human\'s');

          // Every order of choosing. `rename` is what Build does with an answer.
          const rename = (ch, v) => setChoice(structuredClone(ch), ask(at(ch))[0], v);
          const ranger = (skills, more) => soldier('elf', skills, { background: 'acolyte',
            classes: [{ class: 'ranger', level: 1, subclass: null }], ...more });
          const full = ranger(['perception', 'stealth', 'survival']);
          c.eq([keys(ask(at(full))[0]), owed(full)], [['perception', 'survival'], ['Skill from Elf']],
            'an elf ranger who ticked all three is still asked, and may name a tick');
          const freed = rename(full, 'perception');
          c.eq([has(at(freed)), owed(freed), at(freed).skills.perception.from], [has(at(full)), ['1 more skill'], 'Elf'], 'which frees it');
          const first = { ...rename(ranger([]), 'perception'), skills: ['stealth', 'survival', 'nature'] };
          c.eq([owed(first), has(at(first)).length], [[], 6], 'the question first and the class after comes to six too');

          const stuck = ranger([], { choices: { 'feat:species': 'skilled' }, feats: ['skilled'] });
          Object.assign(stuck.choices, { 'feat:listed-1:pick-1': 'Perception', 'feat:listed-1:pick-2': 'Survival' });
          const [none] = ask(at(stuck));
          c.eq([none?.options, none?.problem, owed(stuck)], [[],
            'Insight from Acolyte, Perception from Skilled, Survival from Skilled: all there already. The rules give no other skill instead.',
            ['Skill from Elf', '3 more skills']], 'nothing left to name: the question stays, and says why');

          const feat = soldier('human', ['perception', 'insight'], { choices: { 'feat:species': 'skilled', 'feat:species:pick-1': 'Stealth' } });
          c.eq([at(feat).skills.stealth.from, owed(feat)], ['Skilled', ['Skill from Human']], 'a skill from Skilled is not the human\'s');
          const over = rename({ ...rename(fresh, 'perception'), skills: ['perception', 'insight', 'survival'] }, '');
          c.eq([has(at(over)).length, owed(over)], [5, ['Skill from Human', '1 class skill too many']],
            'an answer taken back when the class is full takes no tick away, and says there is one too many');
          c.eq(owed(rename(over, 'acrobatics')), ['1 class skill too many'], 'as long as there is');
          c.eq(owed(rename(over, 'survival')), [], 'until that one is named again');
          c.eq(owed(soldier('orc', ['perception', 'insight', 'survival', 'history'])), ['2 class skills too many'], 'an old hero hears it too');
          c.eq(owed(soldier('orc', ['perception'], { classes: [{ class: 'homemade', level: 1 }] })), [], 'not where nobody knows how many');
          const wide = (skills) => owed(soldier('orc', skills, { classes: [{ class: 'fighter', level: 1 }, { class: 'rogue', level: 1 }] }));
          c.eq([wide(['perception', 'insight', 'stealth']), wide(['perception', 'insight'])], [[], ['1 more skill']],
            'a second class that brings a skill of its own is counted');
          const all = (ch) => levelup.openQuestions(ch, at(ch), { ...sources, spells: [] }).map((q) => q.text);
          const monk = levelup.pickBackground(soldier('human', ['medicine', 'persuasion'], { classes: [{ class: 'cleric', level: 1, subclass: null }],
            choices: { 'species:skillful': 'survival', 'feat:species': 'skilled', 'feat:species:pick-1': 'Religion', 'feat:species:pick-2': 'Stealth',
              'feat:species:pick-3': 'Thieves\' Tools' } }), 'acolyte', sources);
          c.ok(all(monk).includes('Religion is taken twice (Skilled: skill or tool 1)'), 'a pick of Skilled that the background brings later is said', all(monk).join(', '));
          c.eq(at(monk).choices.filter((x) => x.problem).map((x) => [x.key, x.problem]),
            [['feat:species:pick-1', 'Religion is taken twice. It counts once.']], 'under the pick, and only there');
          c.ok(all(levelup.pickBackground(monk, 'criminal', sources)).filter((t) => /taken twice/.test(t)).length === 2, 'a tool as well as a skill');
          c.eq(owed({ ...feat, skills: ['perception', 'stealth'] }), ['Skill from Human', '1 more skill'], 'and a class tick spent on it is owed');

          const druid = soldier('elf', ['nature', 'perception'], { classes: [{ class: 'druid', level: 1, subclass: null }] });
          c.ok(keys(ask(at(druid))[0]).includes('perception'), 'a tick can be named when there are no more than the class gives');
          c.eq(owed(rename(druid, 'perception')), ['1 more skill'], 'and another is due');

          const three = soldier('human', ['perception', 'insight', 'survival']);
          const right = rename(rename(three, 'perception'), 'survival');
          c.eq([has(at(right)), owed(right)], [has(at(three)), []], 'a wrong first answer put right costs nothing');
          c.eq(has(at(rename(rename(three, 'survival'), ''))), has(at(three)), 'nor does one taken back');
          const stale = setChoice(rename(three, 'survival'), ask(at(three))[0], 'stealth');
          c.eq([has(at(stale)), owed(stale)], [['athletics', 'insight', 'intimidation', 'perception', 'stealth'], []],
            'and a page that had not seen the first answer still replaces it');

          const twice = soldier('human', ['perception', 'insight'], { choices: { 'species:skillful': 'athletics' }, expertise: ['athletics'] });
          c.eq(owed(twice), ['Athletics is taken twice (Skill from Human)'], 'one the background gives as well is said to be one short');
          const orc = pickSpecies(twice, 'orc', at(twice));
          c.eq([at(orc).skills.athletics.expertise, at(orc).skills.athletics.from], [true, 'Soldier'], 'expertise stays while the background gives the skill');

          // Shuffled, against a count from the bare record: what is held, with
          // what is said to be missing or too many, comes to what is due.
          let seed = 7;
          const roll = (n) => { seed = (seed * 48271) % 2147483647; return seed % n; };
          const pick = (list) => list[roll(list.length)];
          const CLASS = { barbarian: 2, bard: 3, cleric: 2, druid: 2, fighter: 2, monk: 2, paladin: 2, ranger: 3, rogue: 4, sorcerer: 2, warlock: 2, wizard: 2 };
          const BG = { acolyte: ['insight', 'religion'], criminal: ['sleight of hand', 'stealth'], sage: ['arcana', 'history'], soldier: ['athletics', 'intimidation'] };
          const count = (ch, d) => {
            const from = {};
            const add = (v, who) => { if (v in d.skills) (from[v] ||= []).push(who); };
            for (const v of BG[ch.background]) add(v, ch.background[0].toUpperCase() + ch.background.slice(1));
            const own = { human: ['species:skillful', 'Human'], elf: ['species:keen-senses', 'Elf'] }[ch.species];
            let due = 2 + CLASS[ch.classes[0].class] + ch.classes.slice(1).filter((x) => /bard|ranger|rogue/.test(x.class)).length;
            const picks = (n, key, who) => { due += n; for (let i = 1; i <= n; i += 1) add(String(ch.choices[key(i)] || '').toLowerCase(), who); };
            if (own) picks(1, () => own[0], own[1]);
            if (own && ch.choices['feat:species'] === 'skilled') picks(3, (i) => `feat:species:pick-${i}`, 'Skilled');
            const given = new Set(Object.keys(from));
            for (const x of ch.classes) {
              if (x.class === 'bard' && x.subclass) picks(3, (i) => `lore-skill-${i}`, 'Bonus Proficiencies');
              if (x.class === 'barbarian' && x.level >= 3) picks(1, () => 'primal-knowledge', 'Primal Knowledge');
            }
            return { from, due, given };
          };
          const PICKS = /^species:|:pick-|^lore-skill|^primal-knowledge/;
          const wrong = [];
          const met = new Set();
          for (let round = 0; round < 150 && wrong.length < 5; round += 1) {
            let ch = soldier(pick(['elf', 'human', 'human', 'orc']), [], { background: pick(Object.keys(BG)),
              classes: [{ class: pick(Object.keys(CLASS)), level: 1, subclass: null }] });
            const steps = [`${ch.species} ${ch.classes[0].class} ${ch.background}`];
            for (let i = 0; i < 20; i += 1) {
              const d = at(ch);
              const lines = levelup.openQuestions(ch, d, { ...sources, spells: [] });
              const said = (re) => Number(re.exec(lines.find((q) => q.key === 'skills')?.text || '')?.[1]) || 0;
              const [more, many] = [said(/^(\d+) more skills?$/), said(/^(\d+) class skills? too many$/)];
              const { from, due, given } = count(ch, d);
              const held = has(d);
              const mine = ch.skills.filter((s) => !given.has(s)).length
                - CLASS[ch.classes[0].class] - ch.classes.slice(1).filter((x) => /bard|ranger|rogue/.test(x.class)).length;
              const bad = [
                held.join() !== [...new Set([...Object.keys(from), ...ch.skills])].sort().join() && 'held',
                held.length + more - many + lines.filter((q) => PICKS.test(q.key)).length !== due && 'sum',
                (more !== Math.max(0, -mine) || many !== Math.max(0, mine)) && 'class',
                held.some((s) => (d.skills[s].from ? !from[s]?.includes(d.skills[s].from) : !ch.skills.includes(s))) && 'from',
              ].filter(Boolean);
              if (more) met.add('more');
              if (many) met.add('many');
              if (lines.some((q) => /taken twice/.test(q.text))) met.add('twice');
              if (bad.length) { wrong.push(`${bad}: ${steps.join(', ')} [${lines.map((q) => q.text).join('; ')}]`); break; }

              const was = ch;
              ch = structuredClone(ch);
              const op = roll(100);
              const q = ask(d)[0];
              let answered = null;
              if (op < 34) {
                // Build closes the box of a skill that comes from elsewhere.
                const s = pick(Object.keys(d.skills).filter((x) => !d.skills[x].proficient));
                if (!s || (!more && roll(4))) continue;
                ch.skills.push(s); steps.push(`tick ${s}`);
              } else if (op < 38) {
                const s = pick(ch.skills.filter((x) => !given.has(x)));
                ch.skills = ch.skills.filter((x) => x !== s); steps.push(`untick ${s}`);
              } else if (op < 58) {
                if (!q) continue;
                const v = roll(4) ? pick(keys(q)) || '' : '';
                answered = v ? q.value : null;
                setChoice(ch, q, v); steps.push(`name ${v || 'none'}`);
              } else if (op < 66) {
                ch = levelup.pickBackground(ch, pick(Object.keys(BG)), sources); steps.push(ch.background);
              } else if (op < 72) {
                answered = q?.value;
                ch = pickSpecies(ch, pick(['elf', 'human', 'orc']), d); steps.push(ch.species);
              } else if (op < 78) {
                if (ch.species !== 'human') continue;
                levelup.forget(ch.choices, 'feat:species');
                ch.choices['feat:species'] = pick(['skilled', 'skilled', 'alert']); steps.push(ch.choices['feat:species']);
              } else if (op < 90) {
                const x = pick(d.choices.filter((y) => PICKS.test(y.key) && y !== q));
                const v = x && (roll(5) ? pick(keys(x).filter((k) => k.toLowerCase() in d.skills)) : '');
                if (v === undefined) continue;
                setChoice(ch, x, v); steps.push(`${x.name} ${v || 'none'}`);
              } else {
                const x = pick(ch.classes);
                if (op > 97) x.class = pick(Object.keys(CLASS).filter((k) => !ch.classes.some((y) => y.class === k)));
                else if (op > 95 && ch.classes.length < 2) ch.classes.push({ class: pick(Object.keys(CLASS).filter((k) => k !== x.class)), level: 1, subclass: null });
                else x.level = pick([1, 3, 4, 6]);
                for (const y of ch.classes) y.subclass = y.class === 'bard' && y.level >= 3 ? 'college-of-lore' : null;
                steps.push(ch.classes.map((y) => `${y.class} ${y.level}`).join(' and '));
              }
              const gone = was.skills.filter((s) => !ch.skills.includes(s) && s !== answered);
              if (gone.length && !/^untick/.test(steps.at(-1))) { wrong.push(`${steps.join(', ')} takes ${gone} away`); break; }
            }
          }
          c.eq(wrong, [], 'in shuffled orders nothing is short, too many or gone without a word');
          c.eq([...met].sort(), ['many', 'more', 'twice'], 'and all three were met on the way');

          // As older books and people's own write it. No name is known here.
          const own = (text, effects) => {
            const src = { ...sources, species: [{ id: 'own', name: 'Ownling', text: '', traits: [{ name: 'Gift', text, effects }] }] };
            const d = at(soldier('own', []), src);
            return [has(d).filter((k) => d.skills[k].from === 'Ownling'), ask(d).map((x) => (keys(x).length > 6 ? 'any' : keys(x)))];
          };
          for (const [text, want] of [
            ['You have proficiency in the Perception skill.', [['perception'], []]],
            ['_Menacing._ You gain proficiency in the Deception and Stealth skills.', [['deception', 'stealth'], []]],
            ['You are proficient in the Stealth skill.', [['stealth'], []]],
            ['You gain proficiency in two skills of your choice.', [[], ['any', 'any']]],
            ['You have proficiency in two of the following skills of your choice: Arcana, Nature, or Survival.',
              [[], [['arcana', 'nature', 'survival'], ['arcana', 'nature', 'survival']]]],
            ['You gain proficiency in the Nature skill and one other skill of your choice.', [['nature'], ['any']]],
            ['You have proficiency with the longsword. You have proficiency in the Nature or Survival skill.', [[], [['nature', 'survival']]]],
            ['When you make a History check about stone, you are considered proficient in the History skill.', [[], []]],
            ['You gain proficiency with one tool of your choice.', [[], []]],
            ['You gain one skill proficiency and one tool proficiency of your choice.', [[], ['any']]],
            ['Choose one skill. You gain proficiency in that skill.', [[], ['any']]],
            ['Choose two of the following skills: Arcana, Nature, or Survival. You gain proficiency in the chosen skills.',
              [[], [['arcana', 'nature', 'survival'], ['arcana', 'nature', 'survival']]]],
            ['Thanks to your upbringing, you gain proficiency in one skill of your choice.', [[], ['any']]],
            ['Your keen senses give you proficiency in the Perception skill.', [['perception'], []]],
            ['While in dim light, you gain proficiency in the Stealth skill.', [[], []]],
          ]) c.eq(own(text), want, text);
          const either = ask(at(soldier('own', []), { ...sources, species: [{ id: 'own', name: 'Ownling', text: '',
            traits: [{ name: 'Gift', text: 'You gain proficiency in one skill or tool of your choice.' }] }] }))[0];
          c.eq([either.name, keys(either).includes('stealth'), keys(either).includes('herbalism-kit')], ['Skill or tool from Ownling', true, true], 'a skill or a tool');
          c.eq(own('', [{ type: 'proficiency', kind: 'skill', values: [], choose: 1 }]), [[], ['any']], 'an effect that says how many, not which');
          c.eq(own('You have proficiency in the Perception skill.', [{ type: 'proficiency', kind: 'skill', values: ['Arcana'] }]),
            [['arcana'], []], 'and an effect goes before the words');
        },
      },
      {
        id: 'a_homebrew_subclass_asks_for_its_skills',
        title: 'Skills of your choice from a homebrew subclass are questions of their own',
        why: 'They could only be ticked among the class skills, and then Build said "2 class skills too many" for good.',
        async run(c, { sources }) {
          c.feature('characters', 'homebrew', 'skills');
          const { suggestForFeature } = await import('../homebrew/mapping.js');
          const words = 'You gain proficiency in two skills of your choice.';
          const read = suggestForFeature({ name: 'Learned', level: 3, text: words }).filter((s) => s.confidence >= 0.7).map((s) => s.effect);
          const of = (effects, text = words, more = []) => ({ ...sources, spells: [], homebrew: [{ id: 'hb', kind: 'subclass', class: 'fighter', name: 'Scholar',
            features: [{ level: 3, name: 'Learned', text, effects }, ...more] }] });
          const hero = (skills, choices = {}, more = {}) => makeChar({ classes: [{ class: 'fighter', level: 3, subclass: 'hb' }],
            species: 'orc', background: 'soldier', skills, choices, ...more });
          const said = (ch, src) => levelup.openQuestions(ch, derive(ch, src), src).map((q) => q.text).filter((t) => /skill|twice/i.test(t));
          const ask = (ch, src) => derive(ch, src).choices.filter((x) => /^brew:/.test(x.key));
          const src = of(read);

          const two = hero(['perception', 'insight']);
          c.eq(said(two, src), ['Skill from Learned 1', 'Skill from Learned 2'], 'with the two of the class, the other two are asked for');
          const [one] = ask(two, src);
          c.eq([one.options.length, one.options.some((o) => o.key === 'athletics')], [16, false], 'any that the background does not give');
          let ch = setChoice(structuredClone(two), one, 'arcana');
          ch = setChoice(ch, ask(ch, src)[1], 'history');
          const d = derive(ch, src);
          c.eq([said(ch, src), ch.skills, d.skills.arcana.from, d.skills.history.proficient], [[], two.skills, 'Learned', true], 'answered, all is there');
          c.ok(!ask(ch, src)[0].options.some((o) => o.key === 'history'), 'and neither is offered twice');

          const old = hero(['perception', 'insight', 'arcana', 'history']);
          c.eq(said(old, src), ['Skill from Learned 1', 'Skill from Learned 2'], 'who ticked all four is asked, and not told that they are too many');
          let named = setChoice(structuredClone(old), ask(old, src)[0], 'arcana');
          c.eq(said(named, src), ['Skill from Learned 2'], 'naming one of the ticks frees it');
          named = setChoice(named, ask(named, src)[1], 'history');
          c.eq([said(named, src), named.skills], [[], old.skills], 'and both named, nothing is left to say');
          const other = setChoice(structuredClone(named), ask(named, src)[1], 'nature');
          c.eq([said(other, src), other.skills], [[], ['perception', 'insight', 'arcana']], 'another answer gives the old one up');
          c.eq(said({ ...old, skills: [...old.skills, 'nature'] }, src).at(-1), '1 class skill too many', 'a fifth is one too many');

          c.eq(ask(two, of([{ type: 'proficiency', kind: 'skill', values: ['Arcana', 'Nature'], choose: 1 }]))[0].options.map((o) => o.key),
            ['arcana', 'nature'], 'one of a list');
          c.eq(new Set(ask(two, of(read, words, [{ level: 3, name: 'Learned', text: words, effects: read }])).map((x) => x.key)).size, 4,
            'two features of one name ask by themselves');
          c.eq(new Set(ask(two, of(read, words, [{ level: 3, name: 'Learned!', text: words, effects: read }])).map((x) => x.key)).size, 4,
            'and so do two whose names come to the same key');
          const any = 'You gain proficiency in one skill or tool of your choice.';
          const either = ask(two, of([{ type: 'proficiency', kind: 'skill', values: [], choose: 1 }], any))[0];
          c.eq([either.name, either.options.some((o) => o.key === 'lute'), either.options.some((o) => o.key === 'arcana')],
            ['Skill or tool from Learned', true, true], '"one skill or tool" offers both');
          const own = hero(['perception', 'insight'], {}, { classes: [{ class: 'fighter', level: 1, subclass: null }],
            customFeatures: [{ name: 'Boon', text: words, effects: read }] });
          c.eq(said(own, src), ['Skill from Boon 1', 'Skill from Boon 2'], 'and so does a feature of their own');

          const only = (text, effects = [{ type: 'narrative_only' }]) => said(old, of(effects, text));
          c.eq(only(words), [], 'kept as words only, nobody can say how many are too many');
          c.eq(only('You gain proficiency in Arcana. If you already have it, choose another skill.', [{ type: 'proficiency', kind: 'skill', values: ['Arcana'] }]),
            [], 'nor where another may stand in');
          c.eq(only('You gain proficiency in the Arcana skill and one other skill of your choice.', [{ type: 'proficiency', kind: 'skill', values: ['Arcana'] }]),
            [], 'nor where the words give more than was read');
          c.eq(only('You add your proficiency bonus to the damage.'), ['2 class skills too many'], 'other words change nothing');

          const gift = of([{ type: 'proficiency', kind: 'skill', values: ['History'] }], 'You gain proficiency in History.');
          c.eq([said(hero(['perception', 'history']), gift), said(hero(['perception', 'insight']), gift)], [['1 more skill'], []],
            'a class tick that the subclass gives as well is said to be owed');
        },
      },
      {
        id: 'a_feat_makes_a_caster',
        title: 'A feat that brings spells brings a spell list',
        why: 'A fighter with Magic Initiate saw three names, and could cast none of them.',
        async run(c, { sources }) {
          c.feature('characters', 'feats', 'spells');
          const picks = { 'feat:background': 'magic-initiate', 'feat:background:list': 'list-wizard',
            'feat:background:ability': 'int', 'feat:background:cantrip-1': 'Fire Bolt',
            'feat:background:cantrip-2': 'Light', 'feat:background:spell': 'Magic Missile' };
          const at = (id, level, more = {}) => derive(makeChar({ classes: [{ class: id, level }], background: 'sage',
            abilities: { str: 16, dex: 12, con: 14, int: 14, wis: 10, cha: 18 }, choices: picks, ...more }), sources);
          const bolt = { id: 'fire-bolt', name: 'Fire Bolt', level: 0, classes: ['Sorcerer', 'Wizard'] };
          const f = at('fighter', 1);
          c.eq(f.spellcasting?.alwaysPrepared.map((s) => s.name), ['Fire Bolt', 'Light', 'Magic Missile'], 'a fighter has the three');
          c.eq([f.spellcasting.ability, f.spellcasting.saveDc], ['int', 8 + f.proficiencyBonus + f.mods.int], 'by the ability picked, and not the best');
          c.eq([f.spellcasting.slots.some(Boolean), f.spellcasting.pact], [false, null], 'and no slots');
          c.eq(f.resources.find((r) => /Magic Missile/.test(r.name))?.current, 1, 'one casting a day');
          c.eq(derive(makeChar({ classes: [{ class: 'fighter', level: 1 }], choices: {} }), sources).spellcasting, null, 'a fighter without it has none');
          const s = at('sorcerer', 1);
          c.eq([s.spellcasting.ability, heroacts.castingFor(s, bolt).ability], ['cha', 'int'], 'a sorcerer casts the spells of the feat by its own ability');
          c.eq(heroacts.castingFor(at('sorcerer', 1, { spells: { known: ['fire-bolt'], prepared: [] } }), bolt).ability, 'cha',
            'unless they learned it too');
        },
      },
      {
        id: 'rage_ends_with_whoever_rages',
        title: 'Nobody rages who can take no action',
        why: 'A barbarian at 0 hit points kept the resistances of Rage.',
        async run(c, { sources, engine }) {
          c.feature('combat', 'conditions', 'rage');
          const { strikeHero } = await import('../modes/dm/runner.js');
          const at = (level, more = {}) => makeChar({ classes: [{ class: 'barbarian', level }], toggles: { rage: 'raging', land: 'arid' }, ...more });
          const after = (name, level = 5) => engine.conditionEnds(at(level), name).hero.toggles;
          c.eq(['Stunned', 'Unconscious', 'Poisoned', 'Prone'].map((x) => after(x).rage), ['calm', 'calm', 'raging', 'raging'], 'what ends it');
          c.eq([after('Stunned', 15).rage, after('Unconscious', 15).rage], ['raging', 'calm'], 'Persistent Rage lasts until Unconscious');
          c.eq(after('Stunned').land, 'arid', 'a choice that is no stance stays');
          const hit = (n) => strikeHero(at(5, { hp: { current: 9 } }), sources, -n).hero;
          c.eq([hit(3).toggles.rage, hit(200).toggles.rage], ['raging', 'calm'], 'and dropping to 0 ends it');
        },
      },
      {
        id: 'homebrew_advantage_keeps_its_limits',
        title: 'Advantage that homebrew gives sometimes is not given always',
        why: 'The import cut "Stealth checks in dim light" to "Stealth", and the sheet rolls by those words.',
        async run(c) {
          c.feature('homebrew', 'mapping');
          const { suggestForFeature } = await import('../homebrew/mapping.js');
          const { readRolls } = await import('../core/tilts.js');
          const counted = (text) => {
            const e = suggestForFeature({ name: 'X', level: 3, text }, { class: 'fighter' })
              .map((x) => x.effect || x).find((x) => x.type === 'advantage_rule');
            c.ok(!!e, `a rule comes of: ${text}`);
            return e && !e.when ? readRolls(e.on) : null;
          };
          for (const [text, want] of [
            ['You have advantage on Stealth checks.', ['check:stealth']],
            ['You feel calm. You gain advantage on Insight checks and Wisdom saving throws.', ['check:insight', 'save:wis']],
            ['You have advantage on Strength checks and Strength saving throws.', ['check:str', 'save:str']],
            ['You have advantage on Stealth checks made in dim light.', null],
            ['While raging, you have advantage on Athletics checks.', null],
            ['If you are bloodied, you have advantage on attack rolls.', null],
            ['Once per turn you can gain advantage on attack rolls.', null],
            ['As a bonus action, you gain advantage on Strength checks.', null],
            ['You have advantage on Strength saving throws while your blade burns.', null],
          ]) c.eq(counted(text), want, text);
          c.eq(readRolls('Stealth'), null, 'what an older import cut short stays a reminder');
        },
      },
      {
        id: 'conditions_apply',
        title: 'A condition changes the rolls, and not only the label',
        why: 'All but Exhaustion were a tag: a poisoned hero attacked as if nothing were wrong.',
        run(c, { sources }) {
          c.feature('combat', 'conditions');
          const at = (...conditions) => derive(makeChar({ classes: [{ class: 'fighter', level: 5 }], conditions }), sources);
          const says = (d) => ({
            attack: d.attacks.every((a) => a.advantage) ? 'adv' : d.attacks.every((a) => a.disadvantage) ? 'dis' : '',
            check: d.condition.checks.length && Object.values(d.skills).every((s) => s.disadvantage) ? 'dis' : '',
            dex: d.saves.dex.fails ? 'fail' : d.saves.dex.disadvantage ? 'dis' : '',
            str: d.saves.str.fails ? 'fail' : d.saves.str.disadvantage ? 'dis' : '',
            wis: d.saves.wis.fails || d.saves.wis.disadvantage ? 'bad' : '',
            init: (d.initiativeAdvantage ? 'adv' : '') + (d.initiativeDisadvantage ? 'dis' : ''),
            stop: d.speeds.walk === 0, idle: d.condition.idle.length > 0 });
          const none = { attack: '', check: '', dex: '', str: '', wis: '', init: '', stop: false, idle: false };
          const out = { dex: 'fail', str: 'fail', init: 'dis', idle: true };
          for (const [name, want] of Object.entries({
            Blinded: { attack: 'dis' }, Charmed: {}, Deafened: {},
            Frightened: { attack: 'dis', check: 'dis', init: 'dis' }, Grappled: { stop: true },
            Incapacitated: { idle: true, init: 'dis' }, Invisible: { attack: 'adv', init: 'adv' },
            Paralyzed: { ...out, stop: true }, Petrified: { ...out, stop: true },
            Poisoned: { attack: 'dis', check: 'dis', init: 'dis' }, Prone: { attack: 'dis' },
            Restrained: { attack: 'dis', dex: 'dis', stop: true }, Stunned: out,
            Unconscious: { ...out, attack: 'dis', stop: true },
          })) {
            const d = at(name);
            c.eq(says(d), { ...none, ...want }, `${name} does what the rules say`);
            c.ok(d.condition.lines[0].text.length > 10, `${name} is explained`);
          }
          c.eq(says(at()), none, 'and without one nothing is changed');
          c.eq(at('Poisoned').passivePerception, at().passivePerception - 5, 'disadvantage is 5 off a passive score');
          c.eq(at('Petrified').resistances.length, 13, 'stone resists everything');
          c.eq(says(at('Petrified', 'Poisoned')).attack, '', 'and is not poisoned');

          const two = (...faces) => ({ die: (n) => (n === 20 ? faces.shift() : 1) });
          const hit = (d, more, ...f) => heroacts.rollAttack(d.attacks[0], d, { ...more, rng: two(...f) }).roll;
          c.eq([hit(at('Poisoned'), {}, 15, 4).nat, hit(at(), {}, 15, 4).nat, hit(at('Invisible'), {}, 4, 15).nat],
            [4, 15, 15], 'the dice follow');
          c.eq(hit(at('Poisoned'), { advantage: true }, 15, 4).faces.length, 1, 'one of each is neither');
          c.eq(hit(at('Poisoned', 'Invisible'), {}, 15, 4).faces.length, 1, 'also when both are conditions');

          const wizard = derive(makeChar({ classes: [{ class: 'wizard', level: 5 }], conditions: ['Restrained'] }), sources);
          const bolt = { name: 'Fire Bolt', kind: 'attack', toHit: 5, dice: '1d10', type: 'fire', times: 1 };
          c.eq(spellcast.rollSpell(bolt, wizard, { rng: two(15, 4) }).rolls[0].d20.nat, 4, 'a spell that attacks is an attack');

          c.eq([attacksAgainst(['Prone']), attacksAgainst(['Prone', 'Restrained']), attacksAgainst(['Unconscious'])],
            [{ near: 'advantage', far: 'disadvantage', crit: false }, { near: 'advantage', far: '', crit: false },
              { near: 'advantage', far: '', crit: true }], 'and so do the attacks against them');
          const warded = conditionRules(['Poisoned', 'Prone'], ['poisoned']);
          c.eq([warded.checks, warded.attacks], [[], ['Prone']], 'whoever is immune feels nothing of it');
        },
      },
      {
        id: 'advantage_that_is_written_counts',
        title: 'A rule that gives advantage is rolled, and one the app cannot be sure of is only told',
        why: 'Danger Sense, Rage and a Champion stood on the sheet as a line, and the dice knew nothing of them.',
        async run(c, { sources, mechanics, spells }) {
          c.feature('combat', 'advantage');
          const { readRolls, tiltWords } = await import('../core/tilts.js');
          const read = (words) => (readRolls(words) || ['?']).join(' ');
          for (const [words, want] of Object.entries({
            'Strength checks and saves': 'check:str save:str', 'Strength checks and Strength saving throws': 'check:str save:str',
            'Dexterity saving throws': 'save:dex', 'Athletics checks': 'check:athletics', 'Stealth checks': 'check:stealth',
            'Wisdom (Perception) checks': 'check:perception', 'Sleight of Hand checks': 'check:sleight of hand',
            'Intelligence, Wisdom, and Charisma saving throws': 'save:int save:wis save:cha',
            'Wisdom saves and Death saving throws': 'save:wis death', 'attack rolls, ability checks, and saving throws': 'attack check save',
            'ability checks and saving throws': 'check save', 'D20 Tests': 'check save attack', 'melee weapon attack rolls': 'attack:melee:weapon',
            'Sorcerer spell attacks': 'attack:spell:sorcerer', 'Initiative rolls': 'initiative',
            // Not sure, so not counted.
            'saves against poison': '?', 'Deception checks to appear harmless': '?', 'Perception checks that rely on smell': '?',
            "attacks against your Hunter's Mark target": '?', 'your next attack': '?', Dexterity: '?', '': '?',
            'Strength checks and attack rolls': '?', 'Stealth checks and saving throws': '?', 'Animal Handling checks with horses': '?',
          })) c.eq(read(words), want, `"${words}"`);

          const at = (id, level, more = {}, own = []) => derive(makeChar({ classes: [{ class: id, level, subclass: more.subclass }], ...more }),
            own.length ? { ...sources, srdEffects: { ...sources.srdEffects, [id]: { ...sources.srdEffects[id],
              [Object.keys(sources.srdEffects[id])[0]]: own } } } : sources);
          const up = (list) => Object.entries(list).filter(([, x]) => x.advantage).map(([k]) => k);
          const sense = at('barbarian', 2);
          c.eq([up(sense.saves), sense.saves.dex.tilt.up], [['dex'], ['Danger Sense']], 'Danger Sense is Dexterity saves, and is named');
          c.eq(up(at('barbarian', 2, { conditions: ['Incapacitated'] }).saves), [], 'and not for whoever is Incapacitated');
          const rage = at('barbarian', 2, { toggles: { rage: 'raging' } });
          c.eq([up(rage.checks), up(rage.saves), up(rage.skills)], [['str'], ['str', 'dex'], ['athletics']], 'Rage: a Strength check is Athletics too');
          c.eq(rage.attacks.some((a) => a.advantage), false, 'and no attack');
          const champion = at('fighter', 3, { subclass: 'champion' });
          c.eq([up(champion.skills), up(champion.checks), champion.initiativeAdvantage], [['athletics'], [], true], 'a Champion: Athletics, and not every Strength check');
          c.eq(tiltWords(champion.skills.athletics.tilt), ['Remarkable Athlete'], 'which the card says');
          const sick = at('fighter', 3, { subclass: 'champion', conditions: ['Poisoned'] }).skills.athletics;
          c.eq([sick.advantage, sick.disadvantage, tiltWords(sick.tilt).join(', ')], [true, true, 'Remarkable Athlete (advantage), Poisoned (disadvantage)'],
            'one of each is neither, and the card says why');

          const wise = (on, mode = 'advantage', when) => at('cleric', 5, {}, [{ type: 'advantage_rule', mode, on, when }]);
          c.eq(up(wise('Wisdom saving throws').saves), ['wis'], 'one save');
          c.eq([up(wise('saving throws').saves).length, heroacts.deathEdge(wise('saving throws')).advantage], [6, true], 'every save, the death save too');
          c.eq(wise('Perception checks').passivePerception - wise('Stealth checks').passivePerception, 5, 'advantage is 5 on a passive score');
          c.eq([up(wise('saves against poison').saves), wise('saves against poison').advantages.length], [[], 1], 'a doubt stays a line');
          c.eq(wise('attack rolls', 'advantage', 'against a creature Grappled by you').attacks[0].advantage, false, 'and so does one with a condition of its own');
          c.eq([wise('attack rolls', 'disadvantage').attacks[0].disadvantage, wise('ranged attack rolls').attacks[0].advantage], [true, false], 'attacks, near and far');

          const two = (...faces) => ({ die: (n) => (n === 20 ? faces.shift() : 1) });
          const sorcery = (on) => at('sorcerer', 3, { toggles: { 'innate-sorcery': on } });
          const bolt = spells.find((x) => x.name === 'Fire Bolt');
          const mech = mechanics[bolt.id];
          const cast = (d) => spellcast.rollSpell(spellcast.planSpell(bolt, mech, d), d, { rng: two(4, 15) }).rolls[0];
          c.eq([cast(sorcery('on')).d20.nat, cast(sorcery('off')).d20.nat], [15, 4], 'a sorcerer\'s own spell attacks');
          c.ok(cast(sorcery('on')).why.includes('Innate Sorcery'), 'with its name', cast(sorcery('on')).why);
        },
      },
      {
        id: 'what_others_lay_on_you',
        title: 'An effect from somebody else counts in every number and roll it speaks of, once',
        why: 'Bless was a word on a phone. The die was forgotten by whoever got it.',
        run(c, { sources, engine }) {
          c.feature('combat', 'effects');
          const eff = (name, rules, more = {}) => ({ id: name, key: name, name, from: { name: 'Ann' }, rules, ...more });
          const at = (effects, more = {}) => derive(makeChar({ classes: [{ class: 'cleric', level: 5 }], ...more, effects }), sources);
          const bless = eff('Bless', [{ type: 'roll_die', dice: '1d4', on: 'attack rolls and saving throws' }]);
          const bane = eff('Bane', [{ type: 'roll_die', dice: '1d4', on: 'attack rolls and saving throws', less: true }]);
          const plain = at([]);
          const d = at([bless]);
          // A d20 of 10, and the d4 shows 3.
          const rng = { die: (n) => (n === 20 ? 10 : 3) };
          const more = (read) => read(d) - read(plain);
          c.eq([more((x) => heroacts.rollAttack(x.attacks[0], x, { rng }).roll.total),
            more((x) => heroacts.rollDeathSave(x, rng).roll.total),
            more((x) => spellcast.rollSpell({ name: 'Bolt', kind: 'attack', toHit: 5, dice: '1d10', times: 1, dieMore: x.spellcasting.leans.ranged.dice }, x, { rng }).rolls[0].d20.total)],
          [3, 3, 3], 'the d4 is in attacks, spells that attack and death saves');
          c.eq([d.saves.wis.dice.length, d.concentrationDice.length, d.checks.str.dice.length, d.skills.stealth.dice.length, d.initiativeDice.length],
            [1, 1, 0, 0, 0], 'in every save, and in no check');
          c.eq(at([bless, { ...bless, id: '2' }]).saves.wis.dice.length, 1, 'twice is once');
          c.eq(at([bless, bane]).saves.wis.dice.map((x) => x.less), [false, true], 'two different ones both count');
          c.eq(at([{ ...bless, over: { why: 'time' } }]).saves.wis.dice, [], 'and one that is over does not');
          c.eq(at([{ ...eff('Bardic Inspiration', [{ type: 'roll_die', dice: '1d8', on: 'D20 Tests' }]), one: true }]).saves.wis.dice, [], 'one to spend is in no roll by itself');
          c.eq(at([{ ...eff('Bardic Inspiration', [{ type: 'roll_die', dice: '1d8', on: 'D20 Tests' }]), one: true }]).offers.map((x) => [x.one, x.dice]),
            [['Bardic Inspiration', '1d8']], 'it is offered');

          const diff = (effects, read, hero = {}) => read(at(effects, hero)) - read(at([], hero));
          const shield = eff('Shield of Faith', [{ type: 'ac_bonus', value: 2 }]);
          c.eq([diff([shield], (x) => x.ac), diff([shield], (x) => x.ac, { inventory: [{ name: 'Chain Mail', kind: 'armor', category: 'Heavy', equipped: true, ac: '16' }] })],
            [2, 2], '+2 AC, in armour and without');
          c.eq([diff([eff('Haste', [{ type: 'speed_times', value: 2 }])], (x) => x.speeds.walk), at([eff('Slow', [{ type: 'speed_times', value: 0.5 }])]).speeds.walk], [30, 15], 'speed doubled, and halved');
          c.eq(diff([eff('Longstrider', [{ type: 'speed_bonus', value: 10 }])], (x) => x.speeds.walk), 10, '10 feet more');
          c.eq([diff([eff('Slow', [{ type: 'save_bonus', value: -2, abilities: ['dex'] }])], (x) => x.saves.dex.mod), diff([eff('Slow', [{ type: 'save_bonus', value: -2, abilities: ['dex'] }])], (x) => x.saves.wis.mod)],
            [-2, 0], 'a bonus to one save');
          c.eq([diff([eff('x', [{ type: 'attack_bonus', value: 1 }])], (x) => x.attacks[0].attackBonus), diff([eff('x', [{ type: 'attack_bonus', value: 1 }])], (x) => x.spellcasting.attackBonus),
            diff([eff('x', [{ type: 'damage_bonus', value: 1 }])], (x) => x.attacks[0].damageBonus), diff([eff('x', [{ type: 'check_bonus', value: 2 }])], (x) => x.skills.arcana.mod),
            diff([eff('x', [{ type: 'check_bonus', value: 2 }])], (x) => x.initiative)], [1, 1, 1, 2, 2], 'attack, damage and checks');
          const aid = eff('Aid', [{ type: 'hp_max', value: 5 }], { level: 2 });
          c.eq([diff([aid], (x) => x.hp.max), diff([aid, { ...aid, id: 'b', level: 4, rules: [{ type: 'hp_max', value: 15 }] }], (x) => x.hp.max),
            at([aid], { hp: { override: 40, current: 40 } }).hp.max], [5, 15, 45], 'the maximum: the stronger alone, and on a rolled one too');
          const held = at([eff('Hold Person', [{ type: 'condition', condition: 'Paralyzed' }])]);
          c.eq([held.conditions, held.saves.dex.fails, held.speeds.walk], [['Paralyzed'], true, 0], 'a condition does what it does');
          c.eq(at([eff('Barkskin', [{ type: 'ac_floor', value: 17 }])]).ac, 17, 'Barkskin: no less than 17');
          c.eq(at([eff('Protection', [{ type: 'resistance', types: ['fire'] }])]).resistances.includes('fire'), true, 'resistance');
          c.eq(d.features.some((f) => f.name === 'Bless'), false, 'none of it is called a feature of theirs');

          const one = engine.startConcentration({}, 'Bless').hero;
          const two = engine.startConcentration(one, 'Bless').hero;
          c.ok(one.concentrationId && one.concentrationId !== two.concentrationId, 'the same spell cast again is another one');
          const lost = engine.endConcentration(one, 'save').hero;
          c.eq([lost.concentrationId, lost.concentrationLast.held], [null, one.concentrationId], 'and one that ended is remembered');
        },
      },
      {
        id: 'exhaustion_and_temporary',
        title: 'Exhaustion and temporary hit points, wherever they count',
        run(c, { sources, engine }) {
          c.feature('combat', 'exhaustion', 'temporary-hp');
          const at = (more) => derive(makeChar({ classes: [{ class: 'wizard', level: 5 }], ...more }), sources);
          const fresh = at({});
          const worn = at({ exhaustion: 3 });
          c.eq([worn.speeds.walk, worn.d20Penalty], [15, -6], 'level 3: 15 feet and 6 off');
          const less = (read) => read(fresh) - read(worn);
          c.eq([less((d) => d.spellcasting.attackBonus), less((d) => d.attacks[0].attackBonus),
            less((d) => d.initiative), less((d) => d.skills.stealth.mod), less((d) => d.saves.con.mod)],
          [6, 6, 6, 6, 6], 'off every d20 roll');
          c.eq(less((d) => d.spellcasting.saveDc), 0, 'and not off the DC, which nobody rolls');
          c.eq(at({ exhaustion: 6 }).speeds.walk, 0, 'never slower than standing still');

          const old = at({ conditions: ['Exhaustion', 'Prone'] });
          c.eq([old.exhaustion, old.conditions], [1, ['Prone']], 'the bare word of an older save is level 1');
          const eased = engine.setExhaustion({ conditions: ['Exhaustion', 'Prone'] }, 0);
          c.eq([eased.exhaustion, eased.conditions], [0, ['Prone']], 'and goes when a level is written');
          c.eq(engine.longRest(makeChar({ conditions: ['Exhaustion'] }), old).patch.exhaustion, 0, 'or slept off');

          c.eq(heroacts.rollDeathSave(worn, { die: () => 12 }).successes, 0, 'a death save is a d20 roll too');
          c.eq(heroacts.rollDeathSave(fresh, { die: () => 12 }).successes, 1, 'which 12 would have made');

          // Two dice, as they come: the first misses, the second makes it.
          const two = (...faces) => ({ die: () => faces.shift() });
          const roll = (d, mode, ...faces) => heroacts.rollDeathSave(d, two(...faces), mode);
          c.eq([roll(fresh, {}, 4, 15).outcome, roll(fresh, { advantage: true }, 4, 15).outcome,
            roll(fresh, { disadvantage: true }, 15, 4).outcome,
            roll(fresh, { advantage: true, disadvantage: true }, 4, 15).outcome],
          ['failure', 'success', 'failure', 'failure'], 'a death save is rolled with advantage or disadvantage when asked');
          const champion = derive(makeChar({ classes: [{ class: 'fighter', level: 18, subclass: 'champion' }] }), sources);
          c.eq(heroacts.deathEdge(champion), { advantage: true, disadvantage: false, twenty: 18 }, 'Survivor speaks of death saves');
          c.eq([roll(champion, {}, 4, 15).outcome, roll(champion, { disadvantage: true }, 4, 15).outcome],
            ['success', 'failure'], 'so theirs has advantage by itself, and one of each is neither');
          c.eq([roll(champion, {}, 4, 18).outcome, roll(fresh, { advantage: true }, 4, 18).outcome],
            ['revive', 'success'], 'and 18 is a 20 for them alone');
          const cursed = { ...fresh, disadvantages: [{ mode: 'disadvantage', on: 'Death Saving Throws' }] };
          c.eq(roll(cursed, {}, 15, 4).outcome, 'failure', 'a rule can make it harder too');
          c.eq(heroacts.deathEdge({ ...fresh, advantages: [{ on: 'Dexterity saving throws' }] }).advantage, false,
            'another save is not this one');
          const warded = { ...fresh, saves: { ...fresh.saves, con: { ...fresh.saves.con, bonus: 2 } } };
          c.eq(heroacts.rollDeathSave(warded, { die: () => 8 }).outcome, 'success', 'what is added to every save is added here');

          let hero = engine.gainTemp(makeChar({ hp: { current: 20 } }), 8);
          hero = engine.gainTemp(hero, 5);
          c.eq(hero.hp.temp, 8, 'the higher stays, and they do not add up');
          const hit = engine.applyDamage({ hp: hero.hp, hpMax: 40 }, -10);
          c.eq([hit.hp, hit.temp], [18, 0], '10 damage on 8 temporary costs 2');
        },
      },
      {
        id: 'one_dc_for_each_class',
        title: 'Every class has its own save DC',
        run(c, { sources }) {
          c.feature('combat', 'spells', 'save-dc');
          const abilities = { str: 10, dex: 10, con: 10, int: 14, wis: 18, cha: 10 };
          const both = derive(makeChar({ abilities,
            classes: [{ class: 'cleric', level: 5 }, { class: 'wizard', level: 3 }] }), sources);
          c.eq(both.saveDcs.map((x) => [x.class, x.saveDc, x.attackBonus]),
            [['cleric', 15, 7], ['wizard', 13, 5]], 'cleric 15, wizard 13');
          c.eq(both.spellcasting.saveDc, 15, 'the old field is the first caster\'s');
          const dc = (spell) => heroacts.castingFor(both, spell).saveDc;
          c.eq([dc({ name: 'Fireball', classes: ['Sorcerer', 'Wizard'] }),
            dc({ name: 'Sacred Flame', classes: ['Cleric'] }),
            dc({ name: 'Light', classes: ['Cleric', 'Wizard'] })], [13, 15, 15], 'each spell by its own class');

          const monk = derive(makeChar({ abilities: { ...abilities, wis: 16 },
            classes: [{ class: 'monk', level: 5, subclass: sources.classes.find((x) => x.id === 'monk').subclasses[0].id }] }), sources);
          c.eq([monk.saveDcs[0].saveDc, monk.spellcasting], [14, null], 'a monk has one without a spell');
          const hand = monk.actions.find((a) => a.save);
          c.eq(hand?.saveDc, 14, 'and their action carries it');
          c.ok(/DEX save, DC 14/.test(heroacts.useAction(hand, {}, monk).told[0].text), 'and says it');

          const worded = (id, level, sub) => derive(makeChar({ abilities: { ...abilities, str: 18, dex: 16 },
            classes: [{ class: id, level, subclass: sub }] }), sources).saveDcs.map((x) => x.saveDc);
          c.eq([worded('rogue', 4), worded('rogue', 5)], [[], [14]], 'Cunning Strike goes by Dexterity');
          c.eq(worded('barbarian', 14, sources.classes.find((x) => x.id === 'barbarian').subclasses[0].id),
            [17], 'Intimidating Presence goes by Strength');

          const sorc = derive(makeChar({ abilities, toggles: { 'innate-sorcery': 'on' },
            classes: [{ class: 'cleric', level: 1 }, { class: 'sorcerer', level: 1 }] }), sources);
          c.eq(sorc.saveDcs.map((x) => x.saveDc), [14, 11], 'Innate Sorcery is for the sorcerer\'s spells');
        },
      },
      {
        id: 'one_attack_for_both_screens',
        title: 'Play and Combat roll the same attack',
        why: 'Combat had its own copy, and a Champion never scored a critical hit on 19 in it.',
        run(c, { sources }) {
          c.feature('combat', 'attacks', 'shared-acts');
          const champion = sources.classes.find((x) => x.id === 'fighter').subclasses[0].id;
          const d = derive(makeChar({ classes: [{ class: 'fighter', level: 5, subclass: champion }] }), sources);
          const always = (n) => ({ die: (sides) => Math.min(n, sides) });
          const atk = { ...d.attacks[0], damage: '1d6' };
          c.ok(heroacts.rollAttack(atk, d, { rng: always(19) }).crit, 'a Champion crits on 19');
          c.ok(!heroacts.rollAttack(atk, { ...d, critRange: 20 }, { rng: always(19) }).crit, 'nobody else does');

          const sneak = [{ dice: '3d6', type: 'piercing', source: 'Sneak Attack' }];
          const plain = heroacts.rollAttack(atk, d, { rng: always(2), extraDamage: sneak });
          const crit = heroacts.rollAttack(atk, { ...d, critRange: 2 }, { rng: always(2), extraDamage: sneak });
          c.eq([plain.damageParts[1].amount, crit.damageParts[1].amount], [6, 12], 'extra dice ride along, and double');

          const brewed = { ...d, triggers: [{ on: 'nat_roll', natRange: [1], rollTable: 'Luck', from: 'Fool' }],
            rollTables: [{ name: 'Luck', die: 'd4', entries: [{ text: 'a coin' }] }] };
          const one = heroacts.rollAttack(atk, brewed, { rng: always(1) });
          c.eq(one.told.map((t) => t.text), ['Luck (1): a coin'], 'a natural 1 sets the homebrew off');
          c.ok(one.events.some((e) => e.type === 'homebrew_trigger'), 'and it is in the events');

          const costly = { name: 'Flurry', cost: { resource: 'Second Wind', amount: 1 } };
          const hero = makeChar();
          const max = d.resources.find((x) => x.name === 'Second Wind').max;
          c.eq(heroacts.useAction(costly, hero, d).patch.resourceState, { 'Second Wind': max - 1 }, 'an action is paid for');
          const spent = { ...hero, resourceState: { 'Second Wind': 0 } };
          c.ok(heroacts.useAction(costly, spent, derive(spent, sources)).error, 'or refused');
          c.eq(heroacts.takeDeathSave({ hp: { current: 4 } }, { outcome: 'revive' }).counted, false,
            'a death save rolled for somebody healed meanwhile does not count');
        },
      },
      {
        id: 'casting_rolls_the_spell',
        title: 'A casting rolls its dice at the slot used, and names the save',
        why: 'Cast spent the slot and rolled nothing.',
        run(c, { sources, mechanics, spells }) {
          c.feature('combat', 'spells', 'casting');
          const always = (n) => ({ die: (sides) => Math.min(n, sides) });
          const abilities = { str: 10, dex: 10, con: 10, int: 18, wis: 14, cha: 16 };
          const hero = (cls, level, more = {}) => derive(makeChar({ abilities, classes: [{ class: cls, level }], ...more }), sources);
          const wizard = hero('wizard', 9);
          const plan = (name, d = wizard, slotLevel = undefined) => {
            const spell = spells.find((x) => x.name === name);
            return spellcast.planSpell(spell, mechanics[spell.id], d, { slotLevel });
          };
          const words = (...a) => spellcast.planWords(plan(...a));

          c.eq(words('Fireball'), '8d6 fire, DEX save DC 16', 'Fireball at its own level');
          c.eq(words('Fireball', wizard, 5), '10d6 fire, DEX save DC 16', 'and from a level 5 slot');
          const boom = spellcast.rollSpell(plan('Fireball', wizard, 5), wizard, { rng: always(3) });
          c.eq([boom.sum, boom.rolls.length, boom.rolls[0].faces.length], [30, 1, 10], 'ten dice are rolled');
          c.eq(boom.line, '30 fire damage, DEX save DC 16', 'and it says so in one line');
          c.eq(boom.rolls[0].why, 'half on a save', 'with what a save does');

          c.eq([1, 5, 11, 17].map((n) => plan('Fire Bolt', hero('wizard', n)).dice), ['1d10', '2d10', '3d10', '4d10'],
            'a cantrip grows with the caster');
          const lock = hero('warlock', 5);
          const blast = spellcast.rollSpell(plan('Eldritch Blast', lock), lock, { rng: always(20) });
          c.eq(blast.rolls.map((x) => [x.total, x.crit, x.extra]), [[26, true, '20 force damage'], [26, true, '20 force damage']],
            'two beams, two attack rolls, and a critical hit doubles the dice');
          c.eq(blast.events.map((e) => e.type), ['crit', 'crit'], 'each on the record, with no weapon attack beside it');
          const agony = { ...lock, spellcasting: { ...lock.spellcasting,
            damageBonuses: [{ spell: 'Eldritch Blast', bonus: 3 }] } };
          c.eq(plan('Eldritch Blast', agony).dice, '1d10+3', 'Agonizing Blast is in it');
          c.eq(spellcast.rollSpell(plan('Fire Bolt'), wizard, { rng: always(1) }).rolls[0].extra, 'A miss', 'a natural 1 deals nothing');

          c.eq(words('Magic Missile', wizard, 3), '5 x 1d4+1 force', 'darts by the slot, with no roll to hit');
          c.eq(words('Cure Wounds', hero('cleric', 5), 2), 'heals 4d8+2', 'healing, with the Wisdom in it');
          c.eq(words('False Life', wizard, 2), '2d4+9 temporary hit points', 'temporary ones');
          c.eq(words('Heal', hero('cleric', 13), 7), 'heals 80', 'and healing with no dice');
          c.eq(words('Hold Person'), 'WIS save DC 16', 'a spell without damage names its save');
          c.eq(words('Spiritual Weapon', hero('cleric', 5)), '1d8+2 force', 'the modifier its text adds');
          c.eq(words('Flame Strike', hero('cleric', 11), 6), '6d6 fire and 6d6 radiant, DEX save DC 14', 'two kinds of damage in one');
          c.eq(words('Ice Knife', wizard, 2), '1d10 piercing, then 3d6 cold, DEX save DC 16', 'and a burst after');
          c.eq(plan('Sunburst', hero('wizard', 15)).half, true, 'half on a save, where only the text says so');
          c.eq(['Teleport', 'Wish', 'Contact Other Plane', 'Shield', 'Bless', 'Glyph of Warding'].map((n) => plan(n)),
            [null, null, null, null, null, null], 'what rolls nothing when it is cast stays text');
          c.eq(plan('Fire Bolt', hero('sorcerer', 1, { toggles: { 'innate-sorcery': 'on' } })).advantage, true, 'Innate Sorcery gives advantage');
          c.eq(plan('Fire Bolt').advantage, false, 'to nobody else');

          const both = hero('cleric', 1);
          const two = derive(makeChar({ abilities, classes: [{ class: 'cleric', level: 5 }, { class: 'wizard', level: 3 }] }), sources);
          c.eq([plan('Fireball', two).dc, plan('Sacred Flame', two).dc, plan('Sacred Flame', both).dc], [15, 13, 12], 'the DC of its own class');

          // Whatever is rolled has to stand in the book.
          let ran = 0;
          const wrong = [];
          const all = { ...wizard, level: 1, saveDcs: ['Bard', 'Cleric', 'Druid', 'Paladin', 'Ranger', 'Sorcerer', 'Warlock', 'Wizard']
            .map((name) => ({ name, spells: true, mod: 0, saveDc: 13, attackBonus: 5 })) };
          for (const spell of spells) {
            const p = spellcast.planSpell(spell, mechanics[spell.id], all);
            if (!p) continue;
            ran += 1;
            const book = spell.text.replace(/\s+/g, ' ');
            for (const x of [p, p.also, p.then].filter((y) => y?.dice)) {
              if (p.kind === 'temp' && p.dice === '0') continue;
              const [dice, flat] = x.dice.split('+');
              if (!book.includes(dice) || (flat && !book.includes(flat))) wrong.push(`${spell.name}: ${x.dice}`);
              if (x.type && !new RegExp(`\\b${x.type}\\b`, 'i').test(book)) wrong.push(`${spell.name}: ${x.type}`);
            }
            const names = { str: 'Strength', dex: 'Dexterity', con: 'Constitution', int: 'Intelligence', wis: 'Wisdom', cha: 'Charisma' };
            if (p.save && !new RegExp(`${names[p.save]} sav`, 'i').test(book)) wrong.push(`${spell.name}: ${p.save}`);
            const said = /half as much damage|half the initial damage/i.test(book);
            if (p.save && p.dice && p.half !== said && spell.name !== 'Storm of Vengeance') wrong.push(`${spell.name}: half`);
          }
          c.eq(wrong, [], 'dice, damage type, save and half all stand in the spell\'s own text');
          c.ok(ran > 100, 'for a hundred spells and more', String(ran));
        },
      },
      {
        id: 'paying_for_a_spell',
        title: 'Which slot, and what it costs',
        run(c, { sources, spells }) {
          c.feature('combat', 'spells', 'slots');
          const hero = makeChar({ classes: [{ class: 'wizard', level: 9 }], slotState: { 3: 3 } });
          const d = derive(hero, sources);
          const spell = (name) => spells.find((x) => x.name === name);
          c.eq(spellcast.slotChoices(d.spellcasting, spell('Fireball')).map((x) => x.level), [4, 5], 'the slots that are left');
          c.eq(spellcast.slotChoices(d.spellcasting, spell('Shield')).map((x) => x.level), [1], 'one answer when more does nothing');
          c.eq(spellcast.payFor(hero, d, spell('Fireball')), { level: 4, patch: { slotState: { 3: 3, 4: 1 } } }, 'the lowest that fits');
          c.eq(spellcast.payFor(hero, d, spell('Fireball'), { slot: { level: 5, pact: false } }).patch.slotState, { 3: 3, 5: 1 }, 'or the one picked');
          c.ok(spellcast.payFor(hero, d, spell('Fireball'), { slot: { level: 3, pact: false } }).error, 'which may be gone by now');
          c.eq(spellcast.payFor(hero, d, spell('Fire Bolt')), { level: 0, patch: {} }, 'a cantrip is free');
          const none = { ...hero, slotState: { 1: 4, 2: 3, 3: 3, 4: 3, 5: 1 } };
          c.ok(/No slot/.test(spellcast.payFor(none, derive(none, sources), spell('Shield')).error), 'nothing left, nothing cast');

          const lock = derive(makeChar({ classes: [{ class: 'warlock', level: 5 }, { class: 'wizard', level: 5 }] }), sources);
          const kinds = (pact) => spellcast.slotChoices(lock.spellcasting, spell('Fireball'), pact);
          c.eq([kinds(true), kinds(false)], [[{ level: 3, pact: true }], [{ level: 3, pact: false }]], 'each kind of slot by itself');
        },
      },
      {
        id: 'extra_dice_on_an_attack',
        title: 'Sneak Attack, Divine Smite and Rage ride on an attack',
        why: 'The dice were worked out and shown as text, and a critical hit was doubled by hand.',
        run(c, { sources }) {
          c.feature('combat', 'attacks', 'extra-dice');
          const always = (n) => ({ die: (sides) => Math.min(n, sides) });
          const gear = (name) => ({ ...sources.equipment.weapons.find((x) => x.name === name), kind: 'weapon', id: name, equipped: true, qty: 1 });
          const abilities = { str: 16, dex: 16, con: 10, int: 10, wis: 14, cha: 16 };
          const hero = (cls, level, more = {}, names = ['Rapier', 'Greatclub', 'Shortbow']) => derive(makeChar({ abilities,
            inventory: names.map(gear), classes: [{ class: cls, level, subclass: null }], ...more }), sources);
          const atk = (d, name) => d.attacks.find((a) => a.name === name);
          const fits = (d, x) => d.attacks.filter(x.fits).map((a) => a.name).sort();

          const rogue = hero('rogue', 5);
          const [sneak] = heroacts.extrasFor(rogue);
          c.eq([sneak.name, sneak.dice, sneak.once], ['Sneak Attack', '3d6', true], 'a level 5 rogue has 3d6');
          c.eq(fits(rogue, sneak), ['Rapier', 'Shortbow'], 'with a finesse or a ranged weapon');
          c.eq(heroacts.asDamage(atk(rogue, 'Rapier'), [sneak])[0].type, 'piercing', 'of the weapon\'s own kind');
          const roll = (n) => heroacts.rollAttack(atk(rogue, 'Rapier'), rogue, { rng: always(n),
            extraDamage: heroacts.asDamage(atk(rogue, 'Rapier'), [sneak]) });
          c.eq([roll(6).damageParts[1].amount, roll(20).damageParts[1].amount], [18, 36], 'and a critical hit doubles them');

          const paladin = hero('paladin', 5, {}, ['Longsword']);
          c.eq(spellcast.smites(paladin).map((w) => [w.key, w.dice]), [['free', '2d8'], ['slot-1', '2d8'], ['slot-2', '3d8']],
            'a smite is free once, then by slot');
          const spent = hero('paladin', 5, { resourceState: { 'Free Divine Smite': 0 }, slotState: { 1: 4, 2: 2 } }, ['Longsword']);
          c.eq(spellcast.smites(spent), [], 'and there is none with nothing left');
          c.eq(spellcast.smites(rogue), null, 'nor for a rogue');
          const [radiant] = heroacts.extrasFor(hero('paladin', 11, {}, ['Longsword']));
          c.eq([radiant.name, radiant.always, radiant.once], ['Radiant Strikes', true, false], 'Radiant Strikes is in every melee hit');

          c.eq(heroacts.extrasFor(hero('ranger', 5, { concentration: "Hunter's Mark" })).map((x) => [x.name, x.dice, x.once]),
            [["Hunter's Mark", '1d6', false]], 'a mark that is held adds its die');
          c.eq(heroacts.extrasFor(hero('ranger', 5)), [], 'and one that is not does not');

          const barb = makeChar({ classes: [{ class: 'barbarian', level: 5 }] });
          const calm = derive(barb, sources);
          const on = heroacts.setStance(barb, calm, 'rage', 'raging');
          c.eq([on.patch.resourceState, on.patch.toggles.rage, on.events.length], [{ Rage: 2 }, 'raging', 1], 'raging spends one of three');
          const mad = { ...barb, ...on.patch };
          c.eq(derive(mad, sources).attacks[0].damageBonus - calm.attacks[0].damageBonus, 2, 'and its bonus is in the attack');
          c.eq(heroacts.setStance(mad, derive(mad, sources), 'rage', 'raging').patch.resourceState, undefined, 'once, not twice');
          c.eq(heroacts.setStance(mad, derive(mad, sources), 'rage', 'calm').patch.resourceState, undefined, 'calming down gives none back');
          const tired = { ...barb, resourceState: { Rage: 0 } };
          c.ok(heroacts.setStance(tired, derive(tired, sources), 'rage', 'raging').error, 'and with none left there is no raging');
        },
      },
      {
        id: 'magic_weapon_in_the_pack',
        title: 'A +1 longsword hits and hurts for one more, and +1 armour adds one',
        why: 'A magic weapon was a name in the pack, with no attack.',
        run(c, { sources, magicItems }) {
          c.feature('inventory', 'magic-items', 'attacks');
          const books = { equipment: sources.equipment, items: magicItems };
          const entry = (name) => magicItems.find((m) => m.name === name);
          const on = (name, base) => {
            const made = madeOn(entry(name), books.equipment);
            return { ...forge(entry(name), made.bases.find((b) => b.name === base) || made.bases[0], made), equipped: true };
          };
          const hero = (...inventory) => derive(makeChar({ classes: [{ class: 'fighter', level: 5 }],
            abilities: { str: 16, dex: 14, con: 14, int: 10, wis: 10, cha: 10 }, inventory,
            toggles: { 'weapon-mastery-fighter-2': 'longsword' } }), sources);
          const swing = (...inventory) => {
            const a = hero(...inventory).attacks.find((x) => x.kind === 'weapon');
            return [a.name, a.attackBonus, a.damage, a.damageBonus, a.damageTypes[0]];
          };
          c.eq(swing(on('Weapon, +1', 'Longsword')), ['Longsword, +1', 7, '1d8', 4, 'slashing'], 'Str 16 at level 5: +7 and 1d8+4');
          c.ok(hero(on('Weapon, +1', 'Longsword')).attacks.find((x) => x.kind === 'weapon').masteryReady, 'its mastery is the longsword\'s');
          const tongue = on('Berserker Axe', 'Greataxe');
          c.eq(swing(tongue), ['Berserker Axe (Greataxe)', 6, '1d12', 3, 'slashing'], 'a bonus that asks for attunement waits for it');
          c.eq(swing({ ...tongue, attuned: true }).slice(1, 4), [7, '1d12', 4], 'and then counts');
          c.eq(swing({ ...on('Sun Blade'), attuned: true }), ['Sun Blade', 8, '1d8', 5, 'radiant'], 'the entry\'s own kind of damage');
          c.eq(swing({ ...on('Staff of Striking'), attuned: true }), ['Staff of Striking', 9, '1d6', 6, 'bludgeoning'], 'a staff that is wielded');
          c.eq(swing({ ...on('Weapon, +1', 'Longsword'), bonus: 40 })[1], 9, 'no bonus is more than 3');

          c.eq(hero(on('Armor, +2', 'Plate Armor')).ac, 20, 'plate and two');
          c.eq(hero(on('Armor, +1', 'Chain Shirt')).ac, 16, 'the Dexterity of a chain shirt, and one');
          c.eq(hero(on('Shield, +3')).ac, 17, 'a shield, and three more');
          c.eq(hero(on('Armor, +1', 'Plate Armor'), on('Shield, +1')).ac, 22, 'both at once');
          c.eq(hero(on('Shield of the Cavalier')).ac, 14, 'an unattuned shield is a shield');
          c.eq(madeOn(entry('Arrow-Catching Shield'), books.equipment).bonus, 0, 'a bonus against arrows only is not one to AC');

          const bases = (name) => madeOn(entry(name), books.equipment)?.bases.map((b) => b.name);
          c.eq(bases('Vorpal Sword'), ['Glaive', 'Greatsword', 'Longsword', 'Scimitar'], 'the ones its entry names');
          c.eq(bases('Weapon, +1').length, 38, 'any weapon is any weapon');
          c.ok(!bases('Defender').includes('Longbow') && bases('Defender').includes('Whip'), 'a melee one is melee');
          c.eq([bases('Mithral Armor').includes('Hide Armor'), bases('Mithral Armor').length], [false, 8], 'except means except');
          c.eq([bases('Ammunition, +1'), bases('Cloak of Protection')], [undefined, undefined], 'an arrow and a cloak are neither');
          const none = magicItems.filter((m) => ['Weapon', 'Armor'].includes(m.kind) && !/Ammunition/.test(m.name) && !bases(m.name)?.length);
          c.eq(none.map((m) => m.name), [], 'every weapon and armour in the book can be made');
          const own = (kind, text = '') => madeOn({ name: 'X', kind, text }, books.equipment);
          c.eq([own('Weapon (longsword)', 'You gain a +2 bonus to attack and damage rolls made with this magic weapon.').bonus,
            own('Weapon (any sword)').bases.map((b) => b.name)],
          [2, ['Greatsword', 'Longsword', 'Rapier', 'Scimitar', 'Shortsword']], 'a DM\'s own, as an import writes it');

          c.eq(entriesNamed('Weapon, +1, +2, or +3', magicItems).map((m) => m.name), ['Weapon, +1', 'Weapon, +2', 'Weapon, +3'], 'an old pack\'s one name is three');
          c.ok(unmade({ name: 'Flame Tongue', kind: 'magic' }, books), 'what a hoard gave can be made from the pack');
          c.eq([unmade(tongue, books), unmade({ name: 'Rope', kind: 'gear' }, books)], [null, null], 'once, and only magic');
          c.eq(['+1 longsword', 'Longsword +1', 'plate armor, +2', 'longsword'].map((n) => byName(n, books)?.item.name),
            ['Longsword, +1', 'Longsword, +1', 'Plate Armor, +2', 'Longsword'], 'typed in, whichever way round');
          c.eq(byName('A silver key', books), null, 'and a key is a key');
          const plain = { ...sources.equipment.weapons.find((w) => w.name === 'Longsword'), kind: 'weapon', equipped: true };
          c.eq(swing(plain).slice(1, 4), [6, '1d8', 3], 'an old sword is what it was');
        },
      },
      {
        id: 'small_numbers',
        title: 'The small numbers of the rules audit',
        run(c, { sources, engine }) {
          c.feature('combat', 'training', 'carrying');
          const gear = [...sources.equipment.weapons, ...sources.equipment.armor];
          const item = (name, more = {}) => ({ ...gear.find((x) => x.name === name), equipped: true, qty: 1, ...more });
          const ten = { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 10 };
          const of = (cls, inventory = [], more = {}) => derive(makeChar({ abilities: ten, inventory,
            classes: [{ class: cls, level: 1 }], ...more }), sources);

          const hurt = (n) => engine.applyDamage({ hp: { current: 200 }, hpMax: 200, concentrating: 'x' }, -n).concentrationDc;
          c.eq([hurt(80), hurt(25), hurt(3)], [30, 12, 10], 'a concentration DC stops at 30');
          c.eq(engine.concentrationSave(0, 80, { die: () => 10 }).dc, 30, 'in both places');

          for (const name of ['Brooch of Shielding', 'Ring of Mind Shielding', 'Shield Guardian amulet', 'Potion of Shield']) {
            c.eq(of('fighter', [{ name, kind: 'magic', equipped: true }]).ac, 10, `${name} is not a shield`);
          }
          for (const name of ['Shield', 'Shield +1', 'Shield, +1, +2, or +3', 'Sentinel Shield', 'Shield of the Cavalier']) {
            c.eq(of('fighter', [{ name, kind: 'magic', equipped: true }]).ac, 12, `${name} is`);
          }

          c.eq(of('fighter', [item('Dart', { qty: 10 })]).carried, 2.5, 'ten darts are two and a half pounds');
          c.eq(of('fighter', [], { species: 'goliath', abilities: { ...ten, str: 16 } }).capacity, 480, 'a Goliath carries as Large');
          c.eq(of('fighter', [], { abilities: { ...ten, str: 16 } }).capacity, 240, 'a Human does not');

          const rage = { toggles: { rage: 'raging' } };
          const plated = of('barbarian', [item('Plate Armor')], rage);
          c.eq([plated.resistances, plated.toggleState.rage], [[], 'calm'], 'no rage in heavy armour');
          c.eq(of('barbarian', [item('Hide Armor')], rage).resistances.length, 3, 'only in heavy armour');

          const wiz = of('wizard', [item('Greatsword'), item('Plate Armor'), item('Dagger')]);
          c.eq([wiz.attacks[1].attackBonus, wiz.attacks[2].attackBonus], [0, 2], 'no proficiency bonus for a wizard\'s greatsword');
          c.eq([wiz.speeds.walk, wiz.untrained, wiz.attacks[1].disadvantage, wiz.saves.dex.disadvantage, wiz.saves.wis.disadvantage],
            [20, ['Plate Armor'], true, true, false], 'plate on a wizard slows and hampers');
          c.eq(of('fighter', [item('Plate Armor')], { abilities: { ...ten, str: 15 } }).speeds.walk, 30, 'and not a strong fighter');
          c.eq(of('wizard', [item('Shield')]).ac, 10, 'an untrained shield adds nothing');
          c.eq(['Rapier', 'Shortsword', 'Greatsword'].map((n) => of('rogue', [item(n)]).attacks[1].proficient),
            [true, true, false], 'a rogue has the finesse and light ones');
          c.eq(['Rapier', 'Shortsword'].map((n) => of('monk', [item(n)]).attacks[1].proficient), [false, true], 'a monk the light ones');
          c.eq(of('wizard', [{ name: 'Moonblade', kind: 'weapon', damage: '1d8 radiant', equipped: true }]).attacks[1].proficient,
            true, 'a weapon no book knows is given the benefit of the doubt');
          c.eq(of('cleric', [item('Plate Armor'), item('Longsword')], { choices: { 'divine-order': 'protector' } })
            .attacks[1].proficient, true, 'a Protector is trained');
          c.eq(of('cleric', [item('Longsword')]).attacks[1].proficient, false, 'another cleric is not');
          c.eq(of('wizard', [item('Longsword'), item('Chain Shirt')], { customFeatures: [{ name: 'Drill', level: 1,
            text: 'You gain proficiency with Martial weapons and training with Medium armor.' }] }).untrained, [], 'homebrew words count');

          const uses = (species, name, level = 5) => derive(makeChar({ species, classes: [{ class: 'fighter', level }] }), sources)
            .resources.find((x) => x.name === name)?.max;
          c.eq([uses('dwarf', 'Stonecunning'), uses('dragonborn', 'Draconic Flight'), uses('goliath', 'Large Form'),
            uses('orc', 'Adrenaline Rush'), uses('orc', 'Relentless Endurance')], [3, 1, 1, 3, 1], 'the species\' uses are counted');
          c.eq([uses('dragonborn', 'Draconic Flight', 4), uses('goliath', 'Large Form', 4)], [undefined, undefined], 'and not before level 5');
        },
      },
      {
        id: 'death_saves',
        title: 'Death saves are bounded and reach a conclusion',
        run(c, { engine }) {
          c.feature('combat', 'death-saves');
          const rng = seededRng(11);
          const seen = new Set();
          for (let i = 0; i < 600; i += 1) {
            const r = engine.deathSave(rng);
            seen.add(r.outcome);
            c.ok(r.successes + r.failures <= 2,
              'a single death save never moves the track by more than two');
            if (c.failures.length) break;
          }
          // All four documented outcomes must be reachable, or a rule is dead.
          for (const outcome of ['revive', 'critical failure', 'success', 'failure']) {
            c.ok(seen.has(outcome), `death saves can produce "${outcome}"`);
          }
        },
      },
      {
        id: 'roll_tables',
        title: 'Roll tables use the die, not the entry count',
        run(c, { engine }) {
          c.feature('combat', 'tables');
          // A d20 table with 8 entries: entries 8+ must be far more likely
          // than 1/8 because every roll of 8-20 lands on the last row. Picking
          // an index instead of rolling the die would make it exactly 1/8.
          const table = { die: 'd20', name: 'gym',
            entries: Array.from({ length: 8 }, (_, i) => ({ n: i + 1, text: `e${i + 1}` })) };
          const rng = seededRng(3);
          let last = 0;
          const N = 4000;
          for (let i = 0; i < N; i += 1) {
            if (engine.rollOnTable(table, rng).entry.n === 8) last += 1;
          }
          const share = last / N;
          c.ok(share > 0.5, 'a short d20 table concentrates on its last entry',
            `last entry came up ${(share * 100).toFixed(1)}% of the time`);
          c.ok(engine.rollOnTable(table, rng).short === true,
            'the table reports that it is shorter than its die');
        },
      },
    ],
  },

  /* ---------------- encounters -------------------------------------- */
  {
    id: 'encounters',
    title: 'Encounter construction',
    why: 'Encounters feed every simulated campaign. If they are malformed or '
       + 'unbounded, every downstream measurement inherits the fault.',
    scenarios: [
      {
        id: 'build',
        title: 'Encounters are built within bounds at every tier',
        run(c, { monsters, enc }) {
          c.feature('encounters');
          const rng = seededRng(21);
          for (const level of [1, 5, 11, 17]) {
            const e = enc.buildEncounter(monsters, [level, level, level, level], rng);
            c.ok(e.monsters.length >= 1, `level ${level}: at least one monster`);
            c.ok(e.monsters.length <= enc.MAX_MONSTERS_DEFAULT,
              `level ${level}: no more than the cap`,
              `got ${e.monsters.length}`);
            for (const m of e.monsters) {
              c.ok(m.hp > 0 && Number.isFinite(m.hp), `${m.name} has finite positive HP`);
              c.ok(Number.isFinite(m.ac), `${m.name} has a finite AC`);
            }
          }
        },
      },
      {
        id: 'monster_turn',
        title: 'Monsters act without producing impossible damage',
        run(c, { monsters, enc }) {
          c.feature('encounters', 'combat');
          const rng = seededRng(33);
          const e = enc.buildEncounter(monsters, [5, 5, 5, 5], rng);
          const party = [{ name: 'PC', hp: 40, hpMax: 40, ac: 16, saves: {} }];
          let turns = 0;
          for (const m of e.monsters) {
            const t = enc.monsterTurn(m, party, rng);
            turns += 1;
            for (const h of t.hits) {
              c.ok(h.amount >= 0 && Number.isFinite(h.amount),
                `${m.name} deals a finite non-negative amount`);
              c.ok(!!h.target, 'every hit names a target');
            }
          }
          c.ok(turns > 0, 'at least one monster took a turn');
        },
      },
    ],
  },

  /* ---------------- spells ------------------------------------------ */
  {
    id: 'spells',
    title: 'Spell mechanics',
    why: 'Half the classes are casters. The coverage gate only means something '
       + 'if the spells it calls executable genuinely execute.',
    scenarios: [
      {
        id: 'file_integrity',
        title: 'The extracted mechanics file is internally consistent',
        run(c, { mechanics, spells }) {
          c.feature('spells');
          const ids = Object.keys(mechanics);
          c.ok(ids.length > 300, 'mechanics exist for the whole SRD spell list',
            `${ids.length} entries`);
          const known = new Set(spells.map((s) => s.id));
          const orphans = ids.filter((id) => !known.has(id));
          c.eq(orphans.length, 0, 'every mechanic maps to a real spell');
          const executable = ids.filter((id) => mechanics[id].executable);
          c.ok(executable.length > 100, 'a substantial number are executable',
            `${executable.length} of ${ids.length}`);
        },
      },
      {
        id: 'executable_spells_execute',
        title: 'Spells marked executable actually resolve',
        run(c, { mechanics, spells, engine }) {
          c.feature('spells', 'combat');
          const rng = seededRng(77);
          const targets = [{ name: 'dummy', ac: 13, hp: 60, hpMax: 60, saves: {} }];
          let ran = 0;
          let failed = 0;
          for (const id of Object.keys(mechanics)) {
            const mech = mechanics[id];
            if (!mech.executable) continue;
            const spell = spells.find((s) => s.id === id);
            if (!spell) continue;
            try {
              const res = engine.resolveSpell(spell, mech, {
                caster: { saveDc: 15, attackBonus: 7, mod: 4 },
                targets, slotLevel: spell.level || null, rng,
              });
              ran += 1;
              if (!Number.isFinite(res.total ?? 0)) failed += 1;
            } catch { failed += 1; }
          }
          c.ok(ran > 100, 'a large sample of executable spells was resolved',
            `${ran} spells`);
          // The claim under test: "executable" is not decoration.
          c.eq(failed, 0, 'every executable spell resolved to a finite result');
        },
      },
    ],
  },

  /* ---------------- integration ------------------------------------- */
  {
    id: 'integration',
    title: 'Features working together',
    why: 'Each piece can be correct while the seams between them are not. '
       + 'These are the journeys a real user actually takes.',
    scenarios: [
      {
        id: 'metrics_are_measured_not_claimed',
        title: 'A measurement is recorded, a bad one is refused, and zero survives',
        run(c) {
          c.feature('gym', 'metrics');
          // A Check of its own, so asserting about failures does not fail US.
          const probe = new Check('probe');

          probe.metric('taps', 3, { unit: 'taps', of: 'q1' });
          c.eq(probe.metrics.get('taps@q1')?.value, 3, 'a reading is stored');
          c.eq(probe.passed, 0, 'measuring is not passing');
          c.eq(probe.failures.length, 0, 'and measuring is not failing');
          c.eq(probe.total, 0,
            'a scenario that only measures still asserted nothing');

          // The reading this whole channel exists to protect: already on
          // screen, nothing spent. A falsy-zero bug turns this into "no data".
          probe.metric('taps', 0, { of: 'already-visible' });
          c.eq(probe.metrics.get('taps@already-visible')?.value, 0,
            'zero is a reading, not an absence');

          // NaN must be refused loudly. A NaN that silently becomes 0 is how
          // a chart ends up lying about a screen nobody checked.
          const bad = probe.metric('taps', NaN, { of: 'broken' });
          c.eq(bad, null, 'a non-finite value is refused');
          c.ok(probe.failures.length === 1
            && /not a finite number/.test(probe.failures[0].label),
          'and it is refused LOUDLY, as a failure',
          JSON.stringify(probe.failures));
          c.ok(!probe.metrics.has('taps@broken'), 'nothing bad was stored');
          probe.metric('taps', Infinity, { of: 'also-broken' });
          c.eq(probe.failures.length, 2, 'Infinity is refused too');

          // `of` keeps rows for different subjects apart; without it one
          // scenario measuring 35 questions would report only the last.
          c.eq(probe.metrics.size, 2, 'each subject keeps its own row');

          // The aggregator: values kept whole, and a mean of nothing is null.
          const g = grade([{ id: 's', scenarios: [
            { id: 'a', total: 1, passed: 1, ok: true, failures: [], features: [],
              metrics: [{ name: 'taps', value: 0, unit: 'taps', of: 'x' },
                { name: 'taps', value: 4, unit: 'taps', of: 'y' }] },
          ] }]);
          c.eq(g.metrics.taps.n, 2, 'both readings counted');
          c.eq(g.metrics.taps.mean, 2, 'the zero is in the mean, not dropped');
          c.eq(g.metrics.taps.min, 0, 'min honours a legitimate zero');
          c.same(g.metrics.taps.values, [0, 4],
            'raw values survive, so a median and an IQR are still recoverable');
          c.ok(!g.bars.some((b) => b.id === 'taps'),
            'and a measurement gates NOTHING - BARS is the commit gate');
        },
      },
      {
        id: 'homebrew_to_sheet_to_sim',
        title: 'Homebrew flows ingest -> engine -> sheet -> simulation',
        async run(c, { hb, sources, sim, monsters, spells, mechanics }) {
          c.feature('integration', 'homebrew', 'sheet', 'simulation');
          const brew = hb.accept(hb.suggest(hb.parse('markdown', [
            '## Gym Integration Path',
            '### Frost Ward',
            'At 3rd level, you gain Resistance to Cold damage.',
            '### Rimeblade',
            'At 6th level, your weapon attacks deal an extra 1d6 Cold damage.',
          ].join('\n\n'), { filename: 'i.md' })));
          brew.class = 'fighter';

          // 1. the engine sees it
          const withBrew = { ...sources, homebrew: [brew] };
          const d = derive(makeChar({
            classes: [{ class: 'fighter', level: 6, subclass: brew.id }],
          }), withBrew);
          c.ok(d.resistances.includes('cold'), 'the brew reaches the derived sheet');

          // 2. the emitted sheet reports the same numbers
          const json = hb.sheetJson(brew, 6, sources);
          c.eq(json.ac, hb.sheetData(brew, 6, sources).derived.ac,
            'the exported sheet agrees with the engine');

          // 3. the simulator can run it
          const run = sim.runCampaign({
            classId: 'fighter', subclassId: brew.id, seed: 1,
            sources: withBrew, monsters, spells, mechanics, maxLevel: 6,
          });
          c.ok(Number.isFinite(run.metrics.stDpr), 'the simulation produces finite damage');
          c.ok(run.metrics.encounters > 0, 'the simulation actually fought something');
          c.eq(run.violations.length, 0, 'no invariant was violated during play',
            JSON.stringify(run.violations.slice(0, 2)));
        },
      },
      {
        id: 'a_simulated_warlock_casts',
        title: 'A simulated warlock spends pact slots, and only the ones it has',
        why: 'The simulator wrote back ordinary slots alone, so it had to pretend '
           + 'a warlock had none, and measured them on cantrips.',
        run(c, { sources, sim, monsters, spells, mechanics }) {
          c.feature('integration', 'simulation', 'pact-magic');
          const levelled = new Set(spells.filter((s) => s.level > 0).map((s) => s.name));
          const run = (classId, maxLevel) => {
            const r = sim.runCampaign({ classId, subclassId: null, seed: 3, sources, monsters,
              spells, mechanics, maxLevel });
            return { ...r, cast: Object.entries(r.coverage.spells)
              .reduce((n, [name, k]) => n + (levelled.has(name) ? k : 0), 0) };
          };
          const one = run('warlock', 1);
          const rests = one.metrics.shortRests + one.metrics.longRests;
          c.ok(one.cast > 0, 'a level 1 warlock casts', `${one.cast} casts`);
          c.ok(one.cast <= rests + 1, 'never more than one slot for each rest', `${one.cast} casts, ${rests} rests`);
          const five = run('warlock', 5);
          c.ok(five.cast > one.cast, 'more slots, more casts', `${five.cast} casts`);
          c.eq(five.violations.length, 0, 'and no rule is broken on the way');
          c.eq(run('fighter', 2).cast, 0, 'a fighter still casts nothing');
        },
      },
      {
        id: 'campaign_determinism',
        title: 'The same seed reproduces a campaign exactly',
        run(c, { sources, sim, monsters, spells, mechanics }) {
          c.feature('integration', 'simulation', 'rng');
          const cfg = { classId: 'fighter', subclassId: null, seed: 4,
            sources, monsters, spells, mechanics, maxLevel: 8 };
          const a = sim.runCampaign(cfg);
          const b = sim.runCampaign(cfg);
          c.same(a.metrics, b.metrics, 'identical seeds give identical metrics');
          const d = sim.runCampaign({ ...cfg, seed: 5 });
          c.ok(JSON.stringify(d.metrics) !== JSON.stringify(a.metrics),
            'a different seed gives a different campaign');
        },
      },
      {
        id: 'reaction_ablation',
        title: 'A reaction changes the numbers only when it fires',
        run(c, { sources, sim, monsters, spells, mechanics }) {
          c.feature('integration', 'simulation', 'reactions');
          const mkBrew = (effects) => ({
            id: 'gym-react', name: 'Gym Reactor', class: 'fighter',
            ruleset: '2024',
            features: [{ id: 'f1', name: 'Stone Skin', level: 3,
              text: 'Gym fixture.', effects }],
          });
          const halver = mkBrew([{ type: 'reaction_option', name: 'Stone Skin',
            action: 'reaction', trigger: 'hit_by_attack',
            response: { kind: 'reduce_damage', halve: true } }]);
          const counter = mkBrew([{ type: 'reaction_option', name: 'Riposte',
            action: 'reaction', trigger: 'takes_damage',
            response: { kind: 'counterattack' } }]);
          const bare = mkBrew([{ type: 'narrative_only' }]);
          const run = (brew, seed) => sim.runCampaign({
            classId: 'fighter', subclassId: 'gym-react', seed,
            sources: { ...sources, homebrew: [brew] },
            monsters, spells, mechanics, maxLevel: 5,
          });

          // Added up over six campaigns. One alone proves nothing either way:
          // a hero who is hurt less lives through more rounds of being hit.
          const taken = { on: 0, off: 0 };
          for (const seed of [1, 2, 3, 4, 5, 6]) {
            const on = run(halver, seed);
            const off = run(bare, seed);
            taken.on += on.metrics.damageTaken;
            taken.off += off.metrics.damageTaken;
            c.ok(on.metrics.reactionsUsed > 0,
              `seed ${seed}: the halve-on-hit reaction fires`,
              `${on.metrics.reactionsUsed} uses`);
            c.eq(off.metrics.reactionsUsed, 0,
              `seed ${seed}: stripped, it cannot`);
          }
          c.ok(taken.on < taken.off, 'halving strictly lowers damage taken',
            `${taken.on} vs ${taken.off}`);

          const on2 = run(counter, 1);
          const off2 = run(bare, 1);
          c.ok(on2.metrics.damageDealt > off2.metrics.damageDealt,
            'a counterattack strictly raises damage dealt',
            `${on2.metrics.damageDealt} vs ${off2.metrics.damageDealt}`);

          c.same(run(halver, 1).metrics, run(halver, 1).metrics,
            'with a reaction in play, the same seed still reproduces exactly');
        },
      },
      {
        id: 'payload_weights',
        title: 'A feature action scores what it DOES, not that it happened',
        run(c, { sources, sim, monsters, spells, mechanics }) {
          c.feature('integration', 'simulation', 'payloads');
          c.eq(sim.featureControlScore({}), 1, 'acting at all is worth one');
          c.eq(sim.featureControlScore({ forcedMove: 15 }), 1.5,
            'a push is worth half a point more');
          c.eq(sim.featureControlScore({
            save: { ability: 'wis' }, conditions: ['frightened', 'prone'],
            forcedMove: 15,
          }), 4.5, 'save + two conditions + push = 4.5');

          // Twin brews, identical but for the payload: control must move.
          const mkBrew = (extra) => ({
            id: 'gym-payload', name: 'Gym Payload', class: 'fighter',
            ruleset: '2024',
            features: [{ id: 'f1', name: 'Warp Step', level: 3,
              text: 'Gym fixture.',
              effects: [{ type: 'action_option', name: 'Warp Step',
                action: 'bonus', cost: null, ...extra }] }],
          });
          const run = (brew) => sim.runCampaign({
            classId: 'fighter', subclassId: 'gym-payload', seed: 1,
            sources: { ...sources, homebrew: [brew] },
            monsters, spells, mechanics, maxLevel: 4,
          });
          const rich = run(mkBrew({
            save: { ability: 'wis', dc: 'spell' },
            conditions: ['frightened'], forcedMove: 15,
          }));
          const flat = run(mkBrew({}));
          // Policy scores feature actions identically regardless of payload
          // (bestAttackScore * 0.9), so both arms choose the same actions at
          // the same moments - only the per-use score differs. Strictness
          // is therefore deterministic, not probabilistic.
          c.ok(rich.metrics.control > flat.metrics.control,
            'the payload strictly raises measured control',
            `${rich.metrics.control} vs ${flat.metrics.control}`);
        },
      },
      {
        id: 'measure_smoke',
        title: 'measure() answers every axis, deterministically',
        run(c, { sources, monsters, spells, mechanics, vec }) {
          c.feature('simulation', 'vectors');
          const base = { sources, monsters, spells, mechanics, maxLevel: 3 };
          const a = vec.measure('fighter', null, base, 1);
          const b = vec.measure('fighter', null, base, 1);
          for (const ax of vec.AXES) {
            c.ok(Number.isFinite(a[ax]), `${ax} is a finite number`, String(a[ax]));
          }
          c.same(a, b, 'measuring twice gives the same numbers');
        },
      },
      {
        id: 'vectors_artifact_watchdog',
        title: 'The published corpus artifact stays internally sane',
        async run(c, { vec }) {
          c.feature('simulation', 'vectors');
          const v = await vec.loadVectors();
          if (!v) {
            // No artifact is an honest state (fresh clone) - what matters
            // is that the loader says so rather than inventing one.
            c.ok(true, 'no artifact on this server - the loader returned null');
            c.ok(v === null, 'null, not a fabricated shape');
            return;
          }
          c.same(v.axes, vec.AXES,
            'the artifact was built on the axes the code projects against');
          for (const ax of vec.AXES) {
            c.ok((v.stats?.[ax]?.sd ?? 0) > 0,
              `${ax} is alive - a dead axis separates nothing`);
          }
          const tie = v.diagnostics?.tieRate;
          c.ok(Number.isFinite(tie) && tie >= 0 && tie <= 1,
            `tieRate is recorded honestly (${tie})`);
          c.eq(v.vectors.length, v.counts.simulated + v.counts.cached,
            'every vector is accounted for');
        },
      },
      {
        id: 'play_persists',
        title: 'Damage taken in play survives a save, reload and re-derive',
        async run(c, { db, sources, engine }) {
          c.feature('integration', 'play', 'storage', 'derive');
          const ch = makeChar({ id: 'gym-journey' });
          const d0 = derive(ch, sources);
          const hit = engine.applyDamage(
            { hp: { current: d0.hp.max }, hpMax: d0.hp.max }, -11,
          );
          ch.hp = { ...d0.hp, current: hit.hp };
          await db.put('characters', ch);

          const back = await db.get('characters', ch.id);
          const d1 = derive(back, sources);
          c.eq(d1.hp.current, d0.hp.max - 11, 'the wound is still there after reload');
          c.eq(d1.hp.max, d0.hp.max, 'the maximum did not drift');

          // And re-deriving repeatedly must not heal it - the exact bug that
          // a stale stored maximum caused once already.
          const d2 = derive(derive(back, sources) && back, sources);
          c.eq(d2.hp.current, d0.hp.max - 11,
            're-deriving does not quietly restore hit points');
        },
      },
      {
        id: 'levelling',
        title: 'Levelling up raises HP and proficiency without losing play state',
        async run(c, { db, sources }) {
          c.feature('integration', 'derive', 'storage');
          const ch = makeChar({ id: 'gym-levelup',
            classes: [{ class: 'fighter', level: 4, subclass: null }] });
          const before = derive(ch, sources);
          ch.hp = { ...before.hp, current: before.hp.max - 5 };
          ch.conditions = ['frightened'];
          await db.put('characters', ch);

          const loaded = await db.get('characters', ch.id);
          loaded.classes = [{ class: 'fighter', level: 5, subclass: null }];
          const after = derive(loaded, sources);
          c.ok(after.hp.max > before.hp.max, 'levelling raises maximum HP');
          c.eq(after.proficiencyBonus, 3, 'level 5 raises proficiency to +3');
          c.eq(after.hp.current, before.hp.max - 5,
            'the wound carried over rather than being healed by levelling');
          c.ok(after.conditions.includes('frightened'), 'conditions survive levelling');
        },
      },
      {
        id: 'inventory_changes_ac',
        title: 'Equipping armour changes AC through the same engine',
        run(c, { sources, equipment }) {
          c.feature('integration', 'inventory', 'derive');
          // equipment is a DICT of categories (weapons / armor / gear), not a
          // flat list, and each armour's `ac` is prose like "11 + Dex modifier"
          // that derive() has to parse.
          const armours = equipment?.armor || [];
          c.ok(armours.length > 0, 'the compendium carries armour');
          const heavy = armours.find((a) => /chain mail|plate/i.test(a.name || ''));
          c.ok(!!heavy, 'a heavy armour exists to test with');
          if (!heavy) return;

          const naked = derive(makeChar(), sources);
          const armoured = derive(
            makeChar({ inventory: [{ ...heavy, equipped: true, qty: 1 }] }),
            sources,
          );
          c.ok(armoured.ac !== naked.ac, 'wearing armour changes AC',
            `naked ${naked.ac} vs ${heavy.name} ${armoured.ac}`);
          c.ok(armoured.ac >= 14, 'heavy armour produces a plausible AC',
            `${heavy.name} gave ${armoured.ac}`);
          c.ok(!!armoured.acSource, 'the sheet says WHERE the AC came from');
          c.ok(/\d/.test(String(heavy.ac)), 'armour AC is parsed from its prose value');
        },
      },
    ],
  },

  /* ---------------- DM tools --------------------------------------- */
  {
    id: 'dmtools',
    title: 'DM tools',
    why: 'These run a live session with no network. A loot table that can '
       + 'produce an illegal result, or a generator that is not reproducible '
       + 'from its seed, fails at the table where it cannot be debugged.',
    scenarios: [
      {
        id: 'bands_become_classes',
        title: 'The runner marks the active row and every band as classes, not inline colour',
        why: 'CSS cannot animate what it cannot select. The turn sweep, the '
           + 'bloodied flash and the down alarm all hang off these classes; '
           + 'the band names themselves stay what the wire has always '
           + 'carried (bands_agree_across_the_wire).',
        run(c, { dm, sources }) {
          c.feature('dm', 'runner', 'fightmood');
          const r = dm.runner;
          r.reset();
          r.addCustom({ name: 'Whole', ac: 12, hp: 10, initMod: 5 });
          r.addCustom({ name: 'Bloody', ac: 12, hp: 10, initMod: 3 });
          r.addCustom({ name: 'Flat', ac: 12, hp: 10, initMod: 1 });
          const ids = r.state.combatants.map((x) => x.id);
          r.applyTo(ids[1], -6);
          r.applyTo(ids[2], -99);
          r.rollInitiative();
          const panel = r.runnerPanel({ characters: [], sources, monsters: [], redraw() {} });
          c.eq(panel.querySelectorAll('.combatant').length, 3, 'three rows');
          c.eq(panel.querySelectorAll('.combatant.is-active').length, 1,
            'exactly one row is the active turn');
          c.ok(!!panel.querySelector('.combatant.is-down'), 'the one at zero is marked down');
          c.ok(!!panel.querySelector('.hp-bloodied'), 'half or less wears the bloodied class');
          c.ok(!!panel.querySelector('.hp-down'), 'zero wears the down class');
          c.ok(![...panel.querySelectorAll('.combatant span')]
            .some((s) => /color:/.test(s.getAttribute('style') || '')),
          'no hit-point span carries an inline colour any more');
          r.reset();
        },
      },
      {
        id: 'fight_mood_follows_started',
        title: 'The fight mood is one root attribute that lives and dies with the fight',
        why: 'Candlelight while a fight runs is chrome, not state: derived '
           + 'from started on every reset, adopt and roll, never stored, so '
           + 'it cannot outlive the fight on any seat.',
        run(c, { dm }) {
          c.feature('fightmood');
          const r = dm.runner;
          r.reset();
          c.ok(!document.documentElement.dataset.fight, 'no fight, no mood');
          r.addCustom({ name: 'Mood', ac: 10, hp: 5, initMod: 0 });
          r.rollInitiative();
          c.eq(document.documentElement.dataset.fight, 'on', 'rolling initiative lights it');
          r.reset();
          c.ok(!document.documentElement.dataset.fight, 'and clearing the fight puts it out');
          r.adopt({ combatants: [{ id: 'c9', name: 'Remote', hp: 3, hpMax: 3, ac: 10,
            kind: 'monster', side: 'enemy', init: 4, conditions: [] }],
          round: 2, turn: 0, started: true });
          c.eq(document.documentElement.dataset.fight, 'on',
            'a player seat adopting a running fight lights it too');
          r.adopt({ combatants: [], round: 0, turn: 0, started: false });
          c.ok(!document.documentElement.dataset.fight,
            'and adopting the empty snapshot after a clear puts it out');
          r.reset();
        },
      },
      {
        id: 'hoards_are_legal',
        title: 'Hoards are legal and scale at every CR band',
        run(c, { tables, magicItems, dm }) {
          c.feature('dm', 'loot');
          if (!tables) { c.ok(false, 'dm-tables.json loaded'); return; }
          let last = -1;
          for (const cr of [0, 2, 5, 9, 11, 15, 17, 24]) {
            const h = dm.loot.rollHoard({ tables, magicItems, cr, seed: 3 });
            c.ok(h.totalGp >= 0 && Number.isFinite(h.totalGp),
              `CR ${cr}: total is a finite non-negative number`, String(h.totalGp));
            c.ok(h.coins.every((x) => x.amount > 0),
              `CR ${cr}: no zero-coin entries`);
            c.ok(h.items.every((i) => i.name && i.rarity),
              `CR ${cr}: every magic item is a real item`);
            // Art objects are single pieces; two of one in a hoard is a bug.
            const art = h.valuables.filter((v) => v.kind === 'art').map((v) => v.name);
            c.eq(art.length, new Set(art).size, `CR ${cr}: no duplicated art object`);
            const ids = h.items.map((i) => i.id);
            c.eq(ids.length, new Set(ids).size, `CR ${cr}: no duplicated magic item`);
            last = h.totalGp;
          }
          c.ok(last > 0, 'the top band is worth something');
        },
      },
      {
        id: 'hoard_value_climbs',
        title: 'A higher CR is worth more, on average',
        run(c, { tables, magicItems, dm }) {
          c.feature('dm', 'loot');
          if (!tables) { c.ok(false, 'dm-tables.json loaded'); return; }
          const mean = (cr) => {
            let sum = 0;
            for (let s = 0; s < 25; s += 1) {
              sum += dm.loot.rollHoard({ tables, magicItems, cr, seed: s }).totalGp;
            }
            return sum / 25;
          };
          // Averaged over 25 seeds: a single roll can invert by luck, and a
          // test that fails on luck is a test people learn to ignore.
          const low = mean(2); const mid = mean(9); const high = mean(18);
          c.ok(mid > low, 'CR 9 beats CR 2', `${mid.toFixed(0)} vs ${low.toFixed(0)}`);
          c.ok(high > mid, 'CR 18 beats CR 9', `${high.toFixed(0)} vs ${mid.toFixed(0)}`);
        },
      },
      {
        id: 'individual_is_smaller',
        title: 'One creature carries far less than a hoard',
        run(c, { tables, magicItems, dm }) {
          c.feature('dm', 'loot');
          if (!tables) { c.ok(false, 'dm-tables.json loaded'); return; }
          const hoard = dm.loot.rollHoard({ tables, magicItems, cr: 8, seed: 4 });
          const one = dm.loot.rollHoard({
            tables, magicItems, cr: 8, seed: 4, individual: true });
          c.ok(one.totalGp < hoard.totalGp, 'a single creature is worth less',
            `${one.totalGp} vs ${hoard.totalGp}`);
          c.eq(one.items.length, 0, 'a single creature carries no magic item');
          c.ok(one.totalGp > 0, 'but is not worth literally nothing');
        },
      },
      {
        id: 'generators_reproduce',
        title: 'Every generator is reproducible from its seed',
        run(c, { tables, monsters, dm }) {
          c.feature('dm', 'generators');
          if (!tables) { c.ok(false, 'dm-tables.json loaded'); return; }
          const a = dm.gen.rollAll(tables, monsters, { seed: 77, level: 5, terrain: 'forest' });
          const b = dm.gen.rollAll(tables, monsters, { seed: 77, level: 5, terrain: 'forest' });
          c.same(a, b, 'the same seed gives the same everything');
          const d = dm.gen.rollAll(tables, monsters, { seed: 78, level: 5, terrain: 'forest' });
          c.ok(JSON.stringify(d) !== JSON.stringify(a), 'a different seed differs');
        },
      },
      {
        id: 'generators_are_independent',
        title: 'Terrains do not share one stream',
        run(c, { tables, monsters, dm }) {
          c.feature('dm', 'generators');
          if (!tables) { c.ok(false, 'dm-tables.json loaded'); return; }
          // Regression pin. seededRng(seed, label) does NOT mix the label in,
          // so every terrain once returned the same distance and the same
          // "wants to talk first" from one seed.
          const encs = dm.gen.TERRAINS.map((t) =>
            dm.gen.encounter(tables, monsters, { seed: 5, terrain: t, level: 6 }));
          const distances = new Set(encs.map((e) => e.distance));
          const doings = new Set(encs.map((e) => e.doing));
          c.ok(distances.size > 2, 'terrains differ on distance',
            `${distances.size} distinct across ${encs.length}`);
          c.ok(doings.size > 2, 'terrains differ on what it is doing',
            `${doings.size} distinct`);
        },
      },
      {
        id: 'terrain_is_plausible',
        title: 'Terrain exclusions keep crocodiles out of the arctic',
        run(c, { tables, monsters, dm }) {
          c.feature('dm', 'generators');
          if (!tables) { c.ok(false, 'dm-tables.json loaded'); return; }
          const names = [];
          for (let s = 0; s < 60; s += 1) {
            const e = dm.gen.encounter(tables, monsters,
              { seed: s, terrain: 'arctic', level: 8 });
            if (e.monsters[0]) names.push(e.monsters[0].name.toLowerCase());
          }
          c.ok(names.length > 20, 'the arctic produces encounters at all',
            `${names.length} of 60 seeds`);
          for (const banned of ['crocodile', 'camel', 'scorpion']) {
            c.ok(!names.some((n) => n.includes(banned)),
              `no ${banned} in the arctic`);
          }
        },
      },
      {
        id: 'a_fight_survives_its_own_roster_changing',
        title: 'Arrivals get a turn, departures do not steal one',
        run(c, { dm }) {
          c.feature('dm', 'runner', 'combat', 'initiative');
          const R = dm.runner;

          // Deploying a prepared encounter mid-fight is the whole point of
          // the drawer, and it used to add creatures with init:null that
          // sorted to the bottom and never acted.
          R.reset();
          R.addCustom({ name: 'A', ac: 10, hp: 10, initMod: 3 });
          R.addCustom({ name: 'B', ac: 10, hp: 10, initMod: 1 });
          R.rollInitiative();
          R.addCustom({ name: 'Ambusher', ac: 13, hp: 15, initMod: 2 });
          const late = R.state.combatants.find((x) => x.name === 'Ambusher');
          c.ok(late.init !== null,
            'a combatant admitted mid-fight rolls initiative', String(late.init));
          c.ok(R.state.combatants.every((x, i, all) => i === 0
            || (all[i - 1].init ?? -99) >= (x.init ?? -99)),
          'and lands in order rather than at the bottom',
          R.state.combatants.map((x) => `${x.name}:${x.init}`).join(' '));

          // state.turn is an INDEX, so anything that reorders or shortens
          // the list moves it onto somebody else unless carried by identity.
          R.reset();
          for (const n of ['A', 'B', 'C', 'D', 'E']) {
            R.addCustom({ name: n, ac: 10, hp: 10, initMod: 0 });
          }
          R.rollInitiative();
          R.state.turn = 3;
          const whose = R.state.combatants[3].id;
          R.remove(R.state.combatants[1].id);
          c.eq(R.state.combatants[R.state.turn]?.id, whose,
            'removing an earlier combatant leaves the turn where it was');

          // Admitting mid-fight re-sorts, which must not move it either.
          R.state.turn = R.state.combatants.findIndex((x) => x.id === whose);
          R.addCustom({ name: 'Late', ac: 10, hp: 10, initMod: 5 });
          c.eq(R.state.combatants[R.state.turn]?.id, whose,
            'and neither does somebody walking in');

          // All three constructors emit the same shape; addCustom did not,
          // so its side chip read "foe" and the first tap changed nothing.
          const custom = R.state.combatants.find((x) => x.name === 'Late');
          c.ok(custom.side === 'ally' || custom.side === 'enemy',
            'a custom combatant is born with a side', String(custom.side));
        },
      },
      {
        id: 'a_hero_in_the_fight_is_their_own_record',
        title: 'The DM\'s Hit, the row and the hero are one set of hit points',
        why: 'WIRING-1: joining a fight copied the hero. The DM hit Kim for 10 '
           + 'and the phone still said 76; she took 7 and the fight said 66.',
        async run(c, { dm, db, sources, events, store }) {
          c.feature('dm', 'runner', 'combat', 'heroes');
          const R = dm.runner;
          const before = store.getState().characters;
          const hero = async () => db.get('characters', 'gym-kim');
          const list = async () => store.setState({ characters: await db.list('characters') });
          const put = async (patch) => {
            await db.put('characters', { ...await hero(), ...patch });
            await list();
          };
          const panel = () => R.runnerPanel({ characters: store.getState().characters,
            sources, monsters: [], redraw() {} });
          const row = () => R.state.combatants[0];
          const quiet = async () => { for (let i = 0; i < 20; i += 1) await Promise.resolve();
            await new Promise((r) => { setTimeout(r, 20); }); };
          try {
            R.reset();
            const max = derive(makeChar({ id: 'gym-kim' }), sources).hp.max;
            await db.put('characters', makeChar({ id: 'gym-kim', name: 'Kim',
              hp: { max, current: max }, concentration: 'Bless' }));
            await list();
            // A fight saved before the link, with numbers of its own.
            R.adopt({ round: 1, turn: 0, started: true, fightId: 'f-gym', combatants: [
              { id: 'c1', kind: 'pc', characterId: 'gym-kim', name: 'Kim', init: 9, ac: 1,
                hp: 3, hpMax: 9, temp: 0, conditions: ['Prone'], resistances: [], immunities: [] }] });
            panel();
            c.eq([row().hp, row().hpMax, row().conditions, row().concentrating],
              [max, max, [], 'Bless'], 'an old fight takes the hero\'s own numbers');

            // Two quick hits, by the button, before either is saved.
            const p = panel();
            const press = (label, n) => {
              p.querySelector('input[type=number]').value = String(n);
              [...p.querySelectorAll('button')].find((b) => b.textContent === label).click();
            };
            press('Hit', 10); press('Hit', 4);
            await quiet();
            c.eq((await hero()).hp.current, max - 14, 'two quick hits both land on the hero');
            c.eq(row().hp, max - 14, 'and the row says the same');
            const told = (await events.query({ type: 'damage_taken' }))
              .filter((e) => e.characterId === 'gym-kim');
            c.eq(told.map((e) => e.payload.amount), [10, 4], 'one line in the Story for each');
            const phone = { type: 'damage_taken', characterId: 'gym-kim', fightId: 'f-gym',
              payload: { amount: 7 } };
            c.eq(events.summarise([...told.map((e) => ({ ...e, fightId: 'f-gym' })), phone]).damageTaken,
              21, 'and a hit on the phone is another blow, not the same one');

            // Resistance once, whoever presses.
            const feature = { name: 'Ash skin', level: 1, text: '',
              effects: [{ type: 'resistance', types: ['fire'] }] };
            await put({ customFeatures: [feature] });
            panel();
            c.ok(row().resistances.includes('fire'), 'the row knows what the hero resists',
              JSON.stringify(row().resistances));
            const res = await R.applyToHero('c1', -8, 'fire');
            c.eq([res.landed, (await hero()).hp.current], [4, max - 18], 'halved once, not twice');

            await R.setHeroCondition('c1', 'Prone', true);
            await R.setHeroCondition('c1', 'Prone', true);
            c.eq((await hero()).conditions, ['Prone'], 'marked twice in one moment is marked');
            c.eq((await events.query({ type: 'condition_gained' }))
              .filter((e) => e.characterId === 'gym-kim').length, 1, 'and told once');

            await put({ hp: { ...(await hero()).hp, override: max + 20 } });
            panel();
            c.eq(row().hpMax, max + 20, 'a maximum that changes mid-fight shows in the row');

            const last = await R.applyToHero('c1', -500);
            c.ok(last.downed && !last.failedSave, 'going down is not yet a failed save');
            c.eq((await hero()).concentration, null, 'and ends concentration on the sheet');
            const again = await R.applyToHero('c1', -1);
            c.eq([again.downed, again.failedSave, (await hero()).deathSaves.failures],
              [false, true, 1], 'hurt while down is one failed death save');
            await R.applyToHero('c1', 5);
            c.eq([(await hero()).hp.current, (await hero()).deathSaves.failures], [5, 0],
              'healed off the floor, the slate is clean');

            await db.del('characters', 'gym-kim');
            await list();
            const gone = panel();
            c.ok(gone.textContent.includes('no sheet'), 'a deleted hero is named as one');
            c.eq(row().hp, 5, 'their row keeps the last numbers');
            R.applyTo('c1', -2);
            panel();
            c.eq([row().hp, await hero()], [3, undefined],
              'the DM can play on, and nothing brings the hero back');
          } finally {
            await db.del('characters', 'gym-kim');
            store.setState({ characters: before });
            R.reset();
          }
        },
      },
      {
        id: 'a_weak_spot_hurts_twice',
        title: 'A skeleton hit with a hammer takes double',
        why: 'The book gives fifteen monsters a weak spot. The engine knew what to do '
           + 'with one, and the runner never told it.',
        run(c, { dm, monsters }) {
          c.feature('dm', 'runner', 'combat', 'resistance');
          const R = dm.runner;
          const panel = () => R.runnerPanel({ characters: [], sources: null, monsters: [], redraw() {} });
          try {
            R.reset();
            R.addMonsters(monsters.find((m) => m.name === 'Skeleton'), 1);
            const it = R.state.combatants[0];
            c.ok(panel().textContent.includes('vulnerable to bludgeoning'), 'the row says so', it.vulnerabilities?.join());
            R.applyTo(it.id, -5, 'bludgeoning');
            c.eq([it.hp, it.hpMax], [3, 13], '5 bludgeoning leaves 3 of 13');
            R.applyTo(it.id, -2, 'fire');
            c.eq(it.hp, 1, 'other damage is as it was');
            R.reset();
            R.addMonsters(monsters.find((m) => m.name === 'Rakshasa'), 1);
            c.ok(!panel().textContent.includes('_'), 'and no marks from the book on the screen');
            // A fight saved before rows knew their weak spots.
            R.adopt({ round: 1, turn: 0, started: true, fightId: 'f-old', combatants: [
              { id: 'c1', kind: 'monster', name: 'Old', init: 9, initMod: 0, ac: 10, hp: 9, hpMax: 9, temp: 0,
                conditions: [], resistances: ['fire'], immunities: [] }] });
            panel();
            R.applyTo('c1', -4, 'fire');
            c.eq(R.state.combatants[0].hp, 7, 'an old fight plays on');
          } finally { R.reset(); }
        },
      },
      {
        id: 'initiative_is_theirs_and_the_dms',
        title: 'A player\'s roll takes its place, and the DM may type any number',
        why: 'Players roll their own initiative. The app rolled it again for them, '
           + 'without the advantage some have, and no number could be changed.',
        run(c, { dm }) {
          c.feature('dm', 'runner', 'combat', 'initiative');
          const R = dm.runner;
          const order = () => R.state.combatants.map((x) => `${x.name} ${x.init}`);
          const of = (name) => R.state.combatants.find((x) => x.name === name);
          const at = (min) => new Date(Date.now() - min * 60000).toISOString();
          const roll = (characterId, total, min = 1) => ({ type: 'initiative', characterId, ts: at(min), payload: { total } });
          const pc = (id) => ({ id, kind: 'pc', characterId: id, name: id, side: 'ally', init: null, initMod: 0,
            ac: 10, hp: 9, hpMax: 9, temp: 0, conditions: [], resistances: [], immunities: [] });
          const setUp = () => {
            R.reset();
            R.adopt({ round: 0, turn: 0, started: false, combatants: [pc('kim'), pc('ren')] });
            R.addCustom({ name: 'Ogre', hp: 50, initMod: -1 });
          };
          try {
            const heard = R.rollsFor([roll('kim', 3), { type: 'encounter_end', ts: at(0) }, roll('kim', 9),
              roll('kim', 14), roll('ren', 20, 60), { type: 'roll', characterId: 'ren', ts: at(0), payload: { total: 5 } }]);
            c.eq([...heard], [['kim', 14]], 'the last roll since the last fight, and none from an hour ago');

            setUp();
            c.ok(R.takeRolls(heard), 'a phone\'s total arrives while the DM sets up');
            c.eq(of('kim').init, 14, 'in the hero\'s row');
            c.ok(!R.takeRolls(heard), 'and hearing it again changes nothing');
            R.setInitiative('kim', 2);
            R.takeRolls(new Map([['kim', 19], ['ren', 7]]));
            c.eq([of('kim').init, of('ren').init], [2, 7], 'the DM\'s own number stays');
            R.setInitiative('kim', null);
            R.takeRolls();
            c.eq(of('kim').init, 19, 'until the DM empties it');
            R.rollInitiative();
            c.eq([of('kim').init, of('ren').init], [19, 7], 'starting keeps both');
            c.ok(of('Ogre').init >= 0 && of('Ogre').init <= 19, 'and rolls for the rest', String(of('Ogre').init));
            c.ok(!R.takeRolls(new Map([['kim', 1]])), 'a roll during the fight moves nobody');

            R.state.turn = R.state.combatants.indexOf(of('ren'));
            R.setInitiative(of('Ogre').id, 30);
            c.eq([order()[0], R.state.combatants[R.state.turn].name], ['Ogre 30', 'ren'], 'moved in the fight, and it is still ren\'s turn');
            R.setInitiative('ren', -5);
            c.eq([R.state.combatants.at(-1).name, R.state.turn], ['ren', 2], 'also when the one who is up moves');

            const mean = (has) => {
              let sum = 0;
              for (let i = 0; i < 300; i += 1) {
                R.reset();
                R.adopt({ round: 0, turn: 0, started: false, combatants: [{ ...pc('kim'), ...has }] });
                R.rollInitiative();
                sum += of('kim').init;
              }
              return sum / 300;
            };
            const up = mean({ initAdvantage: true });
            const down = mean({ initDisadvantage: true });
            const both = mean({ initAdvantage: true, initDisadvantage: true });
            c.ok(up > 12.2, 'the runner rolls with advantage for who has it', String(up));
            c.ok(down < 8.8, 'with disadvantage for who has that', String(down));
            c.ok(both > 8.8 && both < 12.2, 'and plainly for who has both', String(both));
          } finally { R.reset(); }
        },
      },
      {
        id: 'the_dm_marks_exhaustion_and_temp_hp',
        title: 'Exhaustion and temporary hit points are saved to the hero',
        async run(c, { dm, db, sources, store, events }) {
          c.feature('dm', 'runner', 'heroes');
          const R = dm.runner;
          const before = store.getState().characters;
          const hero = async () => db.get('characters', 'gym-tired');
          const list = async () => store.setState({ characters: await db.list('characters') });
          const panel = () => R.runnerPanel({ characters: store.getState().characters, sources, monsters: [], redraw() {} });
          try {
            R.reset();
            const max = derive(makeChar({ id: 'gym-tired' }), sources).hp.max;
            await db.put('characters', makeChar({ id: 'gym-tired', name: 'Tia', hp: { max, current: max },
              conditions: ['Exhaustion', 'Prone'] }));
            await list();
            R.addCharacter(store.getState().characters.find((x) => x.id === 'gym-tired'), sources);
            const id = R.state.combatants[0].id;
            c.ok(panel().textContent.includes('Prone, Exhaustion\u00a01'), 'the old word counts as level 1');
            c.eq(await R.changeHeroExhaustion(id, 1), 2, 'one more');
            c.eq([(await hero()).exhaustion, (await hero()).conditions], [2, ['Prone']], 'on the hero, as a level');
            panel();
            c.eq(R.state.combatants[0].exhaustion, 2, 'and in the row');
            await R.changeHeroExhaustion(id, 9);
            c.eq((await hero()).exhaustion, 6, 'six is the most');
            await R.changeHeroExhaustion(id, -9);
            c.eq((await hero()).exhaustion, 0, 'and none is the least');
            c.eq((await events.query({ type: 'condition_gained' }))
              .filter((e) => e.characterId === 'gym-tired').map((e) => e.payload.level), [2, 6], 'the Story has the levels');

            c.eq([await R.setTemp(id, 8), await R.setTemp(id, 5)], [8, 8], 'the higher number stays');
            await R.applyToHero(id, -3);
            c.eq([(await hero()).hp.temp, (await hero()).hp.current], [5, max], 'a hit takes those first');
            await R.setTemp(id, 0);
            c.eq((await hero()).hp.temp, 0, 'and 0 takes them away');
            R.addCustom({ name: 'Ogre', hp: 50 });
            const ogre = R.state.combatants.find((x) => x.name === 'Ogre');
            c.eq([await R.setTemp(ogre.id, 7), ogre.temp], [7, 7], 'a monster can have them too');

            // Enter saves. The press must end there: the button that opened the
            // sheet has the focus back, and a press that goes on opens it again.
            const { sheetPrompt } = await import('../ui/kit.js');
            const asked = sheetPrompt({ title: 'Gym', label: 'Gym', type: 'number' });
            const box = document.querySelector('.action-sheet input');
            box.value = '4';
            const enter = new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true });
            box.dispatchEvent(enter);
            c.eq([await asked, enter.defaultPrevented], ['4', true], 'Enter answers once');

            // The gym and the DM both find damage as the first number field.
            const first = panel().querySelector('input[type=number]');
            c.ok(!!first?.closest('.c-act'), 'the first number to type is still the damage');
          } finally {
            await db.del('characters', 'gym-tired');
            store.setState({ characters: before });
            R.reset();
          }
        },
      },
      {
        id: 'damage_type_reaches_the_engine',
        title: 'The ribbon can say "fire", so resistance can happen',
        run(c, { dm }) {
          c.feature('dm', 'runner', 'combat', 'resistance');
          const R = dm.runner;
          R.reset();
          R.addCustom({ name: 'Stone Thing', ac: 12, hp: 40, initMod: 0 });
          const it = R.state.combatants.at(-1);
          it.resistances = ['fire'];

          const before = it.hp;
          R.applyTo(it.id, -10, 'fire');
          c.eq(before - R.state.combatants.find((x) => x.id === it.id).hp, 5,
            'typed damage is halved against a resistance');

          // The model was never the problem. applyTo has always taken a
          // damageType; the ribbon passed two arguments and never one, so
          // mitigate() returned early on every hit in every fight ever run
          // while the docstring and README said resistance was applied.
          // Assert the CONTROL exists, because that was the missing half -
          // and untyped damage passing through unmitigated is correct, so
          // asserting on an untyped hit can never prove anything.
          const panel = R.runnerPanel({
            characters: [], sources: null, monsters: [], redraw: () => {},
          });
          const picker = panel.querySelector('select[aria-label^="Damage type"]');
          c.ok(!!picker, 'the ribbon offers a damage type');
          const offered = [...(picker?.options || [])].map((o) => o.value);
          c.ok(offered.includes('fire') && offered.includes(''),
            'including fire, and untyped as the default',
            offered.slice(0, 6).join(','));
        },
      },
      {
        id: 'encounter_runner',
        title: 'The runner tracks initiative, damage and rounds',
        run(c, { monsters, dm, sources }) {
          c.feature('dm', 'runner', 'combat');
          const R = dm.runner;
          R.reset();
          const goblin = monsters.find((m) => /^Goblin Warrior$/.test(m.name));
          const air = monsters.find((m) => /^Air Elemental$/.test(m.name));
          c.ok(!!goblin && !!air, 'the test monsters exist in the bestiary');
          if (!goblin || !air) return;

          R.addMonsters(goblin, 3);
          R.addMonsters(air, 1);
          c.eq(R.state.combatants.length, 4, 'four combatants were added');

          const names = R.state.combatants.map((x) => x.name);
          c.eq(names.length, new Set(names).size, 'every combatant has a distinct name');
          c.ok(names.includes('Goblin Warrior 1'),
            'multiples are numbered from one', names.join(', '));

          R.rollInitiative();
          c.ok(R.state.started && R.state.round === 1, 'the fight starts on round 1');
          const inits = R.state.combatants.map((x) => x.init);
          c.ok(inits.every((n, i) => i === 0 || inits[i - 1] >= n),
            'initiative is sorted descending', inits.join(','));

          // Resistance must be applied - it is what a hand-run fight forgets.
          const elem = R.state.combatants.find((x) => /Air Elemental/.test(x.name));
          c.ok(elem.resistances.includes('slashing'),
            'monster defences are parsed from the statblock',
            JSON.stringify(elem.resistances));
          const hp0 = elem.hp;
          const hit = R.applyTo(elem.id, -10, 'slashing');
          c.eq(hit.landed, 5, 'resistance halves the damage that lands');
          c.eq(hit.mitigation, 'resistant', 'and says so');
          c.eq(elem.hp, hp0 - 5, 'HP moves by the mitigated amount');

          // Unresisted damage is untouched.
          const gob = R.state.combatants.find((x) => /Goblin/.test(x.name));
          const g0 = gob.hp;
          R.applyTo(gob.id, -4, 'slashing');
          c.eq(gob.hp, g0 - 4, 'a creature without resistance takes it all');

          // Overkill floors at zero rather than going negative.
          R.applyTo(gob.id, -999, 'slashing');
          c.eq(gob.hp, 0, 'overkill floors at 0');

          // The goblin is down, and a foe who is down has no turn (3.7): the
          // cycle is everybody else, so it is counted and not assumed.
          const n = R.state.combatants.length;
          let steps = 0;
          let goblinUp = false;
          while (R.state.round < 2 && steps < n) {
            R.nextTurn();
            steps += 1;
            if (R.state.combatants[R.state.turn] === gob) goblinUp = true;
          }
          c.eq(R.state.round, 2, 'a full cycle of turns advances the round');
          c.ok(!goblinUp, 'and passes over the foe who is down');
          R.prevTurn();
          c.eq(R.state.round, 1, 'stepping back returns to the previous round');

          R.toggleCondition(gob.id, 'Prone');
          c.ok(gob.conditions.includes('Prone'), 'conditions apply');
          R.toggleCondition(gob.id, 'Prone');
          c.ok(!gob.conditions.includes('Prone'), 'and toggle off');

          R.reset();
          c.eq(R.state.combatants.length, 0, 'clearing empties the fight');
        },
      },
      {
        id: 'party_dashboard',
        title: 'The party view agrees with each character sheet',
        run(c, { sources, dm }) {
          c.feature('dm', 'party');
          const ch = makeChar({ id: 'gym-party', name: 'Scout',
            classes: [{ class: 'ranger', level: 5, subclass: null }],
            skills: ['perception', 'insight'] });
          const row = dm.party.partyRow(ch, sources);
          const d = derive(ch, sources);
          c.eq(row.ac, d.ac, 'AC matches the sheet');
          c.eq(row.hp.max, d.hp.max, 'max HP matches the sheet');
          c.eq(row.level, d.level, 'level matches the sheet');
          // The DM's passive Perception must be the player's passive
          // Perception - two routes to one number is how they drift apart.
          c.eq(row.perception, d.passivePerception,
            'passive Perception matches derive()');
          c.ok(row.perception >= 10, 'passive scores are at least 10');
          c.ok(Number.isFinite(row.saves.dex), 'saves are finite numbers');
        },
      },
      {
        id: 'the_dm_works_a_draft_shelf',
        title: 'Before a shop opens, the DM changes a price, a count and what is kept for friends, and removes or adds a thing',
        why: 'A stocked shelf was take it or leave it: "Try another" until it suited. And the '
           + 'dearest few were always held back, whether the DM wanted that or not (decision D3).',
        async run(c) {
          c.feature('dm', 'shop', 'market', 'shelf');
          const stock = await import('../modes/shop/stock.js');
          const catalog = await stock.loadCatalog();
          let n = 0;
          const random = () => { n += 1; const x = Math.sin(n * 12.9898) * 43758.5453; return x - Math.floor(x); };
          const keptOf = (shop) => shop.stock.filter((r) => r.reserve).map((r) => r.key);
          // The rule, worked out here a second way: the dearest first, the earlier of two at one price.
          const dearest = (rows) => {
            const want = rows.length >= 6 ? Math.max(1, Math.round(rows.length * 0.15)) : 0;
            return rows.map((r, i) => [r, i]).sort((a, b) => b[0].priceCp - a[0].priceCp || a[1] - b[1])
              .slice(0, want).map(([r]) => r.key).sort();
          };
          let odd = [];
          for (const type of Object.keys(stock.SHOP_TYPES)) {
            for (const size of Object.keys(stock.SETTLEMENT)) {
              const shop = stock.makeShop(catalog, type, size, { random });
              if (shop.holdBack !== true || JSON.stringify(keptOf(shop).sort()) !== JSON.stringify(dearest(shop.stock))) {
                odd.push(`${type} in a ${size}`);
              }
            }
          }
          c.eq(odd, [], 'a stocked shop still keeps its dearest few for friends: that is the default');

          const row = (name, priceCp) => ({ key: `k-${name}`, name, kind: 'gear', qty: 2, priceCp, costCp: priceCp });
          const seven = { id: 's', type: 'general', holdBack: true, stock: stock.holdBack(
            [row('a', 100), row('b', 900), row('c', 900), row('d', 50), row('e', 20), row('f', 10), row('g', 5)]) };
          c.eq(keptOf(seven), ['k-b'], 'of seven, one: and of two at one price, the earlier');
          c.eq(keptOf({ stock: stock.holdBack(seven.stock.slice(0, 5)) }), [], 'a shelf of five keeps nothing back');
          const asWas = JSON.stringify(seven);

          const open = stock.editShelf(seven, { op: 'holdBack', on: false });
          c.eq([keptOf(open), open.holdBack], [[], false], 'unticked, nothing is kept back');
          c.eq(stock.onShelf(open).length, 7, 'and a stranger is shown the whole shelf');
          c.eq(stock.onShelf(seven).map((r) => r.key).includes('k-b'), false, 'where ticked, the dearest is not shown to one');
          c.eq(keptOf(stock.editShelf(open, { op: 'holdBack', on: true })), ['k-b'], 'ticked again, the dearest few are kept again');
          c.eq(keptOf(stock.editShelf(seven, { op: 'reserve', key: 'k-b', on: false })), [], 'the DM unticks one thing');
          c.eq(keptOf(stock.editShelf(open, { op: 'reserve', key: 'k-g', on: true })), ['k-g'], 'or keeps back a thing of their own choosing');

          const at = (shop, key) => shop.stock.find((r) => r.key === key);
          c.eq(at(stock.editShelf(seven, { op: 'price', key: 'k-a', priceCp: 1234 }), 'k-a').priceCp, 1234,
            'a price is kept as it was typed, not rounded');
          c.eq(at(stock.editShelf(seven, { op: 'count', key: 'k-a', qty: 99 }), 'k-a').qty, 99, 'a count is kept');
          const less = stock.editShelf(seven, { op: 'remove', key: 'k-d' });
          c.eq(less.stock.map((r) => r.name).join(''), 'abcefg', 'a thing is taken off, and the rest keep their order');
          odd = [{ op: 'price', key: 'k-a', priceCp: 0 }, { op: 'price', key: 'k-a', priceCp: 1.5 },
            { op: 'price', key: 'k-a', priceCp: '5' }, { op: 'price', key: 'k-none', priceCp: 5 },
            { op: 'count', key: 'k-a', qty: 0 }, { op: 'count', key: 'k-a', qty: 100 }, { op: 'count', key: 'k-a', qty: 2.5 },
            { op: 'reserve', key: 'k-none', on: true }, { op: 'remove', key: 'k-none' },
            { op: 'add', item: null }, { op: 'add', item: { name: 'Rope' }, qty: 0 }, { op: 'melt', key: 'k-a' },
          ].filter((op) => stock.editShelf(seven, op) !== seven).map((op) => JSON.stringify(op));
          c.eq(odd, [], 'a change that cannot be made leaves the shop as it was');

          const rope = stock.findInCatalog(catalog, '  rOPE ');
          c.eq([rope?.name, stock.findInCatalog(catalog, 'cloak-of-protection')?.name,
            stock.findInCatalog(catalog, 'A thing in no book'), stock.findInCatalog(catalog, '  ')],
          ['Rope', 'Cloak of Protection', null, null], 'a thing is found by its name however it is typed, and a made-up one is not');
          let more = stock.editShelf(seven, { op: 'add', item: rope, priceCp: 150, qty: 4 });
          more = stock.editShelf(more, { op: 'add', item: rope });
          const [first, second] = more.stock.slice(-2);
          c.eq([more.stock.length, first.name, first.priceCp, first.qty, /^[0-9a-z]{1,8}-rope$/.test(first.key), !!first.reserve],
            [9, 'Rope', 150, 4, true, false], 'a thing added by name goes at the end, at the price and count given');
          c.eq([second.priceCp, second.qty], [rope.costCp, 1],
            'with no price given it asks what this kind of shop asks, for one of it');
          c.eq(new Set(more.stock.map((r) => r.key)).size, 9, 'and no two things on a shelf share a key');
          c.ok(!('id' in first) && !('equipped' in first), 'a row of a shelf is no pack entry: it has no id of its own');
          c.eq(JSON.stringify(seven), asWas, 'none of this touched the shop it was given');

          const own = { id: 'my-ring', name: 'Ring of the Gym', kind: 'magic', custom: true, costCp: 500,
            effects: [{ type: 'ac_bonus', value: 1, needsArmor: false }] };
          c.eq([stock.carry(own).effects, 'effects' in stock.carry({ ...own, custom: false }), 'effects' in stock.carry(rope)],
            [own.effects, false, false], 'the rules a DM gave an item of their own travel with it, and a book item carries none');
        },
      },
      {
        id: 'one_thing_to_one_hero',
        title: 'The DM hands one thing out of a hoard to one hero, and the rest stays',
        why: '"Give to hero" handed over the whole hoard, coins and all: a party of four '
           + 'could not share one out.',
        async run(c, { tables, magicItems, dm }) {
          c.feature('dm', 'loot', 'inventory');
          if (!tables) { c.ok(false, 'dm-tables.json loaded'); return; }
          let hoard = null;
          for (let seed = 1; seed < 60 && !hoard; seed += 1) {
            const h = dm.loot.rollHoard({ tables, magicItems, cr: 12, seed });
            if (h.items.length >= 2 && h.valuables.length >= 1) hoard = h;
          }
          if (!hoard) { c.ok(false, 'a hoard with two magic items and a gem in sixty seeds'); return; }
          const hero = { id: 'gym-kim', name: 'Kim', currency: { gp: 3 },
            inventory: [{ id: 'old', name: 'Rope', kind: 'gear', qty: 1 }] };
          const asWas = JSON.stringify([hoard, hero]);
          const whole = dm.loot.applyToCharacter(hero, hoard).inventory;
          const sameBut = (a, b) => JSON.stringify({ ...a, id: 0 }) === JSON.stringify({ ...b, id: 0 });

          const one = dm.loot.giveOne(hoard, 'items', 1, hero);
          c.eq(one.given, { name: hoard.items[1].name, kind: 'magic' }, 'it says what was given');
          c.eq(one.hoard.items.map((i) => i.id), hoard.items.filter((_, i) => i !== 1).map((i) => i.id),
            'that one thing leaves the hoard, and no other');
          c.eq([one.hoard.coins, one.hoard.valuables], [hoard.coins, hoard.valuables], 'the coins and the gems stay in it');
          c.eq([one.character.inventory.length, one.character.inventory[0], one.character.currency],
            [2, hero.inventory[0], { gp: 3 }], 'the hero has one thing more, at the end, and not a coin more');
          c.ok(sameBut(one.character.inventory[1], whole[1 + 1]),
            'and it lies in the pack as it would have with the whole hoard', JSON.stringify(one.character.inventory[1]));
          c.ok(one.character.inventory[1].id && one.character.inventory[1].id !== 'old', 'with an id of its own');

          const gem = dm.loot.giveOne(one.hoard, 'valuables', 0, one.character);
          c.eq([gem.given.name, gem.given.kind, gem.character.inventory.length, gem.hoard.valuables.length],
            [hoard.valuables[0].name, hoard.valuables[0].kind, 3, hoard.valuables.length - 1], 'a gem is handed over the same way');
          c.ok(sameBut(gem.character.inventory[2], whole[1 + hoard.items.length]), 'and lies in the pack as a gem does');
          c.near(gem.hoard.totalGp, hoard.totalGp - hoard.valuables[0].gp, 0.001, 'the hoard is worth that much less');

          const none = [dm.loot.giveOne(hoard, 'items', 99, hero), dm.loot.giveOne(hoard, 'items', -1, hero),
            dm.loot.giveOne(hoard, 'coins', 0, hero), dm.loot.giveOne(hoard, 'valuables', 1.5, hero)];
          c.ok(none.every((r) => r.given === null && r.hoard === hoard && r.character === hero),
            'a place that holds nothing gives nothing, and changes neither');
          c.eq(JSON.stringify([hoard, hero]), asWas, 'none of this touched the hoard or the hero it was given');

          const stock = await import('../modes/shop/stock.js');
          const entry = stock.findInCatalog(await stock.loadCatalog(), 'cloak of protection');
          const gift = dm.loot.giveNamed(hero, entry);
          c.eq([gift.inventory.length, gift.inventory[1]?.name, gift.inventory[1]?.qty, gift.inventory[1]?.attunement, gift.currency],
            [2, 'Cloak of Protection', 1, true, { gp: 3 }], 'a gift that was in no hoard is one thing from the books, by its name');
          c.eq(dm.loot.giveNamed(hero, null), hero, 'and a name in no book gives nothing');
        },
      },
    ],
  },

  /* ---------------- custom content --------------------------------- */
  {
    id: 'content',
    title: 'Custom content parsing',
    why: 'A DM dropping a bestiary should get their monsters. A parser that '
       + 'silently returns a half-empty statblock, or confidently parses a '
       + 'section heading, is worse than one that refuses.',
    scenarios: [
      {
        id: 'statblock_roundtrip',
        title: 'Every bundled monster survives render and re-parse',
        run(c, { monsters, content }) {
          c.feature('content', 'parser', 'monsters');
          // The strongest test available: render all 330 real monsters to
          // statblock text, read them back, and require the numbers to match.
          // A fixture proves the parser handles the fixture; this proves it
          // handles the corpus.
          const bad = { ac: 0, hp: 0, cr: 0, abilities: 0, sections: 0, notOk: 0 };
          let first = null;
          for (const m of monsters) {
            const r = content.parseStatblock(renderStatblock(m), { name: m.name });
            if (!r.ok) { bad.notOk += 1; first = first || `${m.name}: not ok`; }
            if (r.record.ac !== m.ac) { bad.ac += 1; first = first || `${m.name}: AC`; }
            if (r.record.hp !== m.hp) { bad.hp += 1; first = first || `${m.name}: HP`; }
            if (r.record.cr !== m.cr) { bad.cr += 1; first = first || `${m.name}: CR`; }
            for (const k of ['str', 'dex', 'con', 'int', 'wis', 'cha']) {
              const a = m.abilities?.[k]; const b = r.record.abilities?.[k];
              if (a && (!b || b.score !== a.score || b.mod !== a.mod)) {
                bad.abilities += 1; first = first || `${m.name}.${k}`; break;
              }
            }
            for (const sec of ['traits', 'actions', 'bonusActions',
              'reactions', 'legendaryActions']) {
              if ((m[sec] || []).length !== (r.record[sec] || []).length) {
                bad.sections += 1; first = first || `${m.name}.${sec}`; break;
              }
            }
          }
          c.ok(monsters.length > 300, 'the whole bestiary was tested',
            `${monsters.length} monsters`);
          c.eq(bad.notOk, 0, 'every statblock parses', first || '');
          c.eq(bad.ac, 0, 'AC survives the round trip', first || '');
          c.eq(bad.hp, 0, 'hit points survive', first || '');
          c.eq(bad.cr, 0, 'challenge rating survives', first || '');
          c.eq(bad.abilities, 0, 'every ability score and modifier survives', first || '');
          c.eq(bad.sections, 0, 'traits and actions survive with the right count',
            first || '');
        },
      },
      {
        id: 'containers_refused',
        title: 'A section heading is refused, not parsed',
        run(c, { content }) {
          c.feature('content', 'parser');
          // The failure this guards: "Spell Descriptions" holding five spells
          // parsed as ONE spell with 100% coverage, because the first spell's
          // fields were sitting right there to be found.
          const body = [
            'Casting Time: 1 action', 'Range: 60 feet', 'Components: V, S',
            'Duration: Instantaneous', 'A bolt of fire leaps out.',
            'Casting Time: 1 bonus action', 'Range: Self',
            'Components: V', 'Duration: 1 minute', 'You grow wings.',
          ].join('\n');
          const asContainer = content.parseContent('spell', body,
            { name: 'Spell Descriptions' });
          c.ok(!asContainer.ok, 'a heading does not parse as a record');
          c.ok(asContainer.container, 'and is reported AS a container');
          c.eq(asContainer.coverage, 0,
            'a refused container claims no coverage at all');

          for (const junk of ['ACTIONS', 'Armor Class 18', 'STR DEX CON INT WIS CHA',
            'Components: V, S', 'Duration: Instantaneous']) {
            const r = content.parseContent('monster', 'Armor Class 12\nHit Points 9',
              { name: junk });
            c.ok(r.container, `"${junk}" is refused as a fragment`);
          }

          // Multiple records in one block is refused even with a real name.
          const multi = content.parseContent('spell', body, { name: 'Fire Bolt' });
          c.ok(multi.container, 'two spells in one block is refused');
        },
      },
      {
        id: 'coverage_is_honest',
        title: 'Coverage names what is missing',
        run(c, { content }) {
          c.feature('content', 'coverage');
          const partial = content.parseStatblock(
            'Armor Class 15\nHit Points 30 (4d8+12)\nSTR 10 +0 +0',
            { name: 'Half A Monster' });
          c.ok(partial.coverage < 1, 'an incomplete statblock does not claim 100%',
            String(partial.coverage));
          c.ok(partial.missing.includes('speed'), 'and says speed is missing',
            partial.missing.join(','));
          c.ok(partial.missing.includes('cr'), 'and challenge rating');

          const full = content.parseStatblock(
            ['Armor Class 15', 'Hit Points 30 (4d8+12)', 'Speed 30 ft.',
              'STR 10 +0 +0', 'DEX 12 +1 +1', 'CON 14 +2 +2',
              'INT 8 -1 -1', 'WIS 10 +0 +0', 'CHA 8 -1 -1',
              'Challenge 2 (XP 450; PB +2)'].join('\n'),
            { name: 'Whole Monster' });
          c.eq(full.coverage, 1, 'a complete statblock reports 100%');
          c.eq(full.missing.length, 0, 'with nothing missing');
        },
      },
      {
        id: 'spells_and_items',
        title: 'Spells and magic items parse their own fields',
        run(c, { content }) {
          c.feature('content', 'parser', 'spells');
          const spell = content.parseSpell([
            'Guiding Hand', '2nd-level divination',
            'Casting Time: 1 action', 'Range: Self',
            'Components: V, S, M (a compass)',
            'Duration: Concentration, up to 1 hour',
            'You know the direction of a place you name.',
          ].join('\n'), { name: 'Guiding Hand' });
          c.ok(spell.ok, 'the spell parses');
          c.eq(spell.record.level, 2, 'its level is read');
          c.eq(spell.record.school, 'divination', 'its school is read');
          c.ok(spell.record.concentration, 'concentration is detected');
          c.eq(spell.coverage, 1, 'with full coverage');

          const cantrip = content.parseSpell(
            'Spark\nEvocation cantrip\nCasting Time: 1 action\nRange: 30 feet\n'
            + 'Components: V\nDuration: Instantaneous\nA spark leaps.',
            { name: 'Spark' });
          // School-first phrasing broke the SRD converter once already.
          c.eq(cantrip.record.level, 0, 'a cantrip reads as level 0');
          c.eq(cantrip.record.school, 'evocation', 'school-first phrasing is handled');

          const item = content.parseMagicItem([
            'Glamerweave', 'Wondrous item, common',
            'This cloth garment is embroidered with moving images.',
          ].join('\n'), { name: 'Glamerweave' });
          c.ok(item.ok, 'the item parses');
          c.eq(item.record.rarity, 'Common', 'rarity is read');
          c.ok(!item.record.attunement, 'attunement is absent when not stated');

          const attuned = content.parseMagicItem(
            'Ring of Sight\nRing, rare (requires attunement by a druid)\nYou see far.',
            { name: 'Ring of Sight' });
          c.ok(attuned.record.attunement, 'attunement is detected');
          c.ok(/druid/i.test(attuned.record.attunementNote || ''),
            'and by whom', attuned.record.attunementNote || '');
        },
      },
      {
        id: 'custom_never_shadows_srd',
        title: 'Custom content adds to the compendium without replacing it',
        async run(c, { db, content, monsters }) {
          c.feature('content', 'storage');
          // A homebrew goblin must not quietly become THE goblin that the
          // encounter builder, the simulator and every saved encounter mean.
          const clash = monsters[0];
          await db.put('custom-monsters', {
            id: clash.id, name: `${clash.name} (mine)`, ac: 99, hp: 1,
            abilities: {}, cr: 0, custom: true,
          });
          const merged = await content.compendiumWithCustom('monsters');
          const original = merged.filter((m) => m.id === clash.id);
          c.eq(original.length, 1, 'the SRD record keeps its id, uniquely');
          c.eq(original[0].ac, clash.ac, 'and its own numbers');
          const mine = merged.find((m) => m.name === `${clash.name} (mine)`);
          c.ok(!!mine, 'the custom record is still present');
          c.ok(mine.id !== clash.id, 'under a different id', mine.id);
          c.ok(mine.custom === true, 'and badged as custom');
          await db.del('custom-monsters', mine.id.replace(/-custom$/, ''));
        },
      },
    ],
  },

  /* ---------------- release ---------------------------------------- */
  {
    id: 'release',
    title: 'Release',
    why: 'For ninety-nine commits the app said v1.0 everywhere it said '
       + 'anything, while the changelog-shaped truth lived only in commit '
       + 'titles. A version is a claim the app makes about itself, and a '
       + 'claim made in four places is four chances to lie.',
    scenarios: [
      {
        id: 'version_agrees_everywhere',
        title: 'One version, stated the same way everywhere it is stated',
        why: 'VERSION at the root is the truth. app/version.js is what the '
           + 'browser says, /api/health is what the server says, and the '
           + 'service worker cache name is what installed phones keep - a '
           + 'bump that forgets the cache name ships the old app to every '
           + 'installed device under the new number. run.py --check covers '
           + 'the CHANGELOG half, which the gym cannot reach from app/.',
        async run(c, { version }) {
          c.feature('version');
          const v = version.VERSION;
          c.ok(/^\d+\.\d+\.\d+$/.test(String(v)),
            'the app states a semantic version', String(v));
          const health = await fetch('/api/health').then((r) => r.json())
            .catch(() => ({}));
          c.eq(health.version, v, 'the server states the same one');
          const sw = await fetch('/sw.js').then((r) => r.text()).catch(() => '');
          c.ok(sw.includes(`'toon-anvil-v${v}'`),
            'and the offline cache is named for it, so a bump busts the cache');
        },
      },
      {
        id: 'a_shared_out_run_is_the_whole_run',
        title: 'A gym run in several instances loses nothing on the way',
        why: 'tools/gym.py runs the journeys side by side. A journey in no share, or in an instance that '
           + 'died, would make the run quicker and just as green.',
        async run(c) {
          c.feature('gym');
          const { journeyIds, journeyGroups, runFlows } = await import('./uiflows.js');
          const ids = journeyIds();
          c.eq(new Set(ids).size, ids.length, 'every journey has a name of its own');
          const groups = journeyGroups();
          c.ok(groups.length > 1, 'there is more than one share', String(groups.length));
          c.eq(groups.flat(), ids, 'the shares together are every journey, once, in order');
          const refused = await runFlows(Check, { only: ['no_such_journey'] }).then(() => '', (e) => e.message);
          c.ok(/no_such_journey/.test(refused), 'a name nobody knows is refused, not skipped');
          const wrong = await runMutations({}, { only: ['no_such_mutation'] }).then(() => '', (e) => e.message);
          c.ok(/no_such_mutation/.test(wrong), 'for a mutation too');

          const ran = (id) => ({ id, ok: true, passed: 2, total: 2, failures: [], features: [] });
          const lost = (id, why) => ({ ...ran(id), ok: false, error: why });
          const join = (...parts) => joinParts(['a', 'b', 'c'], parts, lost);
          const passes = (rows) => grade([], rows).bars.find((b) => b.id === 'uiFlowsPassing').ok;
          c.eq(join([ran('c')], [ran('a'), ran('b')]).map((r) => r.id), ['a', 'b', 'c'], 'joined in list order');
          c.ok(passes(join([ran('a'), ran('b')], [ran('c')])), 'all there is a pass');
          c.ok(!passes(join([ran('a'), ran('b')], [])), 'a share that never came back is a failure');
          c.eq(join([ran('a'), ran('b')], []).at(-1).error, 'did not run', 'and says so');
          c.ok(!passes(join([ran('a'), ran('b')], [ran('b'), ran('c')])), 'one that ran twice is a failure');
          c.ok(!passes(join([ran('a'), ran('b'), ran('c')], [{ ...ran('boot'), ok: false }])),
            'an instance whose app never started is a failure');
        },
      },
      {
        id: 'answering_from_cache_starts_no_download',
        title: 'An immutable hit is answered from cache, with nothing fetched behind it',
        why: 'Fonts, icons, sfx and the compendium are about 1.7 MB and change '
           + 'only at release. The worker used to answer them from cache AND '
           + 're-fetch each one in the background on every single load, which '
           + 'overwrote bytes with identical bytes: the cache name IS the '
           + 'release version and activate deletes every other cache, so a hit '
           + 'already came from this release and there was nothing to find. '
           + 'Asserted on the source, because a worker cannot be driven from '
           + 'here - this page has none, and a gym that registered one would '
           + 'start serving the app under test out of a cache.',
        async run(c) {
          c.feature('version', 'offline', 'performance');
          const sw = await fetch('/sw.js').then((r) => r.text()).catch(() => '');
          c.ok(sw.length > 500, 'the worker source is readable', String(sw.length));

          // waitUntil is right in install and activate - they must keep the
          // worker alive while they precache and sweep. In the FETCH handler it
          // means work continuing after the answer has been given, which is
          // exactly the background download this scenario exists to keep out.
          const at = sw.indexOf("addEventListener('fetch'");
          c.ok(at > 0, 'the fetch handler is findable');
          const answering = sw.slice(at);
          c.ok(!/waitUntil/.test(answering),
            'answering a request never leaves a download running behind it');

          const start = answering.indexOf('IMMUTABLE.test(');
          c.ok(start > 0, 'the immutable branch is findable');
          c.ok(/if \(cached\) return bare\(cached\);/.test(answering.slice(start, start + 400)),
            'a cache hit is simply returned');

          // Removing the refresh must not strand a file that really did change,
          // so both ways back are asserted here rather than left to a comment.
          c.ok(/url\.search/.test(sw),
            'a query string still bypasses the cache');
          c.ok(/caches\.delete/.test(sw),
            'and a version bump still drops the whole cache');
        },
      },
      {
        id: 'shell_lists_every_module_the_app_imports',
        title: 'The offline shell is derived from the import graph, not remembered',
        why: 'Soak finding PWA-1: five modules the LAN epics added were '
           + 'missing from the shell, so an installed app opened offline '
           + 'failed to import them. The list had been maintained by hand and '
           + 'by memory. This walks every import from app.js outward and '
           + 'refuses any module the shell does not carry - so the next epic '
           + 'cannot forget one.',
        async run(c) {
          c.feature('version', 'offline');
          const sw = await fetch('/sw.js', { cache: 'no-store' }).then((r) => r.text());
          const block = (sw.match(/const SHELL = \[([\s\S]*?)\n\];/) || [])[1] || '';
          const shell = new Set([...block.matchAll(/^\s*'\.\/([^']*)',/gm)].map((m) => `/${m[1]}`));
          c.ok(shell.size > 60, 'the shell is readable from the worker source', String(shell.size));

          const HARNESS = ['appgym', 'uiflows', 'fixtures', 'runner']
            .map((n) => `/sim/${n}.js`);
          const seen = new Set();
          const queue = ['/app.js'];
          const importsIn = (src, from) => {
            const out = [];
            const needed = [
              ...src.matchAll(/\bfrom\s+['"]([^'"]+)['"]/g),
              ...src.matchAll(/\bimport\s+['"]([^'"]+)['"]/g),
            ].map((m) => m[1]);
            const later = [...src.matchAll(/\bimport\(\s*['"`]([^'"`$]+)['"`]\s*\)/g)].map((m) => m[1]);
            for (const spec of [...needed, ...later]) {
              if (!spec.startsWith('.') && !spec.startsWith('/')) continue;
              const u = new URL(spec, location.origin + from);
              if (u.origin !== location.origin || !u.pathname.endsWith('.js')) continue;
              // Only the harnesses are not the app, and by name: leaving out
              // all of sim/ hid that Homebrew's balance measure needs a network.
              if (HARNESS.includes(u.pathname)) continue;
              out.push(u.pathname);
            }
            return out;
          };
          while (queue.length) {
            const path = queue.shift();
            if (seen.has(path)) continue;
            seen.add(path);
            // eslint-disable-next-line no-await-in-loop
            const src = await fetch(path, { cache: 'no-store' }).then((r) => (r.ok ? r.text() : ''));
            for (const dep of importsIn(src, path)) if (!seen.has(dep)) queue.push(dep);
          }
          c.ok(seen.size > 40, 'the walk found the app', String(seen.size));
          const missing = [...seen].filter((p) => !shell.has(p)).sort();
          c.eq(missing, [], 'every module the app can import is in the shell', missing.join(', '));
          c.ok(seen.has('/sim/campaign.js'), 'the walk reaches what Homebrew measures with');
          const named = ['/ui/qr.js', '/ui/vendor/qrcodegen.js', '/ui/components/rollcard.js',
            '/ui/components/dicerail.js', '/core/pregen.js'];
          c.ok(named.every((p) => shell.has(p)), 'and the five PWA-1 named are among them');
        },
      },
    ],
  },

  /* ---------------- transport -------------------------------------- */
  {
    id: 'transport',
    title: 'How the bytes reach the browser',
    why: 'A cold boot into the Stage moved 2,462 KB in 69 requests and not one '
       + 'byte of it was reusable: every response said no-store, which forbids '
       + 'keeping the bytes and so forbids the conditional request that would '
       + 'have saved them. Three properties hold this together - a stored copy '
       + 'is never reused without asking, the asking is cheap, and compression '
       + 'is spent only where it pays. What is tested is the MECHANISM: the '
       + 'gym must not write into app/, so there is no "edit a file and watch '
       + 'the new bytes arrive" here. That one is a human check, and it is in '
       + 'the commit message.',
    scenarios: [
      {
        id: 'etag_is_a_validator_not_a_hope',
        title: 'A file carries a validator, and the validator decides',
        async run(c) {
          c.feature('transport', 'caching');
          // cache:'no-store' on every request here so the browser's own cache
          // cannot answer for the server: without it a 304 is turned into a
          // 200 from cache before JavaScript ever sees it, and this scenario
          // would be asserting on the browser rather than on us.
          const url = `/core/perf.js?t=${Date.now()}`;
          const first = await fetch(url, { cache: 'no-store' });
          const tag = first.headers.get('ETag');
          c.ok(Boolean(tag), 'a static file arrives with a validator', String(tag));
          const cc = first.headers.get('Cache-Control') || '';
          c.ok(/no-cache/.test(cc), 'which may not be reused without asking', cc);
          c.ok(!/no-store/.test(cc),
            'and may be kept, or there would be nothing to ask about', cc);

          const match = await fetch(url, {
            cache: 'no-store', headers: { 'If-None-Match': tag },
          });
          c.eq(match.status, 304, 'the same validator is answered 304');
          c.eq((await match.text()).length, 0, 'and a 304 carries no body');

          const stale = await fetch(url, {
            cache: 'no-store', headers: { 'If-None-Match': '"0-0"' },
          });
          c.eq(stale.status, 200, 'a validator that does not match gets the file');
          c.ok((await stale.text()).length > 0, 'and gets the whole of it');
        },
      },
      {
        id: 'text_arrives_compressed',
        title: 'Text is compressed on the way out',
        async run(c) {
          c.feature('transport');
          // Asserted on SIZES, from Resource Timing, rather than on the
          // Content-Encoding header. The header only says compression was
          // claimed; encoded-versus-decoded says it happened and by how much,
          // which is the property worth defending.
          const entryFor = async (u) => {
            const want = new URL(u, location.origin).href;
            for (let i = 0; i < 40; i += 1) {
              const hit = performance.getEntriesByType('resource')
                .filter((r) => r.name === want).pop();
              if (hit && hit.responseEnd) return hit;
              // eslint-disable-next-line no-await-in-loop
              await new Promise((r) => setTimeout(r, 25));
            }
            return null;
          };
          performance.clearResourceTimings();    // it keeps 250, and the app is more files than that
          const url = `/data/compendium/glossary.json?t=${Date.now()}`;
          await fetch(url, { cache: 'no-store' }).then((r) => r.arrayBuffer());
          const e = await entryFor(url);
          c.ok(Boolean(e), 'the response is visible to Resource Timing');
          c.ok(e.decodedBodySize > 20000,
            'the file under test is a big one', String(e?.decodedBodySize));
          c.ok(e.encodedBodySize > 0 && e.encodedBodySize < e.decodedBodySize / 2,
            'and it crosses the wire at less than half its size',
            `${e?.encodedBodySize} of ${e?.decodedBodySize}`);
          c.metric('wire_ratio', +(e.encodedBodySize / e.decodedBodySize).toFixed(3),
            { of: 'glossary.json' });
        },
      },
      {
        id: 'stopping_is_not_something_a_link_can_do',
        title: 'The server cannot be stopped by fetching a URL',
        why: 'Closing the app now really does stop the server, which means '
           + 'there is an endpoint that ends the process - and an endpoint '
           + 'like that must be reachable only on purpose. A GET is what a '
           + 'link, a prefetch, an <img src> or anything crawling the app '
           + 'will perform, so a GET must do nothing at all.',
        async run(c) {
          c.feature('transport', 'safety');
          // This scenario NEVER posts. The gym runs against a real server and
          // a POST here would end the run it is part of - so what is checked
          // is the half that is safe to check, and the rest is verified by
          // hand against a server started for the purpose.
          const res = await fetch('/api/quit', { cache: 'no-store' });
          c.ok(res.status >= 400, 'a GET to the stop endpoint is refused',
            String(res.status));
          const alive = await fetch('/api/health', { cache: 'no-store' })
            .then((r) => r.json()).catch(() => null);
          c.ok(alive?.ok === true,
            'and the server is still serving afterwards', JSON.stringify(alive));
        },
      },
      {
        id: 'already_compressed_is_left_alone',
        title: 'A font is not compressed a second time',
        async run(c) {
          c.feature('transport');
          // woff2 carries its own compression. Measured, gzipping one made it
          // LARGER - 116,000 to 116,153 - so the allowlist is by type, not by
          // size, and a font must come back untouched.
          const entryFor = async (u) => {
            const want = new URL(u, location.origin).href;
            for (let i = 0; i < 40; i += 1) {
              const hit = performance.getEntriesByType('resource')
                .filter((r) => r.name === want).pop();
              if (hit && hit.responseEnd) return hit;
              // eslint-disable-next-line no-await-in-loop
              await new Promise((r) => setTimeout(r, 25));
            }
            return null;
          };
          performance.clearResourceTimings();
          const url = `/data/fonts/alegreya-400.woff2?t=${Date.now()}`;
          await fetch(url, { cache: 'no-store' }).then((r) => r.arrayBuffer());
          const e = await entryFor(url);
          c.ok(Boolean(e), 'the response is visible to Resource Timing');
          c.eq(e.encodedBodySize, e.decodedBodySize,
            'a woff2 arrives exactly as it is stored');
        },
      },
      {
        id: 'a_body_that_is_not_an_object_is_refused',
        title: 'A JSON body of the wrong shape gets a 400, not a dropped connection',
        why: 'Soak finding API-1: a list, a string or a number where an object '
           + 'belonged raised inside the handler thread on eleven routes, and '
           + 'the caller got a closed socket with no answer. Nothing in app/ '
           + 'ever sends these shapes, which is exactly why nothing had tested '
           + 'them.',
        async run(c, { table }) {
          c.feature('transport', 'safety');
          for (const [label, body] of [['a list', [1, 2]], ['a string', 'hello'],
            ['a number', 42], ['a bool', true], ['a nested list', [[]]]]) {
            // eslint-disable-next-line no-await-in-loop
            const r = await table.put('characters', 'gym-shape-probe', body, null)
              .catch(() => ({ status: null }));
            c.eq(r.status, 400, `PUT with ${label} for a body is refused with 400`,
              String(r.status));
          }
          const ev = await table.logEvents([1, 2], null).catch(() => ({ status: null }));
          c.eq(ev.status, 400, 'a list of non-objects to the event log is refused');
          const one = await table.logEvents([{ type: 'roll', payload: {} }], null);
          c.eq(one.status, 200, 'a list of objects still lands');
          const alive = await fetch('/api/health', { cache: 'no-store' })
            .then((r) => r.json()).catch(() => null);
          c.ok(alive?.ok === true, 'and the server is still serving afterwards');
        },
      },
    ],
  },

  /* ---------------- connectors ------------------------------------- */
  {
    id: 'connectors',
    title: 'Optional connectors',
    why: 'These are the only part of the app that can reach the network. The '
       + 'property worth testing is not that they work - it is that the app '
       + 'is unharmed when they do not.',
    scenarios: [
      {
        id: 'catalogue_is_a_menu_not_an_advert',
        title: 'Every capability names a real provider, and a built one has code',
        why: 'The catalogue is what a person reads BEFORE putting a credential in a file. '
           + 'The transport has been finished far longer than anything plugged into it, so '
           + 'the temptation is to list what it could do rather than what it does. A row '
           + 'marked built with no code behind it is not an oversight, it is an advert.',
        async run(c) {
          c.feature('connectors', 'catalogue', 'cost');
          const caps = await fetch('/api/providers').then((r) => r.json());
          const cat = caps.capabilities || [];
          c.ok(cat.length > 0, 'the catalogue reaches the browser', String(cat.length));
          c.ok(Boolean(caps.pricesAsOf),
            'and it carries the date its prices came from - a figure with no date is a figure nobody can check');

          const known = new Set(Object.keys(caps.providers || {}));
          for (const cap of cat) {
            c.ok((cap.providers || []).every((p) => known.has(p)),
              `${cap.id} names only providers that exist`, JSON.stringify(cap.providers));
            c.ok(['built', 'planned'].includes(cap.status),
              `${cap.id} says whether it exists`, String(cap.status));
            c.ok(typeof cap.insteadOf === 'string' && cap.insteadOf.length > 20,
              `${cap.id} says what already works without a key`);
            // A user-content capability offered on a hosted provider would
            // break the promise the README makes unconditionally. This check
            // caught read_aloud on its first run: the row was marked as
            // carrying your writing AND offered on ElevenLabs, because there
            // is no local voice model. The rule did not bend - the row moved
            // to the not-offered list, where it says why.
            // The recap has a switch, which counts for what changed in the evening
            // too, and the server lists nobody else for them while that is off.
            if (cap.contentClass === 'user' && !(['session_recap', 'what_changed', 'campaign_fates'].includes(cap.id) && caps.recapAway === true)) {
              c.same(cap.providers, ['ollama'],
                `${cap.id} carries the user's writing, so it is local-only`);
            }
          }

          // Everything the app can spend on must be IN the catalogue, or the
          // ledger has an unnamed row and the privacy rule has a hole. The
          // internal flag keeps such rows off the menu without exempting them
          // from either.
          const ids = new Set(cat.map((x) => x.id));
          const menu = cat.filter((x) => !x.internal);
          c.ok(menu.length > 0, 'the menu is not entirely internal rows',
            `${menu.length} of ${cat.length}`);
          c.ok(ids.has('connector_test'),
            'even the Test button names a capability, so its cost is not a blank row');

          // The anti-advert check: fetch the app's own source and look for
          // the capability id. A row cannot claim to be built unless some
          // module actually asks for it by name.
          const SOURCES = ['/modes/dm/panels.js', '/modes/settings/settings.js',
            '/modes/sheet/sheet.js', '/modes/dm/deck.js',
            '/core/portraits.js', '/core/providers.js', '/modes/dm/soundboard.js', '/modes/dm/prep.js', '/modes/dm/social.js',
            '/modes/dm/screen-model.js', '/modes/dm/screen-things.js', '/modes/dm/helper-offers.js', '/homebrew/ask-rules.js', '/homebrew/picture-ui.js', '/modes/dm/studio.js', '/modes/dm/lay-ask.js'];
          const src = (await Promise.all(SOURCES.map((u) => fetch(u)
            .then((r) => (r.ok ? r.text() : '')).catch(() => '')))).join(' ');
          for (const cap of cat.filter((x) => x.status === 'built')) {
            c.ok(src.includes(`'${cap.id}'`) || src.includes(`"${cap.id}"`),
              `${cap.id} is marked built and a module really asks for it`);
          }

          // And the estimate must be a number or an honest absence - never
          // a zero standing in for 'we could not work it out', because zero
          // is a claim that something is free.
          for (const cap of cat) {
            for (const [pid, v] of Object.entries(cap.estCents || {})) {
              c.ok(v === null || Number.isFinite(v),
                `${cap.id}/${pid} costs a number or says nothing`, String(v));
            }
          }
        },
      },
      {
        id: 'degrade_cleanly',
        title: 'Nothing configured is a clean answer, not an exception',
        async run(c, { providers }) {
          c.feature('connectors');
          // At an open table only the DM may spend. No call said who was
          // asking, so the DM was told to join their own table.
          const real = window.fetch;
          const was = localStorage.getItem('toonanvil.token');
          const keys = [];
          const { refs } = await import('/core/store.js');
          const seated = refs.seat;
          try {
            localStorage.setItem('toonanvil.token', 'gym-seat');
            refs.seat = () => 'dm';
            window.fetch = async (url, o) => {
              keys.push(o?.headers?.['X-Toon-Token']);
              return new Response('{}', { status: 200 });
            };
            await providers.generateText({ prompt: 'hello' });
            await providers.generateImage({ prompt: 'a door' });
            await providers.searchSounds({ query: 'rain' });
            await providers.generateSound({ prompt: 'a bell' });
            for (const seat of ['player', 'alone']) {
              refs.seat = () => seat;
              const made = await providers.generateText({ prompt: 'hello' });
              c.eq([made.ok, keys.length], [false, 4], `and from the seat "${seat}" nothing is asked for`);
            }
          } finally {
            window.fetch = real;
            refs.seat = seated;
            if (was) localStorage.setItem('toonanvil.token', was); else localStorage.removeItem('toonanvil.token');
          }
          c.eq(keys, Array(4).fill('gym-seat'), 'every call says which seat it comes from');
          // Every one of these sits beside something that already works
          // offline. A thrown error would take the working thing down with it,
          // so failure has to be a VALUE.
          const calls = [
            ['generateText', () => providers.generateText({ prompt: 'hello' })],
            ['generateImage', () => providers.generateImage({ prompt: 'a door' })],
            ['searchSounds', () => providers.searchSounds({ query: 'rain' })],
            ['generateSound', () => providers.generateSound({ prompt: 'a bell' })],
          ];
          for (const [name, fn] of calls) {
            let res = null;
            let threw = false;
            try { res = await fn(); } catch { threw = true; }
            c.ok(!threw, `${name} does not throw when unconfigured`);
            c.ok(res && typeof res.ok === 'boolean',
              `${name} returns a result object`);
            if (res && !res.ok) {
              c.ok(typeof res.reason === 'string' && res.reason.length > 10,
                `${name} explains why in words`, res.reason);
            }
          }
        },
      },
      {
        id: 'empty_input_refused',
        title: 'An empty prompt is refused without a network call',
        async run(c, { providers }) {
          c.feature('connectors');
          for (const [name, res] of [
            ['text', await providers.generateText({ prompt: '   ' })],
            ['image', await providers.generateImage({ prompt: '' })],
            ['search', await providers.searchSounds({ query: '' })],
          ]) {
            c.ok(!res.ok, `${name}: empty input is refused`);
            c.ok(!/server|fetch/i.test(res.reason || ''),
              `${name}: refused locally rather than by asking`, res.reason);
          }
        },
      },
      {
        id: 'capabilities_never_leak',
        title: 'Capability reporting never carries a key',
        async run(c, { providers }) {
          c.feature('connectors', 'security');
          const caps = await providers.capabilities({ refresh: true });
          c.ok(typeof caps === 'object', 'capabilities returns an object');
          const blob = JSON.stringify(caps);
          // The whole design is that the browser learns WHETHER, never WHAT.
          c.ok(!/sk-[A-Za-z0-9]/.test(blob), 'no OpenAI-shaped key');
          c.ok(!/sk-ant-/.test(blob), 'no Anthropic-shaped key');
          c.ok(!/"(?:apiKey|api_key|key|token|secret)"\s*:\s*"[^"]{12,}"/i.test(blob),
            'no field that looks like a credential');
          for (const p of Object.values(caps.providers || {})) {
            c.ok(typeof p.configured === 'boolean',
              `${p.label}: reports only whether it is configured`);
          }
        },
      },
      {
        id: 'prices_in_words_and_models_by_name',
        title: 'A price is said in cents, free is only said of free, and a model is found by any of its words',
        async run(c, { providers }) {
          c.feature('connectors', 'cost');
          for (const [cents, said] of [[null, 'price not given'], [undefined, 'price not given'], [0, 'free'],
            [0.001, 'less than 0.01 cents'], [0.0102, 'about 0.01 cents'], [0.204, 'about 0.2 cents'], [1, 'about 1 cent'],
            [4.56, 'about 4.6 cents'], [250, 'about $2.50']]) {
            c.eq(providers.inCents(cents), said, `${cents} cents`);
          }
          const { matching } = await import('/modes/settings/jobs.js');
          const rows = [{ id: 'ink/quill-1', name: 'Ink: Quill One' }, { id: 'mass/m-1', name: 'Mass: Number 1' }];
          for (const [typed, ids] of [['', 2], ['QUILL', 1], ['one ink', 1], ['mass/m', 1], ['quill mass', 0]]) {
            c.eq(matching(rows, typed).length, ids, `"${typed}" finds ${ids}`);
          }
        },
      },
      {
        id: 'the_local_probe_is_not_paid_on_every_visit',
        title: 'Only an explicit re-check re-probes the local services',
        async run(c, { providers }) {
          c.feature('connectors', 'performance');
          // Probing a local service that is NOT running costs the whole
          // timeout - measured at 1.5 s each on a machine whose firewall drops
          // packets to closed ports rather than refusing them. Two of those,
          // serially, on every Settings visit AND before every model call, was
          // three seconds. What keeps it off that path is this contract: only
          // a person asking ("Check again") sends fresh=1, and everything else
          // is happy with a recent answer. Asserted on the REQUEST, not on a
          // stopwatch - a timing assertion here would measure the machine.
          const seen = [];
          const real = window.fetch;
          window.fetch = (url, ...rest) => { seen.push(String(url)); return real(url, ...rest); };
          try {
            providers.forget();
            await providers.capabilities();
            c.ok(seen.length === 1 && !/fresh=/.test(seen[0]),
              'arriving at the screen does not ask for a re-probe', seen.join(' | '));
            await providers.capabilities();
            c.eq(seen.length, 1, 'and looking again does not reach the server at all');
            await providers.capabilities({ refresh: true });
            c.ok(seen.length === 2 && /fresh=1/.test(seen[1]),
              'only an explicit re-check asks the server to really look',
              seen.join(' | '));
          } finally {
            window.fetch = real;
            providers.forget();
          }
        },
      },
      {
        id: 'local_ambience',
        title: 'Ambience needs no key and no network',
        run(c, { providers }) {
          c.feature('connectors', 'sfx');
          const ids = Object.keys(providers.BEDS);
          c.ok(ids.length >= 4, 'several beds are offered', ids.join(', '));
          for (const [id, bed] of Object.entries(providers.BEDS)) {
            c.ok(typeof bed.label === 'string' && bed.label.length > 2,
              `${id} has a readable name`);
            c.ok(bed.gain > 0 && bed.gain < 0.5,
              `${id} is mixed at a sane level`, String(bed.gain));
          }
          const bad = providers.playBed('no-such-bed');
          c.ok(!bad.ok, 'an unknown bed is refused rather than thrown');
        },
      },
      {
        id: 'six_beds_are_six_sounds',
        title: 'Rain, wind, tavern, cave, fire and sea can be told apart',
        why: 'For a year all six were one loop of noise behind six filters. The '
           + 'only check was that each had a name, so nobody noticed until '
           + 'somebody listened. This renders the app\'s own beds and listens. '
           + 'The six old ones are rendered too, and have to fail.',
        async run(c, { providers }) {
          c.feature('connectors', 'sfx');
          const Offline = window.OfflineAudioContext || window.webkitOfflineAudioContext;
          if (!Offline) { c.ok(true, 'this browser cannot render offline, so there is nothing to hear'); return; }
          const { buildBed } = await import('../core/beds.js');
          const { listen, apart } = await import('./listen.js');
          const { seededRng } = await import('../core/rng.js');
          const RATE = 32000;
          const SECONDS = 20;
          const FAR = 4;
          const pairs = (heard) => heard.flatMap(([a, one], i) => heard.slice(i + 1)
            .map(([b, two]) => ({ pair: `${a} and ${b}`, far: apart(one, two) })));

          const heard = [];
          for (const [id, { gain }] of Object.entries(providers.BEDS)) {
            const rng = seededRng(`bed ${id}`).float;
            const ctx = new Offline(1, RATE * (SECONDS + 2), RATE);
            const bed = buildBed(ctx, ctx.destination, id, { gain, rng });
            bed.fill(SECONDS + 2);
            const open = bed.live.size;
            ctx.suspend(SECONDS).then(() => { bed.close(); ctx.resume(); });
            // eslint-disable-next-line no-await-in-loop
            const x = (await ctx.startRendering()).getChannelData(0);
            const step = (from, till) => {
              let most = 0;
              for (let i = Math.floor(from * RATE) + 1; i < till * RATE; i += 1) most = Math.max(most, Math.abs(x[i] - x[i - 1]));
              return most;
            };
            const peak = (from, till) => x.subarray(from * RATE, till * RATE).reduce((n, v) => Math.max(n, Math.abs(v)), 0);
            const one = listen(x.subarray(2 * RATE, SECONDS * RATE), RATE);
            heard.push([id, one]);
            c.metric('bed_loudness', one.loud, { unit: 'dB', of: id });
            c.ok(peak(0, SECONDS) < 0.95, `${id} does not clip`, peak(0, SECONDS).toFixed(2));
            c.ok(step(0, 0.05) < 0.02, `${id} starts without a click`, step(0, 0.05).toFixed(3));
            c.ok(step(SECONDS, SECONDS + 1.5) <= step(2, SECONDS), `${id} ends without a click`);
            c.ok(peak(SECONDS + 1.2, SECONDS + 2) < 0.001, `${id} is silent a second after it is stopped`);
            c.ok(one.again < 0.3, `${id} is not a loop`, one.again.toFixed(2));
            c.ok(open > 3, `${id} is made of many pieces`, String(open));
          }
          const most = Math.max(...heard.map(([, h]) => h.loud));
          for (const [id, h] of heard) {
            const quiet = id === 'cave' ? 9 : 4;
            c.ok(most - h.loud <= quiet, `${id} is about as loud as the others`, `${(most - h.loud).toFixed(1)} dB under the loudest`);
          }
          for (const { pair, far } of pairs(heard)) c.ok(far >= FAR, `${pair} are two sounds`, far.toFixed(1));

          // What the app played before, to show that this would have found it.
          const old = [];
          for (const [id, type, hz, Q, wobble] of [['rain', 'lowpass', 1400, 0.4, 0.2], ['wind', 'bandpass', 620, 0.7, 0.08],
            ['tavern', 'bandpass', 420, 1.4, 0.5], ['cave', 'lowpass', 300, 2.2, 0.05],
            ['fire', 'bandpass', 900, 0.9, 0.9], ['sea', 'lowpass', 800, 0.5, 0.12]]) {
            const rng = seededRng(`old ${id}`).float;
            const ctx = new Offline(1, RATE * SECONDS, RATE);
            const buf = ctx.createBuffer(1, RATE * 4, RATE);
            const d = buf.getChannelData(0);
            let last = 0;
            for (let i = 0; i < d.length; i += 1) { last = (last + 0.02 * (rng() * 2 - 1)) / 1.02; d[i] = last * 3.2; }
            const src = ctx.createBufferSource();
            src.buffer = buf;
            src.loop = true;
            const filter = ctx.createBiquadFilter();
            filter.type = type;
            filter.frequency.value = hz;
            filter.Q.value = Q;
            const lfo = ctx.createOscillator();
            const deep = ctx.createGain();
            lfo.frequency.value = wobble;
            deep.gain.value = hz * 0.35;
            lfo.connect(deep).connect(filter.frequency);
            src.connect(filter).connect(ctx.destination);
            src.start();
            lfo.start();
            // eslint-disable-next-line no-await-in-loop
            old.push([id, listen((await ctx.startRendering()).getChannelData(0).subarray(2 * RATE), RATE)]);
          }
          const same = pairs(old).filter(({ far }) => far < FAR).length;
          c.ok(same >= 12, 'of the old six nearly every pair is found to be one sound', `${same} of 15`);
          c.ok(old.every(([, h]) => h.again > 0.6), 'and to be loops', old.map(([, h]) => h.again.toFixed(2)).join(' '));
        },
      },
      {
        id: 'bed_for_sky',
        title: 'The Deck\'s weather names one bed, or none - never plays one',
        why: 'Rain in the Deck and a rain bed on the Stage were two things '
           + 'that never met. This is the whole mapping, pure, so the Stage '
           + 'can offer one chip and nothing is ever auto-played.',
        run(c, { providers }) {
          c.feature('sfx', 'weather');
          const b = providers.bedForSky;
          c.eq(b({ precip: 'rain', wind: 'calm', terrain: 'forest' }), 'rain', 'rain is rain');
          c.eq(b({ precip: 'downpour', wind: 'gale', terrain: 'coast' }), 'rain',
            'a downpour outranks the gale and the coast');
          c.eq(b({ precip: 'dry', wind: 'gale', terrain: 'coast' }), 'wind',
            'a gale outranks the coast');
          c.eq(b({ precip: 'dry', wind: 'breeze', terrain: 'coast' }), 'sea', 'a calm coast is the sea');
          c.eq(b({ precip: 'dry', wind: 'calm', terrain: 'underdark' }), 'cave',
            'the underdark drips');
          c.eq(b({ precip: 'dry', wind: 'calm', terrain: 'forest' }), null,
            'a dry calm forest day offers nothing');
          c.eq(b({ precip: 'snow', wind: 'breeze', terrain: 'arctic' }), null,
            'snow has no bed, and says so with null rather than the wrong one');
          c.eq(b(null), null, 'no sky, no bed');
          for (const id of ['rain', 'wind', 'sea', 'cave']) {
            c.ok(id in providers.BEDS, `${id} is a bed that exists`);
          }
        },
      },
      {
        id: 'audio_is_off_until_asked',
        title: 'Sound is a choice this device makes, and a framed copy never makes it',
        why: 'Five phones chiming at once is a problem, and a test frame that '
           + 'chimes is a worse one. The rule is pure so it can be stated '
           + 'here in full: nothing stored means off; on means on; and a '
           + 'framed copy of the app is silent whatever is stored - which is '
           + 'what keeps every gym iframe mute with no stub at all.',
        run(c, { audio }) {
          c.feature('audio');
          c.eq(audio.resolveEnabled(null, false), false, 'nothing stored means off');
          c.eq(audio.resolveEnabled('off', false), false, 'anything but on means off');
          c.eq(audio.resolveEnabled('on', false), true, 'on means on');
          c.eq(audio.resolveEnabled('on', true), false,
            'but a framed app is silent whatever is stored');
          c.eq(audio.context(), null,
            'and nothing in this gym has constructed an audio context');
          c.eq(audio.master(), null, 'nor a master gain');
          c.eq([null, '', 'x', '0', '0.35', '7', '-1'].map(audio.resolveVolume), [0.8, 0.8, 0.8, 0, 0.35, 1, 0],
            'a volume of nothing is silence, and only nothing stored is the default');
        },
      },
    ],
  },

  /* ---------------- sound effects ---------------------------------- */
  {
    id: 'sfx',
    title: 'Sound effects',
    why: 'Seventeen short recordings, vendored CC0, played at moments. Two '
       + 'things can go wrong with sound in a browser: it plays when nobody '
       + 'asked (five phones chiming at once, or a test frame), and a file '
       + 'ships without its licence trail. Both are asserted here; neither '
       + 'needs a speaker.',
    scenarios: [
      {
        id: 'stings_are_a_menu',
        title: 'Every sting has a name, a file and a sane level',
        run(c, { sfx }) {
          c.feature('sfx');
          const ids = Object.keys(sfx.STINGS);
          c.ok(ids.length >= 14, 'enough stings for four bundles', String(ids.length));
          for (const [id, st] of Object.entries(sfx.STINGS)) {
            c.ok(typeof st.label === 'string' && st.label.length > 2,
              `${id} has a readable name`);
            c.ok(st.gain > 0 && st.gain < 0.5,
              `${id} is mixed at a sane level`, String(st.gain));
            c.ok(typeof st.file === 'string' && st.file.endsWith('.mp3'),
              `${id} names an mp3 - the one format every phone plays`, String(st.file));
            c.ok(id === id.toLowerCase() && !id.includes(' '), `${id} is a kebab id`);
          }
        },
      },
      {
        id: 'unknown_sting_refused_before_webaudio',
        title: 'A sting nobody defined is refused before Web Audio is touched',
        why: 'The first gate is the cheapest: a typo is not a sound, and it '
           + 'must not become a constructed context either.',
        run(c, { sfx }) {
          c.feature('sfx');
          const calls = [];
          const Spy = function SpyContext() { calls.push('constructed'); throw new Error('spy'); };
          const saved = [window.AudioContext, window.webkitAudioContext];
          window.AudioContext = Spy; window.webkitAudioContext = Spy;
          try {
            const r = sfx.play('no-such-sting');
            c.ok(!r.ok, 'refused rather than thrown');
            c.ok(String(r.reason).includes('no-such-sting'),
              'and the reason names the id', String(r.reason));
            c.eq(calls.length, 0, 'without constructing an audio context');
          } finally {
            window.AudioContext = saved[0]; window.webkitAudioContext = saved[1];
          }
        },
      },
      {
        id: 'sound_is_off_by_default',
        title: 'With nothing chosen, a real sting is refused in words and stays silent',
        run(c, { sfx, audio }) {
          c.feature('sfx', 'audio');
          const key = audio.SOUND_KEY;
          let had = null;
          try { had = localStorage.getItem(key); localStorage.removeItem(key); } catch { /* fine */ }
          const calls = [];
          const Spy = function SpyContext() { calls.push('constructed'); throw new Error('spy'); };
          const saved = [window.AudioContext, window.webkitAudioContext];
          window.AudioContext = Spy; window.webkitAudioContext = Spy;
          try {
            const r = sfx.play('crit');
            c.ok(!r.ok, 'a real sting is refused when sound is off');
            c.ok(String(r.reason).includes('off'), 'and says sound is off', String(r.reason));
            c.eq(calls.length, 0, 'no context was constructed');
            c.eq(audio.context(), null, 'and none exists afterwards');
          } finally {
            window.AudioContext = saved[0]; window.webkitAudioContext = saved[1];
            try { if (had !== null) localStorage.setItem(key, had); } catch { /* fine */ }
          }
        },
      },
      {
        id: 'pack_manifest_matches_stings',
        title: 'Every sting ships with its file, its licence trail, and a size',
        why: 'A vendored recording with no source line is a licence problem '
           + 'waiting for an audience. The manifest is the trail; this keeps '
           + 'the code and the trail from drifting apart, and the pack small '
           + 'enough that an installed phone keeps it offline.',
        async run(c, { sfx }) {
          c.feature('sfx', 'licence');
          const m = await fetch('/assets/sfx/manifest.json').then((r) => r.json())
            .catch(() => null);
          c.ok(!!m && Array.isArray(m.files), 'the manifest is served');
          if (!m) return;
          const byFile = new Map(m.files.map((f) => [f.file, f]));
          let total = 0;
          for (const [id, st] of Object.entries(sfx.STINGS)) {
            const row = byFile.get(st.file);
            c.ok(!!row, `${id}: ${st.file} is in the manifest`);
            if (!row) continue;
            c.ok(typeof row.source === 'string' && row.source.startsWith('http'),
              `${id} names its source`);
            c.ok(typeof row.author === 'string' && row.author.length > 2,
              `${id} names its author`);
            c.ok(row.licence === 'CC0-1.0', `${id} is CC0`, String(row.licence));
            c.ok(row.bytes > 0 && row.bytes <= 60000, `${id} is a small file`, String(row.bytes));
            total += row.bytes || 0;
            const head = await fetch(`/assets/sfx/${st.file}`, { method: 'HEAD' })
              .catch(() => null);
            c.ok(!!head && head.status === 200, `${id} is actually served`,
              String(head && head.status));
            c.ok(!!head && String(head.headers.get('content-type')).includes('audio/mpeg'),
              `${id} is served as audio/mpeg`,
              String(head && head.headers.get('content-type')));
          }
          c.ok(total <= 400000, 'the whole pack stays under the budget', `${total} bytes`);
        },
      },
    ],
  },

  /* ---------------- moments ---------------------------------------- */
  {
    id: 'moments',
    title: 'Moments',
    why: 'The app recorded a great deal and celebrated almost none of it. '
       + 'The table from event to moment is pure so it can be asserted '
       + 'whole: every row names a real event type, the dice sound follows '
       + 'the roll flags rather than the separate crit event (or an attack '
       + 'crit would ring twice), and an unknown event is nothing at all.',
    scenarios: [
      {
        id: 'moment_for_event_is_total',
        title: 'Every moment answers to a real event, and nothing else',
        run(c, { moments, events }) {
          c.feature('moments');
          for (const t of moments.MOMENT_EVENTS) {
            c.ok(t in events.EVENT_TYPES, `${t} is a real event type`);
            c.ok(!!moments.momentFor({ type: t, payload: {} }),
              `${t} yields a moment`);
          }
          c.eq(moments.momentFor({ type: 'roll', payload: { crit: true } })?.sting,
            'crit', 'a natural twenty rings the crit');
          c.eq(moments.momentFor({ type: 'roll', payload: { fumble: true } })?.sting,
            'fumble', 'a natural one thuds');
          c.eq(moments.momentFor({ type: 'roll', payload: {} })?.sting, 'dice',
            'any other roll is just dice');
          c.eq(moments.momentFor({ type: 'crit', payload: {} }), null,
            'the separate crit event is silent, or an attack crit would ring twice');
          const revive = moments.momentFor({ type: 'death_save', payload: { roll: 20 } });
          c.eq(moments.momentFor({ type: 'death_save', payload: { roll: 18, result: 'revive' } })?.sting, 'revive', 'and so is an 18 for a Champion');
          c.eq(revive?.sting, 'revive', 'a twenty on a death save is the revive');
          c.ok(!!revive?.title, 'and it is a moment with a card');
          c.eq(moments.momentFor({ type: 'death_save', payload: { roll: 11 } })?.sting,
            'death-tick', 'any other death save ticks');
          c.ok(!!moments.momentFor({ type: 'downed', payload: {} })?.title,
            'going down is a card, not just a sound');
          c.eq(moments.momentFor({ type: 'no_such_event', payload: {} }), null,
            'an unknown event is nothing');
          c.eq(moments.momentFor(null), null, 'and so is no event');
          c.eq(moments.momentFor({ type: 'level_up', payload: { level: 3 } })?.sting,
            'level-up', 'a level gained has its fanfare');
          const rest = moments.momentFor({ type: 'rest_long', payload: {} });
          c.eq(rest?.sting, 'rest-long', 'a long rest has its sound');
          c.ok(!!rest?.title, 'and is a chapter break with a card');
        },
      },
    ],
  },

  /* ---------------- speak ------------------------------------------ */
  {
    id: 'speak',
    title: 'The DM\'s voice',
    why: 'A pitch shifter that is only ever heard cannot be graded, so the '
       + 'chain is built on an offline context here and its output is '
       + 'MEASURED: a known tone goes in, the fundamental that comes out is '
       + 'read by autocorrelation, and the ruler is proven on a plain sine '
       + 'before anything is asked of it. Nothing in this suite makes a sound.',
    scenarios: [
      {
        id: 'presets_are_a_menu',
        title: 'Every preset is complete, in range, and named for what it does',
        run(c, { speak }) {
          c.feature('speak');
          const ids = Object.keys(speak.PRESETS);
          c.ok(ids.length >= 6, 'enough voices to choose from', ids.join(', '));
          c.eq(ids[0], 'plain', 'your own voice comes first');
          for (const [id, p] of Object.entries(speak.PRESETS)) {
            c.ok(typeof p.label === 'string' && p.label.length > 2, `${id} has a name`);
            c.ok(typeof p.line === 'string' && p.line.length > 10, `${id} says what it sounds like`);
            c.eq(JSON.stringify(speak.normalize(p.settings)), JSON.stringify(
              { ...speak.DEFAULTS, ...p.settings }), `${id} is already in range`);
            c.ok(p.settings.gain <= 1.2, `${id} cannot blast the room`, String(p.settings.gain));
          }
          const junk = speak.normalize({ pitch: 40, tone: 'loud', drive: -3, gain: 9 });
          c.eq(junk.pitch, 12, 'pitch is clamped');
          c.eq(junk.tone, 0, 'junk becomes the default');
          c.eq(junk.drive, 0, 'a negative drive is zero');
          c.eq(junk.gain, 2, 'gain is capped');
          c.eq(speak.normalize(null).grain, 0.04, 'nothing at all is the defaults');
          c.near(speak.ratioFor(-12), 0.5, 1e-9, 'twelve down halves');
          c.near(speak.ratioFor(0), 1, 1e-9, 'zero is untouched');
          c.near(speak.ratioFor(12), 2, 1e-9, 'twelve up doubles');
        },
      },
      {
        id: 'chain_shifts_pitch_as_told',
        title: 'A tone through the chain comes out at the octave it was told',
        why: 'The ruler first, then the thing. If the meter cannot read a '
           + 'bare sine, nothing it says about the shifter means anything.',
        async run(c, { speak, audio }) {
          c.feature('speak', 'audio');
          const Offline = window.OfflineAudioContext || window.webkitOfflineAudioContext;
          c.ok(!!Offline, 'this browser can render audio offline');
          if (!Offline) return;

          // The fundamental, by autocorrelation: the first lag whose
          // correlation peaks above half the energy, refined parabolically.
          const fundamentalHz = (d, sr) => {
            const minLag = Math.floor(sr / 1200);
            const maxLag = Math.floor(sr / 80);
            const acf = (lag) => {
              let s = 0;
              for (let i = 0; i + lag < d.length; i += 1) s += d[i] * d[i + lag];
              return s;
            };
            const r0 = acf(0) || 1;
            let prev = acf(minLag - 1);
            let cur = acf(minLag);
            for (let lag = minLag; lag < maxLag; lag += 1) {
              const next = acf(lag + 1);
              if (cur > prev && cur >= next && cur > 0.5 * r0) {
                const denom = prev - 2 * cur + next;
                const delta = denom ? (0.5 * (prev - next)) / denom : 0;
                return sr / (lag + delta);
              }
              prev = cur; cur = next;
            }
            return NaN;
          };

          const render = async (pitch) => {
            const ctx = new Offline(1, 44100, 44100);
            const osc = ctx.createOscillator();
            osc.frequency.value = 440;
            if (pitch === null) {
              osc.connect(ctx.destination);
            } else {
              const built = await speak.buildChain(ctx, speak.normalize({ pitch }));
              if (!built.ok) throw new Error(built.reason);
              osc.connect(built.chain.input);
              built.chain.output.connect(ctx.destination);
              built.chain.output.gain.value = 1;
            }
            osc.start(0);
            const buf = await ctx.startRendering();
            const d = buf.getChannelData(0);
            // The last half second: the ring has filled and the ramps are done.
            return fundamentalHz(d.subarray(d.length >> 1), buf.sampleRate);
          };

          const plain = await render(null);
          c.near(plain, 440, 2, 'the ruler reads a plain sine right');
          c.metric('pitch_hz', plain, { unit: 'Hz', of: 'plain' });
          for (const [pitch, want] of [[-12, 220], [0, 440], [12, 880]]) {
            // eslint-disable-next-line no-await-in-loop
            const got = await render(pitch);
            // Within 3% - half a semitone - so it is unambiguously THIS
            // octave and not a neighbour, while leaving the granular
            // shifter its warble. Relative, not absolute Hz: 8 Hz is a
            // third of a semitone at 220 but a twelfth of one at 880.
            c.near(got, want, want * 0.03, `${pitch} semitones lands on the ${want} Hz octave`);
            c.metric('pitch_hz', got, { unit: 'Hz', of: String(pitch) });
          }
          c.eq(audio.context(), null, 'built on the offline context, never the app\'s');
        },
      },
      {
        id: 'timbres_have_one_home_and_none_on_the_wire',
        title: 'A voice is addressed, saved and forgotten - and never on a combatant',
        run(c, { speak, dm }) {
          c.feature('speak', 'timbres');
          // Addressing: monster by kind, custom by name, NPC by id, PC never.
          c.eq(speak.refFor({ kind: 'monster', monsterId: 'goblin' }), 'monster:goblin',
            'a monster is addressed by its kind');
          c.eq(speak.refFor({ kind: 'custom', name: 'The Whisperer' }), 'custom:the whisperer',
            'a custom by its name, lowercased');
          c.eq(speak.refFor({ id: 'npc-mayor', name: 'Mayor' }), 'npc:npc-mayor',
            'an NPC by its id');
          c.eq(speak.refFor({ kind: 'pc', characterId: 'c1' }), null,
            'a player character carries no voice');
          c.eq(speak.refFor(null), null, 'and nothing is nothing');

          // Round-trip on a campaign record, without mutating the original.
          const camp = { id: 'c', name: 'C', timbres: { 'monster:orc': { pitch: -2 } } };
          const before = JSON.stringify(camp);
          const set = speak.withTimbre(camp, 'monster:goblin', { pitch: 6, gain: 9 });
          c.eq(JSON.stringify(camp), before, 'withTimbre does not touch the original');
          c.eq(set.timbres['monster:goblin'].pitch, 6, 'the new voice is saved');
          c.eq(set.timbres['monster:goblin'].gain, 2, 'normalised on the way in');
          c.eq(set.timbres['monster:orc'].pitch, -2, 'and the old one is kept');
          c.eq(speak.timbreIn(set, 'monster:goblin')?.pitch, 6, 'and read back');
          const gone = speak.withoutTimbre(set, 'monster:goblin');
          c.eq(speak.timbreIn(gone, 'monster:goblin'), null, 'and forgotten');
          c.eq(speak.timbreIn(gone, 'monster:orc')?.pitch, -2, 'without taking the others');

          // The campaign is read before the machine's fallback.
          c.eq(speak.timbreFor('monster:orc', set)?.pitch, -2, 'the campaign wins when it has one');
          c.eq(speak.timbreFor('monster:nobody', set), null, 'and a miss is null, not a throw');

          // And nothing voice-shaped ever rides a combatant to the players.
          dm.runner.reset();
          dm.runner.addCustom({ name: 'Gym Ogre', ac: 12, hp: 10, initMod: 0 });
          c.ok(!JSON.stringify(dm.runner.snapshot()).includes('timbre'),
            'the fight snapshot carries no voice');
          dm.runner.reset();
        },
      },
    ],
  },

  /* ---------------- deeds ------------------------------------------ */
  {
    id: 'deeds',
    title: 'Deeds',
    why: 'An achievement is a claim about the past, and the only honest '
       + 'source for that is the record. Every deed here is earned by a '
       + 'specific event and stamped with that event\'s own time; nothing is '
       + 'inferred, nothing is teased, and nothing is printed as a digit.',
    scenarios: [
      {
        id: 'deeds_come_only_from_recorded_events',
        title: 'A deed is earned by one event, at that event\'s time, in order',
        run(c, { deeds }) {
          c.feature('deeds');
          const at = (i) => `2026-08-21T10:${String(i).padStart(2, '0')}:00.000Z`;
          const ev = (type, payload = {}, i = 0) => ({ id: `e${i}`, ts: at(i), type, payload });
          c.eq(deeds.earnedDeeds([]).length, 0, 'an empty record earns nothing');
          const one = deeds.earnedDeeds([ev('roll', { crit: true }, 7)]);
          c.eq(one.length, 1, 'a natural twenty earns one deed');
          c.eq(one[0]?.id, 'natural_twenty', 'the right one');
          c.eq(one[0]?.earnedAt, at(7), 'stamped with the event\'s own time');
          // Order matters: healed BEFORE downed is not standing back up.
          c.eq(deeds.earnedDeeds([ev('healed', {}, 1), ev('downed', {}, 2)]).length, 0,
            'healed before going down earns nothing');
          const up = deeds.earnedDeeds([ev('downed', {}, 1), ev('healed', {}, 2)]);
          c.eq(up[0]?.id, 'stood_back_up', 'healed after going down is standing back up');
          c.eq(up[0]?.earnedAt, at(2), 'at the time of the heal, not the fall');
          // Counts: the twenty-fourth cast is not the twenty-fifth.
          const casts = (n) => Array.from({ length: n }, (_, i) => ev('spell_cast', {}, i));
          c.ok(!deeds.earnedDeeds(casts(24)).some((d) => d.id === 'spellslinger'),
            'twenty-four spells is not spellslinger');
          const slinger = deeds.earnedDeeds(casts(25)).find((d) => d.id === 'spellslinger');
          c.ok(!!slinger, 'twenty-five is');
          c.eq(slinger?.earnedAt, at(24), 'stamped at the twenty-fifth cast');
          // An evening is a day something happened to this hero.
          const nights = (days) => Array.from({ length: 5 }, (_, i) => ({ ...ev('roll', { nat: 9 }, i), ts: `2026-08-${days ? 10 + i : 10}T19:0${i}:00.000Z` }));
          c.ok(!deeds.earnedDeeds(nights(false)).length, 'five rolls in one evening are one evening');
          c.ok(deeds.earnedDeeds(nights(true)).some((d) => d.id === 'regular'), 'on five days they make a regular');
          // Only what happens while the DM runs the game, and only on the DM's word.
          const mark = (on) => ev('play_marked', { on });
          const mine = (e) => ({ ...e, characterId: 'k' });
          const rest = mine(ev('rest_long'));
          c.eq(deeds.owedDeeds([rest], ['k']).length, 0, 'a rest before the game runs earns nothing');
          c.eq(deeds.owedDeeds([mark(true), mark(false), rest], ['k']).length, 0, 'nor one after it stands');
          const run = [mark(true), rest];
          c.eq(deeds.owedDeeds(run, ['k'])[0]?.deed.id, 'well_rested', 'one while it runs waits for the DM');
          c.eq(deeds.awardedDeeds(run, 'k').length, 0, 'and the player has nothing yet');
          const sent = [...run, mine(ev('deed_awarded', { deed: 'well_rested' }))];
          c.eq(deeds.awardedDeeds([...sent, sent.at(-1)], 'k').length, 1, 'sent twice it is one deed');
          c.eq(deeds.owedDeeds(sent, ['k']).length, 0, 'and it waits no longer');
          c.eq(deeds.owedDeeds([...run, mine(ev('deed_passed', { deed: 'well_rested' }))], ['k']).length, 0, 'one turned down is not asked again');
          // Every deed in the table has a title, a line and an earn function.
          for (const d of deeds.DEEDS) {
            c.ok(typeof d.title === 'string' && typeof d.line === 'string'
              && typeof d.earn === 'function', `${d.id} is a complete deed`);
          }
        },
      },
      {
        id: 'deeds_speak_in_words',
        title: 'Dates and counts come out as words, never digits',
        why: 'The phone gym counts distinct numbers on a screen and vetoes '
           + 'a screen that carries too many. A panel of earned dates would '
           + 'spend that budget for nothing, so it speaks in words.',
        run(c, { deeds }) {
          c.feature('deeds');
          const stamps = ['2026-08-21T10:00:00Z', '2025-01-01T00:00:00Z', '2024-12-31T23:59:59Z',
            '2026-02-03T12:00:00Z', '2000-06-15T12:00:00Z', '2005-03-09T12:00:00Z',
            '2031-11-30T12:00:00Z', '2026-08-02T12:00:00Z', '2026-08-12T12:00:00Z',
            '2026-08-20T12:00:00Z', '2026-08-23T12:00:00Z', '1999-07-04T12:00:00Z'];
          for (const s of stamps) {
            const w = deeds.dateInWords(s);
            c.ok(!/[0-9]/.test(w), `${s} in words carries no digit`, w);
            c.ok(/ of /.test(w), 'and reads as a date');
          }
          c.eq(deeds.dateInWords('2026-08-21T12:00:00Z').startsWith('the twenty-first of August'), true,
            'the twenty-first of August');
          for (let n = 0; n <= 40; n += 1) {
            c.ok(!/[0-9]/.test(deeds.countInWords(n)), `${n} in words carries no digit`);
          }
          c.eq(deeds.countInWords(0), 'none', 'zero is none');
          c.eq(deeds.countInWords(3), 'three', 'three is three');
          c.eq(deeds.countInWords(21), 'twenty-one', 'twenty-one is hyphenated');
          c.eq(deeds.countInWords(40), 'many', 'past thirty is many');
          c.ok(!/[0-9]/.test(deeds.dateInWords('not a date')), 'an undated stamp still has no digit');
        },
      },
    ],
  },

  /* ---------------- the table -------------------------------------- */
  {
    id: 'pregen',
    title: 'Quick party pregens',
    why: 'A pregen with an illegal skill or a ghost item is a trap that '
       + 'springs mid-session, the first time a player taps the thing. '
       + 'Forged heroes must be table-grade: born complete (their identity '
       + 'fields freeze at the claim), rules-legal, armed, and deterministic '
       + 'so a party can be rerolled by seed.',
    scenarios: [
      {
        id: 'pregen_party_is_table_grade',
        title: 'Every forged hero is complete, legal, and derivable',
        async run(c, { pregen, sources, spells }) {
          c.feature('pregen', 'table', 'derive');
          const src = { ...sources, spells };
          const party = pregen.forgeParty(8, src, 7);
          c.eq(party.length, 8, 'eight recipes forge eight heroes');

          const ABILITY_WORDS = { str: 'strength', dex: 'dexterity',
            con: 'constitution', int: 'intelligence', wis: 'wisdom',
            cha: 'charisma' };
          const sortedArray = [...STANDARD_ARRAY]
            .sort((a, b) => a - b).join(',');
          const parseChoices = (s) => {
            const m = /choose\s+(?:any\s+)?(\d+)/i.exec(s || '');
            const after = (String(s || '').split(':')[1] || '');
            return {
              count: m ? Number(m[1]) : 0,
              list: after.split(/,|\bor\b/).map((x) => x.trim())
                .filter((x) => /^[A-Z]/.test(x)),
            };
          };
          const bgSkills = (bg) => String(bg?.skillProficiencies || '')
            .split(/\s+and\s+|,/i).map((s) => s.trim()).filter(Boolean);

          for (const hero of party) {
            const who = hero.pregen;
            const recipe = pregen.RECIPES.find((r) => r.id === who);
            const cls = (sources.classes || [])
              .find((x) => x.id === hero.classes[0].class);
            const bg = (sources.backgrounds || [])
              .find((b) => b.id === hero.background);

            c.eq(Object.values(hero.abilities).sort((a, b) => a - b).join(','),
              sortedArray, `${who}: abilities are the standard array`);
            c.eq(hero.abilityMethod, 'array', `${who}: and say so`);
            c.ok(!('ownerId' in hero),
              `${who}: born unclaimed - ownerId absent, not null`);
            c.ok(!!(sources.species || []).find((s) => s.id === hero.species),
              `${who}: a real species`, hero.species);
            c.ok(!!bg, `${who}: a real background`, hero.background);

            const d = derive(hero, src);
            c.eq(d.choices.filter((x) => x.panel === 'feats' && (!x.value || x.problem)), [],
              `${who}: the background's feat and every choice after it are made`);
            c.eq(levelup.openQuestions(hero, d, src).map((q) => q.text), [],
              `${who}: nothing is still to choose`);
            c.eq([hero.choices['feat:background'], hero.abilityBonuses],
              [feats.backgroundGifts(bg).feat, {}], `${who}: as choices, the way Build makes them`);

            // 2024 rules: the +2/+1 must come from the background's three.
            const legalAbs = String(bg?.abilityScores || '').toLowerCase();
            const bonuses = feats.parseIncrease(hero.choices['background:increase']);
            c.eq(Object.values(bonuses).sort(), [1, 2], `${who}: +2 and +1`);
            for (const [ab, v] of Object.entries(bonuses)) {
              c.ok(legalAbs.includes(ABILITY_WORDS[ab]),
                `${who}: +${v} ${ab} is on the ${hero.background} list`,
                legalAbs);
            }

            const { count, list } = parseChoices(cls?.skillChoices);
            c.ok(recipe.skills.length <= count,
              `${who}: takes no more class skills than offered`,
              `${recipe.skills.length} of ${count}`);
            if (list.length) {
              for (const sk of recipe.skills) {
                c.ok(list.includes(sk),
                  `${who}: "${sk}" is on the class skill list`);
              }
            }
            for (const sk of bgSkills(bg)) {
              c.ok(hero.skills.includes(sk),
                `${who}: background skill ${sk} carried`);
            }

            const conTotal = hero.abilities.con
              + (bonuses.con || 0);
            const wantHp = (cls?.hitDie || 8)
              + Math.floor((conTotal - 10) / 2)
              + (hero.species === 'dwarf' ? 1 : 0);
            c.eq(hero.hp.max, wantHp, `${who}: level-1 HP formula`);
            c.eq(d.hp.max, hero.hp.max,
              `${who}: derive() agrees with the stored maximum`);
            c.eq(d.proficiencyBonus, 2, `${who}: proficiency +2 at level 1`);
            c.ok(d.ac >= 10, `${who}: an AC`, String(d.ac));

            const wantKit = [recipe.kit.weapon, recipe.kit.armor,
              recipe.kit.shield ? 'Shield' : null].filter(Boolean);
            const got = hero.inventory.map((i) => i.name);
            for (const item of wantKit) {
              c.ok(got.includes(item),
                `${who}: ${item} resolved from the SRD`, got.join(', '));
            }
            c.ok(hero.inventory.every((i) => i.qty === 1 && (i.equipped || i.kind === 'gear')),
              `${who}: the kit arrives equipped`);

            if (recipe.spells) {
              const ids = new Set((spells || []).map((s) => s.id));
              c.ok(hero.spells.prepared.length >= 1,
                `${who}: a caster arrives with spells prepared`);
              for (const id of [...hero.spells.prepared, ...hero.spells.known]) {
                c.ok(ids.has(id), `${who}: spell "${id}" is real`);
              }
              // The anti-rot pair: a renamed SRD id must FAIL here, not
              // silently thin the spellbook.
              c.eq(hero.spells.prepared.length, recipe.spells.prepared.length,
                `${who}: every curated prepared spell resolved`);
              c.eq(hero.spells.known.length, recipe.spells.known.length,
                `${who}: every curated cantrip resolved`);
            }
          }
        },
      },
      {
        id: 'pregen_same_seed_same_bytes',
        title: 'Same seed, same party - byte for byte',
        async run(c, { pregen, sources, spells }) {
          c.feature('pregen');
          const src = { ...sources, spells };
          const a = JSON.stringify(pregen.forgeParty(4, src, 42));
          c.ok(a === JSON.stringify(pregen.forgeParty(4, src, 42)),
            'same seed, byte-identical party');
          c.ok(a !== JSON.stringify(pregen.forgeParty(4, src, 43)),
            'a new seed rerolls the party');
          const names = pregen.forgeParty(8, src, 5).map((h) => h.name);
          c.eq(new Set(names).size, names.length,
            'no two heroes in one forge share a name', names.join(', '));
        },
      },
    ],
  },
  {
    id: 'clocks',
    title: 'Clocks: pressure that advances with the day',
    why: 'A clock is a promise with a countdown. If it can overfill, tick '
       + 'twice, or strike again once struck, the DM is holding a lie about '
       + 'when the ritual completes - and the players are watching a '
       + 'progress bar that means nothing.',
    scenarios: [
      {
        id: 'clock_ticks_are_bounded_and_strike_once',
        title: 'Segments clamp, and the strike happens exactly once',
        async run(c, { campaign, events }) {
          c.feature('clocks', 'world');
          const clock = campaign.newClock('The ritual completes', 6);
          c.eq(clock.filled, 0, 'a new clock starts empty');
          c.eq(clock.size, 6, 'with the size it was given');
          c.ok(!clock.public && !clock.advanceOnDay,
            'and is secret and manual until the DM says otherwise');
          c.eq(campaign.newClock('x', 99).size, 12,
            'an absurd size is clamped to something drawable');

          c.eq(campaign.tickClock(clock, 2).filled, 2, 'ticking fills');
          c.eq(campaign.tickClock(clock, -5).filled, 0,
            'winding back stops at empty, never negative');
          c.eq(campaign.tickClock(clock, 99).filled, 6,
            'and forward stops at full');

          // The day carries only the clocks tied to it.
          const daily = { ...campaign.newClock('Siege', 3), advanceOnDay: true };
          const manual = campaign.newClock('Debt', 3);
          let list = [daily, manual];
          let out = campaign.advanceDayClocks(list);
          c.eq(out.clocks[0].filled, 1, 'a daily clock ticks with the day');
          c.eq(out.clocks[1].filled, 0, 'a manual one does not');
          c.eq(out.struck.length, 0, 'and nothing struck yet');

          out = campaign.advanceDayClocks(out.clocks);
          out = campaign.advanceDayClocks(out.clocks);
          c.eq(out.struck.length, 1, 'the last segment strikes');
          c.eq(out.struck[0].label, 'Siege', 'naming the clock that landed');
          const again = campaign.advanceDayClocks(out.clocks);
          c.eq(again.struck.length, 0, 'a full clock never strikes twice');
          c.eq(again.clocks[0].filled, 3, 'and never overfills');

          // A record from before clocks existed advances without inventing.
          list = campaign.advanceDayClocks(undefined);
          c.eq(list.clocks.length, 0, 'a campaign with no clocks is fine');

          c.ok(!!events.EVENT_TYPES.clock_advanced,
            'the strike has an event type');
          c.ok(events.EVENT_TYPES.clock_advanced.notable,
            'and it is notable - the Chronicle wants the moment');
        },
      },
      {
        id: 'a_strike_happens_once_and_can_be_taken_back',
        title: 'A clock that strikes moves the standing it names, once',
        async run(c) {
          c.feature('clocks', 'world');
          const { fillClock, turnDay, canUndo } = await import('../core/strikes.js');
          const at = (more) => ({ id: 'c', day: 5, factions: [{ id: 'f', name: 'The Veil', standing: 9 }],
            clocks: [{ id: 'k', label: 'Siege', size: 2, filled: 0, strikes: [
              { id: 'a', kind: 'standing', factionId: 'f', by: 4 }, { id: 'b', kind: 'reminder', text: 'Run', after: 1 }], ...more }] });
          const camp = at();
          c.eq(fillClock(camp, 'k', 1).fired, null, 'part of the way does nothing');
          const { fired } = fillClock(camp, 'k', 2);
          c.eq([camp.factions[0].standing, fired.standing[0].by], [10, 1], 'the standing stops at 10, and what it moved is kept');
          c.eq(fired.todo.map((t) => t.kind), ['reminder'], 'the rest is written down to be done');
          c.ok(!canUndo(camp.clocks[0]), 'and is done before it can be taken back');
          c.eq(fillClock(camp, 'k', 2).fired, null, 'full already: nothing');
          fillClock(camp, 'k', 1);
          c.eq([fillClock(camp, 'k', 2).fired, camp.factions[0].standing], [null, 10], 'one part back and on again does not strike twice');
          fillClock(camp, 'k', 0);
          c.eq(fillClock(camp, 'k', 2).fired?.id, 'k:2', 'emptied and filled anew it does');
          c.eq(fillClock(camp, 'gone', 2), null, 'a clock that is gone is said to be');

          const daily = at({ advanceOnDay: true });
          c.eq(turnDay(daily).length + turnDay(daily).length, 1, 'a daily clock strikes on its last day');
          const jumped = at({ advanceOnDay: true });
          c.eq([turnDay(jumped, 40).length, jumped.day, jumped.clocks[0].filled], [0, 40, 0], 'setting the date ticks nothing');
          const due = at({ dueDay: 7 });
          c.eq([turnDay(due).length, turnDay(due, 30).length, turnDay(due, 2).length, turnDay(due, 30).length], [0, 1, 0, 0], 'a day of its own is met when passed, once');
          const plain = { day: 5 };
          c.eq([turnDay(plain), plain.day], [[], 6], 'an older campaign with no clocks turns too');
        },
      },
      {
        id: 'a_calendar_names_days_and_moves_none',
        title: 'Every day has one name, and every name leads back to its day',
        async run(c) {
          c.feature('world');
          const { calendarOf, dateOf, dayOf, dayWords, monthOf } = await import('../core/calendar.js');
          const { READY, PARTS, newCalendar, readWhen, nameDay } = await import('../core/calendar-text.js');
          c.eq(dayWords(calendarOf({ day: 12 }), 12), 'Day 12', 'an older campaign says the number');
          c.eq(newCalendar('plain'), null, 'numbered days are no calendar');
          for (const which of Object.keys(READY).filter((w) => w !== 'plain')) {
            const cal = calendarOf({ calendar: newCalendar(which) });
            let wrong = 0;
            for (let d = -900; d <= 900; d += 1) {
              const m = monthOf(cal, d);
              if (dayOf(cal, dateOf(cal, d)) !== d || readWhen(cal, dayWords(cal, d), 1).day !== d || d < m.first || d > m.last) wrong += 1;
            }
            c.eq(wrong, 0, `${which}: 1801 days there and back`);
            c.ok(cal.festivals.every((f) => f.shown === false), `${which}: its festivals start hidden`);
            for (const [name, part] of Object.entries(PARTS)) {
              c.eq(part.write({ ...cal, ...part.read(part.write(cal), cal) }), part.write(cal), `${which}: ${name} read back as written`);
            }
            const named = { ...cal, ...nameDay(cal, 12, { year: 40, month: 1, date: 3 }) };
            const { year, month, date } = dateOf(named, 12);
            c.eq([year, month, date], [40, 1, 3], `${which}: today is what the DM says it is`);
          }
          c.eq([readWhen(null, 'in 3 days', 5), readWhen(null, 'year 12', 5), readWhen(null, 'long ago', 5), readWhen(null, ' ', 5)],
            [{ day: 8 }, { year: 12 }, { when: 'long ago' }, null], 'when, as people type it');
          c.eq(calendarOf({ calendar: { months: [{ name: 'X', days: 0 }, 'y'], moons: 7 } }), null, 'a damaged one is none');
        },
      },
      {
        id: 'a_prep_sheet_carries_over_what_was_not_used',
        title: 'What was not used is on the next sheet, clues first, and nothing is asked for',
        async run(c) {
          c.feature('world');
          const { STEPS, countLeft, leftOver, newLine, openSheet } = await import('../core/prep.js');
          const camp = { id: 'c' };
          const empty = openSheet([], camp);
          c.eq([STEPS.length, empty.n, empty.lines], [8, 1, []], 'eight steps, all of them empty');
          c.eq(openSheet([], camp).id, empty.id, 'two screens begin the same sheet');
          const lines = [newLine('scenes', 'The ferry sinks'), newLine('clues', 'Found', { used: 'x' }), newLine('clues', ' Vex paid '), newLine('start', ' ')];
          const sheet = { ...empty, createdAt: 'x', lines };
          c.eq(openSheet([sheet], camp), sheet, 'it is the same one until the session is over');
          const next = openSheet([{ ...sheet, over: 'y' }], camp);
          c.eq([next.n, next.id === sheet.id, next.lines.map((l) => [l.text, l.from])], [2, false, [['Vex paid', 1], ['The ferry sinks', 1]]], 'then the next, the clues first');
          c.eq(openSheet([{ ...next, over: 'z' }, { ...sheet, over: 'y' }], camp).lines.map((l) => l.from), [1, 1], 'and it still says where a line is from');
          c.eq(countLeft(next.lines), '1 clue and 1 other line', 'said in words');
          c.eq([countLeft([]), leftOver({ lines: 'damaged' }), leftOver({ n: 1, lines: [null, 4, { id: 'a' }] })], ['', [], []], 'a damaged one is empty');
          c.eq(openSheet([{ ...sheet, campaignId: 'other' }, { _error: 'x', campaignId: 'c' }], camp).n, 1, 'and another campaign has its own');
        },
      },
      {
        id: 'a_recap_is_drafted_by_plain_rules',
        title: 'The draft tells what the lines say, once each, and nothing else',
        async run(c) {
          c.feature('world');
          const { draftOf } = await import('../core/recap.js');
          const ev = (type, payload, characterId = 'kim') => ({ id: `${type}${JSON.stringify(payload)}`, ts: '2026-01-01T10:00:00Z', type, characterId, payload, summary: `${type} said so` });
          const names = new Map([['kim', 'Kim']]);
          const draft = (...party) => draftOf({ party, names });
          c.eq(draft(), '', 'an evening of nothing has no words');
          c.eq(draft(ev('damage', { amount: 9 }), ev('section_filed', { title: 'A page' })), '', 'and a kind it does not know is left out');
          c.eq(draft(ev('npc_met', { name: 'Ilse', where: 'the inn' }), ev('npc_met', { name: 'Ilse', where: 'the inn' })), 'Kim met Ilse in the inn.', 'the same thing is told once');
          c.ok(draft(ev('encounter_end', { outcome: 'lost' }), ev('kill', {}), ev('kill', {})).includes('There was one fight, and it was lost. 2 foes were beaten.'), 'the fights are counted');
          const open = draft(ev('promise_made', { to: 'Ilse', what: 'the ledger' }));
          c.ok(open.startsWith('Kim promised Ilse: the ledger.') && open.includes('**Still open.**'), 'and what is still open is said', open);
          c.ok(draft(...Array.from({ length: 20 }, (_, i) => ev('npc_met', { name: `N${i}` }))).endsWith('And 6 more things.'), 'a long night is cut, and says so');
        },
      },
      {
        id: 'the_next_session_is_one_moment_everywhere',
        title: 'A date in one zone is the same moment in another, and in the calendar file',
        async run(c) {
          c.feature('world');
          const { answersTo, fieldsOf, icsOf, momentOf, nextOf, whenWords } = await import('../core/nextsession.js');
          const next = { id: 'ns-1', at: '2027-01-08T18:00:00.000Z', zone: 'Europe/Amsterdam', hours: 3, place: 'Kim\'s; 2nd floor, left\nbell' };
          const at = Date.parse(next.at);
          const home = whenWords(next, 'Europe/Amsterdam');
          c.ok(/Amsterdam time/.test(home.when) && !home.theirs, 'the DM reads their own time', JSON.stringify(home));
          const away = whenWords(next, 'America/New_York');
          c.ok(/New York time/.test(away.when) && /Amsterdam time/.test(away.theirs), 'and somebody else both', JSON.stringify(away));
          c.eq(whenWords(next, 'Europe/Paris').theirs, '', 'the same clock is not said twice');
          c.ok(whenWords({ ...next, zone: 'Nowhere/None' }, 'UTC').when, 'a zone this device does not know breaks nothing');
          const { date, time } = fieldsOf(next.at);
          c.eq([momentOf(date, time), momentOf('', '19:00'), momentOf(date, '')], [next.at, null, null], 'the two fields and back');
          const camp = { nextSession: next };
          c.eq([nextOf(camp, at + 2 * 3600000)?.id, nextOf(camp, at + 3 * 3600000), nextOf({}), nextOf({ nextSession: { id: 'x', at: 'no' } })], ['ns-1', null, null, null], 'there until it is over');
          const ics = icsOf(next, { name: 'The Drowned Bell'.repeat(8), now: at });
          const rows = ics.split('\r\n');
          c.ok(rows.includes('DTSTART:20270108T180000Z') && rows.includes('DTEND:20270108T210000Z'), 'the file has the moment in UTC');
          c.ok(rows.includes('LOCATION:Kim\'s\\; 2nd floor\\, left\\nbell'), 'with its signs written as the format wants', ics);
          c.ok(rows.every((r) => new TextEncoder().encode(r).length <= 75) && !/[^\r]\n/.test(ics), 'and no line longer than it allows');
          const say = (ts, answer, nextId = 'ns-1') => ({ type: 'session_answer', ts, characterId: 'kim', payload: { nextId, answer, word: '' } });
          c.eq([...answersTo(next, [say('9999', 'yes'), say('1', 'no'), say('3', 'yes', 'ns-0')])], [['kim', { answer: 'no', word: '' }]], 'the last answer in the log to this date counts, whatever its phone took for the time');
        },
      },
      {
        id: 'reminders_are_due_once_and_none_is_missed',
        title: 'What stands on a day is said when the day comes or is passed',
        async run(c) {
          c.feature('world');
          const { dueOf, hear, daysPass, timelineOf } = await import('../core/timeline.js');
          const ev = (id, more) => ({ id, kind: 'event', campaignId: 'c', name: '', parts: [{ text: id }], createdAt: '2026-01-01', ...more });
          const pages = [ev('late', { day: 9 }), ev('soon', { day: 7 }), ev('old', { day: 2 }), ev('loose', { when: 'long ago' }), ev('year', { year: 3 })];
          const camp = { id: 'c', day: 5 };
          const due = () => dueOf(camp, pages).map((p) => p.id);
          c.eq(due(), [], 'nothing old is said when it is first opened');
          const go = (to) => { daysPass(camp, to); camp.day = to; };
          go(10);
          c.eq(due(), ['soon', 'late'], 'five days at once: both, in order');
          hear(camp);
          c.eq(due(), [], 'read is read');
          go(6); go(8);
          c.eq(due(), ['soon'], 'back in time, and that day comes again');
          c.eq(timelineOf({ campaign: camp, pages }).map((x) => [x.id, x.side]),
            [['loose', 'history'], ['year', 'history'], ['old', 'played'], ['soon', 'played'], ['late', 'coming']], 'and all of it in order');
        },
      },
    ],
  },
  {
    id: 'dicefeed',
    title: 'The shared dice feed',
    why: 'Roll events reach every seat at the table. The allowlist at the '
       + 'source is the wall between "Pip rolled a 19" and whatever a screen '
       + 'was trusted to keep quiet - and the rail must read the stream '
       + 'without inventing rows.',
    scenarios: [
      {
        id: 'roll_events_are_typed_and_clean',
        title: 'A roll event carries the die and nothing else',
        async run(c, { events, dicerail }) {
          c.feature('dicefeed', 'events');
          c.ok(!!events.EVENT_TYPES.roll, 'the roll type exists');
          c.ok(!events.EVENT_TYPES.roll.notable,
            'and is not notable - the Chronicle tells the story, not the '
            + 'arithmetic');

          const dirty = { kind: 'check', label: 'Stealth', faces: [14],
            nat: 14, total: 19, advantage: false, disadvantage: false,
            crit: false, fumble: false,
            targetAc: 15, secretNote: 'the lich is the mayor' };
          const clean = dicerail.safeRollPayload(dirty);
          c.ok(!('targetAc' in clean) && !('secretNote' in clean),
            'unexpected keys are dropped at the source');
          c.eq(Object.keys(clean).length, 9,
            'exactly the allow-listed nine survive');

          const seen = [];
          const un = events.subscribe((ev) => seen.push(ev));
          await events.log('roll', clean);
          un();
          c.eq(seen.length, 1, 'the event lands');
          c.eq(seen[0].type, 'roll', 'typed roll');
          c.eq(seen[0].cat, 'combat', 'filed under combat');

          const rows = dicerail.rollRows([
            { id: 'a', type: 'roll', characterId: 'ch1',
              payload: { label: 'Stealth', total: 19 } },
            { id: 'b', type: 'journal', characterId: 'ch1', payload: {} },
            { id: 'x', type: 'roll', characterId: 'zz',
              payload: { label: 'WIS save', total: 7, fumble: true } },
          ], [{ id: 'ch1', name: 'Pip' }]);
          c.eq(rows.length, 2, 'only roll events reach the rail');
          c.eq(rows[0].label, 'WIS save', 'newest first');
          c.eq(rows[0].who, 'Someone', 'an unknown roller stays anonymous');
          c.eq(rows[1].who, 'Pip', 'a known roller is named');
          c.ok(rows[0].fumble && !rows[0].crit, 'the flags ride along');

          // The rail is THIS table's dice, not the log's. Found at a real
          // table: the append-only log outlives a session, so the rail
          // opened showing last session's rolls - and rolls by characters
          // who no longer existed, all reading "Someone".
          const dated = [
            { id: 'old', type: 'roll', ts: '2026-08-09T20:00:00.000Z',
              characterId: 'ghost', payload: { label: 'Last session', total: 3 } },
            { id: 'new', type: 'roll', ts: '2026-08-10T21:00:00.000Z',
              characterId: 'ch1', payload: { label: 'Tonight', total: 17 } },
          ];
          const scoped = dicerail.rollRows(dated, [{ id: 'ch1', name: 'Pip' }],
            20, '2026-08-10T20:00:00.000Z');
          c.eq(scoped.length, 1, 'rolls from before this table opened are gone');
          c.eq(scoped[0].label, 'Tonight', 'and tonight\'s roll stays');
          c.eq(dicerail.rollRows(dated, [], 20, null).length, 2,
            'with no table time given, nothing is filtered');
        },
      },
    ],
  },
  {
    id: 'rollcard',
    title: 'Roll cards',
    why: 'The card is the table\'s shared read of a die. If it marks the '
       + 'wrong face under advantage or forgets a crit, the wrong story gets '
       + 'told out loud. The model is pure, so the marking rules are graded '
       + 'here without a DOM.',
    scenarios: [
      {
        id: 'rollcard_reads_the_dice',
        title: 'Faces, marks, crits and modes survive the trip to a card',
        async run(c, { rollcard }) {
          c.feature('rollcard');
          const adv = rollcard.cardModel({ label: 'X', roll: {
            faces: [14, 7], nat: 14, mod: 5, total: 19, advantage: true } });
          c.eq(adv.faces.length, 2, 'advantage keeps both faces');
          c.ok(adv.faces[0].used && !adv.faces[1].used,
            'and marks the used one');
          c.ok(adv.advantage && !adv.disadvantage, 'the mode is carried');
          const dis = rollcard.cardModel({ label: 'X', roll: {
            faces: [14, 7], nat: 7, mod: 0, total: 7, disadvantage: true } });
          c.ok(!dis.faces[0].used && dis.faces[1].used,
            'disadvantage marks the low face');
          const twin = rollcard.cardModel({ label: 'X', roll: {
            faces: [14, 14], nat: 14, mod: 0, total: 14 } });
          c.eq(twin.faces.filter((f) => f.used).length, 1,
            'equal faces mark exactly one, never both');
          const crit = rollcard.cardModel({ label: 'X', roll: {
            faces: [20], nat: 20, mod: 3, total: 23, isCrit: true } });
          c.ok(crit.crit && !crit.fumble, 'a natural 20 reads as a crit');
          const fum = rollcard.cardModel({ label: 'X', roll: {
            faces: [1], nat: 1, mod: 3, total: 4, isFumble: true } });
          c.ok(fum.fumble && !fum.crit, 'a natural 1 reads as a fumble');
        },
      },
      {
        id: 'rollcard_matches_real_dice',
        title: 'Twenty seeded advantage rolls land intact',
        async run(c, { rollcard }) {
          c.feature('rollcard', 'dice');
          const rng = seededRng(7).stream('card');
          let totalsOk = true;
          let usedOk = true;
          let flagsOk = true;
          const seen = [];
          for (let i = 0; i < 20; i += 1) {
            const r = d20({ mod: 4, advantage: true, rng });
            const m = rollcard.cardModel({ label: 'X', roll: r });
            const used = m.faces.filter((f) => f.used);
            if (!(m.total === r.total && m.faces.length === 2)) totalsOk = false;
            if (!(used.length === 1 && used[0].v === r.nat)) usedOk = false;
            if (m.crit !== r.isCrit || m.fumble !== r.isFumble) flagsOk = false;
            if (!(totalsOk && usedOk && flagsOk) && seen.length < 2) {
              seen.push(JSON.stringify({ r, m }));
            }
          }
          c.ok(totalsOk, 'totals and both faces agree across 20 rolls',
            seen.join(' | ').slice(0, 160));
          c.ok(usedOk, 'the marked face IS the used face, every time');
          c.ok(flagsOk, 'crit and fumble flags agree with the die');
        },
      },
    ],
  },
  {
    id: 'qr',
    title: 'The join QR',
    why: 'A QR that does not scan strands the whole couch at the join gate. '
       + 'The encoder is vendored, but OUR wrapper picks the error level, '
       + 'builds the matrix, and writes the SVG - so the anchors a camera '
       + 'locks onto are checked against the spec, not against a screenshot.',
    scenarios: [
      {
        id: 'qr_anchors_are_to_spec',
        title: 'A join URL becomes a code a camera can lock onto',
        async run(c, { qr }) {
          c.feature('qr', 'table');
          const m = qr.qrMatrix('http://192.168.1.23:7801/?code=ANVIL-4471');
          // Every legal QR is square with size 4v+17 (v = 1..40).
          c.ok(m.length >= 21 && (m.length - 17) % 4 === 0,
            'a legal QR size', String(m.length));
          c.ok(m.every((row) => row.length === m.length), 'and square');
          // The three finder anchors: dark border, light ring, dark core.
          // Function patterns are never masked, so these cells are absolute.
          const finder = (ox, oy) => m[oy][ox] && !m[oy + 1][ox + 1]
            && m[oy + 2][ox + 2] && m[oy + 3][ox + 3];
          c.ok(finder(0, 0), 'finder at top-left');
          c.ok(finder(m.length - 7, 0), 'finder at top-right');
          c.ok(finder(0, m.length - 7), 'finder at bottom-left');
          const timing = [];
          for (let x = 8; x < m.length - 8; x += 1) timing.push(m[6][x]);
          c.ok(timing.every((v, i) => v === (i % 2 === 0)),
            'the timing track alternates between the finders');
        },
      },
      {
        id: 'qr_svg_is_pure_path',
        title: 'Same URL, same pixels - and the URL never enters the markup',
        async run(c, { qr }) {
          c.feature('qr');
          const url = 'http://10.0.0.5:7802/?code=ANVIL-TT77';
          const a = qr.qrSvg(url);
          c.ok(a === qr.qrSvg(url), 'byte-identical across calls');
          c.ok(a !== qr.qrSvg('http://10.0.0.5:7802/?code=ANVIL-TT79'),
            'one different letter draws a different code');
          c.ok(a.startsWith('<svg ') && a.includes('viewBox="0 0 '),
            'an SVG with a viewBox');
          const d = (a.match(/ d="([^"]*)"/) || [])[1] || '';
          c.ok(d.length > 0 && /^[Mhvz0-9 -]+$/.test(d),
            'path data is only moves and lines - nothing to escape, nothing '
            + 'to inject', d.slice(0, 40));
        },
      },
    ],
  },
  {
    id: 'table',
    title: 'Profiles and permissions',
    why: 'A player\'s browser can ask the server for anything. Hiding a button '
       + 'proves nothing, so these tests go over HTTP and check that the '
       + 'SERVER refuses - which is the only place a refusal counts.',
    scenarios: [
      {
        id: 'solo_needs_no_login',
        title: 'With no table open, nothing asks who you are',
        async run(c, { table }) {
          c.feature('table', 'permissions');
          await table.close();
          const status = await table.status();
          c.ok(!status.open, 'no table is open to begin with');

          const wrote = await table.put('characters', 'gym-solo',
            { name: 'Solo', classes: [] }, null);
          c.eq(wrote.status, 200, 'a write with no token succeeds',
            JSON.stringify(wrote.body).slice(0, 120));
          await table.del('characters', 'gym-solo', null);
        },
      },
      {
        id: 'join_flow',
        title: 'A wrong code is refused and a right one admits',
        async run(c, { table }) {
          c.feature('table', 'join');
          const opened = await table.open('Gym DM');
          c.ok(opened.ok && opened.code, 'the DM gets a code', opened.code);
          c.ok(/^ANVIL-[A-Z0-9]{4}$/.test(opened.code || ''),
            'the code is short and readable aloud', opened.code);
          c.ok(!!opened.token, 'and a token of their own');

          const wrong = await table.join('ANVIL-ZZZZ', 'Nobody');
          c.ok(!wrong.ok, 'a wrong code is refused');
          c.ok(!wrong.token, 'and hands out no token');

          // People retype these, so the obvious variants must work.
          for (const variant of [opened.code.toLowerCase(),
            opened.code.replace('-', ' '), opened.code.split('-')[1]]) {
            // eslint-disable-next-line no-await-in-loop
            const r = await table.join(variant, 'Kim');
            c.ok(r.ok, `"${variant}" is accepted`);
          }
          await table.close();
        },
      },
      {
        id: 'join_code_buys_only_a_player_seat',
        title: 'The join code buys a player seat, never the DM\'s',
        async run(c, { table }) {
          c.feature('table', 'join', 'permissions');
          await table.close();
          const dm = await table.open('Gym DM');
          if (!dm.ok) { c.ok(false, 'a table opened to test against'); return; }

          // The code is shouted across a room and printed as a QR, so
          // everybody at the table has it. It must not be worth a DM seat.
          // join() used to hand back a token bound to any profile id that
          // existed, and "p-dm" always exists.
          const grab = await table.joinRaw({
            code: dm.code, name: 'Mallory', profileId: 'p-dm',
          });
          c.ok(grab.ok, 'the join itself still succeeds - a seat is a seat');
          c.eq(grab.profile?.role, 'player',
            'but the seat is a player\'s, whatever profile the body named',
            JSON.stringify(grab.profile));
          c.ok(grab.profile?.id !== 'p-dm',
            'and it is a new profile, not the DM\'s', grab.profile?.id);

          // The role is the whole point, so prove it where it is spent:
          // a DM-only action must refuse this token.
          const forged = await table.forge(false, grab.token);
          c.eq(forged.status, 403,
            'and a DM-only action refuses that token');
          await table.close();
        },
      },
      {
        id: 'a_claimed_character_is_not_up_for_grabs',
        title: 'One character has one player',
        async run(c, { table }) {
          c.feature('table', 'claim', 'permissions');
          await table.close();
          const dm = await table.open('Gym DM');
          await table.put('characters', 'gym-claimed',
            { name: 'Alice the Brave', classes: [] }, dm.token);
          const alice = await table.join(dm.code, 'Alice');
          const bob = await table.join(dm.code, 'Bob');

          const mine = await table.claim('gym-claimed', alice.token);
          c.ok(mine.ok, 'the first player claims an unclaimed character');

          // Claiming used to be unconditional, so a second player could
          // take a sheet somebody was already playing - and then write it.
          const theirs = await table.claim('gym-claimed', bob.token);
          c.ok(!theirs.ok,
            'a second player cannot claim it', JSON.stringify(theirs.body));
          const wrote = await table.put('characters', 'gym-claimed',
            { name: 'Bob Was Here', classes: [] }, bob.token);
          c.eq(wrote.status, 403,
            'and cannot write the sheet they failed to claim');
          const after = await table.get('characters', 'gym-claimed', dm.token);
          c.eq(after.name, 'Alice the Brave',
            'the character on disk is untouched');

          // The DM handing a character to another player is a real thing
          // that happens mid-campaign, and stays possible.
          const handed = await table.claimRaw(
            { characterId: 'gym-claimed', profileId: bob.profile.id }, dm.token);
          c.ok(handed.ok, 'the DM can still hand a character over');

          await table.del('characters', 'gym-claimed', dm.token);
          await table.close();
        },
      },
      {
        id: 'samples_is_the_dms_own_folder',
        title: 'The folder beside the project still opens for the DM',
        async run(c, { table }) {
          c.feature('table', 'samples');
          // This route reaches OUTSIDE the project - it lists and serves
          // every .html sitting next to it - and it had no local gate, so
          // under --lan any phone could read the DM's drafts off disk.
          //
          // The refusal itself is UNREACHABLE from here: _is_local() reads
          // the socket's peer address, and a same-origin browser is always
          // loopback. Same shape as the join-code visibility rule - the
          // negative is proven by curl from a non-local address, and what
          // the gym pins is that the gate did not break the DM's own use.
          const list = await table.samples();
          c.eq(list.status, 200,
            'the DM\'s own machine still gets the listing');
          c.ok(Array.isArray(list.body?.files),
            'and it is still a list of files', typeof list.body?.files);
        },
      },
      {
        id: 'colour_is_a_seat_choice',
        title: 'A seat recolours itself - and only itself',
        async run(c, { table }) {
          c.feature('table', 'colour');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          c.ok(kim.ok, 'a player joined');
          if (!kim.ok) { await table.close(); return; }

          const mine = await table.put('profiles', kim.profile.id,
            { ...kim.profile, colour: '#2f5d50' }, kim.token);
          c.eq(mine.status, 200, 'recolouring your own seat is allowed');
          let st = await table.status(kim.token);
          c.eq((st.body.profiles || []).find((p) => p.id === kim.profile.id)
            ?.colour, '#2f5d50',
          'and the colour reaches what every seat is told');

          const dmProfile = (st.body.profiles || [])
            .find((p) => p.role === 'dm');
          const theirs = await table.put('profiles', dmProfile.id,
            { ...dmProfile, colour: '#000000' }, kim.token);
          c.eq(theirs.status, 403, 'recolouring somebody else is refused');

          // A payload is not a stylesheet: a non-colour string is dropped
          // by the write-through, whatever the kind file accepted.
          await table.put('profiles', kim.profile.id,
            { ...kim.profile, colour: 'javascript:alert(1)' }, kim.token);
          st = await table.status(kim.token);
          c.eq((st.body.profiles || []).find((p) => p.id === kim.profile.id)
            ?.colour, '#2f5d50',
          'a non-colour string never reaches the table record');
          await table.close();
        },
      },
      {
        id: 'code_rides_one_trusted_field',
        title: 'The join code lives in exactly one serve-layer field',
        async run(c, { table }) {
          c.feature('table', 'join', 'security');
          await table.close();
          const closed = await table.status();
          c.ok(!('code' in closed.body),
            'a closed table has no code field at all',
            JSON.stringify(closed.body).slice(0, 120));

          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          c.ok(kim.ok, 'a player joined');
          if (!kim.ok) { await table.close(); return; }

          // The gym runs on loopback - the trusted seat - so every request
          // from here legitimately receives the top-level code, and the
          // off-loopback refusal is out of reach: _is_local() reads the
          // socket peer address, which a same-origin fetch cannot fake.
          // What IS provable from here: the code must live ONLY in that one
          // field the serve layer attaches. status() itself never embeds
          // it, so stripping the top-level key must erase every trace.
          const dmView = await table.status(dm.token);
          c.eq(dmView.body.code, dm.code, 'the DM seat is shown the code');
          const kimView = await table.status(kim.token);
          c.eq((kimView.body.me || {}).role, 'player',
            'and the player view really carried a player token');
          const rest = JSON.stringify({ ...kimView.body, code: undefined });
          c.ok(!rest.includes(dm.code),
            'outside that field the payload never carries the code',
            rest.slice(0, 160));
          await table.close();
        },
      },
      {
        id: 'server_refuses_the_wrong_writer',
        title: 'A player cannot write another player\'s character',
        async run(c, { table }) {
          c.feature('table', 'permissions', 'security');
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          c.ok(kim.ok, 'the player joined');
          if (!kim.ok) return;

          // Kim makes and claims her own.
          await table.put('characters', 'gym-kim',
            { name: 'Kim', ownerId: kim.profile.id, classes: [] }, kim.token);
          await table.claim('gym-kim', kim.token);
          // The DM makes one owned by somebody else.
          await table.put('characters', 'gym-theirs',
            { name: 'Theirs', ownerId: 'p-someone', classes: [] }, dm.token);

          const own = await table.put('characters', 'gym-kim',
            { name: 'Kim v2' }, kim.token);
          c.eq(own.status, 200, 'a player may write their own character');

          // The vulnerability this test was written for: an earlier version
          // read ownerId out of the REQUEST, so omitting it made any record
          // look unclaimed and a player could overwrite anybody.
          const stripped = await table.put('characters', 'gym-theirs',
            { name: 'Hijacked' }, kim.token);
          c.eq(stripped.status, 403,
            'omitting ownerId does not make another character writable');

          const spoofed = await table.put('characters', 'gym-theirs',
            { name: 'Hijacked', ownerId: kim.profile.id }, kim.token);
          c.eq(spoofed.status, 403,
            'nor does claiming ownership in the request body');

          const deleted = await table.del('characters', 'gym-theirs', kim.token);
          c.eq(deleted.status, 403, 'nor can a player delete it');

          // And prove it on disk, not just in the status code.
          const after = await table.get('characters', 'gym-theirs', dm.token);
          c.eq(after?.name, 'Theirs', 'the record is untouched');

          await table.del('characters', 'gym-kim', dm.token);
          await table.del('characters', 'gym-theirs', dm.token);
          await table.close();
        },
      },
      {
        id: 'shared_content_is_dm_only',
        title: 'Players cannot change the shared world',
        async run(c, { table }) {
          c.feature('table', 'permissions');
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          for (const kind of ['homebrew', 'custom-monsters', 'custom-items',
            'custom-spells', 'npcs', 'shops', 'campaigns', 'encounters',
            'maps']) {
            // eslint-disable-next-line no-await-in-loop
            const r = await table.put(kind, 'gym-shared', { name: 'Mine' }, kim.token);
            c.eq(r.status, 403, `a player cannot write ${kind}`);
            // eslint-disable-next-line no-await-in-loop
            const d = await table.put(kind, 'gym-shared', { name: 'DM' }, dm.token);
            c.eq(d.status, 200, `but the DM can`);
            // eslint-disable-next-line no-await-in-loop
            await table.del(kind, 'gym-shared', dm.token);
          }
          await table.close();
        },
      },
      {
        id: 'no_token_no_write',
        title: 'With a table open, an unjoined browser cannot write',
        async run(c, { table }) {
          c.feature('table', 'permissions', 'security');
          const dm = await table.open('Gym DM');
          const anon = await table.put('characters', 'gym-anon',
            { name: 'Anon' }, null);
          c.eq(anon.status, 401, 'no token is refused');
          c.ok(/join code/i.test(anon.body?.error || ''),
            'and told how to get in', anon.body?.error);

          // A revoked token is as good as none.
          const kim = await table.join(dm.code, 'Kim');
          await table.leave(kim.token);
          const revoked = await table.put('characters', 'gym-anon',
            { name: 'Anon' }, kim.token);
          c.eq(revoked.status, 401, 'a revoked token stops working');

          await table.close();
          const afterClose = await table.put('characters', 'gym-anon',
            { name: 'Solo again' }, null);
          c.eq(afterClose.status, 200,
            'closing the table returns the app to solo, with no login');
          await table.del('characters', 'gym-anon', null);
        },
      },
      {
        id: 'token_key_agrees',
        title: 'The storage layer and the session agree on the token key',
        async run(c, { session, dbTokenKey }) {
          c.feature('table');
          // db.js reads the token and session.js writes it.
          c.eq(dbTokenKey, 'toonanvil.token',
            'the storage adapter reads the agreed key');
          const before = localStorage.getItem('toonanvil.token');
          try {
            localStorage.setItem('toonanvil.token', 'gym-probe');
            c.eq(session.token(), 'gym-probe',
              'and the session module reads the same one');
          } finally {
            if (before === null) localStorage.removeItem('toonanvil.token');
            else localStorage.setItem('toonanvil.token', before);
          }
        },
      },
      {
        id: 'forge_gates_creation',
        title: 'Creation is a forge act',
        async run(c, { table }) {
          c.feature('table', 'forge', 'permissions');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          const status = await table.status();
          c.ok(status.forgeOpen === true,
            'a fresh table opens with the forge open - session zero');

          const made = await table.put('characters', 'gym-forge-a',
            { id: 'gym-forge-a', name: 'A', classes: [] }, kim.token);
          c.eq(made.status, 200, 'a player creates while the forge is open');

          const closed = await table.forge(false, dm.token);
          c.ok(closed.ok && closed.forgeOpen === false, 'the DM closes the forge');
          const refused = await table.put('characters', 'gym-forge-b',
            { id: 'gym-forge-b', name: 'B' }, kim.token);
          c.eq(refused.status, 403, 'creation is refused once it is closed');
          c.ok(/forge/i.test(refused.body.error || ''),
            'and the reason names the forge', refused.body.error);

          const sneaky = await table.forge(true, kim.token);
          c.eq(sneaky.status, 403, 'a player cannot reopen it themselves');
          const anon = await table.forge(true, undefined);
          c.eq(anon.status, 401, 'nor can a browser with no token');

          const dmStill = await table.put('characters', 'gym-forge-c',
            { id: 'gym-forge-c', name: 'C' }, dm.token);
          c.eq(dmStill.status, 200, 'the DM builds whenever they like');

          for (const id of ['gym-forge-a', 'gym-forge-c']) {
            // eslint-disable-next-line no-await-in-loop
            await table.del('characters', id, dm.token);
          }
          await table.close();
        },
      },
      {
        id: 'identity_frozen_play_state_writable',
        title: 'Identity is set at the forge; play never needs permission',
        async run(c, { table }) {
          c.feature('table', 'forge', 'permissions');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          const base = {
            id: 'gym-frozen', name: 'Kim', species: 'human',
            abilities: { str: 14, dex: 12 },
            classes: [{ class: 'fighter', subclass: null, level: 3 }],
            hp: { max: 28, current: 28 }, inventory: [], conditions: [],
          };
          await table.put('characters', 'gym-frozen', base, kim.token);
          await table.claim('gym-frozen', kim.token);
          await table.forge(false, dm.token);

          const respec = await table.put('characters', 'gym-frozen',
            { ...base, species: 'elf' }, kim.token);
          c.eq(respec.status, 403, 'changing species is refused');
          c.ok(/The species can only change/.test(respec.body.error || ''),
            'and the refusal names the field', respec.body.error);

          const cheat = await table.put('characters', 'gym-frozen',
            { ...base, abilities: { str: 20, dex: 12 } }, kim.token);
          c.eq(cheat.status, 403, 'so is quietly raising an ability score');

          const play = await table.put('characters', 'gym-frozen',
            { ...base, hp: { max: 28, current: 9 },
              conditions: ['Poisoned'], inventory: [{ id: 'rope', qty: 1 }] },
            kim.token);
          c.eq(play.status, 200,
            'damage, conditions and inventory pass without asking anybody');

          const onDisk = await table.get('characters', 'gym-frozen', kim.token);
          c.eq(onDisk?.hp?.current, 9, 'and the play state actually landed');
          c.eq(onDisk?.species, 'human', 'while the identity never moved');

          await table.del('characters', 'gym-frozen', dm.token);
          await table.close();
        },
      },
      {
        id: 'a_blank_feat_can_be_filled_at_the_table',
        title: 'With the forge closed, an open feat may be chosen once',
        why: 'Build leaves the nav the moment a granted level is reached, so '
           + 'a feat that could only be picked before then would be lost.',
        async run(c, { table }) {
          c.feature('table', 'feats', 'permissions');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }
          const at = (choices) => ({ id: 'gym-feat', name: 'Kim', background: 'criminal',
            classes: [{ class: 'fighter', subclass: null, level: 4 }], choices });
          await table.put('characters', 'gym-feat', at({}), kim.token);
          await table.claim('gym-feat', kim.token);
          await table.forge(false, dm.token);
          const put = async (choices) => (await table.put('characters', 'gym-feat',
            at(choices), kim.token)).status;
          const feat = { 'feat:fighter:4': 'grappler' };
          c.eq(await put(feat), 200, 'the level 4 feat is filled in');
          c.eq(await put({ ...feat, 'feat:fighter:4:increase': 'str+1',
            'background:increase': 'dex+2,con+1' }), 200, 'then what it asks, and the background');
          c.eq(await put({ 'feat:fighter:4': 'alert', 'feat:fighter:4:increase': 'str+1',
            'background:increase': 'dex+2,con+1' }), 403, 'but not changed afterwards');
          await table.del('characters', 'gym-feat', dm.token);
          await table.close();
        },
      },
      {
        id: 'level_up_refused_granted_consumed',
        title: 'Levelling needs the grant, and the grant is spent by arriving',
        async run(c, { table }) {
          c.feature('table', 'grants', 'permissions');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          const at = (lvl, extra = {}) => ({
            id: 'gym-lvl', name: 'Kim',
            classes: [{ class: 'fighter', subclass: null, level: lvl }],
            feats: [], ...extra,
          });
          await table.put('characters', 'gym-lvl', at(3), kim.token);
          await table.claim('gym-lvl', kim.token);
          await table.forge(false, dm.token);

          const refused = await table.put('characters', 'gym-lvl', at(4), kim.token);
          c.eq(refused.status, 403, 'level 4 is refused without a grant');
          c.ok(/grant/i.test(refused.body.error || ''),
            'and the reason says to ask the DM', refused.body.error);

          const granted = await table.grant({ characterId: 'gym-lvl' }, dm.token);
          c.ok(granted.ok && granted.granted['gym-lvl'] === 4,
            'the default grant is one level up', JSON.stringify(granted.granted));

          const mine = await table.status(kim.token);
          c.eq(mine.grants?.['gym-lvl'], 4, 'the player can see their own grant');

          // A real level-up touches identity: a feat at 4. Allowed under the
          // grant - that is what the grant is FOR.
          const up = await table.put('characters', 'gym-lvl',
            at(4, { feats: ['ability-score-improvement'] }), kim.token);
          c.eq(up.status, 200, 'the level-up passes, feat and all');

          const after = await table.status(dm.token);
          c.ok(!('gym-lvl' in (after.grants || {})),
            'arriving at the granted level consumes the grant');

          const again = await table.put('characters', 'gym-lvl', at(5), kim.token);
          c.eq(again.status, 403, 'so level 5 is refused until the next one');

          await table.del('characters', 'gym-lvl', dm.token);
          await table.close();
        },
      },
      {
        id: 'party_grant_and_revoke',
        title: 'One button levels the party; revoke takes one back',
        async run(c, { table }) {
          c.feature('table', 'grants');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          const ren = await table.join(dm.code, 'Ren');
          if (!kim.ok || !ren.ok) { c.ok(false, 'both players joined'); return; }

          const mk = (id, lvl) => ({
            id, name: id, classes: [{ class: 'rogue', subclass: null, level: lvl }],
          });
          await table.put('characters', 'gym-p1', mk('gym-p1', 3), kim.token);
          await table.claim('gym-p1', kim.token);
          await table.put('characters', 'gym-p2', mk('gym-p2', 5), ren.token);
          await table.claim('gym-p2', ren.token);
          await table.forge(false, dm.token);

          const out = await table.grant({ characterId: 'party' }, dm.token);
          c.eq(out.granted['gym-p1'], 4, 'the level-3 character may reach 4');
          c.eq(out.granted['gym-p2'], 6, 'the level-5 character may reach 6');

          // Grants are scoped like everything else at the table: you see your
          // own, the DM sees all, and nobody reads a neighbour's.
          const kimView = await table.status(kim.token);
          c.eq(kimView.grants?.['gym-p1'], 4, 'Kim sees her own grant');
          c.ok(!('gym-p2' in (kimView.grants || {})),
            'and not Ren\'s', JSON.stringify(kimView.grants));

          const rev = await table.grant(
            { characterId: 'gym-p1', revoke: true }, dm.token);
          c.ok(rev.revoked.includes('gym-p1'), 'one grant revoked');
          const st = await table.status(dm.token);
          c.ok(!('gym-p1' in st.grants), 'it is gone');
          c.eq(st.grants['gym-p2'], 6, 'the other survives');

          const denied = await table.grant({ characterId: 'gym-p2' }, kim.token);
          c.eq(denied.status, 403, 'players cannot grant');

          await table.del('characters', 'gym-p1', dm.token);
          await table.del('characters', 'gym-p2', dm.token);
          await table.close();
        },
      },
      {
        id: 'forge_open_full_rebuild',
        title: 'While the forge is open, a player rebuilds and retires freely',
        async run(c, { table }) {
          c.feature('table', 'forge');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          await table.put('characters', 'gym-rebuild',
            { id: 'gym-rebuild', name: 'Draft', species: 'human',
              classes: [{ class: 'wizard', subclass: null, level: 1 }] }, kim.token);
          await table.claim('gym-rebuild', kim.token);

          const rebuilt = await table.put('characters', 'gym-rebuild',
            { id: 'gym-rebuild', name: 'Final', species: 'elf',
              classes: [{ class: 'sorcerer', subclass: null, level: 3 }] }, kim.token);
          c.eq(rebuilt.status, 200,
            'name, species, class AND level all change in one forge-open write');

          await table.forge(false, dm.token);
          const del1 = await table.del('characters', 'gym-rebuild', kim.token);
          c.eq(del1.status, 403,
            'retiring is refused when closed - delete-and-recreate is not a '
            + 'way around the level gate');
          await table.forge(true, dm.token);
          const del2 = await table.del('characters', 'gym-rebuild', kim.token);
          c.eq(del2.status, 200, 'and allowed at the forge');

          await table.close();
        },
      },
      {
        id: 'solo_gate_absent',
        title: 'With no table, none of this exists',
        async run(c, { table }) {
          c.feature('table', 'forge', 'grants');
          await table.close();
          // The regression pin for "solo play untouched": a tokenless browser
          // levels a character from 3 to 9 in one write and nobody asks.
          await table.put('characters', 'gym-solo-lvl',
            { id: 'gym-solo-lvl', classes: [{ class: 'wizard', level: 3 }] }, null);
          const up = await table.put('characters', 'gym-solo-lvl',
            { id: 'gym-solo-lvl', species: 'elf',
              classes: [{ class: 'wizard', level: 9 }] }, null);
          c.eq(up.status, 200, 'solo levelling needs nobody\'s permission');
          const gone = await table.del('characters', 'gym-solo-lvl', null);
          c.eq(gone.status, 200, 'and solo delete works too');
        },
      },
    ],
  },

  /* ---------------- the campaign ------------------------------------ */
  {
    id: 'campaign',
    title: 'The world the Deck drives',
    why: 'Weather is a pure function so every screen derives the same sky; '
       + 'the campaign record carries the one real secret (agendas), so the '
       + 'server must strip it. Both claims are only worth anything tested.',
    scenarios: [
      {
        id: 'weather_deterministic',
        title: 'The same day in the same place has the same sky, forever',
        run(c, { campaign, tables }) {
          c.feature('weather', 'campaign');
          const region = { id: 'reg-t', terrain: 'forest' };
          const args = { seed: 1234, day: 14, region };
          const a = campaign.weatherFor(tables, args);
          const b = campaign.weatherFor(tables, args);
          c.eq(JSON.stringify(a), JSON.stringify(b),
            'two computations agree exactly');
          c.ok(a.summary.length > 0, 'and say something readable', a.summary);

          // No hidden state: computing day 19 must not change day 14.
          campaign.weatherFor(tables, { seed: 1234, day: 19, region });
          const again = campaign.weatherFor(tables, args);
          c.eq(JSON.stringify(again), JSON.stringify(a),
            'computing another day does not disturb this one');

          // Days differ somewhere across a span, or the sky is a painting.
          const skies = new Set();
          for (let d = 1; d <= 30; d += 1) {
            skies.add(campaign.weatherFor(tables,
              { seed: 1234, day: d, region }).summary);
          }
          c.ok(skies.size > 3, 'thirty days hold more than three skies',
            `${skies.size} distinct`);

          const desert = campaign.weatherFor(tables,
            { seed: 1234, day: 14, region: { id: 'reg-d', terrain: 'desert' } });
          c.ok(desert.terrain === 'desert', 'terrain flows through');
        },
      },
      {
        id: 'weather_label_mixes',
        title: 'Two regions with one terrain do not share a sky',
        run(c, { campaign, tables }) {
          c.feature('weather');
          // Regression pin on a bug this project actually shipped once: the
          // rng LABEL does not mix into the sequence, so anything built on
          // seededRng(seed, label) gives every region identical draws. The
          // weather engine must use .stream(), which hashes seed and name.
          const a = [];
          const b = [];
          for (let d = 1; d <= 30; d += 1) {
            a.push(campaign.weatherFor(tables,
              { seed: 77, day: d, region: { id: 'reg-a', terrain: 'coast' } }).summary);
            b.push(campaign.weatherFor(tables,
              { seed: 77, day: d, region: { id: 'reg-b', terrain: 'coast' } }).summary);
          }
          c.ok(a.join('|') !== b.join('|'),
            'thirty days in two coastal regions diverge somewhere');
          // And days must differ within one region too - a stream that
          // ignored the day would freeze the sky.
          c.ok(new Set(a).size > 1, 'the sky moves from day to day');
        },
      },
      {
        id: 'campaign_secrets_stay_on_the_server',
        title: 'A player is not sent the agendas, on either route',
        async run(c, { table }) {
          c.feature('campaign', 'permissions', 'security');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          const record = {
            id: 'gym-camp', name: 'Gym Campaign', active: true, day: 3,
            seed: 999, currentRegionId: 'reg-1',
            regions: [{ id: 'reg-1', name: 'The Vale', terrain: 'forest',
              priceMod: 1.5, note: '' }],
            factions: [
              { id: 'f-pub', name: 'The Wardens', standing: 2,
                agenda: 'SECRET: reclaim the shrine', public: true },
              { id: 'f-hid', name: 'The Veiled Hand', standing: -3,
                agenda: 'SECRET: replace the mayor', public: false },
            ],
            lore: [{ title: 'The drowned district', text: 'DM prep' }],
          };
          const put = await table.put('campaigns', 'gym-camp', record, dm.token);
          c.eq(put.status, 200, 'the DM writes the campaign');
          const refused = await table.put('campaigns', 'gym-camp',
            { ...record, day: 99 }, kim.token);
          c.eq(refused.status, 403, 'a player cannot');

          const mine = await table.get('campaigns', 'gym-camp', kim.token);
          c.ok(!JSON.stringify(mine).includes('SECRET'),
            'no agenda text reaches the player');
          c.eq(mine.factions?.length, 1, 'non-public factions are absent entirely');
          c.eq(mine.factions?.[0]?.agenda, undefined,
            'and the public one arrives without its agenda');
          c.ok(!('lore' in mine), 'lore is DM prep and stays home');
          c.eq(mine.seed, 999,
            'the seed survives - players compute the same sky from it');
          c.eq(mine.day, 3, 'so does the day');
          c.eq(mine.regions?.length, 1, 'and the regions');

          // The route that was missed once: the LIST hands back the same files.
          const listed = await fetch('/api/campaigns', {
            headers: { 'X-Toon-Token': kim.token } }).then((r) => r.json());
          const fromList = listed.find((x) => x.id === 'gym-camp');
          c.ok(fromList && !JSON.stringify(fromList).includes('SECRET'),
            'the list route redacts identically');

          const asDm = await table.get('campaigns', 'gym-camp', dm.token);
          c.eq(asDm.factions?.[1]?.agenda, 'SECRET: replace the mayor',
            'while the DM keeps every word');

          await table.del('campaigns', 'gym-camp', dm.token);
          await table.close();
        },
      },
      {
        id: 'timbres_stay_on_the_server',
        title: 'A saved voice is DM prep: the players never receive it',
        why: 'A timbre says which monster sounds like what - mild, but it is '
           + 'the DM\'s, and it rides the campaign record, which is read-open '
           + 'to seated players. The redactor must strip it exactly as it '
           + 'strips prepared encounters, on the single route AND the list.',
        async run(c, { table }) {
          c.feature('campaign', 'speak', 'security');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          const record = {
            id: 'gym-voice-camp', name: 'Gym Voice', active: true, day: 1, seed: 7,
            regions: [], factions: [], lore: [],
            timbres: {
              'monster:goblin-warrior': { pitch: 6, grain: 0.03, gain: 1 },
              'custom:the whisperer': { pitch: -4, reverb: 0.8, gain: 0.9 },
            },
          };
          const put = await table.put('campaigns', 'gym-voice-camp', record, dm.token);
          c.eq(put.status, 200, 'the DM writes the campaign with voices');

          const mine = await table.get('campaigns', 'gym-voice-camp', kim.token);
          c.ok(!('timbres' in mine), 'the player receives no voices at all',
            JSON.stringify(Object.keys(mine)));
          c.ok(!JSON.stringify(mine).includes('whisperer'),
            'not even a name of one');

          const listed = await fetch('/api/campaigns', {
            headers: { 'X-Toon-Token': kim.token } }).then((r) => r.json());
          const fromList = listed.find((x) => x.id === 'gym-voice-camp');
          c.ok(fromList && !('timbres' in fromList), 'the list route strips them too');

          const asDm = await table.get('campaigns', 'gym-voice-camp', dm.token);
          c.eq(Object.keys(asDm.timbres || {}).length, 2, 'while the DM keeps both');

          await table.del('campaigns', 'gym-voice-camp', dm.token);
          await table.close();
        },
      },
      {
        id: 'shelf_http',
        title: 'A dropped book is detected, filed, idempotent, and removable',
        async run(c, { table, shelf }) {
          c.feature('shelf', 'detector', 'library', 'permissions');
          await table.close();
          const bytes = shelf.fixtureBytes();
          const name = shelf.fixtureName;
          // A crashed earlier run may have left the fixture shelved (perhaps
          // refiled). The hash is just sha256 of the bytes - compute it and
          // sweep first, so this scenario owns its whole lifecycle.
          const digest = [...new Uint8Array(
            await crypto.subtle.digest('SHA-256', bytes))]
            .map((b) => b.toString(16).padStart(2, '0')).join('').slice(0, 16);
          await shelf.remove(digest);

          const up = await shelf.upload(name, bytes);
          c.eq(up.status, 200, 'the upload lands');
          c.eq(up.category, 'settings', 'the detector reads it as a setting');
          c.ok((up.confidence ?? 0) >= 0.4, 'with real confidence');
          c.ok((up.evidence || []).length >= 1, 'and says why');
          c.ok(!up.error, 'the split succeeded');
          c.eq(up.hash, digest, 'keyed by the content hash');
          // The book keeps ITS name. The upload stages bytes under a
          // hash-prefixed temp name, and that prefix leaked into the shelf
          // once - title, slug and all. Substring checks let it slip; an
          // exact match cannot.
          c.eq(up.name, name, 'the book keeps its own name');
          c.eq(up.slug, 'Gym-Fixture-Gazetteer', 'and a clean slug');

          const again = await shelf.upload(name, bytes);
          c.eq(again.alreadyKnown, true,
            're-dropping the same bytes is a no-op');

          const listed = await shelf.list();
          c.ok((listed.categories?.settings || [])
            .some((r) => r.hash === digest),
          'the shelf lists it under settings');

          const secs = await shelf.sections(up.slug);
          c.ok((secs.sections || []).length >= 2,
            'sections arrive for the Deck');
          c.ok((secs.sections || []).every(
            (s, i, a) => !i || a[i - 1].page <= s.page),
          'in reading order');

          const moved = await shelf.refile(digest, 'adventures');
          c.eq(moved.status, 200, 'refiled by hand');
          const listed2 = await shelf.list();
          c.ok((listed2.categories?.adventures || [])
            .some((r) => r.hash === digest),
          'and the listing follows the move');

          // Auth posture: the moment a table exists, filing is the DM's.
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          const refused = await shelf.refile(digest, 'settings', kim.token);
          c.eq(refused.status, 403, 'a player cannot refile');
          const asDm2 = await shelf.refile(digest, 'settings', dm.token);
          c.eq(asDm2.status, 200, 'the DM can');
          await table.close();

          const gone = await shelf.remove(digest);
          c.eq(gone.status, 200, 'an uploaded book can be removed');
          const listed3 = await shelf.list();
          c.ok(!Object.values(listed3.categories || {}).flat()
            .some((r) => r.hash === digest),
          'and it is gone from every category');
        },
      },
      {
        id: 'price_choke_pure',
        title: 'One arithmetic for every price the Market shows or takes',
        run(c, { campaign }) {
          c.feature('campaign', 'economy', 'market');
          const { unitPrice, sellBack } = campaign;
          c.eq(unitPrice(100, 0, 1), 100, 'base price untouched at x1');
          c.eq(unitPrice(100, 0, 2), 200, 'a x2 region doubles it');
          c.eq(unitPrice(100, 20, 0.5), 40,
            'region and haggling compose (100 x 0.5 x 0.8)');
          c.eq(unitPrice(1, 50, 0.5), 1, 'the floor is one copper, never zero');
          c.eq(unitPrice(100, 0, 9), 200,
            'the dial clamps at x2 - no thousand-fold famine');
          c.eq(unitPrice(100, 0, 0.01), 50, 'and at x0.5 the other way');
          c.eq(sellBack(100, 1), 50, 'sell-back is half, as the SRD prices it');
          c.eq(sellBack(100, 2), 100, 'a rich region pays more for your goods');
          c.eq(sellBack(100, 0.5), 25, 'a poor one pays less - the dial cuts both ways');
          c.eq(sellBack(0, 2), 0, 'nothing is never worth something');
        },
      },
      {
        id: 'a_price_reads_like_a_price',
        title: 'A price is round, in gold, and what the book says the thing is worth',
        why: 'A forgery kit was "13 GP, 5 SP, 6 CP", plate armour "150 PP", and a '
           + 'hamlet with too little to sell put a Ring of Three Wishes on the cart.',
        async run(c, { sources }) {
          c.feature('shop', 'economy', 'market');
          const { tidy, asPrice, unitPrice } = await import('../modes/shop/pricing.js');
          const stock = await import('../modes/shop/stock.js');
          c.eq([7, 99, 1356, 8833, 74212, 580123].map(tidy), [7, 99, 1400, 8800, 74000, 580000],
            'coppers under a gold piece, silvers under ten, then two figures');
          const book = [...sources.equipment.weapons, ...sources.equipment.armor,
            ...sources.equipment.gear.map((g) => g.bundle || g)].map((x) => x.costCp).filter((n) => n > 0);
          c.eq(book.filter((n) => tidy(n) !== n), [], 'and no price in the book is changed by it');
          c.eq([asPrice(150000), asPrice(1356), asPrice(5), asPrice(0)],
            ['1,500 GP', '13 GP, 5 SP, 6 CP', '5 CP', '0 CP'], 'gold is the largest coin on a price list');
          c.eq(unitPrice(1500, 10, 1.5), 2000, 'a price that was dialled and haggled is still round');
          c.eq(stock.RARITY_CP, { common: 10000, uncommon: 40000, rare: 400000, 'very rare': 4000000, legendary: 20000000 },
            'SRD 5.2.1: 100, 400, 4,000, 40,000 and 200,000 GP');
          c.eq([stock.magicPrice({ kind: 'Potion', rarity: 'Rare' }), stock.magicPrice({ kind: 'Ring', rarity: 'Rare' }),
            stock.magicPrice({ kind: 'Weapon', qualifier: 'Any Ammunition', rarity: 'Uncommon' }),
            stock.magicPrice({ kind: 'Ring', rarity: 'Artifact' }), stock.magicPrice({ kind: 'Ring', rarity: 'Rare', costCp: 7 })],
          [200000, 400000, 20000, null, 7], 'what is used up is worth half, an artifact is not for sale, a set price wins');
          c.eq(['Cantrip', 'Level 1', 'Level 3', 'Level 9'].map((l) => stock.magicPrice({ name: `Spell Scroll (${l})`, kind: 'Scroll', rarity: 'Rare' }) / 100),
            [30, 50, 300, 100000], 'a scroll is no half-price consumable: it costs twice its scribing, by its level');

          const catalog = await stock.loadCatalog();
          let n = 0;
          const random = () => { n += 1; const x = Math.sin(n * 12.9898) * 43758.5453; return x - Math.floor(x); };
          const worst = (type, size) => {
            const all = [];
            for (let i = 0; i < 25; i += 1) all.push(...stock.makeShop(catalog, type, size, { random }).stock);
            return all;
          };
          const hamlet = worst('arcane', 'hamlet');
          c.ok(hamlet.length > 0 && hamlet.every((i) => stock.rarityOf(i) === 'common'),
            'a hamlet sells common magic and nothing rarer', [...new Set(hamlet.map((i) => i.rarity))].join(', '));
          c.ok(worst('arcane', 'town').every((i) => ['common', 'uncommon', 'rare'].includes(stock.rarityOf(i))),
            'a town stops at rare');
          const city = worst('arcane', 'city');
          const share = (r) => city.filter((i) => stock.rarityOf(i) === r).length / city.length;
          c.ok(share('legendary') < share('rare') && share('legendary') > 0,
            'a city has a legend now and then, and far more that is rare', `${share('legendary').toFixed(2)} against ${share('rare').toFixed(2)}`);
          c.ok(worst('smith', 'village').every((i) => i.priceCp === tidy(i.priceCp) && i.costCp <= 25000),
            'a village smith asks round prices for what a village can afford');
        },
      },
      {
        id: 'the_dm_sets_the_counter',
        title: 'How a shop regards the party and how far haggling goes are the DM\'s to set',
        why: 'Haggling had no end but 20% off, tried as often as a player liked, and '
           + 'nothing a party did made a shop like it more or less.',
        async run(c) {
          c.feature('shop', 'economy', 'reputation', 'haggle');
          const { repute, unitPrice, haggleRules, haggled, HAGGLE } = await import('../modes/shop/pricing.js');
          const stock = await import('../modes/shop/stock.js');
          c.eq([-10, -6, -5, -2, -1, 0, 1, 2, 5, 6, 10, 99, null].map((v) => repute(v).id),
            ['hostile', 'hostile', 'unfriendly', 'unfriendly', 'neutral', 'neutral', 'neutral', 'friendly', 'friendly',
              'revered', 'revered', 'revered', 'neutral'], 'five steps on the scale a faction has');
          c.eq([-3, 0, 3, 8].map((v) => unitPrice(10000, 0, 1, v)), [11000, 10000, 9500, 9000],
            'unfriendly pays a tenth more, a friend a twentieth less, the revered a tenth less');
          c.eq(unitPrice(10000, 10, 2, 8), 16000, 'region, haggling and regard compose (100 GP x 2 x 0.9 x 0.9, round)');
          c.ok(!repute(-8).sells && !repute(-3).haggles && repute(-3).sells && repute(3).reserve && !repute(0).reserve,
            'the hostile do not sell, the unfriendly do not haggle, and friends see under the counter');

          c.eq(haggleRules({}), HAGGLE, 'a shop from before the limits has the usual ones');
          c.eq(haggleRules({ haggle: { on: false, tries: 99, most: -4, dc: 44 } }), { on: false, tries: 10, most: 0, dc: 30 },
            'and a limit is kept within its bounds');
          c.eq([haggleRules({}).dc, haggleRules({ haggle: { dc: 1 } }).dc], [15, 5], 'the number to beat is 15 until the DM says another, and never under 5');
          c.eq([haggled(0, true, 20, 20), haggled(15, true, 20, 20), haggled(5, true, 20, 10), haggled(0, false, 3, 20), haggled(-15, false, 3, 20)],
            [9, 20, 10, -5, -15], 'a win never passes what the DM allows, a loss never fifteen dearer');

          const item = (key, priceCp, more = {}) => ({ key, name: key, kind: 'gear', qty: 2, priceCp, ...more });
          const shop = { id: 's', stock: [item('rope', 100), item('gem', 90000, { reserve: true })], haggle: { tries: 2, most: 10 } };
          const at = (attitude, day, who = 'h1') => ({ type: 'haggle', characterId: who, payload: { shopId: 's', attitude, day } });
          const log = [at(5, 1), at(20, 1), at(-5, 2, 'h2')];
          c.eq(stock.standing(shop, log, 'h1', 1), { left: { rope: 2, gem: 2 }, attitude: 10, tried: 2, triesLeft: 0 },
            'two tries today are two, and what was won under a looser rule stands no higher than the rule now');
          c.eq(stock.standing(shop, log, 'h1', 2).triesLeft, 2, 'a new day is a new start, with the price already won');
          c.eq(stock.standing(shop, log, 'h2', 2).triesLeft, 1, 'and each hero has their own tries');
          const old = [1, 2, 3, 4].map(() => ({ type: 'haggle', characterId: 'h1', payload: { shopId: 's', attitude: 5 } }));
          c.eq([stock.standing(shop, old, 'h1', 7).triesLeft, stock.standing(shop, old, 'h1', 7).attitude, stock.standing(shop, old, 'h1', null).triesLeft],
            [2, 5, 0], 'haggling from before days were stamped keeps its price and uses up no try today; with no days at all it is one long day');
          const shut = { ...shop, haggle: { on: false, most: 20 } };
          c.eq([stock.standing(shut, log, 'h1', 1).attitude, stock.standing(shut, log, 'h2', 2).attitude], [0, 0],
            'where the DM has ended haggling, the price asked is the price, for the one who had won and the one who had lost');
          c.eq([stock.onShelf(shop).map((i) => i.key), stock.onShelf({ ...shop, standing: 2 }).map((i) => i.key)],
            [['rope'], ['rope', 'gem']], 'what is kept back is shown to friends only');

          const catalog = await stock.loadCatalog();
          const made = stock.makeShop(catalog, 'smith', 'town');
          const kept = made.stock.filter((i) => i.reserve);
          c.ok(kept.length >= 1 && kept.length <= made.stock.length / 5
            && Math.min(...kept.map((i) => i.priceCp)) >= Math.max(...made.stock.filter((i) => !i.reserve).map((i) => i.priceCp)),
          'a stocked shop keeps its dearest few back', `${kept.length} of ${made.stock.length}`);
          c.eq([made.standing, made.factionId, made.haggle], [0, null, HAGGLE], 'and opens neutral, following nobody, with the usual limits');
        },
      },
      {
        id: 'a_made_up_haggle_wins_no_more_than_a_real_one',
        title: 'A haggle line in the Story is held to the rule at both ends, and a stock key says nothing',
        why: 'The Story is what screens wrote. A line saying 99% off stood at the most the DM allows, '
           + 'but one saying 9,999% dearer stood as written, and a key began with its place on the shelf, '
           + 'so a gap in the numbers said how much was under the counter.',
        async run(c) {
          c.feature('shop', 'economy', 'haggle');
          const { unitPrice, HAGGLE_LOWEST } = await import('../modes/shop/pricing.js');
          const stock = await import('../modes/shop/stock.js');
          const shop = { id: 's', stock: [{ key: 'rope', name: 'Rope', kind: 'gear', qty: 2, priceCp: 100 }], haggle: { tries: 3, most: 10 } };
          const at = (attitude) => [{ type: 'haggle', characterId: 'h1', payload: { shopId: 's', attitude, day: 1 } }];
          const stands = (attitude, s = shop) => stock.standing(s, at(attitude), 'h1', 1).attitude;
          c.eq(HAGGLE_LOWEST, -15, 'a loss never leaves anybody more than fifteen dearer');
          c.eq([99, 11, 10, 3, 0, -5, -15, -16, -9999].map((a) => stands(a)), [10, 10, 10, 3, 0, -5, -15, -15, -15],
            'what a line says is held between fifteen dearer and the most the DM allows');
          c.eq(['99', '-9999', 'cheap', null, undefined, NaN, Infinity, -Infinity, {}].map((a) => stands(a)),
            [10, -15, 0, 0, 0, 0, 10, -15, 0], 'and a line that says no number says nothing');
          c.eq([stands(-9999, { ...shop, haggle: { most: 0 } }), stands(-9999, { ...shop, haggle: { on: false } })], [-15, 0],
            'a keeper who does not come down can still bristle; one who does not haggle asks the price');
          c.eq(unitPrice(20, stands(-9999)), 23, 'so the worst a made-up line does to another hero is what three lost tries would');

          const catalog = await stock.loadCatalog();
          const made = stock.makeShop(catalog, 'general', 'city');
          const keys = made.stock.map((i) => i.key);
          c.eq(new Set(keys).size, keys.length, 'every thing on a new shelf has a key of its own');
          c.ok(keys.every((k) => /^[a-z0-9]{8}-./.test(k)), 'which begins with eight letters of chance', keys[0]);
          c.ok(!keys.some((k, n) => k.startsWith(`${n}-`)), 'and not with its place on the shelf');
          const again = stock.makeShop(catalog, 'general', 'city', { random: () => 0.5 });
          const twin = stock.makeShop(catalog, 'general', 'city', { random: () => 0.5 });
          c.eq([again.stock.map((i) => i.name), again.stock.filter((i) => twin.stock.some((t) => t.key === i.key)).length],
            [twin.stock.map((i) => i.name), 0], 'two shops with the same goods share no key');
          const old = { id: 'o', stock: [{ key: '0-rope', name: 'Rope', qty: 3 }, { key: '2-torch', name: 'Torch', qty: 1 }] };
          c.eq(stock.standing(old, [{ type: 'purchase', payload: { shopId: 'o', stockKey: '0-rope' } }]).left, { '0-rope': 2, '2-torch': 1 },
            'a shop kept before this is still counted down by its old keys');
        },
      },
      {
        id: 'a_thing_says_what_it_is',
        title: 'Anything in a pack or on a shelf can say what it is and what it does',
        why: 'A pack was a list of names. "What does my cloak do?" meant opening a book.',
        async run(c, { sources, magicItems }) {
          c.feature('shop', 'inventory', 'items');
          const { describeItem, hasWords } = await import('../modes/shop/describe.js');
          const stock = await import('../modes/shop/stock.js');
          const books = { equipment: sources.equipment, items: magicItems };
          const catalog = await stock.loadCatalog();
          const of = (name) => describeItem(stock.carry(catalog.find((i) => i.name === name)), books);
          const sword = of('Longsword');
          c.ok(sword.facts.some((f) => /1d8 Slashing/.test(f)) && sword.facts.some((f) => /Versatile/.test(f))
            && sword.facts.some((f) => /^Mastery: Sap/.test(f)), 'a weapon says its dice, its properties and its mastery', sword.facts.join(' | '));
          const plate = of('Plate Armor');
          c.ok(plate.facts.some((f) => /Armor Class 18/.test(f)) && plate.facts.includes('Disadvantage on Stealth')
            && plate.facts.some((f) => /Str 15/.test(f)), 'armour says its class, and what it asks of you', plate.facts.join(' | '));
          c.ok(/replace one of your attacks/.test(of('Acid').text), 'gear says the rule the book gives it');
          c.ok(/Typically kept in a Quiver/.test(of('Arrows (20)').text), 'and a bundle the rule of one of what is in it');
          const cloak = of('Cloak of Protection');
          c.ok(/bonus to Armor Class and saving throws/i.test(cloak.text) && cloak.facts.some((f) => /Needs attunement/.test(f))
            && cloak.facts.some((f) => /Uncommon/.test(f)), 'a magic item says its rarity, that it needs attunement, and what it does');
          const made = describeItem({ id: 'x', name: 'Flame Tongue (Longsword)', kind: 'weapon', base: 'Longsword', magic: 'Flame Tongue',
            damage: '1d8 Slashing', rarity: 'Rare', attunement: true, magical: true }, books);
          c.ok(/Fire damage/.test(made.text) && made.facts.some((f) => /1d8 Slashing/.test(f)), 'one made on a weapon says both halves');
          const own = describeItem({ name: 'A silver key', note: 'Opens the vault under the mill.' }, books);
          c.eq([own.text, own.note, hasWords(own)], ['', 'Opens the vault under the mill.', true], 'what no book knows keeps the words its holder wrote');
          c.eq(hasWords(describeItem({ name: 'A silver key' }, books)), false, 'and with none, nothing is made up');
          c.eq(stock.carry({ name: 'Gym Lamp', kind: 'magic', custom: true, text: 'It glows.' }).text, 'It glows.',
            'a DM\'s own item takes its words with it');
          c.ok(stock.carry(catalog.find((i) => i.name === 'Acid')).text === undefined, 'a thing from the book does not: the book is on every phone');
        },
      },
      {
        id: 'map_pins_stay_hidden',
        title: 'An unrevealed pin never reaches a player, on either route',
        async run(c, { table }) {
          c.feature('campaign', 'map', 'security');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          const record = {
            id: 'gym-map', name: 'Gym Map',
            image: 'data:image/gif;base64,R0lGODlhAQABAAAAACw=',
            w: 1, h: 1,
            pins: [
              { id: 'p-shown', x: 0.2, y: 0.2, kind: 'location',
                label: 'The Winch House', note: 'smugglers below',
                revealed: true },
              { id: 'p-hidden', x: 0.8, y: 0.8, kind: 'quest',
                label: 'HIDDEN: The Vault', note: 'the real hoard',
                revealed: false },
            ],
          };
          const put = await table.put('maps', 'gym-map', record, dm.token);
          c.eq(put.status, 200, 'the DM writes the map');

          const mine = await table.get('maps', 'gym-map', kim.token);
          c.eq(mine.pins?.length, 1, 'the player receives only revealed pins');
          c.eq(mine.pins?.[0]?.label, 'The Winch House', 'the right one');
          c.eq(mine.pins?.[0]?.note, undefined,
            'and even a revealed pin keeps its DM note at home');
          c.ok(!JSON.stringify(mine).includes('HIDDEN'),
            'no trace of the hidden pin in the payload');

          const listed = await fetch('/api/maps', {
            headers: { 'X-Toon-Token': kim.token } }).then((r) => r.json());
          const fromList = listed.find((x) => x.id === 'gym-map');
          c.ok(fromList && !JSON.stringify(fromList).includes('HIDDEN'),
            'the list route redacts identically');

          const asDm = await table.get('maps', 'gym-map', dm.token);
          c.eq(asDm.pins?.length, 2, 'the DM keeps every pin');

          await table.del('maps', 'gym-map', dm.token);
          await table.close();
        },
      },
      {
        id: 'npc_write_best_effort',
        title: "A player's beat lands as an event even when the record is refused",
        async run(c, { table }) {
          c.feature('campaign', 'permissions', 'rp');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          const rec = await table.put('npcs', 'gym-npc-probe',
            { id: 'gym-npc-probe', name: 'Ilse' }, kim.token);
          c.eq(rec.status, 403,
            'the npcs record is the DM\'s ledger - players are refused');

          const beat = (token) => fetch('/api/events', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', ...(token ? { 'X-Toon-Token': token } : {}) },
            body: JSON.stringify([{ id: `gym-npc-ev-${Date.now()}`,
              type: 'npc_met', cat: 'rp',
              summary: 'Toon Anvil self-test: met Ilse (gym probe)' }]),
          });
          c.ok((await beat(kim.token)).ok, 'while the npc_met EVENT always lands - the beat is theirs');
          c.eq((await beat(null)).status, 401, 'and a device with no seat has no beat to tell');

          await table.close();
        },
      },
      {
        id: 'forecast_pure',
        title: 'Seven days ahead is seven calls, and each day is its own',
        run(c, { campaign, tables }) {
          c.feature('campaign', 'weather', 'forecast');
          const { forecastFor, weatherFor } = campaign;
          const region = { id: 'reg-t', terrain: 'forest' };
          const args = { seed: 1234, day: 14, region };
          const week = forecastFor(tables, args, 7);
          c.eq(week.length, 7, 'seven skies come back');
          let eachDay = true;
          let matches = true;
          for (let i = 0; i < week.length; i += 1) {
            if (week[i]?.day !== 14 + i) eachDay = false;
            const solo = weatherFor(tables, { ...args, day: 14 + i });
            if (JSON.stringify(week[i]) !== JSON.stringify(solo)) matches = false;
          }
          c.ok(eachDay, 'each entry is stamped with its own day');
          c.ok(matches,
            'and each equals weatherFor of that day - one function, one truth');
          c.eq(JSON.stringify(forecastFor(tables, args, 7)),
            JSON.stringify(week), 'twice over, identical - deterministic');
        },
      },
      {
        id: 'purchase_stamp_pure',
        title: 'A purchase knows what day it was',
        run(c, { campaign }) {
          c.feature('campaign', 'economy', 'events');
          const { stampDay } = campaign;
          const p = { item: 'rope', priceCp: 100 };
          const stamped = stampDay(p, { day: 7 });
          c.eq(stamped.day, 7, 'the campaign day lands on the payload');
          c.eq(stamped.item, 'rope', 'the rest of the payload survives');
          c.ok(!('day' in p), 'the original is not mutated');
          c.ok(!('day' in stampDay(p, null)),
            'and with no campaign there is no day to claim');
        },
      },
      {
        id: 'lore_gets_ids',
        title: 'Lore kept without ids gets them, and a filed text is kept whole',
        async run(c) {
          c.feature('campaign', 'worldbook');
          const { keepText, MOST_KEPT } = await import('../modes/dm/book-data.js');
          const { withIds, loreOf } = await import('../core/pages.js');
          const old = [{ title: 'A', text: 'one', source: 'ingest' }, { title: 'A', text: 'one', source: 'ingest' },
            'a stray line', { id: 'kept', title: 'B', text: 'two', more: 1 }];
          const first = withIds(old);
          c.eq(JSON.stringify(withIds(old)), JSON.stringify(first), 'two screens call an entry by the same id');
          c.eq(JSON.stringify(withIds(first)), JSON.stringify(first), 'and an id once given stays');
          c.eq(new Set(first.map((e) => e.id)).size, 4, 'two entries alike are still two');
          c.ok(!old[0].id && first[2] === 'a stray line' && first[3].more === 1, 'nothing is lost or changed in place');
          c.eq(loreOf({ lore: old }).length, 3, 'only entries are listed');
          c.eq(loreOf(null).length + loreOf({}).length, 0, 'and none is no lore');
          const whole = 'x'.repeat(MOST_KEPT);
          c.ok(keepText(whole).text === whole && !keepText(whole).cut, 'a text at the limit is whole');
          const long = keepText('word '.repeat(MOST_KEPT));
          c.ok(long.cut && long.text.length <= MOST_KEPT && long.text.endsWith('word'), 'a longer one is cut between words, and says so');
          const { fromMarkdown } = await import('../homebrew/adapters.js');
          c.eq(fromMarkdown('# The Keep\n\nA tower.\n\n# The Mill\n\nA mill.').features.map((f) => f.text.slice(0, 7)).join('|'),
            'A tower|A mill.', 'a section starts after its heading, not with the end of it');
        },
      },
      {
        id: 'ties_stand_still',
        title: 'Who knows whom: the same world is the same picture, and one more person moves few',
        async run(c) {
          c.feature('campaign', 'worldbook');
          const { NAME_WIDE, hasTies, mostKnown, near, place, readWorld } = await import('../core/ties.js');
          const tie = (to, more = {}) => ({ id: `t-${to}`, to: { kind: 'people', id: to }, words: 'owes', way: 'out', feeling: 0, shown: true, ...more });
          const people = Array.from({ length: 40 }, (_, i) => ({ id: `npc-${i}`, name: `Person ${i}`, campaignId: 'c', shown: true,
            ties: i ? [tie(`npc-${i < 20 ? 0 : i - 20}`)] : [] }));
          const campaign = { id: 'c', name: 'C', factions: [] };
          const drawn = (list, most = 24) => {
            const world = readWorld({ campaign, people: list });
            return place(near(world, 'people/npc-0', { steps: 2, most }).steps);
          };
          const flat = (at) => JSON.stringify([...at].sort(([a], [b]) => (a < b ? -1 : 1)));
          const first = drawn(people);
          c.eq(first.size, 25, 'as many as fit and no more');
          c.eq(flat(drawn([...people].reverse())), flat(first), 'the order they are read in changes nothing');
          const at = [...drawn(people, 48).values()];
          const meet = at.some((p, i) => at.some((q, j) => i < j && Math.abs(p.x - q.x) < NAME_WIDE && Math.abs(p.y - q.y) < 40));
          c.ok(!meet, 'and no two names meet');
          let moved = 0;
          for (let n = 0; n < 40; n += 1) {
            const few = people.slice(0, 13);
            const [was, now] = [drawn(few), drawn([...few, { ...people[13], id: `npc-new-${n}` }])];
            moved += [...was].filter(([k, p]) => p.x !== now.get(k).x || p.y !== now.get(k).y).length;
          }
          c.ok(moved / 40 < 4, `one more moves ${moved / 40} of 13 on average`);

          const world = readWorld({ campaign, people });
          c.eq(mostKnown(world), 'people/npc-0', 'the one with the most ties is in the middle');
          c.eq(near(world, 'people/npc-0', { most: 10 }).left, 29, 'and it says how many were left out');
          const odd = readWorld({ campaign, people: [{ ...people[0], ties: [null, 'x', { to: null }, { to: { kind: 'pages', id: 'p' } }, tie('npc-0'), tie('gone'),
            tie('npc-1', { feeling: 99, words: 7 })] }, { ...people[1], ties: 'x' }] });
          c.eq(odd.ties.map((t) => `${t.words} ${t.feeling}`).join('|'), 'knows 2', 'what cannot be read is left out, and nobody knows themselves');
          const hidden = [{ ...people[0], ties: [tie('npc-1', { shown: false }), tie('npc-2')] }, { ...people[1], ties: [] }, { ...people[2], shown: false, ties: [] }];
          c.ok(hasTies(readWorld({ campaign, people: hidden })) && !hasTies(readWorld({ campaign, people: hidden, players: true })), 'players get a shown tie between two they see');
        },
      },
      {
        id: 'lore_becomes_pages',
        title: 'Lore becomes pages once, whatever stops it, and an older copy doubles nothing',
        async run(c, { db }) {
          c.feature('campaign', 'worldbook', 'storage');
          const { loreOf, moveLore, addPage, changePart, partsOf } = await import('../core/pages.js');
          const id = 'gym-lore-camp';
          const lore = [{ title: 'The Weir', text: 'It was built twice.', source: 'ingest' },
            { title: 'Twin', text: 'Same' }, { title: 'Twin', text: 'Same' }, 'a stray line', { title: 'Bare', text: '' }];
          const old = () => ({ id, name: 'Old', day: 3, lore: structuredClone(lore) });
          const mine = async () => (await db.list('pages')).filter((p) => p.campaignId === id);
          const names = async () => (await mine()).map((p) => p.name).sort().join();
          for (const p of await mine()) await db.del('pages', p.id);

          await db.put('campaigns', old());
          const [one, two] = await Promise.all([moveLore(await db.get('campaigns', id)), moveLore(old())]);
          c.eq(await names(), 'Bare,The Weir,Twin,Twin', 'two screens at once make each page once');
          c.eq([loreOf(one).length, loreOf(two).length, (await db.get('campaigns', id)).lore.join()], [0, 0, 'a stray line'],
            'and the campaign has only what nobody can read as lore');
          const weir = (await mine()).find((p) => p.name === 'The Weir');
          c.eq([weir.kind, weir.shown, weir.source, partsOf(weir).map((p) => [p.text, p.who])],
            ['lore', false, 'ingest', [['It was built twice.', 'dm']]], 'a page is hidden and its text the DM\'s');
          c.ok(!/weir/i.test(weir.id), 'its id does not carry its name');

          await changePart(weir, partsOf(weir)[0].id, { text: 'It was built three times.' });
          await db.put('campaigns', old());
          await moveLore(await db.get('campaigns', id));
          c.eq(await names(), 'Bare,The Weir,Twin,Twin', 'an older campaign put back doubles nothing');
          c.eq(partsOf(await db.get('pages', weir.id)).map((p) => p.text), ['It was built three times.'],
            'and does not undo what was written since');

          const wrote = old();
          wrote.lore[0] = { ...wrote.lore[0], id: loreOf(old())[0].id, text: 'Written in the older app.' };
          await db.put('campaigns', wrote);
          await moveLore(wrote);
          c.eq(partsOf(await db.get('pages', weir.id)).map((p) => [p.text, p.who]),
            [['It was built three times.', 'dm'], ['Written in the older app.', 'dm']], 'words it did not hold are added to the same page');

          const a = await addPage({ campaignId: id, kind: 'quest', name: 'Find the bell' });
          c.ok(a.shown === false && a.id.startsWith('pg-') && !/bell/.test(a.id), 'a new page is hidden, under an id that says nothing');
          for (const p of await mine()) await db.del('pages', p.id);
          await db.del('campaigns', id);
        },
      },
      {
        id: 'the_world_leaves_as_notes_and_comes_back',
        title: 'Every page, part, reader and link is the same after going out as Markdown and in again',
        run: async (c) => {
          c.feature('campaign', 'worldbook');
          const { worldToFiles, readNote, planNotes, yaml, fileName } = await import('../core/markdown.js');
          const { makeZip, readZip } = await import('../core/zip.js');
          const campaign = { id: 'c', name: 'Coast', regions: [], factions: [{ id: 'f', name: 'Hand', agenda: 'Find [Vex](people/v1)', public: true }] };
          const people = [{ id: 'v1', campaignId: 'c', name: 'Vex', notes: ['one', 'two'], shown: true }, { id: 'v2', campaignId: 'c', name: 'vex', notes: [] }];
          const pages = [{ id: 'p1', campaignId: 'c', kind: 'lore', name: 'A/B', shown: true, later: { any: [1, 'x'] },
            parts: [{ id: 'a', who: 'party', text: 'By [Vex](people/v1), not [him](people/v2).\n\n[[x]]\n' }, { id: 'b', who: ['kim'], text: '###### mine ^part-1' }] }];
          const { files } = worldToFiles({ campaign, people, pages });
          c.eq(files.map((f) => f.path), ['About this copy.md', 'People/Vex.md', 'People/vex (2).md', 'Lore/A B.md', 'Factions/Hand.md'], 'a file each, and no two of one name');
          const back = await readZip(makeZip(files));
          c.eq(back.length, files.length, 'the zip gives back what was put in');
          const notes = [];
          for (const f of back) notes.push(readNote(f.path, new TextDecoder().decode(await f.read(1e6))));
          const empty = { campaign: { id: 'c', regions: [], factions: [] }, people: [], pages: [] };
          const asked = planNotes(notes, empty, { readers: true }).rows;
          const got = asked.find((r) => r.id === 'p1').rec;
          const { campaignId, ...sent } = pages[0];
          c.eq(got, sent, 'the page is the same to the letter, a field nobody knows included');
          const quiet = planNotes(notes, empty).rows.map((r) => r.rec);
          c.ok(quiet.every((r) => !r.shown && !r.public && (r.parts || []).every((p) => p.who === 'dm')), 'unasked, nobody but the DM reads any of it');
          c.eq(planNotes(notes, { campaign, people, pages }, { readers: true }).rows.map((r) => r.state).join(), 'same,same,same,same', 'and a second time there is nothing to do');
          const own = planNotes([readNote('NPCs/Ilse.md', '---\r\naliases: [Il]\r\n---\r\nKnows [[Tide]] and [[None]].'), readNote('Tide.md', 'By [[Il]]')], empty);
          c.eq(own.rows.map((r) => r.kind), ['people', 'lore'], 'a folder says what a note is');
          c.eq(own.rows[1].rec.parts[0].text, `By [Ilse](people/${own.rows[0].id})`, 'another name leads to the same entry');
          c.eq(own.lost.map((l) => l.name), ['None'], 'and what leads nowhere is listed');
          c.eq(yaml('a: [1'), undefined, 'what is not YAML is not guessed at');
          c.eq(fileName('con: x?'), 'con x', 'a name Windows would refuse is changed');
        },
      },
      {
        id: 'a_link_keeps_its_name',
        title: 'A link in a text is read by the name its target has now, and no name can break one',
        run: async (c) => {
          c.feature('campaign', 'worldbook');
          const { LINK, linkTo, md, linked, plainLinks, refs } = await import('../core/store.js');
          const was = { ...refs };
          try {
            const text = `Ask ${linkTo('people', 'npc-a_b_c', 'Old Vex')} at **dawn**.`;
            c.eq(text, 'Ask [Old Vex](people/npc-a_b_c) at **dawn**.', 'the form is a Markdown link');
            Object.assign(refs, { seat: () => 'dm', known: () => 'Lord Vex' });
            c.eq(plainLinks(text), 'Ask Lord Vex at **dawn**.', 'a renamed target has its new name');
            c.ok(/data-link="people\/npc-a_b_c">Lord Vex<\/button> at <strong>dawn/.test(md(text)), 'an id with underscores is not made slanted');
            refs.known = () => null;
            c.eq(linked(text).join('|'), 'Ask |Old Vex| at **dawn**.', 'one that is gone keeps the written name, as words');
            refs.seat = () => 'alone';
            c.eq(plainLinks(text), 'Ask ... at **dawn**.', 'on the player side a name not known is not said');
            for (const name of ['a](people/x)[b', '[[z]]', 'one\n\ntwo', '']) {
              const link = linkTo('pages', 'pg-1', name);
              c.eq([...link.matchAll(LINK)].map((m) => m[0]).join('|'), link, `one whole link, for the name ${JSON.stringify(name)}`);
            }
            c.eq(md('<b>[x](people/y)</b>'), '<p>&lt;b&gt;...&lt;/b&gt;</p>', 'and the rest of the text is still escaped');
          } finally { Object.assign(refs, was); }
        },
      },
      {
        id: 'a_secret_is_told',
        title: 'A part is told to one hero, then to all, taken back, and hidden again',
        async run(c, { db }) {
          c.feature('worldbook', 'events', 'storage');
          const { changePart, isShownPage, partsOf } = await import('../core/pages.js');
          const { comesAlong, hideAgain, openTo, tell } = await import('../core/reveal.js');
          const stamp = `gym-tell-${Date.now()}`;
          const fresh = () => db.get('pages', stamp);
          const lines = async () => (await db.queryEvents({ campaignId: stamp })).filter((e) => e.type === 'note_shown');
          const part = (p, id) => partsOf(p).find((x) => x.id === id);
          await db.put('pages', { id: stamp, campaignId: stamp, kind: 'lore', name: 'Bell', shown: false,
            parts: [{ id: 'a', text: 'Hollow', who: 'dm', tonight: true }, { id: 'b', text: 'Old', who: 'party' }, { id: 'c', text: 'Mine', who: 'dm' }] });
          try {
            const was = JSON.stringify([(await fresh()).shown, (await fresh()).parts]);
            const along = comesAlong(await fresh(), ['a'], ['ann']);
            c.eq([along.name, along.parts.map((p) => p.id)], [true, ['b']], 'what else opens is known before');
            const one = await tell(await fresh(), ['a'], ['ann'], { names: { ann: 'Ann' } });
            c.eq([one.told, one.page.shown, part(one.page, 'a').who, part(one.page, 'c').who], [['ann'], ['ann'], ['ann'], 'dm'], 'one hero has the page and the part, and no more');
            c.eq((await lines()).map((e) => [e.for, e.characterId, e.payload.what]), [[['ann'], null, ['a']]], 'one line, for her');
            await tell(await fresh(), ['a'], ['ann'], { names: { ann: 'Ann' } });
            c.eq((await lines()).length, 1, 'told twice is one line');
            await one.undo(await fresh());
            const back = await fresh();
            c.eq(JSON.stringify([back.shown, back.parts]), was, 'undo puts it back as it was, pin and all');
            const first = await tell(await fresh(), ['a'], ['ann'], { names: { ann: 'Ann' } });
            await tell(await fresh(), ['a'], ['bo'], { names: { bo: 'Bo' } });
            c.eq(openTo(await fresh(), part(await fresh(), 'a')), ['ann', 'bo'], 'the next hero is added');
            let refused = '';
            try { await first.undo(await fresh()); } catch (e) { refused = e.message; }
            c.ok(/Another screen/.test(refused) && openTo(await fresh(), part(await fresh(), 'a')).length === 2, 'an undo that comes too late changes nothing, and says so');
            const all = await tell(await fresh(), ['a'], 'party');
            c.eq([all.told, all.page.shown, part(all.page, 'a').tonight], ['party', true, false], 'everybody, and off the list');
            await changePart(await fresh(), 'b', { who: 'dm' });
            await hideAgain(await fresh(), 'a');
            c.eq([part(await fresh(), 'a').who, isShownPage(await fresh())], ['dm', true], 'hidden again, and the page stays');
          } finally { await db.del('pages', stamp); }
        },
      },
      {
        id: 'handout_and_its_readers',
        title: 'A handout goes to whom it is shown to, and a suggestion is in nobody\'s story',
        async run(c, { db }) {
          c.feature('worldbook', 'storage');
          const { addPage, partsOf } = await import('../core/pages.js');
          const { asReader } = await import('../core/quests.js');
          const { asKind, hideAgain, tell } = await import('../core/reveal.js');
          const now = { now: true };
          const { readable } = await import('../core/db.js');
          const texts = (p) => p && partsOf(p).map((x) => x.text).join();
          let p = await addPage({ campaignId: 'gym-hand', kind: 'handout', name: 'Letter', picture: 'data:image/png;base64,AA==',
            pictureWho: 'party', parts: [{ id: 'a', text: 'A', who: 'party' }, { id: 'b', text: 'B', who: 'dm' }] });
          c.eq(asReader(p, 'kim'), null, 'hidden is not there');
          ({ page: p } = await tell(p, ['b'], ['kim'], now));
          c.eq(asKind(p, 'lore'), { kind: 'lore' }, 'as another kind it is still there for that hero alone');
          c.eq([asReader(p, 'bo'), texts(asReader(p, 'kim')), asReader(p, 'kim').picture], [null, 'B', undefined],
            'shown to one hero: what was ticked, and nothing that was only marked for the party');
          ({ page: p } = await tell(p, ['picture', 'b'], ['bo'], now));
          c.eq([texts(asReader(p, 'kim')), texts(asReader(p, 'bo')), Boolean(asReader(p, 'bo').picture), asReader(p, 'kim').given],
            ['B', 'B', true, undefined], 'shown to another as well: the first keeps it');
          p = await hideAgain(p, 'page');
          c.eq([asReader(p, 'kim'), asReader(p, 'bo'), p.given], [null, null, null], 'and taken back from both');
          c.eq(asKind({ ...p, shown: true }, 'lore'), { kind: 'lore', shown: ['bo', 'kim'] }, 'a letter to two, open to all, does not put its name on every phone as a lore page');
          await db.del('pages', p.id);

          const lines = [{ id: '1', ts: 'T', type: 'journal', payload: {} }, { id: '2', ts: 'T', type: 'suggestion', payload: {} }];
          const ids = (r) => r.events.map((e) => e.id).join();
          c.eq([ids(readable(lines)), ids(readable(lines, null, ['suggestion'])), ids(readable(lines, '*'))], ['1', '1,2', '1,2'],
            'a suggestion is there for who asks for it, and for a backup');
        },
      },
      {
        id: 'find_puts_the_best_first',
        title: 'Find puts a name before a text, forgives a slip, and loses nothing to a capital or an accent',
        run: async (c) => {
          c.feature('campaign', 'worldbook');
          const { makeFinder, near, fold, around } = await import('../ui/find-index.js');
          const f = makeFinder(['people', 'pages', 'events']);
          const put = (group, ...list) => f.set(group, list.map(([name, text = '', small = false], i) => ({ group, id: `${group}${i}`, name, text, small })),
            { sentences: group === 'events' });
          put('people', ['Old Barnaby'], ['Barnaby'], ['Sim\u00f3n Vex', 'Keeps the bell'], ['Tobarna']);
          put('pages', ['The Bell', 'Cast by Barnaby'], ['Tides', 'Barnacles']);
          put('events', ['Rolled for Barnaby', '', true], ['Met Barnaby']);
          const names = (q, more) => f.search(q, more).groups.flatMap((g) => g.hits.map((e) => e.name));
          c.eq(names('barna').join('|'), 'Barnaby|Old Barnaby|Tobarna|Met Barnaby|Rolled for Barnaby|The Bell|Tides',
            'starts, a later word, the middle of one, then texts');
          c.eq(names('SIMON vex').join(), 'Sim\u00f3n Vex', 'capitals and accents do not matter');
          c.eq(names('vex bell').join(), 'Sim\u00f3n Vex', 'words may be some in the name and some in the text');
          c.eq(names('branaby').join('|'), 'Old Barnaby|Barnaby', 'two letters swapped are forgiven, in names only');
          c.eq(names('bra').length + names('zzzz').length + names('  ').length, 0, 'three letters are too few to guess from');
          c.ok(near('gobln', 'goblin', 1) && near('golbin', 'goblin', 1) && !near('gob', 'goblin', 1), 'one slip is one letter');
          c.eq(fold('\u2019\u00c9'), "'e", 'one kind of apostrophe');
          c.eq(around('One two three four', 'THREE', 6).join('|'), '...two |three| four', 'the words around a hit start with a whole one');
          put('people', ...Array.from({ length: 30 }, (_, i) => [`Guard ${i}`]));
          put('pages', ['Guard duty']);
          const cut = f.search('guard');
          c.eq([cut.total, cut.groups[0].total, cut.groups[0].hits.length], [31, 30, 5], 'a long group is cut and counted whole');
          c.eq(f.search('guard', { all: 'people' }).groups[0].hits.length, 30, 'and shown whole when asked');
        },
      },
    ],
  },

  /* ---------------- character generation ----------------------------- */
  {
    id: 'chargen',
    title: 'Character creation',
    why: 'A new character began with nothing and AC 10, and the ability '
       + 'methods advised without enforcing - both from the README\'s own '
       + 'list. The parsers read the SRD\'s sentences, so a grammar drift '
       + 'must fail loudly, not grant nothing.',
    scenarios: [
      {
        id: 'point_buy_spend',
        title: 'Point buy prices every score, and names what it cannot price',
        run(c, { rules }) {
          c.feature('chargen', 'abilities');
          const flat = { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 10 };
          c.eq(rules.pointBuySpend(flat).spent, 12, 'all tens spend 12');
          const maxed = { str: 15, dex: 15, con: 15, int: 8, wis: 8, cha: 8 };
          const m = rules.pointBuySpend(maxed);
          c.eq(m.spent, 27, 'three fifteens and three eights spend exactly 27');
          c.ok(!m.over, 'and that is not over budget');
          const cheat = rules.pointBuySpend({ ...flat, str: 18 });
          c.same(cheat.outOfRange, ['str'],
            'an 18 is named out of range - the old sum priced it at ZERO');
          c.eq(cheat.spent, 10, 'and its cost is excluded, not invented');
          const over = rules.pointBuySpend({ str: 15, dex: 15, con: 15,
            int: 9, wis: 8, cha: 8 });
          c.ok(over.over, '28 points is over the 27 budget');
        },
      },
      {
        id: 'array_assignment',
        title: 'The standard array is a multiset - each value assignable once',
        run(c, { rules }) {
          c.feature('chargen', 'abilities');
          const good = rules.arrayAssignment(
            { str: 15, dex: 14, con: 13, int: 12, wis: 10, cha: 8 });
          c.ok(good.complete && good.valid, 'a clean assignment is complete');
          c.eq(good.remaining.length, 0, 'with nothing left over');
          const dup = rules.arrayAssignment(
            { str: 15, dex: 15, con: 13, int: 12, wis: 10, cha: 8 });
          c.ok(!dup.valid, 'two fifteens are not valid');
          c.same(dup.duplicates, ['dex'],
            'the second claimant is the named duplicate');
          const off = rules.arrayAssignment(
            { str: 15, dex: 14, con: 13, int: 12, wis: 10, cha: 9 });
          c.same(off.unassigned, ['cha'],
            'a value the array never offered is named too');
        },
      },
      {
        id: 'equipment_grammar',
        title: 'Every class and background package parses, quantities intact',
        run(c, { sources, rules }) {
          c.feature('chargen', 'starting-gear', 'equipment');
          let parsedAll = true;
          for (const cls of sources.classes) {
            const p = rules.parseStartingEquipment(
              cls.startingEquipment, sources.equipment);
            if (!p || !p.options.length) {
              parsedAll = false;
              c.ok(false, `${cls.name}'s package parses`);
            }
          }
          c.ok(parsedAll, 'all twelve class packages parse');
          for (const bg of sources.backgrounds) {
            const p = rules.parseStartingEquipment(
              bg.equipment, sources.equipment);
            c.ok(!!p && p.options.length === 2,
              `${bg.name}'s background package parses both options`);
          }

          const fighter = rules.parseStartingEquipment(
            sources.classes.find((x) => x.id === 'fighter').startingEquipment,
            sources.equipment);
          const a = fighter.options[0];
          const jav = a.items.find((i) => /javelin/i.test(i.name));
          c.eq(jav?.qty, 8, 'eight javelins are eight, not one');
          c.ok(!!jav?.resolved && jav.ref.costCp === 50,
            'and resolve to the priced compendium record');
          c.eq(a.gp, 4, "option A's purse is 4 GP");
          c.eq(fighter.options[2].items.length, 0,
            'the gold-only option carries no items');
          c.eq(fighter.options[2].gp, 155, 'and all 155 GP');

          const monk = rules.parseStartingEquipment(
            sources.classes.find((x) => x.id === 'monk').startingEquipment,
            sources.equipment);
          c.ok(monk.options[0].items.some((i) => !i.resolved),
            'what the price list lacks is kept as an unresolved item, not dropped');
        },
      },
      {
        id: 'equipment_grant',
        title: 'A taken package derives the AC the book promises',
        run(c, { sources, rules }) {
          c.feature('chargen', 'starting-gear', 'ac');
          const fighter = rules.parseStartingEquipment(
            sources.classes.find((x) => x.id === 'fighter').startingEquipment,
            sources.equipment);
          const inv = fighter.options[0].items
            .filter((i) => i.resolved)
            .map((i, n) => ({ id: `t-${n}`, name: i.ref.name,
              kind: i.ref.kind, qty: i.qty, ac: i.ref.ac,
              equipped: i.ref.kind === 'armor' }));
          const d = derive(makeChar({ inventory: inv,
            abilities: { str: 16, dex: 14, con: 14, int: 10, wis: 10, cha: 8 },
          }), sources);
          c.eq(d.ac, 16, 'chain mail arrives equipped: AC 16 flat, dex ignored');
          c.eq(d.acSource, 'Chain Mail', 'named for the armour, not guessed');
        },
      },
    ],
  },

  /* ---------------- the spellbook ------------------------------------ */
  {
    id: 'spellbook',
    title: 'Spell selection',
    why: 'The README\'s biggest listed gap: the data model supported chosen '
       + 'spells and nothing wrote them. The budgets come from the class '
       + 'tables\' own columns, header-indexed because every class lays its '
       + 'table out differently.',
    scenarios: [
      {
        id: 'budget_pins',
        title: 'The class tables price cantrips and prepared spells exactly',
        run(c, { sources, rules }) {
          c.feature('spellbook', 'chargen');
          const b = (id, lvl) => rules.spellBudget(
            sources.classes.find((x) => x.id === id), lvl);
          c.same(b('wizard', 1), { cantrips: 3, prepared: 4 }, 'wizard L1');
          c.same(b('cleric', 4), { cantrips: 4, prepared: 7 },
            'cleric L4 - its Cantrips column sits AFTER Channel Divinity');
          c.same(b('bard', 4), { cantrips: 3, prepared: 7 }, 'bard L4');
          c.same(b('sorcerer', 4), { cantrips: 5, prepared: 7 }, 'sorcerer L4');
          c.same(b('paladin', 4), { cantrips: 0, prepared: 5 },
            'paladin L4 - no Cantrips column at all');
          c.same(b('warlock', 5), { cantrips: 3, prepared: 6 },
            'warlock L5 - its own slots layout, same Prepared column');
          c.eq(b('fighter', 5), null, 'a martial class has no budget');
        },
      },
      {
        id: 'budget_reaches_derive',
        title: 'The budget rides the derived sheet',
        run(c, { sources }) {
          c.feature('spellbook', 'derive');
          const d = derive(makeChar({
            classes: [{ class: 'wizard', level: 1, subclass: null }],
          }), sources);
          c.same(d.spellcasting?.budget, { cantrips: 3, prepared: 4 },
            'a wizard sheet knows its allowance');
          const m = derive(makeChar(), sources);
          c.eq(m.spellcasting, null, 'a fighter sheet has no spellcasting at all');
        },
      },
      {
        id: 'membership',
        title: 'Wrong-class and wrong-level picks are named, never stripped',
        run(c, { sources, rules, spells }) {
          c.feature('spellbook');
          const wizardOnly = (spells || []).find((s) => s.id === 'acid-arrow');
          c.ok(!!wizardOnly, 'the probe spell exists');
          const ch = makeChar({
            classes: [{ class: 'cleric', level: 4, subclass: null }],
            spells: { known: [], prepared: ['acid-arrow'] },
          });
          const p = rules.spellbookProblems(ch, sources.classes, spells);
          c.ok(p.caster, 'a cleric is a caster');
          c.same(p.wrongClass, ['acid-arrow'],
            'a wizard spell on a cleric is named');
          c.ok(!p.clean, 'and the book is not clean');
          const ok = rules.spellbookProblems(makeChar({
            classes: [{ class: 'wizard', level: 4, subclass: null }],
            spells: { known: [], prepared: ['acid-arrow'] },
          }), sources.classes, spells);
          c.ok(!ok.wrongClass.length, 'the same spell on a wizard is fine');
        },
      },
      {
        id: 'magical_secrets_and_extras',
        title: 'A bard of 10 prepares from four lists, and what a feature gives is not counted',
        run(c, { sources, rules, spells }) {
          c.feature('spellbook', 'choices');
          const book = (cls, level, more = {}, given = []) => rules.spellbookProblems(makeChar({
            classes: [{ class: cls, level, subclass: null }], ...more }), sources.classes, spells, given);
          c.eq([book('bard', 9).spellLists, book('bard', 10).spellLists],
            [['Bard'], ['Bard', 'Cleric', 'Druid', 'Wizard']], 'the lists open at level 10');
          c.eq(book('bard', 10).cantripLists, ['Bard'], 'for prepared spells: cantrips stay a bard\'s');
          const ball = { spells: { known: [], prepared: ['fireball'] } };
          c.eq([book('bard', 9, ball).wrongClass, book('bard', 10, ball).wrongClass], [['fireball'], []],
            'Fireball is off-list at 9 and fine at 10');

          const tome = makeChar({ classes: [{ class: 'warlock', level: 1, subclass: null }],
            choices: { 'eldritch-invocation': 'pact-of-the-tome', 'eldritch-invocation-1': 'pact-of-the-tome' },
            toggles: { 'eldritch-invocation-1-cantrip-1': 'guidance', 'eldritch-invocation-1-cantrip-2': 'light',
              'eldritch-invocation-1-cantrip-3': 'fire-bolt' },
            spells: { known: ['eldritch-blast', 'guidance'], prepared: [] } });
          const d = derive(tome, sources);
          const given = d.grantedSpells.map((s) => s.name);
          c.eq(given, ['Guidance', 'Light', 'Fire Bolt'], 'the book gives three cantrips');
          const p = rules.spellbookProblems(tome, sources.classes, spells, given);
          c.eq([p.count.cantrips, p.budget.cantrips, p.overCantrips, p.wrongClass], [1, 2, false, []],
            'one of two is spent, though Guidance is written down as well');
          c.ok(levelup.openQuestions(tome, d, { ...sources, spells }).some((q) => q.text === '1 cantrip'),
            'and the guide says one cantrip is still to pick');
          const full = { ...tome, spells: { known: ['eldritch-blast', 'chill-touch', 'guidance'], prepared: [] } };
          c.eq(checkAll({ character: full, derived: derive(full, sources) }).map((x) => x.id), [],
            'nor is it flagged as over the allowance');
        },
      },
      {
        id: 'budget_invariant',
        title: 'The sweep would catch a book over its budget',
        run(c, { sources }) {
          c.feature('spellbook', 'invariants');
          const over = makeChar({
            classes: [{ class: 'wizard', level: 1, subclass: null }],
            // wizard L1 allows 4 prepared; five ids breach it.
            spells: { known: [], prepared: ['a', 'b', 'c', 'd', 'e'] },
          });
          const v = checkAll({ character: over, derived: derive(over, sources) });
          c.ok(v.some((x) => x.id === 'prepared_within_budget'),
            'prepared_within_budget fires on the fifth spell');
          const fine = makeChar({
            classes: [{ class: 'wizard', level: 1, subclass: null }],
            spells: { known: [], prepared: ['a', 'b'] },
          });
          const v2 = checkAll({ character: fine, derived: derive(fine, sources) });
          c.ok(!v2.some((x) => x.id === 'prepared_within_budget'),
            'and stays quiet within it');
        },
      },
    ],
  },

  /* ---------------- chrome: seat + theme ----------------------------- */
  {
    id: 'chrome',
    title: 'Who is the DM, and what colour is the page',
    why: 'Both rules are pure functions precisely so they can be tested as '
       + 'tables. The seat decides which screens exist; getting it wrong '
       + 'either hides a DM\'s own tools or hands a player screens full of '
       + 'controls the server will refuse.',
    scenarios: [
      {
        id: 'seat_truth_table',
        title: 'The table seat always beats the local one',
        run(c, { session }) {
          c.feature('seat', 'table');
          const cases = [
            // At a table, the table decides - whatever the device remembers.
            [{ tableOpen: true, tableRole: 'dm', localRole: 'player' }, 'dm',
              'the table DM is the DM even on a player-seat device'],
            [{ tableOpen: true, tableRole: 'player', localRole: 'dm' }, 'player',
              'joining as a player makes you a player, whatever this device thinks'],
            [{ tableOpen: true, tableRole: null, localRole: 'dm' }, 'player',
              'at a table but not joined: a spectator is not the DM'],
            // Solo, the remembered seat decides.
            [{ tableOpen: false, tableRole: null, localRole: 'dm' }, 'dm',
              'solo with the DM seat chosen'],
            [{ tableOpen: false, tableRole: null, localRole: 'player' }, 'player',
              'solo with the player seat chosen'],
            [{ tableOpen: false, tableRole: null, localRole: null }, 'player',
              'no choice yet defaults to the calmer seat'],
          ];
          for (const [input, want, label] of cases) {
            c.eq(session.resolveSeat(input), want, label);
          }
        },
      },
      {
        id: 'which_class_a_hero_wears',
        title: 'A hero wears the class with the most levels',
        why: 'The whole page is dressed from this one answer, so a tie or a '
           + 'homebrew class must not leave two phones showing one hero in '
           + 'two different looks.',
        async run(c) {
          c.feature('theme', 'classes');
          const { CLASSES, classOf, otherClasses } = await import('/ui/classes.js');
          const hero = (...pairs) => ({ classes: pairs.map(([k, level]) => ({ class: k, level })) });
          c.eq(Object.keys(CLASSES).length, 12, 'there are twelve looks');
          for (const id of Object.keys(CLASSES)) {
            c.eq(classOf(hero([id, 1]), []), id, `a ${id} wears ${id}`);
          }
          const mixed = hero(['rogue', 3], ['wizard', 5], ['warlock', 1]);
          c.eq(classOf(mixed, []), 'wizard', 'most levels wins, wherever it stands in the list');
          c.eq(otherClasses(mixed, []), ['rogue', 'warlock'], 'and the rest are left for small crests');
          c.eq(classOf(hero(['monk', 4], ['cleric', 4]), []), 'monk', 'a tie goes to the first taken');
          c.eq(classOf(hero(['cleric', 4], ['monk', 4]), []), 'cleric', 'whichever that was');
          c.eq(classOf(null, []), null, 'no hero is the house style');
          c.eq(classOf({}, []), null, 'and so is a hero with no class yet');

          const brew = [{ id: 'hexblade-knight', kind: 'class', baseClass: 'Paladin' },
            { id: 'clockmaker', kind: 'class' }];
          c.eq(classOf(hero(['hexblade-knight', 5]), brew), 'paladin',
            'a homebrew class wears the class it is built on');
          c.eq(classOf({ classes: [{ class: 'x', level: 2, basedOn: 'bard' }] }, []), 'bard',
            'also when the hero carries the answer');
          c.eq(classOf(hero(['clockmaker', 5]), brew), null, 'one that does not say is the house style');
          c.eq(classOf(hero(['clockmaker', 5], ['druid', 1]), brew), null,
            'and one dipped level does not dress it');
        },
      },
      {
        id: 'twelve_crests',
        title: 'Every class has a crest of its own, and it is silent unless named',
        async run(c) {
          c.feature('theme', 'classes');
          const { CLASSES, crest } = await import('/ui/classes.js');
          const drawn = new Set();
          for (const [id, look] of Object.entries(CLASSES)) {
            const svg = crest(id, { size: 20 });
            c.ok(svg instanceof SVGElement && svg.querySelectorAll('path').length > 2,
              `${id}: a drawing`);
            c.eq(svg.getAttribute('width'), '20', `${id}: at the size asked for`);
            c.eq(svg.dataset.class, id, `${id}: in its own colours`);
            c.eq(svg.getAttribute('aria-hidden'), 'true', `${id}: decoration by default`);
            c.ok(!/#(?!000)[0-9a-f]{3}/i.test(look.crest), `${id}: with no colour of its own in it`);
            c.eq(svg.textContent, '', `${id}: and no words for a text probe to find`);
            c.ok(look.voice && !/\d/.test(look.voice), `${id}: one line of voice, without a digit`);
            drawn.add(svg.innerHTML);
          }
          c.eq(drawn.size, 12, 'no two are the same');
          const named = crest('bard', { label: 'Bard' });
          c.eq(named.getAttribute('aria-label'), 'Bard', 'a label is spoken');
          c.eq(named.hasAttribute('aria-hidden'), false, 'and then it is not hidden');
          c.eq(crest('clockmaker'), null, 'a class with no look has no crest');
        },
      },
      {
        id: 'wearing_a_class',
        title: 'Wearing a class dresses the page, and nothing undresses it',
        async run(c) {
          c.feature('theme', 'classes');
          const { wearClass, WORN_KEY } = await import('/ui/classes.js');
          const root = document.documentElement;
          const before = localStorage.getItem(WORN_KEY);
          const wasWorn = root.dataset.class;
          try {
            wearClass('druid');
            c.eq(root.dataset.class, 'druid', 'the page wears it');
            c.eq(localStorage.getItem(WORN_KEY), 'druid', 'and remembers it for the next first paint');
            wearClass('clockmaker');
            c.eq(root.dataset.class, undefined, 'a class nobody drew is the house style');
            wearClass('rogue');
            wearClass(null);
            c.eq(root.dataset.class, undefined, 'null takes it off');
            c.eq(localStorage.getItem(WORN_KEY), null, 'and forgets it');
          } finally {
            if (wasWorn) root.dataset.class = wasWorn; else delete root.dataset.class;
            if (before === null) localStorage.removeItem(WORN_KEY);
            else localStorage.setItem(WORN_KEY, before);
          }
        },
      },
      {
        id: 'theme_resolution',
        title: 'An explicit choice beats the operating system, in both directions',
        run(c, { theme }) {
          c.feature('theme');
          const cases = [
            [null, false, 'light', 'no choice on a light machine follows it'],
            [null, true, 'dark', 'no choice on a dark machine follows it'],
            ['light', true, 'light', 'choosing parchment beats a dark OS'],
            ['dark', false, 'dark', 'choosing candlelight beats a light OS'],
            ['light', false, 'light', 'agreeing with the OS still works'],
            ['dark', true, 'dark', 'in both directions'],
          ];
          for (const [choice, sysDark, want, label] of cases) {
            c.eq(theme.resolve(choice, sysDark), want, label);
          }
        },
      },
      {
        id: 'nav_truth_table',
        title: 'Two shells: who sees which app, as one pure rule',
        run(c, { session }) {
          c.feature('seat', 'nav', 'shell', 'grants', 'lobby');
          // A miniature MODES table carrying every flag the rule reads.
          const MODES = [
            { id: 'now', shell: 'player' }, { id: 'sheet', shell: 'player' },
            { id: 'pack', shell: 'player' }, { id: 'build', shell: 'player' },
            { id: 'combat', shell: 'player', soloOnly: true },
            { id: 'shop', shell: 'player' },
            { id: 'table', shell: 'player', tableOnly: true },
            { id: 'dm-screen', shell: 'dm' }, { id: 'dm-stage', shell: 'dm' }, { id: 'dm-deck', shell: 'dm' },
            { id: 'dm-prep', shell: 'dm' }, { id: 'dm-world', shell: 'dm' }, { id: 'dm-book', shell: 'dm' },
            { id: 'dm-story', shell: 'dm' },
            { id: 'dm-setup', shell: 'dm' },
            { id: 'settings', gear: true },
            // The lobby: hosting and joining are one room seen from two
            // sides, so it belongs to BOTH shells like the gear does.
            { id: 'lobby', always: true },
          ];
          const ids = (args) => session.navFor(args, MODES).map((m) => m.id);
          // The lobby trails the list because it is declared last in MODES,
          // which is deliberate: the boot mode falls back to the FIRST
          // visible mode, and a lobby earlier in the list would silently
          // move the DM's home screen.
          const DM_SHELL = 'dm-screen,dm-stage,dm-deck,dm-prep,dm-world,dm-book,dm-story,dm-setup,'
            + 'settings,lobby';

          // The claim worth pinning: the DM's app is the SAME app solo and
          // at a table. The seat picks the shell, whole.
          c.eq(ids({ tableOpen: false, seat: 'dm' }).join(','), DM_SHELL,
            'the DM shell, solo');
          c.eq(ids({ tableOpen: true, seat: 'dm' }).join(','), DM_SHELL,
            'and the identical DM shell at a table');
          c.ok(!ids({ tableOpen: false, seat: 'dm' }).includes('build'),
            'not one player screen in it');

          const player = ids({ tableOpen: true, seat: 'player',
            forgeOpen: false, hasGrant: false });
          c.ok(!player.some((id) => id.startsWith('dm-')),
            "a player never sees a captain's screen");
          c.ok(!player.includes('combat'),
            'the solo tracker is hidden at a table');
          c.ok(!player.includes('build'),
            'Build is hidden with the forge closed and no grant');
          c.ok(player.includes('table') && player.includes('sheet')
            && player.includes('shop'), 'Play, Party and the Market remain');

          c.ok(ids({ tableOpen: true, seat: 'player',
            forgeOpen: true, hasGrant: false }).includes('build'),
          'the forge opening reveals Build');
          c.ok(ids({ tableOpen: true, seat: 'player',
            forgeOpen: false, hasGrant: true }).includes('build'),
          'and so does a waiting grant');

          c.eq(ids({ tableOpen: false, seat: 'player',
            forgeOpen: false, hasGrant: false }).join(','),
          'now,sheet,pack,build,combat,shop,settings,lobby',
          'solo player seat keeps Build and Combat - no DM to gate them');

          // The lobby is in BOTH shells and survives every gate, because
          // hosting and joining are the same room from two sides. A player
          // who could not see it could not join; a DM who could not see it
          // could not watch anyone arrive.
          for (const args of [
            { tableOpen: false, seat: 'dm' },
            { tableOpen: true, seat: 'dm' },
            { tableOpen: false, seat: 'player' },
            { tableOpen: true, seat: 'player', forgeOpen: false, hasGrant: false },
          ]) {
            c.ok(ids(args).includes('lobby'),
              `the lobby survives ${JSON.stringify(args)}`);
          }
        },
      },
      {
        id: 'five_places',
        title: 'Five places for a player, six for the DM, and every old address still in one of them',
        async run(c) {
          c.feature('nav', 'shell');
          const { menuOf, placeOf } = await import('../core/places.js');
          const names = (menu) => menu.places.map((p) => p.label).join(',');
          const dmIds = ['dm-screen', 'dm-stage', 'dm-deck', 'dm-prep', 'dm-world', 'dm-book', 'dm-story', 'dm-setup', 'settings', 'lobby'];
          const dm = menuOf('dm', dmIds);
          c.eq(names(dm), 'Main,Combat,Out of combat,Talk,Campaign,Party', 'the DM has six');
          const atTable = menuOf('player', ['now', 'sheet', 'pack', 'shop', 'table', 'chronicle', 'rp', 'settings', 'lobby']);
          c.eq(names(atTable), 'Now,Hero,Pack,Story,Party', 'a player at a table has five');
          const inFight = menuOf('player', ['now', 'fight', 'sheet', 'pack', 'shop', 'table', 'chronicle', 'rp', 'settings', 'lobby']);
          c.eq(names(inFight), 'Fight,Hero,Pack,Story,Party', 'in a fight the first of them is the encounter room');
          c.eq(inFight.places[0].parts[0].address, 'fight', 'and it goes there');
          for (const id of ['now', 'fight']) for (const m of [atTable, inFight]) c.eq(placeOf(m.places, id)?.id, 'now', `${id} is in the first place, fight or none`);
          c.ok(!atTable.more.includes('build'), 'Build stays hidden while the forge is closed');
          const alone = menuOf('player', ['now', 'sheet', 'pack', 'build', 'combat', 'shop', 'chronicle', 'rp', 'settings', 'lobby']);
          c.eq(names(alone), 'Now,Hero,Pack,Story,Combat', 'and one who plays alone has five');
          c.ok(alone.more.includes('build'), 'with Build behind the name');
          for (const id of dmIds.filter((x) => x !== 'settings')) c.ok(placeOf(dm.places, id, 'main') || dm.more.includes(id), `${id} can be reached`);
          c.eq(placeOf(dm.places, 'dm-stage')?.id, 'combat', 'the old Stage counts as Combat');
          c.eq(placeOf(dm.places, 'dm-screen', 'talk')?.id, 'talk', 'a part of a screen has its own place');
          c.eq(placeOf(atTable.places, 'shop')?.id, 'pack', 'the Market is in Pack');
          c.eq(placeOf(atTable.places, 'rp')?.id, 'story', 'Roleplay is in Story');
          c.eq(placeOf(atTable.places, 'settings'), null, 'and Settings is in none');
        },
      },
            {
        id: 'seat_persists_on_this_device',
        title: 'The chosen seat is remembered, and clearable',
        run(c, { session }) {
          c.feature('seat');
          // This page is NOT a sandbox, so setLocalRole writes the real key -
          // save and restore it, the same discipline the theme flow uses.
          const before = localStorage.getItem('toonanvil.role');
          try {
            session.setLocalRole('dm');
            c.eq(localStorage.getItem('toonanvil.role'), 'dm',
              'taking the DM seat stores it');
            c.eq(session.localRole(), 'dm', 'and the module reads it back');
            session.setLocalRole('player');
            c.eq(localStorage.getItem('toonanvil.role'), 'player',
              'switching seats overwrites rather than accumulates');
            session.setLocalRole(null);
            c.eq(localStorage.getItem('toonanvil.role'), null,
              'clearing the seat removes the key entirely');
          } finally {
            if (before === null) localStorage.removeItem('toonanvil.role');
            else localStorage.setItem('toonanvil.role', before);
          }
        },
      },
    ],
  },

  /* ---------------- live state -------------------------------------- */
  {
    id: 'live',
    title: 'Knowing when somebody else changed something',
    why: 'Damage the DM applies has to reach the player\'s sheet while they '
       + 'are looking at it. These tests go over real HTTP and hold a real '
       + 'EventSource open, because a mocked stream would prove nothing about '
       + 'whether the server actually pushes.',
    scenarios: [
      {
        id: 'counter_advances_on_write',
        title: 'Every write moves the revision, and says what moved',
        async run(c, { table }) {
          c.feature('live', 'sync');
          const before = (await table.changes(0)).rev;
          c.ok(Number.isFinite(before), 'the server reports a revision', String(before));

          await table.put('characters', 'gym-live-1', { name: 'One' }, null);
          const after = await table.changes(before);
          c.ok(after.rev > before, 'a write advances the revision',
            `${before} -> ${after.rev}`);
          c.eq(after.changes.length, 1, 'and reports exactly what changed');
          c.eq(after.changes[0].kind, 'characters', 'the kind is named');
          c.eq(after.changes[0].id, 'gym-live-1', 'and so is the id');

          // A read must NOT move it, or every poll wakes every client forever.
          await table.get('characters', 'gym-live-1', null);
          c.eq((await table.changes(0)).rev, after.rev,
            'a read leaves the revision alone');

          const del = await table.changes(after.rev);
          c.eq(del.changes.length, 0, 'and nothing new is invented between polls');

          await table.del('characters', 'gym-live-1', null);
          const gone = await table.changes(after.rev);
          c.ok(gone.changes.some((x) => x.id === 'gym-live-1'),
            'a delete is announced too, not only a write');
        },
      },
      {
        id: 'since_filters_and_reports_gaps',
        title: 'A client that fell behind is told so rather than quietly missing changes',
        async run(c, { table }) {
          c.feature('live', 'sync');
          const start = (await table.changes(0)).rev;
          for (let i = 0; i < 3; i += 1) {
            // eslint-disable-next-line no-await-in-loop
            await table.put('characters', `gym-live-${i}`, { name: `C${i}` }, null);
          }
          const all = await table.changes(start);
          c.eq(all.changes.length, 3, 'since=N returns only what came after N');
          c.ok(all.changes.every((x) => x.rev > start), 'and none from before it');
          c.ok(!all.gap, 'a client that kept up is not told it fell behind');

          const partial = await table.changes(start + 1);
          c.eq(partial.changes.length, 2, 'the filter is exclusive of `since`');

          // The one that matters: a client claiming a revision the server has
          // never reached means the server RESTARTED and its counter reset.
          // Reporting "nothing new" there would leave that client permanently
          // stale with no way to notice.
          const ahead = await table.changes(all.rev + 500);
          c.ok(ahead.gap, 'a client ahead of the server is told it has a gap');
          c.ok(ahead.rev < all.rev + 500,
            'and is given the real revision to reset to', String(ahead.rev));

          for (let i = 0; i < 3; i += 1) {
            // eslint-disable-next-line no-await-in-loop
            await table.del('characters', `gym-live-${i}`, null);
          }
        },
      },
      {
        id: 'stream_pushes_without_asking',
        title: 'A held-open stream delivers a change made by somebody else',
        async run(c, { table }) {
          c.feature('live', 'sync', 'stream');
          const start = (await table.changes(0)).rev;

          // Open the stream first, then write from "another client" (this
          // scenario, over a separate request) and see whether it arrives
          // without anybody polling.
          const listening = table.stream(start, 2500);
          await new Promise((r) => { setTimeout(r, 300); });
          await table.put('characters', 'gym-live-push', { name: 'Pushed' }, null);
          const { error, messages } = await listening;

          c.ok(!error, 'the stream opened', error || '');
          c.ok(messages.length >= 1, 'and delivered at least one message',
            `${messages.length} message(s)`);
          const hello = messages.find((m) => m.type === 'hello');
          c.ok(!!hello, 'the first message states the current revision');

          const push = messages.find((m) => (m.changes || [])
            .some((x) => x.id === 'gym-live-push'));
          c.ok(!!push, 'the write arrived over the stream, unasked');
          if (push) {
            c.ok(push.rev > start, 'carrying a revision the client can resume from',
              `${start} -> ${push.rev}`);
          }
          await table.del('characters', 'gym-live-push', null);
        },
      },
      {
        id: 'stream_and_poll_agree',
        title: 'The fast path and the fallback report the same thing',
        async run(c, { table }) {
          c.feature('live', 'sync', 'stream');
          const start = (await table.changes(0)).rev;
          const listening = table.stream(start, 2200);
          await new Promise((r) => { setTimeout(r, 300); });
          await table.put('characters', 'gym-live-agree', { name: 'Agree' }, null);
          const { messages } = await listening;
          const polled = await table.changes(start);

          const streamed = messages.flatMap((m) => m.changes || [])
            .filter((x) => x.rev > start)
            .map((x) => `${x.rev}:${x.kind}:${x.id}`);
          const byPoll = polled.changes.map((x) => `${x.rev}:${x.kind}:${x.id}`);

          // Assert each transport saw the write on its own first. Comparing
          // them alone would pass with both empty, which is precisely the
          // failure this is meant to catch.
          c.ok(streamed.some((k) => k.endsWith(':gym-live-agree')),
            'the stream saw the write', streamed.join(' ') || '(nothing)');
          c.ok(byPoll.some((k) => k.endsWith(':gym-live-agree')),
            'and so did polling', byPoll.join(' ') || '(nothing)');
          c.ok(polled.rev > start, 'polling reports a revision that moved',
            `${start} -> ${polled.rev}`);

          // Polling is the guarantee; the stream is the optimisation. If they
          // disagree, whichever transport a client happened to get would change
          // what it believes - so this is the test that keeps them one feature.
          c.eq([...new Set(streamed)].sort().join('|'), byPoll.sort().join('|'),
            'stream and poll report the same changes for the same window');
          await table.del('characters', 'gym-live-agree', null);
        },
      },
      {
        id: 'changes_say_who',
        title: 'A change names the client that caused it',
        async run(c, { table }) {
          c.feature('live', 'sync');
          const start = (await table.changes(0)).rev;
          await table.put('characters', 'gym-live-who', { name: 'Who' }, null,
            'c-gym-probe');
          const seen = (await table.changes(start, 'c-gym-probe')).changes
            .find((x) => x.id === 'gym-live-who');
          c.ok(!!seen, 'the write was recorded');
          c.eq(seen?.by, 'c-gym-probe',
            'and tells the client that made it');

          // Why this matters: without attribution a tab re-renders on the echo
          // of its OWN save. Typing in Build saves each keystroke, the save
          // bumps the revision, and the re-render moves the cursor mid-word.
          const anon = await table.changes(start);
          c.ok(anon.changes.every((x) => 'by' in x),
            'every change carries the field, even when nobody claimed it');
          c.ok(anon.changes.every((x) => x.by === null),
            'and it tells nobody else which browser wrote');
          await table.del('characters', 'gym-live-who', null);
        },
      },
      {
        id: 'events_bump_revision',
        title: 'A logged event moves the revision, so a story feed can be live',
        async run(c, { table }) {
          c.feature('live', 'sync', 'story');
          const start = (await table.changes(0)).rev;
          // The log is append-only by design, so this leaves one line in the
          // real file. It says exactly what it is, and the server stamps ts.
          const res = await fetch('/api/events', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify([{ id: `gym-ev-${Date.now()}`,
              type: 'journal', cat: 'journal',
              summary: 'Toon Anvil self-test: change-feed probe' }]),
          });
          c.ok(res.ok, 'the event was accepted', String(res.status));
          const after = await table.changes(start);
          c.ok(after.changes.some((x) => x.kind === 'events'),
            'and announced on the change feed as kind "events"',
            after.changes.map((x) => x.kind).join(','));
          // Without this, a DM story lens would look connected and simply
          // never update - the quietest possible failure.
        },
      },
      {
        id: 'table_actions_are_announced',
        title: 'Opening and joining a table are changes too',
        async run(c, { table }) {
          c.feature('live', 'sync', 'table');
          await table.close();
          const start = (await table.changes(0)).rev;

          const dm = await table.open('Live DM');
          const afterOpen = await table.changes(start);
          c.ok(afterOpen.changes.some((x) => x.kind === 'table'),
            'opening a table is announced');

          const mid = afterOpen.rev;
          await table.join(dm.code, 'Ren');
          const afterJoin = await table.changes(mid);
          c.ok(afterJoin.changes.some((x) => x.kind === 'table'),
            'so is a player joining - the DM sees them arrive without reloading');

          await table.close();
          const afterClose = await table.changes(afterJoin.rev);
          c.ok(afterClose.changes.some((x) => x.kind === 'table'),
            'and so is closing it, which revokes every token');
        },
      },
    ],
  },

  /* ---------------- the shared fight -------------------------------- */
  {
    id: 'shared',
    title: 'One fight, two sides of the screen',
    why: 'The DM and the players look at the same encounter from different '
       + 'seats. These tests check that what a player receives really is '
       + 'missing the numbers the DM withheld - not merely not drawn - and '
       + 'that the two views agree about everything else.',
    scenarios: [
      {
        id: 'snapshot_is_small_and_faithful',
        title: 'What goes over the wire is the fight, without the bestiary',
        run(c, { dm, monsters }) {
          c.feature('shared', 'encounter', 'sync');
          const runner = dm.runner;
          runner.reset();
          const ogre = monsters.find((m) => /ogre/i.test(m.name)) || monsters[0];
          runner.addMonsters(ogre, 2);
          const snap = runner.snapshot();

          c.eq(snap.id, runner.SHARED_ID, 'it is the one shared encounter');
          c.eq(snap.combatants.length, 2, 'both monsters travel');
          c.ok(snap.combatants.every((x) => x.stat === undefined),
            'the statblock is dropped - it is already in every compendium, '
            + 'and sending it would cost a few hundred kilobytes per hit point');
          const size = JSON.stringify(snap).length;
          c.ok(size < 4000, 'so a two-monster fight is small', `${size} bytes`);

          // Round-trip: what we send must be what we get back, or the DM's
          // screen and the players' drift apart after one reload.
          const before = JSON.stringify(snap);
          runner.reset();
          runner.adopt(snap);
          c.eq(JSON.stringify(runner.snapshot()), before,
            'adopting a snapshot reproduces it exactly');
          runner.reset();
        },
      },
      {
        id: 'runner_sides_and_concentration',
        title: 'The shared fight knows friend from foe and asks for the save',
        async run(c, { dm, monsters }) {
          c.feature('shared', 'encounter', 'concentration');
          const runner = dm.runner;
          runner.reset();
          const ogre = monsters.find((m) => /ogre/i.test(m.name)) || monsters[0];
          runner.addMonsters(ogre, 1);
          c.eq(runner.state.combatants[0].side, 'enemy',
            'a monster arrives as an enemy');

          // Records from before sides existed default the way every fight
          // silently assumed: PCs for the party, everything else against.
          runner.reset();
          runner.adopt({ combatants: [
            { id: 'c1', kind: 'pc', name: 'Old PC', hp: 10, hpMax: 10 },
            { id: 'c2', kind: 'monster', name: 'Old Ogre', hp: 40, hpMax: 40 },
          ],
          round: 1, turn: 0, started: true });
          c.eq(runner.state.combatants[0].side, 'ally',
            'a legacy PC becomes an ally');
          c.eq(runner.state.combatants[1].side, 'enemy',
            'a legacy monster stays an enemy');

          runner.toggleSide('c2');
          c.eq(runner.state.combatants[1].side, 'ally',
            'the charmed ogre can switch sides');
          runner.toggleSide('c1');
          c.eq(runner.state.combatants[0].side, 'ally',
            'a PC cannot be flipped against the party');

          // Concentration: the engine computes max(10, floor(raw/2)) - the
          // runner used to strip the field, so the save was never asked for.
          runner.setConcentration('c1', 'Bless');
          const small = runner.applyTo('c1', -6);
          c.eq(small.concentrationDc, 10, 'small hits still mean a DC 10 save');
          const big = runner.applyTo('c1', -3);
          // 3 damage after a 6: fresh call, raw 3 -> still DC 10 floor.
          c.eq(big.concentrationDc, 10, 'the DC never drops below 10');
          runner.setConcentration('c2', 'Hold Person');
          const heavy = runner.applyTo('c2', -22);
          c.eq(heavy.concentrationDc, 11,
            'a heavy hit asks for half the raw damage');
          const engine = await import('../core/engine.js');
          const fire = (more) => engine.applyDamage({ hp: 50, hpMax: 50, concentrating: 'Bless' }, -60,
            { damageType: 'fire', ...more }).concentrationDc;
          c.eq(fire({}), 30, 'sixty fire damage asks for a DC 30 save');
          c.eq(fire({ resistances: ['fire'] }), 15, 'half of it, when resistant');
          c.eq(fire({ immunities: ['fire'] }), undefined, 'and an immune hero took none, so no save');
          const heal = runner.applyTo('c2', 4);
          c.ok(!heal.concentrationDc, 'healing never asks for the save');
          runner.setConcentration('c1', '');
          const after = runner.applyTo('c1', -8);
          c.ok(!after.concentrationDc, 'clearing concentration clears the ask');

          const snap = runner.snapshot();
          c.ok(snap.combatants.every((x) => x.side === 'ally' || x.side === 'enemy'),
            'sides travel with the snapshot');
          c.eq(snap.combatants[1].concentrating, 'Hold Person',
            'and so does concentration');

          // At 0 HP there is no save - concentration simply ends, and the
          // record says so. (The bug this asserts against: the save toast
          // fired and was instantly overwritten by "is down".)
          const kill = runner.applyTo('c2', -50);
          c.ok(kill.downed && !kill.concentrationDc,
            'a downing hit asks for no save');
          c.eq(runner.state.combatants[1].concentrating, null,
            'the spell is gone from the record');
          runner.reset();
        },
      },
      {
        id: 'saves_that_hold_a_spell',
        title: 'Each hit owes its own save, and a spell ends once',
        async run(c, { dm }) {
          c.feature('shared', 'encounter', 'concentration');
          const e = { ...await import('../core/engine.js'), ...await import('../modes/combat/focus.js'),
            ...await import('../core/combatant.js') };
          const { describe } = await import('../core/events.js');
          const says = (out) => out.events.map((x) => describe(x.type, x.payload));
          const kim = { id: 'k', concentration: 'Bless', hp: { current: 20 } };
          const two = e.oweSave(e.oweSave(kim, 10), 14);
          c.eq(e.savesDue(two).map((x) => x.dc), [10, 14], 'two hits owe two saves, in their order');
          c.eq(e.savesDue({ ...two, concentration: 'Fly' }), [], 'and none of them is for another spell');
          c.eq(e.savesDue(kim), [], 'a hero from before this owes nothing');
          const [first, second] = e.savesDue(two);

          const kept = e.answerSave(two, first.id, { roll: { total: 10 } });
          c.eq([kept.kept, e.savesDue(kept.hero).map((x) => x.dc), kept.events], [true, [14], []], 'a 10 holds against DC 10');
          c.eq(e.answerSave(kept.hero, first.id, { kept: true }).counted, false, 'the same save is not answered twice');
          const lost = e.answerSave(kept.hero, second.id, { roll: { total: 13 } });
          c.eq([lost.kept, lost.hero.concentration, says(lost)],
            [false, null, ['Lost Concentration on Bless: rolled 13 against DC 14']], 'a 13 does not hold against 14');
          c.eq(e.answerSave(lost.hero, second.id, {}).events, [], 'and the second to say so writes nothing');

          const early = e.answerSave(two, first.id, { kept: false });
          c.eq(says(early), ['Lost Concentration on Bless: failed a save of DC 10'], 'real dice, no number claimed');
          const back = e.takeBack(early.hero, early.hero.concentrationLast.id);
          c.eq([back.hero.concentration, e.savesDue(back.hero).map((x) => x.dc)], ['Bless', [14]],
            'taken back, the other hit still wants its save');
          c.eq(e.takeBack({ ...early.hero, concentration: 'Fly' }, early.hero.concentrationLast.id).counted, false,
            'but not over a spell cast since');

          for (const out of ['Incapacitated', 'Paralyzed', 'Petrified', 'Stunned', 'Unconscious']) {
            c.eq(says(e.conditionEnds(kim, out)), [`Lost Concentration on Bless: ${out}`], `${out} ends it`);
          }
          for (const not of ['Prone', 'Restrained', 'Exhaustion']) {
            c.eq(e.conditionEnds(kim, not).hero.concentration, 'Bless', `${not} does not`);
          }
          c.eq(e.conditionEnds({ ...kim, exhaustion: 6 }, 'Exhaustion').hero.concentration, null, 'the sixth level does');
          const cast = e.startConcentration(two, 'Fly');
          c.eq([cast.hero.concentration, e.savesDue(cast.hero), says(cast)],
            ['Fly', [], ['Stopped concentrating on Bless to cast Fly']], 'another spell takes its place and owes nothing');
          c.eq(e.startConcentration({}, 'Fly').events, [], 'the first spell ends none');

          const on = (words) => e.concentrationEdge({ advantages: [{ mode: 'advantage', on: words }] });
          c.eq(['Constitution saves to keep Concentration', 'Constitution saving throws that you make to maintain Concentration',
            'Constitution saving throws', 'Dexterity saving throws', 'Constitution saving throws against poison'].map(on),
          [true, true, true, false, false], 'advantage is given by what speaks of this save');

          // The same for a foe, in the DM's fight.
          const R = dm.runner;
          R.reset();
          R.addCustom({ name: 'Cultist', hp: 30 });
          const foe = R.state.combatants[0];
          R.setConcentration(foe.id, 'Hold Person');
          R.applyTo(foe.id, -6); R.applyTo(foe.id, -24 + 1);
          c.eq(e.savesDue(e.asHolder(foe)).map((x) => x.dc), [10, 11], 'a foe owes one for each hit too');
          R.toggleCondition(foe.id, 'Stunned');
          c.eq([foe.concentrating, foe.concentrationLast?.why], [null, 'condition'], 'and loses it when stunned');
          R.reset();
        },
      },
      {
        id: 'prepared_deploys_fresh',
        title: 'A prepared encounter deploys with freshly rolled hit points',
        run(c, { dm, monsters }) {
          c.feature('shared', 'encounter', 'prepared');
          const runner = dm.runner;
          runner.reset();
          const goblin = monsters.find((m) => /goblin/i.test(m.name))
            || monsters[0];
          runner.addMonsters(goblin, 3);
          // Save = group the roster by monster, exactly what the Stage does.
          const groups = {};
          for (const x of runner.state.combatants) {
            groups[x.monsterId] = (groups[x.monsterId] || 0) + 1;
          }
          const tpl = { id: 'tpl-t', name: 'Door Trap',
            monsters: Object.entries(groups)
              .map(([monsterId, count]) => ({ monsterId, count })) };
          c.eq(tpl.monsters.length, 1, 'the roster groups by monster');
          c.eq(tpl.monsters[0].count, 3, 'with the count carried');

          runner.reset();
          for (const m of tpl.monsters) {
            const mon = monsters.find((x) => x.id === m.monsterId);
            runner.addMonsters(mon, m.count);
          }
          c.eq(runner.state.combatants.length, 3, 'the whole template lands');
          c.ok(runner.state.combatants
            .every((x) => x.hp >= 1 && x.hp <= x.hpMax),
          'every deployed monster has hit points inside its own bounds',
          runner.state.combatants.map((x) => `${x.hp}/${x.hpMax}`).join(', '));
          c.ok(runner.state.combatants.every((x) => x.side === 'enemy'),
            'and arrives as an enemy');
          runner.reset();
        },
      },
      {
        id: 'board_positions_clamped_and_stable',
        title: 'Tokens stay on the map, and reinforcements never steal a turn',
        run(c, { dm, monsters }) {
          c.feature('shared', 'encounter', 'board');
          const runner = dm.runner;
          runner.reset();
          const goblin = monsters.find((m) => /goblin/i.test(m.name))
            || monsters[0];
          runner.addMonsters(goblin, 2);
          const [a, b] = runner.state.combatants;

          runner.setTokenPosition(a.id, 0.25, 0.75);
          c.ok(a.x === 0.25 && a.y === 0.75, 'a legal drop lands as given');
          runner.setTokenPosition(a.id, 4.2, -3);
          c.ok(a.x === 1 && a.y === 0, 'an off-map drop is clamped to the edge',
            `${a.x},${a.y}`);

          const snap = runner.snapshot();
          c.ok(snap.combatants[0].x === 1 && snap.combatants[0].y === 0,
            'positions travel with the snapshot');
          c.ok(!('x' in (snap.combatants[1] || {}))
            || snap.combatants[1].x === undefined,
          'an unplaced fighter carries no position at all');

          // A record from before the board existed adopts cleanly.
          runner.reset();
          runner.adopt({ combatants: [
            { id: 'c1', kind: 'pc', name: 'P', hp: 9, hpMax: 9 }],
          round: 2, turn: 0, started: true });
          c.ok(runner.state.combatants[0].x === undefined,
            'legacy records stay unplaced rather than inventing a spot');

          // Mid-fight reinforcements append - whoever was acting keeps
          // acting, whatever arrives through the ambush drawer.
          runner.reset();
          runner.addMonsters(goblin, 2);
          runner.state.started = true;
          runner.state.turn = 1;
          const acting = runner.state.combatants[1].id;
          runner.addMonsters(goblin, 3);
          c.eq(runner.state.combatants[runner.state.turn].id, acting,
            'the active combatant is unchanged by a deploy');
          c.eq(runner.state.combatants.length, 5, 'and everyone arrived');
          runner.reset();
        },
      },
      {
        id: 'adopt_keeps_ids_unique',
        title: 'Adding to an adopted fight does not collide with what arrived',
        run(c, { dm, monsters }) {
          c.feature('shared', 'encounter');
          const runner = dm.runner;
          runner.reset();
          runner.addMonsters(monsters[0], 3);
          const snap = runner.snapshot();
          const arrived = snap.combatants.map((x) => x.id);

          // Simulate a DM reloading: fresh module state, then adopt.
          runner.reset();
          runner.adopt(snap);
          runner.addMonsters(monsters[1] || monsters[0], 1);
          const ids = runner.state.combatants.map((x) => x.id);
          c.eq(new Set(ids).size, ids.length,
            'every combatant still has its own id', ids.join(','));
          c.ok(!arrived.includes(ids[ids.length - 1]),
            'the newcomer did not take an id that was already in the fight');
          runner.reset();
        },
      },
      {
        id: 'monster_hp_is_withheld_not_merely_undrawn',
        title: 'A player is not sent the numbers the DM is hiding',
        async run(c, { table }) {
          c.feature('shared', 'encounter', 'security');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          const fight = {
            id: 'current', round: 2, turn: 0, started: true,
            showMonsterHp: false,
            combatants: [
              { id: 'c1', kind: 'pc', characterId: 'kim-1', name: 'Kim',
                ac: 16, hp: 22, hpMax: 30, init: 18 },
              { id: 'c2', kind: 'monster', name: 'Ogre',
                ac: 11, hp: 13, hpMax: 59, temp: 4, init: 9 },
            ],
          };
          await table.put('encounters', 'current', fight, dm.token);

          const asDm = await table.get('encounters', 'current', dm.token);
          c.eq(asDm.combatants[1].hp, 13, 'the DM still sees the real number');

          const asPlayer = await table.get('encounters', 'current', kim.token);
          const ogre = asPlayer.combatants.find((x) => x.name === 'Ogre');
          c.ok(!!ogre, 'the player still sees the monster is there');
          c.eq(ogre?.hp, undefined, 'but not its hit points');
          c.eq(ogre?.hpMax, undefined, 'nor its maximum');
          c.eq(ogre?.temp, undefined, 'nor its temporary hit points');
          c.eq(ogre?.band, 'bloodied', 'only how hurt it looks');

          // The point of doing this on the server. A UI that merely declines
          // to draw the number leaves it sitting in the payload, where the
          // network tab shows it to anyone curious. Scoped to the combatants:
          // the record also carries updatedAt, and at minute or second 59 the
          // TIMESTAMP contains "59" - this check failed on the clock once.
          const wire = JSON.stringify(asPlayer.combatants);
          c.ok(!wire.includes('59'),
            'the hidden number is nowhere in the combatants sent', wire.slice(0, 200));

          // Player characters keep their numbers: everyone at a real table can
          // see their own sheet and says "I'm on 22" out loud.
          const me = asPlayer.combatants.find((x) => x.kind === 'pc');
          c.eq(me?.hp, 22, 'player characters keep their hit points');

          await table.del('encounters', 'current', dm.token);
          await table.close();
        },
      },
      {
        id: 'only_the_dm_spends_the_key',
        title: 'A player at the table cannot spend the API key of the DM',
        why: 'These were the only POST routes in the server with no guard of any kind. '
           + 'Every other privileged route checks a token; /api/llm, /api/image and '
           + '/api/sfx checked nothing, so under --lan any phone at the table could run '
           + 'up a bill on the key belonging to the DM. A cost you cannot cap is a cost '
           + 'you cannot quote, which '
           + 'makes this a prerequisite for the price list rather than a nicety.',
        async run(c, { table }) {
          c.feature('connectors', 'permissions', 'security', 'cost');
          await table.close();

          // Solo: no table, and the request comes from the machine running
          // the server. It must go THROUGH - a 502 for 'no model' is the
          // gate letting it past, which is what solo play needs.
          const solo = await table.llm({ prompt: 'hi', capability: 'npc_voice' });
          c.ok(solo.status !== 401 && solo.status !== 403,
            'with no table open, this machine may still use a connector',
            String(solo.status));

          const opened = await table.open('Gym DM');
          const joined = await table.join(opened.code, 'Kim');

          const asPlayer = await table.llm({ prompt: 'hi' }, joined.token);
          c.eq(asPlayer.status, 403, 'a seated player is refused');
          const asNobody = await table.llm({ prompt: 'hi' });
          c.eq(asNobody.status, 401,
            'and a browser with no seat is refused too');

          const asDm = await table.llm({ prompt: 'hi' }, opened.token);
          c.ok(asDm.status !== 401 && asDm.status !== 403,
            'the DM gets through', String(asDm.status));

          // The privacy rule, enforced rather than promised. A capability
          // carrying the user's own writing is local-only, so with no local
          // model it must REFUSE - never quietly reach for a hosted one.
          const userContent = await table.llm(
            { prompt: 'summarise', capability: 'session_recap' }, opened.token);
          c.ok(!userContent.body.ok,
            'a capability carrying your own writing does not just go anywhere');
          c.ok(/local model/i.test(String(userContent.body.error || '')),
            'and says why, naming the local-model rule',
            String(userContent.body.error).slice(0, 80));

          // An unclamped completion length is how one call becomes a bill.
          // It must be accepted and clamped, not honoured and not rejected.
          const huge = await table.llm(
            { prompt: 'hi', maxTokens: 999999 }, opened.token);
          c.ok(huge.status !== 500,
            'an absurd maxTokens is clamped rather than crashing the server',
            String(huge.status));

          // A capability id nobody has heard of used to be the MOST permissive
          // path in the file: no row means no contentClass, so a misspelt
          // session_recap would have been treated as carrying nothing. A
          // safety rule a typo can switch off is not a safety rule.
          const typo = await table.llm(
            { prompt: 'hi', capability: 'sesion_recap' }, opened.token);
          c.eq(typo.status, 400,
            'a capability that is not in the catalogue is refused, not assumed harmless');
          await table.close();
        },
      },
      {
        id: 'only_the_dm_starts_the_session',
        title: 'The lobby latch belongs to the DM, and a player cannot touch it',
        why: 'Starting drags every seat out of the lobby at once. If a player '
           + 'could flip it they could yank four other phones onto their '
           + 'character sheets mid-sentence, or shove everyone back into the '
           + 'queue in the middle of a fight. Same reasoning as the forge: '
           + 'close has a local-machine hatch for disaster recovery, start '
           + 'deliberately has none.',
        async run(c, { table }) {
          c.feature('table', 'lobby', 'permissions', 'security');
          await table.close();

          const opened = await table.open('Gym DM');
          const dm = opened.token;
          c.ok(Boolean(dm), 'the table opened');

          // A fresh table has NOT started: gathering is the resting state,
          // or everyone would boot straight past the lobby they came for.
          const fresh = await table.status(dm);
          c.eq(fresh.body.started, false, 'a new table has not started');

          const joined = await table.join(opened.code, 'Kim');
          const player = joined.token;
          c.ok(Boolean(player), 'a player joined');

          // The refusal, over HTTP. Hiding the button proves nothing.
          const forged = await table.start(true, player);
          c.eq(forged.status, 403, 'a player cannot start the session');
          const unseated = await table.start(true, null);
          c.ok(unseated.status === 401 || unseated.status === 403,
            'and neither can a browser with no seat at all',
            String(unseated.status));
          c.eq((await table.status(dm)).body.started, false,
            'so it is still not started');

          // The DM can, and every seat can SEE it - the flag is public
          // state, because a player screen has to act on it.
          c.eq((await table.start(true, dm)).body.started, true,
            'the DM starts it');
          c.eq((await table.status(player)).body.started, true,
            'and the player receives that, which is what leaves the queue');

          // Reversible: a DM who started by accident is not stuck.
          c.eq((await table.start(false, dm)).body.started, false,
            'the DM can send everyone back to the lobby');

          // Closing forgets it, so the next table starts by gathering.
          await table.start(true, dm);
          await table.close();
          const after = await table.open('Gym DM 2');
          c.eq((await table.status(after.token)).body.started, false,
            'a NEW table has not inherited the previous start');
          await table.close();
        },
      },
      {
        id: 'table_carries_campaign',
        title: 'The table says what the room is playing, to every seat and to nobody else',
        why: 'Before this, "which campaign" was a per-browser answer - an '
           + 'active flag plus localStorage - so the session itself never '
           + 'knew, and a player queueing in the lobby could not be told what '
           + 'they were queueing for. The fields are id and display name '
           + 'ONLY: the campaign record itself stays behind redact_campaign, '
           + 'and a pickup game that names no campaign is a way to play, not '
           + 'a validation error.',
        async run(c, { table }) {
          c.feature('table', 'lobby', 'campaign');
          await table.close();

          const opened = await table.open('Gym DM', {
            campaignId: 'camp-gym-probe', campaignName: 'Gym Campaign',
          });
          c.ok(Boolean(opened.token), 'the table opened with a campaign named');

          const dm = await table.status(opened.token);
          c.eq(dm.body.campaignId, 'camp-gym-probe', 'the DM sees the id');
          c.eq(dm.body.campaignName, 'Gym Campaign', 'and the name');

          // Public like started/forgeOpen: the player's queue renders it.
          const joined = await table.join(opened.code, 'Kim');
          const player = await table.status(joined.token);
          c.eq(player.body.campaignName, 'Gym Campaign',
            'a seated player is told what the room is playing');
          const nobody = await table.status(null);
          c.eq([nobody.body.campaignName, nobody.body.campaignId], [null, null],
            'and whoever has not joined is not: neither its name nor its id');

          // Only the two display fields ride along. The record itself keeps
          // going through redact_campaign like always.
          c.ok(!('campaign' in player.body) && !('lore' in player.body),
            'and nothing else campaign-shaped rides the table status');

          // A hostile id is dropped rather than stored: the field becomes
          // part of a record other seats read.
          await table.close();
          const nasty = await table.open('Gym DM', {
            campaignId: '../../etc/passwd', campaignName: 'Nasty',
          });
          c.eq((await table.status(nasty.token)).body.campaignId, null,
            'an id that could escape the data directory is refused');

          // A pickup game: no campaign, no complaint, nulls all the way.
          await table.close();
          const pickup = await table.open('Gym DM');
          const st = await table.status(pickup.token);
          c.eq(st.body.campaignId, null, 'a pickup game carries no id');
          c.eq(st.body.campaignName, null, 'and no name');

          // The closed-table shape is unchanged: still no code key at rest.
          await table.close();
          const closed = await table.status(null);
          c.ok(!('code' in closed.body),
            'a closed table still never carries the code');
        },
      },
      {
        id: 'not_joined_is_not_privileged',
        title: 'A browser that never joined sees a player\'s view, not the DM\'s',
        why: 'Found at a real table: whoami() answers None BOTH for "no table, '
           + 'nobody to hide from" and for "a table is open and you are not '
           + 'seated". The redactors see only a profile and read None as the '
           + 'first, so any unjoined device on the wifi was handed monster hit '
           + 'points, agendas, lore, prepared encounters and secret clocks.',
        async run(c, { table }) {
          c.feature('shared', 'security', 'permissions');
          await table.close();

          const fight = {
            id: 'current', round: 1, turn: 0, started: true,
            showMonsterHp: false,
            combatants: [{ id: 'c1', kind: 'monster', name: 'Ogre',
              ac: 11, hp: 13, hpMax: 59 }],
          };
          const camp = { id: 'gym-unseated-camp', name: 'Unseated Vale',
            day: 3, seed: 11, regions: [], lore: ['LOREONLYTHEDMSEES'],
            factions: [{ id: 'f1', name: 'The Hand', standing: 0,
              public: true, agenda: 'AGENDAONLYTHEDMSEES' }],
            encounterTemplates: [{ id: 't1', name: 'TEMPLATEONLYTHEDMSEES',
              monsters: [] }],
            clocks: [{ id: 'k1', label: 'CLOCKONLYTHEDMSEES', size: 4,
              filled: 1, public: false }] };

          // Solo first: with NO table open, a tokenless read is the whole
          // record. This half is the reason the bug existed - it must stay
          // true, or the fix has broken playing alone.
          await table.put('encounters', 'current', fight, null);
          await table.put('campaigns', camp.id, camp, null);
          const soloEnc = await table.get('encounters', 'current', null);
          const soloCamp = await table.get('campaigns', camp.id, null);
          c.eq(soloEnc.combatants[0].hp, 13,
            'no table open: the record is whole, solo play untouched');
          c.ok(JSON.stringify(soloCamp).includes('AGENDAONLYTHEDMSEES'),
            'and the campaign keeps its secrets for its only reader');

          // Now open a table and ask again with no token at all.
          const dm = await table.open('Gym DM');
          const anonEnc = await table.get('encounters', 'current', null);
          const ogre = anonEnc.combatants[0];
          c.eq(ogre.hp, undefined,
            'table open + no seat: monster hit points are withheld');
          c.eq(ogre.band, 'bloodied', 'a band goes over the wire instead');

          const anonCamp = JSON.stringify(
            await table.get('campaigns', camp.id, null));
          c.ok(!anonCamp.includes('AGENDAONLYTHEDMSEES'),
            'faction agendas are withheld too');
          c.ok(!anonCamp.includes('LOREONLYTHEDMSEES'), 'and the lore');
          c.ok(!anonCamp.includes('TEMPLATEONLYTHEDMSEES'),
            'and the prepared encounters');
          c.ok(!anonCamp.includes('CLOCKONLYTHEDMSEES'),
            'and the secret clocks');

          // The list route reads the same files; it was missed once before.
          const anonList = JSON.stringify(
            (await table.get('campaigns', '', null)) || '');
          const listRaw = await fetch('/api/campaigns').then((r) => r.text());
          c.ok(!listRaw.includes('AGENDAONLYTHEDMSEES')
            && !listRaw.includes('CLOCKONLYTHEDMSEES'),
          'on the list route as well as the single one',
          anonList.slice(0, 40));

          // And the DM still sees everything - least privilege for the
          // unseated must not become least privilege for everyone.
          const asDm = JSON.stringify(
            await table.get('campaigns', camp.id, dm.token));
          c.ok(asDm.includes('AGENDAONLYTHEDMSEES')
            && asDm.includes('CLOCKONLYTHEDMSEES'),
          'while the DM still sees the whole record');

          await table.close();
          await table.del('encounters', 'current', null);
          await table.del('campaigns', camp.id, null);
        },
      },
      {
        id: 'the_dm_can_open_the_numbers',
        title: 'Turning enemy HP on actually sends it',
        async run(c, { table }) {
          c.feature('shared', 'encounter');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          const body = (show) => ({ id: 'current', started: true, showMonsterHp: show,
            combatants: [{ id: 'c1', kind: 'monster', name: 'Ogre',
              ac: 11, hp: 13, hpMax: 59 }] });

          await table.put('encounters', 'current', body(false), dm.token);
          const hidden = await table.get('encounters', 'current', kim.token);
          c.eq(hidden.combatants[0].hp, undefined, 'hidden by default');

          await table.put('encounters', 'current', body(true), dm.token);
          const shown = await table.get('encounters', 'current', kim.token);
          c.eq(shown.combatants[0].hp, 13, 'and shown once the DM says so');
          c.eq(shown.combatants[0].hpMax, 59, 'maximum included');
          c.eq(shown.combatants[0].band, undefined,
            'with no band, because the number is the better answer');

          await table.del('encounters', 'current', dm.token);
          await table.close();
        },
      },
      {
        id: 'the_log_is_redacted_like_everything_else',
        title: 'The DM\'s prep does not travel in the shared event log',
        async run(c, { table }) {
          c.feature('shared', 'events', 'permissions');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          // One secret clock and one public one, one secret faction.
          await table.put('campaigns', 'gym-leak', {
            id: 'gym-leak', name: 'Leak', day: 1,
            clocks: [
              { id: 'k-secret', label: 'CLOCKONLYTHEDMSEES', size: 6, filled: 5, public: false },
              { id: 'k-open', label: 'Harvest festival', size: 4, filled: 1, public: true },
            ],
            factions: [
              { id: 'g-secret', name: 'FACTIONONLYTHEDMSEES', standing: -3, public: false },
            ],
          }, dm.token);

          const stamp = `gym-leak-${Date.now()}`;
          await table.logEvents([
            // summary is where describe() bakes payload text, and a fix that
            // only cleans the payload leaves the secret in the next field.
            { id: `${stamp}-1`, type: 'clock_advanced', cat: 'world',
              campaignId: 'gym-leak', summary: 'CLOCKONLYTHEDMSEES struck',
              payload: { clockId: 'k-secret', filled: 6, size: 6, struck: true } },
            { id: `${stamp}-2`, type: 'clock_advanced', cat: 'world',
              campaignId: 'gym-leak', summary: 'A clock struck',
              payload: { clockId: 'k-open', filled: 4, size: 4, struck: true } },
            { id: `${stamp}-3`, type: 'faction_standing', cat: 'world',
              campaignId: 'gym-leak', summary: 'FACTIONONLYTHEDMSEES: standing -3',
              payload: { factionId: 'g-secret', value: -3 } },
            { id: `${stamp}-4`, type: 'section_filed', cat: 'world',
              campaignId: 'gym-leak', summary: 'LOREONLYTHEDMSEES filed as lore',
              payload: { title: 'LOREONLYTHEDMSEES', as: 'lore' } },
            { id: `${stamp}-5`, type: 'encounter_start', cat: 'combat',
              campaignId: 'gym-leak', summary: 'A fight began',
              payload: { name: 'AMBUSHONLYTHEDMSEES', combatants: ['Lich', 'Goblin'] } },
          ], dm.token);

          const mine = await table.events('limit=2000&campaign=gym-leak', kim.token);
          const seen = JSON.stringify(mine.body);
          for (const secret of ['CLOCKONLYTHEDMSEES', 'FACTIONONLYTHEDMSEES',
            'LOREONLYTHEDMSEES', 'AMBUSHONLYTHEDMSEES', 'Lich']) {
            c.ok(!seen.includes(secret), `${secret} never reaches a player`);
          }
          // Scope the COUNTS to this run. The log is append-only and
          // outlives the run that wrote it, so a second pass over the same
          // instance sees both sets and "expected 1, got 2" - the same trap
          // that made the dice rail open on last session's dice.
          const ours = (mine.body || [])
            .filter((e) => String(e.id || '').startsWith(stamp));
          const kinds = ours.map((e) => e.type);
          c.eq(kinds.filter((k) => k === 'clock_advanced').length, 1,
            'the public clock survives and the secret one is absent, '
            + 'not merely blanked', kinds.join(','));
          const fight = ours.find((e) => e.type === 'encounter_start');
          c.eq(fight?.payload?.combatants, 2,
            'a roster becomes a count', JSON.stringify(fight?.payload));

          // The DM is the one person allowed to know.
          const theirs = await table.events('limit=2000&campaign=gym-leak', dm.token);
          const dmSaw = JSON.stringify(theirs.body);
          c.ok(dmSaw.includes('FACTIONONLYTHEDMSEES')
            && dmSaw.includes('LOREONLYTHEDMSEES')
            && dmSaw.includes('AMBUSHONLYTHEDMSEES'),
          'while the DM still sees all of it');

          await table.del('campaigns', 'gym-leak', dm.token);
          await table.close();
        },
      },
      {
        id: 'only_the_dm_authors_the_world',
        title: 'A player cannot forge what the world did',
        async run(c, { table }) {
          c.feature('shared', 'events', 'permissions');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          // `cat` arrives in the request body, so it is worth nothing - the
          // server judges the TYPE against its own list.
          const forged = await table.logEvents([{
            id: `gym-forge-${Date.now()}`, type: 'clock_advanced',
            cat: 'journal', payload: { clockId: 'k-secret' },
          }], kim.token);
          c.eq(forged.status, 403,
            'a player forging a clock strike is refused, whatever cat says',
            JSON.stringify(forged.body).slice(0, 90));

          // Their own play still lands - rp.js depends on exactly this.
          const beat = await table.logEvents([{
            id: `gym-beat-${Date.now()}`, type: 'npc_met', cat: 'rp',
            payload: { name: 'Harbourmaster' },
          }], kim.token);
          c.eq(beat.status, 200, 'but their own roleplay beat still lands');

          const world = await table.logEvents([{
            id: `gym-dm-${Date.now()}`, type: 'day_advanced', cat: 'world',
            payload: { day: 2 },
          }], dm.token);
          c.eq(world.status, 200, 'and the DM still authors the world');
          await table.close();
        },
      },
      {
        id: 'bands_agree_across_the_wire',
        title: 'The server and the client draw the same line at bloodied',
        async run(c, { table, dm }) {
          c.feature('shared', 'encounter');
          await table.close();
          const host = await table.open('Gym DM');
          const kim = await table.join(host.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }

          // The band lives in two places - hp_band() in tools/table.py decides
          // what a player receives, band() in runner.js lets the DM preview it.
          // Two implementations of one rule drift; this is what stops them.
          // An EVEN maximum, so "exactly half" is a real value. The first
          // version of this used 30/59 and called it half - it is 50.8%, and
          // the assertion failed while both implementations agreed perfectly.
          const cases = [
            { hp: 60, hpMax: 60 }, { hp: 59, hpMax: 60 },
            { hp: 30, hpMax: 60 }, { hp: 29, hpMax: 60 },
            { hp: 1, hpMax: 60 }, { hp: 0, hpMax: 60 },
            { hp: 7, hpMax: 7 }, { hp: 4, hpMax: 7 },
          ];
          await table.put('encounters', 'current', {
            id: 'current',
            started: true,
            showMonsterHp: false,
            combatants: cases.map((x, i) => ({
              id: `c${i}`, kind: 'monster', name: `M${i}`, ac: 10, ...x })),
          }, host.token);

          const asPlayer = await table.get('encounters', 'current', kim.token);
          for (const [i, x] of cases.entries()) {
            const fromServer = asPlayer.combatants[i].band;
            const fromClient = dm.runner.band(x);
            c.eq(fromServer, fromClient,
              `${x.hp}/${x.hpMax} is "${fromClient}" on both sides`);
          }
          // And that the boundary is where 5e puts it, not one off it.
          c.eq(asPlayer.combatants[2].band, 'bloodied', 'exactly half is bloodied');
          c.eq(asPlayer.combatants[1].band, 'hurt', 'just below full is only hurt');

          await table.del('encounters', 'current', host.token);
          await table.close();
        },
      },
      {
        id: 'silence_is_not_a_closed_table',
        title: 'A table that did not answer is still open; only the server closes it',
        why: 'One lost request read as "the table was closed", and the DM lost '
           + 'the fight controls in the middle of a fight.',
        async run(c, { table, session }) {
          c.feature('shared', 'session');
          const real = window.fetch;
          const answers = async (fn) => {
            window.fetch = async (u, ...rest) => (String(u).endsWith('/api/table')
              ? fn() : real(u, ...rest));
            try { await session.refresh(); } finally { window.fetch = real; }
          };
          await table.close();
          await table.open();
          try {
            await session.refresh();
            c.ok(session.isOpen(), 'the table is open');
            await answers(() => { throw new TypeError('the wifi went away'); });
            c.ok(session.isOpen(), 'a lost request leaves it open');
            await answers(() => new Response('oops', { status: 503 }));
            c.ok(session.isOpen(), 'and so does a server in trouble');
            await answers(() => new Response('<p>Sign in to this wifi</p>', { status: 200 }));
            c.ok(session.isOpen(), 'and a page that is not an answer');
          } finally {
            await table.close();
            await session.refresh();
          }
          c.ok(!session.isOpen(), 'the server saying so closes it');
        },
      },
      {
        id: 'solo_never_publishes',
        title: 'A solo DM never touches the network',
        async run(c, { table, dm }) {
          c.feature('shared', 'encounter');
          await table.close();
          const runner = dm.runner;
          runner.reset();

          c.ok(!runner.isShared(),
            'with no table open the encounter is not shared');
          const out = await runner.publish();
          c.ok(out.skipped, 'publishing is skipped rather than attempted');
          c.eq(await runner.pull(), null, 'and there is nothing to pull');

          // The promise the runner has always made: an encounter is scratch.
          runner.reset();
          c.eq(runner.state.combatants.length, 0, 'reset still clears it');
        },
      },
    ],
  },

  /* ---------------- cross-engine agreement ------------------------- */
  {
    id: 'agreement',
    title: 'One engine, not two',
    why: 'The app and the simulator must agree. The whole premise is that the '
       + 'sheet you print and the numbers we measure come from the same code.',
    scenarios: [
      {
        id: 'hp_agreement',
        title: 'App and simulator compute the same hit points',
        async run(c, { sources, sim }) {
          c.feature('agreement', 'hp');
          // Worked out by hand, because both now ask the same function. The
          // standard array puts 14 in Constitution for all of these.
          for (const [cls, level, hp] of [['fighter', 1, 12], ['fighter', 10, 84],
            ['wizard', 5, 32], ['barbarian', 19, 176], ['barbarian', 20, 225], ['rogue', 13, 94]]) {
            const ch = sim.makeCharacter(cls, null, level, sources);
            const d = derive(ch, sources);
            c.eq([d.hp.max, ch.hp.max, ch.hp.current], [hp, hp, hp], `${cls} L${level}: ${hp} in both, and at full`);
          }
        },
      },
      {
        id: 'attack_agreement',
        title: 'Attack bonuses match between sheet and simulation',
        async run(c, { sources, sim }) {
          c.feature('agreement', 'attacks');
          const ch = sim.makeCharacter('fighter', null, 5, sources);
          const d = derive(ch, sources);
          c.ok(d.attacks.length > 0, 'a simulated fighter has an attack');
          for (const a of d.attacks) {
            c.ok(Number.isFinite(a.attackBonus),
              `${a.name} has a finite attack bonus`);
          }
        },
      },
    ],
  },

  /* ---------------- the modules no suite imported ------------------ */
  //
  // Found by the coverage audit: each of these is pure enough to grade in a
  // function call, and until now could only fail through a UI journey - the
  // slowest and coarsest place to find out, and the one that names a screen
  // rather than the rule that broke.
  {
    id: 'changefeed_client',
    title: 'The client side of the change feed',
    why: 'The server says WHAT changed; this module decides what a screen is '
       + 'told. Three rules live here and each has a failure that looks like '
       + 'health: an echo of your own write re-renders Build under your '
       + 'cursor, a revision that went backwards is a restart nobody noticed, '
       + 'and a gap that only reaches the subscribers who asked for that kind '
       + 'leaves the others believing they are current.',
    scenarios: [
      {
        id: 'feed_drops_echoes_and_routes_by_kind',
        title: 'A subscriber hears about its kinds, and never about itself',
        async run(c, { live, clientId }) {
          c.feature('live', 'changes');
          const heard = [];
          const un = live.subscribe(['characters'], (m) => heard.push(m));
          try {
            const base = live.status().rev + 10;
            live.apply({ rev: base, changes: [{ rev: base, kind: 'campaigns', id: 'x', by: 'tab-9' }] });
            c.eq(heard.length, 0, 'a kind not subscribed to is not delivered');
            live.apply({ rev: base + 1,
              changes: [{ rev: base + 1, kind: 'characters', id: 'kim', by: 'tab-9' }] });
            c.eq(heard.length, 1, 'a subscribed kind is');
            c.eq(heard[0]?.changes?.[0]?.id, 'kim', 'with the change itself');
            c.eq(heard[0]?.gap, false, 'and no gap');
            live.apply({ rev: base + 2,
              changes: [{ rev: base + 2, kind: 'characters', id: 'kim', by: clientId }] });
            c.eq(heard.length, 1, 'the echo of this tab\'s own write is dropped');
            c.eq(live.status().rev, base + 2, 'but the revision still advances past it');
          } finally { un(); }
        },
      },
      {
        id: 'feed_treats_a_rewind_as_a_gap',
        title: 'A revision that went backwards is a gap, and a gap reaches everyone',
        async run(c, { live }) {
          c.feature('live', 'changes');
          const narrow = [];
          const wide = [];
          const un1 = live.subscribe(['maps'], (m) => narrow.push(m));
          const un2 = live.subscribe(null, (m) => wide.push(m));
          try {
            const base = live.status().rev + 10;
            live.apply({ rev: base, changes: [] });
            c.eq(narrow.length + wide.length, 0, 'nothing changed, nobody is told');
            // The server restarted: its counter reset below ours.
            live.apply({ rev: 1, changes: [] });
            c.eq(narrow.length, 1, 'a rewind reaches a subscriber that asked for other kinds');
            c.eq(narrow[0]?.gap, true, 'as a gap');
            c.eq(wide[0]?.gap, true, 'and the catch-all subscriber too');
            c.eq(live.status().rev, 1, 'and we now believe the server\'s number, not ours');
            // A gap the server reports outright, with a change of an
            // unsubscribed kind riding along.
            live.apply({ rev: 5, gap: true,
              changes: [{ rev: 5, kind: 'campaigns', id: 'c', by: 'tab-2' }] });
            c.eq(narrow.length, 2, 'a reported gap is delivered whatever the kinds');
            c.eq(narrow[1]?.changes?.length, 1,
              'with everything the server sent, unfiltered - a partial list is worse than none');
          } finally { un1(); un2(); }
        },
      },
      {
        id: 'feed_notices_a_restart_and_asks_from_here',
        title: 'A restart is a gap whatever the number, and a new stream asks from now',
        async run(c) {
          c.feature('live', 'changes');
          // A copy of the module, so the app's own feed is not disturbed.
          const feed = await import('../core/live.js?gym=restart');
          const real = { ES: globalThis.EventSource, fetch: globalThis.fetch };
          const streams = [];
          globalThis.EventSource = class {
            constructor(url) { this.url = url; this.readyState = 0; streams.push(this); }
            close() { this.readyState = 2; }
          };
          globalThis.EventSource.CLOSED = 2;
          globalThis.fetch = async (url, ...more) => (/\/api\/(changes|health)/.test(url)
            ? new Response(JSON.stringify({ rev: 7, run: 'one', changes: [] })) : real.fetch(url, ...more));
          const heard = [];
          const say = (stream, what) => stream.onmessage({ data: JSON.stringify(what) });
          const next = async (n) => {
            for (let i = 0; i < 100 && streams.length < n; i += 1) await new Promise((r) => { setTimeout(r, 5); });
            return streams.length;
          };
          try {
            await feed.start({ shared: true });
            feed.subscribe(null, (m) => heard.push(m));
            const { CLIENT_ID } = await import('../core/db.js');
            c.eq(new URL(streams[0].url).search, `?since=7&run=one&client=${CLIENT_ID}`, 'the first stream says where and in which run');
            streams[0].onopen();
            say(streams[0], { type: 'hello', run: 'one', rev: 7, changes: [] });
            for (let i = 0; i < 600; i += 1) say(streams[0], { type: 'change', run: 'one', rev: 8 + i, changes: [] });
            say(streams[0], { type: 'bye', rev: 607 });
            c.eq(await next(2), 2, 'a stream that says goodbye is followed by another');
            c.eq(streams[0].readyState, 2, 'and not by one of the browser\'s own, with its old address');
            c.eq(new URL(streams[1].url).search, `?since=607&run=one&client=${CLIENT_ID}`, 'which asks from here, not from the page load');
            streams[1].onopen();
            say(streams[1], { type: 'hello', run: 'one', rev: 607, changes: [] });
            c.eq(heard.length, 0, 'so a quiet reconnect reads nothing');
            say(streams[1], { type: 'change', run: 'two', rev: 900, changes: [] });
            c.eq([heard.length, heard[0]?.gap], [1, true], 'another run is a gap, though the number only grew');
            c.eq(feed.status().rev, 900, 'and its count is ours now');
            say(streams[1], { type: 'change', run: 'two', rev: 901, changes: [] });
            c.eq(heard.length, 1, 'said once');
            streams[1].onerror();
            c.eq([streams[1].readyState, feed.status().mode], [2, 'poll'], 'a broken stream is closed and polling takes over');
          } finally {
            feed.stop();
            globalThis.EventSource = real.ES;
            globalThis.fetch = real.fetch;
          }
        },
      },
      {
        id: 'feed_subscribers_are_isolated',
        title: 'One subscriber throwing does not silence the next',
        async run(c, { live }) {
          c.feature('live');
          const heard = [];
          const un1 = live.subscribe(null, () => { throw new Error('bad subscriber'); });
          const un2 = live.subscribe(null, (m) => heard.push(m));
          try {
            const base = live.status().rev + 10;
            live.apply({ rev: base, changes: [{ rev: base, kind: 'npcs', id: 'n', by: 'tab-3' }] });
            c.eq(heard.length, 1, 'the second subscriber was still told');
          } finally { un1(); un2(); }
          c.ok(typeof live.serverReachable() === 'boolean', 'reachability is a boolean');
          c.ok(['off', 'poll', 'stream'].includes(live.status().mode),
            'the mode is one of the three', live.status().mode);
        },
      },
    ],
  },
  {
    id: 'store',
    title: 'The state store and its DOM helpers',
    why: 'Every screen renders from setState and every ingested string goes '
       + 'through esc() before it touches innerHTML. A store that notifies on '
       + 'an unchanged key re-renders the sheet on every toast; an escape '
       + 'that misses a quote is how homebrew text becomes script.',
    scenarios: [
      {
        id: 'store_notifies_only_what_changed',
        title: 'Listeners hear about the keys that changed, and only those',
        async run(c, { store }) {
          c.feature('store');
          const before = store.getState();
          const toastHeard = [];
          const anyHeard = [];
          const unA = store.watch('toast', (s) => toastHeard.push(s.toast));
          const unB = store.subscribe(() => anyHeard.push(1));
          try {
            store.setState({ toast: { message: 'gym', kind: 'info', at: 1 } });
            c.eq(toastHeard.length, 1, 'a key watcher hears its key change');
            c.eq(anyHeard.length, 1, 'and the catch-all hears once');
            store.setState({ toast: store.getState().toast });
            c.eq(anyHeard.length, 1, 'the same value again is not a change');
            store.setState((s) => ({ toast: s.toast ? null : 1 }));
            c.eq(toastHeard.length, 2, 'a functional patch is applied and heard');
            c.eq(store.getState().toast, null, 'and landed');
            store.setState(null);
            c.eq(anyHeard.length, 2, 'a null patch is a no-op');
          } finally {
            unA(); unB();
            store.setState({ toast: before.toast });
          }
        },
      },
      {
        id: 'store_listener_isolation',
        title: 'A listener that throws does not stop the others',
        async run(c, { store }) {
          c.feature('store');
          const before = store.getState();
          const heard = [];
          const un1 = store.watch('toast', () => { throw new Error('bad listener'); });
          const un2 = store.watch('toast', () => heard.push(1));
          const quiet = console.error;
          console.error = () => {};
          try {
            store.setState({ toast: { message: 'x', kind: 'info', at: 2 } });
            c.eq(heard.length, 1, 'the second listener still ran');
            c.eq(store.getState().toast?.message, 'x', 'and the state change itself landed');
          } finally {
            console.error = quiet;
            un1(); un2();
            store.setState({ toast: before.toast });
          }
        },
      },
      {
        id: 'store_escapes_before_marking_up',
        title: 'Ingested text cannot become markup',
        async run(c, { store }) {
          c.feature('store', 'security');
          const hostile = '<img src=x onerror=alert(1)> & "quotes" \'apos\'';
          c.eq(store.esc(hostile),
            '&lt;img src=x onerror=alert(1)&gt; &amp; &quot;quotes&quot; &#39;apos&#39;',
            'every one of the five characters is escaped');
          const html = store.md(`**Bold** and _italic_\n\n${hostile}`);
          c.ok(html.includes('<strong>Bold</strong>') && html.includes('<em>italic</em>'),
            'the trusted subset renders');
          c.ok(!/<img/.test(html) && /&lt;img src=x onerror=alert\(1\)&gt;/.test(html),
            'and the hostile text is text', html.slice(0, 80));
          c.eq((html.match(/<p>/g) || []).length, 2, 'a blank line is a paragraph');
          c.eq(store.md('**_Term._** rest'), '<p><strong class="term">Term.</strong> rest</p>',
            'the compendium\'s bold-italic term form');
          c.eq(store.esc(null), '', 'null escapes to nothing');
          c.eq(store.sign(3), '+3', 'signed positive');
          c.eq(store.sign(-1), '-1', 'signed negative');
          c.eq(store.sign(0), '+0', 'zero is +0');
        },
      },
      {
        id: 'a_redraw_keeps_what_you_are_doing',
        title: 'Rebuilding a screen keeps the half-typed field, the cursor and the folds',
        why: 'IDEA-5: another player\'s roll emptied the DM\'s monster search. '
           + 'Fields opt in by key; one that still holds what it was built '
           + 'with is not carried, so an action that uses a field up only '
           + 'has to put it back.',
        async run(c, { store }) {
          c.feature('store', 'redraw');
          const root = document.createElement('div');
          document.body.append(root);
          let heard = 0;
          const paint = (hp = '15') => {
            root.innerHTML = '';
            const search = store.el('input', { type: 'text', 'data-keep': 'search' });
            search.addEventListener('input', () => { heard += 1; });
            root.append(search,
              store.el('input', { type: 'number', value: hp, 'data-keep': 'hp' }),
              store.el('select', { 'data-keep': 'type' },
                store.el('option', { value: '' }, 'untyped'),
                store.el('option', { value: 'fire' }, 'fire')),
              store.el('details', { open: true, 'data-keep': 'fold', 'data-opened': 'true' }),
              store.el('input', { type: 'text', class: 'loose' }));
          };
          const q = (s) => root.querySelector(s);
          try {
            paint();
            q('[data-keep=search]').value = 'drag';
            q('[data-keep=search]').focus();
            q('[data-keep=search]').setSelectionRange(2, 2);
            q('[data-keep=type]').value = 'fire';
            q('[data-keep=fold]').open = false;
            q('.loose').value = 'gone';
            store.keeping(root, () => paint('20'));
            c.eq(q('[data-keep=search]').value, 'drag', 'the half-typed search is still there');
            c.eq(heard, 1, 'and was told, so its results come back');
            c.ok(document.activeElement === q('[data-keep=search]'), 'it still has the focus');
            c.eq(q('[data-keep=search]').selectionStart, 2, 'with the cursor where it was');
            c.eq(q('[data-keep=type]').value, 'fire', 'a picked option stays picked');
            c.eq(q('[data-keep=fold]').open, false, 'a folded panel stays folded');
            c.eq(q('[data-keep=hp]').value, '20', 'a field nobody touched takes the new value');
            c.eq(q('.loose').value, '', 'a field with no key is not carried');
            store.keeping(root, paint);
            c.eq(q('[data-keep=fold]').open, false, 'and it all survives a second redraw');

            // Words put back by code raise no change event when they are left.
            const saved = [];
            const notes = () => {
              root.innerHTML = '';
              const box = store.el('textarea', { 'data-keep': 'notes' }, 'old');
              store.whenTyped(box, (v) => saved.push(v));
              root.append(box, store.el('button', {}, 'Rest'), store.el('button', {}, 'Hit'), store.el('button', {}, 'Hit'));
            };
            notes();
            q('textarea').focus();
            q('textarea').value = 'Take the bridge';
            store.keeping(root, notes);
            await null;
            c.eq(saved, [], 'a redraw saves nothing half typed');
            q('textarea').dispatchEvent(new Event('blur'));
            q('textarea').dispatchEvent(new Event('change'));
            await null;
            c.eq(saved, ['Take the bridge'], 'typed before a redraw, saved once on leaving after it');

            const press = (i) => { root.querySelectorAll('button')[i].focus(); store.keeping(root, notes); };
            press(0);
            c.eq(document.activeElement.textContent, 'Rest', 'a pressed button keeps the focus over a redraw');
            press(1);
            c.ok(!root.contains(document.activeElement), 'but one of two alike is never guessed at');
          } finally { root.remove(); }
        },
      },
      {
        id: 'a_blow_counts_once_and_old_events_say_so',
        title: 'Totals know which campaign, night and fight an event was in',
        why: 'NIGHT-2: nothing recorded where it belonged, so Story added '
           + 'every campaign together, and a hit the player rolled and the DM '
           + 'then applied was two hits.',
        async run(c, { events }) {
          c.feature('events', 'totals');
          const hit = (type, amount, more = {}, via) => ({
            type, v: 2, campaignId: 'a', payload: { amount, via }, ...more });
          const log = [
            { type: 'kill', campaignId: null, payload: {} },
            { type: 'session_start', cat: 'session', campaignId: null, payload: {} },
            { type: 'kill', campaignId: 'a', payload: {} },
            { type: 'kill', campaignId: 'b', v: 2, payload: {} },
            { type: 'kill', campaignId: null, v: 2, payload: {} },
            hit('damage_dealt', 9, { fightId: 'f', sessionId: 's1' }),
            hit('damage_dealt', 7, { fightId: 'f', sessionId: 's1' }, 'stage'),
            hit('damage_dealt', 5, { fightId: 'g', sessionId: 's2' }),
            hit('damage_dealt', 3),
            hit('damage_taken', 4, { fightId: 'f', characterId: 'x' }, 'stage'),
            hit('damage_taken', 4, { fightId: 'f', characterId: 'x' }),
            hit('damage_taken', 6, { fightId: 'f', characterId: 'y' }),
            { type: 'day_advanced', cat: 'world', v: 2, campaignId: 'a', sessionId: 's3', payload: {} },
          ];
          const part = events.forCampaign(log, 'a');
          c.eq([part.events.length, part.untracked, part.elsewhere], [11, 2, 2],
            'its own events and the old ones, and the rest counted');
          const s = events.summarise(part.events);
          c.eq(s.kills, 2, 'an old kill still counts');
          c.eq(s.damageDealt, 7 + 5 + 3, 'the DM\'s score where there is one');
          c.eq(s.damageTaken, 4 + 6, 'hero by hero');
          c.eq([...events.numberSessions(part.events).of.values()], [2, 3],
            'numbered in the order they were played');
          c.eq(s.sessions, 3, 'two nights with an id, one marked before ids, '
            + 'and an evening of prep is not a night played');
        },
      },
      {
        id: 'a_fight_leaves_a_record',
        title: 'How hard a fight was and how it ended goes in the log',
        why: 'NIGHT-2: the runner never logged an end, and a start said only '
           + 'how many were in it.',
        async run(c, { events, sources }) {
          c.feature('dm', 'runner');
          const runner = await import('../modes/dm/runner.js');
          const start = async () => {
            runner.reset();
            runner.addCharacter(makeChar({ id: 'hero' }), sources);
            runner.addMonsters({ id: 'o', name: 'Ogre', cr: 2, xp: 450, ac: 11, hp: 59 }, 2);
            const panel = () => runner.runnerPanel({
              characters: [], sources, monsters: [], redraw() {} });
            const press = (label, n = 0) => [...panel().querySelectorAll('button')]
              .filter((b) => b.textContent === label)[n].click();
            press('Roll initiative & start');
            // Rules that waited for the last fight are looked for first.
            for (let n = 0; n < 250 && !runner.state.started; n += 1) await new Promise((ok) => { setTimeout(ok, 20); });
            return press;
          };
          const newest = async (type) => (await events.query({ type })).at(-1);
          const ask = window.confirm;
          window.confirm = () => true;
          try {
            let press = await start();
            const first = runner.state.fightId;
            const began = await newest('encounter_start');
            c.eq([began.payload.xp, began.payload.difficulty], [900, 'high'],
              'the start says how hard it is');
            c.eq(began.fightId, first, 'and which fight');
            for (const o of runner.state.combatants.filter((x) => x.kind === 'monster')) {
              runner.applyTo(o.id, -500);
            }
            runner.remove(runner.state.combatants.find((x) => x.kind === 'monster').id);
            c.eq(runner.snapshot().gone.length, 1, 'a body tidied away is remembered');
            press('Clear');
            const won = await newest('encounter_end');
            c.eq([won.payload.outcome, won.payload.defeated, won.payload.xp], ['won', 2, 900],
              'and still counts at the end');
            c.eq(won.summary, 'Encounter won after 1 round', 'in words');
            c.eq([won.fightId, runner.state.fightId], [first, null], 'then it is over');

            press = await start();
            c.ok(runner.state.fightId && runner.state.fightId !== first,
              'the next fight is another one');
            const hero = runner.state.combatants.findIndex((x) => x.kind === 'pc');
            const row = [...runner.runnerPanel({ characters: [], sources, monsters: [], redraw() {} })
              .querySelectorAll('input[type=number]')][hero];
            row.value = '3';
            [...row.parentElement.querySelectorAll('button')]
              .find((b) => b.textContent === 'Hit').click();
            const took = await newest('damage_taken');
            c.eq([took.characterId, took.payload.amount, took.payload.via], ['hero', 3, 'stage'],
              'a hit on a hero is theirs');
            press('Clear');
            const over = await newest('encounter_end');
            c.eq([over.payload.outcome, over.payload.standing], ['ended', 2],
              'foes left standing are not called a win');
          } finally { window.confirm = ask; runner.reset(); }
        },
      },
      {
        id: 'a_hit_is_credited_to_whose_turn_it_is',
        title: 'Damage entered on the Stage carries the name of the hero whose turn it is',
        why: 'The runner logged every blow with nobody\'s name, so the damage '
           + 'chart could only say "No one named".',
        async run(c, { events, sources }) {
          c.feature('dm', 'runner', 'totals');
          const runner = await import('../modes/dm/runner.js');
          const { buildMetric } = await import('../core/chartdata.js');
          const before = new Set((await events.wholeLog()).map((e) => e.id));
          runner.reset();
          try {
            runner.addCharacter(makeChar({ id: 'ash' }), sources);
            runner.addCharacter(makeChar({ id: 'ren' }), sources);
            runner.addMonsters({ id: 'o', name: 'Ogre', cr: 2, xp: 450, ac: 11, hp: 59 }, 1);
            const panel = () => runner.runnerPanel({ characters: [], sources, monsters: [], redraw() {} });
            const press = (label) => [...panel().querySelectorAll('button')]
              .find((b) => b.textContent.trim() === label).click();
            press('Roll initiative & start');
            // Rules that waited for the last fight are looked for first.
            for (let n = 0; n < 250 && !runner.state.started; n += 1) await new Promise((ok) => { setTimeout(ok, 20); });
            const foe = runner.state.combatants.find((x) => x.kind === 'monster');
            const hit = (who, n) => {
              const at = panel().querySelectorAll('input[type=number]')[runner.state.combatants.indexOf(who)];
              at.value = String(n);
              [...at.parentElement.querySelectorAll('button')].find((b) => b.textContent === 'Hit').click();
            };
            const turnOf = (test) => {
              for (let i = 0; i < 3 && !test(runner.state.combatants[runner.state.turn]); i += 1) press('Next turn');
            };
            turnOf((x) => x.characterId === 'ash');
            c.eq(runner.creditedHero(), 'ash', "on a hero's turn the hits are theirs");
            hit(foe, 10);
            runner.creditTo('ren');
            hit(foe, 6);
            press('No one');
            hit(foe, 4);
            // Ren also rolled this on his own phone: the same 6, not another.
            await events.log('damage_dealt', { amount: 6, target: 'Ogre' },
              { characterId: 'ren', fightId: runner.state.fightId });
            turnOf((x) => x.kind === 'monster');
            c.eq(runner.creditedHero(), null, "a foe's turn credits no hero");
            hit(foe, 5);
            hit(runner.state.combatants.find((x) => x.characterId === 'ren'), 3);
            turnOf((x) => x.characterId === 'ren');
            c.eq(runner.creditedHero(), 'ren', 'and the next hero starts afresh');
            c.eq(foe.hp, 34, 'the arithmetic is untouched: 59 less 10, 6, 4 and 5');
            hit(foe, 34);

            const log = (await events.wholeLog()).filter((e) => !before.has(e.id));
            const dealt = log.filter((e) => e.type === 'damage_dealt' && e.payload.via === 'stage');
            c.eq(dealt.map((e) => [e.payload.amount, e.characterId || null]),
              [[10, 'ash'], [6, 'ren'], [4, null], [5, null], [34, 'ren']], 'each blow says whose it was');
            c.eq(log.filter((e) => e.type === 'kill').map((e) => e.characterId), ['ren'], 'and so does the last one');

            const total = events.summarise(log);
            c.eq([total.damageDealt, total.damageTaken], [59, 3], 'the Story counts 59 and 3');
            const chart = buildMetric('damage', log, { seat: 'dm',
              heroes: [{ id: 'ash', name: 'Ash' }, { id: 'ren', name: 'Ren' }] });
            const row = (label) => Object.fromEntries(chart.groups.map((g, i) => [g.label,
              chart.series.find((s) => s.label === label).values[i] || 0]));
            c.eq(row('Dealt'), { Ash: 10, Ren: 40, 'No one named': 9 }, 'the chart splits the same 59');
            c.eq(row('Taken').Ren, 3, 'and what Ren took is his');
          } finally { runner.reset(); }
        },
      },
      {
        id: 'a_limit_counts_what_was_asked_for',
        title: 'Old purchases are not pushed off the chart by new dice',
        why: 'NIGHT-1: the log was cut to its last events first and filtered '
           + 'after, so every total quietly became a total of lately.',
        async run(c, { events, pickEvents }) {
          c.feature('events', 'totals');
          const all = [{ id: 'a', type: 'purchase', campaignId: 'c' },
            ...Array.from({ length: 6000 }, (_, i) => ({ id: `r${i}`, type: 'roll' }))];
          c.eq(pickEvents(all, { type: 'purchase', limit: 50 }).map((e) => e.id), ['a'],
            'the first purchase outlives six thousand rolls');
          c.eq(pickEvents(all, { type: ['roll'], limit: 2 }).map((e) => e.id),
            ['r5998', 'r5999'], 'a limit takes the newest');
          c.eq(pickEvents(all).length, 6001, 'and no limit is all of them');
          const before = (await events.wholeLog()).length;
          await events.log('journal', { text: 'one more' });
          const after = await events.wholeLog();
          c.eq(after.length, before + 1, 'the whole log gains exactly the new line');
          const [x, y] = await Promise.all([events.wholeLog(), events.wholeLog()]);
          c.eq([x.length, y.length], [after.length, after.length],
            'and two screens asking at once do not count it twice');
        },
      },
      {
        id: 'store_el_builds_what_it_is_told',
        title: 'el() sets attributes, handlers, datasets and children as asked',
        async run(c, { store }) {
          c.feature('store');
          let clicks = 0;
          const node = store.el('button', {
            class: 'act', 'data-id': 'k', dataset: { seat: 'dm' }, hidden: false,
            title: null, onClick: () => { clicks += 1; },
          }, 'Go', null, ['a', 'b'], store.el('em', {}, '!'));
          c.eq(node.tagName, 'BUTTON', 'the tag');
          c.eq(node.className, 'act', 'class is a property, not an attribute');
          c.eq(node.dataset.id, 'k', 'a data attribute');
          c.eq(node.dataset.seat, 'dm', 'a dataset object');
          c.ok(!node.hasAttribute('hidden') && !node.hasAttribute('title'),
            'false and null attributes are absent');
          c.eq(node.textContent, 'Goab!', 'children flatten and nulls vanish');
          node.click();
          c.eq(clicks, 1, 'an onX attribute is a listener');
          // Disabled on its own node: a disabled button swallows click().
          c.ok(store.el('button', { disabled: true }).disabled, 'true is a bare attribute');
          c.eq(store.el('div', { html: '<b>x</b>' }).innerHTML, '<b>x</b>',
            'html sets innerHTML, for the callers that escaped already');
        },
      },
    ],
  },
  {
    id: 'effects',
    title: 'Homebrew effect shapes',
    why: 'Every mapped homebrew feature becomes one of these. A formula that '
       + 'resolves an alias to zero makes a resource that exists and can never '
       + 'be spent; a describer that throws on one type takes the whole '
       + 'mapping editor down with it.',
    scenarios: [
      {
        id: 'formula_aliases_resolve',
        title: 'Every alias for a stat resolves to the stat, never to zero',
        async run(c, { effects }) {
          c.feature('effects', 'homebrew');
          const ctx = { level: 7, proficiencyBonus: 3,
            abilities: { str: 8, dex: 14, con: 16, int: 10, wis: 12, cha: 20 } };
          for (const [f, want] of [['level', 7], ['classLevel', 7], ['pb', 3],
            ['prof', 3], ['proficiencyBonus', 3], ['PROFICIENCYBONUS', 3],
            ['cha', 5], ['charisma', 5], ['str', -1], ['strength', -1],
            ['level/2', 3], ['pb + cha', 8], ['3', 3], [4, 4], ['level * 2', 14]]) {
            c.eq(effects.resolveFormula(f, ctx), want, `'${f}' resolves to ${want}`);
          }
          c.eq(effects.resolveFormula('nonsense', ctx), 0, 'an unknown token is zero');
          c.eq(effects.resolveFormula('level; alert(1)', ctx), 0,
            'anything but arithmetic is refused outright');
          c.eq(effects.resolveFormula('1/0', ctx), 0, 'division by zero is zero, not Infinity');
          c.eq(effects.resolveFormula(undefined, ctx), 0, 'no formula is zero');
        },
      },
      {
        id: 'effect_gating',
        title: 'Toggle and level gates decide whether an effect is live',
        async run(c, { effects }) {
          c.feature('effects');
          c.ok(effects.isActive({ type: 'resistance' }, {}), 'an ungated effect is live');
          c.ok(!effects.isActive({ type: 'x', requiresToggle: 'polarity' }, { toggles: {} }),
            'a bare toggle gate needs the toggle on');
          c.ok(effects.isActive({ type: 'x', requiresToggle: 'polarity' },
            { toggles: { polarity: true } }), 'and is live when it is');
          c.ok(!effects.isActive({ type: 'x', requiresToggle: 'polarity:attract' },
            { toggles: { polarity: 'repel' } }), 'a valued gate needs that value');
          c.ok(effects.isActive({ type: 'x', requiresToggle: 'polarity:attract' },
            { toggles: { polarity: 'attract' } }), 'and is live with it');
          c.ok(!effects.isActive({ type: 'x', minLevel: 5 }, { level: 4 }), 'below the level');
          c.ok(effects.isActive({ type: 'x', minLevel: 5 }, { level: 5 }), 'at the level');
        },
      },
      {
        id: 'every_effect_type_describes_and_validates',
        title: 'No effect type makes the editor throw',
        async run(c, { effects }) {
          c.feature('effects');
          const types = Object.keys(effects.EFFECT_TYPES);
          c.ok(types.length >= 15, 'the catalogue is populated', String(types.length));
          for (const type of types) {
            let text = null;
            try { text = effects.describeEffect({ type, ...effects.EFFECT_TYPES[type].example }); }
            catch (err) { text = null; }
            c.ok(typeof text === 'string' && text.length > 0,
              `${type} describes as a non-empty line`, String(text));
            let errs = null;
            try { errs = effects.validateEffect({ type }); } catch { errs = null; }
            c.ok(Array.isArray(errs), `${type} validates to a list`);
          }
          c.eq(effects.validateEffect({ type: 'nope' }), ['unknown effect type "nope"'],
            'an unknown type is one clear error');
          c.eq(effects.validateEffect(null)[0], 'unknown effect type "undefined"',
            'and so is nothing at all');
          c.ok(effects.validateEffect({ type: 'resource' }).length === 2,
            'a resource without a name or max is two errors');
          c.eq(effects.validateEffect({ type: 'resource', name: 'Ki', max: 'level' }), [],
            'and none once both are present');
          c.ok(effects.validateEffect({ type: 'toggle', key: 'k' }).includes('toggle: needs options'),
            'a toggle needs options');
          c.eq(effects.describeEffect({ type: 'unheard_of' }), 'unheard_of',
            'an unknown type describes as its own name rather than throwing');
        },
      },
    ],
  },
  {
    id: 'founding',
    title: 'Founding a campaign',
    why: 'The Deck and the Lobby share one founding so they cannot drift into '
       + 'two subtly different campaigns. The record shape, which campaign '
       + 'becomes active, and the event that records the founding are the '
       + 'three things both rooms depend on.',
    scenarios: [
      {
        id: 'titles_and_books',
        title: 'A filename becomes a title, and only Deck material founds a campaign',
        async run(c, { founding }) {
          c.feature('founding', 'shelf');
          c.eq(founding.cleanTitle('Plane-Shift_Kaladesh.pdf'), 'Plane Shift Kaladesh',
            'dashes and underscores become spaces, the suffix goes');
          c.eq(founding.cleanTitle('  Curse   of Strahd.PDF '), 'Curse of Strahd',
            'whitespace collapses, the suffix is case-blind');
          c.eq(founding.cleanTitle(null), '', 'nothing is nothing');
          const listing = { categories: {
            settings: [{ slug: 's1' }], adventures: [{ slug: 'a1' }, { slug: 'a2' }],
            bestiaries: [{ slug: 'b1' }], options: [{ slug: 'o1' }] } };
          c.eq(founding.deckBooks(listing).map((b) => b.slug), ['s1', 'a1', 'a2'],
            'settings and adventures, in that order; bestiaries and options are the workshop\'s');
          c.eq(founding.deckBooks(null), [], 'no shelf, no books');
        },
      },
      {
        id: 'founding_writes_one_record_and_one_event',
        title: 'Founding saves the record, activates the first, and logs it',
        async run(c, { founding, campaign, events, db }) {
          c.feature('founding', 'campaign', 'events');
          const before = (await campaign.listCampaigns()).length;
          const seen = [];
          const un = events.subscribe((ev) => seen.push(ev));
          let made;
          try {
            made = await founding.foundCampaign({
              name: '', book: { slug: 'gym-book', name: 'Gym_Book.pdf' },
              existingCount: before,
            });
          } finally { un(); }
          c.eq(made.name, 'Gym Book', 'named for the book when no name is typed');
          c.eq(made.sourceSlug, 'gym-book', 'and it remembers the book');
          c.eq(made.active, before === 0, 'the first campaign is active, a later one is not');
          const stored = (await campaign.listCampaigns()).find((x) => x.id === made.id);
          c.ok(!!stored, 'the record was saved');
          c.eq((await campaign.activeCampaign())?.id, made.id,
            'and it is the active one, because setActive flips it on');
          const founded = seen.find((e) => e.type === 'campaign_founded');
          c.ok(!!founded, 'a campaign_founded event was logged');
          c.eq(founded?.campaignId, made.id, 'stamped with the campaign');
          c.eq(founded?.payload?.source, 'Gym_Book.pdf', 'and the book it came from');
          const named = await founding.foundCampaign({ name: 'Typed Name', existingCount: 1 });
          c.eq(named.name, 'Typed Name', 'a typed name wins over the book');
          c.eq(named.sourceSlug, undefined, 'a blank start has no source');
          await db.del('campaigns', made.id);
          await db.del('campaigns', named.id);
        },
      },
    ],
  },
  {
    id: 'charts',
    title: 'The charts',
    why: 'A chart that disagrees with the Story is worse than no chart, and an '
       + 'edit made on one must save once or go back. The numbers here were '
       + 'added up by hand.',
    scenarios: [
      {
        id: 'chart_data_counts_what_the_story_counts',
        title: 'Every question against a small record added up by hand',
        async run(c, { events: ev }) {
          c.feature('charts', 'events');
          const { METRICS, buildMetric, nightsOf } = await import('../core/chartdata.js');
          let n = 0;
          const t0 = Date.parse('2026-03-01T19:00:00Z');
          // [night, type, hero, payload, more]: a minute apart, a week between nights.
          const put = (night, type, characterId, payload = {}, more = {}) => ({ id: `x${n += 1}`, v: 2, type,
            cat: ev.EVENT_TYPES[type].cat, characterId, campaignId: 'camp', sessionId: `s${night}`, fightId: null,
            ts: new Date(t0 + night * 7 * 864e5 + n * 60000).toISOString(), payload, ...more });
          const log = [
            put(1, 'session_start', null),
            // From the sheet: the attack and its roll are one die.
            put(1, 'attack', 'a', { nat: 20, total: 25, damage: 9 }), put(1, 'crit', 'a'),
            put(1, 'roll', 'a', { kind: 'attack', faces: [20], nat: 20, total: 25 }),
            // With advantage both dice were thrown.
            put(1, 'roll', 'b', { kind: 'save', faces: [4, 17], nat: 17, total: 19 }),
            // From the solo tracker: the attack alone, and with advantage only the better die.
            put(1, 'attack', 'b', { nat: 1, total: 3 }), put(1, 'fumble', 'b'),
            put(1, 'attack', 'b', { nat: 15, total: 19, advantage: true }),
            // One fight, one blow written by both screens; the Stage has the say.
            put(1, 'damage_dealt', 'a', { amount: 9 }, { fightId: 'f1' }),
            put(1, 'damage_dealt', null, { amount: 7, via: 'stage' }, { fightId: 'f1' }),
            put(1, 'damage_dealt', 'a', { amount: 5 }),
            put(1, 'damage_taken', 'b', { amount: 6 }), put(1, 'healed', 'b', { amount: 4 }),
            put(1, 'healed', null, { amount: 50, via: 'stage' }),
            put(1, 'kill', null), put(1, 'encounter_end', null),
            put(2, 'purchase', 'a', { priceCp: 250, day: 2 }), put(2, 'sale', 'a', { priceCp: 100, day: 2 }),
            put(2, 'gold_change', 'b', { delta: 1000, day: 4 }), put(2, 'gold_change', 'b', { delta: -300 }),
            put(2, 'spell_cast', 'b', { spell: 'Bless', level: 1 }), put(2, 'spell_cast', 'b', { spell: 'Bless', level: 1 }),
            put(2, 'roll', 'b', { kind: 'spell', label: 'Fireball', total: 18 }),
            put(2, 'spell_cast', 'b', { level: 2, slotUsed: true }), put(2, 'resource_spent', 'a', { resource: 'Ki', amount: 3 }),
            put(2, 'faction_standing', null, { factionId: 'f', value: 3, day: 2 }),
            put(2, 'faction_standing', null, { factionId: 'f', value: 4, day: 2 }),
            put(2, 'purchase', 'zz', { priceCp: 9900, day: 2 }, { campaignId: 'another' }),
          ];
          const campaign = { id: 'camp', day: 6, currentRegionId: 'r',
            factions: [{ id: 'f', name: 'Wardens', standing: 5, colour: '#2f5d50', public: true }, { id: 'g', name: 'Veiled Hand', standing: -2 }],
            clocks: [{ id: 'k', label: 'Harvest', filled: 5, size: 6, public: true }, { id: 'h', label: 'Ritual', filled: 1, size: 4 }],
            regions: [{ id: 'r', name: 'Coast', priceMod: 1.5 }] };
          const heroes = [{ id: 'a', name: 'Ann', hp: { current: 3, max: 10, temp: 2 } }, { id: 'b', name: 'Bo', hp: { current: 8, max: 8 } }];
          const now = Date.parse(log.at(-1).ts) + 60000;
          const ask = (id, more = {}) => buildMetric(id, log, { campaign, heroes, now, ...more });
          const by = (b) => Object.fromEntries(b.groups.map((g, i) => [g.label, b.series.map((q) => q.values[i])]));
          const mine = ev.forCampaign(log, 'camp').events;
          const told = ev.summarise(mine);

          const faces = (b) => b.counts.flatMap((k, i) => Array(k).fill(i + 1));
          c.eq(faces(ask('d20')), [1, 4, 17, 20], 'four dice: a paired attack once, both dice of an advantage, no half of one');
          c.eq(faces(ask('d20', { who: ['a'] })), [20], 'one hero\'s own dice');
          c.near(ask('d20').expected, 0.2, 1e-9, 'an even die would put a twentieth on each face');
          c.eq(by(ask('damage')), { Ann: [5, 0, 0], Bo: [0, 6, 4], 'No one named': [7, 0, 0] },
            'the blow in the fight is counted once and has no hero, a foe\'s healing is not the party\'s');
          c.eq(ask('damage').series[0].values.reduce((a, b) => a + b, 0), told.damageDealt, 'dealt adds up to the Story\'s total');
          c.eq(ask('damage').series[1].values.reduce((a, b) => a + b, 0), told.damageTaken, 'and so does taken');
          c.eq(by(ask('damage', { who: ['b'] })), { Bo: [0, 6, 4] }, 'one hero is only that hero');
          c.eq(by(ask('crits')), { Ann: [1, 0], Bo: [0, 1] }, 'crits and natural 1s on attacks');
          c.eq(by(ask('coin')), { 'No day': [0, 3], 'Day 2': [1, 2.5], 'Day 4': [10, 0] },
            'coin by day in gp, undated said to be so, another campaign\'s left out');
          c.eq(by(ask('nights')), { 'Night 1': [1, 1], 'Night 2': [0, 0] }, 'fights and foes, night by night');
          c.eq(ask('used').rows.map((r) => [r.label, r.value, r.note]),
            [['Bless', 2, ''], ['A slot, spell not named', 1, ''], ['Ki', 1, '3 points']], 'uses, most first');
          c.eq(ask('standings').series.map((q) => q.points), [[{ x: 2, y: 4 }, { x: 6, y: 5 }], [{ x: 6, y: -2 }]],
            'the last word of each day, then today, and nothing before the first change');
          c.eq(ask('standings', { seat: 'player' }).series.map((q) => q.label), ['Wardens'], 'a secret faction is not in a player\'s chart');
          c.eq(ask('clocks', { seat: 'player' }).items.map((q) => q.label), ['Harvest'], 'nor is a hidden clock');
          c.eq(ask('clocks', { form: 'bars' }).rows.map((r) => [r.value, r.max]), [[5, 6], [1, 4]], 'the DM has both, in either form');
          c.eq(ask('prices').rows[0].value, 1.5, 'the price dial as it stands');
          c.eq(ask('party').items.map((r) => [r.value, r.max, r.temp]), [[3, 10, 2], [8, 8, 0]], 'hit points with the temporary ones');
          // Ann: attack, two blows, purchase, sale, Ki. Bo: save, two attacks, hurt, healed, two purses, three spells, and
          // the damage one of them rolled is part of its casting.
          c.eq(ask('spotlight').rows.map((r) => r.value), [6, 10], 'one moment for one thing done');

          c.eq(faces(ask('d20', { range: 'tonight' })), [], 'tonight is the second night, which rolled nothing');
          c.eq(faces(ask('d20', { range: 'last' })).length, 4, 'last night is the first');
          c.eq(faces(ask('d20', { range: 'last', now: now + 9 * 36e5 })), [], 'by the next morning, last night is the second');
          c.eq(faces(ask('d20', { range: 'night:1' })).length, 4, 'a night by its number');
          c.eq(by(ask('nights', { range: 'night:2' })), { 'Night 2': [0, 0] }, 'and it keeps that number alone');
          c.ok(ask('d20', { range: 'last' }).note.startsWith('Last night.'), 'the note says which nights were counted');

          // Before anything was stamped: marks without an id, and silence between.
          const old = (type, hours, payload = {}) => ({ id: `o${n += 1}`, type, cat: ev.EVENT_TYPES[type].cat,
            characterId: 'a', ts: new Date(t0 - 9e8 + hours * 36e5).toISOString(), payload });
          const before = [old('roll', 0, { nat: 7 }), old('session_start', 1), old('roll', 2, { faces: [9, 'x', 44], nat: 9 }),
            old('session_end', 3), old('kill', 30), old('session_start', 31), old('kill', 32)];
          const whole = [...before, ...mine];
          const nights = nightsOf(whole);
          c.eq(nights.map((x) => x.n), [1, 2, 3, 4], 'the marked nights come first');
          c.eq(nights.length, ev.numberSessions(whole).count, 'as many as the Story counts');
          c.eq(nights[0].events.length, 3, 'a silence ends a night');
          const then = buildMetric('d20', whole, { campaign, heroes, now });
          c.eq(faces(then), [1, 4, 7, 9, 17, 20], 'untracked rolls count, with what is not a face left out');
          c.ok(/before campaigns were tracked/.test(then.note), 'and the note says that they are in');

          for (const [id, m] of Object.entries(METRICS)) {
            for (const form of m.forms) {
              const none = buildMetric(id, [], { form });
              const amounts = [none.rows, none.items, none.counts?.filter(Boolean),
                none.series?.flatMap((q) => q.values || q.points)].flat().filter(Boolean);
              c.ok(none.form === form && none.title === m.question && none.empty && !amounts.length,
                `${id} as ${form} makes nothing up from an empty record`, JSON.stringify(none));
            }
          }
        },
      },
      {
        id: 'recap_tells_the_night_from_the_record',
        title: 'The recap picks its nights, its title and its numbers from the record',
        async run(c, { events: ev }) {
          c.feature('charts', 'events', 'chronicle');
          const { storyOf, rangesOf, firstRange, titleOf, numbersOf, bestBlow, chartsOf } = await import('../modes/chronicle/recap.js');
          const now = Date.parse('2026-03-29T22:00:00Z');
          let n = 0;
          const put = (night, type, characterId, payload = {}, campaignId = 'camp') => ({ id: `r${n += 1}`, v: 2, type,
            cat: ev.EVENT_TYPES[type].cat, characterId, campaignId, sessionId: `s${night}`, fightId: null,
            ts: new Date(now - (4 - night) * 7 * 864e5 - 36e5 + n * 1000).toISOString(), payload });
          const night = (k) => [put(k, 'session_start', null), put(k, 'damage_dealt', 'a', { amount: 6 + k, target: 'an ogre' }),
            put(k, 'roll', 'a', { faces: [k], nat: k, total: k })];
          const log = [1, 2, 3, 4].flatMap(night);
          const names = new Map([['a', 'Ann']]);
          c.eq(rangesOf(log, now), ['tonight', 'last', 'last3', 'all'], 'four nights, one of them on');
          c.eq(rangesOf(log, now + 3 * 864e5), ['last', 'last3', 'all'], 'days later tonight is last night');
          c.eq(firstRange(log, now + 3 * 864e5), 'last', 'it opens on the newest night');
          const loose = { ...put(4, 'roll', 'a', { nat: 9 }), sessionId: null, ts: new Date(now + 2 * 864e5).toISOString() };
          c.eq(firstRange([...log, loose], now + 3 * 864e5), 'all', 'unless something newer belongs to no night');
          c.eq(rangesOf(night(4).slice(0, 1), now + 3 * 864e5).at(-1), 'all', 'there is always all of it');
          c.eq(rangesOf([], now), ['all'], 'and nothing else for a new hero');
          const old = [{ id: 'o', type: 'journal', cat: 'journal', characterId: 'a', summary: 'x', payload: {} }];
          c.eq(storyOf(old, { hero: 'a', campaign: { id: 'camp' } }), old, 'a hero\'s events from before campaigns were tracked stay in the story');
          c.eq(storyOf([...log, put(4, 'journal', 'b', {}, 'elsewhere')], { hero: 'a' }).length, log.length, 'another campaign is another story');
          c.eq(titleOf([], names), 'A quiet night', 'nothing happened, and it says so');
          c.eq(titleOf([put(4, 'encounter_end', null, { outcome: 'won' }), put(4, 'downed', 'a')], names), 'The night Ann fell', 'a fall outranks a win');
          c.ok(titleOf([put(4, 'quest_complete', 'a', { quest: 'x'.repeat(300) })], names).length < 80, 'a long quest still fits a title');
          const ctx = { heroes: [{ id: 'a', name: 'Ann', hp: {} }], hero: 'a' };
          const { built, full } = chartsOf(log, ctx);
          c.eq(full, ['damage'], 'four nights of blows are a chart, four dice are not');
          const dice = (k) => Array.from({ length: k }, () => put(4, 'roll', 'a', { faces: [9], nat: 9, total: 9 }));
          c.eq([7, 8].map((k) => chartsOf(dice(k), ctx).full.length), [0, 1], 'eight dice are');
          const thin = [put(4, 'damage_taken', 'a', { amount: 5 }), put(4, 'healed', 'a', { amount: 3 }), put(4, 'fumble', 'a'),
            put(4, 'gold_change', 'a', { delta: 500, day: 2 }), put(4, 'spell_cast', 'a', { spell: 'Light' }), ...dice(1)];
          const small = chartsOf(thin, ctx);
          c.eq(small.full, [], 'one hero on one night draws no chart');
          c.eq(numbersOf(small.built, thin, small.held).map((x) => `${x.value} ${x.label}`),
            ['5 damage taken', '3 hit points healed', '1 natural 1', '1 d20 rolled', '5 gp gained'], 'its numbers carry it');
          c.ok(/^Charts join in with eight d20s, .+ or three different spells or features\.$/.test(small.wait), 'and it says what the charts wait for', small.wait);
          const two = { ...ctx, hero: null, heroes: [...ctx.heroes, { id: 'b', name: 'Bo', hp: {} }] };
          c.eq(chartsOf([...thin, put(4, 'damage_taken', 'b', { amount: 2 })], two).full, ['damage'], 'two heroes are something to compare');
          c.eq(numbersOf(built, log)[0], { label: 'damage dealt', value: 7 + 8 + 9 + 10 }, 'the big number is the chart\'s own sum');
          c.eq(numbersOf(chartsOf([], ctx).built, []), [], 'and no zeros are cheered');
          c.eq(bestBlow(log, names), 'The biggest hit: 10 on an ogre, by Ann.', 'the biggest hit, in a sentence');
        },
      },
      {
        id: 'chart_board_is_cleaned_and_has_defaults',
        title: 'The chart board keeps what it knows, and shows players nothing by itself',
        async run(c) {
          c.feature('charts', 'campaign');
          const { cleanBoard, boardOf, newEntry, METRICS } = await import('../core/chartdata.js');
          const good = { id: 'a', metric: 'standings', title: 'Friends', form: 'diverging', who: ['f1'], range: 'last3', shown: true };
          c.same(cleanBoard([good]), [good], 'a good entry comes back as it was');
          c.eq(cleanBoard([{ ...good, extra: 1, form: 'pie', range: 'never', who: 'x', title: 7 }]),
            [{ id: 'a', metric: 'standings', title: '', form: 'lines', who: 'all', range: 'all', shown: true }], 'what it does not know becomes the usual');
          c.eq(cleanBoard([null, 3, {}, { ...good, metric: 'toString' }, { ...good, id: 'a b' }, good, { ...good, title: 'twin' }]).length, 1,
            'what is not an entry goes, and so does a second one with the same id');
          c.eq(cleanBoard([{ id: 's', metric: 'spotlight', shown: true }])[0].shown, false, 'a DM\'s question is never marked as shown');
          for (const none of [null, undefined, 'x', {}]) c.eq(cleanBoard(none), [], 'no list, no entries');
          c.ok(boardOf({}).length > 3 && boardOf({}).every((e) => !e.shown && METRICS[e.metric]), 'an old campaign gets defaults, none shown');
          c.eq(boardOf({ board: [] }), [], 'a board somebody cleared stays clear');
          c.eq(boardOf({}, { seat: 'player' }), [], 'a player has no defaults');
          c.eq(newEntry('d20', { shown: true, range: 'tonight' })?.shown, false, 'a new chart starts out unseen');
        },
      },
      {
        id: 'chart_table_says_what_the_picture_says',
        title: 'Each chart has its table, its spoken summary and a sentence when empty',
        async run(c) {
          c.feature('charts');
          const kit = await import('../ui/charts/index.js');
          const host = document.createElement('div');
          host.style.width = '320px';
          document.body.append(host);
          const cells = (fig) => [...fig.querySelectorAll('tbody tr')].map((r) => [...r.children].map((x) => x.textContent));
          const nasty = '<img src=x onerror=alert(1)>';
          const cases = {
            flask: [{ value: 9, max: 24, temp: 3 }, [['Hit points', '9', '24', '3']]],
            flasks: [{ items: [{ label: nasty, value: 0, max: 5 }] }, [[nasty, '0', '5', '0']]],
            gems: [{ items: [{ label: 'Rage', left: 2, max: 4 }] }, [['Rage', '2', '4']]],
            dial: [{ label: 'Siege', filled: 2, size: 6 }, [['Siege', '2', '6']]],
            dials: [{ items: [{ label: nasty, filled: 9, size: 6 }] }, [[nasty, '9', '6']]],
            bars: [{ rows: [{ label: nasty, value: 250, max: 212 }, { label: 'b', value: 0, max: 3 }] }, [[nasty, '250', '212'], ['b', '0', '3']]],
            diverging: [{ rows: [{ label: 'w', value: -7 }, { label: 'x', value: 14 }] }, [['w', '-7'], ['x', '+14']]],
            lines: [{ step: true, series: [{ label: nasty, points: [{ x: 5, y: 2 }, { x: 1, y: 1 }] }, { label: 'b', points: [{ x: 3, y: 0 }] }] },
              [['1', '1', ''], ['3', '1', '0'], ['5', '2', '0']]],
            columns: [{ groups: ['Day 1', nasty], series: [{ label: 'In', values: [1, 2.5] }, { label: 'Out', values: [0] }] }, [['Day 1', '1', '0'], [nasty, '2.5', '0']]],
            histogram: [{ counts: [3, 0, 1], expected: 4 / 3 }, [['1', '3', '1.3'], ['2', '0', '1.3'], ['3', '1', '1.3']]],
            gauge: [{ value: 450, bands: [{ to: 400, label: 'Low', status: 'good' }, { label: 'High', status: 'bad' }] }, [['Low', '0', '400', ''], ['High', '400', 'and up', '450']]],
            abilityShape: [{ scores: ['STR', 'DEX', 'CON'].map((label, i) => ({ label, value: 8 + i, mod: -1 })) }, [['STR', '8', '-1'], ['DEX', '9', '-1'], ['CON', '10', '-1']]],
          };
          try {
            for (const [form, [args, table]] of Object.entries(cases)) {
              const fig = kit.draw({ ...args, form, title: 'T' });
              host.append(fig);
              c.ok(fig.matches('figure.chart') && fig.dataset.chart === form, `${form} is a figure`);
              c.eq(cells(fig), table, `${form}: the table holds what was given`);
              c.ok(fig.querySelector('details > summary')?.textContent === 'Show the numbers' && !fig.querySelector('details').open, `${form}: one tap away`);
              const said = fig.querySelector('svg[role=img]')?.getAttribute('aria-label') || fig.querySelector('.vh')?.textContent || '';
              c.ok(said.length > 6, `${form}: has a spoken summary`, said);
              c.ok(!fig.querySelector('img') && !/NaN|undefined|Infinity/.test(fig.outerHTML), `${form}: names stay text, numbers stay numbers`);
              const none = kit[form]({ title: 'T' });
              c.ok(none.querySelector('.chart-empty')?.textContent.length > 10 && !none.querySelector('svg, table'),
                `${form}: a sentence and no picture when there is nothing`);
            }
          } finally { host.remove(); }
        },
      },
      {
        id: 'chart_edits_save_once_or_go_back',
        title: 'A value changed on a chart is saved once, survives a redraw, and returns if the save fails',
        async run(c) {
          c.feature('charts', 'campaign');
          const kit = await import('../ui/charts/index.js');
          const host = document.createElement('div');
          document.body.append(host);
          const calls = [];
          let refuse = false;
          const build = (value = 3) => host.replaceChildren(kit.diverging({ id: 'gym-edit', title: 'Standing',
            rows: [{ id: 'f', label: 'Wardens', value }], edit: { min: -10, max: 10, step: 1, label: (r) => `${r.label} standing`,
              onCommit: async (row, v) => { calls.push([row.id, v]); if (refuse) throw new Error('offline'); } } }));
          const dot = () => host.querySelector('[role=slider]');
          const box = () => host.querySelector('input[type=number]');
          const press = (node, key) => node.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }));
          const type = (v) => { box().value = v; box().dispatchEvent(new Event('input', { bubbles: true })); };
          const reads = () => [dot().getAttribute('aria-valuenow'), box().value, host.querySelector('td').textContent];
          const settle = () => new Promise((r) => { setTimeout(r, 5); });
          try {
            build();
            c.eq([dot().getAttribute('aria-label'), dot().getAttribute('aria-valuetext'), dot().getAttribute('aria-valuemin'), box().getAttribute('aria-label')],
              ['Wardens standing', '+3', '-10', 'Wardens standing value'], 'the handle and the box say what they are');
            press(dot(), 'ArrowRight'); press(dot(), 'ArrowRight'); press(dot(), 'ArrowUp');
            c.eq(reads(), ['6', '6', '+6'], 'three presses show at once, in the picture and the table');
            await settle();
            c.eq(calls, [], 'and nothing is saved while somebody is still choosing');
            build();
            c.eq(reads(), ['6', '6', '+6'], 'a redraw in the middle keeps the choice');
            press(dot(), 'Enter'); press(dot(), 'Enter');
            await settle();
            c.eq(calls, [['f', 6]], 'Enter saves it, once');
            press(dot(), 'End'); press(dot(), 'Escape');
            await settle();
            c.eq([reads()[0], calls.length], ['6', 1], 'Escape puts it back and saves nothing');
            build(6);
            type('99');
            press(box(), 'Enter');
            box().dispatchEvent(new Event('change', { bubbles: true }));
            await settle();
            c.eq(calls.slice(1), [['f', 10]], 'a typed number is held to the range, and Enter with its change event is one save');
            refuse = true;
            build(10);
            type('-4');
            c.eq(reads()[2], '-4', 'the picture follows the typing');
            press(box(), 'Enter');
            await settle();
            c.eq([calls.length, ...reads()], [3, '10', '10', '+10'], 'a save that fails gives the old value back everywhere');
            c.ok(/did not save/.test(host.querySelector('.chart-word').textContent), 'and says so');

            const spent = [];
            const list = [{ id: 'r', label: 'Rage', left: 2, max: 4 }];
            host.replaceChildren(kit.gems({ id: 'gym-gems', items: list, onSpend: async (it) => { spent.push(it.id); if (refuse) throw new Error('offline'); } }));
            const lit = () => host.querySelectorAll('.gem.is-lit').length;
            host.querySelector('button.gem-row').click();
            c.eq(lit(), 1, 'a stone goes dark when it is spent');
            await settle();
            c.eq([lit(), spent.length], [2, 1], 'and lights up again when the save fails');
            refuse = false;
            for (let i = 0; i < 4; i += 1) { host.querySelector('button.gem-row').click(); await settle(); } // eslint-disable-line no-await-in-loop
            c.eq([lit(), spent.length, host.querySelector('td').textContent], [0, 3, '0'], 'two left is two more spends, not four');
          } finally { host.remove(); }
        },
      },
    ],
  },
  {
    id: 'map',
    title: 'The campaign map',
    why: 'Pins are buttons so a screen reader can read them, hidden pins say '
       + 'so, and the read-only face a player gets has no editor at all. The '
       + 'server already stripped what a player must not see; this is the '
       + 'half the client still owes.',
    scenarios: [
      {
        id: 'map_pins_are_buttons_that_say_what_they_are',
        title: 'Every pin renders as a labelled button, hidden ones marked',
        async run(c, { map }) {
          c.feature('map');
          const host = document.createElement('div');
          document.body.append(host);
          const record = { id: 'm', name: 'Gym', image: 'data:image/gif;base64,R0lGODlhAQABAAAAACw=',
            pins: [
              { id: 'p1', kind: 'location', label: 'Inn', x: 0.2, y: 0.3, revealed: true, note: 'warm' },
              { id: 'p2', kind: 'quest', label: 'Ambush', x: 0.7, y: 0.6, revealed: false },
              { id: 'p3', kind: 'party', label: 'Us', x: 0.5, y: 0.5, revealed: true },
            ] };
          try {
            const view = map.mapView(host, { record, editable: true });
            const pins = [...host.querySelectorAll('button.map-pin')];
            c.eq(pins.length, 3, 'three pins, three buttons');
            c.eq(pins.map((p) => p.dataset.kind), ['location', 'quest', 'party'], 'each with its kind');
            c.ok(pins[0].getAttribute('aria-label').includes('Inn')
              && pins[0].getAttribute('aria-label').includes('location'), 'labelled with name and kind');
            c.ok(pins[1].getAttribute('aria-label').includes('hidden from players'),
              'a hidden pin says so');
            c.ok(pins[1].classList.contains('hidden-pin') && !pins[0].classList.contains('hidden-pin'),
              'and is styled as hidden');
            c.eq(pins[0].title, 'Inn — warm', 'the note rides the tooltip');
            c.near(parseFloat(pins[0].style.left), 20, 0.01, 'positioned by its normalised x');
            c.near(parseFloat(pins[0].style.top), 30, 0.01, 'and y');
            c.ok(map.PIN_KINDS.includes('party') && map.PIN_KINDS.length === 5, 'five pin kinds');
            view.destroy();
            c.eq(host.querySelectorAll('.map-frame').length, 0, 'destroy removes the frame');
          } finally { host.remove(); }
        },
      },
      {
        id: 'maps_trail_and_order',
        title: 'A trail leads back up from any map, and round in a circle it still ends',
        async run(c) {
          c.feature('map', 'campaign');
          const { mapsOf, trailTo } = await import('../core/campaign.js');
          const camp = { id: 'c', mapId: 'old' };
          const all = [
            { id: 'cellar', campaignId: 'c', order: 2, opens: [] },
            { id: 'town', campaignId: 'c', order: 1, opens: ['cellar'] },
            { id: 'old', opens: ['town', 'fort'] },
            { id: 'fort', campaignId: 'c', order: 3, opens: ['cellar'] },
            { id: 'theirs', campaignId: 'other', order: 0, opens: ['cellar'] },
            { id: 'nobodys', opens: [] },
          ];
          const mine = mapsOf(all, camp);
          c.eq(mine.map((m) => m.id), ['old', 'town', 'cellar', 'fort'],
            'the one from 3.0 first, then as the DM put them, and no other campaign\'s');
          c.eq(mapsOf(all, { id: 'c', mapId: null }).some((m) => m.id === 'nobodys'), false, 'a map of nobody is not guessed at');
          const way = (id, from) => trailTo(mine, id, from).map((m) => m.id);
          c.eq(way('cellar'), ['old', 'town', 'cellar'], 'World, Town, Cellar');
          c.eq(way('cellar', new Map([['cellar', 'fort']])), ['old', 'fort', 'cellar'], 'by the way it was reached');
          c.eq(way('old'), ['old'], 'the top is only itself');
          c.eq(way('gone'), [], 'a map that is gone has no trail');
          const ring = [{ id: 'a', opens: ['b'] }, { id: 'b', opens: ['a'] }];
          c.eq(trailTo(ring, 'a').map((m) => m.id), ['b', 'a'], 'two that open each other end');
        },
      },
      {
        id: 'map_editor_only_on_the_editable_face',
        title: 'Clicking a pin opens an editor for the DM and only a label for a player',
        async run(c, { map }) {
          c.feature('map');
          const host = document.createElement('div');
          document.body.append(host);
          const record = { id: 'm', image: 'data:image/gif;base64,R0lGODlhAQABAAAAACw=',
            pins: [{ id: 'p1', kind: 'npc', label: 'Mayor', x: 0.1, y: 0.1, revealed: true }] };
          const changes = [];
          try {
            map.mapView(host, { record, editable: true, onChange: (r) => changes.push(r) });
            host.querySelector('button.map-pin').click();
            const editor = host.querySelector('.map-editor');
            c.ok(editor && !editor.hidden, 'the editor opens');
            c.ok(editor.querySelector('input[aria-label="Pin label"]'), 'with a label field');
            c.ok(editor.querySelector('select[aria-label="Pin kind"]'), 'a kind picker');
            const reveal = [...editor.querySelectorAll('button')]
              .find((b) => /^(Revealed|Hidden)$/.test(b.textContent.trim()));
            c.eq(reveal?.textContent.trim(), 'Revealed', 'and the reveal toggle reads the pin');
            reveal.click();
            c.eq(record.pins[0].revealed, false, 'toggling hides the pin');
            c.eq(changes.length, 1, 'and reports one change, not one per redraw');
            c.ok(host.querySelector('button.map-pin').classList.contains('hidden-pin'),
              'the pin redraws as hidden');
            host.querySelector('button.map-pin').click();
            c.ok(editor.hidden, 'clicking again closes the editor');
            host.innerHTML = '';

            map.mapView(host, { record, editable: false, onChange: (r) => changes.push(r) });
            host.querySelector('button.map-pin').click();
            const ro = host.querySelector('.map-editor');
            c.ok(ro && !ro.hidden, 'a player sees the label');
            c.eq(ro.querySelectorAll('input, select, button').length, 0,
              'and nothing to edit with');
            c.eq(changes.length, 1, 'and nothing was written');
          } finally { host.remove(); }
        },
      },
      {
        id: 'map_card_says_only_what_was_sent',
        title: 'A tapped pin says what it is, what to read and what it opens',
        async run(c, { map }) {
          c.feature('map');
          const host = document.createElement('div');
          document.body.append(host);
          const pin = (id, more) => ({ id, kind: 'location', label: id, x: 0.1, y: 0.1, revealed: true, ...more });
          const record = { id: 'm', image: 'data:image/gif;base64,R0lGODlhAQABAAAAACw=', pins: [
            pin('Mill', { tell: 'It never turns.', linkKind: 'region', linkId: 'r1' }),
            pin('Fort', { kind: 'faction', linkKind: 'faction', linkId: 'f1' }),
            pin('Well', { linkKind: 'faction', linkId: 'f-gone' })] };
          const campaign = { id: 'c', regions: [{ id: 'r1', name: 'The Vale', terrain: 'forest' }],
            factions: [{ id: 'f1', name: 'Wardens', standing: 3, public: true }] };
          const card = () => host.querySelector('.map-editor');
          const tap = (i) => host.querySelectorAll('button.map-pin')[i].click();
          const mount = () => map.mapView(host, { record, campaign, viewKey: 'gym:card' });
          try {
            const view = mount();
            c.ok(card().hidden, 'no card before a tap');
            tap(0);
            c.ok(['Mill', 'Place', 'It never turns.', 'The Vale'].every((w) => card().textContent.includes(w)),
              'name, kind, words and the region', card().textContent);
            tap(1);
            c.ok(/Faction.*Wardens.*\+3/.test(card().textContent), 'a faction with its regard', card().textContent);
            tap(2);
            c.ok(card().querySelector('.map-card-link').hidden, 'a link to nothing names nothing');
            view.destroy();
            mount();
            c.ok(card().textContent.includes('Well'), 'a redraw keeps the card open');
          } finally { host.remove(); }
        },
      },
      {
        id: 'map_pin_note_and_link',
        title: 'The DM types a note and picks what a pin opens',
        async run(c, { map }) {
          c.feature('map');
          const host = document.createElement('div');
          document.body.append(host);
          // A pin as 3.0.0 saved it: no linkKind, no tell.
          const record = { id: 'm', image: 'data:image/gif;base64,R0lGODlhAQABAAAAACw=',
            pins: [{ id: 'p1', kind: 'npc', label: 'Mill', x: 0.1, y: 0.1, revealed: true, note: 'Old', linkId: null }] };
          const campaign = { id: 'c', regions: [{ id: 'r1', name: 'The Vale' }],
            factions: [{ id: 'f1', name: 'The Veil', public: false }] };
          const saves = [];
          try {
            map.mapView(host, { record, campaign, editable: true, onChange: (r) => { saves.push(structuredClone(r.pins[0])); } });
            host.querySelector('button.map-pin').click();
            const field = (name) => host.querySelector(`[aria-label="${name}"]`);
            c.eq(field('Your note').value, 'Old', 'the note is read in the editor');
            const type = async (name, words) => {
              field(name).value = words;
              field(name).dispatchEvent(new Event('change'));
              await new Promise((r) => { setTimeout(r); });
            };
            await type('Your note', 'Smugglers below');
            await type('What players read', 'A wheel.');
            c.eq([saves.at(-1)?.note, saves.at(-1)?.tell], ['Smugglers below', 'A wheel.'], 'both are saved');
            const opens = field('Opens');
            c.ok([...opens.options].some((o) => o.text === 'The Veil (hidden from players)'),
              'a hidden faction says so', opens.textContent);
            opens.value = 'region:r1';
            opens.dispatchEvent(new Event('change'));
            c.eq([saves.at(-1).linkKind, saves.at(-1).linkId], ['region', 'r1'], 'the link is a kind and an id');
            opens.value = '';
            opens.dispatchEvent(new Event('change'));
            c.eq([saves.at(-1).linkKind, saves.at(-1).linkId], [null, null], 'and can be nothing again');
          } finally { host.remove(); }
        },
      },
    ],
  },

  /* ---------------- a market that moves ---------------------------- */
  {
    id: 'moving_market',
    title: 'A market that moves',
    why: 'A shop is written once, and its shelf, its prices and its regard are worked out from '
       + 'the day and the Story. Nothing is saved that could be looked at, so a rule that '
       + 'stopped working would look like a quiet week.',
    scenarios: [
      {
        id: 'the_shelf_fills_again',
        title: 'Goods come in as the days pass, by the size of the place, and nothing is written',
        async run(c, { market }) {
          c.feature('shop', 'economy', 'restock');
          const { nextCart, comesBack } = await import('../modes/shop/market.js');
          const row = (key, qty, more = {}) => ({ key, name: key, kind: 'gear', qty, priceCp: 100, ...more });
          const shop = { id: 'shop-a1', size: 'town', stock: [row('0-rope', 5), row('0-cloak', 1, { kind: 'magic', rarity: 'Uncommon' }),
            row('3-crown', 1, { kind: 'magic', rarity: 'Legendary' })] };
          const before = structuredClone(shop);
          const sold = (stockKey, day) => ({ type: 'purchase', characterId: 'h', payload: { shopId: 'shop-a1', stockKey, day } });
          const log = [...Array.from({ length: 6 }, () => sold('0-rope', 1)), sold('0-rope', 3), sold('0-cloak', 1), sold('3-crown', 1)];
          const left = (key, day) => market.standing(shop, log, null, day).left[key];
          c.eq([1, 2, 3, 6, 10].map((d) => left('0-rope', d)), [0, 1, 1, 3, 5],
            'a town\'s cart comes every four days with two of a thing, and six sold of five leave a debt of five');
          c.eq([nextCart(shop, 1), nextCart(shop, 2), nextCart(shop, null)], [2, 6, null], 'the day of the next one can be said, where days are counted');
          c.eq([left('0-cloak', 1), left('0-cloak', 2)], [0, 1], 'a rarer thing comes back by chance, the same chance on every screen');
          c.eq([left('3-crown', 1), left('3-crown', 4000)], [0, 0], 'and a legend never does');
          c.eq(shop.stock.map(comesBack), ['yes', 'perhaps', 'no'], 'which is what the shelf says of each');
          c.eq([left('0-rope', 10), left('0-rope', 1)], [5, 0], 'a day set back has the shelf of that day');
          c.eq(left('0-rope', null), 0, 'with no days counted nothing comes in');
          c.same(shop, before, 'and the shop is as it was written');
          const t0 = performance.now();
          const old = market.standing({ ...shop, size: 'city' }, log, null, 1e6).left;
          c.ok(old['0-rope'] === 5 && performance.now() - t0 < 500, 'a million days on it is still quick');
        },
      },
      {
        id: 'an_old_shop_is_priced_again',
        title: 'A shop from before prices were put right gets them with one press',
        async run(c) {
          c.feature('shop', 'economy');
          const stock = await import('../modes/shop/stock.js');
          const catalog = await stock.loadCatalog();
          const old = { id: 'o', type: 'smith', size: 'town', stock: [
            { key: '0-longsword', name: 'Longsword', kind: 'weapon', qty: 2, priceCp: 1433, costCp: 1500 },
            { key: '1-heirloom', name: 'Grandfather\'s Axe', kind: 'weapon', qty: 1, priceCp: 77, costCp: 77, reserve: true }] };
          c.ok(stock.wasPricedBefore(old), 'it is offered');
          const { shop, changed, unknown } = stock.priceAgain(old, catalog);
          c.eq([shop.stock[0].priceCp, shop.stock[0].qty, changed], [1600, 2, 1], 'the sword asks what a smith asks for it, and is no fewer');
          c.eq([shop.stock[1], unknown], [old.stock[1], 1], 'what no book has keeps its price');
          c.ok(!stock.wasPricedBefore(shop), 'and it is not offered twice');
          c.eq(stock.priceAgain(shop, catalog).shop.stock, shop.stock, 'nor would twice be another price');
          c.ok(!stock.wasPricedBefore(stock.makeShop(catalog, 'smith', 'town')), 'a shop made now is never offered it');
        },
      },
      {
        id: 'what_is_bought_up_gets_dearer',
        title: 'Demand raises a price and wears off, and buying to sell never makes coin',
        async run(c) {
          c.feature('shop', 'economy', 'demand');
          const { askingPrice, demandFor, goodOf, hereOf, purchaseEvent } = await import('../modes/shop/market.js');
          const { offerFor } = await import('../modes/shop/pricing.js');
          const { carry } = await import('../modes/shop/stock.js');
          const on = (day, region = 'vale', priceMod = 1) => ({ id: 'c', day, currentRegionId: region, regions: [{ id: region, name: region, priceMod }] });
          const row = { key: '0-rope', name: 'Rope', kind: 'gear', qty: 12, priceCp: 100 };
          const shop = { id: 's', size: 'city', standing: 0, stock: [row] };
          const buy = (priceCp, campaign, at = shop) => purchaseEvent({ shop: at, row, name: row.name, priceCp, characterId: 'h' }, campaign);
          const asks = (events, campaign) => askingPrice(shop, row, events, hereOf(campaign), 'h').priceCp;
          const one = [buy(100, on(5), { ...shop, id: 'another' })];
          c.eq([asks([], on(5)), asks(one, on(5)), asks(one, on(15))], [100, 110, 100], 'one bought in any shop of the region is felt that day, and is over in ten');
          c.eq([asks(one, on(5, 'coast')), asks(one, null)], [100, 100], 'in another region it is not, nor where there is no campaign');
          const many = Array.from({ length: 30 }, () => buy(100, on(5)));
          c.eq(demandFor(goodOf(row), many, hereOf(on(5))).factor, 1.5, 'and it never goes past half as much again');
          // Bought by the dearest friend where it is cheapest, sold where it is dearest.
          const dear = { ...shop, standing: 10, haggle: { most: 20 } };
          const events = [{ type: 'haggle', characterId: 'h', payload: { shopId: 's', attitude: 20, day: 1 } }];
          let purse = 0;
          for (let i = 0; i < 10; i += 1) {
            const { priceCp } = askingPrice(dear, row, events, hereOf(on(5, 'vale', 0.5)), 'h');
            events.push(buy(priceCp, on(5, 'vale', 0.5), dear));
            purse += offerFor(carry(row, priceCp), hereOf(on(5, 'coast', 2)).regionMod) - priceCp;
          }
          c.ok(purse <= 0, 'ten bought and sold back leave no more coin than before', String(purse));
        },
      },
      {
        id: 'good_custom_raises_a_regard',
        title: 'Good custom raises a shop\'s regard by one step, and the DM\'s word is the last',
        async run(c) {
          c.feature('shop', 'reputation', 'custom');
          const { followFaction, purchaseEvent, regardNow, setCustom, setRegard } = await import('../modes/shop/market.js');
          const { onShelf } = await import('../modes/shop/stock.js');
          const row = { key: '0-rope', name: 'Rope', kind: 'gear', qty: 1, priceCp: 100 };
          const shop = { id: 's', size: 'town', standing: 0, stock: [row, { ...row, key: '1-gem', reserve: true }] };
          const spend = (priceCp) => purchaseEvent({ shop, row, name: 'Rope', priceCp, characterId: 'h' }, null);
          const now = (s, ...coins) => regardNow(s, coins.map(spend)).now;
          c.eq([now(shop, 49999), now(shop, 25000, 25000), now(shop, 900000)], [0, 2, 2], 'at 500 GP a town\'s shop is friendly, and more buys no more');
          c.eq([-3, 4, -8, 8].map((standing) => now({ ...shop, standing }, 50000)), [-1, 6, -8, 8],
            'one step from where it stood; the hostile sell nothing, and above revered there is nothing');
          c.eq([now(setRegard(shop, 1, 50000), 50000), now(setRegard(shop, 1, 50000), 50000, 50000)], [1, 2], 'what the DM types stands, and custom counts anew');
          c.eq([now(setCustom(shop, false, 0), 50000), now(followFaction(shop, { id: 'f', standing: 1 }, 0), 50000)], [0, 1],
            'nothing is raised where the DM took it off, or where the shop follows a faction');
          c.eq(regardNow({ ...shop, regard: 2 }, []).now, 2, 'a phone that is told the regard counts nothing itself');
          c.eq(onShelf(shop).map((i) => i.key), ['0-rope'], 'and what is kept for friends goes by the number the DM set');
        },
      },
      {
        id: 'three_ways_to_haggle',
        title: 'Persuasion, Intimidation and Deception each cost what they cost',
        async run(c) {
          c.feature('shop', 'haggle');
          const { haggleDoor, haggleEvent, tryHaggle } = await import('../modes/shop/market.js');
          const shop = { id: 's', name: 'S', standing: 0, haggle: { dc: 12 }, custom: { on: false, from: 0 }, stock: [] };
          const on = (day) => ({ id: 'c', day });
          const attempt = (way, faces, { log = [], day = 3, s = shop } = {}) => {
            const dice = [...faces];
            const got = tryHaggle(s, log, 'h', day, way, { mod: 2, rng: { die: () => dice.shift() } });
            return { ...got, log: got.ok ? [...log, haggleEvent(s, 'h', got, on(day))] : log };
          };
          const won = attempt('persuasion', [10]);
          c.eq([won.success, won.roll, won.attitude, attempt('persuasion', [9]).success], [true, 12, 7, false], 'the DM\'s number is the one to reach');
          const [talk, threat, lie] = ['persuasion', 'intimidation', 'deception'].map((way) => attempt(way, [2]));
          c.eq([talk.attitude, threat.attitude, lie.attitude], [-5, -10, -5], 'a threat that fails costs twice as much');
          c.eq([attempt('persuasion', [20], talk).why, attempt('intimidation', [20], talk).ok, attempt('persuasion', [20], { log: talk.log, day: 4 }).ok],
            ['failed', true, true], 'a way that failed is shut for the day, and the others are not');
          c.eq([haggleDoor(shop, lie.log, 'h', 3).why, haggleDoor(shop, lie.log, 'other', 3).open], ['caught', true], 'a lie found out ends the day, for the one who told it');
          const friend = attempt('persuasion', [3, 18], { s: { ...shop, standing: 3 } });
          c.eq([friend.nat, friend.success], [18, true], 'a friend is asked with Advantage');
          c.eq([attempt('bribery', [20]).why, attempt('persuasion', [20], { s: { ...shop, standing: -3 } }).why], ['way', 'regard'], 'and there is no fourth way, nor any with the unfriendly');
        },
      },
    ],
  },

  /* ---------------- standings that ripple -------------------------- */
  {
    id: 'ripples',
    title: 'A standing that ripples',
    why: 'What a change of one faction\'s standing does to those tied to it is only suggested, and '
       + 'is kept out of the players\' sight. One that ran on by itself, or was done twice, would '
       + 'move a world the DM thought was still.',
    scenarios: [
      {
        id: 'a_change_is_suggested',
        title: 'A friend follows and an enemy goes the other way, once the DM says so',
        async run(c) {
          c.feature('world', 'ripples', 'ties');
          const { answering, ripplesOf, rippling, standAt } = await import('../core/ripples.js');
          const tie = (id, feeling) => ({ id: `t-${id}`, to: { kind: 'factions', id }, words: 'knows', way: 'out', feeling });
          let camp = { id: 'c', day: 4, factions: [
            { id: 'salt', name: 'Salt Guild', standing: 0, ties: [tie('watch', 2), tie('veil', -1)] },
            { id: 'watch', name: 'Harbour Watch', standing: 0, ties: [tie('crown', 2)] },
            { id: 'veil', name: 'The Veil', standing: -10 }, { id: 'crown', name: 'The Crown', standing: 0 }] };
          const save = (change) => { camp = rippling(change)(camp) ?? camp; };
          const says = () => ripplesOf(camp).map((r) => [r.from, r.to, r.moved, r.by]);
          const stands = () => camp.factions.map((f) => f.standing);
          save(standAt('salt', 1));
          c.eq([says(), stands()], [[], [1, 0, -10, 0]], 'a small change suggests nothing yet');
          save(standAt('salt', 4));
          c.eq(says(), [['salt', 'watch', 4, 2]], 'four up is two for a dear friend, and an enemy at the end of the scale has nowhere to go');
          c.eq(stands(), [4, 0, -10, 0], 'and nobody has moved but the one the DM moved');
          const stale = answering('salt>watch', 1, true);
          save(stale.change);
          c.eq([stale.done(), stands()[1]], [null, 0], 'a yes to what is no longer so does nothing');
          const yes = answering('salt>watch', 2, true);
          save(yes.change);
          c.eq([yes.done(), stands(), says()], [{ factionId: 'watch', value: 2 }, [4, 2, -10, 0], []], 'accepted, it is done, and goes no further than one tie');
          const twice = answering('salt>watch', 2, true);
          save(twice.change);
          c.eq([twice.done(), stands()[1]], [null, 2], 'the second screen to say yes finds it gone');
          save(standAt('salt', 0));
          c.eq(says(), [['salt', 'watch', -4, -2]], 'taken back, the way back is suggested where it was done, and nothing where it was not');
          save(answering('salt>watch', -2, false).change);
          c.eq([says(), stands()[1]], [[], 2], 'and left, it is gone and nothing has moved');
        },
      },
      {
        id: 'two_presses_one_answer',
        title: 'Do it pressed twice moves the standing once, with the shop that follows it',
        async run(c, { db }) {
          c.feature('world', 'ripples', 'shop');
          const { answering, ripplesOf, standAt } = await import('../core/ripples.js');
          const { changeCampaign } = await import('../core/campaign.js');
          const seen = await db.put('campaigns', { id: 'gym-ripple', name: 'Gym', day: 1, factions: [
            { id: 'salt', name: 'Salt Guild', standing: 0, ties: [{ id: 't', to: { kind: 'factions', id: 'watch' }, words: 'friend of', way: 'out', feeling: 2 }] },
            { id: 'watch', name: 'Harbour Watch', standing: 0 }] });
          await db.put('shops', { id: 'gym-ripple-shop', campaignId: 'gym-ripple', factionId: 'watch', standing: 0, stock: [] });
          try {
            const both = await changeCampaign(structuredClone(seen), standAt('salt', 8));
            c.eq(ripplesOf(both).map((r) => [r.id, r.by]), [['salt>watch', 4]], 'a standing set on the Deck is saved with what it suggests');
            const [one, two] = [answering('salt>watch', 4, true), answering('salt>watch', 4, true)];
            const [, last] = await Promise.all([one, two].map((a) => changeCampaign(structuredClone(both), a.change)));
            c.eq([one.done(), two.done(), last.factions[1].standing, ripplesOf(last).length], [{ factionId: 'watch', value: 4 }, null, 4, 0],
              'the first press is done, and the second finds it answered');
            c.eq((await db.get('shops', 'gym-ripple-shop')).standing, 4, 'the shop that follows has moved with it');
          } finally {
            await db.del('campaigns', 'gym-ripple');
            await db.del('shops', 'gym-ripple-shop');
          }
        },
      },
      {
        id: 'a_strike_ripples_too',
        title: 'A clock that strikes suggests the same as the DM\'s own hand',
        async run(c) {
          c.feature('world', 'ripples', 'clocks');
          const { ripplesOf, rippling } = await import('../core/ripples.js');
          const { fillClock } = await import('../core/strikes.js');
          const camp = { id: 'c', day: 5, factions: [{ id: 'f', name: 'The Veil', standing: 0 },
            { id: 'g', name: 'Wardens', standing: 1, ties: [{ id: 't', to: { kind: 'factions', id: 'f' }, words: 'hates', way: 'both', feeling: -2 }] }],
          clocks: [{ id: 'k', label: 'Siege', size: 2, filled: 0, strikes: [{ id: 'a', kind: 'standing', factionId: 'f', by: 6 }] }] };
          const after = rippling((now) => { fillClock(now, 'k', 2); })(camp);
          c.eq(after.factions.map((f) => f.standing), [6, 1], 'the strike moves the one it names');
          c.eq(ripplesOf(after).map((r) => [r.to, r.by, r.value]), [['g', -3, -2]], 'and asks about the one tied to it, on whichever record the tie is');
        },
      },
      {
        id: 'a_standing_has_one_name',
        title: 'Hostile to Revered, in the same words wherever a standing is said',
        async run(c, { events }) {
          c.feature('world', 'reputation');
          const { describe } = events;
          const { standingWords } = await import('../core/regard.js');
          const { buildMetric } = await import('../core/chartdata.js');
          const { readWorld } = await import('../core/ties.js');
          c.eq([-7, -2, 0, 3, 10, 44, null, '3'].map(standingWords),
            ['Hostile (-7)', 'Unfriendly (-2)', 'Neutral (0)', 'Friendly (+3)', 'Revered (+10)', 'Revered (+10)', 'Neutral (0)', 'Neutral (0)'],
            'the step, and the number it comes from; text is no number');
          const campaign = { id: 'c', day: 1, factions: [{ id: 'f', name: 'The Veil', standing: 3, public: true }] };
          c.eq(describe('faction_standing', { factionId: 'f', value: 3 }), 'A faction: Friendly (+3)', 'the Story says it, and names nobody');
          c.eq(buildMetric('standings', [], { campaign, seat: 'player', form: 'diverging' }).rows.map((r) => r.note), ['Friendly'], 'so does the chart');
          c.ok(readWorld({ campaign }).ties.some((t) => t.words === 'stands at Friendly (+3) with'), 'and the web of ties');
        },
      },
    ],
  },
  /* ---------------- a thing nobody has named -------------------------- */
  {
    id: 'veil',
    title: 'A thing nobody has named yet',
    why: 'The DM hands over a grey ring. Until they say what it is, no number, no word '
       + 'and no field on anybody\'s screen may tell more than what it looks like.',
    scenarios: [
      {
        id: 'only_its_look_is_in_the_pack',
        title: 'The entry is made of the look, and a field nobody has heard of cannot come along',
        async run(c) {
          c.feature('inventory', 'magic-items');
          const { VEIL_KEYS, isVeiled, canVeil, veiledEntry } = await import('../core/veil.js');
          const equipment = await (await import('../core/db.js')).compendium('equipment');
          const thing = { name: 'Aegis of the Tides', kind: 'magic', rarity: 'rare', attunement: true, magical: true, bonus: 1, charges: { now: 3, max: 3 },
            effects: [{ type: 'ac_bonus', value: 1 }], text: 'It pulls at the sea.', costCp: 990000, someday: { tells: 'all' } };
          const of = (more = {}) => veiledEntry({ ...thing, ...more }, { name: ' A  grey thing ', text: 'Cold.' }, equipment, 'u-1');
          const bare = of();
          c.eq([Object.keys(bare).filter((k) => !VEIL_KEYS.includes(k)), bare.name, bare.costCp, bare.veil, isVeiled(bare)], [[], 'A grey thing', 0, 'u-1', true], 'its look and its token');
          const asks = (base, more) => { const e = of({ base, ...more }); return [e.base, e.strength ?? null, e.stealth ?? null, Object.keys(e).filter((k) => !VEIL_KEYS.includes(k)).length]; };
          c.eq([asks('Plate Armor', { strength: '--', stealth: '--' }), asks('Padded Armor'), asks('Shield', { stealth: 'Disadvantage' }), asks('Longsword', { strength: 'Str 19' })],
            [['Plate Armor', 'Str 15', 'Disadvantage', 0], ['Padded Armor', null, 'Disadvantage', 0], ['Shield', null, null, 0], ['Longsword', null, null, 0]],
            'plate, padded armour and a shield say what their plain base asks, and never what the thing does');
          c.ok(!JSON.stringify([bare, of({ base: 'Longsword' })]).match(/Tides|sea|990000|tells/), 'nothing of the thing is in it');
          c.eq([canVeil(thing), canVeil({ name: 'Rope', kind: 'gear' }), canVeil(null)], [true, false, false], 'a plain rope has nothing to keep back');
        },
      },
      {
        id: 'a_cover_that_tells',
        title: 'A cover with the true name in it is refused, and says why',
        async run(c) {
          c.feature('magic-items');
          const { coverProblems, COVER_WORDS } = await import('../core/veil.js');
          const thing = { name: 'Longsword +1', magic: 'Flame Tongue', kind: 'magic', rarity: 'rare' };
          const p = (name, text) => coverProblems(thing, { name, text });
          c.eq([p('An old blade', 'Warm to the hand.'), p('A FLAME-tongue!'), p('A blade', 'Some call it flame tongue.'), p('Flame tongues'), p('!?'), p('x'.repeat(81)), p('A blade', 'y'.repeat(601))],
            [[], ['tells'], ['tells'], [], ['name'], ['name'], ['text']], 'its name, or the magic in it, in the name or in the words');
          c.eq(coverProblems({ name: 'Rope' }, { name: 'Rope' }), ['plain', 'tells'], 'every fault at once');
          c.ok(p('Flame tongue').every((k) => COVER_WORDS[k]?.length > 10), 'each has words for the screen');
        },
      },
      {
        id: 'on_the_sheet_it_does_nothing',
        title: 'No attunement, charge, rule or recipe comes of a look, whatever it is called',
        async run(c, { sources }) {
          c.feature('inventory', 'attunement', 'item-effects', 'item-charges');
          const { wornEffects, needsAttunement, canAttune, countedWords } = await import('../core/items.js');
          const { chargeSpec, consumable } = await import('../core/charges.js');
          const { describeItem } = await import('../modes/shop/describe.js');
          const { compendium } = await import('../core/db.js');
          const [magicItems, equipment] = await Promise.all([compendium('magic-items'), compendium('equipment')]);
          const look = (name, more = {}) => ({ id: 'look', name, kind: 'gear', qty: 1, equipped: true, veil: 'u-1', ...more });
          const real = { id: 'real', name: 'Cloak of Protection', kind: 'magic', attunement: true, equipped: true, attuned: true };
          const ac = (...inventory) => derive(makeChar({ inventory }), sources).ac;
          c.eq([ac(look('Cloak of Protection', { attuned: true })) - ac(), ac(real) - ac(), ac(real, look('Cloak of Protection')) - ac()], [0, 1, 1],
            'a look with a real name adds nothing, and takes nothing from the real one beside it');
          c.eq(wornEffects({ inventory: [real, look('Cloak of Protection')] }).map((w) => [w.from, w.counted]).sort(), [[['look'], false], [['real'], true]], 'each has a line of its own');
          c.ok(!countedWords({ inventory: [look('Cloak of Protection')] }).look, 'the pack says nothing of numbers beside it');
          c.eq(magicItems.filter((m) => needsAttunement(look(m.name)) || chargeSpec(look(m.name)) || consumable(look(m.name)) || unmade(look(m.name, { kind: 'magic' }), { items: magicItems, equipment })).map((m) => m.name), [],
            'no name in the book gives it an Attune button, a charge, a Drink button or a choice of base');
          c.ok(!canAttune(makeChar({ inventory: [look('Cloak of Protection', { equipped: false })] }), 'look').ok, 'and it cannot be attuned to by hand');
          const facts = JSON.stringify(describeItem(look('Cloak of Protection', { kind: 'magic', text: 'Grey wool.' }), { items: magicItems, equipment }));
          c.ok(/Nobody has said what this is/.test(facts) && /Grey wool/.test(facts) && !/saving throws/.test(facts), 'its words are the DM\'s, not the book\'s', facts.slice(0, 200));
        },
      },
      {
        id: 'it_is_not_used_up_by_a_spell',
        title: 'A look called a diamond is not eaten by a spell, and may be shown for one',
        async run(c) {
          c.feature('inventory', 'cast-questions');
          const { findMaterial, loadMaterials, materialsFor } = await import('../core/materials.js');
          await loadMaterials();
          const has = (id, name, more) => Boolean(findMaterial([{ id: 'x', name, kind: 'gem', qty: 1, valueGp: 5000, ...more }], materialsFor({ id })[0]));
          c.ok(has('revivify', 'Diamond', {}), 'a plain diamond pays for Revivify');
          c.ok(!has('revivify', 'Diamond', { veil: 'u-1' }), 'a look of one is not used up');
          c.ok(has('identify', 'Pearl', { veil: 'u-1' }), 'and a look of a pearl may be shown');
        },
      },
      {
        id: 'said_in_its_place',
        title: 'Said, it becomes the thing where it lies, and the Story joins the two names',
        async run(c, { sources }) {
          c.feature('inventory', 'events');
          const { sayWhatItIs, itemKnownEvent } = await import('../core/veil.js');
          const { describe } = await import('../core/events.js');
          const look = { id: 'a', name: 'A grey cloak', kind: 'gear', qty: 1, equipped: true, note: 'from the well', veil: 'u-1' };
          const record = { state: 'veiled', veil: 'u-1', cover: { name: 'A grey cloak' },
            thing: { name: 'Cloak of Protection', kind: 'magic', attunement: true, rarity: 'uncommon' } };
          const hero = makeChar({ inventory: [{ id: 'r', name: 'Rope' }, look, { ...look, id: 'b', veil: 'u-2' }] });
          const { character, said } = sayWhatItIs(hero, record);
          c.eq([said, character.inventory.map((i) => i.name)], [['a'], ['Rope', 'Cloak of Protection', 'A grey cloak']], 'the one with its token, in its place, and not the one that only looks like it');
          c.eq([character.inventory[1].note, character.inventory[1].equipped, character.inventory[1].veil ?? null], ['from the well', true, null], 'the holder\'s note stays and the token goes');
          c.eq(derive({ ...character, inventory: character.inventory.map((i) => ({ ...i, attuned: i.id === 'a' })) }, sources).ac - derive(hero, sources).ac, 1, 'and now it counts');
          c.ok(sayWhatItIs(hero, { ...record, state: 'waiting' }).character === hero, 'one that was not handed over veiled changes nothing');
          c.eq([12, '3', 2.5, null, undefined].map((day) => itemKnownEvent('kim', record, { day }).payload.day ?? null), [12, null, null, null, null], 'a day that is no whole number is left out');
          c.ok(/A grey cloak is Cloak of Protection/.test(describe('item_known', itemKnownEvent('kim', record, null).payload)), 'the Story says both names');
        },
      },
      {
        id: 'a_drawer_goes_round_in_a_backup',
        title: 'A backup holds the drawer whole, and an older app refuses it in words',
        async run(c) {
          c.feature('storage', 'backup');
          const { MemoryAdapter } = await import('../core/db.js');
          const { makeBackup, planRestore, readFile, restore } = await import('../core/transfer.js');
          const record = { id: 'mk-1', campaignId: 'c', state: 'veiled', veil: 'u-1', cover: { name: 'A grey ring', text: '' }, thing: { name: 'Ring of Tides', effects: [{ type: 'ac_bonus', value: 1 }] } };
          const look = { id: 'a', name: 'A grey ring', veil: 'u-1' };
          const a = new MemoryAdapter();
          await a.put('drawer', { ...record });
          await a.put('characters', makeChar({ id: 'kim', inventory: [look] }));
          const file = await makeBackup(a);
          c.eq(file.version, 4, '3.10 reads up to 3, and would leave the drawer out without a word');
          const b = new MemoryAdapter();
          await restore(b, await planRestore(b, readFile(JSON.stringify(file))));
          const { updatedAt, ...back } = await b.get('drawer', 'mk-1');
          c.eq(back, record, 'the thing, its cover and its token');
          c.eq((await b.get('characters', 'kim')).inventory, [look], 'and the hero has only its look');
          await a.del('drawer', 'mk-1');
          c.ok((await makeBackup(a)).version < 4, 'with nothing in the drawer an older app still opens it');
        },
      },
    ],
  },
  /* ---------------- a made thing ---------------------------------- */
  {
    id: 'making',
    title: 'The DM makes a thing',
    why: 'A made thing has to be worth what the book would ask, do what it says, and still be '
       + 'itself when it has been over a counter: a DM\'s own ring once lost its rule there (R114).',
    scenarios: [
      {
        id: 'a_recipe_comes_to_a_thing',
        title: 'A base, one or two properties and a quirk come to one name, one rarity and one price',
        async run(c, { sources, magicItems, making }) {
          c.feature('making', 'items', 'shop');
          const m = { ...await import('../modes/shop/making.js'), ...making };
          const books = { equipment: sources.equipment, items: magicItems };
          const quirk = { id: 'candle' };
          const made = (base, ids, more = {}) => m.makeItem({ base, properties: ids.map((id) => ({ id })), quirk, ...more }, books).item;
          c.eq(m.basesOf(books.equipment).length, 59, 'every weapon, armour and shield of the book, and eight worn things');
          const sword = made('longsword', ['edge-1']);
          c.eq([sword.name, sword.rarity, sword.costCp, sword.bonus, sword.damage, sword.attunement],
            ['Truehoned Longsword', 'Uncommon', 41500, 1, '1d8 Slashing', false], 'the value of its rarity, and the plain sword under it');
          const ring = made('ring', ['ward-1', 'climb']);
          c.eq([ring.name, ring.rarity, ring.costCp, ring.attunement], ['Watchful Ring of the Gecko', 'Rare', 400000, true],
            'two Uncommon properties make a Rare thing');
          c.ok(ring.text.endsWith('\n\n_Quirk._ Candles lean toward it.'), 'and its quirk stands last in its words');
          const plate = made('plate-armor', ['glow']);
          c.eq([plate.costCp > 150000, plate.strength, plate.stealth], [true, 'Str 15', 'Disadvantage'],
            'made plate costs more than plain, and is as heavy and as loud');
          c.eq(['strength', 'stealth'].filter((f) => f in made('chain-shirt', ['glow'])), [], 'a chain shirt asks for neither');
          c.eq([made('ring', ['swim'], { name: '  The  Wet One ' }).name, made('ring', ['swim'], { name: '   ' }).name],
            ['The Wet One', 'Otterquick Ring'], 'the DM\'s own name is kept, and spaces are none');
          const wrong = (recipe) => m.makeProblems({ base: 'ring', properties: [{ id: 'swim' }], quirk, ...recipe }, books);
          c.eq([wrong({}), wrong({ base: 'shield' }), wrong({ properties: [{ id: 'ward-1' }, { id: 'ward-2' }] }), wrong({ properties: [{ id: 'proof' }] }),
            wrong({ name: 'Ring of Protection' }), wrong({ quirk: null, properties: [] }), m.makeProblems(null, books)],
          [[], ['fit'], ['twice'], ['type'], ['taken'], ['none', 'quirk'], ['base', 'none', 'quirk']], 'and what is wrong is said, in one order');
        },
      },
      {
        id: 'roll_one',
        title: 'A thing made by chance is one that can be, and the same for the same seed',
        async run(c, { sources, magicItems, making }) {
          c.feature('making');
          const m = { ...await import('../modes/shop/making.js'), ...making };
          const books = { equipment: sources.equipment, items: magicItems };
          const roll = (seed, more = {}) => m.rollRecipe({ seed, fits: null, rarity: null, ...more }, books);
          const twelve = [...Array(12)].map((_, i) => JSON.stringify(roll(i + 1)));
          c.eq(twelve, [...Array(12)].map((_, i) => JSON.stringify(roll(i + 1))), 'the same seed gives the same thing');
          c.ok(new Set(twelve).size >= 8, 'and other seeds give others', String(new Set(twelve).size));
          c.eq(twelve.flatMap((r) => m.makeProblems(JSON.parse(r), books)), [], 'none has anything wrong with it');
          c.eq(['weapon', 'shield', 'armor', 'worn'].map((fits) => {
            const r = roll(3, { fits, rarity: 'Legendary' });
            return r && m.makeItem(r, books).item.rarity;
          }), [null, null, 'Legendary', 'Legendary'], 'no weapon and no shield comes to Legendary, and it says so');
        },
      },
      {
        id: 'worn_it_does_what_it_says',
        title: 'A made thing on a hero does what its words say, once it counts',
        async run(c, { sources, magicItems, making }) {
          c.feature('making', 'derive', 'items');
          const m = { ...await import('../modes/shop/making.js'), ...making };
          const { carry } = await import('../modes/shop/stock.js');
          const books = { equipment: sources.equipment, items: magicItems };
          const it = (base, ids, more = {}) => ({ ...carry(m.makeItem({ base, properties: ids.map((id) => ({ id })), quirk: { id: 'salt' } }, books).item),
            equipped: true, attuned: true, ...more });
          const see = (...inventory) => derive(makeChar({ inventory }), sources);
          const bare = see();
          const ring = see(it('ring', ['ward-1', 'might-19']));
          c.eq([ring.ac - bare.ac, ring.abilities.str], [1, 19], 'a Watchful Ring of the Ox: +1 to Armor Class, and Strength 19');
          c.eq(see(it('ring', ['ward-1', 'might-19'], { attuned: false })).ac, bare.ac, 'not attuned to, it does nothing');
          const hit = (more) => see(it('longsword', ['edge-2', 'quick'], more)).attacks.find((a) => /Longsword/.test(a.name)).attackBonus;
          c.eq(hit() - hit({ attuned: false }), 2, 'a Starhoned sword that asks for attunement gives its +2 only then');
          c.eq(see(it('shield', ['boss-1'])).ac - bare.ac, 3, 'a Steadfast Shield is a shield and one more');
        },
      },
      {
        id: 'over_the_counter_it_stays_itself',
        title: 'A made thing, and a DM\'s own, have their words and rules when they are bought',
        async run(c, { sources, magicItems, making }) {
          c.feature('making', 'shop', 'market', 'inventory');
          const m = { ...await import('../modes/shop/making.js'), ...making };
          const stock = await import('../modes/shop/stock.js');
          const market = await import('../modes/shop/market.js');
          const { describeItem } = await import('../modes/shop/describe.js');
          const books = { equipment: sources.equipment, items: magicItems };
          const shop = { id: 'gym-shop', name: 'Gym', type: 'general', size: 'city', holdBack: false, stock: [] };
          const shelve = (item, priceCp = 500000) => stock.editShelf(shop, { op: 'add', item: { ...item, id: 'thing' }, priceCp }).stock[0];
          const made = m.makeItem({ base: 'longsword', properties: [{ id: 'edge-1' }], quirk: { id: 'moths' } }, books).item;
          const row = shelve(made);
          c.ok(/^[0-9a-z]{1,8}-thing$/.test(row.key), 'the key of its row says neither its name nor its place', row.key);
          const bought = stock.carry(row, 500000);
          const want = { ...made, qty: 1, equipped: false, costCp: 500000 };
          c.eq(Object.keys({ ...want, ...bought }).filter((f) => f !== 'id' && JSON.stringify(bought[f]) !== JSON.stringify(want[f])), [],
            'the buyer gets every field of it, at the price that was paid, and nothing else');
          const own = { id: 'gym-sash', name: 'Gym Sash', kind: 'magic', rarity: 'Rare', custom: true, costCp: 400000, text: 'It is warm.',
            effects: [{ type: 'ac_bonus', value: 1, needsArmor: false }] };
          const kept = { key: '4-gym-sash', name: 'Gym Sash', kind: 'magic', rarity: 'Rare', costCp: 400000, qty: 1, priceCp: 460000,
            text: own.text, effects: own.effects };
          for (const [from, said] of [[shelve(own), 'a shelf of today'], [kept, 'a shelf that 3.8 kept']]) {
            const got = stock.carry(from, 460000);
            c.eq([got.text, got.effects, 'custom' in got], [own.text, own.effects, false], `a DM's own thing keeps its words and its +1 from ${said}`);
          }
          const tongue = forge(magicItems.find((i) => i.name === 'Flame Tongue'),
            { ...sources.equipment.weapons.find((w) => w.id === 'longsword'), kind: 'weapon' }, { bonus: 0 });
          const burning = stock.carry(shelve(tongue));
          c.eq([burning.name, burning.magic], ['Flame Tongue (Longsword)', 'Flame Tongue'], 'a book\'s own name for a made weapon is bought with it');
          c.ok(/Fire damage/.test(describeItem(burning, books).text), 'so its Fire damage is still told');
          const open = { ...shop, stock: [{ ...row, qty: 2 }, { ...shelve(sources.equipment.weapons.find((w) => w.id === 'longsword')), qty: 2 }] };
          const sold = open.stock.flatMap((r) => [1, 2].map(() => market.purchaseEvent({ shop: open, row: r, priceCp: 1 }, { id: 'c', day: 1 })));
          c.eq(Object.values(stock.standing(open, sold, null, 365).left), [0, 2], 'a year on the plain sword is back, and the made one is not');
        },
      },
    ],
  },
  /* ---------------- the DM's drawer --------------------------------- */
  {
    id: 'drawer',
    title: 'The drawer: kept, given once, and said when the DM says it',
    why: 'Two saves make one gift. Whichever of them is lost, nobody may get a thing twice, '
       + 'nobody may lose it, and no player may read what the DM has not said.',
    scenarios: [
      {
        id: 'moves_and_refusals',
        title: 'Every move does the whole of it, or gives the same record back and says why',
        async run(c, ctx) {
          c.feature('drawer');
          const { drawer, making, books } = await drawerParts(ctx);
          const { moveDrawer } = drawer;
          const rec = drawer.newRecord({ thing: making.makeItem(GECKO, books).item, made: GECKO, now: 'n' });
          const token = drawer.newToken();
          c.ok(/^mk-[0-9a-f]{16}$/.test(rec.id) && /^u-[0-9a-f]{16}$/.test(token) && token !== drawer.newToken(), 'ids and tokens are random, and say nothing');
          c.eq([rec.thing.rarity, rec.thing.costCp], ['Rare', 400000], 'two Uncommon properties make a Rare thing');
          const sword = making.makeItem({ base: 'longsword', properties: [{ id: 'edge-1' }], quirk: { id: 'hums' } }, books).item;
          c.eq(sword.costCp, 41500, 'and a made longsword costs its rarity and the longsword under it');
          const cover = { name: '  A  grey ring ', text: '' };
          const no = (r, op, why) => { const out = moveDrawer(r, op, books); c.ok(!out.ok && out.why === why && out.record === r, `${op.op} is refused for "${why}", and nothing moved`, `${out.why}`); };
          const go = (r, op) => { const out = moveDrawer(r, op, books); c.ok(out.ok && out.why === 'ok', `${op.op} is done`, out.why); return out.record; };
          const given = go(rec, { op: 'give', to: 'mira', day: 3 });
          c.eq([given.state, given.to, given.day], ['given', 'mira', 3], 'given, to whom and when');
          no(given, { op: 'give', to: 'bo' }, 'state');
          no(rec, { op: 'give', to: '' }, 'hero');
          no(given, { op: 'change', recipe: GECKO }, 'state');
          no({ ...rec, made: null }, { op: 'change', recipe: GECKO }, 'not made');
          no(rec, { op: 'change', recipe: { ...GECKO, quirk: null } }, 'problems');
          const hawk = go(rec, { op: 'change', recipe: { ...GECKO, properties: [{ id: 'hawk' }] } });
          c.eq([hawk.id, hawk.createdAt, hawk.thing.name], [rec.id, 'n', 'Hawkeyed Ring'], 'changed, it is the same record with another thing in it');
          no(rec, { op: 'veil', to: '', cover, veil: token }, 'hero');
          no(rec, { op: 'veil', to: 'mira', cover: { name: 'the WATCHFUL ring of the Gecko, perhaps' }, veil: token }, 'cover');
          no(rec, { op: 'veil', to: 'mira', cover, veil: 'u-1' }, 'token');
          const veiled = go(rec, { op: 'veil', to: 'mira', cover, veil: token, day: '3' });
          c.eq([veiled.cover, veiled.day], [{ name: 'A grey ring', text: '' }, null], 'the cover is tidied, and a day that is no whole number is none');
          no(rec, { op: 'shelf' }, 'shop');
          no(rec, { op: 'known', said: 1 }, 'state');
          no(veiled, { op: 'known', said: 0 }, 'nobody');
          const known = go(veiled, { op: 'known', said: 2, day: 5 });
          for (const r of [veiled, known]) {
            no(r, { op: 'back', held: 1 }, 'held');
            no(r, { op: 'back' }, 'held');
            no(r, { op: 'throw' }, 'held');
            no(r, { op: 'throw', held: 2 }, 'held');
          }
          c.eq(go(known, { op: 'back', held: 0 }), rec, 'taken back it is as it was before');
          c.eq(go(go(rec, { op: 'shelf', shopId: 's' }), { op: 'back' }), rec, 'off a shelf nobody is asked who holds it');
          c.eq(go(veiled, { op: 'throw', held: 0 }), null, 'thrown away there is nothing');
          no(rec, { op: 'back' }, 'state');
          no(rec, { op: 'lend' }, 'op');
          no(rec, { op: 'toString' }, 'op');
          c.eq(drawer.newRecord({ thing: { name: 'Pearl', kind: 'gem', valueGp: 100 } }), null, 'a gem is not put in the drawer');
          const odd = drawer.newRecord({ thing: { name: 'Orb', kind: 'magic', id: 'x', qty: 3, note: 'mine', custom: true, dmOnly: true, book: 'b', source: 's', charges: 2, ac: undefined } });
          c.eq(odd.thing, { name: 'Orb', kind: 'magic' }, 'a thing leaves behind what was one pack\'s, and where it came from');
          const here = drawer.drawerOf([{ ...rec, id: 'a', campaignId: 'x', createdAt: '1' }, { ...rec, id: 'b', createdAt: '2' }, { ...rec, id: 'c', campaignId: 'y' }, given], { id: 'x' });
          c.eq([here.waiting.map((r) => r.id), here.out.map((r) => r.id)], [['b', 'a'], [given.id]], 'a campaign has its own and those of none, the newest first');
        },
      },
      {
        id: 'the_look_is_not_the_thing',
        title: 'Veiled, a pack holds the look and nothing of the truth',
        async run(c, ctx) {
          c.feature('drawer', 'veil');
          const { drawer, making, veil, books } = await drawerParts(ctx);
          const thing = { ...making.makeItem(GECKO, books).item, nobodyHeardOf: 'SECRET' };
          const rec = drawer.newRecord({ thing, made: GECKO });
          const token = drawer.newToken();
          const out = drawer.handTo(rec, { id: 'mira', name: 'Mira', inventory: [] }, { cover: { name: 'A grey ring' }, token, equipment: books.equipment, campaign: { id: 'c', day: 4 } });
          c.eq(Object.keys(out.entry).filter((k) => !veil.VEIL_KEYS.includes(k)), [], 'the entry has only what a look may have');
          const told = JSON.stringify([out.hero, out.event]);
          c.eq(['Watchful', 'Gecko', 'SECRET', 'Rare', 'ac_bonus', rec.id].filter((w) => told.includes(w)), [], 'and neither the hero nor the Story has a word of the truth');
          c.eq([out.entry.veil, out.event.payload], [token, { items: ['A grey ring'], given: true, day: 4 }], 'but the token, and what it looks like');
          c.eq(out.record.thing, rec.thing, 'the truth stands whole in the drawer');
          for (const day of ['3', 2.5, null]) {
            const camp = { id: 'c', day };
            const plain = drawer.handTo(rec, { id: 'mira', name: 'Mira' }, { campaign: camp });
            const said = drawer.sayTo(out.record, out.hero, camp).event;
            c.ok(plain.ok && !('day' in plain.event.payload) && plain.record.day === null && !('day' in said.payload), `a campaign whose day is ${JSON.stringify(day)} gives the line no day`);
          }
        },
      },
      {
        id: 'out_of_a_hoard_onto_a_shelf',
        title: 'A DM\'s own ring and a Flame Tongue go through the drawer and over the counter whole',
        async run(c, ctx) {
          c.feature('drawer', 'shop', 'items');
          const { drawer, books } = await drawerParts(ctx);
          const { itemOf, hoardFromWords } = await import('../modes/dm/loot.js');
          const { carry, makeShop } = await import('../modes/shop/stock.js');
          const { describeItem } = await import('../modes/shop/describe.js');
          const own = { id: 'own', name: 'Gym Oak Ring', kind: 'Ring', rarity: 'Uncommon', attunement: false, custom: true, dmOnly: true, text: 'It warms the hand.', effects: [{ type: 'ac_bonus', value: 1, needsArmor: false }] };
          const hoard = hoardFromWords('a Gym Oak Ring', [own]);
          const ring = drawer.newRecord({ thing: itemOf(hoard, 0) });
          const flame = books.items.find((m) => m.name === 'Flame Tongue');
          const on = madeOn(flame, books.equipment);
          const sword = drawer.newRecord({ thing: forge(flame, on.bases.find((b) => b.name === 'Longsword'), on) });
          let draft = makeShop([], 'arcane', 'town');
          for (const [r, priceCp] of [[ring, 50000], [sword, 390000]]) {
            const next = drawer.putOnShelf(draft, r, { priceCp, qty: 1 });
            c.ok(next !== draft && next.stock.length === draft.stock.length + 1, `${r.thing.name} is on the shelf`);
            draft = next;
          }
          c.ok(drawer.putOnShelf(draft, ring, { priceCp: 100, qty: 1 }) === draft, 'one thing stands on one row');
          for (const how of [{ priceCp: 0, qty: 1 }, { priceCp: 100, qty: 100 }, { priceCp: 100 }, { priceCp: 1.5, qty: 1 }, {}]) {
            c.ok(drawer.putOnShelf(makeShop([], 'arcane', 'town'), ring, how).stock.length === 0, `${JSON.stringify(how)} puts nothing on a shelf`);
          }
          const { shop, drawn } = drawer.openDraft(draft);
          c.eq(drawn.map((d) => d.recordId), [ring.id, sword.id], 'the shop knows which rows came out of the drawer');
          c.ok(!('drawn' in shop) && !('holdBack' in shop) && !JSON.stringify(shop).includes(ring.id), 'and tells nobody');
          c.ok(shop.stock.every((r) => /^[0-9a-z]{1,8}-thing$/.test(r.key) && !('custom' in r)), 'a key says nothing of the thing');
          const [boughtRing, boughtSword] = shop.stock.map((r) => carry(r, r.priceCp));
          c.eq([boughtRing.text, boughtRing.effects, 'custom' in boughtRing], [own.text, own.effects, false], 'the buyer has the ring\'s words and its rule');
          const wearing = (inventory) => derive(makeChar({ inventory }), ctx.sources).ac;
          c.eq(wearing([{ ...boughtRing, equipped: true }]) - wearing([]), 1, 'and worn, it gives its +1');
          c.eq([boughtSword.magic, boughtSword.base, boughtSword.listCp > boughtSword.costCp], ['Flame Tongue', 'Longsword', true], 'the sword is still a Flame Tongue on a longsword, bought for less');
          c.ok(/2d6 Fire/i.test(describeItem(boughtSword, books).text), 'and its words still tell of the fire');
          const again = drawer.putOnShelf({ ...draft, stock: draft.stock.slice(1) }, ring, { priceCp: 100, qty: 1 });
          c.eq(drawer.openDraft(again).drawn.length, 2, 'taken off the draft it can be put on again');
        },
      },
      {
        id: 'given_once_whatever_is_lost',
        title: 'A hero\'s save that is refused, that is not answered, and that nobody can look after',
        async run(c, ctx) {
          c.feature('drawer', 'veil');
          await atTheDrawer(ctx, async ({ db, panel, make, record, hero, spoil, lines }) => {
            const cover = { name: 'A grey ring', text: 'Plain.' };
            const has = async (what) => ((await hero('mira')).inventory || []).filter((i) => i.name === what).length;
            const TRUE = 'Watchful Ring of the Gecko';
            for (const [how, name] of [[null, TRUE], [cover, cover.name]]) {
              const as = how ? 'veiled' : 'as itself';
              // Refused.
              let id = await make();
              let was = lines().length;
              await spoil({ put: (kind, write) => { if (kind === 'characters') throw new Error('refused'); return write(); } }, async () => {
                const out = await panel.giveOut(id, 'gym-mira', { cover: how });
                c.ok(!out.ok && /still in the drawer/.test(out.say), `${as}: a save that was refused is said`, out.say);
              });
              c.eq([(await record(id)).state, (await record(id)).veil, await has(name), lines().length - was], ['waiting', null, 0, 0], `${as}: the thing is in the drawer again, in no pack and in no line`);
              // It landed, its answer was lost, and the pack was changed since.
              await spoil({ put: async (kind, write) => {
                const out = await write();
                if (kind !== 'characters') return out;
                out.inventory = [...out.inventory, { id: 'rope', name: 'Rope', qty: 1 }];
                throw new Error('no answer');
              } }, async () => { const out = await panel.giveOut(id, 'gym-mira', { cover: how }); c.ok(out.ok, `${as}: a gift that landed is made, though nobody answered`, out.say); });
              c.eq([(await record(id)).state, await has(name), lines().length - was], [how ? 'veiled' : 'given', 1, 1], `${as}: once in the pack, and once in the Story`);
              const twice = await panel.giveOut(id, 'gym-bo', { cover: how });
              c.ok(!twice.ok && /left the drawer already/.test(twice.say) && !(await hero('bo')).inventory.length, `${as}: nobody gets it a second time`, twice.say);
              // And nobody can look.
              id = await make();
              was = lines().length;
              await spoil({ put: (kind, write) => { if (kind === 'characters') throw new Error('gone'); return write(); }, list: (kind, read) => { if (kind === 'characters') throw new Error('gone'); return read(); } }, async () => {
                const out = await panel.giveOut(id, 'gym-mira', { cover: how });
                c.ok(!out.ok && /not known if Mira got it/.test(out.say), `${as}: when nobody can look, the DM is told so`, out.say);
              });
              c.eq([(await record(id)).state, lines().length - was], [how ? 'veiled' : 'given', 0], `${as}: and nothing is put back on a guess`);
            }
            const id = await make();
            const none = await panel.giveOut(id, 'gym-nobody');
            c.ok(!none.ok && (await record(id)).state === 'waiting', 'a hero who is gone gets nothing, and the thing stays');
            const [one, two] = await Promise.all([panel.giveOut(id, 'gym-bo'), panel.giveOut(id, 'gym-mira')]);
            c.eq([one.ok, two.ok].filter(Boolean).length, 1, 'given twice in one moment it is given once');
            c.ok((await db.list('drawer')).length > 0, 'and the records are the drawer\'s');
          });
        },
      },
      {
        id: 'opened_once_whatever_is_lost',
        title: 'A shop\'s save that is refused, that is not answered, and that nobody can look after',
        async run(c, ctx) {
          c.feature('drawer', 'shop');
          await atTheDrawer(ctx, async ({ db, make, record, spoil, drawer }) => {
            const { openShop } = await import('../modes/dm/shops.js');
            const { makeShop, editShelf } = await import('../modes/shop/stock.js');
            const stocked = async (...ids) => {
              let draft = makeShop([], 'arcane', 'town', { campaignId: 'gym-drawer' });
              for (const id of ids) draft = drawer.putOnShelf(draft, await record(id), { priceCp: 100, qty: 1 });
              return draft;
            };
            const state = async (id) => (await record(id)).state;
            const a = await make();
            let draft = await stocked(a);
            await spoil({ add: (kind, write) => { if (kind === 'shops') throw new Error('refused'); return write(); } }, async () => {
              const out = await openShop(draft, 'Gym');
              c.eq([out.state, out.draft.stock.length], ['draft', 1], 'refused, the draft stays with its shelf');
            });
            c.eq([await state(a), await db.get('shops', draft.id)], ['waiting', undefined], 'and the thing is the drawer\'s again');
            await spoil({ add: async (kind, write) => { await write(); if (kind === 'shops') throw new Error('no answer'); } }, async () => {
              c.eq((await openShop(draft, 'Gym')).state, 'open', 'a shop that landed is open, though nobody answered');
            });
            c.eq([await state(a), (await record(a)).shopId, 'drawn' in await db.get('shops', draft.id)], ['shelf', draft.id, false], 'and the thing is on its shelf');

            const [b, d] = [await make(), await make()];
            draft = await stocked(b, d);
            const blind = { add: (kind, write) => { if (kind === 'shops') throw new Error('gone'); return write(); }, get: (kind, read) => { if (kind === 'shops') throw new Error('gone'); return read(); } };
            await spoil(blind, async () => {
              const out = await openShop(draft, 'Gym');
              c.ok(out.state === 'unknown' && /not known if the shop is open/.test(out.say), 'when nobody can look, the DM is told so', out.say);
              c.eq((await openShop(draft, 'Gym')).state, 'unknown', 'and pressed again it looks first');
            });
            c.eq([await state(b), await state(d)], ['shelf', 'shelf'], 'nothing is put back on a guess');
            draft = editShelf(draft, { op: 'remove', key: draft.stock[0].key });
            const out = await openShop(draft, 'Gym');
            c.eq([out.state, out.shop.stock.length, await state(b), await state(d)], ['open', 1, 'waiting', 'shelf'], 'the next press opens it, and gives back what was taken off since');

            const [e, f] = [await make(), await make()];
            draft = await stocked(e, f);
            await db.put('drawer', { ...await record(e), state: 'given', to: 'gym-bo' });
            const less = await openShop(draft, 'Gym');
            c.ok(less.state === 'open' && less.shop.stock.length === 1 && /without Watchful Ring of the Gecko/.test(less.say), 'a thing that has left the drawer meanwhile is left off, by name', less.say);
          });
        },
      },
      {
        id: 'said_to_all_who_hold_it',
        title: 'Say what it is: wherever the look lies now, once each, and held until all know',
        async run(c, ctx) {
          c.feature('drawer', 'veil', 'trade');
          await atTheDrawer(ctx, async ({ db, panel, make, record, hero, spoil, lines }) => {
            const cover = { name: 'A grey ring', text: '' };
            const TRUE = 'Watchful Ring of the Gecko';
            const id = await make();
            await panel.giveOut(id, 'gym-mira', { cover });
            const [look] = (await hero('mira')).inventory;
            // One became three hands: a part went to another hero, a part into the chest.
            await db.put('characters', { ...await hero('bo'), inventory: [{ ...look, id: 'b1', qty: 2, note: 'Ours?', equipped: true }] });
            await db.put('chests', { id: 'party', campaignId: null, inventory: [{ ...look, id: 'c1' }], currency: {} });
            const was = lines().length;
            await spoil({ put: (kind, write, rec) => { if (rec.id === 'gym-bo') throw new Error('refused'); return write(); } }, async () => {
              const out = await panel.sayOut(id);
              c.ok(out.ok && /Not told: Bo/.test(out.say), 'who was not told is named', out.say);
            });
            c.eq([(await record(id)).state, (await hero('mira')).inventory[0].name, (await db.get('chests', 'party')).inventory[0].name, (await hero('bo')).inventory[0].name],
              ['known', TRUE, TRUE, cover.name], 'the rest know, in a pack and in the chest');
            c.eq(lines().slice(was).map((e) => [e.type, e.characterId, e.payload.was, e.payload.item]), [['item_known', 'gym-mira', cover.name, TRUE], ['item_known', null, cover.name, TRUE]], 'each has a line, and the chest is nobody\'s');
            for (const away of [panel.takeBack, panel.throwAway]) {
              const out = await away(id);
              c.ok(!out.ok && /Bo still holds it/.test(out.say) && await record(id), 'while one holds the look the truth cannot go', out.say);
            }
            const again = await panel.sayOut(id);
            c.ok(again.ok && /^Bo knows/.test(again.say), 'the next press tells the one who was left', again.say);
            const [told] = (await hero('bo')).inventory;
            c.eq([told.name, told.id, told.qty, told.note, told.equipped, 'veil' in told, 'attuned' in told], [TRUE, 'b1', 2, 'Ours?', true, false, false], 'in its place, as many as they were, with their note');
            const n = lines().length;
            c.ok(!(await panel.sayOut(id)).ok && lines().length === n, 'and then nobody is told twice');
            c.ok((await panel.takeBack(id)).ok && (await record(id)).state === 'waiting', 'now it can be taken back');

            const lone = await make();
            await panel.giveOut(lone, 'gym-mira', { cover });
            for (const [kind, broken, name] of [['characters', { id: 'gym-kim', name: 'Kim', _error: 'unreadable' }, 'Kim'], ['chests', { id: 'gym-chest', _error: 'unreadable' }, 'party chest']]) {
              await spoil({ list: async (k, read) => (k === kind ? [...await read(), broken] : read()) }, async () => {
                for (const away of [panel.takeBack, panel.throwAway]) {
                  const out = await away(lone);
                  c.ok(!out.ok && out.say.includes(name), `while ${name} cannot be read, nobody says that it is held by none`, out.say);
                }
              });
            }
            await db.put('characters', { ...await hero('mira'), inventory: [] });
            c.ok(/Nobody holds it any more/.test((await panel.sayOut(lone)).say), 'sold or dropped, there is nobody to tell');
            c.ok((await panel.throwAway(lone)).ok && !(await record(lone)), 'and it can be thrown away');
          });
        },
      },
      {
        id: 'into_the_party_chest',
        title: 'Into the party chest, veiled and as itself',
        async run(c, ctx) {
          c.feature('drawer', 'trade');
          await atTheDrawer(ctx, async ({ db, panel, make, record, spoil, lines, CHEST }) => {
            const cover = { name: 'A grey ring', text: '' };
            const inIt = async () => ((await db.get('chests', 'gym-drawer'))?.inventory || []).map((i) => i.name);
            const [a, b, d] = [await make(), await make(), await make()];
            const was = lines().length;
            c.ok((await panel.giveOut(a, CHEST)).ok && (await panel.giveOut(b, CHEST, { cover })).ok, 'both go in');
            c.eq([await inIt(), (await record(a)).state, (await record(b)).state, (await record(b)).to], [['Watchful Ring of the Gecko', cover.name], 'given', 'veiled', CHEST], 'one as itself, one as its look');
            c.ok(!lines().slice(was).some((e) => e.type === 'item_gained'), 'the trade log tells of it, and the Story of no hero');
            c.ok(!JSON.stringify((await db.list('trades')).filter((t) => t.sides[0].items[0].name === cover.name)).match(/Watchful|u-[0-9a-f]{16}/), 'and the log has neither the truth nor the token');
            await spoil({ putTogether: () => { throw new Error('refused'); } }, async () => {
              const out = await panel.giveOut(d, CHEST, { cover });
              c.ok(!out.ok && /still in the drawer/.test(out.say), 'a loot that failed is said', out.say);
            });
            c.eq([(await record(d)).state, (await inIt()).length], ['waiting', 2], 'and the thing waits again');
            const said = await panel.sayOut(b);
            c.ok(said.ok && /party chest knows/.test(said.say), 'said, the one in the chest is told', said.say);
            c.eq(await inIt(), ['Watchful Ring of the Gecko', 'Watchful Ring of the Gecko'], 'and is the thing');
          });
        },
      },
    ],
  },
  {
    id: 'social',
    title: 'A talk with somebody',
    scenarios: [
      {
        id: 'the_turns_worked_out_by_hand',
        title: 'A turn comes to what was worked out by hand',
        async run(c, ctx) {
          c.feature('social.engine');
          const { social, rules } = await talkParts(ctx);
          const said = (id, tags, shown) => ({ id, text: id, tags, shown, answered: false });
          const start = (more = {}, who = {}) => ({ id: 'scn-gym', state: 'live', cast: ['npc-a'], speaker: 'npc-a', interest: 2, patience: 3, helped: false, facts: [], claims: [], turns: [],
            objections: [said('o1', ['honour', 'duty'], true), said('o2', [], false)],
            people: { 'npc-a': { name: 'A', archetype: 'oathkeeper', int: 16, trust: 1, respect: 2, fear: 0, affection: 0, suspicion: 0, start: 0, gates: [], reply: null,
              motivations: [{ id: 'm', text: 'm', approach: 'appeal', found: true }], pitfalls: [{ id: 'p', text: 'p', approach: 'bargain', found: false }], ...who } }, ...more });
          const move = (approach, stance = 'sincere', more = {}) => ({ id: null, heroId: 'h', approach, stance, find: null, help: false, token: null, claim: null, lean: null, attitude: null, ...more });
          const dice = (a, b, skill) => ({ dice: [a, b], skill, total: null, added: 0 });
          const at = (out) => { const s = out.scene; return [out.dc, out.result, s.interest, s.patience, s.objections[0].answered, s.objections[1].shown]; };
          const feels = (out) => { const p = out.scene.people['npc-a']; return [p.trust, p.respect, p.affection, p.suspicion]; };
          for (const [name, m, d, comes, felt] of [
            ['what moves them, pressing', move('appeal', 'pressing'), dice(13, 4, 5), [13, 'won5', 4, 2, true, true], [1, 2, 1, 0]],
            ['the same, sincere', move('appeal'), dice(14, 4, 5), [13, 'won5', 3, 2, true, true], [1, 2, 2, 0]],
            ['what puts them off', move('bargain'), dice(3, 18, 5), [20, 'lost5', 2, 2, false, true], [1, 1, -1, 0]],
            ['a lie that failed, pressing', move('deceive', 'pressing'), dice(7, 18, 5), [18, 'lost5', 2, 1, false, true], [-1, 2, 0, 2]],
          ]) {
            const out = social.playTurn(start(), m, d, rules);
            c.eq([at(out), feels(out)], [comes, felt], name);
          }
          const probe = social.playTurn(start({}, { motivations: [{ id: 'm', text: 'm', approach: 'appeal', found: false }] }), move('probe', 'guarded', { find: 'motivation' }), dice(13, 4, 3), rules);
          c.eq([at(probe), probe.scene.people['npc-a'].motivations[0].found], [[14, 'won', 2, 3, false, false], true], 'a probe finds what moves them, and nothing else moves');
          const lucky = social.playTurn(start({}, { motivations: [], pitfalls: [] }), move('evidence', 'pressing'), { total: 18 }, rules);
          c.eq([lucky.result, lucky.scene.interest], ['won', 3], 'pressing takes them two steps only where it is known to move them');
          const lean = { up: ['Enhance Ability', 'Guidance of the guild'], down: ['Frightened'] };
          const one = social.playTurn(start(), move('appeal', 'sincere', { lean }), dice(4, 19, 5), rules);
          c.eq([one.mode, one.nat], ['flat', 4], 'two reasons for and one against are one plain die');
          const better = social.playTurn(start(), move('appeal', 'sincere', { lean: { up: ['Enhance Ability'], down: [] } }), dice(4, 19, 5), rules);
          c.eq([better.mode, better.nat], ['advantage', 19], 'and a reason for alone is the better of two');
        },
      },
      {
        id: 'turns_by_the_rules',
        title: 'A turn moves the clocks by the rules, and one that is refused moves nothing',
        async run(c, ctx) {
          c.feature('social.engine');
          const { social: talk, rules } = await talkParts(ctx);
          const play = (s, m, d) => talk.playTurn(s, m, d, rules);
          const read = (x) => [x.refused, x.result, x.dc, x.mode, x.scene.interest, x.scene.patience];
          const appeal = { id: 'm1', text: 'x', approach: 'appeal', found: true };
          const money = { id: 'o1', text: 'x', tags: ['money'], shown: true, answered: false };

          c.eq(read(play(gymTalk(), gymMove('bargain'), gymRoll(10, 1, 5))), [null, 'won', 15, 'flat', 3, 2], 'made exactly: one Interest for one Patience');
          c.eq(read(play(gymTalk(), gymMove('bargain'), gymRoll(15, 1, 5))), [null, 'won5', 15, 'flat', 3, 3], 'five over with nothing in the way costs nothing');
          c.eq(read(play(gymTalk(), gymMove('bargain'), gymRoll(5, 1, 5))), [null, 'lost5', 15, 'flat', 1, 2], 'five under with nothing left to say: Interest goes as well');
          c.eq(read(play(gymTalk(), gymMove('bargain', { stance: 'pressing' }), gymRoll(12, 1, 5))), [null, 'won', 15, 'flat', 3, 2], 'pressing gains one, like any other, when nobody knows what moves them');
          c.eq(read(play(gymTalk({ motivations: [appeal] }), gymMove('appeal', { stance: 'pressing' }), gymRoll(6, 1, 5))), [null, 'won', 10, 'flat', 4, 2], 'and two when it is known');
          c.eq(read(play(gymTalk(), gymMove('bargain', { stance: 'pressing' }), gymRoll(9, 1, 5))), [null, 'lost', 15, 'flat', 2, 1], 'a press that fails costs two');
          c.eq(read(play(gymTalk({ suspicion: 2 }, { objections: [money] }), gymMove('bargain'), gymRoll(9, 1, 5))), [null, 'lost5', 19, 'flat', 1, 2], 'Suspicion and what stands in the way are on the DC');

          const card = { id: 'tok', kind: 'evidence', text: 'The bill', tags: ['money'], answers: null };
          const shown = play(gymTalk({}, { objections: [money] }), gymMove('appeal', { token: card }), null);
          c.eq([shown.result, shown.dc, shown.scene.interest, shown.scene.patience, shown.scene.objections[0].answered], ['token', null, 3, 3, true], 'what answers them needs no roll and costs nothing');
          c.eq(play(shown.scene, gymMove('appeal', { token: card }), gymRoll(9, 9, 5)).refused, 'token_spent', 'and is played once');

          for (const [why, s, m] of [['over', gymTalk({}, { patience: 0 }), gymMove('appeal')], ['approach', gymTalk(), gymMove('beg')], ['nothing_left', gymTalk(), gymMove('probe', { find: 'motivation' })], ['dice', gymTalk(), gymMove('appeal')]]) {
            const out = play(s, m, gymRoll(0, 21, 5));
            c.ok(out.refused === why && out.scene === s, `refused for "${why}", and nothing moved`, String(out.refused));
          }
        },
      },
      {
        id: 'one_die',
        title: 'For and against at once is one die, and what others gave is on the total',
        async run(c, ctx) {
          c.feature('social.engine');
          const { social: talk, rules } = await talkParts(ctx);
          const die = (person, more, dice = gymRoll(4, 17, 5)) => { const x = talk.playTurn(gymTalk(person), gymMove('bargain', more), dice, rules); return [x.mode, x.nat, x.total]; };
          c.eq(die({}, { help: true }), ['advantage', 17, 22], 'Help: the higher of two');
          c.eq(die({ trust: -3 }, {}), ['disadvantage', 4, 9], 'Hostile: the lower');
          c.eq(die({ trust: -3 }, { help: true, lean: { up: [], down: ['Frightened'] } }), ['flat', 4, 9], 'two against and one for is one plain die, the first');
          c.eq(die({ trust: -3 }, { attitude: 'friendly' }), ['advantage', 17, 22], 'how they stand to this hero goes before how they feel');
          c.eq(die({}, {}, gymRoll(4, 17, 5, { added: 3 })), ['flat', 4, 12], 'Guidance is on the total');
          c.eq(die({}, {}, { dice: null, skill: null, total: 12, added: 3 }), ['flat', null, 12], 'and in a total that was typed it is already');
        },
      },
      {
        id: 'one_roll_of_2024',
        title: 'With every extra off, one roll decides at the 2024 DC',
        async run(c, ctx) {
          c.feature('social.engine');
          const { social: talk, rules } = await talkParts(ctx);
          const { EXTRAS } = await import('./social.js');
          const wrong = [];
          for (const int of [8, 15, 16, 20]) {
            const s = gymTalk({ int, suspicion: 4, trust: 4, pitfalls: [{ id: 'p1', text: 'x', approach: 'threaten', found: false }] }, { objections: [{ id: 'o1', text: 'x', tags: ['law'], shown: true, answered: false }] });
            for (let d = 1; d <= 20; d += 1) {
              const x = talk.resolve(s, gymMove('threaten', { stance: 'pressing' }), gymRoll(d, 20, 3), { rules, off: [...EXTRAS] });
              const dc = Math.max(15, int);
              const won = d + 3 >= dc;
              if (x.dc !== dc || x.mode !== 'flat' || x.result !== (won ? 'won' : 'lost') || x.scene.interest !== (won ? 3 : 2) || x.scene.patience !== 2) wrong.push([int, d, x.dc, x.result]);
            }
          }
          c.eq(wrong, [], 'the DC is 15 or their Intelligence, the first die decides, and it is a yes or a no');
          const all = talk.resolve(gymTalk({ int: 8, suspicion: 4 }), gymMove('threaten'), gymRoll(10, 20, 3), { rules });
          c.ok(all.dc !== 15, 'and with them on it is another DC', `${all.dc}`);
        },
      },
      {
        id: 'a_lie_shown_up',
        title: 'A lie that held is caught by what is shown after it, and a step can be taken back',
        async run(c, ctx) {
          c.feature('social.engine');
          const { social: talk, rules } = await talkParts(ctx);
          const lied = talk.playTurn(gymTalk({}, { objections: [{ id: 'o1', text: 'x', tags: ['truth'], shown: true, answered: false }] }), gymMove('deceive', { claim: 'We were sent' }), gymRoll(18, 1, 5), rules).scene;
          c.eq([lied.claims.length, lied.people.npc.suspicion], [1, 0], 'a lie that holds is written down, and nobody suspects');
          const told = talk.playTurn({ ...lied, objections: [{ id: 'o2', text: 'x', tags: ['truth'], shown: true, answered: false }] },
            gymMove('evidence', { token: { id: 'tok', kind: 'evidence', text: 'A letter', tags: ['truth'], answers: null } }), null, rules).scene;
          const caught = talk.catchClaim(told, lied.claims[0].id, told.facts[0].id, rules);
          c.eq([caught.refused, caught.scene.people.npc.suspicion, caught.scene.claims[0].caught], [null, 2, true], 'a fact shown after it: two Suspicion');
          c.eq(talk.catchClaim(caught.scene, lied.claims[0].id, told.facts[0].id, rules).refused, 'caught', 'and once only');
          const back = talk.takeBack(caught.scene).scene;
          c.eq([back.people, back.claims, back.turns], [told.people, told.claims, told.turns], 'taken back, it is as it was');
          c.eq(talk.takeBack(back).refused, 'nothing_before', 'one step, and no further');
        },
      },
      {
        id: 'somebody_always_answers',
        title: 'Everybody in every state has an answer and a line, and the same one again',
        async run(c, ctx) {
          c.feature('social.replies');
          const { social, rules } = await talkParts(ctx);
          let [asked, bad, other] = [0, [], 0];
          for (const archetype of Object.keys(rules.archetypes)) for (const axis of [...social.AXES, 'suspicion']) for (const by of [-4, 0, 4]) {
            for (let interest = 0; interest <= 5; interest += 1) for (let patience = 0; patience <= 5; patience += 1) {
              const scene = { id: 'scn-gym', state: 'live', cast: ['npc-a'], speaker: 'npc-a', interest, patience, facts: [], claims: [], turns: [],
                objections: [{ id: 'o', text: 'o', tags: [], shown: patience % 2 === 0, answered: false }],
                people: { 'npc-a': { name: 'A', archetype, trust: 0, respect: 0, fear: 0, affection: 0, suspicion: 0, reply: null, [axis]: axis === 'suspicion' ? Math.max(0, by) : by } } };
              const seed = `${interest}${patience}`;
              const [first] = social.rankReplies(scene, 'npc-a', seed, rules);
              const line = first && social.cueFor(scene, 'npc-a', first.move, seed, rules);
              asked += 1;
              if (!first || !/^[A-Z].*\.$/.test(line) || /\d|undefined/.test(line)) bad.push(`${archetype} ${axis}${by} ${interest}/${patience}: ${line}`);
              if (social.rankReplies(scene, 'npc-a', seed, rules)[0]?.move !== first?.move) other += 1;
            }
          }
          c.eq(asked, 3240, 'every kind of person, every feeling, every place of the clocks');
          c.eq(bad.slice(0, 3), [], 'each has an answer and a line without a number');
          c.eq(other, 0, 'and asked again it is the same one');
        },
      },
      {
        id: 'plain_play_is_in_its_band',
        title: 'Two thousand talks of plain play win as often as was worked out',
        async run(c, ctx) {
          c.feature('social.band');
          const { rules } = await talkParts(ctx);
          const { runCase } = await import('./social.js');
          const { wins, n } = runCase({ n: 2000, seed: 'gym', party: 'strong-1', policy: 'plain', rules });
          const pct = (100 * wins) / n;
          c.ok(n === 2000 && pct >= 40 && pct <= 51, '40 to 51 in 100 for a good talker at level 1', `${pct}`);
          const token = runCase({ n: 1000, seed: 'gym', party: 'strong-1', policy: 'plain', token: true, rules });
          c.ok(token.wins / 10 >= pct + 10, 'one thing to play that fits is worth ten more in 100', `${token.wins / 10}`);
          const press = runCase({ n: 1000, seed: 'gym', party: 'strong-1', policy: 'press', rules });
          c.ok(press.wins / 10 <= pct - 5, 'and pressing on every turn wins less often', `${press.wins / 10}`);
          c.metric('talks_won', pct, { unit: '%' });
        },
      },
      {
        id: 'what_a_hero_can_play',
        title: 'What a hero found out is a card in a talk, once',
        async run(c, ctx) {
          c.feature('social.tokens');
          const { scenes, social, rules } = await talkParts(ctx);
          const ev = (id, type, payload, more = {}) => ({ id, type, characterId: 'mira', for: 'party', payload, ...more });
          const events = [ev('s1', 'secret_learned', { what: 'The miller owes money', threadKey: 'k' }), ev('s2', 'secret_learned', { what: 'The bridge is false' }, { for: 'me' }),
            ev('s3', 'secret_learned', { what: 'Not hers' }, { characterId: 'bo' }), ev('p1', 'promise_kept', { to: 'Odo' }), ev('w1', 'encounter_end', { outcome: 'won' }, { characterId: null })];
          const hand = scenes.handOf({ events, pages: [{ id: 'h1', kind: 'handout', name: 'A letter' }], heroId: 'mira' });
          c.eq(hand.map((t) => [t.id, t.kind, t.onlyMine]), [['s2', 'secret', true], ['s1', 'secret', false], ['h1', 'evidence', false], ['p1', 'favour', false], ['w1', 'force', false]],
            'secrets, handouts, a kept promise and a won fight, and nothing of another hero');
          c.eq(scenes.handOf({ events: [...events, ev('u', 'secret_used', { what: 'x', threadKey: 'k' })], heroId: 'mira', played: ['w1'] }).map((t) => t.id), ['s2', 'p1'],
            'one that was used, or played, is in no hand');
          await atATalk(ctx, async ({ scene, scenes: s, turn }) => {
            const open = { ...scene, objections: [{ id: 'o1', text: 'Who pays?', tags: ['money'], shown: true, answered: false }] };
            const move = (tags) => s.moveFor(open, { heroId: 'mira', id: 'mv', approach: 'appeal', stance: 'sincere', token: { kind: 'evidence', text: 'A letter', tags } });
            const fits = social.playTurn(open, move(['money']), {}, rules);
            const other = social.playTurn(open, move(['law']), { total: 30 }, rules);
            c.eq([fits.result, fits.scene.objections[0].answered], ['token', true], 'one that fits answers them with no roll');
            c.ok(other.result.startsWith('won') && other.scene.facts.length === 0, 'one that does not is rolled for', other.result);
            c.eq(social.playTurn(fits.scene, move(['money']), { total: 30 }, rules).refused, 'token_spent', 'and none is played twice');
            c.ok(turn(open).turns.length === 1, 'a turn without one is a turn');
          });
        },
      },
      {
        id: 'what_a_phone_is_sent_of_a_talk',
        title: 'A phone is sent the list, and none of what the DM keeps back',
        async run(c, { table }) {
          c.feature('social.secrecy');
          await table.close();
          const dm = await table.open('Gym DM');
          const kim = await table.join(dm.code, 'Kim');
          if (!kim.ok) { c.ok(false, 'the player joined'); return; }
          const X = TALK_ONLY;
          const inside = { name: 'Maren', archetype: X, int: 17, trust: 2, suspicion: 4, reply: X,
            motivations: [{ id: 'm1', text: 'Her mill', approach: 'appeal', found: true }, { id: 'm2', text: X, approach: 'bargain', found: false }],
            pitfalls: [{ id: 'p1', text: X, approach: 'threaten', found: false }], gates: [{ id: 'g', axis: 'trust', at: 3, text: X, open: false }] };
          const talk = (state) => ({ id: 'gym-scene', campaignId: null, title: 'At the mill', state, after: X, cast: ['npc-gym-maren', 'npc-gym-vex'], speaker: 'npc-gym-maren',
            interest: 4, patience: 2, objections: [{ id: X, text: 'Who pays?', tags: [X], shown: true, answered: false }, { id: 'o2', text: X, tags: [], shown: false, answered: false }],
            people: { 'npc-gym-maren': inside, 'npc-gym-vex': { ...inside, name: X } }, facts: [{ id: 'f', kind: 'slip', text: X, turn: 1 }], tokens: [{ id: 't', heroId: 'x', kind: 'prep', text: X }],
            heard: [{ id: X, heroId: 'x', what: 'done', throw: X }], turns: [], claims: [], rev: 3, acts: [X], leans: {} });
          const person = { id: 'npc-gym-maren', name: 'Maren', shown: true, disposition: 1, social: { archetype: X, trust: 4, motivations: [{ id: 'm1', text: X, approach: 'appeal', found: false }] } };
          await table.put('npcs', person.id, person, dm.token);
          await table.put('npcs', 'npc-gym-vex', { ...person, id: 'npc-gym-vex', name: X, shown: false }, dm.token);
          for (const state of ['ready', 'live', 'done']) {
            await table.put('scenes', 'gym-scene', talk(state), dm.token);
            const got = await table.get('scenes', 'gym-scene', kim.token);
            const said = JSON.stringify([got, await table.get('npcs', person.id, kim.token)]);
            c.ok(!said.includes(X) && !said.includes('npc-gym-vex') && !said.includes('"social"'), `${state}: nothing the DM keeps back`, said.slice(0, 200));
            if (state !== 'live') { c.ok(got?.state === undefined, `${state}: it is not there at all`, JSON.stringify(got)); continue; }
            c.eq(Object.keys(got).filter((k) => !TALK_KEYS.includes(k)), [], 'every key is on the list');
            for (const [key, keys] of Object.entries(TALK_INSIDE)) c.eq(got[key].flatMap((x) => Object.keys(x)).filter((k) => !keys.includes(k)), [], `and inside ${key} too`);
            c.eq([got.cast.map((x) => x.name), got.objections.map((o) => o.text), got.patienceBand, 'interest' in got], [['Maren', 'Someone'], ['Who pays?'], 'thin', false],
              'who is there, what they said, and how patient they look');
            c.ok(JSON.stringify(await table.get('scenes', 'gym-scene', dm.token)).includes(X), 'while the DM has all of it');
          }
          await table.del('scenes', 'gym-scene', dm.token);
          for (const id of ['npc-gym-maren', 'npc-gym-vex']) await table.del('npcs', id, dm.token);
          await table.close();
        },
      },
      {
        id: 'the_end_is_written_once',
        title: 'Each thing a talk leaves behind is there once, wherever it was cut off',
        async run(c, ctx) {
          c.feature('social.end');
          const choices = { how: 'party', deal: 5, faction: 'f1', rumour: 'Word is out', tell: true, people: { 'npc-odo': false } };
          for (const [kind, never] of [[null, false], ['npcs', false], ['npcs', true], ['campaigns', false], ['campaigns', true], ['events', false], ['events', true], ['scenes', false]]) {
            // eslint-disable-next-line no-await-in-loop
            await atATalk(ctx, async ({ scene, scenes, how, lose, turn, person, campaign, lines, stored }) => {
              const what = kind ? `${kind}, ${never ? 'not saved' : 'the answer lost'}` : 'nothing lost';
              await scenes.changeScene(scene, (now) => turn(now));
              const end = () => scenes.finish(scene, choices, { act: 'end', ...how });
              await (kind ? lose(kind, end, { never }) : end());
              await scenes.finish({ id: scene.id }, {}, how);      // from a window that has only the talk
              await end();                                         // and pressed again
              const now = await stored();
              c.eq([now.state, now.due ?? null], ['done', null], `${what}: it is over, and nothing is left to write`);
              c.eq([(await person('maren')).disposition, (await person('odo')).disposition, (await campaign()).factions[0].standing > 0], [1, 0, true], `${what}: one regard moved once, the other not, and the standing`);
              c.eq(['npc_relationship', 'faction_standing', 'rumour_heard', 'social_end'].map((t) => lines(t).length), [1, 1, 1, 1], `${what}: one line of each`);
            });
          }
        },
      },
      {
        id: 'a_press_is_one_step',
        title: 'A press whose answer is lost, two windows, and a late talk',
        async run(c, ctx) {
          c.feature('social.twice');
          await atATalk(ctx, async ({ scene, scenes, social, turn, lose, stored }) => {
            const steps = { 'a turn': (now) => turn(now), 'a step back': (now) => social.takeBack(now).scene, 'a hand': (now) => social.byHand(now, { patience: 1 }).scene };
            for (const [name, fn] of Object.entries(steps)) {
              const was = (await stored()).rev;
              const out = await lose('scenes', () => scenes.changeScene(scene, fn, { act: name }));
              c.ok(!out.failed, `${name}: it is in, and nobody says that it is not`, out.failed);
              await scenes.changeScene(scene, fn, { act: name });
              c.eq((await stored()).rev - was, 1, `${name}: pressed again it is one step`);
            }
            const line = { id: 'mv-1', characterId: 'mira', payload: { sceneId: scene.id, approach: 'appeal', stance: 'sincere', throw: 'r1' } };
            const both = await Promise.all(['one', 'two'].map((act) => scenes.useMove(scene, line, (now) => turn(now, { id: line.id }), { act })));
            c.eq(both.map((x) => x.refused), [null, 'used'], 'two windows use one move, and it is used once');
          });
          await atATalk(ctx, async ({ scene, scenes, social, how, lose, ready, person, stored }) => {
            const choices = { how: 'party', deal: 5, faction: null, tell: false, people: {} };
            await lose('npcs', () => scenes.finish(scene, choices, how), { never: true, times: 9 });
            const later = await ready({ state: 'live', liveAt: '2999-01-01T00:00:00.000Z', cast: ['npc-maren'], speaker: 'npc-maren', interest: 5,
              people: { 'npc-maren': { ...(await stored()).people['npc-maren'], trust: 4 } } });
            c.eq((await scenes.goLive(await ready(), how)).refused, 'other_live', 'one talk at a time');
            await scenes.finish(later, choices, how);
            for (let i = 0; i < 2; i += 1) {
              // eslint-disable-next-line no-await-in-loop
              await scenes.changeScene({ id: scene.id }, (now) => ({ ...now, due: now.due || { people: [{ id: 'npc-maren', by: 1 }], faction: null, rumour: null, secrets: [], end: false } }));
              // eslint-disable-next-line no-await-in-loop
              await scenes.finish({ id: scene.id }, {}, how);
            }
            const maren = await person('maren');
            c.eq([maren.disposition, maren.social.talks.length, maren.social.trust], [2, 2, 4], 'the late talk counts once, and how she feels is the newer talk\'s');
            await scenes.changeScene(later, (now) => ({ ...now, due: { people: [{ id: 'npc-maren', by: 1 }], faction: null, rumour: null, secrets: [], end: false } }));
            await scenes.finish({ id: later.id }, {}, how);
            c.eq((await person('maren')).disposition, 2, 'and neither does the newer one, after the late one was written');
            for (const [name, talk] of Object.entries({ late: await stored(), newer: await stored(later.id) })) {
              c.eq(social.settlePerson(maren, talk, 1), maren, `the ${name} one changes nothing in her record, whichever of them was written last`);
            }
          });
        },
      },
    ],
  },
];

/* ------------------------------------------------------------------ */
/* runner                                                              */
/* ------------------------------------------------------------------ */

/**
 * Run the logic tier.
 *
 * ctx is built by the caller so this module never imports the app shell - the
 * gym has to be runnable without a DOM.
 */
export async function runLogic(ctx, { onProgress = () => {} } = {}) {
  const suites = [];
  for (const suite of SUITES) {
    const scenarios = [];
    for (const sc of suite.scenarios) {
      const check = new Check(sc.id);
      const t0 = performance.now();
      let error = null;
      try {
        await sc.run(check, ctx);
      } catch (err) {
        error = `${err.name}: ${err.message}`;
      }
      // A scenario that asserted nothing is a failure, not a pass. This is the
      // oldest way a suite reports green while testing nothing.
      const empty = !error && check.total === 0;
      scenarios.push({
        id: sc.id,
        title: sc.title,
        passed: check.passed,
        total: check.total,
        failures: check.failures,
        features: [...check.touched],
        metrics: [...check.metrics.values()],
        error,
        empty,
        ok: !error && !empty && check.failures.length === 0,
        ms: +(performance.now() - t0).toFixed(1),
      });
      onProgress({ suite: suite.id, scenario: sc.id });
    }
    suites.push({
      id: suite.id,
      title: suite.title,
      why: suite.why,
      scenarios,
      passed: scenarios.filter((s) => s.ok).length,
      total: scenarios.length,
      checks: scenarios.reduce((n, s) => n + s.total, 0),
      checksPassed: scenarios.reduce((n, s) => n + s.passed, 0),
    });
  }
  return suites;
}

/* ------------------------------------------------------------------ */
/* grading                                                             */
/* ------------------------------------------------------------------ */

/**
 * Pre-registered bars.
 *
 * Written down before the run, so a disappointing result cannot be rescued by
 * moving the line afterwards. Scenario pass rate is 1.0 on purpose: a failing
 * integration test is a broken feature, not a score to average.
 */
export const BARS = {
  scenarioPassRate: 1.0,
  checkPassRate: 1.0,
  minChecksPerScenario: 2,
  // Raised from 18 when the combat, encounter, spell and integration suites
  // landed. A coverage bar that never moves as the suite grows stops being a
  // bar and becomes decoration - it would read green forever while the ratio
  // of things tested to things shipped quietly fell.
  // Raised again (34 -> 38) with the shells, the Deck, the weather, the map
  // and the economy. The ratchet only means something if it moves when the
  // app grows.
  // And again (38 -> 40) with the shelf and its book detector.
  // And again (40 -> 42) with setup-from-the-shelf and the forecast.
  // And again (42 -> 43) with starting equipment.
  // And again (43 -> 45) with HP overrides and the browsable bestiary.
  // And again (45 -> 46) with the spellbook.
  // And again (46 -> 47) with the corpus-vectors pipeline.
  // And again (47 -> 48) with reaction classification and action payloads.
  // And again (48 -> 50) with the couch epic: the QR join path and the
  // pregen forge.
  // And again (50 -> 52) with the RPG-feel epic: roll cards, the phone
  // pass, the dice feed, death saves, seat colours.
  // And again (52 -> 55) with the strategy-DM epic: prepared encounters,
  // the battle board, the cockpit, clocks.
  // And again (55 -> 56) when the app learned to say which version it is.
  // And again (56 -> 57) when sound became a choice each device makes.
  // And again (57 -> 58) with the vendored sound-effects pack and its
  // licence trail.
  // And again (58 -> 59) with the moments layer.
  // And again (59 -> 60) with the fight's mood and its weather-linked bed.
  // And again (60 -> 61) with deeds earned only from the record.
  // And again (61 -> 62) with the DM's voice, measured rather than heard.
  // And again (62 -> 63) with saved voices that live only on the server.
  // And again (63 -> 70) when the coverage audit brought the change feed's
  // client, the store, effect shapes, founding, the charts and the map
  // into the logic tier.
  // And again (70 -> 73) with a thing made, the drawer and the veil.
  // And again (73 -> 80) with a talk: its rules, its answers, its band and its end.
  minFeaturesCovered: 80,
  // The mutation check used to sit beside the gate: a green board with a
  // mutation that escaped was still reported as a pass. A mutation that
  // survives is a defect class the gym cannot see, so it is a bar now, and
  // the headless runner grades it on every run.
  mutationsCaught: 1.0,
  // Renamed from uiModesRendering when the UI tier stopped merely checking
  // that a mode rendered and started clicking through it. "Rendering" was a
  // much weaker claim and the name would have kept implying it.
  uiFlowsPassing: 1.0,
};

export function grade(suites, ui = null, mutations = null) {
  const scenarios = suites.flatMap((s) => s.scenarios);
  const checks = scenarios.reduce((n, s) => n + s.total, 0);
  const checksPassed = scenarios.reduce((n, s) => n + s.passed, 0);
  // Coverage counts both tiers: a feature only the UI tier touches is still
  // covered, and it is often the ONLY tier that can touch it.
  const features = new Set([
    ...scenarios.flatMap((s) => s.features),
    ...(ui || []).flatMap((f) => f.features || []),
  ]);

  const thin = scenarios.filter(
    (s) => !s.error && s.total < BARS.minChecksPerScenario,
  );

  const scenarioPassRate = scenarios.length
    ? scenarios.filter((s) => s.ok).length / scenarios.length : 0;
  const checkPassRate = checks ? checksPassed / checks : 0;
  const uiRate = ui ? ui.filter((m) => m.ok).length / Math.max(1, ui.length) : null;

  const bars = [
    { id: 'scenarioPassRate', value: scenarioPassRate, bar: BARS.scenarioPassRate,
      ok: scenarioPassRate >= BARS.scenarioPassRate },
    { id: 'checkPassRate', value: checkPassRate, bar: BARS.checkPassRate,
      ok: checkPassRate >= BARS.checkPassRate },
    { id: 'featuresCovered', value: features.size, bar: BARS.minFeaturesCovered,
      ok: features.size >= BARS.minFeaturesCovered },
    // Named separately because "no failures" and "asserted enough to mean
    // something" are different claims.
    { id: 'noThinScenarios', value: scenarios.length - thin.length,
      bar: scenarios.length, ok: thin.length === 0 },
  ];
  if (uiRate !== null) {
    bars.push({ id: 'uiFlowsPassing', value: uiRate, bar: BARS.uiFlowsPassing,
      ok: uiRate >= BARS.uiFlowsPassing });
  }
  if (mutations) {
    const caught = mutations.filter((m) => m.caught).length / Math.max(1, mutations.length);
    bars.push({ id: 'mutationsCaught', value: caught, bar: BARS.mutationsCaught,
      ok: caught >= BARS.mutationsCaught });
  }

  // UI assertions are counted and reported SEPARATELY rather than folded into
  // the logic totals. They are a different kind of evidence - slower, fewer,
  // and about what the screen says rather than what a function returns - and
  // averaging the two would let a big fast suite hide a failing journey.
  const uiChecks = ui ? ui.reduce((n, f) => n + (f.total || 0), 0) : 0;
  const uiPassed = ui ? ui.reduce((n, f) => n + (f.passed || 0), 0) : 0;

  /**
   * Measurements, gathered but never graded.
   *
   * Deliberately absent from `bars`: BARS is the gate every developer runs
   * before a commit, and a research number in there would redden the gym
   * for everyone the first time a screen got one tap slower.
   *
   * `values` is kept whole, not just the mean, because a median and an IQR
   * cannot be recovered from a mean and nobody can tell a flat distribution
   * from a bimodal one after the fact.
   */
  const metrics = {};
  const metricRows = [...scenarios, ...(ui || [])]
    .flatMap((s) => s.metrics || []);
  for (const row of metricRows) {
    if (!Number.isFinite(row.value)) continue;
    const m = metrics[row.name] || (metrics[row.name] = {
      n: 0, sum: 0, min: Infinity, max: -Infinity, unit: row.unit,
      values: [], ofs: [],
    });
    m.n += 1;
    m.sum += row.value;
    m.values.push(row.value);
    // `of` names the subject - which screen, which pitch. Kept beside the
    // value for the same reason `values` is kept whole: a per-subject budget
    // cannot be recovered from a pooled distribution any more than an IQR
    // can be recovered from a mean.
    m.ofs.push(row.of ?? null);
    if (row.value < m.min) m.min = row.value;
    if (row.value > m.max) m.max = row.value;
  }
  for (const m of Object.values(metrics)) {
    // n is 0 only if nothing was recorded, and a mean of nothing is null,
    // never 0 - a 0 here would read as "measured, and it was zero".
    m.mean = m.n ? m.sum / m.n : null;
  }

  return {
    scenarios: scenarios.length,
    scenariosPassed: scenarios.filter((s) => s.ok).length,
    checks,
    checksPassed,
    ui: ui ? {
      flows: ui.length,
      flowsPassed: ui.filter((f) => f.ok).length,
      checks: uiChecks,
      checksPassed: uiPassed,
    } : null,
    features: [...features].sort(),
    metrics,
    thin: thin.map((s) => `${s.id} (${s.total} checks)`),
    errors: [
      ...scenarios.filter((s) => s.error).map((s) => `${s.id}: ${s.error}`),
      ...(ui || []).filter((f) => f.error).map((f) => `ui/${f.id}: ${f.error}`),
    ],
    failures: [
      ...scenarios.flatMap((s) => s.failures.map(
        (f) => `${s.id}: ${f.label}${f.detail ? ` - ${f.detail}` : ''}`,
      )),
      ...(ui || []).flatMap((s) => s.failures.map(
        (f) => `ui/${s.id}: ${f.label}${f.detail ? ` - ${f.detail}` : ''}`,
      )),
      ...(mutations || []).filter((m) => !m.caught).map(
        (m) => `mutation/${m.id}: ESCAPED - ${m.what}`,
      ),
    ],
    bars,
    pass: bars.every((b) => b.ok),
  };
}

/* ------------------------------------------------------------------ */
/* mutation check - does the gym actually detect breakage?             */
/* ------------------------------------------------------------------ */

/**
 * Known defects, injected on purpose.
 *
 * A green suite proves nothing on its own: it might be detecting real
 * correctness, or it might be asserting things that cannot fail. The only way
 * to tell the two apart is to break the code deliberately and check that the
 * suite goes red. A mutation that survives marks a blind spot, and the honest
 * response is to write the missing assertion rather than to enjoy the green.
 *
 * Each mutation is patched into the CONTEXT rather than the module, so nothing
 * on disk changes and the check is safe to run any time.
 */
export const MUTATIONS = [
  {
    id: 'no_resistance',
    what: 'mitigate() stops halving resistant damage',
    patch: (ctx) => ({ engine: { ...ctx.engine,
      mitigate: (n) => ({ amount: n, applied: null }) } }),
  },
  {
    id: 'negative_hp',
    what: 'applyDamage() lets hit points go negative',
    patch: (ctx) => ({ engine: { ...ctx.engine,
      applyDamage: (s, d) => ({ hp: (s.hp?.current ?? 0) + d, temp: 0,
        downed: false, events: [] }) } }),
  },
  {
    id: 'infinite_resources',
    what: 'spendResource() never refuses an overdraw',
    patch: (ctx) => ({ engine: { ...ctx.engine,
      spendResource: (ch, d, nm) => ({
        resourceState: { ...(ch.resourceState || {}), [nm]: -999 }, events: [] }) } }),
  },
  {
    id: 'table_index',
    what: 'rollOnTable() picks an index instead of rolling the die',
    // This is not hypothetical - it is the bug this project actually shipped
    // once, where a d20 table with 8 entries gave the last row 12% of the time
    // instead of 65%.
    patch: (ctx) => ({ engine: { ...ctx.engine,
      rollOnTable: (t, rng) => {
        const i = rng.int(t.entries.length);
        return { entry: t.entries[i], n: i + 1, short: false };
      } } }),
  },
  {
    id: 'loot_ignores_cr',
    what: 'rollHoard() returns the same trivial hoard at every CR',
    patch: (ctx) => ({ dm: { ...ctx.dm,
      loot: { ...ctx.dm.loot,
        rollHoard: () => ({ cr: 0, seed: 0, band: '0-4', individual: false,
          coins: [{ unit: 'gp', amount: 1 }], valuables: [], items: [],
          totalGp: 1 }) } } }),
  },
  {
    id: 'generators_not_reproducible',
    what: 'generators ignore their seed',
    // The whole promise of a seeded generator is that a DM can write the
    // number down and get the result back. Silently losing that is invisible
    // at the table until the moment it matters.
    patch: (ctx) => ({ dm: { ...ctx.dm,
      gen: { ...ctx.dm.gen,
        rollAll: (t, m, o) => ctx.dm.gen.rollAll(t, m,
          { ...o, seed: Math.floor(Math.random() * 1e9) }) } } }),
  },
  {
    id: 'runner_drops_resistance',
    what: 'the encounter runner stops applying resistance',
    patch: (ctx) => ({ dm: { ...ctx.dm,
      runner: { ...ctx.dm.runner,
        applyTo: (id, delta) => {
          const c = ctx.dm.runner.state.combatants.find((x) => x.id === id);
          if (!c) return null;
          c.hp = Math.max(0, c.hp + delta);
          return { landed: Math.abs(delta), mitigation: null, downed: c.hp === 0 };
        } } } }),
  },
  {
    id: 'stream_goes_silent',
    what: 'the change stream connects but never pushes anything',
    // The failure that would be hardest to notice by hand: everything looks
    // connected, and the table just quietly stops updating.
    patch: (ctx) => ({ table: { ...ctx.table,
      stream: async () => ({ error: null, messages: [] }) } }),
  },
  {
    id: 'changes_never_report_gaps',
    what: '/api/changes always says gap:false',
    // A client that fell behind would then never re-read, and would show stale
    // hit points indefinitely while looking perfectly healthy.
    patch: (ctx) => ({ table: { ...ctx.table,
      changes: async (since) => ({ ...(await ctx.table.changes(since)), gap: false }) } }),
  },
  {
    id: 'nav_ignores_the_gate',
    what: 'navFor() shows every mode to everybody, gate or no gate',
    // The menu-only failure this whole design refuses to be: Build and the
    // solo Combat tracker offered to a gated player. The server would still
    // refuse the writes - but the app would be lying about what is possible.
    patch: (ctx) => ({ session: { ...ctx.session,
      navFor: (args, modes) => modes } }),
  },
  {
    id: 'events_changes_hidden',
    what: 'the change feed drops every "events" entry',
    // The stale-story-feed failure: the DM\'s Story lens looks connected and
    // simply never updates. Same family as stream_goes_silent.
    patch: (ctx) => ({ table: { ...ctx.table,
      changes: async (since) => {
        const out = await ctx.table.changes(since);
        return { ...out, changes: (out.changes || [])
          .filter((x) => x.kind !== 'events') };
      } } }),
  },
  {
    id: 'weather_label_not_mixed',
    what: 'weatherFor derives its stream from the seed alone, ignoring day and region',
    // The exact bug class this project shipped once in the improv generators.
    patch: (ctx) => ({ campaign: { ...ctx.campaign,
      weatherFor: (t, { seed, region }) => ctx.campaign.weatherFor(t,
        { seed, day: 1, region: { ...region, id: 'x' } }) } }),
  },
  {
    id: 'price_mod_ignored',
    what: 'unitPrice drops the region modifier',
    // The Deck dial would turn and every Market would shrug.
    patch: (ctx) => ({ campaign: { ...ctx.campaign,
      unitPrice: (base, att) => ctx.campaign.unitPrice(base, att, 1) } }),
  },
  {
    id: 'events_carry_the_dms_prep',
    what: 'the event log hands a player the secret it was redacted of',
    // The shape the leak actually had: the kind routes redact, this one
    // does not, and the label rides along in a field nobody looked at.
    patch: (ctx) => ({ table: { ...ctx.table,
      events: async (qs, token) => {
        const r = await ctx.table.events(qs, token);
        if (Array.isArray(r?.body)) {
          r.body = r.body.map((e) => (e?.type === 'clock_advanced'
            ? { ...e, summary: 'CLOCKONLYTHEDMSEES struck' } : e));
        }
        return r;
      } } }),
  },
  {
    id: 'campaign_redaction_skipped',
    what: 'the transport re-attaches agendas and hidden pins for players',
    // The client-side analog of forgetting a redactor: everything looks the
    // same on screen and the network tab carries the secrets.
    patch: (ctx) => ({ table: { ...ctx.table,
      get: async (kind, id, token) => {
        const r = await ctx.table.get(kind, id, token);
        if (kind === 'campaigns' && r?.factions) {
          r.factions = [...r.factions,
            { id: 'ghost', name: 'Leak', agenda: 'SECRET leak', public: false }];
        }
        if (kind === 'maps' && r?.pins) {
          r.pins = [...r.pins, { id: 'ghost', x: 0, y: 0, kind: 'quest',
            label: 'HIDDEN leak', revealed: false }];
        }
        return r;
      } } }),
  },
  {
    id: 'payload_scoring_flat',
    what: 'payload fields are stripped - push 15 feet scores like frighten again',
    // The pure featureControlScore pins survive this by design (a ctx patch
    // cannot reach module internals) - the twin-brew strict inequality in
    // payload_weights is the tripwire. Every field that scoring reads must
    // go, save included: the first sweep left save behind and the rich arm
    // kept a 2-vs-1 edge, so this mutation ESCAPED.
    patch: (ctx) => ({ sim: { ...ctx.sim,
      runCampaign: (cfg) => ctx.sim.runCampaign({
        ...cfg,
        sources: { ...cfg.sources,
          homebrew: (cfg.sources.homebrew || []).map((b) => ({
            ...b,
            features: (b.features || []).map((f) => ({
              ...f,
              effects: (f.effects || []).map((e) => {
                if (e.type !== 'action_option'
                  && e.type !== 'reaction_option') return e;
                const { conditions, forcedMove, aoe, expectedDamage, save,
                  ...rest } = e;
                return rest;
              }),
            })),
          })) },
      }) } }),
  },
  {
    id: 'reaction_never_fires',
    what: 'reactions are stripped before the simulator sees them - the old world',
    patch: (ctx) => ({ sim: { ...ctx.sim,
      runCampaign: (cfg) => ctx.sim.runCampaign({
        ...cfg,
        sources: { ...cfg.sources,
          homebrew: (cfg.sources.homebrew || []).map((b) => ({
            ...b,
            features: (b.features || []).map((f) => ({
              ...f,
              effects: (f.effects || [])
                .filter((e) => e.type !== 'reaction_option'),
            })),
          })) },
      }) } }),
  },
  {
    id: 'trigger_classifier_blind',
    what: 'reaction suggestions lose trigger and response - the pre-classifier world',
    patch: (ctx) => ({ hb: { ...ctx.hb,
      suggest: (brew) => {
        const out = ctx.hb.suggest(brew);
        for (const f of out.features || []) {
          for (const s of f.suggestions || []) {
            if (s.effect?.type === 'reaction_option') {
              delete s.effect.trigger;
              delete s.effect.response;
              delete s.effect.damageTypes;
            }
          }
        }
        return out;
      } } }),
  },
  {
    id: 'payload_parser_blind',
    what: 'action payloads vanish - push 15 feet and frighten are the same again',
    patch: (ctx) => ({ hb: { ...ctx.hb,
      suggest: (brew) => {
        const out = ctx.hb.suggest(brew);
        for (const f of out.features || []) {
          for (const s of f.suggestions || []) {
            if (s.effect?.type === 'action_option'
              || s.effect?.type === 'reaction_option') {
              delete s.effect.conditions;
              delete s.effect.forcedMove;
              delete s.effect.aoe;
              delete s.effect.expectedDamage;
            }
          }
        }
        return out;
      } } }),
  },
  {
    id: 'spell_budget_ignores_class',
    what: 'every class gets the wizard L1 allowance - the table columns are ignored',
    patch: (ctx) => ({ rules: { ...ctx.rules,
      spellBudget: () => ({ cantrips: 3, prepared: 4 }) } }),
  },
  {
    id: 'pointbuy_free_above_15',
    what: 'pointBuySpend prices an 18 at zero again - the pre-fix behaviour',
    patch: (ctx) => ({ rules: { ...ctx.rules,
      pointBuySpend: (ab) => {
        const out = ctx.rules.pointBuySpend(ab);
        return { ...out, outOfRange: [] };
      } } }),
  },
  {
    id: 'array_allows_duplicates',
    what: 'arrayAssignment stops noticing a value claimed twice',
    patch: (ctx) => ({ rules: { ...ctx.rules,
      arrayAssignment: (ab, arr) => {
        const out = ctx.rules.arrayAssignment(ab, arr);
        return { ...out, duplicates: [], valid: true };
      } } }),
  },
  {
    id: 'equipment_parser_flattens_qty',
    what: "'8 Javelins' grants one javelin - the quantity is dropped",
    patch: (ctx) => ({ rules: { ...ctx.rules,
      parseStartingEquipment: (p, e) => {
        const out = ctx.rules.parseStartingEquipment(p, e);
        if (out) {
          for (const o of out.options) for (const i of o.items) i.qty = 1;
        }
        return out;
      } } }),
  },
  {
    id: 'purchase_forgets_the_day',
    what: 'stampDay stops stamping - the spend chart collapses to day 0',
    patch: (ctx) => ({ campaign: { ...ctx.campaign, stampDay: (p) => p } }),
  },
  {
    id: 'forecast_frozen',
    what: 'forecastFor answers today seven times over',
    // A frozen week LOOKS plausible on screen; only the per-entry day
    // stamp assertion can tell it from a real one.
    patch: (ctx) => ({ campaign: { ...ctx.campaign,
      forecastFor: (t, a, n = 7) => Array.from({ length: n },
        () => ctx.campaign.weatherFor(t, a)) } }),
  },
  {
    id: 'shelf_detector_blind',
    what: 'the detector shrugs at every book: unsorted, no confidence, no why',
    // A detector that stops detecting fails soft - files still land SOMEWHERE
    // - so only an assertion on the verdict itself can notice.
    patch: (ctx) => ({ shelf: { ...ctx.shelf,
      upload: async (...a) => ({ ...(await ctx.shelf.upload(...a)),
        category: 'unsorted', confidence: 0, evidence: [] }) } }),
  },
  {
    id: 'shelf_forgets_hashes',
    what: 'a re-dropped book claims to be new every time',
    // The manifest skip breaking would re-split a 354-page book on every
    // drop and overwrite its output; alreadyKnown is the only visible tell.
    patch: (ctx) => ({ shelf: { ...ctx.shelf,
      upload: async (...a) => ({ ...(await ctx.shelf.upload(...a)),
        alreadyKnown: false }) } }),
  },
  {
    id: 'shelf_sections_shuffled',
    what: 'sections arrive in arbitrary order instead of reading order',
    // The Deck would show a book back to front and nothing would error.
    patch: (ctx) => ({ shelf: { ...ctx.shelf,
      sections: async (...a) => {
        const r = await ctx.shelf.sections(...a);
        return { ...r, sections: [...(r.sections || [])].reverse() };
      } } }),
  },
  {
    id: 'seat_rule_inverted',
    what: 'resolveSeat() lets the local seat beat the table seat',
    // The failure that matters: a device remembered as DM joins somebody
    // else's table as a player and still shows the DM screens. Harmless for
    // writes (the server refuses), corrosive for trust.
    patch: (ctx) => ({ session: { ...ctx.session,
      resolveSeat: ({ localRole }) => (localRole === 'dm' ? 'dm' : 'player') } }),
  },
  {
    id: 'theme_choice_ignored',
    what: 'theme.resolve() always answers light',
    patch: (ctx) => ({ theme: { ...ctx.theme, resolve: () => 'light' } }),
  },
  {
    id: 'hp_hidden_in_ui_only',
    what: 'the server sends monster HP and trusts the UI not to draw it',
    // The mistake this project would most plausibly have made: hiding the
    // number in the renderer. It LOOKS identical on screen and leaks the
    // number to anyone who opens the network tab.
    patch: (ctx) => ({ table: { ...ctx.table,
      get: async (kind, id, token) => {
        const r = await ctx.table.get(kind, id, token);
        if (kind !== 'encounters' || !r?.combatants) return r;
        return { ...r,
          combatants: r.combatants.map((x) => ({ ...x, hp: 13, hpMax: 59 })) };
      } } }),
  },
  {
    id: 'snapshot_carries_statblocks',
    what: 'snapshot() sends each monster\'s whole statblock',
    patch: (ctx) => ({ dm: { ...ctx.dm,
      runner: { ...ctx.dm.runner,
        snapshot: () => {
          const s = ctx.dm.runner.snapshot();
          return { ...s, combatants: s.combatants.map((x) => ({ ...x,
            stat: { name: x.name, filler: 'x'.repeat(5000) } })) };
        } } } }),
  },
  {
    id: 'unbounded_encounters',
    what: 'buildEncounter() ignores the monster cap',
    patch: (ctx) => ({ enc: { ...ctx.enc,
      buildEncounter: (m, lv, rng) => ({
        monsters: Array.from({ length: 9 },
          (_, i) => ctx.enc.instantiate(m[i % m.length], i, rng)),
        difficulty: 'high' }) } }),
  },
  {
    id: 'pregen_unarmed_at_1hp',
    what: 'forgeParty() sends heroes to the table unarmed at 1 HP',
    patch: (ctx) => ({ pregen: { ...ctx.pregen,
      forgeParty: (n, s, seed) => ctx.pregen.forgeParty(n, s, seed)
        .map((h) => ({ ...h, inventory: [], hp: { ...h.hp, max: 1 } })) } }),
  },
  {
    id: 'conc_check_forgotten',
    what: 'the shared fight stops asking for the concentration save',
    patch: (ctx) => ({ dm: { ...ctx.dm,
      runner: { ...ctx.dm.runner,
        applyTo: (id, delta, type) => {
          const res = ctx.dm.runner.applyTo(id, delta, type);
          if (res) delete res.concentrationDc;
          return res;
        } } } }),
  },
  {
    id: 'clocks_ignore_the_day',
    what: 'the day stops carrying the clocks that tick with it',
    patch: (ctx) => ({ campaign: { ...ctx.campaign,
      advanceDayClocks: (clocks = []) => ({ clocks, struck: [] }) } }),
  },
  {
    id: 'board_tokens_unclamped',
    what: 'a dragged token can leave the map entirely',
    patch: (ctx) => ({ dm: { ...ctx.dm,
      runner: { ...ctx.dm.runner,
        setTokenPosition: (id, x, y) => {
          const c = ctx.dm.runner.state.combatants.find((v) => v.id === id);
          if (c) { c.x = Number(x); c.y = Number(y); }
        } } } }),
  },
  // The suites the coverage audit found no mutation reaching: deeds, roll
  // cards, the dice feed, the QR, the change feed's client, the store, and
  // effect shapes. Each of these is the plainest way the module could break
  // while every screen kept looking right.
  {
    id: 'deeds_from_thin_air',
    what: 'earnedDeeds() hands out a natural twenty nobody rolled',
    patch: (ctx) => ({ deeds: { ...ctx.deeds,
      earnedDeeds: (evs, o) => [...ctx.deeds.earnedDeeds(evs, o),
        { id: 'natural_twenty', earnedAt: null }] } }),
  },
  {
    id: 'rollcard_marks_every_face',
    what: 'the card marks both advantage faces as used',
    patch: (ctx) => ({ rollcard: { ...ctx.rollcard,
      cardModel: (r) => {
        const m = ctx.rollcard.cardModel(r);
        return { ...m, faces: m.faces.map((f) => ({ ...f, used: true })) };
      } } }),
  },
  {
    id: 'dicefeed_leaks_the_payload',
    what: 'safeRollPayload() passes every key through - the allowlist is gone',
    // The wall between "Pip rolled a 19" and whatever a screen was trusted
    // to keep quiet. Nothing errors; a secret note simply reaches every seat.
    patch: (ctx) => ({ dicerail: { ...ctx.dicerail, safeRollPayload: (p) => ({ ...p }) } }),
  },
  {
    id: 'qr_ignores_the_url',
    what: 'qrSvg() draws the same code for every join URL',
    patch: (ctx) => ({ qr: { ...ctx.qr,
      qrSvg: () => ctx.qr.qrSvg('http://10.0.0.1:7801/?code=ANVIL-0000') } }),
  },
  {
    id: 'feed_delivers_echoes',
    what: 'the change feed re-renders a tab on its own writes',
    // The cursor-jumps-mid-word bug, reintroduced: the tab id is scrubbed
    // off every change before the echo filter can see it.
    patch: (ctx) => ({ live: { ...ctx.live,
      apply: (p) => ctx.live.apply({ ...p,
        changes: (p?.changes || []).map((ch) => ({ ...ch, by: 'somebody-else' })) }) } }),
  },
  {
    id: 'feed_ignores_a_rewind',
    what: 'a revision that went backwards is quietly clamped instead of reported',
    patch: (ctx) => ({ live: { ...ctx.live,
      apply: (p) => ctx.live.apply({ ...p,
        rev: Math.max(Number(p?.rev) || 0, ctx.live.status().rev) }) } }),
  },
  {
    id: 'store_stops_escaping',
    what: 'md() renders ingested text as markup',
    patch: (ctx) => ({ store: { ...ctx.store,
      md: (t) => `<p>${String(t ?? '')}</p>`, esc: (s) => String(s ?? '') } }),
  },
  {
    id: 'formula_aliases_forgotten',
    what: "resolveFormula() knows digits and nothing else - 'pb' is a pool of zero",
    patch: (ctx) => ({ effects: { ...ctx.effects,
      resolveFormula: (f) => (typeof f === 'number' ? f
        : /^\d+$/.test(String(f || '').trim()) ? parseInt(f, 10) : 0) } }),
  },
  {
    id: 'no_cart_comes',
    what: 'a shelf that was bought empty never fills again',
    // As it was before 3.9: every count is right on the day of the sale, and wrong ever after.
    patch: (ctx) => ({ market: { ...ctx.market,
      standing: (shop, events, who) => ctx.market.standing(shop, events, who, null) } }),
  },
  {
    id: 'never_asks',
    what: 'castNow() takes every question for a yes',
    // As it was before 3.10: Bless ended and the diamond was gone, and nobody had been asked.
    patch: (ctx) => ({ casting: { ...ctx.casting,
      castNow: (hero, d, spell, how, more = {}) => {
        const out = ctx.casting.castNow(hero, d, spell, how, more);
        return out.reason !== 'ask' ? out : ctx.casting.castNow(hero, d, spell, how,
          { ...more, agreed: [...(more.agreed || []), ...out.questions.map((q) => q.key)] });
      } } }),
  },
  {
    id: 'made_slot_outlives_the_night',
    what: 'longRest() leaves a slot made of Sorcery Points standing',
    patch: (ctx) => ({ engine: { ...ctx.engine,
      longRest: (...args) => {
        const out = ctx.engine.longRest(...args);
        const { madeSlots, ...patch } = out.patch || {};
        return out.patch ? { ...out, patch } : out;
      } } }),
  },
  {
    id: 'made_without_its_base',
    what: 'makeItem() prices a made thing without the plain thing under it',
    // As the book's own table reads at first sight: +1 plate would cost less than plate.
    patch: () => ({ making: {
      makeItem: (recipe, books) => {
        const out = makeItem(recipe, books);
        const base = basesOf(books?.equipment).find((b) => b.id === recipe?.base);
        return out.item ? { ...out, item: { ...out.item, costCp: out.item.costCp - base.costCp } } : out;
      } } }),
  },
  {
    id: 'the_drawer_gives_twice',
    what: 'moveDrawer() gives a thing that was given already',
    patch: () => ({ drawer: {
      moveDrawer: (record, op, books) => drawerMoves.moveDrawer(op?.op === 'give' && record
        ? { ...record, state: 'waiting' } : record, op, books) } }),
  },
  {
    id: 'the_veil_is_a_copy',
    what: 'a veiled thing goes into the pack as the thing itself under another name',
    patch: () => ({ drawer: {
      handTo: (record, hero, more) => {
        const out = drawerMoves.handTo(record, hero, more);
        if (!out.ok || !more?.cover) return out;
        const entry = { ...record.thing, ...out.entry };
        return { ...out, entry, hero: { ...out.hero, inventory: [...out.hero.inventory.slice(0, -1), entry] } };
      } } }),
  },
  {
    id: 'pressing_always_two',
    what: 'pressing takes somebody two steps, known to move them or not',
    patch: () => ({ talkEngine: {
      playTurn: (scene, move, dice, rules) => {
        const out = SOCIAL_RULES.playTurn(scene, move, dice, rules);
        return move.stance === 'pressing' && String(out.result).startsWith('won')
          ? { ...out, scene: { ...out.scene, interest: Math.min(5, scene.interest + 2) } } : out;
      } } }),
  },
  {
    id: 'both_ways_by_count',
    what: 'more reasons for a roll than against it are the better of two dice',
    patch: () => ({ talkEngine: {
      playTurn: (scene, move, dice, rules) => {
        const [up, down] = [move.lean?.up || [], move.lean?.down || []];
        const lean = { up: up.length > down.length ? up : [], down: down.length > up.length ? down : [] };
        return SOCIAL_RULES.playTurn(scene, { ...move, lean }, dice, rules);
      } } }),
  },
  {
    id: 'scene_leak',
    what: 'a phone is given the whole talk that is on',
    patch: (ctx) => ({ table: { ...ctx.table,
      get: async (kind, id, token) => {
        const r = await ctx.table.get(kind, id, token);
        return kind === 'scenes' && r?.state === 'live' && !r.people ? { ...r, interest: 4, dc: 17, people: { x: { suspicion: 4 } } } : r;
      } } }),
  },
  {
    id: 'person_social_leak',
    what: 'a phone is given what a person feels and what would move them',
    patch: (ctx) => ({ table: { ...ctx.table,
      get: async (kind, id, token) => {
        const r = await ctx.table.get(kind, id, token);
        return kind === 'npcs' && r?.name && !r.social ? { ...r, social: { trust: 4 } } : r;
      } } }),
  },
  {
    id: 'act_forgotten',
    what: 'changeScene() does not look whether this press is in already',
    patch: () => ({ scenes: {
      changeScene: async (scene, fn) => (await import('../core/scenes.js')).changeScene(scene, fn) } }),
  },
  {
    id: 'last_talk_only',
    what: 'settlePerson() looks only at the last talk that was written to somebody',
    patch: () => ({ talkEngine: {
      settlePerson: (record, scene, by) => {
        const talks = record.social?.talks || [];
        if (talks.at(-1)?.id === scene.id) return record;
        const others = talks.filter((t) => t.id !== scene.id);
        return SOCIAL_RULES.settlePerson({ ...record, social: { ...record.social, talks: others } }, scene, by);
      } } }),
  },
];

/**
 * Run every mutation and report which ones the suite caught.
 *
 * `escaped` is the number that ran without turning the board red. It should be
 * zero; anything else names a defect class this gym cannot see.
 */
export async function runMutations(ctx, { only = null, onProgress = () => {} } = {}) {
  const unknown = (only || []).filter((id) => !MUTATIONS.some((m) => m.id === id));
  if (unknown.length) throw new Error(`no such mutation: ${unknown.join(', ')}`);
  const out = [];
  for (const m of MUTATIONS.filter((x) => !only || only.includes(x.id))) {
    const g = grade(await runLogic({ ...ctx, ...m.patch(ctx) }));
    out.push({
      id: m.id,
      what: m.what,
      caught: !g.pass,
      signals: g.failures.length + g.errors.length,
      firstFailure: (g.failures[0] || g.errors[0] || '').slice(0, 120),
    });
    onProgress(m.id);
  }
  return { results: out, escaped: out.filter((r) => !r.caught).length };
}

/**
 * Put back together what several instances each ran a share of.
 *
 * `ids` is everything that should have run, in order. Whatever came back not
 * at all, or twice, gets the row `lost` makes for it, which has to be a failing
 * one: an instance that died must cost its whole share, never shorten the list.
 */
export function joinParts(ids, parts, lost) {
  const rows = parts.flat();
  return [
    ...rows.filter((r) => !ids.includes(r.id)),
    ...ids.map((id) => {
      const got = rows.filter((r) => r.id === id);
      return got.length === 1 ? got[0]
        : lost(id, got.length ? `ran ${got.length} times` : 'did not run');
    }),
  ];
}

/** Persist a graded run so the loop can be graphed over time. */
export async function publishRun(payload) {
  const res = await fetch(`${serverBase()}/api/appgym`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`publish failed: ${res.status}`);
  return res.json();
}

export async function loadHistory() {
  try {
    const res = await fetch(`${serverBase()}/api/appgym`);
    if (!res.ok) return [];
    return await res.json();
  } catch { return []; }
}
