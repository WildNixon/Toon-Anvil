/**
 * The door for homebrew: a box to drop on, a button for files, one for a
 * folder, a field to paste in, and the way without any file at all.
 *
 * What came of each file stays on the screen in words, with what to do next,
 * until it is put away: a toast is gone in four seconds.
 */

import { el, getState, inWords, toast } from '../core/store.js';
import { authHeaders, serverBase } from '../core/db.js';
import { bookWords, CATEGORY_LABELS, followBook, nowReading, readAgain, SAY_ELSE, stopReading, uploadId, uploadPdf, verdictLine } from '../core/shelf.js';
import { ACCEPT, READS, insteadOf, readBrought } from './read-file.js';
import { contentRow } from './correct.js';
import { CLASS_NAMES } from './reader.js';
import { ownClassOf } from './balance.js';
import { ORDER } from './addall.js';
import { ORIGINS } from './origin.js';
import { scanSteps } from '../ui/scan-steps.js';
import { cap, classNamed } from '../core/store.js';

const MOST = 200;        // files of one drop
let reports = [];        // { id, name, busy, results, why, note, pdf, book }, newest first
let paste = null;        // { text, html }: the open field; html is what the clipboard had beside the words
let left = null;         // files that are not read here, in one sentence
let nextId = 1;
let asking = null;       // where "What is it?" is asked: the button that was pressed

/** `app` is what the bench gives: { draw, stageAll(brews), stateOf(brew), openBook(doc), openDeck(slug), blank(kind), saved(), bookRead(book), pagesRead(n),
 * openOrigin(x), originState(x) }. */
let app = null;
export function useDoor(hooks) { app = hooks; }

const howMany = (n, one, many) => `${n} ${n === 1 ? one : many}`;

/* ------------------------------------------------------------------ */
/* in                                                                  */
/* ------------------------------------------------------------------ */

/** Files, or things with a name and text(). Every one of them gets an answer. */
export async function bring(files, { folder = false, open = true } = {}) {
  const known = files.filter((f) => READS.test(f.name));
  const other = files.filter((f) => !READS.test(f.name));
  // A second press on a file that is on its way does not bring it again.
  const same = (a, b) => a && a.name === b.name && a.size !== undefined && a.size === b.size && a.lastModified === b.lastModified;
  const now = known.slice(0, MOST).filter((f) => !reports.some((r) => r.busy && same(r.file, f)));
  left = sayLeft(other, folder, Math.max(0, known.length - MOST));
  const rows = now.map((file) => ({ id: nextId++, name: file.name, busy: true, file }));
  // The same file again takes the place of its old answer.
  reports = [...rows, ...reports.filter((r) => r.busy || !rows.some((n) => n.name === r.name))];
  app.draw();
  const brews = [];
  for (const row of rows) {
    if (/\.pdf$/i.test(row.name) && row.file.arrayBuffer) {
      // eslint-disable-next-line no-await-in-loop
      await bringPdf(row);
    } else {
      // eslint-disable-next-line no-await-in-loop
      await readInto(row, async () => (row.file.arrayBuffer ? row.file.arrayBuffer() : row.file.text()));
      brews.push(...(row.results || []).filter((r) => r.brew).map((r) => r.brew));
    }
    delete row.file;
    app.draw();
  }
  if (brews.length && open) { app.stageAll(brews); app.pagesRead(brews.length); }
  return rows;
}

async function readInto(row, get) {
  try {
    Object.assign(row, await readBrought(row.name, await get()), { busy: false });
  } catch (err) {
    console.error('[homebrew] not read', row.name, err);
    Object.assign(row, { busy: false, results: [], why: `It could not be read: ${err.message}` });
  }
  return row;
}

