/**
 * MOMENTS - the layer where a thing that just happened is marked.
 *
 * The app records a great deal and celebrated almost none of it: damage
 * changed a number, going down swapped a panel, a natural twenty on a death
 * save quietly set HP to 1. The one ceremony - the level-up card - was a
 * one-off wired into app.js. This module is the reusable version: a pure
 * table from event to moment, one subscriber on the events bus, and one
 * layer to draw into.
 *
 * Two rules, both enforced by where things live:
 *
 *   - The layer (#moments) is a SIBLING of <main> and of #rollcards. The
 *     gym settles on main's text and reads the first .rollcard it finds;
 *     nothing here may change either. A moment is never text inside main
 *     and never a child of the roll stack.
 *   - Moments never use the toast. #toast is one element on one timer, and
 *     four flows assert its text; a celebration that stole it would silence
 *     a "table was closed" somebody needed to read.
 *
 * Stings ride along through sfx.play(), which refuses in words when sound
 * is off - so the VISUAL half of every moment shows for everyone and the
 * audible half only where this device asked for it.
 */

import { el, getState, watch } from '../core/store.js';
import { deedArt, deedBadge, scene } from './art.js';
import { subscribe as onEvent, logOf } from '../core/events.js';
import { TIERS, awardedDeeds, countInWords } from '../core/deeds.js';
import * as live from '../core/live.js';
import * as sfx from '../core/sfx.js';
import { itemKind } from '../core/itemkind.js';

const capital = (word) => word.charAt(0).toUpperCase() + word.slice(1);

/**
 * Event -> moment. Pure, and total over the events it knows: anything else
 * is null. `sting` is the sound; `title` means a card is shown for `ms`.
 *
 * The roll's own crit/fumble flags decide the dice sound. The engine also
 * logs separate crit/fumble events for attacks, which would make an attack
 * crit ring twice - so those types are deliberately silent here.
 */
export function momentFor(ev) {
  const type = ev?.type;
  const p = ev?.payload || {};
  switch (type) {
    case 'roll':
      return { kind: 'roll', sting: p.crit ? 'crit' : p.fumble ? 'fumble' : 'dice' };
    // `via` is the DM's own score: the button there has been heard, once for them all.
    case 'damage_taken':
      return p.via ? null : { kind: 'hit', sting: sfx.hitOf(p.damageType) };
    case 'healed':
      return p.via ? null : { kind: 'heal', sting: 'heal' };
    case 'downed':
      return { kind: 'downed', sting: 'downed', ms: 2600,
        art: 'down', title: 'Down.', line: 'Zero hit points. Death saves from here.' };
    case 'death_save':
      return p.result === 'revive' || Number(p.roll) === 20
        ? { kind: 'revive', sting: 'revive', ms: 2500,
          art: 'back-up', title: 'Back on your feet', line: `${Number(p.roll) === 20 ? 'A natural twenty' : `A natural ${p.roll}, as good as a twenty`}. One hit point, and the slate wiped.` }
        : { kind: 'death-tick', sting: 'death-tick' };
    case 'spell_cast':
      return p.feature ? null : { kind: 'cast', sting: sfx.castOf(p.spell) };
    case 'level_up':
      return { kind: 'level', sting: 'level-up' };
    case 'rest_long':
      return { kind: 'rest', sting: 'rest-long', ms: 3000,
        art: 'long-rest', title: 'A long rest.', line: 'A new day. Spent and wounded things come back.' };
    // Silent without a sound of the DM's own (core/sfx.js OWN). `on` is the one
    // seat it concerns. None says how a check went, or what a thing really is.
    case 'kill':
      return { kind: 'foe', sting: 'foe-falls', on: 'dm' };
    case 'condition_gained':
      return { kind: 'condition', sting: 'condition', on: 'player' };
    case 'concentration_broken':
      return { kind: 'focus', sting: 'focus-lost', on: 'player' };
    case 'inspiration_gained':
      return { kind: 'inspired', sting: 'inspired', on: 'player' };
    case 'rest_short':
      return { kind: 'rest', sting: 'rest-short' };
    case 'item_used':
      return itemKind({ name: p.item }) === 'potion' ? { kind: 'potion', sting: 'potion', on: 'player' } : null;
    case 'purchase':
    case 'sale':
      return { kind: 'coins', sting: 'coins', on: 'player' };
    case 'attuned':
      return { kind: 'attuned', sting: 'attuned', on: 'player' };
    case 'making_done':
      return { kind: 'made', sting: 'made' };
    case 'quest_complete':
      return { kind: 'quest', sting: 'quest-done' };
    case 'secret_learned':
    case 'rumour_heard':
      return { kind: 'secret', sting: 'secret', on: 'player' };
    case 'item_lost':
      return { kind: 'lost', sting: 'breaks', on: 'player' };
    case 'promise_made':
      return { kind: 'promise', sting: 'promise', on: 'player' };
    case 'promise_broken':
      return { kind: 'promise', sting: 'promise-broken', on: 'player' };
    case 'turn_done':
      return { kind: 'done', sting: 'turn-done', on: 'player' };
    default:
      return null;
  }
}

