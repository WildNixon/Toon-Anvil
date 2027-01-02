/**
 * The grid: a fight on the squares of a living map, with heights, cover and ground that
 * bites. Like arena.js, which keeps a fight on one line, it knows of no screen and moves nobody
 * by itself: whoever moves somebody gets new rows back, and the old ones stay as they were.
 *
 * A square is 5 feet, and 40 points of the map (living-map.js has 8 points to the foot).
 *
 * The board, in the fight as arena.board:
 *   w, h     squares across and down
 *   cells    one letter for each square, row after row: KINDS
 *   high     one letter for each square: how high its ground is, in steps of 5 feet
 *   hid      '1' where the players have not been. The server makes those squares empty for them
 *   air      what fills the whole place: ids of AIRS
 *   hill     true when the table gives Advantage for higher ground (the book gives nothing)
 *   lights   false when the party carries no light
 * On a row of the fight:
 *   sq       [x, y], the square at its upper left
 *   up       feet it is off the ground
 *   on       ids of the foes within 5 feet of it, and here that is worked out and not chosen
 *
 * Distances go by the book: a diagonal is 5 feet like any other square, and height counts as far as it is.
 */

import * as arena from './arena.js';

export const SQ = 40;
/** What the DM can choose: squares across and down. */
export const SIZES = { small: [20, 20], standard: [30, 30], large: [40, 40], wide: [40, 30] };
export const SIZE_NAMES = { small: 'Small, 20 \u00d7 20', standard: 'Standard, 30 \u00d7 30', large: 'Large, 40 \u00d7 40', wide: 'Large and wide, 40 \u00d7 30' };

/**
 * The ground of a square. `stop`: nobody walks there. `slow`: every foot costs two. `swim`: so does
 * every foot, but not for who swims. `cover`: what it gives to whoever stands behind it, and `tall` how high it
 * stands, in steps of 5 feet. `bites`: what it does to who is in it.
 */
export const KINDS = {
  '.': { id: 'floor', name: 'Open floor' },
  '#': { id: 'wall', name: 'Wall', stop: true, cover: 99, tall: 4 },
  T: { id: 'thick', name: 'Tree or pillar', stop: true, cover: 5, tall: 3 },
  o: { id: 'low', name: 'Table or crate', slow: true, cover: 2, tall: 0.75 },
  ',': { id: 'rough', name: 'Rough ground', slow: true },
  '~': { id: 'water', name: 'Deep water', swim: true },
  '^': { id: 'steps', name: 'Stairs or ladder', steps: true },
  f: { id: 'fire', name: 'Fire', lit: true, bites: { name: 'the fire', dice: '1d4', type: 'fire', says: 'And it burns on, until an action puts it out.' } },
  l: { id: 'lava', name: 'Lava', lit: true, slow: true, bites: { name: 'the lava', dice: '12d10', type: 'fire', says: 'Again at the start of each turn in it.' } },
  i: { id: 'ice', name: 'Slippery ice', slow: true, bites: { name: 'the slippery ice', save: 'dex', dc: 10, puts: 'Prone' } },
  w: { id: 'web', name: 'Webs', slow: true, bites: { name: 'the webs', save: 'dex', dc: 12, puts: 'Restrained' } },
  s: { id: 'smoke', name: 'Thick smoke', blind: true },
  ' ': { id: 'unseen', name: 'Not seen yet', stop: true, cover: 99, tall: 4 },
};
const KIND_OF = (ch) => KINDS[ch] || KINDS['.'];

/** What fills the whole place. `shots`: weapons that shoot have Disadvantage. `sees`: how it is to see in it. */
export const AIRS = {
  dark: { name: 'Dark', says: 'Who stands outside every light is seen by nobody without Darkvision: Disadvantage on attacks at them.' },
  dim: { name: 'Dim light', says: 'Lightly obscured: Disadvantage on Perception checks that go by sight.' },
  wet: { name: 'Heavy rain or snow', says: 'Lightly obscured: Disadvantage on Perception checks that go by sight. Open flames go out.' },
  fog: { name: 'Thick fog', says: 'Nobody sees farther than 30 feet. Two who cannot see each other roll as ever, and no spell finds a target it has to see.' },
  wind: { name: 'Strong wind', says: 'Disadvantage on ranged attacks with weapons, and on Perception checks that go by hearing.', shots: true },
  ash: { name: 'Ash in the air', says: 'Lightly obscured: Disadvantage on Perception checks that go by sight.' },
};
const FOG_FT = 30;

