/**
 * What every screen of the DM's shares about days: the events of the timeline,
 * and what a day that has come brings with it. The Stage reads this file and
 * nothing of the calendar's or the links', which it does without.
 *
 * The panels paint themselves again, as those of quests.js do.
 */

import { el, toast, inTurn, keeping, plainLinks, LINK } from '../../core/store.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { changeCampaign } from '../../core/campaign.js';
import { changePage, keepPages, pagesOf } from '../../core/pages.js';
import { calendarOf, dayWords } from '../../core/calendar.js';
import { dueOf, hear, isOut, lineOf } from '../../core/timeline.js';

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

/** A panel that can paint itself again, wherever it hangs. */
export function selfPainting(paint, attrs) {
  const host = el('div', { ...attrs, 'data-days': '' });
  host.paint = () => keeping(host, () => host.replaceChildren(...paint().filter(Boolean)));
  host.append(...paint().filter(Boolean));
  return host;
}
export const repaintDays = () => document.querySelectorAll('[data-days]').forEach((host) => host.paint?.());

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

export const showButton = (page) => el('button', {
  class: 'act ghost small', type: 'button', 'aria-pressed': String(isOut(page)), 'data-keep': `event:show:${page.id}`,
  'aria-label': `${isOut(page) ? 'Shown to players' : 'Show to players'}: ${plainLinks(lineOf(page)).slice(0, 60)}`,
  onClick: () => once(page.id, async () => { kept.put(await changePage(page, (n) => ({ ...n, shown: !isOut(page) }))); },
    isOut(page) ? 'Hidden from players' : 'Players can see it'),
}, isOut(page) ? 'Shown to players' : 'Show to players');

export const todayOf = (campaign) => Number(campaign.day) || 1;

/** What the tile and the week on the Deck call a day. */
export const deckDay = (campaign, day, short = false) => dayWords(calendarOf(campaign), day, { short });

/* ------------------------------------------------------------------ */
/* what has come                                                       */
/* ------------------------------------------------------------------ */

/** A line with the names in it. What finds them is read only when there are any. */
function named(text) {
  const node = el('span', {}, text.replace(LINK, '$1'));
  if (text.match(LINK)) import('../../ui/links.js').then((m) => m.linkedIn(node, text), () => {});
  return node;
}

export const somethingDue = (campaign) => dueOf(campaign, eventsOf(campaign)).length > 0;

/**
 * What was planned for a day that has come, until the DM has read it. The
 * same on every screen of theirs, and once: `desk()` is { campaign, keep }.
 */
export function dueStrip(desk) {
  return selfPainting(() => {
    const { campaign, keep } = desk();
    const due = campaign ? dueOf(campaign, eventsOf(campaign)) : [];
    if (!due.length) return [];
    const cal = calendarOf(campaign);
    return [el('div', { class: 'strip due-strip', role: 'status' },
      el('div', { class: 'grow' }, due.map((p) => el('p', {},
        el('strong', {}, p.day === todayOf(campaign) ? 'Today: ' : `${dayWords(cal, p.day)}: `), named(lineOf(p)), ' ', isOut(p) ? null : showButton(p)))),
      el('button', { class: 'act small', type: 'button', 'data-keep': 'due:read',
        onClick: () => once('due', async () => keep(await changeCampaign(campaign, hear))) }, 'I have read it'))];
  }, {});
}
