/**
 * Notes from the DM: the pages of the World book the DM has shown.
 *
 * The server sends a player only shown pages, and of those only the parts
 * that are for the party or for a hero of theirs (redact_page in
 * tools/table.py). So there is nothing here to hide, and nothing shown means
 * no list. A name opens its text where it stands.
 */

import { el, md, plainLinks } from '../../core/store.js';
import { db, listTogether } from '../../core/db.js';
import { hasPicture, lookAt, pagesOf, partsOf, recapsIn, sorter } from '../../core/pages.js';
import { asSeen, STATES, stepsOf } from '../../core/quests.js';
import { readMine, suggestForm, suggestedList } from '../../ui/suggest.js';
import { isPhone } from '../../ui/layers.js';
import { isNew, opened } from './heard.js';

let shown = [];
let people = [];
let want = null;

/** What the Party screen is opened for, once: { page }, or { map, pin }. */
export const wantOnTable = (what) => { want = what; };
export function wantedOnTable() { const was = want; want = null; return was; }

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
  try { rows = await listTogether('pages'); } catch { return answered; }   // not read is not gone
  shown = asSeen(rows);
  // A name is asked for only when a quest says who gave it.
  if (shown.some((p) => p.giverId)) people = await db.list('npcs').catch(() => people);
  const now = JSON.stringify(shown.map((p) => [p.id, p.campaignId, p.kind, p.name, p.order, p.picture?.url || p.picture, p.given?.at, partsOf(p).map((x) => x.text), p.day, p.year, p.when,
    ...(p.kind === 'quest' ? [p.state, p.reward, giverOf(p), p.regionId, p.placeId, stepsOf(p).map((s) => [s.text, s.done])] : [])]));
  const changed = now !== says;
  says = now;
  return changed || answered;
}

const giverOf = (q) => (q.giverId && people.find((n) => n.id === q.giverId && n.shown !== false)?.name) || '';
/** The handouts among them, the last one shown first. */
export const handoutsOf = (campaign) => pagesOf(shown, campaign).filter((p) => p.kind === 'handout')
  .sort((a, b) => String(b.given?.at || '').localeCompare(String(a.given?.at || '')));

/** The recaps the DM has shown, the newest first. */
export const shownRecaps = (campaign) => recapsIn(pagesOf(shown, campaign));

const KIND = { lore: 'Lore', place: 'Place', quest: 'Quest', handout: 'Handout' };

/** How many of them hold something this player has not opened yet. */
export const newNotes = (campaign) => pagesOf(shown, campaign).filter((p) => !['event', 'recap'].includes(p.kind) && isNew(p.id)).length;

/** The page of a phone's Party a shown page of the World book stands on. Null for a recap, which stands in the Chronicle. */
export function whereShown(id) {
  const { kind } = shown.find((p) => p.id === id) || {};
  return kind === 'recap' ? null : kind === 'event' ? 'world' : 'notes';
}

/** The events of the timeline the DM has shown. */
export const shownEvents = (campaign) => pagesOf(shown, campaign).filter((p) => p.kind === 'event');

/** The quests the DM has shown, the open ones first. Null while there are none. */
export function questsPanel(campaign) {
  const mine = pagesOf(shown, campaign).filter((p) => p.kind === 'quest');
  if (!mine.length) return null;
  const rank = (q) => ({ open: 0, rumour: 1, done: 3, failed: 3 }[q.state] ?? 2);
  mine.sort((a, b) => rank(a) - rank(b) || sorter.compare(a.name || '', b.name || ''));
  return el('section', { class: 'panel rivets dm-notes party-quests', 'aria-label': 'Quests' },
    el('h3', {}, 'Quests'),
    mine.map((q) => {
      const text = partsOf(q).map((x) => x.text.trim()).filter(Boolean);
      const steps = stepsOf(q);
      const place = [shown.find((p) => p.id === q.placeId)?.name,
        (campaign?.regions || []).find((r) => r.id === q.regionId)?.name].filter(Boolean).join(', ');
      const facts = [['From', giverOf(q)], ['Where', place], ['Reward', q.reward && plainLinks(q.reward)]].filter(([, x]) => x);
      return el('details', { 'data-keep': `note:${q.id}`, 'data-opened': 'false', 'data-quest': q.id,
        onToggle: (e) => { if (e.target.open) opened(q.id); } },
        // The door of a phone counts it, so there it says which one is meant.
        el('summary', {}, q.name || 'No name', el('small', {}, STATES[q.state] || ''), ...(isPhone() && isNew(q.id) ? [' ', el('span', { class: 'chip accent' }, 'New')] : [])),
        el('div', { class: 'note-text' },
          facts.map(([label, x]) => el('p', {}, el('strong', {}, `${label}: `), x)),
          steps.length ? el('ul', { class: 'quest-list' }, steps.map((s) => el('li', { class: s.done === true ? 'is-done' : '' },
            el('span', { class: 'quest-tick', 'aria-hidden': 'true' }, s.done === true ? '\u2713' : ''),
            el('span', {}, plainLinks(s.text), s.done === true ? el('span', { class: 'vh' }, ' (done)') : null)))) : null,
          text.length ? el('div', { html: text.map(md).join('') }) : null,
          facts.length || steps.length || text.length ? null : el('p', { class: 'muted' }, 'Nothing more is known yet.')));
    }));
}

/** The section, or null while the DM has shown nothing. `after` draws the screen. */
export function notesPanel(campaign, after = () => {}) {
  const mine = pagesOf(shown, campaign).filter((p) => !['quest', 'event', 'recap'].includes(p.kind));
  if (!mine.length) return null;
  mine.sort((a, b) => (Number(a.order) || 0) - (Number(b.order) || 0) || sorter.compare(a.name || '', b.name || ''));
  return el('section', { class: 'panel rivets dm-notes', 'aria-label': 'Notes from the DM' },
    el('h3', {}, 'Notes from the DM'),
    mine.map((p) => {
      const text = partsOf(p).map((x) => x.text.trim()).filter(Boolean);
      const has = hasPicture(p);
      const look = has ? el('button', { class: 'handout-thumb', 'aria-label': `Look at ${p.name || 'the picture'}, full screen`,
        onClick: () => lookAt(p) }) : null;
      const chip = isNew(p.id) ? el('span', { class: 'chip accent' }, 'New') : null;
      const fold = el('details', { 'data-keep': `note:${p.id}`, 'data-opened': 'false',
        onToggle: (e) => { if (e.target.open) opened(p.id); } },
        el('summary', {}, p.name || 'No name', el('small', {}, KIND[p.kind] || ''), ' ', chip),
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
