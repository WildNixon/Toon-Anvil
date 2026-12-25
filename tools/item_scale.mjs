/**
 * Sets and tests the weights of app/homebrew/item-weights.js on the official items.
 *
 *     node tools/item_scale.mjs            the test, and what the weights would be
 *
 * Every figure is for items that the weights were not set from: tenths are left
 * out in turn, with a family such as the Ioun Stones always kept together.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const app = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'app');
const load = (p) => import(pathToFileURL(path.join(app, p)));
const read = (p) => JSON.parse(fs.readFileSync(path.join(app, 'data', p)));
const W = await load('homebrew/item-weights.js');
const { withBookRules } = await load('core/items.js');
const { plainBonus } = await load('homebrew/parse-content.js');
const { seededRng } = await load('core/rng.js');

const RARITIES = ['common', 'uncommon', 'rare', 'very rare', 'legendary'];
const KEYS = Object.keys(W.FEATURES);
const either = new Set(['spent', 'curse']);          // the only two that may count against it
const least = { dc: 0.1, power: 0.15, single: 0.15 };              // a harder save is never worth nothing

export function rowsOf(items) {
  return items.map((i) => {
    const bonus = i.bonus || plainBonus(i.kind, i.text) || 0;
    const f = W.features({ ...i, bonus });
    return { name: i.name, y: RARITIES.indexOf(String(i.rarity).toLowerCase()), x: KEYS.map((k) => f[k]),
      length: Math.log((i.text || '').split(/\s+/).length), family: (i.family || i.name).toLowerCase().replace(/\s*[(,+].*/, '').replace(/^(ioun stone|figurine of wondrous power|potion|spell scroll|ring|wand|staff) .*/, (m, a) => (/^(ioun|fig|spell)/.test(a) ? a : m)) };
  }).filter((r) => r.y >= 0);
}

export function fit(rows, l = 3) {
  const n = rows.length; const m = KEYS.length;
  const mu = KEYS.map((_, j) => rows.reduce((t, r) => t + r.x[j], 0) / n);
  const sd = KEYS.map((_, j) => Math.sqrt(rows.reduce((t, r) => t + (r.x[j] - mu[j]) ** 2, 0) / n) + 1e-6);
  const ym = rows.reduce((t, r) => t + r.y, 0) / n;
  const w = Array(m).fill(0);
  const left = rows.map((r) => r.y - ym);
  const z = rows.map((r) => r.x.map((v, j) => (v - mu[j]) / sd[j]));
  for (let t = 0; t < 200; t += 1) for (let j = 0; j < m; j += 1) {
    const g = z.reduce((s, r, i) => s + r[j] * (left[i] + r[j] * w[j]), 0);
    let v = g / (z.reduce((s, r) => s + r[j] ** 2, 0) + l);
    if (!either.has(KEYS[j])) v = Math.max(v, (least[KEYS[j]] || 0) * sd[j]);
    z.forEach((r, i) => { left[i] += r[j] * (w[j] - v); });
    w[j] = v;
  }
  const weights = w.map((v, j) => Math.round((v / sd[j]) * 100) / 100);
  const start = ym - weights.reduce((t, v, j) => t + v * mu[j], 0);
  const model = { weights, start };
  return { ...model, cuts: cutsOf(rows.map((r) => at(model, r)), rows.map((r) => r.y)) };
}
export const at = (m, r) => m.start + m.weights.reduce((t, v, j) => t + v * r.x[j], 0);
function cutsOf(s, y) {
  const sorted = [...s].sort((a, b) => a - b);
  const q = (p) => sorted[Math.min(s.length - 1, Math.floor(p * s.length))];
  const cuts = [0, 1, 2, 3].map((k) => q(y.filter((v) => v <= k).length / y.length));
  const off = (c) => s.reduce((t, v, i) => t + Math.abs(c.filter((x) => v > x).length - y[i]) , 0);
  for (let t = 0; t < 3; t += 1) for (let j = 0; j < 4; j += 1) for (let g = 0; g <= 40; g += 1) {
    const v = q(g / 40.01); const c = [...cuts]; c[j] = v;
    if ((j && v < c[j - 1]) || (j < 3 && v > c[j + 1])) continue;
    if (off(c) < off(cuts)) cuts[j] = v;
  }
  return cuts;
}
const rank = (m, s) => m.cuts.filter((x) => s > x).length;

export function report(guess, score, rows) {
  const n = rows.length; let right = 0; let pairs = 0;
  if (score) for (let i = 0; i < n; i += 1) for (let j = 0; j < i; j += 1) if (rows[i].y !== rows[j].y) { pairs += 1; const d = (score[i] - score[j]) * (rows[i].y - rows[j].y); right += d > 0 ? 1 : d === 0 ? 0.5 : 0; }
  const off = rows.map((r, i) => Math.abs(guess[i] - r.y));
  return { exact: off.filter((o) => !o).length / n, near: off.filter((o) => o < 2).length / n, off: off.reduce((a, b) => a + b, 0) / n, pairs: pairs ? right / pairs : 0.5 };
}
export function crossed(rows, seed, make = fit, scoreOf = at) {
  const fam = [...new Set(rows.map((r) => r.family))].sort(); const rng = seededRng(`folds ${seed}`, 'scale');
  for (let i = fam.length - 1; i > 0; i -= 1) { const j = Math.floor(rng.float() * (i + 1)); [fam[i], fam[j]] = [fam[j], fam[i]]; }
  const fold = new Map(fam.map((f, i) => [f, i % 10])); const guess = []; const score = [];
  for (let k = 0; k < 10; k += 1) {
    const m = make(rows.filter((r) => fold.get(r.family) !== k));
    rows.forEach((r, i) => { if (fold.get(r.family) === k) { score[i] = scoreOf(m, r); guess[i] = rank(m, score[i]); } });
  }
  return report(guess, score, rows);
}
export const byLength = (rows) => ({ cuts: cutsOf(rows.map((r) => r.length), rows.map((r) => r.y)) });
export const show = (name, r) => console.log(`${name.padEnd(34)} exact ${(100 * r.exact).toFixed(0)}%  within one ${(100 * r.near).toFixed(0)}%  steps off ${r.off.toFixed(2)}  rarer of two ${(100 * r.pairs).toFixed(0)}%`);
export const many = (rows, ...how) => { const all = [1, 2, 3, 4, 5].map((s) => crossed(rows, s, ...how)); return Object.fromEntries(Object.keys(all[0]).map((k) => [k, all.reduce((t, r) => t + r[k], 0) / all.length])); };

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const rules = process.env.ITEM_RULES ? Object.assign({}, ...process.env.ITEM_RULES.split(',').map((f) => JSON.parse(fs.readFileSync(f)))) : read('item-effects.json');
  const rows = rowsOf(withBookRules(read('compendium/magic-items.json'), rules));
  console.log(`${rows.length} official items`);
  show('always Rare', report(rows.map(() => 2), null, rows));
  show('the length of its text', many(rows, byLength, (m, r) => r.length));
  show('the weights, on items left out', many(rows));
  const m = fit(rows);
  const round = (n) => Math.round(n * 100) / 100;
  const found = { start: round(m.start), cuts: m.cuts.map(round), weights: Object.fromEntries(KEYS.map((k, j) => [k, m.weights[j]])) };
  console.log(JSON.stringify(found));
  const same = JSON.stringify(found) === JSON.stringify(W.MODEL);
  console.log(same ? 'These are the weights in the app.' : 'The app has other weights: put these into MODEL in item-weights.js.');
  process.exitCode = same ? 0 : 1;
}
