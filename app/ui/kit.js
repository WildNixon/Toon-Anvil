/**
 * Small shared UI pieces.
 *
 * Three helpers that had each been written four times across the modes,
 * promoted the moment a fourth copy was about to appear. Everything here
 * builds plain DOM through el() and styles itself entirely from design.css
 * classes - no inline layout.
 */

import { el } from '../core/store.js';
import { isPhone, layer } from './layers.js';

/** Tab goes round inside `box`, among what `stops` names. */
export function tabRound(e, box, stops = 'button, input') {
  const all = [...box.querySelectorAll(stops)].filter((n) => n.offsetParent && !n.disabled);
  const at = document.activeElement;
  if (box.contains(at) && at !== (e.shiftKey ? all[0] : all.at(-1))) return;
  e.preventDefault();
  (e.shiftKey ? all.at(-1) : all[0])?.focus();
}

const nameOf = (n) => n.getAttribute('aria-label') || (n.tagName === 'SELECT' ? '' : n.textContent.trim());
// Not offsetParent: what is fixed to the screen has none.
const canTake = (n) => n.isConnected && !n.disabled && n.getClientRects().length > 0;
const lost = () => (document.activeElement || document.body) === document.body;

const CONTROLS = 'button, input, select, textarea, summary, a[href]';
const HEADS = 'h1, h2, h3, h4';

/** On the page itself, which a sheet lies over. */
const behind = (node) => Boolean(node?.closest?.('main, #modes'));

/**
 * Remember who has the focus. What this returns gives it back when it was lost
 * by then: to them, to the control drawn in their place, or to the nearest that
 * is still there. One with a key of its own (data-keep) is that one or none:
 * the next Enter would do the same to something else, so without it the focus
 * waits on the heading it stood under, where a key does nothing. Asked again,
 * it goes on from there once the control is drawn. A finger leaves no focus,
 * and gets none.
 */
export function holdFocus(at = document.activeElement) {
  if (!at || at === document.body) return () => {};
  const { keep } = at.dataset;
  const name = nameOf(at);
  const around = [];
  let waits = null;
  for (let p = at.parentElement; p && p !== document.body; p = p.parentElement) around.push(p);
  const under = around.map((p) => p.querySelector(HEADS)?.textContent).find(Boolean);
  return () => {
    if (!lost() && document.activeElement !== waits) return;
    const homes = [...around, document.querySelector('main')].filter((home) => home?.isConnected);
    const inside = (home, what) => [...home.querySelectorAll(what)].filter(canTake);
    let to = canTake(at) && at;
    if (keep || !at.matches(CONTROLS)) {
      for (const home of homes) to ||= keep && inside(home, CONTROLS).find((n) => n.dataset.keep === keep);
      if (!to && lost()) {
        for (const home of homes) to ||= home.matches('[tabindex]:not(main)') ? home : inside(home, HEADS).find((h) => h.textContent === under);
        for (const home of homes) to ||= inside(home, HEADS)[0];
        if (to && !to.hasAttribute('tabindex')) to.tabIndex = -1;
        waits = to;
      }
    } else {
      for (const home of homes) {
        const all = to ? [] : inside(home, CONTROLS);
        to ||= all.find((n) => n.tagName === at.tagName && nameOf(n) === name) || all[0];
      }
    }
    // Not to the page behind a sheet: the keys belong to the sheet while it is up.
    if (to && !(document.querySelector('.sheet-backdrop') && behind(to))) to.focus({ preventScroll: true });
  };
}

/** Again when the page is redrawn for what was just done, until they go on themselves. */
export function giveBack(back) {
  back();
  const eyes = new MutationObserver(back);
  const ways = ['keydown', 'pointerdown'];
  const stop = () => { eyes.disconnect(); for (const w of ways) document.removeEventListener(w, stop, true); };
  setTimeout(stop, 5000);
  for (const w of ways) document.addEventListener(w, stop, true);
  eyes.observe(document.body, { childList: true, subtree: true });
}

/** Do what a button is for, which may redraw what it stands in, and leave the focus with it. */
export async function keepFocus(work) {
  const back = holdFocus();
  try { return await work(); } finally { giveBack(back); }
}

/** What is redrawn in a sheet does not lose the focus. */
function keepsFocus(sheet) {
  let at = null;
  let back;
  sheet.addEventListener('focusin', (e) => { at = e.target; back = holdFocus(at); });
  // Left by themselves, or taken away: a moment later shows which.
  sheet.addEventListener('focusout', (e) => setTimeout(() => { if (e.target === at && lost() && canTake(at)) at = null; }));
  new MutationObserver(() => { if (at && !(at.isConnected && at.disabled)) back(); })
    .observe(sheet, { childList: true, subtree: true, attributeFilter: ['disabled'] });
}

/** Put a notice at the foot of the page. The roll cards stand above it while it is there. */
export function atTheFoot(notice) {
  new ResizeObserver(() => document.documentElement.style.setProperty('--notice',
    `${Math.max(0, ...[...document.querySelectorAll('.handout-notice')].map((n) => n.offsetHeight))}px`)).observe(notice);
  document.body.append(notice);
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
 * done(answer). While it is up the keys belong to it: Escape shuts it (and Back, on a phone), Tab goes
 * round inside it, and the control that opened it gets the focus back.
 */
function openSheet(title, fill, first = '.sheet-act') {
  return new Promise((resolve) => {
    const back = holdFocus();
    const backdrop = el('div', { class: 'sheet-backdrop' });
    let off = () => {};
    const done = (v) => { off(); document.removeEventListener('keydown', keys); backdrop.remove(); giveBack(back); resolve(v); };
    // With the focus nowhere, or fallen to the page behind, Escape still belongs to the sheet on top.
    const keys = (e) => { if (e.key === 'Escape' && (lost() || behind(document.activeElement)) && !backdrop.nextElementSibling?.matches('.sheet-backdrop')) done(null); };
    document.addEventListener('keydown', keys);
    backdrop.addEventListener('click', (e) => { if (e.target === backdrop) done(null); });
    const sheet = el('div', { class: 'action-sheet', role: 'dialog', 'aria-modal': 'true', 'aria-label': title },
      // On a phone only: the words at the foot of a long sheet are not in sight.
      el('div', { class: 'sheet-head' }, el('h3', {}, title), el('button', { type: 'button', class: 'sheet-x', 'aria-label': 'Close this', onClick: () => done(null) }, '\u00d7')), fill(done));
    backdrop.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') { e.stopPropagation(); done(null); }
      if (e.key === 'Tab') tabRound(e, sheet);
    });
    backdrop.append(sheet);
    keepsFocus(sheet);
    document.body.append(backdrop);
    off = layer(() => done(null));
    const go = sheet.querySelector(first);
    // A button that waits for a choice takes no focus, and the keys would stay behind the sheet.
    // On a phone a long sheet is read from its top, also when the button is at its foot.
    (go?.disabled ? sheet.querySelector('input:enabled, select:enabled, .sheet-act:enabled') : go)?.focus({ preventScroll: isPhone() });
  });
}

const choice = (words, onClick, look = '') => el('button', { type: 'button', class: `act ${look}sheet-act`, onClick }, words);
const cancel = (done, words = 'Cancel') => choice(words, () => done(null), 'ghost ');

/**
 * A question of our own making: `fill(done)` returns what goes in the sheet,
 * and calls done(answer). Resolves null when it is called off, which is what
 * the last button does: `no` is its word.
 */
export const askSheet = (title, fill, no) => openSheet(title, (done) => [fill(done), cancel(done, no)].flat());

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
