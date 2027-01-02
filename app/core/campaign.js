/**
 * The campaign record - the world the Deck drives.
 *
 * One record holds the in-game day, the seed the sky is computed from, the
 * regions with their price dials, the factions with their standings and
 * SECRET agendas, and where the party currently stands. The DM writes it
 * (campaigns is a shared kind - the server refuses players), everyone reads
 * it, and the server strips the secrets from what players receive.
 *
 * `active` lives ON the record, not in localStorage: the players' screens on
 * other machines must find the campaign the DM means.
 */

import { changeRecord, dataFile, db } from './db.js';
import { logAfter, setContext } from './events.js';
import { rippling } from './ripples.js';
import * as session from './session.js';
import { getState, setState } from './store.js';
import { joinRules, RULE_FILE, RULES_VERSION } from './tablerules.js';
import { clampRepute } from '../modes/shop/pricing.js';

/** The Deck's last-viewed campaign on THIS browser (a hint, not authority). */
export const CAMPAIGN_KEY = 'toonanvil.campaign';

/** Put away: it can be read, and the server saves nothing in it. The word is the DM's: core/life.js. */
export const isAway = (c) => Boolean(c?.life && typeof c.life === 'object' && c.life.putAwayAt);
/** The ones somebody can choose to play. The whole list is for what asks whose something is. */
export const toPlay = (all) => all.filter((c) => !isAway(c));

/* A DM may look at one that is put away. Which one is this browser's own, for nothing about it is saved. */
const READ_KEY = 'toonanvil.readaway';
const readingAway = (all) => {
  if (!session.isDm() || session.isOpen()) return null;
  try { const id = localStorage.getItem(READ_KEY); return (id && all.find((c) => c.id === id && isAway(c))) || null; } catch { return null; }
};
/** Look at a campaign that is put away, or, with nothing, no longer. */
export function readAway(id = null) {
  try { if (id) localStorage.setItem(READ_KEY, id); else localStorage.removeItem(READ_KEY); } catch { /* private mode */ }
}

let lastList = [];
let listIsNew = false;   // the last read landed
const standsIn = new WeakSet();      // lists given out while a read had failed: no news of anything

/* Which read a campaign came from: they may land in another order than they were asked in. */
let reads = 0;
const readAs = new WeakMap();

/** The campaigns as they are now. Throws when they cannot be read. */
export async function readCampaigns() {
  const n = reads += 1;
  const list = await db.list('campaigns');
  list.forEach((c) => readAs.set(c, n));
  return list;
}

export async function listCampaigns() {
  // A read that fails is not an empty Deck. The last list that did arrive
  // stands in, so one dropped request does not tell a DM mid-session that
  // they have no campaign and offer to found one.
  try { lastList = await readCampaigns(); listIsNew = true; } catch { listIsNew = false; /* the last list stands */ }
  const list = [...lastList];
  if (!listIsNew) standsIn.add(list);
  return list;
}

/**
 * The campaign the table is playing: active flag first, pointer second.
 * Whatever is logged from here on belongs to it. `list` is listCampaigns(), when
 * the screen has just read that.
 */
export async function activeCampaign(list = null) {
  const c = await pickActive(list);
  // What is rolled while the DM reads an old one is no part of it.
  setContext({ campaignId: isAway(c) ? null : c?.id || null });
  // Nobody waits for them here: a screen that needs them hears of them from the store.
  if (list ? !standsIn.has(list) : listIsNew) placeRules(c).catch(() => {});
  return c;
}

/* The rules of the campaign being played, in the store as `tableRules`: see
   tablerules.js. Joined again only when they are other rules than before. */
let placed = { id: undefined, laid: '', hidden: '', of: null };
let placing = 0;
/* The newest campaign whose rules are being put there, or are there. It is written down when that begins and not when
   it is done: an older read may come in while the newer one still waits for the counts. */
let newest = { id: undefined, at: '', of: null, read: 0 };
/* Two copies of one date can differ: what a player is sent of a campaign goes by the DM's own record as well. Then the
   one that was asked for first is the older. */
