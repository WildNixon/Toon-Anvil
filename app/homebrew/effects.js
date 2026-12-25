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
import { howLong } from '../core/items.js';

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
    fields: { name: 'string', max: 'formula', recharge: 'recharge' },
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

/**
 * What only a magic item does. A list of its own: a subclass is not offered
 * these, and its importer does not take them.
 */
const AMOUNT = { value: 'amount' };
export const ITEM_ONLY = {
  ac_bonus: { label: 'Bonus to armour class', hint: 'Counts with and without armour',
    fields: { ...AMOUNT, unless: 'unless' }, example: { value: 1 } },
  save_bonus: { label: 'Bonus to saving throws', hint: 'To all of them, or to some',
    fields: { ...AMOUNT, abilities: 'abilities', unless: 'unless' }, example: { value: 1 } },
  check_bonus: { label: 'Bonus to ability checks', hint: 'To every check, skills and initiative with it',
    fields: AMOUNT, example: { value: 1 } },
  skill_bonus: { label: 'Bonus to skills', hint: 'To the skills you choose',
    fields: { ...AMOUNT, skills: 'skills' }, example: { value: 2, skills: ['stealth'] } },
  initiative_bonus: { label: 'Bonus to initiative', hint: 'Added when they roll for it', fields: AMOUNT, example: { value: 1 } },
  attack_bonus: { label: 'Bonus to hit', hint: 'On a weapon: with that weapon. On anything else: with every weapon. A plain +1, +2 or +3 weapon has its own box',
    fields: { ...AMOUNT, attacks: 'attacks' }, example: { value: 1 } },
  damage_bonus: { label: 'Bonus to damage', hint: 'On a weapon: with that weapon. On anything else: with every weapon',
    fields: { ...AMOUNT, attacks: 'attacks' }, example: { value: 1 } },
  spell_dc: { label: 'Bonus to spell save DC', hint: 'For the spells of the hero', fields: AMOUNT, example: { value: 1 } },
  spell_attack: { label: 'Bonus to spell attacks', hint: 'For the spells of the hero', fields: AMOUNT, example: { value: 1 } },
  speed_bonus: { label: 'Faster or slower', hint: 'Feet added to walking. -5 is five feet slower',
    fields: AMOUNT, example: { value: 10 } },
  hp_max: { label: 'More hit points', hint: 'Added to the most they can have', fields: AMOUNT, example: { value: 5 } },
  ability_set: { label: 'An ability score of a fixed height', hint: 'Such as a Strength of 19. Nothing for a hero who is above it',
    fields: { ability: 'ability', value: 'number' }, example: { ability: 'str', value: 19 } },
  ability_change: { label: 'A higher or lower ability score', hint: 'Such as 2 more, up to 20, or 4 fewer, down to 7',
    fields: { ability: 'ability', value: 'signed', limit: 'number?' }, example: { ability: 'con', value: 2, limit: 20 } },
  vulnerability: { label: 'Vulnerability to damage', hint: 'Double damage of the types you choose. Most often a curse',
    fields: { types: 'damageTypes' }, example: { types: ['radiant'] } },
  weapon_change: { label: 'A weapon that works another way', hint: 'Other dice, another damage type, more properties, another ability',
    fields: { dice: 'dice', damageType: 'damageType?', properties: 'string', ability: 'ability?', proficient: 'boolean' }, example: { damageType: 'fire' } },
  hit_save: { label: 'Something that follows a hit', hint: 'Said when this weapon hits, or only when the d20 shows a high number',
    fields: { nat: 'number?', ability: 'ability?', dc: 'dc', text: 'text' }, example: { nat: 20, ability: 'con', dc: 13, text: 'On a failure the target cannot move until the end of its next turn.' } },
};

/** The kinds from EFFECT_TYPES that a thing can have too. The rest hang on a class. */
const SHARED = ['ac_formula', 'unarmed_strike', 'resource', 'action_option', 'reaction_option', 'damage_rider', 'crit_range', 'resistance',
  'immunity', 'condition_immunity', 'speed_grant', 'proficiency', 'advantage_rule', 'toggle', 'roll_table'];
