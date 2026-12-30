/**
 * Shop mode - buying, selling, and where the money went.
 *
 * Every transaction is an event, so the Chronicle can tell your DM that you
 * spent 340 GP on rope and antitoxin and none on armour.
 *
 * A player buys here and makes nothing here: every shop is one the DM opened,
 * in World (dm/shops.js), also when one person plays both.
 */

import { getState, el, inTurn, keeping, sign, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import { heard, log, logAfter, logAll, logOf } from '../../core/events.js';
import { fmt } from '../../core/dice.js';
import { tiltWords } from '../../core/tilts.js';
import { cardModel, pushRollCard } from '../../ui/components/rollcard.js';
import { offerDice } from '../sheet/extras.js';
import { COIN_CP, fromCopper, subtractCoins, toCopper } from '../../core/rules2024.js';
import { readHeroes } from '../../core/hand.js';
import { saveCharacter, go } from '../../app.js';
import { isVeiled, UNSAID } from '../../core/veil.js';
import { screenIn } from '../../core/places.js';
import { never } from '../../ui/cards.js';
import { isPhone, openPage, pageOf, sheetToo } from '../../ui/frame.js';
import { askSheet } from '../../ui/kit.js';
import { asPrice, haggleRules, offerFor, repute } from './pricing.js';
import {
  WAYS, addedAfter, askingPrice, boughtUp, comesBack, haggleDoor, haggleEvent, hereOf, nextCart, purchaseEvent, regardNow, tradeOf, tryHaggle,
} from './market.js';
import {
  SETTLEMENT, carry, onShelf, shopsOf, standing, standingOf,
} from './stock.js';
import { aboutItem } from './describe.js';
import { askMade, smithy } from './magic.js';
import { wordRow } from '../sheet/words.js';
import * as session from '../../core/session.js';
import { marketPhone, ownSheet } from './phone.js';
import {
  activeCampaign, currentRegion, priceModFor, stampDay,
} from '../../core/campaign.js';
import { weatherFor } from '../../core/weather.js';
import { hourWords } from '../../core/worldtime.js';
import { dataFile } from '../../core/db.js';
import * as live from '../../core/live.js';
import { ART, coinArt, itemArt, landScene, scene } from '../../ui/art.js';

export const title = 'Market';

let container = null;
let shop = null;
let kept = [];
let events = [];
let campaign = null;
let dmTables = null;
let books = null;
let unsubscribe = null;

export async function render(root) {
  container = root;
  const feed = live.fromHere();
  elsewhere = null;
  campaign = await activeCampaign();
  await readShops();
  if (!dmTables) dmTables = await dataFile('dm-tables.json', null);
  if (!books) books = await smithy().catch(() => null);
  draw();

  // The DM's Deck turns a region's price dial or moves the party, or the DM
  // accepts a new magic item; an open Market must feel it without a reload.
  if (unsubscribe) unsubscribe();
  unsubscribe = feed.subscribe(['campaigns', 'custom-items', 'shops', 'events'], async ({ changes, gap }) => {
    if (container.dataset.rendered !== 'shop') {
      unsubscribe?.(); unsubscribe = null; return;
    }
    if (gap || changes.some((c) => c.kind === 'custom-items')) {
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

const counter = () => standing(shop, events, getState().characterId, hereOf(campaign).day);
/** What the shop thinks of the party now, as a step with its price and its manners. */
const regard = () => repute(regardNow(shop, events).now);
/** What is asked of the hero in hand for one thing on this shelf. */
const asked = (item) => askingPrice(shop, item, events, hereOf(campaign), getState().characterId);
const door = () => haggleDoor(shop, events, getState().characterId, hereOf(campaign).day);
/** What a phone says of a shop before you go in: what it is, whether it serves you, and each price and count. */
const onSign = (s) => [s.type, regardNow(s, events), wares(null, s).map(({ price, left }) => [price, left])];
const onShow = () => JSON.stringify([kept.map((s) => [s.id, s.name]), isPhone() && !shop && kept.map(onSign),
  shop && [counter(), regardNow(shop, events), haggleRules(shop), door(), onShelf(shop).map(asked)]]);

let wide = false;                // how it was drawn last
globalThis.addEventListener?.('hashchange', () => { if (screenIn(location.hash.slice(1)) !== 'shop') wide = false; });
const turned = () => { const was = wide; wide = false; return was; };
function draw() {
  if (isPhone()) { drawPhone(); return; }
  wide = true;
  container.innerHTML = '';
  container.append(purseBar());
  // One wide picture at a time: with a stall open, the stall is where you are.
  const land = campaign && !(shop && ART.shops[2].includes(shop.type)) && landScene(currentRegion(campaign)?.terrain);
  if (land) container.append(land);
  container.append(whereabouts());
  const open = keptPanel();
  if (open) container.append(open);
  if (shop) container.append(stockPanel());
  if (!kept.length) container.append(noShop());
  const { derived } = getState();
  if (derived) container.append(sellPanel(derived), adjustPanel());
}

/** The page that is open says which shop this is about: its own, or the one the pack is sold to. */
function drawPhone() {
  // A tablet that was turned with a shop open stands in that shop.
  if (turned() && shop && pageOf('shop')?.replace(/^sell:/, '') !== shop.id) { openPage('shop', shop.id, draw); return; }
  const page = pageOf('shop');
  shop = kept.find((s) => s.id === page?.replace(/^sell:/, '')) || null;
  container.replaceChildren(marketPhone(parts, page));
  sheetToo();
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
    i ? ' ' : null, el('span', { class: 'coin', 'data-coin': c }, coinArt(c), `${n.toLocaleString()} ${c.toUpperCase()}`)]).flat());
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
    `It is day ${campaign.day}${hourWords(campaign)}${sky ? `, ${sky.summary.toLowerCase()}` : ''}.`);
  return line;
}

let elsewhere = null;        // draws the screen the purse was opened from, when that is not this one
/** The purse coin by coin, and coin that went with no shop in it. The Pack opens it too. */
export function purseSheet(again = null) {
  elsewhere = again;
  // From the Pack this screen may never have been drawn, or was left days ago.
  activeCampaign().then((c) => { campaign = c; }).catch(() => {});
  return ownSheet('Your purse', () => {
    const { character, derived } = getState();
    return derived ? [el('p', { class: 'purse-held' }, derived.copper ? coins(character?.currency, derived.copper) : 'No coin at all.'), adjustPanel()] : el('p', {}, 'No hero of yours is in hand.');
  });
}

/* ------------------------------------------------------------------ */

/** Three words for each kind of shop, on its sign. */
const TRADE = { general: 'Rope, rations and lamp oil', smith: 'Blades, mail and shields',
  alchemist: 'Potions, acids and oils', arcane: 'Wonders, at a price' };
const keeps = (s) => [s.vendor && `${s.vendor} at the counter`, SETTLEMENT[s.size]?.label].filter(Boolean).join(', ');

/** No shop is open. A table waits for its DM; one who plays alone opens it from the DM's seat. */
function noShop() {
  const alone = !session.isOpen();
  return el('div', { class: 'panel rivets accent' }, el('span', { class: 'lvl accent' }, 'Market'),
    scene('empty', 'no-shop'), el('h3', {}, 'No shop is open'),
    el('p', { class: 'muted' }, alone ? 'Shops are made at the DM\'s desk. You play alone, so that is you as well.'
      : 'The DM opens the shops. The next one shows here by itself.'),
    alone ? el('div', { class: 'btnrow' }, el('button', { class: 'act', onClick: toTheDesk }, 'Open a shop as the DM')) : null);
}

/** To the DM's seat, at the shops of the World. */
async function toTheDesk() {
  const { openAt } = await import('../dm/shared.js');
  await session.setLocalRole('dm');
  openAt('dm-world', { tab: 'shops' });
}

/** The shops the DM has opened. */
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

/* ------------------------------------------------------------------ */

const KINDS = { weapon: 'Weapon', armor: 'Armour', gear: 'Gear', magic: 'Magic' };
let withinPurse = false;
/** Said in the coin people count in: nobody needs the coppers they lack. */
const shortBy = (cp) => `${cp < 100 ? fromCopper(cp) : `${Math.ceil(cp / 100).toLocaleString()} GP`} short`;

/** When goods come in next: "in 3 days", or nothing where no days are counted. */
function cartWords(at = shop) {
  const { day } = hereOf(campaign);
  const cart = nextCart(at, day);
  return cart === null ? '' : `in ${cart - day} ${cart - day === 1 ? 'day' : 'days'}`;
}

/** What the shop thinks of the party, where that is worth a line. */
function regardLine() {
  const step = regard();
  const { raised } = regardNow(shop, events);
  if (step.id === 'neutral' && !raised) return null;
  // Good custom moves the price, and never what is kept for friends: only the DM's own number does.
  const does = raised && !repute(standingOf(shop)).reserve ? step.asks || step.says : step.says;
  return el('p', { class: 'stall-regard', 'data-repute': step.id },
    el('strong', {}, step.label), `: ${shop.vendor || 'the keeper'} ${does}${raised ? ', for good custom' : ''}.`);
}

/** Everything on this shelf, with what it costs this hero, how many are left, and whether the purse reaches. */
function wares(derived, at = shop) {
  const { left } = standing(at, events, getState().characterId, hereOf(campaign).day);
  return onShelf(at).map((item) => {
    const { priceCp: price, demand } = askingPrice(at, item, events, hereOf(campaign), getState().characterId);
    return { item, price, demand, left: left[item.key], can: derived ? derived.copper >= price : false,
      dearer: boughtUp(demand), again: left[item.key] <= 0 && cartWords(at) ? whenBack(item, cartWords(at)) : '' };
  });
}
const within = (rows) => rows.filter((r) => r.can && r.left > 0).length;

/** What each of the next `n` costs. One that is bought can make the next dearer. */
function pricesOf(item, n) {
  const { characterId } = getState();
  const told = [...events];
  return Array.from({ length: n }, () => {
    const { priceCp } = askingPrice(shop, item, told, hereOf(campaign), characterId);
    told.push(purchaseEvent({ shop, row: item, priceCp, characterId }, campaign));
    return priceCp;
  });
}

function stockPanel() {
  const { derived } = getState();
  const next = cartWords();

  const panel = el('div', { class: 'panel rivets accent stall' });
  panel.append(el('div', { class: 'awning', 'aria-hidden': 'true' }));
  const front = scene('shops', shop.type);
  if (front) panel.append(front);
  panel.append(el('div', { class: 'stall-sign' },
    el('h3', {}, shop.name), el('p', {}, keeps(shop) || TRADE[shop.type] || ''),
    next ? el('p', { class: 'stall-cart' }, `Goods come in every ${tradeOf(shop).every} days, next ${next}.`) : null));
  const step = regard();
  const custom = regardLine();
  if (custom) panel.append(custom);
  panel.append(hagglePart(derived));

  const rows = wares(derived);
  const some = within(rows);
  if (derived && rows.length > 6) {
    panel.append(el('div', { class: 'stall-tools' },
      el('span', {}, some ? `You can afford ${some} of ${rows.length}.` : 'Nothing here is within your purse.'),
      some && some < rows.length ? el('button', { class: 'switch', role: 'switch', 'aria-checked': String(withinPurse),
        onClick: () => { withinPurse = !withinPurse; draw(); } }, 'Only what I can afford') : null));
  }

  const table = el('table', { class: 'goods' });
  table.innerHTML = '<thead><tr><th>Item</th><th>Kind</th><th>Price</th><th>Left</th><th><span class="vh">Buy</span></th></tr></thead>';
  const body = el('tbody', {});
  for (const { item, price, demand, left: n, can } of rows) {
    if (withinPurse && some && !(can && n > 0)) continue;
    const short = derived && !can && n > 0 ? shortBy(price - derived.copper) : '';
    body.append(el('tr', { class: n <= 0 ? 'is-gone' : can ? '' : 'is-dear' },
      el('td', {}, itemArt(item), item.name, item.reserve ? el('small', {}, 'From under the counter') : null,
        n <= 0 && next ? el('small', { 'data-back': comesBack(item) }, whenBack(item, next)) : null,
        n > 0 && boughtUp(demand) ? el('small', { class: 'dearer' }, boughtUp(demand)) : null),
      el('td', {}, [KINDS[item.kind] || item.kind, item.rarity].filter(Boolean).join(', ')),
      el('td', {}, asPrice(price), short ? el('small', {}, short) : null),
      el('td', {}, String(n)),
      el('td', {}, el('button', {
        class: `act small ${can ? '' : 'ghost'}`,
        disabled: !can || n <= 0 || !step.sells,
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
  return panel;
}

/** What a thing that is sold out says about itself. */
const whenBack = (item, next) => ({ yes: `More ${next}`, perhaps: 'It may come back' })[comesBack(item)]
  || (item.qty > 1 ? 'All sold, and no more will come' : 'There was only the one');

/** How this keeper asks now, and whether that is good news. */
const mood = (attitude) => (attitude > 0 ? [`${attitude}% off for you`, 'ok'] : attitude < 0 ? [`${-attitude}% dearer for you`, 'bad'] : ['Asking the full price', '']);

/** What haggling has come to, what the last try was, and one more by any way still open. */
function hagglePart(derived) {
  const who = shop.vendor || 'The keeper';
  const { most } = haggleRules(shop);
  const { open, why, attitude, triesLeft, advantage, ways } = door();
  const last = events.filter((e) => e.type === 'haggle' && e.payload?.shopId === shop.id
    && e.characterId === getState().characterId).at(-1)?.payload;
  const [asks, look] = mood(attitude);
  const shut = { off: `${who} does not haggle. The price asked is the price.`,
    regard: `${who} will not hear an offer from you.`,
    floor: most > 0 ? `${who} will go no lower than ${most}% off.` : `${who} does not come down.`,
    caught: `${who} caught you in a lie, and will hear no more from you today.`,
    tries: `${who} has heard enough for today.` }[why];
  const failed = Object.keys(WAYS).filter((way) => !ways[way].open).map((way) => WAYS[way]);
  return el('div', { class: 'haggle' },
    el('div', {}, el('strong', { 'data-mood': look }, asks),
      el('span', {}, shut || (last
        ? `You rolled ${last.roll} against ${last.dc}. ${who} ${last.success ? 'softened' : 'bristled'}.`
        : `Win and ${who} comes down. Lose and the price goes up.`))),
    !open ? null : el('div', { class: 'haggle-try' },
      el('div', { class: 'haggle-ways', role: 'group', 'aria-label': 'Haggle' }, Object.entries(WAYS).map(([way, label]) => el('button', {
        class: 'act ghost small', 'data-way': way, disabled: !ways[way].open,
        title: ways[way].open ? '' : 'It failed today. Try it again tomorrow.',
        onClick: () => haggle(way),
      }, derived ? odds(label, derived.skills[way], advantage) : label))),
      el('small', {}, [`${triesLeft} ${triesLeft === 1 ? 'try' : 'tries'} left today.`,
        advantage ? 'You have Advantage with a friend.' : null,
        failed.length ? `${failed.join(' and ')} failed today.` : null].filter(Boolean).join(' ')),
      el('small', {}, 'A threat that fails costs 10%, not 5. A lie found out ends it for the day.')));
}

/** "Persuasion +5 +1d4, with disadvantage", with a friend's Advantage in it. */
function odds(label, { mod, dice = [], ...own }, friend) {
  const up = friend || own.advantage;
  return `${label} ${sign(mod)}${dice.map((x) => ` ${x.less ? '-' : '+'}${x.dice}`).join('')}${
    up === own.disadvantage ? '' : up ? ', with advantage' : ', with disadvantage'}`;
}

const trying = inTurn();
const haggle = (way) => trying(() => haggleBy(way), 'haggle');
let lastCard = null;      // of the last try: a die can be added to it until the next one

async function haggleBy(way) {
  const { derived, characterId } = getState();
  if (!derived) return toast('Select a character first', 'bad');
  // The DM may have shut it since this was drawn, and another screen of
  // this hero's may have used the last try.
  const at = shop.id;
  await readShops();
  if (shop?.id !== at) { draw(); return toast('That shop has closed', 'warn'); }
  let own = derived.skills[way];
  if (own.next && door().ways[way].open) {
    // Somebody helps with this one, and it is used up before the dice fall.
    own = await import('../../ui/components/effects.js').then((m) => m.withHelp(characterId, own)).catch((err) => { toast(String(err.message || err), 'bad'); });
    if (!own) return null;
  }
  const { attitude: from, advantage: friend } = door();
  const said = tryHaggle(shop, events, characterId, hereOf(campaign).day, way, own);
  if (!said.ok) {
    draw();
    return toast(said.why === 'failed' ? `${WAYS[way]} has failed here today` : 'There is no more haggling here today', 'warn');
  }
  lastCard?.querySelector('.rc-offers')?.remove();
  const { faces, nat, roll, dc, success, added, lifted } = said;
  const theirs = shop;
  const say = async (done) => {
    const ev = haggleEvent(theirs, characterId, done, campaign);
    await log(ev.type, ev.payload, { characterId: ev.characterId });
    await readShops();
    return done.success;
  };
  await say(said);
  const up = friend || own.advantage;
  const r = { faces, nat, mod: own.mod, total: roll, added, lifted, advantage: up && !own.disadvantage, disadvantage: !up && own.disadvantage };
  toast(`${WAYS[way]} ${fmt(r)} vs DC ${dc} - ${
    success ? 'they soften' : way === 'deception' ? 'they see through it' : 'they bristle'}`, success ? 'ok' : 'bad');
  draw();
  const because = tiltWords({ ...own.tilt, up: [...(friend ? ['a friend'] : []), ...(own.tilt?.up || [])] });
  if (derived.offers.length || because.length || added?.length || lifted) {
    const label = `Haggling (${WAYS[way]})`;
    lastCard = pushRollCard(cardModel({ label, roll: r, kind: 'skill', floor: own.floor, extra: `DC ${dc}`, why: because.join(', ') }));
    // A die added afterwards writes the same try again with what it came to.
    offerDice(lastCard, { kind: 'skill', label, total: roll, settle: success ? null : async (total) => {
      toast(await say(addedAfter(theirs, said, total, from)) ? 'They soften after all' : 'They still bristle', 'info');
      return true;
    } }, draw);
  }
  return null;
}

// A second thing bought while the first is paid for is bought after it. The
// same one pressed twice is one.
const paying = inTurn();
const buy = (item, priceCp) => paying(() => pay(item, [priceCp]), item.key);

const sum = (list) => list.reduce((a, b) => a + b, 0);

/**
 * Why this thing cannot be bought at the price that was pressed, or null.
 * `prices` has one for each that is wanted. The
 * Story and the shop are read again first: somebody else may have had the
 * last one, or made it dearer, since the label was drawn.
 */
async function notForSale(at, item, prices) {
  await readShops();
  if (shop?.id !== at) return 'That shop has closed';
  if (!regard().sells) return 'You are not served here';
  const still = onShelf(shop).find((i) => i.key === item.key);
  if (!still) return `${item.name} can no longer be bought`;
  const left = counter().left[item.key];
  if (left <= 0) return `The last ${item.name} has been sold`;
  if (left < prices.length) return `There ${left === 1 ? 'is' : 'are'} only ${left} left`;
  const now = pricesOf(still, prices.length);
  if (now.some((n, i) => n !== prices[i])) return `The price is now ${asPrice(sum(now))}`;
  return getState().derived.copper < sum(prices) ? 'Not enough coin' : null;
}

/**
 * What was asked and never answered, by hero, shop and thing. The next press
 * of it asks again under the same name, whatever the label says by then: their
 * own purchase makes a thing dearer.
 */
const unsure = new Map();

/** "3 \u00d7 Rope", and one of it is only its name. */
const manyOf = (n, name) => `${n > 1 ? `${n} \u00d7 ` : ''}${name}`;

/**
 * The server does it: coin, thing and the shop's lines in one go, or none of
 * it. So two who press at the same moment do not both have the last one.
 * `before`: this was asked already, and nobody knows whether it arrived.
 * True when what was pressed now is bought. What an earlier press bought is
 * only said, and whoever has the question open is still asked it.
 */
async function askShop(key, before, ask, lines) {
  unsure.set(key, ask);
  // The first carries the act as its id, the second the act and "-2" (tools/buying.py).
  const isOf = (i) => i.id === ask.act || String(i.id).startsWith(`${ask.act}-`);
  for (let n = 1; n <= Math.max(lines.length, before?.more.length + 1 || 0); n += 1) never(`item:${ask.act}${n > 1 ? `-${n}` : ''}`);       // what they buy themselves is no news to them
  let said = null;
  let err = null;
  try { said = await db.buy(ask); } catch (e) { err = e; }
  const read = await readHeroes().then(() => true, () => false);
  const heroes = getState().characters || [];
  // The answer was lost, or the table closed since, and the pack has it.
  const there = heroes.flatMap((c) => c.inventory || []).filter(isOf);
  const got = there.length ? { name: there[0].name, n: there.length, priceCp: sum(there.map((i) => i.costCp || 0)) } : null;
  const no = err?.status && err.status < 500;
  // "No" is the end of it only where the pack was really looked into.
  if (said || got || (no && read && heroes.find((c) => c.id === ask.hero)?.inventory)) unsure.delete(key);
  const old = Boolean(before) && (said ? Boolean(said.again) : true);
  if (said || got) {
    const it = said || got;
    toast(`Bought ${manyOf(it.n, it.name)} for ${asPrice(it.priceCp)}${old ? '. Press Buy again if you want one more' : ''}`, 'ok');
    // An earlier press may have been for more or fewer than this one.
    for (const ev of lines.slice(0, it.n || 1)) heard(ev.type, ev.payload, { characterId: ev.characterId, campaignId: campaign?.id });
  } else toast(`${err.message || err}${no ? '' : ' However often you press, it is bought once.'}`, 'bad');
  const fresh = readShops().then(draw);
  // Nobody answers: then whoever pressed has their button back with these words, and not once the shelves were asked for too.
  if (said || got || no) await fresh; else fresh.catch(() => {});
  return (said || got) && !old ? true : null;
}

/** True when it was bought: all of them, or none. */
async function pay(item, prices) {
  const priceCp = sum(prices);
  const { derived, characterId } = getState();
  if (!derived) return toast('Select a character first', 'bad');
  // No price is not a gift.
  if (!prices.length) { toast('Not enough coin', 'bad'); return null; }
  const at = shop.id;
  const key = JSON.stringify([characterId, at, item.key]);
  const before = unsure.get(key);
  const refused = async () => {
    const why = await notForSale(at, item, prices);
    if (why) { draw(); toast(why, 'bad'); }
    return why;
  };
  if (!before && await refused()) return null;

  // "Weapon, +1" is a longsword or a bow: said before the coin goes.
  let bought = before?.thing || carry(item, prices[0]);
  if (!before && item.kind === 'magic') {
    const books = await smithy().catch(() => null);
    if (books) bought = await askMade(bought, books);
    if (!bought) return null;
    // The question may have stood a while.
    if (await refused()) return null;
  }

  const from = shop;
  // Stamped with the campaign's day so the Deck's spending chart has a
  // real x-axis - unstamped, every purchase piled up at day zero.
  // One line for each: what is left on the shelf, and the next price, are counted from them.
  const lines = prices.map((each) => purchaseEvent({ shop: from, row: item, name: bought.name, priceCp: each, characterId }, campaign));
  if (db.mode === 'server') {
    const { good, regionId, price } = lines[0].payload;
    return askShop(key, before, { act: bought.id, hero: characterId, shop: at, key: item.key, priceCp: prices[0], thing: bought, said: { good, regionId, price },
      more: lines.slice(1).map((ev) => ({ priceCp: ev.payload.priceCp, price: ev.payload.price })) }, lines);
  }
  // What needs a question is bought one at a time (phone.js), so the others are as the shelf has them.
  const more = prices.slice(1).map((each) => carry(item, each));
  let short = false;
  await saveCharacter((c) => {
    // As the purse is now: a trade may have emptied it since it was looked at.
    short = toCopper(c.currency || {}) < priceCp;
    if (short) return c;
    c.currency = subtractCoins(c.currency || {}, priceCp);
    c.inventory = [...(c.inventory || []), bought, ...more];
    return c;
  });
  if (short) { draw(); toast('Not enough coin', 'bad'); return null; }
  toast(`Bought ${manyOf(prices.length, bought.name)} for ${asPrice(priceCp)}`, 'ok');
  await logAll(lines.map((ev) => [ev.type, ev.payload, { characterId: ev.characterId, campaignId: campaign?.id }])).catch((err) => toast(err.message, 'bad'));
  await readShops();
  draw();
  return true;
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
    const back = offerFor(item, priceModFor(campaign));
    const n = countOf(item);
    const veiled = isVeiled(item);
    const press = (many, which) => {
      const price = asPrice(back * many);
      return el('button', { class: 'act ghost small', 'aria-label': `Sell ${which}${item.name}${veiled ? ' as it looks' : ''} for ${price}`,
        onClick: async () => { if (!veiled || await sureOf(item, many, price)) await sell(item, many, back); } },
      `Sell ${which}${veiled ? 'as it looks ' : ''}for ${price}`);
    };
    const says = [veiled ? `${UNSAID}.` : '', veiled && !(back > 0) ? 'It does not look worth anything to a shop.' : ''].filter(Boolean).join(' ');
    return el('li', {},
      el('span', {}, item.name, n > 1 ? el('b', { class: 'pack-count' }, ` ×${n}`) : null,
        item.equipped ? el('small', {}, 'in use') : null, says ? el('small', { class: 'pack-unsaid' }, says) : null),
      veiled && !(back > 0) ? null
        : n > 1 ? el('span', { class: 'pack-sell' }, press(1, 'one '), press(n, 'all ')) : press(1, ''));
  };
  const list = derived.inventory;
  panel.append(el('ul', { class: 'pack-lines' }, list.slice(0, 8).map(row)));
  if (list.length > 8) {
    panel.append(el('details', { class: 'more', 'data-keep': 'market:pack', 'data-opened': 'false' },
      el('summary', {}, `${list.length - 8} more in the pack`), el('ul', { class: 'pack-lines' }, list.slice(8).map(row))));
  }
  return panel;
}

/** Asked before a thing nobody has named is sold: it goes for its look, and a shop does not give it back. */
const sureOf = (item, many, price) => askSheet(`Sell ${many > 1 ? `${many} × ` : ''}${item.name}?`, (done) => [
  el('p', {}, `${UNSAID}. You get ${price}, for what it looks to be. It may be worth more.`),
  el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(true) }, 'Sell it')], 'Keep it');

/**
 * Coin that came or went with no shop in it: a reward, a bribe, a bet. At a
 * table what comes is the DM's to give (Treasure, or a trade), and nobody can
 * lose more than they have.
 */
function adjustPanel() {
  const key = `purse:${getState().characterId}`;         // an amount is meant for one hero
  const amt = el('input', { type: 'number', value: '10', min: '0', 'aria-label': 'How much coin', 'data-keep': key });
  const coin = el('select', { 'aria-label': 'Which coin', 'data-keep': `${key}:coin` });
  for (const c of ['cp', 'sp', 'gp', 'pp']) {
    coin.append(el('option', { value: c, selected: c === 'gp' }, c.toUpperCase()));
  }
  const by = (way) => () => adjustPurse(way * Math.round(+amt.value * COIN_CP[coin.value]));
  const seated = session.isOpen() && !session.isDm();
  return el('div', { class: 'purse-adjust' }, el('span', {}, seated ? 'Coin spent elsewhere. What you gain comes from the DM.' : 'Coin from elsewhere'), amt, coin,
    seated ? null : el('button', { class: 'act ghost small', onClick: by(1) }, 'Gain'),
    el('button', { class: 'act ghost small', onClick: by(-1) }, 'Lose'));
}

async function adjustPurse(cp) {
  if (!cp) return;
  let next = null;
  await saveCharacter((c) => {
    const had = toCopper(c.currency || {});
    next = had + cp;
    if (next >= 0) c.currency = subtractCoins(c.currency || {}, -cp);
    return c;
  });
  if (next < 0) { toast('You do not have that much', 'bad'); return; }
  await logAfter('gold_change', stampDay({ delta: cp, total: fromCopper(next) },
    campaign), { campaignId: campaign?.id });
  if (elsewhere) elsewhere(); else draw();
}

let selling = false;

/**
 * Sell `many` of a stack, each for `eachCp`. Only what was on the row is sold:
 * the DM may have said meanwhile what the thing is, and it keeps its id then.
 */
async function sell(item, many, eachCp) {
  if (selling) return 0;
  selling = true;
  let sold = 0;
  let other = false;
  try {
    await saveCharacter((c) => {
      // As the pack is now: a drop on another screen may have left fewer.
      const mine = (c.inventory || []).find((i) => i.id === item.id);
      other = Boolean(mine) && ((mine.veil ?? null) !== (item.veil ?? null) || offerFor(mine, priceModFor(campaign)) !== eachCp);
      sold = mine && !other ? Math.min(many, countOf(mine)) : 0;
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
      await logAfter('sale', stampDay({ item: item.name, price, priceCp, qty: sold,
        // The token says to the DM which thing it was, and nothing to anybody else.
        ...(isVeiled(item) ? { veil: item.veil } : {}), ...(shop ? { vendor: shop.name, shopId: shop.id } : {}) }, campaign),
        { campaignId: campaign?.id, summary: what });
    } else if (other) toast('It is not as it was. Look again.', 'warn');
    else toast(`${item.name} is not in your pack any more`, 'warn');
  } finally { selling = false; }
  draw();
  return sold;
}

/** What the screen of a phone (phone.js) is made of: what is known now, and what a press does. */
const parts = {
  get shop() { return shop; },
  get kept() { return kept; },
  get campaign() { return campaign; },
  get books() { return books; },
  get sky() { const region = currentRegion(campaign); return region ? weatherFor(dmTables, { seed: campaign.seed, day: campaign.day, region }) : null; },
  /** The hero who buys, or null: one that is somebody else's buys nothing here. */
  get buyer() { const { character, derived } = getState(); return character && derived && session.mayEdit(character) ? derived : null; },
  redraw: () => draw(), wares, within, pricesOf, regard, regardLine, cartWords, hagglePart, mood, door, noShop, sell, shortBy,
  sells: (s) => TRADE[s.type] || 'Goods of all sorts', keeps, serves: (s) => repute(regardNow(s, events).now).sells,
  offer: (item) => offerFor(item, priceModFor(campaign)),
  buy: (item, prices) => paying(() => pay(item, prices), item.key),
  purse: () => purseSheet(),
};
