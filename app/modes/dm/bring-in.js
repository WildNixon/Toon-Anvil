/**
 * "Bring in" on Main: a book on its way into the campaign. While it is read,
 * Main is the reading. Once it is read, Main says what was found in it, with one
 * button to look it through. With no book, a name is all a campaign needs.
 *
 * Only what the server knows is said here. While a book is read that is the
 * page it is at. What was found is counted when it is done, out of the very
 * list the DM then looks through (core/adventure.js).
 *
 * The looking through itself is not here: an adventure is adventure.js, a
 * setting is bench.js. Both come when they are wanted, and the Deck has the same.
 */

import { el, toast } from '../../core/store.js';
import * as session from '../../core/session.js';
import { changeCampaign } from '../../core/campaign.js';
import { bookNext } from '../../core/life.js';
import { bookNow, getAdventure, getSections, listShelf, readingWords, stopReading, uploadPdf, verdictLine } from '../../core/shelf.js';
import { bookCame, bookSent, booksRead, forgetBook, howToLook } from '../../core/books-read.js';
import { adventuresIn, chapterOf, openGaps, scenesIn } from '../../core/screen.js';
import { sheetPrompt, statTile } from '../../ui/kit.js';
import * as life from '../../ui/life-row.js';
import { scanSteps } from '../../ui/scan-steps.js';
import { booksToBegin, campaignStartBlock, cleanTitle, foundCampaign } from './founding.js';
import { box, btn, fine, fold } from './screen-parts.js';

