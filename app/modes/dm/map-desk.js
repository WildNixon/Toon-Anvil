/**
 * The DM's side of a living map: which one is open, how it stands, and Play.
 *
 * The room that draws it is map-room.js. This goes on when that room is shut, so a DM
 * can look into the scene while the screens show it. What the DM sets up before
 * Play is kept with the scene (page.run.living, or campaign.screen.living for the
 * world). What moves after that is for this evening, and is over with Stop.
 */

import { getState, repaint, toast } from '../../core/store.js';
import { CLIENT_ID, db } from '../../core/db.js';
import * as live from '../../core/live.js';
import { listMaps } from '../../core/campaign.js';
import { longHash } from '../../core/pages.js';
import * as session from '../../core/session.js';
import * as sfx from '../../core/sfx.js';
import * as cast from '../../core/cast.js';
import { changeWhole, patched, playersSee, sceneMap, worldMap } from '../../core/living-map.js';
import { placeAbove, placeOf, placesIn } from '../../core/place-map.js';
import { FOOT } from '../../core/map-shape.js';
import { EFFECTS, asItStands, begin, cuesOf, doCue, nextCue, readState, withOwn } from '../../core/map-play.js';
import { regionOf, regionPins } from '../../core/heights.js';
import { keepLayOf } from '../../core/book-answers.js';
import { sceneWith } from '../../core/screen.js';
import { weatherFor } from '../../core/weather.js';
import { spoken } from '../../core/studio.js';
import { classOf } from '../../ui/classes.js';
import { aloudOf, linesOfPerson, openMade, soundsOf } from './made-here.js';
import { bedsNow, hush, lengthOf, playLine, playedFor, playingNow, startBed, stopBeds } from './lines.js';
import { nowPlaying, playBed, stopBed } from '../../core/providers.js';

const list = (x) => (Array.isArray(x) ? x : []);
let S = null;              // the DM's screen as it stood when it was drawn last
let at = null;             // 'world' or a page's id
let page = null;           // the scene, as it was saved last
const fresh = () => begin(Array.from(crypto.getRandomValues(new Uint32Array(3)), (n) => n.toString(36)).join(''));
let st = fresh();
let on = { tv: false, phones: false };
let playing = false;
let timer = null;
let watching = false;      // another device of the DM's plays it: that one has the clock and the sound
let hear = () => {};
let mapImage = null;       // the DM's own map of the world, for where its regions are
let clock = null;          // which page of the DM's has the clock, while it plays
let ours = false;          // this page put it on the screens, or did something to it
let released = false;      // it goes on on the screens, and this page looks at another map
let whose = null;          // the campaign that all of this is of

/** The line on the DM's screen that says what is shown (map-room.js) paints itself by this mark. */
export const STRIP = 'data-map-strip';
export const onDesk = (fn) => { hear = fn; };
const tell = () => { hear(); queueMicrotask(() => repaint(STRIP)); };

