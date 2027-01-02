/**
 * A tap is down and up on the same button. Drawn again in between, by news from
 * the table, the browser drops the tap: the save was never sent, and nobody was
 * told. Here the tap goes to the new button, but only when it is the same one
 * for certain, with the same hero in hand: the same words on it, and the same
 * place and words around it. The line that opens a fold is pressed like a button,
 * so it counts as one. So does a tick, and so does a press of Space, which is
 * done when the key comes up.
 *
 * Where numbers beside a button change all the time, the button can say what it
 * does in full in data-press: the fight, the turn, the target. Then that counts
 * in place of what stands around it. A box can say it for all the buttons in it,
 * when no two of them read the same. data-keep is not enough for this: it names
 * a place for the focus, and "Next turn" has the same one on every turn.
 */

import { getState } from '../core/store.js';

const WAIT = 60;        // ms: a browser that brings the click itself has done so by then
const LATE = 1000;     // and a screen reader may click with no finger down: that one counts again

const about = (b) => {
  const r = b.getBoundingClientRect();
  // Four up: the words around it say whose it is. "Cast" stands beside many a spell.
  let box = b;
  for (let i = 0; i < 4 && box.parentElement && box.parentElement !== document.body; i += 1) box = box.parentElement;
  const set = [...box.querySelectorAll('input, select, textarea, [aria-pressed]')]
    .map((n) => n.getAttribute('aria-pressed') ?? (n.type === 'checkbox' || n.type === 'radio' ? n.checked : n.value));
  return { self: `${getState().character?.id}|${b.outerHTML}`,
    around: b.closest('[data-press]')?.dataset.press || JSON.stringify([r.left, r.top, r.width, r.height].map(Math.round).concat(box.textContent, set)) };
};

/** A tick says what it is for in its data-keep. It is the same one while that, the words beside it and the tick itself are as they were. */
const TICK = 'input[type=checkbox], input[type=radio]';
const aboutTick = (n) => (n.dataset.keep
  ? { self: `${getState().character?.id}|${n.dataset.keep}|${n.value}|${n.checked}`, around: (n.closest('label') || n.parentElement)?.textContent || '' }
  : { ...about(n), self: `${getState().character?.id}|${n.outerHTML}|${n.checked}` });
const what = (n) => (n.matches(TICK) ? aboutTick(n) : about(n));
const same = (a, b) => a.self === b.self && a.around === b.around;

let down = null;        // { node, id, self, around } under the finger
let timer = 0;          // a tap that waits to be given
let given = false;      // it was, and a click of the browser's own is one too many

/** The button, the line of a fold or the tick that was pressed. A link or a box to type in that stands in such a line is itself. */
const pressed = (at) => {
  const n = at?.closest?.('button, summary, a, input, select, textarea, label');
  if (n?.matches('label')) return n.control?.matches(TICK) ? n.control : null;
  return n?.matches(`button, summary, ${TICK}`) ? n : null;
};

export function watchPresses() {
  const fresh = () => { clearTimeout(timer); timer = 0; given = false; };
  /** To the one that stands there now, if the browser does not bring the press itself. */
  const giveOn = (was, find) => {
    timer = setTimeout(() => {
      timer = 0;
      const now = find();
      if (!now || now.disabled || !same(what(now), was)) return;
      given = true;
      now.click();
      timer = setTimeout(fresh, LATE);
    }, WAIT);
  };
  window.addEventListener('pointerdown', (e) => {
    fresh();
    const node = e.isPrimary && e.button === 0 ? pressed(e.target) : null;
    down = node ? { node, id: e.pointerId, ...what(node) } : null;
  }, true);
  window.addEventListener('pointercancel', () => { down = null; }, true);
  window.addEventListener('pointerup', (e) => {
    const was = down;
    down = null;
    if (!was || was.id !== e.pointerId || was.node.isConnected) return;
    const { clientX: x, clientY: y } = e;
    giveOn(was, () => pressed(document.elementFromPoint(x, y)));
  }, true);
  // Space goes to what has the focus, and a redraw gives that back. Enter is done at once, and is never lost.
  // Last of all, so that whoever took this Space for itself has said so.
  let key = null;
  window.addEventListener('keydown', (e) => {
    if (e.key === ' ' && e.repeat) return;
    key = null;
    if (e.key !== ' ' || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
    const node = e.target?.matches?.(`button, summary, ${TICK}`) ? e.target : null;
    if (!node) return;
    fresh();
    key = { node, ...what(node) };
  });
  window.addEventListener('keyup', (e) => {
    if (e.key !== ' ') return;
    const was = key;
    key = null;
    if (was && !was.node.isConnected && !e.defaultPrevented) giveOn(was, () => pressed(document.activeElement));
  });
  window.addEventListener('click', (e) => {
    if (!e.isTrusted) return;                   // the app's own
    // A key has no detail, and is a press of its own. Any other is the tap that was given already,
    // wherever it lands: the screen may be another one by now.
    if (given && e.detail) {
      e.stopImmediatePropagation();
      e.preventDefault();
    } else if (timer && !given) fresh();        // it came by itself, so nothing is given
  }, true);
}

// Leaving a field by pressing a button must not redraw the button away under the
// finger: what follows a change waits until the press is over.
let isDown = false;
let letGo = 0;
const waiting = new Set();
const work = () => { if (isDown) return; const all = [...waiting]; waiting.clear(); all.forEach((fn) => fn()); };
const settled = () => { clearTimeout(letGo); letGo = setTimeout(() => { isDown = false; work(); }, 30); };
if (typeof window !== 'undefined') {
  document.addEventListener('pointerdown', (e) => { if (e.button) return; clearTimeout(letGo); isDown = true; }, true);
  for (const over of ['pointerup', 'pointercancel']) document.addEventListener(over, settled, true);
  window.addEventListener('blur', settled);
}                       // the readers are also asked without a page (tests in Node)
/** Do this now, or when the finger is up. The same function asked for twice is done once. */
export function afterPress(fn) { waiting.add(fn); if (!isDown) setTimeout(work); }
