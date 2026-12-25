/**
 * The G2 collector: what foundry-gym/contracts/G2-artifacts.md promises, with its amendments.
 *
 *     GYM_RUN_DIR=<run folder> node tools/g2_collect.mjs
 *
 * It imports the modules a browser loads from app/, calls them on the fixed
 * cases written below, and writes what they answered into the run folder. It
 * holds no rule of the market: a case says what was bought, tried or changed,
 * never what that should come to. Nothing is drawn at random, so two runs
 * write the same rows.
 *
 * G2_BREAK=restock|demand|haggle|ripples|steps breaks one thing on purpose,
 * between the case and the shipped code or between the code and the file, so a
 * lane can be seen to fail. Such a run is never a counted run.
 *
 * WHAT THE APP ANSWERS NEVER STOPS A RUN. A shipped function that throws, or
 * gives nothing, for one case is a row that says so in `app_error`, with null
 * where the answer should stand. The checks at the end count what each case was
 * built to ask (`asks`), never what came back, so a fault of the app reaches
 * the grader as wrong rows. Only a function that is not there at all, or fewer
 * cases than the contract says, writes nothing and ends with an error.
 */

import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const APP = pathToFileURL(`${ROOT}/app/`).href;
const BREAKS = ['restock', 'demand', 'haggle', 'ripples', 'steps'];
const BREAK = process.env.G2_BREAK || null;
const RUN = process.env.GYM_RUN_DIR;

if (BREAK && !BREAKS.includes(BREAK)) {
  console.error(`g2_collect: G2_BREAK is "${BREAK}". It may be one of: ${BREAKS.join(', ')}. Nothing was written.`);
  process.exit(2);
}
if (!RUN) {
  console.error('g2_collect: GYM_RUN_DIR is not set. It names the folder the artifacts go in. Nothing was written.');
  process.exit(2);
}

/* The app reads its own data with fetch(), and node's fetch opens no file. */
const netFetch = globalThis.fetch;
globalThis.fetch = async (url, opts) => {
  const address = String(url?.url || url);
  if (!address.startsWith('file:')) return netFetch(url, opts);
  try {
    const text = await readFile(fileURLToPath(address), 'utf8');
    return { ok: true, status: 200, json: async () => JSON.parse(text), text: async () => text };
  } catch {
    return { ok: false, status: 404, json: async () => { throw new Error('not found'); }, text: async () => '' };
  }
};

/* A shelf's keys are drawn at random, so that they tell a player nothing. Here
   the draw is a count, so that two runs write the same rows. No rule reads it. */
let drawn = 0;
Object.defineProperty(globalThis.crypto, 'getRandomValues', { configurable: true,
  value: (into) => { for (let i = 0; i < into.length; i += 1) { drawn += 1; into[i] = Math.imul(drawn, 2654435761) >>> 0; } return into; } });

const started = new Date().toISOString();
const json = async (rel) => JSON.parse(await readFile(path.join(ROOT, rel), 'utf8'));
const copy = (x) => JSON.parse(JSON.stringify(x));
const num = (prefix, n) => `${prefix}${String(n + 1).padStart(3, '0')}`;

/** No artifact is written with a hole in it: the run ends here, before anything is on disk. */
const fail = (what) => {
  console.error(`g2_collect: ${what}. Nothing was written.`);
  process.exit(1);
};

const missing = [];
/** A module of the app, and the functions of it that are asked here. */
async function load(rel, names) {
  let mod;
  try { mod = await import(APP + rel); } catch (err) { missing.push(`${rel}: ${err.message}`); return {}; }
  for (const n of names) if (typeof mod[n] !== 'function') missing.push(`${rel}: ${n}() is not exported`);
  return mod;
}
const market = await load('modes/shop/market.js', ['hereOf', 'nextCart', 'askingPrice', 'purchaseEvent', 'regardNow',
  'setRegard', 'setCustom', 'followFaction', 'haggleDoor', 'tryHaggle', 'haggleEvent']);
const stock = await load('modes/shop/stock.js', ['standing', 'wasPricedBefore', 'priceAgain', 'loadCatalog', 'makeShop', 'carry']);
const pricing = await load('modes/shop/pricing.js', ['offerFor']);
const ripples = await load('core/ripples.js', ['standAt', 'rippling', 'ripplesOf', 'answering']);
const campaigns = await load('core/campaign.js', ['standingEvent']);
const regards = await load('core/regard.js', ['standingWords']);
const eventsJs = await load('core/events.js', ['describe']);
const charts = await load('core/chartdata.js', ['buildMetric']);
const tiesJs = await load('core/ties.js', ['readWorld']);
if (missing.length) fail(`the app lacks what the contract asks:\n  ${missing.join('\n  ')}`);

const equipment = await json('app/data/compendium/equipment.json');
const magicItems = await json('app/data/compendium/magic-items.json');

const files = {};
/** The cases of each file, in the order of its rows, for the checks at the end. Never written. */
const built = {};

/** One row's questions to the app. */
function asking() {
  const errors = [];
  return {
    say: (words) => { if (!errors.includes(words)) errors.push(words); },
    /** The answer, or `or` when the app threw or gave nothing. */
    ask(what, fn, or = null) {
      const got = this.may(what, fn, undefined);
      if (got !== undefined && got !== null) return got;
      if (got === null || !errors.some((e) => e.startsWith(`${what} threw`))) this.say(`${what} gave nothing`);
      return or;
    },
    /** The same, where null is an answer. */
    may(what, fn, or = null) {
      try { return fn(); } catch (err) { this.say(`${what} threw: ${err?.message || err}`); }
      return or;
    },
    error: () => (errors.length ? { app_error: errors.join('; ') } : {}),
  };
}

const HERO = 'hero-a';
const OTHER = 'hero-b';
const VALE = 'reg-vale';
const COAST = 'reg-coast';
const isWhole = (day) => Number.isInteger(day);

/** A campaign's bare record on one day, with the region the party is in, if it has one. */
const campaignOn = (day, region = VALE, priceMod = 1) => ({ id: 'g2', name: 'G2', day, factions: [],
  regions: region ? [{ id: region, name: region, priceMod }] : [], currentRegionId: region });

const inForm = (ev) => ({ type: ev.type ?? null, characterId: ev.characterId ?? null, payload: ev.payload ?? null });
/** As a line from before 3.9: without the fields 3.9 brought. */
function aged(ev) {
  const { good, regionId, way, ...payload } = ev.payload;
  return { ...ev, payload };
}

/**
 * One purchase as the counter writes it. A day that is no whole number is no day a campaign can have: with null no
 * day was counted, and any other is put in place of the record's.
 */
function bought(q, { shop, row, priceCp = row.priceCp, hero = HERO, day = null, region = VALE, old = false }) {
  const on = day === null ? null : campaignOn(isWhole(day) ? day : 1, region);
  const ev = q.ask('purchaseEvent()', () => inForm(market.purchaseEvent({ shop, row, name: row.name, priceCp, characterId: hero }, on)));
  if (!ev?.payload) return null;
  if (day !== null && !isWhole(day)) ev.payload = { ...ev.payload, day };
  return old ? aged(ev) : ev;
}

/** One try at haggling that was made before, as the counter writes it. */
function tried(q, shop, { hero = HERO, way, success, attitude, day }) {
  const nat = success ? 17 : 4;
  const result = { ok: true, why: null, way: way || 'persuasion', faces: [nat], nat, roll: nat, dc: 15, success, attitude };
  const ev = q.ask('haggleEvent()', () => inForm(market.haggleEvent(shop, hero, result, day === null ? null : campaignOn(day))));
  return ev?.payload && !way ? aged(ev) : ev;
}

const shopOf = (more) => ({ name: 'Wick\'s General store', vendor: 'Wick', type: 'general', size: 'town', campaignId: 'g2',
  standing: 0, factionId: null, stock: [], ...more });
const OFF = { on: false, from: 0 };       // good custom, switched off

/* ------------------------------------------------------------------ */
/* shelf_days.jsonl                                                    */
/* ------------------------------------------------------------------ */

const goods = (name, kind, rarity, priceCp) => ({ name, kind, rarity, priceCp });
const GOODS = {
  rope: goods('Rope', 'gear', null, 100), torch: goods('Torch', 'gear', null, 1),
  sword: goods('Longsword', 'weapon', null, 1500), shield: goods('Shield', 'armor', null, 1000),
  climbing: goods('Potion of Climbing', 'magic', 'Common', 5000), cloak: goods('Cloak of Protection', 'magic', 'Uncommon', 40000),
  ring: goods('Ring of Protection', 'magic', 'Rare', 400000), wings: goods('Wings of Flying', 'magic', ' very rare ', 4000000),
  unseen: goods('Cloak of Invisibility', 'magic', 'Legendary', 20000000), orb: goods('Orb of Dragonkind', 'magic', 'Artifact', 30000000),
  locket: goods('Grandmother\'s Locket', 'magic', null, 700),
};
const SIZES = ['hamlet', 'village', 'town', 'city'];
/** How many days a case waits for carts, by size. It decides which days are looked at, and no answer. */
const PACE = { hamlet: 10, village: 7, town: 4, city: 2 };

