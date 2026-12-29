/**
 * The Back button of a phone, for what lies on top of a screen: a page behind a
 * door, a sheet, a command that is ready. Back takes the top one off, and only
 * with nothing on top does it leave the screen.
 *
 * A layer has a line in the browser's history, on the same address, so nothing
 * that listens for the address hears of it. One that is shut by its own button
 * leaves its line behind: taking it back at once would race with a button that
 * shuts a sheet and opens another screen. The next layer uses that line, and Back
 * walks over it.
 *
 * Only for a player on a phone. Anywhere else a layer is shut by its button. Where
 * there is no page at all (the tests that read a screen's sums), nothing is a phone.
 */

import * as session from '../core/session.js';

const narrow = globalThis.matchMedia?.('(max-width: 980px)');
/** Is this a player with a phone (or a small tablet) in hand? The DM's desk stays as it is. */
export const isPhone = () => Boolean(narrow?.matches) && !session.isDm();
export const onTurned = (fn) => narrow?.addEventListener('change', fn);

let layers = [];                 // { depth, shut }, the top one last
const depthNow = () => Number(globalThis.history?.state?.layer) || 0;
let at = depthNow();
let hash = globalThis.location?.hash;
let walking = false;             // off a line that nobody uses, back to the screen under it

/** Put one on top. `shut` is called when Back takes it off. What this returns takes it off the list, and says nothing. */
export function layer(shut) {
  if (!isPhone()) return () => {};
  // One left open on another screen has no line here to stand on.
  const top = Math.max(0, ...layers.map((x) => x.depth).filter(Number.isFinite));
  let depth = depthNow();
  if (depth <= top) {
    depth = top + 1;
    history.pushState({ layer: depth }, '', location.href);
    at = depth;
  }
  const one = { depth, shut };
  layers.push(one);
  return () => { layers = layers.filter((x) => x !== one); };
}

globalThis.addEventListener?.('popstate', () => {
  const depth = depthNow();
  const was = at;
  at = depth;
  const top = () => layers.at(-1)?.depth || 0;
  if (location.hash !== hash) {
    hash = location.hash;
    // Another screen. What is still open there belongs to no line of it.
    for (const one of layers) one.depth = Infinity;
    if (depth) { walking = true; history.back(); }
    return;
  }
  if (walking) {
    walking = depth > top();
    if (walking) history.back();
    return;
  }
  // What lies on this screen first. What was left on another one goes only when nothing else does.
  const over = layers.filter((x) => x.depth > depth);
  const here = over.filter((x) => Number.isFinite(x.depth));
  const off = (here.length ? here : over).reverse();
  layers = layers.filter((x) => !off.includes(x));
  for (const one of off) one.shut();
  if (off.length) return;
  if (depth > was) { walking = true; history.back(); }        // forward, onto a line of something shut
  else if (was > depth) history.back();
});
