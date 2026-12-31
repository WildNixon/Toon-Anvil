/**
 * The DM's own spells as a collection: which ones are named and not there, what
 * else a spell is called, and a pack of them in one file.
 *
 * Another name for a spell is a record beside the spells, in custom-spells:
 * { id: "called-...", name: the other name, sameAs: the spell's own name }. It
 * goes along in a backup and in a pack, and db.js keeps it out of every list.
 *
 * A name that the DM leaves out for good is such a record too, of a name that is
 * the same as itself: { ..., sameAs: name, leftOut: true }. Whoever does not know
 * `leftOut` reads a name that leads nowhere, which says nothing.
 *
 * Pure: nothing here reads, shows or saves anything.
 */

import { slug, spellName } from './rules2024.js';
import { isObject } from './store.js';
import { spellId, spellProblems, tidySpell } from './spellwork.js';
import { BACKUP_FORMAT, goodId, readFile } from './transfer.js';

export const KIND = 'custom-spells';
/** What a spell is told from another by, as _spell_key() in tools/table.py has it. A name with no Latin letter goes by itself. */
export function keyOf(name) {
  const said = String(name || '').normalize('NFC').replace(/[\u2018\u2019]/g, "'");
  return slug(said) || said.trim().replace(/\s+/g, ' ').toLowerCase();
}
const nameOf = (name) => spellName(String(name || '').replace(/[\u2018\u2019]/g, "'"));
export const isName = (r) => Boolean(r?.sameAs);

/* ------------------------------------------------------------------ */
/* names                                                               */
/* ------------------------------------------------------------------ */

/** Where a rule can stand in homebrew. `options` of a class is a list for each of its names. */
const PARTS = ['features', 'effects', 'options', 'subclasses'];

/** The homebrew with `change` made to every table of spells by level that a rule in it gives: itself, when nothing changed. */
function eachTable(part, change) {
  if (Array.isArray(part)) {
    const out = part.map((x) => eachTable(x, change));
    return out.some((x, i) => x !== part[i]) ? out : part;
  }
  if (!isObject(part)) return part;
  const next = part.type === 'always_prepared_spells' && isObject(part.byLevel) ? { byLevel: change(part.byLevel) } : {};
  for (const k of PARTS) {
    const at = part[k];
    if (Array.isArray(at)) next[k] = eachTable(at, change);
    else if (k === 'options' && isObject(at)) {
      const lists = Object.entries(at).map(([name, list]) => [name, eachTable(list, change)]);
      next[k] = lists.some(([name, list]) => list !== at[name]) ? Object.fromEntries(lists) : at;
    }
  }
  return Object.keys(next).some((k) => next[k] !== part[k]) ? { ...part, ...next } : part;
}
function tablesOf(brew) {
  const out = [];
  eachTable(brew, (byLevel) => { out.push(byLevel); return byLevel; });
  return out;
}

/** Every spell this homebrew names: [{name, at}], `at` the level it comes at or null. */
export function spellsNamedBy(brew) {
  const tables = tablesOf(brew);
  // A table that is on no feature yet still says which spells are wanted.
  if (!tables.length && isObject(brew?.spellTable?.byLevel)) tables.push(brew.spellTable.byLevel);
  const out = tables.flatMap((t) => Object.entries(t).flatMap(([at, names]) => [].concat(names).map((name) => ({ name, at: Number(at) || null }))));
  for (const s of Array.isArray(brew?.spellList) ? brew.spellList : []) out.push({ name: typeof s === 'string' ? s : s?.name, at: null });
  return out.filter((x) => typeof x.name === 'string' && x.name.trim());
}

/**
 * Does this record name the spell anywhere at all, in a table nobody uses or a
 * suggestion nobody took as well? It is where the server leaves the name out for
 * a player (_without_spells() in tools/table.py), and the two must agree.
 */
export function namesSpell(record, name) {
  const key = keyOf(name);
  const has = (names) => [].concat(names).some((n) => keyOf(isObject(n) ? n.name : n) === key);
  const look = (v) => (Array.isArray(v) ? v.some(look) : isObject(v) && ((v.spellList && has(v.spellList))
    || (isObject(v.byLevel) && Object.values(v.byLevel).some(has)) || Object.values(v).some(look)));
  return Boolean(key && look(record));
}

/**
 * The other names, as a map from any way of writing one to the spell's own name.
 * A name that leads back to itself says nothing, and one that a spell of `there`
 * (keys) has by itself is that spell.
 */
