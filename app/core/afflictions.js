/**
 * WHAT CLINGS TO A HERO: a sickness, a slow poison, a curse, a bite, a wooden
 * leg, too much ale, oil on a blade. Only the DM's screens load this file, and
 * app/modes/dm/afflictions.js is what they show.
 *
 * A THING is what somebody can have:
 *
 *   { id, rule, name, says, cure, own, start, asks: 'ability'|'number',
 *     save: { ability, dc }, every: 'day'|'long'|'press', press: "One more cup",
 *     passes, worse, free, ebb: { at: 'day'|'long', by }, time, good, hit,
 *     steps: [{ says, rules, quiet }] }
 *
 *   steps    from mild to bad. A `quiet` one is known to the DM alone
 *   every    when the save is due: each new day, each long rest, or when the DM presses `press`
 *   passes   so many made saves in a row take it one step back. 0: a made save only keeps it from getting worse
 *   worse    false: a failed save makes it no worse
 *   free     so many presses in a day ask for no save
 *   ebb      it eases by itself, so many steps, with no save
 *   hit      what the one hit with a coated weapon does to whoever is hit
 *
 * The app's own are app/data/afflictions.json. The DM's own (`things`), and who
 * has what (`ill`), are in their record `rules-dm`. No player is sent either.
 *
 *   ill: [{ id, thing, hero, step, good, day, at, act, n, doses: { day, n }, asked }]
 *     thing  a copy, so that it stays what it was when the app's own is changed
 *     step   0 is nothing yet, 1 the first of `steps`
 *     day, at  up to where days and rests were counted: `at` is the time of a rest's line in the Story
 *     act    the effect that belongs to this step, by its id
 *     n      goes up with each change, so two screens never move it twice for one press
 *
 * WHAT THE PLAYER HAS is an effect with the name of the thing and the words of
 * its step, laid and taken off by the server's own door. The sheet is the
 * truth: owes() compares, and what is not as it should be is done again.
 */

import { db, changeRecord } from './db.js';
import { heardOwnRules } from './campaign.js';
import { newAct } from './hand.js';
import { useSlot, pactLeft } from './engine.js';

export const THING_FILE = 'afflictions.json';
export const STEPS_MOST = 6;
const list = (x) => (Array.isArray(x) ? x : []);
const LONG = { str: 'Strength', dex: 'Dexterity', con: 'Constitution', int: 'Intelligence', wis: 'Wisdom', cha: 'Charisma' };
export const abilityName = (a) => LONG[a] || '';

/** What somebody can have by one rule: the app's, and then the DM's own. */
export const thingsOf = (file, dm, rule) => [...list(file?.things), ...list(dm?.things).map((t) => ({ ...t, own: true }))]
  .filter((t) => t?.rule === rule && list(t.steps).length);

export const illOf = (dm) => list(dm?.ill).filter((x) => x?.thing && list(x.thing.steps).length);
export const stepOf = (ill) => ill.thing.steps[ill.step - 1] || null;
export const topOf = (ill) => ill.thing.steps.length;

/* ------------------------------------------------------------------ */
/* when something is due                                               */
/* ------------------------------------------------------------------ */

/** How many days, or long rests of this hero, came since it was looked at last. `nights`: the times of their rests in the Story. */
const since = (ill, at, { day, nights }) => (at === 'day' ? Math.max(0, day - ill.day) : at === 'long' ? list(nights).filter((t) => t > ill.at).length : 0);

/** What waits for the DM: { does: 'save'|'ebb', n, at }, or null. A step of 0 has nothing to save against. */
export function dueOf(ill, now) {
  const { save, every, ebb } = ill.thing;
  if (save && ill.asked) return { does: 'save', n: 1, at: 'press' };
  if (!ill.step && !ebb) return null;
  if (save && ill.step) { const n = since(ill, every, now); if (n) return { does: 'save', n, at: every }; }
  if (ebb) { const n = since(ill, ebb.at, now); if (n) return { does: 'ebb', n, at: ebb.at }; }
  return null;
}

