/** Pack: what this hero carries. Drawn by modes/sheet/sheet.js, which knows what each thing does to the numbers. */
import { renderAs } from '../sheet/sheet.js';
import { getState } from '../../core/store.js';
import { isPhone } from '../../ui/layers.js';
import { noHero, packPhone } from './phone.js';

export const title = 'Pack';
export function render(root) {
  const { character, derived } = getState();
  // sheet.js asks a phone's own layout only for a hero. One that comes, or a window that turns, draws this anew (app.js).
  if (isPhone() && !(character && derived)) { root.replaceChildren(noHero()); return null; }
  return renderAs(root, 'pack', null, packPhone);
}
