/**
 * THE CALENDAR on the DM's screens: a month on the Deck, the lines set up in
 * it, and what a day that has come brings with it.
 *
 * What a calendar is, and that it only names days, is at the top of
 * core/calendar.js.
 */

import { el, giveBack, settle, toast, whenTyped } from '../../core/store.js';
import { changeCampaign } from '../../core/campaign.js';
import { forCampaign } from '../../core/events.js';
import { calendarOf, dateOf, dayWords, festivalsOn, monthOf, moonWords, moonsOn } from '../../core/calendar.js';
import { PARTS, READY, nameDay, newCalendar } from '../../core/calendar-text.js';
import { dueOf, hear, isOut, lineOf, playedOf } from '../../core/timeline.js';
import { linkedIn } from '../../ui/links.js';
import { adder, dmSay, eventsOf, once, ownLine, repaintDays, selfPainting, showButton } from './timeline.js';

let picked = null;        // { campaignId, today, day }: the day looked at

const todayOf = (campaign) => Number(campaign.day) || 1;

/* ------------------------------------------------------------------ */
/* what has come                                                       */
/* ------------------------------------------------------------------ */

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
        el('strong', {}, p.day === todayOf(campaign) ? 'Today: ' : `${dayWords(cal, p.day)}: `), linkedIn(el('span'), lineOf(p)), ' ', isOut(p) ? null : showButton(p)))),
      el('button', { class: 'act small', type: 'button', 'data-keep': 'due:read',
        onClick: () => once('due', async () => keep(await changeCampaign(campaign, hear))) }, 'I have read it'))];
  }, {});
}

/* ------------------------------------------------------------------ */
/* the month                                                           */
/* ------------------------------------------------------------------ */

/** `desk()` is { campaign, log, keep(saved), goTo(day) }, asked for at each paint. */
export function calendarPanel(desk) {
  return selfPainting(() => {
    const { campaign, log, keep, goTo } = desk();
    const cal = calendarOf(campaign);
    const today = todayOf(campaign);
    if (picked?.campaignId !== campaign.id || picked.today !== today) picked = { campaignId: campaign.id, today, day: today };
    const { day } = picked;
    const month = monthOf(cal, day);
    const look = (d) => { picked.day = d; repaintDays(); };

    const planned = groupBy(eventsOf(campaign).filter((p) => Number.isInteger(p.day) && !p._error), (p) => p.day);
    const played = groupBy(playedOf(forCampaign(log, campaign.id).events, { today, say: (ev) => dmSay(ev, campaign) }), (x) => x.at);

    const step = (to, label) => el('button', { class: 'act ghost small', type: 'button', 'data-keep': `cal:${label}`, onClick: () => look(to) }, label);
    const head = el('div', { class: 'cal-head' }, el('h3', {}, month.title), el('div', { class: 'btnrow' },
      step(month.first - 1, 'Before'), day === today ? null : step(today, 'Today'), step(month.last + 1, 'After')));

    const week = cal?.weekdays.length || 0;
    const across = week || 10;
    const cells = [];
    if (week) cells.push(...cal.weekdays.map((w) => el('span', { class: 'cal-week', title: w, 'aria-hidden': 'true' }, w.slice(0, across > 8 ? 2 : 3))));
    for (let i = 0; i < month.lead; i += 1) cells.push(el('span', { 'aria-hidden': 'true' }));
    for (let d = month.first; d <= month.last; d += 1) {
      const feasts = festivalsOn(cal, d);
      const moons = moonsOn(cal, d);
      const plans = planned.get(d)?.length || 0;
      const past = played.get(d)?.length || 0;
      const says = [dayWords(cal, d), d === today && 'today', ...feasts.map((f) => f.name), ...moons.map(moonWords),
        plans && `${plans} of your lines`, past && 'played'].filter(Boolean).join(', ');
      cells.push(el('button', { type: 'button', class: `cal-day${d === today ? ' is-today' : ''}${feasts.length ? ' is-feast' : ''}`,
        'aria-pressed': String(d === day), 'aria-label': says, title: says, 'data-keep': `cal:day:${d}`, 'data-day': String(d), onClick: () => look(d) },
      el('span', {}, String(cal ? dateOf(cal, d).date : d)),
      el('span', { class: 'cal-marks', 'aria-hidden': 'true' }, feasts.length ? el('i', { class: 'is-feast' }) : null,
        moons.map((m) => el('i', { class: m.full ? 'is-full' : 'is-new' })), plans ? el('i', { class: 'is-planned' }) : null,
        past ? el('i', { class: 'is-past' }) : null)));
    }
    const grid = el('div', { class: 'cal-grid', role: 'group', 'aria-label': month.title }, cells);
    grid.style.setProperty('--across', across);
    const legend = el('p', { class: 'cal-legend', 'aria-hidden': 'true' }, [['is-feast', 'Festival', cal?.festivals.length], ['is-full', 'Full moon', cal?.moons.length],
      ['is-new', 'New moon', cal?.moons.length], ['is-planned', 'Your lines', true], ['is-past', 'Played', true]].filter(([, , on]) => on)
      .map(([c, label]) => el('span', {}, el('i', { class: c }), label)));

    return [el('span', { class: 'lvl' }, 'Calendar'), head, grid, legend,
      dayCard({ campaign, cal, day, today, planned: planned.get(day) || [], played: played.get(day) || [], goTo, desk }), setUp(desk, cal, keep)];
  }, { class: 'panel rivets calendar-panel' });
}

