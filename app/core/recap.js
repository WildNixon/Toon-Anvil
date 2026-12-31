/**
 * RECAP - "last time", drafted out of the Story by plain code.
 *
 * A recap is a page of the kind 'recap' (core/pages.js): `night` is the number
 * of the night it tells of, `sessionId` the session, and its one part is for
 * the party. The DM edits it and shows it. A phone opens it by itself, once,
 * when another session is on: the server says when, as `opens`.
 *
 * THE DRAFT HOLDS NO SECRET because this file is never given one. The lines
 * come from GET /api/events?as=p-everybody, which is the Story as the server gives
 * it to a player with no hero: what they read, every player may. The DM's own
 * log is asked for one thing, which lines belong to which night, and nothing
 * of it is written here. Where there is no server there is no such rule, and
 * no draft.
 */

import { db } from './db.js';
import { changePage, longHash, newPage, newPart } from './pages.js';
import { forCampaign, openThreads } from './events.js';
import { nightsOf } from './chartdata.js';

const dot = (s) => { const t = String(s ?? '').replace(/\s+/g, ' ').trim(); return t && (/[.!?…"”]$/.test(t) ? t : `${t}.`); };
const short = (s, n = 200) => { const t = String(s ?? '').replace(/\s+/g, ' ').trim(); return t.length > n ? `${t.slice(0, n - 1).trimEnd()}…` : t; };

/** One line for the kinds a party would tell of. `who` is the hero's name. */
const SAID = {
  region_moved: (p) => p.regionName && `The party came to ${p.regionName}`,
  location_visited: (p, who) => p.name && `${who} went to ${p.name}`,
  npc_met: (p, who) => p.name && `${who} met ${p.name}${p.where ? ` in ${p.where}` : ''}`,
  promise_made: (p, who) => p.what && `${who} promised ${p.to || 'someone'}: ${p.what}`,
  promise_kept: (p, who) => `${who} kept a promise to ${p.to || 'someone'}`,
  promise_broken: (p, who) => `${who} broke a promise to ${p.to || 'someone'}`,
  secret_learned: (p, who) => p.what && `${who} learned: ${p.what}`,
  choice_made: (p, who) => p.what && `${who} chose: ${p.what}`,
  quest_step: (p) => p.quest && `${p.quest}: ${p.step || 'a step further'}`,
  quest_complete: (p) => p.quest && `The party finished ${p.quest}`,
  quest_state: (p, who, ev) => ['done', 'failed'].includes(p.state) && ev.summary,
  downed: (p, who) => `${who} fell in the fight`,
  level_up: (p, who) => p.level && `${who} reached level ${p.level}`,
  item_gained: (p, who) => p.items?.length && `${who} gained ${[].concat(p.items).join(', ')}`,
  journal: (p, who) => p.text && `${who} wrote: "${short(p.text)}"`,
};
const MOST = 14;

/**
 * A line with only words and numbers in it. A browser wrote it, and one odd
 * field in one line is no reason to have no recap of that night.
 */
const word = (v) => typeof v === 'string' || Number.isFinite(v);
function plain(ev) {
  const said = ev.payload && typeof ev.payload === 'object' ? Object.entries(ev.payload) : [];
  return { ...ev, summary: word(ev.summary) ? String(ev.summary) : '', payload: Object.fromEntries(said
    .map(([k, v]) => [k, k === 'items' && Array.isArray(v) ? v.filter(word) : v])
    .filter(([k, v]) => word(v) || (k === 'items' && Array.isArray(v)))) };
}

/** The lines both have, by what names one. */
const keyOf = (ev) => `${ev.characterId}\n${ev.id}\n${ev.ts}`;

/**
 * The words of the draft. `party` is one night as every player may read it,
 * `before` all they may read up to then, and `names` hero -> name. `most` is how
 * many things it tells: a recap is read aloud, so it is short.
 */
export function draftOf({ party, before = party, names = new Map(), most = MOST }) {
  const said = new Set();
  const told = [];
  for (const ev of party) {
    const line = SAID[ev.type]?.(ev.payload || {}, names.get(ev.characterId) || 'The party', ev);
    if (!line || said.has(line)) continue;
    said.add(line);
    told.push(dot(short(line, 260)));
  }
  const ends = party.filter((e) => e.type === 'encounter_end');
  const lost = ends.filter((e) => e.payload?.outcome === 'lost').length;
  const foes = party.filter((e) => e.type === 'kill').length;
  const fights = [ends.length === 1 ? `There was one fight${lost ? ', and it was lost' : ''}.` : ends.length
    ? `There were ${ends.length} fights${lost ? `, and ${lost === ends.length ? 'all' : lost} ${lost === 1 ? 'was' : 'were'} lost` : ''}.` : '',
  foes ? `${foes === 1 ? 'One foe was' : `${foes} foes were`} beaten.` : ''].filter(Boolean).join(' ');
  const open = openThreads(before).filter((t) => t.kind === 'promise' || t.kind === 'quest').slice(-5).map((t) => dot(short(t.summary)));
  return [told.slice(0, most).join(' ') + (told.length > most ? ` And ${told.length - most} more things.` : ''),
    fights, open.length ? `**Still open.** ${open.join(' ')}` : ''].filter((s) => s.trim()).join('\n\n');
}

/** The nights the DM's log has for this campaign, the newest last: [{ n, events, sessionId }]. */
export const nightsFor = (log, campaign) => nightsOf(forCampaign(log, campaign.id).events)
  .map((night) => ({ ...night, sessionId: night.events.find((e) => e.sessionId)?.sessionId || null }));

/** The draft of one of those nights, or null where no server says what players read. `log` is what db.partyLog() gave, for whoever wants many. */
export async function draftNight(night, campaign, names, most = MOST, log = null) {
  if (!db.partyLog) return null;
  const all = (log || await db.partyLog(campaign.id)).map(plain);
  const mine = new Set(night.events.map(keyOf));
  const party = all.filter((e) => mine.has(keyOf(e)));
  const last = party.at(-1)?.ts || '';
  return { party, text: draftOf({ party, before: all.filter((e) => String(e.ts) <= last), names, most }) };
}

/** The page of a night is made once, on whichever screen. Hidden until the DM shows it. */
export async function keepRecap(campaign, night, { name, text }) {
  const about = night.sessionId || night.events[0]?.ts || String(night.n);
  const { record } = await db.add('pages', { ...newPage({ campaignId: campaign.id, kind: 'recap', name }),
    id: `pg-${longHash(`recap\n${campaign.id}\n${about}`)}`, parts: [newPart(text, 'party')],
    night: night.n, ...(night.sessionId ? { sessionId: night.sessionId } : {}) });
  return record;
}

/** So long a recap can be smoothed in one go, in UTF-8: what the server lets a model write back. */
export const LONGEST = 18000;
const lettersOf = (text) => new TextEncoder().encode(text).length;
/** What a model is asked, to smooth a recap. The words are the DM's, so the DM reads them before they go to a service. */
export const smoothAsk = (text) => ({ maxTokens: Math.max(500, Math.ceil(lettersOf(text) / 3)), temperature: 0.5, prompt: text,
  system: 'You rewrite the notes of a tabletop game master as a short "last time" that is read aloud. '
    + 'Keep every name and every fact as it stands. Add nothing that is not there. No headings.' });

/**
 * Show it or take it back. `during` is the session that is being played: shown
 * then, it waits for the next one like that session's own (`shownIn`).
 */
export const showRecap = (page, shown, during = null) => changePage(page, (now) => ({ ...now, shown, shownIn: shown ? during : null }));

/** Does it open now? `at` is the status of the table. redact_page in tools/table.py is the rule, and this is what the DM is told of it. */
export const opensNow = (page, at) => Boolean(at?.open) && (!at.sessionId || ![page.sessionId, page.shownIn].includes(at.sessionId));
