/**
 * Use and Drink: what stands beside a carried thing that has charges, or that
 * one use uses up.
 *
 * The counting is core/charges.js. This file asks the questions (how many
 * charges, and whether to spend the last one of a wand that may crumble),
 * saves the hero, and then tells the Story, as a purchase does.
 *
 * The count turns with the campaign's day. The campaign is asked for the first
 * time a pack holds something to use, and again whenever it changes, so a wand
 * fills up on the screen when the DM turns the day.
 */

import { changeRecord } from '../../core/db.js';
import { el, getState, setState, toast } from '../../core/store.js';
import { logAfter } from '../../core/events.js';
import { activeCampaign, readCampaigns } from '../../core/campaign.js';
import {
  chargeSpec, chargesNow, consumable, dayOf, drink, itemUsedEvent, recounted, spend,
} from '../../core/charges.js';
import { needsAttunement } from '../../core/items.js';
import * as live from '../../core/live.js';
import { saveCharacter, saveWorked } from '../../app.js';
import { actionSheet, askSheet } from '../../ui/kit.js';
import { oneAtATime } from '../../ui/taps.js';
import { heal, healWho } from './heal.js';

let campaign = null;
let known = false;        // the campaign has answered, if only to say there is none
let reading = null;
let asked = 0;            // reads begun, and the newest that has answered: an older answer changes nothing
let heard = 0;
let following = false;
const keeping = new Set();  // the counts being put on today's day, so one is saved once
let redraw = null;        // draws the sheet again: whatever the last row was given

/** Rows of ours on the screen, or what is being made. None means nothing here goes by the day. */
const shown = () => Boolean(document.querySelector('.item-use, .making'));

/**
 * Asked of the server and not of listCampaigns(), which answers a lost read
 * with an empty list. "None" would then be day 0, and a use saved on day 0 has
 * every dawn of the campaign to come. Resolves true if this very read worked:
 * `known` only says that one did, once.
 */
function read() {
  asked += 1;
  const nth = asked;
  const mine = Promise.resolve().then(readCampaigns).then(activeCampaign).then((c) => {
    if (nth < heard) return true;
    heard = nth;
    const turned = !known || (c?.id ?? null) !== (campaign?.id ?? null)
      || (c?.day ?? null) !== (campaign?.day ?? null);
    campaign = c;
    known = true;
    if (turned && shown()) redraw?.();
    return true;
  }).catch(() => {
    // What was known stands, and the next draw or press asks again.
    if (reading === mine) reading = null;
    return false;
  });
  reading = mine;
  return reading;
}

/** Asked for once, and then again each time the DM changes it. */
function follow() {
  if (!following) {
    following = true;
    live.subscribe(['campaigns'], () => { read(); });
  }
  return reading || read();
}

/**
 * Is the day known? If not, nothing is used: it would be written on a day that
 * is a guess. `now` asks afresh: a phone that slept through a dawn holds a day
 * that is over, and a count written on it would fill again at the next look.
 */
export async function dayIsKnown({ now = false } = {}) {
  follow();
  const sure = now ? await read() : (await reading, known);
  if (!sure) toast('The campaign could not be read, so the day is not known. Try again', 'warn');
  return sure;
}

/**
 * The day this hero is on, as { campaignId, day }: the campaign's, or with no
 * campaign their long rests. Null until the campaign has answered: a day that
 * is a guess is not given out. `again` draws the sheet again when it has.
 */
export function today(hero, again = null) {
  if (again) redraw = again;
  follow();
  return known ? { campaignId: campaign?.id ?? null, day: dayOf(campaign, hero) } : null;
}

function recount(it, hero) {
  // With no campaign: whose nights it counted, if somebody handed it over.
  const from = !campaign && it.charges?.hero && getState().characters?.find((c) => c.id === it.charges.hero);
  return recounted(it, dayOf(campaign, hero), campaign?.id ?? null,
    { heroId: hero?.id ?? null, gone: from ? dayOf(null, from) : null });
}

