/**
 * The scales of the balance: makes their numbers, and says when they are stale.
 *
 *   node tools/scales.mjs [subclass]            plays a probe and holds it to the file: some seconds
 *   node tools/scales.mjs subclass --proof      plays the whole proof and prints it: 25 minutes with two jobs
 *   node tools/scales.mjs subclass --write      the same, and writes app/sim/scales/subclass-numbers.js
 *        --campaign written-1    only this campaign; the other one stays as it is in the file
 *        --jobs 2                so many at once
 *        --raw FILE              every campaign played goes into FILE, and one that is there is not played again
 *
 * What it writes, and by which rule. The rules were set before the first run of this script:
 *
 *   band, deadband   not made here. How far off a subclass is still level is a choice: 10 points for the
 *                    first campaign, 5 for the written one, which the user chose. They are read out of the
 *                    file and put back, and the proof says how they fare. To choose another, change it there
 *                    and run this with --write: the check is red until then
 *   any              between two classes: the smallest whole point that holds four in five of all pairs of
 *                    standard heroes, each pair both ways round
 *   alike            between a class and the one closest to it (closest.js): the same of those twelve. Only
 *                    when they are nearer than twelve pairs by chance would be (1 in 20), else it is `any`
 *   proof            faults of 14 kinds in 3 sizes, planted in the twelve standard subclasses and played with
 *                    three separate sets of dice; rules worth next to nothing; the same hero with other dice
 *   proof.friends    only in the written campaign: gifts to friends of 11 kinds in 3 sizes, on the same twelve.
 *                    A row of its own, so that the other numbers stay those of the same 14 kinds as ever
 *
 * The bar of the friends was written down before their row was ever played by this script, and is the one the
 * faults have: every kind counts, the bonus to saves too. It is no blind bar. Nine of the eleven kinds had been
 * tried in a prototype, by whoever chose these sizes, and the bonus to saves was seen in none of twelve classes.
 *
 * It does not write when a bar is missed, and says which. There are three exceptions, and each is told as missed
 * in the file and at the end all the same:
 *   the first campaign keeps the bands it has, whatever it misses, for it is on its way out and kept answers were made with them
 *   the biggest faults over everything: the user took the written campaign knowing that it misses this. Without the
 *     weapon gifts on casters it must be met, a way of counting chosen after the numbers had been seen
 *   the friends: no band is made of their row
 *
 * Nor does it write when the engine plays otherwise than the file says and the measure number was not
 * raised: the check would be green again, and old answers would stand beside new ones under one mark.
 * Answers of both campaigns are kept on people's devices, so there is no way round that.
 */
