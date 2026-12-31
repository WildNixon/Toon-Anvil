/**
 * The Market on a phone: the shops the DM has opened, a page for each, a sheet where
 * one thing is bought with a count, and a page to sell from the pack.
 *
 * It asks shop.js for every price, every count and every write (`p`), so what is on a
 * button here is what leaves the purse there. The count in a sheet is held to what the
 * purse and the shelf allow, and is worked out anew whenever either changes.
 */

import { cap, el, getState, sources, toast } from '../../core/store.js';
import { consumable } from '../../core/charges.js';
import { hourWords } from '../../core/worldtime.js';
import { currentRegion, priceModFor } from '../../core/campaign.js';
import { derive } from '../../core/derive.js';
import * as session from '../../core/session.js';
import { CHEST, countOf } from '../../core/trade.js';
import { isVeiled, UNSAID } from '../../core/veil.js';
import { coinArt, itemArt, scene } from '../../ui/art.js';
import { door, doors, frame, liveSheet, openPage, pageOf, pageTop, partsSwitch, sheetToo, switcher } from '../../ui/frame.js';
import { builder, chestLine } from '../../ui/trade.js';
import { aboutItem, describeItem } from './describe.js';
import { unmade } from './magic.js';
import { asPrice } from './pricing.js';
import { carry } from './stock.js';
import { wordRow } from '../sheet/words.js';

/* ---------- shared with the Pack (modes/pack/phone.js) ---------- */

/** The two screens of the pack, and the purse: the same row on both. */
export const packTop = (copper, openPurse) => [partsSwitch('Pack', [['pack', 'Carried'], ['shop', 'Market']]), purse(copper, openPurse)];

/** What is in the purse, counted in gold. A press says which coins they are. */
const purse = (copper, onClick) => (copper === null ? el('small', { class: 'p-purse' }, 'No purse') : el('button', { type: 'button', class: 'f-quiet p-purse', 'aria-haspopup': 'dialog',
  'aria-label': `Purse: ${asPrice(copper)}`, 'data-keep': 'purse', onClick }, coinArt('gp'), el('span', {}, asPrice(copper))));