const isOlder = (c) => Boolean(c) && c.id === newest.id
  && (c.updatedAt < newest.at || c.updatedAt === newest.at && readAs.get(c) < newest.read);

/* What the DM keeps to themselves plays on the DM's own screens too, so there the `rules-dm` record is laid
   over the campaign's. It is read once for a campaign and a seat, and again when somebody says that it changed. */
let own = { key: '', dm: null };
const ownKey = (c) => (c && session.isDm() ? `${c.id}|${session.me()?.id ?? ''}` : '');
const hiddenNow = (c) => { const key = ownKey(c); return !key ? '' : own.key === key ? JSON.stringify(own.dm?.hidden ?? null) : 'not read'; };

async function readOwn(c) {
  const [key, before] = [ownKey(c), own];
  const dm = (await db.list('rules-dm')).find((r) => r.id === c.id) || null;
  if (own === before) own = { key, dm };       // else somebody has told of a newer one meanwhile
}

/** The DM's own record of the rules was saved here (`dm`), or on another screen (nothing: it is read again). */
export async function heardOwnRules(dm = null) {
  own = { key: dm ? ownKey(dm) : '', dm };
  if (dm && newest.id === dm.id) await placeRules(newest.of).catch(() => {});
}

/** The campaign whose rules are in the store. */
export const campaignHere = () => newest.of || null;

/** The DM's own record of the rules, as this screen has it, or null while nobody has read one. */
export const dmRules = (campaign) => (campaign && own.dm?.id === campaign.id ? own.dm : null);

/* The counts players may see are read once for a campaign and a seat, and again when somebody says that one
   moved. A table that counts nothing asks for none. */
let tally = { key: '', rec: null };
const tallyKey = (c) => (c ? `${c.id}|${session.me()?.id ?? ''}` : 'none');
let counted = '';          // the counts in the store, as text

/** The counts of the rules in the store: the shown ones, and over them the DM's secret ones. Null when nothing is counted. */
async function countsFor(c, rules) {
  const counting = (rules?.list || []).filter((r) => r.range && r.state.on);
  if (!counting.length) return null;
  const key = tallyKey(c);
  while (counting.some((r) => !r.secret) && tally.key !== key) {
    const before = tally;
    // eslint-disable-next-line no-await-in-loop
    const rec = (await db.get('rule-counts', c.id)) || null;
    if (tally === before) tally = { key, rec };     // else somebody has told of a newer one meanwhile
  }
  const secret = Object.fromEntries(Object.entries(own.dm?.counts || {}).filter(([id]) => rules.get(id)?.secret));
  return { counts: { ...(tally.key === key ? tally.rec?.counts : null), ...secret } };
}

/** The counts were saved here (`rec`), or moved on another screen (nothing: they are read again with the rules). */
export async function heardCounts(rec = null) {
  tally = { key: rec ? tallyKey(rec) : '', rec };
  if (rec && newest.id === rec.id) await placeRules(newest.of).catch(() => {});
}

/** The counts as this screen has them, for whoever is about to change one. */
export const countsRecord = async (id) => (tally.rec?.id === id && tally.rec) || (await db.get('rule-counts', id))
  || (await db.add('rule-counts', { id, counts: {} })).record;

/** Put them in the store beside the rules, in one stroke when both moved. */
function lay(rules, counts) {
  const said = JSON.stringify(counts);
  const patch = { ...(getState().tableRules === rules ? {} : { tableRules: rules }), ...(said === counted ? {} : { ruleCounts: counts }) };
  counted = said;
  if (Object.keys(patch).length) setState(patch);
  return rules;
}

/** Does a change of the rules wait for a fight to end? True as well while nobody has read whether one does. */
export const rulesWait = () => Boolean(placed.of) && session.isDm()
  && (own.key !== ownKey(placed.of) || Object.keys(own.dm?.wait || {}).length > 0);

/** Is the store without the rules of this campaign as it is here? */
export const rulesMoved = (c) => getState().tableRules === undefined || placed.id !== (c?.id ?? null) || placed.laid !== JSON.stringify(c?.tableRules ?? null)
  || placed.hidden !== hiddenNow(c);

