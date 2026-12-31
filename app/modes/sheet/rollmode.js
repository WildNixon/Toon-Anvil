/**
 * Normal, advantage or disadvantage for the next roll, on Play and in solo
 * Combat. One setting for both: what was armed on one screen is still armed
 * on the other.
 */

import { el } from '../../core/store.js';

// Armed for the NEXT roll, then spent. Module-level so a redraw mid-fight
// does not disarm what the player just pressed.
let rollMode = null; // null | 'adv' | 'dis'

export const armed = () => rollMode;

/** The chances on the sheet lean the way the next roll does. */
const told = new Set();
/** Hear of it. What this returns stops it. */
export const onArmed = (fn) => { told.add(fn); return () => told.delete(fn); };

function sync() {
  for (const b of document.querySelectorAll('#rollmode button')) {
    b.setAttribute('aria-pressed', String((b.dataset.mode || null) === rollMode));
  }
  for (const fn of told) fn();
}

/** Arm it for the next roll: 'adv', 'dis' or null. */
export function arm(mode) { rollMode = mode; sync(); }

/** Consume the armed mode - one roll spends it, back to normal. */
export function takeRollMode() {
  const was = rollMode;
  rollMode = null;
  sync();
  return { advantage: was === 'adv', disadvantage: was === 'dis' };
}

export function rollModeBar() {
  const mk = (mode, label) => el('button', {
    type: 'button',
    'aria-pressed': String(rollMode === mode),
    dataset: mode ? { mode } : {},
    onClick: () => {
      // Tapping the armed one disarms it.
      rollMode = (rollMode === mode) ? null : mode;
      sync();
    },
  }, label);
  return el('div', { class: 'next-roll' },
    el('span', { class: 'eyebrow', 'aria-hidden': 'true' }, 'Next roll'),
    el('div', { id: 'rollmode', class: 'joined', role: 'group', 'aria-label': 'Roll mode' },
      mk(null, 'Normal'), mk('adv', 'Advantage'), mk('dis', 'Disadvantage')));
}
