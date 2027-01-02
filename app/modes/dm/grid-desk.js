/**
 * The arena on the DM's desk: the living map with the squares of the fight on it (core/grid.js), and what the DM does there.
 *
 *   the map      drag somebody, or press them and then a square. Whoever is up walks, and their feet are counted
 *   the row      how large it is, which part of the place, and who is picked
 *   the ground   a brush: higher, lower, a wall, water, fire. And what fills the air
 *
 * It decides nothing: lanes.js hands in what each press does, and has the fight. The map is made once and goes on from where
 * the DM looked, however often the desk is drawn.
 */

import { el } from '../../core/store.js';
import { AIRS, KINDS, SIZES, SIZE_NAMES, isPlaced, levelAt, kindAt, reach } from '../../core/grid.js';
import { painted, showRoom } from '../../core/arena-map.js';
import { arenaPicture, markOf, rowAt, squareAt } from '../../core/arena-view.js';
import { dmSees } from '../../core/living-map.js';
import { loadSheet } from '../../ui/kit.js';
import { livingMap } from '../../ui/living-map.js';

loadSheet(new URL('../../ui/living-map.css', import.meta.url).href).catch(() => {});

let map = null;
let now = null;                // what the last redraw handed in
let picked = null;             // the row in hand, by id
let of = null;                 // the fight that is of
let onFoot = true;             // does a move of whoever is up count its feet?
let brush = null;              // what the hand paints, or null: then it moves people
let wide = 1;
let stroke = null;             // the board while the hand is down: it goes out when the hand is lifted
let open = false;

const BRUSHES = [['up', 'Higher, 5 feet', { by: 1 }], ['down', 'Lower, 5 feet', { by: -1 }], ...Object.entries(KINDS).filter(([ch]) => ch !== ' ').map(([ch, k]) => [k.id, k.name, { kind: ch }]),
  ['hide', 'Hide from the players', { hide: true }], ['show', 'Show the players', { hide: false }]];

const board = () => stroke?.board || now.fight.arena.board;
/** The map with everything on it, as the DM sees it. */
function picture() {
  const { fight, up, blast } = now;
  const b = board();
  const shown = b === fight.arena.board ? fight : { ...fight, arena: { ...fight.arena, board: b } };
  const row = fight.combatants.find((c) => c.id === picked);
  const marks = [];
  if (!brush && row && row === up && onFoot && isPlaced(row)) marks.push({ as: 'reach', squares: [...reach(b, fight.combatants, row.id, now.goOf(row), now.leftOf(row)).values()].filter((x) => x.free && x.cost).map((x) => x.sq) });
  if (blast) marks.push({ as: 'blast', squares: blast });
  return arenaPicture(shown, { map: { ...dmSees(fight.arenaDm.map), title: '' }, clsOf: now.clsOf, marks, hid: b.hid || '' });
}
const redrawMap = () => { map.draw(picture()); map.pick(picked ? markOf(picked) : null); };

/** To that square: whoever is up on their own feet, and anybody else by the DM's hand. */
function goes(c, sq) {
  const { up, walk, put, redraw } = now;
  const b = board();
  const to = [Math.min(b.w - 1, Math.max(0, sq[0])), Math.min(b.h - 1, Math.max(0, sq[1]))];
  if (!(c === up && onFoot && now.fight.started && walk(c, to))) put(c.id, to);
  redraw();
}
function press(mark, [x, y]) {
  const sq = squareAt([x, y]);
  const row = mark && rowAt(now.fight, mark);
  if (row) { picked = picked === row.id ? null : row.id; now.redraw(); return; }
  const c = now.fight.combatants.find((r) => r.id === picked);
  if (c && isPlaced(c)) goes(c, sq);
}
/** The hand goes over the ground. `at` is null when it is lifted. */
function paint(at) {
  const how = BRUSHES.find(([id]) => id === brush)?.[2];
  if (!at) {
    const done = stroke;
    stroke = null;
    if (done && done.board !== now.fight.arena.board) { now.change(done.board); now.redraw(); }
    return;
  }
  stroke ||= { board: now.fight.arena.board, over: new Set() };
  const sq = squareAt(at);
  // Once over a square in one stroke, or a slow hand would pile up a mountain.
  if (!how || stroke.over.has(String(sq))) return;
  stroke.over.add(String(sq));
  stroke.board = painted(stroke.board, sq, { ...how, wide });
  redrawMap();
}

const choose = (key, label, options, value, on) => el('label', { class: 'grid-pick' }, el('span', {}, label), el('select', { 'data-keep': key, onChange: (e) => on(e.target.value) }, options.map(([v, words]) => el('option', { value: v, selected: v === value }, words))));
const tick = (key, label, on, flip, title = null) => el('button', { type: 'button', class: 'act ghost small', 'data-keep': key, 'aria-pressed': String(Boolean(on)), title, onClick: flip }, label);

/** Who is in hand: where they stand, one square on by a press, and up in the air. */
function handRow(c) {
  const b = board();
  const go = (dx, dy, words, sign) => el('button', { type: 'button', class: 'act ghost small', 'data-keep': `grid:go:${words}`, 'aria-label': `${c.name} one square ${words}`, onClick: () => goes(c, [c.sq[0] + dx, c.sq[1] + dy]) }, sign);
  const ground = kindAt(b, ...c.sq);
  const high = levelAt(b, ...c.sq) * 5;
  return el('div', { class: 'grid-hand', role: 'group', 'aria-label': `${c.name} on the map` },
    el('strong', {}, c.name), el('span', {}, `${ground.id === 'floor' ? 'on open floor' : ground.name.toLowerCase()}${high ? `, ${high > 0 ? `${high} feet up` : `${-high} feet down`}` : ''}${c.up ? `, flying ${c.up} feet over it` : ''}${c === now.up && now.fight.started ? `, ${now.leftOf(c)} feet left` : ''}`),
    go(-1, 0, 'left', '\u2190'), go(0, -1, 'up', '\u2191'), go(0, 1, 'down', '\u2193'), go(1, 0, 'right', '\u2192'),
    el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'grid:lift', onClick: () => { now.lift(c, (c.up || 0) + 10); now.redraw(); } }, 'Fly 10 ft higher'),
    c.up ? el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'grid:land', onClick: () => { now.lift(c, 0); now.redraw(); } }, 'Land') : null);
}

