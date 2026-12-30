/**
 * Who writes for the DM's one screen, and one question after the other.
 *
 * Two jobs, and they are kept apart. `dm_screen_draft` holds the pages of a
 * book, so only a model on this computer does it (contentClass "user").
 * `dm_scene_idea` may go to a service the DM has a key for. It holds the few
 * words typed for it and nothing off a page, and the DM reads them first.
 */

import { toast } from '../../core/store.js';
import { capabilities, dealFor, dealName, generateText, inCents, onTerms } from '../../core/providers.js';

const JOB = 'dm_screen_draft';
export const IDEA = 'dm_scene_idea';
let here = null;
let caps = null;
let at = null;            // { done, of, stop } while it writes
let trouble = '';         // why the last one came to nothing

export const canWrite = () => here === true;
/** Who would do a job at this moment: { service, label, paid, cents } or null. */
export const whoDoes = (job) => dealFor(caps, job);
/** ", by OpenRouter (Ink), 2 cents" beside a button that costs money. */
export const priceWords = (job) => { const d = whoDoes(job); return d?.paid ? ` (${dealName(d)}, ${inCents(d.cents)})` : ''; };
export const writingNow = () => at;
export const lastTrouble = () => trouble;
export const lookForModel = (then) => capabilities().then((c) => {
  const was = here;
  here = Boolean(c.available && c.providers?.ollama?.configured);
  const other = caps !== c;
  caps = c;
  if (was !== here || other) then();
}, () => {});

/**
 * Ask each of `jobs`, one after the other, until one fails or the DM stops it.
 * A job is { ask: { system, prompt }, use(text), words? }. With `words` it is the
 * job that may go out, and they are what the DM reads before it does. use() saves what came
 * and answers how many of it could be used.
 */
export async function writeAll(jobs, redraw, tokens = 700) {
  if (at) { toast('The model is still writing', 'warn'); return; }
  const mine = { done: 0, of: jobs.length, stop: false };
  at = mine;
  trouble = '';
  let kept = 0;
  redraw();
  for (const job of jobs) {
    if (mine.stop) break;
    // eslint-disable-next-line no-await-in-loop
    const got = await onTerms(job.words ? IDEA : JOB, (agreed) => generateText({ agreed, capability: job.words ? IDEA : JOB, maxTokens: tokens, temperature: 0.7, ...job.ask }),
      job.words ? { words: job.words, always: true } : {}).catch(() => ({ ok: false }));
    if (!got.ok) { trouble = got.reason || 'The model did not answer.'; break; }
    // eslint-disable-next-line no-await-in-loop
    try { kept += await job.use(got.text); } catch (err) { trouble = err.message || String(err); break; }
    mine.done += 1;
    redraw();
  }
  at = null;
  if (!trouble && !kept && !mine.stop) trouble = 'What it wrote could not be used. Try again, or write it yourself.';
  if (trouble) toast(trouble, 'bad');
  if (kept) toast(`${kept} draft${kept === 1 ? '' : 's'} to look over`, 'ok');
  redraw();
}
