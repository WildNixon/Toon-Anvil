/**
 * The G3 collector: what foundry-gym/contracts/G3-artifacts.md promises, with its amendments.
 *
 *     GYM_RUN_DIR=<run folder> node tools/g3_collect.mjs
 *
 * It imports the modules a browser loads from app/, casts the spells of the
 * fixed cases written below, and writes what the app answered into the run
 * folder. It holds no rule of casting: a case says who casts what, never what
 * that should come to. No die is random, so two runs write the same rows.
 *
 * G3_BREAK=concentration|ritual|targets|materials|turn|points|ask breaks one
 * thing on purpose, between the case and the shipped code or between the code
 * and the file, so a lane can be seen to fail. Such a run is never a counted run.
 *
 * WHAT THE APP ANSWERS NEVER STOPS A RUN. A shipped function that throws, gives
 * nothing or is not there is a row that says so in `app_error`, with null where
 * the answer should stand. The checks at the end count what each case was built
 * to ask, from what was put in, and never look at an answer. Only fewer cases
 * than the contract says, or a file that cannot be read or written, writes no
 * manifest and ends with an error.
 */

import { readFile, stat, writeFile } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const APP = pathToFileURL(`${ROOT}/app/`).href;
const BREAKS = ['concentration', 'ritual', 'targets', 'materials', 'turn', 'points', 'ask'];
const BREAK = process.env.G3_BREAK || null;
const RUN = process.env.GYM_RUN_DIR;

/** The run ends here, before anything is on disk. */
const fail = (what, code = 1) => {
  console.error(`g3_collect: ${what}. Nothing was written.`);
  process.exit(code);
};
if (BREAK && !BREAKS.includes(BREAK)) fail(`G3_BREAK is "${BREAK}". It may be one of: ${BREAKS.join(', ')}`, 2);
if (!RUN || !(await stat(RUN).catch(() => null))?.isDirectory()) fail('GYM_RUN_DIR does not name a folder', 2);

/* The app reads its own data with fetch(), and node's fetch opens no file. */
const netFetch = globalThis.fetch;
globalThis.fetch = async (url, opts) => {
  const address = String(url?.url || url);
  if (!address.startsWith('file:')) return netFetch(url, opts);
  try {
    const text = await readFile(fileURLToPath(address), 'utf8');
    return { ok: true, status: 200, json: async () => JSON.parse(text), text: async () => text };
  } catch {
    return { ok: false, status: 404, json: async () => { throw new Error('not found'); }, text: async () => '' };
  }
};

/* What the app draws at random is a count here, so that two runs are the same. */
let drawn = 0;
Object.defineProperty(globalThis.crypto, 'getRandomValues', { configurable: true,
  value: (into) => { for (let i = 0; i < into.length; i += 1) { drawn += 1; into[i] = Math.imul(drawn, 2654435761) >>> 0; } return into; } });

const started = new Date().toISOString();
const json = async (rel) => JSON.parse(await readFile(path.join(ROOT, rel), 'utf8'));
const copy = (x) => JSON.parse(JSON.stringify(x));
const num = (prefix, n) => `${prefix}${String(n + 1).padStart(3, '0')}`;

/** A module of the app. One that cannot be read has no functions, and each row that asks it says so. */
async function load(rel) {
  try { return await import(APP + rel); } catch (err) {
    // `then` is what an await asks of anything it is handed, and this is no promise.
    return new Proxy({}, { get: (_, name) => (name === 'then' ? undefined
      : () => { throw new Error(`${rel} could not be read, for ${String(name)}(): ${err.message}`); }) });
  }
}
const [casting, sorcery, materials, spellcast, engine, deriveJs, eventsJs, fightJs] = await Promise.all(
  ['casting', 'sorcery', 'materials', 'spellcast', 'engine', 'derive', 'events', 'fight'].map((n) => load(`core/${n}.js`)));

const inBook = (name) => json(`app/data/compendium/${name}.json`);
const [spells, monsters, classes, species, backgrounds, feats, equipment, srdEffects, numbers, version] = await Promise.all([
  ...['spells', 'monsters', 'classes', 'species', 'backgrounds', 'feats', 'equipment'].map(inBook),
  json('app/data/srd-effects.json'), json('app/data/spell-mechanics.json'), readFile(path.join(ROOT, 'VERSION'), 'utf8'),
]).catch((err) => fail(`a data file cannot be read: ${err.message}`));
const SOURCES = { classes, species, backgrounds, feats, equipment, srdEffects, homebrew: [] };
const spellOf = (id) => spells.find((s) => s.id === id) || fail(`a case names the spell "${id}", and the book has none`);
const beast = (id) => monsters.find((m) => m.id === id) || fail(`a case names the monster "${id}", and the book has none`);

const files = {};
/** The cases of each file, in the order of its rows, for the checks at the end. Never written. */
const built = {};

/* ------------------------------------------------------------------ */
/* asking the app                                                      */
/* ------------------------------------------------------------------ */

/** Nothing is written with a hole in it: an answer that is not there is a fault of the app. */
function whole(x, at = '') {
  if (x === undefined || Number.isNaN(x)) throw new Error(`the app gave nothing for ${at || 'the answer'}`);
  if (x && typeof x === 'object') for (const [k, v] of Object.entries(x)) whole(v, at ? `${at}.${k}` : k);
  return x;
}

/** What a function gave that others go on with. Null can be an answer; nothing at all cannot. */
function given(name, x) {
  if (x === undefined) throw new Error(`${name}() gave nothing`);
  return x;
}

/** What `fn` answers, or `none` with what was thrown. */
function answered(none, fn) {
  try { return whole(fn()); } catch (err) { return { ...none, app_error: String(err?.message || err) }; }
}

const nothing = (...names) => Object.fromEntries(names.map((n) => [n, null]));

/** A script, step by step. From the step that threw on, there is no answer. */
function script(steps, none, play) {
  let error = null;
  const out = steps.map((s) => {
    if (error === null) {
      const { app_error: said, ...got } = answered(none(s), () => play(s));
      if (said === undefined) return { ...s, ...got };
      error = said;
    }
    return { ...s, ...none(s) };
  });
  return { steps: out, ...(error === null ? {} : { app_error: error }) };
}

/* ------------------------------------------------------------------ */
/* the heroes                                                          */
/* ------------------------------------------------------------------ */

const CASTS_WITH = { bard: 'cha', cleric: 'wis', druid: 'wis', paladin: 'cha', ranger: 'wis', sorcerer: 'cha', warlock: 'cha', wizard: 'int' };
const FULL = ['wizard', 'cleric', 'druid', 'bard', 'sorcerer', 'ranger', 'paladin', 'warlock'];
/** The first of the classes above with this spell on its list. */
const whoCasts = (spell) => FULL.find((c) => spell.classes.some((x) => x.toLowerCase() === c));

/** A hero of one or more classes, with these spells prepared. */
function heroOf(cls, prepared, { score = 18, ...more } = {}) {
  const ability = CASTS_WITH[cls[0].class] || 'cha';
  return { id: 'ann', name: 'Ann', ruleset: '2024', classes: copy(cls),
    abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 10, [ability]: score }, abilityBonuses: {}, skills: [], feats: [],
    hp: { current: 40 }, inventory: [], currency: {}, spells: { prepared, known: [] }, slotState: {}, resourceState: {}, ...more };
}
const one = (cls, level) => [{ class: cls, level }];
const deriveOf = (hero) => deriveJs.derive(hero, SOURCES);

/** The ordinary slots of a sheet, by level: { "1": { max, left } }. */
function slotsOf(d) {
  const sc = d.spellcasting;
  return Object.fromEntries((sc?.slots || []).flatMap((max, i) => (max > 0 ? [[String(i + 1), { max, left: max - (sc.slotState[i + 1] || 0) }]] : [])));
}
const pactOf = (d) => engine.pactLeft(d.spellcasting);
const slotsLeft = (hero) => { const d = deriveOf(hero); return Object.values(slotsOf(d)).reduce((n, s) => n + s.left, 0) + pactOf(d); };

/** Every slot there is, spent. */
function spentAll(hero) {
  const d = deriveOf(hero);
  return { ...hero, slotState: Object.fromEntries(Object.entries(slotsOf(d)).map(([k, s]) => [k, s.max])), pactUsed: pactOf(d) };
}

const cast = (hero, spell, how, more = {}) => casting.castNow(hero, deriveOf(hero), spell, how, { mech: numbers.mechanics[spell.id], turn: null, agreed: [], ...more });
const keysOf = (got) => got.questions.map((q) => q.key);
const asksFor = (got, kind) => got.questions.find((q) => q.kind === kind) || null;

/** Cast, with a yes to every question that comes. */
function castAgreed(hero, spell, how, more = {}) {
  let agreed = [...(more.agreed || [])];
  let got = cast(hero, spell, how, { ...more, agreed });
  for (let i = 0; !got.ok && got.reason === 'ask' && i < 5; i += 1) {
    agreed = [...agreed, ...keysOf(got)];
    got = cast(hero, spell, how, { ...more, agreed });
  }
  return got;
}

/** The dice of a casting: each shows its highest face, or its lowest. */
const DICE = { high: { die: (sides) => sides }, low: { die: () => 1 } };

/** One casting as the sheet does it, from the payment to the Story's line. */
function castWhole(hero, spell, how, dice = 'low') {
  const done = castAgreed(hero, spell, how);
  if (!done.ok) throw new Error(`castNow() refused it: ${done.reason}`);
  const d = deriveOf(hero);
  const mech = numbers.mechanics[spell.id];
  const plan = spellcast.planSpell(spell, mech, d, { slotLevel: done.level });
  const res = plan ? given('rollSpell', spellcast.rollSpell(plan, d, { rng: DICE[dice] })) : null;
  return casting.castEvent(done.hero, spell, done, { res, ask: casting.askOf(spell, mech, plan, res, { d, targets: done.targets }) });
}

/* ------------------------------------------------------------------ */
/* concentration.jsonl                                                 */
/* ------------------------------------------------------------------ */

function concentrationCases() {
  const out = [];
  const add = (held, spell, { ritual = false, changed = null } = {}) => out.push({ held, spell, ritual,
    changed: changed === null ? null : { held: changed.to } });
  const R = { ritual: true };
  const other = (to, more = {}) => ({ changed: { to }, ...more });
  // One that needs Concentration, while another is held.
  for (const [held, spell] of [['Bless', 'hold-person'], ['Haste', 'fly'], ['Fly', 'haste'], ['Bane', 'web'], ['Web', 'invisibility'],
    ['Hold Person', 'banishment'], ['Invisibility', 'polymorph'], ['Hex', 'wall-of-fire'], ['Bless', 'spirit-guardians'],
    ['Faerie Fire', 'call-lightning'], ['Slow', 'hypnotic-pattern'], ['Confusion', 'slow'], ['Hunter\'s Mark', 'hex'],
    ['Detect Magic', 'bane'], ['Hypnotic Pattern', 'control-weather']]) add(held, spell);
  for (const [held, spell] of [['Fly', 'fly'], ['Haste', 'haste'], ['Hold Person', 'hold-person']]) add(held, spell);
  // A Ritual and a long casting, of spells that do not need it themselves.
  for (const [held, spell] of [['Bless', 'comprehend-languages'], ['Fly', 'unseen-servant'], ['Haste', 'water-breathing'], ['Bane', 'speak-with-animals'],
    ['Web', 'floating-disk'], ['Bless', 'water-walk'], ['Slow', 'alarm']]) add(held, spell, R);
  for (const [held, spell] of [['Bless', 'animate-dead'], ['Bless', 'prayer-of-healing'], ['Fly', 'fabricate'], ['Bane', 'commune'],
    ['Haste', 'creation'], ['Invisibility', 'tiny-hut'], ['Hex', 'dream']]) add(held, spell);
  for (const [held, spell] of [['Bless', 'detect-magic'], ['Hex', 'silence'], ['Detect Magic', 'detect-magic']]) add(held, spell, R);
  // What needs none leaves the held one alone. Plant Growth is cast in the first of its two ways.
  for (const [held, spell] of [['Fly', 'fireball'], ['Haste', 'magic-missile'], ['Bless', 'cure-wounds'], ['Web', 'shield'], ['Fly', 'misty-step'],
    ['Bane', 'lightning-bolt'], ['Slow', 'counterspell'], ['Bless', 'aid'], ['Invisibility', 'mage-armor'], ['Haste', 'comprehend-languages'],
    ['Faerie Fire', 'plant-growth']]) add(held, spell);
  for (const [spell, more] of [['fly'], ['hold-person'], ['fireball'], ['alarm', R], ['animate-dead'], ['plant-growth']]) add(null, spell, more);
  // Another device changed the hero between the question and the yes.
  add('Bless', 'hold-person', other('Bane'));
  add('Haste', 'fly', other('Web'));
  add('Fly', 'comprehend-languages', other('Invisibility', R));
  add('Bless', 'animate-dead', other('Hold Person'));
  add('Haste', 'web', other('Web'));
  add('Bless', 'banishment', other(null));
  add('Fly', 'floating-disk', other(null, R));
  add('Hex', 'commune', other(null));
  return out;
}

