/**
 * World as a top-level mode - the prep bench.
 *
 * It listens for one thing only, the DM's own monsters and items arriving,
 * and puts back whatever was being typed. Nothing a player does redraws it:
 * a half-typed monster search matters more here. The lens module keeps
 * its own scratch (searches, encounter picks, loot seeds) at module level,
 * so leaving and returning loses nothing.
 */

import { el, keeping } from '../../core/store.js';
import * as live from '../../core/live.js';
import * as world from './world.js';
import { DM_CUSTOM, dmData, makeCtx } from './shared.js';

export const title = 'World';

let unsubscribe = null;

export async function render(root) {
  const feed = live.fromHere();
  await dmData();
  const box = el('div', {});
  root.append(box);
  const draw = () => world.render(box, makeCtx({ redraw: draw }));
  draw();

  const left = () => root.dataset.rendered !== 'dm-world';
  if (left()) return;
  if (unsubscribe) unsubscribe();
  unsubscribe = feed.subscribe([...DM_CUSTOM, 'custom-spells'], async () => {
    if (left()) { unsubscribe?.(); unsubscribe = null; return; }
    await dmData();
    if (!left()) keeping(box, draw);
  });
}
