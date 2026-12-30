/**
 * THE CLOCK OF THE WORLD: a thin row under the life row, on the five tabs of the
 * DM's Screen, while a session runs.
 *
 * Out of a fight it says the day, the hour and the sky, and moves them: ten
 * minutes, an hour, a long rest, a day, and Back. In a fight it says the round
 * and what is running out. On the right is what comes due. What moves and what
 * is due is worked out in core/passing.js; the rest of a day that turned is
 * dayTurned(), as for "Advance the day".
 *
 * T opens the same presses as a list. In a narrow window that is the only way.
 *
 * ui/life-row.js draws it with its own row, and says which campaign is on.
 */

import { el, getState, inTurn, toast } from '../core/store.js';
import * as live from '../core/live.js';
import * as session from '../core/session.js';
import { currentRegion } from '../core/campaign.js';
import { logAfter } from '../core/events.js';
import { restWords } from '../core/heroacts.js';
import { LONG_REST, STEPS, comingDue, goBack, lastPress, markLanded, passTime } from '../core/passing.js';
import { settingsOf } from '../core/tablerules.js';
import { weatherFor } from '../core/weather.js';
import { send } from '../core/words.js';
import { MORNING, clockWords, hourOf, partOfDay } from '../core/worldtime.js';
import { deckDay, eventsOf, repaintDays, todayOf } from '../modes/dm/days.js';
import { typing } from '../modes/dm/desk-keys.js';
import { state as fight } from '../modes/dm/runner.js';
import { dmTables } from '../modes/dm/shared.js';
import { dayTurned, stayed } from '../modes/dm/strikes.js';

let host = null;
let parts = null;
let told = null;           // the campaign, as the open screen has it
let mine = null;           // the campaign, as the last press here left it
let tables = null;
let rested = null;         // the campaign whose long rest has just gone by
let under = [];            // presses that are not saved yet: { minutes, id }, the id once it is
let list = null;           // what is open under a button: { node, by }
const turn = inTurn();

const newer = (a, b) => (!a || !b || a.id !== b.id ? b || null : String(a.updatedAt || '') > String(b.updatedAt || '') ? a : b);
const campaign = () => newer(mine, told);
const shown = () => Boolean(host?.isConnected) && !host.hidden && Boolean(host.getClientRects().length);
const inFight = () => fight.started && fight.combatants.length > 0;
/** What Back takes back: the last press, saved or not. */
const toBack = () => under.at(-1) || lastPress(campaign());
const nameOf = (minutes) => STEPS.find(([m]) => m === minutes)?.[2] || 'the last press';

/** Drawn with the life row, under it. `now` is the campaign that is on, or null. */
export function draw(above, now) {
  told = now;
  const on = Boolean(now) && getState().mode === 'dm-screen' && session.isDm() && session.isOpen() && session.started();
  if (!on && !host) return;
  if (!host) build();
  if (host.previousElementSibling !== above) above.after(host);
  host.hidden = !on;
  if (!on) { shut(); return; }
  if (!tables) dmTables().then((t) => { tables = t || {}; paint(); }, () => {});
  paint();
}

/* ------------------------------------------------------------------ */
/* the row                                                             */
/* ------------------------------------------------------------------ */

const button = (keep, words, onClick, more = {}) => el('button', { type: 'button', class: 'clock-press', 'data-keep': `clock:${keep}`, onClick, ...more }, words);

function build() {
  const day = el('span', {});
  const when = button('open', [day, ' ', el('kbd', { 'aria-hidden': 'true' }, 'T')], () => openPresses(), { class: 'clock-now', 'aria-haspopup': 'true', 'aria-expanded': 'false', 'aria-keyshortcuts': 'T', title: 'Move the clock' });
  const words = el('span', { class: 'clock-words' });
  const presses = el('div', { class: 'clock-presses', role: 'group', 'aria-label': 'Move the clock' });
  const back = button('back', 'Back', () => takeBack());
  presses.append(...STEPS.map(([m, label]) => button(m, label, () => press(m), { title: m === LONG_REST ? 'Eight hours. It rests no hero by itself' : null })), back);
  const due = button('due', '', () => openDue(), { class: 'clock-due', 'aria-haspopup': 'true', 'aria-expanded': 'false' });
  const row = el('div', { class: 'clock-row-line' }, el('div', { class: 'clock-at' }, when, words), presses, due);
  const said = el('div', { class: 'clock-said', role: 'status' });
  parts = { when, day, words, presses, back, due, said };
  // Marked as a panel of days.js: an event that is added or moved may be the next to come.
  host = el('div', { id: 'hour', class: 'world-clock', role: 'region', 'aria-label': 'The clock of the world', 'data-days': '' }, row, said);
  host.paint = paint;
}

