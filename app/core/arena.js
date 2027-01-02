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

/**
 * `aId` attacks `bId` with what reaches so far, and has `left` feet to walk:
 *   { way: 'melee' | 'shot', rows, walked, short, far, held, half, near }
 * `rows` is how everybody stands after the walk, which is made however far it is:
 * `short` are the feet it was too much. `far` is the long range, `held` a foe on
 * the shooter that can hinder (`hinders(row)`), `half` Half Cover for the target
 * and `near` within 5 feet of it. `beside` is a blow that a spell strikes from next
 * to the target: only how far off it is counts. Null for something that reaches nobody.
 */
export function aimAt(rows, aId, bId, { reach = 0, range = 0, long = 0, ranged = false, beside = false }, left = Infinity, hinders = () => true) {
  const a = rows.find((c) => c.id === aId);
  const b = rows.find((c) => c.id === bId);
  if (!isPlaced(a) || !isPlaced(b) || aId === bId || !(reach || range)) return null;
  const said = (way, next, more) => {
    const [me, to] = [aId, bId].map((id) => next.find((c) => c.id === id));
    return { way, rows: next, far: false, held: false, ...more, near: feet(me, to) <= 5, half: halfCover(next, me, to) };
  };
  // Swung when it can be: a dagger is thrown only at one they cannot walk up to.
  if (!ranged && reach && (!range || onOf(a).includes(bId) || toWalk(a, b, reach) <= left)) {
    const res = melee(rows, aId, bId, Infinity, reach);
    return said('melee', res.rows, { walked: res.walked, short: Math.max(0, res.walked - left) });
  }
  if (!range) return null;
  const s = shot(a, b, left, range, long);
  const stuck = onOf(a).length > 0;
  const walked = s.how !== 'no' ? s.walked : stuck ? 0 : Math.max(0, feet(a, b) - (long || range));
  if (beside) return { way: 'shot', rows: walked ? walk(rows, aId, bId, walked) : rows, walked, short: s.short || 0, far: false, held: false, half: false, near: true };
  return said('shot', walked ? walk(rows, aId, bId, walked) : rows, { walked, short: s.short || 0,
    far: s.how === 'disadvantage' || (s.how === 'no' && Boolean(long)), held: onOf(a).some((id) => { const c = rows.find((x) => x.id === id); return Boolean(c) && !isFallen(c) && side(c) !== side(a) && hinders(c); }) });
}

/** Does a friend of `me` stand on the other side of the target, both of them trading blows with it? */
export const flanks = (rows, me, target) => onOf(target).includes(me.id) && rows.some((c) => c.id !== me.id && side(c) === side(me)
  && !isFallen(c) && onOf(target).includes(c.id) && (c.at - target.at) * (me.at - target.at) < 0);

