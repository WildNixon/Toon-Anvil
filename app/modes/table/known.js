/**
 * Who knows whom, on the Party screen: a button, and only when the DM has shown
 * a tie between two that the players know. A player is sent nothing else.
 */

import { el, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import { hasTies, readWorld } from '../../core/ties.js';

let people = [];
let heroes = [];

/** The news may be about a person. Not read is not gone. */
export async function readKnown(news = null) {
  if (news && !news.gap && !news.changes.some((c) => ['npcs', 'table', 'characters'].includes(c.kind))) return;
  [people, heroes] = await Promise.all([db.list('npcs').catch(() => people), db.list('characters').catch(() => heroes)]);
}

export function knownPanel(campaign) {
  if (!campaign || !hasTies(readWorld({ campaign, people, heroes, players: true }))) return null;
  return el('section', { class: 'panel rivets known', 'aria-label': 'Who knows whom' },
    el('h3', {}, 'Who knows whom'),
    el('p', { class: 'muted' }, 'What you know of who is tied to whom.'),
    el('button', { class: 'act', 'data-keep': 'known:open', onClick: () => import('../../ui/web.js')
      .then((w) => w.openWeb({ players: true })).catch((err) => toast(err.message || String(err), 'bad')) }, 'Look at the web'));
}
