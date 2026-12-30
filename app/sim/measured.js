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

import NUMBERS from './scales/subclass-numbers.js';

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
 * Its measure. No version of the app that went out had measure 1.
 *   1  friends gained nothing but healing and conditions, half of what foes do was not read, and
 *      nobody carried the arms and armour a subclass trains them with
 *   2  help for friends is played, and only what came of it is counted (friends.js); foes are read in
 *      full (foes.js); what a hero is trained with is carried where it is better (hero.js)
 *   3  an aura of advantage on saves counts for the hero too, when it says so. What comes of itself after a hit or
 *      a kill, prices of extra dice and stances of a minute are played, which only homebrew has. Of what one pool pays for,
 *      and of what could follow one hit, the hero takes the best. No standard hero moved
 */
const WRITTEN_MEASURE = 3;

/** 0.0512 -> "5": how many points off, without a sign. Beside a `band` it is on the same side of it as the number is: "5.1", for "5" would stand in both groups. */
export function inPoints(n, band = null) {
  const x = Math.abs(n) * 100;
  const edge = band === null ? null : band * 100;
  if (edge === null || Math.round(x) !== Math.round(edge) || Math.abs(x - edge) < 1e-9) return String(Math.round(x));
  const d = [1, 2, 3, 4].find((k) => (Number(x.toFixed(k)) > edge) === (x > edge)) || 4;
  return x.toFixed(d);
}

/** The one the app measures in: the list, the bench, the printed page and the guide. The first is kept for the answers it gave. */
export const STANDARD = WRITTEN;

/**
 * Each campaign with a measure number of its own. Its bands stand in one place
 * alone, scales/subclass-numbers.js, which tools/scales.mjs writes: `band`, how
 * far off is still level; `deadband`, how much nearer is more than the dice;
 * `any` and `alike`, the band between two classes and between a class and the one
 * that is clearly closest to it (apartOf() in across.js).
 * A band that moves changes words and which change is offered, so it is a
 * measure more once answers are kept. MEASURE_VERSION is that of the first
 * campaign only: the store of answers, the notice and the "plays like" vectors go by it.
 */
const CAMPAIGNS = new Map([
  [CAMPAIGN, { measure: MEASURE_VERSION, ...bandsOf(CAMPAIGN) }],
  [WRITTEN, { measure: WRITTEN_MEASURE, ...bandsOf(WRITTEN) }],
]);
function bandsOf(id) { const { band, deadband, any, alike } = NUMBERS.campaigns[id]; return { band, deadband, any, alike }; }
/** A campaign of the DM's own (owncampaign.js): 'own' and a fingerprint, and never its name. It is played and read as the written one is. */
const OWN = /^own-[a-z0-9]+$/;

/** A campaign, its id, or nothing for the first: its id. */
export const idOf = (campaign) => campaign?.id ?? (campaign || CAMPAIGN);
/** Is it played by written.js? */
export const isWritten = (campaign) => idOf(campaign) !== CAMPAIGN;
/** { measure, band, deadband, any, alike } of a campaign, or null when none of that id is known. */
export const rulesFor = (campaign) => CAMPAIGNS.get(idOf(campaign)) || (OWN.test(idOf(campaign)) ? CAMPAIGNS.get(WRITTEN) : null);

/** What an answer, and a subclass balanced by it, carries. */
export const MEASURED_BY = Object.freeze({ campaign: CAMPAIGN, measure: MEASURE_VERSION });
export function byOf(campaign) {
  if (!isWritten(campaign)) return MEASURED_BY;
  const rules = rulesFor(campaign);
  if (!rules) throw new Error('This test campaign has no known id, so its answers could not be told from others.');
  return { campaign: idOf(campaign), measure: rules.measure };
}
/** The same in one word, for a key: c1m4, cwritten-1m2. */
export const markOf = (campaign) => markOfBy(byOf(campaign));
/** The mark of an answer by what it says of itself. One that says nothing is of the first campaign. */
export const markOfBy = (by) => { const { campaign, measure } = by || MEASURED_BY; return `c${campaign}m${measure}`; };

/** The campaign and the measure in the key of a kept answer, or null: one without a mark, or of a campaign nobody knows here. */
export function byOfKey(key) {
  const [, id, measure] = /^c(.+?)m(\d+)-/.exec(String(key)) || [];
  const campaign = id === String(CAMPAIGN) ? CAMPAIGN : id;
  return id && rulesFor(campaign) ? { campaign, measure: Number(measure) } : null;
}
/** Is this of a measure that its campaign had before the one of today? */
export const isOlder = (by) => by.measure < rulesFor(by.campaign).measure;
/**
 * Is an answer under this key kept? One of today's measure is, and one of an older
 * measure of a written campaign as well: it is shown as old, and nobody has to
 * measure it again. Of the first campaign only its last measure is.
 */
export function isKeptKey(key) {
  const by = byOfKey(key);
  return Boolean(by) && (isOlder(by) ? isWritten(by.campaign) && by.measure > 0 : by.measure === rulesFor(by.campaign).measure);
}
/** The marks under which an older answer than one of this campaign may be kept, the newest first. The first campaign is older than any other, and has none. */
export function olderMarks(campaign) {
  if (!isWritten(campaign)) return [];
  const { campaign: id, measure } = byOf(campaign);
  return [...Array.from({ length: measure - 1 }, (_, i) => markOfBy({ campaign: id, measure: measure - 1 - i })), markOf(null)];
}

/** What the screen calls the campaign of an answer, by its `by`. One that says nothing is of the first. */
export const nameOf = (by) => { const id = by?.campaign ?? CAMPAIGN; return id === CAMPAIGN ? 'the first test campaign' : id === WRITTEN ? 'the standard test campaign' : 'your own test campaign'; };
/** The same of an answer that may be of an older measure, which it says then. */
export const oldNameOf = (by) => `${nameOf(by)}${by && isOlder(by) ? `, measure ${by.measure}` : ''}`;
/** The same with its id and its measure, for a page that is kept and read later. */
export const namedBy = (by) => `${nameOf(by)} (${by?.campaign ?? CAMPAIGN}, measure ${by?.measure ?? MEASURE_VERSION})`;

/** The first campaign's band is that of every answer that says none: those kept before there was a second. */
export const bandOf = (result) => result?.band ?? rulesFor(CAMPAIGN).band;
