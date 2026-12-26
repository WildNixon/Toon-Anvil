/**
 * Making a thing with a tool, on the sheet: the button beside what a tool can
 * make, the question before the coin goes, and the line that says how far the
 * work is.
 *
 * The sums and the days are core/crafting.js. The day comes from use.js, which
 * asks the campaign, so a job and a wand count the same dawn. This file asks,
 * saves the hero, and then tells the Story, as a purchase does.
 */

import { el, getState, toast } from '../../core/store.js';
import { logAfter } from '../../core/events.js';
import { fromCopper, toCopper } from '../../core/rules2024.js';
import {
  MOST_WORKERS, aThing, begin, daysOf, daysWith, giveUp, goOn, isAside, isDone, jobFacts, land, setAside,
} from '../../core/crafting.js';
import { carry } from '../shop/stock.js';
import { saveCharacter } from '../../app.js';
import { askSheet } from '../../ui/kit.js';
import { oneAtATime } from '../../ui/taps.js';
import { dayIsKnown, today } from './use.js';

const days = (n) => (n === 1 ? '1 day' : `${n} days`);
/** "Makes 20": the book sells arrows by the twenty, and that is what is made. */
const manyOf = (made) => Number(/^Makes (\d+)$/.exec(made.note || '')?.[1]) || 1;
const WHO = ['Just me', 'Two of us', 'Three'];

/** The thing of the price list as a row of the pack, or null: it is in no list. */
function rowOf(made, equipment) {
  for (const [list, kind] of [['weapons', 'weapon'], ['armor', 'armor'], ['gear', 'gear']]) {
    const thing = (equipment?.[list] || []).find((x) => x.id === made.id);
    if (thing) return { ...carry({ ...thing, kind }), qty: manyOf(made) };
  }
  return null;
}

/** A save the server refused, or that the rules of making refused, has been said already. */
async function save(patch) {
  try { return await saveCharacter(patch); } catch (err) {
    if (err.told) return null;
    throw err;
  }
}

/** One press is one press, and a fault is said. */
const press = (fn) => () => oneAtATime('making', fn).catch((err) => toast(String(err.message || err), 'bad'));

/** Written in the Story with the campaign's day, so the DM reads when it was. */
const tell = (type, job, heroId, now) => logAfter(type,
  { ...jobFacts(job), ...(now.campaignId ? { day: now.day } : {}) },
  { characterId: heroId, ...(now.campaignId ? { campaignId: now.campaignId } : {}) });

/** How many work on it, and then the coin. Resolves the number of workers, or null. */
function askHow(made, tool) {
  const has = toCopper(getState().character?.currency || {});
  const cost = made.materialsCp;
  let workers = 1;
  return askSheet(`Make ${aThing(made.name, manyOf(made))}`, (done) => {
    const line = el('p', { class: 'make-cost' });
    const who = Array.from({ length: MOST_WORKERS }, (_, i) => el('button', { type: 'button', class: 'act small',
      onClick: () => { workers = i + 1; paint(); } },
    `${WHO[i]}, ${days(daysWith(made, i + 1))}${i > 1 ? ': only if the DM allows it' : ''}`));
    function paint() {
      line.textContent = `${cost ? `${fromCopper(cost)} of materials` : 'No materials to pay for'} and ${
        days(daysWith(made, workers))} with ${tool}. You have ${fromCopper(has)}.`;
      who.forEach((b, i) => {
        b.classList.toggle('ghost', i + 1 !== workers);
        b.setAttribute('aria-pressed', String(i + 1 === workers));
      });
    }
    paint();
    return [line,
      el('div', { class: 'make-who', role: 'group', 'aria-label': 'Who works on it' }, who),
      el('p', { class: 'fine' }, `Whoever helps must be proficient with ${tool}. The DM says whether the materials can be had here.`),
      has < cost ? el('p', { class: 'fine make-short' }, `You need ${fromCopper(cost)}.`) : null,
      el('button', { type: 'button', class: 'act sheet-act', disabled: has < cost, onClick: () => done(workers) },
        cost ? `Pay ${fromCopper(cost)} and begin` : 'Begin'),
    ].filter(Boolean);
  });
}

