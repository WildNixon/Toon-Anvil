/**
 * "Critical hit", beside a number of damage that is typed in by hand.
 *
 * Only for a hero who is at 0 hit points: there a critical hit counts as two failed
 * death saves and not one (SRD 5.2.1). Everywhere else its dice are in the number
 * already, and a box that changes nothing is a question for nothing.
 */
import { el } from '../core/store.js';

export function critTick(hero, name, keep) {
  if (!(hero?.hp?.max > 0) || hero.hp.current > 0 || hero.deathSaves?.failures >= 3) return { node: null, take: () => false };
  const box = el('input', { type: 'checkbox', 'data-keep': keep, 'aria-label': `Critical hit on ${name}` });
  return {
    node: el('label', { class: 'crit-tick', title: 'Two failed death saves, not one. A hit from within 5 feet is a critical hit on somebody who is down.' }, box, 'Critical hit'),
    /** Whether it was ticked. It belonged to that hit, not to the next. */
    take() { const on = box.checked; box.checked = false; return on; },
  };
}
