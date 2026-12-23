/**
 * The shops the DM has opened. Every player's Market shows them, with the
 * same shelves, and what one player buys is gone for the others.
 */

import { el, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import { wholeLog } from '../../core/events.js';
import { fromCopper } from '../../core/rules2024.js';
import { activeCampaign, priceModFor } from '../../core/campaign.js';
import { field } from '../../ui/kit.js';
import { unitPrice } from '../shop/pricing.js';
import {
  SHOP_TYPES, SETTLEMENT, loadCatalog, makeShop, standing, shopsOf,
} from '../shop/stock.js';

let draft = null;
let shops = [];
let events = [];
let campaign = null;
const shown = { type: 'general', size: 'town' };

export async function readShops() {
  campaign = await activeCampaign();
  const [all, log] = await Promise.all([
    db.list('shops'), wholeLog()]);
  shops = shopsOf(all, campaign);
  events = log;
}

function shelves(shop) {
  const { left } = standing(shop, events);
  const wrap = el('div', { class: 'scroll-x' });
  const table = el('table');
  table.append(el('tr', {}, el('th', {}, 'Item'), el('th', {}, 'Price'), el('th', {}, 'Left')));
  for (const item of shop.stock) {
    table.append(el('tr', {}, el('td', {}, item.name),
      el('td', { class: 'mono' }, fromCopper(unitPrice(item.priceCp, 0, priceModFor(campaign)))),
      el('td', { class: 'mono' }, String(left[item.key]))));
  }
  wrap.append(table);
  return wrap;
}

export function shopsPanel(redraw) {
  const panel = el('div', { class: 'panel rivets' });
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
    panel.append(shelves(draft));
  }

  for (const shop of shops) {
    const fold = el('details', { style: 'margin-top:14px', 'data-shop': shop.id });
    fold.append(el('summary', { style: 'cursor:pointer;font-weight:600' }, shop.name));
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