/** The screen was drawn again: names, heroes and the page may be newer, and it may be another campaign. */
export function stand(next) {
  const id = next.campaign?.id || null;
  const other = id && id !== whose;
  if (other && whose) {
    // What the screens show belongs to the other one. It goes off while that one still stands here.
    if (at && othersShow()) letGo(); else if (at) stop();
    at = null;
    page = null;
    st = fresh();
    mapImage = pinsOf = null;
  }
  S = next;
  if (other) { whose = id; asked = null; listens = false; resume(); }
  const newer = at && at !== 'world' ? pageOf(at) : null;
  if (newer && String(newer.updatedAt || '') >= String(page?.updatedAt || '')) page = newer;
  if (casting()) soon();
}
/** The scene with the short pages that are in it (core/screen.js, joinShort), or a page that is no scene. */
const pageOf = (id) => newest(S.scenes.find((p) => p.id === id) || S.pages.find((p) => p.id === id) || null);
/** What was saved here since the screen was drawn last. */
const savedHere = new Map();
const over = (saved, was) => (was.joined ? { ...saved, parts: was.parts, foes: was.foes, joined: was.joined } : saved);
function newest(p) {
  const saved = p && savedHere.get(p.id);
  return saved && String(saved.updatedAt || '') > String(p.updatedAt || '') ? over(saved, p) : p;
}
/** What is shown follows the scene and the heroes: it goes out again when the players would see another picture. */
let waits = false;
function soon() {
  if (waits) return;
  waits = true;
  queueMicrotask(() => { waits = false; const d = casting() && last?.picture ? desk() : null; if (d && JSON.stringify(picture(d)) !== JSON.stringify(last.picture)) send(); });
}
/** Where the regions are pinned on the DM's own map. Nobody asks for it before the world is opened. */
let pinsOf = null;
const needPins = () => { if (at === 'world' && pinsOf !== whose) { pinsOf = whose; readPins(); } };
async function readPins() {
  const mine = whose;
  try {
    const id = S.campaign.mapId || (await listMaps(S.campaign))[0]?.id;
    const got = id ? await db.get('maps', id) : null;
    if (mine !== whose) return;
    mapImage = got;
    if (at === 'world') { tell(); if (casting()) soon(); }
  } catch { /* without them the lands stand as they come */ }
}
let pins = null;
const news = () => { pins ||= live.subscribe(['maps'], () => { if (pinsOf && pinsOf === whose) readPins(); }); };

/* ---- the map ---- */

/** Who walks as the party: the heroes that somebody at the table plays, or all when nobody sits there. */
function party() {
  const all = (getState().characters || []).filter((c) => !c._error);
  const held = new Set(list(session.current()?.profiles).filter((p) => p.role === 'player').flatMap((p) => p.characterIds || []));
  return (session.isOpen() && held.size ? all.filter((c) => held.has(c.id)) : all).slice(0, 8)
    .map((c) => ({ id: c.id, name: c.name || 'Unnamed', cls: classOf(c) || '', down: c.hp?.current === 0 && c.hp?.max > 0 }));
}
const skyOf = (region) => { try { return region ? weatherFor(S.ctx.tables, { seed: S.campaign.seed, day: S.campaign.day, region })?.precip : null; } catch { return null; } };
const regions = () => list(S.campaign?.regions);
const keptPatch = () => (at === 'world' ? S.campaign?.screen?.living : page?.run?.living) || {};

/* ---- a whole place, out of all its pages (core/place-map.js) ---- */

let whole = { of: null, pages: null, is: null };
/** The page with the rooms of all its pages in it, where it is the head of a place, and otherwise as it is. */
function wholeOf(of) {
  if (!of?.within && !of?.adventure) return of;
  if (whole.of === of && whole.pages === S.pages) return whole.is;
  const raw = placesIn(S.pages).find((p) => p.page.id === of.id)?.page;
  const is = (raw && placeOf({ ...raw, run: of.run, layIdea: of.layIdea }, S.pages)) || of;
  whole = { of, pages: S.pages, is };
  return is;
}
/** The places of the adventure, for the list of maps: [{ id, name, rooms }]. */
export const placesHere = () => (S ? placesIn(S.pages).map((p) => ({ id: p.page.id, name: p.page.name || 'No name', rooms: p.rooms.length })) : []);
/** The place that a scene is a room of: { id, name, n }, or null. */
export function placeFor(page1) {
  const found = S && page1 ? placeAbove(page1, S.pages) : null;
  return found && { id: found.head.id, name: found.head.name || 'No name', n: found.n };
}
/** The room that this page is, as the map of its place has it. So its own map and a fight in it have that wall and that size. */
function asRoom(of) {
  const found = placeAbove(of, S.pages);
  const head = found && newest(found.head);
  if (!head?.run?.lay) return { of };
  const room = sceneMap({ page: wholeOf(head) }).rooms.find((r) => r.n === found.n);
  const lay = of.run?.lay || {};
  const feet = (v) => Math.min(400, Math.max(5, Math.round(v / FOOT / 5) * 5));
  const size = room?.sized && !lay.rooms?.[1] ? { w: feet(room.w), h: feet(room.h), shape: room.shape === 'round' ? 'round' : 'square' } : null;
  return { like: room, of: size ? { ...of, run: { ...of.run, lay: { ...lay, rooms: { ...lay.rooms, 1: size } } } } : of };
}

