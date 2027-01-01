/**
 * Monsters, magic items and maps that the DM or a model adds to a scene, on the
 * DM's one screen. Monsters stand on Combat, the others on Out of combat. How
 * they are made and kept is at the top of core/scene-things.js.
 */

import { el, toast } from '../../core/store.js';
import { db } from '../../core/db.js';
import { addMap, listMaps } from '../../core/campaign.js';
import { newId } from '../../core/pages.js';
import { oddNumber, wordsOf } from '../../core/screen.js';
import { coinsNamed, itemsNamed, THINGS, dropIdea, dropThing, ideasOf, keepThing, layOut, likes, pictureWords, putIdea, putPicture, readThing, recordOf, roomsIn, thingAsk, thingsOf } from '../../core/scene-things.js';
import { drawFor } from '../../core/portraits.js';
import { goesOut } from '../../core/providers.js';
import { showSheet } from '../../ui/kit.js';
import { describeItem } from '../shop/describe.js';
import { dmData, openInWorld, openMonster } from './shared.js';
import { IDEA, canWrite, priceWords, whoDoes, writeAll, writingNow } from './screen-model.js';
import { area, box, btn, fine, line, pick } from './screen-parts.js';
import { asDraft, madeLine } from './draft-keys.js';
import { along, lookLine } from './voice.js';
import { withLook } from '../../core/book-voice.js';

const BOX = { foe: 'Monsters of your own', item: 'Treasure here', map: 'The map' };
const STORE = { foe: 'custom-monsters', item: 'custom-items' };
let form = null;          // { id, kind, name, like, text, by } while one is written
let wish = {};            // kind -> the few words typed for a model
let beingDrawn = '';        // the id of what is being drawn
export const forgetThing = () => { form = null; wish = {}; };

/** Can anybody invent one: here, or a service the DM has a key for? */
export const canInvent = () => canWrite() || Boolean(whoDoes(IDEA));
const sentAway = () => goesOut(whoDoes(IDEA));

const bookOf = (S, kind) => (kind === 'foe' ? S.ctx.monsters : S.ctx.magicItems) || [];
/** The rulebook's name of what a thing is like. */
export const nameOf = (S, x) => bookOf(S, x.kind).find((b) => b.id === x.like)?.name || '';

/**
 * What is asked for one of them. `here`: a model on this computer, which reads
 * the scene. Any other gets the DM's few words, the level, and names out of the rulebook.
 */
export function ideaAsk(S, kind, { here, typed = '', seed = newId('sd') }) {
  const book = kind === 'map' ? [] : likes(kind, bookOf(S, kind), { level: S.level, seed, most: 40 });
  const ask = thingAsk(S.scene, kind, { level: S.level, about: S.root?.name || S.campaign?.name || '', book, words: here ? null : typed });
  return { ...ask, prompt: here && typed ? `${ask.prompt}\n\nWhat the Dungeon Master wants: ${typed.slice(0, 400)}` : ask.prompt, book };
}
const manner = (S) => along(S.campaign, IDEA, { not: wordsOf(S.scene) });
/** Put what came back on the page, to wait there. 0 when it cannot be used: it is in no form, or sets a number. */
export async function layIdea(S, page, kind, book, text, made, { here, old = null }) {
  const idea = readThing(text, kind, book);
  if (!idea || oddNumber(idea.text)) return 0;
  const mine = { ...idea, id: newId('th'), ...(here ? { read: true } : {}) };
  await S.write(page, (now) => putIdea(old ? dropIdea(now, old) : now, mine, made));
  return mine.id;
}

/**
 * Ask for one of them. It waits as an idea until the DM keeps it. A model here
 * may read the scene. A service outside gets the DM's few words, never the page.
 */
export function inventOne(S, kind) {
  const page = S.scene;
  const words = (wish[kind] || '').trim();
  if (sentAway() && !words) { toast(`Say in a few words what ${THINGS[kind]} you want. The scene itself is not sent.`, 'warn'); return null; }
  const here = !sentAway() && canWrite();
  // The scene is never sent, so no passage out of it is either.
  const goes = manner(S);
  const { system, prompt, book } = ideaAsk(S, kind, { here, typed: words });
  return writeAll([{ ask: { system, prompt }, goes, typed: words, from: here ? page.name || 'the scene' : 'your few words',
    words: here ? null : `${words}\n\n(With them go your party's level, how to answer, and ${book.length ? `${book.length} names out of the rulebook` : goes.leaves ? 'no names' : 'nothing else'}${goes.leaves}.)`, use: async (text, made) => {
    if (!await layIdea(S, page, kind, book, text, made, { here })) return 0;
    delete wish[kind];
    return 1;
  } }], S.redraw);
}