/**
 * Put the rules of a campaign in the store, null for one that has none or for
 * no campaign. The stamp the server gives them (`rules` of GET /api/table) goes
 * on this screen's rolls and rests from now on, so the DM can see whose phone is
 * behind. A copy older than one that was given before changes nothing: a slow
 * read may land after a change. Throws when the file of rules cannot be read, and
 * leaves the store be.
 *
 * One that is overtaken waits for the one that overtook it. Whoever asked draws
 * what is in the store then, and nobody tells them of what lands afterwards.
 */
export async function placeRules(c) {
  let job = lastPlace;
  if (!job || !isOlder(c)) {
    newest = { id: c?.id ?? null, at: c?.updatedAt || '', of: c || null, read: readAs.get(c) || 0 };
    job = layRules(c);
    lastPlace = job;
  }
  let rules = await job;
  while (job !== lastPlace) {
    job = lastPlace;
    rules = await job.catch(() => getState().tableRules); // eslint-disable-line no-await-in-loop
  }
  return rules;
}
let lastPlace = null;

async function layRules(c) {
  const mine = placing += 1;
  const stamp = session.current()?.rules || null;
  // The rules are as they were: only a count may have moved.
  const still = async () => {
    setContext({ rules: stamp });
    const counts = await countsFor(c, getState().tableRules);
    return mine === placing ? lay(getState().tableRules, counts) : getState().tableRules;
  };
  if (!rulesMoved(c)) return still();
  // Asked after every wait: word of a newer one can come at any moment, and then it is read again.
  while (hiddenNow(c) === 'not read') await readOwn(c);
  if (mine !== placing) return getState().tableRules;
  if (!rulesMoved(c)) return still();
  const hidden = hiddenNow(c);
  const kept = hidden ? own.dm?.hidden : null;
  const secret = Object.keys(kept?.set || {}).length || kept?.own?.length ? { hidden: kept } : null;
  const rules = c?.tableRules || secret ? joinRules(await dataFile(RULE_FILE), c.tableRules, { dm: secret }) : null;
  const counts = await countsFor(c, rules);
  if (mine !== placing) return getState().tableRules;
  placed = { id: c?.id ?? null, laid: JSON.stringify(c?.tableRules ?? null), hidden, of: c || null };
  setContext({ rules: stamp });
  return lay(rules, counts);
}

/** The same, and nothing else follows from having asked. */
export const pickActive = async (list = null) => pickFrom(list || await listCampaigns());

/** Which one of these it is. */
export function pickFrom(every) {
  const old = readingAway(every);
  if (old) return old;
  // A player hears of one that is over only when there is something of it to keep.
  const all = toPlay(every).filter((c) => session.isDm() || c.active || !c.life?.over);
  if (!all.length) return null;
  const flagged = all.find((c) => c.active);
  if (flagged) return flagged;
  try {
    const pointed = all.find((c) => c.id === localStorage.getItem(CAMPAIGN_KEY));
    if (pointed) return pointed;
  } catch { /* private mode */ }
  return all[0];
}

/** Write a NEW campaign. One that exists is changed by changeCampaign(). */
export async function saveCampaign(c) {
  await db.put('campaigns', c);
  return c;
}

/**
 * Change a campaign, and get it back as saved. Every change goes this way: a
 * DM has a laptop and a tablet, and a whole record from either one undid what
 * the other had just done. `change` works from the campaign it is given, which
 * may be newer than the one on screen, and may run more than once. It changes
 * that one, or returns another. A standing it moves is written down for the
 * factions tied to it (ripples.js), so give an answer to one of those here as
 * it is, not inside another function.
 */
export async function changeCampaign(c, change) {
  const whole = rippling(change);
  const saved = await changeRecord('campaigns', c, (now) => whole(now) ?? now);
  await shopsFollow(c, saved);
  if (placed.id === saved.id) await placeRules(saved).catch(() => {});
  return saved;
}

/**
 * A shop may follow a faction: it regards the party as the faction does. The
 * number is kept on the shop as well, because a player's phone works a price
 * out from the shop alone and may not be told the faction exists. So when a
 * standing has moved, by the Deck, the World book or a clock that struck, the
 * shops that follow it are moved too. A shop that could not be written is put
 * right the next time the DM opens the shops.
 */
