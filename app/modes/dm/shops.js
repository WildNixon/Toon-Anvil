/**
 * The shops the DM has opened. Every player's Market shows them, with the
 * same shelves, and what one player buys is gone for the others.
 */

import { el, keeping, toast } from '../../core/store.js';
import { changeRecord, db, notSaved } from '../../core/db.js';
import { wholeLog } from '../../core/events.js';
import { activeCampaign, priceModFor } from '../../core/campaign.js';
import { field } from '../../ui/kit.js';
import {
  HAGGLE_DC, HAGGLE_MOST, HAGGLE_TRIES, REPUTE_MAX, REPUTE_MIN, asPrice, clampRepute, haggleRules, repute, tidy,
} from '../shop/pricing.js';
import {
  SHOP_TYPES, SETTLEMENT, editShelf, findInCatalog, loadCatalog, makeShop, priceAgain, standing, standingOf, shopsOf,
  wasPricedBefore,
} from '../shop/stock.js';
import {
  askingPrice, boughtUp, followFaction, hereOf, nextCart, regardNow, setCustom, setRegard, tradeOf,
} from '../shop/market.js';
import { aboutItem } from '../shop/describe.js';
import { callButtons } from './callit.js';
import { shopLines } from './lines.js';
import { smithy } from '../shop/magic.js';
import { moveDrawer, openDraft, putOnShelf } from './drawer.js';
import { changeThing, giftCampaign, waitingThings } from './drawer-panel.js';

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
// What waits in the drawer, and which of it is chosen for the shelf, with the price and the count typed for it.
let things = [];
const out = { id: '', price: null, count: 1 };
const shown = { type: 'general', size: 'town' };

const factionOf = (shop) => (campaign?.factions || []).find((f) => f.id === shop.factionId) || null;

export async function readShops() {
  campaign = await activeCampaign();
  // What waits is what the drawer lists: at a table, of the table's campaign.
  const [all, log, people, waits] = await Promise.all([
    db.list('shops'), wholeLog(), db.list('characters').catch(() => []), giftCampaign().then(waitingThings).catch(() => [])]);
  heroes = people;
  things = waits;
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
  const here = hereOf(campaign);
  const { left } = standing(shop, events, null, here.day);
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
    const ask = (cp) => asPrice(askingPrice(shop, { ...item, priceCp: cp }, events, here).priceCp);
    const { demand } = askingPrice(shop, item, events, here);
    const asked = el('td', { class: 'mono', 'data-head': 'Asked' }, ask(item.priceCp));
    const kind = [KINDS[item.kind] || item.kind, item.rarity || (item.kind === 'magic' ? 'no rarity' : null)]
      .filter(Boolean).join(', ');
    if (!edit) {
      table.append(el('tr', {},
        el('td', {}, el('strong', {}, item.name),
          item.reserve ? el('small', { class: 'shelf-kept' }, 'Kept for friends') : null,
          boughtUp(demand) ? el('small', { class: 'shelf-kept' }, boughtUp(demand)) : null,
          aboutItem(`shelf:${shop.id}:${item.key}`, item, books, { after: callButtons })),
        el('td', {}, kind),
        el('td', { class: 'mono' }, item.costCp ? asPrice(item.costCp) : 'none'),
        asked,
        el('td', { class: 'mono' }, `${left[item.key]} of ${item.qty}`)));
      continue;
    }
    table.append(el('tr', { 'data-row': item.key },
      el('td', {}, el('strong', {}, item.name),
        el('label', { class: 'check shelf-kept' }, el('input', {
          type: 'checkbox', checked: !!item.reserve, 'aria-label': `Keep ${item.name} for friends`,
          onChange: (e) => edit({ op: 'reserve', key: item.key, on: e.target.checked }),
        }), ' Kept for friends'),
        aboutItem(`shelf:${shop.id}:${item.key}`, item, books, { after: callButtons })),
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
function shelfDesk(shop, edit, put) {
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
        'The name as a book spells it. It comes at this kind of shop\'s price, one of it; change both in its row.')),
    outOfTheDrawer(shop, put));
}

/** The thing the DM pressed "Put on a shelf" for, in the drawer. */
export function chooseForShelf(id) { Object.assign(out, { id, price: null, count: 1 }); }