const forItem = (type, more) => ({ ...EFFECT_TYPES[type], ...more, fields: { ...EFFECT_TYPES[type].fields, ...more.fields } });
/** All an item may have, as the item bench offers it. */
export const ITEM_TYPES = {
  ...ITEM_ONLY,
  ...Object.fromEntries(SHARED.map((t) => [t, EFFECT_TYPES[t]])),
  resource: forItem('resource', { label: 'Charges or uses', hint: 'So many, and how many come back at dawn',
    fields: { recharge: 'itemRecharge', regain: 'dice?' }, example: { name: 'Charges', max: 3, recharge: 'dawn' } }),
  action_option: forItem('action_option', { hint: 'A button on the sheet: a spell from a staff, a potion drunk, a button pressed',
    fields: { action: 'actionType', dc: 'actionDc', consumes: 'boolean', heals: 'dice?', temp: 'number?', lays: 'lays' },
    example: { name: 'Use it', action: 'action', cost: null, save: null, text: '' } }),
  damage_rider: forItem('damage_rider', { hint: 'Dice to add to a hit. With words for when, or with a price, they are a box to tick beside the attacks',
    fields: { when: 'string', cost: 'cost', attacks: 'attacks' }, example: { trigger: 'on_hit', dice: '1d4', damageType: 'fire' } }),
};
export const typeOf = (type) => ITEM_TYPES[type] || EFFECT_TYPES[type];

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
  'con', 'int', 'wis', 'cha', 'strength', 'dexterity', 'constitution', 'intelligence', 'wisdom', 'charisma', 'min', 'max']);