const many = (n, one, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;

/* ------------------------------------------------------------------ */
/* the two ways to look through                                        */
/* ------------------------------------------------------------------ */

let review = null;         // adventure.js, once it was wanted
let bench = null;          // bench.js
let loading = null;
const load = () => { loading ||= Promise.all([import('./adventure.js'), import('./bench.js')]).then(([a, b]) => { review = a; bench = b; }, (err) => { loading = null; throw err; }); return loading; };

// S.save says itself that a save failed. The bench has to hear it, or it marks as filed what is not.
function useIt(S) { bench?.useBench({ campaign: () => S.now(), amend: async (change) => { S.adopt(await changeCampaign(S.now(), change)); }, draw: S.redraw }); }

/** Is a book open to be looked through? Then Main is that, until it is done or left. */
export function openWork(S) {
  if (!bench) return false;
  useIt(S);
  return review.reviewing() || Boolean(bench.bench());
}

let naming = false;
/** The parts of a setting go into a campaign, so there has to be one. False when the DM thought better of it. */
async function campaignFor(S, book) {
  if (S.now()) return true;
  if (naming) return false;
  naming = true;
  try {
    const name = await sheetPrompt({ title: 'A campaign for this book', label: 'Name of the new campaign', value: cleanTitle(book.name) });
    if (name === null || name === undefined) return false;
    await foundCampaign({ name: name.trim().slice(0, 80), book: { slug: book.doc, name: book.name }, existingCount: S.all.length });
    await S.reread();
    return true;
  } finally { naming = false; }
}

/** Open a book: { doc, name, as? }. An adventure is looked over as a whole, a setting part by part. */
export async function lookThrough(S, book) {
  try {
    await load();
    useIt(S);
    let as = book.as || null;
    if (!as) {
      listing ||= await listShelf();
      const b = booksOn(listing).find((x) => x.slug === book.doc || x.document === book.doc);
      as = (b && howToLook(b)) || 'bench';
    }
    if (as === 'review') await review.openReview({ book: book.doc, name: book.name, campaign: S.now(), redraw: S.redraw });
    else {
      if (!await campaignFor(S, book)) return;
      await bench.ingestFromShelf(book.doc, book.name);
    }
    life.see('bring-in');
    S.redraw();
    window.scrollTo(0, 0);
  } catch (err) { toast(err.message || String(err), 'bad'); }
}
const booksOn = (list) => Object.entries(list?.categories || {}).flatMap(([category, rows]) => rows.map((b) => ({ category, ...b })));

/* ------------------------------------------------------------------ */
/* a book that is dropped                                              */
/* ------------------------------------------------------------------ */

let sending = [];          // { file, name, now, begun }: on their way from this page
let lines = 0;             // how many are sent at the same moment
let answer = null;         // { words, workshop, bad }: the last one that is not looked through here
let listing = null;        // GET /api/shelf
let asked = false;

/** The shelf is read anew with each visit: another screen may have put a book on it. */
export const forgetShelf = () => { listing = null; for (const [doc, got] of known) if (got?.trouble) known.delete(doc); };

function shelf(S) {
  if (!listing && !asked) {
    asked = true;
    listShelf().then((r) => { asked = false; listing = r; S.redraw(); });
  }
  return listing;
}

export async function dropBooks(S, files) {
  const books = files.filter((f) => /\.pdf$/i.test(f.name));
  if (!books.length) { toast('Only a PDF or a map maker\'s file can be dropped here. The Workshop takes other files.', 'warn'); return; }
  answer = null;
  // The evening goes on. The book waits on Main until somebody looks.
  if (session.isOpen() && session.started()) toast(`${books[0].name} is being read while you play. It waits under Bring in.`, 'ok');
  else S.toBoard('bring-in');
  sending = [...sending, ...books.map((file) => ({ file, name: file.name, now: { stage: 'waits', words: 'Waiting for its turn.' } }))];
  S.redraw();
  await Promise.all([sendOn(S), sendOn(S)]);
}

/** Two at a time, as many as the server reads. A browser that sends more has no line left to ask how far it is. */
async function sendOn(S) {
  if (lines >= 2) return;
  lines += 1;
  try {
    for (let mine = sending.find((x) => !x.begun); mine; mine = sending.find((x) => !x.begun)) {
      mine.begun = true;
      // eslint-disable-next-line no-await-in-loop
      await sendBook(S, mine);
    }
  } finally { lines -= 1; }
}
const toSend = () => sending.filter((x) => ['waits', 'sending'].includes(x.now.stage)).length;

async function sendBook(S, mine) {
  const { file } = mine;
  mine.now = { stage: 'sending', words: 'Sending it.' };
  S.redraw();
  const res = await uploadPdf(file, null, (now) => {
    const other = now.stage !== mine.now.stage;
    mine.now = now;
    const at = document.querySelector('[data-sending]');
    if (at && sending[0] === mine) at.textContent = now.words;
    // From here on the server says how far it is.
    if (other) { if (now.stage === 'reading') life.lookAgain(); S.redraw(); }
  }).catch((err) => ({ status: 0, error: err.message }));
  sending = sending.filter((x) => x !== mine);
  listing = null;
  known.delete(res.document || res.slug);      // it may be read in another way now
  const bad = res.status !== 200 || Boolean(res.error);
  const as = !bad && howToLook(res);
  const scan = res.status === 200 && res.hash && !res.wordsOf && (res.why === 'scan' || res.scanned) ? { hash: res.hash, scanned: res.scanned, whole: res.why === 'scan' } : null;
  if (!as) answer = { words: res.why === 'scan' && scan ? `${file.name} is on your shelf, and nothing could be read from it yet. See what to do next.` : `${file.name}: ${verdictLine(res)}`, bad, workshop: !bad && res.why !== 'scan', scan, name: file.name };
  toast(as ? `${cleanTitle(res.name || file.name)} is read. Look it through.` : answer.words, bad ? 'bad' : 'ok');
  await life.lookAgain();
  S.redraw();
}

/** Dropped anywhere on the DM's screen. `S()` is the screen as it stands, or null when another place is open. */
export function listenForBooks(S) {
  let over = null;
  // A field for files takes its own.
  const ours = (e) => S() && [...(e.dataTransfer?.types || [])].includes('Files') && !e.target.closest?.('input[type=file], [role=dialog], .sheet-backdrop');
  const hide = () => { over?.remove(); over = null; };
  document.addEventListener('dragover', (e) => {
    if (!ours(e)) { hide(); return; }
    e.preventDefault();
    if (!over) { over = el('div', { class: 'book-over', 'aria-hidden': 'true' }, el('p', {}, 'Let go, and the app looks at it')); document.body.append(over); }
  });
  document.addEventListener('dragleave', (e) => { if (!e.relatedTarget) hide(); });
  document.addEventListener('dragend', hide);
  document.addEventListener('drop', (e) => {
    hide();
    if (!ours(e) || e.defaultPrevented) return;
    e.preventDefault();
    const files = [...e.dataTransfer.files];
    // A map maker's file or a picture. A book is read with the code that is here already.
    if (files.some((f) => !/\.pdf$/i.test(f.name))) {
      import('./world-bring.js').then((m) => (m.oursAmong(files) ? m.takeFiles(S(), files, dropBooks) : dropBooks(S(), files)), () => dropBooks(S(), files));
    } else dropBooks(S(), files);
  });
}

function chooser(S, words, kind) {
  const file = el('input', { type: 'file', accept: '.pdf,application/pdf', multiple: true, hidden: true, 'aria-label': 'A book as a PDF', 'data-book-file': '',
    onChange: (e) => { const files = [...e.target.files]; e.target.value = ''; if (files.length) dropBooks(S, files); } });
  return el('span', {}, file, btn(words, () => file.click(), { kind, keep: 'scr:book' }));
}

/* ------------------------------------------------------------------ */
/* what was found                                                      */
/* ------------------------------------------------------------------ */

const known = new Map();       // book -> { tiles, say }, or null while it is counted

/** The counts of one book, for its tiles: [name, how many, a word under it]. A number nobody knows is not in it. */
export function tilesOf(r) {
  const story = r.rows.filter((x) => !x.front);
  const aloud = story.reduce((n, x) => n + x.blocks.filter((b) => b.kind === 'read').length, 0);
  const people = new Set([...r.monsters.filter((m) => m.person).map((m) => m.person), ...(r.people || []).filter((p) => p.sure).map((p) => p.name)].map((x) => x.toLowerCase())).size;
  const thin = r.monsters.filter((m) => m.missing.length).length;
  const chapters = story.filter((x) => !x.depth).length;
  return [
    // A book that was read long ago gave its parts one under the other, with no chapters, tables or maps to count.
    r.flat ? null : ['Chapters', chapters, r.levels || 'in the book'],
    ['Scenes', story.filter((x) => x.blocks.length).length, aloud ? `${many(aloud, 'box', 'boxes')} to read aloud` : 'parts with words of their own'],
    ['People', people, 'found by name'],
    ['Monsters', r.monsters.length, thin ? `${thin} with something missing` : 'with their stat blocks'],
    ['Items', r.items.length, 'magic items'],
    r.flat ? null : ['Maps', r.maps.length, r.maps.length ? 'pages of the book' : 'none in it'],
    r.flat ? null : ['Tables', r.tables, 'among the text'],
  ].filter(Boolean);
}

const KINDS = { monster: ['Monsters', 'with their stat blocks'], magic_item: ['Items', 'magic items'], spell: ['Spells', 'in the Workshop'], subclasses: ['Subclasses', 'in the Workshop'] };

async function count(S, book) {
  await load();
  const find = () => booksOn(listing).find((x) => x.slug === book.doc || x.document === book.doc);
  // The list may be from before the book was read.
  if (!find()) listing = await listShelf();
  const row = find();
  if (!row) throw new Error(listing.status === 200 ? 'This book is not on the shelf any more.' : listing.error || 'The shelf could not be read.');
  const hash = book.hash || row.hash;
  // What the reader said of it itself, with the pages it could not read.
  const said = hash ? await bookNow(hash) : {};
  const as = book.as || howToLook(row) || 'bench';
  let tiles;
  if (as === 'review') {
    const read = await getAdventure(book.doc, cleanTitle(book.name));
    if (read.status !== 200) throw new Error(read.error || 'The book could not be read.');
    tiles = tilesOf(await review.countBook(read, book));
  } else {
    const got = await getSections(book.doc);
    if (got.status !== 200) throw new Error(got.error || 'The book could not be read.');
    const written = said.written || row.written || {};
    tiles = [['Parts', (got.sections || []).filter((s) => s.title && s.body).length, 'regions, factions, people or lore'],
      ...Object.entries(KINDS).filter(([k]) => written[k]).map(([k, [name, under]]) => [name, written[k], under])];
  }
  if (Number.isInteger(said.scanned) && said.status === 200) tiles.push(['Could not read', said.scanned, said.scanned ? 'pages that are only pictures' : 'pages']);
  return { tiles, scan: hash && said.scanned && !said.wordsOf ? { hash, scanned: said.scanned, whole: false } : null, say: said.say || row.say || '', pages: said.pages || row.pages || null };
}

function foundOf(S, book) {
  if (!known.has(book.doc)) {
    known.set(book.doc, null);
    count(S, book).then((got) => known.set(book.doc, got), (err) => known.set(book.doc, { tiles: [], say: '', trouble: err.message || String(err) })).then(() => S.redraw());
  }
  return known.get(book.doc);
}

/* ------------------------------------------------------------------ */
/* the board                                                           */
/* ------------------------------------------------------------------ */

/** The book that waits to be looked through, the same one that the row at the top names. */
const bookWaiting = (S) => bookNext(S.campaign, S.pages, booksRead()[0]);

/** Books that only this window still has: closed, it takes them with it. */
const stillToSend = (n) => (n ? fine(`${many(n, 'more book is', 'more books are')} still to be sent. Do not close or reload this window until then.`) : null);

function reading(now) {
  const share = now.pages && now.page ? Math.min(100, Math.round((now.page / now.pages) * 100)) : 0;
  return box('Reading the book', el('h3', {}, cleanTitle(now.name) || 'A book'),
    el('div', { class: 'read-bar', role: 'progressbar', 'aria-label': 'Pages read', 'aria-valuemin': '0', 'aria-valuemax': String(now.pages || 100), 'aria-valuenow': String(now.page || 0), 'aria-valuetext': readingWords(now) }, el('span', { style: `width:${share}%` })),
    el('p', { class: 'read-words' }, readingWords(now)),
    stillToSend(toSend()) || fine('You can leave this page: the reading goes on. What was found is counted here when it is done.'),
    now.hash ? el('div', { class: 'btnrow' }, btn('Stop', async () => { const out = await stopReading(now.hash); if (!out.stopped) toast(out.error || 'It is read already', 'warn'); life.lookAgain(); }, { name: `Stop reading ${now.name || 'the book'}`, keep: 'scr:book:stop' })) : null);
}

function onItsWay(mine) {
  return box(mine.now.stage === 'sending' ? 'Sending the book' : 'Reading the book', el('h3', {}, cleanTitle(mine.name)), el('p', { class: 'read-words', 'data-sending': '' }, mine.now.words),
    stillToSend(toSend() - (mine.now.stage === 'sending')) || (mine.now.stage === 'sending' ? fine('Do not close or reload this window until the file is sent.') : null),
    mine.now.stop ? el('div', { class: 'btnrow' }, btn('Stop', () => mine.now.stop(), { name: `Stop sending ${mine.name}` })) : null);
}

function isRead(S, book) {
  const got = foundOf(S, book);
  const name = cleanTitle(book.name);
  return [box('The book is read', el('h3', {}, name), got?.pages ? fine(`${many(got.pages, 'page')}.`) : null,
    got?.trouble ? el('div', {}, el('p', { role: 'alert' }, got.trouble), btn('Count it again', () => { known.delete(book.doc); listing = null; S.redraw(); }, { keep: 'scr:book:count' })) : got?.say ? el('p', { class: 'read-say' }, got.say) : null,
    el('div', { class: 'btnrow' }, btn('Look through', () => lookThrough(S, book), { kind: '', name: `Look through ${name}`, keep: 'scr:look' }),
      btn('Not now', async () => {
        forgetBook(book.doc);
        // The book stays on the shelf, and the campaign goes on without it.
        if (book.own) await S.save((c) => { c.sourceSlug = null; });
        S.redraw();
      }, { name: `Go on without ${name}`, keep: 'scr:book:later' })),
    fine('Nothing is saved before you say so. The book stays on the shelf.')),
  got?.scan ? pictureSteps(S, got.scan, book.name) : null,
  got ? (got.tiles.length ? el('div', { class: 'scr-tiles found', role: 'group', 'aria-label': 'What was found' }, got.tiles.map((t) => statTile(...t))) : null)
    : el('p', { class: 'muted', role: 'status' }, 'Counting what was found...')];
}

/** What came in already, each adventure with its numbers, and the way to look at it again. */
function broughtBox(S) {
  const roots = adventuresIn(S.pages);
  const filed = [...new Set((S.campaign?.filed || []).map((f) => f?.book).filter((b) => typeof b === 'string'))];
  if (!roots.length && !filed.length) return null;
  return box('In this campaign', roots.map((root) => {
    const { scenes } = scenesIn(S.pages, root.id);
    const open = scenes.reduce((n, p) => n + openGaps(p).length, 0);
    return el('div', { class: 'desk-row' }, el('strong', { class: 'grow' }, root.name || 'No name'),
      el('span', { class: 'muted fine' }, `${many(new Set(scenes.map((p) => chapterOf(scenes, p.id))).size, 'chapter')}, ${many(scenes.length, 'scene')}, ${open ? `${open} open` : 'nothing open'}`),
      scenes.length > 1 && S.can('dm_book_holes') ? btn('Read it for holes', () => S.long('holes', { scenes, name: root.name }), { name: `Let the helper read ${root.name} for holes`, keep: `scr:holes:${root.id}` }) : null,
      root.book ? btn('Look at it again', () => lookThrough(S, { doc: root.book, name: root.name || root.book, as: 'review' }), { name: `Look at it again: ${root.name}` }) : null);
  }), filed.map((name) => el('div', { class: 'desk-row' }, el('strong', { class: 'grow' }, cleanTitle(name)),
    el('span', { class: 'muted fine' }, `${many(S.campaign.filed.filter((f) => f?.book === name).length, 'part')} filed`))));
}

function shelfBox(S, waiting) {
  const list = shelf(S);
  if (!S.campaign) {
    return box('Begin a campaign', campaignStartBlock({ hero: true, books: booksToBegin(list).filter((b) => b.extractedOk && (b.document || b.slug) !== waiting?.doc), shelfPending: list === null, all: S.all,
      emptyHint: 'No book on the shelf yet. Drop one anywhere on this page.',
      onAdventure: (b) => lookThrough(S, { doc: b.document || b.slug, name: b.name, as: 'review' }),
      onFound: async (c, { book }) => { await S.reread(); if (book) await lookThrough(S, { doc: book.document || book.slug, name: book.name, as: howToLook(book) }); } }),
    fine('With a name alone you write your own, and nothing has to be brought in.'));
  }
  const have = new Set(adventuresIn(S.pages).map((p) => p.book));
  const books = list ? booksToBegin(list).filter((b) => b.extractedOk && (b.document || b.slug) !== waiting?.doc && !have.has(b.document || b.slug)) : [];
  const row = (b) => el('div', { class: 'desk-row' }, el('span', { class: 'grow' }, cleanTitle(b.name)), b.pages ? el('span', { class: 'muted fine' }, many(b.pages, 'page')) : null,
    btn('Look through', () => lookThrough(S, { doc: b.document || b.slug, name: b.name, as: howToLook(b), hash: b.hash }), { name: `Look through ${cleanTitle(b.name)}` }));
  return box('On your shelf', !list ? fine('Looking at the shelf...') : list.status && list.status !== 200 ? fine(list.error || 'The shelf could not be read.')
    : books.length ? books.slice(0, 5).map(row) : fine('No other adventure or setting is on it.'),
  books.length > 5 ? fold('shelf', `${books.length - 5} more`, books.slice(5).map(row)) : null);
}

const NEXT = [['Look through what was found.', ' Tick what comes in. Nothing is saved before you say so.'], ['See what the book leaves open.', ' The app lists it, chapter by chapter.'],
  ['Fill it, let the app fill it, or leave it out.', ' Only the chapter you play next has to be ready.']];

/** Its pages are pictures: what to do. Once they are read, the copy waits here to be looked through, like any other book. */
function pictureSteps(S, scan, name) {
  return scanSteps({ ...scan, found: (copy) => {
    listing = null;
    const as = howToLook(copy);
    if (as) {
      const id = `words-${copy.hash}`;
      bookSent(id, copy.name || name);
      bookCame(id, { status: 200, ...copy, error: null });
      answer = null;
    } else answer = { words: `${copy.name}: ${verdictLine({ ...copy, status: 200, alreadyKnown: false })}`, bad: false, workshop: true };
    S.redraw();
  } });
}

export function bringInBoard(S) {
  // The Deck may have one open: it is the same one.
  if (!bench) load().then(S.redraw, (err) => toast(err.message || String(err), 'bad'));
  else {
    useIt(S);
    if (review.reviewing() && !bench.benchFirst()) return el('div', { class: 'board' }, review.reviewPanel({ campaign: S.campaign, after: S.reread, redraw: S.redraw, home: 'Back to Main' }));
    if (bench.bench()) return el('div', { class: 'board' }, bench.benchPanel());
  }
  const now = life.readingNow();
  const mine = sending[0];
  const waiting = bookWaiting(S);
  const busy = now ? reading(now) : mine ? onItsWay(mine) : null;
  return el('div', { class: 'board board-in' },
    busy, ...(waiting ? isRead(S, waiting).filter(Boolean) : []),
    answer ? el('div', { class: `strip${answer.bad ? ' is-trouble' : ''}`, role: 'status' }, el('span', { class: 'grow' }, answer.words),
      answer.workshop ? btn('Open the Workshop', () => S.ctx.goToLens('setup')) : null, btn('Put away', () => { answer = null; S.redraw(); })) : null,
    answer?.scan ? pictureSteps(S, answer.scan, answer.name) : null,
    el('div', { class: 'board-pair' }, el('div', {},
      box(busy || waiting ? 'Another book' : 'Bring in a book', busy || waiting ? null : el('p', {}, 'Drop a PDF anywhere on this page. It is read on this computer and goes nowhere else.'),
        el('div', { class: 'btnrow' }, chooser(S, busy || waiting ? 'Choose another' : 'Choose a book', busy || waiting ? 'ghost small' : '')),
        busy || waiting ? fine('Or drop it anywhere on this page.') : null),
      broughtBox(S),
      box('What happens next', el('ol', { class: 'board-next' }, NEXT.map(([a, b]) => el('li', {}, el('strong', {}, a), b))))),
    el('div', {}, shelfBox(S, waiting))));
}

/** While the DM plays or gets ready: a book that is read waits, and says so in one line. */
export function waitingLine(S) {
  const book = booksRead()[0];
  if (!book) return null;
  return el('div', { class: 'strip board-waits' }, el('span', { class: 'grow' }, `${cleanTitle(book.name)} is read, and nobody looked it through yet.`),
    btn('Look through', () => S.toBoard('bring-in'), { name: `Look through ${cleanTitle(book.name)}`, keep: 'scr:book:waits' }), btn('Not now', () => { forgetBook(book.doc); S.redraw(); }));
}
