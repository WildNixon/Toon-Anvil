/**
 * A minimal reactive store.
 *
 * No framework: there is no npm on this machine and the app must run offline
 * from static files. What's actually needed is small - hold state, notify on
 * change, re-render the active view - so this is ~120 lines instead of a
 * bundler and a dependency tree.
 */

import { enlivened } from './featurecards.js';

const listeners = new Set();
const keyListeners = new Map();

/**
 * The fight of a table without a server, kept on this device: a phone drops a
 * tab it does not show, and the fight went with it. Not for ever, because last
 * week's is nobody's any more.
 */
const FIGHT_KEPT = 'toonanvil.encounter';
const FIGHT_KEEPS_MS = 24 * 3600 * 1000;
function keptFight() {
  try {
    const { at, fight } = JSON.parse(localStorage.getItem(FIGHT_KEPT) || '{}');
    return Date.now() - at < FIGHT_KEEPS_MS && Array.isArray(fight?.combatants) ? fight : null;
  } catch { return null; }
}
function keepFight(fight) {
  try {
    if (fight) localStorage.setItem(FIGHT_KEPT, JSON.stringify({ at: Date.now(), fight }));
    else localStorage.removeItem(FIGHT_KEPT);
  } catch { /* no room, or no storage: this page remembers it */ }
}

let state = {
  ready: false,
  mode: 'build',
  dataSource: 'auto',
  characterId: null,
  character: null,
  derived: null,
  characters: [],
  homebrew: [],
  compendium: {},
  encounter: keptFight(),
  // The rules of the table (core/tablerules.js). undefined: not read yet. null: none.
  tableRules: undefined,
  // Where the counts of those rules stand (core/trackers.js), the DM's secret ones with them. null: nothing is counted.
  ruleCounts: null,
  toast: null,
};

export function getState() { return state; }

/**
 * The kinds of homebrew that are not a subclass. A record says so in `kind`;
 * one with no kind, or one nobody knows, may be a subclass of an older version.
 */
export const NEW_KINDS = ['species', 'background', 'feat', 'class'];
const LIST_OF = { species: 'species', background: 'backgrounds', feat: 'feats', class: 'classes' };

/**
 * The table's own of one kind, in the shape of the bundled ones. Left out: a
 * damaged file, and one with the id of a bundled one or of a bundled subclass,
 * for then an id would mean two things.
 */
export function ownOf(homebrew, kind, compendium = getState().compendium) {
  const taken = new Set([...(compendium?.[LIST_OF[kind]] || []),
    ...(compendium?.classes || []).flatMap((c) => c.subclasses || [])].map((x) => x.id));
  return (homebrew || []).filter((h) => h?.kind === kind && !h._error && h.id && h.name && !taken.has(h.id))
    .map((h) => (kind === 'class' ? soundClass(h) : h));
}

/** The steps of a table by level that is whole: [[1, 2], [5, 3]]. */
const stepsOf = (x) => (Array.isArray(x) ? x.filter((r) => Array.isArray(r) && Number.isFinite(r[0]) && r[1] !== undefined) : []);
const things = (x) => (Array.isArray(x) ? x.filter((o) => o && typeof o === 'object') : []);
/** A number of a rule: 2, "cha", or whole steps by level. Anything else is as if it was not said. */
const isAmount = (v) => (Array.isArray(v) ? v.length > 0 && stepsOf(v).length === v.length : ['number', 'string'].includes(typeof v));
const AMOUNTS = ['value', 'max', 'most'];
function soundEffect(e) {
  const out = { ...e };
  if (e.count) out.count = stepsOf(e.count);
  for (const k of AMOUNTS) if (k in out && !isAmount(out[k])) delete out[k];
  if ('byLevel' in out) {
    out.byLevel = Object.fromEntries(Object.entries(out.byLevel && typeof out.byLevel === 'object' && !Array.isArray(out.byLevel) ? out.byLevel : {})
      .filter(([, names]) => Array.isArray(names)).map(([k, names]) => [k, names.filter((n) => typeof n === 'string')]));
  }
  if (out.gives && typeof out.gives === 'object' && 'amount' in out.gives && !isAmount(out.gives.amount)) out.gives = { ...out.gives, amount: 0 };
  return out;
}
const soundEffects = (list) => things(list).filter((e) => e.type !== 'choice' || (e.key && (!('count' in e) || stepsOf(e.count).length)))
  .map(soundEffect);