/**
 * Out of the drawer, onto the shelf. The thing stays the drawer's until the
 * shop is opened: a draft that is left costs nothing.
 */
function outOfTheDrawer(shop, put) {
  const on = new Set(openDraft(shop).drawn.map((d) => d.recordId));
  const free = things.filter((r) => !on.has(r.id));
  const row = el('div', { class: 'shop-rule', 'data-out-of-drawer': '' });
  if (!free.length) {
    row.append(el('p', { class: 'shop-says' }, on.size ? 'Everything that was in the drawer is on this shelf.' : 'Nothing is in the drawer to put on a shelf.'));
    return row;
  }
  const record = free.find((r) => r.id === out.id) || free[0];
  if (record.id !== out.id) Object.assign(out, { id: record.id, price: null, count: 1 });
  const asks = (r) => Math.max(1, tidy((r.thing.costCp || 100) * (SHOP_TYPES[shop.type]?.markup || 1)));
  const price = el('input', { type: 'number', min: '0.01', step: '0.01', value: String((out.price ?? asks(record)) / 100),
    onInput: (e) => { out.price = Math.round(Number(e.target.value) * 100); } });
  const count = el('input', { type: 'number', min: '1', max: '99', step: '1', value: String(out.count),
    onInput: (e) => { out.count = Number(e.target.value); } });
  const which = el('select', { onChange: (e) => {
    chooseForShelf(e.target.value);
    price.value = String(asks(free.find((r) => r.id === e.target.value)) / 100);
    count.value = '1';
  } }, ...free.map((r) => el('option', { value: r.id, selected: r === record }, r.thing.name)));
  row.append(field('Out of the drawer', which), field('Its price, in GP', price), field('Count', count),
    el('button', { class: 'act ghost', onClick: () => {
      const chosen = free.find((r) => r.id === which.value);
      const priceCp = Math.round(Number(price.value) * 100);
      if (put(chosen, { priceCp, qty: Number(count.value) })) { chooseForShelf(''); toast(`${chosen.thing.name} is on the shelf, at the end`, 'ok'); } else toast('It needs a price, and a count from 1 to 99', 'bad');
    } }, 'Put it on the shelf'),
    el('p', { class: 'shop-says' }, 'It leaves the drawer when the shop opens, and stands there as itself. One that you made is never restocked.'));
  return row;
}

/* The draft whose last save nobody can say the end of: the next press looks before it does anything. */
const unsure = new Set();

/**
 * Open a draft: each thing out of the drawer is claimed first, then the shop
 * is saved. { state, say, shop, draft }: `state` is 'open', 'draft' (nothing is
 * open, and every claim is put back) or 'unknown' (the save may have landed and
 * nobody could look: nothing is put back, and the next press looks again).
 */
export async function openShop(asDraft, name) {
  let now = asDraft;
  const { id } = now;
  const claims = { day: Number.isInteger(campaign?.day) ? campaign.day : null };
  const ours = (r) => r.state === 'shelf' && r.shopId === id;
  /** Every claim for this shop is the drawer's again, but those of `keep`. True when all of them are. */
  const release = async (keep = new Set()) => {
    let all = true;
    try {
      for (const r of (await db.list('drawer')).filter((x) => ours(x) && !keep.has(x.id))) {
        // eslint-disable-next-line no-await-in-loop
        const done = await changeThing(r.id, (x) => (ours(x) ? moveDrawer(x, { op: 'back' }) : { record: x, ok: true })).catch(() => null);
        if (!done?.ok) all = false;
      }
    } catch { all = false; }
    return all;
  };
  const look = () => db.get('shops', id).then((shop) => ({ shop }), () => null);
  const opened = (shop, left = []) => {
    unsure.delete(id);
    return { state: 'open', shop, draft: null, say: `${shop.name} is open${left.length ? `, without ${left.join(' and ')}: it has left the drawer already` : ''}` };
  };
  const dunno = () => { unsure.add(id); return { state: 'unknown', shop: null, draft: now, say: 'It is not known if the shop is open. Press again.' }; };
  const drawnOf = () => openDraft(now).drawn;

  if (unsure.has(id)) {
    const found = await look();
    if (!found) return dunno();
    if (found.shop) return opened(found.shop);
    // What was claimed for a row that was taken off since is given up now.
    await release(new Set(drawnOf().map((d) => d.recordId)));
    unsure.delete(id);
  }
  const left = [];
  const notOpen = async (err) => {
    const all = await release();
    return { state: 'draft', shop: null, draft: now, say: `${notSaved(err)}${all ? '' : ' Some of it is listed as on a shelf. Take it back into the drawer.'}` };
  };
  for (const { key, recordId } of drawnOf()) {
    let got;
    try {
      // eslint-disable-next-line no-await-in-loop
      got = await changeThing(recordId, (r) => (ours(r) ? { record: r, ok: true } : moveDrawer(r, { op: 'shelf', shopId: id, ...claims })));
    } catch (err) { return notOpen(err); }
    if (got?.ok) continue;
    left.push(now.stock.find((row) => row.key === key).name);
    now = editShelf(now, { op: 'remove', key });
  }
  // Whether the dearest were held back was a choice about the draft, and so was what came out of
  // the drawer. What is kept for friends is on each row; the rest is not part of a kept shop.
  const { shop: asStocked } = openDraft(now);
  try {
    const { record } = await db.add('shops', { ...asStocked, name: name || now.name });
    return opened(record, left);
  } catch (err) {
    const found = await look();
    if (!found) return dunno();
    return found.shop ? opened(found.shop, left) : notOpen(err);
  }
}

