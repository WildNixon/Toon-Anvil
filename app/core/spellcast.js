/**
 * Casting, as the caster's own screen rolls it.
 *
 * resolveSpell() in app/sim/engine.js is the simulator's: it knows every target and
 * rolls their saves. At a table the DM knows the target, so this rolls what
 * the caster rolls (the attack, the damage, the healing) and names the save
 * and its DC for the DM.
 *
 * spell-mechanics.json was read out of the spells' text for the simulator,
 * which only needs it about right. A number on a player's screen is believed,
 * so what that file has wrong, or leaves out, is put right here; and a spell
 * whose dice come later, or on somebody else's turn, rolls nothing.
 *
 * Pure: nothing here shows or saves anything.
 */

import { tiltWords } from './tilts.js';
import { parse, roll } from './dice.js';
import { moreDice, pickSlot, resolveAttack, spellDice, useSlot } from './engine.js';
import { ofClass } from './rules2024.js';
import { castingFor, listedBy, natTriggers } from './heroacts.js';

/** Played from their text: nothing is rolled at the moment of casting. */
const LATER = new Set(['antipathy-sympathy', 'arcane-hand', 'conjure-celestial', 'conjure-elemental',
  'contact-other-plane', 'control-water', 'delayed-blast-fireball', 'dispel-evil-and-good',
  'dragon-s-breath', 'enlarge-reduce', 'faithful-hound', 'flame-blade', 'glyph-of-warding',
  'goodberry', 'holy-aura', 'mass-heal', 'power-word-heal', 'power-word-stun', 'prismatic-wall',
  'searing-smite', 'symbol']);

/** A save when it is cast, and any damage only later or only sometimes. */
const SAVE_ONLY = new Set(['bestow-curse', 'dream', 'earthquake', 'ensnaring-strike', 'geas',
  'phantasmal-force', 'prismatic-spray', 'web']);

const perSlot = (perLevel) => ({ kind: 'damage', perLevel });

/**
 * What the file has wrong. `also` is a second kind of damage in the same
 * blow, `then` a second roll, `upFlat` a plain number more for each slot
 * level, `note` what the player still has to remember.
 */
const PUT_RIGHT = {
  'acid-arrow': { upcast: perSlot('1d4'), note: (up) => `and ${2 + up}d4 acid at the end of its next turn` },
  'chain-lightning': { projectiles: null },
  'conjure-animals': { save: { ability: 'dex' } },
  // planSpell() has it by itself; this is for a copy.
  'divine-smite': { kind: 'damage', damage: '2d8', damageType: 'radiant', rider: null, auto: true, upcast: perSlot('1d8') },
  'false-life': { upFlat: 5 },
  'flame-strike': { upcast: perSlot('1d6'), also: { damage: '5d6', type: 'radiant', per: '1d6' } },
  heal: { upFlat: 10 },
  'heat-metal': { save: null, auto: true, note: () => 'a CON save, or it drops the thing' },
  heroism: { note: () => 'at the start of each of its turns' },
  'ice-knife': { then: { damage: '2d6', type: 'cold', per: '1d6', save: 'dex' } },
  'ice-storm': { also: { damage: '4d6', type: 'cold' } },
  'magic-missile': { auto: true },
  'meteor-swarm': { also: { damage: '20d6', type: 'bludgeoning' } },
  'sorcerous-burst': { note: () => 'each 8 rolls one more d8' },
  'storm-of-vengeance': { projectiles: null, halfOnSave: false },
  'vampiric-touch': { note: () => 'you regain half of it' },
  'vitriolic-sphere': { note: () => 'and 5d4 acid at the end of its next turn on a failed save' },
  'wall-of-ice': { upcast: perSlot('2d6') },
  'wall-of-thorns': { upcast: perSlot('1d8') },
};

/** What the file loses and the words say: half on a made save, and "... plus your spellcasting ability modifier". */
export const halfInWords = (text) => /\bhalf (as much damage|the initial damage)/i.test(text || '');
const modInWords = (text) => /\bdamage equal to [^.]*plus your spellcasting ability modifier/i.test(text || '');

/**
 * A spell of the book as planSpell() casts it, for whoever starts one of their
 * own from it: what is wrong is put right, and dice that are not rolled at the
 * casting are left out. `asks`: a save all the same. Null when it is played
 * from its text. A second roll (`then`) has no place in a made spell.
 */
