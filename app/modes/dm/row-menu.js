/**
 * A right click on a fighter: what the DM does with one, where the hand is.
 * On a keyboard it is the menu key, or Shift and F10. Every line presses a
 * button that is there, or opens what is a click away: a short way only.
 */

import { el, toast } from '../../core/store.js';
import * as session from '../../core/session.js';
import { write } from '../../ui/words.js';
import { mark, pick } from './desk-keys.js';
import { state } from './runner.js';
import { openMonster } from './shared.js';

let menu = null;
function shut(back = true) {
  if (!menu) return;
  const { node, from } = menu;
  menu = null;
  node.remove();
  if (back && from?.isConnected) from.focus({ preventScroll: true });
}

const idOf = (row) => row.querySelector('[data-keep^="more:"]')?.dataset.keep.slice(5);

function linesFor(box, row, id) {
  const c = state.combatants.find((x) => x.id === id);
  const at = (what) => box.querySelector(`[data-keep="${what}:${CSS.escape(id)}"]`);
  const field = () => { const f = at('amount'); f?.focus(); f?.select?.(); };
  const seated = c?.characterId && (session.current()?.profiles || []).some((p) => p.role === 'player' && p.characterIds?.includes(c.characterId));
  return [
    at('amount') && ['Damage or healing', field],
    at('more') && ['Conditions and more', () => { const more = at('more'); if (more.getAttribute('aria-expanded') !== 'true') more.click(); }],
    c?.monsterId && ['Read the stat block', () => openMonster(c.monsterId)],
    session.isOpen() && seated && ['A word to their player', () => write(c.characterId)],
  ].filter(Boolean);
}

function open(box, row, id, x, y) {
  shut(false);
  pick(id);
  mark(box);
  const lines = linesFor(box, row, id);
  if (!lines.length) { toast('Nothing to do with this one here', 'warn'); return; }
  const from = document.activeElement;
  const node = el('div', { class: 'row-menu', role: 'menu', 'aria-label': state.combatants.find((c) => c.id === id)?.name || 'Fighter' },
    lines.map(([words, run]) => el('button', { type: 'button', role: 'menuitem', tabindex: '-1', onClick: () => { shut(); run(); } }, words)));
  menu = { node, from };
  document.body.append(node);
  const r = node.getBoundingClientRect();
  node.style.left = `${Math.max(8, Math.min(x, innerWidth - r.width - 8))}px`;
  node.style.top = `${Math.max(8, Math.min(y, innerHeight - r.height - 8))}px`;
  node.firstChild.focus();
  node.addEventListener('keydown', (e) => {
    const all = [...node.children];
    const to = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (to) all[(all.indexOf(document.activeElement) + to + all.length) % all.length].focus();
    else if (e.key === 'Home') all[0].focus();
    else if (e.key === 'End') all.at(-1).focus();
    else if (e.key === 'Escape' || e.key === 'Tab') shut();
    else return;
    e.preventDefault();
    e.stopPropagation();
  });
}

/** `box()` is the desk while it is on the screen, or null. */
export function listen(box) {
  document.addEventListener('contextmenu', (e) => {
    const here = box();
    const row = here && e.target.closest?.('.combatant');
    // In a field the browser's own menu is wanted: paste, and spelling.
    if (!row || !here.contains(row) || e.target.closest('input, textarea, select, a')) return;
    const id = idOf(row);
    if (!id) return;
    e.preventDefault();
    const r = e.target.getBoundingClientRect();
    open(here, row, id, e.clientX || r.left, e.clientY || r.bottom);
  });
  document.addEventListener('pointerdown', (e) => { if (menu && !menu.node.contains(e.target)) shut(false); }, true);
  window.addEventListener('scroll', () => shut(false), { capture: true, passive: true });
  window.addEventListener('hashchange', () => shut(false));
}
