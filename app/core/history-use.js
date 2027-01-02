/**
 * WHAT A KEPT LINE OF THE HISTORY IS GOOD FOR TONIGHT: on which regions it stands,
 * the quest it becomes, and what it may change of the campaign. The buttons are
 * in modes/dm/region-history.js, and the line itself is core/world-history.js.
 *
 * ON WHICH REGION is read from the ids the line was kept with, so a line that was
 * kept before this was written stands on its region too. Nothing of it is written on
 * the page where a player's copy could have it. A war between two factions names
 * no region: it stands on those the two hold.
 *
 * WHAT IT MAY CHANGE is an offer, as a move of a faction is (core/moves.js), and
 * never happens by itself. What was done is a list of its own, and each can be
 * taken back:
 *
 *   campaign.worldHistory.did = [{ id, page, line, day, e }]      e is the effect as it was done
 *
 * The next turn of the factions empties the list of theirs, and not this one. No
 * player is sent it: see worldHistory in tools/table.py. A tie that is written here
 * has `past: true`, and the history does not read it back as how the two stand today.
 */

import { changeCampaign } from './campaign.js';
import { db } from './db.js';
import { calendarOf, dateOf } from './calendar.js';
import { doOne, undoOne } from './moves.js';
import { longHash, newPage, newPart, partsOf } from './pages.js';
import { questStart } from './quests.js';
import { isObject, plainLinks } from './store.js';
import { lineOf } from './timeline.js';
import { askedOf } from './world-history.js';

const list = (v) => (Array.isArray(v) ? v : []);
const LATELY = 10;             // years: what is older has no say in what bread costs now
const DEAR = { 'failed harvest': 0.1, hunger: 0.2, siege: 0.2, taking: 0.2, sickness: 0.1, 'trade cut': 0.1 };
const FOES = new Set(['war', 'peace']);

const idsOf = (page) => {
  const h = page?.fromHistory;
  return isObject(h) && h.mine === true ? [...new Set([h.subject, h.other, ...list(h.who)].filter((id) => typeof id === 'string' && id))] : [];
};

/** The ids of the regions a kept line stands on. */
export function regionsIn(page, campaign) {
  const ids = idsOf(page);
  const regions = list(campaign?.regions).filter((r) => isObject(r) && r.id);
  const named = regions.filter((r) => ids.includes(r.id));
  return (named.length ? named : regions.filter((r) => r.heldBy && ids.includes(r.heldBy))).map((r) => r.id);
}

/** What was kept of a region's past, the latest first. */
export const pastOf = (campaign, pages, regionId) => pages.filter((p) => !p._error && lineOf(p) && regionsIn(p, campaign).includes(regionId))
  .sort((a, b) => (Number(b.year) || 0) - (Number(a.year) || 0) || String(a.id).localeCompare(String(b.id)));

/** What of a line may be said to players: nothing that stands in a part which is only for the DM. */
export const toldOf = (page) => plainLinks(lineOf({ ...page, parts: partsOf(page).filter((p) => p.who === 'party') }));

/** "Year 641", or nothing where the page has only loose words. */
export const yearWords = (page) => (Number.isInteger(page.year) ? `Year ${page.year}` : '');

const pageId = (campaign, page, what) => `pg-${longHash([campaign.id, page.id, what].join('\n'))}`;
export const questIdOf = (campaign, page) => pageId(campaign, page, 'quest');

/** Write it down as a quest of the region `at`: a rumour, hidden, all of it for the DM. Under an id that is always the same, so it is written once and never over the DM's words. */
export async function questOf(campaign, page, at = null) {
  const line = plainLinks(lineOf(page));
  const why = list(page.fromHistory?.why).filter((w) => typeof w === 'string' && w !== 'by chance');
  const stands = regionsIn(page, campaign);
  const regionId = [at, page.fromHistory?.subject].find((id) => stands.includes(id)) || stands[0] || null;
  const { record } = await db.add('pages', { ...newPage({ campaignId: campaign.id, kind: 'quest', name: line.length > 80 ? `${line.slice(0, 77).trimEnd()}...` : line.replace(/\.$/, ''),
    ...questStart(), state: 'rumour', ...(regionId ? { regionId } : {}) }), id: questIdOf(campaign, page),
  parts: [newPart([`${[yearWords(page), line].filter(Boolean).join(': ')}`, ...(why.length ? [`Because: ${why.join(', ')}.`] : []), 'What is left of it today, and who still cares?'].join('\n\n'))] });
  return record;
}

