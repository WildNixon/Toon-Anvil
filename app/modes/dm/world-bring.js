/**
 * What is dropped on the DM's screen and is no book: a map maker's file, and a
 * picture. The file is looked at first, with what is in it and a tick for each
 * part, and nothing is written before the DM presses (core/world-file.js). A
 * picture on a place is that place's map. On the world the DM says what it is of.
 *
 * A picture is only ever a picture: it is loaded as one here, kept as the maps
 * the DM adds by hand are, and drawn by <img> alone, where an SVG runs nothing.
 */

import { el, getState, toast } from '../../core/store.js';
import * as live from '../../core/live.js';
import { addMap, isAway, listMaps } from '../../core/campaign.js';
import { isPlace } from '../../core/heights.js';
import { TOWNS, bringIn, fitsShape, lookAtWorld, plainName, readWorldFile, worldsOf } from '../../core/world-file.js';
import { askSheet } from '../../ui/kit.js';
import { heightNow } from './heights.js';
import { btn } from './screen-parts.js';

const MAP_FILE = /\.(map|gz|json)$/i;
const PICTURES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif', 'image/svg+xml'];
const MOST_PICTURE = 8 * 1024 * 1024;        // as mapPicker() in deck.js

const isPicture = (f) => PICTURES.includes(f.type);
const onCampaign = () => getState().part === 'campaign';
/** Is one of these ours to take? Beside Campaign a picture has no place to go. */
export const oursAmong = (files) => files.some((f) => MAP_FILE.test(f.name) || (isPicture(f) && onCampaign()));

let busy = false;
/** One at a time. It says itself what went wrong. */
async function once(work) {
  if (busy) { toast('Something is being brought in already. Wait until it is done.', 'warn'); return; }
  busy = true;
  try { await work(); } catch (err) { toast(err.message || String(err), 'bad'); } finally { busy = false; }
}

/** The files that were dropped. What is a book goes to `books`. */
export async function takeFiles(S, files, books) {
  const maps = files.filter((f) => MAP_FILE.test(f.name));
  const pictures = files.filter(isPicture);
  const pdfs = files.filter((f) => /\.pdf$/i.test(f.name));
  if (pdfs.length) books(S, pdfs);
  await once(async () => {
    if (!S.campaign) throw new Error('A map goes into a campaign, and there is none yet. Begin one on Main.');
    if (isAway(S.campaign)) throw new Error('This campaign is put away. Take it out again before you add to it.');
    if (maps.length > 1 || pictures.length > 1) throw new Error('One map at a time, please: one file, and one picture of it if you have it.');
    const picture = pictures[0] ? await pictureIn(pictures[0]) : null;
    if (maps[0]) await world(S, maps[0], picture);
    else if (picture) await alone(S, picture);
  });
}

/** { image, w, h, name }, once the browser has shown that it is a picture. */
async function pictureIn(file) {
  const svg = file.type === 'image/svg+xml';
  if (file.size > MOST_PICTURE) throw new Error(`That picture is over 8 MB. ${svg ? 'Save the map as PNG there, and drop that.' : 'Save it smaller, and drop it again.'}`);
  const image = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error('That picture could not be read.'));
    reader.readAsDataURL(file);
  });
  const probe = new Image();
  await new Promise((resolve, reject) => {
    probe.onload = resolve;
    probe.onerror = () => reject(new Error(`That does not load as a picture.${svg ? ' Save it as PNG, and drop that.' : ''}`));
    probe.src = image;
  });
  if (!probe.naturalWidth || !probe.naturalHeight) throw new Error('That picture does not say how large it is. Save it as PNG, and drop that.');
  return { image, w: probe.naturalWidth, h: probe.naturalHeight, name: plainName(file.name.replace(/\.[a-z0-9]{2,5}$/i, '')) || 'A map' };
}
const only = ({ image, w, h }) => ({ image, w, h });

/** Everything on the screen reads it again: our own saves come over no wire. */
async function drawn(S) { await S.reread(); live.wake('maps'); }

/** What was asked was asked of one campaign. Another window may have put another one here since. */
function sameStill(S, campaign) {
  if (S.now()?.id !== campaign.id) throw new Error(`Nothing was brought in. You were asked about ${campaign.name}, and another campaign is open now. Drop it again where you want it.`);
}

