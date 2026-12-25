/**
 * What a shop has on its shelves, for the player's Market and the DM's World.
 *
 * A shop that is kept is written down once and never changed again. What is
 * left on the shelf, and how the vendor feels about somebody, are worked out
 * from the purchases and the haggling in the Story. At a table only the DM may
 * write a shop, so a player's purchase could never have counted the stock
 * down - and two phones buying at once would have undone each other.
 */

import { compendium, compendiumWithCustom } from '../../core/db.js';
import { ruled } from '../../core/items.js';

export const SHOP_TYPES = {
  general:   { label: 'General store', kinds: ['gear'], markup: 1.0 },
  smith:     { label: 'Smith',         kinds: ['weapon', 'armor'], markup: 1.05 },
  alchemist: { label: 'Alchemist',     kinds: ['gear'], filter: /potion|acid|alchemist|antitoxin|oil/i, markup: 1.2 },
  arcane:    { label: 'Arcane dealer', kinds: ['magic'], markup: 1.5 },
};

export const SETTLEMENT = {
  hamlet:   { label: 'Hamlet',   stock: 8,  variance: 0.25, ceiling: 5000 },
  village:  { label: 'Village',  stock: 16, variance: 0.18, ceiling: 25000 },
  town:     { label: 'Town',     stock: 30, variance: 0.12, ceiling: 200000 },
  city:     { label: 'City',     stock: 55, variance: 0.08, ceiling: 100000000 },
};

const VENDORS = ['Aldric', 'Brenna', 'Corvin', 'Delphine', 'Ewan', 'Fenna',
  'Gorm', 'Hilde', 'Ilric', 'Jessa', 'Karn', 'Lisbet'];

/** "Magic Item Rarities and Values" in the 2024 rules. */
const RARITY_CP = { common: 10000, uncommon: 40000, rare: 400000,
  'very rare': 4000000, legendary: 20000000 };
/** Twice what it costs to write one, for a cantrip and the levels 1 to 9. */
const SCROLL_CP = [3000, 5000, 20000, 30000, 200000, 300000, 2000000, 2500000, 3000000, 10000000];

/** Gone once it is used: half the price. */
function isUsedUp(item) {
  const kind = `${item.itemKind || ''} ${item.kind || ''} ${item.qualifier || ''}`;
  if (/\bpotion\b|\b(?:ammunition|arrow|bolt|bullet|needle)s?\b/i.test(kind)) return true;
  // A manual regains its magic; glue and candles do not.
  if (/^(?:manual|tome) of (?!golems)/i.test(item.name || '')) return false;
  if (/^(?:candle of invocation|sovereign glue|universal solvent)$/i.test(item.name || '')) return true;
  const rules = (Array.isArray(item.effects) ? item.effects : []).filter((e) => e?.type !== 'resource');
  return rules.length > 0 && rules.every((e) => e?.consumes);
}

/**
 * What a magic item costs, or null when nobody can say. An item from a book
 * is priced by its rarity; the few the book prices itself, and a DM's own,
 * may carry their own price instead. One with neither is not put on the counter at a price we made up, and an
 * artifact is not for sale at all.
 */
export function magicPrice(item) {
  if (Number(item.costCp) > 0) return Number(item.costCp);
  const scroll = /^spell scroll \((?:level (\d)|cantrip)\)$/i.exec(item.name || '');
  if (scroll) return SCROLL_CP[Number(scroll[1]) || 0];
  const cp = RARITY_CP[String(item.rarity || '').trim().toLowerCase()];
  return cp ? cp / (isUsedUp(item) ? 2 : 1) : null;
}

/**
 * A magic item by its id. "+1, +2, or +3" used to be one entry with one id;
 * that id now means the first of the versions that took its place.
 */
export const magicItem = (items, id) => items.find((m) => m.id === id)
  || items.find((m) => m.replaces === id) || null;

/**
 * Gear as a shop sells it: arrows by the twenty, and nothing the book has no
 * price for ("Arcane Focus" is only a heading; its crystal and orb have one).
 */
const onSale = (gear) => gear.map((g) => (g.bundle ? { ...g, ...g.bundle } : g))
  .filter((g) => g.costCp > 0).map((g) => ({ ...g, kind: 'gear' }));