async function make(made, tool, redraw) {
  const row = rowOf(made, getState().compendium?.equipment);
  if (!row) { toast('The price list does not have that, so it cannot be begun here', 'warn'); return; }
  const workers = await askHow(made, tool);
  if (!workers) return;
  // Asked afresh: a phone that slept through a dawn would begin on a day that is over.
  if (!await dayIsKnown({ now: true })) return;
  let job = null;
  let now = null;
  const saved = await save((c) => {
    now = today(c);
    const next = begin(c, { made, tool, item: row, workers, now });
    job = next.making;
    return next;
  });
  if (!saved || !job) return;
  await tell('making_begun', job, saved.id, now);
  toast(`Began ${aThing(made.name, row.qty)}: ${days(job.days)} of work`, 'ok');
  redraw?.();
}

/** The button beside one thing a tool can make, or null: the book gives it no price. */
export function makeButton(made, tool, redraw) {
  if (!made.days) return null;
  return el('button', { type: 'button', class: 'act small ghost make-it', 'data-keep': `make:${tool}:${made.id}`,
    'aria-label': `Make ${aThing(made.name, manyOf(made))}`, onClick: press(() => make(made, tool, redraw)) }, 'Make it');
}

async function change(fn, redraw) {
  if (!await dayIsKnown({ now: true })) return;
  await save((c) => fn(c, today(c)));
  redraw?.();
}

async function drop(job, what, redraw) {
  const sure = await askSheet(`The materials are spent. Give up the ${job.name}?`, (done) => [
    el('button', { type: 'button', class: 'act sheet-act', onClick: () => done(true) }, 'Give it up')]);
  if (!sure) return;
  if (await save((c) => giveUp(c))) toast(`Gave up ${what}`, 'ok');
  redraw?.();
}

async function intoPack(redraw) {
  if (!await dayIsKnown({ now: true })) return;
  let landed = null;
  let job = null;
  let now = null;
  const saved = await save((c) => {
    now = today(c);
    job = c.making;
    const res = land(c, now);
    landed = res.landed;
    return res.hero;
  });
  // Nothing landed: the Deck was quicker, and the thing is in the pack already.
  if (saved && landed) {
    await tell('making_done', job, saved.id, now);
    toast(`${landed.qty > 1 ? `${landed.qty} ${job.name} are` : `${job.name} is`} in your pack`, 'ok');
  }
  redraw?.();
}

/** What the hero is making and how far it is, or null: they make nothing. */
export function makingPanel(redraw) {
  const hero = getState().character;
  const job = hero?.making;
  if (!job) return null;
  const what = aThing(job.name, job.item?.qty || 1);
  const now = today(hero, redraw);
  const box = el('div', { class: 'making', role: 'group', 'aria-label': `Making ${what}` });
  if (!now) {
    // Until the campaign has said what day it is, a count would be a guess.
    box.append(el('p', { class: 'making-head' }, el('strong', {}, `Making ${what}`)),
      el('p', { class: 'fine' }, 'Reading what day it is.'));
    return box;
  }
  const done = isDone(job, now);
  const aside = !done && isAside(job, now);
  const away = aside && job.since !== null && job.since !== undefined;
  // "Put it aside" and "Go on with it" take each other's place: one key, so the focus stays with whichever is there.
  const button = (words, fn, more = '', key = words) => el('button', { type: 'button', class: `act small${more}`,
    'data-keep': `making:${key}`, onClick: press(fn) }, words);
  box.append(
    el('p', { class: 'making-head' }, el('strong', {}, `Making ${what}`), `, ${daysOf(job, now)}`),
    el('p', { class: 'fine' }, done ? 'It is finished.'
      : away ? 'It was begun in another campaign. No day counts here until you go on with it.'
      : aside ? 'Put aside. No day counts until you go on with it.'
      : now.campaignId ? 'Every day that goes by counts as 8 hours of work, until you put it aside.'
      : 'Every long rest counts as a day of work, until you put it aside.'),
    el('div', { class: 'btnrow' }, done ? [button('Put it in my pack', () => intoPack(redraw))] : [
      aside ? button('Go on with it', () => change(goOn, redraw), '', 'aside') : button('Put it aside', () => change(setAside, redraw), '', 'aside'),
      button('Give it up', () => drop(job, what, redraw), ' ghost')]));
  return box;
}
