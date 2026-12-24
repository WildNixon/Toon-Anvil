/**
 * Charges on a carried thing, and things that are used up.
 *
 * A wand says "7 charges, 1d6 + 1 back daily at dawn". Those numbers are in
 * data/compendium/item-charges.json, read from the item's own text by
 * tools/item_charges.py. A thing that is not in that file has no count here.
 *
 * DAWN IS THE CAMPAIGN'S DAY AND NOTHING ELSE. Nothing is written when the day
 * turns. A carried thing holds `charges: { left, day }`: what was left, and the
 * day that was true on. What it has today is worked out from that, with the
 * dice of each dawn since seeded by the thing and the day, so every phone gets
 * the same number and drawing the screen again never rolls again. No `charges`
 * field means full.
 *
 * Everything here is pure: a pack entry or a hero goes in, a new one comes out.
 */

import { dataFile } from './db.js';
import { roll } from './dice.js';
import { defaultRng, seededRng } from './rng.js';
import { slug } from './rules2024.js';

/** The file, or nothing: a lost file leaves a wand with no count and the sheet still opens. */
export const CHARGE_RULES = await dataFile('compendium/item-charges.json', {});

/** The key of an item, as core/items.js has it. */
const itemKey = (item) => slug(item?.magic || item?.name);

/** What the book says of this thing's charges, or null: it has none we can count. */
export const chargeSpec = (item) => CHARGE_RULES.charges?.[itemKey(item)] || null;

/** `{ heal }` for a thing that one use uses up, or null. */
export const consumable = (item) => CHARGE_RULES.consumables?.[itemKey(item)] || null;

/** The day a hero is on: the campaign's, or with no campaign the long rests they have had. */
export const dayOf = (campaign, character) => (campaign ? Number(campaign.day) || 1
  : Number(character?.restDay) || 0);

/** What comes back at one dawn, before the cap. */
function regained(spec, rng) {
  if (spec.regain === 'all') return spec.max;
  return Math.max(0, roll(spec.regain, { rng }).total);
}

/**
 * The charges a thing has on `day`.
 * `dawns` is each day that turned since the count was written: the roll, and what was left after it.
 */
export function chargesNow(item, spec, day) {
  const max = Number(spec.max) || 0;
  const held = item?.charges;
  if (!held) return { left: max, max, dawns: [] };
  let left = Math.min(max, Math.max(0, Math.floor(Number(held.left) || 0)));
  const from = Math.floor(Number(held.day) || 0);
  const to = Math.floor(Number(day) || 0);
  const dawns = [];
  // A year away is not a year of dice: every dawn gives one at least, so after
  // as many dawns as it holds charges a thing is full, whatever was rolled.
  let d = from + 1;
  if (to - from > 2 * max + 2) { d = to - max; left = max; }
  for (; d <= to; d += 1) {
    const got = regained(spec, seededRng(`${item.id}:dawn:${d}`));
    left = Math.min(max, left + got);
    dawns.push({ day: d, roll: got, left });
  }
  return { left, max, dawns };
}

/**
 * Spend `n` charges. Refused with 'too many' past what one use may spend and
 * with 'empty' past what is left, and the item comes back as it was.
 */
export function spend(item, spec, day, n = 1) {
  const { left } = chargesNow(item, spec, day);
  const refuse = (reason) => ({ ok: false, reason, item, left });
  if (!Number.isInteger(n) || n < 1) return refuse('nothing asked');
  if (n > (spec.most || 1)) return refuse('too many');
  if (n > left) return refuse('empty');
  return { ok: true, reason: 'ok', left: left - n,
    item: { ...item, charges: { left: left - n, day: Math.floor(Number(day) || 0) } } };
}

/**
 * Use up one of a stack: one fewer, and the entry gone when that was the last.
 * A healing potion rolls its dice and raises hit points, never past `maxHp`.
 * Something that is not used up by one use comes back `ok: false`, the hero as they were.
 */
export function drink(character, packId, { rng = defaultRng, maxHp = null } = {}) {
  const pack = character?.inventory || [];
  const i = pack.findIndex((x) => x.id === packId);
  const what = i >= 0 ? consumable(pack[i]) : null;
  if (!what) return { ok: false, character, name: pack[i]?.name || null, roll: null, healed: 0 };
  const entry = pack[i];
  const many = Math.floor(Number(entry.qty) || 1);
  const inventory = many > 1
    ? pack.map((x, at) => (at === i ? { ...x, qty: many - 1 } : x))
    : pack.filter((_, at) => at !== i);
  const next = { ...character, inventory };
  let rolled = null;
  let healed = 0;
  if (what.heal) {
    const r = roll(what.heal, { rng });
    rolled = { expr: what.heal, total: r.total };
    const hp = character.hp || {};
    const top = Number(maxHp ?? hp.max) || 0;
    const was = Number(hp.current) || 0;
    const now = Math.max(was, Math.min(top, was + r.total));
    healed = now - was;
    next.hp = { ...hp, current: now };
  }
  return { ok: true, character: next, name: entry.name, roll: rolled, healed };
}
