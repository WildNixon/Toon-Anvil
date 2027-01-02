/**
 * Two parts of the Campaign tab: the world as a picture (or as cards, where no
 * map has the regions on it), and one region.
 *
 * The picture is the DM's own map with a card on each pin that opens a region.
 * Nothing on it is made up: without such a map there is no picture.
 *
 * `S` is the screen as it stands (screen-mode.js). `desk` is what deck.js gives
 * for the numbers of the campaign: { campaign, tables, change, moveParty, priceChart }.
 */

import { el, toast } from '../../core/store.js';
import { addPage } from '../../core/pages.js';
import { PACE, chapterOf, openGaps } from '../../core/screen.js';
import { weatherFor } from '../../core/weather.js';
import { cardOn, holderOf, isPlace, layPins, layTies, pactsOf, peopleOf, placesIn, regionOf, regionPins, regionsOf, roadsIn } from '../../core/heights.js';
import { pictureOf } from '../../ui/map.js';
import { encounter } from './generators.js';
import { goHeight, isOpen, toWorld, unfold } from './heights.js';
import { box, btn, fine, fold, line, pick } from './screen-parts.js';
import { roadBox } from './screen-scene.js';
import { openQuests, stageQuests } from './quests.js';
import { bookLink, openMonster } from './shared.js';
import { newsLines } from './news.js';
import { pastBox } from './region-history.js';
import { personName } from './pointing.js';
import { fits, listed, tuck, work } from './desk-fit.js';

const nameOf = (x) => x?.name || 'No name';
export const heldWords = (campaign, region) => { const f = holderOf(campaign, region); return f ? `Held by ${nameOf(f)}` : 'Nobody holds it'; };

/* ------------------------------------------------------------------ */
/* the regions of the world                                            */
/* ------------------------------------------------------------------ */

function regionCard(campaign, region) {
  const holder = holderOf(campaign, region);
  const here = campaign.currentRegionId === region.id;
  const card = el('button', { type: 'button', class: `region-card${here ? ' is-here' : ''}`, 'data-region': region.id, 'data-keep': `region:${region.id}`,
    onClick: () => goHeight('region', region.id) }, el('strong', {}, nameOf(region)),
  el('span', { class: 'region-held' }, heldWords(campaign, region)), here ? el('span', { class: 'chip accent' }, 'The party') : null);
  if (holder?.colour) card.style.setProperty('--holder', holder.colour);
  return card;
}

const FEEL = (n) => (n <= -1 ? 'is-bad' : n >= 1 ? 'is-good' : '');

