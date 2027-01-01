/**
 * The DM's hand in a hero's pack: what giving, taking and changing do to the
 * hero, and nothing of a screen. Each takes the hero as they are stored now and
 * gives { hero, done, ... }; a change that cannot be made gives the hero back as
 * they were, with `done` false, because a phone may have moved first.
 */

import { chargeSpec, chargesNow, consumable } from './charges.js';
import { copperOf, countOf, pay, COINS } from './trade.js';
import { isVeiled } from './veil.js';

export const MOST = 9999;
const list = (c) => (Array.isArray(c?.inventory) ? c.inventory : []);
const no = (hero, why) => ({ hero, done: false, why });
const whole = (n, lo, hi) => Number.isInteger(n) && n >= lo && n <= hi;

/** Put a thing in, `n` of it. The same press sent twice puts it in once. */
export function putThing(hero, thing, n = 1) {
  if (!thing?.id || !whole(n, 1, MOST)) return no(hero, 'count');
  if (list(hero).some((x) => x?.id === thing.id)) return no(hero, 'there');
  return { hero: { ...hero, inventory: [...list(hero), { ...thing, qty: n }] }, done: true };
}

/** Take `n` of a thing away, or all of it. `took` is it as it was, with how many went. */
export function takeThing(hero, id, n = null) {
  const it = list(hero).find((x) => x?.id === id);
  if (!it) return no(hero, 'gone');
  const has = countOf(it);
  const many = n === null ? has : Math.min(n, has);
  if (!whole(many, 1, has)) return no(hero, 'count');
  return { done: true, took: { ...it, qty: many },
    hero: { ...hero, inventory: many === has ? list(hero).filter((x) => x !== it) : list(hero).map((x) => (x === it ? { ...x, qty: has - many } : x)) } };
}

/** What was taken goes back: to what is left of it, or to the end of the pack, in use and attuned as it was. */
export function putBack(hero, took) {
  if (!took?.id) return no(hero, 'gone');
  const there = list(hero).find((x) => x?.id === took.id);
  return { done: true, hero: { ...hero, inventory: there ? list(hero).map((x) => (x === there ? { ...x, qty: countOf(x) + countOf(took) } : x)) : [...list(hero), took] } };
}

/**
 * Change a thing: { name, qty, text, equipped, attuned, charges }, and only what is there.
 * A thing out of a book that gets another name remembers the book's, for its numbers go by
 * that (`inBook` says whether a book has the old one). Charges stand on a day, so they come with { left, day, campaignId }.
 */
export function editThing(hero, id, to, { inBook = false } = {}) {
  const was = list(hero).find((x) => x?.id === id);
  if (!was) return no(hero, 'gone');
  const it = { ...was };
  if (to.name !== undefined) {
    const name = String(to.name).trim().slice(0, 120);
    if (!name) return no(hero, 'name');
    if (name !== was.name && inBook && !isVeiled(was)) {
      const magic = was.kind === 'magic' || was.magical || was.rarity || chargeSpec(was) || consumable(was);
      const key = magic ? 'magic' : 'base';
      if (!was[key]) it[key] = was.name;
    }
    it.name = name;
  }
  if (to.qty !== undefined) {
    if (!whole(to.qty, 1, MOST)) return no(hero, 'count');
    it.qty = to.qty;
  }
  if (to.text !== undefined) { const text = String(to.text).trim().slice(0, 4000); if (text) it.text = text; else delete it.text; }
  if (to.equipped !== undefined) it.equipped = Boolean(to.equipped);
  if (to.attuned !== undefined) { if (to.attuned) it.attuned = true; else delete it.attuned; }
  if (to.charges) {
    const spec = chargeSpec(was);
    if (!spec || !whole(to.charges.left, 0, spec.max)) return no(hero, 'charges');
    const { left, day, campaignId } = to.charges;
    it.charges = { left, day, campaign: campaignId, ...(campaignId ? {} : { hero: hero.id }) };
  }
  return { done: true, was, it, hero: { ...hero, inventory: list(hero).map((x) => (x === was ? it : x)) } };
}

/** Coins in, or out with change made as at a counter. `cp` is what it came to, below nothing for what went. */
export function moveCoins(hero, coins, out = false) {
  const some = Object.fromEntries(COINS.map((c) => [c, coins?.[c] || 0]).filter(([, n]) => n));
  if (!Object.keys(some).length || !Object.values(some).every((n) => whole(n, 1, 1e6))) return no(hero, 'count');
  const purse = hero.currency || {};
  const next = out ? pay(purse, some) : Object.fromEntries(Object.entries({ ...purse, ...some }).map(([c]) => [c, (Number(purse[c]) || 0) + (some[c] || 0)]));
  if (!next) return no(hero, 'poor');
  return { done: true, cp: (out ? -1 : 1) * copperOf(some), hero: { ...hero, currency: next } };
}

/** The charges of a thing on a day, or null for one that has none. */
export const chargesOn = (it, day) => { const spec = chargeSpec(it); return spec ? chargesNow(it, spec, day) : null; };
