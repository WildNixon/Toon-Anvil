/**
 * THE DM'S OWN LAND, as the world engine is asked about it: which regions, who
 * holds them, how large, on the coast or not, and who touches whom. The panel
 * is modes/dm/worldhistory.js, and the other side is tools/world_bridge.py.
 *
 * The campaign says few of these things. So each is taken from the best that
 * there is, and it is said which that was (`guesses`):
 *
 *   'you'    the DM put it right
 *   'file'   a map maker's file says it (campaign.fromWorlds, core/world-file.js)
 *   'pins'   it follows from where the pins are on the DM's own map
 *   'realm'  the pack of the world it is set in says so (core/realm.js)
 *   'guess'  nothing says it
 *
 * WHAT THE DM PUT RIGHT is kept beside what was asked for (core/world-history.js),
 * and so no player is sent it:
 *
 *   campaign.worldHistory.land = {
 *     places: { <region's id>: { size?, coast?, wild? } },    wild: nobody lives there
 *     touch: { '<id>|<id>': true | false },                   the two in order (touchKey)
 *     stand: { '<id>|<id>': 'war' | 'rival' | 'ally' | 'none' } }      two factions, today
 *
 * HOW TWO FACTIONS STAND TODAY is read from the ties between them (core/ties.js),
 * by the table STANDING. Words that are not in it go by their feeling, and are
 * called a guess. The DM's ties are never changed by this.
 *
 * It changes no region. What is kept for a region that is gone is not used.
 * A name is never looked at: a region that is renamed has the same history.
 */

import { isObject } from './store.js';
import { longHash } from './pages.js';
import { regionPins } from './heights.js';
import { plain } from './realm.js';

export const SIZES = ['tiny', 'small', 'middling', 'large'];
export const MOST_PLACES = 40;          // as in tools/world_bridge.py
const LONGEST_NAME = 200;               // and this
/** How two may stand, the strongest first: of several ties between two it is the one that is taken, and words that are known go before a guess. */
export const STANDS = ['war', 'rival', 'ally', 'none'];
/** The words of a tie, and what they are for the engine. */
const STANDING = new Map([
  ...['at war with', 'at war', 'in a war with', 'fighting a war with', 'fights a war with', 'in open war with', 'at open war with', 'war with', 'at war against', 'wages war on', 'wages war against', 'has declared war on', 'declared war on'].map((w) => [w, 'war']),
  ...['rival of', 'rivals of', 'rivals', 'a rival of', 'enemy of', 'enemies of', 'an enemy of', 'hates', 'claims land of'].map((w) => [w, 'rival']),
  ...['allied with', 'allied to', 'ally of', 'allies of', 'an ally of', 'friendly with', 'friend of', 'friends with', 'vassal of', 'protects', 'serves', 'member of'].map((w) => [w, 'ally']),
]);

const list = (v) => (Array.isArray(v) ? v : []);
const inOrder = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
/** An id of somebody else's file may hold the line that stands between two: then one key would be that of two borders. */
const inKey = (id) => id.replace(/[%|]/g, encodeURIComponent);
export const touchKey = (a, b) => [a, b].sort(inOrder).map(inKey).join('|');
const isOf = (key, id) => key.split('|').includes(inKey(id));
const own = (o, key) => (isObject(o) && Object.hasOwn(o, key) ? o[key] : undefined);

/* ------------------------------------------------------------------ */
/* what the DM put right                                               */
/* ------------------------------------------------------------------ */

/** What was put right, without what nobody can read. */
export function rightedOf(campaign) {
  const land = own(campaign?.worldHistory, 'land');
  const places = {};
  for (const [id, p] of Object.entries(isObject(own(land, 'places')) ? land.places : {})) {
    if (!isObject(p)) continue;
    const good = { ...(SIZES.includes(p.size) ? { size: p.size } : {}), ...(typeof p.coast === 'boolean' ? { coast: p.coast } : {}), ...(typeof p.wild === 'boolean' ? { wild: p.wild } : {}) };
    if (Object.keys(good).length) places[id] = good;
  }
  const touch = Object.fromEntries(Object.entries(isObject(own(land, 'touch')) ? land.touch : {}).filter(([, yes]) => typeof yes === 'boolean'));
  const stand = Object.fromEntries(Object.entries(isObject(own(land, 'stand')) ? land.stand : {}).filter(([, how]) => STANDS.includes(how)));
  return { places, touch, stand };
}

