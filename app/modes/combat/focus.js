/**
 * The saves for a spell somebody concentrates on, and how the last one ended:
 * on Play, in solo Combat and in the DM's fight, with the same words.
 *
 * What is owed is on the hero, so every screen of theirs shows it and any of
 * them can answer. The rules are in core/engine.js. This file asks and tells.
 */

import { el, sign, toast } from '../../core/store.js';
import { describe } from '../../core/events.js';
import { d20 } from '../../core/dice.js';
import {
  answerSave, concentrationEdge, endConcentration, rollConcentration, savesDue, takeBack,
} from '../../core/engine.js';

/** How a hero's save is rolled: { mod, advantage, roll(mode) }. */
export const saveOf = (d) => ({ mod: d.saves.con.mod, advantage: concentrationEdge(d),
  roll: (mode) => rollConcentration(d, mode) });

/** A foe's, or null for one typed in by hand: nobody knows its Constitution. */
export const plainSave = (mod) => (Number.isFinite(mod) ? { mod, advantage: false,
  roll: (mode = {}) => d20({ mod, ...mode }) } : null);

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
      document.querySelector(`[data-focus-note="${CSS.escape(key)}"] button`)?.focus({ preventScroll: true });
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
        up ? press('back', last.id, named ? 'They still have it' : 'I still have it') : null,
        press('ok', last.id, 'OK')));
    return box;
  }

  const due = savesDue(held);
  const letGo = press('let go', spell, 'Let it go');
  // In a list the name and the spell stand in the line already.
  const short = named && due.length > 0;
  if (!short) {
    box.append(el('div', { class: 'btnrow' },
      el('p', {}, 'Concentrating on ', el('strong', {}, String(spell))), letGo));
  }
  if (due.length) {
    box.classList.add('is-due');
    const dcs = due.map((x) => `DC ${x.dc}`);
    box.prepend(el('p', { class: 'focus-ask' }, due.length > 1
      ? `${due.length} Constitution saves to keep ${spell}, one for each hit: ${dcs.join(', then ')}`
      : `${dcs[0]} Constitution save to keep ${spell}`),
    el('div', { class: 'btnrow' },
      save ? press('roll', due[0].id, `Roll it ${sign(save.mod)}${save.advantage ? ', with advantage' : ''}`,
        { ghost: false, roll: save.roll }) : null,
      press('kept', due[0].id, named ? 'Kept it' : 'I kept it'),
      press('lost', due[0].id, named ? 'Lost it' : 'I lost it'), short ? letGo : null));
  }
  return box;
}

const undone = (who) => ({ hero: who, counted: false, events: [] });

/**
 * Do what a button says. `change(work)` saves it: it runs `work` on whoever
 * they are when the save's turn comes, writes the lines it brings, and
 * resolves to what `work` returned. `mode` is what is armed for the next roll.
 * A roll is only told once it is saved, and only to whoever got there first.
 */
export async function respond(kind, id, { name = null, roll = null, mode = {}, hidesOnly = false, change }) {
  if (kind === 'ok' && hidesOnly) { read.add(id); return null; }
  const rolled = kind === 'roll' ? roll(mode) : null;
  let spell = null;
  const out = await change((who) => {
    spell = who.concentration || who.concentrationLast?.on || null;
    if (kind === 'let go') return who.concentration === id ? { ...endConcentration(who, 'let go'), counted: true } : undone(who);
    if (kind === 'back') return takeBack(who, id);
    if (kind === 'ok') {
      return who.concentrationLast?.id === id
        ? { hero: { ...who, concentrationLast: null }, counted: true, events: [] } : { ...undone(who), counted: true };
    }
    return answerSave(who, id, { kept: kind === 'kept', roll: rolled });
  });
  if (!out) return null;
  if (!out.counted) { toast('That was already settled', 'info'); return out; }
  const against = rolled ? `: ${rolled.total} against DC ${out.dc}` : '';
  if (kind === 'back') toast(`${name || 'You'} still ${name ? 'has' : 'have'} ${spell}`, 'ok');
  else if (out.kept) toast(`${name || 'You'} ${name ? 'keeps' : 'keep'} ${spell}${against}`, 'ok');
  else if (out.kept === false) toast(`${name || 'You'} ${name ? 'loses' : 'lose'} ${spell}${against}`, 'bad');
  return { ...out, spell, rolled };
}
