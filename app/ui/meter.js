/**
 * What the helper has cost this evening, in the bar at the top of the DM's
 * page: "Helper: 14 cents of $1.00 tonight". It is there once there is a key
 * or something was spent, and never on a player's page.
 *
 * An evening ends by the server's clock and by nobody's press, so it looks
 * again now and then.
 */

import { capabilities, onSpent, spendSummary } from '../core/providers.js';
import { el } from '../core/store.js';
import { go } from '../app.js';

const LOOK_MS = 5 * 60 * 1000;
const PAID = ['anthropic', 'openai', 'openrouter'];
let host = null;
let asked = 0;

const amount = (cents) => (cents >= 100 ? `$${(cents / 100).toFixed(2)}` : cents > 0 && cents < 0.1 ? 'less than 0.1 cents'
  : `${Number(cents.toFixed(cents < 10 ? 1 : 0))} ${Number(cents.toFixed(1)) === 1 ? 'cent' : 'cents'}`);
/** The words of it, or '' when there is nothing to say. */
export function meterWords(spend, hasKey) {
  const { eveningSpent = 0, eveningCents = null } = spend?.limits || {};
  if (!spend?.limits || (!hasKey && !eveningSpent && !spend.cents)) return '';
  return `Helper: ${amount(eveningSpent)}${eveningCents === null ? '' : ` of $${(eveningCents / 100).toFixed(2)}`} tonight`;
}

async function look() {
  if (!host?.isConnected || host.hidden) return;
  const mine = asked += 1;
  const [spend, caps] = await Promise.all([spendSummary(), capabilities()]);
  if (mine !== asked) return;
  const words = meterWords(spend, PAID.some((s) => caps.providers?.[s]?.configured));
  const { eveningSpent = 0, eveningCents = null } = spend?.limits || {};
  if (!words) { host.replaceChildren(); return; }
  const full = eveningCents !== null && eveningSpent >= eveningCents;
  if (host.textContent === words) return;
  host.replaceChildren(el('button', { type: 'button', class: full ? 'is-full' : null, 'data-keep': 'meter', title: 'What was spent, and the limits, are in Settings', onClick: () => go('settings/keys') }, words));
}

/** It is on the page. Called with every change of the menu. */
export function show(into) {
  const first = host !== into;
  host = into;
  if (first || !host.firstChild) look();
}
onSpent(look);
setInterval(look, LOOK_MS);
