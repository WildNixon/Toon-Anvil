/**
 * The first-run seat choice.
 *
 * Shown once, when no table is open and no seat has been chosen on this
 * device. Picking Player keeps the menu about playing; picking Dungeon Master
 * adds the DM screen and the homebrew analyser. Switchable any time in
 * Settings, so the cost of a wrong answer is one click.
 *
 * Mounted on <body>, never inside <main>: the app's tests read <main> to
 * decide what a mode is showing, and an overlay is not part of any mode.
 */

import { el } from '../core/store.js';
import * as session from '../core/session.js';
import { classOf, crest } from './classes.js';

let overlay = null;

/* ------------------------------------------------------------------ */
/* two doors, and a shelf of heroes                                    */
/* ------------------------------------------------------------------ */

/**
 * A seat, drawn as the app it opens: a hero's book or the DM's desk. The
 * button holds its own words and nothing else, and its tap area is the card.
 */
export function seatCard(role, { label, line, hero = null, onClick }) {
  const id = classOf(hero);
  const picture = role === 'dm'
    ? el('div', { class: 'desk-picture', 'aria-hidden': 'true' },
      el('i', { class: 'desk-bar' }), el('i', { class: 'desk-list' }), el('i', { class: 'desk-chart' }))
    : el('div', { class: 'book-picture', 'aria-hidden': 'true' },
      el('i', {}, id ? crest(id, { size: 44 }) : crest('wizard', { size: 44 })), el('i', {}));
  return el('div', { class: `seat-card is-${role}`, 'data-class': role === 'dm' ? 'desk' : id },
    picture, el('button', { onClick }, label), el('p', {}, line));
}

/** Heroes to choose from, each in their own colours. */
export function heroPicks(heroes, wordOf, onPick) {
  return el('div', { class: 'hero-picks' }, heroes.map((ch) => {
    const id = classOf(ch);
    // Who IS this hero? A caption beside the button, never part of its words:
    // the button's exact wording is what the tests press.
    const line = [String(ch.species || '').replace(/^./, (c) => c.toUpperCase()), (ch.classes || [])
      .map((k) => k.class).join(' and '), ch.classes?.length ? `level ${ch.classes.reduce((n, k) => n + (Number(k.level) || 0), 0)}` : '']
      .filter(Boolean).join(' ');
    return el('div', { class: 'class-card hero-pick', 'data-class': id }, id ? crest(id, { size: 38 }) : null,
      el('div', {}, el('button', { onClick: () => onPick(ch) }, wordOf(ch)),
        line ? el('div', { class: 'welcome-fine' }, line) : null));
  }));
}

export function mount({ onChoose }) {
  if (overlay) return;

  const card = el('div', { class: 'welcome-card', role: 'document' });
  // The name of the app is its title, which a screen reader has said already.
  card.append(el('img', { class: 'pixel-art wordmark', src: './assets/logo/wordmark.png', width: 208, height: 118, alt: '' }), el('h2', {}, 'Well met.'));
  card.append(el('p', {}, 'Who holds this device at the table?'));

  const choices = el('div', { class: 'seat-cards' });
  const choose = (role) => {
    session.setLocalRole(role);
    unmount();
    onChoose?.(role);
  };
  choices.append(
    seatCard('player', { label: 'Player', line: 'A book for your hero: play, build, shop, remember',
      onClick: () => choose('player') }),
    seatCard('dm', { label: 'Dungeon Master', line: 'A desk for the game: fights, places, people, the story',
      onClick: () => choose('dm') }));
  card.append(choices);

  card.append(el('p', { class: 'welcome-fine' },
    'Joining someone’s table? Choose Player. You can change seats any time in Settings.'));

  overlay = el('div', {
    class: 'welcome', role: 'dialog', 'aria-modal': 'true',
    'aria-label': 'Choose your seat',
  });
  overlay.append(card);
  document.body.append(overlay);
  // Focus the likelier answer so Enter works immediately.
  choices.querySelector('button')?.focus();
}

export function unmount() {
  overlay?.remove();
  overlay = null;
}
