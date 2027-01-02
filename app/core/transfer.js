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
import { inWords, isObject } from './store.js';

export const BACKUP_FORMAT = 'toon-anvil-backup';
// An older app must refuse a file it would leave something out of, and only that one. 3.0.1 reads
// up to 1, and pages and prep sheets make it 2. 3.6.1 reads up to 2, and what newer() finds makes it 3.
// 3.10 reads up to 3 and passes over a kind it does not know, so it would lose what veiled things
// are: anything in the drawer makes it 4. 3.11 reads up to 4 and would leave a talk out, and hand
// its lines to every phone: either makes it 5. 3.12 reads up to 5 and has no rules of a table: it would
// leave the DM's own out, and hand a phone all that a campaign says of them and every line: that makes it 6.
// Those before 3.18 read up to 6, and would hand a phone what secret() finds: that makes it 7.
// 3.34 reads up to 7 and knows no realm pack. It would hand a phone which one a campaign is set in: that makes it 8. Whatever
// else redact_campaign or redact_encounter (tools/table.py) learns to take out has to go in there too.
export const BACKUP_VERSION = 8;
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
  drawer: ['thing in the drawer', 'things in the drawer'],
  scenes: ['talk', 'talks'],
  'rules-dm': ['set of rules only you see', 'sets of rules only you see'],
  'rule-counts': ['list of counts for the rules', 'lists of counts for the rules'],
  realms: ['realm pack', 'realm packs'],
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
  for (const k of ['skills', 'expertise', 'feats', 'conditions', 'inventory', 'customFeatures', 'hasMaterials']) {
    if (data[k] != null && !Array.isArray(data[k])) out.push(`Its ${k} list is damaged.`);
  }
  if (Array.isArray(data.inventory) && !data.inventory.every(isObject)) {
    out.push('Its inventory has a damaged item.');
  }
  for (const k of ['hp', 'currency', 'spells', 'slotState', 'resourceState', 'toggles',
    'deathSaves', 'abilityBonuses', 'choices', 'madeSlots', 'slotTurn']) {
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

/**
 * A hero out of a backup with the numbers put right that no hero can have:
 * { hero, said }, where `said` names each. What is broken otherwise stays, for heroProblems() to say.
 */
export function mendNumbers(data) {
  const said = [];
  if (!isObject(data)) return { hero: data, said };
  const hero = structuredClone(data);
  const fit = (v, low, high, none) => (v == null || v === '' || typeof v === 'object' || !Number.isFinite(Number(v)) ? none
    : Math.max(low, Math.min(high, Math.trunc(Number(v)))));
  const put = (at, key, now, what) => {
    said.push(`${what} was ${JSON.stringify(at[key]) ?? 'missing'} and comes back as ${now}.`);
    at[key] = now;
  };
  if (Array.isArray(hero.classes) && hero.classes.length <= 20 && hero.classes.every(isObject)) {
    let left = 20;
    hero.classes.forEach((c, i) => {
      const most = left - (hero.classes.length - 1 - i);      // each class after this one keeps a level
      const now = fit(c.level, 1, most, 1);
      if (Number(c.level) !== now) put(c, 'level', now, `The ${c.class} level`);
      left -= now;
    });
  }
  if (isObject(hero.abilities)) {
    for (const ab of ABILITIES) {
      const v = hero.abilities[ab];
      if (!Number.isFinite(v) || v < 1 || v > 30) put(hero.abilities, ab, fit(v, 1, 30, 10), ab.toUpperCase());
    }
  }
  for (const k of ['hp', 'currency']) {
    for (const [key, v] of Object.entries(isObject(hero[k]) ? hero[k] : {})) {
      if (v != null && typeof v !== 'boolean' && !Number.isFinite(v)) put(hero[k], key, fit(v, -1e9, 1e9, 0), k === 'hp' ? `Hit points (${key})` : key);
    }
  }
  return { hero, said };
}

/** What a restore will have to say about these heroes, in sentences. */
export const oddHeroes = (heroes) => (heroes || []).map(readHero).filter((x) => x.word).map((x) => x.word);

/** One hero of a backup: { hero, word }. `hero` is null when it cannot come back, and `word` says what is wrong. */
function readHero(row) {
  const { hero, said } = mendNumbers(row);
  const name = typeof row.name === 'string' && row.name ? row.name : row.id;
  const wrong = heroProblems(hero);
  if (wrong.length) return { hero: null, word: `${name} is damaged and is left out. ${wrong.join(' ')} The rest of the file is good.` };
  return { hero, word: said.length ? `${name} has numbers no hero can have. ${said.join(' ')}` : '' };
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
 * `records` is null for a file that holds a single hero. A backup says in
 * `warnings` which hero has a class that is neither in it nor in `classIds`:
 * the sheet of such a hero says so and counts nothing on it. It says too which
 * hero came with impossible numbers, put right here, and which one is left out
 * because it cannot be read. One hero never keeps the rest of the file shut.
 */
export function readFile(text, classIds = null) {
  let data;
  try { data = JSON.parse(text); } catch {
    if (/^\s*<[\s\S]*<character\b/.test(text.slice(0, 2000))) {
      return { error: 'That is an Aurora hero, and Toon Anvil cannot read those yet.' };
    }
    return { error: 'That file is damaged, or it is not a Toon Anvil file.' };
  }
  if (data?.format === 'toon-anvil-campaign') {
    return { error: 'That is a file of one campaign. Open it on the DM\'s screen: press the name of the campaign at the top, then "Open a campaign file".' };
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
  const known = classIds && new Set([...classIds, ...(records.homebrew || []).filter((r) => r.kind === 'class').map((r) => r.id)]);
  const warnings = [];
  const gone = (Array.isArray(data.missing) ? data.missing : []).filter((m) => NOUNS[m?.kind] && typeof m.id === 'string');
  if (gone.length) warnings.push(`When it was saved, ${inWords(gone.map(calledIn))} could not be read and ${gone.length > 1 ? 'are' : 'is'} not in it.`);
  const heroes = [];
  const lost = [];
  for (const row of records.characters || []) {
    const { hero: h, word } = readHero(row);
    if (word) warnings.push(word);
    if (!h) { lost.push(`${row.name || row.id} is damaged. ${heroProblems(mendNumbers(row).hero).join(' ')}`); continue; }
    heroes.push(h);
    const odd = known ? [...new Set(h.classes.map((c) => c.class.toLowerCase()))].filter((id) => !known.has(id)) : [];
    if (odd.length) {
      warnings.push(`${h.name || h.id} has ${odd.length > 1 ? 'classes that are' : 'a class that is'} not in this file and not here: ${inWords(odd)}. `
        + `The hero comes back, and ${odd.length > 1 ? 'those classes count once they are' : 'that class counts once it is'} added.`);
    }
  }
  if (heroes.length) records.characters = heroes; else delete records.characters;
  const events = data.events || [];
  if (!Array.isArray(events) || !events.every((e) => isObject(e) && typeof e.type === 'string')) {
    return { error: 'Its Story is damaged. Nothing was changed.' };
  }
  // Left out one by one until nothing remains: then there is nothing to bring back.
  if (lost.length && !events.length && !Object.values(records).some((rows) => rows.length)) {
    return { error: `${lost.join(' ')} Nothing was changed.` };
  }
  return { heroes, records, events, exportedAt: data.exportedAt, ...(warnings.length ? { warnings } : {}) };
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

const some = (x) => Boolean(x && typeof x === 'object' && Object.values(x).some((v) => (Array.isArray(v) ? v.length : v)));

/** What 3.6.1 has no place for, or would hand to a phone: the drawer, trades, chests, effects, what only
 * the DM may look up, and what a person feels. */
const newer = (records) => Boolean(records.drawer?.length || records.trades?.length || records.chests?.length)
  || ['characters', 'encounters'].some((kind) => records[kind]?.some((r) => some(r.effects)))
  || Boolean(records.npcs?.some((r) => isObject(r.social)))
  || Object.values(records).some((rows) => rows.some((r) => r.dmOnly));

const OF_A_TALK = ['social_move', 'social_turn', 'social_end'];

const OF_A_RULE = ['rule_changed', 'rule_step', 'rule_roll'];
const hasRules = (records, events) => Boolean(records['rules-dm']?.length || records['rule-counts']?.length)
  || Boolean(records.campaigns?.some((r) => some(r.tableRules?.set) || some(r.tableRules?.own))) || events.some((e) => OF_A_RULE.includes(e.type));

/** What only the DM may read, in a field that no app before 3.18 takes out for a player: passages of the book, how a
 * campaign ended, what was filed or came off a map maker's file, what the world engine was asked for, whose a region is, and of a fight the odds and the DM's notes. */
const secret = (records) => Boolean(records.campaigns?.some((c) => ['voice', 'life', 'filed', 'fromWorlds', 'timeBack', 'worldHistory'].some((k) => some(c[k]))
    || (Array.isArray(c.regions) && c.regions.some((r) => r?.heldBy)))
  || records.encounters?.some((f) => Object.keys(f.near || {}).length || Object.keys(f.odds?.rows || {}).length || (Array.isArray(f.combatants) && f.combatants.some((c) => c?.dmNote))));

/** The oldest number that is true of these records and lines. */
const versionFor = (records, events) => (records.realms?.length || records.campaigns?.some((c) => some(c.realm)) ? 8 : secret(records) ? 7 : hasRules(records, events) ? 6 : records.scenes?.length || events.some((e) => OF_A_TALK.includes(e.type)) ? 5
  : records.drawer?.length ? 4 : newer(records) ? 3 : records.pages?.length || records.preps?.length ? 2 : 1);

/** A sandbox as a file. It has no number, so one with something newer in it goes out as a backup, which has. */
export const sandboxFile = ({ records, events }) => (versionFor(records, events) > 2
  ? { format: BACKUP_FORMAT, version: versionFor(records, events), exportedAt: new Date().toISOString(), records, events }
  : { kind: SANDBOX, exported: new Date().toISOString(), ...records, events });

/** A record of a backup in words: 'hero "kim"'. */
export const calledIn = ({ kind, id }) => `${nounOf(kind)} "${id}"`;

/**
 * All of it, as one object. Throws rather than leave something out unsaid: `missing` of the error
 * is every record that cannot be read, as { kind, id }. With `without` they are left out and the
 * file says so itself, for whoever brings it back.
 */
export async function makeBackup(db, version = '', { without = false } = {}) {
  const records = {};
  const missing = [];
  for (const kind of BACKUP_KINDS) {
    // eslint-disable-next-line no-await-in-loop
    const rows = await whole(db, kind);
    missing.push(...rows.filter((r) => r._error).map((r) => ({ kind, id: String(r.id) })));
    records[kind] = rows.filter((r) => !r._error);
  }
  if (missing.length && !without) {
    throw Object.assign(new Error(`${inWords(missing.map(calledIn))} cannot be read, so the copy would be missing ${missing.length > 1 ? 'them' : 'it'}`), { missing });
  }
  // Every line as written, the ones only their writer may read included:
  // restoring a copy without them would lose a player's words.
  const events = (await db.queryEvents({ limit: 0, own: '*' })).map(({ seq, ...e }) => e);
  return {
    format: BACKUP_FORMAT, version: versionFor(records, events), app: version,
    exportedAt: new Date().toISOString(), ...(missing.length ? { missing } : {}), records, events,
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
/** Found by their campaign's id, so they go where it goes and stand beside no other. They have no name. */
const WITH_CAMPAIGN = ['chests', 'rules-dm', 'rule-counts'];
const PLAIN = ['name', 'summary', 'text', 'title', 'kind', 'type', 'cat', 'after', 'say', 'claim'];   // never an id, even where they spell one
const INSIDE = /\]\((people|heroes|pages|maps)\/([^()[\] \n]+)\)/g;

/**
 * A copy of `value` in which whatever points at a moved record points at where
 * it went. `ids` is old id -> new, `links` 'kind/old id' -> new. An id stands
 * alone, behind a prefix ("npc:npc-vex", also as a key) or in a link in a text.
 */
export function repoint(value, { ids, links }) {
  const swap = (s) => {
    // "person:npc-1", and on a living map also "cue:speak:person:npc-1" and "foe:own-1#2" (core/living-map.js).
    const [, before, id, after] = /^((?:[a-z]+[:/])*)([^:/\s#~]+)([#~][^:/\s]*)?$/.exec(s) || [];
    return ids.has(id) ? before + ids.get(id) + (after || '') : s;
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

const listOf = (x) => (Array.isArray(x) ? x : []);
const qtyOf = (x) => Math.max(1, Math.floor(Number(x.qty)) || 1);
const withQty = (x, n) => (qtyOf(x) === n ? x : { ...x, qty: n });

/**
 * A sandbox's party chest put into the one that is there. It is found by its
 * campaign, so it cannot stand beside it under another id. What came into the
 * sandbox's since `before`, as it was last saved, goes in, what was taken out
 * goes out, and the rest of `there` stays. `named` keeps which thing got
 * another id because its own was taken.
 */
function intoChest(there, now, before, named) {
  const byId = (chest) => {
    const out = new Map();
    for (const x of listOf(chest?.inventory).filter(isObject)) {
      const id = named.get(x.id) || x.id;
      let key = id || JSON.stringify(x);
      while (out.has(key)) key += '+';
      out.set(key, id ? { ...x, id } : x);
    }
    return out;
  };
  const was = byId(before);
  const mine = byId(now);
  const inventory = [];
  for (const x of listOf(there.inventory).filter(isObject)) {
    const id = x.id || JSON.stringify(x);
    const had = was.get(id);
    const has = mine.get(id);
    if (had) {
      const n = qtyOf(x) + (has ? qtyOf(has) : 0) - qtyOf(had);
      if (n > 0) inventory.push(withQty(has && same(withQty(x, 1), withQty(had, 1)) ? has : x, n));
      mine.delete(id);
    } else {
      inventory.push(x);
      if (!has) continue;
      mine.delete(id);
      if (same(x, has)) continue;
      const other = `${id}-${Math.random().toString(36).slice(2, 7)}`;
      named.set(id, other);
      mine.set(other, { ...has, id: other });
    }
  }
  for (const [id, x] of mine) {
    // Taken out over there since: only what was added here is new.
    const n = qtyOf(x) - (was.has(id) ? qtyOf(was.get(id)) : 0);
    if (n > 0) inventory.push(withQty(x, n));
  }
  const currency = { ...there.currency };
  for (const c of new Set([...Object.keys(now.currency || {}), ...Object.keys(before?.currency || {})])) {
    const more = (Number(now.currency?.[c]) || 0) - (Number(before?.currency?.[c]) || 0);
    if (more) currency[c] = Math.max(0, (Number(currency[c]) || 0) + more);
  }
  return { ...there, inventory, currency };
}

/**
 * Write a sandbox's work beside what `real` holds, and change nothing there: a
 * record whose id is taken by another goes in under a new one, and what points
 * at it goes along. One that is there already is left, line and record alike.
 * A party chest is the one thing that is put together: see intoChest(). The
 * rules of a table are not: beside others, their campaign goes in as a copy.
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
    // Not a chest: its id is its campaign's or 'party', and both words mean something else everywhere else.
    const moved = all.filter(({ kind, key, row }) => !WITH_CAMPAIGN.includes(kind) && at.get(key) !== row.id);
    return { ids: new Map(moved.map(({ key, row }) => [row.id, at.get(key)])),
      links: new Map(moved.map(({ key }) => [key, at.get(key)])) };
  };
  const final = ({ kind, row, key }, to) => {
    const id = at.get(key);
    const out = { ...repoint(row, to), id };
    // What lies in the drawer has no name of its own: the thing in it has.
    // A talk has a title.
    if (id !== row.id && kind === 'scenes') out.title = `${row.title || 'A talk'} (copy)`;
    else if (id !== row.id && !WITH_CAMPAIGN.includes(kind) && kind !== 'drawer') out.name = `${row.name || 'Untitled'} (copy)`;
    // Nobody asked for one that was on in the sandbox to be on the phones here.
    const there = have[kind].get(id);
    if (kind === 'scenes' && out.state === 'live' && !(there && same(there, out))) out.state = 'ready';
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
    for (const { kind, row, key } of all) if (WITH_CAMPAIGN.includes(kind)) at.set(key, at.get(`campaigns/${row.id}`) || at.get(key));
    const to = moves();
    for (const one of all) {
      if (one.kind === 'chests' || mayWrite(one) || same(have[one.kind].get(at.get(one.key)), final(one, to))) continue;
      // Other rules are there already. Neither table plays by the other's, so the campaign moves and takes these along.
      const key = WITH_CAMPAIGN.includes(one.kind) ? `campaigns/${one.row.id}` : one.key;
      if (!at.has(key)) continue;
      at.set(key, `${one.row.id}-copy-${Math.random().toString(36).slice(2, 7)}`);
      again = true;
      if (key !== one.key) break;
    }
  }

  /**
   * True when something was written. Each write leaves a mark in the chest's
   * `saves`: when only the answer was lost, that says it is in there already,
   * also when somebody took a coin out since.
   */
  const keepChest = async (key, record, found) => {
    let there = found;
    for (let tries = 0; ; tries += 1) {
      if (there?._error) throw new Error('the party chest in your library cannot be read');
      let last = landed.get(key)?.id === record.id ? landed.get(key) : { named: new Map() };
      const arrived = last.tried?.findLast((t) => there?.saves?.includes(t.mark));
      if (arrived) last = { id: record.id, ...arrived };
      // The very same one, by the ids of its things. Coins have none.
      else if (!last.held && record.inventory?.some((x) => x?.id) && there && same(there, { ...record, saves: there.saves })) last = { ...last, held: record };
      const named = new Map(last.named);
      const next = there ? intoChest(there, record, last.held, named) : { ...record };
      const kept = { id: record.id, held: structuredClone(record), named };
      if (there && same(there, next)) { landed.set(key, kept); return false; }
      const mark = Math.random().toString(36).slice(2, 12);
      next.saves = [...listOf(there?.saves), mark].slice(-8);
      landed.set(key, { ...last, id: record.id, tried: [...(last.tried || []), { mark, held: kept.held, named }] });
      try {
        // Only onto what was read: somebody may be at that chest now.
        // eslint-disable-next-line no-await-in-loop
        const put = there ? { made: true, record: await real.put('chests', next, there, { check: true }) } : await real.add('chests', next);
        if (put.made) { landed.set(key, kept); return true; }
        there = put.record;
      } catch (err) {
        if (!err.stored || tries > 4) throw err;
        there = err.stored;
      }
    }
  };

  const to = moves();
  const done = { records: 0, copies: 0, events: 0 };
  for (const one of all) {
    const record = final(one, to);
    const there = have[one.kind].get(record.id);
    if (one.kind === 'chests') {
      // eslint-disable-next-line no-await-in-loop
      if (await keepChest(one.key, record, there)) done.records += 1;
      continue;
    }
    if (there && (same(there, record) || (WITH_CAMPAIGN.includes(one.kind) && !mayWrite(one)))) continue;
    // eslint-disable-next-line no-await-in-loop
    const saved = (await real.put(one.kind, record)) || record;
    landed.set(one.key, { id: record.id, saved: structuredClone(saved) });
    done.records += 1;
    if (!there && record.id !== one.row.id && !WITH_CAMPAIGN.includes(one.kind)) done.copies += 1;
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
