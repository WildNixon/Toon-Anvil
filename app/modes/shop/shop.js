/**
 * Shop mode - buying, selling, and where the money went.
 *
 * Every transaction is an event, so the Chronicle can tell your DM that you
 * spent 340 GP on rope and antitoxin and none on armour.
 */

import { getState, el, inTurn, keeping, sign, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import { log, logAfter, logOf } from '../../core/events.js';
import { d20, fmt } from '../../core/dice.js';
import { fromCopper, toCopper, COIN_CP } from '../../core/rules2024.js';
import { saveCharacter, go } from '../../app.js';
import { asPrice, haggleRules, haggled, repute, unitPrice, sellBack } from './pricing.js';
import {
  SHOP_TYPES, SETTLEMENT, carry, editShelf, loadCatalog, makeShop, onShelf, shopsOf, standing, standingOf,
} from './stock.js';
import { aboutItem } from './describe.js';
import { askMade, smithy } from './magic.js';
import { wordRow } from '../sheet/words.js';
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
let books = null;
let unsubscribe = null;

export async function render(root) {
  container = root;
  catalog = await loadCatalog();
  campaign = await activeCampaign();
  await readShops();
  if (!dmTables) dmTables = await dataFile('dm-tables.json', null);
  if (!books) books = await smithy().catch(() => null);
  draw();

  // The DM's Deck turns a region's price dial or moves the party, or the DM
  // accepts a new magic item; an open Market must feel it without a reload.
  // The shop already on screen keeps its stock: new goods come with a new one.
  if (unsubscribe) unsubscribe();
  unsubscribe = live.subscribe(['campaigns', 'custom-items', 'shops', 'events'], async ({ changes, gap }) => {
    if (container.dataset.rendered !== 'shop') {
      unsubscribe?.(); unsubscribe = null; return;
    }
    if (gap || changes.some((c) => c.kind === 'custom-items')) {
      catalog = await loadCatalog();
      books = await smithy().catch(() => books);
    }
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

/** What a counter is worked out from: what was sold there, and the haggling. */
const shopLog = () => logOf(['purchase', 'haggle']);

/** A kept shop that has gone, or is another campaign's, leaves the counter. */
async function readShops() {
  const was = kept.some((s) => s.id === shop?.id);
  const [all, log_] = await Promise.all([
    db.list('shops').catch(() => null), shopLog().catch(() => events)]);
  events = log_;
  if (!all) return;
  kept = shopsOf(all, campaign);
  if (was) shop = kept.find((s) => s.id === shop.id) || null;
}

const counter = () => standing(shop, events, getState().characterId, campaign?.day ?? null);
/** What the shop thinks of the party, as a step with its price and its manners. */
const regard = () => repute(standingOf(shop));
const onShow = () => JSON.stringify([kept.map((s) => [s.id, s.name]),
  shop && [counter(), standingOf(shop), haggleRules(shop), onShelf(shop).length]]);

function draw() {
  container.innerHTML = '';
  container.append(purseBar());
  container.append(whereabouts());
  const open = keptPanel();
  if (open) container.append(open);
  if (shop) container.append(stockPanel());
  container.append(generatorPanel());
  const { derived } = getState();
  if (derived) container.append(sellPanel(derived), adjustPanel());
}

/* ------------------------------------------------------------------ */
/* the purse                                                           */
/* ------------------------------------------------------------------ */

/** What is in the purse, coin by coin, as it is really held. */
function coins(currency, copper) {
  const held = ['pp', 'gp', 'ep', 'sp', 'cp'].map((c) => [c, Number(currency?.[c]) || 0]).filter(([, n]) => n > 0);
  // Coins that do not add up are not shown as if they did.
  const list = held.length && toCopper(currency) === copper ? held
    : fromCopper(copper).split(', ').map((t) => { const [n, c] = t.split(' '); return [c.toLowerCase(), Number(n)]; });
  return el('span', { class: 'coins' }, list.map(([c, n], i) => [
    i ? ' ' : null, el('span', { class: 'coin', 'data-coin': c }, `${n.toLocaleString()} ${c.toUpperCase()}`)]).flat());
}

/** Always in sight: it stays under the bars at the top while you browse. */
function purseBar() {
  const { character, derived } = getState();
  const bar = el('div', { class: 'purse-bar' });
  const top = document.querySelector('.chrome')?.offsetHeight;
  if (top) bar.style.setProperty('--under', `${top}px`);
  if (!derived) {
    bar.append(el('span', {}, 'No character selected, so nothing can be bought.'),
      el('button', { class: 'act small', onClick: () => go('build') }, 'Go to Build'));
    return bar;
  }
  bar.append(el('strong', {}, 'Purse'), ' ', coins(character?.currency, derived.copper));
  return bar;
}

/**
 * Where the party stands, and what that does to prices - the campaign's
 * world reaching the player's counter. In-world facts only: the day, the
 * sky, the multiplier. Nothing here is a control.
 * And what the pack weighs, which is what a purchase adds to.
 */
function whereabouts() {
  const { derived } = getState();
  const line = el('p', { class: 'market-where' });
  if (derived) {
    line.append(el('span', {}, `Carrying ${derived.carried} / ${derived.capacity} lb${
      derived.encumbrance && derived.encumbrance !== 'unencumbered' ? `, ${derived.encumbrance}` : ''}. `));
  }
  const region = currentRegion(campaign);
  if (!campaign || !region) return line;
  const mod = priceModFor(campaign);
  const sky = weatherFor(dmTables,
    { seed: campaign.seed, day: campaign.day, region });
  line.append(
    el('strong', { class: mod > 1 ? 'is-dear' : mod < 1 ? 'is-cheap' : '' }, `Prices in ${region.name}: ×${mod}`),
    ` ${mod > 1 ? 'Dear. ' : mod < 1 ? 'Cheap. ' : ''}`,
    `It is day ${campaign.day}${sky ? `, ${sky.summary.toLowerCase()}` : ''}.`);
  return line;
}

/* ------------------------------------------------------------------ */

/** Three words for each kind of shop, on its sign. */
const TRADE = { general: 'Rope, rations and lamp oil', smith: 'Blades, mail and shields',
  alchemist: 'Potions, acids and oils', arcane: 'Wonders, at a price' };
const keeps = (s) => [s.vendor && `${s.vendor} at the counter`, SETTLEMENT[s.size]?.label].filter(Boolean).join(', ');

function generatorPanel() {
  const type = el('select', { 'data-keep': 'market:type' });
  for (const [k, v] of Object.entries(SHOP_TYPES)) {
    type.append(el('option', { value: k }, v.label));
  }
  const size = el('select', { 'data-keep': 'market:size' });
  for (const [k, v] of Object.entries(SETTLEMENT)) {
    size.append(el('option', { value: k, selected: k === 'town' }, v.label));
  }
  const body = [el('div', { class: 'find-shop' }, wrap('Shop type', type), wrap('Settlement', size),
    el('button', { class: `act${shop ? ' ghost' : ''}`, onClick: () => { generate(type.value, size.value); } },
      'Generate stock'))];
  if (shop || kept.length) {
    return el('details', { class: 'more find-fold', 'data-keep': 'market:find', 'data-opened': 'false' },
      el('summary', {}, 'Look for another shop'), el('div', { class: 'panel rivets' }, body));
  }
  return el('div', { class: 'panel rivets accent' }, el('span', { class: 'lvl accent' }, 'Market'),
    el('h3', {}, 'Which shop do you walk into?'), body);
}

function wrap(label, control) {
  return el('label', { class: 'field' }, label, control);
}

function generate(typeKey, sizeKey) {
  shop = makeShop(catalog, typeKey, sizeKey, { campaignId: campaign?.id || null });
  // A shop on a player's own screen has no DM to say how it regards anybody,
  // so it keeps nothing back: what nobody could ever be shown is not stock.
  if (session.isOpen() && !session.isDm()) shop = editShelf(shop, { op: 'holdBack', on: false });
  toast(`${shop.name} - ${onShelf(shop).length} items in stock`);
  draw();
}

/** The shops that are written down: the DM's at a table, your own alone. */
function keptPanel() {
  if (!kept.length) return null;
  return el('nav', { class: 'open-shops', 'aria-label': 'Open shops' },
    el('span', { class: 'open-label' }, 'Open shops'),
    kept.map((s) => el('div', { class: 'shop-sign' },
      el('button', {
        'aria-pressed': String(shop?.id === s.id),
        onClick: () => { shop = s; draw(); },
      }, s.name),
      el('small', {}, TRADE[s.type] || 'Goods of all sorts'))));
}

async function keepShop() {
  // Whether the dearest were held back was a choice about the draft, and is not kept with the shop.
  const { holdBack, ...asStocked } = shop;
  try { await db.put('shops', asStocked); } catch (err) {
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

const KINDS = { weapon: 'Weapon', armor: 'Armour', gear: 'Gear', magic: 'Magic' };
let withinPurse = false;
/** Said in the coin people count in: nobody needs the coppers they lack. */
const shortBy = (cp) => `${cp < 100 ? fromCopper(cp) : `${Math.ceil(cp / 100).toLocaleString()} GP`} short`;

function stockPanel() {
  const { derived } = getState();
  const { left, attitude } = counter();
  const mine = !session.isOpen() || session.isDm();
  const isKept = kept.some((s) => s.id === shop.id);

  const panel = el('div', { class: 'panel rivets accent stall' });
  panel.append(el('div', { class: 'awning', 'aria-hidden': 'true' }));
  panel.append(el('div', { class: 'stall-sign' },
    el('h3', {}, shop.name), el('p', {}, keeps(shop) || TRADE[shop.type] || '')));
  if (!mine && !isKept) {
    panel.append(el('p', { class: 'muted' },
      'This shop is on your screen only. The DM can open one for everybody.'));
  }
  const step = regard();
  if (step.id !== 'neutral') {
    panel.append(el('p', { class: 'stall-regard', 'data-repute': step.id },
      el('strong', {}, step.label), `: ${shop.vendor || 'the keeper'} ${step.says}.`));
  }
  panel.append(hagglePart(attitude, derived));

  const rows = onShelf(shop).map((item) => {
    const price = unitPrice(item.priceCp, attitude, priceModFor(campaign), standingOf(shop));
    return { item, price, left: left[item.key], can: derived ? derived.copper >= price : false };
  });
  const within = rows.filter((r) => r.can && r.left > 0).length;
  if (derived && rows.length > 6) {
    panel.append(el('div', { class: 'stall-tools' },
      el('span', {}, within ? `You can afford ${within} of ${rows.length}.` : 'Nothing here is within your purse.'),
      within && within < rows.length ? el('button', { class: 'switch', role: 'switch', 'aria-checked': String(withinPurse),
        onClick: () => { withinPurse = !withinPurse; draw(); } }, 'Only what I can afford') : null));
  }

  const table = el('table', { class: 'goods' });
  table.innerHTML = '<thead><tr><th>Item</th><th>Kind</th><th>Price</th><th>Left</th><th><span class="vh">Buy</span></th></tr></thead>';
  const body = el('tbody', {});
  for (const { item, price, left: n, can } of rows) {
    if (withinPurse && within && !(can && n > 0)) continue;
    const short = derived && !can && n > 0 ? shortBy(price - derived.copper) : '';
    body.append(el('tr', { class: n <= 0 ? 'is-gone' : can ? '' : 'is-dear' },
      el('td', {}, item.name, item.reserve ? el('small', {}, 'From under the counter') : null),
      el('td', {}, [KINDS[item.kind] || item.kind, item.rarity].filter(Boolean).join(', ')),
      el('td', {}, asPrice(price), short ? el('small', {}, short) : null),
      el('td', {}, String(n)),
      el('td', {}, el('button', {
        class: `act small ${can ? '' : 'ghost'}`,
        disabled: !derived || n <= 0 || !step.sells,
        title: !step.sells ? 'You are not served here' : n <= 0 ? 'Sold out' : can ? '' : 'Not enough coin',
        'aria-label': `Buy ${item.name} for ${asPrice(price)}`,
        onClick: () => buy(item, price),
      }, 'Buy'))));
    const words = item.kind === 'weapon' && wordRow(`${shop.id}|${item.key}`, item);
    if (words) body.append(el('tr', { class: 'goods-words' }, el('td', { colspan: '5' }, words)));
    body.append(el('tr', { class: 'goods-about' }, el('td', { colspan: '5' },
      aboutItem(`about:${shop.id}:${item.key}`, item, books))));
  }
  table.append(body);
  panel.append(el('div', { class: 'scroll-x' }, table));
  if (mine) {
    panel.append(el('div', { class: 'btnrow stall-foot' }, el('button', {
      class: 'act ghost small', onClick: isKept ? closeShop : keepShop,
    }, isKept ? 'Close this shop' : 'Keep this shop'),
    el('span', { class: 'muted' }, isKept ? 'It is kept: its goods and what is sold stay.' : 'Kept, it is still here next time.')));
  }
  return panel;
}

/** What haggling has come to, what the last try was, and one more try if there is one. */
function hagglePart(attitude, derived) {
  const who = shop.vendor || 'The keeper';
  const rules = haggleRules(shop);
  const step = regard();
  const { triesLeft } = counter();
  const last = events.filter((e) => e.type === 'haggle' && e.payload?.shopId === shop.id
    && e.characterId === getState().characterId).at(-1)?.payload;
  const mood = attitude > 0 ? [`${attitude}% off for you`, 'ok'] : attitude < 0 ? [`${-attitude}% dearer for you`, 'bad'] : ['Asking the full price', ''];
  // Why there is no more haggling, in the order a player would ask.
  const shut = !rules.on ? `${who} does not haggle. The price asked is the price.`
    : !step.haggles ? `${who} will not hear an offer from you.`
      : attitude >= rules.most && rules.most > 0 ? `${who} will go no lower than ${rules.most}% off.`
        : rules.most <= 0 ? `${who} does not come down.`
          : triesLeft <= 0 ? `${who} has heard enough for today.` : '';
  return el('div', { class: 'haggle' },
    el('div', {}, el('strong', { 'data-mood': mood[1] }, mood[0]),
      el('span', {}, shut || (last
        ? `You rolled ${last.roll} against ${last.dc}. ${who} ${last.success ? 'softened' : 'bristled'}.`
        : `Win and ${who} comes down. Lose and the price goes up.`))),
    shut ? null : el('div', { class: 'haggle-try' }, el('button', { class: 'act ghost small', onClick: haggle }, 'Haggle'),
      el('small', {}, [derived ? `Persuasion ${sign(derived.skills.persuasion.mod)}` : null,
        `${triesLeft} ${triesLeft === 1 ? 'try' : 'tries'} left today`].filter(Boolean).join(', '))));
}

async function haggle() {
  const { derived } = getState();
  if (!derived) return toast('Select a character first', 'bad');
  // The DM may have shut it since this was drawn, and another screen of
  // this hero's may have used the last try.
  events = await shopLog().catch(() => events);
  const rules = haggleRules(shop);
  const { attitude: now, triesLeft } = counter();
  if (!rules.on || !regard().haggles || triesLeft <= 0 || now >= rules.most) {
    draw();
    return toast('There is no more haggling here today', 'warn');
  }
  const mod = derived.skills.persuasion.mod;
  const r = d20({ mod });
  const dc = 12 + Math.floor(Math.random() * 5);
  const won = r.total >= dc;
  const attitude = haggled(now, won, r.nat, rules.most);
  await log('haggle', stampDay({
    vendor: shop.name, shopId: shop.id, roll: r.total, dc, success: won, attitude,
  }, campaign));
  events = await shopLog().catch(() => events);
  toast(`Persuasion ${fmt(r)} vs DC ${dc} - ${won ? 'they soften' : 'they bristle'}`,
    won ? 'ok' : 'bad');
  draw();
  return null;
}

// A second thing bought while the first is paid for is bought after it. The
// same one pressed twice is one.
const paying = inTurn();
const buy = (item, priceCp) => paying(() => pay(item, priceCp), item.key);

async function pay(item, priceCp) {
  const { derived } = getState();
  if (!derived) return toast('Select a character first', 'bad');
  if (!regard().sells) return toast('You are not served here', 'bad');
  if (derived.copper < priceCp) return toast('Not enough coin', 'bad');
  // Somebody else may have had the last one since this was drawn.
  events = await shopLog();
  if (counter().left[item.key] <= 0) {
    draw();
    return toast(`The last ${item.name} has been sold`, 'bad');
  }

  // "Weapon, +1" is a longsword or a bow: said before the coin goes.
  let bought = carry(item, priceCp);
  if (item.kind === 'magic') {
    const books = await smithy().catch(() => null);
    if (books) bought = await askMade(bought, books);
    if (!bought) return null;
    // The question may have stood a while: the last one may be sold, and the
    // DM may have changed what the shop thinks of the party meanwhile.
    events = await shopLog();
    const still = shop && onShelf(shop).find((i) => i.key === item.key);
    const now = still && regard().sells
      ? unitPrice(still.priceCp, counter().attitude, priceModFor(campaign), standingOf(shop)) : null;
    if (now !== priceCp || counter().left[item.key] <= 0 || getState().derived.copper < priceCp) {
      draw();
      return toast(`${item.name} can no longer be bought`, 'bad');
    }
  }

  await saveCharacter((c) => {
    c.currency = subtractCoins(c.currency || {}, priceCp);
    c.inventory = [...(c.inventory || []), bought];
    return c;
  });
  toast(`Bought ${bought.name} for ${asPrice(priceCp)}`, 'ok');
  // Stamped with the campaign's day so the Deck's spending chart has a
  // real x-axis - unstamped, every purchase piled up at day zero.
  await logAfter('purchase', stampDay({
    item: bought.name, price: asPrice(priceCp), priceCp,
    vendor: shop.name, shopId: shop.id, stockKey: item.key, kind: item.kind,
  }, campaign), { campaignId: campaign?.id });
  events = await shopLog().catch(() => events);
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

/** How many of it there are. A stack from before counts were kept is one. */
const countOf = (item) => Math.max(1, Math.floor(Number(item.qty)) || 1);

function sellPanel(derived) {
  const panel = el('div', { class: 'panel rivets' }, el('span', { class: 'lvl' }, 'Sell from your pack'));
  if (!derived.inventory.length) {
    panel.append(el('p', { class: 'muted' }, 'Your pack is empty. Whatever you find can be sold here.'));
    return panel;
  }
  panel.append(el('p', { class: 'muted' }, 'Gems and art fetch their full worth, anything else half.'));
  const row = (item) => {
    // A gem or a painting fetches all it is worth, anything else half (SRD),
    // scaled by where you are standing - a cheap region buys cheap too.
    const back = sellBack(item.valueGp ? item.valueGp * 200 : item.costCp, priceModFor(campaign));
    const n = countOf(item);
    const press = (many, words) => el('button', { class: 'act ghost small',
      'aria-label': words.replace(' for ', ` ${item.name} for `),
      onClick: () => sell(item, many, back) }, words);
    return el('li', {},
      el('span', {}, item.name, n > 1 ? el('b', { class: 'pack-count' }, ` ×${n}`) : null,
        item.equipped ? el('small', {}, 'in use') : null),
      n > 1 ? el('span', { class: 'pack-sell' }, press(1, `Sell one for ${asPrice(back)}`),
        press(n, `Sell all for ${asPrice(back * n)}`)) : press(1, `Sell for ${asPrice(back)}`));
  };
  const list = derived.inventory;
  panel.append(el('ul', { class: 'pack-lines' }, list.slice(0, 8).map(row)));
  if (list.length > 8) {
    panel.append(el('details', { class: 'more', 'data-keep': 'market:pack', 'data-opened': 'false' },
      el('summary', {}, `${list.length - 8} more in the pack`), el('ul', { class: 'pack-lines' }, list.slice(8).map(row))));
  }
  return panel;
}

/** Coin that came or went with no shop in it: a reward, a bribe, a bet. */
function adjustPanel() {
  const key = `purse:${getState().characterId}`;         // an amount is meant for one hero
  const amt = el('input', { type: 'number', value: '10', min: '0', 'aria-label': 'How much coin', 'data-keep': key });
  const coin = el('select', { 'aria-label': 'Which coin', 'data-keep': `${key}:coin` });
  for (const c of ['cp', 'sp', 'gp', 'pp']) {
    coin.append(el('option', { value: c, selected: c === 'gp' }, c.toUpperCase()));
  }
  const by = (way) => () => adjustPurse(way * Math.round(+amt.value * COIN_CP[coin.value]));
  return el('div', { class: 'purse-adjust' }, el('span', {}, 'Coin from elsewhere'), amt, coin,
    el('button', { class: 'act ghost small', onClick: by(1) }, 'Gain'),
    el('button', { class: 'act ghost small', onClick: by(-1) }, 'Lose'));
}

async function adjustPurse(cp) {
  if (!cp) return;
  const { derived } = getState();
  const next = Math.max(0, derived.copper + cp);
  await saveCharacter((c) => {
    c.currency = subtractCoins(c.currency || {}, derived.copper - next);
    return c;
  });
  await logAfter('gold_change', stampDay({ delta: cp, total: fromCopper(next) },
    campaign), { campaignId: campaign?.id });
  draw();
}

let selling = false;

/** Sell `many` of a stack, each for `eachCp`. */
async function sell(item, many, eachCp) {
  if (selling) return;
  selling = true;
  let sold = 0;
  try {
    await saveCharacter((c) => {
      // As the pack is now: a drop on another screen may have left fewer.
      const mine = (c.inventory || []).find((i) => i.id === item.id);
      sold = mine ? Math.min(many, countOf(mine)) : 0;
      if (!sold) return c;
      if (sold < countOf(mine)) mine.qty = countOf(mine) - sold;
      else c.inventory = c.inventory.filter((i) => i !== mine);
      c.currency = subtractCoins(c.currency || {}, -sold * eachCp);
      return c;
    });
    if (sold) {
      const priceCp = sold * eachCp;
      const price = asPrice(priceCp);
      const what = `Sold ${sold > 1 ? `${sold} × ` : ''}${item.name} for ${price}`;
      toast(what, 'ok');
      await logAfter('sale', stampDay({ item: item.name, price, priceCp, qty: sold }, campaign),
        { campaignId: campaign?.id, summary: what });
    } else toast(`${item.name} is not in your pack any more`, 'warn');
  } finally { selling = false; }
  draw();
}