const put = (node, words) => { if (node.textContent !== words) node.textContent = words; };

function paint() {
  const c = campaign();
  if (!c || host.hidden) return;
  const fighting = inFight();
  host.toggleAttribute('data-fight', fighting);
  const minute = hourOf(c) ?? MORNING;
  const day = deckDay(c, todayOf(c), true);
  const part = partOfDay(minute).toLowerCase();
  put(parts.day, fighting ? `Round ${fight.round}` : `${day}, ${clockWords(minute)}`);
  parts.when.title = fighting ? '' : `${deckDay(c, todayOf(c))}. Move the clock`;
  parts.when.disabled = fighting;
  const region = currentRegion(c);
  const sky = region && weatherFor(tables, { seed: c.seed, day: c.day, region });
  const gone = (Math.max(1, fight.round) - 1) * 6;
  put(parts.words, fighting ? [gone ? `${gone < 60 ? `${gone} seconds` : `${Math.round(gone / 6) / 10} minutes`} in` : '', `${day}, ${part}`].filter(Boolean).join(' \u00b7 ') : [part, sky?.precip].filter(Boolean).join(' \u00b7 '));
  parts.presses.hidden = fighting;
  const last = toBack();
  parts.back.disabled = !last;
  parts.back.title = last ? `Take back ${nameOf(last.minutes)}` : 'Nothing to take back';
  parts.back.setAttribute('aria-label', last ? `Back: take back ${nameOf(last.minutes)}` : 'Back');
  const due = dueNow();
  parts.due.hidden = !due.length;
  put(parts.due, due.join(' \u00b7 '));
  parts.due.title = due.join('\n');
  if (fighting && list?.by === parts.when) shut();
  if (list?.by === parts.due) { if (due.length) list.node.replaceChildren(...dueRows(due)); else shut(); }
  paintRest(c, fighting);
}

const dueNow = () => {
  const c = campaign();
  return comingDue(c, { events: eventsOf(c), heroes: (getState().characters || []).filter((h) => !h._error), fight: inFight() ? fight : null });
};
const dueRows = (due) => [el('p', { class: 'clock-list-head' }, inFight() ? 'Running out' : 'Coming due'), ...due.map((words) => el('p', {}, words))];

/** One line after a long rest, until it is answered. The app has one rest, on each hero's own page, and only the players take it. */
function paintRest(c, fighting) {
  const on = rested === c.id && !fighting;
  if (!on) { rested = rested === c.id ? null : rested; parts.said.replaceChildren(); return; }
  if (parts.said.firstChild) return;
  const players = (session.current()?.profiles || []).some((p) => p.role === 'player');
  const rule = restWords(settingsOf(getState().tableRules, 'rests'), 'long').join(' ');
  const done = () => { rested = null; paint(); parts.when.focus(); };
  parts.said.append(el('p', {}, `Eight hours have passed, and no hero is rested by it: each player takes the long rest on their own hero, under Rest.${rule ? ` ${rule}` : ''}`),
    ...[players ? button('rest:tell', 'Tell the players', (e) => tell(e.currentTarget, done)) : null, button('rest:close', 'Close', done)].filter(Boolean));
}

async function tell(by, done) {
  by.disabled = true;
  try {
    await send('party', 'Eight hours have passed. You can take a long rest now: open your hero, then Rest.');
    toast('The players are told', 'ok');
    done();
  } catch (err) { by.disabled = false; toast(`Not sent: ${err.why || err.message || err}`, 'bad'); }
}

/* ------------------------------------------------------------------ */
/* moving it                                                           */
/* ------------------------------------------------------------------ */

/** Saved here: the row says it at once, and the open screen reads it again. Our own saves come over no wire. */
function keep(saved) {
  mine = newer(mine, saved);
  paint();
  live.wake('campaigns');
}

