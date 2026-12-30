/**
 * The parts of a book that no list took, those that may be in the wrong list,
 * and what they look like.
 *
 * tools/leftovers.py says of some of them "spell", "item", "creature",
 * "feature", "rule" or "other", by how they are written. That is a guess:
 * nothing is kept or moved by it. Here the DM says what to make of one, in the forms that are
 * there for any other part of a book, or that it is none.
 */

import { el, toast } from '../core/store.js';
import { bookWords, fromBook } from './door.js';
import { blankBrew, contentRow, newFeature } from './correct.js';
import { parseBlock } from './parse-content.js';

const LOOKS = { spell: 'a spell', item: 'a magic item', creature: 'a creature, or part of one', feature: 'a feat or a feature', rule: 'a rule', other: 'a story or other text' };
const FILED = { spell: 'a spell', magic_item: 'a magic item', monster: 'a creature', feat: 'a feat', species: 'a species', background: 'a background', rule: 'a rule', class_options: 'a class option' };
const KEY = 'toonanvil.leftovers.no';
const NO_NAME = '(untitled)';

let no = null;                 // the ones the DM said no to, on this device
const open = new Map();        // the forms that are open, by part

const read = () => {
  if (!no) { try { no = new Set(JSON.parse(localStorage.getItem(KEY)) || []); } catch { no = new Set(); } }
  return no;
};
const keyOf = (book, r, kind) => [book, r.page, r.title, r.chars, ...(kind === 'unclassified' ? [] : [kind])].join('|');

function sayNo(key) {
  read().add(key);
  try { localStorage.setItem(KEY, JSON.stringify([...no].slice(-3000))); } catch { /* it holds until the page is closed */ }
}

/** What this part looks like, unless the DM said no. */
const looksOf = (book, r, kind) => (LOOKS[r.looks] && !read().has(keyOf(book, r, kind)) ? r.looks : null);

/** [place in the book's list, part], those that look like something first. */
export function guessedFirst(book, rows, kind) {
  const all = [...rows.entries()];
  return [...all.filter(([, r]) => looksOf(book, r, kind)), ...all.filter(([, r]) => !looksOf(book, r, kind))];
}

/** How many parts of a book are filed as one thing and read like another. */
export const misfiledIn = (book, other) => Object.entries(other || {}).filter(([kind]) => FILED[kind])
  .reduce((n, [kind, rows]) => n + rows.filter((r) => looksOf(book, r, kind)).length, 0);

/** The sentence over a list of the reader's own finds, when some of them read like another thing. */
export function misfiledWords(book, rows, kind) {
  const n = rows.filter((r) => looksOf(book, r, kind)).length;
  return n ? `${n === 1 ? 'One of these reads' : `${n} of these read`} like something else, and ${n === 1 ? 'stands' : 'stand'} first. That is a guess from how ${n === 1 ? 'it is' : 'they are'} written: read ${n === 1 ? 'it' : 'them'}, and say what is right.` : null;
}

/** The sentence over what no list took. */
export function leftoverWords(book, rows, kind = 'unclassified') {
  const n = rows.filter((r) => looksOf(book, r, kind)).length;
  return `What is in none of the lists of this book. You can read it here.${n ? ` ${n === 1 ? 'One of them looks' : `${n} of them look`} like something you can use, and ${n === 1 ? 'stands' : 'stand'} first. That is a guess from how ${n === 1 ? 'it is' : 'they are'} written: read ${n === 1 ? 'it' : 'them'}, and nothing is kept until you save it.` : ''}`;
}

/** The part as the app's own readers take it. What they do not find is left open, and no word of the book is lost. */
export function asKind(kind, { record: _, missing: __, ...block }, source) {
  const name = block.title || '';
  const words = bookWords(block.text).trim();
  const parsed = parseBlock(kind, block, { source });
  if (parsed.ok) return { record: parsed.record, missing: parsed.missing };
  const { record } = parseBlock(kind, { ...block, title: 'No name' }, { source });
  const { id, ...rest } = record || {};
  return { record: { ...rest, name, text: words, source, custom: true }, missing: parsed.missing, unread: true };
}

/**
 * What stands in the row of one part: what it looks like, and what can be made of it.
 * `fetchPart` gives the part with its words; `openFeat` opens it in the review of a feat.
 */
export function leftoverRow(book, r, row, { kind, draw, stageAll, saved, fetchPart, openFeat, toSpell }) {
  const looks = looksOf(book, r, kind);
  if (!looks) return [row];
  const key = keyOf(book, r, kind);
  const filed = FILED[kind];
  const called = r.title === NO_NAME ? `the part on page ${r.page ?? '?'}` : r.title;
  const press = (label, says, act, ghost = false) => el('button', { type: 'button', class: `act small${ghost ? ' ghost' : ''}`, 'aria-label': says, onClick: async (e) => {
    const b = e.currentTarget;
    b.disabled = true;
    try { await act(); } catch (err) { toast(`It could not be opened: ${err.message}`, 'bad'); }
    b.disabled = false;
  } }, label);
  const source = { document: book, page: r.page };
  const make = {
    spell: () => [press('Make it a spell', `Make a spell of ${called}`, async () => { const { record, missing } = asKind('spell', await fetchPart(), source); toSpell(record, missing); })],
    item: () => [press('Make it an item', `Make a magic item of ${called}`, async () => {
      if (!open.has(key)) open.set(key, { kind: 'magic-item', record: asKind('magic_item', await fetchPart(), source).record, open: true });
      draw();
    })],
    creature: () => [press('Make it a creature', `Make a creature of ${called}`, async () => {
      const { record, missing, unread } = asKind('monster', await fetchPart(), source);
      if (unread) { toast(`${called} has no stat block that can be read${missing.length ? `: ${missing.join(', ')} not found` : ''}. It may belong to a creature beside it in the book.`, 'warn'); return; }
      if (!open.has(key)) open.set(key, { kind: 'monster', record, open: true });
      draw();
    })],
    feature: () => [press('Open as a feat', `Open ${called} as a feat`, openFeat), press('Open as a class feature', `Open ${called} as a feature of a subclass`, async () => {
      const part = await fetchPart();
      const brew = { ...blankBrew(), _blank: false, id: `part-${book}-${r.page}-${r.chars}`.toLowerCase().replace(/[^a-z0-9]+/g, '-'), sourceFile: `${book}.pdf` };
      brew.features = [newFeature({ features: [] }, { name: part.title || '', text: bookWords(part.text).trim(), _guess: true })];
      stageAll([fromBook(brew)]);
    })],
  }[looks]?.() || [];
  row.style.flexWrap = 'wrap';
  row.append(...make, press(filed ? `It is ${filed}` : looks === 'creature' ? 'Not a creature' : `Not ${LOOKS[looks]}`, filed ? `${called} is ${filed}, as it is filed` : `${called} is not ${LOOKS[looks]}`, () => { sayNo(key); open.delete(key); draw(); }, true));
  row.querySelector('.chip').textContent = filed ? `filed as ${filed}, reads like ${LOOKS[looks]}` : `looks like ${LOOKS[looks]}`;
  row.dataset.looks = looks;
  const form = open.get(key);
  return [row, form ? contentRow(form, { draw, saved }) : null].filter(Boolean);
}