/** Changes `c`, and leaves what was asked for alone. What is empty is not kept. */
function putRight(c, change) {
  const land = rightedOf(c);
  change(land);
  const some = Object.fromEntries(Object.entries(land).filter(([, part]) => Object.keys(part).length));
  const { land: _was, ...asking } = isObject(c.worldHistory) ? c.worldHistory : {};
  c.worldHistory = { ...asking, ...(Object.keys(some).length ? { land: some } : {}) };
  if (!Object.keys(c.worldHistory).length) delete c.worldHistory;
}
export const setPlace = (c, id, what) => putRight(c, ({ places }) => { places[id] = { ...places[id], ...what }; });
export const setTouch = (c, a, b, yes) => putRight(c, ({ touch }) => { touch[touchKey(a, b)] = yes; });
/** How two factions stand today, in the DM's own word. */
export const setStand = (c, a, b, how) => putRight(c, ({ stand }) => { stand[touchKey(a, b)] = how; });
/** Back to what their ties say. */
export const forgetStand = (c, a, b) => putRight(c, ({ stand }) => { delete stand[touchKey(a, b)]; });
/** Did the DM put anything of this region right? */
export const isRighted = (campaign, id) => { const { places, touch } = rightedOf(campaign); return Object.hasOwn(places, id) || Object.keys(touch).some((key) => isOf(key, id)); };
/** Back to what it was before the DM said anything of this region. */
export const forgetPlace = (c, id) => putRight(c, ({ places, touch }) => {
  delete places[id];
  for (const key of Object.keys(touch)) if (isOf(key, id)) delete touch[key];
});

/* ------------------------------------------------------------------ */
/* what there is to go by                                              */
/* ------------------------------------------------------------------ */

/**
 * Where things are on the DM's map: { pins, towns }. Of a region with no pin of its
 * own the pins of the places in it will do. Across counts as up and down does, or a
 * wide map would be read as a square one.
 */
export function onMap(map, campaign) {
  const wide = map?.w > 0 && map?.h > 0 ? map.w / map.h : 1;
  const there = (id, p) => ({ id, x: p.x * wide, y: p.y });
  return { pins: regionPins(map, campaign).map((p) => there(p.id, p)),
    towns: list(map?.pins).filter((p) => p && p.linkKind !== 'region' && p.regionId && Number.isFinite(p.x) && Number.isFinite(p.y)).map((p) => there(p.regionId, p)) };
}

/**
 * Of all the maps the one that shows where the regions lie: the most of them stand on it. Never the one on the table
 * because it is there: the party goes down into a cave, and the history of the world above would be another one.
 */
export function mapOfRegions(maps, campaign) {
  const ids = new Set(list(campaign?.regions).map((r) => r?.id));
  const marks = (map) => { const { pins, towns } = onMap(map, campaign); return [new Set([...pins, ...towns].map((p) => p.id).filter((id) => ids.has(id))).size, pins.length]; };
  const [best] = list(maps).filter(Boolean).map((map) => ({ map, by: marks(map) }))
    .sort((a, b) => b.by[0] - a.by[0] || b.by[1] - a.by[1] || inOrder(String(a.map.createdAt || ''), String(b.map.createdAt || '')) || inOrder(a.map.id, b.map.id));
  return best?.map || null;
}

/** What the files of map makers say of the regions: id -> { world, near: ids or null, people, port, x, y }. */
function fromFiles(campaign) {
  const out = new Map();
  for (const [key, world] of Object.entries(isObject(campaign?.fromWorlds) ? campaign.fromWorlds : {})) {
    const made = isObject(world?.made) ? world.made : {};
    const wide = world?.w > 0 && world?.h > 0 ? world.w / world.h : 1;
    for (const [k, s] of Object.entries(made)) {
      if (!/^s\d+$/.test(k) || typeof s?.id !== 'string' || out.has(s.id)) continue;
      out.set(s.id, { world: key, near: Array.isArray(s.near) ? new Set(s.near.map((n) => own(made, n)?.id).filter((id) => typeof id === 'string')) : null,
        people: s.people > 0 ? s.people : null, port: typeof s.port === 'boolean' ? s.port : null,
        ...(Number.isFinite(s.x) && Number.isFinite(s.y) ? { x: s.x * wide, y: s.y } : {}) });
    }
  }
  return out;
}

