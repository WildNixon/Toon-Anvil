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

/** What waits: [{ dm, ev }]. */
export function waiting() {
  try { const x = JSON.parse(localStorage.getItem(KEY)); return Array.isArray(x) ? x.filter((r) => r?.ev?.id && r.ev.type) : []; } catch { return []; }
}
function keep(rows) {
  if (rows.length) localStorage.setItem(KEY, JSON.stringify(rows)); else localStorage.removeItem(KEY);
}

/** Put a line by. False when it cannot wait, and then it is not saved, as before. */
export function putBy(ev, dm = false) {
  if (!WAITS.has(ev.type)) return false;
  const rows = waiting();
  if (rows.length >= MOST) return false;
  try { keep([...rows, { dm, ev }]); return true; } catch { return false; }
}

let going = null;
/**
 * Send what waits and this seat `may` say, the oldest first. Gives how many are there now.
 * Stops at the first that does not go. One the server cannot take as it is (400, 413) is
 * given to `refused` and let go, or it would stand in front of the others for good.
 */
export function sendWaiting(db, may, refused = () => {}) {
  going ||= (async () => {
    let n = 0;
    for (const row of waiting().filter(may)) {
      const { ev } = row;
      try {
        // eslint-disable-next-line no-await-in-loop
        const there = await db.queryEvents({ type: ev.type, limit: 50, own: ev.characterId });
        // eslint-disable-next-line no-await-in-loop
        if (!there.some((e) => e.id === ev.id && e.ts === ev.ts)) await db.appendEvents([ev]);
        n += 1;
      } catch (err) {
        if (![400, 413].includes(err.status)) break;
        refused(ev, err);
      }
      keep(waiting().filter((r) => !(r.ev.id === ev.id && r.ev.ts === ev.ts)));
    }
    return n;
  })().finally(() => { going = null; });
  return going;
}
