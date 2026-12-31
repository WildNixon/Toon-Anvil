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
import { cap, el, inWords, selfPainting, repaint, toast } from '../core/store.js';
import { isDm } from '../core/session.js';
import { mainAbilities } from '../sim/closest.js';
import { bandOf, idOf, isWritten, markOf, MEASURE_VERSION, nameOf, oldNameOf, rulesFor, STANDARD } from '../sim/measured.js';
import { howGood } from '../sim/scales/how-good.js';
import { afterPress } from './correct.js';
import { answerKey, askedFor, cautionsOf, changesOf, currentRows, doubtsOf, groupOf, inKeepAll, isClassGuess, keepRow, leftWords, makeRun, missingClasses, mostly, newBooks, notJudgedWords, offWords, oldAnswers, oldWords, seenWords, thinWords, useSpells, withoutMain } from './balance.js';
import { lanesHere, openLanes } from './balance-lanes.js';
import { askList, saysOf } from './ask-ui.js';
import { isOldBalance } from './rules.js';
import { linesFor } from './talk-score.js';

const HOST = 'data-balance';
const KEPT = 'toonanvil.balanced';        // what was measured: { measure, rows: [[key, result]] }, the key with its campaign and its measure
const SEEN = 'toonanvil.balanceSeen';     // the books that are no news any more
const ASKED = 'toonanvil.balanceAsked';   // until the shelf was listed once: { book: was the card answered }
const ALWAYS = 'toonanvil.balanceAlways';
const OLD = 'toonanvil.balanceOld';       // the notice of the new measure was answered, and for which saved ones: { mark, ids }
const EACH = 'toonanvil.balanceEach';     // how long one took here the last time: { mark, ms }
const MOST = 1500;                        // answers that are kept; one is about 300 letters

/** What the bench gives: { draw, onScreen(), booksOf(doc), bench(), keep(item, books), back(item), open(item),
 *  withOwn(items, siblings), hasClass(name), ownClass(name), openSaved(cls), openBook(doc), openClass(doc, name), blankClass(name), missingOf(book), waitFor(cls, docs) }: withOwn gives those of a class
 *  of the user's own their class; those after it are for a class the app does not have. */
let app = null;
export function useBalance(hooks) { app = hooks; }

/* ------------------------------------------------------------------ */
/* what this device remembers                                          */
/* ------------------------------------------------------------------ */

const recall = (key) => { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } };
const remember = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* no room, or no storage: this page remembers it */ } };

/**
 * The test campaign that is measured in, as judge() takes it: the standard one,
 * for whoever uses the app. No screen offers another yet.
 */
let chosen = STANDARD;
/** Another campaign from now on. The list goes, for two campaigns never stand in one; what was measured is kept. */
export function measureIn(campaign) {
  run?.stop();
  run = null;
  chosen = campaign || null;
}

/**
 * How long one subclass takes, in milliseconds, before this device has measured
 * any. Three invented ones of each of the twelve classes, in the real worker in
 * Chromium: 1.45 seconds on average and 5.3 at most on a computer, 6.2 and 23.7
 * with the processor four times as slow, which stands here for a phone. No real
 * phone was measured, so from the third subclass on this device's own time counts.
 */
const FIRST_GUESS = 1500;
const PHONE = 4;
const known = () => { const had = recall(EACH); return had?.mark === markOf(chosen) && had.ms > 0 ? had.ms : null; };
/** "about 3 minutes" */
const inTime = (ms) => { const n = Math.round(ms / 60000); return ms < 45000 ? 'less than a minute' : n < 2 ? 'about a minute' : `about ${n} minutes`; };
/** How long so many will take: by what this device took the last time, or by a guess that says so. */
function howLong(n) {
  const lanes = lanesHere();
  if (known()) return `This takes ${inTime((n * known()) / lanes)} on this device.`;
  const [computer, phone] = [1, PHONE].map((slower) => inTime((n * FIRST_GUESS * slower) / lanes));
  return computer === phone ? `This takes ${computer}.` : `This takes ${computer} on a computer, and ${phone} on a phone.`;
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
  if (run.each) remember(EACH, { mark: markOf(chosen), ms: Math.round(run.each) });
  if (step === 'end' && !app.onScreen()) {
    const n = count('change');
    toast(`Measured: ${what()}. ${n ? `${n} would change. Nothing is changed until you say so in the workshop.` : 'No number would change.'}`, 'ok');
  }
  // The notice goes when nothing old is left to be measured, and it is no part of the list.
  if (step === 'end' && app.onScreen() && document.querySelector('.hb-old')) afterPress(drawAgain);
  else afterPress(paintAgain);
}

