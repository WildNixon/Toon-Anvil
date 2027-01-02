/**
 * A WORLD FROM A MAP MAKER: the file of Azgaar's Fantasy Map Generator, as its
 * own .map or as its JSON export, read into the regions, the powers, the wars
 * and pacts and the towns of a campaign.
 *
 * IT IS A FILE FROM OUTSIDE. readWorldFile() takes out of it numbers, and names
 * as plain words, and nothing else: no note, no picture, no script, no address.
 * How big it is, how much comes out of it when it is packed, how many of each
 * and how long a name is all have an end. The picture of the map is not taken
 * from it. The DM saves one there and drops it here, and it goes the way of
 * every picture (modes/dm/world-bring.js).
 *
 * NOTHING TWICE. bringIn() writes what came in into the campaign, and what it
 * made of each thing into `campaign.fromWorlds`:
 *
 *   { <the map>: { name, w, h, at, map?,       the record of its picture
 *       made: { <s3 | f3 | t3-7 | b12>: { id,  the region, faction, tie or page
 *                 x?, y?, pin?,                where it lies, and where its pin was put
 *                 near?, people?, port?,       of a state, as the file has it: which others it touches
 *                                              (['s2']), how many live there, and whether it has a port
 *                 was } } } }                  what we wrote, field by field
 *
 * The same file again finds them there. A field that still says what we wrote
 * follows the file, and one the DM changed stays. What the DM removed stays
 * away. The ids are worked out from the campaign, the map and the thing, so two
 * windows that bring in one file make one world of it.
 *
 * NO PLAYER is sent `fromWorlds`: redact_campaign in tools/table.py. The names of
 * regions they may read, as always. The factions are not public, and the towns
 * and the picture are hidden until the DM shows them.
 */

import { db } from './db.js';
import { isObject } from './store.js';
import { addMap, changeCampaign, changeMap, listMaps, newFaction, newRegion } from './campaign.js';
import { changePage, longHash, newPage, newPart, partsOf } from './pages.js';
import { newTie } from './ties.js';

export const MOST = { file: 64 * 1024 * 1024, text: 192 * 1024 * 1024, states: 150, towns: 400, ties: 300, name: 80 };

/* ------------------------------------------------------------------ */
/* reading the file                                                    */
/* ------------------------------------------------------------------ */

class Unread extends Error {}
const no = (words) => { throw new Unread(words); };
const TOO_MUCH = 'That map is bigger than the app takes in. Nothing was changed.';
const NOT_ONE = "That is not a map the app can read. It takes the .map file and the JSON export of Azgaar's Fantasy Map Generator.";