function base(which = at, kept = page) {
  const heroes = party();
  if (which === 'world') {
    return worldMap({ salt: keptPatch().salt || '', seed: keptPatch().seed || '', campaign: S.campaign, pages: S.pages, scenes: S.scenes, heroes, at: { ...Object.fromEntries(regionPins(mapImage, S.campaign).map((p) => [p.id, [p.x, p.y]])), ...keptPatch().at }, miles: Number(keptPatch().scan?.feet) || null, tall: Number(keptPatch().scan?.tall) || null, skies: Object.fromEntries(regions().map((r) => [r.id, skyOf(r)])) });
  }
  const head = wholeOf(kept);
  const { of, like = null } = head.place ? { of: head } : asRoom(kept);
  const i = S.scenes.findIndex((p) => p.id === which);
  const region = regions().find((r) => r.id === ((of.regionId || regionOf(S.campaign, of, S.scenes)?.id) || S.campaign.currentRegionId)) || null;
  const map = sceneMap({ page: of, like, monsters: new Map((S.ctx.monsters || []).map((m) => [m.id, m])), people: S.people, heroes, next: i >= 0 ? nextOf(i, of) : [], sounds: soundsOf(of), region, sky: skyOf(region) });
  const down = new Set(heroes.filter((h) => h.down).map((h) => `hero:${h.id}`));
  return { ...map, things: map.things.map((t) => (down.has(t.id) ? { ...t, fallen: true } : t)) };
}

/**
 * The map a fight is laid on: the scene that is open in the map room as it stands now, and otherwise the scene of the
 * DM's screen. { id, map, wind }, or null when there is no scene.
 */
export function mapForFight() {
  if (!S?.campaign) return null;
  const here = at && at !== 'world' && page && (!S.scene || at === S.scene.id || casting()) ? page : S.scene ? pageOf(S.scene.id) || S.scene : null;
  if (!here) return null;
  const map = patched(base(here.id, here), here.run?.living || {});
  const region = regions().find((r) => r.id === ((here.regionId || regionOf(S.campaign, here, S.scenes)?.id) || S.campaign.currentRegionId)) || null;
  let wind = null;
  try { wind = region ? weatherFor(S.ctx.tables, { seed: S.campaign.seed, day: S.campaign.day, region })?.wind || null : null; } catch { /* then there is none to speak of */ }
  return { id: here.id, surprised: here.run?.lay?.fight?.surprised || null, map: here.id === at ? asItStands(map, st) : map, wind };
}

/** The region the campaign is in now, for a fight that is in no scene. */
export const regionNow = () => regions().find((r) => r.id === S?.campaign?.currentRegionId) || null;

/** Where they go on to: what comes after this scene, and of a whole place what comes after its last room. */
function nextOf(i, of) {
  const inside = new Set((of.place?.rows || []).map((r) => r.page));
  let j = i + 1;
  while (S.scenes[j] && (inside.has(S.scenes[j].id) || (of.place && (S.scenes[j].depth ?? 1) > (of.depth ?? 1)))) j += 1;
  return S.scenes[j] ? [S.scenes[j]] : [];
}

