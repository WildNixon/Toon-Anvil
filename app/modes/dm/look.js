/** The way into "See it as a player" (ui/lookas.js), from the Stage and the Deck. */

import { el, getState, toast } from '../../core/store.js';
import { db } from '../../core/db.js';

/** Null without a server: what a player sees is decided there and nowhere else. */
export function lookButton() {
  if (db.mode !== 'server' || !(getState().characters || []).length) return null;
  return el('button', { type: 'button', class: 'act ghost small stage-charts', 'data-keep': 'look-as',
    onClick: async () => {
      try { await (await import('../../ui/lookas.js')).open(); } catch {
        toast('That did not open. Check the connection, then try again.', 'bad');
      }
    } }, 'See it as a player');
}
