/**
 * A hero of a class of your own, for the simulator: how its ability scores
 * lie, what it carries, what it chose from its lists, how it pays for spells,
 * and which of its features a simulated fight never sees.
 *
 * The twelve standard classes have all of that written out in campaign.js. For
 * another class it was the fighter's, and a mage fought with a Greatsword.
 *
 * Pure but for derive().
 */

import { derive } from '../core/derive.js';
import { ABILITIES, atSteps } from '../core/rules2024.js';
import { inWords } from '../core/store.js';
import { COMMON, mainAbilities, traitsOf, TWICE } from './closest.js';
import { canAfford } from './engine.js';
import { castable, EXECUTABLE, FELT, inert, leansInWritten, reactionVerdict, stopsState } from './executable.js';
import { heroOf } from './hero.js';
import { isWritten } from './measured.js';

const uniq = (list) => [...new Set(list)];
const effectsOf = (thing) => (thing?.features || []).flatMap((f) => (f.effects || []).map((e) => ({ ...e, level: f.level })));
const early = (cls, sub) => [...effectsOf(cls), ...effectsOf(sub)].filter((e) => (e.level || 1) <= 3);

/** Does it live by weapons, and not by magic with a dagger for the worst? */
const fightsByHand = (t) => t.strikes || (t.weapons >= 2 && !['full', 'short'].includes(t.magic));

/**
 * Its six abilities, the best score first. "Wisdom or Charisma" is one of the
 * two, and a subclass may say which. Null when the record names no main ability.
 */
export function priorityOf(cls, sub = null) {
  const t = traitsOf({ custom: true, ...cls });
  const named = mainAbilities(cls);
  if (!named.length) return null;
  const main = t.needs > 1 ? named : [named.includes(sub?.casting?.ability) ? sub.casting.ability : named[0]];
  const hand = !fightsByHand(t) ? [] : named.filter((a) => a === 'str' || a === 'dex').slice(0, 1);
  const strike = fightsByHand(t) && !hand.length ? [t.armour >= 2 ? 'str' : 'dex'] : hand;
  return uniq([...main, ...strike, 'con', 'dex', ...(t.saves || []), 'wis', 'cha', 'int', 'str'])
    .filter((a) => ABILITIES.includes(a));
}

/**
 * What it carries, of the same few plain things the standard classes carry in
 * campaign.js, by its own training. A shield is left out, as it is for them.
 */
export function kitOf(cls, sub = null) {
  const given = (kind) => early(cls, sub).filter((e) => e.type === 'proficiency' && e.kind === kind).flatMap((e) => e.values || []).join(', ');
  const t = traitsOf({ custom: true, ...cls,
    armorTraining: `${cls.armorTraining || ''}, ${given('armor')}`, weaponProficiencies: `${cls.weaponProficiencies || ''}, ${given('weapon')}` });
  const order = priorityOf(cls, sub) || [];
  const strong = order.indexOf('str') < order.indexOf('dex');
  const has = (type) => early(cls, sub).some((e) => e.type === type);
  const weapon = has('unarmed_strike') ? null
    : strong ? (t.weapons === 3 ? 'Greatsword' : 'Mace')
      : ['Dagger', 'Dagger', 'Shortsword', 'Rapier'][t.weapons || 0];
  const armor = early(cls, sub).some((e) => e.type === 'ac_formula' && e.requiresNoArmor) ? null
    : [null, 'Leather Armor', 'Chain Shirt', order.indexOf('str') < 3 ? 'Chain Mail' : 'Chain Shirt'][t.armour || 0];
  return { weapon, armor };
}

/** The rules of the app with this class among them, for the simulator and for tune(). */
export const withClass = (sources, cls) => ({ ...sources, classes: [...(sources.classes || []).filter((c) => c.id !== cls.id), cls] });

/**
 * The class with its training in the words derive() looks for: "All armor" has
 * neither "heavy" nor "light" in it, and the hero would fight as untrained.
 */
function inPlainWords(cls) {
  const t = traitsOf({ custom: true, ...cls });
  const more = (text, word, add) => (new RegExp(word, 'i').test(text || '') ? text : `${text}; ${add}`);
  return { ...cls,
    ...(t.armour ? { armorTraining: more(cls.armorTraining, ['', 'light', 'medium', 'heavy'][t.armour], `${['', 'Light', 'Light and Medium', 'Light, Medium, and Heavy'][t.armour]} armor`) } : {}),
    ...(t.weapons === 3 ? { weaponProficiencies: more(cls.weaponProficiencies, 'martial', 'Simple and Martial weapons') } : {}) };
}