function known(records, there = new Set()) {
  const said = new Map((records || []).filter(isName).map((r) => [keyOf(r.name), nameOf(r.sameAs)]).filter(([key]) => !there.has(key)));
  const out = new Map();
  for (const key of said.keys()) {
    let to = said.get(key);
    for (let n = said.size; n && said.has(keyOf(to)); n -= 1) to = said.get(keyOf(to));
    if (!said.has(keyOf(to))) out.set(key, to);
  }
  return out;
}
/** The names the DM left out for good. */
export const leftOut = (records) => (records || []).filter((r) => isName(r) && r.leftOut === true).map((r) => r.name);
const goneOf = (records, there) => new Set(leftOut(records).map(keyOf).filter((key) => !there.has(key)));
const theirNames = (spells, records) => new Set([...(spells || []), ...(records || []).filter((r) => !isName(r))].map((s) => keyOf(s.name)));

/**
 * The spells that homebrew names and nobody has: [{name, by: [{id, name}], count}],
 * most wanted first. `spells` is the books and the own ones, `records` what is
 * kept in custom-spells, with the other names in it.
 */
export function missingSpells(homebrew, spells, records = []) {
  const there = theirNames(spells, records);
  const called = known(records, there);
  const gone = goneOf(records, there);
  const out = new Map();
  for (const brew of homebrew || []) {
    if (!brew || brew._error) continue;
    for (const { name } of spellsNamedBy(brew)) {
      const key = keyOf(name);
      if (!key || gone.has(key) || there.has(key) || there.has(keyOf(called.get(key)))) continue;
      const one = out.get(key) || { name: nameOf(name), by: [] };
      if (!one.by.some((b) => b.id === brew.id)) one.by.push({ id: brew.id, name: brew.name || brew.id });
      out.set(key, one);
    }
  }
  return [...out.values()].map((x) => ({ ...x, count: x.by.length })).sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
}

const asRead = new WeakMap();   // homebrew with other names put in: the same as it was read

/**
 * The homebrew with every other name written as the spell's own: the very same
 * list when there is nothing to change, since a page that watches its homebrew
 * asks again after each change. It goes back to the names as they were read, so
 * another name that is corrected or forgotten is so here too. A name that was
 * left out for good is not in it.
 */
export function withNames(homebrew, records, spells = []) {
  const there = theirNames(spells, records);
  const [called, gone] = [known(records, there), goneOf(records, there)];
  const table = (byLevel) => (Object.values(byLevel).flat().some((n) => called.has(keyOf(n)) || gone.has(keyOf(n)))
    ? Object.fromEntries(Object.entries(byLevel).map(([at, names]) => [at, [...new Set([].concat(names).filter((n) => !gone.has(keyOf(n))).map((n) => called.get(keyOf(n)) || n))]])) : byLevel);
  const out = (homebrew || []).map((now) => {
    const brew = asRead.get(now) || now;
    const next = eachTable(brew, table);
    if (next === brew) return brew;
    if (JSON.stringify(tablesOf(next)) === JSON.stringify(tablesOf(now))) return now;
    asRead.set(next, brew);
    return next;
  });
  return out.some((brew, i) => brew !== homebrew[i]) ? out : homebrew;
}

/** The record of another name, or why there is none: {record} or {say}. The name of a spell the players do not see is kept from them too. */
export function otherName(name, target, spells) {
  const of = (spells || []).find((s) => keyOf(s.name) === keyOf(target));
  if (!keyOf(name)) return { say: 'It has no name.' };
  if (!of) return { say: 'No spell of that name is here. Choose one from the list.' };
  if (keyOf(name) === keyOf(of.name)) return { say: 'That is its name already.' };
  if ((spells || []).some((s) => keyOf(s.name) === keyOf(name))) return { say: `There is a spell called ${nameOf(name)}.` };
  return { record: { id: `called-${spellId(name)}`, name: nameOf(name), sameAs: of.name, ...(of.dmOnly ? { dmOnly: true } : {}), custom: true } };
}

/** The record of a name that is left out for good, or why there is none: {record} or {say}. */
export function leaveOut(name, spells) {
  if (!keyOf(name)) return { say: 'It has no name.' };
  if ((spells || []).some((s) => keyOf(s.name) === keyOf(name))) return { say: `There is a spell called ${nameOf(name)}.` };
  return { record: { id: `called-${spellId(name)}`, name: nameOf(name), sameAs: nameOf(name), leftOut: true, custom: true } };
}

/** The spell of this name in a list, whatever its capitals. `but` is the id of the one that is being changed. */
export const spellCalled = (name, spells, but = null) => (spells || []).find((s) => keyOf(s.name) === keyOf(name) && (but === null || (s.shadowed || s.id) !== but)) || null;

/* ------------------------------------------------------------------ */
/* a pack                                                              */
/* ------------------------------------------------------------------ */

const bare = ({ updatedAt, custom, shadowed, ...r }) => r;
const order = (v) => (Array.isArray(v) ? v.map(order) : isObject(v) ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, order(v[k])])) : v);
const alike = (a, b) => JSON.stringify(order(bare(a))) === JSON.stringify(order(bare(b)));

