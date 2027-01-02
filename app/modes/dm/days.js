/**
 * What every screen of the DM's shares about days: the events of the timeline,
 * and what a day that has come brings with it. The Stage reads this file and
 * nothing of the calendar's or the links', which it does without.
 *
 * The panels paint themselves again, as those of quests.js do.
 */

import { el, inWords, toast, inTurn, plainLinks, repaint, selfPainting } from '../../core/store.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { changeCampaign } from '../../core/campaign.js';
import { changePage, keepPages, pagesOf } from '../../core/pages.js';
import { calendarOf, dayWords } from '../../core/calendar.js';
import { dueOf, hear, isOut, lineOf } from '../../core/timeline.js';
import { isSecret, unheardIn } from '../../core/world-history.js';
import { named } from './shared.js';

const kept = keepPages({ kind: 'event' });
let ready = false;
let hearing = false;
let reading = null;

/** Read them once, and hear of every change from then on, as readQuests() does. */
export async function readEvents(again = false, from = null) {
  if (!hearing) {
    hearing = true;
    session.onOwnChange(() => { ready = false; });
    live.subscribe(['pages'], async (news) => {
      if (!ready || !session.isDm()) return;
      const was = JSON.stringify(kept.all());
      reading = kept.read(news).catch(() => {});
      await reading;
      if (JSON.stringify(kept.all()) !== was) repaintDays();
    });
  }
  if (ready && !again) { await reading; return; }
  try { await kept.read(null, from); ready = true; } catch { /* the last list stands */ }
}

export const keepEvent = (page) => kept.put(page);
export const eventsOf = (campaign) => pagesOf(kept.all(), campaign);

/** A panel that repaintDays() finds. */
export const dayPanel = (paint, attrs) => selfPainting('data-days', paint, attrs);
export const repaintDays = () => repaint('data-days');

const turn = inTurn();
/** For a button: one after the other, the same `key` once, and it says so when it was not saved. */
export async function once(key, work, said = '') {
  const doing = turn(work, key);
  if (!doing) return false;
  let did = true;
  try { await doing; if (said) toast(said, 'ok'); } catch (err) {
    did = false;
    toast(err.message || String(err), 'bad');
    await kept.read().catch(() => {});
  }
  if (!turn.waiting()) repaintDays();
  return did;
}

/** Before the players are shown a line of the world engine's: one it gave the DM alone, or one with a faction or a region in it that they have not heard of. */
export function sureToShow(page, campaign, asks = 'Show this to the players?') {
  const all = unheardIn(page, campaign);
  const unheard = all.filter((x) => x.what !== 'gone');
  const why = [isSecret(page) ? 'The history gave you this line as only for you: nobody in the world is meant to know it yet.' : '',
    unheard.length ? `It is about what the players have not heard of: ${inWords(unheard.map((x) => `the ${x.what} ${x.name}`))}.` : '',
    all.length > unheard.length ? 'It names a region or a faction that is no longer in your campaign. Have the players heard of it?' : ''].filter(Boolean);
  return !why.length || window.confirm(`${asks}\n\n${why.join('\n\n')}`);
}

export const showButton = (page, campaign) => el('button', {
  class: 'act ghost small', type: 'button', 'aria-pressed': String(isOut(page)), 'data-keep': `event:show:${page.id}`,
  'aria-label': `${isOut(page) ? 'Shown to players' : 'Show to players'}: ${plainLinks(lineOf(page)).slice(0, 60)}`,
  onClick: () => (isOut(page) || sureToShow(page, campaign)) && once(page.id, async () => { kept.put(await changePage(page, (n) => ({ ...n, shown: !isOut(page) }))); },
    isOut(page) ? 'Hidden from players' : 'Players can see it'),
}, isOut(page) ? 'Shown to players' : 'Show to players');

export const todayOf = (campaign) => Number(campaign.day) || 1;

/** What the tile and the week on the Deck call a day. */
export const deckDay = (campaign, day, short = false) => dayWords(calendarOf(campaign), day, { short });

/* ------------------------------------------------------------------ */
/* what has come                                                       */
/* ------------------------------------------------------------------ */

export const somethingDue = (campaign) => dueOf(campaign, eventsOf(campaign)).length > 0;

/**
 * What was planned for a day that has come, until the DM has read it. The
 * same on every screen of theirs, and once: `desk()` is { campaign, keep }.
 */
export function dueStrip(desk) {
  return dayPanel(() => {
    const { campaign, keep } = desk();
    const due = campaign ? dueOf(campaign, eventsOf(campaign)) : [];
    if (!due.length) return [];
    const cal = calendarOf(campaign);
    return [el('div', { class: 'strip due-strip', role: 'status' },
      el('div', { class: 'grow' }, due.map((p) => el('p', {},
        el('strong', {}, p.day === todayOf(campaign) ? 'Today: ' : `${dayWords(cal, p.day)}: `), named(lineOf(p)), ' ', isOut(p) ? null : showButton(p, campaign)))),
      el('button', { class: 'act small', type: 'button', 'data-keep': 'due:read',
        onClick: () => once('due', async () => keep(await changeCampaign(campaign, hear))) }, 'I have read it'))];
  });
}
