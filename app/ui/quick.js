/**
 * The quick button of a phone: what a player does most, two taps away on every
 * screen. Attack, cast, check, hit points, a word to somebody. Each of them is
 * also where it always was: the button is a short way and never the only one.
 */

import { el, getState, toast, watch } from '../core/store.js';
import * as live from '../core/live.js';
import * as session from '../core/session.js';
import { again } from '../core/db.js';
import { icon } from './icons.js';
import { showSheet } from './kit.js';
import { openHp } from './ribbon.js';
import { write } from './words.js';

// Where a hero is played. Making one, or waiting for the DM, is no place for it.
// Only a phone has the button, and there Now and the Hero do all of this themselves.
const PLACES = ['pack', 'chronicle', 'table', 'rp', 'shop'];
let button = null;

const sheet = () => again(() => import('../modes/sheet/sheet.js'));

/** What stands on the hero's own screens, in a sheet. A press rolls it and shuts the sheet. */
function rolls(parts, done) {
  const box = el('div', { class: 'quick-parts' }, parts.filter(Boolean));
  box.addEventListener('click', (e) => { if (e.target.closest('.act-bar .btnrow button, .skill, .ability-check, .ability-save')) done(true); });
  return box;
}

async function checks() {
  const own = await sheet();
  await own.readyToRoll();
  return showSheet('Check or save', (done) => rolls(own.checkParts(), done));
}

export async function openQuick() {
  try {
    const own = await sheet();
    await own.readyToRoll();
    const then = (done, what) => () => { done(true); what(); };
    await showSheet('Quick', (done) => [
      el('div', { class: 'btnrow quick-ways' },
        el('button', { type: 'button', class: 'act sheet-act', onClick: then(done, checks) }, 'Check or save'),
        el('button', { type: 'button', class: 'act', onClick: then(done, openHp) }, 'Hit points'),
        session.isOpen() ? el('button', { type: 'button', class: 'act', onClick: then(done, () => write()) }, 'A word') : null),
      rolls([own.actParts()], done)]);
  } catch (err) { toast(err.message || String(err), 'bad'); }
}

function place() {
  const { mode, character } = getState();
  const here = !session.isDm() && Boolean(character) && PLACES.includes(mode);
  if (!here) { button?.remove(); button = null; return; }
  if (button?.isConnected) return;
  button = el('button', { type: 'button', id: 'quick', class: 'act', 'aria-label': 'Quick: attack, cast, check, hit points, a word', 'aria-haspopup': 'dialog', onClick: openQuick }, icon('now'));
  // Before the menu, so the keyboard comes to it after the page and not behind it.
  document.body.append(button);
}

export function listen() {
  place();
  for (const key of ['mode', 'character']) watch(key, place);
  live.subscribe(['table'], place);
}
