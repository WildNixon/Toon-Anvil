/**
 * "Balance all" on the screen: the list of what was measured, what stands to be
 * changed, and the card that asks after a new book was read.
 *
 * Nothing here changes a number. A press on Keep does, through the bench, which
 * saves the balanced numbers with the author's own beside them (rules.js).
 *
 * The run belongs to the app and not to the screen: it goes on when the bench is
 * drawn anew or left, and what it found is kept on this device, so that the same
 * rules are never measured twice.
 */

import { compendia, dataFile } from '../core/db.js';
import { el, inWords, selfPainting, repaint, toast } from '../core/store.js';
import { isDm } from '../core/session.js';
import { VERSION } from '../version.js';
import { afterPress } from './correct.js';
import { answerKey, changesOf, countsOf, doubtsOf, groupOf, inKeepAll, isThin, isUnseen, makeRun, mostly, newBooks, offWords, seenWords, useSpells } from './balance.js';
import { openLanes } from './balance-lanes.js';

const HOST = 'data-balance';
const KEPT = 'toonanvil.balanced';        // what was measured: { version, rows: [[key, result]] }
const SEEN = 'toonanvil.balanceSeen';     // the books that are no news any more
const ASKED = 'toonanvil.balanceAsked';   // until the shelf was listed once: { book: was the card answered }
const ALWAYS = 'toonanvil.balanceAlways';
const MOST = 1500;                        // answers that are kept; one is about 300 letters

/** What the bench gives: { draw, onScreen(), booksOf(doc), bench(), keep(item, books), back(item), open(item),
 *  withOwn(items, siblings) }: that one gives those of a class of the user's own their class. */
let app = null;
export function useBalance(hooks) { app = hooks; }

/* ------------------------------------------------------------------ */
/* what this device remembers                                          */
/* ------------------------------------------------------------------ */

const recall = (key) => { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } };
const remember = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* no room, or no storage: this page remembers it */ } };

let answers = null;
let writing = 0;
const cache = {
  all() {
    if (!answers) {
      const had = recall(KEPT);
      // Another version may play a fight differently.
      answers = new Map(had?.version === VERSION && Array.isArray(had.rows) ? had.rows : []);
    }
    return answers;
  },
  get(key) { return this.all().get(key) || null; },
  set(key, result) {
    const all = this.all();
    all.delete(key);
    all.set(key, result);
    while (all.size > MOST) all.delete(all.keys().next().value);
    clearTimeout(writing);
    writing = setTimeout(() => remember(KEPT, { version: VERSION, rows: [...all] }), 200);
  },
};

let always = null;
const isAlways = () => (always ??= recall(ALWAYS) === true);
const alwaysBox = () => el('label', { class: 'hb-always' }, el('input', { type: 'checkbox', checked: isAlways(), 'data-keep': 'balance-always',
  onChange: (e) => { always = e.target.checked; remember(ALWAYS, always); } }), 'Always do this after an import');

/* ------------------------------------------------------------------ */
/* the run                                                             */
/* ------------------------------------------------------------------ */

let run = null;
let titles = [];          // where the things in it came from
let offer = null;         // [{ title, found, get }]: what the card asks about
let wanted = 0;           // starts that are being got ready
let anew = false;         // the next that is ready begins a new list, and those asked for with it join
let asked = [];           // what was asked for together, in that order, whichever is read first
let keeping = null;       // { n, of } while Keep all saves

// Never between the press and the letting go of a button: it would be another button, and the press lost.
const paintAgain = () => repaint(HOST);
const drawAgain = () => app.draw();

const what = () => inWords(titles.length > 3 ? [...titles.slice(0, 2), `${titles.length - 2} more`] : titles);
const count = (group) => run.items.filter((x) => groupOf(x) === group).length;

function changed(step) {
  if (step === 'end' && !app.onScreen()) {
    const n = count('change');
    toast(`Measured: ${what()}. ${n ? `${n} would change. Nothing is changed until you say so in the workshop.` : 'No number would change.'}`, 'ok');
  }
  afterPress(paintAgain);
}

/** Measure these: `items` as balance.js has them. While one run is on, they join it. */
async function begin(title, get) {
  if (!wanted) { anew = !run?.running; asked = []; }
  asked.push(title);
  wanted += 1;
  repaint(HOST);
  try {
    const [items, { SIBLING }, { spells }, { mechanics }] = await Promise.all([get(), import('../sim/tune.js'), compendia('spells'), dataFile('spell-mechanics.json')]);
    useSpells({ spells, mechanics });
    if (!run || anew) {
      anew = false;
      run = makeRun({ openLanes, siblings: SIBLING, cache, changed });
      titles = [];
    }
    if (!titles.includes(title)) titles.push(title);
    titles.sort((a, b) => asked.indexOf(a) - asked.indexOf(b));
    run.add(app.withOwn(items, SIBLING));
    run.start();
  } catch (err) {
    toast(`${title} could not be measured: ${err.message}`, 'bad');
  }
  wanted -= 1;
  await new Promise((drawn) => { afterPress(() => { app.draw(); drawn(); }); });
}

