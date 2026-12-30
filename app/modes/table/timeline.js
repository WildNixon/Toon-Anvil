/**
 * What a player sees of the days: the date, what the DM has shown of the past
 * and of what is coming, and what was played, as their own seat reads the log.
 *
 * The server has left out every event and festival that is not shown
 * (redact_page and player_calendar in tools/table.py), so there is nothing
 * here to hide, and nothing says that there is more.
 */

import { el, linked } from '../../core/store.js';
import { forCampaign } from '../../core/events.js';
import { calendarOf, dayWords, festivalsOn, moonWords, moonsOn } from '../../core/calendar.js';
import { lineOf, timelineOf } from '../../core/timeline.js';
import { hourWords } from '../../core/worldtime.js';
import { heroSay, timelineList } from '../../ui/timeline.js';
import { shownEvents } from './notes.js';

const view = { side: 'all', before: 20, after: 20 };

/** All of it, for whoever is sent to one event: that one may stand under "Earlier". */
export const wholeTimeline = () => Object.assign(view, { side: 'all', before: Infinity, after: Infinity });

/** Festivals of the DM's own browser, which got the campaign whole. */
const open = (cal) => cal && { ...cal, festivals: cal.festivals.filter((f) => f.shown === true) };

/** What the day is called, and what everybody knows of it. */
export function todayWords(campaign) {
  const cal = open(calendarOf(campaign));
  const day = Number(campaign.day) || 1;
  return [`${dayWords(cal, campaign.day)}${hourWords(campaign)}`, [...festivalsOn(cal, day).map((f) => f.name), ...moonsOn(cal, day).map(moonWords)].join('. ')];
}

/** The section, or null while the DM has shown nothing. `redraw` paints the screen again. */
export function timelinePanel(campaign, log, redraw) {
  const events = campaign ? shownEvents(campaign) : [];
  if (!events.length) return null;
  const all = timelineOf({ campaign, pages: events, log: forCampaign(log, campaign.id).events, say: heroSay });
  return el('section', { class: 'panel rivets party-timeline', 'aria-label': 'Timeline' }, el('h3', {}, 'Timeline'),
    timelineList(all, { campaign, view, repaint: redraw, none: 'Nothing here.',
      own: (page) => el('span', { class: 'grow', 'data-event': page.id }, linked(lineOf(page))) }).filter(Boolean));
}
