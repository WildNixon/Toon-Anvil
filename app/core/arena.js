/**
 * The stage: where everybody in a fight stands, with no board.
 *
 * One line, counted in the book's own feet. Four places are drawn along it
 * (their back, their front, your front, your back), and a place is only a way to
 * read it at a glance: the feet decide. Nothing here knows of a screen.
 *
 * On a row of a fight:
 *   at       feet along the line. 0 is the party's back line.
 *   on       ids of those they trade blows with, kept on both rows
 *   walked   feet used this turn
 * On the fight:
 *   arena    { on, gap }: the switch, and the feet between the front lines at the start
 *
 * What it does not measure is side to side. Friends are 5 feet apart, and a foe
 * nobody trades blows with is never nearer than 10.
 *
 * Every function that moves somebody answers new rows and leaves the old ones as
 * they were, so that whoever called can put them back.
 */

/** From a front line to the back line behind it. */
export const LINE = 30;
/** Between the two front lines, when nobody chose. */
export const GAP = 30;
export const GAPS = [15, 30, 60, 90, 120];
export const PLACES = ['their-back', 'their-front', 'your-front', 'your-back'];
export const PLACE_NAMES = { 'their-back': 'Their back', 'their-front': 'Their front', 'your-front': 'Your front', 'your-back': 'Your back' };

const side = (c) => (c?.side === 'enemy' ? 'enemy' : 'ally');
const onOf = (c) => (Array.isArray(c?.on) ? c.on : []);
const whole = (n, most = 100000) => Number.isFinite(n) && n >= -most && n <= most;

/** Has this row a place? One that joined before the switch was turned has none. */
export const isPlaced = (c) => whole(c?.at);
export const isOn = (fight) => fight?.arena?.on === true;
export const gapOf = (fight) => (GAPS.includes(fight?.arena?.gap) ? fight.arena.gap : GAP);

/** Where the four lines start: { 'your-back': 0, 'your-front': 30, 'their-front': 60, 'their-back': 90 } at 30 feet. */
export const linesAt = (gap = GAP) => ({ 'your-back': 0, 'your-front': LINE, 'their-front': LINE + gap, 'their-back': 2 * LINE + gap });

/** The line a row starts on: its side, and front or back. */
export const lineOf = (c, home) => `${side(c) === 'enemy' ? 'their' : 'your'}-${home === 'back' ? 'back' : 'front'}`;

/** Feet between two of them. The same both ways. */
export function feet(a, b) {
  const apart = Math.abs(a.at - b.at);
  return Math.max(side(a) === side(b) || onOf(a).includes(b.id) ? 5 : 10, apart);
}

/** The word for a distance. For reading only. */
export const farWord = (ft) => (ft <= 10 ? 'close' : ft <= 30 ? 'near' : ft <= 60 ? 'far' : 'very far');

/** The place a row is drawn in: the one whose line is nearest. Halfway, it is their own side's. */
export function placeOf(c, gap = GAP) {
  const lines = linesAt(gap);
  const mine = side(c) === 'enemy' ? 'their' : 'your';
  let best = null;
  for (const p of PLACES) {
    const d = Math.abs(c.at - lines[p]);
    if (!best || d < best.d || (d === best.d && p.startsWith(mine) && !best.p.startsWith(mine))) best = { p, d };
  }
  return best.p;
}

/** Nobody trades blows with `id` any more, and they with nobody. */
export const leave = (rows, id) => rows.map((c) => (
  c.id === id ? { ...c, on: [] } : onOf(c).includes(id) ? { ...c, on: onOf(c).filter((x) => x !== id) } : c));

/** Feet to walk before a reach of `reach` gets there. */
export const toWalk = (a, b, reach = 5) => Math.max(0, feet(a, b) - reach);

/** `aId` walks `ft` feet towards `bId`, and stops 5 feet from them. */
export function walk(rows, aId, bId, ft) {
  const a = rows.find((c) => c.id === aId);
  const b = rows.find((c) => c.id === bId);
  const go = Math.min(ft, Math.max(0, Math.abs(a.at - b.at) - 5));
  return go ? rows.map((c) => (c.id === aId ? { ...c, at: a.at + Math.sign(b.at - a.at) * go } : c)) : rows;
}