/** Keep it: its record first, so that the scene never names one that is not there. */
const keep = (S, x, by) => S.act(async () => {
  const page = S.scene;
  let record = null;
  if (STORE[x.kind]) {
    const base = bookOf(S, x.kind).find((b) => b.id === x.like);
    if (!base) throw new Error('Pick what it is like first. It has the numbers from there.');
    const made = recordOf(x, base);
    await db.put(STORE[x.kind], made);
    record = made.id;
    await dmData();
  } else if (roomsIn(x.text).length < 1) throw new Error('Write at least one room, for example: 1. Gate | a broken door | 2');
  await S.write(page, (now) => keepThing(now, { ...x, by, record }));
  form = null;
}, `thing:${x.id}`);

function editor(S) {
  const { kind } = form;
  const options = kind === 'map' ? [] : likes(kind, bookOf(S, kind), { level: S.level });
  // One picked at another level is still what it is like.
  if (form.like && !options.some((x) => x.id === form.like)) options.push(...bookOf(S, kind).filter((x) => x.id === form.like));
  const about = (x) => (kind === 'foe' ? `${x.name}, CR ${x.crText ?? x.cr}` : `${x.name}, ${x.rarity}`);
  return el('div', { class: 'scr-gap is-editing' }, line(`thing:name:${form.id}`, 'Name', form.name, (v) => { form.name = v; }, { long: 80 }),
    kind === 'map' ? null : pick(`thing:like:${form.id}`, 'Its numbers and rules are those of', [['', 'Pick one'], ...options.map((x) => [x.id, about(x)])], form.like, (v) => { form.like = v; }),
    area(`thing:text:${form.id}`, kind === 'map' ? 'One room on a line: number, name, what is there, where it leads' : 'How it looks and what it is about', form.text, (v) => { form.text = v; }, kind === 'map' ? 4000 : 1200),
    kind === 'map' ? fine('1. Gate | a broken door | 2, 3') : null,
    el('div', { class: 'btnrow' }, btn('Keep it', () => {
      if (!form.name.trim()) { toast('Give it a name', 'warn'); return; }
      keep(S, form, 'dm');
    }, { kind: 'small', keep: `scr:thing:keep:${form.id}` }), btn('Never mind', () => { form = null; S.redraw(); })));
}
const edit = (S, x) => { form = { id: x.id, kind: x.kind, name: x.name, like: x.like, text: x.text, picture: x.picture, read: x.read }; S.redraw(); };

/** A picture of it, by whoever draws: the DM reads the words and the price first. */
async function drawIt(S, x) {
  if (beingDrawn) return;
  beingDrawn = x.id;
  S.redraw();
  const page = S.scene;
  const map = x.kind === 'map';
  try {
    const r = await drawFor(map ? 'dm_scene_map' : 'dm_scene_picture', withLook(pictureWords(x, nameOf(S, x)), S.campaign?.voice, map ? 'dm_scene_map' : 'dm_scene_picture'), { full: map });
    if (!r.ok) { toast(r.reason || 'No picture came', 'bad'); return; }
    if (map) {
      const img = new Image();
      img.src = r.image;
      await img.decode();
      await addMap(S.campaign, await listMaps(S.campaign), { name: x.name, image: r.image, w: img.naturalWidth, h: img.naturalHeight, shown: false });
      toast('It is among the maps on Campaign, hidden from players. It is a picture: look whether the rooms are right.', 'ok');
    } else await S.write(page, (now) => putPicture(now, x.id, r.image));
  } catch (err) { toast(String(err.message || err), 'bad'); } finally { beingDrawn = ''; S.redraw(); }
}
const drawButton = (S, x) => {
  const job = x.kind === 'map' ? 'dm_scene_map' : 'dm_scene_picture';
  return whoDoes(job) ? btn(beingDrawn === x.id ? 'Drawing...' : `${x.kind === 'map' ? 'Paint this map' : x.picture ? 'Draw it again' : 'Draw it'}${priceWords(job)}`, () => drawIt(S, x),
    { off: Boolean(beingDrawn), keep: `scr:draw:${x.id}` }) : null;
};

/* ---- the map ---- */

const NS = 'http://www.w3.org/2000/svg';
const svg = (tag, attrs, ...inside) => { const n = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); n.append(...inside); return n; };
const CELL = [150, 96];