/** The regions on the DM's own map, or null where fewer than two of them have a pin. `map` is the whole record. */
function picture(campaign, map) {
  const found = map ? regionPins(map, campaign) : [];
  if (found.length < 2) return null;
  const regionOn = (id) => regionsOf(campaign).find((r) => r.id === id);
  const sizeOf = (id) => cardOn(nameOf(regionOn(id)), campaign.currentRegionId === id);
  const lay = layPins(found.map((p) => ({ ...p, tall: sizeOf(p.id).h })), map);
  const { w, h, at } = lay;
  const pins = found.filter((p) => at.has(p.id));
  const src = pictureOf(map);
  const host = el('div', { class: 'world-map', role: 'group', 'aria-label': `The regions on ${map.name || 'the map'}` });
  host.style.width = `${w}px`;
  host.style.aspectRatio = `${w} / ${h}`;
  const img = el('img', { alt: '', draggable: 'false' });
  if (typeof src === 'string') img.src = src; else src?.then?.((ready) => { img.src = ready; }, () => {});
  host.append(img);
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 100 100');
  svg.setAttribute('preserveAspectRatio', 'none');
  svg.setAttribute('aria-hidden', 'true');
  host.append(svg);
  const ties = [];
  const done = new Set();
  for (const p of pactsOf(campaign)) {
    if (!p.feeling) continue;
    for (const a of pins) {
      for (const b of pins) {
        const key = [a.id, b.id].sort().join('|');
        const hold = (id) => regionOn(id)?.heldBy;
        if (a === b || done.has(key) || hold(a.id) !== p.a.id || hold(b.id) !== p.b.id) continue;
        done.add(key);
        const [from, to] = [at.get(a.id), at.get(b.id)];
        const l = document.createElementNS(ns, 'line');
        for (const [k, v] of Object.entries({ x1: from.x, y1: from.y, x2: to.x, y2: to.y, class: FEEL(p.feeling) })) l.setAttribute(k, v);
        svg.append(l);
        ties.push({ from: a.id, to: b.id, words: p.words, feel: FEEL(p.feeling) });
      }
    }
  }
  layTies(ties, lay, lay).forEach((spot, i) => {
    if (!spot) return;
    const label = el('span', { class: `world-tie ${ties[i].feel}` }, ties[i].words);
    label.style.left = `${spot.x}%`;
    label.style.top = `${spot.y}%`;
    host.append(label);
  });
  for (const p of pins) {
    const card = regionCard(campaign, regionOn(p.id));
    // The whole of it, where the card has room for its beginning only.
    card.title = `${nameOf(regionOn(p.id))}. ${heldWords(campaign, regionOn(p.id))}`;
    card.style.setProperty('--lines', sizeOf(p.id).lines);
    card.style.left = `${at.get(p.id).x}%`;
    card.style.top = `${at.get(p.id).y}%`;
    host.append(card);
  }
  return { host, on: new Set(pins.map((p) => p.id)) };
}

const MANY = 12;
const REGIONS = 6;            // at first sight on the world, where much else stands, those on the picture too
/** The first of a long list, and the others behind a fold, so that a big book is no wall of buttons. */
const few = (key, cls, cards, most = MANY) => [most ? el('div', { class: cls }, cards.slice(0, most)) : null,
  cards.length > most ? fold(key, `And ${cards.length - most} more`, el('div', { class: cls }, cards.slice(most))) : null].filter(Boolean);

/** All of them: on the map those that have a pin and room, and the others as cards under it. */
export function regionsView(campaign, map) {
  const drawn = picture(campaign, map);
  const rest = regionsOf(campaign).filter((r) => !drawn?.on.has(r.id));
  return [drawn && el('div', { class: 'world-map-host' }, drawn.host),
    ...(rest.length ? few('regions', 'region-cards', rest.map((r) => regionCard(campaign, r)), Math.max(0, REGIONS - (drawn?.on.size || 0))) : [])].filter(Boolean);
}

/** The wars and the pacts, in words. */
export function pactLines(campaign, most = 6) {
  const all = pactsOf(campaign);
  return all.length ? el('ul', { class: 'pacts', 'aria-label': 'Wars and pacts' }, all.slice(0, most).map((p) => el('li', { class: FEEL(p.feeling) },
    el('strong', {}, nameOf(p.a)), p.both ? ' and ' : ' ', p.both ? el('strong', {}, nameOf(p.b)) : `${p.words} `, p.both ? `: ${p.words}` : el('strong', {}, nameOf(p.b)))),
  all.length > most ? el('li', { class: 'muted' }, `And ${all.length - most} more.`) : null) : null;
}

/* ------------------------------------------------------------------ */
/* one region                                                          */
/* ------------------------------------------------------------------ */

const typed = { place: '', find: '' };
const turn = new Map();         // region -> how often "Somebody else" was pressed

