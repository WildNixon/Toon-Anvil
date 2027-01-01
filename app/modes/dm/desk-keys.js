/**
 * The keys of the DM's desk. Each one presses a button that is there, or puts
 * the hand in a field that is there: nothing can be done by a key alone. None
 * of them works while somebody types, while a sheet or a menu is open, or with
 * Ctrl, Alt or the Mac's Command held.
 *
 * KEYS is the whole of it. The handler below goes by that list, and `?` shows
 * the same list, so what is said there is what is done. A key that has `by` is
 * heard somewhere else: Space, the next thing, in ui/life-row.js, T in
 * ui/clock-row.js, and Enter, R and Esc of a draft that has the hand in
 * draft-keys.js, which has a list too.
 */

import { el } from '../../core/store.js';
import { TABS } from '../../core/screen.js';
import { showSheet } from '../../ui/kit.js';
import { DRAFT_KEYS, draftKey } from './draft-keys.js';
import { ACTS, act, toPlace } from './row-menu.js';
import * as columns from './columns.js';
import { holdKey } from './spoken-note.js';
import { at, healsNow, inSight, leftField, mark, pick, pickedIn, rowsOf } from './picked.js';

export { mark };

const PLACES = { 1: 'main', 2: 'combat', 3: 'out', 4: 'talk', 5: 'campaign', 6: 'party' };

const click = (n) => { if (!n || n.disabled) return false; n.click(); return true; };
const button = (sel) => ({ here }) => click(here.querySelector(sel));

let soon = null;                // the field was asked for before there was one: the press that did
/** There is one now. It gets the hand when nobody has gone on to something else: helper.js. */
export function askIsHere() {
  if (!soon) return;
  const { here } = soon;
  soon = null;
  const at = document.activeElement;
  if (at && at !== document.body && at.dataset.keep !== 'helper:fold') return;
  if (here.isConnected) here.querySelector('[data-keep="helper:ask"]')?.focus({ preventScroll: true });
}

function helper({ here }) {
  columns.shut(false);          // it stands in the side column
  const fold = () => here.querySelector('[data-keep="helper:fold"]');
  if (fold()?.getAttribute('aria-expanded') === 'false') fold().click();       // which draws it anew
  const ask = here.querySelector('[data-keep="helper:ask"]');
  const to = ask || fold();
  soon = to && !ask ? { here } : null;
  to?.scrollIntoView({ block: 'nearest' });
  to?.focus({ preventScroll: true });
  return Boolean(to);
}

/** Arrows move the page anywhere but among the rows of a fight. */
function next({ here, key }) {
  const rows = rowsOf(here);
  const to = rows[rows.findIndex((r) => r.id === pickedIn(here)?.id) + (key === 'ArrowDown' ? 1 : -1)];
  if (!to || !here.querySelector('.is-picked')) return false;
  pick(to.id);
  mark(here);
  inSight(here, to.row);
  return true;
}

const forPicked = (run) => ({ here }) => { const who = pickedIn(here); return Boolean(who) && run(here, who.id); };

/** { group, keys: as the browser names them, shows?, says, run? or by }. `run` answers whether there was something to do. */
export const KEYS = [
  { group: 'On every tab', keys: Object.keys(PLACES), shows: '1 to 6', says: 'The six tabs', run: ({ key, go }) => { if (!(PLACES[key] in TABS)) return false; go(PLACES[key]); return true; } },
  { group: 'On every tab', keys: [' '], shows: 'Space', says: 'The next thing: the button in the row at the top', by: 'ui/life-row.js' },
  { group: 'On every tab', keys: ['['], says: 'The scene before', run: button('[data-keep="scr:step:-1"]') },
  { group: 'On every tab', keys: [']'], says: 'The next scene', run: button('[data-keep="scr:step:1"]') },
  { group: 'On every tab', keys: ['t'], says: 'Move the clock, out of a fight', by: 'ui/clock-row.js' },
  { group: 'On every tab', keys: ['/'], says: 'Find anything', run: () => click(document.querySelector('#find')) },
  { group: 'On every tab', keys: ['a'], says: 'Ask the helper', run: helper },
  { group: 'On every tab', keys: ['q'], says: 'Roll dice that only you see', run: ({ here }) => click(here.querySelector('[data-keep="bar:dice"]') || here.querySelector('[data-keep="side:dice"]')) },
  { group: 'On every tab', keys: ['b'], says: 'Fold the side column, or bring it back', run: () => columns.toggle() },
  { group: 'On every tab', keys: ['v'], says: 'Hold it and speak a note, where whisper.cpp runs on this computer', run: ({ key }) => holdKey(key) },
  { group: 'On every tab', keys: ['?'], says: 'All the keys', run: () => { keySheet(); return true; } },
  { group: 'On every tab', keys: ['Escape'], shows: 'Esc', says: 'Close what is open', by: 'whatever is open' },
  { group: 'In a fight', keys: ['n'], says: 'Next turn', run: button('[data-keep="fight:next"]') },
  { group: 'In a fight', keys: ['s'], says: 'Call for a save', run: button('.call-start button') },
  { group: 'In a fight', keys: ['ArrowUp', 'ArrowDown'], shows: '\u2191 \u2193', says: 'Pick a fighter', held: true, run: next },
  ...ACTS.map(({ id, key, says }) => ({ group: 'For the fighter that is picked', keys: [key.toLowerCase()], says, run: forPicked((here, who) => act(here, id, who)) })),
  { group: 'For the fighter that is picked', keys: ['p'], says: 'Put them in a place on the stage: P, then 1 to 4', run: forPicked(toPlace) },
  { group: 'For the fighter that is picked', keys: ['e'], says: 'Give an effect', run: ({ here }) => click((pickedIn(here) && at(here, 'give', pickedIn(here).id)) || here.querySelector('[data-keep="fight:give"]')) },
  { group: 'For the fighter that is picked', keys: ['ContextMenu', 'F10'], shows: 'Shift F10', says: 'The small menu, on the row that has the focus. The menu key and the right mouse button open it too', by: 'row-menu.js' },
];

