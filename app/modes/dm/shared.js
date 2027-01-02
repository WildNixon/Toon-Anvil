/**
 * Shared spine of the DM shell.
 *
 * The nine DM modes (Stage, Screen, Deck, Prep, World, World book, Story, Mechanics, Setup) are top-level modes
 * now - the DM's whole app, not tabs inside one. What they still share lives
 * here: the compendium data loaded once, the sources() bundle for derive(),
 * and the ctx factory the old lens system passed around - kept with the same
 * field names so the lens modules themselves did not change when the shell
 * split.
 */

import { derive } from '../../core/derive.js';
import { partyNow } from '../../core/party.js';
import { colourOf } from '../../core/session.js';
import { LINK, el, getState, sources, toast } from '../../core/store.js';
import { compendium, compendiumWithCustom, dataFile } from '../../core/db.js';
import { isWide, putBeside } from '../../ui/beside.js';
import { showSheet } from '../../ui/kit.js';
import { go, goTo } from '../../app.js';
export { goTo };

let monsters = [];
let glossary = [];
let magicItems = [];
let tables = null;

/** The stores that extend it. A DM screen that is open re-reads on these. */
export const DM_CUSTOM = ['custom-monsters', 'custom-items'];

/**
 * Load the DM's reference data. The books are read once and kept (db.js);
 * the DM's own monsters and items are asked for every time, so one accepted
 * in Setup is in the bestiary on the next screen and not the next reload.
 */
export async function dmData() {
  // Custom content is appended, so a DM's own monsters show up in the
  // bestiary, the encounter runner and the random tables alongside the SRD.
  [monsters, glossary, magicItems, tables] = await Promise.all([
    compendiumWithCustom('monsters'), compendium('glossary'),
    compendiumWithCustom('magic-items'), dmTables(),
  ]);
  return { monsters, glossary, magicItems, tables };
}

/** The random tables alone, for a screen that needs no monster. */
export const dmTables = () => dataFile('dm-tables.json', null);

/** The heroes as the charts want them: a name, a seat's colour, hit points. */
export function chartHeroes() {
  return partyNow(getState().characters).map((ch) => {
    const d = derive(ch, sources());
    return { id: ch.id, name: ch.name || 'Unnamed', colour: colourOf(ch.id) || undefined,
      hp: { current: d.hp.current, max: d.hp.max, temp: d.hp.temp || 0 } };
  });
}

/**
 * The context the lens modules were written against. `goToLens` now hops
 * top-level modes, so its three existing call sites work unchanged.
 */
export function makeCtx({ redraw }) {
  return {
    monsters, glossary, magicItems, tables,
    sources,
    redraw,
    goToLens: (id) => go(id === 'stage' ? 'dm-screen/combat' : `dm-${id}`),
  };
}

/* ------------------------------------------------------------------ */
/* the way to one thing on another screen                              */
/* ------------------------------------------------------------------ */

const wanted = new Map();      // screen -> what it was opened for

export function openAt(screen, what) {
  wanted.set(screen, what);
  goTo(screen);
}
/** What the screen was opened for, once. */
export function takeWanted(screen) {
  const was = wanted.get(screen) || null;
  wanted.delete(screen);
  return was;
}

/** Open Prep at the recap of the last night. */
export const openRecap = () => openAt('dm-prep', { recap: true });

/** Open one entry. `kind` is people, places, factions or pages. */
export const openInBook = (kind, id) => openAt('dm-book', { kind, id });
export const wantedInBook = () => takeWanted('dm-book');

/** Open World at one monster ('bestiary'), one rule ('reference'), a reward in words ('loot'), or a spell ('spells': `from` says what for, and
 *  'record' brings the `record` a reader of PDFs made, with what it is `missing`). */
export const openInWorld = (tab, { id, name, from, record, missing }) => openAt('dm-world', { tab, id, name, from, record, missing });
/** The heroes' packs, at one of them: to give, take and change. Read when it is asked for. */
export const openPack = (id = null) => import('./packdesk.js').then((m) => m.openPack(id), () => toast('That did not open. Check the connection, then try again.', 'bad'));
export const wantedInWorld = () => takeWanted('dm-world');

/** Open the Deck at one map, and at a pin on it. */
export const openOnDeck = (map, pin = null) => openAt('dm-deck', { map, pin });
export const wantedOnDeck = () => takeWanted('dm-deck');
/** Open a book of the shelf as an adventure, to be looked over. */
export const openAdventure = (book, name) => openAt('dm-deck', { adventure: { book, name } });

/** Open what a link names, or an entry of Find. A pin is "<map>/<pin>". */
export function openEntry(kind, id) {
  if (kind === 'maps') openOnDeck(...id.split('/'));
  else if (kind === 'heroes') import('./herodesk.js').then((m) => m.openHero(id), () => go('dm-screen/party'));
  else if (kind === 'monsters') openMonster(id);
  else openInBook(kind, id);
}

/** One stat block over whatever is on the screen. */
export async function openMonster(id) {
  try {
    const [{ statBlock }, all] = await Promise.all([import('./world.js'), compendiumWithCustom('monsters')]);
    // One of the DM's own whose id a book took is told by `shadowed`.
    const m = all.find((x) => x.id === id) || all.find((x) => x.shadowed === id);
    if (!m) { toast('That stat block is gone', 'warn'); return; }
    // Beside the fight where there is room for it, over the screen where there is not.
    if (isWide()) putBeside(m.name, statBlock(m)); else await showSheet(m.name, () => statBlock(m));
  } catch (err) { toast(err.message || String(err), 'bad'); }
}

/** Open the Story at one event, with what was written around it. */
export const openInStory = ({ id, ts, characterId }) => openAt('dm-story', { id, ts, characterId });
export const wantedInStory = () => takeWanted('dm-story');

/** Words that open an entry. */
export const bookLink = (kind, id, words, title = 'Open in the World book') => el('button', {
  type: 'button', class: 'book-link', title, onClick: () => openInBook(kind, id),
}, words);

/** A line with the names in it. What finds them is read only when there are any. */
export function named(text) {
  const node = el('span', {}, text.replace(LINK, '$1'));
  if (text.match(LINK)) import('../../ui/links.js').then((m) => m.linkedIn(node, text), () => {});
  return node;
}
