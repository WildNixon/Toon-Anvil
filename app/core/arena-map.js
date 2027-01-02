/**
 * The arena out of a living map: the same place, laid out on the squares of a fight (grid.js).
 *
 * The DM's page alone loads this. Nothing is thrown by chance: the same map at the same
 * size is the same arena each time. It is the whole place or one room of it, drawn out to the
 * size the DM chose; what stands there keeps its own size, and the room between grows.
 *
 * What it reads off the map: walls, and the ways through them. Trees, pillars and tables, as
 * cover. Rivers, pools, pits, fires, webs and rubble, as ground that slows or bites. Hills, ledges and
 * galleries, by what kind of place it is. What is hidden on the map is not on the board: it stands in `secrets`.
 */

import { GROUNDS } from './living-map.js';
import { dice, inside, wallOf } from './map-shape.js';
import { HIGHEST, KINDS, LOWEST, SIZES, SQ, heightLetter } from './grid.js';

const held = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
const list = (x) => (Array.isArray(x) ? x : []);

/** What stands on a map, as the ground of a square: [the letter, how far from its middle it goes, in points]. */
const STANDS = {
  tree: ['T', 0], pine: ['T', 0], palm: ['T', 0], pillar: ['T', 0], statue: ['T', 0], stalagmite: ['T', 0], boulder: ['T', 20], well: ['T', 20], fountain: ['T', 26], crystal: ['T', 0], cabinet: ['T', 0], shelf: ['T', 22], tent: ['T', 26], ruin: ['T', 20],
  house: ['#', 30], tower: ['#', 24],
  table: ['o', 22], bar: ['o', 28], bed: ['o', 20], bench: ['o', 22], crate: ['o', 0], barrel: ['o', 0], chest: ['o', 0], altar: ['o', 26], throne: ['o', 18], coffin: ['o', 18], cart: ['o', 24], piano: ['o', 24], cauldron: ['o', 0], anvil: ['o', 0],
  grave: ['o', 0], cage: ['o', 20], boat: ['o', 26], rock: ['o', 0], brazier: ['o', 0], horse: ['o', 0],
  fire: ['f', 14], pool: ['~', 26], web: ['w', 26],
  rubble: [',', 20], bush: [',', 14], reeds: [',', 12], cactus: [',', 0], drift: [',', 24], mushrooms: [',', 0], chair: [',', 0], bones: [',', 0],
  stairs: ['^', 20], ladder: ['^', 0],
};
const PIT = [24, -2];

/** How high a place is, by its kind: [how many, steps, how wide in squares, `cliff`: straight up]. */
const RISES = { mountain: [3, 3, 7], grass: [2, 2, 6], forest: [2, 1, 6], desert: [3, 2, 6], snow: [2, 2, 6], coast: [1, 2, 6], grave: [1, 1, 5], cave: [2, 2, 4, true], lava: [2, 1, 4, true], void: [2, 2, 4, true], stone: [1, 1, 4, true], crypt: [1, 1, 3, true] };

/** What the whole place is filled with, from the light and the sky of the map, and the wind of the day. */
export function airOf({ light, sky, ground }, wind = null) {
  const out = [];
  if (light === 'dark') out.push('dark'); else if (light === 'night' || light === 'dusk') out.push('dim');
  if (['rain', 'storm', 'snow'].includes(sky)) out.push('wet');
  if (sky === 'fog') out.push('fog');
  if (sky === 'ash') out.push('ash');
  if (sky === 'storm' || sky === 'leaves' || (wind === 'gale' && !GROUNDS[ground]?.inside)) out.push('wind');
  return out;
}

/** How many squares a place takes with the walls around it, or null while the feet of one of its rooms are not known. */
export function trueSize(map, room = null) {
  const rooms = room ? map.rooms.filter((r) => r.id === room) : map.rooms;
  if (!rooms.length || !rooms.every((r) => r.sized)) return null;
  const span = (at, size) => Math.ceil((Math.max(...rooms.map((r) => r[at] + r[size] / 2)) - Math.min(...rooms.map((r) => r[at] - r[size] / 2))) / SQ) + 2;
  return [span('x', 'w'), span('y', 'h')];
}

/** Which size suits it: a room or few is small, many or something huge is large. */
export function sizeFor(map, room, many, huge = false) {
  // Where the feet are known, the smallest that holds them.
  const need = trueSize(map, room);
  const fits = need && ['small', 'standard', 'wide', 'large'].find((id) => need[0] <= SIZES[id][0] && need[1] <= SIZES[id][1]);
  if (fits) return fits;
  if (huge || many > 14) return 'large';
  if (!room && map.rooms.length > 1) return 'large';
  return room && map.rooms.length > 1 && many <= 9 ? 'small' : 'standard';
}

