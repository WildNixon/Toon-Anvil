/**
 * A player suggests something to the DM: the form, wherever it stands, and what
 * became of what was sent. core/suggestions.js says who can read one.
 */

import { el, getState, toast } from '../core/store.js';
import { notSaved } from '../core/db.js';
import * as session from '../core/session.js';
import { LONGEST, readSuggestions, suggest } from '../core/suggestions.js';

let mine = [];
let was = '';

/** The hero in hand, when it is this player's at an open table: there is a DM. */
export function suggester() {
  const { characterId } = getState();
  const me = session.isOpen() ? session.me() : null;
  return me?.role === 'player' && (me.characterIds || []).includes(characterId) ? characterId : null;
}

/** Read again. True when it says something new. With `quick`, only while one waits. */
export async function readMine({ quick = false } = {}) {
  if (!suggester()) { const had = mine.length > 0; mine = []; was = ''; return had; }
  if (quick && !mine.some((s) => s.state === 'waiting')) return false;
  try { mine = await readSuggestions(); } catch { return false; }
  const now = JSON.stringify(mine.map((s) => [s.id, s.state]));
  const changed = now !== was;
  was = now;
  return changed;
}

/**
 * A fold with the form in it, or null for somebody who has no DM to write to.
 * `key` is its own on the screen. `text` is what it starts with, `after` draws.
 */
export function suggestForm({ key, label = 'Suggest something to the DM', text = '', pageId = null, after }) {
  const hero = suggester();
  if (!hero) return null;
  const name = `suggest:${key}`;
  const field = el('textarea', { 'data-keep': name, maxlength: String(LONGEST), 'aria-label': 'What you suggest to the DM',
    placeholder: 'I think that...' }, text.slice(0, LONGEST));
  const send = el('button', { class: 'act small', onClick: async () => {
    const words = field.value.trim();
    if (!words) { toast('Write something first', 'bad'); return; }
    send.disabled = true;
    try { await suggest(words, hero, pageId); } catch (err) {
      send.disabled = false;               // what was typed is still there
      toast(notSaved(err), 'bad');
      return;
    }
    // The one on the screen now: a redraw may have replaced this one.
    const now = document.querySelector(`[data-keep="${CSS.escape(name)}"]`);
    if (now) { now.value = now.defaultValue; const fold = now.closest('details'); if (fold) fold.open = false; }
    toast('Sent to the DM', 'ok');
    await readMine();
    after();
  } }, 'Send to the DM');
  return el('details', { class: 'suggest', 'data-keep': `fold:${name}`, 'data-opened': 'false' },
    el('summary', {}, label),
    el('p', { class: 'fine' }, 'Only the DM reads it.'), field, el('div', { class: 'btnrow' }, send));
}

const STATE = { waiting: 'Sent', read: 'Read', kept: 'Kept' };

/** What this player sent, newest first, or null. */
export function suggestedList() {
  if (!suggester() || !mine.length) return null;
  const rows = [...mine].reverse().map((s) => el('li', {}, el('span', {}, s.text), el('small', {}, STATE[s.state] || 'Read')));
  return el('div', { class: 'suggested' }, el('h4', {}, 'Your suggestions to the DM'),
    el('ul', {}, rows.slice(0, 5)),
    rows.length > 5 ? el('details', { class: 'more', 'data-keep': 'fold:suggested', 'data-opened': 'false' },
      el('summary', {}, `${rows.length - 5} more`), el('ul', {}, rows.slice(5))) : null);
}
