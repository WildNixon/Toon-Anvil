/**
 * "From your books", on the page Mechanics: the rules the reader of PDFs found,
 * by book, and what the DM says of each. Read, never switched: core/bookrules.js.
 *
 * The books come with the shelf, and the rules of one with the press that opens
 * it: a shelf may have hundreds. mechanics.js lends its page (`on`): the desk,
 * its presses, its small parts and the form for a rule of one's own.
 */

import { bookLeaf, bookWords, listShelf } from '../../core/shelf.js';
import { booksWithRules, cut, keysOf, looksLike, wordsFor } from '../../core/bookrules.js';
import { byFamily, wordsMost } from '../../core/tablerules.js';
import { sayOfBook, saidOfBook } from '../../core/ruledesk.js';
import { el } from '../../core/store.js';

let books = [];
const rows = new Map();           // book -> its rules, each with its key
const picked = new Map();         // key -> the rule of the app that the DM chose for it, not pressed yet

/** Read with the page and again when a book came in. A shelf that cannot be read leaves what was there. */
export async function readBooks() {
  const shelf = await listShelf().catch(() => null);
  if (!shelf?.categories) return;
  books = booksWithRules(shelf);
  // A book may have been read again since: what was opened is fetched anew, and kept as it was where that fails.
  await Promise.all([...rows.keys()].map((b) => (books.some((x) => x.book === b) ? fetchRules(b).catch(() => {}) : rows.delete(b))));
}
export const anyBooks = () => books.length > 0;

async function fetchRules(book) {
  const all = (await bookLeaf(book, 'rule.json') || []).filter((r) => r?.title && r.text);
  const keys = keysOf(book, all);
  rows.set(book, all.map((r, i) => ({ key: keys[i], book, title: String(r.title), page: r.page, text: String(r.text), sort: r.record?.sort || '' })));
  return rows.get(book);
}
const rulesOf = async (book) => rows.get(book) || fetchRules(book);

/** How many of a book the DM has not looked at. Until it was opened its rules are not known, only how many there are. */
function leftOf(desk, b) {
  if (rows.has(b.book)) return rows.get(b.book).filter((r) => !saidOfBook(desk, r.key)).length;
  return Math.max(0, b.n - Object.entries(desk.dm?.books || {}).filter(([key, x]) => x?.book === b.book && saidOfBook(desk, key)).length);
}

const MOST_ROW = 160;
const plain = (t) => bookWords(t).replace(/\*\*|__/g, '').trim();
const short = (t) => { const s = plain(t).replace(/\s+/g, ' '); return s.length > MOST_ROW ? `${s.slice(0, MOST_ROW).replace(/\s\S*$/, '')} \u2026` : s; };
const DID = { app: 'The app has it', own: 'Your own rule', not: 'Not a rule' };
const nameOf = (b) => books.find((x) => x.book === b)?.name || b;

/** The folds of the tab. `on.fold` is the page's own, which remembers how each was left. */
export function booksPart(on) {
  return books.map((b) => {
    // Once its rules are read, what was said of one that is gone does not count.
    const count = el('span', { class: 'mech-count' });
    const tell = () => { const left = leftOf(on.desk(), b); count.textContent = left ? `${left} to look at` : 'Looked through'; };
    tell();
    return on.fold(`books:${b.book}`, books.length === 1, { class: 'mech-family mech-book' }, [
      el('span', { class: 'mech-name' }, b.name),
      count,
      el('span', { class: 'mech-about' }, `This book brings ${on.many(b.n, 'rule')} of its own. A book switches nothing on.`),
    ], () => {
      const list = (all) => (all.length ? all.map((r) => row(on, r)) : [el('p', {}, 'There is no rule in it any more. The book was read again.')]);
      if (rows.has(b.book)) return list(rows.get(b.book));
      const host = el('div', { class: 'mech-found-rows' });
      const read = () => {
        host.replaceChildren(el('p', { class: 'muted', role: 'status' }, 'Reading it.'));
        rulesOf(b.book).then((all) => { host.replaceChildren(...list(all)); tell(); }, (err) => host.replaceChildren(
          el('p', { class: 'mech-no', role: 'status' }, err instanceof TypeError ? 'The book could not be read.' : err.message), el('p', {}, on.small('Try again', read))));
      };
      read();
      return [host];
    });
  });
}

function row(on, r) {
  const said = saidOfBook(on.desk(), r.key);
  const like = said ? null : looksLike(r.title, on.desk().rules.list);
  return el('button', { type: 'button', class: 'mech-row', 'data-rule': `book:${r.key}`, 'aria-current': on.at() === `book:${r.key}` ? 'true' : null, onClick: () => on.open(`book:${r.key}`) },
    el('span', { class: 'mech-title' }, r.title),
    el('span', { class: 'mech-chips' }, said ? on.chip(DID[said.did], said.did === 'not' ? '' : 'prof') : null,
      r.page ? el('span', { class: 'mech-far' }, `page ${r.page}`) : null, like ? el('span', { class: 'mech-far' }, `Looks like ${like.name}`) : null),
    el('span', { class: 'mech-about' }, short(r.text)));
}