/**
 * Measure these: `items` as balance.js has them. While one run is on, they join
 * it. One with only an answer of an older measure is shown with that, and is
 * measured only when somebody pressed for just that: `again`. With `beside` the lines about
 * other classes that are still missing, or still wait, go along into the new list.
 */
async function begin(title, get, again = false, beside = false) {
  if (!wanted) { anew = !run?.running; asked = []; }
  asked.push(title);
  wanted += 1;
  repaint(HOST);
  try {
    const [items, { SIBLING }, { theCampaign }, { spells }, { mechanics }] = await Promise.all([get(), import('../sim/tune.js'), import('../sim/judge.js'), compendia('spells'), dataFile('spell-mechanics.json')]);
    const file = isWritten(chosen) ? await theCampaign(chosen) : null;
    useSpells({ spells, mechanics, ...(file ? { notCast: file.notCast?.spells } : {}) });
    if (!run || anew) {
      anew = false;
      const left = beside ? (run?.items || []).filter((x) => ['class', 'main'].includes(x.whyCode) && !items.some((y) => y.id === x.id && (!y.doc || y.doc === x.doc))).map(askedFor) : [];
      run = makeRun({ openLanes, siblings: SIBLING, cache, changed, each: known() || FIRST_GUESS });
      titles = [];
      if (left.length) run.add(app.withOwn(left, SIBLING), chosen);
    }
    if (!titles.includes(title)) titles.push(title);
    titles.sort((a, b) => asked.indexOf(a) - asked.indexOf(b));
    run.add(app.withOwn(items, SIBLING), chosen, again);
    measuredOld();
    run.start();
  } catch (err) {
    toast(`${title} could not be measured: ${err.message}`, 'bad');
  }
  wanted -= 1;
  await new Promise((drawn) => { afterPress(() => { app.draw(); drawn(); }); });
}

/** Measure one that is saved, from another screen. The workshop has its answer. */
export const measureOne = (title, get) => begin(title, get);

const toPanel = () => { const p = document.querySelector('.hb-balance'); p?.scrollIntoView({ block: 'start' }); p?.querySelector('h3')?.focus({ preventScroll: true }); };

/** The button of a book, of the saved homebrew, or of several pages on the bench. */
export const balanceButton = (title, get) => el('button', { type: 'button', class: 'act small', 'aria-label': `Balance all in ${title}`, disabled: wanted > 0,
  onClick: async (e) => { e.stopPropagation(); await begin(title, get); toPanel(); } }, 'Balance all');

/** Those of the list that "Keep all" would save with changed numbers. */
export const keepable = () => (run?.items || []).filter(inKeepAll);

/* ------------------------------------------------------------------ */
/* the measure has changed                                             */
/* ------------------------------------------------------------------ */

const MARK = markOf(STANDARD);
/** What was answered of the notice. What was said about the measure before it counts for nothing here: this is another change. */
const toldOf = () => { const seen = recall(OLD); return seen?.mark === MARK ? seen : null; };
/** The old answers kept here: somebody has seen their numbers, and the same rules have none of today's measure yet. */
const oldRows = () => oldAnswers([...cache.all()], STANDARD).map(([, result]) => result);
/** What they were measured in: [{ name, items }], and each is named once. `resultOf` finds the answer in one of these. */
function byMeasure(items, resultOf = (x) => x) {
  const all = new Map();
  for (const x of items) { const name = oldNameOf(resultOf(x).by); all.set(name, [...(all.get(name) || []), x]); }
  return [...all].map(([name, its]) => ({ name, items: its }));
}

/**
 * One notice for all of it, in the library, until it is answered: the measure is
 * another one, what became of the answers, and which saved subclasses still have
 * numbers that an older measure moved. Those numbers stay as they are: measuring
 * them again changes none, and Keep is asked for each. Who never measured
 * anything is told nothing. `get` gives the items to measure for these ids.
 */
