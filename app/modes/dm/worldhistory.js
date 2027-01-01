/**
 * A HISTORY FOR THE WORLD - an offer the DM keeps lines of.
 *
 * The server works eight made-up realms year by year (worldengine/, asked by
 * tools/world_history.py): harvests, sickness, towns, houses, wars. Nothing is
 * asked of any service. What comes back is a list of sentences with their
 * years. A line the DM keeps becomes an event of the timeline
 * (core/timeline.js), hidden from players like any other, and from then on it
 * is the DM's own: changed, shown and removed in the World book.
 *
 * WHAT IS REMEMBERED is what was asked for, on the campaign
 * (core/world-history.js). The same asking gives the same history on any
 * computer, so the list comes back by itself when the Story is opened.
 *
 * THE YEARS. The engine counts from 1. The DM says which year of the campaign
 * the history ends in, and every line is dated back from there, so that a
 * history of 300 years that ends in 999 begins in 700. That last year stays
 * when the campaign's day moves on.
 *
 * THE SEED is drawn by chance and is not the campaign's own: that one every
 * player is sent, for the weather, and whoever has the seed can work the whole
 * history for themselves, secret lines and all.
 *
 * FEW ROWS. The great events come first. What comes often is one row that opens.
 */

import { el, toast } from '../../core/store.js';
import { authHeaders, serverBase } from '../../core/db.js';
import { changeCampaign } from '../../core/campaign.js';
import { calendarOf, dateOf } from '../../core/calendar.js';
import { addEvent } from '../../core/timeline.js';
import { askedOf, folded, keptAs, markOf, MOST_DATE, MOST_SEED, MOST_YEARS, toKeep, yearOf } from '../../core/world-history.js';
import { eventsOf, keepEvent, once, repaintDays, dayPanel } from './days.js';

const OLD = 900;             // the years that are always worked: LEAST_WORKED in tools/world_history.py
const STEP = 30;             // lines of an open row, before "Later"
const ABOUT = { all: 'Everything', war: 'Wars', land: 'Harvests and sickness', realm: 'Realms and towns', house: 'Houses' };

/** What the DM has asked for, what came back, and how it is looked at. It outlives a repaint. `was` is what the campaign remembers. */
const view = { campaignId: null, years: '300', seed: '', ends: '', realms: '', small: false, about: 'all',
  open: new Map(), made: null, was: null, busy: false, said: '' };
/** What is being worked, by campaign: { said, asked }. The DM may look at another campaign and come back before it is done. */
const doing = new Map();

const anySeed = () => String(crypto.getRandomValues(new Uint32Array(1))[0] % (MOST_SEED + 1));

const fieldOf = (keep) => [...document.querySelectorAll('.world-history-panel [data-keep]')].find((n) => n.dataset.keep === `worldhistory:${keep}`);

const whole = (text, least, most) => {
  const n = Number(String(text).trim());
  return String(text).trim() !== '' && Number.isInteger(n) && n >= least && n <= most ? n : null;
};

/** The year the history ends in, when the DM has not said: the year before this one, or its own last year. */
function lastYearOf(campaign, years) {
  const cal = calendarOf(campaign);
  return cal ? dateOf(cal, Number(campaign.day) || 1).year - 1 : years;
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
      const was = askedOf(campaign);
      // What the DM asked for before they looked away comes into this view when it is done.
      const job = doing.get(campaign.id);
      const from = job?.asked ?? was;
      Object.assign(view, { campaignId: campaign.id, made: null, was, busy: Boolean(job), said: job?.said ?? '', small: false, about: 'all', open: new Map(),
        years: String(from?.years ?? 300), ends: String(from?.ends ?? ''), realms: [from?.names ?? []].flat().join(', '), seed: String(from?.seed ?? anySeed()) });
      // Once: after that it is asked for again only by the DM.
      if (was && !job) { Object.assign(view, { busy: true, said: 'Bringing your history back.' }); work('back', campaign, was); }
    }
    return [el('span', { class: 'lvl' }, 'A history for this world'),
      el('p', { class: 'muted fine' }, 'Eight made-up realms, worked year by year: harvests, sickness, towns, houses and wars. '
        + 'It is free and nothing leaves this computer. Keep the lines that suit your campaign. They go to the timeline, hidden from players.'),
      asking(campaign), ...answer(campaign)];
  }, { class: 'panel rivets world-history-panel' });
}