/** Everything the room draws. `map` is as the DM set it up, `now` as it stands. */
export function desk() {
  if (!S?.campaign || !at || (at !== 'world' && !page)) return null;
  const patch = keptPatch();
  const map = patched(base(), patch);
  const lines = (p) => linesOfPerson(p.id.replace(/^person:/, '')).map((x) => spoken(x.text || '')).filter(Boolean);
  const shown = at === 'world' ? null : wholeOf(page);
  const cues = withOwn(cuesOf(map, shown, { lines }), patch.cues);
  return { at, page: shown, patch, map, cues, st, now: asItStands(map, st), playing: playing || watching, on, begun: playing || watching || st.done.length > 0, casting: on.tv || on.phones };
}
/** A fight on the squares of the scene that is shown: what the screens get then (lanes.js says it here). */
let arena = () => null;
export const overIt = (fn) => { arena = fn; };
export const fightMoved = () => { if (casting()) soon(); };
const picture = (d) => arena(d.at) || playersSee(d.now, { look: st.look, say: st.say, fx: st.fx, playing: d.playing, salt: st.salt });
export const seenByPlayers = () => { const d = desk(); return d && picture(d); };

/* ---- what goes out ---- */

// What a person pressed: { again, n, used }. Was another device quicker, it is done once more on top of what that one did.
let pressed = null;
const byHand = (fn, n = 0) => (...a) => {
  const before = pressed;
  pressed = { again: () => byHand(fn, n + 1)(...a), n, used: false };
  try { return fn(...a); } finally { pressed = before; }
};

function send() {
  tell();
  const d = desk();
  if (!d || !cast.canCast()) return;
  const body = d.casting ? { on: true, tv: on.tv, phones: on.phones, playing: d.playing, clock: playing ? CLIENT_ID : watching ? clock : null, table: session.isOpen(), map: at === 'world' ? 'world' : `scene:${at}`, campaignId: S.campaign.id, state: st, picture: picture(d) } : { on: false, table: session.isOpen() };
  if (!d.casting && !sent) return;
  sent = true;
  ours = ours || body.on;
  if (body.on) remember();
  last = body;
  const hand = pressed;
  cast.put(body).then(() => { if (body === last) { sent = body.on; lost = false; } }, (err) => {
    // Another device was quicker: what it has is taken over, and not overwritten by what stood here before.
    if (err.newer) {
      if (hand?.used) return;
      if (hand) hand.used = true;
      const where = at;
      cast.readCast().then(() => {
        // Stopped there, or another map: then it is not done again.
        if (hand && hand.n < 3 && casting() && at === where) hand.again();
        else toast('Another of your devices changed the map. Here it is as it stands now.', 'warn');
      });
      return;
    }
    if (body !== last) return;
    if (!cast.goesAgain(err)) {
      toast(`The screens did not get it: ${err.message || err}`, 'bad');
      lost = false;
      // No table any more, or no seat at it: then the server has taken everything off already.
      if ([401, 403, 409].includes(err.status)) offEverywhere();
      return;
    }
    if (!lost) toast(`The screens did not get it: ${err.message || err}. It goes again by itself.`, 'bad');
    lost = true;
    setTimeout(() => { if (body === last) send(); }, 3000);
  });
}
let sent = false;           // a screen may still show something: true until the server has taken it off
let last = null;
let lost = false;           // said once, and not each time it is tried
function offEverywhere() {
  const was = casting();
  sent = false;
  last = null;
  lost = false;
  if (!was) return;
  stopClock();
  quiet();
  playing = watching = false;
  on = { tv: false, phones: false };
  tell();
}
/** The table opened or closed, and the server took the map off every screen. Or another device of the DM's went on with it. */
cast.onCast((now) => {
  if (!now.on) { if (sent && !lost) offEverywhere(); return; }
  if (listens && (released || !cast.isMine(now)) && now.rev !== taken && ((at === null && !released) || sent || now.map === (at === 'world' ? 'world' : `scene:${at}`))) adopt(now);
});
const casting = () => on.tv || on.phones;

/** What the lands are drawn with, beside the campaign's id, which players have (core/living-map.js). */
function salted() {
  if (at === 'world' && S?.campaign && !keptPatch().salt) keep((p) => ({ ...p, salt: p.salt || fresh().salt }));
}

