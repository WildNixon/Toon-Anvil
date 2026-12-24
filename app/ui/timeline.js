/**
 * The timeline as a list, for the DM's Story and a player's Party screen. What
 * is in it is worked out in core/timeline.js.
 */

import { el, getState } from '../core/store.js';
import { calendarOf, dayWords } from '../core/calendar.js';

const SIDES = { all: 'All', history: 'History', played: 'Played', coming: 'Coming' };
export const STEP = 20;

/** A line of the Story: whose it is, and what it says. */
export function heroSay(ev) {
  const hero = (getState().characters || []).find((c) => c.id === ev.characterId)?.name;
  return hero && ev.type !== 'region_moved' ? `${hero}: ${ev.summary || ''}` : ev.summary || '';
}

/**
 * The list, for either side of the table: chips for its parts, and as much of
 * it around today as `view` says. Five hundred rows are never all drawn.
 */
export function timelineList(all, { campaign, view: v, repaint, own, none }) {
  const cal = calendarOf(campaign);
  const list = v.side === 'all' ? all : all.filter((x) => x.side === v.side);
  const pick = (side) => { Object.assign(v, { side, before: STEP, after: STEP }); repaint(); };
  const chips = el('div', { class: 'btnrow timeline-sides', role: 'group', 'aria-label': 'Which part' },
    Object.entries(SIDES).map(([side, label]) => el('button', { class: 'act ghost small', type: 'button', 'aria-pressed': String(v.side === side),
      'data-keep': `timeline:side:${side}`, onClick: () => pick(side) }, label)));
  if (!list.length) return [chips, el('p', { class: 'muted fine' }, none)];
  // Where the list is cut into what was and what comes.
  const coming = list.findIndex((x) => x.side === 'coming');
  const cut = coming < 0 ? list.length : coming;
  const from = Math.max(0, cut - v.before);
  const to = Math.min(list.length, cut + v.after);
  const more = (label, key, n) => el('button', { class: 'act ghost small', type: 'button', 'data-keep': `timeline:${key}`,
    onClick: () => { v[key] += STEP * 3; repaint(); } }, `${label}: ${n} more`);
  const rows = [];
  let said = null;
  for (let i = from; i <= to; i += 1) {
    if (i === cut && v.side !== 'history') {
      rows.push(el('li', { class: 'is-today' }, el('span', { class: 'timeline-when' }, 'Today'), el('strong', {}, dayWords(cal, Number(campaign.day) || 1))));
      said = null;
    }
    if (i === to) break;
    const x = list[i];
    rows.push(el('li', { class: x.page ? '' : `is-played is-${x.mark}` },
      el('span', { class: 'timeline-when' }, x.when === said ? el('span', { class: 'vh' }, x.when) : x.when),
      x.page ? own(x.page) : el('span', { class: 'grow' }, x.text)));
    said = x.when;
  }
  return [chips, from ? more('Earlier', 'before', from) : null, el('ol', { class: 'timeline-rows' }, rows),
    to < list.length ? more('Later', 'after', list.length - to) : null];
}
