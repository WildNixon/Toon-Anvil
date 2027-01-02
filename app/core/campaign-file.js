/**
 * ONE CAMPAIGN AS A FILE - all that belongs to it, and nothing of another.
 *
 * It is a backup of one campaign (core/transfer.js makes the one of everything),
 * so that a campaign can be put away for good, or go to another computer.
 *
 * WHAT IS IN IT. What is the campaign's own is asked in one place, ownerOf(),
 * and tools/ending.py asks the same on the server: the two lists below are its
 * two lists. The lines of the Story that name the campaign come along, those
 * included that only their writer reads in the app. So do its heroes, and the
 * homebrew that any of it points to, because it would not be whole without. The
 * people of no campaign come along too: they stand in every one (castOf() in
 * campaign.js), and this one would miss them elsewhere.
 * Seats, join codes, the server's tokens and keys are in no record and in no
 * file, and whose seat a hero has is taken off.
 *
 * A FILE IS DATA FROM OUTSIDE. readCampaignFile() takes nothing on trust: how
 * big it is, how deep, which kinds, every id, whose each record says it is, and
 * that a picture is a picture. Words are only ever drawn as words (md() in
 * store.js), and what a campaign is on the server's word is not read at all.
 *
 * OPENING IT never writes over anything. A record that is not here goes in. One
 * whose id is taken gets another, and what points at it goes along. When the
 * campaign itself is here already the DM is asked, and the answer is a copy
 * beside it or nothing.
 */

import { BACKUP_FORMAT, goodId, heroProblems, repoint } from './transfer.js';
import { gapsMoved } from './screen.js';
import { isObject } from './store.js';

export const CAMPAIGN_FORMAT = 'toon-anvil-campaign';
// No app before 3.18 reads such a file at all. From then on an older app has to refuse what it would hand to a phone: see BACKUP_VERSION.
// One with a realm pack in it is 2: 3.34 reads 1 and knows no pack.
export const CAMPAIGN_VERSION = 2;

/** By the campaign it names, and by its own id: BY_FIELD and BY_ID of tools/ending.py. */
export const OWN = {
  field: ['drawer', 'encounters', 'maps', 'npcs', 'pages', 'preps', 'scenes', 'shops', 'trades'],
  id: ['campaigns', 'chests', 'rule-counts', 'rules-dm'],
};
/** What belongs to no campaign and still comes along when something of it is used. */
const USED = ['homebrew', 'custom-monsters', 'custom-items', 'custom-spells', 'realms'];
const KINDS = ['characters', ...USED, ...OWN.id, ...OWN.field];
/** What the server alone says of a campaign: OURS in tools/ending.py. */
const SERVERS = ['putAwayAt', 'fileAt', 'fileMark'];

export const MOST = { bytes: 256 * 1024 * 1024, records: 20000, lines: 500000, deep: 60, id: 200 };

/** The id of the campaign this record belongs to, or null. `camps` are all there are. */
export function ownerOf(kind, record, camps) {
  if (OWN.id.includes(kind)) return record.id;
  if (!OWN.field.includes(kind)) return null;
  if (record.campaignId || kind !== 'maps') return typeof record.campaignId === 'string' && record.campaignId ? record.campaignId : null;
  // A map from before each campaign had its own.
  if (record.id.startsWith('map-') && camps.some((c) => c.id === record.id.slice(4))) return record.id.slice(4);
  const shows = camps.filter((c) => c.mapId === record.id);
  return shows.length === 1 ? shows[0].id : null;
}

/** Somebody of no campaign, or of one that is gone. */
const ofNone = (kind, record, camps = null) => kind === 'npcs' && (!record.campaignId || Boolean(camps) && !camps.some((c) => c.id === record.campaignId));

/* ------------------------------------------------------------------ */
/* saving it                                                           */
/* ------------------------------------------------------------------ */

const whole = (db, kind) => (db.listWhole ? db.listWhole(kind) : db.list(kind));

/** Every id that is spelled anywhere in these: alone, behind a prefix, or in a link in a text. */
function idsIn(value, out = new Set()) {
  if (typeof value === 'string') {
    if (value.length <= 200) { out.add(value); const [, id] = /[:/]([^:/\s]+)$/.exec(value) || []; if (id) out.add(id); }
    for (const [, id] of value.matchAll(/\]\([a-z-]+\/([^()[\] \n]+)\)/g)) out.add(id);
  } else if (Array.isArray(value)) for (const x of value) idsIn(x, out);
  else if (isObject(value)) for (const [k, x] of Object.entries(value)) { out.add(k); idsIn(x, out); }
  return out;
}

