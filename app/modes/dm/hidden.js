/**
 * A hero who is hidden, on the DM's desk.
 *
 * To hide at all takes a Stealth check of 15 or more. The total of that check
 * is then the DC of a Wisdom (Perception) check to find them, and it is kept as
 * the `amount` of an effect the DM lays on the hero: "Hidden", which makes them
 * Invisible. A new one takes the place of the old, so a second try of 16 does
 * not leave the 22 of before.
 *
 * Nothing here ends by itself, not on a foe's passive score either: the app
 * does not know who stands behind a wall. The DM presses how it ended.
 *
 * What a foe notices and what it rolled are on this screen only, like its
 * skills in the fight: in no row that is sent, and in no line of the Story.
 */

import { el, getState, inTurn, sign, toast } from '../../core/store.js';
import { counting } from '../../core/given.js';
import { hand, newAct } from '../../core/hand.js';
import { passiveOf, skillMod } from '../../core/fight.js';
import { laidOn } from '../../core/laid.js';
import { addedWords, makesIt, rollOwn } from '../../core/dice.js';
import { byFace } from '../../core/tablerules.js';
import { cryptoRng } from '../../core/rng.js';
import { keepFocus } from '../../ui/kit.js';

/** The least a Stealth check must come to, to hide at all. */
export const HIDE_DC = 15;

/** { id, dc } of what hides this hero now, or null. */
export function hideOf(hero) {
  const e = counting(hero?.effects).find((x) => x.key === 'own:hidden' && Number.isInteger(x.amount));
  return e ? { id: e.id, dc: e.amount } : null;
}

// The Stage, to draw itself again: the party's table says who is Invisible.
let again = null;
const oneByOne = inTurn();

/** `what` names the press: the same twice at once is one, and another waits for its turn and is not lost. */
async function act(what, ask, words) {
  const mine = oneByOne(() => hand(ask), what);
  if (!mine) return false;
  try {
    await mine;
    return true;
  } catch (err) {
    toast(`${words} ${err.message}`, 'bad');
    return false;
  } finally {
    again?.();
  }
}

/** Hide this hero: `total` is what it takes to find them. A hero who hides again is hidden by the new total. */
export const hideAs = (hero, total) => act(`hide ${hero.id} ${total}`, { act: newAct(), do: 'give', to: [{ hero: hero.id }], time: {},
  own: { name: 'Hidden', amount: total, rules: [{ type: 'condition', condition: 'Invisible' }],
    says: `It takes a DC ${total} Wisdom (Perception) check to find you. It ends when you make a sound louder than a whisper, `
      + 'an enemy finds you, you make an attack roll, or you cast a spell with a Verbal component.' } },
`${hero.name || 'That hero'} is not hidden yet.`);

/** They are hidden no more. Only that effect goes: who is Invisible by a spell stays so. */
export function endHiding(hero) {
  const now = hideOf(hero);
  return now ? act(`end ${now.id}`, { do: 'end', on: { hero: hero.id }, effect: now.id }, `${hero.name || 'That hero'} is still hidden.`) : Promise.resolve(false);
}

/** Unconscious by the fight's own tick, or by what somebody laid on it (Sleep). */
const asleep = (c, laid) => (c.conditions || []).includes('Unconscious')
  || counting(laid?.(c) || []).some((e) => (e.rules || []).some((r) => r.type === 'condition' && r.condition === 'Unconscious'));

// What each foe rolled last, by its row.
const rolled = new Map();

const SENSES = /\b(?:blindsight|truesight|tremorsense)\s+\d+\s*ft\.?/gi;

/** What a foe notices without rolling, with what lies on it, and what it rolls with. */
function noticing(c, stat, laid) {
  const base = stat ? passiveOf(stat, 'perception') : null;
  const mod = stat ? skillMod(stat, 'perception') : null;
  if (base === null || mod === null) return null;
  const own = laidOn(mod, { effects: laid?.(c) || null, conditions: c.conditions || [] }, 'check', 'check:wis', 'check:perception');
  const tilt = own.advantage === own.disadvantage ? 0 : own.advantage ? 5 : -5;
  return { passive: base + (own.mod - mod) + tilt, own, senses: String(stat.senses || '').match(SENSES) || [] };
}

