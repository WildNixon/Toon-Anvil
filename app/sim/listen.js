/**
 * An ear for the gym: what a rendered sound is like, in a few numbers a person
 * would also notice. Pure: samples in, numbers out.
 */

const EDGES = [200, 500, 1000, 2000, 4000];
const dB = (power) => 10 * Math.log10(power + 1e-12);
const power = (x, from = 0, till = x.length) => {
  let sum = 0;
  for (let i = from; i < till; i += 1) sum += x[i] * x[i];
  return sum / (till - from);
};
const at = (sorted, share) => sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * share))];

/** What lies below or above a pitch, at 24 dB an octave: less lets bass count as treble. */
function cut(x, side, hz, rate) {
  let out = x;
  for (const Q of [0.541, 1.307]) {
    const w = (2 * Math.PI * hz) / rate;
    const alpha = Math.sin(w) / (2 * Q);
    const c = Math.cos(w);
    const a0 = 1 + alpha;
    const edge = side === 'below' ? 1 - c : 1 + c;
    const [b0, b1, a1, a2] = [edge / 2 / a0, (side === 'below' ? edge : -edge) / a0, (-2 * c) / a0, (1 - alpha) / a0];
    const y = new Float32Array(out.length);
    let [x1, x2, y1, y2] = [0, 0, 0, 0];
    for (let i = 0; i < out.length; i += 1) {
      const v = b0 * out[i] + b1 * x1 + b0 * x2 - a1 * y1 - a2 * y2;
      x2 = x1; x1 = out[i]; y2 = y1; y1 = v; y[i] = v;
    }
    out = y;
  }
  return out;
}

/**
 * bands   what share of it lies in each of five bands above 200 Hz, in dB
 * loud    how loud it is to the ear: the bands weighted as the ear does (A)
 * swing   dB between its quiet and its loud 50 ms
 * swell   the same for whole seconds: gusts and waves, and not a crackle
 * beat    dB it moves from one tenth of a second to the next: speech, not wind
 * events  sudden starts in a second: drops, crackles, syllables
 * note    how much of a pitch is in it: 0 is hiss, 1 is a whistle
 * again   how much of it comes back after 1 to 8 s: 1 is a loop, 0 is chance
 */
export function listen(x, rate) {
  const band = (lo, hi) => {
    const some = lo ? cut(x, 'above', lo, rate) : x;
    return hi ? cut(some, 'below', hi, rate) : some;
  };
  const parts = [0, ...EDGES].map((lo, i) => band(lo, EDGES[i]));
  const each = parts.map((p) => power(p));
  const total = each.slice(1).reduce((n, v) => n + v, 0);
  const loud = dB(each.reduce((n, v, i) => n + v * 10 ** ([-19, -6, -1.5, 0.5, 1.2, 0.5][i] / 10), 0));

  // The ear hardly hears the lowest: what moves is judged without it.
  const heard = band(200);
  const frames = (signal, seconds) => {
    const step = Math.floor(rate * seconds);
    return Array.from({ length: Math.floor(signal.length / step) }, (_, i) => dB(power(signal, i * step, (i + 1) * step)));
  };
  const spread = (list) => { const s = [...list].sort((a, b) => a - b); return at(s, 0.97) - at(s, 0.1); };
  const beats = frames(heard, 0.1).map((v, i, all) => (i ? Math.abs(v - all[i - 1]) : 0));
  const quick = frames(band(1000), 0.008);
  let events = 0;
  let last = -99;
  for (let i = 12; i < quick.length; i += 1) {
    const before = at(quick.slice(i - 12, i).sort((a, b) => a - b), 0.5);
    if (quick[i] > before + 8 && i - last > 5) { events += 1; last = i; }
  }

  // A note is a wave that comes back within a few of its own lengths. Hiss does not.
  const middle = band(500, 2000);
  const wave = Float32Array.from({ length: Math.floor(x.length / 3) }, (_, i) => middle[i * 3]);
  const ms = rate / 3000;
  const notes = [];
  for (let i = 0; i + 80 * ms < wave.length; i += Math.floor(400 * ms)) {
    let best = 0;
    for (let lag = Math.floor(6 * ms); lag < 16 * ms; lag += 1) {
      let sum = 0; let a = 1e-12; let b = 0;
      for (let n = i; n < i + 60 * ms; n += 1) { sum += wave[n] * wave[n + lag]; a += wave[n] ** 2; b += wave[n + lag] ** 2; }
      best = Math.max(best, sum / Math.sqrt(a * (b || 1)));
    }
    notes.push(best);
  }

  // A loop is the same samples again. Thinned out: a loop is one at any rate.
  const low = band(100, 700);
  const thin = Float32Array.from({ length: Math.floor(low.length / 12) }, (_, i) => low[i * 12]);
  const slow = rate / 12;
  let again = 0;
  for (let lag = Math.floor(slow); lag < Math.min(slow * 8, thin.length / 2); lag += 1) {
    let sum = 0; let a = 0; let b = 0;
    for (let i = 0; i + lag < thin.length; i += 3) { sum += thin[i] * thin[i + lag]; a += thin[i] ** 2; b += thin[i + lag] ** 2; }
    again = Math.max(again, sum / (Math.sqrt(a * b) || 1));
  }
  return { bands: each.slice(1).map((v) => dB(v / total)), loud, swing: spread(frames(heard, 0.05)),
    swell: spread(frames(heard, 1)), beat: beats.reduce((n, v) => n + v, 0) / beats.length, events: events / (x.length / rate),
    note: notes.reduce((n, v) => n + v, 0) / notes.length, again };
}

/**
 * How far apart two sounds are, where 1 is what an ear begins to notice: their
 * colour, swing, swell, beat, events and pitch together, none counted beyond 3.
 */
export function apart(a, b) {
  const floor = (v) => Math.max(v, -20);
  const colour = Math.sqrt(a.bands.reduce((n, v, i) => n + (floor(v) - floor(b.bands[i])) ** 2, 0) / a.bands.length);
  const often = Math.abs(Math.log2((a.events + 0.2) / (b.events + 0.2)));
  return [colour / 5, Math.abs(a.swing - b.swing) / 5, Math.abs(a.swell - b.swell) / 5,
    Math.abs(a.beat - b.beat), often, Math.abs(a.note - b.note) / 0.1]
    .reduce((n, v) => n + Math.min(v, 3), 0);
}