function concentrationRows() {
  const cases = concentrationCases();
  built['concentration.jsonl'] = cases;
  files['concentration.jsonl'] = cases.map((c, n) => ({ id: num('C', n), ...c, ...answered(nothing('asked', 'no_changed', 'asked_again', 'holds', 'ended'), () => {
    const spell = spellOf(c.spell);
    const holding = (held) => heroOf(one(whoCasts(spell), 20), [c.spell], { concentration: BREAK === 'concentration' ? null : held });
    let hero = holding(c.held);
    const before = JSON.stringify(hero);
    const how = c.ritual ? { ritual: true } : {};
    const first = cast(hero, spell, how);
    const asked = asksFor(first, 'concentration')?.on ?? null;
    let last = first;
    let again = null;
    if (!first.ok) {
      const agreed = keysOf(first);
      const unchanged = JSON.stringify(first.hero) === before && JSON.stringify(hero) === before;
      if (c.changed) hero = holding(c.changed.held);
      const second = cast(hero, spell, how, { agreed });
      again = asksFor(second, 'concentration')?.on ?? null;
      last = second.ok ? second : castAgreed(hero, spell, how, { agreed: [...agreed, ...keysOf(second)] });
      if (!last.ok) throw new Error(`castNow() did not cast it: ${last.reason}`);
      return { asked, no_changed: asked === null ? null : !unchanged, asked_again: again, ...ending(last) };
    }
    return { asked, no_changed: null, asked_again: again, ...ending(last) };
  }) }));
}
const ending = (done) => ({ holds: done.hero.concentration ?? null, ended: done.events.filter((e) => e.type === 'concentration_broken')
  .map((e) => ({ spell: e.payload.spell, to: e.payload.to ?? null, why: e.payload.why })) });

/* ------------------------------------------------------------------ */
/* rituals.jsonl                                                       */
/* ------------------------------------------------------------------ */

function ritualCases() {
  const out = [];
  const add = (cls, level, spell, left = 'all', prepared = true) => out.push({ hero: { class: cls, level }, spell, prepared, slots_left: left });
  const X = 'none';
  // The 29 with the tag.
  for (const [cls, level, spell, left] of [['ranger', 3, 'alarm', X], ['bard', 4, 'animal-messenger'], ['cleric', 5, 'augury', X], ['cleric', 9, 'commune'],
    ['druid', 9, 'commune-with-nature', X], ['wizard', 1, 'comprehend-languages', X], ['warlock', 9, 'contact-other-plane'], ['wizard', 6, 'detect-magic', X],
    ['druid', 2, 'detect-poison-and-disease'], ['cleric', 7, 'divination', X], ['wizard', 5, 'find-familiar'], ['wizard', 2, 'floating-disk', X],
    ['cleric', 11, 'forbiddance'], ['paladin', 5, 'gentle-repose', X], ['bard', 1, 'identify'], ['warlock', 3, 'illusory-script', X],
    ['wizard', 11, 'instant-summons'], ['druid', 3, 'locate-animals-or-plants', X], ['bard', 3, 'magic-mouth'], ['cleric', 5, 'meld-into-stone', X],
    ['wizard', 5, 'phantom-steed'], ['paladin', 2, 'purify-food-and-drink', X], ['ranger', 5, 'silence'], ['druid', 1, 'speak-with-animals', X],
    ['bard', 9, 'telepathic-bond'], ['wizard', 7, 'tiny-hut', X], ['warlock', 1, 'unseen-servant'], ['sorcerer', 5, 'water-breathing', X],
    ['cleric', 6, 'water-walk']]) add(cls, level, spell, left);
  // A few again, by somebody else.
  add('wizard', 6, 'detect-magic', 'all');
  add('warlock', 2, 'detect-magic', X);
  add('wizard', 17, 'find-familiar', X);
  add('bard', 13, 'speak-with-animals', X);
  add('sorcerer', 5, 'water-walk');
  // Not prepared. (Every druid has Speak with Animals, so that is no such case.)
  for (const [cls, level, spell, left] of [['cleric', 5, 'detect-magic'], ['druid', 3, 'locate-animals-or-plants', X], ['bard', 5, 'silence'],
    ['sorcerer', 7, 'water-walk'], ['cleric', 9, 'commune', X], ['warlock', 1, 'comprehend-languages'], ['paladin', 6, 'gentle-repose']]) add(cls, level, spell, left, false);
  // No Ritual at all.
  for (const [cls, level, spell, left, prepared] of [['wizard', 5, 'fireball'], ['cleric', 1, 'cure-wounds', X], ['sorcerer', 6, 'fly'], ['bard', 4, 'hold-person', X],
    ['cleric', 3, 'bless'], ['druid', 5, 'plant-growth', 'all', false]]) add(cls, level, spell, left, prepared);
  return out;
}

function ritualRows() {
  const cases = ritualCases();
  built['rituals.jsonl'] = cases;
  files['rituals.jsonl'] = cases.map((c, n) => ({ id: num('R', n), ...c,
    ...answered(nothing('can', 'ok', 'slots_spent', 'level', 'minutes', 'event', 'words'), () => {
      const spell = spellOf(c.spell);
      const common = BREAK === 'ritual';
      const fresh = heroOf(one(c.hero.class, c.hero.level), c.prepared || common ? [c.spell] : []);
      const hero = c.slots_left === 'none' ? spentAll(fresh) : fresh;
      const can = casting.canRitual(deriveOf(hero), spell);
      const done = castAgreed(hero, spell, common ? {} : { ritual: true });
      if (!done.ok) return { can, ok: false, ...nothing('slots_spent', 'level', 'minutes', 'event', 'words') };
      const line = casting.castEvent(done.hero, spell, done);
      return { can, ok: done.ok, slots_spent: slotsLeft(hero) - slotsLeft(done.hero), level: done.level, minutes: done.minutes, event: line.payload,
        words: eventsJs.describe(line.type, line.payload) };
    }) }));
}

/* ------------------------------------------------------------------ */
/* targets.jsonl                                                       */
/* ------------------------------------------------------------------ */

const COUNTED = ['animal-friendship', 'banishment', 'blindness-deafness', 'charm-monster', 'charm-person', 'command', 'enhance-ability', 'fly',
  'freedom-of-movement', 'gaseous-form', 'heroism', 'hideous-laughter', 'hold-monster', 'hold-person', 'invisibility', 'jump', 'longstrider',
  'spider-climb', 'bane', 'bless', 'chain-lightning'];
const UNCOUNTED = ['cure-wounds', 'fireball', 'magic-missile', 'scorching-ray', 'burning-hands', 'shatter', 'lightning-bolt', 'cone-of-cold', 'blight',
  'disintegrate', 'thunderwave', 'inflict-wounds'];

function targetCases() {
  const at = (spell, ...levels) => levels.map((slot) => ({ spell, slot_level: slot }));
  const own = (id) => spellOf(id).level;
  return [
    ...COUNTED.flatMap((id) => at(id, own(id), own(id) + 1)),
    ...COUNTED.flatMap((id, i) => (i % 2 ? [] : at(id, Math.min(9, own(id) + 2 + (i % 5))))),
    ...at('bane', 9), ...at('fly', 9),
    ...UNCOUNTED.flatMap((id, i) => at(id, own(id), ...(i % 2 ? [] : [own(id) + 1 + (i % 3)]))),
  ];
}

function targetRows() {
  const cases = targetCases();
  built['targets.jsonl'] = cases;
  files['targets.jsonl'] = cases.map((c, n) => ({ id: num('T', n), ...c, ...answered(nothing('count', 'words', 'event_targets'), () => {
    const spell = spellOf(c.spell);
    const slot = BREAK === 'targets' ? spell.level : c.slot_level;
    const hero = heroOf(one(whoCasts(spell), 20), [c.spell]);
    const count = casting.targetsAt(spell, slot);
    const plan = spellcast.planSpell(spell, numbers.mechanics[c.spell], deriveOf(hero), { slotLevel: slot });
    return { count, words: casting.castWords(plan, count),
      event_targets: castWhole(hero, spell, { slot: { level: slot, pact: false } }).payload.targets ?? null };
  }) }));
}

/* ------------------------------------------------------------------ */
/* materials.jsonl                                                     */
/* ------------------------------------------------------------------ */

const COSTLY = ['arcane-lock', 'arcane-sword', 'augury', 'awaken', 'bless', 'chromatic-orb', 'circle-of-death', 'clairvoyance', 'contingency',
  'continual-flame', 'create-undead', 'divination', 'find-familiar', 'find-the-path', 'forbiddance', 'forcecage', 'gate', 'glyph-of-warding',
  'greater-restoration', 'guards-and-wards', 'hallow', 'heroes-feast', 'holy-aura', 'identify', 'illusory-script', 'imprisonment', 'instant-summons',
  'magic-circle', 'magic-jar', 'magic-mouth', 'magnificent-mansion', 'nondetection', 'planar-binding', 'plane-shift', 'programmed-illusion',
  'project-image', 'protection-from-evil-and-good', 'raise-dead', 'reincarnate', 'resurrection', 'revivify', 'scrying', 'sequester', 'shapechange',
  'simulacrum', 'stoneskin', 'summon-dragon', 'symbol', 'teleportation-circle', 'true-resurrection', 'true-seeing'];

/** An entry of a pack, worth so much in gold, in copper ({ cp }), or as far as its name says. */
const thing = (id, name, kind, qty, worth) => ({ id, name, kind, qty, ...(typeof worth === 'number' ? { valueGp: worth } : worth ? { costCp: worth.cp } : {}) });
const ROPE = thing('rope', 'Rope', 'gear', 1, { cp: 100 });
const RATIONS = thing('rations', 'Rations', 'gear', 5, { cp: 50 });
const POUCH = thing('pouch', 'Component Pouch', 'gear', 1, { cp: 2500 });

