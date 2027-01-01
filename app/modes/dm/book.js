/**
 * WORLD BOOK - everything the DM has written down, in one place.
 *
 * People, regions, factions and pages, with one search over names and text. A
 * list beside a reading pane; on a phone, one and then the other. An entry is
 * read and edited in the same fields, and each says who can read it. That is
 * decided in tools/table.py (redact_campaign, redact_npc, redact_page), not here.
 *
 * Text saves when the field is left, by whatever road. A save never redraws
 * the page: the click that left the field would land on a row that had just
 * been replaced. What is typed and not saved yet is in `drafts` (core/store.js).
 */

import {
  el, toast, inTurn, inWords, keeping, plainLinks, whenTyped, sendTyped, giveBack, bothWordings, settle, drafts,
} from '../../core/store.js';
import { changeRecord, dataFile, db } from '../../core/db.js';
import * as live from '../../core/live.js';
import {
  activeCampaign, changeCampaign, writePerson, newRegion, newFaction, castOf, setShown, logStanding,
} from '../../core/campaign.js';
import { standingWords } from '../../core/regard.js';
import { drawPortrait } from '../../core/portraits.js';
import { lookWords } from '../../core/book-voice.js';
import { lookLine } from './voice.js';
import { go } from '../../app.js';
import { wantedInBook } from './shared.js';
import { callButtons } from './callit.js';
import { peopleQuestion } from './whose-people.js';
import { metBox } from './met.js';
import { grow, linkable, saved as tellLinks, writtenPanel } from '../../ui/links.js';
import {
  PAGE_KINDS, addPage, addPart, changePage, changePart, keepPages, loreOf, moveLore, pagesOf,
  isShownPage, partsOf, removePage, removePart, shownTo, sorter,
} from '../../core/pages.js';
import { questFields } from './quests.js';
import { personFields } from './social.js';
import { eventFields } from './timeline.js';
import { sureToShow } from './days.js';
import { lineOf } from '../../core/timeline.js';
import { questStart, stateOf, STATES } from '../../core/quests.js';
import { asKind, heroName, hideAgain, openTo, pageItem, tell } from '../../core/reveal.js';
import { askToHide, revealRow, tellNow } from './reveal.js';
import { mustFind, isShown, changeNote, addNote, patched } from './book-data.js';
import { handoutFields } from './handing.js';
import { clampRepute } from '../shop/pricing.js';
import { pagesIn } from '../../core/adventure.js';
import { adventureEnd, adventureTop, boxField, partsDrawn } from './adventure-pages.js';

export const title = 'World book';

const KINDS = {
  people: { label: 'People', one: 'person', add: 'A person' },
  // The regions of the campaign. A place is a page, and may lie in one.
  places: { label: 'Regions', one: 'region', add: 'A region' },
  factions: { label: 'Factions', one: 'faction', add: 'A faction' },
  pages: { label: 'Pages', one: 'page' },
};
const PAGE = {
  lore: { label: 'Lore', one: 'Lore', add: 'Lore' },
  place: { label: 'Places', one: 'Place', add: 'A place' },
  quest: { label: 'Quests', one: 'Quest', add: 'A quest' },
  handout: { label: 'Handouts', one: 'Handout', add: 'A handout' },
  event: { label: 'Timeline', one: 'Event', add: 'An event' },
  recap: { label: 'Recaps', one: 'Recap', add: 'A recap' },
};
const FEW = 8;        // of each kind, when all four are listed
const ROWS = 200;

let container = null;
let unsubscribe = null;
let campaign = null;
let everybody = [];
let terrains = [];
let book = {};             // kind -> its entries, by name
let shown = ROWS;
let listAt = 0;            // where the list was, for the way back on a phone
const turn = inTurn();
const view = { kind: 'all', page: 'all', find: '', open: null };
const seen = new Map();    // `kind:id` -> { campaignId, name, rec }: entries opened here, as last read
const pages = keepPages();
let moving = false;         // older lore is being made into pages
let stuck = null;          // why some of it could not be
const removed = new Set(); // people removed here, for a list asked for before

export async function render(root) {
  container = root;
  const feed = live.fromHere();
  const want = wantedInBook();
  if (want) {
    view.open = want;
    view.find = '';
    view.kind = 'all';
    view.page = 'all';
  }
  const [tables] = await Promise.all([dataFile('dm-tables.json', null), refresh()]);
  if (!view.open) view.open = history.state?.entry || null;   // the page was loaded again
  terrains = Object.keys(tables?.terrain || {}).filter((k) => !k.startsWith('_'));
  draw();
  if (want) showEntry();
  step();

  const left = () => root !== container || root.dataset.rendered !== 'dm-book';
  if (left()) return;
  moveOld();
  if (unsubscribe) unsubscribe();
  const stop = feed.subscribe(['campaigns', 'npcs', 'pages'], async (news) => {
    if (left()) { stop(); return; }
    await refresh(news);
    if (left()) return;
    draw();
    if (!stuck) moveOld();
  });
  unsubscribe = stop;
}

/** Read again. What was saved here since the question was asked is newer. */
async function refresh(news = null) {
  const kinds = !news || news.gap ? null : new Set(news.changes.map((c) => c.kind));
  const newer = (a, b) => String(a?.updatedAt || '') > String(b?.updatedAt || '');
  await Promise.all([
    (!kinds || kinds.has('campaigns')) && activeCampaign().then((c) => {
      if (!(campaign && c?.id === campaign.id && newer(campaign, c))) campaign = c;
    }),
    // A read that fails is not an empty book: the last list stands.
    (!kinds || kinds.has('npcs')) && db.list('npcs').then((list) => {
      const mine = new Map(everybody.map((p) => [p.id, p]));
      everybody = list.filter((p) => !removed.has(p.id))
        .map((p) => (newer(mine.get(p.id), p) ? mine.get(p.id) : p));
    }).catch(() => {}),
    (!kinds || kinds.has('pages')) && pages.read(news || { gap: true, changes: [] }).catch(() => {}),
  ]);
}

/** Lore from before there were pages. It is on the campaign until it has moved. */
async function moveOld() {
  if (moving || !loreOf(campaign).length) return;
  moving = true;
  stuck = null;
  draw();
  try { keepCampaign(await moveLore(campaign)); } catch (err) { stuck = err.message || String(err); }
  await refresh();
  moving = false;
  if (container.dataset.rendered === 'dm-book') draw();
}

/* ------------------------------------------------------------------ */
/* saving                                                              */
/* ------------------------------------------------------------------ */

function keepCampaign(saved) {
  if (campaign?.id === saved.id && String(saved.updatedAt || '') >= String(campaign.updatedAt || '')) campaign = saved;
}

const amend = async (change) => { keepCampaign(await changeCampaign(campaign, change)); tellLinks('campaigns'); };

/** `save(record)` resolves the person as saved. */
async function amendPerson(id, save) {
  const saved = await save(mustFind(everybody, id));
  everybody = everybody.map((p) => (p.id === id ? saved : p));
  tellLinks('npcs');
}