function headBox(S, region, desk) {
  const { campaign, tables } = desk;
  const sky = weatherFor(tables, { seed: campaign.seed, day: campaign.day, region });
  const here = campaign.currentRegionId === region.id;
  const set = (patch) => desk.change((c) => { const now = c.regions.find((r) => r.id === region.id); if (now) Object.assign(now, patch); });
  const terrains = Object.keys(tables?.terrain || {}).filter((k) => !k.startsWith('_'));
  return box(nameOf(region), el('p', {}, sky ? sky.summary : 'No sky here yet.', sky?.event ? ` Today: ${sky.event}` : ''),
    el('div', { class: 'region-set' },
      pick(`held:${region.id}`, 'Held by', [['', 'Nobody'], ...(campaign.factions || []).map((f) => [f.id, nameOf(f)])], holderOf(campaign, region)?.id || '', (id) => set({ heldBy: id || null })),
      pick(`land:${region.id}`, 'The land', terrains.map((k) => [k, k]), region.terrain, (terrain) => set({ terrain }))),
    el('div', { class: 'btnrow' }, here ? el('span', { class: 'chip accent' }, 'The party is here') : btn('Move the party here', () => desk.moveParty(region.id), { kind: 'small', keep: 'region:party' }),
      bookLink('places', region.id, 'Open it in the World book')),
    desk.priceChart(region.id));
}

function placesBox(S, region, redraw) {
  const places = placesIn(region.id, S.pages);
  const free = S.pages.filter((p) => isPlace(p) && !p.regionId && !(p.adventure && !p.within) && !regionOf(S.campaign, p, S.scenes));
  const make = async () => {
    const name = typed.place.trim();
    if (!name) { toast('Give the place a name', 'warn'); return; }
    let page = null;
    if (await S.act(async () => { page = await addPage({ campaignId: S.campaign.id, kind: 'place', name, regionId: region.id }); }, 'place:add') && page) {
      typed.place = '';
      S.put(page);
    }
  };
  const inside = (p) => {
    const n = S.scenes.filter((x) => x !== p && chapterOf(S.scenes, x.id) === p).length;
    const open = S.run ? 0 : openGaps(p).length;
    return [p.id === S.scene?.id && 'On the stage', n && `${n} part${n === 1 ? '' : 's'}`, open && `${open} open`].filter(Boolean).join(', ');
  };
  return box('Places', places.length ? few(`places:${region.id}`, 'place-cards', places.map((p) => el('button', { type: 'button', class: 'place-card', 'data-place-id': p.id, 'data-keep': `place:${p.id}`,
    onClick: () => goHeight('place', p.id) }, el('strong', {}, nameOf(p)), el('small', {}, inside(p))))) : fine('No place of this region is written down yet.'),
  unfold('places', 'Add a place', redraw, { small: true }),
  !isOpen('places') ? null : el('div', { class: 'heights-form', 'data-form': 'places' },
    el('div', { class: 'scr-pair' }, line('place-new', 'A new place', typed.place, (v) => { typed.place = v; }, { long: 80, hint: 'The Salt Bridge' }), btn('Add the place', make, { kind: 'small', keep: 'place:add' })),
    free.length ? pick('place-in', 'Or one you have', [['', 'Choose a page...'], ...free.slice(0, 200).map((p) => [p.id, nameOf(p)])], '', (id) => {
      const page = free.find((p) => p.id === id);
      if (page) S.act(() => S.write(page, (now) => ({ ...now, regionId: region.id })), `place:in:${id}`);
    }) : null));
}

function roadsBox(S, region) {
  const roads = roadsIn(S.pages.filter((p) => isPlace(p) && regionOf(S.campaign, p, S.scenes)?.id === region.id));
  return roads.length ? box('Roads', el('ul', { class: 'roads' }, roads.slice(0, 8).map(({ page, miles, days }) => el('li', {}, el('button', { type: 'button', class: 'book-link', onClick: () => goHeight('place', page.id) }, nameOf(page)),
    el('span', { class: 'muted fine' }, miles ? ` ${miles} miles, ${days} day${days === 1 ? '' : 's'} on foot` : ' No miles are written')))), fine(`A day is ${PACE.normal.miles} miles at a normal pace.`)) : null;
}