/** The rooms as boxes. `names` false: numbers alone, as players may see it. */
function drawing(rooms, { names = true, ink = 'currentColor', paper = 'none' } = {}) {
  const { cells, ways, w, h } = layOut(rooms);
  const mid = (n) => { const c = cells.find((x) => x.n === n); return [c.x * CELL[0] + CELL[0] / 2, c.y * CELL[1] + CELL[1] / 2]; };
  const words = (c) => { const { name } = rooms.find((r) => r.n === c.n); return name.length > 17 ? `${name.slice(0, 16)}...` : name; };
  return svg('svg', { viewBox: `0 0 ${w * CELL[0]} ${h * CELL[1]}`, width: w * CELL[0], height: h * CELL[1], role: 'img', 'aria-label': `A map with ${rooms.length} rooms. The list below says where each leads.`, class: 'scr-map' },
    ...ways.map(([a, b]) => { const [[x1, y1], [x2, y2]] = [mid(a), mid(b)]; return svg('line', { x1, y1, x2, y2, stroke: ink, 'stroke-width': 6, 'stroke-opacity': 0.45 }); }),
    ...cells.flatMap((c) => { const [x, y] = mid(c.n); return [svg('rect', { x: x - 60, y: y - 32, width: 120, height: 64, rx: 4, fill: paper === 'none' ? 'var(--panel)' : paper, stroke: ink, 'stroke-width': 2.5 }),
      svg('text', { x, y: names ? y - 4 : y + 8, 'text-anchor': 'middle', fill: ink, 'font-size': names ? 17 : 24, 'font-weight': 700 }, String(c.n)),
      ...(names ? [svg('text', { x, y: y + 17, 'text-anchor': 'middle', fill: ink, 'font-size': 13 }, words(c))] : [])]; }));
}

