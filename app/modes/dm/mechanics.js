/**
 * MECHANICS - the rules this table plays by, on the DM's desk. The plan and its
 * exact words are docs/ACTION-PLAN-MECHANICS.md, section 3.
 *
 * On the left every rule under its family, on the right the one that is open.
 * A phone has room for one of the two, so there an open rule takes the screen
 * and Back goes to where the list was left.
 *
 * NO SWITCH ON A CLOSED ROW. A thumb that scrolls must not change how a table
 * rests, so the press stands at the foot of an opened rule, under what it would
 * change. That is worked out before the press and again with each setting that
 * is touched: core/ruledesk.js derives every hero twice and compares.
 *
 * What is chosen and not pressed yet is a draft here and nowhere else. The
 * search box is never rebuilt, only the list under it, or a phone's keyboard
 * would close on each letter.
 */

import { cap, el, getState, inWords, keeping, saveJson, sources, toast, watch } from '../../core/store.js';
import { db } from '../../core/db.js';
import * as live from '../../core/live.js';
import * as session from '../../core/session.js';
import { query, RULE_STAMPED } from '../../core/events.js';
import {
  bounded, byFamily, CARRIED, inUse, mayBeSecret, reaches, searchRules, stateSays, valueSays,
} from '../../core/tablerules.js';
import {
  applyWaiting, changeRule, countsAt, dropSet, dropWaiting, filePlan, heroesHere, hideRule, history, isCounted, lastChange, mayWait, moveLine, moveSays, newOwnId, nextHeight,
  noticeOutside, overAttuned, overTop, raiseThing, readDesk, recordOf, removeOwn, rulesFile, saveOwn, saveSet, setPlan, setsOf, showRule, standsInTheWay,
  sayOfBook, stateAfter, takePlan, thingsOf, toBook, trial, trialOwn, undo, whatMoves, whoItIsAbout, whoseIsBehind,
} from '../../core/ruledesk.js';
import { calledAt, countsHere, doesAt, fallsSays, heightAt, heights, isCount, isGrowth, isPool, topOf } from '../../core/trackers.js';
import { loadSheet, tabs } from '../../ui/kit.js';
import { secondTap } from '../../ui/taps.js';
import { go } from '../../app.js';
import { countRows, press as pressCount } from './counting.js';
import { draftOf as formOf, formPart, hasThing, recordFrom, wrongWith } from './rule-form.js';
import { tablesPart } from './ruletables.js';
import { clingPart } from './afflictions.js';
import { dangerPart } from './dangers.js';
import { alsoIn, anyBooks, booksPart, foundAt, foundPart, readBooks } from './rules-found.js';
import { openAt, takeWanted } from './shared.js';

export const title = 'Mechanics';

const HERE = 'dm-mechanics';
const SHOW = { all: 'All of them', on: 'On', off: 'Off', changed: 'Changed', moves: 'Moves a number now', secret: 'Secret' };
const NOT_COUNTED = 'Not counted here: foes, and what happens to a roll. A roll shows it on its own card.';
const HISTORY_PAGE = 20;
const MOVES_SHOWN = 6;

/** Where the DM is on this page. It outlives a visit to another screen. */
const view = { tab: null, text: '', show: 'all', far: '', at: null, listAt: 0, lines: HISTORY_PAGE };
const folds = new Map();          // what somebody opened or shut: '<tab>:<family>' -> open
const drafts = new Map();         // rule -> { settings, not }, chosen and not pressed
let form = null;                  // a count of the DM's own that is being made or changed: rule-form.js
const halfDone = new Map();       // what it was begun from -> { form, fresh }: a form that was left stays as it was typed
let removing = null;              // the id of a rule that is asked about before it goes, or 'undo'
let plan = null;                  // a set or a file that is being looked at
let setName = '';
let withSecret = false;

let root = null;
let desk = null;
let fight = null;                 // { started, fightId, round, who } or null
let behind = [];                  // names of heroes whose phone plays the older rules
let busy = false;
let unsubscribe = null;
let paintList = () => {};
let paintDry = () => {};

const onScreen = () => root?.isConnected && root.dataset.rendered === HERE;
/** Open the page at one rule, from another screen. */
export const openRule = (id) => openAt(HERE, id);

/* ------------------------------------------------------------------ */
/* reading                                                             */
/* ------------------------------------------------------------------ */

/** The fight as this browser has it, or as the table does. Throws what cannot be read. */
async function readFight() {
  const { state } = await import('./runner.js');
  const f = state.started ? state : await session.sharedFight();
  return f?.started ? { started: true, fightId: f.fightId, round: f.round, who: f.combatants?.[f.turn]?.name || '',
    heroes: (f.combatants || []).map((c) => c.characterId).filter(Boolean) } : null;
}

async function readBehind() {
  const since = desk && history(desk).find((e) => (e.own ? !e.own.secret : e.moves.some((m) => !m.secret)))?.at;
  if (!since || !session.isOpen()) { behind = []; return; }
  const lines = await query({ type: RULE_STAMPED, since }).catch(() => []);
  const names = new Map((getState().characters || []).map((c) => [c.id, c.name]));
  behind = whoseIsBehind(lines, session.current()?.rules, since).map((id) => names.get(id)).filter(Boolean);
}

async function read() {
  let sure = true;
  fight = await readFight().catch(() => { sure = false; return null; });
  let now = await readDesk();
  // A fight that cannot be read may be running still: what waits for its end goes on waiting.
  if (now && sure) now = await noticeOutside(await applyWaiting(now, fight));
  desk = now;
  await readBehind();
}

export async function render(container) {
  root = container;
  const feed = live.fromHere();
  const wanted = takeWanted(HERE);
  if (wanted && !/^(make|change)\b/.test(wanted)) view.at = wanted;
  await Promise.all([loadSheet('./modes/dm/mechanics.css'), read(), readBooks()]);
  if (container !== root) return;
  if (desk && /^(make|change)\b/.test(wanted || '')) startForm(wanted.split(':')[1] || null, wanted.startsWith('change'));
  draw();

  if (unsubscribe) unsubscribe();
  unsubscribe = feed.subscribe(['campaigns', 'rules-dm', 'rule-counts', 'encounters', 'characters', 'table', 'shops', 'homebrew', 'events'], async (news) => {
    if (!onScreen()) { unsubscribe?.(); unsubscribe = null; return; }
    try {
      if (live.onlyEvents(news)) {
        const was = behind.join();
        await readBehind();
        if (was === behind.join()) return;
      } else {
        await session.refresh().catch(() => {});
        await read();
      }
    } catch { return; }         // the shell says that the server is away
    if (onScreen()) draw();
  });
}

/* ------------------------------------------------------------------ */
/* doing                                                               */
/* ------------------------------------------------------------------ */

/** While a change is being saved no other is taken: a button drawn meanwhile says so, and act() draws it anew. */
function waitsNow(where) {
  if (busy) for (const b of where.querySelectorAll('.mech-foot button')) b.disabled = true;
}

/** One press, one change. The button that comes into its place is not pressed by the same thumb. */
async function act(work, said) {
  if (busy || secondTap(HERE)) return;
  busy = true;
  const back = place();
  waitsNow(root);
  try {
    desk = await work(desk);
    if (session.isOpen()) await session.refresh().catch(() => {});
    await readBehind();
    const words = typeof said === 'function' ? said() : said;
    if (words) toast(words, 'ok');
  } catch (err) {
    toast(err.message || String(err), 'bad');
    await read().catch(() => {});
  } finally { busy = false; }
  if (onScreen()) { draw(); back(); }
}

/**
 * Where the keyboard is in the open rule. The press takes its own button away:
 * what this gives puts the focus on the one that came for it, or on the
 * heading, so that Tab goes on from there and Escape still shuts the rule.
 */