/** A thing in a few words: its numbers, or else how the book begins. */
export function fewWords(item, books) {
  const { facts, text } = describeItem(item, books || {});
  if (isVeiled(item)) return `${UNSAID}.`;
  const weight = /^[\d./ ]+ lb/i;
  const { heal } = consumable(item) || {};
  if (heal) return `Heals ${heal}`;
  const numbers = facts.findIndex((f) => /^(Damage|Armor Class)/.test(f));
  const short = facts.slice(Math.max(0, numbers)).filter((f) => !weight.test(f) && !/^(Needs|Worth|Mastery)/.test(f)).slice(0, 2).join(', ');
  // What everybody sees by its price is not worth the line.
  const first = numbers < 0 && text.replace(/[*_#|]/g, '').split(/(?<=[.:])\s/).find((x) => !/is a magic item\.$/i.test(x));
  return [short, first].filter(Boolean).join('. ') || facts.find((f) => weight.test(f)) || 'No book says what this is.';
}

/** Minus, how many, plus. `most` is what locks the plus. */
const counter = (what, n, most, set) => el('div', { class: 'p-count', role: 'group', 'aria-label': what },
  el('button', { type: 'button', 'aria-label': 'One fewer', 'data-keep': 'count:less', disabled: n <= 1, onClick: () => set(n - 1) }, '\u2212'),
  el('output', { 'aria-live': 'polite' }, String(n)),
  el('button', { type: 'button', 'aria-label': 'One more', 'data-keep': 'count:more', disabled: n >= most, onClick: () => set(n + 1) }, '+'));

/** What stands in a sheet of the Pack or the Market: the letters and the buttons of a phone (frame-pack.css). */
export const ownSheet = (title, fill, no) => liveSheet(title, (done) => el('div', { class: 'f-sheet p-own' }, [fill(done)].flat(3)), no);

const facts = (...rows) => el('dl', { class: 'f-facts' }, rows.map(([what, is]) => el('div', {}, el('dt', {}, what), el('dd', {}, is))));
const sum = (list) => list.reduce((a, b) => a + b, 0);

/* ---------- buying ---------- */

const AT_ONCE = 20;

/** How many of a thing can be bought now, what each costs, and what stands in the way of one more. */
function reach(p, { item, price, left }, copper) {
  // A magic thing may be asked about before it is made, and that is one question for one thing.
  const shelf = Math.min(left, item.kind === 'magic' ? 1 : AT_ONCE);
  let prices = p.pricesOf(item, shelf);
  while (sum(prices) > copper) prices = prices.slice(0, -1);
  const most = prices.length;
  const has = left === 1 ? 'The shop has only this one.' : `The shop has ${left}.`;
  const says = !p.regard().sells ? 'You are not served here.' : left <= 0 ? 'Sold out.' : !most ? `Out of reach: ${p.shortBy(price - copper)}. ${has}`
    : most < shelf ? `You can afford ${most}. ${has}` : shelf < left ? `${has} ${shelf === 1 ? 'One at a time.' : `${shelf} at a time.`}` : left === 1 ? has : `${has} You can afford them all.`;
  return { prices, most: p.regard().sells ? most : 0, says };
}

function buySheet(p, at, key) {
  let n = 1;
  let busy = false;
  const title = p.wares(p.buyer).find((r) => r.item.key === key)?.item.name || 'Buy';
  return ownSheet(title, (done) => {
    if (p.shop?.id !== at) return el('p', { role: 'status' }, 'This shop has closed. Nothing was bought.');
    const d = p.buyer;
    const row = p.wares(d).find((r) => r.item.key === key);
    if (!row) return el('p', { role: 'status' }, 'This can no longer be bought.');
    const { item } = row;
    const about = [row.dearer ? el('p', { class: 'fine' }, `${row.dearer}.`) : null, item.kind === 'weapon' ? wordRow(`${at}|${key}`, item) : null, el('p', {}, fewWords(item, p.books)), aboutItem(`about:${at}:${key}`, item, p.books)];
    if (!d) return [el('p', {}, `Costs ${asPrice(row.price)}. You have no hero in hand to buy it.`), ...about];
    const { prices, most, says } = reach(p, row, d.copper);
    // The purse may have changed since: never more than it holds now.
    n = Math.max(1, Math.min(n, most));
    const cost = most ? sum(prices.slice(0, n)) : row.price;
    const { character } = getState();
    const after = derive({ ...character, inventory: [...(character.inventory || []), ...Array.from({ length: n }, () => carry(item, 0))] }, sources());
    const buy = async () => {
      if (busy) return;
      busy = true;
      // "Weapon, +1" is asked about in a sheet of its own, and there is only ever one.
      const asks = item.kind === 'magic' && (!p.books || unmade(item, p.books));
      if (asks) done(true); else sheetToo();
      // Null at once: it was pressed before, in a sheet that was closed since.
      const going = p.buy(item, prices.slice(0, n));
      if (!going) toast(`${item.name} is still being bought. Wait a moment.`);
      const bought = await Promise.resolve(going).catch(() => null);
      busy = false;
      if (asks) return;
      if (bought) done(true); else sheetToo();
    };
    return [
      most ? counter(`How many ${item.name}`, n, most, (to) => { n = to; sheetToo(); }) : null,
      el('p', { class: 'p-says', role: 'status' }, says, most && prices[n - 1] > prices[0] ? ' Each one bought makes the next dearer.' : ''),
      facts(['Costs', asPrice(cost)], ...(most ? [['Purse after', asPrice(d.copper - cost)],
        ['Carrying after', `${after.carried} of ${after.capacity} lb${after.encumbrance === 'unencumbered' ? '' : `, ${after.encumbrance}`}`]] : [['You have', asPrice(d.copper)]])),
      el('button', { type: 'button', class: 'act sheet-act f-main', 'data-keep': 'buy', disabled: !most || busy, 'aria-label': `Buy ${n > 1 ? `${n} \u00d7 ` : ''}${item.name} for ${asPrice(cost)}`, onClick: buy },
        busy ? 'Buying\u2026' : most ? `Buy ${n} for ${asPrice(cost)}` : row.left <= 0 ? 'Sold out' : p.regard().sells ? 'Not enough coin' : 'Not for you'),
      ...about];
  });
}

/* ---------- one shop ---------- */

let only = 'all';
let shownAt = null;          // the shop that choice was made in

function shopPage(p) {
  const { shop, buyer: d } = p;
  if (shownAt !== shop.id) { shownAt = shop.id; only = 'all'; }
  const all = p.wares(d);
  const few = p.within(all);
  const rows = only === 'can' ? all.filter((r) => r.can && r.left > 0) : all;
  const step = p.regard();
  const cart = p.cartWords();
  const { attitude, triesLeft, open, why } = p.door();
  const line = ({ item, price, left, can, dearer, again }) => {
    const gone = left <= 0;
    const far = d && !can && !gone;
    return el('li', {}, el('button', { type: 'button', class: `f-row p-ware${gone ? ' is-gone' : far ? ' is-dear' : ''}`, 'data-ware': item.key, 'data-keep': `ware:${item.key}`, 'aria-haspopup': 'dialog', onClick: () => buySheet(p, shop.id, item.key) },
      itemArt(item), el('span', { class: 'f-row-words' }, el('strong', {}, item.name),
        el('small', { class: 'p-few' }, gone && again ? `${again}.` : [dearer, item.reserve ? 'From under the counter' : '', fewWords(item, p.books)].filter(Boolean).join('. '))),
      el('span', { class: 'f-row-side' }, far ? el('s', {}, asPrice(price)) : asPrice(price), el('small', {}, gone ? 'Sold out' : far ? p.shortBy(price - d.copper) : `${left} left`))));
  };
  return frame('shop', { label: shop.name, at: `shop:${shop.id}`, top: pageTop('shop', 'Market', shop.name, p.redraw, purse(d ? d.copper : null, p.purse)),
    look: [p.regardLine(), el('p', { class: 'fine f-lead' }, [p.keeps(shop) || p.sells(shop), cart ? `New goods ${cart}` : ''].filter(Boolean).join('. '), '.'),
      el('ul', { class: 'f-rows goods-rows' }, rows.map(line)),
      rows.length ? null : el('p', { class: 'fine f-lead' }, all.length ? 'Nothing here is within your purse now.' : 'The shelves are empty.')],
    act: d ? doors(
      door({ id: 'haggle', label: 'Haggle', pic: 'talk', sub: `${p.mood(attitude)[0]}. ${open ? `${triesLeft} ${triesLeft === 1 ? 'try' : 'tries'} left today` : SHUT[why]}`, onClick: () => haggleSheet(p, shop.id) }),
      door({ id: 'sell-here', label: 'Sell here', pic: 'out', sub: 'From your pack', onClick: () => openPage('shop', `sell:${shop.id}`, p.redraw) })) : null,
    foot: d && step.sells ? switcher('What is shown', [['all', `All ${all.length}`], ['can', `I can afford ${few}`]], only, (id) => { only = id; p.redraw(); }) : null });
}

const SHUT = { off: 'Prices are fixed here', regard: 'No offer is heard', floor: 'As low as it goes', caught: 'No more today', tries: 'No more today' };

const haggleSheet = (p, at) => ownSheet('Haggle', (done) => {
  if (p.shop?.id !== at) return el('p', {}, 'This shop has closed.');
  const part = p.hagglePart(p.buyer);
  // The die falls on the screen under this sheet, with what can be added to it.
  part.addEventListener('click', (e) => { if (e.target.closest('[data-way]')) done(null); });
  return part;
});

/* ---------- selling ---------- */

function sellSheet(p, thing) {
  let n = 1;
  let busy = false;
  const veil = thing.veil ?? null;
  return ownSheet(thing.name, (done) => {
    const d = p.buyer;
    const item = d?.inventory.find((x) => x.id === thing.id);
    if (!item) return el('p', { role: 'status' }, 'It is not in your pack any more.');
    if ((item.veil ?? null) !== veil || item.name !== thing.name) return el('p', { role: 'status' }, 'It is not as it was. Look again.');
    const each = p.offer(item);
    const has = countOf(item);
    n = Math.min(n, has);
    if (veil !== null && !(each > 0)) return el('p', {}, `${UNSAID}. It does not look worth anything to a shop.`);
    const price = asPrice(each * n);
    const sell = async () => {
      if (busy) return;
      busy = true;
      sheetToo();
      const sold = await p.sell(item, n, each).catch(() => 0);
      busy = false;
      if (sold) done(true); else sheetToo();
    };
    return [
      veil !== null ? el('p', {}, `${UNSAID}. You get ${price}, for what it looks to be. It may be worth more.`) : null,
      item.equipped || item.attuned ? el('p', { class: 'p-says' }, `${cap([item.equipped && 'in use', item.attuned && 'attuned'].filter(Boolean).join(' and '))} now.`) : null,
      has > 1 ? counter(`How many ${item.name}`, n, has, (to) => { n = to; sheetToo(); }) : null,
      has > 1 ? el('p', { class: 'p-says', role: 'status' }, `You have ${has}. ${asPrice(each)} each.`, ' ', n < has ? el('button', { type: 'button', class: 'f-link', 'data-keep': 'count:all', onClick: () => { n = has; sheetToo(); } }, 'All of them') : null) : null,
      each > 0 ? null : el('p', { class: 'p-says' }, 'A shop gives nothing for it.'),
      facts(['You get', price], ['Purse after', asPrice(d.copper + each * n)]),
      el('button', { type: 'button', class: 'act sheet-act f-main', 'data-keep': 'sell', disabled: busy, onClick: sell,
        'aria-label': `Sell ${has > 1 ? (n === has ? 'all ' : n === 1 ? 'one ' : `${n} `) : ''}${item.name}${veil !== null ? ' as it looks' : ''} for ${price}` },
        busy ? 'Selling\u2026' : `Sell ${has > 1 ? `${n} ` : ''}for ${price}`)];
  }, 'Keep it');
}

function sellPage(p, to) {
  const d = p.buyer;
  const things = d?.inventory || [];
  return frame('sell', { label: 'Sell', at: `shop:${pageOf('shop')}`, top: pageTop('shop', 'Market', to ? `Sell at ${to.name}` : 'Sell', p.redraw, purse(d ? d.copper : null, p.purse)),
    look: things.length ? [el('p', { class: 'fine f-lead' }, 'Gems and art fetch their full worth, anything else half.'),
      el('ul', { class: 'f-rows sell-rows' }, things.map((item) => {
        const each = p.offer(item);
        const veiled = isVeiled(item);
        const n = countOf(item);
        return el('li', {}, el('button', { type: 'button', class: 'f-row p-ware', 'data-sell': item.id, 'data-keep': `sell:${item.id}`, 'aria-haspopup': 'dialog', onClick: () => sellSheet(p, item) },
          itemArt(item), el('span', { class: 'f-row-words' }, el('strong', {}, item.name, n > 1 ? ` \u00d7${n}` : ''), el('small', {}, veiled ? `${UNSAID}.` : [item.equipped && 'In use', item.attuned && 'Attuned'].filter(Boolean).join(', '))),
          el('span', { class: 'f-row-side' }, veiled && !(each > 0) ? el('small', {}, 'No offer') : [asPrice(each), n > 1 ? el('small', {}, 'each') : null])));
      }))] : el('p', { class: 'empty' }, d ? 'Your pack is empty. Whatever you find can be sold here.' : 'No hero of yours is in hand.') });
}

/* ---------- the shops ---------- */

/** Where the party stands, and how its prices run. */
function where({ campaign, sky }) {
  const region = campaign && currentRegion(campaign);
  if (!region) return el('p', { class: 'p-where' }, el('strong', {}, 'The market'), ' ', el('small', {}, 'Prices as marked'));
  const mod = priceModFor(campaign);
  return el('p', { class: 'p-where' }, el('strong', {}, region.name), ' ',
    el('small', {}, `${mod > 1 ? `Dear, prices \u00d7${mod}` : mod < 1 ? `Cheap, prices \u00d7${mod}` : 'Prices as marked'}. Day ${campaign.day}${hourWords(campaign)}${sky ? `, ${sky.summary.toLowerCase()}` : ''}`));
}

function hub(p) {
  const { kept, buyer: d } = p;
  const { character } = getState();
  const shops = kept.map((s) => {
    const rows = p.wares(d, s);
    const can = p.within(rows);
    return el('button', { type: 'button', class: 'f-door p-shop', 'data-shop': s.id, 'data-keep': `shop:${s.id}`, onClick: () => openPage('shop', s.id, p.redraw) },
      scene('shops', s.type), el('span', { class: 'f-door-words' }, el('strong', {}, s.name), el('small', {}, `${p.sells(s)}.`),
        d ? el('small', {}, !p.serves(s) ? 'You are not served here' : can ? `You can afford ${can} of ${rows.length}` : rows.some((r) => r.left > 0) ? 'Nothing within your purse' : 'Nothing left to buy') : null));
  });
  const worth = d ? sum(d.inventory.map((x) => p.offer(x) * countOf(x))) : 0;
  const off = session.isOpen() && session.trading() === 'off';
  const box = frame('market', { label: 'Market', top: packTop(d ? d.copper : null, p.purse),
    look: [kept.length ? el('nav', { class: 'p-shops', 'aria-label': 'Open shops' }, shops) : p.noShop(),
      d ? null : el('p', { class: 'fine f-lead' }, 'No hero of yours is in hand, so nothing can be bought.')],
    act: d ? doors(
      door({ id: 'sell', label: 'Sell', pic: 'out', sub: d.inventory.length ? `${d.inventory.length} thing${d.inventory.length === 1 ? '' : 's'}${worth ? `, about ${asPrice(worth - (worth > 100 ? worth % 100 : 0))}` : ''}` : 'Your pack is empty', onClick: () => openPage('shop', 'sell', p.redraw) }),
      door({ id: 'chest', label: 'Party chest', pic: 'pack', sub: off ? 'The DM has trading switched off' : chestLine(character), onClick: () => (off ? ownSheet('Party chest', () => el('p', {}, 'The DM has trading switched off. Nothing goes in or out now.')) : builder({ from: character.id, to: CHEST })) })) : null });
  box.querySelector('.f-top').after(where(p));
  return box;
}

export function marketPhone(p, page) {
  if (page === 'sell' || page?.startsWith('sell:')) return sellPage(p, p.shop);
  if (page && p.shop) return shopPage(p);
  if (page) return frame('shop', { label: 'Market', top: pageTop('shop', 'Market', 'Closed', p.redraw), look: el('p', { class: 'empty', role: 'status' }, 'This shop has closed.') });
  return hub(p);
}
