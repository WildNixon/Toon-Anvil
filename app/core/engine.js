/**
 * The rules engine: combat resolution, rests, resources.
 *
 * This module exists because attack resolution was written twice - once in
 * sheet.js and once in combat.js - and the two copies had already drifted
 * apart. sheet.js selected roll-table entries with `Math.random() * length`
 * while combat.js rolled the actual die, so the same homebrew trigger behaved
 * differently depending on which screen you were looking at. Two copies of a
 * rule is one copy too many.
 *
 * Everything here is PURE: functions take state and an RNG, and return results
 * plus a list of events for the caller to log. No DOM, no storage, no toasts.
 * That is what lets the campaign emulator run the real engine headlessly
 * instead of grading a reimplementation of it. What only the emulator asks is
 * in app/sim/engine.js, so that no phone waits for it.
 */

import { d20, roll } from './dice.js';
import { defaultRng } from './rng.js';
import { atSteps, isExhaustion } from './rules2024.js';
import { poolsAfterRest } from './tablerules.js';

/* ------------------------------------------------------------------ */
/* attacks                                                             */
/* ------------------------------------------------------------------ */

/**
 * Resolve one attack.
 *
 * @param {object} attack   an entry from derived.attacks
 * @param {object} opts     {rng, target, advantage, disadvantage, critRange,
 *                           extraDamage:[{dice,type}], attackerName}
 * @returns {{roll, damage, hit, crit, fumble, total, events}}
 */
export function resolveAttack(attack, opts = {}) {
  const {
    rng = defaultRng, target = null, advantage = false, disadvantage = false,
    critRange = 20, extraDamage = [], attackerName = null, dice = [], crits,
  } = opts;

  const hitRoll = d20({
    mod: attack.attackBonus, advantage, disadvantage, critRange, rng, dice,
  });

  // A natural 20 always hits and a natural 1 always misses, regardless of AC.
  const targetAc = target?.ac ?? null;
  const hit = hitRoll.isCrit ? true
    : hitRoll.isFumble ? false
    : targetAc === null ? null
    : hitRoll.total >= targetAc;

  let damage = null;
  const damageParts = [];
  if (hit !== false) {
    const expr = `${attack.damage}${attack.damageBonus
      ? (attack.damageBonus >= 0 ? '+' : '') + attack.damageBonus : ''}`;
    damage = roll(expr, { crit: hitRoll.isCrit, crits, rng });
    damageParts.push({
      source: attack.name,
      // A weak arm can do nothing. It cannot heal: 1 - 2 is no damage.
      amount: Math.max(0, damage.total),
      type: attack.damageTypes?.[0] || 'bludgeoning',
    });
    for (const extra of extraDamage) {
      const r = roll(extra.dice, { crit: hitRoll.isCrit, crits, rng });
      damageParts.push({ source: extra.source || 'rider', amount: r.total, type: extra.type });
    }
  }

  const total = damageParts.reduce((n, p) => n + p.amount, 0);

  const events = [{
    type: 'attack',
    payload: {
      weapon: attack.name, attacker: attackerName, target: target?.name || null,
      total: hitRoll.total, nat: hitRoll.nat, ac: targetAc, hit,
      damage: total, damageType: attack.damageTypes?.[0] || null,
      crit: hitRoll.isCrit, advantage: hitRoll.advantage,
      disadvantage: hitRoll.disadvantage,
      // Kind by kind, for the DM's fight: fire and slashing are resisted apart.
      ...(damageParts.length ? { parts: damageParts.map(({ amount, type }) => ({ amount, type })) } : {}),
    },
  }];
  if (hitRoll.isCrit && hit) {
    events.push({ type: 'crit', payload: { weapon: attack.name, target: target?.name || null, damage: total } });
  }
  if (hitRoll.isFumble) {
    events.push({ type: 'fumble', payload: { on: attack.name } });
  }

  return {
    roll: hitRoll, damage, damageParts, total,
    hit, crit: hitRoll.isCrit, fumble: hitRoll.isFumble, events,
  };
}

/* ------------------------------------------------------------------ */
/* spells                                                              */
/* ------------------------------------------------------------------ */

