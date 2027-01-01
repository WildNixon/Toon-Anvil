/**
 * WHAT A PLACE CAN DO TO SOMEBODY: a fall, a trap, a bottle of poison, great
 * heat, a fright, a stone thrower. And what it offers: the moves of a tavern,
 * the steps into a device, a game of cards. Only the DM's screens load this
 * file, and app/modes/dm/dangers.js is what they show.
 *
 *   { id, rule, name, says, own, save: { ability, dc }, half, hit, hurt: [{ dice, type }],
 *     lay, tired, repeats, feet, climbs, breath, eases, thing, tiers, calls }
 *
 *   save    none: it happens to whoever is ticked. `half`: a made save takes half
 *   hit     it rolls to hit with this bonus, and holds that against Armor Class
 *   lay     an effect that can be given, as the DM's own ones are: { name, says, rules, harm, time }.
 *           A time may be a die: "4d6*60"
 *   tired   so many levels of Exhaustion. `eases`: the DM takes those back when it is over
 *   repeats in a fight the save comes again at the end of each of their turns
 *   feet    the dice are for each 10 feet. `made` and `failed` are its own words for the two buttons
 *   climbs  the DC is one higher for each hour
 *   tiers   [{ name, dc, hurt }]: how hard, by the level of the party
 *   calls   [{ says, ask, dc, once, asSave }]: checks to call. `once`: it works once a fight.
 *           `asSave`: its DC is that of the save, also at a higher tier
 *   thing   it is broken and not suffered: `things` in the file has the materials and the sizes
 *
 * NOTHING HAPPENS BY ITSELF: the DM presses. The app's own are
 * app/data/dangers.json. The DM's own are in their record `rules-dm`, as
 * `dangers`, and no player is sent either.
 */

import { roll } from './dice.js';
import { db, changeRecord } from './db.js';
import { heardOwnRules } from './campaign.js';
import { timeOf } from './ruletables.js';
import { title } from './feats.js';
import { ABILITY_NAMES, SKILLS } from './rules2024.js';

export const DANGER_FILE = 'dangers.json';
export const CALLS_MOST = 6;
const list = (x) => (Array.isArray(x) ? x : []);

/** What there is by one rule: the app's, and then the DM's own. */
export const dangersOf = (file, dm, rule) => [...list(file?.dangers), ...list(dm?.dangers).map((t) => ({ ...t, own: true }))].filter((t) => t?.rule === rule);

/** The danger as hard as it is here: the tier that was chosen, and the hour. */
export function hardAs(danger, { tier = 0, hour = 1 } = {}) {
  const t = danger.tiers?.[tier] || danger.tiers?.[0];
  const dc = (t?.dc ?? danger.save?.dc) + (danger.climbs ? Math.max(0, hour - 1) : 0);
  return { ...danger, ...(danger.save ? { save: { ...danger.save, dc } } : {}), ...(t?.hurt ? { hurt: t.hurt } : {}),
    ...(danger.calls ? { calls: danger.calls.map((c) => (c.asSave ? { ...c, dc } : c)) } : {}) };
}

/** The dice of a fall: one for each whole 10 feet, and no more than the table says. */
export const fallDice = (feet, most = 20) => Math.min(most, Math.max(0, Math.floor(feet / 10)));

/** What it does as dice in words: "2d10 bludgeoning and 1d6 fire". */
export const hurtSays = (hurt) => list(hurt).map((h) => `${h.dice} ${h.type}`).join(' and ');

/** It happens, once for everybody in it: { parts: [{ amount, type }], hit, lay } with every die rolled. `hit` is its roll to hit, { total, nat }. */
export function happens(danger, { feet = 0, most = 20, rng } = {}) {
  const dice = danger.feet ? fallDice(feet, most) : null;
  const parts = (danger.feet ? (dice ? [{ dice: `${dice}d6`, type: 'bludgeoning' }] : []) : list(danger.hurt))
    .map((h) => ({ type: h.type, amount: Math.max(0, roll(h.dice, { rng }).total) }));
  const nat = danger.hit === undefined ? null : rng.die(20);
  return { parts, hit: nat === null ? null : { nat, total: nat + danger.hit }, lay: danger.lay ? { ...danger.lay, time: timeOf(danger.lay.time, rng) } : null };
}
/** Half of it, for who made the save. Half of the sum, as the book rounds: each kind has its share. */
export function halfOf(parts) {
  let left = Math.floor(parts.reduce((n, p) => n + p.amount, 0) / 2);
  return parts.map((p, i) => { const amount = i === parts.length - 1 ? left : Math.min(left, Math.floor(p.amount / 2)); left -= amount; return { ...p, amount }; });
}
/** Does that roll hit them? */
export const strikes = (hit, ac) => hit.nat === 20 || (hit.nat !== 1 && hit.total >= ac);

/** How long they can hold their breath, in words: 1 minute and one more for each point of Constitution, and at least 30 seconds. */
export function breathSays(conMod) {
  const n = 1 + conMod;
  return n < 1 ? '30 seconds' : n === 1 ? '1 minute' : `${n} minutes`;
}

/** Something to break: { name, ac, hp }, or null. A huge one is a few large pieces. */
export function thingOf(file, { material, size, weak }) {
  const m = list(file?.things?.materials).find((x) => x.id === material);
  const s = list(file?.things?.sizes).find((x) => x.id === size);
  return m && s ? { name: `${s.name.split(':')[0]}, of ${m.name.toLowerCase()}`, ac: m.ac, hp: weak ? s.weak : s.tough } : null;
}
/** What is left after a blow. Poison and psychic damage do nothing, nor does a blow of less than its threshold. */
export const thingAfter = (thing, amount, type = '') => (['poison', 'psychic'].includes(type) || amount < (thing.least || 0) ? thing.hp : Math.max(0, thing.hp - amount));

