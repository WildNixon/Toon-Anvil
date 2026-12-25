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
import { slug } from '../../core/rules2024.js';
import { clampRepute, haggleRules, repute, tidy } from './pricing.js';
import { haggledSoFar, leftNow } from './market.js';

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
 * The wondrous things that are used up. They say so only in their prose, so
 * they are named here. One that holds many uses (a necklace of fireballs, a
 * bag of beans, a deck of illusions) is priced whole: that is our own choice.
 */
const USED_UP = new Set(['bead-of-force', 'bead-of-nourishment', 'dust-of-disappearance', 'dust-of-dryness',
  'dust-of-sneezing-and-choking', 'feather-token-anchor', 'feather-token-bird', 'feather-token-fan',
  'feather-token-swan-boat', 'feather-token-tree', 'feather-token-whip', 'sovereign-glue', 'universal-solvent',
  'elemental-gem', 'manual-of-golems', 'candle-of-invocation']);

/**
 * Used once and gone: a potion, an arrow, a pinch of dust. The table's own
 * note: "Halve the value for a consumable item other than a Spell Scroll".
 */
export const usedUp = (item) => USED_UP.has(item?.id) || /^potion\b/i.test(item?.kind || '')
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
 * What a thing the DM made costs: the value of its rarity and the price of
 * the plain thing under it. Without that, made plate would cost less than
 * plain. Null for a rarity nobody knows.
 */
export function madePrice(rarity, baseCp = 0) {
  const worth = RARITY_CP[rarityOf({ rarity })];
  return worth ? worth + baseCp : null;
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

/**
 * Everything a shop may sell, each with its price. `unpriced` adds the magic
 * nobody can put a price on (an artifact, a DM's own thing of no rarity): it
 * is never for sale, and it can still be given.
 */
export async function loadCatalog({ unpriced = false } = {}) {
  const [equipment, magic] = await Promise.all([
    compendium('equipment'), compendiumWithCustom('magic-items'),
  ]);
  // The book lists the plain Potion of Healing twice. One of them is enough.
  const listed = new Set(equipment.gear.map((g) => g.name));
  return [
    ...equipment.weapons.map((w) => ({ ...w, kind: 'weapon' })),
    ...equipment.armor.map((a) => ({ ...a, kind: 'armor' })),
    ...onSale(equipment.gear),
    ...magic.filter((m) => (unpriced || magicPrice(m)) && (m.custom || !listed.has(m.name))).map((m) => ({
      ...m, kind: 'magic', costCp: magicPrice(m) || 0,
    })),
  ];
}

/** An id nothing else in the pack has: two of one potion are two things. */
export const packId = () => `it-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;

/** What a magic thing has over a plain one, and what armour asks: passed on where it is there. */
const AS_IT_IS = ['made', 'base', 'bonus', 'magical', 'magic', 'strength', 'stealth'];

/**
 * One thing as it goes into a pack: what the sheet reads, and no more. The
 * category is what tells a bow from a sword, so it always travels. `costCp` is
 * what was paid, which a sale goes by. Bought for less than the book asks, it
 * keeps that price too, in `listCp`: a spell asks what a thing is worth.
 *
 * Words and rules travel only with what is in no book: a DM's own item, a
 * made one, or a row of a shelf (it has a `key`, and nothing in the books
 * does). shelfRow() lets words onto a row only for the first two, so a row
 * that has any needs no mark of its own, on an old shelf either.
 */
export function carry(item, costCp = item.costCp || 0) {
  const ownWords = item.custom || item.made || item.key;
  return {
    id: packId(), name: item.name, kind: item.kind || 'gear', qty: 1,
    category: item.category, weight: item.weight, damage: item.damage,
    properties: item.properties, mastery: item.mastery, ac: item.ac,
    rarity: item.rarity, attunement: item.attunement, equipped: false, costCp,
    ...(item.costCp > costCp ? { listCp: item.costCp } : {}),
    ...Object.fromEntries(AS_IT_IS.filter((field) => item[field] !== undefined).map((field) => [field, item[field]])),
    ...(ownWords && item.text ? { text: item.text } : {}),
    ...(ownWords && item.effects?.length ? { effects: item.effects } : {}),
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
 * The shelf with its dearest few kept for friends, and nothing else kept: of
 * six things or more, about one in seven; of fewer, none. At one price the
 * thing earlier on the shelf is kept first. The rows that come back are new.
 */
export function holdBack(stock) {
  const rows = (stock || []).map(({ reserve, ...row }) => row);
  const kept = rows.length >= 6 ? Math.max(1, Math.round(rows.length * RESERVED)) : 0;
  for (const row of [...rows].sort((a, b) => b.priceCp - a.priceCp).slice(0, kept)) row.reserve = true;
  return rows;
}

/** One thing as a row of a shelf: what a pack would hold of it, a price and a count. */
function shelfRow(item, key, priceCp, qty) {
  const { id, equipped, ...goods } = carry(item);
  return { ...goods, key, qty, priceCp };
}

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

/**
 * May chance put it before the players? What an adventure brought in is the
 * DM's alone (`dmOnly`), and its name on a shelf or in a hoard would tell it.
 */
export const mayTurnUp = (item) => !item.dmOnly;

export function makeShop(catalog, typeKey, sizeKey, { campaignId = null, random = Math.random } = {}) {
  const type = SHOP_TYPES[typeKey];
  const size = SETTLEMENT[sizeKey];
  const cap = RARITIES.indexOf(size.rarest);
  let pool = catalog.filter((i) => type.kinds.includes(i.kind) && mayTurnUp(i));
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
    const swing = 1 + (random() * 2 - 1) * size.variance;
    // The count is rolled before the price, as it always was: a seed gives the shelf it gave.
    const qty = item.kind === 'gear' ? 1 + Math.floor(random() * 5) : 1;
    return shelfRow(item, stockKey(item, taken),
      Math.max(1, tidy((item.costCp || 100) * type.markup * swing)), qty);
  });
  return {
    id: `shop-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`,
    name: `${vendor}'s ${type.label}`,
    vendor, type: typeKey, size: sizeKey, campaignId,
    standing: 0, factionId: null, haggle: haggleRules(null), custom: { on: true, from: 0 },
    // The dearest few are not on the shelf. They are shown to friends, until the DM says otherwise.
    holdBack: true,
    stock: holdBack(stock),
  };
}

