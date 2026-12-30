/**
 * A check the DM asks for, on a player's phone: the card that asks, the roll
 * or the typed total that answers, and the line that says it was heard.
 *
 * The call is three kinds of line in the log (core/checks.js), one for each
 * hero asked, and the server gives a phone only those of its own heroes. A DC
 * is in a call only when the DM said it. One that is kept never comes here, so
 * this file has nothing to hide: with no DC it shows no chance, and no word
 * that there is one.
 *
 * The first throw stands. A total is kept on this phone from the moment the
 * dice fall until the DM has it, so a page loaded anew sends the same line and
 * rolls nothing again. A second try (Tactical Mind, Heroic Inspiration, a die
 * somebody lent) is the same throw with the next `n`, and the highest `n`
 * counts whatever order the lines arrive in.
 */

import { el, getState, inWords, sign, sources, toast } from '../../core/store.js';
import { derive } from '../../core/derive.js';
import { makesIt, rollOwn } from '../../core/dice.js';
import { again } from '../../core/db.js';
import { log, logOf } from '../../core/events.js';
import * as session from '../../core/session.js';
import * as live from '../../core/live.js';
import * as sfx from '../../core/sfx.js';
import { chanceWords } from '../../core/fight.js';
import { DEGREE, degreeOf } from '../../core/tablerules.js';
import { tiltWords } from '../../core/tilts.js';
import { CHECK_TYPES, askWords, chanceOf, heroCheck, madeIt, readCalls } from '../../core/checks.js';
import { buzz } from '../buzz.js';
import { cardModel, pushRollCard } from './rollcard.js';

const TRIES = 12;                 // CHECK_TRIES in tools/table.py: so many second tries of one throw
const OVER = 'The DM has finished with that check. Say your new total out loud.';

let calls = [];                   // what is asked of this seat's heroes now, by readCalls()
let unread = true;                // nothing was read yet, or the last read failed
let reads = 0;
let drawAgain = null;             // draws the screen the cards are on
let drawnFor = '';                // which screen that is: it is drawn again only while it is up
const buzzed = new Set();         // the calls this phone has buzzed for
const sending = new Set();        // the heroes whose line is on its way
const tried = new Set();          // lines found here after the page was loaded, and sent once

const here = () => location.hash.split('?')[0];
/** Draw the cards again, where they were drawn last and that screen is still the one shown. */
const redrawNow = () => { if (drawAgain && drawnFor === here()) drawAgain(); };

const keyOf = (c) => `${c.call}|${c.hero}`;
const digits = (n) => [...crypto.getRandomValues(new Uint8Array(n))].map((b) => b % 10).join('');

/* ------------------------------------------------------------------ */
/* what this phone rolled or typed, until the DM has it                */
/* ------------------------------------------------------------------ */

// '<call>|<hero>' -> { throw, n, id, total, nat, by, with, sent, then }.
// `then` is a newer total that waits for the line before it to be through.
const KEPT = 'toonanvil.checkroll';
const kept = new Map();
try {
  for (const [k, v] of JSON.parse(sessionStorage.getItem(KEPT) || '[]')) {
    if (typeof k === 'string' && v && Number.isInteger(v.total) && typeof v.id === 'string') kept.set(k, v);
  }
} catch { /* none */ }
const save = () => { try { sessionStorage.setItem(KEPT, JSON.stringify([...kept])); } catch { /* this page remembers */ } };

/** A new throw: written down before it is sent for the first time. */
function keep(key, { total, nat = null, by }) {
  kept.set(key, { throw: `t-${digits(12)}`, n: 0, id: `ans-${digits(14)}`, total, nat, by, with: null, sent: false, then: null });
  save();
}

/** What the server says to a line it does not take, as it is to be said here. */
const refusal = (err, k) => (k.n > 0 && /check is over/i.test(String(err.message || '')) ? OVER : String(err.message || err));

/**
 * Send what is kept for one hero: one line at a time, and a newer total after
 * the one before it. A line the server refuses is not this hero's total: it is
 * forgotten, and the log is read for what stands.
 */
async function push(key) {
  if (sending.has(key)) return;
  sending.add(key);
  const [call, hero] = key.split('|');
  try {
    for (let k = kept.get(key); k && !k.sent; k = kept.get(key)) {
      try {
        // eslint-disable-next-line no-await-in-loop
        await log('check_answered', { call, throw: k.throw, n: k.n, total: k.total, nat: k.nat, by: k.by, with: k.with },
          { id: k.id, characterId: hero });
      } catch (err) {
        if (err.status >= 400 && err.status < 500) {
          kept.delete(key);
          save();
          toast(refusal(err, k), 'warn');
          unread = true;
          // eslint-disable-next-line no-await-in-loop
          await readChecks();
        } else toast(`Not sent: ${err.why || err.message || err}. Try again.`, 'bad');
        return;
      }
      if (kept.get(key) !== k) return;        // the check ended while the line was on its way
      if (k.then && k.n < TRIES) Object.assign(k, { ...k.then, n: k.n + 1, id: `ans-${digits(14)}`, sent: false, then: null });
      else Object.assign(k, { sent: true, then: null });
      save();
    }
  } finally {
    sending.delete(key);
    redrawNow();
  }
}

