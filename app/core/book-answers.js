/**
 * BOOK ANSWERS - what the DM said of an adventure, kept with the book and not
 * with a campaign: who is ticked, how somebody is called, whom a region, a
 * group or a quest was named, which names were put right, what stands in for a
 * creature without a stat block, and where the rooms of a map are.
 *
 * The record is one of the 'realms' (what is so out of the DM's own books), with
 * `answers` in it. Players are never sent any of those. Its `id` is made of the
 * book's folder, so the same book finds it again, in any campaign and after it
 * was read again by a better reader.
 *
 *   { id, name, book, answers: [{ k, key, f, v, title, starts }], spellings, twoNames, stands, lays: [{ key, title, starts, lay }] }
 *
 * `k` is the list (row, monster, item, person, factions, regions, quests), `key`
 * what it is there, `f` the field and `v` the value. Only what differs from the
 * first guess is an answer. A part of the book is found by its key, then by its
 * title, then by how its words start, so a book that is read better loses none.
 * What fits nothing any more is listed, and kept until the DM lets go of it.
 */

import { changeRecord, db } from './db.js';
import { joined, tidyStands } from './adventure.js';
import { longHash } from './pages.js';
import { correctReview, speller, tidyFixes } from './spellings.js';
import { asOne } from './people-found.js';
import { frameIt } from './read-aloud.js';

const list = (x) => (Array.isArray(x) ? x : []);
const str = (x) => (typeof x === 'string' ? x : '');
const plain = (x) => str(x).toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

export const answersId = (book) => `book-${longHash(str(book))}`;
export const answersOf = (book) => db.get('realms', answersId(book));

/** How the words of a part begin: enough to know it by, whatever its heading was read as. */
const startsOf = (row) => plain(list(row.blocks).map((b) => b.text).join(' ').replace(/\[([^[\]\n]*)\]\([^()\n]*\)/g, '$1')).slice(0, 90);

const WORLD = { factions: ['name', 'on', 'aim', 'folk'], regions: ['name', 'on'], quests: ['name', 'on', 'region', 'helps', 'crosses'] };

/** The review as a flat list of what can be answered in it: [{ k, key, f, v }]. */
function saidIn(review) {
  const out = [];
  const say = (k, key, x, fields) => { for (const f of fields) out.push({ k, key, f, v: x[f] ?? null }); };
  for (const r of list(review.rows)) say('row', r.holds[0], r, ['title', 'on', 'depth', 'aloud']);
  for (const m of list(review.monsters)) say('monster', m.record.id, { on: m.on, asPerson: m.asPerson, name: m.record.name }, ['name', 'on', 'asPerson']);
  for (const x of list(review.items)) say('item', x.record.id, x, ['on']);
  for (const p of list(review.people)) say('person', p.key, p, ['name', 'on', 'names', 'maybe']);
  for (const [k, fields] of Object.entries(WORLD)) for (const x of list(review.world?.[k])) say(k, x.key, x, fields);
  out.push({ k: 'order', key: 'order', f: 'rows', v: list(review.rows).map((r) => r.holds) });
  return out;
}

/** Take this of a review that was just read, before anything is laid on it. */
export const asFound = (review) => ({ said: saidIn(review), rows: new Map(list(review.rows).map((r) => [r.holds[0], { title: r.title, starts: startsOf(r) }])), people: list(review.people).map((p) => p.key) });

/** What the DM said that is not the first guess. `found` is what asFound() gave. */
export function answersIn(review, found) {
  const put = speller(tidyFixes(review.spellings));
  const fresh = new Map(found.said.map((a) => [`${a.k}\n${a.key}\n${a.f}`, typeof a.v === 'string' && (a.f === 'name' || a.f === 'title') ? put(a.v) : a.f === 'names' ? a.v.map(put) : a.v]));
  const out = saidIn(review).filter((a) => !same(fresh.get(`${a.k}\n${a.key}\n${a.f}`), a.v));
  // Of two people who are one, the second is not in the list any more.
  const here = new Set(list(review.people).map((p) => p.key));
  for (const key of found.people) if (!here.has(key)) {
    const to = list(review.people).find((p) => p.names.includes(put(key)) || p.names.includes(key));
    if (!to) continue;
    out.push({ k: 'person', key, f: 'one', v: to.key });
    if (!out.some((a) => a.k === 'person' && a.key === to.key && a.f === 'on')) out.push({ k: 'person', key: to.key, f: 'on', v: to.on });
  }
  // Two that are one after a correction are ticked when one of them was: what is not ticked now has to be said.
  for (const k of Object.keys(WORLD)) {
    const now = list(review.world?.[k]);
    if (!found.said.some((a) => a.k === k && !now.some((x) => x.key === a.key))) continue;
    for (const x of now) if (!x.on && !out.some((a) => a.k === k && a.key === x.key && a.f === 'on')) out.push({ k, key: x.key, f: 'on', v: false });
  }
  return out.map((a) => (a.k === 'row' ? { ...a, ...found.rows.get(a.key) } : a));
}