/**
 * The dice of one casting: extra dice, or extra projectiles, for each slot
 * level above the spell's own, and a cantrip's by the caster's level when that
 * is given. The simulator does not give it.
 */
export function spellDice(spell, mech, { slotLevel = null, casterLevel = null } = {}) {
  const steps = (slotLevel && slotLevel > spell.level) ? slotLevel - spell.level : 0;
  let dice = mech.damage || null;
  let healDice = mech.healing || null;
  let projectiles = mech.projectiles || 1;

  if (steps && mech.upcast) {
    const { kind, perLevel } = mech.upcast;
    if (kind === 'damage' && dice) dice = moreDice(dice, perLevel, steps);
    if (kind === 'healing' && healDice) healDice = moreDice(healDice, perLevel, steps);
    if (kind === 'projectiles') projectiles += (Number(perLevel) || 1) * steps;
  }
  if (casterLevel && mech.beamsByLevel) {
    projectiles = atSteps(mech.beamsByLevel, casterLevel);
  } else if (casterLevel && spell.level === 0 && dice) {
    dice = (mech.cantripScaling || []).filter(([at]) => at <= casterLevel).at(-1)?.[1] || dice;
  }
  return { dice, healDice, projectiles, steps };
}

/** 8d6 and 1d6 more for each of 2 levels: 10d6, and 1d4+1 becomes 3d4+1. Other dice are left alone. */
export function moreDice(base, per, steps) {
  const m = /^(\d+)d(\d+)$/.exec(per);
  const b = /^(\d+)d(\d+)([+-]\d+)?$/.exec(base);
  if (!m || !b || m[2] !== b[2]) return base;
  return `${parseInt(b[1], 10) + parseInt(m[1], 10) * steps}d${b[2]}${b[3] || ''}`;
}

/* ------------------------------------------------------------------ */
/* damage, concentration, death                                        */
/* ------------------------------------------------------------------ */

/**
 * The thirteen damage types, in the order a list is scanned.
 *
 * Kept here beside mitigate(), the thing that consumes them, so a screen
 * offering a choice and the engine resolving it cannot drift apart on
 * spelling. Matching is case-insensitive but not fuzzy: "Fire " or "fire
 * damage" would silently never match a resistance, and silently is the
 * whole problem this list exists to avoid.
 */
export const DAMAGE_TYPES = [
  'acid', 'bludgeoning', 'cold', 'fire', 'force', 'lightning', 'necrotic',
  'piercing', 'poison', 'psychic', 'radiant', 'slashing', 'thunder',
];

/**
 * Resolve resistance / immunity / vulnerability for one damage instance.
 *
 * Order matters: immunity wins outright, then resistance halves, rounding
 * down, then vulnerability doubles. 25 points of a type that is both are 24,
 * not 25. (The order is the 2024 rulebook's; the bundled SRD text has each
 * rule and not their order.)
 *
 * Untyped damage (damageType null) is never mitigated - the simulator would
 * otherwise halve every attack for a character resistant to anything, which
 * is far worse than not modelling it at all.
 */
export function mitigate(amount, damageType, opts = {}) {
  const { resistances = [], immunities = [], vulnerabilities = [] } = opts;
  if (!damageType) return { amount, applied: null };
  const t = String(damageType).toLowerCase();
  const has = (list) => list.some((x) => String(x).toLowerCase() === t);

  if (has(immunities)) return { amount: 0, applied: 'immune' };
  let out = amount;
  let applied = null;
  if (has(resistances)) { out = Math.floor(out / 2); applied = 'resistant'; }
  if (has(vulnerabilities)) {
    out *= 2;
    applied = applied ? 'vulnerable+resistant' : 'vulnerable';
  }
  return { amount: out, applied };
}

/**
 * Apply damage or healing to a combatant-shaped object.
 * Returns a NEW state plus events - never mutates.
 */
