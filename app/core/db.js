/**
 * Storage layer.
 *
 * Two adapters behind one interface, chosen at boot:
 *
 *   ServerAdapter    talks to serve.py; records land as readable JSON files on
 *                    disk, one dataset for every browser and phone at the table.
 *   IndexedDBAdapter  no server required, origin-local, unlimited quota.
 *
 * Everything above this file is adapter-agnostic: records are read and written
 * here and nowhere else. The table, the live feed, the shelf and the providers
 * ask the server for what is no record, in files of their own.
 */

/**
 * Record kinds.
 *
 * The `custom-*` kinds hold content ingested from a dropped PDF or written by
 * hand - monsters, magic items and spells that sit alongside the SRD rather
 * than inside it. Kept as separate stores rather than mixed into the
 * compendium files so that the bundled SRD data stays exactly as shipped and
 * can be rebuilt at any time without taking somebody's homebrew with it.
 */
export const KINDS = ['characters', 'campaigns', 'homebrew', 'npcs', 'pages', 'preps', 'shops', 'maps',
  'encounters',
  'custom-monsters', 'custom-items', 'custom-spells', 'trades', 'chests', 'drawer', 'scenes',
  'rules-dm', 'rule-counts', 'realms', 'profiles'];

/** Which compendium each custom store extends. */
export const CUSTOM_KINDS = {
  'custom-monsters': 'monsters',
  'custom-items': 'magic-items',
  'custom-spells': 'spells',
};

const DB_NAME = 'toon-anvil';
const DB_VERSION = 8;         // 2: pages, 3: prep sheets, 4: trades, 5: the drawer, 6: talks, 7: the rules of a table, 8: realm packs
const EVENT_STORE = 'events';

/* ------------------------------------------------------------------ */
/* IndexedDB                                                           */
/* ------------------------------------------------------------------ */

const OTHER_TAB = 'an older Toon Anvil is open in another tab, and has to be closed first';

/**
 * A new version of the store waits for every tab that has the old one open,
 * and 3.0.0 does not let go by itself. `onWait` is told, so that somebody can
 * be asked to close it, and the store opens by itself when they have. Without
 * it the answer is a refusal and not a wait with no end.
 */
function idbOpen(onWait = null) {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    let late = false;
    req.onblocked = () => {
      if (onWait) { onWait(); return; }
      late = true;
      reject(fault({ why: OTHER_TAB }));
    };
    req.onupgradeneeded = () => {
      const db = req.result;
      for (const kind of KINDS) {
        if (!db.objectStoreNames.contains(kind)) {
          db.createObjectStore(kind, { keyPath: 'id' });
        }
      }
      if (!db.objectStoreNames.contains(EVENT_STORE)) {
        const store = db.createObjectStore(EVENT_STORE, {
          keyPath: 'seq', autoIncrement: true,
        });
        store.createIndex('characterId', 'characterId');
        store.createIndex('campaignId', 'campaignId');
        store.createIndex('ts', 'ts');
      }
    };
    req.onsuccess = () => {
      const db = req.result;
      if (late) { db.close(); return; }
      // The next version must not wait for this tab.
      db.onversionchange = () => db.close();
      resolve(db);
    };
    req.onerror = () => reject(req.error?.name === 'VersionError'
      ? fault({ why: 'a newer Toon Anvil has used the storage on this device. Update this one' }, req.error) : req.error);
  });
}

function tx(db, store, mode, fn) {
  return new Promise((resolve, fail) => {
    const reject = (err) => fail(mode === 'readwrite' ? fault({
      why: err?.name === 'QuotaExceededError' ? 'this device is full'
        : 'this device could not keep it' }, err) : err);
    let t;
    try { t = db.transaction(store, mode); } catch (err) {
      // Closed for a newer version in another tab (onversionchange above).
      fail(err.name === 'InvalidStateError'
        ? fault({ why: 'a newer Toon Anvil is open in another tab. Reload this page', method: mode === 'readonly' ? 'GET' : 'PUT' }, err) : err);
      return;
    }
    const s = t.objectStore([].concat(store)[0]);
    let out;
    try { out = fn(s, t); } catch (err) { reject(err); return; }
    // A record that is not there is undefined, and not the request that asked for it.
    t.oncomplete = () => resolve(out instanceof IDBRequest ? out.result : out);
    t.onerror = () => reject(t.error);
    t.onabort = () => reject(t.error);
  });
}

/**
 * The events a query asks for, out of a whole log. The limit counts matches:
 * cutting first and filtering after is how a chart of purchases loses its
 * early days to the dice rolled since. No limit, or 0, is all of them - the
 * server's rule too (read_events in serve.py).
 */
export function pickEvents(all, { characterId, campaignId, type, since, limit = 0 } = {}) {
  const types = type ? [].concat(type) : null;
  const from = since ? Date.parse(since) : null;
  const out = all.filter((e) => (!types || types.includes(e.type))
    && (!characterId || e.characterId === characterId)
    && (!campaignId || e.campaignId === campaignId)
    && (from === null || Date.parse(e.ts) >= from));
  return limit > 0 && Number.isFinite(limit) ? out.slice(-limit) : out;
}

/**
 * What a player writes in their own words says who it is `for`: "me", "dm"
 * (them and the DM) or "party", which is also what no word at all means. The
 * log is never rewritten, so a change of mind is an event of its own that
 * names the line. tools/table.py is the same rule for a server's log, and
 * tests/test_private.py compares the lists.
 */
export const HAS_READERS = ['secret_learned', 'secret_used', 'journal'];
export const READERS_CHANGED = 'readers_changed';
// What a player suggests to the DM, and what became of it, a move in a talk, and
// the lines of a check the DM asks for (core/checks.js).
// In no list that did not ask for them by type: they are in nobody's story and no total.
export const SUGGESTED = ['suggestion', 'suggestion_answered', 'social_move',
  'check_called', 'check_answered', 'check_closed'];
const lineKey = (ev, line) => JSON.stringify([ev.characterId, line.id, line.ts]);

