/**
 * What a hero can do, as commands: one list for the three on the first screen of a
 * phone, for More, and for the pins. Pure: it reads the sheet and rolls nothing.
 *
 * A COMMAND is
 *   key    what a pin holds: "atk:Longsword", "spell:fire-bolt", "act:<feature>", "use:<pool>", "stance:rage"
 *   kind   'attack' | 'spell' | 'act' | 'use' | 'stance'
 *   name, time ('action' | 'bonus' | 'reaction' | '' for longer or not said)
 *   ways   how it can be paid for now: [{ how, level, words, left, most }], the first is the usual one
 *   off    why it cannot be done now, or null
 * and what it is made of: `atk`, `spell`, `action`, `pool`.
 *
 * The three: a pin keeps its place whatever happens to the others, also while it cannot
 * be used. An empty place is filled by what this hero mostly is, from what is written in
 * the book and never from what is left today, so nothing moves when a slot is spent.
 */

import { canRitual, ritualMinutes } from './casting.js';
import { average } from './dice.js';
import { gearLack } from './materials.js';
import { castingFor } from './heroacts.js';
import { pointChoices, pointsLack, pointsOf, pointWords, slotChoices } from './spellcast.js';

export const PLACES = 3;

const TIMES = [[/^bonus/i, 'bonus'], [/^reaction/i, 'reaction'], [/^action|^magic action/i, 'action']];
export const timeOf = (words) => TIMES.find(([is]) => is.test(words || ''))?.[1] || '';

/** "Cone, 15 feet" out of the spell's own words, or null when it names no area. */
export function areaOf(spell) {
  const text = spell.text || '';
  const line = /(\d+)[- ]f(?:oo|ee)t(?:-long)?,? (?:and )?(\d+)-f(?:oo|ee)t(?:-| )wide,? Line/i.exec(text) || /Line (\d+) feet long and (\d+) feet wide/i.exec(text);
  if (line) return `Line, ${line[1]} feet`;
  const round = /(\d+)-foot(-radius|-high|-tall)?[^.]{0,30}? (Cone|Cube|Cylinder|Emanation|Sphere|Square)\b/i.exec(text);
  if (round) return `${round[3][0].toUpperCase()}${round[3].slice(1).toLowerCase()}, ${round[1]} feet`;
  return null;
}

const slotsLeft = (sc, { level, pact }) => (pact ? { left: sc.pact.n - (sc.pact.used || 0), most: sc.pact.n }
  : { left: (sc.slots[level - 1] || 0) - (sc.slotState[level] || 0), most: sc.slots[level - 1] || 0 });

/** Every way this spell can be paid for now, the usual one first. A Ritual is a way too, and stands last. */
export function waysOf(d, spell) {
  if (!spell.level) return [{ how: {}, level: 0, words: '' }];
  const sc = d.spellcasting;
  const granted = (d.grantedSpells || []).find((s) => s.name === spell.name);
  const out = [];
  const pool = granted?.pool && d.resources.find((r) => r.name === granted.pool);
  if (granted?.atWill) return [{ how: { free: true }, level: spell.level, words: 'Free' }];
  if (pool?.current > 0) out.push({ how: { pool: pool.name }, level: spell.level, words: 'Free', left: pool.current, most: pool.max });
  const by = pointsOf(d, spell);
  const points = by ? pointChoices(d, spell).map(({ level, n }) => ({ how: { pool: by.pool, level }, level, words: `Level ${level}, ${pointWords(by, n)}` })) : [];
  // The way of the class it is cast as comes first.
  const first = Boolean(castingFor(d, spell)?.points);
  if (first) out.push(...points);
  if (sc && (!by || sc.prepared.includes(spell.id))) {
    const kinds = sc.pact && sc.slots.some(Boolean) ? [false, true] : [null];
    out.push(...kinds.flatMap((pact) => slotChoices(sc, spell, pact)).map((slot) => ({ how: { slot }, level: slot.level,
      words: `Level ${slot.level}${slot.pact ? ' pact' : ''}`, ...slotsLeft(sc, slot) })));
  }
  if (!first) out.push(...points);
  if (canRitual(d, spell)) out.push({ how: { ritual: true }, level: spell.level, words: `Ritual, ${ritualMinutes(spell)} minutes` });
  return out;
}

/** Why a spell with no way to pay for it cannot be cast. */
const lack = (d, spell) => (pointsOf(d, spell) && pointsLack(d, spell)) || 'No slot left';

/**
 * All of them. `spells` are the records of what this hero can cast. Attacks first, then
 * spells by level, then what the features give. Two of the same dagger are one command.
 */