function sayLeft(other, folder, tooMany) {
  const said = [];
  if (other.length && folder) said.push(`${howMany(other.length, 'other file', 'other files')} of the folder ${other.length === 1 ? 'was' : 'were'} left alone.`);
  else if (other.length) {
    said.push(`${inWords(other.slice(0, 4).map((f) => f.name))}${other.length > 4 ? ` and ${other.length - 4} more` : ''} cannot be read here. HTML, Markdown, text, JSON and PDF can.`);
    const hint = other.map((f) => insteadOf(f.name)).find(Boolean);
    if (hint) said.push(`${hint}.`);
  }
  if (tooMany > 0) said.push(`Only the first ${MOST} files were read. Bring the other ${tooMany} in a second go.`);
  return said.join(' ') || null;
}

/** How far a book is, on the row that is there already: a whole new screen each second would take the focus. */
function tellOn(row) {
  return (now) => {
    const was = row.now;
    row.now = { hash: was?.hash, ...now };
    if (now.hash && now.hash !== was?.hash) keepNote(row);
    if (was?.stage !== now.stage || Boolean(was?.hash) !== Boolean(row.now.hash)) { app.draw(); return; }
    const at = document.querySelector(`[data-on-its-way="${row.id}"]`);
    if (at) at.textContent = now.words;
  };
}

// The book on its way, for a page that is loaded anew meanwhile.
const NOTE = 'toonanvil.bookOnItsWay';
function keepNote(row) {
  try { if (row) localStorage.setItem(NOTE, JSON.stringify({ name: row.name, id: row.sent, hash: row.now?.hash || null })); else localStorage.removeItem(NOTE); } catch { /* private mode */ }
}

let looked = false;
/** The book this browser sent before the page was closed or loaded anew, if it is not done. */
async function pickUp() {
  if (looked) return;
  looked = true;
  let note = null;
  try { note = JSON.parse(localStorage.getItem(NOTE)); } catch { /* none, or not ours */ }
  if (!note?.name || reports.some((r) => r.busy)) return;
  const { status, reading } = await nowReading();
  if (!status) { looked = false; return; }
  const mine = (reading || []).find((r) => (note.hash ? r.hash === note.hash : r.upload === note.id));
  if (!mine && !note.hash) { keepNote(null); return; }        // closed while it was sent: nothing was kept
  const row = { id: nextId++, name: note.name, busy: true, sent: note.id, now: { stage: 'reading', words: 'Reading it.', hash: mine?.hash || note.hash } };
  reports = [row, ...reports];
  app.draw();
  await foundInPdf(row, await followBook({ hash: row.now.hash }, tellOn(row)));
  app.draw();
}

async function bringPdf(row) {
  row.sent = uploadId();
  keepNote(row);
  app.draw();
  await foundInPdf(row, await uploadPdf(row.file, null, tellOn(row), row.sent));
}

/** What the server found in a PDF. It says it itself; an older one is asked for its list. */
async function foundInPdf(row, res) {
  // With the app gone in the middle of a reading, the next visit asks for the book again.
  if (res.status || !row.now?.hash) keepNote(null);
  row.busy = false;
  row.results = [];
  row.pdf = res;
  if (res.status !== 200) { row.why = verdictLine(res); row.fix = res.fix; return; }
  const doc = res.document || res.slug;
  if (!Array.isArray(res.subclasses)) {
    try {
      const list = await (await fetch(`${serverBase()}/api/library`, { headers: authHeaders() })).json();
      const book = (list.documents || []).find((d) => d.document === doc);
      res.subclasses = (book?.subclasses || []).map((s, index) => ({ ...s, index, url: `/library/extracted/${doc}/subclasses.json` }));
      res.kinds = Object.entries(book?.other || {}).map(([kind, rows]) => ({ kind, count: rows.length })).filter((k) => k.count);
    } catch { res.subclasses = []; }
  }
  row.book = doc;
  row.say = res.say || verdictLine(res);
  // The very same file, brought under a new name.
  if (res.alreadyKnown && res.name && res.name !== row.name && !res.sameAs) row.say = `This is the same file as "${res.name}", which is here already. It was not filed a second time. ${row.say}`;
  app.saved();
  // A book that was on the shelf already is no news, and nobody is asked about it again.
  if (!res.alreadyKnown && res.subclasses.length) {
    app.bookRead({ document: doc, subclasses: res.subclasses,
      found: { subclasses: res.subclasses.length, ...Object.fromEntries((res.kinds || []).map((k) => [k.kind, k.count])) } });
  }
}