/** Open a map. The one that is shown goes on as it stood; another begins anew and leaves the screens. */
export function open(which) {
  news();
  if (which !== 'world') which = sceneWith(S.scenes, which)?.id || which;
  if (which === at) { salted(); tell(); return; }
  stopClock();
  const others = othersShow();
  // A sound that goes on belongs to the map it was started on.
  if (playing) quiet(); else if (at) quietBeds();
  playing = watching = false;
  rest = null;
  st = fresh();
  at = which;
  page = which === 'world' ? null : pageOf(which);
  if (S.campaign) openMade(S.campaign.id);
  needPins();
  if (sent && others) letGo(); else if (sent) on = { tv: false, phones: false };
  send();
  // It may be what the other device shows, and then it is opened as it stands there.
  if (!casting() && released) cast.readCast();
  salted();
}

// A page that is loaded again has another name. This tab still knows the last one it showed a map under.
const MINE = 'toon.map-desk';
const remember = () => { try { sessionStorage.setItem(MINE, CLIENT_ID); } catch { /* then it counts as another device's */ } };
const wasMine = (was) => { try { const id = sessionStorage.getItem(MINE); return Boolean(id) && (was.clock || was.by) === id; } catch { return false; } };
/** Another device of the DM's shows it, and this one only looks on. */
const othersShow = () => sent && casting() && (watching || !ours);
/** To look at another map does not end what another device shows. */
function letGo() {
  stopClock();
  on = { tv: false, phones: false };
  sent = ours = watching = false;
  last = taken = null;
  released = true;
}
/** What the screens show is what is open here, as it stands there. Did it fit? */
function adopt(was) {
  if (!S?.campaign || was.campaignId !== S.campaign.id || !was.map) return false;
  const which = was.map === 'world' ? 'world' : was.map.slice(6);
  if (which !== 'world' && !S.pages.some((p) => p.id === which)) return false;
  if (which !== at) { stopClock(); if (playing) quiet(); playing = false; rest = null; }
  at = which;
  page = pageOf(which);
  const said = st.say?.n || 0;
  st = readState(was.state);
  on = { tv: was.tv === true, phones: was.phones === true };
  // Played here, it goes on here for as long as nobody stops it there.
  // Two pressed Play: the last one has the clock and the sound.
  if (playing && (was.playing !== true || (was.clock && was.clock !== CLIENT_ID))) { stopClock(); quiet(); playing = false; rest = null; }
  // A moment that was pressed there has its time here, where the clock is.
  if (playing && st.say && st.say.n !== said) { stopClock(); hush(); voice = null; arm(Math.max(4, String(st.say.text || '').length / 13)); }
  clock = was.clock || null;
  // At the first look it may be this very page's, from before it was loaded again. What nobody plays is anybody's.
  const others = listens || (was.playing === true && !wasMine(was));
  ours = !others;
  released = false;
  watching = !playing && was.playing === true && !cast.isMine(was) && others;
  sent = true;
  lost = false;
  taken = was.rev;
  needPins();
  openMade(S.campaign.id);
  const d = desk();
  last = { picture: d && picture(d) };
  tell();
  return true;
}
// What is told after the first look is another device's.
let listens = false;
let taken = null;           // which of them was taken over last: the same one again is no news

let asked = null;
/** After a reload: what the screens show is what is open, and it waits for Play. True when there was something. */
export function resume() {
  asked ||= (async () => {
    const was = await cast.readCast();
    const found = !at && was.on && adopt(was);
    listens = true;
    if (found) salted();
    return Boolean(found);
  })();
  return asked;
}

/* ---- Play ---- */

let due = 0;
/** No moment follows by itself, and a recording that is still on its way is not begun. */
function stopClock() { clearTimeout(timer); timer = null; turn += 1; }
/** The next one comes after so many seconds. */
function arm(seconds) { clearTimeout(timer); due = Date.now() + seconds * 1000; timer = setTimeout(() => step(true), seconds * 1000); }

