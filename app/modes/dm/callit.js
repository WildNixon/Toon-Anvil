/**
 * "Call it": a check the DM reads in a book, put into the fold "A check" of
 * the party's panel with one press. That panel is on the Stage and beside every
 * tab of the Screen.
 *
 * It fills the fold and asks nobody. The DM looks at who tries and how likely
 * it is, and asks then. Only on the DM's own screens: a player is never drawn
 * such a button.
 */

import { el, getState, sources, toast } from '../../core/store.js';
import { askWords, asksIn } from '../../core/checks.js';
import { toolFacts, toolNames } from '../../core/feats.js';
import { isDm } from '../../core/session.js';

let waiting = null;     // { ask, dc }, until the fold takes it
let told = null;        // the fold's own ear

/** The fold says how it hears: `fn()` is false while a check is out, and takes what waits when the fold is on the screen. */
export function onCall(fn) { told = fn; }

/** What was called and not taken yet: { ask, dc } once, then null. */
export function takeCall() {
  const mine = waiting;
  waiting = null;
  return mine;
}

/** Fill the fold with this check, and go to it. It asks nobody. False while another check is out. */
export function callIt(ask, dc) {
  waiting = { ask: { skill: ask.save ? null : ask.skill || null, tool: ask.save ? null : ask.tool || null,
    ability: ask.save ? '' : ask.ability || '', save: ask.save || null }, dc: Number.isInteger(dc) ? dc : null };
  if (told && told() === false) {
    waiting = null;
    toast('Finish the check that is on first.', 'warn');
    return false;
  }
  // By the address, as a link would: this file is read where there is no window too.
  if (!['dm-stage', 'dm-screen'].includes(getState().mode)) globalThis.location.hash = '#dm-screen';
  return true;
}

const gear = () => sources()?.equipment || null;

/** One button: "Call it: Stealth, DC 15". `more` are words after it, `then` runs when it was taken. */
export function callButton(ask, dc, { more = '', then = null } = {}) {
  const words = `Call it: ${askWords(ask, gear())}, DC ${dc}${more ? ` ${more}` : ''}`;
  return el('button', { class: 'act ghost small', type: 'button', 'data-callit': '', onClick: () => { if (callIt(ask, dc)) then?.(); } }, words);
}

const row = (buttons) => (buttons.length ? el('div', { class: 'btnrow callit', role: 'group', 'aria-label': 'Checks in this text' }, buttons) : null);

/** The checks a text asks for, as a row of buttons: six at most, or null. For the DM alone. */
export function callButtons(text, { then = null } = {}) {
  if (!isDm() || !text) return null;
  const equipment = gear();
  const tools = toolNames(equipment).map((name) => ({ name, ability: toolFacts(name, equipment)?.ability || null }));
  return row(asksIn(text, tools).slice(0, 6).map(({ ask, dc }) => callButton(ask, dc, { then })));
}

/** A generated trap: its save, and what it takes to disarm one with Thieves' Tools. */
export function trapCalls(trap) {
  if (!isDm()) return null;
  const out = [];
  if (trap?.save && trap.save !== 'none' && Number.isInteger(trap.dc)) out.push(callButton({ save: trap.save }, trap.dc));
  const tool = "Thieves' Tools";
  const task = toolFacts(tool, gear())?.tasks.find((t) => /disarm a trap/i.test(t.what));
  if (task) out.push(callButton({ tool }, task.dc, { more: 'to disarm a trap' }));
  return row(out);
}