/** By how many more or fewer people live there than in the one in the middle of its map. First guesses. */
function sizeBy(people, usual) {
  if (people >= usual * 1.8) return 'large';
  if (people >= usual * 0.6) return 'middling';
  return people >= usual * 0.2 ? 'small' : 'tiny';
}
const FEW = new Set(['desert', 'arctic', 'planar', 'grave']);       // few live there

/* ------------------------------------------------------------------ */
/* who touches whom                                                    */
/* ------------------------------------------------------------------ */

const far = (a, b) => (a.x - b.x) ** 2 + (a.y - b.y) ** 2;

/** Neighbours are two that no third one lies between: none in the circle that has both on its edge. So everybody is joined to somebody. */
function between(spots) {
  const out = [];
  spots.forEach((a, i) => spots.slice(i + 1).forEach((b) => {
    const d = far(a, b);
    if (!spots.some((c) => c !== a && c !== b && far(a, c) + far(c, b) < d)) out.push([a, b]);
  }));
  return out;
}

/** A spot made out of the id alone, two numbers from 0 to 1: it is the same one tomorrow. */
function anySpot(id) {
  const mark = longHash(id);
  return [mark.slice(0, 7), mark.slice(7, 14)].map((part) => parseInt(part, 36) / 2 ** 32);
}

/** key -> { how, from }, for those who are in the history. `coast(id)` says who can be reached by sea. */
function touching(ids, { files, pins, towns, coast, beside }) {
  const out = new Map();
  const put = (a, b, how, from) => { const key = touchKey(a, b); if (!out.has(key)) out.set(key, { ends: [a, b].sort(inOrder), how, from }); };
  const told = (a, b) => { const [x, y] = [files.get(a), files.get(b)]; return Boolean(x?.near && y?.near && x.world === y.world); };
  ids.forEach((a, i) => ids.slice(i + 1).forEach((b) => { if (told(a, b) && (files.get(a).near.has(b) || files.get(b).near.has(a))) put(a, b, 'land', 'file'); }));

  for (const [a, b] of beside) put(a, b, 'land', 'realm');

  // Each stands on the DM's map, or on the one of its file, or nowhere.
  const spots = ids.map((id) => {
    const pin = pins.find((p) => p.id === id);
    if (pin) return { id, on: '', x: pin.x, y: pin.y, from: 'pins' };
    const its = towns.filter((p) => p.id === id);
    const middle = (k) => its.reduce((sum, p) => sum + p[k], 0) / its.length;
    if (its.length) return { id, on: '', x: middle('x'), y: middle('y'), from: 'pins' };
    const f = files.get(id);
    return f?.x === undefined ? { id, on: null } : { id, on: `file ${f.world}`, x: f.x, y: f.y, from: 'guess' };
  });
  const maps = new Map();
  for (const s of spots) if (s.on !== null) maps.set(s.on, [...(maps.get(s.on) || []), s]);
  const [main = []] = [...maps.values()].sort((a, b) => b.length - a.length || inOrder(a[0].on, b[0].on));
  const loose = spots.filter((s) => s.on === null || (maps.get(s.on) !== main && maps.get(s.on).length === 1));
  for (const all of maps.values()) {
    if (all === main || all.length > 1) for (const [a, b] of between(all)) if (!told(a.id, b.id)) put(a.id, b.id, 'land', a.from === 'pins' && b.from === 'pins' ? 'pins' : 'guess');
  }
  // One that stands nowhere gets a spot among the others.
  const edge = (k, pick) => (main.length > 1 ? pick(...main.map((s) => s[k])) : pick(0, 1));
  const [left, right, top, bottom] = [edge('x', Math.min), edge('x', Math.max), edge('y', Math.min), edge('y', Math.max)];
  const placed = loose.map(({ id }) => { const [x, y] = anySpot(id); return { id, loose: true, x: left + x * (right - left), y: top + y * (bottom - top) }; });
  if (placed.length) for (const [a, b] of between([...main.filter((s) => !loose.includes(s)), ...placed])) if ((a.loose || b.loose) && !told(a.id, b.id)) put(a.id, b.id, 'land', 'guess');

  // The file has borders on land only. An island with a harbour is reached from the nearest coast.
  const group = new Map(ids.map((id) => [id, id]));
  const head = (id) => { let at = id; while (group.get(at) !== at) at = group.get(at); return at; };
  const join = (a, b) => group.set(head(a), head(b));
  for (const { ends } of out.values()) join(...ends);
  const shores = ids.filter((id) => files.get(id)?.near && files.get(id).x !== undefined && coast(id));
  shores.flatMap((a, i) => shores.slice(i + 1).filter((b) => told(a, b)).map((b) => [a, b, far(files.get(a), files.get(b))]))
    .sort((x, y) => x[2] - y[2]).forEach(([a, b]) => { if (head(a) !== head(b)) { put(a, b, 'sea', 'guess'); join(a, b); } });
  return { out, told };
}