/** Where the river runs, as ui/living-map.js draws it: how far it is to the side at a height, for a box that is `h` high. */
function riverAt(h) {
  const pts = [];
  for (const [a, b, c, d] of [[[0, -h], [90, -h * 0.6], [-80, -h * 0.3], [0, 0]], [[0, 0], [80, h * 0.3], [-90, h * 0.6], [0, h]]]) {
    for (let i = 0; i <= 40; i += 1) { const t = i / 40; const u = 1 - t; pts.push([0, 1].map((k) => u ** 3 * a[k] + 3 * u * u * t * b[k] + 3 * u * t * t * c[k] + t ** 3 * d[k])); }
  }
  return pts;
}
const toLine = ([x, y], [ax, ay], [bx, by]) => {
  const l = (bx - ax) ** 2 + (by - ay) ** 2;
  const t = l ? held(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / l, 0, 1) : 0;
  return Math.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay));
};

const walled = (ground) => GROUNDS[ground]?.inside === true;

/** The map, drawn out to so many squares: the whole of it, or one room. */
function drawnOut(map, { w, h, room }) {
  const rooms = room ? map.rooms.filter((r) => r.id === room) : map.rooms;
  const one = map.rooms.length === 1;
  const [W, H] = [w * SQ, h * SQ];
  const ids = new Set(rooms.map((r) => r.id));
  const here = (p) => ids.has(p.room) || one;
  const put = (to, kx, ky) => ({ ...map, w: W, h: H, rooms: rooms.map((r) => ({ ...r, ...to(r), w: Math.round(r.w * kx), h: Math.round(r.h * ky) })), ways: map.ways.filter((v) => ids.has(v.a) && ids.has(v.b)),
    decor: map.decor.filter(here).map((d) => ({ ...d, ...to(d) })), things: map.things.filter(here).map((t) => ({ ...t, ...to(t) })) });
  // Rooms whose feet are known are not drawn out: a square is 5 feet, and the walls lie on the squares.
  const need = trueSize(map, room);
  if (need && need[0] <= w && need[1] <= h) {
    const [l, t] = [Math.min(...rooms.map((r) => r.x - r.w / 2)), Math.min(...rooms.map((r) => r.y - r.h / 2))];
    const [dx, dy] = [Math.max(1, Math.floor((w - need[0]) / 2) + 1) * SQ - l, Math.max(1, Math.floor((h - need[1]) / 2) + 1) * SQ - t];
    const on = put((p) => ({ x: Math.round(p.x + dx), y: Math.round(p.y + dy) }), 1, 1);
    const fits = (d) => d.x >= 0 && d.y >= 0 && d.x < W && d.y < H;
    return { ...on, decor: on.decor.filter(fits), things: on.things.map((x) => (fits(x) ? x : { ...x, x: held(x.x, 0, W - 1), y: held(x.y, 0, H - 1) })) };
  }
  // Inside, the walls are the edge of it: the squares the DM chose are for the fight, and not for the rock around it.
  const pts = rooms.flatMap(wallOf);
  const [x0, y0, x1, y1] = [Math.min(...pts.map((p) => p[0])), Math.min(...pts.map((p) => p[1])), Math.max(...pts.map((p) => p[0])), Math.max(...pts.map((p) => p[1]))];
  const [mx, my] = [(x1 - x0) * (walled(map.ground) ? 1 / w : 0.06), (y1 - y0) * (walled(map.ground) ? 1 / h : 0.06)];
  const box = one && !walled(map.ground) ? [0, 0, map.w, map.h] : [x0 - mx, y0 - my, x1 + mx, y1 + my];
  const [kx, ky] = [W / (box[2] - box[0]), H / (box[3] - box[1])];
  const to = (p) => ({ x: Math.round((p.x - box[0]) * kx), y: Math.round((p.y - box[1]) * ky) });
  return put(to, kx, ky);
}

/** The squares whose middle is no farther from a point than so many points, and always the one it is on. */
function around(b, x, y, r) {
  const out = [];
  const [cx, cy] = [Math.floor(x / SQ), Math.floor(y / SQ)];
  const n = Math.ceil(r / SQ);
  for (let v = cy - n; v <= cy + n; v += 1) for (let u = cx - n; u <= cx + n; u += 1) {
    if (u < 0 || v < 0 || u >= b.w || v >= b.h) continue;
    if ((u === cx && v === cy) || Math.hypot((u + 0.5) * SQ - x, (v + 0.5) * SQ - y) <= r) out.push(v * b.w + u);
  }
  return out;
}