export async function loadCatalog() {
  const [equipment, magic] = await Promise.all([
    compendium('equipment'), compendiumWithCustom('magic-items'),
  ]);
  // The book lists the plain Potion of Healing twice. One of them is enough.
  const listed = new Set(equipment.gear.map((g) => g.name));
  return [
    ...equipment.weapons.map((w) => ({ ...w, kind: 'weapon' })),
    ...equipment.armor.map((a) => ({ ...a, kind: 'armor' })),
    // A Potion of Healing is on the list of gear, and does what the magic item does.
    ...onSale(equipment.gear).map((g) => {
      const same = magic.find((m) => m.inBook && !m.custom && m.name === g.name);
      return same ? { ...g, ...ruled(same) } : g;
    }),
    ...magic.filter((m) => magicPrice(m) && (m.custom || !listed.has(m.name))).map((m) => ({
      ...m, itemKind: m.kind, kind: 'magic', costCp: magicPrice(m),
    })),
  ];
}

/** An id nothing else in the pack has: two of one potion are two things. */
export const packId = () => `it-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;

/**
 * One thing as it goes into a pack: what the sheet reads, and no more. The
 * category is what tells a bow from a sword, so it always travels.
 */
export function carry(item, costCp = item.costCp || 0) {
  return {
    id: packId(), name: item.name, kind: item.kind || 'gear', qty: 1,
    category: item.category, weight: item.weight, damage: item.damage,
    properties: item.properties, mastery: item.mastery, ac: item.ac,
    rarity: item.rarity, attunement: item.attunement, equipped: false, costCp,
    ...ruled(item),
  };
}

function shuffle(arr, random) {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i -= 1) {
    const j = Math.floor(random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

/**
 * May chance put it before the players? What an adventure brought in is the
 * DM's alone (`dmOnly`), and its name on a shelf or in a hoard would tell it.
 */
export const mayTurnUp = (item) => !item.dmOnly;

export function makeShop(catalog, typeKey, sizeKey, { campaignId = null, random = Math.random } = {}) {
  const type = SHOP_TYPES[typeKey];
  const size = SETTLEMENT[sizeKey];
  let pool = catalog.filter((i) => type.kinds.includes(i.kind) && mayTurnUp(i));
  if (type.filter) pool = pool.filter((i) => type.filter.test(i.name));
  // Cheap things are common; a hamlet does not stock plate armour.
  const affordable = pool.filter((i) => (i.costCp || 0) <= size.ceiling);
  const chosen = shuffle(affordable.length > 4 ? affordable : pool, random).slice(0, size.stock);
  const vendor = VENDORS[Math.floor(random() * VENDORS.length)];
  return {
    id: `shop-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`,
    name: `${vendor}'s ${type.label}`,
    vendor, type: typeKey, size: sizeKey, campaignId,
    stock: chosen.map((item, n) => {
      const { id, equipped, ...goods } = carry(item);
      const swing = 1 + (random() * 2 - 1) * size.variance;
      return {
        ...goods,
        key: `${n}-${item.id || item.name}`,
        qty: item.kind === 'gear' ? 1 + Math.floor(random() * 5) : 1,
        priceCp: Math.max(1, Math.round((item.costCp || 100) * type.markup * swing)),
      };
    }),
  };
}

/** What is left of each thing, and what this hero's haggling has come to. */
export function standing(shop, events, characterId = null) {
  const sold = {};
  let attitude = 0;
  for (const ev of events) {
    if (ev.payload?.shopId !== shop.id) continue;
    if (ev.type === 'purchase') sold[ev.payload.stockKey] = (sold[ev.payload.stockKey] || 0) + 1;
    else if (ev.type === 'haggle' && ev.characterId === characterId) {
      attitude = Number(ev.payload.attitude) || 0;
    }
  }
  const left = {};
  for (const item of shop.stock || []) left[item.key] = Math.max(0, item.qty - (sold[item.key] || 0));
  return { left, attitude };
}

/** The kept shops of one campaign, or of no campaign at all. */
export const shopsOf = (shops, campaign) => shops
  .filter((s) => (s.campaignId || null) === (campaign?.id || null) && Array.isArray(s.stock))
  .sort((a, b) => String(a.name).localeCompare(String(b.name)));
