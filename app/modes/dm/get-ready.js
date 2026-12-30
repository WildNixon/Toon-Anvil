/**
 * "Get ready" on Main: every chapter as one bar, and under it the four things a
 * table needs. What is open comes from core/screen.js, and the ways to fill it
 * are the Campaign tab's and the tabs' own.
 */

import { classNamed, el, getState, toast } from '../../core/store.js';
import * as session from '../../core/session.js';
import { changeCampaign } from '../../core/campaign.js';
import { nextOf, whenWords } from '../../core/nextsession.js';
import { heroesFor } from '../../core/reveal.js';
import { HOLES, adventuresIn, chapterOf, noticedWaits, openGaps, readiness } from '../../core/screen.js';
import { go, refreshChrome, runScreen } from '../../app.js';
import { hostTable } from '../lobby/begin.js';
import { inviteParts } from '../lobby/invite.js';
import { nextForm, NEXT_SAID } from './next-form.js';
import { fillWith, houseOf } from './screen-campaign.js';
import { box, btn, checkRow, fine, fold, pick } from './screen-parts.js';
import { checkBox } from './whole-check.js';

const things = (n, one, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;

/* ------------------------------------------------------------------ */
/* the chapters                                                        */
/* ------------------------------------------------------------------ */

// Each has a pattern as well as a colour (screen.css), and its number stands in words.
const PARTS = [['book', 'from the book'], ['dm', 'yours'], ['app', 'filled by the app'], ['open', 'open']];

/** The chapters: [{ top, pages, n: { book, dm, app, open, waiting, notes } }]. What a model wrote and the DM kept counts with the app's. */
export function chaptersOf(scenes) {
  const by = new Map();
  for (const p of scenes) {
    const top = chapterOf(scenes, p.id);
    by.set(top, [...(by.get(top) || []), p]);
  }
  return [...by].map(([top, pages]) => { const { ai, ...n } = readiness(pages); return { top, pages, n: { ...n, app: n.app + ai, notes: pages.reduce((sum, p) => sum + noticedWaits(p).length, 0) } }; });
}

const wordsOf = (n) => [...PARTS.filter(([k]) => k !== 'open' && n[k]).map(([k, w]) => `${n[k]} ${w}`), n.waiting ? `${n.waiting} with a draft to read` : '', n.notes ? `${n.notes} note${n.notes === 1 ? '' : 's'} to read` : ''].filter(Boolean).join(', ') || (n.open ? 'Nothing is filled yet' : 'Nothing to get ready here');

function chapterRow(S, { top, pages, n }) {
  const next = top === S.chapter.top;
  const open = async () => {
    const page = pages.find((p) => openGaps(p).length) || pages.find((p) => noticedWaits(p).length) || pages[0];
    const gap = openGaps(page)[0];
    // Run shows nothing that is open.
    const note = noticedWaits(page)[0];
    if (gap || note) runScreen(false);
    if (page.id !== S.scene?.id) await S.pickScene(page.id);
    S.go(gap?.tab || (note ? HOLES[note.kind].tab : 'campaign'));
  };
  return el('li', {}, el('button', { type: 'button', class: `ready-row${next ? ' is-next' : ''}`, 'data-chapter': top.id, 'data-keep': `scr:chapter:${top.id}`, title: n.open ? 'Open the first scene with something to fill' : 'Open the chapter', onClick: open },
    el('span', { class: 'ready-name' }, el('strong', {}, top.name || 'No name'), next ? el('small', {}, 'You play this next') : null),
    el('span', { class: 'ready-how' }, el('span', { class: 'ready-bar', 'aria-hidden': 'true' }, PARTS.filter(([k]) => n[k]).map(([k]) => el('span', { class: `is-${k}`, style: `flex-grow:${n[k]}` }))),
      el('small', {}, wordsOf(n))),
    el('span', { class: 'ready-open' }, n.open ? `${n.open} open` : 'Ready')));
}

function chaptersBox(S) {
  const roots = adventuresIn(S.pages);
  const own = S.pages.some((p) => ['lore', 'place'].includes(p.kind) && !p.adventure && !p._error);
  if (!S.scenes.length) {
    return box('The chapters', fine('A chapter is a part of a book you brought in, or a page of your own. How ready each one is stands here.'),
      el('div', { class: 'btnrow' }, btn('Bring in a book', () => S.toBoard('bring-in'), { kind: 'small', keep: 'scr:ready:book' }), btn('Write a page', () => S.ctx.goToLens('book'))));
  }
  const all = chaptersOf(S.scenes);
  const at = Math.max(0, all.findIndex((c) => c.top === S.chapter.top));
  // Of a long book the ones around the next stand here, and the rest is folded.
  const from = all.length > 8 ? Math.min(Math.max(0, at - 1), all.length - 8) : 0;
  const rows = (list) => el('ul', { class: 'ready-rows' }, list.map((c) => chapterRow(S, c)));
  const rest = [...all.slice(0, from), ...all.slice(from + 8)];
  const mine = all[at];
  // The sentence stands beside the name of the box where there is room (screen.css), so that four chapters fit a small laptop.
  return box('The chapters', el('p', { class: 'ready-only' }, 'Only the chapter you play next has to be ready. The others can wait.'), roots.length + own > 1 ? pick('ready-root', 'The adventure', [...roots.map((r) => [r.id, r.name]), ...(own ? [['own', 'My own pages']] : [])], S.root?.id || 'own', (v) => S.pickRoot(v)) : null,
    rows(all.slice(from, from + 8)), rest.length ? fold('chapters', `${things(rest.length, 'more chapter')}`, rows(rest)) : null,
    el('div', { class: 'ready-foot' }, el('ul', { class: 'ready-key', 'aria-label': 'What the bars show' }, PARTS.map(([k, w]) => el('li', {}, el('span', { class: `ready-swatch is-${k}`, 'aria-hidden': 'true' }), w))),
      el('div', { class: 'btnrow' }, mine.n.open > mine.n.waiting ? btn(`Fill all ${mine.n.open - mine.n.waiting} in it`, () => fillWith(S, mine.pages), { name: `Fill what is open in ${mine.top.name} with the app's lines`, keep: 'scr:ready:fill' }) : null,
      mine.n.open > mine.n.waiting && S.can('dm_chapter_draft') ? btn('Let the helper draft them', () => S.long('chapter', { scenes: mine.pages, name: mine.top.name }), { name: `Let the helper draft what is open in ${mine.top.name}`, keep: 'scr:ready:draft' }) : null,
      S.scenes.length > 1 && S.can('dm_book_holes') ? btn('Read the book for holes', () => S.long('holes'), { name: 'Let the helper read the whole book for holes', keep: 'scr:ready:holes' }) : null)));
}

/* ------------------------------------------------------------------ */
/* the table                                                           */
/* ------------------------------------------------------------------ */

let setting = null;        // the campaign whose fields for the day are open. In another one they are shut

function rulesRow(S) {
  const changed = (getState().tableRules?.list || []).filter((r) => r.differs).length;
  const own = houseOf(S.campaign).length;
  const says = [changed ? `${things(changed, 'rule')} changed` : 'By the book, with nothing changed', own ? `${things(own, 'reminder')} of your own` : null,
    S.campaign.looseBuild ? 'players may pick more than the rules give' : null].filter(Boolean).join(', ');
  // The rules of the book are a choice too, so this one is never left to do.
  return checkRow(true, 'House rules', `${says}.`, btn('Change', () => go('dm-mechanics'), { name: 'Change the house rules', keep: 'scr:ready:rules' }));
}

function playersRow(S, players) {
  if (!session.isOpen()) {
    return checkRow(false, 'Players asked in', 'The table is closed. Open it, and the code for them stands here.',
      btn('Open the table', () => S.act(() => hostTable()), { kind: 'small', keep: 'scr:ready:host' }));
  }
  return checkRow(players.length > 0, 'Players asked in', players.length ? `${things(players.length, 'player has', 'players have')} joined: ${players.map((p) => p.name).join(', ')}.` : 'Nobody has joined yet. Read the code out.',
    btn('Open the Lobby', () => go('lobby'), { keep: 'scr:ready:lobby' }));
}

function heroesRow(S, players) {
  const heroes = heroesFor(S.campaign);
  const choosing = players.filter((p) => !(p.characterIds || []).length);
  const have = heroes.filter((h) => h.here);
  const kinds = (id) => { const c = (getState().characters || []).find((x) => x.id === id); return (c?.classes || []).map((k) => `${classNamed(k.class)} ${k.level}`).join(' and '); };
  const said = have.slice(0, 5).map((h) => (kinds(h.id) ? `${h.name} (${kinds(h.id)})` : h.name)).join(', ');
  const says = [said ? `${said}${have.length > 5 ? ` and ${have.length - 5} more` : ''}.` : choosing.length ? '' : 'No heroes yet. Players build them on their phones, or you make some ready.',
    choosing.length ? `${choosing.map((p) => p.name).join(', ')} ${choosing.length === 1 ? 'has' : 'have'} none yet.` : ''].filter(Boolean).join(' ');
  const shut = session.isOpen() && !session.forgeOpen() && (choosing.length || !have.length);
  return checkRow(have.length > 0 && !choosing.length, 'Heroes built', says,
    shut ? btn('Let players build', () => S.act(async () => {
      const out = await session.setForge(true);
      if (!out.ok) throw new Error(out.error || 'It did not change. Try again.');
      await refreshChrome();
    }), { keep: 'scr:ready:forge' }) : btn(have.length ? 'Look at them' : 'Make some ready', () => (have.length ? S.go('combat') : go('dm-setup')), { name: have.length ? 'Look at the heroes' : 'Make some heroes ready', keep: 'scr:ready:heroes' }));
}

function dayRow(S) {
  const next = nextOf(S.campaign);
  if (setting === S.campaign.id) {
    const keep = (now) => S.act(async () => {
      S.adopt(await changeCampaign(S.now(), (c) => { c.nextSession = now; }));
      setting = null;
      toast(NEXT_SAID, 'ok');
    }, 'next-session');
    return el('li', { class: 'ready-day' }, el('strong', {}, 'A day for the first session'), ...nextForm({ had: next, save: keep, leave: () => { setting = null; S.redraw(); } }));
  }
  return checkRow(Boolean(next), 'A day for the first session', next ? `${whenWords(next).when}${next.place ? `, ${next.place}` : ''}.` : 'No day is set. With one, every player sees it and says whether they come.',
    btn(next ? 'Change' : 'Set a day', () => { setting = S.campaign.id; S.redraw(); }, { name: next ? 'Change the day' : 'Set a day', keep: 'scr:ready:day' }));
}

function tableBox(S) {
  const status = session.current() || {};
  const open = session.isOpen();
  const players = open ? (status.profiles || []).filter((p) => p.role === 'player') : [];
  return box('The table', el('div', { class: `ready-table${open ? ' has-door' : ''}` },
    el('ul', { class: 'checks' }, rulesRow(S), playersRow(S, players), heroesRow(S, players), dayRow(S)),
    open ? el('div', { class: 'ready-door', role: 'group', 'aria-label': 'Ask the players in' }, inviteParts(status)) : null));
}

// What is open in the whole campaign is something to look at once an evening of it was played.
export const getReadyBoard = (S) => el('div', { class: 'board board-ready' }, chaptersBox(S), tableBox(S), checkBox(S, { early: true }));
