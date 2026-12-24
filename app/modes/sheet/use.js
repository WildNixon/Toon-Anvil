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

import { el, getState, toast } from '../../core/store.js';
import { logAfter } from '../../core/events.js';
import { activeCampaign } from '../../core/campaign.js';
import {
  chargeSpec, chargesNow, consumable, dayOf, drink, spend,
} from '../../core/charges.js';
import { slug } from '../../core/rules2024.js';
import * as live from '../../core/live.js';
import { saveCharacter } from '../../app.js';
import { actionSheet, askSheet } from '../../ui/kit.js';
import { oneAtATime } from './extras.js';

let campaign = null;
let known = false;        // the campaign has answered, if only to say there is none
let reading = null;
let redraw = null;        // draws the sheet again: whatever the last row was given

/** Rows of ours on the screen. None means the pack is not what is being looked at. */
const shown = () => Boolean(document.querySelector('.item-use'));

function read() {
  reading = activeCampaign().catch(() => null).then((c) => {
    const moved = !known || (c?.id ?? null) !== (campaign?.id ?? null)
      || (c?.day ?? null) !== (campaign?.day ?? null);
    campaign = c;
    known = true;
    if (moved && shown()) redraw?.();
  });
  return reading;
}

/** Asked for once, and then again each time the DM changes it. */
function follow() {
  if (reading) return reading;
  live.subscribe(['campaigns'], () => { read(); });
  return read();
}

const plural = (n) => (n === 1 ? '1 charge' : `${n} charges`);
const drunk = (name) => /^(potion|elixir|philter)\b/i.test(name);
const back = (spec) => (spec.regain === 'all' ? `All back at ${spec.when}` : `${spec.regain} back at ${spec.when}`);

/** A save the server refused has been said already. Anything else is a fault. */
async function save(patch) {
  try { return await saveCharacter(patch); } catch (err) {
    if (err.told) return null;
    throw err;
  }
}

async function useCharges(it) {
  await follow();
  const spec = chargeSpec(it);
  const hero = getState().character;
  const mine = (hero?.inventory || []).find((x) => x.id === it.id);
  if (!spec || !mine) return;
  const { left } = chargesNow(mine, spec, dayOf(campaign, hero));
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
    // As it is now: the day may have turned, or another hand may have used it.
    res = spend(c.inventory[i], spec, day, n);
    if (res.ok) c.inventory[i] = res.item;
    return c;
  });
  if (!saved || !res) return;
  if (!res.ok) {
    toast(res.reason === 'empty' ? `${it.name} has only ${plural(res.left)} left`
      : `${it.name} gives no more than ${plural(spec.most || 1)} at once`, 'warn');
    redraw?.();
    return;
  }
  await logAfter('item_used', {
    item: it.name, itemKey: slug(it.magic || it.name), day, charges: n, left: res.left,
  });
  toast(res.left ? `Used ${it.name}: ${plural(res.left)} left`
    : `Used ${it.name}: no charges left${spec.last && /roll 1d20/i.test(spec.last) ? '. Now roll the d20' : ''}`, 'ok');
  redraw?.();
}

async function useUp(it) {
  await follow();
  let res = null;
  let day = 0;
  const saved = await save((c) => {
    day = dayOf(campaign, c);
    res = drink(c, it.id, { maxHp: getState().derived?.hp?.max ?? c.hp?.max });
    return res.character;
  });
  if (!saved || !res?.ok) return;
  await logAfter('item_used', {
    item: res.name, itemKey: slug(it.magic || it.name), day, usedUp: true,
    ...(res.roll ? { roll: res.roll, healed: res.healed } : {}),
  });
  const did = drunk(res.name) ? 'Drank' : 'Used';
  toast(res.roll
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
        onClick: press(() => useUp(it)) }, word));
  }

  // Until the campaign has said what day it is, a count would be a guess.
  if (!known) return el('span', { class: 'item-use', hidden: true });
  const now = chargesNow(it, spec, dayOf(campaign, getState().character || d));
  return el('span', { class: 'item-use' },
    el('span', { class: `item-charges${now.left ? '' : ' is-out'}` },
      now.left ? `${now.left} of ${plural(now.max)}` : `No charges until ${spec.when}`,
      el('small', {}, back(spec))),
    el('button', { type: 'button', class: 'act small', 'aria-label': `Use ${it.name}`,
      disabled: !now.left, onClick: press(() => useCharges(it)) }, 'Use'));
}
