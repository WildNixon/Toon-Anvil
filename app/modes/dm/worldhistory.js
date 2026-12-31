/**
 * A HISTORY FOR THE WORLD - an offer the DM keeps lines of.
 *
 * The server works eight made-up realms year by year (worldengine/, asked by
 * tools/world_history.py): harvests, sickness, towns, houses, wars. Nothing of
 * it is saved, and nothing is asked of any service. What comes back is a list
 * of sentences with their years. A line the DM keeps becomes an event of the
 * timeline (core/timeline.js), hidden from players like any other, and from
 * then on it is the DM's own: changed, shown and removed in the World book.
 *
 * THE YEARS. The engine counts from 1. The DM says which year of the campaign
 * the history ends in, and every line is dated back from there, so that a
 * history of 300 years that ends in 999 begins in 700.
 *
 * The same seed, years and names give the same history, on any computer: a
 * line kept last week is found again and still says Kept.
 */

import { el, toast } from '../../core/store.js';
import { authHeaders, serverBase } from '../../core/db.js';
import { calendarOf, dateOf } from '../../core/calendar.js';
import { addEvent, lineOf } from '../../core/timeline.js';
import { eventsOf, keepEvent, once, repaintDays, dayPanel } from './days.js';

export const MOST_YEARS = 1600;
export const MOST_SEED = 2 ** 31 - 1;
const STEP = 30;
const ABOUT = { all: 'Everything', war: 'Wars', land: 'Harvests and sickness', realm: 'Realms and towns', house: 'Houses' };

/** What the DM has asked for, and what came back. It outlives a repaint, not a reload. */
const view = { campaignId: null, years: '300', seed: '', ends: '', realms: '', small: false, about: 'all', shown: STEP,
  made: null, busy: false, said: '' };

const whole = (text, least, most) => {
  const n = Number(String(text).trim());
  return String(text).trim() !== '' && Number.isInteger(n) && n >= least && n <= most ? n : null;
};

/** The year the history ends in, when the DM has not said: the year before this one, or its own last year. */
export function lastYearOf(campaign, years) {
  const cal = calendarOf(campaign);
  return cal ? dateOf(cal, Number(campaign.day) || 1).year - 1 : years;
}

/** The campaign's year of a line: the history's last year is `ends`. */
export const yearOf = (line, made, ends) => ends - made.years + line.year;

/** Is this line on the timeline already? The same words in the same year. */
export function isKept(pages, text, year) {
  return pages.some((p) => p.year === year && lineOf(p) === text);
}

async function ask(body) {
  let res;
  try {
    res = await fetch(`${serverBase()}/api/world/history`, { method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() }, body: JSON.stringify(body) });
  } catch {
    throw new Error('The server is not answering. A history is worked on the DM\'s computer: start it with "python run.py".');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `The history could not be made (${res.status}).`);
  return data;
}

/** `story()` is { campaign }, asked for at each paint. */
export function worldHistoryPanel(story) {
  return dayPanel(() => {
    const { campaign } = story();
    if (!campaign) return [];
    if (view.campaignId !== campaign.id) {
      Object.assign(view, { campaignId: campaign.id, made: null, said: '', shown: STEP, about: 'all',
        seed: String((Number(campaign.seed) >>> 0) % (MOST_SEED + 1)), ends: '', realms: '' });
    }
    return [el('span', { class: 'lvl' }, 'A history for this world'),
      el('p', { class: 'muted fine' }, 'Eight made-up realms, worked year by year: harvests, sickness, towns, houses and wars. '
        + 'It is free and nothing leaves this computer. Keep the lines that suit your campaign. They go to the timeline, hidden from players.'),
      asking(campaign), ...answer(campaign)];
  }, { class: 'panel rivets world-history-panel' });
}

function asking(campaign) {
  const field = (key, label, attrs) => el('label', { class: 'world-history-field' }, el('span', { class: 'fine' }, label),
    el('input', { ...attrs, value: view[key], 'data-keep': `worldhistory:${key}`, 'aria-label': label,
      onInput: (e) => { view[key] = e.target.value; },
      onKeydown: (e) => { if (e.key === 'Enter' && !e.isComposing) make(campaign); } }));
  const years = whole(view.years, 1, MOST_YEARS);
  return el('div', { class: 'world-history-ask' },
    field('years', `How many years (1 to ${MOST_YEARS.toLocaleString('en')})`, { type: 'text', inputmode: 'numeric', maxlength: '4' }),
    field('ends', 'The year it ends in', { type: 'text', inputmode: 'numeric', maxlength: '7',
      placeholder: String(lastYearOf(campaign, years || 300)) }),
    field('seed', 'Seed: the same number gives the same history', { type: 'text', inputmode: 'numeric', maxlength: '10' }),
    field('realms', 'Your names for the realms, with commas between', { type: 'text', maxlength: '400',
      placeholder: 'Up to eight. Left empty: Amber, Birch, Cedar...' }),
    el('button', { class: 'act', type: 'button', disabled: view.busy, 'data-keep': 'worldhistory:make',
      onClick: () => make(campaign) }, view.busy ? 'Working the years...' : view.made ? 'Make it again' : 'Make the history'),
    el('p', { class: 'muted fine', role: 'status' }, view.said));
}

