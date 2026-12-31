/**
 * What to do next with a PDF whose pages are only pictures: a card that stands
 * where the refusal is said, in the Workshop, on "Bring in" and in the library.
 *
 *   scanSteps({ hash, scanned, whole, found, byHand })
 *
 * The first step is a button wherever this computer can read the pictures by
 * itself (tools/page_words.py). It says how far it is, and can be stopped. The
 * copy with the words is a book of its own, and `found(copy)` gets what came of it.
 */

import { authHeaders, ownComputer, serverBase } from '../core/db.js';
import { el } from '../core/store.js';
import { noAnswer, stopReading } from '../core/shelf.js';

const books = new Map();        // hash -> { now, opts, asking, polling }
const LOOK_MS = 1200;
const OLD_MS = 3000;           // an answer older than this is asked for again when the card is drawn
export const INSTALL_PAGE = 'https://tesseract-ocr.github.io/tessdoc/Installation.html';

async function ask(hash, opts = {}, more = '') {
  try {
    const res = await fetch(`${serverBase()}/api/shelf/words${hash ? `/${encodeURIComponent(hash)}${more}` : ''}`, { ...opts, headers: { 'Content-Type': 'application/json', ...authHeaders() } });
    return { status: res.status, ...await res.json().catch(() => ({})) };
  } catch { return { status: 0, error: await noAnswer() }; }
}

function repaint(hash) {
  for (const old of document.querySelectorAll('[data-scan]')) {
    if (old.dataset.scan !== hash) continue;
    const had = old.contains(document.activeElement) ? document.activeElement.dataset.keep : null;
    const next = card(hash);
    old.replaceWith(next);
    if (had) (next.querySelector(`[data-keep="${had}"]`) || next.querySelector('button'))?.focus({ preventScroll: true });
  }
}

async function look(hash, more = '') {
  const book = books.get(hash);
  if (book.asking) return;
  book.asking = true;
  const got = await ask(hash, {}, more);
  book.asking = false;
  book.at = Date.now();
  const was = JSON.stringify(book.now);
  // The app may be gone for a moment. What is known stays, and it is asked again.
  if (got.status || !book.now) book.now = got;
  if (JSON.stringify(book.now) !== was) repaint(hash);
  if (book.now.state === 'reading') follow(hash);
}

function follow(hash) {
  const book = books.get(hash);
  if (book.polling) return;
  book.polling = true;
  setTimeout(async () => {
    await look(hash);
    book.polling = false;
    if (book.now.state === 'reading') follow(hash);
    else if (book.now.state === 'done' && book.now.copy && book.begun) { book.begun = false; book.opts.found?.(book.now.copy); }
  }, LOOK_MS);
}

async function begin(hash) {
  const book = books.get(hash);
  book.begun = true;
  book.now = { ...book.now, state: 'reading', error: null, page: 0 };
  repaint(hash);
  const got = await ask('', { method: 'POST', body: JSON.stringify({ hash }) });
  if (got.status !== 200 && !got.busy) { book.begun = false; book.now = { ...book.now, state: 'failed', error: got.error || 'It could not be started. Try it again.' }; repaint(hash); return; }
  follow(hash);
}

const press = (words, keep, onClick, look_ = 'act small') => el('button', { type: 'button', class: look_, 'data-keep': `scan:${keep}`, onClick }, words);
const how = (now) => {
  const { system } = now;
  const page = el('a', { href: INSTALL_PAGE, target: '_blank', rel: 'noopener noreferrer' }, 'the Tesseract page');
  if (system === 'win32') return ['Install Tesseract, a free program that reads words in pictures. The installer for Windows is linked from ', page, '.'];
  const line = system === 'darwin' ? 'brew install tesseract' : 'sudo apt install tesseract-ocr';
  return ['Install Tesseract, a free program that reads words in pictures. In a terminal: ', el('code', {}, line), '. Other ways are on ', page, '.'];
};

