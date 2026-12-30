/**
 * THE THREE HEIGHTS of the Campaign tab: the world, a region, a place.
 *
 * Which one is open is in the address, so a link and the browser's Back lead to
 * it: "dm-screen/campaign/region/<id>". Pure: modes/dm/heights.js remembers and
 * draws, and what stands at each height is in deck.js, region.js and
 * screen-campaign.js.
 *
 * Nothing here is new knowledge about the world but one field: a region's
 * `heldBy`, the id of the faction that holds it. It is the DM's, because it
 * names factions nobody has met, and tools/table.py takes it out for players.
 * A place is a page. It lies in the region its `regionId` names, or in the one
 * its chapter does.
 */

import { LINK } from './store.js';
import { PACE, bare, chapterOf, milesIn, sceneOf } from './screen.js';
import { tiesOf } from './ties.js';

export const HEIGHTS = [['world', 'The world'], ['region', 'A region'], ['place', 'A place']];

/** What the end of an address says: { h, id }, or null when it says none of them. */
export function readHeight(deep) {
  const [h, ...rest] = String(deep || '').split('/');
  if (!HEIGHTS.some(([id]) => id === h)) return null;
  let id = rest.join('/');
  try { id = decodeURIComponent(id); } catch { /* as it was typed */ }
  return { h, id: h === 'world' ? null : id || null };
}
export const heightPath = ({ h, id }) => (h === 'world' || !id ? h : `${h}/${encodeURIComponent(id)}`);

const list = (v) => (Array.isArray(v) ? v : []).filter((x) => x && typeof x === 'object');
export const regionsOf = (campaign) => list(campaign?.regions).filter((r) => r.id);

/** May this page be a place? A quest, a day and a handout are not somewhere. */
export const isPlace = (page) => Boolean(page && !page._error && !page.boxOf && ['lore', 'place'].includes(page.kind));

/**
 * The height to stand at: { h, id }. `said` is what the address says, `was` what
 * was open the last time in this campaign: { h, region, place, scene }.
 *
 * With neither it is the one that fits: the place of the scene that is on, else
 * the world. So it is too when another scene has come on since. Where no scene
 * was chosen yet, a place is `first`: the one the other tabs show then.
 */
export function standAt({ said = null, was = null, campaign = null, pages = [], scene = null, first = null } = {}) {
  const region = (id) => regionsOf(campaign).some((r) => r.id === id) && id;
  const place = (id) => pages.some((p) => p.id === id && isPlace(p)) && id;
  const same = was && (was.scene || null) === (scene || null);
  const h = said?.h || (same && HEIGHTS.some(([id]) => id === was.h) ? was.h : scene ? 'place' : 'world');
  if (h === 'world') return { h, id: null };
  if (h === 'region') return { h, id: region(said?.id) || region(was?.region) || region(campaign?.currentRegionId) || regionsOf(campaign)[0]?.id || null };
  return { h, id: place(said?.id) || (same && place(was.place)) || place(scene) || place(was?.place) || place(first) || null };
}

/** The region a place lies in, by its own word or its chapter's, or null. */
export function regionOf(campaign, page, scenes = []) {
  const id = page?.regionId || chapterOf(scenes, page?.id)?.regionId;
  return regionsOf(campaign).find((r) => r.id === id) || null;
}

/** The places of a region: the pages that say so themselves, by name. A chapter stands for its scenes. */
export const placesIn = (regionId, pages) => pages.filter((p) => p.regionId === regionId && isPlace(p))
  .sort((a, b) => (a.order ?? 0) - (b.order ?? 0) || String(a.name || '').localeCompare(String(b.name || '')));

/** The faction that holds a region, or null: nobody is written down, or it was removed. */
export const holderOf = (campaign, region) => list(campaign?.factions).find((f) => f.id && f.id === region?.heldBy) || null;

/** Wars and pacts: the ties between two factions, each once: [{ a, b, both, words, feeling }]. The strongest first. */
export function pactsOf(campaign) {
  const factions = new Map(list(campaign?.factions).map((f) => [f.id, f]));
  const out = [];
  for (const f of factions.values()) {
    for (const t of tiesOf(f)) {
      const other = t.to.kind === 'factions' && factions.get(t.to.id);
      if (!other || other === f) continue;
      const [a, b] = t.way === 'in' ? [other, f] : [f, other];
      out.push({ a, b, both: t.way === 'both', words: String(t.words || '').trim() || 'knows', feeling: Math.max(-2, Math.min(2, Math.round(Number(t.feeling)) || 0)) });
    }
  }
  return out.sort((x, y) => Math.abs(y.feeling) - Math.abs(x.feeling));
}

/** The road pages among these: [{ page, miles, days }]. `days` at a normal pace, null when no miles are written. */
export const roadsIn = (pages) => pages.map((page) => ({ page, miles: milesIn(page), road: sceneOf(page).road }))
  .filter((x) => x.road || x.miles).map(({ page, miles }) => ({ page, miles, days: miles ? Math.ceil(miles / PACE.normal.miles) : null }));