function shelfCases() {
  const out = [];
  const add = (size, rows, sales, looks, ...asks) => {
    const keyOf = Object.fromEntries(rows.map(([what], i) => [what, `${i}-${what}`]));
    out.push({ asks,
      shop: { id: `shop-g2-${size}-${out.length}`, size, campaignId: 'g2',
        stock: rows.map(([what, qty]) => ({ key: keyOf[what], ...GOODS[what], qty })) },
      sales: sales.flatMap(([what, day, times = 1, old = false]) => Array.from({ length: times }, () => ({ key: keyOf[what], day, old }))),
      looks });
  };
  SIZES.forEach((size, i) => {
    const e = PACE[size];
    add(size, [['rope', 5]], [['rope', 1, 5]], [1, e + 1, 2 * e + 1, 6 * e, 1], 'fills', 'falls back');
    add(size, [['rope', 4], ['sword', 1]], [['rope', 2, 3], ['sword', 5]], [5, 5 + e, 5 + 3 * e, 2], 'fills', 'two rows', 'falls back');
    add(size, [['torch', 2]], [['torch', 1, 5], ['torch', 3]], [3, 3 + e, 3 + 2 * e], 'fills', 'oversold');
    add(size, [['rope', 3], ['shield', 1]], [['rope', 12], ['rope', 2, 2]], [2, 10, 12, 12 + 2 * e], 'fills', 'later sale');
    add(size, [['rope', 3], ['cloak', 1]], [['rope', 2], ['rope', null], ['cloak', 3]], [null, 3, 3 + 4 * e, null], 'fills', 'no day');
    add(size, [['rope', 4], ['climbing', 1]], [['rope', 1, 6, true], ['climbing', 2, 1, true]], [2, 2 + e, 2 + 4 * e, null], 'fills', 'old');
    add(size, [['cloak', 1], ['rope', 2]], [['cloak', 1]], [1, 1 + e, 1 + 2 * e, 1 + 6 * e], 'chance', 'brought back');
    add(size, [['ring', 1]], [['ring', 2, 1, true]], [2, 2 + 3 * e, 2 + 8 * e, 2 + 24 * e, 2 + 8 * e], 'chance', 'brought back', 'old');
    add(size, [['wings', 1], ['torch', 5]], [['wings', 1], ['torch', 40, 4]], [1, 39, 40, 1 + 30 * e], 'chance');
    add(size, [[['unseen', 'orb', 'locket', 'unseen'][i], 2], ['climbing', 2]],
      [[['unseen', 'orb', 'locket', 'unseen'][i], 1, 1], ['climbing', 1, 2]], [1, 1 + 3 * e, 90, 1], 'never', 'fills', 'falls back');
    // A legendary thing is never brought back, so a sale that should be left out would show on every day.
    add(size, [['unseen', 1], ['rope', 3]], [['unseen', [null, 2.5, -5, '3'][i]], ['rope', 4, 2]], [1, 4, 4 + 3 * e], 'odd day', 'fills');
    add(size, [['sword', 1], ['ring', 1], ['wings', 1]], [['sword', 30], ['ring', 30], ['wings', 31]],
      [31, [5200, 300, 6000, 9000][i], 29], 'chance', 'fills', ...(i !== 1 ? ['far'] : []));
  });
  return out;
}

function shelfRows() {
  const cases = shelfCases();
  built['shelf_days.jsonl'] = cases;
  files['shelf_days.jsonl'] = cases.map((c, n) => {
    const q = asking();
    const shop = shopOf({ ...copy(c.shop) });
    const log = c.sales.map((s) => bought(q, { ...s, shop, row: shop.stock.find((r) => r.key === s.key) })).filter(Boolean);
    const before = JSON.stringify(shop);
    const looks = c.looks.map((day) => {
      const asked = BREAK === 'restock' ? c.looks[0] : day;
      return { day,
        left: q.ask('standing()', () => copy(stock.standing(shop, log, HERO, asked).left)),
        next: q.may('nextCart()', () => market.nextCart(shop, asked)) ?? null };
    });
    return { id: num('S', n), shop: c.shop, sales: c.sales, looks, record_same: JSON.stringify(shop) === before, log, ...q.error() };
  });
}

/* ------------------------------------------------------------------ */
/* price_again.jsonl                                                   */
/* ------------------------------------------------------------------ */

const inBooks = (id) => {
  for (const [list, kind] of [[equipment.weapons, 'weapon'], [equipment.armor, 'armor'], [equipment.gear, 'gear'], [magicItems, 'magic']]) {
    const hit = list.find((x) => x.id === id);
    if (hit) return { name: hit.bundle?.name || hit.name, kind };
  }
  return fail(`a case names "${id}", and no book has it`);
};
/** A row as an old shop has it. `said` is what the row says of itself, where that is not the book's own. */
const row = (key, priceCp, qty = 1, said = {}) => ({ key, ...(said.name ? {} : inBooks(key.slice(key.indexOf('-') + 1))),
  priceCp, costCp: priceCp, qty, reserve: false, ...said });

const TILL = {   // what stood on old shelves, by kind of shop, with prices from before they were put right
  general: [row('0-backpack', 213, 3), row('1-rope', 97, 2), row('2-torch', 1, 5), row('3-tent', 188), row('a4-spyglass', 100000, 1, { ...inBooks('spyglass'), reserve: true })],
  bundles: [row('0-arrow', 5, 4), row('1-bolt', 6, 2), row('2-needle', 2, 1), row('3-lamp', 53, 2), row('4-bullet-sling', 1, 1)],
  smith: [row('0-longsword', 1433), row('1-chain-mail', 7500), row('2-dagger', 211), row('3-plate-armor', 163200, 1, { ...inBooks('plate-armor'), reserve: true })],
  bows: [row('0-longbow', 5432), row('a1-dart', 5), row('2-shortsword', 1050), row('3-half-plate-armor', 80000)],
  alchemist: [row('0-acid', 2500, 4), row('1-alchemist-s-fire', 5777, 2), row('2-potion-of-healing', 5000, 5), row('3-oil', 11, 3)],
  arcane: [row('0-cloak-of-protection', 50000), row('1-potion-of-flying', 5000000), row('2-spell-scroll-level-3', 50000), row('3-ring-of-protection', 460000, 1, { ...inBooks('ring-of-protection'), reserve: true })],
  shots: [row('0-ammunition-1', 40000), row('1-spell-scroll-cantrip', 10000), row('2-bag-of-holding', 46000), row('3-potion-of-climbing', 10000, 2)],
  usedUp: [row('0-bead-of-force', 460000), row('1-dust-of-dryness', 46000), row('2-boots-of-elvenkind', 41000)],
  usedUpToo: [row('0-sovereign-glue', 20000000), row('1-feather-token-bird', 400000), row('a2-bead-of-nourishment', 11500)],
  joined: [row('0-elemental-gem', 46000), row('1-manual-of-golems', 4600000), row('2-candle-of-invocation', 4600000)],
  manyUses: [row('0-necklace-of-fireballs', 230000), row('1-bag-of-beans', 230000), row('2-deck-of-illusions', 23000)],
  dusts: [row('0-dust-of-disappearance', 46000), row('1-universal-solvent', 23000000), row('2-spell-scroll-level-9', 23000000)],
  phials: [row('0-potion-of-climbing', 11500, 2), row('1-potion-of-gaseous-form', 460000), row('2-spell-scroll-level-1', 5000)],
  curios: [row('0-ammunition-of-slaying', 4000000), row('1-figurine-of-wondrous-power', 40000, 1, { name: 'Figurine', kind: 'magic' }),
    row('2-bottled-sigh', 777, 1, { name: 'Bottled Sigh', kind: 'magic' })],
  renamed: [row('0-old-blade', 1700, 1, { name: ' longsword ', kind: 'weapon' }), row('1-mail', 7000, 1, { name: 'CHAIN MAIL', kind: 'armor' })],
  heirlooms: [row('0-grandmother-s-quilt', 450, 1, { name: 'Grandmother\'s Quilt', kind: 'gear' }), row('1-rope', 120, 2)],
  oddities: [row('0-jar-of-teeth', 90, 3, { name: 'Jar of Teeth', kind: 'gear', reserve: true }), row('1-bell', 88, 2), row('2-lock', 1111)],
  replaced: [row('0-feather-token', 46000, 1, { name: 'Feather Token', kind: 'magic' }),
    row('1-belt-of-giant-strength', 460000, 1, { name: 'Belt of Giant Strength', kind: 'magic' }), row('2-wand-of-magic-missiles', 40000)],
  replacedToo: [row('0-ammunition-1-2-or-3', 40000, 1, { name: 'Ammunition, +1, +2, or +3', kind: 'magic' }),
    row('1-armor-1-2-or-3', 400000, 1, { name: 'Armor, +1, +2, or +3', kind: 'magic' })],
};
const ALL3 = ['factionId', 'haggle', 'standing'];

function priceCases() {
  const c = (type, size, has, till, ...asks) => ({ asks, shop: { type, size, has, stock: copy(TILL[till]) } });
  return [
    c('general', 'town', [], 'general', 'offered'),
    c('general', 'hamlet', [], 'bundles', 'offered', 'bundle'),
    c('smith', 'city', [], 'smith', 'offered'),
    c('alchemist', 'village', [], 'alchemist', 'offered'),
    c('arcane', 'city', [], 'arcane', 'offered', 'half', 'scroll'),
    c('arcane', 'town', ['standing'], 'shots', 'offered', 'half', 'scroll'),
    c('arcane', 'city', ['haggle'], 'usedUp', 'offered', 'used up'),
    c('arcane', 'city', ['factionId'], 'usedUpToo', 'offered', 'used up'),
    c('arcane', 'city', [], 'joined', 'offered', 'used up'),
    c('arcane', 'city', ['standing'], 'manyUses', 'offered'),
    c('arcane', 'city', ['haggle', 'standing'], 'dusts', 'offered', 'used up', 'scroll', 'lacks factionId'),
    c('smith', 'village', ['factionId', 'standing'], 'renamed', 'offered', 'found', 'lacks haggle'),
    c('general', 'village', ['factionId', 'haggle'], 'heirlooms', 'offered', 'unknown', 'lacks standing'),
    c('general', 'town', ['haggle', 'standing'], 'oddities', 'offered', 'unknown', 'lacks factionId'),
    c('arcane', 'city', [], 'replaced', 'offered', 'found', 'used up'),
    c('arcane', 'city', ['factionId', 'standing'], 'replacedToo', 'offered', 'found', 'half', 'lacks haggle'),
    c('smith', 'town', ['factionId', 'haggle'], 'bows', 'offered', 'lacks standing'),
    c('smith', 'town', [], 'renamed', 'offered', 'found'),
    c('arcane', 'town', [], 'phials', 'offered', 'half', 'scroll'),
    c('arcane', 'city', ['standing'], 'curios', 'offered', 'half', 'found', 'unknown'),
    c('general', 'city', [], 'oddities', 'offered', 'unknown'),
    c('alchemist', 'city', ['standing'], 'heirlooms', 'offered', 'unknown'),
    c('alchemist', 'town', ['factionId', 'standing'], 'bundles', 'offered', 'bundle', 'lacks haggle'),
    c('general', 'town', ALL3, 'general', 'not offered'),
    c('smith', 'city', ALL3, 'smith', 'not offered'),
    c('arcane', 'city', ALL3, 'arcane', 'not offered'),
    c('alchemist', 'village', ALL3, 'alchemist', 'not offered'),
    c('general', 'town', ['priced'], 'general', 'not offered', 'priced'),
    c('smith', 'town', ['factionId', 'standing', 'priced'], 'bows', 'not offered', 'priced'),
    c('arcane', 'city', ['haggle', 'priced'], 'usedUp', 'not offered', 'priced', 'used up'),
  ];
}

