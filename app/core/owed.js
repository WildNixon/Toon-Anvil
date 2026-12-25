/**
 * Paid for, and not yet given: a spell or the use of a feature that is meant
 * for somebody. It costs nothing until somebody has it, whatever becomes of
 * the page in between, so what it took is written down with the price.
 * Pure: heroes in, heroes out.
 */

const HELD = ['concentration', 'concentrationId', 'concentrationSaves', 'concentrationLast', 'concentrationClock'];
/** How it stands with what somebody holds, to be put back as it was. */
export const heldNow = (hero) => Object.fromEntries(HELD.map((k) => [k, hero[k] ?? null]));

/** What payFor() in spellcast.js took: {slot: level}, {pact: true}, {use, n, of}, or null for nothing. `of` is all there are. */
export const priceOf = (how, { patch, level }, d) => (how.pool
  ? { use: how.pool, n: 1, of: d.resources.find((r) => r.name === how.pool)?.max }
  : 'pactUsed' in patch ? { pact: true } : patch.slotState ? { slot: level } : null);

/**
 * Write down what was paid for and is not given yet, in the same save as the
 * price: {act, name, spell | feature, level, took, was, held}. The clock adds
 * `since`, the turn it was cast in (_waited() in tools/giving.py). It stays on the
 * hero until somebody has it or it was taken back, whatever becomes of the page.
 */
export const owe = (hero, one) => ({ ...hero, toGive: [...(hero.toGive || []).filter((x) => x.act !== one.act), one] });
/** It is given, or for nobody here. */
export function given(hero, act) {
  const left = (hero.toGive || []).filter((x) => x.act !== act);
  return { ...hero, toGive: left.length ? left : null };
}

/** The holds that only wait to end, by id: a casting in their place is not given yet. waiting() in giving.py. */
export function waiting(hero) {
  const owed = new Map((Array.isArray(hero.toGive) ? hero.toGive : []).filter((x) => x?.held && x.was).map((x) => [x.held, x.was]));
  const out = [];
  let at = hero.concentration ? hero.concentrationId : null;
  while (owed.has(at)) {
    const was = owed.get(at);
    owed.delete(at);
    at = was.concentrationId || was.concentration;
    if (at) out.push(at);
  }
  return out;
}

/** The line for the spell that a casting ends. Only told once that is certain. */
export const nowOver = (one) => (one?.was?.concentration
  ? [{ type: 'concentration_broken', payload: { spell: one.was.concentration, why: 'cast', to: one.name } }] : []);

/** Nobody got it: exactly what it took goes back. {hero, back}; `back` is null when that was done already. */
export function giveBack(hero, act) {
  const one = (hero.toGive || []).find((x) => x.act === act);
  if (!one) return { hero, back: null };
  const now = given(hero, act);
  const { took, was, held } = one;
  // A rest since then has given it back, and once is enough.
  if (took?.slot && now.slotState?.[took.slot] > 0) {
    const { [took.slot]: used, ...others } = now.slotState;
    now.slotState = used > 1 ? { ...now.slotState, [took.slot]: used - 1 } : others;
  }
  if (took?.pact) now.pactUsed = Math.max(0, (now.pactUsed || 0) - 1);
  if (took?.use && Number.isFinite(now.resourceState?.[took.use])) {
    now.resourceState = { ...now.resourceState, [took.use]: Math.min(took.of ?? Infinity, now.resourceState[took.use] + took.n) };
  }
  // Without `was` the spell before it has ended for good: it waited too long.
  if (held && now.concentrationId === held) Object.assign(now, was || heldNow({}));
  return { hero: now, back: one };
}