function place() {
  const at = document.activeElement;
  const [inside, foot] = [at?.closest?.('.mech-side'), at?.closest?.('.mech-foot')];
  return () => {
    const side = root.querySelector('.mech-side');
    if (!inside || !side || side.contains(document.activeElement)) return;
    ((foot && side.querySelector('.mech-foot button:enabled')) || side.querySelector('h3'))?.focus({ preventScroll: true });
  };
}

/* ---------- a count of one's own ---------- */

/** Open the form: at a rule of one's own that is changed, at one that another is made like, or with a name and nothing else. */
function startForm(id = null, change = false, name = '', words = false, found = null) {
  const from = JSON.stringify([desk.campaign.id, id, change, name, words, found && [found.at.key, found.record.kind]]);
  const rule = id && desk.rules.get(id);
  const record = rule?.makes ? { ...rule.makes, like: rule.id } : (rule?.own && structuredClone(recordOf(desk, id))) || found?.record || { name, ...(words ? { kind: 'words' } : {}) };
  if (rule?.own && !change) { delete record.id; record.name = ''; }
  const fresh = formOf(record, { id: change ? id : null });
  if (found) fresh.found = found.at;
  const left = halfDone.get(from);
  // One that nobody has typed in is made anew: the rule it was made from may be another by now.
  form = left && JSON.stringify(left.form) !== left.fresh ? left.form : fresh;
  if (form === fresh) halfDone.set(from, { form, fresh: JSON.stringify(fresh) });
  view.at = 'form';
}
/** It is saved, or the DM does not want it. */
function dropForm(d = form) {
  for (const [from, x] of halfDone) if (x.form === d) halfDone.delete(from);
  if (form === d) form = null;
}
/** Is the rule that this form changes another by now, on some other screen of the DM's? */
const changedSince = (d) => Boolean(d.id) && JSON.stringify(d.record) !== JSON.stringify(recordOf(desk, d.id));
/** The form beside what is there now: a rule or a thing that is gone goes from it, and one nobody typed in is made anew. */
function formInLine() {
  if (form.thing && !hasThing(heroes().heroes, form.thing)) form.thing = null;
  if (!form.id) return;
  if (!desk.rules.get(form.id)) {
    dropForm();
    toast('This rule was removed on another screen.', 'warn');
  } else if (changedSince(form) && [...halfDone.values()].some((x) => x.form === form && x.fresh === JSON.stringify(form))) {
    startForm(form.id, true);
  }
}
const make = (...how) => { if (view.at === null) view.listAt = window.scrollY; startForm(...how); open('form'); };

const draftOf = (id) => drafts.get(id) || {};
function choose(id, change) {
  const d = structuredClone(draftOf(id));
  change(d);
  drafts.set(id, d);
}

/** Is what is chosen different from what is? */
function differs(rule) {
  const [now, then] = [stateAfter(rule), stateAfter(rule, draftOf(rule.id))];
  return moveSays(rule, { from: now, to: then }).length > 0;
}

/** Open a rule, or 'sets' or 'history'. Null goes back to the list. */
function open(at) {
  if (view.at === null) view.listAt = window.scrollY;
  const from = view.at;
  view.at = at;
  if (at !== 'sets') plan = null;
  if (at !== 'form') form = null;
  removing = null;
  draw();
  const alone = window.matchMedia('(max-width: 900px)').matches;
  if (at === null) {
    if (alone) window.scrollTo(0, view.listAt);
    root.querySelector(`.mech-list [data-rule="${CSS.escape(from || '')}"]`)?.focus({ preventScroll: true });
    return;
  }
  if (alone) window.scrollTo(0, 0);
  root.querySelector('.mech-side h3')?.focus({ preventScroll: true });
}