/**
 * The rules of the class where derive() looks for the rules of a class: beside
 * the bundled ones. A class derive() reads by itself has the same ones twice
 * over, and it takes one of them.
 */
export function withOwnRules(sources, cls) {
  const here = sources.srdEffects || {};
  const features = Object.fromEntries((cls.features || []).filter((f) => f.effects?.length).map((f) => [f.name, f.effects]));
  const lists = Object.fromEntries(Object.entries(cls.options || {}).map(([list, entries]) => [list,
    { ...here.options?.[list], ...Object.fromEntries(entries.map((o) => [o.name, o.effects || []])) }]));
  return { ...sources, classes: (sources.classes || []).map((c) => (c.id === cls.id ? inPlainWords(c) : c)),
    srdEffects: { ...here, [cls.id]: { ...here[cls.id], ...features }, options: { ...here.options, ...lists } } };
}

/**
 * May it carry a shield beside this weapon? Only the written campaign asks, for
 * there the standard classes carry theirs (data/test-campaign.json, hero.shield),
 * and by this rule: trained with one, and a hand free for it.
 */
export function takesShield(cls, sub, weapon) {
  const rules = early(cls, sub);
  const trained = `${cls.armorTraining || ''}, ${rules.filter((e) => e.type === 'proficiency' && e.kind === 'armor').flatMap((e) => e.values || []).join(', ')}`;
  return traitsOf({ custom: true, ...cls, armorTraining: trained }).shield && Boolean(weapon) && !/two-handed/i.test(weapon.properties || '')
    && !rules.some((e) => e.type === 'ac_formula' && e.requiresNoShield);
}

/**
 * A spell the simulator can cast for something. In the first campaign that is
 * damage alone: one that heals takes the turn there and heals nobody. The
 * written one heals, lays conditions and helps friends (Bless), and leaves out what `book.notCast` says.
 */
export function playable(name, { spells, mechanics, notCast }, campaign = null) {
  const spell = spells.find((s) => s.name.toLowerCase() === String(name).toLowerCase());
  const m = spell && mechanics[spell.id];
  if (isWritten(campaign)) return Boolean(spell) && castable(spell, m, notCast, true);
  return Boolean(m?.executable && (m.damage || m.rider));
}

/** Does a fight show this rule? A pool alone does nothing: what spends it does. */
export function shows(e, book, campaign = null) {
  if (e.type === 'resource') return false;
  if (isWritten(campaign)) return inFight(e, new Set(), book, campaign);
  if (e.type === 'reaction_option') return reactionVerdict(e).executable;
  if (e.type === 'always_prepared_spells') return Object.values(e.byLevel || {}).flat().some((n) => playable(n, book));
  // Only a price on a blow is asked about: what is said of a button here is kept as it was.
  return (EXECUTABLE.has(e.type) && !(e.type === 'damage_rider' && inert(e) === 'all')) || e.type === 'extra_attacks';
}

/**
 * Does a simulated fight weigh this rule of a subclass? A skill is a rule, and no
 * fight asks for it. A pool counts when something that is weighed is paid from
 * it: `spent`, as spentBy() gives it. `campaign`, or its id, is the one that is
 * asked, and without it the first. For the written one `book.notCast` may hold
 * the spells its file leaves out.
 */
export function inFight(e, spent, book, campaign = null) {
  if (e.type === 'resource') return spent.has(String(e.name).toLowerCase());
  if (e.type === 'reaction_option' || e.type === 'action_option') return inert(e, null, campaign) !== 'all';
  if (isWritten(campaign)) {
    if (e.requiresToggle && inert(e, null, campaign) === 'all') return false;
    if (e.type === 'advantage_rule') return leansInWritten(e);
    if (e.type === 'condition_immunity') return stopsState(e);
    if (e.type === 'friend_help' || e.type === 'hit_effect' || e.type === 'self_help') return inert(e, null, campaign) !== 'all';
    if (e.type === 'spell_damage') return Boolean(e.spell || e.cantripsOf);
  }
  if (e.type === 'always_prepared_spells') return Object.values(e.byLevel || {}).flat().some((name) => playable(name, book, campaign));
  if (e.type === 'damage_rider') return inert(e, null, campaign) !== 'all';
  return EXECUTABLE.has(e.type) || FELT.has(e.type) || (e.type === 'proficiency' && e.kind === 'save');
}
/** Does this rule count only in that stance? */
const waitsFor = (e, stance) => String(e.requiresToggle || '').split(':')[0] === stance.key;
const withRules = (f) => (f.effects || []).filter((e) => e.type !== 'narrative_only');
/** The pools that something weighed is paid from. In the written campaign spells may have one of their own. */
export const spentBy = (features, book, campaign = null) => new Set(features.flatMap(withRules)
  .flatMap((e, _, all) => [e.cost?.resource && inert(e, null, campaign) !== 'all' && (e.type !== 'toggle' || all.some((x) => waitsFor(x, e) && inFight(x, new Set(), book, campaign))) && e.cost.resource, ownPool(e, book, campaign)]).filter(Boolean).map((name) => String(name).toLowerCase()));
