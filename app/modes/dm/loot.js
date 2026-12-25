/**
 * Treasure.
 *
 * Pure functions over the bundled tables and the magic items already in
 * the compendium - no network, no invention. Rolling is seeded so a hoard can
 * be reproduced: a DM who rolls something they like before the session can
 * write down the seed and get it back at the table.
 *
 * Everything returned says where it came from. Coin bands and gem values
 * follow the SRD; art objects and flavour are authored for this tool, and the
 * UI labels them differently. A generator that presents its own inventions as
 * official is the kind of thing that gets repeated at a table as fact.
 */

import { seededRng } from '../../core/rng.js';
import { roll } from '../../core/dice.js';
import { stampDay } from '../../core/campaign.js';
import { carry, magicPrice, mayTurnUp, packId } from '../shop/stock.js';

/**
 * A DM's own item is in no book, so its words and its rules travel with it:
 * out of the records, through a hoard, into a pack, as carry() has them.
 */
const ownWords = (m) => (m.custom ? { custom: true,
  ...(m.text ? { text: m.text } : {}),
  ...(m.effects?.length ? { effects: m.effects } : {}) } : {});

/** A magic item as it lies in a hoard. */
const inHoard = (m) => ({
  id: m.id, name: m.name, rarity: m.rarity, kind: m.kind, attunement: m.attunement,
  source: 'srd', costCp: magicPrice(m) || 0, ...ownWords(m),
});

/** Coin totals are written as dice expressions with a multiplier: "6d6*100". */
export function rollCoinExpr(expr, rng) {
  const [dice, mult] = String(expr).split('*');
  const n = roll(dice.trim(), { rng }).total;
  return Math.max(0, n * (mult ? Number(mult) : 1));
}

export function bandFor(tables, cr) {
  const bands = tables.treasure.bands;
  return bands.find((b) => cr >= b.minCr && cr <= b.maxCr) || bands[bands.length - 1];
}

/**
 * Roll a hoard.
 *
 * `cr` is the challenge rating of the encounter the hoard belongs to, not of
 * any single monster - a pack of CR 1/4 kobolds guarding a dragon's floor is
 * still the dragon's floor.
 */
export function rollHoard({ tables, magicItems, cr = 5, seed = 1, individual = false }) {
  const rng = seededRng(seed, `hoard:${cr}`);
  const band = bandFor(tables, cr);

  const coins = [];
  for (const [unit, expr] of Object.entries(band.coins)) {
    let amount = rollCoinExpr(expr, rng);
    // An individual creature carries roughly a twentieth of a hoard. Rounding
    // up keeps a lone goblin from being worth literally nothing.
    if (individual) amount = Math.max(1, Math.round(amount / 20));
    if (amount > 0) coins.push({ unit, amount });
  }

  const valuables = [];
  if (!individual) {
    // Gems and art are the bulk of a hoard's value in the SRD's own bands, so
    // a hoard that is only coins and a wand reads as oddly thin.
    //
    // Both a FLOOR and a ceiling. Filtering only by "no more than" let a
    // 317,000gp dragon hoard contain a 25gp set of bone dice - technically
    // legal, and instantly wrong to anyone reading it out. The floor rises
    // with the band so the small stuff drops away as the stakes climb.
    const ceiling = Math.max(100, cr * 700);
    const floor = cr >= 17 ? 750 : cr >= 11 ? 100 : cr >= 5 ? 25 : 0;
    const inBand = (list) => {
      const hit = list.filter((x) => x.gp >= floor && x.gp <= ceiling);
      // Never return empty just because a band is narrow - fall back to the
      // cheapest thing above the floor, or the single most valuable below it.
      return hit.length ? hit : list.filter((x) => x.gp <= ceiling).slice(-1);
    };

    const gemCount = Math.max(0, roll('1d4-1', { rng }).total);
    for (let i = 0; i < gemCount; i += 1) {
      const g = rng.pick(inBand(tables.treasure.gems.entries));
      if (g) valuables.push({ ...g, kind: 'gem', source: 'srd' });
    }

    // Art objects are individual pieces, so two of the same one in a single
    // hoard reads as a bug. Gems are not - a pouch of four garnets is fine -
    // so only art is drawn without replacement.
    const artCount = cr >= 5 ? Math.max(0, roll('1d3-1', { rng }).total) : 0;
    const artTaken = new Set();
    for (let i = 0; i < artCount; i += 1) {
      const pool = inBand(tables.treasure.art.entries)
        .filter((x) => !artTaken.has(x.name));
      if (!pool.length) break;
      const a = rng.pick(pool);
      artTaken.add(a.name);
      valuables.push({ ...a, kind: 'art', source: 'authored' });
    }
  }

  const items = [];
  if (!individual) {
    const want = Math.max(0, roll(band.magicItems.count, { rng }).total);
    const pool = magicItems.filter(
      (m) => mayTurnUp(m) && band.magicItems.rarities.includes(m.rarity),
    );
    // Draw without replacement: a hoard of three identical wands is a bug
    // report waiting to happen.
    const taken = new Set();
    for (let i = 0; i < want && taken.size < pool.length; i += 1) {
      let pick = rng.pick(pool);
      let guard = 0;
      while (pick && taken.has(pick.id) && guard < 40) { pick = rng.pick(pool); guard += 1; }
      if (pick && !taken.has(pick.id)) {
        taken.add(pick.id);
        items.push(inHoard(pick));
      }
    }
  }

  return {
    cr, seed, band: band.id, individual,
    coins, valuables, items,
    totalGp: totalGp(coins, valuables),
  };
}

