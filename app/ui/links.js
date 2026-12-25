/**
 * LINKS - a name written once, reached from everywhere.
 *
 * THE FORM. A link is written into the text itself, as Markdown writes one:
 *
 *   [Baron Vex](people/npc-baron-vex)
 *
 * the name as it was when it was picked, then the kind and the id. The kinds
 * are Find's: people, pages, places (the regions), factions, maps, heroes, and
 * monsters, which an adventure brings and which keep the words of the text. It
 * was chosen because every other reader makes sense of it: 3.0.1 shows it as
 * it stands, name first; Obsidian and any Markdown reader show "Baron Vex";
 * and it is part of the text, so a backup, a merge of two wordings and a copy
 * by hand all keep it. LINK in core/store.js is the pattern.
 *
 * THE NAME is what the target is called now, wherever the app shows a text:
 * md(), linked() and plainLinks() in core/store.js ask for it. A target that is
 * gone leaves the written name, as plain words. A name with a square bracket
 * in it is written with round ones, so that no name can end a link early or
 * start another; what is shown is the real name all the same.
 *
 * PLAYERS are never sent a link. tools/table.py puts the name in its place, or
 * "..." when they may not read the target or it is gone. The field says so to
 * the DM while they write.
 *
 * What there is to link to and where it is written of is all Find's index
 * (find-data.js). There is no second one.
 */

import { el, GAP, LINK, linked, linkTo, plainLinks, sendTyped, toast, watch } from '../core/store.js';
import * as session from '../core/session.js';
import { openEntry, openInStory } from '../modes/dm/shared.js';
import { around, fold } from './find-index.js';
import { GROUPS, openFinds } from './find-data.js';

export const KINDS = { people: 'Person', pages: 'Page', places: 'Region', factions: 'Faction', maps: 'Map', heroes: 'Hero' };
const PIN = { npc: 'people', page: 'pages', map: 'maps', region: 'places', faction: 'factions' };
const LETTER = /[\p{L}\p{N}]/u;

// Only an id that both patterns read as one can be linked to.
const canLink = (e) => e.group in KINDS && /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(e.id) && !e.id.includes('..');

document.addEventListener('click', (e) => {
  const at = e.target.closest?.('.ref[data-link]')?.dataset.link;
  if (!at || !session.isDm()) return;
  const [kind, id] = [at.slice(0, at.indexOf('/')), at.slice(at.indexOf('/') + 1)];
  openEntry(kind, id);
});

/* ------------------------------------------------------------------ */
/* the index, while a screen of the DM's needs it                      */
/* ------------------------------------------------------------------ */

let finds = null;
let due = false;
const watchers = new Set();        // { node, fn, seen }

function index() {
  if (finds || !session.isDm()) return finds;
  finds = openFinds((news) => {
    if (news.gone) { shut(); return; }
    if (due) return;
    due = true;
    setTimeout(() => { due = false; tell(); }, 30);      // reads end together
  });
  const stop = watch('mode', shut);
  const opened = finds;
  function shut() { stop(); opened.close(); if (finds === opened) finds = null; }
  return finds;
}

function tell() {
  for (const w of [...watchers]) {
    if (w.node.isConnected) { w.seen = true; w.fn(); } else if (w.seen) watchers.delete(w);
  }
}

// What there is to link to is read when somebody comes to a field, and not for
// one that is folded away or further down: the index is seven reads.
const near = new IntersectionObserver((seen) => {
  for (const { isIntersecting, target } of seen) if (isIntersecting) { near.unobserve(target); index(); }
}, { rootMargin: '100px' });

/**
 * Run `fn` now that `node` is on the page, and each time there is news. With
 * `field` the index may wait until that is on the screen.
 */
function follow(node, fn, field = null) {
  const w = { node, fn, seen: false };
  watchers.add(w);
  setTimeout(() => {
    if (!node.isConnected) { watchers.delete(w); return; }
    w.seen = true;
    if (!finds && field?.isConnected && !field.value.match(LINK)) near.observe(field); else index();
    fn();
  });
}

/** `node` with a text and its links in it, by the names they have now. */
export function linkedIn(node, text) {
  const paint = () => node.replaceChildren(...linked(text));
  paint();
  if (node.querySelector('.ref') || String(text).match(LINK)) follow(node, paint);
  return node;
}

