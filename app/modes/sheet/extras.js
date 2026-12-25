/**
 * The boxes for the extra dice, and the attack that takes them: on Play, in
 * the bar for your turn, and in solo Combat. What is ticked on one is ticked
 * on the others, like the roll mode beside it.
 *
 * A box says what it needs and leaves the judging to the table: the app does
 * not know who stands beside whom.
 */

import { el, getState, inTurn, toast } from '../../core/store.js';
import { logAfter } from '../../core/events.js';
import * as acts from '../../core/heroacts.js';
import { SMITE, smites } from '../../core/spellcast.js';
import { castEvent } from '../../core/casting.js';
import { saveWorked } from '../../app.js';
import { askFirst, payCast } from './agree.js';
import { armed, takeRollMode } from './rollmode.js';

const SMITING = 'smite';
let ticked = new Set();
let smiteWith = null;       // the key of the slot picked for it
let whose = null;

/**
 * A thumb that bounces is one tap, not two slots. `secondTap` is true for a tap
 * on the same thing within half a second, or while the first is being saved.
 */
const BOUNCE_MS = 450;
const lastTap = new Map();
const saving = new Set();
export function secondTap(what) {
  const now = performance.now();
  if (saving.has(what) || now - (lastTap.get(what) ?? -BOUNCE_MS) < BOUNCE_MS) return true;
  lastTap.set(what, now);
  return false;
}
/** Something was asked and answered since: the next tap is a new one. */
export const newTap = (what) => lastTap.delete(what);
/** It is done only now: a thumb that is still bouncing is no new tap. */
export const tapped = (what) => lastTap.set(what, performance.now());
/** Tapped again, later than a bounce, while the first is on its way. */
export const stillBusy = (what) => saving.has(what) && performance.now() - (lastTap.get(what) ?? 0) >= BOUNCE_MS;
/** Run `fn` with every other tap on `what` turned away until it is done. */
export async function oneAtATime(what, fn) {
  if (saving.has(what)) return null;
  saving.add(what);
  try { return await fn(); } finally { saving.delete(what); }
}

/** Another hero in hand starts with nothing ticked. */
function own(d) {
  if (whose !== d.id) { whose = d.id; ticked = new Set(); smiteWith = null; }
}

const melee = (atk) => atk.melee || atk.kind === 'unarmed';

/** What goes with this attack as the boxes stand now. */
function chosen(atk, d) {
  own(d);
  const extras = acts.extrasFor(d).filter((x) => (x.always || ticked.has(x.key)) && x.fits(atk));
  const ways = ticked.has(SMITING) && melee(atk) ? smites(d) : null;
  const smite = ways?.length ? ways.find((w) => w.key === smiteWith) || ways[0] : null;
  return { extras: smite ? [...extras, { ...smite, key: SMITING, name: SMITE.name, type: 'radiant', once: true }]
    : extras, smite };
}

/** " + 3d6 + 2d8" for beside the weapon's own dice, or nothing. */
export const addedDice = (atk, d) => chosen(atk, d).extras.map((x) => ` + ${x.dice}`).join('');

/** One box. `hint` says what it needs. */
function box({ name, dice, hint, on, off = false, more = null, onTick }) {
  return el('div', { class: `extra${on ? ' is-on' : ''}` },
    el('label', {}, el('input', { type: 'checkbox', checked: on, disabled: off, 'aria-label': name,
      onChange: (e) => onTick(e.target.checked) }),
    el('span', {}, el('strong', {}, name), dice ? ` ${dice}` : '', el('small', {}, hint))), more);
}

/** The boxes this hero has, or null. `redraw` draws the screen they are on. */
export function extrasBar(d, redraw) {
  own(d);
  const flip = (key) => (on) => { if (on) ticked.add(key); else ticked.delete(key); redraw(); };
  const boxes = acts.extrasFor(d).map((x) => (x.always
    ? el('p', { class: 'fine' }, `${x.name} ${x.dice}: added for you ${x.when}`)
    : box({ name: x.name, dice: x.dice, hint: x.when, on: ticked.has(x.key), onTick: flip(x.key) })));

  const ways = smites(d);
  if (ways) {
    const on = ticked.has(SMITING) && ways.length > 0;
    const now = ways.find((w) => w.key === smiteWith) || ways[0];
    const pick = on && ways.length > 1 ? el('select', { 'aria-label': 'Slot for Divine Smite',
      onChange: (e) => { smiteWith = e.target.value; redraw(); } },
    ways.map((w) => el('option', { value: w.key, selected: w === now },
      `${w.key === 'free' ? 'Free' : `Level ${w.level} slot`}: ${w.dice}`))) : null;
    boxes.push(box({ name: SMITE.name, dice: now?.dice, on, off: !ways.length, more: pick, onTick: flip(SMITING),
      hint: ways.length ? 'after a melee hit, as your bonus action. Rolling with it spends the slot. To wait for the hit, cast it from Spells'
        : 'no slot left' }));
  }

  const rage = d.toggles.find((t) => t.key === 'rage');
  if (rage) {
    const on = (d.toggleState.rage ?? rage.default) === 'raging';
    const left = d.resources.find((r) => r.name === 'Rage')?.current ?? 0;
    boxes.unshift(box({ name: 'Rage', on, off: !on && (Boolean(rage.blocked) || left < 1),
      hint: rage.blocked || (on ? 'the bonus is in your Strength attacks already' : left ? `spends 1 of the ${left} left` : 'none left'),
      onTick: async (want) => {
        if (!secondTap('rage')) await oneAtATime('rage', () => stand('rage', want ? 'raging' : 'calm'));
        redraw();
      } }));
  }
  return boxes.length ? el('div', { class: 'extras', role: 'group', 'aria-label': 'Extra dice' }, boxes) : null;
}

