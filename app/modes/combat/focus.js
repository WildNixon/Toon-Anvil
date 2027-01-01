/**
 * The saves for a spell somebody concentrates on, and how the last one ended:
 * on Play, in solo Combat and in the DM's fight, with the same words.
 *
 * What is owed is on the hero, so every screen of theirs shows it and any of
 * them can answer. The rules are in core/engine.js. This file asks and tells.
 */

import { spellLink } from '../../ui/spell-links.js';
import { readRolls } from '../../core/tilts.js';
import { el, getState, sign, toast } from '../../core/store.js';
import { describe } from '../../core/events.js';
import { addedWords, makesIt, rollOwn } from '../../core/dice.js';
import { byFace } from '../../core/tablerules.js';
import { laidOn } from '../../core/laid.js';
import { asHolder } from '../../core/combatant.js';
import { endConcentration, savesDue, startConcentration } from '../../core/engine.js';

/* ---------- the answers: run on the record as it is when the save's turn
   comes, so of two people who answer at once only one ends anything, and only
   that one has a line to write ---------- */

/** Answer one save, by the app's roll or by what the table says. */
export function answerSave(who, id, { kept = false, roll = null, byFace: faces = false } = {}) {
  const due = savesDue(who);
  const one = due.find((x) => x.id === id);
  if (!one) return { hero: who, counted: false, events: [] };
  const holds = roll ? makesIt(roll, one.dc, faces) : kept;
  const rest = due.filter((x) => x !== one);
  const hero = { ...who, concentrationSaves: rest.length ? { on: who.concentration, due: rest } : null };
  const said = { counted: true, kept: holds, dc: one.dc };
  return holds ? { ...said, hero, events: [] }
    : { ...said, ...endConcentration(hero, 'save', { dc: one.dc, ...(roll ? { roll: roll.total } : {}) }) };
}

/** It did not end after all. Saves that were still open are open again. */
export function takeBack(who, id) {
  const last = who.concentrationLast;
  const clock = who.concentrationClock;
  if (who.concentration || !last || last.id !== id) return { hero: who, counted: false, events: [] };
  return { counted: true, events: [{ type: 'concentration_back', payload: { spell: last.on } }],
    hero: { ...who, concentration: last.on, concentrationId: last.held || null, concentrationLast: null,
      concentrationSaves: last.due?.length ? { on: last.on, due: last.due } : null,
      // Extended: its time once more, from now, for all who had it to the end. core/giving.js counts it.
      ...(last.why === 'time' && last.held ? { concentrationClock: { id: last.held, name: last.on,
        ...(clock?.id === last.held ? { ...(clock.level ? { level: clock.level } : {}), longer: { ...Object.fromEntries(
          ['time', 'ends', 'left', 'day'].filter((k) => k in clock).map((k) => [k, clock[k]])), n: (clock.longer?.n || 0) + 1 } } : {}) } } : {}) } };
}

/** The DM typed what it is now. Nothing is: they let it go. */
export const byHand = (what) => (who) => {
  const spell = what.trim();
  if (spell === (who.concentration || '')) return { hero: who, events: [] };
  return spell ? startConcentration(who, spell, 'changed') : endConcentration(who, 'let go');
};

/** Does something they have give advantage on this save? A Constitution save is a save, and this is one. */
const speaks = (list) => (list || []).some((a) => !a.when
  && readRolls(a.on)?.some((k) => k === 'save' || k === 'save:con' || k === 'concentration'));
export const concentrationEdge = (d) => speaks((d.advantages || []).filter((a) => a.mode !== 'disadvantage'));

/* ---------- the screens ---------- */

const rolls = (own) => ({ ...own, roll: (mode) => rollOwn(own, mode) });
/** How a hero's save is rolled: { mod, advantage, disadvantage, dice, roll(mode) }. */
export const saveOf = (d) => rolls({ mod: d.saves.con.mod, advantage: concentrationEdge(d),
  disadvantage: Boolean(d.saves.con.disadvantage) || speaks(d.disadvantages), dice: d.concentrationDice });

/**
 * A foe's, with what lies on it (`laid` is {effects, conditions}), or null for
 * one typed in by hand: nobody knows its Constitution.
 */
export const plainSave = (mod, laid) => (Number.isFinite(mod) ? rolls(laidOn(mod, laid, 'save', 'save:con', 'concentration')) : null);

const leaning = (s) => (Boolean(s.advantage) === Boolean(s.disadvantage) ? '' : `, with ${s.advantage ? 'advantage' : 'disadvantage'}`);

/**
 * A thumb that bounces is one tap. What it would hit the second time is another
 * button: the one that takes the first tap back.
 */
const BOUNCE_MS = 450;
const lastTap = new Map();
const busy = new Set();
async function once(key, fn) {
  if (busy.has(key) || performance.now() - (lastTap.get(key) ?? -BOUNCE_MS) < BOUNCE_MS) return;
  busy.add(key);
  lastTap.set(key, performance.now());
  try { await fn(); } finally {
    busy.delete(key);
    lastTap.set(key, performance.now());
    // The button that was pressed is gone. By keyboard, go on from its place.
    if (document.activeElement === document.body) {
      // The last one: a sheet lies over the page that has the same note, and the keys belong to the sheet.
      [...document.querySelectorAll(`[data-focus-note="${CSS.escape(key)}"]`)].at(-1)?.querySelector('button')?.focus({ preventScroll: true });
    }
  }
}

const read = new Set();     // what the DM has read here and the player may not have