/**
 * A log as it may be read here: { events, held }. `own` is the hero in hand,
 * who also gets the lines only they may read; '*' is every line as written,
 * for a backup. `held` counts the lines left out, by campaign.
 */
export function readable(all, own = null, type = null) {
  if (own === '*') return { events: all, held: {} };
  const asides = Boolean(type) && [].concat(type).some((t) => SUGGESTED.includes(t));
  const changed = new Map();
  for (const e of all) if (e.type === READERS_CHANGED) changed.set(lineKey(e, e.payload || {}), e.payload?.for);
  const held = {};
  const events = [];
  for (const ev of all) {
    if (ev.type === READERS_CHANGED || (!asides && SUGGESTED.includes(ev.type))) continue;
    if (!HAS_READERS.includes(ev.type)) { events.push(ev); continue; }
    const now = changed.size ? changed.get(lineKey(ev, ev)) : undefined;
    const who = now ?? ev.for ?? 'party';
    if (who === 'party' || who === 'dm' || (own && ev.characterId === own)) {
      events.push(now === undefined ? ev : { ...ev, for: now });
    } else held[ev.campaignId || ''] = (held[ev.campaignId || ''] || 0) + 1;
  }
  return { events, held };
}

/** Past events, oldest first, that this log does not already hold. */
async function pastEvents(have, incoming) {
  // Imported when asked for: transfer.js needs KINDS from this file.
  const { missingEvents } = await import('./transfer.js');
  return missingEvents(have, incoming)
    .sort((a, b) => String(a.ts || '').localeCompare(String(b.ts || '')));
}

export function changedKeys(a, b) {
  return [...new Set([...Object.keys(a), ...Object.keys(b)])].filter((k) => k !== 'updatedAt'
    && !k.includes(',') && JSON.stringify(a[k]) !== JSON.stringify(b[k]));
}

/** eventsAfter() for a store that hands over its whole log at once. */
const allAgain = (log, filter) => {
  const { events, held } = readable(log, filter?.own);
  return { events: pickEvents(events, filter), cursor: '', reset: true, held };
};

/* ------------------------------------------------------------------ */
/* a save that failed, in words                                        */
/* ------------------------------------------------------------------ */

const LOST = 'the server is not answering';
const sentence = (s) => s.replace(/^./, (c) => c.toUpperCase()).replace(/[^.!?]$/, '$&.');
// Said by the server to whoever wrote the request, not to whoever pressed.
const NOT_FOR_PEOPLE = /json|endpoint|payload|\bbad\b|\w(Error|Exception)\b/;

/**
 * The one place a request that failed is put into words for the person at the
 * screen. Every screen shows `message` as it is. Nobody reads a method, a path
 * or a status number: those are in `detail`, for the console.
 *
 * `why` is the reason alone, for a sentence of the caller's own. `unsaved`
 * says somebody's work was not kept, so app.js tells them when nobody else did.
 */
function fault({ method = 'PUT', path = '', status = 0, said = '', why = '' }, cause = null) {
  const lost = !status && !why;
  const reason = NOT_FOR_PEOPLE.test(said) ? '' : said.replace(/^not saved( - |: )/, '').replace(/\.$/, '');
  const because = why || (lost ? LOST : reason || 'the server could not do that');
  const story = method === 'POST' && path.startsWith('/api/events');
  const what = method === 'GET' ? 'That did not load' : method === 'DELETE' ? 'Not removed'
    : story ? 'Not saved in the Story' : 'Not saved';
  // A refusal is a whole answer. After anything else, say what did not happen.
  // What the Story missed has often happened all the same, and "try again"
  // would be the same hit twice. notSaved() is for a screen where it has not.
  const whole = reason && status >= 400 && status < 500 && !/^not saved/.test(said);
  const text = whole ? sentence(reason)
    : `${what}: ${because}.${story || (reason && !lost) ? '' : ' Try again.'}`;
  // Still a TypeError when the line dropped: again() tells the two apart by it.
  const err = Object.assign(new (lost ? TypeError : Error)(text), {
    why: because, detail: `${method} ${path} -> ${status || cause}${said ? ` - ${said}` : ''}`,
    unsaved: method !== 'GET', whole,
  });
  if (cause) err.cause = cause;
  return err;
}

/** The words for a screen that keeps what was typed, to be sent once more. */
export const notSaved = (err) => (err?.why && !err.whole ? `Not saved: ${err.why}. Try again.`
  : String(err?.message || err));

/** AbortSignal.timeout, for phones too old to have it (iOS 15, Chrome 102). */
function endsAfter(ms) {
  const stop = new AbortController();
  setTimeout(() => stop.abort(), ms);
  return stop.signal;
}

/* When something was last kept, from this screen: { at, lost }. `lost` is true while the last save did not arrive. */
let keptNow = { at: 0, lost: false };
const hearKept = new Set();
const setKept = (now) => { keptNow = now; for (const fn of hearKept) fn(now); };
export const lastKept = () => keptNow;
export const onKept = (fn) => { hearKept.add(fn); };
const SAVES = /^\/api\/(characters|campaigns?|encounters|events|pages|npcs|maps|scenes|buy|give|land|homebrew|custom-)/;

class IndexedDBAdapter {
  constructor() { this.mode = 'local'; this.label = 'This device'; }

  async init(onWait = null) { this.db = await idbOpen(onWait); return this; }

