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
 * instead of grading a reimplementation of it.
 */

import { d20, roll, average } from './dice.js';
import { defaultRng } from './rng.js';
import { atSteps, isExhaustion } from './rules2024.js';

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
    critRange = 20, extraDamage = [], attackerName = null,
  } = opts;

  const hitRoll = d20({
    mod: attack.attackBonus, advantage, disadvantage, critRange, rng,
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
    damage = roll(expr, { crit: hitRoll.isCrit, rng });
    damageParts.push({
      source: attack.name,
      // A weak arm can do nothing. It cannot heal: 1 - 2 is no damage.
      amount: Math.max(0, damage.total),
      type: attack.damageTypes?.[0] || 'bludgeoning',
    });
    for (const extra of extraDamage) {
      const r = roll(extra.dice, { crit: hitRoll.isCrit, rng });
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

/** Expected damage of an attack against a given AC - used by the sim's policy. */
export function expectedDamage(attack, targetAc = 13, extraDamage = []) {
  const base = average(`${attack.damage}${attack.damageBonus
    ? (attack.damageBonus >= 0 ? '+' : '') + attack.damageBonus : ''}`);
  const extra = extraDamage.reduce((n, e) => n + average(e.dice), 0);
  const need = targetAc - attack.attackBonus;
  // P(hit) with a nat-20 auto-hit floor and nat-1 auto-miss ceiling.
  const pHit = Math.min(0.95, Math.max(0.05, (21 - need) / 20));
  const pCrit = 0.05;
  const dice = average(String(attack.damage));
  return (base + extra) * pHit + dice * pCrit;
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

/** 8d6 and 1d6 more for each of 2 levels: 10d6. Other dice are left alone. */
export function moreDice(base, per, steps) {
  const m = /^(\d+)d(\d+)$/.exec(per);
  const b = /^(\d+)d(\d+)$/.exec(base);
  if (!m || !b || m[2] !== b[2]) return base;
  return `${parseInt(b[1], 10) + parseInt(m[1], 10) * steps}d${b[2]}`;
}

/**
 * Resolve a spell from its extracted mechanics.
 *
 * @param {object} spell     compendium entry
 * @param {object} mech      entry from spell-mechanics.json
 * @param {object} opts      {rng, caster:{saveDc,attackBonus}, targets:[], slotLevel}
 */
export function resolveSpell(spell, mech, opts = {}) {
  const {
    rng = defaultRng, caster = {}, targets = [], slotLevel = null,
  } = opts;

  if (!mech || !mech.executable) {
    return {
      executable: false, total: 0, results: [],
      events: [{ type: 'spell_cast', payload: { spell: spell.name, level: slotLevel, simulated: false } }],
    };
  }

  const { dice, healDice, projectiles } = spellDice(spell, mech, { slotLevel });

  /* ---- healing and temp HP resolve per target, no rolls to hit ---- */
  if (healDice || mech.tempHp) {
    const results = [];
    let total = 0;
    for (const target of (targets.length ? targets : [null])) {
      const src = healDice || mech.tempHp;
      const amount = src === 'mod'
        ? (caster.mod || 0)
        : roll(String(src), { rng }).total + (mech.healingAddsMod ? (caster.mod || 0) : 0);
      results.push({
        target: target?.name || null, landed: true,
        [mech.tempHp && !healDice ? 'tempHp' : 'healing']: amount,
      });
      total += amount;
    }
    return {
      executable: true, total, results, kind: mech.tempHp && !healDice ? 'tempHp' : 'healing',
      events: [{
        type: 'spell_cast',
        payload: {
          spell: spell.name, level: slotLevel ?? spell.level, simulated: true,
          damage: 0, healing: total, targets: results.length,
        },
      }],
    };
  }

  /* ---- damage / conditions ---- */
  const results = [];
  let total = 0;

  // Two different shapes, and conflating them silently understates area spells.
  //
  //   projectiles > 1  N discrete instances spread over the targets - Magic
  //                    Missile's darts, Scorching Ray's rays, each rolling
  //                    separately.
  //   otherwise        one instance PER TARGET - a Fireball in a room with six
  //                    creatures resolves six times, not once.
  const targetList = targets.length ? targets : [null];
  const instances = [];
  if (projectiles > 1) {
    for (let i = 0; i < projectiles; i += 1) {
      instances.push(targetList[i % targetList.length]);
    }
  } else {
    instances.push(...targetList);
  }

  for (const target of instances) {
    let amount = 0;
    let landed = true;
    let saveRoll = null;
    let attackRoll = null;

    if (mech.attackRoll) {
      attackRoll = d20({ mod: caster.attackBonus || 0, rng });
      landed = attackRoll.isCrit ? true
        : attackRoll.isFumble ? false
        : target?.ac == null ? true
        : attackRoll.total >= target.ac;
      if (landed && dice) {
        amount = roll(dice, { crit: attackRoll.isCrit, rng }).total
          + (mech.damageFlat || 0);
      }
    } else if (mech.save) {
      const saveMod = target?.abilities?.[mech.save.ability]?.save ?? 0;
      saveRoll = d20({ mod: saveMod, rng });
      const saved = saveRoll.total >= (caster.saveDc || 10);
      if (dice) {
        const full = roll(dice, { rng }).total + (mech.damageFlat || 0);
        amount = saved ? (mech.halfOnSave ? Math.floor(full / 2) : 0) : full;
      }
      landed = !saved;
    } else if (dice) {
      // No attack, no save - automatic (Magic Missile).
      amount = roll(dice, { rng }).total + (mech.damageFlat || 0);
    }

    results.push({
      target: target?.name || null, amount, landed,
      condition: (!landed || !mech.save) ? null : (mech.condition || null),
      saveRoll: saveRoll?.total ?? null, attackRoll: attackRoll?.total ?? null,
      crit: Boolean(attackRoll?.isCrit),
    });
    total += amount;
  }

  return {
    executable: true, total, results, dice, projectiles,
    events: [{
      type: 'spell_cast',
      payload: {
        spell: spell.name, level: slotLevel ?? spell.level, simulated: true,
        damage: total, healing: 0, targets: results.length,
      },
    }],
  };
}

/* ------------------------------------------------------------------ */
/* damage, concentration, death                                        */
/* ------------------------------------------------------------------ */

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
    resistances = [], immunities = [], vulnerabilities = [],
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
    const mitigation = mitigate(-delta, damageType, {
      resistances, immunities, vulnerabilities,
    });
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

/** The Concentration save itself. */
export function concentrationSave(conSaveMod, damage, rng = defaultRng) {
  const dc = concentrationDc(damage);
  const r = d20({ mod: conSaveMod, rng });
  const held = r.total >= dc;
  return {
    dc, roll: r, held,
    events: held ? [] : [{ type: 'concentration_broken', payload: { dc, roll: r.total } }],
  };
}

/**
 * One death saving throw.
 * Returns the deltas to apply to {successes, failures} plus the outcome.
 * `mod` is what exhaustion takes off: a death save is a d20 test like any other.
 */
export function deathSave(rng = defaultRng, { mod = 0 } = {}) {
  const r = d20({ mod, rng });
  let successes = 0;
  let failures = 0;
  let outcome;
  if (r.nat === 20) { outcome = 'revive'; }
  else if (r.nat === 1) { failures = 2; outcome = 'critical failure'; }
  else if (r.total >= 10) { successes = 1; outcome = 'success'; }
  else { failures = 1; outcome = 'failure'; }
  return {
    roll: r, successes, failures, outcome,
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

/** Can this cost be paid? Pure predicate, no mutation. */
export function canAfford(derived, cost) {
  if (!cost?.resource) return true;
  const res = (derived.resources || []).find((r) => r.name === cost.resource);
  if (!res) return false;
  return res.current >= (cost.amount || 0);
}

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
 * The highest ordinary slot level with a slot still available, or null.
 * Pact slots are left out: they come at one level only, so whoever asks has
 * to treat them apart (see slotToSpend in app/sim/policy.js).
 */
export function highestAvailableSlot(character, derived) {
  const slots = derived.spellcasting?.slots || [];
  for (let lvl = slots.length; lvl >= 1; lvl -= 1) {
    if ((character.slotState?.[lvl] || 0) < slots[lvl - 1]) return lvl;
  }
  return null;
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
  return { ...character, deathSaves: { successes: 0, failures: 0 } };
}

const perDie = (die, con) => Math.max(1, (die + 1) / 2 + con);

/**
 * How many Hit Dice a short rest would sensibly spend, as {classId: n}: the
 * biggest dice first, until another would mostly be wasted.
 */
export function suggestHitDice(derived) {
  let missing = derived.hp.max - derived.hp.current;
  const out = {};
  for (const p of [...(derived.hitDice?.pools || [])].sort((a, b) => b.die - a.die)) {
    const gain = perDie(p.die, derived.mods?.con || 0);
    while ((out[p.class] || 0) < p.left && missing >= gain / 2) {
      out[p.class] = (out[p.class] || 0) + 1;
      missing -= gain;
    }
  }
  return out;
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
export function shortRest(character, derived, { dice = null, spendHitDice = 0, rng = defaultRng } = {}) {
  if (!(derived.hp.current > 0)) return cannotRest();
  const resourceState = { ...(character.resourceState || {}) };
  for (const r of derived.resources || []) {
    // Rage, Channel Divinity, Wild Shape and Second Wind give back one use,
    // not all of them.
    if (r.shortRest) {
      if (r.current < r.max) resourceState[r.name] = Math.min(r.max, r.current + r.shortRest);
    } else if (r.recharge === 'short') delete resourceState[r.name];
  }

  const pools = derived.hitDice?.pools || [];
  const spent = {};
  const rolled = [];
  let any = spendHitDice;
  for (const p of [...pools].sort((a, b) => b.die - a.die)) {
    const n = Math.max(0, Math.min(p.left, Math.floor(dice ? Number(dice[p.class]) || 0 : any)));
    if (!dice) any -= n;
    spent[p.class] = p.max - p.left + n;
    for (let i = 0; i < n; i += 1) {
      const face = rng.die(p.die);
      rolled.push({ class: p.class, die: p.die, face, gain: Math.max(1, face + (derived.mods?.con || 0)) });
    }
  }
  const hp = Math.min(derived.hp.max, derived.hp.current + rolled.reduce((n, x) => n + x.gain, 0));
  const healed = hp - derived.hp.current;

  return {
    patch: {
      resourceState,
      hp: { ...character.hp, current: hp },
      hitDice: { ...(character.hitDice || {}), ...(pools[0] ? { die: pools[0].die } : {}), spent,
        remaining: pools.reduce((n, p) => n + p.left, 0) - rolled.length },
      ...(derived.spellcasting?.pact ? { pactUsed: 0 } : {}),
      ...(derived.shortRestEasesExhaustion && derived.exhaustion
        ? easeExhaustion(character, derived) : {}),
    },
    healed,
    rolled,
    events: [{ type: 'rest_short', payload: { healed, hitDiceSpent: rolled.length } }],
  };
}

function easeExhaustion(character, derived) {
  const { exhaustion, conditions } = setExhaustion(character, derived.exhaustion - 1);
  return { exhaustion, conditions };
}

/**
 * Long rest: full HP, all slots, resources and Hit Dice back, -1 exhaustion.
 * Conditions stay: the rules list no such benefit, and sleep cures nobody of
 * being petrified.
 */
export function longRest(character, derived) {
  if (!(derived.hp.current > 0)) return cannotRest();
  return {
    patch: {
      hp: { ...character.hp, current: derived.hp.max, temp: 0 },
      slotState: {},
      ...(character.pactUsed ? { pactUsed: 0 } : {}),
      resourceState: {},
      ...easeExhaustion(character, derived),
      deathSaves: { successes: 0, failures: 0 },
      concentration: null,
      hitDice: { ...(character.hitDice || {}), spent: {}, remaining: derived.level },
    },
    events: [{ type: 'rest_long', payload: {} }],
  };
}
