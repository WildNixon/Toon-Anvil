/**
 * Roll cards - results worth looking at.
 *
 * A d20 result used to be a grey toast that vanished in 4.2 seconds: the
 * nat 20 and the shopping receipt got the same voice. Cards stack beside
 * the toast, name the roll, show the die faces (both of them under
 * advantage, the used one marked), break the total down, and let a crit
 * LOOK like a crit.
 *
 * cardModel() is pure - roll result in, display model out - so the logic
 * tier grades face marking, crit flags and breakdown maths without a DOM.
 * The crit/fumble state is carried by TEXT and border, not only by motion:
 * prefers-reduced-motion kills the flare, never the meaning.
 *
 * toast() remains the voice for notices ("saved", "copied", refusals).
 * Rolls come here.
 */

import { el, sign } from '../../core/store.js';
import { makesIt } from '../../core/dice.js';
import { art } from '../art.js';

const MAX_CARDS = 4;
const CARD_MS = 9000;
const OFFER_MS = 21000;

/**
 * The last few rolls, kept because the cards do not keep themselves.
 *
 * A card lives CARD_MS and then leaves, which is right for a notification
 * and wrong for a record - "what did I actually roll for that" is asked
 * about thirty seconds later, by which time the card is gone. This is the
 * short memory the rail reads.
 */
const HISTORY_MAX = 10;
const history = [];
const listeners = new Set();

export function rollHistory() { return history.slice(); }