const ABC = 'abcdefghijklmnopqrstuvwxyz';
const ZERO = 6;
export const LOWEST = -ZERO;
export const HIGHEST = ABC.length - 1 - ZERO;
export const heightLetter = (n) => ABC[Math.min(ABC.length - 1, Math.max(0, Math.round(n) + ZERO))];

const side = (c) => (c?.side === 'enemy' ? 'enemy' : 'ally');
const whole = (n) => Number.isInteger(n) && n >= 0 && n < 200;

/** Can this be played on? What came from elsewhere is asked before it is drawn. */
export const isBoard = (b) => Boolean(b) && whole(b.w) && whole(b.h) && b.w >= 5 && b.h >= 5 && b.w <= 60 && b.h <= 60
  && typeof b.cells === 'string' && b.cells.length === b.w * b.h && typeof b.high === 'string' && b.high.length === b.w * b.h;
export const boardOf = (fight) => (arena.isOn(fight) && isBoard(fight.arena.board) ? fight.arena.board : null);

export const isIn = (b, x, y) => x >= 0 && y >= 0 && x < b.w && y < b.h;
export const kindAt = (b, x, y) => (isIn(b, x, y) ? KIND_OF(b.cells[y * b.w + x]) : KINDS['#']);
/** How high the ground is there, in steps of 5 feet. */
export const levelAt = (b, x, y) => { const i = isIn(b, x, y) ? ABC.indexOf(b.high[y * b.w + x]) : -1; return i < 0 ? 0 : i - ZERO; };
export const isHid = (b, x, y) => b.hid?.[y * b.w + x] === '1';

/** Squares across: Large 2, Huge 3, Gargantuan 4. Everybody smaller has one. */
export const wideOf = (c) => Math.max(1, arena.sizeRank(c?.size) - 1);
export const isPlaced = (c) => Array.isArray(c?.sq) && c.sq.length === 2 && c.sq.every(whole);
const squaresOf = ([x, y], n) => Array.from({ length: n * n }, (_, i) => [x + (i % n), y + Math.floor(i / n)]);
/** The squares somebody stands on. */
export const spaceOf = (c) => squaresOf(c.sq, wideOf(c));
/** The ground under them, in steps, and with what they fly. */
const groundOf = (b, sq, n) => Math.max(...squaresOf(sq, n).map(([x, y]) => levelAt(b, x, y)));
export const heightOf = (b, c) => groundOf(b, c.sq, wideOf(c)) + (Number(c.up) || 0) / 5;
/** The middle of where they stand, in squares. */
export const middleOf = (c) => [c.sq[0] + wideOf(c) / 2, c.sq[1] + wideOf(c) / 2];

const gap = (a, an, b, bn) => Math.max(0, b - (a + an - 1), a - (b + bn - 1));
function apart(b, sa, na, za, sb, nb, zb) {
  return 5 * Math.max(1, gap(sa[0], na, sb[0], nb), gap(sa[1], na, sb[1], nb), Math.ceil(gap(za, na, zb, nb) - 0.01));
}
/** Feet between two of them, the same both ways and never less than 5. */
export const feet = (b, x, y) => apart(b, x.sq, wideOf(x), heightOf(b, x), y.sq, wideOf(y), heightOf(b, y));

/* ---------- what stands between two ---------- */

const EYE = 1;            // five feet up
const TO = [0.25, 0.9];   // the feet and the head of whoever is aimed at