export const putRight = (mech, spell) => {
  if (!mech || LATER.has(mech.id)) return null;
  const { note, then, ...more } = PUT_RIGHT[mech.id] || {};
  const m = { ...mech, ...more };
  if (SAVE_ONLY.has(m.id)) return { ...m, damage: null, kind: 'condition', asks: true };
  if (m.kind === 'damage' && !m.attackRoll && !m.save && !m.auto) return { ...m, damage: null };
  return { ...m, halfOnSave: more.halfOnSave ?? (Boolean(m.halfOnSave) || halfInWords(spell?.text)), addsMod: modInWords(spell?.text) };
};

/** Dice and a plain number as one: "2d4+4" and 5 are "2d4+9", "70" and 10 are "80". */
function sumOf(dice, more) {
  const { dice: groups, flat } = parse(dice);
  const n = flat + more;
  if (!groups.length) return String(n);
  return `${groups.map((g) => `${g.n}d${g.sides}`).join('+')}${n ? `${n > 0 ? '+' : ''}${n}` : ''}`;
}

/**
 * What a casting will roll at this slot, or null when it is played from its
 * text: {kind: 'attack' | 'save' | 'auto' | 'healing' | 'temp', dice, type,
 * times, toHit, advantage, disadvantage, tilt, save, dc, half, also, then, note}.
 */
export function planSpell(spell, mech, d, { slotLevel = spell.level } = {}) {
  // A smite cast once the hit is known. It has no attack roll and no save, so
  // the file, which was made for the simulator, leaves its dice out.
  if (spell.id === 'divine-smite') {
    return { name: spell.name, kind: 'auto', times: 1, dice: `${1 + slotLevel}d8`, type: 'radiant',
      note: "after a critical hit these dice count as the weapon's do; 1d8 more against a Fiend or an Undead" };
  }
  // What a made spell does was filled in by hand (spellwork.js): it is taken at its word.
  const made = mech?.source === 'made';
  if (!mech?.executable || (!made && LATER.has(mech.id))) return null;
  const right = (!made && PUT_RIGHT[mech.id]) || {};
  const m = { ...mech, ...right };
  const by = castingFor(d, spell);
  if (!by) return null;
  const { dice, healDice, projectiles, steps } = spellDice(spell, m, { slotLevel, casterLevel: d.level });
  const text = spell.text || '';
  const base = { name: spell.name, note: made ? m.leaves : right.note?.(steps) || '' };

  if (m.kind === 'healing') {
    const heals = healDice || m.tempHp;
    if (!heals) return null;
    return { ...base, kind: healDice ? 'healing' : 'temp', times: 1,
      dice: heals === 'mod' ? String(Math.max(0, by.mod))
        : sumOf(heals, (m.healingAddsMod ? by.mod : 0) + (m.upFlat || 0) * steps) };
  }

  const damage = (!made && SAVE_ONLY.has(m.id)) || m.kind !== 'damage' ? null : dice;
  const save = m.save ? { save: m.save.ability, dc: by.saveDc } : {};
  if (!damage) return m.save ? { ...base, kind: 'save', times: 1, dice: null, ...save } : null;
  const attack = Boolean(m.attackRoll);
  if (!attack && !m.save && !m.auto) return null;

  // "... plus your spellcasting ability modifier" is lost in the file, and
  // Agonizing Blast and Potent Spellcasting are the hero's, not the spell's.
  const own = (made ? m.addsMod : modInWords(text)) ? by.mod : 0;
  const bonus = (d.spellcasting?.damageBonuses || []).filter((b) => b.spell === spell.name
    || (spell.level === 0 && ofClass(spell, b.cantripsOf)))
    .reduce((n, b) => n + b.bonus, 0);
  const grown = (x) => (x.per ? moreDice(x.damage, x.per, steps) : x.damage);
  return { ...base, dice: sumOf(damage, (m.damageFlat || 0) + own + bonus),
    type: m.damageType || null, times: projectiles,
    ...(m.also ? { also: { dice: grown(m.also), type: m.also.type } } : {}),
    ...(attack ? { kind: 'attack', toHit: by.attackBonus,
      ...leanOf(by, m) }
      : m.save ? { kind: 'save', ...save,
        half: made ? m.halfOnSave : right.halfOnSave
          ?? (Boolean(m.halfOnSave) || halfInWords(text)) }
        : { kind: 'auto' }),
    ...(m.then ? { then: { name: spell.name, kind: 'save', times: 1, dice: grown(m.then),
      type: m.then.type, save: m.then.save, dc: by.saveDc, half: false, note: '' } } : {}) };
}

