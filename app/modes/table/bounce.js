/**
 * A thumb that bounces, on a phone. What a tap opens stands in the same place as what
 * was tapped, so the second half of a double tap would press something nobody has read:
 * the button that throws the dice, or the row that opens the next sheet.
 *
 * `opens(fn)` is for a button that opens something. A tap that follows it at once and in
 * the same place goes nowhere. One somewhere else is meant, and so is one with the keys.
 */

const BOUNCE_MS = 450;           // as in ui/taps.js
const THUMB = 40;                // px: about as far as a bouncing thumb slides

let tap = null;                  // the tap that is being answered: { x, y, at }
let under = null;                // the tap that opened what is on the screen now

// `detail` is 0 for a key and for a press by the app itself: they have no place.
globalThis.addEventListener?.('click', (e) => {
  if (under && e.detail && e.timeStamp - under.at < BOUNCE_MS && Math.hypot(e.clientX - under.x, e.clientY - under.y) < THUMB) {
    e.preventDefault();
    e.stopImmediatePropagation();
    return;
  }
  under = null;
  tap = e.detail ? { x: e.clientX, y: e.clientY, at: e.timeStamp } : null;
}, true);

// With Back in between, the same place is something else again, and the next tap is meant.
globalThis.addEventListener?.('popstate', () => { under = null; });

/** `fn` opens something under the thumb that taps now. */
export const opens = (fn) => (...a) => { under = tap; return fn(...a); };