export function commandsOf(d, spells = []) {
  const out = [];
  const seen = new Set();
  const add = (cmd) => { if (!seen.has(cmd.key)) { seen.add(cmd.key); out.push({ off: null, ways: [{ how: {}, level: 0, words: '' }], ...cmd }); } };
  const fists = (a) => Number(a.kind === 'unarmed');
  for (const atk of [...(d.attacks || [])].sort((a, b) => fists(a) - fists(b))) {
    add({ key: `atk:${atk.name}`, kind: 'attack', name: atk.name, time: 'action', atk });
  }
  for (const spell of [...spells].sort((a, b) => a.level - b.level || a.name.localeCompare(b.name))) {
    const ways = waysOf(d, spell);
    // A Ritual alone is no way to cast it now.
    const now = ways.some((w) => !w.how.ritual);
    const gear = gearLack(spell, d);
    add({ key: `spell:${spell.id}`, kind: 'spell', name: spell.name, time: timeOf(spell.castingTime), spell, ways, off: !now ? lack(d, spell) : gear?.shut ? gear.says : null });
  }
  for (const action of d.actions || []) {
    const pool = action.cost?.resource && d.resources.find((r) => r.name === action.cost.resource);
    add({ key: `act:${action.name}`, kind: 'act', name: action.name, time: timeOf(action.time || action.activation), action,
      off: pool && pool.current < action.cost.amount && !action.card?.again ? `${pool.name} is used up` : null });
  }
  const rage = (d.toggles || []).find((t) => t.key === 'rage');
  if (rage) {
    const on = (d.toggleState.rage ?? rage.default) === 'raging';
    const pool = d.resources.find((r) => r.name === 'Rage');
    add({ key: 'stance:rage', kind: 'stance', name: on ? 'End the Rage' : 'Rage', time: 'bonus', on, pool,
      off: on ? null : rage.blocked || ((pool?.current ?? 0) < 1 ? 'None left' : null) });
  }
  for (const pool of d.resources || []) {
    if (pool.name === 'Rage' || !(pool.gives || pool.die)) continue;
    add({ key: `use:${pool.name}`, kind: 'use', name: pool.name, time: 'bonus', pool, off: pool.current < 1 ? 'None left' : null });
  }
  return out;
}

/* ---------- the three ---------- */

const FULL = ['bard', 'cleric', 'druid', 'sorcerer', 'warlock', 'wizard'];
/** Is this hero mostly one who casts? By levels, and a hero of two halves is. */
export function castsMost(d) {
  const of = (d.classes || []).map((c) => [String(c.class || c.id || '').toLowerCase(), Number(c.level) || 0]);
  const all = of.reduce((n, [, l]) => n + l, 0);
  return Boolean(d.spellcasting) && of.filter(([id]) => FULL.includes(id)).reduce((n, [, l]) => n + l, 0) * 2 >= all && all > 0;
}

const mean = (atk) => { try { return average(atk.damage) + atk.damageBonus + atk.attackBonus / 2; } catch { return 0; } };
/** What the words of a spell say it is for. `does` is what planSpell() makes of it, when that is known. */
function useOf(spell, does) {
  const kind = does?.(spell);
  if (kind) return kind;
  if (/regains? (a number of )?Hit Points|regains Hit Points equal/i.test(spell.text || '')) return 'healing';
  return /\b\d+d\d+ (\w+ )?damage/i.test(spell.text || '') ? 'harm' : 'other';
}

/** What fills an empty place, the best first: by what this hero mostly is. */
export function byRole(d, all, does = null) {
  const weapons = all.filter((c) => c.kind === 'attack' && c.atk.kind !== 'unarmed').sort((a, b) => mean(b.atk) - mean(a.atk));
  const fists = all.filter((c) => c.kind === 'attack' && c.atk.kind === 'unarmed');
  // What takes a minute to cast is for no turn, and what answers something waits for it.
  const spells = all.filter((c) => c.kind === 'spell' && ['action', 'bonus'].includes(c.time));
  const of = (use, level) => spells.filter((c) => useOf(c.spell, does) === use && (level ? c.spell.level > 0 : !c.spell.level)).sort((a, b) => b.spell.level - a.spell.level);
  const harm = of('harm', true);
  const bolts = of('harm', false);
  const heals = of('healing', true);
  const quick = spells.filter((c) => c.spell.level && c.time === 'bonus');
  const own = all.filter((c) => ['stance', 'use', 'act'].includes(c.kind));
  const strikes = d.actions?.length && (d.classes || []).some((c) => String(c.class || '').toLowerCase() === 'monk') ? [...fists, ...weapons] : [...weapons, ...fists];
  const order = castsMost(d)
    ? [harm[0], bolts[0], heals[0], quick[0], harm[1], ...bolts, ...harm, weapons[0], ...spells]
    : [strikes[0], own.find((c) => c.kind === 'stance'), harm[0] || heals[0], quick[0], weapons[1], ...own, ...weapons, ...fists, ...spells];
  return [...new Set([...order.filter(Boolean), ...all])];
}

const tail = (key) => String(key).slice(String(key).indexOf(':') + 1).replace(/-/g, ' ');

/** The three places: [{ ...command, pinned }], or null for a place there is nothing for. */
export function threeOf(pins, d, all, does = null) {
  const by = new Map(all.map((c) => [c.key, c]));
  const kept = Array.from({ length: PLACES }, (_, i) => (typeof pins?.[i] === 'string' && pins[i]) || '');
  const rest = byRole(d, all, does).filter((c) => !kept.includes(c.key));
  return kept.map((key) => {
    if (!key) return rest.shift() || null;
    // Unprepared, put away, or lost: its place stays its place.
    const cmd = by.get(key) || { key, kind: 'gone', name: tail(key).replace(/^./, (x) => x.toUpperCase()), ways: [], time: '', off: 'Not ready now' };
    return { ...cmd, pinned: true };
  });
}

/** The pins after `key` is put in place `at` (0 to 2). It leaves the place it had, and `null` takes a pin out. */
export function pinAt(pins, at, key) {
  const next = Array.from({ length: PLACES }, (_, i) => { const was = (typeof pins?.[i] === 'string' && pins[i]) || ''; return key && was === key ? '' : was; });
  next[at] = key || '';
  while (next.length && !next.at(-1)) next.pop();
  return next;
}
