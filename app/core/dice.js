/**
 * Dice. Parsing, rolling, and the d20 test.
 *
 * Every roll returns a structured result (not just a number) because the
 * combat log and the homebrew trigger system both need to see the raw dice:
 * "did any d20 come up a natural 1" is a question the Fool Monk's Fumble Into
 * Fortune has to ask on every single roll.
 *
 * Every entry point takes an optional `rng`. The app passes nothing and gets
 * unpredictable dice; the campaign emulator threads a seeded RNG through so
 * runs are reproducible. Note the modulo bias that used to live in `rnd()` is
 * gone - rng.die() derives from a uniform float, so a d20 is actually uniform
 * rather than very slightly favouring low faces.
 */

import { defaultRng } from './rng.js';

const DICE_RE = /([+-]?)\s*(\d*)d(\d+)|([+-]?)\s*(\d+)(?!\s*d)/gi;

const rollDie = (sides, rng) => (rng || defaultRng).die(sides);

/** Parse "2d6+3" / "1d8" / "-1d4+2" into {dice:[{n,sides,sign}], flat}. */
export function parse(expr) {
  const spec = { dice: [], flat: 0, source: String(expr).trim() };
  if (!spec.source) return spec;
  let m;
  DICE_RE.lastIndex = 0;
  while ((m = DICE_RE.exec(spec.source)) !== null) {
    if (m[3]) {
      spec.dice.push({
        n: m[2] === '' ? 1 : parseInt(m[2], 10),
        sides: parseInt(m[3], 10),
        sign: m[1] === '-' ? -1 : 1,
      });
    } else if (m[5] !== undefined) {
      spec.flat += (m[4] === '-' ? -1 : 1) * parseInt(m[5], 10);
    }
  }
  return spec;
}

/**
 * Roll an expression.
 * @param {string} expr e.g. "2d6+3"
 * @param {object} [opts] {crit} - crit doubles the DICE only, never the flat
 *   modifier, per the 2024 rules.
 *   `crits` is what a critical hit does at this table: 'double' as in the book,
 *   'most' (the dice at their most, and a roll), 'all' (the flat number twice
 *   as well), or 'none' where that hit is a plain one.
 */
export function roll(expr, { crit = false, crits = 'double', rng = null } = {}) {
  const spec = parse(expr);
  const way = crit ? crits || 'double' : 'none';
  const flat = way === 'all' ? spec.flat * 2 : spec.flat;
  const rolls = [];
  let total = flat;
  for (const group of spec.dice) {
    const count = way === 'none' ? group.n : group.n * 2;
    const values = way === 'most' ? Array(group.n).fill(group.sides) : [];
    while (values.length < count) values.push(rollDie(group.sides, rng));
    rolls.push({ ...group, count, values });
    total += group.sign * values.reduce((a, b) => a + b, 0);
  }
  return { expr: spec.source, total, rolls, flat, crit };
}

/**
 * Does a check or a save make it? `byFace` where a 20 on the die always does
 * and a 1 never (byFace() in tablerules.js). A die that a rule lifted, such as
 * Reliable Talent, counts as what it was lifted to, and typed dice have no face.
 */
export function makesIt({ total, nat = null, lifted = null }, dc, byFace = false) {
  const face = lifted ? lifted.to : nat;
  return byFace && face === 20 ? true : byFace && face === 1 ? false : total >= dc;
}

/**
 * A d20 test: attack roll, ability check or saving throw.
 *
 * Returns every d20 face rolled so callers can inspect naturals. `nat` is the
 * face that was actually USED after advantage/disadvantage - which is the one
 * that matters for crits, and (for the Warrior of the Fool) for fumbles.
 *
 * `floor` is {at, from}: a lower face counts as that number (Reliable Talent).
 * `nat` is still what the die showed, and `lifted` says that it counted for more.
 */
export function d20({ mod = 0, advantage = false, disadvantage = false,
                      bonus = 0, critRange = 20, rng = null, dice = [], floor = null } = {}) {
  // Advantage and disadvantage cancel exactly, they don't stack.
  const adv = advantage && !disadvantage;
  const dis = disadvantage && !advantage;
  const faces = [rollDie(20, rng)];
  if (adv || dis) faces.push(rollDie(20, rng));
  const nat = adv ? Math.max(...faces) : dis ? Math.min(...faces) : faces[0];
  const lifted = floor && nat < floor.at ? { from: nat, to: floor.at } : null;
  // What others added to it: [{from, dice, less}]. No critical hit doubles these.
  const added = dice.map((x) => ({ ...x, n: roll(x.dice, { rng }).total * (x.less ? -1 : 1) }));
  const total = (lifted ? lifted.to : nat) + mod + bonus + added.reduce((n, x) => n + x.n, 0);
  return {
    faces, nat, mod: mod + bonus, total, ...(added.length ? { added } : {}), ...(lifted ? { lifted } : {}),
    advantage: adv, disadvantage: dis,
    isCrit: nat >= critRange,
    isFumble: nat === 1,
  };
}

/**
 * The one way a screen rolls a d20 for somebody: `own` is {mod, advantage, disadvantage,
 * dice, floor} from derive(), or from laidOn() for who has no sheet, and `mode` what was armed.
 */
export const rollOwn = (own, mode = {}, rng = null) => d20({ mod: own.mod || 0, dice: own.dice || [], floor: own.floor || null, rng,
  advantage: Boolean(own.advantage || mode.advantage), disadvantage: Boolean(own.disadvantage || mode.disadvantage) });

/** Dice and a number as one sum in words: "2d6 + 3", "2d6 - 1", or the number alone, which is never below 0. */
export const sumWords = (dice, flat) => (!dice.length ? String(Math.max(0, flat)) : `${dice.join(' + ')}${flat ? ` ${flat < 0 ? '-' : '+'} ${Math.abs(flat)}` : ''}`);

/** Average of an expression, for encounter maths and "expected damage" UI. */
export function average(expr) {
  const spec = parse(expr);
  return spec.dice.reduce(
    (sum, g) => sum + g.sign * g.n * (g.sides + 1) / 2, spec.flat,
  );
}

/** Roll 4d6-drop-lowest, six times - the classic array. */
export function rollAbilityScores(rng = null) {
  const out = [];
  for (let i = 0; i < 6; i += 1) {
    const dice = [rollDie(6, rng), rollDie(6, rng), rollDie(6, rng), rollDie(6, rng)]
      .sort((a, b) => b - a);
    out.push({ total: dice[0] + dice[1] + dice[2], dice, dropped: dice[3] });
  }
  return out;
}

/** " +3 Bless (1d4)", for each die somebody else added. */
export const addedWords = (added) => (added || []).map((x) => ` ${x.n < 0 ? '-' : '+'}${Math.abs(x.n)} ${x.from} (${x.dice})`).join('');

/** Format a roll for the log: "17 (d20:14 +3)". */
export function fmt(result) {
  if (result.faces) {
    const dice = result.faces.length > 1
      ? `d20:[${result.faces.join(', ')}]->${result.nat}`
      : `d20:${result.nat}`;
    const mod = result.mod ? ` ${result.mod >= 0 ? '+' : ''}${result.mod}` : '';
    const counts = result.lifted ? ` counts as ${result.lifted.to}` : '';
    return `${result.total} (${dice}${counts}${mod}${addedWords(result.added)})`;
  }
  const parts = result.rolls.map((g) => `${g.count}d${g.sides}:[${g.values.join(', ')}]`);
  const mod = result.flat ? ` ${result.flat >= 0 ? '+' : ''}${result.flat}` : '';
  return `${result.total} (${parts.join(' ')}${mod})`;
}