/**
 * A strike in melee, with `left` feet to walk this turn: { ok, walked, rows }, or
 * { ok: false, short, rows } when they cannot get there. Whoever strikes from a
 * longer reach walks only as far as the reach needs, and is not close after it.
 */
export function melee(rows, aId, bId, left, reach = 5) {
  const a = rows.find((c) => c.id === aId);
  const b = rows.find((c) => c.id === bId);
  if (onOf(a).includes(bId)) return { ok: true, walked: 0, rows };
  const close = toWalk(a, b, 5);
  const need = toWalk(a, b, reach);
  if (need > left) return { ok: false, short: need - left, rows };
  if (reach > 5 || close > left) {
    return { ok: true, walked: need, rows: walk(need && onOf(a).length ? leave(rows, aId) : rows, aId, bId, need) };
  }
  const away = Math.abs(a.at - b.at) > 10;
  const moved = walk(away ? leave(rows, aId) : rows, aId, bId, close);
  return { ok: true, walked: close, rows: moved.map((c) => (
    c.id === aId ? { ...c, on: [...onOf(c), bId] } : c.id === bId ? { ...c, on: [...onOf(c), aId] } : c)) };
}

/**
 * A shot or a spell at somebody: { how: 'yes', walked }, { how: 'disadvantage',
 * walked } at the long range, or { how: 'no', short }. With a foe on them they
 * stay where they are.
 */
export function shot(a, b, left, range, long = 0) {
  const d = feet(a, b);
  const step = Math.max(0, d - range);
  const free = onOf(a).length ? 0 : left;
  if (step <= free) return { how: 'yes', walked: step };
  if (long && d - free <= long) return { how: 'disadvantage', walked: d <= long ? 0 : d - long };
  return { how: 'no', short: d - free - (long || range) };
}

/** The feet of a turn: a Dash adds the speed again, standing up costs half of it, and on rough ground every foot costs two. */
export const speedNow = (speed, { rough = false, stand = false, dash = 0 } = {}) => Math.max(0,
  Math.floor((speed * (1 + dash) - (stand ? Math.floor(speed / 2) : 0)) / (rough ? 2 : 1)));

/** How many places a blast covers along the line. */
export const blastRoom = (shape, ft) => Math.max(1, Math.ceil(ft / (shape === 'cone' ? 10 : shape === 'line' ? 30 : 5)));

/* ---------- at the start, and by hand ---------- */

/**
 * Give a place to whoever has none: `homes` says front or back by id, and the
 * rest stand in front. A side with nobody in front has its back line there.
 */
export function layOut(rows, { gap = GAP, homes = {} } = {}) {
  const lines = linesAt(gap);
  const fresh = rows.filter((c) => !isPlaced(c));
  if (!fresh.length) return rows;
  const home = (c) => (homes[c.id] === 'back' ? 'back' : 'front');
  const empty = (s) => !rows.some((c) => side(c) === s && (isPlaced(c) ? !placeOf(c, gap).endsWith('back') : home(c) === 'front'));
  const lone = { ally: empty('ally'), enemy: empty('enemy') };
  return rows.map((c) => (isPlaced(c) ? c : { ...c, at: lines[lineOf(c, lone[side(c)] ? 'front' : home(c))], on: [], walked: 0 }));
}

/** Put by hand on a line: they stop trading blows with whoever they were on. */
export function stand(rows, id, place, gap = GAP) {
  const at = linesAt(gap)[place];
  if (!whole(at) || !rows.some((c) => c.id === id)) return rows;
  return leave(rows, id).map((c) => (c.id === id ? { ...c, at } : c));
}