/** One day or rest is dealt with, or all of them. The place moves on, and what came later is still due. */
function counted(ill, at, now, all) {
  const out = { ...ill };
  if (at === 'press') delete out.asked;
  if (at === 'day') out.day = all ? now.day : ill.day + 1;
  if (at === 'long') { const left = list(now.nights).filter((t) => t > ill.at).sort(); out.at = (all ? left.at(-1) : left[0]) ?? ill.at; }
  return out;
}

/* ------------------------------------------------------------------ */
/* what comes of it                                                    */
/* ------------------------------------------------------------------ */

/** On another step, or null when it is over. */
const onStep = (ill, step) => (step < 1 ? null : { ...ill, step: Math.min(topOf(ill), step), good: 0 });

/**
 * What it is after `what`: 'made' or 'failed' a save, 'ebb', 'better', 'worse'
 * by the DM's hand, 'press' for one more cup, 'right' to lay the same step again, 'over'. Null: it is gone.
 */
export function after(ill, what, now, { free = ill.thing.free || 0 } = {}) {
  const due = dueOf(ill, now);
  const { passes = 1, worse, ebb } = ill.thing;
  if (what === 'over') return null;
  if (what === 'right') return ill;
  if (what === 'better') return onStep(ill, ill.step - 1);
  if (what === 'worse') return onStep(ill, ill.step + 1);
  if (what === 'press') {
    const n = (ill.doses?.day === now.day ? ill.doses.n : 0) + 1;
    return { ...ill, doses: { day: now.day, n }, ...(n > free ? { asked: true } : {}) };
  }
  if (what === 'ebb') return due?.does === 'ebb' ? onStep(counted(ill, due.at, now, true), ill.step - ebb.by * due.n) : ill;
  if (due?.does !== 'save') return ill;
  const next = counted(ill, due.at, now);
  if (what === 'failed') return worse === false ? { ...next, good: 0 } : onStep(next, ill.step + 1);
  const good = (ill.good || 0) + 1;
  return passes && good >= passes ? onStep(next, ill.step - 1) : { ...next, good };
}

/* ------------------------------------------------------------------ */
/* what the hero has of it                                             */
/* ------------------------------------------------------------------ */

const fill = (text, { ability, number } = {}) => String(text).replaceAll('{Ability}', abilityName(ability)).replaceAll('{N}', String(number ?? ''));

/** A thing as one hero has it: the ability or the number it asks for, and the parts of their most hit points as numbers. */
export function madeFor(thing, { ability = null, number = null, most = 0 } = {}) {
  const { own, ...plain } = thing;
  const says = (t) => fill(t, { ability, number });
  return { ...plain, steps: thing.steps.map((s) => ({ ...s, says: says(s.says),
    ...(s.rules ? { rules: s.rules.map((r) => (r.part ? { type: r.type, value: Math.max(1, Math.floor(most * r.part)) } : r.on ? { ...r, on: says(r.on) } : r)) } : {}) })) };
}

/** The effect of the step it stands on, as the DM's own ones are: { own, time }. Null where there is none, or the player is not to know. */
export function effectOf(ill) {
  const step = stepOf(ill);
  if (!step || step.quiet) return null;
  return { own: { name: ill.thing.name, says: step.says, rules: step.rules || [], ...(ill.thing.good ? {} : { harm: true }) }, time: ill.thing.time || {} };
}

const keyOf = (name) => `own:${name.trim().toLowerCase()}`;
/** What is on the sheet of this thing. */
const onSheet = (ill, hero) => list(hero?.effects).filter((e) => e?.key === keyOf(ill.thing.name) && !e.over);

/** Is this the effect of that act? The server's door puts a place behind it: "a-1-0". */
const ofAct = (e, act) => e.id === act || String(e.id).startsWith(`${act}-`);
/** What the sheet still wants: { off: [ids], lay }, or null when it is as it should be. A time that ran out is owed to nobody. */
export function owes(ill, hero) {
  const lay = effectOf(ill);
  const has = onSheet(ill, hero);
  const off = has.filter((e) => !lay || !ofAct(e, ill.act)).map((e) => e.id);
  const missing = lay && !has.some((e) => ofAct(e, ill.act)) && !(ill.thing.time && ill.laid);
  return off.length || missing ? { off, lay: missing ? lay : null } : null;
}
/** One with a time of its own that ran out, or was taken off. */
export const ranOut = (ill, hero) => Boolean(ill.thing.time && ill.laid && !onSheet(ill, hero).length);

