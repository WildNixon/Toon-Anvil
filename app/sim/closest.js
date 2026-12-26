/**
 * Which standard class a class of your own is most like, and why, in words.
 *
 * It goes by what a class does and never by its name: main ability, hit die,
 * saving throws, armour, weapons, magic, a second attack, help for others. The
 * weights are a house choice, for the SRD says nothing about it. What the DM
 * chose wins over the reckoning, and so does what the record says of itself.
 *
 * Pure: the class review asks it without loading the simulator.
 */

import { ABILITIES, ABILITY_NAMES, CASTER_PROGRESSION } from '../core/rules2024.js';
import { inWords } from '../core/store.js';

/** How much each trait counts. How a class fights is three of them, 5 of 13. */
const WEIGHT = { ability: 3, die: 2, saves: 1, armour: 1.5, weapons: 0.5, magic: 2.5, strikes: 1.5, helps: 1 };
/** Nearer to the first than this is as good a match: one trait of the smaller ones decides between them. */
const TIE = 0.08;
/** Less alike than this, the first is only the least unlike. */
export const FAR = 0.62;

const ARMOUR = ['no', 'light', 'medium', 'heavy'];
const WEAPONS = ['no', 'simple', 'some martial', 'martial'];
const HEALS = /^(cure wounds|healing word)$/i;
/** A feature for somebody else: Bardic Inspiration, an aura, a rally. */
const FOR_OTHERS = /\b(?:all(?:y|ies)|friendly creatures?|another creature|willing creatures?)\b/i;
/** Features every class has, or whose words are in another place. */
export const COMMON = /^(ability score (improvement|increase)|epic boon|spellcasting|pact magic|(\S+ ){0,3}subclass( feature)?|weapon mastery|extra attack)\b/i;

const said = (text) => String(text || '').trim();
const castsAsOf = (cls) => cls.casting?.castsAs || cls.castsAs || null;

/** 'full', 'half', 'short' (all back on a short rest), 'none'. */
function magicOf(cls) {
  const points = cls.casting?.points;
  if (points) {
    const pool = (cls.features || []).flatMap((f) => f.effects || []).find((e) => e.type === 'resource' && e.name === points.pool);
    return pool && pool.recharge !== 'short' ? 'full' : 'short';
  }
  const as = cls.custom ? castsAsOf(cls) : cls.id;
  if (as === 'warlock') return 'short';
  const rate = CASTER_PROGRESSION[as];
  return rate === 1 ? 'full' : rate ? 'half' : 'none';
}

/** The main abilities of a class, in its own order: 'Strength or Dexterity' -> ['str', 'dex']. */
export function mainAbilities(cls) {
  const text = said(cls.primaryAbility);
  const named = ABILITIES.map((a) => [a, text.search(new RegExp(`\\b(${ABILITY_NAMES[a]}|${a})\\b`, 'i'))])
    .filter(([, at]) => at >= 0).sort((a, b) => a[1] - b[1]).map(([a]) => a);
  if (named.length) return named;
  if (ABILITIES.includes(cls.casting?.ability)) return [cls.casting.ability];
  for (const f of cls.features || []) {
    const dc = /\b8 plus your (Str|Dex|Con|Int|Wis|Cha)\w* modifier/i.exec(f.text || '');
    if (dc) return [dc[1].toLowerCase()];
  }
  return [];
}

/** What is compared. A trait the record does not say is null, and is not counted. */
export function traitsOf(cls) {
  const armour = said(cls.armorTraining);
  const arms = said(cls.weaponProficiencies);
  const features = (cls.features || []).filter((f) => !COMMON.test(f.name || ''));
  const forOthers = features.filter((f) => FOR_OTHERS.test(f.text || '')).length;
  const heals = (cls.spellList || []).some((s) => HEALS.test(s.name));
  return {
    ability: mainAbilities(cls),
    needs: / and /i.test(said(cls.primaryAbility)) ? mainAbilities(cls).length : 1,
    die: Number(cls.hitDie) || null,
    saves: cls.savingThrows?.length ? cls.savingThrows : null,
    armour: armour ? ARMOUR.reduce((top, word, i) => (new RegExp(`\\b${word}\\b`, 'i').test(armour) ? i : top), 0) : null,
    shield: /shield/i.test(armour),
    weapons: !arms ? null : !/martial/i.test(arms) ? 1 : /martial weapons that have/i.test(arms) ? 2 : 3,
    magic: magicOf(cls),
    strikes: (cls.features || []).some((f) => /^extra attack/i.test(f.name || '')),
    // Two features and a tenth of them: one line about an ally is no healer.
    helps: forOthers && forOthers * 10 >= features.length ? 2 : heals ? 1 : 0,
  };
}