/** The squares a line goes through, with how far along it where it comes in and where it goes out: not the first one nor the last. */
function between([ax, ay], [bx, by]) {
  const n = Math.ceil(Math.hypot(bx - ax, by - ay) * 4);
  const out = new Map();
  for (let i = 1; i < n; i += 1) {
    const t = i / n;
    const [x, y] = [Math.floor(ax + (bx - ax) * t), Math.floor(ay + (by - ay) * t)];
    const was = out.get(`${x},${y}`);
    if (was) was[3] = t; else out.set(`${x},${y}`, [x, y, t, t]);
  }
  return [...out.values()];
}
/** What one line meets: 0, 2, 5 or 99. `skip`: squares that count for nothing. `bodies`: 'x,y' -> how high a head there is. */
function meets(b, from, z0, to, z1, skip, bodies) {
  let most = 0;
  for (const [x, y, t, u] of between(from, to)) {
    if (skip.has(`${x},${y}`)) continue;
    const ground = levelAt(b, x, y);
    const lines = TO.map((h) => z0 + EYE + (z1 + h - z0 - EYE) * (z1 + h < z0 + EYE ? u : t));
    const hides = (top) => (lines[1] < top ? 2 : lines[0] < top ? 1 : 0);
    // The edge of a ledge hides the feet, and a hill hides all of them.
    const hill = hides(ground);
    if (hill) most = Math.max(most, hill === 2 ? 99 : 2);
    const k = kindAt(b, x, y);
    if (k.cover) { const h = hides(ground + k.tall); if (h) most = Math.max(most, h === 2 ? k.cover : 2); }
    if (bodies?.has(`${x},${y}`) && hides(bodies.get(`${x},${y}`))) most = Math.max(most, 2);
    if (most === 99) return 99;
  }
  return most;
}
const CORNERS = [[0, 0], [-0.4, -0.4], [0.4, -0.4], [-0.4, 0.4], [0.4, 0.4]];
/**
 * The cover `to` has from `from`: 0, 2 (half), 5 (three-quarters) or 99 (total: it cannot be aimed
 * at). Whoever aims leans to the best corner of their square. Somebody in the way is half cover,
 * as the book has it, when they are not two sizes smaller. `from` may be { spot: [x, y] }, where a blast bursts.
 */
export function cover(b, rows, from, to) {
  if (!isPlaced(to) || (!from.spot && !isPlaced(from))) return 0;
  const near = (c, m) => spaceOf(c).map(([x, y]) => [x + 0.5, y + 0.5]).sort((p, q) => Math.hypot(p[0] - m[0], p[1] - m[1]) - Math.hypot(q[0] - m[0], q[1] - m[1]))[0];
  const start = from.spot ? [from.spot[0] + 0.5, from.spot[1] + 0.5] : near(from, middleOf(to));
  const end = near(to, start);
  const skip = new Set([...(from.spot ? [from.spot] : spaceOf(from)), ...spaceOf(to)].map(([x, y]) => `${x},${y}`));
  const bodies = new Map();
  for (const c of rows) {
    if (c.id === to.id || c.id === from.id || !isPlaced(c) || arena.isFallen(c) || arena.sizeRank(to.size) - arena.sizeRank(c.size) >= 2) continue;
    for (const [x, y] of spaceOf(c)) bodies.set(`${x},${y}`, heightOf(b, c) + wideOf(c));
  }
  const z0 = from.spot ? levelAt(b, ...from.spot) + (from.up || 0) / 5 : heightOf(b, from);
  const z1 = heightOf(b, to);
  return Math.min(...CORNERS.map(([dx, dy]) => meets(b, [start[0] + dx, start[1] + dy], z0, end, z1, skip, bodies)));
}
/** Does nothing solid stand between them? For a blow and for a step: who stands in the way does not count. */
const open = (b, a, c) => cover(b, [], a, c) < 99;

/* ---------- walking ---------- */

/** Feet that one step costs, from the square `p` to the one beside it, or Infinity. `go`: { climb, swim } speeds they have, `rough` all over, `fly`. */
function stepCost(b, p, q, n, go) {
  if (q[0] < 0 || q[1] < 0 || q[0] + n > b.w || q[1] + n > b.h) return Infinity;
  const under = squaresOf(q, n).map(([x, y]) => kindAt(b, x, y));
  if (go.fly) return under.some((k) => k.cover === 99) ? Infinity : 5;
  if (under.some((k) => k.stop)) return Infinity;
  const [dx, dy] = [q[0] - p[0], q[1] - p[1]];
  // Nobody cuts the corner of a wall.
  if (dx && dy && [[q[0], p[1]], [p[0], q[1]]].some(([x, y]) => squaresOf([x, y], n).some(([u, v]) => kindAt(b, u, v).cover === 99))) return Infinity;
  const slow = go.rough || under.some((k) => k.slow) || (!go.swim && under.some((k) => k.swim));
  let cost = slow ? 10 : 5;
  const rise = groundOf(b, q, n) - groundOf(b, p, n);
  const steps = under.some((k) => k.steps) || squaresOf(p, n).some(([x, y]) => kindAt(b, x, y).steps);
  // Five feet down is a hop. All else is climbed, and each of those feet costs two.
  if (rise && !steps && rise !== -1) cost += Math.abs(rise) * 5 * (go.climb ? 1 : 2);
  return cost;
}

