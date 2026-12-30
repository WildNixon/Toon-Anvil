/**
 * Which rolls a rule means, read from its own words: "Strength checks and
 * saves", "Athletics checks", "attack rolls".
 *
 * Every word has to be understood. "Saves against poison" depends on
 * something the app cannot see, so the answer is null and it stays a line on
 * the sheet for the player to remember. It is never a guess.
 */

import { ABILITIES, SKILLS } from './rules2024.js';

const LONG = { strength: 'str', dexterity: 'dex', constitution: 'con', intelligence: 'int', wisdom: 'wis', charisma: 'cha' };
const SUBJECTS = [...Object.keys(LONG), ...ABILITIES, ...Object.keys(SKILLS), 'ability', 'death', 'initiative'].join('|');
const WORDS = new RegExp(`^(?:(${SUBJECTS})\\b|(check)s?\\b|(sav)(?:es?|ing throws?)\\b`
  + '|((?:(?:melee|ranged) )?(?:weapon |spell )?)(?:attack rolls?|attacks?)\\b|(d20 tests)\\b)(?: rolls?\\b)?');
const NAMED = new RegExp(`\\b(${Object.keys(LONG).join('|')}) \\(([^)]*)\\)`, 'g');
const CLASS = /^(barbarian|bard|cleric|druid|fighter|monk|paladin|ranger|rogue|sorcerer|warlock|wizard) spell attack(?:s| rolls?)$/;
const heard = new Map();

/** The rolls as keys, such as ["check:str", "save:str"], or null when it is not certain. */
export function readRolls(words) {
  const said = String(words || '');
  if (!heard.has(said)) heard.set(said, read(said));
  return heard.get(said);
}

function read(said) {
  let left = said.toLowerCase().trim().replace(/[.]$/, '').replace(/^(on|to) /, '').replace(NAMED, '$2')
    .replace(/^(constitution )?sav(es?|ing throws?) (made |(that )?you make )?to (keep|maintain) (your )?concentration$/, 'concentration')
    .replace(/^concentration (checks?|sav(es?|ing throws?))$/, 'concentration');
  if (left === 'concentration') return [left];
  if (CLASS.test(left)) return [`attack:spell:${CLASS.exec(left)[1]}`];
  const keys = new Set();
  let who = [];       // what the next "checks" or "saves" is about
  let ended = false;  // it was said, so the next name starts afresh
  while (left) {
    left = left.replace(/^(?:[,/ ]|(?:and|or|all|any|your|of|the)\b)+/, '');
    if (!left) break;
    const m = WORDS.exec(left);
    if (!m) return null;
    left = left.slice(m[0].length);
    const [, name, check, save, attack, all] = m;
    if (name) {
      if (ended) { who = []; ended = false; }
      if (name === 'initiative') { keys.add(name); left = left.replace(/^ checks?/, ''); } else who.push(LONG[name] || name);
      continue;
    }
    if (all) { for (const k of ['check', 'save', 'attack']) keys.add(k); continue; }
    if (attack !== undefined && !check && !save) {
      // "Strength checks and attacks": whose attacks is not said.
      if (who.some((w) => w !== 'ability')) return null;
      keys.add(['attack', ...attack.trim().split(' ').filter(Boolean)].join(':'));
      who = [];
      continue;
    }
    const kind = check || 'save';
    if (!who.length) who = ['ability'];
    for (const w of who) {
      if (w === 'death' ? kind !== 'save' : w in SKILLS && kind !== 'check') return null;
      keys.add(w === 'ability' ? kind : w === 'death' ? w : `${kind}:${w}`);
    }
    ended = true;
  }
  // A bare "Stealth" may be all an older import kept of "Stealth checks in dim light".
  if (!ended && who.length) return null;
  return keys.size ? [...keys] : null;
}

/**
 * The rolls one rule speaks of. A rule that names a tool (`tool`, as Help with
 * a tool has it) is for the check made with that tool and for nothing else:
 * `check:tool:<slug>`. Its words are not read for that, so no sentence
 * somebody typed begins to change rolls.
 */
export const keysOf = (r) => (r.tool ? [`check:tool:${r.tool}`] : readRolls(r.on));

/**
 * Ask about one roll: `tiltsOf(advantages, disadvantages)("save", "save:dex")`
 * is {up, down}, the names of the rules that speak of any of these keys.
 */
export function tiltsOf(good, bad) {
  const sure = (list) => list.map((e) => ({ name: e.from || e.on, keys: e.when ? null : keysOf(e) })).filter((x) => x.keys);
  const [up, down] = [sure(good), sure(bad)];
  const names = (list, keys) => [...new Set(list.filter((x) => x.keys.some((k) => keys.includes(k))).map((x) => x.name))];
  return (...keys) => ({ up: names(up, keys), down: names(down, keys) });
}

/** The names of the rules among these that speak of any of these rolls. */
export const namesFor = (list, ...keys) => tiltsOf(list || [], [])(...keys).up;

/** What the card says of it. Which way each one pulls is said only when they pull both ways. */
export function tiltWords({ up = [], down = [] } = {}) {
  return up.length && down.length
    ? [...up.map((n) => `${n} (advantage)`), ...down.map((n) => `${n} (disadvantage)`)] : [...up, ...down];
}

/** One thing that slows a hero, as derive has it in `slowed`: "Carrying by steps: speed -20 feet, and ...". */
export const slowedSays = ({ why, n, harder }) => `${why}: speed ${-n} feet${harder ? ', and disadvantage on Strength, Dexterity and Constitution rolls' : ''}`;
