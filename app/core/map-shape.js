/**
 * The shapes of a living map: what the screen that draws it (ui/living-map.js) and the
 * module that makes it (living-map.js) both need. A player's phone loads this and not the maker.
 */

import { seededRng } from './rng.js';

const held = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
export const dice = (seed) => { const r = seededRng(String(seed)); return () => r.float(); };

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