async function shopsFollow(before, after) {
  const was = new Map((before?.factions || []).map((f) => [f.id, clampRepute(f.standing)]));
  const moved = (after?.factions || []).filter((f) => was.has(f.id) && was.get(f.id) !== clampRepute(f.standing));
  if (!moved.length) return;
  try {
    const shops = await db.list('shops');
    await Promise.all(shops.map((shop) => {
      const f = shop.campaignId === after.id && moved.find((m) => m.id === shop.factionId);
      const to = f && clampRepute(f.standing);
      return f && shop.standing !== to ? changeRecord('shops', shop, (s) => ({ ...s, standing: to })) : null;
    }));
  } catch { /* the shops panel puts it right */ }
}

/* ------------------------------------------------------------------ */
/* people                                                              */
/* ------------------------------------------------------------------ */
//
// `shown: false` is a person the players have not met: the server leaves them
// out of what a player asks for. Without it they are visible, as everybody
// saved by 3.0.0 was.
//
// `campaignId` is whose cast they are in. Not there at all: saved before
// casts, and the DM has not been asked yet. null: asked, and left in none.
// Both are in every campaign.

const inNone = (n) => !n.campaignId
  || (lastList.length > 0 && !lastList.some((c) => c.id === n.campaignId));   // its campaign is gone

/** The people of one campaign, and those who belong to none. */
export const castOf = (people, campaign) => (campaign
  ? people.filter((n) => n.campaignId === campaign.id || inNone(n)) : people);

/**
 * Whom the players wrote down as met and the World book does not have: on a
 * phone they cannot write there. [{ key, name, where, want, by }], `by` the
 * heroes. `left` on the campaign (metLeft) are those the DM does not want.
 */
export function metOnly(events, people, campaign) {
  const plain = (s) => String(s || '').trim().toLowerCase();
  const known = new Set([...castOf(people, campaign).map((p) => plain(p.name)), ...(Array.isArray(campaign.metLeft) ? campaign.metLeft : [])]);
  const out = new Map();
  for (const e of events) {
    const key = e.type === 'npc_met' && e.campaignId === campaign.id && typeof e.payload?.name === 'string' && plain(e.payload.name);
    if (!key || known.has(key)) continue;
    const was = out.get(key) || { key, name: e.payload.name.trim(), where: '', want: '', by: [] };
    out.set(key, { ...was, where: was.where || String(e.payload.where || ''), want: was.want || String(e.payload.want || ''),
      by: e.characterId && !was.by.includes(e.characterId) ? [...was.by, e.characterId] : was.by });
  }
  return [...out.values()];
}

/** People saved before casts, about whom the DM has not been asked. */
export const unplaced = (people) => people.filter((n) => n.campaignId === undefined && !n._error);

/** The answer for them: a campaign, or null to leave them in every one. */
export const place = (people, campaignId) => Promise.all(people.map((p) => changeRecord('npcs', p,
  (n) => ({ ...n, campaignId: n.campaignId === undefined ? campaignId : n.campaignId }))));

/** Show somebody to the players, or hide them. Gives back the person as saved. */
export const setShown = (person, shown) => changeRecord('npcs', person, (n) => ({ ...n, shown: Boolean(shown) }));

/**
 * Write somebody down among the people of the campaign being played. Somebody
 * already known keeps what is known of them: only what was empty is filled in,
 * and a note is added to the notes. `more` goes on top of either, for what the
 * person asked for by name.
 *
 * Somebody new is hidden from the players. `met` says the party has met them,
 * which shows them, new or not.
 */