/** What of the board the players have not seen: everything that is not in a room they are in, or at its wall. */
export function hidOf(map, b) {
  if (map.rooms.every((r) => r.seen)) return '';
  const seen = new Set(map.rooms.filter((r) => r.seen).map((r) => r.id));
  const clear = new Set();
  const near = (i) => { const [x, y] = [i % b.w, Math.floor(i / b.w)]; for (let v = -1; v < 2; v += 1) for (let u = -1; u < 2; u += 1) if (x + u >= 0 && x + u < b.w && y + v >= 0 && y + v < b.h) clear.add((y + v) * b.w + x + u); };
  const shapes = map.rooms.filter((r) => r.seen).map((r) => wallOf(r));
  const at = new Map(map.rooms.map((r) => [r.id, r]));
  const ways = map.ways.filter((w) => seen.has(w.a) && seen.has(w.b)).map((w) => [at.get(w.a), at.get(w.b)].map((r) => [r.x, r.y]));
  for (let i = 0; i < b.w * b.h; i += 1) {
    const p = [(i % b.w + 0.5) * SQ, (Math.floor(i / b.w) + 0.5) * SQ];
    if (shapes.some((s) => inside(p, s)) || ways.some(([a, c]) => toLine(p, a, c) < 36)) near(i);
  }
  return Array.from({ length: b.w * b.h }, (_, i) => (clear.has(i) ? '0' : '1')).join('');
}

/**
 * The arena: { board, map, secrets, starts }.
 *   board     what grid.js plays on, and `size` and `room` as they were chosen
 *   map       the living map drawn out to it, without who fights
 *   secrets   what is hidden there: [{ name, sq, r }]
 *   starts    where the map has people: { heroes: { characterId: sq }, foes: [{ of: monsterId, sq }], party: sq, back: sq }
 */