// The desk asks the same of everybody at once, for each attack: what was worked out on this board stands until somebody moves.
const walks = new WeakMap();
/**
 * Everywhere `id` can get to: Map 'x,y' -> { sq, cost, from }, its own square with 0. `most`: no farther than so many feet.
 * Past a friend, and past whoever is down, they walk. Past a foe they do not, unless it is two sizes larger or smaller.
 * `free` is false where somebody stands: there they cannot stay.
 */
export function reach(b, rows, id, go = {}, most = Infinity) {
  const me = rows.find((c) => c.id === id);
  if (!isPlaced(me)) return new Map();
  if (!walks.has(b)) walks.set(b, new Map());
  const known = walks.get(b);
  const like = JSON.stringify([id, go.climb, go.swim, go.fly, go.rough, most, rows.map((c) => (isPlaced(c) ? [c.id, c.sq, c.size, c.side, c.up, arena.isFallen(c)] : 0))]);
  if (known.has(like)) return known.get(like);
  const out = new Map();
  if (known.size > 60) known.clear();
  known.set(like, out);
  const n = wideOf(me);
  const fly = Boolean(go.fly || me.up > 0);
  const others = rows.filter((c) => c.id !== id && isPlaced(c) && !arena.isFallen(c));
  const taken = new Map(others.flatMap((c) => spaceOf(c).map(([x, y]) => [`${x},${y}`, c])));
  const blocks = (c) => side(c) !== side(me) && Math.abs(arena.sizeRank(c.size) - arena.sizeRank(me.size)) < 2;
  const heap = [[0, me.sq, null]];
  const push = (e) => { let i = heap.push(e) - 1; while (i) { const up = (i - 1) >> 1; if (heap[up][0] <= heap[i][0]) break; [heap[up], heap[i]] = [heap[i], heap[up]]; i = up; } };
  const pop = () => {
    const top = heap[0];
    const end = heap.pop();
    if (heap.length) {
      heap[0] = end;
      for (let i = 0; ;) {
        const [l, r] = [2 * i + 1, 2 * i + 2];
        const k = [i, l, r].filter((x) => x < heap.length).sort((x, y) => heap[x][0] - heap[y][0])[0];
        if (k === i) break;
        [heap[k], heap[i]] = [heap[i], heap[k]];
        i = k;
      }
    }
    return top;
  };
  while (heap.length) {
    const [cost, sq, from] = pop();
    const key = `${sq[0]},${sq[1]}`;
    if (out.has(key)) continue;
    const here = squaresOf(sq, n).map(([x, y]) => taken.get(`${x},${y}`)).filter(Boolean);
    if (cost && here.some(blocks)) continue;
    out.set(key, { sq, cost, from, free: !here.length });
    // The straight steps first: of two ways that cost the same, the plainer one is walked.
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]]) {
      const q = [sq[0] + dx, sq[1] + dy];
      if (out.has(`${q[0]},${q[1]}`)) continue;
      const step = stepCost(b, sq, q, n, { ...go, fly });
      if (Number.isFinite(step) && cost + step <= most) push([cost + step, q, key]);
    }
  }
  return out;
}
/** The squares walked to get there, the last one with them and the first one not. */
export function wayTo(far, sq) {
  const out = [];
  for (let at = far.get(`${sq[0]},${sq[1]}`); at?.from; at = far.get(at.from)) out.unshift(at.sq);
  return out;
}

/** Who has whom within 5 feet, written on the rows as `on`. Rows that stay as they were are the same objects. */
export function engage(b, rows) {
  const up = rows.filter((c) => isPlaced(c) && !arena.isFallen(c));
  return rows.map((c) => {
    const on = up.includes(c) ? up.filter((o) => side(o) !== side(c) && feet(b, c, o) <= 5 && open(b, c, o)).map((o) => o.id) : [];
    return on.join() === (Array.isArray(c.on) ? c.on : []).join() ? c : { ...c, on };
  });
}
const moved = (b, rows, id, sq) => engage(b, rows.map((c) => (c.id === id ? { ...c, sq } : c)));

