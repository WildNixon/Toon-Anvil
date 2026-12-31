/**
 * What a hero's table counts, on that hero's own screens: how high each count
 * stands, what it means there, and what it does to the numbers. The number is
 * the DM's to move, so nothing here is pressed. The DM's half, with plus and
 * minus, is modes/dm/counting.js.
 */

import { el, getState } from '../core/store.js';
import { countsOn, fallsSays } from '../core/trackers.js';

/** The counts of this hero and of the whole table, as this screen was sent them. */
export const countsOf = (heroId, { tableRules, ruleCounts } = getState()) => countsOn(tableRules, heroId, ruleCounts);

const doing = (c) => c.does.join(', ').replace(/^./, (x) => x.toUpperCase());

/** How full it is. The number stands beside it, so this is only a picture. */
export function gauge(n, top) {
  const bar = el('span', { class: 'count-bar', 'aria-hidden': 'true' }, el('span', {}));
  bar.firstChild.style.width = `${top ? Math.min(100, Math.round((n / top) * 100)) : 0}%`;
  return bar;
}

/** The panel "Counts", or nothing while the table counts nothing. */
export function countsPanel(heroId, frame = 'panel rivets') {
  const list = countsOf(heroId);
  if (!list.length) return null;
  return el('section', { class: `${frame} counts`, 'aria-label': 'Counts' }, el('h3', {}, 'Counts'),
    ...list.map((c) => el('div', { class: 'count', 'data-count': c.rule.id },
      el('div', { class: 'count-head' }, el('strong', {}, c.rule.name), el('span', { class: 'count-at' }, `${c.n} of ${c.top}`)),
      gauge(c.n, c.top),
      c.height?.says ? el('p', { class: 'count-says' }, c.height.says) : null,
      c.does.length ? el('p', { class: 'count-does' }, `${doing(c)}.`) : null,
      c.rule.says ? el('p', { class: 'fine muted' }, c.rule.says) : null,
      el('p', { class: 'fine muted' }, [c.rule.on === 'table' ? 'One count for the whole table.' : '', fallsSays(c.rule)].filter(Boolean).join(' ') || null))),
    el('p', { class: 'fine muted' }, `Your DM moves ${list.length > 1 ? 'these' : 'this'}.`));
}

/** One line for each count that does something now: "Dread 3 of 5: -5 to checks, Speed -10 feet". */
export const countNotes = (heroId) => countsOf(heroId).filter((c) => c.does.length).map((c) => el('p', { class: 'hero-note count-note' },
  el('strong', {}, `${c.rule.name} ${c.n} of ${c.top}: `), `${c.does.join(', ')}.`));

/** What to tell a player whose own count was moved, or null: "Dread: 2 to 3. Shaken." `was` and `now` are the counts of the store. */
export function movedSays(heroId, was, now, rules = getState().tableRules) {
  if (!was || !now) return null;
  const before = new Map(countsOn(rules, heroId, was).map((c) => [c.rule.id, c]));
  const said = countsOn(rules, heroId, now).filter((c) => before.has(c.rule.id) && before.get(c.rule.id).n !== c.n)
    .map((c) => `${c.rule.name}: ${before.get(c.rule.id).n} to ${c.n}.${c.height?.says ? ` ${c.height.says}` : ''}`);
  return said.join(' ') || null;
}
