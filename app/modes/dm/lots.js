/**
 * A long work of the helper: a whole chapter, or a whole book. The server asks
 * the questions one after the other (tools/lots.py), so it goes on when the DM
 * opens another page or loads this one again.
 *
 * Here it is started and stopped, looked at now and then, and what came is laid
 * down on the pages it is about, each piece as a draft that waits. That is done
 * from what is saved and not from what is open, so it is right on every page and
 * in every campaign. Laying a piece down twice is laying it down once.
 */

import { el, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import * as live from '../../core/live.js';
import { changePage } from '../../core/pages.js';
import { askLot, dealName, lotNow, spentNow } from '../../core/providers.js';
import { putDrafts, putNoticed } from '../../core/screen.js';
import { chapterLines, holesFound } from '../../core/book-works.js';
import { rungName } from './screen-model.js';

const LOOK_MS = 1500;
let lot = null;             // as the server told it last
let timer = null;
let looking = null;
// How this page follows it: seen at work here, its end said, the words of that, and whether something waits to be saved.
const follow = (id = '', seen = false) => ({ id, seen, told: false, last: '', stuck: false });
let laid = follow();
const ears = new Set();
const tell = () => ears.forEach((fn) => fn());

/** `fn` is called when it moved on, ended, or laid something down. */
export const onLot = (fn) => { ears.add(fn); };
/** The one that runs: { id, title, job, done, of, part, parts }, or null. */
export const lotAtWork = () => (lot?.how === 'works' ? lot : null);

/** "question 2 of 3", or "part 3 of 4" of a book that is too long for one. */
const howFar = (x) => (x.parts > 1 ? `part ${x.part} of ${x.parts}` : `question ${Math.min(x.done + 1, x.of)} of ${x.of}`);
/** "the helper is reading The Salt Bell: question 2 of 3" */
export const lotWords = (x = lotAtWork()) => (x ? `the helper is ${x.job === 'dm_chapter_draft' ? 'filling' : 'reading'} ${x.title}: ${howFar(x)}` : '');

/** Ask how far it is. While it is at work, again and again. */
export function lookAtLot() {
  clearTimeout(timer);
  looking ||= read().finally(() => {
    looking = null;
    // What could not be laid down is still on the server.
    if (lotAtWork() || lot?.answers?.length) timer = setTimeout(lookAtLot, LOOK_MS);
  });
  return looking;
}

async function read() {
  const now = await lotNow();
  if (now === undefined) return;       // not said: it is asked again while one is at work
  const was = lot;
  const more = now?.answers?.length || 0;
  lot = now;
  if (now && laid.id !== now.id) laid = follow(now.id);
  if (now?.how === 'works') laid.seen = true;
  const moved = JSON.stringify([was?.id, was?.done, was?.how]) !== JSON.stringify([now?.id, now?.done, now?.how]);
  const mine = laid;                   // another may be started while this one is laid down
  const { stuck } = mine;
  mine.stuck = more > 0 && !await layDown(now).then(() => true, () => false);
  // One that ended before this page was opened is no news, unless it brought something.
  if (!mine.stuck && mine === laid && now && now.how !== 'works' && !mine.told && (mine.seen || more)) said(now);
  // It goes on, or ends, also while what it brought cannot be saved.
  if (moved || mine.stuck !== stuck || (more && !mine.stuck)) { spentNow(); tell(); }
}

/**
 * What came, on its pages, one answer after the other. Only one that is saved is
 * told to the server as taken, with what it came to: the server counts for all
 * windows. It throws when a page cannot be read or saved, and then that answer
 * and those after it are still on the server, and are asked for again.
 */
async function layDown(now) {
  const saved = new Set();
  const isHoles = now.job === 'dm_book_holes';
  const made = { rung: rungName(now.deal), from: now.title };
  try {
    while (now.answers.length) {
      const [answer] = now.answers;
      // eslint-disable-next-line no-await-in-loop
      const by = isHoles ? await holes(now, answer) : await lines(now, answer);
      const came = { things: 0, pages: [] };
      for (const [id, found] of by) {
        // eslint-disable-next-line no-await-in-loop
        const page = await db.get('pages', id);
        if (!page) continue;
        // eslint-disable-next-line no-await-in-loop
        await changePage(page, (p) => (isHoles ? putNoticed(p, found, made) : putDrafts(p, found, made)));
        came.things += found.length;
        came.pages.push(id);
        saved.add(id);
      }
      const unused = (isHoles ? answer.said?.notes?.length || 0 : 0) - came.things;
      // eslint-disable-next-line no-await-in-loop
      const got = await askLot({ do: 'taken', id: now.id, n: now.from + 1, ...came, unused });
      if (!got.ok) throw new Error(got.reason);
      now.from += 1;
      now.answers.shift();
      if (got.lot?.id === now.id) now.laid = got.lot.laid;
    }
  } finally {
    if (saved.size) live.wakeFor('pages', [...saved]);      // our own saves come over no wire: the open screen reads them again
  }
}

// A page that is gone is none. One that cannot be read just now is an error, and no reason to throw an answer away.
const readAll = async (ids) => (await Promise.all([...new Set(ids)].map((id) => db.get('pages', id)))).filter((p) => p && !p._error);
async function lines(now, answer) { return chapterLines(answer, await readAll((Array.isArray(answer.about) ? answer.about : []).map((a) => a.page)), Number(now.about?.level) || 1); }
async function holes(now, answer) {
  const ids = Array.isArray(now.about?.scenes) ? now.about.scenes : [];
  const named = (answer.said?.notes || []).map((x) => ids[Number(/\d+/.exec(String(x?.scene))?.[0]) - 1]).filter(Boolean);
  return holesFound(answer, ids.map((id) => ({ id })), await readAll(named));
}

/** How it ended, once, and kept for the card. */
function said(now) {
  const { things: n, pages, unused } = now.laid;
  const what = now.job === 'dm_book_holes' ? `${n} note${n === 1 ? '' : 's'}` : `${n} draft${n === 1 ? '' : 's'}`;
  const where = `${pages} scene${pages === 1 ? '' : 's'}`;
  const got = n ? `${what} wait${n === 1 ? 's' : ''} for you, in ${where}.` : now.job === 'dm_book_holes' && now.how === 'done' && !unused ? `${now.lost ? 'The rest' : 'It'} found nothing missing.` : 'Nothing came of it that could be used.';
  const how = now.how === 'stopped' ? `Stopped after ${now.done} of ${now.of}.${now.mayBePaid ? ' The last question was already sent and may be paid for.' : ''}`
    : now.how === 'failed' ? `It ended after ${now.done} of ${now.of}. ${now.trouble}` : `The helper is done with ${now.title}.${now.lost ? ` But ${now.lost} of its ${now.of} questions brought nothing that could be used. ${now.trouble}` : ''}`;
  laid.told = true;
  laid.last = `${how} ${got}`;
  toast(laid.last, now.how === 'done' && !now.lost ? 'ok' : 'warn');
}
/** The last words of the last one, until they were closed: { words, bad }. `waits`: something of it is not saved yet. */
export const lotEnded = () => (lot && lot.how !== 'works' && laid.stuck && lot.answers?.length ? { words: 'What the helper brought cannot be saved just now. The app tries again.', bad: true, waits: true } : lot && lot.how !== 'works' && laid.id === lot.id && laid.last ? { words: laid.last, bad: lot.how === 'failed' } : null);
export const closeLot = () => { laid.last = ''; tell(); };

/** What it would cost: { ok, service, cents, againCents, questions, parts } or { ok: false, reason }. Nothing of it goes further than the app's own server. */
export const lotTerms = (work, rung = null) => askLot({ ...work, do: 'terms', rung: rung || undefined });

/** Off it goes, on the terms that were shown. A dear one is asked about a second time. */
export async function startLot(work, rung, deal) {
  const agreed = { service: deal.service, model: deal.model, cents: deal.cents };
  const send = (more = {}) => askLot({ ...work, do: 'start', rung: rung || undefined, agreed: { ...agreed, ...more } });
  let got = await send();
  if (got.askTwice) {
    if (!window.confirm(`${got.reason}\n\nSend it all the same?`)) return { ok: false, reason: 'Nothing was sent.' };
    got = await send({ twice: { cents: got.cents ?? null } });
  }
  if (got.ok) { lot = got.lot; laid = follow(lot.id, true); tell(); lookAtLot(); }
  return got;
}

export async function stopLot() {
  if (!lot) return;
  const got = await askLot({ do: 'stop', id: lot.id });
  if (!got.ok) toast(got.reason, 'bad');
  lookAtLot();
}

/** The line that says how far it is, with Stop. `keep` names the button for this place. */
export function lotStrip(keep) {
  const x = lotAtWork();
  if (!x) return null;
  const words = lotWords(x);
  return el('div', { class: 'strip', role: 'status' }, el('span', { class: 'grow' }, `${words[0].toUpperCase()}${words.slice(1)}. You can go on.`),
    el('button', { type: 'button', class: 'act ghost small', 'data-keep': keep, 'aria-label': 'Stop the helper', title: x.deal.paid ? `${dealName(x.deal)} may count the question that is under way.` : null, onClick: stopLot }, 'Stop'));
}