export async function writePerson({ name, note = null, ...known }, more = {}, { met = false } = {}) {
  const [everybody, campaign] = await Promise.all([db.list('npcs'), pickActive()]);
  const plain = (s) => String(s || '').trim().toLowerCase();
  const id = `npc-${plain(name).replace(/\W+/g, '-').slice(0, 60)}`;
  const same = castOf(everybody, campaign).filter((n) => plain(n.name) === plain(name));
  const had = same.find((n) => campaign && n.campaignId === campaign.id) || same[0];
  if (met && had?.shown === false) more = { ...more, shown: true };
  if (had) {
    return changeRecord('npcs', had, (n) => {
      for (const [k, v] of Object.entries(known)) if (v && !n[k]) n[k] = v;
      if (note && !(n.notes || []).includes(note)) n.notes = [...(n.notes || []), note];
      return { ...n, ...more };
    });
  }
  return db.put('npcs', {
    // Two names can come to one id: every Cyrillic one comes to "npc--".
    id: everybody.some((n) => n.id === id) ? `${id}-${Date.now().toString(36)}` : id,
    name, disposition: 0, firstMet: new Date().toISOString(), notes: note ? [note] : [],
    shown: met, campaignId: campaign?.id || null, ...known, ...more,
  });
}

/* ------------------------------------------------------------------ */
/* maps                                                                */
/* ------------------------------------------------------------------ */
//
// A campaign has any number. The one on the table is `campaign.mapId`, as it
// was when there was only one, and it is what the players' screens follow.
//
// `shown` is who may know of a map, and the server goes by it alone
// (redact_map in tools/table.py): missing or true is everybody, false is the
// DM. The first map of a campaign is shown and on the table, a later one is
// hidden. Putting one on the table shows it, and it stays shown afterwards.
//
// `campaignId` is missing on a map saved by 3.0. The table's own is known by
// `mapId`, and is given one before another takes its place.
//
// A pin with linkKind 'map' opens the map below. That is the only record of
// which map is inside which.

/** What GET /api/maps?light=1 says of a map, for a store that has no server. */
function lightMap({ id, name, shown, campaignId, order, createdAt, updatedAt, pins }) {
  const list = (Array.isArray(pins) ? pins : []).filter(Boolean);
  return { id, name, shown, campaignId, order, createdAt, updatedAt,
    opens: [...new Set(list.filter((p) => p.linkKind === 'map' && p.linkId).map((p) => p.linkId))],
    party: list.some((p) => p.kind === 'party') };
}

/**
 * The maps of one campaign out of all of them, in the DM's order. A player has
 * them in that order already, and without the number: a gap in it is a map
 * they were not told of.
 */
export function mapsOf(maps, campaign) {
  const mine = maps.filter((m) => campaign && (m.campaignId ? m.campaignId === campaign.id
    : m.id === campaign.mapId || m.id === `map-${campaign.id}`));
  return session.me()?.role === 'player' ? mine : mine.sort((a, b) => (a.order ?? -1) - (b.order ?? -1)
      || String(a.createdAt || '').localeCompare(String(b.createdAt || '')) || a.id.localeCompare(b.id));
}

/** The same, read: names and links, no pictures and no pins. */
export const listMaps = async (campaign) => mapsOf(
  db.lightMaps ? await db.lightMaps() : (await db.list('maps')).map(lightMap), campaign);

export const mapIsShown = (map) => (map.shown ?? true) === true;

/** Change a map known by its id. It is read when the turn comes, so what is
 * on screen, which may have no picture, is never what is saved. */
export const changeMap = (id, fn) => changeRecord('maps', { id }, fn, {
  read: async () => {
    const map = await db.get('maps', id);
    if (!map) throw new Error('That map was removed on another screen.');
    return map;
  },
});

/** Give the campaign's name to its maps from before they carried one. */
const claimMaps = (maps, campaign) => Promise.all(maps.filter((m) => !m.campaignId)
  .map((m) => changeMap(m.id, (now) => ({ ...now, campaignId: campaign.id }))));

/** Save a new map beside `maps`. The first is shown, the rest are not, unless `shown` says. */
export async function addMap(campaign, maps, { id: given = null, name, image, w, h, shown = !maps.length }) {
  await claimMaps(maps, campaign);
  // Random, and not made out of a name: ids travel in links.
  const id = given || `map-${[...crypto.getRandomValues(new Uint8Array(14))].map((b) => (b % 36).toString(36)).join('')}`;
  const map = { id, campaignId: campaign.id, name, image, w, h, pins: [],
    shown, order: maps.length ? Math.max(...maps.map((m) => m.order ?? -1)) + 1 : 0,
    createdAt: new Date().toISOString() };
  // With an id of its own it may be there already, from another window: then it is that one.
  if (given) return (await db.add('maps', map)).record;
  await db.put('maps', map);
  return map;
}