/** The total on the card became another one: a second try of the same throw. */
function heard(key, total, nat, words) {
  const k = kept.get(key);
  if (!k || k.n >= TRIES) { toast(OVER, 'warn'); return; }
  const next = { total, nat: nat ?? null, with: String(words || 'a second try').slice(0, 60) };
  if (!k.sent) { k.then = next; save(); return; }
  Object.assign(k, { ...next, n: k.n + 1, id: `ans-${digits(14)}`, sent: false, then: null });
  save();
  push(key);
}

/* ------------------------------------------------------------------ */
/* reading                                                             */
/* ------------------------------------------------------------------ */

const ASKS_AGAIN = (c) => c.kind === 'table' || (c.kind === 'events' && c.id === 'check');

/**
 * Read what is asked of this seat's heroes. `news` is the delivery that asked:
 * only a check, the table, a gap or no news at all is worth a read, and so is
 * any news after a read that failed. With no table, or in the DM's seat, there
 * is nothing. When it cannot be read the last answer stays.
 */
let latest = null;
export function readChecks(news = null) {
  const mine = readNow(news);
  latest = mine;
  return mine;
}
let toldOf = () => {};
/** Who shows on the other screens that a check waits: called after each read. */
export const onChecks = (fn) => { toldOf = fn; };
async function readNow(news) {
  if (!session.isOpen() || session.isDm()) { calls = []; unread = true; toldOf(); return; }
  listen();
  if (!unread && news && !news.gap && news.changes?.length && !news.changes.some(ASKS_AGAIN)) return;
  reads += 1;
  const mine = reads;
  try {
    const owned = [...(session.ownedCharacterIds() || [])];
    const lines = owned.length ? await logOf(CHECK_TYPES) : [];
    // A newer read is on its way. Who asked for this one draws when that is there.
    if (mine !== reads) { await latest; return; }
    // A call belongs to the table that was open when the server wrote it down.
    calls = readCalls(lines, { heroes: owned, since: session.current()?.createdAt || null }).filter((c) => !c.closed);
    unread = false;
  } catch { unread = true; return; }
  const now = new Map(calls.map((c) => [keyOf(c), c]));
  for (const [key, k] of [...kept]) {
    const c = now.get(key);
    // Over, or asked anew: what was rolled for it is history.
    if (!c) kept.delete(key);
    // The line is in the log: its answer was lost on the way back, or another page of theirs sent it.
    else if (!k.sent && !k.then && c.answer?.throw === k.throw && c.answer.n >= k.n) k.sent = true;
  }
  save();
  // What a page loaded anew finds here was rolled before: it is sent, once, and never rolled again.
  for (const [key, k] of kept) {
    if (!k.sent && !tried.has(k.id) && !sending.has(key)) { tried.add(k.id); push(key); }
  }
  toldOf();
}

/**
 * The server tells a phone of a check as `events`/`check` when it knows the
 * seat that asks, which a poll says and a held stream cannot. A stream is told
 * what everybody is told of a line they may not read: `pages`, with no name.
 * So that is worth a look too, at a table: one small read, and the cards are
 * drawn again only when something is asked or answered that was not before.
 */
let listening = false;
function listen() {
  if (listening) return;
  listening = true;
  live.subscribe(['pages'], async (news) => {
    if (!session.isOpen() || session.isDm() || news.gap || !news.changes?.some((c) => c.kind === 'pages' && !c.id)) return;
    const was = JSON.stringify(calls);
    unread = true;
    await readChecks();
    if (JSON.stringify(calls) !== was) redrawNow();
  });
}

const answered = (c) => Boolean(c.answer) || Boolean(kept.get(keyOf(c))?.sent);

/** Does a hero of this seat owe the DM an answer? */
export const wantsCheck = () => session.isOpen() && !session.isDm() && calls.some((c) => !answered(c));

/* ------------------------------------------------------------------ */
/* the cards                                                           */
/* ------------------------------------------------------------------ */

const heroOf = (id) => {
  const { character, characters } = getState();
  return character?.id === id ? character : (characters || []).find((x) => x.id === id) || null;
};
const sheetOf = (id) => {
  const { character, derived } = getState();
  if (character?.id === id && derived) return derived;
  const hero = heroOf(id);
  try { return hero ? derive(hero, sources()) : null; } catch { return null; }
};
const many = () => (session.ownedCharacterIds()?.size || 0) > 1;
const nameOf = (id) => heroOf(id)?.name || 'Your hero';
const whose = (c, then = ': ') => (many() ? `${nameOf(c.hero)}${then}` : '');