/** One subclass of a book, on the bench. */
async function openFromBook(row, s) {
  if (row.opening) return;
  row.opening = s.id || s.index;
  app.draw();
  try {
    const res = await fetch(`${serverBase()}${s.url}`, { headers: authHeaders() });
    const list = await res.json().catch(() => null);
    if (!res.ok || !Array.isArray(list)) throw new Error(list?.error || `the server answered ${res.status}`);
    const rec = (!s.id || list[s.index]?.id === s.id ? list[s.index] : null) || list.find((x) => x.id === s.id);
    if (!rec) throw new Error('it is no longer in that book. Drop the PDF again');
    app.stageAll([fromBook(rec, { file: row.name, scanned: row.pdf?.scanned })]);
  } catch (err) {
    toast(`${s.name} could not be opened: ${err.message}`, 'bad');
  }
  row.opening = null;
  app.draw();
}

export { bookWords };

/** A record the splitter wrote, with its text as the sheet shows it. */
export function fromBook(rec, { file = null, scanned = 0 } = {}) {
  const own = rec.class && !CLASS_NAMES.includes(rec.class) ? ownClassOf(rec.class, getState().homebrew) : null;
  // A class of the book's own, such as an artificer, is none that Build knows. The person hears its name and chooses.
  const other = rec.class && !own && !CLASS_NAMES.includes(rec.class);
  return { ...rec, sourceFile: rec.sourceFile || file, kind: 'subclass', _classSure: rec.classSource ? ['said', 'chapter'].includes(rec.classSource) : Boolean(rec.class),
    ...(own ? { class: own.id } : {}),
    ...(other ? { class: null, _otherClass: rec.class.replace(/\b[a-z]/g, (c) => c.toUpperCase()) } : {}),
    ...(scanned ? { _scanned: true } : {}),
    features: (rec.features || []).map(({ levelGuessed, ...f }) => ({ ...f, text: bookWords(f.text), ...(levelGuessed ? { _guess: true } : {}) })) };
}

/* ------------------------------------------------------------------ */
/* the panel                                                           */
/* ------------------------------------------------------------------ */

/** A folder as it is dropped: its files, without what hides and what a saved page keeps beside it. */
async function filesIn(entries) {
  const out = [];
  const walk = async (entry, deep) => {
    if (out.length > 4000 || deep > 8 || entry.name.startsWith('.')) return;
    if (entry.isFile) { out.push(await new Promise((ok, no) => { entry.file(ok, no); })); return; }
    if (/[_-](files|Dateien|fichiers|archivos)$/i.test(entry.name)) return;
    const reader = entry.createReader();
    for (;;) {
      // eslint-disable-next-line no-await-in-loop
      const some = await new Promise((ok, no) => { reader.readEntries(ok, no); });
      if (!some.length) return;
      // eslint-disable-next-line no-await-in-loop
      for (const e of some) await walk(e, deep + 1);
    }
  };
  for (const e of entries) {
    // eslint-disable-next-line no-await-in-loop
    await walk(e, 0).catch(() => {});
  }
  return out;
}

const chosen = (files) => [...files].filter((f) => !/(^|\/)(\.|[^/]+[_-]files\/)/.test(f.webkitRelativePath || ''));

function choose(folder) {
  const input = el('input', { type: 'file', multiple: true, ...(folder ? {} : { accept: ACCEPT }) });
  if (folder) input.webkitdirectory = true;
  input.addEventListener('change', () => {
    input.remove();
    if (input.files.length) bring(folder ? chosen(input.files) : [...input.files], { folder });
  });
  // Some browsers forget a field that is on no page before the files are chosen.
  input.hidden = true;
  document.body.append(input);
  input.addEventListener('cancel', () => input.remove());
  input.click();
}

