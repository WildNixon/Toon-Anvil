/**
 * A standing in words: "Friendly (+3)". One place, so that the Deck, the
 * World book, the Story and a player's phone all say the same. The steps are
 * the ones a shop charges by, REPUTE in modes/shop/pricing.js.
 */

import { clampRepute, repute } from '../modes/shop/pricing.js';

/** The step alone: 'Hostile', 'Unfriendly', 'Neutral', 'Friendly' or 'Revered'. */
export const standingStep = (n) => repute(n).label;

/** The step and the number it is worked out from: 'Neutral (0)', 'Hostile (-7)'. */
export function standingWords(n) {
  const at = clampRepute(n);
  return `${standingStep(at)} (${at > 0 ? '+' : ''}${at})`;
}

/** Which colour goes with the word: 'ok' from Friendly up, 'bad' from Unfriendly down. */
export const standingTone = (n) => ({ hostile: 'bad', unfriendly: 'bad', friendly: 'ok', revered: 'ok' }[repute(n).id] || '');