/** Who is of this region: those whose "where" names it or one of its places, and those the pages of its places name. */
export function peopleOf(region, places, people) {
  const names = [region?.name, ...places.map((p) => p.name)].map((n) => String(n || '').trim().toLowerCase()).filter((n) => n.length > 2);
  const ids = new Set([region?.id, ...places.map((p) => p.id)]);
  const named = new Set(places.flatMap((p) => sceneOf(p).people));
  return people.filter((p) => {
    if (named.has(p.id)) return true;
    const where = String(p.where || '');
    return [...where.matchAll(LINK)].some((m) => ids.has(m[3])) || names.some((n) => ` ${bare(where).toLowerCase().replace(/[^\p{L}\p{N}' ]+/gu, ' ')} `.includes(` ${n} `));
  });
}

/* ---- the picture of the world ---- */

const BOX = { w: 176, h: 62 };
const GAP = 6;
const TALL = 340;
const WIDE = 830;
const STEP = 6;

/** The pins of a map that open a region of this campaign, one for each. */
export function regionPins(map, campaign) {
  const out = new Map();
  for (const p of list(map?.pins)) {
    if (p.linkKind !== 'region' || out.has(p.linkId) || !Number.isFinite(p.x) || !Number.isFinite(p.y)) continue;
    if (regionsOf(campaign).some((r) => r.id === p.linkId)) out.set(p.linkId, { id: p.linkId, x: p.x, y: p.y });
  }
  return [...out.values()];
}

/**
 * How a region's card is drawn on the picture: { lines, h }, how many lines its
 * name may take and how high that makes it. screen.css holds the card to it.
 */
export function cardOn(name, here = false) {
  const lines = String(name || '').length > 15 ? 2 : 1;
  return { lines, h: (lines === 2 ? 76 : 56) + (here ? 26 : 0) };
}

/**
 * Where each region's card stands on the picture: { w, h, at: Map id -> { x, y } }
 * in hundredths of the picture, the middle of its box, and `boxes`, the same in
 * its own points. `tall` of a pin is how high its card is. Each stands on its
 * pin, and one that would cover another stands on the nearest free spot. On a
 * map that is full it is left out, and stands under the picture instead.
 */
export function layPins(pins, map) {
  const shape = map?.w > 0 && map?.h > 0 ? map.w / map.h : 1.6;
  const h = Math.min(TALL, WIDE / shape);
  const w = Math.min(WIDE, h * shape);
  const mx = Math.min(BOX.w / 2 + 4, w / 2);
  const boxes = [];
  for (const p of pins) {
    const tall = p.tall || BOX.h;
    const my = Math.min(tall / 2 + 4, h / 2);
    const free = (x, y) => boxes.every((b) => Math.abs(b.x - x) >= BOX.w + GAP || Math.abs(b.y - y) >= (b.h + tall) / 2 + GAP);
    const own = { x: Math.max(mx, Math.min(w - mx, p.x * w)), y: Math.max(my, Math.min(h - my, p.y * h)) };
    let best = null;
    for (let x = mx; x <= w - mx; x += STEP) {
      for (let y = my; y <= h - my; y += STEP) {
        const far = (x - own.x) ** 2 + (y - own.y) ** 2;
        if ((!best || far < best.far) && free(x, y)) best = { x, y, far };
      }
    }
    const spot = free(own.x, own.y) ? own : best;
    if (spot) boxes.push({ id: p.id, x: spot.x, y: spot.y, w: BOX.w, h: tall });
  }
  return { w: Math.round(w), h: Math.round(h), boxes, at: new Map(boxes.map((b) => [b.id, { x: (b.x / w) * 100, y: (b.y / h) * 100 }])) };
}

/**
 * Where the words of a war or a pact stand on its line, for each of `ties`
 * ({ from, to, words }, the ids of two cards): { x, y } in hundredths, or null
 * where they would cover a card or other words. The line is there all the same,
 * and the words are in the list of wars and pacts.
 */
export function layTies(ties, { boxes }, { w, h }) {
  const taken = [...boxes];
  return ties.map(({ from, to, words }) => {
    const [a, b] = [from, to].map((id) => boxes.find((x) => x.id === id));
    const mine = { w: Math.min(150, String(words).length * 8 + 20), h: 22 };
    const clear = (x, y) => x >= mine.w / 2 && x <= w - mine.w / 2
      && taken.every((t) => Math.abs(t.x - x) >= (t.w + mine.w) / 2 + 2 || Math.abs(t.y - y) >= (t.h + mine.h) / 2 + 2);
    for (const t of [0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8]) {
      const [x, y] = [a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t];
      if (clear(x, y)) { taken.push({ x, y, ...mine }); return { x: (x / w) * 100, y: (y / h) * 100 }; }
    }
    return null;
  });
}
