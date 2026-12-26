/**
 * What the panels of Build work on, and the one way they change it.
 *
 * Mostly that is the hero as saved. While a level is being taken it is a copy
 * (climb.js), and the same panels ask the same questions of the copy: nothing
 * is written until the level is finished.
 */

import { cap, getState, sources, toast, el } from '../../core/store.js';
import { derive } from '../../core/derive.js';
import { whatMoved, movedLine, movedWords } from '../../core/moved.js';
import { buildDiff, changesOf, diffWords, forgetChange, remember, takenBack } from '../../core/buildback.js';
import { saveCharacter } from '../../app.js';

let redraw = () => {};
export const onRedraw = (fn) => { redraw = fn; };
export const draw = () => redraw();

/** The copy a level is being taken on: { hero, derived, was, wasDerived, at }, or null. */
let draft = null;
export const theDraft = () => draft;
export function setDraft(next) {
  draft = next && { ...next, derived: derive(next.hero, sources()) };
}

/** The state, with the copy in the hero's place while there is one. */
export function sheet() {
  const state = getState();
  return draft && draft.hero.id === state.character?.id
    ? { ...state, character: draft.hero, derived: draft.derived } : state;
}

/** What the last change did, for the bar: { id, rows, words, at }. */
let last = null;
export const lastMove = (id) => (last?.id === id ? last : null);
export const forgetMove = () => { last = null; };

/** Read out by a screen reader. It hangs outside the page, which is painted anew each time. */
function say(words) {
  let node = document.getElementById('build-said');
  if (!node) {
    node = el('div', { id: 'build-said', class: 'vh', role: 'status' });
    document.body.append(node);
  }
  node.textContent = words;
}

function note(id, before, after) {
  const rows = whatMoved(before, after);
  last = rows.length ? { id, rows, words: movedWords(rows, 4), at: Date.now() } : null;
  say(last ? last.words : '');
}

const edit = (patch, ch) => (typeof patch === 'function' ? patch(ch) : { ...ch, ...patch });

/** What a person calls the things in a list of changes. */
function labels(derivedOnes) {
  const { compendium, homebrew } = getState();
  const named = (list, id) => (list || []).find((x) => x.id === id)?.name;
  const asked = derivedOnes.flatMap((d) => d?.choices || []);
  return (kind, id) => {
    if (kind === 'question') return asked.find((c) => c.key === id)?.name || cap(String(id).split(':').pop().replace(/-/g, ' '));
    if (kind === 'species') return named(compendium.species, id) || cap(id);
    if (kind === 'background') return named(compendium.backgrounds, id) || cap(id);
    if (kind === 'class') return named(compendium.classes, id) || cap(id);
    if (kind === 'subclass') return named(homebrew, id) || named((compendium.classes || []).flatMap((c) => c.subclasses || []), id) || cap(id);
    const option = asked.filter((c) => c.key === kind).flatMap((c) => c.options).find((o) => o.key === id);
    return option?.label || (Array.isArray(id) ? id.map(cap).join(', ') : cap(String(id).replace(/-/g, ' ')));
  };
}

/**
 * Change the hero. `after` runs once the save has landed and before the page
 * is redrawn; `failed` when it did not land, to give back what was typed.
 */
export async function update(patch, after = null, failed = null) {
  if (draft) {
    const was = draft.derived;
    setDraft({ ...draft, hero: edit(patch, structuredClone(draft.hero)) });
    note(draft.hero.id, was, draft.derived);
    after?.();
    redraw();
    return draft.hero;
  }
  // The hero as the save finds them, which another device may have moved on.
  let found = null;
  const next = await saveCharacter((c) => { found = structuredClone(c); return edit(patch, c); }, { failed });
  if (!next) return next;
  const [was, now] = [derive(found, sources()), derive(next, sources())];
  note(next.id, was, now);
  const diff = buildDiff(found, next, [...was.choices, ...now.choices].map((c) => c.key));
  remember(next.id, diffWords(diff, labels([was, now])), diff);
  after?.();
  redraw();
  return next;
}

/** Put one change back. Through the same save as any other, so a table follows. */
export async function takeBack(entry) {
  const id = getState().character?.id;
  let found = null;
  let stale = false;
  const next = await saveCharacter((c) => {
    found = structuredClone(c);
    const back = takenBack(c, entry.diff);
    stale = !back;
    return back || c;
  });
  if (stale) { toast('That was changed again since. Take the later change back first.', 'warn'); return; }
  forgetChange(id, entry);
  note(id, derive(found, sources()), derive(next, sources()));
  toast(`Taken back. ${entry.words}`, 'ok');
  redraw();
}

export const canTakeBack = (ch, entry) => Boolean(takenBack(ch, entry.diff));
export { changesOf, movedLine };

/* ------------------------------------------------------------------ */
/* the pieces every panel is made of                                   */
/* ------------------------------------------------------------------ */

export function field(label, control, choice = null) {
  const wrap = el('div', choice ? { 'data-choice': choice } : {});
  wrap.append(el('label', { class: 'field' }, label));
  if (control.matches?.('input, select, textarea') && !control.hasAttribute('aria-label')) control.setAttribute('aria-label', label);
  wrap.append(control);
  return wrap;
}

export function picker(items, value, onChange, placeholder = 'None') {
  const sel = el('select', { onChange: (e) => onChange(e.target.value || null) });
  sel.append(el('option', { value: '' }, placeholder));
  for (const it of items) {
    sel.append(el('option', {
      value: it.id, selected: it.id === value,
    }, it.name));
  }
  return sel;
}

/** A fold that is worked out when it is opened, and stays open while the page is redrawn. */
export function lazyFold(key, title, fill, attrs = {}) {
  const fold = el('details', { class: 'fold', 'data-keep': key, ...attrs }, el('summary', {}, title));
  let filled = false;
  fold.addEventListener('toggle', () => {
    if (!fold.open || filled) return;
    filled = true;
    fold.append(...[fill()].flat().filter(Boolean));
  });
  return fold;
}