/** Why the price asked is not the price written: the region, and the regard. */
function whyAsked(shop) {
  const mod = priceModFor(campaign);
  const step = repute(regardNow(shop, events).now);
  const parts = [mod !== 1 ? `the region's prices are ×${mod}` : null,
    step.mod !== 1 ? `${step.label.toLowerCase()} regard makes it ×${step.mod}` : null].filter(Boolean);
  return el('p', { class: 'muted', style: 'font-size:14px' },
    'Book price is what the rules say it is worth. Asked is what a player pays before haggling: '
    + `this keeper's own price${parts.length ? `, and ${parts.join(', and ')}` : ''}. What the party buys up is dearer in this region for ten days.`);
}

/** When goods come in, for a campaign that counts its days. */
function carts(shop) {
  const next = nextCart(shop, hereOf(campaign).day);
  return next === null ? null
    : el('p', { class: 'muted', 'data-carts': '' }, `Goods come in every ${tradeOf(shop).every} days, next on day ${next}.`);
}

/** A shop from before 3.8, whose prices the DM may have worked out again: one tap, no question. */
function pricedBefore(shop, redraw) {
  if (!wasPricedBefore(shop)) return null;
  return el('div', { class: 'btnrow', 'data-price-again': '' },
    el('button', { class: 'act ghost', onClick: async () => {
      let done = null;
      try {
        catalog = await loadCatalog();
        // Worked out from the shop as it is stored: another screen may have done it already.
        await changeRecord('shops', shop, (now) => {
          done = wasPricedBefore(now) ? priceAgain(now, catalog) : null;
          return done ? done.shop : now;
        });
      } catch (err) { toast(String(err.message || err), 'bad'); return; }
      await readShops();
      toast(done ? `${done.changed} of ${shop.stock.length} prices changed${
        done.unknown ? `. ${done.unknown} ${done.unknown === 1 ? 'thing is' : 'things are'} in no book, and kept as they were` : ''}`
        : 'Another screen has priced it again already', 'ok');
      redraw();
    } }, 'Price it again'),
    el('span', { class: 'muted' }, 'This shop was opened before prices were put right.'));
}

const gold = (cp) => (cp / 100).toLocaleString('en-US', { maximumFractionDigits: 2 });