/** A name as plain words: no sign that a page, a link or a list is made of. */
export function plainName(v) {
  if (typeof v !== 'string') return '';
  return [...v.slice(0, 400).replace(/<[^>]*>/g, ' ').replace(/[\p{C}\p{Zl}\p{Zp}<>[\](){}|*_`#~\\]/gu, ' ').replace(/\s+/g, ' ').trim()].slice(0, MOST.name).join('').trim();
}
const list = (v) => (Array.isArray(v) ? v : []);
const number = (v, lowest = 0, highest = 1e9) => { const n = typeof v === 'number' || typeof v === 'string' && v.trim() ? Number(v) : NaN; return Number.isFinite(n) && n >= lowest && n <= highest ? n : null; };
const whole = (v, highest = 1e6) => { const n = number(v, 0, highest); return n !== null && Number.isInteger(n) ? n : null; };

/** The bytes of a packed one, and never more of them than may be. */
async function unpacked(blob) {
  if (typeof DecompressionStream !== 'function') no('This browser cannot open a packed map. Save it as JSON there, and drop that.');
  const from = blob.stream().pipeThrough(new DecompressionStream('gzip')).getReader();
  const parts = [];
  let size = 0;
  for (;;) {
    // eslint-disable-next-line no-await-in-loop
    const { done, value } = await from.read();
    if (done) break;
    size += value.length;
    if (size > MOST.text) { from.cancel().catch(() => {}); no(TOO_MUCH); }
    parts.push(value);
  }
  return new Blob(parts).text();
}

async function textOf(blob) {
  if (blob.size > MOST.file) no(TOO_MUCH);
  const head = new Uint8Array(await blob.slice(0, 2).arrayBuffer());
  const text = head[0] === 0x1f && head[1] === 0x8b ? await unpacked(blob).catch((err) => { if (err instanceof Unread) throw err; return no('That file is damaged. Save it again there.'); }) : await blob.text();
  // From before 2023 it may be written in base64.
  if (/^[A-Za-z0-9+/=\s]{40,}$/.test(text.slice(0, 200)) && !text.slice(0, 200).includes('|')) {
    try { return decodeURIComponent(atob(text.trim())); } catch { /* it is something else */ }
  }
  return text;
}

const parsed = (text) => { try { return JSON.parse(text); } catch { return null; } };

/** The records of a .map file. Its picture, the sixth, has lines of its own, and in a file that lost its line ends it is many. */
function recordsOf(text) {
  if (text.includes('\r\n')) return text.split('\r\n');
  const rows = text.split('\n');
  const grid = rows.findIndex((r, i) => i > 5 && r.startsWith('{"spacing"'));
  return grid > 6 ? [...rows.slice(0, 5), '', ...rows.slice(grid)] : rows;
}

/** Both forms as one: { version, id, name, w, h, people, inTowns, states, burgs, biomes, cells: [[biome, state]] }. */
function fromRecords(text) {
  const rows = recordsOf(text);
  const [version, , , seed, w, h, id] = rows[0].split('|');
  if (!/^v?\d+\.\d+/.test(version) || !rows[0].includes('|') || rows.length < 16) no(NOT_ONE);
  const now = rows[1].trimStart().startsWith('{') ? parsed(rows[1]) : null;
  const old = now ? [] : rows[1].split('|');
  const size = now?.units?.population;
  const csv = (row) => (typeof row === 'string' && row.length < 4e6 ? row.split(',').map(Number) : []);
  const states = csv(rows[25]);
  const older = rows[3].startsWith('[') ? parsed(rows[3]) : null;
  return { id: id || seed, name: now?.lore?.name || old[20], w, h, people: size?.scale ?? old[12], inTowns: size?.urbanization?.rate ?? old[13],
    states: parsed(rows[14]), burgs: parsed(rows[15]),
    biomes: now?.biomes || older || (rows[3].split('|')[2] || '').split(',').map((name) => ({ name })),
    cells: states.length > 1 ? csv(rows[16]).map((b, i) => [b, states[i]]) : [] };
}

function fromJson(all) {
  const { info, settings, pack } = all;
  if (!isObject(info) || !/fantasy map generator/i.test(String(info.description || ''))) no(NOT_ONE);
  if (!isObject(pack) || !Array.isArray(pack.states)) no('That JSON holds only the cells of the map, without its states. Choose Full or Minimal there, and drop that file.');
  const size = settings?.units?.population;
  const biomes = settings?.biomes || (Array.isArray(all.biomesData?.name) ? all.biomesData.name.map((name) => ({ name })) : all.biomesData);
  return { id: info.mapId || info.seed, name: info.mapName || settings?.mapName || settings?.lore?.name, w: info.width, h: info.height,
    people: settings?.populationRate ?? size?.scale, inTowns: settings?.urbanization ?? size?.urbanization?.rate, states: pack.states, burgs: pack.burgs, biomes,
    cells: list(pack.cells).filter(isObject).map((c) => [c.biome, c.state]) };
}

/* What grows on most of a state's land, where the app has a word for it. Most of the maker's grass has none. */
const LAND = [[/desert/i, 'desert'], [/tundra|glacier|ice/i, 'arctic'], [/wetland|swamp|marsh/i, 'swamp'], [/forest|taiga/i, 'forest']];
function landOf(cells, biomes) {
  const words = list(biomes).slice(0, 200).map((b) => LAND.find(([re]) => re.test(String(b?.name || '')))?.[1] || null);
  const count = new Map();
  for (const cell of cells) {
    const [biome, state] = cell.map((n) => whole(n));
    if (!count.has(state)) count.set(state, { all: 0, of: {} });
    const c = count.get(state);
    c.all += 1;
    if (words[biome]) c.of[words[biome]] = (c.of[words[biome]] || 0) + 1;
  }
  return (state) => {
    const c = count.get(state);
    const [best] = Object.entries(c?.of || {}).sort((a, b) => b[1] - a[1]);
    return best && best[1] * 2 > c.all ? best[0] : null;
  };
}

/** How two states stand to each other, where the file says something a DM would play. The maker's Vassal is the vassal of the other. */
const STANDS = { Enemy: ['at war with', 'both', -2], Rival: ['rival of', 'both', -1], Ally: ['allied with', 'both', 2], Friendly: ['friendly with', 'both', 1], Vassal: ['vassal of', 'out', 0], Suzerain: ['vassal of', 'in', 0] };

/** Which states touch, by number, both ways: a Map, or null where the file does not say. One that names no neighbour of any state was saved before they were worked out. */
function bordersOf(states, known) {
  const near = new Map([...known.keys()].map((i) => [i, new Set()]));
  let told = false;
  for (const s of states) {
    for (const v of list(s.neighbors).slice(0, 1000)) {
      const other = whole(v);
      if (other === null) continue;
      told = true;
      if (other === s.i || !known.has(other)) continue;
      near.get(s.i).add(other);
      near.get(other).add(s.i);
    }
  }
  return told ? near : null;
}

/** { key, name, w, h, states, towns, ties, left } out of either form. */
function worldOf(raw) {
  const w = number(raw.w, 1, 1e5);
  const h = number(raw.h, 1, 1e5);
  if (!Array.isArray(raw.states) || !w || !h) no(NOT_ONE);
  const left = { states: 0, towns: 0 };
  const spot = (x, y) => { const at = [number(x, 0, w), number(y, 0, h)]; return at.includes(null) ? {} : { x: Math.round((at[0] / w) * 1e4) / 1e4, y: Math.round((at[1] / h) * 1e4) / 1e4 }; };
  const land = landOf(raw.cells, raw.biomes);
  // The first is the land that belongs to nobody.
  const all = raw.states.slice(1).filter((s) => isObject(s) && !s.removed && whole(s.i) && plainName(s.name));
  // The largest first, where there are more than the app takes.
  const some = [...all].sort((a, b) => (number(b.area) || 0) - (number(a.area) || 0)).slice(0, MOST.states);
  left.states = all.length - some.length;
  const known = new Map();
  for (const s of some.sort((a, b) => a.i - b.i)) {
    if (known.has(s.i)) continue;
    const pole = list(s.pole).length === 2 ? s.pole : [];
    known.set(s.i, { i: s.i, name: plainName(s.name), full: plainName(s.fullName) || plainName(s.name), capital: whole(s.capital), terrain: land(s.i), ...spot(...pole) });
  }
  const near = bordersOf(some, known);
  const ties = [];
  const said = new Set();
  for (const s of some) {
    list(s.diplomacy).slice(0, 1000).forEach((word, other) => {
      const how = Object.hasOwn(STANDS, word) ? STANDS[word] : null;
      const pair = [s.i, other].sort((a, b) => a - b).join('-');
      if (!how || other === s.i || !known.has(other) || said.has(pair) || ties.length >= MOST.ties) return;
      said.add(pair);
      ties.push({ key: `t${pair}`, a: s.i, b: other, words: how[0], way: how[1], feeling: how[2] });
    });
  }
  const each = number(raw.people, 0, 1e6) || 1000;
  const rate = each * (number(raw.inTowns, 0, 1000) || 1);
  // Of all its towns, also those that are more than the app takes.
  const ports = new Set(list(raw.burgs).filter((b) => isObject(b) && !b.removed && Number(b.port)).map((b) => b.state));
  for (const s of some) {
    const [country, towns] = [number(s.rural), number(s.urban)];
    const more = known.get(s.i);
    if (near) more.near = [...near.get(s.i)].sort((a, b) => a - b);
    // A file that counts neither says nothing of its people.
    if (country !== null || towns !== null) more.people = Math.min(1e12, Math.round((country || 0) * each + (towns || 0) * rate));
    if (Array.isArray(raw.burgs)) more.port = ports.has(s.i);
  }
  const seen = new Set();
  const towns = list(raw.burgs).filter((b) => isObject(b) && !b.removed && whole(b.i) && plainName(b.name) && !seen.has(b.i) && seen.add(b.i))
    .map((b) => ({ i: b.i, name: plainName(b.name), state: known.has(b.state) ? b.state : null, capital: Boolean(b.capital), port: Boolean(Number(b.port)),
      has: ['citadel', 'walls', 'plaza', 'temple', 'shanty'].filter((k) => Number(b[k]) === 1 || b[k] === true), people: Math.round((number(b.population, 0, 1e6) || 0) * rate), ...spot(b.x, b.y) }))
    .sort((a, b) => Number(b.capital) - Number(a.capital) || b.people - a.people || a.i - b.i);
  left.towns = Math.max(0, towns.length - MOST.towns);
  if (!known.size && !towns.length) no('There is no state and no town on that map, so there is nothing to bring in. Its picture can be dropped here by itself.');
  for (const s of known.values()) {
    // A state that says no middle stands at its capital.
    const at = s.x === undefined && towns.find((t) => t.i === s.capital && t.x !== undefined);
    if (at) Object.assign(s, { x: at.x, y: at.y });
  }
  const name = plainName(raw.name) || 'The world';
  const id = String(raw.id ?? '').replace(/[^A-Za-z0-9]/g, '').slice(0, 40);
  return { key: `azgaar-${id || longHash(name)}`, name, w, h, states: [...known.values()], towns: towns.slice(0, MOST.towns), ties, left };
}

/** Read one: { world } or { error }. Nothing is written, and it never throws. */
export async function readWorldFile(blob) {
  try {
    const text = await textOf(blob);
    if (/^\s*\{/.test(text.slice(0, 200))) {
      const all = parsed(text);
      return isObject(all) ? { world: worldOf(fromJson(all)) } : { error: 'That file is damaged. Save it again there.' };
    }
    return { world: worldOf(fromRecords(text)) };
  } catch (err) {
    return { error: err instanceof Unread ? err.message : NOT_ONE };
  }
}

/* ------------------------------------------------------------------ */
/* what it makes in the campaign                                       */
/* ------------------------------------------------------------------ */

const same = (a, b) => String(a || '').trim().toLowerCase() === String(b || '').trim().toLowerCase();
const idOf = (campaign, world, key, kind) => `${kind}-${longHash(`${campaign.id}\n${world.key}\n${key}`)}`;
export const worldsOf = (campaign) => (isObject(campaign?.fromWorlds) ? campaign.fromWorlds : {});
const madeOf = (campaign, world) => { const m = worldsOf(campaign)[world.key]?.made; return isObject(m) ? m : {}; };

export const TOWNS = { capitals: 'The capitals', some: 'The capitals and the 30 largest', all: 'All of them', none: 'None of them' };
export function townsFor(world, which) {
  const capitals = world.towns.filter((t) => t.capital);
  if (which === 'none') return [];
  if (which === 'capitals') return capitals;
  return which === 'all' ? world.towns : [...capitals, ...world.towns.filter((t) => !t.capital).slice(0, 30)];
}

/** What is said of a town, for the DM: a line of the app's own. */
function townWords(world, t) {
  const of = world.states.find((s) => s.i === t.state);
  const has = { citadel: 'a citadel', walls: 'walls', plaza: 'a market square', temple: 'a temple', shanty: 'a poor quarter' };
  const things = t.has.map((k) => has[k]);
  return [t.capital && of ? `The capital of ${of.full}.` : of ? `In ${of.full}.` : 'It belongs to no state.', t.people ? `About ${t.people} people.` : '', t.port ? 'It has a port.' : '',
    things.length ? `It has ${things.join(', ').replace(/, ([^,]*)$/, ' and $1')}.` : ''].filter(Boolean).join(' ');
}

/** What would happen: { regions, ties, towns(which) }, each { fresh, here, gone }: new, made before, and removed by the DM since. `pages` are all there are. */
export function lookAtWorld(campaign, world, pages) {
  const made = madeOf(campaign, world);
  const tally = (keys, there) => keys.reduce((n, key) => { n[!made[key] ? 'fresh' : there(made[key].id) ? 'here' : 'gone'] += 1; return n; }, { fresh: 0, here: 0, gone: 0 });
  const regions = new Set(list(campaign.regions).map((r) => r?.id));
  const ties = new Set(list(campaign.factions).flatMap((f) => list(f?.ties)).map((t) => t?.id));
  const page = new Set(pages.map((p) => p.id));
  return { regions: tally(world.states.map((s) => `s${s.i}`), (id) => regions.has(id)), ties: tally(world.ties.map((t) => t.key), (id) => ties.has(id)),
    towns: (which) => tally(townsFor(world, which).map((t) => `b${t.i}`), (id) => page.has(id)) };
}

/** Put `now` into the fields of `rec` that still say what we wrote, and say what we have written by now. */
function follow(rec, was, now) {
  const out = {};
  for (const [k, v] of Object.entries(now)) {
    const mine = (rec[k] ?? null) === (was?.[k] ?? null);
    if (mine) rec[k] = v;
    out[k] = mine ? v : was?.[k] ?? null;
  }
  return out;
}

/** The regions, their holders and the ties, in one change of the campaign. It may run twice, so it works from `c` alone. */
function writeStates(c, world, { ties }) {
  c.regions = list(c.regions);
  c.factions = list(c.factions);
  const mine = { ...madeOf(c, world) };
  // What stood there before this file: two states of one name are still two.
  const [theirs, powers] = [[...c.regions], [...c.factions]].map((rows) => rows.filter((x) => !Object.values(mine).some((m) => m.id === x?.id)));
  const holder = new Map();
  for (const s of world.states) {
    const [ks, kf] = [`s${s.i}`, `f${s.i}`];
    if (!mine[kf]) {
      // One the DM has by that name already is theirs: it is used, and nothing of it is changed.
      const had = powers.find((f) => same(f?.name, s.full));
      const id = had?.id || idOf(c, world, kf, 'fac');
      if (!had) c.factions.push({ ...newFaction(s.full, c.factions.length), id });
      mine[kf] = { id, was: had ? null : { name: s.full } };
    } else {
      const f = c.factions.find((x) => x?.id === mine[kf].id);
      if (f && mine[kf].was) mine[kf] = { ...mine[kf], was: follow(f, mine[kf].was, { name: s.full }) };
    }
    if (c.factions.some((f) => f?.id === mine[kf].id)) holder.set(s.i, mine[kf].id);
    const held = holder.get(s.i) || null;
    const land = s.terrain ? { terrain: s.terrain } : {};
    const said = { x: s.x, y: s.y, ...(s.near ? { near: s.near.map((i) => `s${i}`) } : {}), ...(s.people === undefined ? {} : { people: s.people }), ...(s.port === undefined ? {} : { port: s.port }) };
    if (!mine[ks]) {
      const had = theirs.find((r) => same(r?.name, s.name));
      const id = had?.id || idOf(c, world, ks, 'reg');
      if (had) { if (!had.heldBy && held) had.heldBy = held; } else c.regions.push({ ...newRegion(s.name, s.terrain || undefined), id, ...(held ? { heldBy: held } : {}) });
      mine[ks] = { id, ...said, was: had ? null : { name: s.name, heldBy: held, ...land } };
    } else {
      const r = c.regions.find((x) => x?.id === mine[ks].id);
      mine[ks] = { ...mine[ks], ...said, ...(r && mine[ks].was ? { was: follow(r, mine[ks].was, { name: s.name, heldBy: held, ...land }) } : {}) };
    }
  }
  if (ties) {
    const now = new Set(world.ties.map((t) => t.key));
    const where = (id) => c.factions.find((f) => list(f?.ties).some((t) => t?.id === id));
    const states = new Set(world.states.map((s) => s.i));
    for (const t of world.ties) {
      const [a, b] = [holder.get(t.a), holder.get(t.b)];
      const f = c.factions.find((x) => x?.id === a);
      if (!f || !b || a === b) continue;
      const says = { words: t.words, way: t.way, feeling: t.feeling };
      if (!mine[t.key]) {
        const id = idOf(c, world, t.key, 'tie');
        f.ties = [...list(f.ties), newTie({ id, to: { kind: 'factions', id: b }, ...says })];
        mine[t.key] = { id, was: says };
      } else {
        const tie = list(where(mine[t.key].id)?.ties).find((x) => x?.id === mine[t.key].id);
        if (tie) mine[t.key] = { id: tie.id, was: follow(tie, mine[t.key].was, says) };
      }
    }
    // A war that is over in the file is over here, unless the DM made something of it.
    for (const key of Object.keys(mine).filter((k) => /^t\d/.test(k) && !now.has(k) && k.slice(1).split('-').every((i) => states.has(Number(i))))) {
      const f = where(mine[key].id);
      const tie = f?.ties.find((x) => x?.id === mine[key].id);
      if (tie && !Object.entries(mine[key].was || {}).every(([k, v]) => (tie[k] ?? null) === v)) continue;
      if (tie) { f.ties = f.ties.filter((x) => x !== tie); delete mine[key]; }
    }
  }
  c.fromWorlds = { ...worldsOf(c), [world.key]: { ...worldsOf(c)[world.key], name: world.name, w: world.w, h: world.h, at: new Date().toISOString(), made: mine } };
}

/** One town as a page: made, or changed where it still says what we wrote. Resolves its line for `made`. */
async function writeTown(campaign, world, t, pages) {
  const key = `b${t.i}`;
  const made = madeOf(campaign, world);
  const regionId = campaign.regions.find((r) => r?.id === made[`s${t.state}`]?.id)?.id || null;
  const text = townWords(world, t);
  const [name, words] = [t.name, longHash(text)];
  const line = { x: t.x, y: t.y, pin: made[key]?.pin };
  const [id, part] = [idOf(campaign, world, key, 'pg'), idOf(campaign, world, key, 'pt')];
  const now = made[key] ? pages.find((p) => p.id === made[key].id) : null;
  if (made[key] && !now) return { ...made[key], ...line };          // the DM removed it
  if (!now) {
    // A place the DM has by that name already is theirs, and stays as it is.
    const had = pages.find((p) => p.kind === 'place' && same(p.name, name) && !Object.values(made).some((m) => m.id === p.id));
    if (had) return { id: had.id, ...line, was: null };
    const { made: fresh, record } = await db.add('pages', { ...newPage({ campaignId: campaign.id, kind: 'place', name, regionId }), id, parts: [{ ...newPart(text), id: part }] });
    if (fresh) return { id, ...line, was: { name, regionId, words } };
    return writeOver(record, { id, ...line, was: { name: record.name, regionId: record.regionId || null, words: longHash(partsOf(record).find((p) => p.id === part)?.text || '') } });
  }
  return writeOver(now, { ...made[key], ...line });

  async function writeOver(page, mine) {
    if (!mine.was) return mine;
    let was = mine.was;
    const its = partsOf(page).find((p) => p.id === part);
    const same3 = page.name === name && (page.regionId || null) === regionId && (!its || longHash(its.text) === words);
    if (same3) return { ...mine, was: { name, regionId, words: its ? words : was?.words } };
    await changePage(page, (p) => {
      was = { ...was, ...follow(p, mine.was, { name, regionId }) };
      const said = list(p.parts).find((x) => x?.id === part);
      if (said && longHash(String(said.text)) === mine.was?.words) { said.text = text; was.words = words; }
      return p;
    });
    return { ...mine, was };
  }
}

/** The pins on the picture, each called what its region or page is called now. One the DM moved stays where it is, and one they took off stays off. `made` is changed by it. */
function layPinsOn(map, world, made, named, anew) {
  const pins = list(map.pins).filter(Boolean);
  const put = (key, link) => {
    const m = made[key];
    if (!m || m.x === undefined || m.y === undefined || !named(key, m.id)) return;
    let label = named(key, m.id).name || '';
    const id = `pin-${longHash(`${world.key}\n${key}`)}`;
    const had = pins.find((p) => p.id === id);
    if (had) {
      const [x, y, was] = m.pin || [had.x, had.y, had.label];        // another window put it there just now
      if (had.x === x && had.y === y) Object.assign(had, { x: m.x, y: m.y });
      if (had.label === was) had.label = label;
      else label = was;
      made[key] = { ...m, pin: [had.x === m.x && had.y === m.y ? m.x : x, had.x === m.x && had.y === m.y ? m.y : y, label] };
    } else if (!m.pin || anew) {
      pins.push({ id, x: m.x, y: m.y, kind: 'location', label, note: '', tell: '', revealed: false, regionId: null, ...link(m.id) });
      made[key] = { ...m, pin: [m.x, m.y, label] };
    }
  };
  for (const s of world.states) put(`s${s.i}`, (id) => ({ linkKind: 'region', linkId: id, regionId: id }));
  for (const t of world.towns) put(`b${t.i}`, (id) => ({ linkKind: 'page', linkId: id, regionId: t.regionId ?? made[`s${t.state}`]?.id ?? null }));
  return { ...map, pins };
}

/**
 * Write it. `want` is { states, ties, towns: a key of TOWNS, picture: { image, w, h } or null }.
 * `tell(words)` hears how far it is. Resolves { campaign, map }: as they are saved.
 */
export async function bringIn(campaign, world, want, { pages, tell = () => {} }) {
  let c = campaign;
  if (want.states) c = await changeCampaign(c, (now) => { writeStates(now, world, want); });
  // Six at a time: a hundred towns are a hundred pages.
  const towns = townsFor(world, want.towns);
  const lines = {};
  let at = 0;
  const hand = async () => {
    while (at < towns.length) {
      const t = towns[at];
      at += 1;
      if (at % 10 === 0) tell(`${at} of ${towns.length} towns`);
      // eslint-disable-next-line no-await-in-loop
      lines[`b${t.i}`] = await writeTown(c, world, t, pages);
    }
  };
  const done = await Promise.allSettled(Array.from({ length: 6 }, hand));
  // What did get written is written down first, so that the same file goes on from there.
  const made = { ...madeOf(c, world), ...lines };
  let failed = done.find((d) => d.status === 'rejected')?.reason;
  let map = null;
  try {
    const maps = await listMaps(c);
    // Worked out like the ids of the pages, so that two windows make one map.
    const mapId = idOf(c, world, 'map', 'map');
    map = maps.find((m) => m.id === worldsOf(c)[world.key]?.map) || maps.find((m) => m.id === mapId) || null;
    if (!failed && (want.picture || map)) {
      const anew = !map;
      map ||= await addMap(c, maps, { id: mapId, name: world.name, ...want.picture, shown: false });
      if (!anew && want.picture) {
        // Another picture on the map that is there. Of a record that is read only the address of its picture comes, so nothing is compared.
        const now = await db.get('maps', map.id);
        await db.put('maps', { ...now, ...want.picture }, now);
      }
      const now = await db.list('pages');              // the towns as they were written just now
      const named = (key, id) => (key[0] === 's' ? c.regions : now).find((x) => x?.id === id);
      const before = structuredClone(made);
      map = await changeMap(map.id, (it) => layPinsOn(it, world, Object.assign(made, structuredClone(before)), named, anew));
    }
  } catch (err) { failed = err; }
  c = await changeCampaign(c, (now) => {
    const had = worldsOf(now)[world.key] || {};
    now.fromWorlds = { ...worldsOf(now), [world.key]: { ...had, name: world.name, w: world.w, h: world.h, at: had.at || new Date().toISOString(), made: { ...had.made, ...made }, ...(map ? { map: map.id } : {}) } };
  });
  if (failed) throw new Error(`Not all of it was saved. ${failed.message || failed} Drop the file again, and it goes on from there.`);
  return { campaign: c, map };
}

/** Whether a picture has the shape of the map: the maker saves only what is on its screen. */
export const fitsShape = (world, picture) => Math.abs((picture.w / picture.h) / (world.w / world.h) - 1) < 0.03;
