/**
 * The frame of a player's screen on a phone: a fixed height, in rows.
 *
 *   top    where you are                       one line
 *   look   the scene, or what there is to read  the only row that stretches
 *   say    what just happened, or what waits    a line or two
 *   act    what you can do                      under the thumb
 *   foot   the one thing at the end             under that
 *
 * Any row may be left out. What does not fit in `look` is scrolled in there, so
 * what you can do never leaves its place. What is behind a door is a page of the
 * same frame (openPage), and Back goes to the hub it stands in.
 *
 * It holds no state of the game, and no rule. Every screen brings its own words.
 */

import { el, getState, keeping } from '../core/store.js';
import { screenIn } from '../core/places.js';
import { go } from '../app.js';
import { icon } from './icons.js';
import { askSheet } from './kit.js';
import { isPhone, layer } from './layers.js';

export { isPhone };

/* ---------- the rows ---------- */

// Where a long row was scrolled to, by its name: a redraw builds it anew.
const places = new Map();
/** A box that is scrolled inside, and stays where it was over a redraw. */
export function scroller(name, attrs, ...inside) {
  const box = el('div', { ...attrs, class: `f-scroll ${attrs?.class || ''}`.trim() }, ...inside);
  box.addEventListener('scroll', () => places.set(name, box.scrollTop), { passive: true });
  if (places.get(name)) queueMicrotask(() => { box.scrollTop = places.get(name); });
  return box;
}

const list = (x) => (Array.isArray(x) ? x : [x]).flat(3).filter((n) => n || n === 0);
const row = (name, what) => (list(what).length ? el('div', { class: `f-${name}` }, list(what)) : null);

/**
 * A screen of rows. `name` is for its style and for what was scrolled. `scroll`
 * is false for a scene, which fills its row and is not longer than it. `at` is the page
 * it stands on, screen:id: opened again, or for another shop, it begins at its top.
 */
export function frame(name, { label, top, look, say, act, foot, at = name, scroll = true, look2 = null }) {
  const box = el('section', { class: `frame is-${name}`, 'aria-label': label || null },
    row('top', top),
    scroll ? scroller(at, { class: 'f-look' }, list(look)) : el('div', { class: 'f-look' }, list(look)),
    row('say', say), look2, row('act', act), row('foot', foot));
  watchLook(box.querySelector('.f-look'));
  return box;
}

/** Where the scene stands on the glass, for what is laid over it: the cards and the dice (frame.css). */
let eyes = null;
function watchLook(at) {
  eyes?.disconnect();
  const tell = () => {
    if (!at.isConnected) return;
    const { top, bottom } = at.getBoundingClientRect();
    const { style } = document.documentElement;
    style.setProperty('--look-top', `${Math.round(top)}px`);
    style.setProperty('--look-bottom', `${Math.round(window.innerHeight - bottom)}px`);
    style.setProperty('--look-h', `${Math.round(bottom - top)}px`);
  };
  eyes = new ResizeObserver(tell);
  eyes.observe(at);
}

/* ---------- a press that outlives a redraw ---------- */

// The table moves on while a finger is down, and what was pressed is drawn anew
// under it. The browser then makes no click of it. The same control, known by
// its data-keep, still under the finger, takes the press.
let down = null;                 // { node, keep, id, x, y }
const listen = (what, fn) => globalThis.document?.addEventListener(what, fn, true);
const controlAt = (node) => node?.closest?.('button[data-keep]');
listen('pointerdown', (e) => {
  const node = isPhone() && e.isPrimary ? controlAt(e.target) : null;
  down = node && { node, keep: node.dataset.keep, id: e.pointerId, x: e.clientX, y: e.clientY };
});
listen('pointercancel', () => { down = null; });
listen('pointerup', (e) => {
  const was = down;
  down = null;
  if (!was || was.id !== e.pointerId || was.node.isConnected || Math.hypot(e.clientX - was.x, e.clientY - was.y) > 12) return;
  const now = controlAt(document.elementFromPoint(e.clientX, e.clientY));
  if (now?.dataset.keep !== was.keep) return;
  let made = false;
  const heard = () => { made = true; };
  document.addEventListener('click', heard, true);
  setTimeout(() => {
    document.removeEventListener('click', heard, true);
    if (!made && now.isConnected) now.click();
  }, 40);
});

/* ---------- pages behind a door ---------- */

