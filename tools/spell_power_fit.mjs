/**
 * The weights of app/homebrew/spell-power.js, and how good they are.
 *
 *   node tools/spell_power_fit.mjs            fit, and say how far off it is
 *   node tools/spell_power_fit.mjs --list     the same, spell by spell
 *   node tools/spell_power_fit.mjs --write    and write app/homebrew/spell-power-numbers.js
 *   node tools/spell_power_fit.mjs --json     the report as one line of JSON, for the test
 *
 * What a spell is worth is learned from the SRD alone: its monsters give the
 * saves, the AC and what they are immune to, its spells the weights. The spells
 * are in spell_power_cases.json as the maker's form would hold them.
 *
 * Every third spell is held back, level by level, by a hash of its id. The shape
 * of the sum (which columns, how the damage is bent, how many foes an area
 * holds) was chosen with the other two thirds only, by leaving an eighth of them
 * out at a time, and so is how wide the band is. The error on the held-back third
 * is that of weights learned from the other two; the weights that are written are
 * then learned from all of them. There are only eight healing spells: each is guessed
 * from the other seven instead.
 */
import { readFile, writeFile } from 'node:fs/promises';
import { bandOf, columnsOf, levelOf, spreadAt, traitsOf } from '../app/homebrew/spell-power.js';

const read = async (f) => JSON.parse(await readFile(new URL(f, import.meta.url), 'utf8'));
const [cases, spells, monsters, { mechanics }] = await Promise.all([read('./spell_power_cases.json'), read('../app/data/compendium/spells.json'),
  read('../app/data/compendium/monsters.json'), read('../app/data/spell-mechanics.json')]);
const mean = (list) => list.reduce((a, b) => a + b, 0) / list.length;
const round = (x, places = 3) => Number(x.toFixed(places));
const clamp = (v, low, high) => Math.min(high, Math.max(low, v));

/* ---- what the monsters of the book do ---- */

// The level of a full caster when the first slot of a level arrives, a cantrip at 1.
const ARRIVES = [1, 1, 3, 5, 7, 9, 11, 13, 15, 17];
const proficiency = (l) => 2 + Math.floor((l - 1) / 4);
const modifier = (l) => (l >= 8 ? 5 : l >= 4 ? 4 : 3);
// Who is met then: one alone is of about the hero's level, and those who come in numbers far below it.
const met = (l) => monsters.filter((m) => m.cr >= l / 4 && m.cr <= l + 1);
const magicProof = (m) => (m.traits || []).some((t) => /^Magic Resistance/.test(t.name));
const failing = (ability) => ARRIVES.map((l) => mean(met(l).map((m) => {
  const p = clamp((8 + proficiency(l) + modifier(l) - 1 - m.abilities[ability].save) / 20, 0, 1);
  return magicProof(m) ? p * p : p;
})));
const hits = ARRIVES.map((l) => mean(met(l).map((m) => clamp((21 + proficiency(l) + modifier(l) - m.ac) / 20, 0.05, 0.95))));
const share = (field, type) => monsters.filter((m) => m[field] && new RegExp(`\\b${type}\\b`, 'i').test(m[field].split(';')[0])).length / monsters.length;
const TYPES = ['acid', 'bludgeoning', 'cold', 'fire', 'force', 'lightning', 'necrotic', 'piercing', 'poison', 'psychic', 'radiant', 'slashing', 'thunder'];

const numbers = {
  mods: ARRIVES.map(modifier),
  hits: hits.map((x) => round(x)),
  fails: Object.fromEntries(['str', 'dex', 'con', 'int', 'wis', 'cha'].map((a) => [a, failing(a).map((x) => round(x))])),
  lands: Object.fromEntries(TYPES.map((t) => [t, round(1 - share('immunities', t) - share('resistances', t) / 2 + share('vulnerabilities', t))])),
  // Chosen with the two thirds: a foe's damage bent by 0.35, at most six foes, and sixty squares hold most of them.
  bend: 0.35, most: 6, squares: 60,
  states: [...new Set(Object.values(cases.damage).flatMap((h) => (h.lays?.rules || []).map((r) => r.condition)))].sort(),
};

/* ---- the fit ---- */

const byId = new Map(spells.map((s) => [s.id, s]));
const rowOf = ([id, how]) => { const s = byId.get(id); return { id, level: s.level, t: traitsOf({ ...s, how }) }; };
const hash = (s) => { let h = 2166136261; for (const c of s) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; };
const damage = Object.entries(cases.damage).map(rowOf).sort((a, b) => a.level - b.level || hash(a.id) - hash(b.id));
const healing = Object.entries(cases.healing).map(rowOf);
for (const r of [...damage, ...healing]) if (r.t.none && !/minute or more/.test(r.t.none)) throw new Error(`${r.id}: ${r.t.none}`);
const held = damage.filter((_, i) => i % 3 === 1);
const learn = damage.filter((_, i) => i % 3 !== 1);

