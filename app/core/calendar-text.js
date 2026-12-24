/**
 * What the DM writes about days: a calendar to begin with, each part of it as
 * lines of text, and a date as people type one. What a calendar is, is at the
 * top of calendar.js.
 */

import { dateOf, dayOf } from './calendar.js';

/* ------------------------------------------------------------------ */
/* three that are ready                                                */
/* ------------------------------------------------------------------ */

const months = (words) => words.split(', ').map((w) => ({ name: w.replace(/ \d+$/, ''), days: Number(w.match(/\d+$/)[0]) }));

/** Each is a start and no more: all of it can be changed. */
export const READY = {
  plain: { label: 'Numbered days', make: () => null },
  year: { label: 'Twelve months', make: () => ({
    months: months('January 31, February 28, March 31, April 30, May 31, June 30, July 31, August 31, September 30, October 31, November 30, December 31'),
    weekdays: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
    moons: [{ name: 'The moon', cycle: 29.5, full: 14 }],
    festivals: [{ name: 'New Year', month: 0, date: 1 }, { name: 'Midsummer', month: 5, date: 21 }, { name: 'Midwinter', month: 11, date: 21 }],
    start: { year: 1000, month: 0, date: 1 }, weekday: 0, era: '' }) },
  short: { label: 'Eight short months', make: () => ({
    months: months('Firstmelt 24, Seedwake 24, Highgreen 24, Longlight 24, Goldsheaf 24, Leafdown 24, Greyrain 24, Hearthdark 24'),
    weekdays: ['Kilnday', 'Netday', 'Marketday', 'Ploughday', 'Songday', 'Restday'],
    moons: [{ name: 'The Lantern', cycle: 24, full: 12 }, { name: 'The Ember', cycle: 38, full: 20 }],
    festivals: [{ name: 'The Thawing', month: 0, date: 1 }, { name: 'Long Table', month: 4, date: 12 }, { name: 'Candle Night', month: 7, date: 24 }],
    start: { year: 312, month: 0, date: 1 }, weekday: 0, era: 'of the Hearth' }) },
};

/** One that is saved: with ids for its festivals, hidden until they are shown. */
export function newCalendar(which) {
  const made = READY[which].make();
  return made && { ...made, festivals: made.festivals.map((f, i) => ({ id: `fest-${i + 1}`, shown: false, ...f })) };
}

/* ------------------------------------------------------------------ */
/* written as lines, to be changed                                     */
/* ------------------------------------------------------------------ */

const lines = (text) => String(text).split('\n').map((l) => l.trim()).filter(Boolean);
const unread = (line, like) => { throw new Error(`"${line}" cannot be read. Write it like: ${like}`); };

/**
 * Each part of a calendar as text and back. `read(text, calendar)` answers the
 * fields that changed, or throws a sentence that says which line and how.
 */
export const PARTS = {
  months: { label: 'Months', like: 'Firstmelt 24', long: true,
    write: (c) => c.months.map((m) => `${m.name} ${m.days}`).join('\n'),
    read: (text) => {
      const out = lines(text).map((l) => {
        const m = l.match(/^(.*\S)[\s,]+(\d+)$/);
        return m && Number(m[2]) >= 1 && Number(m[2]) <= 400 ? { name: m[1].replace(/,$/, ''), days: Number(m[2]) } : unread(l, 'Firstmelt 24');
      });
      if (!out.length) throw new Error('A calendar needs a month. For none, choose Numbered days.');
      return { months: out };
    } },
  weekdays: { label: 'Days of the week', like: 'Kilnday', long: true,
    write: (c) => c.weekdays.join('\n'),
    read: (text) => {
      const out = lines(text).flatMap((l) => l.split(',')).map((w) => w.trim()).filter(Boolean);
      if (out.length > 14) throw new Error('A week can have 14 days at most.');
      return { weekdays: out };
    } },
  moons: { label: 'Moons', like: 'The Lantern, 24 days, full on day 12', long: true,
    write: (c) => c.moons.map((m) => `${m.name}, ${m.cycle} days, full on day ${m.full}`).join('\n'),
    read: (text) => ({ moons: lines(text).map((l) => {
      const m = l.match(/^(.*?\S)[\s,]+(\d+(?:\.\d+)?)\s*(?:days?)?(?:[\s,]+full on day\s+(-?\d+))?$/i);
      return m && Number(m[2]) >= 2 ? { name: m[1].replace(/,$/, ''), cycle: Number(m[2]), full: Number(m[3] ?? 1) }
        : unread(l, 'The Lantern, 24 days, full on day 12');
    }) }) },
  festivals: { label: 'Festivals', like: '12 Goldsheaf: Long Table', long: true,
    write: (c) => c.festivals.map((f) => `${f.date} ${c.months[f.month].name}: ${f.name}`).join('\n'),
    read: (text, c) => ({ festivals: lines(text).map((l) => {
      const m = l.match(/^(\d+)\s+([^:]+):\s*(.+)$/);
      const month = m ? monthNamed(c, m[2]) : -1;
      if (month < 0 || m[1] < 1 || m[1] > c.months[month].days) unread(l, `12 ${c.months[0].name}: Long Table`);
      // The one of that name stays the one it was, shown or not.
      const had = c.festivals.find((f) => f.name === m[3].trim());
      return { id: had?.id || `fest-${Math.random().toString(36).slice(2, 10)}`, shown: had?.shown === true,
        name: m[3].trim(), month, date: Number(m[1]) };
    }) }) },
  era: { label: 'Word after the year', like: 'of the Hearth',
    write: (c) => c.era, read: (text) => ({ era: String(text).trim().slice(0, 40) }) },
};