export function applyDamage(state, delta, opts = {}) {
  const {
    source = null, damageType = null, name = null,
    resistances = [], immunities = [], vulnerabilities = [], parts = null,
  } = opts;
  const max = Number(state.hpMax ?? state.hp?.max ?? 0);
  let hp = Number(state.hp?.current ?? state.hp ?? 0);
  let temp = Number(state.temp ?? state.hp?.temp ?? 0);
  const before = hp;
  let taken = 0;
  const events = [];

  if (delta < 0) {
    // Resistance and immunity are applied HERE rather than by each caller.
    // derive() has always computed these lists, but nothing consumed them, so
    // every mapped resistance was inert - a homebrew could grant Resistance to
    // all damage and measure identically to one that granted nothing.
    // One blow of two kinds (`parts`: [{ amount, type }]) is resisted kind by
    // kind and lands at once: one save to concentrate, one failed death save.
    const each = (parts || [{ amount: -delta, type: damageType }])
      .map((p) => mitigate(p.amount, p.type, { resistances, immunities, vulnerabilities }));
    const mitigation = { amount: each.reduce((n, m) => n + m.amount, 0),
      applied: each.every((m) => m.applied === each[0].applied) ? each[0].applied : null };
    const incoming = mitigation.amount;
    taken = incoming;
    const absorbed = Math.min(temp, incoming);
    temp -= absorbed;
    hp = Math.max(0, hp - incoming + absorbed);
    events.push({
      type: 'damage_taken',
      payload: {
        target: name, amount: incoming, raw: -delta, absorbed, damageType,
        from: source, mitigation: mitigation.applied,
      },
    });
    if (before > 0 && hp === 0) events.push({ type: 'downed', payload: { name } });
  } else if (delta > 0) {
    hp = Math.min(max, hp + delta);
    events.push({ type: 'healed', payload: { target: name, amount: delta } });
  }

  const result = { hp, temp, downed: hp === 0 && before > 0, events };

  // The damage taken: after resistance, and before temporary hit points,
  // which do not spare you the save. An immune hero took none, so no save.
  if (taken > 0 && state.concentrating) {
    result.concentrationDc = concentrationDc(taken);
  }
  return result;
}

/** DC 10 or half the damage, whichever is higher, and never above 30. */
export const concentrationDc = (damage) => Math.min(30, Math.max(10, Math.floor(damage / 2)));

/* Concentration, on a hero's record: `concentration` is the spell,
 * `concentrationSaves` { on, due: [{ id, dc }] } what is still owed for it, and
 * `concentrationLast` how the last one ended. `concentrationId` is this one
 * casting, so that what others have from it ends and comes back with it. Answers: modes/combat/focus.js.
 * Each returns the changed copy, and the events to log. */
const newId = () => Math.random().toString(36).slice(2, 10);

/** The saves still to be made, oldest first. */
export const savesDue = ({ concentration, concentrationSaves: owed }) => (
  (concentration && owed?.on === concentration && owed.due) || []);

/** One more hit, one more save: the rules want one for each. */
export const oweSave = (who, dc) => ({ ...who,
  concentrationSaves: { on: who.concentration, due: [...savesDue(who), { id: newId(), dc }] } });

/** `why`: save, down, condition, dead, cast, changed or let go. */
export function endConcentration(who, why, more) {
  const spell = who.concentration;
  if (!spell) return { hero: who, events: [] };
  return {
    hero: { ...who, concentration: null, concentrationId: null, concentrationSaves: null,
      concentrationLast: { id: newId(), on: spell, why, due: savesDue(who), ...(who.concentrationId ? { held: who.concentrationId } : {}), ...more } },
    events: [{ type: 'concentration_broken', payload: { spell, why, ...more } }],
  };
}

/** Ends the one before it, also when it is the same. `level` is the slot, for whoever is given it later. */
export function startConcentration(who, spell, why = 'cast', level = null) {
  const { hero, events } = endConcentration(who, why, { to: spell });
  const id = newId();
  return { events, hero: { ...hero, concentration: spell, concentrationId: id, concentrationLast: null,
    ...(level ? { concentrationClock: { id, name: spell, level } } : {}) } };
}

/** The stances that are over once somebody can take no action, and how they stand then. */
export const NEEDS_YOU_AWAKE = { rage: 'calm', 'superior-defense': 'off', 'draconic-flight': 'off' };