/** The rule that `at` names, if its book was opened: 'book:<key>'. */
export const foundAt = (at) => (String(at || '').startsWith('book:') ? [...rows.values()].flat().find((r) => r.key === at.slice(5)) || null : null);

/** One rule of a book: what it says, and the DM's word on it. */
export function foundPart(on, r) {
  const desk = on.desk();
  const said = saidOfBook(desk, r.key);
  const at = { book: r.book, title: cut(r.title, 120), ...(r.page ? { page: r.page } : {}) };
  const say = (did, words) => on.act((d) => sayOfBook(d, r.key, did && { ...at, ...did }), words);
  const words = on.part('What the book says', el('div', { class: 'mech-booktext' }, plain(r.text)));
  const head = [...on.head(r.title), el('p', { class: 'fine muted' }, `From "${nameOf(r.book)}"${r.page ? `, page ${r.page}` : ''}. Players are never sent the book's name or page. They read the words only if you keep the rule and show it.`)];
  if (said) {
    const rule = said.rule && desk.rules.get(said.rule);
    const how = { app: `You said that this is ${rule?.name}, which the app has. Nothing was switched.`, own: `You made "${rule?.name}" out of it.`, not: 'You said that this is no rule for your table.' }[said.did];
    return [...head, el('p', { class: 'mech-lead' }, how),
      words,
      el('div', { class: 'mech-foot' }, rule ? on.button(`Open ${rule.name}`, () => on.open(rule.id), '') : null, on.button(said.did === 'own' ? 'Decide again. The rule stays' : 'Decide again', () => say(null, 'It is to be looked at again.')))];
  }
  const all = desk.rules.list.filter((x) => !x.own && x.lock !== 'always' && !x.makes);
  const like = looksLike(r.title, all);
  const now = picked.get(r.key) ?? like?.id ?? '';
  const pick = el('select', { 'aria-label': 'Which rule of the app it is', 'data-keep': `found:${r.key}`, onChange: () => { picked.set(r.key, pick.value); on.redraw(); } },
    el('option', { value: '', selected: !now }, 'None of these'),
    ...byFamily(desk.rules, all).map((g) => el('optgroup', { label: g.name }, ...g.rules.map((x) => el('option', { value: x.id, selected: x.id === now }, x.name)))));
  const chosen = now && desk.rules.get(now);
  const start = (kind) => on.write({ kind, name: cut(r.title, 80), says: wordsFor(plain(r.text), wordsMost(kind)), source: { from: 'book' }, ...(like ? { family: like.family } : {}) }, { key: r.key, ...at });
  const count = on.button('Make it a count', () => start('tracker'));
  return [...head, words,
    on.part('Does the app have it?', el('p', {}, like ? `It looks like the app's ${like.name}. Look whether it is.` : 'No rule of the app has this name. If it is one of them all the same, choose it.'),
      el('label', { class: 'mech-pick' }, el('span', {}, 'The app\'s rule'), pick),
      chosen ? el('p', { class: 'mech-about' }, chosen.says) : null),
    el('div', { class: 'mech-foot' },
      chosen ? on.button(`It is the app's ${chosen.name}`, () => say({ did: 'app', rule: chosen.id }, `${chosen.name} names your book now. Nothing was switched.`), '') : null,
      on.button('Keep as its own rule', () => start('words'), chosen ? 'ghost' : ''),
      r.sort === 'score' ? count : null,
      on.button('Not a rule', () => say({ did: 'not' }, 'It is not asked about again.')))].filter(Boolean);
}

/** On a rule of the app: which books have it too. The words are in the book, one press away. */
export function alsoIn(on, id) {
  const all = Object.entries(on.desk().dm?.books || {}).filter(([, x]) => x?.did === 'app' && x.rule === id && books.some((b) => b.book === x.book));
  if (!all.length) return null;
  return on.part('In your books', el('p', {}, 'Your book may say something else than the settings here. Read it, and set the rule as you want it.'),
    ...all.map(([key, x]) => el('div', { class: 'btnrow' }, on.small(`Read "${x.title}" in "${nameOf(x.book)}"`, async () => {
      try { await rulesOf(x.book); } catch { /* said below */ }
      if (foundAt(`book:${key}`)) on.open(`book:${key}`); else on.toast('That page is not in the book any more. It was read again.', 'warn');
    }))));
}
