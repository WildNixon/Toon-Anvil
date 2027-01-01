/**
 * D&D 2024 rules constants and small pure helpers.
 *
 * Rules TEXT lives in the SRD compendium; this file holds the tables the app
 * has to compute with - progression, slots, XP budgets, skill mappings.
 */

export const ABILITIES = ['str', 'dex', 'con', 'int', 'wis', 'cha'];

export const ABILITY_NAMES = {
  str: 'Strength', dex: 'Dexterity', con: 'Constitution',
  int: 'Intelligence', wis: 'Wisdom', cha: 'Charisma',
};

export const SKILLS = {
  acrobatics: 'dex', 'animal handling': 'wis', arcana: 'int', athletics: 'str',
  deception: 'cha', history: 'int', insight: 'wis', intimidation: 'cha',
  investigation: 'int', medicine: 'wis', nature: 'int', perception: 'wis',
  performance: 'cha', persuasion: 'cha', religion: 'int',
  'sleight of hand': 'dex', stealth: 'dex', survival: 'wis',
};

export const CONDITIONS = [
  'Blinded', 'Charmed', 'Deafened', 'Exhaustion', 'Frightened', 'Grappled',
  'Incapacitated', 'Invisible', 'Paralyzed', 'Petrified', 'Poisoned', 'Prone',
  'Restrained', 'Stunned', 'Unconscious',
];

export const SIZES = ['Tiny', 'Small', 'Medium', 'Large', 'Huge', 'Gargantuan'];

/* ------------------------------------------------------------------ */
/* progression                                                         */
/* ------------------------------------------------------------------ */

export function abilityMod(score) {
  return Math.floor((Number(score) - 10) / 2);
}

export function proficiencyBonus(level) {
  return 2 + Math.floor((Math.max(1, Math.min(20, level)) - 1) / 4);
}

/** Full-caster spell slots, levels 1-20. Index 0 unused. */
export const FULL_CASTER_SLOTS = [
  null,
  [2], [3], [4, 2], [4, 3], [4, 3, 2], [4, 3, 3], [4, 3, 3, 1], [4, 3, 3, 2],
  [4, 3, 3, 3, 1], [4, 3, 3, 3, 2], [4, 3, 3, 3, 2, 1], [4, 3, 3, 3, 2, 1],
  [4, 3, 3, 3, 2, 1, 1], [4, 3, 3, 3, 2, 1, 1], [4, 3, 3, 3, 2, 1, 1, 1],
  [4, 3, 3, 3, 2, 1, 1, 1], [4, 3, 3, 3, 2, 1, 1, 1, 1],
  [4, 3, 3, 3, 3, 1, 1, 1, 1], [4, 3, 3, 3, 3, 2, 1, 1, 1],
  [4, 3, 3, 3, 3, 2, 2, 1, 1],
];

/** Warlock Pact Magic: slot count and slot level by warlock level. */
export const PACT_SLOTS = [
  null,
  { n: 1, lvl: 1 }, { n: 2, lvl: 1 }, { n: 2, lvl: 2 }, { n: 2, lvl: 2 },
  { n: 2, lvl: 3 }, { n: 2, lvl: 3 }, { n: 2, lvl: 4 }, { n: 2, lvl: 4 },
  { n: 2, lvl: 5 }, { n: 2, lvl: 5 }, { n: 3, lvl: 5 }, { n: 3, lvl: 5 },
  { n: 3, lvl: 5 }, { n: 3, lvl: 5 }, { n: 3, lvl: 5 }, { n: 3, lvl: 5 },
  { n: 4, lvl: 5 }, { n: 4, lvl: 5 }, { n: 4, lvl: 5 }, { n: 4, lvl: 5 },
];

/** How much a class contributes to multiclass caster level. */
export const CASTER_PROGRESSION = {
  bard: 1, cleric: 1, druid: 1, sorcerer: 1, wizard: 1,
  paladin: 0.5, ranger: 0.5,
  warlock: 0, // Pact Magic is tracked separately
};

/**
 * The slots that a class's own table gives at a level: [4, 3, 2] is four of
 * level 1, three of level 2 and two of level 3. `table` is twenty of these, as
 * `casting.slots` of a class of the table's own has them. Null when it has no
 * table, and what is no whole number from 0 to 99 is none.
 */
export function ownSlotsAt(table, level) {
  if (!Array.isArray(table) || !table.some(Array.isArray)) return null;
  const at = table[Math.min(20, Math.max(1, Math.round(Number(level)) || 1)) - 1];
  const row = (Array.isArray(at) ? at : []).slice(0, 9).map((n) => (Number.isInteger(n) && n > 0 && n < 100 ? n : 0));
  while (row.length && !row.at(-1)) row.pop();
  return row;
}

