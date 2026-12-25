/**
 * A market that moves: goods that come in again, prices that rise with what
 * is bought up, a keeper won over by good custom, and haggling three ways.
 *
 * Nothing here is saved when a day turns. All of it is worked out from three
 * things every screen has: the campaign's day, the shop as it was written
 * once, and the purchases and the haggling in the Story. So two phones, the
 * DM's desk and a player who joined late all come to the same shelf.
 *
 * The Story is what screens wrote, and a line may be made up. A price in one
 * is a finite number or nothing, a day is a whole number or none, and no
 * line may make this loop for long.
 *
 * The 2024 rules have nothing on restocking, demand or good custom: those
 * numbers are ours, and are the named ones at the top.
 */

import { d20 } from '../../core/dice.js';
import { seededRng } from '../../core/rng.js';
import { slug } from '../../core/rules2024.js';
import { currentRegion, priceModFor, stampDay } from '../../core/campaign.js';
import { asPrice, clampRepute, HAGGLE_LOWEST, haggled, haggleRules, repute, unitPrice } from './pricing.js';

/**
 * By settlement: the days between two carts, how many each brings of a plain
 * thing, and what good custom comes to, in copper.
 */
export const TRADE = {
  hamlet:  { every: 10, brings: 1, custom: 2500 },
  village: { every: 7,  brings: 1, custom: 10000 },
  town:    { every: 4,  brings: 2, custom: 50000 },
  city:    { every: 2,  brings: 3, custom: 200000 },
};
/** How likely a cart is to bring one more of a magic thing that is short. Any other rarity: never. */
export const COMES_BACK = { common: 1, uncommon: 0.5, rare: 0.15, 'very rare': 0.05 };
/** One bought makes a thing `each` dearer in that region, up to `most`; it wears off over `fades` days. */
export const DEMAND = { fades: 10, each: 0.05, most: 0.5 };
export const WAYS = { persuasion: 'Persuasion', intimidation: 'Intimidation', deception: 'Deception' };

const own = (table, key) => (Object.hasOwn(table, key) ? table[key] : null);
const number = (n, or = 0) => (Number.isFinite(n) ? n : or);
const wholeDay = (n) => (Number.isInteger(n) ? n : null);

/** A size nobody knows is a town. */
export const tradeOf = (shop) => own(TRADE, shop?.size) || TRADE.town;

/** Where and when the party stands, as a price needs it. */
export function hereOf(campaign) {
  return { day: wholeDay(campaign?.day), regionId: currentRegion(campaign)?.id ?? null, regionMod: priceModFor(campaign),
    campaignId: campaign?.id ?? null };
}

/* ------------------------------------------------------------------ */
/* the shelf                                                           */
/* ------------------------------------------------------------------ */

/** A number from 0 up to 1, always the same for the same words: no draw depends on another. */
const chance = (words) => seededRng(words).float();
const offsetOf = (shop, every) => Math.floor(chance(`${shop.id}|carts`) * every);

/** Whether goods come in on this day. */
export function cartsOn(shop, day) {
  const { every } = tradeOf(shop);
  return Number.isInteger(day) && day >= 1 && (day + offsetOf(shop, every)) % every === 0;
}

/** The first day after `day` that goods come in, or null where no days are counted. */
export function nextCart(shop, day) {
  if (!Number.isInteger(day)) return null;
  const { every } = tradeOf(shop);
  const first = every - offsetOf(shop, every);
  return day < first ? first : first + every * (Math.floor((day - first) / every) + 1);
}

const oddsOf = (row) => (row?.kind === 'magic'
  ? own(COMES_BACK, String(row.rarity || '').trim().toLowerCase()) || 0 : 1);

/** Whether a thing that is sold comes in again: a made one never. The shelf and the words on it both ask here. */
export function comesBack(row) {
  if (row?.made) return 'no';
  const odds = oddsOf(row);
  return odds >= 1 ? 'yes' : odds > 0 ? 'perhaps' : 'no';
}