/**
 * All that was recorded for the map that is open: { under, once, aloud, people, bed, off }.
 * `under` goes on from Play to Stop, but for what the DM turned `off`. `bed` is one of the
 * app's own backgrounds, chosen for this map.
 */
export function heard(d = desk()) {
  const all = page ? soundsOf(page) : [];
  const own = d?.patch.sound || {};
  const people = (d?.map.things || []).filter((t) => t.kind === 'person').map((t) => ({ id: t.id, name: t.name, lines: linesOfPerson(t.id.replace(/^person:/, '')) })).filter((p) => p.lines.length);
  return { under: all.filter((x) => x.loop), once: all.filter((x) => !x.loop), aloud: page ? aloudOf(page) : [], people, bed: own.bed || null, off: list(own.off) };
}
export const linesHere = (thing) => linesOfPerson(String(thing).replace(/^person:/, ''));

let ownBed = null;          // the background that Play began, so that Stop ends that one and no other
function startUnder() {
  const { under, bed, off } = heard();
  for (const x of under) if (!off.includes(x.id)) startBed(x);
  if (bed && nowPlaying() !== bed) { ownBed = bed; const said = playBed(bed); if (said?.ok === false) toast(said.reason, 'bad'); }
}
function quietBeds() {
  stopBeds();
  if (ownBed && nowPlaying() === ownBed) stopBed();
  ownBed = null;
}
function quiet() { hush(); voice = null; quietBeds(); }
/** Another background, heard at once while it plays. One that was begun elsewhere in the app goes on. */
export function changeBed(bed) {
  if (!playing) return;
  if (ownBed && nowPlaying() === ownBed) stopBed();
  ownBed = null;
  if (bed && nowPlaying() !== bed) { ownBed = bed; playBed(bed); }
}

let voice = null;           // the recording that is heard now: { id, x, end }, with the second at which what stands on the screens is said
const silent = new Set();   // what could not be played: it is read out, and not tried again at each of its pieces
/** The recording that says these words, or the box they are a piece of. */
function recordingOf(a) {
  const words = spoken(a.text || '');
  if ((!page && !a.who) || !words) return null;
  return a.who ? linesOfPerson(a.who.replace(/^person:/, '')).find((l) => spoken(l.text || '') === words)
    : aloudOf(page).find((l) => spoken(l.text || '').includes(words));
}
/**
 * What is heard at the DM's computer: a recording where there is one, and the app's own
 * sounds. It gives back how long the words take, in seconds, so that the next moment waits for them.
 * `timed`: the one before it is over, and was not cut short.
 */
async function sound(cue, mine, timed) {
  for (const a of cue.acts) {
    if (a.do === 'fx' && EFFECTS[a.kind]?.[1]) sfx.play(EFFECTS[a.kind][1]);
    if (a.do === 'sound') { const x = (page ? soundsOf(page) : []).find((s) => s.id === a.id); if (x) startBed(x); }
  }
  // Of two who speak at once the screens show the last, so that one is heard.
  const a = cue.acts.filter((x) => x.do === 'say').at(-1);
  // A moment without words leaves the voice alone, and the next one waits until it is done.
  if (!a) return voice && playingNow() === voice.id ? Math.max(cue.wait, voice.end - playedFor() + 0.5) : cue.wait;
  const x = recordingOf(a);
  const goesOn = timed && x && voice?.id === x.id && playingNow() === x.id;
  if (!goesOn) { hush(); voice = null; }       // without a recording the DM says it
  const reads = Math.max(cue.wait, a.text.length / 16);
  if (!x || silent.has(x.id)) return reads;
  const length = await lengthOf(x);
  if (mine !== turn) return 0;
  if (!length) { silent.add(x.id); toast('A recording could not be played. Read it out.', 'bad'); return reads; }
  // A box is recorded in one go and shown in pieces: each begins where its words do.
  const all = spoken(x.text || '');
  const words = spoken(a.text);
  const from = (Math.max(0, all.indexOf(words)) / Math.max(1, all.length)) * length;
  voice = { id: x.id, x, end: from + (words.length / Math.max(1, all.length)) * length };
  if (!goesOn) playLine(x.id, x, from);
  return voice.end - (goesOn ? playedFor() : from) + 0.5;
}