const WORDS = { row: 'part', monster: 'monster', item: 'item', person: 'person', factions: 'faction', regions: 'region', quests: 'quest', order: 'order' };
const FIELD = { on: (v) => (v ? 'ticked' : 'not ticked'), name: (v) => `called ${v}`, title: (v) => `called ${v}`, one: (v) => `the same as ${v}`, depth: () => 'where it stands', aloud: () => 'read aloud', aim: (v) => `wants ${v}`, folk: (v) => `fought for by ${v}`,
  asPerson: (v) => (v ? 'also a person' : 'no person'), region: () => 'its region', helps: () => 'whom it helps', crosses: () => 'whom it crosses' };
/** An answer in words, for the list of those that fit nothing any more. */
export const inWordsOf = (a) => (a.k === 'order' ? 'The order you gave the parts' : `The ${WORDS[a.k] || 'thing'} ${a.title || (a.k === 'monster' || a.k === 'item' ? a.key.replace(/^adv-[^-]+-(?:item-)?/, '').replace(/-/g, ' ') : a.key)}: ${(FIELD[a.f] || (() => 'changed'))(a.v)}`);

/** The part an answer speaks of: by its key, its title, or how its words start, and only where one fits. */
function rowFor(rows, a) {
  const one = (all) => (all.length === 1 ? all[0] : null);
  return rows.find((r) => r.holds.includes(a.key)) || (a.title && one(rows.filter((r) => plain(r.title) === plain(a.title)))) || (a.starts?.length > 30 && one(rows.filter((r) => startsOf(r) === a.starts))) || null;
}

/** Lay the answers on a review that was just read. Changes it, and answers { fits, lost }: how many held, and those that fit nothing. */
export function layAnswers(review, kept) {
  // By the words as they were read, before any of them is put right.
  const rowOf = new Map(list(kept?.answers).filter((a) => a.k === 'row').map((a) => [a, rowFor(review.rows, a)]));
  if (tidyFixes(kept?.spellings).length) correctReview(review, kept.spellings);
  review.twoNames = [...new Set([...list(review.twoNames), ...list(kept?.twoNames)])];
  review.stands = tidyStands([...list(review.stands), ...list(kept?.stands)]);
  const lost = [];
  let fits = 0;
  const lists = { monster: (key) => list(review.monsters).find((m) => m.record.id === key), item: (key) => list(review.items).find((x) => x.record.id === key),
    person: (key) => list(review.people).find((p) => p.key === key) };
  for (const k of Object.keys(WORLD)) lists[k] = (key) => list(review.world?.[k]).find((x) => x.key === key);
  const answers = list(kept?.answers);
  for (const a of answers.filter((x) => x.k === 'person' && x.f === 'one')) {
    const [gone, keep] = [lists.person(a.key), lists.person(a.v)];
    if (!gone || !keep || gone === keep) { lost.push(a); continue; }
    review.people = review.people.filter((p) => p !== gone).map((p) => (p === keep ? asOne(keep, gone) : { ...p, maybe: p.maybe.filter((x) => x !== gone.key) }));
    fits += 1;
  }
  const order = answers.find((a) => a.k === 'order');
  const keys = new Set(review.rows.map((r) => r.holds[0]));
  // A name that was given to two parts as one fits neither of them alone.
  const torn = new Set(list(order?.v).filter((g) => g.length > 1 && !g.every((k) => keys.has(k))).map((g) => g[0]));
  const frames = [];
  for (const a of answers) {
    if (a.k === 'order' || a.f === 'one') continue;
    if (a.k === 'row' && a.f === 'title' && torn.has(a.key)) { lost.push(a); continue; }
    const it = a.k === 'row' ? rowOf.get(a) : lists[a.k]?.(a.key);
    if (!it) { lost.push(a); continue; }
    if (a.f === 'aloud') { if (a.v) frames.push([a, it.holds[0]]); continue; }
    if (a.k === 'monster' && a.f === 'name') it.record.name = a.v; else it[a.f] = structuredClone(a.v);
    fits += 1;
  }
  if (order) {
    const put = inOrder(review.rows, order.v);
    if (put) { review.rows = put; fits += 1; } else {
      // The book has other parts now. What was joined is joined all the same, where it stands together.
      for (const group of order.v.filter((g) => g.length > 1 && !torn.has(g[0]))) {
        const i = review.rows.findIndex((r) => r.holds[0] === group[0]);
        if (!group.every((k, n) => review.rows[i + n]?.holds[0] === k)) continue;
        const { title, on, depth } = review.rows[i];
        for (let n = 1; n < group.length; n += 1) review.rows = joined(review.rows, i + 1);
        Object.assign(review.rows[i], { title, on, depth });
      }
      lost.push(order);
    }
  }
  // Last, for a title over two lines has its words only when they are one.
  for (const [a, key] of frames) if (frameIt(review.rows.find((r) => r.holds.includes(key)) || { blocks: [] })) fits += 1; else lost.push(a);
  for (const r of review.rows) { const lay = layFor(kept, r, review.rows); if (lay) { r.lay = structuredClone(lay); } }
  return { fits, lost };
}

