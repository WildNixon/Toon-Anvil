/**
 * The effect vocabulary.
 *
 * This is the contract between homebrew PROSE and the rules ENGINE. A feature
 * ingested from an HTML page is, by default, `narrative_only`: it renders as
 * text and does nothing mechanically. Attaching effects from this fixed
 * vocabulary is what makes it fire in combat.
 *
 * The vocabulary is deliberately small and closed. Every entry here is
 * something derive.js knows how to apply. Adding a new effect type means
 * teaching the engine, not just the editor - so unmapped prose stays prose
 * rather than accumulating a pile of half-honoured pseudo-rules.
 *
 * A partially mapped subclass is fully playable. That is the load-bearing
 * concession of the whole ingest design.
 */

import { classFormula } from '../core/rules2024.js';

export { isActive, resolveFormula } from '../core/formula.js';

/** @typedef {{type:string, [k:string]:any}} Effect */

// `fields` says what the editor asks for, by kind of field (rule-form.js). Only
// what the sheet or the play screens act on is here; what counts in the balance
// measure alone is under `measured`. Every rule may also hang on a stance
// (requiresToggle), except the ones marked `always`.
export const EFFECT_TYPES = {
  ac_formula: {
    label: 'Armour class without armour',
    hint: 'A number plus an ability, such as 13 + Dexterity. The sheet uses the best one the hero has',
    fields: { base: 'number', ability: 'ability', secondAbility: 'ability?',
              allowShield: 'boolean', requiresNoArmor: 'boolean' },
    example: { base: 13, ability: 'dex', allowShield: true, requiresNoArmor: true },
  },
  ac_bonus: {
    label: 'Bonus to Armor Class',
    hint: 'A number added to Armor Class, such as the +1 of a cloak',
    fields: { value: 'number', needsArmor: 'boolean' },
    example: { value: 1, needsArmor: false },
  },
  save_bonus: {
    label: 'Bonus to saving throws',
    hint: 'A number added to every saving throw',
    fields: { value: 'number' },
    example: { value: 1 },
  },
  ability_set: {
    label: 'An ability score that is set',
    hint: 'Such as Strength 19 while it is worn. A score that is higher already is left alone',
    fields: { ability: 'ability', value: 'number' },
    example: { ability: 'str', value: 19 },
  },
  unarmed_strike: {
    label: 'Unarmed strike',
    hint: 'The damage die, the damage types or the ability of a bare fist. A better one the hero has stays',
    fields: { die: 'die', types: 'damageTypes', ability: 'ability?', magical: 'boolean' },
    example: { die: '1d8', types: ['bludgeoning'], ability: 'cha', magical: true },
  },
  ability_substitution: {
    label: 'Use one ability in place of another',
    hint: 'Such as Constitution in place of Wisdom for a save DC',
    fields: { with: 'ability', replace: 'ability', scope: 'scopeList' },
    example: { replace: 'wis', with: 'con', scope: ['unarmored_defense', 'save_dc'] },
  },
  resource: {
    label: 'Something to spend',
    hint: 'A pool of points or uses that comes back on a rest',
    fields: { name: 'string', max: 'formula', recharge: 'recharge', replaces: 'boolean' },
    example: { name: 'Sorcery Points', max: 'level', recharge: 'long' },
  },
  action_option: {
    label: 'Something to do on a turn',
    hint: 'A button on the sheet, with a price if you like',
    // conditions/forcedMove/aoe/expectedDamage are the parsed PAYLOAD -
    // what the action does, so the simulator can score "push 15 feet"
    // differently from "frighten the target". All optional; emitted only
    // when the prose carries the signal.
    fields: { name: 'string', cost: 'cost', save: 'save', text: 'text' },
    measured: { action: 'actionType', conditions: 'conditionsLower', forcedMove: 'number?',
                aoe: 'boolean', expectedDamage: 'number?' },
    example: { name: 'Hard Pull', action: 'bonus',
               cost: { resource: 'Sorcery Points', amount: 1 }, range: '60 feet',
               save: { ability: 'str', dc: 'spell' }, forcedMove: 15 },
  },
  damage_rider: {
    label: 'Extra damage',
    hint: 'Dice to add to a hit. They are a box to tick beside the attacks',
    fields: { dice: 'dice', damageType: 'damageType?', oncePerTurn: 'boolean' },
    measured: { trigger: 'trigger' },
    example: { trigger: 'on_hit', dice: '1d6', damageType: 'force' },
  },
  crit_range: {
    label: 'Critical hits on a lower roll',
    hint: 'Such as on 19 and 20',
    fields: { range: 'number' },
    example: { range: 19 },
  },
  resistance:  { label: 'Resistance to damage', hint: 'Half damage of the types you choose',
                 fields: { types: 'damageTypes' }, example: { types: ['poison'] } },
  immunity:    { label: 'Immunity to damage', hint: 'No damage of the types you choose',
                 fields: { types: 'damageTypes' }, example: { types: ['poison'] } },
  condition_immunity: {
    label: 'Immunity to conditions', hint: 'Such as Charmed or Frightened',
    fields: { conditions: 'conditions' },
    example: { conditions: ['Poisoned'] },
  },
  speed_grant: {
    label: 'Speed', hint: 'The feet a hero walks, flies, climbs, swims or burrows in a turn',
    fields: { mode: 'speedMode', value: 'speed' },
    example: { mode: 'walk', value: 40 },
  },
  proficiency: {
    label: 'Proficiency', hint: 'In skills, saving throws, weapons or armour',
    fields: { kind: 'profKind', values: 'profValues' },
    example: { kind: 'skill', values: ['Acrobatics'] },
  },
  advantage_rule: {
    label: 'Advantage or disadvantage',
    hint: 'Such as "Stealth checks" or "Dexterity saves": the sheet rolls those so by itself. Anything with a condition stays a reminder',
    fields: { mode: 'rollMode', on: 'string' },
    example: { mode: 'advantage', on: 'Deception checks to appear harmless' },
  },
  always_prepared_spells: {
    label: 'Spells that are always prepared',
    hint: 'By the level at which the hero gets them',
    fields: { byLevel: 'spellTable' },
    example: { byLevel: { 3: ['Magic Missile', 'Shield'] } },
  },
  roll_table: {
    label: 'Table to roll on',
    hint: 'A button that rolls a die and reads out the result',
    always: true,
    fields: { name: 'string', entries: 'tableEntries' },
    example: { name: "Fool's Fortune", die: 'd4', entries: [] },
  },
  toggle: {
    label: 'Stance',
    hint: 'A switch on the sheet. Other rules can count only while it stands one way',
    always: true,
    fields: { name: 'string', options: 'toggleOptions' },
    example: { name: 'Polarity', key: 'polarity',
               options: [{ key: 'attract', label: 'Attract' },
                         { key: 'repel', label: 'Repel' }], default: 'attract' },
  },
  trigger: {
    label: 'Something that happens on a natural 1',
    hint: 'When the d20 of an attack shows a 1, or other numbers you choose, the sheet rolls on a table of this subclass',
    fields: { natRange: 'natNumbers', rollTable: 'rollTable' },
    example: { on: 'nat_roll', natRange: [1], action: 'roll_table',
               rollTable: "Fool's Fortune" },
  },
  reaction_option: {
    label: 'Reaction',
    hint: 'A reminder on the sheet of what the hero can do between turns',
    // trigger is now a classified BUCKET (hit_by_attack, takes_damage,
    // missed_by_attack, ally_damaged, roll_made, spell_targeted,
    // targeted_pre_roll, other) - the field the schema reserved from day
    // one and nothing populated until the mapper learned to. response is
    // {kind: reduce_damage|counterattack|other, halve?, dice?, resist?};
    // damageTypes constrains the trigger ('chosen' = a player choice the
    // simulator cannot resolve). Payload fields as on action_option.
    fields: { name: 'string', text: 'text' },
    measured: { trigger: 'reactionTrigger', response: 'response' },
    example: { name: 'Duck!', trigger: 'missed_by_attack', response: { kind: 'other' } },
  },
  narrative_only: {
    label: 'Text only',
    hint: 'The default. Renders on the sheet; the engine ignores it.',
    fields: {},
    example: {},
  },
};