const FIELDS = { factionId: null, haggle: { on: true, tries: 3, most: 20 }, standing: 0, priced: true };
function priceRows(catalog, lost) {
  const cases = priceCases();
  built['price_again.jsonl'] = cases;
  const seen = (list) => list.map((r) => ({ key: r.key, name: r.name, kind: r.kind, priceCp: r.priceCp, costCp: r.costCp, qty: r.qty,
    reserve: Boolean(r.reserve) }));
  files['price_again.jsonl'] = cases.map((c, n) => {
    const q = asking();
    lost.forEach((words) => q.say(words));
    const { type, size, has } = c.shop;
    const shop = { id: `shop-g2-old-${n}`, name: 'An old shop', vendor: 'Gorm', campaignId: 'g2', type, size,
      ...Object.fromEntries(has.map((f) => [f, copy(FIELDS[f])])),
      stock: c.shop.stock.map(({ reserve, ...r }) => (reserve ? { ...r, reserve } : { ...r })) };
    const offered = q.ask('wasPricedBefore()', () => stock.wasPricedBefore(shop));
    const none = { after: null, changed: null, unknown: null, offered_after: null, twice_same: null };
    const answer = !offered ? none : q.ask('priceAgain()', () => {
      const got = stock.priceAgain(copy(shop), catalog);
      const after = seen(got.shop.stock);
      const twice = seen(stock.priceAgain(copy(got.shop), catalog).shop.stock);
      return { after: BREAK === 'restock' ? seen(shop.stock) : after, changed: got.changed, unknown: got.unknown,
        offered_after: stock.wasPricedBefore(got.shop), twice_same: JSON.stringify(twice) === JSON.stringify(after) };
    }, none);
    return { id: num('P', n), shop: c.shop, offered, ...answer, ...q.error() };
  });
}

/* ------------------------------------------------------------------ */
/* demand.jsonl                                                        */
/* ------------------------------------------------------------------ */

const SWORD = { key: '0-longsword', name: 'Longsword', priceCp: 1500 };
const ROPE = { key: '1-rope', name: 'Rope', priceCp: 100 };
const PLATE = { key: '2-plate-armor', name: 'Plate Armor', priceCp: 150000 };
const HEAL = { key: '3-potion-of-healing', name: 'Potion of Healing', priceCp: 5000 };
const SHIELD = { key: '5-shield', name: 'Щит +1', priceCp: 50000 };       // a DM's own thing, in no letter from a to z
const BLADE = { name: 'Меч +1' };
const CANDLE = { key: '4-candle', name: 'Candle', priceCp: 1 };
const DAY = 20;

/** `n` of one thing bought `ago` days before, in the same region and shop unless the case says so. */
const buys = (what, n, ago, more = {}) => Array.from({ length: n }, () => ({ name: what.name, shop: 'shop-g2', region: VALE, day: DAY - ago, old: false, ...more }));

function demandCases() {
  const out = [];
  const add = (what, list, more = {}, ...asks) => {
    const { standing = 0, attitude = 0, region = VALE, regionMod = region ? 1 : null, campaign = { day: DAY, region, regionMod }, size = 'town' } = more;
    out.push({ asks, campaign, shop: { id: 'shop-g2', size, standing }, row: what, bought: list, attitude });
  };
  const dearer = ['dearer', 'price moves'];
  // Bought just now, more and more of it, to the most it can come to.
  add(SWORD, []);
  add(SWORD, buys(SWORD, 1, 0), {}, ...dearer);
  add(ROPE, buys(ROPE, 2, 0), {}, ...dearer);
  add(PLATE, buys(PLATE, 3, 0), {}, ...dearer);
  add(SWORD, buys(SWORD, 6, 0), { regionMod: 1.5 }, ...dearer);
  add(PLATE, buys(PLATE, 10, 0), {}, ...dearer);
  for (const [what, n] of [[SWORD, 11], [ROPE, 12], [PLATE, 14], [HEAL, 20]]) add(what, buys(what, n, 0), {}, ...dearer, 'the most');
  add(SWORD, [...buys(SWORD, 9, 1), ...buys(SWORD, 6, 6)], { regionMod: 0.7 }, ...dearer, 'the most');
  add(CANDLE, buys(CANDLE, 3, 0), {}, 'dearer');
  // The same purchases, days later.
  for (const ago of [1, 3, 5, 7, 8, 9]) add(PLATE, buys(PLATE, 5, ago), {}, ...(ago < 9 ? dearer : ['dearer']), 'some days');
  add(HEAL, [...buys(HEAL, 2, 9), ...buys(HEAL, 3, 2), ...buys(HEAL, 1, 0)], {}, ...dearer);
  for (const ago of [10, 11, 15, 19]) add(PLATE, buys(PLATE, 5, ago), {}, 'long ago');
  // What does not count, and what does.
  add(SWORD, buys(SWORD, 6, 0, { region: COAST }), {}, 'another region');
  add(SWORD, [...buys(SWORD, 4, 1, { region: COAST }), ...buys(SWORD, 3, 1)], {}, ...dearer, 'another region');
  add(HEAL, buys(HEAL, 5, 2, { region: COAST }), { regionMod: 2 }, 'another region');
  add(ROPE, buys(ROPE, 5, 2, { region: null }), {}, 'another region');
  add(PLATE, buys(PLATE, 7, 0, { region: COAST }), { standing: 6 }, 'another region');
  add(SWORD, buys(ROPE, 6, 0), {}, 'another thing');
  add(ROPE, [...buys(SWORD, 6, 0), ...buys(ROPE, 3, 0)], {}, ...dearer, 'another thing');
  add(HEAL, buys({ name: 'Potion of Climbing' }, 6, 1), {}, 'another thing');
  add(PLATE, buys({ name: 'Plate' }, 6, 1), { standing: 3 }, 'another thing');
  add(SWORD, buys({ name: 'Shortsword' }, 7, 0), { attitude: 5 }, 'another thing');
  for (const [what, standing] of [[SWORD, 0], [PLATE, 2], [HEAL, 6], [ROPE, -2], [SWORD, 4]]) {
    add(what, buys(what, 5, 1, { shop: 'shop-g2-other' }), { standing }, ...dearer, 'another shop');
  }
  for (const [what, standing] of [[SWORD, 0], [PLATE, 2], [HEAL, 7], [ROPE, -4], [SWORD, 3]]) add(what, buys(what, 5, 1, { old: true }), { standing }, 'old');
  add(SWORD, buys(SWORD, 5, -1), {}, 'later');
  add(PLATE, [...buys(PLATE, 5, -3), ...buys(PLATE, 2, 0)], {}, ...dearer, 'later');
  add(HEAL, buys(HEAL, 4, -9), { standing: 1 }, 'later');
  add(ROPE, buys(ROPE, 7, -100), {}, 'later');
  add(HEAL, buys(HEAL, 6, -2), { attitude: -10 }, 'later');
  add(SWORD, buys(SWORD, 4, 0, { day: 14.5 }), {}, 'no whole day');
  add(PLATE, buys(PLATE, 4, 0, { day: '18' }), {}, 'no whole day');
  add(ROPE, buys(ROPE, 6, 0, { day: 19.5 }), { standing: 2 }, 'no whole day');
  add(HEAL, [...buys(HEAL, 4, 0, { day: null, region: null }), ...buys(HEAL, 2, 1)], {}, ...dearer);
  add(PLATE, buys(PLATE, 3, 25), { attitude: 5 });
  // One thing, spelled another way.
  add(HEAL, buys({ name: 'POTION of  healing!' }, 4, 0), {}, ...dearer, 'spelled');
  add(PLATE, buys({ name: 'plate-armor' }, 4, 2), {}, ...dearer, 'spelled');
  add(SWORD, buys({ name: '  LONGSWORD ' }, 6, 1), {}, ...dearer, 'spelled');
  // Two things whose names hold no letter from a to z: only the one of that name makes it dearer.
  add(SHIELD, [...buys(SHIELD, 2, 0), ...buys(BLADE, 3, 1)], {}, ...dearer, 'another script', 'another thing');
  add(SHIELD, [...buys({ name: ' ЩИТ +1 ' }, 3, 2), ...buys(BLADE, 1, 0)], { attitude: 5 }, ...dearer, 'another script', 'another thing', 'spelled');
  // With the region's dial, the haggling and the regard.
  add(SWORD, [...buys(SWORD, 3, 0), ...buys(SWORD, 1, 3)], { regionMod: 1.2, attitude: 10, standing: 2 }, ...dearer);
  add(PLATE, buys(PLATE, 4, 0), { regionMod: 0.5, attitude: 20, standing: 10 }, ...dearer);
  add(PLATE, buys(PLATE, 4, 1), { regionMod: 2, attitude: -15, standing: 0 }, ...dearer);
  add(HEAL, buys(HEAL, 4, 2), { regionMod: 0.8, attitude: 12, standing: 5 }, ...dearer);
  add(ROPE, buys(ROPE, 9, 0), { regionMod: 1.35, attitude: 7, standing: 1 }, ...dearer);
  add(SWORD, buys(SWORD, 8, 4), { regionMod: 1.1, attitude: -5, standing: -1 }, ...dearer);
  add(PLATE, buys(PLATE, 2, 0), { regionMod: 0.75, attitude: 15, standing: 6, size: 'city' }, ...dearer);
  add(HEAL, [], { attitude: 20, standing: 4, size: 'hamlet' });
  add(SWORD, buys(SWORD, 7, 0), { standing: -5, regionMod: 1.6 }, ...dearer);
  // No region, and no campaign.
  add(SWORD, buys(SWORD, 5, 0, { region: null }), { region: null }, 'no region');
  add(PLATE, buys(PLATE, 5, 1), { region: null, standing: 3 }, 'no region');
  add(HEAL, buys(HEAL, 5, 2), { region: null, attitude: 10 }, 'no region');
  add(ROPE, buys(ROPE, 8, 0), { region: null, standing: -3 }, 'no region');
  add(SWORD, buys(SWORD, 5, 0, { day: null, region: null }), { campaign: null }, 'no campaign');
  add(PLATE, buys(PLATE, 3, 0, { day: null, region: null }), { campaign: null, attitude: 10, standing: 3 }, 'no campaign');
  add(HEAL, buys(HEAL, 9, 0, { day: null, region: null }), { campaign: null, standing: 7 }, 'no campaign');
  return out;
}

