/**
 * The twelve class looks: who wears which, and their crests.
 *
 * class-themes.css holds the colours, patterns, frames and faces. This module
 * holds what CSS cannot: the choice of class for a hero, one line of voice,
 * and the crest, which is drawn here so it can sit in a heading, a table row
 * or a map pin at any size.
 *
 * A crest is a few solid shapes on a 48 by 48 field. `currentColor` is the
 * body and --crest-2 the second metal. Light falls from the upper left, so
 * the side away from it is shaded with thin black, which works on any look.
 * All twelve are our own drawings.
 */

import { el, getState } from '../core/store.js';

const SHADE = 'fill="#000" fill-opacity=".26"';
const SECOND = 'style="fill:var(--crest-2)"';
const LINE = 'fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"';
const LINE2 = 'fill="none" style="stroke:var(--crest-2)" stroke-linecap="round" stroke-linejoin="round"';

const axe = (turn) => `<g transform="rotate(${turn} 24 25)">`
  + '<path d="M22.3 1h3.4v46h-3.4z"/>'
  + '<path d="M22.3 5c-4.5-.2-8-2.2-10.5-5.5-4 6.5-4 15 0 21.5 2.5-3.300 6-5.300 10.5-5.5z"/>'
  + `<path ${SHADE} d="M22.3 10c-4 .5-8.5.8-13.5.3.1 3.700 1.1 7.400 3 10.700 2.5-3.300 6-5.300 10.5-5.5z"/></g>`;

const wing = '<path d="M21 17C14 9 7 7 1 8c1 4 3 6 6 7-2 .5-3.5.3-5 0 1.5 3.5 4 5.2 7 5.7'
  + '-1.5.6-3 .6-4.3.3C7 24.5 13 27 21 26z"/>';

const ray = (deg) => `<path transform="rotate(${deg} 24 21)" d="M24 1l2.6 7.5h-5.2z"/>`;