  async list(kind) {
    return tx(this.db, kind, 'readonly', (s) => s.getAll());
  }
  async get(kind, id) {
    return tx(this.db, kind, 'readonly', (s) => s.get(id));
  }
  async put(kind, record) {
    record.updatedAt = new Date().toISOString();
    await tx(this.db, kind, 'readwrite', (s) => s.put(record));
    setKept({ at: Date.now(), lost: false });
    return record;
  }
  async add(kind, record) {
    record.updatedAt = new Date().toISOString();
    let made = true;
    const kept = await tx(this.db, kind, 'readwrite', (s) => {
      const had = s.get(record.id);
      had.onsuccess = () => { made = !had.result; if (made) s.add(record); };
      return had;
    });
    return { made, record: made ? record : kept };
  }
  async del(kind, id) {
    await tx(this.db, kind, 'readwrite', (s) => s.delete(id));
    return true;
  }
  async appendEvents(events) {
    await tx(this.db, EVENT_STORE, 'readwrite', (s) => {
      for (const ev of events) s.add(ev);
    });
    return events.length;
  }
  /** Records of several kinds and their lines in the log: all of it is kept, or none. */
  async putTogether(files, events) {
    const at = new Date().toISOString();
    const names = [...new Set([...files.map(([kind]) => kind), EVENT_STORE])];
    await tx(this.db, names, 'readwrite', (_s, t) => {
      for (const [kind, record] of files) t.objectStore(kind).put({ ...record, updatedAt: at });
      for (const ev of events) t.objectStore(EVENT_STORE).add(ev);
    });
  }
  async #log() { return tx(this.db, EVENT_STORE, 'readonly', (st) => st.getAll()); }
  /** History goes in FRONT: the log is read as oldest first. */
  async restoreEvents(events) {
    const have = await this.#log();
    const past = await pastEvents(have, events);
    const first = Math.min(1, ...have.map((e) => e.seq));
    await tx(this.db, EVENT_STORE, 'readwrite', (s) => {
      past.forEach((ev, i) => s.add({ ...ev, seq: first - past.length + i }));
    });
    return past.length;
  }
  async queryEvents(filter = {}) { return pickEvents(readable(await this.#log(), filter.own, filter.type).events, filter); }
  async eventsAfter(_cursor, filter) { return allAgain(await this.#log(), filter); }
}

/* ------------------------------------------------------------------ */
/* Memory (headless)                                                   */
/* ------------------------------------------------------------------ */

/**
 * In-memory adapter for the campaign emulator.
 *
 * A simulated campaign generates tens of thousands of events that nobody will
 * ever read individually - only the aggregate matters. Writing them through
 * IndexedDB would dominate the runtime and pollute real data, so the sim gets
 * a store that lives and dies with the run. Same interface, so events.js and
 * the rest of the app are none the wiser.
 */
export class MemoryAdapter {
  constructor() {
    this.mode = 'memory';
    this.label = 'in-memory (simulation)';
    this.stores = new Map(KINDS.map((k) => [k, new Map()]));
    this.events = [];
  }

  async init() { return this; }

  async list(kind) { return [...(this.stores.get(kind)?.values() || [])]; }

  async get(kind, id) { return this.stores.get(kind)?.get(id); }

  async put(kind, record) {
    if (!this.stores.has(kind)) this.stores.set(kind, new Map());
    record.updatedAt = new Date().toISOString();
    this.stores.get(kind).set(record.id, record);
    return record;
  }

  async add(kind, record) {
    const had = await this.get(kind, record.id);
    return had ? { made: false, record: had } : { made: true, record: await this.put(kind, record) };
  }

  async del(kind, id) { return Boolean(this.stores.get(kind)?.delete(id)); }

  async appendEvents(events) {
    this.events.push(...events);
    return events.length;
  }

  async restoreEvents(events) {
    const past = await pastEvents(this.events, events);
    this.events = [...past, ...this.events];
    return past.length;
  }

  async queryEvents(filter = {}) { return pickEvents(readable(this.events, filter.own, filter.type).events, filter); }

  async eventsAfter(_cursor, filter) { return allAgain(this.events, filter); }

  async putTogether(files, events) {
    for (const [kind, record] of files) this.stores.get(kind).set(record.id, { ...record, updatedAt: new Date().toISOString() });
    this.events.push(...events);
  }

  /** Drop everything - called between simulated campaigns. */
  reset() {
    for (const store of this.stores.values()) store.clear();
    this.events.length = 0;
  }
}

/* ------------------------------------------------------------------ */
/* Server                                                              */
/* ------------------------------------------------------------------ */

/**
 * What a hero must look like for every screen to open them: HERO in
 * tools/shape.py, which refuses to save any other, and the effects laid on them. One that was saved before
 * that is read without the parts that are of the wrong kind, because a single
 * hero like that stopped the DM's whole app.
 */
const PLAINS = { '': 'plain' };
const RULE = {
  value: 'steps', max: 'steps', count: 'table', byLevel: { '': ['word'] }, options: [{}],
  skills: ['word'], values: ['word'], types: ['word'], conditions: ['word'], abilities: ['word'], scope: ['word'],
};
const SOUND = {
  name: 'word', story: 'word', speed: 'plain', acBonus: 'plain', initiativeBonus: 'plain', exhaustion: 'plain',
  spellcastingAbility: 'plain',
  classes: [{ class: 'word', subclass: 'word', level: 'plain' }],
  skills: ['word'], expertise: ['word'], savingThrows: ['word'], conditions: ['word'], feats: ['any'], pins: ['word'],
  inventory: [{ name: 'word', damage: 'word', qty: 'plain', effects: [RULE] }],
  customFeatures: [{ name: 'word', text: 'word', effects: [RULE] }],
  effects: [{}],
  hp: PLAINS, currency: PLAINS, abilities: PLAINS, abilityBonuses: PLAINS, deathSaves: PLAINS,
  spells: { prepared: ['any'], known: ['any'] },
  slotState: {}, resourceState: {}, toggles: {}, choices: {},
  // What the hero is making with a tool (core/crafting.js), or nothing.
  making: { id: 'word', tool: 'word', name: 'word', campaignId: 'word', days: 'plain', workers: 'plain', done: 'plain',
    since: 'plain', paidCp: 'plain', item: { name: 'word', qty: 'plain' } },
};
const NOT_NAMES = ['toString', 'valueOf', 'toJSON', '__proto__', 'constructor', 'hasOwnProperty'];
const isRecord = (v) => Boolean(v) && typeof v === 'object' && !Array.isArray(v);

/** `value` without what is not of its kind, or undefined when none of it is. */
function soundPart(value, kind) {
  if (value === null || value === undefined || kind === 'any') return value;
  if (kind === 'word') return typeof value === 'string' ? value : undefined;
  if (kind === 'table' || (kind === 'steps' && Array.isArray(value))) {
    // Whole or not at all: a table without one of its rows says something else.
    return Array.isArray(value) && value.length && value.every((row) => Array.isArray(row)
      && row.every((v) => v !== null && typeof v !== 'object')) ? value : undefined;
  }
  if (kind === 'plain' || kind === 'steps') return typeof value !== 'object' ? value : undefined;
  if (Array.isArray(kind)) {
    if (!Array.isArray(value)) return undefined;
    return value.map((v) => soundPart(v, kind[0])).filter((v) => v !== null && v !== undefined);
  }
  if (!isRecord(value)) return undefined;
  for (const k of '' in kind ? Object.keys(value) : Object.keys(kind)) {
    const now = soundPart(value[k], kind[k] ?? kind['']);
    if (now === undefined) delete value[k]; else value[k] = now;
  }
  return value;
}

/** A hero as they came off the wire, made fit to be opened. Changed in place. */
export const soundHero = (hero) => soundAs(hero, SOUND);

/** The same for any record, by a list of kinds like SOUND: a talk has one in scenes.js. */
export function soundAs(record, kinds) {
  if (!isRecord(record)) return record;
  const left = [record];
  while (left.length) {
    const here = left.pop();
    for (const k of Object.keys(here)) {
      if (NOT_NAMES.includes(k)) delete here[k];
      else if (here[k] && typeof here[k] === 'object') left.push(here[k]);
    }
  }
  return soundPart(record, kinds);
}

class ServerAdapter {
  constructor(base) {
    this.base = base.replace(/\/$/, '');
    this.mode = 'server';
    this.label = this.base;
    this.heroes = new Map();   // the newest copy of each hero seen here
  }

  /**
   * Answers do not arrive in the order they were asked for. A list read before
   * a hit and delivered after it would put the old number back on the screen,
   * and the next hit would start from it. So a hero never goes back in time.
   */
  #newest(read) {
    const hero = soundHero(read);
    const had = this.heroes.get(hero?.id);
    if (had && String(hero.updatedAt || '') < String(had.updatedAt || '')) return had;
    if (hero?.id) this.heroes.set(hero.id, hero);
    return hero;
  }

  /**
   * Two parts of a screen that ask for the same at the same moment get one answer, each its
   * own copy of it. Only while it is on its way, and not once something was saved here or
   * was heard from the table since: then whoever asks wants what there is after that.
   */
  asked = new Map();

  #json(path, opts = {}) {
    if (Object.keys(opts).length) {
      const over = () => this.asked.clear();
      if (!opts.method || opts.method === 'GET') return this.#send(path, opts);
      over();
      return this.#send(path, opts).finally(over);
    }
    const key = `${path} ${JSON.stringify(authHeaders())}`;
    let one = this.asked.get(key);
    if (!one) {
      one = this.#send(path, {}, true).finally(() => { if (this.asked.get(key) === one) this.asked.delete(key); });
      this.asked.set(key, one);
    }
    return one.then((text) => JSON.parse(text));
  }

  /** `wait`: no answer in so many ms is a lost one, for whoever cannot stand still for minutes. */
  async #send(path, { wait = 0, ...opts } = {}, plain = false) {
    const method = opts.method || 'GET';
    const silent = (err) => { throw err instanceof TypeError || (wait && err.name === 'AbortError') ? fault({ method, path }, err) : err; };
    const res = await fetch(this.base + path, {
      headers: {
        'Content-Type': 'application/json',
        'X-Toon-Client': CLIENT_ID,
        'X-Toon-App': '3.7',       // it knows what others lay on a hero: hp_from_old_page() in giving.py
        ...authHeaders(),
      },
      ...(wait ? { signal: endsAfter(wait) } : {}),
      ...opts,
    }).catch((err) => { if (method !== 'GET' && SAVES.test(path)) setKept({ ...keptNow, lost: true }); return silent(err); });
    if (res.ok && method !== 'GET' && SAVES.test(path)) setKept({ at: Date.now(), lost: false });
    if (!res.ok) {
      const body = await res.json().catch(() => null);
      const err = fault({ method, path, status: res.status, said: String(body?.error || '') });
      err.status = res.status;
      err.refused = res.status === 401 || res.status === 403;
      if (body?.waiting) err.waiting = true;      // no table is open: not now, and not never
      err.damaged = body?.error === 'unreadable record';   // asking again will not mend it
      // 409: the record as it stands, for whoever has to try again.
      if (res.status === 409 && body?.record) err.stored = body.record;
      // And of a save that was applied: whose records moved, and whose sheet is lost.
      if (body?.moved) err.moves = body.moved;
      if (body?.lost) err.lost = body.lost;
      throw err;
    }
    return (plain ? res.text() : res.json()).catch(silent);
  }

  async init() {
    // Given up on after a while: a phone on dying wifi can wait for minutes.
    const health = await this.#json('/api/health',
      { cache: 'no-store', signal: endsAfter(8000) });
    if (!health?.ok) throw new SyntaxError('that is not a Toon Anvil server');
    return this;
  }

  async list(kind) {
    const rows = await this.#json(`/api/${kind}`);
    return kind === 'characters' ? rows.map((r) => this.#newest(r)) : rows;
  }

  async get(kind, id, { wait = 0 } = {}) {
    // Only "there is no such record" is an answer. A refusal, a broken server
    // and a dropped wifi used to come back as the same undefined, so a blip
    // read as "the fight is over" and the screen believed it.
    try {
      const rec = await this.#json(`/api/${kind}/${encodeURIComponent(id)}`, { wait });
      return kind === 'characters' ? this.#newest(rec) : rec;
    } catch (err) {
      if (err.status === 404) return undefined;
      throw err;
    }
  }

  /**
   * The picture of a map or a page, from the address its record gives: a src for <img>.
   * One that may hold a script (an SVG) is made a data: address, because a
   * blob: one opened in a tab of its own would run it as this app.
   */
  async picture({ url, type }) {
    const res = await fetch(this.base + url, { headers: authHeaders() });
    if (!res.ok) throw new Error(`picture -> ${res.status}`);
    const bytes = await res.blob();
    if (/^image\//.test(bytes.type)) return URL.createObjectURL(bytes);
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(new Blob([bytes], { type }));
    });
  }

  /**
   * `base` is the record this edit started from. With it, only what changed
   * is written, and what comes back holds whatever anyone else changed
   * meanwhile. Without it the record is written whole.
   *
   * With `check` too, the server says 409 instead of writing over a field
   * somebody else changed since `base`. changeRecord() below is the caller.
   * `sure`: fields it asks about even when they are not changed here, or not there.
   * `restore`: it comes out of a backup, so what lay on a fight comes along.
   * `knows`: every field of a fight this page writes. One that is not here and
   * not in that list is kept: only a newer page can have written it.
   */
  async put(kind, record, base = null, { check = false, wait = 0, restore = false, sure = [], knows = null } = {}) {
    const keys = base ? [...new Set([...changedKeys(base, record), ...sure])] : [];
    if (check && !keys.length) return base;
    // Out of a backup it is put back as it was: nothing ends or begins by it.
    const only = keys.length ? `?changed=${encodeURIComponent(keys.join(','))}` : restore ? '?restore=1' : '';
    const body = check
      ? { ...record, _was: Object.fromEntries(keys.map((k) => [k, base[k]])), ...(knows ? { _knows: knows } : {}) } : record;
    try {
      const out = await this.#json(`/api/${kind}/${encodeURIComponent(record.id)}${only}`, {
        method: 'PUT', body: JSON.stringify(body), wait,
      });
      if (!out?.record) return record;
      return kind === 'characters' ? this.#newest(out.record) : out.record;
    } catch (err) {
      // What the server holds is the truth, whatever its date says.
      if (err.stored && kind === 'characters') this.heroes.set(record.id, soundHero(err.stored));
      throw err;
    }
  }

  /**
   * Save a record only if there is none by that id. { made, record }, where
   * `record` is the one that is there now. Two screens may both try.
   */
  async add(kind, record, { wait = 0 } = {}) {
    try {
      const out = await this.#json(`/api/${kind}/${encodeURIComponent(record.id)}?new=1`,
        { method: 'PUT', body: JSON.stringify(record), wait });
      return { made: true, record: { ...record, updatedAt: out.updatedAt } };
    } catch (err) {
      if (err.status === 409 && err.stored) return { made: false, record: err.stored };
      throw err;
    }
  }

  /** The pages by name, without their texts. pages.js says what is in it. */
  async lightPages() { return this.#json('/api/pages?light=1'); }

  /** The pages of one kind, whole. */
  async pagesOfKind(kind) { return this.#json(`/api/pages?kind=${encodeURIComponent(kind)}`); }
  /** The pages with a part the DM pinned for tonight, whole. */
  async pagesTonight() { return this.#json('/api/pages?tonight=1'); }
  /** All of one kind as it is on disk, pictures too: for a backup. */
  async listWhole(kind) { return this.#json(`/api/${kind}?whole=1`); }

  /** The maps by name, without pictures or pins. campaign.js says what is in it. */
  async lightMaps() { return this.#json('/api/maps?light=1'); }

  async del(kind, id) {
    await this.#json(`/api/${kind}/${encodeURIComponent(id)}`, { method: 'DELETE' });
    return true;
  }

  /** What belongs to a campaign, in numbers, and a mark that is another one once anything of it changed. The DM's to ask. */
  campaignHolds(id) { return this.#json(`/api/campaign?id=${encodeURIComponent(id)}`); }
  /** 'away', 'back', 'filed' or 'delete': tools/ending.py. */
  campaignAct(what, id, more = {}) { return this.#json('/api/campaign', { method: 'POST', body: JSON.stringify({ do: what, id, ...more }) }); }

  /** Lay an effect on somebody, take it off or use it up. The server decides, and asked twice with one `act` it does it once. */
  give(ask) { return again(() => this.#json('/api/give', { method: 'POST', body: JSON.stringify(ask), wait: 12000 }), [500, 1500]); }

  /** Buy one thing: coin, thing and the shop's line at once, or none of it. Asked twice with one `act` it is bought once. */
  buy(ask) {
    const body = JSON.stringify(ask);
    return again(() => this.#json('/api/buy', { method: 'POST', body, wait: 12000, keepalive: body.length < 15000 }), [500, 1500]);
  }

  /** Apply a save: the fight, the sheets and the Story at once, or none of it (tools/landing.py). Asked twice with one `act` it is one blow. */
  async land(ask) {
    try {
      const out = await again(() => this.#json('/api/land', { method: 'POST', body: JSON.stringify(ask), wait: 12000 }), [500, 1500]);
      return { ...out, heroes: Object.values(out.heroes || {}).map((h) => this.#newest(h)) };
    } catch (err) {
      for (const [id, hero] of Object.entries(err.moves?.heroes || {})) this.heroes.set(id, soundHero(hero));
      throw err;
    }
  }

  async appendEvents(events) {
    const body = JSON.stringify(events);
    // keepalive: closing the page must not take a line of the Story with it.
    // Browsers allow it 64 KB, and refuse the request outright above that.
    try {
      await this.#json('/api/events', { method: 'POST', body, keepalive: body.length < 15000 });
    } catch (err) {
      // Only the reply may have been lost, and told it was not saved, somebody
      // writes the same promise twice. So look, as changeNow() does.
      const [last] = events.slice(-1);
      const there = err.status ? [] : await this.queryEvents({
        type: last.type, limit: 20, own: last.characterId }).catch(() => []);
      if (!there.some((e) => e.id === last.id && e.ts === last.ts)) throw err;
    }
    return events.length;
  }

  /** In parts, because one request may carry 32 MB and a long campaign is more. */
  async restoreEvents(events) {
    let added = 0;
    events = [...events].sort((a, b) => String(a.ts || '').localeCompare(String(b.ts || '')));
    for (let i = 0; i < events.length; i += 20000) {
      // eslint-disable-next-line no-await-in-loop
      const out = await this.#json('/api/events/restore', {
        method: 'POST', body: JSON.stringify(events.slice(i, i + 20000)),
      });
      added += out.added;
    }
    return added;
  }

  queryEvents({ characterId, campaignId, type, since, limit = 0, own } = {}) {
    const q = new URLSearchParams();
    if (characterId) q.set('character', characterId);
    if (campaignId) q.set('campaign', campaignId);
    if (type) q.set('type', [].concat(type).join(','));
    if (since) q.set('since', since);
    if (own) q.set('own', own);
    q.set('limit', String(limit));
    return this.#json(`/api/events?${q}`);
  }

  /** A campaign's log as every player may read it, by the server's rule. The DM's to ask. */
  partyLog(campaignId) { return this.#json(`/api/events?as=p-everybody&limit=0&campaign=${encodeURIComponent(campaignId)}`); }

  /** What the log has gained since `cursor`: { events, cursor, reset, held }. */
  eventsAfter(cursor = '', { type, own } = {}) {
    const only = (type ? `&type=${[].concat(type).join(',')}` : '')
      + (own ? `&own=${encodeURIComponent(own)}` : '');
    return this.#json(`/api/events?cursor=${encodeURIComponent(cursor)}${only}`);
  }
}

/* ------------------------------------------------------------------ */
/* boot                                                                */
/* ------------------------------------------------------------------ */

const PREF_KEY = 'toonanvil.dataSource';

const USED_KEY = 'toonanvil.usedServer';
const AWAY_KEY = 'toonanvil.awaySince';
const ALONE_KEY = 'toonanvil.thisDeviceOnly';

const recall = (store, key) => { try { return store().getItem(key); } catch { return null; } };
const jot = (store, key, value) => {
  try {
    if (value === null) store().removeItem(key); else store().setItem(key, value);
  } catch { /* private mode: it lasts as long as the tab */ }
};
const forGood = () => localStorage;
const thisTab = () => sessionStorage;

const pause = (ms) => new Promise((r) => setTimeout(r, ms));

/**
 * Do it again when the line dropped, for things the app cannot start without.
 * A refusal or "no such file" is an answer, and asking again changes nothing.
 */
export async function again(fn, waits = [300, 900, 2000]) {
  for (let i = 0; ; i += 1) {
    try {
      // eslint-disable-next-line no-await-in-loop
      return await fn();
    } catch (err) {
      const lost = err?.status ? err.status >= 500 : err instanceof TypeError;
      if (!lost || i >= waits.length) throw err;
      // eslint-disable-next-line no-await-in-loop
      await pause(waits[i]);
    }
  }
}

/** For a file of the app. Read from a folder and not from a server, as node does, no line comes back in a while: it is asked for as often, without the pauses. */
const FILE_WAITS = import.meta.url.startsWith('file:') ? [0, 0, 0] : undefined;

/** Is this the computer the server runs on? Only its owner can start it again. */
export const ownComputer = () => /^(localhost|127(\.\d+){3}|\[::1\])$/.test(location.hostname);

/** The table token of this device. core/session.js writes it. */
export const TOKEN_KEY = 'toonanvil.token';
export function token() {
  try { return localStorage.getItem(TOKEN_KEY) || null; } catch { return null; }
}

/** Headers that say who asks. Empty when there is no token. */
export function authHeaders() {
  const t = token();
  return t ? { 'X-Toon-Token': t } : {};
}

/**
 * Who this browser tab is, for the change feed.
 *
 * Sent on every write so the server can say WHO made a change, and live.js can
 * ignore its own. Without it a tab re-renders on its own keystrokes: typing in
 * Build saves, the save bumps the revision, the revision comes back as "someone
 * changed this character", and the cursor jumps.
 *
 * Deliberately per-tab and not persisted: two tabs in one browser really are
 * two clients, and each should see the other's edits.
 */
export const CLIENT_ID = `c-${Math.random().toString(36).slice(2, 10)}`;

/** The server that sent this page is the one it talks to. */
export function serverBase() {
  return location.origin;
}

let adapter = null;

/**
 * Pick a backend. Preference order:
 *   explicit user setting -> shared server if reachable -> IndexedDB.
 *
 * A copy that never had a server falls back silently: it must open and be
 * usable with none. One that has used a server does not. Its heroes are over
 * there, and an empty library that quietly takes new ones is how they get
 * lost. So `onLost(tryOnce)` asks the person, and resolves to the server when
 * it came back, or to null for "work on this device only".
 * `db.mode` tells the UI which one it got. `onWait()` is called when another
 * tab has to be closed before the store on this device can open.
 */
export async function initDb({ prefer, inject, onLost = null, onWait = null } = {}) {
  // The emulator injects a MemoryAdapter so a sweep never touches real data.
  if (inject) {
    adapter = await inject.init();
    return adapter;
  }
  const choice = prefer || localStorage.getItem(PREF_KEY) || 'auto';

  // Ephemeral mode. Everything - characters AND the event log, since both go
  // through this adapter - lives in memory and is gone on reload. The UI test
  // tier runs the real app this way so that clicking through it cannot create
  // junk characters or append to somebody's real chronicle.
  //
  // Deliberately NOT reachable from the stored preference: it is opt-in per
  // load, so nobody can leave the app in a state where their work silently
  // stops being saved.
  if (choice === 'memory') {
    adapter = await new MemoryAdapter().init();
    return adapter;
  }

  if (choice !== 'local') {
    const alone = Boolean(recall(thisTab, ALONE_KEY));
    // On a train there is nothing to wait for and nothing to decide: open, say
    // so, and look again. With a network and no server, somebody has to say.
    const offline = navigator.onLine === false;
    const found = await findServer({ quick: alone || offline });
    let server = found.server;
    if (!server && found.lost) {
      if (!alone && !offline && onLost) server = await onLost(connect);
      if (!server) {
        away = true;
        if (!offline) jot(thisTab, ALONE_KEY, '1');
        if (!recall(forGood, AWAY_KEY)) jot(forGood, AWAY_KEY, new Date().toISOString());
      }
    }
    if (server) {
      jot(thisTab, ALONE_KEY, null);
      adapter = server;
      return adapter;
    }
  }
  adapter = await new IndexedDBAdapter().init(onWait);
  return adapter;
}

let away = false;

/** Working on this device only because the server went, not by preference. */
export const awayFromServer = () => away;

/** One try at the server. It is remembered, so its silence means something. */
async function connect() {
  const base = serverBase();
  const server = await new ServerAdapter(base).init();
  jot(forGood, USED_KEY, base);
  return server;
}

/**
 * Look for the server: { server } or { lost }. Lost means there is one and it
 * did not answer. That is known because this browser has used it, or because
 * the page itself has just come over the network and not out of a worker's
 * cache. A host that answers with something else has no Toon Anvil server.
 */
async function findServer({ quick = false } = {}) {
  const known = recall(forGood, USED_KEY) === serverBase();
  const lost = known || !navigator.serviceWorker?.controller;
  try {
    return { server: await again(connect, lost && !quick ? [300, 700, 1500] : []) };
  } catch (err) {
    const silent = err.status ? err.status >= 500 : !(err instanceof SyntaxError);
    return { server: null, lost: silent ? lost : known };
  }
}

/** Has it come back? For whoever is working on this device meanwhile. */
export const serverIsBack = () => connect().then(() => true, () => false);

/**
 * Heroes saved on this device while the server was away. `fresh` can be
 * copied over; `clash` are on the server already, and those are left alone.
 */
export async function madeWhileAway() {
  const since = recall(forGood, AWAY_KEY);
  if (!since || db.mode !== 'server') return null;
  const here = await new IndexedDBAdapter().init();
  const rows = (await here.list('characters')).filter((c) => String(c.updatedAt || '') >= since);
  const out = { fresh: [], clash: [] };
  for (const hero of rows) {
    // eslint-disable-next-line no-await-in-loop
    (await db.get('characters', hero.id) ? out.clash : out.fresh).push(hero);
  }
  return out;
}

/** Copied, or told to leave them: do not ask about these again. */
export const forgetAway = () => jot(forGood, AWAY_KEY, null);

/**
 * Open the REAL store alongside whatever is currently active.
 *
 * Exists for one job: a sandbox session runs on a MemoryAdapter, and "save
 * this to my library" has to reach past it to the store the app would
 * normally use. Returns a fresh adapter and deliberately does NOT replace the
 * module-level one - a sandbox that quietly reattached itself to real storage
 * would stop being a sandbox halfway through.
 *
 * Mirrors initDb()'s choice, minus the ephemeral option.
 */
export async function openRealStore() {
  const choice = localStorage.getItem(PREF_KEY) || 'auto';
  if (choice !== 'local') {
    const { server, lost } = await findServer();
    if (server) return server;
    if (lost) throw new Error('the server is not answering');
  }
  return new IndexedDBAdapter().init();
}

export function setDataSource(pref) {
  localStorage.setItem(PREF_KEY, pref);
}

export function getDataSource() {
  return localStorage.getItem(PREF_KEY) || 'auto';
}

/**
 * List a kind once for everybody who asks in the same breath: one change wakes
 * the shell and the screen, and both want the heroes. Shared only until the
 * code now running is done, so nobody is given a read older than their news.
 */
const together = new Map();
export function listTogether(kind) {
  if (!together.has(kind)) {
    together.set(kind, db.list(kind));
    queueMicrotask(() => together.delete(kind));
  }
  return together.get(kind);
}

/** The live adapter. Throws if used before initDb() resolves. */
export const db = new Proxy({}, {
  get(_t, prop) {
    if (!adapter) throw new Error('db used before initDb()');
    const v = adapter[prop];
    return typeof v === 'function' ? v.bind(adapter) : v;
  },
});

/**
 * Change a record that somebody else may be changing in the same moment.
 *
 * `fn` gets a copy of the record and returns it changed. When another hand
 * got to the same field first, it runs again on what they left: a hit for 10
 * and a hit for 7 are 17, whichever arrives second. So `fn` works from what
 * it is given and never from a number read earlier.
 *
 * Changes to one record wait their turn. The second of two quick ones used to
 * start from the record as it was before the first: here it starts from what
 * the first one left. One that is refused leaves nothing and stops nobody.
 * `read` fetches the record when the turn comes, for a caller with no copy.
 * `wait` is how many ms to stand still for an answer. Left out, there is no end.
 * `sure` names fields the server is asked about even when `fn` leaves them as
 * they were: a heal does nothing to a hero at full, and this copy may be old.
 */
export function changeRecord(kind, base, fn, { read = null, wait = 0, sure = [] } = {}) {
  const key = `${kind}/${base.id}`;
  const line = lines.get(key) || { waiting: 0, left: null, last: Promise.resolve() };
  lines.set(key, line);
  line.waiting += 1;
  const turn = line.last.then(async () => {
    try {
      line.left = await changeNow(kind, read ? await read() : line.left || base, fn, wait, sure);
      return line.left;
    } catch (err) {
      if (err.stored) line.left = err.stored;
      throw err;
    } finally {
      line.waiting -= 1;
      if (!line.waiting) lines.delete(key);
    }
  });
  line.last = turn.catch(() => {});
  return turn;
}

const lines = new Map();   // one for each record being changed right now

/** A concentration that ended, a casting that was given, a new day or another hour may end what others have from it. */
const moves = (kind, was, now) => (kind === 'characters'
  ? was.concentrationId !== now.concentrationId || was.concentration !== now.concentration
    || JSON.stringify(was.toGive || null) !== JSON.stringify(now.toGive || null)
  : kind === 'campaigns' && (was.day !== now.day || was.time !== now.time));

async function changeNow(kind, base, fn, wait, sure) {
  let from = base;
  for (let tries = 1; ; tries += 1) {
    const next = fn(structuredClone(from));
    try {
      // eslint-disable-next-line no-await-in-loop
      const out = await db.put(kind, next, from, { check: true, wait, sure });
      // With a server it settles this by itself.
      if (db.mode !== 'server' && moves(kind, from, out)) import('./hand.js').then((m) => m.settleHere(kind, out)).catch(() => {});
      // Refused, and then nothing was left to change: `out` is the record that
      // came with the refusal, and this screen may have read a newer one since.
      if (out !== from || tries === 1) return out;
      // eslint-disable-next-line no-await-in-loop
      return await db.get(kind, base.id, { wait }).catch(() => null) || out;
    } catch (err) {
      // Refused is an answer. Silence is not: on bad wifi the save can land
      // and only the reply be lost, and a phone that then kept the old number
      // wrote it back over the new one with the next tap. So look.
      if (err.refused) throw err;
      // eslint-disable-next-line no-await-in-loop
      err.stored = err.stored || await db.get(kind, base.id, { wait }).catch(() => null);
      if (!err.stored) throw err;
      if (err.status === 409 && tries < 10) { from = err.stored; continue; }
      const mine = changedKeys(from, next);
      // Nothing to do here, but this copy was old: it is worked out on what is there.
      if (!mine.length && tries < 10 && sure.some((k) => JSON.stringify(err.stored[k]) !== JSON.stringify(from[k]))) { from = err.stored; continue; }
      if (mine.every(
        (k) => JSON.stringify(err.stored[k]) === JSON.stringify(next[k]))) return err.stored;
      throw err;
    }
  }
}

/* ------------------------------------------------------------------ */
/* compendium (read-only, cached)                                      */
/* ------------------------------------------------------------------ */

const cache = new Map();

// Resolve data paths relative to THIS MODULE, not to the page. The sim console
// lives at /sim/sim.html, so a page-relative "./data/..." would look for
// /sim/data/... and 404.
const dataUrl = (path) => new URL(`../data/${path}`, import.meta.url).href;

const cutOff = new Set();      // files that came with their end missing: asked for past the browser's own copy
async function readJson(url, what, headers = {}) {
  const res = await fetch(url, { headers, ...(cutOff.has(url) ? { cache: 'reload' } : {}) });
  if (!res.ok) throw Object.assign(new Error(`${what} -> ${res.status}`), { status: res.status });
  try {
    const read = await res.json();
    cutOff.delete(url);
    return read;
  } catch (err) {
    if (!(err instanceof SyntaxError)) throw err;
    // The line dropped in the middle of it. A TypeError is what fetch() has for that, and again() goes by it.
    cutOff.add(url);
    throw new TypeError(`${what} came incomplete`);
  }
}

/** Load a bundled SRD compendium file. Cached for the session. */
export async function compendium(name) {
  if (cache.has(name)) return cache.get(name);
  const p = again(() => readJson(dataUrl(`compendium/${name}.json`), `compendium ${name}`), FILE_WAITS);
  cache.set(name, p);
  p.catch(() => cache.delete(name));   // a lost file is asked for again
  return p;
}

/**
 * The compendium plus anything the user has added.
 *
 * Custom records carry `custom: true` and are appended rather than merged, so
 * the SRD list is always the prefix and a screen can tell the two apart
 * without keeping a second list. A custom record whose id collides with an SRD
 * one is renamed rather than shadowing it - somebody's homebrew goblin must
 * not quietly replace the goblin everything else refers to.
 */
export async function compendiumWithCustom(name) {
  const base = await compendium(name);
  const store = Object.entries(CUSTOM_KINDS).find(([, v]) => v === name)?.[0];
  if (!store || !Array.isArray(base)) return base;

  let custom = [];
  try {
    // Another name for a spell (core/spellshelf.js) is not a spell.
    custom = (await again(() => db.list(store), [300, 900])).filter((r) => !r.sameAs);
  } catch {
    // Marked, so that "could not be read" is not taken for "was removed".
    return Object.assign([...base], { partial: true });
  }
  if (!custom.length) return base;

  const taken = new Set(base.map((r) => r.id));
  const merged = custom.map((r) => {
    if (!taken.has(r.id)) { taken.add(r.id); return { ...r, custom: true }; }
    const id = `${r.id}-custom`;
    taken.add(id);
    return { ...r, id, custom: true, shadowed: r.id };
  });
  return [...base, ...merged];
}

/** What the server gives to the DM's seat alone (serve.py, DMS_FILES), so the page says who asks. */
const DMS_FILES = ['social-dm.json'];

/** Load a non-compendium data file (srd-effects, spell-mechanics). Kept, as a compendium file is. */
export async function dataFile(name, fallback = null) {
  try {
    if (!cache.has(name)) {
      const p = again(() => readJson(dataUrl(name), name, DMS_FILES.includes(name) ? authHeaders() : {}), FILE_WAITS);
      cache.set(name, p);
      p.catch(() => cache.delete(name));
    }
    return await cache.get(name);
  } catch (err) {
    if (fallback !== null) return fallback;
    throw new Error(`data file ${name}: ${err.message}`);
  }
}

let filesFor = null;
/**
 * What becomes of those files with the seat of this browser ('dm', 'player' or
 * 'alone'), as often as it is said. The service worker asks without a seat and
 * is refused at an open table, so a DM's page reads them once through it, and
 * they are there on a day with no network. A player's page lets go of them.
 */
export function keepDmsFiles(seat) {
  if (seat === filesFor) return;
  filesFor = seat;
  const read = () => DMS_FILES.forEach((name) => readJson(dataUrl(name), name, authHeaders()).catch(() => {}));
  const worker = navigator.serviceWorker;      // none on a phone at a plain address
  if (worker) worker.oncontrollerchange = seat === 'dm' ? read : null;
  // Kept, so that the page that shows them asks no second time.
  if (seat === 'dm') DMS_FILES.forEach((name) => dataFile(name).catch(() => {}));
  if (seat !== 'player') return;
  DMS_FILES.forEach((name) => cache.delete(name));
  globalThis.caches?.keys().then((keys) => keys.forEach(async (key) => {
    const kept = await caches.open(key);
    DMS_FILES.forEach((name) => kept.delete(dataUrl(name).replace(/\/~[0-9a-f]{12}\//, '/')));      // as sw.js keeps it
  })).catch(() => {});
}

/** Load several at once: `const {spells, monsters} = await compendia('spells','monsters')` */
export async function compendia(...names) {
  const loaded = await Promise.all(names.map(compendium));
  return Object.fromEntries(names.map((n, i) => [n, loaded[i]]));
}
