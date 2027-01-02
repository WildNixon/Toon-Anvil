/**
 * THE LIFE OF THE CAMPAIGN: one row under the bar, on the DM's five places.
 *
 * Its name with the list of campaigns, the five steps, one sentence, and one
 * button that does the next thing or opens the place where it is done. What it
 * says is worked out in core/life.js, and here it is drawn and done.
 *
 * The screen that is open tells it what it has on the glass: tell(). So the row
 * reads nothing twice, and hears of the DM's own saves, which come over no wire.
 * It asks for two things itself: how many sessions there were, and before the
 * first one, or with a book that was sent from here, whether one is being read.
 *
 * Main is a board while a campaign is brought in or got ready, and at its end. Which one that is
 * is known here too, because pressing a step of the row opens it.
 */

import { el, getState, toast } from '../core/store.js';
import { db } from '../core/db.js';
import * as live from '../core/live.js';
import * as session from '../core/session.js';
import { logOf, subscribe as onEvent } from '../core/events.js';
import { changeCampaign, isAway, listCampaigns, setActive, toPlay } from '../core/campaign.js';
import { pagesOf } from '../core/pages.js';
import { nowReading, settleBooks } from '../core/shelf.js';
import { booksAway, booksRead, onBooks } from '../core/books-read.js';
import { STEPS, lifeOf } from '../core/life.js';
import { screenOf } from '../core/screen.js';
import { sheetPrompt } from './kit.js';
import * as clock from './clock-row.js';
import { go, runScreen } from '../app.js';
import { hostTable, startSession } from '../modes/lobby/begin.js';
import { askAndClose, recapWaits, writeRecap } from '../modes/lobby/close.js';
import { openAt } from '../modes/dm/shared.js';
import { covered, typing } from '../modes/dm/desk-keys.js';
import { onFightMoved, state as fight } from '../modes/dm/runner.js';
import { lookAtLot, lotWords, onLot } from '../modes/dm/lots.js';

const LOOK_MS = 4000;

let host = null;
let parts = null;          // the pieces of the row, made once
let now = null;            // what lifeOf() said last
let told = null;           // { campaign, pages, scene, foes, hands }: undefined campaign is one nobody has told of yet
let nights = { of: null, ids: new Set() };      // the sessions of this campaign that were ever started
let reading = null;
let timer = null;
let busy = false;
let seen = null;           // the step the DM pressed, to look at on Main

const shown = () => Boolean(host?.isConnected) && !host.hidden;
const tabNow = () => (getState().mode === 'dm-screen' ? getState().part || 'main' : 'elsewhere');
/** What only the open Screen can do. A screen that was left has no hands. */
const hands = () => (getState().mode === 'dm-screen' && told?.hands) || null;
/** The Stage has the same fight, and does its own two steps. */
const fightHere = () => hands() || (getState().mode === 'dm-stage' && told?.stage) || null;

/** The row is on the page. Called with every change of the menu. */
export function show(into) {
  if (into !== host) { host = into; build(); lookAtLot(); }
  if (told && nights.of !== idNow()) look();
  draw();
}

/** The step that Main shows: the one the DM pressed, or the one it is at. Null until it is known. */
export const board = () => (unknown() ? null : seen || now?.step || null);
/** The step it is at. */
export const step = () => (unknown() ? null : now?.step || null);
/** Did the DM choose what Main shows? */
export const chosen = () => Boolean(seen);
/** Look at a step on Main, until the next thing is done. */
export function see(id) {
  seen = id;
  draw();
}
/** The book that is being read: { hash, name, page, pages, job }, or null. */
export const readingNow = () => reading;
const ears = new Set();
/** Told when another board is due, or a page of the book was read. */
export const onMove = (fn) => { ears.add(fn); };
/** Ask again what is being read. */
export const lookAgain = () => look();
/** Before the first drawing: resolves when the step of this campaign is known. A server that is slow does not hold the screen up. */
export function known(facts) {
  told = { ...told, ...facts };
  if (nights.of !== idNow()) return Promise.race([look(), new Promise((ok) => { setTimeout(ok, 1500); })]);
  quietly();
  return Promise.resolve();
}

