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
import { clampRepute, HAGGLE_LOWEST, haggleRules, repute, tidy } from './pricing.js';

export const SHOP_TYPES = {
  general:   { label: 'General store', kinds: ['gear'], markup: 1.0 },
  smith:     { label: 'Smith',         kinds: ['weapon', 'armor'], markup: 1.05 },
  alchemist: { label: 'Alchemist',     kinds: ['gear'], filter: /potion|acid|alchemist|antitoxin|oil/i, markup: 1.2 },
  arcane:    { label: 'Arcane dealer', kinds: ['magic'], markup: 1.15 },
};

/**
 * `ceiling` is the dearest plain thing a place stocks, in copper. `rarest` is
 * the rarest magic it has at all, whatever the price: nobody sells a ring of
 * wishes from a cart in a hamlet.
 */
export const SETTLEMENT = {
  hamlet:   { label: 'Hamlet',   stock: 8,  variance: 0.25, ceiling: 5000, rarest: 'common' },
  village:  { label: 'Village',  stock: 16, variance: 0.18, ceiling: 25000, rarest: 'uncommon' },
  town:     { label: 'Town',     stock: 30, variance: 0.12, ceiling: 200000, rarest: 'rare' },
  city:     { label: 'City',     stock: 55, variance: 0.08, ceiling: 100000000, rarest: 'legendary' },
};

/** Rarities, commonest first, and how often each turns up on a magic shelf. */
export const RARITIES = ['common', 'uncommon', 'rare', 'very rare', 'legendary'];
const TURNS_UP = { common: 8, uncommon: 5, rare: 2.5, 'very rare': 1, legendary: 0.25 };
export const rarityOf = (item) => String(item?.rarity || '').trim().toLowerCase();

const VENDORS = ['Aldric', 'Brenna', 'Corvin', 'Delphine', 'Ewan', 'Fenna',
  'Gorm', 'Hilde', 'Ilric', 'Jessa', 'Karn', 'Lisbet'];

/** SRD 5.2.1, "Magic Item Rarities and Values": 100, 400, 4,000, 40,000 and 200,000 GP. */
export const RARITY_CP = { common: 10000, uncommon: 40000, rare: 400000,
  'very rare': 4000000, legendary: 20000000 };

/**
 * Used once and gone: a potion, an arrow. The table's own note: "Halve the
 * value for a consumable item other than a Spell Scroll". A wondrous thing
 * that is used up says so only in its prose, and is priced whole.
 */
export const usedUp = (item) => /^potion\b/i.test(item?.kind || '')
  || /ammunition/i.test(item?.qualifier || '') || /^ammunition\b/i.test(item?.name || '');

/**
 * A Spell Scroll is worth twice what it costs to scribe, by the level of its
 * spell: the two the book prices outright (30 and 50 GP) are the first two of
 * these.
 */
const SCROLL_GP = [30, 50, 200, 300, 2000, 3000, 20000, 25000, 30000, 100000];
export function scrollPrice(item) {
  const at = /^spell scroll \((cantrip|level (\d))\)/i.exec(item?.name || '');
  return at ? SCROLL_GP[Number(at[2]) || 0] * 100 : null;
}

/**
 * What a magic item costs, or null when nobody can say. An item from a book
 * is priced by its rarity, and at half that when it is used up; a Spell Scroll
 * by the level of its spell; the few the book prices itself, and a DM's own,
 * may carry their own price instead. One
 * with neither is not put on the counter at a price we made up, and an
 * artifact is not for sale at all.
 */