/** Subscribe to pushes. Returns an unsubscribe. */
export function onRoll(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/**
 * Is a 20 a critical and a 1 a fumble on this kind of roll? Only an attack
 * roll has them, and a death save has its own 20 and 1. On a check, a save or
 * the initiative a 20 is a good number and no more.
 */
export const facesDecide = (kind) => ['attack', 'spell', 'death'].includes(kind);

/**
 * Pure display model for one d20-style roll.
 *
 * `kind` says what was rolled; without one the roll's own flags are taken as
 * they are. `dc` is a DC this player knows, and the card then says whether it
 * was met. It stays on the card: no DC goes into an event. `floor` is whose
 * rule lifted a low face, `byFace` says that a 20 and a 1 decide at this table,
 * and `lines` is what else is to be said.
 */
export function cardModel({ label, roll, extra = null, why = null, kind = null, dc = null, floor = null, byFace = false, lines = [] }) {
  const decides = kind === null || facesDecide(kind);
  const face = byFace && !roll.lifted && (roll.nat === 20 ? 'a 20 on the die always makes it' : roll.nat === 1 && 'a 1 on the die never makes it');
  let marked = false;
  const faces = (roll.faces || []).map((v) => {
    const used = !marked && v === roll.nat;
    if (used) marked = true;
    return { v, used };
  });
  return {
    label: String(label || 'Roll'),
    total: roll.total,
    faces,
    mod: roll.mod || 0,
    added: roll.added || [],
    advantage: !!roll.advantage,
    disadvantage: !!roll.disadvantage,
    crit: decides && !!roll.isCrit,
    fumble: decides && !!roll.isFumble,
    natural: !decides && !roll.lifted && (roll.nat === 20 || roll.nat === 1) ? roll.nat : null,
    verdict: dc === null ? null : { dc, passed: makesIt(roll, dc, byFace) },
    extra,
    lines: [...(roll.lifted ? [`${roll.lifted.from} counts as ${roll.lifted.to}${floor?.from ? `: ${floor.from}` : ''}`] : []), ...(face ? [`At this table ${face}.`] : []), ...lines],
    // Where the modifier came from, in words. The faces already say what
    // the dice did; this says what the sheet added and why.
    why: why || null,
  };
}

function mount(doc) {
  let host = doc.getElementById('rollcards');
  if (!host) {
    // The app's index.html ships the mount; embedded contexts get one made.
    host = el('div', { id: 'rollcards', 'aria-live': 'polite' });
    doc.body.append(host);
  }
  return host;
}

/** What pushRollCard() drew on a card, so that amendCard() can draw it again and leave the rest alone. */
const drawn = new WeakMap();    // card -> { model, parts }
const leaving = new WeakMap();  // card -> the timer that takes it away
const late = new WeakSet();     // cards that are only up for what can still be pressed on them
const PRESSED = '.rc-offers button, .rc-tries button';

function fill(card, model) {
  const parts = [];
  const verdict = model.verdict && `${model.verdict.passed ? 'Passed' : 'Failed'} against DC ${model.verdict.dc}`;
  card.classList.toggle('crit', Boolean(model.crit));
  card.classList.toggle('fumble', Boolean(model.fumble));
  card.setAttribute('aria-label', `${model.label}: ${model.total}`
    + `${model.crit ? ', critical' : model.fumble ? ', fumble' : ''}${verdict ? `, ${verdict.toLowerCase().replace('dc', 'DC')}` : ''}`);

  const head = el('div', { class: 'rc-head' });
  head.append(el('span', { class: 'rc-label' }, model.label));
  if (model.advantage) head.append(el('span', { class: 'rc-mode' }, 'advantage'));
  if (model.disadvantage) head.append(el('span', { class: 'rc-mode' }, 'disadvantage'));
  parts.push(head);

  const row = el('div', { class: 'rc-row' });
  row.append(el('span', { class: 'rc-total' }, String(model.total)));
  const detail = el('span', { class: 'rc-detail' });
  const dice = el('span', { class: 'rc-faces' });
  for (const f of model.faces) {
    dice.append(el('span', {
      class: `face${f.used ? ' used' : ' spare'}`,
    }, String(f.v)));
  }
  detail.append(dice);
  if (model.mod) detail.append(el('span', { class: 'rc-mod' }, sign(model.mod)));
  // The die somebody else added, by its name.
  for (const x of model.added || []) {
    detail.append(el('span', { class: 'rc-added' }, el('span', { class: 'face used' }, `${x.n < 0 ? '-' : '+'}${Math.abs(x.n)}`), ` ${x.from}`));
  }
  row.append(detail);
  parts.push(row);

  // The state a glance must read even with animation off.
  if (model.crit) parts.push(el('div', { class: 'rc-flag' }, art('rolls', 'natural-20', 64), 'Critical!'));
  if (model.fumble) parts.push(el('div', { class: 'rc-flag' }, art('rolls', 'natural-1', 64), 'Fumble'));
  if (verdict) parts.push(el('div', { class: `rc-flag ${model.verdict.passed ? 'is-passed' : 'is-failed'}` }, verdict));
  if (model.natural) parts.push(el('div', { class: 'rc-extra' }, `Natural ${model.natural}`));
  for (const line of model.lines || []) parts.push(el('div', { class: 'rc-extra' }, line));
  if (model.why) parts.push(el('div', { class: 'rc-why' }, model.why));
  if (model.extra) parts.push(el('div', { class: 'rc-extra' }, model.extra));

  for (const old of drawn.get(card)?.parts || []) old.remove();
  card.prepend(...parts);
  drawn.set(card, { model, parts });
}

/** The card goes by itself, from now on counted anew. */
function goLater(card) {
  clearTimeout(leaving.get(card));
  late.delete(card);
  const go = (ms, mayWait) => leaving.set(card, setTimeout(() => {
    // It has asked something, and what was spent hangs on the answer.
    if (card.isConnected && 'asks' in card.dataset) go(CARD_MS, mayWait);
    // A die they may still add takes longer to decide on.
    else if (mayWait && card.querySelector(PRESSED)) { late.add(card); go(OFFER_MS, false); }
    else card.remove();
  }, ms));
  go(CARD_MS, true);
}

/** One that had gone is needed again, with what hangs on it. */
export function backAgain(card) {
  if (!card.isConnected) document.querySelector('#rollcards')?.append(card);
  goLater(card);
}

const tell = (model) => {
  for (const fn of listeners) {
    try { fn(model); } catch { /* a stale listener must not stop a roll */ }
  }
};

/** It has asked something, or a die is falling on it: its total is still being made. */
const held = (card) => 'asks' in card.dataset || Boolean(card.querySelector('.rc-offers button:disabled'));

/** The stack ends where the screen does. The oldest go first, but not one that is held. */
export function fitCards(card) {
  const host = card.parentElement;
  while (host?.children.length > 1 && host.getBoundingClientRect().top < 8) {
    const old = [...host.children].slice(0, -1).find((c) => !held(c));
    if (!old) return;
    old.remove();
  }
}

/**
 * Render a model into the stack. Returns the card element. The cards that are
 * up already hear 'older': what is offered on them may be out of date.
 */
export function pushRollCard(model, doc = document) {
  const host = mount(doc);
  const card = el('div', { class: 'rollcard' });
  fill(card, model);
  host.append(card);
  while (host.children.length > MAX_CARDS) {
    ([...host.children].find((c) => !held(c)) || host.firstElementChild).remove();
  }
  for (const old of [...host.children].slice(0, -1)) {
    old.dispatchEvent(new Event('older'));
    if (late.has(old) && !old.querySelector(PRESSED)) old.remove();
  }
  goLater(card);
  fitCards(card);

  history.push(model);
  while (history.length > HISTORY_MAX) history.shift();
  tell(model);
  return card;
}

/**
 * The roll on this card came to something else after all. The card and the
 * list of last rolls say the new total and no longer the old one.
 */
export function amendCard(card, model) {
  const at = history.indexOf(drawn.get(card)?.model);
  fill(card, model);
  goLater(card);
  fitCards(card);
  if (at >= 0) { history[at] = model; tell(model); }
}

/** Take a card away, and its line among the last rolls: another card says it already. */
export function dropCard(card) {
  const model = drawn.get(card)?.model;
  const at = history.indexOf(model);
  if (at >= 0) { history.splice(at, 1); tell(model); }
  card.remove();
}