/** The event types momentFor answers for - asserted against the taxonomy. */
export const MOMENT_EVENTS = ['roll', 'damage_taken', 'healed', 'downed',
  'death_save', 'spell_cast', 'level_up', 'rest_long', 'kill', 'condition_gained', 'concentration_broken',
  'inspiration_gained', 'rest_short', 'purchase', 'sale', 'attuned', 'making_done', 'quest_complete',
  'secret_learned', 'rumour_heard', 'turn_done', 'item_lost', 'promise_made', 'promise_broken'];

/**
 * Moments that are not events but edges - the table starting, a round
 * turning - named here so the seats that derive them fire the same card.
 */
export const SESSION_MOMENT = {
  kind: 'session', ms: 3000,
  art: 'session-begins', title: 'The session begins', line: 'Everyone to their screens.',
};
export const roundMoment = (n) => ({
  kind: 'round', ms: 1400, title: `Round ${n}`,
});
// The DM's own screen only: the label is the spoiler the log never carries.
export const strikeMoment = (label) => ({
  kind: 'strike', ms: 3000, title: label, line: 'The clock strikes.',
});

let host = null;

function layer() {
  if (host && host.isConnected) return host;
  host = document.getElementById('moments');
  if (!host) {
    host = el('div', { id: 'moments', 'aria-live': 'polite' });
    document.body.append(host);
  }
  return host;
}

/**
 * Show a moment with a title. Tap dismisses; it leaves on its own after ms.
 * Returns the element, so a caller can hold it if it wants to.
 */
export function show(moment) {
  if (!moment || !moment.title) return null;
  const box = layer();
  const wrap = el('div', { class: `moment moment-${moment.kind}`, role: 'status' });
  const card = el('div', { class: 'moment-card', onClick: () => wrap.remove() });
  card.append(...[scene('moments', moment.art), el('div', { class: 'moment-title' }, moment.title)].filter(Boolean));
  if (moment.line) card.append(el('div', { class: 'moment-line' }, moment.line));
  wrap.append(card);
  box.append(wrap);
  setTimeout(() => wrap.remove(), moment.ms || 2400);
  return wrap;
}

/**
 * The level-up card, moved here from app.js unchanged in shape: the gym
 * finds .levelup-overlay document-wide and expects it gone within ten
 * seconds, and its backdrop passes every click through so a celebration
 * can never block play.
 */
function levelUp(ev) {
  document.querySelector('.levelup-overlay')?.remove();
  const wrap = el('div', { class: 'levelup-overlay', role: 'status' });
  const card = el('div', { class: 'levelup-card', onClick: () => wrap.remove() });
  card.append(...[scene('moments', 'level-up'), el('div', { class: 'lu-burst' },
    `Level ${ev.payload?.level ?? '?'}!`)].filter(Boolean));
  const gained = (getState().derived?.features || [])
    .filter((f) => Number(f.level) === Number(ev.payload?.level))
    .map((f) => f.name).filter(Boolean).slice(0, 6);
  if (gained.length) {
    // Each feature rises on its own beat. The joined text reads exactly as
    // it did - "A · B · C" - so anything reading the card sees no change.
    const list = el('div', { class: 'lu-features' });
    gained.forEach((name, i) => {
      if (i) list.append(document.createTextNode(' · '));
      list.append(el('span', { class: 'lu-feature', style: `--i:${i}` }, name));
    });
    card.append(list);
  }
  card.append(el('div', { class: 'welcome-fine' }, 'tap to dismiss'));
  wrap.append(card);
  layer().append(wrap);
  setTimeout(() => wrap.remove(), 7000);
}

/* ------------------------------------------------------------------ */
/* a deed, the grandest of them                                        */
/* ------------------------------------------------------------------ */

const DEED_MS = 8000;
const TOLD = 'toonanvil.deeds';   // hero -> the deeds this device has seen
const dm = () => document.documentElement.dataset.seat === 'dm';
let looking = null;