/** The cheapest square to stay on that `fits`, and of those that cost the same the one with the least to walk round. */
function nearest(b, far, me, to, fits) {
  let best = null;
  for (const at of far.values()) {
    if (!(at.free || !at.cost) || (best && at.cost > best.cost) || !fits({ ...me, sq: at.sq })) continue;
    const off = Math.hypot(...[0, 1].map((i) => middleOf({ ...me, sq: at.sq })[i] - middleOf(to)[i]));
    if (!best || at.cost < best.cost || off < best.off) best = { ...at, off };
  }
  return best;
}

/**
 * aimAt() of arena.js, on squares. The same answer, and with it `cover` (0, 2, 5, 99), `sq` where the attack is made
 * from, and `blocked` when there is no way there or a wall between them.
 */
export function aimAt(b, rows, aId, bId, { reach: arm = 0, range = 0, long = 0, ranged = false, beside = false }, left = Infinity, hinders = () => true, go = {}) {
  const a = rows.find((c) => c.id === aId);
  const t = rows.find((c) => c.id === bId);
  if (!isPlaced(a) || !isPlaced(t) || aId === bId || !(arm || range)) return null;
  const said = (way, at, more) => {
    const next = at && at.cost ? moved(b, rows, aId, at.sq) : rows;
    const [me, to] = [aId, bId].map((id) => next.find((c) => c.id === id));
    const ft = feet(b, me, to);
    const hides = way === 'melee' && ft <= 5 ? 0 : cover(b, next, me, to);
    const above = heightOf(b, me) - heightOf(b, to);
    return { way, rows: next, walked: at?.cost || 0, short: Math.max(0, (at?.cost || 0) - left), far: false, held: false, sq: me.sq, ...more, near: ft <= 5, cover: hides, half: hides === 2, above };
  };
  let far = null;
  const all = () => { far ||= reach(b, rows, aId, go); return far; };
  const strikes = (me) => feet(b, me, t) <= arm && open(b, me, t);
  const swings = !ranged && arm ? (strikes(a) ? { sq: a.sq, cost: 0 } : nearest(b, all(), a, t, strikes)) : null;
  // Swung when it can be: a dagger is thrown only at one they cannot walk up to.
  if (swings && (!range || swings.cost <= left)) return said('melee', swings);
  if (!range) return said('melee', null, { short: Math.max(5, feet(b, a, t) - arm), blocked: true });
  const seen = (most) => (me) => feet(b, me, t) <= most && cover(b, [], me, t) < 99;
  const stuck = (a.on || []).length > 0;
  const within = (most) => { if (seen(most)(a)) return { sq: a.sq, cost: 0 }; const at = stuck ? null : nearest(b, all(), a, t, seen(most)); return at; };
  const held = (at) => !at?.cost && (a.on || []).some((id) => { const c = rows.find((x) => x.id === id); return Boolean(c) && !arena.isFallen(c) && side(c) !== side(a) && hinders(c); });
  const near = within(range);
  const shoots = (at, more) => (beside ? { ...said('shot', at, more), held: false, far: false, cover: 0, half: false, near: true } : said('shot', at, { held: held(at), ...more }));
  if (near && near.cost <= left) return shoots(near);
  const off = long ? within(long) : null;
  if (off && off.cost <= left) return shoots(off, { far: true });
  const last = off || near;
  if (last) return shoots(last, { far: Boolean(off) });
  return shoots(null, { short: Math.max(5, feet(b, a, t) - (long || range)), blocked: true });
}

/** Does a friend of `me` stand on the other side of the target, both of them within 5 feet of it? */
export function flanks(b, rows, me, target) {
  if (!isPlaced(me) || !isPlaced(target) || feet(b, me, target) > 5) return false;
  const way = (c) => { const [x, y] = [0, 1].map((i) => middleOf(c)[i] - middleOf(target)[i]); const k = Math.max(Math.abs(x), Math.abs(y)) || 1; return [x / k, y / k]; };
  const mine = way(me);
  return rows.some((c) => c.id !== me.id && c.id !== target.id && isPlaced(c) && side(c) === side(me) && side(c) !== side(target) && !arena.isFallen(c) && feet(b, c, target) <= 5
    && way(c).every((v, i) => Math.abs(v + mine[i]) <= 0.35));
}