/** Where and when, as the shop's screens work it out from the campaign's record. */
const hereIn = (q, c) => q.ask('hereOf()', () => market.hereOf(c && campaignOn(c.day, c.region, c.regionMod ?? 1)), undefined);

/** What one hero's haggling came to at a shop, on the day before `day`. */
const haggledTo = (q, shop, attitude, day) => (attitude === 0 ? [] : [tried(q, shop, { way: 'persuasion', success: attitude > 0, attitude,
  day: day === null ? null : day - 1 })].filter(Boolean));

function demandRows() {
  const cases = demandCases();
  built['demand.jsonl'] = cases;
  files['demand.jsonl'] = cases.map((c, n) => {
    const q = asking();
    const shelf = { ...c.row, kind: 'gear', qty: 40 };
    const shop = shopOf({ ...c.shop, custom: OFF, stock: [shelf] });
    const log = [
      ...c.bought.map((b) => bought(q, { shop: b.shop === shop.id ? shop : shopOf({ id: b.shop }),
        row: b.name === c.row.name ? shelf : { key: '9-other', name: b.name, kind: 'gear', priceCp: 300, qty: 40 },
        day: b.day, region: b.region, old: b.old })),
      ...haggledTo(q, shop, c.attitude, c.campaign ? c.campaign.day : null),
    ].filter(Boolean);
    const answer = q.ask('askingPrice()', () => {
      const a = market.askingPrice(shop, shelf, BREAK === 'demand' ? [] : log, hereIn(q, c.campaign), HERO);
      return { priceCp: a.priceCp, demand: a.demand, attitude: a.attitude, standing: a.standing };
    }, { priceCp: null, demand: null, attitude: null, standing: null });
    return { id: num('D', n), campaign: c.campaign, shop: c.shop, row: c.row, bought: c.bought, attitude: c.attitude, answer, log, ...q.error() };
  });
}

/* ------------------------------------------------------------------ */
/* round_trip.jsonl                                                    */
/* ------------------------------------------------------------------ */

function tripCases() {
  const out = [];
  const add = (what, n, bought_, sold, { standing = 0, attitude = 0, size = 'town' } = {}, ...asks) => out.push({ asks,
    shop: { id: 'shop-g2', size, standing, stock: [{ ...what, kind: 'gear', qty: 12 }] }, attitude, row: what,
    buy_at: { day: bought_[0], region: VALE, regionMod: bought_[1] },
    n, sell_at: { day: sold[0], region: sold[2] || VALE, regionMod: sold[1] } });
  const best = { standing: 10, attitude: 20 };
  // Bought where it is cheap by the dearest of friends, sold where it is dear.
  add(SWORD, 5, [3, 0.5], [3, 2, COAST], best);
  add(PLATE, 12, [3, 0.5], [9, 2, COAST], best);
  add(HEAL, 1, [3, 0.5], [4, 2, COAST], { standing: 6, attitude: 20 });
  add(CANDLE, 8, [3, 0.5], [3, 2, COAST], best);
  add(ROPE, 6, [5, 0.5], [5, 2, COAST], { standing: 3, attitude: 10 });
  add(PLATE, 2, [5, 1], [5, 2], best);
  add(SWORD, 7, [5, 1], [6, 2, COAST], {});
  add(HEAL, 3, [5, 2], [5, 2], { attitude: -15 });
  add(ROPE, 12, [5, 1.5], [40, 2, COAST], { standing: -3 });
  add(PLATE, 1, [8, 1], [8, 1], { standing: 8, attitude: 20 });
  add(HEAL, 9, [8, 0.8], [20, 1.4, COAST], { standing: 7, attitude: 20 });
  // Things of a few coppers, where rounding is most of the price.
  add(CANDLE, 1, [1, 1], [1, 1]);
  add(CANDLE, 12, [1, 2], [2, 2]);
  add(CANDLE, 6, [4, 1.5], [4, 2, COAST], { standing: 6, attitude: 20 });
  add({ key: '5-dart', name: 'Dart', priceCp: 5 }, 4, [1, 1], [1, 2, COAST]);
  add({ key: '6-flask', name: 'Flask', priceCp: 2 }, 3, [1, 0.5], [1, 1.5, COAST], { attitude: 15 });
  add({ key: '7-pole', name: 'Pole', priceCp: 9 }, 11, [1, 1], [12, 1], { standing: 2 });
  add({ key: '8-jug', name: 'Jug', priceCp: 3 }, 5, [1, 1.3], [1, 0.5, COAST], { standing: -5 });
  // And the rest between.
  add(SWORD, 1, [10, 1], [10, 1]);
  add(SWORD, 12, [10, 1], [10, 1]);
  add(PLATE, 4, [10, 1.25], [30, 0.75, COAST], { attitude: 7 });
  add(HEAL, 6, [10, 0.9], [11, 1.1, COAST], { attitude: -10, standing: 1, size: 'city' });
  add(ROPE, 3, [10, 1], [10, 1.9], { attitude: 3, size: 'hamlet' });
  add({ key: '9-spyglass', name: 'Spyglass', priceCp: 100000 }, 5, [2, 1.7], [2, 1.7], { standing: 4 });
  add({ key: '10-tent', name: 'Tent', priceCp: 215 }, 10, [2, 1], [2, 1.2, COAST], { attitude: 12, size: 'village' });
  add({ key: '11-shield', name: 'Shield', priceCp: 1050 }, 2, [2, 1], [3, 1], { standing: -2 });
  add({ key: '12-bell', name: 'Bell', priceCp: 95 }, 8, [2, 1], [2, 2], { standing: 5, attitude: 20 });
  return out;
}

function tripRows() {
  const cases = tripCases();
  built['round_trip.jsonl'] = cases;
  files['round_trip.jsonl'] = cases.map((c, n) => {
    const q = asking();
    const shop = shopOf({ ...c.shop, custom: OFF });
    const [shelf] = shop.stock;
    const log = haggledTo(q, shop, c.attitude, c.buy_at.day);
    const at = hereIn(q, c.buy_at);
    const pack = [];
    const paid = [];
    for (let i = 0; i < c.n; i += 1) {
      const price = q.ask('askingPrice()', () => market.askingPrice(shop, shelf, BREAK === 'demand' ? [] : log, at, HERO).priceCp);
      paid.push(price);
      pack.push(price === null ? null : q.ask('carry()', () => stock.carry(shelf, price)));
      const ev = price === null ? null : bought(q, { shop, row: shelf, priceCp: price, day: c.buy_at.day });
      if (ev) log.push(ev);
    }
    const there = hereIn(q, c.sell_at);
    return { id: num('T', n), shop: c.shop, attitude: c.attitude, row: c.row, buy_at: c.buy_at, n: c.n, sell_at: c.sell_at, paid,
      cost: pack.map((item, i) => (BREAK === 'demand' && paid[i] !== null ? paid[i] * 2 : item?.costCp ?? null)),
      offers: pack.map((item) => (item ? q.ask('offerFor()', () => pricing.offerFor(item, there.regionMod)) : null)),
      log, ...q.error() };
  });
}

/* ------------------------------------------------------------------ */
/* regard.jsonl                                                        */
/* ------------------------------------------------------------------ */

/** The sums the purchases are built round, in copper, from the contract. Nothing is worked out from them. */
const MUCH = { hamlet: 2500, village: 10000, town: 50000, city: 200000 };