/**
 * Spell slots, one class or several. Paladins and rangers count for half
 * their level, ROUNDED UP - the 2024 rule, and it is what makes one paladin
 * level worth two slots, as the Paladin table says. (2014 rounded down.)
 * Rounded per class, not on the sum.
 *
 * A class with a slot table of its own has what that says. Beside another class
 * with slots it counts as the class it borrows from, as the rules have it for
 * several classes, and no level has fewer slots than its own table gives. One that
 * borrows from nobody has no place in that sum: its slots are added.
 */
export function spellSlotsFor(classes = [], defs = []) {
  let casterLevel = 0;
  let casters = 0;
  const atLeast = [];
  const added = [];
  for (const c of classes) {
    const { as, slots } = castingOf(c, defs);
    const rate = CASTER_PROGRESSION[as] ?? 0;
    if (slots && !rate) { added.push(slots); continue; }
    if (rate) casters += 1;
    if (slots) atLeast.push(slots);
    casterLevel += rate === 1 ? c.level : Math.ceil(c.level * rate);
  }
  const shared = casterLevel <= 0 || (casters === 1 && atLeast.length) ? [] : FULL_CASTER_SLOTS[Math.min(20, casterLevel)] || [];
  if (!atLeast.length && !added.length) return shared;
  return Array.from({ length: Math.max(...[shared, ...atLeast, ...added].map((r) => r.length)) }, (_, i) => added.reduce((n, r) => n + (r[i] || 0), Math.max(...[shared, ...atLeast].map((r) => r[i] || 0))));
}

/** The ability each caster of the rules casts with. */
export const CASTING_ABILITY = {
  bard: 'cha', cleric: 'wis', druid: 'wis', paladin: 'cha', ranger: 'wis',
  sorcerer: 'cha', warlock: 'cha', wizard: 'int',
};

/**
 * Which ability of a class of the table's own gets the best score, for a hero
 * nobody made: those it calls primary, what it casts with, its saving throws,
 * then the body. `entry` is the hero's { class, subclass }.
 */
export function scoreOrder(cls, entry, homebrew = []) {
  const said = String(cls.primaryAbility || '').toLowerCase();
  const at = (a) => said.indexOf(ABILITY_NAMES[a].toLowerCase());
  const how = castingOf(entry, [cls], homebrew);
  return [...new Set([...ABILITIES.filter((a) => at(a) >= 0).sort((a, b) => at(a) - at(b)), how.ability || CASTING_ABILITY[how.as],
    ...(cls.savingThrows || []), 'con', 'dex', 'str', 'wis', 'cha', 'int'])].filter((a) => ABILITIES.includes(a));
}

/**
 * What a hero lacks of the 13 that a class asks for beside another one (SRD
 * 5.2.1, "Multiclassing"): "Dexterity 13. You have 12.", or '' for nothing. A
 * class of the table's own that names no main ability asks for none.
 */
export function lacks13(cls, scores) {
  const said = String(cls?.primaryAbility || '');
  const asked = ABILITIES.filter((a) => said.includes(ABILITY_NAMES[a]));
  const short = asked.filter((a) => !(scores[a] >= 13));
  const either = / or /.test(said);
  if (!short.length || (either && short.length < asked.length)) return '';
  return `${short.map((a) => ABILITY_NAMES[a]).join(either ? ' or ' : ' and ')} 13. You have ${short.map((a) => scores[a]).join(' and ')}.`;
}

/**
 * The weapons, the armour and the tools that a class trains a hero in, as its book says
 * them. A class taken beside another one (`second`) brings fewer: a fighter no
 * heavy armour, a wizard nothing. One of the table's own has no such list: its
 * weapons and armour count in full, for a warning that is wrong is worse than
 * one that is missing, and its tools are for who starts in it.
 */
export const trainingSaid = (cls, second = false) => {
  const from = (second && cls?.asSecond) || cls;
  return { weapons: from?.weaponProficiencies || '', armour: from?.armorTraining || '',
    tools: (second ? cls?.asSecond : cls)?.toolProficiencies || '' };
};

/** At which level a class chooses its subclass; Infinity for one that never does. */
export const subclassAt = (cls) => (cls?.custom ? cls.subclassLevel || 3
  : Math.min(...(cls?.subclasses || []).flatMap((s) => (s.features || []).map((f) => f.level))));

/** What the columns of a class of the table's own say at a level: [{ name, value }], as a sheet prints them. */
export const columnsAt = (columns, level) => (columns || []).map((c) => ({ name: c.name,
  value: String(atSteps(c.steps, level) || '').replace(/^1(?=d)/, '') })).filter((c) => c.value);

