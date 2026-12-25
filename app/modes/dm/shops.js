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
  SHOP_TYPES, SETTLEMENT, editShelf, findInCatalog, loadCatalog, makeShop, standing, standingOf, shopsOf,
} from '../shop/stock.js';
import { aboutItem } from '../shop/describe.js';
import { smithy } from '../shop/magic.js';

let draft = null;
// The name typed for the draft, kept while its shelf is worked on. Null: the name it was stocked with.
let named = null;
let catalog = null;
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

/**
 * The shelf as the DM reads it: what each thing is, its book price, and what
 * is asked. A shop that is not open yet is given `edit(op)`, and then every
 * row can be changed: its price, its count, whether it is kept for friends,
 * and whether it is there at all. An open shop has none of that: it is
 * written once.
 *
 * A price or a count goes through `note(op)`, which draws nothing: it is kept
 * as the box is left, and what takes the DM out of the box is often the press
 * of a button. A button that is drawn again under the finger is never pressed.
 */
function shelves(shop, edit = null, note = null) {
  const { left } = standing(shop, events);
  const regard = standingOf(shop);
  const wrap = el('div', { class: 'scroll-x' });
  const table = el('table', { class: edit ? 'shop-shelf shelf-draft' : 'shop-shelf' });
  const head = edit ? ['Item', 'Kind', 'Book price', 'Its price, in GP', 'Asked', 'Count', '']
    : ['Item', 'Kind', 'Book price', 'Asked', 'Left'];
  table.append(el('tr', {}, head.map((h) => (h ? el('th', { scope: 'col' }, h) : el('td', {})))));
  // Kept when the box is left as well as when it changes, as the boxes of the rules are.
  const box = (label, key, was, attrs, read, op) => {
    let value = was;
    const keep = (e) => {
      const typed = e.target.value === '' ? value : read(e.target.value);
      // A number the shelf will not take (no price, a count of none) is put back as it was.
      const took = editShelf(shop, op(typed)) !== shop;
      const now = took ? typed : value;
      e.target.value = String(attrs.shown(now));
      e.target.defaultValue = e.target.value;
      if (now === value) return;
      // Leaving the box after changing it tells of the same change twice: it is kept once.
      value = now;
      note(op(now));
      attrs.kept?.(now);
    };
    return el('input', { type: 'number', value: String(attrs.shown(value)), min: attrs.min, max: attrs.max,
      step: attrs.step, 'aria-label': label, 'data-keep': `shop-draft:${key}:${attrs.what}`,
      onChange: keep, onBlur: keep });
  };
  for (const item of shop.stock) {
    const ask = (cp) => asPrice(unitPrice(cp, 0, priceModFor(campaign), regard));
    const asked = el('td', { class: 'mono', 'data-head': 'Asked' }, ask(item.priceCp));
    const kind = [KINDS[item.kind] || item.kind, item.rarity || (item.kind === 'magic' ? 'no rarity' : null)]
      .filter(Boolean).join(', ');
    if (!edit) {
      table.append(el('tr', {},
        el('td', {}, el('strong', {}, item.name),
          item.reserve ? el('small', { class: 'shelf-kept' }, 'Kept for friends') : null,
          aboutItem(`shelf:${shop.id}:${item.key}`, item, books)),
        el('td', {}, kind),
        el('td', { class: 'mono' }, item.costCp ? asPrice(item.costCp) : 'none'),
        asked,
        el('td', { class: 'mono' }, String(left[item.key]))));
      continue;
    }
    table.append(el('tr', { 'data-row': item.key },
      el('td', {}, el('strong', {}, item.name),
        el('label', { class: 'check shelf-kept' }, el('input', {
          type: 'checkbox', checked: !!item.reserve, 'aria-label': `Keep ${item.name} for friends`,
          onChange: (e) => edit({ op: 'reserve', key: item.key, on: e.target.checked }),
        }), ' Kept for friends'),
        aboutItem(`shelf:${shop.id}:${item.key}`, item, books)),
      el('td', { 'data-head': 'Kind' }, kind),
      el('td', { class: 'mono', 'data-head': 'Book price' }, item.costCp ? asPrice(item.costCp) : 'none'),
      el('td', { 'data-head': 'Its price, in GP' }, box(`Price of ${item.name}, in GP`, item.key, item.priceCp,
        { what: 'price', min: '0.01', step: '0.01', shown: (cp) => cp / 100, kept: (cp) => { asked.textContent = ask(cp); } },
        (v) => Math.round(Number(v) * 100), (cp) => ({ op: 'price', key: item.key, priceCp: cp }))),
      asked,
      el('td', { 'data-head': 'Count' }, box(`How many of ${item.name}`, item.key, item.qty,
        { what: 'count', min: '1', max: '99', step: '1', shown: (n) => n },
        (v) => Math.min(99, Math.max(1, Math.round(Number(v)) || 0)),
        (qty) => ({ op: 'count', key: item.key, qty }))),
      el('td', {}, el('button', {
        class: 'act ghost small', 'aria-label': `Take ${item.name} off the shelf`,
        onClick: () => edit({ op: 'remove', key: item.key }),
      }, 'Remove'))));
  }
  wrap.append(table);
  return wrap;
}

