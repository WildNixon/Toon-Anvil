/**
 * Homebrew mode - import, inspect, map, and manage custom content.
 *
 * The import flow is deliberately two-step and visible: extract, then show
 * exactly what was found and what the mapper *thinks* each feature does, with
 * its confidence and the sentence it matched. You accept or reject. Nothing is
 * silently assumed to be correct.
 *
 * A guess that is wrong is changed, and a rule nobody guessed is added, in the
 * form of rule-form.js. What a person decided is kept apart from the guesses in
 * rules.js, also through a new import of the same page.
 */

import { cap, classNamed, getState, listsHere, setState, sources as rules, el, inTurn, inWords, keeping, md, saveFile, saveJson, toast } from '../core/store.js';
import { CUSTOM_KINDS, changeRecord, compendiumWithCustom, db, notSaved, serverBase } from '../core/db.js';
import { BACKUP_KINDS, countOf, nounOf } from '../core/transfer.js';
import { authHeaders } from '../core/session.js';
import { bookWords, bring, doorPanel, fromBook, kindWords, useDoor } from './door.js';
import { blankBrew, contentRow, headFields, leftRows, missing, placeOf, underFeatures, wordsForm } from './correct.js';
import { afterPress } from '../ui/press.js';
import { CLASS_NAMES, idFor, understand } from './reader.js';
import { guessedFirst, leftoverRow, leftoverWords, misfiledIn, misfiledWords } from './leftovers.js';
import {
  blankOrigin, bundledSubclasses, finishedOrigin, isOrigin, openOrigin, originLacks, originLine, originReview, originTouched, otherKindThere, PICKED_AT, readOrigin, removeWords,
  takenWords, toolsHere,
} from './origin.js';
import { acceptSuggestions, isOn, mappingStats, unpaidWords } from './mapping.js';
import { enlivened, madeOf, noteOf } from '../core/featurecards.js';
import { EFFECT_TYPES, describeEffect, effectProblems } from './effects.js';
import { ITEM_RULE_KINDS, setItemRules } from '../core/items.js';
import {
  anyChange, balancedNumbers, fingerprint, finished, fromOwnNumbers, goneBack, hasMore, isChanged, isOldBalance, isTouched, keysOf, mergedInto, reopen, same, settle, stage,
  withBalance, withClashes, withOwnNumbers,
} from './rules.js';
import { begin, idleWords, kindPicker, ruleForm, ruleLine, whatItHas } from './rule-form.js';
import { askSheet, loadSheet } from '../ui/kit.js';
import { pictureBox, pictureButton } from './picture-ui.js';
import { parse as parseAdapter } from './adapters.js';
import { downloadHtml } from './emit-html.js';
import { noAnswer, nowReading, readAgain, readingWords, removeBook, SAY_ELSE, stopReading } from '../core/shelf.js';
import { scanSteps } from '../ui/scan-steps.js';
import { sheetJson, downloadSheet } from './sheet.js';
import { addAll, countOf as thingsIn, NAMES, ORDER, saysOf } from './addall.js';
import { plainClasses, spellForLibrary } from './spell-in.js';
import { bookPage, useBookPage } from './book-page.js';
import { balanceButton, balancePanel, bookRead, changedSince, keepable, listedBrews, classSaved, howGoodFold, libraryRead, measureOne, offerCard, oldNotice, pagesRead, useBalance } from './balance-ui.js';
import { cautionsOf, classTitle, doubtsOf, isClassGuess, isConfirmed, isThatClass, keyOf, leftWords, notJudgedWords, offWords, ownClassOf, thinWords, tunedOf, useSpells, whyNoClass, whyNot, withOwn } from './balance.js';
import { askFeature, askRest, atWork, beginAsk, changing, chipOf, doubts, forgetAsked, hasKept, keptIsSaved, layAsked, proposals, toFirst, useAsk } from './ask-ui.js';
import { talkLines, talkScore } from './talk-score.js';
import { columnsOn } from './class.js';
import { listNames, namesList, slug, spellBudget } from '../core/rules2024.js';
import { byOf, inPoints, nameOf, namedBy, STANDARD } from '../sim/measured.js';
import { recompute, go } from '../app.js';
import { mainAbilities } from '../sim/closest.js';

export const title = 'Homebrew';

let container = null;
let staged = null;   // brew awaiting confirmation
let origins = [];    // species, backgrounds and feats on the bench, beside it
let leaving = null;  // the one of the library whose Remove was pressed
const saving = inTurn();   // one save at a time, and a second tap is the same press

export async function render(root) {
  container = root;
  loadSheet(new URL('./homebrew.css', import.meta.url).href).catch(() => {});   // plain without it
  draw();
  probeSamples();
  readOwn(later);
  beginAsk();
}

// Typing survives a redraw: the search below draws the screen at every letter.
function draw() { keeping(container, paint); }
const later = () => afterPress(draw);

function paint() {
  layAsked();
  container.innerHTML = '';
  const asking = atWork();
  if (asking) container.append(asking);
  container.append(importPanel());
  if (showDrop) container.append(dropPanel());
  const measured = balancePanel();
  if (measured) container.append(measured);
  if (staged) container.append(reviewPanel(staged));
  for (const o of origins) container.append(originPanel(o));
  container.append(libraryPanel());
  if (own.length) container.append(ownPanel());
  const card = offerCard(kindWords);
  if (card) container.append(card);
}

/* ------------------------------------------------------------------ */

function importPanel() {
  return doorPanel([
    el('button', {
      type: 'button', class: 'act ghost',
      onClick: () => {
        showDrop = !showDrop;
        // Re-read every time it is opened: the listing is what splits a PDF
        // that was just put in the inbox.
        if (showDrop) dropListing = null;
        draw();
      },
    }, showDrop ? 'Hide library' : 'Open library'),
    // Only offered when the server actually finds files beside the project.
    sampleListing?.files?.length ? el('button', { type: 'button', class: 'act ghost', onClick: importFromFolder }, `Import from ${sampleListing.dir}`) : null,
  ]);
}

/** What the door needs of the bench. */
useDoor({
  draw: () => { if (container?.isConnected) draw(); },
  stageAll,
  stateOf: (brew) => (onBench().some((b) => b._from === brew) ? 'open' : getState().homebrew.some((h) => !otherKindThere(h) && (h.id === brew.id || h.pageId === brew.id)) ? 'saved' : null),
  readAs,
  openOrigin: (x) => stageOrigin(x, () => readOrigin(x)),
  originState: (x) => (origins.some((o) => o._from === x) ? 'open' : getState().homebrew.some((h) => h.kind === x.kind && h.id === idFor(x.name || '')) ? 'saved' : null),
  blank(kind) {
    if (kind !== 'subclass') { stageOrigin(`blank ${kind}`, () => blankOrigin(kind), '.hb-name'); return; }
    const open = onBench().find((b) => b._blank);
    if (!open) stageAll([blankBrew()]);
    container.querySelector('.hb-review .hb-name')?.focus();
  },
  saved: async () => { dropListing = null; await readOwn(); },
  // The answer to an upload counts its classes and does not name them.
  addAllButton: (d) => addAllButton(d),
  addedRows: (d) => addedRows(d),
  bookRead: async (book) => bookRead(book.found?.class && missingOf(book).length ? { ...book, classes: await classesOf(book.document) } : book),
  pagesRead,
  openBook,
  openDeck(slug) {
    // The Deck marks this book's row, and opens nothing unasked.
    try { sessionStorage.setItem('toonanvil.deckOpenBook', slug); } catch { /* private mode */ }
    go('dm-deck');
  },
});

/** How much of a saved one the sheet carries out: by a rule or a button, and by a reminder. The rest is there to read. */
const countedOn = new WeakMap();
function onTheSheet(b) {
  if (!countedOn.has(b)) {
    const list = enlivened(b).features || [];
    const live = list.filter((f) => (f.effects || []).some((e) => e.type !== 'narrative_only')).length;
    countedOn.set(b, { features: list.length, live, reminds: list.filter((f) => noteOf(f).remind?.when).length });
  }
  return countedOn.get(b);
}

/** The library, with this book open in it. */
function openBook(doc) {
  showDrop = true;
  dropListing = null;
  openDocs.add(doc);
  draw();
  container.querySelector('.hb-library')?.scrollIntoView({ block: 'start' });
}

const onBench = () => (staged ? staged.batch || [staged] : []);

/** The subclass a page was saved as before, also when its name was put right since. */
const savedOf = (brew) => subclassOf(brew.id) || (brew._saved ? null
  : (getState().homebrew || []).find((h) => h.pageId === brew.id && h.sourceFile === brew.sourceFile && !h._error && !otherKindThere(h)) || null);

/** Onto the bench, beside what lies there. `_from` is the reading it came from. */
function stageAll(brews) {
  let list = [...onBench()];
  let first = null;
  for (const brew of brews) {
    const open = list.find((b) => b._from === brew);
    if (open) { first ||= open; continue; }
    // The words of the reading stay as they were, so that it can be opened again.
    // A page's own word stays as it is. One that a book brings may have capitals in the wrong places.
    const next = { ...stage(structuredClone(brew), savedOf(brew)), _from: brew, ...(/\p{Lu}/u.test(brew._otherClass || '') ? { _otherClass: classTitle(brew._otherClass) } : {}) };
    if (brew._blank) Object.assign(next, { _uid: 'by-hand', features: next.features.map(({ _key, _was, ...f }, i) => ({ ...f, ...brew.features[i] })) });
    for (const f of next.features) if (f._guess) f._edit = false;
    const same = list.find((b) => !b._blank && !brew._blank && b._uid === next._uid);
    if (same && isTouched(same) && !window.confirm(`"${same.name}" is open with changes that are not saved. Put the new reading in its place?`)) { first ||= same; continue; }
    list = same ? list.map((b) => (b === same ? next : b)) : [...list, next];
    first ||= next;
  }
  staged = list.length === 1 ? list[0] : list.length ? { batch: list } : null;
  draw();
  if (!first) return;
  const panel = [...container.querySelectorAll('.hb-review')].find((n) => n.dataset.brew === first._uid);
  panel?.scrollIntoView({ block: 'start' });
  panel?.querySelector(first.class ? 'h3' : '.hb-class')?.focus({ preventScroll: true });
}

/** The same page read as another kind of thing. */
function readAs(part, kind, done) {
  const results = understand(part.blocks, { ...part.meta, as: kind });
  if (!results.length) { toast(`Nothing in it reads as a ${kind === 'magic-item' ? 'magic item' : kind}.`, 'warn'); draw(); return; }
  done(results);
}

/* ------------------------------------------------------------------ */
/* drop folder                                                         */
/* ------------------------------------------------------------------ */

let showDrop = false;
let dropListing = null;
let dropFilter = '';
let openDocs = new Set();
// Per-document selection of extracted subclass groups, so a reader can
// combine what the splitter guessed apart. By their ids: in the list of a new
// reading another one may stand at the same place.
const selectedSubs = new Map();
let examples = null;

/** The server's mark of the books this page has heard of. A reload keeps it, and another tab has its own. */
const HEARD = 'toonanvil.booksHeard';
let heard = null;

async function loadDrop() {
  try { heard ??= sessionStorage.getItem(HEARD); } catch { /* no storage: this page remembers it */ }
  try {
    const res = await fetch(`${serverBase()}/api/library${heard ? `?news=${encodeURIComponent(heard)}` : ''}`, { headers: authHeaders() });
    dropListing = res.status === 401 || res.status === 403
      ? { refused: true } : await res.json();
    if (dropListing.news) {
      heard = dropListing.news;
      try { sessionStorage.setItem(HEARD, heard); } catch { /* as above */ }
    }
  } catch {
    dropListing = { error: await noAnswer('The library could not be read. Try it again.'), inbox: [], documents: [] };
  }
  try {
    examples = (await (await fetch(`${serverBase()}/api/examples`)).json()).files || [];
  } catch { examples = []; }
  untickLost();
  draw();
  if (dropListing.documents && !dropListing.error) {
    libraryRead(dropListing.documents.map((d) => ({ ...d, found: d.contents })), dropListing.justSplit);
  }
  watchReading();
}

/** A tick stays on its subclass. One that the new list does not have is taken off, and said. */
const idOfSub = (s) => s.id || s.name;
function untickLost() {
  for (const doc of dropListing.documents || []) {
    const ticks = selectedSubs.get(doc.document);
    if (!ticks) continue;
    const here = new Set((doc.subclasses || []).map(idOfSub));
    const lost = [...ticks].filter(([id]) => !here.has(id));
    for (const [id] of lost) ticks.delete(id);
    if (lost.length) toast(`The book was read again. ${inWords(lost.map(([, name]) => name))} ${lost.length === 1 ? 'is' : 'are'} not in its new list, and ${lost.length === 1 ? 'is' : 'are'} no longer ticked.`, 'warn');
  }
}

/** A thick book of the inbox is read beside the page: the list follows it. */
let watching = 0;
function watchReading() {
  clearTimeout(watching);
  if (!dropListing?.reading?.length) return;
  watching = setTimeout(async () => {
    if (!showDrop || !dropListing || !container?.isConnected) return;
    const { reading } = await nowReading();
    if (!showDrop || !dropListing || !container?.isConnected) return;
    if (!reading) { watchReading(); return; }          // the line dropped: ask again
    // Another file, or none: the whole list is new.
    if (reading.map((r) => r.hash).join() !== dropListing.reading.map((r) => r.hash).join()) { await loadDrop(); return; }
    dropListing.reading = reading;
    for (const now of reading) {
      const at = container.querySelector(`[data-reading="${now.hash}"]`);
      if (at) at.textContent = readingWords(now);
    }
    watchReading();
  }, 2000);
}

const ROW = 'display:flex;gap:9px;align-items:center;padding:6px 0;'
          + 'border-bottom:1px solid var(--etch)';

/** The books this page has asked to be read again, by hash. A redraw does not forget them. */
const rereading = new Set();

/** `as`: what a person tells the reader, or nothing. */
function againButton(words, hash, as) {
  const busy = rereading.has(hash);
  return el('button', { type: 'button', class: as ? 'act small' : 'act ghost small', disabled: busy, onClick: async () => {
    if (rereading.has(hash)) return;
    rereading.add(hash);
    draw();
    try {
      const got = await readAgain(hash, as);
      if (got.error) toast(got.say || got.error, 'warn');
    } finally { rereading.delete(hash); }
    await loadDrop();
  } }, busy ? 'Reading it...' : words);
}

/**
 * The entry a row of the list stands for. The server reads a book of an older
 * reader anew when something of it is opened, and then another may stand there.
 */
function theOne(rows, at, name) {
  const row = rows[at];
  if (row && (row.title || row.name || '(untitled)') === name) return row;
  loadDrop();
  throw new Error('The book was read again, and its list is new. Choose it there.');
}

function fileRow(f, label = null) {
  const row = el('div', { style: ROW });
  row.append(el('span', { class: 'chip' }, f.kind || 'file'));
  row.append(el('span', { style: 'flex:1;font-size:13px;overflow:hidden' },
    label || f.name));
  const now = f.hash && (dropListing?.reading || []).find((r) => r.hash === f.hash);
  if (now) {
    row.append(el('span', { class: 'muted', style: 'font-size:12px', 'data-reading': f.hash }, readingWords(now)));
    row.append(el('button', { type: 'button', class: 'act ghost small',
      onClick: async () => { await stopReading(f.hash); await loadDrop(); } }, 'Stop'));
    return row;
  }
  if (f.why && f.say) {
    row.append(el('span', { class: 'muted', style: 'flex:2;font-size:12px' }, f.say), againButton('Read again', f.hash));
    return row;
  }
  row.append(el('button', {
    class: 'act small', onClick: () => ingestDropFile(f),
  }, 'Analyse'));
  return row;
}

/**
 * The Library browser.
 *
 * Grouped by WHERE something came from, because the flat list this replaces
 * showed 226 rows with names like
 * "Armokil-s-Archive-...--15th-level-tiny-conclave-feature.json" and buried
 * both the inbox and the answer to "where did my PDF go".
 */
