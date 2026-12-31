/**
 * What a book says of another part of itself, as something to press: "see area
 * 14" goes there, and "the Mill Finds table" to that table. core/crossrefs.js
 * finds them; nothing is saved.
 *
 * In the World book it turns to that page, with a way back on it. On the DM's
 * Screen the scene that is played stays, and the part is read beside it.
 */

import { bookOf, crossrefs, titleKey } from '../../core/crossrefs.js';
import { el, toast } from '../../core/store.js';
import { partsOf } from '../../core/pages.js';
import { isWide, putBeside } from '../../ui/beside.js';
import { showSheet } from '../../ui/kit.js';
import { prose } from '../../ui/prose.js';
import { openInBook } from './shared.js';

const known = new WeakMap();           // a list of pages -> adventure -> what finds in it
let last = { of: '', finds: null };

function finderOf(pages, page) {
  const kept = known.get(pages) || known.set(pages, new Map()).get(pages);
  if (!kept.has(page.adventure)) {
    const book = bookOf(pages, page);
    // The screens make their list anew each time they draw.
    const of = `${page.adventure}\n${book.map((p) => `${p.id} ${p.order} ${p.depth} ${p.name} ${p.updatedAt}`).join('\n')}`;
    if (last.of !== of) last = { of, finds: crossrefs(book) };
    kept.set(page.adventure, last.finds);
  }
  return kept.get(page.adventure);
}

/** Put a button around what is spoken of, in the block it stands in. */
function mark(block, finds, page, go) {
  const walk = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
  const nodes = [];
  let text = '';
  let lead = 0;
  while (walk.nextNode()) {
    const node = walk.currentNode;
    const own = Boolean(node.parentElement.closest('.ref'));
    nodes.push({ node, from: text.length, own });
    // A name that is a link already keeps its length and is no word any more.
    text += own ? '\u0001'.repeat(node.data.length) : node.data;
    if (nodes.length === 1 && node.parentElement.closest('strong')) lead = text.length;
  }
  for (const { start, end, to } of finds.find(text, page.id, lead).reverse()) {
    // Over two pieces, one of them in italics: the longer one is pressed.
    const at = nodes.map((n) => ({ ...n, a: Math.max(start, n.from), b: Math.min(end, n.from + n.node.data.length) })).filter((n) => n.b > n.a && !n.own)
      .sort((x, y) => (y.b - y.a) - (x.b - x.a))[0];
    if (!at) continue;
    const piece = at.node.splitText(at.a - at.from);
    piece.splitText(at.b - at.a);
    const button = el('button', { type: 'button', class: 'ref', 'data-goes': to.page, title: to.title ? `${to.title}, in ${to.name}` : to.name, onClick: () => go(to) });
    piece.replaceWith(button);
    button.append(piece);
  }
}

/** The nodes of a text of `page`, with what it says of other parts to press. */
export function bookProse(text, page, pages, go = lookUp(pages)) {
  const nodes = prose(text);
  if (!page?.adventure) return nodes;
  try {
    const finds = finderOf(pages, page);
    for (const node of nodes) for (const block of node.matches('p') ? [node] : node.querySelectorAll('li, td, th')) mark(block, finds, page, go);
  } catch (err) { console.warn('the links in this text were not made', err); }      // eslint-disable-line no-console
  return nodes;
}

/** Bring the table or the box into sight, or the first table of the page. */
export function showSpot(root, to) {
  if (!root || (!to.title && !to.table)) return false;
  const heads = to.title ? [...root.querySelectorAll('strong, p')].filter((n) => !n.closest('table') && n.textContent.length < 90 && [to.title, `${to.title} table`].some((t) => titleKey(n.textContent) === titleKey(t))) : [];
  const spot = heads[0]?.closest('p') || (to.table ? root.querySelector('.prose-table') : null);
  if (!spot) return false;
  spot.tabIndex = -1;
  spot.focus({ preventScroll: true });
  spot.scrollIntoView({ block: 'center' });
  spot.classList.add('ref-spot');
  setTimeout(() => spot.classList.remove('ref-spot'), 2600);
  return true;
}

/** Read a part of the book beside what is on the screen, and go on from there. */
const lookUp = (pages) => (first) => {
  const been = [];
  let shut = () => {};
  const read = (to) => {
    const page = pages.find((p) => p.id === to.page);
    if (!page) { toast('That part is gone', 'warn'); return null; }
    const turn = (next, back = false) => {
      if (!back) been.push(to);
      const node = read(next);
      if (!node) { if (!back) been.pop(); return; }
      box.replaceChildren(node);
      if (!showSpot(node, next)) { const head = node.querySelector('h4'); head.focus({ preventScroll: true }); head.scrollIntoView({ block: 'nearest' }); }
    };
    const before = been.at(-1);
    return el('div', {}, el('h4', { tabindex: '-1' }, page.name || 'No name'),
      before ? el('button', { type: 'button', class: 'act ghost small', onClick: () => turn(been.pop(), true) }, `Back to ${before.name}`) : null,
      partsOf(page).filter((p) => p.text.trim()).map((p) => el('div', { class: p.as === 'read' ? 'scr-aloud' : 'ref-part' }, bookProse(p.text, page, pages, (next) => turn(next)))),
      partsOf(page).some((p) => p.text.trim()) ? null : el('p', { class: 'muted fine' }, 'No text on this page.'),
      el('p', { class: 'fine' }, page.bookPage ? `Page ${page.bookPage} of the book. ` : null,
        el('button', { type: 'button', class: 'book-link', onClick: () => { shut(); openInBook('pages', page.id); } }, 'Open it in the World book')));
  };
  const box = el('div', { class: 'ref-read' });
  const node = read(first);
  if (!node) return;
  box.append(node);
  if (isWide()) putBeside('From the book', box); else showSheet('From the book', (done) => { shut = () => done(null); return box; });
  setTimeout(() => showSpot(box, first), 60);
};

/* ---- in the World book: turn the page, and the way back ---- */

let trail = [];                        // [{ from, name, to, top }]

/** What a press does in the World book. `open(id)` turns to a page, `root()` is what is on the screen. */
export const turnTo = (page, open, root) => async (to) => {
  const top = window.scrollY;
  if (to.page !== page.id) {
    if (trail.at(-1)?.to !== page.id) trail = [];
    trail.push({ from: page.id, name: page.name || 'No name', to: to.page, top });
    open(to.page);
  }
  if (!to.title && !to.table) return;
  // The words of a page are drawn a moment after it.
  for (let i = 0; i < 20; i += 1) {
    if (showSpot(root(), to)) return;
    await new Promise((done) => { setTimeout(done, 50); }); // eslint-disable-line no-await-in-loop
  }
};

/** The button back to where the DM was reading, on a page that a link led to. */
export function wayBack(page, open) {
  const it = trail.at(-1);
  if (it?.to !== page.id) return null;
  return el('button', { type: 'button', class: 'act small', 'data-keep': 'adv-back', onClick: () => {
    trail.pop();
    open(it.from);
    setTimeout(() => window.scrollTo(0, it.top), 80);
  } }, `Back to ${it.name}`);
}
