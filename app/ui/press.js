/**
 * A tap is down and up on the same button. Drawn again in between, by news from
 * the table, the browser drops the tap: the save was never sent, and nobody was
 * told. Here the tap goes to the new button, but only when it is the same one
 * for certain: in the same place, with the same words in and around it, and
 * with the same hero in hand.
 */

import { getState } from '../core/store.js';

const LATE = 400;       // ms in which a phone may still bring the click itself

const about = (b) => {
  const r = b.getBoundingClientRect();
  // Four up: the words around it say whose it is. "Cast" stands beside many a spell.
  let box = b;
  for (let i = 0; i < 4 && box.parentElement && box.parentElement !== document.body; i += 1) box = box.parentElement;
  return { place: [r.left, r.top, r.width, r.height].map(Math.round).join(), words: [getState().character?.id, b.outerHTML, box.textContent].join('|') };
};
const buttonAt = (e) => document.elementFromPoint(e.clientX, e.clientY)?.closest('button');

let down = null;        // { node, id, place, words } under the finger
let gave = null;        // the new button that was given the tap
let timer = 0;

export function watchPresses() {
  window.addEventListener('pointerdown', (e) => {
    clearTimeout(timer);
    gave = null;
    const node = e.isPrimary && e.button === 0 ? e.target.closest?.('button') : null;
    down = node ? { node, id: e.pointerId, ...about(node) } : null;
  }, true);
  window.addEventListener('pointercancel', () => { down = null; }, true);
  window.addEventListener('pointerup', (e) => {
    const was = down;
    down = null;
    if (!was || was.id !== e.pointerId || was.node.isConnected) return;
    const now = buttonAt(e);
    if (!now || now.disabled) return;
    const is = about(now);
    if (is.place !== was.place || is.words !== was.words) return;
    gave = now;
    timer = setTimeout(() => { gave = null; }, LATE);
    now.click();
  }, true);
  // Some browsers bring the click after all. One tap is one.
  window.addEventListener('click', (e) => {
    if (!e.isTrusted || !gave || !e.detail || e.target.closest?.('button') !== gave) return;
    gave = null;
    e.stopImmediatePropagation();
    e.preventDefault();
  }, true);
}
