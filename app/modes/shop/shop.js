/**
 * Shop mode - buying, selling, and where the money went.
 *
 * Every transaction is an event, so the Chronicle can tell your DM that you
 * spent 340 GP on rope and antitoxin and none on armour.
 */

import { getState, el, keeping, sign, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import { log, wholeLog } from '../../core/events.js';
import { d20, fmt } from '../../core/dice.js';
import { fromCopper, toCopper, COIN_CP } from '../../core/rules2024.js';
import { saveCharacter, go } from '../../app.js';
import { unitPrice, sellBack } from './pricing.js';
import {
  SHOP_TYPES, SETTLEMENT, carry, loadCatalog, makeShop, shopsOf, standing,
} from './stock.js';
import * as session from '../../core/session.js';
import {
  activeCampaign, currentRegion, priceModFor, stampDay,
} from '../../core/campaign.js';
import { weatherFor } from '../../core/weather.js';
import { dataFile } from '../../core/db.js';
import * as live from '../../core/live.js';

export const title = 'Market';

let container = null;
let shop = null;
let kept = [];
let events = [];
let catalog = null;
let campaign = null;
let dmTables = null;
let unsubscribe = null;

export async function render(root) {
  container = root;
  catalog = await loadCatalog();
  campaign = await activeCampaign();
  await readShops();
  if (!dmTables) dmTables = await dataFile('dm-tables.json', null);
  draw();

  // The DM's Deck turns a region's price dial or moves the party, or the DM
  // accepts a new magic item; an open Market must feel it without a reload.
  // The shop already on screen keeps its stock: new goods come with a new one.
  if (unsubscribe) unsubscribe();
  unsubscribe = live.subscribe(['campaigns', 'custom-items', 'shops', 'events'], async ({ changes, gap }) => {
    if (container.dataset.rendered !== 'shop') {
      unsubscribe?.(); unsubscribe = null; return;
    }
    if (gap || changes.some((c) => c.kind === 'custom-items')) catalog = await loadCatalog();
    if (!gap && !changes.some((c) => ['campaigns', 'shops', 'events'].includes(c.kind))) return;
    const before = onShow();
    const world = gap || changes.some((c) => c.kind === 'campaigns');
    if (world) campaign = await activeCampaign();
    await readShops();
    // Every die anybody rolls is an event. Only a sale here changes this screen.
    if (!world && onShow() === before) return;
    if (container.dataset.rendered === 'shop') keeping(container, draw);
  });
}

/** A kept shop that has gone, or is another campaign's, leaves the counter. */
async function readShops() {
  const was = kept.some((s) => s.id === shop?.id);
  const [all, log_] = await Promise.all([
    db.list('shops').catch(() => null), wholeLog().catch(() => events)]);
  events = log_;
  if (!all) return;
  kept = shopsOf(all, campaign);
  if (was) shop = kept.find((s) => s.id === shop.id) || null;
}

const counter = () => standing(shop, events, getState().characterId);
const onShow = () => JSON.stringify([kept.map((s) => [s.id, s.name]), shop && counter()]);

function draw() {
  container.innerHTML = '';
  const strip = regionStrip();
  if (strip) container.append(strip);
  const open = keptPanel();
  if (open) container.append(open);
  container.append(generatorPanel());
  if (shop) container.append(stockPanel());
  container.append(pursePanel());
}

/**
 * Where the party stands, and what that does to prices - the campaign's
 * world reaching the player's counter. In-world facts only: the day, the
 * sky, the multiplier. Nothing here is a control.
 */
function regionStrip() {
  const region = currentRegion(campaign);
  if (!campaign || !region) return null;
  const mod = priceModFor(campaign);
  const sky = weatherFor(dmTables,
    { seed: campaign.seed, day: campaign.day, region });
  const strip = el('div', { class: 'strip' });
  strip.append(el('span', { class: 'grow' },
    `Prices in ${region.name}: ×${mod}` + (sky
      ? ` — day ${campaign.day}, ${sky.summary.toLowerCase()}`
      : ` — day ${campaign.day}`)));
  return strip;
}

/* ------------------------------------------------------------------ */

function generatorPanel() {
  const panel = el('div', { class: 'panel rivets accent' });
  panel.append(el('span', { class: 'lvl accent' }, 'Market'));
  panel.append(el('h3', {}, shop ? shop.name : 'Generate a shop'));

  const row = el('div', {
    style: 'display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px',
  });
  const type = el('select', {});
  for (const [k, v] of Object.entries(SHOP_TYPES)) {
    type.append(el('option', { value: k }, v.label));
  }
  const size = el('select', {});
  for (const [k, v] of Object.entries(SETTLEMENT)) {
    size.append(el('option', { value: k, selected: k === 'town' }, v.label));
  }
  row.append(wrap('Shop type', type), wrap('Settlement', size));
  panel.append(row);

  panel.append(el('div', { class: 'btnrow', style: 'margin-top:12px' },
    el('button', {
      class: 'act', onClick: () => { generate(type.value, size.value); },
    }, 'Generate stock')));
  return panel;
}

function wrap(label, control) {
  const d = el('div');
  d.append(el('label', { class: 'field' }, label));
  d.append(control);
  return d;
}

function generate(typeKey, sizeKey) {
  shop = makeShop(catalog, typeKey, sizeKey, { campaignId: campaign?.id || null });
  toast(`${shop.name} - ${shop.stock.length} items in stock`);
  draw();
}

/** The shops that are written down: the DM's at a table, your own alone. */
function keptPanel() {
  if (!kept.length) return null;
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Open shops'));
  panel.append(el('div', { class: 'btnrow' }, ...kept.map((s) => el('button', {
    class: `act small${shop?.id === s.id ? '' : ' ghost'}`,
    'aria-pressed': String(shop?.id === s.id),
    onClick: () => { shop = s; draw(); },
  }, s.name))));
  return panel;
}

async function keepShop() {
  try { await db.put('shops', shop); } catch (err) {
    toast(String(err.message || err), 'bad'); return;
  }
  await readShops();
  toast(`${shop.name} will be here next time`, 'ok');
  draw();
}

async function closeShop() {
  await db.del('shops', shop.id);
  toast(`${shop.name} has closed`, 'ok');
  shop = null;
  await readShops();
  draw();
}

/* ------------------------------------------------------------------ */

function stockPanel() {
  const { derived } = getState();
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Stock'));
  const { left, attitude } = counter();

  const head = el('div', { class: 'btnrow', style: 'margin-bottom:12px' });
  head.append(el('button', { class: 'act ghost small', onClick: haggle }, 'Haggle'));
  if (attitude) {
    head.append(el('span', { class: `chip ${attitude > 0 ? 'ok' : 'bad'}` },
      `${attitude > 0 ? 'Discount' : 'Markup'} ${Math.abs(attitude)}%`));
  }
  const mine = !session.isOpen() || session.isDm();
  const isKept = kept.some((s) => s.id === shop.id);
  if (mine) {
    head.append(el('button', {
      class: 'act ghost small', onClick: isKept ? closeShop : keepShop,
    }, isKept ? 'Close this shop' : 'Keep this shop'));
  }
  panel.append(head);
  if (!mine && !isKept) {
    panel.append(el('p', { class: 'muted', style: 'font-size:13px' },
      'This shop is on your screen only. The DM can open one for everybody.'));
  }

  const wrapEl = el('div', { class: 'scroll-x' });
  const table = el('table');
  table.innerHTML = '<tr><th>Item</th><th>Kind</th><th>Price</th><th>Qty</th><th></th></tr>';
  for (const item of shop.stock) {
    const price = unitPrice(item.priceCp, attitude, priceModFor(campaign));
    const canAfford = derived ? derived.copper >= price : false;
    const tr = el('tr');
    tr.append(el('td', {}, item.name));
    tr.append(el('td', { class: 'muted', style: 'font-size:13px' }, item.kind));
    tr.append(el('td', { class: 'mono' }, fromCopper(price)));
    tr.append(el('td', { class: 'mono' }, String(left[item.key])));
    const cell = el('td');
    cell.append(el('button', {
      class: `act small ${canAfford ? '' : 'ghost'}`,
      disabled: !derived || left[item.key] <= 0,
      title: left[item.key] <= 0 ? 'Sold out' : canAfford ? '' : 'Not enough coin',
      onClick: () => buy(item, price),
    }, 'Buy'));
    tr.append(cell);
    table.append(tr);
  }
  wrapEl.append(table);
  panel.append(wrapEl);
  return panel;
}

async function haggle() {
  const { derived } = getState();
  if (!derived) return toast('Select a character first', 'bad');
  const mod = derived.skills.persuasion.mod;
  const r = d20({ mod });
  const dc = 12 + Math.floor(Math.random() * 5);
  const won = r.total >= dc;
  const now = counter().attitude;
  const attitude = won ? Math.min(20, now + 5 + Math.floor(r.nat / 5)) : Math.max(-15, now - 5);
  await log('haggle', {
    vendor: shop.name, shopId: shop.id, roll: r.total, dc, success: won, attitude,
  });
  events = await wholeLog();
  toast(`Persuasion ${fmt(r)} vs DC ${dc} - ${won ? 'they soften' : 'they bristle'}`,
    won ? 'ok' : 'bad');
  draw();
  return null;
}

let paying = false;

async function buy(item, priceCp) {
  if (paying) return null;
  paying = true;
  try { return await pay(item, priceCp); } finally { paying = false; }
}

async function pay(item, priceCp) {
  const { derived } = getState();
  if (!derived) return toast('Select a character first', 'bad');
  if (derived.copper < priceCp) return toast('Not enough coin', 'bad');
  // Somebody else may have had the last one since this was drawn.
  events = await wholeLog();
  if (counter().left[item.key] <= 0) {
    draw();
    return toast(`The last ${item.name} has been sold`, 'bad');
  }

  await saveCharacter((c) => {
    c.currency = subtractCoins(c.currency || {}, priceCp);
    c.inventory = [...(c.inventory || []), carry(item, priceCp)];
    return c;
  });
  // Stamped with the campaign's day so the Deck's spending chart has a
  // real x-axis - unstamped, every purchase piled up at day zero.
  await log('purchase', stampDay({
    item: item.name, price: fromCopper(priceCp), priceCp,
    vendor: shop.name, shopId: shop.id, stockKey: item.key, kind: item.kind,
  }, campaign), { campaignId: campaign?.id });
  events = await wholeLog();
  toast(`Bought ${item.name} for ${fromCopper(priceCp)}`, 'ok');
  draw();
  return null;
}

/** Spend copper, making change from larger coins as needed. */
function subtractCoins(purse, cp) {
  let remaining = toCopper(purse) - cp;
  const out = { pp: 0, gp: 0, ep: 0, sp: 0, cp: 0 };
  for (const coin of ['pp', 'gp', 'sp', 'cp']) {
    const mult = COIN_CP[coin];
    out[coin] = Math.floor(remaining / mult);
    remaining -= out[coin] * mult;
  }
  return out;
}

/* ------------------------------------------------------------------ */

function pursePanel() {
  const { derived } = getState();
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Purse'));
  if (!derived) {
    panel.append(el('div', { class: 'empty' }, 'No character selected.'));
    panel.append(el('div', { class: 'btnrow' },
      el('button', { class: 'act', onClick: () => go('build') }, 'Go to Build')));
    return panel;
  }
  panel.append(el('h3', {}, fromCopper(derived.copper)));
  panel.append(el('p', { class: 'mono muted' },
    `Carrying ${derived.carried} / ${derived.capacity} lb - ${derived.encumbrance}`));

  const row = el('div', { class: 'btnrow', style: 'margin-top:10px;align-items:center' });
  const amt = el('input', { type: 'number', value: '10', style: 'width:80px',
    'data-keep': 'purse' });
  const coin = el('select', { style: 'width:80px' });
  for (const c of ['cp', 'sp', 'gp', 'pp']) {
    coin.append(el('option', { value: c, selected: c === 'gp' }, c.toUpperCase()));
  }
  row.append(el('span', { class: 'eyebrow' }, 'Adjust'), amt, coin);
  row.append(el('button', {
    class: 'act ghost small',
    onClick: () => adjustPurse(+amt.value * COIN_CP[coin.value]),
  }, 'Gain'));
  row.append(el('button', {
    class: 'act ghost small',
    onClick: () => adjustPurse(-(+amt.value * COIN_CP[coin.value])),
  }, 'Lose'));
  panel.append(row);

  if (derived.inventory.length) {
    panel.append(el('div', { class: 'rule' }));
    panel.append(el('div', { class: 'eyebrow', style: 'margin-bottom:8px' }, 'Sell back'));
    const list = el('div', { class: 'btnrow' });
    for (const item of derived.inventory) {
      // A gem or a painting fetches all it is worth, anything else half.
      const back = sellBack(item.valueGp ? item.valueGp * 200 : item.costCp,
        priceModFor(campaign));
      list.append(el('button', {
        class: 'act ghost small',
        // Equipment fetches half its cost when sold (SRD), scaled by where
        // you are standing - a cheap region buys cheap too.
        onClick: () => sell(item, back),
      }, `${item.name} → ${fromCopper(back)}`));
    }
    panel.append(list);
  }
  return panel;
}

async function adjustPurse(cp) {
  if (!cp) return;
  const { derived } = getState();
  const next = Math.max(0, derived.copper + cp);
  await saveCharacter((c) => {
    c.currency = subtractCoins(c.currency || {}, derived.copper - next);
    return c;
  });
  await log('gold_change', stampDay({ delta: cp, total: fromCopper(next) },
    campaign), { campaignId: campaign?.id });
  draw();
}

async function sell(item, priceCp) {
  await saveCharacter((c) => {
    c.inventory = (c.inventory || []).filter((i) => i.id !== item.id);
    c.currency = subtractCoins(c.currency || {}, -priceCp);
    return c;
  });
  await log('sale', stampDay(
    { item: item.name, price: fromCopper(priceCp), priceCp }, campaign),
  { campaignId: campaign?.id });
  toast(`Sold ${item.name} for ${fromCopper(priceCp)}`, 'ok');
  draw();
}
