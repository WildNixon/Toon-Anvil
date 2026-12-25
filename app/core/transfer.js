/**
 * Bringing work in from a file, and taking all of it out.
 *
 * One rule runs through this file: nothing already saved is changed without a
 * yes. Importing a hero used to write straight over whichever hero had the
 * same id, so opening last month's export quietly undid a month of play. And
 * any JSON at all was accepted, so another app's file became a blank hero
 * under the word "Imported".
 */

import { KINDS, readable } from './db.js';
import { ABILITIES } from './rules2024.js';
import { isObject } from './store.js';

export const BACKUP_FORMAT = 'toon-anvil-backup';
// 2 holds pages and prep sheets. 3.0.1 reads up to 1 and would leave them out without a word,
// so a file with none in it still says 1 and one with some is refused there.
export const BACKUP_VERSION = 2;
const SANDBOX = 'toon-anvil-sandbox';

/** Seats belong to a table, not to the work: tokens and joins stay behind. */
export const BACKUP_KINDS = KINDS.filter((k) => k !== 'profiles');

const NOUNS = {
  characters: ['hero', 'heroes'], campaigns: ['campaign', 'campaigns'],
  homebrew: ['homebrew entry', 'homebrew entries'], npcs: ['NPC', 'NPCs'],
  pages: ['page', 'pages'], preps: ['prep sheet', 'prep sheets'],
  shops: ['shop', 'shops'], maps: ['map', 'maps'], encounters: ['fight', 'fights'],
  'custom-monsters': ['custom monster', 'custom monsters'],
  'custom-items': ['custom item', 'custom items'],
  'custom-spells': ['custom spell', 'custom spells'],
  trades: ['trade', 'trades'], chests: ['party chest', 'party chests'],
  events: ['Story entry', 'Story entries'],
};
export const nounOf = (kind) => NOUNS[kind]?.[0] || 'record';
export const countOf = (kind, n) => `${n.toLocaleString()} ${NOUNS[kind][n === 1 ? 0 : 1]}`;

const ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/;          // safe_id in serve.py
export const goodId = (id) => typeof id === 'string' && ID.test(id) && !id.includes('..');

export const newHeroId = () => `ch-${Date.now().toString(36)}`
  + Math.random().toString(36).slice(2, 6);

/** A hero nobody has made any choices about yet. */
export function blankHero(id = newHeroId()) {
  return {
    id,
    name: 'New Character',
    ruleset: '2024',
    species: null,
    background: null,
    classes: [{ class: 'fighter', subclass: null, level: 1 }],
    abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 10 },
    abilityMethod: 'pointbuy',
    skills: [], expertise: [], feats: [],
    hp: { max: 10, current: 10, temp: 0 },
    inventory: [], currency: { gp: 15 },
    spells: { prepared: [], known: [] },
    slotState: {}, resourceState: {}, toggles: {},
    conditions: [], exhaustion: 0,
    deathSaves: { successes: 0, failures: 0 },
    createdAt: new Date().toISOString(),
  };
}

/* ------------------------------------------------------------------ */
/* reading a file                                                      */
/* ------------------------------------------------------------------ */

/** Whose file is this, when it is not ours? Saying so beats "invalid". */
function stranger(data) {
  const f = String(data?.format || '');
  if (f.startsWith('borealis')) return 'Borealis';
  if (f.startsWith('dnd-character-maker')) return 'Heroquill';
  if (data?.creatureProperties) return 'DiceCloud';
  return null;
}

/**
 * What is wrong with this as a hero? A list of sentences, empty when nothing.
 * `classIds` is every class the app knows.
 */
