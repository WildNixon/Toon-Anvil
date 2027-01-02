/**
 * What somebody adds to a scene that the book does not have: a monster, a magic
 * item, a map. Written by hand or by a model; the way it is kept is the same.
 *
 *   page.run.things = [{ id, kind, name, text, like, record?, picture?, by }]   kept
 *   page.ideas      = [{ id, kind, name, text, like }]     a model's, not kept
 *
 * NO MODEL MAKES A NUMBER. A monster or an item is `like` one of the rulebook's
 * and has its numbers and its rules; new are the name, the look and what it is
 * up to. Keeping one saves it with the DM's own monsters or items (`record`),
 * for the DM alone. So whatever takes one of those takes it: the fight, the
 * forecast, the treasure.
 *
 * `read` is on one that a model wrote with the page before it. Its words may be
 * the book's, so they go to nobody else: see pictureWords().
 *
 * A map is a list of rooms, `text`, one on a line: "1. Hall | cold | 2, 3".
 * The app draws it.
 */

import { CR_XP } from './rules2024.js';
import { bare, draftAsk, madeOf, sceneOf, withCounts } from './screen.js';
import { longHash } from './pages.js';

export const THINGS = { foe: 'monster', item: 'magic item', map: 'map' };
const list = (x) => (Array.isArray(x) ? x : []);
const str = (x) => (typeof x === 'string' ? x : '');
const cut = (s, n) => str(s).replace(/\s+/g, ' ').trim().slice(0, n);
const whole = (x) => x && typeof x === 'object' && Object.hasOwn(THINGS, x.kind) && typeof x.id === 'string' && str(x.name).trim();

export const thingsOf = (page, kind = null) => list(page?.run?.things).filter((x) => whole(x) && (!kind || x.kind === kind));
/** The foes of a scene: the book's, as many as the DM fitted to the party, and those the DM added. */
export const foesOf = (page, read = sceneOf(page)) => withCounts(page, [...read.foes, ...thingsOf(page, 'foe').filter((x) => x.record).map((x) => ({ id: x.record, count: 1 }))]);
export const ideasOf = (page, kind = null) => list(page?.ideas).filter((x) => whole(x) && (!kind || x.kind === kind));

const clean = (x) => ({ id: x.id, kind: x.kind, name: cut(x.name, 80), like: str(x.like),
  text: x.kind === 'map' ? str(x.text).trim().slice(0, 4000) : cut(x.text, 1200), ...(x.read ? { read: true } : {}) });
const isPicture = (x) => typeof x === 'string' && x.length < 260000 && /^data:image\/(png|jpeg|webp);base64,/.test(x);
const without = (all, id) => list(all).filter((x) => x?.id !== id);

/** Each takes a page as it is saved now and returns it changed, for changePage(). */
export const putIdea = (page, idea, made = null) => ({ ...page, ideas: [...without(page.ideas, idea.id), { ...clean(idea), ...madeOf(made) }] });
export const dropIdea = (page, id) => ({ ...page, ideas: without(page.ideas, id) });
export const keepThing = (page, thing) => ({ ...page, ideas: without(page.ideas, thing.id),
  run: { ...(page.run || {}), things: [...without(page.run?.things, thing.id), { ...clean(thing), by: thing.by || 'dm', ...(thing.record ? { record: thing.record } : {}), ...(isPicture(thing.picture) ? { picture: thing.picture } : {}) }] } });
export const putPicture = (page, id, picture) => ({ ...page, run: { ...(page.run || {}), things: list(page.run?.things).map((x) => (x?.id === id && isPicture(picture) ? { ...x, picture } : x)) } });
export const dropThing = (page, id) => ({ ...page, run: { ...(page.run || {}), things: without(page.run?.things, id) } });

/* ------------------------------------------------------------------ */
/* what it can be like                                                 */
/* ------------------------------------------------------------------ */

const MOST = 40;
const crOf = (m) => Number(m.cr) || 0;
const RARE = [['Common', 1], ['Uncommon', 1], ['Rare', 5], ['Very Rare', 11], ['Legendary', 17]];

