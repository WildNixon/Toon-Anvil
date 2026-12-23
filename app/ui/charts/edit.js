/**
 * Changing a value on the chart itself.
 *
 * Three hands on one number: drag the handle, press the arrow keys on it, or
 * type. All three move a DRAFT that only this screen sees; letting go, Enter
 * or walking away saves it once, and Escape puts it back. If the save fails
 * the old value returns, with a word about it.
 *
 * The draft lives here, not in the elements. The screens rebuild on every
 * change anywhere at the table, so the chart under somebody's finger may be
 * replaced several times during one drag; each new one picks the drag up.
 */

import { el } from '../../core/store.js';
import { clamp, keepFocus, num } from './frame.js';

const sessions = new Map();

const places = (step) => (String(step).split('.')[1] || '').length;

function snap(v, { min, max, step }) {
  const to = min + Math.round((v - min) / step) * step;
  return clamp(+to.toFixed(places(step)), min, max);
}

/** Drop drafts nobody can see any more: the screen moved on. */
function sweep() {
  for (const [key, q] of sessions) {
    if (q.view && !q.view.slider.isConnected && !q.saving && !q.dragging
      && Date.now() - q.seen > 5000) sessions.delete(key);
  }
}

/**
 * @param {string} key    the same for the same value across redraws
 * @param {object} o      row, value, edit {min, max, step, label, onCommit,
 *   valueText?}, text(v) for the words, changed() to redraw,
 *   toValue(event) for the pointer; dragOnly when a tap must change nothing
 * @returns {{slider, input, word, value()}}  `value()` is what to draw now
 */
