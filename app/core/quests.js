/**
 * QUESTS - the pages of kind 'quest', and what is done to one.
 *
 * The record is described at the top of pages.js, and what of it a player is
 * sent is decided in redact_page in tools/table.py. The DM's screens keep
 * theirs in modes/dm/quests.js; what is here is for both sides of the table.
 */

import { db } from './db.js';
import * as session from './session.js';
import { changePage, newPage, pagesOf, partsOf } from './pages.js';
import { logAfter, questIsOver, questOfThread } from './events.js';

export { questIsOver };

export const STATES = { rumour: 'Rumour', open: 'Open', done: 'Done', failed: 'Failed' };

/** One saved without a state, before there were any, is open to the DM. */
export const stateOf = (q) => (STATES[q?.state] ? q.state : 'open');

/** The steps, whatever a damaged file holds. */
export const stepsOf = (q) => (Array.isArray(q?.steps) ? q.steps : [])
  .filter((s) => s && typeof s === 'object' && typeof s.text === 'string');

const id = () => newPage({}).id.replace('pg-', 'st-');
export const newStep = (text = '') => ({ id: id(), text, done: false, shown: false });

/**
 * What a new one starts with. Once it is shown the players are told its name
 * and whether it is open; the rest waits until the DM says so.
 */
export const questStart = () => ({ state: 'open', told: ['state'], steps: [], threads: [] });

/** Change its state, and write it in the Story. Resolves the page as saved. */
export async function setQuestState(quest, state, campaign) {
  let was = null;
  const saved = await changePage(quest, (now) => {
    was = now.state;
    return { ...now, state };
  });
  if (was !== state) {
    await logAfter('quest_state', { questId: quest.id, state, ...(campaign ? { day: campaign.day } : {}) },
      { campaignId: quest.campaignId || campaign?.id, characterId: null });
  }
  return saved;
}

export const changeStep = (quest, stepId, patch) => changePage(quest, (now) => {
  if (!stepsOf(now).some((s) => s.id === stepId)) throw Object.assign(new Error('That was removed on another screen.'), { gone: true });
  return { ...now, steps: now.steps.map((s) => (s?.id === stepId ? { ...s, ...patch } : s)) };
});

/* ------------------------------------------------------------------ */
/* the players' side                                                   */
/* ------------------------------------------------------------------ */

/**
 * With no table there is no server rule to lean on: this is the DM's own
 * browser on the players' side, and it gets what the whole party would. The
 * same choices as _add_quest in tools/table.py.
 */
export function asParty(p) {
  const { regionId, giverId, placeId, reward, state, told, steps, threads, byClock, clock, ...rest } = p;
  const page = { ...rest, parts: partsOf(p).filter((x) => x.who === 'party') };
  if (p.kind !== 'quest') return { ...page, ...(regionId ? { regionId } : {}) };
  const seen = stepsOf(p).filter((s) => s.shown === true && s.text.trim());
  const may = (what) => Array.isArray(told) && told.includes(what);
  return { ...page,
    ...(may('reward') && reward ? { reward } : {}),
    ...(may('giver') && giverId ? { giverId } : {}),
    ...(may('where') ? { ...(regionId ? { regionId } : {}), ...(placeId ? { placeId } : {}) } : {}),
    ...(may('state') && STATES[state] ? { state, threads: (Array.isArray(threads) ? threads : [])
      .filter((t) => t && (!t.stepId || questIsOver(p) || seen.some((s) => s.id === t.stepId))) } : {}),
    steps: seen };
}

/** The quests the players may see, for a screen of theirs. */
export async function shownQuests(campaign) {
  const rows = db.pagesOfKind ? await db.pagesOfKind('quest') : await db.list('pages');
  const seen = rows.filter((p) => p.kind === 'quest' && p.shown === true && !p._error);
  return pagesOf(session.me()?.role === 'player' ? seen : seen.map(asParty), campaign);
}

/** Threads in `events` that the DM's side has ended: Map(key -> { quest, step }). */
export function endedByDm(events, quests) {
  const which = questOfThread(quests);
  const out = new Map();
  for (const ev of events) {
    const key = ev.payload?.threadKey;
    const it = key && which(key);
    if (it?.over) out.set(key, it);
  }
  return out;
}
