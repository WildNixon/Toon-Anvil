/**
 * What the players suggested and the DM has not dealt with: a short list on
 * Story and on the Deck, and nothing at all when there is none.
 *
 * Kept is a hidden page, or a note on a person. Both are made so that the same
 * tap twice, or on two screens, makes one: the page's id comes from the
 * suggestion, and a note that is there is not added again.
 */

import { el, getState, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import { castOf } from '../../core/campaign.js';
import { addPage, longHash, newPart } from '../../core/pages.js';
import { answer, readSuggestions } from '../../core/suggestions.js';
import { askSheet } from '../../ui/kit.js';
import { keepText, noteOnce } from './book-data.js';

const FEW = 2;               // so that a talkative player does not fill the Deck

let waiting = [];
const done = new Set();      // answered here, for a list that was asked for before
const keyOf = (s) => `${s.characterId}\n${s.id}\n${s.ts}`;

/** Read again. True when the list is another one. */
export async function readSuggested() {
  const was = waiting.map(keyOf).join();
  try { waiting = (await readSuggestions()).filter((s) => s.state === 'waiting' && !done.has(keyOf(s))); } catch { return false; }
  return waiting.map(keyOf).join() !== was;
}

const heroName = (id) => (getState().characters || []).find((c) => c.id === id)?.name || 'A player';

/** The first words of it, for the name of a page. */
const nameFrom = (text) => {
  const line = text.split('\n')[0].trim();
  return line.length <= 60 ? line : `${line.slice(0, 60).replace(/\s+\S*$/, '')}...`;
};

const asPage = (s, campaign) => addPage({ id: `pg-${longHash(keyOf(s))}`, campaignId: campaign.id, kind: 'lore',
  name: nameFrom(s.text), source: `Suggested by ${heroName(s.characterId)}`,
  parts: [{ ...newPart(s.text), id: `pt-${longHash(keyOf(s))}` }] });

async function asNote(s, campaign) {
  const people = castOf((await db.list('npcs')).filter((n) => n.name && !n._error), campaign)
    .sort((a, b) => a.name.localeCompare(b.name));
  if (!people.length) { toast('There is nobody to add it to yet. Keep it as a page.', 'bad'); return false; }
  const id = await askSheet('Add it to whose notes?', (pick) => {
    const who = el('select', { 'aria-label': 'Person' }, people.map((p) => el('option', { value: p.id }, p.name)));
    return el('div', {}, who, el('button', { type: 'button', class: 'act sheet-act', onClick: () => pick(who.value) }, 'Add it'));
  });
  if (!id) return false;
  await noteOnce(people.find((p) => p.id === id), keepText(`${heroName(s.characterId)} suggests: ${s.text}`).text);
  return true;
}

/** The panel, or null. `redraw` draws the screen it stands on. */
export function suggestedPanel({ campaign, redraw }) {
  const mine = waiting.filter((s) => !s.campaignId || !campaign || s.campaignId === campaign.id);
  if (!mine.length) return null;
  const act = (s, label, as, said, make, more = {}) => el('button', { class: 'act ghost small', ...more, onClick: async (e) => {
    const row = e.target.closest('li');
    if (row.dataset.busy) return;
    row.dataset.busy = 'yes';
    try {
      if (await make() === false) { delete row.dataset.busy; return; }
      await answer(s, as);
    } catch (err) { delete row.dataset.busy; toast(err.message || String(err), 'bad'); return; }
    done.add(keyOf(s));
    waiting = waiting.filter((x) => x !== s && keyOf(x) !== keyOf(s));
    toast(said, 'ok');
    redraw();
  } }, label);
  const line = (s) => el('li', {},
    el('p', {}, el('strong', {}, `${heroName(s.characterId)}: `), s.text),
    el('div', { class: 'btnrow' },
      campaign ? act(s, 'Keep as a page', 'kept', 'Kept as a hidden page in the World book', () => asPage(s, campaign)) : null,
      campaign ? act(s, 'Add to a person', 'kept', 'Added to their notes', () => asNote(s, campaign)) : null,
      act(s, 'Dismiss', 'read', 'Dismissed. They see that you read it.', () => true)));
  return el('section', { class: 'panel rivets dm-suggested', 'aria-label': 'Suggested by players' },
    el('h3', {}, mine.length === 1 ? '1 suggestion from a player' : `${mine.length} suggestions from players`),
    el('ul', {}, mine.slice(0, FEW).map(line)),
    mine.length > FEW ? el('details', { class: 'desk-fold', 'data-keep': 'fold:dm-suggested', 'data-opened': 'false' },
      el('summary', {}, `${mine.length - FEW} more`), el('ul', {}, mine.slice(FEW).map(line))) : null);
}