function materialCases() {
  const out = [];
  const add = (spell, pack, asks, { has = false, ritual = false, free = false, sold = null } = {}) => out.push({ asks,
    row: { spell, pack: copy(pack), has, ritual, free, sold } });
  // Nothing that fits: an empty pack, one of other things, and the pouch, which never stands in for a price.
  COSTLY.forEach((id, i) => add(id, [[], [ROPE], [POUCH, RATIONS]][i % 3], ['nothing']));

  const G = 'gem';
  // There, and used up.
  const uses = (spell, pack, asks = [], more) => add(spell, pack, ['used up', ...asks], more);
  const MANY = 'more than one';
  const LEFT = 'some left';
  uses('arcane-lock', [ROPE, thing('gold', 'Gold Dust', 'gear', 1, 25)]);
  uses('awaken', [thing('agate', 'Agate', G, 1, 1000)]);
  uses('continual-flame', [thing('ruby', 'Ruby Dust', 'gear', 5, 10), ROPE], [MANY]);
  uses('divination', [thing('inc', 'Sticks of Incense', 'gear', 10, 5)], [MANY, LEFT]);
  uses('find-familiar', [thing('inc', 'Incense', 'gear', 3, { cp: 700 })], [MANY, LEFT]);
  uses('forcecage', [thing('ruby', 'Powdered Ruby', G, 2, 1500)], [LEFT]);
  uses('glyph-of-warding', [RATIONS, thing('dd', 'Diamond Dust', G, 3, 75)], [MANY]);
  uses('greater-restoration', [thing('dd', 'Powdered Diamond', G, 4, 40)], [MANY, LEFT]);
  uses('hallow', [thing('inc', 'Rare Incense', 'gear', 1, 1200)]);
  uses('heroes-feast', [thing('bowl', 'Gem-encrusted Bowl', 'treasure', 1, 1000), ROPE]);
  uses('illusory-script', [thing('ink', 'Ink', 'gear', 1, { cp: 1000 })]);
  uses('magic-circle', [thing('sil', 'Silver Dust', 'gear', 12, 10)], [MANY, LEFT]);
  uses('magic-mouth', [thing('jade', 'Jade Dust', G, 1, 15)]);
  uses('nondetection', [thing('dd', 'Diamond Dust', G, 30, 1)], [MANY, LEFT]);
  uses('planar-binding', [thing('emerald', 'Emerald', G, 1, 1000)]);
  uses('planar-binding', [thing('jewel', 'Cut Jewel', 'treasure', 1, 1500)]);
  uses('protection-from-evil-and-good', [thing('hw', 'Holy Water', 'gear', 1, { cp: 2500 })]);
  uses('raise-dead', [thing('d', 'Diamond', G, 3, 500)], [LEFT]);
  uses('reincarnate', [thing('oil', 'Rare Oils', 'gear', 2, 500)], [MANY]);
  uses('resurrection', [ROPE, thing('d', 'Diamonds', G, 1, 1000), RATIONS]);
  uses('revivify', [thing('d', 'Diamond', G, 1, 300)]);
  uses('sequester', [thing('gem', 'Sapphire Dust', G, 1, 5000)]);
  uses('simulacrum', [thing('ruby', 'Ruby dust', G, 16, 100)], [MANY, LEFT]);
  uses('stoneskin', [thing('dd', 'Diamond Dust', G, 1, 100)]);
  uses('symbol', [thing('dd', 'Powdered diamond', G, 1, 1250)]);
  uses('teleportation-circle', [thing('ink', 'Rare Inks', 'gear', 5, 10)], [MANY]);
  uses('true-resurrection', [thing('d', 'Diamond', G, 5, 5000)], [MANY]);
  uses('true-seeing', [thing('mush', 'Mushroom Powder', 'gear', 1, 30)]);
  // There, and only shown.
  for (const [id, pack] of [['identify', [thing('p', 'Pearl', G, 1, 100)]], ['chromatic-orb', [thing('d', 'Diamond', G, 2, 50)]],
    ['scrying', [thing('m', 'Silver Mirror', 'gear', 1, 1000)]], ['plane-shift', [thing('f', 'Tuning Fork', 'gear', 1, 250)]],
    ['clairvoyance', [thing('g', 'Glass Eye', 'gear', 1, 120)]], ['bless', [thing('h', 'Holy Symbol', 'gear', 1, { cp: 500 })]],
    ['magic-jar', [thing('r', 'Ruby', G, 1, 500)]], ['forbiddance', [thing('ruby', 'Ruby Dust', G, 4, 250)]]]) add(id, pack, ['shown']);
  // It fits, and is worth too little.
  for (const [id, pack] of [['revivify', [thing('d', 'Diamond', G, 1, 299)]], ['raise-dead', [thing('d', 'Diamond', G, 4, 300)]],
    ['identify', [thing('p', 'Pearl', G, 1, { cp: 9999 })]], ['find-familiar', [thing('inc', 'Incense', 'gear', 9, 1)]],
    ['planar-binding', [thing('g', 'Garnet', G, 1, 100)]], ['stoneskin', [thing('dd', 'Diamond Dust', G, 3, 33)]],
    ['glyph-of-warding', [thing('a', 'Diamond Dust', G, 1, 150), thing('b', 'Powdered Diamond', G, 1, 150)]]]) add(id, pack, ['too little']);
  // Two that will do.
  uses('revivify', [thing('big', 'Diamond', G, 1, 5000), thing('small', 'Diamond', G, 1, 300)], ['two good ones']);
  uses('resurrection', [thing('a', 'Blue Diamond', G, 1, 1200), thing('b', 'Diamond', G, 1, 1000), thing('c', 'Diamond', G, 1, 900)], ['two good ones']);
  uses('stoneskin', [thing('a', 'Diamond Dust', G, 1, 200), thing('b', 'Diamond Dust', G, 20, 10)], ['two good ones', MANY, LEFT]);
  uses('arcane-lock', [thing('a', 'Gold Dust', 'gear', 1, 100), thing('b', 'Gold Dust', 'gear', 1, 50)], ['two good ones']);
  uses('raise-dead', [thing('a', 'Diamond', G, 1, 500), thing('b', 'Diamond', G, 1, 500)]);
  // Nobody knows its worth.
  uses('revivify', [thing('d', 'Diamond', G, 2)], ['unknown worth']);
  uses('divination', [thing('inc', 'Incense', 'gear', 4)], ['unknown worth']);
  uses('raise-dead', [thing('d', 'Diamond', G, 1), thing('e', 'Diamond', G, 1, 900)], ['unknown worth']);
  add('identify', [thing('p', 'Pearl', G, 1)], ['unknown worth', 'shown']);
  // Dust for a stone, a stone for dust, and the powder that Circle of Death asks for.
  for (const [id, pack] of [['revivify', [thing('dd', 'Diamond Dust', G, 1, 900)]], ['resurrection', [thing('dd', 'Powdered Diamond', G, 2, 2000)]],
    ['planar-binding', [thing('dd', 'Ruby Dust', G, 1, 1500)]]]) add(id, pack, ['dust']);
  add('stoneskin', [thing('d', 'Diamond', G, 1, 500)], ['stone for dust']);
  add('circle-of-death', [thing('p', 'Black Pearl', G, 1, 500)], ['stone for dust']);
  add('circle-of-death', [thing('p', 'Powdered black pearl', 'gear', 1, 500)], ['shown', 'pearl powder']);
  add('circle-of-death', [thing('p', 'Powder of a crushed black pearl', 'gear', 1, 750)], ['shown', 'pearl powder']);
  // The price in the name.
  uses('revivify', [thing('d', 'Diamond worth 300 GP', G, 1)], ['price in a name']);
  uses('awaken', [thing('a', 'Agate (1,000 gp)', G, 1)], ['price in a name']);
  uses('illusory-script', [thing('i', 'Ink, 2.5 GP a phial', 'gear', 6)], ['price in a name', 'part of a coin', MANY, LEFT]);
  uses('revivify', [thing('d', 'Diamond, 450 GP in Vale, 200 GP elsewhere', G, 1)], ['price in a name', 'two prices']);
  add('raise-dead', [thing('d', 'Diamond of 499GP', G, 1)], ['price in a name', 'too little']);
  // "I have it: do not ask again".
  const HAS = { has: true };
  add('identify', [], ['has it', 'has it, shown'], HAS);
  add('scrying', [ROPE], ['has it', 'has it, shown'], HAS);
  add('chromatic-orb', [thing('d', 'Diamond', G, 1, 50)], ['has it', 'shown'], HAS);
  uses('revivify', [thing('d', 'Diamond', G, 1, 300)], ['has it', 'has it, used'], HAS);
  add('raise-dead', [RATIONS], ['has it'], HAS);
  // Sold on another device before the yes.
  uses('revivify', [thing('d', 'Diamond', G, 1, 300), ROPE], ['sold'], { sold: 'd' });
  uses('raise-dead', [thing('a', 'Diamond', G, 1, 500), thing('b', 'Diamond', G, 1, 800)], ['sold', 'another serves'], { sold: 'a' });
  uses('find-familiar', [thing('inc', 'Incense', 'gear', 20, 1), ROPE], ['sold', MANY, LEFT], { sold: 'inc' });
  uses('stoneskin', [ROPE, thing('dd', 'Diamond Dust', G, 1, 100)], ['sold'], { sold: 'rope' });
  // As a Ritual, or free: the material is asked for all the same.
  uses('find-familiar', [thing('inc', 'Incense', 'gear', 1, 10)], ['ritual'], { ritual: true });
  uses('divination', [thing('inc', 'Incense', 'gear', 6, 5)], ['ritual', MANY, LEFT], { ritual: true });
  add('identify', [], ['ritual'], { ritual: true });
  uses('revivify', [thing('d', 'Diamond', G, 1, 400)], ['free'], { free: true });
  uses('greater-restoration', [thing('dd', 'Diamond Dust', G, 2, 50)], ['free', MANY], { free: true });
  add('plane-shift', [POUCH], ['free'], { free: true });
  return out;
}

const saidOf = (got) => {
  const q = asksFor(got, 'material');
  return { question: q?.state ?? null, item: q?.state === 'uses' ? q.item?.id : null };
};

async function materialRows() {
  const cases = materialCases();
  built['materials.jsonl'] = cases;
  try { await materials.loadMaterials(); } catch { /* then nothing is asked, and the rows show it */ }
  files['materials.jsonl'] = cases.map(({ row: c }, n) => ({ id: num('M', n), ...c,
    ...answered(nothing('question', 'item', 'question_again', 'ok', 'pack_after', 'used', 'without'), () => {
      const spell = spellOf(c.spell);
      const empty = BREAK === 'materials';
      const hero = heroOf(one(whoCasts(spell), 20), [c.spell], { inventory: empty ? [] : copy(c.pack), ...(c.has ? { hasMaterials: [c.spell] } : {}) });
      const how = c.ritual ? { ritual: true } : c.free ? { free: true } : {};
      const first = cast(hero, spell, how);
      const agreed = keysOf(first);
      const now = c.sold ? { ...hero, inventory: hero.inventory.filter((e) => e.id !== c.sold) } : hero;
      const second = first.ok ? first : cast(now, spell, how, { agreed });
      const done = second.ok ? second : castAgreed(now, spell, how, { agreed: [...agreed, ...keysOf(second)] });
      const line = casting.castEvent(done.hero, spell, done).payload;
      return { ...saidOf(first), question_again: first.ok ? null : saidOf(second).question, ok: done.ok,
        pack_after: (empty ? c.pack : done.hero.inventory).map(({ id, qty }) => ({ id, qty })), used: line.used ?? [], without: (line.without ?? []).length };
    }) }));
}

/* ------------------------------------------------------------------ */
/* turns.jsonl                                                         */
/* ------------------------------------------------------------------ */

/** The shared fight as a phone has it: who is up, and in which round. */
const on = (up, round = 1, more = {}) => ({ fight: 'fight-a', round, up, started: true, ...more });
const ANN = on('ann');
const spend = (spell, turn = ANN, { say = 'yes', reuse = false, pay = 'slot' } = {}) => ({ do: 'cast', spell, pay, turn, say, reuse });
const NO = { say: 'no' };
const REUSE = { reuse: true };
const UNDO = { do: 'undo' };
const [FREE, RITUAL, CANTRIP, PACT] = ['free', 'ritual', 'cantrip', 'pact'].map((pay) => ({ pay }));