/** Spells as one file: a backup with nothing else in it, so Settings can read it too. */
export function packFile(records, now = new Date()) {
  const rows = records.map(({ updatedAt, shadowed, ...r }) => r);
  return { format: BACKUP_FORMAT, version: rows.some((r) => r.dmOnly) ? 3 : 1, exportedAt: now.toISOString(), records: { [KIND]: rows }, events: [] };
}

/** The spells in a file: {rows, others} or {error}. A list written by hand will do: [...] or {"spells": [...]}. */
export function readPack(text) {
  let data;
  try { data = JSON.parse(text); } catch { return { error: 'That file is damaged, or it is not a file of spells.' }; }
  if (data?.format === BACKUP_FORMAT) {
    const file = readFile(text);
    if (file.error) return file;
    const rows = file.records[KIND] || [];
    if (!rows.length) return { error: 'There are no spells of your own in that file.' };
    return { rows, others: Object.keys(file.records).some((k) => k !== KIND) };
  }
  const rows = Array.isArray(data) ? data : Array.isArray(data?.spells) ? data.spells : isObject(data) && data.name && data.level !== undefined ? [data] : null;
  if (!rows?.length || !rows.every(isObject)) return { error: 'There are no spells in that file that this app can read.' };
  return { rows, others: false };
}

const whole = (r) => tidySpell({ material: null, higherLevel: null, cantripUpgrade: null, source: null, classes: [], concentration: false, ritual: false, ...r });

/**
 * What would become of each spell of a pack: [{record, state, say, note}]. `state`
 * is 'new'; 'same', it is here already; 'differs', yours says something else and
 * is only written over when somebody ticks it; 'no', it is not taken, and why.
 * `note` is what else keeping it does. A pack never changes whether the players
 * see a spell that is here: who has it must not lose it, and nothing is shown unasked.
 */
export function lookAtPack(rows, { books = [], own = [] } = {}) {
  const mine = own.filter((r) => !r._error);
  const taken = new Set();
  const ids = new Set([...mine, ...books].map((r) => r.id));
  const no = (row, say) => ({ record: { ...row, name: nameOf(row.name) || 'A spell without a name' }, state: 'no', say });
  const out = rows.map((row) => (row.sameAs === undefined ? spellOf(row) : null));
  const spells = [...books, ...mine.filter((r) => !isName(r)), ...out.filter((x) => x && x.state !== 'no').map((x) => x.record)];
  return rows.map((row, i) => out[i] || nameRow(row));

  function spellOf(row) {
    const name = nameOf(row.name);
    if (!name) return no(row, 'It has no name.');
    if (taken.has(keyOf(name))) return no(row, 'It is in this file twice. The first one counts.');
    if (spellCalled(name, books)) return no(row, 'The books have a spell of this name.');
    const had = mine.find((r) => !isName(r) && keyOf(r.name) === keyOf(name));
    const { dmOnly, ...rest } = row;
    const hidden = (had || row).dmOnly === true;
    const record = whole({ ...rest, name, ...(hidden ? { dmOnly: true } : {}), id: had?.id || (goodId(row.id) ? row.id : spellId(name)) });
    const wrong = spellProblems(record);
    if (wrong.length) return no(row, [...new Set(wrong.map((p) => p.say))].join(' '));
    taken.add(keyOf(name));
    if (!had) {
      const first = spellId(name);
      if (ids.has(record.id)) record.id = first;
      for (let n = 2; ids.has(record.id); n += 1) record.id = `${first}-own${n > 2 ? n : ''}`;
      ids.add(record.id);
      const called = mine.find((r) => isName(r) && keyOf(r.name) === keyOf(name));
      return { record, state: 'new', say: '', note: [hidden && 'The players do not see it until you show it to them.',
        called && `${name} is another name for ${called.sameAs} here. Keep this spell, and that is forgotten.`].filter(Boolean).join(' ') };
    }
    if (alike(whole(had), record)) return { record, state: 'same', say: 'You have it already.' };
    return { record, state: 'differs', say: 'Yours says something else.', note: hidden === (dmOnly === true) ? ''
      : hidden ? 'Yours is kept from the players, and stays so.' : 'The file keeps it from the players. Yours they can see, and that stays so.' };
  }

  function nameRow(row) {
    const away = row.leftOut === true;
    const { record, say } = away ? leaveOut(row.name, spells) : otherName(row.name, row.sameAs, spells);
    if (!record) return no(away ? { name: row.name } : row, away ? say : nameOf(row.name) && !spellCalled(row.sameAs, spells) ? `It is another name for ${nameOf(row.sameAs) || 'a spell'}, which is not here.` : say);
    if (taken.has(keyOf(record.name))) return no(row, 'It is in this file twice. The first one counts.');
    taken.add(keyOf(record.name));
    const had = mine.find((r) => r.id === record.id);
    return { record, state: !had ? 'new' : alike(had, record) ? 'same' : 'differs', say: away ? 'Left out for good. No feature waits for it.' : `Another name for ${record.sameAs}.` };
  }
}
