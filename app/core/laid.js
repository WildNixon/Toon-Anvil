/**
 * What lies on a creature that has no sheet, for the d20 it rolls: the same
 * words that derive() reads for a hero, so that Bane takes as much off a goblin.
 */

import { conditionRules } from './conditions.js';
import { asFeatures, conditionsNow, counting, rulesNow } from './given.js';
import { readRolls } from './tilts.js';

/**
 * `own` for rollOwn() in dice.js: its bare number `mod` with that in it. `keys`
 * are the rolls it is, such as "save" and "save:con". A die that is spent by
 * one use is left out.
 */
export function laidOn(mod, { effects, conditions = [] } = {}, ...keys) {
  const rules = asFeatures(effects).flatMap((f) => f.effects.map((r) => ({ ...r, from: f.name })));
  const about = (type) => rules.filter((r) => r.type === type && readRolls(r.on)?.some((k) => keys.includes(k)));
  const plus = (type, kind, of) => (keys.includes(kind)
    ? rules.filter((r) => r.type === type && (!r.abilities || of?.some((k) => r.abilities.includes(k)))) : []);
  const named = keys.map((k) => k.split(':')[1]).filter(Boolean);
  const said = conditionRules([...conditions.map((c) => c.name || c), ...rules.filter((r) => r.type === 'condition').map((r) => r.condition)],
    rules.filter((r) => r.type === 'condition_immunity').flatMap((r) => r.conditions || []));
  const first = keys.includes('initiative');
  return { mod: [...plus('save_bonus', 'save', named), ...plus('check_bonus', 'check')].reduce((n, r) => n + (Number(r.value) || 0), mod || 0),
    advantage: about('advantage_rule').some((r) => r.mode !== 'disadvantage') || (first && said.attacksUp.length > 0),
    disadvantage: about('advantage_rule').some((r) => r.mode === 'disadvantage')
      || (keys.includes('check') && said.checks.length > 0) || (first && said.idle.length > 0)
      || (keys.includes('save:dex') && said.dexSave.length > 0),
    dice: about('roll_die').filter((r) => !r.one).map((r) => ({ from: r.from, dice: r.dice, less: Boolean(r.less) })) };
}

/**
 * What of it bends such a roll, by name, for a screen that says why: { mod,
 * dice, up: [name], down: [name] }. The conditions it brings are not in here:
 * who asks has them from counted(), with the creature's own.
 */
export function bends(effects, ...keys) {
  const { mod, dice } = laidOn(0, { effects }, ...keys);
  const says = asFeatures(effects).flatMap((f) => f.effects.filter((r) => r.type === 'advantage_rule'
    && readRolls(r.on)?.some((k) => keys.includes(k))).map((r) => [f.name, r.mode === 'disadvantage']));
  return { mod, dice, up: says.filter(([, less]) => !less).map(([n]) => n), down: says.filter(([, less]) => less).map(([n]) => n) };
}

/** What a creature without a sheet has from its effects: {ac, conditions, resistances, immunities}. */
export function counted(c, effects) {
  const rules = rulesNow(effects);
  const of = (t) => rules.filter((r) => r.type === t);
  return {
    ac: Math.max((c.ac || 0) + of('ac_bonus').reduce((n, r) => n + r.value, 0), ...of('ac_floor').map((r) => r.value)),
    conditions: [...new Set([...(c.conditions || []).map((x) => x.name || x), ...conditionsNow(effects)])],
    resistances: [...new Set([...(c.resistances || []), ...of('resistance').flatMap((r) => r.types)])],
    immunities: [...new Set([...(c.immunities || []), ...of('immunity').flatMap((r) => r.types)])],
    more: of('hp_max').reduce((n, r) => n + r.value, 0),
    less: of('hp_less').reduce((n, r) => n + r.value, 0),
    temp: counting(effects).filter((e) => e.rules?.some((r) => r.type === 'temp_hp'))
      .map((e) => [e.id, e.rules.find((r) => r.type === 'temp_hp').value]),
  };
}
