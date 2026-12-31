/**
 * A long work of the helper: a whole chapter, or a whole book. The server asks
 * the questions one after the other (tools/lots.py), so it goes on when the DM
 * opens another page or loads this one again.
 *
 * Here it is started and stopped, looked at now and then, and what came is laid
 * down on the pages it is about, each piece as a draft that waits. That is done
 * from what is saved and not from what is open, so it is right on every page and
 * in every campaign. Laying a piece down twice is laying it down once.
 *
 * A work that was sent to be done overnight, for less, comes back in the same
 * shape (tools/overnight.py), days later perhaps, and is laid down the same way.
 * For a campaign that is put away nothing can be saved: it waits on the server
 * until that is taken out again. No other work of the first sort starts meanwhile,
 * for the server would forget these answers: the DM may throw them away instead.
 */

import { el, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import * as live from '../../core/live.js';
import { changePage } from '../../core/pages.js';
import { changeCampaign, isAway } from '../../core/campaign.js';
import { askLot, dealName, inCents, lotsNow, spentNow } from '../../core/providers.js';
import { putDrafts, putNoticed } from '../../core/screen.js';
import { chapterLines, holesFound } from '../../core/book-works.js';
import { checkFound, layCheck } from '../../core/campaign-works.js';
import { copiedRun, tidyVoice } from '../../core/book-voice.js';
import { rungName } from './screen-model.js';

const LOOK_MS = 1500;
const NIGHT_MS = 60 * 1000;  // for what is out overnight, and for what cannot be laid down now
let lot = null;             // as the server told it last
let nights = [];            // and those that are out overnight, or came back
let timer = null;
let looking = null;
// How this page follows one: seen at work here, its end said, the words of that, and why something of it waits to be saved.
const follow = (id = '', seen = false) => ({ id, seen, told: false, last: '', stuck: '', losing: false });
let laid = follow();
const laidNights = new Map();       // id -> the same for each of those
const ears = new Set();
const tell = () => ears.forEach((fn) => fn());

/** `fn` is called when it moved on, ended, or laid something down. */
export const onLot = (fn) => { ears.add(fn); };
/** The one that runs: { id, title, job, done, of, part, parts }, or null. */
export const lotAtWork = () => (lot?.how === 'works' ? lot : null);
/** The same, or the last one that ended, as the server told it. */
export const lotNow = () => lot;

/** "question 2 of 3", or "part 3 of 4" of a book that is too long for one. */
const howFar = (x) => (x.parts > 1 ? `part ${x.part} of ${x.parts}` : `question ${Math.min(x.done + 1, x.of)} of ${x.of}`);
const DOES = { dm_chapter_draft: 'filling', dm_book_holes: 'reading', campaign_check: 'checking', homebrew_effects: 'looking over the powers of' };
/** "the helper is reading The Salt Bell: question 2 of 3" */
export const lotWords = (x = lotAtWork()) => (x ? `the helper is ${DOES[x.job] || 'reading'} ${x.title}: ${howFar(x)}` : '');

/** Ask how far it is. While it is at work, again and again. */
export function lookAtLot() {
  clearTimeout(timer);
  looking ||= read().finally(() => {
    looking = null;
    // What could not be laid down is still on the server.
    if (lotAtWork() || lot?.answers?.length) timer = setTimeout(lookAtLot, LOOK_MS);
    else if (nights.some((x) => x.how === 'sent' || x.answers.length)) timer = setTimeout(lookAtLot, NIGHT_MS);
  });
  return looking;
}

/** A look that is under way was begun before what was just done, so there is another one after it. */
async function lookAnew() { await looking; lookAtLot(); }

async function read() {
  const now = await lotsNow();
  if (now === undefined) return;       // not said: it is asked again while one is at work
  await readLot(now.lot);
  await readNights(now.nights || []);
}

/** What is out overnight, one after the other. One that is stuck holds up none of the others. */
async function readNights(now) {
  const was = JSON.stringify(nights);
  nights = now;
  let brought = false;
  for (const x of now) {
    if (!laidNights.has(x.id)) laidNights.set(x.id, follow(x.id));
    const mine = laidNights.get(x.id);
    if (x.how === 'sent') { mine.seen = true; continue; }
    const more = x.answers.length;
    // eslint-disable-next-line no-await-in-loop
    mine.stuck = more ? await layDown(x).then(() => '', (err) => err.message || String(err)) : '';
    if (mine.stuck) continue;
    brought ||= more > 0;
    if (!mine.told && (mine.seen || more)) toast(endWords(x), x.how === 'done' && !x.lost ? 'ok' : 'warn');
    mine.told = true;
  }
  if (was !== JSON.stringify(now) || brought) { spentNow(); tell(); }
}

async function readLot(now) {
  const was = lot;
  const more = now?.answers?.length || 0;
  lot = now;
  if (now && laid.id !== now.id) laid = follow(now.id);
  if (now?.how === 'works') laid.seen = true;
  const moved = JSON.stringify([was?.id, was?.done, was?.how]) !== JSON.stringify([now?.id, now?.done, now?.how]);
  const mine = laid;                   // another may be started while this one is laid down
  const { stuck } = mine;
  mine.stuck = more > 0 ? await layDown(now).then(() => '', (err) => { mine.away = err.away ? err.message : ''; return err.message || 'not saved'; }) : '';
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
  if (now.job === 'campaign_check') { await layChecked(now); return; }
  const saved = new Set();
  const isHoles = now.job === 'dm_book_holes';
  await notAway(now);
  const made = { rung: rungName(now.deal), from: now.title };
  try {
    while (now.answers.length) {
      const [answer] = now.answers;
      // eslint-disable-next-line no-await-in-loop
      const from = isHoles ? [] : await passagesOf(now);
      // eslint-disable-next-line no-await-in-loop
      const by = isHoles ? await holes(now, answer) : await lines(now, answer, from);
      const copied = isHoles ? 0 : answer.said?.lines?.length - own(answer, from).said.lines.length;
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
      await taken(now, { ...came, unused, copied });
    }
  } finally {
    if (saved.size) live.wakeFor('pages', [...saved]);      // our own saves come over no wire: the open screen reads them again
  }
}

/** Tell the server that the first answer is safe, and what it came to. */
async function taken(now, came) {
  const got = await askLot({ do: 'taken', id: now.id, n: now.from + 1, ...came });
  if (!got.ok) throw new Error(got.reason);
  now.from += 1;
  now.answers.shift();
  const it = got.lot?.id === now.id ? got.lot : got.nights?.find((x) => x.id === now.id);
  if (it) now.laid = it.laid;
}

const campaignOf = async (now) => { const c = now.about?.campaign ? await db.get('campaigns', now.about.campaign) : null; return c?._error ? null : c; };
/** The campaign it is for, or null when that is gone. It throws when nothing can be saved in it now. */
async function notAway(now) {
  const campaign = await campaignOf(now);
  if (isAway(campaign)) throw Object.assign(new Error(`${campaign.name || 'The campaign'} is put away. What came for it waits until you take it out again.`), { away: true });
  return campaign;
}
/** The passages that went along to show how the book is written. One that is out overnight has them no more, so they are read off the campaign. */
async function passagesOf(now) {
  if (Array.isArray(now.about?.passages)) return now.about.passages;
  return now.night ? (tidyVoice((await campaignOf(now))?.voice)?.passages || []).map((p) => p.text) : [];
}

/** What a check of the whole campaign found: it waits on the campaign, and not on a page. */
async function layChecked(now) {
  while (now.answers.length) {
    const [answer] = now.answers;
    // eslint-disable-next-line no-await-in-loop
    const campaign = await notAway(now);
    // eslint-disable-next-line no-await-in-loop
    const pages = campaign ? await readAll(Array.isArray(now.about?.scenes) ? now.about.scenes : []) : [];
    // eslint-disable-next-line no-await-in-loop
    const got = campaign ? checkFound(answer, now.about, pages, await passagesOf(now)) : { found: [], word: '', copied: 0, unused: answer.said?.found?.length || 0 };
    if (campaign) {
      const made = { rung: rungName(now.deal), from: `the evenings${pages.length ? ' and the book' : ''}`, cents: answer.cents ?? now.cents, about: answer.guess ?? now.centsAreEstimate };
      // eslint-disable-next-line no-await-in-loop
      await changeCampaign(campaign, (c) => { layCheck(c, got, { id: now.id, made, at: new Date().toISOString() }); });
      live.wake('campaigns');
    }
    // eslint-disable-next-line no-await-in-loop
    await taken(now, { things: got.found.length + (got.word ? 1 : 0), pages: [], unused: got.unused, copied: got.copied });
  }
}

// A page that is gone is none. One that cannot be read just now is an error, and no reason to throw an answer away.
const readAll = async (ids) => (await Promise.all([...new Set(ids)].map((id) => db.get('pages', id)))).filter((p) => p && !p._error);
/** The answer without the lines that repeat a passage which went along to show how the book is written. */
const own = (answer, from) => ({ ...answer, said: { ...answer.said, lines: (answer.said?.lines || []).filter((l) => !copiedRun(l?.text, from)) } });
async function lines(now, answer, from) { return chapterLines(own(answer, from), await readAll((Array.isArray(answer.about) ? answer.about : []).map((a) => a.page)), Number(now.about?.level) || 1); }
async function holes(now, answer) {
  const ids = Array.isArray(now.about?.scenes) ? now.about.scenes : [];
  const named = (answer.said?.notes || []).map((x) => ids[Number(/\d+/.exec(String(x?.scene))?.[0]) - 1]).filter(Boolean);
  return holesFound(answer, ids.map((id) => ({ id })), await readAll(named));
}

/** How it ended, in words. */
function endWords(now) {
  const { things: n, pages, unused, copied = 0 } = now.laid;
  const what = now.job === 'dm_book_holes' ? `${n} note${n === 1 ? '' : 's'}` : `${n} draft${n === 1 ? '' : 's'}`;
  const where = `${pages} scene${pages === 1 ? '' : 's'}`;
  const got = now.job === 'homebrew_effects' ? 'What it says waits in the workshop, for you to look over.' : now.job === 'campaign_check' ? (n ? `${n} thing${n === 1 ? ' waits' : 's wait'} for you on Main, under Wind down.` : now.how === 'done' && !unused && !copied ? 'It found nothing that hangs loose.' : 'Nothing came of it that could be used.')
    : n ? `${what} wait${n === 1 ? 's' : ''} for you, in ${where}.` : now.job === 'dm_book_holes' && now.how === 'done' && !unused ? `${now.lost ? 'The rest' : 'It'} found nothing missing.` : 'Nothing came of it that could be used.';
  const how = now.how === 'stopped' ? `${now.night ? `${now.title} was called back` : 'Stopped'} after ${now.done} of ${now.of}.${now.mayBePaid ? ' The last question was already sent and may be paid for.' : ''}`
    : now.how === 'failed' ? `It ended after ${now.done} of ${now.of}. ${now.trouble}` : `The helper is done with ${now.title}${now.night ? `, for ${inCents(now.cents)}` : ''}.${now.lost ? ` But ${now.lost} of its ${now.of} questions brought nothing that could be used. ${now.trouble}` : ''}`;
  return `${how} ${got}${copied ? ` ${copied} line${copied === 1 ? ' was' : 's were'} copied out of your book instead of written, and thrown away.` : ''}`;
}
/** Said once, and kept for the card. */
function said(now) {
  laid.told = true;
  laid.last = endWords(now);
  toast(laid.last, now.how === 'done' && !now.lost ? 'ok' : 'warn');
}
/** The last words of the last one, until they were closed: { words, bad }. `waits`: something of it is not saved yet. */
export const lotEnded = () => (lotWaits() ? { words: laid.losing ? `${lot.answers.length === 1 ? 'One answer' : `${lot.answers.length} answers`} for ${lot.title} would be gone for good.${lot.cents ? ` The work cost ${inCents(lot.cents)}.` : ''} Throw ${lot.answers.length === 1 ? 'it' : 'them'} away?`
  : `What the helper brought cannot be saved just now. ${laid.away || 'The app tries again.'}`, bad: true, waits: true, losing: laid.losing } : lot && lot.how !== 'works' && laid.id === lot.id && laid.last ? { words: laid.last, bad: lot.how === 'failed' } : null);
export const closeLot = () => { laid.last = ''; tell(); };
const lotWaits = () => Boolean(lot && lot.how !== 'works' && laid.stuck && lot.answers?.length);
/** Close one whose answers are not saved yet. The first press asks, and says what is lost. The second throws them away. `no`: they stay. */
export async function loseLot(no = false) {
  if (!lotWaits()) return;
  if (no || !laid.losing) { laid.losing = !no; tell(); return; }
  const got = await askLot({ do: 'close', id: lot.id, lose: true });
  if (got.ok) { await looking; lot = got.lot; toast('Thrown away', 'ok'); } else { laid.losing = false; toast(got.reason, 'bad'); }
  tell();
}
/** Try at once to save what waits. */
export const saveLot = () => lookAnew();

/** What it would cost: { ok, service, cents, againCents, questions, parts } or { ok: false, reason }. Nothing of it goes further than the app's own server. */
export const lotTerms = (work, rung = null) => askLot({ ...work, do: 'terms', rung: rung || undefined });

/** Off it goes, on the terms that were shown. A dear one is asked about a second time. `night`: for less, and nobody waits for it. */
export async function startLot(work, rung, deal, night = false) {
  const agreed = { service: deal.service, model: deal.model, cents: night ? deal.overnight.cents : deal.cents, samples: deal.samples === true, away: Boolean(deal.away), ...(deal.answered ? { answered: deal.answered } : {}) };
  const send = (more = {}) => askLot({ ...work, do: night ? 'overnight' : 'start', rung: rung || undefined, agreed: { ...agreed, ...more } });
  let got = await send();
  if (got.waits) {                     // the last one is over, and this page may only have to lay it down
    await looking;
    await lookAtLot();
    if (!lot?.answers?.length) got = await send();
  }
  if (got.askTwice) {
    if (!window.confirm(`${got.reason}\n\nSend it all the same?`)) return { ok: false, reason: 'Nothing was sent.' };
    got = await send({ twice: { cents: got.cents ?? null } });
  }
  if (got.ok && night) { nights = got.nights; spentNow(); tell(); lookAnew(); }
  else if (got.ok) { lot = got.lot; laid = follow(lot.id, true); tell(); lookAtLot(); }
  return got;
}

/** One that is out overnight: call it back, or close the words of how it ended. */
async function onNight(does, id) {
  const got = await askLot({ do: does, id });
  if (got.ok) nights = got.nights; else toast(got.reason, 'bad');
  tell();
  lookAnew();
}

const clock = (ms) => { const at = new Date(ms); return `${at.toDateString() === new Date().toDateString() ? 'today' : at.toLocaleDateString([], { day: 'numeric', month: 'long' })}, ${at.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`; };
/** A line for each of those, with Cancel while it is out and Close when it is over. `keep` begins the names of the buttons. */
export function nightStrips(keep) {
  return nights.map((x) => {
    const stuck = laidNights.get(x.id)?.stuck || '';
    const out = x.how === 'sent';
    const words = out ? `The helper's work on ${x.title} is out overnight, since ${clock(x.sent * 1000)}. ${x.trouble || (x.called ? 'It was called back. What was done until then still comes, and is paid for.' : 'It may take up to a day. You can go on, and close the app.')}`
      : stuck ? `${x.title} is back. ${stuck}` : endWords(x);
    const press = (name, says, does) => el('button', { type: 'button', class: 'act ghost small', 'data-keep': `${keep}:${x.id}`, 'aria-label': `${name}: ${x.title}`, title: says, onClick: () => onNight(does, x.id) }, name);
    return el('div', { class: `strip${x.how === 'failed' || stuck || (out && x.trouble) ? ' is-trouble' : ''}`, role: 'status', 'data-night': x.id }, el('span', { class: 'grow' }, words),
      out ? (x.called ? null : press('Cancel', `${dealName(x.deal)} may count what is done already.`, 'stop')) : stuck ? null : press('Close', null, 'close'));
  });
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