const words = (x) => (typeof x === 'string' ? x : '');
const sound = new WeakMap();

/** A class of the table's own with every list there, whatever its file left out or broke. */
function soundClass(h) {
  if (!sound.has(h)) {
    const casting = h.casting && typeof h.casting === 'object' ? h.casting : {};
    sound.set(h, { ...h, custom: true, hitDie: [6, 8, 10, 12].includes(h.hitDie) ? h.hitDie : 8,
      savingThrows: Array.isArray(h.savingThrows) ? h.savingThrows : [], skillChoices: String(h.skillChoices || ''),
      progression: Array.isArray(h.progression) ? h.progression.filter(Array.isArray) : [], subclasses: [],
      columns: things(h.columns).filter((c) => c.key).map((c) => ({ ...c, steps: stepsOf(c.steps) })),
      casting: { ...casting, points: casting.points?.pool
        ? { ...casting.points, ...('most' in casting.points && !isAmount(casting.points.most) ? { most: undefined } : {}) } : null },
      spellList: things(h.spellList).filter((s) => s.name),
      options: Object.fromEntries(Object.entries(h.options || {}).map(([k, v]) => [k, things(v).filter((o) => o.name)
        .map((o) => ({ ...o, text: words(o.text), ...('prerequisite' in o ? { prerequisite: words(o.prerequisite) } : {}), effects: soundEffects(o.effects) }))])),
      features: things(h.features).filter((f) => f.name)
        .map((f) => ({ ...f, text: words(f.text), level: Number(f.level) || 1, effects: soundEffects(f.effects) })) });
  }
  return sound.get(h);
}

/** What derive() needs, out of the state: the rules, the homebrew beside them, and the rules of the table. */
export function sources({ compendium: c, homebrew, tableRules, ruleCounts } = getState()) {
  const and = (list, kind) => {
    const own = ownOf(homebrew, kind, c);
    return own.length ? [...(list || []), ...(kind === 'class' ? own.map(enlivened) : own)] : list || [];
  };
  return {
    classes: and(c.classes, 'class'), species: and(c.species, 'species'),
    backgrounds: and(c.backgrounds, 'background'), feats: and(c.feats, 'feat'),
    srdEffects: c.srdEffects || {}, equipment: c.equipment,
    homebrew: (homebrew || []).map((h) => (h?.features && !h._error && (!h.kind || h.kind === 'subclass') ? enlivened(h) : h)), tableRules, ruleCounts,
  };
}

/** The lists a screen picks from: the bundled ones, and the table's own after them. */
export function listsHere(state = getState()) {
  const { species, backgrounds, feats, classes } = sources(state);
  return { species, backgrounds, feats, classes };
}

/** What a class is called, by its id: "Tinker". */
export const classNamed = (id) => (state.compendium ? listsHere().classes : []).find((c) => c.id === String(id || '').toLowerCase())?.name || cap(String(id || ''));

// Where a hero's feats are named: a slot, or a fighting style. Two styles are
// the class's own and no feat.
const FEAT_SLOT = /^feat:(?:background|species|[^:]+:\d+)$|^fighting-style-\w+$/;
const NO_FEAT = new Set(['blessed-warrior', 'druidic-warrior']);

/**
 * What this hero has that is in no list here, as [{ what, id }]: removed by the
 * DM, or this screen has the hero and not the table's rules.
 */
