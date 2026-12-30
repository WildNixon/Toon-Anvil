/**
 * The day and the hour of the next session, to fill in. For Prep and for "Get
 * ready" on Main. What it is and how it is kept: core/nextsession.js.
 */

import { el, toast } from '../../core/store.js';
import { newId } from '../../core/pages.js';
import { HOURS, fieldsOf, hoursOf, momentOf, zoneHere } from '../../core/nextsession.js';

/** `had` is the one there is, or null. `save(next)` keeps it; `leave()`, where there is one, closes the fields. */
export function nextForm({ had = null, save, leave = null }) {
  const was = had ? fieldsOf(had.at) : { date: '', time: '19:00' };
  const input = (key, label, attrs) => el('label', {}, el('span', {}, label), el('input', { 'data-keep': `next:${key}`, 'aria-label': label, ...attrs }));
  const date = input('date', 'Day', { type: 'date', value: was.date });
  const time = input('time', 'Time', { type: 'time', value: was.time });
  const hours = input('hours', 'Hours', { type: 'number', min: '1', max: '24', step: '0.5', value: String(had?.hours || HOURS) });
  const place = input('place', 'Where', { type: 'text', maxlength: '200', value: had?.place || '', placeholder: 'At Kim\'s, or a link' });
  const value = (label) => label.querySelector('input').value;
  const press = () => {
    const at = momentOf(value(date), value(time));
    if (!at) { toast('Choose a day and a time first', 'warn'); return; }
    if (Date.parse(at) < Date.now()) { toast('That moment is past already', 'warn'); return; }
    // Another moment is another question. Another place is not.
    save({ id: had?.at === at ? had.id : newId('ns'), at, zone: zoneHere(), hours: hoursOf({ hours: value(hours) }), place: value(place).trim() });
  };
  return [el('div', { class: 'next-form' }, date, time, hours, place),
    el('p', { class: 'muted fine' }, `By this device's clock (${zoneHere().replace(/_/g, ' ')}). Every phone shows its own time.`),
    el('div', { class: 'btnrow' }, el('button', { type: 'button', class: 'act small', onClick: press }, had ? 'Save it' : 'Ask who comes'),
      leave ? el('button', { type: 'button', class: 'act ghost small', onClick: leave }, 'Leave it as it is') : null)];
}
export const NEXT_SAID = 'Every player can see it in the Lobby and on Party';
