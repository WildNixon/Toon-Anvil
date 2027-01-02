/**
 * The map of a whole place. A dungeon in a book is many pages, "1. Porch", "2. Long Hall", or one page with a heading
 * for each room, and each was a scene with a map of its own. Here they are one: a room for each of them, and the ways
 * between them as the words say it.
 *
 *   placeOf(page, pages)    the page with everything of its rooms in it, as sceneMap() draws it, or null when it has no rooms
 *   placesIn(pages)         every page that is such a place, with how many rooms it has
 *   placeAbove(page, pages) the place that a page is a room of: { head, n }
 *
 * Nothing is saved: it is made from the pages as they are. What the DM changes is kept with the page of the place
 * (run.living and run.lay), as with any scene. What is read aloud in a room comes into sight with that room.
 */

import { partsOf } from './pages.js';
import { roomsOf } from './living-map.js';
import { joinsIn } from './lay.js';
import { bare, sentences } from './checks.js';

const list = (x) => (Array.isArray(x) ? x : []);
const MOST = 30;
/** "3", or "3a" as 301: a number for each, and a map tells them apart by it. */
export const numberOf = (n, letter = '') => (letter ? Number(n) * 100 + letter.toLowerCase().charCodeAt(0) - 96 : Number(n));
const START = /^[\s*_#]*(?:area\s+|room\s+)?[A-Z]{0,2}(\d{1,2})([a-z])?\s?[.:)][\s*_]+(\S.*)$/;
const SMALL = new Set('a an and at by for from in into of on or the to with'.split(' '));
const DOES = /^(?:find|turn|say|open|go|take|use|place|pull|push|press|speak|read|roll|choose|pick|kill|defeat|talk|ask|give|bring|return|search|follow|enter|climb|put|make|tell|get|look|insert|touch|solve|reach|collect|gather|travel|leave|wait|cast|if|when|the (?:target|attack|creature))\b/i;
const nice = (s) => s.replace(/[_\s]+/g, ' ').replace(/[*#:.\s]+$/, '').trim();
const titled = (s) => (s === s.toUpperCase() ? s.toLowerCase().replace(/(^|[\s-])([a-z])/g, (all, gap, c) => gap + c.toUpperCase()).replace(/\s(A|An|And|At|By|For|From|In|Of|On|Or|The|To|With)(?=\s)/g, (w) => w.toLowerCase()) : s);

/** The head of a room in a line: { n, name, rest }, or null. "3. Cellar", "3. CELLAR Webs fill it", "3. Cellar. Webs fill it". */
export function roomHead(line) {
  const m = START.exec(bare(line));
  if (!m || DOES.test(m[3])) return null;
  const n = numberOf(m[1], m[2]);
  const rest = m[3];
  const caps = /^((?:[A-Z\d][A-Z\d'\u2019-]*(?:[\s_]+|$)){1,7})(?=[_\s]*(?:[A-Z\u201c"][a-z\s]|$))/.exec(`${rest} `);
  // The first word of the sentence after it may be a single capital: "BARRACKS A stair leads down".
  if (caps && /[A-Z]{3}/.test(caps[1])) {
    const words = caps[1].trim().split(/[\s_]+/);
    if (words.length > 1 && words.at(-1).length === 1) words.pop();
    const name = nice(words.join(' '));
    return { n, name: titled(name).slice(0, 60), rest: rest.slice(rest.indexOf(words.at(-1), name.length - words.at(-1).length) + words.at(-1).length).replace(/^[_\s.:]+/, '') };
  }
  const own = (t) => t.length > 1 && t.length <= 44 && !/[.!?;,|]/.test(t) && t.split(/\s+/).every((w, i) => /^[A-Z\d'\u2019(]/.test(w) || (i && SMALL.has(w.toLowerCase())));
  const whole = nice(rest);
  if (own(whole)) return { n, name: whole, rest: '' };
  const cut = /^([^.:|]{2,44})[.:]\s+(.+)$/.exec(rest);
  return cut && own(nice(cut[1])) ? { n, name: nice(cut[1]), rest: cut[2] } : null;
}

const depth = (p) => p.depth ?? 1;
const inOrder = new WeakMap();
/** The pages of an adventure as the book has them, its boxes after the page they are of. Made once for a list of pages. */
function ordered(pages) {
  if (!inOrder.has(pages)) {
    const by = new Map();
    for (const p of pages) if (p.within && !p._error && p.kind !== 'quest' && !p.boxOf) by.set(p.within, [...(by.get(p.within) || []), p]);
    for (const all of by.values()) all.sort((a, b) => (a.order ?? 0) - (b.order ?? 0) || a.id.localeCompare(b.id));
    inOrder.set(pages, by);
  }
  return inOrder.get(pages);
}
/** The pages that stand under a page, in order. */
function under(page, pages) {
  const all = ordered(pages).get(page.within) || [];
  const at = all.findIndex((p) => p.id === page.id);
  if (at < 0) return [];
  const end = all.findIndex((p, i) => i > at && depth(p) <= depth(page));
  return all.slice(at + 1, end < 0 ? all.length : end);
}

/** The rooms of a page and of what stands under it: [{ n, name, page, parts }], in the order they are found. */
function roomsUnder(page, pages) {
  const runs = [[]];
  const loose = [];
  let now = null;
  const begin = (head, from) => {
    // A number that was there already begins another place in the same pages.
    if (runs.at(-1).some((r) => r.n === head.n)) runs.push([]);
    now = { n: head.n, name: head.name, page: from, parts: [] };
    runs.at(-1).push(now);
  };
  const take = (p, asRoom) => {
    for (const part of partsOf(p)) {
      let lines = [];
      const put = () => { const text = lines.join('\n').trim(); if (text) (now ? now.parts : loose).push({ ...part, text, of: p.id }); lines = []; };
      if (part.as === 'read' || asRoom) lines = [part.text];
      else for (const line of String(part.text || '').split('\n')) {
        const head = roomHead(line);
        if (head) { put(); begin(head, null); if (head.rest) lines.push(head.rest); } else lines.push(line);
      }
      put();
    }
  };
  take(page, false);
  let inside = null;          // the numbered page that what follows stands under
  for (const p of under(page, pages)) {
    if (inside && depth(p) > depth(inside)) { take(p, true); continue; }
    inside = null;
    const head = roomHead(p.name || '');
    // Another place with rooms of its own, further in, is not of this one.
    if (head) { begin(head, p.id); inside = p; take(p, true); } else { now = null; take(p, false); }
  }
  const best = runs.reduce((a, b) => (b.length > a.length ? b : a)).slice(0, MOST).sort((a, b) => a.n - b.n);
  return { rooms: best, loose };
}

const made = new WeakMap();
/** A page with its rooms as one place, or null. The same pages give the same one. */
export function placeOf(page, pages = []) {
  if (!page || page.place) return page || null;
  const was = made.get(page);
  if (was && was.pages === pages) return was.place;
  const place = build(page, pages);
  made.set(page, { pages, place });
  return place;
}
function build(page, pages) {
  const { rooms, loose } = roomsUnder(page, pages);
  // What the DM added by hand, for a room that the words do not give (modes/dm/scan-guide.js).
  for (const r of list(page.run?.lay?.more)) if (Number.isInteger(r?.n) && !rooms.some((x) => x.n === r.n)) rooms.push({ n: r.n, name: String(r.name || `Room ${r.n}`).slice(0, 60), page: null, parts: [] });
  if (rooms.length < 2 || rooms.length <= roomsOf(page).length) return null;
  const rows = rooms.map((r) => ({ n: r.n, name: r.name, page: r.page, text: bare(r.parts.map((p) => p.text).join(' ')).replace(/\s+/g, ' ').slice(0, 240), to: [] }));
  const by = new Map(rows.map((r) => [r.n, r]));
  const no = new Set(list(page.run?.lay?.no));
  const joins = [];
  for (const r of rooms) for (const p of r.parts) for (const said of sentences(bare(p.text))) {
    for (const j of joinsIn(said, rows, r.n)) {
      const key = `join:${Math.min(r.n, j.to)}-${Math.max(r.n, j.to)}`;
      if (no.has(key)) continue;
      const had = joins.find((x) => (x.a === r.n && x.b === j.to) || (x.b === r.n && x.a === j.to));
      if (!had) { joins.push({ a: r.n, b: j.to, wall: j.wall, hidden: j.hidden }); by.get(r.n).to.push(j.to); by.get(j.to).to.push(r.n); } else { if (!had.wall && j.wall) Object.assign(had, { a: r.n, b: j.to, wall: j.wall }); had.hidden ||= j.hidden; }
    }
  }
  // Of a room that nobody says a word about the way to, the book's own order is the best there is.
  rows.forEach((r, i) => { const near = rows[i - 1] || rows[i + 1]; if (!r.to.length && near && !no.has(`join:${Math.min(r.n, near.n)}-${Math.max(r.n, near.n)}`)) { r.to.push(near.n); if (!near.to.includes(r.n)) near.to.push(r.n); } });
  return { ...page, parts: [...loose, ...rooms.flatMap((r) => r.parts.map((p, i) => ({ ...p, id: `${p.id}:${r.n}:${i}`, room: r.n })))],
    foes: [...new Set([...list(page.foes), ...rooms.flatMap((r) => list(pages.find((p) => p.id === r.page)?.foes))])], place: { rows, joins } };
}

const allOf = new WeakMap();
/** The places of an adventure: [{ page, rooms: [{ n, name, page }] }]. */
export function placesIn(pages) {
  if (!allOf.has(pages)) {
    const all = [...ordered(pages).values()].flat().flatMap((p, i) => { const place = roomHead(p.name || '') ? null : placeOf(p, pages); return place ? [{ page: p, rooms: place.place.rows, i }] : []; });
    // A chapter has the rooms of the dungeon in it as well. The dungeon is the place, and a room is in one place.
    const mark = (r) => `${r.n} ${r.name}`;
    const taken = new Set();
    const out = [];
    for (const x of [...all].sort((a, b) => b.rooms.length - a.rooms.length || depth(b.page) - depth(a.page) || b.i - a.i)) {
      const mine = x.rooms.map((r) => `${x.page.within} ${mark(r)}`);
      if (mine.filter((m) => taken.has(m)).length * 2 > mine.length) continue;
      mine.forEach((m) => taken.add(m));
      out.push(x);
    }
    allOf.set(pages, out.sort((a, b) => a.i - b.i));
  }
  return allOf.get(pages);
}
/** The place that this page is a room of, or null. */
export function placeAbove(page, pages) {
  if (!page?.within) return null;
  for (const { page: head, rooms } of placesIn(pages)) { const r = rooms.find((x) => x.page === page.id); if (r) return { head, n: r.n }; }
  return null;
}
