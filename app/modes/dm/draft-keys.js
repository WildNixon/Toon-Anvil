/**
 * A draft that waits for the DM, wherever it stands: how it was made, three
 * buttons, and their keys.
 *
 *   Enter   keep it          R   another one          Esc   throw it away
 *
 * The keys work only while the draft has the hand, which is when the focus is
 * on it or in it. Never while somebody types, and Enter on a button is that
 * button. Nothing else on the desk has these three: desk-keys.js has none of
 * them, and what Esc shuts elsewhere (ui/beside.js, the lists at the top) is
 * left alone, for the draft takes the key first.
 */

import { el } from '../../core/store.js';
import { inCents } from '../../core/providers.js';
import { typing } from './desk-keys.js';

const seconds = (ms) => (ms < 1500 ? 'a second' : `${Math.round(ms / 1000)} seconds`);

/** "Quick, 2 seconds, 0.1 cents. Made from your question." Null for one from before this was written down. */
export function madeLine(made) {
  if (!made?.rung) return null;
  const price = made.cents === undefined ? 'nobody says for how much' : made.about ? inCents(made.cents) : inCents(made.cents).replace(/^about /, '');
  return el('p', { class: 'muted fine draft-made' }, el('span', { class: 'chip' }, made.rung), made.ms === undefined ? '' : ` In ${seconds(made.ms)}, ${price}.`,
    made.from ? ` Made from ${made.from}.` : '');
}

const button = (words, key, onClick, { kind = 'ghost small', name, keep, off = false }) => el('button', { type: 'button', class: `act ${kind}`, 'aria-label': `${words} ${name}`, 'aria-keyshortcuts': key,
  'data-keep': keep, disabled: off || null, onClick }, words, ' ', el('kbd', { 'aria-hidden': 'true' }, key === 'Escape' ? 'Esc' : key));

/** Make `node` such a draft. `key` finds it again after a redraw. Without `another` there is no such button. */
export function asDraft(node, { key, name, keep, another = null, drop, more = [], busy = false }) {
  const does = { Enter: keep, r: busy ? null : another, Escape: drop };
  node.classList.add('is-draft');
  for (const [k, v] of Object.entries({ tabindex: '0', role: 'group', 'aria-label': `A draft: ${name}`, 'data-draft': key, 'data-keep': `draft:${key}` })) node.setAttribute(k, v);
  node.append(el('div', { class: 'btnrow' }, button('Keep', 'Enter', keep, { kind: 'small', name, keep: `draft:keep:${key}` }),
    another ? button('Another', 'R', another, { name, keep: `draft:another:${key}`, off: busy }) : null,
    button('Throw away', 'Escape', drop, { name, keep: `draft:drop:${key}` }), ...more));
  node.addEventListener('keydown', (e) => {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || typing(e.target)) return;
    const what = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (!Object.hasOwn(does, what) || (what === 'Enter' && e.target !== node)) return;
    e.preventDefault();
    e.stopPropagation();
    // A key held down is one press.
    if (!e.repeat) does[what]?.();
  });
  return node;
}
