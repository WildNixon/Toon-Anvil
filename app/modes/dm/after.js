/**
 * After a session, for the helper: which evening was played last, its record,
 * and doing what the DM keeps of what changed in it.
 *
 * The record is what the recap is made of, and its own words where the DM wrote
 * one (core/recap.js). Everything that is done here is done the way the DM's own
 * press does it: a clock by core/strikes.js, a quest by core/quests.js, and
 * somebody's mind in the talk with them or on their page. One step each.
 */

import { getState, sign, toast } from '../../core/store.js';
import { changeRecord, db } from '../../core/db.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { changeCampaign } from '../../core/campaign.js';
import { wholeLog } from '../../core/events.js';
import { partsOf, recapsIn } from '../../core/pages.js';
import { changeStep, setQuestState, stateOf, stepsOf } from '../../core/quests.js';
import { draftNight, nightsFor } from '../../core/recap.js';
import { fillClock, isFull } from '../../core/strikes.js';
import { changeSheet, linesOf, newLine } from '../../core/prep.js';
import { noteOnce } from './book-data.js';
import { openThings } from '../../core/campaign-works.js';
import { dmThreads, questsOf } from './quests.js';
import { moveInterest, talkOn } from './social.js';
import { clockSet } from './strikes.js';
import { onSheet } from './tonight.js';

const FRESH_MS = 36 * 3600000;       // the evening after, and the next day
const MOST_RECORD = 12000;           // letters
export const CUT_RECORD = '(The start of this evening is left out, because the record is too long.)';

/* ---- the evening ---- */

let last = { of: null, night: null };        // { n, events, sessionId, ended } of this campaign
let reading = null;                          // { of, wait } while it is read
const on = () => session.isOpen() && session.started();

/**
 * The last evening of this campaign that was played: { n, events, sessionId, fresh, done(work) }. Null while one is
 * played, when there was none, and until it is read. `done`: that work was asked for it.
 *
 * It is read again with every drawing, which costs only the lines that are new: an evening goes on after it was read,
 * and another one can be played while this window stands elsewhere. `then` is called when it is not what was drawn.
 */
export function lastNight(campaign, then) {
  if (!campaign || on()) { last = { of: null, night: null }; return null; }
  const night = last.of === campaign.id ? last.night : null;
  read(campaign).then(() => { if (last.of === campaign.id && !same(night, last.night)) then(); }, () => { /* it is asked again with the next drawing */ });
  return night && { ...night, fresh: Date.now() - Date.parse(night.ended) < FRESH_MS, done: (work) => doneOf(campaign, work) >= night.n };
}
const same = (a, b) => a?.n === b?.n && a?.sessionId === b?.sessionId && a?.events.length === b?.events.length;
/** One read at a time for the drawings. */
function read(campaign) {
  if (reading?.of !== campaign.id) {
    const mine = { of: campaign.id };
    reading = mine;
    mine.wait = nightNow(campaign).finally(() => { if (reading === mine) reading = null; });
  }
  return reading.wait;
}
/** The same as it is at this moment, for a press. Null while one is played or when there was none. Throws when it cannot be read. */
export async function nightNow(campaign) {
  if (!campaign || on()) return null;
  const night = nightsFor(await wholeLog(), campaign).at(-1) || null;
  if (on()) return null;
  last = { of: campaign.id, night: night && { ...night, ended: night.events.at(-1)?.ts || '' } };
  return last.night;
}

/* Which evening each work was asked about, on this device: it is not offered first again. */
const KEY = 'toonanvil.after';
const kept = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
const doneOf = (campaign, work) => Number(kept()[campaign.id]?.[work]) || 0;
export function askedAbout(campaign, work, n) {
  const all = kept();
  try { localStorage.setItem(KEY, JSON.stringify({ ...all, [campaign.id]: { ...all[campaign.id], [work]: Math.max(n, doneOf(campaign, work)) } })); } catch { /* it is offered once more */ }
}

const heroNames = () => new Map((getState().characters || []).map((c) => [c.id, c.name || 'A hero']));

const recapOf = (S, night) => recapsIn(S.pages).find((p) => p.night === night.n || (night.sessionId && p.sessionId === night.sessionId));
/** The recap of an evening, if the DM wrote one, and all that the Story has. '' for none. `log`: see draftNight(). */
async function wholeRecord(S, night, log = null) {
  const recap = recapOf(S, night);
  const written = recap ? partsOf(recap).map((p) => p.text).join('\n\n').trim() : '';
  const drawn = (await draftNight(night, S.campaign, heroNames(), Infinity, log).catch(() => null))?.text.trim() || '';
  return [...new Set([written, drawn])].filter(Boolean).join('\n\n');
}
/** The record of that evening, in words. Of one that is too long the start is left out, and it says so. */
export async function recordOf(S, night) {
  const all = await wholeRecord(S, night);
  return all.length <= MOST_RECORD ? all : `${CUT_RECORD}\n${all.slice(-MOST_RECORD).replace(/^\S*\s+/, '')}`;
}

/** Where such an evening can be looked up: its recap, else the first line of it in the Story. */
function placeOf(S, night) {
  const page = recapOf(S, night)?.id;
  const { id, ts, characterId } = night.events[0] || {};
  return page ? { page } : { id, ts, characterId };
}
/** All evenings that were played and have a record: [{ n, text, at }], the first one first. */
export async function eveningsOf(S) {
  const nights = nightsFor(await wholeLog(), S.campaign);
  const log = await db.partyLog?.(S.campaign.id).catch(() => null);
  const all = await Promise.all(nights.map(async (night) => ({ n: night.n, text: await wholeRecord(S, night, log || []), at: placeOf(S, night) })));
  return all.filter((e) => e.text);
}
/** What the app itself has as open in the whole campaign: openThings() in core/campaign-works.js. No model is asked. */
export async function openNow(S) {
  const nights = nightsFor(await wholeLog(), S.campaign);
  const whenWas = (ts) => { const night = nights.findLast((x) => String(x.events[0]?.ts || '') <= String(ts || '')); return ts && night ? { n: night.n, ...placeOf(S, night) } : null; };
  return { nights: nights.length, items: openThings({ campaign: S.campaign, quests: questsOf(S.campaign), threads: dmThreads(nights.flatMap((x) => x.events), S.campaign), pages: S.pages, whenWas }) };
}