/** What the words of their own features take away: { close, long, cover }. `what` is the name of the weapon, or null for a spell. */
export function sparedBy(texts, what = null) {
  const out = { close: false, long: false, cover: false };
  for (const line of (texts || []).flatMap((t) => String(t || '').split(/(?<=[.!])\s+/))) {
    if (/crossbow/i.test(line) && !/crossbow/i.test(what || '')) continue;
    if (/\bspells?\b/i.test(line) !== (what === null) && /\bspells?\b|\bweapons?\b/i.test(line)) continue;
    if (/within 5 feet of an enemy doesn['\u2019]t impose Disadvantage/i.test(line)) out.close = true;
    if (/long range doesn['\u2019]t impose Disadvantage/i.test(line)) out.long = true;
    if (/\bignores? Half Cover/i.test(line)) { out.cover = true; if (/Three-Quarters Cover/i.test(line)) out.most = true; }
  }
  return out;
}

/* ---------- cover ---------- */

const SIZES = ['tiny', 'small', 'medium', 'large', 'huge', 'gargantuan'];
/** 0 is Tiny, 5 is Gargantuan. Unknown is Medium. */
export const sizeRank = (size) => { const i = SIZES.findIndex((x) => String(size || '').toLowerCase().startsWith(x)); return i < 0 ? 2 : i; };
/** Down, by its hit points or by the word a phone is sent in place of them. */
export const isFallen = (c) => c?.band === 'down' || (c?.hp !== undefined && c?.hp !== null && Number(c.hp) <= 0);

/**
 * Does somebody of the target's own side stand in the way? `from` is whoever
 * attacks, or { at } where a blast bursts. Close by there is none, and one two
 * sizes smaller hides nobody (a guess, and the DM's to change).
 */
export function halfCover(rows, from, target, sizeOf = (c) => c.size) {
  if (!isPlaced(from) || !isPlaced(target) || onOf(target).includes(from.id) || Math.abs(from.at - target.at) <= 10) return false;
  return rows.some((c) => isPlaced(c) && c.id !== target.id && c.id !== from.id && !isFallen(c) && side(c) === side(target)
    && (c.at - from.at) * (c.at - target.at) < 0 && sizeRank(sizeOf(target)) - sizeRank(sizeOf(c)) < 2);
}

/** What cover adds to AC and Dexterity saves: the best one counts, they never add up. `other` is cover from anything else. */
export const coverBonus = (half, other = 0, ignoresHalf = false) => Math.max(other === 2 && ignoresHalf ? 0 : other, half && !ignoresHalf ? 2 : 0);

/* ---------- strikes in passing ---------- */

/**
 * Who may strike `id` for the way it went, from `before` to `after`: whoever it
 * traded blows with and left, whoever it ran past, and whoever has a longer reach
 * that it stood in and left. Ids, in the order of the
 * fight. Whether they have a Reaction left, and can act, is the caller's to say.
 */
export function strikesAt(before, after, id, reach = () => 5) {
  const was = before.find((c) => c.id === id);
  const now = after.find((c) => c.id === id);
  if (!isPlaced(was) || !isPlaced(now)) return [];
  return before.filter((c) => {
    if (c.id === id || !isPlaced(c) || isFallen(c) || side(c) === side(was)) return false;
    if (onOf(was).includes(c.id)) return !onOf(now).includes(c.id) && Math.abs(now.at - c.at) > reach(c);
    const inLong = reach(c) > 5 && Math.abs(was.at - c.at) <= reach(c);
    return (inLong || (c.at - was.at) * (c.at - now.at) < 0) && Math.abs(now.at - c.at) > reach(c);
  }).map((c) => c.id);
}

/* ---------- blasts ---------- */

/** The feet a blast covers along the line: a Sphere of 20 feet is 40 across. */
export const blastSize = (shape, ft) => (/^(sphere|cylinder|emanation)$/.test(shape) ? ft * 2 : ft);
const standing = (rows) => rows.filter((c) => isPlaced(c) && !isFallen(c));
/** Everybody inside one that bursts at `spot`. */
export const caught = (rows, spot, size) => standing(rows).filter((c) => Math.abs(c.at - spot) <= size / 2);
/** A Cone or a Line: everybody ahead of `me`, towards `toward`. A friend at the same feet stands beside them, and is not in it. */
export function ahead(rows, me, toward, size) {
  const forward = side(me) === 'enemy' ? -1 : 1;
  const way = Math.sign(toward.at - me.at) || forward;
  return standing(rows).filter((c) => c.id !== me.id && feet(me, c) <= size
    && (c.at === me.at ? side(c) !== side(me) : Math.sign(c.at - me.at) === way));
}

/** Does it start at whoever makes it and go one way? A Cube with no range does, as a Cone. */
const aimsAhead = (shape, range) => shape === 'cone' || shape === 'line' || (shape === 'cube' && !range);

/**
 * The area in the words of an action or a spell: { shape, ft, range }, or null
 * when it has none. `range` is how far off it may burst, and null for one that
 * starts at whoever makes it.
 */
export function areaIn(text, range = null) {
  const said = /(\d+)-foot(?:-(?:radius|long|wide|high))?,? (Cone|Emanation|Sphere|Cube|Line|Cylinder|Square)\b|(\d+)-foot-(?:long|radius)\b[^.]*?\b(Line|Sphere|Cylinder)\b/i.exec(String(text || ''));
  if (!said) return null;
  const shape = (said[2] || said[4]).toLowerCase().replace('square', 'cube');
  const off = /\b(?:point|centered|originating)\b[^.]*?within (\d+) feet/i.exec(String(text).slice(said.index))?.[1];
  return { shape, ft: Number(said[1] || said[3]), range: shape === 'cone' || shape === 'line' || shape === 'emanation' ? null : Number(off) || range || null };
}

/** Who is inside one that `me` makes at `spot`: { foes, friends }, ids. A place has room for so many foes, the nearest first. */
export function inBlast(rows, me, { shape, ft, range = null }, spot) {
  const size = blastSize(shape, ft);
  const aimed = aimsAhead(shape, range);
  const from = aimed ? me.at : spot;
  // What starts at somebody leaves them out of it. What they throw at their own feet does not.
  const all = (aimed ? ahead(rows, me, { at: spot }, size) : caught(rows, spot, size)).filter((c) => c.id !== me.id || (!aimed && range));
  const foes = all.filter((c) => side(c) !== side(me)).sort((a, b) => Math.abs(a.at - from) - Math.abs(b.at - from)).slice(0, blastRoom(shape, ft));
  return { foes: foes.map((c) => c.id), friends: all.filter((c) => side(c) === side(me)).map((c) => c.id) };
}

/**
 * Where a blast does best for whoever makes it: { spot, foes: [id], friends: [id] },
 * or null when it reaches none of theirs. A friend inside weighs as two foes.
 * `foes` are the nearest to the middle, as many as it has room for.
 */
export function bestSpot(rows, me, area) {
  const { shape, ft, range = null } = area;
  const half = blastSize(shape, ft) / 2;
  const against = standing(rows).filter((c) => side(c) !== side(me));
  const spots = aimsAhead(shape, range) ? against.map((f) => f.at) : !range ? [me.at]
    : against.flatMap((f) => [f.at, f.at - half, f.at + half]).filter((p) => Math.abs(p - me.at) <= range);
  const worth = (t) => t.foes.length - 2 * t.friends.length;
  return spots.map((spot) => ({ spot, ...inBlast(rows, me, area, spot) })).filter((t) => t.foes.length).sort((a, b) => worth(b) - worth(a))[0] || null;
}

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
/** What a spell reaches, for aimAt(): a touch is a strike. Null for one with no range to measure. */
export function spellReach(spell) {
  const ft = spell ? spellFeet(spell.range) : null;
  if (ft === null || ft === Infinity) return null;
  return ft <= 5 ? { reach: 5 } : { range: ft, ranged: true, ...(/\bmelee spell attack/i.test(spell.text || '') ? { beside: true } : {}) };
}

/** Front or back, by what somebody fights with. A guess the DM changes in one tap. */
export const homeGuess = ({ melee = false, ranged = false, caster = false, frail = false } = {}) => (
  (ranged && !melee) || (caster && (frail || !melee)) ? 'back' : 'front');
