/**
 * "Draw this map again": the page of the book with its map on one side, the rooms of the app on the other. The DM presses
 * where each room is, and the app draws its own map with the rooms there (core/living-map.js, asPressed). With "Follow the
 * walls" the floor around each spot is followed to its wall (core/trace.js), and that is the shape of the room.
 *
 * The picture stays on this computer. Nothing of it is kept or sent, only the spots and the corners, as parts of its
 * width and height. The same guide puts the lands of the world where they belong.
 *
 *   openGuide(what)   { title, rows: [{ n, name }], start, pages, page, book, rooms, draw(draft), away(), redraw() }
 *   guide()           { stage, side } while it is open, or null
 */

import { el, toast } from '../../core/store.js';
import { bookPagePicture } from '../../core/shelf.js';
import { plainRoom, traced } from '../../core/trace.js';
import { s } from '../../ui/charts/frame.js';
import { btn, fine } from './screen-parts.js';

const WIDE = 1000;                      // the picture is this wide in the guide's own measure
let g = null;

const round = (v) => Math.round(Math.min(1, Math.max(0, v)) * 10000) / 10000;
const copy = (d) => ({ at: { ...d.at }, edge: structuredClone(d.edge), hand: new Set(d.hand), more: d.more.map((r) => ({ ...r })) });
const rows = () => [...g.what.rows.filter((r) => !g.d.more.some((m) => m.n === r.n)), ...g.d.more].sort((a, b) => a.n - b.n);
const nameOf = (r) => (g.what.rooms ? `${r.n > 99 ? `${Math.floor(r.n / 100)}${String.fromCharCode(96 + (r.n % 100))}` : r.n}. ${r.name}` : r.name);

export function openGuide(what) {
  const was = what.start || {};
  g = { what, d: { at: { ...(was.at || {}) }, edge: structuredClone(was.edge || {}), hand: new Set(Object.keys(was.edge || {}).map(Number)), more: (was.more || []).map((r) => ({ ...r })) },
    was: [], follow: what.rooms, now: null, page: was.scan?.page || what.page || 1, tall: was.scan?.tall || 1.3, feet: was.scan?.feet || '', url: null, grey: null, says: '', zoom: 1, changed: false };
  g.now = next();
  g.svg = s('svg', { class: 'sg-pic', role: 'img', tabindex: '0', 'aria-label': 'The map in the book. Press where the room is.' });
  g.stage = el('div', { class: 'sg-stage' }, g.svg);
  g.svg.addEventListener('pointerdown', down);
  g.svg.addEventListener('keydown', keyed);
  if (what.book) load(); else { g.says = 'Choose a picture of the map from this computer.'; paint(); }
  return g;
}
export function shutGuide() {
  if (g?.url) URL.revokeObjectURL(g.url);
  g = null;
}
export const guide = () => g && { stage: g.stage, side: side(), changed: g.changed };
/** What was done so far is drawn, by whatever way the guide is left. */
export function endGuide() {
  if (!g) return null;
  const { at, edge, more } = g.d;
  const out = { at, edge, more, scan: { page: g.file ? null : g.page, tall: Math.round(g.tall * 10000) / 10000, ...(Number(g.feet) >= 10 ? { feet: Number(g.feet) } : {}) } };
  const { what, changed } = g;
  shutGuide();
  return changed ? what.draw(out) : what.away();
}

/** The first one without a place. */
const next = () => rows().find((r) => !g.d.at[r.n])?.n ?? null;

/* ---------- the picture ---------- */

async function load(file = null) {
  const mine = g;
  mine.says = 'Fetching the page...';
  mine.what.redraw();
  try {
    const blob = file || await bookPagePicture(mine.what.book, mine.page);
    const url = URL.createObjectURL(blob);
    const img = new Image();
    img.src = url;
    await img.decode();
    if (g !== mine) { URL.revokeObjectURL(url); return; }
    if (mine.url) URL.revokeObjectURL(mine.url);
    Object.assign(mine, { url, file: Boolean(file), tall: img.naturalHeight / img.naturalWidth, says: '' });
    const canvas = document.createElement('canvas');
    canvas.width = WIDE;
    canvas.height = Math.min(4000, Math.round(WIDE * mine.tall));
    const c = canvas.getContext('2d', { willReadFrequently: true });
    c.drawImage(img, 0, 0, canvas.width, canvas.height);
    const { data } = c.getImageData(0, 0, canvas.width, canvas.height);
    const grey = new Uint8Array(canvas.width * canvas.height);
    for (let i = 0; i < grey.length; i += 1) grey[i] = (data[i * 4] * 299 + data[i * 4 + 1] * 587 + data[i * 4 + 2] * 114) / 1000;
    mine.grey = { w: canvas.width, h: canvas.height, grey };
  } catch (err) { if (g === mine) mine.says = file ? 'That file is no picture this browser can show.' : err.message || 'The page could not be fetched.'; }
  if (g === mine) { paint(); mine.what.redraw(); }
}
function turn(to) {
  const page = Math.round(Number(to));
  if (!(page >= 1 && page < 100000) || page === g.page) return;
  g.page = page;
  load();
}

