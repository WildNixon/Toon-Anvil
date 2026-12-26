/**
 * HOUSE RULES AT THIS TABLE - what a player may read of the rules the DM plays
 * by. The server has left out what is secret, so this page can only say what
 * the DM has shown: it never says that everything else is as the book has it.
 *
 * The families are the DM's page's own (byFamily in core/tablerules.js).
 */

import { el, getState, inWords, watch } from '../../core/store.js';
import { query } from '../../core/events.js';
import { byFamily, shownRules, valueSays } from '../../core/tablerules.js';
import { loadSheet, showSheet } from '../../ui/kit.js';

const LATELY = 5;

/** One rule, in the words of the player who has to play by it. */
export function ruleSays(r, names = new Map()) {
  if (!r.state.on) return { name: r.offName || `No ${r.name.replace(/^./, (c) => c.toLowerCase())}`, says: `This rule of the book is not used here: ${r.says}` };
  // Of a rule of the book only what is different here, and the book's own words as the book's.
  const book = r.source?.from === 'srd';
  const set = r.settings.filter((s) => s.press && !s.dm && (!book || s.differs)).map((s) => `${s.says}: ${valueSays(s, s.now)}.`);
  const here = book && set.length ? [`By the book: ${r.says}`, 'At this table:', ...set] : [r.says, ...set];
  const who = (ids) => inWords((ids || []).map((id) => names.get(id)).filter(Boolean));
  const [only, not] = [who(r.state.only), who(r.state.not)];
  return { name: r.name, says: [...here, r.tells, only ? `Only for ${only}.` : '', not ? `Not for ${not}.` : ''].filter(Boolean).join(' ') };
}

function body(rules, lines) {
  if (rules === undefined) return [el('p', {}, 'The rules of the table have not arrived yet.')];
  const shown = shownRules(rules);
  const names = new Map((getState().characters || []).map((c) => [c.id, c.name]));
  return [
    el('p', { class: 'house-sum' }, `Rules your DM has shown you: ${shown.length || 'none'}.`),
    ...(shown.length ? byFamily(rules, shown) : []).map((g) => el('details', { class: 'house-family', open: true },
      el('summary', {}, el('span', { class: 'house-name' }, g.name), el('span', { class: 'house-count' }, String(g.rules.length))),
      ...g.rules.map((r) => {
        const { name, says } = ruleSays(r, names);
        return el('p', { class: 'house-rule' }, el('strong', {}, name), el('span', {}, says));
      }))),
    ...(lines.length ? [el('h4', {}, 'What changed lately'), el('ul', { class: 'house-lately' },
      lines.map((e) => el('li', {}, `${e.payload?.day ? `Day ${e.payload.day}: ` : ''}${e.summary}.`)))] : []),
  ];
}

/** The page, over whatever is on the screen. It follows the table while it is open. */
export async function openHouseRules() {
  await loadSheet('./modes/sheet/houserules.css').catch(() => {});
  const host = el('div', { class: 'house' });
  let lines = [];
  const paint = () => host.replaceChildren(...body(getState().tableRules, lines));
  const read = async () => {
    const all = await query({ type: ['rule_changed'] }).catch(() => []);
    lines = all.filter((e) => getState().tableRules?.get(e.payload?.rule)).slice(-LATELY).reverse();
    paint();
  };
  const stop = watch('tableRules', () => { paint(); read(); });
  paint();
  read();
  const shut = showSheet('House rules at this table', () => host);
  // It is read from its top: the focus stands on the heading, not on Close at the end.
  const sheet = host.closest('.action-sheet');
  const head = sheet?.querySelector('h3');
  if (head) { head.tabIndex = -1; head.focus({ preventScroll: true }); sheet.scrollTop = 0; }
  try { return await shut; } finally { stop?.(); }
}