/** Least squares, with the weights that few spells speak for held near nothing. */
function fit(rows, kind) {
  const X = rows.map((r) => columnsOf(r.t, r.level, numbers));
  const n = X[0].length;
  const hold = kind === 'healing' ? [0, 0.01, 0.01] : [0, 0.01, 0.01, 0.01, 1, 1];
  const A = Array.from({ length: n }, (_, i) => [...Array.from({ length: n }, (__, j) => X.reduce((sum, x) => sum + x[i] * x[j], 0) + (i === j ? hold[i] : 0)),
    X.reduce((sum, x, k) => sum + x[i] * rows[k].level, 0)]);
  for (let i = 0; i < n; i += 1) {
    let best = i;
    for (let k = i + 1; k < n; k += 1) if (Math.abs(A[k][i]) > Math.abs(A[best][i])) best = k;
    [A[i], A[best]] = [A[best], A[i]];
    for (let k = 0; k < n; k += 1) if (k !== i) { const f = A[k][i] / A[i][i]; for (let j = i; j <= n; j += 1) A[k][j] -= f * A[i][j]; }
  }
  return A.map((row, i) => round(row[n] / row[i]));
}
const guess = (rows, weights) => rows.map((r) => ({ ...r, x: levelOf(r.t, { ...numbers, weights }) }));
const leaveOut = (rows, kind, parts) => Array.from({ length: parts }, (_, k) => guess(rows.filter((__, i) => i % parts === k), { [kind]: fit(rows.filter((__, i) => i % parts !== k), kind) })).flat();
/** The width that holds four in five of them. */
const width = (out) => { const all = out.map((r) => Math.abs(r.x - r.level) / spreadAt(r.x, 'one', { spread: { one: 1 } })).sort((a, b) => a - b); return round(all[Math.ceil(all.length * 0.8) - 1]); };

const trial = { damage: fit(learn, 'damage') };
numbers.weights = { damage: fit(damage, 'damage'), healing: fit(healing, 'healing') };
const inner = leaveOut(learn, 'damage', 8);
const healed = leaveOut(healing, 'healing', healing.length);
numbers.spread = { damage: width(inner), healing: width(healed) };

/* ---- how good it is ---- */

const miss = (r) => Math.abs(clamp(r.x, 0, 10) - r.level);
// In the band that the app would show, where 10 stands for more than any slot gives.
const inBand = (r, kind) => { const { low, high } = bandOf(r.x, kind, numbers); return r.level >= low && r.level <= high; };
const report = (rows, kind) => ({ n: rows.length, off: round(mean(rows.map(miss)), 2), most: round(Math.max(...rows.map(miss)), 1),
  within1: rows.filter((r) => miss(r) <= 1).length, band: rows.filter((r) => inBand(r, kind)).length });
const out = guess(held, trial);
// And what the app itself says of all of them: how many it calls stronger or weaker than the rules made them.
const judged = guess(damage, numbers.weights).map((r) => ({ ...r, ...bandOf(r.x, 'damage', numbers) }));
const over = judged.filter((r) => r.level < r.low);
const under = judged.filter((r) => r.level > r.high);
const middle = mean(learn.map((r) => r.level));
const kinds = { cantrips: (r) => r.level === 0, 'one creature, once': (r) => r.level && !r.t.again && !r.t.area && r.t.targets === 1,
  'an area or several, once': (r) => r.level && !r.t.again && (r.t.area || r.t.targets > 1), 'again on later turns': (r) => r.level && r.t.again,
  'levels 1 to 5': (r) => r.level > 0 && r.level < 6, 'levels 6 to 9': (r) => r.level > 5 };
const learnedMean = (r) => mean(healing.filter((h) => h !== r && h.id !== r.id).map((h) => h.level));

// A condition alone: is there anything to learn? How hard it is, on how many, and whether it takes Concentration.
const HARD = ['Paralyzed', 'Stunned', 'Unconscious', 'Incapacitated', 'Petrified', 'Restrained', 'Blinded'];
const states = Object.values(mechanics).filter((m) => m.kind === 'condition' && m.save);
const stateRow = (m) => [1, m.condition.some((c) => HARD.includes(c)) ? 1 : 0, m.area ? 1 : 0, m.concentration ? 1 : 0];
function plainFit(rows) {
  const A = Array.from({ length: 4 }, (_, i) => [...Array.from({ length: 4 }, (__, j) => rows.reduce((s, m) => s + stateRow(m)[i] * stateRow(m)[j], 0) + (i === j ? 0.1 : 0)), rows.reduce((s, m) => s + stateRow(m)[i] * m.level, 0)]);
  for (let i = 0; i < 4; i += 1) for (let k = 0; k < 4; k += 1) if (k !== i) { const f = A[k][i] / A[i][i]; for (let j = i; j <= 4; j += 1) A[k][j] -= f * A[i][j]; }
  return A.map((r, i) => r[4] / r[i]);
}
const stateMiss = mean(states.map((m) => { const w = plainFit(states.filter((x) => x !== m)); return Math.abs(stateRow(m).reduce((s, v, i) => s + v * w[i], 0) - m.level); }));
const stateNull = mean(states.map((m) => Math.abs(mean(states.filter((x) => x !== m).map((x) => x.level)) - m.level)));
numbers.alone = Object.fromEntries(Object.entries(cases.conditions).map(([c, ids]) => [c, ids.map((id) => [byId.get(id).name, byId.get(id).level])]));

