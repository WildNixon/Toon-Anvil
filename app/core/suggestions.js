/**
 * What a player suggests to the DM: "I think the baron is lying".
 *
 * Two kinds of line in the Story's log, and in no feed. `suggestion` is written
 * by the player of a hero, `suggestion_answered` by the DM. Only those two ever
 * read either (SUGGESTED in tools/table.py), and the server lets one seat have
 * ten waiting. The answer says "kept" or "read" and nothing more: not where it
 * went, because that is the DM's own page.
 */

import { db, SUGGESTED } from './db.js';
import { log } from './events.js';

export const LONGEST = 600;

// Random, and not counted on from the last line: a gap between two numbers
// would tell the others that something was written.
const newId = () => `sg-${[...crypto.getRandomValues(new Uint8Array(12))].map((b) => (b % 36).toString(36)).join('')}`;

const keyOf = (ev, line) => JSON.stringify([ev.characterId, line.id, line.ts]);

/** Send one. `pageId` is the note from the DM it is about, if any. */
export const suggest = (text, characterId, pageId = null) => log('suggestion',
  { text, ...(pageId ? { pageId } : {}) }, { id: newId(), characterId });

/** The DM is done with one: 'kept' or 'read'. */
export const answer = (it, as) => log('suggestion_answered', { id: it.id, ts: it.ts, as },
  { id: newId(), characterId: it.characterId, campaignId: it.campaignId });

/**
 * Those this seat may read, oldest first: { id, ts, characterId, campaignId,
 * text, pageId, state }, where `state` is 'waiting', 'kept' or 'read'.
 */
export async function readSuggestions() {
  const lines = await db.queryEvents({ type: ['suggestion', 'suggestion_answered'], limit: 0 });
  const said = new Map();
  for (const ev of lines) {
    if (ev.type !== 'suggestion_answered' || !ev.payload) continue;
    const key = keyOf(ev, ev.payload);
    // Two screens of the DM's may both have answered. Kept is kept.
    if (said.get(key) !== 'kept') said.set(key, ev.payload.as);
  }
  const all = new Map();
  for (const ev of lines) {
    if (ev.type !== 'suggestion' || !ev.payload?.text) continue;
    all.set(keyOf(ev, ev), { id: ev.id, ts: ev.ts, characterId: ev.characterId, campaignId: ev.campaignId || null,
      text: ev.payload.text, pageId: ev.payload.pageId || null, state: said.get(keyOf(ev, ev)) || 'waiting' });
  }
  return [...all.values()];
}
