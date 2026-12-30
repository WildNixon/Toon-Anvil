/**
 * Opening the table and starting the session: one way, for the Lobby, the row
 * of the DM's screens and the side of Main. Closing it is close.js.
 */

import { toast } from '../../core/store.js';
import * as session from '../../core/session.js';
import { activeCampaign, isAway } from '../../core/campaign.js';
import { log } from '../../core/events.js';
import * as sfx from '../../core/sfx.js';
import { show as showMoment, SESSION_MOMENT } from '../../ui/moments.js';
import { refreshChrome, runScreen } from '../../app.js';

// Several buttons lead here, and two of them stand on Main. A second press while
// the first is at work does nothing, whichever it was: it would make a new code,
// and begin the session twice. It resolves false.
let doing = false;
async function once(work) {
  if (doing) return false;
  doing = true;
  try { return await work(); } finally { doing = false; }
}

/** Open the table for the campaign that is on. True when it is open. A refusal is said here. */
export const hostTable = (name = '') => once(() => host(name));

async function host(name = '', { quiet = false } = {}) {
  // Resolved at click time, not draw time: the campaign picked ten
  // seconds ago is the one the table should carry.
  // One that is put away is only looked at.
  const on = await activeCampaign().catch(() => null);
  const camp = isAway(on) ? null : on;
  const out = await session.openTable(name.trim() || 'DM', camp ? { campaignId: camp.id, campaignName: camp.name } : {});
  if (out?.error || out?.status === 403) {
    // The server only lets the machine it runs on open a table - a
    // player who could open one could rotate the code and lock the DM out.
    toast(out.error || 'Only the machine running the server can host', 'bad');
    return false;
  }
  await session.setLocalRole('dm');
  await refreshChrome().catch(() => {});
  if (!quiet) toast('The table is open', 'ok');
  return true;
}

/**
 * Begin the session, and open the table first where it is not. The DM's screen
 * goes to Run with it: one press of the switch at the top undoes that. True
 * when it has begun.
 */
export const startSession = (via) => once(() => start(via));

async function start(via) {
  // Begun already, by a press this button had not heard of.
  if (session.isOpen() && session.started()) return true;
  const opened = !session.isOpen();
  // On the DM's screens a campaign that is put away stands open to be read. In the Lobby nothing is picked then.
  const on = opened && via !== 'lobby' ? await activeCampaign().catch(() => null) : null;
  if (isAway(on)) { toast(`${on.name} is put away. Take it out again, or go to another campaign first.`, 'warn'); return false; }
  if (opened && !await host('', { quiet: true })) return false;
  const out = await session.setStarted(true);
  if (!out?.ok) { toast(out?.error || 'The server said no', 'bad'); return false; }
  // Now, and not when the rest below is done: by then the DM may have pressed Set up again.
  runScreen(true);
  await session.refresh().catch(() => {});
  // Every other seat is watching the same flag and leaves the queue on
  // its own - nobody has to be told to navigate. Of a table that was opened
  // just now nobody has the code yet.
  const code = session.current()?.code;
  toast(opened && code ? `Session started. The code for the players is ${code}` : 'Session started', 'ok');
  // The DM's own write never comes back over the wire, so the moment
  // every other seat gets from the table edge is fired here - and the
  // start goes on the record as a real event, for the Chronicle and
  // for anything that counts sessions.
  showMoment(SESSION_MOMENT);
  sfx.play('session-start');
  const campaignId = session.current()?.campaignId;
  await log('session_start', { at: new Date().toISOString(), via },
    { characterId: null, ...(campaignId ? { campaignId } : {}) }).catch(() => {});
  return true;
}