/** Who may strike `id` for the way it went: whoever had it within reach and has not any more, on any step of the way. */
export function strikesAt(b, before, after, id, arm = () => 5, go = {}) {
  const was = before.find((c) => c.id === id);
  const now = after.find((c) => c.id === id);
  if (!isPlaced(was) || !isPlaced(now) || was.sq.join() === now.sq.join()) return [];
  const way = [was.sq, ...wayTo(reach(b, before, id, go), now.sq)];
  return before.filter((c) => {
    if (c.id === id || !isPlaced(c) || arena.isFallen(c) || side(c) === side(was)) return false;
    const near = way.map((sq) => feet(b, c, { ...was, sq }) <= arm(c) && open(b, c, { ...was, sq }));
    return near.some((is, i) => is && near[i + 1] === false);
  }).map((c) => c.id);
}

/* ---------- blasts ---------- */

const aimsAhead = (shape, range) => shape === 'cone' || shape === 'line' || (shape === 'cube' && !range);
/**
 * The squares of a blast that `me` makes at the square `spot`: [[x, y]]. A square is in it when its middle is.
 * What starts at somebody goes from the edge of their space towards `spot`. What a wall keeps off is not in it.
 */
export function blastSquares(b, me, { shape, ft, range = null, width = 5 }, spot) {
  const r = ft / 5;
  const out = [];
  const ahead = aimsAhead(shape, range);
  const mine = new Set(spaceOf(me).map(String));
  const c = ahead || !range ? middleOf(me) : [spot[0] + 0.5, spot[1] + 0.5];
  const from = ahead || !range ? { ...me, up: me.up } : { spot, up: 0 };
  const z = ahead || !range ? heightOf(b, me) : levelAt(b, ...spot);
  let [ux, uy] = [spot[0] + 0.5 - c[0], spot[1] + 0.5 - c[1]];
  const len = Math.hypot(ux, uy) || 1;
  [ux, uy] = Math.hypot(ux, uy) ? [ux / len, uy / len] : [1, 0];
  const edge = wideOf(me) / 2;
  for (let y = 0; y < b.h; y += 1) {
    for (let x = 0; x < b.w; x += 1) {
      const [dx, dy] = [x + 0.5 - c[0], y + 0.5 - c[1]];
      let is;
      if (ahead) {
        const along = dx * ux + dy * uy - edge + 0.5;
        const off = Math.abs(dx * uy - dy * ux);
        is = along > 0.3 && along <= r + 0.5 && (shape === 'cone' ? off <= along / 2 + 0.25 : shape === 'line' ? off <= Math.max(0.5, width / 10) : off <= r / 2);
      } else if (shape === 'cube') is = Math.abs(dx) <= r / 2 && Math.abs(dy) <= r / 2;
      // From somebody it is counted from the edge of their space.
      else if (!range) is = Math.max(0, Math.hypot(dx, dy) - edge + 0.5) <= r + 0.3;
      else is = Math.hypot(dx, dy, shape === 'sphere' ? levelAt(b, x, y) - z : 0) <= r + 0.1;
      if (!is || ((ahead || !range) && mine.has(`${x},${y}`))) continue;
      if (kindAt(b, x, y).cover === 99 || cover(b, [], from, { id: '', sq: [x, y] }) === 99) continue;
      out.push([x, y]);
    }
  }
  return out;
}
/** Who is inside one that `me` makes at `spot`: { foes, friends }, ids. */
export function inBlast(b, rows, me, area, spot) {
  const squares = new Set(blastSquares(b, me, area, spot).map(String));
  // What starts at somebody leaves them out of it. What they throw at their own feet does not.
  const hit = rows.filter((c) => isPlaced(c) && !arena.isFallen(c) && (c.id !== me.id || (area.range && !aimsAhead(area.shape, area.range))) && spaceOf(c).some((p) => squares.has(String(p))));
  return { foes: hit.filter((c) => side(c) !== side(me)).map((c) => c.id), friends: hit.filter((c) => side(c) === side(me)).map((c) => c.id) };
}
/** Where it does best for whoever makes it: { spot, foes, friends }, or null. A friend inside weighs as two foes. */
export function bestSpot(b, rows, me, area) {
  const against = rows.filter((c) => isPlaced(c) && !arena.isFallen(c) && side(c) !== side(me));
  const at = against.map((c) => middleOf(c).map(Math.floor));
  // On one of them, or between two of them.
  const spots = area.shape === 'emanation' ? [me.sq] : [...at, ...at.flatMap((p, i) => at.slice(i + 1).map((q) => [Math.floor((p[0] + q[0]) / 2), Math.floor((p[1] + q[1]) / 2)]))].slice(0, 60);
  const ok = spots.filter((p) => !area.range || (feet(b, me, { id: '', sq: p }) <= area.range && cover(b, [], me, { id: '', sq: p }) < 99));
  const worth = (t) => t.foes.length - 2 * t.friends.length;
  return ok.map((spot) => ({ spot, ...inBlast(b, rows, me, area, spot) })).filter((t) => t.foes.length).sort((p, q) => worth(q) - worth(p))[0] || null;
}