/**
 * The hidden heroes, and what each foe makes of them. `heroes` are the heroes'
 * records; `foes` the rows of the fight, or a function that gives them;
 * `statOf(row)` a row's stat block; `laid(row)` what lies on a row; `redraw`
 * draws the screen again. Null when nobody hides.
 */
export function hiddenPanel(heroes, { foes = [], statOf = () => null, laid = null, redraw = null } = {}) {
  again = redraw;
  const hiding = (heroes || []).map((hero) => ({ hero, now: hideOf(hero) })).filter((h) => h.now);
  if (!hiding.length) return null;
  const rows = (typeof foes === 'function' ? foes() : foes) || [];
  const others = rows.filter((c) => c.side === 'enemy' && c.hp > 0);
  for (const id of rolled.keys()) if (!others.some((c) => c.id === id)) rolled.delete(id);
  const panel = el('div', { class: 'panel rivets hidden-heroes', 'data-hidden': '' }, el('span', { class: 'lvl' }, 'Hidden'));
  for (const { hero, now } of hiding) {
    const name = hero.name || 'Unnamed';
    const list = el('ul', { class: 'call-list' }, others.map((c) => {
      // "Unaware. You're unaware of your surroundings": asleep with hit points left, it notices nothing and looks for nobody.
      if (asleep(c, laid)) {
        return el('li', { class: 'call-one is-waiting', 'data-foe': c.id }, el('span', {}, `${c.name}: unconscious, notices nothing.`));
      }
      const at = noticing(c, statOf(c), laid);
      if (!at) return el('li', { class: 'call-one is-waiting', 'data-foe': c.id }, el('span', {}, `${c.name}: no Perception written down.`));
      const sees = at.passive >= now.dc;
      const last = rolled.get(c.id);
      const how = last && (last.advantage ? ' with advantage' : last.disadvantage ? ' with disadvantage' : '');
      return el('li', { class: `call-one ${sees ? 'is-made' : 'is-waiting'}`, 'data-foe': c.id },
        el('span', {}, `${c.name}: passive Perception ${at.passive}, `, sees ? el('strong', {}, 'would notice') : 'does not notice', '.',
          at.senses.length ? ` ${at.senses.map((s) => s.replace(/^./, (m) => m.toUpperCase()).replace(/\.?$/, '.')).join(' ')}` : ''),
        el('button', { class: 'act ghost small', type: 'button', 'aria-label': `Roll Perception for ${c.name}`, onClick: () => {
          rolled.set(c.id, rollOwn(at.own, {}, cryptoRng('monster')));
          (again || (() => {}))();
        } }, 'Roll Perception'),
        last ? el('span', { class: 'fine', 'aria-live': 'polite', 'data-rolled': '' },
          `${c.name} rolled `, el('strong', { class: 'mono' }, String(last.total)), `: ${makesIt(last, now.dc, byFace(getState().tableRules, 'check')) ? 'finds' : 'does not find'} ${name}. `,
          `d20 ${last.faces.length > 1 ? `${last.faces.join(' and ')}, took ${last.nat}` : last.nat}${how}${last.mod ? ` ${sign(last.mod)}` : ''}${addedWords(last.added)}. Only you see it.`) : null);
    }));
    // The panel may go with the press: the focus then waits where ui/kit.js puts it, and not at the top of the page.
    const end = (words) => el('button', { class: 'act ghost small', type: 'button', 'data-keep': `hidden:end:${hero.id}:${words}`,
      onClick: () => keepFocus(() => endHiding(heroNow(hero.id) || hero)) }, `${name} ${words}`);
    panel.append(el('div', { class: 'call', 'data-hides': hero.id },
      el('p', {}, el('strong', {}, name), `, DC ${now.dc} to find`),
      others.length ? list : el('p', { class: 'fine' }, rows.length ? 'No foe is left standing.' : 'No foes are in a fight.'),
      el('div', { class: 'btnrow' }, end('is found'), end('made a noise'), end('attacked or cast aloud'))));
  }
  panel.append(el('p', { class: 'fine' }, 'Nothing ends by itself: you know who stands behind what. A foe that looks for them rolls; a tie finds.'));
  return panel;
}

const heroNow = (id) => (getState().characters || []).find((c) => c.id === id) || null;
