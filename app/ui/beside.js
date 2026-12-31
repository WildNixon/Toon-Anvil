/**
 * What the DM looks up and keeps in sight beside the work: a monster, a rule, a
 * person. One at a time, on the right side of the desk. Escape puts it away and
 * gives the keys back to where they were.
 *
 * On a screen too narrow for a right side there is no "beside": isWide() says
 * so, and whoever asks shows it over the screen as before.
 */

import { el, fromItsTop, keepsPlace } from '../core/store.js';

const WIDE = window.matchMedia('(min-width: 1200px)');
const hosts = new Set();
let kept = null;             // { title, node, back, place }
let puts = 0;

/** Is there a right side, and is it on this screen? */
export const isWide = () => WIDE.matches && [...hosts].some((h) => h.isConnected);

function paint(host) {
  host.hidden = !kept;
  if (kept && host.dataset.scroll !== kept.place) { host.scrollTop = 0; keepsPlace(kept.place, host); }
  host.replaceChildren(...(kept ? [el('div', { class: 'beside-head' }, el('h2', {}, kept.title),
    el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'beside:shut', 'aria-keyshortcuts': 'Escape', onClick: () => shut() }, 'Put away')),
  el('div', { class: 'beside-text', tabindex: '0' }, kept.node)] : []));
}
function paintAll() {
  for (const h of [...hosts]) if (h.isConnected) paint(h); else hosts.delete(h);
}

/** Put it beside the work. `node` is moved there, not copied. */
export function putBeside(title, node) {
  const from = document.activeElement;
  if (kept) fromItsTop(kept.place);
  kept = { title, node, back: from && from !== document.body ? from : kept?.back || null, place: `beside:${puts += 1}` };
  paintAll();
  document.dispatchEvent(new CustomEvent('side-wanted', { detail: 'beside' }));      // the desk may have its side folded (dm/columns.js)
  document.querySelector('.beside-text')?.focus({ preventScroll: true });
}

export function shut() {
  const back = kept?.back;
  if (kept) fromItsTop(kept.place);
  kept = null;
  paintAll();
  if (back?.isConnected) back.focus({ preventScroll: true });
}

/** Where it stands. A screen that draws itself again asks for this again, and what was open is still there. */
export function besidePlace() {
  const host = el('section', { class: 'panel rivets beside', 'aria-label': 'Looked up' });
  hosts.add(host);
  paint(host);
  return host;
}

document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape' || e.defaultPrevented || !kept || !isWide()) return;
  // A sheet or a box over the screen has the key first.
  if (document.querySelector('.sheet-backdrop, dialog[open], [role=dialog]')) return;
  if (e.target.matches?.('input, textarea, select')) return;
  e.preventDefault();
  shut();
});
