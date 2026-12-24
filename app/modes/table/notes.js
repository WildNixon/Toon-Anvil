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
import { pagesOf, partsOf } from '../../core/pages.js';
import { asParty, STATES, stepsOf } from '../../core/quests.js';
import { castOf } from '../../core/campaign.js';
import * as session from '../../core/session.js';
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
 * table there is no server rule to lean on: this is the DM's own browser on
 * the player's side, and it gets what the whole party would.
 */
export async function readNotes() {
  let rows;
  try { rows = await listTogether('pages'); } catch { return false; }   // not read is not gone
  shown = rows.filter((p) => p.shown === true && !p._error);
  if (session.me()?.role !== 'player') {
    shown = shown.map(asParty);
  }
  // A name is asked for only when a quest says who gave it.
  if (shown.some((p) => p.giverId)) people = await db.list('npcs').catch(() => people);
  const now = JSON.stringify(shown.map((p) => [p.id, p.campaignId, p.kind, p.name, p.order, partsOf(p).map((x) => x.text),
    ...(p.kind === 'quest' ? [p.state, p.reward, giverOf(p), p.regionId, p.placeId, stepsOf(p).map((s) => [s.text, s.done])] : [])]));
  const changed = now !== says;
  says = now;
  return changed;
}

const giverOf = (q) => (q.giverId && people.find((n) => n.id === q.giverId && n.shown !== false)?.name) || '';

const KIND = { lore: 'Lore', place: 'Place', quest: 'Quest', handout: 'Handout' };
const sorter = new Intl.Collator(undefined, { sensitivity: 'base', numeric: true });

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
      return el('details', { 'data-keep': `note:${q.id}`, 'data-opened': 'false', 'data-quest': q.id },
        el('summary', {}, q.name || 'No name', el('small', {}, STATES[q.state] || '')),
        el('div', { class: 'note-text' },
          facts.map(([label, x]) => el('p', {}, el('strong', {}, `${label}: `), x)),
          steps.length ? el('ul', { class: 'quest-list' }, steps.map((s) => el('li', { class: s.done === true ? 'is-done' : '' },
            el('span', { class: 'quest-tick', 'aria-hidden': 'true' }, s.done === true ? '\u2713' : ''),
            el('span', {}, plainLinks(s.text), s.done === true ? el('span', { class: 'vh' }, ' (done)') : null)))) : null,
          text.length ? el('div', { html: text.map(md).join('') }) : null,
          facts.length || steps.length || text.length ? null : el('p', { class: 'muted' }, 'Nothing more is known yet.')));
    }));
}

/** The section, or null while the DM has shown nothing. */
export function notesPanel(campaign) {
  const mine = pagesOf(shown, campaign).filter((p) => p.kind !== 'quest');
  if (!mine.length) return null;
  mine.sort((a, b) => (Number(a.order) || 0) - (Number(b.order) || 0) || sorter.compare(a.name || '', b.name || ''));
  return el('section', { class: 'panel rivets dm-notes', 'aria-label': 'Notes from the DM' },
    el('h3', {}, 'Notes from the DM'),
    mine.map((p) => {
      const text = partsOf(p).map((x) => x.text.trim()).filter(Boolean);
      const chip = isNew(p.id) ? el('span', { class: 'chip accent' }, 'New') : null;
      return el('details', { 'data-keep': `note:${p.id}`, 'data-opened': 'false',
        onToggle: (e) => { if (e.target.open) opened(p.id); } },
        el('summary', {}, p.name || 'No name', el('small', {}, KIND[p.kind] || ''), ' ', chip),
        text.length ? el('div', { class: 'note-text', html: text.map(md).join('') })
          : el('p', { class: 'muted' }, 'No text yet.'));
    }));
}