function regardCases() {
  const out = [];
  const buy = (paid, more = {}) => ({ do: 'buy', paid, old: false, hero: HERO, ...more });
  const look = { do: 'look' };
  const set = (value) => ({ do: 'set', value });
  const custom = (on) => ({ do: 'custom', on });
  const follow = (standing) => ({ do: 'follow', faction: standing === null ? null : { standing } });
  const add = (size, standing, steps, { made = '3.9', reserve = false } = {}, ...asks) => out.push({ asks,
    shop: { id: `shop-g2-${size}`, size, made, standing,
      stock: ['rope', 'sword', 'cloak'].map((what, i) => ({ key: `${i}-${what}`, reserve: reserve && i > 0 })) }, steps });

  // Raised, from each of the three steps, in each size.
  for (const size of SIZES) {
    const m = MUCH[size];
    add(size, -3, [look, buy(m - 100), buy(100)], { made: size === 'town' ? '3.8' : '3.9' }, 'raise', 'from Unfriendly', 'exactly');
    add(size, 0, [buy(m), look, buy(2 * m)], { reserve: true, made: size === 'hamlet' ? '3.8' : '3.9' }, 'raise', 'from Neutral', 'three times', 'kept');
    add(size, 4, [buy(Math.ceil(m / 2)), buy(m, { hero: OTHER })], { reserve: true, made: size === 'city' ? '3.8' : '3.9' }, 'raise', 'from Friendly');
    add(size, 1, [buy(m - 1), look], { reserve: true }, 'one short');
  }
  // Two heroes who only together come to it.
  for (const [size, standing] of [['hamlet', 0], ['village', -5], ['town', 1], ['city', 2], ['town', -2]]) {
    const m = MUCH[size];
    add(size, standing, [buy(m * 0.6), buy(m * 0.6, { hero: OTHER }), { do: 'elsewhere', paid: m }], { reserve: true }, 'raise', 'two heroes',
      ...(standing === 0 || standing === 1 ? ['kept'] : []));
  }
  // The DM's word is the last: it stands as typed, and custom counts anew.
  add('town', 0, [buy(50000), set(0), buy(49999), buy(1)], { reserve: true, made: '3.8' }, 'raise', 'set after');
  add('hamlet', -2, [buy(2500), set(3), look], { reserve: true }, 'raise', 'set after');
  add('village', 0, [buy(12000), set(-4), buy(10000)], {}, 'raise', 'set after');
  add('city', 5, [buy(200000), set(9), buy(200000)], { reserve: true }, 'raise', 'set after');
  add('town', 0, [buy(60000), set(2), look, set(-9), buy(50000)], { reserve: true }, 'raise', 'set after');
  // The tick taken off, and put back.
  add('hamlet', 0, [custom(false), buy(7500)], { reserve: true, made: '3.8' }, 'switched off');
  add('village', -1, [buy(10000), custom(false), buy(10000)], {}, 'raise', 'switched off');
  add('town', 2, [custom(false), buy(50000), custom(true), look, buy(50000)], {}, 'raise', 'switched off', 'on again');
  add('city', 0, [buy(200000), custom(false), look, custom(true), buy(199999)], { reserve: true, made: '3.8' }, 'raise', 'switched off', 'on again');
  add('hamlet', 3, [custom(false), buy(5000), custom(true), buy(2499), buy(1)], { reserve: true }, 'raise', 'switched off', 'on again');
  // A shop that follows a faction is not raised by custom.
  add('hamlet', 0, [follow(1), buy(5000)], { reserve: true }, 'follows');
  add('town', -3, [buy(50000), follow(-2), look], { made: '3.8' }, 'raise', 'follows');
  add('village', 0, [follow(3), buy(10000), follow(null), look, buy(10000)], { reserve: true }, 'raise', 'follows', 'let go');
  add('city', 1, [buy(200000), follow(-1), follow(null), buy(200000)], { reserve: true }, 'raise', 'follows', 'let go', 'kept');
  add('hamlet', 5, [buy(7500), follow(4), look, follow(null)], { reserve: true }, 'raise', 'follows', 'let go');
  // No step to go to, or nobody served.
  add('hamlet', -6, [buy(7500)], {}, 'Hostile');
  add('town', -10, [buy(50000), buy(50000)], { reserve: true }, 'Hostile');
  add('city', -8, [buy(200000), look], { made: '3.8' }, 'Hostile');
  add('hamlet', 6, [buy(2500)], { reserve: true }, 'Revered');
  add('town', 10, [buy(150000)], {}, 'Revered');
  // Bought before 3.9: the coin was not counted then.
  for (const [size, standing] of [['hamlet', 0], ['village', -3], ['town', 4], ['city', 1], ['hamlet', 2]]) {
    add(size, standing, [buy(MUCH[size], { old: true }), buy(MUCH[size], { old: true, hero: OTHER }), buy(40)], { reserve: true }, 'old');
  }
  return out;
}

const NO_STEP = { set: null, now: null, step: null, raised: null };
/** What `regardNow()` answers of one shop, as a row writes it. A step is an entry of the app's table, or its word. */
const regardOf = (r) => ({ set: r.set, now: r.now, step: r.step?.label ?? r.step, raised: r.raised });

function regardRows(catalog, lost) {
  const cases = regardCases();
  built['regard.jsonl'] = cases;
  const rows = cases.map((c, n) => {
    const q = asking();
    lost.forEach((words) => q.say(words));
    const { made, stock: shelf, ...said } = c.shop;
    const makes = () => stock.makeShop(catalog, 'general', said.size, { campaignId: 'g2', random: () => 0.5 });
    let shop = { ...q.ask('makeShop()', makes, shopOf({})), ...said,
      stock: shelf.map(({ key, reserve }) => ({ key, ...GOODS[key.slice(2)], qty: 3, ...(reserve ? { reserve } : {}) })) };
    if (made === '3.8') delete shop.custom;
    const log = [];
    const story = () => (BREAK === 'demand' ? [] : log);
    // The coin counted so far, as the desk reads it before the DM's word is kept.
    const spent = () => market.regardNow(shop, story()).spent;
    const steps = c.steps.map((s) => {
      if (s.do === 'buy' || s.do === 'elsewhere') {
        const ev = bought(q, { shop: s.do === 'buy' ? shop : shopOf({ id: 'shop-g2-elsewhere' }), row: shop.stock[0], priceCp: s.paid,
          hero: s.hero || HERO, day: 5, old: s.old });
        if (ev) log.push(ev);
      }
      if (s.do === 'set') shop = q.ask('setRegard()', () => market.setRegard(shop, s.value, spent()), shop);
      if (s.do === 'custom') shop = q.ask('setCustom()', () => market.setCustom(shop, s.on, spent()), shop);
      if (s.do === 'follow') {
        const faction = s.faction && { id: 'fac-g2', name: 'The Salt Guild', ...s.faction };
        shop = q.ask('followFaction()', () => market.followFaction(shop, faction, spent()), shop);
      }
      return { ...s, ...q.ask('regardNow()', () => regardOf(market.regardNow(shop, story())), NO_STEP) };
    });
    return { q, shop, log, story: story(), line: { id: num('R', n), shop: c.shop, steps } };
  });
  const sent = asServed({ shops: rows.map((r) => ({ record: r.shop, log: r.story })) }).shops;
  files['regard.jsonl'] = rows.map(({ q, shop, log, story, line }, i) => {
    const got = sent[i].sent;
    if (!got) q.say(sent[i].error || 'redact_shop() gave nothing');
    const seen = got ? q.ask('regardNow() of the shop as sent', () => regardOf(market.regardNow(got, story)), NO_STEP) : NO_STEP;
    return { ...line,
      player: { standing: seen.now, step: seen.step, keys: got ? (got.stock || []).map((r) => r.key) : null, custom: got?.custom ?? null,
        regard: got?.regard ?? null, fields: got ? Object.keys(got) : null },
      record_fields: Object.keys(shop), log, ...q.error() };
  });
}

/* ------------------------------------------------------------------ */
/* haggle.jsonl                                                        */
/* ------------------------------------------------------------------ */

const WAYS = ['persuasion', 'intimidation', 'deception'];
const TODAY = 8;

function haggleCases() {
  const out = [];
  const add = (standing, haggle, past, ask, { day = TODAY } = {}, ...asks) => out.push({ asks,
    shop: { id: 'shop-g2', standing, haggle }, day,
    past: past.map(([way, success, attitude, ago = 0, hero = HERO]) => ({ hero, way, success, attitude, day: day === null ? null : day - ago })),
    ask: { hero: HERO, way: ask[0], mod: ask[1], faces: ask[2] } });
  const usual = null;

  // Tries that are heard, by each way: `won` and `lost` are what the faces were chosen for.
  for (const way of WAYS) {
    const yes = ['heard', way, `${way} won`];
    const no = ['heard', way, `${way} lost`];
    const [next] = WAYS.filter((w) => w !== way);
    add(0, usual, [], [way, 0, [15, 2]], {}, ...yes);
    add(1, usual, [[next, true, 6]], [way, 5, [12, 20]], {}, ...yes);
    add(-1, usual, [[way, true, 14, 1]], [way, -2, [20, 1]], {}, ...yes);
    add(3, usual, [], [way, 2, [4, 16]], {}, ...yes, 'advantage', 'second die');
    add(7, usual, [[way, false, -5, 1]], [way, 1, [18, 3]], {}, ...yes, 'advantage', 'failed yesterday');
    add(0, { on: true, tries: 3, most: 20, dc: 10 }, [], [way, 3, [9, 19]], {}, ...yes, 'dc set', 'dc matters');
    add(0, usual, [], [way, 2, [3, 19]], {}, ...no);
    add(0, usual, [[way, false, -5, 1]], [way, 0, [14, 20]], {}, ...no, 'failed yesterday');
    add(1, { dc: 20 }, [], [way, 3, [15, 20]], {}, ...no, 'dc set', 'dc matters');
    add(0, usual, [[next, true, -12, 2]], [way, 10, [1, 20]], {}, ...no, 'low');
    add(0, usual, [], [way, 4, [6, 18]], { day: null }, ...no, 'no day');
    add(5, usual, [[next, true, 9]], [way, 0, [7, 14]], {}, ...no, 'advantage');
    // Another hero's failures shut nothing for this one.
    add(0, usual, [[way, false, -5, 0, OTHER], ['deception', false, -10, 0, OTHER]], [way, 6, [11, 2]], {}, ...yes, 'another hero');
  }
  add(0, { dc: 5 }, [], ['persuasion', 0, [5, 1]], {}, 'heard', 'dc set');
  add(0, { dc: 30 }, [], ['deception', 9, [20, 1]], {}, 'heard', 'dc set');
  add(2, { dc: 18, most: 30, tries: 5 }, [['persuasion', true, 22, 3]], ['intimidation', 4, [13, 14]], {}, 'heard', 'dc set', 'advantage');
  add(0, usual, [['deception', false, -10, 1]], ['deception', 2, [5, 20]], {}, 'heard', 'low', 'failed yesterday');

  // A line from before 3.9 says no way.
  add(0, usual, [[null, false, -5]], ['intimidation', 3, [13, 1]], {}, 'heard', 'null way');
  add(0, usual, [[null, false, -5]], ['persuasion', 3, [13, 1]], {}, 'failed', 'null way');
  add(0, usual, [[null, true, 7], [null, false, 2]], ['persuasion', 3, [18, 1]], {}, 'failed', 'null way');
  add(0, usual, [[null, false, -5, 1], [null, true, 3]], ['persuasion', 3, [18, 1]], {}, 'heard', 'null way');

  // Refused.
  add(0, { on: false }, [], ['persuasion', 5, [18, 2]], {}, 'off');
  add(4, { on: false, tries: 5, most: 30, dc: 10 }, [['persuasion', true, 9, 1]], ['deception', 5, [18, 2]], {}, 'off');
  add(7, { on: false, dc: 5 }, [], ['intimidation', 0, [20, 20]], {}, 'off');
  add(-3, usual, [], ['persuasion', 9, [18, 2]], {}, 'regard');
  add(-8, usual, [], ['intimidation', 9, [18, 2]], {}, 'regard');
  add(-2, { dc: 5 }, [], ['deception', 9, [20, 2]], {}, 'regard');
  add(0, usual, [['persuasion', true, 20, 1]], ['persuasion', 9, [18, 2]], {}, 'floor');
  add(3, { most: 10 }, [['deception', true, 19]], ['intimidation', 9, [18, 2]], {}, 'floor');
  add(0, { most: 0 }, [], ['persuasion', 9, [18, 2]], {}, 'floor');
  add(0, usual, [['deception', false, -5]], ['persuasion', 5, [18, 2]], {}, 'caught');
  add(6, { tries: 9 }, [['persuasion', true, 8], ['deception', false, 3]], ['intimidation', 5, [18, 2]], {}, 'caught');
  add(0, usual, [['deception', false, -5]], ['deception', 5, [18, 2]], { day: null }, 'caught', 'no day');
  add(0, { tries: 5 }, [['persuasion', false, -5], ['intimidation', false, -15], ['deception', false, -15]], ['persuasion', 5, [18, 2]], {}, 'caught', 'all three');
  add(2, { tries: 10, dc: 12 }, [['deception', false, -5, 1], ['intimidation', false, -10], ['persuasion', false, -15], ['deception', false, -15]],
    ['deception', 5, [18, 2]], {}, 'caught', 'all three');
  add(-1, { tries: 8 }, [['intimidation', false, -10], ['deception', false, -15], ['persuasion', false, -15]], ['intimidation', 5, [18, 2]], {}, 'caught', 'all three');
  add(0, usual, [['persuasion', true, 6], ['persuasion', true, 12], ['intimidation', true, 18]], ['persuasion', 5, [18, 2]], {}, 'tries');
  add(3, { tries: 1 }, [['intimidation', true, 6]], ['persuasion', 5, [18, 2]], {}, 'tries');
  add(0, { tries: 2 }, [['persuasion', true, 6], ['intimidation', false, -4]], ['deception', 5, [18, 2]], { day: null }, 'tries', 'no day');
  add(0, usual, [['persuasion', false, -5]], ['persuasion', 5, [18, 2]], {}, 'failed');
  add(4, usual, [['intimidation', false, -10]], ['intimidation', 5, [18, 2]], {}, 'failed');
  add(0, usual, [['intimidation', false, -10]], ['intimidation', 5, [18, 2]], { day: null }, 'failed', 'no day');
  add(0, usual, [], ['bribery', 5, [18, 2]], {}, 'way');
  add(3, usual, [['persuasion', true, 6]], ['', 5, [18, 2]], {}, 'way');
  add(-9, usual, [], ['Persuasion?', 5, [18, 2]], {}, 'way');

  // The DM's limits, out of bounds in the record.
  add(0, { tries: 99, most: 90, dc: 2 }, [['persuasion', true, 28, 1]], ['persuasion', 1, [6, 1]], {}, 'heard', 'out of bounds');
  add(0, { tries: 0, most: 45.4, dc: 77 }, [], ['intimidation', 12, [19, 1]], {}, 'heard', 'out of bounds');
  add(1, { tries: 2.6, most: 12.5, dc: 3.5 }, [['deception', true, 6], ['deception', true, 11]], ['deception', 1, [17, 1]], {}, 'heard', 'out of bounds');
  add(0, { tries: 4, most: -4, dc: 10 }, [], ['persuasion', 1, [17, 1]], {}, 'floor', 'out of bounds');
  return out;
}

