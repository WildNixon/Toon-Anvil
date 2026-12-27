/**
 * Short sounds for moments: a die landing, a crit, a clock striking.
 *
 * The recordings are a vendored CC0 pack under assets/sfx/ - real files,
 * each one named in assets/sfx/manifest.json with where it came from and
 * what was done to it (see ATTRIBUTION.md). They are decoded once into
 * buffers and played through the audio core's master gain, so the ambience
 * beds and these share one volume and one page-hide rule.
 *
 * A DM may have sounds of their own, on their computer and never in this repo
 * (tools/soundpack.py). Where there is one, it plays; where it is missing or
 * broken, the free one does. OWN are places that are silent without.
 *
 * play() answers in words, in this order, and touches Web Audio only past
 * the third gate:
 *
 *   unknown id      -> "no sting called ..."   (a typo is not a sound)
 *   sound is off    -> "sound is off on this device"
 *   not unlocked    -> "audio is not unlocked yet"
 *   not decoded     -> "still loading" - and starts the load. A sting that
 *                      arrives a second late is worse than none at all.
 *
 * The first two gates are what keep every gym frame silent: a framed copy
 * of the app never counts as enabled, so nothing here ever constructs.
 */

import * as audio from './audio.js';
import { authHeaders, serverBase } from './db.js';

export const PACK_BASE = './assets/sfx/';

/** id -> { label, file, gain }. Gains sit in (0, 0.5) like the beds do. */
export const STINGS = {
  dice: { label: 'Dice', file: 'dice.mp3', gain: 0.35 },
  crit: { label: 'Critical hit', file: 'crit.mp3', gain: 0.42 },
  fumble: { label: 'Natural one', file: 'fumble.mp3', gain: 0.35 },
  hit: { label: 'Took a hit', file: 'hit.mp3', gain: 0.34 },
  heal: { label: 'Healed', file: 'heal.mp3', gain: 0.3 },
  downed: { label: 'Down', file: 'downed.mp3', gain: 0.42 },
  'death-tick': { label: 'Death save', file: 'death-tick.mp3', gain: 0.36, rate: 0.7 },   // else it is the thump of a natural one
  revive: { label: 'Back on your feet', file: 'revive.mp3', gain: 0.4 },
  'your-turn': { label: 'Your turn', file: 'your-turn.mp3', gain: 0.36 },
  round: { label: 'New round', file: 'round.mp3', gain: 0.3 },
  'session-start': { label: 'The session begins', file: 'session-start.mp3', gain: 0.4 },
  'table-closed': { label: 'The table closed', file: 'table-closed.mp3', gain: 0.3 },
  'level-up': { label: 'Level up', file: 'level-up.mp3', gain: 0.42 },
  'clock-tick': { label: 'Clock tick', file: 'clock-tick.mp3', gain: 0.26 },
  'clock-strike': { label: 'Clock strikes', file: 'clock-strike.mp3', gain: 0.42 },
  'spell-cast': { label: 'Spell cast', file: 'spell-cast.mp3', gain: 0.3 },
  'rest-long': { label: 'Long rest', file: 'rest-long.mp3', gain: 0.3 },
};

/** Heard only from the DM's own pack. `instead` is a free one that stands in. */
export const OWN = {
  'dm-asks': { label: 'The DM asks for a roll', gain: 0.4, instead: 'dice' },
  letter: { label: 'A letter or a word for you', gain: 0.32 },
  coins: { label: 'Bought or sold', gain: 0.32 },
  item: { label: 'Something for your pack', gain: 0.32 },
  'fight-starts': { label: 'A fight begins', gain: 0.4, instead: 'round' },
  'fight-won': { label: 'A fight is won', gain: 0.4 },
  'foe-falls': { label: 'A foe falls', gain: 0.34 },
  offer: { label: 'Somebody offers a trade', gain: 0.32 },
  blessing: { label: 'Something laid on you', gain: 0.32 },
  condition: { label: 'A condition', gain: 0.34 },
  'focus-lost': { label: 'Concentration breaks', gain: 0.34 },
  inspired: { label: 'Heroic Inspiration', gain: 0.34 },
  'rest-short': { label: 'Short rest', gain: 0.3 },
  potion: { label: 'A potion drunk', gain: 0.32 },
  made: { label: 'Something finished', gain: 0.34 },
  attuned: { label: 'Attuned', gain: 0.34 },
  talk: { label: 'A talk opens', gain: 0.3 },
  'quest-done': { label: 'A quest is finished', gain: 0.4 },
  'day-turns': { label: 'A new day', gain: 0.32 },
  deed: { label: 'A deed earned', gain: 0.42, instead: 'level-up' },
  secret: { label: 'A secret or a rumour', gain: 0.3 },
  reaction: { label: 'A reaction is called', gain: 0.34 },
  'turn-done': { label: 'You end your turn', gain: 0.28 },
  joined: { label: 'Somebody sits down', gain: 0.32 },
  page: { label: 'The DM shows something', gain: 0.32 },
};
const known = (id) => (Object.hasOwn(STINGS, id) ? STINGS[id] : Object.hasOwn(OWN, id) ? OWN[id] : null);

/* ---- the DM's own pack ---- */