export function notHere(hero, lists, homebrew) {
  const has = (list, id) => (list || []).some((x) => x.id === id);
  const out = [];
  const ask = (what, id, there) => {
    if (typeof id === 'string' && id && !there && !out.some((x) => x.what === what && x.id === id)) out.push({ what, id });
  };
  ask('species', hero?.species, has(lists.species, hero?.species));
  ask('background', hero?.background, has(lists.backgrounds, hero?.background));
  for (const e of hero?.classes || []) {
    const cls = (lists.classes || []).find((c) => c.id === String(e.class).toLowerCase());
    ask('class', e.class, cls);
    ask('subclass', e.subclass, has(cls?.subclasses, e.subclass)
      || (homebrew || []).some((h) => h.id === e.subclass && !h._error && !NEW_KINDS.includes(h.kind)));
  }
  const slots = Object.entries(hero?.choices || {}).filter(([k, v]) => FEAT_SLOT.test(k) && !NO_FEAT.has(v)).map(([, v]) => v);
  for (const id of [...(Array.isArray(hero?.feats) ? hero.feats : []), ...slots]) ask('feat', id, has(lists.feats, id));
  return out;
}

/** The same in words, or null when all of it is here. */
export function notHereLine(gone) {
  if (!gone.length) return null;
  const [one] = gone;
  const said = gone.length > 1 ? `${inWords(gone.map((x) => `${x.what} (${x.id})`))} are` : `${one.what}, ${one.id}, is`;
  return `This hero's ${said} not among the rules here. Choose another, or open this hero where the table is.`;
}

/** Shallow-merge a patch and notify. Never mutate `state` directly. */
export function setState(patch) {
  const prev = state;
  const next = typeof patch === 'function' ? patch(prev) : patch;
  if (!next) return state;
  state = { ...prev, ...next };

  const changed = Object.keys(next).filter((k) => prev[k] !== state[k]);
  if (!changed.length) return state;
  if (changed.includes('encounter')) keepFight(state.encounter);

  for (const key of changed) {
    const subs = keyListeners.get(key);
    if (subs) for (const fn of subs) safely(fn, key, state, prev);
  }
  for (const fn of listeners) safely(fn, '*', state, prev);
  return state;
}

// A diagnostic tap on the fan-out, armed by ?perf=1 and null otherwise. Two
// clock reads per listener per state change is real cost added to the thing
// being measured, so the default path pays one null check and nothing else.
// setState already knows which key woke each listener, so attribution is free.
let tap = null;
export function onListenerTime(fn) { tap = fn; }

function safely(fn, key, ...args) {
  if (!tap) {
    try { fn(...args); } catch (err) { console.error('[store] listener threw', err); }
    return;
  }
  const t0 = performance.now();
  try { fn(...args); } catch (err) { console.error('[store] listener threw', err); }
  finally { tap(key, performance.now() - t0); }
}

/** Subscribe to any change. Returns an unsubscribe function. */
export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/** Subscribe to one key only - avoids re-rendering the sheet on toast changes. */
export function watch(key, fn) {
  if (!keyListeners.has(key)) keyListeners.set(key, new Set());
  keyListeners.get(key).add(fn);
  return () => keyListeners.get(key)?.delete(fn);
}

/* ------------------------------------------------------------------ */
/* tiny DOM helpers                                                    */
/* ------------------------------------------------------------------ */

/** Escape text destined for innerHTML. */
export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

/**
 * Render a *trusted* markdown-ish subset from the compendium: **bold**,
 * _italic_, paragraphs. Input is escaped first, so ingested homebrew text
 * cannot inject markup.
 */
export function md(text) {
  const links = [];
  const marked = String(text ?? '').replace(LINK, (_, name, kind, id) => {
    const ref = readLink(name, kind, id);
    return `\u0002${links.push(ref.opens
      ? `<button type="button" class="ref" data-link="${esc(`${kind}/${id}`)}">${esc(ref.name)}</button>` : esc(ref.name)) - 1}\u0003`;
  });
  const safe = esc(marked);
  return safe
    .split(/\n{2,}/)
    .map((para) => `<p>${para
      .replace(/\*\*_(.+?)\._\*\*/g, '<strong class="term">$1.</strong>')
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/_(.+?)_/g, '<em>$1</em>')
      .replace(/\n/g, '<br>')}</p>`)
    .join('')
    .replace(/\u0002(\d+)\u0003/g, (all, n) => links[n] ?? all);
}