export const ACTION_TYPES = {
  action: 'Action', bonus: 'Bonus Action', reaction: 'Reaction',
  magic: 'Magic action', utility: 'Utility action', free: 'No action',
};

export const SUBSTITUTION_SCOPES = {
  unarmored_defense: 'Unarmored Defense',
  save_dc: 'Save DC',
  attack: 'Attack and damage rolls',
  spell_attack: 'Spell attack rolls',
  initiative: 'Initiative',
  save: 'Saving throws',
};

/* ------------------------------------------------------------------ */
/* helpers                                                             */
/* ------------------------------------------------------------------ */

/** What a formula may name besides numbers, as formulaProblem() checks it. */
const FORMULA_WORDS = new Set(['level', 'classlevel', 'pb', 'prof', 'proficiencybonus', 'str', 'dex',
  'con', 'int', 'wis', 'cha', 'strength', 'dexterity', 'constitution', 'intelligence', 'wisdom', 'charisma']);

/** Is this a word the formulas have already? Then no column of a class may be called that. */
export const isFormulaWord = (word) => FORMULA_WORDS.has(word) || classFormula(word, 1) !== null;

/**
 * What is wrong with a formula somebody typed, in words, or null. `columns` is
 * the columns of the class, whose numbers are words here too.
 */
export function formulaProblem(formula, columns = []) {
  const src = String(formula ?? '').trim();
  if (Array.isArray(formula) || classFormula(src, 1) !== null) return null;   // the bundled rules' own forms
  const own = (kind) => (columns || []).filter((c) => c.kind === kind).map((c) => c.key);
  const said = src.match(/[a-z_]+/gi) || [];
  const die = said.find((w) => own('die').includes(w));
  if (die) return `"${die}" is a die, and this is a number`;
  const odd = said.find((w) => !FORMULA_WORDS.has(w.toLowerCase()) && !own('number').includes(w));
  if (odd) return `"${odd}" is not a word it knows. Use level, pb, ${[...own('number'), 'or str'].join(', ')}, dex, con, int, wis, cha`;
  const sum = src.replace(/[a-z_]+/gi, '(3)');
  // Two values side by side would be read as one number, or not at all.
  if (!/^[\d+\-*/(). ]+$/.test(sum) || /[\d)]\s+[\d(]|\)\(|\d\(|\)\d|\/\/|\*\*/.test(sum)) return 'This does not add up. Try "pb + cha" or "level / 2"';
  try {
    // eslint-disable-next-line no-new-func
    return Number.isFinite(Function(`"use strict";return (${sum})`)()) ? null : 'This divides by zero';
  } catch { return 'This does not add up. Try "pb + cha" or "level / 2"'; }
}

