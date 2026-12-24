/**
 * STRIKES - what a clock does when its last part fills.
 *
 *   clock.strikes = [
 *     { id, kind: 'standing', factionId, by },     by from -20 to 20
 *     { id, kind: 'quest', questId, state },
 *     { id, kind: 'reminder', text, after },       so many days later, 0 is now
 *   ]
 *   clock.dueDay?   the clock fills by itself when this day comes
 *   clock.fired?    the last strike: { id, n, day, from, standing: [{ factionId,
 *                   by, value }], todo: [], did: [], again?, undone? }
 *
 * ONCE. A standing is on the same record as the clock and is changed in the
 * same save, so two DM screens cannot both do it: the second is refused, reads
 * the record and finds `fired`. Quests and reminders are records of their own.
 * They are written down in `fired.todo` in that same save, and done after it
 * by whichever screen gets there; doing one twice changes nothing. A clock
 * strikes again only when it was undone, or emptied and filled anew.
 *
 * PLAYERS are sent none of these fields (redact_campaign in tools/table.py),
 * and the line that says why a standing moved is the DM's alone.
 */

import { db } from './db.js';
import { advanceDayClocks, changeCampaign, tickClock } from './campaign.js';
import { logAfter } from './events.js';
import { changePage, longHash, newPage, newPart, removePage } from './pages.js';
import { STATES, stateOf } from './quests.js';
import { daysPass } from './timeline.js';

const list = (x) => (Array.isArray(x) ? x : []);
const held = (n) => Math.max(-10, Math.min(10, n));

export const strikesOf = (clock) => list(clock?.strikes).filter((s) => s && typeof s === 'object');
export const isFull = (clock) => Number(clock.filled) >= Number(clock.size);

/** Can the last strike be taken back? */
export const canUndo = (clock) => Boolean(clock.fired && !clock.fired.undone && !list(clock.fired.todo).length);

/* ------------------------------------------------------------------ */
/* inside a change of the campaign                                     */
/* ------------------------------------------------------------------ */

/** The clock `id` has just come to full in `c`. Answers what it did, or null. */
function strike(c, id, from) {
  const clock = list(c.clocks).find((x) => x.id === id);
  const plan = strikesOf(clock);
  if (!plan.length || (clock.fired && !clock.fired.again && !clock.fired.undone)) return null;
  const n = (Number(clock.fired?.n) || 0) + 1;
  const fired = { id: `${id}:${n}`, n, day: Number(c.day) || 1, from, standing: [], todo: [], did: [] };
  for (const s of plan) {
    if (s.kind !== 'standing') { fired.todo.push(s); continue; }
    const f = list(c.factions).find((x) => x.id === s.factionId);
    if (!f) continue;
    const was = Number(f.standing) || 0;
    f.standing = held(was + (Number(s.by) || 0));
    fired.standing.push({ factionId: f.id, by: f.standing - was, value: f.standing });
  }
  clock.fired = fired;
  return fired;
}

/**
 * Set how full a clock is. Answers { clock, struck, fired }, or null when it
 * is gone.
 */
export function fillClock(c, id, filled) {
  const at = list(c.clocks).findIndex((x) => x.id === id);
  if (at < 0) return null;
  const was = c.clocks[at];
  const clock = tickClock(was, filled - (Number(was.filled) || 0));
  if (clock.filled === 0 && clock.fired) clock.fired = { ...clock.fired, again: true };
  c.clocks = c.clocks.map((x, i) => (i === at ? clock : x));
  const struck = isFull(clock) && !isFull(tickClock(was, 0));
  return { clock, struck, fired: struck ? strike(c, id, Number(was.filled) || 0) : null };
}

/**
 * One day on (`to` null), or straight to a day. Clocks tied to the day tick
 * when a day passes, and not when the DM sets the date. One that has a day of
 * its own strikes when that day comes or is passed. Answers [{ clock, fired }].
 */
export function turnDay(c, to = null) {
  const was = Number(c.day) || 1;
  const day = to ?? was + 1;
  daysPass(c, day);
  c.day = day;
  const before = new Map(list(c.clocks).map((x) => [x.id, Number(x.filled) || 0]));
  const struck = new Set();
  if (to === null) {
    const ticked = advanceDayClocks(list(c.clocks));
    c.clocks = ticked.clocks;
    for (const x of ticked.struck) struck.add(x.id);
  }
  c.clocks = list(c.clocks).map((x) => {
    if (!Number.isInteger(x?.dueDay) || x.dueDay <= was || x.dueDay > day || isFull(x)) return x;
    struck.add(x.id);
    return tickClock(x, x.size);
  });
  return [...struck].map((id) => ({ fired: strike(c, id, before.get(id)), clock: c.clocks.find((x) => x.id === id) }));
}

/* ------------------------------------------------------------------ */
/* after it was saved                                                  */
/* ------------------------------------------------------------------ */

const here = (campaign) => ({ campaignId: campaign.id, characterId: null });