export function heroProblems(data, classIds = null) {
  if (!isObject(data)) return ['It does not hold a hero.'];
  const from = stranger(data);
  if (from) return [`It is a ${from} file, and Toon Anvil cannot read those yet.`];
  if (!Array.isArray(data.classes) || !data.classes.length || !isObject(data.abilities)) {
    return ['It is not a Toon Anvil hero: it has no class or no ability scores.'];
  }
  const out = [];
  let total = 0;
  for (const c of data.classes) {
    const level = Number(c?.level);
    if (!isObject(c) || typeof c.class !== 'string') {
      out.push('One of its classes is damaged.');
    } else if (classIds && !classIds.includes(c.class.toLowerCase())) {
      out.push(`There is no class called "${c.class}".`);
    } else if (!Number.isInteger(level) || level < 1 || level > 20) {
      out.push(`Its ${c.class} level is ${JSON.stringify(c.level) ?? 'missing'}, not 1 to 20.`);
    } else total += level;
  }
  if (total > 20) out.push(`Its levels add up to ${total}, and 20 is the most.`);
  for (const ab of ABILITIES) {
    const v = data.abilities[ab];
    if (!Number.isFinite(v) || v < 1 || v > 30) {
      out.push(`Its ${ab.toUpperCase()} is ${JSON.stringify(v) ?? 'missing'}, not 1 to 30.`);
    }
  }
  if (data.name != null && typeof data.name !== 'string') out.push('Its name is damaged.');
  for (const k of ['skills', 'expertise', 'feats', 'conditions', 'inventory', 'customFeatures']) {
    if (data[k] != null && !Array.isArray(data[k])) out.push(`Its ${k} list is damaged.`);
  }
  if (Array.isArray(data.inventory) && !data.inventory.every(isObject)) {
    out.push('Its inventory has a damaged item.');
  }
  for (const k of ['hp', 'currency', 'spells', 'slotState', 'resourceState', 'toggles',
    'deathSaves', 'abilityBonuses', 'choices']) {
    if (data[k] != null && !isObject(data[k])) out.push(`Its ${k} is damaged.`);
  }
  for (const k of ['hp', 'currency']) {
    if (isObject(data[k]) && Object.values(data[k]).some((v) => v != null
      && typeof v !== 'boolean' && !Number.isFinite(v))) out.push(`Its ${k} is damaged.`);
  }
  if (isObject(data.spells) && ['prepared', 'known'].some((k) => data.spells[k] != null
    && !Array.isArray(data.spells[k]))) out.push('Its spell list is damaged.');
  return [...new Set(out)];
}

/** A checked hero, with whatever an older file left out filled in. */
export function tidyHero(data) {
  const hero = { ...blankHero(), currency: {}, ...data };
  for (const [k, v] of Object.entries(blankHero())) if (hero[k] == null && v !== null) hero[k] = v;
  hero.spells = { ...hero.spells, prepared: hero.spells.prepared || [], known: hero.spells.known || [] };
  hero.classes = hero.classes.map((c) => ({ ...c, level: Number(c.level) }));
  if (!goodId(hero.id)) hero.id = newHeroId();
  return hero;
}

/**
 * Read a file's text. { heroes, records, events } or { error }.
 * `records` is null for a file that holds a single hero.
 */
export function readFile(text, classIds = null) {
  let data;
  try { data = JSON.parse(text); } catch {
    if (/^\s*<[\s\S]*<character\b/.test(text.slice(0, 2000))) {
      return { error: 'That is an Aurora hero, and Toon Anvil cannot read those yet.' };
    }
    return { error: 'That file is damaged, or it is not a Toon Anvil file.' };
  }
  const backup = data?.format === BACKUP_FORMAT;
  if (!backup && data?.kind !== SANDBOX) {
    const wrong = heroProblems(data, classIds);
    return wrong.length ? { error: `That file was not imported. ${wrong.join(' ')}` }
      : { heroes: [tidyHero(data)], records: null, events: [] };
  }
  if (backup && !(data.version <= BACKUP_VERSION)) {
    return { error: 'That backup was made by a newer Toon Anvil. Update this one first.' };
  }
  const from = backup ? data.records : data;
  if (!isObject(from)) return { error: 'That backup is damaged. Nothing was changed.' };
  const records = {};
  for (const kind of BACKUP_KINDS) {
    const rows = from[kind];
    if (rows == null) continue;
    // Whole or not at all: half a campaign restored in silence is worse than
    // a refusal, because nobody goes looking for the other half.
    if (!Array.isArray(rows) || !rows.every((r) => isObject(r) && goodId(r.id))) {
      return { error: `Its ${NOUNS[kind][1]} are damaged. Nothing was changed.` };
    }
    if (new Set(rows.map((r) => r.id)).size !== rows.length) {
      return { error: `Two of its ${NOUNS[kind][1]} share an id. Nothing was changed.` };
    }
    if (rows.length) records[kind] = rows;
  }
  for (const h of records.characters || []) {
    const wrong = heroProblems(h, classIds);
    if (wrong.length) {
      return { error: `${h.name || h.id} is damaged. ${wrong.join(' ')} Nothing was changed.` };
    }
  }
  const events = data.events || [];
  if (!Array.isArray(events) || !events.every((e) => isObject(e) && typeof e.type === 'string')) {
    return { error: 'Its Story is damaged. Nothing was changed.' };
  }
  return { heroes: records.characters || [], records, events, exportedAt: data.exportedAt };
}

