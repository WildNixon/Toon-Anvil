/**
 * Healing somebody: a spell, a potion that is poured into another, and a
 * paladin's Lay On Hands.
 *
 * Who gets it is asked before anything is spent, and then it is rolled. The
 * hit points go through the same door as an effect (core/hand.js), so they
 * arrive once, on the sheet of whoever it was for.
 */

import { el, getState } from '../../core/store.js';
import { liveRecord } from '../../ui/components/liveside.js';
import * as session from '../../core/session.js';
import { saveWorked } from '../../app.js';
import { newTap, oneAtATime, secondTap } from '../../ui/taps.js';

const effects = () => import('../../ui/components/effects.js').then(async (m) => { await m.ready(); return m; });
const live = () => (session.isOpen() ? liveRecord() : null);

const MANY = { two: 2, three: 3, four: 4, five: 5, six: 6, ten: 10 };
/** How many a healing spell reaches: "up to six creatures". */
export const reaches = (spell) => MANY[/\bup to (\w+) creatures\b/i.exec(spell.text || '')?.[1].toLowerCase()] || 1;

/** Who gets it: { to, amount }, 'off' or 'nobody'. */
export const healWho = async (name, how) => (await effects()).healWho(getState().character.id, name, { live: live(), ...how });
export const heal = async (to, amount, name) => (await effects()).heal({ by: getState().character.id, to, amount, name });

const LAY = 'Lay On Hands';

/** The button under the pool. How much, and for whom; then the points are gone. */
export function handsButton(d, draw) {
  const pool = d.resources.find((r) => r.name === LAY);
  if (!pool) return null;
  return el('button', { type: 'button', class: 'act ghost lay-on-hands', disabled: !pool.current, onClick: () => {
    if (!secondTap('hands')) oneAtATime('hands', () => layOnHands(pool.current)).finally(() => { newTap('hands'); draw(); });
  } }, 'Heal with Lay On Hands');
}

async function layOnHands(left) {
  const said = await healWho(LAY, { left, alone: null, says: 'A touch, as a Bonus Action. 5 of the points can end Poisoned instead: take those off by hand.' });
  if (!said?.to) return;
  const saved = await saveWorked((c, d) => {
    const now = d.resources.find((r) => r.name === LAY)?.current || 0;
    if (now < said.amount) throw new Error(`Only ${now} left in ${LAY}`);
    c.resourceState = { ...(c.resourceState || {}), [LAY]: now - said.amount };
  });
  if (saved) await heal(said.to, said.amount, LAY);
}