/** The pictures. Kept apart from the facts so CLASSES reads as a table. */
const ART = {
  // Crossed axes over a broken tusk.
  barbarian: `<path ${SECOND} d="M5 31c2 9 9 15 19 15s17-6 19-15c-4 5-10 8-19 8-6 0-9-1-12-3l-1.5 1.5L9 33l-1 1z"/>`
    + `<path ${SHADE} d="M24 46c10 0 17-6 19-15-4 5-10 8-19 8z"/>${axe(-36)}<g transform="matrix(-1 0 0 1 48 0)">${axe(-36)}</g>`,
  // A lute with a quill across it.
  bard: '<g transform="rotate(38 24 24)"><path d="M24 20c8 3 12 9 12 15 0 7-5 11-12 11s-12-4-12-11c0-6 4-12 12-15z"/>'
    + `<path ${SHADE} d="M24 20c8 3 12 9 12 15 0 7-5 11-12 11z"/>`
    + '<path d="M22 5h4v18h-4z"/><path d="M20.5 0h7l1.5 6h-10z"/><path d="M17 1.5h14v2H17z"/>'
    + '<circle cx="24" cy="33" r="3.6" style="fill:var(--crest-hole)"/></g>'
    + `<path ${SECOND} d="M3 3c9 0 17 5 22 14 5 8 9 16 19 27-12-7-19-13-24-21-1 1-3 1.5-5 1.5 1-1 1.7-2 2-3-3 .5-6-.5-8-2.5 2 0 3.5-.5 4.5-1.2C8 15.5 4 10 3 3z"/>`,
  // The sun coming up out of an open hand.
  cleric: `<g ${SECOND}>${[-90, -60, -30, 0, 30, 60, 90].map(ray).join('')}</g>`
    + `<circle cx="24" cy="21" r="10" ${SECOND}/>`
    + `<path ${SHADE} d="M27 11.5a10 10 0 0 1-3 19.5c5-4 6.5-13 3-19.5z"/>`
    + '<path d="M2 30c3-1.5 6-.5 8 2l4 4.5c5 2.5 13 2.5 18-.5l8-6c2.5-2 6 .5 4.5 3.5C41 40 34 46 25 46c-8 0-13-2.5-17-7z"/>'
    + `<path ${SHADE} d="M32 36l8-6c2.5-2 6 .5 4.5 3.5C41 40 34 46 25 46c-5 0-9-1-12-3 8 2 15-1 19-7z"/>`,
  // Antlers holding a leaf.
  druid: `<path ${LINE} stroke-width="3.6" d="M20 45C8 40 3 28 6 9M7 26C3 23 1.7 20 1.8 15M9.5 33c4-3 5-9 3.5-16M28 45c12-5 17-17 14-36M41 26c4-3 5.3-6 5.2-11M38.5 33c-4-3-5-9-3.5-16"/>`
    + `<path ${SECOND} d="M24 6c7 7 9 14 7 21-1.2 5-4 8-7 10-3-2-5.8-5-7-10-2-7 0-14 7-21z"/>`
    + `<path ${SHADE} d="M24 6c7 7 9 14 7 21-1.2 5-4 8-7 10z"/>`
    + `<path ${LINE} stroke-width="2" d="M24 15v30"/>`,
  // A sword laid over a shield.
  fighter: '<path d="M6 5c6 1.5 12 1 18-2 6 3 12 3.5 18 2 1.5 18-3 32-18 41C9 37 4.5 23 6 5z"/>'
    + `<path ${SHADE} d="M24 3c6 3 12 3.5 18 2 1.5 18-3 32-18 41z"/>`
    + '<path d="M10.5 9.5c5 .8 9 .2 13.5-1.8 4.5 2 8.5 2.6 13.5 1.8.5 14-3.5 24-13.5 31C14 33.5 10 23.5 10.5 9.5z" style="fill:var(--crest-hole)"/>'
    + `<g transform="rotate(45 24 24)"><path ${SECOND} d="M24-6l3.5 5v32h-7V-1z"/><path ${SHADE} d="M24-6l3.5 5v32H24z"/>`
    + `<path d="M14.5 31h19v4h-19z"/><path d="M22 35h4v9h-4z"/><circle cx="24" cy="46.5" r="3.3"/></g>`,
  // An open palm inside one brush circle.
  monk: `<path ${SECOND} d="M31 2.5C45 6 50 22 43 34 36 46 19 50 8 40-2 31-1 14 10 5.5c4-3 8-4.3 12.5-4.5 2.5 0 2.5 2.6 0 3C16 5 11 8 8 13c-5 8-3 18 4 24 9 7 22 5 28-5 6-9 3-21-7-26-3-1.5-4.5-4.3-2-3.5z"/>`
    + '<path d="M17 37c-2-3-5-7-6.5-11-.7-2 2-3.2 3.2-1.5l3 4V14c0-2.8 3.6-2.8 3.7 0l.2 9 .5-12c.2-2.8 3.8-2.7 3.9 0l.3 12 1.2-10.5c.4-2.7 3.8-2.2 3.6.4l-.7 11.3 1.8-6.5c.8-2.3 3.7-1.4 3.3.9C33.5 27 33 33 30.5 37z"/>'
    + `<path ${SHADE} d="M25.3 23l1.2-10.5c.4-2.7 3.8-2.2 3.6.4l-.7 11.3 1.8-6.5c.8-2.3 3.7-1.4 3.3.9C33.5 27 33 33 30.5 37H23c3-4 3-9 2.3-14z"/>`,
  // A winged sword.
  paladin: `<g ${SECOND}>${wing}<g transform="matrix(-1 0 0 1 48 0)">${wing}</g></g>`
    + `<g transform="matrix(-1 0 0 1 48 0)" ${SHADE}>${wing}</g>`
    + '<path d="M20.5 16h7v24L24 47l-3.5-7z"/><path d="M14.5 12.5h19v4.5h-19z"/><path d="M22 4h4v9h-4z"/><circle cx="24" cy="4" r="3.4"/>'
    + `<path ${SHADE} d="M24 17h3.5v23L24 47z"/>`,
  // A drawn bow over a paw print.
  ranger: `<g ${SECOND}><path d="M34 32c4.5 0 8 4.5 8 8.5 0 3-2.5 4.5-4.5 4-2.3-.6-4.7-.6-7 0-2 .5-4.5-1-4.5-4 0-4 3.5-8.5 8-8.5z"/>`
    + '<ellipse cx="25" cy="31" rx="2.8" ry="3.9" transform="rotate(-24 25 31)"/><ellipse cx="31" cy="26.5" rx="2.9" ry="4.2" transform="rotate(-8 31 26.5)"/>'
    + '<ellipse cx="38" cy="26.5" rx="2.9" ry="4.2" transform="rotate(8 38 26.5)"/><ellipse cx="43.5" cy="31.5" rx="2.8" ry="3.9" transform="rotate(24 43.5 31.5)"/></g>'
    + `<path ${LINE} stroke-width="4" d="M4 31C2 14 14 2 31 4"/><path ${LINE} stroke-width="1.7" d="M4 31L20 20 31 4"/>`
    + `<path ${LINE} stroke-width="3" d="M24 24L6 6"/><path d="M1 1l11 3.5L4.5 12z"/><path d="M21 27l6-6 4 6.5-3.5 3.5z"/>`,
  // A dagger through a keyhole.
  rogue: '<path fill-rule="evenodd" d="M24 8c11 0 17 7 17 16 0 6-2.5 9.5-6 12l3 10H10l3-10c-3.5-2.5-6-6-6-12C7 15 13 8 24 8zm0 8a7 7 0 0 0-4 12.7L16.5 41h15L28 28.7A7 7 0 0 0 24 16z"/>'
    + `<path ${SHADE} fill-rule="evenodd" d="M24 8c11 0 17 7 17 16 0 6-2.5 9.5-6 12l3 10H24v-5h7.5L28 28.7A7 7 0 0 0 24 16z"/>`
    + `<g ${SECOND}><path d="M21 14h6v24l-3 9-3-9z"/><path d="M15.5 10.5h17v4h-17z"/><path d="M22 2.5h4v9h-4z"/><circle cx="24" cy="2.8" r="2.8"/></g>`
    + `<path ${SHADE} d="M24 14.5h3V38l-3 9z"/>`,
  // A flame with a dragon's eye in it.
  sorcerer: '<path d="M26 0c2 8 12 13 14 24 .5 3 .3 6-.5 9 2-1.5 3.3-3.5 4-6 2 11-6 21-19.5 21S2 39 4.5 27C6 20 11 18 11 11c3.5 2 5.5 5 5.5 9C22 16 26 9 26 0z"/>'
    + `<path ${SHADE} d="M26 0c2 8 12 13 14 24 .5 3 .3 6-.5 9 2-1.5 3.3-3.5 4-6 2 11-6 21-19.5 21 9-6 12-14 10-23C32 16 26 10 26 0z"/>`
    + `<path ${SECOND} d="M10 33c5-8 21-11 28-3-4 10-21 13-28 3z"/><path d="M24.5 24.5c4 5 4 10 0 15-4-5-4-10 0-15z" style="fill:var(--crest-hole)"/>`,
  // An eye inside a circle that has been broken open.
  warlock: `<path ${LINE} stroke-width="4" d="M31 4.5A21 21 0 0 1 43 32M37.5 39.5A21 21 0 0 1 9 38.5M4.8 31.5A21 21 0 0 1 23 3"/>`
    + `<path ${LINE} stroke-width="3" d="M31 4.5c-3 1.5-3.5 5 0 6.5M37.5 39.5c-1-4-5-4-6.5-1M4.8 31.5c3.5 1 6-1 5-4"/>`
    + `<path ${SECOND} d="M8 24c7-11 25-11 32 0-7 11-25 11-32 0z"/><path ${SHADE} d="M8 24c10 5 22 5 32 0-7 11-25 11-32 0z"/>`
    + '<circle cx="24" cy="24" r="6.5" style="fill:var(--crest-hole)"/><path d="M24 17.5c2.7 4 2.7 9 0 13-2.7-4-2.7-9 0-13z"/>',
  // An open book under a star.
  wizard: '<path d="M2 21c8-3 16-2 22 3v22c-6-5-14-6-22-3z"/><path d="M46 21c-8-3-16-2-22 3v22c6-5 14-6 22-3z"/>'
    + `<path ${SHADE} d="M46 21c-8-3-16-2-22 3v22c6-5 14-6 22-3z"/>`
    + `<path d="M6 26.5c5-1.2 9.5-.7 14 1.5M6 32c5-1.2 9.5-.7 14 1.5M6 37.5c5-1.2 9.5-.7 14 1.5M42 26.5c-5-1.2-9.5-.7-14 1.5M42 32c-5-1.2-9.5-.7-14 1.5M42 37.5c-5-1.2-9.5-.7-14 1.5" fill="none" stroke-width="1.6" style="stroke:var(--crest-hole)"/>`
    + `<path ${SECOND} d="M24 0l2.7 7.3L34 10l-7.3 2.7L24 20l-2.7-7.3L14 10l7.3-2.7z"/><path ${SHADE} d="M24 0l2.7 7.3L34 10H24zM24 10v10l2.7-7.3z"/>`,
};