async function make(campaign, small = view.small) {
  if (view.busy) return;
  const years = whole(view.years, 1, MOST_YEARS);
  const seed = whole(view.seed === '' ? '1' : view.seed, 0, MOST_SEED);
  const ends = view.ends.trim() === '' ? lastYearOf(campaign, years || 0) : whole(view.ends, -99999, 99999);
  const wrong = years === null ? `Write how many years, from 1 to ${MOST_YEARS.toLocaleString('en')}`
    : seed === null ? `The seed is a whole number from 0 to ${MOST_SEED.toLocaleString('en')}`
      : ends === null ? 'Write the year it ends in as a whole number' : '';
  if (wrong) { toast(wrong, 'warn'); return; }
  Object.assign(view, { busy: true, said: years > 600 ? 'Working the years. A long history takes a few seconds.' : 'Working the years.' });
  repaintDays();
  try {
    const made = await ask({ seed, years, realms: view.realms, small });
    Object.assign(view, { made: { ...made, ends }, small, shown: STEP, said: '' });
  } catch (err) {
    view.said = '';
    toast(err.message || String(err), 'bad');
  }
  view.busy = false;
  repaintDays();
}

/** Why it happened, when the line does not already say so. */
function why(e) {
  const causes = e.causes.filter((c) => c !== 'by chance' && !e.line.includes(c));
  return causes.length ? el('span', { class: 'muted fine' }, ` Because: ${causes.join(', ')}.`) : null;
}

function answer(campaign) {
  const made = view.made;
  if (!made) return [];
  const kept = eventsOf(campaign);
  const list = view.about === 'all' ? made.events : made.events.filter((e) => e.about === view.about);
  const count = (n, one, many) => `${n.toLocaleString('en')} ${n === 1 ? one : many}`;
  const chips = el('div', { class: 'btnrow', role: 'group', 'aria-label': 'Which lines' },
    Object.entries(ABOUT).map(([about, label]) => el('button', { class: 'act ghost small', type: 'button',
      'aria-pressed': String(view.about === about), 'data-keep': `worldhistory:about:${about}`,
      onClick: () => { Object.assign(view, { about, shown: STEP }); repaintDays(); } }, label)),
    el('button', { class: 'act ghost small', type: 'button', 'aria-pressed': String(view.small), disabled: view.busy,
      'data-keep': 'worldhistory:small', onClick: () => make(campaign, !view.small) }, 'The small things too'));
  const rows = list.slice(0, view.shown).map((e) => {
    const year = yearOf(e, made, made.ends);
    const done = isKept(kept, e.line, year);
    return el('li', {},
      el('span', { class: 'timeline-when' }, `Year ${year}`),
      el('span', { class: 'grow' }, e.line, why(e)),
      el('button', { class: 'act ghost small', type: 'button', disabled: done,
        'data-keep': `worldhistory:keep:${e.year}:${e.kind}:${e.line.slice(0, 40)}`,
        'aria-label': `${done ? 'Kept' : 'Keep'}: year ${year}, ${e.line.slice(0, 60)}`,
        onClick: () => once(`worldhistory:${year}:${e.line}`, async () => {
          keepEvent(await addEvent(campaign, e.line, { year }));
        }, 'Kept on the timeline, hidden from players') }, done ? 'Kept' : 'Keep'));
  });
  return [
    el('p', { class: 'fine' }, `${count(made.years, 'year', 'years')} of ${made.realms.join(', ')}, from year ${made.ends - made.years + 1} to ${made.ends}. `
      + `${count(made.events.length, 'line', 'lines')}${made.left_out ? `; ${count(made.left_out, 'small one is', 'small ones are')} left out` : ''}.`),
    made.faults ? el('p', { class: 'warn fine', role: 'alert' },
      `The engine's own checker found ${count(made.faults, 'fault', 'faults')} in this history. Its lines can still be kept, but try another seed.`) : null,
    chips,
    rows.length ? el('ol', { class: 'timeline-rows world-history-rows' }, rows)
      : el('p', { class: 'muted fine' }, view.about === 'war'
        ? 'No war in these years. Realms take centuries to fall out: a history of 900 years or more usually has some.'
        : 'No line of that kind in these years.'),
    list.length > view.shown ? el('button', { class: 'act ghost small', type: 'button', 'data-keep': 'worldhistory:more',
      onClick: () => { view.shown += STEP * 3; repaintDays(); } }, `Later: ${(list.length - view.shown).toLocaleString('en')} more`) : null,
  ];
}
