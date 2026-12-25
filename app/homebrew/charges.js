/**
 * What a number of charges means in play, worked out exactly and not rolled:
 * a thing with `max` charges that gets `regain` back each dawn, wanted about so
 * many times a day. Days differ, as chance has it (a Poisson spread).
 */

import { parse } from '../core/dice.js';

/** Every result of some dice with its chance: "1d4+1" -> Map(2 -> 0.25, ...). */
export function chances(dice) {
  const { dice: groups, flat } = parse(dice);
  let all = new Map([[flat, 1]]);
  for (const g of groups) {
    for (let i = 0; i < g.n; i += 1) {
      const next = new Map();
      for (const [n, p] of all) for (let f = 1; f <= g.sides; f += 1) next.set(n + g.sign * f, (next.get(n + g.sign * f) || 0) + p / g.sides);
      all = next;
    }
  }
  return all;
}

/** How likely each number of wishes is on a day with `mean` of them, the last one for all above. */
function wishes(mean, most) {
  const out = [];
  let p = Math.exp(-mean);
  for (let n = 0; n < most; n += 1) { out.push(p); p *= mean / (n + 1); }
  return [...out, Math.max(0, 1 - out.reduce((a, b) => a + b, 0))];
}

/**
 * {uses, empty, breaks}: uses on a day, the share of days that end with nothing
 * left, and the chance that it is broken within `days`, when the last charge
 * asks for a d20 and a 1 breaks it. `keep` charges are never touched.
 * The first two are for a wand in use for long; it starts out full.
 */
export function inPlay({ max, regain = null, recharge = 'dawn', cost = 1 }, { wanted = 4, days = 30, keep = 0 } = {}) {
  const size = Math.max(1, Math.trunc(Number(max)) || 1);
  const back = recharge === 'days' ? new Map([[0, 1]]) : regain ? chances(regain) : new Map([[size, 1]]);
  const states = Array.from({ length: size + 1 }, (_, i) => i);
  // For each number of charges in the morning: how the day may end, and the dawn after it.
  const days1 = states.map((now) => {
    const most = Math.max(0, Math.floor((now - keep) / cost));
    const ends = wishes(wanted, most).map((p, n) => ({ p, n, left: now - n * cost }));
    const next = [Array(size + 1).fill(0), Array(size + 1).fill(0)];
    for (const { p, n, left } of ends) {
      const holds = n && left === 0 ? 0.95 : 1;
      for (const [g, q] of back) {
        const to = Math.min(size, left + Math.max(0, g));
        next[0][to] += p * q;
        next[1][to] += p * q * holds;
      }
    }
    return { uses: ends.reduce((t, e) => t + e.p * e.n, 0), empty: ends.reduce((t, e) => t + (e.left === 0 ? e.p : 0), 0), next };
  });
  const after = (state, which) => states.map((to) => state.reduce((t, p, now) => t + p * days1[now].next[which][to], 0));
  const full = states.map((n) => (n === size ? 1 : 0));
  let whole = full;
  for (let i = 0; i < days; i += 1) whole = after(whole, 1);
  let long = full;
  for (let i = 0; i < 300; i += 1) long = after(long, 0);
  const mean = (what) => long.reduce((t, p, now) => t + p * days1[now][what], 0);
  return { uses: mean('uses'), empty: mean('empty'), breaks: 1 - whole.reduce((a, b) => a + b, 0) };
}

const once = (n) => (n < 0.05 ? 'almost never' : n > 0.95 ? 'almost always' : `on ${Math.round(n * 100)} days in 100`);
const round = (n) => String(Math.round(n * 10) / 10);

/**
 * Two short sentences about the charges of an item, or null when there is
 * nothing to work out: no charges, or none that come back with the dawn.
 */
export function chargesSay(effects, { wanted = 4 } = {}) {
  const pool = (effects || []).find((e) => e.type === 'resource' && Number(e.max) > 1 && e.recharge === 'dawn');
  const spend = pool && (effects || []).filter((e) => e.cost?.resource === pool.name && e.cost.amount >= 1);
  if (!spend?.length) return null;
  const cost = Math.min(...spend.map((e) => e.cost.amount));
  const at = { ...pool, cost };
  const now = inPlay(at, { wanted });
  const said = `Wanted about ${wanted} times a day${cost > 1 ? `, at ${cost} charges each` : ''}, it works ${round(now.uses)} times and is empty ${once(now.empty)}.`;
  if (!spend.some((e) => e.lastCharge) || now.breaks < 0.005) return said;
  const kept = inPlay(at, { wanted, keep: 1 });
  const loses = 1 - kept.uses / now.uses;
  return `${said} The last charge may break it: a ${Math.round(now.breaks * 100)}% chance within 30 such days, and none for whoever always keeps one charge${loses >= 0.005 ? ` (${Math.round(loses * 100)}% fewer uses)` : ''}.`;
}

