/**
 * Font of Magic: a sorcerer's points become spell slots, and slots become
 * points. Pure: each answer holds the hero as they are afterwards, and a
 * refusal the hero as they were.
 *
 * A made slot is one more slot of its level, also when none of that level is
 * spent. It is kept in `hero.madeSlots`, { "<level>": n }; derive() counts it
 * with the others, and longRest() takes it away.
 */

import { pactLeft, useSlot } from './engine.js';

const POOL = 'Sorcery Points';

/** What a slot costs to make, and the least SORCERER level that can. */
export const MADE = { 1: { cost: 2, min: 2 }, 2: { cost: 3, min: 3 }, 3: { cost: 5, min: 5 }, 4: { cost: 6, min: 7 }, 5: { cost: 7, min: 9 } };

const poolOf = (d) => (d.resources || []).find((r) => r.name === POOL);
const sorcererLevel = (hero) => (hero.classes || []).reduce((n, c) => (String(c.class).toLowerCase() === 'sorcerer' ? n + c.level : n), 0);
const withPoints = (hero, points) => ({ ...hero, resourceState: { ...(hero.resourceState || {}), [POOL]: points } });

/** Give up a slot: { ok, reason, hero, gained, lost }. `lost` is what the pool has no room for. */
export function pointsFromSlot(hero, d, level, { pact = false } = {}) {
  const did = { from: 'slot', level, pact };
  const no = (reason) => ({ ...did, ok: false, reason, hero, gained: 0, lost: 0 });
  const pool = poolOf(d);
  if (!pool) return no('no points');
  const sc = d.spellcasting;
  const there = pact ? pactLeft(sc) > 0 && sc.pact.lvl === level : Boolean(sc) && !useSlot(hero, d, level, { pact: false }).error;
  if (!there) return no('no slot');
  const gained = Math.min(level, pool.max - pool.current);
  if (gained <= 0) return no('full');
  const { events, ...spent } = useSlot(hero, d, level, { pact });
  return { ...did, ok: true, reason: null, hero: withPoints({ ...hero, ...spent }, pool.current + gained), gained, lost: level - gained };
}

/** Make a slot out of points: { ok, reason, hero, cost }. */
export function slotFromPoints(hero, d, level) {
  const made = Object.hasOwn(MADE, level) ? MADE[level] : null;
  const did = { from: 'points', level, cost: made?.cost ?? null };
  const no = (reason) => ({ ...did, ok: false, reason, hero });
  const pool = poolOf(d);
  if (!pool) return no('no points');
  if (!made || sorcererLevel(hero) < made.min) return no('level');
  if (pool.current < made.cost) return no('points');
  const had = d.spellcasting?.made || {};
  return { ...did, ok: true, reason: null,
    hero: { ...withPoints(hero, pool.current - made.cost), madeSlots: { ...had, [level]: (had[level] || 0) + 1 } } };
}

/**
 * Everything the sheet offers, what cannot be done included and why:
 * [{ do: 'to points' | 'to slot', level, pact, ok, reason, gained, lost, cost }].
 * Empty for who has no Sorcery Points.
 */
export function fontOffers(hero, d) {
  if (!poolOf(d)) return [];
  const sc = d.spellcasting;
  const up = (level, pact) => {
    const { ok, reason, gained, lost } = pointsFromSlot(hero, d, level, { pact });
    return { do: 'to points', level, pact, ok, reason, gained, lost, cost: null };
  };
  const down = (level) => {
    const { ok, reason, cost } = slotFromPoints(hero, d, level);
    return { do: 'to slot', level, pact: false, ok, reason, gained: 0, lost: 0, cost };
  };
  return [...(sc?.slots || []).flatMap((max, i) => (max > 0 ? [up(i + 1, false)] : [])),
    ...(sc?.pact ? [up(sc.pact.lvl, true)] : []),
    ...Object.keys(MADE).map((level) => down(Number(level)))];
}

/**
 * The Story's line of a conversion. `did` is what pointsFromSlot() or
 * slotFromPoints() answered, or the offer that was taken.
 */
export function fontEvent(hero, did) {
  const from = did.from || (did.do === 'to slot' ? 'points' : 'slot');
  return { type: 'magic_converted', characterId: hero.id,
    payload: { from, level: did.level, points: from === 'slot' ? did.gained : did.cost, ...(from === 'slot' && did.pact ? { pact: true } : {}) } };
}
