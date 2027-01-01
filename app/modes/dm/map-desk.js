/**
 * The DM's side of a living map: which one is open, how it stands, and Play.
 *
 * The room that draws it is map-room.js. This goes on when that room is shut, so a DM
 * can look into the scene while the screens show it. What the DM sets up before
 * Play is kept with the scene (page.run.living, or campaign.screen.living for the
 * world). What moves after that is for this evening, and is over with Stop.
 */

import { getState, toast } from '../../core/store.js';
import * as session from '../../core/session.js';
import * as sfx from '../../core/sfx.js';
import * as cast from '../../core/cast.js';
import { patched, playersSee, sceneMap, worldMap } from '../../core/living-map.js';
import { EFFECTS, asItStands, begin, cuesOf, doCue, nextCue, readState, withOwn } from '../../core/map-play.js';
import { regionPins } from '../../core/heights.js';
import { weatherFor } from '../../core/weather.js';
import { spoken } from '../../core/studio.js';
import { classOf } from '../../ui/classes.js';
import { aloudOf, linesOfPerson, openMade, soundsOf } from './made-here.js';
import { bedsNow, hush, lengthOf, playLine, playingNow, startBed, stopBeds } from './lines.js';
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
let hear = () => {};
let mapImage = null;       // the DM's own map of the world, for where its regions are

export const onDesk = (fn) => { hear = fn; };
/** The screen was drawn again: names, heroes and the page may be newer. */
export function stand(next) {
  S = next;
  const newer = at && at !== 'world' ? S.pages.find((p) => p.id === at) : null;
  if (newer && String(newer.updatedAt || '') >= String(page?.updatedAt || '')) page = newer;
}
export const worldPins = (rec) => { mapImage = rec; };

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

function base() {
  const heroes = party();
  if (at === 'world') {
    return worldMap({ salt: keptPatch().salt || '', campaign: S.campaign, pages: S.pages, scenes: S.scenes, heroes, at: Object.fromEntries(regionPins(mapImage, S.campaign).map((p) => [p.id, [p.x, p.y]])), skies: Object.fromEntries(regions().map((r) => [r.id, skyOf(r)])) });
  }
  const i = S.scenes.findIndex((p) => p.id === at);
  const region = regions().find((r) => r.id === (page.regionId || S.campaign.currentRegionId)) || null;
  const map = sceneMap({ page, monsters: new Map((S.ctx.monsters || []).map((m) => [m.id, m])), people: S.people, heroes, next: i >= 0 && S.scenes[i + 1] ? [S.scenes[i + 1]] : [], sounds: soundsOf(page.id), region, sky: skyOf(region) });
  const down = new Set(heroes.filter((h) => h.down).map((h) => `hero:${h.id}`));
  return { ...map, things: map.things.map((t) => (down.has(t.id) ? { ...t, fallen: true } : t)) };
}

/** Everything the room draws. `map` is as the DM set it up, `now` as it stands. */
export function desk() {
  if (!S?.campaign || !at || (at !== 'world' && !page)) return null;
  const patch = keptPatch();
  const map = patched(base(), patch);
  const lines = (p) => linesOfPerson(p.id.replace(/^person:/, '')).map((x) => spoken(x.text || '')).filter(Boolean);
  const cues = withOwn(cuesOf(map, page, { lines }), patch.cues);
  return { at, page, patch, map, cues, st, now: asItStands(map, st), playing, on, begun: playing || st.done.length > 0, casting: on.tv || on.phones };
}
const picture = (d) => playersSee(d.now, { look: st.look, say: st.say, fx: st.fx, playing, salt: st.salt });
export const seenByPlayers = () => { const d = desk(); return d && picture(d); };

/* ---- what goes out ---- */