/**
 * Under a roll just made, {kind, label, total, settle}: the dice they may still
 * add, once. `settle` puts right what hung on the total; null when no die can.
 */
export function offerDice(card, roll, redraw, { character, derived } = getState()) {
  if (!derived?.offers?.length || roll.settle === null) return;
  import('../../ui/components/effects.js').then(async (m) => { await m.ready(); m.offerOn(card, roll, character, derived, redraw); }).catch(() => {});
}

/**
 * For offerDice(): what a die does to a death save that is counted already.
 * Null for one that no die changes: a 1, a 20 and a success stay what they are.
 * `change(edit)` saves the hero, and answers nothing when that was refused.
 */
export const deathAfterAll = (res, change, whose = {}) => (res.outcome !== 'failure' ? null : async (total) => {
  if (total < 10) { toast('It stays a failure', 'bad'); return true; }
  let counted = false;
  if (!await change((hero) => { const out = acts.turnDeathSave(hero); counted = out.counted; return out.hero; })) return false;
  if (counted) await logAfter('journal', { text: `The death save is a success after all, with ${total}` }, whose);
  toast(counted ? 'That makes it a success' : 'There is nothing to save from any more', 'ok');
  return true;
});

/** Change a stance, and pay for it. False when it was refused. */
export async function stand(key, value) {
  let res;
  const saved = await saveWorked((c, d) => {
    res = acts.setStance(c, d, key, value);
    if (res.error) throw new Error(res.error);
    Object.assign(c, res.patch);
  });
  if (!saved) return false;
  for (const ev of res.events) await logAfter(ev.type, ev.payload);
  return true;
}

/** The smite as the book has it, for what a casting asks. */
const smiteSpell = () => (getState().compendium?.spells || []).find((s) => s.name === SMITE.name)
  || { ...SMITE, id: 'divine-smite', castingTime: 'Bonus Action' };

/**
 * Roll an attack with whatever is ticked. Null when a smite could not be paid
 * for, or was called off: then nothing was rolled as far as anybody knows.
 *
 * What the smite asks is asked before the dice fall, because a roll that is on
 * the screen is played. They fall before the slot is spent, because a natural
 * 1 is a miss and a miss smites nobody.
 */
export async function swing(atk, d) {
  const what = atk.key || atk.id || atk.name;
  if (paidFor === what && performance.now() - paidLast < BOUNCE_MS) return null;
  return swings(() => swingNow(atk, d, what), what);
}
/** Another weapon while the first is being paid for is the next attack. */
const swings = inTurn();

/** When a smite was last paid for: a bounce after it is no second attack. */
let paidLast = 0;
let paidFor = null;

async function swingNow(atk, d, what) {
  const { extras, smite } = chosen(atk, d);
  const spell = smite && smiteSpell();
  const yes = smite && await askFirst(spell, smite.how);
  if (smite && !yes) return null;
  const res = acts.rollAttack(atk, d, { advantage: armed() === 'adv', disadvantage: armed() === 'dis',
    extraDamage: acts.asDamage(atk, extras) });
  if (smite && !res.fumble) {
    const paid = await payCast(spell, smite.how, undefined, yes);
    if (!paid) return null;
    paidLast = performance.now();
    paidFor = what;
    const line = castEvent(paid.hero, spell, paid, { res: null, ask: null });
    await logAfter(line.type, line.payload, { characterId: line.characterId });
  }
  takeRollMode();
  // Said, not refused: the DM may have ended it a moment ago.
  if (d.condition.idle.length) toast(`${d.condition.idle[0]}: by the rules you can take no action`, 'warn');
  const used = res.fumble ? [] : extras.filter((x) => x.once);
  for (const x of used) ticked.delete(x.key);
  if (res.fumble && smite) toast('A miss, so no slot was spent on the smite', 'info');
  return { ...res, usedUp: used.length > 0 };
}