/** The pool these spells are cast from, when the written campaign casts one of them. */
const ownPool = (e, book, campaign) => (isWritten(campaign) && e.type === 'always_prepared_spells' && e.pool && inFight(e, new Set(), book, campaign) ? e.pool : null);

/**
 * The features of a subclass of which a fight weighs nothing, though they may
 * matter in one: [{ name, more, why? }], as notWeighed() names them, `why`
 * 'words' for one with no rule yet. What its neighbour has too, word for word,
 * is left out, and so is what has no part in a fight at all.
 */
export function unweighed(brew, beside, book, campaign = null) {
  const features = brew.features || [];
  const spent = spentBy(features, book, campaign);
  const same = new Set((beside?.features || []).map((f) => `${f.name}|${f.text || ''}`));
  return features.filter((f) => !COMMON.test(f.name || '') && !same.has(`${f.name}|${f.text || ''}`) && !isAside(f) && !withRules(f).some((e) => inFight(e, spent, book, campaign)))
    .map((f) => ({ name: f.name, more: false, ...(withRules(f).length ? {} : { why: 'words' }) }));
}

/**
 * What it chose from its class's own lists: of what is allowed, first what a
 * fight shows, then the order of the page. The standard heroes choose nothing.
 * Skills, tools and the like stay open here too.
 */
export function chosen(character, sources, cls, book, campaign = null) {
  const own = (c) => c.from_ && ((c.from_.e.from === 'class options' && c.from_.e.class === cls.id)
    || (c.from_.e.from === 'spells' && c.from_.e.lists?.includes(cls.id)));
  const worth = (o) => ((o.effects || []).some((e) => shows(e, book, campaign)) ? 1 : 0);
  const open = (hero) => derive(hero, sources).choices.find((c) => own(c) && !c.value && c.options.length);
  const hero = { ...character, choices: { ...character.choices } };
  // One at a time, because one answer can open or close another.
  for (let c = open(hero), n = 0; c && n < 60; c = open(hero), n += 1) {
    hero.choices[c.key] = c.options.reduce((a, b) => (worth(b) > worth(a) ? b : a)).key;
  }
  return hero.choices;
}

/** How its magic is paid for, at this level: { pool, most, cost(level) }, or null. */
export function pointsOf(cls, level, sheet) {
  const points = cls.casting?.points;
  if (!points?.pool) return null;
  const column = (cls.columns || []).find((c) => c.key === points.most);
  const told = sheet?.saveDcs?.find((x) => x.class === cls.id)?.points?.most;
  const most = Number(told ?? (column?.steps?.length ? atSteps(column.steps, level) : points.most));
  return { pool: points.pool, most: most || Infinity,
    cost: (lvl) => (points.cost && typeof points.cost === 'object' ? points.cost[lvl] ?? Infinity : lvl) };
}

/* ------------------------------------------------------------------ */
/* what no fight shows                                                 */
/* ------------------------------------------------------------------ */

const FOR_OTHERS = /\b(?:all(?:y|ies)|friendly creatures?|another creature|willing creatures?)\b/i;

/** What has no part in a fight at all: nothing is missing when a fight does not show it. */
const ASIDE = new Set(['proficiency', 'half_proficiency', 'skill_bonus', 'skill_ability', 'check_floor', 'speed_grant', 'speed_bonus',
  'condition_immunity', 'carry_size', 'attunement', 'rest_exhaustion']);