/** For a button: says so when it was not saved, and draws again either way. */
async function press(act, what = null) {
  const doing = turn(act, what);
  if (!doing) return false;
  let did = true;
  try { await doing; } catch (err) { did = false; toast(err.message || String(err), 'bad'); }
  // Drawn between two, the choice still waiting would jump back for a moment.
  if (!turn.waiting() && container.dataset.rendered === 'dm-book') draw();
  return did;
}

/** How each kind saves some of its fields. */
const SAVES = {
  people: (id, patch) => amendPerson(id, (p) => changeRecord('npcs', p, (n) => patched({ ...n }, patch))),
  places: (id, patch) => amend((c) => { patched(mustFind(c.regions, id), patch); }),
  factions: (id, patch) => amend((c) => { patched(mustFind(c.factions, id), patch); }),
  pages: (id, patch) => amendPage(id, (p) => changePage(p, (n) => patched({ ...n }, patch))),
};

/** `save(page)` resolves the page as saved. */
async function amendPage(id, save) {
  pages.put(await save(mustFind(pages.all(), id)));
  tellLinks('pages');
}

/** What dm/reveal.js wants of a screen. `act` resolves the page as saved, or null. */
const revealHost = () => ({ campaign, redraw: () => { if (container.dataset.rendered === 'dm-book') draw(); },
  act: async (save, what) => {
    let saved = null;
    const did = await press(async () => { saved = await save(); pages.put(saved); tellLinks('pages'); }, what);
    return did ? saved : null;
  } });

async function setStanding(id, value) {
  await SAVES.factions(id, { standing: value });
  await logStanding(campaign, mustFind(campaign.factions, id), value);
}

/* ------------------------------------------------------------------ */
/* the entries                                                         */
/* ------------------------------------------------------------------ */

const words = (...parts) => parts.flat().filter((s) => typeof s === 'string' && s.trim()).map(plainLinks);

/** One shape for all four: { kind, id, name, about, hidden, text }. */
function gather() {
  const some = (list) => (Array.isArray(list) ? list : []).filter((x) => x?.id);
  const made = {
    people: castOf(everybody, campaign).map((p) => ({ id: p.id, name: p.name, about: plainLinks(p.where),
      hidden: !isShown(p), text: words(p.where, p.want && `Wants: ${p.want}`, p.notes || []) })),
    places: some(campaign?.regions).map((r) => ({ id: r.id, name: r.name, about: r.terrain || '',
      hidden: r.shown === false && r.id !== campaign.currentRegionId, text: words(r.note, r.terrain) })),
    factions: some(campaign?.factions).map((f) => ({ id: f.id, name: f.name, about: standingWords(f.standing),
      hidden: !f.public, text: words(f.agenda) })),
    pages: pagesOf(pages.all(), campaign).map((p) => {
      const text = words(partsOf(p).map((x) => x.text),
        p.kind === 'quest' ? [p.reward, ...(Array.isArray(p.steps) ? p.steps : []).map((x) => x?.text)] : []);
      return { id: p.id, within: p.within, order: p.order, depth: p.depth, name: p.name || (p.kind === 'event' ? plainLinks(lineOf(p)).slice(0, 90) : ''), page: p.kind, hidden: !isShownPage(p), text,
        about: [[p.kind === 'quest' ? `Quest, ${STATES[stateOf(p)].toLowerCase()}` : PAGE[p.kind]?.one, regionName(p)].filter(Boolean).join(' in '), (text[0] || '').slice(0, 90)].filter(Boolean).join('. ') };
    }),
  };
  for (const [kind, list] of Object.entries(made)) {
    for (const e of list) { e.kind = kind; e.name = String(e.name || '').trim() || 'No name'; }
    list.sort((a, b) => sorter.compare(a.name, b.name));
  }
  // The parts of an adventure stand under it, in the order of the book.
  const roots = new Map(made.pages.map((e) => [e.id, e]));
  for (const e of made.pages) e.under = roots.get(e.within) || null;
  const place = (e) => (e.under ? e.order ?? 0 : -1);
  made.pages.sort((a, b) => {
    const [x, y] = [a.under || a, b.under || b];
    return x === y ? place(a) - place(b) : sorter.compare(x.name, y.name) || x.id.localeCompare(y.id);
  });
  return made;
}

/** The region a place or a quest is in, by name. */
const regionName = (p) => (['place', 'quest'].includes(p.kind) && (campaign?.regions || []).find((r) => r?.id === p.regionId)?.name) || '';

const asked = () => view.find.toLowerCase().split(/\s+/).filter(Boolean);
/** Every word typed has to be somewhere in the entry, in any order. */
function matches(e, terms) {
  if (!terms.length) return true;
  e.hay ??= `${e.name}\n${e.text.join('\n')}`.toLowerCase();
  return terms.every((w) => e.hay.includes(w));
}

/** The words around the first hit that the name does not already show. */
function excerpt(e, terms) {
  const hit = terms.find((w) => !e.name.toLowerCase().includes(w));
  if (!hit) return e.about || (e.text[0] || '').slice(0, 90);
  const part = e.text.find((t) => t.toLowerCase().includes(hit)) || '';
  const at = Math.max(0, part.toLowerCase().indexOf(hit) - 30);
  return `${at ? '...' : ''}${part.slice(at, at + 110).replace(/\s+/g, ' ')}`;
}

const isOpen = (e) => view.open?.kind === e.kind && view.open?.id === e.id;

/* ------------------------------------------------------------------ */
/* the page                                                            */
/* ------------------------------------------------------------------ */

function draw() {
  const top = container.querySelector('.book-rows')?.scrollTop || 0;
  keeping(container, () => {
    book = gather();
    const gone = view.open && !book[view.open.kind]?.some(isOpen);
    const words_ = gone && leftOver().includes(`${view.open.kind}:${view.open.id}`);
    if (gone && !words_) view.open = null;
    container.replaceChildren(el('div', { class: `book${view.open ? ' is-open' : ''}` }, listPanel(), words_ ? gonePane() : pane()));
    container.querySelectorAll('.book-pane textarea').forEach(grow);
  });
  const rows = container.querySelector('.book-rows');
  if (rows) rows.scrollTop = top;
}

/** An entry was not where it was: read again, and draw what is there. */
async function lookAgain() {
  await refresh().catch(() => {});
  if (container.dataset.rendered === 'dm-book') draw();
}