/* ------------------------------------------------------------------ */
/* one hero                                                            */
/* ------------------------------------------------------------------ */

/** The same record, whatever order it was written in and whenever it was saved. */
function same(a, b) {
  const plain = (v) => {
    if (Array.isArray(v)) return v.map(plain);
    if (!isObject(v)) return v;
    return Object.fromEntries(Object.keys(v).sort().map((k) => [k, plain(v[k])]));
  };
  const text = ({ updatedAt, ...r }) => JSON.stringify(plain(r));
  return text(a) === text(b);
}

/** The hero already saved under this one's id: { mine, same }, or null. */
export async function clashFor(db, hero) {
  const mine = await db.get('characters', hero.id);
  return mine ? { mine, same: same(mine, hero) } : null;
}

/** The hero again, under an id of its own. */
export const asCopy = (hero) => ({
  ...hero, id: newHeroId(), name: `${hero.name || 'Unnamed'} (imported)`, ownerId: undefined,
});

/* ------------------------------------------------------------------ */
/* everything                                                          */
/* ------------------------------------------------------------------ */

/** A list as a server sends it leaves out the pictures of pages. */
const whole = (db, kind) => (db.listWhole ? db.listWhole(kind) : db.list(kind));

/** All of it, as one object. Throws rather than leave something out unsaid. */
export async function makeBackup(db, version = '') {
  const records = {};
  for (const kind of BACKUP_KINDS) {
    // eslint-disable-next-line no-await-in-loop
    const rows = await whole(db, kind);
    const bad = rows.find((r) => r._error);
    if (bad) throw new Error(`${NOUNS[kind][0]} "${bad.id}" cannot be read, so the copy would be missing it`);
    records[kind] = rows;
  }
  // Every line as written, the ones only their writer may read included:
  // restoring a copy without them would lose a player's words.
  const events = (await db.queryEvents({ limit: 0, own: '*' })).map(({ seq, ...e }) => e);
  return {
    format: BACKUP_FORMAT, version: records.pages.length || records.preps.length ? BACKUP_VERSION : 1, app: version,
    exportedAt: new Date().toISOString(), records, events,
  };
}

/** How many lines in a backup only their writer may read. */
export const privateLines = (events) => Object.values(readable(events).held).reduce((a, b) => a + b, 0);

/** What restoring would do, before it does it. */
export async function planRestore(db, file) {
  const plan = { add: [], differ: [], same: 0, events: file.events };
  for (const [kind, rows] of Object.entries(file.records)) {
    // eslint-disable-next-line no-await-in-loop
    const have = new Map((await whole(db, kind)).map((r) => [r.id, r]));
    for (const row of rows) {
      const mine = have.get(row.id);
      if (!mine) plan.add.push([kind, row]);
      else if (same(mine, row)) plan.same += 1;
      else plan.differ.push([kind, row]);
    }
  }
  return plan;
}

/**
 * Carry a plan out. Safe to run again after a failure: whatever landed the
 * first time is recognised the second.
 */
