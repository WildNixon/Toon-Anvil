/**
 * A handout in somebody's hands: its picture and its text over the whole screen.
 *
 * openHandout() is the viewer, for every road to it: the notes, the Chronicle,
 * and "Show it now". hear() is a player's phone listening for that last one.
 * It hears that some page changed and never which, and asks for the names of
 * those it may read, with when each was given to it.
 *
 * It comes up by itself only within a minute of being shown, and never over
 * somebody who is typing, rolling or answering a question: they get one quiet
 * line instead, which stays until they act on it. Taken back, it closes.
 */

import { el, md } from '../core/store.js';
import { db } from '../core/db.js';
import { partsOf } from '../core/pages.js';
import { mapView, pictureOf } from './map.js';

const NOW = 60;                  // seconds after which it waits in the notes

/** As ui/map.js wants it: here the page holds the picture, or says where it is. */
const asRecord = (page) => ({ name: page.name || 'Handout', pins: [],
  ...(typeof page.picture === 'string' ? { image: page.picture } : { picture: page.picture }) });
export const hasPicture = (page) => (typeof page.picture === 'string' ? page.picture.startsWith('data:image/')
  : Boolean(page.picture?.url));

/** Its picture, small, in a screen that is otherwise words. */
export function thumb(page, more = {}) {
  const img = el('img', { alt: `Picture: ${page.name || 'handout'}`, ...more });
  Promise.resolve(pictureOf(asRecord(page))).then((src) => { img.src = src; }, () => {
    img.replaceWith(el('p', { class: 'muted' }, 'The picture did not load.'));
  });
  return img;
}

let open = null;                 // { id, says, close }
let notice = null;               // { id, node }

const says = (page) => JSON.stringify([page.name, page.picture?.url || page.picture, partsOf(page).map((p) => p.text)]);

/** Put it on this screen. Another one that is open makes way. */
export function openHandout(page) {
  const from = open ? open.from : document.activeElement;
  open?.close(false);
  if (notice?.id === page.id) dropNotice();
  const text = partsOf(page).map((p) => p.text.trim()).filter(Boolean);
  const shut = el('button', { class: 'act handout-shut', onClick: () => close() }, 'Close');
  const box = el('div', { class: `handout${hasPicture(page) ? '' : ' is-words'}`, role: 'dialog', 'aria-modal': 'true',
    'aria-label': page.name || 'Handout' },
  el('div', { class: 'handout-head' }, el('h2', {}, page.name || 'Handout'), shut));
  const keys = (e) => {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }
    if (e.key !== 'Tab') return;
    const stops = [...box.querySelectorAll('button, [tabindex="0"]')];
    const [first, last] = [stops[0], stops.at(-1)];
    const at = document.activeElement;
    if (box.contains(at) && at !== (e.shiftKey ? first : last)) return;
    e.preventDefault();
    (e.shiftKey ? last : first).focus();
  };
  function close(back = true) {
    document.removeEventListener('keydown', keys, true);
    box.remove();
    open = null;
    if (back && from?.isConnected) from.focus({ preventScroll: true });
  }
  document.addEventListener('keydown', keys, true);
  document.body.append(box);
  if (hasPicture(page)) mapView(box, { record: asRecord(page), fit: true });
  if (text.length) box.append(el('div', { class: 'handout-text', tabindex: '0', html: text.map(md).join('') }));
  open = { id: page.id, says: says(page), close, from };
  shut.focus({ preventScroll: true });
}

/* ---- a phone that is told of one ---- */

const had = new Set();           // each time one is shown is shown once
let held = false;                // a finger or a mouse button is down
window.addEventListener('pointerdown', () => { held = true; }, true);
for (const up of ['pointerup', 'pointercancel']) window.addEventListener(up, () => { held = false; }, true);

/** Is this person in the middle of something a full screen would take away? */
function busy() {
  const at = document.activeElement;
  const typing = at?.isContentEditable || at?.matches?.('textarea, select, input:not([type=checkbox], [type=radio], [type=button])');
  return Boolean(typing || held || document.querySelector(
    '.rollcard, .moment, .levelup-overlay, .sheet-backdrop, dialog[open], [role=dialog]:not(.handout)'));
}

function dropNotice() { notice?.node.remove(); notice = null; }

function tellQuietly(page) {
  dropNotice();
  const node = el('div', { class: 'handout-notice', role: 'status' },
    el('span', {}, 'The DM is showing you: ', el('strong', {}, page.name || 'a handout')),
    el('button', { class: 'act small', onClick: async () => {
      const now = await db.get('pages', page.id).catch(() => page);
      dropNotice();
      if (now) openHandout(now);
    } }, 'Look'),
    el('button', { class: 'act ghost small', onClick: dropNotice }, 'Later'));
  document.body.append(node);
  notice = { id: page.id, node };
}

/** The pages changed. Which ones is told to nobody by name, so a phone looks. */
export async function hear() {
  const all = await db.lightPages().catch(() => null);
  if (!all) return;                        // not read is not gone
  const fresh = all.filter((p) => p.given?.id && !had.has(p.given.id)
    && p.given.ago !== undefined && p.given.ago <= NOW).sort((a, b) => a.given.ago - b.given.ago);
  for (const p of fresh) had.add(p.given.id);
  const it = open?.id;
  const now = async (id) => (all.some((p) => p.id === id) ? db.get('pages', id).catch(() => null) : undefined);

  // One that is up may have been changed or taken back.
  if (notice && !all.some((p) => p.id === notice.id)) dropNotice();
  if (it && it !== fresh[0]?.id) {
    const page = await now(it);
    if (open?.id === it && page !== null) {
      if (!page) open.close(); else if (says(page) !== open.says) openHandout(page);
    }
  }
  const page = fresh[0] && await now(fresh[0].id);
  if (page) { if (busy()) tellQuietly(page); else openHandout(page); }
}
