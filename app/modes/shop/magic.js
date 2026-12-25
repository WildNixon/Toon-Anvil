/**
 * Magic weapons and armour as something a hero can swing or wear.
 *
 * The compendium says "Weapon (Any Simple or Martial), +1": a rule, not a
 * thing. In a pack it has to be a longsword, or the sheet has no dice for it.
 * Here the entry and a plain weapon or armour are put together: the plain one
 * gives the dice, the properties and the armour class, the entry its bonus.
 */

import { compendium, compendiumWithCustom } from '../../core/db.js';
import { fromCopper, slug } from '../../core/rules2024.js';
import { ruled } from '../../core/items.js';
import { actionSheet } from '../../ui/kit.js';
import { carry, magicPrice } from './stock.js';

/** "wielded as a magic Quarterstaff that grants a +2 bonus to attack rolls" */
const WIELDED = /\bmagic ([a-z]+) that grants an? \+([1-3]) bonus to attack (?:rolls )?and damage rolls/i;
/** The same staff with no plus of its own. */
const AS_ONE = /\b(?:wielded|functions) as a magic ([a-z]+)\b/i;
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
  const staff = WIELDED.exec(text) || AS_ONE.exec(text);
  if (staff) {
    const bases = weapons.filter((w) => w.name.toLowerCase() === staff[1].toLowerCase());
    return bases.length ? { what: 'weapon', bases, bonus: Number(staff[2] ?? TO_HIT.exec(text)?.[1]) || 0 } : null;
  }
  const kind = /^(weapon|armou?r)\b/i.exec(entry.kind || '')?.[0].toLowerCase();
  if (!kind || /\b(?:ammunition|arrow|bolt|bullet|needle)s?\b/i.test(said)) return null;
  const weapon = kind === 'weapon';
  const all = weapon ? weapons.map((w) => ({ ...w, kind: 'weapon' })) : armor.map((a) => ({ ...a, kind: 'armor' }));
  const bonus = Number(entry.bonus ?? (weapon ? TO_HIT : TO_AC).exec(text)?.[1]) || 0;
  const [rule, not] = said.split(/,?\s+except\s+/i);
  // "Crossbow, hand" is how the older books sort a hand crossbow.
  const names = said.replace(/\b(crossbow),\s*(hand|light|heavy)\b/i, '$2 $1').split(/,\s*(?:or\s+)?|\s+or\s+/i).map((n) => n.trim().toLowerCase());
  let bases = all.filter((b) => names.some((n) => [n, `${n} armor`].includes(b.name.toLowerCase())));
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

/** "Add that item's cost to the magic item's value." A price the DM wrote is the price of the whole. */
const priceOn = (entry, base, had) => (Number(entry.costCp) > 0 ? had || entry.costCp : had ? had + (base.costCp || 0) : 0);

/** The entry on that base, as it goes into a pack. */
export function forge(entry, base, { bonus }, costCp = priceOn(entry, base, magicPrice(entry))) {
  const text = entry.text || '';
  const plain = /^(weapon|armor|shield), (\+\d)$/i.exec(entry.name);
  const alone = entry.name.toLowerCase().includes(base.name.toLowerCase())
    || (entry.qualifier || '').toLowerCase() === base.name.toLowerCase() || WIELDED.test(text) || AS_ONE.test(text);
  const deals = /\bdeals ([A-Z][a-z]+) damage instead of/.exec(text)?.[1];
  return {
    ...ruled(entry), ...carry({ ...base, name: plain ? `${base.name}, ${plain[2]}` : alone ? entry.name : `${entry.name} (${base.name})`,
      damage: base.damage && deals ? base.damage.replace(/[A-Za-z]+$/, deals) : base.damage,
      properties: /with the Finesse property/.test(text) ? `Finesse, ${base.properties}` : base.properties,
      rarity: entry.rarity, attunement: entry.attunement }, costCp),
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
  // The DM's own of that name goes before the book's.
  const hit = items.find((m) => m.custom && slug(m.name) === id) || items.find((m) => m.name === name) || items.find((m) => slug(m.name) === id);
  return hit ? [hit] : items.filter((m) => m.replaces && m.replaces === id);
}

/** What a thing in a pack could be put to use as, or null. */
export function unmade(item, { equipment, items }) {
  if (item.base || item.kind === 'weapon' || item.kind === 'armor') return null;
  // The entry it was given out from; or, where the reader may not see that
  // entry, the thing itself, which has all of its words and rules; or the name.
  const from = item.from && items.find((m) => m.custom && (m.shadowed || m.id) === item.from);
  const itself = item.from && { ...item, kind: item.itemKind || '' };
  // With no `from` it is the book's, whatever the DM has called by that name.
  const inBook = items.some((m) => !m.custom && slug(m.name) === slug(item.name));
  const entries = from ? [from] : itself && madeOn(itself, equipment) ? [itself] : entriesNamed(item.name, inBook ? items.filter((m) => !m.custom) : items);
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
 * armour; null when the question was called off. `price(costCp)` is what a
 * shop asks for a thing of that worth, said beside each choice.
 */
export async function askMade(item, books, { price = null } = {}) {
  const found = unmade(item, books);
  if (!found) return item;
  let entry = found.entries[0];
  if (found.entries.length > 1) {
    const which = await actionSheet({ title: `${item.name}: which one?`,
      actions: found.entries.map((m) => ({ id: m.id, label: m.name })) });
    if (which === null) return null;
    entry = found.entries.find((m) => m.id === which);
  }
  // What the DM has told stays told.
  if (entry.curse && String(item.text || '').includes(entry.curse)) entry = { ...entry, curseTold: true };
  const made = madeOn(entry, books.equipment);
  let [base] = made.bases;
  // One base alone is asked for too when it adds to what is to be paid.
  if (made.bases.length > 1 || (price && price(priceOn(entry, base, item.costCp)) !== price(item.costCp))) {
    const which = await actionSheet({ title: `${entry.name}: which ${made.what}?`,
      actions: made.bases.map((b) => ({ id: b.name, label: price ? `${b.name}, ${fromCopper(price(priceOn(entry, b, item.costCp)))}` : b.name })) });
    if (which === null) return null;
    base = made.bases.find((b) => b.name === which);
  }
  return { ...forge(entry, base, made, priceOn(entry, base, item.costCp)),
    ...(item.id ? { id: item.id } : {}), qty: item.qty || 1,
    equipped: Boolean(item.equipped), ...(item.attuned ? { attuned: true } : {}) };
}
