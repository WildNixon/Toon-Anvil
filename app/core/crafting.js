/**
 * Making a thing with a tool: what is paid, how the days are counted, and how
 * the finished thing gets into the pack once.
 *
 * The rules are the book's (SRD 5.2.1, "Crafting Nonmagical Items"): materials
 * worth half the price, a day of 8 hours for each 10 GP or part of it, the
 * days need not follow each other, and the time is divided by those who work
 * on it. feats.js craftsOf() has worked out the price, the materials and one
 * person's days; nothing here does that sum again.
 *
 * A hero makes one thing at a time, and it is one field of the hero:
 *
 *   making = { id, tool, name, item, paidCp, days, workers, done, since, campaignId }
 *
 * `item` is the finished row of the pack, made when the work begins, so its id
 * is fixed and landing it twice gives one. `days` is what it takes with these
 * workers. `done` is the days banked; `since` is the day the work went on, or
 * null while it is put aside. No day is written as it goes by: what has been
 * worked is counted from the day it is now.
 *
 * `now` is { campaignId, day }: the campaign's day, or with no campaign the
 * long rests the hero has had (charges.js dayOf, the count the wands go by).
 *
 * Nothing here changes what it is given. Every function hands back a new hero.
 */

import { fromCopper, subtractCoins, toCopper } from './rules2024.js';

/** The most who may work on one thing. The book says one helper, and more if the DM allows. */
export const MOST_WORKERS = 3;

const whole = (n) => Math.max(0, Math.floor(Number(n) || 0));
const sameTable = (job, now) => (job.campaignId ?? null) === (now?.campaignId ?? null);

/**
 * The days worked by `now`, from 0 to all of them. A day turned back takes
 * nothing banked away, and a day of another campaign counts nothing.
 */
export const worked = (job, now) => {
  if (!job) return 0;
  const going = job.since !== null && job.since !== undefined && now && sameTable(job, now);
  const more = going ? Math.max(0, whole(now.day) - whole(job.since)) : 0;
  return Math.min(whole(job.days), whole(job.done) + more);
};

export const isDone = (job, now) => Boolean(job) && worked(job, now) >= whole(job.days);

/** Put aside, or begun where the days are not these days: nothing counts until it goes on. */
export const isAside = (job, now) => Boolean(job) && (job.since === null || job.since === undefined || !sameTable(job, now));

/** "a Longsword", "an Antitoxin", "Rations", "20 Arrows". */
export function aThing(name, qty = 1) {
  if (qty > 1) return `${qty} ${name}`;
  if (/[^s]s$/.test(name)) return name;
  return `${/^[aeiou]/i.test(name) ? 'an' : 'a'} ${name}`;
}

/** How long `made` takes with this many at work. */
export const daysWith = (made, workers) => Math.ceil(made.days / workers);

/**
 * Pay for the materials and begin, in one hero. `made` is a row of craftsOf(),
 * `item` the finished row for the pack. Throws an Error whose words are for a
 * person; the hero is then as it was.
 */
export function begin(hero, { made, tool, item, workers = 1, now, id = null }) {
  if (hero.making) throw new Error('Finish what you are making first.');
  if (!(made?.days > 0) || !Number.isFinite(made.materialsCp)) {
    throw new Error('The book gives no price for that, so it cannot be begun here.');
  }
  if (!item?.id || !item.name) throw new Error('There is nothing to make.');
  if (!Number.isInteger(workers) || workers < 1 || workers > MOST_WORKERS) {
    throw new Error('That is not a number of people who can work on it.');
  }
  if (!now || !Number.isFinite(Number(now.day))) throw new Error('The day is not known, so nothing was begun.');
  const paidCp = whole(made.materialsCp);
  if (toCopper(hero.currency || {}) < paidCp) throw new Error(`You need ${fromCopper(paidCp)}.`);
  return { ...hero,
    currency: paidCp ? subtractCoins(hero.currency || {}, paidCp) : hero.currency,
    making: { id: id || `mk-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`,
      tool, name: made.name, item: { ...item }, paidCp, days: daysWith(made, workers), workers,
      done: 0, since: whole(now.day), campaignId: now.campaignId ?? null } };
}