/** The rulebook's that fit heroes of this level. For a model at most 40 of them, others for each scene. */
export function likes(kind, all, { level = 1, seed = '', most = Infinity } = {}) {
  const book = list(all).filter((x) => !x.custom && !x.dmOnly);
  const fit = kind === 'foe' ? book.filter((m) => m.cr !== null && m.cr !== undefined && crOf(m) <= level + 2 && crOf(m) >= Math.min(level / 4, 8))
    : book.filter((x) => RARE.some(([r, from]) => str(x.rarity).startsWith(r) && level >= from));
  if (fit.length <= most) return fit;
  return fit.map((x) => [longHash(`${seed}\n${x.id}`), x]).sort((a, b) => (a[0] < b[0] ? -1 : 1)).slice(0, most).map(([, x]) => x).sort((a, b) => a.name.localeCompare(b.name));
}

/** The DM's own record of a kept monster or item: the numbers and rules of `base`, a new name and look. */
export function recordOf(thing, base) {
  const { source, updatedAt, createdAt, shadowed, replaces, ...rest } = structuredClone(base);
  const own = { ...rest, id: `own-${longHash(thing.id)}`, name: cut(thing.name, 80), custom: true, dmOnly: true, basedOn: base.id };
  if (thing.kind === 'foe') {
    return { ...own, xp: Number(base.xp) || CR_XP[base.cr] || 0, traits: [...(thing.text ? [{ name: 'What it is', text: cut(thing.text, 1200) }] : []), ...list(base.traits)] };
  }
  return { ...own, text: [cut(thing.text, 1200), str(base.text)].filter(Boolean).join('\n\n') };
}

/* ------------------------------------------------------------------ */
/* a model on this computer                                            */
/* ------------------------------------------------------------------ */

const WANTS = {
  foe: 'Invent one creature that belongs in this scene and is not in it yet.',
  item: 'Invent one magic item that somebody could find in this scene.',
  map: 'Lay out the place of this scene as 4 to 9 rooms or spots.',
};

/** The question: { system, prompt }. `book` are the likes() it may pick from. */
export function thingAsk(page, kind, { level = 1, about = '', book = [], words = null } = {}) {
  // `words` are for a service outside this computer. Then nothing of the page goes, and no name of the book.
  const wish = cut(words, 400);
  const scene = words !== null ? `Heroes of level ${level}. What the Dungeon Master wants: ${wish}`
    : `${draftAsk(page, [], { level, about }).prompt.split('\n\nTHE GAPS')[0]}`;
  const form = kind === 'map'
    ? 'Answer with a first line "NAME: " and the name of the place. Then one line for each room: its number, a full stop, its name, " | ", what is there in a few words, " | ", the numbers of the rooms it leads to. For example: "1. Gate | a broken door | 2, 3". Every room can be reached.'
    : `Answer with three lines. "NAME: " and a new name of your own. "LIKE: " and the one from the list that it is most like, exactly as written there. "TEXT: " and in two or three sentences how it looks and what it ${kind === 'foe' ? 'wants here' : 'is known for'}. Give no numbers and no rules.`;
  return { system: `You help a Dungeon Master get one scene of an adventure ready to play. Do not contradict the scene. ${form}`,
    prompt: `${scene}\n\n${WANTS[kind]}${kind === 'map' ? '' : `\n\nTHE LIST\n${book.map((x) => x.name).join('\n')}`}` };
}

/** The words for a picture of it. `like`: the rulebook's name of what it is like, which is all that one with `read` may say. */
export const pictureWords = (x, like = '') => {
  if (x.kind === 'map') {
    const rooms = roomsIn(x.text);
    return `Map ${x.read ? '' : `of ${x.name} `}for a fantasy adventure, seen from straight above. ${x.read ? `${rooms.length} rooms` : `Rooms: ${rooms.map((r) => r.name).join(', ')}`}. No letters and no numbers on it.`;
  }
  return `${x.kind === 'foe' ? 'Fantasy monster, whole body' : 'Fantasy magic item, alone on a plain ground'}. ${x.read ? `Like this: ${like}` : `${x.name}. ${cut(x.text, 300)}`}`;
};

/** What came back as an idea without its id, or null when it cannot be used. */
export function readThing(answer, kind, book = []) {
  const text = str(answer).replace(/\*\*/g, '');
  const field = (name, rest = '') => cut(new RegExp(`^\\s*${name}:\\s*(.+${rest})`, 'im').exec(text)?.[1], 1200);
  const name = cut(field('NAME').replace(/^["\u201c]|["\u201d]$/g, ''), 80);
  if (!name) return null;
  if (kind === 'map') {
    const rooms = roomsIn(text);
    return rooms.length > 1 ? { kind, name, like: '', text: roomLines(rooms) } : null;
  }
  const like = field('LIKE').toLowerCase().replace(/[.\s]+$/, '');
  const base = book.find((x) => x.name.toLowerCase() === like) || book.find((x) => like && (like.includes(x.name.toLowerCase()) || x.name.toLowerCase().includes(like)));
  const said = field('TEXT', '(?:\\n(?!\\s*[A-Z]+:).+)*');
  return base && said ? { kind, name, like: base.id, text: said } : null;
}