/**
 * Save a count that stood on a day that will not come, on today's. It has to be
 * kept, or every later day would start it again and no dawn would ever count.
 * The day is asked for again first: the count may be right and this screen
 * behind, as a phone is that has just woken.
 * Nobody asked for this save, so one that is refused is not spoken of.
 */
async function keepCount(it) {
  const id = getState().character?.id;
  const key = `${id}/${it.id}`;
  if (!id || keeping.has(key)) return;
  keeping.add(key);
  try {
    if (!await read()) return;
    const hero = getState().character;
    const mine = hero?.id === id && (hero.inventory || []).find((x) => x.id === it.id);
    if (!mine || recount(mine, hero) === mine) return;
    const next = await changeRecord('characters', hero, (c) => ({ ...c,
      inventory: (c.inventory || []).map((x) => (x.id === it.id ? recount(x, c) : x)) }));
    if (getState().character?.id === next.id) setState({ character: next });
  } catch { /* the next draw asks again */ } finally { keeping.delete(key); }
}

const plural = (n) => (n === 1 ? '1 charge' : `${n} charges`);
const drunk = (name) => /^(potion|elixir|philter)\b/i.test(name);
const back = (spec) => (spec.regain === 'all' ? `All back at ${spec.when}` : `${spec.regain} back at ${spec.when}`);

/** A save the server refused has been said already. Anything else is a fault. */
async function save(patch, how) {
  try { return await saveCharacter(patch, how); } catch (err) {
    if (err.told) return null;
    throw err;
  }
}

async function useCharges(it) {
  if (!await dayIsKnown({ now: true })) return;
  const spec = chargeSpec(it);
  const hero = getState().character;
  const mine = (hero?.inventory || []).find((x) => x.id === it.id);
  if (!spec || !mine) return;
  const { left } = chargesNow(recount(mine, hero), spec, dayOf(campaign, hero));
  if (!left) { toast(`${it.name} has no charges until ${spec.when}`, 'warn'); redraw?.(); return; }

  const most = Math.min(spec.most || 1, left);
  let n = 1;
  if (most > 1) {
    n = await actionSheet({
      title: `How many charges of ${it.name}?`,
      actions: Array.from({ length: most }, (_, i) => ({ id: i + 1, label: plural(i + 1) })),
    });
    if (!n) return;
  }
  // The book's own words, before the charge is gone and not after.
  if (n === left && spec.last) {
    const sure = await askSheet(`Spend the last charge of ${it.name}?`, (done) => [
      el('p', { class: 'use-last' }, spec.last),
      el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(true) },
        n === 1 ? 'Spend the last charge' : `Spend the last ${n} charges`),
    ]);
    if (!sure) return;
  }

  let res = null;
  let day = 0;
  const saved = await save((c) => {
    const i = (c.inventory || []).findIndex((x) => x.id === it.id);
    if (i < 0) { res = null; return c; }
    day = dayOf(campaign, c);
    const now = c.inventory[i];
    // As it is now: the day may have turned, or another hand may have used it.
    res = needsAttunement(now) && !now.attuned ? { ok: false, reason: 'not attuned' }
      : spend(recount(now, c), spec, day, n, campaign?.id ?? null, c.id);
    if (res.ok) c.inventory[i] = res.item;
    return c;
  });
  if (!saved || !res) return;
  if (!res.ok) {
    toast(res.reason === 'not attuned' ? `Attune to ${it.name} to use it`
      : res.reason === 'empty' ? `${it.name} has only ${plural(res.left)} left`
      : `${it.name} gives no more than ${plural(spec.most || 1)} at once`, 'warn');
    redraw?.();
    return;
  }
  await tell(itemUsedEvent(saved, it, day, { charges: n, left: res.left }));
  toast(res.left ? `Used ${it.name}: ${plural(res.left)} left`
    : `Used ${it.name}: no charges left${spec.last && /roll 1d20/i.test(spec.last) ? '. Now roll the d20' : ''}`, 'ok');
  redraw?.();
}