function told() { try { return JSON.parse(localStorage.getItem(TOLD)) || {}; } catch { return {}; } }

/**
 * Light behind a medal, the name in the grandest letters, and what it was for.
 * Nothing in it takes a press: any tap anywhere puts it away and does what it
 * would have done, because the table does not wait for applause.
 */
export function showDeeds(deeds, count = deeds.length) {
  if (!deeds.length) return null;
  document.querySelector('.moment-deed')?.remove();
  const one = deeds.length === 1;
  const medal = (d, size) => el('div', { class: 'deed-medal' }, deedArt(d.id, size));
  // The hardest of them sets the light, the letters and how many sparks fly.
  const tier = TIERS[Math.max(0, ...deeds.map((d) => TIERS.indexOf(d.tier)))];
  const sparks = Array.from({ length: 12 + 9 * TIERS.indexOf(tier) }, (_, i) => el('i', { style: `--i:${i}` }));
  const card = el('div', { class: `deed-card${one ? '' : ' is-many'}` },
    el('div', { class: 'deed-eyebrow' }, one ? 'Deed earned' : `${capital(countInWords(deeds.length))} deeds earned`),
    ...(one ? [medal(deeds[0], 160), el('div', { class: 'deed-title' }, deeds[0].title), deedBadge(deeds[0].tier), el('div', { class: 'deed-line' }, deeds[0].line)]
      : [el('ul', {}, deeds.slice(0, 5).map((d, i) => el('li', { style: `--i:${i}` }, medal(d, 64),
        el('div', {}, el('strong', {}, d.title, ' ', deedBadge(d.tier)), el('span', {}, d.line)))))]),
    el('div', { class: 'deed-count' }, `${count === 1 ? 'Your first deed' : `${capital(countInWords(count))} deeds to your name`}. They are kept in your Story.`));
  const wrap = el('div', { class: `moment moment-deed is-${tier}`, role: 'status' },
    el('div', { class: 'deed-rays', 'aria-hidden': 'true' }), el('div', { class: 'deed-sparks', 'aria-hidden': 'true' }, sparks), card);
  layer().append(wrap);
  sfx.play('deed');
  const away = () => { wrap.remove(); removeEventListener('pointerdown', away, true); };
  // The tap that rolled the die is not the one that puts it away.
  setTimeout(() => addEventListener('pointerdown', away, true), 700);
  setTimeout(away, DEED_MS);
  return wrap;
}

/** One thing at a time: a level-up or a card that says "Down" goes first. */
function whenQuiet(fn, tries = 40) {
  if (tries && document.querySelector('.levelup-overlay, #moments .moment:not(.moment-deed)')) setTimeout(() => whenQuiet(fn, tries - 1), 400);
  else fn();
}

/**
 * Has the DM sent the hero in hand one that this device has not said? The first
 * look at a hero only takes note: nobody wants a year of deeds at once.
 */
async function lookForDeeds() {
  const hero = getState().characterId;
  if (!hero || dm()) return;
  const earned = awardedDeeds(await logOf(['deed_awarded'], { own: hero }), hero);
  if (getState().characterId !== hero) return;
  const all = told();
  const had = all[hero];
  const fresh = earned.filter((d) => !had?.includes(d.id));
  if (had && !fresh.length) return;
  all[hero] = [...new Set([...(had || []), ...earned.map((d) => d.id)])];
  try { localStorage.setItem(TOLD, JSON.stringify(all)); } catch { return; }   // else it would be said every time
  if (had) whenQuiet(() => { if (getState().characterId === hero && !dm()) showDeeds(fresh, earned.length); });
}

const lookSoon = (ms) => {
  clearTimeout(looking);
  looking = setTimeout(() => lookForDeeds().catch(() => {}), ms);   // offline: the next line looks again
};

/** One subscriber for every moment. Called once from boot. */
export function install() {
  onEvent((ev) => {
    const m = momentFor(ev);
    if (!m || m.on && (m.on === 'dm') !== (document.documentElement.dataset.seat === 'dm')) return;
    if (m.sting) sfx.play(m.sting);
    if (ev.type === 'level_up') levelUp(ev);
    else if (m.title) show(m);
  });
  // The DM's word comes with the news, or from this very device where one screen is both.
  onEvent((ev) => { if (ev.type === 'deed_awarded') lookSoon(300); });
  live.subscribe(['events'], () => lookSoon(500));
  watch('characterId', () => lookSoon(600));
  lookSoon(2500);
}
