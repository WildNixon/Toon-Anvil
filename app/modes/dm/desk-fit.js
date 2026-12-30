/**
 * The DM's Screen made for a PC. While it runs on a screen that is wide enough,
 * nothing is looked for by scrolling the page: a tab is its work, and under it
 * a row of folds for what is read now and then. Each fold says what is in it.
 * The boxes of the work share the height there is, and a long one scrolls
 * inside itself. The sizes are in desk-fit.css.
 *
 * On a narrower or a very low window, and while the DM sets up, a tab is the
 * long page it always was.
 */

import { el, keepsPlace } from '../../core/store.js';

const asks = (q) => (globalThis.matchMedia ? globalThis.matchMedia(q) : { matches: false, addEventListener() {} });
const DESK = asks('(min-width: 1200px)');
const LARGE = asks('(min-width: 1800px)');
const FITS = asks('(min-width: 1200px) and (min-height: 560px)');

/** There is a side column. */
export const isDesk = () => DESK.matches;
/** There is room for a third column. */
export const isLarge = () => LARGE.matches;
/** Does the tab fit itself to the window? */
export const fits = (S) => Boolean(S.run && !S.board) && FITS.matches;
/** Told when the window has become of another kind. */
export const onKind = (fn) => { for (const q of [DESK, LARGE, FITS]) q.addEventListener('change', fn); };

const STOPS = 'button, input, select, textarea, a[href], summary, [tabindex="0"]';
const list = (x) => [x].flat(9).filter(Boolean);

/** A box of the work: it scrolls inside, stays where it was, and the arrow keys can move it. `name` says what is in it. */
function held(name, node, i) {
  if (node.dataset.scroll === undefined) keepsPlace(`fit:${name}:${node.getAttribute('aria-label') || i}`, node);
  if (!node.querySelector(STOPS)) node.tabIndex = 0;
  return node;
}

/**
 * A tab that fits. `top` stands over the work. `left` and `right` are its
 * boxes, beside each other on a laptop; on a large screen, where what is read
 * has a column of its own, they stand under each other. `folds` go under them.
 * `about` is the scene or the region: the next one is read from its beginning.
 */
export function work(tab, { about = '', top = [], left = [], right = [], folds = [] }) {
  const sides = [list(left), list(right)].filter((x) => x.length);
  const cols = isLarge() ? [sides.flat()] : sides;
  return el('div', { class: 'fit', 'data-fit': tab }, list(top),
    el('div', { class: `fit-work${cols.length > 1 ? ' is-two' : ''}` }, cols.map((boxes, c) => el('div', { class: 'fit-col' }, boxes.map((b, i) => held(`${tab}:${about}`, b, `${c}.${i}`))))),
    list(folds).length ? el('div', { class: 'fit-folds' }, list(folds)) : null);
}

/** Two short boxes that share a line on a large screen, where the work is one column. On a laptop each has its own. */
export const sideBySide = (...boxes) => { const all = list(boxes); return isLarge() && all.length > 1 ? el('div', { class: 'fit-pair' }, all) : all; };

/** What is in a fold, in a few words: the first of them, and how many more. */
export function listed(words, most = 3) {
  const said = words.map((w) => String(w).replace(/[.\s]+$/, ''));
  return said.length > most ? `${said.slice(0, most).join(', ')} and ${said.length - most} more` : said.join(', ');
}

/** What is read now and then, folded away. `says` is what is in it, in a few words. */
export function tuck(key, name, says, inside, { open = false } = {}) {
  const all = list(inside);
  if (!all.length) return null;
  const node = el('details', { class: 'desk-fold tuck', 'data-keep': `scr:fold:${key}`, open: open || null, 'data-opened': String(open) },
    el('summary', { title: says || null }, el('strong', {}, name), says ? el('span', {}, says) : null), all);
  // Opened by a press it is under the hand, and may lie below the edge.
  node.querySelector('summary').addEventListener('click', () => requestAnimationFrame(() => { if (node.open) node.scrollIntoView({ block: 'nearest' }); }));
  return node;
}

/* ---- what was open on each tab ---- */

const opened = new Map();        // tab -> Map(key -> open)
const top = new Map();           // tab -> how far down the page and the middle were
const folds = (box) => [...box.querySelectorAll('.scr-body details[data-keep]')];
const middle = (box) => box.querySelector('.desk-middle');

/* The Screen may be off the page before it can be asked: another place was opened. So how far down it was is noted as it goes. */
let page = 0;
let mid = 0;
globalThis.addEventListener?.('scroll', (e) => {
  const at = document.querySelector("[data-rendered='dm-screen'] .desk-middle");
  if (at && e.target === document) page = window.scrollY; else if (at && e.target === at) mid = at.scrollTop;
}, { capture: true, passive: true });

/** This tab is left, or the whole Screen was: what is open on it, and where it stood. */
export function leaves(tab, box) {
  opened.set(tab, new Map(folds(box).map((d) => [d.dataset.keep, d.open])));
  top.set(tab, box.isConnected ? [window.scrollY, middle(box)?.scrollTop || 0] : [page, mid]);
}
/** It is back. */
export function comesBack(tab, box) {
  const was = opened.get(tab);
  if (was) for (const d of folds(box)) if (was.has(d.dataset.keep)) d.open = was.get(d.dataset.keep);
  [page, mid] = top.get(tab) || [0, 0];
  if (window.scrollY !== page) window.scrollTo(0, page);
  if (mid && middle(box)) middle(box).scrollTop = mid;
}