function listPanel() {
  const panel = el('div', { class: 'panel rivets book-list' });
  const visible = castOf(everybody, campaign).filter(isShown).length;
  const all = book.people.length;
  panel.append(el('div', { class: 'book-head' }, el('span', { class: 'lvl' }, campaign?.name || 'No campaign yet'),
    all ? el('span', { class: 'chip book-count' }, `Players can see ${visible} of ${all} ${all === 1 ? 'person' : 'people'}`) : null));
  if (!campaign) {
    panel.append(el('p', { class: 'fine' }, 'Regions, factions and pages belong to a campaign. Begin one on Campaign.'),
      el('div', { class: 'btnrow' }, el('button', { class: 'act', onClick: () => go('dm-deck') }, 'Go to Campaign')));
  }
  const lore = oldLore();
  if (lore) panel.append(lore);
  const notice = oldPeople();
  if (notice) panel.append(notice);
  const newly = metBox(campaign, { cast: () => everybody, then: async (what) => { if (what === 'npcs') await refresh(); else keepCampaign(what); draw(); } });
  if (newly) panel.append(newly);
  const whose = peopleQuestion({ people: everybody, campaign, inside: true, after: async () => { await refresh(); draw(); } });
  if (whose) panel.append(whose);
  for (const key of leftOver()) {
    const [kind, id] = split(key);
    if (isOpen({ kind, id })) continue;
    panel.append(el('div', { class: 'strip book-notice', role: 'note' },
      el('span', { class: 'grow' }, `${seen.get(key).name} was removed on another screen. What you typed is still here.`),
      el('button', { class: 'act small', onClick: () => openEntry({ kind, id }) }, 'Read it')));
  }

  const found = el('div', { class: 'book-found' });
  const paint = () => found.replaceChildren(...foundParts());
  panel.append(el('input', {
    type: 'search', value: view.find, 'data-keep': 'book-search', class: 'desk-search',
    placeholder: 'Search names and text', 'aria-label': 'Search the World book',
    onInput: (e) => {
      if (view.find === e.target.value) return;
      view.find = e.target.value;
      shown = ROWS;
      paint();
    },
  }), adder(), ...(campaign ? [notesInOut()] : []), found);
  paint();
  return panel;
}

function pickKind(kind, page = 'all') {
  view.kind = kind;
  view.page = page;
  shown = ROWS;
  draw();
  const rows = container.querySelector('.book-rows');
  if (rows) rows.scrollTop = 0;
}

function foundParts() {
  const terms = asked();
  const hits = Object.fromEntries(Object.keys(KINDS).map((k) => [k, book[k].filter((e) => matches(e, terms))]));
  const total = Object.values(hits).reduce((n, l) => n + l.length, 0);
  const bar = el('div', { class: 'btnrow book-kinds' });
  for (const [kind, label, n] of [['all', 'All', total], ...Object.entries(KINDS).map(([k, v]) => [k, v.label, hits[k].length])]) {
    bar.append(el('button', { class: 'act ghost small', 'aria-pressed': String(view.kind === kind),
      'data-keep': `book:kind:${kind}`, onClick: () => pickKind(kind) }, `${label} ${n}`));
  }
  const bars = [bar];
  if (view.kind === 'pages') {
    const all = hits.pages;
    if (view.page !== 'all') hits.pages = all.filter((e) => e.page === view.page);
    bars.push(el('div', { class: 'btnrow book-kinds', role: 'group', 'aria-label': 'Kind of page' },
      [['all', 'All pages', all.length], ...PAGE_KINDS.map((k) => [k, PAGE[k].label, all.filter((e) => e.page === k).length])]
        .map(([k, label, n]) => el('button', { class: 'act ghost small', 'aria-pressed': String(view.page === k),
          'data-keep': `book:page:${k}`, onClick: () => pickKind('pages', k) }, `${label} ${n}`))));
  }
  const rows = el('div', { class: 'book-rows' });
  const none = terms.length ? `Nothing matches "${view.find.trim()}".` : 'Nothing written down yet.';
  if (view.kind === 'all') {
    for (const [kind, list] of Object.entries(hits)) {
      if (!list.length) continue;
      rows.append(el('h4', { class: 'eyebrow' }, KINDS[kind].label), ...list.filter((e) => terms.length || !e.under).slice(0, FEW).map((e) => row(e, terms)));
      if (list.length > FEW) {
        rows.append(el('button', { class: 'act ghost small book-more', onClick: () => pickKind(kind) },
          `Show all ${list.length} in ${KINDS[kind].label}`));
      }
    }
  } else {
    const list = hits[view.kind];
    rows.append(...list.slice(0, shown).map((e) => row(e, terms)));
    if (list.length > shown) {
      rows.append(el('button', { class: 'act ghost small book-more', onClick: (ev) => {
        const more = list.slice(shown, shown + ROWS).map((e) => row(e, terms));
        shown += ROWS;
        if (list.length > shown) ev.target.before(...more); else ev.target.replaceWith(...more);
        more[0]?.focus({ preventScroll: true });
      } }, 'Show more'));
    }
  }
  if (!rows.children.length) rows.append(el('p', { class: 'empty', role: 'status' }, none));
  return [...bars, rows];
}

function row(e, terms) {
  const about = excerpt(e, terms);
  return el('button', {
    type: 'button', class: `book-row${e.under && !terms.length && view.page === 'all' && view.kind === 'pages' ? ' is-under' : ''}`,
    style: e.under ? `--in:${Math.min(e.depth || 1, 5)}` : null, 'data-ref': `${e.kind}:${e.id}`, 'aria-current': isOpen(e) ? 'true' : null,
    onClick: () => openEntry(e),
  }, el('strong', {}, e.name), e.hidden ? el('span', { class: 'book-hidden' }, 'Hidden') : null,
  about ? el('span', { class: 'book-about' }, about) : null);
}

function openEntry(e) {
  if (!view.open) listAt = window.scrollY;
  sendTyped(container);
  view.open = { kind: e.kind, id: e.id };
  draw();
  showEntry();
  step();
}

/**
 * An open entry is one step in the browser's history, so that Back on a phone
 * closes the entry and not the World book. One entry after another is still
 * one step.
 */
function step() {
  if (container.dataset.rendered !== 'dm-book' || window.location.hash !== '#dm-book') return;
  if (!view.open) { if (history.state?.entry) history.back(); return; }
  history[history.state?.entry ? 'replaceState' : 'pushState']({ entry: { ...view.open } }, '');
}

window.addEventListener('popstate', () => {
  if (container?.dataset.rendered !== 'dm-book' || window.location.hash !== '#dm-book') return;
  const to = history.state?.entry || null;
  if (!to && view.open) closeEntry();
  else if (to && !isOpen(to)) openEntry(to);
});

/** The entry's name takes the focus, and on a phone comes into sight. */
function showEntry() {
  const head = container.querySelector('.book-pane h3');
  if (!head) return;
  head.focus({ preventScroll: true });
  const { top, bottom } = head.getBoundingClientRect();
  const under = document.querySelector('#chrome')?.getBoundingClientRect().bottom || 0;
  if (top < under || bottom > window.innerHeight) window.scrollBy(0, top - under - 70);
}

function closeEntry() {
  const was = view.open;
  sendTyped(container);
  view.open = null;
  draw();
  step();
  window.scrollTo(0, listAt);
  container.querySelector(`[data-ref="${CSS.escape(`${was.kind}:${was.id}`)}"]`)?.focus({ preventScroll: true });
}

/** After a save: the same row and heading, with what they say now. */
function sayAgain({ kind, id }) {
  book = gather();
  const e = book[kind].find((x) => x.id === id);
  const line = container.querySelector(`[data-ref="${CSS.escape(`${kind}:${id}`)}"]`);
  if (!e) return;
  line?.replaceChildren(...row(e, asked()).childNodes);
  const head = container.querySelector('.book-pane h3');
  if (head && isOpen(e)) head.textContent = e.name;
}