/** Written in the Story as the builder has it. */
const tell = ({ type, payload, characterId }) => logAfter(type, payload, { characterId });

/** A healing potion into somebody else: who, then it is opened and rolled, and they have it. */
async function pour(it) {
  const whom = await healWho(it.name, { says: 'Given to somebody else within reach, as a Bonus Action.', alone: null });
  if (!whom?.to || !await dayIsKnown()) return;
  let res = null;
  let day = 0;
  const saved = await save((c) => {
    day = dayOf(campaign, c);
    res = drink(c, it.id, { maxHp: 0 });          // rolled, and none of it for whoever holds it
    return res.character;
  });
  if (!saved || !res?.ok) return;
  await tell(itemUsedEvent(saved, it, day, res));
  if (res.roll) await heal(whom.to, res.roll.total, res.name);
  redraw?.();
}

async function useUp(it) {
  if (!await dayIsKnown()) return;
  let res = null;
  let day = 0;
  // The maximum is of the hero this is saved on: a curse this phone has not heard of may have lowered it.
  const saved = await saveWorked((c, d) => {
    day = dayOf(campaign, c);
    res = drink(c, it.id, { maxHp: d.hp.max });
    Object.assign(c, res.character);
  }, { sure: ['hp', 'effects'] });
  if (!saved || !res?.ok) return;
  await tell(itemUsedEvent(saved, it, day, res));
  // Healing is healing however it came: the charts and the deeds read this line.
  if (res.healed > 0) {
    await tell({ type: 'healed', characterId: saved.id, payload: { target: saved.name, amount: res.healed } });
  }
  const did = drunk(res.name) ? 'Drank' : 'Used';
  const { harm } = consumable(it) || {};
  if (harm) toast(`${did} ${res.name}. It harms you: ${harm}`, 'bad');
  else toast(res.roll
    ? `${did} ${res.name}: ${res.roll.expr} came to ${res.roll.total}, ${res.healed} hit ${res.healed === 1 ? 'point' : 'points'} back`
    : `${did} ${res.name}. Its words say what it does`, 'ok');
  redraw?.();
}

/**
 * What a pack row shows for using the thing, or null: it is not something used.
 * `again` draws the sheet again after a use.
 */
export function useRow(it, d, again = null) {
  const spec = chargeSpec(it);
  const once = spec ? null : consumable(it);
  if (!spec && !once) return null;
  if (again) redraw = again;
  follow();
  // A thumb that bounces is one use, not two.
  const press = (fn) => () => oneAtATime(`use:${it.id}`, fn)
    .catch((err) => toast(String(err.message || err), 'bad'));

  if (once) {
    const word = drunk(it.name) ? 'Drink' : 'Use';
    return el('span', { class: 'item-use' },
      once.heal ? el('span', { class: 'item-charges' }, `Heals ${once.heal}`) : null,
      el('button', { type: 'button', class: 'act small', 'aria-label': `${word} ${it.name}`,
        onClick: press(() => useUp(it)) }, word),
      once.heal ? el('button', { type: 'button', class: 'act ghost small', 'aria-label': `Give ${it.name} to somebody to drink`,
        onClick: press(() => pour(it)) }, 'Give to\u2026') : null);
  }

  // Until the campaign has said what day it is, a count would be a guess.
  if (!known) return el('span', { class: 'item-use', hidden: true });
  const hero = getState().character || d;
  const mine = recount(it, hero);
  if (mine !== it) keepCount(it);
  const now = chargesNow(mine, spec, dayOf(campaign, hero));
  const waits = needsAttunement(it) && !it.attuned;
  return el('span', { class: 'item-use' },
    el('span', { class: `item-charges${now.left ? '' : ' is-out'}` },
      now.left ? `${now.left} of ${plural(now.max)}` : `No charges until ${spec.when}`,
      el('small', {}, waits ? 'Attune to use it' : back(spec))),
    el('button', { type: 'button', class: 'act small', 'aria-label': `Use ${it.name}`,
      disabled: waits || !now.left, onClick: press(() => useCharges(it)) }, 'Use'));
}
