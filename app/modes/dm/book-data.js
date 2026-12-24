/**
 * What the World book reads and writes, apart from how it is drawn.
 *
 * LORE is behind four functions here - loreOf, addLore, changeLore and
 * removeLore - and nothing else in the app touches campaign.lore. It moves to
 * records of its own later, and only this file has to know.
 */

import { changeCampaign } from '../../core/campaign.js';
import { changeRecord } from '../../core/db.js';

/**
 * How much of a book's section is kept when it is filed as a place, a faction
 * or a person. About seven printed pages, so a whole section is kept as good
 * as always. There is a limit at all because every tap on a clock sends the
 * campaign record, and every new person the whole list of people: a chapter
 * filed by mistake must not travel with each of them. Lore is never cut.
 */
export const MOST_KEPT = 20000;

/** The text as it will be kept, cut between two words, and whether it was. */
export function keepText(text) {
  const all = String(text || '');
  if (all.length <= MOST_KEPT) return { text: all, cut: false };
  const room = all.slice(0, MOST_KEPT);
  const at = room.search(/\s\S*$/);
  return { text: room.slice(0, at > MOST_KEPT - 200 ? at : MOST_KEPT), cut: true };
}

const GONE = 'That was removed on another screen.';
/** The one with that id, or a sentence for the person who was changing it. */
export function mustFind(list, id) {
  const it = (list || []).find((x) => x?.id === id);
  if (!it) throw new Error(GONE);
  return it;
}

/* ------------------------------------------------------------------ */
/* lore                                                                */
/* ------------------------------------------------------------------ */

const isEntry = (e) => Boolean(e) && typeof e === 'object' && !Array.isArray(e);

function shortHash(s) {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i += 1) h = Math.imul(h ^ s.charCodeAt(i), 0x01000193);
  return (h >>> 0).toString(36);
}

/**
 * Entries were kept without ids until 3.0.1. Each gets one worked out from its
 * own words, so two screens looking at the same old list call an entry by the
 * same id before either has saved anything. Anything unknown stays as it is.
 */
export function withIds(lore) {
  const list = Array.isArray(lore) ? lore : [];
  const taken = new Set(list.filter(isEntry).map((e) => e.id).filter(Boolean));
  return list.map((e) => {
    if (!isEntry(e) || e.id) return e;
    const text = String(e.text || '');
    const base = `lore-${shortHash(`${e.title}\n${text.length}\n${text.slice(0, 400)}`)}`;
    let id = base;
    for (let n = 2; taken.has(id); n += 1) id = `${base}-${n}`;
    taken.add(id);
    return { ...e, id };
  });
}

/** Every lore entry of a campaign: { id, title, text, source }. */
export const loreOf = (campaign) => withIds(campaign?.lore).filter(isEntry);

/** Adds one. Resolves { campaign, id }. */
export async function addLore(campaign, { title, text = '', source = 'dm' }) {
  const id = `lore-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
  const saved = await changeCampaign(campaign, (c) => {
    c.lore = [...withIds(c.lore), { id, title, text, source }];
  });
  return { campaign: saved, id };
}

/** Changes the fields named in `patch`. Resolves the campaign as saved. */
export const changeLore = (campaign, id, patch) => changeCampaign(campaign, (c) => {
  c.lore = withIds(c.lore);
  Object.assign(mustFind(c.lore, id), patch);
});

export const removeLore = (campaign, id) => changeCampaign(campaign, (c) => {
  c.lore = withIds(c.lore).filter((e) => e?.id !== id);
});

/* ------------------------------------------------------------------ */
/* people                                                              */
/* ------------------------------------------------------------------ */

/** Missing means visible: people saved by 3.0.0 stay as they were. */
export const isShown = (person) => person?.shown !== false;

/** This campaign's people, and those who never said which campaign is theirs. */
export const peopleOf = (people, campaign) => people
  .filter((p) => !campaign || !p.campaignId || p.campaignId === campaign.id);

// SWAP: core/campaign.js gets setShown(person, bool) from the "privacy" work.
// When it is there, delete these two lines and re-export that one.
export const setShown = (person, shown) => changeRecord('npcs', person,
  (n) => ({ ...n, shown }));

/**
 * One of somebody's notes, found by what it said when it was opened and not
 * only by its place: another screen may have added or removed one. If that
 * screen changed this very note, both wordings are kept.
 */
export const changeNote = (person, at, was, text) => changeRecord('npcs', person, (n) => {
  const notes = [...(n.notes || [])];
  const i = notes[at] === was ? at : notes.indexOf(was);
  if (i < 0) { if (text && !notes.includes(text)) notes.push(text); } else if (text) notes[i] = text; else notes.splice(i, 1);
  return { ...n, notes };
});

export const addNote = (person, text) => changeRecord('npcs', person,
  (n) => ({ ...n, notes: [...(n.notes || []), text] }));
