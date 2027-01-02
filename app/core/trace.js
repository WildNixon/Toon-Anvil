/**
 * The outline of a room on a picture of a map: from the spots that were pressed, the floor is followed to the wall.
 * The picture stays on the DM's computer, and nothing of it is kept but these few points. Pure, and the same press
 * gives the same outline.
 *
 *   traced({ w, h, grey }, spots)    Map(n -> points in parts of the picture, [[0..1, 0..1]])
 *
 * Where no room is found it stays a plain shape, and the DM sets its corners.
 */

const held = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

/** Each pixel as the middle of those around it, so that the lines of a grid and the grain of the paper are no walls. */
function smooth({ w, h, grey }, r) {
  const sum = new Float64Array((w + 1) * (h + 1));
  for (let y = 0; y < h; y += 1) { let row = 0; for (let x = 0; x < w; x += 1) { row += grey[y * w + x]; sum[(y + 1) * (w + 1) + x + 1] = sum[y * (w + 1) + x + 1] + row; } }
  const out = new Float32Array(w * h);
  for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) {
    const [a, b, c, d] = [Math.max(0, x - r), Math.max(0, y - r), Math.min(w, x + r + 1), Math.min(h, y + r + 1)];
    out[y * w + x] = (sum[d * (w + 1) + c] - sum[b * (w + 1) + c] - sum[d * (w + 1) + a] + sum[b * (w + 1) + a]) / ((c - a) * (d - b));
  }
  return out;
}

/** All that hangs together with a spot where `is` holds. Null when it is more than `most`. */
function flood(w, h, from, is, most) {
  const on = new Uint8Array(w * h);
  const next = [];
  for (const i of from) if (is(i) && !on[i]) { on[i] = 1; next.push(i); }
  let n = next.length;
  while (next.length) {
    const i = next.pop();
    const x = i % w;
    for (const j of [x ? i - 1 : -1, x < w - 1 ? i + 1 : -1, i - w, i + w]) if (j >= 0 && j < w * h && !on[j] && is(j)) { on[j] = 1; n += 1; if (n > most) return null; next.push(j); }
  }
  return n ? { on, n } : null;
}

/** How far each pixel of a patch is from its edge, in steps, up to `most`. */
function deep(w, h, on, most) {
  const d = new Uint8Array(w * h);
  for (let i = 0; i < w * h; i += 1) d[i] = on[i] ? most : 0;
  const near = (i, j, c) => { if (d[j] + c < d[i]) d[i] = d[j] + c; };
  for (let y = 0; y < h; y += 1) for (let x = 0; x < w; x += 1) { const i = y * w + x; if (d[i]) { if (!x || !y || x === w - 1 || y === h - 1) d[i] = 1; else { near(i, i - 1, 1); near(i, i - w, 1); } } }
  for (let y = h - 2; y > 0; y -= 1) for (let x = w - 2; x > 0; x -= 1) { const i = y * w + x; if (d[i]) { near(i, i + 1, 1); near(i, i + w, 1); } }
  return d;
}

/** The edge of a patch, all the way round its outside. */
function around(w, h, on) {
  const is = (x, y) => x >= 0 && y >= 0 && x < w && y < h && on[y * w + x] === 1;
  let start = on.indexOf(1);
  if (start < 0) return [];
  const first = [start % w, Math.floor(start / w)];
  const turns = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]];
  const out = [first];
  let at = first;
  let from = 4;
  for (let n = 0; n < 4 * (w + h) * 4; n += 1) {
    let to = null;
    for (let k = 1; k <= 8; k += 1) { const t = (from + k) % 8; const p = [at[0] + turns[t][0], at[1] + turns[t][1]]; if (is(...p)) { to = p; from = (t + 4) % 8; break; } }
    if (!to) break;
    if (to[0] === first[0] && to[1] === first[1]) break;
    out.push(to);
    at = to;
  }
  return out;
}