export function arenaOf(map, { size = 'standard', room = null, wind = null } = {}) {
  const [w, h] = SIZES[size] || SIZES.standard;
  const only = room && map.rooms.some((r) => r.id === room) ? room : null;
  const out = drawnOut(map, { w, h, room: only });
  const cells = new Array(w * h).fill('.');
  const high = new Array(w * h).fill(0);
  const b = { w, h };
  const mid = (i) => [(i % w + 0.5) * SQ, (Math.floor(i / w) + 0.5) * SQ];
  const shapes = out.rooms.map(wallOf);
  const R = dice(`arena:${map.id}:${out.rooms[0]?.seed}`);
  const many = map.rooms.length > 1;

  // Walls. In the open there are none, and off the paths of a place with several parts it is rough.
  const around1 = out.ground === 'ship' ? '~' : walled(out.ground) ? '#' : many && !only ? ',' : '.';
  const at = new Map(out.rooms.map((r) => [r.id, r]));
  const ways = out.ways.map((v) => [at.get(v.a), at.get(v.b)].map((r) => [r.x, r.y]));
  const indoors = cells.map((_, i) => shapes.some((s) => inside(mid(i), s)));
  const isWay = cells.map((_, i) => ways.some(([a, c]) => toLine(mid(i), a, c) < 34));
  cells.forEach((_, i) => { if (!indoors[i] && !isWay[i]) cells[i] = around1; });

  // How high it is. By dice of its own, so that it says nothing of what is hidden.
  const [hills, steps, wide, cliff] = RISES[out.ground] || [0, 0, 0];
  const lift = (x, y, r, top, sheer) => cells.forEach((ch, i) => {
    if (ch === '#') return;
    const d = Math.hypot((mid(i)[0] - x) / SQ, (mid(i)[1] - y) / SQ) / r;
    if (d < 1) high[i] = Math.max(high[i], sheer ? top : Math.ceil(top * (1 - d) * 1.15 - 0.001) > top ? top : Math.ceil(top * (1 - d)));
  });
  for (let n = 0; n < hills * (size === 'small' ? 0.5 : 1); n += 1) {
    const r = out.rooms[n % out.rooms.length];
    const a = R() * Math.PI * 2;
    const k = 0.32 + R() * 0.28;
    lift(r.x + Math.cos(a) * r.w * k, r.y + Math.sin(a) * r.h * k, wide * (0.75 + R() * 0.5) * Math.min(w, h) / 30, Math.max(1, steps - (n % 2)), cliff);
  }
  if (out.ground === 'ship') { const r = out.rooms[0]; const from = r.x - r.w * 0.27; cells.forEach((ch, i) => { if (ch === '.' && mid(i)[0] < from) high[i] = 2; if (ch === '.' && Math.abs(mid(i)[0] - from) < SQ / 2 && Math.abs(mid(i)[1] - r.y) < SQ) cells[i] = '^'; }); }

  const secrets = [];
  const lamps = [];
  const sq = (t) => [held(Math.floor(t.x / SQ), 0, w - 1), held(Math.floor(t.y / SQ), 0, h - 1)];
  const put = (draw, x, y, k = 1) => {
    if (draw === 'pit') { for (const i of around(b, x, y, PIT[0] * k)) if (cells[i] !== '#') { high[i] = PIT[1]; cells[i] = '.'; } return; }
    const [ch, r] = STANDS[draw] || [];
    if (!ch) return;
    for (const i of around(b, x, y, r * k)) if (cells[i] !== '#' && (ch !== ',' || cells[i] === '.')) cells[i] = ch;
  };
  for (const d of out.decor) if (!(walled(out.ground) && !indoors[sq(d)[1] * w + sq(d)[0]])) put(d.draw, d.x, d.y, d.s);

  // A river runs from the top to the foot, and a bridge goes over it.
  const shown = out.things.filter((t) => t.seen && t.own !== true);
  for (const t of shown.filter((x) => x.draw === 'river')) {
    const line = riverAt(h * SQ).map(([x, y]) => [x + t.x, y + t.y]);
    cells.forEach((ch, i) => { if (ch !== '#' && line.some((p, n) => n && toLine(mid(i), line[n - 1], p) < 52)) { cells[i] = '~'; high[i] = Math.min(0, high[i]); } });
  }
  const rest = out.things.filter((t) => t.kind === 'prop' && t.draw !== 'river');
  for (const t of rest.filter((x) => x.seen)) {
    if (t.draw === 'bridge') { cells.forEach((ch, i) => { if (Math.abs(mid(i)[0] - t.x) <= 34 * (t.big || 1) && Math.abs(mid(i)[1] - t.y) <= Math.max(SQ, 15 * (t.big || 1))) { cells[i] = '.'; high[i] = 0; } }); continue; }
    // Up a stair or a ladder there is something to stand on.
    if (['stairs', 'ladder'].includes(t.draw) && walled(out.ground)) {
      const way = t.x < out.w / 2 ? 1 : -1;
      cells.forEach((ch, i) => { const [x, y] = mid(i); const dx = (x - t.x) * way; if (ch === '.' && dx > SQ * 0.5 && dx < SQ * 7 && Math.abs(y - t.y) < SQ * 1.6) high[i] = 2; });
    }
    if (['altar', 'throne'].includes(t.draw)) for (const i of around(b, t.x, t.y, SQ * 2.3)) if (cells[i] !== '#') high[i] = Math.max(high[i], 1);
    put(t.draw, t.x, t.y, t.big || 1);
  }
  for (const t of out.things) {
    if (t.kind === 'prop' && t.seen && t.lit) lamps.push(sq(t));
    if (!t.seen && (t.kind === 'trap' || (t.kind === 'prop' && (t.secret || t.draw === 'pit')))) secrets.push({ name: t.name, sq: sq(t), r: Math.max(1, Math.round(t.big || 1)), note: String(t.note || '').slice(0, 200) });
  }
  // The stream of fire runs where the map draws it.
  if (out.ground === 'lava') {
    for (const r of out.rooms) {
      const line = [];
      for (let i = 0; i <= 30; i += 1) { const t = i / 30; const u = 1 - t; const c = [[-0.34, 0.2], [-0.1, -0.04], [0.08, 0.34], [0.36, 0.1]]; line.push([0, 1].map((k) => (k ? r.y : r.x) + (k ? r.h : r.w) * (u ** 3 * c[0][k] + 3 * u * u * t * c[1][k] + 3 * u * t * t * c[2][k] + t ** 3 * c[3][k]))); }
      cells.forEach((ch, i) => { if (ch !== '#' && line.some((p, n) => n && toLine(mid(i), line[n - 1], p) < 18)) { cells[i] = 'l'; high[i] = 0; } });
    }
  }
  if (out.ground === 'snow') for (const i of around(b, (0.3 + R() * 0.4) * w * SQ, (0.25 + R() * 0.5) * h * SQ, SQ * 2.6)) if (cells[i] === '.') { cells[i] = 'i'; high[i] = 0; }

  // A nook between two houses that nobody can get into or out of is filled up.
  const part = new Int16Array(w * h);
  const parts = [[]];
  cells.forEach((_, i) => {
    if (part[i] || KINDS[cells[i]].stop) return;
    const here = [i];
    part[i] = parts.length;
    for (let n = 0; n < here.length; n += 1) {
      const p = here[n];
      for (const q of [p % w ? p - 1 : -1, (p + 1) % w ? p + 1 : -1, p - w, p + w]) if (q >= 0 && q < w * h && !part[q] && !KINDS[cells[q]].stop) { part[q] = parts.length; here.push(q); }
    }
    parts.push(here);
  });
  const most = parts.reduce((a, c) => (c.length > a.length ? c : a));
  for (const some of parts) if (some !== most && some.length < 24) for (const i of some) cells[i] = '#';

  const where = (t) => sq(t);
  const heroes = Object.fromEntries(out.things.filter((t) => t.kind === 'hero').map((t) => [t.id.slice(5), where(t)]));
  const foes = out.things.filter((t) => t.kind === 'foe').map((t) => ({ of: t.id.slice(4).replace(/[~#].*$/, ''), sq: where(t) }));
  const first = out.rooms[0];
  const last = out.rooms.at(-1);
  const board = { w, h, size: SIZES[size] ? size : 'standard', ...(only ? { room: only } : {}), cells: cells.join(''), high: high.map((n) => heightLetter(held(n, LOWEST, HIGHEST))).join(''), air: airOf(out, wind), lamps };
  const kept = { ...out, things: out.things.filter((t) => !['hero', 'foe', 'check', 'sound'].includes(t.kind)).map(({ pic, ...t }) => t) };
  const hid = hidOf(kept, board);
  return { board: { ...board, ...(hid ? { hid } : {}) }, map: kept, secrets,
    starts: { heroes, foes, party: [Math.floor((first.x - first.w * 0.3) / SQ), Math.floor((first.y + first.h * 0.15) / SQ)], back: [Math.floor((last.x + last.w * 0.22) / SQ), Math.floor(last.y / SQ)] } };
}

/** The players go into a room they had not seen: the map, and what of the board is still hidden. */
export function showRoom(map, board, id, seen) {
  const next = { ...map, rooms: map.rooms.map((r) => (r.id === id ? { ...r, seen } : r)) };
  const { hid, ...rest } = board;
  // What the DM painted by hand stays: a room that is shown hides nothing more, and one that is hidden shows nothing more.
  const [before, after] = [hidOf(map, board), hidOf(next, board)].map((x) => x || '0'.repeat(board.cells.length));
  const both = Array.from(hid || '0'.repeat(board.cells.length), (c, i) => (before[i] === after[i] ? c : after[i])).join('');
  const now = both.includes('1') ? both : '';
  return { map: next, board: now ? { ...rest, hid: now } : rest };
}

/** Paint the squares round one: a kind of ground, a step up or down, or hidden and not. */
export function painted(board, [x, y], { kind = null, by = 0, hide = null, wide = 1 }) {
  const cells = [...board.cells];
  const high = [...board.high];
  const hid = [...(board.hid || '0'.repeat(cells.length))];
  const r = Math.floor(wide / 2);
  for (let v = y - r; v <= y + r; v += 1) for (let u = x - r; u <= x + r; u += 1) {
    if (u < 0 || v < 0 || u >= board.w || v >= board.h) continue;
    const i = v * board.w + u;
    if (kind && KINDS[kind] && kind !== ' ') cells[i] = kind;
    if (by) high[i] = heightLetter(held(high[i].charCodeAt(0) - 97 + LOWEST + by, LOWEST, HIGHEST));
    if (hide !== null) hid[i] = hide ? '1' : '0';
  }
  const { hid: _, ...rest } = board;
  return { ...rest, cells: cells.join(''), high: high.join(''), ...(hid.includes('1') ? { hid: hid.join('') } : {}) };
}

/** What the map has that this fight may be laid on: [{ id, name }], the whole place first. */
export const partsOf = (map) => (list(map?.rooms).length > 1 ? [{ id: '', name: 'All of it' }, ...map.rooms.map((r) => ({ id: r.id, name: r.name || `Room ${r.n}` }))] : [{ id: '', name: 'All of it' }]);
