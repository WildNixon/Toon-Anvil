/**
 * The shelf, client side - upload a PDF and the server detects what it is,
 * files it under library/shelf/<category>/, and extracts it. The browser
 * never parses a PDF; it ships the file and gets a verdict back.
 *
 * Auth mirrors the forge: solo needs no token at all, and the moment a table
 * is open the server insists on the DM's. We always SEND the stored token if
 * one exists and let the server judge - deciding client-side would be theatre.
 */

import { authHeaders, ownComputer, serverBase } from './db.js';
import { toast } from './store.js';
import { bookCame, bookSeen, bookSent, booksAway } from './books-read.js';

/**
 * Why a request brought no answer, in words. That the app is not running is
 * said only when it does not answer a second, small question either: a line can
 * also break for one request, or a file be gone from the disk.
 */
export async function noAnswer(otherwise = 'The line broke before the answer came. Try it again.') {
  try {
    if ((await fetch(`${serverBase()}/api/health`, { cache: 'no-store' })).ok) return otherwise;
  } catch { /* it does not answer */ }
  return ownComputer() ? 'The app does not answer. Start it again with "python run.py" in the Toon Anvil folder.'
    : 'The app does not answer. Check the wifi, or ask the DM if the game is running.';
}

async function jfetch(path, opts = {}) {
  const headers = { 'Content-Type': 'application/json', ...authHeaders() };
  let res;
  try {
    res = await fetch(serverBase() + path, { ...opts, headers });
  } catch {
    return { status: 0, error: await noAnswer() };
  }
  let body = {};
  try { body = await res.json(); } catch { /* no body */ }
  return { status: res.status, ...body };
}

/* ---- a book on its way: sent, looked at, read ---- */

const mb = (bytes) => Math.max(1, Math.ceil(bytes / 1048576));
const later = (ms) => new Promise((ok) => { setTimeout(ok, ms); });
const LOOK_MS = 1000;

/** How far the reading is, from a row of nowReading(). */
export function readingWords(now) {
  if (now?.job === 'waits') return 'Waiting for its turn. Two other books are being read.';
  if (!now?.page || now.job === 'sniff') return 'Looking at what kind of book it is.';
  if (now.pages && now.page >= now.pages) return `All ${now.pages} pages are read. Sorting what was found.`;
  return now.pages ? `Reading page ${now.page} of ${now.pages}.` : `Reading page ${now.page}.`;
}

export const uploadId = () => [...crypto.getRandomValues(new Uint8Array(8))].map((n) => n.toString(16).padStart(2, '0')).join('');

const GONE = 'The app does not answer. Waiting for it to come back.';

/** Tell how far a reading is. `mine` finds its row. Until `over` says so, or
 *  without it until the row is gone. The hash, once it was seen. */
async function follow(mine, tell, over = null) {
  let hash = null;
  let silent = 0;
  while (!over?.()) {
    // eslint-disable-next-line no-await-in-loop
    const { status, reading } = await nowReading();
    if (over?.()) break;
    silent = status ? 0 : silent + 1;
    const now = (reading || []).find(mine);
    if (now) {
      hash = now.hash;
      tell({ stage: 'reading', words: readingWords(now), hash });
    } else {
      if (!over && (status || silent > 20)) break;           // it is over, or the app is gone
      if (silent > 2) tell({ stage: 'gone', words: GONE });
    }
    // eslint-disable-next-line no-await-in-loop
    await later(LOOK_MS);
  }
  return hash;
}