/**
 * Bring a map to every player's screen. Shown first, because the server does
 * not name a hidden one, on the table or not. Resolves the campaign as saved.
 */
export async function putOnTable(campaign, maps, id) {
  await claimMaps(maps, campaign);
  await changeMap(id, (m) => ({ ...m, shown: true }));
  return changeCampaign(campaign, (c) => { c.mapId = id; });
}

/** Put the maps in this order. Only the ones that move are written. */
export const orderMaps = (maps) => Promise.all(maps.map((m, order) => (m.order === order ? null
  : changeMap(m.id, (now) => ({ ...now, order })))));

/** The pins on other maps that open this one: [{ map, pin }]. */
export async function pinsInto(maps, id) {
  const from = await Promise.all(maps.filter((m) => m.id !== id && m.opens?.includes(id))
    .map((m) => db.get('maps', m.id)));
  return from.filter(Boolean).flatMap((map) => (map.pins || [])
    .filter((p) => p.linkKind === 'map' && p.linkId === id).map((pin) => ({ map, pin })));
}

/** Remove a map. The pins that led to it stay, and open nothing. */
export async function removeMap(maps, id) {
  for (const m of maps.filter((x) => x.id !== id && x.opens?.includes(id))) {
    // eslint-disable-next-line no-await-in-loop
    await changeMap(m.id, (now) => ({ ...now, pins: (now.pins || []).map((p) => (
      p.linkKind === 'map' && p.linkId === id ? { ...p, linkKind: null, linkId: null } : p)) }));
  }
  await db.del('maps', id);
}

/**
 * The way down to a map, itself last. A map that two others open has two ways
 * down: `from` (map id -> the one it was opened from) says which was taken.
 */
export function trailTo(maps, id, from = new Map()) {
  const out = [];
  for (let at = maps.find((m) => m.id === id); at && !out.includes(at);) {
    out.unshift(at);
    const { id: here } = at;
    const above = maps.filter((m) => m.id !== here && m.opens?.includes(here));
    at = above.find((m) => m.id === from.get(here)) || above[0];
  }
  return out;
}

/** DM only in effect: flips `active` onto one record, off the rest. */
export async function setActive(id) {
  const all = await listCampaigns();
  for (const c of all) {
    const should = c.id === id;
    if (Boolean(c.active) !== should) {
      // eslint-disable-next-line no-await-in-loop
      await changeCampaign(c, (now) => { now.active = should; });
    }
  }
  readAway(null);
  try { localStorage.setItem(CAMPAIGN_KEY, id); } catch { /* fine */ }
  setContext({ campaignId: id });
  const now = all.find((c) => c.id === id);
  if (now) await placeRules(now).catch(() => {});
}

export function newCampaign(name) {
  const seed = (crypto.getRandomValues(new Uint32Array(1))[0] >>> 0);
  return {
    id: `camp-${name.toLowerCase().replace(/\W+/g, '-').slice(0, 24)}-${
      Date.now().toString(36).slice(-4)}`,
    name,
    active: false,
    day: 1,
    // The seed every day's weather is computed from. Public on purpose:
    // players compute the sky client-side, and the only thing this number
    // predicts is the weather.
    seed,
    currentRegionId: null,
    regions: [],
    factions: [],
    mapId: null,
    lore: [],
    // Founded now, so it starts from the book as it is now. One without this
    // plays as the app did before it had a rule: core/tablerules.js.
    tableRules: { v: 1, seen: RULES_VERSION, set: {}, own: [] },
    createdAt: new Date().toISOString(),
  };
}

export function currentRegion(c) {
  if (!c) return null;
  return (c.regions || []).find((r) => r.id === c.currentRegionId)
    || (c.regions || [])[0] || null;
}

const clampMod = (m) => Math.min(2, Math.max(0.5, Number(m) || 1));

/** The price multiplier where the party stands. 1 with no campaign. */
export function priceModFor(c) {
  const region = currentRegion(c);
  return region ? clampMod(region.priceMod) : 1;
}