/* ------------------------------------------------------------------ */
/* what is kept                                                        */
/* ------------------------------------------------------------------ */

async function change(campaign, fn) {
  const base = await db.get('rules-dm', campaign.id) || (await db.add('rules-dm', { id: campaign.id })).record;
  const dm = await changeRecord('rules-dm', base, fn);
  await heardOwnRules(dm);
  return dm;
}
const letters = () => [...crypto.getRandomValues(new Uint8Array(10))].map((b) => (b % 36).toString(36)).join('');

/** Somebody has it from now on. Resolves to its record, or null: they have it already. */
export async function giveThing(campaign, thing, hero, now) {
  let made = null;
  await change(campaign, (r) => {
    made = null;
    if (illOf(r).some((x) => x.hero === hero.id && keyOf(x.thing.name) === keyOf(thing.name))) return r;
    made = { id: `ill-${letters()}`, thing, hero: hero.id, step: Math.min(thing.steps.length, thing.start ?? 1), good: 0, day: now.day, at: [...list(now.nights)].sort().at(-1) || '', act: newAct(), n: 0 };
    r.ill = [...list(r.ill), made];
    return r;
  });
  return made;
}

/**
 * Do `what` to it: { was, now }, `now` null when it is over. It is worked out
 * on the record as it is saved. When another screen moved it since `ill` was
 * drawn, nothing is done and `late` says so.
 */
export async function moveThing(campaign, ill, what, now, how = {}) {
  let out = null;
  await change(campaign, (r) => {
    const was = illOf(r).find((x) => x.id === ill.id);
    if (!was || was.n !== ill.n) { out = { was: was || ill, now: was || null, late: true }; return r; }
    const next = after(was, what, now, how);
    // An act counts once at the server's door, so what was taken off is laid again under a new one.
    const kept = next && { ...next, n: was.n + 1, act: next.step === was.step && what !== 'right' ? was.act : newAct() };
    if (kept && kept.act !== was.act) delete kept.laid;
    out = { was, now: kept };
    r.ill = list(r.ill).flatMap((x) => (x.id !== ill.id ? [x] : kept ? [kept] : []));
    return r;
  });
  return out;
}

/** The effect with a time of its own is on the sheet. When it is gone later, that is no mistake. */
export const wasLaid = (campaign, ill) => change(campaign, (r) => { r.ill = list(r.ill).map((x) => (x.id === ill.id && x.act === ill.act ? { ...x, laid: true } : x)); return r; });

/** Keep a thing of the DM's own, a new one or the same one changed. Who has it already keeps what they have. */
export const saveThing = (campaign, { id = `aff-${letters()}`, ...thing }) => change(campaign, (r) => {
  const one = { id, ...thing };
  const all = list(r.things);
  r.things = all.some((t) => t.id === id) ? all.map((t) => (t.id === id ? one : t)) : [...all, one];
  return r;
});
export const dropThing = (campaign, id) => change(campaign, (r) => { r.things = list(r.things).filter((t) => t.id !== id); return r; });

/* ------------------------------------------------------------------ */
/* the form                                                            */
/* ------------------------------------------------------------------ */

const rule = (type, more) => ({ type, ...more });
const worseOn = (on) => rule('advantage_rule', { mode: 'disadvantage', on });
/** What a step of the DM's own can do, for the form. */
export const DOES = [
  { id: '', says: 'Nothing the app counts', rules: [] },
  { id: 'checks', says: 'Checks 2 lower', rules: [rule('check_bonus', { value: -2 })] },
  { id: 'saves', says: 'Saves 2 lower', rules: [rule('save_bonus', { value: -2 })] },
  { id: 'attacks', says: 'Attack rolls 2 lower', rules: [rule('attack_bonus', { value: -2 })] },
  { id: 'body', says: 'Disadvantage on Strength and Dexterity checks', rules: [worseOn('Strength and Dexterity checks')] },
  { id: 'mind', says: 'Disadvantage on Intelligence and Wisdom checks', rules: [worseOn('Intelligence and Wisdom checks')] },
  { id: 'all', says: 'Disadvantage on every d20 roll', rules: [worseOn('D20 Tests')] },
  { id: 'slow', says: 'Speed 10 feet lower', rules: [rule('speed_bonus', { value: -10 })] },
  { id: 'hp10', says: 'Most hit points 10 lower', rules: [rule('hp_less', { value: 10 })] },
  { id: 'hp20', says: 'Most hit points 20 lower', rules: [rule('hp_less', { value: 20 })] },
  ...['Poisoned', 'Blinded', 'Deafened', 'Frightened', 'Paralyzed', 'Unconscious', 'Petrified'].map((c) => ({ id: c, says: c, rules: [rule('condition', { condition: c })] })),
];
/** Which of them these rules are, or null: it is something the form cannot show. */
export const doesOf = (rules) => DOES.find((d) => JSON.stringify(d.rules) === JSON.stringify(rules || []))?.id ?? null;

