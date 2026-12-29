/**
 * The keys of the DM's desk. Each one presses a button that is there, or puts
 * the hand in a field that is there: nothing can be done by a key alone. None
 * of them works while somebody types, or while a sheet is open.
 *
 *   1 to 5   the five tabs          N   next turn
 *   D  damage    H  heal    C  conditions    E  give an effect     for the row that is picked
 *   S  call for a save              arrows up and down   pick a row
 *   A  the helper's box, unfolded if it was not
 *
 * Space, the next thing, is the row's own key: ui/life-row.js. Enter, R and Esc are
 * those of a draft that has the hand: draft-keys.js.
 */

import { TABS } from '../../core/screen.js';

let picked = null;           // the fighter the keys are about, by id. None: whose turn it is
const PLACES = { main: '1', combat: '2', out: '3', talk: '4', campaign: '5' };

const at = (box, what, id) => box.querySelector(`[data-keep="${what}:${CSS.escape(id)}"]`);
const rowsOf = (box) => [...box.querySelectorAll('[data-keep^="more:"]')].map((b) => ({ id: b.dataset.keep.slice(5), row: b.closest('.combatant') || b.closest('li') || b.parentElement.parentElement }));

/** Who the keys are about. */
export function pickedIn(box) {
  const rows = rowsOf(box);
  return rows.find((r) => r.id === picked) || rows.find((r) => r.row.matches('.is-turn, .active, [aria-current]')) || rows[0] || null;
}
export const pick = (id) => { picked = id; };

const HINTS = [['fight:next', 'N']];
/** Say on the buttons which key they have, and show who is picked. */
export function mark(box) {
  for (const [keep, key] of HINTS) box.querySelector(`[data-keep="${keep}"]`)?.setAttribute('data-key', key);
  const save = [...box.querySelectorAll('.call-start button')][0];
  save?.setAttribute('data-key', 'S');
  const who = pickedIn(box);
  for (const { id, row } of rowsOf(box)) {
    const here = id === who?.id;
    row.classList.toggle('is-picked', here);
    for (const [what, key] of [['hit', 'D'], ['heal', 'H'], ['more', 'C']]) {
      const b = at(box, what, id);
      if (here) { b?.setAttribute('data-key', key); b?.setAttribute('aria-keyshortcuts', key); } else { b?.removeAttribute('data-key'); b?.removeAttribute('aria-keyshortcuts'); }
    }
  }
}

export const typing = (n) => Boolean(n?.isContentEditable || n?.matches?.('textarea, select, input:not([type=checkbox], [type=radio], [type=button])'));

/** `box()` is the desk while it is on the screen, or null. `go` opens a tab. */
export function listen(box, go) {
  let healing = null;        // H was pressed: Enter in the field heals
  document.addEventListener('keydown', (e) => {
    const here = box();
    if (!here || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
    if (typing(e.target)) {
      // Enter in the amount is a hit, and after H it heals.
      const [what, id] = [e.target.dataset.keep?.slice(0, 7), e.target.dataset.keep?.slice(7)];
      if (e.key !== 'Enter' || what !== 'amount:' || !here.contains(e.target)) return;
      e.preventDefault();
      e.stopPropagation();
      const does = at(here, healing === id ? 'heal' : 'hit', id);
      healing = null;
      if (Number(e.target.value) > 0) does?.click();
      return;
    }
    if (document.querySelector('.sheet-backdrop, dialog[open], [role=dialog]')) return;
    const did = press(here, e.key.length === 1 ? e.key.toLowerCase() : e.key);
    if (did) e.preventDefault();
  }, true);
  document.addEventListener('focusin', (e) => { if (e.target.dataset?.keep !== `amount:${healing}`) healing = null; });
  document.addEventListener('pointerdown', (e) => {
    const here = box();
    const hit = here && rowsOf(here).find((r) => r.row.contains(e.target));
    if (hit) { picked = hit.id; mark(here); }
  });

  function press(here, key) {
    const tab = Object.keys(PLACES).find((id) => PLACES[id] === key);
    if (tab && tab in TABS) { go(tab); return true; }
    const click = (n) => { if (!n || n.disabled) return false; n.click(); return true; };
    if (key === 'n') return click(here.querySelector('[data-keep="fight:next"]'));
    if (key === 's') return click(here.querySelector('.call-start button'));
    if (key === 'a') {
      const fold = here.querySelector('[data-keep="helper:fold"]');
      if (fold?.getAttribute('aria-expanded') === 'false') fold.click();
      const to = here.querySelector('[data-keep="helper:ask"]') || fold;
      to?.scrollIntoView({ block: 'nearest' });
      to?.focus({ preventScroll: true });
      return Boolean(to);
    }
    const who = pickedIn(here);
    if (!who) return false;
    if (key === 'ArrowDown' || key === 'ArrowUp') {
      const rows = rowsOf(here);
      const to = rows[rows.findIndex((r) => r.id === who.id) + (key === 'ArrowDown' ? 1 : -1)];
      // Arrows move the page anywhere but among the rows of a fight.
      if (!to || !here.querySelector('.is-picked')) return false;
      picked = to.id;
      mark(here);
      to.row.scrollIntoView({ block: 'nearest' });
      return true;
    }
    if (key === 'd' || key === 'h') {
      const field = at(here, 'amount', who.id);
      if (!field) return false;
      field.focus();
      field.select?.();
      healing = key === 'h' ? who.id : null;
      return true;
    }
    if (key === 'c') {
      const more = at(here, 'more', who.id);
      if (more?.getAttribute('aria-expanded') !== 'true') more?.click();
      queueMicrotask(() => pickedIn(box() || here)?.row.querySelector('.c-more button')?.focus());
      return Boolean(more);
    }
    if (key === 'e') return click(at(here, 'give', who.id) || here.querySelector('[data-keep="fight:give"]'));
    return false;
  }
}