/** Fewer points that say the same: what is nearer to the line than `off` goes. */
export function simpler(pts, off) {
  if (pts.length < 4) return pts;
  const keep = new Set([0, pts.length - 1]);
  const todo = [[0, pts.length - 1]];
  while (todo.length) {
    const [a, b] = todo.pop();
    const [[ax, ay], [bx, by]] = [pts[a], pts[b]];
    const long = Math.hypot(bx - ax, by - ay);
    let best = [0, 0];
    for (let i = a + 1; i < b; i += 1) {
      const [x, y] = pts[i];
      const d = long ? Math.abs((by - ay) * x - (bx - ax) * y + bx * ay - by * ax) / long : Math.hypot(x - ax, y - ay);
      if (d > best[0]) best = [d, i];
    }
    if (best[0] > off) { keep.add(best[1]); todo.push([a, best[1]], [best[1], b]); }
  }
  return [...keep].sort((a, b) => a - b).map((i) => pts[i]);
}

/**
 * All the rooms at once: `spots` is [{ n, at: [x, y] }]. Each grows from its spot over the floor, all of them equally
 * fast, so that one ends where the next one begins even where no wall is between them, as in a cave.
 * Gives Map(n -> points). Those that are not in it were not found.
 */
export function traced(pic, spots) {
  const { w, h } = pic;
  const unit = Math.max(1, Math.round(Math.min(w, h) / 500));
  const soft = smooth(pic, unit);
  const fine = smooth(pic, 0);
  const wide = 6 * unit;
  const rooms = spots.map(({ n, at }) => {
    const [x0, y0] = [Math.round(at[0] * (w - 1)), Math.round(at[1] * (h - 1))];
    // The floor beside the spot, and not the number that is printed on it: the lighter half of what is there.
    const near = [];
    for (let y = Math.max(0, y0 - wide); y <= Math.min(h - 1, y0 + wide); y += 1) for (let x = Math.max(0, x0 - wide); x <= Math.min(w - 1, x0 + wide); x += 1) near.push([soft[y * w + x], y * w + x]);
    near.sort((a, b) => a[0] - b[0]);
    const floor = near[Math.floor(near.length * 0.6)][0];
    const other = Math.min(w * 0.3, ...spots.filter((s) => s.n !== n).map((s) => Math.hypot((s.at[0] - at[0]) * w, (s.at[1] - at[1]) * h)));
    return { n, floor, near, seeds: near.filter(([v]) => Math.abs(v - floor) < 24).map(([, i]) => i), far: Math.max(other * 1.15, w * 0.045) };
  });
  const least = (8 * unit) ** 2;
  const whose = new Int16Array(w * h).fill(-1);
  const count = rooms.map(() => 0);
  let front = [];
  rooms.forEach((r, k) => r.seeds.forEach((i) => { if (whose[i] < 0) { whose[i] = k; count[k] += 1; front.push(i); } }));
  // A wall is a dark line, or where the floor is another than it was at the spot.
  const is = (k, i) => soft[i] > rooms[k].floor - 34 && soft[i] < rooms[k].floor + 62 && fine[i] > rooms[k].floor - 62;
  for (let step = wide; front.length; step += 1) {
    const next = [];
    for (const i of front) {
      const k = whose[i];
      if (step > rooms[k].far) continue;
      const x = i % w;
      const [l, r] = [x > 0, x < w - 1];
      // Every other step goes to the corners too, so that it grows round and not as a diamond.
      for (const j of step % 2 ? [l ? i - 1 : -1, r ? i + 1 : -1, i - w, i + w] : [l ? i - 1 : -1, r ? i + 1 : -1, i - w, i + w, l ? i - w - 1 : -1, r ? i - w + 1 : -1, l ? i + w - 1 : -1, r ? i + w + 1 : -1]) if (j >= 0 && j < w * h && whose[j] < 0 && is(k, j)) { whose[j] = k; count[k] += 1; next.push(j); }
    }
    front = next;
  }
  const out = new Map();
  const pad = 10 * unit;
  const box = rooms.map(() => [w, h, 0, 0]);
  for (let i = 0; i < w * h; i += 1) if (whose[i] >= 0) { const b = box[whose[i]]; const [x, y] = [i % w, Math.floor(i / w)]; if (x < b[0]) b[0] = x; if (y < b[1]) b[1] = y; if (x > b[2]) b[2] = x; if (y > b[3]) b[3] = y; }
  rooms.forEach((r, k) => { if (count[k] >= least) shapeOf(r, k); });
  /** One of them, in a piece of the picture that is just large enough for it. */
  function shapeOf(r, k) {
    const [W, H] = [w, h];
    const [left, top] = [box[k][0] - pad, box[k][1] - pad];
    return shapeIn(r, k, box[k][2] - left + pad + 1, box[k][3] - top + pad + 1, left, top, W, H);
  }
  function shapeIn(r, k, w, h, left, top, W, H) {
    const on = new Uint8Array(w * h);
    for (let y = Math.max(0, -top); y < h && y + top < H; y += 1) for (let x = Math.max(0, -left); x < w && x + left < W; x += 1) if (whose[(y + top) * W + x + left] === k) on[y * w + x] = 1;
    const seeds = r.seeds.map((i) => (Math.floor(i / W) - top) * w + (i % W) - left).filter((i) => i >= 0 && i < w * h);
    // Lines of a grid and what stands in the room are no walls: what they cut is put together again, and holes are filled.
    const not = (a) => a.map((v) => (v ? 0 : 1));
    const grown = deep(w, h, not(on), 3 * unit + 1);
    const shut = deep(w, h, Uint8Array.from(grown, (d) => (d <= 2 * unit ? 1 : 0)), 3 * unit + 1);
    const rim = Array.from({ length: w }, (_, i) => i).concat(Array.from({ length: h }, (_, i) => i * w), Array.from({ length: h }, (_, i) => i * w + w - 1), Array.from({ length: w }, (_, i) => (h - 1) * w + i));
    const beyond = flood(w, h, rim, (i) => shut[i] <= 2 * unit, Infinity);
    const all = Uint8Array.from(on, (_, i) => (beyond?.on[i] ? 0 : 1));
    // A way out that is no wider than a door is not the room: what stays when the edge is taken off, and then given back.
    for (const off of [6, 4, 2].map((v) => v * unit)) {
      const d = deep(w, h, all, off + 1);
      const core = flood(w, h, seeds.filter((i) => d[i] > off), (i) => d[i] > off, Infinity);
      if (!core || core.n < least / 4) continue;
      const back = Uint8Array.from(core.on);
      let edge = [];
      for (let i = 0; i < w * h; i += 1) if (back[i]) edge.push(i);
      const size = edge.length;
      for (let g = 0; g <= off; g += 1) { const more = []; for (const i of edge) for (const j of g % 3 ? [i - 1, i + 1, i - w, i + w, i - w - 1, i - w + 1, i + w - 1, i + w + 1] : [i - 1, i + 1, i - w, i + w]) if (j >= 0 && j < w * h && all[j] && !back[j]) { back[j] = 1; more.push(j); } edge = more; }
      if (size < least / 4) continue;
      const line = around(w, h, back);
      let pts = line;
      for (let much = 1.5 * unit; much < w; much *= 1.35) { pts = simpler([...line, line[0]], much).slice(0, -1); if (pts.length <= 32) break; }
      if (pts.length > 3) out.set(r.n, pts.map(([x, y]) => [held((x + left) / (W - 1), 0, 1), held((y + top) / (H - 1), 0, 1)].map((v) => Math.round(v * 10000) / 10000)));
      break;
    }
  }
  return out;
}

/** A plain room around a spot, for the DM to set the corners of. `size`: in parts of the picture's width. */
export const plainRoom = (x, y, tall, size = 0.06) => [[-1, -0.75], [1, -0.75], [1, 0.75], [-1, 0.75]].map(([a, b]) => [held(x + a * size / 2, 0, 1), held(y + (b * size) / 2 / tall, 0, 1)].map((v) => Math.round(v * 10000) / 10000));