const MAGIC_LIKE = { full: { half: 0.4, short: 0.5, none: 0 }, half: { short: 0.4, none: 0.4 }, short: { none: 0 } };
const magicLike = (a, b) => (a === b ? 1 : MAGIC_LIKE[a]?.[b] ?? MAGIC_LIKE[b]?.[a] ?? 0);

/** How alike two are in each trait, 0 to 1; null where one of them says nothing. */
function alike(a, b) {
  // "Strength and Charisma" asks for both, "Strength or Dexterity" for one.
  const both = Math.min(a.needs, b.needs, a.ability.filter((x) => b.ability.includes(x)).length);
  return {
    ability: a.ability.length && b.ability.length ? both / Math.max(a.needs, b.needs) : null,
    die: a.die && b.die ? Math.max(0, 1 - Math.abs(a.die - b.die) / 4) : null,
    saves: a.saves && b.saves ? a.saves.filter((x) => b.saves.includes(x)).length / 2 : null,
    armour: a.armour === null || b.armour === null ? null
      : Math.max(0, 1 - Math.abs(a.armour - b.armour) / 3 - (a.shield === b.shield ? 0 : 0.15)),
    weapons: a.weapons === null || b.weapons === null ? null : 1 - Math.abs(a.weapons - b.weapons) / 3,
    magic: magicLike(a.magic, b.magic),
    strikes: a.strikes === b.strikes ? 1 : 0,
    helps: 1 - Math.abs(a.helps - b.helps) / 2,
  };
}

function likeness(parts) {
  const known = Object.keys(WEIGHT).filter((k) => parts[k] !== null);
  const total = known.reduce((n, k) => n + WEIGHT[k], 0);
  return known.reduce((n, k) => n + WEIGHT[k] * parts[k], 0) / total;
}

/* ------------------------------------------------------------------ */
/* the words                                                           */
/* ------------------------------------------------------------------ */

const abilities = (list) => list.map((a) => ABILITY_NAMES[a]);
const goesBy = (t) => abilities(t.ability).join(t.needs > 1 ? ' and ' : ' or ');
const armourWords = (t) => `${t.armour === 0 ? 'no armour' : `${inWords(ARMOUR.slice(1, t.armour + 1))} armour`}${t.shield ? ' and shields' : ''}`;
const MAGIC = { full: 'spells of every level', half: 'spells up to level 5', short: 'magic that comes back on a short rest', none: 'no spells' };
const HELPS = ['nothing for others', 'healing spells', 'features that help others'];
const aOr = (name) => (/^[AEIOU]/.test(name) ? `an ${name}` : `a ${name}`);

/** Why, in sentences: first what they share, then what they do not. */
function reasons(mine, its, parts, name) {
  const same = [];
  const not = [];
  const say = (key, yes, no) => { if (parts[key] === null) return; (parts[key] === 1 ? same : not).push(parts[key] === 1 ? yes : no); };
  const shared = mine.ability.filter((x) => its.ability.includes(x));
  if (parts.ability) same.push(`Both go by ${inWords(abilities(shared))}.`);
  else if (parts.ability === 0) not.push(`It goes by ${goesBy(mine)}, ${aOr(name)} by ${goesBy(its)}.`);
  say('die', `Both have a d${its.die} for hit points.`, `Its hit die is a d${mine.die}, ${aOr(name)}'s is a d${its.die}.`);
  if (parts.saves) {
    same.push(parts.saves === 1 ? `Both have the saving throws ${inWords(abilities(its.saves))}.`
      : `Both have the ${ABILITY_NAMES[mine.saves.find((x) => its.saves.includes(x))]} saving throw.`);
  } else say('saves', '', 'They share no saving throw.');
  say('armour', `Both are trained in ${armourWords(its)}.`, `It is trained in ${armourWords(mine)}, ${aOr(name)} in ${its.armour ? armourWords(its) : 'none'}.`);
  say('weapons', `Both use ${WEAPONS[its.weapons]} weapons.`, `It uses ${WEAPONS[mine.weapons]} weapons, ${aOr(name)} ${WEAPONS[its.weapons]} ones.`);
  say('magic', `Both have ${MAGIC[its.magic]}.`, `It has ${MAGIC[mine.magic]}, ${aOr(name)} has ${MAGIC[its.magic]}.`);
  if (mine.strikes || its.strikes) say('strikes', 'Both attack twice from level 5.', `Only ${mine.strikes ? 'it' : aOr(name)} attacks twice with one action.`);
  if (mine.helps || its.helps) say('helps', `Both have ${HELPS[its.helps]}.`, `It has ${HELPS[mine.helps]}, ${aOr(name)} has ${HELPS[its.helps]}.`);
  return { same, not };
}

