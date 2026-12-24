/**
 * REVEAL - telling something on a page to everybody, or to some heroes.
 *
 * There is one way to do it, tell(), whatever the button says: "Reveal" puts
 * it in the players' notes with a quiet word on the phone, "Show it now" also
 * opens it there. What is told is a list of things on one page: the ids of
 * parts, 'picture' for its picture, and 'page' for the page itself, which is
 * how a quest is shown.
 *
 * Who may read each is on the page (core/pages.js) and the server obeys it. To
 * tell somebody is one save of that page, so that nobody ever sees half of it,
 * and then one line in the Story for whoever was told. The line is worth what
 * the page says: taken back, it is gone too (notes_standing in
 * tools/table.py), and no other player is sent it, or told that it is there.
 */

import { getState, toast } from './store.js';
import { log } from './events.js';
import { changePage, hasPicture, newId, partsOf, shownTo } from './pages.js';
import * as session from './session.js';

const ids = (who) => (Array.isArray(who) ? who : []);
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const CHANGED = 'Another screen changed this since. "Hide again" still works.';

/** The picture as a thing with readers, like a part, or null. */
export const pictureItem = (page) => (hasPicture(page)
  ? { id: 'picture', who: page.pictureWho || 'dm', text: '' } : null);
/** Everything on a page that has readers of its own. */
const itemsOf = (page) => [pictureItem(page), ...partsOf(page)].filter(Boolean);
/** The page as a thing to tell: a quest is shown by it. */
export const pageItem = (page) => ({ id: 'page', text: page.name || 'No name',
  who: shownTo(page) === true ? 'party' : shownTo(page).length ? shownTo(page) : 'dm', names: page.names });

/** Who can read a part, the picture or the page now: 'party', the heroes, or []. */
export function openTo(page, item) {
  const shown = shownTo(page);
  if (item.id === 'page') return shown === true ? 'party' : shown;
  if (shown === true) return item.who === 'party' ? 'party' : ids(item.who);
  return item.who === 'party' ? shown : shown.filter((id) => ids(item.who).includes(id));
}

const adds = (had, more) => (had === 'party' ? [] : more === 'party' ? 'party' : more.filter((id) => !had.includes(id)));
const wider = (was, who) => (was === 'party' || who === 'party' ? 'party' : [...new Set([...ids(was), ...who])]);
const orNobody = (who) => (who.length ? who : 'dm');

/**
 * The page once `who` ('party' or heroes) have been told `what`. With `only`,
 * nothing else on it opens to them: a part that was marked for the party while
 * the page was hidden stays with those who read it already.
 */
function opened(page, what, who, { names = {}, only = false } = {}) {
  const next = structuredClone(page);
  const shown = shownTo(page);
  const readers = (item) => {
    if (what.includes(item.id)) return wider(only && shown !== true ? openTo(page, item) : item.who, who);
    return only && shown !== true ? orNobody(openTo(page, item)) : item.who;
  };
  for (const part of partsOf(next)) {
    part.who = readers(part);
    if (!what.includes(part.id)) continue;
    if (part.who === 'party') { part.tonight = false; delete part.names; } else part.names = { ...part.names, ...names };
  }
  if (hasPicture(page)) next.pictureWho = readers(pictureItem(page));
  next.shown = shown === true || who === 'party' ? true : [...new Set([...shown, ...who])];
  if (who === 'party') { if (next.tonight) next.tonight = false; } else if (Object.keys(names).length) next.names = { ...page.names, ...names };
  return next;
}

/**
 * What else a reveal opens: { name: is the page's name new to them, parts: the
 * other things on it they could not read until now }.
 */
export function comesAlong(page, what, who) {
  const next = opened(page, what, who);
  return {
    name: !what.includes('page') && adds(openTo(page, pageItem(page)), openTo(next, pageItem(next))).length > 0,
    parts: itemsOf(next).filter((x) => !what.includes(x.id) && (x.id === 'picture' || x.text.trim())
      && adds(openTo(page, x.id === 'picture' ? pictureItem(page) : partsOf(page).find((p) => p.id === x.id)), openTo(next, x)).length),
  };
}

