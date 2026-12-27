/**
 * The counts of the table with plus and minus, for the DM's screens: the page
 * Mechanics under an open rule, and the Screen's Campaign tab. What a count is
 * stands in core/trackers.js, and a press is stepCount() in core/ruledesk.js.
 */

import { el, toast } from '../../core/store.js';
import { calledAt, countsHere, fallsSays, heightAt, topOf } from '../../core/trackers.js';

/** Move one, and say so when that brings another height. */
export async function press(campaign, rule, hero, by, { fight = null } = {}) {
  try {
    const { stepCount } = await import('../../core/ruledesk.js');     // not before somebody presses: the Screen draws without it
    const { from, to } = await stepCount(campaign, rule, hero?.id ?? null, by, { fight });
    const [was, is] = [heightAt(rule, from), heightAt(rule, to)];
    const who = hero ? `${hero.name}, ` : '';
    if (was !== is) toast(`${who}${rule.name} ${to}: ${is?.says || 'no height any more'}`, 'ok');
    return true;
  } catch (err) { toast(err.message || String(err), 'bad'); return false; }
}

/** One count with a line for each hero, or one for the table. `step(rule, hero, by)` is the press. */
export function countRows({ rule, rows }, step) {
  const button = (r, by) => {
    const words = `${rule.name}, ${r.hero ? `${r.hero.name}, ` : ''}one ${by > 0 ? 'more' : 'less'}`;
    return el('button', { type: 'button', class: 'act ghost small', 'aria-label': words, 'data-keep': `count:${rule.id}:${r.hero?.id || 'table'}:${by}`,
      disabled: (by > 0 ? r.n >= topOf(rule) : r.n <= 0) || null, onClick: () => step(rule, r.hero, by) }, by > 0 ? '+' : '\u2212');
  };
  return rows.map((r) => el('div', { class: 'count-row', 'data-hero': r.hero?.id || 'table' },
    el('span', { class: 'grow' }, el('strong', {}, r.hero?.name || 'The whole table'),
      r.height || r.does.length ? el('small', {}, [calledAt(r.height), r.does.join(', ')].filter(Boolean).join(': ')) : null),
    el('span', { class: 'count-step' }, button(r, -1), el('strong', { class: 'count-at', 'aria-live': 'polite' }, String(r.n), el('small', {}, ` of ${r.top}`)), button(r, 1))));
}

/** Every count in use, the DM's secret ones with them, each under its name. */
export const allCounts = ({ tableRules, ruleCounts }, heroes, step, more = () => null) => countsHere(tableRules, heroes, ruleCounts, { secret: true })
  .map((c) => el('div', { class: 'count', 'data-count': c.rule.id },
    el('div', { class: 'count-head' }, el('strong', {}, c.rule.name), c.rule.secret ? el('span', { class: 'chip warn' }, 'Only you see this') : null, more(c.rule)),
    fallsSays(c.rule) ? el('p', { class: 'fine muted' }, fallsSays(c.rule)) : null,
    c.rows.length ? countRows(c, step) : el('p', { class: 'fine muted' }, 'No hero here has it.')));
