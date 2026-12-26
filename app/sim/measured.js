/**
 * Which test campaign was played, and which measure read it. Every answer that
 * is kept says both, so that numbers of two campaigns or of two measures never
 * stand side by side as if they were the same.
 *
 * A change of how a fight plays is another campaign. A change of what is counted
 * and how it is weighed is another measure.
 */

/** 1: one hero with three plain allies, levels 1 to 20 (campaign.js). */
export const CAMPAIGN = 1;

/**
 * The measure.
 *   1  bundled subclasses of the rules hid homebrew ones of the same id
 *   2  warlocks never cast with a slot, and hit points from a class feature
 *      were missing
 *   3  toughness was how often the whole party fell. The fight ends when the
 *      hero falls, so an early fall saved the party, and a tough hero came out
 *      weaker. Any action of a feature counted as strength, whatever it did
 *   4  toughness is how often the hero falls. What no fight weighs is named, and
 *      neither side is played with it (fitted.js)
 */
export const MEASURE_VERSION = 4;

/** What an answer, and a subclass balanced by it, carries. */
export const MEASURED_BY = Object.freeze({ campaign: CAMPAIGN, measure: MEASURE_VERSION });
/** The same in one word, for a key. */
export const MARK = `c${CAMPAIGN}m${MEASURE_VERSION}`;