const toPanel = () => { const p = document.querySelector('.hb-balance'); p?.scrollIntoView({ block: 'start' }); p?.querySelector('h3')?.focus({ preventScroll: true }); };

/** The button of a book, of the saved homebrew, or of several pages on the bench. */
export const balanceButton = (title, get) => el('button', { type: 'button', class: 'act small', 'aria-label': `Balance all in ${title}`, disabled: wanted > 0,
  onClick: async (e) => { e.stopPropagation(); await begin(title, get); toPanel(); } }, 'Balance all');

/* ------------------------------------------------------------------ */
/* after an import                                                     */
/* ------------------------------------------------------------------ */

/** Ask about these, or begin at once where that was chosen. Each is { title, found: { subclasses: 3 }, get }. */
function ask(news) {
  if (!isDm() || !news.length) return;
  if (isAlways()) {
    answered(news);
    news.forEach((x) => begin(x.title, x.get));
    toast(`Measuring the subclasses of ${inWords(news.map((x) => x.title))}. Nothing is changed by it.`, 'ok');
    return;
  }
  offer = [...(offer || []).filter((x) => !news.some((y) => y.title === x.title)), ...news];
  afterPress(drawAgain);
}

/** The card was answered for these, so they are asked about no more. Until then a reload asks again. */
function answered(news) {
  const books = news.filter((x) => x.book).map((x) => x.title);
  if (!books.length) return;
  const seen = recall(SEEN);
  // With no list yet the rest of the shelf is not known: libraryRead() sets it down.
  if (seen) remember(SEEN, [...new Set([...seen, ...books])]);
  else remember(ASKED, { ...recall(ASKED), ...Object.fromEntries(books.map((b) => [b, true])) });
}

/**
 * Books that were just read, { document, subclasses, found }. Each is asked
 * about once, and only by the DM or whoever is alone at this computer.
 */
export function bookRead(book) {
  const seen = recall(SEEN);
  const asked = recall(ASKED) || {};
  if (seen?.includes(book.document) || asked[book.document] || !book.subclasses?.length) return;
  if (!seen) remember(ASKED, { ...asked, [book.document]: false });
  ask([asBook(book)]);
}

/** The whole library was listed: what is new in it, `fresh` being the names of what was read just now. */
export function libraryRead(documents, fresh = []) {
  const { news, seen } = newBooks(recall(SEEN), documents, fresh, recall(ASKED) || {});
  remember(SEEN, seen);
  remember(ASKED, {});
  ask(news.map(asBook));
}
const asBook = (b) => ({ title: b.document, book: true, found: b.found || { subclasses: b.subclasses.length }, get: () => app.booksOf(b.document) });

/** Pages that lie on the bench now. One alone has its own button in front of it, so only several are asked about. */
export function pagesRead(n) {
  if (n > 1 || (n && isAlways())) ask([{ title: 'the pages you imported', found: { subclasses: n }, get: app.bench }]);
}

/** The card, or null. It lies over the corner of the screen, and what is under it can still be used. */
export function offerCard(kindWords) {
  if (!offer || !isDm()) return null;
  const news = offer;
  const close = () => { offer = null; answered(news); app.draw(); };
  const found = {};
  for (const x of news) for (const [k, n] of Object.entries(x.found)) found[k] = (found[k] || 0) + n;
  return el('div', { class: 'panel hb-offer', role: 'dialog', 'aria-label': 'Balance what was read?', onKeydown: (e) => { if (e.key === 'Escape') close(); } },
    el('h3', {}, `Read: ${inWords(news.map((x) => x.title))}`),
    el('p', {}, `Found: ${kindWords(found)}.`),
    el('p', { class: 'muted fine' }, 'Shall the subclasses be measured against those of the rules? A big book takes a while, and you can go on working. No number is changed until you say so.'),
    alwaysBox(),
    el('div', { class: 'btnrow' },
      el('button', { type: 'button', class: 'act', onClick: async () => {
        offer = null;
        answered(news);
        app.draw();
        await Promise.all(news.map((x) => begin(x.title, x.get)));
        toPanel();
      } }, 'Balance them now'),
      el('button', { type: 'button', class: 'act ghost', onClick: close }, 'Not now')));
}

/* ------------------------------------------------------------------ */
/* the list                                                            */
/* ------------------------------------------------------------------ */

