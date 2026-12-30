/**
 * How wide the columns of the DM's Screen are, and whether the side is folded.
 *
 * Between two columns stands a handle: drag it, or move it with the arrow keys
 * when it has the focus. A double press puts it back. B, or the button in the
 * row of the scene, folds the side column away and brings it back; what waits
 * there is said on the button. This computer remembers all of it, a laptop's
 * widths apart from a large screen's.
 *
 * No column gets so narrow that something in it breaks: LIMITS, and what the
 * work itself must have. In a window that is too small for what was chosen the
 * columns give way, and what was chosen is kept for the next one.
 */

import { el } from '../../core/store.js';
import { isDesk, isLarge } from './desk-fit.js';

const KEY = 'toonanvil.desk';
const STEP = 16;
const LIMITS = { side: { least: 270, most: 460, usual: { laptop: 320, large: 340 } }, read: { least: 320, most: 620, usual: { laptop: 460, large: 460 } } };
const WORK = 700;                // what stays for the work, whatever is dragged
const TIGHT = 850;               // under it a row of the fight stands closer (desk-fit.css)
const HANDLE = 16;        // as wide as the gap it stands in (desk-fit.css)

const saved = () => { try { const got = JSON.parse(localStorage.getItem(KEY)); return got && typeof got === 'object' ? got : {}; } catch { return {}; } };
const kept = saved();
const kind = () => (isLarge() ? 'large' : 'laptop');
const mine = (all = kept) => (all[kind()] && typeof all[kind()] === 'object' ? all[kind()] : (all[kind()] = {}));
/** Only what was changed: another window of the DM's may have saved the rest since. */
function remember(what) {
  const all = saved();
  mine(all)[what] = mine()[what];
  try { localStorage.setItem(KEY, JSON.stringify(all)); } catch { /* it opens as usual */ }
}

let box = null;                  // the element the widths hang on. It stays while its inside is drawn again
let waits = 0;

const hasRead = () => Boolean(box?.querySelector('.desk-read'));
export const isShut = () => Boolean(mine().shut);
const wish = (which) => { const { least, most, usual } = LIMITS[which]; const n = Number(mine()[which]); return Math.max(least, Math.min(most, Number.isFinite(n) && n > 0 ? n : usual[kind()])); };

/** The widths as they fit into this window. */
function widths() {
  const all = box?.querySelector('.desk')?.clientWidth || 0;
  const read = hasRead() ? wish('read') : 0;
  const side = isShut() ? 0 : wish('side');
  const room = all - WORK - (read ? HANDLE : 0) - (side ? HANDLE : 0);
  let over = Math.max(0, read + side - room);
  const less = (now, which) => { const by = Math.min(over, Math.max(0, now - LIMITS[which].least)); over -= by; return now - by; };
  const r = read && less(read, 'read');
  return { read: r, side: side && less(side, 'side'), room };
}

let head = null;
/** How tall the head of the page is now, with whatever rows stand in it: the columns stick under it (screen.css). */
function underHead() {
  const now = document.querySelector('.chrome');
  if (!now || now === head) return;
  head = now;
  const say = () => document.documentElement.style.setProperty('--bars', `${head.offsetHeight}px`);
  new ResizeObserver(say).observe(head);
  say();
}

/** Put them on the screen, and tell the handles where they stand. */
export function fit(host = box) {
  box = host;
  underHead();
  if (!box || !isDesk()) return;
  const now = widths();
  box.style.setProperty('--side-w', `${now.side}px`);
  box.style.setProperty('--read-w', `${now.read}px`);
  const desk = box.querySelector('.desk');
  desk?.classList.toggle('is-side-shut', isShut());
  desk?.classList.toggle('is-tight', desk.querySelector('.desk-middle').clientWidth < TIGHT);
  for (const h of box.querySelectorAll('.desk-handle')) {
    const which = h.dataset.column;
    const { least, most } = LIMITS[which];
    const other = which === 'side' ? now.read : now.side;
    h.setAttribute('aria-valuemin', String(least));
    h.setAttribute('aria-valuemax', String(Math.max(least, Math.min(most, now.room - other))));
    h.setAttribute('aria-valuenow', String(now[which]));
    h.setAttribute('aria-valuetext', `${now[which]} pixels wide`);
  }
  tell();
}