/** A one-line human description of an effect, for the mapping editor. */
export function describeEffect(effect) {
  const t = EFFECT_TYPES[effect.type];
  if (!t) return effect.type;
  switch (effect.type) {
    case 'ac_formula':
      return `AC = ${effect.base} + ${(effect.ability || '').toUpperCase()} mod`
        + (effect.secondAbility ? ` + ${effect.secondAbility.toUpperCase()} mod` : '')
        + (effect.allowShield ? ' (shield allowed)' : '');
    case 'ac_bonus':
      return `+${effect.value} to Armor Class${effect.needsArmor === false ? '' : ' while armour is worn'}`;
    case 'save_bonus': return `+${effect.value} to saving throws`;
    case 'ability_set':
      return `${(effect.ability || '').toUpperCase()} becomes ${effect.value} when it was lower`;
    case 'unarmed_strike':
      return `Unarmed strike ${effect.die}${effect.types?.length ? ` ${effect.types.join(', ')}` : ''}`
        + (effect.ability ? ` using ${effect.ability.toUpperCase()}` : '');
    case 'ability_substitution':
      return `${(effect.with || '').toUpperCase()} in place of `
        + `${(effect.replace || '').toUpperCase()} for `
        + (effect.scope || []).map((s) => SUBSTITUTION_SCOPES[s] || s).join(', ');
    case 'resource':
      return `Resource: ${effect.name} (max ${Array.isArray(effect.max) ? effect.max.map(([l, n]) => `${n} from level ${l}`).join(', ') : effect.max}, ${effect.recharge || 'long'} rest)`;
    case 'action_option':
      return `${ACTION_TYPES[effect.action] || effect.action}: ${effect.name}`
        + (effect.cost ? ` - ${effect.cost.amount} ${effect.cost.resource}` : '');
    case 'damage_rider':
      return `+${effect.dice} ${effect.damageType || 'weapon'} damage ${effect.trigger === 'unarmed_hit' ? 'on an unarmed hit'
        : 'on a hit'}${effect.oncePerTurn ? ', once a turn' : ''}`;
    case 'crit_range':
      return `Critical hit on ${effect.range}-20`;
    case 'resistance':  return `Resistance to ${(effect.types || []).join(', ')}`;
    case 'immunity':    return `Immune to ${(effect.types || []).join(', ')}`;
    case 'condition_immunity':
      return `Immune to ${(effect.conditions || []).join(', ')}`;
    case 'speed_grant':
      return `${effect.mode} speed ${effect.value === 'equal' ? 'equal to walking' : effect.value}`;
    case 'proficiency':
      return `Proficiency: ${(effect.values || []).join(', ') || `${effect.choose || 'some'} of the hero's choice`}`;
    case 'advantage_rule':
      return `${effect.mode || 'advantage'} on ${effect.on}${effect.when ? ` ${effect.when}` : ''}`;
    case 'always_prepared_spells': {
      const n = Object.values(effect.byLevel || {}).flat().length;
      return `${n} always-prepared spells`;
    }
    case 'roll_table':
      return `${effect.die} table "${effect.name}" (${(effect.entries || []).length} entries)`;
    case 'toggle':
      return `Toggle "${effect.name}": ${(effect.options || []).map((o) => o.label).join(' / ')}`;
    case 'trigger':
      return `On a natural ${(effect.natRange || [1]).join(' or ')}: roll on ${effect.rollTable
        ? `"${effect.rollTable}"` : 'the table of this subclass'}`;
    case 'reaction_option': return `Reaction: ${effect.name}`;
    case 'narrative_only':  return 'Text only';
    default: return t.label;
  }
}

