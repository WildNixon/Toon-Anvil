/**
 * The shops the DM has opened. Every player's Market shows them, with the
 * same shelves, and what one player buys is gone for the others.
 */

import { el, keeping, toast } from '../../core/store.js';
import { changeRecord, db } from '../../core/db.js';
import { wholeLog } from '../../core/events.js';
import { activeCampaign, priceModFor } from '../../core/campaign.js';
import { field } from '../../ui/kit.js';
import {
  HAGGLE_MOST, HAGGLE_TRIES, REPUTE_MAX, REPUTE_MIN, asPrice, clampRepute, haggleRules, repute, unitPrice,
} from '../shop/pricing.js';
import {
  SHOP_TYPES, SETTLEMENT, loadCatalog, makeShop, standing, standingOf, shopsOf,
} from '../shop/stock.js';
import { aboutItem } from '../shop/describe.js';
import { smithy } from '../shop/magic.js';

let draft = null;
let shops = [];
let events = [];
let heroes = [];
let campaign = null;
let books = null;
let hung = null;
const shown = { type: 'general', size: 'town' };

const factionOf = (shop) => (campaign?.factions || []).find((f) => f.id === shop.factionId) || null;

export async function readShops() {
  campaign = await activeCampaign();
  const [all, log, people] = await Promise.all([
    db.list('shops'), wholeLog(), db.list('characters').catch(() => [])]);
  heroes = people;
  if (!books) books = await smithy().catch(() => null);
  // A shop that follows a faction stands where the faction stands. The
  // number is kept on the shop too, so a phone that may not read the faction
  // still reads the price.
  const mine = shopsOf(all, campaign);
  shops = await Promise.all(mine.map(async (shop) => {
    const f = (campaign?.factions || []).find((x) => x.id === shop.factionId);
    if (!f || clampRepute(f.standing) === standingOf(shop)) return shop;
    return changeRecord('shops', shop, (s) => ({ ...s, standing: clampRepute(f.standing) })).catch(() => shop);
  }));
  events = log;
}

const KINDS = { weapon: 'Weapon', armor: 'Armour', gear: 'Gear', magic: 'Magic' };

/** The shelf as the DM reads it: what each thing is, its book price, and what is asked. */
function shelves(shop) {
  const { left } = standing(shop, events);
  const regard = standingOf(shop);
  const wrap = el('div', { class: 'scroll-x' });
  const table = el('table', { class: 'shop-shelf' });
  table.append(el('tr', {}, el('th', { scope: 'col' }, 'Item'), el('th', { scope: 'col' }, 'Kind'),
    el('th', { scope: 'col' }, 'Book price'), el('th', { scope: 'col' }, 'Asked'), el('th', { scope: 'col' }, 'Left')));
  for (const item of shop.stock) {
    const asked = unitPrice(item.priceCp, 0, priceModFor(campaign), regard);
    table.append(el('tr', {},
      el('td', {}, el('strong', {}, item.name),
        item.reserve ? el('small', { class: 'shelf-kept' }, 'Kept for friends') : null,
        aboutItem(`shelf:${shop.id}:${item.key}`, item, books)),
      el('td', {}, [KINDS[item.kind] || item.kind, item.rarity || (item.kind === 'magic' ? 'no rarity' : null)]
        .filter(Boolean).join(', ')),
      el('td', { class: 'mono' }, item.costCp ? asPrice(item.costCp) : 'none'),
      el('td', { class: 'mono' }, asPrice(asked)),
      el('td', { class: 'mono' }, String(left[item.key]))));
  }
  wrap.append(table);
  return wrap;
}

/** Why the price asked is not the price written: the region, and the regard. */
function whyAsked(shop) {
  const mod = priceModFor(campaign);
  const step = repute(standingOf(shop));
  const parts = [mod !== 1 ? `the region's prices are ×${mod}` : null,
    step.mod !== 1 ? `${step.label.toLowerCase()} regard makes it ×${step.mod}` : null].filter(Boolean);
  return el('p', { class: 'muted', style: 'font-size:14px' },
    'Book price is what the rules say it is worth. Asked is what a player pays before haggling: '
    + `this keeper's own price${parts.length ? `, and ${parts.join(', and ')}` : ''}.`);
}

