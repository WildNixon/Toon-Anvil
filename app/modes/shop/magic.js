/**
 * Magic weapons and armour as something a hero can swing or wear.
 *
 * The compendium says "Weapon (Any Simple or Martial), +1": a rule, not a
 * thing. In a pack it has to be a longsword, or the sheet has no dice for it.
 * Here the entry and a plain weapon or armour are put together: the plain one
 * gives the dice, the properties and the armour class, the entry its bonus.
 */

import { compendium, compendiumWithCustom } from '../../core/db.js';
import { slug } from '../../core/rules2024.js';
import { hindersNobody } from '../../core/items.js';
import { isVeiled } from '../../core/veil.js';
import { actionSheet } from '../../ui/kit.js';
import { carry, magicPrice } from './stock.js';

/** "wielded as a magic Quarterstaff that grants a +2 bonus to attack rolls" */
const WIELDED = /\bmagic ([A-Z][a-z]+) that grants a \+([1-3]) bonus to attack rolls and damage rolls/;
const TO_HIT = /\+([1-3]) bonus to (?:the )?attack (?:rolls )?and damage rolls made with (?:this|it)/;
const TO_AC = /\+([1-3]) bonus to (?:Armor Class|AC)\b(?! against)/;

/** Kinds a homebrew entry may ask for that the book has no category for. */
const FAMILIES = { sword: /sword|rapier|scimitar/i, axe: /axe|halberd/i, bow: /bow\b/i };

const isShield = (a) => /^shield/i.test(a.category || '');

/**
 * What an entry is made on: {what: 'weapon'|'armour', bases, bonus}, or null
 * for a thing that is neither. Magic ammunition is neither: its bonus belongs
 * to an arrow, and the pack does not know which arrow is on the string.
 */
export function madeOn(entry, { weapons = [], armor = [] } = {}) {
  const text = entry.text || '';
  // Homebrew keeps it in the kind: "Weapon (longsword)".
  const said = entry.qualifier || /\(([^)]+)\)/.exec(entry.kind || '')?.[1] || '';
  const staff = WIELDED.exec(text);
  if (staff) {
    const bases = weapons.filter((w) => w.name === staff[1]);
    return bases.length ? { what: 'weapon', bases, bonus: Number(staff[2]) } : null;
  }
  const kind = /^(weapon|armou?r)\b/i.exec(entry.kind || '')?.[0].toLowerCase();
  if (!kind || /ammunition/i.test(said)) return null;
  const weapon = kind === 'weapon';
  const all = weapon ? weapons.map((w) => ({ ...w, kind: 'weapon' })) : armor.map((a) => ({ ...a, kind: 'armor' }));
  const bonus = Number(entry.bonus ?? (weapon ? TO_HIT : TO_AC).exec(text)?.[1]) || 0;
  const [rule, not] = said.split(/,?\s+except\s+/i);
  const names = said.split(/,\s*(?:or\s+)?|\s+or\s+/i).map((n) => n.trim().toLowerCase());
  let bases = all.filter((b) => names.includes(b.name.toLowerCase()));
  if (!bases.length) {
    const family = Object.keys(FAMILIES).find((f) => new RegExp(`\\b${f}s?\\b`, 'i').test(rule));
    const wants = ['light', 'medium', 'heavy', 'melee', 'ranged', 'simple', 'martial']
      .filter((w) => new RegExp(`\\b${w}\\b`, 'i').test(rule));
    bases = all.filter((b) => (weapon || !isShield(b)) && b.name !== not
      && (!weapon || !family || FAMILIES[family].test(b.name))
      && (!wants.length || wants.some((w) => new RegExp(`\\b${w}\\b`, 'i').test(b.category))));
  }
  return bases.length ? { what: weapon ? 'weapon' : 'armour', bases, bonus } : null;
}