export function doorPanel(extra = []) {
  pickUp();
  const panel = el('div', { class: 'panel rivets accent hb-door' }, el('span', { class: 'lvl accent' }, 'Import'), el('h3', {}, 'Ingest a homebrew page'),
    el('p', { class: 'muted' }, 'Bring a subclass, a whole class, a species, a background, a feat, a monster, an item or a spell from anywhere: a saved web page, a Homebrewery or GM Binder file, notes in Markdown or text, JSON, or a PDF. '
      + 'You then see what was found, put right what is wrong, and save it.'));
  const drop = el('div', { class: 'empty hb-drop', role: 'button', tabindex: '0', 'aria-label': 'Drop homebrew pages or PDF books', onClick: () => choose(false),
    onKeydown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); choose(false); } } },
  el('strong', {}, 'Drop files or a folder here, or press to choose files'),
  el('small', {}, 'HTML, Markdown, text, JSON and PDF. As many as you like.'));
  drop.addEventListener('dragover', (e) => { e.preventDefault(); drop.classList.add('is-over'); });
  drop.addEventListener('dragleave', () => drop.classList.remove('is-over'));
  drop.addEventListener('drop', async (e) => {
    e.preventDefault();
    drop.classList.remove('is-over');
    const files = [...e.dataTransfer.files];
    const entries = [...(e.dataTransfer.items || [])].map((i) => i.webkitGetAsEntry?.()).filter(Boolean);
    if (entries.some((x) => x.isDirectory)) {
      const found = await filesIn(entries);
      if (found.length) bring(found, { folder: true }); else toast('There is no file in that folder', 'warn');
    } else if (files.length) bring(files);
    else {
      // Words dragged out of another window.
      const html = e.dataTransfer.getData('text/html');
      const text = e.dataTransfer.getData('text/plain');
      if (html || text) readPasted(html || text);
    }
  });
  panel.append(drop, el('div', { class: 'btnrow' },
    el('button', { type: 'button', class: 'act ghost', 'aria-expanded': String(Boolean(paste)), onClick: () => openPaste(!paste) }, 'Paste text'),
    'webkitdirectory' in HTMLInputElement.prototype ? el('button', { type: 'button', class: 'act ghost', onClick: () => choose(true) }, 'Choose a folder') : null,
    el('button', { type: 'button', class: 'act ghost', 'aria-expanded': String(asking === 'top'), onClick: () => ask('top') }, 'Start from nothing'), ...extra));
  if (asking === 'top') panel.append(whatIsIt());
  if (paste) panel.append(pasteBox());
  if (left) panel.append(el('div', { class: 'note warn hb-report', role: 'status' }, left));
  if (reports.length) panel.append(el('div', { class: 'hb-reports', role: 'status', 'aria-live': 'polite' }, reports.map(reportRow)));
  return panel;
}

function openPaste(on = true) {
  paste = on ? paste || { text: '', html: null } : null;
  app.draw();
  if (on) document.querySelector('.hb-paste textarea')?.focus();
}

function pasteBox() {
  const box = el('textarea', { rows: '8', id: 'hb-paste', 'data-keep': 'hb-paste', spellcheck: 'false', onInput: (e) => {
    paste.text = e.target.value;
    // Changed after the paste: then the words count, and not the page they came from.
    if (paste.html && paste.text !== paste.of) paste.html = null;
  } });
  box.value = paste.text;
  box.addEventListener('paste', (e) => {
    const html = e.clipboardData?.getData('text/html');
    if (!html || box.value.trim()) return;
    setTimeout(() => { if (paste) Object.assign(paste, { html, of: box.value, text: box.value }); });
  });
  return el('div', { class: 'hb-paste' }, el('label', { for: 'hb-paste' }, 'Copy the whole text of the subclass, class, monster, item or spell and paste it here. Headings and tables come along when you copy from a web page. HTML and Markdown work too.'), box,
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act', onClick: () => {
      if (!paste.text.trim() && !paste.html) { toast('There is no text in the box yet', 'warn'); box.focus(); return; }
      readPasted(paste.html || paste.text);
    } }, 'Read it'), el('button', { type: 'button', class: 'act ghost', onClick: () => openPaste(false) }, 'Close')));
}