/** A button that stays where the keyboard is when it can do nothing: a disabled one would lose it at the next redraw. */
const button = (keep, label, press, { off = false, ...more } = {}) => el('button', { class: 'act ghost small', type: 'button',
  'data-keep': `worldhistory:${keep}`, 'aria-disabled': off ? 'true' : null, onClick: () => { if (!off) press(); }, ...more }, label);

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
    button('make', view.busy ? 'Working the years...' : view.made ? 'Make it again' : 'Make the history', () => make(campaign),
      { off: view.busy, class: 'act' }),
    el('p', { class: 'muted fine', role: 'status' }, view.said));
}

/** What stands in the fields, made and remembered. */
async function make(campaign) {
  if (view.busy) return;
  const years = whole(view.years, 1, MOST_YEARS);
  if (view.seed.trim() === '') {
    view.seed = anySeed();
    fieldOf('seed').value = view.seed;                   // a redraw keeps what stands in a field, also nothing
  }
  const seed = whole(view.seed, 0, MOST_SEED);
  const ends = view.ends.trim() === '' ? lastYearOf(campaign, years || 0) : whole(view.ends, -MOST_DATE, MOST_DATE);
  const wrong = years === null ? `Write how many years, from 1 to ${MOST_YEARS.toLocaleString('en')}`
    : seed === null ? `The seed is a whole number from 0 to ${MOST_SEED.toLocaleString('en')}`
      : ends === null ? 'Write the year it ends in as a whole number' : '';
  if (wrong) { toast(wrong, 'warn'); return; }
  view.busy = true;
  view.said = `Working the years. ${years > OLD ? 'A long history takes longer' : 'It takes a few seconds'}.`;
  repaintDays();
  await work('made', campaign, { years, ends, seed, names: view.realms });
}

/** Ask for one and show it. Only one that is 'made' is remembered: what comes 'back', or with the 'small' things, is on the campaign already. */
async function work(why, campaign, { years, ends, seed, names }, small = view.small) {
  const here = () => view.campaignId === campaign.id;
  const job = { said: view.said, asked: { years, ends, seed, names } };
  doing.set(campaign.id, job);
  let made = null;
  const show = () => {
    if (!made || !here() || view.made === made) return;
    // Another history has other rows: none of them is open yet.
    if (why === 'made') view.open = new Map();
    Object.assign(view, { made, small, said: '', ends: why === 'made' ? String(ends) : view.ends });
  };
  try {
    made = { ...await ask({ seed, years, realms: names, small }), ends };
    show();
    if (why === 'made') {
      const keep = toKeep(made);
      campaign.worldHistory = (await changeCampaign(campaign, (c) => { c.worldHistory = keep; })).worldHistory;
      if (here()) view.was = keep;
    }
  } catch (err) {
    const said = err.message || String(err);
    // Nobody pressed anything for one that comes back, so it says it where it stands.
    if (here()) view.said = why === 'back' ? `Your history did not come back. ${said}` : '';
    if (why !== 'back') toast(said, 'bad');
  }
  doing.delete(campaign.id);
  show();                                                // they may have come back while it was being saved
  if (here()) {
    view.busy = false;
    // They looked away and came back, and the new one did not come: the one before it does.
    if (why !== 'back' && !view.made && view.was) { view.busy = true; work('back', campaign, view.was); }
  }
  repaintDays();
}

/** Why it happened, when the line does not already say so. */
function why(e) {
  const causes = e.causes.filter((c) => c !== 'by chance' && !e.line.includes(c));
  return causes.length ? el('span', { class: 'muted fine' }, ` Because: ${causes.join(', ')}.`) : null;
}

const count = (n, one, many) => `${n.toLocaleString('en')} ${n === 1 ? one : many}`;
const onlyYou = () => el('span', { class: 'chip' }, 'Only for you');

const idOf = (e) => [e.at, e.kind, e.subject, e.other].join(':');

/** One line of the history, with its Keep. */
function lineRow(campaign, kept, e) {
  const { made } = view;
  const year = yearOf(e, made);
  const page = keptAs(kept, e, made);
  const done = Boolean(page);
  const id = idOf(e);
  return el('li', {},
    el('span', { class: 'timeline-when' }, `Year ${year}`),
    el('span', { class: 'grow' }, e.secret ? [onlyYou(), ' '] : null, e.line, why(e),
      done && Number.isInteger(page.year) && page.year !== year ? el('span', { class: 'muted fine' }, ` On the timeline it is in year ${page.year}.`) : null),
    button(`keep:${id}`, done ? 'Kept' : 'Keep', () => once(`worldhistory:${id}`, async () => {
      keepEvent(await addEvent(campaign, e.line, { year, fromHistory: markOf(e, made) }));
    }, 'Kept on the timeline, hidden from players'),
    { off: done, 'aria-label': `${done ? 'Kept' : 'Keep'}: year ${year}, ${e.line.slice(0, 60)}` }));
}

