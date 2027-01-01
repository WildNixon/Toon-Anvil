/**
 * What a command will do, worked out before the dice fall.
 *
 * It holds no rule of its own. An attack starts from attackTerms() and a spell from
 * planSpell() and spellTerms(), which are what the roll starts from, and the sums are
 * the ones of fight.js. So a forecast cannot promise what the roll does not do, and
 * tests/test_forecast.py runs every attack and spell through both.
 *
 * A FORECAST is
 *   kind     'attack' | 'save' | 'auto' | 'healing' | 'temp' | 'none' (a spell the app reads and does not roll)
 *   name, times
 *   toHit    { mod, dice: [{from, dice, less}], advantage, disadvantage, critFrom }, what rollOwn() takes, for an attack
 *   save, dc, half                                          for a save
 *   damage   { min, max, mean }, of ONE hit that is no critical one, or of all that a save is for
 *   crit     the same for a critical hit
 *   parts    [{ dice, type, source }]
 *   then     a forecast of its own, for what comes after
 *
 * What it cannot know it does not say: the app is not told how far anybody stands,
 * nor who is inside an area, so neither is in here. A chance is worked out only from a
 * number somebody was given: the foe's by the DM's page (core/foeodds.js), a DC by the DM's call.
 */

import { chanceWords, checkChance, critsOn, hitChance, saveChance, spread } from './fight.js';
import { attackTerms } from './heroacts.js';
import { spellTerms } from './spellcast.js';

const sum = (list, key) => list.reduce((n, x) => n + x[key], 0);
/** Several rolls that are added up. Each by itself is never less than nothing. */
function added(exprs, how) {
  const each = exprs.map((e) => spread(e, how));
  return { min: sum(each, 'min'), max: sum(each, 'max'), mean: sum(each, 'mean') };
}
const signed = (n) => (n ? `${n > 0 ? '+' : ''}${n}` : '');

/** What rollOwn() takes for a blow. For many blows this alone is enough: the damage is the long sum. */
const toHitOf = ([atk, how]) => ({ mod: atk.attackBonus, dice: how.dice || [], advantage: Boolean(how.advantage), disadvantage: Boolean(how.disadvantage), critFrom: how.critRange || 20 });
export const attackToHit = (atk, d, how = {}) => toHitOf(attackTerms(atk, d, how));
export const spellToHit = (plan, d, how = {}) => toHitOf(spellTerms(plan, d, how));

/** The terms of resolveAttack, as a player reads them. */
function ofTerms([atk, how], times = 1) {
  const main = `${atk.damage}${signed(atk.damageBonus)}`;
  const exprs = [main, ...how.extraDamage.map((x) => x.dice)];
  return { kind: 'attack', name: atk.name, times,
    toHit: toHitOf([atk, how]),
    damage: added(exprs), crit: added(exprs, { crit: true, crits: how.crits }),
    parts: [{ dice: main, type: atk.damageTypes?.[0] || null, source: atk.name },
      ...how.extraDamage.map((x) => ({ dice: x.dice, type: x.type || null, source: x.source || null }))] };
}

/** `how` is what rollAttack() is given. */
export const forecastAttack = (atk, d, how = {}) => ofTerms(attackTerms(atk, d, how));

/** A plan of planSpell(), or null for a spell that is played from its text. `how` is what rollSpell() is given. */
export function forecastSpell(plan, d, how = {}) {
  if (!plan) return { kind: 'none', name: '', times: 1, parts: [], damage: null, crit: null };
  const then = plan.then ? { then: forecastSpell(plan.then, d) } : {};
  if (plan.kind === 'attack') return { ...ofTerms(spellTerms(plan, d, how), plan.times), note: plan.note, ...then };
  const all = plan.dice ? [...Array(plan.times).fill(plan), ...(plan.also ? [plan.also] : [])] : [];
  return { kind: plan.kind, name: plan.name, times: plan.times, note: plan.note,
    ...(plan.save ? { save: plan.save, dc: plan.dc, half: Boolean(plan.half) } : {}),
    damage: all.length ? added(all.map((x) => x.dice)) : null, crit: null,
    parts: (plan.dice ? [plan, ...(plan.also ? [plan.also] : [])] : []).map((x) => ({ dice: x.dice, type: x.type || null, source: plan.name })),
    ...then };
}

/** Which way the d20 leans: 1, -1, or 0 when nothing pulls or both do. */
export const leanOf = (own) => Number(Boolean(own.advantage)) - Number(Boolean(own.disadvantage));

/** The chance that this lands on an Armor Class. A 1 never does, and what is critical always does. */
export function landsOn(toHit, ac) {
  let totals = new Map([[0, 1]]);
  for (const x of toHit.dice || []) {
    const next = new Map();
    for (const [was, p] of totals) for (const [n, q] of spread(x.dice).chances) next.set(was + (x.less ? -n : n), (next.get(was + (x.less ? -n : n)) || 0) + p * q);
    totals = next;
  }
  let chance = 0;
  for (const [n, p] of totals) chance += p * hitChance(toHit.mod + n, ac, { ...toHit, critRange: toHit.critFrom }).hit;
  return Math.min(1, chance);
}

/** The lowest face of the d20 that makes `dc`: 2 to 20 for a blow. Null when dice are added to it, for then it moves. */
export const needs = (own, dc) => ((own.dice || []).length ? null : dc - (own.mod || 0));

/* ---------- what the DM lets out ---------- */

/** What a table may show of a chance against a foe. The first is what a table has that never chose. */
export const ODDS = ['numbers', 'words', 'hidden'];

/** What asks a foe: one key for one blow, so a phone finds the answer to its own. "+0" at its end is a blow at Half Cover. */
export const blowKey = (toHit) => ['hit', toHit.mod, toHit.critFrom || 20, leanOf(toHit),
  ...(toHit.dice || []).map((x) => `${x.less ? '-' : '+'}${x.dice}`).sort(), ...(toHit.behind ? ['+0'] : [])].join(' ');
/** The same blow at somebody with Half Cover, and the way back for one whose Armor Class has its cover in it. */
export const behindCover = (toHit) => ({ ...toHit, mod: toHit.mod - 2, behind: true });
export const outOfCover = (toHit) => (toHit.behind ? { ...toHit, mod: toHit.mod + 2, behind: false } : toHit);
export const saveKey = (save, dc) => `save ${save} ${dc}`;

/** One chance as this table shows it: { p, need } or { word }, or null for nothing at all. */
export function shown(chance, need, odds) {
  if (odds === 'hidden' || !Number.isFinite(chance)) return null;
  if (odds === 'words') return { word: threeWords(chance) };
  // What is not sure is never rounded to sure: two dice against an easy foe can still both be a 1.
  const p = chance > 0 && chance < 1 ? Math.min(0.999, Math.max(0.001, Math.round(chance * 100) / 100)) : chance;
  return { p, ...(Number.isFinite(need) ? { need: Math.max(2, Math.min(20, need)) } : {}) };
}
/** Three words and no more: seven steps would say nearly what the figure says. */
export const threeWords = (p) => (p >= 0.65 ? 'Likely' : p > 0.35 ? 'Even' : 'Unlikely');

/** A chance as it stands on the phone: { big, small }. */
export function oddsSay(one) {
  if (!one) return null;
  if (one.word) return { big: one.word, small: '' };
  const { figure, words } = chanceWords(one.p);
  return { big: figure, small: [words, one.need ? `${one.need} or more on the die` : ''].filter(Boolean).join(', ') };
}

export { checkChance, critsOn, saveChance };
