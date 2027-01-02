/**
 * The frame of the Campaign tab: which of its three heights is open, the way
 * back up, and what of it is unfolded. The rules of it are in core/heights.js.
 *
 * What is open is remembered on this device: the height and the place for each
 * campaign, and the parts that are unfolded for all of them. So a look at the
 * tab in the middle of a fight does not lose where the DM was.
 */

import { el, getState, setState } from '../../core/store.js';
import { HEIGHTS, heightPath, readHeight, regionOf, regionsOf, standAt } from '../../core/heights.js';
import { go } from '../../app.js';

const TAB = 'dm-screen/campaign';
const KEY = 'toonanvil.heights';
const kept = (() => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } })();
const was = kept.at && typeof kept.at === 'object' ? kept.at : {};
const open = new Set(Array.isArray(kept.open) ? kept.open : []);
/** The parts of the world behind a button of their own. One at a time: all of them open were twelve windows long. */
const ROOMS = ['quests', 'moves', 'calendar', 'maps', 'studio', 'charts', 'house', 'books', 'campaigns'];
// More than one may be remembered from before that.
let together = kept.all === true;      // the DM wants the whole world on one page
if (!together) [...open].filter((k) => ROOMS.includes(k)).slice(0, -1).forEach((k) => open.delete(k));
const remember = () => { try { localStorage.setItem(KEY, JSON.stringify({ at: was, open: [...open], all: together })); } catch { /* it opens as if for the first time */ } };

// The address as this tab last wrote it, and for which campaign. When another
// campaign is opened it still stands there, and says nothing about that one.
let wrote = { campaign: null, deep: null };

/** The height it stands at: { h, id }, for the screen as it stands (stand() in screen-mode.js). */
export function heightNow(campaign, S) {
  if (!campaign) return { h: 'world', id: null };
  const { deep } = getState();
  const others = deep && deep === wrote.deep && wrote.campaign !== campaign.id;
  return standAt({ said: others ? null : readHeight(deep), was: was[campaign.id], campaign, pages: S.pages, scene: S.onStage, first: S.scene?.id });
}

/** It is on the screen: kept, and said in the address. */
export function settle(at, { campaign, scene }) {
  if (!campaign) return;
  const before = was[campaign.id];
  const now = { ...before, h: at.h, scene: scene || null, ...(at.h !== 'world' && at.id ? { [at.h]: at.id } : {}) };
  if (JSON.stringify(now) !== JSON.stringify(before)) { was[campaign.id] = now; remember(); }
  const deep = heightPath(at);
  wrote = { campaign: campaign.id, deep };
  // Said already: then go() is writing the address, as a line of its own that Back goes over.
  if (getState().part !== 'campaign' || getState().deep === deep) return;
  // In place of the line in the history: nobody went anywhere.
  history.replaceState(history.state, '', `#${TAB}/${deep}`);
  setState({ deep });
}

export const goHeight = (h, id = null) => go(`${TAB}/${heightPath({ h, id })}`);

/** To the world itself: its clocks and regions, and not the part of it that was left open. */
export function toWorld() {
  if (!together) { ROOMS.forEach((r) => open.delete(r)); remember(); }
  wrote = { campaign: null, deep: null };      // the same address may have been said of another campaign
  goHeight('world');
}

/** The three buttons, and the way down to here: The world > Salt March > The Bell Tower. */
export function heightsBar(at, { campaign, pages, scenes }) {
  const page = at.h === 'place' ? pages.find((p) => p.id === at.id) : null;
  const region = at.h === 'region' ? regionsOf(campaign).find((r) => r.id === at.id) : page && regionOf(campaign, page, scenes);
  const way = [['world', null, 'The world'], region && ['region', region.id, region.name || 'No name'], page && ['place', page.id, page.name || 'No name']].filter(Boolean);
  return el('div', { class: 'heights' },
    el('div', { class: 'seg heights-pick', role: 'group', 'aria-label': 'How near you look' }, HEIGHTS.map(([h, words]) => el('button', {
      type: 'button', 'aria-pressed': String(h === at.h), 'data-keep': `height:${h}`, onClick: () => { if (h !== at.h) goHeight(h); } }, words))),
    way.length > 1 ? el('nav', { class: 'heights-way', 'aria-label': 'Where you are' }, way.flatMap(([h, id, name], i) => (i === way.length - 1
      ? [el('span', { 'aria-current': 'page' }, name)]
      : [el('button', { type: 'button', class: 'book-link', 'data-keep': `way:${h}`, onClick: () => goHeight(h, id) }, name), el('span', { 'aria-hidden': 'true' }, '>')]))) : null);
}

/* ---- what is unfolded ---- */

export const isOpen = (key) => open.has(key);
/** What is open is the work, and the world itself is a press away. The list of campaigns belongs to the books. */
export const roomOpen = () => !together && ROOMS.some((r) => open.has(r));
export function setOpen(key, yes) {
  if (yes && !together && ROOMS.includes(key)) ROOMS.forEach((r) => { if (!(key === 'campaigns' && r === 'books')) open.delete(r); });
  if (yes) open.add(key); else open.delete(key);
  if (!yes && !together && key === 'books') open.delete('campaigns');
  remember();
}
export const allTogether = () => together;
/** One part at a time, or all of them under each other. */
export const wayButton = (redraw) => el('button', { type: 'button', class: 'act ghost small', 'aria-pressed': String(together), 'data-keep': 'open:all', onClick: () => {
  together = !together;
  if (!together) { const last = ROOMS.findLast((r) => open.has(r)); ROOMS.forEach((r) => { if (r !== last) open.delete(r); }); }
  remember();
  redraw();
} }, 'All on one page');

/** All that is unfolded, as one word: another word is another set of parts. */
export const allOpen = () => [...open].sort().join(' ');

/** A button that unfolds a part of the tab. `redraw` draws it. */
export const unfold = (key, words, redraw, { small = false, name = null } = {}) => el('button', {
  type: 'button', class: `act ghost small${small ? ' heights-more' : ''}`, 'aria-expanded': String(isOpen(key)), 'aria-label': name, 'data-keep': `open:${key}`,
  onClick: () => { setOpen(key, !isOpen(key)); redraw(); } }, words);