/** How its attack leans. `dice` in a plan is the damage, so what others add to the d20 has a name of its own. */
function leanOf(by, m) {
  const { dice, ...lean } = by.leans?.[m.attackRoll === 'melee' ? 'melee' : 'ranged'] || {};
  return { ...lean, dieMore: dice };
}

const saveWords = (p) => `${p.save.toUpperCase()} save DC ${p.dc}`;
const typeWords = (p) => (p.type ? `${p.type} damage` : 'damage of the type you choose');
/** "4 cold and 10 fire damage" of [{n, type}]. What has no type yet is said as one. */
const partWords = (parts) => {
  const typed = parts.filter((x) => x.type);
  const open = parts.filter((x) => !x.type);
  return [typed.length ? `${typed.map((x) => `${x.n} ${x.type}`).join(' and ')} damage` : '',
    open.length ? `${open.reduce((n, x) => n + x.n, 0)} ${typeWords({})}` : ''].filter(Boolean).join(' and ');
};

/** "10d6 fire, DEX save DC 15": what a choice of slots says beside each. */
export function planWords(p) {
  if (!p) return '';
  const dice = p.dice ? `${p.times > 1 ? `${p.times} x ` : ''}${p.dice}` : '';
  const also = p.also ? ` and ${p.also.dice}${p.also.type ? ` ${p.also.type}` : ''}` : '';
  if (p.kind === 'healing') return `heals ${dice}`;
  if (p.kind === 'temp') return `${dice} temporary hit points`;
  return [dice ? `${dice}${p.type ? ` ${p.type}` : ''}${also}` : '',
    p.save ? saveWords(p) : '', p.then ? `then ${planWords(p.then)}` : ''].filter(Boolean).join(', ');
}

/** What one attack roll of a plan is made of, as resolveAttack takes it. The forecast (forecast.js) starts here too. */
export const spellTerms = (p, d, { advantage = false, disadvantage = false, crits, rng } = {}) => [
  { name: p.name, attackBonus: p.toHit, damage: p.dice, damageBonus: 0, damageTypes: [p.type || 'chosen'] },
  { attackerName: d.name, crits, rng, dice: p.dieMore || [], extraDamage: p.also ? [p.also] : [],
    advantage: Boolean(advantage || p.advantage || d.condition?.attacksUp.length > 0),
    disadvantage: Boolean(disadvantage || p.disadvantage || d.condition?.attacks.length > 0) }];

/**
 * Roll a plan: what the screen shows and what the Story keeps.
 *
 * `rolls` is one entry for each thing rolled: {label, d20 | null, total,
 * faces, crit, extra, why}. `line` says it all in one sentence. `events` are
 * the ones an attack brings with it (a critical hit, a natural 1, homebrew);
 * the casting itself is the caller's to log, since a slot was paid for it.
 * `asked` is the damage that the save is for, [{amount, type}], one for each
 * kind, with a null type for one the player still has to choose. `hits` is what
 * lands with no save, one for each ray or dart: [{total, nat, crit, parts}],
 * with a null total for one that never misses.
 */