/** A thing in the catalog by its name as typed, capitals and outer spaces aside; then by its id. */
export function findInCatalog(catalog, name) {
  const typed = String(name || '').trim().toLowerCase();
  if (!typed) return null;
  const list = (catalog || []).filter((i) => i?.name);
  return list.find((i) => i.name.trim().toLowerCase() === typed)
    || list.find((i) => slug(i.name) === slug(typed)) || null;
}

const whole = (n, lo, hi) => Number.isInteger(n) && n >= lo && n <= hi;

/**
 * One change the DM makes to a shelf that is not open yet. The shop that
 * comes back is a new one; the one given is never touched. A change that
 * cannot be made (a thing the shelf does not have, a price under one copper,
 * a count that is not 1 to 99) gives the shop back as it was, the very same
 * one, which is how the screen knows to say so.
 *
 *   { op: 'price', key, priceCp }      kept as typed, not rounded
 *   { op: 'count', key, qty }
 *   { op: 'reserve', key, on }         "kept for friends" on one thing
 *   { op: 'remove', key }
 *   { op: 'add', item, priceCp, qty }  a catalog entry, put at the end; with no
 *                                      price it asks what this kind of shop asks
 *   { op: 'holdBack', on }             off keeps nothing back; on keeps the dearest few again
 */