let pasting = false;
async function readPasted(content) {
  if (pasting) return;
  pasting = true;
  const row = { id: nextId++, name: '', busy: true };
  await readInto(row, async () => content);
  pasting = false;
  reports = [row, ...reports.filter((r) => r.name)];
  if (row.results.length) paste = null;      // read: the words are on the bench now
  app.draw();
  const brews = row.results.filter((r) => r.brew).map((r) => r.brew);
  if (brews.length) app.stageAll(brews);
}

/* ------------------------------------------------------------------ */
/* what came of it                                                     */
/* ------------------------------------------------------------------ */

const small = (label, onClick, extra = {}) => el('button', { type: 'button', class: 'act small', onClick, ...extra }, label);

function reportRow(r) {
  const name = r.name || 'What you pasted';
  const box = el('div', { class: 'hb-report', 'data-report': String(r.id) },
    el('div', { class: 'hb-report-head' }, el('strong', {}, name),
      r.busy ? null : el('button', { type: 'button', class: 'act ghost small', 'aria-label': `Put away the answer about ${name}`, onClick: () => { reports = reports.filter((x) => x !== r); app.draw(); } }, 'Put away')));
  if (r.busy) {
    if (!/\.pdf$/i.test(r.name)) { box.append(el('p', { class: 'muted' }, 'Reading.')); return box; }
    // Not read aloud each second: the change of a stage draws the row anew, and that is.
    box.append(el('p', { class: 'muted', 'aria-live': 'off', 'data-on-its-way': String(r.id) }, r.now?.words || (r.sent ? 'Sending it.' : 'Waiting for the file before it.')),
      el('p', { class: 'muted' }, r.now?.stage === 'reading'
        ? 'A big book takes a minute or two. You can leave this page: the reading goes on, and what was found is kept in the library.'
        : r.now?.stage === 'gone' ? 'If you closed it, start it again. This page then goes on by itself.'
          : 'You can go to another part of the app, but do not close or reload this window until the file is sent.'));
    const stop = r.now?.stop || (r.now?.hash && (async () => (await stopReading(r.now.hash)).stopped));
    if (stop && r.now?.stage !== 'gone') box.append(el('button', { type: 'button', class: 'act ghost small', 'aria-label': `Stop ${name}`, onClick: async (e) => { const at = e.target; at.disabled = true; if (await stop() === false) at.disabled = false; } }, 'Stop'));
    return box;
  }
  if (r.note) box.append(el('p', { class: 'is-warn' }, r.note));
  if (r.book) { box.append(...bookRows(r)); return box; }
  if (r.why) {
    box.append(el('p', {}, r.pdf ? r.why : `Nothing was found. ${r.why}`));
    if (r.fix?.length) box.append(el('ul', { class: 'mono' }, r.fix.map((line) => el('li', {}, line))));
    if (!r.pdf) box.append(byHand(r.id));
    return box;
  }
  const brews = r.results.filter((x) => x.brew);
  const rest = r.results.filter((x) => !x.brew);
  for (const { brew } of brews) {
    const state = app.stateOf(brew);
    box.append(el('div', { class: 'hb-found' }, el('span', { class: 'chip' }, 'Subclass'),
      el('span', { class: 'hb-info' }, `${brew.name}: ${brew.class ? classNamed(brew.class) : 'class not known'}, ${howMany(brew.features.length, 'feature', 'features')}. ${{ open: 'It is open below.', saved: 'It is in your library.' }[state] || 'It is not saved.'}`),
      state === 'open' ? small('Go to it', () => app.stageAll([brew]), { 'aria-label': `Go to ${brew.name}` })
        : state === 'saved' ? null : small('Open the review', () => app.stageAll([brew]), { 'aria-label': `Open the review of ${brew.name}` })));
  }
  const swap = (x, results) => { r.results = r.results.flatMap((y) => (y === x ? results : [y])); };
  for (const x of rest) {
    if (ORIGINS.includes(x.kind)) { box.append(originRow(x, name, swap)); continue; }
    box.append(contentRow(x, { draw: app.draw, saved: app.saved }));
  }
  return box;
}

