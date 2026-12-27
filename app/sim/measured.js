/**
 * Which test campaign was played, and which measure read it. Every answer that
 * is kept says both, so that numbers of two campaigns or of two measures never
 * stand side by side as if they were the same.
 *
 * A change of how a fight plays is another campaign. A change of what is counted
 * and how it is weighed is another measure. Kept answers go by this mark alone
 * and not by the version of the app, so whoever moves an answer must move the
 * mark: the pinned hashes in tests/test_written_campaign.py turn red.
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

/** The written campaign (written.js, data/test-campaign.json), by its id. A change that moves any answer of it is a new id, or a measure more. */
export const WRITTEN = 'written-1';

/**
 * Each campaign with a measure number of its own, how far off is still level,
 * and how much nearer is more than the dice. MEASURE_VERSION is that of the first
 * campaign only: the store of answers, the notice and the "plays like" vectors go by it.
 */
const CAMPAIGNS = new Map([
  [CAMPAIGN, { measure: MEASURE_VERSION, band: 0.10, deadband: 0.02 }],
  [WRITTEN, { measure: 1, band: 0.05, deadband: 0.005 }],
]);
/** A campaign of the DM's own (owncampaign.js): 'own' and a fingerprint, and never its name. It is played and read as the written one is. */
const OWN = /^own-[a-z0-9]+$/;

/** A campaign, its id, or nothing for the first: its id. */
export const idOf = (campaign) => campaign?.id ?? (campaign || CAMPAIGN);
/** Is it played by written.js? */
export const isWritten = (campaign) => idOf(campaign) !== CAMPAIGN;
/** { measure, band, deadband } of a campaign, or null when none of that id is known. */
export const rulesFor = (campaign) => CAMPAIGNS.get(idOf(campaign)) || (OWN.test(idOf(campaign)) ? CAMPAIGNS.get(WRITTEN) : null);

/** What an answer, and a subclass balanced by it, carries. */
export const MEASURED_BY = Object.freeze({ campaign: CAMPAIGN, measure: MEASURE_VERSION });
export function byOf(campaign) {
  if (!isWritten(campaign)) return MEASURED_BY;
  const rules = rulesFor(campaign);
  if (!rules) throw new Error('This test campaign has no known id, so its answers could not be told from others.');
  return { campaign: idOf(campaign), measure: rules.measure };
}
/** The same in one word, for a key: c1m4, cwritten-1m1. */
export const markOf = (campaign) => markOfBy(byOf(campaign));
/** The mark of an answer by what it says of itself. One that says nothing is of the first campaign. */
export const markOfBy = (by) => { const { campaign, measure } = by || MEASURED_BY; return `c${campaign}m${measure}`; };

/** Does this key of a kept answer begin with a mark that is still in use? One without a mark, or of an older measure, does not. */
export function isCurrentKey(key) {
  const [, id, measure] = /^c(.+?)m(\d+)-/.exec(String(key)) || [];
  return Boolean(id) && rulesFor(id === String(CAMPAIGN) ? CAMPAIGN : id)?.measure === Number(measure);
}

/** The first campaign's band is that of every answer that says none: those kept before there was a second. */
export const bandOf = (result) => result?.band ?? rulesFor(CAMPAIGN).band;
