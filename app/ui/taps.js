/** One press is one press: for the buttons where a second would count again. */

/**
 * A thumb that bounces is one tap, not two slots. `secondTap` is true for a tap
 * on the same thing within half a second, or while the first is being saved.
 */
const BOUNCE_MS = 450;
const lastTap = new Map();
const saving = new Set();
export function secondTap(what) {
  const now = performance.now();
  if (saving.has(what) || now - (lastTap.get(what) ?? -BOUNCE_MS) < BOUNCE_MS) return true;
  lastTap.set(what, now);
  return false;
}
/** Something was asked and answered since: the next tap is a new one. */
export const newTap = (what) => lastTap.delete(what);
/** It is done only now: a thumb that is still bouncing is no new tap. */
export const tapped = (what) => lastTap.set(what, performance.now());
/** Tapped again, later than a bounce, while the first is on its way. */
export const stillBusy = (what) => saving.has(what) && performance.now() - (lastTap.get(what) ?? 0) >= BOUNCE_MS;
/** Run `fn` with every other tap on `what` turned away until it is done. */
export async function oneAtATime(what, fn) {
  if (saving.has(what)) return null;
  saving.add(what);
  try { return await fn(); } finally { saving.delete(what); }
}
