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
 * field means full. The entry also keeps which `campaign` the day belongs to,
 * because day 200 of one is no day of another: see recounted(). With no campaign
 * the days are the hero's own nights, so then it keeps which `hero`.
 *
 * Everything here is pure: a pack entry or a hero goes in, a new one comes out.
 */

import { dataFile } from './db.js';
import { roll } from './dice.js';
import { defaultRng, seededRng } from './rng.js';
import { slug } from './rules2024.js';
import { isVeiled } from './veil.js';

/** The file, or nothing: a lost file leaves a wand with no count and the sheet still opens. */
export const CHARGE_RULES = await dataFile('compendium/item-charges.json', {});

/** The key of an item, as core/items.js has it. */
const itemKey = (item) => slug(item?.magic || item?.name);

// A veiled thing is not the book's thing of that name, and is not looked up: a
// button would say more than its look does.
/** What the book says of this thing's charges, or null: it has none we can count. */
export const chargeSpec = (item) => (isVeiled(item) ? null : CHARGE_RULES.charges?.[itemKey(item)] || null);

/** `{ heal, harm }` for a thing that one use uses up, or null: its dice, or the words of what it does to the drinker. */
export const consumable = (item) => (isVeiled(item) ? null : CHARGE_RULES.consumables?.[itemKey(item)] || null);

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

/** Whose day a count stands on: the campaign's, or with none the hero's own. */
const whose = (campaignId, heroId) => ({ campaign: campaignId, ...(!campaignId && heroId ? { hero: heroId } : {}) });

/**
 * The same thing with its count standing on a day that can go on from here.
 * A count from a day that has not come (the DM typed 200 for 12 and put it
 * right) or from another campaign would wait for a number that means nothing,
 * so it is taken as counted today: what was left is left, and the next dawn
 * brings charges back. Whoever holds the thing has to save the answer. The
 * very item comes back when there is nothing to do; a count with no campaign
 * on it, from before that was kept, belongs to this one.
 *
 * With no campaign it is the same between two heroes, whose nights are not each
 * other's: `heroId` holds it now, and `gone` is the day of the hero whose count
 * it has, when they are here. It comes with what it had on that day.
 */
export function recounted(item, day, campaignId = null, { heroId = null, gone = null } = {}) {
  const held = item?.charges;
  if (!held) return item;
  const today = Math.floor(Number(day) || 0);
  const passed = !campaignId && !held.campaign && Boolean(held.hero && heroId) && held.hero !== heroId;
  const here = !passed && (held.campaign === undefined || held.campaign === campaignId);
  if (here && Math.floor(Number(held.day) || 0) <= today) return item;
  const spec = passed && gone !== null && chargeSpec(item);
  return { ...item, charges: { left: spec ? chargesNow(item, spec, gone).left : held.left, day: today,
    ...whose(campaignId, heroId) } };
}

/**
 * Spend `n` charges. Refused with 'too many' past what one use may spend and
 * with 'empty' past what is left, and the item comes back as it was.
 * `campaignId` (null for none) is kept beside the day when it is given, and with none the hero.
 */
export function spend(item, spec, day, n = 1, campaignId = undefined, heroId = null) {
  const { left } = chargesNow(item, spec, day);
  const refuse = (reason) => ({ ok: false, reason, item, left });
  if (!Number.isInteger(n) || n < 1) return refuse('nothing asked');
  if (n > (spec.most || 1)) return refuse('too many');
  if (n > left) return refuse('empty');
  return { ok: true, reason: 'ok', left: left - n,
    item: { ...item, charges: { left: left - n, day: Math.floor(Number(day) || 0),
      ...(campaignId === undefined ? {} : whose(campaignId, heroId)) } } };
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

/**
 * The Story's record of one use, `{ type, characterId, payload }`, as it is
 * logged. `use` is `{ charges, left }` for a thing with charges, and what
 * drink() answered for one that was used up.
 */
export function itemUsedEvent(character, item, day, use) {
  return {
    type: 'item_used',
    characterId: character?.id ?? null,
    payload: {
      item: item.name, itemKey: itemKey(item), day,
      ...(use.charges ? { charges: use.charges, left: use.left }
        : { usedUp: true, ...(use.roll ? { roll: use.roll, healed: use.healed } : {}) }),
    },
  };
}
