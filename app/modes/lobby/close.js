/**
 * Closing the table for tonight, from the Lobby, from Setup or from the DM's screen: the end goes in
 * the Story, what was not used goes on the next prep sheet, and the recap is
 * offered while it is fresh.
 */

import { el, toast } from '../../core/store.js';
import * as session from '../../core/session.js';
import { log } from '../../core/events.js';
import { refreshChrome, runScreen } from '../../app.js';

// The session that was closed just now: { campaign, left }. `left` is what was
// carried over, in words, or false when the prep sheet was not ended.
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
  const left = started && campaign ? ending?.left ?? false : null;
  // A table closed without a session says nothing of the one before it.
  if (started) ended = campaign ? { campaign: campaign.id, left } : null;
  ending = null;
  endSaid = false;
  // Nothing is played any more, so the DM's screen shows again what is open to fill.
  runScreen(false);
  await refreshChrome().catch(() => {});
  if (left === false) toast('The table is closed. Your prep sheet was not ended.', 'warn');
  else toast(`The table is closed${left ? `. ${left} carried over to the next prep sheet` : ''}`, 'ok');
  return true;
}

/** The same, asked first: a press away from the Lobby takes everybody's seat. */
export async function askAndClose(campaign, via) {
  if (!window.confirm('Close the table? Every player is disconnected '
    + 'and every join token stops working.')) return false;
  return closeForTonight(campaign, via);
}

/** Was a session of this campaign closed here just now, with nobody having written its recap or said "Not now"? */
export function recapWaits(campaign) {
  // The next session began, here or on another screen: that evening is over.
  if (session.isOpen() && session.started()) ended = null;
  return Boolean(ended) && ended.campaign === campaign?.id;
}

export async function writeRecap() {
  ended = null;
  const [{ openRecap }] = await Promise.all([import('../dm/shared.js'), session.setLocalRole('dm')]);
  openRecap();
}

/** After a session: what is on the next sheet already, and the recap. Null when none of this campaign was closed. */
export function endedPanel(campaign, redraw) {
  if (!recapWaits(campaign)) return null;
  const { left } = ended;
  return el('div', { class: 'panel rivets', role: 'status' }, el('h3', {}, 'That was tonight'),
    left ? el('p', {}, `${left} carried over to the next prep sheet.`) : null,
    left === false ? el('p', {}, 'Your prep sheet was not ended, so nothing is carried over yet. Press "That session is over" on Prep.') : null,
    el('div', { class: 'btnrow' }, el('button', { class: 'act', onClick: writeRecap }, 'Write the recap'),
    el('button', { class: 'act ghost', onClick: () => { ended = null; redraw(); } }, 'Not now')));
}