/** Advantage on these is something in a fight. On Stealth or to calm a horse it is not. */
const IN_FIGHTS = /\b(?:attacks?|sav(?:e|es|ing)|initiative|concentration|all|every|d20)\b/i;
const isAside = (f) => {
  const rules = (f.effects || []).filter((e) => e.type !== 'narrative_only');
  return rules.length > 0 && rules.every((e) => ASIDE.has(e.type) || (e.type === 'advantage_rule' && !IN_FIGHTS.test(e.on || '')));
};

/** A second attack that is only in words: the sheet makes one attack, and half of the damage is missing. */
export const strikesInWords = (thing) => (thing?.features || []).some((f) => TWICE.test(f.text || '')
  && !/^((two|three) )?extra attacks?\b/i.test(f.name || '') && !(f.effects || []).some((e) => e.type === 'extra_attacks'));

/**
 * Can this hero ever pay for a rule? One with a price nobody can pay does nothing
 * in any fight: a spell without a slot, a blow from a pool that is not there. It is
 * asked of the hero as the written campaign plays them, at level 20, where they
 * have the most. For the first campaign everything is paid, as it always was there.
 */
function payer(cls, sub, book, campaign) {
  if (!isWritten(campaign) || !campaign.hero) return () => true;
  const custom = cls.custom !== false;
  if (custom && !priorityOf(cls, sub)) return () => true;      // nobody can play it: whyNoClass() of balance.js says so
  const hero = heroOf({ ...book, campaign, classId: cls.id, subclassId: sub?.id || null,
    sources: custom ? { ...withClass(book.sources, cls), homebrew: sub ? [sub] : [] } : { ...book.sources, homebrew: [] } });
  const sheet = hero.to(20);
  const magic = sheet.spellcasting;
  const points = hero.own?.points;
  const top = Math.max((magic?.slots || []).length, magic?.pact?.lvl || 0);
  const has = (resource, amount) => canAfford(sheet, { resource, amount });
  const casts = (e, name) => {
    const level = book.spells.find((s) => s.name.toLowerCase() === String(name).toLowerCase())?.level;
    if (level === 0 || e.atWill) return true;
    if (e.pool && e.pool !== points?.pool) return has(e.pool, 1);
    return points ? points.cost(level) <= points.most && has(points.pool, points.cost(level)) : level <= top;
  };
  return (e) => {
    if (e.cost?.slot) return !points && e.cost.slot <= top;
    if (e.type !== 'always_prepared_spells') return canAfford(sheet, e.cost);
    return Boolean(magic) && Object.values(e.byLevel || {}).flat().some((n) => playable(n, book, campaign) && casts(e, n));
  };
}

/** Why a fight shows nothing of this feature, or null when it shows something. */
function unseen(f, cls, book, campaign, pays) {
  if (/^((two|three) )?extra attacks?\b/i.test(f.name)) return null;
  if (campaign?.friends?.classes?.[cls.id]?.[f.name]) return null;
  // What it may wear and wield is on it from the start: kitOf().
  if (f.level <= 3 && (f.effects || []).some((e) => e.type === 'proficiency' && /^(armor|weapon)$/.test(e.kind))) return null;
  const effects = (f.effects || []).flatMap((e) => (e.type !== 'choice' ? [e]
    : [e, ...(e.from === 'class options' ? cls.options?.[e.list] || [] : e.options || []).flatMap((o) => o.effects || []),
      ...(e.from === 'spells' ? cls.spellList || [] : []).map((s) => ({ type: 'always_prepared_spells', byLevel: { 1: [s.name] } }))]));
  const shown = effects.filter((e) => shows(e, book, campaign));
  if (shown.some(pays)) return null;
  if (shown.length) return 'unpaid';
  if (FOR_OTHERS.test(f.text || '')) return 'others';
  const rules = effects.filter((e) => e.type !== 'narrative_only');
  if (!rules.length) return 'words';
  return rules.every((e) => e.type === 'resource') ? 'pool' : 'quiet';
}

/** In the written campaign the friends are there, and a rule has to say what they get. */
const WHY_WRITTEN = ['helps others, and no rule of it that these fights play says what they get', 'help others, and no rule of theirs that these fights play says what they get'];
const WHY = {
  others: ['helps others, and the others in a simulated fight have no sheet', 'help others, and the others in a simulated fight have no sheet'],
  words: ['has no rule yet, only words', 'have no rule yet, only words'],
  pool: ['is only a pool, and nothing measured spends it', 'are only pools, and nothing measured spends them'],
  unpaid: ['has a price this hero can never pay: no slot, no points or no pool for it', 'have a price this hero can never pay: no slot, no points or no pool for it'],
  quiet: ['has a rule no fight shows, such as a skill', 'have rules no fight shows, such as a skill'],
};

