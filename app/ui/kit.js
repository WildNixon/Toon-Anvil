/**
 * Small shared UI pieces.
 *
 * Three helpers that had each been written four times across the modes,
 * promoted the moment a fourth copy was about to appear. Everything here
 * builds plain DOM through el() and styles itself entirely from design.css
 * classes - no inline layout.
 */

import { el } from '../core/store.js';

/** Tab goes round inside `box`, among what `stops` names. */
export function tabRound(e, box, stops = 'button, input') {
  const all = [...box.querySelectorAll(stops)].filter((n) => n.offsetParent && !n.disabled);
  const at = document.activeElement;
  if (box.contains(at) && at !== (e.shiftKey ? all[0] : all.at(-1))) return;
  e.preventDefault();
  (e.shiftKey ? all.at(-1) : all[0])?.focus();
}

const sheets = new Map();
/** A style sheet that only one thing needs. Resolves when it is here; lost, the next one who asks tries again. */
export function loadSheet(href, lost = 'It did not open. Try again.') {
  if (!sheets.has(href)) {
    sheets.set(href, new Promise((resolve, reject) => {
      const link = el('link', { rel: 'stylesheet', href, onLoad: resolve,
        onError: () => { link.remove(); sheets.delete(href); reject(new Error(lost)); } });
      document.head.append(link);
    }));
  }
  return sheets.get(href);
}

/**
 * The frame of every sheet: `fill(done)` returns what goes in it and calls
 * done(answer). While it is up the keys belong to it: Escape shuts it, Tab goes
 * round inside it, and the control that opened it gets the focus back.
 */
function openSheet(title, fill, first = '.sheet-act') {
  return new Promise((resolve) => {
    const from = document.activeElement;
    const backdrop = el('div', { class: 'sheet-backdrop' });
    const done = (v) => { backdrop.remove(); if (from?.isConnected) from.focus({ preventScroll: true }); resolve(v); };
    backdrop.addEventListener('click', (e) => { if (e.target === backdrop) done(null); });
    const sheet = el('div', { class: 'action-sheet', role: 'dialog', 'aria-modal': 'true', 'aria-label': title },
      el('h3', {}, title), fill(done));
    backdrop.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') { e.stopPropagation(); done(null); }
      if (e.key === 'Tab') tabRound(e, sheet);
    });
    backdrop.append(sheet);
    document.body.append(backdrop);
    const go = sheet.querySelector(first);
    // A button that waits for a choice takes no focus, and the keys would stay behind the sheet.
    (go?.disabled ? sheet.querySelector('input:enabled, select:enabled, .sheet-act:enabled') : go)?.focus();
  });
}

const choice = (words, onClick, look = '') => el('button', { type: 'button', class: `act ${look}sheet-act`, onClick }, words);
const cancel = (done, words = 'Cancel') => choice(words, () => done(null), 'ghost ');

/**
 * A question of our own making: `fill(done)` returns what goes in the sheet,
 * and calls done(answer). Resolves null when it is called off.
 */
export const askSheet = (title, fill, shut) => openSheet(title, (done) => [fill(done), cancel(done, shut)].flat());

/** Something to read, with one way out. */
export const showSheet = (title, fill) => openSheet(title, (done) => [fill(done), choice('Close', () => done(null), 'ghost ')].flat());

/**
 * A bottom action sheet - the phone-sized replacement for window.prompt
 * menus, which cannot be styled, cannot be tapped comfortably, and cannot
 * be driven by the UI tests at all. Resolves the picked action's id, or
 * null on cancel/dismiss.
 */
export const actionSheet = ({ title, actions = [] }) => askSheet(title,
  (done) => actions.map((a) => choice(a.label, () => done(a.id))));

/**
 * One question, one input - the window.prompt replacement. Resolves the
 * typed string (possibly empty), or null on cancel. Enter submits.
 */
export const sheetPrompt = ({ title, label, value = '', type = 'text' }) => openSheet(title, (done) => {
  const input = el('input', { type, value, 'aria-label': label });
  input.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter') return;
    e.preventDefault();   // or the same press opens the sheet again: the button has the focus back
    done(input.value);
  });
  return [el('label', { class: 'field' }, label), input,
    el('div', { class: 'btnrow', style: 'margin-top:10px' }, choice('OK', () => done(input.value)), cancel(done))];
}, 'input');

/**
 * A row of tabs. Returns the tablist element.
 *
 * Buttons carry role=tab and aria-selected, styled as parchment file-folders
 * (.tabs/.tab in design.css) - deliberately unlike .act buttons, because a
 * tab answers "where am I", not "do something".
 *
 * `items` is [{ id, label }]; `onSelect(id)` is called with the clicked id.
 * The caller owns the state and redraws; this stays stateless.
 */
export function tabs({ items, active, onSelect }) {
  const bar = el('div', { class: 'tabs', role: 'tablist' });
  for (const { id, label } of items) {
    bar.append(el('button', {
      class: 'tab',
      role: 'tab',
      'aria-selected': String(id === active),
      onClick: () => { if (id !== active) onSelect(id); },
    }, label));
  }
  return bar;
}

/** A labelled control: the .field caption above whatever is passed in. */
export function field(label, control) {
  const wrap = el('div', {});
  wrap.append(el('label', { class: 'field' }, label));
  if (control.matches?.('input, select, textarea') && !control.hasAttribute('aria-label')) control.setAttribute('aria-label', label);
  wrap.append(control);
  return wrap;
}

/**
 * One stat tile - the .stat card with its k/v/sub lines.
 * Pass onClick to make it a .clickable tile.
 */
export function statTile(k, v, sub = '', onClick = null) {
  const tile = el('div', {
    class: `stat${onClick ? ' clickable' : ''}`,
    ...(onClick ? { onClick, role: 'button', tabindex: '0' } : {}),
  });
  tile.append(el('div', { class: 'k' }, k));
  tile.append(el('div', { class: 'v' }, String(v)));
  if (sub) tile.append(el('div', { class: 'sub' }, sub));
  return tile;
}
