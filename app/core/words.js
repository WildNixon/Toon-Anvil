/**
 * A word to one person: from a hero to a hero, to the DM, or from the DM.
 *
 * It is a line of the log that the server gives to those two alone (the "word"
 * part of tools/table.py). The DM sees that one player wrote to another, and
 * not what. The DM can turn words between players off.
 */

import { log, logOf } from './events.js';
import * as session from './session.js';

export const LONG = 300;

/** `to` is a hero's id, "dm", or "party" from the DM. `from` is the hero who says it, none for the DM. */
export const send = (to, text, from = null) => log('word', { to, text }, { characterId: from });

/** Who they are to this reader: { from, to } in names. */
export function namesOf(ev, characters) {
  const name = (id) => characters.find((c) => c.id === id)?.name || 'A hero';
  const to = ev.payload?.to;
  return { from: ev.characterId ? name(ev.characterId) : 'The DM', to: to === 'dm' ? 'the DM' : to === 'party' ? 'everybody' : name(to) };
}

/** The words for this seat that it did not write itself, oldest first. */
export async function forMe() {
  const all = (await logOf(['word'])).filter((e) => !e.payload?.closed);
  // The server gives a player the words of their own seat alone, and says which they wrote.
  return all.filter((e) => (session.isDm() ? e.payload?.to === 'dm' : !e.wrote));
}

/** Does a player sit at the open table with this hero? */
export const isSeated = (id) => session.isOpen() && (session.current()?.profiles || []).some((p) => p.role === 'player' && p.characterIds?.includes(id));

/** Whom this seat can write to: [[id, name]]. */
export function people(characters, from = null) {
  const seated = new Set((session.current()?.profiles || []).filter((p) => p.role === 'player').flatMap((p) => p.characterIds || []));
  const heroes = characters.filter((c) => seated.has(c.id) && c.id !== from).map((c) => [c.id, c.name || 'Unnamed']);
  if (session.isDm()) return [...(heroes.length > 1 ? [['party', 'Everybody']] : []), ...heroes];
  return [['dm', 'The DM'], ...(session.wordsOpen() ? heroes : [])];
}