/** The entry on that base, as it goes into a pack. */
export function forge(entry, base, { bonus }, costCp = magicPrice(entry) || 0) {
  const text = entry.text || '';
  const plain = /^(weapon|armor|shield), (\+\d)$/i.exec(entry.name);
  const alone = entry.name.toLowerCase().includes(base.name.toLowerCase())
    || (entry.qualifier || '').toLowerCase() === base.name.toLowerCase() || WIELDED.test(text);
  const deals = /\bdeals ([A-Z][a-z]+) damage instead of/.exec(text)?.[1];
  // The mithral version has neither field, so that nothing says it hinders.
  const { strength, stealth, ...light } = base;
  return {
    ...carry({ ...(hindersNobody({ magic: entry.name }) ? light : base), name: plain ? `${base.name}, ${plain[2]}` : alone ? entry.name : `${entry.name} (${base.name})`,
      damage: base.damage && deals ? base.damage.replace(/[A-Za-z]+$/, deals) : base.damage,
      properties: /with the Finesse property/.test(text) ? `Finesse, ${base.properties}` : base.properties,
      rarity: entry.rarity, attunement: entry.attunement }, costCp),
    // A DM's own weapon keeps its words and its rules, as carry() keeps any own item's.
    ...(entry.custom && entry.text ? { text: entry.text } : {}),
    ...(entry.custom && entry.effects?.length ? { effects: entry.effects } : {}),
    base: base.name, bonus, magical: true, magic: entry.name,
  };
}

/** The books both parts come from. */
export async function smithy() {
  const [equipment, items] = await Promise.all([compendium('equipment'), compendiumWithCustom('magic-items')]);
  return { equipment, items };
}

/**
 * The entries a name stands for. A pack from before "+1, +2, or +3" was three
 * entries still has the one name, and so may mean any of the three.
 */
export function entriesNamed(name, items) {
  const id = slug(name);
  const hit = items.find((m) => m.name === name) || items.find((m) => slug(m.name) === id);
  return hit ? [hit] : items.filter((m) => m.replaces && m.replaces === id);
}

/** What a thing in a pack could be put to use as, or null. Never asked of a veiled one: its name is only a look. */
export function unmade(item, { equipment, items }) {
  if (isVeiled(item)) return null;
  if (item.base || item.kind === 'weapon' || item.kind === 'armor') return null;
  const entries = entriesNamed(item.name, items);
  const made = entries[0] && madeOn(entries[0], equipment);
  return made ? { entries, ...made } : null;
}

/**
 * A thing by the name somebody typed: "longsword", "+1 longsword",
 * "Longsword +1", "Flame Tongue". Null when no book has it.
 */
export function byName(name, { equipment, items }) {
  const plus = /(?:^|[\s,])\+([1-3])(?=\s|$)/.exec(name)?.[1];
  const id = slug(plus ? name.replace(/,?\s*\+[1-3]\s*/, ' ') : name);
  const base = [...equipment.weapons.map((w) => ({ ...w, kind: 'weapon' })),
    ...equipment.armor.map((a) => ({ ...a, kind: 'armor' }))]
    .find((b) => [slug(b.name), slug(b.name.replace(/ Armor$/, ''))].includes(id));
  if (base && !plus) return { item: carry(base) };
  if (base) {
    const entry = items.find((m) => m.id === `${base.kind === 'weapon' ? 'weapon' : isShield(base) ? 'shield' : 'armor'}-${plus}`);
    return entry ? { item: forge(entry, base, madeOn(entry, equipment)) } : null;
  }
  const [entry] = entriesNamed(name, items);
  return entry ? { entry } : null;
}

/**
 * Ask what a magic item is, when there is something to ask, and make it.
 * Resolves the pack item; the thing as it is when it is no weapon and no
 * armour; null when the question was called off.
 */
export async function askMade(item, books) {
  const found = unmade(item, books);
  if (!found) return item;
  let entry = found.entries[0];
  if (found.entries.length > 1) {
    const which = await actionSheet({ title: `${item.name}: which one?`,
      actions: found.entries.map((m) => ({ id: m.id, label: m.name })) });
    if (which === null) return null;
    entry = found.entries.find((m) => m.id === which);
  }
  const made = madeOn(entry, books.equipment);
  let [base] = made.bases;
  if (made.bases.length > 1) {
    const which = await actionSheet({ title: `${entry.name}: which ${made.what}?`,
      actions: made.bases.map((b) => ({ id: b.name, label: b.name })) });
    if (which === null) return null;
    base = made.bases.find((b) => b.name === which);
  }
  return { ...forge(entry, base, made, item.costCp),
    ...(item.id ? { id: item.id } : {}), qty: item.qty || 1,
    equipped: Boolean(item.equipped), ...(item.attuned ? { attuned: true } : {}) };
}