export function oldNotice(homebrew, get) {
  if (!isDm()) return null;
  const told = toldOf();
  const old = homebrew.filter((b) => b && !b._error && b.features && !told?.ids?.includes(b.id) && !hushed.has(b.id) && !inHand(b.id) && isOldBalance(b, STANDARD));
  const rows = oldRows();
  if (!old.length && (told || read || !rows.length)) return null;
  // Of the first campaign, or balanced by it: other fights. Else only what counts in them is another.
  const fromFirst = rows.some((r) => !isWritten(r.by?.campaign)) || old.some((b) => !isWritten(b.balancedBy?.campaign));
  const from = byMeasure(rows).map((x) => x.name);
  const bands = [...new Set(rows.map((r) => Math.round(bandOf(r) * 100)))].filter((n) => n !== Math.round(rulesFor(STANDARD).band * 100));
  const one = old.length === 1;
  const wrong = old.filter((b) => (b.balancedBy?.campaign ?? 1) === 1 && (b.balancedBy?.measure || 0) < MEASURE_VERSION);
  const names = (list) => el('strong', {}, inWords(list.map((b) => b.name || b.id)));
  return el('div', { class: 'hb-old', role: 'group', 'aria-label': 'Balance is measured in a new way' },
    el('p', {}, el('strong', {}, 'Balance is measured in a new way.')),
    el('p', {}, fromFirst ? `Every subclass now plays the same written adventures, and a difference counts when it is more than ${points(STANDARD)}. Before, dice made up the fights, and it had to be more than ${points(null)}. So do not compare an old number with a new one.`
      : `The adventures are the same, and what counts in them is worked out anew. A difference counts when it is more than ${points(STANDARD)}.${bands.length ? ` Before, it had to be more than ${inWords(bands.map(String))} points.` : ''} So do not compare an old number with a new one.`),
    from.some((name) => name !== nameOf(null)) ? el('p', {}, `Your old answers come from ${inWords(from)}.`) : null,
    old.length ? el('p', {}, `${one ? 'This one still has a number' : `These ${old.length} still have numbers`} that the old measure changed: `, names(old), `. ${one ? 'It stays as it is' : 'They stay as they are'} until you keep another.`) : null,
    wrong.length ? el('p', { class: 'muted fine' }, wrong.length < old.length ? 'For ' : '', wrong.length < old.length ? names(wrong) : null,
      `${wrong.length < old.length ? ' it' : 'It'} also counted toughness the wrong way round and took any button for strength.`) : null,
    el('p', {}, el('strong', {}, 'What to do: '), old.length ? `press "${one ? 'Balance it again' : 'Balance them again'}" to see what the new measure says. Nothing is changed until you press Keep.`
      : 'nothing, if you are happy with your numbers. Your old answers are kept. Press Balance all, and they stand at the end of the list, with a button to measure them again.'),
    el('div', { class: 'btnrow' },
      old.length ? el('button', { type: 'button', class: 'act small', disabled: wanted > 0, onClick: async () => {
        const ids = old.map((b) => b.id);
        ids.forEach((id) => starting.add(id));
        answerOld([]);
        await begin('those balanced before', async () => get(ids), true);
        starting.clear();
        app.draw();
        toPanel();
      } }, one ? 'Balance it again' : 'Balance them again') : null,
      el('button', { type: 'button', class: 'act ghost small', onClick: () => { answerOld(old.map((b) => b.id)); app.draw(); } }, old.length ? 'Leave the numbers as they are' : 'I have read it')),
    old.length ? el('p', { class: 'muted fine' }, howLong(old.length)) : null);
}
const points = (campaign) => `${Math.round(rulesFor(campaign).band * 100)} points`;
let read = false;                        // the notice was answered on this page
const hushed = new Set();                 // answered on this page, where a browser keeps nothing
const starting = new Set();               // asked for just now, and not in the list yet
/** In the list on the screen: not asked about meanwhile. Closed or reloaded before it was measured, it is asked about again. */
const inHand = (id) => starting.has(id) || Boolean(run?.items.some((x) => x.old && x.id === id));
function answerOld(ids) {
  read = true;
  ids.forEach((id) => hushed.add(id));
  remember(OLD, { mark: MARK, ids: [...new Set([...(toldOf()?.ids || []), ...hushed])] });
}
/** Those of the list that have an answer now, or never get one, are answered. */
function measuredOld() {
  const ids = (run?.items || []).filter((x) => x.old && ['done', 'cannot'].includes(x.status) && !hushed.has(x.id)).map((x) => x.id);
  if (ids.length) answerOld(ids);
}