let mine = {};              // name -> { v, volume, start, length }
let asking = null;
/** What the DM has of their own by that name, as far as this device has heard. */
export const own = (id) => (Object.hasOwn(mine, id) ? mine[id] : null);
/** Read the list, once. A server that does not answer is asked again the next time. */
export function pack() {
  asking ||= fetch(`${serverBase()}/api/sounds`, { headers: authHeaders() })
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
    .then((said) => { mine = said.sounds || {}; return mine; })
    .catch(() => { asking = null; return mine; });
  return asking;
}
/** After one was kept or taken out: `sounds` is the new list. */
export function packIs(sounds) {
  mine = sounds || {};
  asking = Promise.resolve(mine);
  buffers.clear();
  loading.clear();
}
/** This device sat down, or got up: only now may it have the DM's sounds. */
export function packAgain() {
  if (!audio.context()) return;
  asking = null;
  const had = JSON.stringify(mine);
  pack().then((now) => { if (JSON.stringify(now) !== had) { packIs(now); prefetch(); } });
}
export const ownBytes = (id) => fetch(`${serverBase()}/api/sounds/${id}.mp3?v=${own(id)?.v || ''}`, { headers: authHeaders() })
  .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(`HTTP ${r.status}`))));

const buffers = new Map();   // id -> { buf, cut }: `cut` is how the DM's own is to be played
const loading = new Map();

export function decode(ctx, bytes) {
  // The callback form works on every browser that has Web Audio at all;
  // the promise form is missing on older Safari.
  return new Promise((resolve, reject) => {
    // It answers both ways where it knows both, and a refusal nobody takes is an error of the page.
    try { ctx.decodeAudioData(bytes, resolve, reject)?.catch?.(() => {}); } catch (err) { reject(err); }
  });
}

/** Fetch and decode one sting, the DM's own or else the free one. Cached after. */
export function load(id) {
  const sting = known(id);
  if (!sting) return Promise.reject(new Error(`no sting called "${id}"`));
  if (buffers.has(id)) return Promise.resolve(buffers.get(id));
  if (loading.has(id)) return loading.get(id);
  const ctx = audio.context();
  if (!ctx) return Promise.reject(new Error('no audio context yet'));
  const free = () => (sting.file ? fetch(PACK_BASE + sting.file)
    .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(`HTTP ${r.status}`))))
    .then((bytes) => decode(ctx, bytes)).then((buf) => ({ buf, cut: null })) : Promise.reject(new Error('no sound of your own for that')));
  const p = pack()
    .then(() => (own(id) ? ownBytes(id).then((bytes) => decode(ctx, bytes)).then((buf) => ({ buf, cut: own(id) })).catch(free) : free()))
    .then((got) => { if (loading.get(id) === p) { buffers.set(id, got); loading.delete(id); } return got; })
    .catch((err) => { if (loading.get(id) === p) loading.delete(id); throw err; });
  loading.set(id, p);
  return p;
}

/** Decode the whole pack - a couple of hundred KB - once sound is unlocked. */
export function prefetch() {
  for (const id of Object.keys(STINGS)) load(id).catch(() => {});
  pack().then(() => { for (const id of Object.keys(OWN)) if (own(id)) load(id).catch(() => {}); });
}

audio.onUnlock(() => prefetch());

/**
 * Play one sting. Returns { ok } or { ok: false, reason } - never throws,
 * because nothing that calls this should be able to fail because of it.
 */
export function play(id, { gain = 1, rate = 1, pan = 0 } = {}) {
  const sting = known(id);
  if (!sting) return { ok: false, reason: `no sting called "${id}"` };
  if (!audio.enabled()) return { ok: false, reason: 'sound is off on this device' };
  const ctx = audio.context();
  if (!ctx || ctx.state !== 'running') {
    return { ok: false, reason: 'audio is not unlocked yet' };
  }
  if (!sting.file && !own(id)) return sting.instead ? play(sting.instead, { gain, rate, pan }) : { ok: false, reason: 'no sound of your own for that' };
  const got = buffers.get(id);
  if (!got) {
    load(id).catch(() => {});
    return { ok: false, reason: 'still loading' };
  }
  try {
    const src = ctx.createBufferSource();
    const { buf, cut } = got;
    src.buffer = buf;
    // Slowed because of what the free one is. One of the DM's own is as they made it.
    src.playbackRate.value = rate * (cut ? 1 : sting.rate || 1);
    const g = ctx.createGain();
    const loud = sting.gain * gain * (cut?.volume ?? 1);
    g.gain.value = loud;
    let tail = src.connect(g);
    if (pan && typeof ctx.createStereoPanner === 'function') {
      const p = ctx.createStereoPanner();
      p.pan.value = Math.max(-1, Math.min(1, pan));
      tail = tail.connect(p);
    }
    tail.connect(audio.master());
    if (cut) {
      const long = Math.min(cut.length || buf.duration, buf.duration - cut.start) / src.playbackRate.value;
      g.gain.setValueAtTime(loud, ctx.currentTime + Math.max(0, long - 0.06));
      g.gain.linearRampToValueAtTime(0, ctx.currentTime + long);
      src.start(0, cut.start);
      src.stop(ctx.currentTime + long + 0.02);
    } else src.start(0);
    return { ok: true, id };
  } catch (err) {
    return { ok: false, reason: err.message };
  }
}