/* ---------- hands on it ---------- */

const spotOf = (e) => { const b = g.svg.getBoundingClientRect(); return [round((e.clientX - b.left) / b.width), round((e.clientY - b.top) / b.height)]; };
function change(fn) {
  g.was = [...g.was.slice(-40), copy(g.d)];
  fn(g.d);
  g.changed = true;
}
/** The rooms whose wall was not set by hand get it from the picture. */
function follow() {
  if (!g.what.rooms || !g.follow || !g.grey) return;
  const spots = Object.entries(g.d.at).map(([n, at]) => ({ n: Number(n), at }));
  const got = spots.length ? traced(g.grey, spots) : new Map();
  for (const { n } of spots) if (!g.d.hand.has(n)) { if (got.has(n)) g.d.edge[n] = got.get(n); else delete g.d.edge[n]; }
}
function put(at) {
  if (g.now === null) { g.says = g.what.rooms ? 'Every room has its place. Pick one in the list to move it.' : 'Every land has its place. Pick one in the list to move it.'; g.what.redraw(); return; }
  const n = g.now;
  const first = !g.d.at[n];
  g.says = '';
  change((d) => { d.at[n] = at; delete d.edge[n]; d.hand.delete(n); follow(); });
  if (first) g.now = next();
  paint();
  g.what.redraw();
}
function down(e) {
  if (e.button || !g.url) return;
  const corner = e.target.closest?.('[data-corner]');
  if (!corner) { put(spotOf(e)); return; }
  e.preventDefault();
  const [n, i] = corner.dataset.corner.split(':').map(Number);
  let begun = false;
  const move = (m) => { if (!begun) { begun = true; change((d) => { d.hand.add(n); }); } g.d.edge[n][i] = spotOf(m); paint(); };
  const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); if (begun) g?.what.redraw(); };
  addEventListener('pointermove', move);
  addEventListener('pointerup', up);
}
/** Without a mouse: Enter puts it in the middle of what is in view, and the arrows move the one that is picked. */
function keyed(e) {
  const by = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
  if (e.key === 'Enter') {
    const [b, v] = [g.svg.getBoundingClientRect(), g.stage.getBoundingClientRect()];
    put(spotOf({ clientX: Math.max(b.left, v.left) + Math.min(b.width, v.width) / 2, clientY: Math.max(b.top, v.top) + Math.min(b.height, v.height) / 2 }));
  } else if (by && g.now !== null && g.d.at[g.now]) { const [x, y] = g.d.at[g.now]; put([round(x + by[0] * 0.01), round(y + (by[1] * 0.01) / g.tall)]); } else return;
  e.preventDefault();
}

/* ---------- drawing ---------- */

function paint() {
  const H = Math.round(WIDE * g.tall);
  g.svg.setAttribute('viewBox', `0 0 ${WIDE} ${H}`);
  g.svg.style.width = `${g.zoom * 100}%`;
  const P = ([x, y]) => [Math.round(x * WIDE), Math.round(y * H)];
  const out = [s('rect', { width: WIDE, height: H, fill: '#2a2622' })];
  if (g.url) out.push(s('image', { href: g.url, width: WIDE, height: H, preserveAspectRatio: 'none' }));
  for (const [n, pts] of Object.entries(g.d.edge)) out.push(s('polygon', { class: `sg-wall${Number(n) === g.now ? ' is-now' : ''}`, points: pts.map(P).map((p) => p.join(',')).join(' ') }));
  for (const r of rows()) {
    if (!g.d.at[r.n]) continue;
    const [x, y] = P(g.d.at[r.n]);
    out.push(s('g', { class: `sg-spot${r.n === g.now ? ' is-now' : ''}` }, s('circle', { cx: x, cy: y, r: 13 }), s('text', { x, y: y + 5, 'text-anchor': 'middle' }, g.what.rooms ? nameOf(r).split('.')[0] : r.name.slice(0, 1))));
  }
  if (g.now !== null) (g.d.edge[g.now] || []).forEach((p, i) => { const [x, y] = P(p); out.push(s('circle', { class: 'sg-corner', cx: x, cy: y, r: 7, 'data-corner': `${g.now}:${i}` })); });
  g.svg.replaceChildren(...out);
}

