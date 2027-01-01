/**
 * The small menu of a fighter, where the hand is: Harm, Heal, Condition,
 * Reaction, Move, Notes. A press on a name opens it, the right button anywhere
 * on the row, and on a keyboard the menu key, or Shift and F10. With Shift held
 * the right button brings the browser's own menu, as it does everywhere else.
 *
 * ACTS is the one list of the six. The menu, the bar under the fight
 * (fight-bar.js) and the keys (desk-keys.js) all go by it, and each of them
 * presses a button of the row or puts the hand in its field: runner.js and
 * fightdesk.js do the thing itself, and there is no second way to do it.
 */

import { el, toast } from '../../core/store.js';
import { askSheet, keepFocus } from '../../ui/kit.js';
import { write } from '../../ui/words.js';
import { card, fighter } from './fighter.js';
import { at, handIn, inSight, mark, pick } from './picked.js';
import { setNote, state } from './runner.js';
import { openEntry, openMonster } from './shared.js';
import { isSeated } from '../../core/words.js';
import { NAMES, about } from './pointing.js';
import * as lanes from './lanes.js';

const REST_MS = 350;
const press = (n) => { if (!n || n.disabled) return false; n.click(); return true; };

export const ACTS = [
  { id: 'harm', key: 'D', label: 'Harm', says: 'Harm: type how much, then Enter', run: (box, id) => handIn(box, id, false) },
  { id: 'heal', key: 'H', label: 'Heal', says: 'Heal: type how much, then Enter', run: (box, id) => handIn(box, id, true) },
  { id: 'condition', key: 'C', label: 'Condition', says: 'Conditions and more', run: conditions },
  { id: 'reaction', key: 'R', label: 'Reaction', says: 'Reaction: used, or back again', run: (box, id) => press(at(box, 'reacted', id)) },
  { id: 'move', key: 'M', label: 'Move', says: 'Move: to a place on the stage, or earlier and later in the order', run: (box, id, where) => moveMenu(box, id, where) },
  { id: 'notes', key: 'O', label: 'Notes', says: 'Notes: your own note, and what is written of them', run: (box, id) => notes(id) },
];

/** Do one of the six to them. `where` is where the hand was, for what opens there. Did it find anything to do? */
export function act(box, what, id, where = null) {
  // Before the rows are drawn there is nobody to do it to.
  if (!at(box, 'more', id)) return false;
  pick(id);
  mark(box);
  inSight(box, at(box, 'more', id).closest('.combatant'));
  return ACTS.find((a) => a.id === what).run(box, id, where) !== false;
}

function conditions(box, id) {
  const more = at(box, 'more', id);
  if (more.getAttribute('aria-expanded') !== 'true') more.click();
  // The list may be drawn again by what else a press did.
  queueMicrotask(() => at(box, 'more', id)?.closest('.combatant')?.querySelector('.c-more button')?.focus());
  return true;
}

/* ------------------------------------------------------------------ */
/* the menu                                                            */
/* ------------------------------------------------------------------ */

let menu = null;             // { node, back, about }: about() writes it again, as the fight stands now
let desk = () => null;
let repaint = () => {};

function shut(back = true) {
  if (!menu) return;
  const was = menu;
  menu = null;
  was.node.remove();
  if (back) was.back();
}

/** The focus goes back to what had it, or to what was drawn in its place. */
function wayBack() {
  const from = document.activeElement;
  const keep = from?.dataset?.keep;
  return () => { (from?.isConnected ? from : keep && document.querySelector(`[data-keep="${CSS.escape(keep)}"]`))?.focus?.({ preventScroll: true }); };
}

const under = (n) => { const r = n?.getBoundingClientRect(); return r ? { x: r.left, y: r.bottom + 2 } : { x: 8, y: 8 }; };
/** Where a press was. One from the keyboard was on its button. */
const whereOf = (e, n = e.target) => (e.clientX || e.clientY ? { x: e.clientX, y: e.clientY } : under(n));

/** Put `node` at a place and inside the window. */
function stand(node, { x, y }) {
  const r = node.getBoundingClientRect();
  node.style.left = `${Math.max(8, Math.min(x, innerWidth - r.width - 8))}px`;
  node.style.top = `${Math.max(8, Math.min(y, innerHeight - r.height - 8))}px`;
}