/* ------------------------------------------------------------------ */
/* what it may change                                                  */
/* ------------------------------------------------------------------ */

/** What was changed out of kept lines, the latest first. */
export const didOf = (campaign) => list(campaign?.worldHistory?.did).filter((d) => isObject(d) && typeof d.id === 'string' && isObject(d.e) && typeof d.e.id === 'string');

/** The year of the campaign's today: its calendar's, or the one after the history's last. */
function yearNow(campaign) {
  const cal = calendarOf(campaign);
  if (cal) return dateOf(cal, Number(campaign.day) || 1).year;
  const asked = askedOf(campaign);
  return asked ? asked.ends + 1 : null;
}

const areTied = (a, b) => [[a, b], [b, a]].some(([x, y]) => list(x?.ties).some((t) => t?.to?.kind === 'factions' && t.to.id === y?.id));

/** What a kept line could change and has not: [{ id, e }]. */
export function offersIn(page, campaign) {
  const h = page?.fromHistory;
  if (!isObject(h) || h.mine !== true) return [];
  const done = new Set(didOf(campaign).map((d) => d.id));
  const now = yearNow(campaign);
  const lately = Number.isInteger(page.year) && now !== null && page.year <= now && now - page.year <= LATELY;
  const out = [];
  const region = list(campaign?.regions).find((r) => r?.id === h.subject);
  if (region && Object.hasOwn(DEAR, h.kind) && lately && (Number(region.priceMod) || 1) < 2) out.push({ id: `price:${page.id}`, e: { k: 'price', id: region.id, by: DEAR[h.kind] } });
  const [a, b] = [h.subject, h.other].map((id) => list(campaign?.factions).find((f) => f?.id === id));
  if (FOES.has(h.kind) && a && b && a !== b) {
    if (!areTied(a, b)) out.push({ id: `tie:${page.id}`, e: { k: 'tie', id: a.id, to: b.id, words: 'once fought a war with', feeling: -1, past: true } });
  }
  return out.filter((o) => !done.has(o.id));
}

/** Do one of them, in one save with the note of it. Resolves the campaign as saved. */
export const doOffer = (campaign, page, offer) => changeCampaign(campaign, (c) => {
  if (didOf(c).some((d) => d.id === offer.id)) return;
  // The war and its peace both offer the tie, and another screen may have been first.
  const faction = (id) => list(c.factions).find((f) => f?.id === id);
  if (offer.e.k === 'tie' && areTied(faction(offer.e.id), faction(offer.e.to))) return;
  const e = doOne(c, offer.e, `tie-${longHash(`${c.id}\n${offer.id}`)}`);
  if (!e || (e.k === 'price' && !e.by)) return;
  c.worldHistory = { ...(isObject(c.worldHistory) ? c.worldHistory : {}),
    did: [{ id: offer.id, page: page.id, line: plainLinks(lineOf(page)).slice(0, 300), day: Number(c.day) || 1, e }, ...didOf(c)] };
});

/** Take one back, by as much as it moved. */
export const undoOffer = (campaign, id) => changeCampaign(campaign, (c) => {
  const d = didOf(c).find((x) => x.id === id);
  if (!d) return;
  undoOne(c, d.e);
  const rest = didOf(c).filter((x) => x.id !== id);
  const { did: _did, ...more } = c.worldHistory;
  c.worldHistory = { ...more, ...(rest.length ? { did: rest } : {}) };
});

