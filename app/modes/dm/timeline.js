/**
 * THE TIMELINE on the DM's screens: the panel on the Story, the events every
 * screen of the DM's shares, and the field for when in the World book.
 *
 * What an event is and where it lives is at the top of core/timeline.js. The
 * panels paint themselves again, as those of quests.js do.
 */

import { el, toast, keeping, plainLinks } from '../../core/store.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { forCampaign } from '../../core/events.js';
import { changePage, keepPages, pagesOf } from '../../core/pages.js';
import { STATES } from '../../core/quests.js';
import { calendarOf, whenWords } from '../../core/calendar.js';
import { readWhen } from '../../core/calendar-text.js';
import { addEvent, isOut, timelineOf, whenFields } from '../../core/timeline.js';
import { linkable, linkedIn } from '../../ui/links.js';
import { heroSay, STEP, timelineList } from '../../ui/timeline.js';
import { bookLink } from './shared.js';
import { questsOf } from './quests.js';

const kept = keepPages({ kind: 'event' });
let ready = false;
let hearing = false;
const busy = new Set();

/** Read them once, and hear of every change from then on, as readQuests() does. */
export async function readEvents(again = false) {
  if (!hearing) {
    hearing = true;
    session.onOwnChange(() => { ready = false; });
    live.subscribe(['pages'], async (news) => {
      if (!ready || !session.isDm()) return;
      await kept.read(news).catch(() => {});
      repaintDays();
    });
  }
  if (ready && !again) return;
  try { await kept.read(); ready = true; } catch { /* the last list stands */ }
}

export const eventsOf = (campaign) => pagesOf(kept.all(), campaign);

/** A panel that can paint itself again, wherever it hangs. */
export function selfPainting(paint, attrs) {
  const host = el('div', { ...attrs, 'data-days': '' });
  host.paint = () => keeping(host, () => host.replaceChildren(...paint().filter(Boolean)));
  host.append(...paint().filter(Boolean));
  return host;
}
export const repaintDays = () => document.querySelectorAll('[data-days]').forEach((host) => host.paint?.());

/** For a button: once at a time, and it says so when it was not saved. */
export async function once(key, work, said = '') {
  if (busy.has(key)) return false;
  busy.add(key);
  let did = true;
  try { await work(); if (said) toast(said, 'ok'); } catch (err) {
    did = false;
    toast(err.message || String(err), 'bad');
    await kept.read().catch(() => {});
  }
  busy.delete(key);
  repaintDays();
  return did;
}

/** A line of the Story as the timeline says it: whose, and which quest. */
export function dmSay(ev, campaign) {
  const { questId, state } = ev.payload || {};
  if (questId) {
    const quest = questsOf(campaign).find((q) => q.id === questId);
    return `${quest?.name || 'A quest that was removed'}: ${(STATES[state] || 'changed').toLowerCase()}`;
  }
  return heroSay(ev);
}

/* ------------------------------------------------------------------ */
/* a line of it, and adding one                                        */
/* ------------------------------------------------------------------ */

export const showButton = (page) => el('button', {
  class: 'act ghost small', type: 'button', 'aria-pressed': String(isOut(page)), 'data-keep': `event:show:${page.id}`,
  'aria-label': `${isOut(page) ? 'Shown to players' : 'Show to players'}: ${plainLinks(textOf(page)).slice(0, 60)}`,
  onClick: () => once(page.id, async () => { kept.put(await changePage(page, (n) => ({ ...n, shown: !isOut(page) }))); },
    isOut(page) ? 'Hidden from players' : 'Players can see it'),
}, isOut(page) ? 'Shown to players' : 'Show to players');

const textOf = (page) => [page.name, ...(page.parts || []).map((p) => p?.text)].filter(Boolean).join('. ');

