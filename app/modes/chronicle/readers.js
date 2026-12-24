/**
 * Who reads a line: the choice when it is written, and the same choice later
 * on the line itself. Roleplay and the Chronicle both use it.
 */

import { el, toast } from '../../core/store.js';
import { READERS, setReaders } from '../../core/events.js';
import { notSaved } from '../../core/db.js';

/** Said wherever "Only me" is chosen. It is a promise about screens, not files. */
export const NOT_LOCKED = 'Private, not locked: the file is on the DM\'s computer.';
export const SHARED_BEFORE = 'Lines that do not say who reads them are older, or written by the app. '
  + 'The whole party can read those.';

const choices = (value) => READERS.map(([id, label]) => el('option', { value: id, selected: id === value }, label));

/** The choice on a form. A new line starts with its writer and the DM. */
export function readersField({ keep, value = 'dm' }) {
  const select = el('select', { 'data-keep': keep, 'aria-label': 'Who can read it' }, choices(value));
  const note = el('small', { class: 'readers-note', role: 'status' });
  const say = () => { note.textContent = select.value === 'me' ? NOT_LOCKED : ''; };
  // A redraw puts the choice back and says so with an input event.
  select.addEventListener('input', say);
  say();
  return { select, note };
}

/** The choice on a line already written, for whoever wrote it. */
export function readersPick(ev, after) {
  const select = el('select', {
    class: 'readers-pick', 'aria-label': `Who can read: ${String(ev.summary || '').slice(0, 60)}`,
    onChange: async () => {
      const to = select.value;
      select.disabled = true;
      try { await setReaders(ev, to); } catch (err) {
        select.value = ev.for;
        select.disabled = false;
        toast(notSaved(err), 'bad');
        return;
      }
      toast({ me: `Only you can read it now. ${NOT_LOCKED}`, dm: 'You and the DM can read it now.',
        party: 'The whole party can read it now.' }[to], 'ok');
      await after();
    },
  }, choices(ev.for));
  return select;
}