function side() {
  const all = rows();
  const placed = all.filter((r) => g.d.at[r.n]).length;
  const what = g.what.rooms ? 'room' : 'land';
  const now = all.find((r) => r.n === g.now);
  const again = () => { paint(); g.what.redraw(); };
  const pick = (r) => { g.now = r.n; g.says = ''; again(); };
  const row = (r) => el('li', { class: `mr-thing${r.n === g.now ? ' is-picked' : ''}` },
    el('button', { type: 'button', class: 'mr-name', 'aria-pressed': String(r.n === g.now), 'data-keep': `sg:row:${r.n}`, onClick: () => pick(r) }, nameOf(r)), el('span', { class: 'muted fine' }, g.d.at[r.n] ? (g.d.edge[r.n] ? 'placed, with its wall' : 'placed') : 'to place'),
    r.n === g.now && g.d.at[r.n] ? el('div', { class: 'btnrow' },
      g.what.rooms ? btn('Set its corners', () => { change((d) => { d.edge[r.n] ||= plainRoom(...d.at[r.n], g.tall); d.hand.add(r.n); }); again(); }, { keep: `sg:corners:${r.n}`, off: g.d.hand.has(r.n) }) : null,
      g.what.rooms && g.d.edge[r.n] ? btn('Plain shape', () => { change((d) => { delete d.edge[r.n]; d.hand.add(r.n); }); again(); }, { keep: `sg:plain:${r.n}` }) : null,
      btn('Take its place away', () => { change((d) => { delete d.at[r.n]; delete d.edge[r.n]; d.hand.delete(r.n); follow(); }); again(); }, { keep: `sg:off:${r.n}` })) : null);
  const number = el('input', { type: 'number', min: 1, value: g.page, 'aria-label': 'Page of the book', 'data-keep': 'sg:page', onChange: (e) => turn(e.target.value) });
  const file = el('input', { type: 'file', accept: 'image/*', hidden: true, onChange: (e) => { const f = e.target.files[0]; if (f) load(f); } });
  const more = el('input', { type: 'text', maxlength: '60', placeholder: 'Name of a room', 'aria-label': 'A room the app does not have', 'data-keep': 'sg:more' });
  const add = () => {
    const m = /^\s*(?:(\d{1,2})[.:)]?\s+)?(.*\S)\s*$/.exec(more.value);
    if (!m) { toast('Type what the room is called.', 'warn'); return; }
    const taken = new Set(rows().map((r) => r.n));
    let n = Number(m[1]) || 1;
    if (m[1] && taken.has(n)) { toast(`There is a room ${n} already.`, 'warn'); return; }
    while (taken.has(n)) n += 1;
    change((d) => { d.more.push({ n, name: m[2] }); });
    more.value = '';
    g.now = n;
    again();
  };
  return [el('h3', {}, g.what.title),
    el('p', { class: 'sg-say', role: 'status' }, g.says || (now && !g.d.at[now.n] ? `Press on the picture where ${nameOf(now)} is.` : now ? `${nameOf(now)} is placed. Press another spot to move it.` : `All ${all.length} are placed.`)),
    el('div', { class: 'btnrow' }, btn('Draw the map', () => endGuide(), { kind: 'small', keep: 'sg:draw', off: placed < 2 }), btn('Undo', () => { g.d = g.was.pop(); if (g.now === null || !g.d.at[g.now]) g.now = next(); again(); }, { keep: 'sg:undo', off: !g.was.length }),
      btn('Not now', () => { const { what } = g; shutGuide(); what.away(); }, { keep: 'sg:away' })),
    g.what.book ? el('div', { class: 'btnrow sg-page' }, btn('\u2190', () => turn(g.page - 1), { name: 'The page before', keep: 'sg:before', off: g.page < 2 }), number, btn('\u2192', () => turn(g.page + 1), { name: 'The next page', keep: 'sg:after' }),
      ...g.what.pages.slice(0, 8).map((p) => btn(`Page ${p}`, () => turn(p), { name: `Page ${p}, which has a map`, pressed: p === g.page, keep: `sg:p:${p}` }))) : null,
    el('div', { class: 'btnrow' }, btn('Larger', () => { g.zoom = Math.min(4, g.zoom * 1.4); again(); }, { keep: 'sg:larger' }), btn('Smaller', () => { g.zoom = Math.max(0.4, g.zoom / 1.4); again(); }, { keep: 'sg:smaller' }),
      btn('Another picture', () => file.click(), { name: 'Take a picture of the map from this computer', keep: 'sg:file' }), file),
    g.what.rooms ? el('label', { class: 'mr-check' }, el('input', { type: 'checkbox', checked: g.follow || null, 'data-keep': 'sg:follow', onChange: (e) => { const on = e.target.checked; change((d) => { g.follow = on; if (on) follow(); else for (const n of Object.keys(d.edge)) if (!d.hand.has(Number(n))) delete d.edge[n]; }); again(); } }), 'Follow the walls') : null,
    el('label', { class: 'sg-feet' }, g.what.rooms ? 'How many feet the whole picture is wide, if you know it' : 'How many miles the whole picture is wide, if you know it', el('input', { type: 'number', min: 10, max: 20000, value: g.feet, 'data-keep': 'sg:feet', onChange: (e) => { g.feet = e.target.value; g.changed = true; } })),
    el('p', { class: 'muted fine' }, `${placed} of ${all.length} placed.`), el('ul', { class: 'mr-things' }, all.map(row)),
    g.what.rooms ? el('div', { class: 'btnrow' }, more, btn(`Add a ${what}`, add, { keep: 'sg:add' })) : null,
    fine('The picture helps you alone. It is not copied, kept or shown to anybody.')];
}
