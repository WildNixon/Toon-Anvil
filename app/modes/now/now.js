/** Now: what this player can do this moment. Drawn by modes/sheet/sheet.js, which holds the hero's rolls. */
import { renderAs } from '../sheet/sheet.js';

export const title = 'Now';
export const render = (root) => renderAs(root, 'now');