const button = (words, onClick, look = 'ghost', more = {}) => el('button', { type: 'button', class: `act ${look}`, onClick, ...more }, words);
const small = (words, onClick, more = {}) => button(words, onClick, 'ghost small', more);
const chip = (words, look = '') => el('span', { class: `chip ${look}` }, words);
const says = (words, look = '') => (words ? el('p', { class: look || null }, words) : null);
const part = (name, ...inside) => el('section', { class: 'mech-part' }, el('h4', {}, name), ...inside);
const many = (n, one, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;

/** What the part "From your books" is lent of this page. */
const page = { desk: () => desk, at: () => view.at, open: (at) => open(at), act: (...how) => act(...how), redraw: () => draw(), toast, button, small, chip, part, many,
  head: (name) => headPart(name), fold: (...how) => fold(...how), again: () => readDesk(), write: (record, at) => make(null, false, '', false, { record, at }) };

/* ------------------------------------------------------------------ */
/* the page                                                            */
/* ------------------------------------------------------------------ */

function draw() {
  root.style.setProperty('--bars', `${document.querySelector('.chrome')?.offsetHeight || 60}px`);
  // The open rule scrolls by itself on a wide screen, and a redraw is no reason to lose the place.
  const side = root.querySelector('.mech-side');
  const [was, top] = [side?.dataset.at, side?.scrollTop];
  keeping(root, () => root.replaceChildren(...paint()));
  const now = root.querySelector('.mech-side');
  fit();
  if (top && now?.dataset.at === was) now.scrollTop = top;
}

/** The open rule ends above the lower edge of the window, wherever the page is scrolled to: its button stands there. */
function fit() {
  const side = onScreen() && root.querySelector('.mech-side');
  if (side) side.style.setProperty('--top', `${Math.max(0, Math.round(side.getBoundingClientRect().top))}px`);
}
for (const what of ['scroll', 'resize']) window.addEventListener(what, fit, { passive: true });

function paint() {
  if (!desk) {
    return [el('div', { class: 'panel' }, el('h3', {}, 'Rules belong to a campaign'),
      says('There is no campaign yet. Start one on the Deck, and its rules stand here.'),
      button('Open the Deck', () => go('dm-deck'), ''))];
  }
  const { rules } = desk;
  if (view.at === 'form' && form) formInLine();
  if (view.at === 'form' && !form) view.at = null;
  if (!['sets', 'history', 'form', null].includes(view.at) && !rules.get(view.at) && !foundAt(view.at)) view.at = null;
  view.tab ||= inUse(rules).length ? 'use' : 'all';
  const side = el('div', { class: 'mech-side panel', 'data-at': view.at || '' }, ...sidePart());
  side.addEventListener('keydown', (e) => { if (e.key === 'Escape' && view.at) { e.preventDefault(); open(null); } });
  return [el('div', { class: `mech${view.at ? ' is-open' : ''}` },
    topPart(rules),
    el('div', { class: 'mech-cols' }, listPart(rules), side))];
}

function topPart(rules) {
  const n = rules.list.filter((r) => r.differs).length;
  const secret = rules.list.filter((r) => r.secret).length;
  return el('header', { class: 'mech-top' },
    el('div', { class: 'mech-line' },
      el('p', { class: 'mech-sum' }, el('strong', {}, n ? `As the 2024 rules, with ${many(n, 'change')}` : 'As the 2024 rules'),
        secret ? `, ${secret} secret` : ''),
      small('Make a count', () => make(), { 'aria-pressed': String(view.at === 'form' && !form?.words) }),
      small('Write a rule', () => make(null, false, '', true), { 'aria-pressed': String(view.at === 'form' && Boolean(form?.words)) }),
      small('Sets', () => open('sets'), { 'aria-pressed': String(view.at === 'sets') }),
      small('What changed', () => open('history'), { 'aria-pressed': String(view.at === 'history') })),
    fight ? el('div', { class: 'strip mech-fight' },
      el('span', { class: 'grow' }, `A fight is on: round ${fight.round}${fight.who ? `, ${fight.who}'s turn` : ''}.`),
      small('Back to the fight', () => go('dm-screen/combat'))) : null,
    behind.length ? el('div', { class: 'strip mech-behind' }, el('span', { class: 'grow' }, behindSays())) : null);
}

const behindSays = () => (behind.length === 1
  ? `${behind[0]}'s phone has not got the last change yet. It plays the old way. Ask them to load the app again.`
  : `The phones of ${inWords(behind)} have not got the last change yet. They play the old way. Ask them to load the app again.`);

/* ------------------------------------------------------------------ */
/* the list                                                            */
/* ------------------------------------------------------------------ */

const fromBooks = (rules) => rules.list.filter((r) => r.own && r.source?.from === 'book');

function filtered(list) {
  const is = { all: () => true, on: (r) => r.state.on, off: (r) => !r.state.on && !r.waits && !r.makes, changed: (r) => r.differs,
    moves: (r) => r.differs && touches(r).length > 0, secret: (r) => r.secret }[view.show];
  return list.filter((r) => is(r) && (!view.far || r.goes === view.far));
}

function listPart(rules) {
  const search = el('input', { type: 'search', value: view.text, placeholder: 'Search every rule', 'aria-label': 'Search every rule',
    'data-keep': 'mech:search', onInput: () => { if (view.text !== search.value) { view.text = search.value; paintList(); } } });
  const pick = (key, name, options) => {
    const box = el('select', { 'aria-label': name, onChange: () => { view[key] = box.value; paintList(); } },
      Object.entries(options).map(([v, words]) => el('option', { value: v, selected: view[key] === v }, words)));
    return el('label', { class: 'mech-pick' }, el('span', {}, name), box);
  };
  const bar = el('div', { class: 'mech-tabs' });
  const filters = el('div', { class: 'mech-filters' }, pick('show', 'Show', SHOW), pick('far', 'How far the app goes', { '': 'Any', ...CARRIED }));
  const host = el('div', { class: 'mech-families' });
  paintList = () => {
    const looking = Boolean(view.text.trim());
    const [use, books] = [inUse(rules), fromBooks(rules)];
    const shelf = anyBooks();
    if (view.tab === 'books' && !books.length && !shelf) view.tab = 'all';
    bar.replaceChildren(tabs({ active: looking ? 'all' : view.tab,
      items: [{ id: 'use', label: `In use at this table (${use.length})` }, { id: 'all', label: 'All rules' },
        ...(books.length || shelf ? [{ id: 'books', label: 'From your books' }] : [])],
      onSelect: (id) => { view.tab = id; view.text = ''; search.value = ''; paintList(); } }));
    const all = looking || view.tab === 'all';
    filters.hidden = !all;
    const list = all ? filtered(searchRules(rules, view.text)) : view.tab === 'use' ? use : books;
    const narrow = looking || (all && (view.show !== 'all' || Boolean(view.far)));
    const groups = byFamily(rules, list);
    host.replaceChildren(...[
      narrow ? el('p', { class: 'mech-found', role: 'status' }, list.length
        ? `${many(list.length, 'rule')} in ${many(groups.length, 'family', 'families')}.` : nothingFound()) : null,
      !narrow && !list.length && view.tab !== 'books' ? nothingInUse() : null,
      ...(!all && view.tab === 'books' ? [...booksPart(page), books.length && shelf ? el('h4', { class: 'mech-made' }, 'What you made of them') : null] : []),
      ...groups.map((g) => familyPart(g, { narrow, all })),
    ].filter(Boolean));
  };
  paintList();
  return el('div', { class: 'mech-list' }, search, bar, filters, host);
}

const nothingFound = () => (view.text.trim() ? `No rule has "${view.text.trim()}" in it${view.show !== 'all' || view.far ? ', among those you chose to show' : ''}.`
  : 'No rule is like that.');
const nothingInUse = () => el('div', { class: 'empty' }, el('p', {}, 'Nothing is changed. Your table plays the 2024 rules as the app has them.'),
  small('Look at all rules', () => { view.tab = 'all'; paintList(); }));

/** "4 on, 1 changed". What is not built yet has its own fold and its own count. */
function counts(g) {
  if (g.later === g.rules.length) return 'Nothing built yet';
  return [`${g.on} on`, g.changed ? `${g.changed} changed` : null, g.secret ? `${g.secret} secret` : null].filter(Boolean).join(', ');
}

/** A fold that draws its rows only when it is open, and remembers how it was left. */
function fold(key, isOpen, attrs, head, rows) {
  const body = el('div', { class: 'mech-rows' });
  const fill = () => { if (!body.childElementCount) body.append(...rows()); };
  // Filled by the press itself: 'toggle' comes a moment after the fold stands open.
  const box = el('details', { ...attrs, open: folds.get(key) ?? isOpen, onToggle: () => { folds.set(key, box.open); if (box.open) fill(); } },
    el('summary', { onClick: fill }, ...head), body);
  if (box.open) fill();
  return box;
}

function familyPart(g, { narrow, all }) {
  const [ready, later] = [g.rules.filter((r) => !r.waits), g.rules.filter((r) => r.waits)];
  const where = narrow ? `found:${view.text}:${view.show}:${view.far}` : view.tab;
  return fold(`${where}:${g.id}`, narrow || !all, { class: 'mech-family' }, [
    el('span', { class: 'mech-name' }, g.name),
    el('span', { class: 'mech-count' }, narrow ? many(g.rules.length, 'rule') : counts(g)),
    all && !narrow ? el('span', { class: 'mech-about' }, g.says) : null,
  ].filter(Boolean), () => [
    ...ready.map(rowPart),
    ...(later.length ? [fold(`${where}:${g.id}:later`, narrow, { class: 'mech-later' },
      [`Not built yet (${later.length})`], () => later.map(rowPart))] : []),
  ]);
}

/** A closed row: a name, how it stands, how far the app goes. */
function rowPart(r) {
  return el('button', { type: 'button', class: 'mech-row', 'data-rule': r.id, 'aria-current': view.at === r.id ? 'true' : null, onClick: () => open(r.id) },
    el('span', { class: 'mech-title' }, r.name),
    el('span', { class: 'mech-chips' }, ...stateChips(r), r.waits ? null : el('span', { class: 'mech-far' }, farSays(r))),
    el('span', { class: 'mech-about' }, r.says));
}

/** How far the app goes. The lowest of its parts, unless the rule itself goes further than some setting of it. */
function farSays(r) {
  if (r.waits) return CARRIED.later;
  return r.goes !== r.carried && ['self', 'press'].includes(r.carried) && ['table', 'words'].includes(r.goes)
    ? `${CARRIED[r.carried]}, in part` : CARRIED[r.goes];
}

function stateChips(r) {
  if (r.waits) return [];
  return [chip(stateSays(r), r.waiting ? 'warn' : r.lock === 'always' ? 'is-plain' : r.state.on ? 'prof' : ''),
    r.differs && stateSays(r) !== 'Changed' ? chip('Changed') : null,
    r.secret ? chip('Secret', 'warn') : null, r.offer ? chip('New to your table') : null].filter(Boolean);
}

/* ------------------------------------------------------------------ */
/* the open rule                                                       */
/* ------------------------------------------------------------------ */

const headPart = (name) => [
  el('div', { class: 'mech-back' }, small('Back', () => open(null))),
  el('h3', { tabindex: '-1' }, name)];

function sidePart() {
  if (view.at === 'sets') return setsPart();
  if (view.at === null) return restPart();
  if (view.at === 'form') return formSide();
  if (view.at === 'history') return [...headPart('What changed'), ...historyPart()];
  const found = foundAt(view.at);
  if (found) return foundPart(page, found).filter(Boolean);
  return rulePart(desk.rules.get(view.at));
}

/** Nothing is open: what there is to know before one is. Only a wide screen shows it. */
function restPart() {
  return [el('h3', {}, 'What changed'), ...historyPart(),
    part('A count of your own', says('Stress, a standing, a doom that comes nearer: say what it is called, how far it goes, and what happens on the way.'),
      small('Make a count of your own', () => make())),
    part('A rule of your own, in words', says('What your table does and no book says. It stands on the players\' page, or only here.'),
      small('Write a rule of your own', () => make(null, false, '', true))),
    part('How this page works',
      says('Open a rule to read it. What it would change is worked out before you press anything.'),
      el('dl', { class: 'mech-words' }, ...[
        ['self', 'the sheets and the dice do it.'], ['press', 'the app offers it, and somebody presses.'],
        ['table', 'the app says it and the table plays it.'], ['words', 'words only.'], ['later', 'here so that you can find it. There is nothing to press.'],
      ].flatMap(([k, what]) => [el('dt', {}, CARRIED[k]), el('dd', {}, what)])))];
}

function sourceSays(r) {
  const at = r.source?.at ? `, ${r.source.at}` : '';
  switch (r.source?.from) {
    case 'srd': return `The 2024 rules${at}.`;
    case 'house': return 'A common table rule. It is not in the 2024 rules.';
    case 'book': return `From ${r.source.file ? `"${r.source.file}"` : 'one of your books'}${r.source.page ? `, page ${r.source.page}` : ''}. Players are not sent its name or page.`;
    default: return 'Your own rule.';
  }
}

const heroes = () => heroesHere(getState().characters || [], fight?.heroes);
/** Who is counted, and who is not. */
function countedSays({ heroes: all, table, left }) {
  const names = left.slice(0, 6).map((h) => h.name || 'Unnamed');
  if (left.length > names.length) names.push(`${left.length - names.length} more`);
  return [NOT_COUNTED, table || !all.length ? '' : 'No table is open. These are all the heroes on this computer.',
    left.length ? `Counted: heroes with a seat or in the fight. Not counted, and the rule is for them too: ${inWords(names)}.` : ''].filter(Boolean).join(' ');
}
const withRules = (rules) => ({ ...sources(), tableRules: rules, ruleCounts: countsAt(desk) });
/** What this rule moves on the sheets as it stands now, against how it would be without it. */
function touches(r) {
  if (!canPress(r)) return [];
  return whatMoves(heroes().heroes, withRules(trial(desk, [{ id: r.id, to: r.mayTurn ? { on: false } : toBook(r).to }])), withRules(desk.rules));
}

function rulePart(r) {
  const dry = el('div', { class: 'mech-dry', 'aria-live': 'polite' });
  const foot = el('div', { class: 'mech-foot' });
  const backs = [];             // each setting says for itself whether it is as the book has it
  paintDry = () => {
    dry.replaceChildren(...dryPart(r).filter(Boolean));
    foot.replaceChildren(...footPart(r).filter(Boolean));
    waitsNow(foot);
    for (const b of backs) b();
  };
  const settings = canPress(r) ? r.settings.filter((s) => s.press) : [];
  const still = r.kept || r.waits ? [] : r.settings.filter((s) => !s.press);
  const out = [...headPart(r.name),
    el('p', { class: 'mech-chips' }, ...stateChips(r), el('span', { class: 'mech-far' }, farSays(r))),
    says(r.says, 'mech-lead'), says(sourceSays(r), 'fine muted'), says(r.note), says(r.today && (r.waits ? `For now: ${r.today}` : r.today)),
    r.replaces?.length ? says(`It takes the place of ${inWords(r.replaces.map(nameOf))}.`) : null,
    r.lock === 'always' ? says('This cannot be switched off: the app would stop making sense. Every sheet and every fight is built on it.') : null,
    r.waits ? laterPart(r) : null,
    r.makes ? makesPart(r) : null,
    r.kept ? keptPart(r) : null,
    r.waiting ? waitingPart(r) : null,
    settings.length ? part('Settings', ...settings.map((s) => settingPart(r, s, backs))) : null,
    still.length ? part('How the app does it', el('dl', { class: 'mech-still' }, ...still.flatMap((s) => [el('dt', {}, s.says), el('dd', {}, cap(valueSays(s, s.now)))])),
      says('Changing this is not built yet.', 'fine muted')) : null,
    !r.waits && r.switchWaits ? says('A switch for this is not built yet.', 'fine muted') : null,
    canPress(r) ? tablesPart(page, r) || clingPart(page, r) || dangerPart(page, r) : null,
    // What the DM comes back for stands first: the counts and their buttons.
    canPress(r) && r.state.on && (isCount(r) || isGrowth(r)) ? nowPart(r) : null,
    r.own && (heights(recordOf(desk, r.id)).length || r.rules?.length) ? heightsPart(r) : null,
    canPress(r) && (['effect', 'tracker'].includes(r.kind) || (r.own && r.kind === 'words')) && r.on !== 'table' && r.on !== 'item' && r.id !== 'wear' ? forWhomPart(r) : null,
    canPress(r) ? dry : null,
    canPress(r) && r.state.on && !(isCount(r) || isGrowth(r)) ? nowPart(r) : null,
    canPress(r) ? knowsPart(r) : null,
    r.own ? ownPart(r) : null,
    r.own ? null : alsoIn(page, r.id),
    r.see?.length ? part('See also', el('div', { class: 'btnrow' }, r.see.filter((id) => desk.rules.get(id)).map((id) => small(nameOf(id), () => open(id))))) : null,
    history(desk, r.id).length ? part('History', ...historyPart(r.id)) : null,
    canPress(r) ? foot : null,
  ];
  if (canPress(r)) paintDry();
  return out.filter(Boolean);
}

/** Trading, giving and haggling have a switch, and it is somewhere else. */
function canPress(r) { return r.mayPress && !r.kept; }
const nameOf = (id) => desk.rules.get(id)?.name || id;

function laterPart(r) {
  const would = r.settings.map((s) => (s.options ? `${s.says}: ${s.options.map((o) => o.says).join(', or ')}.` : `${s.says}.`));
  return part('Not built yet',
    says(`The app cannot do this yet, so there is nothing to switch.${r.book?.on ? ' The 2024 rules have it.' : ''}`),
    r.carried && r.carried !== 'later' ? says(`When it comes: ${CARRIED[r.carried].replace(/^./, (c) => c.toLowerCase())}.`) : null,
    would.length ? says(`You would set: ${would.join(' ')}`) : null,
    r.asCount ? says('You can make this as a count of your own.') : null,
    r.asCount ? small('Make it as a count', () => make(null, false, r.name)) : null);
}

/** A ready one that others are made from: each that is made has a switch of its own. */
function makesPart(r) {
  const made = desk.rules.list.filter((x) => x.like === r.id);
  return part(made.length ? 'The ones you made' : 'Make one', says(r.acts),
    made.length ? el('div', { class: 'btnrow' }, made.map((x) => small(`${x.name}: ${stateSays(x).toLowerCase()}`, () => open(x.id)))) : null,
    button(made.length ? 'Make another' : 'Make one', () => make(r.id), ''));
}

/** Every height, the ones nobody has reached with them: this is the DM's page. */
const heightsPart = (r) => part(heights(recordOf(desk, r.id)).length ? 'Its heights' : 'What it does', el('ul', { class: 'mech-moves' },
  r.rules?.some((e) => e.each) ? el('li', {}, `For each point: ${doesAt({ rules: r.rules.filter((e) => e.each) }, 1).join(', ')}`) : null, heights(recordOf(desk, r.id)).map((s) => el('li', {}, `${isGrowth(r) ? 'Height' : 'From'} ${s.from}: ${s.says}`,
  s.rules?.length ? ` (${doesAt({ steps: [s] }, s.from).join(', ')})` : ''))), isCount(r) && fallsSays(r) ? says(fallsSays(r)) : null);

/** Asked before a rule goes with what it has counted. `go_` is the press. */
function askRemove(r, go_) {
  const c = countsAt(desk).counts[r.id] || {};
  const n = isGrowth(r) ? thingsOf(r, getState().characters || []).length : Object.values(c.heroes || {}).filter(Boolean).length;
  const goes = isGrowth(r) ? (n ? `${many(n, 'thing grows', 'things grow')} by it. What they give goes with the rule.` : '')
    : c.table ? `The table has a count of ${c.table}. It goes with the rule.` : n ? `${many(n, 'hero has a count. It goes', 'heroes have a count. It goes')} with the rule.` : '';
  return el('div', { class: 'strip mech-behind', role: 'group', 'aria-label': `Remove ${r.name}` }, el('span', { class: 'grow' }, `Remove "${r.name}"? ${goes} One Undo brings it back.`.replace('  ', ' ')),
    small('Remove it', () => { removing = null; act(go_, `${r.name} is removed.`); }),
    small('Keep it', () => { removing = null; draw(); }));
}

/** Change it, make another, or take it away. */
function ownPart(r) {
  const shaped = r.kind === 'words' || isCount(r) || isPool(r) || isGrowth(r);
  if (removing === r.id) return askRemove(r, (d) => removeOwn(d, r.id, { fight }));
  return part('It is your own', el('div', { class: 'btnrow' },
    shaped ? small('Change it', () => make(r.id, true)) : null,
    shaped ? small('Make another like this', () => make(r.id)) : null,
    small('Remove it', () => { removing = r.id; draw(); })));
}

/* ---------- the form ---------- */

function formSide() {
  const d = form;
  const dry = el('div', { class: 'mech-dry', 'aria-live': 'polite' });
  const foot = el('div', { class: 'mech-foot' });
  paintDry = () => {
    dry.replaceChildren(...formDry(d).filter(Boolean));
    foot.replaceChildren(...formFoot(d).filter(Boolean));
    waitsNow(foot);
  };
  const changed = () => paintDry();
  const out = [...headPart(d.id ? `Change ${desk.rules.get(d.id)?.name || 'it'}` : d.words ? 'Write a rule of your own' : 'Make a count of your own'),
    changedSince(d) ? el('div', { class: 'strip mech-behind mech-moved', role: 'group', 'aria-label': 'The rule was changed' },
      el('span', { class: 'grow' }, 'This rule was changed since you began. Here is what you had typed. Saving puts it in the place of the change.'),
      small('Start from the rule as it is now', () => { root.querySelector('.mech-form').remove(); dropForm(); make(d.id, true); })) : null,
    el('div', { class: 'mech-form' }, ...formPart(d, { heroes: heroes().heroes, changed, redraw: draw })), dry, foot];
  paintDry();
  return out;
}

/** Who stands over a top that is lower now, by name. */
const overNow = (d) => (d.id && isCount(desk.rules.get(d.id)) ? overTop(desk, d.id, d.top)
  .map((h) => ({ ...h, name: (getState().characters || []).find((x) => x.id === h.id)?.name })).filter((h) => h.name) : []);

function formDry(d) {
  const wrong = wrongWith(d);
  if (wrong) return [says(wrong, 'mech-no')];
  const record = { ...recordFrom(d), id: d.id || 'own-trial000' };
  const on = d.id ? desk.rules.get(d.id).state.on : true;
  const { heroes: all } = heroes();
  const over = overNow(d);
  const moved = d.secret ? [] : whatMoves(all, withRules(desk.rules), withRules(trialOwn(desk, record, on)));
  const acts = d.words ? 'No number changes. The app says these words, and the table plays them.' : d.on === 'item' && !d.spent ? 'No number changes yet. It begins asleep, and you give it the first height.'
    : 'No number changes now. It starts below everything it does.';
  return [el('h4', {}, d.id ? 'If you save this' : 'If you turn it on'),
    d.words && on && !d.secret ? says(`Players read it on their page, "House rules at this table".`) : null,
    over.length ? says(`${inWords(over.map((h) => `${h.name} stands at ${h.n}`))}. The new top is ${d.top}.`, 'mech-no') : null,
    !on ? says('It is off, so nothing changes now.') : d.secret ? says('Nobody is told, and no number on a sheet changes.') : null,
    ...(on && !d.secret ? movesPart(moved, all, acts) : []),
    says(countedSays(heroes()), 'fine muted')];
}

function formFoot(d) {
  const shut = wrongWith(d) ? { disabled: true } : {};
  const save = (how, words) => act(async (now) => {
    // Asked again at the press: another screen may have been faster than the news of it.
    if (d.thing && !d.id && d.on === 'item' && !hasThing([await db.get('characters', d.thing.hero)], d.thing)) throw new Error('That thing is not in the pack any more.');
    const here = d.id ? await readDesk() : now;
    if (d.id && !here?.rules.get(d.id)) throw new Error('This rule was removed on another screen.');
    const record = { ...recordFrom(d), id: d.id || newOwnId() };
    const next = await saveOwn(here, record, { fight, secret: d.secret, ...how });
    if (d.thing && !d.id && record.on === 'item') await raiseThing(next.campaign, next.rules.get(record.id), d.thing.hero, d.thing.item, 0);
    // What the DM said of the book's rule comes second: a rule that was made stays made when this fails.
    const { key, ...at } = d.found || {};
    const told = key && !d.id ? await sayOfBook(next, key, { ...at, did: 'own', rule: record.id }).catch(() => next) : next;
    // The DM may have opened something else while it was saved, and stays there.
    if (form === d) view.at = record.id;
    dropForm(d);
    return told;
  }, words);
  const leave = button(d.id ? 'Leave it as it was' : 'Never mind', () => { dropForm(); open(d.id || (d.found ? `book:${d.found.key}` : null)); });
  if (d.id) {
    const over = overNow(d);
    return [over.length ? button(`Save, and put ${inWords(over.map((h) => h.name))} on ${d.top}`, () => save({ lower: true }, `${d.name} is changed.`), '', shut) : null,
      button(over.length ? 'Save, and leave them where they are' : 'Save the change', () => save({}, `${d.name} is changed.`), over.length ? 'ghost' : '', shut), leave];
  }
  return [button('Make it and turn it on', () => save({ on: true }, () => `${d.name} is on.${d.secret ? ' Nobody was told.' : ''}`), '', shut),
    button('Make it, leave it off', () => save({ on: false }, `${d.name} is made. It is off.`), 'ghost', shut), leave];
}

/** A switch the app had before this page. It stays where it is, and is shown here too. */
function keptPart(r) {
  const [words, to] = { giving: ['Set it on the Screen', 'dm-screen'], trading: ['Set it on the Screen', 'dm-screen'],
    haggling: ['Open the shops', 'dm-world'] }[r.kept] || [];
  return part('Where it is set', says(r.keptSays), ...r.settings.map((s) => says(`${s.says}: ${valueSays(s, s.now)}.`)),
    r.kept === 'haggling' ? null : says('It is under "The table", beside every tab of the Screen, while a table is open.', 'fine muted'),
    to ? button(words, () => (r.kept === 'haggling' ? openAt(to, { tab: 'shops' }) : go(to))) : null);
}

function waitingPart(r) {
  const to = stateAfter(r, r.waiting.to);
  const what = moveSays(r, { from: stateAfter(r), to });
  return el('div', { class: 'strip mech-wait' }, el('span', { class: 'grow' }, `When this fight ends: ${what.join('; ') || 'nothing changes any more'}.`),
    small('Do it now', () => act((d) => changeRule(d, r.id, to, { fight }), `${r.name} is changed.`)),
    small('Forget it', () => act((d) => dropWaiting(d, r.id), 'It does not wait any more.')));
}

/* ---------- settings ---------- */

function settingPart(r, s, backs) {
  const chosen = () => draftOf(r.id).settings?.[s.key] ?? s.now;
  const set = (v) => { choose(r.id, (d) => { d.settings = { ...d.settings, [s.key]: v }; }); paintDry(); };
  const name = `mech:${r.id}:${s.key}`;
  const under = el('p', { class: 'mech-book fine' });
  let show = () => {};
  let control;
  if (s.kind === 'number') {
    const box = el('input', { type: 'number', min: s.least, max: s.most, value: chosen(), 'aria-label': s.says, class: 'is-short',
      onInput: () => { const v = bounded(s, box.value === '' ? undefined : Number(box.value)); if (v !== undefined) set(v); },
      onChange: () => { box.value = chosen(); } });
    show = () => { if (document.activeElement !== box) box.value = chosen(); };
    const by = (n, words) => small(words, () => { set(bounded(s, chosen() + n)); box.value = chosen(); }, { 'aria-label': `${s.says}: ${n > 0 ? 'one more' : 'one less'}` });
    control = el('div', { class: 'mech-number' }, by(-1, '−'), box, by(1, '+'),
      el('span', { class: 'fine muted' }, `${s.least} to ${s.most}${s.none ? `. 0 is "${s.none}"` : ''}`));
  } else if (s.kind === 'switch') {
    const box = el('button', { type: 'button', class: 'switch', role: 'switch', onClick: () => set(!chosen()) }, s.says);
    show = () => box.setAttribute('aria-checked', String(chosen()));
    control = box;
  } else {
    const all = s.options.map((o) => el('input', { type: 'radio', name, value: String(o.v), onChange: () => set(o.v) }));
    show = () => all.forEach((n, i) => { n.checked = s.options[i].v === chosen(); });
    control = el('div', { class: 'mech-options' }, all.map((n, i) => el('label', {}, n, el('span', {}, s.options[i].says))));
  }
  const back = el('button', { type: 'button', class: 'mech-link', onClick: () => set(s.book) }, r.source?.from === 'srd' ? 'Back to the book' : 'Back to that');
  backs.push(() => {
    show();
    const away = chosen() !== s.book;
    if (!away && !s.bookSays && r.source?.from !== 'srd') { under.replaceChildren(); return; }
    under.replaceChildren(s.bookSays || `${r.source?.from === 'srd' ? 'The book says' : 'It starts with'}: ${valueSays(s, s.book)}`,
      ...(away ? [' · ', back] : []));
  });
  return el('fieldset', { class: 'mech-setting' }, el('legend', { class: s.kind === 'switch' ? 'vh' : null }, s.says,
    s.carried && s.carried !== r.carried ? el('span', { class: 'mech-far' }, ` · ${CARRIED[s.carried]}`) : null,
    s.dm ? el('span', { class: 'mech-far' }, ' · Only you see this') : null), control, under);
}

function forWhomPart(r) {
  const all = heroes().heroes;
  if (!all.length) return null;
  const out = () => new Set(draftOf(r.id).not ?? [...(r.state.not || []), ...all.filter((h) => !reaches(r, h.id)).map((h) => h.id)]);
  return part('For whom', el('div', { class: 'mech-options' }, all.map((h) => {
    const box = el('input', { type: 'checkbox', checked: !out().has(h.id), onChange: () => {
      choose(r.id, (d) => { const no = out(); no[box.checked ? 'delete' : 'add'](h.id); d.not = [...no]; d.only = null; });
      paintDry();
    } });
    return el('label', {}, box, el('span', {}, h.name));
  })));
}

/* ---------- before the press ---------- */

/** Each hero for whom something moves, and in one line those for whom nothing does. `acts` is what changes where no number does. */
function movesPart(moved, all, acts) {
  if (!moved.length) return [says(all.length ? acts || 'Nothing in what the sheets work out changes for any hero.' : 'There is no hero to work this out for.')];
  const rest = all.filter((h) => !moved.some((m) => m.hero.id === h.id)).map((h) => h.name);
  return [el('ul', { class: 'mech-moves' }, moved.map(({ hero, moves }) => el('li', {}, el('strong', {}, hero.name), ': ',
    moves.slice(0, MOVES_SHOWN).map(moveLine).join('; '),
    moves.length > MOVES_SHOWN ? el('details', {}, el('summary', {}, `and ${moves.length - MOVES_SHOWN} more`), moves.slice(MOVES_SHOWN).map(moveLine).join('; ')) : null))),
  rest.length ? says(`${inWords(rest)}: nothing changes.`) : null];
}

/** Who has more items attuned than they may. They keep them. */
const overPart = (all, src) => overAttuned(all, src).map((h) => says(`${h.name} has ${many(h.has, 'item')} attuned, and ${h.most} is the most. Nothing is taken off.`));

function aboutPart(r, all, goesOff) {
  const about = whoItIsAbout(r, all, withRules(desk.rules));
  if (about?.heroes) {
    const kind = { melee: 'a melee attack', ranged: 'a ranged attack' }[about.attack] || 'an attack';
    return says(about.heroes.length ? `${many(about.heroes.length, 'hero has', 'heroes have')} ${kind}: ${inWords(about.heroes.map((h) => h.name))}.`
      : `No hero has ${kind}.`);
  }
  if (!about?.features?.length) return about ? says('No feature of any hero speaks of it.') : null;
  const list = about.features.map((f) => `${f.feature} on ${f.hero.name}`);
  return says(`${many(list.length, 'feature speaks', 'features speak')} of it: ${inWords(list)}.${goesOff
    ? ' They keep their words and have nothing to act on. Tell those players.' : ''}`);
}

/** The move that the button at the foot makes. */
function pressOf(r) {
  const d = draftOf(r.id);
  if (r.mayTurn && !r.state.on) return { word: 'Turn it on', head: 'If you turn it on', to: { ...d, on: true } };
  if (differs(r)) return { word: 'Change', head: 'If you change this', to: d };
  if (r.mayTurn) return { word: 'Turn it off', head: 'If you turn it off', to: { on: false } };
  return null;
}

function dryPart(r) {
  const press = pressOf(r);
  if (!press) return [];
  const { heroes: all } = heroes();
  const then = stateAfter(r, press.to);
  const turned = then.on !== r.state.on;
  const { clash, needs } = then.on ? standsInTheWay(desk.rules, r.id) : { clash: [], needs: [] };
  const said = moveSays(r, { from: stateAfter(r), to: then }).filter((x) => !/^turned o/.test(x));
  const will = withRules(trial(desk, [{ id: r.id, to: press.to }]));
  return [el('h4', {}, press.head),
    turned ? says(then.on ? r.onSays : r.offSays) : null,
    said.length ? el('ul', { class: 'mech-moves' }, said.map((x) => el('li', {}, cap(x)))) : null,
    clash.length ? says(`It cannot be on together with ${inWords(clash.map((c) => c.name))}. Turn that off first.`, 'mech-no') : null,
    needs.length ? says(`It needs ${inWords(needs.map((n) => n.name))}, which is off.`, 'mech-no') : null,
    ...movesPart(whatMoves(all, withRules(desk.rules), will), all, r.acts),
    ...(r.id === 'attunement' ? overPart(all, will) : []),
    r.id === 'dying' && r.state.settings.keep !== 'healed' && then.settings.keep === 'healed'
      ? says('Failures a hero still carries from the last time are forgotten when they next drop to 0.') : null,
    r.waiting ? says('What waits for this fight to end goes on waiting, except what you change here.') : null,
    aboutPart(r, all, turned && !then.on),
    r.own && r.kind === 'tracker' && turned && !then.on ? says('What was counted is kept, and comes back if you turn it on again.') : null,
    says(countedSays(heroes()), 'fine muted')];
}

function footPart(r) {
  const press = pressOf(r);
  const done = (to, pressed) => () => {
    const { name } = r;
    // What was chosen while the press was on its way is still to be pressed.
    if (drafts.get(r.id) === pressed) drafts.delete(r.id);
    const now = desk.rules.get(r.id);
    if (now?.waiting) return `${name} waits for the fight to end.`;
    const what = to.on === undefined || to.on === r.state.on ? `${name} is changed.` : `${name} is ${to.on ? 'on' : 'off'}.`;
    return now?.secret ? `${what} Nobody was told.` : what;
  };
  const go_ = (to, after = false) => act((d) => changeRule(d, r.id, to, { fight, after }), done(to, drafts.get(r.id)));
  const stuck = press && stateAfter(r, press.to).on && standsInTheWay(desk.rules, r.id);
  const shut = stuck && (stuck.clash.length || stuck.needs.length) ? { disabled: true } : {};
  const waits = press && fight && mayWait(r);
  const book = !r.own && !r.offer && r.differs && !(press?.word === 'Change');
  const toTheBook = () => {
    // It is chosen here and pressed after: what it changes is read first, like any other change.
    const { to } = toBook(r);
    if (r.settings.length) drafts.set(r.id, { settings: to.settings });
    const back = place();
    paintDry();
    back();
  };
  return [
    waits ? says('A fight is on. When should this begin?') : null,
    press && waits ? button(`${press.word} when this fight ends`, () => go_(press.to, true), '', shut) : null,
    press && waits ? button(`${press.word} now`, () => go_(press.to), 'ghost', shut) : null,
    press && !waits ? button(press.word, () => go_(press.to), '', shut) : null,
    r.offer ? button(`Leave it ${r.state.on ? 'on' : 'off'}, and do not offer it again`, () => act((d) => changeRule(d, r.id, { on: r.state.on }, { fight }), 'It is left as it is.')) : null,
    press?.word === 'Change' ? button('Leave it as it was', () => { const back = place(); drafts.delete(r.id); draw(); back(); }) : null,
    book && r.settings.some((s) => s.differs) ? button('All settings back to the book', toTheBook) : null,
    !press ? says('Choose something above, and what it changes stands here before you press.', 'fine muted') : null,
  ];
}

/* ---------- now, and who knows ---------- */

/** One press on a count. The page hears of it by itself on other screens, and here it is read again. */
async function step(rule, hero, by) {
  if (!await pressCount(desk.campaign, rule, hero, by, { fight })) return;
  await again();
}
async function again() {
  desk = await readDesk() || desk;
  if (onScreen()) draw();
}

// A count that fell at a rest was moved by this screen itself, and no news comes of that.
watch('ruleCounts', () => {
  if (onScreen() && desk && !busy && view.at !== 'form' && JSON.stringify(countsAt(desk).counts) !== JSON.stringify(getState().ruleCounts?.counts || {})) again();
});

/** The things that grow by this rule: who has it, how far it is, one height up or down. */
function thingRows(r) {
  const has = thingsOf(r, getState().characters || []);
  const steps = heights(recordOf(desk, r.id));
  const go_ = (t, by) => async () => {
    if (busy || secondTap(`${HERE}:thing`)) return;
    try {
      const { to } = await raiseThing(desk.campaign, desk.rules.get(r.id), t.hero.id, t.item.id, by, { fight });
      toast(`${t.item.name}: ${heightAt({ steps }, to)?.says || 'asleep again'}`, 'ok');
    } catch (err) { toast(err.message || String(err), 'bad'); }
    await again();
  };
  if (!has.length) return [says('No thing here has it any more. "Make another like this" gives it to another one.')];
  return has.map((t) => {
    const next = steps.find((s) => s.from > t.n);
    const level = (t.hero.classes || []).reduce((n, c) => n + (Number(c.level) || 0), 0);
    return el('div', { class: 'count-row is-thing' }, el('span', { class: 'grow' }, el('strong', {}, `${t.item.name}, ${t.hero.name}`),
      el('small', {}, t.n ? `${calledAt(heightAt({ steps }, t.n)) || 'Awake'}, height ${t.n}` : 'Asleep'),
      next?.level && level >= next.level ? el('small', { class: 'is-ready' }, `${t.hero.name} is level ${level}: ${t.item.name} can become more. ${next.says}`) : null),
    el('span', { class: 'count-step' }, small('One down', go_(t, -1), { 'aria-label': `${t.item.name}, ${t.hero.name}: one height down`, disabled: nextHeight({ steps }, t.n, -1) === t.n || null }),
      small('One height up', go_(t, 1), { 'aria-label': `${t.item.name}, ${t.hero.name}: one height up`, disabled: !next || null })));
  });
}

function nowPart(r) {
  const all = heroes().heroes;
  if (isGrowth(r)) return part('Who it touches right now', ...thingRows(r));
  const count = isCount(r) && countsHere({ list: [r] }, all, countsAt(desk), { secret: true })[0];
  if (count) return part('Who it touches right now', ...(count.rows.length ? countRows(count, step) : [says('It is for no hero who is here.')]));
  const moved = touches(r);
  const not = all.filter((h) => !reaches(r, h.id)).map((h) => h.name);
  return part('Who it touches right now', ...(moved.length ? movesPart(moved, all.filter((h) => reaches(r, h.id))) : [says(r.acts || 'It moves no number on any sheet now.')]).filter(Boolean),
    aboutPart(r, all.filter((h) => reaches(r, h.id)), false),
    ...(r.id === 'attunement' ? overPart(all, withRules(desk.rules)) : []), not.length ? says(`Not for: ${inWords(not)}.`) : null);
}

function knowsPart(r) {
  if (r.secret) {
    return part('Who knows', el('p', {}, el('strong', {}, 'Secret. '),
      'No player is sent anything of this: not its name, not that it exists, not that you pressed. It writes no line in the Story.'),
    small('Show it to the players', () => act((d) => showRule(d, r.id), () => (desk.rules.get(r.id).differs ? 'Players see it on their page now.' : 'It is no secret any more.'))));
  }
  const seen = r.differs ? `Players see this on their page, "House rules at this table".`
    : r.own ? 'Players see it on their page once it is on.' : 'It is not on the players\' page now. Once you change it, it is.';
  // On a phone an open rule has the screen, and this is where the page's own notice went.
  const late = behind.length && history(desk)[0]?.moves.some((m) => m.id === r.id) ? says(behindSays(), 'mech-no mech-late') : null;
  return mayBeSecret(recordOf(desk, r.id))
    ? part('Who knows', says(seen), late, small('Keep it to yourself', () => act((d) => hideRule(d, r.id), 'Only you have it now. What the Story said of it is gone for the players.')))
    : part('Who knows', says(seen), late, says('This cannot be secret. It changes numbers on the heroes\' sheets, or a player plays by it.', 'fine muted'));
}

/* ------------------------------------------------------------------ */
/* what changed                                                        */
/* ------------------------------------------------------------------ */

const whenSays = (e) => [e.day ? `Day ${e.day}` : null, e.round ? `round ${e.round}` : null].filter(Boolean).join(', ') || 'Before';

function historyPart(id = null) {
  const lines = history(desk, id);
  if (!lines.length) return [says('Nothing has been changed yet. Each change stands here, and the newest can be taken back.', 'muted')];
  const last = lastChange(desk)?.id;
  const shown = id ? lines.slice(0, 5) : lines.slice(0, view.lines);
  return [el('ul', { class: 'mech-history' }, shown.map((e) => el('li', { class: e.undone ? 'is-undone' : null },
    el('div', { class: 'grow' },
      el('span', { class: 'mech-when' }, whenSays(e), e.undone ? ' · taken back' : ''),
      e.name ? el('strong', {}, e.name) : null, e.own?.secret ? el('span', { class: 'muted' }, ' (secret)') : null,
      ...historyMoves(e, id)),
    e.id === last ? undoPart(e) : null))),
  lines.length > shown.length && !id ? small(`Show ${Math.min(HISTORY_PAGE, lines.length - shown.length)} more`, () => { view.lines += HISTORY_PAGE; draw(); }) : null].filter(Boolean);
}

/** Undo of "Made" is asked about when something has been counted since: it goes with the rule. */
function undoPart(e) {
  const made = e.own && !e.own.was && desk.rules.get(e.own.id);
  if (made && isCounted(desk, made.id, getState().characters || [])) {
    if (removing === 'undo') return askRemove(made, (d) => undo(d, { fight }));
    return small('Undo', () => { removing = 'undo'; draw(); });
  }
  return small(e.moves.length > 1 ? `Undo all ${e.moves.length}` : 'Undo', () => act((d) => undo(d, { fight }), 'Taken back. What was done meanwhile stays done.'));
}

function historyMoves(e, id) {
  const mine = id ? e.moves.filter((m) => m.id === id) : e.moves;
  const others = e.moves.length - mine.length;
  return [...mine.map((m) => el('span', { class: 'mech-did' },
    id ? cap(m.says.join('; ') || 'left as it was') : `${desk.rules.get(m.id)?.name || m.name || 'A rule that is gone'}: ${m.says.join('; ') || 'left as it was'}`,
    m.secret ? el('span', { class: 'muted' }, ' (secret)') : null)),
  others > 0 ? el('span', { class: 'mech-did muted' }, `and ${many(others, 'other rule')}`) : null].filter(Boolean);
}

/* ------------------------------------------------------------------ */
/* sets, and rules in a file                                           */
/* ------------------------------------------------------------------ */

function setsPart() {
  if (plan) return planPart();
  const sets = setsOf(desk);
  const lines = sets.map((s) => el('li', {},
    el('div', { class: 'grow' }, el('strong', {}, s.name), s.mine ? el('span', { class: 'muted' }, ' yours') : null, s.says ? el('span', { class: 'mech-did' }, s.says) : null),
    small('Look at it', () => { plan = { ...setPlan(desk, s), from: 'set' }; draw(); atTop(); }, { 'aria-label': `Look at ${s.name}` }),
    s.mine ? small('Remove', () => act((d) => dropSet(d, s.id), `${s.name} is removed. Your rules stay as they are.`), { 'aria-label': `Remove ${s.name}` }) : null));
  const name = el('input', { type: 'text', maxlength: 60, value: setName, placeholder: 'A name for it', 'aria-label': 'A name for the set', 'data-keep': 'mech:set', onInput: () => { setName = name.value; } });
  const secret = desk.rules.list.some((r) => r.secret);
  const goes = desk.rules.list.some((r) => (canPress(r) && (r.differs || r.own || r.offer)) || r.secret);
  const file = el('input', { type: 'file', accept: '.json,application/json', 'aria-label': 'A file of rules', onChange: () => readRulesFile(file) });
  return [...headPart('Sets'),
    says('A set is a whole table. You see everything it would change before you take it, and one Undo takes it back.'),
    el('ul', { class: 'mech-history' }, lines),
    part('Save this table as a set', el('div', { class: 'mech-add' }, name,
      button('Save this as a set', () => act(async (d) => { const now = await saveSet(d, name.value); setName = ''; name.value = ''; return now; }, () => 'Saved with your sets.'))),
    secret ? says('Secret rules are left out of it.', 'fine muted') : null),
    part('To another table', says('A file with your changes and your own rules. No hero, no count and no history goes along.'),
      secret ? el('label', { class: 'mech-tick' }, el('input', { type: 'checkbox', checked: withSecret, onChange: (e) => { withSecret = e.target.checked; } }), el('span', {}, 'Also the secret ones')) : null,
      button('Export the rules', () => saveJson('toon-anvil-table-rules.json', rulesFile(desk, { name: desk.campaign.name, secret: withSecret })), 'ghost', goes ? {} : { disabled: true }),
      goes ? null : says('Nothing differs from the book yet, so there is nothing to export.', 'fine muted')),
    part('From another table', says('Nothing is switched until you have seen what the file would change.'), file)];
}

const atTop = () => {
  const side = root.querySelector('.mech-side');
  side.scrollTop = 0;
  if (side.getBoundingClientRect().top < 0) window.scrollTo(0, 0);
  side.querySelector('h3')?.focus({ preventScroll: true });
};

async function readRulesFile(input) {
  const [file] = input.files || [];
  if (!file) return;
  try {
    let data;
    try { data = JSON.parse(await file.text()); } catch { throw new Error('That is not a file of table rules.'); }
    plan = { ...filePlan(desk, data), from: 'file' };
    draw();
    atTop();
  } catch (err) { input.value = ''; toast(err.message, 'bad'); }
}

/** The desk with a file's own rules in it, switched off, so that what they would do can be worked out. */
function deskWith(p) {
  if (!p.rules) return desk;
  const add = (place, secret) => {
    const x = structuredClone(place || {});
    x.set ||= {};
    x.own = [...(x.own || []), ...(p.own || []).filter((r) => Boolean(r.secret) === secret)];
    return x;
  };
  return { ...desk, rules: p.rules, campaign: { ...desk.campaign, tableRules: add(desk.campaign.tableRules, false) },
    dm: { ...desk.dm, hidden: add(desk.dm?.hidden, true) } };
}

function planPart() {
  const p = plan;
  const at = deskWith(p);
  const { heroes: all } = heroes();
  const moved = whatMoves(all, withRules(desk.rules), withRules(trial(at, p.moves)));
  const numbers = moved.reduce((n, m) => n + m.moves.length, 0);
  const fresh = new Set((p.own || []).map((r) => r.id));
  const nothing = !p.moves.length && !fresh.size && !p.drops?.length;
  const acts = p.moves.some((m) => at.rules.get(m.id)?.acts) ? 'No number on a sheet changes. What the rules above say of rolls, blows and rests does.' : null;
  const leave = () => { plan = null; draw(); atTop(); };
  const line = (m) => {
    const what = moveSays(at.rules.get(m.id), m);
    if (fresh.has(m.id)) return `comes in, switched ${m.to.on ? 'on' : 'off'}${m.secret ? ', secret' : ''}`;
    return `${what.join('; ')}${m.secret && !desk.rules.get(m.id)?.secret ? '; it comes in secret' : ''}`;
  };
  const list = (name, items) => (items?.length ? part(name, el('ul', { class: 'mech-moves' }, items.map((x) => el('li', {}, x)))) : null);
  return [
    el('div', { class: 'mech-back is-always' }, small('Back to the sets', leave)),
    el('h3', { tabindex: '-1' }, p.name),
    says(nothing ? 'Your table plays like this already.' : `This changes ${many(p.moves.length, 'rule')} and ${numbers ? `moves ${many(numbers, 'number')} on ${many(moved.length, 'hero', 'heroes')}` : 'no number on any sheet'}.`, 'mech-lead'),
    ...(nothing ? [] : [
      ...byFamily(at.rules, p.moves.map((m) => at.rules.get(m.id)).filter(Boolean)).map((g) => part(g.name, el('ul', { class: 'mech-moves' },
        g.rules.map((r) => el('li', {}, el('strong', {}, r.name), ': ', line(p.moves.find((m) => m.id === r.id))))))),
      part('On the sheets', ...movesPart(moved, all, acts).filter(Boolean), says(countedSays(heroes()), 'fine muted')),
    ]),
    p.drops?.length ? part('Does not wait any more', says(`A change of ${inWords(p.drops.map((d) => d.name))} waited for the fight to end. This says how it stands, so that change is dropped.`)) : null,
    list('Not built yet, so left out', p.notYet),
    p.unknown?.length ? part('Not in this version of the app', says(`${many(p.unknown.length, 'rule in this file is', 'rules in this file are')} not in this version of the app: ${inWords(p.unknown)}.`)) : null,
    list('Refused', (p.refused || []).map((r) => `${r.name}: ${r.why}.`)),
    list('Brought into bounds', p.bounded),
    fight && p.moves.some((m) => mayWait({ id: m.id })) ? says('A fight is on. All of this begins at once.', 'mech-no') : null,
    el('div', { class: 'mech-foot' },
      nothing ? null : button(p.from === 'file' ? 'Take these rules' : 'Take this set', () => act(async (d) => {
        const now = await takePlan(d, p, { fight });
        plan = null;
        drafts.clear();
        return now;
      }, `${p.name}: taken. Undo is under "What changed".`), ''),
      button('Leave it', leave))].filter(Boolean);
}