/**
 * What is left of each thing on this day. A cart comes before that day's
 * sales, and never brings more than is short. A sale is taken off the shelf
 * whenever it was, a later day too; one that does not say its day is left
 * out, unless no days are counted here at all.
 */
export function leftNow(shop, events, day = null) {
  const today = wholeDay(day);
  const sold = new Map();
  for (const ev of events) {
    if (ev.type !== 'purchase' || ev.payload?.shopId !== shop.id) continue;
    const on = today === null ? 0 : wholeDay(ev.payload.day);
    if (on === null) continue;
    const key = String(ev.payload.stockKey);
    if (!sold.has(key)) sold.set(key, []);
    sold.get(key).push(Math.max(0, on));
  }
  const left = {};
  for (const row of shop.stock || []) {
    const qty = Math.max(0, number(row.qty, 1));
    left[row.key] = qty - missingOf(shop, row, qty, sold.get(String(row.key)) || [], today);
  }
  return left;
}

/** How many of one thing are short, walking from cart to cart only while any is. */
function missingOf(shop, row, qty, days, today) {
  if (today === null) return Math.min(qty, days.length);
  const { brings } = tradeOf(shop);
  const back = comesBack(row) !== 'no';
  let missing = 0;
  let at = 0;                       // every cart up to this day has come
  const cartsUpTo = (day) => {
    while (back && missing > 0) {
      const cart = nextCart(shop, at);
      // On a day too large to count on from, the next day is the same one: stop.
      if (cart > day || !(cart > at)) break;
      if (row.kind !== 'magic') missing -= Math.min(missing, brings);
      else if (chance(`${shop.id}|${row.key}|${cart}`) < oddsOf(row)) missing = Math.max(0, missing - 1);
      at = cart;
    }
    at = Math.max(at, day);
  };
  for (const day of days.sort((a, b) => a - b)) {
    cartsUpTo(Math.min(day, today));
    missing = Math.min(qty, missing + 1);
  }
  cartsUpTo(today);
  return missing;
}

/* ------------------------------------------------------------------ */
/* the price                                                           */
/* ------------------------------------------------------------------ */

const OTHER_LETTER = /(?![a-z])\p{L}/iu;

/**
 * What a thing is known by in every shop of a region: its name, without
 * capitals or marks. slug() knows a to z alone, and would make one good of
 * every name in Greek: a name with any other letter in it is kept whole, in
 * small letters.
 */
export function goodOf(row) {
  const name = String(row?.name || '');
  return OTHER_LETTER.test(name) ? name.trim().toLowerCase() : slug(name);
}

/**
 * How much dearer a thing is for being bought up here. A purchase counts ten
 * steps on its day and one less each day after; ten steps are 5%. `bought` is
 * how many purchases still count. A line from before 3.9 does not say what
 * and where, and counts for nothing. Nor does one of another campaign: two
 * may hold the same region, id and all. One that names no campaign counts.
 */
export function demandFor(good, events, here) {
  let steps = 0;
  let bought = 0;
  const { day = null, regionId = null, campaignId = null } = here || {};
  if (Number.isInteger(day) && regionId !== null) {
    for (const ev of events) {
      if (ev.type !== 'purchase' || ev.payload?.good !== good || ev.payload.regionId !== regionId) continue;
      if (ev.campaignId && ev.campaignId !== campaignId) continue;
      const on = wholeDay(ev.payload.day);
      if (on === null || on > day || day - on >= DEMAND.fades) continue;
      steps += DEMAND.fades - (day - on);
      bought += 1;
    }
  }
  // Counted in steps, and divided once, so that every machine gives the same.
  const whole = DEMAND.fades / DEMAND.each;
  return { factor: (whole + Math.min(whole * DEMAND.most, steps)) / whole, steps, bought };
}

/** What the label says of it, or null where it does not come to one percent. */
export function boughtUp(demand) {
  const percent = Math.round((demand - 1) * 100);
  return percent >= 1 ? `Bought up here: ${percent}% dearer` : null;
}