/** Whether good custom raises the regard, how far it has come, and what it has done. */
function customPart(shop, change, follows) {
  const { set, now, step, raised, on, spent, need } = regardNow(shop, events);
  if (follows) {
    return el('div', { class: 'shop-rule' },
      el('p', { class: 'shop-says' }, `Good custom does not raise it while it follows ${follows.name}.`));
  }
  const here = Math.max(0, spent - (Number(shop.custom?.from) || 0));
  const top = !['unfriendly', 'neutral', 'friendly'].includes(repute(set).id);
  const hides = repute(now).reserve && !repute(set).reserve;
  return el('div', { class: 'shop-rule', 'data-custom': '' },
    el('label', { class: 'check' }, el('input', {
      type: 'checkbox', checked: on, 'aria-label': 'Good custom raises it by one step',
      onChange: (e) => { const ticked = e.target.checked; change((s, paid) => setCustom(ownRegard(s, paid), ticked, paid)); },
    }), ' Good custom raises it by one step'),
    raised ? el('button', { class: 'act ghost small',
      onClick: () => change((s, paid) => setRegard(s, now, paid)) }, `Set the regard to ${step} (${now})`) : null,
    el('p', { class: 'shop-says' }, !on ? 'However much the party spends here, the regard stays as you set it.'
      : raised ? `Good custom has made it ${step}.${hides ? ' What is kept for friends stays hidden until you set the regard yourself.' : ''
      } ${gold(here)} of ${gold(need)} GP spent here.`
        : top ? `A shop that is ${repute(set).label} is not raised by custom.`
          : shop.factionId ? 'The faction it followed is gone. Set its regard, and good custom counts again.'
            : `${gold(here)} of ${gold(need)} GP spent here towards it.`));
}

/** A shop whose faction is gone follows nobody, once the DM has said anything of its regard. */
const ownRegard = (shop, spent) => (shop.factionId && !factionOf(shop) ? followFaction(shop, null, spent) : shop);

/**
 * What the DM decides about one shop: how it regards the party, and how far
 * a player may haggle. `change(fn)` keeps what `fn(shop, spent)` gives: at
 * once for an open shop, in the draft for one not open yet. `spent` is the
 * coin the party has spent there, as the Story has it when it is kept.
 */
function rulesOf(shop, change) {
  const regard = standingOf(shop);
  const current = regardNow(shop, events);
  const step = repute(current.now);
  const rules = haggleRules(shop);
  const follows = factionOf(shop);
  // Kept when the box is left as well as when it changes: a box drawn again
  // while it was typed in holds the typed number and has no change to tell of.
  // The number a box already says is kept again only when it was typed, and
  // where that can mean something (`again`): going through a box is no word.
  const num = (label, value, lo, hi, set, more = {}, again = false) => {
    let touched = false;
    const keep = (e) => {
      const empty = e.target.value === '';
      const typed = empty ? value : Math.min(hi, Math.max(lo, Math.round(Number(e.target.value)) || 0));
      // The box says what was kept: 50 typed where 30 is the most reads 30,
      // and is not taken for something still to be saved when drawn again.
      e.target.value = String(typed);
      e.target.defaultValue = String(typed);
      const said = touched && !empty && again;
      touched = false;
      if (typed !== value || said) change((s, spent) => set(s, typed, spent));
    };
    return el('input', { type: 'number', min: String(lo), max: String(hi), step: '1', value: String(value),
      'aria-label': label, 'data-keep': `shop-rule:${shop.id}:${label}`, ...more,
      onInput: () => { touched = true; }, onChange: keep, onBlur: keep });
  };
  const box = el('div', { class: 'shop-rules', 'data-rules': shop.id });

  const factions = campaign?.factions || [];
  box.append(el('div', { class: 'shop-rule' },
    field('Regard for the party', num('Regard for the party', regard, REPUTE_MIN, REPUTE_MAX,
      // The shop's own number again: it ends what good custom raised, and lets go of a faction that is gone.
      // Asked of the shop and the Story as they are now: the party may have spent since this was drawn.
      (s, v, spent) => {
        const is = regardNow(s, events);
        return v === is.set && !is.raised && !(s.factionId && !factionOf(s)) ? s : setRegard(ownRegard(s, spent), v, spent);
      },
      follows ? { disabled: true } : {}, true)),
    factions.length ? field('Follows a faction', el('select', {
      'aria-label': 'Follows a faction',
      onChange: (e) => {
        const f = factions.find((x) => x.id === e.target.value) || null;
        change((s, spent) => followFaction(s, f, spent));
      },
    }, el('option', { value: '', selected: !follows }, 'None: its own regard'),
    ...factions.map((f) => el('option', { value: f.id, selected: follows?.id === f.id }, f.name)))) : null,
    el('p', { class: 'shop-says', 'data-repute': step.id },
      el('strong', {}, step.label), `: ${shop.vendor || 'the keeper'} ${current.raised && !repute(regard).reserve ? step.asks || step.says : step.says}.`,
      follows ? ` It moves with ${follows.name}'s standing.` : ` From ${REPUTE_MIN} to ${REPUTE_MAX}.`)));
  box.append(customPart(shop, change, follows));

  box.append(el('div', { class: 'shop-rule' },
    el('label', { class: 'check' }, el('input', {
      type: 'checkbox', checked: rules.on, 'aria-label': 'Players may haggle here',
      onChange: (e) => { const on = e.target.checked; change((s) => ({ ...s, haggle: { ...haggleRules(s), on } })); },
    }), ' Players may haggle here'),
    rules.on ? field('Tries for each hero, a day', num('Tries for each hero, a day', rules.tries, 1, HAGGLE_TRIES,
      (s, v) => ({ ...s, haggle: { ...haggleRules(s), tries: v } }))) : null,
    rules.on ? field('Most off, in percent', num('Most off, in percent', rules.most, 0, HAGGLE_MOST,
      (s, v) => ({ ...s, haggle: { ...haggleRules(s), most: v } }))) : null,
    rules.on ? field('How stubborn the keeper is (DC)', num('How stubborn the keeper is (DC)', rules.dc, ...HAGGLE_DC,
      (s, v) => ({ ...s, haggle: { ...haggleRules(s), dc: v } }))) : null,
    el('p', { class: 'shop-says' }, !rules.on ? 'The price asked is the price.'
      : !step.haggles ? `As things stand nobody haggles here: ${step.label.toLowerCase()} regard.`
        : `A win takes 5% or more off, a loss puts 5% on, and a failed threat 10%. A way that failed is shut for that hero until the next day, and a lie found out ends their haggling for the day. Nobody gets past ${rules.most}% off.`)));
  return box;
}

