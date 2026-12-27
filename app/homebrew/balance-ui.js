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
import { bandOf, isWritten, MEASURE_VERSION, WRITTEN } from '../sim/measured.js';
import { afterPress } from './correct.js';
import { answerKey, changesOf, currentRows, doubtsOf, groupOf, inKeepAll, keepRow, makeRun, mostly, newBooks, offWords, seenWords, thinWords, useSpells } from './balance.js';
import { openLanes } from './balance-lanes.js';
import { notWeighedWords } from '../sim/executable.js';
import { isOldBalance } from './rules.js';

const HOST = 'data-balance';
const KEPT = 'toonanvil.balanced';        // what was measured: { measure, rows: [[key, result]] }, the key with its campaign and its measure
const SEEN = 'toonanvil.balanceSeen';     // the books that are no news any more
const ASKED = 'toonanvil.balanceAsked';   // until the shelf was listed once: { book: was the card answered }
const ALWAYS = 'toonanvil.balanceAlways';
const OLD = 'toonanvil.balanceOld';       // the notice of the old measure was answered for these: { measure, ids }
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

/**
 * The test campaign that is measured in: null for the first, or as judge() takes
 * it. No screen offers a choice yet, so for whoever uses the app it is the first.
 */
let chosen = null;
/** Another campaign from now on. The list goes, for two campaigns never stand in one; what was measured is kept. */
export function measureIn(campaign) {
  run?.stop();
  run = null;
  chosen = campaign || null;
}

let answers = null;
let writing = 0;
const cache = {
  all() {
    if (!answers) {
      // Row by row, by its own mark: another version of the app throws none away.
      answers = new Map(currentRows(recall(KEPT)?.rows));
    }
    return answers;
  },
  get(key) { return this.all().get(key) || null; },
  set(key, result) {
    const all = this.all();
    keepRow(all, key, result, MOST, chosen);
    clearTimeout(writing);
    writing = setTimeout(() => this.write(), 200);
  },
  /** What waits to be written, now: every answer puts it off, and a page that is left has no later. */
  write() {
    clearTimeout(writing);
    if (writing) remember(KEPT, { measure: MEASURE_VERSION, rows: [...this.all()] });
    writing = 0;
  },
};
globalThis.addEventListener?.('pagehide', () => cache.write());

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
  measuredOld();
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
    const file = isWritten(chosen) ? (chosen === WRITTEN ? await dataFile('test-campaign.json') : chosen) : null;
    useSpells({ spells, mechanics, ...(file ? { notCast: file.notCast?.spells } : {}) });
    if (!run || anew) {
      anew = false;
      run = makeRun({ openLanes, siblings: SIBLING, cache, changed });
      titles = [];
    }
    if (!titles.includes(title)) titles.push(title);
    titles.sort((a, b) => asked.indexOf(a) - asked.indexOf(b));
    run.add(app.withOwn(items, SIBLING), chosen);
    measuredOld();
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
/* those balanced by a measure that is not used any more               */
/* ------------------------------------------------------------------ */

/**
 * Said once in the library, with their names, until it is answered. Their numbers
 * stay as they are: measuring them again changes none, and Keep is asked for each.
 * `get` gives the items to measure for these ids.
 */