/**
 * How far a leap goes after 10 feet on foot (SRD 5.2.1, "Long Jump" and "High
 * Jump"): in feet, the Strength score and 3 with its modifier. Null for a hero
 * who cannot leave the spot. `d` is a derived sheet.
 */
export const leapOf = (d) => (d.speeds?.walk > 0 ? { far: d.abilities.str, high: Math.max(0, 3 + d.mods.str) } : null);
export const leapSays = (d) => {
  const at = leapOf(d);
  return at ? `Jump: ${at.far} feet long, ${at.high} feet high. Half as far without a run of 10 feet.` : null;
};

/** The same for every class of a derived hero, by the class's name. One that is how many a pool of its own name holds is said by the pool. */
export function columnsOf(d) {
  const by = new Map(d.features.filter((f) => f.columns?.length).map((f) => [f.className, f]));
  const pool = (c, f) => d.features.some((x) => x.className === f.className && (x.effects || []).some((e) => e.type === 'resource' && e.name === c.name && e.max === c.key));
  return [...by.values()].flatMap((f) => columnsAt(f.columns.filter((c) => !pool(c, f)), f.classLevel).map((c) => ({ ...c, className: f.className })));
}

/**
 * How a class of the hero casts: { as, ability, points, slots }. `as` is the
 * bundled class whose slots it has, or null; a class of the table's own says it
 * in `casting`, and a subclass of one may give another ability, or points to pay
 * with. `slots` is what it has at the entry's level by a table of its own, which
 * goes before the one it would borrow, or null. Pact Magic is counted by the
 * warlock's own levels and is not borrowed.
 */
export function castingOf(entry, classes, homebrew) {
  const id = String(entry?.class || '').toLowerCase();
  const own = (classes || []).find((c) => c.id === id && c.custom);
  if (!own) return { as: id, ability: null, points: null, slots: null };
  const said = own.casting || {};
  const sub = (homebrew || []).find((h) => h.id === entry.subclass && h.class === id)?.casting || {};
  return { as: Object.hasOwn(CASTER_PROGRESSION, said.castsAs || '') && said.castsAs !== 'warlock' ? said.castsAs : null,
    ability: ABILITIES.find((a) => a === (sub.ability || said.ability)) || null, points: sub.points || said.points || null, slots: ownSlotsAt(said.slots, entry.level) };
}

/* ------------------------------------------------------------------ */
/* encounter building                                                  */
/* ------------------------------------------------------------------ */

/** 2024 XP budget per character, by party level and difficulty. */
export const XP_BUDGET = {
  1:  { low: 50,    moderate: 75,    high: 100 },
  2:  { low: 100,   moderate: 150,   high: 200 },
  3:  { low: 150,   moderate: 225,   high: 400 },
  4:  { low: 250,   moderate: 375,   high: 500 },
  5:  { low: 500,   moderate: 750,   high: 1100 },
  6:  { low: 600,   moderate: 1000,  high: 1400 },
  7:  { low: 750,   moderate: 1300,  high: 1700 },
  8:  { low: 1000,  moderate: 1700,  high: 2100 },
  9:  { low: 1300,  moderate: 2000,  high: 2600 },
  10: { low: 1600,  moderate: 2300,  high: 3100 },
  11: { low: 1900,  moderate: 2900,  high: 4100 },
  12: { low: 2200,  moderate: 3700,  high: 4700 },
  13: { low: 2600,  moderate: 4200,  high: 5400 },
  14: { low: 2900,  moderate: 4900,  high: 6200 },
  15: { low: 3300,  moderate: 5400,  high: 7800 },
  16: { low: 3800,  moderate: 6100,  high: 9800 },
  17: { low: 4500,  moderate: 7200,  high: 11700 },
  18: { low: 5000,  moderate: 8700,  high: 14200 },
  19: { low: 5500,  moderate: 10700, high: 17200 },
  20: { low: 6400,  moderate: 13200, high: 22000 },
};

export function encounterBudget(partyLevels = [], difficulty = 'moderate') {
  return partyLevels.reduce(
    (sum, lvl) => sum + (XP_BUDGET[Math.max(1, Math.min(20, lvl))]?.[difficulty] || 0),
    0,
  );
}

/**
 * How hard a fight was: the smallest budget its foes fit in, for the people
 * who fought it. null when either side of that is unknown.
 */
export function fightDifficulty(xp, partyLevels = []) {
  if (!xp || !partyLevels.length) return null;
  return ['low', 'moderate', 'high'].find((d) => xp <= encounterBudget(partyLevels, d))
    || 'beyond high';
}

