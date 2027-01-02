/**
 * Who writes for the DM's one screen, and one question after the other.
 *
 * Two jobs, and they are kept apart. `dm_screen_draft` holds the pages of a
 * book, so only a model on this computer does it, or a service once the DM has
 * let books out (`book` in the catalogue). `dm_scene_idea` may go to a service the DM has a key for. It holds the few
 * words typed for it and nothing off a page, and the DM reads them first.
 */

import { toast } from '../../core/store.js';
import { capabilities, capabilitiesOn, dealFor, dealName, generateText, goesOut, inCents, lettersIn, onTerms } from '../../core/providers.js';

export const FILL = 'dm_screen_draft';
const JOB = FILL;
export const IDEA = 'dm_scene_idea';
let here = null;
let caps = null;
let at = null;            // { done, of, stop } while it writes
let trouble = '';         // why the last one came to nothing

export const canWrite = () => here === true;
/** Has the server said yet what is set up? */
export const knowsModels = () => here !== null;
/** Has the DM let books go to a service? */
export const booksOut = () => caps?.booksAway === true;
/** And recaps, which are the DM's own words? */
export const recapsOut = () => caps?.recapAway === true;
/** Does the model that does it run on this computer? An Ollama elsewhere is free, and not here. */
export const isHere = (deal) => deal?.service === 'ollama' && !deal.away;
/* "This computer's model" on the helper's card is the DM's word for every written thing asked on this screen, and not for the card alone. */
let hereOnly = false;
let capsHere = null;
export const staysHere = () => hereOnly;
export async function stayHere(on) { hereOnly = on; if (on) capsHere = await capabilitiesOn('here'); }
/** Who would do a job at this moment, as the DM chose: { service, label, paid, cents } or null. */
export const whoDoes = (job) => dealFor(hereOnly ? capsHere : caps, job);
/** Could anybody do it, whatever was chosen for now? */
export const couldDo = (job) => Boolean(dealFor(caps, job));
/** " (OpenRouter (Ink), 2 cents)" beside a button that costs money or sends words away. */
export const priceWords = (job) => { const d = whoDoes(job); return goesOut(d) ? ` (${dealName(d)}, ${inCents(d.cents)})` : ''; };
export const writingNow = () => at;
export const lastTrouble = () => trouble;
/** One question at a time, whoever asks it. Null when another is under way: `free()` when it is done. */
export function hold(of = 1) {
  if (at) return null;
  const mine = { done: 0, of, stop: false };
  at = mine;
  return { mine, free: () => { at = null; } };
}

/** "Quick", "Here", or the name of the model the DM chose for this job alone. */
export const rungName = (deal, all = caps) => (!deal ? '' : deal.away ? 'Your Ollama, not here' : !deal.paid ? 'Here' : all?.rungs?.find((r) => r.id === deal.rung)?.name || deal.name || deal.label);
/** How an answer was made, to say beside it. `on` are the terms that were agreed, with the `rung` the DM had picked, if any: another one goes by them. */
export const madeBy = (got, ms, from, words = '', rung = null) => ({ on: got.deal ? { rung, service: got.deal.service, model: got.deal.model, cents: got.deal.cents, paid: Boolean(got.deal.paid), ...(got.deal.away ? { away: true } : {}) } : null, rung: rungName(got.deal), ms, from, words, cents: got.spend?.cents ?? (got.deal && !got.deal.paid ? 0 : undefined), about: got.spend?.centsAreEstimate === true });

export const lookForModel = (then) => capabilities().then(async (c) => {
  if (hereOnly) await stayHere(true);
  const was = here;
  here = Boolean(c.available && c.providers?.ollama?.configured);
  const other = caps !== c;
  caps = c;
  if (was !== here || other) then();
}, () => {});

/**
 * Ask each of `jobs`, one after the other, until one fails or the DM stops it.
 * A job is { ask: { system, prompt }, use(text), words? }. With `words` it is the
 * job that may go out, and they are what the DM reads before it does. `goes` is how the book is written, along() of voice.js. use(text, made) saves what came
 * and answers how many of it could be used. `sends` says what of the scene goes, for the box that asks when the price is another one than beside the button. `from` says what it was made of, and `typed` what the DM typed for it.
 */
export async function writeAll(jobs, redraw, tokens = 700) {
  const held = hold(jobs.length);
  if (!held) { toast('The model is still writing', 'warn'); return; }
  const { mine } = held;
  trouble = '';
  let kept = 0;
  const rung = hereOnly ? 'here' : undefined;
  redraw();
  for (const job of jobs) {
    if (mine.stop) break;
    let since = 0;
    const { system, prompt } = job.ask;
    const { goes } = job;
    const letters = goes ? goes.letters(system, prompt) : lettersIn(system + prompt);
    // eslint-disable-next-line no-await-in-loop
    const got = await onTerms(job.words ? IDEA : JOB, (agreed, deal) => { since = Date.now(); return generateText({ agreed, capability: job.words ? IDEA : JOB, maxTokens: tokens, temperature: 0.7, rung, ...job.ask, ...(goes ? { system: goes.system(system, prompt), samples: goes.samples(deal, prompt) } : {}) }); },
      job.words ? { words: job.words, always: true, rung, letters } : { shown: whoDoes(JOB), rung, letters, words: job.sends || '', too: goes?.leaves || '' }).catch(() => ({ ok: false }));
    if (!got.ok) { trouble = got.reason || 'The model did not answer.'; break; }
    const copied = goes?.wrong(got.text, job.typed || '');
    if (copied) { trouble = copied; mine.done += 1; continue; }
    // eslint-disable-next-line no-await-in-loop
    try { kept += await job.use(got.text, madeBy(got, Date.now() - since, job.from || '', job.typed || '')); } catch (err) { trouble = err.message || String(err); break; }
    mine.done += 1;
    redraw();
  }
  held.free();
  if (!trouble && !kept && !mine.stop) trouble = 'What it wrote could not be used. Try again, or write it yourself.';
  if (trouble) toast(trouble, 'bad');
  if (kept) toast(`${kept} draft${kept === 1 ? '' : 's'} to look over`, 'ok');
  redraw();
}
