/**
 * Market arithmetic, pure - the one place a price is computed.
 *
 * The region's price dial (set on the DM's Deck), the shopkeeper's attitude
 * (haggled at the counter) and what the shop thinks of the party (the DM's
 * dial on the shop) meet here, and ONLY here: the displayed price, the
 * affordability check, the purse debit and the sell-back all call these
 * functions, so the number on the label is always the number that leaves the
 * purse.
 *
 * The dial cuts both ways on purpose: cheap regions buy low AND sell low.
 * Hauling goods from a x0.5 backwater to a x2.0 boomtown is caravan
 * gameplay under dials the DM controls, not an exploit.
 */

export const clampMod = (m) => Math.min(2, Math.max(0.5, Number(m) || 1));

/**
 * A price somebody would chalk on a board. Under a gold piece it is counted
 * in coppers, under ten in silvers, and from there in two figures: 13 GP,
 * 740 GP, 5,800 GP. No price in the book is changed by this; "13 GP, 5 SP,
 * 6 CP" for a forgery kit is.
 */
export function tidy(cp) {
  const n = Math.max(0, Math.round(Number(cp) || 0));
  if (n < 100) return n;
  if (n < 1000) return Math.round(n / 10) * 10;
  const step = 10 ** (Math.floor(Math.log10(n)) - 1);
  return Math.round(n / step) * step;
}

/**
 * A price in the coin people count in. Gold is the largest: a suit of plate
 * is "1,500 GP" on a price list, never "150 PP". A purse is another matter,
 * and is still said coin by coin by fromCopper.
 */
export function asPrice(cp) {
  let left = Math.max(0, Math.round(Number(cp) || 0));
  const parts = [];
  for (const [coin, mult] of [['GP', 100], ['SP', 10], ['CP', 1]]) {
    const n = Math.floor(left / mult);
    if (n > 0) { parts.push(`${n.toLocaleString('en-US')} ${coin}`); left -= n * mult; }
  }
  return parts.length ? parts.join(', ') : '0 CP';
}

/* ------------------------------------------------------------------ */
/* what a shop thinks of the party                                     */
/* ------------------------------------------------------------------ */

/** The same scale a faction's standing has, so one can follow the other. */
export const REPUTE_MIN = -10;
export const REPUTE_MAX = 10;
/** A number or none: "3" in a file is text, and stands nowhere, as the server reads it. */
export const clampRepute = (n) => (Number.isFinite(n)
  ? Math.min(REPUTE_MAX, Math.max(REPUTE_MIN, Math.round(n))) + 0 : 0);

/**
 * The steps of a standing, lowest first. `mod` multiplies every price; a
 * shop that will not `sells` turns the party away; `haggles` says whether
 * the keeper will hear an offer at all; `reserve` opens what is kept under
 * the counter for friends, and `asks` is what it says of the price alone.
 */
export const REPUTE = [
  { id: 'hostile', label: 'Hostile', upTo: -6, mod: 1.25, sells: false, haggles: false, reserve: false,
    says: 'will not serve you' },
  { id: 'unfriendly', label: 'Unfriendly', upTo: -2, mod: 1.1, sells: true, haggles: false, reserve: false,
    says: 'charges you a tenth more and will not haggle' },
  { id: 'neutral', label: 'Neutral', upTo: 1, mod: 1, sells: true, haggles: true, reserve: false,
    says: 'asks the usual price' },
  { id: 'friendly', label: 'Friendly', upTo: 5, mod: 0.95, sells: true, haggles: true, reserve: true,
    asks: 'takes a twentieth off', says: 'takes a twentieth off and shows what is kept under the counter' },
  { id: 'revered', label: 'Revered', upTo: REPUTE_MAX, mod: 0.9, sells: true, haggles: true, reserve: true,
    asks: 'takes a tenth off', says: 'takes a tenth off and shows what is kept under the counter' },
];

/** The step a standing stands on. No standing at all is neutral. */
export function repute(standing) {
  const n = clampRepute(standing);
  return REPUTE.find((r) => n <= r.upTo) || REPUTE[REPUTE.length - 1];
}

/* ------------------------------------------------------------------ */

/**
 * What one unit costs at the counter, in copper. Never below 1.
 * `standing` is the shop's regard for the party, -10 to 10; `demand` is how
 * much dearer the thing is for being bought up (demandFor in market.js).
 */
export function unitPrice(baseCp, attitude = 0, regionMod = 1, standing = 0, demand = 1) {
  return Math.max(1, tidy(
    (baseCp || 0) * clampMod(regionMod) * (1 - attitude / 100) * repute(standing).mod * demand,
  ));
}

/** What the shop pays for a thing back, in copper. Never negative. */
export function sellBack(costCp, regionMod = 1) {
  return Math.max(0, Math.floor(((costCp || 0) / 2) * clampMod(regionMod)));
}

/**
 * What a shop gives for a thing in a pack. A gem or a painting fetches all it
 * is worth, anything else half (SRD), scaled by where the party stands: a
 * cheap region buys cheap too. What a thing cost is what was paid for it, so
 * no shop ever gives more than that back.
 */
export const offerFor = (item, regionMod = 1) => sellBack(item.valueGp ? item.valueGp * 200 : item.costCp, regionMod);

/* ------------------------------------------------------------------ */
/* haggling, as far as the DM lets it go                               */
/* ------------------------------------------------------------------ */

/** What a shop allows when the DM has said nothing. The DC is the Influence action's usual one. */
export const HAGGLE = { on: true, tries: 3, most: 20, dc: 15 };
export const HAGGLE_MOST = 30;
export const HAGGLE_TRIES = 10;
export const HAGGLE_DC = [5, 30];
/** A loss never leaves anybody more than this much dearer. */
export const HAGGLE_LOWEST = -15;

/** The DM's limits on one shop, made whole and kept within bounds. */
export function haggleRules(shop) {
  const h = shop?.haggle || {};
  const within = (n, lo, hi, or) => (Number.isFinite(Number(n)) && n !== null && n !== ''
    ? Math.min(hi, Math.max(lo, Math.round(Number(n)))) : or);
  return {
    on: h.on !== false,
    tries: within(h.tries, 1, HAGGLE_TRIES, HAGGLE.tries),
    most: within(h.most, 0, HAGGLE_MOST, HAGGLE.most),
    dc: within(h.dc, ...HAGGLE_DC, HAGGLE.dc),
  };
}

/**
 * Where one more try leaves the keeper's attitude. A win takes five off the
 * price and one more for every five on the die; a loss puts five on,
 * and ten when it was a threat. Neither goes past what the DM allows, and
 * a loss never past fifteen dearer.
 */
export function haggled(now, won, nat, most = HAGGLE.most, way = 'persuasion') {
  const next = won ? now + 5 + Math.floor((nat || 0) / 5) : now - (way === 'intimidation' ? 10 : 5);
  return Math.min(most, Math.max(HAGGLE_LOWEST, next));
}