/** Many lines of one sort: a button that opens them. */
function foldRow(campaign, kept, { key, lines, words }) {
  const { made, open } = view;
  const [from, to] = [lines[0], lines.at(-1)].map((e) => yearOf(e, made));
  const when = from === to ? `year ${from}` : `years ${from} to ${to}`;
  const shown = open.get(key) || 0;
  const have = lines.filter((e) => keptAs(kept, e, made)).length;
  const set = (n) => { if (n) open.set(key, n); else open.delete(key); repaintDays(); };
  // The last "Later" goes when it is pressed: the keyboard goes on at the first line that came.
  const later = () => {
    set(shown + STEP * 3);
    if (shown + STEP * 3 < lines.length) return;
    fieldOf(`keep:${idOf(lines[shown])}`)?.focus({ preventScroll: true });
  };
  return el('li', { class: 'world-history-fold' },
    button(`fold:${key}`, [`${words}, ${when}`, el('span', { 'aria-hidden': 'true' }, shown ? '\u00a0\u25b4' : '\u00a0\u25be')], () => set(shown ? 0 : STEP),
      { 'aria-expanded': String(Boolean(shown)) }),
    lines.every((e) => e.secret) ? onlyYou() : null,
    have ? el('span', { class: 'muted fine' }, `${have} kept`) : null,
    shown ? el('ol', { class: 'timeline-rows world-history-rows' }, lines.slice(0, shown).map((e) => lineRow(campaign, kept, e)),
      lines.length > shown ? el('li', {}, button(`more:${key}`, `Later: ${(lines.length - shown).toLocaleString('en')} more`, later)) : null) : null);
}

function answer(campaign) {
  const { made, was } = view;
  if (!made) return [];
  const kept = eventsOf(campaign);
  const { great, rest } = folded(view.about === 'all' ? made.events : made.events.filter((e) => e.about === view.about));
  const part = (name, rows) => (rows.length ? [el('h3', { class: 'world-history-part' }, name),
    el('ol', { class: 'timeline-rows world-history-rows' }, rows.map((r) => (r.line ? lineRow(campaign, kept, r.line) : foldRow(campaign, kept, r))))] : []);
  const chips = el('div', { class: 'btnrow', role: 'group', 'aria-label': 'Which lines' },
    Object.entries(ABOUT).map(([about, label]) => button(`about:${about}`, label, () => { view.about = about; repaintDays(); },
      { 'aria-pressed': String(view.about === about) })),
    // Of the history that is here, whatever stands in the fields by now.
    button('small', 'The small things too', () => {
      Object.assign(view, { busy: true, said: '' });
      repaintDays();
      work('small', campaign, made, !view.small);
    }, { off: view.busy, 'aria-pressed': String(view.small) }));
  return [
    el('p', { class: 'fine' }, `${count(made.years, 'year', 'years')} of ${made.realms.join(', ')}, from year ${made.ends - made.years + 1} to ${made.ends}. `
      + `${count(made.events.length, 'line', 'lines')}${made.left_out ? `; ${count(made.left_out, 'small one is', 'small ones are')} left out` : ''}.`),
    made.years > OLD ? el('p', { class: 'fine' }, `Past ${OLD} years the world is worked on beyond where a shorter history stops. `
      + `So a line you know from a shorter one stands ${count(made.years - OLD, 'year', 'years')} earlier here. What you kept stays where it is on the timeline.`) : null,
    made.ends - made.years < 0 ? el('p', { class: 'fine' }, 'It begins before year 1, so some years have a minus or are 0. '
      + `With ${made.years} or more as the year it ends in, none has.`) : null,
    was && was.rules !== made.rules ? el('p', { class: 'fine' },
      'The world engine has changed since you made this history, so its lines may differ now. The lines you kept stay as they are.') : null,
    made.faults ? el('p', { class: 'warn fine', role: 'alert' },
      `The engine's own checker found ${count(made.faults, 'fault', 'faults')} in this history. Its lines can still be kept, but try another seed.`) : null,
    chips, ...part('The great events', great), ...part('What else happened', rest),
    great.length || rest.length ? null : el('p', { class: 'muted fine' }, view.about === 'war'
      ? 'No war in these years. Another seed, or more years, may have one.'
      : 'No line of that kind in these years.'),
  ];
}
