/**
 * A thing a hero makes with a tool is finished by the day that turns, whichever
 * screen turned it: strikes.js dayTurned() asks here, from the Deck and from the
 * Screen. The Deck also shows what is being made, and settles what the book does
 * not have.
 */

import { db, changeRecord } from '../../core/db.js';
import { getState, setState, sources, toast } from '../../core/store.js';
import { logAfter } from '../../core/events.js';
import { aThing, byTheBook, isDone, jobFacts, land, manyOf, plainRow } from '../../core/crafting.js';
import { derive } from '../../core/derive.js';
import { craftsOf } from '../../core/feats.js';
import { slug } from '../../core/rules2024.js';
import { carry } from '../shop/stock.js';

/** The day of this campaign, as core/crafting.js counts by it. */
export const dayNow = (c) => ({ campaignId: c.id, day: Number(c.day) || 1 });
/** The heroes who make something in this campaign. */
export const makers = (heroes, c) => (heroes || []).filter((h) => h.making && h.making.campaignId === c.id);

/**
 * The day has turned: what is finished goes into its maker's pack, and the DM
 * is told. True when something landed. One that could not be saved is said by
 * name: the button on that hero's sheet is still there.
 */
export async function landMade(here, only = null) {
  const now = dayNow(here);
  // Read now, not from the screen: a job begun a moment ago is in no list here yet.
  const heroes = await db.list('characters').catch(() => null);
  const due = makers(heroes, here).filter((h) => isDone(h.making, now) && (!only || (h.id === only.hero && h.making.id === only.job)));
  let any = false;
  for (const hero of due) {
    const job = hero.making;
    const name = hero.name || 'Unnamed';
    // `making` is the player's own field to write. Only a job the book has is
    // landed by itself; another waits for the DM's word, on the line beside the day.
    const book = heldTo(hero);
    if (!book.made && !only) continue;
    const row = bookRow(job, book.made);
    let got = null;
    try {
      // Worked out again on the record as it is if somebody saved in between: a
      // press on the sheet in the same second finds no job here, and lands nothing.
      // eslint-disable-next-line no-await-in-loop
      await changeRecord('characters', hero, (c) => {
        // This runs again when the save was refused: what the first try landed never reached the disk.
        got = null;
        // Another job by now is another question: it is not landed on this answer.
        if (JSON.stringify(c.making) !== JSON.stringify(job)) return c;
        const res = land(c, now, row);
        got = res.landed;
        return res.hero;
      });
    } catch {
      toast(`${name}'s ${job.name} could not be put in their pack. The button on their sheet is still there`, 'warn');
      continue;
    }
    if (!got) continue;
    any = true;
    // eslint-disable-next-line no-await-in-loop
    await logAfter('making_done', { ...jobFacts(job), day: now.day }, { characterId: hero.id, campaignId: here.id });
    toast(`${name} has finished ${aThing(job.name, got.qty || 1)}. It is in their pack.`, 'ok');
  }
  if (any) setState({ characters: await db.list('characters').catch(() => getState().characters) });
  return any;
}

/**
 * Is this hero's job one the book has: this tool makes it, they are proficient
 * with the tool, and it paid the materials and takes the days the book says?
 * { made } or { why } (core/crafting.js byTheBook).
 */
export function heldTo(hero) {
  const job = hero.making;
  const { equipment } = getState().compendium || {};
  let able = false;
  try {
    able = derive(hero, sources()).tools.some((t) => slug(t.name) === slug(String(job?.tool || '')));
  } catch { /* a hero that cannot be worked out is proficient with nothing */ }
  return byTheBook(job, craftsOf(String(job?.tool || ''), equipment), able);
}

/**
 * What goes into the pack for a job: the thing as the price list has it, in the
 * book's number, and nothing a browser wrote into the job's `item` but its id.
 * A thing the book does not make with that tool is found by its name. One that
 * is in no list at all is its name and no more.
 */
function bookRow(job, made = null) {
  const { equipment } = getState().compendium || {};
  for (const [list, kind] of [['weapons', 'weapon'], ['armor', 'armor'], ['gear', 'gear']]) {
    const thing = (equipment?.[list] || []).find((x) => (made ? x.id === made.id : x.name === job.item?.name || x.name === job.name));
    if (thing) return { ...carry({ ...thing, kind }), qty: made ? manyOf(made) : 1 };
  }
  return plainRow(job);
}