/* ------------------------------------------------------------------ */
/* the DM's own                                                        */
/* ------------------------------------------------------------------ */

const letters = () => [...crypto.getRandomValues(new Uint8Array(10))].map((b) => (b % 36).toString(36)).join('');
async function change(campaign, fn) {
  const base = await db.get('rules-dm', campaign.id) || (await db.add('rules-dm', { id: campaign.id })).record;
  const dm = await changeRecord('rules-dm', base, fn);
  await heardOwnRules(dm);
  return dm;
}

export const saveDanger = (campaign, { id = `dgr-${letters()}`, ...danger }) => change(campaign, (r) => {
  const one = { id, ...danger };
  const all = list(r.dangers);
  r.dangers = all.some((t) => t.id === id) ? all.map((t) => (t.id === id ? one : t)) : [...all, one];
  return r;
});
export const dropDanger = (campaign, id) => change(campaign, (r) => { r.dangers = list(r.dangers).filter((t) => t.id !== id); return r; });

/** What a failure can leave on them, for the form. */
export const LEAVES = ['Prone', 'Poisoned', 'Frightened', 'Blinded', 'Deafened', 'Restrained', 'Grappled', 'Stunned', 'Paralyzed', 'Unconscious', 'Charmed'];
export const LASTS = [['', 'until you take it off'], ['turn', 'until the end of their next turn'], ['1', 'a minute'], ['60', 'an hour'], ['480', '8 hours'], ['1440', 'a day']];
/** What can be called in the form: a skill or a save. */
export const ASKS = [...Object.keys(SKILLS).map((s) => [`skill:${s}`, title(s)]), ...Object.keys(ABILITY_NAMES).map((a) => [`save:${a}`, `${ABILITY_NAMES[a]} save`])];
const askOf = (v) => { const [kind, name] = String(v).split(':'); return { [kind]: name }; };
const asked = (ask) => (ask.save ? `save:${ask.save}` : `skill:${ask.skill}`);
const DICE = /^([1-9]|[1-3]\d|40)d(4|6|8|10|12)$/;
const isDc = (v) => Number.isInteger(Number(v)) && Number(v) >= 1 && Number(v) <= 30;

/** An empty form for this rule. */
export const newForm = (rule) => ({ rule, name: '', says: '', ability: '', dc: '13', dice: '', type: 'bludgeoning', half: true, leaves: '', lasts: '', tired: '0', calls: [{ says: '', ask: 'skill:athletics', dc: '13' }] });

/** What the form holds, as a danger, or { wrong } in words. */
export function dangerFrom(d) {
  const dice = d.dice.trim().toLowerCase().replace(/^d/, '1d').replace(/\s/g, '');
  const calls = d.calls.filter((c) => c.says.trim());
  if (!d.name.trim()) return { wrong: 'Give it a name.' };
  if (d.ability && !isDc(d.dc)) return { wrong: 'The DC is a number from 1 to 30.' };
  if (dice && !DICE.test(dice)) return { wrong: 'Write the damage as dice, such as 2d6. Forty dice are the most.' };
  if (calls.some((c) => !isDc(c.dc))) return { wrong: 'The DC of a check is a number from 1 to 30.' };
  if (!dice && !d.leaves && !Number(d.tired) && !calls.length) return { wrong: 'Say what it does, or what they can try.' };
  const time = d.lasts === 'turn' ? { turn: 'end', of: 'bearer' } : d.lasts ? { minutes: Number(d.lasts) } : {};
  return { danger: { rule: d.rule, name: d.name.trim().slice(0, 60), says: d.says.trim().slice(0, 300),
    ...(d.ability ? { save: { ability: d.ability, dc: Number(d.dc) }, ...(d.half && dice ? { half: true } : {}) } : {}),
    ...(dice ? { hurt: [{ dice, type: d.type }] } : {}),
    ...(d.leaves ? { lay: { name: d.name.trim().slice(0, 60), says: `You are ${d.leaves}.`, rules: [{ type: 'condition', condition: d.leaves }], harm: true, time } } : {}),
    ...(Number(d.tired) ? { tired: Math.min(3, Number(d.tired)) } : {}),
    ...(calls.length ? { calls: calls.slice(0, CALLS_MOST).map((c) => ({ says: c.says.trim().slice(0, 120), ask: askOf(c.ask), dc: Number(c.dc) })) } : {}) } };
}

/** The other way round, for one that the form can say. `copy`: as a new one of the DM's own. */
export function formOf(t, copy = false) {
  const time = t.lay?.time || {};
  return { ...newForm(t.rule), ...(copy ? {} : { id: t.id }), name: t.name, says: t.says || '', ability: t.save?.ability || '', dc: String(t.save?.dc ?? 13), dice: t.hurt?.[0]?.dice || '', type: t.hurt?.[0]?.type || 'bludgeoning',
    half: Boolean(t.half), leaves: t.lay?.rules?.[0]?.condition || '', lasts: time.turn ? 'turn' : String(time.minutes || ''), tired: String(t.tired || 0),
    calls: t.calls?.length ? t.calls.map((c) => ({ says: c.says, ask: asked(c.ask), dc: String(c.dc) })) : newForm(t.rule).calls };
}
/** Can the form say all of it? */
export function plain(t) {
  if (t.feet || t.thing || t.breath || t.tiers || t.climbs || t.repeats || t.hit !== undefined || t.hurt?.length > 1 || t.calls?.some((c) => c.once || c.ask.tool)) return false;
  const { rules = [], time = {} } = t.lay || {};
  return !t.lay || (rules.length === 1 && LEAVES.includes(rules[0].condition) && (Boolean(time.turn) || LASTS.some(([v]) => v === String(time.minutes || ''))));
}