/**
 * What a thing costs this hero at this counter now, before any coin moves.
 * The label, the desk, the check on the purse and the coin that leaves it
 * all ask here. With no hero nobody has haggled.
 */
export function askingPrice(shop, row, events, here, characterId = null) {
  const demand = demandFor(goodOf(row), events, here).factor;
  const { attitude } = haggledSoFar(shop, events, characterId, here?.day ?? null);
  const standing = regardNow(shop, events).now;
  return { priceCp: unitPrice(row.priceCp, attitude, here?.regionMod ?? 1, standing, demand), demand, attitude, standing };
}

/** One sale as the Story keeps it: what it was, what was paid, and where and when. */
export function purchaseEvent({ shop, row, name = row.name, priceCp, characterId = null }, campaign) {
  const region = currentRegion(campaign);
  return { type: 'purchase', characterId, payload: stampDay({
    item: name, price: asPrice(priceCp), priceCp, vendor: shop.name, shopId: shop.id, stockKey: row.key,
    kind: row.kind, good: goodOf(row), ...(region ? { regionId: region.id } : {}),
  }, campaign) };
}

/* ------------------------------------------------------------------ */
/* good custom                                                         */
/* ------------------------------------------------------------------ */

/** The first number of the next step up. The hostile sell nothing, and above revered there is nothing. */
const NEXT_STEP = { unfriendly: -1, neutral: 2, friendly: 6 };

/** The coin the whole party has spent here since purchases say what was bought. */
const spentAt = (shop, events) => events.reduce((sum, ev) => (ev.type === 'purchase'
  && ev.payload?.shopId === shop.id && typeof ev.payload.good === 'string' ? sum + number(ev.payload.priceCp) : sum), 0);

/**
 * How the shop regards the party now. `set` is the number the DM wrote,
 * `now` the one in effect and `step` its name. Good custom raises it by one
 * step at most, unless the DM took that off or the shop follows a faction.
 * `spent` is all the coin spent here, and `need` what a raise takes, counted
 * from the DM's last word on it.
 *
 * A player's phone is not told how that count began. It is told the regard
 * itself, and counts nothing.
 */
export function regardNow(shop, events) {
  const set = clampRepute(shop?.standing);
  if (Number.isFinite(shop?.regard)) {
    const now = clampRepute(shop.regard);
    return { set, now, step: repute(now).label, raised: now !== set, on: null, spent: null, need: null };
  }
  const on = shop?.custom?.on !== false;
  const spent = spentAt(shop, events);
  const need = tradeOf(shop).custom;
  const to = own(NEXT_STEP, repute(set).id);
  const raised = on && !shop.factionId && to !== null && spent - number(shop.custom?.from) >= need;
  const now = raised ? to : set;
  return { set, now, step: repute(now).label, raised, on, spent, need };
}

const customOf = (shop, spent, on = shop.custom?.on !== false) => ({ on: !!on, from: number(spent) });

/** The DM's word is the last: the number stands as typed, and custom counts anew from here. */
export const setRegard = (shop, value, spent) => ({ ...shop, standing: clampRepute(value), custom: customOf(shop, spent) });

/** Whether good custom raises the regard here. */
export const setCustom = (shop, on, spent) => ({ ...shop, custom: customOf(shop, spent, on) });

/** Follow a faction, and stand where it stands; or none, and keep the number it left. */
export const followFaction = (shop, faction, spent) => (faction
  ? { ...shop, factionId: faction.id, standing: clampRepute(faction.standing) }
  : { ...shop, factionId: null, custom: customOf(shop, spent) });

/* ------------------------------------------------------------------ */
/* haggling                                                            */
/* ------------------------------------------------------------------ */

/**
 * What this hero's haggling has come to here: the attitude it left, how often
 * they tried today, and the ways they lost by today. Where no days are
 * counted it is one long day. A line with no way was Persuasion.
 */