/* ------------------------------------------------------------------ */
/* how they stand today                                                */
/* ------------------------------------------------------------------ */

/** What a tie comes to: { how, sure }, or null when it says nothing of the kind. */
function standOf(tie) {
  const words = String(tie.words ?? '').toLowerCase().replace(/[\s.!]+/g, ' ').trim();
  const known = STANDING.get(words);
  if (known) return { how: known, sure: true };
  const feeling = Number(tie.feeling) || 0;
  if (feeling <= -1) return { how: 'rival', sure: false };
  return feeling >= 2 ? { how: 'ally', sure: false } : null;
}

/**
 * How those that hold a region of the history stand: [{ a, b, how, from, words }], wars
 * first. `from` is 'you', 'tie' or 'guess', and `words` is what the tie says.
 */
function standing(campaign, holders, stand) {
  const out = new Map();
  for (const f of list(campaign?.factions)) {
    if (!isObject(f) || !holders.includes(f.id)) continue;
    for (const t of list(f.ties)) {
      const to = isObject(t) && isObject(t.to) && t.to.kind === 'factions' ? t.to.id : null;
      const got = to !== f.id && holders.includes(to) ? standOf(t) : null;
      // One with `past` is out of a kept line of the history itself (history-use.js), and no news to it, until the DM writes in it how the two stand.
      if (!got || (t.past === true && !got.sure)) continue;
      const key = touchKey(f.id, to);
      const had = out.get(key);
      const sure = had?.from === 'tie';
      if (had && (sure !== got.sure ? sure : STANDS.indexOf(had.how) <= STANDS.indexOf(got.how))) continue;
      const [a, b] = [f.id, to].sort(inOrder);
      out.set(key, { a, b, how: got.how, from: got.sure ? 'tie' : 'guess', words: String(t.words ?? '').trim() });
    }
  }
  holders.forEach((a, i) => holders.slice(i + 1).forEach((b) => {
    const how = own(stand, touchKey(a, b));
    if (how) out.set(touchKey(a, b), { a, b, how, from: 'you', words: out.get(touchKey(a, b))?.words || '' });
  }));
  return [...out.values()].sort((x, y) => STANDS.indexOf(x.how) - STANDS.indexOf(y.how) || inOrder(x.a, y.a) || inOrder(x.b, y.b));
}

/* ------------------------------------------------------------------ */
/* the land                                                            */
/* ------------------------------------------------------------------ */

/**
 * { land, guesses, all, left, stands }. `land` is what the server is sent. `guesses` is for each
 * region { size, coast, touch: { <id>: ... } }, where each comes from. `all` is every
 * region, for the panel: { id, name, size, coast, held, wild, sent }. `left` is how
 * many are more than the engine takes: the largest go first. `stands` is how the
 * factions stand (standing), each with `touch`: do their regions meet? Of two that
 * do not, there is a war and no battle.
 */