/* ------------------------------------------------------------------ */
/* a map out of a list of rooms                                        */
/* ------------------------------------------------------------------ */

const MOST_ROOMS = 30;

/** "1. Gate | a broken door | 2, 3" on each line: [{ n, name, text, to }]. A way goes both ways. */
export function roomsIn(text) {
  const rooms = [];
  for (const raw of str(text).split('\n')) {
    const m = /^\s*(\d{1,2})[.):]\s*([^|]+?)\s*(?:\|\s*([^|]*?)\s*)?(?:\|\s*([^|]*))?$/.exec(raw);
    if (!m || rooms.length >= MOST_ROOMS || rooms.some((r) => r.n === Number(m[1]))) continue;
    rooms.push({ n: Number(m[1]), name: cut(bare(m[2]), 60), text: cut(bare(m[3]), 240), to: [...str(m[4]).matchAll(/\d{1,2}/g)].map((x) => Number(x[0])) });
  }
  const at = new Map(rooms.map((r) => [r.n, r]));
  for (const r of rooms) r.to = [...new Set(r.to)].filter((n) => n !== r.n && at.has(n));
  for (const r of rooms) for (const n of r.to) if (!at.get(n).to.includes(r.n)) at.get(n).to.push(r.n);
  return rooms;
}
export const roomLines = (rooms) => rooms.map((r) => `${r.n}. ${r.name} | ${r.text} | ${r.to.join(', ')}`).join('\n');

const AROUND = [[1, 0], [0, 1], [-1, 0], [0, -1]];
const SIDES = { north: [0, -1], east: [1, 0], south: [0, 1], west: [-1, 0] };

/**
 * Where each room stands: { cells: [{ n, x, y }], ways: [[n, n]], w, h }, on a
 * grid with a room in each cell. Rooms that lead to each other stand side by
 * side where there is room. The same list gives the same map. `joins`, [{ a, b, wall }], are ways
 * whose side is known: through the east wall of a, b stands east of it.
 */
export function layOut(rooms, joins = []) {
  const at = new Map();
  const taken = new Set();
  const put = (n, x, y) => { at.set(n, { n, x, y }); taken.add(`${x},${y}`); };
  const free = (x, y) => !taken.has(`${x},${y}`);
  const near = ({ x, y }) => {
    for (const [dx, dy] of AROUND) if (free(x + dx, y + dy)) return [x + dx, y + dy];
    for (let r = 1; ; r += 1) for (let dy = -r; dy <= r; dy += 1) for (let dx = -r; dx <= r; dx += 1) if (free(x + dx, y + dy)) return [x + dx, y + dy];
  };
  const by = new Map(rooms.map((r) => [r.n, r]));
  const wall = new Map(joins.flatMap((j) => (SIDES[j.wall] ? [[`${j.a}-${j.b}`, SIDES[j.wall]], [`${j.b}-${j.a}`, SIDES[j.wall].map((v) => 0 - v)]] : [])));
  /** On the side that is said, as near as there is a free cell, or else wherever there is room. */
  const beside = (from, to) => {
    const [dx, dy] = wall.get(`${from}-${to}`) || [0, 0];
    const c = at.get(from);
    for (let k = 1; (dx || dy) && k <= rooms.length; k += 1) if (free(c.x + dx * k, c.y + dy * k)) return [c.x + dx * k, c.y + dy * k];
    return near(c);
  };
  // Those whose side is known go first, before another has their place.
  const inTurn = (n) => (wall.size ? by.get(n).to.slice().sort((a, b) => wall.has(`${n}-${b}`) - wall.has(`${n}-${a}`)) : by.get(n).to);
  for (const start of rooms) {
    if (at.has(start.n)) continue;
    // One that nothing leads to stands below the others.
    put(start.n, 0, at.size ? Math.max(...[...at.values()].map((c) => c.y)) + 1 : 0);
    const next = [start.n];
    while (next.length) {
      const n = next.shift();
      for (const to of inTurn(n)) if (!at.has(to)) { put(to, ...beside(n, to)); next.push(to); }
    }
  }
  const cells = [...at.values()];
  const [left, top] = [Math.min(0, ...cells.map((c) => c.x)), Math.min(0, ...cells.map((c) => c.y))];
  for (const c of cells) { c.x -= left; c.y -= top; }
  return { cells, ways: rooms.flatMap((r) => r.to.filter((n) => n > r.n).map((n) => [r.n, n])),
    w: Math.max(0, ...cells.map((c) => c.x)) + 1, h: Math.max(0, ...cells.map((c) => c.y)) + 1 };
}

