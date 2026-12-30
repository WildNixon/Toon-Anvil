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

import { FORMULA_WORDS, oddWord, resolveFormula } from '../core/formula.js';
import { classFormula, CONDITIONS } from '../core/rules2024.js';
import { helpPlays } from '../sim/executable.js';

export { isActive, resolveFormula } from '../core/formula.js';

/** @typedef {{type:string, [k:string]:any}} Effect */

// `fields` says what the editor asks for, by kind of field (rule-form.js). Only
// what the sheet or the play screens act on is here; what counts in the balance
// measure alone is under `measured`. Every rule may also hang on a stance
// (requiresToggle), except the ones marked `always`.
// `thing` is what the form asks for on an item, where that is less.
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
    hint: 'A number, or an ability such as cha, added to saving throws: to all of them, or to the ones you choose',
    fields: { value: 'formula', abilities: 'abilities' },
    thing: { value: 'number' },
    example: { value: 1 },
  },
  initiative_bonus: {
    label: 'Bonus to Initiative',
    hint: 'A number, pb or an ability such as wis, added to the roll at the start of a fight',
    fields: { value: 'formula' },
    example: { value: 'pb' },
  },
  extra_attacks: {
    label: 'More attacks with one action',
    hint: 'How often the hero attacks with the Attack action. The most the hero has counts, so two of these do not add up',
    fields: { value: 'number' },
    example: { value: 2 },
  },
  attack_bonus: {
    label: 'Bonus to attack rolls',
    hint: 'A number or an ability added to the attack rolls you choose. Attack rolls of spells stay as they are',
    fields: { value: 'formula', weapons: 'weaponsFor' },
    example: { value: 1, weapons: 'any' },
  },
  damage_bonus: {
    label: 'Bonus to damage',
    hint: 'A number or an ability added to every hit, of the same type as the weapon. Without dice',
    fields: { value: 'formula', weapons: 'weaponsFor' },
    example: { value: 1, weapons: 'any' },
  },
  hp_bonus: {
    label: 'More Hit Points',
    hint: 'Added to the most Hit Points the hero can have, such as level for 1 at each level',
    fields: { value: 'formula' },
    example: { value: 'level' },
  },
  spell_dc: {
    label: 'Bonus to the spell save DC',
    hint: 'Foes save against a higher number. Attack rolls of spells stay as they are',
    fields: { value: 'formula' },
    example: { value: 1 },
  },
  speed_bonus: {
    label: 'More speed',
    hint: 'Feet added to the walking speed',
    fields: { value: 'formula', unless: 'unlessWorn' },
    example: { value: 10 },
  },
  half_proficiency: {
    label: 'Half proficiency',
    hint: 'Half the proficiency bonus for every skill the hero is not proficient in',
    fields: {},
    example: {},
  },
  // A question for the hero in Build. A class of the table's own asks more of them (class.js); here it is this one.
  choice: {
    label: 'Expertise',
    hint: 'Skills in which the proficiency bonus counts twice. The player chooses them in Build, from the skills the hero is proficient in',
    always: true,
    fields: { count: 'picks' },
    example: { key: 'expertise-gift', name: 'Expertise', from: 'expertise', count: [[1, 2]] },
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
    fields: { dice: 'dice', damageType: 'damageType?', oncePerTurn: 'boolean', cost: 'costOrSlot' },
    measured: { trigger: 'trigger' },
    example: { trigger: 'on_hit', dice: '1d6', damageType: 'force' },
  },
  // A button too, for nobody but the table knows that a blow has landed. Once a turn unless it says otherwise.
  hit_effect: {
    label: 'A saving throw on a hit',
    hint: 'After a hit the foe makes a saving throw or has a condition until the end of the next turn. A button on the sheet, with a price if you like',
    fields: { save: 'save', conditions: 'conditionsLower', once: 'boolean', cost: 'cost' },
    example: { save: { ability: 'con', dc: 'spell' }, conditions: ['poisoned'], once: true },
  },
  // What the hero gets, and nobody else: friend_help is for the others.
  self_help: {
    label: 'Hit Points for the hero',
    hint: 'Temporary Hit Points or healing for the hero alone. A button on the sheet that rolls it, writes it down and takes its price',
    fields: { gives: 'selfGives', amount: 'grows', when: 'selfWhen', once: 'boolean', cost: 'cost' },
    example: { gives: 'temp', amount: 'pb', when: 'kill' },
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
    fields: { name: 'string', options: 'toggleOptions', cost: 'cost', action: 'stanceAction', endsOnRest: 'boolean' },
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
  // What only the test fights play (app/sim/friends.js). The sheet of the hero
  // has nowhere to write what a friend gets, so live.js never counts it.
  friend_help: {
    label: 'Help for friends',
    hint: 'What the hero gives the others: an attack, a bonus, Hit Points. Only "Measure balance" and "Balance all" count it. The sheet shows the words',
    always: true,
    fields: { gives: 'helpGives', amount: 'grows', types: 'damageTypes', abilities: 'abilities', to: 'helpTo', feet: 'number?', when: 'helpWhen', lasts: 'helpLasts',
              cost: 'cost', react: 'boolean', once: 'boolean', self: 'boolean', conc: 'boolean' },
    example: { gives: 'temp', amount: '1d6', to: 1, when: 'bonus' },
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

export const DAMAGE = ['acid', 'bludgeoning', 'cold', 'fire', 'force', 'lightning', 'necrotic', 'piercing',
  'poison', 'psychic', 'radiant', 'slashing', 'thunder'];
export const SPEEDS = [['walk', 'Walking'], ['fly', 'Flying'], ['climb', 'Climbing'], ['swim', 'Swimming'], ['burrow', 'Burrowing']];
/** What extra damage counts on. */
export const TRIGGERS = { on_hit: 'Any hit', unarmed_hit: 'A hit with an unarmed strike' };
/** What a Reaction waits for, and what it does. */
export const REACTS = { hit_by_attack: 'An attack hits you', takes_damage: 'You take damage', missed_by_attack: 'An attack misses you',
  ally_damaged: 'An ally is hurt', roll_made: 'Somebody rolls', spell_targeted: 'A spell is cast at you',
  targeted_pre_roll: 'You are attacked, before the roll', other: 'Something else' };
export const ANSWERS = { halve: 'It halves the damage', dice: 'It takes dice off the damage', resist: 'It gives resistance',
  counterattack: 'It strikes back', other: 'Something else' };

/** What a friend gets, by the word of the rule. `amount`: must it say how much. */
export const HELP_GIVES = {
  strike: 'An attack at once', temp: 'Temporary Hit Points', heal: 'Hit Points back',
  hit: 'A bonus to attack rolls', edge: 'Advantage on attack rolls', damage: 'Extra damage on a hit',
  ac: 'A bonus to Armor Class', save: 'A bonus to saving throws', sure: 'Advantage on saving throws',
  roll: 'A bonus to a roll that failed', again: 'A failed saving throw rolled again',
  foil: "A lower roll for a foe's hit", less: 'Less damage from a blow', half: 'Resistance to damage',
  ward: 'Disadvantage for whoever attacks them', move: 'A move',
};
export const HELP_NEEDS = new Set(['temp', 'heal', 'hit', 'damage', 'ac', 'save', 'roll', 'foil']);
/** When it happens. The first five take a part of the hero's turn. */
export const HELP_WHEN = {
  bonus: 'As a Bonus Action', action: 'As an action', magic: 'As a Magic action', forgo: "In place of one of the hero's attacks",
  always: 'Always, while the hero is up', hit: 'When the hero hits', turn: "At the start of the hero's turn", initiative: 'When a fight begins',
  rest: 'After a rest', slot: 'When the hero spends a spell slot', healing: 'When the hero heals somebody', cantrip: 'When the hero casts a cantrip',
  hurt: 'When a friend is hurt', struck: 'When an attack hits a friend', miss: 'When a friend misses', theirhit: 'When a friend hits', failed: 'When a friend fails a saving throw',
};
export const HELP_LASTS = { next: 'For one roll', round: "Until the hero's next turn", fight: 'For the whole fight' };

/** What a hero gives themselves, and when. The first three take a part of the turn. */
export const SELF_GIVES = { temp: 'Temporary Hit Points', heal: 'Hit Points back' };
export const SELF_WHEN = {
  bonus: 'As a Bonus Action', action: 'As an action', magic: 'As a Magic action',
  hit: 'When the hero hits', kill: 'When the hero brings a foe to 0 Hit Points', turn: "At the start of the hero's turn", initiative: 'When a fight begins',
};

/* ------------------------------------------------------------------ */
/* helpers                                                             */
/* ------------------------------------------------------------------ */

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
  const odd = oddWord(src, columns || []);
  if (odd) return `"${odd}" is not a word it knows. Use level, pb, ${[...own('number'), 'or str'].join(', ')}, dex, con, int, wis, cha`;
  const sum = src.replace(/[a-z_]+/gi, '(3)');
  // Two values side by side would be read as one number, or not at all.
  if (!/^[\d+\-*/(). ]+$/.test(sum) || /[\d)]\s+[\d(]|\)\(|\d\(|\)\d|\/\/|\*\*/.test(sum)) return 'This does not add up. Try "pb + cha" or "level / 2"';
  try {
    // eslint-disable-next-line no-new-func
    return Number.isFinite(Function(`"use strict";return (${sum})`)()) ? null : 'This divides by zero';
  } catch { return 'This does not add up. Try "pb + cha" or "level / 2"'; }
}

/** Which attacks a bonus is for. Without one it is fists too. */
export const WEAPONS_FOR = { any: 'Attacks with a weapon', melee: 'Melee attacks with a weapon', ranged: 'Ranged attacks with a weapon', '': 'Attacks with a weapon or a fist' };
const WITH = { any: ' with a weapon', melee: ' with a melee weapon', ranged: ' with a ranged weapon' };
/** What must not be worn, by the names derive() knows. */
export const UNLESS_WORN = { heavy: 'not in heavy armour', armor: 'not in armour', 'armor or shield': 'without armour and shield' };
/** "+2", "+wis (at least 1)", or "+10 from level 2, 20 from level 6". */
const plus = ({ value, min }) => (Array.isArray(value) ? `+${value.map((s) => [].concat(s)).map(([l, n]) => `${n} from level ${l}`).join(', ')}` : `${/^-/.test(value) ? '' : '+'}${value}`)
  + (min !== undefined ? ` (at least ${min})` : '');

/** "1d8, 1d10 from level 10". */
const grown = (amount) => (Array.isArray(amount) ? amount.map(([l, n], i) => (i ? `${n} from level ${l}` : n)).join(', ') : amount);
const priceTag = (cost) => (cost ? ` - ${cost.amount} ${cost.resource}` : '');
const DC_WORDS = (dc) => (typeof dc === 'number' ? ` DC ${dc}` : ABILITY.test(dc) ? ` DC 8 + pb + ${dc}` : '');

/** A one-line human description of an effect, for the mapping editor. */
export function describeEffect(effect) {
  const t = Object.hasOwn(EFFECT_TYPES, effect.type) ? EFFECT_TYPES[effect.type] : null;
  if (!t) return effect.type;
  switch (effect.type) {
    case 'ac_formula':
      return `AC = ${effect.base} + ${(effect.ability || '').toUpperCase()} mod`
        + (effect.secondAbility ? ` + ${effect.secondAbility.toUpperCase()} mod` : '')
        + (effect.allowShield ? ' (shield allowed)' : '');
    case 'ac_bonus':
      return `+${effect.value} to Armor Class${effect.needsArmor === false ? '' : ' while armour is worn'}`;
    case 'save_bonus': return `${plus(effect)} to ${effect.abilities?.length ? `${effect.abilities.map((a) => a.toUpperCase()).join(', ')} ` : ''}saving throws`;
    case 'initiative_bonus': return `${plus(effect)} to Initiative`;
    case 'extra_attacks': return `${effect.value} attacks with the Attack action`;
    case 'attack_bonus': return `${plus(effect)} to attack rolls${WITH[effect.weapons] || ''}`;
    case 'damage_bonus': return `${plus(effect)} to damage${WITH[effect.weapons] || ''}`;
    case 'hp_bonus': return `${plus(effect)} Hit Points`;
    case 'spell_dc': return `${plus(effect)} to the spell save DC`;
    case 'speed_bonus': return `${Array.isArray(effect.value) ? `Feet of speed: ${plus(effect)}` : `${plus(effect)} feet of speed`}${effect.unless ? `, ${UNLESS_WORN[effect.unless] || effect.unless}` : ''}`;
    case 'half_proficiency': return 'Half the proficiency bonus on skills without proficiency';
    case 'choice': return effect.from === 'expertise' ? `Expertise in ${effect.only?.length ? effect.only.join(', ') : `${(effect.count || [[1, 1]]).map(([l, n], i) => (i ? `${n} from level ${l}` : n)).join(', ')} of the hero's skills`}` : effect.name || t.label;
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
        : 'on a hit'}${effect.oncePerTurn ? ', once a turn' : ''}${effect.cost ? ` - ${effect.cost.slot ? `a spell slot of level ${effect.cost.slot} or higher` : `${effect.cost.amount} ${effect.cost.resource}`}` : ''}`;
    case 'hit_effect':
      return `On a hit${effect.once === false ? '' : ', once a turn'}: ${(effect.save?.ability || '').toUpperCase()} save${DC_WORDS(effect.save?.dc)} or ${(effect.conditions || []).join(' and ')}${priceTag(effect.cost)}`;
    case 'self_help':
      return `${SELF_GIVES[effect.gives] || effect.gives} for the hero: ${grown(effect.amount)}${effect.min ? `, at least ${effect.min}` : ''}. ${SELF_WHEN[effect.when] || effect.when}${effect.once ? ', once a turn' : ''}${priceTag(effect.cost)}`;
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
      return `Toggle "${effect.name}": ${(effect.options || []).map((o) => o.label).join(' / ')}${effect.cost ? ` - ${effect.cost.amount} ${effect.cost.resource}` : ''}`;
    case 'trigger':
      return `On a natural ${(effect.natRange || [1]).join(' or ')}: roll on ${effect.rollTable
        ? `"${effect.rollTable}"` : 'the table of this subclass'}`;
    case 'reaction_option': return `Reaction: ${effect.name}`;
    case 'friend_help': {
      const much = grown(effect.amount);
      const who = effect.to === 'all' ? 'every friend near' : Number(effect.to) === 1 || !effect.to ? 'one friend' : `up to ${effect.to} friends`;
      return `Help for ${who}${effect.self ? ' and the hero' : ''}: ${HELP_GIVES[effect.gives] || effect.gives}${much ? ` (${much}${effect.min ? `, at least ${effect.min}` : ''})` : ''}${effect.types?.length ? ` (${effect.types.join(', ')})` : ''}${effect.abilities?.length ? ` (${effect.abilities.map((a) => a.toUpperCase()).join(', ')})` : ''}. ${HELP_WHEN[effect.when] || effect.when}`
        + (effect.react ? ', with a Reaction' : '') + (effect.cost ? ` - ${effect.cost.amount} ${effect.cost.resource}` : '');
    }
    case 'narrative_only':  return 'Text only';
    default: return t.label;
  }
}

/** The most a sum comes to: at the first level and the last, with the lowest abilities and the highest. */
const sumMost = (sum, columns) => Math.max(...[1, 20].flatMap((level) => [8, 20].map((score) => Math.abs(resolveFormula(sum, {
  level, proficiencyBonus: level === 1 ? 2 : 6, columns: columns || [], abilities: Object.fromEntries(['str', 'dex', 'con', 'int', 'wis', 'cha'].map((a) => [a, score])) })))));
const DICE = /\b\d{0,2}d(?:4|6|8|10|12|20)\b/g;
const MOST_AT_ONCE = 500;
/** Are the dice of a sum added, each by itself? `sum` has # for each of them. The sheet and the fights throw them and add the rest. */
function diceAdded(sum) {
  let [depth, sign, term] = [0, '+', ''];
  const right = () => !term.includes('#') || (term.trim() === '#' && sign === '+');
  for (const c of sum) {
    if (depth === 0 && (c === '+' || c === '-')) { if (!right()) return false; [sign, term] = [c, '']; continue; }
    depth += c === '(' ? 1 : c === ')' ? -1 : 0;
    term += c;
  }
  return right();
}

/** What is wrong with "1d6 + cha", or with a number that grows by the level, or null. */
function amountProblem(said, columns, slot) {
  if (Array.isArray(said)) {
    if (!said.length || !said.every((s, i) => Array.isArray(s) && isWhole(s[0], 1, 20) && (!i || s[0] > said[i - 1][0]))) return 'Levels from 1 to 20, the lowest first, such as "1d8, 10: 1d10"';
    return said.map(([, v]) => amountProblem(String(v), columns, slot)).find(Boolean) || null;
  }
  if (typeof said !== 'string' && typeof said !== 'number') return 'A number, or a sum such as 1d8 + cha';
  // `die` is what stands for dice.
  const as = (die) => String(said).replace(DICE, die).replace(/[a-z_]+/gi, (w) => (isDieColumn(w, columns) ? die(w) : slot && w === 'slot' ? '9' : w));
  const bare = as(() => '3');
  const wrong = formulaProblem(bare, columns);
  if (wrong) return /\d*d\d/.test(bare) ? 'Dice such as 1d6, 2d8 or 1d8 + cha' : wrong;
  if (!diceAdded(as(() => '#'))) return 'Dice can only be added, such as 2d6 + 3. For twice 1d6 write 2d6';
  const most = sumMost(as((d) => { const [n, sides] = /^\d*d\d+$/.test(d) ? d.split('d') : [1, 12]; return String((Number(n) || 1) * sides); }), columns);
  return most > MOST_AT_ONCE ? `That can come to ${most}, and ${MOST_AT_ONCE} is the most` : null;
}

/** A list or a number is no word, though a pattern takes ["wis"] for "wis". */
const ABILITY = { test: (x) => typeof x === 'string' && /^(str|dex|con|int|wis|cha)$/.test(x) };
const DIE = /^[1-9]\d?d[1-9]\d{0,2}$/;
/** "spark_die", or "2 spark_die". */
const isDieColumn = (said, columns) => (columns || []).some((c) => c.kind === 'die' && c.key === /^(?:[1-9]\d? )?([a-z_]+)$/.exec(said)?.[1]);
/** What is wrong with a bonus: a whole number up to `most`, a sum such as "pb + cha", or [[level, number], ...]. */
function bonusProblem(said, most, columns) {
  if (Array.isArray(said)) {
    if (!said.length || !said.every((s, i) => Array.isArray(s) && isWhole(s[0], 1, 20) && (!i || s[0] > said[i - 1][0]))) return 'Levels from 1 to 20, the lowest first';
    return said.map(([, v]) => bonusProblem(v, most, columns)).find(Boolean) || null;
  }
  if (/^[+-]?[\d.]+$/.test(String(said).trim())) return isWhole(Number(said), 1, most) ? null : `A whole number from 1 to ${most}`;
  if (typeof said !== 'string') return 'A number, or a sum such as pb';
  const wrong = formulaProblem(said, columns);
  const [top, ceiling] = [wrong ? 0 : sumMost(said, columns), Math.max(20, most)];
  return wrong || (top > ceiling ? `That can come to ${top}, and ${ceiling} is the most` : null);
}
const MOST = { save_bonus: 5, initiative_bonus: 20, attack_bonus: 10, damage_bonus: 20, hp_bonus: 200, spell_dc: 5, speed_bonus: 120 };
const isWhole = (v, lo, hi) => Number.isInteger(v) && v >= lo && v <= hi;

const isWord = (x) => typeof x === 'string' && x.trim() !== '';
const isThing = (x) => typeof x === 'object' && x !== null && !Array.isArray(x);
const listOf = (is) => (x) => Array.isArray(x) && x.every(is);
const isText = (x) => typeof x === 'string';
const isSteps = listOf((s) => Array.isArray(s) && s.length === 2);
const KNOWN_CONDITIONS = new Set(CONDITIONS.map((c) => c.toLowerCase()));
/** How a field has to be written, by its kind in EFFECT_TYPES. A file that somebody pastes can hold anything, and the sheet reads it as it stands. */
const SHAPES = {
  ...Object.fromEntries(['string', 'text', 'ability', 'ability?', 'die', 'dice', 'damageType', 'damageType?', 'weaponsFor', 'unlessWorn', 'recharge', 'actionType', 'speedMode', 'profKind',
    'rollMode', 'trigger', 'rollTable', 'reactionTrigger', 'selfGives', 'selfWhen', 'helpGives', 'helpWhen', 'helpLasts', 'stanceAction'].map((kind) => [kind, isText])),
  ...Object.fromEntries(['abilities', 'damageTypes', 'conditions', 'conditionsLower', 'scopeList', 'profValues'].map((kind) => [kind, listOf(isWord)])),
  save: (x) => isThing(x) && [x.ability, x.dc].every((v) => v === undefined || v === null || isText(v) || typeof v === 'number') && typeof x.ability !== 'number',
  cost: isThing, costOrSlot: isThing,
  response: (x) => isThing(x) && (x.dice === undefined || x.dice === null || isText(x.dice)),
  formula: (x) => isText(x) || typeof x === 'number' || isSteps(x),
  toggleOptions: listOf((o) => isThing(o) && isWord(o.key) && (o.label === undefined || isText(o.label))),
  tableEntries: listOf(isThing), natNumbers: Array.isArray,
  spellTable: (x) => isThing(x) && Object.values(x).every(listOf(isText)),
};
/** The fields that are there and are no such thing. */
function misshapen(e) {
  const { fields = {}, measured = {} } = Object.hasOwn(EFFECT_TYPES, e.type) ? EFFECT_TYPES[e.type] : {};
  return Object.entries({ name: 'string', text: 'text', key: 'string', requiresToggle: 'string', ...fields, ...measured })
    .filter(([field, kind]) => e[field] !== undefined && e[field] !== null && Object.hasOwn(SHAPES, kind) && !SHAPES[kind](e[field])).map(([field]) => field);
}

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
  for (const field of misshapen(e)) bad(field, 'This is not written in a way the sheet can read');
  if (out.length) return out;
  // What any kind of rule may carry is checked here, once for all of them. A price is a pool by its name and a whole number of it, or a slot for a blow.
  if (e.cost && !(e.type === 'damage_rider' && e.cost.slot !== undefined) && !(isWord(e.cost.resource) && isWhole(e.cost.amount, 1, 20))) bad('cost', 'Say what it costs and how many, a whole number from 1');
  if (e.min !== undefined && !isWhole(e.min, 0, 20)) bad(['amount', 'max'].find((field) => e[field] !== undefined) || 'value', 'The least it gives is a whole number');
  if (e.feet !== undefined && e.feet !== null && !(Array.isArray(e.feet) ? e.feet.length && e.feet.every((s, i) => Array.isArray(s) && isWhole(s[0], 1, 20) && Number(s[1]) > 0 && (!i || s[0] > e.feet[i - 1][0])) : Number(e.feet) > 0)) bad('feet', 'A number of feet, such as 30');
  switch (e.type) {
    case 'ac_formula':
      if (need('base', 'Say the number it starts from') && !isWhole(e.base, 1, 30)) bad('base', 'A whole number from 1 to 30');
      if (need('ability', 'Choose an ability') && !ABILITY.test(e.ability)) bad('ability', 'Choose an ability');
      break;
    case 'save_bonus': case 'initiative_bonus': case 'attack_bonus': case 'damage_bonus': case 'hp_bonus': case 'spell_dc': case 'speed_bonus': {
      const wrong = need('value', 'Say how much') && bonusProblem(e.value, MOST[e.type], columns);
      if (wrong) bad('value', wrong);
      if (e.abilities !== undefined && !(Array.isArray(e.abilities) && e.abilities.length && e.abilities.every((a) => ABILITY.test(a)))) bad('abilities', 'Choose at least one ability');
      if (e.weapons !== undefined && !(e.weapons && Object.hasOwn(WEAPONS_FOR, e.weapons))) bad('weapons', 'Choose which attacks');
      if (e.unless !== undefined && !Object.hasOwn(UNLESS_WORN, e.unless)) bad('unless', 'Choose what must not be worn');
      break;
    }
    case 'extra_attacks':
      if (need('value', 'Say how many') && !isWhole(e.value, 2, 4)) bad('value', 'A whole number from 2 to 4');
      if (e.weapons !== undefined && e.weapons !== 'pact') bad('weapons', 'It counts for every attack');
      break;
    // Other questions belong to a class and are checked there.
    case 'choice':
      if (e.from !== 'expertise') break;
      need('key', 'Give it a name');
      need('name', 'Give it a name');
      if (!Array.isArray(e.count) || !e.count.length || !e.count.every((s, i) => Array.isArray(s) && isWhole(s[0], 1, 20) && isWhole(s[1], 1, 6) && (!i || s[0] > e.count[i - 1][0]))) bad('count', 'A whole number from 1 to 6');
      if (e.only !== undefined && !(Array.isArray(e.only) && e.only.length)) bad('count', 'Name at least one skill');
      break;
    case 'ac_bonus':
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
      break;
    case 'damage_rider':
      if (need('dice', 'Say the dice, such as 1d6') && !/^[1-9]\d?d[1-9]\d{0,2}(\s*[+-]\s*(\d+|[1-9]\d?d[1-9]\d{0,2}))*$/i.test(e.dice)
        && classFormula(e.dice) === null && !isDieColumn(e.dice, columns)) bad('dice', 'Dice such as 1d6, 2d8 or 1d8+2');
      need('trigger', 'Choose when it counts');
      if (e.cost?.slot !== undefined && (e.cost.resource || !isWhole(e.cost.slot, 1, 9))) bad('cost', 'Say the level of the slot, from 1 to 9');
      break;
    case 'hit_effect':
      if (!ABILITY.test(e.save?.ability || '')) bad('save', 'Choose what the foe saves with');
      else if (e.save.dc !== undefined && e.save.dc !== 'spell' && !ABILITY.test(e.save.dc) && !isWhole(e.save.dc, 1, 30)) bad('save', 'The DC is that of the spells, an ability or a number');
      if (!(e.conditions || []).length || !e.conditions.every((c) => KNOWN_CONDITIONS.has(c.toLowerCase()))) bad('conditions', 'Choose at least one condition');
      if (e.once !== undefined && typeof e.once !== 'boolean') bad('once', 'Yes or no');
      break;
    case 'self_help':
      if (need('gives', 'Choose what it gives') && !Object.hasOwn(SELF_GIVES, e.gives)) bad('gives', 'Choose what it gives');
      if (need('when', 'Choose when it happens') && !Object.hasOwn(SELF_WHEN, e.when)) bad('when', 'Choose when it happens');
      if (need('amount', 'Say how much, such as 1d6 or pb') && amountProblem(e.amount, columns)) bad('amount', amountProblem(e.amount, columns));
      if (e.once !== undefined && typeof e.once !== 'boolean') bad('once', 'Yes or no');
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
      if (e.action !== undefined && !/^(?:bonus|action|magic|free)$/.test(e.action)) bad('action', 'Choose what it takes: a Bonus Action, an action or nothing');
      if (e.endsOnRest !== undefined && typeof e.endsOnRest !== 'boolean') bad('endsOnRest', 'Yes or no');
      break;
    case 'trigger':
      need('on', 'Say when it happens');
      if (e.natRange && !(e.natRange.length && e.natRange.every((n) => isWhole(n, 1, 20)))) bad('natRange', 'Numbers from 1 to 20, such as 1, 2');
      break;
    case 'reaction_option':
      need('name', 'Give it a name');
      if (isWord(e.response?.dice) && amountProblem(e.response.dice, columns)) bad('response', amountProblem(e.response.dice, columns));
      break;
    case 'friend_help': {
      if (need('gives', 'Choose what they get') && !Object.hasOwn(HELP_GIVES, e.gives)) bad('gives', 'Choose what they get');
      if (need('when', 'Choose when it happens') && !Object.hasOwn(HELP_WHEN, e.when)) bad('when', 'Choose when it happens');
      // A move is known and named, though nothing plays it.
      if (Object.hasOwn(HELP_GIVES, e.gives) && Object.hasOwn(HELP_WHEN, e.when) && e.gives !== 'move' && !helpPlays(e)) bad('when', 'No fight plays this gift at that moment. Choose another moment');
      const much = e.amount !== undefined && e.amount !== null && String(e.amount).trim() !== '';
      if (HELP_NEEDS.has(e.gives) && !much) bad('amount', 'Say how much, such as 1d6 or pb');
      else if (much && amountProblem(e.amount, columns, e.when === 'slot')) bad('amount', amountProblem(e.amount, columns, e.when === 'slot'));
      if (e.to !== undefined && e.to !== 'all' && (Array.isArray(e.to) || String(e.to).trim() === '' || formulaProblem(e.to, columns))) bad('to', 'A number, "all", or a sum such as pb');
      if (e.abilities !== undefined && !(Array.isArray(e.abilities) && e.abilities.every((a) => ABILITY.test(a)))) bad('abilities', 'Choose at least one ability');
      if (e.lasts && !Object.hasOwn(HELP_LASTS, e.lasts)) bad('lasts', 'Choose how long it lasts');
      break;
    }
    default: break;
  }
  return out;
}

/** Structural validation. Returns [] when the effect is well-formed. */
export function validateEffect(effect, columns = []) {
  if (!Object.hasOwn(EFFECT_TYPES, effect?.type ?? '') || (effect.type === 'choice' && effect.from !== 'expertise')) return [`unknown effect type "${effect?.type}"`];
  return effectProblems(effect, columns).map((p) => p.code);
}