/** The rows as they were moved and joined, or null when the book has other parts now. */
function inOrder(rows, groups) {
  const by = new Map(rows.map((r) => [r.holds[0], r]));
  const keys = list(groups).flat();
  if (keys.length !== rows.length || keys.some((k) => !by.has(k)) || new Set(keys).size !== keys.length) return null;
  const out = [];
  for (const group of groups) {
    let all = [];
    for (const k of group) { all.push(by.get(k)); if (all.length > 1) all = joined(all, 1); }
    // The first of them has the title and the tick that were given to the whole.
    out.push({ ...all[0], title: by.get(group[0]).title, on: by.get(group[0]).on, depth: by.get(group[0]).depth });
  }
  return out;
}

/* ---- kept ---- */

let line = Promise.resolve();
/** Change what is kept of a book. One after another, so that none is lost. Resolves the record. */
export function keepOf(book, name, change) {
  const turn = line.then(async () => {
    const had = await answersOf(book);
    const first = { id: answersId(book), name: `Your answers: ${str(name) || book}`, book, answers: [], spellings: [], twoNames: [], stands: [], lays: [] };
    const made = had ? null : await db.add('realms', { ...first, ...change(first) });
    // Another page of the app may have made it a moment before.
    if (made?.made) return made.record;
    return changeRecord('realms', had || made.record, (now) => ({ ...now, ...change(now) }));
  });
  line = turn.catch(() => {});
  return turn;
}

/**
 * What was put right, told apart or stood in for on the page of an adventure, once it is in the campaign. `was` and
 * `now` are that page before and after: what is not on it any more was undone, and goes here too.
 */
export const keepWith = (was, now) => keepOf(now.book, now.name, (kept) => {
  const turn = (k, id) => { const old = new Set([...list(was?.[k]), ...list(now[k])].map(id)); return [...list(kept[k]).filter((x) => !old.has(id(x))), ...list(now[k])]; };
  return { spellings: turn('spellings', (f) => `${f.from}\n${f.to}`), twoNames: turn('twoNames', String), stands: tidyStands(turn('stands', (s) => plain(s.name))) };
});

/** Where the rooms of a page's map are, kept for the next time the book comes in. `page` is the head of the place. */
export const keepLayOf = (page, lay, name = '') => (page?.book && list(page.holds).length ? keepOf(page.book, name, (now) => ({
  lays: [...list(now.lays).filter((l) => l.key !== page.holds[0]), { key: page.holds[0], title: page.name, lay }] })) : Promise.resolve(null));

/** The lay that was kept for one of these parts, or null. By its title only where nothing else has that title, here or there. */
export function layFor(kept, row, rows) {
  const lays = list(kept?.lays);
  const mine = lays.find((l) => row.holds.includes(l.key));
  if (mine) return mine.lay;
  const named = lays.filter((l) => plain(l.title) === plain(row.title));
  return named.length === 1 && !rows.some((r) => r !== row && (r.holds.includes(named[0].key) || plain(r.title) === plain(row.title))) ? named[0].lay : null;
}

const SAME = { answers: (a) => `${a.k}\n${a.key}\n${a.f}`, spellings: (f) => `${f.from}\n${f.to}`, twoNames: String, stands: (s) => plain(s.name) };
/** What was changed between `was` and `now`, put on `there`: what another page of the app kept meanwhile stays. */
export function withChanges(there, was, now) {
  return Object.fromEntries(Object.entries(SAME).map(([k, id]) => {
    const old = new Map(list(was?.[k]).map((x) => [id(x), x]));
    const next = new Map(list(now[k]).map((x) => [id(x), x]));
    const out = new Map(list(there?.[k]).map((x) => [id(x), x]));
    for (const key of old.keys()) if (!next.has(key)) out.delete(key);
    for (const [key, x] of next) if (!old.has(key) || !same(old.get(key), x)) out.set(key, x);
    return [k, [...out.values()]];
  }));
}