/** The ground and the air, for the DM to change while it is played. */
function groundFold() {
  const { change, redraw, fight } = now;
  const b = fight.arena.board;
  const set = (more) => { change({ ...b, ...more }); redraw(); };
  const air = b.air || [];
  const unseen = (fight.arenaDm.map?.rooms || []).filter((r) => !r.seen);
  const fold = el('details', { class: 'desk-fold grid-ground', open: open || null }, el('summary', { 'data-keep': 'grid:ground' }, 'Change the ground and the air'),
    el('div', { class: 'grid-row' },
      choose('grid:brush', 'Paint', [['', 'Nothing: move people'], ...BRUSHES.map(([id, name]) => [id, name])], brush || '', (v) => { brush = v || null; redraw(); }),
      choose('grid:wide', 'Brush', [['1', '1 square'], ['3', '3 across'], ['5', '5 across']], String(wide), (v) => { wide = Number(v); redraw(); })),
    el('div', { class: 'grid-row', role: 'group', 'aria-label': 'The air' }, Object.entries(AIRS).map(([id, a]) => tick(`grid:air:${id}`, a.name, air.includes(id), () => set({ air: air.includes(id) ? air.filter((x) => x !== id) : [...air, id] }), a.says)),
      air.includes('dark') ? tick('grid:lights', 'The party carries light', b.lights !== false, () => set({ lights: b.lights === false })) : null,
      tick('grid:hill', 'Advantage from higher ground', b.hill, () => set({ hill: !b.hill }), 'A rule of your own table: the book gives nothing for it.')),
    air.length ? el('p', { class: 'muted fine' }, air.map((id) => AIRS[id]?.says).filter(Boolean).join(' ')) : null,
    unseen.length ? el('div', { class: 'grid-row', role: 'group', 'aria-label': 'Rooms the players have not seen' }, el('span', {}, 'Not seen yet:'), unseen.map((r) => el('button', { type: 'button', class: 'act ghost small', 'data-keep': `grid:room:${r.id}`, 'aria-label': `Show the players ${r.name || `room ${r.n}`}`,
      onClick: () => { const next = showRoom(fight.arenaDm.map, b, r.id, true); change(next.board, next.map); redraw(); } }, r.name || `Room ${r.n}`))) : null);
  fold.addEventListener('toggle', () => { open = fold.open; if (!open && brush) { brush = null; redrawMap(); } });
  return fold;
}

/**
 * The map and what is under it. `it`: { fight, redraw, blast, up, clsOf(row), goOf(row), leftOf(row), walk(row, sq),
 * put(id, sq), relay({ size, room }), change(board, map), lift(row, feet) }, as lanes.js has them.
 */
export function gridBox(it) {
  now = it;
  const { fight, relay, redraw } = it;
  const b = fight.arena.board;
  if (of !== (fight.fightId || null)) { of = fight.fightId || null; picked = null; brush = null; stroke = null; }
  if (!fight.combatants.some((c) => c.id === picked)) picked = null;
  map ||= livingMap({ dim: 0.35, label: 'The arena', onPick: press, onMove: (mark, x, y) => { const c = rowAt(now.fight, mark); if (c) { picked = c.id; goes(c, squareAt([x, y])); } else redrawMap(); },
    onPaint: paint, painting: () => Boolean(brush), onEnter: (spot) => press(null, spot), only: (t) => ['hero', 'foe', 'person'].includes(t.kind), mine: (t) => t.id === (picked && markOf(picked)) });
  redrawMap();
  const parts = fight.arenaDm.parts || [];
  const c = fight.combatants.find((x) => x.id === picked);
  const out = fight.combatants.filter((x) => !isPlaced(x));
  return el('div', { class: 'grid-box' },
    el('div', { class: 'grid-row' },
      choose('grid:size', 'Squares', Object.keys(SIZES).map((id) => [id, SIZE_NAMES[id]]), b.size, (size) => { relay({ size }); redraw(); }),
      parts.length ? choose('grid:part', 'Where', [['', 'All of it'], ...parts.map((r) => [r.id, r.name])], b.room || '', (room) => { relay({ room }); redraw(); }) : null,
      fight.started ? tick('grid:foot', 'Count feet for whoever is up', onFoot, () => { onFoot = !onFoot; redraw(); }) : null),
    el('div', { class: `grid-map${brush ? ' is-painting' : ''}` }, map.node),
    c && isPlaced(c) ? handRow(c) : el('p', { class: 'muted fine grid-hand' }, brush ? 'Go over the map to paint. Choose "Nothing" to move people again.' : 'Drag somebody, or press them and then a square. Nothing is stopped for want of feet.'),
    out.length ? el('p', { class: 'fine', role: 'status', 'data-no-room': '' }, `There is no free square for ${out.map((x) => x.name).join(', ')}. They are in the list all the same. Lay out more of the place above, or paint open floor.`) : null,
    groundFold());
}