/* ---- a link in a text: [Baron Vex](people/npc-baron-vex) ---- */

// The form is explained at the top of ui/links.js. The server has the same
// pattern in tools/table.py, and never sends a player one.
export const LINK = /\[([^[\]\n]*)\]\((people|pages|places|factions|maps|heroes|monsters)\/([^()[\] \n]+)\)/g;
export const GAP = '...';

/** The link itself, whatever the name has in it. */
export function linkTo(kind, id, name) {
  const safe = String(name ?? '').replace(/\[/g, '(').replace(/\]/g, ')').replace(/\s+/g, ' ').trim();
  return `[${safe || 'No name'}](${kind}/${id})`;
}

/**
 * What this screen knows of a target. `known(kind, id)` is its name now, or
 * null; ui/find-data.js sets it while it has read them. `seat()` is 'dm',
 * 'player', or 'alone' for the player's side with no table open, where nobody
 * but this screen keeps a hidden name back; core/session.js sets that.
 */
export const refs = { known: () => null, seat: () => 'alone' };

function readLink(name, kind, id) {
  const seat = refs.seat();
  // "Three thugs" are words of the text, and not the name of the stat block.
  if (kind === 'monsters') return { name: name || GAP, opens: seat === 'dm' };
  const now = refs.known(kind, id) ?? null;
  return { name: now ?? (seat === 'alone' ? GAP : name || GAP), opens: seat === 'dm' && now !== null };
}

/** A text as plain words, each link as the name it has now. */
export const plainLinks = (text) => String(text ?? '').replace(LINK, (_, name, kind, id) => readLink(name, kind, id).name);

/** The same as nodes, for el(): names the DM can press, and the rest as text. */
export function linked(text) {
  const all = String(text ?? '');
  const out = [];
  let at = 0;
  for (const m of all.matchAll(LINK)) {
    const ref = readLink(m[1], m[2], m[3]);
    out.push(all.slice(at, m.index), ref.opens
      ? el('button', { type: 'button', class: 'ref', 'data-link': `${m[2]}/${m[3]}` }, ref.name) : ref.name);
    at = m.index + m[0].length;
  }
  return [...out, all.slice(at)].filter(Boolean);
}

/** With a capital first letter. */
export const cap = (s) => String(s || '').replace(/^./, (c) => c.toUpperCase());

/** "a, b and c". */
export const inWords = (list) => (list.length < 2 ? list.join('') : `${list.slice(0, -1).join(', ')} and ${list.at(-1)}`);

export const isObject = (v) => Boolean(v) && typeof v === 'object' && !Array.isArray(v);

/** `el('div', {class:'x'}, 'text')` - terse element construction. */
export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') node.className = v;
    else if (k === 'html') node.innerHTML = v;
    else if (k.startsWith('on') && typeof v === 'function') {
      node.addEventListener(k.slice(2).toLowerCase(), v);
    } else if (k === 'dataset') Object.assign(node.dataset, v);
    else node.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

