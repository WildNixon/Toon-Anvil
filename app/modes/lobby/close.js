/**
 * Closing the table for tonight, from the Lobby, from Setup or from the DM's screen: the end goes in
 * the Story, what was not used goes on the next prep sheet, and the recap is
 * offered while it is fresh.
 */

import { el, toast } from '../../core/store.js';
import * as sfx from '../../core/sfx.js';
import * as session from '../../core/session.js';
import { log } from '../../core/events.js';
import { refreshChrome, runScreen } from '../../app.js';
import { metBox } from '../dm/met.js';
import { backupState, eveningOver } from '../../core/backup-due.js';
import { saveBackup } from '../../ui/backup.js';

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
  // Its file into the DM's folder, if they picked one. Before the table closes too, and whatever comes of it, the table closes.
  // Each time: at a table that would not close they may have played on.
  let file = null;                       // what became of it, or null: no folder was picked
  if (started && campaign) {
    file = await import('../dm/campaign-acts.js').then((m) => m.saveInFolder(campaign))
      .catch(() => ({ ok: false, again: true, words: "The campaign's file was not saved in your folder." }));
  }
  const out = await session.closeTable();
  if (!out.ok) { toast(out.error || 'The table is still open. Try again.', 'bad'); return false; }
  const left = started && campaign ? ending?.left ?? false : null;
  // Without a recording this screen has its toast, as before.
  if (started && sfx.own('session-end')) sfx.play('session-end');
  // A table closed without a session says nothing of the one before it.
  if (started) ended = campaign ? { campaign: campaign.id, left, file } : null;
  if (started) eveningOver();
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
  if (!window.confirm('Stop for tonight and close the table? Everything is saved, and a fight that is on waits as it is. '
    + 'Every player is disconnected, and the code of tonight stops working.')) return false;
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

/** The campaign's file: that it is in the folder, or why it is not. With no folder it is one press, and lies with the downloads. */
function fileLine(campaign, redraw) {
  const mine = ended;
  const { file } = mine;
  const acts = () => import('../dm/campaign-acts.js');
  const press = async (work) => { try { await work(await acts()); } catch (err) { toast(err.message || String(err), 'bad'); } redraw(); };
  if (!file) {
    return el('div', { class: 'btnrow', 'data-file-line': '' }, el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'ended:file', onClick: () => press((m) => m.saveToFile(campaign)) }, "Save the campaign's file"));
  }
  return el('div', { 'data-file-line': '' }, el('p', {}, file.words), file.ok || !file.again ? null : el('div', { class: 'btnrow' },
    el('button', { type: 'button', class: 'act small', 'data-keep': 'ended:folder', onClick: () => press(async (m) => { mine.file = await m.saveInFolder(campaign, { asked: true }); }) }, file.leave ? 'Allow it and save' : 'Try again'),
    el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'ended:file', onClick: () => press(async (m) => { if (await m.saveToFile(campaign)) mine.file = null; }) }, 'Save it with the downloads')));
}

/** Three evenings and no copy of everything: one press, and only then. */
function backupLine(redraw) {
  const { at, evenings, due } = backupState();
  if (!due) return null;
  return el('div', { class: 'backup-due' }, el('p', {}, at ? `${evenings} evenings were played since your last backup on this device.` : `${evenings} evenings were played, and no backup was saved on this device yet.`),
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act ghost small', 'data-keep': 'ended:backup', onClick: async () => {
      try { await saveBackup(); } catch (err) { toast(`${err.message}. Settings, Backup can save it without that.`, 'bad'); }
      redraw();
    } }, 'Save a backup')));
}

/** After a session: what is on the next sheet already, and the recap. Null when none of this campaign was closed. */
export function endedPanel(campaign, redraw) {
  if (!recapWaits(campaign)) return null;
  const { left } = ended;
  return el('div', { class: 'panel rivets', role: 'status' }, el('h3', {}, 'That was tonight'),
    left ? el('p', {}, `${left} carried over to the next prep sheet.`) : null,
    left === false ? el('p', {}, 'Your prep sheet was not ended, so nothing is carried over yet. Press "That session is over" on Prep.') : null,
    fileLine(campaign, redraw), backupLine(redraw), metBox(campaign, { open: true }),
    el('div', { class: 'btnrow' }, el('button', { class: 'act', onClick: writeRecap }, 'Write the recap'),
    el('button', { class: 'act ghost', onClick: () => { ended = null; redraw(); } }, 'Not now')));
}
