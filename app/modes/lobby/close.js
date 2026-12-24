/**
 * Closing the table for tonight, from the Lobby or from Setup: the end goes in
 * the Story, what was not used goes on the next prep sheet, and the recap is
 * offered while it is fresh.
 */

import { el, toast } from '../../core/store.js';
import * as session from '../../core/session.js';
import { log } from '../../core/events.js';
import { refreshChrome } from '../../app.js';

// What was carried over when the table was closed just now, in words. Null is
// that no session was closed, and false that the prep sheet was not ended.
let ended = null;
let ending = null;       // { left }: the sheet is ended, for a table that would not close yet
let endSaid = false;     // the end of tonight is in the Story already

/** True when it is closed. A refusal is said here. */
export async function closeForTonight(campaign, via) {
  const started = session.started();
  // Written while the table is still open, so it belongs to tonight.
  // Once: a table that would not close is closed again a moment later.
  if (started && !endSaid) {
    const campaignId = session.current()?.campaignId;
    endSaid = await log('session_end', { at: new Date().toISOString(), via },
      { characterId: null, ...(campaignId ? { campaignId } : {}) }).then(() => true, () => false);
  }
  // What was not used goes on the next prep sheet. Before the table closes:
  // after it, a DM on another device than the server has no seat to save from.
  if (started && campaign && !ending) {
    ending = await import('../dm/tonight.js')
      .then((m) => m.endPrep(campaign, { since: session.current()?.createdAt })).then((left) => ({ left }), () => null);
  }
  const out = await session.closeTable();
  if (!out.ok) { toast(out.error || 'The table is still open. Try again.', 'bad'); return false; }
  ended = started && campaign ? ending?.left ?? false : null;
  ending = null;
  endSaid = false;
  await refreshChrome().catch(() => {});
  if (ended === false) toast('The table is closed. Your prep sheet was not ended.', 'warn');
  else toast(`The table is closed${ended ? `. ${ended} carried over to the next prep sheet` : ''}`, 'ok');
  return true;
}

/** After a session: what is on the next sheet already, and the recap. Null when none was closed. */
export function endedPanel(redraw) {
  if (ended === null) return null;
  return el('div', { class: 'panel rivets', role: 'status' }, el('h3', {}, 'That was tonight'),
    ended ? el('p', {}, `${ended} carried over to the next prep sheet.`) : null,
    ended === false ? el('p', {}, 'Your prep sheet was not ended, so nothing is carried over yet. Press "That session is over" on Prep.') : null,
    el('div', { class: 'btnrow' }, el('button', { class: 'act', onClick: async () => {
      ended = null;
      const [{ openRecap }] = await Promise.all([import('../dm/shared.js'), session.setLocalRole('dm')]);
      openRecap();
    } }, 'Write the recap'),
    el('button', { class: 'act ghost', onClick: () => { ended = null; redraw(); } }, 'Not now')));
}