function send() {
  hear();
  const d = desk();
  if (!d || !cast.canCast()) return;
  const body = d.casting ? { on: true, tv: on.tv, phones: on.phones, playing, table: session.isOpen(), map: at === 'world' ? 'world' : `scene:${at}`, campaignId: S.campaign.id, state: st, picture: picture(d) } : { on: false, table: session.isOpen() };
  if (!d.casting && !sent) return;
  sent = true;
  last = body;
  cast.put(body).then(() => { if (body === last) { sent = body.on; lost = false; } }, (err) => {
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
  playing = false;
  on = { tv: false, phones: false };
  hear();
}
/** The table opened or closed, and the server took the map off every screen. */
cast.onCast((now) => { if (!now.on && sent && !lost) offEverywhere(); });
const casting = () => on.tv || on.phones;

/** What the lands are drawn with, beside the campaign's id, which players have (core/living-map.js). */
function salted() {
  if (at === 'world' && S?.campaign && !keptPatch().salt) keep((p) => ({ ...p, salt: p.salt || fresh().salt }));
}

/** Open a map. The one that is shown goes on as it stood; another begins anew and leaves the screens. */
export function open(which) {
  if (which === at) { salted(); hear(); return; }
  stopClock();
  if (playing) quiet();
  playing = false;
  st = fresh();
  at = which;
  page = which === 'world' ? null : S.pages.find((p) => p.id === which) || null;
  if (S.campaign) openMade(S.campaign.id);
  if (sent) { on = { tv: false, phones: false }; }
  send();
  salted();
}

/** After a reload: what the screens show is what is open, and it waits for Play. */
export async function resume() {
  if (at || !S?.campaign) return;
  const was = await cast.readCast();
  if (at || !was.on || !was.map || was.campaignId !== S.campaign.id) return;
  const which = was.map === 'world' ? 'world' : was.map.slice(6);
  if (which !== 'world' && !S.pages.some((p) => p.id === which)) return;
  at = which;
  page = S.pages.find((p) => p.id === which) || null;
  st = readState(was.state);
  on = { tv: was.tv === true, phones: was.phones === true };
  sent = true;
  hear();
  salted();
}

/* ---- Play ---- */

function stopClock() { clearTimeout(timer); timer = null; }

/**
 * All that was recorded for the map that is open: { under, once, aloud, people, bed, off }.
 * `under` goes on from Play to Stop, but for what the DM turned `off`. `bed` is one of the
 * app's own backgrounds, chosen for this map.
 */
export function heard(d = desk()) {
  const all = page ? soundsOf(page.id) : [];
  const own = d?.patch.sound || {};
  const people = (d?.map.things || []).filter((t) => t.kind === 'person').map((t) => ({ id: t.id, name: t.name, lines: linesOfPerson(t.id.replace(/^person:/, '')) })).filter((p) => p.lines.length);
  return { under: all.filter((x) => x.loop), once: all.filter((x) => !x.loop), aloud: page ? aloudOf(page.id) : [], people, bed: own.bed || null, off: list(own.off) };
}
export const linesHere = (thing) => linesOfPerson(String(thing).replace(/^person:/, ''));

let ownBed = null;          // the background that Play began, so that Stop ends that one and no other
function startUnder() {
  const { under, bed, off } = heard();
  for (const x of under) if (!off.includes(x.id)) startBed(x);
  if (bed && nowPlaying() !== bed) { ownBed = bed; const said = playBed(bed); if (said?.ok === false) toast(said.reason, 'bad'); }
}
function quiet() {
  hush();
  stopBeds();
  if (ownBed && nowPlaying() === ownBed) stopBed();
  ownBed = null;
}

let voice = null;           // the recording that is heard now: { id, text, rate }, and what of it was shown
/** The recording that says these words, or the box they are a piece of. */
function recordingOf(a) {
  if (!page && !a.who) return null;
  const words = spoken(a.text);
  return a.who ? linesOfPerson(a.who.replace(/^person:/, '')).find((l) => spoken(l.text || '') === words)
    : aloudOf(page.id).find((l) => spoken(l.text || '').includes(words));
}
/**
 * What is heard at the DM's computer: a recording where there is one, and the app's own
 * sounds. It gives back how long the words take, in seconds, so that the next moment waits for them.
 */
async function sound(cue) {
  let takes = 0;
  for (const a of cue.acts) {
    if (a.do === 'fx' && EFFECTS[a.kind]?.[1]) sfx.play(EFFECTS[a.kind][1]);
    if (a.do === 'sound') { const x = soundsOf(at).find((s) => s.id === a.id); if (x) startBed(x); }
    if (a.do !== 'say') continue;
    const x = recordingOf(a);
    if (!x) { voice = null; hush(); continue; }       // the DM says this one
    // A box is recorded in one go and shown in pieces. The recording goes on through them.
    const goesOn = voice?.id === x.id && playingNow() === x.id;
    if (!goesOn) { hush(); playLine(x.id, x); voice = { id: x.id, rate: (await lengthOf(x)) / Math.max(1, spoken(x.text || '').length) }; }
    takes = voice ? spoken(a.text).length * voice.rate + 0.5 : 0;
  }
  return takes;
}

export function press(id) {
  const d = desk();
  const cue = d?.cues.find((c) => c.id === id);
  if (!cue) return;
  st = doCue(d.map, st, cue);
  send();
  return sound(cue).catch(() => 0);
}
function step() {
  stopClock();
  const d = desk();
  if (!d || !playing) return;
  const cue = nextCue(d.cues, st);
  if (!cue) { hear(); return; }
  const mine = turn += 1;
  press(cue.id).then((takes) => { if (playing && mine === turn) { stopClock(); timer = setTimeout(step, (takes || cue.wait) * 1000); } });
}
let turn = 0;               // a wait that an older press asked for is no wait any more
/** Play: the screens show it, and what goes by itself goes. */
export function play() {
  if (!desk()) return;
  if (!on.tv && !on.phones) on = { tv: true, phones: true };
  playing = true;
  send();
  startUnder();
  step();
}
export function pause() { playing = false; stopClock(); quiet(); send(); }
/** The next one now, without the wait. */
export function next() { if (playing) { step(); return; } const d = desk(); const cue = d && nextCue(d.cues, st); if (cue) press(cue.id); }
/** Over: the screens go back to what they were, and the map to how it was set up. */
export function stop() {
  stopClock();
  quiet();
  playing = false;
  st = fresh();
  on = { tv: false, phones: false };
  send();
}
export function show(what, yes) { on = { ...on, [what]: yes }; send(); }

/** One recording by hand: a second press stops it. What lies under goes on. */
export function toggleSound(x) {
  if (x.kind === 'sound') { if (bedsNow().includes(x.id)) stopBeds([x.id]); else startBed(x); } else { voice = null; playLine(x.id, x); }
}
export const isHeard = (x) => playingNow() === x.id || bedsNow().includes(x.id);
export const silence = () => quiet();

/* ---- what the DM changes ---- */

/** For good: it is saved with the scene. `change` gets what is kept and gives it back changed. */
export async function keep(change) {
  const write = (rec) => change(rec && typeof rec === 'object' ? rec : {});
  try {
    if (at === 'world') {
      await S.save((c) => { c.screen = { ...(c.screen || {}), living: write(c.screen?.living) }; });
      S = { ...S, campaign: S.now() };
    } else {
      const saved = await S.write(page, (p) => ({ ...p, run: { ...(p.run || {}), living: write(p.run?.living) } }));
      if (saved?.id === at) page = saved;
    }
    send();
    return true;
  } catch (err) { toast(err.message || String(err), 'bad'); hear(); return false; }
}
/** For now: it is over with Stop. */
export function forNow(change) { st = { ...st, ...change(st) }; send(); }