const MISSING = { ability: 'its main ability', die: 'its hit die', saves: 'its saving throws', armour: 'its armour training', weapons: 'its weapon training' };

/**
 * The standard class a class of your own is measured against.
 *
 * @returns {{ id, name, how, sure, like, why, runnersUp }}
 *   how        'chosen' by the DM (measuredAgainst), 'said' by the record
 *              (basedOn, castsAs) or 'reckoned' from its traits
 *   sure       'clear', 'tie' or 'far'
 *   like       0 to 1
 *   why        sentences for the screen, what they share before what they do not
 *   runnersUp  [{ id, name, like }], the most alike first
 */
export function closestClass(cls, bundled) {
  const mine = traitsOf({ custom: true, ...cls });
  const ranked = bundled.filter((c) => c.id !== cls.id && !c.custom).map((c) => {
    const its = traitsOf(c);
    const parts = alike(mine, its);
    return { id: c.id, name: c.name, its, parts, like: likeness(parts) };
  }).sort((a, b) => b.like - a.like || a.id.localeCompare(b.id));
  if (!ranked.length) return null;

  const named = [['chosen', cls.measuredAgainst], ['said', cls.basedOn], ['said', castsAsOf(cls)]]
    .map(([how, id]) => ({ how, hit: ranked.find((r) => r.id === String(id || '').toLowerCase()) })).find((x) => x.hit);
  const pick = named?.hit || ranked[0];
  const others = ranked.filter((r) => r !== pick);
  const { same, not } = reasons(mine, pick.its, pick.parts, pick.name);
  const why = [];
  let sure = 'clear';
  if (named) {
    why.push(named.how === 'chosen' ? `You chose the ${pick.name}.`
      : named.hit.id === cls.basedOn?.toLowerCase() ? `Its record says it is built on the ${pick.name}.` : `Its record says it casts as ${aOr(pick.name)}.`);
    if (ranked[0] !== pick) why.push(`By its traits alone it would be the ${ranked[0].name}.`);
    if (pick.like < FAR) sure = 'far';
  }
  why.push(...same, ...not);
  const silent = Object.keys(MISSING).filter((k) => pick.parts[k] === null);
  if (silent.length) why.push(`The record does not say ${inWords(silent.map((k) => MISSING[k]))}, so ${silent.length > 1 ? 'they are' : 'it is'} not counted.`);
  if (!named) {
    const near = others.filter((r) => pick.like - r.like < TIE);
    if (pick.like < FAR) {
      sure = 'far';
      why.push(`No standard class is much like it. The ${pick.name} is the least unlike.`);
    } else if (near.length) sure = 'tie';
    if (near.length) why.push(`The ${inWords(near.map((r) => r.name))} ${near.length > 1 ? 'are' : 'is'} nearly as good a match. Choose the one it is meant to stand beside.`);
  }
  const at = Number(cls.subclassLevel);
  if (at && at !== 3) why.push(`Its subclass is chosen at level ${at}. Every standard class chooses at 3, so this does not count for any of them.`);
  return { id: pick.id, name: pick.name, how: named?.how || 'reckoned', sure, like: pick.like, why,
    runnersUp: others.slice(0, 3).map(({ id, name, like }) => ({ id, name, like })) };
}
