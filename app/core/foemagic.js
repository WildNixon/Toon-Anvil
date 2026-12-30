/**
 * What a monster may do only so often a day, and the spells it casts, read
 * out of its stat block; and what a spell's own words leave on whoever fails
 * its save.
 *
 * For the DM's desk, so no phone fetches it. Pure: nothing here shows, rolls
 * for the table or saves anything.
 */

import { ABILITY_NAMES, CONDITIONS, slug } from './rules2024.js';
import { roll } from './dice.js';
import { cryptoRng } from './rng.js';
import { EACH_TURN, readActions } from './fight.js';
import { askOf } from './casting.js';
import { planSpell, rollSpell } from './spellcast.js';
import { howItWorks } from './spellwork.js';

/* ---------- so often a day ---------- */

/** "3/Day, or 4/Day in Lair" is { max: 3, lair: 1 }: one more in its lair. Null: not counted by the day. */
export function perDay(note) {
  const m = /^(\d+)\/Day\b(?:,?\s*or\s+(\d+)\/Day in (?:its )?Lair)?/i.exec(note || '');
  if (!m) return null;
  return { max: Number(m[1]), lair: m[2] ? Math.max(0, Number(m[2]) - Number(m[1])) : 0 };
}

const RESIST = 'Legendary Resistance';
const traitName = (raw) => /^(.*?)\s*\(([^)]*)\)\s*$/.exec(raw || '') || [null, raw || '', ''];

/**
 * What it may do only so often a day, its spells aside: [{ key, name, max, lair }].
 * `key` is what the fight counts it under, in `used` on its row.
 */
export function dayUses(monster) {
  const traits = (monster?.traits || []).map((t) => traitName(t.name)).map(([, name, note]) => ({ name, note }));
  const out = [];
  for (const { name, note } of [...traits, ...readActions(monster)]) {
    const day = perDay(note);
    if (day && !out.some((x) => x.key === name)) out.push({ key: name, name, ...day });
  }
  return out;
}

/** How many are left of one of those: what was used is on the row, and one that was given back in its lair counts below nothing. */
export const usesLeft = (row, use) => use.max - (row?.used?.[use.key] || 0);

/** How its Legendary Resistance stands: { use, left }, or null for one that has none. */
export function resists(row, monster) {
  const use = dayUses(monster).find((x) => x.name === RESIST);
  return use ? { use, left: usesLeft(row, use) } : null;
}

/* ---------- its spells ---------- */

const LIST = /\*\*(?:At Will|(\d+)\/Day(?: Each)?):\*\*/gi;
/** "_Bless, Healing Word,_ or _Fireball_ (level 5 version)": [{ name, level }]. What is in the brackets is about the last before them. */
function namesIn(text) {
  const out = [];
  for (const m of text.matchAll(/_([^_]+)_(?:\s*\(([^)]*)\))?/g)) {
    const names = m[1].split(',').map((x) => x.trim()).filter(Boolean);
    const level = Number(/level (\d) version/i.exec(m[2] || '')?.[1]) || null;
    names.forEach((name, i) => out.push({ name, level: i === names.length - 1 ? level : null }));
  }
  return out;
}

/**
 * Every spell its actions name: [{ name, level, from, dc, hit, ability, use, recharge }].
 * `from` is the action, null for the list under Spellcasting, and `level` is
 * null for the spell's own. `use` is { key, name, max, lair } of one that is
 * counted by the day, and `recharge` the name of the action that has to come back.
 */
