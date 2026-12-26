/**
 * What the sheet needs of an effect: is it live, and what is its number.
 *
 * Apart from homebrew/effects.js, whose words and checks only the editor uses,
 * so that a first screen does not wait for them.
 */

import { abilityMod } from './rules2024.js';

const LONG = { strength: 'str', dexterity: 'dex', constitution: 'con', intelligence: 'int', wisdom: 'wis', charisma: 'cha' };
const SHORT = { classlevel: 'level', prof: 'pb', proficiencybonus: 'pb', ...LONG };
const NAMES = new Set(['level', 'pb', ...Object.values(LONG)]);
const CALLS = { min: Math.min, max: Math.max, floor: Math.floor };
const TOKEN = /\s*(?:(\d+(?:\.\d*)?|\.\d+)|([a-z_]+)|([-+*/(),]))/y;
const read = new Map();

/**
 * Read a formula, and never run it as code: numbers, the names above, + - * /,
 * brackets, min, max and floor. Gives { sum, odd, broken }: `sum(vars)` works it
 * out, `odd` are the words nobody here knows (each counts as 0), and `broken`
 * says that it is no sum at all.
 */
export function readFormula(formula) {
  const src = String(formula ?? '').toLowerCase().trim();
  if (!read.has(src)) read.set(src, parseFormula(src));
  return read.get(src);
}

function parseFormula(src) {
  const tokens = [];
  TOKEN.lastIndex = 0;
  while (TOKEN.lastIndex < src.length) {
    const m = TOKEN.exec(src);
    if (!m) return { sum: () => 0, odd: [], broken: true };
    tokens.push(m[1] !== undefined ? Number(m[1]) : m[2] || m[3]);
  }
  const odd = [];
  let at = 0;
  const no = () => { throw new SyntaxError('not a sum'); };
  const eat = (t) => (tokens[at] === t ? Boolean(at += 1) : false);
  const joined = (part, signs) => {
    let left = part();
    while (signs.includes(tokens[at])) {
      const sign = tokens[at];
      at += 1;
      const [a, b] = [left, part()];
      left = { '+': (v) => a(v) + b(v), '-': (v) => a(v) - b(v), '*': (v) => a(v) * b(v), '/': (v) => a(v) / b(v) }[sign];
    }
    return left;
  };
  const sum = () => joined(product, ['+', '-']);
  const product = () => joined(value, ['*', '/']);
  const value = () => {
    if (eat('-')) { const x = value(); return (v) => -x(v); }
    if (eat('+')) return value();
    if (eat('(')) { const x = sum(); return eat(')') ? x : no(); }
    const t = tokens[at];
    at += 1;
    if (typeof t === 'number') return () => t;
    if (!/^[a-z_]+$/.test(t || '')) return no();
    if (Object.hasOwn(CALLS, t)) {
      if (!eat('(')) return no();
      const args = [sum()];
      while (eat(',')) args.push(sum());
      return eat(')') ? (v) => CALLS[t](...args.map((x) => x(v))) : no();
    }
    const name = Object.hasOwn(SHORT, t) ? SHORT[t] : t;
    if (!NAMES.has(name)) { odd.push(t); return () => 0; }
    return (v) => v[name] ?? 0;
  };
  try {
    const whole = sum();
    return at === tokens.length ? { sum: whole, odd, broken: false } : { sum: () => 0, odd, broken: true };
  } catch { return { sum: () => 0, odd, broken: true }; }
}

/** Resolve a resource max written as a formula: 'level', 'pb', '3', 'level/2'. */
export function resolveFormula(formula, ctx) {
  if (typeof formula === 'number') return formula;
  const n = readFormula(formula || '0').sum({ level: ctx.level || 0, pb: ctx.proficiencyBonus || 0,
    ...Object.fromEntries(Object.entries(ctx.abilities || {}).map(([k, v]) => [k, abilityMod(v)])) });
  return Number.isFinite(n) ? Math.floor(n) : 0;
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