export function magicPrice(item) {
  if (Number(item.costCp) > 0) return Number(item.costCp);
  if (scrollPrice(item)) return scrollPrice(item);
  const worth = RARITY_CP[rarityOf(item)] || null;
  return worth && usedUp(item) ? worth / 2 : worth;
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
    ...onSale(equipment.gear),
    ...magic.filter((m) => magicPrice(m) && (m.custom || !listed.has(m.name))).map((m) => ({
      ...m, kind: 'magic', costCp: magicPrice(m),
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
    // A DM's own item is in no book on a phone that has not read it: its words travel with it.
    ...(item.custom && item.text ? { text: item.text } : {}),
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
 * Draw `n` from a pool, each with its own chance, and none twice. A thing
 * with twice the weight is twice as likely to be the next one drawn.
 */
function draw(pool, n, weight, random) {
  return pool.map((item) => ({ item, key: random() ** (1 / Math.max(1e-6, weight(item))) }))
    .sort((a, b) => b.key - a.key).slice(0, n).map((x) => x.item);
}

/** How much of a shelf is kept under the counter for friends. */
const RESERVED = 0.15;

/**
 * What a thing on a shelf is called in the Story when one is sold. It used to
 * begin with the thing's place on the shelf, and a gap in the numbers said
 * how many were kept under the counter, and where. Now it says nothing, and
 * is not worked out from anything a player has seen. A shop kept before this
 * has its old keys, and they still count.
 */
function stockKey(item, taken) {
  for (;;) {
    const dice = new Uint32Array(2);
    if (globalThis.crypto?.getRandomValues) globalThis.crypto.getRandomValues(dice);
    else dice.forEach((_, i) => { dice[i] = Math.floor(Math.random() * 2 ** 32); });
    const key = `${[...dice].map((n) => n.toString(36)).join('').slice(0, 8)}-${item.id || item.name}`;
    if (!taken.has(key)) { taken.add(key); return key; }
  }
}

export function makeShop(catalog, typeKey, sizeKey, { campaignId = null, random = Math.random } = {}) {
  const type = SHOP_TYPES[typeKey];
  const size = SETTLEMENT[sizeKey];
  const cap = RARITIES.indexOf(size.rarest);
  let pool = catalog.filter((i) => type.kinds.includes(i.kind));
  if (type.filter) pool = pool.filter((i) => type.filter.test(i.name));
  // A hamlet does not stock plate armour, and no place stocks magic rarer
  // than it could ever have come by. A small place has a short shelf then,
  // not a long one of things it should not have.
  pool = pool.filter((i) => (i.kind === 'magic'
    ? RARITIES.indexOf(rarityOf(i)) <= cap && (i.costCp || 0) <= Math.max(size.ceiling, RARITY_CP[size.rarest])
    : (i.costCp || 0) <= size.ceiling));
  const chosen = draw(pool, size.stock, (i) => (i.kind === 'magic' ? TURNS_UP[rarityOf(i)] || 1 : 1), random);
  const vendor = VENDORS[Math.floor(random() * VENDORS.length)];
  const taken = new Set();
  const stock = chosen.map((item) => {
    const { id, equipped, ...goods } = carry(item);
    const swing = 1 + (random() * 2 - 1) * size.variance;
    return {
      ...goods,
      key: stockKey(item, taken),
      qty: item.kind === 'gear' ? 1 + Math.floor(random() * 5) : 1,
      priceCp: Math.max(1, tidy((item.costCp || 100) * type.markup * swing)),
    };
  });
  // The dearest few are not on the shelf. They are shown to friends.
  const kept = stock.length >= 6 ? Math.max(1, Math.round(stock.length * RESERVED)) : 0;
  for (const item of [...stock].sort((a, b) => b.priceCp - a.priceCp).slice(0, kept)) item.reserve = true;
  return {
    id: `shop-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`,
    name: `${vendor}'s ${type.label}`,
    vendor, type: typeKey, size: sizeKey, campaignId,
    standing: 0, factionId: null, haggle: haggleRules(null),
    stock,
  };
}

/** What the shop thinks of the party: its own number, -10 to 10. */
export const standingOf = (shop) => clampRepute(shop?.standing);

/** The shelf as this party is shown it: friends see what is kept back. */
export const onShelf = (shop) => (shop?.stock || [])
  .filter((item) => !item.reserve || repute(standingOf(shop)).reserve);

/**
 * What is left of each thing, what this hero's haggling has come to, and how
 * many times they have tried today. A day that the campaign does not count is
 * one long day. The attitude never stands past what the DM allows now, even
 * when it was won under a looser rule, and never more than fifteen dearer:
 * a line in the Story is only what some screen wrote.
 */
export function standing(shop, events, characterId = null, day = null) {
  const sold = {};
  let attitude = 0;
  let tried = 0;
  for (const ev of events) {
    if (ev.payload?.shopId !== shop.id) continue;
    if (ev.type === 'purchase') sold[ev.payload.stockKey] = (sold[ev.payload.stockKey] || 0) + 1;
    else if (ev.type === 'haggle' && ev.characterId === characterId) {
      attitude = Number(ev.payload.attitude) || 0;
      // One from before tries were counted has no day: it was some earlier day.
      if (day === null || ev.payload.day === day) tried += 1;
    }
  }
  const left = {};
  for (const item of shop.stock || []) left[item.key] = Math.max(0, item.qty - (sold[item.key] || 0));
  const rules = haggleRules(shop);
  // Where the DM has ended haggling, the price asked is the price: what was
  // won or lost before is set aside, and comes back if haggling does.
  return { left, attitude: rules.on ? Math.max(HAGGLE_LOWEST, Math.min(rules.most, attitude)) : 0, tried,
    triesLeft: Math.max(0, rules.tries - tried) };
}

/** The kept shops of one campaign, or of no campaign at all. */
export const shopsOf = (shops, campaign) => shops
  .filter((s) => (s.campaignId || null) === (campaign?.id || null) && Array.isArray(s.stock))
  .sort((a, b) => String(a.name).localeCompare(String(b.name)));