function byHand(at) {
  return el('div', {}, el('div', { class: 'btnrow' }, small('Paste the text', () => openPaste()),
    small('Write it by hand', () => ask(at), { class: 'act ghost small', 'aria-expanded': String(asking === at) })),
  asking === at ? whatIsIt() : null);
}

/** Before writing by hand: which of the five. */
function ask(at) {
  asking = asking === at ? null : at;
  app.draw();
  document.querySelector('.hb-what button')?.focus();
}
function whatIsIt() {
  const pick = (kind, label) => small(label, () => { asking = null; app.blank(kind); }, { class: 'act ghost small' });
  return el('div', { class: 'hb-what', role: 'group', 'aria-label': 'What is it?' }, el('p', {}, 'What is it?'),
    el('div', { class: 'btnrow' }, pick('subclass', 'A subclass'), pick('species', 'A species'), pick('background', 'A background'), pick('feat', 'A feat'), pick('class', 'A whole class')));
}

/** A species, a background, a feat or a whole class: looked over in its own review. */
function originRow(x, name, swap) {
  const called = x.name || 'It';
  const state = app.originState(x);
  return el('div', { class: 'hb-found' }, el('span', { class: 'chip' }, cap(x.kind)),
    el('span', { class: 'hb-info' }, `${called} is a ${x.kind === 'class' ? 'whole class' : x.kind}. ${{ open: 'It is open below.', saved: 'It is in your library.' }[state] || 'Look it over before it is saved.'}`),
    state === 'saved' ? null : small(state ? 'Go to it' : 'Open the review', () => app.openOrigin(x), { 'aria-label': state ? `Go to ${called}` : `Open the review of ${called}` }),
    !state && x._part ? small('It is a subclass', () => app.readAs(x._part, 'subclass', (results) => { swap(x, results); app.stageAll(results.filter((y) => y.brew).map((y) => y.brew)); }), { class: 'act ghost small', 'aria-label': `Read ${x.name || name} as a subclass` }) : null);
}

const KINDS = { subclasses: ['subclass', 'subclasses'], monster: ['monster', 'monsters'], magic_item: ['magic item', 'magic items'], spell: ['spell', 'spells'], feat: ['feat', 'feats'], species: ['species', 'species'],
  background: ['background', 'backgrounds'], equipment: ['list of gear', 'lists of gear'], class: ['class', 'classes'], class_options: ['class option', 'class options'], rule: ['rule of its own', 'rules of its own'], mechanic: ['rule', 'rules'], unclassified: ['other part', 'other parts'], sections: ['section', 'sections'] };
/** { magic_item: 1, monster: 3 } -> "1 magic item and 3 monsters" */
export const kindWords = (counts) => inWords(Object.entries(counts || {}).filter(([, n]) => n > 0).map(([k, n]) => howMany(n, ...(KINDS[k] || [k.replace(/_/g, ' '), k.replace(/_/g, ' ')]))));