const NO_DOOR = { open: null, why: null, attitude: null, tried: null, triesLeft: null, dc: null, advantage: null, shut: null };
function doorOf(d) {
  return { open: d.open, why: d.why ?? null, attitude: d.attitude, tried: d.tried, triesLeft: d.triesLeft, dc: d.dc, advantage: d.advantage,
    shut: WAYS.filter((w) => d.ways[w].why === 'failed') };
}

function haggleRows() {
  const cases = haggleCases();
  built['haggle.jsonl'] = cases;
  files['haggle.jsonl'] = cases.map((c, n) => {
    const q = asking();
    const { haggle, ...said } = c.shop;
    const shop = shopOf({ ...said, custom: OFF, ...(haggle ? { haggle: copy(haggle) } : {}) });
    const log = c.past.map((p) => tried(q, shop, p)).filter(Boolean);
    const { hero, way, mod, faces } = c.ask;
    const door = q.ask('haggleDoor()', () => doorOf(market.haggleDoor(shop, log, hero, c.day)), NO_DOOR);
    // The dice are the case's two faces, in order.
    const shown = [...faces];
    const rng = { die: () => shown.shift() };
    const broken = BREAK === 'haggle';
    const got = q.ask('tryHaggle()', () => market.tryHaggle(shop, broken ? [] : log, hero, c.day, broken ? 'persuasion' : way, { mod, rng }));
    const event = got?.ok ? q.ask('haggleEvent()', () => inForm(market.haggleEvent(shop, hero, got, c.day === null ? null : campaignOn(c.day)))) : null;
    const { dc, advantage, ...after } = q.ask('haggleDoor() after the try',
      () => doorOf(market.haggleDoor(shop, event ? [...log, event] : log, hero, c.day)), NO_DOOR);
    return { id: num('H', n), shop: c.shop, day: c.day, past: c.past, ask: c.ask, door,
      result: { ok: got?.ok ?? null, why: got?.why ?? null, nat: got?.nat ?? null, roll: got?.roll ?? null, success: got?.success ?? null,
        attitude: got?.attitude ?? null },
      event, after, log, ...q.error() };
  });
}

/* ------------------------------------------------------------------ */
/* ripples.jsonl                                                       */
/* ------------------------------------------------------------------ */

const FACTIONS = { salt: 'The Salt Guild', watch: 'The Harbour Watch', veil: 'The Veil', crown: 'The Crown' };
const tie = (to, feeling, way = 'out', words = 'knows') => ({ to, words, way, feeling });
/** A faction of a case: its standing, its ties, and whether the players know of it. */
const fac = (id, standing, ties = [], isPublic = true) => ({ id, name: FACTIONS[id], standing, public: isPublic, ties });

