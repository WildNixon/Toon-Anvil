/**
 * The way through Build, in eight steps.
 *
 * Every panel says which step it belongs to with `data-step`. On a wide screen
 * they all stand on one page and the bar jumps to them. On a phone one step is
 * open at a time. Either can be had on both, and this browser remembers it.
 */

import { el } from '../../core/store.js';
import { draw } from './bench.js';

export const STEPS = [['class', 'Class'], ['origin', 'Origin'], ['scores', 'Scores'], ['skills', 'Skills'],
  ['feats', 'Feats'], ['equipment', 'Equipment'], ['spells', 'Spells'], ['ready', 'Ready']];
const KEY = 'toonanvil.build.steps';
const NARROW = '(max-width: 720px)';

let here = { id: null, step: null };
let watching = null;

function oneAtATime() {
  let said = null;
  try { said = localStorage.getItem(KEY); } catch { /* private mode */ }
  if (!watching) {
    watching = matchMedia(NARROW);
    watching.addEventListener('change', () => draw());
  }
  return said ? said === 'one' : watching.matches;
}

function setOne(on) {
  try { localStorage.setItem(KEY, on ? 'one' : 'all'); } catch { /* until the page is closed */ }
  draw();
}

const inStep = (root, step) => [...root.children].filter((n) => n.dataset.step === step);
const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

/**
 * Put the bar in, and show the step that is open. `owed` is what is still to
 * choose, [{ key, text }], and `notes` a word about a step that owes nothing.
 */
export function layOut(root, before, { id, owed, notes = {}, fresh }) {
  const there = STEPS.filter(([key]) => inStep(root, key).length);
  // Where a question is answered says whose step it is: nobody keeps a list.
  const stepOf = (key) => there.map(([s]) => s).find((s) => s === key || inStep(root, s)
    .some((n) => n.dataset.choice === key || [...n.querySelectorAll('[data-choice]')].some((x) => x.dataset.choice === key)));
  const count = {};
  for (const q of owed) { const s = stepOf(q.key) || 'ready'; (count[s] ||= []).push(q); }

  const one = oneAtATime();
  if (here.id !== id || !there.some(([s]) => s === here.step)) {
    here = { id, step: fresh ? 'class' : there.map(([s]) => s).find((s) => count[s]) || 'ready' };
  }
  root.classList.toggle('is-stepped', one);

  const bar = el('nav', { class: 'steps', 'aria-label': 'Steps of Build' });
  const row = el('ol', { class: 'steps-row' });
  for (const [key, name] of there) {
    // "2 more skills" is one line in the list and two things to pick.
    const n = (count[key] || []).reduce((sum, q) => sum + (parseInt(q.text, 10) || 1), 0);
    const said = key === 'ready' ? (owed.length ? `${owed.length} open` : 'done') : n ? count[key][0].said || `${n} to choose` : notes[key] || 'done';
    const now = one && here.step === key;
    row.append(el('li', {}, el('button', { type: 'button', class: `step${n || (key === 'ready' && owed.length) ? ' is-open' : ''}`,
      ...(now ? { 'aria-current': 'step' } : {}),
      onClick: () => (n && !one ? goTo(root, count[key][0].key, true) : openStep(root, key)) },
    el('span', { class: 'step-name' }, name), el('span', { class: 'step-said' }, said))));
  }
  bar.append(row, el('button', { type: 'button', class: 'act ghost small steps-how', onClick: () => setOne(!one) },
    one ? 'All on one page' : 'One step at a time'));
  before.before(bar);

  if (!one) return;
  for (const [key] of there) for (const n of inStep(root, key)) n.hidden = key !== here.step;
  const i = there.findIndex(([s]) => s === here.step);
  const [back, next] = [there[i - 1], there[i + 1]];
  root.append(el('div', { class: 'steps-foot' },
    back ? el('button', { type: 'button', class: 'act ghost', onClick: () => openStep(root, back[0]) }, `Back: ${back[1]}`) : el('span', {}),
    next ? el('button', { type: 'button', class: 'act', onClick: () => openStep(root, next[0]) }, `Next: ${next[1]}`) : null));
}

/** Open a step, or go to it on the page, and put the keyboard at its top. */
export function openStep(root, step) {
  here.step = step;
  if (root.classList.contains('is-stepped')) draw();
  const panel = inStep(root, step)[0];
  const head = panel?.querySelector('h3') || panel;
  if (!head) return;
  head.tabIndex = -1;
  head.focus({ preventScroll: true });
  const bar = root.classList.contains('is-stepped') ? root.querySelector('.steps') : panel;
  bar.scrollIntoView({ block: 'start', behavior: still() ? 'auto' : 'smooth' });
}

/** Take the reader to a question, and put the keyboard there too. */
export function goTo(root, key, quiet = false) {
  const find = () => [...root.querySelectorAll('[data-choice]')].find((n) => n.dataset.choice === key);
  const step = find()?.closest('[data-step]')?.dataset.step || (STEPS.some(([s]) => s === key) ? key : null);
  if (!step) return;
  if (here.step !== step) { here.step = step; if (root.classList.contains('is-stepped')) draw(); }
  const at = find();
  if (!at) { openStep(root, step); return; }
  // The control itself, to the middle: the bars stick to the top of the page
  // and would cover a heading scrolled up there.
  const control = at.querySelector(':is(select, input, button):enabled') || at;
  control.scrollIntoView({ block: 'center', behavior: quiet && !still() ? 'smooth' : 'auto' });
  control.focus({ preventScroll: true });
}

/** After a new hero is made, or a level taken: work out again where to begin. */
export const startOver = () => { here = { id: null, step: null }; };