/* ---- what was saved by an older version ---- */

function oldLore() {
  const n = loreOf(campaign).length;
  if (!n || (!moving && !stuck)) return null;
  const many = n === 1 ? 'One lore entry is' : `${n} lore entries are`;
  return el('div', { class: 'strip book-notice', role: 'status' },
    el('span', { class: 'grow' }, moving ? `${many} being made into pages, hidden from players.`
      : `${many} not in the list yet. Nothing is lost. ${stuck}`),
    moving ? null : el('button', { class: 'act small', onClick: moveOld }, 'Try again'));
}

function oldPeople() {
  const old = castOf(everybody, campaign).filter((p) => p.shown === undefined);
  if (!campaign || !old.length || campaign.oldPeopleSeen) return null;
  return el('div', { class: 'strip book-notice', role: 'note' },
    el('span', { class: 'grow' }, old.length === 1 ? `Players can see ${old[0].name}, saved earlier.`
      : `Players can see ${old.length} people saved earlier.`),
    el('div', { class: 'btnrow' },
      el('button', { class: 'act small', disabled: turn.waiting() > 0, onClick: () => press(() => hideAll(old), 'old') }, 'Hide them all'),
      el('button', { class: 'act ghost small', disabled: turn.waiting() > 0,
        onClick: () => press(() => amend((c) => { c.oldPeopleSeen = true; }), 'old') }, 'Leave as they are')));
}

async function hideAll(old) {
  let failed = 0;
  let why = null;
  // A few at a time: one computer is answering, and there may be hundreds.
  for (let i = 0; i < old.length; i += 6) {
    // eslint-disable-next-line no-await-in-loop
    await Promise.all(old.slice(i, i + 6).map((p) => amendPerson(p.id, (now) => setShown(now, false))
      .catch((err) => { failed += 1; why = err; })));
  }
  if (failed) throw new Error(`${failed} of ${old.length} are not hidden yet. ${why.message}`);
  toast(old.length === 1 ? 'Hidden from players' : `${old.length} people are hidden from players`, 'ok');
}

/* ------------------------------------------------------------------ */
/* adding and removing                                                 */
/* ------------------------------------------------------------------ */

function adder() {
  const first = view.kind === 'all' ? 'people' : view.kind === 'pages' ? (PAGE[view.page] ? view.page : 'lore') : view.kind;
  const kinds = [...Object.entries(KINDS).filter(([, v]) => v.add), ...Object.entries(PAGE)]
    .filter(([k]) => campaign || k === 'people');
  // Keyed by the list it stands over, so that picking Lore offers lore.
  const kind = el('select', { 'aria-label': 'What to add', 'data-keep': `book:add-kind:${view.kind}:${view.page}` },
    kinds.map(([k, v]) => el('option', { value: k, selected: k === first }, v.add)));
  const name = el('input', { type: 'text', maxlength: '120', placeholder: 'Name', 'aria-label': 'Name of the new entry',
    'data-keep': 'book:add-name',
    onKeydown: (e) => { if (e.key === 'Enter') add(); } });
  const add = async () => {
    const said = name.value.trim();
    if (!said) { toast('Give it a name first', 'warn'); return; }
    name.value = '';
    let id = null;
    const page = PAGE[kind.value] ? kind.value : null;
    const which = page ? 'pages' : kind.value;
    if (await press(async () => { id = await ADDS[which](said, page); }, 'add')) {
      view.find = '';
      const box = container.querySelector('[data-keep="book-search"]');
      if (box) box.value = '';
      openEntry({ kind: which, id });
    } else {
      const again = container.querySelector('[data-keep="book:add-name"]');
      if (again && !again.value) again.value = said;
    }
  };
  return el('details', { class: 'desk-fold', 'data-keep': 'book:add', 'data-opened': 'false' },
    el('summary', {}, 'Add to the book'),
    el('div', { class: 'desk-add' }, kind, name, el('button', { class: 'act', onClick: add }, 'Add')));
}

const ADDS = {
  async people(name) {
    const plain = (s) => String(s || '').trim().toLowerCase();
    const had = castOf(everybody, campaign).find((p) => plain(p.name) === plain(name));
    if (had) { toast(`${had.name} is already here`, 'warn'); return had.id; }
    // Hidden until shown.
    const saved = await writePerson({ name, shown: false, ...(campaign ? { campaignId: campaign.id } : {}) });
    everybody = [...everybody.filter((p) => p.id !== saved.id), saved];
    tellLinks('npcs');
    return saved.id;
  },
  async places(name) {
    const region = newRegion(name);
    await amend((c) => {
      c.regions = [...(c.regions || []), region];
      if (!c.currentRegionId) c.currentRegionId = region.id;
    });
    return region.id;
  },
  async factions(name) {
    const made = newFaction(name);
    await amend((c) => {
      c.factions = [...(c.factions || []), { ...made, colour: newFaction(name, (c.factions || []).length).colour }];
    });
    return made.id;
  },
  async pages(name, kind) {
    const made = pages.put(await addPage({ campaignId: campaign.id, kind, name, ...(kind === 'quest' ? questStart() : {}) }));
    tellLinks('pages');
    return made.id;
  },
};

/** What a removal takes with it, in words. */
function goesWith(kind, rec) {
  if (kind === 'people') {
    const n = (rec.notes || []).length;
    return `This removes ${inWords(['where they are', 'what they want', 'their standing',
      ...(n ? [`${n} ${n === 1 ? 'note' : 'notes'}`] : []), ...(rec.portrait ? ['their picture'] : []), ...((rec.ties || []).length ? ['their ties'] : [])])}. The Story keeps what was played.`;
  }
  if (kind === 'places') {
    const next = (campaign.regions || []).find((r) => r.id !== rec.id);
    const here = campaign.currentRegionId === rec.id;
    return `This removes its note, its weather and its prices. Pages about places in it stay.${here
      ? ` The party is here now${next ? ` and will be in ${next.name}` : ''}.` : ''}`;
  }
  if (kind === 'factions') return 'This removes its agenda, its standing and its ties.';
  if (rec.adventure && !rec.within) return 'This removes this page alone. Its parts stay. "Take it all back" on it takes the whole adventure out.';
  return 'This removes all of its text.';
}

async function remove(kind, rec, name) {
  if (!window.confirm(`Remove ${name}?\n\n${goesWith(kind, rec)}`)) return;
  await press(async () => {
    if (kind === 'people') {
      await db.del('npcs', rec.id);
      removed.add(rec.id);
      everybody = everybody.filter((p) => p.id !== rec.id);
    } else if (kind === 'pages') {
      await removePage(rec.id);
      pages.drop(rec.id);
    }
    else if (kind === 'factions') await amend((c) => { c.factions = c.factions.filter((f) => f.id !== rec.id); });
    else {
      await amend((c) => {
        c.regions = c.regions.filter((r) => r.id !== rec.id);
        if (c.currentRegionId === rec.id) c.currentRegionId = c.regions[0]?.id || null;
      });
    }
    for (const key of [...drafts.keys()]) if (key.startsWith(`${kind}:${rec.id}:`)) drafts.delete(key);
    tellLinks('npcs', 'pages');
    toast(`${name} is removed`, 'ok');
  });
  if (!view.open) { step(); window.scrollTo(0, listAt); }
}

