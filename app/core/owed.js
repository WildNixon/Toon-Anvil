/**
 * Paid for, and not yet given: a spell or the use of a feature that is meant
 * for somebody. It costs nothing until somebody has it, whatever becomes of
 * the page in between, so what it took is written down with the price.
 * Pure: heroes in, heroes out.
 */

import { endConcentration, savesDue } from './engine.js';

const HELD = ['concentration', 'concentrationId', 'concentrationSaves', 'concentrationLast', 'concentrationClock'];
/** How it stands with what somebody holds, to be put back as it was. */
export const heldNow = (hero) => Object.fromEntries(HELD.map((k) => [k, hero[k] ?? null]));

/**
 * Write down what was paid for and is not given yet, in the same save as the
 * price: {act, name, spell | feature, level, took, was, held}. `took` is what
 * tookBy() in casting.js says, or {use, n, of} of a feature. The clock adds
 * `since`, the turn it was cast in, and makes `was` into `late` once that has
 * passed (_waited() in tools/giving.py). It stays on the
 * hero until somebody has it or it was taken back, whatever becomes of the page.
 */
export const owe = (hero, one) => ({ ...hero, toGive: [...(hero.toGive || []).filter((x) => x.act !== one.act), one] });
/** It is given, or for nobody here. */
export function given(hero, act) {
  const left = (hero.toGive || []).filter((x) => x.act !== act);
  return { ...hero, toGive: left.length ? left : null };
}

/** The casting they hold, or the one they may yet say they still have. */
export const head = (rec) => (rec.concentration ? rec.concentrationId || rec.concentration
  : rec.concentrationLast?.held || rec.concentrationLast?.on || null);
/** What they held before a casting that is owed. */
export const before = (one) => one.was || one.late || null;

/** The holds before the one of now, as [[id, does it still count]]: a casting in their
 *  place is not given yet. One that does not count may come back. behind() in giving.py. */
export function behind(hero) {
  const owed = new Map((Array.isArray(hero.toGive) ? hero.toGive : []).filter((x) => x?.held && before(x)).map((x) => [x.held, x]));
  const out = [];
  let at = head(hero);
  let counts = Boolean(hero.concentration);
  while (owed.has(at)) {
    const one = owed.get(at);
    owed.delete(at);
    at = head(before(one));
    counts &&= Boolean(one.was?.concentration);
    if (at) out.push([at, counts]);
  }
  return out;
}
/** Those of them that only wait to end. */
export const waiting = (hero) => behind(hero).filter(([, counts]) => counts).map(([id]) => id);

/** The line for the spell that a casting ends. Only told once that is certain. */
export const nowOver = (one) => (one?.was?.concentration
  ? [{ type: 'concentration_broken', payload: { spell: one.was.concentration, why: 'cast', to: one.name } }] : []);

/**
 * What they hold, `rec`, without this casting: what was before it. That has
 * ended when the turn had passed, or by whatever else has ended the casting
 * since, and then they can say that they still have it.
 */
function undone(rec, one) {
  if (!one.held || head(rec) !== one.held) return rec;
  const now = { ...rec, ...heldNow(before(one) || {}) };
  // A hit since then asks its save all the same.
  const due = [...savesDue(now), ...savesDue(rec)];
  if (due.length && now.concentration) now.concentrationSaves = { on: now.concentration, due };
  const { id, on, due: _, held, why, ...more } = (!rec.concentration && rec.concentrationLast) || {};
  if (!now.concentration || (one.was && (!why || why === 'let go'))) return now;
  return (one.was ? endConcentration(now, why, more) : endConcentration(now, 'cast', { to: one.name })).hero;
}

/** Nobody got it: exactly what it took goes back. {hero, back}; `back` is null when that was done already. */
export function giveBack(hero, act) {
  const one = (hero.toGive || []).find((x) => x.act === act);
  if (!one) return { hero, back: null };
  const now = undone(given(hero, act), one);
  // One cast after it stood on this one, and stands on what was before it now.
  now.toGive = now.toGive?.map((x) => (x.was ? { ...x, was: undone(x.was, one) } : x.late ? { ...x, late: undone(x.late, one) } : x)) || null;
  const { took } = one;
  // A rest since then has given it back, and once is enough.
  if (took?.slot && now.slotState?.[took.slot] > 0) {
    const { [took.slot]: used, ...others } = now.slotState;
    now.slotState = used > 1 ? { ...now.slotState, [took.slot]: used - 1 } : others;
  }
  if (took?.pact) now.pactUsed = Math.max(0, (now.pactUsed || 0) - 1);
  if (took?.use && Number.isFinite(now.resourceState?.[took.use])) {
    now.resourceState = { ...now.resourceState, [took.use]: Math.min(took.of ?? Infinity, now.resourceState[took.use] + took.n) };
  }
  if (took?.turn && now.slotTurn?.turn === took.turn.turn) {
    const spells = [...(now.slotTurn.spells || [])];
    const at = spells.lastIndexOf(took.turn.spell);
    if (at >= 0) spells.splice(at, 1);
    now.slotTurn = spells.length ? { ...now.slotTurn, spells } : null;
  }
  for (const thing of took?.things || []) {
    const pack = now.inventory || [];
    now.inventory = pack.some((e) => e.id === thing.id)
      ? pack.map((e) => (e.id === thing.id ? { ...e, qty: (Number(e.qty) || 1) + thing.qty } : e)) : [...pack, thing];
  }
  // Only while nothing else has happened to it since.
  const { ended } = took || {};
  if (ended && !now.concentration && now.concentrationLast?.id === ended.last) Object.assign(now, ended.held);
  return { hero: now, back: one };
}