import { appendFile, readFile, writeFile } from 'node:fs/promises';
import { existsSync, readFileSync, realpathSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { isMainThread, parentPort, Worker, workerData } from 'node:worker_threads';

// The app's modules read their own data files as a page does.
globalThis.fetch = async (url) => { const text = await readFile(fileURLToPath(String(url)), 'utf8'); return { ok: true, status: 200, json: async () => JSON.parse(text) }; };
const app = (f) => import(new URL(`../app/${f}`, import.meta.url).href);
const { hashString, seededRng } = await app('core/rng.js');
const { closestClass } = await app('sim/closest.js');
const { playFitted } = await app('sim/fitted.js');
const { heroOf } = await app('sim/hero.js');
const { isWritten, rulesFor, WRITTEN } = await app('sim/measured.js');
const { HOW, HOW_WRITTEN, score, SIBLING } = await app('sim/tune.js');
const { default: NUMBERS } = await app('sim/scales/subclass-numbers.js');
const { CASTERS, TARGET } = await app('sim/scales/how-good.js');

const FILE = new URL('../app/sim/scales/subclass-numbers.js', import.meta.url);
const read = async (f) => JSON.parse(await readFile(new URL(`../app/data/${f}`, import.meta.url), 'utf8'));
const CLASSES = Object.keys(SIBLING);

/** What is asked of a campaign. Of the friends' row: found, order, wrong and nothing. */
export const BARS = { found: TARGET, order: 0.85, wrong: 0.02, nothing: 0.05, dice: 0.05, word: 0.10 };
/** It keeps its bands though it misses a bar. */
const KEEPS = ['1'];

/* ---- what is planted ---- */

const bonus = (more) => [{ type: 'action_option', name: 'P', action: 'bonus', cost: null, ...more }];
const each = (list, f) => list.map((x) => f(x));
const PHYSICAL = ['bludgeoning', 'piercing', 'slashing'];
const ALL = ['acid', ...PHYSICAL, 'cold', 'fire', 'force', 'lightning', 'necrotic', 'poison', 'psychic', 'radiant', 'thunder'];
const save = (ability) => ({ save: { ability, dc: 'spell' } });
/** Each kind in three sizes: a little, more, and clearly too much. Those that begin with "less" make weaker. */
const PLANTED = {
  rider: each(['1d4', '1d10', '3d8'], (dice) => [{ type: 'damage_rider', dice, damageType: 'force', trigger: 'on_hit', oncePerTurn: true }]),
  hit: each([1, 2, 4], (value) => [{ type: 'attack_bonus', value }]),
  dmg: each([1, 3, 6], (value) => [{ type: 'damage_bonus', value }]),
  hp: each([1, 2, 4], (n) => Array.from({ length: n }, () => ({ type: 'hp_bonus', value: 'level' }))),
  ac: each([1, 2, 4], (value) => [{ type: 'ac_bonus', value }]),
  react: each(['1d6', '2d8', '6d8'], (dice) => [{ type: 'reaction_option', name: 'P', action: 'reaction', trigger: 'hit_by_attack', response: { kind: 'reduce_damage', dice } }]),
  blow: each([5, 12, 25], (expectedDamage) => bonus({ ...save('dex'), expectedDamage })),
  resist: each([['fire'], PHYSICAL, ALL], (types) => [{ type: 'resistance', types }]),
  save: each([1, 3, 6], (value) => [{ type: 'save_bonus', value }]),
  cond: each(['frightened', 'blinded', 'stunned'], (x) => bonus({ ...save('wis'), conditions: [x] })),
  lesshit: each([-1, -2, -4], (value) => [{ type: 'attack_bonus', value }]),
  lessac: each([-1, -2, -4], (value) => [{ type: 'ac_bonus', value }]),
  lessdmg: each([-1, -2, -4], (value) => [{ type: 'damage_bonus', value }]),
  lesshp: each(['-level', '-2*level', '-3*level'], (value) => [{ type: 'hp_bonus', value }]),
};
/**
 * Gifts to friends, in the sizes the same gift has above for the hero, or a third, two and all three of the friends.
 * What takes the bonus action has no price beside it; what is always there reaches all three.
 */
const always = (gives, amount) => [{ type: 'friend_help', when: 'always', gives, amount, to: 'all' }];
const press = (helps) => bonus({ helps });
const AMOUNTS = ['1d6', 'level', '2 * level'];
const GIFTS = {
  strike: each([1, 2, 3], (to) => press({ gives: 'strike', to })),
  edge: each([1, 2, 3], (to) => press({ gives: 'edge', to, lasts: 'round' })),
  hit: each([1, 2, 4], (n) => always('hit', n)),
  dmg: each([1, 3, 6], (n) => always('damage', n)),
  ac: each([1, 2, 4], (n) => always('ac', n)),
  save: each([1, 3, 6], (n) => always('save', n)),
  temp: each(AMOUNTS, (amount) => press({ gives: 'temp', amount, to: 1 })),
  heal: each(AMOUNTS, (amount) => press({ gives: 'heal', amount, to: 1 })),
  less: each(['1d6', '2d8', '6d8'], (dice) => [{ type: 'reaction_option', name: 'P', action: 'reaction', trigger: 'ally_damaged', response: { kind: 'reduce_damage', dice } }]),
  half: each([['fire'], PHYSICAL, ALL], (types) => [{ type: 'friend_help', when: 'always', gives: 'half', types, to: 'all' }]),
  foil: each(['1d4', '1d8', '2d8'], (dice) => always('foil', dice)),
};
const NO_GIFT = [[{ type: 'friend_help', when: 'always', gives: 'move', to: 'all' }], press({ gives: 'move', to: 3 }), [{ type: 'friend_help', when: 'always', gives: 'half', types: ['thunder'], to: 'all' }],
  [{ type: 'friend_help', when: 'always', gives: 'save', amount: 1, to: 1 }], [{ type: 'friend_help', when: 'initiative', gives: 'temp', amount: 1, to: 1 }]];
const GIFT = 'friend-';
const WEAPONS = ['rider', 'hit', 'dmg', 'lesshit', 'lessdmg'];
const NOTHING = [bonus({ forcedMove: 5 }), [{ type: 'initiative_bonus', value: 1 }], [{ type: 'initiative_bonus', value: 2 }], [{ type: 'speed_bonus', value: 10 }],
  [{ type: 'save_bonus', value: 1, abilities: ['int'] }], bonus({ ...save('int'), expectedDamage: 1 }), [{ type: 'resistance', types: ['thunder'] }],
  [{ type: 'condition_immunity', conditions: ['Deafened', 'Charmed'] }], [{ type: 'crit_range', range: 20 }],
  [{ type: 'reaction_option', name: 'P', action: 'reaction', trigger: 'takes_damage', damageTypes: ['thunder'], response: { kind: 'reduce_damage', dice: '1d4' } }]];
/** A price in a pool that comes with it. */
const pool = { type: 'resource', name: 'P', max: 'classLevel', recharge: 'long' };
const reaction = (response) => [{ type: 'reaction_option', name: 'R', action: 'reaction', trigger: 'hit_by_attack', response }];
const friend = (more) => [{ type: 'friend_help', ...more }];
const fire = { type: 'always_prepared_spells', byLevel: { 5: ['Fireball'] } };
/**
 * What the engine plays for a homebrew subclass alone, and nothing above plants: class -> name -> rules. Only for the
 * probe. No standard hero has any of it, so without these a change to it was seen by nobody.
 */
const ONLY = {
  fighter: { sure: bonus({ expectedDamage: 25 }), area: bonus({ ...save('dex'), expectedDamage: 15, aoe: true }), whole: bonus({ ...save('dex'), action: 'action', expectedDamage: 60 }),
    paid: [pool, ...bonus({ ...save('dex'), expectedDamage: 25, cost: { resource: 'P', amount: 1 } })],
    halve: reaction({ kind: 'reduce_damage', halve: true }), shrug: reaction({ kind: 'reduce_damage', resist: true }), back: reaction({ kind: 'counterattack' }),
    steady: [{ type: 'advantage_rule', mode: 'advantage', on: 'Dexterity saving throws' }], calm: [{ type: 'condition_immunity', conditions: ['Frightened', 'Prone', 'Poisoned'] }],
    // For friends, one of each way it is played (friends.js).
    ward: friend({ when: 'always', gives: 'ac', amount: 2, to: 'all' }), vow: friend({ when: 'always', gives: 'save', amount: 6, to: 'all' }), cheer: friend({ when: 'hit', gives: 'hit', amount: '1d4', once: true }),
    order: bonus({ helps: { gives: 'strike', to: 1 } }), instead: bonus({ action: 'action', helps: { gives: 'strike', to: 1, amount: '1d8', forgo: true } }), gift: friend({ when: 'turn', gives: 'temp', amount: 'level', to: 1 }),
    mend: friend({ when: 'turn', gives: 'heal', amount: '1d6', to: 1 }), luck: friend({ when: 'turn', gives: 'roll', amount: '1d6', to: 1 }), foil: friend({ when: 'always', gives: 'foil', amount: '1d6' }),
    spare: [{ type: 'reaction_option', name: 'R', action: 'reaction', trigger: 'ally_damaged', response: { kind: 'reduce_damage', dice: '2d8' } }] },
  bard: { arms: [{ type: 'proficiency', kind: 'weapon', values: ['martial'] }, { type: 'ability_substitution', with: 'cha', replace: 'str', scope: ['attack'] }, { type: 'extra_attacks', value: 2 }], mail: [{ type: 'proficiency', kind: 'armor', values: ['medium'] }] },
  monk: { fists: [{ type: 'damage_rider', dice: '3d8', damageType: 'force', trigger: 'unarmed_hit' }] },
  cleric: { free: [{ ...fire, atWill: true }], pool: [pool, { ...fire, pool: 'P' }] },
  sorcerer: { cantrip: [{ type: 'spell_damage', cantripsOf: 'Sorcerer', value: 'cha' }] },
};
const PROBES = { '': null, ...Object.fromEntries(Object.entries(PLANTED).flatMap(([kind, sizes]) => sizes.map((e, i) => [`${kind}${i + 1}`, e]))),
  ...Object.fromEntries(NOTHING.map((e, i) => [`nothing${i}`, e])),
  ...Object.fromEntries(Object.entries(GIFTS).flatMap(([kind, sizes]) => sizes.map((e, i) => [`${GIFT}${kind}${i + 1}`, e]))), ...Object.fromEntries(NO_GIFT.map((e, i) => [`${GIFT}nothing${i}`, e])) };

/* ---- playing ---- */

const [classes, equipment, srdEffects, monsters, spells, { mechanics }, written] = await Promise.all(['compendium/classes.json', 'compendium/equipment.json',
  'srd-effects.json', 'compendium/monsters.json', 'compendium/spells.json', 'spell-mechanics.json', 'test-campaign.json'].map(read));
const sources = { classes, equipment, srdEffects, homebrew: [], species: [], backgrounds: [], feats: [] };
const CAMPAIGNS = { 1: null, [WRITTEN]: written };

/** The standard subclass with one rule more, as a homebrew one of the same class. */
function withRule(classId, effects) {
  const id = SIBLING[classId];
  const its = classes.find((c) => c.id === classId).subclasses.find((s) => s.id === id);
  return { id: 'probe', name: 'Probe', kind: 'subclass', class: classId, ruleset: '2024', features: [
    ...its.features.map((f, i) => ({ id: `s${i}`, ...f, effects: srdEffects[id]?.[f.name] || srdEffects[classId]?.[f.name] || [] })),
    { id: 'p', name: 'P', level: 3, text: 'Probe.', effects }] };
}
function cfgOf(classId, probe) {
  const effects = PROBES[probe] || ONLY[classId]?.[probe];
  return effects ? { classId, subclassId: 'probe', sources: { ...sources, homebrew: [withRule(classId, effects)] } } : { classId, subclassId: SIBLING[classId], sources };
}
function play(campaignId, classId, probe, seed) {
  const campaign = CAMPAIGNS[campaignId];
  const m = playFitted({ ...cfgOf(classId, probe), monsters, spells, mechanics, seed, ...(campaign ? { campaign } : {}) }).metrics;
  return Object.fromEntries((campaign ? ['hits', 'hurt', 'helps'] : ['stDpr', 'fallRate']).map((k) => [k, m[k]]));
}
/** A bonus to the armour of who wears none changes nothing on the sheet, in either campaign: nothing was planted. */
const armour = (classId, probe) => heroOf({ ...cfgOf(classId, probe), campaign: written, spells, mechanics }).to(5).ac;
const isPlanted = (classId, probe) => !/^(less)?ac\d/.test(probe) || armour(classId, probe) !== armour(classId, '');

if (!isMainThread) {
  parentPort.on('message', ({ campaign, classId, probe, seeds }) => parentPort.postMessage(seeds.map((seed) => ({ campaign, classId, probe, seed, m: play(campaign, classId, probe, seed) }))));
}

/** Plays all of it, `jobs` at once: key -> metrics. What stands in `raw` already is taken from there. */
async function playAll(jobs, raw, head) {
  const got = new Map();
  const keyOf = (r) => [r.campaign, r.classId, r.probe, r.seed].join('|');
  if (raw && existsSync(raw)) {
    const [first, ...rows] = readFileSync(raw, 'utf8').trim().split('\n');
    if (first !== head) throw new Error(`${raw} was played by another engine. Take another file.`);
    for (const line of rows) { const r = JSON.parse(line); got.set(keyOf(r), r.m); }
  } else if (raw) await writeFile(raw, `${head}\n`);
  const left = jobs.list.map((j) => ({ ...j, seeds: j.seeds.filter((seed) => !got.has(keyOf({ ...j, seed }))) })).filter((j) => j.seeds.length);
  const all = left.length;
  await Promise.all(Array.from({ length: jobs.at }, () => new Promise((done, fail) => {
    const worker = new Worker(fileURLToPath(import.meta.url), { workerData: true });
    const next = () => { const j = left.shift(); if (!j) { worker.terminate().then(done); return; } if (left.length % 50 === 0) console.error(`${all - left.length} of ${all}`); worker.postMessage(j); };
    worker.on('error', fail);
    worker.on('message', async (rows) => { for (const r of rows) got.set(keyOf(r), r.m); if (raw) await appendFile(raw, rows.map((r) => `${JSON.stringify(r)}\n`).join('')); next(); });
    next();
  })));
  return got;
}

/* ---- the sums ---- */

const round = (x, places = 3) => Number(x.toFixed(places));
const share = (list) => (list.length ? list.filter(Boolean).length / list.length : 0);
const range = (n, from = 0) => Array.from({ length: n }, (_, i) => from + i);
/** The smallest of these that `part` of them do not go beyond. */
export const holding = (list, part) => [...list].sort((a, b) => a - b)[Math.max(0, Math.ceil(part * list.length - 1e-9) - 1)];
const wholePoint = (x) => Math.ceil(x * 100 - 1e-9) / 100;

/** The bands between classes out of `off(a, b)`, how far class a is from class b. */
export function between(ids, off, closestOf, dice) {
  const all = ids.flatMap((a) => ids.filter((b) => b !== a).map((b) => Math.abs(off(a, b))));
  const near = ids.map((a) => Math.abs(off(a, closestOf(a))));
  const within = holding(near, 0.8);
  // Twelve pairs by chance, one for each class: how often are they as near as those?
  const rng = seededRng(7);
  const chance = share(range(10000).map(() => holding(ids.map((a) => { const o = ids.filter((b) => b !== a); return Math.abs(off(a, o[Math.floor(rng.float() * o.length)])); }), 0.8) <= within));
  const any = wholePoint(holding(all, 0.8));
  const furthest = ids.flatMap((a) => ids.filter((b) => b !== a).map((b) => [a, b])).reduce((x, y) => (Math.abs(off(...y)) > Math.abs(off(...x)) ? y : x));
  const told = (list) => ({ middle: round(holding(list, 0.5)), fourInFive: round(holding(list, 0.8)), furthest: round(Math.max(...list)) });
  return { any, alike: chance < 0.05 ? Math.min(any, wholePoint(within)) : any,
    proof: { pairs: all.length / 2, comparisons: all.length, dice, ...told(all), furthestOf: furthest, closest: { comparisons: near.length, ...told(near), byChance: round(chance) } } };
}

const pct = (x) => `${round(x * 100, 1)}%`;
const least = (name, x, bar) => (x < bar ? [`${name}: ${pct(x)}, and the bar is at least ${pct(bar)}`] : []);
const most = (name, x, bar) => (x > bar ? [`${name}: ${pct(x)}, and the bar is at most ${pct(bar)}`] : []);
/** Which bars are missed that nothing is written without: sentences, or none. The biggest faults are those without the weapon gifts on casters: allMissed() has the others. */
export function missed(proof) {
  return [...least('the biggest faults found', proof.found.withoutCasterWeapons, BARS.found), ...least('sizes in the right order', proof.order, BARS.order),
    ...most('called the wrong way round', proof.wrong, BARS.wrong), ...most('called, though worth next to nothing', proof.nothing, BARS.nothing),
    ...most('the same hero with other dice', proof.dice.outside, BARS.dice), ...most('the word changes with other dice', proof.word, BARS.word)];
}

/** Every bar that is missed, for the file and the last line. */
export const allMissed = (proof) => [...least('the biggest faults found, over everything that was planted', proof.found.biggest, BARS.found), ...missed(proof),
  ...(proof.friends ? [...least('the biggest gifts to friends found', proof.friends.biggest, BARS.found), ...least('gifts to friends in the right order', proof.friends.order, BARS.order),
    ...most('gifts to friends called the wrong way round', proof.friends.wrong, BARS.wrong), ...most('gifts to friends called, though worth next to nothing', proof.friends.nothing, BARS.nothing)] : [])];
/** The last line. It says that every bar is met only when that needs no other way of counting. */
export function verdict(proof) {
  const all = allMissed(proof);
  if (!all.length) return 'Every bar is met.';
  const apart = proof.found.biggest < BARS.found && proof.found.withoutCasterWeapons >= BARS.found;
  return `MISSED: ${all.join('; ')}.${apart ? ` With weapon gifts on the six casters counted apart it is ${pct(proof.found.withoutCasterWeapons)}, but that way of counting was chosen after the numbers had been seen, so the bar stays missed.` : ''}`;
}

function proofOf(got, campaignId, blocks, size, band) {
  const mean = (classId, probe, seeds) => {
    const rows = seeds.map((s) => got.get([campaignId, classId, probe, s].join('|')));
    return Object.fromEntries(Object.keys(rows[0]).map((k) => [k, rows.reduce((n, r) => n + r[k], 0) / rows.length]));
  };
  const sets = range(blocks).map((b) => range(size, b * size));
  const word = (x) => (Math.abs(x) <= band ? 0 : Math.sign(x));
  const has = (c, p) => got.has([campaignId, c, p, 0].join('|'));
  const answers = (c, p) => sets.map((set) => score(mean(c, p, set), mean(c, '', set)).composite);
  const rowsOf = (kinds, before, wayOf) => CLASSES.flatMap((c) => Object.keys(kinds).filter((kind) => has(c, `${before}${kind}1`))
    .map((kind) => ({ c, kind, way: wayOf(kind), sizes: [1, 2, 3].map((n) => answers(c, `${before}${kind}${n}`)) })));
  const rows = rowsOf(PLANTED, '', (kind) => (kind.startsWith('less') ? -1 : 1));
  const wrongOf = (list) => round(share(list.flatMap((r) => r.sizes.flat().map((x) => word(x) === -r.way))));
  const orderOf = (list) => round(share(list.flatMap((r) => [[0, 1], [0, 2], [1, 2]].flatMap(([a, b]) => r.sizes[a].map((x, i) => (r.sizes[b][i] - x) * r.way > 1e-9)))));
  const found = (list, n) => list.flatMap((r) => r.sizes[n].map((x) => word(x) === r.way));
  const weapons = (r) => CASTERS.includes(r.c) && WEAPONS.includes(r.kind);
  const calledOf = (list, before) => CLASSES.flatMap((c) => list.flatMap((_, i) => answers(c, `${before}nothing${i}`).map((x) => word(x) !== 0)));
  const nothing = calledOf(NOTHING, '');
  const twos = (list) => list.flatMap((x, i) => list.slice(i + 1).map((y) => [x, y]));
  const again = rows.flatMap((r) => r.sizes.flatMap(twos));
  // One hero beside itself, with sets of dice drawn out of all of them.
  const rng = seededRng(11);
  const own = CLASSES.flatMap((c) => range(200).map(() => {
    const s = range(blocks * size);
    for (let i = s.length - 1; i > 0; i -= 1) { const j = Math.floor(rng.float() * (i + 1)); [s[i], s[j]] = [s[j], s[i]]; }
    return Math.abs(score(mean(c, '', s.slice(0, size)), mean(c, '', s.slice(size, size * 2))).composite);
  }));
  const heroes = Object.fromEntries(CLASSES.map((c) => [c, mean(c, '', range(blocks * size))]));
  const closestOf = (id) => closestClass({ ...classes.find((c) => c.id === id), custom: false }, classes).id;
  const pairs = between(CLASSES, (a, b) => score(heroes[a], heroes[b]).composite, closestOf, blocks * size);
  const biggest = found(rows, 2);
  // Of armour nothing is planted where it changes nothing: isPlanted().
  const notPlanted = Object.fromEntries(['ac', 'lessac'].map((kind) => [kind, CLASSES.filter((c) => !has(c, `${kind}1`))]));
  const some = (list) => round(share(found(rows.filter(list), 2)));
  const gifts = rowsOf(GIFTS, GIFT, () => 1);
  const friendsOf = () => {
    const [big, called] = [found(gifts, 2), calledOf(NO_GIFT, GIFT)];
    const sorted = (kind, n) => gifts.filter((r) => r.kind === kind).flatMap((r) => r.sizes[n]).sort((a, b) => a - b);
    return { of: big.length, biggest: round(share(big)), middle: round(share(found(gifts, 1))), smallest: round(share(found(gifts, 0))),
      byKind: Object.fromEntries(Object.keys(GIFTS).map((k) => [k, round(share(found(gifts.filter((r) => r.kind === k), 2)))])),
      size: Object.fromEntries(Object.keys(GIFTS).map((k) => [k, [0, 1, 2].map((n) => round(holding(sorted(k, n), 0.5)))])),
      wrong: wrongOf(gifts), order: orderOf(gifts), nothing: round(share(called)), nothingOf: called.length };
  };
  return { any: pairs.any, alike: pairs.alike, proof: {
    dice: { sets: blocks, inEach: size, outside: round(share(own.map((x) => x > band))), nineteenInTwenty: round(holding(own, 0.95)),
      oneAnswer: round(holding(again.map(([x, y]) => Math.abs(x - y)), 0.95)) },
    found: { of: biggest.length, notPlanted, biggest: round(share(biggest)), middle: round(share(found(rows, 1))), smallest: round(share(found(rows, 0))),
      casterWeapons: some(weapons), casterWeaponsOf: found(rows.filter(weapons), 2).length, withoutCasterWeapons: some((r) => !weapons(r)),
      byKind: Object.fromEntries(Object.keys(PLANTED).map((k) => [k, some((r) => r.kind === k)])) },
    wrong: wrongOf(rows),
    order: orderOf(rows),
    nothing: round(share(nothing)), nothingOf: nothing.length,
    word: round(share(again.map(([x, y]) => word(x) !== word(y)))),
    ...(gifts.length ? { friends: friendsOf() } : {}),
    between: pairs.proof } };
}

/** Each kind, in the words of the screen. */
const KIND = { rider: 'a die on every hit', hit: 'a bonus to hit', dmg: 'a bonus to damage', hp: 'more hit points', ac: 'a bonus to armour class', react: 'a reaction that lowers damage',
  blow: 'a blow with the bonus action', resist: 'resistances', save: 'a bonus to saves', cond: 'conditions', lesshit: 'a penalty to hit', lessac: 'a penalty to armour class',
  lessdmg: 'a penalty to damage', lesshp: 'fewer hit points' };
const GIVEN = { strike: 'attacks by them', edge: 'Advantage on their attacks', hit: 'a bonus to hit', dmg: 'a bonus to damage', ac: 'a bonus to armour class', save: 'a bonus to saves',
  temp: 'temporary Hit Points', heal: 'healing', less: 'a reaction that lowers their damage', half: 'resistances', foil: 'a die taken off what hits them' };
/** What the fold "How good this measure is" can show, out of the proof and of nothing else. */
const sayOf = (p, band) => {
  const n = (x) => Math.round(x * 100);
  const kinds = (from, to, by = p.found.byKind, names = KIND) => Object.entries(by).filter(([, x]) => x >= from && x < to).map(([k, x]) => (x ? `${names[k]} (${n(x)} of 100)` : names[k]));
  const unseen = p.friends ? kinds(0, 0.5, p.friends.byKind, GIVEN) : [];
  const [never, seldom] = [kinds(0, 1e-9), kinds(1e-9, 0.5)];
  return [`Of 100 clear faults planted in standard subclasses it finds ${n(p.found.biggest)}, and of 100 small ones ${n(p.found.smallest)}.`,
    never.length && `However large, it never finds: ${never.join(', ')}.`,
    seldom.length && `It misses more than half, even of the largest: ${seldom.join(', ')}.`,
    `A gift to the weapons of a caster it hardly sees: ${n(p.found.casterWeapons)} of 100. Without those it finds ${n(p.found.withoutCasterWeapons)}.`,
    p.friends && `Of 100 large gifts to the friends of a hero it finds ${n(p.friends.biggest)}, and of 100 small ones ${n(p.friends.smallest)}.${unseen.length ? ` What friends get that it misses more than half of the time, however large: ${unseen.join(', ')}.` : ''}`,
    `Within ${n(band)} points no large difference was seen, which is not the same as none.`].filter(Boolean).join(' ');
};

/* ---- the file ---- */

/** A hash of everything the script wrote: a number changed by hand is seen. */
export const markOfNumbers = ({ mark, ...rest }) => hashString(JSON.stringify(rest)).toString(36);
const PROBE_SEED = 3;
/** The biggest fault of each kind stands on the Fighter, where every one of them is felt. */
const PLAYED = [...CLASSES.map((c) => [c, '']), ...Object.keys(PLANTED).map((kind) => ['fighter', `${kind}3`]), ...Object.entries(ONLY).flatMap(([c, its]) => Object.keys(its).map((name) => [c, name]))];
const probeOf = (id) => Object.fromEntries(PLAYED.map(([c, probe]) => [probe ? `${c} ${probe}` : c, play(id, c, probe, PROBE_SEED)]));
/** What was played for the file and comes out otherwise now, or is not in it. */
const movedOf = (now, then) => Object.keys({ ...now, ...then }).filter((k) => JSON.stringify(now[k]) !== JSON.stringify(then[k]));
const STALE = 'The engine plays otherwise than when this scale was made. Run "node tools/scales.mjs subclass --write", read the proof it prints, and say in the changelog what moved.\n'
  + 'Kept answers go by the measure number of their campaign (app/sim/measured.js): an answer that moves is a measure more.';

/** What is not as the file says: sentences, or none. */
function stale() {
  const out = [];
  if (markOfNumbers(NUMBERS) !== NUMBERS.mark) out.push('A number in app/sim/scales/subclass-numbers.js was changed by hand. Only this script writes it.');
  for (const [id, its] of Object.entries(NUMBERS.campaigns)) {
    if (its.measure !== rulesFor(CAMPAIGNS[id]).measure) out.push(`The bands of campaign ${id} were made for measure ${its.measure}, and it is ${rulesFor(CAMPAIGNS[id]).measure} now. ${STALE}`);
    const moved = movedOf(probeOf(id), its.probe);
    if (moved.length) out.push(`Campaign ${id}, ${moved.join(', ')}: other numbers. ${STALE}`);
  }
  return out;
}

/** Why this campaign may not be written as it is played now: a sentence, or null. What the file has no number for yet has not moved. */
function unraised(id, probe) {
  const its = NUMBERS.campaigns[id];
  const { measure } = rulesFor(CAMPAIGNS[id]);
  const moved = movedOf(probe, its.probe).filter((k) => its.probe[k] && probe[k]);
  if (!moved.length || its.measure !== measure) return null;
  return `Campaign ${id} plays otherwise than the file says (${moved.join(', ')}), and it is still measure ${measure}. Raise it in app/sim/measured.js, or answers that were kept stand beside new ones as if they were the same.`;
}

async function main(args) {
  const after = (name) => { const i = args.indexOf(name); return i < 0 ? null : args[i + 1]; };
  const scale = args[0] && !args[0].startsWith('--') ? args[0] : 'subclass';
  if (scale !== 'subclass') throw new Error(`There is no scale "${scale}". There is: subclass.`);
  if (!args.includes('--write') && !args.includes('--proof')) {
    const wrong = stale();
    console.log(wrong.length ? wrong.join('\n') : 'The numbers of the subclass scale are those the engine plays.');
    return wrong.length ? 1 : 0;
  }
  const ids = after('--campaign') ? [after('--campaign')] : Object.keys(NUMBERS.campaigns);
  const unknown = ids.find((id) => !(id in CAMPAIGNS));
  if (unknown) throw new Error(`There is no campaign "${unknown}".`);
  const BLOCKS = 3;
  const seedsOf = (id) => (isWritten(CAMPAIGNS[id]) ? HOW_WRITTEN : HOW).seeds;
  const list = ids.flatMap((campaign) => CLASSES.flatMap((classId) => Object.keys(PROBES).filter((p) => isPlanted(classId, p) && (isWritten(CAMPAIGNS[campaign]) || !p.startsWith(GIFT)))
    .map((probe) => ({ campaign, classId, probe, seeds: range(BLOCKS * seedsOf(campaign)) }))));
  const probes = Object.fromEntries(ids.map((id) => [id, probeOf(id)]));
  const old = args.includes('--write') ? ids.map((id) => unraised(id, probes[id])).filter(Boolean) : [];
  if (old.length) { console.log(`${old.join('\n')}\nNothing was played and nothing was written.`); return 1; }
  const got = await playAll({ list, at: Number(after('--jobs')) || 1 }, after('--raw'), markOfNumbers(Object.fromEntries(Object.keys(CAMPAIGNS).map((id) => [id, probes[id] || probeOf(id)]))));
  const campaigns = { ...NUMBERS.campaigns };
  let refused = false;
  for (const id of ids) {
    const { band, deadband, any: had, alike: hadAlike } = NUMBERS.campaigns[id];
    const made = proofOf(got, id, BLOCKS, seedsOf(id), band);
    const misses = missed(made.proof);
    const keeps = KEEPS.includes(id);
    if (misses.length && !keeps) refused = true;
    const p = made.proof;
    // Said in the file, beside the number it is about.
    p.found.counted = 'Weapon gifts for the six casters are a row of their own and the bar is asked of the rest. That way of counting was chosen after the numbers had been seen: over everything the bar of 80% is '
      + (p.found.biggest < BARS.found ? 'missed.' : 'met.')
      + ` Armour is planted only where it changes the sheet, a rule from before the first run: ${p.found.notPlanted.ac.join(', ')} wear none, so ${CLASSES.length * Object.keys(PLANTED).length * BLOCKS - p.found.of} of ${CLASSES.length * Object.keys(PLANTED).length * BLOCKS} are left out.`;
    p.misses = allMissed(p);
    const { measure } = rulesFor(CAMPAIGNS[id]);
    campaigns[id] = { measure, band, deadband, alike: keeps ? hadAlike : made.alike, any: keeps ? had : made.any,
      ...(keeps ? { kept: `Bands from before this script. By its rule they would be ${made.any} between any two classes and ${made.alike} between the closest.` } : {}),
      proof: p, say: sayOf(p, band), probe: probes[id] };
    console.log(`\ncampaign ${id}, band ${band}\n${JSON.stringify({ any: made.any, alike: made.alike, ...p }, null, 1)}`);
    console.log(`${verdict(p)}${misses.length && keeps ? '\nIt keeps its bands all the same.' : ''}`);
  }
  if (!args.includes('--write')) return refused ? 1 : 0;
  if (refused) { console.log('\nNothing was written.'); return 1; }
  const { mark, ...rest } = { ...NUMBERS, campaigns };
  await writeFile(FILE, wordsOf({ ...rest, mark: markOfNumbers(rest) }));
  console.log(`\nWritten: ${fileURLToPath(FILE)}`);
  return 0;
}
/** The file: a few lines of words, and JSON after them, so that a program in another language can read it too. */
export const wordsOf = (numbers) => `// Written by "node tools/scales.mjs subclass --write". Do not change it by hand: tests/test_scales.py sees it.
// The one place for the bands of the balance. band: how far off a subclass is still level, a choice and not made by the script.
// deadband: nearer by no more than this is the dice. any, alike: the band between two classes, and between the closest two.
// probe: one campaign of each standard hero, and of rules that only homebrew has, on one of them. When the engine plays them otherwise, this file is stale.
export default ${JSON.stringify(numbers, null, 2)};
`;

// The name as typed can lead through a link (a Mac's temporary folder does): then it is the same file by another name.
const typed = isMainThread && process.argv[1] && realpathSync(process.argv[1]);
if (typed && typed === realpathSync(fileURLToPath(import.meta.url))) process.exitCode = await main(process.argv.slice(2));