function turnCases() {
  const out = [];
  const add = (cls, level, steps, ...asks) => out.push({ asks, row: { hero: { class: cls, level }, steps: copy(steps) } });
  const W = (steps, ...asks) => add('wizard', 13, steps, ...asks);
  const C = (steps, ...asks) => add('cleric', 9, steps, ...asks);
  const TWO = 'two on a turn';
  const THREE = 'three on a turn';
  // Two slots, and three, on one turn. What kind of action they take does not matter.
  W([spend('fireball'), spend('misty-step')], TWO);
  W([spend('misty-step'), spend('fireball')], TWO);
  C([spend('healing-word'), spend('guiding-bolt')], TWO);
  C([spend('cure-wounds'), spend('cure-wounds')], TWO);
  add('sorcerer', 5, [spend('magic-missile'), spend('shield')], TWO);
  add('bard', 7, [spend('healing-word'), spend('thunderwave')], TWO);
  W([spend('fireball'), spend('shield', ANN, NO)], TWO, 'no');
  C([spend('healing-word'), spend('inflict-wounds', ANN, NO), spend('inflict-wounds', ANN, NO)], TWO, 'no');
  W([spend('magic-missile'), spend('fireball', ANN, NO), spend('fire-bolt', ANN, CANTRIP)], TWO, 'no');
  C([spend('aid'), spend('healing-word', ANN, NO), spend('healing-word', on('ann', 2))], TWO, 'no');
  W([spend('shield'), spend('misty-step'), spend('fireball')], TWO, THREE);
  W([spend('magic-missile'), spend('magic-missile'), spend('magic-missile')], TWO, THREE);
  C([spend('healing-word'), spend('guiding-bolt'), spend('cure-wounds', ANN, NO)], TWO, THREE, 'no');
  add('druid', 11, [spend('healing-word'), spend('thunderwave'), spend('ice-storm'), spend('cure-wounds')], TWO, THREE);
  // A Reaction on somebody else's turn, and a second one there.
  W([spend('fireball'), spend('shield', on('orc'))], 'another turn');
  W([spend('misty-step'), spend('counterspell', on('mage')), spend('shield', on('orc'))], 'another turn');
  C([spend('guiding-bolt'), spend('healing-word', on('kim'))], 'another turn');
  W([spend('lightning-bolt'), spend('shield', on('orc')), spend('counterspell', on('orc'))], 'another turn', TWO);
  add('sorcerer', 9, [spend('shield', on('orc')), spend('fireball')], 'another turn');
  // The next round, and another fight.
  W([spend('fireball'), spend('fireball', on('ann', 2))], 'next round');
  C([spend('cure-wounds'), spend('guiding-bolt', on('ann', 2)), spend('healing-word', on('ann', 2))], 'next round', TWO);
  W([spend('shield', on('orc', 3)), spend('shield', on('orc', 4))], 'next round');
  W([spend('fireball'), spend('fireball', on('ann', 1, { fight: 'fight-b' }))], 'another fight');
  // What spends no slot counts for nothing.
  W([spend('fire-bolt', ANN, CANTRIP), spend('fireball'), spend('fire-bolt', ANN, CANTRIP), spend('misty-step')], 'between', TWO);
  C([spend('guiding-bolt'), spend('sacred-flame', ANN, CANTRIP), spend('healing-word')], 'between', TWO);
  W([spend('fireball'), spend('misty-step', ANN, FREE), spend('shield')], 'between', TWO);
  C([spend('cure-wounds'), spend('healing-word', ANN, FREE), spend('aid', ANN, NO)], 'between', TWO, 'no');
  W([spend('magic-missile'), spend('comprehend-languages', ANN, RITUAL), spend('misty-step')], 'between', TWO);
  C([spend('guiding-bolt'), spend('water-walk', ANN, RITUAL), spend('healing-word')], 'between', TWO);
  C([spend('healing-word', ANN, FREE), spend('guiding-bolt'), spend('sacred-flame', ANN, CANTRIP)]);
  // No turn to speak of.
  W([spend('fireball', null), spend('fireball', null)], 'no turn');
  C([spend('healing-word', null), spend('guiding-bolt', null), spend('cure-wounds', null)], 'no turn');
  W([spend('fireball'), spend('shield', null), spend('misty-step')], 'no turn', TWO);
  W([spend('fireball', on('ann', 1, { started: false })), spend('misty-step', on('ann', 1, { started: false }))], 'not started');
  C([spend('cure-wounds', on('ann', 0, { started: false })), spend('cure-wounds')], 'not started');
  W([spend('fireball', on('ann', 1, { fight: null })), spend('shield', on('ann', 1, { fight: null }))], 'no fight');
  C([spend('aid', on('ann', 1, { fight: null })), spend('guiding-bolt')], 'no fight');
  // "+1 back": that casting was a slip.
  W([spend('fireball'), UNDO, spend('misty-step')], 'undo');
  C([spend('healing-word'), spend('guiding-bolt'), UNDO, spend('cure-wounds')], 'undo', TWO);
  // Pact Magic slots are slots.
  add('warlock', 5, [spend('hellish-rebuke', ANN, PACT), spend('misty-step', ANN, PACT)], 'pact', TWO);
  add('warlock', 11, [spend('hellish-rebuke', on('orc'), PACT), spend('misty-step', ANN, PACT), spend('counterspell', ANN, { ...PACT, ...NO })], 'pact', TWO, 'no');
  add('warlock', 3, [spend('charm-person', ANN, PACT), UNDO, spend('charm-person', ANN, PACT)], 'pact', 'undo');
  // A yes given for the second does not cover the third, and does cover its own question again.
  W([spend('fireball'), spend('misty-step'), spend('shield', ANN, REUSE)], 'reuse', TWO, THREE, 'reuse and asked');
  C([spend('healing-word'), spend('cure-wounds'), spend('guiding-bolt', on('ann', 2)), spend('aid', on('ann', 2), REUSE)], 'reuse', TWO, 'next round', 'reuse and asked');
  W([spend('magic-missile'), spend('shield', ANN, { ...REUSE, ...NO })], 'reuse', TWO, 'no', 'reuse and asked');
  W([spend('fireball'), spend('misty-step'), UNDO, spend('shield'), spend('magic-missile', ANN, REUSE)], 'reuse', 'undo', 'yes again', TWO);
  return out;
}

function turnRows() {
  const cases = turnCases();
  built['turns.jsonl'] = cases;
  const HOW = { slot: { pact: false }, pact: { pact: true }, free: { free: true }, ritual: { ritual: true }, cantrip: {} };
  files['turns.jsonl'] = cases.map(({ row: c }, n) => {
    let hero = heroOf(one(c.hero.class, c.hero.level), [...new Set(c.steps.filter((s) => s.spell).map((s) => s.spell))]);
    let yes = [];
    let last = null;
    return { id: num('U', n), hero: c.hero, ...script(c.steps, (s) => (s.do === 'undo' ? nothing('slots') : nothing('asked', 'ok', 'slots')), (s) => {
      if (s.do === 'undo') {
        hero = given('giveSlotBack', casting.giveSlotBack(hero, last.paid === 'pact' ? null : last.level));
        return { slots: slotsLeft(hero) };
      }
      const spell = spellOf(s.spell);
      const turn = s.turn && BREAK !== 'turn'
        ? given('turnKeyOf', fightJs.turnKeyOf({ fightId: s.turn.fight, started: s.turn.started, round: s.turn.round, turn: 0, combatants: [{ id: s.turn.up }] })) : null;
      let got = cast(hero, spell, HOW[s.pay], { turn, agreed: s.reuse ? yes : [] });
      const asked = asksFor(got, 'slot')?.spells ?? [];
      if (got.reason === 'ask' && s.say === 'yes') {
        const agreed = [...(s.reuse ? yes : []), ...keysOf(got)];
        yes = [...yes, ...keysOf(got)];
        got = cast(hero, spell, HOW[s.pay], { turn, agreed });
      }
      if (got.ok && (got.paid === 'slot' || got.paid === 'pact')) last = got;
      hero = got.hero;
      return { asked, ok: got.ok, slots: slotsLeft(hero) };
    }) };
  });
}

/* ------------------------------------------------------------------ */
/* points.jsonl                                                        */
/* ------------------------------------------------------------------ */

const up = (level, pact = false) => ({ do: 'to points', level, by_pact: pact });
const make = (level) => ({ do: 'to slot', level });
const spends = (level) => ({ do: 'spend', level });
const REST = { do: 'long rest' };

function pointCases() {
  const out = [];
  const add = (sorcerer, points, steps, { spent = {}, pact = 0, and = null } = {}, ...asks) => out.push({ asks,
    row: { classes: [{ class: 'sorcerer', level: sorcerer }, ...(and ? [{ class: and[0], level: and[1] }] : [])],
      points_before: points, slots_spent: spent, pact_spent: pact, steps: copy(steps) } });
  const least = [[1, 2], [2, 3], [3, 5], [4, 7], [5, 9]];
  // Each level made, by the least hero who can; and each level given up.
  for (const [level, s] of least) add(s, s, [make(level)], {}, `made ${level}`);
  for (const [level, s] of least) add(s + 4, 0, [up(level)], {}, `given ${level}`);
  // Made, and gone in the morning, spent or not.
  add(3, 3, [make(1), REST], { spent: { 1: 2 } }, 'made, then a rest');
  add(6, 6, [make(3), spends(3), REST], {}, 'made, then a rest', 'made, then spent');
  add(9, 9, [make(5), REST, make(2)], {}, 'made, then a rest');
  add(10, 10, [make(4), make(4 - 2), REST], { spent: { 4: 3, 2: 1 } }, 'made, then a rest');
  add(5, 5, [make(2), REST, up(2)], {}, 'made, then a rest', 'full');
  add(7, 7, [make(1), make(1), make(1), REST], {}, 'made, then a rest');
  // Made, and spent.
  add(2, 2, [make(1), spends(1), spends(1)], { spent: { 1: 2 } }, 'made, then spent');
  add(5, 5, [make(3), spends(3), spends(3), spends(3)], {}, 'made, then spent');
  add(4, 4, [make(2), spends(2), spends(1)], { spent: { 2: 3 } }, 'made, then spent');
  add(8, 8, [make(4), spends(4), spends(4), up(3)], { spent: { 4: 1 } }, 'made, then spent');
  // There and back.
  add(5, 2, [up(2), make(1), up(1)], {}, 'there and back');
  add(9, 3, [make(2), up(2), up(5), make(4)], {}, 'there and back');
  add(12, 12, [make(5), up(5), make(3), spends(3)], {}, 'there and back', 'made, then spent');
  // More than the pool has room for.
  add(5, 4, [up(3)], {}, 'lost');
  add(3, 2, [up(2)], {}, 'lost');
  add(9, 7, [up(5), up(1)], {}, 'lost', 'full');
  add(7, 5, [up(4), REST], {}, 'lost');
  add(20, 17, [up(9)], {}, 'lost');
  // Refused.
  add(1, null, [up(1)], {}, 'no points, to points');
  add(1, null, [make(1)], {}, 'no points, to slot');
  add(1, null, [up(1), make(1), spends(1), REST], {}, 'no points, to points', 'no points, to slot');
  add(1, null, [make(9), up(9)], { spent: { 1: 1 } }, 'no points, to points', 'no points, to slot');
  add(3, 0, [up(2)], { spent: { 2: 2 } }, 'no slot');
  add(5, 1, [up(4), up(3)], {}, 'no slot');
  add(4, 2, [up(1), make(1)], { spent: { 1: 4 } }, 'no slot');
  add(6, 0, [up(1), up(1), up(1)], { spent: { 1: 3 } }, 'no slot');
  add(4, 4, [up(1)], {}, 'full');
  add(6, 6, [up(3), make(1), up(1)], {}, 'full');
  add(2, 2, [make(2), make(1)], {}, 'level');
  add(4, 4, [make(3)], {}, 'level');
  add(8, 8, [make(5), make(6)], {}, 'level');
  add(20, 20, [make(9), make(5)], {}, 'level');
  add(5, 1, [make(1)], {}, 'too few');
  add(9, 6, [make(5), make(4), make(1)], {}, 'too few');
  add(7, 4, [make(3), make(2), make(2)], {}, 'too few');
  // With a second class. Only the sorcerer's own levels count.
  add(3, 3, [make(3), make(2)], { and: ['fighter', 5] }, 'second class', 'level');
  add(3, 1, [up(2)], { and: ['wizard', 4] }, 'second class');
  add(5, 5, [make(3), REST], { and: ['wizard', 5] }, 'second class', 'made, then a rest');
  add(2, 0, [up(4), up(1)], { and: ['wizard', 7] }, 'second class', 'lost');
  add(1, null, [up(1), make(1)], { and: ['fighter', 3] }, 'second class', 'no points, to points', 'no points, to slot');
  add(9, 9, [make(5), spends(5)], { and: ['fighter', 2] }, 'second class', 'made, then spent');
  // Pact Magic slots, given up and not mixed with the others.
  add(5, 1, [up(2, true), up(2, true), up(2, true)], { and: ['warlock', 3] }, 'second class', 'pact', 'no slot');
  add(6, 0, [up(1, true), up(1)], { and: ['warlock', 1] }, 'second class', 'pact');
  add(4, 0, [up(1, true), up(3, true), REST], { and: ['warlock', 5], pact: 1 }, 'second class', 'pact', 'no slot');
  add(3, 3, [up(1, true), make(1), up(1, true)], { and: ['warlock', 2] }, 'second class', 'pact', 'full');
  return out;
}