let turn = 0;               // a wait that an older press asked for is no wait any more
let rest = null;            // what Pause held back: { left, voice, from }
/** One moment, by itself or by hand: the clock counts from it. */
function go(d, cue, timed = false) {
  const mine = turn += 1;
  rest = null;
  st = doCue(d.map, st, cue);
  send();
  arm(cue.wait);                               // a recording that does not come holds nothing up
  return sound(cue, mine, timed).catch(() => 0).then((takes) => { if (mine === turn && timer && takes) arm(takes); });
}
export const press = byHand((id) => {
  const d = desk();
  const cue = d?.cues.find((c) => c.id === id);
  return cue ? go(d, cue) : undefined;
});
function step(timed = false) {
  stopClock();
  const d = desk();
  if (!d) return;
  const cue = playing ? nextCue(d.cues, st) : null;
  if (cue) { go(d, cue, timed); return; }
  // Nothing follows: the words that were said do not stay before the map.
  if (st.say && !watching) { st = { ...st, say: null }; send(); } else tell();
}
/** Play: the screens show it, and what goes by itself goes. After Pause it goes on where it was. */
export const play = byHand(() => {
  if (!desk()) return;
  if (!on.tv && !on.phones) on = { tv: true, phones: true };
  playing = true;
  watching = false;
  silent.clear();
  const was = rest;
  rest = null;
  send();
  startUnder();
  if (!was) { step(); return; }
  if (was.voice) { voice = was.voice; playLine(voice.id, voice.x, was.from); }
  arm(was.left);
});
export const pause = byHand(() => {
  const speaks = voice && playingNow() === voice.id;
  rest = timer ? { left: Math.max(0.5, (due - Date.now()) / 1000), voice: speaks ? voice : null, from: speaks ? playedFor() : 0 } : null;
  turn += 1;
  playing = watching = false;
  stopClock();
  quiet();
  send();
});
/** The next one now, without the wait. */
export const next = byHand(() => { const d = desk(); const cue = d && nextCue(d.cues, st); if (cue) go(d, cue); else step(); });
/** Over: the screens go back to what they were, and the map to how it was set up. */
export const stop = byHand(() => {
  stopClock();
  turn += 1;
  rest = null;
  quiet();
  playing = watching = false;
  st = fresh();
  on = { tv: false, phones: false };
  send();
});
export const show = byHand((what, yes) => { on = { ...on, [what]: yes }; send(); });

/** The party goes into a room of the map: it comes into sight, they walk there, and the screens look at it. */
export const enter = byHand((id) => {
  const d = desk();
  const r = d?.map.rooms.find((x) => x.id === id);
  if (r) go(d, { id: `cue:room:${id}`, name: r.name, wait: 3, acts: [{ do: 'show', who: id }, { do: 'move', who: 'party', to: id }, { do: 'look', at: id }] });
});

/** One recording by hand: a second press stops it. What lies under goes on. */
export function toggleSound(x) {
  if (x.kind === 'sound') { if (bedsNow().includes(x.id)) stopBeds([x.id]); else startBed(x); } else { voice = null; playLine(x.id, x); }
}
export const isHeard = (x) => playingNow() === x.id || bedsNow().includes(x.id);
export const silence = () => quiet();

/* ---- what the DM changes ---- */

