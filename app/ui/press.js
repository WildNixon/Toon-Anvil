/**
 * A tap is down and up on the same button. Drawn again in between, by news from
 * the table, the browser drops the tap: the save was never sent, and nobody was
 * told. Here the tap goes to the new button, but only when it is the same one
 * for certain, with the same hero in hand: the same words on it, and either the
 * name the screen gave it (data-keep) or the same place and words around it.
 */

import { getState } from '../core/store.js';

const LATE = 400;       // ms in which a phone may still bring the click itself

const about = (b) => {
  const r = b.getBoundingClientRect();
  // Four up: the words around it say whose it is. "Cast" stands beside many a spell.
  let box = b;
  for (let i = 0; i < 4 && box.parentElement && box.parentElement !== document.body; i += 1) box = box.parentElement;
  return { place: [r.left, r.top, r.width, r.height].map(Math.round).join(), around: box.textContent,
    self: `${getState().character?.id}|${b.outerHTML}`, named: Boolean(b.dataset.keep) };
};
const buttonAt = (e) => document.elementFromPoint(e.clientX, e.clientY)?.closest('button');

let down = null;        // { node, id, place, around, self } under the finger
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
    // Its data-keep is part of the button itself. The numbers beside a command change all through a fight.
    if (is.self !== was.self || !(is.named || (is.place === was.place && is.around === was.around))) return;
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
