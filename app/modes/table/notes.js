/**
 * Notes from the DM: the pages of the World book the DM has shown.
 *
 * The server sends a player only shown pages, and of those only the parts
 * that are for the party or for a hero of theirs (redact_page in
 * tools/table.py). So there is nothing here to hide, and nothing shown means
 * no list. A name opens its text where it stands.
 */

import { el, md } from '../../core/store.js';
import { db } from '../../core/db.js';
import { pagesOf, partsOf } from '../../core/pages.js';
import * as session from '../../core/session.js';

let shown = [];
let want = null;

/** What the Party screen is opened for, once: { page }, or { map, pin }. */
export const wantOnTable = (what) => { want = what; };
export function wantedOnTable() { const was = want; want = null; return was; }

let says = '';

/**
 * Read them again. True when they say something else than before. With no
 * table there is no server rule to lean on: this is the DM's own browser on
 * the player's side, and it gets what the whole party would.
 */
export async function readNotes() {
  let rows;
  try { rows = await db.list('pages'); } catch { return false; }   // not read is not gone
  shown = rows.filter((p) => p.shown === true && !p._error);
  if (session.me()?.role !== 'player') {
    shown = shown.map((p) => ({ ...p, parts: partsOf(p).filter((x) => x.who === 'party') }));
  }
  const now = JSON.stringify(shown.map((p) => [p.id, p.campaignId, p.kind, p.name, p.order, partsOf(p).map((x) => x.text)]));
  const changed = now !== says;
  says = now;
  return changed;
}

const KIND = { lore: 'Lore', place: 'Place', quest: 'Quest', handout: 'Handout' };
const sorter = new Intl.Collator(undefined, { sensitivity: 'base', numeric: true });

/** The section, or null while the DM has shown nothing. */
export function notesPanel(campaign) {
  const mine = pagesOf(shown, campaign);
  if (!mine.length) return null;
  mine.sort((a, b) => (Number(a.order) || 0) - (Number(b.order) || 0) || sorter.compare(a.name || '', b.name || ''));
  return el('section', { class: 'panel rivets dm-notes', 'aria-label': 'Notes from the DM' },
    el('h3', {}, 'Notes from the DM'),
    mine.map((p) => {
      const text = partsOf(p).map((x) => x.text.trim()).filter(Boolean);
      return el('details', { 'data-keep': `note:${p.id}`, 'data-opened': 'false' },
        el('summary', {}, p.name || 'No name', el('small', {}, KIND[p.kind] || '')),
        text.length ? el('div', { class: 'note-text', html: text.map(md).join('') })
          : el('p', { class: 'muted' }, 'No text yet.'));
    }));
}