const made = (id, name, face, voice) => [id, { id, name, voice, crest: ART[id], face }];

/** Every class that has a look. `voice` is one short line and holds no digit. */
export const CLASSES = Object.fromEntries([
  made('barbarian', 'Barbarian', 'New Rocker', 'Hit first. Grieve later.'),
  made('bard', 'Bard', 'Almendra', 'Every scar is a verse.'),
  made('cleric', 'Cleric', 'Cinzel', 'Light goes where I stand.'),
  made('druid', 'Druid', 'Modern Antiqua', 'The forest keeps its own.'),
  made('fighter', 'Fighter', 'Cinzel', 'Stand here. Hold this.'),
  made('monk', 'Monk', 'Metamorphous', 'Empty hand, quiet mind.'),
  made('paladin', 'Paladin', 'Cinzel', 'My word is my shield.'),
  made('ranger', 'Ranger', 'Almendra', 'Every track tells the truth.'),
  made('rogue', 'Rogue', 'Pirata One', 'Locks are only questions.'),
  made('sorcerer', 'Sorcerer', 'Metamorphous', 'The fire was born in me.'),
  made('warlock', 'Warlock', 'Grenze Gotisch', 'Read the small print.'),
  made('wizard', 'Wizard', 'IM Fell English SC', 'There is a page for this.'),
]);