function dropPanel() {
  const panel = el('div', { class: 'panel rivets hb-library' });
  panel.append(el('span', { class: 'lvl' }, 'Library'));

  if (!dropListing) {
    panel.append(el('p', { class: 'muted' }, 'Loading...'));
    loadDrop();
    return panel;
  }
  if (dropListing.refused) {
    panel.append(el('div', { class: 'empty' },
      'The books on this computer are the DM\'s while a table is open.'));
    return panel;
  }
  if (dropListing.error) {
    panel.append(el('div', { class: 'empty' },
      dropListing.error));
    return panel;
  }

  const inbox = dropListing.inbox || [];
  const docs = dropListing.documents || [];
  const corpus = dropListing.corpus || [];

  // --- what just happened, if anything ---------------------------------
  if (dropListing.justSplit?.length) {
    panel.append(el('div', { class: 'note ok' },
      `Split ${dropListing.justSplit.join(', ')} into library/extracted. `
      + 'It will not be split again.'));
  }

  // --- 1. inbox --------------------------------------------------------
  panel.append(el('h3', {}, 'Your inbox'));
  panel.append(el('p', { class: 'muted', style: 'font-size:13px' },
    `Drop files in ${dropListing.inboxDir} and reload. `
    + `Accepts ${(dropListing.accepts || []).join(' ')}. `
    + 'PDFs are split automatically; nothing is ever written back here.'));

  if (!inbox.length) {
    const empty = el('div', { class: 'empty' });
    empty.append(el('p', {}, 'Your inbox is empty.'));
    // A first-time user with nothing to drop still gets to see it work.
    for (const ex of examples || []) {
      empty.append(el('button', {
        class: 'act ghost small', onClick: () => ingestDropFile({ ...ex, kind: 'html' }),
      }, `Try the example: ${ex.name.replace(/\.[^.]+$/, '')}`));
    }
    panel.append(empty);
  } else {
    for (const f of inbox) panel.append(fileRow(f));
  }

  // --- the ones that gave nothing, with what to do about each ------------
  const stuck = docs.filter((d) => d.why === 'scan' && !d.wordsCopy && !d.wordsOf);
  const refused = dropListing.unread || [];
  if (stuck.length || refused.length) {
    panel.append(el('section', { class: 'scan-steps', 'aria-label': 'PDFs that need a next step' }, el('h3', {}, 'These need a next step'),
      el('ul', { class: 'scan-list' },
        stuck.map((d) => el('li', {}, el('strong', {}, d.source || d.document), ' Nothing could be read from it yet, because there is no text in it. ',
          el('button', { type: 'button', class: 'act small', 'aria-label': `See what to do with ${d.source || d.document}`, onClick: () => {
            // The list stands already, so nothing is asked anew.
            openDocs.add(d.document);
            draw();
            const card = container.querySelector(`[data-scan="${d.hash}"]`);
            card?.scrollIntoView({ block: 'center' });
            card?.querySelector('button')?.focus({ preventScroll: true });
          } }, 'See what to do')),
        ),
        refused.map((r) => el('li', {}, el('strong', {}, r.name), ` ${r.say} `,
          r.origin === 'upload' ? el('button', { type: 'button', class: 'act ghost small', 'aria-label': `Take ${r.name} off this list`, onClick: async () => { const out = await removeBook(r.hash); if (out.status !== 200) { toast(out.error || 'It could not be removed.', 'bad'); return; } dropListing = null; draw(); } }, 'Take it off this list') : null)))));
  }

  // --- 2. from your PDFs ------------------------------------------------
  if (docs.length) {
    panel.append(el('h3', { style: 'margin-top:20px' }, 'From your PDFs'));
    for (const doc of docs) {
      const open = openDocs.has(doc.document);
      const head = el('div', {
        style: `${ROW};cursor:pointer`,
        onClick: () => {
          if (open) openDocs.delete(doc.document); else openDocs.add(doc.document);
          draw();
        },
      });
      head.append(el('span', { class: 'chip' }, open ? '−' : '+'));
      head.append(el('span', { style: 'flex:1;font-size:13px' }, doc.document));
      head.append(el('span', { class: 'muted', style: 'font-size:11px' },
        doc.why === 'twin' ? 'Here already, under another name' : doc.why === 'game' ? 'For another game' : doc.why === 'scan' ? (doc.wordsCopy ? 'Pictures of pages, read as another book' : 'Pictures of pages. Open it for the next step') : (kindWords(doc.contents) || 'Nothing found in it') + (doc.stale || doc.gone ? ', read by an older reader' : '')));
      const wrong = misfiledIn(doc.document, doc.other);
      if (wrong) head.append(el('span', { class: 'chip', title: 'Parts that read like something else than they are filed as' }, `${wrong} to look at`));
      if (doc.subclasses?.length) head.append(balanceButton(doc.document, () => itemsOfBook(doc.document)));
      if (thingsIn(doc)) head.append(addAllButton(doc.document));
      panel.append(head, ...addedRows(doc.document));

      if (open) {
        if (thingsIn(doc)) panel.append(bookPage(doc, own, [...added.values()].some((x) => x.busy)));
        const box = el('div', {
          style: 'margin:4px 0 10px 16px;max-height:max(280px,60vh);overflow-y:auto',
        });
        const q = dropFilter.trim().toLowerCase();
        const subs = (doc.subclasses || [])
          .filter((s) => !q || String(s.name || s).toLowerCase().includes(q));
        const [answer, as] = SAY_ELSE[doc.why] || [];
        if (doc.stale) {
          box.append(el('p', { style: 'font-size:13px' }, 'Read by an older reader. Read it again.'));
          if (doc.hash) box.append(againButton('Read it again', doc.hash));
        }
        if (doc.gone) box.append(el('p', { style: 'font-size:13px' }, 'Read by an older reader. Its PDF is no longer here, so what it gave stays as it is. Drop the PDF again to have it read anew.'));
        if (doc.hash && !doc.wordsOf && (doc.why === 'scan' || doc.scanned)) {
          box.append(scanSteps({ hash: doc.hash, scanned: doc.scanned, whole: doc.why === 'scan', found: (copy) => openBook(copy.document) }));
        }
        if (answer) {
          box.append(el('p', { style: 'font-size:13px' }, doc.say));
          if (doc.hash) box.append(againButton(answer, doc.hash, as));
        } else if (!subs.length && doc.why !== 'scan') {
          box.append(el('p', { class: 'muted', style: 'font-size:12px' },
            'No subclasses listed for this document.'));
        }
        // Extracted subclasses live together in one subclasses.json per
        // document, so a row addresses its entry by index rather than by a
        // file of its own.
        //
        // Rows are SELECTABLE because PDF grouping is a guess whenever the
        // document does not name its subclasses. When a subclass has been
        // split across several rows - or a row has swept up features that
        // belong elsewhere - you need to be able to say so yourself rather
        // than accept whatever the splitter decided.
        const selected = selectedSubs.get(doc.document) || new Map();
        selectedSubs.set(doc.document, selected);

        subs.slice(0, 80).forEach((s) => {
          const idx = (doc.subclasses || []).indexOf(s);
          // On a phone the button goes under the name, and not over the edge.
          const row = el('div', { style: `${ROW};flex-wrap:wrap` });
          const tick = el('input', {
            type: 'checkbox', style: 'width:16px;height:16px;flex:none',
            onChange: (e) => {
              if (e.target.checked) selected.set(idOfSub(s), s.name); else selected.delete(idOfSub(s));
              draw();
            },
          });
          tick.checked = selected.has(idOfSub(s));
          row.append(tick);
          row.append(el('span', { class: 'chip' }, s.class ? classNamed(s.class) : '?'));
          row.append(el('span', { style: 'flex:1 1 9em;font-size:13px' }, s.name));
          // Say whether the document named this or we guessed, because the
          // two deserve very different amounts of trust.
          const named = s.nameSource && s.nameSource !== 'inferred';
          row.append(el('span', {
            class: 'chip',
            style: named ? 'background:rgba(47,107,98,.25)' : 'background:rgba(154,106,18,.25)',
            title: named ? 'The book prints this name' : 'Nothing named it - grouped by level order, so check it',
          }, named ? 'named' : 'guessed'));
          row.append(el('span', { class: 'muted', style: 'font-size:11px' },
            `${s.features} feat · p${(s.pages || []).join('-')}`));
          row.append(el('button', {
            class: 'act small', style: 'margin-left:auto',
            onClick: () => ingestDropFile({
              name: s.name, kind: 'subclass', index: idx,
              url: `/library/extracted/${doc.document}/subclasses.json`,
            }),
          }, 'Analyse'));
          box.append(row);
        });

        if (selected.size) {
          const chosen = doc.subclasses.flatMap((s, i) => (selected.has(idOfSub(s)) ? [i] : []));
          const bar = el('div', {
            class: 'panel',
            style: 'margin-top:10px;padding:12px;background:rgba(184,74,22,.12)',
          });
          bar.append(el('p', { style: 'font-size:13px;margin:0 0 8px' },
            `${chosen.length} selected: `
            + chosen.map((i) => doc.subclasses[i]?.name).join(' + ')));
          const nameInput = el('input', {
            type: 'text', placeholder: 'Name for the combined subclass', 'data-keep': 'merge-name',
            value: doc.subclasses[chosen[0]]?.name || '',
            style: 'margin-bottom:8px',
          });
          bar.append(nameInput);
          const btns = el('div', { class: 'btnrow' });
          btns.append(el('button', {
            class: 'act',
            onClick: () => ingestDropFile({
              name: nameInput.value.trim() || doc.subclasses[chosen[0]]?.name,
              kind: 'subclass-merge', indices: chosen, names: chosen.map((i) => doc.subclasses[i]?.name),
              url: `/library/extracted/${doc.document}/subclasses.json`,
            }),
          }, chosen.length === 1 ? 'Analyse as named' : `Combine ${chosen.length} into one`));
          btns.append(el('button', {
            class: 'act ghost',
            onClick: () => { selected.clear(); draw(); },
          }, 'Clear'));
          bar.append(btns);
          box.append(bar);
        }
        if (subs.length > 80) {
          box.append(el('p', { class: 'muted', style: 'font-size:12px' },
            `Showing 80 of ${subs.length} - use the filter to narrow.`));
        }

        // Everything that is NOT a subclass. The splitter has always written
        // these out; nothing ever surfaced them, so a DM dropping a bestiary
        // got their subclasses and silently lost their monsters.
        const KIND_LABEL = {
          monster: 'Monsters', magic_item: 'Magic items', spell: 'Spells',
          feat: 'Feats', species: 'Species', class: 'Whole classes', class_options: 'Class options',
          background: 'Backgrounds', equipment: 'Lists of gear', rule: 'Rules of its own', unclassified: 'Other parts',
        };
        const TO_READ = new Set(['feat', 'species', 'background', 'equipment', 'rule', 'class', 'class_options', 'unclassified']);      // read here; a species, a background, a feat and a whole class can be opened for review too
        for (const [kind, rows] of Object.entries(doc.other || {})) {
          if (!rows.length) continue;
          box.append(el('h3', { style: 'margin:14px 0 4px;font-size:14px' },
            `${KIND_LABEL[kind] || kind} (${rows.length})`));
          if (TO_READ.has(kind)) box.append(el('p', { class: 'muted', style: 'font-size:12px' }, kind === 'rule'
            ? 'The book brings these rules. None of them is switched on: read them here, and agree on them at your table.'
            : kind === 'unclassified' ? leftoverWords(doc.document, rows)
              : isOrigin({ kind }) ? 'Open the review of one, look it over and save it: Build then has it, marked "(homebrew)". You can read them here too.' : 'Build cannot use these yet. You can read them here.'));
          const misfiled = kind === 'unclassified' ? null : misfiledWords(doc.document, rows, kind);
          if (misfiled) box.append(el('p', { class: 'is-warn', style: 'font-size:12px' }, misfiled));
          if (kind === 'spell') box.append(...allSpellsRow(doc, rows.length));
          for (const [i, r] of guessedFirst(doc.document, rows, kind)) {
            const nth = rows.slice(0, i).filter((x) => x.title === r.title && x.page === r.page).length;
            const row = el('div', { style: ROW });
            row.append(el('span', { class: 'chip' }, kind === 'unclassified' ? 'other' : kind.replace(/_/g, ' ')));
            row.append(el('span', { style: 'flex:1;font-size:13px' }, r.title));
            row.append(el('span', { class: 'muted', style: 'font-size:11px' },
              `${r.chars} chars · p${r.page ?? '?'}`));
            if (isOrigin({ kind })) {
              row.append(el('button', { class: 'act small', 'aria-label': `Open the review of ${r.title}`,
                onClick: () => openRow(kind, `/library/extracted/${doc.document}/${kind}.json`, i, doc.document, r.title, `p${r.page} ${nth}`) }, 'Open the review'));
            }
            if (TO_READ.has(kind)) {
              row.append(el('button', { class: 'act small', 'aria-label': `Read ${r.title}`, 'aria-expanded': 'false',
                onClick: (e) => readBelow(e.target, row, `/library/extracted/${doc.document}/${kind}.json`, i, r.title) }, 'Read'));
              box.append(...leftoverRow(doc.document, r, row, leftoverTools(doc.document, kind, i, r, nth)));
              continue;
            }
            row.append(el('button', {
              class: 'act small',
              onClick: () => ingestDropFile({
                name: r.title, kind: 'content', contentKind: kind, index: i,
                url: `/library/extracted/${doc.document}/${kind}.json`,
              }),
            }, 'Parse'));
            if (kind === 'spell') row.append(el('button', { class: 'act ghost small', 'aria-label': `Open ${r.title} in the spell maker`, onClick: () => spellToMaker(doc.document, i, r.title) }, 'Open in the spell maker'));
            box.append(...leftoverRow(doc.document, r, row, leftoverTools(doc.document, kind, i, r, nth)));
          }
        }

        panel.append(box);
      }
    }
    const search = el('input', {
      type: 'text', value: dropFilter, placeholder: 'Filter subclasses by name...', 'data-keep': 'drop-filter',
      onInput: (e) => { dropFilter = e.target.value; draw(); },
    });
    panel.append(search);
  }

  // --- 3. reference corpus ---------------------------------------------
  if (corpus.length) {
    panel.append(el('h3', { style: 'margin-top:20px' }, 'Reference corpus'));
    panel.append(el('p', { class: 'muted', style: 'font-size:13px' },
      `${corpus.length} open-licensed subclasses from Open5e, used as the `
      + 'comparison set for "plays most like". You do not need to analyse '
      + 'these individually.'));
  }

  return panel;
}

/* ------------------------------------------------------------------ */
/* all of a book at once (addall.js)                                    */
/* ------------------------------------------------------------------ */

/** What came of "Add all to the library", by book: { busy } or { say, left, copy }. The server keeps the last one with the book, for when the page was left. */
const added = new Map();

/** What the server does around it (tools/adding.py): one at a time, a copy first, and the report kept. */
const adding = (body, more = {}) => fetch(`${serverBase()}/api/shelf/adding`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...authHeaders() }, body: JSON.stringify(body), ...more });

/** The key of a turn that could not be given back, for the line was gone. The next press goes on from it. */
let unended = '';

/** The names of the classes that are here, and of those this book brings. */
const classNames = (rows = []) => [...listsHere().classes.map((c) => c.name), ...rows.map((r) => r.title)].filter(Boolean);
/** The subclasses that are here, and those of this book, each with the name of its class: a spell may be for one of them alone. */
function subclassNames(doc) {
  const { classes } = listsHere();
  const nameOf = (id) => classes.find((c) => c.id === slug(id || ''))?.name || (doc?.other?.class || []).find((r) => slug(r.title || '') === slug(id || ''))?.title;
  return [...classes.flatMap((c) => (c.subclasses || []).map((x) => ({ class: c.name, name: x.name }))),
    ...[...(getState().homebrew || []).filter((h) => h && !h._error && (h.kind || 'subclass') === 'subclass'), ...(doc?.subclasses || [])].map((h) => ({ class: nameOf(h.class), name: h.name }))].filter((x) => x.class && x.name);
}
/** Why nobody can choose this spell, in words, or null: what it is for is not here, or picks no spells. One for no class is anybody's. */
function nobodyFor(spell) {
  if (!spell.classes?.length) return null;
  const its = listsHere().classes.flatMap((c) => [{ c, n: c.name }, ...[...(c.subclasses || []), ...(getState().homebrew || []).filter((h) => h && !h._error && (h.kind || 'subclass') === 'subclass' && h.class === c.id)]
    .flatMap((x) => listNames({ subclass: x.id }, { ...c, subclasses: [x] }).slice(1).map((n) => ({ c, n })))]).filter(({ n }) => namesList(spell, [n]));
  // One on the written list of a class of the table's own needs no name of it.
  if (listsHere().classes.some((c) => c.custom && spellBudget(c, 20) && (c.spellList || []).some((s) => s.name === spell.name))) return null;
  const who = inWords(spell.classes);
  return !its.length ? `It is for ${who}, and no class or subclass here has that name, so nobody can choose it.`
    : its.some(({ c }) => spellBudget(c, 20)) ? null : `It is for ${who}, who picks no spells, so nobody can choose it.`;
}
const listedDoc = (document) => dropListing?.documents?.find((d) => d.document === document);

/** Spells for no class of this app: for everybody, or left? Asked once for a whole book. → 'all', 'leave', or null for neither. */
const askWhose = (n) => askSheet(n === 1 ? 'One spell of this book is for no class that is here' : `${n} spells of this book are for no class that is here`, (done) => [
  el('p', {}, `${n === 1 ? 'It' : 'Each of them'} says none, or names something that is no class and no subclass here. Kept like that, ${n === 1 ? 'it is' : 'they are'} on the list of every class.`),
  el('button', { type: 'button', class: 'act sheet-act', onClick: () => done('leave') }, 'Leave them for me'),
  el('button', { type: 'button', class: 'act sheet-act', onClick: () => done('all') }, 'For everybody'),
]);

