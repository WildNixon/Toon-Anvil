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
 * first one, whether a book is being read.
 */

import { el, getState, toast } from '../core/store.js';
import { db } from '../core/db.js';
import * as live from '../core/live.js';
import * as session from '../core/session.js';
import { logOf, subscribe as onEvent } from '../core/events.js';
import { changeCampaign, listCampaigns, setActive } from '../core/campaign.js';
import { pagesOf } from '../core/pages.js';
import { nowReading } from '../core/shelf.js';
import { STEPS, lifeOf } from '../core/life.js';
import { screenOf } from '../core/screen.js';
import { sheetPrompt } from './kit.js';
import { go, runScreen } from '../app.js';
import { hostTable, startSession } from '../modes/lobby/begin.js';
import { askAndClose, recapWaits, writeRecap } from '../modes/lobby/close.js';
import { openAt } from '../modes/dm/shared.js';
import { typing } from '../modes/dm/desk-keys.js';
import { onFightMoved, state as fight } from '../modes/dm/runner.js';

const LOOK_MS = 4000;

let host = null;
let parts = null;          // the pieces of the row, made once
let now = null;            // what lifeOf() said last
let told = null;           // { campaign, pages, scene, foes, hands }: undefined campaign is one nobody has told of yet
let nights = { of: null, ids: new Set() };      // the sessions of this campaign that were ever started
let reading = null;
let timer = null;
let busy = false;

const shown = () => Boolean(host?.isConnected) && !host.hidden;
const tabNow = () => (getState().mode === 'dm-screen' ? getState().part || 'main' : 'elsewhere');
/** What only the open Screen can do. A screen that was left has no hands. */
const hands = () => (getState().mode === 'dm-screen' && told?.hands) || null;

/** The row is on the page. Called with every change of the menu. */
export function show(into) {
  if (into !== host) { host = into; build(); }
  if (told && nights.of !== idNow()) look();
  draw();
}

/** What the open screen has: { campaign, pages, scene?, foes?, hands? }. `foes` are those of the scene that can still be brought in. Pages of other campaigns may be among them. */
export function tell(facts) {
  const was = idNow();
  told = facts;
  if (nights.of === null || idNow() !== was) look();
  draw();
}
const idNow = () => told?.campaign?.id || '';

/* ------------------------------------------------------------------ */
/* what it asks for itself                                             */
/* ------------------------------------------------------------------ */

let looking = null;
/** One at a time, and once more when somebody asked meanwhile. */
function look() {
  if (looking) { looking.again = true; return; }
  const mine = looking = { again: false };
  read().catch(() => {}).then(() => {
    looking = null;
    if (mine.again) look(); else draw();
  });
}

async function read() {
  const id = idNow();
  const starts = await logOf(['session_start']).catch(() => []);
  // Only its own: a start from before the log knew campaigns would make a new one an old one.
  nights = { of: id, ids: new Set(starts.filter((e) => id && e.campaignId === id).map((e) => e.sessionId || e.id)) };
  clearTimeout(timer);
  const got = nights.ids.size || db.mode !== 'server' ? null : await nowReading().catch(() => null);
  reading = got?.reading?.[0] || null;
  if (reading) timer = setTimeout(() => { if (shown()) look(); else reading = null; }, LOOK_MS);
}

live.subscribe(['table', 'campaigns'], () => { if (shown()) look(); });
session.onOwnChange(() => { if (shown()) look(); });
onEvent((e) => { if (e.type === 'session_start') look(); });
onFightMoved(() => draw());

/* ------------------------------------------------------------------ */
/* the scenes whose fight is over                                      */
/* ------------------------------------------------------------------ */

