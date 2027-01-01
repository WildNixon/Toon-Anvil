/**
 * A description for the players: what the DM tells them of a place, or what a
 * hero finds out with a check. It is a kept line of the scene (kind 'tell'),
 * linked to a check by its id, and it is sent as words (core/words.js): to
 * everybody, or only to those who passed.
 */

import { getState, toast } from '../../core/store.js';
import { askWords, linesOf } from '../../core/screen.js';
import { LONG, people, send } from '../../core/words.js';
import * as session from '../../core/session.js';

/** The id of the line that belongs to a check: the same check has the same one tomorrow. */
const baseId = (c) => `tell:dc${c.dc}-${askWords(c.ask).toLowerCase().replace(/[^a-z]+/g, '-')}`;
/** `all` is the checks of the scene: the second of two that ask the same has an id of its own. */
export const tellId = (c, all = []) => { const n = all.filter((x) => baseId(x) === baseId(c)).indexOf(c); return n > 0 ? `${baseId(c)}-${n + 1}` : baseId(c); };
export const tellsOf = (scene) => (scene ? linesOf(scene).filter((l) => l.kind === 'tell') : []);
export const tellFor = (scene, c, all = []) => tellsOf(scene).find((l) => l.id === tellId(c, all)) || null;
/** Those of no check: of the place itself. */
export const freeTells = (scene) => tellsOf(scene).filter((l) => !l.id.startsWith('tell:'));

/** A word holds so many letters, so a long description goes as two or three, cut between sentences. */
export function inWordsOf(text, most = LONG) {
  const out = [];
  let now = '';
  for (const s of String(text).replace(/\s+/g, ' ').trim().match(/[^.!?]+[.!?]*\s*/g) || []) {
    if (now && (now + s).trim().length > most) { out.push(now.trim()); now = ''; }
    now += s;
    while (now.trim().length > most) { const at = now.lastIndexOf(' ', most); out.push(now.slice(0, at > 0 ? at : most).trim()); now = now.slice(at > 0 ? at : most); }
  }
  if (now.trim()) out.push(now.trim());
  return out;
}

/** Whom it can be sent to now: the heroes somebody plays at the open table. */
export const listeners = () => (session.isOpen() && session.isDm() ? people(getState().characters || []).filter(([id]) => id !== 'party') : []);
export const canTell = () => listeners().length > 0;

/** Send it. `only` is hero ids, or null for everybody at the table. Says what happened. */
export async function tellPlayers(text, only = null) {
  const here = listeners();
  const to = only ? here.filter(([id]) => only.includes(id)) : here;
  if (!to.length) { toast(only && here.length ? 'Nobody of them is played at the table. Read it out.' : 'No player is at the table. Read it out.', 'warn'); return false; }
  const all = !only || to.length === here.length;
  try {
    for (const part of inWordsOf(text)) {
      if (all && here.length > 1) await send('party', part);
      else for (const [id] of to) await send(id, part);
    }
    toast(`Sent to ${all && here.length > 1 ? 'everybody' : to.map(([, name]) => name.split(' ')[0]).join(', ')}`, 'ok');
    return true;
  } catch (err) { toast(`Not sent: ${err.why || err.message || err}`, 'bad'); return false; }
}