/**
 * The note, or null when there is nothing to say. `held` is a hero, or a row
 * as asHolder() gives it. `act(kind, id, roll)` does what a button says.
 */
export function focusNote({ key, name, held, save, up, act, named = false }) {
  const spell = held.concentration;
  const last = held.concentrationLast;
  const press = (kind, id, words, { ghost = true, roll = null } = {}) => el('button', {
    type: 'button', class: `act${ghost ? ' ghost' : ''}${named ? ' small' : ''}`,
    'aria-label': named ? `${words}: ${name}` : null,
    onClick: () => once(key, () => act(kind, id, roll)),
  }, words);
  const box = el('div', { class: 'focus-note', 'data-focus-note': key, role: 'group',
    'aria-label': `Concentration${named ? ` of ${name}` : ''}` });

  if (!spell) {
    if (!last || read.has(last.id)) return null;
    box.append(el('p', {}, `${describe('concentration_broken', { ...last, spell: last.on })}.`),
      el('div', { class: 'btnrow' },
        // A spell whose minute is over is cast again, not kept, but for a sorcerer's Extended Spell.
        up ? press('back', last.id, last.why === 'time' ? 'It was extended' : named ? 'They still have it' : 'I still have it') : null,
        press('ok', last.id, 'OK')));
    return box;
  }

  const due = savesDue(held);
  const letGo = press('let go', spell, 'Let it go');
  // In a list the name and the spell stand in the line already.
  const short = named && due.length > 0;
  if (!short) {
    box.append(el('div', { class: 'btnrow' },
      el('p', {}, 'Concentrating on ', spellLink(spell, key)), letGo));
  }
  if (due.length) {
    box.classList.add('is-due');
    const dcs = due.map((x) => `DC ${x.dc}`);
    box.prepend(el('p', { class: 'focus-ask' }, due.length > 1
      ? `${due.length} Constitution saves to keep ${spell}, one for each hit: ${dcs.join(', then ')}`
      : `${dcs[0]} Constitution save to keep ${spell}`),
    el('div', { class: 'btnrow' },
      save ? press('roll', due[0].id, `Roll it ${sign(save.mod)}${leaning(save)}`,
        { ghost: false, roll: save.roll }) : null,
      press('kept', due[0].id, named ? 'Kept it' : 'I kept it'),
      press('lost', due[0].id, named ? 'Lost it' : 'I lost it'), short ? letGo : null));
  }
  return box;
}

/**
 * The note in a list of fighters. `d` is the hero's sheet, when the row stands
 * for one, and `laid` what lies on it when there is none; `more` goes to respond().
 */
export const rowNote = (c, d, { laid, ...more }, done, failed) => focusNote({ key: c.id, name: c.name, named: true,
  held: asHolder(c), up: c.hp > 0, save: d ? saveOf(d) : plainSave(c.conSave, laid),
  act: (kind, id, roll) => respond(kind, id, { name: c.name, roll, ...more }).then(done, failed) });

/**
 * For offerDice(): a save that was lost, and the die somebody may still add.
 * `out` is what respond() answered; what ended comes back when it reaches the DC.
 */
export const saveAfterAll = (out, change) => async (total, roll = out.rolled) => {
  if (!makesIt({ ...roll, total }, out.dc, byFace(getState().tableRules, 'save'))) return true;
  const back = await change((who) => takeBack(who, out.hero.concentrationLast?.id)).catch(() => null);
  if (!back) return false;
  toast(back.counted ? `${out.spell} holds after all: ${total} against DC ${out.dc}` : 'That was already settled', back.counted ? 'ok' : 'info');
  return true;
};

const undone = (who) => ({ hero: who, counted: false, events: [] });

/**
 * Do what a button says. `change(work)` saves it: it runs `work` on whoever
 * they are when the save's turn comes, writes the lines it brings, and
 * resolves to what `work` returned. `mode()` says what is armed for the next roll.
 * A roll is only told once it is saved, and only to whoever got there first.
 */
export async function respond(kind, id, { name = null, roll = null, mode = () => ({}), hidesOnly = false, change }) {
  if (kind === 'ok' && hidesOnly) { read.add(id); return null; }
  const rolled = kind === 'roll' ? roll(mode()) : null;
  let spell = null;
  const out = await change((who) => {
    spell = who.concentration || who.concentrationLast?.on || null;
    if (kind === 'let go') return who.concentration === id ? { ...endConcentration(who, 'let go'), counted: true } : undone(who);
    if (kind === 'back') return takeBack(who, id);
    if (kind === 'ok') {
      return who.concentrationLast?.id === id
        ? { hero: { ...who, concentrationLast: null }, counted: true, events: [] } : { ...undone(who), counted: true };
    }
    return answerSave(who, id, { kept: kind === 'kept', roll: rolled, byFace: byFace(getState().tableRules, 'save') });
  });
  if (!out) return null;
  if (!out.counted) { toast('That was already settled', 'info'); return out; }
  const more = addedWords(rolled?.added);
  const against = rolled ? `: ${rolled.total} against DC ${out.dc}${more && `, with${more}`}` : '';
  if (kind === 'back') toast(`${name || 'You'} still ${name ? 'has' : 'have'} ${spell}`, 'ok');
  else if (out.kept) toast(`${name || 'You'} ${name ? 'keeps' : 'keep'} ${spell}${against}`, 'ok');
  else if (out.kept === false) toast(`${name || 'You'} ${name ? 'loses' : 'lose'} ${spell}${against}`, 'bad');
  return { ...out, spell, rolled };
}