export function editShelf(shop, op) {
  const stock = shop?.stock;
  if (!Array.isArray(stock) || !op) return shop;
  const has = stock.some((row) => row.key === op.key);
  const row = (change) => ({ ...shop, stock: stock.map((r) => (r.key === op.key ? change(r) : r)) });
  switch (op.op) {
    case 'price':
      return has && whole(op.priceCp, 1, Infinity) ? row((r) => ({ ...r, priceCp: op.priceCp })) : shop;
    case 'count':
      return has && whole(op.qty, 1, 99) ? row((r) => ({ ...r, qty: op.qty })) : shop;
    case 'reserve':
      return has ? row(({ reserve, ...r }) => (op.on ? { ...r, reserve: true } : r)) : shop;
    case 'remove':
      return has ? { ...shop, stock: stock.filter((r) => r.key !== op.key) } : shop;
    case 'add': {
      const item = op.item;
      const markup = SHOP_TYPES[shop.type]?.markup || 1;
      const priceCp = op.priceCp ?? Math.max(1, tidy((item?.costCp || 100) * markup));
      const qty = op.qty ?? 1;
      if (!item?.name || !whole(priceCp, 1, Infinity) || !whole(qty, 1, 99)) return shop;
      const key = stockKey(item, new Set(stock.map((r) => r.key)));
      return { ...shop, stock: [...stock, shelfRow(item, key, priceCp, qty)] };
    }
    case 'holdBack':
      return { ...shop, holdBack: !!op.on,
        stock: op.on ? holdBack(stock) : stock.map(({ reserve, ...r }) => r) };
    default:
      return shop;
  }
}

/** What the shop thinks of the party: its own number, -10 to 10. */
export const standingOf = (shop) => clampRepute(shop?.standing);

/** The shelf as this party is shown it: friends see what is kept back. */
export const onShelf = (shop) => (shop?.stock || [])
  .filter((item) => !item.reserve || repute(standingOf(shop)).reserve);

/**
 * What is left of each thing on this day, what this hero's haggling has come
 * to, and how many times they have tried today. A day that the campaign does
 * not count is one long day. The attitude never stands past what the DM
 * allows now, even when it was won under a looser rule, and never more than
 * fifteen dearer: a line in the Story is only what some screen wrote.
 */
export function standing(shop, events, characterId = null, day = null) {
  const { attitude, tried, triesLeft } = haggledSoFar(shop, events, characterId, day);
  return { left: leftNow(shop, events, day), attitude, tried, triesLeft };
}

/**
 * Whether the DM is offered to price this shop again: it was opened before
 * 3.7 put prices right. Every shop made since has all three of these, and
 * none before had them unless the DM set each by hand.
 */
export const wasPricedBefore = (shop) => shop?.priced !== true
  && ['factionId', 'haggle', 'standing'].some((field) => shop?.[field] === undefined);

/**
 * An old shop with its prices from the books as they are now, and nothing
 * else changed. No chance in it, so a second press gives the same. A thing no
 * book has keeps its price, and so does a made one whatever its name:
 * `unknown` counts those, `changed` the prices that are another than before.
 */
export function priceAgain(shop, catalog) {
  const markup = SHOP_TYPES[shop.type]?.markup || 1;
  const called = (text) => String(text || '').trim().toLowerCase();
  let changed = 0;
  let unknown = 0;
  const stock = (shop.stock || []).map((row) => {
    const id = /^a?\d+-(.+)$/.exec(row.key)?.[1];
    const entry = (id && (catalog.find((i) => i.id === id) || catalog.find((i) => i.replaces === id)))
      || catalog.find((i) => called(i.name) === called(row.name));
    if (row.made || !(entry?.costCp > 0)) { unknown += 1; return row; }
    const priceCp = Math.max(1, tidy(entry.costCp * markup));
    if (priceCp !== row.priceCp) changed += 1;
    return { ...row, priceCp, costCp: entry.costCp };
  });
  return { shop: { ...shop, stock, priced: true }, changed, unknown };
}

/** The kept shops of one campaign, or of no campaign at all. */
export const shopsOf = (shops, campaign) => shops
  .filter((s) => (s.campaignId || null) === (campaign?.id || null) && Array.isArray(s.stock))
  .sort((a, b) => String(a.name).localeCompare(String(b.name)));