/** Hand a file to the person. The address lives a minute: a phone may still be reading it. */
export function saveFile(name, blob) {
  const a = el('a', { href: URL.createObjectURL(blob), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}

/** The same for something kept as JSON. */
export const saveJson = (name, data) => saveFile(name, new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));

/* ------------------------------------------------------------------ */
/* keeping what somebody is in the middle of                           */
/* ------------------------------------------------------------------ */

/**
 * What the person at this screen has changed and not yet used: every field
 * marked `data-keep` that no longer holds what it was built with, the one
 * being typed in with its cursor, and every fold they opened or shut.
 *
 * The screens redraw by rebuilding, because one path from state to pixels
 * is why two views of a fight never disagree. The price was that somebody
 * ELSE's action emptied the box you were typing in. A field opts in with a
 * key that is stable across redraws; an action that uses a field up puts it
 * back to its starting value itself, before it redraws.
 */
export function captureFields(root) {
  const out = new Map();
  if (!root) return out;
  [root, ...root.querySelectorAll('[data-scroll]')].forEach(lookAt);
  const active = root.ownerDocument.activeElement;
  for (const node of root.querySelectorAll('[data-keep]')) {
    const key = node.dataset.keep;
    if (node.tagName === 'DETAILS') {
      if (node.open !== (node.dataset.opened === 'true')) out.set(key, { open: node.open });
      continue;
    }
    const built = node.tagName === 'SELECT'
      ? ([...node.options].find((o) => o.defaultSelected) || node.options[0])?.value
      : node.defaultValue;
    const focused = node === active;
    if (node.value === built && !focused) continue;
    // Saved by the Enter key and still on its way is not untouched.
    const kept = { value: node.value, focused, untouched: node.value === built && !drafts.get(key)?.sending };
    // Number inputs have no selection to read, and say so by throwing or null.
    try { kept.from = node.selectionStart; kept.to = node.selectionEnd; } catch { /* no caret */ }
    out.set(key, kept);
  }
  // A button carries no key. It is found again by what it is called, and only
  // when one thing on the screen is called that: the third "Hit" may be
  // another foe's by the time the list is redrawn.
  const called = active !== root && root.contains(active) && !active.dataset.keep && nameOf(active);
  if (called) out.set(FOCUS, { called });
  return out;
}

/** Where captureFields keeps the focus of a control with no key of its own. */
export const FOCUS = '@focus';

const nameOf = (n) => (n.matches('button, summary, select, a[href], [role="button"]')
  ? `${n.tagName}|${n.getAttribute('aria-label') || (n.tagName === 'SELECT' ? '' : n.textContent.trim())}` : '');

/** Give the focus back to the one control of that name. True when it had it. */
export function refocus(root, called) {
  const now = root.ownerDocument.activeElement;
  if (now && now !== root.ownerDocument.body && now.isConnected) return true;
  const same = [...root.querySelectorAll('button, summary, select, a[href], [role="button"]')]
    .filter((n) => nameOf(n) === called);
  if (same.length !== 1) return false;
  same[0].focus({ preventScroll: true });
  return root.ownerDocument.activeElement === same[0];
}

export function restoreFields(root, kept) {
  if (!root || !kept?.size) return;
  for (const node of root.querySelectorAll('[data-keep]')) {
    const was = kept.get(node.dataset.keep);
    if (!was) continue;
    if ('open' in was) { node.open = was.open; continue; }
    // Only entered: what it says now is newer than what it said then.
    if (!was.untouched && node.value !== was.value) {
      node.value = was.value;
      // A search box owes its results to its input event.
      node.dispatchEvent(new Event('input', { bubbles: true }));
    }
    if (was.focused) {
      node.focus({ preventScroll: true });
      // A number box cannot say what was selected. Entered and not yet typed
      // in, it was about to be typed over: without this, 3 over a 5 became 35.
      if (node.type === 'number' && was.untouched) node.select();
      try {
        if (was.from !== null && was.from !== undefined) node.setSelectionRange(was.from, was.to);
      } catch { /* no caret in this kind of field */ }
    }
  }
  if (kept.has(FOCUS)) refocus(root, kept.get(FOCUS).called);
}

/**
 * Words typed and not saved yet, by the `data-keep` of their field:
 * { text, was, sending, failed }. `was` is what the field said when the typing
 * began, which a redraw may have replaced since. They outlive their field, so
 * it has them again whenever it is next on the screen.
 */
export const drafts = new Map();
const senders = new WeakMap();   // field -> save what is in it now

/**
 * Save what was typed when the person walks away from it. A redraw puts the
 * words back by code, and the browser then sees no change to tell anyone of,
 * so leaving the field counts as well. Once for each thing typed.
 * `save(text, was)` may return a promise: until it is done, it is not saved.
 */
export function whenTyped(field, save) {
  const key = () => field.dataset.keep;
  const held = drafts.get(key());
  if (held) field.value = held.text;
  field.addEventListener('input', () => {
    if (!key()) return;
    const had = drafts.get(key());
    if (field.value === field.defaultValue && !had?.failed) { drafts.delete(key()); return; }
    drafts.set(key(), { text: field.value, failed: had?.failed,
      was: had?.sending ? had.text : had?.was ?? field.defaultValue });
  });
  const send = () => {
    const text = field.value;
    if (text === field.defaultValue) return;
    const had = drafts.get(key());
    if (had && !had.failed && !had.sending && had.was === text) {
      // Typed and taken back. What another screen wrote meanwhile stands.
      field.value = field.defaultValue;
      drafts.delete(key());
      return;
    }
    const now = { text, was: had?.was ?? field.defaultValue, sending: true };
    if (key()) drafts.set(key(), now);
    field.defaultValue = text;
    const done = () => { for (const [k, d] of drafts) if (d === now) drafts.delete(k); };
    Promise.resolve(save(text, now.was)).finally(done);
  };
  senders.set(field, send);
  // A redraw takes the field away, and that blurs it too. A moment later it
  // is gone, which is how being replaced is told from being left.
  const tell = () => queueMicrotask(() => { if (field.isConnected) send(); });
  field.addEventListener('change', tell);
  field.addEventListener('blur', tell);
  // Of words that the code put back the browser tells no change, so Enter in a line is heard by itself.
  if (held && field.tagName === 'INPUT') field.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.isComposing) tell(); });
}

