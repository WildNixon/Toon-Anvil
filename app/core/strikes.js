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
 *                   One in `did` with `failed: true` could not be done. One in
 *                   `todo` with `of: { id, day }` is left from the strike before
 *                   this one, whose id and day it keeps.
 *
 * ONCE. A standing is on the same record as the clock and is changed in the
 * same save, so two DM screens cannot both do it: the second is refused, reads
 * the record and finds `fired`. Quests and reminders are records of their own.
 * They are written down in `fired.todo` in that same save, and done after it
 * by whichever screen gets there; doing one twice changes nothing. One that the
 * server refuses is said and stops none of the others. A clock
 * strikes again only when it was undone, or emptied and filled anew.
 *
 * PLAYERS are sent none of these fields (redact_campaign in tools/table.py),
 * and the line that says why a standing moved is the DM's alone.
 */

import { db } from './db.js';
import { advanceDayClocks, changeCampaign, logStanding, tickClock } from './campaign.js';
import { logAfter } from './events.js';
import { changePage, isShownPage, longHash, newPage, newPart, removePage } from './pages.js';
import { STATES, stateOf } from './quests.js';
import { daysPass } from './timeline.js';
import { clampRepute } from '../modes/shop/pricing.js';

const list = (x) => (Array.isArray(x) ? x : []);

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
  const before = clock.fired;
  const fired = { id: `${id}:${n}`, n, day: Number(c.day) || 1, from, standing: [], did: [],
    todo: list(before?.todo).map((s) => ({ of: { id: before.id, day: before.day }, ...s })) };
  for (const s of plan) {
    if (s.kind !== 'standing') { fired.todo.push(s); continue; }
    const f = list(c.factions).find((x) => x.id === s.factionId);
    if (!f) continue;
    const was = clampRepute(f.standing);
    f.standing = clampRepute(was + (Number(s.by) || 0));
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
  delete c.timeBack;          // the last press of the hour is not the last thing that happened any more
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

/** A faction removed since is known by its id alone, as somebody the players do not know. */
const logMoved = (campaign, { factionId, value }) => logStanding(campaign,
  list(campaign.factions).find((x) => x.id === factionId) || { id: factionId }, value);

/** The Story of one strike, from the screen whose save it was. */
export async function tellStrike(campaign, clock, fired) {
  for (const s of fired.standing) {
    // eslint-disable-next-line no-await-in-loop
    if (s.by) await logMoved(campaign, s);
  }
  const own = fired.todo.filter((t) => !t.of);
  await logAfter('clock_effect', { clockId: clock.id, standing: fired.standing, day: campaign.day,
    quests: own.filter((t) => t.kind === 'quest').map(({ questId, state }) => ({ questId, state })),
    reminders: own.filter((t) => t.kind === 'reminder').length }, here(campaign));
}

const reminderId = (campaign, fired, s) => `pg-${longHash([campaign.id, fired.id, s.id].join('\n'))}`;

/**
 * Do what is left of a strike: quests and reminders. Any screen of the DM's
 * may, and may again. Resolves the campaign as saved, or null: nothing left.
 * Rejects when nobody answers, with all of it still to do.
 */
export async function finishStrikes(campaign) {
  const waits = list(campaign?.clocks).filter((x) => list(x?.fired?.todo).length);
  if (!waits.length) return null;
  const done = new Map();
  for (const { fired } of waits) {
    const did = [];
    for (const s of fired.todo) {
      const by = s.of || fired;
      let d;
      try {
        // eslint-disable-next-line no-await-in-loop
        d = s.kind === 'quest' ? await setByClock(campaign, by, s) : await remind(campaign, by, s);
      } catch (err) {
        if (!err.status || err.refused) throw err;
        const { of, id, ...what } = s;
        d = { ...what, failed: true };
      }
      // What was left from the strike before is not this one's to take back.
      if (d && (!s.of || d.failed)) did.push(d);
    }
    done.set(fired.id, did);
  }
  return changeCampaign(campaign, (c) => {
    c.clocks = list(c.clocks).map((x) => (done.has(x?.fired?.id) && list(x.fired.todo).length
      ? { ...x, fired: { ...x.fired, todo: [], did: done.get(x.fired.id) } } : x));
  });
}

async function remind(campaign, fired, s) {
  const id = reminderId(campaign, fired, s);
  const day = fired.day + (Number(s.after) || 0);
  await db.add('pages', { ...newPage({ campaignId: campaign.id, kind: 'event', name: '', day, clock: fired.id }), parts: [newPart(String(s.text || ''), 'party')], id });
  return { kind: 'reminder', pageId: id, text: String(s.text || ''), day };
}

/** Is `id` this strike, or a later one of the same clock? */
const sinceStrike = (id, fired) => {
  const cut = (x) => [x.slice(0, x.lastIndexOf(':')), Number(x.slice(x.lastIndexOf(':') + 1))];
  const [[clock, n], [ours, at]] = [cut(String(id || '')), cut(fired.id)];
  return clock === ours && n >= at;
};

async function setByClock(campaign, fired, { questId, state }) {
  const quest = await db.get('pages', questId);
  if (quest?.kind !== 'quest' || !STATES[state]) return null;         // removed since
  let was = null;
  await changePage(quest, (now) => {
    was = null;
    if (sinceStrike(now.byClock?.id, fired)) return now;
    was = stateOf(now);
    return { ...now, state, byClock: { id: fired.id, was } };
  });
  if (was && was !== state) await logAfter('quest_state', { questId, state, day: campaign.day }, here(campaign));
  return { kind: 'quest', questId, state };
}

/**
 * Take the last strike of a clock back: the standing by as much as it moved,
 * a quest to what it was and the reminder away unless somebody changed them
 * since, and the clock to what it said before. Resolves { saved, stays }, or
 * null when another screen has done so already. `stays` are those of
 * `fired.did` that were left alone, with `failed` when that was not by choice.
 * With `full`, a clock that says another number by now keeps it.
 */
export async function undoStrike(campaign, clockId, firedId, full = null) {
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
      f.standing = clampRepute(clampRepute(f.standing) - s.by);
      moved.push({ factionId: f.id, by: -s.by, value: f.standing });
    }
    if (full === null || Number(clock.filled) === full) clock.filled = undone.from;
    clock.fired = { ...undone, undone: true };
  });
  if (!undone) return null;
  const stays = [];
  for (const d of list(undone.did).filter((x) => !x.failed)) {
    try {
      // eslint-disable-next-line no-await-in-loop
      if (!await (d.kind === 'reminder' ? takeAway : putBack)(campaign, undone, d)) stays.push(d);
    } catch { stays.push({ ...d, failed: true }); }
  }
  for (const s of moved) {
    // eslint-disable-next-line no-await-in-loop
    await logMoved(saved, s);
  }
  await logAfter('clock_effect', { clockId, standing: moved, quests: [], reminders: 0, day: saved.day, undone: true }, here(saved));
  return { saved, stays };
}

/** The reminder away, if it is still as it was written. Answers false when it is not. */
async function takeAway(campaign, fired, { pageId, text, day = null }) {
  const page = await db.get('pages', pageId);
  if (!page) return true;
  const [part, ...more] = list(page.parts);
  // One from before its text was kept: the clock's own list may still have it.
  const wrote = typeof text === 'string' ? [text]
    : list(campaign.clocks).filter((x) => fired.id.startsWith(`${x?.id}:`)).flatMap(strikesOf).map((s) => String(s.text || ''));
  if (more.length || (day !== null && page.day !== day) || !wrote.includes(part?.text)
    || part.who !== 'party' || isShownPage(page) || page.name || page.picture) return false;
  await removePage(pageId);
  return true;
}

async function putBack(campaign, fired, { questId, state }) {
  const quest = await db.get('pages', questId);
  if (!quest) return true;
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
  return back !== null;
}