export const balancePanel = () => (run || wanted ? selfPainting(HOST, paint, { class: 'panel rivets hb-balance' }) : null);

function paint() {
  if (!run) return [el('span', { class: 'lvl' }, 'Balance'), el('p', { class: 'muted' }, 'Getting it ready...')];
  const { n, of, now, left } = run.progress();
  const by = (g) => run.items.filter((x) => groupOf(x) === g);
  const [change, unsure, level, thin, off, held, unjudged, cannot, failed] = ['change', 'unsure', 'level', 'thin', 'off', 'held', 'unjudged', 'cannot', 'failed'].map(by);
  const all = change.filter(inKeepAll);
  const alone = change.filter((x) => !x.kept && !inKeepAll(x)).length;
  return [
    el('span', { class: 'lvl' }, 'Balance'),
    el('h3', { tabindex: '-1' }, `Balance: ${what()}`),
    el('p', { class: 'muted fine' }, 'Each subclass plays the same simulated campaigns to level 20 as one from the rules of its class. One of a class of your own is measured by the other subclasses of that class, beside the closest standard class. '
      + 'Only what the app could map to a rule is in it, and only what counts in a fight. 10% over or under is level. It is a hint, and your table knows better.'),
    of ? el('div', { class: 'hb-progress' },
      el('progress', { max: String(of), value: String(n), 'aria-label': 'Measured' }),
      el('span', { role: 'status' }, run.running ? `${n} of ${of}${now.length ? `: ${inWords(now)}` : ''}${left ? `. About ${left === 1 ? 'a minute' : `${left} minutes`} left` : ''}`
        : n < of ? `Stopped at ${n} of ${of}` : `Measured: ${n} of ${of}`),
      run.running ? el('button', { type: 'button', class: 'act ghost small', onClick: () => run.stop() }, 'Stop')
        : n < of ? el('button', { type: 'button', class: 'act small', onClick: () => run.start() }, 'Go on') : null) : null,
    change.length ? el('div', { class: 'btnrow' },
      el('button', { type: 'button', class: 'act', disabled: !all.length || Boolean(keeping), onClick: () => keepAll(all) },
        keeping ? `Keeping ${keeping.n} of ${keeping.of}...` : all.length ? `Keep all ${all.length}` : 'Keep all')) : null,
    alone ? el('p', { class: 'muted fine' }, `${alone} ${alone === 1 ? 'is' : 'are'} not in Keep all, and the reason stands there. Look at ${alone === 1 ? 'it' : 'them'} one by one.`) : null,
    section('change', 'Would change', change, true),
    section('unsure', 'Not sure, so no change is offered', unsure),
    section('off', 'Not level, and no number that would help', off, true),
    section('held', 'Not level, and left as it is on purpose', held, true),
    section('level', 'Balanced already', level),
    section('thin', 'Too little was measured to say', thin),
    section('unjudged', 'Not judged', unjudged),
    section('cannot', 'Cannot be measured', cannot),
    section('failed', 'The measure broke off', failed, true),
    el('div', { class: 'btnrow' }, alwaysBox(),
      run.running ? null : el('button', { type: 'button', class: 'act ghost small', onClick: () => { run = null; app.draw(); } }, 'Close')),
  ];
}

const section = (id, title, items, open = false) => (items.length ? el('details', { 'data-keep': `balance:${id}`, open, 'data-opened': String(open) },
  el('summary', {}, `${title} (${items.length})`), items.map(row)) : null);

/** A number as it is read out: [1, 2, 3] is "1 to 3". */
const numbers = (v) => (Array.isArray(v) ? [...new Set([Math.min(...v), Math.max(...v)])].join(' to ') : String(v));

const small = (label, item, onClick, cls = 'act ghost small') => el('button', { type: 'button', class: cls, 'aria-label': `${label}: ${item.name}`, disabled: Boolean(keeping || item.busy), onClick }, label);