/** One event of the DM's own: its line, who sees it, and the way to change it. */
export const ownLine = (page) => el('div', { class: 'event-row', 'data-event': page.id },
  linkedIn(el('span', { class: 'grow' }), textOf(page)),
  el('div', { class: 'btnrow' }, showButton(page), bookLink('pages', page.id, 'Change', 'Change it in the World book')));

/**
 * The line to add one. `day` fixes when; without it there is a field for that,
 * which says how it was read before anything is saved.
 */
export function adder(campaign, { day = null, key, label, placeholder }) {
  const what = el('input', { type: 'text', maxlength: '600', placeholder, 'aria-label': label, 'data-keep': `${key}:what`,
    onKeydown: (e) => { if (e.key === 'Enter' && !e.isComposing && !e.defaultPrevented) add(); } });
  const when = day !== null ? null : el('input', { type: 'text', maxlength: '80', class: 'event-when',
    placeholder: 'When: day 20, in 3 days, long ago', 'aria-label': 'When it is', 'data-keep': `${key}:when`,
    onInput: () => say(), onKeydown: (e) => { if (e.key === 'Enter') add(); } });
  const read = el('p', { class: 'muted fine', role: 'status', hidden: true });
  const at = () => (when ? readWhen(calendarOf(campaign()), when.value, Number(campaign().day) || 1) : { day });
  const say = () => {
    const got = at();
    read.hidden = !got;
    read.textContent = got ? (got.when ? `In your own words: "${got.when}". It goes with the history.` : whenWords(calendarOf(campaign()), got)) : '';
  };
  async function add() {
    const text = what.value.trim();
    const got = at();
    if (!text) { toast('Write what happens first', 'warn'); return; }
    if (!got) { toast('Say when it is first', 'warn'); when.focus(); return; }
    what.value = '';
    if (await once(`${key}:add`, async () => { kept.put(await addEvent(campaign(), text, got)); }, 'Added, hidden from players')) return;
    const field = document.querySelector(`[data-keep="${CSS.escape(`${key}:what`)}"]`);
    if (field && !field.value) field.value = text;
  }
  return el('div', {}, el('div', { class: 'desk-add event-add' }, when, el('div', { class: 'link-field event-what' }, what, linkable(what, { offer: false })),
    el('button', { class: 'act ghost', type: 'button', onClick: add }, 'Add')), read);
}

/* ------------------------------------------------------------------ */
/* the panel on the Story                                              */
/* ------------------------------------------------------------------ */

const view = { side: 'all', before: STEP, after: STEP };

/** `story()` is { campaign, log }, asked for at each paint. */
export function timelinePanel(story) {
  return selfPainting(() => {
    const { campaign, log } = story();
    if (!campaign) return [];
    const all = timelineOf({ campaign, pages: eventsOf(campaign), log: forCampaign(log, campaign.id).events, say: (ev) => dmSay(ev, campaign) });
    return [el('span', { class: 'lvl' }, 'Timeline'),
      adder(() => story().campaign, { key: 'timeline', label: 'What happened, or will', placeholder: 'What happened, or will. @ links a name' }),
      ...timelineList(all, { campaign, view, repaint: repaintDays, own: ownLine,
        none: 'Nothing here yet. Add what was before the campaign, or what is coming.' })];
  }, { class: 'panel rivets timeline-panel' });
}

/* ------------------------------------------------------------------ */
/* the World book                                                      */
/* ------------------------------------------------------------------ */

/** When an event is. `field` is the book's own way to draw one, as for quests. */
export function eventFields({ page, campaign, field, save }) {
  const cal = calendarOf(campaign);
  return [field({ key: `pages:${page.id}:at`, label: 'When', value: whenWords(cal, page), open: isOut(page),
    placeholder: 'day 20, in 3 days, year 790, long ago',
    save: async (typed) => {
      const at = readWhen(cal, typed, Number(campaign?.day) || 1);
      await save(whenFields(at || { when: '' }));
      return whenWords(cal, at);
    } })];
}