/** Whoever drops, or can take no action, is no longer raging. From level 15 a barbarian is until Unconscious. */
export function dropStances(who, unconscious) {
  const persists = !unconscious && (who.classes || []).some((c) => String(c?.class).toLowerCase() === 'barbarian' && c.level >= 15);
  const over = Object.entries(NEEDS_YOU_AWAKE).filter(([key, rest]) => who.toggles?.[key] && who.toggles[key] !== rest
    && !(key === 'rage' && persists));
  return over.length ? { ...who, toggles: { ...who.toggles, ...Object.fromEntries(over) } } : who;
}

/** What a condition just gained does to concentration and stances. Exhaustion 6 is death. */
export function conditionEnds(who, condition) {
  if (/^(Incapacitated|Paralyzed|Petrified|Stunned|Unconscious)$/.test(condition)) {
    return endConcentration(dropStances(who, condition === 'Unconscious'), 'condition', { condition });
  }
  return isExhaustion(condition) && who.exhaustion >= 6 ? endConcentration(who, 'dead') : { hero: who, events: [] };
}

/** Temporary hit points do not add up: whoever has some keeps the higher. */
export function gainTemp(hero, amount) {
  const temp = Math.max(Number(hero.hp?.temp) || 0, Math.floor(Number(amount) || 0));
  return { ...hero, hp: { ...hero.hp, temp } };
}

/**
 * Exhaustion is a level, 0 to 6. Heroes from before that have the bare word
 * among their conditions, which counts as level 1; writing a level clears it.
 */
export function setExhaustion(hero, level) {
  return { ...hero, exhaustion: Math.max(0, Math.min(6, Math.floor(Number(level) || 0))),
    conditions: (hero.conditions || []).filter((c) => !isExhaustion(c)) };
}

/**
 * One death saving throw.
 * Returns the deltas to apply to {successes, failures} plus the outcome.
 * `mod` is what exhaustion takes off: a death save is a d20 test like any other.
 */
export function deathSave(rng = defaultRng, { mod = 0, advantage = false, disadvantage = false, twenty = 20, dice = [], dc = 10 } = {}) {
  const r = d20({ mod, advantage, disadvantage, rng, dice });
  let successes = 0;
  let failures = 0;
  let outcome;
  if (r.nat >= twenty) { outcome = 'revive'; }
  else if (r.nat === 1) { failures = 2; outcome = 'critical failure'; }
  else if (r.total >= dc) { successes = 1; outcome = 'success'; }
  else { failures = 1; outcome = 'failure'; }
  return {
    roll: r, successes, failures, outcome, dc,
    events: [{ type: 'death_save', payload: { roll: r.nat, result: outcome } }],
  };
}

/* ------------------------------------------------------------------ */
/* roll tables and triggers                                            */
/* ------------------------------------------------------------------ */

/**
 * Roll on a homebrew table.
 *
 * Rolls the DIE, not an index. This is the divergence that motivated the
 * module: picking `entries[floor(random()*length)]` is not the same thing as
 * rolling the die the table is written for, and it silently stops being
 * equivalent the moment a table has fewer entries than faces.
 */
export function rollOnTable(table, rng = defaultRng) {
  const faces = parseInt(String(table.die || '').replace(/^d/i, ''), 10)
    || table.entries.length;
  const n = rng.die(faces);
  const idx = Math.min(n, table.entries.length) - 1;
  const entry = table.entries[idx] || null;
  return {
    n, faces, entry,
    // A table with fewer entries than faces is a data problem worth surfacing
    // rather than silently clamping forever.
    short: table.entries.length < faces,
    events: [{
      type: 'homebrew_trigger',
      payload: {
        table: table.name, feature: table.from || table.name,
        rolled: n, result: entry?.text || null,
      },
    }],
  };
}

/**
 * Fire any homebrew nat-roll trigger matching this face.
 * This is what makes Fumble Into Fortune actually happen during play.
 */
