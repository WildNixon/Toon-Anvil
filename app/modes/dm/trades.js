/**
 * The DM's view of what the heroes trade: what waits for a yes, moving things
 * by hand, what is in the party chest, and the log.
 *
 * The log is what the server wrote with each trade (tools/trading.py). Nothing
 * here writes it, and no player has it.
 */

import { el, getState, toast } from '../../core/store.js';
import { dayWords, calendarOf } from '../../core/calendar.js';
import { fromCopper } from '../../core/rules2024.js';
import * as session from '../../core/session.js';
import { CHEST, DM, readChest, running, WAYS, wornIn } from '../../core/trade.js';
import { isVeiled } from '../../core/veil.js';
import { builder, card, shows, sideTells, step, trades } from '../../ui/trade.js';

/** Read when it is pressed: the drawer asks for this file without a screen. */
const openPack = () => import('./shared.js').then((m) => m.openPack());

const PAGE = 20;
let who = '';                 // the log of one hero, by id
let many = PAGE;
let chest = null;             // { id, bag, with } as last read, good for the trades it was read with

/** How heroes trade at this table, in one choice. */
export function waySelect(redraw = () => {}) {
  const pick = el('select', { 'aria-label': 'Trading between heroes', onChange: async () => {
    const out = await session.setTrading(pick.value);
    if (!out.ok) { toast(out.error || 'Trading did not change. Try again.', 'bad'); pick.value = session.trading(); }
    redraw();
  } }, WAYS.map(([id, words]) => el('option', { value: id, selected: id === session.trading() }, words)));
  return pick;
}

const DID = { offered: 'offered', changed: 'changed it', agreed: 'said yes', approved: 'approved', refused: 'turned it down',
  off: 'called it off', gone: 'did not go through', done: 'done', back: 'took it back' };

function when(at, day, cal) {
  const real = new Date(at);
  return [Number.isInteger(day) ? dayWords(cal, day, { short: true }) : '', Number.isNaN(real.getTime()) ? ''
    : real.toLocaleString([], { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })].filter(Boolean).join(', ');
}

/** How one ended, and by whom. */
function ending(t) {
  const by = t.endedBy ? ` by ${t.endedBy === 'The DM' ? 'the DM' : t.endedBy}` : '';
  if (t.state === 'done') {
    return t.kind === 'move' ? 'Moved by the DM' : t.kind === 'loot' ? 'Put in by the DM'
      : (t.log || []).some((x) => x.what === 'approved') ? 'Done, approved by the DM' : 'Done';
  }
  return { refused: `Turned down${by}`, off: `Called off${by}`, back: 'Taken back' }[t.state] || 'Not done yet';
}

function logRow(t, cal) {
  const last = (t.log || []).at(-1) || {};
  const [a, b] = t.sides;
  const worth = (s) => (s.worth && s.items.length ? ` (worth ${fromCopper(s.worth)})` : '');
  const row = el('li', { 'data-trade': t.id },
    el('p', { class: 'trade-when' }, when(t.ended || t.startedAt, last.day, cal)),
    el('p', {}, el('strong', {}, `${a.name} to ${b.name}: `), sideTells(a), worth(a),
      b.items.length || Object.keys(b.coins || {}).length ? `, for ${sideTells(b)}${worth(b)}` : ''),
    el('p', { class: 'trade-end' }, el('strong', {}, `${ending(t)}.`), t.note ? ` "${t.note}"` : '',
      t.missing?.length ? ` Not there any more: ${t.missing.join(', ')}.` : ''));
  const foot = el('div', { class: 'trade-foot' });
  if (t.state === 'done') {
    foot.append(el('button', { type: 'button', class: 'act ghost small', 'data-keep': `trade:${t.id}:back`, onClick: async (e) => {
      const out = await step('back', { trade: t.id }, [e.currentTarget]);
      if (out) toast(out.missing?.length ? `Taken back, but not there any more: ${out.missing.join(', ')}` : 'Taken back.', out.missing?.length ? 'warn' : 'ok');
    } }, 'Take it back'));
  }
  if ((t.log || []).length > 1) {
    foot.append(el('details', { 'data-keep': `fold:trade:${t.id}` }, el('summary', {}, 'Step by step'),
      el('ol', {}, t.log.map((x) => el('li', {}, `${when(x.at, x.day, cal)}: `, el('strong', {}, `${x.who}${x.hero ? ` (${x.hero})` : ''} `), DID[x.what] || x.what,
        x.said && ['offered', 'changed'].includes(x.what) ? `: ${x.said.map((s, i) => `${t.sides[i].name} gives ${s.join(', ') || 'nothing'}`).join('; ')}` : '',
        x.note ? ` (${x.note})` : '')))));
  }
  if (foot.children.length) row.append(foot);
  return row;
}

