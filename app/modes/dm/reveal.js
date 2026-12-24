/**
 * REVEAL, for the DM: the buttons under each part of a page in the World book,
 * and the short list on the Stage and the Deck of what is pinned for tonight.
 * What is saved, and who is told, is in core/reveal.js.
 *
 * Buttons and checkboxes only: the list stands on the Stage, where the first
 * number field is the damage field.
 */

import { el, keeping, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import * as live from '../../core/live.js';
import { changePart, partsOf, shownTo } from '../../core/pages.js';
import { tell, openTo, comesAlong, hideAgain, heroesFor, heroName, inWords } from '../../core/reveal.js';
import { bookLink } from './shared.js';

const UNDO_MS = 10000;
const keyOf = (page, part) => `${page.id}:${part.id}`;
const choosing = new Map();   // part -> the heroes ticked, while its choice is open
const undos = new Map();      // part -> { undo, told }, for ten seconds

const namesOf = (part, campaign, list) => inWords(list.map((id) => heroName(id, part, campaign)));
const toWhom = (part, campaign, who) => (who === 'party' ? 'Everybody' : namesOf(part, campaign, who));

/** What a reveal opens besides the part, said before it is done. */
function alongWith(page, part, who, them = who === 'party' ? 'the players' : 'them') {
  const more = comesAlong(page, part.id, who);
  if (!more.name && !more.parts.length) return null;
  const also = [more.name ? 'its name' : null, more.parts.length === 1 ? 'one more part that is for them'
    : more.parts.length ? `${more.parts.length} more parts that are for them` : null].filter(Boolean);
  return `${more.name ? `${shownTo(page).length ? 'Most players do not see this page.' : 'This page is hidden.'} Revealing opens it to ${them}: they also see ` : 'They also see '}${inWords(also)}.`;
}

/**
 * The row for one part. `host.act(save)` runs a save that resolves the page as
 * it is now, keeps it, says so when it fails, and draws again. `host.ready()`
 * may answer why it cannot be told yet. `quick` is the list on the Stage: each
 * name is a button, so that a reveal is two taps.
 */
export function revealRow(page, part, { campaign, act, redraw, label, ready = () => null, text = () => part.text, quick = false }) {
  const key = keyOf(page, part);
  const now = openTo(page, part);
  const heroes = heroesFor(campaign);
  const row = el('div', { class: 'reveal' });
  const keep = (what) => `reveal:${key}:${what}${quick ? ':list' : ''}`;

  const say = async (who) => {
    const why = ready() || (text().trim() ? null : 'Write something in it first.');
    if (why) { toast(why, 'warn'); return; }
    const names = Object.fromEntries(who === 'party' ? [] : who.map((id) => [id, heroName(id, part, campaign)]));
    await act(async () => {
      const done = await tell(page, part.id, who, names);
      choosing.delete(key);
      if (done.told.length) {
        const mine = { undo: done.undo, told: done.told };
        undos.set(key, mine);
        setTimeout(() => { if (undos.get(key) === mine) { undos.delete(key); redraw(); } }, UNDO_MS);
      }
      return done.page;
    });
  };

  const undo = undos.get(key);
  if (undo) {
    row.append(el('div', { class: 'strip reveal-done', role: 'status' },
      el('span', { class: 'grow' }, `${toWhom(part, campaign, undo.told)} can read this now.`),
      el('button', { type: 'button', class: 'act small', 'data-keep': keep('undo'), onClick: () => act(async () => {
        const back = await undo.undo(page);
        undos.delete(key);
        toast('Taken back. They may have seen it for a moment.', 'ok');
        return back;
      }) }, 'Undo')));
  }

  const open = choosing.has(key);
  const picked = choosing.get(key) || new Set();
  const flip = () => {
    if (open) choosing.delete(key);
    else choosing.set(key, new Set(Array.isArray(part.who) && !quick ? part.who.filter((id) => !now.includes(id)) : []));
    redraw();
  };
  const bar = el('div', { class: 'btnrow' });
  if (now !== 'party') {
    bar.append(el('button', { type: 'button', class: `act small${quick ? '' : ' ghost'}`, 'aria-expanded': String(open), 'data-keep': keep('open'),
      'aria-label': `Reveal ${label}`, onClick: flip }, 'Reveal'));
  }
  if (!quick && now !== 'party') {
    bar.append(el('button', { type: 'button', class: 'act ghost small', 'aria-pressed': String(part.tonight === true), 'data-keep': keep('pin'),
      'aria-label': `Ready for tonight: ${label}`, title: 'Puts it on the "Ready to reveal" list on the Stage and the Deck',
      onClick: () => act(() => changePart(page, part.id, { tonight: part.tonight !== true })) }, 'Ready for tonight'));
  }
  if (now.length && !undo) {
    bar.append(el('button', { type: 'button', class: 'act ghost small', 'data-keep': keep('hide'),
      'aria-label': `Hide ${label} again`, onClick: () => askToHide(page, part, { campaign, act }) }, 'Hide again'));
  }
  if (bar.children.length) row.append(bar);
  if (!open || now === 'party') return row;

  const left = heroes.filter((h) => !now.includes(h.id));
  const box = el('div', { class: 'reveal-choice', role: 'group', 'aria-label': `Who learns ${label}` });
  row.append(box);
  if (quick) {
    const along = alongWith(page, part, 'party', 'whoever you tell');
    if (along) box.append(el('p', { class: 'fine' }, along));
    box.append(el('div', { class: 'btnrow' },
      el('button', { type: 'button', class: 'act small', onClick: () => say('party') }, 'To everybody'),
      left.filter((h) => h.here).map((h) => el('button', { type: 'button', class: 'act ghost small',
        'aria-label': `Only to ${h.name}`, onClick: () => say([h.id]) }, h.name)),
      el('button', { type: 'button', class: 'act ghost small',
        onClick: () => act(() => changePart(page, part.id, { tonight: false })) }, 'Not tonight')));
    return row;
  }
  // Those who are named on it and are not to be chosen any more stay named.
  const gone = (Array.isArray(part.who) ? part.who : []).filter((id) => !heroes.some((h) => h.id === id));
  const note = el('p', { class: 'fine', role: 'status' });
  const some = el('button', { type: 'button', class: 'act small', onClick: () => {
    if (!picked.size) { toast('Tick a hero first.', 'warn'); return; }
    say([...picked]);
  } });
  const later = el('button', { type: 'button', class: 'act ghost small', onClick: () => {
    if (!picked.size) { toast('Tick a hero first.', 'warn'); return; }
    act(async () => {
      const saved = await changePart(page, part.id, { who: [...picked],
        names: Object.fromEntries([...picked].map((id) => [id, heroName(id, part, campaign)])) });
      choosing.delete(key);
      return saved;
    });
  } }, 'Choose now, reveal later');
  const paint = () => {
    some.textContent = picked.size ? `Reveal to ${namesOf(part, campaign, [...picked])}` : 'Reveal to the ticked heroes';
    note.textContent = alongWith(page, part, picked.size ? [...picked] : 'party') || '';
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
  if (gone.length) box.append(el('p', { class: 'fine' }, `Also for ${namesOf(part, campaign, gone)}.`));
  // A hidden page can be made ready for them. On an open one that is telling them.
  const opensNow = shownTo(page) === true;
  box.append(note, el('div', { class: 'btnrow' },
    el('button', { type: 'button', class: 'act small', onClick: () => say('party') }, 'Reveal to everybody'),
    left.length ? some : null, left.length && !opensNow && !now.length ? later : null));
  paint();
  return row;
}

/** The honest question before it is hidden. Resolves false when they stay. */
export async function askToHide(page, part, { campaign, act }) {
  const now = openTo(page, part);
  const who = now === 'party' ? 'The players' : namesOf(part, campaign, now);
  if (!window.confirm(`Hide this again?\n\nIt goes from their phones and from their Story. ${who} may have read it already.${
    shownTo(page) === true ? ' The name of the page stays where they can see it.' : ''}`)) return false;
  undos.delete(keyOf(page, part));
  await act(() => hideAgain(page, part.id));
  return true;
}

/** Tell them from the World book's own choice of readers: the same save, line and undo. */
export async function tellFrom(page, part, who, { act, redraw }) {
  await act(async () => {
    const done = await tell(page, part.id, who);
    const mine = { undo: done.undo, told: done.told };
    if (done.told.length) {
      undos.set(keyOf(page, part), mine);
      setTimeout(() => { if (undos.get(keyOf(page, part)) === mine) { undos.delete(keyOf(page, part)); redraw(); } }, UNDO_MS);
    }
    return done.page;
  });
}

/* ------------------------------------------------------------------ */
/* ready to reveal                                                     */
/* ------------------------------------------------------------------ */

let ready = [];            // pages with a part for tonight, or one that can be undone
let asked = 0;
let camp = null;
let busy = false;
let listening = false;
const hosts = () => document.querySelectorAll('[data-ready]');

async function look() {
  const mine = asked += 1;
  let rows;
  try {
    rows = db.pagesTonight ? await db.pagesTonight()
      : (await db.list('pages')).filter((p) => partsOf(p).some((x) => x.tonight === true));
  } catch { return; }                                    // not read is not empty
  if (mine !== asked) return;
  // One just told to everybody is off the list on disk. Here its Undo is not over.
  const waits = ready.filter((p) => !rows.some((r) => r.id === p.id) && partsOf(p).some((x) => undos.has(keyOf(p, x))));
  ready = [...rows, ...waits];
  repaint();
}

const repaint = () => hosts().forEach((host) => keeping(host, () => paint(host)));

function keepOne(page) {
  asked += 1;                                            // an older answer does not undo it
  ready = ready.some((p) => p.id === page.id) ? ready.map((p) => (p.id === page.id ? page : p)) : [...ready, page];
}

async function act(save) {
  if (busy) return;
  busy = true;
  try { keepOne(await save()); } catch (err) { toast(err.message || String(err), 'bad'); await look(); }
  busy = false;
  repaint();
}

function paint(host) {
  const mine = ready.filter((p) => !camp || p.campaignId === camp.id);
  const items = mine.flatMap((page) => partsOf(page)
    .filter((part) => undos.has(keyOf(page, part)) || (part.tonight === true && openTo(page, part) !== 'party'))
    .map((part) => ({ page, part })));
  host.hidden = !items.length && host.dataset.ready !== 'always';
  if (host.hidden) { host.replaceChildren(); return; }
  host.replaceChildren(el('div', { class: 'panel rivets' },
    el('span', { class: 'lvl' }, 'Ready to reveal'),
    items.length ? el('ul', { class: 'ready-list' }, items.map(({ page, part }) => {
      const now = openTo(page, part);
      return el('li', {},
        el('div', { class: 'ready-what' }, bookLink('pages', page.id, page.name || 'No name'),
          el('span', { class: 'ready-text' }, part.text.trim().replace(/\s+/g, ' ').slice(0, 140) || 'No text yet.')),
        now.length && !undos.has(keyOf(page, part))
          ? el('p', { class: 'fine' }, `Told so far: ${toWhom(part, camp, now)}.`) : null,
        revealRow(page, part, { campaign: camp, act, redraw: repaint, label: page.name || 'this', quick: true }));
    })) : el('p', { class: 'muted fine' },
      'Nothing is waiting. In the World book, press "Ready for tonight" on a part of a page, and it is one tap away here and on the Stage.')));
}

/** On arriving at a screen that has the list: read it, and keep it up to date. */
export function lookAtReady() {
  if (!listening) {
    listening = true;
    live.subscribe(['pages', 'table', 'characters'], ({ changes, gap }) => {
      if (!hosts().length) return;                       // read again on arriving
      if (gap || changes.some((c) => c.kind === 'pages')) look(); else repaint();
    });
  }
  look();
}

/** The list. With `always` it says how to fill it when it is empty. */
export function readyList(campaign, { always = false } = {}) {
  camp = campaign;
  const host = el('div', { 'data-ready': always ? 'always' : '' });
  paint(host);
  return host;
}