export const CR_XP = {
  0: 10, 0.125: 25, 0.25: 50, 0.5: 100, 1: 200, 2: 450, 3: 700, 4: 1100,
  5: 1800, 6: 2300, 7: 2900, 8: 3900, 9: 5000, 10: 5900, 11: 7200, 12: 8400,
  13: 10000, 14: 11500, 15: 13000, 16: 15000, 17: 18000, 18: 20000, 19: 22000,
  20: 25000, 21: 33000, 22: 41000, 23: 50000, 24: 62000, 25: 75000, 26: 90000,
  27: 105000, 28: 120000, 29: 135000, 30: 155000,
};

/* ------------------------------------------------------------------ */
/* money                                                               */
/* ------------------------------------------------------------------ */

export const COIN_CP = { cp: 1, sp: 10, ep: 50, gp: 100, pp: 1000 };

export function toCopper(purse = {}) {
  return Object.entries(COIN_CP)
    .reduce((n, [coin, mult]) => n + (Number(purse[coin]) || 0) * mult, 0);
}

/** Spend copper, making change from larger coins as needed. */
export function subtractCoins(purse, cp) {
  let remaining = toCopper(purse) - cp;
  const out = { pp: 0, gp: 0, ep: 0, sp: 0, cp: 0 };
  for (const coin of ['pp', 'gp', 'sp', 'cp']) {
    const mult = COIN_CP[coin];
    out[coin] = Math.floor(remaining / mult);
    remaining -= out[coin] * mult;
  }
  return out;
}

/**
 * Render copper as the largest sensible coins: 1234 -> "12 GP, 3 SP, 4 CP".
 *
 * Platinum is only used above 100 GP. It is arithmetically fine to call 5200 cp
 * "5 PP, 2 GP", but players think in gold, and "52 GP" is what they expect to
 * read in a purchase summary.
 */
export function fromCopper(cp) {
  let left = Math.max(0, Math.round(cp));
  const usePlatinum = left >= 10000;
  const parts = [];
  const ladder = usePlatinum
    ? [['pp', 1000], ['gp', 100], ['sp', 10], ['cp', 1]]
    : [['gp', 100], ['sp', 10], ['cp', 1]];
  for (const [coin, mult] of ladder) {
    const n = Math.floor(left / mult);
    if (n > 0) { parts.push(`${n} ${coin.toUpperCase()}`); left -= n * mult; }
  }
  return parts.length ? parts.join(', ') : '0 CP';
}

const SIZE_CARRIES = { Tiny: 0.5, Small: 1, Medium: 1, Large: 2, Huge: 4, Gargantuan: 8 };

/** Carrying capacity in pounds. */
export function carryCapacity(strScore, size = 'Medium') {
  return Number(strScore || 10) * 15 * (SIZE_CARRIES[size] ?? 1);
}

/** "3 lb.", "1/4 lb.", "1 1/2 lb.", 3: what one of them weighs, in pounds. */
export function pounds(weight) {
  const m = /^\s*(?:(\d+)\s+)?(\d+)\s*\/\s*(\d+)/.exec(String(weight ?? ''));
  return m ? Number(m[1] || 0) + Number(m[2]) / (Number(m[3]) || 1) : parseFloat(weight) || 0;
}

/** The parts of the most a hero can carry, as the rule "Carrying by steps" names them. */
const PARTS = { quarter: 1 / 4, third: 1 / 3, half: 1 / 2, twothirds: 2 / 3, threequarters: 3 / 4 };

/**
 * The step a load is over, by the settings of the rule "Carrying by steps":
 * { word, n, heavy }, or null. On the line is not over it. The heavier step
 * takes the place of the lighter one.
 */
export function loadStep(most, pounds, steps) {
  const over = (part) => pounds > most * PARTS[part] + 1e-6;
  if (over(steps.second)) return { word: 'heavily slowed', n: steps.secondBy, heavy: true };
  return over(steps.first) ? { word: 'slowed', n: steps.firstBy, heavy: false } : null;
}

/** How heavy a load is, in words. `steps` are the settings of "Carrying by steps", where that rule is on. */
export function encumbrance(strScore, pounds, size = 'Medium', steps = null) {
  const str = Number(strScore || 10) * (SIZE_CARRIES[size] ?? 1);
  if (pounds > str * 15) return 'over capacity';
  if (steps) return loadStep(str * 15, pounds, steps)?.word || 'unencumbered';
  if (pounds > str * 10) return 'heavily encumbered';
  if (pounds > str * 5) return 'encumbered';
  return 'unencumbered';
}

/** The bare word among a hero's conditions, from before levels were kept. */
export const isExhaustion = (condition) => /^exhaustion$/i.test(String(condition));

/** Exhaustion in 2024 is a flat -2 per level on all d20 tests. */
export function exhaustionPenalty(level) {
  return -2 * Math.max(0, Math.min(6, Number(level) || 0));
}