/**
 * What the DM decides about one shop: how it regards the party, and how far
 * a player may haggle. `change(fn)` keeps it: at once for an open shop, in
 * the draft for one not open yet.
 */
function rulesOf(shop, change) {
  const regard = standingOf(shop);
  const step = repute(regard);
  const rules = haggleRules(shop);
  const follows = factionOf(shop);
  // Kept when the box is left as well as when it changes: a box drawn again
  // while it was typed in holds the typed number and has no change to tell of.
  const num = (label, value, lo, hi, set, more = {}) => {
    const keep = (e) => {
      const empty = e.target.value === '';
      const typed = empty ? value : Math.min(hi, Math.max(lo, Math.round(Number(e.target.value)) || 0));
      // The box says what was kept: 50 typed where 30 is the most reads 30,
      // and is not taken for something still to be saved when drawn again.
      e.target.value = String(typed);
      e.target.defaultValue = String(typed);
      if (typed !== value) change((s) => set(s, typed));
    };
    return el('input', { type: 'number', min: String(lo), max: String(hi), step: '1', value: String(value),
      'aria-label': label, 'data-keep': `shop-rule:${shop.id}:${label}`, ...more, onChange: keep, onBlur: keep });
  };
  const box = el('div', { class: 'shop-rules', 'data-rules': shop.id });

  const factions = campaign?.factions || [];
  box.append(el('div', { class: 'shop-rule' },
    field('Regard for the party', num('Regard for the party', regard, REPUTE_MIN, REPUTE_MAX,
      (s, v) => ({ ...s, standing: v }), follows ? { disabled: true } : {})),
    factions.length ? field('Follows a faction', el('select', {
      'aria-label': 'Follows a faction',
      onChange: (e) => change((s) => {
        const f = factions.find((x) => x.id === e.target.value);
        return { ...s, factionId: f ? f.id : null, standing: f ? clampRepute(f.standing) : standingOf(s) };
      }),
    }, el('option', { value: '', selected: !follows }, 'None: its own regard'),
    ...factions.map((f) => el('option', { value: f.id, selected: follows?.id === f.id }, f.name)))) : null,
    el('p', { class: 'shop-says', 'data-repute': step.id },
      el('strong', {}, step.label), `: ${shop.vendor || 'the keeper'} ${step.says}.`,
      follows ? ` It moves with ${follows.name}'s standing.` : ` From ${REPUTE_MIN} to ${REPUTE_MAX}.`)));

  box.append(el('div', { class: 'shop-rule' },
    el('label', { class: 'check' }, el('input', {
      type: 'checkbox', checked: rules.on, 'aria-label': 'Players may haggle here',
      onChange: (e) => change((s) => ({ ...s, haggle: { ...haggleRules(s), on: e.target.checked } })),
    }), ' Players may haggle here'),
    rules.on ? field('Tries for each hero, a day', num('Tries for each hero, a day', rules.tries, 1, HAGGLE_TRIES,
      (s, v) => ({ ...s, haggle: { ...haggleRules(s), tries: v } }))) : null,
    rules.on ? field('Most off, in percent', num('Most off, in percent', rules.most, 0, HAGGLE_MOST,
      (s, v) => ({ ...s, haggle: { ...haggleRules(s), most: v } }))) : null,
    el('p', { class: 'shop-says' }, !rules.on ? 'The price asked is the price.'
      : !step.haggles ? `As things stand nobody haggles here: ${step.label.toLowerCase()} regard.`
        : `A win takes 5% or more off, a loss puts 5% on. Nobody gets past ${rules.most}% off.`)));
  return box;
}