/** One that is in no list of the homebrew yet, kept as its review would keep it. */
async function keepOrigin(kind, row, document) {
  const beside = kind === 'class' ? await besideClass(document, row) : {};
  const o = { ...readOrigin({ kind, name: row.title, _row: row, ...beside, _meta: { filename: `${document}.pdf` } }), _book: document };
  if (getState().homebrew.some((h) => h.kind === kind && h.id === idFor(o.name || ''))) return 'here';
  const lists = listsHere();
  const lack = originLacks(o, lists, getState().homebrew, bundledSubclasses(lists.classes));
  if (lack?.rules) return 'rules';
  if (lack) throw new Error(lack.say);
  let first;
  try { first = await db.add('homebrew', finishedOrigin(o, lists), { wait: WAIT }); } catch (err) { throw notKept(err); }
  put(first.record);
  if (first.made && kind === 'class') toItsClass(first.record);
  return first.made ? 'new' : 'here';
}

async function keepOfBook(item, balanced) {
  if (item.where === 'saved') return 'here';
  if (item.why) throw new Error(item.why);
  const measured = balanced.find((x) => x.id === item.id && x.key === item.key);
  if (measured) { await keepItem(measured); return 'balanced'; }
  const lack = missing(item.brew);
  if (lack) throw new Error(lack.say);
  if (inLibrary(item.brew.id)) throw new Error('You have something else of this name in your homebrew. Give one of them another name.');
  let record;
  try { record = await stored(item.brew); } catch (err) { throw notKept(err); }
  if (!record) throw new Error('Your homebrew has another kind of thing under this name.');
  put(record);
  return 'new';
}

async function addWhole(document) {
  if ([...added.values()].some((x) => x.busy)) return;
  const was = added.get(document);
  const show = (now) => { if (now) added.set(document, now); else added.delete(document); if (container?.isConnected) draw(); };
  show({ busy: 'Reading the book...' });
  let turn = null;
  let beat = null;
  let over = false;                 // the turn is gone: another has it, or this page was put away
  const leave = () => { over = true; if (turn) adding({ act: 'end', document, key: turn.key }, { keepalive: true }).catch(() => {}); };
  const report = async (now) => {
    show(now);
    const key = turn?.key;
    turn = null;
    if (!key) return;
    unended = key;
    let res = null;
    for (let n = 0; n < 3 && !res && unended === key; n += 1) {
      if (n) await new Promise((r) => { setTimeout(r, 3000); }); // eslint-disable-line no-await-in-loop
      res = await adding({ act: 'end', document, key, report: now }).catch(() => null); // eslint-disable-line no-await-in-loop
    }
    if (res && unended === key) unended = '';
    if (!(await res?.json().catch(() => null))?.kept) return;
    const row = dropListing?.documents?.find((d) => d.document === document);
    if (row) { row.added = { ...now, at: Date.now() }; if (container?.isConnected) draw(); }
  };
  try {
    const { parseBlock } = await import('./parse-content.js');
    const listed = dropListing?.documents?.find((d) => d.document === document);
    const read = async (kind) => (!listed || listed.other?.[kind]?.length ? (await readFrom(`/library/extracted/${encodeURIComponent(document)}/${kind}.json`)).json().catch(() => []) : []);
    const kinds = {};
    for (const kind of ORDER) if (kind !== 'subclass') kinds[kind] = await read(kind).catch(() => []); // eslint-disable-line no-await-in-loop
    const parse = (kind, block) => parseBlock(kind, block, { source: { document, page: block.page } });

    // Asked before anything is taken, and only for spells that are not here yet.
    const have = new Set((await db.list('custom-spells').catch(() => [])).map((r) => r.id));
    const nobodys = (kinds.spell || []).map((b) => parse('spell', b).record).filter((r) => r && !have.has(r.id) && !plainClasses(r.classes, classNames(kinds.class), subclassNames(listed)).classes.length);
    const asked = new Set(nobodys.map((r) => r.id));
    const whose = nobodys.length ? await askWhose(nobodys.length) : 'leave';
    if (!whose) { show(was); return; }

    const res = await adding({ act: 'begin', document, key: unended });
    const began = await res.json().catch(() => ({}));
    if (!res.ok) { show({ say: began.error || 'It could not begin. Try it again.', left: [] }); return; }
    turn = began;
    unended = '';
    window.addEventListener('pagehide', leave);
    beat = setInterval(async () => {
      const still = turn && await adding({ act: 'going', key: turn.key }).then((r) => r.json()).catch(() => null);
      if (still?.ok === false) over = true;
    }, 15000);

    const keep = Object.fromEntries(['class', 'species', 'background', 'feat'].map((kind) => [kind, (row) => keepOrigin(kind, row, document)]));
    const parsedOf = (kind, block) => {
      const parsed = parse(kind, block);
      if (parsed.container) throw new Error('It is the heading over several, and none itself.');
      if (!parsed.ok || !parsed.record) throw new Error(`Not found in its words: ${parsed.missing.join(', ') || 'what it is'}.`);
      return parsed;
    };
    const putIn = async (store, record) => {
      try { return (await db.add(store, { ...record }, { wait: WAIT })).made ? 'new' : 'here'; } catch (err) { throw notKept(err); }
    };
    for (const [kind, store] of [['monster', 'custom-monsters'], ['magic_item', 'custom-items']]) keep[kind] = async (block) => putIn(store, parsedOf(kind, block).record);
    keep.spell = async (block) => {
      const parsed = parsedOf('spell', block);
      if (have.has(parsed.record.id)) return 'here';
      const { classes, odd } = plainClasses(parsed.record.classes, classNames(), subclassNames(listed));
      const names = odd.length ? `The book says it is for ${inWords(odd)}, and no class or subclass here has that name.` : '';
      if (!classes.length && !(whose === 'all' && asked.has(parsed.record.id))) throw new Error(`${names || 'The book does not say which class it is for.'} It was not added. Open it in the spell maker, in the list of this book, and tick who has it.`);
      const { record, works } = spellForLibrary(parsed.record, parsed.missing, classes);
      const did = await putIn('custom-spells', record);
      if (did !== 'new') return did;
      const look = [names && `${names} It was added for ${classes.length ? inWords(classes) : 'everybody'}.`,
        works === 'unsure' ? 'It was added, but its words ask for a roll that the app could not read. It is cast as its words until you say how it works, in World, "Spells".' : ''].filter(Boolean).join(' ');
      return { did, read: works === 'numbers', look };
    };
    const balanced = keepable();
    keep.subclass = (item) => keepOfBook(item, balanced);
    // The classes of the book are kept before its subclasses are asked for: they are for them then.
    const step = (n, of) => {
      if (over) throw Object.assign(new Error('over'), { say: 'It stopped halfway, because this page was away for too long. What was added stays. Press it again: nothing is taken twice.' });
      if (n % 5 === 0) show({ busy: `Adding ${n + 1} of ${of}...` });
    };
    const one = await addAll({ class: kinds.class, species: kinds.species, background: kinds.background, feat: kinds.feat }, keep, step);
    const subs = one.lost ? [] : (listed ? listed.subclasses?.length : true) ? await itemsOfBook(document).catch(() => []) : [];
    const two = one.lost ? one : await addAll({ ...kinds, class: [], species: [], background: [], feat: [], subclass: subs }, keep, step);
    const both = one.lost ? one : { kept: { ...one.kept, ...two.kept }, balanced: two.balanced, here: one.here + two.here, rules: one.rules + two.rules, read: two.read, left: [...one.left, ...two.left], lost: two.lost, untried: two.untried, there: [...one.there, ...two.there] };
    await report({ say: saysOf(both), left: both.left, kept: both.there, unmeasured: Boolean(both.kept.subclass > both.balanced), copy: turn.copy });
    if (both.kept.spell || both.kept.monster || both.kept.magic_item) await readOwn().catch(() => {});
    const n = Object.values(both.kept).reduce((a, b) => a + b, 0);
    toast(n ? `${n} added to the library` : 'Nothing new was added', n && !both.lost ? 'ok' : 'warn');
  } catch (err) {
    await report({ say: err.say || `${turn ? 'It stopped halfway.' : 'It could not begin, and nothing was added.'} ${notSaved(err)}`, left: [], ...(turn ? { copy: turn.copy } : {}) });
  } finally {
    clearInterval(beat);
    window.removeEventListener('pagehide', leave);
  }
}

const addAllButton = (document) => el('button', { type: 'button', class: 'act small', 'data-add-all': document, 'aria-label': `Add all of ${document} to the library`, disabled: [...added.values()].some((x) => x.busy),
  onClick: (e) => { e.stopPropagation(); addWhole(document); } }, 'Add all to the library');

/** What the last press came to, under the row of its book. */
function addedRows(document) {
  const kept = dropListing?.documents?.find((d) => d.document === document)?.added;
  const was = added.get(document) || kept;
  if (!was) return [];
  return [el('p', { role: 'status', class: 'hb-added' }, was === kept && was.at ? `"Add all" on ${new Date(was.at).toLocaleDateString()}. ` : '', was.busy || was.say,
    was.unmeasured ? ' Those not balanced have the numbers of the book. "Balance all" measures them, and "Keep all" there puts the balanced numbers in.' : ''),
  was.copy ? el('p', { class: 'muted', style: 'font-size:13px' }, 'Your homebrew as it was before is kept in the folder ', el('code', {}, was.copy), '.') : null,
  was.left?.length ? el('details', { 'data-keep': `added:${document}`, 'data-opened': 'false' }, el('summary', {}, `What needs you (${was.left.length})`),
    el('ul', { style: 'font-size:13px' }, was.left.map((x) => el('li', {}, el('strong', {}, x.name), ` (${NAMES[x.kind]?.[0] || 'from the book'}): ${x.why}`)))) : null].filter(Boolean);
}

/* ------------------------------------------------------------------ */
/* the spells of a book                                                */
/* ------------------------------------------------------------------ */

/** What became of "Keep all spells", by book: { busy, say, left: [words] }. Shown until the page is left. */
const spellsKept = new Map();

/** The spells of a book as the reader of PDFs wrote them, each with the record the app makes of it. */
async function spellsOfBook(document) {
  const res = await fetch(`${serverBase()}/library/extracted/${document}/spell.json`, { headers: authHeaders() });
  if (!res.ok) throw new Error(String(res.status));
  const { parseBlock } = await import('./parse-content.js');
  return (await res.json()).map((block) => {
    const parsed = parseBlock('spell', block, { source: { document, page: block.page } });
    const { classes, odd } = plainClasses(parsed.record?.classes, classNames(), subclassNames(listedDoc(document)));
    if (parsed.record) parsed.record.classes = classes;
    return { block, parsed, odd };
  });
}

/** One spell of a book in the maker of World, "Spells": the form is filled from the reader's own record, and how it works is to be said there. */
async function spellToMaker(document, index, name) {
  try {
    const found = await spellsOfBook(document);
    let block;
    try { block = theOne(found.map((x) => x.block), index, name); } catch (err) { toast(err.message, 'warn'); return; }
    const { parsed } = found[index];
    if (!parsed?.record) { toast(`${block?.title || 'It'} could not be read as a spell${parsed?.missing?.length ? `: ${parsed.missing.join(', ')} not found` : ''}.`, 'warn'); return; }
    (await import('../modes/dm/shared.js')).openInWorld('spells', { name: parsed.record.name, from: 'record', record: parsed.record, missing: parsed.missing || [] });
  } catch { toast(await noAnswer('It could not be read. Try it again.'), 'bad'); }
}

/**
 * LIB-25: every spell of a book at one press, under the list that shows them.
 * A pack of spells is looked at the same way (core/spellshelf.js): one that is
 * here already, under this name, is never written over, and one the app cannot
 * keep is named with the reason.
 */
async function keepAllSpells(document) {
  if (spellsKept.get(document)?.busy) return;
  spellsKept.set(document, { busy: true });
  draw();
  const many = (n) => `${n} ${n === 1 ? 'spell' : 'spells'}`;
  try {
    const [found, { KIND, lookAtPack }, { sourceLine }, { compendia }] = await Promise.all([spellsOfBook(document), import('../core/spellshelf.js'), import('../core/spellread.js'), import('../core/db.js')]);
    const left = found.filter((x) => !x.parsed.record).map((x) => `${x.block.title || 'One without a name'}: it could not be read as a spell.`);
    const rows = lookAtPack(found.filter((x) => x.parsed.record).map(({ parsed: { record } }) => ({ ...record, source: sourceLine(record.source) || null })),
      { books: (await compendia('spells')).spells, own: await db.list(KIND) });
    const oddOf = new Map(found.filter((x) => x.parsed.record).map((x) => [x.parsed.record.name, x.odd]));
    const nobodys = rows.filter((x) => x.state === 'new' && !x.record.classes?.length).length;
    const whose = nobodys ? await askWhose(nobodys) : 'leave';
    if (!whose) { spellsKept.delete(document); draw(); return; }
    let kept = 0;
    const here = [];
    const notes = [];
    for (const { record, state, say } of rows) {
      const odd = oddOf.get(record.name) || [];
      const names = odd.length ? `The book says it is for ${inWords(odd)}, and no class or subclass here has that name.` : '';
      if (state === 'new' && !record.classes?.length && whose !== 'all') left.push(`${record.name}: ${names || 'The book does not say which class it is for.'} Open it in the spell maker and tick who has it.`);
      else if (state === 'no') left.push(`${record.name}: ${say}`);
      else if (state !== 'new' || !(await db.add(KIND, record)).made) here.push(record.name); // eslint-disable-line no-await-in-loop
      else { kept += 1; if (odd.length) notes.push(`${inWords(odd)} (${record.name})`); }
    }
    const say = [kept ? `${many(kept)} kept. You find ${kept === 1 ? 'it' : 'them'} among the spells. ${kept === 1 ? 'It is' : 'Each is'} cast as its words until you say how it works, in World, "Spells".` : 'No spell was kept.',
      here.length ? `${many(here.length)} ${here.length === 1 ? 'is' : 'are'} here already and stayed as ${here.length === 1 ? 'it is' : 'they are'}: ${inWords(here)}.` : '',
      notes.length ? `No class or subclass here has these names, so they were left out: ${notes.join('; ')}.` : '',
      left.length ? `${many(left.length)} could not be kept:` : ''].filter(Boolean).join(' ');
    spellsKept.set(document, { say, left });
    if (kept) await readOwn();
    toast(kept ? `${many(kept)} kept` : 'No spell was kept', kept ? 'ok' : 'warn');
  } catch (err) {
    spellsKept.set(document, { say: `Not all of them were kept. ${notSaved(err)} Press it again: what is here already is not taken twice.`, left: [] });
  }
  draw();
}

/** The button over the spells of a book, and what the last press came to. */
function allSpellsRow(doc, n) {
  const was = spellsKept.get(doc.document) || {};
  const known = classNames(doc.other?.class);
  const subs = subclassNames(doc);
  const here = new Set((own?.find((x) => x.store === 'custom-spells')?.rows || []).map((s) => String(s.name).toLowerCase()));
  const nobodys = (doc.other?.spell || []).filter((r) => Array.isArray(r.classes) && !here.has(String(r.title).toLowerCase()) && !plainClasses(r.classes, known, subs).classes.length).length;
  return [nobodys ? el('p', { style: 'font-size:13px', 'data-nobodys': nobodys }, `${nobodys === 1 ? '1 spell is' : `${nobodys} spells are`} for no class that is here. You are asked what to do with ${nobodys === 1 ? 'it' : 'them'} when you add all.`) : null,
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act small', 'data-keep-spells': doc.document, disabled: Boolean(was.busy),
    onClick: () => keepAllSpells(doc.document) }, was.busy ? 'Keeping them...' : n === 1 ? 'Keep this spell' : `Keep all ${n} spells`)),
  was.say ? el('p', { role: 'status', style: 'font-size:13px' }, was.say) : null,
  was.left?.length ? el('ul', { style: 'font-size:13px' }, was.left.map((words) => el('li', {}, words))) : null].filter(Boolean);
}

/** What a part that no list took, or a wrong one, can be opened with (leftovers.js). */
function leftoverTools(book, kind, i, r, nth) {
  const url = `/library/extracted/${book}/${kind}.json`;
  return { kind, draw, stageAll, saved: readOwn,
    fetchPart: async () => {
      const res = await fetch(`${serverBase()}${url}`, { headers: authHeaders() });
      if (!res.ok) throw new Error('the book did not answer');
      return theOne(await res.json(), i, r.title);
    },
    openFeat: (part, at) => (part ? stageOrigin(`${url} ${part.title} p${r.page} ${nth}:${at}`, () => readOrigin({ kind: 'feat', name: part.title, _row: part, _meta: { filename: `${book}.pdf` } }))
      : openRow('feat', url, i, book, r.title, `p${r.page} ${nth}`)),
    toSpell: async (record, missing) => (await import('../modes/dm/shared.js')).openInWorld('spells', { name: record.name, from: 'record', record, missing }) };
}