/** Among the campaign's maps, hidden and with numbers only, so that it can be put on the table. */
const toDeck = (S, x) => S.act(async () => {
  const [ink, paper] = ['#2b2413', '#fefaf1'];
  const pic = drawing(roomsIn(x.text), { names: false, ink, paper: '#f3ead6' });
  const [w, h] = [Number(pic.getAttribute('width')) * 2, Number(pic.getAttribute('height')) * 2];
  pic.setAttribute('xmlns', NS);
  pic.querySelectorAll('text').forEach((t) => t.setAttribute('font-family', 'sans-serif'));
  const img = new Image();
  img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(pic))}`;
  await img.decode();
  const canvas = el('canvas', { width: String(w), height: String(h) });
  const on = canvas.getContext('2d');
  on.fillStyle = paper;
  on.fillRect(0, 0, w, h);
  on.drawImage(img, 0, 0, w, h);
  await addMap(S.campaign, await listMaps(S.campaign), { name: x.name, image: canvas.toDataURL('image/png'), w, h, shown: false });
  toast('It is among the maps on Campaign, hidden from players', 'ok');
}, `map:${x.id}`);

function mapOf(x) {
  const rooms = roomsIn(x.text);
  return el('div', {}, el('div', { class: 'scr-map-host' }, drawing(rooms)),
    el('ol', { class: 'scr-rooms' }, rooms.map((r) => el('li', { value: String(r.n) }, el('strong', {}, r.name), r.text ? `: ${r.text}` : '', r.to.length ? el('span', { class: 'muted fine' }, ` Leads to ${r.to.join(', ')}.`) : null))));
}

/* ---- the box ---- */

const BY = { ai: 'A model wrote this' };
const what = (S, x) => (x.kind === 'map' ? mapOf(x) : el('div', {}, el('p', {}, x.text), nameOf(S, x) ? fine(`Its numbers and rules: ${nameOf(S, x)}.`) : null));

function kept(S, x) {
  const read = x.kind === 'foe' ? () => openMonster(x.record) : () => {
    const item = bookOf(S, 'item').find((i) => i.id === x.record);
    if (item) showSheet(item.name, () => el('div', {}, fine(item.rarity || ''), ...String(item.text || '').split('\n\n').map((t) => el('p', {}, t.replace(/_/g, ''))))); else toast('That item is gone', 'warn');
  };
  return el('div', { class: 'scr-if', 'data-thing': x.kind }, el('p', { class: 'scr-when' }, x.name),
    x.picture ? el('img', { class: 'scr-picture', src: x.picture, alt: `Picture of ${x.name}`, width: '128', height: '128' }) : null, what(S, x),
    !S.run && x.read && whoDoes(x.kind === 'map' ? 'dm_scene_map' : 'dm_scene_picture') ? fine('A model read your book for this, so a picture is asked for without its name and words.') : null,
    S.run || !whoDoes(x.kind === 'map' ? 'dm_scene_map' : 'dm_scene_picture') ? null : lookLine(S.campaign, x.kind === 'map' ? 'dm_scene_map' : 'dm_scene_picture'), el('div', { class: 'btnrow' },
    x.kind === 'map' ? btn('Put it among the maps', () => toDeck(S, x), { keep: `scr:map:${x.id}` }) : btn(x.kind === 'foe' ? 'Read the stat block' : 'Read the rules', read, { name: `Read ${x.name}` }),
    x.kind === 'item' ? btn('Hand it out', () => openInWorld('loot', { name: x.name, from: S.scene.name }), { name: `Hand out ${x.name}` }) : null,
    S.run || !BY[x.by] ? null : el('span', { class: 'chip' }, BY[x.by]),
    S.run ? null : drawButton(S, x),
    S.run ? null : btn('Change', () => edit(S, x), { name: `Change ${x.name}` }),
    S.run ? null : btn('Take it out', () => S.page((now) => dropThing(now, x.id)), { name: `Take ${x.name} out of the scene` })));
}

const idea = (S, x) => asDraft(el('div', { class: 'scr-gap', 'data-idea': x.kind }, el('p', { class: 'scr-when' }, el('span', { class: 'chip warn' }, BY.ai), ' ', x.name), what(S, x), madeLine(x.made)), {
  key: x.id, name: x.name, keep: () => keep(S, x, 'ai'), drop: () => S.page((now) => dropIdea(now, x.id)),
  another: canInvent() ? () => S.again(`idea-${x.kind}`, { old: x.id, typed: x.made?.words || '', made: x.made }) : null, busy: Boolean(writingNow()),
  more: [btn('Change', () => edit(S, x), { name: `Change ${x.name}` })] });

/* ---- the items the scene's own words name ---- */

const asItem = (x) => (x.magic ? { ...x.item, kind: 'magic', magical: true } : x.item);
/** The items of the books that this scene names, with what the books say of each. */
export function namedHere(S) {
  if (!S.scene) return [];
  const books = { equipment: S.ctx.sources().equipment, items: S.ctx.magicItems || [] };
  return itemsNamed(wordsOf(S.scene), books.items, books.equipment).map((x) => ({ ...x, about: describeItem(asItem(x), books), cost: x.item.cost || '' }));
}
const readItem = (x) => showSheet(x.name, () => el('div', {}, x.about.facts.length || x.cost ? el('p', { class: 'item-facts' }, [...x.about.facts, x.cost && `Costs ${x.cost}`].filter(Boolean).join(' \u00b7 ')) : null,
  ...String(x.about.text || 'The book says no more of it.').split('\n\n').map((t) => el('p', {}, t.replace(/_/g, '')))));
/** Each with its numbers in a line, the whole of it a press away, and the way to hand it out. */
function namedRows(S) {
  const named = namedHere(S);
  const coins = coinsNamed(wordsOf(S.scene));
  if (!named.length && !coins.length) return [];
  return [el('span', { class: 'eyebrow scr-sub' }, 'Named in the text'),
    ...named.map((x) => el('div', { class: 'scr-if scr-named', 'data-named': x.id }, el('p', { class: 'scr-when' }, x.count > 1 ? `${x.count} \u00d7 ` : '', x.name, ' ', el('span', { class: 'chip' }, x.magic ? 'Magic item' : 'Gear')),
      fine([...x.about.facts, x.cost && `Costs ${x.cost}`].filter(Boolean).join(' \u00b7 ') || 'The book has no numbers for it.'),
      el('div', { class: 'btnrow' }, btn('Read the rules', () => readItem(x), { name: `Read ${x.name}`, keep: `scr:named:read:${x.id}` }),
        btn('Hand it out', () => openInWorld('loot', { name: x.name, from: S.scene.name }), { name: `Hand out ${x.name}`, keep: `scr:named:hand:${x.id}` })))),
    coins.length ? el('p', { class: 'scr-named-coins' }, el('span', { class: 'chip' }, 'Coins'), ` ${coins.join(', ')}`) : null,
    fine('The app found these names in the scene. It does not know whether they are treasure.')];
}

/** One kind of them. While the screen runs, only what was kept. */
export function thingsBox(S, kind) {
  if (!S.scene) return null;
  const have = thingsOf(S.scene, kind);
  const named = kind === 'item' ? namedRows(S) : [];
  if (S.run && !have.length && !named.length) return null;
  const a = THINGS[kind];
  return box(BOX[kind], have.filter((x) => form?.id !== x.id).map((x) => kept(S, x)), named, S.run ? null : [
    ...ideasOf(S.scene, kind).filter((x) => form?.id !== x.id).map((x) => idea(S, x)),
    canInvent() && form?.kind !== kind ? line(`thing:wish:${kind}`, sentAway() ? `What ${a} do you want? Only these words are sent${manner(S).leaves}` : `What ${a} do you want? You can leave this empty`, wish[kind] || '', (v) => { wish[kind] = v; }, { long: 400 }) : null,
    form?.kind === kind ? editor(S) : el('div', { class: 'btnrow' }, btn(`Make a ${a}`, () => { form = { id: newId('th'), kind, name: '', like: '', text: '' }; S.redraw(); }, { keep: `scr:make:${kind}` }),
      canInvent() ? btn(`Draft a ${a}${sentAway() ? priceWords(IDEA) : ' with the model'}`, () => inventOne(S, kind), { off: Boolean(writingNow()), keep: `scr:invent:${kind}` }) : null)]);
}
