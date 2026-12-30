/**
 * THE SCREEN STAYS AWAKE while a session runs, on the DM's own computer.
 *
 * A browser lets a page ask for this where it is served from this computer or
 * over https, and takes it back whenever the page is out of sight. So it is
 * asked for again when the page is back, and let go when the table closes.
 * Where a browser has no such thing nothing is asked, and Settings says so.
 *
 * On at the start, and off for whoever turns it off: this device's choice.
 */

import * as session from './session.js';

const KEY = 'toonanvil.awake';

export const canStayAwake = () => typeof navigator !== 'undefined' && typeof navigator.wakeLock?.request === 'function';
export const wantsAwake = () => { try { return localStorage.getItem(KEY) !== 'off'; } catch { return true; } };
export function setAwake(on) {
  try { if (on) localStorage.removeItem(KEY); else localStorage.setItem(KEY, 'off'); } catch { /* until the page is loaded again */ }
  return keepAwake();
}

let lock = null;          // what the browser gave
let asking = null;        // while it is asked
export const isHeld = () => Boolean(lock);

const should = () => canStayAwake() && wantsAwake() && session.isOpen() && session.started() && session.isDm() && !document.hidden;

/** Ask for it or let it go, by how things stand now. Never throws: a screen that goes dark is no reason to stop. */
export async function keepAwake() {
  while (asking) await asking;             // eslint-disable-line no-await-in-loop
  if (should() && !lock) {
    // A battery that is low refuses. It is asked again when the page is back in sight.
    asking = navigator.wakeLock.request('screen').then((got) => {
      lock = got;
      got.addEventListener?.('release', () => { if (lock === got) lock = null; });
    }, () => {}).finally(() => { asking = null; });
    await asking;
  }
  if (lock && !should()) {
    const was = lock;
    lock = null;
    await was.release().catch(() => {});
  }
  return isHeld();
}

// The rest is told by app.js, with everything that changes about the table.
document.addEventListener('visibilitychange', keepAwake);