/** "Not today": what was worked is banked, and no day counts until it goes on. */
export function setAside(hero, now) {
  const job = hero.making;
  if (!job) return hero;
  return { ...hero, making: { ...job, done: worked(job, now), since: null } };
}

/** On with it from today, where the hero is now. */
export function goOn(hero, now) {
  const job = hero.making;
  if (!job || !now) return hero;
  return { ...hero, making: { ...job, done: worked(job, now), since: whole(now.day), campaignId: now.campaignId ?? null } };
}

/** The materials are spent: nothing comes back. */
export function giveUp(hero) {
  return hero.making ? { ...hero, making: null } : hero;
}

/**
 * The finished thing into the pack and the job gone, in one change:
 * { hero, landed }. `landed` is the thing, or null when nothing was put in:
 * there is no job, days are missing, or a thing of that id is in the pack
 * already (then the job is only cleared). So two screens that land it in the
 * same second leave one.
 */
export function land(hero, now, row = null) {
  const job = hero.making;
  if (!job || !isDone(job, now)) return { hero, landed: null };
  const pack = hero.inventory || [];
  if (!job.item || pack.some((it) => it.id === job.item.id)) return { hero: { ...hero, making: null }, landed: null };
  const thing = row ? { ...row, id: job.item.id } : job.item;
  return { hero: { ...hero, inventory: [...pack, thing], making: null }, landed: thing };
}

/** "Makes 20": the book sells arrows by the twenty, and that is what is made. */
export const manyOf = (made) => Number(/^Makes (\d+)$/.exec(made?.note || '')?.[1]) || 1;

/**
 * Is this job one the book has? `making` is a field a player's own browser
 * writes, so whoever lands a job for somebody else (the DM's Deck, and its
 * word in the Story that the work was done) holds it to the book first.
 * `crafts` is craftsOf() of the job's tool; `able` is whether the hero is
 * proficient with that tool. { made }: the row of the book. Or { why }: words
 * for the DM, that end a sentence beginning with the hero's name and the thing.
 */
export function byTheBook(job, crafts, able = true) {
  if (!job || typeof job !== 'object') return { why: 'there is no job' };
  const tool = typeof job.tool === 'string' && job.tool ? job.tool : 'That tool';
  const made = (crafts || []).find((m) => m.days > 0 && Number.isFinite(m.materialsCp) && m.name === job.name);
  if (!made) return { why: `${tool} ${/s$/.test(tool) ? 'do' : 'does'} not make ${aThing(String(job.name || 'thing'))}` };
  if (!able) return { why: `they are not proficient with ${tool}` };
  const { workers } = job;
  if (!Number.isInteger(workers) || workers < 1 || workers > MOST_WORKERS) return { why: 'that is not a number of people who can work on it' };
  if (job.paidCp !== made.materialsCp) return { why: `it paid ${fromCopper(whole(job.paidCp))} where the materials cost ${fromCopper(made.materialsCp)}` };
  const days = daysWith(made, workers);
  if (job.days !== days) return { why: `it says ${whole(job.days) === 1 ? '1 day' : `${whole(job.days)} days`} where the book takes ${days}` };
  const many = manyOf(made);
  if ((job.item?.qty ?? 1) !== many) return { why: `it makes ${whole(job.item?.qty)} where the book makes ${many}` };
  return { made };
}

/**
 * The least a job can land as, when the DM allows one the book does not have:
 * its name and one of it, and nothing else a browser wrote into `item`.
 */
export function plainRow(job) {
  const word = (x) => (typeof x === 'string' && x.trim() ? x.trim().slice(0, 80) : null);
  return { id: word(job?.item?.id) || `made-${word(job?.id) || 'job'}`, name: word(job?.item?.name) || word(job?.name) || 'Something made',
    kind: 'gear', qty: 1, equipped: false, costCp: 0 };
}

/** What the Story is told of a job: the same for its beginning and its end. `item` is the name of the row in the pack. */
export const jobFacts = (job) => ({ name: job.name, item: job.item?.name ?? job.name, tool: job.tool,
  days: job.days, workers: job.workers, priceCp: job.paidCp });

/** "1 of 2 days", "0 of 1 day". */
export const daysOf = (job, now) => `${worked(job, now)} of ${job.days} ${job.days === 1 ? 'day' : 'days'}`;