/** The words of one entry of a book, under its row; a second press puts them away. */
async function readBelow(button, row, url, index, name) {
  const open = button.getAttribute('aria-expanded') === 'true';
  button.setAttribute('aria-expanded', String(!open));
  if (open) { row.nextElementSibling?.remove(); return; }
  const text = el('p', { style: 'white-space:pre-line;font-size:13px;margin:4px 0 12px 8px' }, 'Reading it.');
  row.after(text);
  try {
    const res = await fetch(`${serverBase()}${url}`, { headers: authHeaders() });
    if (!res.ok) throw new Error(String(res.status));
    const rows = await res.json();
    let it;
    try { it = theOne(rows, index, name); } catch (err) { toast(err.message, 'warn'); return; }
    text.textContent = (bookWords(it?.text).replace(/\*\*/g, '') || 'There is no text in it.') + (it?.missing?.length ? `\n\nThe book does not give: ${it.missing.join(', ')}.` : '');
  } catch { text.textContent = await noAnswer('It could not be read. Try it again.'); }
}

/** Ingest one drop-folder file through the right adapter. */
async function ingestDropFile(f) {
  if (f.kind !== 'content' && f.kind !== 'subclass' && f.kind !== 'subclass-merge' && f.kind !== 'pdf') {
    // The same readers as for a file that is dropped.
    await bring([{ name: f.name, arrayBuffer: async () => (await readFrom(f.url)).arrayBuffer() }]);
    return;
  }
  toast(`Reading ${f.name}...`);
  try {
    const res = await fetch(`${serverBase()}${f.url}`, { headers: authHeaders() });
    let brew;

    if (f.kind === 'content') {
      // Monsters, magic items and spells. These do NOT go through the subclass
      // review panel - they are not subclasses - so they are parsed, reported
      // on, and saved straight to their own store.
      const { parseBlock } = await import('./parse-content.js');
      const rows = await res.json();
      const block = theOne(rows, f.index, f.name);

      const parsed = parseBlock(f.contentKind, block, {
        source: { document: f.url.split('/')[3], page: block.page },
      });

      if (parsed.container) {
        // A section heading holding several records. Saying so beats saving
        // the first one under the section's name.
        toast(parsed.warnings[0], 'warn');
        return;
      }
      if (!parsed.ok) {
        toast(`${block.title}: could not parse — missing `
          + `${parsed.missing.join(', ')}`, 'bad');
        return;
      }

      const store = { monster: 'custom-monsters', magic_item: 'custom-items',
        spell: 'custom-spells' }[f.contentKind];
      // One that is here already may have words and rules of the DM's own.
      const { made, record: had } = await db.add(store, { ...parsed.record });
      if (!made) {
        const now = Object.keys(parsed.record).every((k) => k === 'updatedAt' || same(parsed.record[k] ?? null, had[k] ?? null));
        if (now) { toast(`${parsed.record.name} is here already, just as the book has it.`, 'ok'); return; }
        if (!window.confirm(`"${had.name || parsed.record.name}" is here already, and not as the book has it. Put the book's words over it?\n\nWhat was changed in its words is lost. Its rules stay.`)) {
          toast(`${had.name || parsed.record.name} stays as it was.`);
          return;
        }
        await changeRecord(store, had, (is) => ({ ...is, ...parsed.record, ...(is.effects?.length ? { effects: is.effects } : {}) }));
      }
      await readOwn();
      const pct = Math.round(parsed.coverage * 100);
      toast(`Saved ${parsed.record.name} — ${pct}% of its fields parsed`
        + (parsed.missing.length ? ` (missing ${parsed.missing.join(', ')})` : ''),
      parsed.coverage === 1 ? 'ok' : 'warn');
      return;
    }

    if (f.kind === 'subclass') {
      // One entry out of a document's subclasses.json. Already in our own
      // schema - it was written by the splitter - so it needs no adapter.
      brew = theOne(await res.json(), f.index, f.name);
    } else if (f.kind === 'subclass-merge') {
      // Several extracted groups, joined into the subclass the reader can see
      // they really are. Features are merged and re-sorted by level; the page
      // range spans everything so the original is still checkable.
      const all = await res.json();
      const parts = f.indices.map((i, n) => theOne(all, i, f.names[n]));
      const features = parts.flatMap((p) => p.features || [])
        .sort((a, b) => (a.level || 0) - (b.level || 0));
      const pages = parts.flatMap((p) => p.pages || []).filter(Number.isFinite);
      brew = {
        ...parts[0],
        id: `${(f.name || parts[0].name).toLowerCase().replace(/\W+/g, '-')}-merged`,
        name: f.name || parts[0].name,
        features,
        pages: pages.length ? [Math.min(...pages), Math.max(...pages)] : parts[0].pages,
        // The class is whichever the parts agree on; disagreement means the
        // combination is probably wrong, and saying so is better than picking.
        class: parts.every((p) => p.class === parts[0].class) ? parts[0].class : null,
        extractionWarning:
          `Combined by hand from ${parts.length} extracted group(s): `
          + `${parts.map((p) => p.name).join(', ')}. Pages `
          + `${pages.length ? `${Math.min(...pages)}-${Math.max(...pages)}` : '?'}.`,
      };
    } else if (f.kind === 'pdf') {
      // PDF text is extracted server-side; the browser only ever sees text.
      const payload = await res.json();
      if (payload.error) throw new Error(payload.error);
      brew = parseAdapter('pdf', payload.text, { filename: f.name });
    }
    stageAll([f.kind === 'pdf' ? brew : fromBook(brew)]);
  } catch (err) {
    console.error('[homebrew] drop ingest failed', f.name, err);
    toast(`${f.name}: ${err.message}`, 'bad');
  }
}

/**
 * Files sitting beside the project folder, if any.
 *
 * Probed rather than assumed: the button that offers them names a real
 * directory, so it must not appear on a machine where that directory is empty
 * or absent.
 */
let sampleListing = null;

async function probeSamples() {
  try {
    const r = await (await fetch(`${serverBase()}/api/samples`)).json();
    if (r.files?.length) { sampleListing = r; later(); }
  } catch { /* no server, or nothing there - the button just stays hidden */ }
}

/* ------------------------------------------------------------------ */
/* balance all                                                         */
/* ------------------------------------------------------------------ */

/** `brew` is a copy to the last rule: what is changed on the bench meanwhile must not reach into the list. */
const asItem = ({ _from, ...brew }, where, from, more = {}) => ({ key: keyOf(brew), id: brew.id, name: brew.name, brew: structuredClone(brew), where, from, ...more });
const itemsOfBench = () => onBench().filter((b) => b.features && !b._other).map((b) => asItem(b, b._saved ? 'saved' : 'bench', 'the pages you imported', { uid: b._uid }));
/** One an older measure moved is measured with its author's numbers: `old` says which those are, and what stands there now. */
const asSaved = (b, from) => (isOldBalance(b, STANDARD) ? asItem(fromOwnNumbers(reopen(b)), 'saved', from, { old: balancedNumbers(b) }) : asItem(reopen(b), 'saved', from));
/** For a hero that was handed in: is their subclass as strong as it may be? The answer comes up in the workshop. */
export const balanceSaved = (id, title) => measureOne(title, async () => itemsOfSaved().filter((x) => x.id === id));
const itemsOfSaved = () => getState().homebrew.filter((b) => !b._error && b.features && (b.kind || 'subclass') === 'subclass').map((b) => asSaved(b, 'your homebrew'));

/** The subclasses of a book as it is read now: [{ rec, page, brew }], `brew` as it would lie on the bench. */
async function readBook(doc) {
  const list = await (await readFrom(`/library/extracted/${encodeURIComponent(doc)}/subclasses.json`)).json();
  return list.map((rec) => { const page = fromBook(rec); if (page._otherClass) page._otherClass = classTitle(page._otherClass); return { rec, page, brew: stage(structuredClone(page), null) }; });
}

/* A class the app does not have: which one of a book it is, and what waits for it. */

/** The whole classes a book holds, [{ title, page }], in their order there. */
async function classesOf(doc) {
  const listed = dropListing?.documents?.find((d) => d.document === doc);
  if (listed) return listed.other?.class || [];
  try { return await (await readFrom(`/library/extracted/${encodeURIComponent(doc)}/class.json`)).json(); } catch { return []; }
}
/** How many subclasses of a book are for a class that is not here: [{ name, n, row }], `row` being that class in the same book. */
function missingOf(book) {
  const all = new Map();
  for (const { class: cls } of book.subclasses || []) {
    if (!cls || CLASS_NAMES.includes(cls) || ownClassOf(cls, getState().homebrew)) continue;
    all.set(cls, (all.get(cls) || 0) + 1);
  }
  const has = book.classes || book.other?.class || [];
  return [...all].map(([cls, n]) => ({ name: classTitle(cls, has), n, row: has.find((c) => isThatClass(cls, c)) || null }));
}
async function openClass(doc, name) {
  const rows = await classesOf(doc);
  const at = rows.findIndex((c) => isThatClass(name, c));
  if (at < 0) { toast(`${name} is no longer in that book. Drop the PDF again.`, 'warn'); return; }
  const { title: called, page } = rows[at];
  const nth = rows.slice(0, at).filter((x) => x.title === called && x.page === page).length;
  await openRow('class', `/library/extracted/${doc}/class.json`, at, doc, called, `p${page} ${nth}`);
}
/** Those that waited for this class: of these books, of the others in the list that have one for it, and of the pages on the bench. */
async function waitFor(cls, docs) {
  toItsClass(cls);
  const more = (dropListing?.documents || []).filter((d) => (d.subclasses || []).some((s) => isThatClass(s.class, cls))).map((d) => d.document);
  const lists = await Promise.all([...new Set([...docs, ...more])].map((doc) => itemsOfBook(doc).catch(() => [])));
  return [...itemsOfBench().filter((x) => x.where === 'bench'), ...lists.flat()].filter((x) => x.brew.class === cls.id);
}

/** Those to measure. One that is in the homebrew already is measured as it is there. */
async function itemsOfBook(doc) {
  const met = new Set();
  const all = await readBook(doc);
  const classes = all.some((x) => x.page._otherClass) ? await classesOf(doc) : [];
  return all.map(({ rec, page, brew }, i) => {
    const had = savedOf(brew);
    const twice = met.has(brew.id);
    met.add(brew.id);
    // `title` is what a book read by an older version was called.
    if (had?.features && [rec.source?.document, rec.source?.title || rec.source?.document].includes(had.source?.document)) return asSaved(had, doc);
    const item = asItem(brew, `book:${doc}:${i}`, doc, { page, doc, ...(page._otherClass ? { classRow: classes.find((c) => isThatClass(page._otherClass, c)) || null } : {}) });
    if (had) item.why = 'You have another subclass of this name in your homebrew, which is not from this book. Open it to choose between them.';
    else if (twice) item.why = 'The book has two of this name. Open it and give it a name of its own.';
    return item;
  });
}

/** The others of the book it is from. None when that book is not here. */
const itsBook = (brew) => (brew.source?.document ? itemsOfBook(brew.source.document).catch(() => []) : []);

const notKept = (err) => Object.assign(new Error(notSaved(err)), { lost: err instanceof TypeError });
/** What a person reads of it. The key knows the rules alone. */
const wordsIn = (b) => [b.name, b.features.map((f) => [f.name, f.level, f.text])];

/**
 * One of the list is saved with its balanced numbers. Throws in words when it
 * cannot be, with `lost` when no answer came. `books` keeps what was read for
 * the others of one press.
 */
async function keepItem(item, books = new Map()) {
  const now = item.where === 'saved' ? inLibrary(item.id) : null;
  let brew = item.where === 'saved' ? now && reopen(now) : onBench().find((b) => b._uid === item.uid);
  if (item.doc && item.where !== 'saved') {
    // The book may have been read again since.
    if (!books.has(item.doc)) books.set(item.doc, readBook(item.doc));
    try { brew = (await books.get(item.doc)).find((x) => x.brew.id === item.id)?.brew; } catch (err) {
      throw err instanceof TypeError ? Object.assign(new Error('Not saved: the server is not answering. Try again.'), { lost: true }) : new Error(`Not saved: the book could not be read. ${err.message}`);
    }
    if (!brew) throw new Error('It is no longer in the book. The book was read again since it was measured.');
  }
  if (!brew) throw new Error(item.where === 'saved' ? 'It is no longer in your homebrew.' : 'It is no longer open here. If you saved it, balance it in your homebrew.');
  if (item.old && now && isOldBalance(now, STANDARD)) brew = fromOwnNumbers(brew);
  if (keyOf(brew) !== item.key || (item.doc && !same(wordsIn(brew), wordsIn(item.brew)))) throw new Error('It was changed after it was measured. Balance it again.');
  const lack = missing(brew);
  if (lack) throw new Error(lack.say);
  if (item.where !== 'saved' && item.where !== 'bench' && inLibrary(brew.id)) throw new Error('You have one of this name in your homebrew by now. Balance it there.');
  let record;
  try { record = await stored(withBalance(brew, tunedOf(brew, item.result))); } catch (err) {
    if (err.clashes || err.again) throw new Error('Another screen changed it too. Open it and choose.');
    throw notKept(err);
  }
  if (!record) throw new Error('Your homebrew has another kind of thing under this name by now.');
  put(record);
  if (item.where === 'bench') dropStaged(brew);
  // The same one open on the bench, with nothing done to it yet, shows the numbers it has now.
  else if (staged?._saved && staged.id === record.id && !isTouched(staged)) staged = reopen(record);
  Object.assign(item, { where: 'saved', id: record.id });
}

useBookPage({
  draw: () => { if (container?.isConnected) draw(); },
  readFrom, readBook, asSaved, nobodyFor,
  withOwn: (items, siblings) => withOwn(items, getState().homebrew, siblings),
  savedOf, open: openThing,
});

useBalance({
  draw: () => { if (container?.isConnected) draw(); },
  onScreen: () => Boolean(container?.isConnected),
  booksOf: itemsOfBook,
  bench: async () => itemsOfBench(),
  withOwn: (items, siblings) => withOwn(items, getState().homebrew, siblings),
  hasClass: (name) => Boolean(ownClassOf(name, getState().homebrew)) || CLASS_NAMES.includes(name.toLowerCase()),
  ownClass: (name) => ownClassOf(name, getState().homebrew),
  // From its newest record, and at the one field that is wanted.
  openSaved: (cls) => { const now = inLibrary(cls.id); if (now) stageOrigin(now.id, () => openOrigin(now), '[data-keep$=":primaryAbility"]'); else toast(`${cls.name} is no longer in your homebrew.`, 'warn'); },
  missingOf,
  openBook,
  openClass,
  blankClass: (name) => stageOrigin(`blank class ${name}`, () => ({ ...blankOrigin('class'), name, bookName: name }), '.hb-name'),
  waitFor,
  keep: keepItem,
  async back(item) {
    const b = inLibrary(item.id);
    if (!b) { toast('It is no longer in your homebrew.', 'warn'); return false; }
    await goBack(b);
    return !balancedNumbers(inLibrary(item.id) || b).length;
  },
  /** `look`: go to the first thing a model says of it. */
  open(item, look = false) {
    const b = item.where === 'saved' && inLibrary(item.id);
    if (b) openSaved(b);
    else if (item.page) stageAll([item.page]);
    else {
      const panel = [...container.querySelectorAll('.hb-review')].find((n) => n.dataset.brew === item.uid);
      panel?.scrollIntoView({ block: 'start' });
      panel?.querySelector('h3')?.focus({ preventScroll: true });
      if (!panel) toast('It is no longer open here.', 'warn');
    }
    const brew = look && onBench().find((x) => (item.where === 'bench' ? x._uid === item.uid : x.id === item.id));
    if (brew) toFirst(brew, (i) => ruleId(brew, i));
  },
});

useAsk({
  draw: () => { if (container?.isConnected) draw(); },
  redrawAt,
  benches: () => [...onBench().filter((b) => b.features && !b._other), ...origins.filter((o) => o.kind === 'class').map(asClass)],
  listed: listedBrews,
  saved: () => getState().homebrew || [],
  measure(brew) {
    const press = [...container.querySelectorAll('[data-at]')].find((n) => n.dataset.at === `measure:${brew._uid}`);
    press?.scrollIntoView({ block: 'center' });
    press?.click();
  },
});

async function readFrom(path) {
  const res = await fetch(serverBase() + path, { headers: authHeaders() });
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.error || `the server answered ${res.status}`);
  return res;
}

