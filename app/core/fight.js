/**
 * The fight's own rules: the turn as one loop, effects that end, a save asked
 * of many, what a stat block says a monster can do, and the odds.
 *
 * PURE, like engine.js: no DOM, no storage, no network. The DM's fight
 * (modes/dm/runner.js) plays these on its own record and a phone reads the
 * same answers out of the copy it was sent. A "fight" here is anything shaped
 * like that record: { combatants, turn, round, timers, call }. Functions that
 * change one say so, and change it in place, as the runner does.
 *
 * Why it is its own file: "whose turn is it, and what does that end" was a
 * marker and nothing else, and every screen would have grown its own answer.
 */

import { conditionRules } from './conditions.js';
import { addedWords, makesIt, parse, rollOwn } from './dice.js';
import { CONDITIONS } from './rules2024.js';
import { DAMAGE_TYPES, concentrationDc, endConcentration, mitigate, oweSave } from './engine.js';
import { bends, counted } from './laid.js';
import { defaultRng } from './rng.js';
import { SKILLS } from './rules2024.js';
import { settingsOf } from './tablerules.js';
import { readRolls } from './tilts.js';

/* ------------------------------------------------------------------ */
/* the odds                                                            */
/* ------------------------------------------------------------------ */

const both = (p, { advantage = false, disadvantage = false } = {}) => (
  advantage && !disadvantage ? 1 - (1 - p) ** 2
    : disadvantage && !advantage ? p ** 2 : p);

/**
 * The chance that an attack lands, and that it is a critical hit.
 *
 * A d20 is flat, so one die is a count of faces: a 1 never hits, a 20 always
 * does, and between them the face and the bonus must reach the Armor Class.
 * Two dice are the same count twice: the better of two misses only when both
 * miss, the worse hits only when both hit.
 */
export function hitChance(bonus, ac, mode = {}) {
  const critFrom = Math.min(20, Math.max(2, mode.critRange || 20));
  let faces = 0;
  for (let f = 2; f <= 20; f += 1) if (f >= critFrom || f + bonus >= ac) faces += 1;
  return { hit: both(faces / 20, mode), crit: both((21 - critFrom) / 20, mode) };
}

/** The chance to make a save. No face decides a save by itself. */
export function saveChance(mod, dc, mode = {}) {
  return both(Math.max(0, Math.min(20, 21 - (dc - mod))) / 20, mode);
}

/**
 * The chance that a check meets a DC. `own` is what rollOwn() rolls, so the
 * chance shown and the dice thrown read one description, and `mode` is what was
 * armed by hand. As with a save, no face decides by itself.
 *
 * Counted, not tried out. The added dice are laid over each other, and for each
 * total they can make the d20 needs so much and no more. Below the floor every
 * face counts as the floor, so all twenty reach what it reaches.
 */
export function checkChance(own, dc, mode = {}) {
  const lean = { advantage: Boolean(own.advantage || mode.advantage), disadvantage: Boolean(own.disadvantage || mode.disadvantage) };
  let extra = new Map([[0, 1]]);
  for (const x of own.dice || []) {
    const next = new Map();
    for (const [sum, p] of extra) {
      for (const [n, q] of spread(x.dice).chances) {
        const t = sum + (x.less ? -n : n);
        next.set(t, (next.get(t) || 0) + p * q);
      }
    }
    extra = next;
  }
  let [chance, all, none] = [0, true, true];
  for (const [t, p] of extra) {
    const need = dc - (own.mod || 0) - t;
    const low = own.floor?.at || 1;
    let faces = need <= low ? 20 : Math.max(0, 21 - need);
    // Where the die decides: a 20 always makes it, and a 1 that nothing lifts never does.
    if (own.naturals) faces = Math.max(1, low > 1 ? faces : Math.min(19, faces));
    chance += p * both(faces / 20, lean);
    if (faces < 20) all = false;
    if (faces > 0) none = false;
  }
  // Sure is exactly 1: a sum of fractions may stop a hair short of it.
  return all ? 1 : none ? 0 : chance;
}

/**
 * The chance that at least `need` of these come up, each by itself. Half or
 * more is how a table usually judges a group; the SRD has no rule for it.
 */
export function groupChance(ps, need = Math.ceil(ps.length / 2)) {
  if (ps.filter((p) => p >= 1).length >= need) return 1;
  if (ps.filter((p) => p > 0).length < need) return 0;
  let made = [1];       // made[k]: the chance that exactly k have come up so far
  for (const p of ps) {
    made = [...made, 0].map((q, k) => q * (1 - p) + (k ? made[k - 1] * p : 0));
  }
  return made.slice(need).reduce((n, q) => n + q, 0);
}

const CHANCE_WORDS = [[5, 'almost never'], [20, 'very unlikely'], [40, 'unlikely'], [60, 'about even'],
  [80, 'likely'], [94.9, 'very likely'], [100, 'almost certain']];

/** A chance for a person: { figure: '55%', words: 'about even' }. Only what is sure reads as sure. */
export function chanceWords(p) {
  if (p <= 0) return { figure: '0%', words: 'cannot' };
  if (p >= 1) return { figure: '100%', words: 'certain' };
  const n = Math.round(p * 100);
  return { figure: n < 1 ? 'under 1%' : n > 99 ? 'over 99%' : `${n}%`,
    words: CHANCE_WORDS.find(([to]) => Math.round(p * 1000) / 10 <= to)[1] };
}

/** The book's typical DCs for a check. */
export const DC_LADDER = [{ dc: 5, words: 'Very easy' }, { dc: 10, words: 'Easy' }, { dc: 15, words: 'Medium' },
  { dc: 20, words: 'Hard' }, { dc: 25, words: 'Very hard' }, { dc: 30, words: 'Nearly impossible' }];

/**
 * Every total a damage roll can come to, with its chance: { min, max, mean,
 * chances: Map(total -> p) }.
 *
 * Worked out and not thrown. Each die is laid over what the dice before it
 * could already make, so 17d6 is seventeen small sums and the answer is
 * exact. `crit` doubles the dice and never the flat bonus, as roll() does.
 *
 * The words may be anybody's: an item can say 9999d6. Past what any blow of the
 * book comes to, the ends and the middle are worked out and no chance of each.
 */
const MOST_FACES = 1200;
export function spread(expr, { crit = false, crits = 'double' } = {}) {
  const spec = parse(expr);
  const way = crit ? crits || 'double' : 'none';
  const most = way === 'most' ? spec.dice.reduce((n, g) => n + g.sign * g.n * g.sides, 0) : 0;
  const flat = spec.flat * (way === 'all' ? 2 : 1) + most;
  const times = ['double', 'all'].includes(way) ? 2 : 1;
  if (spec.dice.reduce((n, g) => n + g.n * times * g.sides, 0) > MOST_FACES) {
    const all = (of) => Math.max(0, flat + spec.dice.reduce((n, g) => n + g.sign * g.n * times * of(g), 0));
    const middle = all((g) => (g.sides + 1) / 2);
    return { min: all((g) => (g.sign > 0 ? 1 : g.sides)), max: all((g) => (g.sign > 0 ? g.sides : 1)), mean: middle, chances: new Map([[middle, 1]]) };
  }
  let chances = new Map([[flat, 1]]);
  for (const g of spec.dice) {
    for (let i = 0; i < g.n * times; i += 1) {
      const next = new Map();
      for (const [total, p] of chances) {
        for (let face = 1; face <= g.sides; face += 1) {
          const t = total + g.sign * face;
          next.set(t, (next.get(t) || 0) + p / g.sides);
        }
      }
      chances = next;
    }
  }
  let mean = 0;
  for (const [t, p] of chances) mean += Math.max(0, t) * p;
  const totals = [...chances.keys()];
  return { min: Math.max(0, Math.min(...totals)), max: Math.max(0, ...totals), mean, chances };
}

/**
 * What a critical hit of `by` on `target` does at this table (`crits` of roll()
 * in dice.js). `rule` is settingsOf(rules, 'critical-hits'). A foe's may be a
 * plain hit against a hero of a low level.
 */
export function critsOn(rule, by, target) {
  if (!rule) return 'double';
  return by.side === 'enemy' && target?.kind === 'pc' && target.level < rule.plainBelow ? 'none' : rule.damage;
}

/** What one swing does on the whole: misses count as nothing, crits as more. */
export function usualDamage(act, ac, mode = {}) {
  const { hit, crit } = hitChance(act.bonus, ac, mode);
  let plain = 0;
  let doubled = 0;
  for (const part of act.parts || []) {
    plain += spread(part.dice).mean;
    doubled += spread(part.dice, { crit: true, crits: mode.crits }).mean;
  }
  return (hit - crit) * plain + crit * doubled;
}

/* ------------------------------------------------------------------ */
/* what a stat block says                                              */
/* ------------------------------------------------------------------ */

const ABILITY = { strength: 'str', dexterity: 'dex', constitution: 'con',
  intelligence: 'int', wisdom: 'wis', charisma: 'cha' };
export const ABILITY_NAMES = { str: 'Strength', dex: 'Dexterity', con: 'Constitution',
  int: 'Intelligence', wis: 'Wisdom', cha: 'Charisma' };

// "13 (1d10 + 8) Slashing damage" or "1 Piercing damage": the dice if there
// are any, else the number.
const PART = String.raw`(\d+)\s*(?:\(([^)]+)\))?\s*([A-Za-z]+)\s+damage`;
const PARTS_RE = new RegExp(`^\\s*${PART}((?:\\s+plus\\s+${PART})*)`, 'i');
const MORE_RE = new RegExp(`\\s+plus\\s+${PART}`, 'gi');

