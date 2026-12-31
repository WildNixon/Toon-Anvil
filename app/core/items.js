/**
 * What a worn thing does, and who may attune to it.
 *
 * A magic item that is only carried does nothing. One that is equipped, and
 * attuned to where it asks for that, gives its rules to derive() the way a
 * feat does: as effects out of the one vocabulary, with nothing stored on the
 * hero. The rules of the SRD's passive items are in data/item-effects.json,
 * written by hand from each item's own text. A DM's own item carries its
 * rules with it in the pack, as it carries its words.
 */

import { ABILITIES, slug } from './rules2024.js';
import { dataFile } from './db.js';
import { effectsFor } from './tablerules.js';
import { gone, standOf } from './trackers.js';
import { readRolls } from './tilts.js';
import { isVeiled } from './veil.js';

/**
 * The rules half of the items. Lost for good is empty, not an error: items
 * then do nothing and the sheet still opens.
 */
export const ITEM_RULES = await dataFile('item-effects.json', {});

/** The name an item's rules are found under: a forged weapon keeps its book name in `magic`. */
export const itemKey = (item) => slug(item?.magic || item?.name || '');

/** Mithral, says the book, asks no Strength and hinders no Stealth, whatever the plain armour under it does. */
export const hindersNobody = (item) => !isVeiled(item) && item?.magic === 'Mithral Armor';

const ASKS = new Set(ITEM_RULES.attunement || []);

/** Must it be attuned to? As the entry says, or as the book does where the entry is only a name. Nobody is told so of a veiled thing. */
export const needsAttunement = (item) => !isVeiled(item) && Boolean(item?.attunement ?? ASKS.has(itemKey(item)));

/** Is it in use the way its rules ask: equipped, and attuned to where it needs that? */
export const inUse = (it) => Boolean(it.equipped && (!needsAttunement(it) || it.attuned));

/* ---------- what the table counts on a thing ---------- */

/** What marks of wear are laid on: weapons, armor and shields. */
export const canWear = (it) => it?.kind === 'weapon' || it?.kind === 'armor' || isShield(it || {});

/**
 * What the marks on a thing take off it, or null while the table does not play
 * by wear or nothing is marked: { n, most, attack, damage, ac, broken }.
 */
export function wearOf(item, rules) {
  const rule = rules?.get('wear');
  if (!rule?.state.on || !standOf(item, 'wear') || !canWear(item) || isVeiled(item)) return null;
  const s = rule.state.settings;
  const n = Math.min(standOf(item, 'wear'), s.most);       // the most may have come down since: the marks stay on the thing
  const off = (yes) => (yes ? n : 0);
  const weapon = item.kind === 'weapon';
  return { n, most: s.most, attack: off(weapon && ['attack', 'both'].includes(s.weapon)), damage: off(weapon && ['damage', 'both'].includes(s.weapon)),
    ac: off(!weapon && s.armor === 'ac'), broken: s.end === 'broken' && n >= s.most };
}

/** "2 of 3 marks, -2 to attack rolls", for a thing that has any, or ''. */
export function wearSays(item, rules) {
  const w = wearOf(item, rules);
  if (!w) return '';
  const off = w.broken ? ['of no use until it is mended']
    : [w.attack ? `\u2212${w.attack} to attack rolls` : '', w.damage ? `\u2212${w.damage} to damage` : '', w.ac ? `\u2212${w.ac} to Armor Class` : ''].filter(Boolean);
  return [`${w.n} of ${w.most} marks`, ...off].join(', ');
}

/** The hero as the sheet counts them: what is worn out and may not be used so is not in use. The same hero when nothing is. */
export const inUsableGear = (hero, rules) => (rules?.get('wear')?.state.on && (hero.inventory || []).some((it) => it.equipped && wearOf(it, rules)?.broken)
  ? { ...hero, inventory: hero.inventory.map((it) => (it.equipped && wearOf(it, rules)?.broken ? { ...it, equipped: false } : it)) } : hero);

/** What things that grow give their bearer now: one feature for each thing and each of its rules. */
export const grownThings = (hero, rules) => (rules?.list || []).filter((r) => r.on === 'item' && r.own && r.state.on && !r.secret)
  .flatMap((r) => (hero.inventory || []).filter((it) => inUse(it) && !isVeiled(it) && standOf(it, r.id))
    .map((it) => ({ id: `rule:${r.id}:${it.id}`, name: it.name, text: gone(r, standOf(it, r.id)), effects: effectsFor(r, standOf(it, r.id)) })))
  .filter((f) => f.effects.length);

