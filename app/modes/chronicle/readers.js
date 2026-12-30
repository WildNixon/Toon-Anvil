/**
 * Who reads a line: the choice when it is written, and the same choice later
 * on the line itself. Roleplay and the Chronicle both use it.
 */

import { el, getState, toast } from '../../core/store.js';
import * as session from '../../core/session.js';
import { READERS, hasReaders, setReaders } from '../../core/events.js';
import { notSaved } from '../../core/db.js';

/** Said wherever "Only me" is chosen. It is a promise about screens, not files. */
export const NOT_LOCKED = 'Private, not locked: the file is on the DM\'s computer.';
export const SHARED_BEFORE = 'Older lines start with the whole party. You can change that on each line.';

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

/**
 * Has this line a choice of readers? A check the sheet rolled is a journal line
 * too, in fmt()'s words, but nobody wrote it: dice belong to the whole table.
 */
export const hasChoice = (ev) => hasReaders(ev)
  && Boolean(ev.for || !/: -?\d+ \(d20:/.test(ev.payload?.text || ''));

/** The hero in hand, when this person decides who reads that hero's lines. */
export function ownHero() {
  const { characterId } = getState();
  if (!session.isOpen()) return characterId;
  return (session.me()?.characterIds || []).includes(characterId) ? characterId : null;
}

/** Who reads a line now. No word at all is from before there was a choice. */
export const readersOf = (ev) => ev.for || 'party';

/** Save the choice and say what it means. False when it was not saved. */
export async function changeReaders(ev, to) {
  try { await setReaders(ev, to); } catch (err) { toast(notSaved(err), 'bad'); return false; }
  toast({ me: `No other player and no DM screen shows it now. ${NOT_LOCKED}`, dm: 'You and the DM can read it now.',
    party: 'The whole party can read it now.' }[to], 'ok');
  return true;
}

/** The choice on a line already written, for whoever wrote it. */
export function readersPick(ev, after) {
  const was = readersOf(ev);
  const select = el('select', {
    class: 'readers-pick', 'aria-label': `Who can read: ${String(ev.summary || '').slice(0, 60)}`,
    onChange: async () => {
      const to = select.value;
      select.disabled = true;
      if (!await changeReaders(ev, to)) {
        select.value = was;
        select.disabled = false;
        return;
      }
      await after();
    },
  }, choices(was));
  return select;
}