export function landOf(campaign, { pins = [], towns = [], borders = [] } = {}) {
  const files = fromFiles(campaign);
  const { places, touch, stand } = rightedOf(campaign);
  const powers = new Map(list(campaign?.factions).filter((f) => f?.id && typeof f.id === 'string').map((f) => [f.id, f]));
  const regions = [...new Map(list(campaign?.regions).filter((r) => r?.id && typeof r.id === 'string').map((r) => [r.id, r])).values()];
  const usual = new Map();
  for (const key of new Set([...files.values()].map((f) => f.world))) {
    const people = [...files.values()].filter((f) => f.world === key && f.people).map((f) => f.people).sort((a, b) => a - b);
    usual.set(key, people[people.length >> 1]);
  }
  const named = (x) => [...String(x?.name ?? '').replace(/[\s\p{Cc}]+/gu, ' ').trim()].slice(0, LONGEST_NAME).join('').trim() || 'No name';
  const guesses = {};
  const all = regions.map((r) => {
    const mine = own(places, r.id) || {};
    const f = files.get(r.id);
    const terrain = typeof r.terrain === 'string' && r.terrain ? r.terrain : 'plains';
    const held = powers.has(r.heldBy) ? r.heldBy : null;
    guesses[r.id] = { size: mine.size ? 'you' : f?.people ? 'file' : 'guess',
      coast: mine.coast !== undefined ? 'you' : f && f.port !== null && (f.port || terrain !== 'coast') ? 'file' : 'guess', touch: {} };
    return { id: r.id, name: named(r), terrain, held, size: mine.size || (f?.people ? sizeBy(f.people, usual.get(f.world)) : FEW.has(terrain) ? 'small' : 'middling'),
      coast: mine.coast ?? Boolean(f?.port || terrain === 'coast'), wild: !held && mine.wild === true, sent: false };
  });
  const lived = all.filter((r) => !r.wild);
  const people = (r) => files.get(r.id)?.people || 0;
  const sent = [...lived].sort((a, b) => SIZES.indexOf(b.size) - SIZES.indexOf(a.size) || people(b) - people(a) || inOrder(a.id, b.id)).slice(0, MOST_PLACES)
    .sort((a, b) => inOrder(a.id, b.id));
  for (const r of sent) r.sent = true;
  const by = new Map(sent.map((r) => [r.id, r]));
  const ids = sent.map((r) => r.id);
  // A name that two regions have says nothing of either.
  const called = (name) => { const all = sent.filter((r) => plain(r.name) === name); return all.length === 1 ? all[0].id : null; };
  const beside = borders.map(([a, b]) => [called(a), called(b)]).filter(([a, b]) => a && b && a !== b);
  const { out, told } = touching(ids, { files, pins, towns, beside, coast: (id) => by.get(id).coast });
  ids.forEach((a, i) => ids.slice(i + 1).forEach((b) => {
    const [key, said] = [touchKey(a, b), own(touch, touchKey(a, b))];
    if (said === false) out.delete(key);
    // Two that the file keeps apart on land, and both on the coast, meet by sea.
    if (said === true) out.set(key, { ends: [a, b], how: out.get(key)?.how || (told(a, b) && by.get(a).coast && by.get(b).coast ? 'sea' : 'land'), from: 'you' });
  }));
  const edges = [...out.values()].sort((x, y) => inOrder(x.ends[0], y.ends[0]) || inOrder(x.ends[1], y.ends[1]));
  for (const { ends: [a, b], from } of edges) { guesses[a].touch[b] = from; guesses[b].touch[a] = from; }
  const holders = [...new Set(sent.map((r) => r.held).filter(Boolean))].sort(inOrder);
  const stands = standing(campaign, holders, stand).map((s) => ({ ...s, names: [s.a, s.b].map((id) => named(powers.get(id))),
    touch: edges.some(({ ends: [x, y] }) => touchKey(by.get(x).held || '', by.get(y).held || '') === touchKey(s.a, s.b)) }));
  const ties = stands.filter((s) => s.how !== 'none').map((s) => [s.a, s.b, s.how]).sort((x, y) => inOrder(x[0], y[0]) || inOrder(x[1], y[1]));
  return {
    land: { places: sent.map((r) => ({ id: r.id, name: r.name, power: r.held, size: r.size, terrain: r.terrain, coast: r.coast })),
      powers: holders.map((id) => ({ id, name: named(powers.get(id)) })), touch: edges.map(({ ends, how }) => [...ends, how]),
      ...(ties.length ? { ties } : {}) },
    guesses, all, left: lived.length - sent.length, stands, holders: holders.map((id) => ({ id, name: named(powers.get(id)) })),
  };
}

/** The same land, whatever its regions and factions are called. */
const bare = (land) => JSON.stringify([land.places.map(({ name, ...p }) => p), land.powers.map((p) => p.id), land.touch, land.ties || []]);
export const sameLand = (a, b) => bare(a) === bare(b);