// So that a fight that was fought is not offered again. For this tab of the browser.
const FOUGHT = 'toonanvil.fought';
let fought = null;         // { fight, scene }
function doneScene(scene) {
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
const PLACE = { 'bring-in': 'dm-deck', 'get-ready': 'dm-screen/campaign', play: 'dm-screen/main', 'wind-down': 'dm-screen/campaign' };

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

function draw() {
  if (!host || !parts) return;
  // Until a screen has told of its campaign, nothing is said that would be wrong a moment later.
  const waits = !told || nights.of !== idNow();
  host.toggleAttribute('data-waits', waits);
  if (waits) return;
  const campaign = told.campaign || null;
  const pages = campaign ? pagesOf((told.pages || []).filter((p) => !p._error), campaign) : [];
  const open = session.isOpen();
  const started = open && session.started();
  // With the table closed, the session that goes on if it opens again now: only the server knows.
  const tonight = session.current()?.sessionId;
  const turn = fight.started ? fight.combatants[fight.turn] : null;
  now = lifeOf({ campaign, pages, reading, nights: nights.ids.size + (started && tonight && !nights.ids.has(tonight) ? 1 : 0), goesOn: !started && nights.ids.has(tonight), ended: recapWaits(campaign), tab: tabNow(),
    players: open ? (session.current()?.profiles || []).filter((p) => p.role === 'player').length : 0,
    table: { open, started },
    fight: { in: fight.combatants.length, foes: fight.combatants.filter((c) => c.side !== 'ally').length, wait: hands() ? told.foes : 0, on: fight.started, who: turn?.name || '', done: doneScene(screenOf(campaign).scene || told.scene || null) } });
  put(parts.name, campaign?.name || 'No campaign');
  put(parts.words, now.next.words);
  parts.words.parentNode.title = now.next.words;
  const at = STEPS.findIndex(([id]) => id === now.step);
  const key = JSON.stringify([at, now.night]);
  if (parts.steps.dataset.shows !== key) {
    parts.steps.dataset.shows = key;
    parts.steps.replaceChildren(...STEPS.map(([id, label], i) => el('li', { class: i < at ? 'is-done' : i === at ? 'is-now' : null, 'aria-current': i === at ? 'step' : null },
      i < at ? el('button', { type: 'button', title: `Look at it again: ${label}`, onClick: () => go(PLACE[id]) }, el('span', { 'aria-hidden': 'true' }, '\u2713 '), label, el('span', { class: 'vh' }, ' (done)'))
        : el('span', {}, `${label}${i === at && now.night ? `, session ${now.night}` : ''}`))));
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
  begin: (_, c) => go(c ? 'lobby' : 'dm-deck'),
  reading: () => go('dm-setup'),
  book: (_, c) => openAt('dm-deck', { book: { slug: c.sourceSlug, name: c.sourceName } }),
  fill: (next) => (hands() ? hands().fill(next.scene) : go('dm-screen/main')),
  // Run hides drafts, and the lines that are open.
  drafts: async (next) => { runScreen(false); await hands()?.scene(next.scene); go(`dm-screen/${next.tab}`); },
  host: async () => { if (await hostTable()) go('lobby'); },
  code: () => go('lobby'),
  start: async () => { if (await startSession('screen')) go('dm-screen/main'); },
  close: async (_, c) => { if (await askAndClose(c, 'screen')) go('dm-screen/main'); },
  recap: () => writeRecap(),
  tab: (next) => go(`dm-screen/${next.tab}`),
  scene: (next) => (hands() ? hands().scene(next.scene) : go('dm-screen/main')),
  // The fight's own ways to begin and to go on are the Screen's.
  foes: () => (hands() ? hands().foes() : go('dm-screen/combat')),
  fight: () => (hands() ? hands().fight() : go('dm-screen/combat')),
  turn: () => (hands() ? hands().turn() : go('dm-screen/combat')),
};

/** One press, once: a second one that comes while the first is at work is no second press. */
async function act() {
  if (busy || !now) return;
  busy = true;
  try { await DOES[now.next.does](now.next, told?.campaign || null); } catch (err) { toast(err.message || String(err), 'bad'); } finally { busy = false; }
  draw();
}

/* Space, as a button has it: ready when it goes down, done when it comes up. So
   the same press does not also answer the question it brings up. */
let held = false;
const ELSEWHERE = 'button, a, summary, input, label, audio, video, [role=button], [role=slider], [role=tab], [tabindex="0"]';
document.addEventListener('keydown', (e) => {
  if (e.key !== ' ') { held = false; return; }
  if (e.repeat && held) { e.preventDefault(); return; }
  held = false;
  if (!shown() || host.hasAttribute('data-waits') || e.defaultPrevented || e.repeat || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
  if (typing(e.target) || e.target.closest?.(ELSEWHERE) || document.querySelector('.sheet-backdrop, dialog[open], [role=dialog]')) return;
  held = true;
  e.preventDefault();      // the page stays where it is
});
document.addEventListener('keyup', (e) => {
  if (e.key !== ' ' || !held) return;
  held = false;
  if (shown()) act();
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
  const others = all.filter((c) => c !== mine);
  const open = session.isOpen();
  list.append(...[
    mine ? el('button', { type: 'button', 'data-keep': 'life:rename', onClick: () => rename(mine) }, 'Rename') : el('button', { type: 'button', onClick: () => { shut(); go('dm-deck'); } }, 'Begin a campaign'),
    others.length ? el('p', {}, open ? 'Close the table to go to another:' : 'Go to another:') : null,
    // The players at the table are in this one.
    ...others.map((c) => el('button', { type: 'button', disabled: open || null, onClick: () => change(c) }, c.name || 'No name')),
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
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && parts?.list) shut(true); });