function bookRows(r) {
  const { pdf } = r;
  // What to do about a book without letters is said by the card, and not twice.
  const out = [el('p', {}, pdf.why === 'scan' && pdf.hash ? 'It is in your library, and nothing could be read from it yet.' : r.say)];
  // The sentence above says it already, but for a scan whose letters a program read, and an adventure with maps.
  if (pdf.scanned && !/only pictures|is a picture/.test(r.say || '')) out.push(el('p', { class: 'is-warn' }, `${howMany(pdf.scanned, 'page is', 'pages are')} only pictures, and could not be read.`));
  // In a copy that the app made of pictures, what is left of them are drawings.
  if (pdf.hash && !pdf.wordsOf && (pdf.why === 'scan' || pdf.scanned)) {
    out.push(scanSteps({ hash: pdf.hash, scanned: pdf.scanned, whole: pdf.why === 'scan', byHand: pdf.why === 'scan', found: async (copy) => { await foundInPdf(r, { status: 200, ...copy }); app.draw(); } }));
  }
  const subs = pdf.subclasses || [];
  if ((subs.length || (pdf.kinds || []).some((k) => k.count && ORDER.includes(k.kind))) && r.book && !SAY_ELSE[pdf.why]) out.push(el('div', { class: 'btnrow' }, app.addAllButton(r.book)), ...app.addedRows(r.book));
  for (const s of subs.slice(0, r.all ? 500 : 12)) {
    const n = Array.isArray(s.features) ? s.features.length : s.features;
    out.push(el('div', { class: 'hb-found' }, el('span', { class: 'chip' }, 'Subclass'),
      el('span', { class: 'hb-info' }, `${s.name}: ${s.class ? classNamed(s.class) : 'class not known'}, ${howMany(n, 'feature', 'features')}${s.levels?.length ? ` at level ${inWords([...new Set(s.levels)].map(String))}` : ''}.`),
      small(r.opening === (s.id || s.index) ? 'Opening...' : 'Open the review', () => openFromBook(r, s), { 'aria-label': `Open the review of ${s.name}`, disabled: Boolean(r.opening) })));
  }
  if (subs.length > 12 && !r.all) out.push(small(`Show all ${subs.length}`, () => { r.all = true; app.draw(); }, { class: 'act ghost small' }));
  const kinds = (pdf.kinds || []).filter((k) => k.count);
  if (kinds.length) {
    out.push(el('div', { class: 'hb-found' }, el('span', { class: 'hb-info' }, `Also in it: ${kindWords(Object.fromEntries(kinds.map((k) => [k.kind, k.count])))}.`),
      small('Show them in the library', () => app.openBook(r.book), { class: 'act ghost small' })));
  }
  const [answer, as] = SAY_ELSE[pdf.why] || [];
  if (answer && pdf.hash) {
    out.push(el('div', { class: 'btnrow' }, small(r.busyAs ? 'Reading it...' : answer, async () => {
      r.busyAs = true;
      app.draw();
      const res = await readAgain(pdf.hash, as);
      r.busyAs = false;
      if (res.status === 200) await foundInPdf(r, res); else toast(res.error || 'It could not be read. Try it again.', 'warn');
      app.draw();
    }, { disabled: Boolean(r.busyAs) }), pdf.sameAs ? small('Show the one that is here', () => app.openBook(pdf.sameAs.document), { class: 'act ghost small' }) : null));
    return out;
  }
  if (!subs.length && !kinds.length && pdf.why !== 'unfinished') out.push(byHand(r.id));
  if (pdf.adventure) {
    out.push(el('div', { class: 'hb-found' }, el('span', { class: 'hb-info' }, 'It is an adventure. Its pages, people, monsters and items come in after you have looked them over.'),
      small('Open this adventure', async () => (await import('../modes/dm/shared.js')).openAdventure(pdf.document || pdf.slug, pdf.name))));
  } else if (pdf.places) {
    out.push(el('div', { class: 'hb-found' }, el('span', { class: 'hb-info' }, `${pdf.places.mostly ? 'It is a book of places.' : 'Some of its chapters tell of places.'} They come into a campaign after you have looked them over.`),
      small('Open the places', async () => (await import('../modes/dm/shared.js')).openAdventure(pdf.document || pdf.slug, pdf.name))));
  } else if (pdf.category === 'adventures') {
    out.push(el('div', { class: 'hb-found' }, el('span', { class: 'hb-info' }, 'It is filed under Adventures.'),
      small('Open in the Deck', () => app.openDeck(pdf.slug), { class: 'act ghost small' })));
  } else if (pdf.category === 'settings') {
    out.push(el('div', { class: 'hb-found' }, el('span', { class: 'hb-info' }, `Filed under ${CATEGORY_LABELS[pdf.category]}.`),
      small('Open in the Deck', () => app.openDeck(pdf.slug), { class: 'act ghost small' })));
  }
  return out;
}