export function fireTriggers(derived, nat, rng = defaultRng, { on = 'nat_roll' } = {}) {
  const fired = [];
  const events = [];
  for (const trig of derived.triggers || []) {
    if (trig.on !== on) continue;
    if (on === 'nat_roll' && !(trig.natRange || [1]).includes(nat)) continue;
    const table = (derived.rollTables || []).find((t) => t.name === trig.rollTable)
      || (derived.rollTables || [])[0];
    if (!table) {
      fired.push({ trigger: trig, table: null, result: null, unmapped: true });
      continue;
    }
    const rolled = rollOnTable({ ...table, from: trig.from }, rng);
    fired.push({ trigger: trig, table, ...rolled });
    events.push(...rolled.events);
  }
  return { fired, events };
}

/* ------------------------------------------------------------------ */
/* resources and rests                                                 */
/* ------------------------------------------------------------------ */

/** Spend from a pool. Returns {resourceState, events} or {error}. */
export function spendResource(character, derived, name, amount = 1) {
  const res = (derived.resources || []).find((r) => r.name === name);
  if (!res) return { error: `no resource "${name}"` };
  const current = character.resourceState?.[name] ?? res.max;
  if (current < amount) return { error: `not enough ${name}` };
  return {
    resourceState: { ...(character.resourceState || {}), [name]: current - amount },
    events: [{ type: 'resource_spent', payload: { resource: name, amount } }],
  };
}

/** Pact Magic slots still unspent. They are all one level: `pact.lvl`. */
export function pactLeft(spellcasting) {
  const pact = spellcasting?.pact;
  return pact ? Math.max(0, pact.n - (pact.used || 0)) : 0;
}

/**
 * Consume a spell slot. Returns {slotState, events}, {pactUsed, events} for a
 * Pact Magic slot, or {error}. Spread the state onto the character either way.
 *
 * `pact` says which kind: true or false when somebody chose, and left out it
 * is an ordinary slot if there is one of that level, else a pact slot big
 * enough. A warlock with another caster class has both kinds, and either
 * casts either class's spells.
 */
export function useSlot(character, derived, level, { pact = null } = {}) {
  const sc = derived.spellcasting;
  const max = sc?.slots?.[level - 1] || 0;
  const used = character.slotState?.[level] || 0;
  if (pact !== true && used < max) {
    return {
      slotState: { ...(character.slotState || {}), [level]: used + 1 },
      events: [],
    };
  }
  if (pact !== false && pactLeft(sc) > 0 && sc.pact.lvl >= level) {
    return { pactUsed: (sc.pact.used || 0) + 1, events: [] };
  }
  return { error: pact ? 'no Pact Magic slots left' : `no level ${level} slots left` };
}

/**
 * The slot a spell of this level would be cast with: {level, pact}, or null.
 *
 * This is the upcast rule: a level 1 spell with no level 1 slots left is
 * cast from a level 2 slot. It lives here because two callers need it and
 * they need the SAME answer - the sheet asks "may I offer this spell" when
 * drawing the act bar, and casting asks "which slot do I spend". Written
 * twice they drift, and the shape of that drift is a button whose only job
 * is to answer "no slot high enough is left".
 *
 * The lowest slot that will do, of either kind. On a tie the pact slot goes
 * first, because it is the one a short rest brings back.
 *
 * Reads slotState off `spellcasting` rather than the character, because the
 * act bar has a derived object and the cast path has both; derive() keeps
 * the two in step.
 */
export function pickSlot(spellcasting, level) {
  if (!spellcasting || !level) return null;
  const slots = spellcasting.slots || [];
  const used = spellcasting.slotState || {};
  let plain = null;
  for (let i = level; i <= slots.length && plain === null; i += 1) {
    if ((slots[i - 1] || 0) - (used[i] || 0) > 0) plain = i;
  }
  const pact = pactLeft(spellcasting) > 0 && spellcasting.pact.lvl >= level
    ? spellcasting.pact.lvl : null;
  if (pact !== null && (plain === null || pact <= plain)) return { level: pact, pact: true };
  return plain === null ? null : { level: plain, pact: false };
}

/** Just the level of that slot, or null. */
export function slotForSpell(spellcasting, level) {
  return pickSlot(spellcasting, level)?.level ?? null;
}