/** About `c`. `head()` is what stands at its top, `lines()` is [{ label, key?, note?, off?, run }], two beside each other and always as many. */
function show(c, name, head, linesNow, where, back) {
  shut(false);
  quiet();
  const lines = linesNow();
  const inside = ({ label, key, note }) => [el('span', {}, label, note ? el('small', {}, ` ${note}`) : null), key ? el('kbd', { 'aria-hidden': 'true' }, key) : null].filter(Boolean);
  const items = lines.map((l) => el('button', { type: 'button', role: 'menuitem', tabindex: '-1', 'aria-keyshortcuts': l.key, disabled: l.off || null, onClick: l.run }, inside(l)));
  const top = el('div', { class: 'row-menu-who', id: 'row-menu-who' }, head());
  const node = el('div', { class: 'row-menu', tabindex: '-1' }, top,
    el('div', { class: 'row-menu-acts', role: 'menu', 'aria-label': name, 'aria-describedby': 'row-menu-who' }, items));
  menu = { node, back, about: () => {
    if (!fighter(c.id)) { shut(); return; }
    top.replaceChildren(...head());
    const had = node.contains(document.activeElement);
    linesNow().forEach((l, i) => { items[i].disabled = Boolean(l.off); items[i].replaceChildren(...inside(l)); });
    // The line that had the hand may be of no use now.
    if (had && (document.activeElement.disabled || !node.contains(document.activeElement))) (items.find((n) => !n.disabled) || node).focus({ preventScroll: true });
  } };
  document.body.append(node);
  stand(node, where);
  (items.find((n) => !n.disabled) || node).focus({ preventScroll: true });
  node.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const all = items.filter((n) => !n.disabled);
    const now = all.indexOf(document.activeElement);
    // Two beside each other: left and right go through them all, up and down stay in the column.
    const column = all.filter((_, i) => i % 2 === now % 2);
    const go = (list, by) => list[(list.indexOf(all[now]) + by + list.length) % list.length];
    const to = { ArrowDown: () => go(column, 1), ArrowUp: () => go(column, -1), ArrowRight: () => go(all, 1), ArrowLeft: () => go(all, -1) }[e.key];
    const hit = lines.findIndex((l) => l.key?.toLowerCase() === e.key.toLowerCase());
    if (to) (now < 0 ? all[0] : to())?.focus();
    else if (e.key === 'Home') all[0]?.focus();
    else if (e.key === 'End') all.at(-1)?.focus();
    else if (e.key === 'Escape' || e.key === 'Tab') shut();
    else if (hit >= 0) { if (!e.repeat) press(items[hit]); } else return;
    e.preventDefault();
    e.stopPropagation();
  });
}

/** For a hero there are two more: a word to their player, and their page. */
const theirs = (c) => (c.kind === 'pc' && c.characterId ? [{ label: 'Write to them', key: 'W', off: !isSeated(c.characterId), run: () => { shut(); write(c.characterId); } },
  { label: 'Their page', key: 'G', run: () => { shut(false); openEntry('heroes', c.characterId); } }] : []);

/** The six, for this one. */
function open(id, where) {
  const box = desk();
  const c = fighter(id);
  if (!box || !c) return;
  const back = wayBack();
  pick(id);
  mark(box);
  show(c, c.name, () => card(fighter(id)), () => ACTS.map(({ id: what, key, label }) => ({ label, key, note: what === 'reaction' && fighter(id).reacted ? 'used' : null,
    run: () => { shut(); keepFocus(() => { if (!act(desk() || box, what, id, where)) toast('That does not go here', 'warn'); }); } })).concat(theirs(c)), where, back);
}

const nth = (n) => `${n}${n % 100 > 10 && n % 100 < 14 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th'}`;

/** Key P: the same menu, with 1 to 4 for the places. Nothing off the stage. */
export const toPlace = (box, id) => Boolean(lanes.placesFor(id)) && act(box, 'move', id);

/** Where they stand: one of the four places when the stage is on, a place earlier or later in the order, for as long as it is open, and the map when there is one. */
function moveMenu(box, id, where = null) {
  const c = fighter(id);
  const map = box.querySelector('[data-keep="scr:fold:board"]');
  const spots = () => lanes.placesFor(id) || [];
  if (!state.started && !map && !spots().length) { toast('There is an order once initiative is rolled', 'warn'); return true; }
  const back = menu?.back || wayBack();
  const place = where || under(at(box, 'who', id) || at(box, 'more', id));
  const now = () => desk() || box;
  const step = (keep, label) => ({ label, off: !at(now(), keep, id) || at(now(), keep, id).disabled, run: () => {
    press(at(now(), keep, id));
    // Drawn again by that press, so it opens on the list as it is now, with the hand on the same line.
    moveMenu(now(), id, place);
    [...(menu?.node.querySelectorAll('[role=menuitem]') || [])].find((n) => !n.disabled && n.textContent === label)?.focus();
  } });
  const head = () => [el('strong', {}, `Move ${c.name}`), state.started ? el('span', { role: 'status' }, `${nth(state.combatants.findIndex((x) => x.id === id) + 1)} of ${state.combatants.length} in the order`) : null].filter(Boolean);
  show(c, `Move ${c.name}`, head,
    () => [...spots().map((p, i) => ({ label: p.name, key: String(i + 1), note: p.here ? 'here' : null, off: p.here, run: () => { lanes.put(id, p.id); shut(); repaint(); } })),
      step('earlier', 'Earlier'), step('later', 'Later'), ...(map ? [{ label: 'On the map', run: () => {
      shut();
      const on = now().querySelector('[data-keep="scr:fold:board"]');
      if (!on) return;
      on.open = true;
      on.scrollIntoView({ block: 'nearest' });
      on.querySelector('summary').focus({ preventScroll: true });
    } }] : [])], place, back);
  return true;
}