/**
 * The damage after "_Hit:_" or "_Failure:_". Parts joined by a bare "plus"
 * always land together. One after a comma ("..., plus 2 (1d4) if the attack
 * roll had Advantage") depends on something, and is left for the DM.
 */
function damageParts(text) {
  const m = PARTS_RE.exec(text || '');
  if (!m) return [];
  const one = (flat, dice, type) => ({ dice: (dice || flat).replace(/\s+/g, ''), type: type.toLowerCase() });
  const out = [one(m[1], m[2], m[3])];
  for (const more of (m[4] || '').matchAll(MORE_RE)) out.push(one(more[1], more[2], more[3]));
  return out;
}

const after = (text, mark) => {
  const at = text.search(mark);
  return at < 0 ? '' : text.slice(at).replace(mark, '');
};

/** "Fire Breath (Recharge 5-6)" is Fire Breath, back on a 5 or a 6. */
function nameAndUse(raw) {
  const m = /^(.*?)\s*\(([^)]*)\)\s*$/.exec(raw || '');
  if (!m) return { name: raw || '', recharge: null, note: null };
  const r = /Recharge\s+(\d)(?:\s*[-\u2013]\s*\d)?$/i.exec(m[2]);
  return { name: m[1], recharge: r ? { min: Number(r[1]) } : null, note: r ? null : m[2] };
}

// A stat block out of an older book, or typed in by hand, has the same in
// plain words: "Melee Weapon Attack: +4 to hit, ... Hit: 5 (1d6 + 2) piercing
// damage", and "a DC 13 Dexterity saving throw, taking 10 (3d6) fire damage on
// a failed save, or half as much".
const PLAIN_ATTACK = /\b(?:Melee or Ranged|Melee|Ranged)\s+(?:Weapon\s+|Spell\s+)?Attack(?:\s+Roll)?:\s*([+-]\s*\d+)/i;
const PLAIN_SAVE = /\bDC\s*(\d+)\s+(Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma)\s+(?:saving throw|save)\b/i;
const FIRST_HARM = new RegExp(`\\b\\d+\\s*\\([^)]*\\d+d\\d+[^)]*\\)\\s*[A-Za-z]+\\s+damage`, 'i');

function readPlain(act) {
  const atk = PLAIN_ATTACK.exec(act.text);
  const save = PLAIN_SAVE.exec(act.text);
  if (atk) {
    const then = saveInside(act.text);
    Object.assign(act, { kind: 'attack', bonus: Number(atk[1].replace(/\s+/g, '')), parts: damageParts(after(act.text, /\bHit:/i)), ...(then ? { then } : {}) });
  } else if (save) {
    const at = act.text.search(FIRST_HARM);
    Object.assign(act, { kind: 'save', ability: ABILITY[save[2].toLowerCase()], dc: Number(save[1]),
      parts: at < 0 ? [] : damageParts(act.text.slice(at)), half: /\bhalf (?:as much|the|that|damage)\b/i.test(act.text), puts: null });
  }
}

/** The save a text asks for, once it is found: { ability, dc, parts, half, puts }. */
const theSave = (text, m) => ({ ability: ABILITY[m[1].toLowerCase()], dc: Number(m[2]), parts: damageParts(after(text, /_(?:First )?Failure:_/i)),
  half: /_Success:_\s*Half damage/i.test(text), puts: failureDoes(text) });

/**
 * The save that whoever is hit by this attack has to make, or null. An older
 * book has it as "the target must succeed on a DC 13 Constitution saving throw
 * or be ...". One that comes only later ("Whenever it finishes a Long Rest") is not asked for at the hit.
 */
export function saveInside(text) {
  const hit = after(String(text || ''), /(?<![a-z])Hit:_?/i);
  const m = /_(\w+)\s+Saving Throw:_\s*DC\s*(\d+)/i.exec(hit);
  if (m && ABILITY[m[1].toLowerCase()]) return /\bfinishes a (?:Long|Short) Rest, it is subjected\b/i.test(hit) ? null : theSave(hit.slice(m.index), m);
  const old = PLAIN_SAVE.exec(hit);
  if (!old) return null;
  const rest = hit.slice(old.index);
  const at = rest.search(FIRST_HARM);
  const name = /\bor (?:be|become|fall|have the|be knocked) ([a-z]+)/i.exec(rest)?.[1];
  const cond = name && CONDITIONS.find((c) => c.toLowerCase() === name.toLowerCase());
  return { ability: ABILITY[old[2].toLowerCase()], dc: Number(old[1]), parts: at < 0 ? [] : damageParts(rest.slice(at)),
    half: at >= 0 && /\bhalf (?:as much|the|that|damage)\b/i.test(rest),
    puts: cond ? { names: [cond], ends: /^[^.]*\bfor 1 minute\b/.test(rest) ? { at: 'end', whose: 'self', turns: 10 } : null,
      ...(EACH_TURN.test(rest) ? { again: { next: null } } : {}) } : null };
}

/**
 * Everything a monster can do, as far as its prose can be read:
 *   { key, name, from, kind, text, recharge, note, ... }
 * kind 'attack' has { bonus, parts } and `then`, the save of whoever is hit, 'save' has { ability, dc, parts, half, puts },
 * 'multi' and 'other' have the words only. Nothing is left out: what cannot
 * be read can still be read by the DM.
 */
export function readActions(monster) {
  const out = [];
  const lists = [['action', monster?.actions], ['bonus', monster?.bonusActions],
    ['reaction', monster?.reactions], ['legendary', monster?.legendaryActions]];
  for (const [from, list] of lists) {
    for (const a of list || []) {
      const text = String(a.text || '');
      const use = nameAndUse(a.name);
      const act = { key: `${from}:${a.name}`, from, text, ...use, kind: 'other' };
      const atk = /_(?:Melee or Ranged|Melee|Ranged)\s+Attack Roll:_\s*([+-]\s*\d+)/i.exec(text);
      const save = /_(\w+)\s+Saving Throw:_\s*DC\s*(\d+)/i.exec(text);
      if (/^Multiattack$/i.test(use.name)) act.kind = 'multi';
      else if (atk) {
        act.kind = 'attack';
        act.bonus = Number(atk[1].replace(/\s+/g, ''));
        act.parts = damageParts(after(text, /_Hit:_/i));
        const then = saveInside(text);
        if (then) act.then = then;
      } else if (save && ABILITY[save[1].toLowerCase()]) {
        Object.assign(act, { kind: 'save' }, theSave(text, save));
      } else readPlain(act);
      out.push(act);
    }
  }
  return out;
}

/**
 * What a failed save puts on somebody, out of the monster's own text, or null:
 * { names: ['Poisoned'], ends }. `ends` is { at, whose, turns }, where `whose`
 * is 'self' for whoever failed and 'source' for the monster, or null for no
 * end that can be read. With `again` it saves again at the end of its turns:
 * `next` is what a second failure puts on it, or null when a failure changes
 * nothing. What hangs on something ("If the target is Large or
 * smaller ...") is left for the DM.
 */
export function failureDoes(text) {
  const own = failurePuts(text);
  if (!own) return null;
  const whole = String(text || '');
  const first = after(whole, /_(?:First )?Failure:_/i).split(/_[^_]+:_/)[0];
  const minute = /\bAfter 1 minute, it succeeds automatically\b/.test(first) ? { at: 'end', whose: 'self', turns: 10 } : null;
  if (EACH_TURN.test(first)) return { ...own, ends: own.ends || minute, again: { next: null } };
  // Once more, at the end of its next turn: then it is over, or the second failure's.
  const second = /_Second Failure:_/i.test(whole) && AT_NEXT.test(first)
    && failureDoes(whole.slice(whole.search(/_Second Failure:_/i)).replace(/_Second Failure:_/i, '_Failure:_'));
  return second ? { ...own, ends: { at: 'end', whose: 'self', turns: 1 }, again: { next: second } } : own;
}
export const EACH_TURN = /\brepeats? the (?:save|saving throw) at the end of each of (?:its|their) turns\b|\bat the end of each of (?:its|their) turns, (?:the target|it|the creature|a creature) (?:can )?repeats? the (?:save|saving throw)\b/i;
const AT_NEXT = /\bat the end of its next turn\b|\buntil the end of its next turn\b/;

