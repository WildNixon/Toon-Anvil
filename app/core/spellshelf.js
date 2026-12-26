/**
 * The DM's own spells as a collection: which ones are named and not there, what
 * else a spell is called, and a pack of them in one file.
 *
 * Another name for a spell is a record beside the spells, in custom-spells:
 * { id: "called-...", name: the other name, sameAs: the spell's own name }. It
 * goes along in a backup and in a pack, and db.js keeps it out of every list.
 *
 * Pure: nothing here reads, shows or saves anything.
 */

import { slug, spellName } from './rules2024.js';
import { isObject } from './store.js';
import { spellId, spellProblems, tidySpell } from './spellwork.js';
import { BACKUP_FORMAT, goodId, readFile } from './transfer.js';

export const KIND = 'custom-spells';
const keyOf = (name) => slug(String(name || '').replace(/[\u2018\u2019]/g, "'"));
const nameOf = (name) => spellName(String(name || '').replace(/[\u2018\u2019]/g, "'"));
export const isName = (r) => Boolean(r?.sameAs);

/* ------------------------------------------------------------------ */
/* names                                                               */
/* ------------------------------------------------------------------ */

const tablesOf = (brew) => (brew?.features || []).flatMap((f) => (f?.effects || [])
  .filter((e) => e?.type === 'always_prepared_spells' && isObject(e.byLevel)).map((e) => e.byLevel));

/** Every spell this homebrew names: [{name, at}], `at` the level it comes at or null. */
export function spellsNamedBy(brew) {
  const tables = tablesOf(brew);
  // A table that is on no feature yet still says which spells are wanted.
  if (!tables.length && isObject(brew?.spellTable?.byLevel)) tables.push(brew.spellTable.byLevel);
  const out = tables.flatMap((t) => Object.entries(t).flatMap(([at, names]) => (Array.isArray(names) ? names : []).map((name) => ({ name, at: Number(at) || null }))));
  for (const s of Array.isArray(brew?.spellList) ? brew.spellList : []) out.push({ name: typeof s === 'string' ? s : s?.name, at: null });
  return out.filter((x) => typeof x.name === 'string' && x.name.trim());
}

/** The other names, as a map from any way of writing one to the spell's own name. */
const known = (records) => new Map((records || []).filter(isName).map((r) => [keyOf(r.name), nameOf(r.sameAs)]));

/**
 * The spells that homebrew names and nobody has: [{name, by: [{id, name}], count}],
 * most wanted first. `spells` is the books and the own ones, `records` what is
 * kept in custom-spells, with the other names in it.
 */
export function missingSpells(homebrew, spells, records = []) {
  const there = new Set([...(spells || []), ...(records || []).filter((r) => !isName(r))].map((s) => keyOf(s.name)));
  const called = known(records);
  const out = new Map();
  for (const brew of homebrew || []) {
    if (!brew || brew._error) continue;
    for (const { name } of spellsNamedBy(brew)) {
      const key = keyOf(name);
      if (!key || there.has(key) || there.has(keyOf(called.get(key)))) continue;
      const one = out.get(key) || { name: nameOf(name), by: [] };
      if (!one.by.some((b) => b.id === brew.id)) one.by.push({ id: brew.id, name: brew.name || brew.id });
      out.set(key, one);
    }
  }
  return [...out.values()].map((x) => ({ ...x, count: x.by.length })).sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
}

/** Does any of this homebrew name a spell by one of these other names? */
export const namesOther = (homebrew, records) => withNames(homebrew, records) !== homebrew;