export function castsOf(monster) {
  const acts = readActions(monster).filter((a) => a.kind === 'other' && /\bcasts?\b/.test(a.text));
  const numbers = (text) => ({ dc: Number(/spell save DC (\d+)/i.exec(text)?.[1]) || null,
    hit: Number(/([+-]\d+) to hit with spell attacks/i.exec(text)?.[1]) || null,
    ability: Object.entries(ABILITY_NAMES).find(([, name]) => new RegExp(`using ${name} as the spell-?casting ability`, 'i').test(text))?.[0] || null });
  const main = acts.find((a) => new RegExp(LIST.source, 'i').test(a.text));
  const base = numbers(main?.text || '');
  const out = [];
  if (main) {
    const heads = [...main.text.matchAll(LIST)];
    heads.forEach((h, i) => {
      for (const s of namesIn(main.text.slice(h.index + h[0].length, heads[i + 1]?.index))) {
        out.push({ ...s, from: null, ...base, recharge: null,
          use: h[1] ? { key: `spell:${s.name}`, name: s.name, max: Number(h[1]), lair: 0 } : null });
      }
    });
  }
  for (const a of acts) {
    if (a === main) continue;
    // What it casts, and what it may cast in its place. The rest of the text is about what comes of it.
    const [first, second = ''] = a.text.slice(a.text.search(/\bcasts?\b/)).split(/(?<=\.)\s+/);
    const said = `${first} ${/\bcan replace\b/.test(second) ? second : ''}`;
    let names = namesIn(said);
    if (!names.length) {
      const m = /^casts?\s+(?:the\s+)?([A-Z][\w'’/ -]*?)(?:\s+spell)?(?:\s*\(level (\d) version\))?[,.]/.exec(said);
      if (m) names = [{ name: m[1], level: Number(m[2]) || null }];
    }
    const day = perDay(a.note);
    const own = numbers(a.text);
    for (const s of names.filter((x, i) => names.findIndex((y) => y.name === x.name) === i)) {
      // "uses Spellcasting to cast Fear" is a use of the one in the list.
      const listed = /\bSpellcasting to cast\b/.test(a.text) ? out.find((x) => !x.from && x.name === s.name)?.use : null;
      out.push({ ...s, from: a.name, dc: own.dc ?? base.dc, hit: own.hit ?? base.hit, ability: own.ability || base.ability,
        recharge: a.recharge ? a.name : null, use: day ? { key: a.name, name: a.name, ...day } : listed || null });
    }
  }
  return out;
}

/** The record of a spell a stat block names: "Long-strider" is Longstrider. */
const plainName = (name) => slug(name).replace(/-/g, '');
export const spellNamed = (name, spells) => (spells || []).find((s) => plainName(s.name) === plainName(name)) || null;

/**
 * What a press on that spell does: { kind, plan, ask } with kind 'attack',
 * 'sure' (it hits without a roll), 'save' or 'words'. `numbers` is
 * spell-mechanics.json's `mechanics`.
 */
export function workOf(one, monster, spell, numbers) {
  const level = Math.max(spell?.level || 0, one.level || 0);
  const by = { saveDc: one.dc, attackBonus: one.hit, mod: monster?.abilities?.[one.ability]?.mod ?? 0 };
  const d = { name: monster?.name, spellcasting: by };
  const mech = spell && howItWorks(spell, numbers);
  const plan = mech ? planSpell(spell, mech, d, { slotLevel: level }) : null;
  const words = { kind: 'words', level };
  if (plan?.kind === 'attack') return one.hit === null ? words : { kind: 'attack', level, plan };
  if (plan?.kind === 'auto' && plan.dice) return { kind: 'sure', level, plan };
  if (one.dc === null || !spell) return words;
  const asks = askOf(spell, mech, plan, null, { d });
  return asks ? { kind: 'save', level, plan: plan?.save ? plan : null, save: asks.save, dc: asks.dc, half: asks.half } : words;
}

/** The damage of a save spell of theirs, rolled once for everybody: [{ amount, type }]. */
export const damageOf = (work) => (work.plan?.dice ? rollSpell(work.plan, {}, { rng: cryptoRng('monster') }).asked : []);
/** What lands of one that needs no roll to hit, one for each dart. */
export const sureOf = (work) => Array.from({ length: work.plan.times }, () => [work.plan, work.plan.also].filter(Boolean)
  .map((p) => ({ type: p.type || 'untyped', amount: Math.max(0, roll(p.dice, { rng: cryptoRng('monster') }).total) })));

/* ---------- what a failed save leaves ---------- */

const COND = `(?:${CONDITIONS.filter((c) => c !== 'Exhaustion').join('|')})`;
const HAS = new RegExp(`\\bha(?:s|ve) the (${COND})(?: (and|or) (${COND}))? conditions?\\b([^.]*)`);
// Not at the casting, or it hangs on something the words say before: the DM's to say.
const NOT_BY_WORDS = new Set(['arcane-hand', 'conjure-elemental', 'contact-other-plane', 'divine-word', 'dream', 'holy-aura', 'prismatic-spray',
  'prismatic-wall', 'symbol', 'antipathy-sympathy', 'imprisonment', 'eyebite', 'calm-emotions', 'mind-spike', 'telekinesis', 'power-word-stun', 'command']);

// Where a second condition comes in another sentence ("While Charmed, the creature has the Incapacitated condition").
const AND_WITH = { 'hypnotic-pattern': 'Incapacitated', 'modify-memory': 'Incapacitated' };

/**
 * What its words put on whoever fails its save, as failureDoes() has it for a
 * monster: { names, ends, again }, or null. Of a choice it is the first.
 */
export function spellPuts(spell) {
  if (!spell || NOT_BY_WORDS.has(spell.id)) return null;
  // "... be transported to a harmless demiplane ... While there, the target has the Incapacitated condition."
  if (spell.id === 'banishment') return { names: ['Incapacitated'], ends: { at: 'end', whose: 'self', turns: 10 } };
  const text = String(spell.text || '').replace(/\s+/g, ' ');
  const at = text.search(/\bsaving throw\b/);
  if (at < 0) return null;
  // The sentence with the save in it, or the one that says what a failure does.
  const sentence = text.slice(at).split(/(?<=\.)\s/).find((s, i) => (i === 0 ? /\bsaving throw,? or\b/ : /^On a failed save,/).test(s));
  const m = HAS.exec(sentence || '');
  if (!m) return null;
  const turn = /^,? until the (start|end) of (your|its) next turn/.exec(m[4]);
  const minute = /^ for 1 minute\b/.test(m[4])
    || (/\b1 minute\b/i.test(spell.duration || '') && /\bfor the duration\b|\buntil the spell ends\b/.test(m[4]));
  // Three of them count together in Contagion and Flesh to Stone: the DM's to keep.
  const again = spell.id === 'sleep' ? { next: { names: ['Unconscious'], ends: { at: 'end', whose: 'self', turns: 10 } } }
    : EACH_TURN.test(text) && !/\bthree\b/.test(text) ? { next: null } : null;
  return { ...(again ? { again } : {}), names: [m[1], ...(m[2] === 'and' ? [m[3]] : []), ...(AND_WITH[spell.id] ? [AND_WITH[spell.id]] : [])], ends: turn ? { at: turn[1], whose: turn[2] === 'its' ? 'self' : 'source', turns: 1 }
    : minute ? { at: 'end', whose: 'self', turns: 10 } : null };
}
