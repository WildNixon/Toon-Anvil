/**
 * Who the party is.
 *
 * A computer keeps every hero that was ever made on it, and the numbers on the
 * DM's screens (how hard a fight is, the chances at a check) are about the ones
 * who play. Those are: who has a seat, when a table is open, and who belongs to
 * this campaign. A hero says so in `campaignId`, which is chosen in Build or
 * with "They play here". A hero of no campaign plays in any, until the DM says
 * "Not in this campaign": then their id is in `campaign.aside`, which is the
 * DM's alone (redact_campaign sends the fields it names and no other).
 */

import * as session from './session.js';

const list = (x) => (Array.isArray(x) ? x : []);

let told = null;
/** The campaign the DM's screen is at, for a place that has none at hand. */
export const partyIs = (campaign) => { told = campaign || null; };

/** The heroes that somebody at the open table plays, by id. */
export const seatedNow = () => new Set((session.isOpen() ? list(session.current()?.profiles) : []).filter((p) => p?.role === 'player').flatMap((p) => list(p.characterIds)));

/** { party, others } out of all the heroes there are. Nobody in it is broken. */
export function partyOf(characters, campaign, seated = seatedNow()) {
  const all = list(characters).filter((h) => h && !h._error);
  const aside = new Set(list(campaign?.aside));
  const ours = (h) => Boolean(campaign) && h.campaignId === campaign.id;
  const plays = (h) => seated.has(h.id) || (!aside.has(h.id) && (ours(h) || (!h.campaignId && !seated.size) || !campaign));
  return { party: all.filter(plays), others: all.filter((h) => !plays(h)) };
}
/** The same, when a number has to come out: with nobody in it, all there are. */
export function partyNow(characters, campaign = told, seated = seatedNow()) {
  const { party, others } = partyOf(characters, campaign, seated);
  return party.length ? party : others;
}