/** What the heroes left open that evening, and whom of the people they met. */
export function leftOpen(S, night) {
  const names = new Set(night.events.filter((e) => e.type === 'npc_met').map((e) => String(e.payload?.name || '').trim().toLowerCase()));
  return { threads: dmThreads(night.events, S.campaign).filter((t) => t.kind === 'promise' || t.kind === 'secret')
    .map((t) => ({ summary: t.summary || String(t.payload?.what || '') })).filter((t) => t.summary),
    met: S.people.filter((p) => p.name && names.has(p.name.trim().toLowerCase())) };
}

/* ---- what the DM keeps ---- */

const GONE = 'That is not there any more. Throw this away.';
const clockOf = (S, id) => (S.campaign?.clocks || []).find((c) => c.id === id);
const questOf = (S, id) => S.pages.find((p) => p.id === id && p.kind === 'quest');
const personOf = (S, id) => S.people.find((p) => p.id === id);

/** What Keep does with it, in the app's own numbers as they are now, or null when it cannot be done. */
export function says(x, S) {
  if (x.kind === 'clock') {
    const c = clockOf(S, x.id);
    return c && !isFull(c) ? `${c.label}: one step on, from ${Number(c.filled) || 0} to ${(Number(c.filled) || 0) + 1} of ${c.size}` : null;
  }
  if (x.kind === 'quest' || x.kind === 'step') {
    const q = questOf(S, x.id);
    if (!q || !['rumour', 'open'].includes(stateOf(q))) return null;
    const step = x.kind === 'step' && stepsOf(q).find((s) => s.id === x.stepId && !s.done);
    return x.kind === 'quest' ? `${q.name}: ${x.how === 'done' ? 'done' : 'failed'}` : step ? `${q.name}: a step is done, "${x.name}"` : null;
  }
  const p = personOf(S, x.id);
  if (!p) return null;
  if (x.how === 'knows') return `${p.name} knows something now. It goes in their notes`;
  const by = x.how === 'warmer' ? 1 : -1;
  const talk = talkOn(p.id);
  const mood = `${p.name} thinks ${by > 0 ? 'better' : 'worse'} of the party`;
  if (talk) return `${mood}: Interest one step ${by > 0 ? 'up' : 'down'} in the talk with them`;
  const [was, now] = regard(p, by);
  return was === now ? null : `${mood}: from ${was && sign(was)} to ${now && sign(now)}`;
}
/** As the end of a talk moves it (settlePerson in core/social.js): one step, and never past 5. */
const regard = (p, by) => { const d = Number(p.disposition) || 0; return [d, by > 0 ? Math.max(d, Math.min(5, d + 1)) : Math.min(d, Math.max(-5, d - 1))]; };

/** Do it. Resolves what to say, and throws when it cannot be done any more. */
export async function keepChange(x, S) {
  if (!says(x, S)) throw new Error(GONE);
  if (x.kind === 'clock') {
    let did = null;
    const saved = await changeCampaign(S.campaign, (c) => { const now = (c.clocks || []).find((k) => k.id === x.id); did = now && !isFull(now) ? fillClock(c, x.id, (Number(now.filled) || 0) + 1) : null; });
    S.adopt(saved);
    if (!did) throw new Error(GONE);
    // The clock is saved. What follows says itself when it went wrong, or a second press would move it twice.
    await clockSet(saved, did, S.adopt).catch((err) => toast(err.message || String(err), 'bad'));
    return `${did.clock.label} is at ${did.clock.filled} of ${did.clock.size}`;
  }
  if (x.kind === 'quest' || x.kind === 'step') {
    const quest = questOf(S, x.id);
    S.put(x.kind === 'quest' ? await setQuestState(quest, x.how, S.campaign) : await changeStep(quest, x.stepId, { done: true }));
    live.wake('pages');      // our own saves come over no wire: the quests are on other panels too
    return x.kind === 'quest' ? `${quest.name} is ${x.how}` : `A step of ${quest.name} is done`;
  }
  const person = personOf(S, x.id);
  if (x.how === 'knows') await noteOnce(person, `Knows now: ${x.text}`);
  else {
    const by = x.how === 'warmer' ? 1 : -1;
    if (talkOn(person.id)) await moveInterest(person.id, by);
    else await changeRecord('npcs', person, (n) => ({ ...n, disposition: regard(n, by)[1] }));
  }
  live.wake('npcs');
  return x.how === 'knows' ? `It is in the notes of ${person.name}, for you alone` : `${person.name} thinks ${x.how === 'warmer' ? 'better' : 'worse'} of the party`;
}

/** Put these lines on the prep sheet of the next session, those that are not there. How many it put, or null when it was not saved. */
export async function toSheet(campaign, items) {
  const lines = items.map((x) => newLine(x.step, x.text));
  let put = 0;
  const saved = await onSheet(campaign, 'helper:next', (sheet) => changeSheet(sheet, (now) => {
    const had = new Set(linesOf(now).map((l) => l.text));
    const fresh = lines.filter((l) => !had.has(l.text));
    put = fresh.length;
    return { ...now, lines: [...(now.lines || []), ...fresh] };
  }));
  return saved ? put : null;
}