/** One after the other, so three quick presses are three. */
async function moving(work) {
  try { await turn(work); } catch (err) { toast(err.message || String(err), 'bad'); }
}

function press(minutes) {
  const { id } = campaign();
  const mark = { minutes, id: null };
  under.push(mark);
  paint();
  return moving(async () => {
    const now = campaign();
    if (now?.id !== id || inFight()) return;
    rested = null;
    parts.said.replaceChildren();
    const { saved, days, struck } = await passTime(now, minutes);
    mark.id = saved.timeBack.id;
    if (minutes === LONG_REST) rested = id;
    keep(saved);
    if (!days) return;
    if (await dayTurned(saved, struck, keep)) keep(await markLanded(campaign()));
  }).finally(() => { under = under.filter((x) => x !== mark); paint(); });
}

function takeBack() {
  const last = toBack();
  if (!last) return null;
  return moving(async () => {
    if (!last.id) return;      // that press was not saved, and it has said so
    const done = await goBack(campaign(), last.id);
    if (!done) { toast('The clock was moved since. Nothing more was taken back', 'warn'); live.wake('campaigns'); return; }
    const { saved, back, stays } = done;
    rested = null;
    keep(saved);
    repaintDays();
    toast(`${nameOf(back.minutes).replace(/^./, (x) => x.toUpperCase())} taken back`, 'ok');
    if (stays.length) toast(stayed(stays, saved), 'warn');
    if (back.landed) toast('What a hero finished at midnight stays in their pack.', 'warn');
    if (back.from.day !== back.to.day) await logAfter('day_advanced', { day: back.from.day, jumped: true, back: true }, { campaignId: saved.id });
  });
}

/* ------------------------------------------------------------------ */
/* what opens under a button                                           */
/* ------------------------------------------------------------------ */

function shut(back = false) {
  if (!list) return;
  const { node, by } = list;
  list = null;
  node.remove();
  by.setAttribute('aria-expanded', 'false');
  if (back) by.focus();
}

function open(by, node) {
  const again = list?.by === by;
  shut();
  if (again) return false;
  list = { node, by };
  by.setAttribute('aria-expanded', 'true');
  by.after(node);
  return true;
}

function openPresses() {
  if (inFight()) return;
  const last = toBack();
  const item = (keepAs, words, more, does) => button(`list:${keepAs}`, [words, more ? el('small', {}, more) : null], () => { shut(true); does(); });
  const node = el('div', { class: 'clock-list', role: 'group', 'aria-label': 'Move the clock' },
    item(10, 'Ten minutes', '', () => press(10)), item(60, 'An hour', '', () => press(60)),
    item(LONG_REST, 'A long rest', 'eight hours', () => press(LONG_REST)), item(1440, 'A day', 'the same hour tomorrow', () => press(1440)),
    last ? item('back', `Take back ${nameOf(last.minutes)}`, '', () => takeBack()) : null);
  if (open(parts.when, node)) node.querySelector('button').focus();
}

const openDue = () => open(parts.due, el('div', { class: 'clock-list is-due', role: 'group', 'aria-label': 'What is coming due' }, dueRows(dueNow())));

document.addEventListener('pointerdown', (e) => { if (list && !list.node.contains(e.target) && !list.by.contains(e.target)) shut(); });
// On the window, which hears a key before the desk does: while the list is open the arrows are the list's.
window.addEventListener('keydown', (e) => {
  if (!shown() || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
  const mineNow = () => { e.preventDefault(); e.stopPropagation(); };
  if (list && e.key === 'Escape') { mineNow(); shut(true); return; }
  if (list && ['ArrowDown', 'ArrowUp'].includes(e.key) && list.node.contains(e.target)) {
    const all = [...list.node.querySelectorAll('button')];
    mineNow();
    all[(all.indexOf(e.target) + (e.key === 'ArrowDown' ? 1 : -1) + all.length) % all.length]?.focus();
    return;
  }
  if (e.key.toLowerCase() !== 't' || e.repeat || typing(e.target) || inFight() 
    || document.querySelector('.sheet-backdrop, dialog[open], [role=dialog], .life-list, .row-menu')) return;
  mineNow();
  openPresses();
}, true);