const nameIn = (rows, id) => list(rows).find((x) => x?.id === id)?.name || 'No name';
const percent = (by) => `${Math.round(Math.abs(by) * 100)}%`;
/** An offer in words, before (`done` false) and after. */
export function offerWords(campaign, e, done) {
  if (e.k === 'price') return done ? `Prices in ${nameIn(campaign.regions, e.id)} went up by ${percent(e.by)}` : `Raise prices in ${nameIn(campaign.regions, e.id)} by ${percent(e.by)}`;
  const both = `${nameIn(campaign.factions, e.id)} and ${nameIn(campaign.factions, e.to)}`;
  return done ? `${both} have a tie: "${e.words}"` : `Tie ${both}: "${e.words}"`;
}

/* ------------------------------------------------------------------ */
/* a line, opened                                                      */
/* ------------------------------------------------------------------ */

const BUILDING = { walls: 'walls', harbour: 'harbour', market: 'market', granary: 'granary', temple: 'temple', academy: 'academy', workshop: 'workshops' };
const isOne = (kind) => /^(\w+) (raised|ruined|mended)$/.exec(kind);
/** The building a line is about, or null: 'temple'. */
export const buildingIn = (e) => { const m = isOne(e.kind); return m && Object.hasOwn(BUILDING, m[1]) ? m[1] : null; };

/** How a building of a region's chief town stands in the last year: { condition, since, why } or null. */
export const standsNow = (town, what) => (what === 'walls' ? town?.walls : list(town?.quarters).find((q) => q.kind === what)) || null;

const AND = (words) => (words.length > 1 ? `${words.slice(0, -1).join(', ')} and ${words.at(-1)}` : words.join(''));
/** The chief town in few words. `yearAt` makes the campaign's year of the engine's. All of it is invented by rule, and it says so. */
export function townWords(town, yearAt) {
  const around = list(town.quarters).filter((q) => q.bearing !== 'the middle' && q.kind !== 'yard');
  const state = (s) => (s.condition === 'in ruin' ? `in ruin since year ${yearAt(s.since)}${s.why ? `, ${s.why}` : ''}` : s.condition === 'raised again' ? `built again in year ${yearAt(s.since)}` : '');
  const torn = [...around.map((q) => [BUILDING[q.kind] ? `the ${BUILDING[q.kind]}` : q.name, q]), ...(town.walls ? [['the walls', town.walls]] : [])].filter(([, s]) => s.condition === 'in ruin').map(([name, s]) => `${name} (${state(s)})`);
  return [around.length ? `An old middle, and round it ${AND(around.map((q) => `${q.name} to the ${q.bearing}`))}.` : 'One small quarter, and nothing round it.',
    town.walls ? '' : 'It has no walls.', torn.length ? `In ruin: ${AND(torn)}.` : ''].filter(Boolean);
}

/** What the place is called that a line becomes, and if it is the ruin or the town. */
export function placeIn(e, town, region) {
  const what = buildingIn(e);
  const now = what && standsNow(town, what);
  return now?.condition === 'in ruin' ? { what: `ruin:${what}`, name: `The ruined ${BUILDING[what]} of ${region.name}` } : { what: 'town', name: `The chief town of ${region.name}` };
}

/** Save it: a hidden place of the region, all of it the DM's. Resolves { page, was }. `was`: it was there already, and nothing is written over it. */
export async function savePlace(campaign, made, region, place, words) {
  const id = `pg-${longHash([campaign.id, 'history', String(made.seed), region.id, place.what].join('\n'))}`;
  const { made: wrote, record } = await db.add('pages', { ...newPage({ campaignId: campaign.id, kind: 'place', name: place.name, regionId: region.id }), id, parts: [newPart(words.join('\n\n'))] });
  return { page: record, was: !wrote };
}

/** A battle as a page of the World book, hidden. As above. */
export async function saveBattle(campaign, made, e, { name, regionId, words }) {
  const id = `pg-${longHash([campaign.id, 'battle', String(made.seed), String(e.at), e.subject, e.other, String(e.says)].join('\n'))}`;
  const { made: wrote, record } = await db.add('pages', { ...newPage({ campaignId: campaign.id, kind: 'lore', name, ...(regionId ? { regionId } : {}) }), id, parts: [newPart(words.join('\n\n'))] });
  return { page: record, was: !wrote };
}
