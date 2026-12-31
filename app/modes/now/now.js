/** Now: what this player can do this moment. Drawn by modes/sheet/sheet.js, which holds the hero's rolls; on a phone modes/fight/phone.js lays them out. */
import { renderAs } from '../sheet/sheet.js';
import { phone } from '../fight/phone.js';

export const title = 'Now';
export const render = (root) => renderAs(root, 'now', null, phone);