/**
 * Use a feature whose whole point is getting something back: Magical Cunning,
 * Arcane Recovery, Sorcerous Restoration. Returns {patch, back, events} or
 * {error}; with nothing to get back it costs nothing.
 *
 * Recovered slots are taken from the highest that fits downwards, none above
 * level 5, which is the most the rule can give.
 */
export function useRecovery(character, derived, name) {
  const res = (derived.resources || []).find((r) => r.name === name);
  const gives = res?.gives;
  if (!gives) return { error: `${name} gives nothing back` };
  if (res.current < 1) return { error: `${name} is spent until a ${res.recharge} rest` };
  const patch = {};
  let back = '';
  const pact = derived.spellcasting?.pact;
  if (gives.pact && pact) {
    const n = Math.min(pact.used, gives.pact === 'all' ? pact.n : Math.ceil(pact.n / 2));
    if (n) {
      patch.pactUsed = pact.used - n;
      back = `${n} Pact Magic slot${n > 1 ? 's' : ''}`;
    }
  } else if (gives.slots) {
    const slotState = { ...(character.slotState || {}) };
    const got = [];
    let left = gives.amount;
    for (let lvl = Math.min(5, left); lvl >= 1; lvl = Math.min(lvl - 1, left)) {
      while (left >= lvl && (slotState[lvl] || 0) > 0) {
        slotState[lvl] -= 1;
        left -= lvl;
        got.push(lvl);
      }
    }
    if (got.length) {
      patch.slotState = slotState;
      back = `slot${got.length > 1 ? 's' : ''} of level ${got.join(', ')}`;
    }
  } else if (gives.pool) {
    const pool = derived.resources.find((r) => r.name === gives.pool);
    const n = pool ? Math.min(gives.amount, pool.max - pool.current) : 0;
    if (n > 0) {
      patch.resourceState = { [pool.name]: pool.current + n };
      back = `${n} ${pool.name}`;
    }
  }
  if (!back) return { error: 'nothing spent to get back' };
  patch.resourceState = { ...(character.resourceState || {}), ...patch.resourceState,
    [name]: res.current - 1 };
  return { patch, back,
    events: [{ type: 'resource_spent', payload: { resource: name, amount: 1 } }] };
}

/**
 * Death saves belong to being at 0 hit points. Above it the slate is clean.
 *
 * Only a long rest used to wipe them, so a hero healed off the floor kept
 * the failures and began the next fight part-way to dead (FIGHT-4). Every
 * save of a character passes through here, so no way of healing - a potion,
 * a hit die, an HP override - has to remember the rule for itself. Returns
 * the same object when there is nothing to settle.
 */
export function settleDeathSaves(character) {
  const ds = character?.deathSaves;
  if (!(Number(character?.hp?.current) > 0)) return character;
  if (!ds || (!ds.successes && !ds.failures)) return character;
  const deathSaves = upAgain(ds);
  return !ds.successes && ds.failures === deathSaves.failures ? character : { ...character, deathSaves };
}

/** Does this table keep failures past the first hit point? `rule` is settingsOf(rules, 'dying'). */
export const keeps = (rule) => ['short', 'long'].includes(rule?.keep);

/**
 * The death saves of somebody who has hit points again. A table can keep the
 * failures until a rest: whoever put them down wrote `keep` beside them ('short'
 * or 'long'). Who had failed three was dead, and is raised with a clean slate.
 * Twin: up_again() in tools/giving.py.
 */
export function upAgain(ds) {
  return ds?.keep && ds.failures > 0 && ds.failures < 3 ? { successes: 0, failures: ds.failures, keep: ds.keep } : { successes: 0, failures: 0 };
}

const perDie = (die, con) => Math.max(1, (die + 1) / 2 + con);

/**
 * How many Hit Dice a short rest would sensibly spend, as {classId: n}: the
 * biggest dice first, until another would mostly be wasted.
 */
export function suggestHitDice(derived) {
  let missing = derived.hp.max - derived.hp.current;
  const out = {};
  for (const p of (derived.hitDice?.pools || []).filter((x) => x.die).sort((a, b) => b.die - a.die)) {
    const gain = perDie(p.die, derived.mods?.con || 0);
    while ((out[p.class] || 0) < p.left && missing >= gain / 2) {
      out[p.class] = (out[p.class] || 0) + 1;
      missing -= gain;
    }
  }
  return out;
}