const groupBy = (list, of) => {
  const out = new Map();
  for (const x of list) { if (!out.has(of(x))) out.set(of(x), []); out.get(of(x)).push(x); }
  return out;
};

function dayCard({ campaign, cal, day, today, planned, played, goTo, desk }) {
  const facts = [...festivalsOn(cal, day).map((f) => f.name), ...moonsOn(cal, day).map(moonWords),
    ...(campaign.clocks || []).filter((c) => c.dueDay === day && Number(c.filled) < Number(c.size)).map((c) => `The clock ${c.label} strikes`)];
  const away = day - today;
  return el('div', { class: 'cal-card' },
    el('div', { class: 'cal-head' }, el('h4', {}, dayWords(cal, day), el('small', {}, [cal ? `Day ${day}` : '',
      !away ? 'today' : away > 0 ? `in ${away} day${away === 1 ? '' : 's'}` : `${-away} day${away === -1 ? '' : 's'} ago`].filter(Boolean).join(', '))),
    away && day >= 1 ? el('button', { class: 'act ghost small', type: 'button', 'data-keep': 'cal:go', onClick: () => goTo(day) }, 'Make this today') : null),
    facts.length ? el('p', { class: 'fine' }, `${facts.join('. ')}.`) : null,
    played.length ? el('ul', { class: 'cal-played' }, played.slice(0, 12).map((x) => el('li', {}, x.text))) : null,
    planned.map(ownLine),
    adder(() => desk().campaign, { day, key: `cal:add:${day}`, label: `Add something on ${dayWords(cal, day)}`,
      placeholder: away > 0 ? 'The tax collector comes' : 'What happened' }),
    away > 0 ? el('p', { class: 'muted fine' }, 'You are told when the day comes. Players are not, unless you show it.') : null);
}

/* ------------------------------------------------------------------ */
/* setting it up                                                       */
/* ------------------------------------------------------------------ */