/** Whoever is down or gone is on nobody, and nobody on them. Rows that needed nothing are the same objects. */
export function tidy(rows) {
  const out = new Set(rows.filter((c) => Number(c.hp) <= 0).map((c) => c.id));
  const here = new Set(rows.map((c) => c.id));
  return rows.map((c) => {
    if (!Array.isArray(c.on) || !c.on.length) return c;
    const on = out.has(c.id) ? [] : c.on.filter((x) => here.has(x) && !out.has(x));
    return on.length === c.on.length ? c : { ...c, on };
  });
}

/** Where everybody stands, to be put back: { id: { at, on, walked } }. */
export const placesOf = (rows) => Object.fromEntries(rows.filter(isPlaced).map((c) => [c.id, { at: c.at, on: [...onOf(c)], walked: c.walked || 0 }]));

/** Put them back where `places` has them. Whoever is not in it stays. */
export const putBack = (rows, places) => rows.map((c) => (places?.[c.id] && whole(places[c.id].at)
  ? { ...c, at: places[c.id].at, on: onOf(places[c.id]).filter((x) => rows.some((r) => r.id === x)), walked: Number(places[c.id].walked) || 0 } : c));

/* ---------- reading the numbers ---------- */

/** "40 ft., Fly 80 ft. (hover), Swim 40 ft." as { walk, fly, swim, climb, burrow }. A number that cannot be read is not there. */
export function speedsOf(text) {
  const out = {};
  for (const part of String(text || '').split(/[,;]/)) {
    const m = /^\s*(?:(walk|fly|swim|climb|burrow)\s+)?(\d{1,4})\s*(?:ft|feet)/i.exec(part);
    if (m) out[(m[1] || 'walk').toLowerCase()] = Number(m[2]);
  }
  return out;
}

/** The speed that counts where the fight is: on land the walk, in water the swim, in the air the fly speed. Null: unknown. */
export function speedIn(speeds, where = 'land') {
  if (!speeds || typeof speeds !== 'object') return null;
  const own = where === 'water' ? speeds.swim : where === 'air' ? speeds.fly : speeds.walk;
  if (Number.isFinite(own) && (own > 0 || where !== 'land')) return own;
  // One that cannot walk gets about as it can: a shark on land is the DM's to say.
  const other = Math.max(...['walk', 'fly', 'swim', 'climb', 'burrow'].map((k) => (Number.isFinite(speeds[k]) ? speeds[k] : -1)));
  return other >= 0 ? other : null;
}

/** What an attack of a stat block reaches: { reach } and/or { range, long }, from its own words. */
export function reachOf(text) {
  const t = String(text || '');
  const reach = /\breach\s+(\d{1,3})\s*(?:ft|feet)/i.exec(t);
  const range = /\brange\s+(\d{1,4})(?:\s*\/\s*(\d{1,4}))?\s*(?:ft|feet)/i.exec(t);
  return { ...(reach ? { reach: Number(reach[1]) } : {}), ...(range ? { range: Number(range[1]), long: Number(range[2]) || 0 } : {}) };
}

/** What a hero's weapon reaches, from its properties: "Thrown (Range 20/60)", "Reach". */
export function weaponReach(atk) {
  const props = String(atk?.properties || '');
  const range = /range\s+(\d{1,4})\s*\/\s*(\d{1,4})/i.exec(props);
  return { reach: /\breach\b/i.test(props) ? 10 : 5, ...(range ? { range: Number(range[1]), long: Number(range[2]) } : {}), ranged: atk?.ranged === true };
}

/** A spell's range in feet: "60 feet" is 60, "Touch" 5, "Self" null (nothing to check), and "Sight" or a mile always reaches. */
export function spellFeet(range) {
  const t = String(range || '').trim();
  if (/^self\b/i.test(t) || !t) return null;
  if (/^touch\b/i.test(t)) return 5;
  const ft = /^(\d{1,5})\s*(?:ft|feet|foot)\b/i.exec(t);
  return ft ? Number(ft[1]) : Infinity;
}

/** Front or back, by what somebody fights with. A guess the DM changes in one tap. */
export const homeGuess = ({ melee = false, ranged = false, caster = false, frail = false } = {}) => (
  (ranged && !melee) || (caster && (frail || !melee)) ? 'back' : 'front');