/** The DM's own note on them, which no player is sent, and what else there is to read. It is kept whichever way the sheet is left: a press beside it takes nothing away. */
async function notes(id) {
  const c = fighter(id);
  if (!c) return;
  const field = el('textarea', { rows: '4', maxlength: '400', 'aria-label': `Your note on ${c.name}` }, c.dmNote || '');
  const link = readMore(c);
  const asked = askSheet(`Notes on ${c.name}`, (done) => [el('p', { class: 'muted fine' }, 'Only you see this. It is kept when you close this, and goes when the fight is cleared.'), field,
    link ? el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act ghost', onClick: () => done(link) }, link.label)) : null].filter(Boolean), 'Keep it');
  field.focus();
  const was = field.value;
  const then = await asked;
  // Only read: what another window wrote meanwhile stands.
  if (field.value !== was) setNote(id, field.value);
  then?.run();
}

/** What is written of them somewhere else: { label, run }, or null. */
export function readMore(c) {
  if (c.monsterId) return { label: 'Stat block', run: () => openMonster(c.monsterId) };
  return c.characterId && isSeated(c.characterId) ? { label: 'A word to their player', run: () => write(c.characterId) } : null;
}

/* ------------------------------------------------------------------ */
/* the numbers, for a pointer that rests on a name                     */
/* ------------------------------------------------------------------ */

let tip = null;              // { node, on }
let wait = null;
function quiet() {
  clearTimeout(wait);
  wait = null;
  tip?.remove();
  tip = null;
}
function rest(n) {
  quiet();
  const mine = wait = setTimeout(async () => {
    const there = () => n.isConnected && !menu && desk()?.contains(n);
    const c = there() && fighter(n.dataset.who);
    const says = c ? card(c) : there() && await about(n).catch(() => null);
    // A rule is read first, and the pointer may be somewhere else by then.
    if (!says || wait !== mine || !there()) return;
    // A press says the same out loud, so a reader of the screen misses nothing.
    tip = el('div', { class: 'who-tip', 'aria-hidden': 'true' }, says);
    document.body.append(tip);
    const r = n.getBoundingClientRect();
    const high = tip.getBoundingClientRect().height;
    stand(tip, { x: r.left, y: r.bottom + 6 + high > innerHeight - 8 ? r.top - high - 6 : r.bottom + 6 });
  }, REST_MS);
}

/* ------------------------------------------------------------------ */
/* who opens it                                                        */
/* ------------------------------------------------------------------ */

/** Whose row or name this is. */
function whose(box, target) {
  if (!box || !box.contains(target)) return null;
  return target.closest('[data-who]')?.dataset.who || target.closest('.combatant')?.querySelector('[data-keep^="more:"]')?.dataset.keep.slice(5) || null;
}

/** The desk was drawn again: hurt on another screen, moved in the order, or gone from the fight. */
export function heard() { menu?.about(); quiet(); }

/** `box()` is the desk while it is on the screen, or null. */
export function listen(box, redraw = () => {}) {
  desk = box;
  repaint = redraw;
  let byKey = 0;             // when the menu key was pressed: some browsers send a right click after it
  document.addEventListener('contextmenu', (e) => {
    if (e.target.closest?.('.row-menu') || Date.now() - byKey < 400) { e.preventDefault(); return; }
    if (e.shiftKey) return;
    // In the field somebody is typing in the browser's own is wanted: paste, and spelling.
    if (e.target === document.activeElement && e.target.matches?.('input, textarea')) return;
    const id = whose(box(), e.target);
    if (!id) return;
    e.preventDefault();
    open(id, whereOf(e));
  });
  document.addEventListener('keydown', (e) => {
    if (!(e.key === 'ContextMenu' || (e.key === 'F10' && e.shiftKey)) || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target.closest?.('.row-menu')) { e.preventDefault(); return; }
    if (e.target.matches?.('input, textarea, select')) return;
    const id = whose(box(), e.target);
    if (!id) return;
    e.preventDefault();
    byKey = Date.now();
    open(id, under(e.target));
  });
  document.addEventListener('click', (e) => {
    const n = e.target.closest?.('[data-who]');
    if (n && box()?.contains(n)) open(n.dataset.who, whereOf(e, n));
  });
  document.addEventListener('pointerover', (e) => {
    const n = e.pointerType === 'mouse' && e.target.closest?.(`[data-who], ${NAMES}`);
    if (n && box()?.contains(n)) rest(n); else quiet();
  });
  document.addEventListener('pointerdown', (e) => { quiet(); if (menu && !menu.node.contains(e.target)) shut(false); }, true);
  // Not on "scroll": a list that is drawn again scrolls by itself.
  for (const how of ['wheel', 'touchmove']) document.addEventListener(how, (e) => { quiet(); if (menu && !menu.node.contains(e.target)) shut(false); }, { capture: true, passive: true });
  window.addEventListener('resize', () => { quiet(); shut(false); });
  window.addEventListener('hashchange', () => { quiet(); shut(false); });
}