/** What the open screen has: { campaign, pages, scene?, foes?, hands? }. `foes` are those of the scene that can still be brought in. Pages of other campaigns may be among them. */
export function tell(facts) {
  const was = idNow();
  told = facts;
  if (nights.of === null || idNow() !== was) look();
  quietly();
}
let telling = false;
/** The open screen is drawing already: it is not told to. */
function quietly() { telling = true; draw(); telling = false; }
/** On the Stage also until it gave its own hands: with those of the screen before, a press would leave the Stage. */
const unknown = () => !told || nights.of !== idNow() || (getState().mode === 'dm-stage' && !told.stage);
const idNow = () => told?.campaign?.id || '';

/* ------------------------------------------------------------------ */
/* what it asks for itself                                             */
/* ------------------------------------------------------------------ */

let looking = null;
/** One at a time, and once more when somebody asked meanwhile. */
function look() {
  if (looking) { looking.again = true; return looking.done; }
  const mine = looking = { again: false };
  mine.done = (async () => {
    do {
      mine.again = false;
      // eslint-disable-next-line no-await-in-loop
      await read().catch(() => {});
    } while (mine.again);
    looking = null;
    draw();
  })();
  return mine.done;
}

async function read() {
  const id = idNow();
  const starts = await logOf(['session_start']).catch(() => []);
  // Only its own: a start from before the log knew campaigns would make a new one an old one.
  nights = { of: id, ids: new Set(starts.filter((e) => id && e.campaignId === id).map((e) => e.sessionId || e.id)) };
  clearTimeout(timer);
  const got = db.mode !== 'server' || (nights.ids.size && !booksAway().length && seen !== 'bring-in') ? null : await nowReading().catch(() => null);
  reading = got?.reading?.[0] || null;
  // One that was sent before the page was loaded may be done by now.
  if (got?.reading) await settleBooks(got.reading).catch(() => {});
  // One that is sent or read again from here is not in the list yet.
  if (reading || booksAway().length) timer = setTimeout(() => { if (shown()) look(); else reading = null; }, LOOK_MS);
}

live.subscribe(['table', 'campaigns'], () => { if (shown()) look(); });
session.onOwnChange(() => { if (shown()) look(); });
onEvent((e) => { if (e.type === 'session_start') look(); });
onFightMoved(() => draw());
onBooks(() => draw());
onLot(() => draw());

/* ------------------------------------------------------------------ */
/* the scenes whose fight is over                                      */
/* ------------------------------------------------------------------ */

// So that a fight that was fought is not offered again. For this tab of the browser.
const FOUGHT = 'toonanvil.fought';
let fought = null;         // { fight, scene }
export function doneScene(scene) {
  if (!fought) { try { fought = JSON.parse(sessionStorage.getItem(FOUGHT)); } catch { /* none yet */ } }
  if (fight.started && scene && fought?.fight !== (fight.fightId || 'here')) {
    fought = { fight: fight.fightId || 'here', scene };
    try { sessionStorage.setItem(FOUGHT, JSON.stringify(fought)); } catch { /* it is offered once more */ }
  }
  return fight.started ? null : fought?.scene || null;
}

/* ------------------------------------------------------------------ */
/* the row                                                             */
/* ------------------------------------------------------------------ */

// A step that is done can be looked at again. Nothing is locked behind a later one.
const lookAt = (id) => { see(id); go('dm-screen/main'); };

function build() {
  const name = el('button', { type: 'button', class: 'life-camp', 'aria-haspopup': 'true', 'aria-expanded': 'false', 'data-keep': 'life:campaign', onClick: () => menu() });
  const steps = el('ol', { class: 'life-steps', 'aria-label': 'The steps of a campaign' });
  const words = el('span', {});
  const press = el('button', { type: 'button', class: 'act life-go', 'data-keep': 'life:go', 'aria-keyshortcuts': 'Space', onClick: () => act() });
  parts = { name, steps, words, press, list: null };
  host.replaceChildren(el('div', { class: 'life-who' }, name), steps,
    el('p', { class: 'life-next', role: 'status' }, el('strong', {}, 'Next: '), words), press);
}

const put = (node, words) => { if (node.textContent !== words) node.textContent = words; };