function set(which, width) {
  const h = box?.querySelector(`.desk-handle[data-column="${which}"]`);
  const most = Number(h?.getAttribute('aria-valuemax')) || LIMITS[which].most;
  mine()[which] = Math.round(Math.max(LIMITS[which].least, Math.min(most, width)));
  fit();
}
const back = (which) => { delete mine()[which]; remember(which); fit(); };

let drag = null;                 // { which, x, was }: it goes on when the screen is drawn meanwhile
document.addEventListener('pointermove', (e) => {
  if (!drag) return;
  // To the left makes the column on the right of the handle wider.
  set(drag.which, drag.was + drag.x - e.clientX);
});
for (const end of ['pointerup', 'pointercancel']) {
  document.addEventListener(end, () => {
    if (!drag) return;
    const { which } = drag;
    drag = null;
    document.documentElement.classList.remove('is-dragging-column');
    remember(which);
  });
}

/** What stands left of a column. */
export function handle(which) {
  const name = { side: 'Width of the side column', read: 'Width of what you read' }[which];
  return el('div', { class: 'desk-handle', role: 'separator', tabindex: '0', 'aria-orientation': 'vertical', 'aria-label': name, 'data-column': which, 'data-keep': `column:${which}`,
    title: 'Drag it, or use the left and right arrow keys. A double press puts it back.',
    onPointerdown: (e) => {
      if (e.button) return;
      e.preventDefault();        // no words are marked on the way
      e.currentTarget.focus({ preventScroll: true });
      drag = { which, x: e.clientX, was: widths()[which] };
      document.documentElement.classList.add('is-dragging-column');
    },
    onDblclick: () => { drag = null; back(which); },
    onKeydown: (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const now = widths()[which];
      const to = { ArrowLeft: now + STEP, ArrowRight: now - STEP, Home: LIMITS[which].least, End: LIMITS[which].most }[e.key];
      if (to === undefined) return;
      e.preventDefault();
      e.stopPropagation();
      set(which, to);
      remember(which);
    } });
}

/* ---- the side, folded ---- */

export function shut(yes) {
  if (yes === isShut() || !box || !isDesk()) return;
  mine().shut = yes;
  remember('shut');
  fit();
}
/** B, and the button. False where there is no side column. */
export function toggle() {
  if (!box || !isDesk()) return false;
  shut(!isShut());
  return true;
}

/** How many wait for the DM there. It is said on the button when the side is folded. */
export function sideWaits(n) { waits = n; tell(); }
function tell() {
  const b = box?.querySelector('[data-keep="scr:side"]');
  if (!b) return;
  const words = isShut() ? `Show the side${waits ? `: ${waits} wait${waits === 1 ? 's' : ''} for you` : ''}` : 'Fold the side';
  if (b.textContent !== words) b.textContent = words;
  b.setAttribute('aria-expanded', String(!isShut()));
  b.classList.toggle('is-asked', isShut() && waits > 0);
}
export const foldButton = () => el('button', { type: 'button', class: 'act ghost small scr-side', 'data-keep': 'scr:side', 'data-key': 'B', 'aria-keyshortcuts': 'B', onClick: () => toggle() }, 'Fold the side');

// Something was put there for the DM to read or to press: it is no use folded away. What is looked up may stand in the third column.
document.addEventListener('side-wanted', (e) => { if (box?.isConnected && !(e.detail === 'beside' && hasRead())) shut(false); });
globalThis.addEventListener?.('resize', () => { if (box?.isConnected) fit(); });