function firstStep(hash, book) {
  const { now, opts } = book;
  const many = opts.whole ? 'the pages' : opts.scanned === 1 ? 'that page' : `those ${opts.scanned} pages`;
  if (!now) return [el('p', { role: 'status' }, 'Looking at what this computer can do...')];
  if (now.status && now.status !== 200) return [el('p', { role: 'alert' }, now.error || 'That could not be looked up.'), press('Look again', 'look', () => look(hash), 'act ghost small')];
  if (!now.status && now.error && !now.state) return [el('p', { role: 'alert' }, now.error), press('Look again', 'look', () => look(hash), 'act ghost small')];
  if (now.state === 'reading') {
    const words = now.sorting ? `The pages are read. Now what is in them is sorted${now.page ? `: page ${now.page}${now.pages ? ` of ${now.pages}` : ''}` : ''}.` : now.waits ? 'Waiting: the pages of another book are being read.' : now.page ? `Reading page ${now.page}${now.pages ? ` of ${now.pages}` : ''}.` : 'Getting ready to read the pages.';
    return [el('p', { role: 'status' }, words),
      el('progress', { max: String(now.pages || 1), value: String(now.pages ? now.page || 0 : 0), 'aria-label': 'Pages read' }),
      el('p', { class: 'fine' }, 'You can leave this page: the reading goes on.'),
      press('Stop', 'stop', () => stopReading(hash), 'act ghost small')];
  }
  if (now.copy) {
    if (now.copy.error) return [el('p', { role: 'alert' }, 'The words on the pages are read, and the copy could not be sorted. ', now.copy.say || now.copy.error), el('p', { class: 'fine' }, 'It is in your library under its own name, where it can be read again.')];
    return [el('p', {}, el('strong', {}, 'The words on the pages are read. '), now.copy.say || '', ' A program read them, so look over names and numbers.'),
      opts.found ? press('Show what was found', 'found', () => opts.found(now.copy)) : null];
  }
  const bad = now.state === 'failed' ? el('p', { role: 'alert', class: 'is-warn' }, now.error) : now.state === 'stopped' ? el('p', { role: 'status' }, 'You stopped it.') : null;
  if (!now.engine) {
    return [el('p', {}, el('strong', {}, 'Let this computer read the pages as pictures. '), 'It has nothing yet that can read words in a picture.'),
      ownComputer() ? el('p', {}, ...how(now), ' Then press this:') : el('p', {}, 'The computer that runs the game needs Tesseract, a free program that reads words in pictures. Once it is there, press this:'),
      press('It is installed, look again', 'look', () => look(hash, '?look'))];
  }
  return [bad, el('p', {}, el('strong', {}, 'Let this computer read the pages as pictures. '), `It uses ${now.with}. Nothing leaves this computer, and your PDF stays as it is. A page takes a few seconds.`),
    press(bad ? 'Try it again' : `Read ${many}`, 'go', () => begin(hash))];
}

function card(hash) {
  const book = books.get(hash);
  const { opts, now } = book;
  const done = Boolean(now?.copy) || now?.state === 'reading';
  const box = el('section', { class: 'scan-steps', 'data-scan': hash, 'aria-label': 'What to do next' },
    el('h4', {}, done ? 'What to do next' : opts.whole ? 'There is no text in this PDF that can be read. What to do next' : `${opts.scanned === 1 ? '1 page is a picture' : `${opts.scanned} pages are pictures`}. What to do next`));
  const first = firstStep(hash, book).filter(Boolean);
  if (done) { box.append(...first); return box; }
  box.append(el('ol', {}, el('li', {}, ...first),
    el('li', {}, el('strong', {}, 'Or bring a version with real text. '), 'If you can mark a word in the PDF with the mouse, it has text. The shop you bought it from may have a newer file, and many scanners can save with "searchable text" or "OCR" turned on.'),
    opts.byHand ? el('li', {}, el('strong', {}, 'Or put in only the part you need. '), 'Paste or type it with the buttons below.') : null));
  return box;
}

/** The card. `scanned`: how many pages are pictures. `whole`: nothing else is in it. */
export function scanSteps(opts) {
  const { hash } = opts;
  const known = books.get(hash);
  if (known) known.opts = opts;
  else { books.set(hash, { now: null, opts }); }
  // Meanwhile the copy may have been taken away, or another window begun to read.
  if (!known || (!known.polling && !known.asking && Date.now() - (known.at || 0) > OLD_MS)) setTimeout(() => look(hash), 0);
  return card(hash);
}