/** The list as it is shown. */
export const allKeys = () => [...KEYS, ...DRAFT_KEYS.map((k) => ({ ...k, group: 'For a draft that has the focus', by: 'draft-keys.js' }))]
  .map((k) => ({ ...k, shows: k.shows || k.keys.map((x) => x.toUpperCase()).join(' ') }));

function keySheet() {
  const all = allKeys();
  return showSheet('All the keys', () => el('div', { class: 'key-list' }, [...new Set(all.map((k) => k.group))].map((group) => el('section', {}, el('h4', {}, group),
    el('dl', {}, all.filter((k) => k.group === group).flatMap((k) => [el('dt', {}, el('kbd', {}, k.shows)), el('dd', {}, k.says)])))),
  el('p', { class: 'muted fine' }, 'A letter is only a letter while you type, or while a sheet like this one is open.')));
}

export const typing = (n) => Boolean(n?.isContentEditable || n?.matches?.('textarea, select, input:not([type=checkbox], [type=radio], [type=button])'));
/** Something lies over the desk, and has the keys: a sheet, a menu, the list of campaigns, the presses of the clock. What is coming due is only read. */
export const covered = () => Boolean(document.querySelector('.sheet-backdrop, dialog[open], [role=dialog], .row-menu, .life-list, .clock-list:not(.is-due)'));
/**
 * Ctrl, Alt or Meta is held. AltGr is how some keyboards type [ and ], and is
 * none of them. Nor is Option on a Mac, which types them on a German, a French
 * or a Spanish one and is told to us as Alt. What Option makes of a letter
 * there is another sign, so only the signs are let through.
 */
export const held = (e) => e.metaKey || ((e.ctrlKey || e.altKey) && !e.getModifierState?.('AltGraph')
  && !(!e.ctrlKey && /^Mac/.test(navigator.platform) && ['[', ']', '/', '?'].includes(e.key)));

/** `box()` is the desk while it is on the screen, or null. `go` opens a tab. */
export function listen(box, go) {
  document.addEventListener('keydown', (e) => {
    const here = box();
    if (!here || e.defaultPrevented || e.isComposing || held(e)) return;
    if (typing(e.target)) {
      // Enter in the amount is a hit, and after H it heals.
      const [what, id] = [e.target.dataset.keep?.slice(0, 7), e.target.dataset.keep?.slice(7)];
      if (e.key !== 'Enter' || what !== 'amount:' || !here.contains(e.target)) return;
      e.preventDefault();
      e.stopPropagation();
      const does = at(here, healsNow(id) ? 'heal' : 'hit', id);
      if (Number(e.target.value) > 0) does?.click();
      return;
    }
    // R is a reaction here, and another one in a draft that has the hand.
    if (covered() || (draftKey(e.key) && e.target.closest?.('.is-draft'))) return;
    const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    const it = KEYS.find((k) => k.run && k.keys.includes(key));
    // A key that is held down is one press, but for the arrows.
    if (!it || (e.repeat && !it.held)) return;
    if (it.run({ here, key, go })) e.preventDefault();
  }, true);
  document.addEventListener('focusin', (e) => leftField(e.target.dataset?.keep));
  // At the end of a press and not at its start: the bar has another height for
  // another fighter, and whatever moves between the two loses the click. Before
  // the button does its work, which may draw the row again.
  document.addEventListener('click', (e) => {
    const here = box();
    const hit = here && rowsOf(here).find((r) => r.row.contains(e.target));
    if (!hit) return;
    pick(hit.id);
    mark(here);
    inSight(here, hit.row);
  }, true);
}
