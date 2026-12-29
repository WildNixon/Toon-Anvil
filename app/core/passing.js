/**
 * TIME THAT PASSES, on the DM's screens, and what is coming due.
 *
 * ONE WAY FOR A DAY. When the hour goes past midnight, turnDay() of strikes.js
 * turns the day inside the same save, as "Advance the day" does, and the caller
 * does the rest of it with dayTurned() of modes/dm/strikes.js. Both work from
 * the campaign as it is saved now: with two windows open, the second press
 * begins at the hour the first one left, and midnight is passed once.
 *
 * BACK. The last press can be taken back, once:
 *
 *   campaign.timeBack = { id, minutes, from: { day, time }, to: { day, time },
 *                         heard?, landed?, clocks: [{ id, was, now, fired }] }
 *
 * `fired` is the strike of core/strikes.js that the press set off, which has an
 * undo of its own. Somebody who changed a clock since keeps what they did. `heard`
 * is there when the press began the count of what the DM has read. What they read
 * since stays read, but for the days that come again. A day turned on the calendar
 * in between ends the offer.
 *
 * PLAYERS are never sent timeBack (redact_campaign in tools/table.py), nor any
 * list of what is due: it names clocks and days they were not told of.
 */

import { changeCampaign } from './campaign.js';
import { calendarOf, festivalsOn } from './calendar.js';
import { sound } from './given.js';
import { roundsLeft, running } from './giving.js';
import { plainLinks } from './store.js';
import { finishStrikes, isFull, turnDay, undoStrike } from './strikes.js';
import { lineOf } from './timeline.js';
import { DAY, MORNING, hourOf, worldDay } from './worldtime.js';

export const LONG_REST = 8 * 60;
/** The four presses: [minutes, on the button, in a sentence]. */
export const STEPS = [[10, '+10 minutes', 'ten minutes'], [60, '+1 hour', 'an hour'], [LONG_REST, 'A long rest', 'a long rest'], [DAY, '+1 day', 'a day']];

const list = (x) => (Array.isArray(x) ? x : []);
const dayOf = (c) => Number(c.day) || 1;

/* ------------------------------------------------------------------ */
/* inside a change of the campaign                                     */
/* ------------------------------------------------------------------ */

/** So many minutes on, a day at most. Answers { days, struck }: how many midnights went by, and what turnDay() said of them. */
export function pass(c, minutes) {
  const from = { day: dayOf(c), time: hourOf(c) };
  const counted = Boolean(c.heard);
  const before = new Map(list(c.clocks).map((x) => [x.id, { filled: Number(x.filled) || 0, fired: x.fired?.id }]));
  let at = (from.time ?? MORNING) + minutes;
  let days = 0;
  const struck = [];
  while (at >= DAY) { at -= DAY; days += 1; struck.push(...turnDay(c)); }
  c.time = at;
  c.timeBack = { id: `back-${Math.random().toString(36).slice(2, 10)}`, minutes, from, to: { day: dayOf(c), time: at }, ...(!counted && c.heard ? { heard: c.heard.at } : {}),
    clocks: list(c.clocks).filter((x) => before.has(x.id) && before.get(x.id).filled !== (Number(x.filled) || 0))
      .map((x) => ({ id: x.id, was: before.get(x.id).filled, now: Number(x.filled) || 0,
        fired: x.fired && x.fired.id !== before.get(x.id).fired ? x.fired.id : null })) };
  return { days, struck };
}

/** The press that can be taken back now, or null. */
export function lastPress(c) {
  const back = c?.timeBack;
  return back?.id && back.from && back.to?.day === dayOf(c) && back.to.time === hourOf(c) ? back : null;
}

/** The press `id` taken back: the hour, the day, and the clocks that only moved on. Answers what it was, or null when it is another by now. */
export function unpass(c, id) {
  const back = lastPress(c);
  if (!back || back.id !== id) return null;
  c.day = back.from.day;
  if (back.from.time === null) delete c.time; else c.time = back.from.time;
  if (back.heard && c.heard?.at === back.heard) delete c.heard;
  else if (c.heard?.day > c.day) c.heard = { ...c.heard, day: c.day };
  const moved = new Map(list(back.clocks).filter((x) => !x.fired).map((x) => [x.id, x]));
  c.clocks = list(c.clocks).map((x) => (moved.get(x.id)?.now === Number(x.filled) ? { ...x, filled: moved.get(x.id).was } : x));
  delete c.timeBack;
  return back;
}

/* ------------------------------------------------------------------ */
/* saved                                                               */
/* ------------------------------------------------------------------ */

/** Resolves { saved, days, struck }. The rest of a day that was turned is the caller's: dayTurned(). */
export async function passTime(campaign, minutes) {
  let did = null;
  const saved = await changeCampaign(campaign, (c) => { did = pass(c, minutes); });
  return { saved, ...did };
}

/** What a hero finished at that midnight is in their pack, and Back leaves it there. */
export const markLanded = (campaign) => changeCampaign(campaign, (c) => { if (lastPress(c)) c.timeBack = { ...c.timeBack, landed: true }; });