/** The folder's pages go in the way a dropped file does. */
async function importFromFolder() {
  let listing;
  try {
    listing = await (await readFrom('/api/samples')).json();
  } catch (err) {
    toast(`The folder could not be read: ${err.message}`, 'bad');
    return;
  }
  if (!listing.files?.length) { toast(`No .html files found in ${listing.dir}`, 'warn'); return; }
  await bring(listing.files.map((f) => ({ name: f.name, arrayBuffer: async () => (await readFrom(f.url)).arrayBuffer() })));
}

/* ------------------------------------------------------------------ */

/** What the rules of a feature on the bench go by. */
const ruleId = (brew, i) => (brew.kind === 'class' ? `${brew._uid}:${brew.features[i].id}` : `${brew._uid}:${placeOf(brew.features[i], keysOf(brew.features)[i])}`);

function reviewPanel(brew) {
  if (brew.batch) {
    const wrap = el('div');
    for (const b of brew.batch) wrap.append(reviewPanel(b));
    const row = el('div', { class: 'btnrow', style: 'margin-bottom:20px' });
    row.append(el('button', {
      class: 'act',
      onClick: () => saving(async () => {
        // One that is refused stays here with those after it.
        while (brew.batch.length && await save(brew.batch[0])) brew.batch.shift();
        if (!brew.batch.length && staged === brew) staged = null;
        draw();
      }, 'save'),
    }, `Save all ${brew.batch.length}`));
    row.append(balanceButton('the pages you imported', async () => itemsOfBench()));
    row.append(el('button', {
      class: 'act ghost', onClick: () => { staged = null; draw(); },
    }, 'Discard'));
    wrap.prepend(row);
    return wrap;
  }

  const stats = mappingStats(acceptSuggestions(brew));
  const have = whatItHas(acceptSuggestions(brew), rules());
  const panel = el('div', {
    class: 'panel rivets hb-review', 'data-brew': brew._uid,
    style: brew.accent ? `border-top-color:${brew.accent}` : '',
  });

  panel.append(el('span', {
    class: 'lvl', style: brew.accent ? `background:${brew.accent}` : '',
  }, `${brew.kind} · ${brew.class ? classNamed(brew.class) : 'class not known'} · ${brew.ruleset}`));
  panel.append(el('h3', {
    tabindex: '-1', style: brew.accent ? `color:${brew.accent}` : '',
  }, brew.name || 'A new subclass'));
  const part = brew._part;
  panel.append(...headFields(brew, { draw, readAs: part && !brew._saved ? (kind) => (kind === 'subclass' ? null : readAs(part, kind, (results) => {
    // It leaves the review, and is saved from here as what it is.
    brew._other = results;
    draw();
  })) : null }));
  if (brew._named && !String(brew._otherClass).toLowerCase().includes(brew._named.toLowerCase()) && !brew._saved && (!brew.class || isClassGuess(brew))) {
    panel.append(el('p', { class: 'is-warn' }, `The page also calls it a subclass or archetype of "${brew._named}". If that is a class of its own, save that class first, and this is for it then.`));
  }
  if (brew._other) {
    panel.append(...brew._other.map((x) => contentRow(x, { draw, saved: readOwn })), el('div', { class: 'btnrow' },
      el('button', { type: 'button', class: 'act ghost small', onClick: () => { brew._other = null; draw(); } }, 'It is a subclass after all'),
      el('button', { type: 'button', class: 'act ghost small', onClick: () => { dropStaged(brew); draw(); } }, brew._other.every((x) => x.done) ? 'Close' : 'Discard')));
    return panel;
  }
  const words = brew.features.filter((f) => f._guess).length;
  if (words) panel.append(el('p', { class: 'is-warn' }, `${words === brew.features.length ? 'No level was found' : `For ${words} of ${brew.features.length} features no level was found`}, so ${words === 1 ? 'that level is' : 'those levels are'} a guess. Open a feature to put its level right.`));
  panel.append(...leftRows(brew, { draw, redrawAt }));
  if (brew._scanned && !brew.extractionWarning) panel.append(el('p', { class: 'is-warn' }, 'The page was scanned and its words were read by a machine. Look them over before you save.'));
  if (brew.extractionWarning) panel.append(el('p', { class: 'is-warn' }, brew.extractionWarning));

  if (brew._saved) panel.append(el('p', { class: 'muted' }, 'This is in your library. Saving changes it for every hero who has it.'));
  const had = !brew._saved && subclassOf(brew.id);
  if (had && brew._blank) panel.append(el('p', { class: 'is-warn' }, 'You have a subclass of that name already. Give this one another name.'));
  else if (had) {
    panel.append(el('p', { class: 'muted' }, 'You have this one already. Saving puts the new page in its place.'
      + `${brew.features.some((f) => f.kept) ? ' The rules you set by hand are kept.' : ''}`
      + `${brew._wasBalanced ? ' The balanced numbers go, and the numbers of the page come back.' : ''}`));
  }
  if (brew._lost?.length) {
    panel.append(el('p', { style: 'color:var(--warn)' }, `Not on the new page: ${inWords(brew._lost)}. The rules you set there go when you save.`));
  }

  if (brew.flavor?.quote) {
    panel.append(el('p', { style: 'font-style:italic' }, `"${brew.flavor.quote}"`));
  }

  // --- what was found
  const found = el('div', { class: 'grid stats', style: 'margin:14px 0' });
  const stat = (k, v, sub) => {
    const s = el('div', { class: 'stat' });
    s.append(el('div', { class: 'k' }, k));
    s.append(el('div', { class: 'v' }, String(v)));
    if (sub) s.append(el('div', { class: 'sub' }, sub));
    found.append(s);
  };
  stat('Features', brew.features.length);
  stat('Mapped', stats.live, `${stats.unmapped} text-only`);
  stat('Effects', stats.effects);
  stat('Roll tables', (brew.rollTables || []).length,
    (brew.rollTables || []).map((t) => t.die).join(' '));
  stat('Spell table', brew.spellTable
    ? Object.values(brew.spellTable.byLevel).flat().length : 0, 'spells');
  panel.append(found);

  if (brew.ranScripts === false) {
    panel.append(el('p', { class: 'mono', style: 'color:var(--warn)' },
      'Note: the page\'s scripts did not report back in time - only static '
      + 'content was read. Anything built at runtime may be missing.'));
  }

  // --- roll tables found
  for (const t of brew.rollTables || []) {
    const box = el('details', { style: 'margin-bottom:8px' });
    box.append(el('summary', { style: 'cursor:pointer' },
      `${t.name} (${t.die}, ${t.entries.length} entries)`));
    const list = el('div', { class: 'scroll-x' });
    const table = el('table');
    for (const e of t.entries.slice(0, 30)) {
      const tr = el('tr');
      tr.append(el('td', { class: 'mono', style: 'width:40px' }, String(e.n)));
      tr.append(el('td', {}, e.text));
      if (e.tone) tr.append(el('td', {},
        el('span', { class: `chip ${e.tone === 'good' ? 'ok' : 'bad'}` }, e.tone)));
      table.append(tr);
    }
    list.append(table);
    box.append(list);
    panel.append(box);
  }

  // --- feature mapping
  panel.append(el('div', { class: 'rule' }));
  panel.append(el('div', { class: 'eyebrow', style: 'margin-bottom:10px' },
    'Features and their rules'));
  panel.append(el('p', { class: 'muted', style: 'font-size:14px' }, 'Open a feature to see what the sheet will do with it. '
    + 'A ticked rule counts. Change one that is wrong, or add one that is missing.'));

  const rest = askRest(brew, (i) => ruleId(brew, i));
  if (rest) panel.append(rest);
  brew.features.forEach((f, i) => panel.append(featureRow(brew, f, ruleId(brew, i), have, i)));
  panel.append(underFeatures(brew, { draw, redrawAt }));

  const row = el('div', { class: 'btnrow', style: 'margin-top:16px' });
  row.append(el('button', {
    class: 'act', onClick: () => saveAndClose(brew),
  }, brew._saved ? 'Save changes' : 'Save to library'));
  row.append(el('button', {
    class: 'act ghost', onClick: () => { dropStaged(brew); draw(); },
  }, 'Discard'));
  panel.append(row);

  panel.append(outputsBlock(brew));
  return panel;
}

/* ------------------------------------------------------------------ */
/* analysis: balance verdict + play guide                              */
/* ------------------------------------------------------------------ */

/** Cached per brew id so re-rendering does not re-run the simulator. Other rules have no answer yet. */
const analyses = new Map();
const analysisOf = (brew) => { const a = analyses.get(brew.id); return a?.of === fingerprint(brew) ? a : null; };

/**
 * Run the measurement: campaigns for this subclass and its SRD sibling, paired
 * ablations for each live effect, then the play guide. All of it in the
 * campaign the app measures in, and with as many dice as "Balance all" (judge.js),
 * so that both say the same.
 *
 * Deliberately NOT automatic. It runs hundreds of simulated campaigns, and
 * quietly burning that on every ingest would make the app feel broken.
 */
export async function analyse(rawBrew, { seeds: dice = null, autoBalance = false } = {}) {
  const { HOW_WRITTEN, idleIn, leftOut, score, SIBLING, tune, wordOf } = await import('../sim/tune.js');
  const seeds = dice || HOW_WRITTEN.seeds;
  const saved = rules().homebrew;
  // One of a class of the user's own: measured by the level of that class, as "Balance all" does it.
  let own = withOwn([{ brew: rawBrew }], saved, SIBLING)[0].own || null;
  const why = whyNoClass(rawBrew, SIBLING, own);
  if (why) {
    const say = rawBrew.class ? why : `Choose the class first. ${rawBrew._otherClass ? why : 'Without it nobody can play it.'}`;
    throw Object.assign(new Error(say), { said: true });
  }
  // Its level is that of all the subclasses there are: those beside it on the bench and in its book, and those saved.
  if (own) own = withOwn([{ brew: rawBrew }, ...itemsOfBench(), ...await itsBook(rawBrew)], saved, SIBLING)[0].own;
  const brew = acceptSuggestions(rawBrew);
  const { compendia, dataFile } = await import('../core/db.js');
  const { playFitted } = await import('../sim/fitted.js');
  const { buildGuide } = await import('../sim/playguide.js');
  const { theCampaign } = await import('../sim/judge.js');

  const campaign = await theCampaign(STANDARD);
  const c = await compendia('monsters', 'spells');
  const mechFile = await dataFile('spell-mechanics.json');
  const book = { spells: c.spells, mechanics: mechFile.mechanics, notCast: campaign.notCast?.spells };
  useSpells(book);
  // The same words as in "Balance all": what cannot be measured has no number here either.
  const cannot = whyNot(rawBrew, SIBLING, own, campaign);
  let sources = rules();
  sources.homebrew = [...saved.filter((h) => h.id !== brew.id), brew];
  if (own) sources = (await import('../sim/ownhero.js')).withClass(sources, own.cls);
  const base = {
    sources, monsters: c.monsters, spells: c.spells,
    mechanics: mechFile.mechanics, maxLevel: 20, campaign,
  };

  const mean = (runs, k) => runs.reduce((n, r) => n + r.metrics[k], 0) / runs.length;
  const measure = (subclassId, more = {}) => {
    const runs = Array.from({ length: seeds }, (_, s) => playFitted({
      classId: brew.class, subclassId, seed: s, ...base, ...more,
    }));
    return {
      stDpr: mean(runs, 'stDpr'), dpr: mean(runs, 'dpr'),
      fallRate: mean(runs, 'fallRate'), wipeRate: mean(runs, 'wipeRate'), cpa: mean(runs, 'cpa'),
      downRate: mean(runs, 'downRate'), hits: mean(runs, 'hits'), hurt: mean(runs, 'hurt'), helps: mean(runs, 'helps'), runs,
    };
  };

  const mine = measure(brew.id);
  const sibId = SIBLING[brew.class];
  let sibling = null;
  let sc = null;
  let left = leftOut(brew, sources, book, campaign);
  if (sibId && !cannot) {
    const sibM = measure(sibId, { sources: { ...sources, homebrew: [] } });
    const cls = sources.classes.find((x) => x.id === brew.class);
    sibling = {
      id: sibId,
      name: (cls?.subclasses || []).find((s) => s.id === sibId)?.name || sibId,
      metrics: sibM,
    };
    sc = score(mine, sibM);
  }
  let across = null;
  if (own && !cannot) {
    const { measureOwn } = await import('../sim/across.js');
    across = await measureOwn({ cls: own.cls, subs: own.subs, sub: brew, sources, monsters: c.monsters, spells: c.spells, mechanics: mechFile.mechanics, seeds, campaign });
    if (across.judging.judged && across.itself.hold !== 'alone') {
      sibling = { name: `the level of ${own.cls.name}`, metrics: across.level.a };
      sc = { composite: across.itself.composite, axes: across.itself.axes };
      left = across.itself.left;
    }
  }

  // Paired ablations, one per live effect, sharing seeds with the baseline.
  const ablations = [];
  for (const f of brew.features) {
    for (const eff of f.effects || []) {
      if (eff.type === 'narrative_only') continue;
      if (!['ac_formula', 'unarmed_strike', 'damage_rider', 'trigger',
        'ability_substitution', 'crit_range', 'action_option'].includes(eff.type)) continue;
      // With the effect on is what was measured above: the same seed is the same campaign.
      const off = Array.from({ length: seeds }, (_, s) => playFitted({
        classId: brew.class, subclassId: brew.id, seed: s, ...base,
        ablate: { brewId: brew.id, featureId: f.id, effectType: eff.type },
      }));
      const d = mine.runs.map((r, i) => r.metrics.dpr - off[i].metrics.dpr);
      const m = d.reduce((a, b) => a + b, 0) / d.length;
      const sd = Math.sqrt(d.reduce((a, b) => a + (b - m) ** 2, 0) / Math.max(1, d.length - 1));
      const se = sd / Math.sqrt(d.length);
      const ci = [m - 1.96 * se, m + 1.96 * se];
      ablations.push({
        label: `${brew.name}: ${f.name} (${eff.type})`,
        featureId: f.id, effectType: eff.type,
        dDpr: m, ciDpr: ci,
        detectable: !(ci[0] <= 0 && 0 <= ci[1]),
      });
    }
  }

  // Corpus behaviour vectors for "plays like".
  //
  // These are MEASURED - every corpus subclass run through full campaigns -
  // and cached on the server, because building them costs ~20s and the answer
  // only changes when the mapper does. The previous version scored an effect
  // COUNT proxy here, which returned the same neighbours for subclasses that
  // play nothing alike. If the cache is absent the guide omits the section
  // rather than falling back to a cheaper answer that reads just as confident.
  let corpus = null;
  try {
    const { loadVectors } = await import('../sim/vectors.js');
    corpus = await loadVectors();
  } catch { /* corpus optional */ }

  // Which of its features changed nothing, as "Balance all" asks it. A class of the user's own is asked as a whole (across.js).
  const idle = sc && !own ? await idleIn({ ...base, brew, runs: mine.runs }) : [];
  const seen = sc && { brew: rawBrew, campaign, own, result: { against: sibling.name, before: sc.composite, after: sc.composite, axes: sc.axes, own: across, band: HOW_WRITTEN.band, idle } };
  const thin = sc ? thinWords(seen) : '';
  const cautions = sc ? cautionsOf(seen) : [];
  const guide = buildGuide({
    brew, sources, monsters: c.monsters, spells: c.spells,
    mechanics: mechFile.mechanics, seeds, ablations, corpus, campaign,
    runs: mine.runs, siblingRuns: sibling?.metrics.runs, compared: Boolean(across?.judging.judged), cannot, thin: [thin, ...cautions].filter(Boolean).join(' '),
  });

  // --- auto-balance -----------------------------------------------------
  let changes = [];
  let balanced = null;
  let tuned = null;
  let again = '';
  let searched = false;
  const by = byOf(campaign);
  const word = sc && wordOf(sc.composite, left, HOW_WRITTEN.band);
  if (autoBalance && sc && !['level', 'atleast'].includes(word) && (!own || across.tune)) {
    const result = await tune({
      brew, sources, monsters: c.monsters, spells: c.spells,
      mechanics: mechFile.mechanics, ...HOW_WRITTEN, campaign, seeds, left,
      ...(own ? across.tune : { measured: { mine, sibling: sibling.metrics } }),
    });
    searched = true;
    changes = result.applied.map((a) => ({
      knob: a.knob, from: a.from, to: a.to, compositeAfter: a.compositeAfter,
      evidence: `composite ${(sc.composite * 100).toFixed(0)}% -> `
        + `${(a.compositeAfter * 100).toFixed(0)}%`,
    }));
    if (changes.length) { balanced = result.variant; tuned = { applied: result.applied, variant: result.variant, by }; }
    if (result.check) {
      const found = { before: sc.composite, after: result.finalScore.composite, applied: result.applied, check: result.check, by, band: HOW_WRITTEN.band };
      again = `Played again with other dice: ${offWords(result.check.before, left, HOW_WRITTEN.band)} before, ${offWords(result.check.after, left, HOW_WRITTEN.band)} after. ${isConfirmed(found)
        ? doubtsOf({ brew: rawBrew, result: found, campaign, own }).join(' ') : 'So the change did no good there, and it was the dice that made it look better. Your own numbers are the safer choice.'}`;
    }
  }

  // Beside the number of the fights, and no part of it.
  const talk = await talkScore(rawBrew, own).catch(() => null);

  const analysis = sc ? {
    talk: talk?.words || '',
    composite: sc.composite, axes: sc.axes, sibling,
    inBand: word === 'level', word, left, by, band: HOW_WRITTEN.band,
    cautions,
    changes, again, metricVersion: namedBy(by),
    metrics: { stDpr: mine.stDpr, fallRate: mine.fallRate },
    thin,
  } : null;

  return { cannot, brew, balanced, tuned, triedBalance: autoBalance, searched, of: fingerprint(rawBrew), analysis, across: across ? { ...across.words, judged: across.judging.judged, by } : null, talk, guide, ablations, seeds };
}