export function oldNotice(homebrew, get) {
  if (!isDm()) return null;
  const seen = recall(OLD);
  const told = seen?.measure === MEASURE_VERSION ? seen.ids || [] : [];
  const old = homebrew.filter((b) => b && !b._error && b.features && !told.includes(b.id) && !hushed.has(b.id) && !inHand(b.id) && isOldBalance(b));
  if (!old.length) return null;
  const one = old.length === 1;
  return el('div', { class: 'hb-old', role: 'group', 'aria-label': 'Balanced by an older measure' },
    el('p', {}, `${one ? 'This one was' : `These ${old.length} were`} balanced by a measure that counted toughness the wrong way round and took any button for strength: `,
      el('strong', {}, inWords(old.map((b) => b.name || b.id))), '. ', one ? 'Balance it again?' : 'Balance them again?'),
    el('p', { class: 'muted fine' }, `${one ? 'Its numbers stay as they are' : 'Their numbers stay as they are'} until you keep others. "Go back to your own numbers" stands with ${one ? 'it' : 'each'} below, as before.`),
    el('div', { class: 'btnrow' },
      el('button', { type: 'button', class: 'act small', disabled: wanted > 0, onClick: async () => {
        const ids = old.map((b) => b.id);
        ids.forEach((id) => starting.add(id));
        await begin('those balanced before', async () => get(ids));
        starting.clear();
        app.draw();
        toPanel();
      } }, one ? 'Balance it again' : 'Balance them again'),
      el('button', { type: 'button', class: 'act ghost small', onClick: () => { answerOld(old.map((b) => b.id)); app.draw(); } }, 'Leave the numbers as they are')));
}
const hushed = new Set();                 // answered on this page, where a browser keeps nothing
const starting = new Set();               // asked for just now, and not in the list yet
/** In the list on the screen: not asked about meanwhile. Closed or reloaded before it was measured, it is asked about again. */
const inHand = (id) => starting.has(id) || Boolean(run?.items.some((x) => x.old && x.id === id));
function answerOld(ids) {
  const seen = recall(OLD);
  ids.forEach((id) => hushed.add(id));
  remember(OLD, { measure: MEASURE_VERSION, ids: [...new Set([...(seen?.measure === MEASURE_VERSION ? seen.ids || [] : []), ...hushed])] });
}
/** Those of the list that have an answer now, or never get one, are answered. */
function measuredOld() {
  const ids = (run?.items || []).filter((x) => x.old && ['done', 'cannot'].includes(x.status) && !hushed.has(x.id)).map((x) => x.id);
  if (ids.length) answerOld(ids);
}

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
  const [change, unsure, level, atleast, thin, off, held, unjudged, cannot, failed] = ['change', 'unsure', 'level', 'atleast', 'thin', 'off', 'held', 'unjudged', 'cannot', 'failed'].map(by);
  const all = change.filter(inKeepAll);
  const alone = change.filter((x) => !x.kept && !inKeepAll(x)).length;
  return [
    el('span', { class: 'lvl' }, 'Balance'),
    el('h3', { tabindex: '-1' }, `Balance: ${what()}`),
    el('p', { class: 'muted fine' }, 'Each subclass plays the same simulated campaigns to level 20 as one from the rules of its class. One of a class of your own is measured by the other subclasses of that class, beside the closest standard class. '
      + 'The number is the average of two things: the damage it does, and how often the hero goes down in a fight. Only what the app could map to a rule is in it, and what no fight weighs is named and not counted. '
      + `Within ${Math.round(bandOf(null) * 100)}% no large difference was seen, which is not the same as none. It is a hint, and your table knows better.`),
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
    section('level', 'No large difference seen', level),
    section('atleast', 'At least level, and something is not weighed', atleast),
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
  if (item.old && result) {
    const [was, single] = [inWords(item.old.map((n) => `${n.feature}: ${n.what} ${n.own}, and ${n.now} since an older measure moved it`)), item.old.length === 1];
    say(`Measured with your own ${single ? 'number' : 'numbers'}. ${was}.`);
    if (group === 'level') say(`Your own ${single ? 'number is' : 'numbers are'} level, so there is no need for the ${single ? 'one' : 'ones'} in use now.`);
  }
  if (item.returned) say('It has your own numbers again.');
  if (result) {
    const moves = group === 'change' || group === 'unsure' ? changesOf(item.brew, result) : [];
    if (group === 'unsure') {
      say(`Against ${result.against}: ${offWords(result.before, result.left)}. ${inWords(moves.map((c) => `${c.feature}: ${c.what} ${numbers(c.to)} and not ${numbers(c.from)}`))} looked better, but played again with other dice it was ${offWords(result.check?.before || 0, result.left)} before and ${offWords(result.check?.after || 0, result.left)} after. So that was the dice, and nothing is offered.`);
    } else if (moves.length) {
      lines.push(el('ul', {}, moves.map((c) => el('li', {}, `${c.feature}: ${c.what} `, el('span', { class: 'hb-move' }, `${numbers(c.from)}, would be `, el('strong', {}, numbers(c.to))),
        c.hand ? el('span', { class: 'chip warn' }, 'you set this one yourself') : null))));
      say(`Against ${result.against}: ${offWords(result.before, result.left)} before, ${offWords(result.after, result.left)} after. Played again with other dice: ${offWords(result.check.before, result.left)} before, ${offWords(result.check.after, result.left)} after.`);
    } else if (!result.own) say(`Against ${result.against}: ${offWords(result.after, result.left)}.`);
    if (result.own) [result.own.line, ...result.own.parts, result.own.notJudged].filter(Boolean).forEach((words) => say(words));
    if (result.own?.why.length) lines.push(el('details', { 'data-keep': `balance-why:${item.key}` }, el('summary', {}, 'Why this class'), result.own.why.map((words) => el('p', { class: 'fine' }, words))));
    if (!['unsure', 'unjudged'].includes(group) && mostly(result)) say(mostly(result));
    if (!result.own && result.left?.length) say(notWeighedWords(result.left));
    if (group === 'atleast') say('So no number is made stronger: it could be making up for just that.', 'muted fine');
    say(seenWords(item.brew, item.campaign), 'muted fine');
    const thin = !moves.length && group !== 'unjudged' && thinWords(item);
    if (thin) say(thin, 'is-warn fine');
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
      : item.old && group !== 'change' && !item.returned ? small('Go back to your own numbers', item, () => one(item, async () => { if (await app.back(item)) Object.assign(item, { old: null, returned: true }); }))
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
    item.old = null;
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
