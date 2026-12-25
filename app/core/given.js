/**
 * What others laid on a creature: which of it counts now, and how long it has.
 *
 * The entries are written by the server (tools/giving.py, which says what is in
 * one) or, without one, by core/giving.js. derive() takes their rules in with
 * every other source, so there is no second place where AC is added up.
 */

const whole = (n) => Math.max(0, Math.trunc(Number(n)) || 0);
const stronger = (a, b) => (whole(a.level) - whole(b.level)) || (whole(a.amount) - whole(b.amount));

/** Those that count: the same one twice does not add up. The stronger counts, and of two alike the later. */
export function counting(effects) {
  const best = new Map();
  for (const e of effects || []) {
    if (e && !e.over && (!best.has(e.key) || stronger(e, best.get(e.key)) >= 0)) best.set(e.key, e);
  }
  return [...best.values()];
}

/** The entries of it by one name, as what `derive` collects from. */
export const asFeatures = (effects) => counting(effects).map((e) => ({ id: `given:${e.id}`, name: e.name, given: e,
  effects: (e.rules || []).map((r) => (e.one ? { ...r, one: true } : r)) }));

/** The effects that bring a condition. */
export const bringing = (effects, condition) => counting(effects)
  .filter((e) => (e.rules || []).some((r) => r.type === 'condition' && r.condition === condition));
