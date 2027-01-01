/** Languages to choose, for Build, the sheet and the DM's page of a hero. core/tongues.js says what is known. */

import { el } from '../core/store.js';
import { RARE, STANDARD, stillToChoose, withTongue, withoutTongue } from '../core/tongues.js';

/**
 * What they speak, and the next one to choose. `put(change)` saves, where change
 * gets the hero and gives it back. `any` is the DM's: as many as they like, the
 * rare ones and names of one's own. `fixed`: what is chosen stays.
 */
export function tonguesPart(hero, spoken, put, { any = false, fixed = false } = {}) {
  const left = stillToChoose(hero);
  const known = new Set(spoken.map((l) => l.name));
  const open = (names) => names.filter((n) => !known.has(n)).map((n) => el('option', { value: n }, n));
  const pick = any || left ? el('select', { 'aria-label': 'Another language', 'data-keep': `tongue:add:${hero.id}`, onChange: (e) => { const name = e.target.value; if (name) put((h) => withTongue(h, name)); } },
    el('option', { value: '' }, left ? `Choose a language (${left} open)` : 'One more language'),
    any ? [el('optgroup', { label: 'Common ones' }, open(STANDARD)), el('optgroup', { label: 'Rare ones' }, open(RARE))] : open(STANDARD)) : null;
  const own = any ? el('input', { type: 'text', maxlength: '60', placeholder: 'One of your own', 'aria-label': 'A language of your own', 'data-keep': `tongue:own:${hero.id}`,
    onKeydown: (e) => { const name = e.target.value.trim(); if (e.key === 'Enter' && name) { e.preventDefault(); e.target.value = ''; put((h) => withTongue(h, name)); } } }) : null;
  return el('div', { class: 'tongues' },
    el('div', { class: 'tongue-list' }, spoken.map((l) => el('span', { class: 'chip' }, l.name,
      l.from === 'Chosen' && !fixed ? el('button', { type: 'button', class: 'tongue-off', 'aria-label': `Take ${l.name} off`, 'data-keep': `tongue:off:${hero.id}:${l.name}`, onClick: () => put((h) => withoutTongue(h, l.name)) }, '\u00d7') : null))),
    pick || own ? el('div', { class: 'hero-line' }, pick, own) : null);
}