const ABILITY = /^(str|dex|con|int|wis|cha)$/;
const DIE = /^[1-9]\d?d[1-9]\d{0,2}$/;
/** "spark_die", or "2 spark_die". */
const isDieColumn = (said, columns) => (columns || []).some((c) => c.kind === 'die' && c.key === /^(?:[1-9]\d? )?([a-z_]+)$/.exec(said)?.[1]);
const isWhole = (v, lo, hi) => Number.isInteger(v) && v >= lo && v <= hi;

/**
 * What an effect lacks or has wrong: [{ field, say }], with `say` for a person.
 * `code` is the short form validateEffect() has always answered with, and
 * `columns` those of a class of the table's own, whose dice a rule may take.
 */
export function effectProblems(effect, columns = []) {
  const out = [];
  const e = effect;
  const bad = (field, say, code = `${e.type}: ${say}`) => out.push({ field, say, code });
  const need = (field, say) => {
    if (e[field] !== undefined && e[field] !== null && String(e[field]).trim() !== '') return true;
    bad(field, say, `${e.type}: missing "${field}"`);
    return false;
  };
  const some = (field, say) => { if (!(e[field] || []).length) bad(field, say); };
  switch (e.type) {
    case 'ac_formula':
      if (need('base', 'Say the number it starts from') && !isWhole(e.base, 1, 30)) bad('base', 'A whole number from 1 to 30');
      if (need('ability', 'Choose an ability') && !ABILITY.test(e.ability)) bad('ability', 'Choose an ability');
      break;
    case 'ac_bonus': case 'save_bonus':
      if (need('value', 'Say how much') && !isWhole(e.value, 1, 5)) bad('value', 'A whole number from 1 to 5');
      break;
    case 'ability_set':
      if (need('ability', 'Choose an ability') && !ABILITY.test(e.ability)) bad('ability', 'Choose an ability');
      if (need('value', 'Say the score') && !isWhole(e.value, 1, 30)) bad('value', 'A whole number from 1 to 30');
      break;
    case 'unarmed_strike':
      if (need('die', 'Say the die, such as 1d8') && e.die !== '1' && !DIE.test(e.die) && classFormula(e.die) === null && !isDieColumn(e.die, columns)) {
        bad('die', 'One kind of die, such as 1d8 or 2d6. Write 1 to leave the die alone');
      }
      break;
    case 'ability_substitution':
      need('with', 'Choose the ability that is used');
      if (need('replace', 'Choose the ability it stands in for') && e.replace === e.with) bad('replace', 'Choose two different abilities');
      if (Array.isArray(e.scope)) some('scope', 'Choose where it counts');
      break;
    case 'resource':
      need('name', 'Give it a name');
      if (need('max', 'Say how many there are') && formulaProblem(e.max, columns)) bad('max', formulaProblem(e.max, columns));
      break;
    case 'action_option':
      need('name', 'Give it a name');
      need('action', 'Choose what it takes');
      if (e.cost && !(e.cost.amount >= 1)) bad('cost', 'Say how many it costs, 1 or more');
      break;
    case 'damage_rider':
      if (need('dice', 'Say the dice, such as 1d6') && !/^[1-9]\d?d[1-9]\d{0,2}(\s*[+-]\s*(\d+|[1-9]\d?d[1-9]\d{0,2}))*$/i.test(e.dice)
        && classFormula(e.dice) === null && !isDieColumn(e.dice, columns)) bad('dice', 'Dice such as 1d6, 2d8 or 1d8+2');
      need('trigger', 'Choose when it counts');
      break;
    case 'crit_range':
      if (need('range', 'Say the lowest roll that is critical') && !isWhole(Number(e.range), 2, 19)) bad('range', 'A whole number from 2 to 19');
      break;
    case 'resistance': case 'immunity':
      some('types', 'Choose at least one type of damage');
      if ((e.types || []).includes('chosen')) bad('types', 'The type is the player\'s to choose. Choose it here');
      break;
    case 'condition_immunity': some('conditions', 'Choose at least one condition'); break;
    case 'speed_grant':
      need('mode', 'Choose the way of moving');
      if (need('value', 'Say how many feet') && !(e.value === 'equal' && e.mode !== 'walk') && !(Number(e.value) > 0)) {
        bad('value', 'A number of feet, such as 40');
      }
      break;
    case 'proficiency':
      need('kind', 'Choose what kind');
      // Which tools or skills is asked of the hero, in Build.
      if (!(/^(tool|skill)$/.test(e.kind) && e.choose > 0)) some('values', e.choose ? 'Choose which ones. Until then the sheet has none' : 'Choose at least one');
      break;
    case 'advantage_rule': need('on', 'Say which rolls'); break;
    case 'always_prepared_spells':
      if (!Object.values(e.byLevel || {}).flat().length) bad('byLevel', 'It names no spells yet');
      break;
    case 'roll_table':
      if (!(e.entries || []).length) bad('entries', 'Write at least one result', 'roll_table: no entries');
      break;
    case 'toggle':
      need('key', 'Give it a name');
      if (!(e.options || []).length) bad('options', 'Write at least two ways it can stand', 'toggle: needs options');
      break;
    case 'trigger':
      need('on', 'Say when it happens');
      if (e.natRange && !(e.natRange.length && e.natRange.every((n) => isWhole(n, 1, 20)))) bad('natRange', 'Numbers from 1 to 20, such as 1, 2');
      break;
    case 'reaction_option': need('name', 'Give it a name'); break;
    default: break;
  }
  return out;
}

/** Structural validation. Returns [] when the effect is well-formed. */
export function validateEffect(effect, columns = []) {
  if (!EFFECT_TYPES[effect?.type]) return [`unknown effect type "${effect?.type}"`];
  return effectProblems(effect, columns).map((p) => p.code);
}