/** Take the press `id` back, with what its clocks did. Resolves { saved, back, stays }, or null when another window has done so already. */
export async function goBack(campaign, id) {
  let back = null;
  let saved = await changeCampaign(campaign, (c) => { back = unpass(c, id); });
  if (!back) return null;
  const stays = [];
  for (const { id: clock, fired, now } of list(back.clocks).filter((x) => x.fired)) {
    // A window that was shut in the middle of a strike may have left some of it to do.
    // eslint-disable-next-line no-await-in-loop
    saved = await finishStrikes(saved) || saved;
    // eslint-disable-next-line no-await-in-loop
    const did = await undoStrike(saved, clock, fired, now);
    if (did) { saved = did.saved; stays.push(...did.stays); }
  }
  // A clock that is not back where it was is one somebody changed since.
  for (const { id: clock, was } of list(back.clocks)) {
    const now = list(saved.clocks).find((x) => x.id === clock);
    if (now && Number(now.filled) !== was) stays.push({ kind: 'clock', label: now.label });
  }
  return { saved, back, stays };
}

/* ------------------------------------------------------------------ */
/* what is coming due                                                  */
/* ------------------------------------------------------------------ */

const AHEAD = 60;            // days in which a festival is looked for
const some = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const spanWords = (m) => (m >= 2 * DAY ? some(Math.round(m / DAY), 'day') : m >= 120 ? some(Math.round(m / 60), 'hour') : some(Math.max(1, Math.round(m)), 'minute'));
const inDays = (n) => (n === 1 ? 'tomorrow' : `in ${n} days`);
const cut = (text, n = 44) => (text.length > n ? `${text.slice(0, n - 1).trimEnd()}\u2026` : text);

/** Clocks one step from full. */
const nearlyFull = (campaign) => list(campaign.clocks).filter((c) => !isFull(c) && Number(c.size) - Number(c.filled) <= 1)
  .map((c) => `${cut(String(c.label || 'A clock'))}: ${Number(c.filled) || 0} of ${c.size}${c.advanceOnDay ? ', full at midnight' : ''}`);

/** The next thing that has a day: one of the DM's lines, a clock that strikes, a festival. */
function nextDated(campaign, events) {
  const today = dayOf(campaign);
  const cal = calendarOf(campaign);
  const all = [...events.filter((p) => Number.isInteger(p.day) && p.day > today && !p._error && lineOf(p)).map((p) => [p.day, plainLinks(lineOf(p))]),
    ...list(campaign.clocks).filter((c) => Number.isInteger(c.dueDay) && c.dueDay > today && !isFull(c)).map((c) => [c.dueDay, `${c.label} strikes`])];
  for (let d = today + 1; cal?.festivals.length && d <= today + AHEAD; d += 1) {
    const [feast] = festivalsOn(cal, d);
    if (feast) { all.push([d, feast.name]); break; }
  }
  const [first] = all.sort((a, b) => a[0] - b[0]);
  return first ? [`${cut(first[1])} ${inDays(first[0] - today)}`] : [];
}

/**
 * What lies on the heroes for so many minutes, the soonest over first:
 * [[words, minutes]]. In a fight what it counts in rounds is said in rounds.
 */
function timed(campaign, heroes, fight) {
  const now = worldDay(campaign);
  const found = new Map();
  const add = (name, who, minutes, words) => {
    const key = `${name}\n${words}`;
    if (!found.has(key)) found.set(key, { name, who: new Set(), minutes, words });
    if (who) found.get(key).who.add(who);
  };
  const look = (e, who) => {
    if (!e?.name || e.over) return;
    if (running(fight) && e.ends?.fight === fight.fightId) {
      const n = roundsLeft(fight, e.ends);
      if (n > 100) add(e.name, who, n / 10, spanWords(n / 10)); else add(e.name, who, n / 10, n ? some(n, 'round') : 'this turn');
    } else if (e.left || e.time?.rounds) {
      const n = e.left || e.time.rounds;
      add(e.name, who, n / 10, n === 10 ? '1 minute' : some(n, 'round'));
    } else if (e.time?.minutes && e.day !== undefined) {
      const left = e.time.minutes - Math.max(0, (now - e.day) * DAY);
      if (left > 0) add(e.name, who, left, spanWords(left));
    }
  };
  for (const h of heroes.filter((x) => !x.campaignId || x.campaignId === campaign.id)) {
    const on = sound(h.effects);
    for (const e of on) look(e, h.name);
    // A spell they hold for themselves lies on nobody.
    const [own] = sound([h.concentrationClock && { id: 'own', ...h.concentrationClock }]);
    if (own && h.concentration === own.name && !heroes.some((x) => sound(x.effects).some((e) => !e.over && e.hold?.id === h.concentrationId))) look(own, h.name);
  }
  if (running(fight)) {
    const row = (id) => fight.combatants.find((c) => c.id === id);
    for (const [id, effects] of Object.entries(fight.effects || {})) for (const e of row(id) ? sound(effects) : []) look(e, row(id).name);
    const up = fight.combatants[fight.turn]?.id;
    for (const t of list(fight.timers)) {
      if (t.at === 'never' || !row(t.on)) continue;
      const n = t.turns - (t.at === 'end' && up === t.whose ? 1 : 0);
      add(t.name, row(t.on).name, Math.max(0, n) / 10, n > 0 ? some(n, 'round') : 'this turn');
    }
  }
  return [...found.values()].sort((a, b) => a.minutes - b.minutes)
    .map(({ name, who, words }) => `${cut(name)}${who.size ? ` on ${who.size > 3 ? `${who.size} of them` : [...who].join(', ')}` : ''}: ${words}${words === 'this turn' ? '' : ' left'}`);
}

/** The lines on the right of the clock, the first the first to read. `fight` is null out of one. */
export const comingDue = (campaign, { events = [], heroes = [], fight = null } = {}) => (fight
  ? [...timed(campaign, heroes, fight), ...nearlyFull(campaign)]
  : [...nearlyFull(campaign), ...nextDated(campaign, events), ...timed(campaign, heroes, null)]);
