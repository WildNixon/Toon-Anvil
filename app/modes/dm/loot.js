/**
 * Treasure.
 *
 * Pure functions over the bundled tables and the magic items already in
 * the compendium - no network, no invention. Rolling is seeded so a hoard can
 * be reproduced: a DM who rolls something they like before the session can
 * write down the seed and get it back at the table.
 *
 * Everything returned says where it came from. Magic items are the SRD's;
 * coins, gems and art objects are authored for this tool, and the UI labels
 * them differently. A generator that presents its own inventions as
 * official is the kind of thing that gets repeated at a table as fact.
 */

import { seededRng } from '../../core/rng.js';
import { roll } from '../../core/dice.js';
import { ruled } from '../../core/items.js';
import { magicPrice, mayTurnUp, packId } from '../shop/stock.js';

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

/** "Ioun Stone (insight)" and its sisters are one family; "Weapon, +1" and "+2" are not. */
const familyOf = (item) => /^(.+?) \(/.exec(item.magic || item.name || '')?.[1]?.toLowerCase() || null;
/** Of what is drunk, read or shot, one more is welcome. */
const isSupply = (item) => /^(?:potion|scroll)\b/i.test(item.kind || '') || /^(?:potion|spell scroll|ammunition)\b/i.test(item.name || '');

/** What a party has, for rollHoard(): its heroes, and what lies in its chest. */
export function partyHas(heroes, chest = null) {
  const things = [...heroes, chest].flatMap((x) => (Array.isArray(x?.inventory) ? x.inventory : [])).filter((i) => i?.name);
  return { heroes, ids: new Set(things.flatMap((i) => [i.inBook, i.from].filter(Boolean))),
    names: new Set(things.flatMap((i) => [i.magic, i.name].filter(Boolean).map((n) => n.toLowerCase()))),
    families: new Set(things.map(familyOf).filter(Boolean)) };
}

const owns = (party, m) => !isSupply(m) && (party.ids.has(m.inBook || m.shadowed || m.id) || party.names.has(m.name.toLowerCase()) || party.families.has(familyOf(m)));

const CASTS = /^(?:bard|cleric|druid|paladin|ranger|sorcerer|warlock|wizard)$/;
/** "By a Cleric or Paladin", and nobody is one. Only where the words name nothing but classes. */
function nobodyCan({ heroes }, { attunement, attunementNote }) {
  const who = String(attunementNote || '').toLowerCase().replace(/^by /, '').replace(/\ban? /g, '');
  const names = who.split(/,\s*(?:or )?| or /).map((x) => x.trim()).filter(Boolean);
  const classes = heroes.flatMap((h) => (h.classes || []).map((c) => String(c.class).toLowerCase()));
  // An Eldritch Knight casts too, and so may a class that is not in the book.
  const may = heroes.some((h) => (h.classes || []).some((c) => c.subclass || c.subclassId || !/^(?:barbarian|fighter|monk|rogue)$/i.test(c.class)));
  if (names.includes('spellcaster') && may) return false;
  if (!attunement || !classes.length || !names.length || !names.every((n) => n === 'spellcaster' || CASTS.test(n) || /^(?:barbarian|fighter|monk|rogue)$/.test(n))) return false;
  return !names.some((n) => (n === 'spellcaster' ? classes.some((c) => CASTS.test(c)) : classes.includes(n)));
}

/**
 * Roll a hoard.
 *
 * `cr` is the challenge rating of the encounter the hoard belongs to, not of
 * any single monster - a pack of CR 1/4 kobolds guarding a dragon's floor is
 * still the dragon's floor.
 *
 * With `party` (partyHas) nothing they own comes again, and one of a family is
 * enough; `dry` says that too little was left, and `nobody` on an item that
 * none of them can attune to it.
 */
export function rollHoard({ tables, magicItems, cr = 5, seed = 1, individual = false, party = null }) {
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
    // A hoard that is only coins and a wand reads as oddly thin.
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
      if (g) valuables.push({ ...g, kind: 'gem', source: 'authored' });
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
  let dry = false;
  if (!individual) {
    const want = Math.max(0, roll(band.magicItems.count, { rng }).total);
    let pool = magicItems.filter(
      (m) => mayTurnUp(m) && band.magicItems.rarities.includes(m.rarity),
    );
    if (party) {
      const fresh = pool.filter((m) => !owns(party, m));
      dry = pool.length > 0 && fresh.length < want;
      if (!dry) pool = fresh;
    }
    // Draw without replacement: a hoard of three identical wands is a bug
    // report waiting to happen.
    const taken = new Set();
    for (let i = 0; i < want && taken.size < pool.length; i += 1) {
      let pick = rng.pick(pool);
      let guard = 0;
      const again = (m) => taken.has(m.id) || (party && !dry && items.some((x) => familyOf(x) && familyOf(x) === familyOf(m)));
      while (pick && again(pick) && guard < 40) { pick = rng.pick(pool); guard += 1; }
      if (pick && !again(pick)) {
        taken.add(pick.id);
        items.push({
          id: pick.id, name: pick.name, rarity: pick.rarity,
          kind: pick.kind, attunement: pick.attunement, source: pick.custom ? 'homebrew' : 'srd',
          costCp: magicPrice(pick) || 0, ...ruled(pick),
          ...(party && nobodyCan(party, pick) ? { nobody: true } : {}),
        });
      }
    }
  }

  return {
    cr, seed, band: band.id, individual,
    coins, valuables, items, ...(dry ? { dry } : {}),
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
  for (const m of [...magicItems].filter((x) => x?.name).sort((a, b) => b.name.length - a.name.length || Boolean(b.custom) - Boolean(a.custom))) {
    const name = m.name.toLowerCase();
    const at = left.indexOf(name);
    if (at < 0 || /[a-z0-9]/.test(left[at - 1]) || /[a-z0-9]/.test(left[at + name.length])) continue;
    left = `${left.slice(0, at)}|${left.slice(at + name.length)}`;
    items.push({ id: m.id, name: m.name, rarity: m.rarity, kind: m.kind, attunement: m.attunement, source: m.custom ? 'homebrew' : 'srd', costCp: magicPrice(m) || 0, ...ruled(m) });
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
  for (const item of hoard.items) {
    // Already the weapon it is to be, when the DM said which before giving it.
    if (item.made) { inventory.push({ ...item.made, id: packId() }); continue; }
    inventory.push({
      ...ruled({ ...item, custom: item.source === 'homebrew' }),
      id: packId(), name: item.name, kind: 'magic', qty: 1, equipped: false,
      costCp: item.costCp ?? (magicPrice(item) || 0),
      magical: true, rarity: item.rarity, attunement: item.attunement,
    });
  }
  for (const v of hoard.valuables) {
    inventory.push({
      id: packId(), name: v.name,
      qty: 1, equipped: false, valueGp: v.gp, kind: v.kind,
    });
  }
  return { ...character, currency, inventory };
}