function pointRows() {
  const cases = pointCases();
  built['points.jsonl'] = cases;
  const missile = spellOf('magic-missile');
  files['points.jsonl'] = cases.map(({ row: c }, n) => {
    let hero = heroOf(c.classes, [missile.id], { slotState: copy(c.slots_spent), pactUsed: c.pact_spent,
      resourceState: c.points_before === null ? {} : { 'Sorcery Points': c.points_before } });
    return { id: num('P', n), ...c, ...script(c.steps, () => nothing('ok', 'reason', 'points', 'slots', 'pact', 'event'), (s) => {
      const d = deriveOf(hero);
      let ok = true;
      let reason = null;
      let event = null;
      if (s.do === 'long rest') hero = { ...hero, ...engine.longRest(hero, d).patch };
      if (s.do === 'spend') {
        const done = castAgreed(hero, missile, { slot: { level: s.level, pact: false } });
        ({ ok, hero } = done);
      }
      if ((s.do === 'to points' || s.do === 'to slot') && BREAK !== 'points') {
        const did = s.do === 'to points' ? sorcery.pointsFromSlot(hero, d, s.level, { pact: s.by_pact }) : sorcery.slotFromPoints(hero, d, s.level);
        ({ ok, reason, hero } = did);
        if (ok) {
          const { from, level, points } = sorcery.fontEvent(hero, did).payload;
          event = { from, level, points };
        }
      }
      const after = deriveOf(hero);
      return { ok, reason, points: after.resources.find((r) => r.name === 'Sorcery Points')?.current ?? null, slots: slotsOf(after), pact: pactOf(after), event };
    }) };
  });
}

/* ------------------------------------------------------------------ */
/* asks.jsonl                                                          */
/* ------------------------------------------------------------------ */

function askCases() {
  const out = [];
  const add = (cls, level, score, spell, slot, dice, ...asks) => out.push({ asks, row: { hero: { class: cls, level, score }, spell, slot_level: slot, dice } });
  // The spells with damage: at their own level, high and low, and from a bigger slot.
  for (const [spell, cls, level, score, more, second = [cls, level]] of [
    ['burning-hands', 'wizard', 3, 16, 2], ['thunderwave', 'bard', 5, 17, 3], ['inflict-wounds', 'cleric', 7, 18, 4],
    ['dissonant-whispers', 'bard', 9, 19, 5], ['shatter', 'sorcerer', 6, 15, 3], ['mind-spike', 'wizard', 8, 20, 4, ['warlock', 7]],
    ['fireball', 'wizard', 9, 18, 5, ['sorcerer', 13]], ['lightning-bolt', 'sorcerer', 11, 20, 6], ['blight', 'druid', 13, 16, 7, ['warlock', 9]],
    ['ice-storm', 'druid', 11, 19, 6, ['wizard', 17]], ['cone-of-cold', 'wizard', 17, 20, 9], ['flame-strike', 'cleric', 15, 18, 8],
    ['disintegrate', 'sorcerer', 17, 14, 9, ['wizard', 15]], ['ice-knife', 'druid', 4, 13, 2]]) {
    const own = spellOf(spell).level;
    add(cls, level, score, spell, own, 'high', 'high');
    add(cls, level, score, spell, own, 'low', 'low');
    add(second[0], second[1], score, spell, second[0] === 'warlock' ? Math.min(5, Math.ceil(second[1] / 2)) : Math.min(more, Math.ceil(second[1] / 2)), 'high', 'bigger');
  }
  add('wizard', 5, 11, 'fireball', 3, 'high');
  add('wizard', 13, 16, 'ice-knife', 7, 'low');
  // The cantrips grow with the hero.
  for (const [cls, spell, levels] of [['cleric', 'sacred-flame', [4, 5, 11, 17]], ['bard', 'vicious-mockery', [1, 10, 16]], ['sorcerer', 'acid-splash', [2, 12, 20]]]) {
    levels.forEach((level, i) => add(cls, level, 16 + i, spell, 0, i % 2 ? 'low' : 'high', 'cantrip'));
  }
  // A save and no damage.
  for (const [cls, level, score, spell, slot] of [['wizard', 3, 16, 'hold-person', 2], ['bard', 11, 18, 'hold-monster', 6], ['cleric', 1, 15, 'command', 1],
    ['sorcerer', 5, 17, 'fear', 3], ['warlock', 5, 18, 'hypnotic-pattern', 3], ['bard', 3, 16, 'suggestion', 2], ['druid', 5, 14, 'charm-person', 3],
    ['wizard', 1, 17, 'hideous-laughter', 1], ['sorcerer', 7, 19, 'slow', 3], ['druid', 9, 18, 'polymorph', 4], ['bard', 13, 20, 'confusion', 4],
    ['cleric', 6, 16, 'bane', 3], ['paladin', 13, 16, 'banishment', 4], ['bard', 5, 12, 'calm-emotions', 2], ['cleric', 9, 20, 'blindness-deafness', 5],
    ['wizard', 4, 18, 'levitate', 2], ['warlock', 3, 16, 'ray-of-enfeeblement', 2], ['sorcerer', 3, 15, 'web', 2], ['druid', 1, 17, 'faerie-fire', 1],
    ['wizard', 7, 19, 'resilient-sphere', 4], ['ranger', 2, 14, 'entangle', 1], ['ranger', 5, 16, 'gust-of-wind', 2]]) add(cls, level, score, spell, slot, 'high', 'no damage');
  // Nothing for the DM to ask.
  for (const [cls, level, spell, slot] of [['wizard', 1, 'magic-missile', 1], ['cleric', 3, 'cure-wounds', 2], ['paladin', 5, 'bless', 1], ['sorcerer', 1, 'fire-bolt', 0],
    ['wizard', 5, 'haste', 3], ['sorcerer', 2, 'shield', 1], ['warlock', 3, 'misty-step', 2], ['bard', 7, 'invisibility', 4], ['cleric', 9, 'aid', 5],
    ['wizard', 11, 'scorching-ray', 6], ['wizard', 3, 'mage-armor', 1], ['cleric', 2, 'sanctuary', 1]]) add(cls, level, 16, spell, slot, 'high', 'nothing to ask');
  return out;
}

/** The Story's `ask` as the files have it: `targets` is null when it is not there. */
const plainAsk = (ask) => (ask ? { spellId: ask.spellId, save: ask.save, dc: ask.dc, half: ask.half, damage: ask.damage, targets: ask.targets ?? null } : null);

/** The line of a hero of one class who casts it from this slot. */
function lineOf({ hero, spell: id, slot_level: slot, dice }) {
  return castWhole(heroOf(one(hero.class, hero.level), [id], { score: hero.score }), spellOf(id),
    slot ? { slot: { level: slot, pact: hero.class === 'warlock' } } : {}, dice);
}

function askRows() {
  const cases = askCases();
  built['asks.jsonl'] = cases;
  files['asks.jsonl'] = cases.map(({ row: c }, n) => ({ id: num('A', n), ...c, ...answered({ ask: null }, () => {
    const line = lineOf(c);
    return { ask: BREAK === 'ask' ? null : plainAsk(line.payload.ask) };
  }) }));
}

/* ------------------------------------------------------------------ */
/* settled.jsonl                                                       */
/* ------------------------------------------------------------------ */

const by = (cls, level, score, spell, slot, dice = 'high') => ({ hero: { class: cls, level, score }, spell, slot_level: slot, dice });
const FIREBALL = by('wizard', 5, 18, 'fireball', 3);                  // 48, DC 15
const SPARKS = by('wizard', 5, 18, 'fireball', 3, 'low');             // 8
const BOLT = by('sorcerer', 9, 18, 'lightning-bolt', 3);
const HOLD = by('wizard', 5, 18, 'hold-person', 2);
const SHATTER = by('bard', 5, 16, 'shatter', 2);
const BLIGHT = by('druid', 7, 16, 'blight', 4);
const STORM = by('druid', 7, 18, 'ice-storm', 4);
const PILLAR = by('cleric', 9, 18, 'flame-strike', 5);
const CONE = by('wizard', 9, 18, 'cone-of-cold', 5);
const DUST = by('wizard', 11, 20, 'disintegrate', 6, 'low');
const FLAME = by('cleric', 1, 16, 'sacred-flame', 0);
const STONE = by('wizard', 11, 18, 'flesh-to-stone', 6);
const SLEEP = by('wizard', 3, 16, 'sleep', 1);
const SNARE = by('ranger', 5, 16, 'ensnaring-strike', 1);

/** A foe out of the book, or one the DM typed in (null). Ticked, unless the case says so. */
const foe = (monster, { hp = null, max = null, is = [], ticked = true, said = null, aura = false } = {}) => {
  const most = max ?? (monster ? beast(monster).hp : 30);
  return { monster, conditions: is, hp: hp ?? most, hp_max: Math.max(most, hp ?? 0), ticked, said, in_aura: aura };
};
const OUT = { ticked: false };

