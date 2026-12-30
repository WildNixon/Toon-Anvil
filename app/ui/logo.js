/**
 * The logo, by its name: an anvil in a helmet, with the words or without.
 *
 * design.css picks the picture: the DM's desk wears steel, a player gold. So
 * the logo changes with the seat, and only the one in use is fetched.
 */

import { el } from '../core/store.js';

/** `shape`: 'words' on one line, 'stacked' for a title page, 'mark' alone. */
export const logo = (shape = 'words', attrs = {}) => el('div', { class: `logo is-${shape}`, role: 'img', 'aria-label': 'Toon Anvil', ...attrs });

/** At the head of a page, on the screens whose bar has no room for it. */
export const pageLogo = () => logo('words', { class: 'logo is-words is-page' });