function row(item) {
  const group = groupOf(item);
  const { result } = item;
  const lines = [];
  const say = (words, cls = 'fine') => lines.push(el('p', { class: cls }, words));
  if (item.why) say(item.why);
  if (result) {
    const moves = group === 'change' || group === 'unsure' ? changesOf(item.brew, result) : [];
    if (group === 'unsure') {
      say(`Against ${result.against}: ${offWords(result.before)}. ${inWords(moves.map((c) => `${c.feature}: ${c.what} ${numbers(c.to)} and not ${numbers(c.from)}`))} looked better, but played again with other dice it was ${offWords(result.check?.before || 0)} before and ${offWords(result.check?.after || 0)} after. So that was the dice, and nothing is offered.`);
    } else if (moves.length) {
      lines.push(el('ul', {}, moves.map((c) => el('li', {}, `${c.feature}: ${c.what} `, el('span', { class: 'hb-move' }, `${numbers(c.from)}, would be `, el('strong', {}, numbers(c.to))),
        c.hand ? el('span', { class: 'chip warn' }, 'you set this one yourself') : null))));
      say(`Against ${result.against}: ${offWords(result.before)} before, ${offWords(result.after)} after. Played again with other dice: ${offWords(result.check.before)} before, ${offWords(result.check.after)} after.`);
    } else if (!result.own) say(`Against ${result.against}: ${offWords(result.after)}.`);
    if (result.own) [result.own.line, ...result.own.parts, result.own.notJudged].filter(Boolean).forEach((words) => say(words));
    if (result.own?.why.length) lines.push(el('details', { 'data-keep': `balance-why:${item.key}` }, el('summary', {}, 'Why this class'), result.own.why.map((words) => el('p', { class: 'fine' }, words))));
    if (!['unsure', 'unjudged'].includes(group) && mostly(result)) say(mostly(result));
    say(seenWords(item.brew), 'muted fine');
    if (!moves.length && !result.own && isUnseen(result)) say('It played every fight just as the other did, so no rule of it was ever used. This does not say that it is balanced.', 'is-warn fine');
    else if (!moves.length && group !== 'unjudged' && isThin(countsOf(item.brew))) say('Less than half of it was measured, so this does not say that it is balanced.', 'is-warn fine');
    const doubts = group === 'change' && !item.kept ? doubtsOf(item) : [];
    if (doubts.length) say(`Not in Keep all. ${doubts.join(' ')}`, 'is-warn fine');
  }
  if (item.brew?.features?.some((f) => f._guess)) say('Some of its levels are a guess of the reader. Open it to put them right.', 'is-warn fine');
  if (item.said) say(item.said, 'is-warn fine');
  return el('div', { class: 'hb-row', 'data-balanced': item.key || item.name },
    el('div', { class: 'hb-info' }, el('strong', {}, item.name || 'No name'), el('span', { class: 'chip' }, item.brew?.class || item.brew?._otherClass || 'class not known'),
      titles.length > 1 ? el('span', { class: 'chip' }, item.from) : null,
      item.kept ? el('span', { class: 'chip ok' }, 'Kept') : null, lines),
    item.kept ? small('Go back to your own numbers', item, () => one(item, async () => { if (await app.back(item)) setBack(item, true); }))
      : group === 'change' ? small('Keep', item, () => one(item, () => keep(item)), 'act small') : null,
    item.kept ? null : small('Open', item, () => app.open(item)));
}

/* ------------------------------------------------------------------ */
/* keeping                                                             */
/* ------------------------------------------------------------------ */

/** Work on one row, with its buttons off meanwhile. */
async function one(item, work) {
  item.busy = true;
  repaint(HOST);
  try { await work(); } finally { item.busy = false; afterPress(drawAgain); }
}

/** Somebody went back to the own numbers, or kept the others after all. The next list knows it too. */
function setBack(item, back) {
  item.kept = !back;
  if (Boolean(item.result.back) === back) return;
  item.result = { ...item.result, back };
  cache.set(answerKey(item), item.result);
}

/** False, with the reason on the row, when it was not kept. */
async function keep(item, quiet = false, books = undefined) {
  item.said = null;
  try {
    await app.keep(item, books);
    setBack(item, false);
    if (!quiet) toast(`${item.name} is saved with the balanced numbers.`, 'ok');
    return true;
  } catch (err) {
    item.said = err.message;
    if (!quiet) toast(err.message, 'warn');
    return err.lost ? null : false;
  }
}

async function keepAll(items) {
  keeping = { n: 0, of: items.length };
  const books = new Map();
  let kept = 0;
  let away = false;
  for (const item of items) {
    keeping.n += 1;
    afterPress(paintAgain);
    // eslint-disable-next-line no-await-in-loop
    const did = await keep(item, true, books);
    if (did) kept += 1;
    away = did === null;
    if (away) break;                      // for the others too
  }
  const left = items.length - keeping.n;
  keeping = null;
  if (away) toast(`The server is not answering. ${kept} of ${items.length} are saved${left ? `, and ${left} ${left === 1 ? 'was' : 'were'} not tried` : ''}. Press Keep all again.`, 'warn');
  else toast(kept === items.length ? `${kept === 1 ? 'One subclass is' : `${kept} subclasses are`} saved with the balanced numbers. Your own numbers stay beside them.`
    : `${kept} of ${items.length} are saved. What stopped the others stands with them.`, kept === items.length ? 'ok' : 'warn');
  afterPress(drawAgain);
}