/**
 * The control that was pressed has gone with the redraw: the focus goes on to the one
 * with this data-keep, and not back to the start of the page. Whoever has it already
 * (a sheet that opened) keeps it.
 */
export function focusOn(keep) {
  if (!keep) return;
  setTimeout(() => {
    const at = document.activeElement;
    // A sheet that shuts gives the focus to a heading when what opened it has gone.
    const parked = at?.matches('h1, h2, h3, h4') && !at.closest('.sheet-backdrop');
    if (!isPhone() || (at && at !== document.body && !parked)) return;
    document.querySelector(`main [data-keep="${CSS.escape(keep)}"]`)?.focus({ preventScroll: true });
  }, 0);
}

const open = new Map();          // screen -> { id, off, door }
globalThis.addEventListener?.('hashchange', () => {
  const here = screenIn(location.hash.slice(1));
  // Whoever goes away comes back to the hub.
  for (const [screen, page] of open) if (screen !== here) { page.off(); open.delete(screen); }
});

/** The page that is open on this screen, or null for its hub. */
export const pageOf = (screen) => open.get(screen)?.id || null;
/** Open one. `redraw` draws the screen, now and when Back is pressed. */
export function openPage(screen, id, redraw) {
  const was = open.get(screen);
  if (was) { was.id = id; } else {
    const door = document.activeElement?.dataset?.keep;
    const off = layer(() => { open.delete(screen); redraw(); focusOn(door); });
    open.set(screen, { id, off, door });
  }
  for (const key of places.keys()) if (key === `${screen}:${id}` || key.startsWith(`${screen}:${id}:`)) places.delete(key);
  redraw();
  focusOn('page:back');
}
export function closePage(screen, redraw) {
  const was = open.get(screen);
  was?.off();
  open.delete(screen);
  redraw();
  focusOn(was?.door);
}

/** The top row of a page: the way back, its name, and what else belongs there. */
export const pageTop = (screen, hub, title, redraw, ...more) => [
  el('button', { type: 'button', class: 'f-back', 'data-keep': 'page:back', 'aria-describedby': 'page-title', onClick: () => closePage(screen, redraw) }, el('span', { 'aria-hidden': 'true' }, '\u2039 '), hub),
  el('h2', { class: 'f-title', id: 'page-title' }, title), ...more];

/* ---------- a sheet that goes along with the screen ---------- */

let live = null;                 // { box, fill }
/**
 * A sheet of what is on the screen too, or belongs to it. `fill(done)` gives what stands
 * in it, and is asked again with every drawing of the screen, which calls sheetToo().
 */
export function liveSheet(title, fill, no = 'Back') {
  return askSheet(title, (done) => {
    const box = el('div', { class: 'f-sheet' });
    live = { box, fill: () => box.replaceChildren(...list(fill(done))) };
    live.fill();
    return box;
  }, no);
}
export function sheetToo() {
  if (!live) return;
  if (live.box.isConnected) keeping(live.box, live.fill); else live = null;
}

/* ---------- what stands in the rows ---------- */

/** A door: its name, and what is behind it. `mark` is a word in its corner. */
export const door = ({ id, label, sub, pic, mark, onClick }) => el('button', { type: 'button', class: 'f-door', 'data-door': id, 'data-keep': `door:${id}`, onClick },
  pic ? (typeof pic === 'string' ? icon(pic, 22) : pic) : null,
  el('span', { class: 'f-door-words' }, el('strong', {}, label), sub ? el('small', {}, sub) : null),
  mark ? el('span', { class: 'f-mark' }, String(mark)) : null);
export const doors = (...all) => el('div', { class: 'f-doors' }, all.flat().filter(Boolean));

/** A row of choices of which one is on: `items` is [[id, words]]. */
export const switcher = (label, items, on, pick) => el('div', { class: 'f-switch', role: 'group', 'aria-label': label },
  items.map(([id, words]) => el('button', { type: 'button', 'aria-pressed': String(id === on), 'data-keep': `switch:${label}:${id}`, onClick: () => { if (id !== on) pick(id); } }, words)));

/** The screens that share a place of the menu: Chronicle and Roleplay, Carried and Market. */
export const partsSwitch = (label, items) => el('div', { class: 'f-switch', role: 'group', 'aria-label': label },
  items.map(([mode, words]) => el('button', { type: 'button', 'data-mode': mode, 'aria-pressed': String(getState().mode === mode), onClick: () => go(mode) }, words)));