const itemOf = (page, id) => {
  const item = id === 'page' ? pageItem(page) : itemsOf(page).find((x) => x.id === id);
  if (!item) throw new Error('That was removed on another screen.');
  return item;
};

/** What a reveal writes, to see whether another screen has changed it since. */
const stand = (page) => [page.shown, page.pictureWho, page.given?.id, partsOf(page).map((p) => [p.id, p.who])];

/**
 * Tell `what` to `who`. With `now` it opens on their phones by itself, and
 * nothing that was not named comes along. Resolves { page, told, undo }: the
 * page as saved, who learned something just now ('party' or heroes), and the
 * way back.
 */
export async function tell(page, what, who, { names = {}, now: atOnce = false } = {}) {
  let was = null;
  let told = [];
  const saved = await changePage(page, (now) => {
    was = structuredClone(now);
    const next = opened(now, what, who, { names, only: atOnce });
    const each = what.map((id) => adds(openTo(now, itemOf(now, id)), openTo(next, itemOf(next, id))));
    told = each.includes('party') ? 'party' : [...new Set(each.flat())];
    if (atOnce) next.given = { id: newId('gv'), at: new Date().toISOString(), who };
    return next;
  });
  if (told.length) {
    // They have it, whatever becomes of the line, and the way back is still there.
    await log('note_shown', { pageId: saved.id, what, name: saved.name || '', names },
      { for: told, characterId: null, campaignId: saved.campaignId || undefined })
      .catch(() => toast('They have it now, but the line in the Story was not written.', 'warn'));
  }
  const left = stand(saved);
  return { page: saved, told, undo: (from) => changePage(from, (now) => {
    if (!same(stand(now), left)) throw new Error(CHANGED);
    const before = new Map(partsOf(was).map((p) => [p.id, p]));
    const back = { ...now, shown: was.shown ?? false,
      // What was written on since stays.
      parts: now.parts.map((p) => (before.has(p?.id) ? { ...before.get(p.id), text: p.text } : p)) };
    for (const key of ['pictureWho', 'given', 'tonight', 'names']) {
      if (key === 'given' && was.given) back.given = { ...was.given, back: true };   // shown then, and not now
      else if (was[key] !== undefined) back[key] = was[key]; else if (key in back) back[key] = key === 'pictureWho' ? 'dm' : null;
    }
    return back;
  }) };
}

/**
 * Hide it from everybody again: one part, or with 'page' all of it, which also
 * closes it where it is open. A page that was there for some heroes only is
 * gone for each who has nothing left on it. A quest is more than its texts, and
 * stays until it is hidden itself.
 */
export const hideAgain = (page, id) => changePage(page, (now) => {
  itemOf(now, id);
  if (id === 'page') return { ...now, shown: false, ...(now.given ? { given: null } : {}) };
  const next = { ...now, parts: (now.parts || []).map((p) => {
    if (p?.id !== id) return p;
    const { names, ...rest } = p;
    return { ...rest, who: 'dm' };
  }) };
  if (id === 'picture') next.pictureWho = 'dm';
  if (shownTo(now) === true || now.kind === 'quest') return next;
  const left = shownTo(now).filter((hero) => itemsOf(next).some((x) => x.who === 'party' || ids(x.who).includes(hero)));
  return { ...next, shown: left.length ? left : false };
});

/**
 * The page as another kind. A handout is there only for whoever can read
 * something in it, and any other page by its name: what was a letter to Ann
 * must not put its name on every phone.
 */
export function asKind(page, kind) {
  if (page.kind !== 'handout' || kind === 'handout') return { kind };
  const readers = itemsOf(page).filter((x) => x.id === 'picture' || x.text.trim()).map((x) => x.who);
  if (readers.includes('party')) return { kind };
  const all = [...new Set(readers.flatMap(ids))];
  // Shown to some heroes, it is there for those of them it says something to.
  const some = shownTo(page) === true ? all : shownTo(page).filter((hero) => all.includes(hero));
  if (same(some, shownTo(page))) return { kind };
  return { kind, shown: some.length ? some : false };
}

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
    .filter((c) => !c._error && (played.has(c.id) || !c.campaignId || !campaign || c.campaignId === campaign.id))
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
