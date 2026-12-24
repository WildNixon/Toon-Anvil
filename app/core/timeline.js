/**
 * THE TIMELINE - what was, what was played, and what is coming.
 *
 * WHERE AN EVENT LIVES. Each one is a page of kind 'event' (core/pages.js):
 *
 *   { kind: 'event', name: '', parts: [{ text: the line, who: 'party' }],
 *     day?,    a campaign day, before 1 for what was before the campaign
 *     year?,   when only the year is known
 *     when?,   loose words, "long ago", when not even that is
 *     clock? } the strike that wrote it (core/strikes.js). The DM's alone
 *
 * On the campaign record 500 of them would be sent to every phone each time a
 * clock ticks, and two DM screens would write over each other's lines. A kind
 * of record of its own would be the same rule for who reads it a second time,
 * and backups, daily copies, links, Find and the World book would each have to
 * learn of it. A page has all of that: one small file each, hidden until
 * shown, read by redact_page in tools/table.py, which fails closed.
 *
 * What was PLAYED is not written down again. It is read out of the Story, in
 * outline: nights, quests, places, and who went down.
 *
 * REMINDERS are not another thing. What stands on a coming day is said to the
 * DM when that day comes. `campaign.heard` is { day, at }: up to which day the
 * DM has read them, so that none is missed when several days pass at once and
 * none is said twice. It is never sent to a player.
 */

import { addPage, newPart, partsOf } from './pages.js';
import { numberSessions } from './events.js';
import { calendarOf, dayOf, dateOf, whenWords } from './calendar.js';

const int = Number.isInteger;

/** The one place here that asks whether players may see a page. */
export const isOut = (page) => page.shown === true;

/** The line of an event, links and all. */
export const lineOf = (page) => [page.name, ...partsOf(page).map((p) => p.text)].filter((s) => typeof s === 'string' && s.trim()).join('. ');

/** Save one, hidden from players. `at` is what readWhen() answered. */
export const addEvent = (campaign, text, at) => addPage({ campaignId: campaign.id, kind: 'event', name: '',
  parts: [newPart(text, 'party')], ...at });

/** The three fields that say when, with the others emptied. */
export const whenFields = (at) => ({ day: null, year: null, when: null, ...at });

/* ------------------------------------------------------------------ */
/* in order                                                            */
/* ------------------------------------------------------------------ */

/** Where an event stands. A year is before its first day, loose words before all. */
function placeOf(cal, p) {
  if (int(p.day)) return p.day;
  if (!int(p.year)) return -Infinity;
  if (cal) return dayOf(cal, { year: p.year, month: 0, date: 1 }) - 0.5;
  return -1e9 + p.year;      // with no calendar a year can only be history
}

const sideOf = (at, today) => (at < 1 ? 'history' : at > today ? 'coming' : 'played');

/**
 * Everything in order, the oldest first:
 * [{ id, side, at, when, page } or { id, side, at, when, ev, text, mark }].
 */
export function timelineOf({ campaign, pages, log = [], say }) {
  const cal = calendarOf(campaign);
  const today = Number(campaign.day) || 1;
  const own = pages.filter((p) => !p._error && lineOf(p)).map((page) => {
    const at = placeOf(cal, page);
    // This very year is neither past nor coming until its days are.
    const side = !int(page.day) && int(page.year) && cal && page.year === dateOf(cal, today).year ? 'played' : sideOf(at, today);
    return { id: page.id, at, side, when: whenWords(cal, page), page, ts: page.createdAt || '' };
  });
  const played = playedOf(log, { today, say }).map((x) => ({ ...x, side: 'played', when: whenWords(cal, { day: x.at }) }));
  return [...own, ...played].sort((a, b) => a.at - b.at || Number(Boolean(a.page)) - Number(Boolean(b.page))
    || String(a.ts).localeCompare(String(b.ts)) || a.id.localeCompare(b.id));
}

/* ------------------------------------------------------------------ */
/* what was played                                                     */
/* ------------------------------------------------------------------ */

const TOLD = {
  region_moved: 'place', location_visited: 'place', quest_complete: 'quest', downed: 'down',
  quest_state: 'quest',
};

/**
 * The log in outline: [{ id, at, ts, ev, text, mark }]. Few lines say which
 * day it was, so the day goes on from the last one that did. `say(ev)` is how
 * this seat reads a line.
 */
export function playedOf(log, { today = 1, say = (ev) => ev.summary } = {}) {
  const { of } = numberSessions(log);
  const dayIn = (ev) => (int(ev.payload?.day) ? ev.payload.day : null);
  const first = log.find((ev) => dayIn(ev) !== null);
  let day = !first ? today : first.type === 'day_advanced' && !first.payload.jumped ? Math.max(1, dayIn(first) - 1) : dayIn(first);
  const nights = new Set();
  const said = new Set();
  const out = [];
  for (const ev of log) {
    day = dayIn(ev) ?? day;
    const n = of.get(ev.sessionId);
    if (n && !nights.has(n) && ev.cat !== 'world') {
      nights.add(n);
      out.push({ id: `night-${n}`, at: day, ts: ev.ts, ev, text: `Night ${n} was played`, mark: 'night' });
    }
    if (!TOLD[ev.type]) continue;
    if (ev.type === 'quest_state' && !['done', 'failed'].includes(ev.payload?.state)) continue;
    const text = String(say(ev) || '').trim();
    const key = `${day}\n${text}`;
    if (!text || said.has(key)) continue;       // three of them walked into one inn
    said.add(key);
    out.push({ id: ev.id, at: day, ts: ev.ts, ev, text, mark: TOLD[ev.type] });
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* reminders                                                           */
/* ------------------------------------------------------------------ */

/** What has come and the DM has not read yet, the oldest first. */
export function dueOf(campaign, pages) {
  const today = Number(campaign.day) || 1;
  const heard = campaign.heard || { day: today - 1, at: '' };
  return pages.filter((p) => int(p.day) && !p._error && p.day <= today
    // A clock may write one for a day whose others were read this morning.
    && (p.day > heard.day || (p.clock && String(p.createdAt) > String(heard.at))))
    .sort((a, b) => a.day - b.day || String(a.createdAt).localeCompare(String(b.createdAt)));
}

/** In a change of the campaign: the DM has read what is due. */
export const hear = (c) => { c.heard = { day: Number(c.day) || 1, at: new Date().toISOString() }; };

/** In a change of the campaign, before `day` is written: what lies between is not read yet. */
export function daysPass(c, to) {
  const was = Number(c.day) || 1;
  c.heard = c.heard || { day: was, at: new Date().toISOString() };
  // Back in time: those days come again.
  if (to <= c.heard.day) c.heard = { ...c.heard, day: to - 1 };
}