function setUp(desk, cal, keep) {
  const { campaign } = desk();
  const today = todayOf(campaign);
  const change = (fn, said) => once('calendar', async () => keep(await changeCampaign(campaign, fn)), said);
  /** `make(calendar as it is now)` answers the fields that change. */
  const patch = (make) => (c) => {
    if (!calendarOf(c)) throw new Error('Another screen went back to numbered days.');
    c.calendar = { ...c.calendar, ...make(calendarOf(c)) };
  };
  const ready = el('div', { class: 'btnrow' }, Object.entries(READY).map(([which, { label }]) => el('button', {
    class: 'act ghost small', type: 'button', 'data-keep': `cal:ready:${which}`,
    ...(which === 'plain' ? { 'aria-pressed': String(!cal) } : {}),
    onClick: () => {
      if (which === 'plain' && !cal) return;
      if (cal && !window.confirm('Put this in place of your calendar? The days and what stands on them stay.')) return;
      change((c) => {
        const made = newCalendar(which);
        if (made) c.calendar = made; else delete c.calendar;
      });
    },
  }, label)));
  const out = [el('summary', {}, cal ? 'Change the calendar' : 'Give the days names'),
    el('p', { class: 'muted fine' }, `A calendar only names the days. Today stays day ${today}, and the weather stays the same.`), ready];
  if (cal) {
    const now = dateOf(cal, today);
    const year = el('input', { type: 'number', step: '1', class: 'is-short', value: String(now.year), 'aria-label': 'Year of today', 'data-keep': 'cal:year' });
    const month = el('select', { 'aria-label': 'Month of today', 'data-keep': 'cal:month' },
      cal.months.map((m, i) => el('option', { value: String(i), selected: i === now.month }, m.name)));
    const date = el('input', { type: 'number', min: '1', step: '1', class: 'is-short', value: String(now.date), 'aria-label': 'Date of today', 'data-keep': 'cal:date' });
    out.push(el('div', { class: 'desk-add cal-today' }, el('span', {}, 'Today is'), date, month, year, el('button', { class: 'act ghost small', type: 'button',
      onClick: () => change(patch((c) => {
        const m = Number(month.value);
        const to = { year: Math.round(Number(year.value)), month: m, date: Math.round(Number(date.value)) };
        if (!c.months[m] || !Number.isFinite(to.year) || !(to.date >= 1 && to.date <= c.months[m].days)) {
          throw new Error(`${c.months[m]?.name || 'That month'} has ${c.months[m]?.days || 'no such'} days.`);
        }
        return nameDay(c, today, to);
      }), 'Today has that name now') }, 'Set')));
    if (cal.weekdays.length) {
      out.push(el('div', { class: 'desk-add cal-today' }, el('span', {}, 'and a'), el('select', { 'aria-label': 'Weekday of today', 'data-keep': 'cal:weekday',
        onChange: (e) => change(patch((c) => {
          const n = c.weekdays.length || 1;
          return { weekday: (((Number(e.target.value) + 1 - today) % n) + n) % n };
        })) },
      cal.weekdays.map((w, i) => el('option', { value: String(i), selected: i === now.weekday }, w)))));
    }
    out.push(el('div', { class: 'cal-parts' }, Object.entries(PARTS).map(([name, part]) => {
      const key = `cal:part:${campaign.id}:${name}`;
      const field = el(part.long ? 'textarea' : 'input', { id: `f-${key}`, 'data-keep': key, placeholder: part.like,
        ...(part.long ? { rows: String(Math.min(12, Math.max(3, (cal[name]?.length || 0) + 1))) } : { type: 'text', value: part.write(cal), maxlength: '40' }) },
      part.long ? part.write(cal) : null);
      whenTyped(field, async (typed, was) => {
        try {
          const saved = await changeCampaign(campaign, patch((c) => part.read(typed, c)));
          keep(saved);
          settle(key, typed, typed);
          repaintDays();
        } catch (err) {
          giveBack(key, typed, was);
          toast(err.message || String(err), 'bad');
        }
      });
      return el('div', {}, el('label', { for: field.id }, part.label), field);
    })));
    if (cal.festivals.length) {
      out.push(el('p', { class: 'muted fine' }, 'Players see the date and the moons. A festival they see when you show it:'),
        el('div', { class: 'btnrow' }, cal.festivals.map((f) => el('button', { class: 'act ghost small', type: 'button', 'aria-pressed': String(f.shown === true),
          'aria-label': `Players can see ${f.name}`, 'data-keep': `cal:feast:${f.id}`,
          onClick: () => change(patch((c) => ({ festivals: c.festivals.map((x) => (x.id === f.id ? { ...x, shown: f.shown !== true } : x)) }))) }, f.name))));
    }
  }
  return el('details', { class: 'desk-fold cal-setup', 'data-keep': 'cal:setup', 'data-opened': 'false' }, out);
}

/** What the tile and the week on the Deck call a day. */
export const deckDay = (campaign, day, short = false) => dayWords(calendarOf(campaign), day, { short });
