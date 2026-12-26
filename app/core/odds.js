/**
 * How likely a d20 roll is to succeed.
 *
 * Counted over the twenty faces, and over every way the added dice can fall.
 * Nothing is simulated, so the same question has the same answer every time.
 */

import { parse } from './dice.js';

/** Each total some added dice can make, with its chance: Map(total -> chance). */
function spread(dice) {
  let all = new Map([[0, 1]]);
  for (const x of dice || []) {
    const spec = parse(x.dice);
    const way = x.less ? -1 : 1;
    const step = (values) => {
      const next = new Map();
      for (const [sum, p] of all) for (const v of values) next.set(sum + v, (next.get(sum + v) || 0) + p / values.length);
      all = next;
    };
    for (const g of spec.dice) for (let i = 0; i < g.n; i += 1) step(Array.from({ length: g.sides }, (_, f) => way * g.sign * (f + 1)));
    if (spec.flat) step([way * spec.flat]);
  }
  return all;
}

/**
 * The chance, 0 to 1, that d20 + bonus reaches `dc`. On an attack, and only
 * there, a 20 always hits and a 1 always misses (2024 rules). `dice` are those
 * others add, as derive() has them: [{ dice: '1d4', less }].
 */
export function chance(bonus, dc, { advantage = false, disadvantage = false, attack = false, dice = [] } = {}) {
  const up = advantage && !disadvantage;
  const down = disadvantage && !advantage;
  let sum = 0;
  for (const [more, p] of spread(dice)) {
    for (let face = 1; face <= 20; face += 1) {
      const hits = attack && face === 20 ? true : attack && face === 1 ? false : face + bonus + more >= dc;
      if (hits) sum += p * (up ? (2 * face - 1) / 400 : down ? (41 - 2 * face) / 400 : 1 / 20);
    }
  }
  return Math.min(1, Math.max(0, sum));
}

/** The three the rules name for everyday tasks, and three foes by their armour. */
export const TASKS = [['Easy', 10], ['Medium', 15], ['Hard', 20]];
export const FOES = [['AC 12:', 12], ['AC 15:', 15], ['AC 18:', 18]];

/** A share as a person says it. Never 0% or 100% for what can still go the other way. */
export const percent = (p) => (p > 0 && p < 0.01 ? 'under 1%' : p < 1 && p > 0.99 ? 'over 99%' : `${Math.round(p * 100)}%`);

/**
 * The odds of one of a hero's own rolls, { mod, advantage, disadvantage, dice, fails }
 * from derive(), with what the player armed on top: [{ name, dc, p, text }].
 */
export function oddsOf(own, mode = {}, against = TASKS, attack = false) {
  return against.map(([name, dc]) => {
    const p = own.fails ? 0 : chance(own.mod || 0, dc, { attack, dice: own.dice || [],
      advantage: Boolean(own.advantage || mode.advantage), disadvantage: Boolean(own.disadvantage || mode.disadvantage) });
    return { name, dc, p, text: percent(p) };
  });
}

/** "Easy 80%, Medium 55%, Hard 30%" */
export const oddsWords = (odds) => odds.map((o) => `${o.name} ${o.text}`).join(', ');
