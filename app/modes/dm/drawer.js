/**
 * The DM's drawer: a thing the DM has made or picked, kept out of sight until
 * it is handed over, opened in a shop, or thrown away.
 *
 * Nothing here draws or saves. A record of the drawer is the only place that
 * holds the truth of a veiled thing, so every move is one function that either
 * does the whole of it or gives the very same record back and says why. The
 * server sends no player a word of this kind.
 */

import { CHEST } from '../../core/trade.js';
import { coverProblems, itemKnownEvent, sayWhatItIs, tidyCover, veiledEntry } from '../../core/veil.js';
import { makeItem } from '../shop/making.js';
import { editShelf, packId } from '../shop/stock.js';
import { itemGivenEvent } from './loot.js';

const whole = (n, lo = -Infinity, hi = Infinity) => Number.isInteger(n) && n >= lo && n <= hi;
const isText = (v) => typeof v === 'string' && v !== '';
const dayOf = (day) => (whole(day) ? day : null);
/** The campaign as the Story is told of it: one whose day is no whole number has none to tell. */
const dated = (campaign) => (whole(campaign?.day) ? campaign : null);

/** 16 characters that nobody can guess and that say nothing. */
const sixteen = () => [...globalThis.crypto.getRandomValues(new Uint8Array(8))].map((n) => n.toString(16).padStart(2, '0')).join('');
/** What a veiled thing has in a pack in place of the truth: which record knows it. */
export const newToken = () => `u-${sixteen()}`;

/**
 * What a pack says of one hero's own copy, and what would tell where a thing
 * came from. None of it is the thing.
 */
const NOT_THE_THING = ['id', 'qty', 'equipped', 'attuned', 'charges', 'note', 'veil', 'dmOnly', 'book', 'source', 'custom'];
const asThing = (item) => Object.fromEntries(Object.entries(structuredClone(item))
  .filter(([k, v]) => v !== undefined && !NOT_THE_THING.includes(k)));

/** The recipe as it is kept: the DM's own words without the spaces round them. */
const kept = (recipe) => ({ ...structuredClone(recipe),
  ...(typeof recipe.quirk?.words === 'string' ? { quirk: { ...recipe.quirk, words: recipe.quirk.words.trim() } } : {}) });

/**
 * A new record. `thing` is the thing as a pack holds it, never the entry of a
 * book. Null for what does not go in the drawer: a gem or a piece of art is
 * worth its coin and has nothing to say.
 */
export function newRecord({ thing, made = null, campaignId = null, now = new Date().toISOString() }) {
  if (!isText(thing?.name) || ['gem', 'art'].includes(thing.kind)) return null;
  return { id: `mk-${sixteen()}`, campaignId, state: 'waiting', thing: asThing(thing), made: made ? kept(made) : null,
    to: null, shopId: null, cover: null, veil: null, day: null, createdAt: now };
}

/** Said or not, somebody may hold the look of these: the truth is still needed. */
const veiledOnce = (record) => record?.state === 'veiled' || record?.state === 'known';

/** What each move asks, in order, and what it leaves. A check is [the word for it, does it hold]. */
const MOVES = {
  change: (r, op, books) => {
    const made = () => makeItem(op.recipe, books);
    return [[['state', () => r.state === 'waiting'], ['not made', () => r.made], ['problems', () => !made().problems.length]],
      () => ({ ...r, thing: asThing(made().item), made: kept(op.recipe) })];
  },
  give: (r, op) => [[['state', () => r.state === 'waiting'], ['hero', () => isText(op.to)]],
    () => ({ ...r, state: 'given', to: op.to, day: dayOf(op.day) })],
  veil: (r, op) => [[['state', () => r.state === 'waiting'], ['hero', () => isText(op.to)],
    ['cover', () => !coverProblems(r.thing, op.cover).length], ['token', () => isText(op.veil) && /^u-[0-9a-f]{16}$/.test(op.veil)]],
  () => ({ ...r, state: 'veiled', to: op.to, cover: tidyCover(op.cover), veil: op.veil, day: dayOf(op.day) })],
  shelf: (r, op) => [[['state', () => r.state === 'waiting'], ['shop', () => isText(op.shopId)]],
    () => ({ ...r, state: 'shelf', shopId: op.shopId, day: dayOf(op.day) })],
  known: (r, op) => [[['state', () => veiledOnce(r)], ['nobody', () => whole(op.said, 1)]],
    () => ({ ...r, state: 'known', day: dayOf(op.day) })],
  // Left out, nobody has looked who holds it, and that is not 0.
  back: (r, op) => [[['state', () => r.state !== 'waiting'], ['held', () => !veiledOnce(r) || op.held === 0]],
    () => ({ ...r, state: 'waiting', to: null, shopId: null, cover: null, veil: null, day: null })],
  throw: (r, op) => [[['held', () => !veiledOnce(r) || op.held === 0]], () => null],
};

/**
 * One move of one record: { record, ok, why }. Refused, `record` is the very
 * same one and `why` is the first thing that was wrong.
 */
export function moveDrawer(record, op, books) {
  const move = Object.hasOwn(MOVES, op?.op || '') ? MOVES[op.op] : null;
  if (!move) return { record, ok: false, why: 'op' };
  if (!record) return { record, ok: false, why: 'state' };
  const [asks, then] = move(record, op, books);
  const wrong = asks.find(([, holds]) => !holds());
  return wrong ? { record, ok: false, why: wrong[0] } : { record: then(), ok: true, why: 'ok' };
}