/* ------------------------------------------------------------------ */
/* after an import                                                     */
/* ------------------------------------------------------------------ */

const people = (n) => `${n} ${n === 1 ? 'subclass is' : 'subclasses are'}`;
/** A class that is missing: open the one of the same book, or make it. Nothing saves it by itself, for what was read has guesses in it. */
const classButton = ({ name, doc, row }, cls = 'act small') => (row ? el('button', { type: 'button', class: cls, onClick: () => app.openClass(doc, name) }, `Open the review of ${name}`)
  : el('button', { type: 'button', class: cls, onClick: () => app.blankClass(name) }, `Make the class ${name}`));

/** The lines about it, over the list and in no fold. */
const missingLines = () => [...missingClasses(run.items).map(missingLine), ...withoutMain(run.items).map((m) => { const cls = app.ownClass(m.id); return cls && waitingLine(cls, m); })];
const missingLine = (m) => {
  const cls = app.ownClass(m.name);
  if (cls) return waitingLine(cls, m);
  const row = m.items.find((x) => x.classRow)?.classRow;
  const [n, one] = [m.items.length, m.items.length === 1];
  return el('div', { class: 'hb-noclass', role: 'group', 'aria-label': `The class ${m.name} is missing` },
    el('p', {}, el('strong', {}, `${people(n)} for the ${m.name}, a class the app does not have.`), ` ${one ? 'It was' : 'They were'} not measured.`),
    el('p', { class: 'fine' }, row ? 'The book has this class. Look it over and save it first.' : m.doc ? 'The class is not in this book. Drop the file that has it, or make it yourself.' : 'If its page is open here, save the class first. Else drop the page or the book that has it, or make it yourself.'),
    el('div', { class: 'btnrow' }, classButton({ ...m, row })));
};

const openIt = (cls, more = 'act small') => el('button', { type: 'button', class: more, onClick: () => app.openSaved(cls) }, 'Open the class');
const canPlay = (cls) => mainAbilities(cls).length > 0;

/** The class was saved since, and "Not now" was said, or it came from another screen. One that names no main ability is opened first. */
const waitingLine = (cls, m) => (!canPlay(cls) ? el('div', { class: 'hb-noclass', role: 'group', 'aria-label': `The class ${cls.name} does not say its main ability` },
  el('p', {}, el('strong', {}, `${cls.name} is saved, and does not say its main ability.`), ` ${m.items.length === 1 ? 'One subclass waits' : `${m.items.length} subclasses wait`} for that. Without it nobody can play the class, so nothing of it can be measured.`),
  el('div', { class: 'btnrow' }, openIt(cls))) : el('div', { class: 'hb-noclass', role: 'group', 'aria-label': `The class ${cls.name} is saved` },
  el('p', {}, el('strong', {}, `${cls.name} is saved.`), ` ${m.items.length === 1 ? 'One subclass' : `${m.items.length} subclasses`} waited for it and can be measured now.`),
  el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act small', onClick: async () => {
    let items = [];
    if (m.id) items = m.items.map(askedFor);
    else try { items = await app.waitFor(cls, m.doc ? [m.doc] : []); } catch { /* no server */ }
    if (items.length) await begin(`the subclasses of ${cls.name}`, async () => items, false, true);
    else toast(`The subclasses of ${cls.name} could not be read again. Balance them from their book.`, 'warn');
  } }, `Balance its ${m.items.length === 1 ? 'subclass' : `${m.items.length} subclasses`}`))));