/** What each hero's haggling has come to here, for the DM who was not watching. */
function haggledHere(shop) {
  const who = [...new Set(events.filter((e) => e.type === 'haggle' && e.payload?.shopId === shop.id)
    .map((e) => e.characterId))];
  if (!who.length) return null;
  const rules = haggleRules(shop);
  return el('ul', { class: 'shop-haggled' }, who.map((id) => {
    const { attitude, tried } = standing(shop, events, id, hereOf(campaign).day);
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

let opening = false;  // two quick presses are one shop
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
  const wanted = !draft && things.find((r) => r.id === out.id);
  if (wanted) panel.append(el('p', { role: 'status' }, `Stock a shop first. ${wanted.thing.name} is then chosen under "Out of the drawer".`));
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
          if (opening) return;
          opening = true;
          try {
            const done = await openShop(draft, name.value.trim());
            draft = done.draft;
            if (!draft) named = null;
            toast(done.say, { open: 'ok', draft: 'bad', unknown: 'warn' }[done.state]);
          } finally { opening = false; }
          await readShops().catch(() => {});
          redraw();
        },
      }, 'Open this shop')));
    panel.append(rulesOf(draft, (fn) => { draft = fn(draft, 0); afterPress(redraw); }));
    panel.append(whyAsked(draft));
    panel.append(shelfDesk(draft, edit, (record, how) => {
      const next = putOnShelf(draft, record, how);
      if (next === draft) return false;
      draft = next;
      redraw();
      return true;
    }));
    panel.append(shelves(draft, edit, note));
  }

  for (const shop of shops) {
    const fold = el('details', { style: 'margin-top:14px', 'data-shop': shop.id });
    fold.setAttribute('data-keep', `shop-fold:${shop.id}`); fold.setAttribute('data-opened', 'false');
    fold.append(el('summary', { style: 'cursor:pointer;font-weight:600' }, shop.name));
    fold.append(el('details', { class: 'desk-fold', 'data-keep': `shop-says:${shop.id}`, 'data-opened': 'false' },
      el('summary', {}, 'What they say'), shopLines(shop)));
    fold.append(carts(shop) || '', pricedBefore(shop, redraw) || '');
    fold.append(rulesOf(shop, async (fn) => {
      // What was spent up to now, and not when this was drawn: the count starts again from here.
      events = await wholeLog().catch(() => events);
      const { spent } = regardNow({ ...shop, regard: undefined }, events);
      try { await changeRecord('shops', shop, (s) => fn(s, spent)); } catch (err) {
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