/** What the form holds, as a thing, or { wrong } in words. */
export function thingFrom(d) {
  const steps = d.steps.filter((s) => s.says.trim());
  const dc = Number(d.dc);
  if (!d.name.trim()) return { wrong: 'Give it a name.' };
  if (!steps.length) return { wrong: 'Say at least one step.' };
  if (d.ability && !(Number.isInteger(dc) && dc >= 1 && dc <= 30)) return { wrong: 'The DC is a number from 1 to 30.' };
  return { thing: { rule: d.rule, name: d.name.trim().slice(0, 60), says: d.says.trim().slice(0, 300), cure: d.cure.trim().slice(0, 300),
    ...(d.ability ? { save: { ability: d.ability, dc }, every: d.every, passes: Number(d.passes), ...(d.every === 'press' ? { press: 'It is time for a save' } : {}) } : {}),
    steps: steps.slice(0, STEPS_MOST).map((s) => ({ says: s.says.trim().slice(0, 300), ...(s.quiet ? { quiet: true } : {}),
      ...((rules) => (rules.length ? { rules } : {}))(s.does === null ? s.rules || [] : DOES.find((x) => x.id === s.does)?.rules || []) })) } };
}

/** The other way round. `copy`: as a new one of the DM's own. */
export const formOf = (t, copy = false) => ({ rule: t.rule, ...(copy ? {} : { id: t.id }), name: t.name, says: t.says || '', cure: t.cure || '', ability: t.save?.ability || '', dc: String(t.save?.dc ?? 12),
  every: t.every || 'day', passes: String(t.passes ?? 2), steps: t.steps.map((s) => ({ says: s.says, quiet: Boolean(s.quiet), does: doesOf(s.rules), rules: s.rules })) });

/* ------------------------------------------------------------------ */
/* harm that empties a spell slot                                      */
/* ------------------------------------------------------------------ */

/**
 * One slot of this hero gone, the highest or the lowest that is left, or a Hit
 * Die where there is none: { hero, what }. Null: there is nothing to take.
 */
export function drainedOf(hero, d, { which = 'high', die = true } = {}) {
  const sc = d.spellcasting;
  const plain = list(sc?.slots).map((n, i) => ({ level: i + 1, pact: false, left: (n || 0) - (hero.slotState?.[i + 1] || 0) }));
  const left = [...plain, ...(sc?.pact ? [{ level: sc.pact.lvl, pact: true, left: pactLeft(sc) }] : [])].filter((x) => x.left > 0).sort((a, b) => a.level - b.level);
  const one = which === 'low' ? left[0] : left.at(-1);
  if (one) {
    const { slotState, pactUsed } = useSlot(hero, d, one.level, { pact: one.pact });
    return { hero: { ...hero, ...(slotState ? { slotState } : { pactUsed }) }, what: `level ${one.level} ${one.pact ? 'pact ' : ''}spell slot` };
  }
  const pool = die ? list(d.hitDice?.pools).filter((p) => p.die && p.left > 0).sort((a, b) => b.die - a.die)[0] : null;
  if (!pool) return null;
  return { hero: { ...hero, hitDice: { ...hero.hitDice, remaining: d.hitDice.pools.reduce((n, p) => n + p.left, 0) - 1, spent: { ...hero.hitDice?.spent, [pool.class]: pool.max - pool.left + 1 } } }, what: `Hit Die (d${pool.die})` };
}