let of = '';                 // the campaign and the session `seen` was chosen in
let heard = '';              // what the open screen was told last

function draw() {
  // Until a screen has told of its campaign, nothing is said that would be wrong a moment later.
  const waits = unknown();
  host?.toggleAttribute('data-waits', waits);
  if (waits) return;
  work();
  if (host && parts) { drawRow(); clock.draw(host, isAway(told.campaign) ? null : told.campaign || null); }
  const says = JSON.stringify([now.step, seen, reading && [reading.hash, reading.page, reading.job], booksRead().map((b) => b.doc)]);
  if (says === heard) return;
  heard = says;
  if (!telling) for (const fn of ears) fn();
}

function work() {
  const campaign = told.campaign || null;
  const pages = campaign ? pagesOf((told.pages || []).filter((p) => !p._error), campaign) : [];
  const open = session.isOpen();
  const started = open && session.started();
  // With the table closed, the session that goes on if it opens again now: only the server knows.
  const tonight = session.current()?.sessionId;
  const turn = fight.started ? fight.combatants[fight.turn] : null;
  now = lifeOf({ campaign, pages, reading, found: booksRead()[0] || null, nights: nights.ids.size + (started && tonight && !nights.ids.has(tonight) ? 1 : 0), goesOn: !started && nights.ids.has(tonight), ended: recapWaits(campaign), tab: tabNow(), helper: lotWords(),
    players: open ? (session.current()?.profiles || []).filter((p) => p.role === 'player').length : 0,
    table: { open, started },
    fight: { in: fight.combatants.length, foes: fight.combatants.filter((c) => c.side !== 'ally').length, wait: hands() ? told.foes : 0, on: fight.started, who: turn?.name || '', done: doneScene(screenOf(campaign).scene || told.scene || null) } });
  // A session that starts, and another campaign, begin with what is so.
  const which = `${idNow()} ${now.night || ''}`;
  if (which !== of) seen = null;
  of = which;
}

function drawRow() {
  put(parts.name, told.campaign?.name || 'No campaign');
  put(parts.words, now.next.words);
  parts.words.parentNode.title = now.next.words;
  const at = STEPS.findIndex(([id]) => id === now.step);
  const key = JSON.stringify([at, now.night, seen, session.started()]);
  if (parts.steps.dataset.shows !== key) {
    parts.steps.dataset.shows = key;
    parts.steps.replaceChildren(...STEPS.map(([id, label], i) => el('li', { class: [i < at ? 'is-done' : i === at ? 'is-now' : '', id === seen && i !== at ? 'is-seen' : ''].join(' ').trim() || null, 'aria-current': i === at ? 'step' : null },
      i < at ? el('button', { type: 'button', title: `Look at it again: ${label}`, 'aria-pressed': String(id === seen), onClick: () => lookAt(id) }, el('span', { 'aria-hidden': 'true' }, '\u2713 '), label, el('span', { class: 'vh' }, ' (done)'))
        : i === at ? el('button', { type: 'button', title: 'Where it stands', onClick: () => lookAt(id) }, `${label}${now.night ? `, session ${now.night}` : ''}`)
          // The end is the DM's word, so there it can be said. Nobody is sent on to it.
          : id === 'wind-down' && now.step === 'play' && !session.started() ? el('button', { type: 'button', class: 'is-ahead', title: 'Is it finished?', 'aria-pressed': String(id === seen), onClick: () => lookAt(id) }, label)
            : el('span', {}, label))));
  }
  if (parts.press.dataset.says !== now.next.button) {
    parts.press.dataset.says = now.next.button;
    parts.press.replaceChildren(now.next.button, ' ', el('kbd', { 'aria-hidden': 'true' }, 'Space'));
  }
}

/* ------------------------------------------------------------------ */
/* doing it                                                            */
/* ------------------------------------------------------------------ */