/**
 * What the DM does to the whole of a shelf that is not open yet: keep the
 * dearest few back for friends or keep nothing back, and put one more thing
 * on it by its name in the books.
 */
function shelfDesk(shop, edit) {
  const kept = shop.stock.filter((i) => i.reserve).length;
  const name = el('input', { type: 'text', 'aria-label': 'Add a thing by name', 'data-keep': 'shop-draft:add',
    placeholder: 'Rope, Longsword, Cloak of Protection' });
  const add = async () => {
    const typed = name.value.trim();
    if (!typed) return;
    // The box is used up as it is pressed: a second press while the books are read adds nothing more.
    name.value = '';
    // Read again each time: the DM may have made the thing, or given it a rule, since the shop was stocked.
    catalog = await loadCatalog();
    if (!draft) return;
    const item = findInCatalog(catalog, typed);
    if (!item) {
      if (!name.value) name.value = typed;
      toast(`No book here has a thing called "${typed}", so nothing was added`, 'bad');
      return;
    }
    edit({ op: 'add', item });
    toast(`${item.name} is on the shelf, at the end`, 'ok');
  };
  name.addEventListener('keydown', (e) => { if (e.key === 'Enter') add(); });
  return el('div', { class: 'shop-rules', 'data-shelf-desk': '' },
    el('div', { class: 'shop-rule' },
      el('label', { class: 'check' }, el('input', {
        type: 'checkbox', checked: shop.holdBack !== false, 'aria-label': 'Keep the dearest back for friends',
        onChange: (e) => edit({ op: 'holdBack', on: e.target.checked }),
      }), ' Keep the dearest back for friends'),
      el('p', { class: 'shop-says' }, kept
        ? `${kept} of ${shop.stock.length} ${kept === 1 ? 'is' : 'are'} kept for friends: a player sees ${kept === 1 ? 'it' : 'them'} only once this shop is friendly. Untick any one of them below.`
        : 'Nothing is kept back: every player sees the whole shelf.')),
    el('div', { class: 'shop-rule' },
      field('Add a thing by name', name),
      el('button', { class: 'act ghost', onClick: add }, 'Add to the shelf'),
      el('p', { class: 'shop-says' },
        'The name as a book spells it. It comes at this kind of shop\'s price, one of it; change both in its row.')));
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

/**
 * Run `fn` when the press that is under way has landed. A box is left at the
 * start of a press on something else: drawn again there and then, the button
 * under the finger is a new one and the press falls on nothing.
 */
let pressed = false;
let waiting = [];
document.addEventListener('pointerdown', () => { pressed = true; }, true);
for (const end of ['pointerup', 'pointercancel']) {
  document.addEventListener(end, () => {
    pressed = false;
    const go = waiting;
    waiting = [];
    go.forEach(afterPress);
  }, true);
}
function afterPress(fn) {
  if (pressed) waiting.push(fn);
  else setTimeout(() => (pressed ? waiting.push(fn) : fn()), 0);
}

let closing = null;   // the shop whose Close was pressed once: a redraw does not take the question back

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
        catalog = await loadCatalog();
        draft = makeShop(catalog, shown.type, shown.size, { campaignId: campaign?.id || null });
        named = null;
        redraw();
      },
    }, draft ? 'Try another' : 'Stock a shop')));

  if (draft) {
    // A change to the shelf draws the panel again: the name typed so far is held, not lost.
    const name = el('input', { type: 'text', value: named ?? draft.name, 'aria-label': 'Shop name',
      onInput: (e) => { named = e.target.value; } });
    const note = (op) => { draft = editShelf(draft, op); };
    const edit = (op) => { note(op); redraw(); };
    panel.append(el('div', { style: 'margin-top:14px' }, field('Shop name', name)));
    panel.append(el('div', { class: 'btnrow', style: 'margin:10px 0' },
      el('button', {
        class: 'act',
        onClick: async () => {
          // Whether the dearest were held back was a choice about the draft. What is
          // kept for friends is on each row; the tick itself is not part of a kept shop.
          const { holdBack, ...asStocked } = draft;
          const shop = { ...asStocked, name: name.value.trim() || draft.name };
          try { await db.put('shops', shop); } catch (err) {
            toast(String(err.message || err), 'bad'); return;
          }
          draft = null;
          named = null;
          await readShops();
          toast(`${shop.name} is open`, 'ok');
          redraw();
        },
      }, 'Open this shop')));
    panel.append(rulesOf(draft, (fn) => { draft = fn(draft); afterPress(redraw); }));
    panel.append(whyAsked(draft));
    panel.append(shelfDesk(draft, edit));
    panel.append(shelves(draft, edit, note));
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
      afterPress(redraw);
    }));
    fold.append(haggledHere(shop) || '');
    fold.append(whyAsked(shop));
    fold.append(shelves(shop));
    fold.append(el('button', {
      class: 'act ghost small', style: 'margin-top:8px',
      onClick: async (e) => {
        if (closing !== shop.id) { closing = shop.id; e.target.textContent = 'Close it for good?'; return; }
        closing = null;
        await db.del('shops', shop.id);
        await readShops();
        toast(`${shop.name} has closed`, 'ok');
        redraw();
      },
    }, closing === shop.id ? 'Close it for good?' : 'Close this shop'));
    panel.append(fold);
  }
  return panel;
}
