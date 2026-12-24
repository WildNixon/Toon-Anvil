/**
 * NEXT SESSION - when and where the table plays again, on the campaign:
 *
 *   nextSession: { id, at, zone, hours, place }
 *
 *     id      "ns-...", a new one for each date: an answer is to that date
 *     at      the moment it starts, in UTC. A clock on a wall is not a moment
 *     zone    whose clock the DM read it from, as "Europe/Amsterdam"
 *     hours   how long, for the calendar file and to know when it is over
 *     place   in words
 *
 * Every phone shows its own time. One in another zone is told the DM's time
 * as well, so that nobody has to work out whose seven o'clock it was.
 *
 * AN ANSWER is a line in the log, "session_answer": { nextId, answer, word }
 * for a hero. The newest one counts. The server takes it from that hero's own
 * player only, and gives it to them and the DM (SESSION_ANSWER in
 * tools/table.py).
 *
 * THE CALENDAR FILE is made here, on the device. Nothing is sent anywhere.
 */

export const ANSWERS = { yes: 'Coming', maybe: 'Not sure', no: 'Cannot' };
export const HOURS = 4;

/** The clock this device goes by. */
export const zoneHere = () => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'; } catch { return 'UTC'; } };

/** A day at the most: a slip of 500 would keep it on every phone for weeks. */
export const hoursOf = (next) => (Number(next.hours) > 0 ? Math.min(Number(next.hours), 24) : HOURS);
export const endOf = (next) => Date.parse(next.at) + hoursOf(next) * 3600000;

/** The next session while it is still to come or going on, or null. */
export function nextOf(campaign, now = Date.now()) {
  const next = campaign?.nextSession;
  return next && typeof next === 'object' && next.id && endOf(next) > now ? next : null;
}

const HOW = { weekday: 'long', day: 'numeric', month: 'long', hour: 'numeric', minute: '2-digit' };
function inZone(at, zone) {
  // Another year than this one is said: it is far off, or a slip of the finger.
  const year = at.getFullYear() === new Date().getFullYear() ? {} : { year: 'numeric' };
  try { return new Intl.DateTimeFormat([], { ...HOW, ...year, timeZone: zone }).format(at); } catch { return null; }
}
const cityOf = (zone) => (/^(UTC|GMT|Etc\/)/.test(zone) ? 'UTC' : `${zone.split('/').at(-1).replace(/_/g, ' ')} time`);

/**
 * When it is, for somebody in the zone `here`: { when, theirs }. `theirs` is
 * the DM's own time, only where that is another one.
 */
export function whenWords(next, here = zoneHere()) {
  const at = new Date(next.at);
  const when = `${inZone(at, here) || inZone(at)} (${cityOf(here)})`;
  const dm = next.zone && next.zone !== here ? inZone(at, next.zone) : null;
  return { when, theirs: dm && dm !== inZone(at, here) ? `The DM wrote ${dm}, ${cityOf(next.zone)}.` : '' };
}

/** What a date field and a time field on this device say, as a moment, or null. */
export function momentOf(date, time) {
  const at = new Date(`${date}T${time}`);
  return date && time && !Number.isNaN(at.getTime()) ? at.toISOString() : null;
}

const two = (n) => String(n).padStart(2, '0');
/** The other way: the two fields for a moment, by this device's clock. */
export function fieldsOf(iso) {
  const d = new Date(iso);
  return { date: `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`, time: `${two(d.getHours())}:${two(d.getMinutes())}` };
}

/**
 * The newest answer for each hero to this date: Map(hero -> { answer, word }).
 * `events` is in the order of the log, and that is the order they came in. The
 * time on a line is the phone's own, and a phone can be a day ahead.
 */
export function answersTo(next, events) {
  const out = new Map();
  for (const ev of events) {
    if (ev.type === 'session_answer' && ev.payload?.nextId === next?.id && ANSWERS[ev.payload.answer]) {
      out.set(ev.characterId, { answer: ev.payload.answer, word: String(ev.payload.word || '') });
    }
  }
  return out;
}

/* ---- the calendar file, as RFC 5545 has it ---- */

const stamp = (ms) => new Date(ms).toISOString().replace(/[-:]|\.\d+/g, '');
const words = (s) => String(s ?? '').replace(/\\/g, '\\\\').replace(/([;,])/g, '\\$1').replace(/\r\n?|\n/g, '\\n');

/** A line is 75 bytes at most, and a letter of more than one byte is not cut in two. */
function fold(line) {
  const size = new TextEncoder();
  const out = [];
  let row = '';
  for (const ch of line) {
    if (size.encode(row + ch).length > 74) { out.push(row); row = ''; }
    row += ch;
  }
  return [...out, row].join('\r\n ');
}

/** In UTC, so that no calendar has to know a zone. The same id for the same date: a file with another place replaces the entry. */
export function icsOf(next, { name, now = Date.now() }) {
  return `${['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Toon Anvil//Next session//EN', 'BEGIN:VEVENT',
    `UID:${next.id}@toon-anvil`, `DTSTAMP:${stamp(now)}`, `DTSTART:${stamp(Date.parse(next.at))}`, `DTEND:${stamp(endOf(next))}`,
    `SUMMARY:${words(name || 'Next session')}`, next.place ? `LOCATION:${words(next.place)}` : null,
    'END:VEVENT', 'END:VCALENDAR'].filter(Boolean).map(fold).join('\r\n')}\r\n`;
}