/** Hit Dice off the pools: { spent: { class: how many are gone }, rolled: [{ class, die, face, gain }] }. */
function rollHitDice(pools, derived, { dice = null, any = 0, rng }) {
  const spent = {};
  const rolled = [];
  let some = any;
  for (const p of [...pools].sort((a, b) => b.die - a.die)) {
    // A die nobody knows, of a class that is not here, is not spent.
    const n = p.die ? Math.max(0, Math.min(p.left, Math.floor(dice ? Number(dice[p.class]) || 0 : some))) : 0;
    if (!dice) some -= n;
    spent[p.class] = p.max - p.left + n;
    for (let i = 0; i < n; i += 1) {
      const face = rng.die(p.die);
      rolled.push({ class: p.class, die: p.die, face, gain: Math.max(1, face + (derived.mods?.con || 0)) });
    }
  }
  return { spent, rolled };
}

/**
 * The Hit Dice after a long rest, before any is spent at it. `rest` is the rule
 * of the table (settingsOf(rules, 'rests')). Half is half of all they have,
 * rounded down and at least 1, and the largest come back first.
 */
export function nightDice(derived, rest) {
  const pools = [...(derived.hitDice?.pools || [])].sort((a, b) => b.die - a.die);
  let back = rest?.hitDice === 'none' ? 0 : rest?.hitDice === 'half'
    ? Math.max(1, Math.floor(pools.reduce((n, p) => n + p.max, 0) / 2)) : Infinity;
  return pools.map((p) => {
    const n = Math.min(back, p.max - p.left);
    back -= n;
    return { ...p, left: p.left + n };
  });
}

const NO_REST = 'Nobody can rest at 0 hit points. Get them back to 1 first.';
const cannotRest = () => ({ error: NO_REST, patch: {}, healed: 0, rolled: [], events: [] });

/**
 * Short rest: refresh short-recharge resources only, and spend Hit Dice.
 *
 * `dice` says how many of each class, {fighter: 2, wizard: 1}; `spendHitDice`
 * is a plain number for a caller that does not mind which, biggest first.
 * What is spent is kept by class in hitDice.spent, so a new level brings its
 * new die unspent. Returns {patch, healed, rolled, events}, or an error at 0
 * hit points.
 */
export function shortRest(character, derived, { dice = null, spendHitDice = 0, rng = defaultRng, over = [], spellOver = false } = {}) {
  if (!(derived.hp.current > 0)) return cannotRest();
  const resourceState = { ...(character.resourceState || {}) };
  for (const r of derived.resources || []) {
    // Rage, Channel Divinity, Wild Shape and Second Wind give back one use,
    // not all of them.
    if (r.shortRest) {
      if (r.current < r.max) resourceState[r.name] = Math.min(r.max, r.current + r.shortRest);
    } else if (r.recharge === 'short') delete resourceState[r.name];
  }
  for (const p of derived.tablePools || []) if (p.back === 'short') delete resourceState[p.key];

  const pools = derived.hitDice?.pools || [];
  const { spent, rolled } = rollHitDice(pools, derived, { dice, any: spendHitDice, rng });
  const passed = whatPasses(character, derived, over);
  const ended = spellOver ? endConcentration(character, 'rest') : null;
  const hp = Math.min(derived.hp.max, derived.hp.current + rolled.reduce((n, x) => n + x.gain, 0));
  const healed = hp - derived.hp.current;

  return {
    patch: {
      resourceState,
      hp: { ...character.hp, current: hp },
      hitDice: { ...(character.hitDice || {}), ...(pools[0]?.die ? { die: pools[0].die } : {}), spent,
        remaining: pools.reduce((n, p) => n + p.left, 0) - rolled.length },
      ...(derived.spellcasting?.pact ? { pactUsed: 0 } : {}),
      ...(derived.shortRestEasesExhaustion && derived.exhaustion
        ? easeExhaustion(character, derived) : {}),
      ...(character.deathSaves?.keep === 'short' ? { deathSaves: { successes: 0, failures: 0 } } : {}),
      ...passed.patch,
      ...(ended?.events.length ? { concentration: null, concentrationId: null, concentrationSaves: null, concentrationLast: null } : {}),
    },
    healed,
    rolled,
    events: [{ type: 'rest_short', payload: { healed, hitDiceSpent: rolled.length } },
      ...passed.events, ...(ended?.events || [])],
  };
}