/** A book another press, another window or an earlier visit sent: wait for it, then its answer. */
export async function followBook({ hash = null, id = null }, tell = () => {}) {
  const seen = await follow((r) => (hash ? r.hash === hash : Boolean(id) && r.upload === id), tell) || hash;
  if (!seen) return { status: 0, error: await noAnswer('The PDF was sent, but its answer was lost on the way. Look for it in the library.') };
  const got = await bookNow(seen);
  if (got.status === 404) return { ...got, error: 'Nothing of this book was kept. Perhaps the app was closed before it was filed. Drop it again.' };
  if (got.status !== 200 || got.why !== 'unfinished') return got;
  // The app was closed while it read: it reads it again, and this waits for it.
  let done = false;
  const again = readAgain(seen).finally(() => { done = true; });
  await follow((r) => r.hash === seen, tell, () => done);
  const res = await again;
  // It is read by somebody else's wish, or the app was closed once more.
  return res.status === 409 || !res.status ? followBook({ hash: seen }, tell) : res;
}

function send(file, category, id, tell) {
  return new Promise((resolve) => {
    // Not fetch(): that cannot say how much of the file is sent.
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${serverBase()}/api/shelf${category ? `?category=${encodeURIComponent(category)}` : ''}`);
    // A header cannot carry a name with letters beyond Latin ones as it is.
    for (const [k, v] of Object.entries({ 'Content-Type': 'application/pdf', 'X-Filename': encodeURIComponent(file.name),
      'X-Filename-Encoded': '1', 'X-Upload': id, ...authHeaders() })) xhr.setRequestHeader(k, v);
    let sent = false;
    let done = false;
    let stopped = false;
    let seen = null;
    const hear = (now) => { seen = now.hash || seen; tell(now); };
    const end = (answer) => { done = true; resolve({ sent, stopped, seen, ...answer }); };
    const stop = () => { stopped = true; xhr.abort(); };
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && e.total && !sent) tell({ stage: 'sending', words: `Sending it: ${Math.floor((e.loaded / e.total) * 100)}% of ${mb(e.total)} MB.`, stop });
    };
    xhr.upload.onload = () => {
      sent = true;
      tell({ stage: 'reading', words: readingWords(null) });
      later(LOOK_MS).then(() => follow((r) => r.upload === id, hear, () => done));
    };
    xhr.onload = () => {
      let body = {};
      try { body = JSON.parse(xhr.responseText); } catch { /* no body */ }
      end({ status: xhr.status, ...body });
    };
    xhr.onerror = () => end({ status: 0 });
    xhr.onabort = xhr.onerror;
    // The file goes straight from the disk: a book can be bigger than the memory of a page.
    xhr.send(file);
  });
}

async function bringBook(file, category, id, tell) {
  // Asked first: whoever may not file a book, or has one that is too big, hears it before anything is sent.
  const first = await nowReading();
  if (first.status !== 200) return { status: first.status, error: first.error };
  if (first.most && file.size > first.most) {
    return { status: 413, error: `This PDF has ${mb(file.size)} MB. A book may have ${mb(first.most)} MB at most. Print the part you need to a new PDF, and drop that one.` };
  }
  if (Number.isFinite(first.room) && file.size > first.room) {
    return { status: 507, error: `The disk is full. This book has ${mb(file.size)} MB, and there is room for ${Math.floor(first.room / 1048576)} MB. Make room, and drop it again.` };
  }
  const { sent, stopped, seen, ...res } = await send(file, category, id, tell);
  if (res.status === 409 && res.hash) return followBook({ hash: res.hash }, tell);
  if (res.status) return res;
  if (stopped) return { status: 0, error: 'You stopped it. Nothing of the PDF was kept.' };
  if (sent) return followBook({ hash: seen, id }, tell);
  return { status: 0, error: await noAnswer('The PDF could not be sent. Perhaps the file was moved or changed, or the line broke. Nothing of it was kept. Drop it again.') };
}

/** A caller with no place of its own for the news gets it as a toast. */
function toaster(name) {
  let at = 0;
  let stage = '';
  return (now) => {
    if (now.stage === stage && Date.now() - at < 3500) return;
    at = Date.now();
    stage = now.stage;
    toast(`${name}: ${now.words}`, 'ok');
  };
}

const going = new Map();        // the books on their way, so that a second press joins the first

/**
 * Send a PDF and wait for what was found in it. A 300-page book takes a minute
 * or two: `tell` hears { stage: 'sending' | 'reading' | 'gone', words, hash?, stop? } on the way.
 */
export function uploadPdf(file, category = null, tell = null, id = uploadId()) {
  const key = [file.name, file.size, file.lastModified, category].join('\n');
  let run = going.get(key);
  if (!run) {
    run = { ears: [], id };
    going.set(key, run);
    bookSent(id, file.name);
    run.answer = bringBook(file, category, id, (now) => { if (now.hash) bookSeen(id, now.hash); run.ears.forEach((f) => f(now)); })
      .then((res) => { bookCame(id, res); return res; }).finally(() => going.delete(key));
  }
  run.ears.push(tell || toaster(file.name));
  return run.answer;
}

/** The books that were sent before this page was loaded: `reading` is what is read now. One that is done gets its answer. */
export async function settleBooks(reading) {
  const here = new Set([...going.values()].map((r) => r.id));
  for (const row of booksAway().filter((r) => !here.has(r.id))) {
    const now = reading.find((r) => (row.hash ? r.hash === row.hash : r.upload === row.id));
    if (now) bookSeen(row.id, now.hash);
    else if (!row.hash) settled(row, { status: 404, error: 'The page was closed while it was sent, and nothing of it was kept. Drop it again.' });
    else {
      // eslint-disable-next-line no-await-in-loop
      const got = await bookNow(row.hash);
      if (got.why === 'unfinished') readOn(row); else settled(row, got);
    }
  }
}

/** What came of a book nobody here waits for. Bad news is said, because the book is not waited for any more. */
function settled(row, res) {
  bookCame(row.id, res);
  if (res.status && (res.status !== 200 || res.error)) toast(`${row.name}: ${(res.status === 200 && res.say) || res.error || verdictLine(res)}`, 'bad');
}

/** The app was closed while it read this one: it reads it again. That takes minutes, so nothing waits for it. */
function readOn(row) {
  going.set(row.id, { ears: [], id: row.id });
  followBook({ hash: row.hash }).then((res) => settled(row, res)).finally(() => going.delete(row.id));
}

/** What is known of one book: what came of its upload, as it stands now. */
export const bookNow = (hash) => jfetch(`/api/shelf/book/${encodeURIComponent(hash)}`);

export const listShelf = () => jfetch('/api/shelf');

export const getSections = (slug, all = false) => jfetch(
  `/api/shelf/sections/${encodeURIComponent(slug)}${all ? '?all=1' : ''}`);

export const refileBook = (hash, category) => jfetch('/api/shelf/refile',
  { method: 'POST', body: JSON.stringify({ hash, category }) });

export const removeBook = (hash) => jfetch('/api/shelf/remove',
  { method: 'POST', body: JSON.stringify({ hash }) });

/** What is being read now, the most bytes a book may have, and the bytes the disk has for one:
 *  { reading: [{ hash, name, page, pages, job, seconds, upload }], most, room }. */
export const nowReading = () => jfetch('/api/shelf/reading');

export const stopReading = (hash) => jfetch('/api/shelf/stop',
  { method: 'POST', body: JSON.stringify({ hash }) });

/** Read a refused book again. Answers as uploadPdf does. `as`: 'fifth' (it is fifth edition,
 *  whatever it looks like) or 'apart' (it is not the book it looks like). */
export const readAgain = (hash, as) => jfetch('/api/shelf/retry',
  { method: 'POST', body: JSON.stringify({ hash, as }) });

/** What a person may answer to the reader, by the reason the book has: [the word on the button, what it tells]. */
export const SAY_ELSE = { game: ['Read it as fifth edition', 'fifth'], twin: ['File it all the same', 'apart'] };

export const CATEGORIES = ['settings', 'adventures', 'options', 'bestiaries',
  'unsorted'];

export const CATEGORY_LABELS = {
  settings: 'Settings', adventures: 'Adventures', options: 'Player options',
  bestiaries: 'Bestiaries', unsorted: 'Unsorted',
};

/** One honest sentence about what just happened to the file. */
export function verdictLine(res) {
  if (res.status === 401) return 'Join the table first.';
  if (res.status === 403) {
    return res.error || "Filing books needs the DM's token while a table is open.";
  }
  if (!res.status || res.status >= 400) {
    return res.error || 'The shelf refused that file.';
  }
  const label = CATEGORY_LABELS[res.category] || res.category || '?';
  return `${res.alreadyKnown ? 'Already on the shelf,' : 'Filed'} under ${label}. ${res.say || ''}`.trim();
}

/** A book's text for the eye: a table without its rules, a list with its dots. */
export const bookWords = (t) => String(t || '').replace(/^\s*\|[\s|:-]+\|\s*$\n?/gm, '').replace(/^\s*\|(.*)\|\s*$/gm, (_, r) => r.split('|').map((c) => c.trim()).join(' | ')).replace(/^- /gm, '\u2022 ');

/** A file the reader left beside a book: a list, or null when there is none. */
export async function bookLeaf(book, file) {
  const res = await fetch(`${serverBase()}/library/extracted/${encodeURIComponent(book)}/${file}`, { headers: authHeaders() });
  if (res.status === 404) return null;
  const said = await res.json().catch(() => null);
  if (!res.ok || !Array.isArray(said)) throw new Error(said?.error || 'The book could not be read.');
  return said;
}

/** A page of the DM's own book as a picture (a Blob), to draw its map again after it. */
export async function bookPagePicture(book, page) {
  const res = await fetch(`${serverBase()}/api/shelf/page?book=${encodeURIComponent(book)}&page=${page}`, { headers: authHeaders() }).catch(() => null);
  if (!res) throw new Error(await noAnswer());
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.error || 'The page could not be fetched.');
  return res.blob();
}

/**
 * An adventure as the reader left it: { status, sections, monsters, items,
 * about }. The chapters of places in a book that is no adventure come the same
 * way, with `about.places`. What is in them is said in core/adventure.js. A book read before
 * there was a tree gives its sections one under the other, and `flat`.
 */
export async function getAdventure(book, name = book) {
  try {
    const tree = await bookLeaf(book, 'sections.json');
    if (tree) {
      const [monsters, items, shelf] = await Promise.all([bookLeaf(book, 'monster.json'), bookLeaf(book, 'magic_item.json'), jfetch('/api/library')]);
      const here = (x) => x?.url?.includes(`/${encodeURIComponent(book)}/`);
      const row = (Array.isArray(shelf.documents) ? shelf.documents : []).find((d) => here(d?.adventure) || here(d?.places));
      const places = here(row?.places) ? row.places : null;
      // Chapters of places in a book of something else: only the creatures and items that stand in them.
      const theirs = new Set(tree.flatMap((s) => (Array.isArray(s?.parts) ? s.parts : [])).map((p) => p?.id).filter(Boolean));
      const mine = (all) => (places && !places.mostly ? (all || []).filter((x) => theirs.has(x?.id)) : all || []);
      return { status: 200, sections: tree, monsters: mine(monsters), items: mine(items), about: row?.adventure || (places ? { ...places, places: true } : {}) };
    }
  } catch (err) { return { status: 0, error: err instanceof TypeError ? await noAnswer() : err.message }; }
  const { status, error, sections = [] } = await getSections(book, true);
  if (status !== 200) return { status, error };
  const of = (kind) => sections.filter((s) => s.kind === kind).map((s, i) => ({ id: `${kind}-${i}`, title: s.title, text: s.body, page: s.page }));
  return { status, flat: true, about: { title: name }, monsters: of('monster'), items: of('magic_item'),
    sections: sections.filter((s) => !['monster', 'magic_item'].includes(s.kind))
      .map((s) => ({ parent: null, title: s.title, page: s.page, parts: [{ kind: 'text', text: s.body }] })) };
}