function settledCases() {
  const out = [];
  const add = (from, foes, asks, { fight = 'this', started: begun = true, answered: done = false } = {}) => {
    out.push({ asks, from,
      row: { started: begun, same_fight: fight === 'this', record_fight: fight, answered: done,
        foes: foes.map((f, i) => ({ row: `foe-${i + 1}`, name: `${f.monster ? beast(f.monster).name : 'Stranger'} ${i + 1}`, ...f })) } });
  };
  // Two or more at once, common foes.
  add(FIREBALL, [foe('goblin-warrior'), foe('ogre'), foe('bandit-captain')], ['many']);
  add(FIREBALL, [foe('wolf'), foe('wolf'), foe('cultist'), foe('knight')], ['many']);
  add(BOLT, [foe('ogre'), foe('giant-spider')], ['many']);
  add(STORM, [foe('bandit-captain'), foe('griffon')], ['many', 'two kinds']);
  add(PILLAR, [foe('priest'), foe('cultist-fanatic'), foe('guard')], ['many', 'two kinds']);
  add(CONE, [foe('mage'), foe('guard-captain')], ['many']);
  add(HOLD, [foe('bandit'), foe('knight')], ['many', 'no damage']);
  add(by('cleric', 5, 18, 'command', 2), [foe('goblin-boss'), foe('ogre')], ['many', 'no damage']);
  add(SHATTER, [foe('bugbear-stalker'), foe('bugbear-warrior'), foe('goblin-minion')], ['many']);
  add(by('wizard', 1, 16, 'burning-hands', 1), [foe('goblin-minion'), foe('goblin-minion')], ['many']);
  add(DUST, [foe('ogre'), foe('roc')], ['many']);
  add(by('sorcerer', 7, 18, 'slow', 3), [foe('cloud-giant'), foe('mage'), foe('priest')], ['many', 'no damage']);
  add(SPARKS, [foe('commoner'), foe('commoner'), foe('mage')], ['many']);
  add(by('bard', 9, 20, 'banishment', 4), [foe('griffon')], ['no damage']);
  // Magic Resistance.
  add(HOLD, [foe('satyr')], ['Magic Resistance', 'no damage']);
  add(BOLT, [foe('dryad')], ['Magic Resistance']);
  add(BLIGHT, [foe('bearded-devil')], ['Magic Resistance']);
  add(FLAME, [foe('pseudodragon')], ['Magic Resistance']);
  add(DUST, [foe('archmage')], ['Magic Resistance']);
  add(SPARKS, [foe('satyr'), foe('dryad')], ['Magic Resistance', 'many']);
  add(CONE, [foe('night-hag')], ['Magic Resistance']);
  // Held fast: the save fails with no die.
  add(FIREBALL, [foe('guard-captain', { is: ['Paralyzed'] })], ['fails by a condition']);
  add(BOLT, [foe('ogre', { is: ['Stunned', 'Prone'] })], ['fails by a condition']);
  add(by('druid', 3, 16, 'entangle', 1), [foe('bandit', { is: ['Unconscious'] })], ['fails by a condition', 'no damage']);
  add(STORM, [foe('wolf', { is: ['Unconscious'] })], ['fails by a condition', 'two kinds']);
  add(PILLAR, [foe('cultist-fanatic', { is: ['Paralyzed'] })], ['fails by a condition', 'two kinds']);
  add(by('wizard', 3, 16, 'web', 2), [foe('knight', { is: ['Petrified'] })], ['fails by a condition', 'no damage']);
  add(HOLD, [foe('ogre', { is: ['Stunned'] })], ['no damage']);          // not a save that Stunned fails
  // Restrained, alone and with Magic Resistance.
  add(FIREBALL, [foe('knight', { is: ['Restrained'] })], ['Restrained']);
  add(BOLT, [foe('mage', { is: ['Restrained'] })], ['Restrained']);
  add(SPARKS, [foe('ogre', { is: ['Restrained', 'Prone'] })], ['Restrained']);
  add(DUST, [foe('griffon', { is: ['Restrained'] })], ['Restrained']);
  add(STORM, [foe('cloud-giant', { is: ['Restrained'] })], ['Restrained', 'two kinds']);
  add(CONE, [foe('bugbear-stalker', { is: ['Restrained'] })], ['no save of it bent']);
  add(FIREBALL, [foe('satyr', { is: ['Restrained'] })], ['both']);
  add(BOLT, [foe('dryad', { is: ['Restrained'] })], ['both']);
  add(SPARKS, [foe('pseudodragon', { is: ['Restrained'] })], ['both']);
  // Immune, resistant, vulnerable.
  add(FIREBALL, [foe('azer-sentinel')], ['immune']);
  add(FIREBALL, [foe('fire-elemental')], ['immune']);
  add(BOLT, [foe('behir')], ['immune']);
  add(BLIGHT, [foe('mummy')], ['immune']);
  add(by('druid', 4, 18, 'ice-knife', 1), [foe('ice-mephit')], ['immune']);
  add(FIREBALL, [foe('water-elemental')], ['resistant']);
  add(BOLT, [foe('air-elemental')], ['resistant']);
  add(BLIGHT, [foe('wight')], ['resistant']);
  add(CONE, [foe('shadow')], ['resistant']);
  add(STORM, [foe('fire-elemental')], ['resistant', 'two kinds']);
  add(FIREBALL, [foe('awakened-shrub')], ['vulnerable']);
  add(SPARKS, [foe('treant')], ['vulnerable']);
  add(CONE, [foe('salamander')], ['vulnerable']);
  add(SHATTER, [foe('earth-elemental')], ['vulnerable']);
  add(STORM, [foe('minotaur-skeleton')], ['vulnerable', 'two kinds']);
  // A foe the DM typed in, and the DM's own word on one from the book.
  add(FIREBALL, [foe(null, { said: 'saved' })], ['no monster']);
  add(FIREBALL, [foe(null, { said: 'failed', hp: 60 })], ['no monster']);
  add(HOLD, [foe(null, { said: 'failed' })], ['no monster', 'no damage']);
  add(STORM, [foe(null, { said: 'saved', hp: 12 })], ['no monster', 'two kinds']);
  add(BOLT, [foe(null, { said: 'saved', is: ['Paralyzed'] })], ['no monster']);
  add(FIREBALL, [foe('mage', { said: 'saved' })], ['said']);
  add(CONE, [foe('griffon', { said: 'failed' })], ['said']);
  add(BOLT, [foe('knight', { said: 'saved', is: ['Paralyzed'] })], ['said']);
  add(HOLD, [foe('goblin-boss', { said: 'failed' }), foe('ogre')], ['said', 'many', 'no damage']);
  // Some the DM leaves out.
  add(FIREBALL, [foe('ogre'), foe('wolf', OUT)], ['not ticked']);
  add(BOLT, [foe('giant-spider', OUT), foe('bandit-captain'), foe(null, OUT)], ['not ticked']);
  add(HOLD, [foe('knight', { ...OUT, is: ['Prone'] }), foe('mage')], ['not ticked', 'no damage']);
  // Nobody is asked: the fight has not begun, the cast is another fight's or none's, or the DM has seen to it.
  for (const from of [FIREBALL, HOLD]) {
    add(from, [foe('ogre')], ['not started'], { started: false });
    add(from, [foe('knight'), foe('wolf')], ['other fight'], { fight: 'other' });
    add(from, [foe('mage')], ['no fight'], { fight: 'none' });
    add(from, [foe('bandit-captain')], ['answered'], { answered: true });
  }
  // What the spells say of a kind of creature.
  add(SHATTER, [foe('animated-armor')], ['Shatter, a Construct']);
  add(SHATTER, [foe('iron-golem')], ['Shatter, a Construct', 'and Magic Resistance']);
  add(BLIGHT, [foe('awakened-tree')], ['Blight, a Plant']);
  add(BLIGHT, [foe('shambling-mound'), foe('ogre')], ['Blight, a Plant']);
  add(SHATTER, [foe(null, { said: 'failed' })], ['kind not known']);
  add(BLIGHT, [foe(null, { ...OUT }), foe('ogre')], ['kind not known']);
  // Petrified.
  add(FIREBALL, [foe('ogre', { is: ['Petrified'] })], ['Petrified']);
  add(CONE, [foe(null, { is: ['Petrified'], said: 'saved', hp: 80 })], ['Petrified']);
  // Evasion.
  add(FIREBALL, [foe('assassin', { said: 'saved' })], ['Evasion', 'Evasion, saved']);
  add(BOLT, [foe('assassin', { said: 'failed' })], ['Evasion', 'Evasion, failed']);
  add(FIREBALL, [foe('assassin')], ['Evasion']);
  add(FIREBALL, [foe('assassin', { is: ['Stunned'] })], ['Evasion kept away']);
  // Hit points regained.
  add(FIREBALL, [foe('iron-golem', { hp: 100 })], ['regains', 'regains, under its most']);
  add(BOLT, [foe('flesh-golem', { hp: 40 })], ['regains', 'regains, under its most']);
  add(BOLT, [foe('shambling-mound', { hp: 108 })], ['regains', 'regains, to its most']);
  // Undead Fortitude.
  add(FIREBALL, [foe('zombie')], ['stays', 'stays, falls']);
  add(by('wizard', 1, 16, 'acid-splash', 0), [foe('zombie', { hp: 4, said: 'failed' })], ['stays', 'stays, holds']);
  add(by('wizard', 1, 16, 'burning-hands', 1, 'low'), [foe('ogre-zombie', { hp: 3, said: 'failed' })], ['stays', 'stays, holds']);
  add(BOLT, [foe('ogre-zombie', { hp: 20, said: 'failed' }), foe('zombie', { hp: 5, said: 'saved' })], ['stays']);
  add(FLAME, [foe('zombie', { hp: 4, said: 'failed' })], ['radiant']);
  add(PILLAR, [foe('zombie', { said: 'failed' })], ['radiant', 'two kinds']);
  // At 0, and not over.
  add(FIREBALL, [foe('vampire', { hp: 10 })], ['outlasts it', 'a vampire', 'Legendary Resistance']);
  add(FIREBALL, [foe('troll', { hp: 20 })], ['outlasts it', 'a troll']);
  add(CONE, [foe('troll-limb'), foe('troll')], ['outlasts it', 'a troll']);
  // Left to the DM.
  add(HOLD, [foe('aboleth')], ['Legendary Resistance', 'no damage']);
  add(BLIGHT, [foe('mummy-lord')], ['Legendary Resistance']);
  // Three spells whose words settle the save.
  add(STONE, [foe('clay-golem')], ['Flesh to Stone, a Construct', 'and Magic Resistance, turned to stone']);
  add(STONE, [foe('animated-armor')], ['Flesh to Stone, a Construct']);
  add(STONE, [foe('ogre'), foe('mage')], ['Flesh to Stone, none']);
  add(SLEEP, [foe('zombie')], ['Sleep, never tires']);
  add(SLEEP, [foe('gorgon'), foe('ghoul')], ['Sleep, never tires', 'Sleep, with no ;']);
  add(SLEEP, [foe('ogre')], ['Sleep, tires']);
  add(SNARE, [foe('ogre')], ['Ensnaring Strike, Large']);
  add(SNARE, [foe('roc')], ['Ensnaring Strike, Large']);
  add(SNARE, [foe('goblin-warrior')], ['Ensnaring Strike, small']);
  add(STONE, [foe(null, { said: 'failed' })], ['three spells, kind not known']);
  add(SLEEP, [foe(null, OUT), foe('goblin-boss')], ['three spells, kind not known']);
  add(SNARE, [foe(null, { said: 'saved' })], ['three spells, kind not known']);
  add(SLEEP, [foe('skeleton', { said: 'failed' })], ['passes, and the DM says failed']);
  add(STONE, [foe('stone-golem', { said: 'failed' })], ['passes, and the DM says failed']);
  // A captain, and those beside it.
  const CAPTAIN = 'hobgoblin-captain';
  add(HOLD, [foe(CAPTAIN)], ['able captain']);
  add(FIREBALL, [foe(CAPTAIN)], ['able captain']);
  add(HOLD, [foe(CAPTAIN, { is: ['Incapacitated'] })], ['captain not able', 'Incapacitated']);
  add(CONE, [foe(CAPTAIN, { is: ['Stunned'] }), foe('ogre', { aura: true })], ['captain not able', 'another of the five', 'beside one that is not able']);
  add(HOLD, [foe(CAPTAIN, OUT), foe('goblin-warrior', { aura: true })], ['in the aura', 'captain not ticked']);
  add(FIREBALL, [foe(CAPTAIN), foe(null, { aura: true, said: 'failed', hp: 70 })], ['able captain', 'in the aura', 'in the aura, no monster']);
  add(HOLD, [foe(CAPTAIN), foe('ogre')], ['able captain', 'out of the aura']);
  add(FIREBALL, [foe(CAPTAIN, OUT), foe('aboleth'), foe('mage')], ['out of the aura', 'aura named last']);
  add(BOLT, [foe('zombie', { said: 'failed' }), foe(CAPTAIN, OUT)], ['out of the aura']);
  add(FIREBALL, [foe(CAPTAIN, { is: ['Restrained'] })], ['trait and Restrained']);
  add(FIREBALL, [foe(CAPTAIN, OUT), foe('satyr', { aura: true, is: ['Restrained'] })], ['trait and Restrained', 'two for and one against']);
  // A berserker, at half its hit points and over it.
  add(HOLD, [foe('berserker', { hp: 33 })], ['Bloodied', 'Bloodied, the most']);
  add(FIREBALL, [foe('berserker', { hp: 12 })], ['Bloodied']);
  add(HOLD, [foe('berserker', { hp: 34 })], ['not Bloodied', 'not Bloodied, the least']);
  add(CONE, [foe('berserker')], ['not Bloodied']);
  add(BOLT, [foe('berserker', { hp: 20, is: ['Restrained'] })], ['trait and Restrained']);
  return out;
}

/** d20 faces from a fixed sequence, begun where the case's own words say, so that a new case moves no other's dice. */
function dealt(words) {
  let at = SEED;
  for (const c of words) at = Math.imul(at ^ c.codePointAt(0), 16777619) >>> 0;
  const next = () => { at = (Math.imul(at ^ (at >>> 15), 2246822519) + 1013904223) >>> 0; return (at ^ (at >>> 13)) >>> 0; };
  return { die: (sides) => 1 + (next() % sides) };
}

/** What the card says of a kind nobody told the app, as one word. The names of traits are as they are. */
const oneWord = (words, f) => (f.monster ? words : /\b(Construct|Plant|Exhaustion|Large)\b/.exec(words)?.[1] ?? words);

/** Where the sequence begins. With this one the lines show what the contract asks of the dice, such as a zombie that stays up. */
const SEED = 2;