/** The campaign as it goes into a file: not being played, and nothing of what the server says about it. */
function plainCampaign({ active, ...camp }) {
  if (!isObject(camp.life)) return camp;
  const life = Object.fromEntries(Object.entries(camp.life).filter(([k]) => !SERVERS.includes(k)));
  return { ...camp, life };
}

/** Whether a hero goes along: it is in the campaign, or it is in none and did something in this one. */
const goesAlong = (cid, events) => {
  const played = new Set(events.map((e) => e.characterId).filter(Boolean));
  return (h) => h.campaignId === cid || (!h.campaignId && played.has(h.id));
};

/** All of one campaign as one object. Throws rather than leave something out unsaid. */
export async function makeCampaignFile(db, cid, version = '') {
  const camps = await db.list('campaigns');
  const records = {};
  const read = async (kind) => {
    const rows = await whole(db, kind);
    const bad = rows.find((r) => r._error);
    if (bad) throw new Error(`"${bad.id}" (${kind}) cannot be read, so the file would be missing it. Put back a daily copy in Settings first.`);
    return rows;
  };
  for (const kind of [...OWN.id, ...OWN.field]) {
    // eslint-disable-next-line no-await-in-loop
    const rows = (await read(kind)).filter((r) => ownerOf(kind, r, camps) === cid || ofNone(kind, r, camps)).map((r) => (ofNone(kind, r, camps) ? { ...r, campaignId: null } : r));
    if (rows.length) records[kind] = kind === 'campaigns' ? rows.map(plainCampaign) : rows;
  }
  if (!records.campaigns) throw new Error('That campaign is not here any more.');
  const events = (await db.queryEvents({ campaignId: cid, limit: 0, own: '*' })).map(({ seq, ...e }) => e);
  // Whose seat it is says nothing on another computer, and here the seat keeps its hero.
  const heroes = (await read('characters')).filter(goesAlong(cid, events)).map(({ ownerId, ...h }) => h);
  if (heroes.length) records.characters = heroes;
  // One of them may point to another, a subclass to its class.
  const shelf = (await Promise.all(USED.map(async (kind) => (await read(kind)).map((r) => [kind, r])))).flat();
  let ids = idsIn([records, events]);
  for (let found = shelf; found.length;) {
    found = shelf.filter(([kind, r]) => ids.has(r.id) && !records[kind]?.includes(r));
    for (const [kind, r] of found) (records[kind] ||= []).push(r);
    ids = idsIn(found.map(([, r]) => r), ids);
  }
  return { format: CAMPAIGN_FORMAT, version: records.realms?.length || records.campaigns[0].realm ? 2 : 1, app: version, exportedAt: new Date().toISOString(), campaign: cid, name: records.campaigns[0].name || '', records, events };
}

/** What in a file is the campaign's own: [[kind, id]], as the server counts it. */
export const ownIn = (file) => [...OWN.id, ...OWN.field].flatMap((kind) => (file.records[kind] || []).filter((r) => !ofNone(kind, r)).map((r) => [kind, r.id]));

/* ------------------------------------------------------------------ */
/* reading one                                                         */
/* ------------------------------------------------------------------ */