/** Whose chest and Story it is here: the open table's, or the campaign being played with none open. An id, or null. */
export const homeOf = (campaign) => (session.isOpen() ? session.current()?.campaignId : campaign?.active ? campaign.id : null) || null;

/** The whole panel. `campaign` is the one being played, or null. */
export function tradesPanel({ campaign, redraw }) {
  const box = el('section', { class: 'panel rivets dm-trades', 'aria-label': 'Trades' });
  const chestSays = el('p', { class: 'trade-chest' });
  const cal = campaign ? calendarOf(campaign) : null;
  const home = homeOf(campaign);
  const readTheChest = () => {
    const now = trades();
    if (chest?.id === home && chest.with === now) { sayChest(chest.bag); return; }
    readChest(home).then((bag) => { chest = { id: home, bag, with: now }; sayChest(bag); },
      () => { chest = null; chestSays.textContent = 'The party chest could not be read. Look again in a moment.'; });
  };
  const sayChest = (c) => {
    const items = (c.inventory || []).map((i) => ({ name: isVeiled(i) ? `${i.name} (veiled)` : i.name, qty: i.qty || 1, ...wornIn(i) }));
    chestSays.replaceChildren(el('strong', {}, 'Party chest: '), items.length || Object.values(c.currency || {}).some(Boolean)
      ? sideTells({ items, coins: c.currency }) : 'empty');
  };
  const again = () => {
    readTheChest();
    const all = trades().filter((t) => !campaign || !t.campaignId || t.campaignId === campaign.id);
    const open = all.filter(running);
    const over = all.filter((t) => !running(t));
    const inIt = new Map(all.flatMap((t) => t.sides).filter((s) => s.hero !== DM).map((s) => [s.hero, s.name]));
    if (who && !inIt.has(who)) who = '';
    const list = over.filter((t) => !who || t.sides.some((s) => s.hero === who));
    const folded = box.querySelector('.trade-log')?.open;
    box.replaceChildren(el('h3', { tabindex: '-1', 'data-keep': 'trades:head' }, 'Trades'),
      ...(session.isOpen() ? [el('label', { class: 'trade-way' }, el('span', { class: 'eyebrow' }, 'Between heroes'), waySelect(redraw))] : []),
      ...open.sort((a, b) => (b.state === 'waiting') - (a.state === 'waiting')).map((t) => card(t)),
      chestSays,
      el('div', { class: 'btnrow' },
        (getState().characters || []).length ? el('button', { type: 'button', class: 'act ghost small', onClick: () => builder({}) }, 'Move things') : null,
        (getState().characters || []).length ? el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'trades:packs', onClick: () => openPack() }, 'Open a pack') : null,
        (getState().characters || []).length ? el('button', { type: 'button', class: 'act ghost small', onClick: () => builder({ from: CHEST }) }, 'Take from the chest') : null),
      ...(over.length ? [el('details', { class: 'desk-fold trade-log', 'data-keep': 'fold:trade-log', open: Boolean(folded) },
        el('summary', {}, `Trade log (${over.length})`),
        el('label', { class: 'trade-way' }, el('span', { class: 'eyebrow' }, 'Show'),
          el('select', { 'aria-label': 'Whose trades', onChange: (e) => { who = e.target.value; many = PAGE; again(); } },
            el('option', { value: '' }, 'Everybody'), [...inIt].map(([id, name]) => el('option', { value: id, selected: id === who }, name)))),
        el('ul', {}, list.slice(0, many).map((t) => logRow(t, cal))),
        list.length > many ? el('button', { type: 'button', class: 'act ghost small', onClick: () => { many += PAGE; again(); } }, `Show more (${list.length - many})`) : null)] : []));
  };
  return shows(box, again);
}