let ready = null;         // { cls, items }: a class was saved, and these had waited for it
/** A whole class was saved for the first time, or says its main ability now: may those that waited for it be measured now? */
export async function classSaved(cls, book = null) {
  if (!isDm()) return;
  const mine = [...missingClasses(run?.items || []).filter((m) => app.ownClass(m.name)?.id === cls.id), ...withoutMain(run?.items || []).filter((m) => m.id === cls.id).flatMap((m) => m.items)];
  let items = [];
  try { items = await app.waitFor(cls, [...new Set([book, ...mine.map((m) => m.doc)].filter(Boolean))]); } catch { return; }   // no server: the button of the book is still there
  if (!items.length) return;
  if (isAlways() && canPlay(cls)) { begin(`the subclasses of ${cls.name}`, async () => items, false, true); return; }
  ready = { cls, items };
  afterPress(drawAgain);
}
function readyCard() {
  const { cls, items } = ready;
  const n = items.length;
  const close = () => { ready = null; app.draw(); };
  const can = canPlay(cls);
  return el('div', { class: 'panel hb-offer', role: 'dialog', 'aria-label': `Balance the subclasses of ${cls.name}?`, onKeydown: (e) => { if (e.key === 'Escape') close(); } },
    el('h3', {}, `${cls.name} is saved`),
    el('p', {}, `${n === 1 ? 'One subclass' : `${n} subclasses`} waited for it: ${inWords(items.slice(0, 5).map((x) => x.name))}${n > 5 ? ` and ${n - 5} more` : ''}. ${can ? `${n === 1 ? 'It' : 'They'} can be measured now.` : `${n === 1 ? 'It cannot' : 'They cannot'} be measured yet: the class does not say its main ability.`}`),
    can ? el('p', { class: 'muted fine' }, `${howLong(n)} No number is changed until you say so.`) : null,
    el('div', { class: 'btnrow' },
      !can ? el('button', { type: 'button', class: 'act', onClick: () => { close(); app.openSaved(cls); } }, 'Open the class')
        : el('button', { type: 'button', class: 'act', onClick: async () => { ready = null; app.draw(); await begin(`the subclasses of ${cls.name}`, async () => items, false, true); toPanel(); } }, `Balance its ${n === 1 ? 'subclass' : `${n} subclasses`}`),
      el('button', { type: 'button', class: 'act ghost', onClick: close }, 'Not now')));
}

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
const asBook = (b) => ({ title: b.document, book: true, missing: app.missingOf(b), found: b.found || { subclasses: b.subclasses.length }, get: () => app.booksOf(b.document) });

/** Pages that lie on the bench now. One alone has its own button in front of it, so only several are asked about. */
export function pagesRead(n) {
  if (n > 1 || (n && isAlways())) ask([{ title: 'the pages you imported', found: { subclasses: n }, get: app.bench }]);
}

