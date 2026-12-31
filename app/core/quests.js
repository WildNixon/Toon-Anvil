/**
 * QUESTS - the pages of kind 'quest', and what is done to one.
 *
 * The record is described at the top of pages.js, and what of it a player is
 * sent is decided in redact_page in tools/table.py. The DM's screens keep
 * theirs in modes/dm/quests.js; what is here is for both sides of the table.
 */

import { db } from './db.js';
import { getState } from './store.js';
import * as session from './session.js';
import { PAGE_KINDS, changePage, newPage, pagesOf, partsOf, shownTo } from './pages.js';
import { logAfter, questIsOver, questOfThread } from './events.js';

export { questIsOver };

export const STATES = { rumour: 'Rumour', open: 'Open', done: 'Done', failed: 'Failed' };

/** One saved without a state, before there were any, is open to the DM. */
export const stateOf = (q) => (STATES[q?.state] ? q.state : 'open');

/** The steps, whatever a damaged file holds. */
export const stepsOf = (q) => (Array.isArray(q?.steps) ? q.steps : [])
  .filter((s) => s && typeof s === 'object' && typeof s.text === 'string');

const id = () => newPage({}).id.replace('pg-', 'st-');
/** What came with an offer or a book is changed when any of this is. */
const id_ = (x) => x || null;
export const questWords = (q) => JSON.stringify([q.kind, q.name, partsOf(q).map((p) => p.text), stateOf(q), stepsOf(q), q.reward || '', id_(q.giverId), id_(q.regionId),
  id_(q.placeId), id_(q.helpsId), id_(q.crossesId)]);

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
 * The page as a player with `hero` in hand would have it, or null. Without a
 * hero it is what the whole party has. For a device with no table, where no
 * server has decided: redact_page and _add_quest in tools/table.py are the rule.
 */
export function asReader(p, hero = null) {
  const reads = (who) => who === 'party' || (Array.isArray(who) && Boolean(hero) && who.includes(hero));
  if (!reads(shownTo(p) === true ? 'party' : shownTo(p)) || !PAGE_KINDS.includes(p.kind)) return null;
  const { picture, pictureWho, given, source, names, tonight,
    regionId, giverId, placeId, reward, state, told, steps, threads, helpsId, crossesId, byClock, clock, ...rest } = p;
  const page = { ...rest, shown: true, parts: partsOf(p).filter((x) => reads(x.who)) };
  if (picture && reads(pictureWho)) page.picture = picture;
  if (given && reads(given.who)) page.given = given;
  if (p.kind === 'handout' && !page.parts.some((x) => x.text.trim()) && !page.picture) return null;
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

/**
 * The pages this screen of a player's may show, out of `rows`. A player at a
 * table was sent no others. One device with no table is handed round, so it
 * shows what the hero in hand may read; the DM's own browser at an open table
 * shows what the whole party may.
 */
export function asSeen(rows) {
  const ok = rows.filter((p) => !p._error);
  if (session.me()?.role === 'player') return ok.filter((p) => p.shown === true);
  const hero = session.isOpen() ? null : getState().characterId;
  return ok.map((p) => asReader(p, hero)).filter(Boolean);
}

/** The quests the players may see, for a screen of theirs. */
export async function shownQuests(campaign) {
  const rows = db.pagesOfKind ? await db.pagesOfKind('quest') : await db.list('pages');
  return pagesOf(asSeen(rows.filter((p) => p.kind === 'quest')), campaign);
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
