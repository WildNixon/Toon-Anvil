/**
 * Spoken lines: words for a guard, a trader or a dragon, picked by the moment
 * and played on the DM's own speakers. The words are app/data/dm-lines.json.
 * The recordings are the DM's own (tools/voicelines.py, made in Settings). A
 * line without one is there to be read out.
 *
 * It stands in three places: in a talk, in each open shop, and with the voices
 * beside the work. Each remembers on this device who speaks for whom. Nothing
 * of it goes to a player's phone: a line can say what a foe is about to do.
 */

import { el, repaint, selfPainting, toast } from '../../core/store.js';
import { authHeaders, serverBase } from '../../core/db.js';
import * as audio from '../../core/audio.js';
import { decode } from '../../core/sfx.js';
import { btn, fine } from './screen-parts.js';
import { linesOfPerson } from './made-here.js';

const MARK = 'data-lines';
const KEY = 'toonanvil.lines';
const KEPT = 24;            // recordings held ready
/** The moments that are offered first in a talk, and in a shop. The rest come after them. */
const FIRST = {
  talk: ['meet', 'talk', 'news', 'offer', 'yes', 'doubt', 'cross', 'no', 'warn', 'threat', 'beg', 'sad', 'thanks', 'bye'],
  market: ['meet', 'sell', 'haggle', 'sold', 'yes', 'doubt', 'cross', 'no', 'news', 'thanks', 'bye'],
};
const SHOP = { smith: 'smith', alchemist: 'wizard', arcane: 'wizard' };
/** Who somebody sounds like, by what is written about them. The DM's own choice comes first. */
const SOUNDS_LIKE = [
  ['vampire', /\bvampires?\b/], ['lich', /\b(lich|necromancer|mummy)\b/], ['golem', /\b(golem|construct|automaton|gargoyle)\b/], ['orc', /\b(orc|orcish|warchief|chieftain)\b/],
  ['villain', /\b(dark lord|tyrant|overlord|warlord)\b/], ['dragon', /\b(dragon|wyrm)\b/], ['goblin', /\b(goblin|kobold|bugbear)s?\b/], ['ogre', /\b(ogre|troll|giant)\b/], ['ghost', /\b(ghost|spirit|wraith|spectre|specter)\b/],
  ['devil', /\b(devil|demon|fiend|imp)\b/], ['hag', /\b(hag|witch|crone)\b/], ['fey', /\b(fey|fairy|sprite|pixie|satyr)\b/], ['cultist', /\b(cult|cultist|acolyte of)\b/],
  ['healer', /\b(healer|physician|nurse|midwife|herbalist|surgeon)\b/], ['priest', /\b(priest|priestess|cleric|monk|abbot|temple)\b/], ['knight', /\b(knight|paladin|squire)\b/], ['captain', /\b(captain|commander|general)\b/], ['watchwoman', /\b(watchwoman|guardswoman|constable)\b/], ['guard', /\b(guard|watch|watchman|soldier|sheriff|jailer)\b/],
  ['bandit', /\b(bandit|brigand|raider|outlaw|thug)\b/], ['thief', /\b(thief|rogue|smuggler|fence|spy|guild)\b/], ['prisoner', /\b(prisoner|captive|hostage)\b/], ['tinker', /\b(tinker|gnome|inventor|artificer|clockmaker)\b/], ['smith', /\b(smith|blacksmith|armourer|armorer|dwarf)\b/],
  ['barkeep', /\b(barkeep|bartender|barman|brewer)\b/], ['bard', /\b(bard|minstrel|singer|musician|poet)\b/], ['innkeeper', /\b(innkeeper|inn|tavern|cook)\b/], ['merchant', /\b(merchant|trader|shopkeeper|pedlar|peddler|shop)\b/], ['wizard', /\b(wizard|mage|sage|scholar|alchemist|librarian)\b/],
  ['sailor', /\b(sailor|ferryman|fisherman|boatman|pirate)\b/], ['lord', /\b(lord|baron|duke|count|king|prince|mayor)\b/], ['noble', /\b(noble|lady|baroness|duchess|countess|queen|princess)\b/],
  ['clerk', /\b(clerk|scribe|official|steward|tax collector|notary)\b/], ['ranger', /\b(ranger|hunter|scout|elf|druid|huntress)\b/], ['farmer', /\b(farmer|miller|shepherd|villager|peasant)\b/], ['beggar', /\b(beggar|vagrant|drunk|leper)\b/],
  ['child', /\b(child|boy|girl|orphan|urchin)\b/], ['elder', /\b(elder|grandmother|grandfather|old woman|old man)\b/],
];

