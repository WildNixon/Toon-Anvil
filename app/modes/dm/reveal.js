/**
 * REVEAL, for the DM: the buttons under each thing on a page in the World
 * book, and the short list on the Stage and the Deck of what is ready for
 * tonight. What is saved, and who is told, is in core/reveal.js.
 *
 * "Reveal" puts it in their notes. "Show it now", which a whole handout has,
 * opens it on their phones. Both are tellNow() here, so both have the same
 * line in the Story, the same ten seconds of Undo and the same way to hide it.
 *
 * Buttons and checkboxes only: the list stands on the Stage, where the first
 * number field is the damage field.
 */

import { el, inTurn, inWords, keeping, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import * as live from '../../core/live.js';
import { changePage, changePart, hasPicture, partsOf, shownTo } from '../../core/pages.js';
import {
  tell, openTo, comesAlong, hideAgain, heroesFor, heroName, pageItem, pictureItem,
} from '../../core/reveal.js';
import { sureToShow } from './days.js';
import { bookLink } from './shared.js';

const keyOf = (page, item) => `${page.id}:${item.id}`;
const choosing = new Map();   // thing -> the heroes ticked, while its choice is open
const undos = new Map();      // thing -> { undo, told }, for ten seconds

/** Keep a way back in `undos` for ten seconds. `gone` draws without it. */
export function keepUndo(undos, key, mine, gone) {
  undos.set(key, mine);
  setTimeout(() => {
    if (undos.get(key) !== mine) return;
    undos.delete(key);
    gone();
  }, 10000);
}

const namesOf = (item, campaign, list) => inWords(list.map((id) => heroName(id, item, campaign)));
const toWhom = (item, campaign, who) => (who === 'party' ? 'Everybody' : namesOf(item, campaign, who));

/* ---- the focus: what was pressed is gone after it ---- */

const CONTROLS = 'button, select, textarea, input, a[href], summary';
const byKeep = (keep) => [...document.querySelectorAll('main [data-keep]')].find((n) => n.dataset.keep === keep);
const usable = (n) => n && !n.disabled && n.getClientRects().length > 0;
const nowhere = () => !document.activeElement || document.activeElement === document.body;

/** To Undo, unless whoever pressed is somewhere else by now. `from` is what they pressed. */
function toUndo(key, from) {
  const at = document.activeElement;
  if (!nowhere() && at !== from && !(from?.dataset.keep && at.dataset.keep === from.dataset.keep)) return;
  const undo = [byKeep(`reveal:${key}:undo:list`), byKeep(`reveal:${key}:undo`)].find(usable);
  undo?.focus({ preventScroll: true });
}

/**
 * Undo is about to go. Call what comes back when it is gone: whoever stood on
 * it goes to what is left of its row, or to the row in its place, or on.
 */
function leaving(key) {
  const undo = document.activeElement;
  const [, list] = undo?.dataset?.keep?.match(/^reveal:.*:undo(:list)?$/) || [null, null];
  if (!undo?.dataset?.keep?.startsWith(`reveal:${key}:undo`)) return () => {};
  const host = undo.closest('[data-ready]');
  const at = host ? [...host.querySelectorAll('.ready-list > li')].indexOf(undo.closest('li')) : -1;
  const near = undo.closest('.handout-now') ? 'handout:show' : 'handout:pick';
  return () => {
    if (!nowhere()) return;
    const rows = host ? [...host.querySelectorAll('.ready-list > li')] : [];
    const after = host && [...document.querySelectorAll('main *')].filter((n) => n.matches(CONTROLS)
      && host.compareDocumentPosition(n) & Node.DOCUMENT_POSITION_FOLLOWING && !host.contains(n));
    const next = [byKeep(`reveal:${key}:open${list || ''}`), byKeep(`reveal:${key}:hide${list || ''}`), host ? null : byKeep(near),
      (rows[at] || rows.at(-1))?.querySelector('.reveal button'), host?.querySelector('summary'), ...(after || [])].find(usable);
    next?.focus({ preventScroll: true });
  };
}

/* ---- doing it ---- */

/**
 * The name of a deed, for `act`. Twice running it is one press; with another
 * deed on that page in between, it is meant: show it, take it back, show it.
 */
const lastDeed = new Map();
function deed(page, what) {
  const was = lastDeed.get(page.id);
  const now = was?.what === what ? was : { what, n: (was?.n || 0) + 1 };
  lastDeed.set(page.id, now);
  return `${page.id}:${what}:${now.n}`;
}

/**
 * Tell it, and keep the way back for ten seconds. `item` is what the buttons
 * stand under. `host.act(save)` runs a save that resolves the page as it is
 * now, keeps it, says so when it fails, and draws again. `act(save, what)`:
 * the same `what` pressed twice is one press. Each deed has its own, because
 * "Take it back" pressed while "Show it" is still being saved is not that one.
 */
export async function tellNow(page, item, who, { act, redraw, campaign }, { what = [item.id], now = false } = {}) {
  // Every road to the players comes by here. What was chosen on the way is put back.
  if (!sureToShow(page, campaign)) { redraw(); return null; }
  const key = keyOf(page, item);
  const from = document.activeElement;
  const names = Object.fromEntries(who === 'party' ? [] : who.map((id) => [id, heroName(id, item, campaign)]));
  const kept = await act(async () => {
    const done = await tell(page, what, who, { names, now });
    choosing.delete(key);
    if (done.told.length || now) {
      const mine = { undo: done.undo, told: now ? who : done.told, now };
      keepUndo(undos, key, mine, () => {
        const then = leaving(key);
        redraw();
        then();
      });
    }
    return done.page;
  }, deed(page, `tell:${now}:${what}:${who}`));
  if (undos.has(key)) toUndo(key, from);
  return kept;
}

/** "Ann can read this now. Undo", or null once the ten seconds are over. */
export function undoStrip(page, item, { act, campaign }, keep = `reveal:${keyOf(page, item)}:undo`) {
  const undo = undos.get(keyOf(page, item));
  if (!undo) return null;
  const them = toWhom(item, campaign, undo.told);
  return el('div', { class: 'strip reveal-done', role: 'status' },
    el('span', { class: 'grow' }, undo.now ? `Shown now to ${them === 'Everybody' ? 'everybody' : them}.`
      : `${them} can ${item.id === 'picture' || item.id === 'page' ? 'see' : 'read'} this now.`),
    el('button', { type: 'button', class: 'act small', 'data-keep': keep, onClick: async () => {
      const then = leaving(keyOf(page, item));
      await act(async () => {
        const back = await undo.undo(page);
        undos.delete(keyOf(page, item));
        toast('Taken back. They may have seen it for a moment.', 'ok');
        return back;
      }, deed(page, `undo:${item.id}`));
      then();
    } }, 'Undo'));
}

/** Take all of it off the phones and out of the notes, wherever it is open. */
export function takeBack(page, { act }) {
  return act(async () => {
    const saved = await hideAgain(page, 'page');
    // Not before: one that is still being shown only now has its Undo.
    for (const key of [...undos.keys()]) if (key.startsWith(`${page.id}:`)) undos.delete(key);
    return saved;
  }, deed(page, 'back'));
}

/** The honest question before it is hidden. Resolves false when they stay. */
export async function askToHide(page, item, { campaign, act }) {
  const now = openTo(page, item);
  const who = now === 'party' ? 'The players' : namesOf(item, campaign, now);
  if (!window.confirm(`Hide this again?\n\nIt goes from their phones and from their Story. ${who} may have read it already.${
    shownTo(page) === true && item.id !== 'page' ? ' The name of the page stays where they can see it.' : ''}`)) return false;
  await act(async () => {
    const saved = await hideAgain(page, item.id);
    undos.delete(keyOf(page, item));
    return saved;
  }, deed(page, `hide:${item.id}`));
  return true;
}

/* ---- the row under one thing ---- */

/** What a reveal opens besides the thing itself, said before it is done. */
function alongWith(page, item, who, them = who === 'party' ? 'the players' : 'them') {
  const more = comesAlong(page, [item.id], who);
  if (!more.name && !more.parts.length) return null;
  const also = [more.name ? 'its name' : null, more.parts.length === 1 ? 'one more part that is for them'
    : more.parts.length ? `${more.parts.length} more parts that are for them` : null].filter(Boolean);
  return `${more.name ? `${shownTo(page).length ? 'Most players do not see this page.' : 'This page is hidden.'} Revealing opens it to ${them}: they also see ` : 'They also see '}${inWords(also)}.`;
}

/**
 * The buttons for one thing on a page: a part, its picture, or the page.
 * `ready()` may answer why it cannot be told yet. `quick` is the list on the
 * Stage: each name is a button, so that a reveal is two taps. `whole` is a
 * handout on that list, which opens on their phones.
 */
export function revealRow(page, item, { campaign, act, redraw, label, ready = () => null, text = () => item.text, quick = false, whole = null }) {
  const host = { campaign, act, redraw };
  const key = keyOf(page, item);
  const now = whole ? [] : openTo(page, item);
  const heroes = heroesFor(campaign);
  const row = el('div', { class: 'reveal' });
  const keep = (what) => `reveal:${key}:${what}${quick ? ':list' : ''}`;
  const word = whole ? 'Show it now' : item.id === 'page' ? 'Show to some heroes' : 'Reveal';

  const say = async (who) => {
    const why = ready() || (item.id === 'picture' || text().trim() ? null : 'Write something in it first.');
    if (why) { toast(why, 'warn'); return; }
    await tellNow(page, item, who, host, whole ? { what: whole, now: true } : {});
  };

  const undo = undoStrip(page, item, host, keep('undo'));
  if (undo) row.append(undo);

  const open = choosing.has(key);
  const picked = choosing.get(key) || new Set();
  const flip = () => {
    if (open) choosing.delete(key);
    else choosing.set(key, new Set(Array.isArray(item.who) && !quick ? item.who.filter((id) => !now.includes(id)) : []));
    redraw();
  };
  const bar = el('div', { class: 'btnrow' });
  if (now !== 'party') {
    bar.append(el('button', { type: 'button', class: `act small${quick ? '' : ' ghost'}`, 'aria-expanded': String(open), 'data-keep': keep('open'),
      'aria-label': `${word}${word === 'Reveal' ? '' : ':'} ${label}`, onClick: flip }, word));
  }
  if (!quick && now !== 'party' && item.id !== 'page' && item.id !== 'picture') {
    bar.append(el('button', { type: 'button', class: 'act ghost small', 'aria-pressed': String(item.tonight === true), 'data-keep': keep('pin'),
      'aria-label': `Ready for tonight: ${label}`, title: 'Puts it on the "Ready to reveal" list on Main and Campaign',
      onClick: () => act(() => changePart(page, item.id, { tonight: item.tonight !== true }), `${key}:pin`) }, 'Ready for tonight'));
  }
  if (now.length && !undo && !(item.id === 'page' && !quick)) {
    bar.append(el('button', { type: 'button', class: 'act ghost small', 'data-keep': keep('hide'),
      'aria-label': `Hide ${label} again`, onClick: () => askToHide(page, item, host) }, 'Hide again'));
  }
  if (bar.children.length) row.append(bar);
  if (!open || now === 'party') return row;

  const left = heroes.filter((h) => !now.includes(h.id));
  const box = el('div', { class: 'reveal-choice', role: 'group', 'aria-label': `Who learns ${label}` });
  row.append(box);
  if (quick) {
    const along = whole ? 'It opens on their phones.' : alongWith(page, item, 'party', 'whoever you tell');
    if (along) box.append(el('p', { class: 'fine' }, along));
    box.append(el('div', { class: 'btnrow' },
      el('button', { type: 'button', class: 'act small', onClick: () => say('party') }, 'To everybody'),
      left.filter((h) => h.here).map((h) => el('button', { type: 'button', class: 'act ghost small',
        'aria-label': `Only to ${h.name}`, onClick: () => say([h.id]) }, h.name)),
      el('button', { type: 'button', class: 'act ghost small',
        onClick: () => act(() => (whole ? changePage(page, (n) => ({ ...n, tonight: false })) : changePart(page, item.id, { tonight: false })), `${key}:pin`) }, 'Not tonight')));
    return row;
  }
  // Those who are named on it and are not to be chosen any more stay named.
  const gone = (Array.isArray(item.who) ? item.who : []).filter((id) => !heroes.some((h) => h.id === id));
  const note = el('p', { class: 'fine', role: 'status' });
  const some = el('button', { type: 'button', class: 'act small', onClick: () => {
    if (!picked.size) { toast('Tick a hero first.', 'warn'); return; }
    say([...picked]);
  } });
  const later = el('button', { type: 'button', class: 'act ghost small', onClick: () => {
    if (!picked.size) { toast('Tick a hero first.', 'warn'); return; }
    act(async () => {
      const saved = await changePart(page, item.id, { who: [...picked],
        names: Object.fromEntries([...picked].map((id) => [id, heroName(id, item, campaign)])) });
      choosing.delete(key);
      return saved;
    }, `${key}:later`);
  } }, 'Choose now, reveal later');
  const verb = item.id === 'page' ? 'Show' : 'Reveal';
  const paint = () => {
    some.textContent = picked.size ? `${verb} to ${namesOf(item, campaign, [...picked])}` : `${verb} to the ticked heroes`;
    note.textContent = alongWith(page, item, picked.size ? [...picked] : 'party') || '';
  };
  const tick = (h) => {
    const input = el('input', { type: 'checkbox', checked: picked.has(h.id), 'data-keep': keep(`hero:${h.id}`),
      onChange: () => { if (input.checked) picked.add(h.id); else picked.delete(h.id); paint(); } });
    return el('label', { class: 'reveal-hero' }, input, h.name);
  };
  const there = left.filter((h) => h.here);
  const away = left.filter((h) => !h.here);
  box.append(...there.map(tick));
  if (away.length) {
    box.append(el('details', { class: 'more', 'data-keep': keep('away'), 'data-opened': String(away.some((h) => picked.has(h.id))),
      open: away.some((h) => picked.has(h.id)) },
    el('summary', {}, 'Heroes not at the table'), ...away.map(tick)));
  }
  if (gone.length) box.append(el('p', { class: 'fine' }, `Also for ${namesOf(item, campaign, gone)}.`));
  // A hidden page can be made ready for them. On an open one that is telling them.
  const mayWait = item.id !== 'page' && item.id !== 'picture' && shownTo(page) !== true && !now.length;
  box.append(note, el('div', { class: 'btnrow' },
    item.id === 'page' ? null : el('button', { type: 'button', class: 'act small', onClick: () => say('party') }, 'Reveal to everybody'),
    left.length ? some : null, left.length && mayWait ? later : null));
  paint();
  return row;
}

/* ------------------------------------------------------------------ */
/* ready to reveal                                                     */
/* ------------------------------------------------------------------ */

/**
 * What "Show it now" gives when nobody ticked anything: the picture and what
 * is not marked as the DM's own, or the one thing there is.
 */
export function wholeOf(page) {
  const things = [pictureItem(page), ...partsOf(page).filter((p) => p.text.trim())].filter(Boolean);
  return (things.length === 1 ? things : things.filter((x) => x.id === 'picture' || x.who !== 'dm')).map((x) => x.id);
}

let ready = [];            // pages with something for tonight, or that can be undone
let asked = 0;
let camp = null;
const turn = inTurn();
let listening = false;
const hosts = () => document.querySelectorAll('[data-ready]');
const waitsOn = (p) => p.tonight === true || partsOf(p).some((x) => x.tonight === true);
const undoing = (p) => [...undos.keys()].some((k) => k.startsWith(`${p.id}:`));

async function look(from = null) {
  const mine = asked += 1;
  let rows;
  try {
    rows = from ? (await from).filter(waitsOn) : db.pagesTonight ? await db.pagesTonight() : (await db.list('pages')).filter(waitsOn);
  } catch { return; }                                    // not read is not empty
  if (mine !== asked) return;
  // One just told to everybody is off the list on disk. Here its Undo is not over.
  const waits = ready.filter((p) => !rows.some((r) => r.id === p.id) && undoing(p));
  ready = [...rows, ...waits];
  repaint();
}

const repaint = () => hosts().forEach((host) => keeping(host, () => paint(host)));

function keepOne(page) {
  asked += 1;                                            // an older answer does not undo it
  ready = ready.some((p) => p.id === page.id) ? ready.map((p) => (p.id === page.id ? page : p)) : [...ready, page];
}

async function act(save, what) {
  const doing = turn(save, what);
  if (!doing) return;
  try { keepOne(await doing); } catch (err) { toast(err.message || String(err), 'bad'); await look(); }
  if (!turn.waiting()) repaint();
}

const HOW = 'In the World book, press "Ready for tonight" on a part of a page or on a handout. Then it is one tap away here and on Main.';

function paint(host) {
  const mine = ready.filter((p) => !p._error && (!camp || !p.campaignId || p.campaignId === camp.id));
  const items = mine.flatMap((page) => {
    const whole = pageItem(page);
    const parts = partsOf(page).filter((part) => undos.has(keyOf(page, part)) || (part.tonight === true && openTo(page, part) !== 'party'))
      .map((item) => ({ page, item }));
    return page.tonight === true || undos.has(keyOf(page, whole)) ? [{ page, item: whole, whole: wholeOf(page) }, ...parts] : parts;
  });
  const always = host.dataset.ready === 'always';
  host.hidden = !items.length && !always;
  if (host.hidden) { host.replaceChildren(); return; }
  if (!items.length) {
    host.replaceChildren(el('details', { class: 'desk-fold desk-empty', 'data-keep': 'ready:empty', 'data-opened': 'false' },
      el('summary', {}, 'Ready to reveal: nothing yet'), el('p', { class: 'muted fine' }, HOW)));
    return;
  }
  host.replaceChildren(el('div', { class: 'panel rivets' },
    el('span', { class: 'lvl' }, 'Ready to reveal'),
    el('ul', { class: 'ready-list' }, items.map(({ page, item, whole }) => {
      const now = whole ? [] : openTo(page, item);
      const words = whole ? [hasPicture(page) ? 'Handout with a picture.' : 'Handout.', ...partsOf(page).filter((p) => whole.includes(p.id)).map((p) => p.text)].join(' ') : item.text;
      return el('li', {},
        el('div', { class: 'ready-what' }, bookLink('pages', page.id, page.name || 'No name'),
          el('span', { class: 'ready-text' }, words.trim().replace(/\s+/g, ' ').slice(0, 140) || 'No text yet.')),
        now.length && !undos.has(keyOf(page, item))
          ? el('p', { class: 'fine' }, `Told so far: ${toWhom(item, camp, now)}.`) : null,
        revealRow(page, item, { campaign: camp, act, redraw: repaint, label: page.name || 'this', quick: true, whole,
          ready: () => (whole && !whole.length ? 'Nothing in it is marked for the players yet. Open it in the World book.' : null) }));
    }))));
}

/**
 * On arriving at a screen that has the list: read it, and keep it up to date.
 * `from` is allPages(), when the screen reads them for more than this.
 */
export function lookAtReady(from = null) {
  if (!listening) {
    listening = true;
    live.subscribe(['pages', 'table', 'characters'], ({ changes, gap }) => {
      if (!hosts().length) return;                       // read again on arriving
      if (gap || changes.some((c) => c.kind === 'pages')) look(); else repaint();
    });
  }
  return look(from);
}

/** The list. With `always` it says how to fill it when it is empty. */
export function readyList(campaign, { always = false } = {}) {
  camp = campaign;
  const host = el('div', { 'data-ready': always ? 'always' : '' });
  paint(host);
  return host;
}