/* ---------- what the place does ---------- */

/** The feet of Darkvision in the words of a block or of somebody's traits. Blindsight and the like see in the dark as well. */
export const eyesIn = (text) => Math.max(0, ...[...String(text || '').matchAll(/\b(?:Darkvision|Blindsight|Truesight|Tremorsense)\b[^.;,]{0,60}?(\d{1,3}) (?:ft|feet)/gi)].map((m) => Number(m[1])));

const LIGHT_FT = 40;      // a torch: 20 feet of bright light and 20 of dim
/** Is this square in some light, on a board that is dark? Fire, lamps that the map has (`lamps`: squares) and the heroes' own. */
export function isLit(b, rows, sq) {
  if (!(b.air || []).includes('dark')) return true;
  const near = ([x, y]) => 5 * Math.max(Math.abs(x - sq[0]), Math.abs(y - sq[1])) <= LIGHT_FT;
  if (b.lights !== false && rows.some((c) => c.kind === 'pc' && isPlaced(c) && near(c.sq))) return true;
  if ((b.lamps || []).some((p) => Array.isArray(p) && near(p))) return true;
  for (let i = 0; i < b.cells.length; i += 1) if (KIND_OF(b.cells[i]).lit && near([i % b.w, Math.floor(i / b.w)])) return true;
  return false;
}
/** Can `a` see where `c` stands? `eyes`: the feet of Darkvision that `a` has. */
export function sees(b, rows, a, c, eyes = 0) {
  const ft = feet(b, a, c);
  if (spaceOf(c).some(([x, y]) => kindAt(b, x, y).blind) || (ft > 5 && spaceOf(a).some(([x, y]) => kindAt(b, x, y).blind))) return false;
  if ((b.air || []).includes('fog') && ft > FOG_FT) return false;
  return isLit(b, rows, c.sq) || ft <= eyes;
}
/**
 * What the place does to an attack: { up: [why], down: [why] }. `at` is what aimAt() said of it. `weapon`: it is one,
 * and no spell. `eyes` and `theirs`: the Darkvision of the two, and `theirs` is null where nobody may know it.
 */
export function tilt(b, rows, me, to, at, { weapon = true, eyes = 0, theirs = null } = {}) {
  const from = { ...me, sq: at.sq || me.sq };
  const [i, they] = [sees(b, rows, from, to, eyes), theirs === null ? true : sees(b, rows, to, from, theirs)];
  const air = b.air || [];
  // In fog neither sees the other, and that is as if both did.
  const blind = !i && (theirs !== null || !air.includes('fog') || feet(b, from, to) <= FOG_FT);
  return { up: [b.hill === true && at.above >= 1 && 'higher ground', !they && `${to.name || 'they'} cannot see where it comes from`].filter(Boolean),
    down: [b.hill === true && at.above <= -1 && 'from below', at.way === 'shot' && weapon && air.some((x) => AIRS[x]?.shots) && 'strong wind', blind && `${to.name || 'they'} cannot be seen`].filter(Boolean) };
}

/** What bites on the way from one place to another, and where they end: [{ kind, fell }], each kind once. `fell`: feet of a drop nobody climbed. */
export function bitesOn(b, c, way = [c.sq]) {
  const out = [];
  if (c.up > 0) return out;
  for (const sq of way) for (const [x, y] of squaresOf(sq, wideOf(c))) { const k = kindAt(b, x, y); if (k.bites && !out.includes(k)) out.push(k); }
  return out;
}

/* ---------- putting people down ---------- */