/** What lies in the drawer, newest first, and what went out of it. With no campaign, of every campaign. */
export function drawerOf(records, campaign) {
  const mine = (records || []).filter((r) => r && (!campaign || !r.campaignId || r.campaignId === campaign.id))
    .sort((a, b) => String(b.createdAt || '').localeCompare(String(a.createdAt || '')));
  return { waiting: mine.filter((r) => r.state === 'waiting'), out: mine.filter((r) => r.state !== 'waiting') };
}

/** The entry of a thing as itself: every field of it, and what a pack adds. */
function plainEntry(thing, had) {
  let id = packId();
  while (had.some((i) => i?.id === id)) id = packId();
  return { ...structuredClone(thing), id, qty: 1, equipped: false };
}

/** The record's side of a gift, and the entry that goes with it: as itself, or as its look when there is a cover. */
function handing(record, to, had, { campaign = null, cover = null, token = null, equipment = null }) {
  const day = campaign?.day;
  const move = moveDrawer(record, cover ? { op: 'veil', to, cover, veil: token, day } : { op: 'give', to, day });
  return { ...move, entry: !move.ok ? null : cover ? veiledEntry(record.thing, cover, equipment, token) : plainEntry(record.thing, had) };
}

/** Both sides of a hand-over to one hero. Refused, both are as they were. */
export function handTo(record, hero, more = {}) {
  if (!hero) return { ok: false, why: 'hero', record, hero, entry: null, event: null };
  const pack = Array.isArray(hero.inventory) ? hero.inventory : [];
  const { ok, why, record: after, entry } = handing(record, hero.id, pack, more);
  if (!ok) return { ok, why, record, hero, entry: null, event: null };
  return { ok, why, record: after, hero: { ...hero, inventory: [...pack, entry] }, entry,
    event: itemGivenEvent(hero.id, [entry.name], dated(more.campaign)) };
}

/** The record's side of putting it in the party chest, and the entry that goes in. The trade log is the chest's own story. */
export function chestTo(record, more = {}) {
  const { ok, why, record: after, entry } = handing(record, CHEST, [], more);
  return { ok, why, record: after, entry };
}

const holding = (record, bag) => (record?.veil && Array.isArray(bag?.inventory) ? bag.inventory : [])
  .filter((i) => i?.veil === record.veil).map((i) => ({ packId: i.id, qty: whole(i.qty, 1) ? i.qty : 1 }));

/** Which heroes hold the look of it now. `to` says only who got it first. */
export const heldBy = (record, heroes) => (heroes || []).flatMap((h) => holding(record, h)
  .map((x) => ({ characterId: h.id, name: h.name, ...x })));
/** And which party chests. */
export const chestsWith = (record, chests) => (chests || []).flatMap((c) => holding(record, c).map((x) => ({ chestId: c.id, ...x })));

/** The newest line of the Story that sold the look of it: { price, day, vendor }, or null. */
export function soldAs(record, events) {
  const said = record?.veil && (events || []).filter((e) => e.type === 'sale' && e.payload?.veil === record.veil).at(-1)?.payload;
  return said ? { price: said.price ?? null, day: dayOf(said.day), vendor: said.vendor ?? null } : null;
}

/** Whose pack could not be read, by name. A list that did not load is null, and counts as one. */
export const unreadOf = (heroes, chests) => [
  ...(heroes ? heroes.filter((h) => h?._error).map((h) => h.name || h.id) : ['the heroes']),
  ...(chests ? chests.filter((c) => c?._error).map(() => 'the party chest') : ['the party chests'])];

/**
 * How many still hold it. While somebody could not be read there is no
 * `held`: nobody has looked everywhere, and that is not 0.
 */
export function countHeld(record, heroes, chests) {
  const unread = unreadOf(heroes, chests);
  return unread.length ? { unread } : { held: heldBy(record, heroes).length + chestsWith(record, chests).length, unread };
}

/** One hero, told what it is: each look they hold turns into the thing. `said` is how many did. */
export function sayTo(record, hero, campaign) {
  const { character, said } = sayWhatItIs(hero, record);
  return { hero: character, said: said.length, event: said.length ? itemKnownEvent(hero.id, record, dated(campaign)) : null };
}

/**
 * A thing out of the drawer as the last row of a shop that is not open yet.
 * `drawn` on the draft says which row is which record. The key of the row says
 * nothing of either: it is drawn as every key is, and ends in one word for all.
 * Refused, the very same draft.
 */
export function putOnShelf(draft, record, { priceCp, qty } = {}) {
  const there = new Set((draft?.stock || []).map((row) => row.key));
  const on = Object.entries(draft?.drawn || {}).some(([key, id]) => id === record?.id && there.has(key));
  if (record?.state !== 'waiting' || on || !whole(priceCp, 1) || !whole(qty, 1, 99)) return draft;
  const { thing } = record;
  // A DM's own thing has its words and its rules in no book. Said to be one, they stay on the row.
  const own = !thing.made && (thing.text || thing.effects?.length);
  const next = editShelf(draft, { op: 'add', item: { ...structuredClone(thing), id: 'thing', ...(own ? { custom: true } : {}) }, priceCp, qty });
  return next === draft ? draft : { ...next, drawn: { ...draft.drawn, [next.stock.at(-1).key]: record.id } };
}

/** The shop as it is opened, with nothing on it of how the desk stocked it; and which rows came out of the drawer. */
export function openDraft(draft) {
  const { holdBack, drawn = {}, ...shop } = draft;
  return { shop, drawn: shop.stock.filter((row) => Object.hasOwn(drawn, row.key)).map((row) => ({ key: row.key, recordId: drawn[row.key] })) };
}