function settledRows() {
  const cases = settledCases();
  built['settled.jsonl'] = cases;
  const none = nothing('mod', 'mode', 'fails', 'passes', 'faces', 'total', 'saved', 'landed', 'healed', 'stays', 'hp_after', 'leaves');
  files['settled.jsonl'] = cases.map(({ row: { foes, ...c }, from }, n) => {
    const asked = answered({ ask: null }, () => ({ ask: lineOf(from).payload.ask }));
    const head = { id: num('S', n), ask: plainAsk(asked.ask), ...c };
    return { ...head, ...answered({ foes: foes.map((f) => ({ ...f, ...none })), ...nothing('open', 'open_after', 'events') }, () => {
      if (asked.app_error) throw new Error(asked.app_error);
      const line = { ...lineOf(from), id: 'ev-g3', ts: '2026-01-01T00:00:00Z', ...(c.record_fight === 'none' ? {} : { fightId: c.record_fight === 'this' ? 'fight-g3' : 'fight-old' }) };
      const statOf = (row) => row.stat;
      // Rows as the DM's fight has them (addMonsters() and addCustom() in runner.js).
      const rows = foes.map((f) => {
        const m = f.monster && beast(f.monster);
        return { id: f.row, name: f.name, side: 'enemy', kind: m ? 'monster' : 'custom', hp: f.hp, hpMax: f.hp_max, temp: 0, conditions: [...f.conditions],
          stat: m || null, ...Object.fromEntries(['resistances', 'immunities', 'vulnerabilities'].map((k) => [k, given('parseDefences', fightJs.parseDefences(m?.[k]))])) };
      });
      const fight = { id: 'current', fightId: 'fight-g3', started: c.started, round: 1, turn: 0, combatants: rows, asked: c.answered ? [line.id] : [], call: null };
      const [open] = fightJs.openAsks([line], fight);
      if (!open) return { open: false, open_after: null, events: null, foes: foes.map((f) => ({ ...f, ...none })) };
      const call = fightJs.newCall(fightJs.callFrom(open, { targets: foes.filter((f) => f.ticked).map((f) => f.row), inAura: foes.filter((f) => f.in_aura).map((f) => f.row) }));
      for (const f of foes) {
        if (f.ticked && (f.said || BREAK === 'ask')) fightJs.decideCall(call, f.row, BREAK === 'ask' || f.said === 'saved');
      }
      const around = { rows, statOf };
      const edgeOf = (row) => fightJs.foeEdge(row, call, around);
      const modOf = (row) => fightJs.saveMod(row.stat, call.ability);
      const edges = rows.map(edgeOf);
      const leaves = rows.map((row, i) => fightJs.leftToDm(row, call, around).map((words) => oneWord(words, foes[i])));
      const rng = dealt(JSON.stringify([from, c, foes]));
      fightJs.rollCall(call, rows, modOf, rng, edgeOf);
      const done = fightJs.settleCall(call, rows, { statOf, rng });
      const landed = fightJs.landCall({ ...fight, call }, done);
      return { open: true, open_after: fightJs.openAsks([line], landed.fight).length > 0,
        events: landed.events.map((e) => ({ type: e.type, target: e.payload.target, amount: e.payload.amount ?? null })),
        foes: foes.map((f, i) => {
          const edge = edges[i];
          const took = done.find((x) => x.id === f.row);
          const said = call.answers[f.row];
          if (f.ticked && !(took && said)) throw new Error(`${f.name} has no answer`);
          return { ...f, mod: modOf(rows[i]), mode: edge.advantage ? 'advantage' : edge.disadvantage ? 'disadvantage' : 'normal',
            fails: Boolean(edge.fails), passes: Boolean(edge.passes),
            faces: f.ticked ? said.faces ?? [] : [], total: f.ticked ? said.total ?? null : null, saved: f.ticked ? said.pass : null,
            landed: f.ticked ? took.amount : null, healed: f.ticked ? took.healed : null,
            stays: took?.stays ? { dc: took.stays.dc, face: took.stays.face, total: took.stays.total, saved: took.stays.saved } : null,
            hp_after: landed.fight.combatants[i].hp, leaves: leaves[i] };
        }) };
    }) };
  });
}

/* ------------------------------------------------------------------ */
/* server.jsonl                                                        */
/* ------------------------------------------------------------------ */

const SECRET = ['xp', 'resistances', 'immunities', 'vulnerabilities', 'conSave'];
const HIDDEN = ['dc', 'pass', 'parts', 'from', 'inAura', 'damage', 'type', 'half'];

function serverCases() {
  const out = [];
  const add = (about, who, given, ...asks) => out.push({ asks, row: { about, who, given } });
  for (const [who, exists, change] of [['player', true, 'a foe\'s hit points'], ['player', true, 'which casts are settled'], ['player', true, 'the open call'],
    ['player', false, 'a new fight'], ['dm', true, 'a foe\'s hit points'], ['dm', false, 'a new fight'], ['solo', true, 'the turn']]) add('write', who, { exists, change });
  const read = (who, show, asked, foes, call = null) => add('read', who, { show_hp: show, asked, foes, call: call && { show_dc: call[0], heroes: call[1], foes: call[2] } });
  read('player', false, ['ev-1'], 2);
  read('player', true, ['ev-1', 'ev-2'], 3);
  read('player', true, [], 1);
  read('player', false, ['ev-1', 'ev-2', 'ev-3'], 4);
  read('dm', false, ['ev-1'], 2);
  read('solo', true, ['ev-2'], 1);
  read('player', false, ['ev-1'], 2, [false, 1, 1]);
  read('player', true, [], 3, [false, 2, 2]);
  read('player', false, ['ev-9'], 2, [true, 1, 2]);
  read('player', true, ['ev-1'], 4, [true, 2, 3]);
  read('dm', false, ['ev-1'], 2, [false, 1, 2]);
  read('solo', true, [], 3, [true, 2, 1]);
  for (const [who, hero, ask, spell, ...asks] of [['player', 'ann', true, 'Fireball'], ['player', 'ann', false, 'Shield'], ['player', 'free', true, 'Hold Person'],
    ['player', 'free', false, 'Bless'], ['player', 'bo', true, 'Fireball', 'refused'], ['player', 'bo', true, 'Hold Person', 'refused'],
    ['player', 'bo', true, 'Command', 'refused'], ['dm', 'bo', true, 'Fireball'], ['solo', 'bo', true, 'Fireball']]) add('cast', who, { hero, ask, spell }, ...asks);
  for (const [who, hero, total] of [['player', 'ann', 14], ['player', 'ann', 1], ['player', 'bo', 17], ['player', 'free', 20], ['dm', 'bo', 9], ['solo', 'ann', 30]]) {
    add('answer', who, { hero, total });
  }
  // Asks as text: a number written 15.0 would be 15 as soon as this file had read it.
  const clean = (text, ...asks) => { JSON.parse(text); add('clean', 'player', { ask: raw(text) }, ...asks); };
  const N = 'nothing kept';
  const ask = (more, dc = '15') => `{"spellId": "fireball", "save": "dex", "dc": ${dc}, "half": true${more ? `, ${more}` : ''}}`;
  const hurts = (...parts) => `"damage": [${parts.join(', ')}]`;
  const fire = (amount) => `{"amount": ${amount}, "type": "fire"}`;
  clean(ask(hurts(fire(28))));
  clean(ask(hurts(fire(28)), 1), 'dc 1');
  clean(ask(hurts(fire(28)), 40), 'dc 40');
  clean(ask(hurts(fire(28)), 0), 'dc 0', N);
  clean(ask(hurts(fire(28)), 41), 'dc 41', N);
  for (const dc of ['12.5', '"15"', 'true', 'null', '-3', '[15]']) clean(ask('', dc), N);
  clean(ask('', '15.0'), N, 'a point');
  clean('{"spellId": "fireball", "dc": 15, "half": true, "damage": []}', N);
  clean('{"spellId": "fireball", "save": "luck", "dc": 15}', N);
  clean('{"spellId": "fireball", "save": "DEX", "dc": 15}', N);
  clean('{"spellId": "fireball", "save": 3, "dc": 15}', N);
  for (const text of ['"a save, please"', '[{"save": "dex", "dc": 15}]', 'null']) clean(text, N);
  clean(ask(hurts(fire(0))), 'amount 0');
  clean(ask(hurts(fire(999))), 'amount 999');
  clean(ask(hurts(fire(1000))), 'amount 1000');
  clean(ask(hurts(fire('12.0'), '{"amount": 5, "type": "cold"}')), 'a point');
  clean(ask(hurts('{"amount": 7}')), 'no type');
  clean(ask(hurts('{"amount": 7, "type": null}', '{"amount": 7, "type": "love"}', '{"amount": "7", "type": "fire"}')));
  clean(ask(hurts('{"amount": 9, "type": "Fire"}', '{"amount": true, "type": "fire"}', '17')));
  clean(ask(hurts(fire(1), fire(2), fire(3), fire(4))));
  clean(ask(hurts('"boom"', fire(2), '{"amount": 3, "type": "acid", "secret": "x"}', fire(4))));
  clean(ask('"damage": {"amount": 28, "type": "fire"}'));
  for (const [n, name] of [['1', 'targets 1'], ['20', 'targets 20'], ['0', 'targets 0'], ['21', 'targets 21'], ['2.0', 'a point'], ['"3"', 'text']]) {
    clean(ask(`"targets": ${n}`), name);
  }
  clean('{"save": "wis", "dc": 13, "half": "yes", "spellId": "hold-person", "damage": []}');
  clean('{"save": "wis", "dc": 13, "half": 1, "spellId": "Hold Person"}');
  clean(`{"save": "str", "dc": 10, "half": false, "spellId": "${'a'.repeat(60)}"}`);
  clean(`{"save": "str", "dc": 10, "half": false, "spellId": "${'a'.repeat(61)}"}`);
  clean('{"save": "con", "dc": 18, "spellId": "", "damage": [], "note": "win", "from": "me", "inAura": ["c1"]}');
  clean('{"save": "cha", "dc": 11, "spellId": 7}');
  return out;
}

/** JSON as it was written, kept out of this language's hands until the line is on disk. */
const RAW = '\u0001raw:';
const raw = (text) => `${RAW}${Buffer.from(text).toString('base64')}\u0001`;
const textOf = (kept) => Buffer.from(kept.slice(RAW.length, -1), 'base64').toString();
const unraw = (line) => line.replace(/"\\u0001raw:([A-Za-z0-9+/=]*)\\u0001"/g, (_, b) => Buffer.from(b, 'base64').toString());

/** The DM's record of a fight for a `read`. A call in it is one a cast of two kinds of damage opened, and everybody has answered. */
function fightFor({ show_hp: show, asked, foes, call }) {
  const row = (id, kind, i) => ({ id, kind, name: `${kind} ${i + 1}`, side: kind === 'pc' ? 'ally' : 'enemy', hp: 20, hpMax: 30, temp: 0, ac: 12, conditions: [],
    ...(kind === 'pc' ? { characterId: ['ann', 'bo', 'cy'][i] } : { xp: 50, resistances: ['cold'], immunities: ['fire'], vulnerabilities: [], conSave: 2 }) });
  const heroes = Array.from({ length: Math.max(2, call?.heroes || 0) }, (_, i) => row(`h${i + 1}`, 'pc', i));
  const enemies = Array.from({ length: foes }, (_, i) => row(`m${i + 1}`, 'monster', i));
  const fight = { id: 'current', fightId: 'fight-g3', started: true, round: 2, turn: 0, edit: 4, by: 'dm', showMonsterHp: show, asked, combatants: [...heroes, ...enemies], call: null };
  if (!call) return fight;
  const line = { ...lineOf(STORM), id: 'ev-g3', fightId: 'fight-g3' };
  const [open] = fightJs.openAsks([line], fight);
  const targets = [...heroes.slice(0, call.heroes), ...enemies.slice(0, call.foes)].map((c) => c.id);
  const opened = { ...fightJs.newCall(fightJs.callFrom(open, { targets, inAura: ['m1'] })), showDc: call.show_dc };
  targets.forEach((id, i) => fightJs.answerCall(opened, id, { total: 9 + i * 3, nat: 8 + i, by: id.startsWith('h') ? 'player' : 'app' }));
  return { ...fight, call: opened };
}

/** Is there a field of this name anywhere in it? */
const holds = (x, name) => Boolean(x) && typeof x === 'object' && (Object.hasOwn(x, name) || Object.values(x).some((v) => holds(v, name)));

/** Which fields a fight still has, as it was sent. */
function seenOf(sent, given) {
  const foes = sent.combatants.filter((c) => c.kind !== 'pc');
  const { call } = sent;
  const names = call ? [...new Set([...(call.targets || []), ...Object.keys(call.answers || {})])] : [];
  return { asked: holds(sent, 'asked'), secret: SECRET.filter((k) => foes.some((c) => Object.hasOwn(c, k))),
    call: given.call && { hidden: HIDDEN.filter((k) => (k === 'pass' ? Object.values(call.answers || {}).some((a) => 'pass' in a) : Object.hasOwn(call, k))),
      heroes: names.filter((id) => id.startsWith('h')).length, foes: names.filter((id) => id.startsWith('m')).length } };
}

