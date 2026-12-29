/**
 * The hero a simulated campaign begins with: the standard array in the order
 * its class cares for, and a starting kit. Both test campaigns begin here
 * (campaign.js and hero.js), so it knows neither.
 */

import { derive } from '../core/derive.js';
import { STANDARD_ARRAY } from '../core/rules2024.js';
import { kitOf, priorityOf } from './ownhero.js';

/** Ability priority per class, used to assign the standard array. */
export const PRIORITY = {
  barbarian: ['str', 'con', 'dex', 'wis', 'cha', 'int'],
  bard: ['cha', 'dex', 'con', 'wis', 'int', 'str'],
  cleric: ['wis', 'con', 'str', 'dex', 'cha', 'int'],
  druid: ['wis', 'con', 'dex', 'int', 'cha', 'str'],
  fighter: ['str', 'con', 'dex', 'wis', 'cha', 'int'],
  monk: ['dex', 'wis', 'con', 'str', 'cha', 'int'],
  paladin: ['str', 'cha', 'con', 'wis', 'dex', 'int'],
  ranger: ['dex', 'wis', 'con', 'str', 'int', 'cha'],
  rogue: ['dex', 'con', 'int', 'wis', 'cha', 'str'],
  sorcerer: ['cha', 'con', 'dex', 'wis', 'int', 'str'],
  warlock: ['cha', 'con', 'dex', 'wis', 'int', 'str'],
  wizard: ['int', 'con', 'dex', 'wis', 'cha', 'str'],
};

/**
 * Starting kit by class.
 *
 * Without this every martial fights bare-handed for 1 damage and dies at level
 * 1, while casters cantrip along fine - which would read as "martials are
 * terrible" when it actually means "the simulator forgot to arm them".
 *
 * Monks and Barbarians are deliberately left unarmoured so their Unarmored
 * Defense actually applies, which is the whole point of those features.
 */
const KIT = {
  barbarian: { weapon: 'Greataxe', armor: null },
  bard:      { weapon: 'Rapier', armor: 'Leather Armor' },
  cleric:    { weapon: 'Mace', armor: 'Chain Shirt' },
  druid:     { weapon: 'Quarterstaff', armor: 'Leather Armor' },
  fighter:   { weapon: 'Greatsword', armor: 'Chain Mail' },
  monk:      { weapon: null, armor: null },
  paladin:   { weapon: 'Longsword', armor: 'Chain Mail' },
  ranger:    { weapon: 'Longbow', armor: 'Studded Leather Armor' },
  rogue:     { weapon: 'Shortsword', armor: 'Leather Armor' },
  sorcerer:  { weapon: 'Dagger', armor: null },
  warlock:   { weapon: 'Dagger', armor: 'Leather Armor' },
  wizard:    { weapon: 'Dagger', armor: null },
};

function startingInventory(kit, equipment) {
  const items = [];
  const find = (list, name) => (list || []).find((x) => x.name === name);

  if (kit.weapon) {
    const w = find(equipment?.weapons, kit.weapon);
    if (w) {
      items.push({
        id: `w-${w.id}`, name: w.name, kind: 'weapon', qty: 1, equipped: true,
        damage: w.damage, properties: w.properties, mastery: w.mastery,
        category: w.category, weight: w.weight,
      });
    }
  }
  if (kit.armor) {
    const a = find(equipment?.armor, kit.armor);
    if (a) {
      items.push({
        id: `a-${a.id}`, name: a.name, kind: 'armor', qty: 1, equipped: true,
        ac: a.ac, category: a.category, weight: a.weight,
      });
    }
  }
  return items;
}

/** The record of a class that is not one of the twelve, or null for one that is. */
export function ownClass(classId, sources) {
  if (PRIORITY[classId]) return null;
  const cls = (sources.classes || []).find((c) => c.id === classId);
  if (!cls) throw new Error(`The class "${classId}" is not among the rules here, so nobody can play it.`);
  if (!priorityOf(cls)) throw new Error(`${cls.name || classId} does not say its main ability, so nobody can play it.`);
  return cls;
}

export function makeCharacter(classId, subclassId, level, sources, opts = {}) {
  const own = ownClass(classId, sources);
  const sub = own && (sources.homebrew || []).find((h) => h.id === subclassId);
  const priority = own ? priorityOf(own, sub) : PRIORITY[classId];
  const abilities = {};
  priority.forEach((ab, i) => { abilities[ab] = STANDARD_ARRAY[i]; });

  const cls = (sources.classes || []).find((c) => c.id === classId);
  const hitDie = cls?.hitDie || 8;

  const hero = {
    id: `sim-${classId}-${subclassId || 'none'}-${level}`,
    name: `${classId}/${subclassId || 'base'}`,
    ruleset: '2024',
    classes: [{ class: classId, subclass: subclassId, level }],
    abilities,
    skills: (cls?.savingThrows || []).slice(0, 2),
    feats: [],
    hp: {},
    hitDice: { die: hitDie, remaining: level },
    inventory: opts.inventory || startingInventory(own ? kitOf(own, sub) : KIT[classId], sources.equipment),
    currency: { gp: 10 + level * 50 },
    spells: { prepared: [], known: [] },
    slotState: {},
    resourceState: {},
    toggles: {},
    conditions: [],
    exhaustion: 0,
    deathSaves: { successes: 0, failures: 0 },
    campaignId: 'sim',
  };
  fillHp(hero, sources);
  return hero;
}

/**
 * Full hit points, by the sheet's own arithmetic. The simulator had a copy of
 * it, and the copy did not know that a level 20 barbarian's Constitution goes
 * up by 4, or that a draconic sorcerer has a hit point more each level.
 */
export function fillHp(character, sources, sheetOf = (ch) => derive(ch, sources)) {
  const { max } = sheetOf(character).hp;
  character.hp = { temp: 0, ...character.hp, max, current: max };
}

/** Return a homebrew list with one effect removed, for paired ablation. */
export function ablateEffect(homebrew, ablate) {
  return (homebrew || []).map((brew) => {
    if (brew.id !== ablate.brewId) return brew;
    return {
      ...brew,
      features: brew.features.map((f) => {
        if (f.id !== ablate.featureId) return f;
        return {
          ...f,
          effects: (f.effects || []).filter(
            (e, i) => !(e.type === ablate.effectType
              && (ablate.effectIndex === undefined || i === ablate.effectIndex)),
          ),
        };
      }),
    };
  });
}