/* ------------------------------------------------------------------ */
/* outputs                                                             */
/* ------------------------------------------------------------------ */

function outputsBlock(rawBrew) {
  const brew = acceptSuggestions(rawBrew);
  const stats = mappingStats(brew);
  const wrap = el('div', { style: 'margin-top:18px' });
  wrap.append(el('div', { class: 'rule' }));
  wrap.append(el('div', { class: 'eyebrow', style: 'margin-bottom:8px' }, 'Outputs'));

  const lvlWrap = el('div', {
    style: 'display:flex;gap:9px;align-items:center;margin-bottom:10px',
  });
  lvlWrap.append(el('span', { class: 'eyebrow' }, 'Sheet level'));
  const lvlInput = el('input', {
    type: 'number', min: '1', max: '20', value: '10', style: 'width:74px', 'data-keep': `sheet-level:${brew.id}`,
  });
  lvlWrap.append(lvlInput);
  wrap.append(lvlWrap);

  // ---- balance + play guide -------------------------------------------
  const cached = analysisOf(rawBrew);
  const analysisRow = el('div', { class: 'btnrow', style: 'margin-bottom:12px' });
  const status = el('div', { class: 'mono muted', style: 'font-size:12px;margin-bottom:10px' });

  const runAnalysis = async (autoBalance) => {
    if (!stats.live) return toast('Nothing mapped to measure', 'bad');
    status.textContent = 'Running simulated campaigns to level 20...';
    analysisRow.querySelectorAll('button').forEach((b) => { b.disabled = true; });
    try {
      const t0 = performance.now();
      const res = await analyse(rawBrew, { autoBalance });
      analyses.set(brew.id, res);
      const secs = ((performance.now() - t0) / 1000).toFixed(1);
      toast(`Analysis complete in ${secs}s`, 'ok');
      draw();
    } catch (err) {
      const say = err.said ? err.message : `Analysis failed: ${err.message}`;
      if (!err.said) console.error('[homebrew] analysis failed', err);
      status.textContent = say;
      toast(say, 'bad');
      analysisRow.querySelectorAll('button').forEach((b) => { b.disabled = false; });
    }
    return null;
  };

  analysisRow.append(el('button', {
    class: 'act', 'data-at': `measure:${brew._uid}`, onClick: () => runAnalysis(false),
  }, cached ? 'Re-run analysis' : 'Measure balance & playstyle'));
  analysisRow.append(el('button', {
    class: 'act ghost', onClick: () => runAnalysis(true),
  }, 'Measure + auto-balance'));
  wrap.append(analysisRow);
  wrap.append(status);

  if (cached) wrap.append(analysisSummary(cached, rawBrew));

  const row = el('div', { class: 'btnrow' });

  row.append(el('button', {
    class: 'act', onClick: async (ev) => {
      // The page IS the product. Emitting one without the balance verdict and
      // play guide - and telling the user afterwards that they should have
      // pressed a different button first - hands them a worse artifact than
      // the one they asked for. Measure first if we have not already.
      let a = analysisOf(rawBrew);
      const btn = ev.currentTarget;
      if (!a) {
        const label = btn.textContent;
        btn.disabled = true;
        btn.textContent = 'Measuring...';
        toast('Running campaigns to measure this subclass...');
        try {
          // Measure only. Silently rewriting someone's subclass because they
          // clicked "download the page" would be a change they never asked
          // for; auto-balance stays an explicit choice.
          a = await analyse(rawBrew, { autoBalance: false });
          analyses.set(brew.id, a);
        } catch (err) {
          if (!err.said) console.error('[homebrew] analysis failed', err);
          toast(`Could not measure: ${err.message}. Emitting without it.`, 'warn');
        } finally {
          btn.disabled = false;
          btn.textContent = label;
        }
      }
      downloadHtml({
        brew: a?.balanced || brew,
        original: a?.balanced ? brew : null,
        analysis: a?.analysis || null,
        across: a?.across || null,
        guide: a?.guide || null,
        coverage: stats,
      });
      toast(a ? 'Page downloaded with balance report and play guide'
        : 'Page downloaded (measurement unavailable)', a ? 'ok' : 'warn');
      if (a) draw();
    },
  }, 'Subclass page (HTML)'));

  row.append(el('button', {
    class: 'act ghost', onClick: () => {
      const lvl = Math.max(1, Math.min(20, +lvlInput.value || 10));
      downloadSheet(brew, lvl, rules());
      toast(`Level ${lvl} sheet downloaded`, 'ok');
    },
  }, 'Character sheet (HTML)'));

  row.append(el('button', {
    class: 'act ghost', onClick: async () => {
      const lvl = Math.max(1, Math.min(20, +lvlInput.value || 10));
      try {
        const sheet = sheetJson(brew, lvl, rules());
        const res = await fetch(`${serverBase()}/api/pdf`, {
          method: 'POST', headers: { 'Content-Type': 'application/json', ...authHeaders() },
          body: JSON.stringify({ sheet }),
        });
        if (!res.ok) {
          // The server says it in words: which packages, and how to get them.
          const said = await res.json().catch(() => ({}));
          toast(said.error || `The PDF was not made (${res.status})`, 'bad');
          return;
        }
        saveFile(`${brew.id}-level-${lvl}.pdf`, await res.blob());
        toast(`Level ${lvl} sheet PDF downloaded`, 'ok');
      } catch (err) {
        toast(await noAnswer(`The PDF was not made: ${err.message}`), 'bad');
      }
    },
  }, 'Character sheet (PDF)'));

  row.append(el('button', {
    class: 'act ghost', onClick: () => {
      saveJson(`${brew.id || 'homebrew'}.json`, finished(rawBrew));
      toast('JSON downloaded', 'ok');
    },
  }, 'JSON'));

  wrap.append(row);

  if (!stats.live) {
    wrap.append(el('p', { class: 'mono', style: 'color:var(--warn);margin-top:9px' },
      'No live mechanics were mapped, so the sheet will show base-class values '
      + 'only and no balance verdict can be computed.'));
  }
  return wrap;
}

const VERDICT = { level: 'No large difference seen', atleast: 'At least level', over: 'Outside the band', under: 'Outside the band' };

/** Compact in-app view of what the measurement found. */
function analysisSummary(res, rawBrew) {
  const { analysis, guide, ablations, seeds } = res;
  const box = el('div', {
    style: 'background:var(--paper);padding:14px;border-left:4px solid var(--accent);'
         + 'border-radius:2px;margin-bottom:12px',
  });
  const pct = (v) => `${v >= 0 ? '+' : ''}${(v * 100).toFixed(0)}%`;

  if (analysis) {
    box.append(el('div', { style: 'display:flex;gap:9px;align-items:baseline;flex-wrap:wrap' },
      el('strong', {}, analysis.thin ? 'Too little was measured to say' : VERDICT[analysis.word]),
      el('span', { class: `chip ${analysis.inBand && !analysis.thin && !analysis.cautions.length ? 'ok' : 'warn'}` },
        `${analysis.composite < 0 ? '-' : '+'}${inPoints(analysis.composite, analysis.band)}%`),
      el('span', { class: 'muted', style: 'font-size:13px' },
        `against ${analysis.sibling?.name || 'the one of the rules'} · ${nameOf(analysis.by)}, with ${seeds} sets of dice`)));
    box.append(el('div', { class: 'mono muted', style: 'font-size:12px;margin-top:5px' },
      `damage ${pct(analysis.axes.dDmg)} · toughness ${pct(analysis.axes.dSurv)} · help for its friends ${pct(analysis.axes.dCtl)}`));
    for (const words of [analysis.thin, ...analysis.cautions]) if (words) box.append(el('p', { class: 'fine is-warn', style: 'margin:8px 0 0' }, words));
    if (leftWords(rawBrew, analysis.left)) {
      box.append(el('p', { class: 'fine hb-left', style: 'margin:8px 0 0' }, `${analysis.word === 'atleast'
        ? `At least level with ${analysis.sibling?.name || 'its sibling'}, and ${offWords(analysis.composite, [], analysis.band)} without what is not weighed. ` : ''}${leftWords(rawBrew, analysis.left)}`));
    }
    if (analysis.changes.length) {
      box.append(el('div', { class: 'eyebrow', style: 'margin-top:9px' }, 'Auto-balanced'));
      for (const c of analysis.changes) {
        box.append(el('div', { class: 'mono', style: 'font-size:12px' },
          `${c.knob}: ${c.from} → ${c.to}  (${c.evidence})`));
      }
      if (analysis.again) box.append(el('p', { class: 'fine hb-again', style: 'margin:8px 0 0' }, analysis.again));
      box.append(el('p', { class: 'muted', style: 'font-size:14px;margin:8px 0' },
        'These are not in use yet. Keeping them saves them for every hero who has it. Your own numbers stay beside them, so you can go back at any time.'),
      el('button', { class: 'act small', onClick: () => keepVersion(rawBrew, res) }, 'Keep this version'));
    } else if (res.triedBalance && analysis.word === 'atleast') {
      box.append(el('p', { class: 'muted', style: 'font-size:14px;margin-top:8px' }, 'So no number was made stronger: it could be making up for just that.'));
    } else if (res.triedBalance && (analysis.inBand || res.searched)) {      // else what is said below tells why none was tried
      box.append(el('p', { class: 'muted', style: 'font-size:14px;margin-top:8px' }, analysis.inBand
        ? (analysis.thin || analysis.cautions.length ? 'No number was changed.' : 'No large difference was seen, so no number was changed.') : 'No change of a number brought it closer, so none was changed.'));
    }
  } else if (res.cannot) {
    box.append(el('strong', {}, 'Cannot be measured'), el('p', { class: 'fine', style: 'margin:8px 0 0' }, res.cannot));
  } else if (!res.across) {
    box.append(el('p', { class: 'muted' },
      'The rules have no subclass of this class, so there is nothing to compare it with.'));
  }

  // What is said of one of a class of the user's own: beside which class, and what no fight shows.
  if (res.across) {
    const { line, parts, why } = res.across;
    [line, ...parts, ...notJudgedWords(res.across)].forEach((words) => box.append(el('p', { class: 'fine hb-across', style: 'margin:8px 0 0' }, words)));
    box.append(el('details', { 'data-keep': `across:${rawBrew.id}` }, el('summary', {}, 'Why this class'), why.map((words) => el('p', { class: 'fine' }, words))));
  }

  box.append(...talkLines(res.talk));
  box.append(howGoodFold(STANDARD, `how-good:${rawBrew.id}`));

  const det = ablations.filter((a) => a.detectable);
  box.append(el('div', { class: 'eyebrow', style: 'margin-top:10px' },
    `Feature value — ${det.length} of ${ablations.length} measurable`));
  for (const a of det.slice(0, 4)) {
    box.append(el('div', { class: 'mono', style: 'font-size:12px' },
      `${a.label.split(':').slice(1).join(':').trim()}: ${a.dDpr >= 0 ? '+' : ''}`
      + `${a.dDpr.toFixed(2)} DPA [${a.ciDpr[0].toFixed(2)}, ${a.ciDpr[1].toFixed(2)}]`));
  }

  if (guide) {
    box.append(el('div', { class: 'eyebrow', style: 'margin-top:10px' },
      `Play guide — ${guide.combat.length} combat, ${guide.roleplay.length} roleplay,`
      + ` ${guide.comparative.length} comparative`));
    for (const i of [...guide.combat, ...guide.comparative].slice(0, 3)) {
      box.append(el('div', { style: 'font-size:13px;margin-top:3px' },
        el('strong', {}, `${i.headline} `),
        el('span', { class: 'chip' }, i.basis)));
    }
    if (guide.limits?.length) {
      box.append(el('div', { class: 'mono', style: 'font-size:11px;color:var(--warn);margin-top:7px' },
        guide.limits.join(' · ')));
    }
  }
  return box;
}

const wordsOf = (n, one, many) => `${n} ${n === 1 ? one : many}`;

/** The rules of one feature, trait or benefit: each in words, and the form for one being written. `of` is { brew, at } where a model may be asked. */
function rulesPart(f, id, have, of = null) {
  f.suggestions ||= [];
  const body = of ? proposals(of.brew, f, id, have) : [];
  if (!f.suggestions.length) {
    body.push(el('p', { class: 'muted', style: 'font-size:14px' },
      'No mechanics found. This is on the sheet as text, and you play it from that text.'));
  }
  f.suggestions.forEach((s, i) => body.push(s.form
    ? ruleForm(s.form, { id: `${id}:${i}`, have,
      done: (effect) => {
        s.was ||= { effect: s.effect, on: isOn(s) };
        Object.assign(s, { effect, on: true, form: null });
        redrawAt(`rule:${id}:${i}:change`);
      },
      cancel: () => { s.form = null; redrawAt(`rule:${id}:${i}:change`); } })
    : ruleRow(s, `rule:${id}:${i}`, have, f), ...(of ? doubts(of.brew, f, i, id, ruleLine(s.effect, have)) : [])));

  if (f.adding?.effect) {
    body.push(ruleForm(f.adding, { id: `${id}:new`, have, isNew: true,
      done: (effect) => {
        f.suggestions.push({ effect, confidence: 1, evidence: '', own: true, on: true, added: true });
        f.adding = null;
        redrawAt(`rule:${id}:${f.suggestions.length - 1}:change`);
      },
      cancel: () => { f.adding = null; redrawAt(`rule:${id}:add`); } }));
  } else if (f.adding) {
    body.push(kindPicker((type) => {
      f.adding = type ? begin(type, f, have) : null;
      if (type) intoForm(`${id}:new`); else redrawAt(`rule:${id}:add`);
    }));
  } else {
    body.push(el('div', { class: 'btnrow', style: 'margin:8px 0' }, el('button', {
      type: 'button', class: 'act ghost small', 'data-at': `rule:${id}:add`, 'aria-label': `Add a rule to ${f.name || 'it'}`,
      onClick: () => {
        f.adding = {};
        draw();
        container.querySelector('.rule-kinds button')?.focus();
      },
    }, 'Add a rule')));
  }
  if (of) body.push(askFeature(of.brew, f, of.at, id));
  return body.filter(Boolean);
}

/** What the sheet makes of the words by itself, and the tick that leaves its buttons off when they were read wrong. */
function sheetPart(brew, f, made, id) {
  if (!made.cards.length) return made.remind?.when ? el('p', { class: 'fine' }, `The sheet reminds the player of it. When: ${made.remind.when}.`) : '';
  const on = f.cards !== false;
  return el('div', { class: 'hb-made' }, el('label', { class: 'rule-check' }, el('input', { type: 'checkbox', checked: on, 'data-keep': `cards:${id}`,
    onChange: (e) => { if (e.target.checked) delete f.cards; else f.cards = false; redrawAt(`cards:${id}`); } }), made.cards.length === 1 ? 'A button on the sheet, read from its words' : `${made.cards.length} buttons on the sheet, read from its words`),
  el('ul', {}, made.cards.slice(0, 12).map((c) => el('li', { class: on ? null : 'muted' }, c.join(' \u00b7 ')))), made.cards.length > 12 ? el('p', { class: 'fine' }, `And ${made.cards.length - 12} more.`) : '');
}

