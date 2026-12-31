/**
 * "The DM has something for you": on a player's phone, whatever screen it is
 * on, when the DM has opened something to them. It does not say what, since a
 * phone on a table is read by more than one person. The words are kept in
 * Notes from the DM (notes.js), marked as new until they are opened.
 *
 * What the DM shows "now" opens by itself (ui/handout.js), and then nothing
 * else says so: one read of the pages, and one notice.
 *
 * A rumour that the DM lets go round is said with its words: it is what people
 * say, and everybody at the table hears it. It is kept in the Story.
 */

import { getState, toast } from '../../core/store.js';
import { listTogether } from '../../core/db.js';
import { hasPicture, partsOf } from '../../core/pages.js';
import { campaignHere } from '../../core/campaign.js';
import { logOf } from '../../core/events.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { offer } from '../../ui/cards.js';
import { isPhone } from '../../ui/layers.js';
import { go } from '../../app.js';
import { isHeard } from '../chronicle/recap.js';
import { hearRecap } from './recap.js';
import { wantOnTable } from './notes.js';

let known = null;                 // what this seat could read when last asked
let whose = '';
let viewer = null;                // ui/handout.js, once there was something to show
const fresh = new Set();          // pages with something not opened yet

export const isNew = (pageId) => fresh.has(pageId);
export const opened = (pageId) => fresh.delete(pageId);

/** Shows what was handed out this minute, and closes what was taken back. The ids it showed. */
async function handOver(rows) {
  if (!viewer && !rows.some((p) => p.given?.ago !== undefined)) return [];
  try { viewer ||= await import('../../ui/handout.js'); } catch { return []; }   // the toast says it then
  return viewer.hear(rows);
}

/**
 * `say` is false for what a hero brought along: nobody told them that now.
 * `hand` is false when this screen has only just opened.
 */
async function look(say = true, hand = true) {
  const me = session.me();
  if (!session.isOpen() || me?.role !== 'player') { known = null; fresh.clear(); viewer?.hear([]); return; }
  let rows;
  try { rows = await listTogether('pages'); } catch { setTimeout(look, 3000, say, hand); return; }
  const up = hand ? await handOver(rows) : [];
  if (!up.length) hearRecap(rows);
  rows = rows.filter((p) => p.kind !== 'recap');       // it says so itself, once
  const now = new Map(rows.filter((p) => p.shown === true).flatMap((p) => [[`${p.id}/`, p.id],
    ...(hasPicture(p) ? [[`${p.id}/picture`, p.id]] : []),
    ...partsOf(p).filter((x) => x.text.trim()).map((x) => [`${p.id}/${x.id}`, p.id])]));
  const mine = JSON.stringify([me.id, me.characterIds]);
  const came = known && mine === whose && say ? [...now.keys()].filter((k) => !known.has(k)) : [];
  known = new Set(now.keys());
  whose = mine;
  if (!came.length) return;
  const pages = new Set(came.map((k) => now.get(k)));
  for (const id of pages) if (!viewer?.isOpen(id)) fresh.add(id);
  live.wake('notes');             // the Party screen marks it
  if ([...pages].every((id) => up.includes(id))) return;
  // On a phone an event of the timeline is behind another door than the notes.
  const past = (id) => isPhone() && rows.find((p) => p.id === id)?.kind === 'event';
  if (getState().mode === 'table') {
    toast([...pages].every(past) ? 'The DM has something for you, in the Timeline. Tap the day and the place.' : 'The DM has something for you, in Notes from the DM.');
    return;
  }
  for (const id of pages) {
    offer({ id: `note:${id}`, kind: 'note', title: 'The DM has something for you.', text: past(id) ? 'It is on Party, in the Timeline.' : 'It is on Party, in Notes from the DM.',
      seen: () => !fresh.has(id), yes: { label: 'Read it', run: () => { if (isPhone()) wantOnTable({ page: id }); go('table'); } } });
  }
}

let rumours = null;               // those this seat has heard of: { whose, ids }
let asking = Promise.resolve();
/** What was said before this screen opened is in the Story, and no news. One look at a time: the next one sees what this one said. */
const hearRumours = () => { asking = asking.then(async () => {
  const me = session.me();
  if (!session.isOpen() || me?.role !== 'player') { rumours = null; return; }
  const all = (await logOf(['rumour_heard'])).filter((e) => isHeard(e, campaignHere()) && e.payload?.what);
  const came = rumours?.whose === me.id ? all.filter((e) => !rumours.ids.has(e.id)) : [];
  rumours = { whose: me.id, ids: new Set(all.map((e) => e.id)) };
  for (const e of came) offer({ id: `rumour:${e.id}`, kind: 'note', title: 'Word is going round', text: e.payload.what });
}).catch(() => {}); };              // offline: the next line looks again

export function listen() {
  look(false, false);
  hearRumours();
  live.subscribe(['events', 'table'], hearRumours);
  live.subscribe(['pages', 'table'], async ({ changes, gap }) => {
    if (!gap && !changes.some((c) => c.kind === 'pages')) {
      await session.refresh();    // which heroes are theirs now
      look(false);
    } else look();
  });
}
