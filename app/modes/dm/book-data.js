/**
 * What the World book reads and writes, apart from how it is drawn. Pages
 * have a file of their own, core/pages.js.
 */

import { changeRecord } from '../../core/db.js';

/**
 * How much of a book's section is kept when it is filed as a place, a faction
 * or a person. About seven printed pages, so a whole section is kept as good
 * as always. There is a limit at all because every tap on a clock sends the
 * campaign record, and every new person the whole list of people: a chapter
 * filed by mistake must not travel with each of them. A page is never cut.
 */
export const MOST_KEPT = 20000;

/** The text as it will be kept, cut between two words, and whether it was. */
export function keepText(text) {
  const all = String(text || '');
  if (all.length <= MOST_KEPT) return { text: all, cut: false };
  const room = all.slice(0, MOST_KEPT);
  const at = room.search(/\s\S*$/);
  return { text: room.slice(0, at > MOST_KEPT - 200 ? at : MOST_KEPT), cut: true };
}

/** Puts a patch on a record. A function gets the record as it is stored now. */
export const patched = (rec, patch) => Object.assign(rec, typeof patch === 'function' ? patch(rec) : patch);

const GONE = 'That was removed on another screen.';
/** The one with that id, or a sentence for the person who was changing it. */
export function mustFind(list, id) {
  const it = (list || []).find((x) => x?.id === id);
  if (!it) throw Object.assign(new Error(GONE), { gone: true });
  return it;
}

/* ------------------------------------------------------------------ */
/* people                                                              */
/* ------------------------------------------------------------------ */

/** Missing means visible: people saved by 3.0.0 stay as they were. */
export const isShown = (person) => person?.shown !== false;

/**
 * One of somebody's notes, found by what it said when it was opened and not
 * only by its place: another screen may have added or removed one. If that
 * screen changed this very note, both wordings are kept.
 */
export const changeNote = (person, at, was, text) => changeRecord('npcs', person, (n) => {
  const notes = [...(n.notes || [])];
  const i = notes[at] === was ? at : notes.indexOf(was);
  if (i < 0) { if (text && !notes.includes(text)) notes.push(text); } else if (text) notes[i] = text; else notes.splice(i, 1);
  return { ...n, notes };
});

/** The same, unless it is there already: two screens may both add it. */
export const noteOnce = (person, text) => changeRecord('npcs', person,
  (n) => ((n.notes || []).includes(text) ? n : { ...n, notes: [...(n.notes || []), text] }));

export const addNote = (person, text) => changeRecord('npcs', person,
  (n) => ({ ...n, notes: [...(n.notes || []), text] }));