const logStanding = (campaign, { factionId, value }) => {
  const f = list(campaign.factions).find((x) => x.id === factionId);
  return logAfter('faction_standing', { factionId, public: Boolean(f?.public), value, day: campaign.day }, here(campaign));
};

/** The Story of one strike, from the screen whose save it was. */
export async function tellStrike(campaign, clock, fired) {
  for (const s of fired.standing) {
    // eslint-disable-next-line no-await-in-loop
    if (s.by) await logStanding(campaign, s);
  }
  await logAfter('clock_effect', { clockId: clock.id, standing: fired.standing, day: campaign.day,
    quests: fired.todo.filter((t) => t.kind === 'quest').map(({ questId, state }) => ({ questId, state })),
    reminders: fired.todo.filter((t) => t.kind === 'reminder').length }, here(campaign));
}

const reminderId = (campaign, fired, s) => `pg-${longHash([campaign.id, fired.id, s.id].join('\n'))}`;

/**
 * Do what is left of a strike: quests and reminders. Any screen of the DM's
 * may, and may again. Resolves the campaign as saved, or null: nothing left.
 */
export async function finishStrikes(campaign) {
  const waits = list(campaign?.clocks).filter((x) => list(x?.fired?.todo).length);
  if (!waits.length) return null;
  const done = new Map();
  for (const { fired } of waits) {
    const did = [];
    for (const s of fired.todo) {
      // eslint-disable-next-line no-await-in-loop
      did.push(s.kind === 'quest' ? await setByClock(campaign, fired, s) : await remind(campaign, fired, s));
    }
    done.set(fired.id, did.filter(Boolean));
  }
  return changeCampaign(campaign, (c) => {
    c.clocks = list(c.clocks).map((x) => (done.has(x?.fired?.id) && list(x.fired.todo).length
      ? { ...x, fired: { ...x.fired, todo: [], did: done.get(x.fired.id) } } : x));
  });
}

async function remind(campaign, fired, s) {
  const id = reminderId(campaign, fired, s);
  await db.add('pages', { ...newPage({ campaignId: campaign.id, kind: 'event', name: '',
    day: fired.day + (Number(s.after) || 0), clock: fired.id }), parts: [newPart(String(s.text || ''), 'party')], id });
  return { kind: 'reminder', pageId: id };
}

async function setByClock(campaign, fired, { questId, state }) {
  const quest = await db.get('pages', questId);
  if (quest?.kind !== 'quest' || !STATES[state]) return null;         // removed since
  let was = null;
  await changePage(quest, (now) => {
    was = null;
    if (now.byClock?.id === fired.id) return now;
    was = stateOf(now);
    return { ...now, state, byClock: { id: fired.id, was } };
  });
  if (was && was !== state) await logAfter('quest_state', { questId, state, day: campaign.day }, here(campaign));
  return { kind: 'quest', questId, state };
}

/**
 * Take the last strike of a clock back: the standing by as much as it moved,
 * a quest to what it was unless somebody changed it since, the reminder away,
 * and the clock to what it said before. Resolves the campaign as saved, or
 * null when another screen has done so already.
 */
export async function undoStrike(campaign, clockId, firedId) {
  let undone = null;
  let moved = [];
  const saved = await changeCampaign(campaign, (c) => {
    undone = null;
    moved = [];
    const clock = list(c.clocks).find((x) => x.id === clockId);
    if (!clock || clock.fired?.id !== firedId || !canUndo(clock)) return;
    undone = clock.fired;
    for (const s of list(undone.standing)) {
      const f = list(c.factions).find((x) => x.id === s.factionId);
      if (!f || !s.by) continue;
      f.standing = held((Number(f.standing) || 0) - s.by);
      moved.push({ factionId: f.id, by: -s.by, value: f.standing });
    }
    clock.filled = undone.from;
    clock.fired = { ...undone, undone: true };
  });
  if (!undone) return null;
  for (const d of list(undone.did)) {
    // eslint-disable-next-line no-await-in-loop
    if (d.kind === 'reminder') await removePage(d.pageId).catch(() => {}); else await putBack(campaign, undone, d);
  }
  for (const s of moved) {
    // eslint-disable-next-line no-await-in-loop
    await logStanding(saved, s);
  }
  await logAfter('clock_effect', { clockId, standing: moved, quests: [], reminders: 0, day: saved.day, undone: true }, here(saved));
  return saved;
}

async function putBack(campaign, fired, { questId, state }) {
  const quest = await db.get('pages', questId).catch(() => null);
  if (!quest) return;
  let back = null;
  await changePage(quest, (now) => {
    back = null;
    if (now.byClock?.id !== fired.id) return now;
    const { byClock, ...rest } = now;
    if (stateOf(now) !== state) return rest;
    back = byClock.was;
    return { ...rest, state: back };
  });
  if (back && back !== state) await logAfter('quest_state', { questId, state: back, day: campaign.day }, here(campaign));
}