/** Whom they may meet: the same all day, until the DM asks for somebody else. */
function meetBox(S, region, desk) {
  const n = turn.get(region.id) || 0;
  const met = desk.tables?.terrain && S.ctx.monsters.length
    ? encounter(desk.tables, S.ctx.monsters, { seed: `${desk.campaign.seed}:${desk.campaign.day}:${region.id}:${n}`, terrain: region.terrain, level: S.level }) : null;
  const who = met?.monsters || [];
  return box('Who they meet on the road', who.length ? el('p', { class: 'scr-said' }, who.flatMap((m, i) => [i ? ', ' : '', `${m.count || 1} `, el('button', { type: 'button', class: 'book-link', onClick: () => openMonster(m.id) }, nameOf(m))]))
    : fine('The bestiary has nobody for this land at this level.'),
  who.length ? el('p', { class: 'fine' }, `${met.distance} away. ${who[0].count > 1 ? 'One of them' : 'It'} ${met.doing}.`) : null,
  fine(`Chosen for ${region.terrain} land and heroes of level ${S.level}. The same all day.`),
  el('div', { class: 'btnrow' }, btn('Somebody else', () => { turn.set(region.id, n + 1); S.redraw(); }, { keep: 'region:meet' })));
}

const said = (p) => { const words = String(p.notes?.at?.(-1) || '').replace(/\[([^\]]*)\]\([^)]*\)/g, '$1'); return words ? el('p', { class: 'muted fine' }, words.slice(0, 110)) : null; };
export const personRow = (S, p) => el('div', { class: 'desk-row' }, el('div', { class: 'grow' }, personName(S, p), said(p)));

function peopleBox(S, region) {
  const all = S.pages.filter((p) => isPlace(p) && regionOf(S.campaign, p, S.scenes)?.id === region.id);
  const people = peopleOf(region, all, S.people);
  return box('Its people', people.length ? people.slice(0, 6).map((p) => personRow(S, p)) : fine('Nobody yet. Whoever has this region or one of its places written as where they are stands here.'),
    people.length > 6 ? fold(`region-people:${region.id}`, `And ${people.length - 6} more`, people.slice(6, 60).map((p) => personRow(S, p))) : null);
}

/** What the DM kept of the world that moves, in this region. */
function newsBox(S, region, desk) {
  const lines = newsLines(desk.campaign, region.id, { keep: S.adopt, redraw: S.redraw });
  return lines.length ? box('What goes on here', ...lines) : null;
}

export function regionTab(S, id, desk, redraw) {
  const region = regionsOf(desk.campaign).find((r) => r.id === id);
  if (!region) {
    return el('div', {}, box('No region yet', fine('A region has its own sky, its own prices and its own people. Name the first one on the world.'),
      btn('To the world', toWorld, { kind: 'small' })));
  }
  const here = (q) => q.regionId === region.id;
  const quests = openQuests(desk.campaign, here) ? stageQuests(desk.campaign, here) : null;
  const past = pastBox(() => ({ campaign: S.campaign, keep: S.adopt }), region.id);
  if (fits(S)) {
    return work('region', { about: region.id, left: [headBox(S, region, desk), placesBox(S, region, redraw)], right: [newsBox(S, region, desk), past, peopleBox(S, region), quests, meetBox(S, region, desk)], folds: [
      tuck('region-roads', 'Roads from here', 'Which regions lie beside this one', roadsBox(S, region)),
      tuck('road', 'On the road', 'Miles, water and food, day by day', roadBox(S))] });
  }
  return el('div', { class: 'cockpit' }, el('div', { class: 'cockpit-main' }, headBox(S, region, desk), placesBox(S, region, redraw), roadBox(S)),
    el('div', { class: 'cockpit-rail' }, newsBox(S, region, desk), past, roadsBox(S, region), meetBox(S, region, desk), peopleBox(S, region), quests));
}