/** What each hero's haggling has come to here, for the DM who was not watching. */
function haggledHere(shop) {
  const who = [...new Set(events.filter((e) => e.type === 'haggle' && e.payload?.shopId === shop.id)
    .map((e) => e.characterId))];
  if (!who.length) return null;
  const rules = haggleRules(shop);
  return el('ul', { class: 'shop-haggled' }, who.map((id) => {
    const { attitude, tried } = standing(shop, events, id, campaign?.day ?? null);
    const name = heroes.find((h) => h.id === id)?.name || 'Somebody';
    return el('li', {}, `${name}: ${attitude > 0 ? `${attitude}% off` : attitude < 0 ? `${-attitude}% dearer` : 'the price asked'}`
      + `, ${Math.min(tried, rules.tries)} of ${rules.tries} tries today`);
  }));
}

export function shopsPanel(draw) {
  const panel = el('div', { class: 'panel rivets' });
  // Drawn again, a fold the DM opened stays open and a box keeps what is in it.
  // A save that lands after the panel was drawn again still knows where it hangs.
  const redraw = () => {
    hung = panel.parentNode || hung;
    return hung?.isConnected ? keeping(hung, draw) : draw();
  };
  panel.append(el('span', { class: 'lvl' }, 'Shops'));
  panel.append(el('h3', {}, 'Open a shop for the party'));
  panel.append(el('p', { class: 'muted', style: 'font-size:14px' },
    'An open shop stands in every player\'s Market. What one of them buys is gone '
    + 'for the others.'));
  const pick = (key, from) => el('select', {
    'aria-label': key === 'type' ? 'Shop type' : 'Settlement',
    onChange: (e) => { shown[key] = e.target.value; },
  }, ...Object.entries(from).map(([k, v]) => el('option',
    { value: k, selected: k === shown[key] }, v.label)));
  panel.append(el('div', { style: 'display:flex;gap:12px;align-items:end;flex-wrap:wrap' },
    field('Shop type', pick('type', SHOP_TYPES)),
    field('Settlement', pick('size', SETTLEMENT)),
    el('button', {
      class: draft ? 'act ghost' : 'act',
      onClick: async () => {
        draft = makeShop(await loadCatalog(), shown.type, shown.size,
          { campaignId: campaign?.id || null });
        redraw();
      },
    }, draft ? 'Try another' : 'Stock a shop')));

  if (draft) {
    const name = el('input', { type: 'text', value: draft.name, 'aria-label': 'Shop name' });
    panel.append(el('div', { style: 'margin-top:14px' }, field('Shop name', name)));
    panel.append(el('div', { class: 'btnrow', style: 'margin:10px 0' },
      el('button', {
        class: 'act',
        onClick: async () => {
          const shop = { ...draft, name: name.value.trim() || draft.name };
          try { await db.put('shops', shop); } catch (err) {
            toast(String(err.message || err), 'bad'); return;
          }
          draft = null;
          await readShops();
          toast(`${shop.name} is open`, 'ok');
          redraw();
        },
      }, 'Open this shop')));
    panel.append(rulesOf(draft, (fn) => { draft = fn(draft); redraw(); }));
    panel.append(whyAsked(draft));
    panel.append(shelves(draft));
  }

  for (const shop of shops) {
    const fold = el('details', { style: 'margin-top:14px', 'data-shop': shop.id });
    fold.setAttribute('data-keep', `shop-fold:${shop.id}`); fold.setAttribute('data-opened', 'false');
    fold.append(el('summary', { style: 'cursor:pointer;font-weight:600' }, shop.name));
    fold.append(rulesOf(shop, async (fn) => {
      try { await changeRecord('shops', shop, fn); } catch (err) {
        toast(String(err.message || err), 'bad'); return;
      }
      await readShops();
      redraw();
    }));
    fold.append(haggledHere(shop) || '');
    fold.append(whyAsked(shop));
    fold.append(shelves(shop));
    let sure = false;
    fold.append(el('button', {
      class: 'act ghost small', style: 'margin-top:8px',
      onClick: async (e) => {
        if (!sure) { sure = true; e.target.textContent = 'Close it for good?'; return; }
        await db.del('shops', shop.id);
        await readShops();
        toast(`${shop.name} has closed`, 'ok');
        redraw();
      },
    }, 'Close this shop'));
    panel.append(fold);
  }
  return panel;
}