/* ------------------------------------------------------------------ */
/* the map maker's file                                                */
/* ------------------------------------------------------------------ */

const many = (n, one, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;
const mind = ({ fresh, here, gone }) => [fresh ? `${fresh} new` : '', here ? `${here} here already` : '', gone ? `${gone} you removed, left out` : ''].filter(Boolean).join(', ') || 'none';

async function world(S, file, picture) {
  const { world: w, error } = await readWorldFile(file);
  if (error) throw new Error(error);
  const { campaign } = S;
  const look = lookAtWorld(campaign, w, S.pages);
  const again = Boolean(worldsOf(campaign)[w.key]);
  const has = again && (await listMaps(campaign)).some((m) => m.id === worldsOf(campaign)[w.key].map);
  const want = { states: w.states.length > 0, ties: w.ties.length > 0, towns: w.towns.length ? 'some' : 'none', picture: Boolean(picture) };
  const go = await askSheet(again ? `Bring in ${w.name} again?` : `Bring in ${w.name}?`, (done) => {
    const press = el('button', { type: 'button', class: 'act sheet-act', 'data-keep': 'world:go', onClick: () => done(true) }, 'Bring it in');
    const counts = {};
    const check = () => {
      ties.disabled = !want.states;
      counts.towns.textContent = `${mind(look.towns(want.towns))}.`;
      press.disabled = !want.states && !want.picture && want.towns === 'none';
    };
    const tick = (key, words, more) => {
      const box = el('input', { type: 'checkbox', checked: want[key], 'data-want': key, onChange: () => { want[key] = box.checked; check(); } });
      counts[key] = el('span', { class: 'muted' }, more ? `${more}.` : '');
      return [box, el('label', { class: 'world-tick' }, box, el('span', {}, `${words} `, counts[key]))];
    };
    const [, picRow] = picture ? tick('picture', 'The picture, with a pin on each') : [];
    const [, stateRow] = w.states.length ? tick('states', `${many(w.states.length, 'region')}, each with who holds it:`, mind(look.regions)) : [];
    const [ties, tieRow] = w.ties.length ? tick('ties', `${many(w.ties.length, 'war or pact', 'wars and pacts')}:`, mind(look.ties)) : [{}];
    const pick = el('select', { 'data-want': 'towns', 'aria-label': 'Which towns', onChange: () => { want.towns = pick.value; check(); } },
      Object.entries(TOWNS).map(([id, words]) => el('option', { value: id, selected: id === want.towns || null }, words)));
    counts.towns = el('span', { class: 'muted' });
    const townRow = w.towns.length ? el('label', { class: 'world-tick' }, el('span', {}, `Of ${many(w.towns.length, 'town')}:`), pick, counts.towns) : null;
    check();
    const left = [w.left.states && many(w.left.states, 'state'), w.left.towns && many(w.left.towns, 'town')].filter(Boolean).join(' and ');
    return [el('div', { class: 'world-look' }, stateRow, tieRow, townRow, picRow,
      picture && !fitsShape(w, picture) ? el('p', { role: 'status' }, 'The picture has another shape than the map, so the pins may stand wrong. The map maker saves only what it shows: show the whole map there, and save the picture again.') : null,
      picture || has ? null : el('p', {}, 'The pins need a picture. Show the whole map in the map maker, save it as PNG, and drop it here too, now or later.'),
      left ? el('p', {}, `${left} more are in the file than the app takes in. The smallest are left out.`) : null,
      again ? el('p', {}, 'What you changed or removed yourself stays as it is.') : null,
      el('p', { class: 'muted' }, 'Players can read the names of the regions. The rest is hidden from them until you show it.')), press];
  }, 'Leave it');
  if (!go) return;
  sameStill(S, campaign);
  toast('Bringing it in.', 'ok');
  try {
    await bringIn(S.now(), w, { ...want, picture: want.picture ? only(picture) : null }, { pages: S.pages, tell: (words) => toast(`Bringing it in: ${words}`, 'ok') });
    toast(`${w.name} is in your campaign.`, 'ok');
  } finally { await drawn(S); }
}

/* ------------------------------------------------------------------ */
/* a picture by itself                                                 */
/* ------------------------------------------------------------------ */

/** It is the map of this place from now on. One it had before stays among the maps. */
async function mapOfPlace(S, page, picture) {
  const { campaign } = S;
  const map = await addMap(campaign, await listMaps(campaign), { ...picture, name: page.name || picture.name, shown: false });
  await S.write(page, (now) => ({ ...now, mapId: map.id }));
  await drawn(S);
  toast(`It is the map of ${page.name || 'this place'} now. Players cannot see it yet.`, 'ok');
}

async function alone(S, picture) {
  const { campaign } = S;
  const at = heightNow(campaign, S);
  const here = at.h === 'place' && S.pages.find((p) => p.id === at.id);
  if (here) { await mapOfPlace(S, here, picture); return; }
  const worlds = Object.entries(worldsOf(campaign));
  const places = S.pages.filter((p) => isPlace(p) && p.name).sort((a, b) => a.name.localeCompare(b.name));
  const what = await askSheet('What is this a picture of?', (done) => {
    const pick = places.length ? el('select', { 'aria-label': 'The place' }, places.map((p) => el('option', { value: p.id }, p.name))) : null;
    return [...worlds.map(([key, w]) => el('button', { type: 'button', class: 'act sheet-act', onClick: () => done({ key }) }, `The map of ${w.name}, with its pins`)),
      el('button', { type: 'button', class: `act sheet-act${worlds.length ? ' ghost' : ''}`, onClick: () => done({ world: true }) }, worlds.length ? 'Another map of the world' : 'The world'),
      pick ? el('div', { class: 'world-look' }, el('label', { class: 'world-tick' }, el('span', {}, 'Or the map of'), pick), el('button', { type: 'button', class: 'act ghost sheet-act', onClick: () => done({ place: pick.value }) }, 'Of that place')) : null].filter(Boolean);
  }, 'Leave it');
  if (!what) return;
  sameStill(S, campaign);
  if (what.place) { await mapOfPlace(S, places.find((p) => p.id === what.place), picture); return; }
  if (what.world) {
    await addMap(campaign, await listMaps(campaign), { ...picture, shown: false });
    await drawn(S);
    toast('Added to your maps. Players cannot see it yet. Pin your regions on it, and the world stands on it.', 'ok');
    return;
  }
  // The regions and towns of that world, as they are called by now, where the file had them.
  const w = worldsOf(campaign)[what.key];
  if (!fitsShape(w, picture)) toast('The picture has another shape than the map, so the pins may stand wrong.', 'warn');
  const named = (letter, of) => Object.entries(w.made || {}).filter(([k]) => k[0] === letter).map(([k, m]) => ({ i: Number(k.slice(1)), rec: of(m.id) })).filter((x) => x.rec);
  const pseudo = { key: what.key, name: w.name, w: w.w, h: w.h, ties: [], left: {},
    states: named('s', (id) => campaign.regions.find((r) => r.id === id)).map(({ i, rec }) => ({ i, name: rec.name })),
    towns: named('b', (id) => S.pages.find((p) => p.id === id)).map(({ i, rec }) => ({ i, name: rec.name, regionId: rec.regionId || null })) };
  try { await bringIn(S.now(), pseudo, { states: false, ties: false, towns: 'none', picture: only(picture) }, { pages: S.pages }); } finally { await drawn(S); }
  toast(`It is the map of ${w.name} now, with its pins. Players cannot see it yet.`, 'ok');
}

/* ---- the same without dropping ---- */

/** A button for whoever would rather choose a file. */
export function worldButton(stand) {
  const file = el('input', { type: 'file', accept: '.map,.gz,.json,image/png,image/jpeg,image/webp,image/gif,image/svg+xml', multiple: true, hidden: true, 'aria-label': "A map maker's file, and its picture", 'data-world-file': '',
    onChange: (e) => { const files = [...e.target.files]; e.target.value = ''; if (files.length) takeFiles(stand(), files, () => {}); } });
  return el('span', {}, file, btn("A map maker's file", () => file.click(), { keep: 'world:file' }));
}
