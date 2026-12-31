/**
 * What the sheet needs of an effect: is it live, and what is its number.
 *
 * Apart from homebrew/effects.js, whose words and checks only the editor uses,
 * so that a first screen does not wait for them.
 */

import { abilityMod, atSteps, classFormula } from './rules2024.js';

/** What a formula may name besides numbers and the columns of its class. */
export const FORMULA_WORDS = new Set(['level', 'classlevel', 'pb', 'prof', 'proficiencybonus', 'str', 'dex',
  'con', 'int', 'wis', 'cha', 'strength', 'dexterity', 'constitution', 'intelligence', 'wisdom', 'charisma']);

/** The first word of a formula that is none of those and no number of `columns`, or null. */
export const oddWord = (formula, columns = []) => (typeof formula !== 'string' || classFormula(formula, 1) !== null ? null
  : (formula.match(/[a-z_]+/gi) || []).find((w) => !FORMULA_WORDS.has(w.toLowerCase()) && !columns.some((c) => c.kind === 'number' && c.key === w)) || null);

/** Resolve a resource max written as a formula: 'level', 'pb', '3', 'level/2'. */
export function resolveFormula(formula, ctx) {
  if (typeof formula === 'number') return formula;
  const src = String(formula || '0').toLowerCase().trim();
  if (/^\d+$/.test(src)) return parseInt(src, 10);
  // Aliases matter more than they look. An unknown token is substituted with
  // 0, so "proficiencyBonus" silently produced a pool of size 0 - a resource
  // that exists, costs nothing to declare, and can never be spent.
  const mods = Object.fromEntries(
    Object.entries(ctx.abilities || {}).map(([k, v]) => [k, abilityMod(v)]),
  );
  const vars = {
    level: ctx.level || 0,
    classlevel: ctx.level || 0,
    pb: ctx.proficiencyBonus || 0,
    prof: ctx.proficiencyBonus || 0,
    proficiencybonus: ctx.proficiencyBonus || 0,
    ...mods,
    ...Object.fromEntries((ctx.columns || []).filter((c) => c.kind === 'number').map((c) => [c.key, atSteps(c.steps, ctx.level || 0)])),
    strength: mods.str ?? 0,
    dexterity: mods.dex ?? 0,
    constitution: mods.con ?? 0,
    intelligence: mods.int ?? 0,
    wisdom: mods.wis ?? 0,
    charisma: mods.cha ?? 0,
  };
  const expr = src.replace(/[a-z_]+/g, (name) => (!Object.hasOwn(vars, name) ? '0' : vars[name] < 0 ? `(${vars[name]})` : vars[name]));
  if (!/^[\d+\-*/(). ]+$/.test(expr)) return 0;
  try {
    // eslint-disable-next-line no-new-func
    const n = Function(`"use strict";return (${expr})`)();
    return Number.isFinite(n) ? Math.floor(n) : 0;
  } catch { return 0; }
}

/**
 * Is this effect currently live?
 *
 * Effects can be gated on a toggle (Polarity: attract) or on a temporary state
 * (Apotheosis active). A gated effect that isn't satisfied contributes nothing.
 */
export function isActive(effect, ctx = {}) {
  const toggles = ctx.toggles || {};
  if (effect.requiresToggle) {
    const [key, value] = String(effect.requiresToggle).split(':');
    if (value === undefined) return Boolean(toggles[key]);
    if (toggles[key] !== value) return false;
  }
  if (effect.minLevel && (ctx.level || 0) < effect.minLevel) return false;
  return true;
}