export function editor(key, { row, value, edit, text, changed, toValue, target = null, dragOnly = false }) {
  sweep();
  const span = { min: num(edit.min, 0), max: num(edit.max, 100), step: num(edit.step, 1) || 1 };
  const name = String(edit.label ? edit.label(row) : row.label);
  const q = sessions.get(key) || { draft: null, typed: null, pending: null, saving: 0,
    dragging: false, chain: Promise.resolve(), message: '' };
  sessions.set(key, q);
  q.seen = Date.now();
  q.base = num(value);
  if (!q.saving) q.pending = null;

  const now = () => q.draft ?? q.pending ?? q.base;
  const words = () => String(edit.valueText ? edit.valueText(row, now()) : text(now()));

  const slider = target || el('div', { class: 'chart-handle' });
  slider.setAttribute('role', 'slider');
  slider.setAttribute('tabindex', '0');
  slider.setAttribute('aria-label', name);
  slider.setAttribute('aria-valuemin', span.min);
  slider.setAttribute('aria-valuemax', span.max);
  const input = el('input', {
    type: 'number', class: 'chart-typed', min: span.min, max: span.max, step: span.step,
    // A phone's decimal pad has no minus sign.
    inputmode: span.min < 0 ? 'text' : 'decimal', 'aria-label': `${name} value`,
    value: q.typed ?? now(),
  });
  const word = el('div', { class: 'chart-word', role: 'status' });

  const refresh = (quiet = false) => {
    slider.setAttribute('aria-valuenow', now());
    slider.setAttribute('aria-valuetext', words());
    slider.classList.toggle('is-draft', q.draft !== null);
    input.classList.toggle('is-draft', q.draft !== null);
    if (q.saving) slider.setAttribute('aria-busy', 'true'); else slider.removeAttribute('aria-busy');
    if (q.typed === null) {
      if (Number(input.value) !== now()) input.value = now();
      // Only what was TYPED is for `keeping` to carry over a redraw.
      input.defaultValue = now();
    }
    word.textContent = q.draft !== null && !q.dragging ? 'Enter saves, Esc puts it back' : q.message;
    word.hidden = !word.textContent;
    if (quiet !== true) changed();
  };
  const move = (v) => { q.message = ''; q.typed = null; q.draft = snap(v, span); refresh(); };
  const cancel = () => { q.draft = null; q.typed = null; q.dragging = false; refresh(); };
  const commit = () => {
    const v = q.draft;
    q.draft = null;
    q.typed = null;
    if (v === null || v === (q.pending ?? q.base)) { q.view.refresh(); return q.chain; }
    q.pending = v;
    q.saving += 1;
    const { row: on, edit: how } = q.view;
    const mine = q.chain.then(() => how.onCommit(on, v)).then((ok) => {
      if (ok === false) throw new Error('refused');
      q.base = v;
    }).catch(() => {
      // Whatever was tried after this one still stands on its own.
      if (q.pending === v) q.pending = null;
      q.message = 'That did not save. It is back to what it was.';
    }).then(() => {
      q.saving -= 1;
      if (!q.saving) q.pending = null;
      q.view.refresh();
    });
    q.chain = mine;
    q.view.refresh();
    return mine;
  };
  q.view = { slider, input, refresh, row, edit, toValue, move, commit, cancel };

  /* ---- the pointer: listened for on the window, so a rebuild mid-drag
     changes which chart moves and not whether it does ---- */
  const grab = (ev) => {
    if (ev.button > 0 || q.dragging) return;
    q.dragging = true;
    slider.focus({ preventScroll: true });
    // A tap on the handle itself is not a move; a press on the track is.
    let held = dragOnly;
    if (!held && (ev.currentTarget !== slider || target)) q.view.move(q.view.toValue(ev));
    if (ev.pointerType === 'mouse') ev.preventDefault();
    const drag = (e) => {
      if (e.pointerId !== ev.pointerId || !q.dragging) return;
      if (held && Math.abs(e.clientX - ev.clientX) < 8) return;
      held = false;
      q.view.move(q.view.toValue(e, true));
    };
    const off = () => {
      window.removeEventListener('pointermove', drag);
      window.removeEventListener('pointerup', up);
      window.removeEventListener('pointercancel', lost);
      window.removeEventListener('keydown', key2, true);
    };
    const up = (e) => {
      if (e.pointerId !== ev.pointerId) return;
      off();
      if (!q.dragging) return;
      q.dragging = false;
      q.view.commit();
    };
    // The page took the finger to scroll with: nothing was meant.
    const lost = (e) => { if (e.pointerId === ev.pointerId) { off(); q.view.cancel(); } };
    const key2 = (e) => {
      if (e.key === 'Escape') { e.preventDefault(); off(); q.view.cancel(); }
    };
    window.addEventListener('pointermove', drag);
    window.addEventListener('pointerup', up);
    window.addEventListener('pointercancel', lost);
    window.addEventListener('keydown', key2, true);
  };
  slider.addEventListener('pointerdown', grab);

  const keys = (ev, typing) => {
    const big = Math.max(span.step, snap((span.max - span.min) / 10, { min: 0, max: Infinity, step: span.step }));
    const by = { ArrowUp: span.step, ArrowDown: -span.step, PageUp: big, PageDown: -big,
      ...(typing ? {} : { ArrowRight: span.step, ArrowLeft: -span.step }) }[ev.key];
    if (by !== undefined) move(now() + by);
    else if (!typing && ev.key === 'Home') move(span.min);
    else if (!typing && ev.key === 'End') move(span.max);
    else if (ev.key === 'Enter') commit();
    else if (ev.key === 'Escape' && q.draft !== null) cancel();
    else return;
    ev.preventDefault();
    ev.stopPropagation();
  };
  slider.addEventListener('keydown', (ev) => keys(ev, false));
  input.addEventListener('keydown', (ev) => keys(ev, true));
  input.addEventListener('input', () => {
    const blank = input.value.trim() === '' || !Number.isFinite(input.valueAsNumber);
    q.typed = input.value;
    q.message = '';
    const v = blank ? null : snap(input.valueAsNumber, span);
    q.draft = v === (q.pending ?? q.base) ? null : v;
    refresh();
  });
  input.addEventListener('change', () => { if (q.draft !== null) commit(); });

  // Walking away saves, as it does in every other field here. Being thrown
  // away by a redraw is not walking away.
  const left = (node) => queueMicrotask(() => {
    if (!node.isConnected || q.dragging || q.view.slider !== slider) return;
    if (q.draft !== null) commit(); else if (q.typed !== null) cancel();
  });
  slider.addEventListener('blur', () => left(slider));
  input.addEventListener('blur', () => left(input));
  keepFocus(slider, `chart:${key}:slider`);
  keepFocus(input, `chart:${key}:typed`);

  refresh(true);
  return { slider, input, word, value: now, grab };
}