export function newRegion(name, terrain = 'forest') {
  return {
    id: `reg-${name.toLowerCase().replace(/\W+/g, '-').slice(0, 20)}-${
      Math.random().toString(36).slice(2, 5)}`,
    name, terrain, priceMod: 1.0, note: '',
  };
}

/**
 * Stamp the campaign's in-world day onto an event payload, pure and
 * non-mutating. Wealth events (purchase, sale, gold_change) were once
 * logged without a day or a campaign, which quietly reduced the Deck's
 * "coin spent, by day" chart to a single bucket at day zero.
 */
export function stampDay(payload, campaign) {
  return campaign ? { ...payload, day: campaign.day } : payload;
}

/* ------------------------------------------------------------------ */
/* clocks - pressure that advances with the day                        */
/* ------------------------------------------------------------------ */

/**
 * A clock is a promise with a countdown: the ritual completes, the siege
 * lands, the rumour reaches the wrong ear. Segments fill; when the last
 * one does, something happens in the world.
 *
 * `public` decides whether the players see it at all - the redactor strips
 * the rest server-side, so a secret clock is not merely undrawn.
 * `advanceOnDay` ties it to the calendar; a clock without it moves only
 * when the DM taps it.
 */
export function newClock(label, size = 6) {
  return {
    id: `clk-${String(label).toLowerCase().replace(/\W+/g, '-').slice(0, 20)}-${
      Date.now().toString(36).slice(-4)}`,
    label: String(label || 'Pressure').slice(0, 60),
    size: Math.max(2, Math.min(12, Math.floor(size) || 6)),
    filled: 0,
    public: false,
    advanceOnDay: false,
    factionId: null,
  };
}

/** Fill (or empty, with a negative n) segments. Pure; clamped to 0..size. */
export function tickClock(clock, n = 1) {
  const size = Math.max(1, Math.floor(Number(clock.size) || 6));
  const now = Math.floor(Number(clock.filled) || 0) + Math.floor(n);
  return { ...clock, size, filled: Math.min(size, Math.max(0, now)) };
}

/**
 * Advance every clock tied to the calendar by one segment.
 *
 * Returns the new list AND the clocks that STRUCK on this tick - a clock
 * reaching its last segment is a story beat, so the caller logs those
 * rather than the arithmetic. A clock already full does not strike twice.
 */
export function advanceDayClocks(clocks = []) {
  const out = [];
  const struck = [];
  for (const c of clocks) {
    if (!c?.advanceOnDay) { out.push(c); continue; }
    const before = tickClock(c, 0);
    const after = tickClock(c, 1);
    out.push(after);
    if (after.filled >= after.size && before.filled < before.size) {
      struck.push(after);
    }
  }
  return { clocks: out, struck };
}

// Far enough apart to tell six lines from each other in both lights, for
// colour-blind eyes too, after the charts darken or lighten them to be read.
const FACTION_COLOURS = ['#105810', '#e88828', '#2888e8', '#582870',
  '#a05888', '#58b8a0'];

export function newFaction(name, index = 0) {
  return {
    id: `fac-${name.toLowerCase().replace(/\W+/g, '-').slice(0, 20)}-${
      Math.random().toString(36).slice(2, 5)}`,
    name,
    standing: 0,
    // The one SECRET field: stripped by the server for players.
    agenda: '',
    public: false,
    colour: FACTION_COLOURS[index % FACTION_COLOURS.length],
  };
}

/**
 * The Story's record of a standing that changed. The Deck's chart of standings
 * over the days is drawn from it.
 *
 * The id carries the standing; the NAME does not travel. A faction the DM has
 * not made public is absent from redact_campaign entirely, so writing its name
 * here would publish the one thing that redaction exists to hide - that it
 * exists at all.
 */
export const standingEvent = (campaign, f, value) => ({ type: 'faction_standing', characterId: null,
  payload: { factionId: f.id, public: !!f.public, value, day: campaign.day } });

export function logStanding(campaign, f, value) {
  const { type, payload, characterId } = standingEvent(campaign, f, value);
  return logAfter(type, payload, { campaignId: campaign.id, characterId });
}