export function rollSpell(p, d, { advantage = false, disadvantage = false, crits, rng } = {}) {
  const rolls = [];
  const events = [];
  const told = [];
  const amounts = [];
  const asked = [];
  const hits = [];

  if (p.kind === 'attack') {
    for (let i = 1; i <= p.times; i += 1) {
      const res = resolveAttack(...spellTerms(p, d, { advantage, disadvantage, crits, rng }));
      amounts.push(res.total);
      // Each kind by itself: a foe may resist one of the two.
      if (!res.fumble) hits.push({ total: res.roll.total, nat: res.roll.nat, crit: res.crit,
        parts: res.damageParts.map((x, at) => ({ amount: x.amount, type: [p, p.also][at].type || null })) });
      rolls.push({ label: `${p.name}${p.times > 1 ? ` ${i} of ${p.times}` : ''} to hit`, d20: res.roll,
        total: res.roll.total, crit: res.crit, extra: res.fumble ? 'A miss'
          : `${p.also ? partWords(res.damageParts.map((x, at) => ({ n: x.amount, type: [p, p.also][at].type }))) : `${res.total} ${typeWords(p)}`}${res.hit === null ? ' if it hits' : ''}`,
        why: [p.note, tiltWords(p.tilt).join(', ')].filter(Boolean).join(' · ') });
      events.push(...res.events.filter((ev) => ev.type !== 'attack'));
      const set = natTriggers(d, res.roll.nat, rng);
      events.push(...set.events);
      told.push(...set.told);
    }
  } else if (!p.dice) {
    rolls.push({ label: p.name, d20: null, total: null, faces: [], extra: saveWords(p), why: p.note });
  } else {
    const parts = [];
    const faces = [];
    for (const x of [...Array(p.times).fill(p), ...(p.also ? [p.also] : [])]) {
      const r = roll(x.dice, { rng });
      parts.push({ n: Math.max(0, r.total), type: x.type });
      faces.push(...r.rolls.flatMap((g) => g.values));
    }
    const total = parts.reduce((n, x) => n + x.n, 0);
    for (const x of p.save ? parts : []) {
      const type = x.type || null;
      const same = asked.find((a) => a.type === type);
      if (same) same.amount += x.n; else asked.push({ amount: x.n, type });
    }
    amounts.push(total);
    if (p.kind === 'auto') {
      const [second] = p.also ? parts.slice(-1) : [];
      const each = second ? parts.slice(0, -1) : parts;
      hits.push(...each.map((x, i) => ({ total: null, nat: null, crit: false,
        parts: [x, ...(second && !i ? [second] : [])].map((y) => ({ amount: y.n, type: y.type || null })) })));
    }
    const what = p.kind === 'healing' ? 'healed' : p.kind === 'temp' ? 'temporary hit points' : typeWords(p);
    rolls.push({ label: p.save ? `${p.name}, ${saveWords(p)}` : p.name, d20: null, total, faces,
      extra: p.also ? partWords(parts) : what,
      why: [p.times > 1 ? parts.map((x) => x.n).join(' + ') : '',
        p.save ? (p.half ? 'half on a save' : 'none on a save') : '', p.note].filter(Boolean).join(' · ') });
  }

  let sum = amounts.reduce((n, x) => n + x, 0);
  let line = [!p.dice ? '' : p.also ? rolls.map((r) => r.extra).join(', ') : `${amounts.join(' and ')} ${
    p.kind === 'healing' ? 'healed' : p.kind === 'temp' ? 'temporary hit points' : typeWords(p)}`,
  p.save ? saveWords(p) : ''].filter(Boolean).join(', ');
  if (p.then) {
    const next = rollSpell(p.then, d, { rng });
    rolls.push(...next.rolls);
    line += `, then ${next.line}`;
    sum += next.sum;
    asked.push(...next.asked);
  }
  return { rolls, events, told, sum, line, asked, hits };
}

/** Does a bigger slot do anything? Then which one is the player's to say. */
const grows = (spell) => Boolean(spell.higherLevel || spell.how?.up);

/**
 * The slots a spell could be cast with: [{level, pact}], lowest first. `pact`
 * narrows it to one kind. A spell that a bigger slot does nothing for has one
 * answer, the lowest, and so has one whose kind of slot does not matter.
 */
export function slotChoices(sc, spell, pact = null) {
  const kinds = { ...sc, ...(pact === true ? { slots: [] } : {}), ...(pact === false ? { pact: null } : {}) };
  const first = pickSlot(kinds, spell.level);
  if (!first || !grows(spell)) return first ? [first] : [];
  const out = [];
  for (let level = spell.level; level <= 9; level += 1) {
    const slot = pickSlot(kinds, level);
    if (slot?.level === level) out.push(slot);
  }
  return out;
}

/**
 * How a spell from a class that pays with points is paid for: { pool, left,
 * most, die, cost(level) }, or null. It is a spell that the class gives them, or
 * one that they picked from its list. A spell with a pool of its own goes by that
 * one, and one that is free is free.
 */
export function pointsOf(d, spell) {
  const granted = (d.grantedSpells || []).find((s) => s.name === spell.name);
  if (!spell.level || granted?.pool || granted?.atWill) return null;
  const casters = (d.saveDcs || []).filter((x) => x.spells);
  // One that is on nobody's list is anybody's.
  const picked = Boolean(d.spellcasting?.prepared?.includes(spell.id));
  const points = casters.find((x) => x.points && ((granted && x.name === granted.className)
    || (picked && (listedBy(x, spell) || (!spell.classes?.length && !casters.some((y) => listedBy(y, spell)))))))?.points;
  const pool = points && d.resources.find((r) => r.name === points.pool);
  if (!pool) return null;
  const table = points.cost && typeof points.cost === 'object' ? points.cost : null;
  return { pool: pool.name, left: pool.current, most: points.most, die: pool.die || null,
    cost: (level) => (table ? Number(table[level]) || null : level) };
}