/** For good: it is saved with the scene. `change` gets what is kept and gives it back changed. */
/** What the DM kept of the sizes and places of the scene that is open (core/lay.js), or what a model found of them. */
export async function keepLay(change) {
  try {
    await writePage(page, (p) => { const { lay, ...run } = p.run || {}; const next = change(lay || null); return { ...p, run: next ? { ...run, lay: next } : run }; });
    send();
    return true;
  } catch (err) { toast(err.message || String(err), 'bad'); tell(); return false; }
}
/**
 * The rooms or lands were put in other places (scan-guide.js). What the DM had moved by hand goes along with its room,
 * and does not stay lying where there is none any more.
 */
export async function putAgain({ at: spots, edge, more, scan }) {
  const was = desk();
  if (!was) return false;
  const patch = keptPatch();
  const old = was.map;
  const ok = at === 'world'
    ? await keep((p) => changeWhole(p, { at: Object.fromEntries(was.map.lands.flatMap((l, i) => (spots[i + 1] ? [[l.region || l.id, spots[i + 1]]] : []))), scan }))
    : await keepLay((lay) => ({ ...lay, v: 1, no: lay?.no || [], at: spots, edge, more, scan }));
  if (!ok) return false;
  // With the book too, so that they are there when it comes in again. The map is saved already, whatever becomes of this.
  if (at !== 'world') keepLayOf(page, page?.run?.lay).catch(() => {});
  const now = base();
  const [from, to] = [old, now].map((m) => new Map([...m.rooms, ...m.lands].map((r) => [r.id, r])));
  const along = (t, room) => { const [a, b] = [from.get(room), to.get(room)]; return !a || !b ? t : { ...t, x: Math.round(b.x + ((t.x - a.x) / a.w) * b.w * 0.9), y: Math.round(b.y + ((t.y - a.y) / a.h) * b.h * 0.9) }; };
  const roomOf = new Map(old.things.map((t) => [t.id, t.room]));
  const moved = (list1) => list1.some(([, t]) => Number.isFinite(t?.x));
  const things = Object.entries(patch.things || {});
  // Rooms that were dragged lie where the guide has them now.
  const rooms = Object.fromEntries(Object.entries(patch.rooms || {}).map(([id, { x: _x, y: _y, ...r }]) => [id, r]));
  if (moved(things) || patch.add?.length || moved(Object.entries(patch.rooms || {}))) {
    await keep((p) => ({ ...p, rooms, things: Object.fromEntries(things.map(([id, t]) => [id, Number.isFinite(t?.x) ? along(t, roomOf.get(id)) : t])), ...(p.add ? { add: p.add.map((t) => along(t, roomOf.get(t.id))) } : {}) }));
  }
  return true;
}
/** Change a page through the DM's screen. The one that is open here goes on as it was saved. */
export async function writePage(which, change) {
  const saved = await S.write(which, change);
  if (saved) savedHere.set(saved.id, saved);
  if (saved?.id === at) page = over(saved, page);
  return saved;
}
export async function keep(change) {
  // A save takes a while, and another map may be open when it is done: it is this one's all the same.
  const [where, under] = [at, at === 'world' ? S.campaign.id : page?.id];
  // What the map is laid out by stays, for when the campaign is copied and its ids are others.
  const write = (rec) => { const was = rec && typeof rec === 'object' ? rec : {}; return { ...(was.salt ? { salt: was.salt } : {}), seed: was.seed || longHash(under), ...change(was) }; };
  try {
    if (where === 'world') {
      await S.save((c) => { c.screen = { ...(c.screen || {}), living: write(c.screen?.living) }; });
      S = { ...S, campaign: S.now() };
    } else {
      const saved = await S.write(page, (p) => ({ ...p, run: { ...(p.run || {}), living: write(p.run?.living) } }));
      if (saved) savedHere.set(saved.id, saved);
      if (saved?.id === at) page = over(saved, page);
    }
    if (at === where) send(); else tell();
    return true;
  } catch (err) { toast(err.message || String(err), 'bad'); tell(); return false; }
}
/** For now: it is over with Stop. */
export const forNow = byHand((change) => { st = { ...st, ...change(st) }; send(); });