/** And 5 feet of every speed for each level. */
export function exhaustionSlows(level) {
  return 5 * Math.max(0, Math.min(6, Number(level) || 0));
}

export const ATTUNEMENT_LIMIT = 3;

/* ------------------------------------------------------------------ */
/* class progressions                                                  */
/* ------------------------------------------------------------------ */

/**
 * Step tables for SRD class resources, as [minClassLevel, value] pairs.
 * Used by srd-effects.json formulas so a Sorcerer 5 / Fighter 3 gets five
 * Sorcery Points and two Second Winds, not eight of each.
 */
const STEPS = {
  rageUses:        [[1, 2], [3, 3], [6, 4], [12, 5], [17, 6]],
  channelUses:     [[1, 2], [6, 3], [18, 4]],
  paladinChannel:  [[3, 2], [11, 3]],
  wildShapeUses:   [[1, 2], [6, 3], [17, 4]],
  secondWindUses:  [[1, 2], [4, 3], [10, 4]],
  actionSurgeUses: [[1, 1], [17, 2]],
  favoredEnemy:    [[1, 2], [5, 3], [9, 4], [13, 5], [17, 6]],
  rageDamage:      [[1, 2], [9, 3], [16, 4]],
  frenzyDice:      [[1, '2d6'], [9, '3d6'], [16, '4d6']],
  divineStrike:    [[7, '1d8'], [14, '2d8']],
  primalStrike:    [[7, '1d8'], [15, '2d8']],
};

const MARTIAL_ARTS_DIE = [[1, '1d6'], [5, '1d8'], [11, '1d10'], [17, '1d12']];

function stepValue(table, level) {
  let value = table[0][1];
  for (const [min, v] of table) if (level >= min) value = v;
  return value;
}

/**
 * What a [[level, value], ...] table gives at a level: 0 before it starts.
 * The same shape as STEPS, for tables written out in srd-effects.json.
 */
export function atSteps(table, level) {
  return !table?.length || level < table[0][0] ? 0 : stepValue(table, level);
}

