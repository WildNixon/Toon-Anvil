/**
 * Notes from the DM: the pages of the World book the DM has shown.
 *
 * The server sends a player only shown pages, and of those only the parts
 * that are for the party or for a hero of theirs (redact_page in
 * tools/table.py). So there is nothing here to hide, and nothing shown means
 * no list. A name opens its text where it stands.
 */

import { el, getState, md } from '../../core/store.js';
import { db } from '../../core/db.js';
import { asReader, hasPicture, lookAt, pagesOf, partsOf } from '../../core/pages.js';
import { readMine, suggestForm, suggestedList } from '../../ui/suggest.js';
import * as session from '../../core/session.js';

let shown = [];
let says = '';

/**
 * Read them again. True when they say something else than before. With no
 * table there is no server rule to lean on: that is one device for everybody,
 * and it gets what the hero in hand would. The DM's own browser at an open
 * table gets what the whole party would.
 */
export async function readNotes({ first = false } = {}) {
  const answered = await readMine({ quick: !first });
  let rows;
  try { rows = await db.list('pages'); } catch { return answered; }   // not read is not gone
  shown = rows.filter((p) => p.shown === true && !p._error);
  if (session.me()?.role !== 'player') {
    const hero = session.isOpen() ? null : getState().characterId;
    shown = shown.map((p) => asReader(p, hero)).filter(Boolean);
  }
  const now = JSON.stringify(shown.map((p) => [p.id, p.campaignId, p.kind, p.name, p.order, p.picture?.url || p.picture, p.given?.at, partsOf(p).map((x) => x.text)]));
  const changed = now !== says;
  says = now;
  return changed || answered;
}

/** The handouts among them, the last one shown first. */
export const handoutsOf = (campaign) => pagesOf(shown, campaign).filter((p) => p.kind === 'handout')
  .sort((a, b) => String(b.given?.at || '').localeCompare(String(a.given?.at || '')));

const KIND = { lore: 'Lore', place: 'Place', quest: 'Quest', handout: 'Handout' };
const sorter = new Intl.Collator(undefined, { sensitivity: 'base', numeric: true });

/** The section, or null while the DM has shown nothing. `after` draws the screen. */
export function notesPanel(campaign, after = () => {}) {
  const mine = pagesOf(shown, campaign);
  if (!mine.length) return null;
  mine.sort((a, b) => (Number(a.order) || 0) - (Number(b.order) || 0) || sorter.compare(a.name || '', b.name || ''));
  return el('section', { class: 'panel rivets dm-notes', 'aria-label': 'Notes from the DM' },
    el('h3', {}, 'Notes from the DM'),
    mine.map((p) => {
      const text = partsOf(p).map((x) => x.text.trim()).filter(Boolean);
      const has = hasPicture(p);
      const look = has ? el('button', { class: 'handout-thumb', 'aria-label': `Look at ${p.name || 'the picture'}, full screen`,
        onClick: () => lookAt(p) }) : null;
      const fold = el('details', { 'data-keep': `note:${p.id}`, 'data-opened': 'false' },
        el('summary', {}, p.name || 'No name', el('small', {}, KIND[p.kind] || '')),
        look,
        text.length ? el('div', { class: 'note-text', html: text.map(md).join('') })
          : has ? null : el('p', { class: 'muted' }, 'No text yet.'),
        suggestForm({ key: p.id, pageId: p.id, after }));
      // The picture is asked for when somebody looks, and not before.
      if (has) fold.addEventListener('toggle', async () => {
        if (!fold.open || look.firstChild) return;
        const { thumb } = await import('../../ui/handout.js');
        if (!look.firstChild) look.append(thumb(p));
      });
      return fold;
    }), suggestedList());
}