function failurePuts(text) {
  const all = after(String(text || ''), /_(?:First )?Failure:_/i).split(/_[^_]+:_/)[0];
  const said = all.split(/\b(?:If|While|Until|When)\b/)[0];
  const names = [];
  let rest = '';
  for (const m of said.matchAll(/\bha(?:s|ve) the ([A-Z][a-z]+)(?: and ([A-Z][a-z]+))? conditions?\b/g)) {
    names.push(...[m[1], m[2]].filter((n) => CONDITIONS.includes(n) && !names.includes(n)));
    rest = said.slice(m.index + m[0].length);
  }
  if (!names.length) return null;
  const turn = /^[^.]*?\buntil the (start|end) of (its|the [^.]*?['’]s) next turn/.exec(rest);
  const minute = /^\s+for 1 minute\b/.test(rest);
  return { names, ends: turn ? { at: turn[1], whose: turn[2] === 'its' ? 'self' : 'source', turns: 1 }
    : minute ? { at: 'end', whose: 'self', turns: 10 } : null };
}

const COUNT = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6 };

/**
 * The ways to take a Multiattack: a list of options, each [{ name, n }].
 * "Two Tentacle attacks" is one option. "Three attacks, using Shortsword or
 * Light Crossbow in any combination" is one for each weapon, and the DM can
 * still roll them singly. Empty when there is none or it cannot be read.
 */
export function multiattack(monster, acts = readActions(monster)) {
  const multi = acts.find((a) => a.kind === 'multi');
  if (!multi) return [];
  const attacks = acts.filter((a) => a.kind === 'attack' && a.from === 'action');
  const named = [];
  for (const m of multi.text.matchAll(/\b(one|two|three|four|five|six)\s+([A-Z][\w' -]*?)\s+attacks?\b/g)) {
    const hit = attacks.find((a) => a.name.toLowerCase() === m[2].trim().toLowerCase());
    if (hit) named.push({ name: hit.name, n: COUNT[m[1].toLowerCase()] });
  }
  if (named.length) return [named];
  // "two claw attacks", "one with its bite and two with its claws".
  const same = (a, b) => { const [x, y] = [a, b].map((w) => w.trim().toLowerCase().replace(/s$/, '')); return x === y; };
  for (const m of multi.text.matchAll(/\b(one|two|three|four|five|six)\s+(?:([\w' -]{3,24}?)\s+attacks?\b|with\s+(?:its|his|her|their)\s+([\w'-]+(?: [\w'-]+)?))/gi)) {
    const words = m[2] || m[3];
    const hit = attacks.find((a) => same(a.name, words) || same(a.name, words.split(' ')[0]));
    if (hit && !named.some((x) => x.name === hit.name)) named.push({ name: hit.name, n: COUNT[m[1].toLowerCase()] });
  }
  if (named.length) return [named];
  const any = /\bmakes\s+(one|two|three|four|five|six)\s+(?:melee\s+|ranged\s+|weapon\s+)*attacks?\b/i.exec(multi.text);
  if (!any) return [];
  const n = COUNT[any[1].toLowerCase()];
  const said = attacks.filter((a) => multi.text.includes(a.name));
  return (said.length ? said : attacks).map((a) => [{ name: a.name, n }]);
}

/** How many legendary actions it has between its turns. */
export function legendaryUses(monster) {
  if (!monster?.legendaryActions?.length) return 0;
  const m = /Legendary Action Uses:\s*(\d+)/i.exec(monster.legendaryLead || '');
  return m ? Number(m[1]) : 3;
}

/** What it has that must come back on a die: [{ name, min, ready }]. */
export const recharges = (monster) => readActions(monster).filter((a) => a.recharge)
  .map((a) => ({ name: a.name, min: a.recharge.min, ready: true }));

/** Its bonus to a save, or null when nobody wrote one down. */
export function saveMod(monster, ability) {
  const a = monster?.abilities?.[ability];
  const n = a?.save ?? a?.mod;
  return Number.isFinite(n) ? n : null;
}

/**
 * Its bonus to a skill: the one written down ("Perception +9, Stealth +5"),
 * else the plain ability modifier. Null when it has neither.
 */
export function skillMod(monster, skill) {
  const name = String(skill || '').toLowerCase();
  const said = new RegExp(`(?:^|[,;])\\s*${name}\\s*([+-]+)\\s*(\\d+)`, 'i').exec(name in SKILLS ? monster?.skills || '' : '');
  if (said) return Number(said[2]) * (said[1].includes('-') ? -1 : 1);
  const n = monster?.abilities?.[SKILLS[name]]?.mod;
  return Number.isFinite(n) ? n : null;
}

/** Its passive score: for Perception the block's own number, else 10 and the bonus. */
export function passiveOf(monster, skill) {
  const own = String(skill).toLowerCase() === 'perception' && /Passive Perception\s+(\d+)/i.exec(monster?.senses || '');
  if (own) return Number(own[1]);
  const mod = skillMod(monster, skill);
  return mod === null ? null : 10 + mod;
}

/**
 * Foes for the fight nobody planned. Each is a stat block like the book's, so
 * everything that reads one reads these. The numbers follow the rulebook's
 * table for a monster of that challenge.
 */
const block = (id, name, crText, cr, xp, ac, hp, mods, actions) => ({
  id: `quick-${id}`, name, cr, crText, xp, ac, hp, initiative: mods[1], quick: true,
  abilities: Object.fromEntries(['str', 'dex', 'con', 'int', 'wis', 'cha']
    .map((ab, i) => [ab, { mod: mods[i], save: mods[i] }])),
  actions, bonusActions: [], reactions: [], legendaryActions: [], traits: [],
});
export const strike = (name, bonus, avg, dice, type, reach = 'reach 5 ft.') => ({ name,
  text: `_${/range/.test(reach) ? 'Ranged' : 'Melee'} Attack Roll:_ +${bonus}, ${reach} _Hit:_ ${avg} (${dice}) ${type} damage.` });
export const QUICK_FOES = [
  block('weak', 'Weakling', '1/8', 0.125, 25, 12, 9, [0, 1, 0, 0, 0, 0],
    [strike('Strike', 3, 4, '1d6 + 1', 'Slashing')]),
  block('skirmisher', 'Skirmisher', '1/4', 0.25, 50, 13, 13, [0, 2, 1, 0, 0, 0],
    [strike('Blade', 4, 5, '1d6 + 2', 'Slashing'), strike('Shot', 4, 5, '1d6 + 2', 'Piercing', 'range 80/320 ft.')]),
  block('soldier', 'Soldier', '1', 1, 200, 14, 30, [2, 1, 2, 0, 0, 0],
    [strike('Strike', 5, 10, '2d6 + 3', 'Slashing')]),
  block('caster', 'Caster', '2', 2, 450, 12, 40, [0, 2, 1, 3, 1, 0],
    [strike('Bolt', 5, 8, '1d10 + 3', 'Force', 'range 120 ft.'),
      { name: 'Burst (Recharge 5-6)', text: '_Dexterity Saving Throw:_ DC 13, each creature in a 20-foot-radius Sphere. '
        + '_Failure:_ 13 (3d8) Fire damage. _Success:_ Half damage.' }]),
  block('brute', 'Brute', '3', 3, 700, 14, 75, [4, 0, 3, -1, 0, -1],
    [{ name: 'Multiattack', text: 'The brute makes two Smash attacks.' },
      strike('Smash', 6, 13, '2d8 + 4', 'Bludgeoning')]),
  block('champion', 'Champion', '5', 5, 1800, 16, 110, [4, 2, 3, 0, 1, 1],
    [{ name: 'Multiattack', text: 'The champion makes two Greatblade attacks.' },
      strike('Greatblade', 7, 16, '2d10 + 5', 'Slashing')]),
];

/* ------------------------------------------------------------------ */
/* the order                                                           */
/* ------------------------------------------------------------------ */

/**
 * Initiative, highest first. Then a place the DM gave by hand, then the side
 * that wins a tie at this table (`ties`: 'heroes', 'foes', or 'better' for
 * neither), then the better modifier, then the name: the same order however
 * often it is sorted.
 */
export function sortOrder(list, ties = 'better') {
  const first = ties === 'heroes' ? 'ally' : ties === 'foes' ? 'enemy' : null;
  return list.sort((a, b) => (b.init ?? -99) - (a.init ?? -99)
    || (a.ord || 0) - (b.ord || 0)
    || (first && (sideHere(b) === first) - (sideHere(a) === first))
    || ((b.initMod || 0) - (a.initMod || 0))
    || String(a.name).localeCompare(String(b.name)));
}

const sideHere = (c) => (c.side === 'enemy' ? 'enemy' : 'ally');

/**
 * Each side rolls once: a plain d20 for the heroes and theirs, one for the
 * foes, and nothing is added. A number the DM typed stays. When both fall the
 * same and no side wins a tie, they fall again, or the sides would mix.
 */
export function rollSides(list, ties, rng) {
  const n = {};
  do { n.ally = rng.die(20); n.enemy = rng.die(20); } while (n.ally === n.enemy && !['heroes', 'foes'].includes(ties));
  for (const c of list) if (c.initBy !== 'dm') c.init = n[sideHere(c)];
}

/** What the side of somebody who walks in later rolled, or null when nobody of it is there. */
export const sideNumber = (list, c) => list.find((x) => x !== c && x.initBy !== 'dm' && x.init != null && sideHere(x) === sideHere(c))?.init ?? null;

/** What a tick on Flanking does to a melee attack at this table: { advantage, plus, words }, or null where it is not played. */
export function flankGives(rules) {
  const rule = settingsOf(rules, 'flanking');
  if (!rule?.on) return null;
  const plus = { plus2: 2, plus1: 1 }[rule.gives] || 0;
  return { advantage: !plus, plus, words: plus ? `+${plus}` : 'Advantage' };
}

const costs = (v) => (v === 'dis' ? { disadvantage: true } : { plus: -Number(String(v).slice(5)) || 0 });
/**
 * The other ticks on an attack: who ticks one says that it applies, for no map
 * is here. `gives(attack, rule)` is { advantage, disadvantage, plus }, or null
 * where it does nothing to that one. `once` is for one attack, and then gone.
 * An attack is { ranged, weapon, types: [damage], pb, swims }; `pb` is null for a foe.
 */
const TICKS = [
  { id: 'into-melee', on: (rules) => settingsOf(rules, 'into-melee'), name: 'Into a fight', hint: 'when a friend stands close to the foe you shoot at',
    gives: (a, rule) => (a.ranged ? costs(rule.costs) : null) },
  { id: 'called-shots', on: (rules) => settingsOf(rules, 'called-shots'), name: 'Called shot', once: true, hint: 'for one attack. Say what you aim at before you roll',
    gives: (a, rule) => costs(rule.costs) },
  { id: 'aim-first', on: (rules) => settingsOf(rules, 'aim-first'), name: 'I did not aim', hint: 'no Bonus Action went into this shot',
    gives: (a) => (a.ranged && a.weapon && a.pb ? { plus: -a.pb } : null) },
  { id: 'unseen', on: (rules) => settingsOf(rules, 'light'), name: 'I cannot see it', foe: 'It cannot see them', hint: 'you guess where it stands',
    gives: () => ({ disadvantage: true }) },
  { id: 'hidden', on: (rules) => settingsOf(rules, 'light'), name: 'It cannot see me', foe: 'They cannot see it', hint: 'it does not know where the blow comes from',
    gives: () => ({ advantage: true }) },
  { id: 'underwater', on: (rules) => settingsOf(rules, 'underwater'), name: 'Under water', hint: 'for shots, and for a melee weapon that does not pierce when you have no Swim Speed',
    gives: (a) => (a.weapon && (a.ranged || !(a.swims || a.types.includes('piercing'))) ? { disadvantage: true } : null) },
];
const giveWords = (g) => (g.plus ? `${g.plus > 0 ? '+' : ''}${g.plus}` : g.advantage ? 'Advantage' : 'Disadvantage');

/** The ticks this table plays that do something to one of these attacks: [{ id, name, foe, hint, once, words }]. */
export function ticksFor(rules, attacks) {
  return TICKS.flatMap((t) => {
    const rule = t.on(rules);
    const does = rule?.on ? attacks.map((a) => t.gives(a, rule)).find(Boolean) : null;
    return does ? [{ id: t.id, name: t.name, foe: t.foe || t.name, hint: t.hint, once: Boolean(t.once), words: giveWords(does) }] : [];
  });
}

/** What the ticked ones do to this attack together: { advantage, disadvantage, plus, ids, said: ["Called shot -5"] }, or null for nothing. */
export function tickedOn(rules, attack, ticked, { foe = false } = {}) {
  const out = { advantage: false, disadvantage: false, plus: 0, ids: [], said: [] };
  for (const t of TICKS) {
    const rule = ticked.has(t.id) ? t.on(rules) : null;
    const does = rule?.on ? t.gives(attack, rule) : null;
    if (!does) continue;
    out.advantage ||= Boolean(does.advantage);
    out.disadvantage ||= Boolean(does.disadvantage);
    out.plus += does.plus || 0;
    out.ids.push(t.id);
    out.said.push(`${(foe && t.foe) || t.name} (${giveWords(does)})`);
  }
  return out.ids.length ? out : null;
}
/** The names of what a hero ticked, from the ids a phone wrote down. Anything else in there is not read. */
export const tickNames = (ids) => TICKS.filter((t) => Array.isArray(ids) && ids.includes(t.id)).map((t) => t.name);

/**
 * One place earlier (-1) or later (+1). Whoever moves takes the number of
 * the one they pass, and everybody on that number is given a place by hand,
 * so the next sort leaves them where the DM put them. False at either end.
 */
export function moveInOrder(list, id, by) {
  const i = list.findIndex((c) => c.id === id);
  const j = i + (by < 0 ? -1 : 1);
  if (i < 0 || j < 0 || j >= list.length) return false;
  const mover = list[i];
  const passed = list[j];
  if (mover.init == null || passed.init == null) return false;
  list[i] = passed;
  list[j] = mover;
  mover.init = passed.init;
  mover.initBy = 'dm';
  let n = 0;
  for (const c of list) if (c.init === passed.init) c.ord = (n += 1);
  return true;
}

/* ------------------------------------------------------------------ */
/* the turn                                                            */
/* ------------------------------------------------------------------ */

/** No turn for a foe at 0 hit points. A hero there makes death saves. */
export const passes = (c) => c.kind !== 'pc' && !c.hpHidden && Number(c.hp) <= 0;
const passesFor = (c) => passes(c) || (c.hpHidden && c.band === 'down' && c.kind !== 'pc');

/** The place of whoever acts after `from`, or `from` when nobody else can. */
function placeAfter(list, from, by = 1) {
  const n = list.length;
  for (let k = 1; k <= n; k += 1) {
    const at = (((from + by * k) % n) + n) % n;
    if (!passesFor(list[at])) return at;
  }
  return from;
}

/**
 * Which turn it is, as text that is the same on every screen, or null when no
 * fight runs. Next moves it on; Back brings the earlier one back.
 */
export function turnKeyOf(fight) {
  const up = fight?.started && fight.fightId ? fight.combatants?.[fight.turn || 0] : null;
  return up ? `${fight.fightId}|${fight.round}|${up.id}` : null;
}

/** Who is up after the one who is up now, or null before the fight. */
export function nextUp(fight) {
  const list = fight?.combatants || [];
  if (!fight?.started || list.length < 2) return null;
  const at = placeAfter(list, fight.turn || 0);
  return at === (fight.turn || 0) ? null : list[at];
}

const newId = () => Math.random().toString(36).slice(2, 10);

/**
 * An effect with an end: { id, on, name, at, whose, turns, cond }. It ends
 * at the start or the end ('at') of the turn of `whose`, the `turns`-th time
 * that comes. With 'never' for `at` it is a name that stays until removed. `cond` says the name is a condition on the one it is `on`, to
 * be taken off them when it ends. `again` is the save that ends it before
 * that, asked at the end of their turns: { id, label, ability, dc, next }. No
 * player is sent it: redact_encounter in tools/table.py.
 */
export function addTimer(fight, { on, name, at = 'end', whose = on, turns = 1, cond = false, again = null }) {
  const timer = { id: `t${newId()}`, on, name: String(name).trim(), at: ['start', 'end', 'never'].includes(at) ? at : 'end',
    whose, turns: Math.max(1, Math.floor(Number(turns) || 1)), cond: Boolean(cond), ...(again ? { again } : {}) };
  // The same thing on the same one again starts over: it does not stack.
  fight.timers = [...(fight.timers || []).filter((t) => !(t.on === on && t.name === timer.name)), timer];
  return timer;
}

/**
 * The saves that are due now that the turn of `id` ends: [{ id, on, label,
 * ability, dc, timers, next }]. `ended` are the timers that ended with it: one
 * with a second failure (`next`) asks as it ends, any other while it lasts.
 */
export function savesDueAgain(fight, id, ended = []) {
  const out = [];
  const due = [...ended.filter((t) => t.again?.next), ...(fight.timers || []).filter((t) => t.again && !t.again.next)];
  for (const t of due) {
    if (t.on !== id) continue;
    const key = `${t.again.id}|${t.on}`;
    const one = out.find((x) => x.id === key);
    if (one) { one.timers.push(t.id); continue; }
    out.push({ id: key, on: t.on, label: t.again.label || t.name, ability: t.again.ability, dc: t.again.dc, timers: [t.id], next: t.again.next || null });
  }
  return out;
}

/** Take timers away without their ending: the condition was lifted by hand. */
export function dropTimers(fight, match) {
  fight.timers = (fight.timers || []).filter((t) => !match(t));
}

/**
 * Somebody left the fight. What was on them goes with them. What was counted
 * by their turns is counted by the turns of the one it is on instead: "until
 * the end of the lich's next turn" still ends, a round later at most.
 */
export function timersWithout(fight, id) {
  fight.timers = (fight.timers || []).filter((t) => t.on !== id)
    .map((t) => (t.whose === id ? { ...t, whose: t.on } : t));
}

/** Count down what this moment counts, and give back what ended. */
function expire(fight, at, whose) {
  const ended = [];
  fight.timers = (fight.timers || []).flatMap((t) => {
    if (t.at !== at || t.whose !== whose) return [t];
    if (t.turns > 1) return [{ ...t, turns: t.turns - 1 }];
    ended.push(t);
    return [];
  });
  for (const t of ended) {
    const c = t.cond && fight.combatants.find((x) => x.id === t.on);
    if (c) c.conditions = (c.conditions || []).filter((x) => x !== t.name);
  }
  return ended;
}

/**
 * When an effect ends, in the words the list of them uses. `up` is who is up
 * now: the end of their own turn that is under way is counted and is not
 * their "next".
 */
export function timerWords(t, nameOf, up = null) {
  if (t.at === 'never') return 'until removed';
  const name = nameOf(t.whose);
  const whose = name ? `${name}'s` : 'their';
  const more = t.turns - (t.at === 'end' && up === t.whose ? 1 : 0);
  if (more <= 0) return `until the end of ${whose} turn`;
  return more > 1 ? `for ${more} more of ${whose} turns` : `until the ${t.at} of ${whose} next turn`;
}

/**
 * The turn of `to` begins: what ends at its start ends, their legendary
 * actions and their reaction come back, and each thing they have that
 * recharges is rolled for. `had` is what stepBack() needs of before.
 */
function begin(fight, to, rng) {
  const had = { left: to.legendary?.left, reacted: Boolean(to.reacted) };
  const ended = expire(fight, 'start', to.id);
  let legendary = false;
  if (to.legendary && to.legendary.left < to.legendary.max) {
    to.legendary = { ...to.legendary, left: to.legendary.max };
    legendary = true;
  }
  if (to.reacted) delete to.reacted;
  const recharged = [];
  if (to.recharge?.some((r) => !r.ready)) {
    to.recharge = to.recharge.map((r) => {
      if (r.ready) return r;
      const roll = rng.die(6);
      recharged.push({ name: r.name, roll, ready: roll >= r.min });
      return { ...r, ready: roll >= r.min };
    });
  }
  return { ended, legendary, recharged, had };
}

/**
 * Next turn, as one step. In order: what ends at the end of this turn ends;
 * the marker moves on, past foes who are down, and round the end of the list
 * into a new round; then the turn of the one who is now up begins.
 *
 * Changes `fight` in place and answers what it did:
 *   { from, to, round, ended: [timer], recharged: [{ name, roll, ready }],
 *     legendary, undo }
 * `undo` given to stepBack() takes the step back.
 */
export function step(fight, { rng = defaultRng } = {}) {
  const list = fight.combatants || [];
  if (!list.length) return null;
  const from = list[fight.turn] || null;
  const was = fight.round;
  const ended = from ? expire(fight, 'end', from.id) : [];
  const at = placeAfter(list, fight.turn);
  const round = at <= fight.turn;
  fight.turn = at;
  if (round) fight.round += 1;

  const to = list[at];
  const began = begin(fight, to, rng);
  ended.push(...began.ended);
  const { legendary, recharged, had } = began;
  return { from, to, round, ended, recharged, legendary,
    undo: { from: from?.id ?? null, to: to.id, round: was, ended, recharged, legendary, had } };
}

/**
 * Take a step back, and nothing that was done since: a condition given, a
 * legendary action spent, a place changed by hand all stay. Answers the
 * effects that are on again.
 */
export function stepBack(fight, undo) {
  const list = fight.combatants || [];
  const at = list.findIndex((c) => c.id === undo.from);
  if (at >= 0) fight.turn = at;
  fight.round = undo.round;
  // What the step counted is to come again, also for an effect begun since.
  const now = (fight.timers || []).map((t) => ((t.at === 'end' && t.whose === undo.from)
    || (t.at === 'start' && t.whose === undo.to) ? { ...t, turns: t.turns + 1 } : t));
  const back = undo.ended.filter((t) => list.some((c) => c.id === t.on)
    && !now.some((x) => x.on === t.on && x.name === t.name));
  fight.timers = [...back, ...now];
  for (const t of back) {
    const c = t.cond && list.find((x) => x.id === t.on);
    if (c && !(c.conditions || []).includes(t.name)) c.conditions = [...(c.conditions || []), t.name];
  }
  const to = list.find((c) => c.id === undo.to);
  if (!to) return back;
  if (undo.legendary && to.legendary) {
    const spent = to.legendary.max - to.legendary.left;
    to.legendary = { ...to.legendary, left: Math.max(0, undo.had.left - spent) };
  }
  if (undo.had.reacted) to.reacted = true;
  const rolled = undo.recharged.filter((r) => r.ready).map((r) => r.name);
  if (rolled.length && to.recharge) {
    to.recharge = to.recharge.map((r) => (rolled.includes(r.name) ? { ...r, ready: false } : r));
  }
  return back;
}

/**
 * Somebody leaves the fight. The marker stays on whoever is up. When that is
 * the one who left, the next in the order is up and their turn begins, in a
 * new round when the list came round. Answers what that did, as step() does,
 * or null when nobody's turn began.
 */
export function leave(fight, id, { rng = defaultRng } = {}) {
  const at = fight.combatants.findIndex((c) => c.id === id);
  if (at < 0) return null;
  const up = fight.combatants[fight.turn]?.id ?? null;
  const list = fight.combatants.filter((c) => c.id !== id);
  fight.combatants = list;
  fight.timers = (fight.timers || []).filter((t) => t.on !== id);
  let did = null;
  if (up !== id || !fight.started || !list.length) {
    fight.turn = Math.max(0, list.findIndex((c) => c.id === up));
  } else {
    const next = placeAfter(list, at - 1);
    const to = list[next];
    fight.turn = to ? next : 0;
    if (to && !passesFor(to)) {
      const round = next < at;
      if (round) fight.round += 1;
      did = { from: null, to, round, ...begin(fight, to, rng) };
    }
  }
  timersWithout(fight, id);
  return did;
}

/** One turn back and nothing else: the marker, past foes who are down. */
export function markerBack(fight) {
  const list = fight.combatants || [];
  if (!list.length) return;
  const at = placeAfter(list, fight.turn, -1);
  if (at >= fight.turn) {
    if (fight.round <= 1) return;        // nobody was up before the first
    fight.round -= 1;
  }
  fight.turn = at;
}

/**
 * What the top of the fight says about a step, in plain lines. `still(t)` names
 * what else keeps the condition on them, if anything does.
 */
export function stepLines(did, nameOf = (id) => id, still = () => null) {
  const lines = [];
  for (const t of did.ended) {
    const by = t.cond && still(t);
    lines.push(by ? `${t.name} ends on ${nameOf(t.on)}, who still has it from ${by}` : `${t.name} ends on ${nameOf(t.on)}`);
  }
  if (did.legendary) lines.push(`${did.to.name} has its legendary actions back`);
  for (const r of did.recharged) {
    lines.push(r.ready ? `${r.name} is back (rolled ${r.roll})` : `${r.name} is not back yet (rolled ${r.roll})`);
  }
  return lines;
}

/* ------------------------------------------------------------------ */
/* a save, asked of many                                               */
/* ------------------------------------------------------------------ */

/**
 * What a condition does to a save: { fails } when it cannot be made at all,
 * { disadvantage } when it is harder. Strength and Dexterity only.
 */
export function saveEdge(conditions, ability) {
  const does = conditionRules(conditions);
  if ((ability === 'str' || ability === 'dex') && does.fails.length) return { fails: true };
  return ability === 'dex' && does.dexSave.length ? { disadvantage: true } : {};
}

/* ---------- what a foe is, and what it has ---------- */

const isPlant = (stat) => /^plant\b/i.test(stat?.type || '');
const isConstruct = (stat) => /^construct\b/i.test(stat?.type || '');
const isLarge = (stat) => /^(large|huge|gargantuan)\b/i.test(stat?.size || '');
/** Some blocks have the conditions with no ";" before them. */
const neverTires = (stat) => String(stat?.immunities || '').split(/[;,]/)
  .some((x) => x.trim().toLowerCase() === 'exhaustion');
const traitsOf = (stat) => (Array.isArray(stat?.traits) ? stat.traits : []).filter((t) => t?.name);
const has = (stat, start) => traitsOf(stat).some((t) => t.name.toLowerCase().startsWith(start.toLowerCase()));
/** At 0 hit points it is not over: the words of its own trait say when. */
const outlastsZero = (stat) => has(stat, 'Misty Escape') || traitsOf(stat).some((t) => /dies only if/i.test(t.text || ''));
/** What others laid on a row, `lain(row)` everywhere below. In the DM's fight it is `effects` by row. */
const nothing = () => null;
/** Its conditions, with those a spell put on it. */
const condsOf = (row, lain = nothing) => counted(row, lain(row)).conditions;
const idle = (row, lain) => conditionRules(condsOf(row, lain)).idle.length > 0;
const onSide = (row) => (row.side === 'ally' || row.kind === 'pc' ? 'ally' : 'enemy');
const itsOwn = (row) => row.stat || null;

/** Their text gives Advantage to whoever is being fought. */
const FOUGHT = new Set(['charm-monster', 'charm-person', 'dominate-beast', 'dominate-monster', 'dominate-person',
  'modify-memory']);
/**
 * Their text bends the save by something no stat block shows. The card shows
 * these words, the DM decides, and nothing is rolled until they ask for the die.
 */
export const BY_THE_DM = {
  enthrall: 'Any creature you or your companions are fighting automatically succeeds on this save.',
  'animal-messenger': 'If the target\'s Challenge Rating isn\'t 0, it automatically succeeds.',
  geas: 'The target automatically succeeds if it can\'t understand your command.',
  scrying: 'The save is modified by how well you know the target and the sort of physical connection you have to it.',
};

// Two sentences, read whole. A trait that says it in any other way changes no roll.
const BLOODIED = /^While Bloodied, (?:the )?(.+?) has Advantage on ([^.,]+)\.$/i;
const AURA = /^While in a 10-foot Emanation originating from (?:the )?(.+?), (?:the )?\1 and its allies have Advantage on ([^.,]+), provided (?:the )?\1 doesn['’]t have the Incapacitated condition\.$/i;
const bloodied = (row) => Number(row.hpMax) > 0 && Number(row.hp) * 2 <= Number(row.hpMax);
const auraOf = (stat) => traitsOf(stat).map((t) => ({ name: t.name, rolls: AURA.exec((t.text || '').trim())?.[2] }))
  .find((t) => t.rolls) || null;
/** Its aura, or null while it is down or cannot act. */
const auraHolds = (row, statOf, lain) => (Number(row.hp) > 0 && !idle(row, lain) ? auraOf(statOf(row)) : null);

/** Who has such an aura, and stands and is able: [{ id, name, side }]. */
export const auraKeepers = (rows, statOf = itsOwn, lain = nothing) => (rows || []).filter((c) => auraHolds(c, statOf, lain))
  .map((c) => ({ id: c.id, name: c.name, side: onSide(c) }));

/**
 * The traits of its own, or of one beside it, that give Advantage:
 * { attack: [name], save: [name] }. `inAura` are those the DM says stand
 * within 10 feet: the board has no scale. `ability` is which save.
 */
export function traitEdge(row, { rows = [], statOf = itsOwn, inAura = [], ability = null, lain = nothing } = {}) {
  const out = { attack: [], save: [] };
  const give = (name, rolls) => {
    const keys = readRolls(rolls) || [];
    if (keys.includes('attack') && !out.attack.includes(name)) out.attack.push(name);
    if ((keys.includes('save') || (ability && keys.includes(`save:${ability}`))) && !out.save.includes(name)) out.save.push(name);
  };
  for (const t of traitsOf(statOf(row))) {
    const rolls = BLOODIED.exec((t.text || '').trim())?.[2];
    if (rolls && bloodied(row)) give(t.name, rolls);
  }
  for (const c of rows.some((x) => x.id === row.id) ? rows : [row, ...rows]) {
    const near = c.id === row.id || ([...(inAura || [])].includes(row.id) && onSide(c) === onSide(row));
    const aura = near && auraHolds(c, statOf, lain);
    if (aura) give(aura.name, aura.rolls);
  }
  return out;
}

/**
 * How a foe rolls the save of this call: { fails?, passes?, waits?,
 * advantage?, disadvantage?, plus?, dice?, why: [text] }. `waits`: nothing is
 * rolled until the DM has said so. `plus` and `dice` are what others laid on
 * it (Bane, Bless), and their Advantage stands in one sum with the rest.
 */
export function foeEdge(row, call, { rows = [], statOf = itsOwn, lain = nothing } = {}) {
  const stat = statOf(row);
  const spell = call.from?.spellId || null;
  const conditions = condsOf(row, lain);
  const laid = bends(lain(row), 'save', `save:${call.ability}`);
  const base = saveEdge(conditions, call.ability);
  const out = {};
  const why = [];
  if (base.fails) { out.fails = true; why.push('cannot move'); }
  if (spell === 'blight' && isPlant(stat)) { out.fails = true; why.push('a Plant fails'); }
  if (!out.fails && spell === 'flesh-to-stone' && isConstruct(stat)) { out.passes = true; why.push('a Construct succeeds'); }
  if (!out.fails && spell === 'sleep' && neverTires(stat)) { out.passes = true; why.push('immune to Exhaustion'); }

  const up = [...traitEdge(row, { rows, statOf, inAura: call.inAura, ability: call.ability, lain }).save, ...laid.up];
  const down = [...laid.down];
  if (call.from) {
    if (has(stat, 'Magic Resistance')) up.push('Magic Resistance');
    if (FOUGHT.has(spell) && onSide(row) === 'enemy') up.push('being fought');
    if (spell === 'ensnaring-strike' && isLarge(stat)) up.push('Large or larger');
    if (spell === 'shatter' && isConstruct(stat)) down.push('a Construct');
    if (has(stat, 'Greater Magic Resistance')) { out.waits = true; why.push('Greater Magic Resistance: it succeeds by itself'); }
    if (BY_THE_DM[spell]) out.waits = true;
  }
  if (call.ability === 'dex') down.push(...conditionRules(conditions).dexSave);
  if (up.length && !down.length) out.advantage = true;
  if (down.length && !up.length) out.disadvantage = true;
  if (laid.mod) out.plus = laid.mod;
  if (laid.dice.length) out.dice = laid.dice;
  why.push(...up.map((n) => `Advantage, ${n}`), ...down.map((n) => `Disadvantage, ${n}`));
  return { ...out, why };
}

/** One save by its edge: the d20 with everything in it, and `why` in one line, "-3 Bane (1d4)" with it. */
export function rollEdge(edge, mod, rng = defaultRng) {
  const r = rollOwn({ mod: mod + (edge.plus || 0), advantage: edge.advantage, disadvantage: edge.disadvantage, dice: edge.dice }, {}, rng);
  return { ...r, why: [...(edge.why || []), addedWords(r.added).trim()].filter(Boolean).join('; ') };
}

/**
 * What the card names for one foe and does not do: [text]. A trait is named
 * as its stat block names it.
 */
export function leftToDm(row, call, { rows = [], statOf = itsOwn, lain = nothing } = {}) {
  const stat = statOf(row);
  const spell = call.from?.spellId || null;
  const out = [];
  for (const t of traitsOf(stat)) {
    if (/^(Legendary Resistance|Greater Magic Resistance|Misty Escape)/i.test(t.name) || /dies only if/i.test(t.text || '')
      || (!call.from && /^Magic Resistance/i.test(t.name))) out.push(t.name);
  }
  if (!stat && row.kind !== 'pc') {
    const said = { shatter: 'A Construct has Disadvantage', blight: 'A Plant fails', 'flesh-to-stone': 'A Construct succeeds',
      sleep: 'One immune to Exhaustion succeeds', 'ensnaring-strike': 'Large or larger has Advantage' }[spell];
    if (said) out.push(said);
  }
  const aura = !auraHolds(row, statOf, lain) && ![...(call.inAura || [])].includes(row.id)
    && rows.find((c) => c.id !== row.id && onSide(c) === onSide(row) && auraHolds(c, statOf, lain));
  if (aura) out.push(auraOf(statOf(aura)).name);
  return out;
}

/* ---------- a cast that asks ---------- */

const isWhole = (n, lo, hi) => Number.isInteger(n) && n >= lo && n <= hi;
const isSound = (ask) => Boolean(ask) && Object.hasOwn(ABILITY_NAMES, ask.save) && isWhole(ask.dc, 1, 40)
  && (ask.damage === undefined || Array.isArray(ask.damage));

/** Says of a cast whether its caster took it back since: nobody got it, and it cost nothing. */
export function takenBack(events) {
  const back = new Set((events || []).filter((ev) => ev?.type === 'journal' && typeof ev.payload?.back === 'string')
    .map((ev) => `${ev.characterId} ${ev.payload.back}`));
  return (ev) => Boolean(ev.payload?.act) && back.has(`${ev.characterId} ${ev.payload.act}`);
}

/** A cast made at most this long before the fight waits in it. */
export const EARLY_MS = 10 * 60 * 1000;
const EARLY_MOST = 20;

/**
 * The ids of the casts a fight that begins `now` takes with it. `heardAt` says
 * when the DM's own page heard each, by its own clock: a phone's may be wrong.
 */
export const earlyOf = (heardAt, now) => [...heardAt].filter(([, at]) => at >= now - EARLY_MS && at <= now)
  .map(([id]) => id).slice(-EARLY_MOST);

/**
 * One that is heard for the first time after Start still waits in the fight, when
 * the server had it before: it gave that one no fight, and it gives every later
 * one this. `saved` is when the table had the fight, or 0 while it does not.
 * A minute after that it is old news: the page had slept, or lost its connection.
 */
const LATE_MS = 60 * 1000;
export const hearsLate = (saved, now) => !saved || now - saved <= LATE_MS;
/** The ids a running fight has from before it, with those. */
export const withLate = (early, late) => [...new Set([...early, ...late])].slice(-EARLY_MOST);

/** The casts of this fight that ask for a save and are not being asked now. `early` in it has the ids of those from just before. */
function castsOf(events, fight) {
  if (!fight?.started || !fight.fightId) return [];
  const early = new Set(Array.isArray(fight.early) ? fight.early : []);
  const now = fight.call?.from?.event;
  const back = takenBack(events);
  // One used in a talk is seen to there.
  return (events || []).filter((ev) => ev?.type === 'spell_cast' && !back(ev) && !ev.payload?.talk
    && (ev.fightId ? ev.fightId === fight.fightId : early.has(ev.id))
    && typeof ev.id === 'string' && ev.id && ev.id !== now && isSound(ev.payload?.ask));
}
const spellOf = (ev) => ({ id: ev.id, characterId: ev.characterId || null, spell: String(ev.payload.spell || 'a spell').slice(0, 60),
  ...(ev.payload.feature === true ? { feature: true } : {}) });

/**
 * The casts of this fight that ask for a save and that the DM has not seen
 * to: [{ id, characterId, spell, ask, act, level }], oldest first, with `early` on one made
 * just before it. One that is being asked now is not among them, nor one whose
 * caster took it back since: nobody got that spell, and it cost nothing.
 */
export function openAsks(events, fight) {
  const done = new Set(fight?.asked || []);
  return castsOf(events, fight).filter((ev) => !done.has(ev.id))
    .map((ev) => ({ ...spellOf(ev), ask: ev.payload.ask, ...(typeof ev.payload.aim === 'string' ? { aim: ev.payload.aim } : {}), ...(typeof ev.payload.act === 'string' && ev.payload.act ? { act: ev.payload.act } : {}),
      ...(isWhole(ev.payload.level, 1, 9) ? { level: ev.payload.level } : {}), ...(ev.fightId ? {} : { early: true }) }));
}

/**
 * How the saves of those the DM has seen to ended: { [id]: { failed: [name],
 * names: [condition], has: [name], never: [name], away } }. `has` got the
 * conditions by the save, `never` cannot have them, and with `away` the DM
 * wants to read no more of it. Only of those in `asked`: it does not grow on.
 */
function endedNow(fight, event, done, asked) {
  const was = fight.casts?.[event];
  const names = new Set(was?.failed || []);
  // A hero who came back into the save may have been turned over since.
  for (const d of done) if (d.pass) names.delete(d.name); else names.add(d.name);
  return Object.fromEntries(Object.entries({ ...fight.casts, [event]: { ...was, failed: [...names] } }).filter(([id]) => asked.includes(id)));
}

/** The same once the conditions `names` of that save were put on: `done` is what putting them on said of each. */
export function putBy(casts, event, names, done) {
  const was = casts?.[event];
  if (!was) return casts;
  const add = (key, what) => [...new Set([...(was[key] || []), ...done.filter((d) => d.puts?.[what].length).map((d) => d.name)])];
  return { ...casts, [event]: { ...was, names, has: add('has', 'got'), never: add('never', 'never') } };
}

/**
 * Those the DM has seen to and that stand open on the caster's sheet, in
 * `toGive`: [{ id, characterId, spell, ended }]. `ended` is how their save did,
 * and is not there when none was asked. Not one the DM put away.
 */
export function owedCasts(events, fight, heroes) {
  const done = new Set(fight?.asked || []);
  const owes = (ev) => (heroes || []).find((h) => h.id === ev.characterId)?.toGive;
  const how = fight?.casts || {};
  return castsOf(events, fight).filter((ev) => done.has(ev.id) && ev.payload.act && !how[ev.id]?.away
    && [owes(ev) || []].flat().some((x) => x?.act === ev.payload.act))
    .map((ev) => ({ ...spellOf(ev), ...(how[ev.id] ? { ended: how[ev.id] } : {}) }));
}

/** One of those as what newCall() is asked with. */
export const callFrom = (open, { targets, inAura = [] }) => ({ ability: open.ask.save, dc: open.ask.dc,
  half: open.ask.half === true, label: open.spell, showDc: false, parts: open.ask.damage || [], targets, inAura,
  from: { event: open.id, spellId: open.ask.spellId || null, characterId: open.characterId } });

/* ---------- a hit a player rolled ---------- */

/** After this long nobody waits for it: it was put on by hand, or it missed. */
const HIT_KEEPS_MS = 10 * 60 * 1000;
const soundParts = (parts) => Array.isArray(parts) && parts.length > 0 && parts.length <= 12
  && parts.every((p) => isWhole(p?.amount, 0, 999) && (p.type === null || p.type === undefined || DAMAGE_TYPES.includes(p.type)));

/** One line for each kind: two dice of fire are one amount of fire. */
function byKind(parts) {
  const out = [];
  for (const { amount, type = null } of parts) {
    const same = out.find((p) => p.type === type);
    if (same) same.amount += amount; else out.push({ amount, type });
  }
  return out;
}

/**
 * What the players of this fight rolled to hit, or cast without a save, and
 * the DM has not seen to: [{ id, characterId, what, total, crit, parts }],
 * oldest first. `total` is null for one that rolls nothing: it never misses, or
 * with `ifHit` it goes with an attack and counts only if that one hit. `aim` is
 * the foe it was for, as far as anybody said, and `riders` the extra dice that
 * go with that very attack: [{ id, what, parts }]. Missed, they go with it. A natural 1 is not
 * among them: it missed whoever it was for. One that `waits` has its roll and no
 * damage yet: the player rolls that next (core/twostep.js).
 */
const FLANKS = ['Advantage', '+2', '+1'];
const RIDES_MS = 90 * 1000;      // as long as extra dice look for their attack: lastBlow in core/events.js
export function openHits(events, fight, now = Date.now()) {
  if (!fight?.started || !fight.fightId) return [];
  const done = new Set(fight.struck || []);
  const blows = fight.blows || {};
  const swung = (events || []).filter((ev) => ev?.type === 'attack' && ev.fightId === fight.fightId && ev.payload && !ev.payload.target);
  const back = takenBack(events);
  const out = [];
  const dealt = new Map((events || []).filter((ev) => ev?.type === 'attack_damage' && ev.payload).map((ev) => [`${ev.payload.of}:${ev.payload.at || 0}:${ev.characterId}`, ev.payload]));
  for (const ev of events || []) {
    const p = ev?.payload;
    if (!p || ev.fightId !== fight.fightId || typeof ev.id !== 'string' || !ev.id || !(now - Date.parse(ev.ts) < HIT_KEEPS_MS)) continue;
    const swing = ev.type === 'attack' && !p.target && p.hit !== false;
    const hits = swing ? [p] : ev.type === 'spell_cast' && Array.isArray(p.hits) && !back(ev) ? p.hits.slice(0, 20) : [];
    hits.forEach((hit, i) => {
      const id = swing ? ev.id : `${ev.id}:${i}`;
      const then = hit?.waits === true ? dealt.get(`${ev.id}:${swing ? 0 : i}:${ev.characterId}`) : null;
      const waits = hit?.waits === true && !then;
      const h = then ? { ...hit, parts: then.parts } : hit;
      if (done.has(id) || then?.missed || (!waits && !soundParts(h?.parts)) || (h.total !== null && !isWhole(h.total, -20, 99))) return;
      out.push({ id, at: ev.ts, characterId: ev.characterId || null, what: String((swing ? p.weapon : p.spell) || 'An attack').slice(0, 60),
        total: h.total, crit: h.crit === true, parts: waits ? [] : byKind(h.parts), ...(waits ? { waits: true } : {}), ...(h.ifHit === true ? { ifHit: true } : {}),
        ...(FLANKS.includes(p.flank) ? { flank: p.flank } : {}), ...(tickNames(p.ticks).length ? { ticks: tickNames(p.ticks) } : {}),
        ...(typeof p.aim === 'string' ? { aim: p.aim } : {}),
        ...(h.ifHit === true && typeof p.rides === 'string' ? { rides: p.rides } : {}) });
    });
  }
  const sorted = out.sort((a, b) => (a.at < b.at ? -1 : a.at > b.at ? 1 : 0));
  const rows = sorted.map(({ rides, ...hit }) => ({ rides, hit }));
  return rows.flatMap(({ rides, hit }) => {
    const on = rides && swung.find((ev) => ev.id === rides && (ev.characterId || null) === hit.characterId);
    if (!on) return [hit];
    const missed = (ev) => ev.payload.hit === false || blows[ev.id] === '';
    // A miss takes its dice with it, unless another swing of theirs about then may have been the one.
    if (missed(on)) {
      return swung.some((ev) => ev.characterId === on.characterId && !missed(ev) && Math.abs(Date.parse(ev.ts) - Date.parse(hit.at)) < RIDES_MS) ? [hit] : [];
    }
    if (blows[on.id]) { const { ifHit, ...sure } = hit; return [{ ...sure, aim: blows[on.id] }]; }
    const host = rows.find((r) => r.hit.id === on.id)?.hit;
    if (!host) return [hit];
    host.riders = [...(host.riders || []), { id: hit.id, what: hit.what, parts: hit.parts }];
    return [];
  });
}

/** What the phones were told of the rolls that wait: hit id -> { hit, on }. The last word counts, for the DM may say that it hits after all. */
export const toldHits = (events) => new Map((events || []).filter((ev) => ev?.type === 'hit_told' && typeof ev.payload?.of === 'string')
  .sort((a, b) => (a.ts < b.ts ? -1 : a.ts > b.ts ? 1 : 0)).map((ev) => [ev.payload.of, { hit: ev.payload.hit === true, on: ev.payload.on || null }]));

/* ---------- the call ---------- */

/**
 * One save for many: { id, ability, dc, label, showDc, damage, type, half,
 * targets: [combatant id], answers: { id: { total, nat, by, pass } } }.
 * `by` is who gave the answer: 'app' (rolled here), 'player' (their phone
 * rolled), 'hand' (real dice, typed) or 'dm' (decided, with no total).
 *
 * Given, it also keeps `parts` ([{ amount, type }], and `damage` is their
 * sum), `inAura`, and `from`, the cast that asks: { event, spellId,
 * characterId }, and `puts`, the conditions on whoever fails: { names, ends }.
 * `lays` is the effect whoever fails gets: { key, name, conds, act, by, level,
 * gave }, and `again` the one of savesDueAgain() this save is for. `cover` is
 * who has Half Cover from it, on the stage: 2 more on a Dexterity save. `deep` is who has Three-Quarters Cover, and 5 more.
 * None of these is ever sent to a player.
 */
export function newCall({ ability, dc, targets, label = '', showDc = false, damage = null, type = null, half = true,
  parts = null, inAura = null, from = null, puts = null, lays = null, again = null, naturals = false, cover = null, deep = null }) {
  const kinds = parts && parts.map((p) => ({ amount: Math.floor(Number(p?.amount)) || 0, type: p?.type || null }))
    .filter((p) => p.amount > 0);
  const n = kinds ? kinds.reduce((sum, p) => sum + p.amount, 0) : Math.floor(Number(damage));
  return { id: `s${newId()}`, ability, dc: Math.max(1, Math.min(40, Math.floor(Number(dc) || 10))),
    label: String(label || '').trim().slice(0, 60), showDc: Boolean(showDc),
    damage: Number.isFinite(n) && n > 0 ? n : null,
    type: (kinds ? kinds.length === 1 && kinds[0].type : type) || null, half: Boolean(half),
    targets: [...new Set(targets)], answers: {}, ...(naturals ? { naturals: true } : {}),
    ...(kinds ? { parts: kinds } : {}), ...(inAura ? { inAura: [...new Set(inAura)] } : {}), ...(from ? { from: { ...from } } : {}),
    ...(puts?.names?.length ? { puts: { names: [...new Set(puts.names)], ends: puts.ends || null, ...(puts.again ? { again: puts.again } : {}) } } : {}),
    ...(lays ? { lays } : {}), ...(again ? { again } : {}), ...(cover?.length && ability === 'dex' ? { cover: [...new Set(cover)] } : {}),
    ...(deep?.length && ability === 'dex' ? { deep: [...new Set(deep)] } : {}) };
}

/** A total came in. The first one stands: a second is not a second try. */
export function answerCall(call, id, { total, nat = null, by = 'app', faces = null, why = null }) {
  if (!call.targets.includes(id) || call.answers[id] || !Number.isFinite(total)) return false;
  // Half Cover is the app's to add: whoever rolled knew nothing of it, on a phone as with real dice.
  const more = call.deep?.includes(id) ? 5 : call.cover?.includes(id) ? 2 : 0;
  const sum = total + more;
  const words = [why, more === 5 ? 'Three-Quarters Cover +5' : more && 'Half Cover +2'].filter(Boolean).join(', ');
  call.answers[id] = { total: sum, nat, by, pass: makesIt({ total: sum, nat }, call.dc, call.naturals), ...(faces ? { faces } : {}), ...(words ? { why: words } : {}) };
  return true;
}

/** The DM says how it went, or turns an answer over. */
export function decideCall(call, id, pass) {
  if (!call.targets.includes(id)) return;
  call.answers[id] = { ...(call.answers[id] || { by: 'dm' }), pass: Boolean(pass) };
}

/**
 * Roll for everybody the app can roll for: `modOf(row)` gives the bonus, or
 * null for one whose save nobody knows. `edgeOf(row)` is foeEdge() in the
 * DM's fight. `lain(row)` is what others laid on it, where no edge says so.
 * Heroes are left to their players, and one that `waits` to the DM.
 */
export function rollCall(call, rows, modOf, rng = defaultRng, edgeOf = null, lain = nothing) {
  for (const c of rows) {
    if (!call.targets.includes(c.id) || call.answers[c.id] || c.kind === 'pc') continue;
    const edge = edgeOf ? edgeOf(c) : foeEdge(c, { ability: call.ability }, { statOf: () => null, lain });
    if (edge.waits) continue;
    if (edge.fails || edge.passes) {
      call.answers[c.id] = { by: 'dm', pass: !edge.fails, why: edge.why?.[0] || 'cannot move', ...(edgeOf ? { faces: [] } : {}) };
      continue;
    }
    const mod = modOf(c);
    if (mod === null || mod === undefined) continue;
    const r = rollEdge(edge, mod, rng);
    answerCall(call, c.id, { total: r.total, nat: r.nat, by: 'app', ...(edgeOf ? { faces: r.faces, why: r.why } : {}) });
  }
}

/** Which conditions this kind of creature never has: the words after the ";" in its immunities. */
export const neverHas = (stat) => (typeof stat?.immunities === 'string' ? stat.immunities : '').replace(/_/g, '')
  .split(';').slice(1).join(',').split(',').map((s) => s.trim().toLowerCase()).filter(Boolean);

/** Who has not answered yet. */
export const callWaiting = (call) => call.targets.filter((id) => !call.answers[id]);

/** What it does, by kind. One with no `parts` is one kind. */
const partsOf = (call) => (call.parts ? call.parts : call.damage ? [{ amount: call.damage, type: call.type }] : []);

/**
 * What the save leaves of each kind, before anybody's defences:
 * [{ amount, type }]. Each kind is halved by itself, rounded down.
 */
export function savedParts(call, id, { evades = false } = {}) {
  const pass = Boolean(call.answers[id]?.pass);
  const left = (n) => (evades ? (pass ? 0 : Math.floor(n / 2)) : !pass ? n : call.half ? Math.floor(n / 2) : 0);
  return partsOf(call).map((p) => ({ amount: left(p.amount), type: p.type }));
}

/** Does this save leave less to whoever has Evasion? */
const evadable = (call) => call.ability === 'dex' && Boolean(call.half);

/** A hero with Evasion, by their sheet as derive() has it. It does nothing while they are Incapacitated. */
export const heroEvades = (call, d) => evadable(call) && !d.condition.idle.length && d.features.some((f) => f.name === 'Evasion');

/** What each one takes: all of it, half of it or none. Null with no damage. */
export function callDamage(call, id, how = {}) {
  if (!call.damage || !call.answers[id]) return null;
  return savedParts(call, id, how).reduce((n, p) => n + p.amount, 0);
}

/**
 * Damage types only. The compendium writes defences as prose, "Poison,
 * Thunder; Exhaustion, Grappled": after the ";" come conditions.
 */
export function parseDefences(value) {
  if (!value) return [];
  if (Array.isArray(value)) return value.map((s) => String(s).toLowerCase());
  return String(value)
    .replace(/_/g, '')
    .split(';')[0]
    .split(',')
    .map((s) => s.trim().toLowerCase())
    .filter(Boolean);
}

/**
 * What each one who has answered takes, in the order of the fight:
 * [{ id, name, pass, amount, healed, stays, hp, temp, falls }]. It changes
 * nothing. `stays` is the save of Undead Fortitude, { dc, face, total, saved },
 * or null. `falls`: this blow brought it to 0, and no trait of its says that
 * is not the end.
 */
export function settleCall(call, rows, { statOf = itsOwn, rng = defaultRng, lain = nothing } = {}) {
  return (rows || []).filter((c) => call.targets.includes(c.id) && call.answers[c.id]).map((c) => {
    const stat = statOf(c);
    const own = (key) => (Array.isArray(c[key]) ? c[key] : parseDefences(stat?.[key]));
    // Its own defences, and what a spell gave it (Stoneskin).
    const on = counted({ ...c, resistances: own('resistances'), immunities: own('immunities') }, lain(c));
    const { stone } = conditionRules(on.conditions);
    const evades = evadable(call) && !idle(c, lain)
      && traitsOf(stat).some((t) => /^Evasion$/i.test(t.name));
    let amount = 0;
    let healed = 0;
    let radiant = false;
    const before = Number(c.hp) || 0;
    for (const p of savedParts(call, c.id, { evades })) {
      const type = String(p.type || 'untyped').toLowerCase();
      const absorbs = traitsOf(stat).some((t) => t.name.toLowerCase() === `${type} absorption`);
      const n = mitigate(p.amount, type, { resistances: stone ? [type] : on.resistances,
        vulnerabilities: own('vulnerabilities'), immunities: absorbs ? [] : on.immunities }).amount;
      // One that is at 0 already does not get up again by it.
      if (absorbs) { if (before > 0) healed += n; continue; }
      amount += n;
      if (type === 'radiant' && n > 0) radiant = true;
    }
    const had = Number(c.temp) || 0;
    const spared = Math.min(had, amount);
    let hp = Math.min(Number(c.hpMax) || before, Math.max(0, before - amount + spared + healed));
    let stays = null;
    if (before > 0 && hp === 0 && !radiant && has(stat, 'Undead Fortitude')) {
      const dc = 5 + amount;
      const r = rollEdge(foeEdge(c, { ability: 'con', inAura: call.inAura }, { rows, statOf, lain }), saveMod(stat, 'con') ?? 0, rng);
      stays = { dc, face: r.nat, total: r.total, saved: makesIt(r, dc, call.naturals) };
      if (stays.saved) hp = 1;
    }
    return { id: c.id, name: c.name, pass: call.answers[c.id].pass, amount, healed, stays, hp, temp: had - spared,
      falls: before > 0 && hp === 0 && !outlastsZero(stat) };
  });
}

/** How many casts the desk reads, and how many settled ones a fight remembers: with fewer, a settled one would wait again. */
export const ASKED_KEPT = 200;

/**
 * The other half: { fight, events }, the fight after `done` (what
 * settleCall() answered) and what the Story says of it. The fight given is
 * not touched. A row for which `linked` is true is a hero with a sheet: they
 * leave the call, and their hit points and their lines are the runner's.
 * `by` is the hero a blow counts for when no cast says whose it was.
 */
export function landCall(fight, done, { linked = () => false, by = null } = {}) {
  const call = fight.call || null;
  const events = [];
  const took = new Map((done || []).map((d) => [d.id, d]));
  const hero = call?.from ? call.from.characterId ?? null : by;
  const combatants = (fight.combatants || []).map((c) => {
    const d = took.get(c.id);
    if (!d || linked(c)) return c;
    let next = { ...c, hp: d.hp, temp: d.temp };
    const ours = onSide(c) === 'ally';
    const characterId = ours ? c.characterId || null : hero;
    const say = (type, payload) => events.push({ type, characterId, payload });
    if (d.amount > 0) say(ours ? 'damage_taken' : 'damage_dealt', { target: c.name, amount: d.amount, via: 'stage' });
    if (d.amount > 0 && c.concentrating) {
      // One blow, so one save for the sum of its kinds. At 0 there is none to make.
      const who = { concentration: c.concentrating, concentrationId: c.concentrationId, concentrationSaves: c.concentrationSaves };
      const ended = d.hp === 0 ? endConcentration(who, 'down') : null;
      const held = ended ? ended.hero : { ...oweSave(who, concentrationDc(d.amount)), concentrationLast: null };
      next = { ...next, concentrating: held.concentration || null, concentrationSaves: held.concentrationSaves || null,
        concentrationLast: held.concentrationLast || null,
        ...(c.concentrationId ? { concentrationId: held.concentrationId || null } : {}) };
      // The Story is about the heroes: what a foe lost is only on the DM's screen.
      if (ended && c.kind === 'pc') for (const e of ended.events) say(e.type, e.payload);
    }
    if (d.falls) say(ours ? 'downed' : 'kill', { name: c.name, target: c.name });
    return next;
  });
  if (!call || !took.size) return { fight: { ...fight, combatants }, events };
  const targets = call.targets.filter((id) => !took.has(id));
  const event = call.from?.event;
  const asked = event && [...(fight.asked || []).filter((id) => id !== event), event].slice(-ASKED_KEPT);
  return { events, fight: { ...fight, combatants, call: targets.length ? { ...call, targets } : null,
    ...(event ? { asked, casts: endedNow(fight, event, done, asked) } : {}) } };
}

/**
 * The heroes of `mine` who are asked and have not answered, in the fight as
 * a phone was sent it: [{ id, characterId, name }].
 */
export function askedOf(fight, mine) {
  const call = fight?.call;
  if (!call || !mine) return [];
  return (fight.combatants || []).filter((c) => c.kind === 'pc' && mine.has(c.characterId)
    && call.targets.includes(c.id) && !call.answers?.[c.id]);
}