/* ------------------------------------------------------------------ */
/* the things a scene's own words name                                 */
/* ------------------------------------------------------------------ */

const LOOT = /\b(treasure|chest|coffer|contains?|holds?|carr(?:y|ies|ying)|hidden|hides?|loot|pouch|sack|purse|hoard|finds?|found|reward|wears?|wields?|pockets?)\b/i;
const escaped = (w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const sentences = (text) => String(text || '').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').split(/(?<=[.!?])\s+|\n+/).filter((s) => s.trim());

/**
 * The items of the books that the text names: [{ id, name, magic, count, item }], in the order they are named.
 * A magic item counts wherever its name stands. A plain thing (a rope, a lamp) is scenery as often as not, so it
 * counts only in a sentence that speaks of treasure, of carrying or of finding. The longest name wins: "Potion of
 * Healing" is not also a "Potion". `gear` is the equipment book: { weapons, armor, gear }.
 */
export function itemsNamed(text, magic = [], gear = null) {
  const plain = [...list(gear?.weapons), ...list(gear?.armor), ...list(gear?.gear)];
  const low = String(text || '').toLowerCase();
  // One word of a name ("ring", "staff", "rod") is a word of the language too: such a name counts as a plain thing does.
  const books = [...list(magic).map((item) => ({ item, magic: true })), ...plain.map((item) => ({ item, magic: false }))]
    .filter((b) => typeof b.item?.name === 'string' && b.item.name.length > 2).sort((a, b) => b.item.name.length - a.item.name.length)
    .map((b) => ({ ...b, sure: b.magic && /\s/.test(b.item.name.trim()), words: b.item.name.trim().split(/\s+/) }))
    // Only a name whose first word stands in the text at all is worth a pattern.
    .filter((b) => low.includes(b.words[0].toLowerCase()))
    .map((b) => {
      // "Potions of Healing": the first word may stand in the plural, and so may the last. A name may begin with "+" or end with ")".
      const [first, ...more] = b.words.map(escaped);
      return { ...b, how: new RegExp(`(?:\\b(\\d{1,3}|a|an|the|one|two|three|four|five|six)\\s+)?(?<![\\w+])${[`${first}(?:s|es)?`, ...more].join('\\s+')}(?:s|es)?(?!\\w)`, 'i') };
    });
  const found = new Map();
  for (const said of sentences(text)) {
    let rest = said;
    const loot = LOOT.test(said);
    for (const b of books) {
      if (!b.sure && !loot) continue;
      const m = b.how.exec(rest);
      if (!m) continue;
      // "The chest", "the staff of the inn": a plain word with "the" is the room's own, and no find.
      if (!b.sure && /^the$/i.test(m[1] || '')) continue;
      rest = rest.replace(b.how, ' ');
      const n = { two: 2, three: 3, four: 4, five: 5, six: 6 }[String(m[1]).toLowerCase()] || (/^\d+$/.test(m[1] || '') ? Number(m[1]) : 1);
      const key = `${b.magic ? 'm' : 'g'}:${b.item.id || b.item.name}`;
      const at = text.indexOf(said) * 1000 + m.index;
      if (found.has(key)) found.get(key).count += n; else found.set(key, { id: b.item.id || b.item.name, name: b.item.name, magic: b.magic, count: n, item: b.item, at });
    }
  }
  return [...found.values()].sort((a, b) => a.at - b.at).map(({ at, ...x }) => x);
}
/** The coins a text names, as it says them: ["120 gp", "40 sp"]. */
export const coinsNamed = (text) => [...String(text || '').matchAll(/\b(\d{1,3}(?:,\d{3})*|\d+)\s?(cp|sp|ep|gp|pp)\b/gi)].map((m) => `${m[1]} ${m[2].toLowerCase()}`);
