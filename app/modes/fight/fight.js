/** The encounter room. modes/sheet/sheet.js holds the hero's rolls and hands them over; room.js lays them out. */
import { renderAs } from '../sheet/sheet.js';
import { room } from './room.js';

export const title = 'Fight';
export const render = (root) => renderAs(root, 'fight', room);