/* ------------------------------------------------------------------ */
/* the reading pane                                                    */
/* ------------------------------------------------------------------ */

const readers = (open, who = 'Players can see this', shut = 'Only you can see this') => el('span',
  { class: `book-readers${open ? ' is-seen' : ''}` }, open ? who : shut);

/**
 * One text of an entry. It saves when it is left. What could not be saved is
 * still here after another entry was read, and says that it waits. `save`
 * resolves what was stored, when that is not what was typed. `said` is who can
 * read it, in other words than the two.
 */
function textField({ key: first, rekey = null, label, value, open, said = [], mayRead = () => open, save, long = false, needed = false, placeholder = '', drawn = null }) {
  let saved = String(value ?? '');
  let key = first;
  let id = `f-${key}`;
  const input = el(long ? 'textarea' : 'input', { id, 'data-keep': key, placeholder,
    ...(long ? {} : { type: 'text', value: saved, maxlength: '200' }) }, ...(long ? [saved] : []));
  const waits = el('p', { class: 'book-waits', role: 'status', hidden: !drafts.get(key)?.failed },
    'Not saved yet. ', el('button', { type: 'button', class: 'act ghost small', onClick: () => sendTyped(input.closest('.book-field')) }, 'Save again'));

  whenTyped(input, async (text, was) => {
    if (needed && !text.trim()) {
      input.value = saved; input.defaultValue = saved;
      waits.hidden = true;
      toast('It needs a name', 'warn');
      return;
    }
    let kept = true;
    try {
      saved = await save(needed ? text.trim() : text, was) ?? text;
    } catch (err) {
      kept = false;
      giveBack(key, text, was);                         // leaving it again tries again
      toast(err.message || String(err), 'bad');
      if (err.gone || err.status === 404) { await lookAgain(); return; }
    }
    // The page may have been drawn again while this was on its way.
    const now = document.getElementById(id);
    if (!now) return;
    now.closest('.book-field').querySelector('.book-waits').hidden = kept;
    if (!kept) return;
    settle(key, text, saved);
    if (now.tagName === 'TEXTAREA') grow(now);
    if (!rekey) return;
    const old = drafts.get(key);
    drafts.delete(key);
    key = rekey(saved);
    if (old && !old.sending) drafts.set(key, old);
    id = `f-${key}`;
    now.id = id;
    now.dataset.keep = key;
    now.closest('.book-field').querySelector('label').htmlFor = id;
    if (now !== input) draw();
  });
  if (long) input.addEventListener('input', () => grow(input));
  // Every text but the fields of one line can hold links.
  const names = long ? linkable(input, { readers: mayRead, view: true, grow, drawn, self: key.split(':').slice(0, 2).join(':') }) : null;
  const box = el('div', { class: 'book-field' },
    el('div', { class: 'book-label' }, el('label', { for: id }, label), readers(open, ...said)), input, names, waits);
  box.savedText = () => saved;
  return box;
}

/** The world as Markdown notes, both ways: modes/dm/notes-io.js. */
function notesInOut() {
  const open = (act) => import('./notes-io.js').then((io) => act(io)).catch((err) => toast(err.message || String(err), 'bad'));
  return el('div', { class: 'btnrow book-notes-io' }, webButton('Who knows whom'),
    el('button', { class: 'act ghost small', 'data-keep': 'book:notes-in', onClick: () => open((io) => io.bringNotes({ after: async () => {
      if (container.dataset.rendered !== 'dm-book') return;
      sendTyped(container);
      await refresh();
      draw();
    } })) }, 'Bring in notes'),
    el('button', { class: 'act ghost small', 'data-keep': 'book:notes-out', onClick: () => open((io) => io.takeOut()) }, 'Take a copy out'));
}

/** The web of ties, with one of them in the middle: ui/web.js. */
function webButton(label, at = null) {
  return el('button', { class: 'act ghost small', 'data-keep': `book:web:${at || ''}`, onClick: () => import('../../ui/web.js').then((w) => w.openWeb({ at,
    after: async () => {
      if (container.dataset.rendered !== 'dm-book') return;
      await refresh();
      draw();
    } })).catch((err) => toast(err.message || String(err), 'bad')) }, label);
}

/**
 * Two buttons, one of them pressed: how it is now, and the other way. While a
 * save is on its way they still say how it was, and either is a real press.
 */
function shownSwitch({ open, yes, set }) {
  const one = (on, label) => el('button', { class: 'act ghost small', 'aria-pressed': String(open === on),
    'data-keep': `book:shown:${on}`, onClick: () => { if (open !== on || turn.waiting()) press(() => set(on)); } }, label);
  return el('div', { class: 'btnrow book-shown', role: 'group', 'aria-label': 'Who can see this' },
    one(false, 'Hidden from players'), one(true, yes));
}

/** `says(n)` puts the number in words beside it, where it has any. */
function standingField({ key, value, most, open, save, says = null }) {
  const input = el('input', { type: 'number', id: `f-${key}`, min: String(-most), max: String(most), step: '1',
    value: String(value), class: 'is-short', 'data-keep': key });
  const said = says && el('output', { for: input.id, class: 'book-step' }, says(value));
  whenTyped(input, async (typed, was) => {
    const n = Math.max(-most, Math.min(most, Math.round(Number(typed))));
    if (typed.trim() === '' || !Number.isFinite(n)) { input.value = input.defaultValue = String(value); return; }
    try {
      await save(n);
      const now = document.getElementById(input.id);
      if (now && (now !== input || now.value === typed)) now.value = now.defaultValue = String(n);
      const beside = says && now?.parentElement.querySelector('.book-step');
      if (beside) beside.textContent = says(n);
      if (view.open) sayAgain(view.open);
    } catch (err) {
      giveBack(key, typed, was);
      toast(err.message || String(err), 'bad');
      if (err.gone || err.status === 404) await lookAgain();
    }
  });
  return el('div', { class: 'book-field' },
    el('div', { class: 'book-label' }, el('label', { for: input.id }, `Standing, from ${-most} to ${most}`), readers(open)),
    said ? el('div', { class: 'book-stand' }, input, said) : input);
}

/* ---- removed on another screen, with words typed here ---- */

const split = (key) => [key.slice(0, key.indexOf(':')), key.slice(key.indexOf(':') + 1)];
const wordsOf = (entry) => [...drafts].filter(([k, d]) => k.startsWith(`${entry}:`) && d.text.trim());

/** Entries of this campaign that are gone while words typed here are not. */
const leftOver = () => [...seen].filter(([key, s]) => {
  const [kind, id] = split(key);
  return s.campaignId === campaign?.id && !book[kind]?.some((e) => e.id === id) && wordsOf(key).length;
}).map(([key]) => key);

const LABELS = { want: 'Wants', disposition: 'Standing', part: 'Text', step: 'Step' };

