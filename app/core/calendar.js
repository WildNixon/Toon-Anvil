/**
 * THE CALENDAR - names for the days of a campaign.
 *
 * `campaign.day` is the truth, a number, and the sky and the clocks go by it.
 * A calendar only says what a day is called, so choosing one, changing it or
 * taking it away moves nothing. Without one a day is "Day 12".
 *
 *   campaign.calendar = {
 *     months:    [{ name, days }],
 *     weekdays:  [name],            may be none
 *     moons:     [{ name, cycle, full }]     `full` is a campaign day
 *     festivals: [{ id, name, month, date, shown }]   `month` counts from 0
 *     start:     { year, month, date }       what day 1 is
 *     weekday,   which weekday day 1 is, from 0
 *     era,       a word after the year
 *   }
 *
 * What the DM types, and the three to begin with, are in calendar-text.js: a
 * player's first load does without them.
 *
 * PLAYERS get it from redact_campaign in tools/table.py, field by field, and a
 * festival only when its `shown` is `true`: everybody can see the moon.
 */

const whole = (n, least, most, other) => (Number.isFinite(Number(n)) && n !== null && n !== ''
  ? Math.min(most, Math.max(least, Math.round(Number(n)))) : other);
const wrap = (n, size) => ((n % size) + size) % size;
const list = (x) => (Array.isArray(x) ? x : []);
const word = (x) => (typeof x === 'string' ? x.trim() : '');

/** One that can be counted with, whatever a file holds. Null is no calendar. */
export function calendarOf(campaign) {
  const c = campaign?.calendar;
  const months = list(c?.months).filter((m) => word(m?.name) && Number(m.days) >= 1)
    .map((m) => ({ name: word(m.name), days: whole(m.days, 1, 400, 30) }));
  if (!months.length) return null;
  const month = whole(c.start?.month, 0, months.length - 1, 0);
  const weekdays = list(c.weekdays).map(word).filter(Boolean).slice(0, 14);
  return { months, weekdays, era: word(c.era),
    start: { year: whole(c.start?.year, -99999, 99999, 1), month, date: whole(c.start?.date, 1, months[month].days, 1) },
    weekday: weekdays.length ? wrap(whole(c.weekday, 0, 99, 0), weekdays.length) : 0,
    moons: list(c.moons).filter((m) => word(m?.name) && Number(m.cycle) >= 2)
      .map((m) => ({ name: word(m.name), cycle: Number(m.cycle), full: Number(m.full) || 0 })).slice(0, 6),
    festivals: list(c.festivals).filter((f) => word(f?.name) && months[f.month] && f.date >= 1 && f.date <= months[f.month].days) };
}

const yearLength = (cal) => cal.months.reduce((n, m) => n + m.days, 0);
const before = (cal, month) => cal.months.slice(0, month).reduce((n, m) => n + m.days, 0);

/** What a campaign day is called: { year, month, date, weekday }. */
export function dateOf(cal, day) {
  const length = yearLength(cal);
  const at = before(cal, cal.start.month) + cal.start.date - 1 + (day - 1);
  let left = wrap(at, length);
  let month = 0;
  while (left >= cal.months[month].days) { left -= cal.months[month].days; month += 1; }
  return { year: cal.start.year + Math.floor(at / length), month, date: left + 1,
    weekday: cal.weekdays.length ? wrap(cal.weekday + day - 1, cal.weekdays.length) : null };
}

/** The other way: the campaign day of a date. */
export const dayOf = (cal, { year, month, date }) => (year - cal.start.year) * yearLength(cal)
  + before(cal, month) + date - before(cal, cal.start.month) - cal.start.date + 1;

export const yearWords = (cal, year) => `${year}${cal?.era ? ` ${cal.era}` : ''}`;

/** "Moonday, 14 Thaw 812 AR", or "Day 12". `short` is the date alone. */
export function dayWords(cal, day, { short = false } = {}) {
  if (!cal) return `Day ${day}`;
  const { year, month, date, weekday } = dateOf(cal, day);
  const plain = `${date} ${cal.months[month].name}`;
  return short ? plain : `${weekday === null ? '' : `${cal.weekdays[weekday]}, `}${plain} ${yearWords(cal, year)}`;
}

/** The moons that are full or new on a day: [{ name, full }]. */
export function moonsOn(cal, day) {
  const falls = (m, at) => Math.round(at + Math.round((day - at) / m.cycle) * m.cycle) === day;
  return (cal?.moons || []).flatMap((m) => (falls(m, m.full) ? [{ name: m.name, full: true }]
    : falls(m, m.full + m.cycle / 2) ? [{ name: m.name, full: false }] : []));
}
export const moonWords = (m) => `${m.name} is ${m.full ? 'full' : 'new'}`;

export function festivalsOn(cal, day) {
  if (!cal?.festivals.length) return [];
  const { month, date } = dateOf(cal, day);
  return cal.festivals.filter((f) => f.month === month && f.date === date);
}

/**
 * The month a day is in, or thirty numbered days where there is no calendar:
 * { title, first, last, lead }. `lead` is how many cells of the week are
 * empty before the first.
 */
export function monthOf(cal, day) {
  if (!cal) {
    const first = Math.floor((day - 1) / 30) * 30 + 1;
    return { title: `Days ${first} to ${first + 29}`, first, last: first + 29, lead: 0 };
  }
  const { year, month, date } = dateOf(cal, day);
  const first = day - date + 1;
  return { title: `${cal.months[month].name} ${yearWords(cal, year)}`, first, last: first + cal.months[month].days - 1,
    lead: cal.weekdays.length ? dateOf(cal, first).weekday : 0 };
}

/** `at` as words that readWhen reads back to the same. */
export const whenWords = (cal, at) => (Number.isInteger(at?.day) ? dayWords(cal, at.day)
  : Number.isInteger(at?.year) ? `Year ${yearWords(cal, at.year)}` : String(at?.when || ''));
