/**
 * The shapes of a living map: what the screen that draws it (ui/living-map.js) and the
 * module that makes it (living-map.js) both need. A player's phone loads this and not the maker.
 */

import { seededRng } from './rng.js';

const held = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
export const dice = (seed) => { const r = seededRng(String(seed)); return () => r.float(); };

/** So many points on a map are a foot. So a square of 5 feet is 40 across, as in a fight (grid.js, SQ). */
export const FOOT = 8;
/** A Medium piece is drawn 54 points across. Where the size of a room is true it is made small enough for its square. */
export const TRUE_PIECE = 0.72;

/** The outline of a room that the DM drew or that follows the book's map: points from its middle, in parts of its size. */
const drawn = (r) => r.poly.map(([x, y]) => [Math.round(r.x + x * r.w), Math.round(r.y + y * r.h)]);
/** The wall of a room. One whose size is known is just that large: straight walls, or a true round. */
export const wallOf = (r) => (r.poly ? drawn(r) : r.shape ? exactly(r) : blob({ seed: r.seed, x: r.x, y: r.y, w: r.w, h: r.h, square: r.square, n: r.square ? 40 : 56 }));
function exactly({ shape, x, y, w, h }) {
  if (shape === 'round') return Array.from({ length: 56 }, (_, i) => { const a = (i / 56) * Math.PI * 2; return [Math.round(x + Math.cos(a) * w / 2), Math.round(y + Math.sin(a) * h / 2)]; });
  const [l, t] = [x - w / 2, y - h / 2];
  const side = (ax, ay, bx, by) => Array.from({ length: 10 }, (_, i) => [Math.round(ax + (bx - ax) * i / 10), Math.round(ay + (by - ay) * i / 10)]);
  return [...side(l, t, l + w, t), ...side(l + w, t, l + w, t + h), ...side(l + w, t + h, l, t + h), ...side(l, t + h, l, t)];
}

/** A coast, or the wall of a cave: points around a middle. The same seed gives the same one. `square`: a room, more than a blot. */
export function blob({ seed, x, y, w, h = w, square = false, n = 48 }) {
  const R = dice(`blob:${seed}`);
  const waves = Array.from({ length: square ? 4 : 9 }, (_, i) => [i + 2, ((R() * 0.5 + 0.25) / (i + 2)) * (square ? 0.12 : 0.55), R() * Math.PI * 2]);
  return Array.from({ length: n }, (_, i) => {
    const a = (i / n) * Math.PI * 2;
    let m = 1 + (R() - 0.5) * (square ? 0.02 : 0.06);
    for (const [k, much, at] of waves) m += much * Math.sin(k * a + at);
    m = held(m, 0.62, 1.3);
    let [cx, cy] = [Math.cos(a), Math.sin(a)];
    if (square) { const q = Math.max(Math.abs(cx), Math.abs(cy)) ** 0.82; cx /= q; cy /= q; }
    return [Math.round(x + cx * m * w / 2), Math.round(y + cy * m * h / 2)];
  });
}
export function inside([x, y], points) {
  let is = false;
  for (let i = 0, j = points.length - 1; i < points.length; j = i, i += 1) {
    const [[ax, ay], [bx, by]] = [points[i], points[j]];
    if ((ay > y) !== (by > y) && x < ((bx - ax) * (y - ay)) / (by - ay) + ax) is = !is;
  }
  return is;
}