/** The server has no page any more to take the picture from. This screen may have seen it. */
async function withPicture(page) {
  if (!page.picture?.url) return page;
  const picture = await import('../../ui/handout.js').then((m) => m.pictureSeen(page)).catch(() => null);
  return { ...page, picture };
}

function gonePane() {
  const { kind, id } = view.open;
  const { name, rec } = seen.get(`${kind}:${id}`);
  const fields = wordsOf(`${kind}:${id}`).map(([key, d]) => {
    const [what, part] = key.slice(`${kind}:${id}:`.length).split(':');
    const label = LABELS[what] || what.replace('-', ' ').replace(/^./, (c) => c.toUpperCase());
    // The same key: whoever is typing goes on typing here.
    const area = el('textarea', { id: `f-${key}`, 'data-keep': key }, d.text);
    area.addEventListener('input', () => { grow(area); drafts.set(key, { ...d, sending: false, failed: true, text: area.value }); });
    return { what, part, was: d.was, area, box: el('div', { class: 'book-field' }, el('label', { for: area.id }, label), area) };
  });
  const letGo = () => { for (const [key] of wordsOf(`${kind}:${id}`)) drafts.delete(key); };
  const again = () => press(async () => {
    const back = structuredClone(rec);
    for (const { what, part, was, area } of fields) {
      const text = area.value;
      if (what === 'note' || what === 'new-note') {
        const at = what === 'note' ? (back.notes || []).indexOf(was) : -1;
        back.notes = at < 0 ? [...(back.notes || []), text] : back.notes.map((n, i) => (i === at ? text : n));
      } else if (what === 'part') {
        const at = partsOf(back).find((x) => x.id === part);
        if (at) at.text = text; else back.parts = [...partsOf(back), { id: part, text, who: 'dm' }];
      } else if (what === 'step') {
        const there = (back.steps || []).find((x) => x?.id === part);
        if (there) there.text = text; else back.steps = [...(back.steps || []), { id: part, text, done: false, shown: false }];
      } else if (what === 'disposition' || what === 'standing') back[what] = Math.max(-10, Math.min(10, Math.round(Number(text)) || 0));
      else back[what] = text;
    }
    if (kind === 'people') {
      const saved = await db.put('npcs', back);
      removed.delete(id);
      everybody = [...everybody.filter((p) => p.id !== id), saved];
    } else if (kind === 'pages') {
      const kept = await withPicture(back);
      pages.put(await db.put('pages', kept));
      if (back.picture && !kept.picture) toast('Its picture went with the page that was removed. Add the picture again.', 'warn');
    } else {
      const list = { places: 'regions', factions: 'factions' }[kind];
      await amend((c) => { c[list] = [...(c[list] || []).filter((x) => x?.id !== id), back]; });
    }
    letGo();
    toast(`${name} is back`, 'ok');
  });
  return el('div', { class: 'panel rivets book-pane' },
    el('button', { class: 'act ghost small book-back', onClick: closeEntry }, 'Back to the list'),
    el('h3', { tabindex: '-1' }, name),
    el('p', { role: 'alert' }, 'This was removed on another screen while you were writing. What you typed is still here.'),
    ...fields.map((f) => f.box),
    el('div', { class: 'btnrow book-end' }, el('button', { class: 'act small', onClick: again }, 'Add it again'),
      el('button', { class: 'act ghost small', onClick: () => {
        if (!window.confirm(`Throw away what you typed about ${name}?`)) return;
        letGo();
        closeEntry();
      } }, 'Throw it away')));
}

function pane() {
  const panel = el('div', { class: 'panel rivets book-pane' });
  if (!view.open) {
    panel.append(el('p', { class: 'empty' }, 'Pick an entry to read it here.'));
    return panel;
  }
  const { kind, id } = view.open;
  const rec = { people: everybody, places: campaign?.regions, factions: campaign?.factions, pages: pages.all() }[kind]
    .find((x) => x?.id === id);
  const { name } = book[kind].find((e) => e.id === id);
  seen.set(`${kind}:${id}`, { campaignId: campaign?.id, name, rec });
  const say = () => sayAgain({ kind, id });
  const text = (field, label, open, more = {}) => textField({ key: `${kind}:${id}:${field}`, label, value: rec[field], open,
    save: async (typed, was) => {
      let stored = typed;
      await SAVES[kind](id, (now) => {
        stored = bothWordings(now[field], was, typed, !more.long);
        return { [field]: stored };
      });
      say();
      return stored;
    }, ...more });

  panel.append(el('button', { class: 'act ghost small book-back', onClick: closeEntry }, 'Back to the list'),
    el('span', { class: 'lvl' }, (kind === 'pages' && PAGE[rec.kind]?.one) || KINDS[kind].one.replace(/^./, (c) => c.toUpperCase())),
    el('h3', { tabindex: '-1' }, name), ...PANES[kind](rec, text, say));
  if (kind === 'people' || kind === 'factions') panel.append(el('div', { class: 'btnrow' }, webButton('Who they know', `${kind}/${id}`)));
  panel.append(writtenPanel(kind, id), el('div', { class: 'btnrow book-end' }, el('button', { class: 'act ghost small',
    onClick: () => remove(kind, rec, book[kind].find(isOpen)?.name || name) }, `Remove this ${KINDS[kind].one}`)));
  return panel;
}

const PANES = {
  people(p, text, say) {
    const open = isShown(p);
    return [
      shownSwitch({ open, yes: 'Players can see this person',
        set: (on) => amendPerson(p.id, (now) => setShown(now, on)) }),
      face(p, open),
      text('name', 'Name', open, { needed: true }),
      text('where', 'Where', open, { placeholder: 'Where they can be found' }),
      text('want', 'Wants', open, { long: true, placeholder: 'What they want' }),
      standingField({ key: `people:${p.id}:disposition`, value: Number(p.disposition) || 0, most: 10, open,
        save: (n) => SAVES.people(p.id, { disposition: n }) }),
      personFields(p, async (fn) => { await amendPerson(p.id, (now) => changeRecord('npcs', now, fn)); return mustFind(everybody, p.id); }),
      notes(p, say),
    ];
  },
  places(r, text) {
    const here = campaign.currentRegionId === r.id;
    const pick = el('select', { id: `f-places:${r.id}:terrain` }, (terrains.includes(r.terrain) ? terrains : [r.terrain, ...terrains])
      .map((t) => el('option', { value: t, selected: t === r.terrain }, t)));
    pick.addEventListener('change', () => press(() => SAVES.places(r.id, { terrain: pick.value })));
    const open = here || r.shown !== false;
    return [
      here ? el('p', {}, el('span', { class: 'chip accent' }, 'The party is here')) : shownSwitch({ open, yes: 'Players can see this region', set: (on) => SAVES.places(r.id, { shown: on }) }),
      text('name', 'Name', open, { needed: true }),
      el('div', { class: 'book-field' }, el('div', { class: 'book-label' },
        el('label', { for: pick.id }, 'Terrain, which decides the weather'), readers(open)), pick),
      text('note', 'Note', false, { long: true, placeholder: 'What you know about it' }),
    ].filter(Boolean);
  },
  factions(f, text) {
    const open = Boolean(f.public);
    return [
      shownSwitch({ open, yes: 'Players can see this faction', set: (on) => SAVES.factions(f.id, { public: on }) }),
      text('name', 'Name', open, { needed: true }),
      standingField({ key: `factions:${f.id}:standing`, value: clampRepute(f.standing), most: 10, open, says: standingWords,
        save: (n) => setStanding(f.id, n) }),
      text('agenda', 'Agenda', false, { long: true, placeholder: 'What they are really doing' }),
    ];
  },
  pages: pagePane,
};