// What each higher slot adds, by the spells it was learned from.
const { default: before } = await import('../app/homebrew/spell-power-numbers.js').catch(() => ({ default: {} }));
const { spellPower } = await import('../app/homebrew/spell-power.js');
Object.assign(before, numbers, { slots: [-99, 99] });
const slots = damage.filter((r) => r.level && r.t.how.up).map((r) => spellPower({ ...byId.get(r.id), how: r.t.how }).up?.each).filter(Number.isFinite).sort((a, b) => a - b);
numbers.slots = [slots[0], slots.at(-1)];

const whole = { held: report(out, 'damage'), guess: { off: round(mean(held.map((r) => Math.abs(r.level - middle))), 2) },
  learned: report(inner, 'damage'), kinds: Object.fromEntries(Object.entries(kinds).map(([k, is]) => [k, report(out.filter(is), 'damage')])),
  healing: { ...report(healed, 'healing'), guess: round(mean(healing.map((r) => Math.abs(learnedMean(r) - r.level))), 2) },
  conditions: { n: states.length, off: round(stateMiss, 2), guess: round(stateNull, 2) }, left: Object.keys(cases.left).length, slots, outside: { over: over.length, under: under.length } };
const known = over.some((r) => r.id === 'fireball') ? ', Fireball among the stronger ones' : '';
numbers.say = `Measured against ${damage.length} spells of the rules that do damage. In a trial with ${held.length} of them kept aside it was off by ${String(whole.held.off)} levels on average, and ${whole.held.band} of the ${held.length} were in their band. Of all ${damage.length}, ${over.length} come out stronger and ${under.length} weaker than their level${known}. So a spell outside its band is not always a mistake. Healing rests on ${healing.length} spells and is rougher.`;

const words = (r) => `n ${r.n}, off by ${r.off} on average and ${r.most} at most, ${r.within1} within one level, ${r.band} in the band`;
if (process.argv.includes('--json')) console.log(JSON.stringify({ report: whole, numbers }));
else {
  console.log(`held back:        ${words(whole.held)}   (always saying the average level: ${whole.guess.off})`);
  for (const [k, r] of Object.entries(whole.kinds)) console.log(`  ${k.padEnd(26)}${words(r)}`);
  console.log(`two thirds, an eighth left out at a time: ${words(whole.learned)}`);
  console.log(`healing, one left out at a time: ${words(whole.healing)}   (average level: ${whole.healing.guess})`);
  console.log(`conditions alone, ${states.length} spells: off by ${whole.conditions.off}, always saying the average level: ${whole.conditions.guess}`);
  for (const [k, list] of Object.entries({ over, under })) console.log(`the app calls ${k}: ${list.map((r) => r.id).join(', ')}`);
  console.log('weights', JSON.stringify(numbers.weights), 'spread', JSON.stringify(numbers.spread), 'slots', JSON.stringify(slots));
}
if (process.argv.includes('--list')) for (const [name, rows] of [['held back', out], ['learned from (left out)', inner], ['healing', healed]]) { console.log(name); for (const r of rows) console.log(`  ${r.id} ${r.level} -> ${r.x.toFixed(1)}`); }

if (process.argv.includes('--write')) {
  const { states: laid, ...rest } = numbers;
  const body = Object.entries({ ...rest, states: laid }).map(([k, v]) => (isTable(v) ? `  ${k}: {\n${Object.entries(v).map(([a, b]) => `    ${a}: ${JSON.stringify(b).replace(/,/g, ', ').replace(/"/g, '\'')},`).join('\n')}\n  },`
    : `  ${k}: ${typeof v === 'string' ? `'${v}'` : JSON.stringify(v).replace(/,/g, ', ').replace(/"/g, '\'')},`)).join('\n');
  await writeFile(new URL('../app/homebrew/spell-power-numbers.js', import.meta.url), `// Written by "node tools/spell_power_fit.mjs --write", out of the monsters and spells of the SRD 5.2.1. Do not change it by hand.
// Each row has ten numbers: for a cantrip and for slots of level 1 to 9, at the level such a slot arrives.
// weights: a plain one, the damage or healing on one creature (bent), how many it reaches (doublings), damage again on later turns,
// a condition on top, and a caster who has to be close. spread: how wide the band is.
export default {
${body}
};
`);
  console.log('written');
}
function isTable(v) { return v && typeof v === 'object' && !Array.isArray(v); }
