/**
 * The books this browser sent, until somebody looked them through.
 *
 * A book may be sent from the Workshop, the Lobby, the Deck or the DM's screen,
 * and its answer can come minutes later, with the DM on another screen or the
 * page loaded anew. So what came of it is written down here, and Main offers to
 * look it through (modes/dm/bring-in.js), wherever it was dropped.
 *
 *   [{ id, name, hash?, doc?, as? }]     newest first
 *
 * `id` is the upload's, `hash` the server's name for the book, once it is known.
 * `doc` comes with the answer, and then `as` says how it is looked through:
 * 'review' an adventure or places, as a whole, 'bench' a setting, part by part.
 */

const KEY = 'toonanvil.booksRead';
const MOST = 8;
const ears = new Set();
let rows = null;

function all() {
  if (!rows) { try { rows = JSON.parse(localStorage.getItem(KEY)); } catch { /* none yet */ } }
  if (!Array.isArray(rows)) rows = [];
  rows = rows.filter((r) => r && typeof r === 'object' && r.id);
  return rows;
}
function put(next) {
  rows = next.slice(0, MOST);
  try { localStorage.setItem(KEY, JSON.stringify(rows)); } catch { /* it is known until the page is closed */ }
  for (const fn of ears) fn();
}

/** How a book is looked through, or null: a bestiary or a book of classes is the Workshop's. */
export const howToLook = (b) => (b.category === 'settings' ? 'bench' : b.adventure || b.places || b.category === 'adventures' ? 'review' : null);

export const bookSent = (id, name) => put([{ id, name }, ...all().filter((r) => r.id !== id)]);
export function bookSeen(id, hash) {
  const row = all().find((r) => r.id === id);
  if (row && row.hash !== hash) put(all().map((r) => (r === row ? { ...r, hash } : r)));
}
/** The answer. One that cannot be looked through is no longer waited for, and neither is one that failed. */
export function bookCame(id, res) {
  const row = all().find((r) => r.id === id);
  if (!row) return;
  // The line broke, and the server goes on: the next look asks for it again.
  if (!res.status && row.hash) return;
  const as = res.status === 200 && !res.error && howToLook(res);
  const doc = res.document || res.slug;
  const rest = all().filter((r) => r !== row && !(as && r.doc === doc));
  put(as && doc ? [{ id, doc, as, name: res.name || row.name, hash: res.hash || row.hash || null }, ...rest] : rest);
}

/** Read, and not looked through: [{ doc, name, as, hash }]. */
export const booksRead = () => all().filter((r) => r.doc);
/** Sent, and no answer yet. */
export const booksAway = () => all().filter((r) => !r.doc);
export const forgetBook = (doc) => { if (all().some((r) => r.doc === doc)) put(all().filter((r) => r.doc !== doc)); };
/** A campaign was begun from this one: it comes before the others that wait. */
export const bookChosen = (doc) => { const row = all().find((r) => r.doc === doc); if (row) put([row, ...all().filter((r) => r !== row)]); };
export const onBooks = (fn) => { ears.add(fn); return () => ears.delete(fn); };
