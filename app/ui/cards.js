/**
 * One card at the foot of the screen, over whatever is open: what the DM or
 * another player wants of this seat. core/cards.js says which one is up.
 *
 * offer({ id, kind, title, text, yes, no, body, seen, look }):
 *   yes, no   { label, run } or left out. "Later" is always there but for what has its own answer.
 *   body      () => a node, in place of the text: a save brings its own buttons.
 *   seen      () => true while the same thing stands on the screen anyway
 *   look      a class of its own, for its style
 *   art       () => a picture of its own, in place of the seal of its kind
 * A card never takes the focus: somebody may be typing.
 */

import { captureFields, el, restoreFields, watch } from '../core/store.js';
import * as sfx from '../core/sfx.js';
import { art } from './art.js';
import { drop as without, isUrgent, later, put, stack } from '../core/cards.js';
import { atTheFoot, giveBack, holdFocus } from './kit.js';

let cards = [];
let asked = false;              // the number was pressed
let myTurn = () => false;
let up = null;                  // { key, node }
let painted = '';               // seenNow() as it was then

/** Who knows whether it is their turn. */
export const askTurn = (fn) => { myTurn = fn; };

// What a card sounds like, where the DM has a sound of their own for it. A save
// and a check have been asked for aloud by then.
const STING = { letter: 'letter', note: 'letter', word: 'letter', item: 'item', trade: 'offer', talk: 'talk' };
const unsaid = new Set();
/** No card of this id is ever put up: whoever sits here did it themselves. */
export const never = (id) => { unsaid.add(id); };
export function offer(card) {
  if (unsaid.has(card.id)) return;
  const fresh = !has(card.id) && !card.seen?.();
  cards = put(cards, card);
  if (fresh && STING[card.kind]) sfx.play(STING[card.kind]);
  paint();
}
export function drop(id) {
  if (!cards.some((c) => c.id === id)) return;
  cards = without(cards, id);
  paint();
}
export const has = (id) => cards.some((c) => c.id === id);
export const dropKind = (kind) => { if (cards.some((c) => c.kind === kind)) { cards = cards.filter((c) => c.kind !== kind); paint(); } };

const done = (ids) => { cards = cards.filter((c) => !ids.includes(c.id)); if (!cards.length) asked = false; paint(); };
const button = (words, onClick, look = '') => el('button', { type: 'button', class: `act small ${look}`, onClick }, words);

/** Which of them stand on the screen anyway, as one word. */
const seenNow = () => cards.map((c) => `${c.id}:${Boolean(c.seen?.())}`).join('|');

export function paint() {
  painted = seenNow();
  if (cards.some((c) => c.seen)) (screen ||= new MutationObserver(drawn)).observe(document.body, { childList: true, subtree: true }); else screen?.disconnect();
  const now = stack(cards.filter((c) => !c.seen?.()), { myTurn: myTurn(), asked });
  // On a phone what the DM asks lies on the scene, where a card would lie on top of it: that one waits as a number.
  const under = now.up && !asked && !now.up.body && document.querySelector('main .frame-asks');
  const { up: card, waiting } = under ? { up: null, waiting: now.waiting + 1 } : now;
  if (!card && !waiting) { up?.node.remove(); up = null; return; }
  const key = JSON.stringify([card?.ids, card?.title, card?.text, card?.lines, card?.sign, waiting]);
  if (up?.key === key && up.node.isConnected && !card?.body) return;
  const back = holdFocus();
  // Another player's answer draws this again, and a total half typed stays.
  const typed = captureFields(up?.node);
  const more = waiting ? button(`${waiting} ${card ? 'more' : 'waiting'}`, () => {
    if (card) cards = later(cards, card.id);
    asked = true;
    // Asked for: what was put off counts as new again, the longest first. With none up, what the table waits for goes before that.
    const next = cards.filter((c) => !card?.ids.includes(c.id)).sort((a, b) => (card ? 0 : isUrgent(b) - isUrgent(a)) || (a.late || 0) - (b.late || 0))[0];
    if (next) cards = cards.map((c) => (c.id === next.id ? { ...c, late: 0 } : c));
    paint();
  }, 'ghost card-more') : null;
  // What it opens first: a sheet gives the focus back to where it came from.
  const run = (what) => () => { const { ids } = card; what?.run?.(); done(ids); };
  const node = el('div', { class: `handout-notice card-up${card ? '' : ' is-number'} ${card?.look || ''}`, role: 'status', 'data-kind': card?.kind || '' },
    !card ? null : (card.ids.length < 2 && card.art?.()) || art('cards', card.kind === 'fight' ? 'turn' : card.kind),
    !card ? null : card.body ? card.body(() => paint()) : el('span', {}, card.title, card.lines ? el('ul', {}, card.lines.slice(-4).map((l) => el('li', {}, l))) : card.text ? el('small', {}, card.text) : null),
    !card ? null : card.yes ? button(card.yes.label, run(card.yes)) : null,
    !card ? null : card.no ? button(card.no.label, run(card.no), 'ghost') : null,
    !card || card.body ? null : button(card.yes ? 'Later' : 'Good', card.yes ? () => { for (const id of card.ids) cards = later(cards, id); asked = false; paint(); } : run(null), 'ghost'),
    more);
  if (card?.data) Object.assign(node.dataset, card.data);
  up?.node.remove();
  up = { key, node };
  atTheFoot(node);
  restoreFields(node, typed);
  back();
  giveBack(back);
}

// The same thing may stand on the screen that opens now, or no longer. A slow
// one draws it long after it opened, so the screen itself is watched too.
let soon = null;
let due = false;
let screen = null;
const drawn = () => {
  if (due) return;
  due = true;
  setTimeout(() => { due = false; if (cards.length && seenNow() !== painted) paint(); }, 100);
};
const lookAgain = () => { clearTimeout(soon); soon = setTimeout(() => { if (cards.length) paint(); }, 250); };
for (const key of ['mode', 'part']) watch(key, lookAgain);
export { lookAgain };