function serverRows() {
  const cases = serverCases();
  built['server.jsonl'] = cases;
  const questions = cases.map(({ row: { about, who, given } }) => {
    const as = BREAK === 'ask' && who === 'player' ? 'dm' : who;
    const event = (type, payload) => ({ type, characterId: given.hero, payload });
    return answered({}, () => ({ about, as,
      ...(about === 'write' ? { exists: given.exists } : {}),
      ...(about === 'read' ? { fight: fightFor(given) } : {}),
      ...(about === 'cast' ? { event: event('spell_cast', { spell: given.spell, level: 3,
        ...(given.ask ? { ask: { spellId: 'fireball', save: 'dex', dc: 15, half: true, damage: [{ amount: 28, type: 'fire' }] } } : {}) }) } : {}),
      ...(about === 'answer' ? { event: event('save_rolled', { call: 's-g3', total: given.total, nat: null, by: 'hand', ability: 'dex' }) } : {}),
      ...(about === 'clean' ? { ask: given.ask } : {}) }));
  });
  const py = spawnSync('python3', ['-B', path.join(ROOT, 'tools', 'g3_collect.py')],
    { input: JSON.stringify(questions.map((q) => (q.ask ? { ...q, ask: textOf(q.ask) } : q))), encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  if (py.status !== 0) fail(`tools/g3_collect.py: ${(py.stderr || py.error?.message || '').trim().slice(-300)}`);
  const got = JSON.parse(py.stdout);
  files['server.jsonl'] = cases.map(({ row }, n) => ({ id: num('V', n), ...row, ...answered({ answer: null }, () => {
    if (questions[n].app_error) throw new Error(questions[n].app_error);
    if (got[n].error) throw new Error(got[n].error);
    if (row.about === 'read') return { answer: seenOf(got[n].answer, row.given) };
    if (row.about === 'clean') return { answer: BREAK === 'ask' ? row.given.ask : raw(got[n].answer) };
    return { answer: got[n].answer };
  }) }));
}

/* ------------------------------------------------------------------ */
/* the run                                                             */
/* ------------------------------------------------------------------ */

const inputs = (c) => c.row || c;
/** The least of what the cases of each file must be built to ask: [how many, what]. */
const PROMISED = {
  'concentration.jsonl': { all: 36, asks: {} },
  'rituals.jsonl': { all: 40, asks: {} },
  'targets.jsonl': { all: 63, asks: {} },
  'materials.jsonl': { all: 90, asks: { nothing: 51, 'used up': 25, 'more than one': 6, 'some left': 4, shown: 6, 'too little': 5, 'two good ones': 4,
    'unknown worth': 3, dust: 3, 'has it': 3, 'has it, shown': 1, 'has it, used': 1, sold: 3, 'another serves': 1, ritual: 2, free: 2,
    'price in a name': 2, 'part of a coin': 1, 'pearl powder': 1 } },
  'turns.jsonl': { all: 28, asks: { 'two on a turn': 10, no: 4, 'three on a turn': 4, 'another turn': 4, 'next round': 3, between: 6, 'no turn': 3,
    'not started': 2, 'no fight': 2, undo: 2, pact: 2, reuse: 3, 'reuse and asked': 2, 'yes again': 1 } },
  'points.jsonl': { all: 40, asks: { ...Object.fromEntries([1, 2, 3, 4, 5].flatMap((n) => [[`made ${n}`, 1], [`given ${n}`, 1]])), 'no points, to points': 2,
    'no points, to slot': 2, 'no slot': 3, full: 3, level: 3, 'too few': 3, lost: 4, 'second class': 6, pact: 3, 'made, then a rest': 5, 'made, then spent': 4 } },
  'asks.jsonl': { all: 82, asks: { high: 14, low: 14, bigger: 14, cantrip: 6, 'no damage': 22, 'nothing to ask': 12 } },
  'settled.jsonl': { all: 60, asks: { many: 12, 'Magic Resistance': 6, 'fails by a condition': 5, Restrained: 4, both: 2, immune: 4, resistant: 4, vulnerable: 3,
    'two kinds': 4, 'no damage': 4, 'no monster': 5, said: 3, 'not ticked': 3, 'not started': 2, 'other fight': 2, 'no fight': 2, answered: 2,
    'Shatter, a Construct': 2, 'and Magic Resistance': 1, 'Blight, a Plant': 2, Petrified: 2, Evasion: 3, 'Evasion, saved': 1, 'Evasion, failed': 1,
    'Evasion kept away': 1, regains: 3, 'regains, to its most': 1, 'regains, under its most': 1, stays: 3, 'stays, holds': 1, 'stays, falls': 1, radiant: 1,
    'outlasts it': 2, 'a vampire': 1, 'a troll': 1, 'Legendary Resistance': 3, 'kind not known': 1, 'Flesh to Stone, a Construct': 2,
    'and Magic Resistance, turned to stone': 1, 'Flesh to Stone, none': 1, 'Sleep, never tires': 2, 'Sleep, with no ;': 1, 'Sleep, tires': 1,
    'Ensnaring Strike, Large': 2, 'Ensnaring Strike, small': 1, 'three spells, kind not known': 2, 'passes, and the DM says failed': 1, 'able captain': 2,
    'captain not able': 2, Incapacitated: 1, 'another of the five': 1, 'in the aura': 2, 'in the aura, no monster': 1, 'beside one that is not able': 1,
    'out of the aura': 2, 'captain not ticked': 1, 'aura named last': 1, Bloodied: 2, 'Bloodied, the most': 1, 'not Bloodied': 2, 'not Bloodied, the least': 1,
    'trait and Restrained': 1, 'two for and one against': 1 } },
  'server.jsonl': { all: 62, asks: { refused: 3, 'nothing kept': 10, 'a point': 1, 'no type': 1, ...Object.fromEntries(['dc 1', 'dc 40', 'dc 0', 'dc 41', 'amount 0',
    'amount 999', 'amount 1000', 'targets 1', 'targets 20', 'targets 0', 'targets 21'].map((n) => [n, 1])) } },
};

/**
 * The numbers the contract says a run holds, counted over the CASES. Not one of these reads an answer: an app that
 * asks for nothing still has every row written, for the grader to judge.
 */
function shortOf() {
  const out = [];
  const least = (file, n, what, test) => {
    const have = built[file].filter((c) => test(inputs(c), c)).length;
    if (have < n) out.push(`${file}: ${have} cases ${what}, and the contract says ${n}`);
  };
  for (const [file, { all, asks }] of Object.entries(PROMISED)) {
    const cases = built[file];
    least(file, all, 'in all', () => true);
    if (new Set(cases.map((c) => JSON.stringify([inputs(c), c.from]))).size !== cases.length) out.push(`${file}: two cases are one unit`);
    if (files[file].length !== cases.length) out.push(`${file}: ${cases.length} cases and ${files[file].length} rows`);
    for (const [what, n] of Object.entries(asks)) least(file, n, `built for "${what}"`, (_, c) => c.asks.includes(what));
  }
  // What a case shows by itself, with no word of its own needed.
  const C = 'concentration.jsonl';
  const focus = (c) => spellOf(c.spell).concentration;
  const long = (c) => /^\d+ (minute|hour)/.test(spellOf(c.spell).castingTime);
  least(C, 12, 'of a spell that needs Concentration while one is held', (c) => c.held && focus(c));
  least(C, 2, 'of the spell that is held', (c) => spellOf(c.spell).name === c.held);
  least(C, 4, 'of a Ritual that needs none itself', (c) => c.held && c.ritual && !focus(c));
  least(C, 4, 'of a long casting that needs none itself', (c) => c.held && !c.ritual && !focus(c) && long(c));
  least(C, 8, 'of a spell that needs none', (c) => c.held && !c.ritual && !focus(c) && !long(c));
  least(C, 4, 'with nothing held', (c) => !c.held);
  least(C, 4, 'changed meanwhile', (c) => c.changed);
  least(C, 2, 'changed to another spell', (c) => c.changed?.held);
  least(C, 1, 'changed to none', (c) => c.changed && !c.changed.held);
  least(C, 1, 'of Plant Growth with a spell held', (c) => c.held && c.spell === 'plant-growth');
  const R = 'rituals.jsonl';
  const tagged = spells.filter((s) => s.ritual).map((s) => s.id);
  if (tagged.length !== 29) out.push(`${R}: the book has ${tagged.length} Rituals, and the contract says 29`);
  for (const id of tagged) least(R, 1, `of ${id}, prepared`, (c) => c.spell === id && c.prepared);
  least(R, 14, 'with no slot left', (c) => c.slots_left === 'none');
  least(R, 6, 'not prepared', (c) => !c.prepared && tagged.includes(c.spell));
  least(R, 5, 'of a spell that is no Ritual', (c) => !tagged.includes(c.spell));
  const T = 'targets.jsonl';
  const over = (c) => c.slot_level - spellOf(c.spell).level;
  for (const id of COUNTED) for (const n of [0, 1]) least(T, 1, `of ${id}, ${n} up`, (c) => c.spell === id && over(c) === n);
  least(T, 9, 'two or more levels up', (c) => COUNTED.includes(c.spell) && over(c) >= 2);
  for (const id of UNCOUNTED) least(T, 1, `of ${id}`, (c) => c.spell === id);
  for (const id of COSTLY) least('materials.jsonl', 1, `of ${id} with nothing that fits`, (c, { asks }) => c.spell === id && asks.includes('nothing') && !c.has);
  for (const id of [...new Set(built['asks.jsonl'].filter((c) => c.asks.includes('cantrip')).map((c) => c.row.spell))]) {
    least('asks.jsonl', 2, `of ${id}`, (c) => c.spell === id);
  }
  const V = 'server.jsonl';
  const told = (about, who) => (c) => c.about === about && (!who || c.who === who) && !c.given.call;
  least(V, 6, 'of a write', told('write'));
  least(V, 4, 'of a player\'s write', told('write', 'player'));
  least(V, 6, 'of a read', told('read'));
  least(V, 4, 'of a player\'s read', told('read', 'player'));
  for (const show of [true, false]) least(V, 2, 'of a player\'s read of a call', (c) => c.given.call?.show_dc === show && c.who === 'player');
  for (const who of ['dm', 'solo']) least(V, 1, `of a call read by ${who}`, (c) => c.given.call && c.who === who);
  least(V, 8, 'of a cast', told('cast'));
  least(V, 26, 'of a clean', told('clean'));
  for (const [who, hero, n] of [['player', 'ann', 2], ['player', 'bo', 1], ['player', 'free', 1]]) {
    least(V, n, `of an answer by the ${who} for ${hero}`, (c) => c.about === 'answer' && c.who === who && c.given.hero === hero);
  }
  for (const who of ['dm', 'solo']) least(V, 1, `of an answer by ${who}`, told('answer', who));
  return out;
}

async function main() {
  concentrationRows();
  ritualRows();
  targetRows();
  await materialRows();
  turnRows();
  pointRows();
  askRows();
  settledRows();
  serverRows();

  const short = shortOf();
  if (short.length) fail(`the cases do not hold what the contract says:\n  ${short.join('\n  ')}`);
  const rows = {};
  for (const name of Object.keys(PROMISED)) {
    rows[name] = files[name].length;
    await writeFile(path.join(RUN, name), `${files[name].map((l) => unraw(JSON.stringify(l))).join('\n')}\n`);
  }
  await writeFile(path.join(RUN, 'manifest.json'), `${JSON.stringify({
    contract: 'G3', version: version.trim(), break: BREAK, rows, started, finished: new Date().toISOString(),
  }, null, 2)}\n`);
  const faults = Object.values(files).flat().filter((r) => r.app_error).length;
  console.log(`g3_collect: ${Object.entries(rows).map(([n, k]) => `${n} ${k}`).join(', ')}${BREAK ? ` (broken on purpose: ${BREAK})` : ''}`
    + `${faults ? `. ${faults} with an error of the app` : ''}`);
  return 0;
}

process.exit(await main());