const NOT_NAMES = ['__proto__', 'constructor', 'prototype', 'toString', 'valueOf', 'toJSON', 'hasOwnProperty'];
const PICTURE = /^data:image\/(png|jpeg|gif|webp|avif|bmp|svg\+xml)[;,]/i;
const PICTURED = ['image', 'picture', 'portrait', 'src', 'url', 'href'];
// eslint-disable-next-line no-control-regex
const ODD = /[<>"\u0000-\u001f]/;

/** The value without what no record of ours holds. `web` gathers the pictures left out. Throws when it is deeper than anything we write, or an id is none. */
function clean(value, web, key = '', deep = 0) {
  if (deep > MOST.deep) throw new Error('it is nested too deep');
  if (Array.isArray(value)) return value.map((x) => clean(x, web, key, deep + 1));
  if (isObject(value)) {
    return Object.fromEntries(Object.entries(value).filter(([k]) => !NOT_NAMES.includes(k)).map(([k, x]) => [k, clean(x, web, k, deep + 1)]));
  }
  if (typeof value !== 'string') return value;
  if ((key === 'id' || /[a-z]Id$/.test(key)) && (value.length > MOST.id || ODD.test(value))) throw new Error('an id in it is damaged');
  // A picture is in the file or it is nowhere: nothing is fetched because a file says so.
  if (PICTURED.includes(key) && value && !PICTURE.test(value)) { web.push(value); return null; }
  return value;
}

/** Lists of records, of a kind: a screen that draws them has nothing else to go by. */
const LISTS = {
  campaigns: ['regions', 'factions', 'clocks', 'lore', 'filed', 'encounterTemplates'], pages: ['parts'], npcs: ['ties'], maps: ['pins'], shops: ['stock'],
  scenes: ['tokens', 'turns', 'heard'], trades: ['sides'], chests: ['inventory'], preps: ['lines'], realms: ['sources', 'facts'],
};

function wrongIn(kind, r) {
  for (const k of ['name', 'title', 'campaignId']) if (r[k] != null && typeof r[k] !== 'string') return `the ${k} of one of its ${kind}`;
  for (const k of LISTS[kind] || []) if (r[k] != null && !(Array.isArray(r[k]) && r[k].every(isObject))) return `the ${k} of one of its ${kind}`;
  if (kind === 'campaigns' && r.life != null && !isObject(r.life)) return 'how it ended';
  return kind === 'characters' ? heroProblems(r)[0] : null;
}

const NOT = 'Nothing was changed.';

/**
 * Read a file's text: { campaign, records, events, exportedAt, odd, web } or { error }.
 * `odd` are the heroes of a class nobody here knows, `web` how many pictures were only an address, `webOf` whose.
 * `classIds` is every class the app knows.
 */
export function readCampaignFile(text, classIds = null) {
  if (text.length > MOST.bytes) return { error: `That file is too big to be one campaign. ${NOT}` };
  let data;
  try { data = JSON.parse(text); } catch { return { error: 'That file is damaged, or it is not a Toon Anvil file.' }; }
  if (data?.format === BACKUP_FORMAT) return { error: 'That is a backup of everything, not of one campaign. Restore it in Settings.' };
  if (!isObject(data) || data.format !== CAMPAIGN_FORMAT) return { error: `That is not a campaign file of Toon Anvil. ${NOT}` };
  if (!(Number.isInteger(data.version) && data.version >= 1 && data.version <= CAMPAIGN_VERSION)) {
    return { error: 'That file was made by a newer Toon Anvil. Update this one first.' };
  }
  const bad = (why) => ({ error: `That campaign file is damaged: ${why}. ${NOT}` });
  if (!isObject(data.records) || !Array.isArray(data.events || [])) return bad('its records are missing');
  const kinds = Object.keys(data.records);
  if (kinds.some((k) => !KINDS.includes(k))) return bad('it holds something no campaign has');
  if (kinds.some((k) => !Array.isArray(data.records[k]))) return bad('a list in it is none');
  if (kinds.reduce((n, k) => n + data.records[k].length, 0) > MOST.records) return bad('it holds more than a campaign can');
  if ((data.events || []).length > MOST.lines) return bad('its Story is longer than any can be');
  const records = {};
  const web = [];
  const webOf = [];
  let events;
  try {
    for (const kind of KINDS.filter((k) => data.records[k]?.length)) {
      records[kind] = data.records[kind].map((r) => {
        if (!isObject(r) || !goodId(r.id)) throw new Error('an id in it is damaged');
        const row = clean(r, web);
        while (webOf.length < web.length) webOf.push(String(row.name || row.title || 'something with no name'));
        const wrong = wrongIn(kind, row);
        if (wrong) throw new Error(wrong.replace(/\.$/, ''));
        return row;
      });
      if (new Set(records[kind].map((r) => r.id)).size !== records[kind].length) throw new Error(`two of its ${kind} share an id`);
    }
    events = (data.events || []).map((e) => {
      if (!isObject(e) || typeof e.type !== 'string' || (e.payload != null && !isObject(e.payload))) throw new Error('a line of its Story is none');
      const { seq, ...line } = clean(e, web);
      while (webOf.length < web.length) webOf.push('a line of the Story');
      return line;
    });
  } catch (err) { return bad(err instanceof RangeError ? 'it is nested too deep' : err.message); }
  const [camp, ...more] = records.campaigns || [];
  if (!camp || more.length) return bad('it has to hold one campaign');
  const cid = camp.id;
  for (const kind of [...OWN.id, ...OWN.field]) {
    if ((records[kind] || []).some((r) => ownerOf(kind, r, [camp]) !== cid && !ofNone(kind, r))) return bad('something in it belongs to another campaign');
  }
  if (events.some((e) => e.campaignId !== cid)) return bad('a line in its Story belongs to another campaign');
  if ((records.characters || []).some((h) => h.campaignId && h.campaignId !== cid)) return bad('a hero in it is in another campaign');
  records.campaigns = [{ ...plainCampaign(camp), active: false }];
  if (records.maps) records.maps = records.maps.map((m) => ({ ...m, campaignId: cid }));
  if (records.characters) records.characters = records.characters.map(({ ownerId, ...h }) => h);
  const known = classIds && new Set([...classIds, ...(records.homebrew || []).map((r) => r.id)]);
  const odd = known ? (records.characters || []).filter((h) => h.classes.some((c) => !known.has(c.class.toLowerCase()))).map((h) => h.name || h.id) : [];
  return { campaign: records.campaigns[0], records, events, exportedAt: typeof data.exportedAt === 'string' ? data.exportedAt : null, odd, web: web.length, webOf };
}

/* ------------------------------------------------------------------ */
/* opening it                                                          */
/* ------------------------------------------------------------------ */

const letters = () => Math.random().toString(36).slice(2, 8).padEnd(6, '0');
const anew = (id) => `${id.replace(/-c[a-z0-9]{6}$/, '').slice(0, 100)}-c${letters()}`;

/**
 * What opening it would do: { here, add: [[kind, record]], events, stay, back, copy }.
 * `here` is the campaign by that id that is here already. With `copy` all of it
 * gets ids of its own. `stay` are the heroes that are here already and stay as they are;
 * those of them that were in it, and are in no campaign now, go back in: `back`, their ids.
 */
export async function planOpen(db, file, { copy = false } = {}) {
  const have = {};
  // eslint-disable-next-line no-await-in-loop
  for (const kind of Object.keys(file.records)) have[kind] = new Map((await db.list(kind)).map((r) => [r.id, r]));
  const cid = file.campaign.id;
  const here = have.campaigns.get(cid) || null;
  const camps = [...have.campaigns.values()];
  // The chest or the rules of a campaign that was deleted long ago may lie here still. They stay, and this one goes beside them.
  const away = copy || (!here && OWN.id.some((kind) => have[kind]?.has(cid)));
  const ids = new Map();
  const links = new Map();
  const add = [];
  const stay = [];
  const back = [];
  const own = [...OWN.id, ...OWN.field];
  for (const [kind, rows] of Object.entries(file.records)) {
    for (const r of rows) {
      const taken = have[kind].has(r.id);
      // Homebrew that is here is used as it is, and a hero that is here goes on being who it is now.
      if (taken && USED.includes(kind)) continue;
      if (taken && kind === 'characters' && !copy) {
        stay.push(r);
        if (r.campaignId && !have[kind].get(r.id).campaignId) back.push(r.id);
        continue;
      }
      // Somebody of no campaign who still is of none is in this one as they are.
      if (taken && ofNone(kind, r) && ofNone(kind, have[kind].get(r.id), camps)) continue;
      add.push([kind, r]);
      // The chest and the rules go by the campaign's id, whichever that is.
      const moves = OWN.field.includes(kind) || kind === 'characters' ? copy || taken : kind === 'campaigns' && away;
      if (!moves) continue;
      if (!ids.has(r.id)) ids.set(r.id, anew(r.id));
      links.set(`${kind}/${r.id}`, ids.get(r.id));
    }
  }
  const to = { ids, links };
  const placed = add.map(([kind, r]) => {
    if (USED.includes(kind)) return [kind, r];
    // An id that moved in one kind is not touched in another that kept it.
    const id = OWN.id.includes(kind) ? ids.get(cid) || cid : links.get(`${kind}/${r.id}`) || r.id;
    let out = { ...repoint(r, to), id };
    // What is open on a page goes by the page's id, so what was filled, left out or drafted there goes by the new one.
    if (kind === 'pages' && id !== r.id) out = gapsMoved(r, out);
    // Who was of none belongs here now: every other campaign did well without them.
    if (own.includes(kind) && (out.campaignId || ofNone(kind, out))) out.campaignId = ids.get(cid) || cid;
    // Nobody asked for a talk that was on over there to be on the phones here.
    if (kind === 'scenes' && out.state === 'live') out.state = 'ready';
    if (copy && (kind === 'campaigns' || kind === 'characters')) out.name = `${r.name || 'Unnamed'} (copy)`;
    return [kind, out];
  });
  return { here, add: placed, stay, back, making: new Map((file.records.characters || []).filter((h) => h.making?.campaignId === cid).map((h) => [h.id, h.making.id])), copy, id: ids.get(cid) || cid,
    events: file.events.map((e) => ({ ...repoint(e, to), id: e.id, campaignId: ids.get(cid) || cid })) };
}

const HALF = '(being opened)';

/** The hero in the campaign, or `out` of it again, as they are now, and what they are making there with them. */
const moved = (hero, cid, job, out = false) => {
  const { campaignId, ...rest } = hero;
  const now = out ? rest : { ...rest, campaignId: cid };
  return job && hero.making?.id === job ? { ...now, making: { ...hero.making, campaignId: out ? null : cid } } : now;
};

/**
 * Carry it out. Only what is not here is written, so nothing can be written over,
 * and when it fails all that was written goes again. Lines of the Story cannot be
 * taken out one by one: once some are in, all of it stays, to be deleted as a
 * campaign is. It says in its name that it is not all there until the last line is in. `on(done, all)` hears
 * how far it is. Resolves the campaign.
 */
export async function openCampaignFile(db, plan, on = () => {}) {
  if (plan.here && !plan.copy) throw new Error('This campaign is here already. Open it as a copy, or not at all.');
  const [[, camp]] = plan.add.filter(([kind]) => kind === 'campaigns');
  const rest = plan.add.filter(([kind]) => kind !== 'campaigns');
  const made = [];
  const back = [];
  const lines = async () => (await db.queryEvents({ campaignId: plan.id, limit: 0, own: '*' })).length;
  let before = null;
  const put = async (kind, record) => {
    const { made: isNew } = await db.add(kind, { ...record });
    if (!isNew && !USED.includes(kind)) throw new Error('something by the same id was saved meanwhile. Open the file again');
    if (isNew) made.push([kind, record.id]);
  };
  try {
    await put('campaigns', { ...camp, name: `${camp.name || 'A campaign'} ${HALF}` });
    for (const [i, [kind, record]] of rest.entries()) {
      // eslint-disable-next-line no-await-in-loop
      await put(kind, record);
      on(i + 1, rest.length);
    }
    for (const id of plan.back) {
      // eslint-disable-next-line no-await-in-loop
      const hero = await db.get('characters', id);
      // Meanwhile gone, or in another one: then that is what counts.
      if (!hero || hero.campaignId) continue;
      const job = hero.making?.campaignId ? null : plan.making.get(id);
      // eslint-disable-next-line no-await-in-loop
      await db.put('characters', moved(hero, plan.id, job), hero, { check: true });
      back.push([id, job]);
    }
    if (plan.events.length) {
      before = await lines();
      await db.restoreEvents(plan.events);
    }
    const now = await db.get('campaigns', camp.id);
    return await db.put('campaigns', { ...now, name: camp.name || 'A campaign' }, now, { check: true });
  } catch (err) {
    const why = String(err.why || err.message).replace(/\.$/, '');
    // Who cannot be asked may have them.
    if (before !== null && await lines().then((n) => n > before, () => true)) {
      throw new Error(`The campaign is here, and not all of it may be: ${why}. Its name says "${HALF}". Put it away and delete it, then open the file again.`);
    }
    const left = [];
    for (const [id, job] of back) {
      // eslint-disable-next-line no-await-in-loop
      await db.get('characters', id).then((now) => (now?.campaignId === plan.id ? db.put('characters', moved(now, null, job, true), now, { check: true }) : null)).catch(() => left.push(id));
    }
    for (const [kind, id] of made.reverse()) {
      // eslint-disable-next-line no-await-in-loop
      await db.del(kind, id).catch(() => left.push(id));
    }
    throw new Error(`The campaign was not opened: ${why}. ${left.length
      ? `${left.length} things of it could not be taken out again. Its name says "${HALF}", so put it away and delete it.` : NOT}`);
  }
}