/** "1 point", "3 dice". */
export const pointWords = (by, n) => `${n} ${by.die ? (n === 1 ? 'die' : 'dice') : n === 1 ? 'point' : 'points'}`;

/** Why it cannot be cast with points at this level, or null when it can. */
export function pointsLack(d, spell, level = spell.level) {
  const by = pointsOf(d, spell);
  const n = by?.cost(level);
  if (!n) return 'It cannot be cast with points at that level';
  if (n > by.most) return `At your level a spell may take ${by.most} at most, and it costs ${n}`;
  return n > by.left ? `Not enough ${by.pool}: it costs ${n} and you have ${by.left}` : null;
}

/** The levels it could be cast at with points now: [{ level, n }], lowest first. One answer when more does nothing. */
export function pointChoices(d, spell) {
  const by = pointsOf(d, spell);
  const out = [];
  for (let level = spell.level; by && level <= (grows(spell) ? 9 : spell.level); level += 1) {
    if (!pointsLack(d, spell, level)) out.push({ level, n: by.cost(level) });
  }
  return out;
}

/**
 * What pays for this spell when nobody says: 'points' or 'slot', or null when neither can now. A hero of several
 * classes may have both, and then it is the way of the class whose numbers it is cast with, while that lasts.
 */
export function paidFirst(d, spell) {
  const by = pointsOf(d, spell);
  const points = Boolean(by) && pointChoices(d, spell).length > 0;
  const slot = Boolean(d.spellcasting) && (!by || d.spellcasting.prepared.includes(spell.id)) && Boolean(pickSlot(d.spellcasting, spell.level));
  if (points && slot) return castingFor(d, spell)?.points ? 'points' : 'slot';
  return points ? 'points' : slot ? 'slot' : null;
}

/**
 * Pay for a casting on the hero as they are now. `how` is {free}, {pool} for a
 * feature's own casting, which takes one, {pool, level} for points, {slot: {level, pact}} for the one that was picked, or
 * {pact} for the lowest that fits. {ritual} spends no slot and is always at the
 * spell's own level. Returns {patch, level} or {error}, and `n` when a pool paid.
 */
export function payFor(hero, d, spell, how = {}) {
  if (how.ritual) return { level: spell.level, patch: {} };
  // Paid for when it was readied (core/ready.js).
  if (how.held) return { level: how.level ?? spell.level, patch: {} };
  if (how.pool) {
    const left = d.resources.find((r) => r.name === how.pool)?.current || 0;
    const lack = how.level ? pointsLack(d, spell, how.level) : left < 1 ? `${how.pool} is used up` : null;
    if (lack) return { error: lack };
    const n = how.level ? pointsOf(d, spell).cost(how.level) : 1;
    return { level: how.level || spell.level, n, patch: { resourceState: { ...(hero.resourceState || {}), [how.pool]: left - n } } };
  }
  if (!spell.level || how.free) return { level: spell.level, patch: {} };
  const slot = how.slot || slotChoices(d.spellcasting, spell, how.pact ?? null)[0];
  if (!slot) return { error: 'No slot high enough is left' };
  const { error, events, ...patch } = useSlot(hero, d, slot.level, { pact: slot.pact });
  return error ? { error: 'That slot is spent already' } : { level: slot.level, patch };
}

/**
 * How Divine Smite could be paid for, each as {key, how, level, dice}: the
 * paladin's own free one first, then the slots. Empty when there is nothing
 * left to pay with, null for a hero who does not have it.
 */
export function smites(d) {
  const granted = (d.grantedSpells || []).find((s) => s.name === SMITE.name);
  if (!d.spellcasting || (!granted && !d.spellcasting.prepared.includes('divine-smite'))) return null;
  const dice = (level) => `${1 + level}d8`;
  const free = granted?.pool && d.resources.find((r) => r.name === granted.pool)?.current > 0
    ? [{ key: 'free', how: { pool: granted.pool }, level: 1, dice: dice(1) }] : [];
  return [...free, ...slotChoices(d.spellcasting, SMITE).map((slot) => ({
    key: `slot-${slot.level}`, how: { slot }, level: slot.level, dice: dice(slot.level) }))];
}

/** Paid for with a hit and rolled with it, so it needs no more than this. */
export const SMITE = { name: 'Divine Smite', level: 1, higherLevel: 'more dice' };