/** The homebrew with every other name written as the spell's own. The same list when there is nothing to change. */
export function withNames(homebrew, records) {
  const called = known(records);
  if (!called.size) return homebrew;
  let changed = false;
  const table = (byLevel) => {
    let mine = false;
    const next = Object.fromEntries(Object.entries(byLevel).map(([at, names]) => {
      if (!Array.isArray(names) || !names.some((n) => called.has(keyOf(n)))) return [at, names];
      mine = true;
      return [at, [...new Set(names.map((n) => called.get(keyOf(n)) || n))]];
    }));
    if (mine) changed = true;
    return mine ? next : byLevel;
  };
  const out = (homebrew || []).map((brew) => {
    if (!tablesOf(brew).some((t) => Object.values(t).flat().some((n) => called.has(keyOf(n))))) return brew;
    return { ...brew, features: brew.features.map((f) => (f?.effects?.some((e) => e?.type === 'always_prepared_spells' && isObject(e.byLevel))
      ? { ...f, effects: f.effects.map((e) => (e?.type === 'always_prepared_spells' && isObject(e.byLevel) ? { ...e, byLevel: table(e.byLevel) } : e)) } : f)) };
  });
  return changed ? out : homebrew;
}

/** The record of another name, or why there is none: {record} or {say}. The name of a spell the players do not see is kept from them too. */
export function otherName(name, target, spells) {
  const of = (spells || []).find((s) => keyOf(s.name) === keyOf(target));
  if (!of) return { say: 'No spell of that name is here. Choose one from the list.' };
  if (keyOf(name) === keyOf(of.name)) return { say: 'That is its name already.' };
  if ((spells || []).some((s) => keyOf(s.name) === keyOf(name))) return { say: `There is a spell called ${nameOf(name)}.` };
  return { record: { id: `called-${spellId(name)}`, name: nameOf(name), sameAs: of.name, ...(of.dmOnly ? { dmOnly: true } : {}), custom: true } };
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

/**
 * What would become of each spell of a pack: [{record, state, say}]. `state` is
 * 'new'; 'same', it is here already; 'differs', yours says something else and
 * is only written over when somebody ticks it; 'no', it is not taken, and why.
 */
export function lookAtPack(rows, { books = [], own = [] } = {}) {
  const mine = own.filter((r) => !r._error);
  const taken = new Set();
  return rows.map((row) => {
    const name = nameOf(row.name);
    const no = (say) => ({ record: { ...row, name: name || 'A spell without a name' }, state: 'no', say });
    if (!name) return no('It has no name.');
    if (row.sameAs !== undefined) {
      const to = nameOf(row.sameAs);
      const record = { id: `called-${spellId(name)}`, name, sameAs: to, custom: true };
      if (![...books, ...mine, ...rows].some((s) => !isName(s) && keyOf(s.name) === keyOf(to))) return no(`It is another name for ${to || 'a spell'}, which is not here.`);
      const had = mine.find((r) => r.id === record.id);
      return { record, state: !had ? 'new' : alike(had, record) ? 'same' : 'differs', say: `Another name for ${to}.` };
    }
    if (taken.has(keyOf(name))) return no('It is in this file twice. The first one counts.');
    taken.add(keyOf(name));
    if (spellCalled(name, books)) return no('The books have a spell of this name.');
    const had = mine.find((r) => !isName(r) && keyOf(r.name) === keyOf(name));
    const record = tidySpell({ material: null, higherLevel: null, cantripUpgrade: null, source: null, classes: [], concentration: false, ritual: false, ...row, name,
      id: had?.id || (goodId(row.id) ? row.id : spellId(name)) });
    const wrong = spellProblems(record);
    if (wrong.length) return no([...new Set(wrong.map((p) => p.say))].join(' '));
    const other = mine.find((r) => r.id === record.id) || (books.some((b) => b.id === record.id) ? { name } : null);
    if (other && !had) record.id = mine.some((r) => r.id === spellId(name)) || books.some((b) => b.id === spellId(name)) ? `${spellId(name)}-own` : spellId(name);
    if (!had) return { record, state: 'new', say: '' };
    return alike(tidySpell({ material: null, higherLevel: null, cantripUpgrade: null, source: null, classes: [], concentration: false, ritual: false, ...had }), record)
      ? { record, state: 'same', say: 'You have it already.' } : { record, state: 'differs', say: 'Yours says something else.' };
  });
}