const COIN = { platinum: 'pp', gold: 'gp', electrum: 'ep', silver: 'sp', copper: 'cp' };

/**
 * A reward written in words, as a hoard: the coins it names and the magic
 * items in the bestiary's books it names. `words` goes along whole, because
 * "the thanks of the harbour" is a reward no table has.
 */
export function hoardFromWords(words, magicItems = []) {
  const text = String(words || '');
  const sums = {};
  for (const [, n, unit] of text.matchAll(/(\d[\d,]*)\s*(pp|gp|ep|sp|cp|platinum|gold|electrum|silver|copper)\b/gi)) {
    const u = COIN[unit.toLowerCase()] || unit.toLowerCase();
    sums[u] = (sums[u] || 0) + Number(n.replace(/,/g, ''));
  }
  const coins = Object.entries(sums).filter(([, amount]) => amount > 0).map(([unit, amount]) => ({ unit, amount }));
  let left = ` ${text.toLowerCase()} `;
  const items = [];
  for (const m of [...magicItems].filter((x) => x?.name).sort((a, b) => b.name.length - a.name.length)) {
    const name = m.name.toLowerCase();
    const at = left.indexOf(name);
    if (at < 0 || /[a-z0-9]/.test(left[at - 1]) || /[a-z0-9]/.test(left[at + name.length])) continue;
    left = `${left.slice(0, at)}|${left.slice(at + name.length)}`;
    items.push(inHoard(m));
  }
  return { words: text, coins, valuables: [], items, totalGp: totalGp(coins) };
}

const RATE = { cp: 0.01, sp: 0.1, ep: 0.5, gp: 1, pp: 10 };

export function totalGp(coins, valuables = []) {
  const c = coins.reduce((n, x) => n + x.amount * (RATE[x.unit] || 0), 0);
  const v = valuables.reduce((n, x) => n + (x.gp || 0), 0);
  return Math.round((c + v) * 100) / 100;
}

/** Fold a hoard into a character's currency and inventory. */
export function applyToCharacter(character, hoard) {
  const currency = { ...(character.currency || {}) };
  for (const c of hoard.coins) currency[c.unit] = (currency[c.unit] || 0) + c.amount;

  const inventory = [...(character.inventory || [])];
  for (const item of hoard.items) inventory.push(packed.items(item));
  for (const v of hoard.valuables) inventory.push(packed.valuables(v));
  return { ...character, currency, inventory };
}

/** One thing of a hoard as it lies in a pack: a magic item, or a gem or a piece of art. */
const packed = {
  items: (item) => {
    const { custom, ...words } = ownWords(item);
    return {
      id: packId(), name: item.name, kind: 'magic', qty: 1, equipped: false,
      costCp: item.costCp ?? (magicPrice(item) || 0),
      magical: true, rarity: item.rarity, attunement: item.attunement, ...words,
    };
  },
  valuables: (v) => ({
    id: packId(), name: v.name,
    qty: 1, equipped: false, valueGp: v.gp, kind: v.kind,
  }),
};

/**
 * One thing out of a hoard, to one hero. `from` is 'items' or 'valuables' and
 * `index` its place in that list. The thing leaves the hoard and goes into the
 * pack as it would have with the whole hoard; the coins stay where they are.
 * A place that holds nothing changes nothing, and `given` is null.
 */
export function giveOne(hoard, from, index, character) {
  const list = packed[from] && Array.isArray(hoard?.[from]) ? hoard[from] : [];
  const thing = Number.isInteger(index) ? list[index] : undefined;
  if (!thing || !character) return { hoard, character, given: null };
  const left = { ...hoard, [from]: list.filter((_, i) => i !== index) };
  return {
    hoard: { ...left, totalGp: totalGp(left.coins || [], left.valuables || []) },
    character: { ...character, inventory: [...(character.inventory || []), packed[from](thing)] },
    given: { name: thing.name, kind: from === 'items' ? 'magic' : thing.kind },
  };
}

/** A magic item of a hoard as it would lie in a pack, with nobody given it yet; null for a place that has none. */
export const itemOf = (hoard, index) => giveOne(hoard, 'items', index, {}).character.inventory?.[0] || null;

/** One thing from the books, by its catalog entry, into a pack: a gift that was in no hoard. */
export function giveNamed(character, entry) {
  if (!entry?.name || !character) return character;
  return { ...character, inventory: [...(character.inventory || []), carry(entry)] };
}

/**
 * The Story's record of a gift, as it is logged: `names` is what one hero was
 * given in one go. Every give on the desk is written down through here.
 */
export function itemGivenEvent(characterId, names, campaign = null) {
  return { type: 'item_gained', characterId, payload: stampDay({ items: [...names], given: true }, campaign) };
}