/** A square to stay on, as near to `want` as there is one. */
export function freeNear(b, rows, c, want) {
  const n = wideOf(c);
  const taken = new Set(rows.filter((o) => o.id !== c.id && isPlaced(o) && !arena.isFallen(o)).flatMap((o) => spaceOf(o).map(String)));
  const aim = [0, 1].map((i) => Math.min([b.w, b.h][i] - n, Math.max(0, Math.round(want[i]))));
  let best = null;
  for (let y = 0; y + n <= b.h; y += 1) {
    for (let x = 0; x + n <= b.w; x += 1) {
      const d = Math.hypot(x - aim[0], y - aim[1]);
      if (best && d >= best.d) continue;
      // Nobody is set down in a fire: that is for somebody to do.
      if (squaresOf([x, y], n).some((p) => taken.has(String(p)) || kindAt(b, ...p).stop || (d && kindAt(b, ...p).bites))) continue;
      best = { d, sq: [x, y] };
    }
  }
  return best?.sq || null;
}
/** Give a square to whoever has none: `wants` has the one they would like, by id. */
export function settle(b, rows, wants) {
  let next = rows;
  for (const c of rows) {
    if (isPlaced(c) && isIn(b, c.sq[0] + wideOf(c) - 1, c.sq[1] + wideOf(c) - 1)) continue;
    const sq = freeNear(b, next, c, wants[c.id] || [b.w / 2, b.h / 2]);
    if (sq) next = next.map((o) => (o.id === c.id ? { ...o, sq, walked: 0 } : o));
  }
  return next === rows ? rows : engage(b, next);
}
/** Put by hand: where the hand let go, or beside it when somebody stands there. */
export function stand(b, rows, id, sq) {
  const c = rows.find((x) => x.id === id);
  const to = c && freeNear(b, rows, c, sq);
  return to ? moved(b, rows, id, to) : rows;
}
/** They walk there on their own feet: { rows, walked, way }, or null when there is no way. */
export function walk(b, rows, id, sq, go = {}) {
  const far = reach(b, rows, id, go);
  const at = far.get(`${sq[0]},${sq[1]}`);
  return at && at.free && at.cost ? { rows: moved(b, rows, id, at.sq), walked: at.cost, way: wayTo(far, at.sq) } : null;
}

/* ---------- one set of rules for both ---------- */

const keep = (c) => ({ on: [...(Array.isArray(c.on) ? c.on : [])], walked: c.walked || 0, ...(arena.isPlaced(c) ? { at: c.at } : {}), ...(isPlaced(c) ? { sq: [...c.sq], up: c.up || 0 } : {}) });
/** Where everybody stands, to be put back: on the line, on the squares or on both. */
export const placesOf = (rows) => Object.fromEntries(rows.filter((c) => arena.isPlaced(c) || isPlaced(c)).map((c) => [c.id, keep(c)]));
/** Put them back where `places` has them. Whoever is not in it stays. */
export const putBack = (rows, places) => rows.map((c) => {
  const was = places?.[c.id];
  if (!was || (!arena.isPlaced(was) && !isPlaced(was))) return c;
  return { ...c, ...was, on: (was.on || []).filter((x) => rows.some((r) => r.id === x)), walked: Number(was.walked) || 0 };
});

const LINE = {
  grid: false, isPlaced: arena.isPlaced, feet: arena.feet, flanks: arena.flanks, strikesAt: arena.strikesAt, inBlast: arena.inBlast, bestSpot: arena.bestSpot,
  aimAt: (...a) => { const it = arena.aimAt(...a); return it && { ...it, cover: it.half ? 2 : 0 }; },
  cover: (rows, from, to) => (arena.halfCover(rows, from.spot === undefined ? from : { at: from.spot }, to) ? 2 : 0),
  spotOf: (c) => c.at, farOff: (me, c) => Math.abs(c.at - me.at), tilt: () => ({ up: [], down: [] }),
};
const made = new WeakMap();
/** The rules a fight is played by: the line of arena.js, or the squares of its board. The same names and answers on both. */
export function rulesOf(fight) {
  const b = boardOf(fight);
  if (!b) return LINE;
  if (!made.has(b)) {
    const on = (fn) => (...a) => fn(b, ...a);
    made.set(b, { grid: true, board: b, isPlaced, feet: on(feet), flanks: on(flanks), strikesAt: on(strikesAt), inBlast: on(inBlast), bestSpot: on(bestSpot), aimAt: on(aimAt), cover: on(cover),
      spotOf: (c) => middleOf(c).map(Math.floor), farOff: on(feet), tilt: on(tilt) });
  }
  return made.get(b);
}