// The check whose card had the focus when it was pressed. The card goes, and
// the line that takes its place gets the focus, until they go on themselves.
let held = null;
function holdOn(key) {
  if (!document.activeElement?.closest?.('[data-check]')) return;
  held = key;
  const stop = () => { held = null; for (const w of ['keydown', 'pointerdown']) document.removeEventListener(w, stop, true); };
  // After this press: the key that pressed it is still down.
  setTimeout(() => { for (const w of ['keydown', 'pointerdown']) document.addEventListener(w, stop, true); });
}
/** Once what was drawn is on the page: the focus that fell to the page goes to what stands for that check now. */
function giveFocus() {
  if (!held) return;
  requestAnimationFrame(() => {
    const at = document.activeElement;
    if (!held || (at && at !== document.body && at.isConnected)) return;
    [...document.querySelectorAll('[data-check]')].find((n) => n.dataset.check === held)?.focus({ preventScroll: true });
  });
}

/** One press, one throw, however often a thumb bounces. */
const busy = new Set();
const once = (key, work, redraw) => async () => {
  if (busy.has(key)) return;
  busy.add(key);
  holdOn(key);
  try { await work(); } catch (err) {
    console.error('[checkside]', err);
    toast('That did not work. Try again.', 'bad');
  } finally { busy.delete(key); }
  redraw();
};

/** Roll it in the app: the table's dice show it, and the DM is sent the total. */
async function rollIt(c, redraw) {
  const key = keyOf(c);
  const equipment = sources().equipment;
  // Fetched with the first press: the second tries, the Help that is used up, and the roll mode of the sheet.
  const [extras, mode] = await Promise.all([again(() => import('../../modes/sheet/extras.js')), again(() => import('../../modes/sheet/rollmode.js'))]);
  let { own } = heroCheck(sheetOf(c.hero), c.ask, equipment, c.dc, getState().tableRules);
  if (own.next) {
    // Somebody helps with this one. It is used up before the dice fall.
    const fx = await again(() => import('./effects.js'));
    await fx.ready();
    own = await fx.withHelp(c.hero, own);
    if (!own) return;
  }
  // Asked anew, or ended, while that was fetched: nothing is rolled for a check that is over.
  if (kept.has(key) || !calls.some((x) => keyOf(x) === key && !answered(x))) return;
  const r = rollOwn(own, mode.takeRollMode());
  const kind = c.ask.save ? 'save' : own.tool ? 'tool' : own.skill ? 'skill' : 'check';
  const { label } = own;
  const missed = c.dc !== null && !makesIt(r, c.dc, own.naturals) && own.unsaid?.length;
  const said = { label, kind, dc: c.dc, floor: own.floor || null, byFace: Boolean(own.naturals), why: tiltWords(own.tilt).join(', ') || null,
    extra: missed ? `Not counted: ${inWords(own.unsaid)}` : null };
  const card = pushRollCard(cardModel({ ...said, roll: r }));
  const seat = session.colourOf(c.hero);
  if (seat) { card.dataset.colour = seat; card.style.borderLeftColor = seat; }
  // Written down before it is sent: it is their roll, whatever the line does.
  keep(key, { total: r.total, nat: r.nat, by: 'player' });
  // The table's dice show it like any other roll of theirs: the total, and no DC.
  log('roll', extras.rollPayload(kind, label, r), { characterId: c.hero }).catch(() => {});
  extras.secondTry({ card, hero: c.hero, kind, label, roll: r, dc: c.dc, floor: own.floor || null, said,
    heard: (total, nat, words) => heard(key, total, nat, words) }, redrawNow);
  redraw();
  await push(key);
}