function rippleCases() {
  const out = [];
  const add = (factions, steps, ...asks) => out.push({ asks, factions, day: 5 + (out.length % 7), steps });
  const stand = (faction, value) => ({ do: 'stand', faction, value });
  const both = (...sets) => ({ do: 'both', sets: sets.map(([faction, value]) => ({ faction, value })) });
  const answer = (from, to, by, yes = true) => ({ do: 'answer', from, to, by, yes });
  const cut = (faction, to) => ({ do: 'cut', faction, to });
  const remove = (faction) => ({ do: 'remove', faction });
  const S = 'suggested';

  // A friend follows, an enemy goes the other way.
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0)], [stand('salt', 4)], S);
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0)], [stand('salt', 4), answer('salt', 'watch', 2)], S, 'accepted');
  add([fac('salt', 1, [tie('watch', 1)]), fac('watch', -2)], [stand('salt', 9), answer('salt', 'watch', 2)], S, 'accepted');
  add([fac('salt', 0, [tie('watch', -2, 'both', 'hates')]), fac('watch', 3)], [stand('salt', 6), answer('salt', 'watch', -3)], S, 'accepted', 'down', 'enemy');
  add([fac('salt', 0, [tie('watch', -1, 'out', 'rival of')]), fac('watch', 0, [], false)], [stand('salt', 8), answer('salt', 'watch', -2)], S, 'accepted', 'down', 'enemy');
  add([fac('salt', 5, [tie('watch', -2)]), fac('watch', 0)], [stand('salt', 1), answer('salt', 'watch', 2, false)], S, 'left', 'enemy');
  add([fac('salt', 5, [tie('watch', 2)]), fac('watch', 5)], [stand('salt', -3), answer('salt', 'watch', -4, false)], S, 'left', 'down');
  add([fac('salt', 0, [tie('watch', 1)]), fac('watch', 0)], [stand('salt', -7), answer('salt', 'watch', -1, false)], S, 'left', 'down');
  add([fac('salt', -4, [tie('watch', -1)]), fac('watch', 2)], [stand('salt', 5), answer('salt', 'watch', -2, false)], S, 'left', 'down', 'enemy');
  // No tie, a tie with no feeling, and too little to matter.
  add([fac('salt', 0), fac('watch', 0)], [stand('salt', 8)]);
  add([fac('salt', 0, [tie('watch', 0, 'out', 'member of')]), fac('watch', 0)], [stand('salt', 8)]);
  add([fac('salt', 0, [tie('watch', 1)]), fac('watch', 0)], [stand('salt', -3), answer('salt', 'watch', -1)], 'stale');

  // The second is tied to a third: an accepted change goes no further.
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0, [tie('veil', 2)]), fac('veil', 0)],
    [stand('salt', 8), answer('salt', 'watch', 4)], S, 'accepted', 'third');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0, [tie('veil', -2)]), fac('veil', 0)],
    [stand('salt', 10), answer('salt', 'watch', 5)], S, 'accepted', 'third');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 1), fac('veil', 0, [tie('watch', 2, 'in')])],
    [stand('salt', -6), answer('salt', 'watch', -3)], S, 'accepted', 'third', 'down');
  add([fac('salt', 2, [tie('watch', -2)]), fac('watch', 0, [tie('veil', 1, 'both')]), fac('veil', 0)],
    [stand('salt', -8), answer('salt', 'watch', 5)], S, 'accepted', 'third', 'enemy');
  add([fac('salt', 0, [tie('watch', 2), tie('veil', 2)]), fac('watch', 0, [tie('veil', 2)]), fac('veil', 0)],
    [stand('salt', 4), answer('salt', 'watch', 2), answer('salt', 'veil', 2)], S, 'accepted', 'third');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0, [tie('crown', 2)], false), fac('veil', 3), fac('crown', -2)],
    [stand('salt', 9), answer('salt', 'watch', 4), stand('watch', 8)], S, 'accepted', 'third');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0, [tie('salt', 2)]), fac('veil', 0, [tie('watch', -2, 'both')])],
    [stand('salt', -8), answer('salt', 'watch', -4)], S, 'accepted', 'third', 'down', 'both records');

  // Small changes that come to something together.
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0)], [stand('salt', 1), stand('salt', 2), stand('salt', 3), stand('salt', 4)], S, 'adds up');
  add([fac('salt', 0, [tie('watch', 1)]), fac('watch', 0)], [stand('salt', 2), stand('salt', 3), stand('salt', 5), answer('salt', 'watch', 1)], S, 'adds up', 'accepted');
  add([fac('salt', 0, [tie('watch', -1)]), fac('watch', 0)], [stand('salt', 3), stand('salt', 6), answer('salt', 'watch', -1, false)], S, 'adds up', 'left', 'down', 'enemy');
  add([fac('salt', 0, [tie('watch', -2)]), fac('watch', 0)], [stand('salt', 1), stand('salt', 2)], S, 'adds up', 'down', 'enemy');
  add([fac('salt', 4, [tie('watch', 2)]), fac('watch', 1)], [stand('salt', 3), stand('salt', 2), stand('salt', 1)], S, 'adds up', 'down');
  // A change that is taken back, before the answer and after it.
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0)], [stand('salt', 6), stand('salt', 0)], S, 'taken back');
  add([fac('salt', 2, [tie('watch', -2)]), fac('watch', 2)], [stand('salt', 8), stand('salt', 2), answer('salt', 'watch', -3)], S, 'taken back', 'stale', 'down', 'enemy');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0)], [stand('salt', 6), answer('salt', 'watch', 3), stand('salt', 0)], S, 'taken back', 'accepted', 'down');
  add([fac('salt', 1, [tie('watch', 1)]), fac('watch', 0)], [stand('salt', -9), stand('salt', 1), stand('salt', 9)], S, 'taken back', 'down');
  add([fac('salt', -5, [tie('watch', -1)]), fac('watch', -3)], [stand('salt', 5), stand('salt', -5), stand('salt', 0)], S, 'taken back', 'down', 'enemy');
  // An answer to what is not there any more, or to nothing.
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0)], [stand('salt', 4), stand('salt', 8), answer('salt', 'watch', 2)], S, 'stale');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0)], [stand('salt', 4), answer('watch', 'salt', 2), answer('salt', 'watch', 2, false),
    answer('salt', 'watch', 2)], S, 'stale', 'left');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0)], [stand('salt', 6), answer('salt', 'watch', 1, false)], S, 'left');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0)], [stand('salt', 4), answer('salt', 'nobody', 2)], S, 'stale');
  // The end of the scale.
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 9)], [stand('salt', 10), answer('salt', 'watch', 1)], S, 'held', 'accepted');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 10)], [stand('salt', 10)], 'held');
  add([fac('salt', 0, [tie('watch', -2)]), fac('watch', -8)], [stand('salt', 10), answer('salt', 'watch', -2)], S, 'held', 'accepted', 'down', 'enemy');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', -10)], [stand('salt', -8), stand('watch', -9)], S, 'held', 'down');
  // Several set in one save.
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0), fac('veil', 0, [tie('watch', -2)])], [both(['salt', 4], ['veil', 6])], S, 'both', 'down', 'enemy');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0)], [both(['salt', 6], ['watch', -4])], S, 'both', 'down');
  add([fac('salt', 0, [tie('watch', 1)]), fac('watch', 0), fac('veil', 0)], [both(['salt', -4], ['nobody', 9], ['veil', 2])], S, 'both', 'not there', 'down');
  add([fac('salt', 1, [tie('watch', 2)]), fac('watch', 0)], [both(['salt', 9], ['salt', 5])], S, 'both', 'set twice');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0)], [stand('nobody', 9), stand('salt', 5)], S, 'not there');
  // A tie cut, a faction gone.
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0)], [stand('salt', 6), cut('salt', 'watch'), answer('salt', 'watch', 3)], S, 'gone', 'stale');
  add([fac('salt', 0, [tie('watch', 1)]), fac('watch', 0, [tie('salt', 1)])], [stand('salt', 8), cut('watch', 'salt'), answer('salt', 'watch', 2)], S, 'gone', 'both records', 'accepted');
  add([fac('salt', 0, [tie('watch', 2), tie('veil', -2)]), fac('watch', 0), fac('veil', 0)], [stand('salt', 6), remove('watch')], S, 'gone', 'down', 'enemy');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0)], [stand('salt', 6), remove('salt'), answer('salt', 'watch', 3)], S, 'gone', 'stale');
  // Ties on both records, or on the other's alone, and feelings past the end.
  add([fac('salt', 0, [tie('watch', 1)]), fac('watch', 0, [tie('salt', 1)])], [stand('salt', 4)], S, 'both records');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0, [tie('salt', -1)])], [stand('salt', 8)], S, 'both records');
  add([fac('salt', 0, [tie('watch', -2)]), fac('watch', 0, [tie('salt', -2)])], [stand('salt', 5)], S, 'both records', 'down', 'enemy');
  for (const [feeling, way, to] of [[2, 'out', 7], [1, 'in', 8], [-2, 'both', 5], [-1, 'in', -8]]) {
    add([fac('salt', 0), fac('watch', 0, [tie('salt', feeling, way)])], [stand('salt', to)], S, 'other record', ...(feeling * to < 0 ? ['down'] : []),
      ...(feeling < 0 ? ['enemy'] : []));
  }
  add([fac('salt', 0, [tie('watch', 5)]), fac('watch', 0)], [stand('salt', 4)], S, 'past two');
  add([fac('salt', 0, [tie('watch', -9)]), fac('watch', 0, [tie('salt', 1)])], [stand('salt', 4)], S, 'past two', 'both records', 'down', 'enemy');
  add([fac('salt', 0, [tie('watch', 2.6), tie('watch', 1)]), fac('watch', 0)], [stand('salt', -4), answer('salt', 'watch', -2)], S, 'past two', 'accepted', 'down');
  add([fac('salt', 0), fac('watch', 0, [tie('salt', -4, 'in', 'hates')])], [stand('salt', 7)], S, 'past two', 'other record', 'down', 'enemy');
  // A standing past the end is held first.
  add([fac('salt', 2, [tie('watch', 2)]), fac('watch', 0)], [stand('salt', 25), answer('salt', 'watch', 4)], S, 'past ten', 'accepted');
  add([fac('salt', -4, [tie('watch', 2)]), fac('watch', 0)], [both(['salt', -14.6], ['watch', 3.5])], S, 'past ten', 'both', 'down');
  add([fac('salt', 0, [tie('watch', 1)]), fac('watch', 0)], [stand('salt', -10.8), stand('salt', -3)], S, 'past ten', 'down');
  add([fac('salt', 0, [tie('watch', 2)]), fac('watch', 0), fac('veil', 5, [tie('salt', 1)])], [both(['salt', -7], ['veil', 9], ['salt', 8])], S, 'both', 'set twice');
  return out;
}

function rippleRows() {
  const cases = rippleCases();
  built['ripples.jsonl'] = cases;
  const broken = BREAK === 'ripples';
  const asked = [];
  const rows = cases.map((c, n) => {
    const q = asking();
    let campaign = { ...campaignOn(c.day), factions: c.factions.map((f) => ({ ...f,
      ties: f.ties.map(({ to, ...t }, i) => ({ id: `tie-${f.id}-${i}`, to: { kind: 'factions', id: to }, ...t, shown: false })) })) };
    // Every save of a campaign goes through rippling(), as changeCampaign() hands it on.
    const save = (change) => {
      campaign = q.ask('rippling()', () => { const now = copy(campaign); return ripples.rippling(change)(now) ?? now; }, campaign);
    };
    const lines = () => q.ask('ripplesOf()', () => ripples.ripplesOf(campaign), []);
    const steps = c.steps.map((s) => {
      let done = null;
      let event = null;
      if (s.do === 'stand') save((now) => ripples.standAt(s.faction, s.value)(now));
      if (s.do === 'both') save((now) => s.sets.reduce((at, x) => ripples.standAt(x.faction, x.value)(at) ?? at, now));
      if (s.do === 'cut') {
        save((now) => ({ ...now, factions: now.factions.map((f) => (f.id === s.faction ? { ...f, ties: f.ties.filter((t) => t.to.id !== s.to) } : f)) }));
      }
      if (s.do === 'remove') save((now) => ({ ...now, factions: now.factions.filter((f) => f.id !== s.faction) }));
      if (s.do === 'answer') {
        const line = lines().find((r) => r.from === s.from && r.to === s.to);
        done = false;
        if (!broken) {
          const got = q.ask('answering()', () => ripples.answering(line?.id ?? `${s.from}>${s.to}`, s.by, s.yes));
          if (got) save(got.change);
          const moved = got ? q.may('done()', () => got.done()) : null;
          done = Boolean(moved);
          if (s.yes && moved) {
            const faction = campaign.factions.find((f) => f.id === moved.factionId);
            event = q.ask('standingEvent()', () => inForm(campaigns.standingEvent(campaign, faction, moved.value)));
          }
        }
      }
      // The server is asked after each step: at the end there may be no suggestion left to send.
      asked.push({ n, campaign: { ...copy(campaign), factions: campaign.factions.map(({ ties, ...f }) => f) } });
      return { ...s, standings: Object.fromEntries(campaign.factions.map((f) => [f.id, f.standing])),
        suggested: broken ? [] : lines().map(({ from, to, moved, by, value }) => ({ from, to, moved, by, value })), done, event };
    });
    return { q, line: { id: num('K', n), factions: c.factions, day: c.day, steps } };
  });
  const sent = asServed({ campaigns: asked.map((a) => a.campaign) }).campaigns;
  files['ripples.jsonl'] = rows.map(({ q, line }, n) => {
    const got = sent.filter((_, i) => asked[i].n === n);
    got.filter((g) => !g.sent).forEach((g) => q.say(g.error || 'redact_campaign() gave nothing'));
    return { ...line, player_told: got.every((g) => g.sent) ? got.some((g) => 'ripples' in g.sent) : null, ...q.error() };
  });
}

/* ------------------------------------------------------------------ */
/* steps.jsonl                                                         */
/* ------------------------------------------------------------------ */