/**
 * How much of a class, with or without a subclass, a simulated fight sees: in
 * the first campaign, or in the one that is asked.
 *
 * @returns {{ all, seen, share, parts, magic, words, hero, own }}
 *   share  of its features, what is NOT in the measure, 0 to 1
 *   parts  [{ name, level, why }], why 'others', 'words', 'pool', 'unpaid' or 'quiet'
 *   hero, own  { fights, missing } of all of it, and of the subclass by itself:
 *          features that have a part in a fight, and how many of them it never shows
 *   magic  false when it has magic and not one spell of it can be cast here
 *   words  for the screen; '' when everything is in the measure
 */
export function notJudged(cls, sub, book, campaign = null) {
  const features = [...(cls.features || []), ...(sub?.features || [])].filter((f) => !COMMON.test(f.name || '') || /extra attack/i.test(f.name));
  const magic = magicPlayed(cls, sub, book, campaign);
  // A pool counts when something in the measure is paid from it.
  const spent = new Set(features.flatMap((f) => f.effects || []).flatMap((e, _, all) => [(shows(e, book, campaign) || (e.type === 'toggle' && all.some((x) => waitsFor(x, e) && shows(x, book, campaign)))) && e.cost?.resource, e.usesPool, ownPool(e, book, campaign)]));
  const pays = payer(cls, sub, book, campaign);
  if (magic) spent.add(cls.casting?.points?.pool);
  const paid = (f) => (f.effects || []).every((e) => e.type !== 'resource' || spent.has(e.name));
  const parts = features.map((f) => ({ f, why: unseen(f, cls, book, campaign, pays) })).filter(({ f, why }) => why && !(why === 'pool' && paid(f)))
    .map(({ f, why }) => ({ f, name: f.name, level: f.level, why }));
  const count = (of) => {
    const fights = of.filter((f) => !isAside(f));
    return { fights: fights.length, missing: parts.filter((p) => fights.includes(p.f)).length };
  };
  const said = Object.keys(WHY).map((why) => [why, parts.filter((p) => p.why === why).map((p) => p.name)]).filter(([, n]) => n.length)
    .map(([why, n]) => `${inWords(uniq(n))} ${(why === 'others' && isWritten(campaign) ? WHY_WRITTEN : WHY[why])[uniq(n).length > 1 ? 1 : 0]}.`);
  if (magic === false) said.unshift('It has magic, and the simulator can cast none of its spells.');
  return { all: features.length, seen: features.length - parts.length, share: features.length ? parts.length / features.length : 1,
    parts: parts.map(({ name, level, why }) => ({ name, level, why })), magic, words: said.join(' '),
    hero: count(features), own: count(features.filter((f) => sub?.features?.includes(f))) };
}

/** Can it cast a spell of level 1 or more at level 5? Null when it has no magic. */
function magicPlayed(cls, sub, book, campaign) {
  const how = traitsOf({ custom: true, ...cls }).magic;
  if (how === 'none') return null;
  const character = { id: 'sim-ask', name: 'ask', abilities: { str: 10, dex: 10, con: 10, int: 10, wis: 10, cha: 10 },
    classes: [{ class: cls.id, subclass: sub?.id || null, level: 5 }], hp: {}, inventory: [] };
  const sources = { ...withOwnRules(withClass(book.sources, cls), cls), ...(sub ? { homebrew: [...(book.sources.homebrew || []).filter((h) => h.id !== sub.id), sub] } : {}) };
  const sheet = derive({ ...character, choices: chosen(character, sources, cls, book, campaign) }, sources);
  const level = (name) => book.spells.find((s) => s.name.toLowerCase() === name.toLowerCase())?.level;
  const has = (list) => list.some((s) => level(s.name) > 0 && playable(s.name, book, campaign));
  const given = sheet.grantedSpells || [];
  if (cls.casting?.points) return has(given.filter((s) => !s.pool));
  const top = Math.max((sheet.spellcasting?.slots || []).length, sheet.spellcasting?.pact?.lvl || 0);
  return top > 0 && has([...given, ...(cls.spellList || []).filter((s) => s.level <= top)]);
}