const DOES = {
  begin: (_, c) => { if (c) { go('lobby'); return; } lookAt('bring-in'); requestAnimationFrame(() => document.querySelector("[data-keep='campaign-name']")?.focus()); },
  reading: () => lookAt('bring-in'),
  helper: () => { go('dm-screen/main'); requestAnimationFrame(() => document.querySelector('.helper')?.scrollIntoView({ block: 'nearest' })); },
  // On Campaign the book opens there. From anywhere else it opens on Main.
  book: ({ book }, c) => {
    if (getState().mode === 'dm-screen' && getState().part === 'campaign' && c) openAt('dm-deck', { book: { slug: book.doc, name: book.name } });
    else if (hands()) { lookAt('bring-in'); hands().book(book); } else openAt('dm-screen', { book });
  },
  fill: (next) => (hands() ? hands().fill(next.scene) : go('dm-screen/main')),
  // Run hides drafts, and the lines that are open.
  drafts: async (next) => { runScreen(false); await hands()?.scene(next.scene); go(`dm-screen/${next.tab}`); },
  // The code for the players stands on the board.
  host: async () => { if (await hostTable()) showCode(); },
  code: () => showCode(),
  start: async () => { if (await startSession('screen')) go('dm-screen/main'); },
  close: async (_, c) => { if (await askAndClose(c, 'screen')) go('dm-screen/main'); },
  recap: () => writeRecap(),
  // The end of it: modes/dm/wind-down.js.
  wind: async (next) => { lookAt('wind-down'); const { openPart } = await import('../modes/dm/wind-down.js'); requestAnimationFrame(() => openPart(next.part)); },
  file: async (_, c) => (await acts()).saveToFile(c),
  away: async (_, c) => { if (await (await acts()).putAway(c)) go('dm-screen/main'); },
  tab: (next) => go(`dm-screen/${next.tab}`),
  scene: (next) => (hands() ? hands().scene(next.scene) : go('dm-screen/main')),
  foes: () => (hands() ? hands().foes() : go('dm-screen/combat')),
  fight: () => (fightHere() ? fightHere().fight() : go('dm-screen/combat')),
  turn: () => (fightHere() ? fightHere().turn() : go('dm-screen/combat')),
};

/** What is done with a campaign as a whole is seldom done, and is fetched then. */
const acts = () => import('../modes/dm/campaign-acts.js');

function showCode() {
  lookAt('get-ready');
  requestAnimationFrame(() => document.querySelector('.ready-door')?.scrollIntoView({ block: 'nearest' }));
}

/** One press, once: a second one that comes while the first is at work is no second press. */
async function act() {
  if (busy || !now || unknown()) return;
  busy = true;
  seen = null;
  try { await DOES[now.next.does](now.next, told?.campaign || null); } catch (err) { toast(err.message || String(err), 'bad'); } finally { busy = false; }
  draw();
}

/* Space, as a button has it: ready when it goes down, done when it comes up. So
   the same press does not also answer the question it brings up. */
let held = false;
/* A mouse leaves the focus on whatever it pressed, and nobody looks there: the
   same press again would cost a day, hit the ogre twice, or take a tick out
   again. So a button or a tick has Space only while the DM goes by Tab. The browser's :focus-visible will not do
   for this: any key at all, H or this Space, and a button that is drawn again
   and gets its focus back counts as one the keyboard went to. */
