/**
 * The fighter the DM's hand is on: the keys, the small menu and the bar under
 * the list are all about this one. Nobody picked is whoever's turn it is, and
 * the pick ends when the turn moves on (fight-bar.js).
 *
 * A row says who it is by the key of its "More" (runner.js), so nothing here
 * keeps a second list of the fight.
 */

let picked = null;           // by id
let healing = null;          // whose amount heals when Enter is pressed: H opened it, and not D

export const at = (box, what, id) => box.querySelector(`[data-keep="${what}:${CSS.escape(id)}"]`);
export const rowsOf = (box) => [...box.querySelectorAll('[data-keep^="more:"]')].map((b) => ({ id: b.dataset.keep.slice(5), row: b.closest('.combatant') || b.closest('li') || b.parentElement.parentElement }));

export const pick = (id) => { picked = id; };
export const pickedId = () => picked;
export function pickedIn(box) {
  const rows = rowsOf(box);
  return rows.find((r) => r.id === picked) || rows.find((r) => r.row.matches('.is-turn, .active, [aria-current]')) || rows[0] || null;
}

const HINTS = [['fight:next', 'N'], ['scr:step:-1', '['], ['scr:step:1', ']']];
/** Say on the buttons which key they have, and show who is picked, in the list and under it. */
export function mark(box) {
  for (const [keep, key] of HINTS) for (const [k, v] of [['data-key', key], ['aria-keyshortcuts', key]]) box.querySelector(`[data-keep="${keep}"]`)?.setAttribute(k, v);
  box.querySelector('.call-start button')?.setAttribute('data-key', 'S');
  const who = pickedIn(box);
  for (const { id, row } of rowsOf(box)) {
    const here = id === who?.id;
    row.classList.toggle('is-picked', here);
    for (const [what, key] of [['hit', 'D'], ['heal', 'H'], ['more', 'C']]) {
      const b = at(box, what, id);
      if (here) { b?.setAttribute('data-key', key); b?.setAttribute('aria-keyshortcuts', key); } else { b?.removeAttribute('data-key'); b?.removeAttribute('aria-keyshortcuts'); }
    }
  }
  for (const b of box.querySelectorAll('.turn-one')) b.classList.toggle('is-picked', b.dataset.who === who?.id);
  const bar = box.querySelector('[data-fight-bar]');
  if (bar && bar.dataset.about !== who?.id) bar.paint();
}

/** How much of the window's foot the bar covers: a row that is brought into sight stops above it (screen.css). */
export function tellBar(box) {
  const bar = box?.querySelector('[data-fight-bar]');
  bar?.parentElement.style.setProperty('--bar', `${bar.offsetHeight}px`);
}
/** Bring their row into sight. The bar is as high as what they can do, so it is measured now. */
export function inSight(box, row) {
  tellBar(box);
  row?.scrollIntoView({ block: 'nearest' });
}

/** The hand in the field for hit points. Enter then hits, or heals after "Heal". */
export function handIn(box, id, heals) {
  const field = at(box, 'amount', id);
  if (!field) return false;
  field.focus();
  field.select?.();
  healing = heals ? id : null;
  return true;
}
/** Does Enter heal in the field of this one? Asked once: the next Enter is a hit again. */
export function healsNow(id) { const was = healing === id; healing = null; return was; }
/** The focus is somewhere else now. */
export const leftField = (keep) => { if (keep !== `amount:${healing}`) healing = null; };