/* ---- a page and its parts ---- */

function pagePane(p, text, say) {
  if (p._error) return [el('p', {}, 'This page cannot be read: its file is damaged. A daily copy can be put back in Settings.')];
  const open = p.shown === true;
  const seen = [isShownPage(p), open ? undefined : `Only ${heroNames(shownTo(p))} can see this`];
  // A part removed elsewhere stays while there are words for it that nobody has.
  const start = `pages:${p.id}:part:`;
  const lost = [...drafts].filter(([k, d]) => k.startsWith(start) && d.text.trim()
    && !partsOf(p).some((x) => x.id === k.slice(start.length)))
    .map(([k, d]) => ({ id: k.slice(start.length), text: d.was ?? '', who: 'dm' }));
  const parts = [...partsOf(p), ...lost];
  const pick = (id, label, options, now, save, mine = seen[0], said = seen.slice(1)) => {
    const box = el('select', { id: `f-pages:${p.id}:${id}`, 'aria-label': label },
      options.map(([value, said]) => el('option', { value, selected: value === now }, said)));
    box.addEventListener('change', () => press(() => save(box.value)));
    return el('div', { class: 'book-field' }, el('div', { class: 'book-label' },
      el('label', { for: box.id }, label), readers(mine, ...said)), box);
  };
  const book_ = p.adventure ? pagesIn(pagesOf(pages.all(), campaign), p.within || p.id) : [];
  const host = { ...revealHost(), press, open: (id) => openEntry({ kind: 'pages', id }), pages: () => pagesOf(pages.all(), campaign), pane: () => container.querySelector('.book-pane'),
    put: (page) => { pages.put(page); tellLinks('pages'); }, drop: (id) => { pages.drop(id); tellLinks('pages'); }, again: async () => { view.open = null; await refresh(); draw(); step(); },
    // Names were put right in all of it: what is on the screen is read anew.
    fresh: async (c) => { keepCampaign(c); await refresh(); draw(); } };
  return [
    book_.length > 1 || p.adventure ? adventureTop(p, book_, host) : null,
    // For some heroes only: neither of the two is so, and both can be chosen.
    !open && isShownPage(p) ? el('p', { class: 'fine' }, `Only ${heroNames(shownTo(p))} can see that there is such a page.`) : null,
    shownSwitch({ open: isShownPage(p) ? open || null : false, yes: 'Players can see this page',
      // The same act as "Reveal": a line in their Story, and a word on their phones.
      set: (on) => (!on || sureToShow(p, campaign)) && amendPage(p.id, async (now) => (on ? (await tell(now, ['page'], 'party')).page : hideAgain(now, 'page'))) }),
    p.kind === 'quest' ? revealRow(p, pageItem(p), { ...revealHost(), label: p.name || 'this quest' }) : null,
    open && !parts.some((x) => x.who !== 'dm') && !(p.picture && p.pictureWho && p.pictureWho !== 'dm')
      ? el('p', { class: 'fine' }, p.kind === 'handout' ? 'Nothing in it is for the players yet, so they do not see it.'
        : 'Players see only the name. Choose below who can read the text.') : null,
    // An event is called by its line.
    p.kind === 'event' && !p.name ? null : text('name', 'Name', seen[0], { needed: p.kind !== 'event', said: seen.slice(1) }),
    ...(p.kind === 'event' ? eventFields({ page: p, campaign, save: (patch) => SAVES.pages(p.id, patch),
      field: (o) => textField({ ...o, save: async (...typed) => { const kept = await o.save(...typed); say(); return kept; } }) }) : []),
    pick('kind', 'Kind', PAGE_KINDS.map((k) => [k, PAGE[k].one]), p.kind, (kind) => SAVES.pages(p.id, (now) => asKind(now, kind))),
    ...(p.kind === 'handout' || p.picture ? handoutFields(p, { names: heroNames, readers, host: revealHost(),
      set: (patch) => press(() => SAVES.pages(p.id, patch)) }) : []),
    p.kind === 'place' ? pick('region', 'Region', [['', 'None'],
      ...(campaign?.regions || []).filter((r) => r?.id).map((r) => [r.id, r.name || 'No name'])],
    regionName(p) ? p.regionId : '', (id) => SAVES.pages(p.id, { regionId: id || null })) : null,
    ...(p.kind === 'quest' ? questFields({ page: p, campaign, people: castOf(everybody, campaign),
      places: pagesOf(pages.all(), campaign).filter((x) => x.kind === 'place'),
      tools: { text, field: (o) => textField({ ...o, save: async (...typed) => { const stored = await o.save(...typed); say(); return stored; } }), pick, press,
        save: (patch) => SAVES.pages(p.id, patch), change: (fn) => amendPage(p.id, fn) } }) : []),
    ...parts.map((part, i) => partField(p, part, parts.length > 1 ? `Part ${i + 1}` : 'Text', parts.length > 1, say, host)),
    p.adventure ? adventureEnd(p, book_, host) : null,
    el('div', { class: 'btnrow book-more' }, el('button', { class: 'act ghost small',
      onClick: () => press(() => amendPage(p.id, (now) => addPart(now)), 'part') }, 'Add a part')),
  ].filter(Boolean);
}

/** Who a part is for: whether players read it now, and the words for it. */
function partReaders(page, part) {
  const { who } = part;
  const now = openTo(page, part);
  const open = now.length > 0;
  if (open && now !== 'party' && now.length < (who === 'party' ? Infinity : who.length)) {
    return [true, `Only ${heroNames(now, part)} can see this so far`];
  }
  if (who === 'party') return [open, 'Players can see this', 'Players can see this once the page is shown'];
  if (!Array.isArray(who) || !who.length) return [false];
  return [open, `Only ${heroNames(who, part)} can see this`, `Only ${heroNames(who, part)} can see this, once the page is shown`];
}

const heroNames = (ids, part = null) => inWords(ids.map((id) => heroName(id, part, campaign)));

