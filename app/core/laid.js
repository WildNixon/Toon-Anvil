/**
 * What lies on a creature that has no sheet, for the d20 it rolls: the same
 * words that derive() reads for a hero, so that Bane takes as much off a goblin.
 */

import { conditionRules } from './conditions.js';
import { counting } from './given.js';
import { readRolls } from './tilts.js';

/**
 * `own` for rollOwn() in dice.js: its bare number `mod` with that in it. `keys`
 * are the rolls it is, such as "save" and "save:con". A die that is spent by
 * one use is left out.
 */
export function laidOn(mod, { effects, conditions = [] } = {}, ...keys) {
  const rules = counting(effects).flatMap((e) => (e.rules || []).map((r) => ({ ...r, from: e.name, one: e.one })));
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