/** One feature: its rules, the form for one being written, and its words. */
function featureRow(brew, f, id, have, i) {
  const box = el('details', {
    class: 'hb-feature', 'data-keep': `feature:${id}`, open: Boolean(f._edit),
    style: 'border-bottom:1px solid var(--etch);padding:10px 0',
  });
  const sum = el('summary', { style: 'cursor:pointer' });
  sum.append(el('span', { class: 'lvl ghost', style: 'margin:0 8px 0 0' }, `L${f.level}`));
  sum.append(el('strong', {}, f.name || 'No name yet'));
  if (f._guess) sum.append(el('span', { class: 'chip warn', style: 'margin-left:8px' }, 'level guessed'));

  f.suggestions ||= [];
  const accepted = f.suggestions.filter((s) => isOn(s));
  // Help for friends is played in the test fights, and the sheet does nothing with it.
  const live = accepted.filter((s) => s.effect.type !== 'friend_help');
  const made = madeOf({ ...f, effects: accepted.map((s) => s.effect) }, brew.class);
  sum.append(el('span', {
    class: `chip ${live.length ? 'ok' : ''}`, style: 'margin-left:8px',
  }, live.length ? `${live.length} live` : accepted.length ? 'in the test fights only' : made.cards.length && f.cards !== false ? 'has a button' : made.remind?.when ? 'a reminder' : 'text only'));
  if (isChanged(f)) sum.append(el('span', { class: 'chip accent', style: 'margin-left:8px' }, 'changed'));
  sum.append(chipOf(f) || '');
  box.append(sum);

  const body = el('div', { class: 'hb-body' });
  body.append(wordsForm(brew, f, placeOf(f, keysOf(brew.features)[i]), { draw, redrawAt, i }));
  body.append(...rulesPart(f, id, have, { brew, at: i }));
  body.append(sheetPart(brew, f, made, id));

  if (!f._edit) body.append(el('div', { html: md(f.text || ''), style: 'font-size:14px;margin-top:8px' }));
  box.append(body);
  return box;
}

/** Draw, and put the focus where the person's own press led. */
function redrawAt(at) {
  draw();
  const to = [...container.querySelectorAll('[data-at], [data-keep]')].find((n) => n.dataset.at === at || n.dataset.keep === at);
  const fold = to?.closest('.hb-feature');
  if (fold) fold.open = true;
  to?.focus();
}

/** Draw, and put the focus on the first thing to fill in. */
function intoForm(id) {
  draw();
  // A kind with nothing to fill in has its buttons alone.
  ([...container.querySelectorAll('.rule-form [data-keep]')].find((n) => n.dataset.keep.startsWith(`rule:${id}:`)) || container.querySelector('.rule-form button'))?.focus();
}

/** One rule in words, with a tick to say whether it counts. */
function ruleRow(s, at, have, f) {
  const on = isOn(s);
  const words = ruleLine(s.effect, have);
  const known = EFFECT_TYPES[s.effect.type] && !(s.effect.type === 'choice' && s.effect.from !== 'expertise');
  const changed = s.was && !(same(s.was.effect, s.effect) && s.was.on === on);
  const small = (text, cls) => (text ? el('small', { class: cls }, text) : null);
  const button = (label, onClick, key) => el('button', {
    type: 'button', class: 'act ghost small', 'aria-label': `${label}: ${words}`, 'data-at': `${at}:${key}`, onClick,
  }, label);
  // A guess is switched off by its tick. A rule of one's own is removed, and can be put back until the save.
  const gone = s.own && !on;
  return el('div', { class: `rule-line${gone ? ' is-gone' : ''}` },
    s.own ? null : el('label', { class: 'rule-tick' }, el('input', {
      type: 'checkbox', checked: on, 'aria-label': words, 'data-keep': `${at}:on`,
      onChange: (e) => { s.on = e.target.checked; draw(); },
    })),
    el('div', { class: 'rule-say' },
      el('div', { class: 'rule-what' }, words),
      small(gone ? 'Removed when you save' : s.added ? 'Added by you' : s.guess || s.was ? 'Not what was guessed'
        : s.own ? 'Saved earlier' : `${Math.round(s.confidence * 100)}% sure · matched: "${String(s.evidence || '').slice(0, 90)}"`),
      ...effectProblems(s.effect, have.columns).map((p) => small(p.say, 'is-wrong')),
      small(idleWords(s.effect, have), 'is-idle'),
      small(on && unpaidWords(s.effect, f), 'is-idle'),
      s.clash ? el('div', { class: 'rule-clash' },
        el('p', {}, !s.clash.theirs ? 'Another screen took this rule out.'
          : `${on ? 'Another screen changed this rule too' : 'You took this rule out, and another screen changed it'}. There it is: ${ruleLine(s.clash.theirs, have)}`),
        el('div', { class: 'btnrow' },
          button(on ? 'Keep mine' : 'Take it out', () => { settle(s, true); redrawAt(`${at}:change`); }, 'mine'),
          button(s.clash.theirs ? 'Keep the other one' : 'Leave it out', () => { settle(s, false); redrawAt(`${at}:change`); }, 'theirs'))) : null,
      ...balancedNumbers({ features: [{ effects: [s.effect] }] }).map((n) => small(`Balanced: ${n.what} ${n.now}. Yours was ${n.own}`))),
    el('div', { class: 'btnrow' },
      known && !gone ? button('Change', () => {
        s.form = { effect: structuredClone(s.effect), typed: {}, before: s.effect };
        intoForm(at.slice(5));
      }, 'change') : null,
      changed ? button('Take back the change', () => { Object.assign(s, s.was, { was: null }); redrawAt(`${at}:change`); }, 'was')
        : s.guess && !gone ? button('Back to the guess', () => {
          s.was = { effect: s.effect, on };
          s.effect = s.guess;
          redrawAt(`${at}:change`);
        }, 'guess') : null,
      s.own ? button(gone ? 'Put back' : 'Remove', () => { s.on = !on; redrawAt(`${at}:own`); }, 'own') : null));
}

/* ------------------------------------------------------------------ */
/* saving                                                              */
/* ------------------------------------------------------------------ */

const inLibrary = (id) => (getState().homebrew || []).find((h) => h.id === id && !h._error) || null;
const subclassOf = (id) => { const h = inLibrary(id); return otherKindThere(h) ? null : h; };

/** Who has this subclass, by name. */
const followers = (id) => (getState().characters || [])
  .filter((c) => (c.classes || []).some((x) => x.subclass === id)).map((c) => c.name || 'A hero without a name');
function followWords(id) {
  const names = followers(id);
  if (!names.length) return '';
  const said = names.length > 4 ? `${names.slice(0, 3).join(', ')} and ${names.length - 3} more` : inWords(names);
  return ` ${said} ${names.length === 1 ? 'has' : 'have'} it, and the sheet follows.`;
}

/** A record of the library as it is now, on every screen of this app. */
function put(record) {
  const { homebrew } = getState();
  setState({ homebrew: homebrew.some((h) => h.id === record.id)
    ? homebrew.map((h) => (h.id === record.id ? record : h)) : [...homebrew, record] });
  recompute();
}

// A save with no answer is a lost one after this long. Pressed again it does nothing twice.
const WAIT = 8000;
/** Work on the record as it is now, and not on the copy this screen has shown for an hour. */
const changeNewest = (b, fn) => changeRecord('homebrew', b, fn, { wait: WAIT,
  read: async () => (await db.get('homebrew', b.id, { wait: WAIT })) ?? b });

/** The bench's work in the library: the record as it is there now. Throws when it is not; null when the library has another kind of thing under its id. */
async function stored(brew) {
  const known = brew._saved && inLibrary(brew.id);
  const first = known ? { made: false, record: known } : await db.add('homebrew', finished(brew), { wait: WAIT });
  // Saved on another screen a moment ago, as another kind: nothing of a subclass goes into it. Said here, and null.
  if (!first.made && otherKindThere(first.record)) { put(first.record); draw(); toast(takenWords(first.record), 'warn'); return null; }
  return first.made ? first.record : changeNewest(first.record, (now) => withPicture(mergedInto(now, brew), now));
}

/** Its picture is made beside the bench, so the bench never decides about it. */
const withPicture = ({ picture, ...record }, now) => (now.picture ? { ...record, picture: now.picture } : record);
async function keepPicture(b, picture) {
  try { put(await changeNewest(b, ({ picture: old, ...now }) => (picture ? { ...now, picture } : now))); return true; } catch (err) { toast(notSaved(err), 'bad'); return false; }
}

/** Is a rule being written in it? */
const isWriting = (f) => f.adding?.effect || changing(f) || (f.suggestions || []).some((s) => s.form);

/** Save what is on the bench. False when it was not saved, and then the bench still has it all. */
async function save(brew, word = null, from = brew) {
  if (brew._other) { toast(`${brew.name} is open as something else than a subclass. Save it there, or discard it.`, 'warn'); return false; }
  const there = !brew._saved && inLibrary(brew.id);
  const lack = missing(brew) || (otherKindThere(there) ? { say: takenWords(there), at: '.hb-name' } : null) || (brew._blank && inLibrary(brew.id) ? { say: `You have "${brew.name}" already. Give this one another name.`, at: '.hb-name' } : null);
  if (lack) {
    from._asked = true;
    if (lack.feature) lack.feature._edit = true;
    draw();
    toast(lack.say, 'warn');
    [...container.querySelectorAll('.hb-review')].find((n) => n.dataset.brew === from._uid)?.querySelector(lack.at)?.focus();
    return false;
  }
  const open = brew.features.find(isWriting);
  if (open) {
    toast(`A rule in "${open.name}" is not finished. Use it or cancel it first.`, 'warn');
    const form = container.querySelector('.rule-form');
    const fold = form?.closest('.hb-feature');
    if (fold) fold.open = true;
    form?.querySelector('input, select, textarea')?.focus();
    return false;
  }
  let record;
  try {
    record = await stored(brew);
    // Saved on another screen a moment ago, as another kind: nothing of a subclass goes into it.
    if (!record) return false;
  } catch (err) {
    if (err.again) from._insist = true;     // a second press keeps what stands here
    if (err.clashes) {
      // The work stays on the bench, beside what the other screen has.
      swapStaged(from, withClashes(brew, err.clashes));
      draw();
      const choose = container.querySelector('.rule-clash button');
      if (choose) { choose.closest('.hb-feature').open = true; choose.focus(); }
      toast(err.message, 'warn');
      return false;
    }
    if (!err.again) console.error('[homebrew] not saved', brew.id, err.detail || err);
    toast(err.again ? err.message : notSaved(err), err.again ? 'warn' : 'bad');
    return false;
  }
  put(record);
  if (hasKept(from)) { keptIsSaved(from); changedSince(record.id, brew._uid, asSaved(record, 'your homebrew')); }
  const stats = onTheSheet(record);
  toast((word || `Saved ${record.name}: ${stats.live}/${stats.features} features live.`)
    + (hasMore(record, brew) ? ` What another screen changed is in it too.${word ? ' Measure it again.' : ''}` : '') + followWords(record.id), 'ok');
  return true;
}

/** The same subclass on the bench, in a newer copy. */
function swapStaged(brew, next) {
  if (staged === brew) staged = next;
  else if (staged?.batch) staged.batch = staged.batch.map((b) => (b === brew ? next : b));
}

function dropStaged(brew) {
  if (staged === brew) staged = null;
  else if (staged?.batch) {
    staged.batch = staged.batch.filter((b) => b !== brew);
    if (!staged.batch.length) staged = null;
  }
}

const saveAndClose = (brew, from = brew, word = null) => saving(async () => {
  if (!(await save(from, word, brew))) return;
  dropStaged(brew);
  draw();
  // The panel that was pressed is gone. Its place in the library is where the work went.
  const row = [...container.querySelectorAll('.hb-row')].find((n) => n.dataset.brew === brew.id);
  row?.scrollIntoView({ block: 'center' });
  row?.querySelector('button')?.focus({ preventScroll: true });
}, 'save');

/** The numbers auto-balance found become the subclass's, with the author's beside them. */
function keepVersion(brew, res) {
  return saveAndClose(brew, withBalance(brew, res.tuned), `${brew.name} is saved with the balanced numbers.`);
}

/** The author's numbers again. One that another screen set by hand meanwhile is asked about. */
const goBack = (b) => saving(async () => {
  let record;
  const answers = new Map();
  while (!record) {
    try {
      // eslint-disable-next-line no-await-in-loop
      record = await changeNewest(b, (now) => goneBack(now, b, answers));
    } catch (err) {
      if (!err.asks) { toast(notSaved(err), 'bad'); return; }
      for (const q of err.asks) {
        answers.set(q.key, window.confirm(`${q.feature}: ${q.what} ${q.now}. Another screen set that by hand after the balance.\n\n`
          + `OK goes back to your ${q.own}. Cancel leaves it at ${q.now}.`));
      }
    }
  }
  const left = [...answers.values()].includes(false) ? ', but for what another screen set by hand' : '';
  // The same subclass open on the bench must not bring the balanced numbers back.
  if (staged?._saved && staged.id === b.id) staged = withOwnNumbers(staged);
  put(record);
  toast(`${b.name} has your own numbers again${left}.${followWords(b.id)}`, 'ok');
  draw();
}, 'back');

/* ------------------------------------------------------------------ */

function libraryPanel() {
  const { homebrew } = getState();
  const panel = el('div', { class: 'panel rivets' });
  panel.append(el('span', { class: 'lvl' }, 'Library'));
  panel.append(el('div', { class: 'hb-title' }, el('h3', {}, `Your homebrew (${homebrew.length})`),
    homebrew.length ? balanceButton('your homebrew', async () => itemsOfSaved()) : null));
  const old = oldNotice(homebrew, (ids) => itemsOfSaved().filter((x) => ids.includes(x.id)));
  if (old) panel.append(old);

  if (!homebrew.length) {
    panel.append(el('p', { class: 'muted' }, 'Nothing imported yet.'));
    return panel;
  }

  for (const b of homebrew) {
    const stats = onTheSheet(b);
    const moved = balancedNumbers(b);
    const row = el('div', { class: 'hb-row', 'data-brew': b.id });
    row.append(el('span', {
      class: 'chip', style: b.accent ? `background:${b.accent};color:#fff` : '',
    }, cap(b.kind || 'subclass')));
    const info = el('div', { class: 'hb-info' });
    info.append(el('div', {}, el('strong', {}, b.name || b.id), moved.length ? el('span', { class: `chip${isOldBalance(b, STANDARD) ? ' warn' : ''}`, style: 'margin-left:8px' }, isOldBalance(b, STANDARD) ? 'Changed by an older measure' : 'Numbers changed') : null));
    info.append(el('div', { class: 'mono muted', style: 'font-size:11px' },
      isOrigin(b) && !b._error ? originLine(b) : `${b.class ? classNamed(b.class) : 'class not known'} · ${stats.live}/${stats.features} features live · `
      + `${stats.reminds ? `${stats.reminds} with a reminder · ` : ''}${b.sourceFile || 'manual'}`));
    if (moved.length) {
      info.append(el('details', { class: 'hb-changes', 'data-keep': `balanced:${b.id}` },
        el('summary', {}, wordsOf(moved.length, 'number was changed', 'numbers were changed')),
        el('ul', {}, moved.map((n) => el('li', {}, `${n.feature}: ${n.what} ${n.now}. Yours was ${n.own}.`))),
        el('p', { class: 'muted' }, 'Going back changes these and nothing else. A number you set by hand after the balance stays as you set it.'),
        el('button', { class: 'act ghost small', onClick: () => goBack(b) }, 'Go back to your own numbers')));
    }
    row.append(info);
    row.append(el('button', {
      class: 'act ghost small', 'aria-label': `Edit ${b.name}`, disabled: Boolean(b._error) || !(b.features || isOrigin(b)),
      onClick: () => (isOrigin(b) ? stageOrigin(b.id, () => openOrigin(b)) : openSaved(b)),
    }, 'Edit'));
    const picture = pictureButton(b, draw);
    if (picture) row.append(picture);
    row.append(el('button', {
      class: 'act ghost small',
      onClick: () => exportBrew(b),
    }, 'Export'));
    row.append(el('button', {
      class: 'act ghost small',
      onClick: async () => {
        if (isOrigin(b) && !b._error) { leaving = b.id; draw(); container.querySelector('.hb-leave button')?.focus(); return; }
        if (!confirm(`Remove "${b.name}" from the library?`)) return;
        try { await db.del('homebrew', b.id); } catch (err) { toast(err.message, 'bad'); return; }
        if (staged?._saved && staged.id === b.id) staged = null;
        setState({ homebrew: getState().homebrew.filter((h) => h.id !== b.id) });
        forgetAsked(b);
        recompute();
        draw();
      },
    }, 'Remove'));
    const drawing = pictureBox(b, { redraw: () => { if (container?.isConnected) draw(); }, keep: (picture) => keepPicture(b, picture) });
    if (drawing) row.append(drawing);
    if (leaving === b.id) row.append(leaveBox(b));
    panel.append(row);
  }
  return panel;
}

/* ------------------------------------------------------------------ */
/* a species, a background, a feat                                     */
/* ------------------------------------------------------------------ */

/* The DM's own spells, for a class that lists one: read again with each review
   that is opened. Without them the review only says less. */
let ownSpells = [];
const readSpells = () => db.list('custom-spells').then((rows) => { ownSpells = rows.filter((r) => !r._error); if (origins.some((o) => o.kind === 'class')) later(); }, () => {});

