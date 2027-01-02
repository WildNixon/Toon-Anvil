/**
 * HOW THIS ADVENTURE STANDS - on the adventure's own page in the World book:
 * what was found in the book, what of it is in the campaign and works, and the
 * way to what is open. It counts and changes nothing. Looked for when it is
 * opened, for it reads every page of the adventure.
 */

import { el } from '../../core/store.js';
import { db } from '../../core/db.js';
import { foesOn, textsForLacking, tidyStands } from '../../core/adventure.js';
import { allPages, isShownPage } from '../../core/pages.js';
import { placesIn } from '../../core/place-map.js';
import { openGaps, scenesIn } from '../../core/screen.js';
import { stateOf } from '../../core/quests.js';
import { lackingOf } from './lacking-box.js';

const list = (x) => (Array.isArray(x) ? x : []);
const n = (count, one, many = `${one}s`) => `${count} ${count === 1 ? one : many}`;

/** The rows: [{ what, found, here, open, to }]. `found` is null for an adventure that came before this was counted. */
async function standingOf(root, campaign) {
  const [all, people, { texts, beasts }] = await Promise.all([allPages(), db.list('npcs'), textsForLacking(campaign, root)]);
  const pages = all.filter((p) => p.adventure === root.adventure && !p._error && !p.boxOf && p.id !== root.id);
  const story = pages.filter((p) => p.kind !== 'quest');
  const quests = pages.filter((p) => p.kind === 'quest');
  const found = root.found || {};
  const known = new Set(beasts.map((m) => m.id));
  const foes = story.map((p) => foesOn(p));
  const kinds = new Set(foes.flat().map((f) => f.id));
  const gone = [...kinds].filter((id) => !known.has(id)).length;
  const answered = new Set(tidyStands(root.stands).map((s) => s.name.toLowerCase()));
  const lacks = lackingOf(texts, beasts).filter((r) => !answered.has(r.name.toLowerCase())).length;
  const cast = people.filter((p) => p.adventure === root.adventure && !p._error);
  const places = placesIn(all.filter((p) => p.adventure === root.adventure));
  const drawn = places.filter((p) => p.page.run?.lay?.at).length;
  const { scenes } = scenesIn(all, root.id);
  const gaps = scenes.filter((p) => openGaps(p).length).length;
  const inRegion = list(campaign.regions).filter((r) => r.adventure === root.adventure).length;
  const fights = foes.filter((f) => f.some((x) => !x.named)).length;
  return [
    { what: 'Parts', found: found.parts, here: n(story.length, 'page'), open: gaps ? `${n(gaps, 'scene wants', 'scenes want')} something` : '', to: gaps ? 'gaps' : null },
    { what: 'Creatures', found: found.monsters, here: `${n(kinds.size - gone, 'kind')} with a stat block, ${n(fights, 'scene')} with a fight`, open: [lacks && `${lacks} without a stat block`, gone && `${gone} whose stat block is gone`].filter(Boolean).join(', '), to: lacks || gone ? 'lacks' : null },
    { what: 'People', found: found.people, here: `${n(cast.length, 'person', 'people')}, ${cast.filter((p) => p.shown !== false).length} shown`, open: cast.length ? '' : 'nobody yet', to: cast.length ? null : 'again' },
    { what: 'Maps', found: found.maps, here: `${n(places.length, 'whole place')} drawn from the words`, open: places.length - drawn ? `${n(places.length - drawn, 'place')} not put after the book's map` : '', to: places.length - drawn ? 'maps' : null },
    { what: 'Quests', found: found.quests, here: `${quests.length}, ${quests.filter((q) => stateOf(q) === 'done').length} done`, open: '', to: null },
    { what: 'Regions', found: found.regions, here: String(inRegion), open: '', to: null },
    { what: 'Shown to players', found: null, here: n(pages.filter(isShownPage).length, 'page'), open: '', to: null },
  ];
}

const WAYS = { gaps: 'See what is open', lacks: 'Look at them', again: 'Bring them in', maps: 'To the maps' };

/** The fold. `go(way)` leads to one of WAYS. */
export function standsFold(root, campaign, go) {
  const box = el('div', { 'data-stands': root.id });
  const draw = async () => {
    box.replaceChildren(el('p', { class: 'muted fine', role: 'status' }, 'Counting...'));
    try {
      const rows = await standingOf(await db.get('pages', root.id) || root, campaign);
      const counted = rows.some((r) => Number.isFinite(r.found));
      box.replaceChildren(el('table', { class: 'adv-stands' }, el('thead', {}, el('tr', {}, ['', counted && 'In the book', 'Here', 'Open'].filter((x) => x !== false).map((w) => el('th', { scope: 'col' }, w)))),
        el('tbody', {}, rows.map((r) => el('tr', { 'data-row': r.what }, el('th', { scope: 'row' }, r.what), counted ? el('td', {}, Number.isFinite(r.found) ? String(r.found) : '') : null, el('td', {}, r.here),
          el('td', {}, r.open || (r.to ? '' : el('span', { class: 'muted' }, 'nothing')), r.to ? el('button', { type: 'button', class: 'act ghost small', 'data-keep': `stands:${r.to}`, onClick: () => go(r.to) }, WAYS[r.to]) : null))))));
    } catch (err) { box.replaceChildren(el('p', { role: 'alert' }, err.message || String(err)), el('button', { type: 'button', class: 'act ghost small', onClick: draw }, 'Count again')); }
  };
  const fold = el('details', { class: 'desk-fold', 'data-keep': `adv-stands:${root.id}`, 'data-opened': 'false' }, el('summary', {}, 'How this adventure stands'), box);
  fold.addEventListener('toggle', () => { if (fold.open && !box.childElementCount) draw(); });
  return fold;
}