/** "Hunter's Mark" -> "hunter-s-mark", the compendium's own ids. */
export function slug(name) {
  return String(name || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
}

/** The Monk's Martial Arts die at a given Monk level. */
export function martialArtsDie(monkLevel) {
  return stepValue(MARTIAL_ARTS_DIE, Math.max(1, monkLevel || 1));
}

/**
 * Resolve a named class-progression formula.
 * @returns {number|string|null} null when `name` is not a known progression.
 */
export function classFormula(name, classLevel = 1, columns = null) {
  // A column of a class of the table's own: "spark_limit", "spark_die", "2 spark_die".
  const said = columns?.length ? /^(?:(\d+) )?([a-z_]+)$/.exec(name) : null;
  const column = said && columns.find((c) => c.key === said[2]);
  if (column) {
    const value = atSteps(column.steps, classLevel);
    return said[1] && value ? String(value).replace(/^\d*(?=d)/, said[1]) : value;
  }
  if (name === 'classLevel') return classLevel;
  if (name === 'layOnHands') return classLevel * 5;
  if (name === 'martialArtsDie') return martialArtsDie(classLevel);
  // Sneak Attack: 1d6 at level 1, +1d6 every odd level, to 10d6 at 19.
  if (name === 'sneakAttackDice') {
    return `${Math.max(1, Math.ceil(Math.min(20, classLevel) / 2))}d6`;
  }
  if (Object.hasOwn(STEPS, name)) return stepValue(STEPS[name], classLevel);
  return null;
}

const SMALL = /^(a|an|and|at|by|for|from|in|into|of|on|or|the|to|via|with|without)$/i;

/**
 * A spell's name with the capitals the book gives it, whoever typed it:
 * "cone of cold" and "Cone Of Cold" are both "Cone of Cold". The rest of a
 * word is left alone, because a homebrew name may mean its capitals.
 */
export function spellName(name) {
  const n = String(name || '').trim().replace(/\s+/g, ' ');
  return (n === n.toUpperCase() ? n.toLowerCase() : n.replace(/'S\b/g, "'s"))
    .replace(/[^\s/]+/g, (word, at) => (at && SMALL.test(word) ? word.toLowerCase()
      : word.replace(/^./, (c) => c.toUpperCase())));
}

/* ------------------------------------------------------------------ */
/* starting equipment                                                  */
/* ------------------------------------------------------------------ */

/**
 * Parse a class or background starting-equipment sentence into options.
 *
 * The SRD's grammar is stable: `Choose A, B, or C: (A) item, 2 Items,
 * and N GP; (B) ...; or (C) 155 GP` - backgrounds wrap the preamble in
 * italics. Each option becomes {key, label, items, gp}; gold-only options
 * carry items: []. Item names resolve against the equipment compendium
 * (exact, then singularised, then prefix); what cannot be resolved is kept
 * as an unresolved named item rather than dropped - a Monk's instrument is
 * still THEIRS even if the price list has no entry for it.
 *
 * Pure: no I/O, no randomness. Returns null when the prose has no
 * recognisable options.
 */
export function parseStartingEquipment(prose, equipment) {
  if (!prose) return null;
  const text = String(prose).replace(/_/g, '').trim();
  const pool = [
    ...(equipment?.weapons || []),
    ...(equipment?.armor || []),
    ...(equipment?.gear || []),
  ];

  const parts = text.split(/\(([A-C])\)/);
  if (parts.length < 3) return null;

  const options = [];
  for (let i = 1; i < parts.length; i += 2) {
    const key = parts[i].toLowerCase();
    let body = parts[i + 1] || '';
    body = body.replace(/^\s*/, '').replace(/[;.]?\s*(?:or\s*)?$/i, '');

    let gp = 0;
    const gold = /(?:,?\s*(?:and\s+)?)(\d+)\s*GP\s*$/i.exec(body);
    if (gold) {
      gp = Number(gold[1]);
      body = body.slice(0, gold.index).trim().replace(/[,;]$/, '');
    }

    const items = [];
    for (let token of splitOutsideParens(body)) {
      token = token.replace(/^and\s+/i, '').trim();
      if (!token) continue;
      let qty = 1;
      const q = /^(\d+)\s+(.*)$/.exec(token);
      let name = token;
      if (q) { qty = Number(q[1]); name = q[2]; }
      // "(10 sheets)" style parentheticals also carry a quantity.
      const paren = /\((\d+)\s+[a-z]+\)/i.exec(name);
      if (paren && qty === 1) qty = Number(paren[1]);
      const ref = resolveEquipment(name, pool);
      items.push({ name, qty, resolved: !!ref, ref: ref || null });
    }
    options.push({
      key,
      label: items.length
        ? `${items.map((it) => (it.qty > 1 ? `${it.qty}× ${it.name}` : it.name))
          .join(', ')}${gp ? ` + ${gp} GP` : ''}`
        : `${gp} GP`,
      items,
      gp,
    });
  }
  return options.length ? { options } : null;
}

function splitOutsideParens(body) {
  const out = [];
  let depth = 0;
  let cur = '';
  for (const chr of body) {
    if (chr === '(') depth += 1;
    if (chr === ')') depth = Math.max(0, depth - 1);
    if (chr === ',' && depth === 0) { out.push(cur); cur = ''; } else cur += chr;
  }
  out.push(cur);
  return out.map((s) => s.trim()).filter(Boolean);
}

function resolveEquipment(rawName, pool) {
  // "Arcane Focus (crystal)" is a thing of its own; "Book (prayers)" is a book.
  const whole = pool.find((it) => it.name.toLowerCase() === rawName.trim().toLowerCase());
  if (whole) return whole;
  const name = rawName.replace(/ of your choice$/i, '').replace(/\s*\([^)]*\)\s*/g, ' ').replace(/\s+/g, ' ')
    .trim().toLowerCase();
  if (!name) return null;
  const exact = pool.find((it) => it.name.toLowerCase() === name);
  if (exact) return exact;
  // "Pouches" is a Pouch, and "Traveler's Clothes" is listed under Clothes.
  const others = [name.replace(/s$/, ''), name.replace(/es$/, ''),
    name.replace(/^(.+) (\S+)$/, '$2, $1')];
  const hit = pool.find((it) => others.includes(it.name.toLowerCase()));
  if (hit) return hit;
  return pool.find((it) => it.name.toLowerCase().startsWith(name)) || null;
}

/* ------------------------------------------------------------------ */
/* ability-score methods                                               */
/* ------------------------------------------------------------------ */

export const POINT_BUY_COST = { 8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9 };
export const POINT_BUY_BUDGET = 27;
export const STANDARD_ARRAY = [15, 14, 13, 12, 10, 8];

/**
 * Point-buy arithmetic, honestly. Scores outside 8-15 are NOT free - the
 * old inline sum coalesced their cost to zero, so a typed 18 read as a
 * bargain. They are listed in outOfRange and excluded from spent, and the
 * UI both blocks new ones and names existing ones.
 */
export function pointBuySpend(abilities = {}) {
  let spent = 0;
  const outOfRange = [];
  for (const a of ABILITIES) {
    const v = Number(abilities?.[a]);
    if (POINT_BUY_COST[v] === undefined) outOfRange.push(a);
    else spent += POINT_BUY_COST[v];
  }
  return { spent, over: spent > POINT_BUY_BUDGET, outOfRange };
}

/**
 * How a set of scores measures against the standard array, as a multiset:
 * each array value may be claimed once. `duplicates` are abilities claiming
 * a value more times than the array supplies; `unassigned` hold values the
 * array never offered.
 */
export function arrayAssignment(abilities = {}, array = STANDARD_ARRAY) {
  const remaining = [...array];
  const duplicates = [];
  const unassigned = [];
  for (const a of ABILITIES) {
    const v = Number(abilities?.[a]);
    const at = remaining.indexOf(v);
    if (at >= 0) remaining.splice(at, 1);
    else if (array.includes(v)) duplicates.push(a);
    else unassigned.push(a);
  }
  return {
    remaining,
    duplicates,
    unassigned,
    complete: !remaining.length && !duplicates.length && !unassigned.length,
    valid: !duplicates.length,
  };
}

/* ------------------------------------------------------------------ */
/* the spellbook                                                       */
/* ------------------------------------------------------------------ */

/**
 * How many cantrips and prepared spells a class allows at a level, read
 * from the class's own progression table. Header-indexed on purpose: the
 * column POSITIONS differ per class (cleric has Channel Divinity before
 * Cantrips, paladin has no Cantrips column at all), and caster tables
 * carry a second sub-header row under the slots banner - so data rows are
 * found by their level cell, never by offset.
 *
 * Returns null for classes whose table has no Prepared Spells column -
 * the martial classes - which is also the "is this a caster" test.
 */
export function spellBudget(clsDef, classLevel = 1) {
  const prog = clsDef?.progression;
  if (!Array.isArray(prog) || !prog.length) return null;
  const hdr = prog[0] || [];
  const pi = hdr.indexOf('Prepared Spells');
  if (pi < 0) return null;
  const ci = hdr.indexOf('Cantrips');
  const lvl = Math.max(1, Math.min(20, Number(classLevel) || 1));
  const row = prog.find((r) => Array.isArray(r) && String(r[0]) === String(lvl));
  if (!row) return null;
  const num = (i) => {
    if (i < 0 || i >= row.length) return 0;
    const n = Number(row[i]);
    return Number.isFinite(n) ? n : 0;
  };
  return { cantrips: num(ci), prepared: num(pi) };
}

/**
 * A spell for one subclass says so among its classes, as "Cleric: Life Domain".
 * → { class, subclass }, or null for the name of a class.
 */
export function oneSubclass(name) {
  const m = /^\s*([^:]+?)\s*:\s*(\S.*?)\s*$/.exec(String(name ?? ''));
  return m && { class: m[1], subclass: m[2] };
}
/**
 * The names a spell can call this class of a hero by: its own, and with the
 * subclass they have. That one goes by its id too, which stays when it is renamed.
 */
export function listNames(entry, def, homebrew = []) {
  const id = entry?.subclass;
  if (!id) return [def.name];
  const sub = (homebrew || []).find((h) => h?.id === id && String(h.class || '').toLowerCase() === def.id) || (def.subclasses || []).find((s) => s.id === id);
  return [def.name, ...new Set([sub?.name, String(id)].filter(Boolean).map((n) => `${def.name}: ${n}`))];
}
/** A name to hold beside another, whatever its capitals and marks are. slug() knows no letters beyond a to z. */
export const nameKey = (name) => String(name ?? '').normalize('NFC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '');
const sameList = (said, list) => said === list || (said.includes(':') && list.includes(':') && nameKey(said) === nameKey(list));
/** Does this spell name one of these lists? */
export const namesList = (s, lists) => [s.classes || []].flat().some((n) => lists.some((l) => sameList(String(n), l)));
/** Is it a spell of this class, be it for one subclass of it alone? */
export const ofClass = (s, name) => [s.classes || []].flat().some((n) => n === name || oneSubclass(n)?.class === name);

/**
 * Is this spell on one of these class lists? A custom spell read from a book
 * rarely says whose it is, and then it is anybody's: the DM put it here.
 */
export const onLists = (s, lists) => (s.classes?.length ? namesList(s, lists) : Boolean(s.custom));

/** The highest level of a spell that points can pay for, by the class's own price list, the most that one may take and how many there are. */
function pointsReach(points, def, level) {
  // A number of the class at this level. What only the whole sheet can work out is no limit here.
  const at = (v) => {
    const column = (def.columns || []).find((c) => c.key === v);
    const n = Array.isArray(v) || column ? atSteps(column ? column.steps : v, level) : v === 'classlevel' ? level : v;
    return typeof n === 'number' || /^\d+$/.test(n) ? Number(n) : Infinity;
  };
  const pool = (def.features || []).flatMap((f) => f?.effects || []).find((e) => e?.type === 'resource' && e.name === points.pool);
  const most = Math.min(at(points.most), pool ? at(pool.max) : Infinity);
  const table = points.cost && typeof points.cost === 'object' ? points.cost : null;
  return Math.max(0, ...[1, 2, 3, 4, 5, 6, 7, 8, 9].filter((l) => { const n = table ? Number(table[l]) : l; return n > 0 && n <= most; }));
}

/**
 * The highest level at which this hero may prepare the spell: what the slots of
 * a class that has it on its list reach, counted by that class's own levels.
 */
export function spellReach(ch, classesDef, spell, homebrew = []) {
  return Math.max(0, ...(ch.classes || []).map((entry) => {
    const def = classesDef.find((c) => c.id === String(entry.class).toLowerCase());
    if (!spellBudget(def, entry.level)) return 0;
    const lists = [...listNames(entry, def, homebrew), ...(def.id === 'bard' && entry.level >= 10 ? ['Cleric', 'Druid', 'Wizard'] : [])];
    if (!(def.custom && (def.spellList || []).some((s) => s.name === spell.name)) && !onLists(spell, lists)) return 0;
    const { as, slots, points } = castingOf(entry, classesDef, homebrew);
    if (as === 'warlock') return PACT_SLOTS[Math.min(20, entry.level || 1)].lvl;
    // One that pays with points of its own has no slots to count by.
    return as || slots ? spellSlotsFor([entry], classesDef).length : points ? pointsReach(points, def, entry.level) : 9;
  }));
}

/**
 * What is wrong with a character's chosen spells, if anything: picks a
 * class list never offered, cantrips filed as spells (or the reverse),
 * counts over budget. Pure; ids resolve against the spells compendium.
 * Used for badges and honest counts - imports over budget are FLAGGED by
 * this, never stripped.
 *
 * `granted` is the names of spells the hero always has: a subclass's list, the
 * cantrips of a Pact of the Tome. The rules put those on top of the allowance,
 * so one that is also written in the book is not counted against it.
 *
 * `cantripLists` and `spellLists` are the classes to pick from, and the hero's
 * subclasses as listNames() has them; `ownList` is the names on the list of a
 * class of the table's own.
 */
export function spellbookProblems(ch, classesDef = [], spells = [], granted = [], homebrew = []) {
  const byId = new Map(spells.map((s) => [s.id, s]));
  const classNames = new Set();
  const secrets = new Set();
  const own = new Set();
  let cantripBudget = 0;
  let preparedBudget = 0;
  let caster = false;
  for (const entry of ch.classes || []) {
    const def = classesDef.find((c) => c.id === String(entry.class).toLowerCase());
    if (!def) continue;
    const b = spellBudget(def, entry.level);
    if (!b) continue;
    caster = true;
    cantripBudget += b.cantrips;
    preparedBudget += b.prepared;
    for (const n of listNames(entry, def, homebrew)) classNames.add(n);
    // A class of the table's own picks from the list of the one it casts as, or from its own.
    if (def.custom) for (const s of def.spellList || []) own.add(s.name);
    // Magical Secrets: from level 10 a bard prepares from these lists too.
    // Prepared spells only. Their cantrips are still a bard's.
    if (def.id === 'bard' && entry.level >= 10) {
      for (const n of ['Cleric', 'Druid', 'Wizard']) secrets.add(n);
    }
  }
  const spellLists = new Set([...classNames, ...secrets]);

  const extra = new Set(granted);
  const ownPick = (id) => !extra.has(byId.get(id)?.name);
  const known = (ch.spells?.known || []).filter(ownPick);
  const prepared = (ch.spells?.prepared || []).filter(ownPick);
  const wrongClass = [];
  const wrongLevel = [];
  const unknownIds = [];
  const checkList = (ids, wantCantrip) => {
    for (const id of ids) {
      const s = byId.get(id);
      if (!s) { unknownIds.push(id); continue; }
      if ((s.level === 0) !== wantCantrip) wrongLevel.push(id);
      if (!own.has(s.name) && !onLists(s, [...(wantCantrip ? classNames : spellLists)])) wrongClass.push(id);
    }
  };
  checkList(known, true);
  checkList(prepared, false);

  return {
    caster,
    budget: caster ? { cantrips: cantripBudget, prepared: preparedBudget } : null,
    count: { cantrips: known.length, prepared: prepared.length },
    ownList: [...own],
    cantripLists: [...classNames],
    spellLists: [...spellLists],
    overCantrips: caster && known.length > cantripBudget,
    overPrepared: caster && prepared.length > preparedBudget,
    wrongClass,
    wrongLevel,
    unknownIds,
    clean: caster && !wrongClass.length && !wrongLevel.length
      && !unknownIds.length && known.length <= cantripBudget
      && prepared.length <= preparedBudget,
  };
}