export async function restore(db, plan, { replace = false } = {}) {
  const rows = [...plan.add, ...(replace ? plan.differ : [])];
  // One campaign is being played at a time, and it is the one already here.
  const playing = (await db.list('campaigns')).some((c) => c.active
    && !rows.some(([k, r]) => k === 'campaigns' && r.id === c.id));
  for (const [kind, row] of rows) {
    // eslint-disable-next-line no-await-in-loop
    await db.put(kind, kind === 'campaigns' && playing ? { ...row, active: false } : { ...row }, null, { restore: true });
  }
  return { records: rows.length, events: await db.restoreEvents(plan.events) };
}

/* ------------------------------------------------------------------ */
/* out of a sandbox                                                    */
/* ------------------------------------------------------------------ */

const LINK_KINDS = { people: 'npcs', heroes: 'characters', pages: 'pages', maps: 'maps' };
const PLAIN = ['name', 'summary', 'text', 'title', 'kind', 'type', 'cat'];   // never an id, even where they spell one
const INSIDE = /\]\((people|heroes|pages|maps)\/([^()[\] \n]+)\)/g;

/**
 * A copy of `value` in which whatever points at a moved record points at where
 * it went. `ids` is old id -> new, `links` 'kind/old id' -> new. An id stands
 * alone, behind a prefix ("npc:npc-vex", also as a key) or in a link in a text.
 */
function repoint(value, { ids, links }) {
  const swap = (s) => {
    const [, before, id] = /^([a-z]+[:/])?([^:/\s]+)$/.exec(s) || [];
    return ids.has(id) ? (before || '') + ids.get(id) : s;
  };
  const walk = (v, key) => {
    if (Array.isArray(v)) return v.map((x) => walk(x, key));
    if (isObject(v)) return Object.fromEntries(Object.entries(v).map(([k, x]) => [swap(k), walk(x, k)]));
    if (typeof v !== 'string') return v;
    if (!PLAIN.includes(key) && swap(v) !== v) return swap(v);
    return v.replace(INSIDE, (all, kind, id) => {
      const to = links.get(`${LINK_KINDS[kind]}/${id}`);
      return to ? `](${kind}/${to})` : all;
    });
  };
  return ids.size ? walk(value) : structuredClone(value);
}

/** The records of a store and all its lines, as makeBackup reads them, without `seq`. */
export async function contentsOf(db, kinds) {
  const records = {};
  for (const kind of kinds) {
    // eslint-disable-next-line no-await-in-loop
    const rows = await db.list(kind);
    if (rows.length) records[kind] = rows;
  }
  return { records, events: (await db.queryEvents({ limit: 0, own: '*' })).map(({ seq, ...e }) => e) };
}

/**
 * Write a sandbox's work beside what `real` holds, and change nothing there: a
 * record whose id is taken by another goes in under a new one, and what points
 * at it goes along. One that is there already is left, line and record alike.
 *
 * `landed` remembers what this sandbox saved before ('kind/id' -> { id, saved }),
 * so that saving again brings that up to date, unless somebody has changed it
 * there since. Safe to run again after a failure.
 */