let book = null;
let made = {};
let asked = null;
let playing = null;         // { id, stop }
const view = new Map();     // a place -> { kind, all }
const sounds = new Map();   // id and version -> { buf, cut }

export const shown = (text) => text.replace(/\[[^\]]*\]/g, ' ').replace(/\s+/g, ' ').trim();
export const lineId = (who, kind, i) => `${who}-${kind}-${i + 1}`;

/** The words, and which of them are recorded. The words are there without the server too. */
export function readLines({ again = false } = {}) {
  if (asked && !again) return asked;
  const mine = Promise.all([
    book || fetch('./data/dm-lines.json').then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`)))),
    fetch(`${serverBase()}/api/lines`, { headers: authHeaders() }).then((r) => (r.ok ? r.json() : null)).catch(() => null),
  ]).then(([words, said]) => {
    book = words;
    if (said) made = said.made || {}; else asked = null;         // asked again the next time it is drawn
    repaint(MARK);
    return { book, made };
  });
  asked = mine;
  mine.catch(() => { asked = null; });
  return mine;
}
/** After some were made: `now` is the new list. */
export function linesAre(now) { made = now || {}; repaint(MARK); }

/* ---- who speaks for whom ---- */

const choices = () => { try { const x = JSON.parse(localStorage.getItem(KEY)); return x && typeof x === 'object' ? x : {}; } catch { return {}; } };
function choose(key, who) {
  const all = Object.entries(choices()).filter(([k]) => k !== key).slice(-199);
  try { localStorage.setItem(KEY, JSON.stringify(Object.fromEntries([...all, [key, who]]))); } catch { /* it lasts the page */ }
  chosen.set(key, who);
}
const chosen = new Map();
/** A person of the World book, a shop or nobody -> who of the speakers comes nearest. */
export function soundsLike(it) {
  if (!it) return 'innkeeper';
  if (it.shop) return SHOP[it.shop] || 'merchant';
  const says = (words) => SOUNDS_LIKE.find(([, re]) => re.test(String(words || '').toLowerCase()))?.[0];
  return says(it.role) || says(it.name) || says(it.about) || 'innkeeper';
}
function speakerOf(key, it) {
  const own = chosen.get(key) || choices()[key];
  return own && Object.hasOwn(book.speakers, own) ? own : key === 'any' ? 'narrator' : soundsLike(it);
}

/* ---- playing ---- */

export function hush() {
  const was = playing;
  playing = null;
  was?.stop?.();
  if (was) repaint(MARK);
}

/** How loud a voice is, so that all come out alike. */
function level(buf) {
  const x = buf.getChannelData(0);
  let sum = 0; let n = 0; let peak = 0;
  for (let i = 0; i < x.length; i += 1) { const v = Math.abs(x[i]); if (v > peak) peak = v; if (v > 0.01) { sum += v * v; n += 1; } }
  return n ? Math.min(4, 0.16 / Math.sqrt(sum / n), 0.98 / peak) : 0;
}

async function soundOf(ctx, { url, v }) {
  const key = `${url}?v=${v}`;
  if (!sounds.has(key)) {
    const res = await fetch(`${serverBase()}${key}`, { headers: authHeaders() });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const buf = await decode(ctx, await res.arrayBuffer());
    sounds.set(key, { buf, gain: level(buf) });
    if (sounds.size > KEPT) sounds.delete(sounds.keys().next().value);
  }
  return sounds.get(key);
}

/** What is playing now, by its id, or null. */
export const playingNow = () => playing?.id || null;
/**
 * Play one, and stop the one before it. The same one again is a stop. `from` is a recording
 * that is none of the app's lines: { url, v, loop }, as made-here.js has them. `offset`: so many
 * seconds into it.
 */
export async function playLine(id, from = { url: `/api/lines/${id}.mp3`, v: made[id]?.v }, offset = 0) {
  if (playing?.id === id) { hush(); return; }
  hush();
  const ctx = audio.unlock();
  if (!ctx) { toast('This browser cannot play sound', 'bad'); return; }
  const mine = { id, stop: null };
  playing = mine;
  repaint(MARK);
  const over = () => { if (playing === mine) { playing = null; repaint(MARK); } };
  try {
    const { buf, gain } = await soundOf(ctx, from);
    if (playing !== mine) return;                    // another was pressed while it came
    const src = ctx.createBufferSource();
    const g = ctx.createGain();
    src.buffer = buf;
    src.loop = from.loop === true;
    g.gain.value = gain;
    src.connect(g).connect(audio.master());
    src.addEventListener('ended', over);
    mine.stop = () => { try { src.stop(); } catch { /* over */ } };
    if (offset > 0) src.start(0, offset); else src.start();
    mine.since = () => ctx.currentTime - began;
    const began = ctx.currentTime - offset;
  } catch {
    if (playing === mine) toast('That line could not be played. Read it out.', 'bad');
    over();
  }
}

/** How many seconds into the recording that plays now. */
export const playedFor = () => playing?.since?.() || 0;
/** How many seconds a recording takes. 0 when it does not come. */
export async function lengthOf(from) {
  const ctx = audio.unlock();
  if (!ctx) return 0;
  try { return (await soundOf(ctx, from)).buf.duration; } catch { return 0; }
}

/* ---- what goes on under the voices: the sound of a place, over and over ---- */

const UNDER = 0.5;          // as loud as a voice, times this
const beds = new Map();     // id -> { stop }
export const bedsNow = () => [...beds.keys()];
/** Start one under whatever is said. Several may go on together, and one that is no loop ends by itself. */
export async function startBed(x) {
  if (beds.has(x.id)) return;
  const ctx = audio.unlock();
  if (!ctx) { toast('This browser cannot play sound', 'bad'); return; }
  const mine = { stop: () => {} };
  beds.set(x.id, mine);
  repaint(MARK);
  try {
    const { buf, gain } = await soundOf(ctx, x);
    if (beds.get(x.id) !== mine) return;             // stopped while it came
    const src = ctx.createBufferSource();
    const g = ctx.createGain();
    src.buffer = buf;
    src.loop = x.loop === true;
    g.gain.setValueAtTime(src.loop ? 0 : gain, ctx.currentTime);
    if (src.loop) g.gain.linearRampToValueAtTime(gain * UNDER, ctx.currentTime + 1);
    src.addEventListener('ended', () => { if (beds.get(x.id) === mine) { beds.delete(x.id); repaint(MARK); } });
    src.connect(g).connect(audio.master());
    mine.stop = () => { try { g.gain.cancelScheduledValues(ctx.currentTime); g.gain.setTargetAtTime(0, ctx.currentTime, 0.2); src.stop(ctx.currentTime + 1); } catch { /* over */ } };
    src.start();
  } catch {
    if (beds.get(x.id) === mine) { beds.delete(x.id); repaint(MARK); toast('That sound could not be played.', 'bad'); }
  }
}
export function stopBeds(ids = bedsNow()) {
  for (const id of ids) { beds.get(id)?.stop(); beds.delete(id); }
  repaint(MARK);
}

/* ---- what was written and recorded for this very person ---- */

function ownRows(key, person, name) {
  const all = person ? linesOfPerson(person) : [];
  if (!all.length) return null;
  return el('ul', { class: 'line-list is-own', 'aria-label': `${name || 'Their'}: lines of their own` }, all.map((x) => {
    const on = playing?.id === x.id;
    return el('li', { class: `line-row${on ? ' is-on' : ''}` },
      btn(on ? 'Stop' : 'Play', () => playLine(x.id, x), { kind: on ? 'small' : 'ghost small', name: `${on ? 'Stop' : 'Play'}: ${x.text}`, keep: `lines:${key}:${x.id}`, pressed: on }), el('span', {}, x.text));
  }));
}

/* ---- the box ---- */

function row(key, who, kind, text, i) {
  const id = lineId(who, kind, i);
  const has = made[id];
  const on = playing?.id === id;
  const words = has?.text || shown(text);            // what is on the recording, where the list says it otherwise by now
  return el('li', { class: `line-row${on ? ' is-on' : ''}` },
    has ? btn(on ? 'Stop' : 'Play', () => playLine(id), { kind: on ? 'small' : 'ghost small', name: `${on ? 'Stop' : 'Play'}: ${words}`, keep: `lines:${key}:${id}`, pressed: on }) : null,
    el('span', {}, words));
}

function drawing(at, find) {
  if (!book) {
    readLines().catch(() => {});
    return [fine('Reading the lines...')];
  }
  const { key, it, name, person } = find();
  const who = speakerOf(key, it);
  const { lines, label } = book.speakers[who];
  const st = view.get(key) || {};
  const first = FIRST[at];
  const all = Object.keys(lines);
  const early = first ? first.filter((k) => lines[k]) : all;
  const kinds = at === 'market' && !st.all ? early : [...early, ...all.filter((k) => !early.includes(k))];
  const kind = kinds.includes(st.kind) ? st.kind : kinds[0];
  const set = (more) => { view.set(key, { ...st, ...more }); repaint(MARK); };
  const texts = lines[kind];
  const recorded = texts.map((_, i) => lineId(who, kind, i)).filter((id) => made[id]);
  const none = !Object.keys(made).length;
  const picker = (keep, label2, options, value, on) => el('label', { class: 'line-who' }, el('span', { class: 'eyebrow' }, label2),
    el('select', { 'data-keep': `lines:${key}:${keep}`, onChange: (e) => on(e.target.value) }, options.map(([id, words]) => el('option', { value: id, selected: id === value || null }, words))));
  // Beside the work there is little room, and it is for the lines. A shop has the whole width.
  const wide = at === 'market';
  return [ownRows(key, person, name),
    picker('who', name ? `${name} sounds like` : 'Who speaks', Object.entries(book.speakers).map(([id, s]) => [id, s.label]), who, (v) => { choose(key, v); hush(); repaint(MARK); }),
    !wide ? picker('kind', 'The moment', kinds.map((k) => [k, book.kinds[k]]), kind, (k) => set({ kind: k })) : el('div', { class: 'line-kinds', role: 'group', 'aria-label': `The moment, for the ${label}` },
      kinds.map((k) => btn(book.kinds[k], () => set({ kind: k }), { keep: `lines:${key}:kind:${k}`, pressed: k === kind })),
      kinds.length < all.length || st.all ? btn(st.all ? 'Fewer moments' : 'Every moment', () => set({ all: !st.all }), { keep: `lines:${key}:all` }) : null),
    el('ul', { class: 'line-list', 'aria-label': `${label}: ${book.kinds[kind]}` }, texts.map((t, i) => row(key, who, kind, t, i))),
    recorded.length > 1 ? el('div', { class: 'btnrow' }, btn('Play any of these', () => {
      const others = recorded.filter((id) => id !== st.last);
      const id = others[Math.floor(Math.random() * others.length)];
      view.set(key, { ...st, kind, last: id });
      if (playing?.id !== id) playLine(id);
    }, { keep: `lines:${key}:any` })) : null,
    fine(none ? 'None is recorded yet, so read them out. Settings, Ambience, "Spoken lines" has them recorded in your ElevenLabs voices.'
      : recorded.length < texts.length ? 'A line without Play is not recorded: read it out.' : 'Only this computer plays it.')];
}

/**
 * The box. `at` is 'talk', 'market' or 'any'. `find` says at each drawing whose
 * lines they are: { key, name, it }. In a talk that changes with whoever is on stage.
 */
export function linesBox(at, find) {
  return selfPainting(MARK, () => drawing(at, find), { class: 'lines-host' });
}
/* ---- one line at a press, for somebody of the scene ---- */

const QUICK = ['meet', 'news', 'yes', 'no'];
const SHORT = { news: 'News' };

function quick(find) {
  if (!book) {
    readLines().catch(() => {});
    return [fine('Reading the lines...')];
  }
  const { key, it, name, person } = find();
  const who = speakerOf(key, it);
  const { lines } = book.speakers[who];
  const st = view.get(key) || {};
  const all = FIRST.talk.filter((k) => lines[k]);
  const first = QUICK.filter((k) => lines[k]);
  // Another one of that moment at each press, and one that is recorded before one that is not.
  const say = (kind) => {
    const each = lines[kind].map((_, i) => i);
    const heard = each.filter((i) => made[lineId(who, kind, i)]);
    const fresh = (heard.length ? heard : each).filter((i) => !(st.kind === kind && st.i === i));
    const from = fresh.length ? fresh : each;
    const i = from[Math.floor(Math.random() * from.length)];
    view.set(key, { ...st, kind, i, said: true });
    const id = lineId(who, kind, i);
    if (made[id] && playing?.id !== id) playLine(id); else { hush(); repaint(MARK); }
  };
  const said = st.said && lines[st.kind]?.[st.i] !== undefined ? { id: lineId(who, st.kind, st.i), text: lines[st.kind][st.i] } : null;
  const on = said && playing?.id === said.id;
  return [ownRows(key, person, name), el('div', { class: 'line-quick', role: 'group', 'aria-label': `A line for ${name || 'them'}` },
    first.map((k) => btn(SHORT[k] || book.kinds[k], () => say(k), { keep: `quick:${key}:${k}`, name: `${book.kinds[k]}: a line for ${name || 'them'}`, pressed: st.said && st.kind === k })),
    el('select', { class: 'line-more', 'aria-label': `Another moment for ${name || 'them'}`, 'data-keep': `quick:${key}:more`, onChange: (e) => { if (e.target.value) say(e.target.value); } },
      el('option', { value: '' }, 'More'), all.filter((k) => !first.includes(k)).map((k) => el('option', { value: k, selected: (st.said && st.kind === k) || null }, book.kinds[k]))),
    el('span', { class: 'muted fine line-as', title: 'Who they sound like. Talk has the whole of their lines, and changes it.' }, `as ${book.speakers[who].label.toLowerCase()}`)),
  said ? el('p', { class: `line-said${on ? ' is-on' : ''}` },
    made[said.id] ? btn(on ? 'Stop' : 'Play', () => playLine(said.id), { kind: on ? 'small' : 'ghost small', name: `${on ? 'Stop' : 'Play'} the line`, keep: `quick:${key}:play`, pressed: on })
      : el('span', { class: 'chip' }, 'Read it out'),
    el('span', {}, ` \u201c${made[said.id]?.text || shown(said.text)}\u201d`)) : null];
}
/** Six moments as buttons, and the line that was picked under them. `find` as for linesBox(). Played where it is recorded. */
export function quickLines(find) {
  return selfPainting(MARK, () => quick(find), { class: 'lines-host lines-quick' });
}

export const anyLines = () => linesBox('any', () => ({ key: 'any' }));
export const shopLines = (shop) => linesBox('market', () => ({ key: `shop:${shop.id}`, name: shop.name, it: { shop: shop.type || 'general' } }));