/** What is wrong with a formula somebody typed, in words, or null. */
export function formulaProblem(formula) {
  const src = String(formula ?? '').trim();
  if (Array.isArray(formula) || classFormula(src, 1) !== null) return null;   // the bundled rules' own forms
  const odd = (src.match(/[a-z_]+/gi) || []).find((w) => !FORMULA_WORDS.has(w.toLowerCase()));
  if (odd) return `"${odd}" is not a word it knows. Use level, pb, or str, dex, con, int, wis, cha`;
  const sum = src.replace(/[a-z]+/gi, (w) => (/^(?:min|max)$/i.test(w) ? 'Math.max' : '(3)'));
  const bare = sum.replace(/Math\.max(?=\()/g, '');
  // Two values side by side would be read as one number, or not at all.
  if (!(bare === sum ? /^[\d+\-*/(). ]+$/ : /^[\d+\-*/()., ]+$/).test(bare) || /[\d)]\s+[\d(]|\)\(|\d\(|\)\d|\/\/|\*\*/.test(bare)) return 'This does not add up. Try "pb + cha" or "level / 2"';
  try {
    // eslint-disable-next-line no-new-func
    return Number.isFinite(Function(`"use strict";return (${sum})`)()) ? null : 'This divides by zero';
  } catch { return 'This does not add up. Try "pb + cha" or "level / 2"'; }
}

export const UNLESS = { armor: 'Not with armour on', 'armor or shield': 'Not with armour or a shield', heavy: 'Not in heavy armour' };
const priceOf = (c) => `${c.amount} ${c.amount === 1 ? c.resource.replace(/^(Charge|Use)s$/, '$1') : c.resource}`;
const plus = (v) => (typeof v === 'number' && v >= 0 ? `+${v}` : typeof v === 'number' ? String(v)
  : `+ ${String(v).replace(/^(?:min\((\d+), )?max\(0, (\w+)\)\)?$/, (_, most, ab) => `${ab.toUpperCase()} modifier${most ? ` (${most} at most)` : ''}`)}`);

/** A one-line human description of an effect, for the mapping editor. */
export function describeEffect(effect) {
  const t = typeOf(effect.type);
  if (!t) return effect.type;
  switch (effect.type) {
    case 'ac_bonus': return `${plus(effect.value)} to armour class${UNLESS[effect.unless] ? `, ${UNLESS[effect.unless].toLowerCase()}` : ''}`;
    case 'save_bonus': return `${plus(effect.value)} to ${effect.abilities?.length ? `${effect.abilities.join(', ').toUpperCase()} saves` : 'all saving throws'}${UNLESS[effect.unless] ? `, ${UNLESS[effect.unless].toLowerCase()}` : ''}`;
    case 'check_bonus': return `${plus(effect.value)} to ability checks`;
    case 'skill_bonus': return `${plus(effect.value)} to ${(effect.skills || []).join(', ')}`;
    case 'initiative_bonus': return `${plus(effect.value)} to initiative`;
    case 'attack_bonus': return `${plus(effect.value)} to hit${effect.attacks === 'unarmed' ? ' with unarmed strikes' : ''}`;
    case 'damage_bonus': return `${plus(effect.value)} to damage${effect.attacks === 'unarmed' ? ' with unarmed strikes' : ''}`;
    case 'spell_dc': return `${plus(effect.value)} to spell save DC`;
    case 'spell_attack': return `${plus(effect.value)} to spell attacks`;
    case 'speed_bonus': return `${plus(effect.value)} feet of speed`;
    case 'hp_max': return effect.value === 'level' ? '+1 hit point for each level' : `${plus(effect.value)} hit points`;
    case 'ability_set': return `${(effect.ability || '').toUpperCase()} of ${effect.value}`;
    case 'ability_change': return `${plus(effect.value)} ${(effect.ability || '').toUpperCase()}${effect.limit ? `, ${effect.value < 0 ? 'not below' : 'up to'} ${effect.limit}` : ''}`;
    case 'vulnerability': return `Vulnerable to ${(effect.types || []).join(', ')}`;
    case 'weapon_change': return `This weapon: ${[effect.dice && `${effect.dice} damage`, effect.damageType && `${effect.damageType} damage`,
      effect.properties, effect.ability && `uses ${effect.ability.toUpperCase()} if better`, effect.proficient && 'its bearer is proficient'].filter(Boolean).join(', ')}`;
    case 'hit_save': return `On ${effect.nat ? `a natural ${effect.nat}${effect.nat < 20 ? ' or more' : ''}` : 'a hit'}: ${effect.ability
      ? `${effect.ability.toUpperCase()} save, DC ${effect.dc ?? 'from the DM'}` : effect.text}`;
    case 'ac_formula':
      return `AC = ${effect.base} + ${(effect.ability || '').toUpperCase()} mod`
        + (effect.secondAbility ? ` + ${effect.secondAbility.toUpperCase()} mod` : '')
        + (effect.allowShield ? ' (shield allowed)' : '');
    case 'unarmed_strike':
      return `Unarmed strike ${effect.die}${effect.types?.length ? ` ${effect.types.join(', ')}` : ''}`
        + (effect.ability ? ` using ${effect.ability.toUpperCase()}` : '');
    case 'ability_substitution':
      return `${(effect.with || '').toUpperCase()} in place of `
        + `${(effect.replace || '').toUpperCase()} for `
        + (effect.scope || []).map((s) => SUBSTITUTION_SCOPES[s] || s).join(', ');
    case 'resource':
      if (effect.recharge === 'dawn' || effect.recharge === 'days') {
        return `${effect.name}: ${effect.max}, ${effect.recharge === 'days' ? 'put back by hand' : `${effect.regain || 'all'} back at dawn`}`;
      }
      return `Resource: ${effect.name} (max ${effect.max}, ${effect.recharge || 'long'} rest)`;
    case 'action_option':
      return `${ACTION_TYPES[effect.action] || effect.action}: ${effect.name}`
        + (effect.cost ? ` - ${priceOf(effect.cost)}` : '')
        + (effect.save?.ability && effect.save.dc !== 'spell' ? `, ${effect.save.ability.toUpperCase()} save, DC ${effect.save.dc}` : '')
        + (effect.heals ? `, ${effect.heals} hit points back` : '') + (effect.temp ? `, ${effect.temp} temporary hit points` : '')
        + (effect.consumes ? ', used up' : '')
        + (effect.lays ? `, for ${howLong(effect.lays.minutes)}: ${(effect.lays.effects || []).map(describeEffect).join('; ') || 'nothing yet'}` : '');
    case 'damage_rider':
      return `+${effect.dice} ${effect.damageType || 'weapon'} damage ${effect.trigger === 'unarmed_hit' ? 'on an unarmed hit'
        : 'on a hit'}${effect.oncePerTurn ? ', once a turn' : ''}${effect.when ? `, ${effect.when}` : ''}${effect.cost ? `, for ${priceOf(effect.cost)}` : ''}`;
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
const isWhole = (v, lo, hi) => Number.isInteger(v) && v >= lo && v <= hi;

/**
 * What an effect lacks or has wrong: [{ field, say }], with `say` for a person.
 * `code` is the short form validateEffect() has always answered with.
 */
export function effectProblems(effect) {
  const out = [];
  const e = effect;
  const bad = (field, say, code = `${e.type}: ${say}`) => out.push({ field, say, code });
  const need = (field, say) => {
    if (e[field] !== undefined && e[field] !== null && String(e[field]).trim() !== '') return true;
    bad(field, say, `${e.type}: missing "${field}"`);
    return false;
  };
  const some = (field, say) => { if (!(e[field] || []).length) bad(field, say); };
  if (ITEM_ONLY[e.type]?.fields === AMOUNT || ['ac_bonus', 'save_bonus', 'skill_bonus'].includes(e.type)) {
    if (need('value', 'Say how much') && typeof e.value !== 'number' && formulaProblem(e.value)) bad('value', formulaProblem(e.value));
    else if (e.value === 0) bad('value', 'Nought changes nothing');
  }
  switch (e.type) {
    case 'skill_bonus': some('skills', 'Choose at least one skill'); break;
    case 'ability_set': case 'ability_change':
      if (need('ability', 'Choose an ability') && !ABILITY.test(e.ability)) bad('ability', 'Choose an ability');
      if (need('value', 'Say how much') && !(e.type === 'ability_set' ? isWhole(e.value, 1, 30) : isWhole(e.value, -20, 20) && e.value)) {
        bad('value', e.type === 'ability_set' ? 'A whole number from 1 to 30' : 'A whole number such as 2 or -4');
      }
      break;
    case 'weapon_change':
      if (e.dice && !DIE.test(e.dice)) bad('dice', 'One kind of die, such as 1d8 or 2d6');
      if (!e.dice && !e.damageType && !e.properties && !e.ability && !e.proficient) bad('damageType', 'Say at least one thing that is different');
      break;
    case 'hit_save':
      if (e.nat && !isWhole(e.nat, 2, 20)) bad('nat', 'A number from 2 to 20, or nothing for every hit');
      if (!e.ability) need('text', 'Say what happens');
      break;
    case 'ac_formula':
      if (need('base', 'Say the number it starts from') && !isWhole(e.base, 1, 30)) bad('base', 'A whole number from 1 to 30');
      if (need('ability', 'Choose an ability') && !ABILITY.test(e.ability)) bad('ability', 'Choose an ability');
      break;
    case 'unarmed_strike':
      if (need('die', 'Say the die, such as 1d8') && e.die !== '1' && !DIE.test(e.die) && classFormula(e.die) === null) {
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
      if (need('max', 'Say how many there are') && formulaProblem(e.max)) bad('max', formulaProblem(e.max));
      break;
    case 'action_option':
      need('name', 'Give it a name');
      need('action', 'Choose what it takes');
      if (e.cost && !(e.cost.amount >= 1)) bad('cost', 'Say how many it costs, 1 or more');
      break;
    case 'damage_rider':
      if (need('dice', 'Say the dice, such as 1d6') && !/^[1-9]\d?d[1-9]\d{0,2}(\s*[+-]\s*(\d+|[1-9]\d?d[1-9]\d{0,2}))*$/i.test(e.dice)
        && classFormula(e.dice) === null) bad('dice', 'Dice such as 1d6, 2d8 or 1d8+2');
      need('trigger', 'Choose when it counts');
      break;
    case 'crit_range':
      if (need('range', 'Say the lowest roll that is critical') && !isWhole(Number(e.range), 2, 19)) bad('range', 'A whole number from 2 to 19');
      break;
    case 'resistance': case 'immunity': case 'vulnerability':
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

/** What is wrong with a rule on an item, as effectProblems() says it. */
export function itemProblems(e) {
  if (!ITEM_TYPES[e?.type]) return [{ field: 'type', say: 'An item cannot have this kind of rule', code: `unknown effect type "${e?.type}"` }];
  const out = effectProblems(e);
  if (e.type === 'resource' && e.regain && !/^[1-9]\d?d[1-9]\d{0,2}(?:\s*[+-]\s*\d+)?$/i.test(e.regain)) out.push({ field: 'regain', say: 'Dice such as 1d3 or 1d6+2. Leave it empty for all of them', code: 'resource: regain' });
  if (e.heals && !/^[1-9]\d?d[1-9]\d{0,2}(?:\s*[+-]\s*\d+)?$/i.test(e.heals)) out.push({ field: 'heals', say: 'Dice such as 2d4+2', code: 'action_option: heals' });
  if (e.lays) {
    if (!(e.lays.minutes >= 1)) out.push({ field: 'lays', say: 'Say how many minutes it works', code: 'action_option: minutes' });
    for (const x of e.lays.effects || []) for (const p of itemProblems(x)) out.push({ field: 'lays', say: `${describeEffect(x)}: ${p.say}`, code: p.code });
  }
  return out;
}

/** Structural validation. Returns [] when the effect is well-formed. */
export function validateEffect(effect) {
  if (!EFFECT_TYPES[effect?.type]) return [`unknown effect type "${effect?.type}"`];
  return effectProblems(effect).map((p) => p.code);
}