export async function keepIn(real, { records, events }, landed = new Map()) {
  const all = Object.entries(records).flatMap(([kind, rows]) => rows.map((row) => ({ kind, row, key: `${kind}/${row.id}` })));
  const have = {};
  // eslint-disable-next-line no-await-in-loop
  for (const kind of Object.keys(records)) have[kind] = new Map((await whole(real, kind)).map((r) => [r.id, r]));
  const at = new Map(all.map(({ key, row }) => [key, landed.get(key)?.id || row.id]));

  const moves = () => {
    const moved = all.filter(({ key, row }) => at.get(key) !== row.id);
    return { ids: new Map(moved.map(({ key, row }) => [row.id, at.get(key)])),
      links: new Map(moved.map(({ key }) => [key, at.get(key)])) };
  };
  const final = ({ kind, row, key }, to) => {
    const id = at.get(key);
    const out = { ...repoint(row, to), id };
    if (id !== row.id) out.name = `${row.name || 'Untitled'} (copy)`;
    // One campaign is being played at a time, and it is the one already there.
    if (kind === 'campaigns' && out.active && [...have[kind].values()].some((c) => c.active && c.id !== id)) out.active = false;
    return out;
  };
  const mayWrite = ({ kind, key }) => {
    const there = have[kind].get(at.get(key));
    return !there || (landed.has(key) && landed.get(key).id === there.id && same(there, landed.get(key).saved));
  };
  // A record that moves changes what points at it, which may then have to move too.
  for (let again = true; again;) {
    again = false;
    // A party chest is found by its campaign's id, so it goes where that goes.
    for (const { kind, row, key } of all) {
      const home = kind === 'chests' && at.get(`campaigns/${row.id}`);
      if (home && home !== row.id) at.set(key, home);
    }
    const to = moves();
    for (const one of all) {
      if (mayWrite(one) || same(have[one.kind].get(at.get(one.key)), final(one, to))) continue;
      at.set(one.key, `${one.row.id}-copy-${Math.random().toString(36).slice(2, 7)}`);
      again = true;
    }
  }

  const to = moves();
  const done = { records: 0, copies: 0, events: 0 };
  for (const one of all) {
    const record = final(one, to);
    const there = have[one.kind].get(record.id);
    if (there && same(there, record)) continue;
    // eslint-disable-next-line no-await-in-loop
    const saved = (await real.put(one.kind, record)) || record;
    landed.set(one.key, { id: record.id, saved: structuredClone(saved) });
    done.records += 1;
    if (!there && record.id !== one.row.id) done.copies += 1;
  }
  if (events.length) {
    // By id and moment, not whole: a line that is there may name the hero by its first id.
    const mark = (e) => `${e.id}|${e.ts}`;
    try {
      const there = new Set((await real.queryEvents({ limit: 0, own: '*' })).map(mark));
      const missing = events.filter((e) => !there.has(mark(e))).map((e) => ({ ...repoint(e, to), id: e.id }));
      if (missing.length) done.events = await real.restoreEvents(missing);
    } catch (err) {
      throw Object.assign(err, { onlyStory: true });
    }
  }
  return done;
}

/* ------------------------------------------------------------------ */
/* the server's daily copies                                           */
/* ------------------------------------------------------------------ */

/** Damaged first, then gone, then changed: the order somebody needs them in. */
export function copiesInOrder(rows) {
  const rank = { damaged: 0, gone: 1, saved: 2 };
  return [...rows].sort((a, b) => rank[a.now] - rank[b.now]
    || BACKUP_KINDS.indexOf(a.kind) - BACKUP_KINDS.indexOf(b.kind)
    || a.name.localeCompare(b.name));
}

/** What putting a copy back will do, said before it does it. */
export function restoreQuestion({ kind, name, now, updatedAt }, dayText, when = (t) => t) {
  const what = `${name} (${nounOf(kind)})`;
  if (now === 'damaged') return `Put back ${what} as it was on ${dayText}?\n\nThe damaged file is kept to one side.`;
  if (now === 'gone') return `Bring back ${what} as it was on ${dayText}?\n\nIt is not here any more, so nothing is replaced.`;
  return `Replace ${what} with how it was on ${dayText}?\n\n`
    + `This replaces what was saved ${updatedAt ? when(updatedAt) : 'last'}. Everything done to it since `
    + `${dayText} is undone. What you have now is kept as a copy of its own.`;
}

/**
 * The events a log does not hold yet. Compared whole: an event's id starts
 * again at e1 every time a page loads, so two different nights share them.
 */
export function missingEvents(have, incoming) {
  const key = ({ seq, ...e }) => JSON.stringify(Object.keys(e).sort().map((k) => [k, e[k]]));
  const seen = new Map();
  for (const e of have) { const k = key(e); seen.set(k, (seen.get(k) || 0) + 1); }
  return incoming.filter((e) => {
    const k = key(e);
    const n = seen.get(k) || 0;
    if (n) seen.set(k, n - 1);
    return !n;
  }).map(({ seq, ...e }) => e);
}
