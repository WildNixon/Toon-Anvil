/** Any die for a player, open to the table, and the place for dice that were rolled by hand. */

import { el, sign, toast } from '../core/store.js';
import { roll } from '../core/dice.js';
import { askSheet } from './kit.js';

const DICE = [4, 6, 8, 10, 12, 20, 100];
let face = null;
/** What a real d20 shows, for the next attack. It is taken once. */
export const takeFace = () => { const now = face; face = null; return now; };

/** `tell({ label, total, faces })` puts it on a card and in the Story. */
export function openTray(tell) {
  const form = { n: 1, mod: 0 };
  return askSheet('Dice', (done) => {
    const out = el('p', { class: 'tray-out', role: 'status' }, 'Everybody at the table sees what you roll here.');
    const number = (k, words, min, max) => el('label', {}, words, el('input', { type: 'number', inputmode: 'numeric', min, max, value: form[k], 'data-keep': `tray:${k}`,
      onInput: (e) => { form[k] = Math.max(min, Math.min(max, Math.trunc(Number(e.target.value)) || 0)); } }));
    const die = (sides) => el('button', { type: 'button', class: 'act', 'aria-label': `Roll d${sides}`, onClick: () => {
      const n = Math.max(1, form.n);
      const r = roll(`${n}d${sides}`);
      const total = r.total + form.mod;
      const label = `${n > 1 ? n : ''}d${sides}${form.mod ? ` ${sign(form.mod)}` : ''}`;
      out.replaceChildren(el('strong', {}, String(total)), ` ${label}: ${r.rolls[0].values.join(', ')}`);
      tell({ label, total, faces: r.rolls[0].values });
    } }, `d${sides}`);
    const own = el('input', { type: 'text', inputmode: 'numeric', maxlength: '2', 'aria-label': 'What your real d20 shows', 'data-keep': 'tray:face' });
    const keep = () => {
      const n = Number(own.value.trim() || NaN);
      if (!(Number.isInteger(n) && n >= 1 && n <= 20)) { toast('A d20 shows 1 to 20', 'warn'); own.focus(); return; }
      face = n;
      toast(`Your next attack counts with a ${n} on the die`, 'ok');
      done(true);
    };
    return [out, el('div', { class: 'tray-how' }, number('n', 'How many', 1, 20), number('mod', 'Add', -99, 99)),
      el('div', { class: 'btnrow', role: 'group', 'aria-label': 'Dice' }, DICE.map(die)),
      el('div', { class: 'tray-own' }, el('label', {}, 'Real dice: my d20 shows', own), el('button', { type: 'button', class: 'act small', 'data-keep': 'tray:keep', onClick: keep }, 'Use it for my next attack'))];
  }, 'Close');
}