function monthNamed(cal, said) {
  const w = said.trim().toLowerCase();
  const names = cal.months.map((m) => m.name.toLowerCase());
  const at = names.indexOf(w);
  if (at >= 0 || w.length < 3) return at;
  const near = names.flatMap((n, i) => (n.startsWith(w) ? [i] : []));
  return near.length === 1 ? near[0] : -1;
}

/** Say what a day is called. Which day it is does not change. */
export const nameDay = (cal, day, { year, month, date }) => {
  // Day 1 is as many days before that date as `day` is after day 1.
  const { year: y, month: m, date: d } = dateOf({ ...cal, start: { year, month, date } }, 2 - day);
  return { start: { year: y, month: m, date: d } };
};

/**
 * When something is, as somebody types it: { day }, { year }, { when } in loose
 * words, or null for nothing typed. `today` is the campaign's day.
 */
export function readWhen(cal, typed, today) {
  const said = String(typed || '').trim();
  const s = said.toLowerCase().replace(/\s+/g, ' ');
  if (!s) return null;
  const near = { today: 0, now: 0, tomorrow: 1, yesterday: -1 }[s];
  if (near !== undefined) return { day: today + near };
  let m = s.match(/^in (\d{1,6}) days?$/);
  if (m) return { day: today + Number(m[1]) };
  m = s.match(/^(\d{1,6}) days? ago$/);
  if (m) return { day: today - Number(m[1]) };
  m = s.match(/^(?:day )?(-?\d{1,6})$/);
  if (m) return { day: Number(m[1]) };
  m = s.match(/^(?:the )?year (-?\d{1,6})(?: .*)?$/);
  if (m) return { year: Number(m[1]) };
  if (!cal) return { when: said };
  const era = cal.era.toLowerCase();
  m = era && s.endsWith(` ${era}`) ? s.slice(0, -era.length - 1).match(/^(-?\d{1,6})$/) : null;
  if (m) return { year: Number(m[1]) };
  m = s.match(/^(\d{1,6}) years? ago$/);
  if (m) return { year: dateOf(cal, today).year - Number(m[1]) };
  const bare = era && s.endsWith(` ${era}`) ? s.slice(0, -era.length - 1) : s;
  const weekless = bare.replace(/^[^\s,]+, /, '');
  m = weekless.match(/^(\d{1,3})(?:st|nd|rd|th)?(?: of)? ([^\d]+?)(?: (-?\d{1,6}))?$/);
  if (m) {
    const month = monthNamed(cal, m[2]);
    const date = Number(m[1]);
    if (month >= 0 && date >= 1 && date <= cal.months[month].days) {
      return { day: dayOf(cal, { year: m[3] === undefined ? dateOf(cal, today).year : Number(m[3]), month, date }) };
    }
  }
  const feast = cal.festivals.find((f) => f.name.toLowerCase() === s);
  if (feast) {
    const { year } = dateOf(cal, today);
    const next = dayOf(cal, { ...feast, year });
    return { day: next >= today ? next : dayOf(cal, { ...feast, year: year + 1 }) };
  }
  return { when: said };
}
