/**
 * A hero who is hidden, on the DM's desk.
 *
 * To hide at all takes a Stealth check of 15 or more. The total of that check
 * is then the DC of a Wisdom (Perception) check to find them, and it is kept as
 * the `amount` of an effect the DM lays on the hero: "Hidden", which makes them
 * Invisible. A new one takes the place of the old, so a second try of 16 does
 * not leave the 22 of before.
 *
 * Two things end it by themselves, right after them: an attack roll the hidden
 * hero makes, and a spell with a Verbal component that they cast. Their own phone
 * does that too; this desk does it where the phone did not, says so in one line,
 * and can put it back. Nothing else ends it, not a foe's passive score either:
 * the app does not know who stands behind a wall. The DM presses how it ended.
 *
 * What a foe notices and what it rolled are on this screen only, like its
 * skills in the fight: in no row that is sent, and in no line of the Story.
 */

import { el, getState, inTurn, sign, sources, toast } from '../../core/store.js';
import { compendiumWithCustom, dataFile } from '../../core/db.js';
import { derive } from '../../core/derive.js';
import { query } from '../../core/events.js';
import { spellCalled } from '../../core/spellshelf.js';
import { counting } from '../../core/given.js';
import { hand, newAct, readHeroes } from '../../core/hand.js';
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
export async function endHiding(hero) {
  const now = hideOf(hero);
  if (!now) return false;
  pressed.add(now.id);
  const done = await act(`end ${now.id}`, { do: 'end', on: { hero: hero.id }, effect: now.id }, `${hero.name || 'That hero'} is still hidden.`);
  if (!done) pressed.delete(now.id);
  return done;
}

/* ---------- what ends it by itself ---------- */

const known = new Map();       // hero id -> { id, dc, read, gone, over }: how they hide, or did a moment ago
const pressed = new Set();     // what the DM ended by hand: an attack after that is no news
const ended = new Map();       // hero id -> { words, dc }: the lines the DM reads
const LATE_MS = 15000;         // a phone ends it first, and its line of the attack may come after
const PHONE_MS = 2500;         // it is the phone's to end, for this long

/** Who hides now, as the heroes were last read. */
function note() {
  for (const [id, h] of known) if (h.gone && Date.now() - h.gone > LATE_MS) known.delete(id);
  for (const hero of getState().characters || []) {
    const now = hideOf(hero);
    const h = known.get(hero.id);
    if (now && !pressed.has(now.id)) {
      if (h?.id !== now.id) known.set(hero.id, { ...now, read: null });
    } else if (h && pressed.has(h.id)) known.delete(hero.id);
    else if (h && !h.gone) h.gone = Date.now();
  }
}

/** How a line of the Story ends hiding, in words, or null. SRD: "you make an attack roll, or you cast a spell with a Verbal component". */
async function endsBy(ev) {
  if (ev.type === 'attack') return 'an attack roll';
  if (ev.payload?.feature) return null;
  const spell = spellCalled(ev.payload?.spell, await compendiumWithCustom('spells'));
  if (/\bV\b/.test(String(spell?.components || ''))) return `${spell.name} has a Verbal component`;
  const numbers = spell && await dataFile('spell-mechanics.json', null);
  return spell?.attack || numbers?.mechanics?.[spell?.id]?.attackRoll ? 'an attack roll' : null;
}

function tell(id, line) {
  ended.set(id, line);
  // Stage and the Screen have the line; anywhere else it is said, and stands there afterwards.
  if (['dm-stage', 'dm-screen'].includes(getState().mode)) again?.(); else toast(line.words, 'warn');
}

async function over(id, h, how) {
  if (h.over) return;
  const hero = heroNow(id);
  const name = hero?.name || 'That hero';
  // Thief 9: the attack leaves them hidden if they end the turn behind enough cover, and the app cannot see that.
  if (how === 'an attack roll' && hero && derive(hero, sources()).features?.some((f) => f.name === 'Supreme Sneak')) {
    if (!h.gone) tell(id, { words: `${name} attacked. Supreme Sneak: you say if they are still hidden.` });
    return;
  }
  h.over = true;
  if (!h.gone) await new Promise((r) => { setTimeout(r, PHONE_MS); });
  const hides = () => hideOf(heroNow(id))?.id === h.id;
  if (hides()) {
    // The phone may have been quicker after all: then this is refused, and they are hidden no more.
    try { await hand({ do: 'end', on: { hero: id }, effect: h.id }); } catch (err) {
      await readHeroes().catch(() => {});
      if (hides()) { h.over = false; toast(`${name} is still hidden. ${err.message}`, 'bad'); return; }
    }
  }
  if (known.get(id) === h) known.delete(id);
  if (!pressed.has(h.id) && !hideOf(heroNow(id))) tell(id, { words: `${name} is not hidden any more: ${how}.`, dc: h.dc });
}

/** Asked on the DM's seat with every news of the Story and of the heroes (app.js). */
export async function hearHiding() {
  note();
  if (!known.size) return;
  const lines = await query({ type: ['attack', 'spell_cast'], limit: 60 }).catch(() => null);
  for (const [id, h] of lines ? known : []) {
    const own = lines.filter((ev) => ev.characterId === id);
    // What was there before they hid, or before this page was opened.
    const fresh = h.read ? own.filter((ev) => !h.read.has(ev.id)) : [];
    h.read = new Set([...(h.read || []), ...own.map((ev) => ev.id)]);
    for (const ev of fresh) endsBy(ev).then((how) => how && over(id, h, how)).catch(() => {});
  }
}

/** One line for each whose hiding ended by itself, until it is read or they hide again. */
function endedLines() {
  for (const [id, line] of ended) if (Boolean(line.dc) === Boolean(hideOf(heroNow(id)))) ended.delete(id);
  const gone = (id) => { ended.delete(id); (again || (() => {}))(); };
  const button = (id, words, onClick) => el('button', { class: 'act ghost small', type: 'button', 'data-keep': `hidden:${id}:${words}`, 'data-press': `hidden|${id}|${words}`, onClick }, words);
  return [...ended].map(([id, line]) => el('div', { class: 'call', 'data-hide-ended': id },
    el('p', { role: 'status' }, line.words),
    el('div', { class: 'btnrow' },
      line.dc ? button(id, 'Still hidden', () => keepFocus(async () => { if (heroNow(id) && await hideAs(heroNow(id), line.dc)) ended.delete(id); })) : null,
      button(id, 'Good', () => keepFocus(() => gone(id))))));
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
 * draws the screen again. Null when nobody hides and no line waits.
 */
export function hiddenPanel(heroes, { foes = [], statOf = () => null, laid = null, redraw = null } = {}) {
  again = redraw;
  const hiding = (heroes || []).map((hero) => ({ hero, now: hideOf(hero) })).filter((h) => h.now);
  const lines = endedLines();
  if (!hiding.length && !lines.length) return null;
  const rows = (typeof foes === 'function' ? foes() : foes) || [];
  const others = rows.filter((c) => c.side === 'enemy' && c.hp > 0);
  for (const id of rolled.keys()) if (!others.some((c) => c.id === id)) rolled.delete(id);
  const panel = el('div', { class: 'panel rivets hidden-heroes', 'data-hidden': '' }, el('span', { class: 'lvl' }, 'Hidden'), lines);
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
  if (hiding.length) panel.append(el('p', { class: 'fine' }, 'An attack roll, or a spell with a Verbal component, ends it by itself. The rest you press: you know who stands behind what. A foe that looks for them rolls; a tie finds.'));
  return panel;
}

const heroNow = (id) => (getState().characters || []).find((c) => c.id === id) || null;