export function haggledSoFar(shop, events, characterId, day = null) {
  let attitude = 0;
  let tried = 0;
  let before = null;
  const lost = new Set();
  if (characterId !== null && characterId !== undefined) {
    for (const ev of events) {
      if (ev.type !== 'haggle' || ev.characterId !== characterId || ev.payload?.shopId !== shop.id) continue;
      attitude = Number(ev.payload.attitude) || 0;
      // One from before tries were counted has no day: it was some earlier day.
      if (day !== null && ev.payload.day !== day) continue;
      const way = ev.payload.way ?? 'persuasion';
      // The same try, with a die that somebody else had given them added to it.
      const same = ev.payload.again === true && before === way && lost.has(way);
      if (same) lost.delete(way); else tried += 1;
      if (ev.payload.success === false) lost.add(way);
      before = way;
    }
  }
  const rules = haggleRules(shop);
  // Where the DM has ended haggling, the price asked is the price: what was
  // won or lost before is set aside, and comes back if haggling does.
  return { attitude: rules.on ? Math.max(HAGGLE_LOWEST, Math.min(rules.most, attitude)) : 0, tried,
    triesLeft: Math.max(0, rules.tries - tried), lost };
}

/**
 * Whether this hero may try to talk the price down, and by which ways.
 *
 * `why` it is shut: 'off' the DM ended it, 'regard' this keeper hears no
 * offer, 'floor' there is no more to win, 'caught' a lie of theirs was found
 * out today, 'tries' they have none left. A way lost by today is 'failed':
 * the Influence action waits 24 hours before the same way is tried again.
 * `ways` speaks of each way alone; the door comes first.
 */
export function haggleDoor(shop, events, characterId, day = null) {
  const rules = haggleRules(shop);
  const step = repute(regardNow(shop, events).now);
  const { attitude, tried, triesLeft, lost } = haggledSoFar(shop, events, characterId, day);
  const why = !rules.on ? 'off' : !step.haggles ? 'regard' : attitude >= rules.most ? 'floor'
    : lost.has('deception') ? 'caught' : triesLeft <= 0 ? 'tries' : null;
  return { open: why === null, why, attitude, tried, triesLeft, dc: rules.dc,
    // "You have Advantage on an ability check to influence a Friendly creature."
    advantage: step.id === 'friendly' || step.id === 'revered',
    ways: Object.fromEntries(Object.keys(WAYS).map((way) => [way,
      { open: !lost.has(way), why: lost.has(way) ? 'failed' : null }])) };
}

/**
 * One try, with the skill as derive() has it: a friend's Advantage, what lies
 * on the hero and what hampers them go into one roll. Refused, it says why
 * and rolls nothing.
 */
export function tryHaggle(shop, events, characterId, day, way, {
  mod = 0, dice = [], advantage = false, disadvantage = false, floor = null, rng = null } = {}) {
  const door = haggleDoor(shop, events, characterId, day);
  const why = own(WAYS, way) === null ? 'way' : door.why || door.ways[way].why;
  if (why) {
    return { ok: false, why, way, faces: null, nat: null, roll: null, dc: door.dc, success: null, attitude: door.attitude };
  }
  const { faces, nat, total, added, lifted } = d20({ mod, dice, advantage: door.advantage || advantage, disadvantage, floor, rng });
  const success = total >= door.dc;
  return { ok: true, why: null, way, faces, nat, roll: total, dc: door.dc, success,
    attitude: haggled(door.attitude, success, lifted?.to ?? nat, haggleRules(shop).most, way), ...(added ? { added } : {}), ...(lifted ? { lifted } : {}) };
}

/** The same try with a die added after it was lost. `from` is the attitude before it. */
export function addedAfter(shop, said, total, from) {
  const success = total >= said.dc;
  return { ...said, roll: total, success, again: true, attitude: haggled(from, success, said.lifted?.to ?? said.nat, haggleRules(shop).most, said.way) };
}

/** One try as the Story keeps it. */
export const haggleEvent = (shop, characterId, { roll, dc, success, attitude, way, again }, campaign) => ({
  type: 'haggle', characterId,
  payload: stampDay({ vendor: shop.name, shopId: shop.id, roll, dc, success, attitude, way,
    ...(again ? { again: true } : {}) }, campaign) });