function partField(page, part, label, more, say, host_) {
  const [open, ...said] = partReaders(page, part);
  const key = `pages:${page.id}:part:${part.id}`;
  const box = textField({ key, label: part.as === 'read' ? 'Read aloud' : part.as === 'side' ? 'Aside' : label, value: part.text, open, said, long: true, drawn: page.adventure ? partsDrawn(page, host_) : null, mayRead: () => part.who === 'party' || (Array.isArray(part.who) && part.who.length > 0),
    placeholder: 'What is true, and what is only said',
    save: async (typed, was) => {
      let stored = typed;
      await amendPage(page.id, (p) => changePage(p, (now) => {
        const there = partsOf(now).find((x) => x.id === part.id);
        stored = there ? bothWordings(there.text, was, typed) : typed;
        const next = { id: part.id, who: 'dm', ...there, text: stored };
        return { ...now, parts: there ? now.parts.map((x) => (x?.id === part.id ? next : x)) : [...partsOf(now), next] };
      }));
      say();
      return stored;
    } });
  if (part.as) box.classList.add('adv-box', `is-${part.as}`);
  // The checks its saved words ask for, to put into the Stage's fold.
  const calls = callButtons(part.text);
  if (calls) box.append(calls);
  // To be shown by itself, without the name of the page it stands on.
  if (part.as === 'read' && page.adventure && part.who === 'dm') { box.append(boxField(page, part, box, more, host_)); return box; }
  const some = Array.isArray(part.who) && part.who.length;
  const now = some ? 'some' : part.who === 'party' ? 'party' : 'dm';
  const who = el('select', { 'aria-label': `Who can read: ${label}` },
    [['dm', 'Only you'], ['party', 'The whole party'], ...(some ? [['some', `Only ${heroNames(part.who, part)}`]] : [])]
      .map(([value, words_]) => el('option', { value, selected: value === now }, words_)));
  // On a page players see, choosing is telling them: the same save, line and undo.
  const host = revealHost();
  who.addEventListener('change', async () => {
    const live_ = mustFind(pages.all(), page.id);
    if (who.value === 'dm' && openTo(live_, part).length) {
      if (!await askToHide(live_, part, host)) who.value = now;
    } else if (who.value === 'party' && live_.shown === true && box.savedText().trim()) await tellNow(live_, part, 'party', host);
    else if (who.value === 'party' && shownTo(live_).length && !sureToShow(live_, campaign)) who.value = now;      // some heroes have the page: they would read it now
    else await press(() => amendPage(page.id, (p) => changePart(p, part.id, { who: who.value === 'some' ? part.who : who.value })));
  });
  box.append(el('div', { class: 'btnrow book-part' }, who, more ? el('button', { class: 'act ghost small',
    'aria-label': `Remove ${label}`, onClick: () => {
      if (box.savedText().trim() && !window.confirm(`Remove ${label.toLowerCase()} and its text?`)) return;
      drafts.delete(key);
      press(() => amendPage(page.id, (p) => removePart(p, part.id)));
    } }, 'Remove part') : null));
  if (partsOf(page).some((x) => x.id === part.id)) {
    box.append(revealRow(page, part, { ...host, label: label.toLowerCase(), text: box.savedText,
      ready: () => (drafts.get(key)?.failed ? 'What you typed here is not saved yet.' : null) }));
  }
  return box;
}

/* ---- a person's picture ---- */

let drawing = null;

function face(p, open) {
  const has = /^data:image\//.test(p.portrait || '');
  return el('div', { class: 'book-face' },
    has ? el('img', { src: p.portrait, alt: `Portrait of ${p.name}`, width: '128', height: '128' }) : null,
    el('div', {}, has ? readers(open, 'Players can see this picture') : null,
      el('div', { class: 'btnrow' },
        el('button', { class: 'act ghost small', disabled: drawing === p.id, onClick: () => portray(p) },
          drawing === p.id ? 'Drawing...' : has ? 'Draw again' : 'Draw a portrait'),
        has ? el('button', { class: 'act ghost small', onClick: () => {
          if (window.confirm(`Remove the picture of ${p.name}?`)) press(() => SAVES.people(p.id, { portrait: null }));
        } }, 'Remove the picture') : null), lookLine(campaign, 'npc_portrait')));
}

async function portray(p) {
  if (drawing) return;
  drawing = p.id;
  draw();
  const r = await drawPortrait(p.name, [p.where && `Seen at ${p.where}`], { look: lookWords(campaign?.voice, 'npc_portrait') });
  try {
    if (!r.ok) throw new Error(r.reason || 'No picture came back');
    await SAVES.people(p.id, { portrait: r.portrait });
  } catch (err) { toast(err.message || String(err), 'bad'); }
  drawing = null;
  if (container.dataset.rendered === 'dm-book') draw();
}

/* ---- a person's notes ---- */

function notes(p, say) {
  const box = el('div', { class: 'book-notes' });
  const taken = new Map();
  const note = (text, i) => {
    // By its words, not its place, so that a note removed elsewhere does not
    // move what is being typed into its neighbour.
    const n = (taken.get(text) || 0) + 1;
    taken.set(text, n);
    const keyOf = (t) => `people:${p.id}:note:${t.length}-${t.slice(0, 40)}-${n}`;
    const made = textField({ key: keyOf(text), rekey: keyOf, label: 'Note', value: text, open: false, long: true,
      save: async (now, was) => { await amendPerson(p.id, (x) => changeNote(x, i, was, now)); say(); } });
    made.append(el('button', { class: 'act ghost small', 'aria-label': `Remove the note ${text.slice(0, 40)}`,
      onClick: () => {
        if (!window.confirm('Remove this note?')) return;
        // A change still on its way is saved first, so the note says that by then.
        const old = made.savedText();
        const going = drafts.get(keyOf(old));
        const was = going?.sending ? going.text : old;
        drafts.delete(keyOf(old));
        press(() => amendPerson(p.id, (x) => changeNote(x, i, was, '')));
      } }, 'Remove note'));
    return made;
  };
  const written = (p.notes || []).filter((t) => typeof t === 'string' && t);
  written.forEach((t) => box.append(note(t, p.notes.indexOf(t))));

  const key = `people:${p.id}:new-note`;
  const fresh = el('textarea', { id: `f-${key}`, 'data-keep': key, placeholder: 'What happened, or what you must not forget' });
  whenTyped(fresh, async (typed) => {
    const text = typed.trim();
    // Emptied at once: leaving the field and pressing the button is one note.
    fresh.value = ''; fresh.defaultValue = '';
    if (!text) return;
    const field = () => document.getElementById(`f-${key}`);
    const more = () => (field() && field().value !== typed ? field().value : '');
    try {
      await amendPerson(p.id, (x) => addNote(x, text));
      const at = field();
      if (at) {
        at.value = more();
        const next = note(text, (everybody.find((x) => x.id === p.id)?.notes || []).lastIndexOf(text));
        at.closest('.book-field').before(next);
        grow(next.querySelector('textarea'));
      }
      say();
    } catch (err) {
      const all = [text, more()].filter(Boolean).join('\n\n');
      drafts.delete(key);
      giveBack(key, all, '');
      toast(err.message || String(err), 'bad');
      if (err.gone || err.status === 404) await lookAgain();
    }
  });
  fresh.addEventListener('input', () => grow(fresh));
  box.append(el('div', { class: 'book-field' }, el('div', { class: 'book-label' },
    el('label', { for: `f-${key}` }, 'New note'), readers(false)), fresh, linkable(fresh, { offer: false }),
  el('button', { class: 'act ghost small', onClick: () => sendTyped(box) }, 'Add note')));
  return box;
}
