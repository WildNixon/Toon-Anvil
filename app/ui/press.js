/**
 * A tap is down and up on the same button. Drawn again in between, by news from
 * the table, the browser drops the tap: the save was never sent, and nobody was
 * told. Here the tap goes to the new button, but only when it is the same one
 * for certain, with the same hero in hand: the same words on it, and the same
 * place and words around it.
 *
 * Where numbers beside a button change all the time, the button can say what it
 * does in full in data-press: the fight, the turn, the target. Then that counts
 * in place of what stands around it. data-keep is not enough for this: it names
 * a place for the focus, and "Next turn" has the same one on every turn.
 */

import { getState } from '../core/store.js';

const WAIT = 60;        // ms: a browser that brings the click itself has done so by then

const about = (b) => {
  const r = b.getBoundingClientRect();
  // Four up: the words around it say whose it is. "Cast" stands beside many a spell.
  let box = b;
  for (let i = 0; i < 4 && box.parentElement && box.parentElement !== document.body; i += 1) box = box.parentElement;
  const set = [...box.querySelectorAll('input, select, textarea, [aria-pressed]')]
    .map((n) => n.getAttribute('aria-pressed') ?? (n.type === 'checkbox' || n.type === 'radio' ? n.checked : n.value));
  return { self: `${getState().character?.id}|${b.outerHTML}`,
    around: b.dataset.press || JSON.stringify([r.left, r.top, r.width, r.height].map(Math.round).concat(box.textContent, set)) };
};

let down = null;        // { node, id, self, around } under the finger
let timer = 0;          // a tap that waits to be given
let given = false;      // it was, and a click of the browser's own is one too many

export function watchPresses() {
  const fresh = () => { clearTimeout(timer); timer = 0; given = false; };
  window.addEventListener('pointerdown', (e) => {
    fresh();
    const node = e.isPrimary && e.button === 0 ? e.target.closest?.('button') : null;
    down = node ? { node, id: e.pointerId, ...about(node) } : null;
  }, true);
  window.addEventListener('pointercancel', () => { down = null; }, true);
  window.addEventListener('pointerup', (e) => {
    const was = down;
    down = null;
    if (!was || was.id !== e.pointerId || was.node.isConnected) return;
    const { clientX: x, clientY: y } = e;
    timer = setTimeout(() => {
      timer = 0;
      const now = document.elementFromPoint(x, y)?.closest('button');
      if (!now || now.disabled) return;
      const is = about(now);
      if (is.self !== was.self || is.around !== was.around) return;
      given = true;
      now.click();
    }, WAIT);
  }, true);
  window.addEventListener('click', (e) => {
    if (!e.isTrusted || !e.detail) return;      // a key, or a click of the app's own
    if (given) {                                // wherever it lands: the screen may be another one by now
      e.stopImmediatePropagation();
      e.preventDefault();
    } else if (timer) fresh();                  // the browser brought it, so nothing is given
  }, true);
}
