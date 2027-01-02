/**
 * DEEDS, THE DM'S SIDE - who has earned one, and the word that sends it.
 *
 * Only what happens while the DM runs the game counts, and nothing is given
 * out by itself: a deed waits here until the DM sends it. The line that sends
 * it (`deed_awarded`) is the deed. The player's phone reads that and nothing
 * else (ui/moments.js), and at a table only a DM may write it.
 *
 * Pressing Run or Set up is a line too (`play_marked`), because which of the
 * DM's screens was open is nothing the record could otherwise say. A DM's page
 * that closes says so too: a game with no DM there is not running.
 */

import { el, getState, toast, watch } from '../core/store.js';
import { log, logAll, logOf, subscribe as onEvent, wholeLog } from '../core/events.js';
import { countInWords, isRunning, owedDeeds } from '../core/deeds.js';
import * as live from '../core/live.js';
import * as session from '../core/session.js';
import * as sfx from '../core/sfx.js';
import { deedBadge } from './art.js';

let host = null;
let owed = [];              // { hero, name, deed }
let folded = false;
let said = 0;               // how many there were when the DM was last told
let timer = null;
let marking = null;
let running = false;         // what this page last said, or found said already
let arrived = false;         // whether this page has looked at what the last one left
const busy = new Set();
// The same page, loaded anew while the game ran: it was gone for a moment, and what happened then counts.
const cameBack = () => !arrived && performance.now() < 60000 && performance.getEntriesByType('navigation')[0]?.type === 'reload';

const on = () => session.isDm() && getState().run;
const key = (o) => `${o.hero}:${o.deed.id}`;

/** Say in the log that the game runs, or stands. Once: a second screen of the DM's changes nothing. */
export function markPlay(now, again = false) {
  marking = (marking || Promise.resolve()).then(async () => {
    if (!session.isDm()) return;
    const was = isRunning(await logOf(['play_marked']));
    running = now;         // before it is written: a page that closes in the middle still says that it did
    if (was !== now) await log('play_marked', { on: now, ...(again ? { again: true } : {}) }, { characterId: null });
  }).catch(() => {});      // offline: the next look tries again
  return marking;
}

/** The DM's page is closing. Said at once, for nothing can be waited for now. Another of theirs that runs the game says it goes on. */
function leaving() {
  if (!on() || !running) return;
  running = false;
  log('play_marked', { on: false }, { characterId: null }).catch(() => {});
}

async function look() {
  if (!on()) {
    owed = [];
    paint();
    // The last page may have had no time to say that it closed. Once, or two screens would go on contradicting each other.
    if (session.isDm() && !arrived) { arrived = true; await markPlay(false); }
    return;
  }
  const again = cameBack();
  arrived = true;
  await markPlay(true, again);
  const heroes = getState().characters || [];
  owed = owedDeeds(await wholeLog(), heroes.map((c) => c.id))
    .map((o) => ({ ...o, name: heroes.find((c) => c.id === o.hero)?.name || 'A hero' }));
  if (!on()) owed = [];
  if (owed.length > said) { folded = false; sfx.play('dm-asks'); }
  said = owed.length;
  paint();
}

const soon = (ms = 700) => { clearTimeout(timer); timer = setTimeout(() => look().catch(() => {}), ms); };

async function settle(list, type) {
  const now = list.filter((o) => !busy.has(key(o)));
  if (!now.length) return;
  now.forEach((o) => busy.add(key(o)));
  paint();
  try {
    await logAll(now.map((o) => [type, { deed: o.deed.id, title: o.deed.title, tier: o.deed.tier }, { characterId: o.hero }]));
    owed = owed.filter((o) => !now.includes(o));
    said = owed.length;
    if (type === 'deed_awarded') toast(now.length === 1 ? `${now[0].name} has it: ${now[0].deed.title}` : `${now.length} deeds sent`, 'ok');
  } catch (err) { toast(err.message || String(err), 'bad'); }
  now.forEach((o) => busy.delete(key(o)));
  paint();
}

function paint() {
  host ||= document.body.appendChild(el('section', { id: 'deeds-desk', class: 'deeds-desk', 'aria-label': 'Deeds waiting for your word' }));
  host.hidden = !owed.length;
  if (!owed.length) { host.replaceChildren(); return; }
  const many = owed.length === 1 ? 'A deed waits for your word' : `${owed.length} deeds wait for your word`;
  const held = document.activeElement?.closest('#deeds-desk') ? document.activeElement.dataset.keep : null;
  host.replaceChildren(
    el('div', { class: 'dd-head' }, el('strong', { role: 'status' }, many),
      el('button', { class: 'act ghost small', 'data-keep': 'deeds:fold', 'aria-expanded': String(!folded), onClick: () => { folded = !folded; paint(); } }, folded ? 'Show' : 'Later')),
    ...(folded ? [] : [
      el('ul', {}, owed.map((o) => el('li', {},
        el('div', { class: 'dd-what' }, el('span', { class: 'dd-who' }, o.name), el('strong', {}, o.deed.title, ' ', deedBadge(o.deed.tier)), el('span', { class: 'muted fine' }, o.deed.line)),
        el('div', { class: 'btnrow' },
          el('button', { class: 'act small', 'data-keep': `deeds:send:${key(o)}`, disabled: busy.has(key(o)), 'aria-label': `Send ${o.deed.title} to ${o.name}`, onClick: () => settle([o], 'deed_awarded') }, 'Send'),
          el('button', { class: 'act ghost small', disabled: busy.has(key(o)), 'aria-label': `Do not give ${o.name} ${o.deed.title}`, onClick: () => settle([o], 'deed_passed') }, 'Not this one'))))),
      owed.length > 1 ? el('button', { class: 'act ghost small', onClick: () => settle([...owed], 'deed_awarded') }, `Send all ${countInWords(owed.length)}`) : null].filter(Boolean)));
  if (held) host.querySelector(`[data-keep="${CSS.escape(held)}"]`)?.focus();
}

/** Called once from boot. It does nothing on a player's screen. */
export function install() {
  onEvent((ev) => { if (!ev.type.startsWith('deed_')) soon(); });
  live.subscribe(['events', 'characters'], () => soon(900));
  // What another screen of the DM's said beside the Story comes as a page that is not there, and on the stream it has no name at all.
  live.subscribe(['pages'], ({ changes, gap }) => { if (gap || changes.some((c) => !c.id || c.id === 'suggested')) soon(900); });
  watch('run', () => { if (!getState().run) markPlay(false); soon(0); });
  window.addEventListener('pagehide', leaving);
  window.addEventListener('pageshow', (e) => { if (e.persisted) soon(0); });
  soon(1500);
}
/** The seat may have changed: called whenever the menu is drawn. */
export const seatChanged = () => { if (Boolean(on()) !== Boolean(host && !host.hidden)) soon(300); };