/**
 * Every named thing in the pack, once, with whether its rules count.
 *
 * One entry per key, so two of one named item count once however many are
 * worn. `counted` is true when one of them is equipped, attuned to if it asks
 * for that, and has a rule to give. `why` says which of those was missing.
 * A veiled one is a row of its own and gives nothing: its name is only a look,
 * and no book is asked about it.
 */
export function wornEffects(character) {
  const byKey = new Map();
  for (const it of character?.inventory || []) {
    if (!it?.name) continue;
    const key = itemKey(it);
    const row = isVeiled(it) ? `veiled ${key}` : key;
    if (!byKey.has(row)) byKey.set(row, { key, name: it.name, entries: [], veiled: isVeiled(it) });
    byKey.get(row).entries.push(it);
  }
  return [...byKey.values()].map(({ key, name, entries, veiled }) => {
    if (veiled) return { key, name, from: entries.map((it) => it.id), counted: false, why: 'no effect', effects: [] };
    // Two copies can hold different rules. The one that is worn gives its own.
    const on = entries.filter(inUse);
    const own = (on.length ? on : entries).find((it) => Array.isArray(it.effects) && it.effects.length);
    const effects = own ? own.effects : ITEM_RULES.items?.[key] || [];
    const why = !effects.length ? 'no effect'
      : on.length ? 'ok'
        : entries.some((it) => it.equipped) ? 'not attuned' : 'not equipped';
    return { key, name, from: entries.map((it) => it.id), counted: why === 'ok', why, effects };
  });
}

