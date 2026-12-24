/**
 * PREP - one sheet for each session, the DM's alone.
 *
 *   {
 *     id,          "prep-<hash of the campaign>-<n>": two screens that begin
 *                  the same sheet make one of it
 *     campaignId, n,
 *     lines: [{
 *       id, step,  one of STEPS
 *       text,      plain words with links, whose form is at the top of ui/links.js
 *       fight?,    a prepared fight of the campaign (encounterTemplates), by id
 *       used?,     when it was found, played or sent to the fight
 *       told?,     of a clue: who learned it, in words
 *       from?,     the number of the sheet it was first written on
 *     }],
 *     over?,       when that session ended
 *     createdAt, updatedAt
 *   }
 *
 * There is one sheet open at a time. Ending a session writes only that it is
 * over: the next sheet is worked out from it, what was not used with the clues
 * first, and is saved when something on it is changed. So nothing is lost
 * between two saves, and ending it twice ends it once.
 *
 * NO PLAYER is sent one, or told that there is one: redact_prep and DMS_OWN in
 * tools/table.py. A clue the players find is told to them by tellClue(), which
 * puts its words, and nothing else of the sheet, on a page they may read.
 *
 * The eight steps are Sly Flourish's, from Return of the Lazy Dungeon Master,
 * in our own words. The first one, a look at the heroes, is mostly read off
 * the Story.
 */

import { changeRecord, db } from './db.js';
import { addPart, changePart, longHash, newPage, newPart } from './pages.js';
import { tell } from './reveal.js';
import { METRICS, inRange } from './chartdata.js';

export const STEPS = [
  { id: 'heroes', name: 'Look at the heroes', hint: 'What does each of them want?', used: 'Done with' },
  { id: 'start', name: 'A strong start', hint: 'What happens as soon as you sit down?', used: 'Played' },
  { id: 'scenes', name: 'Possible scenes', hint: 'What might happen after that?', used: 'Played' },
  { id: 'clues', name: 'Secrets and clues', hint: 'What could they find out, wherever they look?', used: 'Found' },
  { id: 'places', name: 'Fantastic places', hint: 'Where, and what do they see there?', used: 'Visited' },
  { id: 'people', name: 'Important people', hint: 'Who will they meet?', used: 'Met' },
  { id: 'monsters', name: 'Monsters', hint: 'What might they fight?', used: 'Fought' },
  { id: 'treasure', name: 'Treasure', hint: 'What do they find or earn?', used: 'Given' },
];
const FIRST = ['clues', ...STEPS.map((s) => s.id).filter((id) => id !== 'clues')];

/** The lines of a sheet, whatever a damaged file holds. */
export const linesOf = (sheet) => (Array.isArray(sheet?.lines) ? sheet.lines : [])
  .filter((l) => l && typeof l === 'object' && typeof l.text === 'string' && typeof l.id === 'string');

export const newLine = (step, text, more = {}) => ({ id: newPart().id, step, text: text.trim(), ...more });

/** What is carried over: every line with something in it that was not used, the clues first. */
export const leftOver = (sheet) => linesOf(sheet).filter((l) => !l.used && l.text.trim())
  .map((l) => ({ ...l, from: l.from ?? sheet.n }))
  .sort((a, b) => FIRST.indexOf(a.step) - FIRST.indexOf(b.step));

/** The campaign's sheets, the oldest first. */
export const sheetsOf = (all, campaign) => all.filter((s) => s.campaignId === campaign?.id && !s._error && Number.isInteger(s.n))
  .sort((a, b) => a.n - b.n);

/** The one for the next session. It may not have been saved yet. */
export function openSheet(all, campaign) {
  const last = sheetsOf(all, campaign).at(-1);
  if (last && !last.over) return last;
  const n = (last?.n || 0) + 1;
  return { id: `prep-${longHash(campaign.id)}-${n}`, campaignId: campaign.id, n, lines: last ? leftOver(last) : [] };
}

/** `fn` gets a copy as it is now and returns it changed. Resolves it as saved. */
export async function changeSheet(sheet, fn) {
  const there = sheet.createdAt ? sheet
    : (await db.add('preps', { ...sheet, createdAt: new Date().toISOString() })).record;
  return changeRecord('preps', there, fn);
}

export const addLine = (sheet, line) => changeSheet(sheet, (now) => ({ ...now, lines: [...(now.lines || []), line] }));
export const removeLine = (sheet, id) => changeSheet(sheet, (now) => ({ ...now, lines: (now.lines || []).filter((l) => l?.id !== id) }));
/** A line that was removed, back where it stood. Only the sheet it is not on gets it. */
export const putBack = (sheet, line, at) => changeSheet(sheet, (now) => (linesOf(now).some((l) => l.id === line.id) ? now
  : { ...now, lines: [...(now.lines || []).slice(0, at), line, ...(now.lines || []).slice(at)] }));
export const changeLine = (sheet, id, patch) => changeSheet(sheet, (now) => {
  if (!linesOf(now).some((l) => l.id === id)) throw new Error('That line was removed on another screen.');
  return { ...now, lines: now.lines.map((l) => (l?.id === id ? { ...l, ...patch } : l)) };
});
export const setUsed = (sheet, id, used) => changeLine(sheet, id, { used: used ? new Date().toISOString() : null });

/** The session is over. Resolves the sheet as saved, or null when there was nothing on one. */
export async function endSheet(sheet) {
  if (!sheet.createdAt && !linesOf(sheet).length) return null;
  return changeSheet(sheet, (now) => (now.over ? now : { ...now, over: new Date().toISOString() }));
}

/** "3 clues and 2 other lines", or ''. */
export function countLeft(lines) {
  const clues = lines.filter((l) => l.step === 'clues').length;
  const rest = lines.length - clues;
  return [clues && `${clues} ${clues === 1 ? 'clue' : 'clues'}`,
    rest && `${rest} ${clues ? 'other ' : ''}${rest === 1 ? 'line' : 'lines'}`].filter(Boolean).join(' and ');
}

/**
 * Each hero for the first step: { hero, threads, moments, least }. `threads`
 * are the open ones with that hero's name, `moments` what they have had on the
 * record in the last three nights, and `least` marks the one with the fewest.
 */
export function lookAtHeroes(heroes, events, threads, now = Date.now()) {
  const part = inRange(events, 'last3', now);
  const built = METRICS.spotlight.build(part, { heroes, who: 'all' });
  const had = new Map(built.rows.map((r) => [r.id, r.value]));
  const counted = built.rows.length > 1;
  const few = counted ? Math.min(...had.values()) : 0;
  return heroes.map((hero) => ({ hero, threads: threads.filter((t) => t.characterId === hero.id),
    moments: counted ? had.get(hero.id) || 0 : null,
    least: counted && (had.get(hero.id) || 0) === few && [...had.values()].some((v) => v > few) }));
}

/**
 * Tell a clue to 'party' or to some heroes, with tell() in core/reveal.js.
 * What they may read is a part of the page "Clues", written there only now:
 * before it, that page does not know of the clue. Resolves { page, undo }.
 */
export async function tellClue(campaign, line, who, names = {}) {
  const { record } = await db.add('pages', { ...newPage({ campaignId: campaign.id, kind: 'lore', name: 'Clues' }),
    id: `pg-${longHash(`clues\n${campaign.id}`)}`, parts: [] });
  let page = await addPart(record, { ...newPart(line.text), id: line.id });
  if (page.parts.find((p) => p.id === line.id)?.text !== line.text) page = await changePart(page, line.id, { text: line.text });
  return tell(page, [line.id], who, { names });
}