let byTab = false;
document.addEventListener('pointerdown', () => { byTab = false; }, true);
document.addEventListener('keydown', (e) => { if (e.key === 'Tab') byTab = true; }, true);
const FIELDS = 'input:not([type=checkbox], [type=radio], [type=button]), audio, video, [role=slider]';
const BUTTONS = 'input, button, a, summary, label, [role=button], [role=tab]';
/** A box that is longer than what is seen of it. A draft or a handle has no use for Space. */
const scrolls = (n) => n.matches('[tabindex="0"]') && n.scrollHeight > n.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(n).overflowY);
const wantsSpace = (n) => Boolean(n.closest?.(FIELDS)) || (byTab && Boolean(n.closest?.(BUTTONS) || scrolls(n)));
document.addEventListener('keydown', (e) => {
  if (e.key !== ' ') { held = false; return; }
  if (e.repeat && held) { e.preventDefault(); return; }
  held = false;
  if (!shown() || host.hasAttribute('data-waits') || e.defaultPrevented || e.repeat || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
  if (typing(e.target) || covered() || wantsSpace(e.target)) return;
  held = true;
  e.preventDefault();      // the page stays where it is
});
document.addEventListener('keyup', (e) => {
  if (e.key !== ' ' || !held) return;
  held = false;
  e.preventDefault();      // nor is the button that has the focus pressed too
  // Something may have come up while the key was down.
  if (shown() && !covered()) act();
});

/* ------------------------------------------------------------------ */
/* the campaigns                                                       */
/* ------------------------------------------------------------------ */

function shut(back = false) {
  if (!parts?.list) return;
  parts.list.remove();
  parts.list = null;
  parts.name.setAttribute('aria-expanded', 'false');
  if (back) parts.name.focus();
}

async function menu() {
  if (parts.list) { shut(); return; }
  const list = el('div', { class: 'life-list', role: 'group', 'aria-label': 'Campaigns' });
  parts.list = list;
  parts.name.setAttribute('aria-expanded', 'true');
  parts.name.after(list);
  const all = (await listCampaigns()).filter((c) => !c._error);
  if (parts.list !== list) return;
  const mine = all.find((c) => c.id === idNow());
  const others = toPlay(all).filter((c) => c !== mine);
  const shelf = all.filter((c) => isAway(c) && c !== mine);
  const open = session.isOpen();
  const away = isAway(mine);
  const press = (words, on, keep = null) => el('button', { type: 'button', 'data-keep': keep, onClick: () => { shut(true); on(); } }, words);
  const does = (what, c) => async () => { try { await (await acts())[what](c); } catch (err) { toast(err.message || String(err), 'bad'); } };
  list.append(...[
    away ? press('Take it out again', does('takeOut', mine), 'life:back') : null,
    mine && !away ? el('button', { type: 'button', 'data-keep': 'life:rename', onClick: () => rename(mine) }, 'Rename') : null,
    mine && !away ? press(now?.step === 'wind-down' ? 'Look at its end' : 'Wind it down', () => lookAt('wind-down'), 'life:wind') : null,
    mine ? press('Save a file of it', does('saveToFile', mine), 'life:file') : el('button', { type: 'button', onClick: () => { shut(); DOES.begin(null, null); } }, 'Begin a campaign'),
    others.length ? el('p', {}, open ? 'Close the table to go to another:' : 'Go to another:') : null,
    // The players at the table are in this one.
    ...others.map((c) => el('button', { type: 'button', disabled: open || null, onClick: () => change(c) }, c.name || 'No name')),
    shelf.length ? el('p', {}, 'Put away. You can read them:') : null,
    ...shelf.map((c) => el('div', { class: 'life-away' }, el('button', { type: 'button', disabled: open || null, onClick: () => { shut(true); see(null); does('lookAt', c)(); } }, c.name || 'No name'),
      el('button', { type: 'button', disabled: open || null, 'aria-label': `Take ${c.name || 'it'} out again`, onClick: () => { shut(true); see(null); does('takeOut', c)(); } }, 'Take it out again'))),
    el('p', {}, open ? 'Close the table to open a file:' : 'From another computer, or from your shelf:'),
    el('button', { type: 'button', disabled: open || null, 'data-keep': 'life:open-file', onClick: () => { shut(true); does('openFile')(); } }, 'Open a campaign file'),
  ].filter(Boolean));
  list.querySelector('button').focus();
}

async function change(c) {
  shut(true);
  try { await setActive(c.id); } catch (err) { toast(err.message || String(err), 'bad'); return; }
  live.wake('campaigns');      // our own saves come over no wire: the open screen reads it again
}

async function rename(c) {
  shut(true);
  const name = (await sheetPrompt({ title: 'Rename the campaign', label: 'New name', value: c.name || '' }))?.trim().slice(0, 80);
  if (!name || name === c.name) return;
  try { await changeCampaign(c, (is) => { is.name = name; }); } catch (err) { toast(err.message || String(err), 'bad'); return; }
  toast(`It is ${name} now`, 'ok');
  live.wake('campaigns');
  // An open table says the name too.
  await session.refresh().catch(() => {});
}

document.addEventListener('pointerdown', (e) => { if (parts?.list && !e.target.closest?.('.life-who')) shut(); });
// On the window, which hears it first: what else Escape closes stays open.
window.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || !parts?.list) return;
  e.preventDefault();
  e.stopPropagation();
  shut(true);
}, true);