/** This screen saved one of these kinds (campaigns, npcs, pages, maps). */
export const saved = (...kinds) => finds?.again(...kinds);

const reading = (group) => !finds || finds.state().reading.includes(group);
const entryOf = (kind, id) => finds?.finder.of(kind).find((e) => e.id === id) || null;

/* ------------------------------------------------------------------ */
/* names written without a link                                        */
/* ------------------------------------------------------------------ */

/** Where `name` stands in `text` as words of its own, spelled just so. */
function spots(text, name) {
  const out = [];
  for (let at = text.indexOf(name); at >= 0; at = text.indexOf(name, at + name.length)) {
    if (!LETTER.test(text[at - 1] || '') && !LETTER.test(text[at + name.length] || '')) out.push(at);
  }
  return out;
}
const isName = (s) => s.length > 2 && s !== 'No name' && s !== 'Unnamed';
const blank = (text, at, n) => `${text.slice(0, at)}${'\n'.repeat(n)}${text.slice(at + n)}`;

/** [{ name, entries, spots }]: the names in a text that are not links yet. The longest first. */
export function unlinked(text, self = '') {
  if (!finds || !text.trim()) return [];
  let bare = text.replace(LINK, (all) => '\n'.repeat(all.length));
  const here = new Map();
  for (const kind of Object.keys(KINDS)) {
    for (const e of finds.finder.of(kind)) {
      if (!isName(e.name) || !bare.includes(e.name) || !canLink(e) || `${kind}:${e.id}` === self) continue;
      here.set(e.name, [...(here.get(e.name) || []), e]);
    }
  }
  const out = [];
  for (const [name, entries] of [...here].sort((a, b) => b[0].length - a[0].length)) {
    const at = spots(bare, name);
    for (const i of at) bare = blank(bare, i, name.length);
    if (at.length) out.push({ name, entries, spots: at });
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* a field for a long text                                             */
/* ------------------------------------------------------------------ */

// What the DM pressed to leave a field must still be under the finger when
// they let go, so nothing around the field moves before that.
let down = false;
let waiting = [];
document.addEventListener('pointerdown', () => { down = true; }, true);
for (const up of ['pointerup', 'pointercancel']) {
  document.addEventListener(up, () => {
    down = false;
    const go = waiting;
    waiting = [];
    setTimeout(() => go.forEach((fn) => fn()), 50);
  }, true);
}
const letGo = (fn) => { if (down) waiting.push(fn); else setTimeout(fn, 50); };

/**
 * Let names be picked in a textarea, by "@" or "[[". Put what comes back right
 * after it: the list of names, what players will read, and the offer to link.
 * `readers()` says whether players may ever read this text. `view` also shows
 * the text with its links in place of the field until it is pressed. `offer`
 * is false where saving is a step of its own. `self` is "kind:id". `drawn`
 * makes the nodes to read out of the text, which is then shown so even without
 * a link in it.
 */
export function linkable(field, { readers = () => false, view = false, offer = true, self = '', grow = () => {}, drawn = null } = {}) {
  const shown = el('div', { class: 'link-view', hidden: true });
  const says = el('p', { class: 'link-says', role: 'status', hidden: true });
  const offers = el('div', { class: 'link-offers' });
  const more = el('div', { class: 'link-more' }, view ? shown : null, says, offers);
  const editing = () => document.activeElement === field;

  function warn() {
    const lost = new Map();
    if (readers()) {
      for (const [, name, kind, id] of field.value.matchAll(LINK)) {
        if (kind === 'monsters' || reading(kind)) continue;
        const e = entryOf(kind, id);
        if (!e || e.hidden || e.some) {
          lost.set(`${kind}/${id}`, `${e?.name || name || 'a name'} is ${!e ? 'gone' : e.hidden ? 'hidden' : 'shown to some heroes only'}`);
        }
      }
    }
    const all = [...lost.values()].some((x) => !x.endsWith('heroes only'));
    const words = lost.size ? `${all ? 'Players' : 'Some players'} will read "${GAP}" here: ${[...lost.values()].join(', ')}.` : '';
    if (says.textContent !== words) says.textContent = words;
    says.hidden = !words;
  }

  function paint() {
    warn();
    const has = field.value.search(LINK) >= 0 || (drawn && field.value.trim());
    const read = view && has && !editing();
    field.classList.toggle('is-behind', read);
    shown.hidden = !read;
    if (read && drawn) shown.replaceChildren(...drawn(field.value));
    else if (read) shown.replaceChildren(...field.value.split(/\n{2,}/).map((p) => el('p', {}, linked(p))));
    const found = offer && !editing() && finds && !reading('people') && !reading('pages') ? unlinked(field.value, self) : [];
    offers.replaceChildren(...found.slice(0, 3).map((it) => el('div', { class: 'link-offer' },
      el('span', {}, `${it.name} is written here ${it.spots.length === 1 ? 'once' : `${it.spots.length} times`} without a link.`),
      it.entries.slice(0, 4).map((e) => el('button', { type: 'button', class: 'act ghost small', onClick: () => link(it.name, e) },
        it.entries.length > 1 ? `Link the ${KINDS[e.group].toLowerCase()}` : it.spots.length === 1 ? 'Link it' : 'Link them')))));
  }

  function link(name, e) {
    const it = unlinked(field.value, self).find((x) => x.name === name);
    if (!it) { paint(); return; }
    let text = field.value;
    for (const at of [...it.spots].reverse()) text = text.slice(0, at) + linkTo(e.group, e.id, e.name) + text.slice(at + name.length);
    field.value = text;
    field.dispatchEvent(new Event('input', { bubbles: true }));
    sendTyped(more.parentElement);
    paint();
  }

  shown.addEventListener('click', (e) => { if (!e.target.closest('.ref')) field.focus({ preventScroll: true }); });
  field.addEventListener('focus', () => {
    field.classList.remove('is-behind');
    shown.hidden = true;
    grow(field);
    index();
  });
  field.addEventListener('blur', () => letGo(() => { if (field.isConnected && !editing()) paint(); }));
  field.addEventListener('input', warn);
  picker(field, more, self);
  follow(more, paint, field);
  return more;
}

/* ---- the list of names while typing ---- */

const ASKS = [/\[\[([^[\]\n]{0,60})$/, /(?:^|[\s("'\u2018\u201c\u2014/-])@([^@[\]\n]{0,60})$/];
let lists = 0;

/** What is being asked for at the caret: { from, typed }, or null. */
function askedAt(field) {
  if (field.selectionStart !== field.selectionEnd) return null;
  const before = field.value.slice(Math.max(0, field.selectionStart - 80), field.selectionStart);
  for (const [i, ask] of ASKS.entries()) {
    const m = before.match(ask);
    if (m) return { from: field.selectionStart - m[1].length - (i ? 1 : 2), typed: m[1], bracket: !i };
  }
  return null;
}

/** How far down the field the line of the caret ends. */
function caretFoot(field) {
  const as = getComputedStyle(field);
  const copy = el('div', { 'aria-hidden': 'true' });
  for (const k of ['font', 'letterSpacing', 'padding', 'border', 'boxSizing', 'lineHeight', 'tabSize']) copy.style[k] = as[k];
  Object.assign(copy.style, { position: 'absolute', visibility: 'hidden', whiteSpace: 'pre-wrap', overflowWrap: 'break-word', width: `${field.offsetWidth}px` });
  const mark = el('span', {}, '.');
  copy.append(field.value.slice(0, field.selectionStart), mark);
  field.after(copy);
  const foot = mark.offsetTop + mark.offsetHeight - field.scrollTop;
  copy.remove();
  return Math.min(foot, field.offsetHeight);
}

function picker(field, more, self) {
  const id = `link-list-${lists += 1}`;
  const list = el('div', { id, class: 'link-list', role: 'listbox', 'aria-label': 'Names to link', hidden: true });
  const said = el('span', { class: 'vh', role: 'status' });
  more.append(list, said);
  field.setAttribute('aria-autocomplete', 'list');
  field.setAttribute('aria-controls', id);
  let hits = [];
  let at = 0;
  let ask = null;
  let refused = null;      // Escape: not again for this one

  const shut = () => {
    ask = null;
    list.hidden = true;
    field.removeAttribute('aria-activedescendant');
  };
  function mark() {
    [...list.querySelectorAll('[role=option]')].forEach((row, i) => {
      row.setAttribute('aria-selected', String(i === at));
      if (i === at) { field.setAttribute('aria-activedescendant', row.id); row.scrollIntoView({ block: 'nearest' }); }
    });
  }
  function look() {
    const now = document.activeElement === field ? askedAt(field) : null;
    if (!now || now.from === refused) { if (!now) refused = null; shut(); return; }
    index();
    if (!finds) { shut(); return; }
    const found = finds.finder.search(now.typed, { only: Object.keys(KINDS), most: 8 });
    hits = found.groups.flatMap((g) => g.hits).filter((e) => canLink(e) && `${e.group}:${e.id}` !== self).slice(0, 8);
    const wait = ['people', 'pages'].some(reading);
    // "@ the gate, " is somebody writing, not asking.
    if (!hits.length && !wait && now.typed && !now.bracket) { shut(); return; }
    if (!ask || ask.typed !== now.typed) at = 0;
    ask = now;
    at = Math.min(at, Math.max(0, hits.length - 1));
    list.replaceChildren(...(hits.length ? hits.map((e, i) => el('div', { id: `${id}-${i}`, role: 'option', class: 'link-row',
      onMousedown: (ev) => ev.preventDefault(), onClick: () => pick(e) },
    el('strong', {}, e.name), el('span', {}, `${KINDS[e.group]}${e.hidden ? ', hidden' : e.some ? ', for some heroes' : ''}`)))
      : [el('p', { class: 'link-none' }, wait ? 'Reading the names...' : now.typed ? 'Nobody and nothing by that name.' : 'Type a name.')]));
    list.hidden = false;
    list.style.top = `${field.offsetTop + caretFoot(field) + 4}px`;
    said.textContent = hits.length ? `${hits.length} ${hits.length === 1 ? 'name' : 'names'}. Arrow keys choose, Enter links.` : '';
    mark();
  }
  function pick(e) {
    const { from } = ask;
    const to = field.selectionStart;
    const words = linkTo(e.group, e.id, e.name);
    shut();
    field.focus();
    field.setSelectionRange(from, to);
    // So that undo takes it back. Not every browser has it.
    if (!document.execCommand?.('insertText', false, words)) {
      field.setRangeText(words, from, to, 'end');
      field.dispatchEvent(new Event('input', { bubbles: true }));
    }
    said.textContent = `Linked to ${e.name}.`;
  }

  field.addEventListener('input', look);
  field.addEventListener('click', look);
  field.addEventListener('blur', shut);
  field.addEventListener('keydown', (e) => {
    if (!ask || e.isComposing) return;
    if (e.key === 'Escape') { refused = ask.from; shut(); } else if (!hits.length) return;
    else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { at = (at + (e.key === 'ArrowDown' ? 1 : hits.length - 1)) % hits.length; mark(); }
    else if ((e.key === 'Enter' || e.key === 'Tab') && !e.shiftKey) pick(hits[at]);
    else return;
    e.preventDefault();
    e.stopPropagation();
  });
  follow(list, () => { if (ask) look(); }, field);
}

/* ------------------------------------------------------------------ */
/* where an entry is written of                                        */
/* ------------------------------------------------------------------ */

/** The texts of a record as they are saved, with their links. */
const TEXTS = {
  people: (p) => [p.where, p.want, ...(Array.isArray(p.notes) ? p.notes : [])],
  pages: (p) => p.parts.map((x) => x.text),
  places: (r) => [r.note],
  factions: (f) => [f.agenda],
  maps: ({ pin }) => (pin ? [pin.tell, pin.note] : []),
};

/**
 * { linked, named, story }, each [{ e, text }]: entries that link to it, those
 * that only name it, and lines of the Story, newest first. "Only me" lines are
 * not in the index of a DM, so they cannot be here.
 */
export function writtenOf(kind, id) {
  const out = { linked: [], named: [], story: [] };
  const target = finds?.known(kind, id);
  if (!target) return out;
  const token = `](${kind}/${id})`;
  const low = isName(target) ? fold(target) : null;
  const names = (text) => typeof text === 'string' && spots(text, target).length > 0;
  for (const [group, textsOf] of Object.entries(TEXTS)) {
    for (const e of finds.finder.of(group)) {
      if (group === kind && e.id === id) continue;
      const rec = finds.record(group, e.id);
      const texts = textsOf(rec).filter((t) => typeof t === 'string' && t);
      const link = texts.find((t) => t.includes(token));
      if (link) out.linked.push({ e, text: plainLinks(link) });
      else if (rec.pin && PIN[rec.pin.linkKind] === kind && rec.pin.linkId === id) out.linked.push({ e, text: 'This pin opens it' });
      else if (low && texts.length && (e.textFold ?? fold(e.text())).includes(low)) {
        const said = texts.map((t) => t.replace(LINK, ' ')).find(names);
        if (said) out.named.push({ e, text: said });
      }
    }
  }
  for (const e of finds.finder.of('events')) {
    const { ev } = finds.record('events', e.id);
    const p = ev.payload || {};
    const text = [e.name, p.text].find((t) => typeof t === 'string' && (t.includes(token) || (low && t.includes(target) && names(t))));
    if (text || (kind === 'factions' && p.factionId === id) || (kind === 'places' && p.regionId === id)) {
      out.story.push({ e, text: plainLinks(text || e.name) });
    }
  }
  return out;
}

const FEW = 8;
const opened = new Set();       // lists shown whole, by "kind:id:list"

/** The part of an entry in the World book that lists all that. */
export function writtenPanel(kind, id) {
  const box = el('section', { class: 'book-written', 'aria-label': 'Where this is written of' });
  let painted = null;
  const day = (ts) => { const d = new Date(ts); return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString([], { day: 'numeric', month: 'short', year: 'numeric' }); };
  const row = ({ e, text }) => {
    const story = e.group === 'events';
    const bits = around(text, finds.known(kind, id) || '', 50);
    return el('button', { type: 'button', class: 'written-row', onClick: () => {
      const rec = finds?.record(e.group, e.id);
      if (!rec) { toast('That is gone', 'warn'); return; }
      if (story) openInStory(rec.ev); else openEntry(e.group, e.id);
    } }, el('strong', {}, story ? e.hero || 'The Story' : e.name),
    el('small', {}, story ? day(e.ts) : e.group === 'pages' || e.group === 'maps' ? e.about : KINDS[e.group]),
    el('span', {}, bits ? [bits[0], el('mark', {}, bits[1]), bits[2]] : text.slice(0, 120)));
  };
  const part = (key, title, list) => {
    if (!list.length) return null;
    const all = opened.has(`${kind}:${id}:${key}`);
    return el('div', {}, el('h5', {}, title), list.slice(0, all ? 200 : FEW).map(row),
      !all && list.length > FEW ? el('button', { type: 'button', class: 'act ghost small', onClick: () => {
        opened.add(`${kind}:${id}:${key}`);
        paint();
      } }, `Show all ${list.length}`) : all && list.length > 200 ? el('p', { class: 'muted fine' }, `The first 200 of ${list.length}.`) : null);
  };
  function paint() {
    if (!finds) return;
    const { linked: links, named, story } = writtenOf(kind, id);
    const { reading: left, lost } = finds.state();
    const mine = [...Object.keys(TEXTS), 'events'];
    const wait = mine.filter((g) => left.includes(g));
    const gone = mine.filter((g) => lost.includes(g)).map((g) => GROUPS[g].toLowerCase());
    // Pressed or read right now: the same rows stay the same nodes.
    const says = JSON.stringify([links, named, story].map((l) => l.map(({ e, text }) => [e.group, e.id, e.name, e.about, text])))
      + wait + gone + [...opened].length;
    if (says === painted) return;
    painted = says;
    const none = !links.length && !named.length && !story.length;
    box.replaceChildren(...[el('h4', {}, 'Where this is written of'),
      part('linked', 'Linked from', links), part('named', 'Named without a link', named), part('story', 'In the Story', story),
      wait.length ? el('p', { class: 'muted fine' }, 'Still reading...') : none
        ? el('p', { class: 'muted fine' }, 'Nowhere yet. Type @ and a name in any text to link to it.') : null,
      gone.length ? el('p', { class: 'muted fine' }, `Could not read: ${gone.join(', ')}.`) : null].filter(Boolean));
  }
  follow(box, paint);
  return box;
}

/** Tall enough for all of its words, so that a long text is simply read. */
export function grow(area) {
  if (CSS.supports('field-sizing', 'content') || !area.isConnected) return;
  const at = window.scrollY;
  area.style.height = 'auto';
  area.style.height = `${area.scrollHeight + 2}px`;
  window.scrollTo(0, at);
}