function stepRows() {
  const cases = [...Array.from({ length: 21 }, (_, i) => i - 10), 2.5, -5.5, 5.4, 14, -12, null, 'no idea', '3', '-7', true].map((value) => ({ value, asks: [] }));
  built['steps.jsonl'] = cases;
  files['steps.jsonl'] = cases.map(({ value }, n) => {
    const q = asking();
    const asked = BREAK === 'steps' && typeof value === 'number' ? 0 - value : value;
    const faction = { id: 'fac-g2', name: 'The Veil', public: true, colour: '#105810', standing: asked, ties: [] };
    const campaign = { ...campaignOn(3), factions: [faction] };
    const beside = (seat) => q.ask(`buildMetric() for the ${seat}`,
      () => charts.buildMetric('standings', [], { campaign, seat, form: 'diverging' }).rows[0].note);
    return { id: num('W', n), value,
      words: q.ask('standingWords()', () => regards.standingWords(asked)),
      story: q.ask('describe()', () => {
        const ev = campaigns.standingEvent(campaign, faction, asked);
        return eventsJs.describe(ev.type, ev.payload);
      }),
      chart_dm: beside('dm'), chart_player: beside('player'),
      tie: q.may('readWorld()', () => tiesJs.readWorld({ campaign }).ties.find((t) => t.from === 'standing')?.words ?? null),
      ...q.error() };
  });
}

/* ------------------------------------------------------------------ */
/* what a player is sent                                               */
/* ------------------------------------------------------------------ */

/** Asked of the server's own functions, all of a file at once. */
function asServed({ shops = [], campaigns: list = [] }) {
  const py = spawnSync('python3', ['-B', path.join(ROOT, 'tools', 'g2_collect.py')],
    { input: JSON.stringify({ shops, campaigns: list }), encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  if (py.status !== 0) fail(`tools/g2_collect.py: ${(py.stderr || py.error?.message || '').trim().slice(-300)}`);
  return JSON.parse(py.stdout);
}

/* ------------------------------------------------------------------ */
/* the run                                                             */
/* ------------------------------------------------------------------ */

/** What makes two lines of a file one unit, and the least of what its cases must ask: [how many, what]. */
const PROMISED = {
  'shelf_days.jsonl': { all: 40, unit: (c) => [c.shop, c.sales, c.looks],
    asks: { fills: 20, 'falls back': 6, 'no day': 4, 'later sale': 4, oversold: 4, 'odd day': 4, old: 8, chance: 12, 'brought back': 6,
      never: 4, 'two rows': 4, far: 2 } },
  'price_again.jsonl': { all: 20, unit: (c) => c.shop,
    asks: { offered: 14, 'not offered': 6, priced: 2, unknown: 4, found: 4, half: 4, scroll: 2, bundle: 2, 'used up': 3, 'lacks factionId': 1,
      'lacks haggle': 1, 'lacks standing': 1 } },
  'demand.jsonl': { all: 40, unit: (c) => [c.campaign, c.shop, c.row, c.bought, c.attitude],
    asks: { dearer: 24, 'price moves': 16, 'the most': 4, 'some days': 6, 'long ago': 4, 'another region': 4, 'another thing': 4, 'another shop': 4,
      old: 4, later: 4, 'no region': 3, 'no campaign': 2, 'no whole day': 2, spelled: 2,
      'another script': 1 } },
  'round_trip.jsonl': { all: 24, unit: (c) => [c.shop, c.attitude, c.row, c.buy_at, c.n, c.sell_at], asks: {} },
  'regard.jsonl': { all: 32, unit: (c) => [c.shop, c.steps],
    asks: { raise: 14, 'from Unfriendly': 1, 'from Neutral': 1, 'from Friendly': 1, 'one short': 3, exactly: 3, 'three times': 4, 'set after': 5,
      'switched off': 4, 'on again': 2, follows: 4, 'let go': 2, Hostile: 3, Revered: 2, old: 4, kept: 6, 'two heroes': 4 } },
  'haggle.jsonl': { all: 60, unit: (c) => [c.shop, c.day, c.past, c.ask],
    asks: { ...Object.fromEntries(WAYS.flatMap((w) => [[w, 12], [`${w} won`, 5], [`${w} lost`, 5]])),
      off: 2, regard: 2, floor: 2, caught: 2, tries: 2, failed: 2, way: 2, 'all three': 2, 'dc set': 8, 'dc matters': 4, advantage: 6, 'second die': 3,
      'failed yesterday': 4, 'another hero': 3, 'null way': 3, 'no day': 3, low: 3, 'out of bounds': 3 } },
  'ripples.jsonl': { all: 36, unit: (c) => [c.factions, c.steps],
    asks: { suggested: 20, down: 8, enemy: 6, accepted: 10, left: 6, third: 6, 'adds up': 4, 'taken back': 4, stale: 4, held: 4, both: 3, gone: 3,
      'both records': 4, 'other record': 4, 'past two': 3, 'past ten': 2, 'set twice': 1, 'not there': 1 } },
  'steps.jsonl': { all: 26, unit: (c) => c.value, asks: {} },
};

/**
 * The numbers the contract says a run holds, counted over the CASES. Not one of these reads an answer: an app that
 * fills no shelf, lets everybody haggle or ripples nothing still has every row written, for the grader to judge.
 */
function shortOf() {
  const out = [];
  const least = (file, n, what, test) => {
    const have = built[file].filter(test).length;
    if (have < n) out.push(`${file}: ${have} cases ${what}, and the contract says ${n}`);
  };
  for (const [file, { all, unit, asks }] of Object.entries(PROMISED)) {
    const cases = built[file];
    least(file, all, 'in all', () => true);
    if (new Set(cases.map((c) => JSON.stringify(unit(c)))).size !== cases.length) out.push(`${file}: two cases are one unit`);
    if (files[file].length !== cases.length) out.push(`${file}: ${cases.length} cases and ${files[file].length} rows`);
    for (const [what, n] of Object.entries(asks)) least(file, n, `built for "${what}"`, (c) => c.asks.includes(what));
  }
  // What a case shows by itself, with no word of its own needed.
  const S = 'shelf_days.jsonl';
  for (const size of SIZES) least(S, 8, `of the size ${size}`, (c) => c.shop.size === size);
  const dated = (c) => c.looks.filter((d) => d !== null);
  least(S, 8, 'that look at an earlier day again', (c) => dated(c).some((d, i, all) => i && d < all[i - 1]));
  least(S, 6, 'with a look when no day is counted', (c) => c.looks.includes(null));
  least(S, 6, 'with a sale of a day after a look', (c) => c.sales.some((s) => isWhole(s.day) && dated(c).some((d) => s.day > d)));
  least(S, 6, 'with more sales of a thing than there were', (c) => c.shop.stock.some((r) => c.sales.filter((s) => s.key === r.key && isWhole(s.day)).length > r.qty));
  const P = 'price_again.jsonl';
  for (const type of ['general', 'smith', 'alchemist', 'arcane']) least(P, 1, `of the type ${type}`, (c) => c.shop.type === type);
  const holds = (id) => (c) => c.asks.includes('offered') && c.shop.stock.some((r) => r.key.endsWith(`-${id}`));
  for (const id of ['elemental-gem', 'manual-of-golems', 'candle-of-invocation']) least(P, 1, `with ${id}`, holds(id));
  least(P, 1, 'with a thing of many uses', (c) => ['necklace-of-fireballs', 'bag-of-beans', 'deck-of-illusions'].some((id) => holds(id)(c)));
  least('demand.jsonl', 8, 'with some haggling behind them', (c) => c.attitude !== 0);
  const T = 'round_trip.jsonl';
  least(T, 8, 'sold where things are dearest', (c) => c.sell_at.regionMod === 2);
  least(T, 4, 'of those bought where they are cheapest', (c) => c.sell_at.regionMod === 2 && c.buy_at.regionMod === 0.5);
  least(T, 8, 'of five or more', (c) => c.n >= 5);
  least(T, 6, 'by the dearest of friends', (c) => c.attitude === 20 && c.shop.standing >= 6);
  least(T, 6, 'of a thing under ten copper', (c) => c.row.priceCp < 10);
  least('regard.jsonl', 6, 'of a shop from 3.8', (c) => c.shop.made === '3.8');
  for (const size of SIZES) least('regard.jsonl', 1, `raised in a ${size}`, (c) => c.asks.includes('raise') && c.shop.size === size);
  const W = 'steps.jsonl';
  for (let n = -10; n <= 10; n += 1) least(W, 1, `of ${n}`, (c) => c.value === n);
  least(W, 5, 'of other values', (c) => !isWhole(c.value) || Math.abs(c.value) > 10);
  least(W, 1, 'of text that reads as a number', (c) => typeof c.value === 'string' && Number(c.value));
  return out;
}

async function main() {
  // The books as the shops read them.
  const lost = [];
  let catalog = [];
  try { catalog = await stock.loadCatalog(); } catch (err) { lost.push(`loadCatalog() threw: ${err.message}`); }
  shelfRows();
  priceRows(catalog, lost);
  demandRows();
  tripRows();
  regardRows(catalog, lost);
  haggleRows();
  rippleRows();
  stepRows();

  const short = shortOf();
  if (short.length) fail(`the cases do not hold what the contract says:\n  ${short.join('\n  ')}`);
  await mkdir(RUN, { recursive: true });
  const rows = {};
  for (const name of Object.keys(PROMISED)) {
    rows[name] = files[name].length;
    await writeFile(path.join(RUN, name), `${files[name].map((l) => JSON.stringify(l)).join('\n')}\n`);
  }
  const version = (await readFile(path.join(ROOT, 'VERSION'), 'utf8')).trim();
  await writeFile(path.join(RUN, 'g2-manifest.json'), `${JSON.stringify({
    contract: 'G2', version, break: BREAK, rows, started, finished: new Date().toISOString(),
  }, null, 2)}\n`);
  const faults = Object.values(files).flat().filter((r) => r.app_error).length;
  console.log(`g2_collect: ${Object.entries(rows).map(([n, k]) => `${n} ${k}`).join(', ')}${BREAK ? ` (broken on purpose: ${BREAK})` : ''}`
    + `${faults ? `. ${faults} with an error of the app` : ''}`);
  return 0;
}

process.exit(await main());
