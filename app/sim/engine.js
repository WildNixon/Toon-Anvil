/**
 * The rules only a simulated fight asks: a whole spell with every target and
 * every save, what an attack is worth before it is rolled, and what can be
 * paid for. A person at a table does these themselves (core/spellcast.js). The
 * rest of the engine is core/engine.js, the same one the screens use. Pure, as
 * everything there is.
 */

import { d20, roll, average } from '../core/dice.js';
import { defaultRng } from '../core/rng.js';
import { concentrationDc, spellDice } from '../core/engine.js';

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

/** Can this cost be paid? Pure predicate, no mutation. */
export function canAfford(derived, cost) {
  if (!cost?.resource) return true;
  const res = (derived.resources || []).find((r) => r.name === cost.resource);
  if (!res) return false;
  return res.current >= (cost.amount || 0);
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