/** A shield, by its name, as derive.js knows one: it cannot be asked here, because it reads this file. */
const isShield = (it) => /\bshield(?=$|,|\s*[+(]|\s+(of|with)\b)/i.test(it.base || it.name || '')
  && !/\b(amulet|brooch|potion|ring|scroll|spell|wand)\b/i.test(it.base || it.name || '');

/**
 * Why a worn thing adds nothing just now, or '' when some rule of it does.
 * One whose only rules are for rolls the app cannot tell ("saves against
 * spells") is no number and no roll of its own: the player says when.
 */
function addsNothing(effects, pack) {
  if (effects.every((e) => e.type === 'advantage_rule' && !readRolls(e.on))) return 'You say when it counts';
  const shield = pack.some((it) => it?.equipped && isShield(it));
  const armour = pack.some((it) => it?.equipped && it.kind === 'armor' && !isShield(it));
  const says = effects.map((e) => {
    if (e.type !== 'ac_bonus') return '';
    if (e.unless === 'armor or shield' && (armour || shield)) {
      return `Adds nothing with ${armour && shield ? 'armour and a shield' : armour ? 'armour' : 'a shield'} on`;
    }
    if (e.unless === 'armor' && armour) return 'Adds nothing with armour on';
    return e.needsArmor === false || armour ? '' : 'Adds nothing without armour on';
  });
  return says.every(Boolean) ? says[0] || '' : '';
}

/**
 * What each pack row says beside its name, by pack id: 'counted', 'Counted
 * once' for a second one of the same name, 'Attune to count it', or why it
 * adds nothing by itself while it is worn (bracers under armour, a mantle
 * against spells). A thing with no rule,
 * or one that is not equipped, says nothing.
 */
export function countedWords(character, worn = wornEffects(character)) {
  const out = {};
  const said = new Set();
  for (const it of character?.inventory || []) {
    const row = it?.name && !isVeiled(it) && worn.find((w) => w.key === itemKey(it) && w.from.includes(it.id));
    if (!row || !row.effects.length || !it.equipped) continue;
    if (!inUse(it)) out[it.id] = row.counted ? 'Counted once' : 'Attune to count it';
    else {
      out[it.id] = said.has(row.key) ? 'Counted once'
        : addsNothing(row.effects, character.inventory) || 'counted';
      said.add(row.key);
    }
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* a DM's own item                                                     */
/* ------------------------------------------------------------------ */

/** The kinds of rule the editor offers for an item. */
export const ITEM_RULE_KINDS = ['ac_bonus', 'save_bonus', 'ability_set', 'resistance', 'immunity',
  'condition_immunity', 'speed_grant', 'advantage_rule', 'proficiency'];

const whole = (v, lo, hi) => Number.isInteger(v) && v >= lo && v <= hi;

/** What is wrong with one rule of an item, in words. */
export function itemRuleProblems(effect) {
  const e = effect || {};
  if (!ITEM_RULE_KINDS.includes(e.type)) return [`An item cannot have a rule of the kind "${e.type}"`];
  const out = [];
  if (e.type === 'ac_bonus' || e.type === 'save_bonus') {
    if (!whole(e.value, 1, 5)) out.push('The bonus is a whole number from 1 to 5');
  }
  if (e.type === 'ac_bonus' && e.needsArmor !== undefined && typeof e.needsArmor !== 'boolean') {
    out.push('Say yes or no to whether it needs armour');
  }
  if (e.type === 'ability_set') {
    if (!ABILITIES.includes(e.ability)) out.push('Choose an ability');
    if (!whole(e.value, 1, 30)) out.push('The score is a whole number from 1 to 30');
  }
  return out;
}

/**
 * Put rules on a DM's own item. All of them are kept or none: one bad rule
 * leaves the record as it was, with what is wrong in words. `more` is the
 * editor's own check of the kinds this file does not judge.
 */
export function setItemRules(record, effects, more = () => []) {
  const list = Array.isArray(effects) ? effects : [];
  const problems = list.flatMap((e) => [...itemRuleProblems(e),
    ...(ITEM_RULE_KINDS.includes(e?.type) ? more(e).map((p) => p.say || String(p)) : [])]);
  if (!Array.isArray(effects)) problems.push('The rules are a list');
  if (problems.length) return { record, problems };
  return { record: { ...record, effects: list.map((e) => ({ ...e })) }, problems: [] };
}

/* ------------------------------------------------------------------ */
/* attunement                                                          */
/* ------------------------------------------------------------------ */

const SPECIES_WORDS = ['dwarf', 'elf', 'gnome', 'halfling', 'human', 'orc', 'dragonborn', 'goliath', 'tiefling'];
const CLASS_WORDS = ['barbarian', 'bard', 'cleric', 'druid', 'fighter', 'monk', 'paladin', 'ranger', 'rogue',
  'sorcerer', 'warlock', 'wizard'];

/** "by a Cleric, Druid, or Paladin" -> ['Cleric', 'Druid', 'Paladin'] */
const namesIn = (words) => String(words).replace(/^by\s+/i, '').split(/,|\bor\b/i)
  .map((w) => w.replace(/^\s*an?\s+/i, '').trim()).filter(Boolean);

const orList = (list) => (list.length < 3 ? list.join(' or ')
  : `${list.slice(0, -1).join(', ')} or ${list[list.length - 1]}`);

/**
 * May this hero attune to this thing? `note` is the book's own words on who
 * may ("by a Paladin", "by a Spellcaster", ""). Who may is asked before how
 * many, so a hero who may not is told that and not to end another.
 * A DM writes what they like there ("by a creature of good alignment"). Where
 * any of it names something this file does not know, the table judges it: the
 * words stand under the item's own, and nobody is refused.
 * Ending an attunement is never asked here.
 */
export function canAttune(character, item, derived, note = '') {
  const name = item?.name || 'this';
  if (!needsAttunement(item)) {
    return { ok: false, reason: 'no_attunement', says: `${name} needs no attunement.` };
  }
  const said = String(note || '').trim();
  if (said) {
    const classes = (character?.classes || []).filter((c) => Number(c.level) > 0)
      .map((c) => String(c.class).toLowerCase());
    const species = String(character?.species || '').toLowerCase();
    const attunedTo = new Set((character?.inventory || []).filter((i) => i.attuned).map(itemKey));
    // "by a Dwarf or a Creature Attuned to a Belt of Dwarvenkind"
    const [who, ...through] = said.split(/\s+or a creature attuned to\s+/i);
    const wanted = namesIn(who);
    const words = wanted.map((w) => w.toLowerCase());
    const met = words.some((w) => {
      if (w === 'spellcaster') return Boolean(derived?.spellcasting);
      if (SPECIES_WORDS.includes(w)) return species === w || species.endsWith(`-${w}`);
      return classes.includes(w) || !CLASS_WORDS.includes(w);
    }) || through.some((t) => attunedTo.has(slug(t.replace(/^an?\s+/i, ''))));
    if (!met) {
      const reason = words.includes('spellcaster') ? 'spellcaster'
        : words.some((w) => SPECIES_WORDS.includes(w)) ? 'species' : 'class';
      const whom = reason === 'spellcaster' ? 'a spellcaster'
        : `a ${orList(wanted)}${through.length ? `, or someone attuned to ${through.join(' or ')}` : ''}`;
      return { ok: false, reason, says: `Only ${whom} can attune to ${name}.` };
    }
  }
  const have = Number(derived?.attuned) || 0;
  const limit = Number(derived?.attunementLimit) || 3;
  if (have >= limit) {
    return { ok: false, reason: 'limit', says: have > limit
      ? `Attuned to ${have} things already, and this table allows ${limit}. End ${have - limit + 1} first.` : `Attuned to ${have} things already. End one first.` };
  }
  return { ok: true, reason: 'ok', says: '' };
}