/** The card, or null. It lies over the corner of the screen, and what is under it can still be used. */
export function offerCard(kindWords) {
  if (!isDm()) return null;
  if (ready) return readyCard();
  if (!offer) return null;
  const news = offer;
  const close = () => { offer = null; answered(news); app.draw(); };
  const found = {};
  for (const x of news) for (const [k, n] of Object.entries(x.found)) found[k] = (found[k] || 0) + n;
  const missing = news.flatMap((x) => (x.missing || []).filter((m) => !app.hasClass(m.name)).map((m) => ({ ...m, doc: x.title })));
  const can = Math.max(0, (found.subclasses || 0) - missing.reduce((n, m) => n + m.n, 0));
  const [first, other] = [missing.filter((m) => m.row), missing.filter((m) => !m.row)];
  const [names, sum] = [(l) => inWords(l.map((m) => m.name)), (l) => l.reduce((n, m) => n + m.n, 0)];
  const some = can > 0 || !missing.length;
  return el('div', { class: 'panel hb-offer', role: 'dialog', 'aria-label': 'Balance what was read?', onKeydown: (e) => { if (e.key === 'Escape') close(); } },
    el('h3', {}, `Read: ${inWords(news.map((x) => x.title))}`),
    el('p', {}, `Found: ${kindWords(found)}.`),
    // One sentence and one row of buttons, however many: the card lies over the screen, and what is under it must be in reach.
    first.length ? el('p', {}, `This book brings ${first.length > 1 ? `${first.length} classes: ` : 'the class '}${names(first)}. ${first.length > 1 ? 'Their' : 'Its'} ${sum(first) === 1 ? 'one subclass' : `${sum(first)} subclasses`} can be measured once ${first.length > 1 ? 'they are' : 'it is'} saved.`) : null,
    other.length ? el('p', {}, `${people(sum(other))} for the ${names(other)}, ${other.length > 1 ? 'classes' : 'a class'} the app does not have, and cannot be measured yet.`) : null,
    missing.length ? null : el('p', { class: 'muted fine' }, `Shall the subclasses be measured against those of the rules? ${howLong(found.subclasses || 1)} You can go on working. No number is changed until you say so.`),
    some ? alwaysBox() : null,
    el('div', { class: 'btnrow' },
      first.length ? el('button', { type: 'button', class: some ? 'act ghost' : 'act', onClick: () => { close(); if (first.length > 1) app.openBook(first[0].doc); else app.openClass(first[0].doc, first[0].name); } }, first.length > 1 ? 'See the classes' : 'See the class') : null,
      some || other.length > 2 ? null : other.map((m) => el('button', { type: 'button', class: 'act', onClick: () => { close(); app.blankClass(m.name); } }, `Make the class ${m.name}`)),
      some ? el('button', { type: 'button', class: 'act', onClick: async () => {
        offer = null;
        answered(news);
        app.draw();
        await Promise.all(news.map((x) => begin(x.title, x.get)));
        toPanel();
      } }, first.length ? `Balance the other ${can > 1 ? can : 'one'}` : 'Balance them now') : null,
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
    el('p', { class: 'muted fine' }, 'Each subclass plays the same adventures from level 1 to 20 as one from the rules of its class. One of a class of your own is measured by the other subclasses of that class, beside the closest standard class. '
      + `The number is the average of three things: the damage it does, the harm the hero takes, and the harm it keeps off its friends. Only what the app could map to a rule is in it, and what no fight weighs is named and not counted. `
      + `Within ${points(chosen)} no large difference was seen, which is not the same as none. It is a hint, and your table knows better.`),
    el('p', { class: 'muted fine' }, 'What it does in a talk has a line of its own, "In talks": how many talks of 100 the same hero wins with it and without. It is not in the number, and nothing is changed for it.'),
    howGoodFold(chosen, 'balance:how-good'),
    of ? el('div', { class: 'hb-progress' },
      el('progress', { max: String(of), value: String(n), 'aria-label': 'Measured' }),
      el('span', { role: 'status' }, run.running ? `${n} of ${of}${now.length ? `: ${inWords(now)}` : ''}${left ? `. ${cap(inTime(left))} left` : ''}`
        : n < of ? `Stopped at ${n} of ${of}` : `Measured: ${n} of ${of}`),
      run.running ? el('button', { type: 'button', class: 'act ghost small', onClick: () => run.stop() }, 'Stop')
        : n < of ? el('button', { type: 'button', class: 'act small', onClick: () => run.start() }, 'Go on') : null) : null,
    ...missingLines(),
    run.running ? null : askList(run.items.filter((x) => x.isShort || groupOf(x) === 'thin').map((x) => x.brew)),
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
    ...oldPart(by('old')),
    el('div', { class: 'btnrow' }, alwaysBox(),
      run.running ? null : el('button', { type: 'button', class: 'act ghost small', onClick: () => { run = null; app.draw(); } }, 'Close')),
  ];
}

// A fold with something of a model to look over, or to measure again, stands open.
const section = (id, title, items, first = false) => { const open = first || items.some((x) => x.newer || saysOf(x.brew)?.waits);
  return items.length ? el('details', { 'data-keep': `balance:${id}`, open, 'data-opened': String(open) }, el('summary', {}, `${title} (${items.length})`), items.map(row)) : null; };

/**
 * Those with an old answer alone, by themselves: another measure, another
 * band, and never in one list with the others, nor two measures in one fold.
 * The button is the only thing that measures them.
 */
function oldPart(old) {
  if (!old.length) return [];
  const one = old.length === 1;
  const from = byMeasure(old, (x) => x.was);
  return [el('div', { class: 'hb-before' },
    el('p', {}, from.length > 1 ? `${old.length} were measured before: ${inWords(from.map((x) => `${x.items.length} in ${x.name}`))}. Those were other measures, so do not compare the numbers. They are not measured again until you press.`
      : `${one ? 'One was' : `${old.length} were`} measured before, in ${from[0].name}. That was another measure, so do not compare the numbers. ${one ? 'It is' : 'They are'} not measured again until you press.`),
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act small', disabled: Boolean(keeping), onClick: () => { run.again(); } }, one ? 'Measure it again' : `Measure these ${old.length} again`)),
    el('p', { class: 'muted fine' }, howLong(old.length)),
    from.map(({ name, items }) => el('details', { 'data-keep': `balance:old:${name}` }, el('summary', {}, `Measured in ${name} (${items.length})`), items.map((item) => el('div', { class: 'hb-row', 'data-old': item.key },
      el('div', { class: 'hb-info' }, el('strong', {}, item.name || 'No name'), el('span', { class: 'chip' }, item.brew?.class || item.brew?._otherClass || 'class not known'),
        el('span', { class: 'chip warn' }, 'Old measure'), el('p', { class: 'fine' }, oldWords(item)), linesFor(item, () => afterPress(paintAgain))),
      small('Open', item, () => app.open(item)))))))];
}

/** How good the measure is, and what it does not see. `keep` is the name its fold is remembered by. */
export function howGoodFold(campaign, keep) {
  const { lines, missing } = howGood(campaign);
  return el('details', { class: 'hb-howgood', 'data-keep': keep }, el('summary', {}, 'How good this measure is'),
    lines.map((words) => el('p', { class: 'fine' }, words)),
    missing.length ? [el('p', { class: 'fine' }, el('strong', {}, 'What it does not see, or not well')), el('ul', { class: 'fine' }, missing.map((words) => el('li', {}, words)))] : null);
}

/** A number as it is read out: [1, 2, 3] is "1 to 3". */
const numbers = (v) => (Array.isArray(v) ? [...new Set([Math.min(...v), Math.max(...v)])].join(' to ') : String(v));

const small = (label, item, onClick, cls = 'act ghost small') => el('button', { type: 'button', class: cls, 'aria-label': `${label}: ${item.name}`, disabled: Boolean(keeping || item.busy), onClick }, label);

function row(item) {
  const group = groupOf(item);
  const { result } = item;
  const lines = [];
  const say = (words, cls = 'fine') => lines.push(el('p', { class: cls }, words));
  if (item.why) say(item.why);
  if (item.brew && isClassGuess(item.brew)) say('The class is a guess from the words on the page. Open it and say which it is.', 'is-warn fine');
  if (item.old && result) {
    const [was, single] = [inWords(item.old.map((n) => `${n.feature}: ${n.what} ${n.own}, and ${n.now} since an older measure moved it`)), item.old.length === 1];
    say(`Measured with your own ${single ? 'number' : 'numbers'}. ${was}.`);
    if (group === 'level') say(`Your own ${single ? 'number is' : 'numbers are'} level, so there is no need for the ${single ? 'one' : 'ones'} in use now.`);
  }
  if (item.returned) say('It has your own numbers again.');
  // A class of the user's own is always measured in the standard one: the bands between classes are made for no other.
  if (result && idOf(result.by?.campaign) !== idOf(chosen)) say(`Measured in ${nameOf(result.by)}.`);
  if (result) {
    const moves = group === 'change' || group === 'unsure' ? changesOf(item.brew, result) : [];
    if (group === 'unsure') {
      say(`Against ${result.against}: ${offWords(result.before, result.left, bandOf(result))}. ${inWords(moves.map((c) => `${c.feature}: ${c.what} ${numbers(c.to)} and not ${numbers(c.from)}`))} looked better, but played again with other dice it was ${offWords(result.check?.before || 0, result.left, bandOf(result))} before and ${offWords(result.check?.after || 0, result.left, bandOf(result))} after. So that was the dice, and nothing is offered.`);
    } else if (moves.length) {
      lines.push(el('ul', {}, moves.map((c) => el('li', {}, `${c.feature}: ${c.what} `, el('span', { class: 'hb-move' }, `${numbers(c.from)}, would be `, el('strong', {}, numbers(c.to))),
        c.hand ? el('span', { class: 'chip warn' }, 'you set this one yourself') : null))));
      say(`Against ${result.against}: ${offWords(result.before, result.left, bandOf(result))} before, ${offWords(result.after, result.left, bandOf(result))} after. Played again with other dice: ${offWords(result.check.before, result.left, bandOf(result))} before, ${offWords(result.check.after, result.left, bandOf(result))} after.`);
    } else if (!result.own) say(`Against ${result.against}: ${offWords(result.after, result.left, bandOf(result))}.`);
    if (result.own) [result.own.line, ...result.own.parts, ...notJudgedWords(result.own)].forEach((words) => say(words));
    if (result.own?.why.length) lines.push(el('details', { 'data-keep': `balance-why:${item.key}` }, el('summary', {}, 'Why this class'), result.own.why.map((words) => el('p', { class: 'fine' }, words))));
    if (!['unsure', 'unjudged'].includes(group) && mostly(result)) say(mostly(result));
    if (!result.own && leftWords(item.brew, result.left)) say(leftWords(item.brew, result.left));
    if (group === 'atleast') say('So no number is made stronger: it could be making up for just that.', 'muted fine');
    say(seenWords(item.brew, item.campaign, result.idle), 'muted fine');
    const thin = !moves.length && group !== 'unjudged' && thinWords(item);
    if (thin) say(thin, 'is-warn fine');
    if (group !== 'unjudged') cautionsOf(item).forEach((words) => say(words, 'is-warn fine'));
    const doubts = group === 'change' && !item.kept ? doubtsOf(item) : [];
    if (doubts.length) say(`Not in Keep all. ${doubts.join(' ')}`, 'is-warn fine');
  }
  lines.push(...linesFor(item, () => afterPress(paintAgain)));
  if (item.brew?.features?.some((f) => f._guess)) say('Some of its levels are a guess of the reader. Open it to put them right.', 'is-warn fine');
  if (item.said) say(item.said, 'is-warn fine');
  const model = saysOf(item.brew);
  if (item.newer) say('It was saved with other rules since. Measure it again: the number can move, and that is no change in balance.', 'is-warn fine');
  else if (model) lines.push(el('p', { class: 'fine' }, model.waits ? el('strong', {}, model.words) : model.words));
  return el('div', { class: 'hb-row', 'data-balanced': item.key || item.name },
    el('div', { class: 'hb-info' }, el('strong', {}, item.name || 'No name'), el('span', { class: 'chip' }, item.brew?.class || item.brew?._otherClass || 'class not known'),
      titles.length > 1 ? el('span', { class: 'chip' }, item.from) : null,
      item.kept ? el('span', { class: 'chip ok' }, 'Kept') : null, lines),
    item.kept ? small('Go back to your own numbers', item, () => one(item, async () => { if (await app.back(item)) setBack(item, true); }))
      : item.old && group !== 'change' && !item.returned ? small('Go back to your own numbers', item, () => one(item, async () => { if (await app.back(item)) Object.assign(item, { old: null, returned: true }); }))
      : group === 'change' ? small('Keep', item, () => one(item, () => keep(item)), 'act small') : null,
    item.whyCode === 'main' ? small('Open the class', item, () => app.openSaved(item.own.cls)) : null,
    item.newer ? small('Measure it again', item, () => again(item), 'act small') : null,
    model?.waits && !item.newer ? small('Open and look', item, () => app.open(item, true), 'act small') : item.kept ? null : small('Open', item, () => app.open(item)));
}

/** The subclasses of the list, for what a model says of them. */
export const listedBrews = () => (run?.items || []).map((x) => x.brew).filter((b) => b?.features);
/** One of the list was saved with rules that a model proposed: `now` is what is there to be measured. */
export function changedSince(id, uid, now) {
  for (const x of run?.items || []) if (now.key !== x.key && (x.where === 'saved' ? x.id === id : x.uid === uid || (x.doc && x.id === id && x.doc === now.brew.source?.document))) x.newer = now;
}
async function again(item) {
  const { SIBLING } = await import('../sim/tune.js');
  run.swap(item, app.withOwn([{ ...item.newer, from: item.from }], SIBLING)[0], chosen);
  app.draw();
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