function askCard(c, redraw) {
  const key = keyOf(c);
  const equipment = sources().equipment;
  const d = sheetOf(c.hero);
  const name = nameOf(c.hero);
  const words = askWords(c.ask, equipment);
  const at = d ? heroCheck(d, c.ask, equipment, c.dc, getState().tableRules) : null;
  const box = el('div', { class: 'panel accent save-ask check-ask', role: 'group', 'aria-label': `${words} for ${name}`, tabindex: '-1', 'data-check': key });
  box.append(el('span', { class: 'lvl accent' }, 'The DM asks'),
    el('h3', {}, `${whose(c)}${words}${c.dc !== null ? `, DC ${c.dc}` : ''}`));

  const k = kept.get(key);
  if (k) {
    // Rolled, and not with the DM yet. It is sent again, and not rolled again.
    const on = sending.has(key);
    box.append(el('p', {}, `${name} rolled `, el('strong', {}, String(k.then?.total ?? k.total)),
      on ? '. On its way to the DM.' : '. It has not reached the DM yet.'),
    el('div', { class: 'btnrow' }, el('button', { class: 'act', type: 'button', disabled: on,
      onClick: once(key, () => push(key), redraw) }, 'Send it again')));
    return box;
  }

  const fails = Boolean(at?.own.fails);
  if (c.dc !== null && at && !fails) {
    const { figure, words: how } = chanceWords(chanceOf(at, c.dc));
    box.append(el('p', {}, `${figure}, ${how}.${at.own.unsaid?.length ? ` Not counted: ${inWords(at.own.unsaid)}.` : ''}`));
  }
  if (c.group) box.append(el('p', { class: 'fine' }, 'At least half of you must make it.'));
  if (at?.lacks) box.append(el('p', { class: 'fine' }, `Not proficient with ${c.ask.tool}, so no bonus from them.`));

  const row = el('div', { class: 'btnrow' });
  if (fails) {
    box.append(el('p', { class: 'fine' }, `By the rules this one fails: ${d.condition.fails.join(' and ')}. The DM decides.`));
  } else if (at) {
    const { own } = at;
    const leans = own.advantage === own.disadvantage ? '' : own.advantage ? ', with advantage' : ', with disadvantage';
    row.append(el('button', { class: 'act', type: 'button', 'data-keep': `check-roll:${key}`, onClick: once(key, () => rollIt(c, redraw), redraw) },
      `Roll it ${sign(own.mod)}${(own.dice || []).map((x) => ` ${x.less ? '-' : '+'}${x.dice}`).join('')}${leans}`));
  }
  // Text and not a number field: the first number field of a sheet is the one for damage.
  const typed = el('input', { type: 'text', inputmode: 'numeric', maxlength: '3', autocomplete: 'off', placeholder: 'Your total',
    'data-keep': `check-total:${key}`, 'aria-label': `What ${name}'s real dice came to, with the bonus` });
  const give = once(key, async () => {
    const total = Number(typed.value.trim());
    if (!/^-?\d{1,2}$/.test(typed.value.trim()) || total < -20 || total > 99) {
      toast('Type what your dice came to, bonus and all', 'warn');
      return;
    }
    // Real dice are on the table already: no roll goes to the table's dice, only the total to the DM.
    keep(key, { total, by: 'hand' });
    await push(key);
  }, redraw);
  typed.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); give(); } });
  box.append(row, el('div', { class: 'save-hand' },
    el('label', {}, 'Rolled real dice?', typed),
    el('button', { class: 'act ghost', type: 'button', 'aria-label': `Send ${name}'s total`, onClick: give }, 'Send')));
  return box;
}

/** Which total stands, as far as this phone knows: the log's, or a newer one it sent itself. */
function standing(c) {
  const k = kept.get(keyOf(c));
  const a = c.answer;
  if (k?.sent && (!a || (a.by !== 'dm' && a.throw === k.throw && a.n < k.n))) return k;
  return a || k;
}

/** How it went, once it is answered: a line and not a panel. Made it or not only against a DC the DM said. */
function answeredLine(c) {
  const at = standing(c);
  const { total } = at;
  const d = c.dc === null ? null : sheetOf(c.hero);
  const own = d && heroCheck(d, c.ask, sources().equipment, c.dc, getState().tableRules)?.own;
  const passed = c.dc !== null && madeIt(own, at, c.dc);
  const degree = c.dc === null || c.ask.save ? null : DEGREE[degreeOf(getState().tableRules, passed, at, c.dc, own?.naturals)];
  const how = c.dc === null ? 'the DM has it' : `${passed ? 'made it' : 'failed'}${degree ? ` ${degree}` : ''}`;
  // "Ada Reed, Thieves' Tools: 12, failed.": one colon, before the number.
  return el('div', { class: 'strip save-said check-said', role: 'status', tabindex: '-1', 'data-check': keyOf(c) },
    `${whose(c, ', ')}${askWords(c.ask, sources().equipment)}: ${total}, ${how}.`);
}

/** The phone buzzes for the asking, once for each call, on whatever screen it is. */
export function knock() {
  if (calls.some((c) => !answered(c) && !buzzed.has(c.call) && !kept.has(keyOf(c)))) {
    buzz([90, 60, 90]);
    sfx.play('dm-asks');
  }
  for (const c of calls) buzzed.add(c.call);
}

/**
 * What a check asks of this seat: a card for each hero who owes an answer, and
 * a line for each who gave one, until the DM closes the check. The buzz is for
 * the asking, once for each call.
 */
export function checkPanels(redraw) {
  drawAgain = redraw;
  drawnFor = here();
  if (!session.isOpen() || session.isDm()) return [];
  knock();
  if (held && !calls.some((c) => keyOf(c) === held)) held = null;
  giveFocus();
  return calls.map((c) => (answered(c) ? answeredLine(c) : askCard(c, redraw)));
}
