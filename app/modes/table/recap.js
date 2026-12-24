/**
 * "Last time": the recap opens by itself on a player's phone, once, when the
 * next session is on. When that is the server says (`opens`, in redact_page in
 * tools/table.py). heard.js asks here each time it has read the pages.
 *
 * It waits until the player has a hero in hand or the session has started, so
 * that it does not cover the choice of one. After that it is in the Chronicle.
 */

import * as session from '../../core/session.js';
import { partsOf, recapsIn } from '../../core/pages.js';

const KEY = 'toonanvil.recaps';
const seen = new Set();            // for a phone that keeps nothing

const opened = () => {
  try { return new Set([...seen, ...JSON.parse(localStorage.getItem(KEY) || '[]')]); } catch { return seen; }
};
function remember(ids) {
  for (const id of ids) seen.add(id);
  try { localStorage.setItem(KEY, JSON.stringify([...opened()].slice(-60))); } catch { /* once for as long as the page is open */ }
}

/** `rows` is what this seat may read. Of several it opens the newest, and the others count as opened. */
export async function hearRecap(rows) {
  const had = opened();
  const fresh = recapsIn(rows).filter((p) => p.shown === true && p.opens === true && !had.has(p.id) && partsOf(p).some((x) => x.text.trim()));
  if (!fresh.length || !(session.started() || session.me()?.characterIds?.length)) return;
  let viewer;
  try { viewer = await import('../../ui/handout.js'); } catch { return; }      // the next read tries again
  remember(fresh.map((p) => p.id));
  viewer.bring(fresh[0]);
}