/** Onto the bench, once: `from` is the row or the record it was opened from. */
function stageOrigin(from, make, focus = 'h3') {
  let o = origins.find((x) => x._from === from);
  if (!o) { o = { ...make(), _from: from }; origins = [...origins, o]; if (o.kind === 'class') readSpells(); }
  draw();
  const panel = panelOf(o);
  panel?.scrollIntoView({ block: 'start' });
  panel?.querySelector(focus)?.focus({ preventScroll: true });
}
const panelOf = (o) => [...container.querySelectorAll('.hb-origin')].find((n) => n.dataset.brew === o._uid);

/** A thing of a book, from its page (book-page.js): the saved one, which may have been changed since, or else the one of the book. */
async function openThing(doc, { kind, index, name, id }) {
  const url = `/library/extracted/${doc.document}/${kind === 'subclass' ? 'subclasses' : kind}.json`;
  if (kind === 'spell' || (kind === 'monster' && id)) {
    if (!id) { spellToMaker(doc.document, index, name); return; }
    const { openInWorld } = await import('../modes/dm/shared.js');
    const record = (await db.list(kind === 'spell' ? 'custom-spells' : 'custom-monsters')).find((r) => r.id === id);
    if (!record) toast('It is no longer in the library.', 'warn');
    else if (kind === 'spell') openInWorld('spells', { id, name: record.name, from: 'change' });
    else openInWorld('bestiary', record);
  } else if (id) {
    const now = inLibrary(id);
    if (!now) toast('It is no longer in your homebrew.', 'warn');
    else if (isOrigin(now)) stageOrigin(now.id, () => openOrigin(now));
    else openSaved(now);
  } else if (isOrigin({ kind })) {
    const rows = doc.other?.[kind] || [];
    const row = rows[index];
    await openRow(kind, url, index, doc.document, name, `p${row?.page} ${rows.slice(0, index).filter((x) => x.title === row?.title && x.page === row?.page).length}`);
  } else await ingestDropFile({ name, index, url, kind: kind === 'subclass' ? 'subclass' : 'content', contentKind: kind });
}

/** One of a PDF book, by its words there. */
async function openRow(kind, url, at, book, name, place) {
  // By what it is, and not by where it stands: after a new reading another one may stand there.
  const from = `${url} ${name} ${place}`;
  if (origins.some((o) => o._from === from)) { stageOrigin(from); return; }
  try {
    const res = await fetch(`${serverBase()}${url}`, { headers: authHeaders() });
    const row = res.ok ? theOne(await res.json(), at, name) : null;
    if (!row) throw new Error('it is no longer in that book. Drop the PDF again');
    const beside = kind === 'class' ? await besideClass(book, row) : {};
    stageOrigin(from, () => ({ ...readOrigin({ kind, name: row.title, _row: row, ...beside, _meta: { filename: `${book}.pdf` } }), _book: book }));
  } catch (err) { toast(`It could not be opened: ${err.message}`, 'bad'); }
}

/** What the same book has of this class elsewhere: the things to choose from, and the lowest level at which its subclasses give something. */
async function besideClass(book, row) {
  const read = async (file) => { try { return (await (await readFrom(`/library/extracted/${encodeURIComponent(book)}/${file}.json`)).json()) || []; } catch { return []; } };
  const listed = dropListing?.documents?.find((d) => d.document === book);
  const [options, subs] = await Promise.all([!listed || listed.other?.class_options ? read('class_options') : [], !listed || listed.subclasses?.length ? read('subclasses') : []]);
  const its = (x) => isThatClass(x.class, row);
  const levels = subs.filter(its).flatMap((s) => (s.features || []).filter((f) => !f.levelGuessed && f.level >= 1).map((f) => f.level));
  return { _options: options.filter(its).map((x) => ({ ...x, text: bookWords(x.text) })), _begins: levels.length ? Math.min(...levels) : null, _subs: subs.filter(its).length };
}

function originPanel(o) {
  const { compendium } = getState();
  const have = { ...whatItHas(acceptSuggestions({ ...o, class: null }), rules()), called: o.kind };
  const brew = o.kind === 'class' ? asClass(o) : null;
  const panel = originReview(o, { draw, redrawAt, lists: listsHere(), tools: toolsHere(compendium.equipment), spells: ownSpells,
    rules: (f, id, more) => rulesPart(f, id, { ...have, ...more }, brew && { brew, at: o.features.indexOf(f) }),
    save: () => saving(() => saveOrigin(o), 'save'),
    discard: () => {
      if (originTouched(o) && !window.confirm(`Leave "${o.name || `the new ${o.kind}`}" without saving?`)) return;
      origins = origins.filter((x) => x !== o);
      draw();
    } });
  // Nothing measures a class by itself, so it is not offered here.
  const rest = brew && askRest(brew, (i) => ruleId(brew, i), false);
  if (rest) panel.querySelector('h3 + p')?.after(rest);
  return panel;
}
/** A whole class of the bench as ask-rules.js reads one. Its features are those of the bench. */
const asClass = (o) => ({ ...o, class: null, columns: columnsOn(o), ownPools: o.pools.map((p) => p.name.trim()).filter(Boolean) });

/** The pages on the bench that name this class are for it now, as if they were read after it. */
function toItsClass(cls) {
  for (const b of onBench()) {
    if ((b.class && !isClassGuess(b)) || ![b._otherClass, b._named].some((n) => ownClassOf(n, getState().homebrew)?.id === cls.id)) continue;
    b.class = cls.id;
    b._was = { ...b._was, class: cls.id };
    if (!b.classSource) b._classSure = true;
    delete b._otherClass;
    delete b._named;
  }
}

/** Save one. When it was not saved, the review still has all of it. */
async function saveOrigin(o) {
  const lists = listsHere();
  const lack = originLacks(o, lists, getState().homebrew, bundledSubclasses(lists.classes));
  if (lack) {
    if (lack.part) lack.part._edit = true;
    draw();
    toast(lack.say, 'warn');
    panelOf(o)?.querySelector(lack.at)?.focus();
    return;
  }
  const open = o.features.find(isWriting);
  if (open) {
    toast(`A rule in "${open.name || 'one part'}" is not finished. Use it or cancel it first.`, 'warn');
    panelOf(o)?.querySelector('.rule-form :is(input, select, textarea)')?.focus();
    return;
  }
  const record = finishedOrigin(o, lists);
  // The time of a save is no change of it.
  const asIs = ({ updatedAt, picture, ...r }) => r;
  let kept;
  try {
    const first = o._saved ? null : await db.add('homebrew', record, { wait: WAIT });
    if (first?.made || (first && same(asIs(first.record), asIs(record)))) kept = first.record;
    else if (first) {
      put(first.record);
      draw();
      toast(takenWords(first.record), 'warn');
      panelOf(o)?.querySelector('.hb-name')?.focus();
      return;
    } else {
      kept = await changeNewest(o._saved, (now) => {
        if (!o._insist && !same(asIs(now), asIs(o._saved)) && !same(asIs(now), asIs(record))) {
          throw Object.assign(new Error(`Not saved yet: another screen changed "${now.name || o.name}" too. Save again to keep what stands here.`), { again: true });
        }
        return withPicture({ ...record, updatedAt: now.updatedAt }, now);
      });
    }
  } catch (err) {
    if (err.again) o._insist = true;
    else console.error('[homebrew] not saved', record.id, err.detail || err);
    toast(err.again ? err.message : notSaved(err), err.again ? 'warn' : 'bad');
    return;
  }
  put(kept);
  if (o.features) keptIsSaved(o);
  if (kept.kind === 'class') {
    toItsClass(kept);
  }
  if (typeof o._from === 'object') o._from.name = kept.name;
  origins = origins.filter((x) => x !== o);
  draw();
  toast(`${kept.name} is saved. Build has it under ${PICKED_AT[kept.kind]}.`, 'ok');
  const row = [...container.querySelectorAll('.hb-row')].find((n) => n.dataset.brew === kept.id);
  row?.scrollIntoView({ block: 'center' });
  row?.querySelector('button')?.focus({ preventScroll: true });
  // Its subclasses wait for a class, and for its main ability.
  if (kept.kind === 'class' && (!o._saved || (!mainAbilities(o._saved).length && mainAbilities(kept).length))) classSaved(kept, o._book);
}

/** Said before one goes: who has it, and what their sheets lose. */
function leaveBox(b) {
  const done = () => { leaving = null; draw(); };
  return el('div', { class: 'hb-leave', role: 'group', 'aria-label': `Remove ${b.name}` },
    el('p', {}, removeWords(b, getState().characters)),
    el('div', { class: 'btnrow' },
      el('button', { type: 'button', class: 'act small', onClick: async () => {
        try { await db.del('homebrew', b.id); } catch (err) { toast(err.message, 'bad'); return; }
        origins = origins.filter((o) => o._from !== b.id);
        setState({ homebrew: getState().homebrew.filter((h) => h.id !== b.id) });
        forgetAsked(b);
        recompute();
        done();
      } }, 'Remove'),
      el('button', { type: 'button', class: 'act ghost small', onClick: done }, 'Keep it')));
}

/* ------------------------------------------------------------------ */
/* monsters, items and spells of your own                              */
/* ------------------------------------------------------------------ */

let own = [];   // [{ store, rows }], only the kinds there are any of
let itemRules = null;   // { id, picking, form }: the item whose rules are open, and the rule being written

// An item has no pools, stances or tables of its own for a rule to lean on.
const ITEM_HAS = { thing: true, classPools: [], pools: [], toggles: [], unarmoured: new Set(), tables: [], tools: null,
  weapons: [], spells: new Set() };

/**
 * One change to an item's rules, `change(rules) -> rules`, made to the item as
 * it is NOW: another screen may have changed its words or its rules since this
 * list was drawn. All of the rules are kept or none, and the reason in words.
 * `what` names the change: the same one pressed twice is one press, another waits its turn.
 */
const changeItemRules = (row, what, change) => saving(async () => {
  const { custom, shadowed, ...stored } = row;
  let wrong = null;
  let record;
  try {
    record = await changeRecord('custom-items', { ...stored, id: shadowed || row.id }, (now) => {
      const made = setItemRules(now, change(now.effects || []));
      wrong = made.problems[0] || null;
      return made.record;
    }, { read: async () => (await db.get('custom-items', shadowed || row.id)) ?? { ...stored, id: shadowed || row.id } });
  } catch (err) { toast(notSaved(err), 'bad'); return; }
  if (wrong) { toast(wrong, 'bad'); return; }
  itemRules = { id: row.id };
  const { length } = record.effects || [];
  toast(`${row.name || row.id}: ${length ? countRules(length) : 'no rules now'}`, 'ok');
  await readOwn();
}, `rules:${row.id}:${what}`);
/** The list without one rule like this one. One that is gone already takes nothing else with it. */
const without = (rules, rule) => {
  const at = rules.findIndex((r) => same(r, rule));
  return at < 0 ? rules : rules.filter((_, i) => i !== at);
};
const countRules = (n) => `${n} rule${n === 1 ? '' : 's'}`;

/** The rules of one item of the DM's own, with the form the subclasses use, cut to what an item may have. */
function itemRulesBox(row) {
  const rules = row.effects || [];
  const box = el('div', { class: 'own-rules', role: 'group', 'aria-label': `Rules of ${row.name || row.id}` });
  box.append(el('p', { class: 'muted fine' }, rules.length
    ? 'These count while the thing is equipped and, if it asks for it, attuned to. A pack that holds it already keeps the rules it came with.'
    : 'It has no rules: the sheet shows its words and counts nothing. Add one for it to count while it is worn.'));
  rules.forEach((e) => box.append(el('div', { class: 'rule-line' }, el('span', {}, describeEffect(e)),
    el('button', { class: 'act ghost small', 'aria-label': `Remove the rule: ${describeEffect(e)}`,
      onClick: () => changeItemRules(row, `less ${JSON.stringify(e)}`, (now) => without(now, e)) }, 'Remove'))));
  if (itemRules.form) {
    box.append(ruleForm(itemRules.form, { id: `item:${row.id}`, have: ITEM_HAS, isNew: true,
      done: (effect) => changeItemRules(row, 'more', (now) => [...now, effect]),
      cancel: () => { itemRules = { id: row.id }; draw(); } }));
  } else if (itemRules.picking) {
    box.append(kindPicker((type) => {
      itemRules = type ? { id: row.id, form: begin(type, { name: row.name || row.id }, ITEM_HAS) } : { id: row.id };
      draw();
    }, ITEM_RULE_KINDS));
  } else {
    box.append(el('button', { class: 'act small', onClick: () => { itemRules = { id: row.id, picking: true }; draw(); } }, 'Add a rule'));
  }
  return box;
}

/** `show` draws it: at once for who asked, and for what comes by itself when no button is down. */
async function readOwn(show = draw) {
  const lists = await Promise.all(Object.entries(CUSTOM_KINDS).map(async ([store, name]) => {
    // The big rules file is read only when there is something to put beside it.
    if (!(await db.list(store).catch(() => [])).length) return null;
    return { store, rows: (await compendiumWithCustom(name)).filter((r) => r.custom) };
  }));
  own = lists.filter(Boolean);
  show();
}

const lineOf = (store, r) => (r._error ? 'Its file is damaged' : {
  'custom-monsters': `Challenge ${r.cr ?? 'unknown'}`,
  'custom-items': r.rarity || 'Rarity unknown',
  'custom-spells': r.level === 0 ? 'Cantrip' : `Level ${r.level}`,
}[store]);

/** What still names this, by its id or, for a thing in a pack or a shop, by its name. */
async function usersOf(row) {
  const names = (v) => (typeof v === 'string' ? v === row.id || v === row.name
    : v && typeof v === 'object' && Object.values(v).some(names));
  const kinds = BACKUP_KINDS.filter((k) => !CUSTOM_KINDS[k]);
  const found = await Promise.all(kinds.map(async (kind) => (await db.list(kind)).filter(names)
    .map((r) => (r.name ? `${r.name} (${nounOf(kind)})` : `a ${nounOf(kind)}`))));
  return [...new Set(found.flat())];
}

async function removeOwn(store, row) {
  const name = row.name || row.id;
  let users;
  try { users = await usersOf(row); } catch (err) { toast(err.message, 'bad'); return; }
  const more = users.length > 8 ? ` and ${users.length - 8} more` : '';
  if (!window.confirm(`Remove "${name}" for good?${users.length
    ? `\n\nStill in use by ${users.slice(0, 8).join(', ')}${more}. They keep the name and lose the rules behind it.${
    row.dmOnly ? ' The players do not know this name. Once it is gone, they can read it there.' : ''}` : ''}`)) return;
  await db.del(store, row.shadowed || row.id);
  toast(`${name} removed`, 'ok');
  await readOwn();
}

function ownPanel() {
  const panel = el('div', { class: 'panel rivets' }, el('span', { class: 'lvl' }, 'Library'),
    el('h3', {}, 'Your monsters, items and spells'));
  for (const { store, rows } of own) {
    const list = el('details', { 'data-keep': store }, el('summary', {}, countOf(store, rows.length)));
    for (const r of [...rows].sort((a, b) => (a.name || a.id).localeCompare(b.name || b.id))) {
      const name = r.name || r.id;
      list.append(el('div', { class: 'own-row', style: 'display:flex;gap:12px;align-items:center;padding:8px 0;border-bottom:1px solid var(--etch)' },
        el('div', { style: 'flex:1' }, el('strong', {}, name), el('div', { class: 'mono muted', style: 'font-size:11px' }, lineOf(store, r))),
        store === 'custom-items' && !r._error ? el('button', { class: 'act ghost small', 'aria-label': `Rules of ${name}`,
          'aria-expanded': String(itemRules?.id === r.id),
          onClick: () => { itemRules = itemRules?.id === r.id ? null : { id: r.id }; draw(); } },
        (r.effects || []).length ? `Rules (${r.effects.length})` : 'Rules') : null,
        store === 'custom-spells' && !r._error ? el('button', { class: 'act ghost small', 'aria-label': `Change ${name}`,
          onClick: () => import('../modes/dm/shared.js').then((s) => s.openInWorld('spells', { id: r.shadowed || r.id, name, from: 'change' }), () => toast('That screen did not open. Try again.', 'bad')) }, 'Change') : null,
        el('button', { class: 'act ghost small', 'aria-label': `Remove ${name}`, onClick: () => removeOwn(store, r) }, 'Remove')));
      if (store === 'custom-items' && itemRules?.id === r.id) list.append(itemRulesBox(r));
    }
    panel.append(list);
  }
  return panel;
}

/** Open a subclass of the library on the bench. */
function openSaved(b) {
  if (!(staged?._saved && staged.id === b.id)) {
    if (staged && (anyChange(staged) || staged.features.some(isWriting))
      && !window.confirm(`Leave "${staged.batch ? 'the imported pages' : staged.name}" without saving?`)) return;
    staged = reopen(b);
    draw();
  }
  container.querySelector('.hb-review')?.scrollIntoView({ block: 'start' });
  container.querySelector('.hb-review summary')?.focus({ preventScroll: true });
}

function exportBrew(b) {
  saveJson(`${b.id}.json`, b);
  toast('Exported homebrew JSON');
}