/* ------------------------------------------------------------------ */
/* whose look is it                                                    */
/* ------------------------------------------------------------------ */

const known = (name) => {
  const id = String(name || '').trim().toLowerCase();
  return Object.hasOwn(CLASSES, id) ? id : null;
};

/**
 * The look of one entry in a hero's class list. A homebrew class wears the
 * class it is built on, if the entry or its homebrew record names one.
 */
function lookOf(entry, homebrew) {
  const own = known(entry?.class);
  if (own) return own;
  const record = homebrew.find((h) => h.id === entry?.class) || {};
  for (const from of [entry, record]) {
    for (const key of ['basedOn', 'baseClass', 'parentClass', 'base']) {
      const id = known(from?.[key]);
      if (id) return id;
    }
  }
  return known(record.class);
}

/** Every entry with a look, most levels first; a tie keeps the order taken. */
function worn(character, homebrew) {
  return (character?.classes || [])
    .map((entry) => ({ level: Number(entry?.level) || 0, id: lookOf(entry, homebrew) }))
    .sort((a, b) => b.level - a.level);
}

/**
 * The class a hero wears, or null for the house style. The class with the
 * most levels decides, even when it has no look of its own: a hero who is
 * mostly homebrew is not dressed as the one level they dipped.
 */
export function classOf(character, homebrew = getState().homebrew || []) {
  return worn(character, homebrew)[0]?.id || null;
}

/** A multiclass hero's other looks, for the small crests beside the name. */
export function otherClasses(character, homebrew = getState().homebrew || []) {
  const first = classOf(character, homebrew);
  return [...new Set(worn(character, homebrew).map((w) => w.id))]
    .filter((id) => id && id !== first);
}

/* ------------------------------------------------------------------ */
/* drawing it                                                          */
/* ------------------------------------------------------------------ */

/**
 * A crest as an <svg>, or null for a class that has none. It is decoration
 * and hidden from a screen reader unless it is given a label, which it needs
 * only when no text beside it already says the class.
 */
export function crest(id, { size = 24, label = '' } = {}) {
  const look = CLASSES[known(id)];
  if (!look) return null;
  const box = document.createElement('template');
  box.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" fill="currentColor">${look.crest}</svg>`;
  const svg = box.content.firstChild;
  svg.setAttribute('class', 'crest');
  svg.setAttribute('width', size);
  svg.setAttribute('height', size);
  svg.dataset.class = look.id;
  if (label) {
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', label);
  } else svg.setAttribute('aria-hidden', 'true');
  return svg;
}

/**
 * A hero's crest and name in their own colours, on whatever page it stands.
 * Adds no words but the name.
 */
export function heroTag(character, { size = 22 } = {}) {
  const id = classOf(character);
  const tag = el('span', { class: 'hero-tag', 'data-class': id }, character?.name || 'Unnamed');
  if (id) tag.prepend(crest(id, { size }));
  return tag;
}

/* ------------------------------------------------------------------ */
/* wearing it                                                          */
/* ------------------------------------------------------------------ */

/** What the inline script in index.html reads before the first paint. */
export const WORN_KEY = 'toonanvil.class';

/** Dress the whole page as a class, or in the house style for null. */
export function wearClass(id) {
  const look = known(id);
  const root = document.documentElement;
  if (look) root.dataset.class = look;
  else delete root.dataset.class;
  // A sandbox hero is gone on reload, and so is their look.
  if (getState().ephemeral) return look;
  try {
    if (look) localStorage.setItem(WORN_KEY, look);
    else localStorage.removeItem(WORN_KEY);
  } catch { /* storage denied: the look is right, only the first paint is plain */ }
  return look;
}
