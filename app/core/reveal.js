/**
 * REVEAL - telling a part of a page to everybody, or to some heroes.
 *
 * Who may read a part is on the page (core/pages.js) and the server obeys it.
 * To tell somebody is one save of that page, so that nobody ever sees half of
 * it, and then a line in the Story for whoever was told. The line is worth
 * what the page says: taken back, it is gone too (notes_standing in
 * tools/table.py), and no other player is sent it, or told that it is there.
 */

import { getState } from './store.js';
import { logAfter } from './events.js';
import { changePage, partsOf, shownTo } from './pages.js';
import * as session from './session.js';

const ids = (who) => (Array.isArray(who) ? who : []);
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const CHANGED = 'Another screen changed this since. "Hide again" still works.';

/** Who can read a part now: 'party', the heroes it is open to, or []. */
export function openTo(page, part) {
  const shown = shownTo(page);
  if (shown === true) return part.who === 'party' ? 'party' : ids(part.who);
  return part.who === 'party' ? shown : shown.filter((id) => ids(part.who).includes(id));
}

const adds = (had, more) => (had === 'party' ? [] : more === 'party' ? 'party' : more.filter((id) => !had.includes(id)));

/** The page as it is once `who` ('party' or heroes) have been told. */
function opened(page, partId, who, names) {
  const next = structuredClone(page);
  const part = next.parts.find((p) => p?.id === partId);
  if (who === 'party') {
    part.who = 'party';
    part.tonight = false;
    delete part.names;
    next.shown = true;
    return next;
  }
  if (part.who !== 'party') {
    part.who = [...new Set([...ids(part.who), ...who])];
    part.names = { ...part.names, ...names };
  }
  const shown = shownTo(page);
  if (shown !== true) next.shown = [...new Set([...shown, ...who])];
  return next;
}

/**
 * What else a reveal opens: { name: is the page's name new to them, parts: the
 * other parts they could not read until now }.
 */
export function comesAlong(page, partId, who) {
  const next = opened(page, partId, who, {});
  const shown = shownTo(page);
  return {
    name: shown !== true && (who === 'party' || who.some((id) => !shown.includes(id))),
    parts: partsOf(next).filter((p) => p.id !== partId && p.text.trim()
      && adds(openTo(page, p), openTo(next, p)).length),
  };
}

const mustHave = (page, partId) => {
  const part = partsOf(page).find((p) => p.id === partId);
  if (!part) throw new Error('That was removed on another screen.');
  return part;
};

/**
 * Tell it. Resolves { page, told, undo }: the page as saved, who learned it
 * just now ('party' or heroes), and the way back.
 */
export async function tell(page, partId, who, names = {}) {
  let was = null;
  let told = [];
  const saved = await changePage(page, (now) => {
    const part = mustHave(now, partId);
    was = { shown: now.shown, part: structuredClone(part) };
    const next = opened(now, partId, who, names);
    told = adds(openTo(now, part), openTo(next, mustHave(next, partId)));
    return next;
  });
  if (told.length) {
    await logAfter('note_shown', { pageId: saved.id, partId, name: saved.name || '', names },
      { for: told, characterId: null, campaignId: saved.campaignId || undefined });
  }
  const left = { shown: saved.shown, who: mustHave(saved, partId).who };
  return { page: saved, told, undo: (from) => changePage(from, (now) => {
    const part = mustHave(now, partId);
    if (!same(part.who, left.who) || !same(now.shown, left.shown)) throw new Error(CHANGED);
    const { text } = part;                     // written on since, that stays
    return { ...now, shown: was.shown, parts: now.parts.map((p) => (p?.id === partId ? { ...was.part, text } : p)) };
  }) };
}

/**
 * Hide a part from everybody again. A page that was there for some heroes
 * only is gone for each who has nothing left on it.
 */
export const hideAgain = (page, partId) => changePage(page, (now) => {
  mustHave(now, partId);
  const parts = now.parts.map((p) => {
    if (p?.id !== partId) return p;
    const { names, ...rest } = p;
    return { ...rest, who: 'dm' };
  });
  if (shownTo(now) === true) return { ...now, parts };
  const left = shownTo(now).filter((id) => partsOf({ parts }).some((p) => p.who === 'party' || ids(p.who).includes(id)));
  return { ...now, parts, shown: left.length ? left : false };
});

/* ------------------------------------------------------------------ */
/* the heroes, by name                                                 */
/* ------------------------------------------------------------------ */

/**
 * The heroes to choose from: { id, name, here }. This campaign's, and those
 * without one, which is most of them. `here` are the ones somebody plays now.
 */
export function heroesFor(campaign) {
  const played = new Set((session.isOpen() ? session.current()?.profiles || [] : [])
    .filter((p) => p.role === 'player').flatMap((p) => p.characterIds || []));
  return (getState().characters || [])
    .filter((c) => played.has(c.id) || !c.campaignId || !campaign || c.campaignId === campaign.id)
    .map((c) => ({ id: c.id, name: c.name || 'Unnamed', here: !played.size || played.has(c.id) }))
    .sort((a, b) => b.here - a.here);
}

/** A hero who left is still named: by the name written down when they were told. */
export function heroName(id, part = null, campaign = null) {
  const hero = (getState().characters || []).find((c) => c.id === id);
  if (hero && (!campaign || !hero.campaignId || hero.campaignId === campaign.id)) return hero.name || 'Unnamed';
  const name = hero?.name || part?.names?.[id];
  return name ? `${name} (left the campaign)` : 'a hero who is gone';
}

export const inWords = (list) => (list.length < 2 ? list.join('')
  : `${list.slice(0, -1).join(', ')} and ${list.at(-1)}`);
