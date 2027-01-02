/**
 * Lines of the Story that were written while the server could not be heard. They
 * wait in this browser, and go out when it answers again.
 *
 * Only what is a note: a promise, a secret, a journal entry, somebody met. A die, a
 * turn that is over or a word to somebody is for now, and ten minutes later it would
 * be wrong, so those still say that they did not go.
 *
 * Each goes only from a seat that may say it: the DM's, or one with the hero whose line
 * it is. Whoever takes this phone next does not say it in their name. The id and the time of a line
 * say whether it is there already, for the answer alone may have been lost.
 */
const KEY = 'toonanvil.outbox';
const MOST = 200;
export const WAITS = new Set(['journal', 'npc_met', 'npc_relationship', 'dialogue_beat', 'choice_made', 'promise_made', 'promise_kept', 'promise_broken',
  'secret_learned', 'secret_used', 'quest_step', 'quest_complete', 'location_visited', 'suggestion']);

/** What waits: [{ dm, table, ev }]: written in the DM's seat or not, and at the table of which campaign. */
export function waiting() {
  try { const x = JSON.parse(localStorage.getItem(KEY)); return Array.isArray(x) ? x.filter((r) => r?.ev?.id && r.ev.type) : []; } catch { return []; }
}
function keep(rows) {
  if (rows.length) localStorage.setItem(KEY, JSON.stringify(rows)); else localStorage.removeItem(KEY);
}

/** Put a line by. False when it cannot wait, and then it is not saved, as before. */
export function putBy(ev, { dm = false, table = null } = {}) {
  if (!WAITS.has(ev.type)) return false;
  const rows = waiting();
  if (rows.length >= MOST) return false;
  try { keep([...rows, { dm, table, ev }]); return true; } catch { return false; }
}

let going = null;
/**
 * Send what waits and this seat `may` say, the oldest first. Gives how many are there now.
 * Stops when there is no answer, or none for now. One the server will not have is given to
 * `refused` and let go, or it would stand in front of the others for good. `waited` tells the
 * server to write it once, if two tabs send it, and into the evening it was written in.
 */
export function sendWaiting(db, may, refused = () => {}) {
  going ||= (async () => {
    let n = 0;
    for (const row of waiting().filter(may)) {
      const { ev } = row;
      try {
        // eslint-disable-next-line no-await-in-loop
        await db.appendEvents([{ ...ev, waited: true }]);
        n += 1;
      } catch (err) {
        if (err.waiting || ![400, 403, 409, 413].includes(err.status)) break;
        refused(ev, err);
      }
      keep(waiting().filter((r) => !(r.ev.id === ev.id && r.ev.ts === ev.ts)));
    }
    return n;
  })().finally(() => { going = null; });
  return going;
}
