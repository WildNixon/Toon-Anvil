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

/* ---------- the fight's clock ---------- */

export const running = (f) => Boolean(f?.started && f.fightId && f.combatants?.length);
const now = (f) => [Math.max(1, whole(f.round)), whole(f.turn)];
/** Where in the order: a row's id, or "hero:" and the hero's. -1 for nobody. */
export const rowAt = (f, who) => (who ? f.combatants.findIndex((c) => c.id === who
  || (c.characterId && `hero:${c.characterId}` === who)) : -1);
function place(f, ends) {
  const at = rowAt(f, ends.of);
  // Whoever it was timed by has left. Their place in the order stays.
  return at >= 0 ? at : Math.min(whole(ends.place), f.combatants.length);
}

/** Is that moment of the fight behind us? */
export function past(f, ends) {
  const [r, t] = now(f);
  const i = place(f, ends);
  return r > ends.round || (r === ends.round && (ends.when === 'end' ? t > i : t >= i));
}

export function roundsLeft(f, ends) {
  const [r, t] = now(f);
  const i = place(f, ends);
  return Math.max(0, ends.round - r + (t < i || (t === i && ends.when === 'end') ? 1 : 0));
}