/** Save what is typed under `root` now, because nobody will leave the field. */
export function sendTyped(root) {
  for (const field of root?.querySelectorAll('[data-keep]') || []) senders.get(field)?.();
}

/**
 * A save failed: what was typed goes back in its field, as typed and not yet
 * used, so that the next redraw keeps it and leaving the field tries again.
 * The field is found by its key, since the one typed in may be gone by now.
 * With `was` the words also wait for a field that is not on the screen, and
 * anything typed since the save began is kept and not written over.
 */
export function giveBack(key, typed, was = null) {
  let text = typed;
  if (was !== null) {
    const held = drafts.get(key);
    if (held && !held.sending) text = held.text;
    drafts.set(key, { text, was, failed: true });
  }
  const field = document.querySelector(`[data-keep="${CSS.escape(key)}"]`);
  if (!field) return;
  if (was !== null && 'defaultValue' in field) field.defaultValue = was;
  field.value = text;
}

/**
 * The words to save, when the stored ones may have changed since `was` was
 * read. Two people wrote: both wordings stay, and a person makes one of them.
 * `line`: they share the one line of a name.
 */
export function bothWordings(stored, was, typed, line = false) {
  const now = String(stored ?? '');
  if (now === String(was ?? '') || typed.includes(now)) return typed;
  return now.includes(typed) ? now : line ? `${now} / ${typed}` : `${now}\n\nThe other wording:\n\n${typed}`;
}

/** After a save: its field says what is stored, unless more was typed since. */
export function settle(key, typed, stored) {
  const field = document.querySelector(`[data-keep="${CSS.escape(key)}"]`);
  if (field) {
    if (field.value === typed) field.value = stored;
    field.defaultValue = stored;
  }
  if (stored !== typed) toast('Another screen changed this too. Both wordings are kept.', 'warn');
}

/**
 * Presses on one screen, done one after the other, so that a second choice made
 * while the first is being saved is not lost. `run(work, what)` resolves as
 * `work` does. The same `what` pressed again before it is done is one press,
 * and gives null. Never run one from inside another: it would wait for itself.
 */
export function inTurn() {
  const held = new Set();
  let last = Promise.resolve();
  let waiting = 0;
  const run = (work, what = null) => {
    if (what !== null && held.has(what)) return null;
    if (what !== null) held.add(what);
    waiting += 1;
    const mine = last.then(work).finally(() => { waiting -= 1; held.delete(what); });
    last = mine.catch(() => {});
    return mine;
  };
  run.waiting = () => waiting;
  return run;
}

