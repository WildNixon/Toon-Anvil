/**
 * The shelf, client side - upload a PDF and the server detects what it is,
 * files it under library/shelf/<category>/, and extracts it. The browser
 * never parses a PDF; it ships the bytes and gets a verdict back.
 *
 * Auth mirrors the forge: solo needs no token at all, and the moment a table
 * is open the server insists on the DM's. We always SEND the stored token if
 * one exists and let the server judge - deciding client-side would be theatre.
 */

import { authHeaders, serverBase } from './db.js';

async function jfetch(path, opts = {}) {
  const headers = { 'Content-Type': 'application/json', ...authHeaders() };
  let res;
  try {
    res = await fetch(serverBase() + path, { ...opts, headers });
  } catch {
    return { status: 0, error: 'needs serve.py running' };
  }
  let body = {};
  try { body = await res.json(); } catch { /* no body */ }
  return { status: res.status, ...body };
}

/** POST the raw bytes. Synchronous on the server - a 300-page book takes a
 *  minute or two, so callers show a busy toast before awaiting this. */
export async function uploadPdf(file, category = null) {
  const bytes = await file.arrayBuffer();
  // A header cannot carry a name with letters beyond Latin ones as it is.
  const headers = { 'Content-Type': 'application/pdf', 'X-Filename': encodeURIComponent(file.name),
    'X-Filename-Encoded': '1', ...authHeaders() };
  const q = category ? `?category=${encodeURIComponent(category)}` : '';
  let res;
  try {
    res = await fetch(`${serverBase()}/api/shelf${q}`,
      { method: 'POST', headers, body: bytes });
  } catch {
    return { status: 0, error: 'needs serve.py running' };
  }
  let body = {};
  try { body = await res.json(); } catch { /* no body */ }
  return { status: res.status, ...body };
}

export const listShelf = () => jfetch('/api/shelf');

export const getSections = (slug, all = false) => jfetch(
  `/api/shelf/sections/${encodeURIComponent(slug)}${all ? '?all=1' : ''}`);

export const refileBook = (hash, category) => jfetch('/api/shelf/refile',
  { method: 'POST', body: JSON.stringify({ hash, category }) });

export const removeBook = (hash) => jfetch('/api/shelf/remove',
  { method: 'POST', body: JSON.stringify({ hash }) });

/** What is being read now: { reading: [{ hash, name, page, seconds }] }. */
export const nowReading = () => jfetch('/api/shelf/reading');

export const stopReading = (hash) => jfetch('/api/shelf/stop',
  { method: 'POST', body: JSON.stringify({ hash }) });

/** Read a refused book again. Answers as uploadPdf does. */
export const readAgain = (hash) => jfetch('/api/shelf/retry',
  { method: 'POST', body: JSON.stringify({ hash }) });

export const CATEGORIES = ['settings', 'adventures', 'options', 'bestiaries',
  'unsorted'];

export const CATEGORY_LABELS = {
  settings: 'Settings', adventures: 'Adventures', options: 'Player options',
  bestiaries: 'Bestiaries', unsorted: 'Unsorted',
};

/** One honest sentence about what just happened to the file. */
export function verdictLine(res) {
  if (res.status === 409) {
    return 'That book is already being filed - give it a moment.';
  }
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

/** A file the reader left beside a book: a list, or null when there is none. */
async function leaf(book, file) {
  const res = await fetch(`${serverBase()}/library/extracted/${encodeURIComponent(book)}/${file}`, { headers: authHeaders() });
  if (res.status === 404) return null;
  const said = await res.json().catch(() => null);
  if (!res.ok || !Array.isArray(said)) throw new Error(said?.error || 'The book could not be read.');
  return said;
}

/**
 * An adventure as the reader left it: { status, sections, monsters, items,
 * about }. What is in them is said in core/adventure.js. A book read before
 * there was a tree gives its sections one under the other, and `flat`.
 */
export async function getAdventure(book, name = book) {
  try {
    const tree = await leaf(book, 'sections.json');
    if (tree) {
      const [monsters, items, shelf] = await Promise.all([leaf(book, 'monster.json'), leaf(book, 'magic_item.json'), jfetch('/api/library')]);
      const row = (Array.isArray(shelf.documents) ? shelf.documents : []).find((d) => d?.adventure?.url?.includes(`/${encodeURIComponent(book)}/`));
      return { status: 200, sections: tree, monsters: monsters || [], items: items || [], about: row?.adventure || {} };
    }
  } catch (err) { return { status: 0, error: err instanceof TypeError ? 'The app on the DM\'s computer did not answer.' : err.message }; }
  const { status, error, sections = [] } = await getSections(book, true);
  if (status !== 200) return { status, error };
  const of = (kind) => sections.filter((s) => s.kind === kind).map((s, i) => ({ id: `${kind}-${i}`, title: s.title, text: s.body, page: s.page }));
  return { status, flat: true, about: { title: name }, monsters: of('monster'), items: of('magic_item'),
    sections: sections.filter((s) => !['monster', 'magic_item'].includes(s.kind))
      .map((s) => ({ parent: null, title: s.title, page: s.page, parts: [{ kind: 'text', text: s.body }] })) };
}
