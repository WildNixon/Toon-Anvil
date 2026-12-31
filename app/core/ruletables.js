/**
 * A TABLE THAT A RULE IS ROLLED ON: what one is, a roll on it, a pile that
 * remembers what was drawn, and a table the DM writes. Only the DM's screens
 * load this file, and app/modes/dm/ruletables.js is what they show.
 *
 *   { id, rule, name, hint, pile, own, rows: [{ to, says, down, lay, hurt }] }
 *
 * A row counts from the one before it up to `to`, and the last `to` is the die.
 *   lay    an effect that can be given, as the DM's own ones are:
 *          { name, says, rules, harm, time }. A time may be a die: "1d4*60"
 *   hurt   { dice, type }: damage that can be landed
 *   down   what a card of a pile means when it comes upside down
 * NOTHING IS LAID BY A ROLL. It says what came, and the DM presses.
 *
 * The app's own are app/data/rule-tables.json. The DM's own, and what was drawn
 * from a pile, are in their record `rules-dm`: `tables` and `drawn: { id: [row] }`.
 * No player is sent either.
 */

import { roll } from './dice.js';
import { db, changeRecord } from './db.js';
import { dmRules, heardOwnRules } from './campaign.js';

export const TABLE_FILE = 'rule-tables.json';
export const ROWS_MOST = 100;
const list = (x) => (Array.isArray(x) ? x : []);

/** The tables of one rule: the app's, and then the DM's own. */
export const tablesOf = (file, dm, rule) => [...list(file?.tables), ...list(dm?.tables).map((t) => ({ ...t, own: true }))]
  .filter((t) => t?.rule === rule && list(t.rows).length);

export const dieOf = (table) => table.rows.at(-1).to;
/** "1", "2 to 4". */
export const spanSays = (table, i) => { const from = (table.rows[i - 1]?.to || 0) + 1; const { to } = table.rows[i]; return from === to ? String(to) : `${from} to ${to}`; };
export const rowAt = (table, n) => table.rows.findIndex((r) => n <= r.to);

/** How long it lasts, with its die rolled: { rounds } or { minutes } as a number, and any other time as it stands. */
export function timeOf(time = {}, rng = null) {
  const out = { ...time };
  for (const k of ['rounds', 'minutes']) {
    if (typeof out[k] !== 'string') continue;
    const [dice, times = 1] = out[k].split('*');
    out[k] = Math.max(1, roll(dice, { rng }).total * Number(times));
  }
  return out;
}

/** What a row does, with every die in it rolled once: { lay, hurt }, each null where it does none. */
export function doesOf(row, rng = null) {
  const lay = row.lay ? { ...row.lay, time: timeOf(row.lay.time, rng) } : null;
  return { lay, hurt: row.hurt ? { amount: Math.max(1, roll(row.hurt.dice, { rng }).total), type: row.hurt.type } : null };
}

/** One roll: { i, total, dice }. A table that is no pile is rolled anew each time. */
export function rollOn(table, rng) {
  const total = Math.floor(rng.float() * dieOf(table)) + 1;
  return { i: rowAt(table, total), total, dice: `1d${dieOf(table)}` };
}

/** Which cards are still in: their places in the table. */
export const stillIn = (table, drawn) => table.rows.map((_, i) => i).filter((i) => !list(drawn).includes(i));

/**
 * What the DM typed, as rows, or { wrong } in words. A line is "text", or
 * "1-3 text" with its numbers. " / " parts what a card of a pile means upside
 * down.
 */
export function rowsFrom(text, { pile = false } = {}) {
  const lines = String(text || '').split('\n').map((s) => s.trim()).filter(Boolean);
  if (lines.length < 2) return { wrong: 'Write at least two lines.' };
  if (lines.length > ROWS_MOST) return { wrong: `${ROWS_MOST} lines are the most.` };
  const split = lines.map((s) => /^(\d{1,3})(?:\s*(?:-|–|to)\s*(\d{1,3}))?\s*(?:[.:)|]\s*|\s+)(\S.*)$/.exec(s));
  // "3 wolves" and "12 bandits" are lines that begin with a number, and no table.
  let last = 0;
  const numbered = split.every((m) => { const ok = m && Number(m[1]) === last + 1 && Number(m[2] ?? m[1]) >= Number(m[1]); if (ok) last = Number(m[2] ?? m[1]); return ok; });
  if (!numbered && split.every((m) => m && (m[2] || /^\d+\s*[.:)|]/.test(m[0])))) return { wrong: 'The numbers of the lines must follow one another, from 1 on.' };
  const rows = lines.map((s, i) => {
    const words = numbered ? split[i][3] : s;
    const [up, ...down] = pile ? words.split(' / ') : [words];
    return { to: numbered ? Number(split[i][2] ?? split[i][1]) : i + 1, says: up.trim().slice(0, 600), ...(down.length ? { down: down.join(' / ').trim().slice(0, 600) } : {}) };
  });
  return { rows };
}

/** The other way round, for the form. */
export const textOf = (table) => {
  const plain = table.rows.every((r, i) => r.to === i + 1);
  return table.rows.map((r, i) => `${plain ? '' : `${spanSays(table, i).replace(' to ', '-')} `}${r.says}${r.down ? ` / ${r.down}` : ''}`).join('\n');
};

/* ---------- what is kept ---------- */

async function change(campaign, fn) {
  const base = await db.get('rules-dm', campaign.id) || (await db.add('rules-dm', { id: campaign.id })).record;
  const dm = await changeRecord('rules-dm', base, fn);
  await heardOwnRules(dm);
  return dm;
}

const letters = () => [...crypto.getRandomValues(new Uint8Array(10))].map((b) => (b % 36).toString(36)).join('');

/** Keep a table of the DM's own, a new one or the same one changed. What was drawn from it is back in it. */
export const saveTable = (campaign, { id = `tab-${letters()}`, rule, name, rows, pile = false }) => change(campaign, (r) => {
  const one = { id, rule, name, rows, ...(pile ? { pile: true } : {}) };
  const all = list(r.tables);
  r.tables = all.some((t) => t.id === id) ? all.map((t) => (t.id === id ? one : t)) : [...all, one];
  if (r.drawn) delete r.drawn[id];
  return r;
});

export const dropTable = (campaign, id) => change(campaign, (r) => {
  r.tables = list(r.tables).filter((t) => t.id !== id);
  if (r.drawn) delete r.drawn[id];
  return r;
});

export const shuffle = (campaign, id) => change(campaign, (r) => { if (r.drawn) delete r.drawn[id]; return r; });

/**
 * Draw a card that stays out: { i, total, dice }, or null when none is left.
 * The pile is looked at when the draw is saved, so two screens never draw the
 * same card.
 */
export async function drawFrom(campaign, table, rng) {
  const luck = rng.float();
  let got = null;
  await change(campaign, (r) => {
    const left = stillIn(table, r.drawn?.[table.id]);
    got = left.length ? left[Math.floor(luck * left.length)] : null;
    if (got !== null) r.drawn = { ...r.drawn, [table.id]: [...list(r.drawn?.[table.id]), got] };
    return r;
  });
  return got === null ? null : { i: got, total: got + 1, dice: `1d${table.rows.length}` };
}

export { dmRules };