/**
 * A field that saves when it is left, found by its data-keep. `save(typed, was)`
 * may resolve what was stored, when that is not what was typed. `after` runs
 * when the field says what is stored.
 */
export function savedField(field, save, after = null) {
  const key = field.dataset.keep;
  whenTyped(field, async (typed, was) => {
    try {
      settle(key, typed, await save(typed, was) ?? typed);
      after?.();
    } catch (err) {
      giveBack(key, typed, was);
      toast(err.message || String(err), 'bad');
    }
  });
}

/** Redraw `root` with `paint`, keeping what somebody is in the middle of. */
export function keeping(root, paint) {
  const kept = captureFields(root);
  const out = paint();
  restoreFields(root, kept);
  return out;
}

/**
 * How far a box was scrolled inside, by its name: a redraw builds it anew.
 *
 * The browser tells of a scroll with its next frame, and a redraw may come
 * before that. So the box on the screen is asked itself, right before it goes
 * (captureFields). One that is gone says 0 and is not listened to, nor is one
 * that waits to be put where the last one was.
 */
const places = new Map();        // name -> { top, due } of the newest box of that name
const placeOf = new WeakMap();   // box -> the same
const isNewest = (box) => places.get(box.dataset.scroll) === placeOf.get(box);
const isUp = (box) => box.isConnected && box.clientHeight > 0;
function lookAt(box) {
  const place = placeOf.get(box);
  if (place && !place.due && isNewest(box) && isUp(box)) place.top = box.scrollTop;
}
/** Put it back. True when that is done, or no longer this box's to do. */
function putBack(box) {
  const place = placeOf.get(box);
  if (!place.due || !isNewest(box)) return true;
  if (!isUp(box)) return false;
  box.scrollTop = place.top;
  place.due = false;
  return true;
}
/** It is off the page for a moment, which takes it back to its top: where it was, once it stands there again. */
export function staysInPlace(box) {
  lookAt(box);
  const place = placeOf.get(box);
  if (!place) return;
  place.due = place.top > 0;
  queueMicrotask(() => {
    if (putBack(box) || typeof ResizeObserver === 'undefined') return;
    const eyes = new ResizeObserver(() => { if (putBack(box)) eyes.disconnect(); });
    eyes.observe(box);
  });
}
/** A box that is scrolled inside, and stays where it was over a redraw. `name` says what is in it. */
export function keepsPlace(name, box) {
  const place = { top: places.get(name)?.top || 0, due: false };
  places.set(name, place);
  placeOf.set(box, place);
  box.dataset.scroll = name;
  box.addEventListener('scroll', () => lookAt(box), { passive: true });
  staysInPlace(box);
  return box;
}
/** The next one of this name, or of what stands in it (`name:...`), begins at its top. */
export function fromItsTop(name) {
  for (const key of [...places.keys()]) if (key === name || key.startsWith(`${name}:`)) places.delete(key);
}

/** A panel that can paint itself again, wherever it hangs: repaint() finds it by `mark`. */
export function selfPainting(mark, paint, attrs = {}) {
  const host = el('div', { ...attrs, [mark]: '' });
  host.paint = () => keeping(host, () => host.replaceChildren(...paint().filter(Boolean)));
  host.append(...paint().filter(Boolean));
  return host;
}
export const repaint = (mark) => document.querySelectorAll(`[${mark}]`).forEach((host) => host.paint?.());

export const $ = (sel, root = document) => root.querySelector(sel);

/** Signed number for modifiers: 3 -> "+3", -1 -> "-1". */
export const sign = (n) => `${n >= 0 ? '+' : ''}${n}`;

/* ------------------------------------------------------------------ */
/* toast                                                               */
/* ------------------------------------------------------------------ */

let toastTimer = null;

export function toast(message, kind = 'info') {
  setState({ toast: { message, kind, at: Date.now() } });
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => setState({ toast: null }), 4200);
}