/**
 * What does not last as long as a rest: a stance of some minutes, such as Rage,
 * and the conditions the player says are `over`.
 */
function whatPasses(character, derived, over) {
  const patch = {};
  const stances = (derived.toggles || []).filter((t) => t.endsOnRest && character.toggles?.[t.key] !== undefined);
  if (stances.length) {
    patch.toggles = { ...character.toggles, ...Object.fromEntries(stances.map((t) => [t.key, t.default])) };
  }
  const gone = (character.conditions || []).filter((c) => !isExhaustion(c) && over.includes(c));
  if (gone.length) patch.conditions = character.conditions.filter((c) => !isExhaustion(c) && !gone.includes(c));
  return { patch, events: gone.map((condition) => ({ type: 'condition_cleared', payload: { condition } })) };
}

/** Conditions a night's sleep does not end unless the player says so. */
export const OUTLASTS_A_NIGHT = ['Petrified'];

function easeExhaustion(character, derived, by = 1) {
  const { exhaustion, conditions } = setExhaustion(character, derived.exhaustion - by);
  return { exhaustion, conditions };
}

/**
 * Long rest: full HP, all slots, resources and Hit Dice back, -1 exhaustion.
 * The rules end no other condition, but nearly all have run out after eight
 * hours, so they go. The sheet asks first, and `over` names those that do.
 * `spellOver` is false for a spell that the DM lets last longer than that.
 *
 * `rest` is the rule of the table, or nothing for the book. Where a night gives
 * no hit points back, Hit Dice can be spent at it: `dice` as in shortRest(). What
 * comes back of them can be spent at once.
 */
export function longRest(character, derived, { over = null, spellOver = true, rest = null, dice = null, rng = defaultRng } = {}) {
  if (!(derived.hp.current > 0)) return cannotRest();
  const passed = whatPasses(character, derived,
    over || (character.conditions || []).filter((c) => !OUTLASTS_A_NIGHT.includes(c)));
  const heals = rest?.hitPoints !== 'none';
  const pools = nightDice(derived, rest);
  const { spent, rolled } = rollHitDice(pools, derived, { dice: heals ? {} : dice || {}, rng });
  const hp = heals ? derived.hp.max : Math.min(derived.hp.max, derived.hp.current + rolled.reduce((n, x) => n + x.gain, 0));
  const all = !rolled.length && !['half', 'none'].includes(rest?.hitDice);
  return {
    rolled,
    healed: hp - derived.hp.current,
    patch: {
      hp: { ...character.hp, current: hp, temp: 0 },
      slotState: {},
      // A slot made of Sorcery Points is gone in the morning, spent or not.
      ...(character.madeSlots ? { madeSlots: null } : {}),
      ...(character.pactUsed ? { pactUsed: 0 } : {}),
      resourceState: poolsAfterRest(character.resourceState, derived.tablePools, ['short', 'long']),
      ...easeExhaustion(character, derived, rest?.exhaustion ?? 1),
      deathSaves: { successes: 0, failures: 0 },
      ...(character.concentration && !spellOver ? {} : { concentration: null,
        ...(character.concentrationId ? { concentrationId: null } : {}),
        ...(character.concentrationSaves || character.concentrationLast
          ? { concentrationSaves: null, concentrationLast: null } : {}) }),
      hitDice: { ...(character.hitDice || {}), ...(all ? { spent: {}, remaining: derived.level }
        : { spent, remaining: pools.reduce((n, p) => n + p.left, 0) - rolled.length }) },
      ...passed.patch,
    },
    events: [{ type: 'rest_long', payload: heals ? {} : { healed: hp - derived.hp.current, hitDiceSpent: rolled.length } }, ...passed.events],
  };
}
